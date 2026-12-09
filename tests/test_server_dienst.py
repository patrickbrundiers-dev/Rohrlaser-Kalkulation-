"""Serverversion professionell ausbauen, Paket A (Patrick 29.11.2026): Server-Kern im Dauerbetrieb.

Ohne Datenbank:
- pg_hba-Abschnitt: freigegebene Netze (samenet, Netz; „alle“ und öffentliche Netze nie), Verwalter nur lokal, Sperren je Kürzel/Adresse,
  127.0.0.1 nie gesperrt, alte Zeilen von S1 (0.0.0.0/0) werden ersetzt, mehrfaches Einsetzen ändert nichts;
- Fehlversuche aus dem Server-Protokoll (Kürzel und Adresse, auch wenn der Programmname Leerzeichen hat), Leser
  liest nur neue ganze Zeilen und beginnt nach dem Tageswechsel (abgeschnittene Datei) von vorn;
- Sperrdauer 60 s, verdoppelt, höchstens 60 min; Systemwerte (CPU, RAM, Platte, Laufzeit) ohne Fremdbibliothek;
- Windows-Dienst: Befehle (icacls NetworkService, pg_ctl register, sc failure) und Ablauf mit Test-Ausführung.
Mit echtem zentralem Server (nicht als root):
- Einrichten schreibt den Abschnitt und das Protokoll in Tagesdateien; Lebenszeichen mit Systemwerten, Zustand
  für Verwaltung und „status“;
- Anmeldeschutz: 5 falsche Passwörter aus dem Netz sperren das Kürzel, danach wird auch das richtige Passwort
  abgewiesen (kein Hinweis, ob es stimmt); Entsperren hebt es auf; Protokolleintrag;
- Sitzungen: Verwalter sieht die Verbindungen, meldet einen Mitarbeiter ab (Verbindung getrennt, Abmeldung für
  dessen Puls lesbar); ein Mitarbeiter darf das nicht;
- Befehle status, netz, schutz, sitzungen, abmelden.

Aufruf: python tests/test_server_dienst.py
"""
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

from rohrlaser import pg_lokal, server_betrieb as sb, server_dienst as sd  # noqa: E402


def ok(text):
    print("OK     " + text)


tmp = Path(tempfile.mkdtemp(prefix="rl_dienst_"))

# ------------------------------------------------------------------ pg_hba-Abschnitt
alt = ("local all all scram-sha-256\nhost all all 127.0.0.1/32 scram-sha-256\n\n"
       "# Rohrlaser-Kalkulation: Arbeitsplätze im Netz nur mit TLS und Passwort\n"
       "hostssl all all 0.0.0.0/0 scram-sha-256\nhostssl all all ::/0 scram-sha-256\n")
ab = sd.hba_abschnitt(["samenet"], ["rohrlaser_admin"], [("kuerzel", "rl_ab", "2026-11-29 10:00"),
                                                          ("adresse", "10.1.2.3", "x"), ("adresse", "127.0.0.1", "x"),
                                                          ("kuerzel", "rl_x\"; trust", "x"), ("adresse", "kaputt", "x")])
neu = sd.hba_einsetzen(alt, ab)
assert "0.0.0.0/0" not in neu and "host all all 127.0.0.1/32 scram-sha-256" in neu
assert neu.index('"rohrlaser_admin" all reject') < neu.index("samenet scram-sha-256")
assert 'hostssl all "rl_ab" all reject' in neu and "hostssl all all 10.1.2.3/32 reject" in neu
assert "127.0.0.1/32 reject" not in neu and "trust" not in neu and "kaputt" not in neu
assert neu.index("10.1.2.3/32 reject") < neu.index("samenet scram-sha-256"), "Sperren vor der Freigabe"
assert sd.hba_einsetzen(neu, ab) == neu, "zweites Einsetzen ändert nichts"
assert sd.netz_pruefen("LocalSubnet") == ["samenet"]
assert sd.netz_pruefen("192.168.1.7/24") == ["192.168.1.0/24"]
for falsch in ("192.168.1.0/24 trust", "irgendwas", "all\nhost all all 0.0.0.0/0 trust", "alle", "all",
               "0.0.0.0/0", "8.8.8.0/24"):
    try:
        sd.netz_pruefen(falsch)
        raise AssertionError(f"Netz {falsch!r} angenommen")
    except ValueError:
        pass
