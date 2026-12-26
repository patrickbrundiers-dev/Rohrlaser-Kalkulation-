"""Serverbetrieb robuster, Paket S3 (Patrick 25.12.2026): Puls im Hintergrund und Grenzen je Login.

Prüft mit echtem zentralem Server (PB Verwalter, AB bearbeiten):
- Grenzen: jeder Mitarbeiter-Login hat CONNECTION LIMIT, lock_timeout und statement_timeout; auch Logins, die über
  die Serverfunktion (Benutzerverwaltung im Programm) angelegt werden, und alte Logins nach rollen_einrichten;
  das Programm selbst behält seine 30 s Abfragegrenze (Startoption geht vor), psql & Co. bekommen 60 s;
- Puls im Hintergrund: eigene Verbindung (Anwesenheit, Reservierungen, Stand), Ergebnis in der Oberfläche;
- „Netz halb weg“: hängt der Server (Tabelle gesperrt), kehrt der Puls der Oberfläche sofort zurück, gibt keinen
  zweiten Auftrag ab, und der hängende Puls bricht nach der Sperrgrenze (5 s) ab statt 30 s zu warten; danach läuft
  der nächste Puls mit neuer Verbindung wieder;
- Verbindungen je Platz bleiben unter der Grenze; beim Beenden stoppt der Faden;
- S5: die Server-Ampel kommt mit dem Puls in die Statusleiste (Mitarbeiter-Login darf sie lesen).
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_puls.py
"""
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)      # echter zentraler Server, nicht der Prüfserver
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import datenspeicher, pg_lokal, server_betrieb as sb  # noqa: E402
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


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp())
PW_PB, PW_AB, PW_LL = "Geheim-PB-123", "Geheim-AB-456", "Geheim-LL-789"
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


def verbindungen(hc, login):
    return hc.execute("SELECT count(*) FROM pg_stat_activity WHERE usename = %s", (login,)).fetchone()[0]


