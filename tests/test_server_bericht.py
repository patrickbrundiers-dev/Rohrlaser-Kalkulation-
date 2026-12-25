"""Serverbericht (Plan „Serverbetrieb robuster und besser“, Paket S0, Patrick 25.12.2026): nur lesende Messung.

Mit echtem zentralem Server, einem Verwalter (PB) und einer Mitarbeiterin (AB):
- am Server-Rechner (Verwalter-Login) sind alle Abschnitte lesbar: Kopf, Einstellungen, Verbindungen je Login,
  lange Abfragen (eine offene Transaktion wird gefunden), Sperren (eine wartende Sperre wird gefunden), Tabellen,
  Indizes, Kennzahlen, Dienst, Sicherung, Protokoll (Spiegel-Abrufe aus dem echten Server-Protokoll), WAL-Ordner;
- der Bericht ändert nichts (Zeilenzahlen und Programmtabellen vorher = nachher);
- mit dem Login der Mitarbeiterin bricht nichts ab (Abschnitte ohne Recht stehen unter „nicht lesbar“ oder sind leer);
- anonymisiert stehen keine Kürzel, Logins und Adressen mehr im Bericht;
- Befehl „--server bericht“ schreibt das ZIP mit Text und JSON; Knopf in der Serververwaltung ebenso;
- tempo.log-Abschnitte und Protokollzeilen werden richtig gezählt.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_bericht.py
"""
import json
import os
import socket
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import pg_lokal, server_betrieb as sb, server_bericht as SB, server_mehrplatz as sm  # noqa: E402
from rohrlaser import server_sicherung as ss  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen)


def ok(text):
    print("OK     " + text)


# ---------------------------------------------------------------- ohne Server: Protokoll und tempo.log
tmp0 = Path(tempfile.mkdtemp(prefix="rl_bericht0_"))
log = tmp0 / "pg_server.log"
log.write_text(
    "2026-12-24 10:00:00.1 CET [1] [unknown]@[unknown] [unknown] 10.0.0.5 LOG:  connection received: host=10.0.0.5\n"
    "2026-12-24 10:00:00.2 CET [1] rl_ab@rohrlaser [unknown] 10.0.0.5 LOG:  connection authorized: user=rl_ab "
    "database=rohrlaser application_name=Rohrlaser-Kalkulation (Sicherung) SSL enabled (protocol=TLSv1.3)\n"
    "2026-12-24 12:00:00.2 CET [2] rl_ab@rohrlaser [unknown] 10.0.0.5 LOG:  connection authorized: user=rl_ab "
    "database=rohrlaser application_name=Rohrlaser-Kalkulation (Sicherung) SSL enabled (protocol=TLSv1.3)\n"
    "2026-12-25 08:00:00.2 CET [3] rl_pb@rohrlaser [unknown] 10.0.0.6 LOG:  connection authorized: user=rl_pb "
    "database=rohrlaser application_name=Rohrlaser-Kalkulation SSL enabled (protocol=TLSv1.3)\n"
    "2026-12-25 08:00:01.2 CET [4] rl_pb@rohrlaser [unknown] 10.0.0.6 LOG:  connection authorized: user=rl_pb "
    "database=rohrlaser application_name=Rohrlaser-Kalkulation (Sicherung)\n", encoding="utf-8")
sp = SB.spiegel_abrufe([log])
assert sp["je_tag"] == {"2026-12-24": {"rl_ab": 2}, "2026-12-25": {"rl_pb": 1}}, sp
assert sp["summe_je_tag"] == {"2026-12-24": 2, "2026-12-25": 1}, sp
assert sp["anmeldungen_je_tag"]["2026-12-25"] == {"Rohrlaser-Kalkulation": 1, SB.SPIEGEL_PROGRAMM: 1}, sp
ok("Protokoll: Spiegel-Abrufe je Tag und Login, Anmeldungen je Programm")

tl = tmp0 / "tempo.log"
tl.write_text("2026-12-25 08:00:00 1.2 s | Server: Puls 1.1 s\n"
              "2026-12-25 08:01:00 2.6 s | Angebotsliste: neu laden 2.5 s, Server: Puls 0.3 s\n"
              "2026-12-25 08:02:00 0.7 s | Anderes 0.7 s\n", encoding="utf-8")
t = SB.tempo_abschnitte(tl)
assert t["Server: Puls"] == dict(anzahl=2, max_s=1.1, summe_s=1.4), t
assert t["Angebotsliste"]["anzahl"] == 1 and t["Angebotsliste"]["max_s"] == 2.5, t
assert t["Server: Live-Meldungen"]["anzahl"] == 0
ok("tempo.log: Server-Abschnitte gezählt (Anzahl, längstens, zusammen)")

