"""Detailbereich rechts im STEP-Prüfdialog (STEP-Import-Dialog modernisieren, Paket S4).

Reiter 3D · Details · Merkmale · Herkunft: alles zum gewählten Teil an einer Stelle statt nur im Tooltip oder im
kleinen Infotext unter der 3D-Ansicht. Der Reiter 3D ist die bisherige Ansicht3DMitKnoepfen (unverändert, auch ihr
Infotext); Details nutzt bausteine.DetailPanel (Kopf mit Status-Chips und Teil-Aktionen, Karten Maße und Hinweise).
Der Dialog liefert die Inhalte (teil_zeigen), dieses Modul baut nur die Oberfläche.
"""
from PySide6.QtWidgets import QLabel, QScrollArea, QFrame, QTabWidget, QVBoxLayout, QWidget

from . import bausteine

REITER = ("3D", "Details", "Merkmale", "Herkunft")
AMPEL_CHIP = {"gruen": ("sicher erkannt", "ok"), "gelb": ("prüfen", "warnung"), "rot": ("nicht übernehmbar", "fehler")}


def _textseite():
    """Rollbarer Rich-Text (Merkmale, Herkunft); Ergebnis (Widget, QLabel)."""
    rolle = QScrollArea()
    rolle.setWidgetResizable(True)
    rolle.setFrameShape(QFrame.NoFrame)
    innen = QWidget()
    v = QVBoxLayout(innen)
    text = QLabel()
    text.setWordWrap(True)
    text.setTextFormat(text.textFormat().RichText)
    text.setOpenExternalLinks(False)
    text.setTextInteractionFlags(text.textInteractionFlags().TextSelectableByMouse)
    v.addWidget(text)
    v.addStretch(1)
    rolle.setWidget(innen)
    return rolle, text


def _zeilen_html(zeilen):
    return "<br>".join(z for z in zeilen if z)


class DetailBereich(QTabWidget):
    """Reiter 3D (ansicht), Details, Merkmale, Herkunft des gewählten Teils."""

    LEER = "Links ein Teil wählen: Maße, Hinweise und Aktionen erscheinen hier."

    def __init__(self, ansicht, parent=None):
        super().__init__(parent)
        self.setObjectName("step_detail")
        self.setDocumentMode(True)
        self.ansicht = ansicht
        self.addTab(ansicht, REITER[0])
        self.panel = bausteine.DetailPanel(self.LEER)
        self.addTab(self.panel, REITER[1])
        seite, self.merkmale = _textseite()
        self.addTab(seite, REITER[2])
        seite, self.herkunft = _textseite()
        self.addTab(seite, REITER[3])
        self.masse = self.hinweise = None
        self.leeren()

    def leeren(self, text=None):
        """Keine einzelne Zeile gewählt (Gruppe, Baugruppe): Details leer, Merkmale/Herkunft mit Erklärung."""
        self.panel.leeren(text or self.LEER)
        self.masse = self.hinweise = None
        self.merkmale.setText(text or self.LEER)
        self.herkunft.setText(text or self.LEER)
        for i in (2, 3):
            self.setTabEnabled(i, False)

    def teil_zeigen(self, titel, ampel=None, art="", masse=(), hinweise=(), merkmale="", herkunft=(), aktionen=()):
        """Ein Teil: Kopf (Titel, Chips Erkennung und Art, Aktionen), Karten Maße und Hinweise, Reiter Merkmale und
        Herkunft (HTML bzw. Zeilen)."""
        chips = []
        if ampel in AMPEL_CHIP:
            chips.append(AMPEL_CHIP[ampel])
        if art:
            chips.append((art, "neutral"))
        self.panel.inhalt_leeren()
        self.panel.kopf_setzen(titel, chips, aktionen)
        k = self.panel.karte("Maße")
        self.masse = QLabel(_zeilen_html(masse) or "–")
        self.masse.setWordWrap(True)
        k.inhalt.addWidget(self.masse)
        k = self.panel.karte("Hinweise")
        self.hinweise = QLabel(_zeilen_html(hinweise) or "keine")
        self.hinweise.setWordWrap(True)
        k.inhalt.addWidget(self.hinweise)
        self.merkmale.setText(merkmale or "Keine Merkmale gemessen.")
        self.herkunft.setText(_zeilen_html(herkunft) or "Keine Angaben.")
        for i in (2, 3):
            self.setTabEnabled(i, True)

    def reiter(self, name):
        """Reiter nach Namen wählen (3D, Details, Merkmale, Herkunft)."""
        self.setCurrentIndex(REITER.index(name))
