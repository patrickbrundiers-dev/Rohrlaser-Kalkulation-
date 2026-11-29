"""Lokale Daten per Knopfdruck auf den Server übertragen (Patrick 29.11.2026: über 200 Angebote am Arbeits-PC).

Prüft mit echtem zentralem Server, lokalem PostgreSQL je PC und laufendem Rechner-Dienst:
- PC-EINS (Verwalter PB) mit 205 Angeboten und Einstellungen je Arbeitsplatz/Benutzer (Thema, Ordner) arbeitet
  lokal, wird mit dem (leeren) Server verbunden und überträgt: alles kommt an, Tabelle für Tabelle gleich, Fortschritt
  läuft, Einstellungen je Platz/Benutzer stehen unter ihrem Namen im Serverbetrieb (kein Firmenwert, Fund 9 Echttest
  29.11.), Sicherung vorher, Übertragungsdatei danach weg, lokale Daten unverändert;
- PC-ZWEI (Verwalter CD) überträgt danach: nur eigene Angebote kommen dazu, eine am Server schon vergebene Nummer
  wird nicht überschrieben (Konflikt gemeldet), Firmenwerte und Thema von PC-EINS am Server bleiben;
- Schutz: Mitarbeiter ohne Verwalterrecht, PC ohne lokale Daten, ohne Rechner-Dienst, Prüfsumme falsch, Abbruch.
Als root (initdb verweigert root) oder ohne PostgreSQL-Programme übersprungen.

Aufruf: python tests/test_server_uebertragen.py
"""
import contextlib
import json
import os
import socket
import sys
import tempfile
import threading
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)      # echter zentraler Server, nicht der Prüfserver
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import VERSION, datenspeicher, pg_lokal, server_betrieb as sb  # noqa: E402
from rohrlaser import server_rechnen as sr  # noqa: E402
from rohrlaser import server_uebernahme as sue  # noqa: E402
from rohrlaser import server_uebertragen as su  # noqa: E402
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


def J(w):
    return json.dumps(w, ensure_ascii=False)


def fehler(f, *args, **kw):
    try:
        f(*args, **kw)
    except sb.ServerFehler as e:
        return str(e)
    raise AssertionError(f"kein Fehler: {f.__name__}")


tmp = Path(tempfile.mkdtemp())
PW_PB, PW_CD, PW_AB = "Geheim-PB-123", "Geheim-CD-789", "Geheim-AB-456"
server = sb.ZentralerServer(tmp / "Server", port=freier_port(), namen=("rohrlaser-srv",))
offen = []
stop = threading.Event()


def lokal(name, angebote, kunde, vorsatz=""):
    """PC, der bisher lokal (PostgreSQL in Daten/pg) gearbeitet hat. Ergebnis: (merk, nummern)."""
    os.environ["ROHRLASER_ARBEITSPLATZ"] = name
    merk = tmp / name / "Daten" / "rohrlaser.db"
    merk.parent.mkdir(parents=True, exist_ok=True)
    db = Datenbank(merk)
    nummern = []
    for i in range(angebote):
        a = db.angebot_neu(dict(kunde=f"{kunde} {i}", projekt=f"Projekt Ø {i}"))
        if i % 20 == 0:
            db.position_neu(a, dict(bezeichnung=f"Rohr 40x40x2 Nr. {i}", menge=i + 1, laenge=1000 + i))
        if vorsatz:
            with db.con:
                db.con.execute("UPDATE angebote SET nummer = ? || nummer WHERE id = ?", (vorsatz, a))
        nummern.append(db.angebot(a)["nummer"])
    db.einstellung_setzen("ansicht_thema", f"Thema {name}")          # je Benutzer
    db.einstellung_setzen("angebots_ordner", f"C:/Angebote/{name}")  # je Arbeitsplatz
    db.schliessen()
    datenspeicher.alle_stoppen()
    return merk, nummern


def verbinden(name, merk, kuerzel, pw):
    os.environ["ROHRLASER_ARBEITSPLATZ"] = name
    merk.parent.mkdir(parents=True, exist_ok=True)
    sb.verbinden_einrichten(merk, sb.zugangsdatei_lesen(datei), adresse="127.0.0.1")
    sb.anmelden(kuerzel, pw)
    db = Datenbank(merk)
    offen.append(db)
    return db