sys.path.insert(0, str(HIER.parent / "werkzeuge"))
import schreibstellen  # noqa: E402

st = schreibstellen.finden()
assert len(st) > 50 and any(s["datei"] == "datenbank.py" and s["funktion"] == "Datenbank.position_neu"
                            and s["art"] == "INSERT" for s in st), len(st)
assert all(s["tabelle"] in ("angebote", "positionen") for s in st)
assert "| `datenbank.py` |" in schreibstellen.markdown(st)
ok(f"Schreibstellen (Stufe A): {len(st)} Stellen an angebote/positionen gefunden, Funktionen zugeordnet")

if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen (Rest): initdb läuft nicht als root")
    sys.exit(0)
try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen (Rest): keine PostgreSQL-Programme")
    sys.exit(0)


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp(prefix="rl_bericht_"))
PW_PB, PW_AB = "Geheim-PB-123", "Geheim-AB-456"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []


def platz(name, kuerzel, pw):
    os.environ["ROHRLASER_ARBEITSPLATZ"] = name
    merk = tmp / name / "Daten" / "rohrlaser.db"
    merk.parent.mkdir(parents=True, exist_ok=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden(kuerzel, pw)
    db = Datenbank(merk)
    offen.append(db)
    return db


def zaehlen(con):
    """Zeilen aller Programmtabellen (Beweis: der Bericht schreibt nichts)."""
    namen = [r[0] for r in con.execute("SELECT relname FROM pg_stat_user_tables ORDER BY 1").fetchall()]
    return {n: con.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] for n in namen if n != "bericht_probe"}