def warten(bedingung, s=15.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        r = bedingung()
        if r:
            return r
        time.sleep(0.05)
    return None


try:
    datei = server.einrichten("Testfirma", "PB", PW_PB)
    with server.verwalter_verbinden(sb.DATENBANK) as hc:
        sb.benutzer_anlegen(hc, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
        g = sb.grenzen_lesen(hc, "rl_ab")
        assert g == dict(verbindungen=sb.GRENZE_VERBINDUNGEN, lock_timeout=sb.GRENZE_SPERRE,
                         statement_timeout=sb.GRENZE_ABFRAGE), g
        assert sb.grenzen_lesen(hc, "rl_pb")["lock_timeout"] == sb.GRENZE_SPERRE, "auch der erste Verwalter"
        # alter Login ohne Grenzen (vor 0.9.827): rollen_einrichten (Serverstart) zieht nach
        hc.execute('ALTER ROLE "rl_ab" CONNECTION LIMIT -1')
        hc.execute('ALTER ROLE "rl_ab" RESET ALL')
        assert sb.grenzen_lesen(hc, "rl_ab")["verbindungen"] is None
        sb.rollen_einrichten(hc)
        assert sb.grenzen_lesen(hc, "rl_ab") == g, "nach rollen_einrichten wieder gesetzt"
        from rohrlaser import server_bericht
        v = server_bericht.verbindungen(hc)
        assert {x["login"] for x in v["grenzen"]} >= {"rl_pb", "rl_ab"}, v["grenzen"]
        assert all(x["verbindungen"] == sb.GRENZE_VERBINDUNGEN for x in v["grenzen"]), v["grenzen"]
        t = server_bericht.text(dict(zeit="jetzt", abschnitte=dict(verbindungen=v), fehler={}))
        assert "Grenzen je Login: 2 von 2 gesetzt" in t, t
    ok("Grenzen je Login (Verbindungen, Sperre 5 s, Abfrage 60 s), alte Logins beim Serverstart nachgezogen")

    db1 = platz("PLATZ-PB", "PB", PW_PB)
    from rohrlaser import server_mehrplatz as sm
    assert sm.benutzer_server(db1, "LL", name="Lars Lang", passwort=PW_LL) == ""
    with server.verwalter_verbinden(sb.DATENBANK) as hc:
        g_ll = sb.grenzen_lesen(hc, "rl_ll")
        assert g_ll["verbindungen"] == sb.GRENZE_VERBINDUNGEN and g_ll["lock_timeout"] == sb.GRENZE_SPERRE, g_ll
    ok("Login aus der Benutzerverwaltung im Programm (Serverfunktion) bekommt dieselben Grenzen")

    db2 = platz("PLATZ-AB", "AB", PW_AB)
    st = db2.con.execute("SHOW statement_timeout").fetchone()[0]
    lt = db2.con.execute("SHOW lock_timeout").fetchone()[0]
    assert st == "30s" and lt == "5s", (st, lt)
    ok(f"Programmverbindung: statement_timeout {st} (Startoption geht vor), lock_timeout {lt} (vom Login)")

    from PySide6.QtWidgets import QApplication
    from rohrlaser import server_dialog
    from rohrlaser.fenster import Hauptfenster
    _app = QApplication.instance() or QApplication([])
    f2 = Hauptfenster(db2, stumm=True)
    a1 = db2.angebot_neu(dict(kunde="Kunde Puls"))
    meldungen = []
    f2.meldung = lambda text, fehler=False, **k: meldungen.append((text, fehler))

    # ------------------------------------------------------------------ Puls im Hintergrund
    f2.stumm = False                     # wie im echten Programm: Puls im Faden
    t0 = time.monotonic()
    assert server_dialog.puls(f2) is None, "erster Aufruf gibt nur den Auftrag ab"
    assert time.monotonic() - t0 < 0.5
    faden = f2._server_puls_faden
    assert faden.is_alive() and faden.name == "Server-Puls"
    assert warten(lambda: faden.laeuft_seit is None), "Puls fertig"
    halte = server_dialog.puls(f2)       # holt das Ergebnis ab und wendet es an
    assert halte is not None, f2._server_puls_merk.get("letzter_puls")
    assert f2._server_puls_merk["letzter_puls"]["ok"] and faden.verbindungen == 1
    amp = f2.__dict__.get("_ampel")          # S5: Ampel kommt mit dem Puls (Mitarbeiter darf sie lesen)
    assert amp is not None and amp["farbe"] in ("gruen", "gelb", "rot") and f2.ampel_knopf.text() == "● Server", amp
    assert amp["farbe"] != "gruen" and any(p["art"] == "sicherung" for p in amp["punkte"]), amp  # noch keine Sicherung
    with server.verwalter_verbinden(sb.DATENBANK) as hc:
        r = hc.execute(f"SELECT platz FROM {sm.ANWESEND} WHERE kuerzel = 'AB'").fetchall()
        assert [x[0] for x in r] == ["PLATZ-AB"], r
        n_ab = verbindungen(hc, "rl_ab")
        apps = sorted(x[0] for x in hc.execute("SELECT application_name FROM pg_stat_activity WHERE usename='rl_ab'"))
    assert n_ab <= sb.GRENZE_VERBINDUNGEN // 2, (n_ab, apps)
    ok(f"Puls im Hintergrund mit eigener Verbindung; Anwesenheit am Server; {n_ab} Verbindungen je Platz {apps}")

    # ------------------------------------------------------------------ „Netz halb weg“: Server hängt
    with server.verwalter_verbinden(sb.DATENBANK) as hc:
        hc.execute("BEGIN")
        hc.execute(f"LOCK TABLE {sm.ANWESEND} IN ACCESS EXCLUSIVE MODE")
        f2._server_puls_merk["zeit"] = -1e9
        assert server_dialog.puls(f2) is None
        assert faden.laeuft_seit is not None, "Puls läuft und hängt an der Sperre"
        langsamst = 0.0
        for _ in range(20):          # Oberfläche ruft weiter (Takt), wartet aber nie
            f2._server_puls_merk["zeit"] = -1e9
            t0 = time.monotonic()
            server_dialog.puls(f2)
            langsamst = max(langsamst, time.monotonic() - t0)
            time.sleep(0.1)
        assert langsamst < 0.2, f"Oberfläche wartete {langsamst:.2f} s"
        assert not faden.auftrag({}), "kein zweiter Auftrag, solange einer hängt"
        erg = warten(lambda: faden._ergebnisse.qsize() and faden.ergebnis(), s=20)
        hc.execute("ROLLBACK")
    assert erg and not erg["ok"], erg
    assert 4.0 <= erg["dauer_s"] <= 12.0, f"Sperrgrenze greift nach {erg['dauer_s']} s"
    assert "lock" in str(erg["fehler"]).lower() or "sperr" in str(erg["fehler"]).lower(), erg["fehler"]
    server_dialog._puls_anwenden(f2, f2._server_puls_merk, erg)
    assert not f2._server_puls_merk["letzter_puls"]["ok"]
    ok(f"Server hängt: Oberfläche höchstens {langsamst * 1000:.0f} ms je Takt, Puls bricht nach {erg['dauer_s']} s ab")

    f2._server_puls_merk["zeit"] = -1e9
    server_dialog.puls(f2)
    assert warten(lambda: faden.laeuft_seit is None)
    assert server_dialog.puls(f2) is not None and faden.verbindungen == 2, "neu verbunden, Puls wieder da"
    ok("nach dem Hänger: nächster Puls verbindet neu und kommt an")

    # ------------------------------------------------------------------ Beenden
    server_dialog.mehrplatz_beenden(f2)
    faden.join(5)
    assert not faden.is_alive(), "Faden beendet"
    with server.verwalter_verbinden(sb.DATENBANK) as hc:
        apps = [x[0] for x in hc.execute("SELECT application_name FROM pg_stat_activity WHERE usename='rl_ab'")]
    ok(f"beim Beenden stoppt der Faden und schließt seine Verbindung (übrig: {apps})")
    f2.stumm = True
    f2.close()
finally:
    for db in offen:
        try:
            db.schliessen()
        except Exception:       # noqa: BLE001
            pass
    datenspeicher.alle_stoppen()
    server.stoppen()
print("alle Prüfungen bestanden")
sys.path.insert(0, str(HIER))
from qt_beenden import beenden  # noqa: E402

beenden()           # ohne Qt-Abbau am Prozessende (PySide6 stürzt dort gelegentlich ab, Rückgabe -11)
