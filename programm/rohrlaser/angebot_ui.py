"""Seiten im Angebot im Designsystem „Klar“, wie Stangenbild und Nesting-Arbeitsplatz (Einheitliches UI, Entwurf
30.11.2026): Kennzahlleiste oben, Hinweise als Hinweisband, Tabellen ohne Zeilennummern, Kopf linksbündig, ohne
Gitter. Nur Oberfläche: alle Zahlen kommen unverändert aus der Rechnung der jeweiligen Seite."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QBoxLayout, QTableView

from . import bausteine

ZEILENKOPF = "zeilenkopf"       # Property: Tabelle braucht ihren Zeilenkopf (▾/▸ Gruppen, Zeilen ziehen)


def tabelle(v):
    """Tabelle im Angebot einheitlich: ohne Zeilennummern, Kopf linksbündig (mit Umbruch), ohne Gitter."""
    if not v.property(ZEILENKOPF):
        v.verticalHeader().setVisible(False)
    v.setShowGrid(False)
    kopf = v.horizontalHeader()
    umbruch = kopf.defaultAlignment() & Qt.TextWordWrap      # Umbruch nur, wo der Kopf dafür hoch genug ist
    kopf.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter | umbruch)
    kopf.setHighlightSections(False)
    v.setProperty("angebot_einheitlich", True)
    return v


def tabellen(wurzel):
    """Alle Tabellen unter wurzel (die Stangentabellen haben ihre Gestaltung schon)."""
    for v in wurzel.findChildren(QTableView):
        if not v.property("einheitlich"):
            tabelle(v)


def _suchen(lay, w):
    for i in range(lay.count()):
        it = lay.itemAt(i)
        if it.widget() is w:
            return lay, i
        if it.layout() is not None:
            treffer = _suchen(it.layout(), w)
            if treffer:
                return treffer
    return None


def als_hinweis(label, stufe="info"):
    """Vorhandenes QLabel an seiner Stelle in ein Hinweisband setzen; das Label bleibt dasselbe Objekt (setText wie
    bisher). Ergebnis: das Band."""
    from PySide6.QtWidgets import QSizePolicy
    eltern = label.parentWidget()
    ort = _suchen(eltern.layout(), label) if eltern is not None and eltern.layout() is not None else None
    dehnung = ort[0].stretch(ort[1]) if ort and isinstance(ort[0], QBoxLayout) else 0
    band = bausteine.hinweisband("", stufe)
    alt = band.text
    band.layout().replaceWidget(alt, label)
    alt.deleteLater()
    band.text = label
    label.setWordWrap(True)
    if ort and isinstance(ort[0], QBoxLayout):
        lay, i = ort
        lay.insertWidget(i, band, dehnung)
    band.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
    return band


def leiste(eintraege, rechts=()):
    """Kennzahlleiste mit Platzhaltern; eintraege = [(Schlüssel, Titel)]."""
    return bausteine.kennzahlleiste([(k, t, "–") for k, t in eintraege], rechts)


def leiste_setzen(l, werte):
    for k, w in werte.items():
        if k in l.werte:
            l.werte[k].setText(w)


def abschnitt(titel, text=""):
    """Abschnittstitel wie im Stangen-Detail, Erklärung klein und grau darunter."""
    from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 4, 0, 0)
    lay.setSpacing(0)
    t = QLabel(titel)
    t.setObjectName("abschnitt")
    lay.addWidget(t)
    if text:
        n = QLabel(text)
        n.setObjectName("nebentext")
        n.setWordWrap(True)
        lay.addWidget(n)
    return w
