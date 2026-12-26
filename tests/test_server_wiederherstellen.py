"""Server wiederherstellen (Plan „Serverbetrieb robuster“, Paket S8, Patrick 25.12.2026).

Prüft mit echtem zentralem Server (alter Server A, neuer leerer Server-Ordner B):
- Sicherungsordner prüfen: neueste gute Sicherung, Basis vor dem Zeitpunkt, WAL-Archiv; klare Fehler (kein Ordner,
  Zeitpunkt vor der ersten Basis);
- Assistent Variante „Server wiederherstellen“ auf leerem Ordner mit Zeitpunkt: Zeilen bis zum Zeitpunkt da, danach
  nicht; Ablage aus der Sicherung; Zertifikate und Zugangsdatei wie am alten Server (Fingerabdruck gleich, die
  Arbeitsplätze verbinden sich ohne neue Zugangsdatei); Mitarbeiter-Login aus der Sicherung meldet sich mit seinem
  alten Passwort an; Sicherungskennwort wieder gesetzt; Sicherung des neuen Stands mit Probe; Sicherungsordner
  unverändert (nur gelesen);
- falsches Sicherungskennwort: Abbruch vor jeder Änderung an der Datenbank;
- Fenster: Seite „Aus der Sicherung“ nur in dieser Variante, Befund des Ordners.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_wiederherstellen.py
"""
import datetime
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import pg_lokal, server_assistent as sa, server_betrieb as sb, server_sicherung as ss  # noqa: E402
from rohrlaser import server_wal as sw, server_wiederherstellen as swh  # noqa: E402


def ok(text):
    print("OK     " + text)


if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def schreiben(server, *texte):
    with server.programm_verbinden() as con:
        for t in texte:
            con.execute("INSERT INTO wal_probe (t) VALUES (%s)", (t,))


def zeilen(server):
    with server.programm_verbinden() as con:
        return [r[0] for r in con.execute("SELECT t FROM wal_probe ORDER BY id")]


def stand(o):
    return sorted((str(p.relative_to(o)), p.stat().st_size, p.stat().st_mtime_ns) for p in Path(o).rglob("*")
                  if p.is_file())


