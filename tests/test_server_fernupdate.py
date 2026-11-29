"""Server vom Arbeitsplatz aus aktualisieren (Patrick 29.11.2026).

Mit echtem zentralem Server, laufendem Rechner-Dienst und eigenen Testschlüsseln (Signaturpflicht wie im Programm):
- Verwalter PB aktualisiert per Update-Datei (.rlupdate, Entwicklermodus): Pflichtsicherung vorher, jede
  abweichende Datei getauscht (auch über mehrere Stände), Neustart.cmd startet Dienst/Aufgabe neu, alter
  Rechner-Dienst hört auf, Protokoll, Bericht;
- zweites Mal: schon aktuell; älterer Stand (Downgrade) wird nicht eingespielt; falsche Prüfsumme abgelehnt;
- Online-Update (Quelle ersetzt) aktualisiert ebenso;
- Mitarbeiter ohne Verwalterrecht: Auftrag abgelehnt, auch wenn er das Kürzel eines Verwalters einträgt; die Spalte
  login lässt sich nicht nachträglich ändern;
- Neustart mit PostgreSQL-Dateien hält den Dienst an; Update-Datei nur im Entwicklermodus.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_fernupdate.py
"""
import contextlib
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

from rohrlaser import VERSION, lizenz, pg_lokal, server_betrieb as sb  # noqa: E402
from rohrlaser import server_fernupdate as fu  # noqa: E402
from rohrlaser import server_rechnen as sr  # noqa: E402
from rohrlaser import update, update_quellen, update_verteilen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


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

PRIVAT = Ed25519PrivateKey.generate()
update.update_schluessel = lambda: {"U1": lizenz.oeffentlich_text(PRIVAT)}
tmp = Path(tempfile.mkdtemp(prefix="fernupdate_"))


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fehler(f, *args, **kw):
    try:
        f(*args, **kw)
    except sb.ServerFehler as e:
        return str(e)
    raise AssertionError(f"kein Fehler: {f.__name__}")


def programm(ordner, kennung, pg=False):
    ordner = Path(ordner)
    dateien = {"Rohrlaser-Angebotskalkulation.exe": b"MZ" + kennung + bytes(50_000),
               "_internal/gross.dll": bytes(range(256)) * 2000 + kennung, "_internal/klein.pyd": b"pyd" + kennung}
    if pg:
        dateien["_internal/pgsql/bin/postgres.exe"] = b"PG" + kennung
    for rel, inhalt in dateien.items():
        (ordner / rel).parent.mkdir(parents=True, exist_ok=True)
        (ordner / rel).write_bytes(inhalt)
    return ordner


def build(ordner, ziel, stand):
    liste = update.erstellen(ordner, ziel, stand, aenderung=f"Stand {stand}")
    sig = update.signatur_erstellen((Path(ziel) / update.DATEILISTE).read_bytes(), PRIVAT, "U1")
    (Path(ziel) / update.SIGNATUR).write_text(json.dumps(sig), encoding="ascii")
    return liste


def rlupdate(stand, kennung, pg=False):
    b = tmp / f"b{stand}"
    liste = build(programm(tmp / f"q{stand}", kennung, pg), b, stand)
    datei = tmp / f"Rohrlaser-Update-{stand}.rlupdate"
    update_verteilen.datei_erstellen(b, datei)
    return liste, datei


def stimmt(ordner, liste):
    return all(update.pruefsumme(Path(ordner) / rel) == d["sha256"] for rel, d in liste["dateien"].items())


PW_PB, PW_AB = "Geheim-PB-123", "Geheim-AB-456"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
inst = programm(tmp / "inst", b"-10")
l10 = build(programm(tmp / "q10", b"-10"), tmp / "b10", 10)
for n in (update.DATEILISTE, update.SIGNATUR):
    shutil.copyfile(tmp / "b10" / n, inst / n)
os.environ["RL_FERNUPDATE_ORDNER"] = str(inst)
offen, stop = [], threading.Event()


