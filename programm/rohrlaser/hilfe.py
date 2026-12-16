"""Hilfetexte über Tabellen und Seiten: kurz oder als Tooltip (Einstellung 'ansicht_hilfe').

aufklappbar (Vorgabe): nur der erste Satz steht da, 'mehr' (mit i-Symbol) zeigt den ganzen Text. Ob ein Hinweis offen
ist, merkt sich das Programm je Seite (Einstellung 'ansicht_hilfe_offen', über alle Angebote und Neustarts).
nur Tooltip: statt des Textes steht nur 'Hilfe' (mit i-Symbol), der ganze Text erscheint beim Zeigen mit der Maus
und beim Klick auf 'Hilfe' (umgebrochen, volle Höhe: stil.tipps_einrichten).

Das i-Symbol ist gezeichnet statt des Zeichens ⓘ: Schriften ohne dieses Zeichen (z. B. Liberation Sans der
Bildschirmfotos) zeigten ein leeres Kästchen (Design-Prüfung 28.10.2026).
"""
import re
import sqlite3
import weakref

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

HILFE_EINSTELLUNG = "ansicht_hilfe"
OFFEN_EINSTELLUNG = "ansicht_hilfe_offen"     # {Schlüssel: True} der aufgeklappten Hinweise
HILFE_ARTEN = ("aufklappbar", "nur Tooltip")
from . import design
from . import stil  # noqa: E402
from .stil import TEXT_GRAU as GRAU  # noqa: E402

SYMBOL_GROESSE = 12
_symbole = {}           # (Farbe, Größe) -> QIcon


