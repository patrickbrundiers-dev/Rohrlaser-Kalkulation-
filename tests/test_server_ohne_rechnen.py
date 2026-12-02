"""Der Server rechnet nicht (Patrick 02.12.2026): STEP-Messung und Kalkulation nur am Arbeitsplatz.

Ohne Datenbank (immer):
- kein Modul server_rechnen, keine Einstellung rechnen_ort, kein Fenster „Rechnen am Server“, keine Vormessung am
  Server; der Zwischenspeicher der Messung liegt im Serverbetrieb neben der lokalen Datenbank;
- der Server-Dienst lädt weder Messprogramm noch CAD-Kern (Quelltext), --server rechnen meldet „nicht mehr
  unterstützt“ und startet nur den Dienst; Aufgabenplanung „Rohrlaser-Server Dienst“, alte Aufgabe wird ausgetragen;
- Server-Setup ohne STEP-Import (Ausschluss + Aufräumen), Server-Update installiert STEP-Import nicht und entfernt
  einen alten Rest; Programmprüfung ohne STEP-Import-Ordner ohne Befund; server_rechnen.pyd zählt als Rest.
Mit echtem zentralem Server (nicht als root, mit PostgreSQL-Programmen):
- Dienst legt server_auftraege/server_dienste an, nie die alten Tabellen; Rechenaufträge verweigert die Datenbank;
- Übergang: ein Dienst bis 0.9.612 (alte Tabelle) wird erkannt und bekommt den Update-Auftrag in seine Tabelle;
- Altlasten: anzeigen, Löschen nur ohne laufenden alten Dienst und nur nach guter Sicherung.

Aufruf: python tests/test_server_ohne_rechnen.py
"""
import importlib.util
import json
import os
import socket
import sys
import tempfile
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
PROGRAMM = HIER.parent / "programm"
sys.path.insert(0, str(PROGRAMM))

from rohrlaser import anfrage_vorab, echtheit, server_auftraege as sa, server_betrieb as sb  # noqa: E402
from rohrlaser import server_dialog, server_fernupdate as fu, server_sicherung as ss  # noqa: E402
from rohrlaser import stammdaten, step_einstellungen, update  # noqa: E402


def ok(text):
    print("OK     " + text)


tmp = Path(tempfile.mkdtemp())

# ------------------------------------------------------------------ Arbeitsplatz rechnet selbst
assert importlib.util.find_spec("rohrlaser.server_rechnen") is None
assert "rechnen_ort" not in {e.name for e in stammdaten.EINSTELLUNGEN}
assert not hasattr(server_dialog, "vorrechnen")
quelle = {p.name: p.read_text(encoding="utf-8") for p in (PROGRAMM / "rohrlaser").glob("*.py")}
for name, text in quelle.items():
    assert "server_rechnen" not in text or name in ("server_auftraege.py", "update.py"), name
    assert "am_server_rechnen" not in text, name


class Db:
    pfad = tmp / "PC" / "Daten" / "rohrlaser.db"
    server = types.SimpleNamespace(kuerzel="PB", platz="PC")

    def einstellung(self, _name):
        return None


assert step_einstellungen.cache_ordner(Db()) == tmp / "PC" / "Daten" / "STEP-Cache", "lokal, auch im Serverbetrieb"
args = step_einstellungen.mess_argumente(Db())
assert args[args.index("--cache") + 1] == str(tmp / "PC" / "Daten" / "STEP-Cache")
assert float(args[args.index("--cache-mb") + 1]) == 500, "kein Mindestwert für einen gemeinsamen Speicher mehr"
assert '"server"' not in quelle["anfrage_vorab.py"] and "job.get(\"server\")" not in quelle["anfrage_vorab.py"]
assert anfrage_vorab.auftrag(types.SimpleNamespace(einstellung=lambda n: "nein"), PROGRAMM, None) is None
assert "server_dialog.vorrechnen" not in quelle["angebot_fenster.py"]
ok("Arbeitsplatz: kein Rechnen am Server, keine Einstellung dafür, Zwischenspeicher immer lokal")

