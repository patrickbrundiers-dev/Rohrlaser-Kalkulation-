"""Fenster „Dubletten zusammenführen“ der Seite Material (Materialdatenbank-Ausbauplan 5.1): links die gefundenen
Gruppen gleicher Abmessungen bzw. Werkstoffe, rechts welcher Eintrag bleibt und die Vorschau, was das Zusammenführen
täte. Erst „Zusammenführen“ ändert etwas; jeder Lauf lässt sich unter Importhistorie zurücknehmen."""
from html import escape

from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QPushButton, QTextBrowser,
                               QVBoxLayout)

from . import bausteine
from . import material_dubletten as md

AKTION_TEXT = {"kopieren": "übernehmen", "bleibt": "bleibt beim behaltenen", "inaktiv": "Materialstamm inaktiv",
               "erp": "ERP-Zuordnung", "archivieren": "archivieren"}


class DublettenDialog(QDialog):
    def __init__(self, seite, eltern=None):
        super().__init__(eltern or seite)
        self.seite, self.db = seite, seite.db
        self.gruppen, self.ergebnis = [], None
        self.setWindowTitle("Dubletten im Materialstamm")
        self.setProperty("groesse", "gross")
        self.resize(1000, 600)
        lay = QVBoxLayout(self)
        kopf = QLabel("Gleiche Abmessungen oder Werkstoffe unter verschiedenen Bezeichnungen (z. B. nach einem "
                      "ERP-Import). Beim Zusammenführen bekommt der behaltene Eintrag fehlende Preise, Lieferlängen und "
                      "Lieferantenpreise; die Dublette wird archiviert. Bestehende Angebote rechnen unverändert weiter.")
        kopf.setWordWrap(True)
        lay.addWidget(kopf)
        mitte = QHBoxLayout()
        self.liste = QListWidget()
        self.liste.currentRowChanged.connect(lambda _r: self._gruppe_gewaehlt())
        mitte.addWidget(self.liste, 2)
        rechts = QVBoxLayout()
        zeile = QHBoxLayout()
        zeile.addWidget(QLabel("Behalten:"))
        self.behalten = QComboBox()
        self.behalten.currentTextChanged.connect(lambda _t: self._vorschau())
        zeile.addWidget(self.behalten, 1)
        rechts.addLayout(zeile)
        self.vorschau = QTextBrowser()
        rechts.addWidget(self.vorschau, 1)
        mitte.addLayout(rechts, 3)
        lay.addLayout(mitte, 1)
        self.leer = QLabel("Keine Dubletten gefunden.")
        lay.addWidget(self.leer)
        unten = QHBoxLayout()
        self.knopf = QPushButton("Zusammenführen")
        self.knopf.setObjectName("primaer")
        self.knopf.clicked.connect(lambda: self.zusammenfuehren())
        unten.addWidget(self.knopf)
        unten.addStretch(1)
        zu = QPushButton("Schließen")
        zu.clicked.connect(self.reject)
        unten.addWidget(zu)
        lay.addLayout(unten)
        self.laden()

    def laden(self):
        self.gruppen = md.finden(self.db)
        self.liste.clear()
        for g in self.gruppen:
            self.liste.addItem(f"{g['titel']}: " + " = ".join(g["eintraege"]))
        self.leer.setVisible(not self.gruppen)
        if self.gruppen:
            self.liste.setCurrentRow(0)
        else:
            self.behalten.clear()
            self.vorschau.clear()
        self.knopf.setEnabled(bool(self.gruppen) and not getattr(self.db, "nur_lesen", False))

    def gruppe(self):
        r = self.liste.currentRow()
        return self.gruppen[r] if 0 <= r < len(self.gruppen) else None

    def _gruppe_gewaehlt(self):
        g = self.gruppe()
        self.behalten.blockSignals(True)
        self.behalten.clear()
        if g:
            self.behalten.addItems(g["eintraege"])
        self.behalten.blockSignals(False)
        self._vorschau()

    def plan(self):
        g = self.gruppe()
        if not g or not self.behalten.currentText():
            return None
        b = self.behalten.currentText()
        return md.planen(self.db, g["tabelle"], b, [x for x in g["eintraege"] if x != b])

    def _vorschau(self):
        g, plan = self.gruppe(), self.plan()
        if plan is None:
            self.vorschau.clear()
            return
        teile = [f"<b>{escape(self.behalten.currentText())}</b> bleibt."]
        if g["unterschiede"]:
            teile.append("<b>Unterschiedliche Rechenwerte:</b><br>" + "<br>".join(escape(u) for u in g["unterschiede"]))
        teile.append("<br>".join(f"• {escape(AKTION_TEXT.get(p['aktion'], p['aktion']))}: {escape(p['text'])}"
                                 for p in plan))
        self.vorschau.setHtml("<p>" + "</p><p>".join(teile) + "</p>")

    def zusammenfuehren(self, frage=True):
        g = self.gruppe()
        if g is None or not self.seite.darf("preise", "materialstamm", "profile"):
            return None
        b = self.behalten.currentText()
        weg = [x for x in g["eintraege"] if x != b]
        if frage and not getattr(self.seite.f, "stumm", False):
            if not bausteine.entscheiden(self, "Dubletten zusammenführen", f"{', '.join(weg)} in {b} zusammenführen? "
                                         "Rückgängig unter Material › Importhistorie.", ja="Zusammenführen",
                                         nein="Abbrechen"):
                return None
        self.ergebnis = md.zusammenfuehren(self.db, g["tabelle"], b, weg)
        f = self.seite.window()
        if hasattr(f, "alles_neu_laden"):
            f.alles_neu_laden()
        self.seite.neu_laden(erzwingen=True)
        self.seite.f.meldung(f"Dubletten {', '.join(weg)} in {b} zusammengeführt: {md.text(self.ergebnis)}")
        self.laden()
        return self.ergebnis
