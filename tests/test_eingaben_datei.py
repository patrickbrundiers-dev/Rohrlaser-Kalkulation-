"""Gemerkte Eingaben als Datei (Plan „Serverbetrieb robuster“, Paket S2, Patrick 25.12.2026).

Mit echtem Server je Datenordner (wie test_verbindung_waechter; als root oder ohne PostgreSQL-Programme übersprungen):
- Server weg: Eingaben an Angebot, Position und Stammdaten stehen als Vorgänge mit UUID, Zeit (UTC), Kürzel, Platz,
  Art, Zeile, Feld, Wert, Version und angezeigtem Wert in der Datei neben der Merkdatei;
- „Absturz“: ein neu geöffnetes Programm lädt die Vorgänge und trägt sie in Reihenfolge nach; die Datei ist danach weg;
- genau einmal: steht der Wert schon in der Datenbank (Absturz zwischen Speichern und Austragen), kein Konflikt und
  kein zweites Schreiben;
- Konflikt verworfen: Vorgang mit Grund in der Datei der verworfenen Eingaben (nie still weg);
- Vorgänge eines anderen Kürzels bleiben unangetastet in der Datei; eine defekte Datei wird beiseitegelegt;
- die Oberfläche (Stammdaten-Tabelle) merkt den Vorgang mit.

Aufruf: python tests/test_eingaben_datei.py
"""
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("ROHRLASER_PG_TEST", None)
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import datenspeicher, pg_lokal, verbindung_waechter as vw  # noqa: E402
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


def kaputt():
    raise RuntimeError("Server startet nicht (Test)")


def weg(db):
    v = db.con.v
    echt = v.wiederbeleben
    v.wiederbeleben = kaputt
    datenspeicher.server(db.pfad).stoppen()
    return echt


def merken(db, art, zeile, feld, wert, tabelle=None, **pruef):
    vg = vw.vorgang(db, art, zeile, feld, wert, tabelle=tabelle, text=f"{art} {feld}", **pruef)
    try:
        vw.speichern(db, lambda erzwingen=False: vw.ausfuehren(db, vg, erzwingen), vg["text"], vg)
        raise AssertionError("ohne Server gespeichert?")
    except vw.SpaeterGespeichert:
        pass
    return vg


def lesen(d):
    return json.loads(d.read_text(encoding="utf-8"))


