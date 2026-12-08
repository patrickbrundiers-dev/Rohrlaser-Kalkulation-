"""Audit-Probe A-2026-008 (03.12.2026): Was darf ein Mitarbeiter mit Recht „Bearbeiten“ (ohne Einzelrechte) am
zentralen Server mit eigener Verbindung am Programm vorbei (wie mit psql)? Eigener Wegwerf-Server in einem Zeitordner
(Aufbau wie tests/test_server_audit_2911.py), keine Produktivdaten, keine Produktänderung. Jede Änderung läuft in
einer Transaktion, die zurückgerollt wird.

Aufruf (nicht als root): python docs/system-audit/proben_2026-12-03/probe_serverrechte.py
"""
import os
import socket
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
sys.path.insert(0, str(Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[4]) / "programm"))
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
    # C-2026-008: Tabellen vorher füllen, sonst laufen Zeilen-Trigger bei DELETE nie (leere Tabelle = Scheinbefund)
    with roh("AB") as c:
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        for sql_ in ("INSERT INTO server_protokoll (kuerzel, platz, art, objekt, text) VALUES ('AB', 'x', 'probe', '', 'probe')",
                     "INSERT INTO positionen (angebot_id) SELECT id FROM angebote LIMIT 1",
                     f"INSERT INTO {sb.NUMMERN} (bereich, zaehler, nummer, wer, platz, zeit) VALUES ('Nummern', 1, '2026-00001', 'PB', 'x', 'jetzt')"):
            try:
                c.execute(sql_)
            except psycopg.Error as e:
                print("Füllen:", type(e).__name__, str(e)[:150]); c.rollback()
        c.commit()

    proben = [
        ("Versionssperre: server_info.programm ändern", f"UPDATE {sb.INFO} SET wert = '9.9.9' WHERE schluessel = 'programm'"),
        ("Server-Protokoll löschen", "DELETE FROM server_protokoll"),
        ("Alle Positionen löschen (DELETE)", "DELETE FROM positionen"),
        ("Alle Positionen leeren (TRUNCATE)", "TRUNCATE positionen"),
        ("Vergebene Nummern löschen", f"DELETE FROM {sb.NUMMERN}"),
        ("Angebote ändern (Preise/Status)", "UPDATE angebote SET bearbeiter = 'XX'"),
        ("Zugangsprotokoll löschen", "DELETE FROM zg_protokoll"),
        ("Stammdaten (geschützt) löschen", f'DELETE FROM "{sorted(SR.tabellen_rechte())[0]}"'),
    ]
    for kuerzel in ("AB", "WL"):
        for titel, befehl in proben:
            with roh(kuerzel) as c:
                try:
                    c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
                    cur = c.execute(befehl)
                    ergebnis = f"AUSGEFÜHRT ({cur.rowcount} Zeilen)"
                except psycopg.errors.UndefinedTable:
                    ergebnis = "Tabelle fehlt"
                except psycopg.Error as e:
                    ergebnis = "abgelehnt (" + type(e).__name__ + ")"
                c.rollback()
            befund = ergebnis.startswith("AUSGEFÜHRT") and not ergebnis.endswith("(0 Zeilen)") and ("Stammdaten" not in titel or kuerzel == "WL")
            befunde += befund
            print(f"{'BEFUND' if befund else 'OK    '} {kuerzel}: {titel}: {ergebnis}")
finally:
    try:
        server.stoppen()
    except Exception as e:      # noqa: BLE001
        print("Server stoppen:", e)
print(f"\n{befunde} Befund(e)")
