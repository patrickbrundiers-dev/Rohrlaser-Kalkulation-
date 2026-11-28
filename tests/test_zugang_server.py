"""Zugangssystem Paket E Teil 2 (server_rechte.py, zugang_server.py): Rechte am Server, Entwickler-Anmeldedienst.
Fälle S1–S10 mit echtem zentralem Server und zwei Arbeitsplätzen (PB Verwalter, KS Kalkulator Standard).

Deckt aus dem Auftrag Test 3 (Entwickler an einem fremden Server ohne Entwicklerpasswort am Server), Test 5 (Rechte
im Backend: der Server selbst lehnt ab, auch bei eigener Verbindung am Programm vorbei) und Test 7 (keine
Rechte-Ausweitung) ab. Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.
Aufruf: python tests/test_zugang_server.py
"""
import datetime
import json
import os
import socket
import sys
import tempfile
import threading
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)      # echter zentraler Server, nicht der Prüfserver
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import datenspeicher, lizenz, pg_lokal, rollen, server_betrieb as sb  # noqa: E402
from rohrlaser import server_mehrplatz as sm, server_rechte as SR, zugang_ausweis as AW  # noqa: E402
from rohrlaser import zugang_berechtigung as B, zugang_daten as D, zugang_server as ZS  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.db_verbindung import KeineBerechtigung  # noqa: E402

if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

fehler = []


def fall(name, f):
    try:
        f()
        print("ok", name)
    except Exception as e:          # noqa: BLE001
        import traceback
        traceback.print_exc()
        fehler.append(f"{name}: {e!r}")


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp(prefix="zugang_server_"))
PW_PB, PW_KS = "Geheim-PB-123", "Geheim-KS-456"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []
privat = Ed25519PrivateKey.generate()
SCH = {"K9": lizenz.oeffentlich_text(privat)}
HEUTE = datetime.date.today()
EPW = "Entwickler-Passwort-2026!"
AUSWEIS = AW.erstellen("Patrick", EPW, privat, "K9", "EW-2026-0001", HEUTE + datetime.timedelta(days=300),
                       heute=HEUTE, kdf=dict(n=2 ** 14))
STICK = tmp / "Stick"
STICK.mkdir()
(STICK / AW.DATEI).write_text(json.dumps(AUSWEIS), encoding="utf-8")


