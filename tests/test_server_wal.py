"""WAL-Archiv und Rücksicherung auf einen Zeitpunkt (Plan „Serverbetrieb robuster“, Paket S1, Patrick 25.12.2026).

Prüft mit echtem zentralem Server:
- neuer Server: archive_mode an, archive_command legt WAL-Dateien atomar im Archivordner ab; älterer Server ohne
  Archiv: nachziehen() schaltet es ein (wirkt nach Neustart, Zustand sagt das);
- Basissicherung (pg_basebackup) mit Probe (Basis + WAL eingespielt, gestartet, Tabellen gezählt);
- Zeitpunkt: Zeilen vor dem Zeitpunkt sind nach der Rücksicherung da, Zeilen danach nicht; der Tausch läuft über
  server_sicherung.zurueckholen (vorher Sicherung des jetzigen Stands, geprüft);
- zweites Ziel: WAL-Dateien gehen per SHA-256 geprüft dorthin und erst danach am Server weg; die Rücksicherung findet
  sie dort;
- Archivziel fehlt: PostgreSQL arbeitet weiter, Zustand „FEHLER“ und Warnung; danach archiviert es nach;
- Aufräumen: zwei Basissicherungen bleiben, WAL davor wird gelöscht; Befehle wal / zurueckholen --zeitpunkt;
- die tägliche Sicherung läuft nur noch um 22:30.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_wal.py
"""
import datetime
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import datenspeicher, pg_lokal, server_betrieb as sb, server_sicherung as ss  # noqa: E402
from rohrlaser import server_wal as sw  # noqa: E402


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


def warten(bedingung, s=30.0, text=""):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        r = bedingung()
        if r:
            return r
        time.sleep(0.2)
    raise AssertionError(f"Zeitüberschreitung: {text}")


def zustand():
    with server.verwalter_verbinden() as con:
        return sw.zustand(con, server)


def wechseln():
    """WAL wechseln und warten, bis die Datei archiviert ist (sonst kommt sie mitten in einer Prüfung dazu)."""
    assert sw._bis_jetzt_archivieren(server), "WAL-Datei nicht archiviert"


def zeilen():
    with server.programm_verbinden() as con:
        return [r[0] for r in con.execute("SELECT t FROM wal_probe ORDER BY id")]


def schreiben(*texte):
    with server.programm_verbinden() as con:
        for t in texte:
            con.execute("INSERT INTO wal_probe (t) VALUES (%s)", (t,))


