"""PostgreSQL-Lebenszyklus am Server (Plan „Serverbetrieb robuster“, Paket S9, Patrick 25.12.2026).

Prüft mit echtem zentralem Server:
- Version: laufend, Programme, Datenordner; Hinweis „Neustart ausstehend“, wenn die Programme neuer sind;
  Befehl „hauptversion“ ohne --neu-bin zeigt sie; Serverbericht und Lebenszeichen nennen sie;
- Hauptversion prüfen (16 → 17, wenn PostgreSQL 17 installiert ist, sonst 16 → 16 mit demselben Weg):
  Pflichtsicherung, pg_upgrade --check + Kopie in pg-neu, Probe mit Prüfwerten; danach läuft der alte Server
  weiter, Daten unverändert;
- Umstellen nur, wenn die Programme des Servers die neue Version haben; Umstellen (mit den neuen Programmen),
  Daten gleich, alter Ordner als Rückweg; „zurueck“ legt ihn wieder hin.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_pg_version.py
"""
import os
import socket
import sys
import tempfile
from pathlib import Path

os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import pg_lokal, server_betrieb as sb, server_pg_version as spv  # noqa: E402


def ok(text):
    print("OK     " + text)


if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
try:
    alt_bin = pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def zeilen(server):
    with server.programm_verbinden() as con:
        return [r[0] for r in con.execute("SELECT t FROM pv_probe ORDER BY id")]


neu_bin = alt_bin
for kandidat in sorted(Path("/usr/lib/postgresql").glob("*/bin"), reverse=True):
    if (kandidat / "pg_upgrade").exists() and spv.programm_version(kandidat)[0] > spv.programm_version(alt_bin)[0]:
        neu_bin = kandidat
        break
if not (Path(neu_bin) / pg_lokal._exe("pg_upgrade")).exists():
    print("übersprungen: pg_upgrade fehlt")
    sys.exit(0)

tmp = Path(tempfile.mkdtemp())
PW = "Geheim-PB-123"
server = sb.ZentralerServer(tmp / "Server", alt_bin, port=freier_port(), namen=("rohrlaser-srv",))
try:
    server.einrichten("Testfirma", "PB", PW)
    with server.programm_verbinden() as con:
        con.execute("CREATE TABLE pv_probe (id serial PRIMARY KEY, t text)")
        con.execute("INSERT INTO pv_probe (t) VALUES ('eins'), ('zwei')")
    alt_major, alt_text = spv.programm_version(alt_bin)
    neu_major, neu_text = spv.programm_version(neu_bin)
    with server.verwalter_verbinden() as con:
        z = spv.zustand(con, alt_bin)
    assert z["laufend"].startswith(str(alt_major)) and not z["neustart"], z
    assert spv.daten_version(server.pg) == alt_major
    z2 = spv.zustand(type("C", (), {"execute": lambda self, q: type("R", (), {
        "fetchone": lambda self: ("16.1 (Debian)",)})()})(), alt_bin)
    assert z2["neustart"] == (spv._num(alt_text) > (16, 1)), z2
    assert not z2["neustart"] or "Neustart des Servers ausstehend" in z2["text"], z2
    aus = []
    assert sb.main(["hauptversion", "--ordner", str(server.daten), "--port", str(server.port), "--bin", str(alt_bin)],
                   ausgabe=aus.append) == 0
    assert any(f"PostgreSQL {z['laufend']}" in x and f"Datenordner Version {alt_major}" in x for x in aus), aus
    from rohrlaser import server_bericht
    b = server_bericht.am_server(server)
    assert b["postgresql"]["programme"] == alt_text and b["postgresql"]["datenordner"] == alt_major, b["postgresql"]
    ok(f"Version: laufend {z['laufend']}, Programme {alt_text}, Datenordner {alt_major}; Neustart-Hinweis, Befehl "
       "hauptversion, Serverbericht")

    # ------------------------------------------------------------------ prüfen (nicht eingeschaltet)
    meld = []
    erg = spv.wechseln(server, neu_bin, melden=meld.append)
    assert erg["probe"] and not erg["umgestellt"] and erg["neu"].startswith(str(neu_major)), erg
    assert server.laeuft() and zeilen(server) == ["eins", "zwei"], "alter Server läuft weiter, Daten gleich"
    assert spv.daten_version(server.pg) == alt_major and (server.daten / spv.NEU / "PG_VERSION").exists()
    from rohrlaser import server_sicherung as ss
    assert any(x["anlass"] == "vor_Hauptversion" and x["gut"] for x in ss.sicherungen(server)), ss.sicherungen(server)
    ok(f"Hauptversion {alt_major} → {erg['neu']} geprüft: Pflichtsicherung, pg_upgrade --check + Kopie, Probe mit "
       "Prüfwerten; alter Server läuft weiter, Daten unverändert")

    # ------------------------------------------------------------------ umstellen nur mit neuen Programmen
    if neu_major != alt_major:
        try:
            spv.wechseln(server, neu_bin, umstellen=True, melden=None)
            raise AssertionError("umgestellt, obwohl die Programme des Servers alt sind")
        except spv.VersionFehler as e:
            assert "Umstellen erst" in str(e)
    with server.programm_verbinden() as con:
        con.execute("INSERT INTO pv_probe (t) VALUES ('drei')")
    server.stoppen()
    neu_server = sb.ZentralerServer(tmp / "Server", neu_bin, port=server.port, namen=("rohrlaser-srv",))
    erg2 = spv.wechseln(neu_server, neu_bin, umstellen=True, melden=None)
    assert erg2["umgestellt"] and zeilen(neu_server) == ["eins", "zwei", "drei"], zeilen(neu_server)
    assert spv.daten_version(neu_server.pg) == neu_major
    alt_ordner = Path(spv._merker(neu_server)["alt_ordner"])
    assert (alt_ordner / "PG_VERSION").exists()
    with neu_server.verwalter_verbinden() as con:
        assert spv.laufend(con).startswith(str(neu_major))
    ok(f"Umstellen (Programme {neu_text}): Daten gleich, alter Datenordner bleibt als Rückweg ({alt_ordner.name}); "
       + ("vorher mit alten Programmen abgelehnt" if neu_major != alt_major else "gleiche Hauptversion im Test"))

    with neu_server.programm_verbinden() as con:
        con.execute("INSERT INTO pv_probe (t) VALUES ('nach Wechsel')")
    weg = spv.zurueck(neu_server, alt_bin, melden=None)
    assert weg.exists() and spv.daten_version(neu_server.pg) == alt_major
    assert zeilen(neu_server) == ["eins", "zwei", "drei"], "Rückweg = Stand beim Wechsel"
    ok("Rückweg „zurueck“: alter Datenordner wieder in Betrieb (Stand beim Wechsel), neuer beiseite gelegt")
finally:
    try:
        sb.ZentralerServer(tmp / "Server", alt_bin, port=server.port).stoppen()
    except Exception:       # noqa: BLE001
        pass
print("alle Prüfungen bestanden")