def platz(name, kuerzel, pw):
    os.environ["ROHRLASER_ARBEITSPLATZ"] = name
    merk = tmp / name / "Daten" / "rohrlaser.db"
    merk.parent.mkdir(parents=True, exist_ok=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden(kuerzel, pw)
    db = Datenbank(merk)
    offen.append(db)
    return db


def roh(kuerzel, pw):
    """Eigene Verbindung mit dem Login des Mitarbeiters, am Programm vorbei."""
    import psycopg
    merk = datenspeicher.merkdatei_lesen(tmp / "PC-EINS" / "Daten" / "rohrlaser.db")
    z = sb.zugang(tmp / "PC-EINS" / "Daten" / "rohrlaser.db", merk, kuerzel)
    return psycopg.connect(host=z["host"], port=z["port"], dbname=z["datenbank"], user=z["benutzer"], password=pw,
                           sslmode=z["sslmode"], sslrootcert=z["sslrootcert"], autocommit=True)


def abgelehnt(f, *a):
    try:
        f(*a)
    except KeineBerechtigung as e:
        return str(e)
    return ""


try:
    ablage = tmp / "Server" / "Ablage"
    datei = server.einrichten("Testfirma", "PB", PW_PB, ablage_=str(ablage))
    db1 = platz("PC-EINS", "PB", PW_PB)
    assert rollen.benutzer_setzen(db1, "PB", "Patrick", [rollen.ADMIN]) == ""
    assert rollen.benutzer_setzen(db1, "KS", "Karl Schmidt", [rollen.KALKULATION], passwort=PW_KS) == ""
    assert not D.konto_speichern(db1, "KS", rollen=[B.KALK_STANDARD], plus=[], minus=[])
    assert sm.benutzer_server(db1, "KS", "Karl Schmidt", [rollen.KALKULATION]) == ""
    db2 = platz("PC-ZWEI", "KS", PW_KS)
    a1 = db2.angebot_neu(dict(kunde="Becker GmbH (erfunden)"))

    def s1():
        with server.verwalter_verbinden(sb.DATENBANK) as con:
            da = {z[0] for z in con.execute("SELECT rolname FROM pg_roles WHERE rolname LIKE 'rohrlaser_r_%'")}
            assert set(SR.gruppen()) <= da, set(SR.gruppen()) - da
            ks = set(SR.gruppen_lesen(con, "KS"))
            pb = set(SR.gruppen_lesen(con, "PB"))
        assert SR.gruppe("stamm.material") not in ks and SR.gruppe("angebot.loeschen") not in ks, ks
        assert SR.gruppe("angebot.bearbeiten") in ks, "Kunden pflegen gehört zum Angebot"
        assert pb == set(SR.gruppen()), "Verwalter (erster Administrator) hat alle Gruppen"

    fall("S1 Rechtegruppen am Server; Kalkulator ohne Stammdaten/Löschen, Verwalter alle", s1)

    def s2():
        assert "Materialstammdaten" in abgelehnt(db2.neu, "werkstoffe", dict(werkstoff_id="T1", werkstoff="Test", dichte=7.9))
        assert "Angebote löschen" in abgelehnt(db2.angebot_loeschen, a1)
        db2.angebot_aendern(a1, "kunde", "Becker GmbH 2")
        db1.neu("werkstoffe", dict(werkstoff_id="T2", werkstoff="1.4301 Prüf", dichte=7.9))
        b = db1.angebot_neu(dict(kunde="Wegwerf"))
        db1.angebot_loeschen(b)

    fall("S2 Server lehnt Stammdaten und Angebot löschen ohne Gruppe ab; Verwalter darf", s2)

    def s3():
        import psycopg
        with roh("KS", PW_KS) as c:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            for sql in ("INSERT INTO werkstoffe (werkstoff_id, dichte) VALUES ('T3', 7.9)",
                        "DELETE FROM angebote", "UPDATE einstellungen SET wert = wert WHERE name = 'benutzer_rollen'"):
                try:
                    c.execute(sql)
                    raise AssertionError(f"Server hat erlaubt: {sql}")
                except psycopg.errors.InsufficientPrivilege as e:
                    assert "Keine Berechtigung am Server" in str(e), e
            c.execute("UPDATE einstellungen SET wert = wert WHERE name = 'ansicht_thema'")

    fall("S3 eigene Verbindung mit dem Login des Mitarbeiters: Server lehnt trotzdem ab (Backend)", s3)

    def s4():
        import psycopg
        with roh("KS", PW_KS) as c:
            try:
                c.execute(f"SELECT public.{SR.FUNKTION_PFLEGEN}('KS', %s)", (list(SR.gruppen()),))
                raise AssertionError("Mitarbeiter gibt sich selbst Gruppen")
            except psycopg.errors.InsufficientPrivilege:
                pass
            try:
                c.execute(f'GRANT "{SR.gruppe("stamm.material")}" TO rl_ks')
                raise AssertionError("GRANT ohne Verwalter")
            except psycopg.Error:
                pass
        assert "eigenen" in SR.gruppen_setzen(db1, "PB", [])
        assert SR.gruppen_fuer(["gibtsnicht"]) == ()
        with server.verwalter_verbinden(sb.DATENBANK) as con:
            try:
                con.execute(f"SELECT public.{SR.FUNKTION_PFLEGEN}('KS', %s)", (["rohrlaser_r_gibtsnicht"],))
                raise AssertionError("unbekannte Gruppe angenommen")
            except psycopg.Error as e:
                assert "Unbekannte" in str(e), e
                con.rollback()
            assert SR.gruppe("stamm.material") not in SR.gruppen_lesen(con, "KS")

    fall("S4 keine Rechte-Ausweitung: Mitarbeiter kann sich keine Gruppe geben, Verwalter nicht die eigenen", s4)

    def s5():
        assert not D.konto_speichern(db1, "KS", plus=["stamm.material"])
        assert sm.benutzer_server(db1, "KS", "Karl Schmidt", [rollen.KALKULATION]) == ""
        db2.neu("werkstoffe", dict(werkstoff_id="T4", werkstoff="jetzt erlaubt", dichte=7.9))
        assert not D.konto_speichern(db1, "KS", plus=[])
        assert sm.benutzer_server(db1, "KS", "Karl Schmidt", [rollen.KALKULATION]) == ""
        assert abgelehnt(db2.neu, "werkstoffe", dict(werkstoff_id="T5", werkstoff="wieder verboten", dichte=7.9))

    fall("S5 Einzelrecht im Programm geändert: Server-Gruppe folgt beim Speichern des Benutzers", s5)

    def s6():
        z = sb.zugangsdatei_lesen(datei)
        merk = datenspeicher.merkdatei_lesen(tmp / "PC-EINS" / "Daten" / "rohrlaser.db")
        assert z["installation"] and z["installation"] == merk["installation"]
        assert merk["ablage"] == str(ablage)

    fall("S6 Zugangsdatei und Arbeitsplatz kennen Kennung und Ablage des Servers (für den Ausweis)", s6)

    with server.verwalter_verbinden(sb.DATENBANK) as con:
        con.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        KENNUNG = ZS.server_kennung(con)
    gesehen = set()

    def dienst():
        return ZS.bearbeiten(ablage, lambda: server.verwalter_verbinden(sb.DATENBANK), KENNUNG, schluessel=SCH,
                             gesehen=gesehen)

    def s7():
        seed = AW.tresor_oeffnen(AUSWEIS, EPW)
        _, inhalt = AW.pruefen(AUSWEIS, SCH)
        nonce, x = ZS.anfrage_ablegen(ablage, AUSWEIS, seed, inhalt, KENNUNG)
        assert ZS.antwort_lesen(ablage, nonce, x) is None
        assert dienst() == 1
        pw = ZS.antwort_lesen(ablage, nonce, x)
        assert pw and pw not in (ablage / ZS.ORDNER / f"antwort_{nonce}.json").read_text()
        r = sb.anmeldung_pruefen(tmp / "PC-EINS" / "Daten" / "rohrlaser.db", ZS.KUERZEL, pw)
        assert r["recht"] == sb.RECHT_VERWALTER
        with server.verwalter_verbinden(sb.DATENBANK) as con:
            bis = con.execute("SELECT rolvaliduntil FROM pg_roles WHERE rolname = 'rl_entwickler'").fetchone()[0]
            g = set(SR.gruppen_lesen(con, ZS.KUERZEL))
        stunden = (bis - datetime.datetime.now(datetime.timezone.utc)).total_seconds() / 3600
        assert 11.5 < stunden <= 12.01 and g == set(SR.gruppen()), (stunden, g)
        ZS.aufraeumen(ablage, nonce)
        # ein zweites Mal: neues Passwort, das alte gilt nicht mehr
        nonce2, x2 = ZS.anfrage_ablegen(ablage, AUSWEIS, seed, inhalt, KENNUNG)
        dienst()
        pw2 = ZS.antwort_lesen(ablage, nonce2, x2)
        assert pw2 != pw
        try:
            sb.anmeldung_pruefen(tmp / "PC-EINS" / "Daten" / "rohrlaser.db", ZS.KUERZEL, pw)
            raise AssertionError("altes Einmal-Passwort gilt noch")
        except sb.AnmeldeFehler:
            pass
        ZS.aufraeumen(ablage, nonce2)

    fall("S7 Entwickler-Ausweis am Server: Einmal-Passwort für 12 h, alle Rechte, nur der Platz kann es lesen", s7)

    def s8():
        seed = AW.tresor_oeffnen(AUSWEIS, EPW)
        _, inhalt = AW.pruefen(AUSWEIS, SCH)
        # Antwortschlüssel ausgetauscht (jemand will das Passwort für sich): Signatur passt nicht
        nonce, _ = ZS.anfrage_ablegen(ablage, AUSWEIS, seed, inhalt, KENNUNG)
        p = ablage / ZS.ORDNER / f"anfrage_{nonce}.json"
        d = json.loads(p.read_text())
        _, fremd = ZS.anfrage_ablegen(tmp, AUSWEIS, seed, inhalt, KENNUNG)
        from cryptography.hazmat.primitives import serialization
        d["anmeldung"]["antwort_schluessel"] = ZS._b64(fremd.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw))
        p.write_text(json.dumps(d))
        dienst()
        try:
            ZS.antwort_lesen(ablage, nonce, fremd)
            raise AssertionError("ausgetauschter Antwortschlüssel angenommen")
        except ZS.DienstFehler as e:
            assert "nicht echt" in str(e), e
        ZS.aufraeumen(ablage, nonce)
        # andere Installation, zu alt, falsches Passwort am Tresor
        n2, x2 = ZS.anfrage_ablegen(ablage, AUSWEIS, seed, inhalt, "anderer-server")
        n3, x3 = ZS.anfrage_ablegen(ablage, AUSWEIS, seed, inhalt, KENNUNG,
                                    datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5))
        dienst()
        for n, x, text in ((n2, x2, "anderen Installation"), (n3, x3, "zu alt")):
            try:
                ZS.antwort_lesen(ablage, n, x)
                raise AssertionError(f"angenommen: {text}")
            except ZS.DienstFehler as e:
                assert text in str(e), e
            ZS.aufraeumen(ablage, n)
        assert AW.tresor_oeffnen(AUSWEIS, "falsch-falsch-falsch") is None
        # fremder Ausweis (anderer Stammschlüssel)
        anders = Ed25519PrivateKey.generate()
        fremd_aw = AW.erstellen("X", EPW, anders, "K9", "EW-2026-0099", HEUTE + datetime.timedelta(days=30),
                                heute=HEUTE, kdf=dict(n=2 ** 14))
        n4, x4 = ZS.anfrage_ablegen(ablage, fremd_aw, AW.tresor_oeffnen(fremd_aw, EPW), fremd_aw["inhalt"], KENNUNG)
        dienst()
        try:
            ZS.antwort_lesen(ablage, n4, x4)
            raise AssertionError("fremder Ausweis angenommen")
        except ZS.DienstFehler as e:
            assert "Signatur" in str(e), e
        ZS.aufraeumen(ablage, n4)

    fall("S8 abgelehnt: ausgetauschter Antwortschlüssel, anderer Server, alte Anfrage, fremder Ausweis", s8)

    def s9():
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from rohrlaser import server_dialog
        stop = threading.Event()

        def laufen():
            while not stop.is_set():
                dienst()
                stop.wait(0.2)
        t = threading.Thread(target=laufen, daemon=True)
        t.start()
        try:
            merk = tmp / "PC-EINS" / "Daten" / "rohrlaser.db"
            d = server_dialog.AnmeldeDialog(None, merk)
            assert d.entwickler_knopf.text() == "Mit Entwickler-Ausweis …"
            assert not d.entwickler("falsch-falsch-falsch", [STICK], 5, SCH) and "falsch" in d.fehler.text()
            assert not d.entwickler(EPW, [tmp / "leer"], 5, SCH) and "USB-Stick" in d.fehler.text()
            assert d.entwickler(EPW, [STICK], 15, SCH), d.fehler.text()
            assert sb.angemeldet() == ZS.KUERZEL and d.ergebnis["recht"] == sb.RECHT_VERWALTER
            assert not list((ablage / ZS.ORDNER).glob("*.json")), "Anfrage und Antwort weggeräumt"
            d.close()
        finally:
            stop.set()
            t.join(5)
            app.processEvents()

    fall("S9 Server-Anmeldefenster: Mit Entwickler-Ausweis vom Stick, ohne Passwort am Server", s9)

    def s10():
        from rohrlaser import server_rechnen
        aufrufe = []
        r = server_rechnen.Rechner(lambda: server.verwalter_verbinden(sb.DATENBANK), ablage, ["x"], "0",
                                   ausgabe=lambda *_: None, nebenbei=lambda: aufrufe.append(1))
        r.con = None
        try:
            r.nebenbei()
        finally:
            pass
        assert aufrufe == [1]
        assert "nebenbei" in server_rechnen.Rechner.einmal.__code__.co_names

    fall("S10 Server-Dienst bearbeitet Entwickler-Anfragen in jeder Runde (Rechner.nebenbei)", s10)
finally:
    for db in offen:
        try:
            db.schliessen()
        except Exception:       # noqa: BLE001
            pass
    try:
        server.stoppen()
    except Exception as e:      # noqa: BLE001
        print("Server stoppen:", e)

if fehler:
    print("FEHLER:", *fehler, sep="\n  ")
    sys.exit(1)
print("OK: Zugangssystem Paket E Teil 2 (Rechte am Server, Entwickler-Anmeldedienst)")
