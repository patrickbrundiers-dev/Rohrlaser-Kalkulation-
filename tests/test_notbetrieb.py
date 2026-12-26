"""Plan B bei Server- oder Netzausfall (Patrick 02.12.2026): Notbetrieb mit lokalem Spiegel, Offline-Anmeldung 14 Tage.

Mit echtem zentralem Server (ZentralerServer, eigener Ordner, freier Port):
- Spiegel: pg_dump vom Server mit dem Login des Mitarbeiters (TLS verify-full), geprüft, Angaben mit Prüfsumme;
- Offline-Anmeldung: richtig/falsch, Sperre nach 5 Fehlversuchen, Ablauf nach 14 Tagen, fremdes Kürzel, vergessen;
- Notbetrieb anlegen bei ausgeschaltetem Server (Szenario A): Daten wie am Server, Einstellungen dieses Platzes,
  vorläufige Nummern, Speichern, Schließen und wieder Öffnen (nichts verloren), vorhandene Notbetriebs-DB wird nie
  durch einen neueren Spiegel ersetzt;
- Rückübertragung (Szenarien B und D): neu, geändert, am Server parallel geändert = Konflikt (beide Fassungen
  abgelegt, nichts überschrieben), offline gelöscht = nur gemeldet, Wiederholung = genau einmal (idempotent),
  Entscheidung "als neues Angebot", Abschluss nach Erledigt (nichts gelöscht);
- Netz-Zeitlimits: TCP-Keepalives an jeder PostgreSQL-Verbindung, Ordnerprüfung mit Zeitlimit, Speicherwarnung.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme wird der Serverteil übersprungen.

Aufruf: python tests/test_notbetrieb.py
"""
import datetime
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)      # echter zentraler Server, nicht der Prüfserver
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import db_verbindung, netzpfad, notbetrieb as nb  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen)


def ok(text):
    print("OK     " + text)


# ------------------------------------------------------------------ ohne Server: Zeitlimits und Speicher
assert db_verbindung.NETZ_ZEITLIMITS["keepalives"] == 1 and db_verbindung.NETZ_ZEITLIMITS["tcp_user_timeout"] <= 30_000
quelle = (HIER.parent / "programm" / "rohrlaser" / "db_verbindung.py").read_text(encoding="utf-8")
assert "**NETZ_ZEITLIMITS" in quelle
assert "**db_verbindung.NETZ_ZEITLIMITS" in (HIER.parent / "programm" / "rohrlaser" / "server_betrieb.py").read_text(
    encoding="utf-8")
haengt = threading.Event()
t0 = time.perf_counter()
assert netzpfad.ist_ordner(r"\\srv\weg", zeitlimit_s=0.2, pruefen=lambda p: haengt.wait(5)) is False
assert time.perf_counter() - t0 < 1.0, "Ordnerprüfung hält fest"
t0 = time.perf_counter()
assert netzpfad.ist_ordner(r"\\srv\weg", zeitlimit_s=0.2, pruefen=lambda p: True) is False, "zweiter Faden gestartet"
assert time.perf_counter() - t0 < 0.6
haengt.set()
time.sleep(0.05)
assert netzpfad.ist_ordner(r"\\srv\weg", zeitlimit_s=1, pruefen=lambda p: True) is True
assert netzpfad.ist_ordner(tempfile.gettempdir()) is True
# Fix 03.12.2026: läuft eine Prüfung desselben Pfads schon (anderer Faden), wartet der zweite Aufruf auf ihr Ergebnis
ergebnisse = []
faeden = [threading.Thread(target=lambda: ergebnisse.append(netzpfad.ist_ordner(
    r"\\srv\langsam", zeitlimit_s=2, pruefen=lambda p: time.sleep(0.3) or True))) for _ in range(5)]
for f in faeden:
    f.start()
for f in faeden:
    f.join()
assert ergebnisse == [True] * 5, ergebnisse
ok("Netz-Zeitlimits: Keepalives/tcp_user_timeout an PostgreSQL, Ordnerprüfung kehrt nach Zeitlimit zurück, "
   "höchstens ein hängender Prüf-Faden je Pfad")


class _Belegt:
    def __init__(self, gb):
        self.free = gb * 1024 ** 3


frei = [10.0]
m = nb.SpeicherMelder("/daten", belegung=lambda p: _Belegt(frei[0]))
assert m.pruefen() is None
frei[0] = 1.5
text, fehler = m.pruefen()
assert "knapp" in text and not fehler
assert m.pruefen() is None, "gleiche Stufe nicht noch einmal melden"
frei[0] = 0.4
text, fehler = m.pruefen()
assert fehler and "nichts automatisch gelöscht" in text
frei[0] = 8
assert m.pruefen() is None
assert nb.speicher_pruefen("/gibt/es/nicht/xyz", belegung=lambda p: (_ for _ in ()).throw(OSError()))[0] == nb.UNBEKANNT
ok("Speicherplatz: Hinweis unter 2 GB, Fehler unter 1 GB, je Stufe einmal")

