"""Serverversion professionell ausbauen, Paket D (Patrick 29.11.2026): Update mit Pflichtsicherung und Rückweg.

Mit echtem zentralem Server (nicht als root):
- frische Sicherung (höchstens 15 min, Probe gut) genügt, ältere oder misslungene nicht;
- Verwalter startet eine neuere Version: ohne Server-Dienst und ohne frische Sicherung wird NICHT gehoben (klare
  Meldung, Server bleibt auf der alten Version);
- mit Server-Dienst: Sicherung „vor-update“ mit Probe, dann Heben; Protokoll mit Sicherung, Beginn und Ende;
- mit frischer Sicherung kein zweiter Auftrag;
- Mitarbeiter (kein Verwalter) kann nicht heben;
- Rückweg (--server rollback): jetziger Stand wird gesichert (vor-rollback), letzte Sicherung vor-update kommt
  zurück, Version wie vorher, Protokoll; ohne passende Sicherung klare Meldung;
- Server-Dienst legt seine Tabellen auch auf einem Server älterer Version selbst an.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_update.py
"""
import datetime
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import VERSION, pg_lokal, server_betrieb as sb, server_dienst as sd  # noqa: E402
from rohrlaser import server_sicherung as ss, server_update as su  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK     " + text)


jetzt = datetime.datetime(2026, 11, 29, 12, 0, 0)
assert su.frische_sicherung(dict(sicherung_gut="2026-11-29T11:50:00", sicherung_probe="ok"), jetzt=jetzt)
assert su.frische_sicherung(dict(sicherung_gut="2026-11-29T11:40:00", sicherung_probe="ok"), jetzt=jetzt) is None
assert su.frische_sicherung(dict(sicherung_gut="2026-11-29T11:55:00", sicherung_probe="abweichend"), jetzt=jetzt) is None
assert su.frische_sicherung(dict(), jetzt=jetzt) is None
ok("frische Sicherung: höchstens 15 min alt und Probe gut")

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


tmp = Path(tempfile.mkdtemp(prefix="rl_upd_"))
PW_PB, PW_AB = "Geheim-PB-123", "Geheim-AB-456"
ALT = "0.9.500"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []


def platz(name, kuerzel, pw):
    os.environ["ROHRLASER_ARBEITSPLATZ"] = name
    merk = tmp / name / "Daten" / "rohrlaser.db"
    merk.parent.mkdir(parents=True, exist_ok=True)
    if not merk.exists():
        sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden(kuerzel, pw)
    db = Datenbank(merk)
    offen.append(db)
    return db


def info():
    with server.verwalter_verbinden(sb.DATENBANK) as c:
        return sb.info_lesen(c)


def alt_setzen(sicherung_alt=True):
    """Server so tun lassen, als liefe er noch mit Version ALT (gleiches Schema), letzte Sicherung alt."""
    with server.verwalter_verbinden(sb.DATENBANK) as c:
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        sb.info_setzen(c, programm=ALT)
        if sicherung_alt:
            sb.info_setzen(c, sicherung_gut="2020-01-01T00:00:00")


def protokoll(art="update"):
    with server.verwalter_verbinden(sb.DATENBANK) as c:
        return [r[0] for r in c.execute("SELECT text FROM server_protokoll WHERE art = %s ORDER BY id", (art,))]


def schliessen():
    for d in offen:
        try:
            d.con.close()
        except Exception:       # noqa: BLE001
            pass
    offen.clear()