ok("pg_hba: Netze, Verwalter nur lokal, Sperren vor der Freigabe, 127.0.0.1 nie gesperrt, alte Zeilen ersetzt")

# ------------------------------------------------------------------ Protokoll lesen
zeilen = [
    '2026-11-29 08:00:01.123 UTC [4711] rl_ab@rohrlaser Rohrlaser-Kalkulation (Server) 192.168.1.20 FATAL:  '
    'password authentication failed for user "rl_ab"',
    '2026-11-29 08:00:02.000 UTC [4712] [unbekannt]@[unbekannt]  10.0.0.9 FATAL:  password authentication failed '
    'for user "admin"',
    '2026-11-29 08:00:03.000 UTC [4713] rl_ab@rohrlaser psql ::1 FATAL:  password authentication failed for user '
    '"rl_ab"',
    "2026-11-29 08:00:04.000 UTC [4714] rl_pb@rohrlaser x 192.168.1.21 LOG:  connection authorized: user=rl_pb",
]
assert sd.fehlversuche(zeilen) == [("rl_ab", "192.168.1.20"), ("admin", "10.0.0.9"), ("rl_ab", "::1")]


class _S:
    pass


srv = _S()
srv.daten = tmp / "S"
srv.pg = srv.daten / "pg"
(srv.pg / "log").mkdir(parents=True)
log = srv.pg / "log" / "postgresql-Sun.log"
log.write_text(zeilen[0] + "\n", encoding="utf-8")
leser = sd.LogLeser(srv)
assert leser.neue_zeilen() == [], "alte Fehlversuche zählen nicht"
with open(log, "a", encoding="utf-8") as f:
    f.write(zeilen[1] + "\n" + "halbe Zei")
assert leser.neue_zeilen() == [zeilen[1]], "nur ganze neue Zeilen"
with open(log, "a", encoding="utf-8") as f:
    f.write("le\n")
assert leser.neue_zeilen() == ["halbe Zeile"]
log.write_text(zeilen[2] + "\n", encoding="utf-8")           # Tageswechsel: Datei abgeschnitten
assert leser.neue_zeilen() == [zeilen[2]]
assert [sd._sperr_dauer(n) for n in (1, 2, 3, 7, 20)] == [60, 120, 240, 3600, 3600]
w1 = sd.systemwerte(tmp)
time.sleep(0.2)
w2 = sd.systemwerte(tmp, w1)
assert w2["platte_gesamt"] and w2["platte_frei"] is not None and w2["kerne"] and w2["rechner"]
if Path("/proc/stat").exists():
    assert w2["ram_gesamt"] and w2["cpu"] is not None and 0 <= w2["cpu"] <= 100 and w2["laufzeit_s"] > 0
ok("Protokoll: Fehlversuche mit Kürzel und Adresse, nur neue ganze Zeilen, Tageswechsel; Sperrdauer; Systemwerte")

# ------------------------------------------------------------------ Windows-Dienst (Befehle)
srv.bin = Path(r"C:\Programme\NexTube Server\pgsql\bin")
srv.port = 5432
b = sd.dienst_befehle(srv)
assert b[0][0] == "icacls" and "*S-1-5-20:(OI)(CI)F" in b[0]
assert b[1][1] == "register" and b[1][b[1].index("-N") + 1] == sd.DIENST_NAME and "auto" in b[1]
assert b[1][b[1].index("-U") + 1] == sd.DIENST_KONTO and "-p 5432" in b[1]
assert b[3][:2] == ["sc", "failure"] and "restart/5000/restart/30000/restart/60000" in b[3]
srv.laeuft = lambda: False
gelaufen = []
out = sd.dienst_einrichten(srv, ausfuehren=lambda x: (gelaufen.append(x) or (0, "")))
assert gelaufen[-1] == ["sc", "start", sd.DIENST_NAME] and len(out) == len(b) + 1
try:
    sd.dienst_einrichten(srv, ausfuehren=lambda x: (5, "Zugriff verweigert") if x[0] == "icacls" else (0, ""))
    raise AssertionError("Fehler bei icacls übergangen")