# ------------------------------------------------------------------ Offline-Anmeldung (ohne Server)
daten0 = Path(tempfile.mkdtemp()) / "Daten"
jetzt = datetime.datetime(2026, 12, 2, 8, 0)
nb.anmeldung_merken(daten0, "ab", "Geheim-AB-456", "bearbeiten", "Testfirma", "Anna", jetzt=jetzt)
roh = (daten0 / nb.ORDNER / nb.ANMELDUNG).read_text(encoding="utf-8")
assert "Geheim-AB-456" not in roh, "Passwort im Klartext"
a = nb.anmeldung_pruefen(daten0, "AB", "Geheim-AB-456", jetzt=jetzt)
assert a["recht"] == "bearbeiten" and a["kuerzel"] == "AB"
for falsch in range(nb.SPERRE_NACH):
    try:
        nb.anmeldung_pruefen(daten0, "AB", "falsch", jetzt=jetzt)
        raise AssertionError("falsches Passwort angenommen")
    except nb.OfflineAnmeldeFehler:
        pass
try:
    nb.anmeldung_pruefen(daten0, "AB", "Geheim-AB-456", jetzt=jetzt + datetime.timedelta(seconds=10))
    raise AssertionError("Sperre wirkt nicht")
except nb.OfflineAnmeldeFehler as e:
    assert "gesperrt" in str(e)
assert nb.anmeldung_pruefen(daten0, "AB", "Geheim-AB-456", jetzt=jetzt + datetime.timedelta(minutes=2))
assert nb.anmeldung_pruefen(daten0, "AB", "Geheim-AB-456", jetzt=jetzt + datetime.timedelta(days=13))
try:        # Systemaudit SYS-015: Uhr zurückgestellt (nach einer Anmeldung am 13. Tag) verlängert nichts
    nb.anmeldung_pruefen(daten0, "AB", "Geheim-AB-456", jetzt=jetzt + datetime.timedelta(days=2))
    raise AssertionError("zurückgestellte Uhr angenommen")
except nb.OfflineAnmeldeFehler as e:
    assert "Uhr dieses PCs steht zurück" in str(e), e
try:
    nb.anmeldung_pruefen(daten0, "AB", "Geheim-AB-456", jetzt=jetzt + datetime.timedelta(days=14, minutes=1))
    raise AssertionError("abgelaufene Offline-Anmeldung angenommen")
except nb.OfflineAnmeldeFehler as e:
    assert "abgelaufen" in str(e) and "bleiben erhalten" in str(e)
try:
    nb.anmeldung_pruefen(daten0, "XY", "egal", jetzt=jetzt)
    raise AssertionError("unbekanntes Kürzel angenommen")
except nb.OfflineAnmeldeFehler as e:
    assert "noch nie" in str(e)
daten_l = Path(tempfile.mkdtemp()) / "Daten"     # SYS-015: spätestes Datum der Lizenz dieses PCs zählt mit
nb.anmeldung_merken(daten_l, "AB", "Geheim-AB-456", "bearbeiten", jetzt=jetzt)
from rohrlaser import lizenz  # noqa: E402
(daten_l / lizenz.ORDNER).mkdir(parents=True, exist_ok=True)
lizenz.zeit_merken(daten_l / lizenz.ORDNER, (jetzt + datetime.timedelta(days=20)).date())
try:
    nb.anmeldung_pruefen(daten_l, "AB", "Geheim-AB-456", jetzt=jetzt + datetime.timedelta(days=1))
    raise AssertionError("Uhr vor dem Lizenzdatum angenommen")
except nb.OfflineAnmeldeFehler as e:
    assert "steht zurück" in str(e), e
assert set(nb.offline_bekannt(daten0, jetzt)) == {"AB"}
assert nb.offline_bekannt(daten0, jetzt + datetime.timedelta(days=15)) == {}
nb.anmeldung_vergessen(daten0, "ab")
assert nb.offline_bekannt(daten0, jetzt) == {}
ok(f"Offline-Anmeldung: Prüfwert statt Passwort, Sperre nach {nb.SPERRE_NACH} Fehlversuchen, gültig "
   f"{nb.GUELTIG_TAGE} Tage, nur bekannte Kürzel, gesperrte vergessen, zurückgestellte Uhr abgewiesen (SYS-015)")