def info_symbol(groesse=SYMBOL_GROESSE):
    """Kreis mit i in der Linkfarbe des aktuellen Themes (wie der Knopftext), doppelte Auflösung für 200 %."""
    from PySide6.QtGui import QIcon, QPainter, QPen, QPixmap
    farbe = stil.farbe(stil.AKZENT)
    schluessel = (farbe.name(), groesse)
    if schluessel not in _symbole:
        bild = QPixmap(groesse * 2, groesse * 2)
        bild.fill(Qt.transparent)
        bild.setDevicePixelRatio(2)
        p = QPainter(bild)
        p.setRenderHint(QPainter.Antialiasing)
        g = float(groesse)
        p.setPen(QPen(farbe, 1.1))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(0.75, 0.75, g - 1.5, g - 1.5))
        p.setPen(QPen(farbe, max(1.4, g / 8), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(g / 2, g * .46), QPointF(g / 2, g * .73))
        p.drawPoint(QPointF(g / 2, g * .28))
        p.end()
        _symbole[schluessel] = QIcon(bild)
    return _symbole[schluessel]
# Satzende: Punkt/Doppelpunkt nach mindestens zwei Buchstaben oder Ziffern, danach ein Großbuchstabe;
# Abkürzungen wie 'bzw.', 'z. B.', 'inkl.' beenden keinen Satz
_SATZENDE = re.compile(r"(?<=[\wäöüß)\]]{2})[.!]\s+(?=[A-ZÄÖÜ0-9'„])")
_ABKUERZUNGEN = ("bzw", "inkl", "ggf", "evtl", "usw", "ca", "Nr", "zzgl", "max", "min", "vgl", "Stk")

_alle = weakref.WeakSet()
_standard = {"db": None}           # Datenbank des Hauptfensters (einrichten), wenn ein Hinweis keine eigene bekommt


def einrichten(db):
    _standard["db"] = db


def kurztext(text):
    """Erster Satz des Hinweises (ohne Abkürzungen als Satzende); ganzer Text, wenn es nur ein Satz ist."""
    text = " ".join((text or "").split())
    for m in _SATZENDE.finditer(text):
        wort = re.findall(r"[\wäöüß]+$", text[:m.start()])
        if wort and wort[0] in _ABKUERZUNGEN:
            continue
        return text[:m.start() + 1]
    return text


def _einstellung(db, name):
    """Einstellung lesen; ohne oder mit schon geschlossener Datenbank (z. B. Dialog nach dem Schließen): None."""
    try:
        return db.einstellung(name) if db is not None else None
    except sqlite3.Error:
        return None


def art(db):
    a = _einstellung(db, HILFE_EINSTELLUNG)
    return "nur Tooltip" if a == "nur Tooltip" else "aufklappbar"


def alle_aktualisieren():
    """Nach dem Ändern der Einstellung alle sichtbaren Hinweise neu darstellen."""
    for h in list(_alle):
        h.aktualisieren()


class _HinweisText(QLabel):
    """Text des Hinweises. Eingeklappt (eine Zeile ohne Umbruch) endet er bei Platzmangel mit „…“ statt mitten im
    Wort abgeschnitten (Verbesserungsplan 06.11.2026, E1); der Tooltip zeigt dann den ganzen Hinweis. text() und
    sizeHint() gelten immer für den ganzen Text."""
    gekuerzt_mit_tooltip = True

    def __init__(self):
        super().__init__()
        self._voll = ""

    def setText(self, text):
        self._voll = text or ""
        self._kuerzen()

    def text(self):
        return self._voll

    def setWordWrap(self, an):
        super().setWordWrap(an)
        self._kuerzen()

    def sizeHint(self):
        g = super().sizeHint()
        if self.wordWrap():
            return g
        m = self.contentsMargins()
        return QSize(self.fontMetrics().horizontalAdvance(self._voll) + m.left() + m.right() + 4, g.height())

    def resizeEvent(self, ereignis):
        super().resizeEvent(ereignis)
        self._kuerzen()

    def _kuerzen(self):
        t = self._voll
        if not self.wordWrap():
            breite = self.contentsRect().width() - 2
            if breite > 0:
                t = self.fontMetrics().elidedText(self._voll, Qt.ElideRight, breite)
        if QLabel.text(self) != t:
            QLabel.setText(self, t)


class Hinweis(QWidget):
    """Hilfetext einer Seite; schluessel: unter diesem Namen wird 'aufgeklappt' gemerkt (leer = nicht gemerkt)."""

    def __init__(self, text, db=None, schluessel=None, parent=None):
        super().__init__(parent)
        self.db, self.schluessel = db if db is not None else _standard["db"], schluessel
        self.label = _HinweisText()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.PlainText)
        self.label.setStyleSheet(f"color: {GRAU};")
        self.knopf = QToolButton()
        self.knopf.setAutoRaise(True)
        self.knopf.setCursor(Qt.PointingHandCursor)
        self.knopf.setStyleSheet(f"QToolButton {{ color: {design.AKZENT}; border: none; padding: 0 2px; }}")
        self.knopf.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.knopf.setIconSize(QSize(SYMBOL_GROESSE, SYMBOL_GROESSE))
        self.knopf.clicked.connect(self._geklickt)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(self.label)
        lay.addWidget(self.knopf, 0, Qt.AlignTop)
        lay.addStretch(0)
        self.offen = False
        self.setText(text)
        _alle.add(self)

    def setText(self, text):
        self.text = " ".join((text or "").split())
        self.kurz = kurztext(self.text)
        self.aktualisieren()

    def _gemerkt(self):
        if self.db is None or not self.schluessel:
            return self.offen
        return bool((_einstellung(self.db, OFFEN_EINSTELLUNG) or {}).get(self.schluessel))

    def aktualisieren(self):
        self.tooltip = art(self.db) == "nur Tooltip"
        self.offen = self._gemerkt()
        self._zeigen()

    def _geklickt(self):
        """Klick auf den Knopf: aufklappbar 'mehr'/'weniger'; im Modus 'nur Tooltip' zeigt 'Hilfe' den ganzen Text
        sofort (bis 0.9.549 tat der Klick dort nichts, Supportpaket 27.11.2026)."""
        if self.tooltip:
            self.tipp_zeigen()
        else:
            self.aufklappen(not self.offen, merken=True)

    def tipp_zeigen(self):
        from PySide6.QtCore import QPoint, QRect
        from PySide6.QtWidgets import QToolTip
        k = self.knopf
        QToolTip.showText(k.mapToGlobal(QPoint(0, k.height() + 2)), self.text, k, QRect(), 30000)

    def aufklappen(self, offen, merken=False):
        self.offen = bool(offen)
        if merken and self.db is not None and self.schluessel:
            alle = dict(self.db.einstellung(OFFEN_EINSTELLUNG) or {})
            if offen:
                alle[self.schluessel] = True
            else:
                alle.pop(self.schluessel, None)
            self.db.einstellung_setzen(OFFEN_EINSTELLUNG, alle)
        self._zeigen()

    def _zeigen(self):
        if not self.text:
            self.hide()
        elif self.isHidden() and self.parentWidget() is not None:     # nie als eigenes Fenster zeigen
            self.show()
        lang = self.kurz != self.text
        self.knopf.setIcon(info_symbol())          # je Aufruf: folgt einem Themewechsel
        if self.tooltip:
            self.label.setVisible(False)
            self.knopf.setText("Hilfe")
            self.knopf.setToolTip(self.text)
            self.knopf.setVisible(True)
            self.layout().setAlignment(self.knopf, Qt.AlignLeft)
            self.layout().setStretch(0, 0)
            self.layout().setStretch(2, 1)
            return
        self.label.setVisible(True)
        self.layout().setAlignment(self.knopf, Qt.AlignTop)
        ganz = self.offen or not lang
        # eingeklappt: eine Zeile direkt mit 'mehr' dahinter, bei Platzmangel abgeschnitten (Tooltip zeigt alles);
        # aufgeklappt: Umbruch über die ganze Breite
        self.label.setWordWrap(ganz)
        self.label.setMinimumWidth(0 if ganz else 1)
        lay = self.layout()
        lay.setStretch(0, 1 if ganz else 0)
        lay.setStretch(2, 0 if ganz else 1)
        self.label.setText(self.text if ganz else self.kurz)
        self.label.setToolTip("" if ganz else self.text)
        self.knopf.setVisible(lang)
        self.knopf.setText("weniger" if self.offen else "mehr")
        self.knopf.setToolTip("Hilfetext einklappen" if self.offen else "Ganzen Hilfetext zeigen")
