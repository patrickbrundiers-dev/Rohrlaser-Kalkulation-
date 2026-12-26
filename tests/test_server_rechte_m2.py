"""Rechte an Angeboten und Positionen am Server, Protokoll ohne Programm (Desktop Next Generation M2.1/M2.4).

Mit echtem zentralem Server und eigenen Verbindungen am Programm vorbei (wie psql oder Excel):
- Ein Login ohne „Angebote bearbeiten“ ändert keine Angebotsfelder und keine Positionen, ohne „Angebote erstellen“
  legt er keine Angebote an. Systemspalten (Rechenergebnis, Kennzahlen …) schreibt er weiter, wie das Programm
  beim Ansehen eines Angebots.
- Mit „Angebote erstellen“ legt er Angebote und deren Positionen an (Kopie/Fassung), ändern bleibt verboten.
- session_replication_role = replica schaltet die Prüfung nicht ab (ALWAYS).
- Das Programm mit demselben Login öffnet Angebote und merkt Kennzahlen ohne Fehler; ein Bearbeiter arbeitet normal.
- Ändert ein Login Angebote oder Positionen ohne das Programm, steht das einmal je Transaktion im Serverprotokoll
  (Art ohne_programm, mit Kürzel und Angebotsnummer); Änderungen aus dem Programm hinterlassen keinen Eintrag.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_rechte_m2.py
"""
import os
import socket
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)      # echter zentraler Server, nicht der Prüfserver
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import datenspeicher, pg_lokal, server_betrieb as sb, server_rechte as SR  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

if hasattr(os, "getuid") and os.getuid() == 0:
    print("übersprungen: initdb läuft nicht als root")
    sys.exit(0)
try:
    pg_lokal.programme()
except pg_lokal.PgFehlt:
    print("übersprungen: keine PostgreSQL-Programme")
    sys.exit(0)

import psycopg  # noqa: E402

fehler = []


def fall(name, f):
    try:
        f()
        print("ok", name)
    except Exception as e:          # noqa: BLE001
        import traceback
        traceback.print_exc()
        fehler.append(f"{name}: {e!r}")


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


tmp = Path(tempfile.mkdtemp(prefix="server_rechte_m2_"))
PW = {"PB": "Geheim-PB-123", "AB": "Geheim-AB-456", "CD": "Geheim-CD-789"}
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
merk = tmp / "PC" / "Daten" / "rohrlaser.db"
G_B, G_E = SR.gruppe(SR.ANGEBOT_BEARBEITEN), SR.gruppe(SR.ANGEBOT_ERSTELLEN)


def roh(kuerzel, anwendung=""):
    """Eigene Verbindung mit dem Login des Mitarbeiters, am Programm vorbei."""
    z = sb.zugang(merk, datenspeicher.merkdatei_lesen(merk), kuerzel)
    c = psycopg.connect(host=z["host"], port=z["port"], dbname=z["datenbank"], user=z["benutzer"],
                        password=PW[kuerzel], sslmode=z["sslmode"], sslrootcert=z["sslrootcert"], autocommit=True,
                        application_name=anwendung)
    c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
    return c


def abgelehnt(c, befehl, *werte):
    try:
        c.execute(befehl, werte or None)
    except psycopg.errors.InsufficientPrivilege as e:
        return str(e).splitlines()[0]
    raise AssertionError(f"nicht abgelehnt: {befehl}")


def programm(kuerzel):
    sb.anmelden(kuerzel, PW[kuerzel])
    return Datenbank(merk)


def schliessen(db):
    db.schliessen()
    sb.abmelden()


def protokoll(c):
    return c.execute("SELECT kuerzel, objekt, text FROM server_protokoll WHERE art = %s ORDER BY id",
                     (SR.P_OHNE_PROGRAMM,)).fetchall()