def platz(name, kuerzel, pw):
    os.environ["ROHRLASER_ARBEITSPLATZ"] = name
    merk = tmp / name / "Daten" / "rohrlaser.db"
    merk.parent.mkdir(parents=True, exist_ok=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden(kuerzel, pw)
    db = Datenbank(merk)
    offen.append(db)
    return db


def rechner_starten():
    def verbinden():
        c = server.verwalter_verbinden(sb.DATENBANK)
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        return c
    r = sr.Rechner(verbinden, server.ablage_ordner(), [sys.executable, "-c", "pass"], VERSION, name="SRV-TEST",
                   ausgabe=lambda _t: None)
    r.server = server
    t = threading.Thread(target=r.laufen, args=(stop,), daemon=True)
    t.start()
    return r, t


try:
    datei = server.einrichten("Testfirma", "PB", PW_PB, str(tmp / "Server" / sb.ABLAGE_ORDNER))
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
    db1 = platz("PC-EINS", "PB", PW_PB)
    assert "meldet sich nicht" in fehler(fu.vorbereiten, db1)
    r, t = rechner_starten()
    for _ in range(100):
        if fu.server_version(db1.con.v.con):
            break
        stop.wait(0.1)
    z = fu.vorbereiten(db1)
    assert z["server_version"] == VERSION
    neue = []
    _orig = fu._neu_starten

    def _neu_starten(ordner, pg, starten=None):     # wie Neustart.cmd: neuer Rechner-Dienst nach dem Tausch
        _orig(ordner, pg, starten)
        threading.Timer(1.0, lambda: neue.append(rechner_starten())).start()
    fu._neu_starten = _neu_starten
    ok("Voraussetzungen: Rechner-Dienst muss sich melden, Serverversion bekannt")

    # ------------------------------------------------------------------ Update-Datei über zwei Stände (10 -> 12)
    l12, d12 = rlupdate(12, b"-12")
    texte = []
    b = fu.starten(z, d12, texte.append, pause_s=0.2, warten_neu_s=20)
    assert b["dateien"] == 3 and b["pg"] is False and b.get("laeuft"), b
    assert stimmt(inst, l12), "alle Dateien auf Stand 12"
    assert Path(b["sicherung"]).is_file() and "vor-update" in Path(b["sicherung"]).name, b
    neustart = (inst / "_update" / "Neustart.cmd").read_text(encoding="cp1252")
    assert "schtasks /run" in neustart and fu.RECHNER_AUFGABE in neustart and "net stop" not in neustart, neustart
    t.join(15)
    assert not t.is_alive() and r.beenden, "alter Rechner-Dienst hört nach dem Tausch auf"
    assert neue, "neuer Rechner-Dienst gestartet"
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        prot = [x[0] for x in con.execute("SELECT text FROM server_protokoll WHERE art='update'")]
    assert any("Server-Update" in x for x in prot), prot
    text = fu.bericht_text(b)
    assert "3 Dateien" in text and "rollback" in text, text
    ok("Update-Datei 10 → 12: Sicherung vorher, alle Dateien getauscht, Neustart.cmd, alter Dienst beendet, "
       "Protokoll, Bericht")

    # ------------------------------------------------------------------ schon aktuell, Downgrade, Prüfsumme
    b = fu.starten(z, d12, pause_s=0.2)
    assert b.get("nichts") and "neuesten Stand" in fu.bericht_text(b), b
    _l11, d11 = rlupdate(11, b"-11")
    b = fu.starten(z, d11, pause_s=0.2)
    assert b.get("nichts") and stimmt(inst, l12), "nie auf einen älteren Stand"
    rel, _h = fu.ablegen(d12, z["ablage"])
    pg = sr._pg(z)
    try:
        nr = sr.einreichen(pg, [rel], ["--quelle", "datei", "--sha256", "0" * 64], False, VERSION, "PB", "PC-EINS",
                           art=fu.ART, ablage=z["ablage"])
        for _ in range(100):
            d = sr.zustand(pg, nr)
            if d["zustand"] in (sr.FERTIG, sr.FEHLER):
                break
            stop.wait(0.1)
        assert d["zustand"] == sr.FEHLER and "Prüfsumme" in json.loads(d["meldung"])["abbruch"], d
    finally:
        pg.schliessen()
    ok("schon aktuell: nichts getauscht; älterer Stand nie eingespielt; veränderte Datei (Prüfsumme) abgelehnt")

    # ------------------------------------------------------------------ ohne Verwalterrecht
    sb.abmelden()
    db2 = platz("PC-ZWEI", "AB", PW_AB)
    assert "Verwalter" in fehler(fu.vorbereiten, db2)
    z2 = sr.zugang(db2)
    pg = sr._pg(z2)
    try:
        nr = sr.einreichen(pg, [], ["--quelle", "online"], False, VERSION, "PB", "PC-ZWEI", art=fu.ART,
                           ablage=z2["ablage"])
        pg.con.execute(f"UPDATE {sr.AUFTRAEGE} SET login = 'rl_pb' WHERE id = %s", (nr,))
        for _ in range(100):
            d = sr.zustand(pg, nr)
            if d["zustand"] in (sr.FERTIG, sr.FEHLER):
                break
            stop.wait(0.1)
        assert d["zustand"] == sr.FEHLER and "Verwalter" in json.loads(d["meldung"])["abbruch"], d
        assert pg.con.execute(f"SELECT login FROM {sr.AUFTRAEGE} WHERE id = %s", (nr,)).fetchone()[0] == "rl_ab"
    finally:
        pg.schliessen()
    assert stimmt(inst, l12)
    ok("ohne Verwalterrecht abgelehnt, auch mit fremdem Kürzel; login nicht nachträglich änderbar")

    # ------------------------------------------------------------------ Online-Update (Quelle ersetzt), mit PG
    l13 = build(programm(tmp / "q13", b"-13", pg=True), tmp / "b13", 13)
    update_quellen.InternetQuelle = lambda *a, **k: update_quellen.Quelle(str(tmp / "b13" / update.DATEILISTE),
                                                                         "Testserver")
    assert fu.online_stand()["stand"] == 13
    b = fu.starten(z, None, pause_s=0.2, warten_neu_s=20)
    assert stimmt(inst, l13) and b["pg"] is True and b["dateien"] == 4, b
    neustart = (inst / "_update" / "Neustart.cmd").read_text(encoding="cp1252")
    assert f'net stop "{fu.DIENST}"' in neustart and f'net start "{fu.DIENST}"' in neustart, neustart
    assert "Datenbank-Dienst neu gestartet" in fu.bericht_text(b)
    ok("Online-Update 12 → 13: mit PostgreSQL-Dateien wird der Datenbank-Dienst neu gestartet")

    # ------------------------------------------------------------------ Oberfläche: Update-Datei nur Entwickler
    from rohrlaser import server_dialog

    class F:
        stumm = True
        _anmeldung = None
        db = db1
    assert not server_dialog.ist_entwickler(F) and server_dialog.update_datei_waehlen(F) is None
    assert server_dialog.update_datei_holen(F) is False

    class S:
        beendet, entwickler = False, True

    class A:
        sitzung = S()
    F._anmeldung = A()
    assert server_dialog.ist_entwickler(F) and server_dialog.update_datei_holen(F) is True
    assert fu.DOWNLOAD.endswith("/releases/download/download/Rohrlaser-Update.rlupdate")
    quelle = (HIER.parent / "programm" / "rohrlaser" / "server_verwaltung_fenster.py").read_text(encoding="utf-8")
    assert "Server aktualisieren …" in quelle and "if server_dialog.ist_entwickler(self.f):" in quelle
    ok("Oberfläche: „Server aktualisieren …“ für Verwalter, Update-Datei holen/wählen nur im Entwicklermodus")
    print("alle Prüfungen bestanden")
finally:
    stop.set()
    for d in offen:
        with contextlib.suppress(Exception):
            d.schliessen()
    with contextlib.suppress(Exception):
        server.stoppen()
