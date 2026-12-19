"""Papierkorb für Angebote (Lückenplan L04, Freigabe Patrick 17.12.2026: „Papierkorb 30 Tage, endgültig nur Admin“).

P1 Angebotsliste „Löschen“: Angebot weg, Eintrag im Papierkorb, Meldung mit „Rückgängig“, Rückfrage nennt 30 Tage
P2 Rückgängig: gleiche ID und Nummer, Kopf, Positionen, Staffeln, Stufen, Protokoll und Netz bitgleich, Preis gleich
P3 Fenster Papierkorb: Liste, Wiederherstellen; ohne Admin kein „Endgültig löschen“, mit Admin nach Rückfrage;
   Größenklasse mittel, nichts abgeschnitten
P4 Nummer im Papierkorb vergibt der Nummernkreis nicht neu; von Hand vergeben: neue Nummer und Hinweis;
   ID belegt: neue IDs, Netz folgt der Position
P5 Aufräumen: älter als 30 Tage weg, jüngere bleiben; Resttage in der Liste
P6 Verworfene neue Angebote (Datenbank.angebot_loeschen) und Archiv gehen nicht in den Papierkorb
P7 Rechte: neue Methoden haben ein Einzelrecht, Lesemodus verhindert Wiederherstellen

Nur erfundene Daten im Temp-Ordner. Aufruf: python tests/test_angebot_papierkorb.py (QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

import beispiel_angebot  # noqa: E402
from qt_beenden import beenden  # noqa: E402
from rohrlaser import angebot_papierkorb as pk  # noqa: E402
from rohrlaser import db_verbindung, nummern, zugang_rechte  # noqa: E402
from rohrlaser.datenbank import Datenbank, Lesemodus  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.papierkorb_dialog import PapierkorbDialog  # noqa: E402


def ok(text):
    print("OK    ", text)


fragen = []
antwort = {"ja": True}


def _frage(_eltern, titel, text, *_):
    fragen.append(text)
    return QMessageBox.Yes if antwort["ja"] else QMessageBox.No


QMessageBox.question = _frage
QMessageBox.information = lambda *a, **k: None

app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
liste = fenster.angebote
db.einstellung_setzen("auto_optimieren_bis", 0)


def markieren(angebot_id):
    liste.neu_laden()
    m = liste.ansicht.model()
    for r in range(m.rowCount()):
        if liste._id(m.index(r, 0)) == angebot_id:
            liste.ansicht.setCurrentIndex(m.index(r, 0))
            return
    raise AssertionError(f"Angebot {angebot_id} nicht in der Liste")


def stand(angebot_id):
    """Alles zum Angebot, ohne IDs der Kindzeilen (die dürfen bei P4 neu sein)."""
    d = pk.abbild(db.con, angebot_id)
    for t in pk.KINDER + ("netze",):
        d[t] = [{k: v for k, v in z.items() if k not in ("id", "angebot_id", "position_id")} for z in d[t]]
    d["angebote"] = [{k: v for k, v in d["angebote"][0].items() if k not in ("id", "nummer")}]
    return d


def preis(angebot_id):
    s = fenster.angebot_oeffnen(angebot_id)
    s.optimieren(automatisch=False)
    wert = db.angebot(angebot_id)["vk_netto"]
    fenster.angebot_schliessen(angebot_id)
    return wert


# --- P1 ---------------------------------------------------------------------------------------------------------
a = beispiel_angebot.anlegen(db)
pos = db.positionen(a)
db.netz_speichern(pos[0]["id"], b"\x00\x01Netz\xff")          # Bytes müssen bitgleich zurückkommen
db.protokoll_anhaengen(a, ["Zeile 1", "Zeile 2"])
vk = preis(a)
assert vk, "Beispielangebot ohne Preis"
vorher = stand(a)
nummer = db.angebot(a)["nummer"]
markieren(a)
fragen.clear()
liste.loeschen()
assert db.angebot(a) is None, "Angebot noch da"
assert any("30 Tage im Papierkorb" in f for f in fragen), fragen
eintraege = db.papierkorb_liste()
assert len(eintraege) == 1 and eintraege[0]["nummer"] == nummer and eintraege[0]["angebot_id"] == a, eintraege
assert eintraege[0]["rest_tage"] == pk.TAGE, eintraege
assert "Papierkorb" in fenster.letzte_meldung and fenster.letzte_aktion[0] == "Rückgängig", fenster.letzte_meldung
ok("Löschen legt das Angebot in den Papierkorb, Rückfrage nennt 30 Tage, Meldung bietet Rückgängig an")

# --- P2 ---------------------------------------------------------------------------------------------------------
fenster.letzte_aktion[1]()
assert db.angebot(a) is not None and db.angebot(a)["nummer"] == nummer, "nicht mit alter ID/Nummer zurück"
nachher = stand(a)
assert nachher == vorher, "Abbild nach dem Wiederherstellen anders"
assert db.con.execute("SELECT daten FROM netze WHERE position_id=?", (pos[0]["id"],)).fetchone()[0] is not None
netz = db.con.execute("SELECT daten FROM netze WHERE position_id=?", (pos[0]["id"],)).fetchone()[0]
assert bytes(netz) == b"\x00\x01Netz\xff", netz
assert not db.papierkorb_liste(), "Eintrag nach dem Wiederherstellen noch im Papierkorb"
assert "wiederhergestellt" in fenster.letzte_meldung, fenster.letzte_meldung
assert preis(a) == vk, "Preis nach dem Wiederherstellen anders"
ok("Rückgängig: gleiche ID und Nummer, Kopf/Positionen/Staffeln/Netz bitgleich, Preis gleich")

# --- P3 ---------------------------------------------------------------------------------------------------------
markieren(a)
liste.loeschen()
d = liste.papierkorb_zeigen()
assert d.liste.rowCount() == 1 and d.liste.item(0, 0).text() == nummer
assert not d.endgueltig_knopf.isVisible() and not d.endgueltig(bestaetigt=True), "ohne Admin endgültig möglich"
assert len(db.papierkorb_liste()) == 1
neu = d.zurueckholen()
assert neu == a and db.angebot(a) is not None and d.liste.rowCount() == 0 and not d.leer.isHidden()
markieren(a)
liste.loeschen()
from rohrlaser import dialog_rahmen  # noqa: E402
import dialog_rundgang as dr  # noqa: E402

dialog_rahmen.einrichten(app)
QMessageBox.question = _frage           # dialog_rundgang ersetzt die Rückfragen beim Import
admin = PapierkorbDialog(None, db, admin=True)
assert not admin.endgueltig_knopf.isHidden() and dialog_rahmen.groessenklasse(admin) == "mittel"
admin.show()
app.processEvents()
app.processEvents()
assert not dr.fenster_pruefen(admin), dr.fenster_pruefen(admin)      # nichts abgeschnitten oder überlappt
antwort["ja"] = False
assert not admin.endgueltig() and len(db.papierkorb_liste()) == 1, "Behalten hat trotzdem gelöscht"
antwort["ja"] = True
assert admin.endgueltig() and not db.papierkorb_liste() and db.angebot(a) is None
ok("Fenster Papierkorb: Wiederherstellen; endgültig nur mit Admin und nach Rückfrage")

# --- P4 ---------------------------------------------------------------------------------------------------------
b = beispiel_angebot.anlegen(db)
nr_b = db.angebot(b)["nummer"]
vorher_b = stand(b)
eintrag = db.angebot_in_papierkorb(b)
assert nummern._vergeben(db, nr_b), "Nummer im Papierkorb gilt für neue Nummern als frei"
c = db.angebot_neu({"nummer": nr_b, "kunde": "Andere GmbH"})        # Nummer von Hand wieder vergeben
neu_b, nr_neu, hinweis = db.angebot_wiederherstellen(eintrag)
assert nr_neu != nr_b and nr_b in hinweis and db.angebot(neu_b)["nummer"] == nr_neu, (nr_neu, hinweis)
assert db.angebot(c)["kunde"] == "Andere GmbH"
assert stand(neu_b) == vorher_b
ok("Nummer inzwischen vergeben: neue Nummer mit Hinweis, Inhalt gleich")

# ID belegt (nur bei SQLite möglich): von Hand nachstellen, Netz folgt der neuen Position
e = beispiel_angebot.anlegen(db)
pe = db.positionen(e)
db.netz_speichern(pe[0]["id"], b"netz-e")
vorher_e = stand(e)
eintrag = db.angebot_in_papierkorb(e)
with db.con:
    db.con.execute("INSERT INTO angebote (id, nummer, kunde) VALUES (?, ?, ?)", (e, "X-belegt", "Platzhalter"))
    db.con.execute("INSERT INTO positionen (id, angebot_id, nr) VALUES (?, ?, ?)", (pe[0]["id"], e, 1))
neu_e, _, _ = db.angebot_wiederherstellen(eintrag)
assert neu_e != e and stand(neu_e) == vorher_e, "neue IDs: Inhalt anders"
neue_pos = db.positionen(neu_e)
assert bytes(db.con.execute("SELECT daten FROM netze WHERE position_id=?", (neue_pos[0]["id"],)).fetchone()[0]) \
    == b"netz-e"
ok("ID belegt: neue IDs für Angebot und Positionen, Netz hängt an der neuen Position")

# --- P5 ---------------------------------------------------------------------------------------------------------
for i in (c, neu_e):
    db.angebot_in_papierkorb(i)
alt, jung = db.papierkorb_liste()[1]["id"], db.papierkorb_liste()[0]["id"]
heute = datetime.date.today()
with db.con:
    db.con.execute(f"UPDATE {pk.TABELLE} SET geloescht_am=? WHERE id=?",
                   ((heute - datetime.timedelta(days=31)).isoformat() + "T08:00:00", alt))
    db.con.execute(f"UPDATE {pk.TABELLE} SET geloescht_am=? WHERE id=?",
                   ((heute - datetime.timedelta(days=29)).isoformat() + "T08:00:00", jung))
rest = {x["id"]: x["rest_tage"] for x in db.papierkorb_liste()}
assert rest == {alt: 0, jung: 1}, rest
assert db.papierkorb_aufraeumen() == 1
assert [x["id"] for x in db.papierkorb_liste()] == [jung]
ok("Aufräumen löscht nur Einträge älter als 30 Tage; Resttage stimmen")

# --- P6 ---------------------------------------------------------------------------------------------------------
n = len(db.papierkorb_liste())
f = beispiel_angebot.anlegen(db)
db.angebot_loeschen(f, trotz_schutz=True)
assert len(db.papierkorb_liste()) == n and db.angebot(f) is None
ok("Datenbank.angebot_loeschen (verworfene neue Angebote, Archiv) geht nicht in den Papierkorb")

# --- P7 ---------------------------------------------------------------------------------------------------------
for m in ("angebot_in_papierkorb", "angebot_wiederherstellen", "papierkorb_endgueltig", "papierkorb_aufraeumen"):
    assert m in zugang_rechte.METHODEN, m
assert zugang_rechte.METHODEN["angebot_in_papierkorb"] == zugang_rechte.METHODEN["angebot_loeschen"]
assert pk.TABELLE in Datenbank.ANGEBOTS_TABELLEN and pk.TABELLE in db_verbindung.tabellen(db.con)
db.nur_lesen = "Test"
try:
    db.angebot_wiederherstellen(jung)
    raise AssertionError("Lesemodus hat wiederhergestellt")
except Lesemodus:
    pass
assert liste.aus_papierkorb(jung) is None and "Lesemodus" in fenster.letzte_meldung
db.nur_lesen = None
ok("Rechte wie Löschen, Tabelle zählt zum Angebot, Lesemodus verhindert Wiederherstellen")

print("Alle Papierkorb-Prüfungen bestanden.")
beenden()
