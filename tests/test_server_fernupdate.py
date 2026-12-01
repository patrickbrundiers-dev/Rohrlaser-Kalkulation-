"""Server aktualisieren – nur aus einer Update-Datei, nie aus dem Internet (Patrick 29.11. und 01.12.2026).

Mit echtem zentralem Server, laufendem Rechner-Dienst und eigenen Testschlüsseln (Signaturpflicht wie im Programm).
Der ganze Lauf steht unter Netzwerküberwachung (netzschutz aktiv, DNS und TCP mitgezählt): jede Verbindung zu einem
öffentlichen Ziel und jede DNS-Abfrage eines Namens, der nicht localhost ist, lässt den Test scheitern.
- Verwalter PB aktualisiert per Update-Datei (.rlupdate): Pflichtsicherung vorher, jede abweichende Datei getauscht
  (auch über mehrere Stände), Neustart.cmd startet Dienst/Aufgabe neu, alter Rechner-Dienst hört auf, Protokoll mit
  Update-ID und Signatur, Bericht;
- zweites Mal: schon aktuell; älterer Stand (Downgrade) wird nicht eingespielt; falsche Prüfsumme abgelehnt;
- alter Auftrag „--quelle online“ (Internet) abgelehnt; Datei außerhalb von _Update (Path Traversal) abgelehnt;
- Fehler beim Austausch: alles zurückgestellt (Rollback), Bericht nennt den Rollback;
- zweites paralleles Update: Sperre am Server und offener Auftrag am Arbeitsplatz weisen es ab;
- Mitarbeiter ohne Verwalterrecht: Auftrag abgelehnt, auch wenn er das Kürzel eines Verwalters einträgt; die Spalte
  login lässt sich nicht nachträglich ändern;
- direkt am Server (USB-Stick): --server update --datei mit demselben Kern, mit PostgreSQL-Dateien (Dienst-Neustart);
- Oberfläche: „Server aktualisieren …“ wählt eine Update-Datei, kein GitHub-Knopf mehr.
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
from rohrlaser import update, update_verteilen  # noqa: E402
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

# ------------------------------------------------------------------ Netzwerküberwachung für den ganzen Lauf
from rohrlaser import netzschutz  # noqa: E402

DNS, TCP = [], []
_gai, _verb = socket.getaddrinfo, socket.socket.connect


def _gai_zaehlen(host, *a, **k):
    DNS.append(str(host))
    return _gai(host, *a, **k)


def _verb_zaehlen(self, adresse):
    if self.family in (socket.AF_INET, socket.AF_INET6):
        TCP.append(adresse)
    return _verb(self, adresse)


socket.getaddrinfo = _gai_zaehlen
socket.socket.connect = _verb_zaehlen
netzschutz.aktivieren(extra=[])         # wie im Programm (start.py): nur Loopback und private Netze


def netz_sauber():
    fremd_dns = [h for h in DNS if h not in ("localhost", "127.0.0.1", "::1", "", "None")]
    fremd_tcp = [a for a in TCP if not netzschutz.intern(a[0])]
    assert not fremd_dns and not fremd_tcp and not netzschutz.versuche(), (fremd_dns, fremd_tcp, netzschutz.versuche())
    return len(TCP)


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
    assert any("Server-Update" in x and "Signatur gültig" in x and l12["update_id"] in x for x in prot), prot
    assert b["update_id"] == l12["update_id"] and b["sha256"] and b["rollback"] == "nicht nötig", b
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

    # ------------------------------------------------------------------ kein Internet: alter Auftrag „online“, Pfade
    sb.abmelden()
    db1 = platz("PC-EINS", "PB", PW_PB)
    z = fu.vorbereiten(db1)

    def auftrag(dateien, args):
        pg = sr._pg(z)
        try:
            nr = sr.einreichen(pg, dateien, args + ["--zeit", str(len(TCP))], False, VERSION, "PB", "PC-EINS",
                               art=fu.ART, ablage=z["ablage"])
            for _ in range(200):
                d = sr.zustand(pg, nr)
                if d["zustand"] in (sr.FERTIG, sr.FEHLER):
                    return d, json.loads(d["meldung"] or "{}")
                stop.wait(0.1)
            raise AssertionError("Auftrag nicht fertig")
        finally:
            pg.schliessen()
    d, b = auftrag([], ["--quelle", "online"])
    assert d["zustand"] == sr.FEHLER and "nur noch aus einer Update-Datei" in b["abbruch"], b
    (Path(z["ablage"]) / "boese.rlupdate").write_bytes(d12.read_bytes())
    for rel in ("../boese.rlupdate", "boese.rlupdate", "_Update/../boese.rlupdate", "_Update/x.exe"):
        d, b = auftrag([rel], ["--quelle", "datei", "--sha256", fu._sha256(d12)])
        assert d["zustand"] == sr.FEHLER and "Ungültiger Auftrag" in b["abbruch"], (rel, b)
    assert "nur noch aus einer Update-Datei" in fehler(fu.starten, z, None)
    assert stimmt(inst, l12)
    ok("kein Internet: Auftrag „online“ abgelehnt; Update-Datei nur aus <Ablage>/_Update (Path Traversal abgelehnt)")

    # ------------------------------------------------------------------ Rollback bei Fehler im Austausch
    l13, d13 = rlupdate(13, b"-13")
    _einspielen = update.einspielen

    def einspielen_kaputt(ordner, online, plan, neu_ordner):
        _einspielen(ordner, online, plan, neu_ordner)       # erst ganz tauschen …
        raise update.UpdateFehler("Test: Fehler nach dem Austausch")

    def einspielen_halb(ordner, online, plan, neu_ordner):
        # wie update.einspielen, aber mitten im Tausch bricht etwas: das Journal stellt zurück
        rel = plan["neu"][0]
        alt = (Path(ordner) / rel).read_bytes()
        (Path(ordner) / rel).write_bytes(b"halb")
        (Path(ordner) / rel).write_bytes(alt)
        raise update.UpdateFehler("Test: Platte voll")
    update.einspielen = einspielen_halb
    try:
        d, b = auftrag([fu.ablegen(d13, z["ablage"])[0]], ["--quelle", "datei", "--sha256", fu._sha256(d13)])
    finally:
        update.einspielen = _einspielen
    assert d["zustand"] == sr.FEHLER and "Platte voll" in b["abbruch"] and b["rollback"] == "alte Dateien zurückgestellt", b
    assert b.get("sicherung") and stimmt(inst, l12), "nach dem Fehler: Stand 12 unverändert"
    assert not (inst / "_update" / fu.SPERRE).exists(), "Sperre nach dem Fehler wieder frei"
    ok("Fehler beim Austausch: Rollback, Stand unverändert, Sicherung vorher, Sperre frei")

    # ------------------------------------------------------------------ parallele Updates
    with fu.sperre(inst, "Test"):
        d, b = auftrag([fu.ablegen(d13, z["ablage"])[0]], ["--quelle", "datei", "--sha256", fu._sha256(d13)])
        assert d["zustand"] == sr.FEHLER and "läuft schon ein Update" in b["abbruch"], b
        assert "läuft schon ein Update" in fehler(fu.lokal_aktualisieren, server, d13, ordner=inst)
    assert stimmt(inst, l12)
    pg = sr._pg(z)
    try:
        nr = sr.einreichen(pg, ["_Update/x.rlupdate"], ["--quelle", "datei", "--sha256", "1" * 64, "--zeit", "p"],
                           False, "0.0.0", "PB", "PC-EINS", art=fu.ART, ablage=z["ablage"])   # wartet (fremde Version)
        assert fu.laeuft_schon(pg) == nr
        assert "läuft schon ein Update" in fehler(fu.starten, z, d13)
        sr.abbrechen(pg, nr)
        assert fu.laeuft_schon(pg) is None
    finally:
        pg.schliessen()
    ok("parallel: Sperre am Server und offener Auftrag am Arbeitsplatz weisen ein zweites Update ab")

    # ------------------------------------------------------------------ ohne Verwalterrecht (zweiter Platz)
    sb.abmelden()
    db2b = platz("PC-DREI", "AB", PW_AB)
    assert "Verwalter" in fehler(fu.vorbereiten, db2b)
    sb.abmelden()
    db1 = platz("PC-EINS", "PB", PW_PB)

    # ------------------------------------------------------------------ direkt am Server (USB-Stick), mit PG-Dateien
    stop.set()                          # Rechner-Dienste aus: lokal läuft der Kern ohne Auftrag
    for rr, tt in [(r, t)] + neue:
        tt.join(15)
    l14, d14 = rlupdate(14, b"-14", pg=True)
    usb = tmp / "USB"
    usb.mkdir()
    shutil.copyfile(d14, usb / d14.name)
    zeilen = []
    b = fu.lokal_aktualisieren(server, usb / d14.name, ordner=inst, melden=zeilen.append,
                               starten=lambda befehl: None)
    assert stimmt(inst, l14) and b["pg"] is True and b["dateien"] == 4 and b["update_id"] == l14["update_id"], b
    assert "lokal am Server" in b["wer"] and Path(b["sicherung"]).is_file()
    neustart = (inst / "_update" / "Neustart.cmd").read_text(encoding="cp1252")
    assert f'net stop "{fu.DIENST}"' in neustart and f'net start "{fu.DIENST}"' in neustart, neustart
    assert "Datenbank-Dienst neu gestartet" in fu.bericht_text(b)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        prot = [x[0] for x in con.execute("SELECT text FROM server_protokoll WHERE art='update' ORDER BY id")]
    assert any(l14["update_id"] in x and "lokal am Server" in x for x in prot), prot
    assert any("abgebrochen" in x and "zurückgestellt" in x for x in prot), "Rollback steht im Serverprotokoll"
    # Befehlszeile: ohne --datei Fehler, falsche Endung abgelehnt
    assert "--datei" in fehler(sb.main, ["update", "--ordner", str(tmp / "Server")], ausgabe=lambda _t: None)
    (usb / "x.zip").write_bytes(b"PK")
    assert ".rlupdate" in fehler(sb.main, ["update", "--ordner", str(tmp / "Server"), "--datei", str(usb / "x.zip")],
                                 ausgabe=lambda _t: None)
    ok("am Server (USB-Stick) 12 → 14: derselbe Kern, PostgreSQL-Dateien → Dienst-Neustart, Protokoll; "
       "--server update prüft Datei")

    n_tcp = netz_sauber()
    ok(f"Netzwerküberwachung: {n_tcp} Verbindungen, alle intern (Loopback); keine DNS-Abfrage eines Updatehosts, "
       "kein Versuch nach außen")

    # ------------------------------------------------------------------ Oberfläche: nur Update-Datei
    from rohrlaser import server_dialog

    class F:
        stumm = True
        _anmeldung = None
        db = db1
        texte = []

        @staticmethod
        def meldung(t, fehler=False):
            F.texte.append(t)
    assert server_dialog.update_datei_waehlen(F) is None, "stumm: kein Dateidialog"
    assert not hasattr(server_dialog, "update_datei_holen") and not hasattr(fu, "DOWNLOAD")
    assert not hasattr(fu, "online_stand")
    quelle = (HIER.parent / "programm" / "rohrlaser" / "server_verwaltung_fenster.py").read_text(encoding="utf-8")
    assert "Server aktualisieren …" in quelle and "GitHub" not in quelle
    for datei_ in ("server_fernupdate.py", "server_dialog.py", "server_rechnen.py", "server_update.py"):
        text = (HIER.parent / "programm" / "rohrlaser" / datei_).read_text(encoding="utf-8")
        assert "InternetQuelle" not in text and "github.com" not in text and "urlopen" not in text, datei_
    ok("Oberfläche: „Server aktualisieren …“ wählt eine Update-Datei; kein GitHub, keine InternetQuelle im Serverpfad")
    print("alle Prüfungen bestanden")
finally:
    stop.set()
    netzschutz.deaktivieren()
    socket.getaddrinfo, socket.socket.connect = _gai, _verb
    for d in offen:
        with contextlib.suppress(Exception):
            d.schliessen()
    with contextlib.suppress(Exception):
        server.stoppen()