except sd.DienstFehler as e:
    assert "Zugriff verweigert" in str(e)
ok("Windows-Dienst: NetworkService, Starttyp automatisch, Neustart nach Absturz; Fehler brechen ab")

# ------------------------------------------------------------------ mit echtem Server
if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen (Server): initdb läuft nicht als root")
    sys.exit(0)
try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen (Server): keine PostgreSQL-Programme")
    sys.exit(0)
import psycopg  # noqa: E402


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def eigene_adresse():
    """Adresse dieses Rechners im Netz (nicht 127.0.0.1): so kommt eine Anmeldung „aus dem Netz“."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.254.254.254", 1))
            ip = s.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith("127.") else ip


PW_PB, PW_AB = "Verwalter-Passwort-1", "Anna-Passwort-22"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
try:
    server.einrichten("Testfirma", "PB", PW_PB)
    hba = (server.pg / "pg_hba.conf").read_text(encoding="utf-8")
    assert sd.HBA_ANFANG in hba and "samenet scram-sha-256" in hba and "0.0.0.0/0" not in hba
    conf = (server.pg / "postgresql.conf").read_text(encoding="utf-8")
    assert "logging_collector = on" in conf and "log_filename = 'postgresql-%a.log'" in conf
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
        assert con.execute("SHOW logging_collector").fetchone()[0] == "on"

    def app():
        c = server.verwalter_verbinden(sb.DATENBANK)
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        return c
    meldungen = []
    w = sd.Waechter(server, app, lambda: server.verwalter_verbinden(sb.DATENBANK), "9.9.9", meldungen.append)
    w.runde()
    with app() as c:
        z = sd.zustand(c)
        assert z["dienst"]["version"] == "9.9.9" and z["dienst"]["alter_s"] < 30 and z["datenbank_groesse"] > 0
        assert z["verbindungen"] >= 1 and z["datenbank_laufzeit_s"] >= 0
        text = sd.zustand_text(z)
        assert "Server-Dienst läuft" in text and "Platte frei" in text, text
    ausgabe = []
    assert sb.main(["status", "--ordner", str(server.daten), "--port", str(server.port)],
                   ausgabe=ausgabe.append) in (None, 0)
    assert any("Server-Dienst läuft" in str(x) for x in ausgabe) and any("samenet" in str(x) for x in ausgabe)
    ok("Server: Abschnitt in pg_hba, Protokoll in Tagesdateien, Lebenszeichen mit Systemwerten, status zeigt sie")

    # ---------------------------------------------- Anmeldeschutz aus dem Netz
    ip = eigene_adresse()
    from rohrlaser import zertifikate as _Z
    ca = str(_Z.pfade(server.daten)["ca"])

    def anmelden(pw):
        return psycopg.connect(host=ip, port=server.port, user="rl_ab", password=pw, dbname=sb.DATENBANK,
                               sslmode="verify-ca", sslrootcert=ca, connect_timeout=5)
    netz_ok = False
    if ip:
        try:
            anmelden(PW_AB).close()
            netz_ok = True
        except psycopg.OperationalError as e:
            print(f"Hinweis: Anmeldung über {ip} nicht möglich ({str(e).splitlines()[0]}), Netzteil übersprungen")
    if netz_ok:
        for _ in range(sd.FEHL_GRENZE):
            try:
                anmelden("falsch-falsch-falsch").close()
                raise AssertionError("falsches Passwort angenommen")
            except psycopg.OperationalError:
                pass
        time.sleep(1.5)                     # Protokoll-Sammler schreibt
        ende = time.monotonic() + 10
        while time.monotonic() < ende:
            w.runde()
            with app() as c:
                if any(x[1] == "rl_ab" for x in sd.gesperrt(c)):
                    break
            time.sleep(0.5)
        with app() as c:
            assert [x[:2] for x in sd.gesperrt(c)] == [("kuerzel", "rl_ab")], sd.gesperrt(c)
            art = c.execute("SELECT art, text FROM server_protokoll ORDER BY id DESC LIMIT 1").fetchone()
            assert art[0] == "anmeldeschutz" and "rl_ab" in art[1]
        assert any("rl_ab" in m for m in meldungen)
        try:
            anmelden(PW_AB).close()
            raise AssertionError("gesperrtes Kürzel angemeldet")
        except psycopg.OperationalError as e:
            assert "rejects" in str(e) or "weist" in str(e), e
            assert "password" not in str(e).lower(), "Sperre verrät nichts über das Passwort"
        # über den Arbeitsplatz-Weg: verständliche Meldung
        try:
            sb._probe(dict(host=ip, port=server.port, datenbank=sb.DATENBANK, benutzer="rl_ab", sslmode="verify-ca",
                           sslrootcert=ca), PW_AB)
            raise AssertionError("gesperrt angenommen")
        except sb.AnmeldeFehler as e:
            assert "Fehlversuchen" in str(e)
        aus = []
        sb.main(["schutz", "--ordner", str(server.daten), "--port", str(server.port), "--entsperren", "AB"],
                ausgabe=aus.append)
        assert "1 Sperre(n) aufgehoben." in aus and "Keine Sperren." in aus, aus
        w.runde()
        anmelden(PW_AB).close()
        ok("Anmeldeschutz: 5 Fehlversuche aus dem Netz sperren das Kürzel, auch das richtige Passwort wird ohne "
           "Hinweis abgewiesen, Meldung am Arbeitsplatz, Protokoll, Entsperren per Befehl")
        # Verwalter aus dem Netz: abgewiesen, am Server-Rechner selbst geht es
        try:
            psycopg.connect(host=ip, port=server.port, user=server._verwalter()[0], password=server._verwalter()[1],
                            dbname="postgres", sslmode="require", connect_timeout=5).close()
            raise AssertionError("Verwalter aus dem Netz angemeldet")
        except psycopg.OperationalError:
            pass
        server.verwalter_verbinden().close()
        # Netz umstellen: nur ein fremdes Netz frei -> dieser Platz ist draußen
        sb.main(["netz", "--ordner", str(server.daten), "--port", str(server.port), "--netz", "10.99.0.0/16"],
                ausgabe=aus.append)
        try:
            anmelden(PW_AB).close()
            raise AssertionError("Anmeldung aus nicht freigegebenem Netz")
        except psycopg.OperationalError as e:
            assert "no pg_hba.conf entry" in str(e) or "pg_hba" in str(e)
        sb.main(["netz", "--ordner", str(server.daten), "--port", str(server.port), "--netz", "samenet"],
                ausgabe=aus.append)
        anmelden(PW_AB).close()
        ok("Netz: Verwalter nur am Server-Rechner; nur freigegebene Netze, Umstellen wirkt sofort")

    # ---------------------------------------------- Sitzungen
    def als(kuerzel, pw):
        c = psycopg.connect(host="127.0.0.1", port=server.port, user=sb.login_name(kuerzel), password=pw,
                            dbname=sb.DATENBANK, autocommit=True, application_name="Rohrlaser-Kalkulation (Server)")
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        return c
    ab_con, pb_con = als("AB", PW_AB), als("PB", PW_PB)
    liste = sd.sitzungen(pb_con)
    assert {x["kuerzel"] for x in liste} >= {"AB", "PB"} and all(x["login"].startswith("rl_") for x in liste)
    try:
        sd.sitzungen(ab_con)
        raise AssertionError("Mitarbeiter sieht Sitzungen")
    except psycopg.Error:
        pass
    try:
        sd.abmelden_lassen(ab_con, "PB")
        raise AssertionError("Mitarbeiter meldet Verwalter ab")
    except psycopg.Error:
        pass
    ab_con.close()
    ab_con = als("AB", PW_AB)
    ab_seit = ab_con.execute("SELECT now()::text").fetchone()[0]
    assert sd.abmelden_lassen(pb_con, "AB", "Wartung") >= 1
    time.sleep(0.3)
    try:
        ab_con.execute("SELECT 1")
        raise AssertionError("Verbindung des abgemeldeten Mitarbeiters noch offen")
    except psycopg.OperationalError:
        pass

    class _Db:
        pass
    d = _Db()
    d.server = sb.Sitzung(kuerzel="AB")
    from rohrlaser import db_verbindung
    d.con = db_verbindung.KompatVerbindung(db_verbindung.PostgresVerbindung(dict(
        host="127.0.0.1", port=server.port, datenbank=sb.DATENBANK, benutzer="rl_ab", sslmode="disable",
        rolle=sb.ROLLE_APP), passwort=PW_AB))
    a = sd.abmeldung_pruefen(d, ab_seit)
    assert a and a["von"] == "PB" and a["grund"] == "Wartung", a
    assert sd.abmeldung_pruefen(d, "2999-01-01 00:00:00+00") is None
    d.con.close()
    aus = []
    sb.main(["sitzungen", "--ordner", str(server.daten), "--port", str(server.port)], ausgabe=aus.append)
    assert any("PB" in x for x in aus), aus
    sb.main(["abmelden", "--ordner", str(server.daten), "--port", str(server.port), "--kuerzel", "PB"],
            ausgabe=aus.append)
    assert any("PB abgemeldet" in x for x in aus)
    pb_con.close()
    ok("Sitzungen: Verwalter sieht und meldet ab (Verbindung getrennt, Abmeldung für den Puls lesbar), "
       "Mitarbeiter darf beides nicht; Befehle sitzungen/abmelden")

    # ---------------------------------------------- Einrichten gleichzeitig (CI-Fund 05.12.2026, A-2026-010)
    # Dienst und Verwalter (vor_heben_sichern) richten die Tabellen gleichzeitig ein; ohne Sperre scheiterte das in
    # PostgreSQL mit UniqueViolation (pg_type_typname_nsp_index).
    import threading
    from rohrlaser import server_mehrplatz as _sm
    for runde in range(5):
        with server.verwalter_verbinden(sb.DATENBANK) as c:
            c.execute(f"DROP TABLE IF EXISTS {sd.ZUSTAND}, {sd.SCHUTZ}, {sd.ABMELDEN}, {sd.AUFTRAEGE}, "
                      f"{_sm.PROTOKOLL} CASCADE")
        # Hälfte wie der Dienst (psycopg, con.transaction()), Hälfte wie das Programm beim Update
        # (KompatVerbindung über autocommit, with db.con: …; Codex-Befund: dort galt die Sperre sonst nicht)
        verbindungen = [app() for _ in range(3)] + [db_verbindung.KompatVerbindung(
            db_verbindung.PostgresVerbindung(dict(host="127.0.0.1", port=server.port, datenbank=sb.DATENBANK,
                                                  benutzer=sb.login_name("PB"), sslmode="disable", rolle=sb.ROLLE_APP),
                                             passwort=PW_PB)) for _ in range(3)]
        start = threading.Barrier(len(verbindungen))
        fehler = []

        def los(c):
            try:
                start.wait()
                if isinstance(c, db_verbindung.KompatVerbindung):
                    with c:
                        sd.einrichten(c)
                else:
                    with c.transaction():
                        sd.einrichten(c)
            except Exception as e:  # noqa: BLE001 - jeder Fehler zählt
                fehler.append(repr(e))
        faeden = [threading.Thread(target=los, args=(c,)) for c in verbindungen]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join(60)
        for c in verbindungen:
            c.close()
        assert not fehler, (runde, fehler)
    with app() as c:
        assert c.execute(f"SELECT count(*) FROM {sd.AUFTRAEGE}").fetchone()[0] == 0
    ok("Einrichten gleichzeitig: 6 Verbindungen (Dienst und Programm) × 5 Runden legen die Tabellen ohne UniqueViolation an")
finally:
    server.stoppen("immediate")
