"""Galerie der Bausteine (UI-Masterplan P2): baut eine Beispielseite aus allen Bausteinen und fotografiert sie.

Aufruf: QT_QPA_PLATFORM=offscreen python werkzeuge/bausteine_galerie.py ZIELORDNER [Thema ...]
Ergebnis: ZIELORDNER/galerie_<Thema>.png (Vorgabe Hell und Dunkel). Keine Datenbank nötig.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QLabel, QLineEdit, QTableWidget,  # noqa: E402
                               QTableWidgetItem, QVBoxLayout, QWidget)

from rohrlaser import bausteine as bs, stil  # noqa: E402


def seite():
    w = QWidget()
    w.resize(1600, 900)
    lay = QVBoxLayout(w)
    lay.addWidget(bs.seitenkopf("Aufträge", "Beispiel der neuen Bausteine", [bs.knopf("Neuer Auftrag", haupt=True)]))
    f = bs.statusfilter([("offen", "Offen"), ("av", "Arbeitsvorbereitung"), ("fertigung", "In Fertigung"),
                         ("versand", "Versand"), ("alle", "Alle")])
    for s, n in (("offen", 4), ("av", 2), ("fertigung", 7), ("versand", 1), ("alle", 14)):
        f.zahl(s, n)
    lay.addWidget(f)
    t = bs.moderne_tabelle(QTableWidget(6, 4))
    t.setHorizontalHeaderLabels(["Auftrag", "Kunde", "Termin", "Status"])
    for i, z in enumerate([("A-2026-118", "Muster GmbH", "18.12.", "AV"), ("A-2026-119", "Stahlbau Nord", "19.12.", "Fertigung"),
                           ("A-2026-120", "Agrar Technik", "22.12.", "Offen")]):
        for j, x in enumerate(z):
            t.setItem(i, j, QTableWidgetItem(x))
    t.selectRow(0)
    d = bs.DetailPanel()
    d.kopf_setzen("A-2026-118 · Muster GmbH", [("Termin 18.12.", "neutral"), ("Material fehlt", "warnung")],
                  [bs.knopf("Öffnen", haupt=True), bs.aktionsmenue([("druck", "Drucken", None), ("storno", "Stornieren …", None, True)])])
    d.abschnitt(bs.vorgangskette([("Anfrage 2026-311", lambda: None), ("Angebot 2026-00412", lambda: None),
                                  ("A-2026-118", None)]))
    d.abschnitt(bs.ergebniskarte("Preis je Teil", [("Material", "10,86 €"), ("Laser + Rüsten", "2,30 €"),
                                                   ("Zusatzarbeiten", "1,05 €")], ("Verkauf", "16,23 €")))
    d.abschnitt(bs.eingabegruppe("Versand", [("art", "Versandart", QComboBox(), ""),
                                             ("plz", "Empfänger-PLZ", QLineEdit("49401"), "fünfstellig")]))
    d.abschnitt(bs.aufklappbereich("Rechenweg", offen=True, inhalt=QLabel("Stangen 3 × 6.000 mm, Verschnitt 4,1 %")))
    d.abschnitt(bs.zustand("fehler", "PDF konnte nicht erzeugt werden.", "Erneut versuchen", lambda: None))
    lm = bs.ListeMitDetail(t, d)
    lay.addWidget(lm, 1)
    unten = QHBoxLayout()
    unten.addWidget(bs.zustand("laden", "Lade Auftragsdaten …"))
    lay.addLayout(unten)
    return w


def main(ziel, themen):
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    Path(ziel).mkdir(parents=True, exist_ok=True)
    for thema in themen:
        stil.anwenden(app, thema)
        w = seite()
        w.setStyleSheet(stil.stylesheet(thema))   # wie fenster_stil am Hauptfenster
        w.show()
        for _ in range(5):
            app.processEvents()
        bild = Path(ziel) / f"galerie_{thema.replace(' ', '_')}.png"
        w.grab().save(str(bild))
        print(bild)
        w.close()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "galerie", sys.argv[2:] or ["Hell", "Dunkel"])