tmp = Path(tempfile.mkdtemp())
PW = "Geheim-PB-123"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
try:
    server.einrichten("Testfirma", "PB", PW)
    z = zustand()
    assert z["an"] and not z["neustart_noetig"], z
    with server.programm_verbinden() as con:
        con.execute("CREATE TABLE wal_probe (id serial PRIMARY KEY, t text)")
    schreiben("vor Basis")
    wechseln()
    warten(lambda: zustand()["archiviert"] >= 1, text="erste WAL-Datei archiviert")
    namen = [p.name for p in sw.ordner(server).iterdir()]
    assert any(sw._ist_wal(n) for n in namen) and not any(n.endswith(".neu") for n in namen), namen
    with server.verwalter_verbinden() as con:
        assert sw.nachziehen(con, server) == [], "neuer Server: schon alles gesetzt"
    assert sw.archive_command(server, posix=False).startswith('if exist "') and "fc /b" in \
        sw.archive_command(server, posix=False)
    ok(f"neuer Server: WAL-Archiv an ({sw.text(z)}), Dateien atomar im Archivordner, Windows-Befehl mit fc /b")

    # ------------------------------------------------------------------ Basissicherung mit Probe
    b1 = sw.basis_sichern(server, melden=None)
    assert b1["gut"] and "eingespielt" in b1["probe"], b1
    assert not sw.basis_faellig(server) and sw.basis_faellig(server, jetzt=datetime.datetime.now()
                                                             + datetime.timedelta(days=sw.BASIS_TAGE))
    ok(f"Basissicherung mit Probe: {b1['probe']}; fällig wieder nach {sw.BASIS_TAGE} Tagen")

    # ------------------------------------------------------------------ Zeitpunkt
    schreiben("A1", "A2")
    time.sleep(1.5)
    zeitpunkt = datetime.datetime.now().replace(microsecond=0)
    time.sleep(1.5)
    schreiben("B1")
    wechseln()
    erg = sw.auf_zeitpunkt(server, zeitpunkt, melden=None, zurueckholen=False)
    assert erg["datei"].exists() and ss.neben(erg["datei"], ".json").exists()
    bericht = ss.zurueckholen(server, erg["datei"], melden=None, mit_ablage=False)
    assert bericht["geprueft"] and bericht["vorher"] is not None, bericht
    assert zeilen() == ["vor Basis", "A1", "A2"], zeilen()
    ok(f"Rücksicherung auf {zeitpunkt:%H:%M:%S}: Zeilen davor da, danach nicht; vorher gesichert "
       f"({Path(bericht['vorher']).name}), Tausch geprüft")
    try:
        sw.auf_zeitpunkt(server, datetime.datetime.now() + datetime.timedelta(hours=1), melden=None)
        raise AssertionError("Zukunft angenommen")
    except sw.WalFehler as e:
        assert "Zukunft" in str(e)
    try:
        sw.auf_zeitpunkt(server, "2020-01-01 10:00", melden=None)
        raise AssertionError("vor der ersten Basis angenommen")
    except sw.WalFehler as e:
        assert "keine Basissicherung" in str(e)
    ok("Zeitpunkt in der Zukunft oder vor der ersten Basissicherung: klare Meldung, nichts geändert")

    # ------------------------------------------------------------------ zweites Ziel
    nas = tmp / "NAS"
    ss.ziel2_setzen(server, nas)
    schreiben("C1")
    wechseln()
    warten(lambda: any(sw._ist_wal(p.name) for p in sw.ordner(server).iterdir()), text="WAL am Server")
    w = sw.weitergeben(server)
    assert w["kopiert"] >= 1 and not w["fehler"], w
    assert not any(sw._ist_wal(p.name) for p in sw.ordner(server).iterdir()), "am Server erst nach Prüfung weg"
    assert any(sw._ist_wal(p.name) for p in (nas / sw.ZIEL2_WAL).iterdir())
    assert sw.quellen(server)[-1] == nas / sw.ZIEL2_WAL
    b2 = sw.basis_sichern(server, melden=None)
    assert b2["gut"] and Path(b2["ordner"]).parent == nas / sw.BASIS, b2
    assert not (ss.ordner(server) / sw.BASIS / Path(b2["ordner"]).name).exists(), "Basis nicht doppelt"
    ok(f"zweites Ziel: {w['kopiert']} WAL-Dateien per SHA-256 weitergegeben und am Server gelöscht, Basis nur am NAS")

    # ------------------------------------------------------------------ Archivziel fehlt
    weg = sw.ordner(server).with_name("WAL-weg")
    sw.ordner(server).rename(weg)
    schreiben("D1")
    with server.verwalter_verbinden() as con:       # hier nicht auf das Archiv warten: es fehlt absichtlich
        con.execute("SELECT pg_switch_wal()")
    z = warten(lambda: (lambda z: z if z["haengt"] else None)(zustand()), text="Archivfehler erkannt")
    assert z["warnen"] and "FEHLER" in sw.text(z), z
    schreiben("D2")
    assert zeilen()[-1] == "D2", "PostgreSQL arbeitet weiter"
    weg.rename(sw.ordner(server))
    warten(lambda: not zustand()["haengt"], s=90, text="Archiv holt nach")
    ok("Archivordner fehlt: Datenbank arbeitet weiter, Zustand FEHLER mit Warnung; danach archiviert sie nach")

    # ------------------------------------------------------------------ Aufräumen, Befehle
    sw.weitergeben(server)
    b3 = sw.basis_sichern(server, melden=None)
    assert b3["gut"]
    basen = sw.basen(server)
    assert len([m for m in basen if m.get("gut")]) == sw.BASIS_BEHALTEN, [m["zeit"] for m in basen]
    assert not (ss.ordner(server) / sw.BASIS / Path(b1["ordner"]).name).exists(), "alte Basis am Server aufgeräumt"
    grenze = min(m["start_wal"] for m in basen)[8:]
    rest = [p.name for q in sw.quellen(server) for p in q.iterdir() if sw._ist_wal(p.name)]
    assert rest and all(n[8:] >= grenze for n in rest), (grenze, rest)
    aus = []
    assert sb.main(["wal", "--ordner", str(server.daten), "--port", str(server.port)], ausgabe=aus.append) == 0
    assert any("WAL-Archiv: an" in z for z in aus) and sum("Basis " in z for z in aus) == sw.BASIS_BEHALTEN, aus
    schreiben("E1")
    time.sleep(1.2)
    zp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    time.sleep(1.2)
    schreiben("E2")
    aus = []
    assert sb.main(["zurueckholen", "--ordner", str(server.daten), "--port", str(server.port), "--zeitpunkt", zp],
                   ausgabe=aus.append) == 0, aus
    assert zeilen()[-1] == "E1", zeilen()
    assert ss.UHRZEITEN == "22:30" and ss._uhrzeiten(ss.UHRZEITEN) == ["22:30"]
    ok(f"Aufräumen: {sw.BASIS_BEHALTEN} Basissicherungen, WAL davor gelöscht; Befehle wal und zurueckholen "
       "--zeitpunkt; tägliche Sicherung nur 22:30")

    # ------------------------------------------------------------------ älterer Server ohne Archiv
    with server.verwalter_verbinden() as con:
        con.execute("ALTER SYSTEM SET archive_mode = 'off'")
    server.stoppen()
    server.starten()
    assert not zustand()["an"]
    with server.verwalter_verbinden() as con:
        assert "archive_mode" in sw.nachziehen(con, server)
    z = zustand()
    assert not z["an"] and z["neustart_noetig"] and "nach dem nächsten Neustart" in sw.text(z), z
    server.stoppen()
    server.starten()
    assert zustand()["an"]
    ok("älterer Server: nachziehen schaltet das Archiv ein, Zustand nennt den nötigen Neustart, danach an")
finally:
    datenspeicher.alle_stoppen()
    server.stoppen()
print("alle Prüfungen bestanden")
