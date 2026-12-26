"""Serverbetrieb robuster, Paket S6 (Patrick 25.12.2026): Reiter „Leistung“ und pg_stat_statements.

Prüft mit echtem zentralem Server:
- postgresql.conf lädt pg_stat_statements (wenn die Bibliothek da ist) neben auth_delay; ältere Server bekommen es per
  ALTER SYSTEM (konfiguration_nachziehen);
- der Server-Dienst sammelt alle 10 min Abfragen, Tabellen, Indizes, Verbindungen in die Serverinfo; die
  Erweiterung liegt nur in der Datenbank „postgres“, nie in der Programmdatenbank (Systemaudit SA-02);
- Abfragen sind normalisiert ($1 …): keine Werte aus den Daten im Reiter;
- Aufblähung (tote Zeilen) und ungenutzte Indizes werden erkannt, es wird nichts geändert (kein VACUUM, kein Index);
- Reiter-Text für Verwalter.
Als root oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_leistung.py
"""
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import server_dienst as sd  # noqa: E402
from rohrlaser import server_leistung as sl  # noqa: E402


def ok(text):
    print("OK     " + text)


# ------------------------------------------------------------------ ohne Server
k = sd.konfiguration(bibliotheken_=["auth_delay", "pg_stat_statements"])
assert "shared_preload_libraries = 'auth_delay,pg_stat_statements'" in k and "auth_delay.milliseconds" in k
assert "pg_stat_statements.track = top" in k
assert "shared_preload_libraries = 'auth_delay'" in sd.konfiguration(True)
assert "shared_preload" not in sd.konfiguration(False)
assert "Noch keine Werte" in sl.text(None)
ok("Konfiguration: pg_stat_statements neben auth_delay, ohne Bibliothek unverändert")

if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
from rohrlaser import pg_lokal, server_betrieb as sb  # noqa: E402
from rohrlaser import server_verwaltung as V  # noqa: E402

try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp(prefix="rl_leistung_"))
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
try:
    server.einrichten("Testfirma", "PB", "Geheim-PB-123")
    if "pg_stat_statements" not in sd.bibliotheken(server):
        print("übersprungen (Serverteil): pg_stat_statements fehlt bei diesen PostgreSQL-Programmen")
        sys.exit(0)
    conf = (server.pg / "postgresql.conf").read_text(encoding="utf-8")
    assert "pg_stat_statements" in conf, conf[-600:]
    with server.verwalter_verbinden("postgres") as c:
        libs = c.execute("SHOW shared_preload_libraries").fetchone()[0]
        assert "pg_stat_statements" in libs, libs
        c.execute("ALTER SYSTEM SET shared_preload_libraries = 'auth_delay'")   # wie ein älterer Server
    server.stoppen()
    server.starten()
    with server.verwalter_verbinden(sb.DATENBANK) as c:
        neu = sd.konfiguration_nachziehen(c, server)
    assert "shared_preload_libraries" in neu, neu
    with server.verwalter_verbinden("postgres") as c:
        r = c.execute("SELECT setting, pending_restart FROM pg_settings WHERE name = 'shared_preload_libraries'"
                      ).fetchone()
    assert r[1], r                      # wirkt nach dem nächsten Neustart
    server.stoppen()
    server.starten()
    ok(f"läuft mit {libs}; älterer Server bekommt es per ALTER SYSTEM (nach Neustart)")

    def app():
        c = server.verwalter_verbinden(sb.DATENBANK)
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        return c

    with app() as c:                    # Arbeit, die auffallen soll
        c.execute("CREATE TABLE IF NOT EXISTS leistung_probe (id serial PRIMARY KEY, name text, wert int)")
        c.execute("CREATE INDEX IF NOT EXISTS leistung_probe_wert ON leistung_probe (wert)")
        for i in range(3000):
            c.execute("INSERT INTO leistung_probe (name, wert) VALUES (%s, %s)", (f"Geheim-Kunde-{i}", i))
        c.execute("DELETE FROM leistung_probe WHERE id % 3 <> 0")
        for _ in range(8):
            c.execute("SELECT count(*) FROM leistung_probe WHERE name LIKE %s", ("Geheim-Kunde-1%",))
    meldungen = []
    w = sd.Waechter(server, app, lambda: server.verwalter_verbinden(sb.DATENBANK), "9.9.9", meldungen.append)
    w.runde()
    w.schliessen()
    with app() as c:
        d = sl.lesen(sb.info_lesen(c))
        drin = c.execute("SELECT count(*) FROM pg_extension WHERE extname = 'pg_stat_statements'").fetchone()[0]
        n_tot = c.execute("SELECT n_dead_tup FROM pg_stat_user_tables WHERE relname = 'leistung_probe'").fetchone()[0]
    assert d is not None and d["zeit"], meldungen
    assert drin == 0, "Erweiterung darf nicht in der Programmdatenbank liegen"
    with server.verwalter_verbinden("postgres") as c:
        assert c.execute("SELECT count(*) FROM pg_extension WHERE extname = 'pg_stat_statements'").fetchone()[0] == 1
    assert d["abfragen"], d.get("abfragen_fehler")
    alle = " ".join(a["abfrage"] for a in d["abfragen"])
    assert "Geheim-Kunde" not in alle and "$1" in alle, alle[:500]
    ok(f"Dienst sammelt {len(d['abfragen'])} langsamste Abfragen (normalisiert, ohne Werte), Erweiterung nur in "
       "„postgres“")

    probe = [t for t in d["tabellen"] if t["tabelle"] == "leistung_probe"]
    assert probe and probe[0]["tot"] >= 1000, (probe, n_tot)
    assert probe[0]["aufgeblaeht"], probe
    assert any(i["index"] == "leistung_probe_wert" for i in d["ungenutzt"]), d["ungenutzt"]
    assert not any(i["index"].endswith("_pkey") for i in d["ungenutzt"])
    assert d["verbindungen"] and d["statistik_seit"] is not None
    with app() as c:
        assert c.execute("SELECT n_dead_tup FROM pg_stat_user_tables WHERE relname = 'leistung_probe'"
                         ).fetchone()[0] >= 1000, "nichts automatisch aufgeräumt"
    ok(f"Aufblähung erkannt ({probe[0]['tot']} tote Zeilen), ungenutzter Index gemeldet, nichts geändert")

    class Srv:
        verwalter = True
        name, host, port = "srv", "127.0.0.1", server.port

    class Db:
        pass
    db = Db()
    db.server = Srv()
    with app() as c:
        db.con = c
        t = V.leistung_text(db)
    assert "Langsamste Abfragen" in t and "leistung_probe" in t and "⚠ leistung_probe" in t, t[:800]
    assert "nichts automatisch" in t
    w2 = sd.Waechter(server, app, lambda: server.verwalter_verbinden(sb.DATENBANK), "9.9.9", meldungen.append)
    w2._leistung_zeit = __import__("time").monotonic()
    assert w2.leistung(None) is None, "höchstens alle 10 Minuten"
    ok("Reiter-Text für Verwalter; Dienst sammelt höchstens alle 10 Minuten")
    print("Alle Prüfungen des Reiters Leistung bestanden.")
finally:
    try:
        server.stoppen()
    except Exception as e:      # noqa: BLE001
        print("Hinweis beim Stoppen:", e)
    shutil.rmtree(tmp, ignore_errors=True)