try:
    datei = server.einrichten("Testfirma", "PB", PW_PB)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN)
    db = platz("PC-EINS", "PB", PW_PB)
    db.angebot_neu(dict(kunde="Vor dem Update GmbH"))
    schliessen()
    assert info()["programm"] == VERSION

    # ---------------------------------------------- ohne Dienst und ohne frische Sicherung: kein Heben
    alt_setzen()
    su.WARTEN_S = 3
    try:
        platz("PC-EINS", "PB", PW_PB)
        raise AssertionError("ohne Sicherung gehoben")
    except su.UpdateFehler as e:
        assert "nicht innerhalb" in str(e) and ALT in str(e) and su.ANLASS in str(e), e
    schliessen()
    assert info()["programm"] == ALT, "Server bleibt auf der alten Version"
    assert any("Sicherung angefordert" in t for t in protokoll())
    ok("ohne Server-Dienst und ohne frische Sicherung wird nicht gehoben; Meldung mit Befehl, Server bleibt alt")

    # ---------------------------------------------- Mitarbeiter hebt nicht
    try:
        d2 = platz("PC-ZWEI", "AB", PW_AB)
        assert d2.server.zustand != sb.HEBEN and d2.server.nur_lesen
    except sb.ServerFehler:
        pass
    schliessen()
    assert info()["programm"] == ALT
    ok("Mitarbeiter ohne Verwalter-Recht hebt nie an")

    # ---------------------------------------------- mit Dienst: Sicherung vor-update, dann Heben
    def app():
        c = server.verwalter_verbinden(sb.DATENBANK)
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        return c
    with server.verwalter_verbinden(sb.DATENBANK) as c:          # wie ein Server älterer Version: ohne Tabelle
        c.execute(f"DROP TABLE IF EXISTS {sd.AUFTRAEGE}")
    w = sd.Waechter(server, app, lambda: server.verwalter_verbinden(sb.DATENBANK), VERSION, lambda t: None)
    halt = threading.Event()

    def dienst():
        while not halt.is_set():
            try:
                w.runde()
            except Exception as e:      # noqa: BLE001
                print("Dienst:", e)
            time.sleep(0.3)
    faden = threading.Thread(target=dienst, daemon=True)
    faden.start()
    su.WARTEN_S = 120
    try:
        vorher = len(ss.sicherungen(server))
        db = platz("PC-EINS", "PB", PW_PB)
        assert db.server.zustand == sb.OK and info()["programm"] == VERSION
        neu = ss.sicherungen(server)
        assert len(neu) == vorher + 1 and neu[0]["anlass"] == su.ANLASS and neu[0]["gut"], neu[:2]
        p = protokoll()
        assert any("Rücksicherungsprobe gut" in t for t in p), p
        assert any(f"{ALT} (Schema" in t and "beginnt" in t for t in p), p
        assert any("fertig in" in t and f"→ {VERSION}" in t for t in p), p
        assert [a["kunde"] for a in db.angebote()] == ["Vor dem Update GmbH"]
        schliessen()
        ok("mit Server-Dienst: Sicherung „vor-update“ mit Probe, dann Heben; Protokoll Sicherung/Beginn/Ende; "
           "Dienst legt seine Tabellen auf älterem Server selbst an")

        # frische Sicherung genügt, kein zweiter Auftrag
        alt_setzen(sicherung_alt=False)
        n_auftraege = len(sd.auftraege(app(), 50))
        db = platz("PC-EINS", "PB", PW_PB)
        assert info()["programm"] == VERSION and len(sd.auftraege(app(), 50)) == n_auftraege
        assert any("genügt" in t for t in protokoll())
        db.angebot_neu(dict(kunde="Nach dem Update AG"))
        schliessen()
        ok("frische Sicherung genügt: kein zweiter Auftrag, Heben gleich")
    finally:
        halt.set()
        faden.join(5)

    # ---------------------------------------------- Rückweg
    aus = []
    assert sb.main(["rollback", "--ordner", str(server.daten), "--port", str(server.port)],
                   ausgabe=aus.append) in (None, 0)
    assert info()["programm"] == ALT, info()["programm"]
    assert any(x["anlass"] == "vor-rollback" and x["gut"] for x in ss.sicherungen(server))
    assert any("Rückweg von Version" in t for t in protokoll("rollback")), protokoll("rollback")
    assert any("Update-Center" in str(x) for x in aus)
    with server.verwalter_verbinden(sb.DATENBANK) as c:
        kunden = sorted(r[0] for r in c.execute("SELECT kunde FROM angebote"))
    assert kunden == ["Vor dem Update GmbH"], kunden
    leer = sb.ZentralerServer(tmp / "Leer", port=freier_port())
    try:
        su.rollback(leer, melden=lambda t: None)
        raise AssertionError("Rückweg ohne Sicherung")
    except su.UpdateFehler as e:
        assert "vor-update" in str(e)
    ok("Rückweg: jetziger Stand gesichert (vor-rollback), Stand vor dem Update zurück (Version, Daten), Protokoll; "
       "ohne Sicherung klare Meldung")
finally:
    schliessen()
    server.stoppen("immediate")
print("alle Prüfungen bestanden")
