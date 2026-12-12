"""Bausteine für die modernen Ansichten des Nesting-Arbeitsplatzes (Plan „Nesting-Ansichten moderner gestalten“,
Patrick 24.11.2026, Pakete M1/M5/M6): Werkzeugknöpfe mit Symbol, Segmentschalter der Ansichten, Stangenliste mit
Infokarten für Stange und Teil (die Stangenliste ist seit 30.11.2026 stangen_ui.StangenTabelle). Nur Oberfläche: alle Werte kommen aus dem Nesting-Ergebnis."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QFrame, QLabel, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from . import design, stil



def symbol(name, px=18):
    from .werkzeugleiste_qt import icon
    return icon(name, px)


def knopf(text, name=None, tipp="", umschalten=False, nur_symbol=False):
    """QToolButton im Stil der Werkzeugleiste: Symbol + Kurzname (oder nur Symbol), Tooltip, optional umschaltbar."""
    b = QToolButton()
    b.setText(text)
    if name:
        b.setIcon(symbol(name))
        b.setIconSize(QSize(18, 18))
    b.setToolButtonStyle(Qt.ToolButtonIconOnly if nur_symbol and name else
                         Qt.ToolButtonTextBesideIcon if name else Qt.ToolButtonTextOnly)
    b.setToolTip(tipp or text)
    b.setCheckable(umschalten)
    b.setAutoRaise(True)
    b.setObjectName("nestwz")
    return b


def leisten_stil():
    """Stylesheet: Werkzeugknöpfe flach, gewählt mit Akzentfläche; Segmentschalter als zusammenhängende Gruppe."""
    akzent, flaeche, linie = stil.umsetzen(design.AKZENT), stil.umsetzen(design.BLAU_FLAECHE), stil.umsetzen(design.LINIE)
    return (f"QToolButton#nestwz {{ padding: 3px 7px; border: 1px solid transparent; border-radius: 4px; }}"
            f"QToolButton#nestwz:hover {{ border-color: {linie}; }}"
            f"QToolButton#nestwz:checked {{ background: {flaeche}; border-color: {akzent}; color: {akzent}; }}"
            f"QFrame#segment {{ border: 1px solid {linie}; border-radius: 6px; }}"
            f"QFrame#segment QToolButton#nestwz {{ border-radius: 5px; margin: 1px; }}")


def segment(knoepfe):
    """Knöpfe in einem gemeinsamen Rahmen (Segmentschalter)."""
    from PySide6.QtWidgets import QHBoxLayout
    f = QFrame()
    f.setObjectName("segment")
    lay = QHBoxLayout(f)
    lay.setContentsMargins(1, 1, 1, 1)
    lay.setSpacing(0)
    for b in knoepfe:
        lay.addWidget(b)
    return f


# ------------------------------------------------------------------ M5 Infokarten
class InfoKarte(QFrame):
    """Karte mit Titel, Zeilen (Bezeichnung, Wert) und optional einem Anteilsbalken (z. B. Ausnutzung)."""

    def __init__(self, titel):
        super().__init__()
        self.setObjectName("karte")
        self.setFrameShape(QFrame.StyledPanel)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(10, 8, 10, 8)
        self.lay.setSpacing(4)
        self.titel = QLabel(titel)
        self.titel.setObjectName("kartentitel")        # Designsystem: fett, Akzentfarbe
        self.lay.addWidget(self.titel)
        self.balken = AnteilBalken()
        self.lay.addWidget(self.balken)
        self.inhalt = QLabel("")         # eine Tabelle als Rich-Text: bricht sauber um, Höhe passt immer
        self.inhalt.setTextFormat(Qt.RichText)
        self.inhalt.setWordWrap(True)
        self.inhalt.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.inhalt.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
        self.lay.addWidget(self.inhalt)
        self._zeilen = []
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

    def setzen(self, titel, zeilen, anteil=None, anteil_text=""):
        from html import escape
        self.titel.setText(titel)
        self.balken.setzen(anteil, anteil_text)
        self._zeilen = [(str(a), str(b)) for a, b in zeilen]
        grau = stil.umsetzen(stil.TEXT_GRAU)
        self.inhalt.setText("<table cellspacing='0' cellpadding='1'>" + "".join(
            f"<tr><td style='color:{grau}; padding-right:10px' valign='top'>{escape(a)}</td><td>{escape(b)}</td></tr>"
            for a, b in self._zeilen) + "</table>")

    def text(self):
        return " ".join([self.titel.text()] + [f"{a} {b}" for a, b in self._zeilen])


class AnteilBalken(QWidget):
    def __init__(self):
        super().__init__()
        self.anteil, self.text = None, ""
        self.setFixedHeight(16)
        self.setVisible(False)

    def setzen(self, anteil, text=""):
        self.anteil, self.text = anteil, text
        self.setVisible(anteil is not None)
        self.update()

    def paintEvent(self, _):
        if self.anteil is None:
            return
        p = QPainter(self)
        r = QRectF(0, 3, self.width() - 1, 10)
        p.fillRect(r, stil.farbe(design.LINIE))
        a = max(0.0, min(1.0, self.anteil))
        p.fillRect(QRectF(r.left(), r.top(), r.width() * a, r.height()),
                   stil.farbe(design.GRUEN if a >= 0.85 else "#B7791F" if a >= 0.6 else design.ROT))
        p.end()