try:
    datei = server.einrichten("Testfirma", "PB", PW["PB"])
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "AB", PW["AB"], sb.RECHT_BEARBEITEN, name="Anna Becker")
        sb.benutzer_anlegen(con, "CD", PW["CD"], sb.RECHT_BEARBEITEN, name="Carl Dorn")
    merk.parent.mkdir(parents=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    db = programm("PB")                 # erster Start des Verwalters legt Programmdaten und Trigger an
    try:
        A = db.angebot_neu(dict(kunde="M2 Probe"))
        for pos in (10, 20):
            db.position_neu(A, dict(pos=pos, artikel=f"P{pos}", stueck=1))
        NR = db.angebot(A)["nummer"]
        P10 = next(p["id"] for p in db.positionen(A) if p["pos"] == 10)
        ST = db.staffel_neu(A, dict(menge=10))
        STUFE = db.staffeln(A)[0]["stufe_id"]
    finally:
        schliessen(db)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        assert con.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (G_E,)).fetchone(), "Gruppe erstellen fehlt"
        for g in (G_B, G_E):            # AB: Bearbeiter-Login, aber ohne Angebote erstellen/bearbeiten
            con.execute(f'REVOKE "{g}" FROM rl_ab')

    def ohne_bearbeiten():
        with roh("AB") as c:
            t = abgelehnt(c, "UPDATE angebote SET kunde = 'fremd' WHERE id = %s", A)
            assert "Angebote bearbeiten" in t, t
            abgelehnt(c, "UPDATE positionen SET stueck = 99 WHERE id = %s", P10)
            abgelehnt(c, "DELETE FROM positionen WHERE id = %s", P10)
            abgelehnt(c, "INSERT INTO positionen (angebot_id, pos, artikel) VALUES (%s, 30, 'x')", A)
            abgelehnt(c, "UPDATE staffeln SET menge = 99 WHERE id = %s", ST)            # Staffeln und Stufen ebenso
            abgelehnt(c, "DELETE FROM staffeln WHERE id = %s", ST)
            abgelehnt(c, "UPDATE staffel_stufen SET nr = 7 WHERE id = %s", STUFE)
            abgelehnt(c, "UPDATE staffel_stufen SET status = 'x' WHERE id = %s", STUFE)   # nur mit „erstellen“
            t = abgelehnt(c, "INSERT INTO angebote (kunde) VALUES ('neu')")
            assert "Angebote erstellen" in t, t
            c.execute("SET session_replication_role = replica")
            abgelehnt(c, "UPDATE angebote SET kunde = 'fremd' WHERE id = %s", A)
            c.execute("SET session_replication_role = origin")
            # Systemspalten wie beim Ansehen im Programm: geht
            c.execute("UPDATE angebote SET vk_netto = 123.0, stand = 'x' WHERE id = %s", (A,))
            assert c.execute("SELECT kunde FROM angebote WHERE id = %s", (A,)).fetchone()[0] == "M2 Probe"
            # Maschine umbenennen (Recht Maschinen) zieht die Maschinen-ID mit, mehr nicht
            alt = c.execute("SELECT maschine FROM angebote WHERE id = %s", (A,)).fetchone()[0]
            c.execute("UPDATE angebote SET maschine = 'M2X' WHERE id = %s", (A,))
            abgelehnt(c, "UPDATE angebote SET maschine = 'M2Y', kunde = 'fremd' WHERE id = %s", A)
            c.execute("UPDATE angebote SET maschine = %s WHERE id = %s", (alt, A))
            with server.verwalter_verbinden(sb.DATENBANK) as con:
                con.execute(f'REVOKE "{SR.gruppe(SR.ANGEBOT_MASCHINE_RECHT)}" FROM rl_ab')
            try:
                abgelehnt(c, "UPDATE angebote SET maschine = 'M2X' WHERE id = %s", A)
            finally:
                with server.verwalter_verbinden(sb.DATENBANK) as con:
                    con.execute(f'GRANT "{SR.gruppe(SR.ANGEBOT_MASCHINE_RECHT)}" TO rl_ab')
    fall("ohne „Angebote bearbeiten/erstellen“: keine Änderung am Programm vorbei, Systemspalten gehen", ohne_bearbeiten)

    def nur_erstellen():
        with server.verwalter_verbinden(sb.DATENBANK) as con:
            con.execute(f'GRANT "{G_E}" TO rl_ab')
        try:
            with roh("AB") as c:
                # wie Kopie/Fassung im Programm: anlegen und mit derselben Verbindung füllen
                neu = c.execute("INSERT INTO angebote (kunde) VALUES ('Kopie') RETURNING id").fetchone()[0]
                c.execute("UPDATE angebote SET kunde = 'Kopie 2' WHERE id = %s", (neu,))
                c.execute("INSERT INTO positionen (angebot_id, pos, artikel) VALUES (%s, 10, 'x')", (neu,))
                c.execute("UPDATE positionen SET stueck = 2 WHERE angebot_id = %s", (neu,))
                c.execute("UPDATE angebote SET ersetzt_durch = 'neu' WHERE id = %s", (A,))   # Verweis Fassung
                c.execute("INSERT INTO staffeln (angebot_id, nr, menge) VALUES (%s, 1, 5)", (neu,))
                alt = c.execute("SELECT status FROM staffel_stufen WHERE id = %s", (STUFE,)).fetchone()[0]
                c.execute("UPDATE staffel_stufen SET status = 'x' WHERE id = %s", (STUFE,))   # Einzelangebot
                c.execute("UPDATE staffel_stufen SET status = %s WHERE id = %s", (alt, STUFE))
                abgelehnt(c, "UPDATE staffel_stufen SET nr = 7 WHERE id = %s", STUFE)
                abgelehnt(c, "UPDATE angebote SET kunde = 'fremd' WHERE id = %s", A)
                abgelehnt(c, "INSERT INTO positionen (angebot_id, pos, artikel) VALUES (%s, 30, 'x')", A)
            with roh("AB") as c:            # andere Verbindung: das neue Angebot ist ein bestehendes
                abgelehnt(c, "UPDATE angebote SET kunde = 'später' WHERE id = %s", neu)
                abgelehnt(c, "UPDATE positionen SET stueck = 3 WHERE angebot_id = %s", neu)
                with c.transaction():       # Position aus dem neuen in ein bestehendes Angebot schieben: nein
                    neu2 = c.execute("INSERT INTO angebote (kunde) VALUES ('Kopie 3') RETURNING id").fetchone()[0]
                    c.execute("INSERT INTO positionen (angebot_id, pos, artikel) VALUES (%s, 10, 'x')", (neu2,))
                    abgelehnt(c, "UPDATE positionen SET angebot_id = %s WHERE angebot_id = %s", A, neu2)
                    raise psycopg.Rollback()
                c.execute("UPDATE angebote SET ersetzt_durch = NULL WHERE id = %s", (A,))
            db = programm("AB")             # Programm: neue Fassung und Kopie mit nur „Angebote erstellen“
            try:
                f = db.angebot_fassung(A)
                assert len(db.positionen(f)) == 2, db.positionen(f)
                k = db.angebot_kopieren(A)
                assert len(db.positionen(k)) == 2 and len(db.staffeln(k)) == 1, db.staffeln(k)
            finally:
                schliessen(db)
        finally:
            with server.verwalter_verbinden(sb.DATENBANK) as con:
                con.execute(f'REVOKE "{G_E}" FROM rl_ab')
    fall("mit „Angebote erstellen“: anlegen samt Positionen, ändern nicht", nur_erstellen)

    def loeschen_ohne_bearbeiten():
        db = programm("PB")
        try:
            weg = db.angebot_neu(dict(kunde="M2 weg"))
            db.position_neu(weg, dict(pos=10, artikel="x", stueck=1))
            db.staffel_stufe_neu(weg)
        finally:
            schliessen(db)
        with roh("AB") as c:            # „Angebote löschen“ ohne „bearbeiten“: Positionen/Stufen gehen mit (Kaskade)
            c.execute("SELECT set_config(%s, 'Test M2', false)", (SR.LOESCHGRUND,))
            assert c.execute("DELETE FROM angebote WHERE id = %s", (weg,)).rowcount == 1
            assert c.execute("SELECT count(*) FROM positionen WHERE angebot_id = %s", (weg,)).fetchone()[0] == 0
    fall("„Angebote löschen“ ohne „bearbeiten“: Angebot samt Positionen und Stufen löschen geht", loeschen_ohne_bearbeiten)

    def programm_ohne_recht():
        db = programm("AB")
        try:
            kopf = db.angebot(A)
            db.kennzahlen_merken(A, 456.0, "geprüft", 12.5)       # wie beim Anzeigen eines Angebots
            assert db.angebot(A)["vk_netto"] == 456.0
            assert kopf["kunde"] == "M2 Probe"
        finally:
            schliessen(db)
    fall("Programm ohne Bearbeiten-Recht: Angebot ansehen und Kennzahlen merken gehen", programm_ohne_recht)

    def protokoll_ohne_programm():
        with roh("PB", "Rohrlaser-Kalkulation (Server)") as v:
            vorher = len(protokoll(v))
        db = programm("CD")             # aus dem Programm: kein Eintrag
        try:
            db.angebot_aendern(A, "kunde", "M2 Probe GmbH")
            db.position_aendern(P10, "stueck", 3)
        finally:
            schliessen(db)
        with roh("PB", "Rohrlaser-Kalkulation (Server)") as v:
            assert len(protokoll(v)) == vorher, protokoll(v)[vorher:]
        with roh("CD", "psql") as c:    # am Programm vorbei: je Transaktion und Tabelle ein Eintrag
            with c.transaction():
                c.execute("UPDATE angebote SET kunde = 'per psql' WHERE id = %s", (A,))
                c.execute("UPDATE angebote SET kunde = 'per psql 2' WHERE id = %s", (A,))
            c.execute("UPDATE positionen SET stueck = 4 WHERE id = %s", (P10,))
        with roh("CD", "Rohrlaser-Kalkulation") as c:      # gibt sich als Programm aus: kein Eintrag (Grenze)
            c.execute("UPDATE angebote SET kunde = 'getarnt' WHERE id = %s", (A,))
        with roh("PB", "Rohrlaser-Kalkulation (Server)") as v:
            neu = protokoll(v)[vorher:]
        assert len(neu) == 2, neu
        assert all(k == "CD" and o == NR for k, o, _ in neu), neu
        assert "UPDATE in angebote ohne Programm" in neu[0][2] and "psql" in neu[0][2], neu[0]
        assert "positionen" in neu[1][2], neu[1]
    fall("Änderung ohne Programm steht einmal je Transaktion im Serverprotokoll, aus dem Programm nicht",
         protokoll_ohne_programm)

    def bearbeiter_normal():
        db = programm("CD")
        try:
            neu = db.angebot_neu(dict(kunde="normal"))
            db.position_neu(neu, dict(pos=10, artikel="x", stueck=1))
            db.positionen_loeschen([p["id"] for p in db.positionen(neu)])
            db.angebot_aendern(neu, "kunde", "normal 2")
            assert db.angebot(neu)["kunde"] == "normal 2"
        finally:
            schliessen(db)
    fall("Bearbeiter mit allen Rechten arbeitet im Programm normal", bearbeiter_normal)
finally:
    server.stoppen()

if fehler:
    print("FEHLER:\n  " + "\n  ".join(fehler))
    sys.exit(1)
print("Rechte M2.1/M2.4 am Server in Ordnung.")