# ------------------------------------------------------------------ Server-Dienst ohne Messprogramm
dienst_quelle = quelle["server_auftraege.py"]
for verboten in ("subprocess", "messprogramm", "STEP-Import.exe", "import OCP", "from . import step"):
    assert verboten not in dienst_quelle, verboten
i = quelle["server_betrieb.py"].index("def dienst(")
dienst_fn = quelle["server_betrieb.py"][i:quelle["server_betrieb.py"].index("\ndef ", i + 5)]
assert "messprogramm" not in dienst_fn and " step" not in dienst_fn, "Dienst lädt kein Messprogramm"
assert sa.ARTEN == ("uebernahme", "server_update")

gestartet = []


class FakeDienst:
    name, version, ablage = "X", "0", "A"

    def einmal(self):
        gestartet.append("einmal")
        return 0

    def abmelden(self):
        pass


_alt = sb.dienst
sb.dienst = lambda s, ausgabe=print, aufruf=None: (gestartet.append(aufruf), FakeDienst())[1]
try:
    aus = []
    assert sb.main(["rechnen", "--ordner", str(tmp / "S"), "--einmal"], ausgabe=aus.append) == 0
    assert "nicht mehr unterstützt" in aus[0] and sa.AUFGABE in aus[0], aus
    assert gestartet == [sa.ALT_BEFEHL, "einmal"], gestartet
    gestartet.clear()
    aus.clear()
    assert sb.main(["dienst-laufen", "--ordner", str(tmp / "S"), "--einmal"], ausgabe=aus.append) == 0
    assert gestartet == [sa.BEFEHL, "einmal"] and not any("nicht mehr" in z for z in aus), aus
finally:
    sb.dienst = _alt
liste = ss.aufgaben(types.SimpleNamespace(port=5432), r"C:\P\R.exe", r"D:\S", anlegen=False, konto="FIRMA\\pb")
assert [n for n, _ in liste][1] == sa.AUFGABE and "dienst-laufen" in liste[1][1] and "rechnen" not in liste[1][1]
assert "sa.ALT_AUFGABE" in quelle["server_sicherung.py"] and "/Delete" in quelle["server_sicherung.py"]
from rohrlaser import server_entfernen  # noqa: E402
assert sa.AUFGABE in server_entfernen.AUFGABEN and sa.ALT_AUFGABE in server_entfernen.AUFGABEN
z = fu.neustart_befehl(False)
assert any(sa.AUFGABE in x and sa.ALT_AUFGABE in x for x in z), z
ok("Server-Dienst ohne Messprogramm; --server rechnen meldet „nicht mehr unterstützt“ und startet nur den Dienst; "
   "Aufgabe „Rohrlaser-Server Dienst“, alte wird ausgetragen; Neustart nach Update mit beiden Namen")

# ------------------------------------------------------------------ Serverpaket ohne STEP-Import
iss = (PROGRAMM / "installer" / "server.iss").read_text(encoding="utf-8")
zeile = next(x for x in iss.splitlines() if x.startswith('Source: "{#Quelle}'))
assert "\\STEP-Import" in zeile, zeile
assert "[InstallDelete]" in iss and 'Name: "{app}\\STEP-Import"' in iss.split("[InstallDelete]")[1].split("[")[0]
assert '/Run /TN ""Rohrlaser-Server Dienst""' in iss
yml = (HIER.parent / ".github" / "workflows" / "paket.yml").read_text(encoding="utf-8")
assert "STEP-Import darf nicht im Server-Setup sein" in yml
inst = tmp / "inst"
(inst / "STEP-Import" / "_internal").mkdir(parents=True)
(inst / "STEP-Import" / "STEP-Import.exe").write_bytes(b"alt")
(inst / "STEP-Import" / "_internal" / "OCP.pyd").write_bytes(b"alt")
online = {"dateien": {"Rohrlaser-Angebotskalkulation.exe": {"paket": "p1", "groesse": 3, "sha256": "a" * 64},
                      "STEP-Import/STEP-Import.exe": {"paket": "p2", "groesse": 5, "sha256": "b" * 64},
                      "STEP-Import/_internal/OCP.pyd": {"paket": "p2", "groesse": 7, "sha256": "c" * 64}},
          "pakete": {"p1": {"groesse": 10}, "p2": {"groesse": 90}}}