os.environ["ROHRLASER_ARBEITSPLATZ"] = "PC-DATEI"
tmp = Path(tempfile.mkdtemp())
try:
    pfad = tmp / "Daten" / "rohrlaser.db"
    db = Datenbank(pfad)
    db.einstellung_setzen("benutzer_kuerzel", "AB")
    aid = db.angebot_neu(dict(kunde="Datei GmbH"))
    pid = db.position_neu(aid, dict(bezeichnung="Rohr", stueck=1)) if hasattr(db, "position_neu") else None
    kid = db.neu("kunden", dict(kundennr="D-1", name="Alt"))
    va = db.version("angebote", aid)
    vk = db.version("kunden", kid)
    d = vw.datei(db)
    assert d == pfad.parent / vw.AUSSTEHEND_DATEI and not d.exists()

    # ------------------------------------------------------------------ Server weg: Vorgänge als Datei
    vw._wer(db)                         # wie der Wächter beim Start: Kürzel lesen, solange der Server da ist
    echt = weg(db)
    v1 = merken(db, "angebot", aid, "kunde", "Offline GmbH", version=va, erwartet="Datei GmbH")
    v2 = merken(db, "feld", kid, "name", "Neu", tabelle="kunden", version=vk, erwartet="Alt")
    vorgaenge = [v1, v2]
    if pid:
        vorgaenge.append(merken(db, "position", pid, "stueck", 7, erwartet=1))
    inhalt = lesen(d)
    assert inhalt["format"] == vw.FORMAT and [x["id"] for x in inhalt["vorgaenge"]] == [x["id"] for x in vorgaenge]
    x = inhalt["vorgaenge"][0]
    uuid.UUID(x["id"])
    assert x["zeit"].endswith("+00:00") and x["kuerzel"] == "AB" and x["platz"] == "PC-DATEI", x
    assert (x["art"], x["zeile"], x["feld"], x["wert"], x["version"], x["erwartet"]) == \
        ("angebot", aid, "kunde", "Offline GmbH", va, "Datei GmbH"), x
    assert inhalt["vorgaenge"][1]["tabelle"] == "kunden"
    ok(f"Server weg: {len(vorgaenge)} Vorgänge mit UUID, Zeit (UTC), Kürzel, Platz, Art, Zeile, Feld, Wert, Version, "
       "angezeigtem Wert als Datei")

    # ------------------------------------------------------------------ „Absturz“: neues Programm trägt nach
    db.con.v.wiederbeleben = echt
    del db._ausstehend                  # wie ein neu gestartetes Programm: nur die Datei zählt
    db2 = db
    geladen = vw.ausstehend(db2)
    assert [e["vorgang"]["id"] for e in geladen] == [x["id"] for x in vorgaenge]
    assert vw.nachtragen(db2) == (len(vorgaenge), 0, 0)
    assert db.angebot(aid)["kunde"] == "Offline GmbH"
    assert db.con.execute("SELECT name FROM kunden WHERE id=?", (kid,)).fetchone()[0] == "Neu"
    if pid:
        assert db.con.execute("SELECT stueck FROM positionen WHERE id=?", (pid,)).fetchone()[0] == 7
    assert not d.exists(), "alles nachgetragen: Datei weg"
    ok("nach Absturz/Neustart: Vorgänge aus der Datei geladen und in Reihenfolge nachgetragen, Datei danach weg")

    # ------------------------------------------------------------------ genau einmal
    alt = vw.vorgang(db, "angebot", aid, "kunde", "Offline GmbH", version=va, erwartet="Datei GmbH")
    d.write_text(json.dumps(dict(format=vw.FORMAT, vorgaenge=[alt])), encoding="utf-8")
    del db._ausstehend
    gefragt = []
    assert vw.nachtragen(db, konflikt=lambda k: gefragt.append(k) or True) == (1, 0, 0)
    assert not gefragt and not d.exists(), "schon gespeichert: keine Rückfrage, nicht doppelt"
    ok("genau einmal: Wert steht schon in der Datenbank (Absturz nach dem Speichern) -> erledigt ohne Rückfrage")

    # ------------------------------------------------------------------ Konflikt verworfen, sichtbar abgelegt
    veraltet = vw.vorgang(db, "angebot", aid, "kunde", "Meins GmbH", version=va, erwartet="Datei GmbH")
    fremd = dict(vw.vorgang(db, "angebot", aid, "kunde", "Kollege ZZ"), kuerzel="ZZ")
    d.write_text(json.dumps(dict(format=vw.FORMAT, vorgaenge=[fremd, veraltet])), encoding="utf-8")
    del db._ausstehend
    assert [e["vorgang"]["id"] for e in vw.ausstehend(db)] == [veraltet["id"]], "nur eigenes Kürzel geladen"
    assert vw.nachtragen(db, konflikt=lambda k: False) == (0, 1, 0)
    assert db.angebot(aid)["kunde"] == "Offline GmbH", "nichts still überschrieben"
    zeilen = [json.loads(z) for z in vw.datei(db, vw.VERWORFEN_DATEI).read_text(encoding="utf-8").splitlines()]
    assert zeilen[-1]["id"] == veraltet["id"] and "woanders" in zeilen[-1]["grund"], zeilen[-1]
    assert [x["id"] for x in lesen(d)["vorgaenge"]] == [fremd["id"]], "fremder Vorgang bleibt in der Datei"
    ok("Konflikt verworfen: Vorgang mit Grund in den verworfenen Eingaben; Vorgänge anderer Kürzel bleiben")

    # ------------------------------------------------------------------ defekte Datei
    d.write_text("{kaputt", encoding="utf-8")
    del db._ausstehend
    assert vw.ausstehend(db) == [] and not d.exists()
    assert list(d.parent.glob(vw.AUSSTEHEND_DATEI + ".defekt-*")), "beiseitegelegt, nicht überschrieben"
    ok("defekte Datei: beiseitegelegt (nicht gelöscht), Programm läuft weiter")

    # ------------------------------------------------------------------ Oberfläche: Stammdaten-Tabelle
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from rohrlaser import fenster
    from rohrlaser.datenbank import TABELLE
    _app = QApplication.instance() or QApplication([])
    meldungen = []
    m = fenster.StammdatenModell(db, TABELLE["kunden"], lambda t, fehler=False: meldungen.append(t))
    zeile = next(i for i, z in enumerate(m.daten) if z["id"] == kid)
    spalte = next(i for i, (a, f) in enumerate(m.spalten) if a == "feld" and f.name == "name")
    echt = weg(db)
    assert m.setData(m.index(zeile, spalte), "Über die Tabelle", Qt.ItemDataRole.EditRole) is True
    x = lesen(d)["vorgaenge"][-1]
    assert (x["art"], x["tabelle"], x["zeile"], x["feld"], x["wert"], x["erwartet"]) == \
        ("feld", "kunden", kid, "name", "Über die Tabelle", "Neu"), x
    db.con.v.wiederbeleben = echt
    del db._ausstehend
    assert vw.nachtragen(db) == (1, 0, 0)
    assert db.con.execute("SELECT name FROM kunden WHERE id=?", (kid,)).fetchone()[0] == "Über die Tabelle"
    ok("Stammdaten-Tabelle: Eingabe ohne Server als Vorgang in der Datei, nach Neustart nachgetragen")
    db.schliessen()
finally:
    datenspeicher.alle_stoppen()
print("OK: gemerkte Eingaben überleben Absturz und Neustart")
