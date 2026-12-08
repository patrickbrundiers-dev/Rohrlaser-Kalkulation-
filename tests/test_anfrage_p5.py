"""A-2026-006 P5 (Patrick 03.12.2026, „Plan freigegeben alle Empfehlungen“): STEP-Prüfdialog als Anfrageprüfer.
Filter Alle/Prüfen/Widerspruch/Fehlt/Bestätigt, Zusammenfassung der Anfragewerte oben, offene Widersprüche vor dem
Übernehmen einmal bestätigen (F5: nicht blockieren; „Passt“ je Teil bestätigt ebenfalls). Erfundene Teile.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfrage_p5.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import step_messen  # noqa: E402
from formen_baukasten import ohne, quader, schreibe  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from rohrlaser import anfrage_befund as ab, pdf_art, step  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.step_dialog import StepPruefDialog  # noqa: E402

TMP = Path(tempfile.mkdtemp())


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ reine Logik
b = ab.Positionsbefund()
b.neu(ab.Wert("menge", 10, "tabelle", ab.SICHER))
b.neu(ab.Wert("menge", 12, "zeichnung", ab.PRUEFEN))
assert ab.klassen(b) == {"Widerspruch", "Prüfen"} and ab.klassen(b, geprueft=True) == {"Bestätigt"}
b2 = ab.Positionsbefund()
b2.neu(ab.Wert("menge", None, "mail", ab.FEHLT))
assert ab.klassen(b2) == {"Fehlt", "Prüfen"} and ab.passt_filter("Fehlt", ab.klassen(b2))
assert ab.passt_filter("Alle", set()) and not ab.passt_filter("Widerspruch", ab.klassen(b2))
assert ab.zusammenfassung([dict(datei="A.stp")]) == {}
ok("Filterklassen: Widerspruch/Fehlt zählen auch als Prüfen; „Passt“ = Bestätigt")

# ------------------------------------------------------------------ Dialog mit Anfragewerten
schreibe({"Lasche": quader(146, 40, 9.5), "Rohr": ohne(quader(500, 40, 40), quader(500, 34, 34, 0, 3, 3)),
          "Strebe": ohne(quader(300, 40, 40), quader(300, 34, 34, 0, 3, 3))}, TMP)
aus = TMP / "m.txt"
step_messen.main(["--ausgabe", str(aus)] + [str(TMP / f"{n}.step") for n in ("Lasche", "Rohr", "Strebe")])
werte = [dict(m) for m in step.lies_messwerte(aus)]
FORMULAR = [dict(datei="Anfrage.pdf", text="Rohr 10 Stk\nStrebe 4 Stk",
                 tabelle=[dict(pos="1", artikel="Rohr", menge="10", text="1 Rohr 10"),
                          dict(pos="2", artikel="Strebe", menge="4", text="2 Strebe 4")],
                 zeichnungen=[dict(datei="Rohr.pdf", seite=1, artikel="Rohr", stueck=12, text="")])]
pdf_art.anwenden(werte, FORMULAR, None)
name = {Path(m["datei"]).stem: m for m in werte}
assert name["Rohr"]["_stueck"] == 10 and name["Strebe"]["_stueck"] == 4 and name["Lasche"].get("_stueck_fehlt"), werte
zf = ab.zusammenfassung(werte)
assert zf == dict(positionen=3, menge_sicher=1, ohne_menge=1, werkstoff_konflikt=0, widerspruch=1,
                  revision_offen=0), zf
assert ab.zusammenfassung_text(zf) == ("Anfrage: 3 Positionen · 1 mit sicherer Menge · 1 ohne Menge · "
                                       "1 Widerspruch offen")
offen = ab.offene_widersprueche(werte)
assert offen == [("Rohr", "Stückzahl", "gilt 10, abweichend 12 (Zeichnung Rohr.pdf S. 1)")], offen
ok("Zusammenfassung „3 Positionen · 1 mit sicherer Menge · 1 ohne Menge · 1 Widerspruch offen“")

app = QApplication.instance() or QApplication([])
db = Datenbank(TMP / "p.db")
d = StepPruefDialog(None, werte, db.kontext(), "S235-10219", 1, zukauf_liste=[])
d.resize(1350, 720)
d.show()
app.processEvents()
assert "Anfrage: 3 Positionen" in d.ampel_info.text() and not d.befund_filter.isHidden()


def sichtbar():
    return sorted(Path(d.messwerte[z.liste[0]]["datei"]).stem for z in d.zeilen if not z.it.isHidden())


assert sichtbar() == ["Lasche", "Rohr", "Strebe"]
d.befund_filter.setCurrentText("Widerspruch")
assert sichtbar() == ["Rohr"], sichtbar()
d.befund_filter.setCurrentText("Fehlt")
assert sichtbar() == ["Lasche"], sichtbar()
d.befund_filter.setCurrentText("Prüfen")
assert sichtbar() == ["Lasche", "Rohr"], sichtbar()
d.befund_filter.setCurrentText("Alle")
ok("Filter Widerspruch/Fehlt/Prüfen/Alle zeigt die passenden Teile")

# erstes Übernehmen: nicht übernommen, Widerspruch oben rot, Liste gefiltert; zweites übernimmt
d.pdf_danach = True
d.accept()
app.processEvents()
assert d.result() != QDialog.Accepted and d.isVisible()
assert "1 Widerspruch offen (Rohr Stückzahl: gilt 10, abweichend 12 (Zeichnung Rohr.pdf S. 1))" in d.ampel_info.text()
assert d.befund_filter.currentText() == "Widerspruch" and not d.pdf_danach
d.accept()
assert d.result() == QDialog.Accepted
ok("Übernehmen mit offenem Widerspruch: erst Hinweis (rot, Filter Widerspruch), zweites Übernehmen übernimmt")

# „Passt“ am Teil bestätigt den Widerspruch: dann übernimmt das erste Übernehmen
werte2 = [dict(m) for m in werte]
for m in werte2:
    m.pop("_geprueft", None)
d2 = StepPruefDialog(None, werte2, db.kontext(), "S235-10219", 1, zukauf_liste=[])
d2.show()
app.processEvents()
for m in werte2:
    if Path(m["datei"]).stem == "Rohr":
        m["_geprueft"] = True
assert ab.offene_widersprueche(werte2) == []
d2.accept()
assert d2.result() == QDialog.Accepted
ok("Mit „Passt“ bestätigter Widerspruch hält das Übernehmen nicht auf")
print("\nAlle Prüfungen bestanden.")