plan = update.planen(inst, online, None)
assert set(plan["neu"]) == set(online["dateien"]) and plan["pakete"] == ["p1", "p2"]
p = fu.nur_infrastruktur(inst, online, plan)
assert p["neu"] == ["Rohrlaser-Angebotskalkulation.exe"] and p["pakete"] == ["p1"] and p["groesse"] == 10, p
assert p["weg"] == ["STEP-Import/STEP-Import.exe", "STEP-Import/_internal/OCP.pyd"], p["weg"]
assert fu.am_server_ausgeschlossen("STEP-Import\\x.dll") and not fu.am_server_ausgeschlossen("pgsql/bin/x.dll")
# Übergang (Codex-Review #767): Fernupdate über den alten Dienst brachte STEP-Import mit, der neue Dienst nimmt es
# beim Start ganz heraus (erst umbenennen, dann löschen; ein halber Rest eines früheren Laufs geht mit)
(inst / "STEP-Import.weg123").mkdir()
(inst / "STEP-Import.weg123" / "x.dll").write_bytes(b"rest")
(inst / "pgsql").mkdir()
(inst / "pgsql" / "bleibt.dll").write_bytes(b"pg")
meld = []
assert fu.rechenteile_entfernen(inst, meld.append) == ["STEP-Import"], meld
assert not (inst / "STEP-Import").exists() and not list(inst.glob("STEP-Import*")), list(inst.iterdir())
assert (inst / "pgsql" / "bleibt.dll").is_file()
assert fu.rechenteile_entfernen(inst, meld.append) == []
assert "rechenteile_entfernen" in dienst_fn
ok("Server-Setup ohne STEP-Import (Ausschluss, Rest wird gelöscht, Build prüft es); Server-Update installiert "
   "STEP-Import nicht und räumt einen alten Rest weg; nach dem Übergang über den alten Dienst nimmt der neue "
   "Dienst es beim Start heraus")

# Programmprüfung: Server ohne STEP-Import-Ordner ist kein Befund, ein halber Ordner schon
pr = tmp / "pruef"
(pr / "_internal" / "rohrlaser").mkdir(parents=True)
(pr / "Rohrlaser-Angebotskalkulation.exe").write_bytes(b"exe")
(pr / "_internal" / "rohrlaser" / "kern.pyd").write_bytes(b"kern")
sha = echtheit._sha256
liste_ = {"dateien": {"Rohrlaser-Angebotskalkulation.exe": {"sha256": sha(pr / "Rohrlaser-Angebotskalkulation.exe")},
                      "_internal/rohrlaser/kern.pyd": {"sha256": sha(pr / "_internal" / "rohrlaser" / "kern.pyd")},
                      "STEP-Import/STEP-Import.exe": {"sha256": "d" * 64},
                      "STEP-Import/_internal/step_messen.pyd": {"sha256": "e" * 64}}}
(pr / update.DATEILISTE).write_text(json.dumps(liste_), encoding="utf-8")
assert echtheit.pruefen(pr, schluessel=[]) == "", echtheit.pruefen(pr, schluessel=[])
(pr / "STEP-Import").mkdir()
assert "fehlt" in echtheit.pruefen(pr, schluessel=[])
assert "server_rechnen" in update.FRUEHERE_MODULE
assert update.ist_rest("_internal/rohrlaser/server_rechnen.cp312-win_amd64.pyd")
ok("Programmprüfung: Server ohne Messprogramm ohne Befund; liegengebliebenes server_rechnen.pyd ist ein Rest")