try:
    datei = server.einrichten("Testfirma", "PB", PW_PB)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
    db1 = platz("PC-EINS", "PB", PW_PB)
    db2 = platz("PC-ZWEI", "AB", PW_AB)
    sm.puls(db1)
    sm.puls(db2)
    db1.angebot_anlegen("Kunde Bericht", "Test") if hasattr(db1, "angebot_anlegen") else None

    # ein Spiegel wie im Notbetrieb (pg_dump mit dem Programmnamen von pg_abbild) -> steht im Server-Protokoll
    benutzer, pw = server._verwalter()
    umg = dict(ss._umgebung(pw), PGAPPNAME=SB.SPIEGEL_PROGRAMM)
    r = pg_lokal._lauf([ss._programm(server, "pg_dump"), *ss._ziel(server, benutzer, sb.DATENBANK), "-f", os.devnull],
                       env=umg, timeout=120)
    assert r.returncode == 0, r.stderr

    # eine lange offene Transaktion (AB) und eine wartende Sperre (zweite Verbindung wartet auf die erste)
    import psycopg
    halter = server.verwalter_verbinden(sb.DATENBANK)
    hc = halter.__enter__()
    hc.execute("CREATE TABLE IF NOT EXISTS bericht_probe (n int)")
    hc.execute("BEGIN")
    hc.execute("LOCK TABLE bericht_probe IN ACCESS EXCLUSIVE MODE")
    wartet = threading.Event()

    def warten():
        with server.verwalter_verbinden(sb.DATENBANK) as w:
            w.execute("SET application_name = 'Warteprobe'")
            wartet.set()
            try:
                w.execute("SELECT * FROM bericht_probe").fetchall()
            except psycopg.Error:
                pass
    th = threading.Thread(target=warten, daemon=True)
    th.start()
    wartet.wait(10)
    time.sleep(SB.LANG_S + 1.5)

    with server.verwalter_verbinden(sb.DATENBANK) as con:
        con.execute("SET lock_timeout = '3s'")
        vorher = zaehlen(con)
        con.execute("RESET lock_timeout")
        t0 = time.monotonic()
        b = SB.erheben(con, server=server)
        dauer = time.monotonic() - t0
        nachher = zaehlen(con)
    assert unter(dauer, 10), f"Bericht wartete {dauer:.1f} s (Sperre?)"
    assert vorher == nachher, "Bericht hat geschrieben"
    ab = b["abschnitte"]
    assert not b["fehler"], b["fehler"]
    for name in ("kopf", "info", "einstellungen", "verbindungen", "lange", "sperren", "tabellen", "indizes",
                 "kennzahlen", "dienst", "sicherung", "am_server"):
        assert name in ab, name
    assert ab["kopf"]["version"].startswith("PostgreSQL"), ab["kopf"]
    assert ab["info"]["name"] == "Testfirma", ab["info"]
    assert ab["einstellungen"]["max_connections"] == str(sb.MAX_VERBINDUNGEN), ab["einstellungen"]
    assert ab["einstellungen"]["lock_timeout"].startswith("0"), ab["einstellungen"]    # nicht der eigene Wert
    assert "archive_mode" in ab["einstellungen"]
    v = ab["verbindungen"]
    assert v["max_connections"] == sb.MAX_VERBINDUNGEN and v["gesamt"] >= 3, v
    assert "rl_ab" in v["je_login"] and "rl_pb" in v["je_login"], v["je_login"]
    assert any(x["transaktion_s"] >= SB.LANG_S for x in ab["lange"]), ab["lange"]
    assert ab["sperren"]["nicht_gewaehrt"] >= 1 and any(w["programm"] == "Warteprobe"
                                                         for w in ab["sperren"]["wartende"]), ab["sperren"]
    assert len(ab["tabellen"]) == SB.TABELLEN_MAX and any(t["tabelle"] == "positionen" for t in ab["tabellen"])
    assert ab["kennzahlen"]["commits"] > 0
    assert ab["statements"] is None                 # pg_stat_statements kommt erst mit S6
    assert ab["am_server"]["wal"]["groesse"] > 0, ab["am_server"]["wal"]
    assert sum(ab["am_server"]["spiegel"]["summe_je_tag"].values()) >= 1, ab["am_server"]["spiegel"]
    ok("Server-Rechner: alle Abschnitte lesbar, lange Transaktion und wartende Sperre gefunden, Spiegel im Protokoll")
    ok("nur lesend: Zeilen aller Programmtabellen vorher = nachher")

    hc.execute("ROLLBACK")
    halter.__exit__(None, None, None)
    th.join(10)

    txt = SB.text(b)
    for stueck in ("Serverbericht vom", "Verbindungen", "Größte Tabellen", "Spiegel-Abrufe", "Sperren"):
        assert stueck in txt, stueck
    an = SB.anonymisieren(b)
    roh = json.dumps(an["abschnitte"], ensure_ascii=False)
    for geheim in ("rl_ab", "rl_pb", "127.0.0.1", "Testfirma"):
        assert geheim not in roh, geheim
    assert an["anonym"] and "(anonymisiert)" in SB.text(an)
    ok("Text lesbar; anonymisiert ohne Logins, Adressen und Firmennamen")

    # Mitarbeiter-Login (wie der Knopf mit einem Nicht-Superuser): nichts bricht ab
    b2 = SB.erheben(db2.con, db=db2, tempo_log=tl)
    assert "kopf" in b2["abschnitte"] and "verbindungen" in b2["abschnitte"], (b2["abschnitte"].keys(), b2["fehler"])
    assert b2["abschnitte"]["am_platz"]["tempo"]["Server: Puls"]["anzahl"] == 2
    assert "am_server" not in b2["abschnitte"]
    ok(f"Mitarbeiter-Login: Bericht ohne Abbruch ({len(b2['fehler'])} Abschnitte nicht lesbar), Arbeitsplatz-Teil da")

    # Befehl --server bericht
    zeilen = []
    ziel = tmp / "Berichte"
    rc = sb.main(["bericht", "--ordner", str(server.daten.parent if server.daten.name == "Daten" else tmp / "Server"),
                  "--port", str(server.port), "--pfad", str(ziel), "--anonym"], ausgabe=zeilen.append)
    assert rc in (None, 0), (rc, zeilen)
    zips = list(ziel.glob("Serverbericht *.zip"))
    assert len(zips) == 1, zips
    with zipfile.ZipFile(zips[0]) as z:
        assert sorted(z.namelist()) == ["serverbericht.json", "serverbericht.txt"]
        j = json.loads(z.read("serverbericht.json"))
        assert j["anonym"] and "rl_ab" not in z.read("serverbericht.json").decode()
    assert any("Bericht gespeichert" in z for z in zeilen), zeilen[-3:]
    ok("Befehl „--server bericht --anonym“: ZIP mit Text und JSON")

    # Knopf in der Serververwaltung
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from rohrlaser import server_verwaltung_fenster as VF

    class F:
        stumm = True
        db = db1
        meldungen = []

        def meldung(self, t, fehler=False):
            self.meldungen.append((t, fehler))
    f = F()
    d = VF.VerwaltungDialog(None, db1)
    d.f = f
    assert any(k.text() == "Serverbericht erstellen …" for k in d.update_knoepfe)
    p = d.bericht(ziel=str(tmp / "Knopf"), anonym=False)
    assert p and Path(p).is_file(), f.meldungen
    with zipfile.ZipFile(p) as z:
        assert "Verbindungen" in z.read("serverbericht.txt").decode()
    ok("Serververwaltung: Knopf „Serverbericht erstellen …“ schreibt das ZIP")
    d.close()
finally:
    for db in offen:
        try:
            db.schliessen()
        except Exception:       # noqa: BLE001
            pass
    try:
        server.stoppen()
    except Exception:           # noqa: BLE001
        pass

print("Alle Tests bestanden.")
