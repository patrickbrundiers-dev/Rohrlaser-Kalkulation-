"""UI 3.0, Paket U2 Bausteine 2.0 (16.12.2026).

B1 aktionsleiste: Hauptknopf ist primaer, ohne weitere Einträge kein Menü, Text wird zum Knopf
B2 auswahlleiste: unsichtbar bei 0/1, sichtbar ab 2, Text Einzahl/Mehrzahl, Sammelaktion ruft Funktion
B3 einblenden: nutzt die vorhandene Einblendung (einblendung.melden), Aktion ruft Rückruf und schließt, Fehler rot
B4 entscheiden: gefährlich -> Nein vorgewählt, Escape = Nein; sonst Ja vorgewählt; Rückgabe True nur für Ja
B5 formularzeile: pruefen() zeigt Fehler und setzt ungueltig, gültige Eingabe räumt beides wieder ab
B6 EditorRahmen: linke Seite klappt unter schmal_ab ein, von Hand gesetzt bleibt sie
B7 AuswahlDelegat: Editor ist Auswahlliste mit den Werten, Übernahme schreibt ins Modell

Aufruf: python tests/test_bausteine_u2.py
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "programm"))

from PySide6.QtCore import QEventLoop, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QStandardItem, QStandardItemModel  # noqa: E402
from PySide6.QtWidgets import (QApplication, QLabel, QLineEdit, QMessageBox, QStyleOptionViewItem,  # noqa: E402
                               QVBoxLayout, QWidget)

from rohrlaser import bausteine, design, einblendung, stil  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv[:1])


def warten(ms):
    schleife = QEventLoop()
    QTimer.singleShot(ms, schleife.quit)
    schleife.exec()


# B1
leiste = bausteine.aktionsleiste("Speichern", links=[bausteine.knopf("Neu")])
assert leiste.haupt is not None and leiste.haupt.objectName() == "primaer", leiste.haupt
assert leiste.haupt.text() == "Speichern"
assert leiste.weitere is None
leiste2 = bausteine.aktionsleiste(weitere=[("kopieren", "Kopieren", lambda: None)])
assert leiste2.haupt is None and "kopieren" in leiste2.weitere.aktionen
print("OK     B1 aktionsleiste mit einer Hauptaktion")

# B2
gerufen = []
sammel = bausteine.auswahlleiste([("Löschen", lambda: gerufen.append("l"))], "Position", "Positionen",
                                 aufheben=lambda: gerufen.append("a"))
fenster = QWidget()
QVBoxLayout(fenster).addWidget(sammel)
fenster.show()
sammel.setzen(1)
assert not sammel.isVisible()
sammel.setzen(3)
assert sammel.isVisible() and sammel.text.text() == "3 Positionen ausgewählt", sammel.text.text()
sammel.knoepfe["Löschen"].click()
assert gerufen == ["l"], gerufen
fenster.close()
print("OK     B2 auswahlleiste ab zwei Einträgen")

# B3
haupt = QWidget()
haupt.resize(900, 600)
stil.fenster_stil(haupt)
inhalt = QLineEdit(haupt)
haupt.show()
rueck = []
assert bausteine.einblenden(inhalt, "Position gelöscht", aktion=("Rückgängig", lambda: rueck.append(1))) is True
karte = haupt._einblendung
assert isinstance(karte, einblendung.Einblendung) and karte.isVisible(), "vorhandene Einblendung, kein zweiter Toast"
assert haupt.letzte_meldung == "Position gelöscht" and haupt.letzte_aktion[0] == "Rückgängig"
assert karte.geometry().right() <= haupt.width() and karte.geometry().bottom() <= haupt.height()
karte.knopf.click()
assert rueck == [1] and not karte.isVisible()
bausteine.einblenden(inhalt, "Nicht gespeichert", stufe="fehler")
assert design.ROT_FLAECHE in karte.styleSheet(), "Fehler rot"
assert bausteine.einblenden(None, "x") is False
haupt.close()
print("OK     B3 einblenden nutzt die vorhandene Einblendung mit Verlauf")

# B4
erlebt = []
_exec = QMessageBox.exec


def _exec_nein(box):
    erlebt.append((box.defaultButton().text(), box.escapeButton().text()))
    box.escapeButton().click()
    return 0


def _exec_standard(box):
    erlebt.append((box.defaultButton().text(), box.escapeButton().text()))
    box.defaultButton().click()
    return 0


try:
    QMessageBox.exec = _exec_nein
    assert bausteine.entscheiden(None, "Löschen?", "Position 3 löschen?", ja="Löschen", nein="Behalten",
                                 gefaehrlich=True) is False
    QMessageBox.exec = _exec_standard
    assert bausteine.entscheiden(None, "Löschen?", "…", ja="Löschen", nein="Behalten", gefaehrlich=True) is False
    assert bausteine.entscheiden(None, "Übernehmen?", "…", ja="Übernehmen", nein="Abbrechen") is True
finally:
    QMessageBox.exec = _exec
assert erlebt == [("Behalten", "Behalten"), ("Behalten", "Behalten"), ("Übernehmen", "Abbrechen")], erlebt
print("OK     B4 entscheiden: gefährlich = Nein vorgewählt")

# B5
feld = QLineEdit()
zeile = bausteine.formularzeile("Länge", feld, "mm", pruefen=lambda t: "" if t.strip().isdigit() else "Zahl eingeben")
fenster = QWidget()
QVBoxLayout(fenster).addWidget(zeile)
fenster.show()
assert zeile.einheit.text() == "mm" and zeile.einheit.isVisible() and not zeile.hilfe.isVisible()
feld.setText("abc")
assert zeile.pruefen() is False
assert zeile.fehler.isVisible() and zeile.fehler.text() == "Zahl eingeben" and feld.property("ungueltig") is True
feld.setText("120")
assert zeile.pruefen() is True
assert not zeile.fehler.isVisible() and feld.property("ungueltig") is False
fenster.close()
print("OK     B5 formularzeile prüft und meldet")

# B6
rahmen = bausteine.EditorRahmen(schmal_ab=1000)
rahmen.links.addWidget(QLabel("Ebenen"))
rahmen.rechts.addWidget(QLabel("Eigenschaften"))
rahmen.mitte_setzen(QLabel("Ansicht"))
rahmen.resize(1200, 700)
rahmen.show()
warten(20)
assert rahmen.links_rahmen.isVisible()
rahmen.resize(900, 700)
warten(20)
assert not rahmen.links_rahmen.isVisible() and rahmen.rechts_rahmen.isVisible()
rahmen.seite_zeigen("links", True)
rahmen.resize(800, 700)
warten(20)
assert rahmen.links_rahmen.isVisible(), "von Hand gezeigt bleibt gezeigt"
rahmen.close()
print("OK     B6 EditorRahmen klappt links unter schmal_ab ein")

# B7
modell = QStandardItemModel(1, 1)
modell.setItem(0, 0, QStandardItem("S235"))
delegat = bausteine.AuswahlDelegat.neu(None, ["S235", "S355", "1.4301"])
eltern = QWidget()
idx = modell.index(0, 0)
editor = delegat.createEditor(eltern, QStyleOptionViewItem(), idx)
assert [editor.itemText(i) for i in range(editor.count())] == ["S235", "S355", "1.4301"]
delegat.setEditorData(editor, idx)
assert editor.currentText() == "S235"
editor.setCurrentIndex(2)
delegat.setModelData(editor, modell, idx)
assert modell.data(idx, Qt.EditRole) == "1.4301"
print("OK     B7 AuswahlDelegat")

print("ALLE OK")