tmp = Path(tempfile.mkdtemp())
PW, PW_AB, PW_NEU, KW = "Geheim-PB-123", "Geheim-AB-456", "Neu-PB-789xyz", "Sicherungs-Kennwort-1"
nas = tmp / "NAS"
alt = sb.ZentralerServer(tmp / "Alt", port=freier_port(), namen=("rohrlaser-srv",))
neu_ordner = tmp / "Neu"
port_neu = freier_port()
try:
    # ------------------------------------------------------------------ alter Server mit Sicherung, Basis, WAL
    alt.einrichten("Testfirma", "PB", PW)
    alt.sicherungskennwort_setzen(KW)
    with alt.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
    with alt.programm_verbinden() as con:
        con.execute("CREATE TABLE wal_probe (id serial PRIMARY KEY, t text)")
    ss.ziel2_setzen(alt, nas)
    (alt.ablage_ordner() / "Angebote" / "2026-00001 Kunde").mkdir(parents=True)
    (alt.ablage_ordner() / "Angebote" / "2026-00001 Kunde" / "Angebot.pdf").write_bytes(b"%PDF alt")
    schreiben(alt, "vor Sicherung")
    erg_s = ss.sichern(alt, melden=None)
    assert erg_s.get("gut", True) and ss.sicherungen_in(nas), "Sicherung am zweiten Ziel"
    b = sw.basis_sichern(alt, melden=None)
    assert b["gut"] and Path(b["ordner"]).parent == nas / sw.BASIS
    schreiben(alt, "A1", "A2")
    time.sleep(1.5)
    zeitpunkt = datetime.datetime.now().replace(microsecond=0)
    time.sleep(1.5)
    schreiben(alt, "B1")
    with alt.verwalter_verbinden() as con:
        letzte = con.execute("SELECT pg_walfile_name(pg_switch_wal())").fetchone()[0]
    # warten, bis genau die Datei mit B1 (nach dem Zeitpunkt) am zweiten Ziel liegt; die erste kopierte Datei
    # reicht nicht: ohne einen Eintrag nach dem Zeitpunkt endet die Rücksicherung vor dem Ziel (CI-Wackler)
    ende = time.monotonic() + 60
    while time.monotonic() < ende and not (nas / sw.ZIEL2_WAL / letzte).exists():
        sw.weitergeben(alt)
        time.sleep(0.3)
    assert (nas / sw.ZIEL2_WAL / letzte).exists(), f"WAL {letzte} am zweiten Ziel"
    fp_alt = sb.fingerabdruck(alt.ca_pem())
    zugang_alt = (alt.daten / sb.ZUGANG_DATEI).read_bytes()
    alt.stoppen()                                  # Rechner „defekt“
    ok("alter Server: Sicherung, Basissicherung und WAL am zweiten Ziel (NAS), dann ausgefallen")

    # ------------------------------------------------------------------ Sicherungsordner prüfen
    bef = swh.pruefen(nas)
    assert not bef["fehler"] and bef["sicherung"] and bef["zeitpunkt"] is None, bef
    bef = swh.pruefen(nas, zeitpunkt.strftime("%Y-%m-%d %H:%M:%S"))
    assert not bef["fehler"] and bef["basis"] and bef["wal"] >= 1, bef
    assert "Basissicherung" in swh.text(bef)
    assert swh.pruefen(tmp / "gibt-es-nicht")["fehler"]
    assert any("keine Basissicherung" in f for f in swh.pruefen(nas, "2020-01-01 10:00")["fehler"])
    ok("Sicherungsordner prüfen: neueste Sicherung, Basis vor dem Zeitpunkt, WAL; Fehler bei fehlendem Ordner und "
       "Zeitpunkt vor der ersten Basis")
    vorher_nas = stand(nas)

    def angaben(**w):
        a = sa.Angaben(variante="wiederherstellen", ordner=str(neu_ordner), admin="PB", admin_passwort=PW_NEU,
                       adressen=["rohrlaser-srv", "127.0.0.1"], port=port_neu, quelle=str(nas),
                       sicherungs_kennwort=KW, zeitpunkt=zeitpunkt.strftime("%Y-%m-%d %H:%M:%S"),
                       firewall=False, freigabe=False, dienst=False, nur_angemeldet=True, konto="FIRMA\\pb")
        for k, v in w.items():
            setattr(a, k, v)
        return a

    assert sa.pruefen(angaben()) == [], sa.pruefen(angaben())
    assert any(f.startswith("Sicherungskennwort") for f in sa.pruefen(angaben(sicherungs_kennwort="")))
    titel = [x.titel for x in sa.schritte(angaben())]
    arten = [x.art for x in sa.schritte(angaben())]
    assert arten[:3] == ["pruefen", "server", "zurueck"] and "daten" not in arten, arten
    assert any("Sicherung des wiederhergestellten Stands" in t for t in titel), titel

    # ------------------------------------------------------------------ falsches Kennwort: nichts eingespielt
    erg_f = sa.ausfuehren(angaben(sicherungs_kennwort="falsch-falsch-1"), melden=lambda t: None,
                          windows=lambda c: "")
    assert not erg_f["gut"] and erg_f["fehler_nr"] == 3, erg_f["schritte"]
    srv = sb.ZentralerServer(neu_ordner, port=port_neu)
    with srv.verwalter_verbinden(sb.DATENBANK) as con:
        assert con.execute("SELECT to_regclass('public.wal_probe')").fetchone()[0] is None, "nichts eingespielt"
    ok("falsches Sicherungskennwort: Abbruch beim Einspielen, bevor die Datenbank geändert ist")

    # ------------------------------------------------------------------ Wiederherstellen mit Zeitpunkt
    t0 = time.perf_counter()
    protokoll = []
    erg = sa.ausfuehren(angaben(), melden=protokoll.append, windows=lambda c: "", ab=3)
    dauer = time.perf_counter() - t0
    assert erg["gut"], (erg["schritte"], protokoll[-30:])
    srv = sb.ZentralerServer(neu_ordner, port=port_neu)
    assert zeilen(srv) == ["vor Sicherung", "A1", "A2"], zeilen(srv)
    assert erg["fingerabdruck"] == fp_alt, "Zertifikat wie am alten Server"
    assert (srv.daten / sb.ZUGANG_DATEI).read_bytes() == zugang_alt, "Zugangsdatei wie am alten Server"
    assert (srv.ablage_ordner() / "Angebote" / "2026-00001 Kunde" / "Angebot.pdf").read_bytes() == b"%PDF alt"
    assert srv.sicherungskennwort() == KW
    assert any(x["anlass"] == "Wiederherstellung" and x["gut"] for x in ss.sicherungen(srv)), ss.sicherungen(srv)
    import psycopg
    with psycopg.connect(host="127.0.0.1", port=port_neu, user="rl_ab", password=PW_AB, dbname=sb.DATENBANK,
                         sslmode="require", connect_timeout=10) as con:
        assert con.execute("SELECT current_user").fetchone()[0] == "rl_ab"
    jetzt_nas = stand(nas)
    assert all(x in jetzt_nas for x in vorher_nas), "Sicherungsordner wurde verändert"
    text = Path(erg["protokoll"]).read_text(encoding="utf-8")
    assert PW_NEU not in text and KW not in text, "Protokoll ohne Kennwörter"
    ok(f"Server wiederhergestellt auf leerem Ordner mit Zeitpunkt {zeitpunkt:%H:%M:%S} in {dauer:.0f} s: Zeilen "
       "davor da, danach nicht; Ablage, Zertifikat und Zugangsdatei wie vorher; Mitarbeiter-Login mit altem "
       "Passwort; Sicherungskennwort gesetzt; neue Sicherung mit Probe; NAS nur gelesen; Protokoll ohne Kennwörter")

    # ------------------------------------------------------------------ Fenster
    from PySide6.QtWidgets import QApplication
    from rohrlaser import server_assistent_fenster as saf
    app = QApplication.instance() or QApplication([])
    fen = saf.Assistent(sa.Angaben(variante="wiederherstellen"))
    if fen is not None:
        fen.varianten.button(list(sa.VARIANTEN).index("wiederherstellen")).setChecked(True)
        assert saf.SEITEN["wiederherstellen"].count(8) == 1 and 4 not in saf.SEITEN["wiederherstellen"]
        assert fen.page(8) is fen.s_quelle
        fen.f_quelle.setText(str(nas))
        fen._quelle_zeigen()
        assert "Sicherung:" in fen.f_quelle_text.text(), fen.f_quelle_text.text()
        a = fen.angaben()
        assert a.variante == "wiederherstellen" and a.quelle == str(nas) and not a.erste_sicherung
        fen.close()
        from rohrlaser import server_verwaltung_fenster as svf
        jetzt = datetime.datetime.now().astimezone()
        wal = dict(an=True, basis_ab=(jetzt - datetime.timedelta(days=2)).isoformat(), ordner="D:\\RohrlaserServer")
        e = svf.zeitpunkt_pruefen((jetzt - datetime.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"), wal)
        assert e["befehl"] and "--zeitpunkt" in e["befehl"] and '--ordner "D:\\RohrlaserServer"' in e["befehl"], e
        assert "Zukunft" in svf.zeitpunkt_pruefen((jetzt + datetime.timedelta(hours=1)).strftime("%Y-%m-%d %H:%M"),
                                                  wal)["fehler"]
        assert "keine Basissicherung" in svf.zeitpunkt_pruefen("2020-01-01 10:00", wal)["fehler"]
        assert "JJJJ-MM-TT" in svf.zeitpunkt_pruefen("gestern", wal)["fehler"]
        assert "nicht an" in svf.zeitpunkt_pruefen("2026-12-01 10:00", dict(wal, an=False))["fehler"]
        dlg = svf.ZeitpunktDialog(None, wal)
        dlg.feld.setText((jetzt - datetime.timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M"))
        assert dlg.ergebnis.toPlainText().startswith("Rohrlaser-Angebotskalkulation.exe --server zurueckholen")
        dlg.close()
        ok("Serververwaltung → Sicherungen → „Auf Zeitpunkt zurückholen …“: Zeitpunkt gegen das WAL-Archiv geprüft, "
           "Befehl für den Server-Rechner zum Kopieren, ändert nichts")
        ok("Fenster: Seite „Aus der Sicherung“ nur in der Variante Wiederherstellen, zeigt den Befund des Ordners")
    else:
        raise AssertionError("Assistent-Fenster nicht gefunden")
finally:
    for s in (alt, sb.ZentralerServer(neu_ordner, port=port_neu)):
        try:
            s.stoppen()
        except Exception:       # noqa: BLE001
            pass
print("alle Prüfungen bestanden")