# ------------------------------------------------------------------ mit echtem Server
if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen (Serverteil): initdb läuft nicht als root")
    sys.exit(0)
from rohrlaser import datenspeicher, nummern, pg_lokal, server_betrieb as sb  # noqa: E402

try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen (Serverteil): keine PostgreSQL-Programme")
    sys.exit(0)
from rohrlaser.datenbank import Datenbank  # noqa: E402


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp())
PW_PB, PW_AB = "Geheim-PB-123", "Geheim-AB-456"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []
try:
    zdatei = server.einrichten("Testfirma", "PB", PW_PB)
    z = sb.zugangsdatei_lesen(zdatei)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"
    merk1 = tmp / "Platz1" / "Daten" / "rohrlaser.db"
    merk1.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk1, z, adresse="127.0.0.1")
    sb.anmelden("PB", PW_PB)
    db1 = Datenbank(merk1)
    offen.append(db1)
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-ZWEI"
    daten2 = tmp / "Platz2" / "Daten"
    merk2 = daten2 / "rohrlaser.db"
    merk2.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk2, z, adresse="127.0.0.1")
    sb.anmelden("AB", PW_AB)
    db2 = Datenbank(merk2)
    offen.append(db2)
    nr = {}
    ids = {}
    for name in ("A1", "A2", "A3"):
        ids[name] = db2.angebot_neu(dict(kunde=f"Kunde {name}", nummer=nummern.neue_nummer(db2), bearbeiter="AB"))
        nr[name] = db2.angebot(ids[name])["nummer"]
    db2.einstellung_setzen("step_ordner", "C:/AB-Platz/STEP")      # Wert je Arbeitsplatz
    uid = {n: str(db2.con.execute("SELECT uid FROM angebote WHERE id=?", (i,)).fetchone()[0]) for n, i in ids.items()}

    # ------------------------------------------------------------------ Spiegel
    t0 = time.perf_counter()
    vorb = nb.spiegel_vorbereiten(db2)
    assert vorb["umgebung"].get("PGSSLMODE") == "verify-full" and vorb["umgebung"].get("PGSSLROOTCERT")
    sp = nb.spiegel_schreiben(daten2, vorb)
    t_spiegel = time.perf_counter() - t0
    p, meta = nb.spiegel_neuester(daten2)
    assert p == sp and meta["kuerzel"] == "AB" and meta["platz"] == "PC-ZWEI" and meta["sha256"]
    for _ in range(3):
        time.sleep(1.1)
        nb.spiegel_schreiben(daten2, vorb)
    assert len(nb.spiegel_liste(daten2)) == nb.SPIEGEL_BEHALTEN
    assert len(list((daten2 / nb.ORDNER / nb.SPIEGEL).glob("*.pgdump"))) == nb.SPIEGEL_BEHALTEN
    ok(f"Spiegel: pg_dump vom Server mit Login des Mitarbeiters über TLS verify-full ({t_spiegel:.1f} s), "
       f"Prüfsumme, {nb.SPIEGEL_BEHALTEN} behalten")
    nb.anmeldung_merken(daten2, "AB", PW_AB, sb.RECHT_BEARBEITEN, "Testfirma")

    # S2 (25.12.2026): Server fällt im laufenden Programm aus -> nach 2 Minuten Notbetrieb anbieten, Wechsel ohne
    # Neustart (Hauptfenster schließt sich, __main__ öffnet es im Notbetrieb neu)
    from PySide6.QtWidgets import QApplication
    from rohrlaser import server_dialog, verbindung_waechter as vw
    from rohrlaser.fenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    fw = Hauptfenster(db2, stumm=True)
    meld = []
    fw.meldung = lambda t, fehler=False, aktion=None, **k: meld.append((t, aktion))
    server.stoppen()
    w = vw.Waechter.__new__(vw.Waechter)
    w.f, w.weg = fw, False
    w.pruefen()
    assert w.weg and w.weg_seit is not None and not w.angeboten, meld
    w.pruefen()
    assert not w.angeboten, "vor 2 Minuten noch nicht angeboten"
    w.weg_seit -= vw.NOTBETRIEB_NACH_S + 1
    w.pruefen()
    assert w.angeboten and meld[-1][1][0] == "Im Notbetrieb weiterarbeiten …", meld[-1]
    n = len(meld)
    w.pruefen()
    assert len(meld) == n, "je Ausfall einmal"
    t0 = time.perf_counter()
    assert server_dialog.notbetrieb_wechseln(fw, fragen=False)
    t_wechsel = time.perf_counter() - t0
    assert fw.wechsel["notbetrieb"]["kuerzel"] == "AB" and not fw.isVisible()
    assert unter(t_wechsel, 15), f"Schließen wartete {t_wechsel:.1f} s auf den toten Server"
    ok(f"Server fällt im Betrieb aus: nach {vw.NOTBETRIEB_NACH_S} s Knopf „Im Notbetrieb weiterarbeiten …“ (einmal), "
       f"Wechsel mit der laufenden Anmeldung ohne Neustart, Fenster zu in {t_wechsel:.1f} s")
    try:
        db2.schliessen()
    except Exception:       # noqa: BLE001 - Verbindung beim Wechsel schon geschlossen
        pass
    offen.remove(db2)
    sb.abmelden()

    # ------------------------------------------------------------------ Szenario A: Server aus
    server.stoppen()
    sb.anmelden("AB", PW_AB)
    try:
        Datenbank(merk2)
        raise AssertionError("Server aus und trotzdem geöffnet")
    except db_verbindung.VerbindungWeg:
        pass
    sb.abmelden()
    assert nb.moeglich(daten2) and nb.zustand(daten2) is None
    assert nb.anmeldung_pruefen(daten2, "AB", PW_AB)["recht"] == sb.RECHT_BEARBEITEN
    t0 = time.perf_counter()
    zst = nb.anlegen(daten2, "AB", "PC-ZWEI")
    t_anlegen = time.perf_counter() - t0
    assert set(zst["basis"]) == set(uid.values()) and zst["kuerzel"] == "AB"
    nbdb = nb.oeffnen(daten2)
    assert nb.aktiv(nbdb) and nbdb.server is None
    assert {a["nummer"] for a in nbdb.angebote()} == set(nr.values()), "Daten wie am Server"
    assert nbdb.einstellung("step_ordner") == "C:/AB-Platz/STEP", "Einstellung dieses Platzes"
    assert nbdb.einstellung("benutzer_kuerzel") == "AB"
    assert not nbdb.con.execute("SELECT 1 FROM einstellungen WHERE name LIKE '@%'").fetchone()
    vorl = nummern.neue_nummer(nbdb)
    assert nummern.vorlaeufig(vorl) and vorl.startswith("V-AB-"), vorl
    n1 = nbdb.angebot_neu(dict(kunde="Neu im Notbetrieb", nummer=vorl, bearbeiter="AB"))
    n1f = nbdb.angebot_fassung(n1)              # Fassung V-AB-1-2: Familie bekommt gemeinsam die endgültige Nummer
    assert nbdb.angebot(n1f)["nummer"] == vorl + "-2"
    id_nb = {a["nummer"]: a["id"] for a in nbdb.angebote()}
    with nbdb.con:
        nbdb.con.execute("UPDATE angebote SET kunde=? WHERE id=?", ("Kunde A1 offline geändert", id_nb[nr["A1"]]))
        nbdb.con.execute("UPDATE angebote SET kunde=? WHERE id=?", ("Kunde A2 offline", id_nb[nr["A2"]]))
        nbdb.con.execute("DELETE FROM angebote WHERE id=?", (id_nb[nr["A3"]],))
    # S7: offline Stammdaten und eine Einstellung geändert, Angebots-PDF in der lokalen Ablage erzeugt
    from rohrlaser import kunden_daten
    kunden_daten.anlegen(nbdb, dict(kundennr="K-S7", name="Offline Kunde GmbH"))
    nbdb.einstellung_setzen("step_ordner", "C:/AB-Platz/STEP-offline")
    lokal_ablage = tmp / "LokalAblage"
    (lokal_ablage / f"{vorl} Neu im Notbetrieb" / "Fassung 2").mkdir(parents=True)
    (lokal_ablage / f"{vorl} Neu im Notbetrieb" / "Angebot.pdf").write_bytes(b"%PDF offline")
    (lokal_ablage / f"{vorl} Neu im Notbetrieb" / "Fassung 2" / "Angebot-2.pdf").write_bytes(b"%PDF offline 2")
    ae = nb.aenderungen(nbdb)
    arten = {a["nummer"]: a["art"] for a in ae["angebote"]}
    assert arten == {vorl: nb.NEU, vorl + "-2": nb.NEU, nr["A1"]: nb.GEAENDERT, nr["A2"]: nb.GEAENDERT, nr["A3"]: nb.GELOESCHT}, arten
    assert nb.offen(nbdb) == 4
    nbdb.schliessen()
    datenspeicher.alle_stoppen()
    nbdb = nb.oeffnen(daten2)       # Neustart: alles da
    assert nbdb.angebot(n1)["kunde"] == "Neu im Notbetrieb" and nb.offen(nbdb) == 4
    # Oberfläche im Notbetrieb: Statusanzeige mit Klartext, keine Umstellung der Betriebsart
    from PySide6.QtWidgets import QApplication
    from rohrlaser import notbetrieb_fenster, server_dialog
    from rohrlaser.fenster import Hauptfenster
    app = QApplication.instance() or QApplication([])
    nbdb.notbetrieb = dict(nbdb.notbetrieb, recht=sb.RECHT_BEARBEITEN)
    f = Hauptfenster(nbdb, stumm=True)
    assert f.anmeldung_beim_start()
    knopf = notbetrieb_fenster.einrichten(f)
    assert knopf is not None and "NOTBETRIEB" in knopf.text() and "4 nicht übertragen" in knopf.text(), knopf.text()
    kurz, _farbe, zeilen = notbetrieb_fenster.zustand(f)
    assert any("Übertragung ausstehend: 4" in z for z in zeilen) and any("Offline-Anmeldung" in z for z in zeilen)
    assert "vorläufige Nummer" in notbetrieb_fenster.start_hinweis(nbdb)
    text = f.datenspeicher_anzeigen()
    assert text
    f.close()
    f.deleteLater()
    app.processEvents()
    assert "Notbetrieb von AB" in server_dialog.notbetrieb_hinweis(daten2)
    try:
        nb.anmeldung_merken(daten2, "PB", PW_PB, sb.RECHT_VERWALTER)
        server_dialog.notbetrieb_anmelden(daten2, "PB", PW_PB)
        raise AssertionError("fremder Notbetrieb geöffnet")
    except nb.NotbetriebFehler as e:
        assert "gehört AB" in str(e)
    nb.anmeldung_vergessen(daten2, "PB")
    assert server_dialog.notbetrieb_anmelden(daten2, "AB", PW_AB)["kuerzel"] == "AB"
    ok("Oberfläche Notbetrieb: Statusanzeige NOTBETRIEB mit Zahl der nicht übertragenen Angebote, Hinweise, "
       "Notbetrieb gehört einem Kürzel")
    nbdb = nb.oeffnen(daten2)
    nbdb.schliessen()
    assert nb.anlegen(daten2, "AB")["angelegt"] == zst["angelegt"], "vorhandene Notbetriebs-DB ersetzt"
    ok(f"Szenario A Server aus: Notbetrieb aus Spiegel ({t_anlegen:.1f} s), Daten und Platz-Einstellungen wie am "
       f"Server, vorläufige Nummer {vorl}, Neustart ohne Verlust, vorhandene Notbetriebs-DB bleibt")

    # ------------------------------------------------------------------ Server wieder da, Kollege ändert A2
    server.starten()
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"
    db1.con.execute("SELECT 1").fetchone()        # Lesen baut die abgebrochene Verbindung neu auf
    with db1.con:
        db1.con.execute("UPDATE angebote SET kunde=? WHERE nummer=?", ("Kunde A2 am Server geändert", nr["A2"]))
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-ZWEI"
    sb.anmelden("AB", PW_AB)
    db2 = Datenbank(merk2)
    offen.append(db2)
    f2 = Hauptfenster(db2, stumm=True)
    knopf = notbetrieb_fenster.einrichten(f2)
    assert "Übertragung ausstehend" in knopf.text(), knopf.text()
    f2.notbetrieb_spiegel["zeit"] = None
    assert notbetrieb_fenster.spiegel_faellig(f2)
    db2.einstellung_setzen("notbetrieb_spiegel_std", 0)
    assert not notbetrieb_fenster.spiegel_faellig(f2), "Spiegel abschaltbar"
    db2.einstellung_setzen("notbetrieb_spiegel_std", 2)
    t = notbetrieb_fenster.spiegel_starten(f2)
    assert t is not None
    t.join(60)
    assert not f2.notbetrieb_spiegel["fehler"], f2.notbetrieb_spiegel
    assert not notbetrieb_fenster.spiegel_faellig(f2), "gleich wieder fällig"
    f2.close()
    f2.deleteLater()
    app.processEvents()
    ok("Oberfläche Serverbetrieb: Hinweis Übertragung ausstehend, Spiegel im Hintergrund, Abstand einstellbar (0 = aus)")
    nbdb = nb.oeffnen(daten2)
    b = nb.uebertragen(daten2, nbdb, db2)
    assert len(b["neu"]) == 2 and not any(nummern.vorlaeufig(x) for x in b["neu"]), b
    grund = min(b["neu"], key=len)
    assert sorted(b["neu"]) == [grund, grund + "-2"], b
    assert b["ersetzt"] == [nr["A1"]] and b["geloescht"] == [nr["A3"]], b
    assert [k["nummer"] for k in b["konflikt"]] == [nr["A2"]] and not b["fertig"], b
    assert len(b["konflikt"][0]["dateien"]) == 2 and all(Path(f).is_file() for f in b["konflikt"][0]["dateien"])
    am_server = {a["nummer"]: a for a in db2.angebote()}
    assert am_server[nr["A1"]]["kunde"] == "Kunde A1 offline geändert"
    assert am_server[nr["A2"]]["kunde"] == "Kunde A2 am Server geändert", "Konflikt still überschrieben"
    assert nr["A3"] in am_server, "offline gelöscht darf am Server nicht löschen"
    assert am_server[grund]["kunde"] == "Neu im Notbetrieb"
    fam = dict(db2.con.execute("SELECT nummer, fassung_basis FROM angebote WHERE nummer IN (?, ?)",
                               (grund, grund + "-2")).fetchall())
    assert fam[grund + "-2"] == grund, fam
    assert db2.con.execute("SELECT ersetzt_durch FROM angebote WHERE nummer=?", (grund,)).fetchone()[0] == grund + "-2"
    assert list((daten2 / nb.ORDNER / nb.KONFLIKTE).glob("*server_vorher.json")), "Server-Fassung vorher abgelegt"
    srv_ablage = tmp / "ServerAblage"
    (srv_ablage / "Angebote" / "2026-99999 Fremd").mkdir(parents=True)
    assert (grund, grund) in b["paare"] and (nr["A1"], nr["A1"]) in b["paare"], b["paare"]
    grund_paar = [vorl, grund]      # die vorläufige Nummer merkt sich die Notbetriebs-DB (Ordner umbenennen)
    n_dat = nb.dateien_mitnehmen(nbdb, b, lokal_ablage, srv_ablage / "Angebote")
    angekommen = srv_ablage / "Angebote" / f"{grund} Neu im Notbetrieb"
    assert n_dat == 2 and (angekommen / "Angebot.pdf").read_bytes() == b"%PDF offline", (n_dat, grund_paar)
    assert (angekommen / "Fassung 2" / "Angebot-2.pdf").is_file()
    assert nb.dateien_mitnehmen(nbdb, b, lokal_ablage, srv_ablage / "Angebote") == 0, "nichts doppelt/überschrieben"
    ok("S7: offline erzeugte Angebotsordner (PDF, Fassungen) kommen unter der endgültigen Nummer in die Ablage am "
       "Server, nichts wird überschrieben")
    b2 = nb.uebertragen(daten2, nbdb, db2)
    assert not b2["neu"] and not b2["ersetzt"] and [k["nummer"] for k in b2["konflikt"]] == [nr["A2"]], b2
    assert sum(1 for a in db2.angebote() if a["kunde"] == "Neu im Notbetrieb") == 2, "doppelt übertragen"
    ok("Szenario B/D: neu (endgültige Nummer vom Server), geändert ersetzt, parallel geändert = Konflikt mit beiden "
       "Fassungen als Datei, offline gelöscht nur gemeldet, Wiederholung überträgt nichts doppelt")

    # Systemaudit SYS-014: Kollege ändert A1 genau zwischen Entscheidung und Schreiben -> Konflikt, nichts ersetzt
    with nbdb.con:
        nbdb.con.execute("UPDATE angebote SET kunde=? WHERE nummer=?", ("Kunde A1 zweite Änderung offline", nr["A1"]))
    from rohrlaser import server_mehrplatz
    echt_inhaber = server_mehrplatz.inhaber
    dazwischen = []

    def inhaber_mit_kollege(db, objekt):
        if not dazwischen:
            dazwischen.append(objekt)
            os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"
            with db1.con:
                db1.con.execute("UPDATE angebote SET kunde=? WHERE nummer=?", ("Kunde A1 dazwischen", nr["A1"]))
            os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-ZWEI"
        return echt_inhaber(db, objekt)
    server_mehrplatz.inhaber = inhaber_mit_kollege
    try:
        # Patrick wählt nach Ansicht der Server-Fassung „Notbetrieb übernehmen“; zwischen Wahl und Schreiben ändert der Kollege
        b_d = nb.uebertragen(daten2, nbdb, db2, entscheidungen={uid["A1"]: "notbetrieb"})
    finally:
        server_mehrplatz.inhaber = echt_inhaber
    assert dazwischen and nr["A1"] in [k["nummer"] for k in b_d["konflikt"]] and not b_d["ersetzt"], b_d
    k1 = [k for k in b_d["konflikt"] if k["nummer"] == nr["A1"]][0]
    assert k1.get("dazwischen") and len(k1["dateien"]) == 2, k1
    am_server = {a["nummer"]: a for a in db2.angebote()}
    assert am_server[nr["A1"]]["kunde"] == "Kunde A1 dazwischen", "Änderung des Kollegen überschrieben"
    ok("SYS-014: Änderung eines Kollegen zwischen Prüfung und Schreiben wird zum Konflikt (Zeile gesperrt, Stand "
       "neu verglichen), nichts überschrieben")

    # Codex-Befund #806: Kollege löscht A1 genau zwischen Entscheidung und Schreiben -> Konflikt, kein Absturz
    geloescht_dazwischen = []

    def inhaber_loescht(db, objekt):
        if not geloescht_dazwischen:
            geloescht_dazwischen.append(objekt)
            os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"
            a1 = db1.con.execute("SELECT id FROM angebote WHERE nummer=?", (nr["A1"],)).fetchone()[0]
            db1.angebot_loeschen(a1, trotz_schutz=True)
            os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-ZWEI"
        return echt_inhaber(db, objekt)
    server_mehrplatz.inhaber = inhaber_loescht
    try:
        b_l = nb.uebertragen(daten2, nbdb, db2, entscheidungen={uid["A1"]: "notbetrieb"})
    finally:
        server_mehrplatz.inhaber = echt_inhaber
    k1 = [k for k in b_l["konflikt"] if k["nummer"] == nr["A1"]]
    assert geloescht_dazwischen and k1 and k1[0]["am_server_geloescht"] and not b_l["ersetzt"], b_l
    assert len(k1[0]["dateien"]) == 1 and Path(k1[0]["dateien"][0]).is_file(), k1
    ok("Kollege löscht das Angebot zwischen Prüfung und Schreiben: Konflikt „am Server gelöscht“, kein Absturz")

    # Systemaudit SYS-013: Abbruch nach dem Schreiben des neuen Angebots, Wiederholung legt es nicht doppelt an
    echt_schreiben = nb._zustand_schreiben
    aufrufe = []

    def schreiben_bricht_ab(daten, z):
        if uid["A2"] in z["uebertragen"] and not aufrufe:      # nach dem Commit, vor dem Merken: Prozess „stirbt“
            aufrufe.append(1)
            raise RuntimeError("Abbruch simuliert")
        return echt_schreiben(daten, z)
    nb._zustand_schreiben = schreiben_bricht_ab
    try:
        nb.uebertragen(daten2, nbdb, db2, entscheidungen={uid["A2"]: "neu", uid["A1"]: "server"})
        raise AssertionError("Abbruch nicht simuliert")
    except RuntimeError:
        pass
    finally:
        nb._zustand_schreiben = echt_schreiben
    assert sum(1 for a in db2.angebote() if a["kunde"] == "Kunde A2 offline") == 1
    b3 = nb.uebertragen(daten2, nbdb, db2, entscheidungen={uid["A2"]: "neu", uid["A1"]: "server"})
    assert len(b3["neu"]) == 1 and b3["fertig"], b3
    assert sum(1 for a in db2.angebote() if a["kunde"] == "Kunde A2 offline") == 1, "nach Abbruch doppelt angelegt"
    ok("SYS-013: Abbruch nach dem Anlegen als neues Angebot, Wiederholung erkennt es an der Nummer (kein Duplikat)")
    kunden = [a["kunde"] for a in db2.angebote()]
    assert "Kunde A2 am Server geändert" in kunden and "Kunde A2 offline" in kunden, "beide Fassungen erhalten"
    assert nb.offen(nbdb) == 0
    # S7: offline geänderte Stammdaten/Einstellungen und gelöschte Angebote als Liste für den Verwalter
    assert "kunden" in nb.aenderungen(nbdb)["tabellen"]
    liste = nb.rueckkehr_liste(daten2, nbdb, db2)
    art = {(e["tabelle"], e.get("ziel") or e["schluessel"]): e for e in liste["zeilen"]}
    k_s7 = [e for e in liste["zeilen"] if e["tabelle"] == "kunden" and e["notbetrieb"]["kundennr"] == "K-S7"]
    assert len(k_s7) == 1 and k_s7[0]["art"] == "neu" and k_s7[0]["server"] is None, liste["zeilen"]
    st = art.get(("einstellungen", "@platz:PC-ZWEI:step_ordner"))
    assert st and st["art"] == "geaendert" and st["server"]["wert"] != st["notbetrieb"]["wert"], art.keys()
    assert not any(e["tabelle"] == "einstellungen" and "letzte_" in e["notbetrieb"]["name"]
                   for e in liste["zeilen"]), "Merker des Programms gehören nicht in die Liste"
    assert [a["nummer"] for a in liste["angebote"]] == [nr["A3"]], liste["angebote"]
    lp = nb.rueckkehr_schreiben(liste, daten2, srv_ablage)
    assert lp.parent == srv_ablage / nb.RUECKKEHR and (daten2 / nb.ORDNER / "Rueckkehr" / lp.name).is_file()
    assert not db2.con.execute("SELECT 1 FROM kunden WHERE kundennr='K-S7'").fetchone(), "nie automatisch"
    assert db2.einstellung("step_ordner") == "C:/AB-Platz/STEP"
    listen = nb.rueckkehr_listen(srv_ablage)
    assert len(listen) == 1
    texte = dict(nb.eintraege(listen[0][1]))
    k_kunde = f"z{liste['zeilen'].index(k_s7[0])}"
    k_einst = f"z{liste['zeilen'].index(st)}"
    assert "STEP-offline" in texte[k_einst] and "offline gelöscht" in texte["a0"], texte
    # Verwalter (PB) entscheidet in der Serververwaltung: Kunde und Einstellung übernehmen, A3 löschen, Rest verwerfen
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-EINS"
    r = nb.rueckkehr_entscheiden(db1, lp, [k_kunde, k_einst, "a0"], True, wer="PB")
    assert not r["fehler"] and len(r["ok"]) == 3, r
    assert db1.con.execute("SELECT name FROM kunden WHERE kundennr='K-S7'").fetchone()[0] == "Offline Kunde GmbH"
    assert db1.con.execute("SELECT wert FROM einstellungen WHERE name='@platz:PC-ZWEI:step_ordner'").fetchone()[0] \
        == json.dumps("C:/AB-Platz/STEP-offline")
    assert not db1.con.execute("SELECT 1 FROM angebote WHERE nummer=?", (nr["A3"],)).fetchone()
    assert db1.con.execute("SELECT COUNT(*) FROM angebote_papierkorb WHERE nummer=?", (nr["A3"],)).fetchone()[0] == 1, \
        "A3 im Papierkorb"
    rest = [k for k, _t in nb.eintraege(nb._json_lesen(lp))]
    from rohrlaser import notbetrieb_fenster as nbf
    from rohrlaser import server_verwaltung_fenster as svf
    fv = Hauptfenster(db1, stumm=True)
    vd = svf.VerwaltungDialog(fv, db1)
    db1.einstellung_setzen("server_ablage_hier", str(srv_ablage))
    dlg = vd.notbetrieb_listen(zeigen=False)
    assert dlg.liste.count() == len(rest), (dlg.liste.count(), rest)
    if rest:
        assert not dlg.entscheiden(False, {str(lp): rest})
    assert dlg.liste.count() == 0 and not lp.exists() and (lp.parent / nb.ERLEDIGT / lp.name).is_file()
    erledigt = nb._json_lesen(lp.parent / nb.ERLEDIGT / lp.name)["entschieden"]
    assert erledigt[k_kunde]["wahl"] == "übernommen" and erledigt[k_kunde]["wer"] == "PB", erledigt
    assert all(erledigt[k]["wahl"] == "verworfen" for k in rest)
    db1.einstellung_setzen("server_ablage_hier", "")
    vd.close()
    fv.close()
    os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-ZWEI"
    assert isinstance(nbf.RueckkehrDialog, type)
    ok("S7: offline geänderte Stammdaten/Einstellungen und gelöschte Angebote als Liste in der Ablage am Server, "
       "nichts automatisch; Verwalter übernimmt/verwirft Zeile für Zeile (Kunde, Platz-Einstellung, Angebot in den "
       "Papierkorb), erledigte Liste nach _Notbetrieb/Erledigt")
    nbdb.schliessen()
    ziel = nb.abschliessen(daten2)
    assert (ziel / nb.DATEI).is_file() and (ziel / "pg").is_dir() and nb.zustand(daten2) is None
    assert nb.spiegel_liste(daten2), "Spiegel bleibt"
    ok("Konflikt entschieden (Notbetriebs-Fassung als neues Angebot, Server-Fassung bleibt), Abschluss nach "
       "Erledigt ohne Löschen")
finally:
    for d in offen:
        try:
            d.schliessen()
        except Exception:       # noqa: BLE001
            pass
    sb.abmelden()
    datenspeicher.alle_stoppen()
    try:
        server.stoppen()
    except Exception:       # noqa: BLE001
        pass
print("Notbetrieb: alle Prüfungen bestanden")