try:
    assert sb.bereich("ansicht_thema") == "benutzer" and sb.bereich("angebots_ordner") == "platz"
    merk1, nummern1 = lokal("PC-EINS", 205, "Kunde")
    merk2, nummern2 = lokal("PC-ZWEI", 3, "Zweiter", vorsatz="Z-")
    datei = server.einrichten("Testfirma", "PB", PW_PB, str(tmp / "Server" / sb.ABLAGE_ORDNER))
    ablage = server.ablage_ordner()
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.benutzer_anlegen(con, "CD", PW_CD, sb.RECHT_VERWALTER, name="Chris Dorn")
        sb.benutzer_anlegen(con, "AB", PW_AB, sb.RECHT_BEARBEITEN, name="Anna Becker")
    db1 = verbinden("PC-EINS", merk1, "PB", PW_PB)
    assert db1.server is not None and db1.server.verwalter
    assert su.lokal_vorhanden(db1.pfad) is not None
    assert db1.con.execute("SELECT count(*) FROM angebote").fetchone()[0] == 0
    assert "Server-Dienst" in fehler(su.vorbereiten, db1)
    ok("Voraussetzungen: Verwalter, lokale Daten vorhanden, ohne laufenden Rechner-Dienst abgelehnt")

    # ------------------------------------------------------------------ Rechner-Dienst wie am Server
    def rechner_verbinden():
        c = server.verwalter_verbinden(sb.DATENBANK)
        c.execute(f'SET ROLE "{sb.ROLLE_APP}"')
        return c
    r = sr.Rechner(rechner_verbinden, ablage, [sys.executable, "-c", "pass"], VERSION, name="SERVER-TEST",
                   ausgabe=lambda _t: None)
    r.server = server
    t = threading.Thread(target=r.laufen, args=(stop,), daemon=True)
    t.start()
    for _ in range(100):
        if sr.rechner_da(db1.con.v.con, VERSION):
            break
        stop.wait(0.1)

    # ------------------------------------------------------------------ PC-EINS: Server leer -> alles
    z = su.vorbereiten(db1)
    texte, stand = [], []
    b = su.uebertragen(z, texte.append, lambda f, g, txt: stand.append((f, g, txt)), pause_s=0.1)
    assert b["art"] == "alles" and b["angebote"] == 205, b
    assert any("exportiert" in x for x in texte) and stand, (texte, stand[:3])
    assert Path(b["sicherung"]).exists()
    assert not list((ablage / su.EINGANG).glob("*.db")), "Übertragungsdatei nach Erfolg weg"
    text = su.bericht_text(b)
    assert "205 Angebote" in text and "Rückweg" in text, text
    with sue.verbinden(server) as con:
        am_server = {x[0] for x in con.execute("SELECT nummer FROM angebote")}
        assert am_server == set(nummern1), len(am_server)
        assert con.execute("SELECT count(*) FROM positionen").fetchone()[0] == 11
        einst = dict(con.execute("SELECT name, wert FROM einstellungen WHERE name LIKE '%ansicht_thema' OR name LIKE "
                                 "'%angebots_ordner'").fetchall())
    assert einst.get("@benutzer:PB:ansicht_thema") == J("Thema PC-EINS"), einst
    assert einst.get("@platz:PC-EINS:angebots_ordner") == J("C:/Angebote/PC-EINS"), einst
    assert "ansicht_thema" not in einst and "angebots_ordner" not in einst, "nie als Firmenwert"
    a = db1.con.execute("SELECT kunde, projekt FROM angebote WHERE nummer=?", (nummern1[7],)).fetchone()
    assert tuple(a) == ("Kunde 7", "Projekt Ø 7"), a
    ok("PC-EINS: 205 Angebote in einem Schritt, Tabelle für Tabelle gleich, Fortschritt, Thema/Ordner je Benutzer/"
       "Platz statt Firmenwert, Sicherung vorher, Übertragungsdatei danach weg")

    # ------------------------------------------------------------------ Schutz
    sb.abmelden()
    db_ab = verbinden("PC-DREI", tmp / "PC-DREI" / "Daten" / "rohrlaser.db", "AB", PW_AB)
    assert "Verwalter" in fehler(su.vorbereiten, db_ab)
    sb.anmelden("PB", PW_PB)
    leer = verbinden("PC-VIER", tmp / "PC-VIER" / "Daten" / "rohrlaser.db", "PB", PW_PB)
    assert "keine lokalen Daten" in fehler(su.vorbereiten, leer)
    # Prüfsumme falsch: Auftrag direkt einreichen
    falsch = ablage / su.EINGANG / "falsch.db"
    falsch.write_bytes(b"nicht die Datei")
    pg = sr._pg(z)
    try:
        auftrag = sr.einreichen(pg, [f"{su.EINGANG}/falsch.db"], ["--sha256", "0" * 64, "--kuerzel", "PB"], False,
                                VERSION, "PB", "PC-EINS", art=su.ART, ablage=str(ablage))
        for _ in range(200):
            d = sr.zustand(pg, auftrag)
            if d["zustand"] in (sr.FERTIG, sr.FEHLER):
                break
            stop.wait(0.1)
        assert d["zustand"] == sr.FEHLER and "Prüfsumme" in su.bericht_lesen(d["meldung"])["abbruch"], d
    finally:
        pg.schliessen()
    assert "abgebrochen" in fehler(su.uebertragen, z, abbruch=lambda: True)
    ok("Schutz: ohne Verwalterrecht, ohne lokale Daten, falsche Prüfsumme und Abbruch ändern am Server nichts")

    # ------------------------------------------------------------------ PC-ZWEI: Server hat Angebote -> eigene dazu
    with sue.verbinden(server) as con, con:     # gleiche Nummer bei einem anderen Angebot am Server
        con.execute("UPDATE angebote SET nummer=? WHERE nummer=?", (nummern2[1], nummern1[0]))
    sb.abmelden()
    db2 = verbinden("PC-ZWEI", merk2, "CD", PW_CD)
    with db2.con:
        db2.con.execute("INSERT INTO einstellungen (name, wert) VALUES ('zuschlag_test_firma', 'Server') ON CONFLICT "
                        "(name) DO UPDATE SET wert='Server'")
    b2 = su.uebertragen(su.vorbereiten(db2), pause_s=0.1)
    assert b2["art"] == "eigene" and b2["kuerzel"] == "CD", b2
    assert nummern2[1] in b2["konflikt"], b2
    assert sorted(b2["neu"]) == sorted([nummern2[0], nummern2[2]]) and b2["konflikt"] == [nummern2[1]], b2
    assert not b2["fehler"] and b2["einstellungen"] >= 2, b2
    assert "NICHT übernommen" in su.bericht_text(b2) and nummern2[1] in su.bericht_text(b2)
    with sue.verbinden(server) as con:
        e = dict(con.execute("SELECT name, wert FROM einstellungen").fetchall())
        n = con.execute("SELECT count(*) FROM angebote").fetchone()[0]
    assert e.get("@benutzer:PB:ansicht_thema") == J("Thema PC-EINS"), "Thema von PC-EINS bleibt"
    assert e.get("@benutzer:CD:ansicht_thema") == J("Thema PC-ZWEI")
    assert e.get("@platz:PC-ZWEI:angebots_ordner") == J("C:/Angebote/PC-ZWEI")
    assert e.get("zuschlag_test_firma") == "Server", "Firmenwert am Server bleibt"
    assert n == 207, n
    ok("PC-ZWEI: eigene Angebote dazu, schon vergebene Nummer nicht überschrieben (gemeldet), Thema von PC-EINS "
       "und Firmenwerte am Server bleiben, Einstellungen von PC-ZWEI unter ihrem Namen")
    print("alle Prüfungen bestanden")
finally:
    stop.set()
    for d in offen:
        with contextlib.suppress(Exception):
            d.schliessen()
    with contextlib.suppress(Exception):
        server.stoppen()
    datenspeicher.alle_stoppen()
