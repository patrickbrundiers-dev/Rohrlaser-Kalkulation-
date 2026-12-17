"""C-2026-005 P3: Reiter „Angebotsdaten“ im Fenster einer Stufe (Stufe als Einzelangebot).

Geprüft wird:
1. Aufbau: jedes Feld aus staffeln.KOPF_JSON steht genau einmal im Reiter (außer internen Kennungen und der Fracht,
   die mit P5 kommt); Reiter Angebotsdaten vor Positionen, das Fenster öffnet bei Positionen.
2. Leere Felder zeigen grau den Wert des Hauptangebots, Auswahlfelder „wie Hauptangebot: …“.
3. Eigene Werte speichern (JSON), fett, in der Stufenliste unter „Eigene Werte“; Feld leeren = wieder gekoppelt.
4. Rechenwirksame Angaben (Rabatt) ändern den Preis der Stufe, reine Texte nicht.
5. Ungültige Eingabe und Änderung an einem anderen Platz: Meldung, nichts gespeichert.
6. Rückgängig stellt die Angebotsdaten der Stufe wieder her.

Aufruf: python tests/test_staffel_angebotsdaten.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import beispiel_angebot  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import staffel_angebotsdaten as sad  # noqa: E402
from rohrlaser import staffel_seite, staffeln  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.staffel_seite import StufeDialog, eigene_werte  # noqa: E402


def ok(text):
    print("OK    ", text)


meldungen = []
staffel_seite.QMessageBox.warning = lambda *a, **k: meldungen.append(a[2] if len(a) > 2 else "")

# ------------------------------------------------------------------ 1 Aufbau
assert set(sad.FELDER) == set(staffeln.KOPF_JSON) - set(sad.NICHT_IM_REITER)
assert not set(sad.FELDER) & set(staffeln.SPALTEN_EIGEN)       # nichts doppelt mit dem Reiter Einstellungen
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
aid = beispiel_angebot.anlegen(db)
s = fenster.angebot_oeffnen(aid)
assert s.optimieren()
seite = s.st_seite
sid = seite.aus_angebot()
s.neu_laden()


def stufe():
    return next(x for x in seite.modell.daten if x["id"] == sid)


def preise():
    return {z["schluessel"]: z.get("preis_einheit") for z in seite.zeilen if z.get("stufe") == sid}


d = StufeDialog(seite, stufe())
titel = [d.reiter.tabText(i) for i in range(d.reiter.count())]
assert titel[:2] == ["Angebotsdaten", "Positionen"] and d.reiter.tabText(d.reiter.currentIndex()) == "Positionen"
ds = d.daten_seite
assert set(ds.felder) == set(sad.FELDER)
ok(f"Reiter Angebotsdaten mit {len(ds.felder)} Feldern in {len(sad.GRUPPEN)} Gruppen; Fenster öffnet bei Positionen")

# ------------------------------------------------------------------ 2 Werte des Hauptangebots grau
kopf = s.kopf
assert ds.felder["stange"].placeholderText() == f"{sad.wert_text(sad.KOPF_FELD['stange'], kopf['stange'])} (Hauptangebot)"
assert ds.felder["englisch"].currentIndex() == 0 and ds.felder["englisch"].currentText().startswith("wie Hauptangebot")
assert all(not w._beschriftung.font().bold() for w in ds.felder.values())
assert ds.werte() == dict({n: None for n in sad.FELDER}, **{staffeln.ZUSATZ_AUS: None, staffeln.ZUSATZ_GLOBAL: None})
ok("leere Felder: Wert des Hauptangebots grau bzw. „wie Hauptangebot: …“, nichts fett")

# ------------------------------------------------------------------ 3/4 speichern, fett, Preis
s.staffelpreise_rechnen()
p0 = preise()
assert p0 and all(isinstance(v, (int, float)) for v in p0.values()), p0
ds.felder["projekt"].setText("Halle 3")
ds.felder["englisch"].setCurrentIndex(ds.felder["englisch"].findData("ja"))
assert d.uebernehmen()
assert staffeln.kopf_werte(stufe()) == {"projekt": "Halle 3", "englisch": "ja"}
assert preise() == p0, "reine Texte dürfen den Preis nicht ändern"
assert ds.felder["projekt"]._beschriftung.font().bold() and ds.felder["englisch"]._beschriftung.font().bold()
assert not ds.felder["stange"]._beschriftung.font().bold()
assert "Projekt / Bauvorhaben: Halle 3" in eigene_werte(stufe()) and "Angebot auf Englisch: ja" in eigene_werte(stufe())
assert "2 eigene Werte" in d.herkunft_text.text()
ds.felder["rabatt"].setText("10")
assert d.uebernehmen()
p1 = preise()
assert staffeln.kopf_werte(stufe())["rabatt"] == 10
assert all(p1[k] < p0[k] for k in p0 if p0[k]), (p0, p1)
ok("eigene Werte gespeichert (JSON), fett, unter „Eigene Werte“; Rabatt 10 % senkt den Preis, Texte nicht")

ds.felder["rabatt"].setText("")
ds.felder["projekt"].setText("")
assert d.uebernehmen()
assert staffeln.kopf_werte(stufe()) == {"englisch": "ja"} and preise() == p0
ok("Feld leeren: wieder wie Hauptangebot, Preis wie vorher")

# ------------------------------------------------------------------ 5 ungültig, Konflikt
ds.felder["stange"].setText("abc")
n = len(meldungen)
assert not d.uebernehmen() and len(meldungen) == n + 1 and "Stangenlänge" in meldungen[-1]
ds.felder["stange"].setText("")
db2 = Datenbank(tmp / "rohrlaser.db")
db2.staffel_stufe_kopf_setzen(sid, {"kundenreferenz": "von Platz 2"})
ds.felder["projekt"].setText("Halle 4")
assert not d.speichern() and "anderen Platz" in meldungen[-1]
assert staffeln.kopf_werte(db.staffel_stufen(aid)[-1]) == {"englisch": "ja", "kundenreferenz": "von Platz 2"}
db2.schliessen()
ok("ungültige Eingabe und Änderung an einem anderen Platz: Meldung, nichts gespeichert")

# ------------------------------------------------------------------ 5b Übernehmen aus dem Hauptangebot behält
# nicht gespeicherte Eingaben im Reiter Angebotsdaten (Codex-Befund #827)
d3 = StufeDialog(seite, stufe())
d3.daten_seite.felder["projekt"].setText("noch nicht gespeichert")
assert d3._koppeln(["englisch"])
assert d3.daten_seite.felder["projekt"].text() == "noch nicht gespeichert"
assert d3.daten_seite.felder["englisch"].currentIndex() == 0
assert "projekt" not in staffeln.kopf_werte(stufe())
# gleichnamige Felder beider Reiter (Codex-Befund #832): Rabatt % und Angebotsbemerkung (JSON) übernehmen, die nicht
# gespeicherten Eingaben „Rabatt erlaubt“ und Notiz der Stufe (Spalten, Reiter Einstellungen) bleiben stehen
d3.felder["bemerkung"].setText("Notiz noch offen")
ja = d3.felder["rabatt"].findData("ja")
assert ja > 0
d3.felder["rabatt"].setCurrentIndex(ja)
d3.daten_seite.felder["bemerkung"].setText("Angebotsbemerkung offen")
assert d3._koppeln(["rabatt", "bemerkung"])
assert d3.felder["bemerkung"].text() == "Notiz noch offen"
assert d3.felder["rabatt"].currentIndex() == ja
assert d3.daten_seite.felder["bemerkung"].text() == ""
assert d3.daten_seite.felder["projekt"].text() == "noch nicht gespeichert"
ok("Übernehmen eines Felds: nicht gespeicherte Angebotsdaten und gleichnamige Einstellungen bleiben stehen")

# ------------------------------------------------------------------ 6 Rückgängig
d2 = StufeDialog(seite, stufe())
d2.daten_seite.felder["bearbeiter"].setText("Kollege")
assert d2.speichern()
s.verlauf.merken()
assert staffeln.kopf_werte(db.staffel_stufen(aid)[-1]).get("bearbeiter") == "Kollege"
s.verlauf.rueckgaengig()
assert "bearbeiter" not in staffeln.kopf_werte(db.staffel_stufen(aid)[-1])
ok("Rückgängig stellt die Angebotsdaten der Stufe wieder her")

print("\nAlle Prüfungen bestanden.")
