"""UI 3.0 Paket U8 (Freigabe Patrick 16.12.2026): Größenklassen der Dialoge, Höhe für umbrochene Texte und die offenen
Funde der Funktionsprüfung vom 13.12. (Fracht-Auswahllisten, Naht 9 px, Preisverlauf 8 px, Bauteilgenerator).
Nur erfundene Daten im Temp-Ordner.

D1 groessenklasse: Formular klein, Tabelle/Text mittel, Reiter oder breite Tabelle gross, Eigenschaft groesse gewinnt
D2 groesse_anwenden vergrößert auf die Klasse, verkleinert nie, bleibt unter 92 % des Bildschirms
D3 hoehe_passend: umbrochener Text unter einem Bild überlappt nicht mehr (Regression Naht/Preisverlauf)
D4 NahtDialog und PreisverlaufDialog ohne Befund (dialog_rundgang.fenster_pruefen)
D5 BauteilGenerator: Fußleiste über die volle Breite, Platzhalter ganz lesbar, ohne Befund
D6 Fracht-Packansicht: Auswahllisten so breit wie ihr längster Eintrag
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "werkzeuge"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel, QLineEdit,  # noqa: E402
                               QPlainTextEdit, QTableWidget, QTabWidget, QVBoxLayout, QWidget)

app = QApplication.instance() or QApplication([])
from rohrlaser import dialog_rahmen, stil  # noqa: E402

stil.anwenden(app, "Hell")
dialog_rahmen.einrichten(app)
import dialog_rundgang as dr  # noqa: E402


def dialog(*inhalt, titel="Test"):
    d = QDialog()
    d.setWindowTitle(titel)
    lay = QVBoxLayout(d)
    for w in inhalt:
        lay.addWidget(w)
    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    lay.addWidget(box)
    return d


# D1
assert dialog_rahmen.groessenklasse(dialog(QLineEdit())) == "klein"
assert dialog_rahmen.groessenklasse(dialog(QTableWidget(3, 3))) == "mittel"
assert dialog_rahmen.groessenklasse(dialog(QPlainTextEdit())) == "mittel"
assert dialog_rahmen.groessenklasse(dialog(QTableWidget(3, 8))) == "gross"
assert dialog_rahmen.groessenklasse(dialog(QTabWidget())) == "gross"
d = dialog(QTableWidget(3, 8))
d.setProperty("groesse", "klein")
assert dialog_rahmen.groessenklasse(d) == "klein"
print("D1 ok")

# D2
frei_b, frei_h = dialog_rahmen._frei(QDialog())
d = dialog(QTableWidget(3, 3))
d.resize(300, 200)
assert dialog_rahmen.groesse_anwenden(d) == "mittel"
soll_b = min(720, int(frei_b * dialog_rahmen.BILDSCHIRM_ANTEIL))
soll_h = min(480, int(frei_h * dialog_rahmen.BILDSCHIRM_ANTEIL))
assert d.width() >= soll_b and d.height() >= soll_h, d.size()
d.resize(900, 700)
dialog_rahmen.groesse_anwenden(d)
assert (d.width(), d.height()) == (900, 700), "nie verkleinern"
d = dialog(QTableWidget(3, 8))
d.resize(100, 100)
dialog_rahmen.groesse_anwenden(d)
assert d.width() <= max(1000, int(frei_b * dialog_rahmen.BILDSCHIRM_ANTEIL)) + 1
assert d.width() <= int(frei_b * dialog_rahmen.BILDSCHIRM_ANTEIL) + 1 or frei_b * 0.92 >= 1000
print("D2 ok")

# D3
bild = QWidget()
bild.setMinimumSize(400, 260)
text = QLabel("Ein langer Hinweis, der umbricht. " * 12)
text.setWordWrap(True)
d = dialog(bild, text)
d.setProperty(dialog_rahmen.EIGENSCHAFT, False)
d.resize(420, 300)
d.show()
app.processEvents()
app.processEvents()
assert d.height() >= d.layout().totalHeightForWidth(d.width()) or \
    d.height() >= int(frei_h * dialog_rahmen.BILDSCHIRM_ANTEIL), (d.height(), d.layout().totalHeightForWidth(d.width()))
assert not [f for f in dr.fenster_pruefen(d) if "überlappt" in f], dr.fenster_pruefen(d)
d.close()
print("D3 ok")

# D4
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.naht_dialog import NahtDialog  # noqa: E402
from rohrlaser.preisverlauf_dialog import PreisverlaufDialog  # noqa: E402

db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
for d in (PreisverlaufDialog(db), NahtDialog(None, {"pos": 1, "artikel": "Test"},
                                             {"form": "Rechteckrohr", "a": 60, "b": 40})):
    d.show()
    app.processEvents()
    app.processEvents()
    funde = dr.fenster_pruefen(d)
    assert not funde, (type(d).__name__, funde)
    d.close()
print("D4 ok")

# D5
from rohrlaser.bauteil_generator_dialog import BauteilGeneratorDialog  # noqa: E402

d = BauteilGeneratorDialog(None, profile={}, werkstoffe={})
d.resize(1000, 700)
d.show()
app.processEvents()
app.processEvents()
from PySide6.QtCore import QPoint  # noqa: E402

oben_knoepfe = d.knoepfe.mapTo(d, QPoint(0, 0)).y()
unten_ansicht = d.ansicht.mapTo(d, QPoint(0, d.ansicht.height())).y()
rechts_knoepfe = d.knoepfe.mapTo(d, QPoint(d.knoepfe.width(), 0)).x()
assert oben_knoepfe >= unten_ansicht, "Fußleiste unter beiden Spalten"
assert rechts_knoepfe > d.ansicht.mapTo(d, QPoint(0, 0)).x(), "Hauptknopf rechts unten"
fm = d.aenderung.fontMetrics()
assert fm.horizontalAdvance(d.aenderung.placeholderText()) + 12 <= d.aenderung.width(), d.aenderung.width()
assert "Querstreben" in d.aenderung.toolTip()
funde = dr.fenster_pruefen(d)
assert not funde, funde
d.close()
print("D5 ok")

# D6
from rohrlaser.pack_ansicht import PackAnsicht  # noqa: E402

p = PackAnsicht(lambda *a: None)
p.packstueck.addItem("1: Europalette 1200 × 800, 165 kg")
p.variante.addItem("A – möglichst sortenrein: 1 Packstück ★")
p.resize(700, 500)
p.show()
app.processEvents()
for cb in (p.packstueck, p.variante):
    assert cb.width() >= cb.fontMetrics().horizontalAdvance(cb.currentText()), (cb.currentText(), cb.width())
assert not [f for f in dr.fenster_pruefen(p) if "Auswahl" in f], dr.fenster_pruefen(p)
print("D6 ok")
print("ALLE OK")