# ------------------------------------------------------------------ mit echtem Server
if hasattr(os, "getuid") and os.getuid() == 0:
    print("Datenbankteil übersprungen: initdb läuft nicht als root")
    print("alle Prüfungen bestanden")
    sys.exit(0)
from rohrlaser import pg_lokal  # noqa: E402

try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("Datenbankteil übersprungen: keine PostgreSQL-Programme")
    print("alle Prüfungen bestanden")
    sys.exit(0)


def freier_port():
    with socket.socket() as s_:
        s_.bind(("127.0.0.1", 0))
        return s_.getsockname()[1]


server = sb.ZentralerServer(tmp / "Server", port=freier_port())
try:
    server.einrichten("Testfirma", "PB", "Geheim-PB-123", str(tmp / "Server" / sb.ABLAGE_ORDNER))
    ablage = server.ablage_ordner()

    def da(c, t):
        return c.execute("SELECT to_regclass(%s)", (f"public.{t}",)).fetchone()[0] is not None
    d = sa.Dienst(server.programm_verbinden, ablage, "9.9.9", name="TEST", ausgabe=lambda *_: None)
    d.server = server
    assert d.einmal() == 0
    with server.programm_verbinden() as c:
        assert da(c, sa.AUFTRAEGE) and da(c, sa.DIENSTE)
        assert not da(c, sa.ALT_AUFTRAEGE) and not da(c, sa.ALT_RECHNER), "alte Rechentabellen nie angelegt"
        assert sa.dienst_da(c, "9.9.9") == 1 and sa.dienst_version(c) == ("9.9.9", False)
        assert not c.execute("SELECT count(*) FROM pg_proc WHERE proname = 'rl_rechnen_melden'").fetchone()[0]
        import psycopg
        try:
            with c.transaction():
                c.execute(f"INSERT INTO {sa.AUFTRAEGE} (art, schluessel, dateien, args, version, zustand) VALUES "
                          "('step', 'x', '[]', '[]', '9.9.9', 'neu')")
            raise AssertionError("Rechenauftrag angenommen")
        except psycopg.errors.CheckViolation:
            pass
    pgv = types.SimpleNamespace(con=server.programm_verbinden())
    try:
        try:
            sa.einreichen(pgv, "step", ["a.step"], [], "9.9.9")
            raise AssertionError("einreichen nahm einen Rechenauftrag an")
        except sa.AuftragUngueltig:
            pass
        nr = sa.einreichen(pgv, sa.ART_UEBERNAHME, ["_Uebernahme/x.db"], ["--sha256", "0"], "9.9.9", "PB", "PC")
        assert sa.offen(pgv, sa.ART_UEBERNAHME) == nr
        sa.abbrechen(pgv, nr)
        assert sa.zustand(pgv, nr)["zustand"] == sa.ABGEBROCHEN
    finally:
        pgv.con.close()
    ok("Server-Dienst legt nur server_auftraege/server_dienste an; Rechenaufträge verweigern Programm und Datenbank")

    # Übergang: Dienst bis 0.9.612 mit alter Tabelle
    with server.programm_verbinden() as c:
        c.execute(f"DELETE FROM {sa.DIENSTE}")
        c.execute(f"CREATE TABLE {sa.ALT_AUFTRAEGE} (id BIGSERIAL PRIMARY KEY, art TEXT NOT NULL, schluessel TEXT "
                  "NOT NULL, dateien TEXT NOT NULL, args TEXT NOT NULL, netze BOOLEAN, version TEXT, zustand TEXT NOT "
                  "NULL, fortschritt INTEGER DEFAULT 0, gesamt INTEGER DEFAULT 0, text TEXT, meldung TEXT, kuerzel "
                  "TEXT, platz TEXT, rechner TEXT, login TEXT, angelegt TIMESTAMPTZ DEFAULT now(), begonnen "
                  "TIMESTAMPTZ, fertig TIMESTAMPTZ, zeit TIMESTAMPTZ DEFAULT now())")
        c.execute(f"CREATE TABLE {sa.ALT_RECHNER} (name TEXT PRIMARY KEY, version TEXT, prozesse INTEGER, seit "
                  "TIMESTAMPTZ, zeit TIMESTAMPTZ, auftrag BIGINT)")
        c.execute(f"INSERT INTO {sa.ALT_RECHNER} VALUES ('ALT', '0.9.612', 0, now(), now(), NULL)")
        assert sa.dienst_version(c) == ("0.9.612", True)
        assert sa.dienst_version(c, alt=False) == (None, False)
    pgv = types.SimpleNamespace(con=server.programm_verbinden())
    try:
        nr = sa.einreichen(pgv, sa.ART_SERVER_UPDATE, ["_Update/a.rlupdate"], ["--quelle", "datei"], "0.9.612",
                           alt=True)
        assert sa.offen(pgv, sa.ART_SERVER_UPDATE, alt=True) == nr and sa.zustand(pgv, nr, alt=True)["zustand"] == "neu"
        try:
            sa.einreichen(pgv, sa.ART_UEBERNAHME, ["x"], [], "0.9.612", alt=True)
            raise AssertionError("alte Tabelle nur für das Server-Update")
        except sa.AuftragUngueltig:
            pass
        sa.abbrechen(pgv, nr, alt=True)
    finally:
        pgv.con.close()
    ok("Übergang: Dienst bis 0.9.612 wird erkannt, das Server-Update geht in seine Tabelle (sonst nichts)")

    # Altlasten
    (ablage / "STEP-Cache" / "ab").mkdir(parents=True)
    (ablage / "STEP-Cache" / "ab" / "x.json").write_bytes(b"x" * 2000)
    (ablage / "_Rechnen" / "123").mkdir(parents=True)
    (ablage / "_Rechnen" / "123" / "a.step").write_bytes(b"step")
    with server.programm_verbinden() as c:
        a = sa.altlasten(c, ablage)
        assert {t for t, _ in a["tabellen"]} == {sa.ALT_AUFTRAEGE, sa.ALT_RECHNER} and a["rechner_aktiv"]
        assert len(a["ordner"]) == 2 and "ACHTUNG" in sa.altlasten_text(a)
        gesichert = []
        try:
            sa.altlasten_entfernen(c, ablage, lambda: gesichert.append(1) or {"gut": True, "datei": "x"},
                                   melden=lambda *_: None)
            raise AssertionError("gelöscht, obwohl der alte Dienst läuft")
        except RuntimeError as e:
            assert "läuft noch" in str(e) and not gesichert
        c.execute(f"UPDATE {sa.ALT_RECHNER} SET zeit = now() - interval '1 hour'")
        try:
            sa.altlasten_entfernen(c, ablage, lambda: {"gut": False, "datei": "x"}, melden=lambda *_: None)
            raise AssertionError("gelöscht ohne gute Sicherung")
        except RuntimeError as e:
            assert "Sicherung" in str(e)
        assert da(c, sa.ALT_AUFTRAEGE) and (ablage / "STEP-Cache").is_dir(), "nichts gelöscht"
        sa.altlasten_entfernen(c, ablage, lambda: {"gut": True, "datei": "Sicherung/x.pgdump"}, melden=lambda *_: None)
        assert not da(c, sa.ALT_AUFTRAEGE) and not da(c, sa.ALT_RECHNER) and da(c, sa.AUFTRAEGE)
        assert not (ablage / "STEP-Cache").exists() and not (ablage / "_Rechnen").exists()
        assert sa.altlasten_text(sa.altlasten(c, ablage)).startswith("Keine Reste")
    ok("Altlasten: angezeigt; Löschen nur ohne laufenden alten Dienst und nach guter Sicherung, dann vollständig")
    print("alle Prüfungen bestanden")
finally:
    try:
        server.stoppen()
    except Exception:       # noqa: BLE001
        pass
