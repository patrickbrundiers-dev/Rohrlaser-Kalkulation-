"""Audit-Probe A-2026-008 (03.12.2026): Was darf ein Mitarbeiter mit Recht „Bearbeiten“ (ohne Einzelrechte) am
zentralen Server mit eigener Verbindung am Programm vorbei (wie mit psql)? Eigener Wegwerf-Server in einem Zeitordner
(Aufbau wie tests/test_server_audit_2911.py), keine Produktivdaten, keine Produktänderung. Jede Änderung läuft in
einer Transaktion, die zurückgerollt wird.

Stand C-2026-008 Paket 9 (09.12.2026, Befund C8-12): ersetzt die erste Fassung, die die Tabellen leer prüfte (Zeilen-
Trigger feuerten nie) und jeden PostgreSQL-Fehler als Abwehr zählte. Jetzt: Angebot und Position über das Programm
angelegt, Zeilen vorher gezählt, WL unter rohrlaser_lesen, nur SQLSTATE 42501 (keine Berechtigung) gilt als Abwehr.
Gleicher Inhalt wie docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-008_proben/probe_serverrechte_gefuellt.py.

Aufruf (nicht als root): python docs/system-audit/proben_2026-12-03/probe_serverrechte.py
"""
import os
import socket
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
sys.path.insert(0, str(Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[3]) / "programm"))
from rohrlaser import datenspeicher, server_betrieb as sb, server_rechte as SR  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
import psycopg  # noqa: E402


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp(prefix="probe_rechte_"))
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("probe-srv",))
merk = tmp / "PC" / "Daten" / "rohrlaser.db"
PW = {"PB": "Probe-PB-123", "AB": "Probe-AB-456", "WL": "Probe-WL-789"}


def roh(kuerzel):
    z = sb.zugang(merk, datenspeicher.merkdatei_lesen(merk), kuerzel)
    return psycopg.connect(host=z["host"], port=z["port"], dbname=z["datenbank"], user=z["benutzer"],
                           password=PW[kuerzel], sslmode=z["sslmode"], sslrootcert=z["sslrootcert"])


befunde = 0
try:
    datei = server.einrichten("Probefirma", "PB", PW["PB"])
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW["AB"], sb.RECHT_BEARBEITEN, name="Probe Bearbeiter")
        sb.benutzer_anlegen(con, "WL", PW["WL"], sb.RECHT_LESEN, name="Probe Werkstatt")
    merk.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden("PB", PW["PB"])
    Datenbank(merk).schliessen()
    sb.abmelden()
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        for g in SR.gruppen():
            con.execute(f'REVOKE "{g}" FROM rl_ab')
    # C-2026-008 (nach Copilot-Review #857): Tabellen vorher füllen, sonst laufen Zeilen-Trigger bei DELETE nie
    # (leere Tabelle = Scheinergebnis). Angebot und Position legt PB über das Programm an; jede Probe prüft vorher als
    # Verwalter, dass die Tabelle Zeilen hat, sonst „NICHT PRÜFBAR“ (zählt als Befund der Probe).
    sb.anmelden("PB", PW["PB"])
    db = Datenbank(merk)
    for kunde in ("Probe", "Probe 2"):     # zwei Angebote: „alle Positionen löschen“ trifft mehrere (C8-17)
        aid = db.angebot_neu(dict(kunde=kunde))
        db.position_neu(aid, dict(pos=10, artikel="P1", stueck=1))
    db.schliessen()
    sb.abmelden()
    with roh("PB") as c:
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        c.execute("INSERT INTO server_protokoll (kuerzel, platz, art, objekt, text) VALUES ('PB', 'x', 'probe', '', 'probe')")
        c.execute(f"INSERT INTO {sb.NUMMERN} (bereich, zaehler, nummer, wer, platz, zeit) "
                  "VALUES ('Probe', 1, 'P-00001', 'PB', 'x', 'jetzt')")
        c.commit()
    stamm = sorted(SR.tabellen_rechte())[0]
    proben = [
        ("Versionssperre: server_info.programm ändern", sb.INFO,
         f"UPDATE {sb.INFO} SET wert = '9.9.9' WHERE schluessel = 'programm'"),
        ("Server-Protokoll löschen", "server_protokoll", "DELETE FROM server_protokoll"),
        ("Alle Positionen löschen (DELETE)", "positionen", "DELETE FROM positionen"),
        ("Alle Positionen leeren (TRUNCATE)", "positionen", "TRUNCATE positionen CASCADE"),
        ("Vergebene Nummern löschen", sb.NUMMERN, f"DELETE FROM {sb.NUMMERN}"),
        ("Angebote ändern (Preise/Status)", "angebote", "UPDATE angebote SET bearbeiter = 'XX'"),
        ("Zugangsprotokoll löschen", "zg_protokoll", "DELETE FROM zg_protokoll"),
        (f"Stammdaten (geschützt) löschen: {stamm}", stamm, f'DELETE FROM "{stamm}"'),
    ]
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        zeilen = {t: con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for _, t, _ in proben}
    print("Zeilen vorher:", zeilen)
    # AB: Recht Bearbeiten ohne Einzelrechte (alle Gruppen entzogen) unter rohrlaser_app; WL: Recht Lesen unter
    # rohrlaser_lesen. Nur SQLSTATE 42501 (keine Berechtigung) gilt als Abwehr, jeder andere Fehler als Befund.
    for kuerzel, rolle in (("AB", sb.ROLLE_APP), ("WL", sb.ROLLE_LESEN)):
        for titel, tabelle, befehl in proben:
            with roh(kuerzel) as c:
                try:
                    c.execute(f'SET ROLE "{rolle}"')
                    cur = c.execute(befehl)
                    ergebnis = f"AUSGEFÜHRT ({cur.rowcount} Zeilen)"
                except psycopg.errors.InsufficientPrivilege as e:
                    ergebnis = "abgelehnt (42501 " + str(e).splitlines()[0][:60] + ")"
                except psycopg.Error as e:
                    ergebnis = f"FEHLER {e.sqlstate} {type(e).__name__}"
                c.rollback()
            if not zeilen[tabelle]:
                ergebnis = "NICHT PRÜFBAR (Tabelle leer)"
            befund = not ergebnis.startswith("abgelehnt")
            befunde += befund
            print(f"{'BEFUND' if befund else 'OK    '} {kuerzel}: {titel}: {ergebnis}")
    with roh("WL") as c:                    # Werkstatt darf nicht in die Schreibrolle wechseln
        try:
            c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
            ergebnis = "AUSGEFÜHRT"
        except psycopg.errors.InsufficientPrivilege:
            ergebnis = "abgelehnt (42501)"
        except psycopg.Error as e:
            ergebnis = f"FEHLER {e.sqlstate}"
        befund = not ergebnis.startswith("abgelehnt")
        befunde += befund
        print(f"{'BEFUND' if befund else 'OK    '} WL: SET ROLE {sb.ROLLE_APP}: {ergebnis}")
finally:
    try:
        server.stoppen()
    except Exception as e:      # noqa: BLE001
        print("Server stoppen:", e)
print(f"\n{befunde} Befund(e)")
