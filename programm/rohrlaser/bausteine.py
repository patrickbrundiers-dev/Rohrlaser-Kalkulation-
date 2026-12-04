"""Bausteine des Designsystems „Klar“ (UI/UX Next Level, Freigabe Patrick 26.11.2026, Variante A).

Neue und überarbeitete Oberflächen setzen sich aus diesen Bausteinen zusammen, statt eigene Farben, Rahmen und
Abstände zu setzen. Das Aussehen kommt allein aus dem Stylesheet (stil.py) über die Objektnamen; die Werte stehen in
design.py. Dadurch passen spätere Erweiterungen automatisch zum Gesamtbild, und Hell, Dunkel und Hoher Kontrast
gelten ohne Zutun.

- seitenkopf(titel, untertitel, aktionen): Titel und Untertitel links, Aktionen rechts (Hauptknopf zuletzt)
- karte(titel): Karte mit Titelzeile; Inhalt in karte.inhalt (QVBoxLayout)
- kennzahl(titel, wert, unter, hervor): Kennzahl-Kachel, hervor = Akzentfläche (z. B. Verkaufspreis)
- chip(text, stufe): Status-Chip ok / warnung / fehler / info / neutral, immer mit Zeichen (✓ ! ✕ i)
- hinweisband(text, stufe, knopf): Hinweis über die volle Breite mit optionalem Knopf
- knopf(text, haupt, symbol): Knopf; haupt = Hauptknopf der Seite (höchstens einer je Seite)
"""
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLayout, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from . import design

STUFEN = tuple(design.CHIPS)


def _stufe(stufe):
    return stufe if stufe in design.CHIPS else "neutral"


def knopf(text, haupt=False, symbol=None, klick=None):
    """QPushButton im Stil des Designsystems; haupt=True setzt den Hauptknopf (Akzentfläche)."""
    k = QPushButton(text)
    if haupt:
        k.setObjectName("primaer")
    if symbol is not None:
        k.setIcon(symbol)
    if klick is not None:
        k.clicked.connect(klick)
    return k


class FlussLayout(QLayout):
    """Layout, das seine Widgets nebeneinander setzt und bei zu wenig Breite in die nächste Zeile umbricht (z. B.
    Chips im Kopf einer Anfrage, A-2026-004 Paket 7: nichts abgeschnitten, Seite bleibt schmal)."""

    def __init__(self, parent=None, abstand=6):
        super().__init__(parent)
        self._teile = []
        self._abstand = abstand
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._teile.append(item)

    def count(self):
        return len(self._teile)

    def itemAt(self, i):
        return self._teile[i] if 0 <= i < len(self._teile) else None

    def takeAt(self, i):
        return self._teile.pop(i) if 0 <= i < len(self._teile) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, breite):
        return self._legen(QRect(0, 0, breite, 0), nur_messen=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._legen(rect, nur_messen=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        groesse = QSize()
        for item in self._teile:
            groesse = groesse.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return groesse + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _legen(self, rect, nur_messen):
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, zeile = r.x(), r.y(), 0
        for item in self._teile:
            w = item.widget()
            if w is not None and w.isHidden():
                continue
            g = item.sizeHint()
            if x + g.width() > r.right() + 1 and zeile > 0:
                x, y, zeile = r.x(), y + zeile + self._abstand, 0
            if not nur_messen:
                item.setGeometry(QRect(QPoint(x, y), g))
            x += g.width() + self._abstand
            zeile = max(zeile, g.height())
        return y + zeile - rect.y() + m.bottom()


def chip(text, stufe="neutral", zeichen=True):
    """Status-Chip. Das Zeichen der Stufe (✓ ! ✕ i) steht vor dem Text, damit der Status nie nur an der Farbe hängt.
    stufe unbekannt = neutral. Ergebnis: QLabel mit Objektname chip_<stufe>."""
    stufe = _stufe(stufe)
    z = design.CHIPS[stufe][2]
    label = QLabel(f"{z} {text}".strip() if zeichen and z and not str(text).startswith(z) else str(text))
    label.setObjectName("chip_" + stufe)
    label.setProperty("stufe", stufe)
    label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return label


def chip_setzen(label, text, stufe="neutral", zeichen=True):
    """Text und Stufe eines vorhandenen Chips ändern (Objektname wechselt, Stylesheet greift neu)."""
    neu = chip(text, stufe, zeichen)
    label.setText(neu.text())
    label.setObjectName(neu.objectName())
    label.setProperty("stufe", neu.property("stufe"))
    neu.deleteLater()
    label.style().unpolish(label)
    label.style().polish(label)
    return label


def seitenkopf(titel, untertitel="", aktionen=()):
    """Kopf einer Seite: Titel (groß) und Untertitel links, Aktionen rechts. Ergebnis: QFrame mit .titel, .untertitel
    und .aktionen (QHBoxLayout, weitere Knöpfe mit addWidget)."""
    rahmen = QFrame()
    rahmen.setObjectName("seitenkopf")
    zeile = QHBoxLayout(rahmen)
    zeile.setContentsMargins(0, 0, 0, design.ABSTAND_KLEIN)
    zeile.setSpacing(design.ABSTAND)
    links = QVBoxLayout()
    links.setSpacing(2)
    rahmen.titel = QLabel(titel)
    rahmen.titel.setObjectName("seitentitel")
    rahmen.untertitel = QLabel(untertitel)
    rahmen.untertitel.setObjectName("nebentext")
    if not untertitel:  # nur ausblenden (geister.py)
        rahmen.untertitel.hide()
    rahmen.untertitel.setWordWrap(True)
    links.addWidget(rahmen.titel)
    links.addWidget(rahmen.untertitel)
    zeile.addLayout(links, 1)
    rahmen.aktionen = QHBoxLayout()
    rahmen.aktionen.setSpacing(design.ABSTAND_KLEIN)
    for a in aktionen:
        rahmen.aktionen.addWidget(a)
    zeile.addLayout(rahmen.aktionen)
    return rahmen


def karte(titel="", rechts=()):
    """Karte mit optionaler Titelzeile (Titel links, Widgets rechts). Inhalt in karte.inhalt (QVBoxLayout)."""
    rahmen = QFrame()
    rahmen.setObjectName("karte")
    aussen = QVBoxLayout(rahmen)
    aussen.setContentsMargins(design.ABSTAND_GROSS, design.ABSTAND, design.ABSTAND_GROSS, design.ABSTAND)
    aussen.setSpacing(design.ABSTAND_KLEIN)
    rahmen.titel = None
    if titel or rechts:
        kopf = QHBoxLayout()
        rahmen.titel = QLabel(titel)
        rahmen.titel.setObjectName("abschnitt")
        kopf.addWidget(rahmen.titel)
        kopf.addStretch(1)
        for w in rechts:
            kopf.addWidget(w)
        aussen.addLayout(kopf)
    rahmen.inhalt = QVBoxLayout()
    rahmen.inhalt.setSpacing(design.ABSTAND_KLEIN)
    aussen.addLayout(rahmen.inhalt)
    return rahmen


def kennzahl(titel, wert="", unter="", hervor=False):
    """Kennzahl-Kachel: Titel (klein), Wert (groß), Zeile darunter. hervor=True: Akzentfläche für die wichtigste Zahl
    der Seite. Ergebnis: QFrame mit .titel, .wert, .unter (QLabel) und setzen(wert, unter)."""
    rahmen = QFrame()
    rahmen.setObjectName("kennzahl_hervor" if hervor else "kennzahl")
    v = QVBoxLayout(rahmen)
    v.setContentsMargins(design.ABSTAND, design.ABSTAND_KLEIN + 2, design.ABSTAND, design.ABSTAND_KLEIN + 2)
    v.setSpacing(2)
    rahmen.titel = QLabel(titel)
    rahmen.titel.setObjectName("kennzahltitel")
    rahmen.wert = QLabel(wert)
    rahmen.wert.setObjectName("kennzahl_gross")
    rahmen.unter = QLabel(unter)
    rahmen.unter.setObjectName("kennzahltitel")
    rahmen.unter.setWordWrap(True)
    rahmen.unter.setVisible(bool(unter))
    for w in (rahmen.titel, rahmen.wert, rahmen.unter):
        v.addWidget(w)

    def setzen(wert_, unter_=None):
        rahmen.wert.setText(wert_)
        if unter_ is not None:
            rahmen.unter.setText(unter_)
            rahmen.unter.setVisible(bool(unter_))
    rahmen.setzen = setzen
    return rahmen


def kennzahlleiste(eintraege, rechts=()):
    """Schmale Zeile mit Kennzahlen nebeneinander (Titel klein über dem Wert), z. B. im Kopf eines Fensters statt
    großer Kacheln (UI Next Level Phase 4). eintraege = [(Schlüssel, Titel, Wert)]; rechts = Widgets am rechten Rand
    (z. B. ein Chip). Ergebnis: QFrame mit .werte {Schlüssel: QLabel} und .titel {Schlüssel: QLabel}."""
    rahmen = QFrame()
    rahmen.setObjectName("kennzahlleiste")
    zeile = QHBoxLayout(rahmen)
    zeile.setContentsMargins(design.ABSTAND_GROSS, design.ABSTAND, design.ABSTAND_GROSS, design.ABSTAND)
    zeile.setSpacing(design.ABSTAND_GROSS + 8)
    rahmen.werte, rahmen.titel = {}, {}
    for key, titel, wert in eintraege:
        spalte = QVBoxLayout()
        spalte.setSpacing(0)
        t = QLabel(titel)
        t.setObjectName("kennzahltitel")
        w = QLabel(wert)
        w.setObjectName("kennzahlwert_leiste")
        spalte.addWidget(t)
        spalte.addWidget(w)
        zeile.addLayout(spalte)
        rahmen.werte[key], rahmen.titel[key] = w, t
    zeile.addStretch(1)
    for w in rechts:
        zeile.addWidget(w)
    return rahmen


def wertzeilen(zeilen):
    """Kleine Tabelle „Bezeichnung … Wert“ (Werte rechtsbündig), z. B. im Detailbereich. zeilen = [(Text, Wert)],
    Wert darf ein Widget sein. Ergebnis: QWidget mit .werte {Text: QLabel/Widget}."""
    from PySide6.QtWidgets import QGridLayout
    w = QWidget()
    g = QGridLayout(w)
    g.setContentsMargins(0, 0, 0, 0)
    g.setHorizontalSpacing(design.ABSTAND)
    g.setVerticalSpacing(design.ABSTAND_KLEIN)
    g.setColumnStretch(0, 1)
    w.werte = {}
    for r, (text, wert) in enumerate(zeilen):
        t = QLabel(text)
        t.setObjectName("nebentext")
        g.addWidget(t, r, 0)
        ziel = wert if isinstance(wert, QWidget) else QLabel(str(wert))
        if isinstance(ziel, QLabel):
            ziel.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        g.addWidget(ziel, r, 1, Qt.AlignRight)
        w.werte[text] = ziel
    return w


def hinweisband(text, stufe="warnung", knopf_text="", klick=None, schliessen=False):
    """Hinweis über die volle Breite (z. B. „Stammdaten sind Beispielwerte“) mit Zeichen, Text und optional einem
    Knopf rechts; schliessen=True ergänzt „Später“, das das Band ausblendet. Ergebnis: QFrame mit .text, .knopf."""
    stufe = _stufe(stufe)
    rahmen = QFrame()
    rahmen.setObjectName("hinweis_" + ("info" if stufe == "neutral" else stufe))
    zeile = QHBoxLayout(rahmen)
    zeile.setContentsMargins(design.ABSTAND + 2, design.ABSTAND_KLEIN, design.ABSTAND_KLEIN, design.ABSTAND_KLEIN)
    zeile.setSpacing(design.ABSTAND)
    zeichen = QLabel(f"<b>{design.CHIPS[stufe][2] or 'i'}</b>")
    rahmen.text = QLabel(text)
    rahmen.text.setWordWrap(True)
    rahmen.text.setTextFormat(Qt.RichText)
    zeile.addWidget(zeichen)
    zeile.addWidget(rahmen.text, 1)
    rahmen.knopf = None
    if knopf_text:
        rahmen.knopf = knopf(knopf_text, klick=klick)
        zeile.addWidget(rahmen.knopf)
    if schliessen:
        spaeter = QPushButton("Später")
        spaeter.setFlat(True)
        spaeter.clicked.connect(lambda: rahmen.setVisible(False))
        zeile.addWidget(spaeter)
    return rahmen


def knopfzeile(*knoepfe, rechts=True):
    """Zeile mit Knöpfen, rechtsbündig (Dialoge: Hauptknopf rechts außen). Ergebnis: QWidget."""
    w = QWidget()
    zeile = QHBoxLayout(w)
    zeile.setContentsMargins(0, 0, 0, 0)
    zeile.setSpacing(design.ABSTAND_KLEIN)
    if rechts:
        zeile.addStretch(1)
    for k in knoepfe:
        zeile.addWidget(k)
    return w


# ---------------------------------------------------------------- A-2026-004 Paket 3 (Freigabe Patrick 03.12.2026)
# Allgemeine Bausteine für Listen-Seiten (zuerst die Anfrageverwaltung): Ansichtsnavigation, Filter als Chips,
# Leerzustand und „Weitere Aktionen ▾“. Wie oben: Aussehen nur über Objektnamen (stil.py), keine eigenen Farben.

def ansichtsliste(gruppen, bei_wahl=None):
    """Ansichtsnavigation links neben einer Liste: Gruppen (Titel, nicht wählbar) mit Einträgen und Zähler rechts.
    gruppen = [(Gruppentitel, [(Schlüssel, Text), …]), …]; bei_wahl(schluessel) beim Wechsel durch den Benutzer.
    Ergebnis: QTreeWidget (Objektname ansichtsliste) mit
    - zahl(schluessel, n, stufe="neutral"): Zähler setzen; Stufe warnung/fehler färbt ihn und setzt das Zeichen davor
    - waehlen(schluessel): Eintrag wählen, ohne bei_wahl auszulösen
    - gewaehlt() -> Schlüssel oder None
    - eintraege {Schlüssel: QTreeWidgetItem} und schluessel() in Anzeigereihenfolge"""
    from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTreeWidget, QTreeWidgetItem

    from . import stil
    baum = QTreeWidget()
    baum.setObjectName("ansichtsliste")
    baum.setColumnCount(2)
    baum.setHeaderHidden(True)
    baum.setRootIsDecorated(False)
    baum.setIndentation(0)
    baum.setItemsExpandable(False)
    baum.setSelectionMode(QAbstractItemView.SingleSelection)
    baum.setFocusPolicy(Qt.StrongFocus)
    baum.header().setStretchLastSection(False)
    baum.header().setSectionResizeMode(0, QHeaderView.Stretch)
    baum.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
    baum.eintraege = {}
    baum._still = False
    for titel, eintraege in gruppen:
        g = QTreeWidgetItem([titel, ""])
        g.setFlags(Qt.ItemIsEnabled)
        f = g.font(0)
        f.setBold(True)
        f.setPointSizeF(max(7.0, f.pointSizeF() - 1))
        g.setFont(0, f)
        g.setForeground(0, stil.farbe(design.TEXT_GRAU))
        g.setData(0, Qt.UserRole, None)
        baum.addTopLevelItem(g)
        for key, text in eintraege:
            it = QTreeWidgetItem(g, [text, ""])
            it.setData(0, Qt.UserRole, key)
            it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            baum.eintraege[key] = it
        g.setExpanded(True)

    def zahl(key, n, stufe="neutral"):
        it = baum.eintraege.get(key)
        if it is None:
            return
        stufe_ = _stufe(stufe)
        z = design.CHIPS[stufe_][2] if stufe_ in ("warnung", "fehler") and n else ""
        it.setText(1, f"{z} {n}".strip() if n is not None else "")
        it.setForeground(1, stil.farbe(design.CHIPS[stufe_][0] if z else design.TEXT_GRAU))
        it.setData(1, Qt.UserRole, stufe_)

    def waehlen(key):
        it = baum.eintraege.get(key)
        baum._still = True
        try:
            if it is None:
                baum.clearSelection()
                baum.setCurrentItem(None)
            else:
                baum.setCurrentItem(it)
        finally:
            baum._still = False

    def gewaehlt():
        it = baum.currentItem()
        return it.data(0, Qt.UserRole) if it is not None and it.isSelected() else None

    def _gewechselt(neu, _alt):
        if baum._still or neu is None or neu.data(0, Qt.UserRole) is None:
            return
        if bei_wahl is not None:
            bei_wahl(neu.data(0, Qt.UserRole))
    baum.currentItemChanged.connect(_gewechselt)
    baum.zahl, baum.waehlen, baum.gewaehlt = zahl, waehlen, gewaehlt
    baum.schluessel = lambda: list(baum.eintraege)
    return baum


def filterchip(text, entfernen=None):
    """Ein aktiver Filter als Chip mit ✕ (Tooltip „Filter entfernen“). entfernen() beim Klick auf ✕.
    Ergebnis: QFrame (Objektname filterchip) mit .text (QLabel) und .weg (QToolButton)."""
    from PySide6.QtWidgets import QToolButton
    rahmen = QFrame()
    rahmen.setObjectName("filterchip")
    rahmen.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    zeile = QHBoxLayout(rahmen)
    zeile.setContentsMargins(design.ABSTAND_KLEIN + 2, 0, 2, 0)
    zeile.setSpacing(2)
    rahmen.text = QLabel(text)
    rahmen.weg = QToolButton()
    rahmen.weg.setObjectName("filterchip_weg")
    rahmen.weg.setText("✕")
    rahmen.weg.setAutoRaise(True)
    rahmen.weg.setToolTip(f"Filter entfernen: {text}")
    rahmen.weg.setAccessibleName(f"Filter entfernen: {text}")
    if entfernen is not None:
        rahmen.weg.clicked.connect(lambda: entfernen())
    zeile.addWidget(rahmen.text)
    zeile.addWidget(rahmen.weg)
    return rahmen


def chipzeile(alle_zuruecksetzen=None):
    """Zeile der aktiven Filter-Chips mit „Alle zurücksetzen“ am Ende; ohne aktive Filter ausgeblendet.
    Ergebnis: QWidget (Objektname chipzeile) mit
    - setzen([(Schlüssel, Text, entfernen), …]): Chips neu aufbauen (entfernen() je Chip beim ✕)
    - chips {Schlüssel: filterchip} und .zurueck (QPushButton, flach)"""
    w = QWidget()
    w.setObjectName("chipzeile")
    zeile = QHBoxLayout(w)
    zeile.setContentsMargins(0, 0, 0, 0)
    zeile.setSpacing(design.ABSTAND_KLEIN)
    w.chips = {}
    w.zurueck = QPushButton("Alle zurücksetzen")
    w.zurueck.setFlat(True)
    w.zurueck.setObjectName("verweisknopf")
    if alle_zuruecksetzen is not None:
        w.zurueck.clicked.connect(lambda: alle_zuruecksetzen())
    zeile.addWidget(w.zurueck)
    zeile.addStretch(1)

    def setzen(eintraege):
        for c in w.chips.values():
            zeile.removeWidget(c)
            c.deleteLater()
        w.chips = {}
        for i, (key, text, entfernen) in enumerate(eintraege):
            c = filterchip(text, entfernen)
            zeile.insertWidget(i, c)
            w.chips[key] = c
        w.zurueck.setVisible(len(w.chips) > 1)
        w.setVisible(bool(w.chips))
    w.setzen = setzen
    w.setVisible(False)
    return w


def leerzustand(text, knopf_text="", klick=None):
    """Leere Liste oder Ansicht: ruhiger Text in der Mitte, optional ein Knopf darunter (z. B. „Filter
    zurücksetzen“). Ergebnis: QFrame (Objektname leerzustand) mit .text (QLabel), .knopf und setzen(text, knopf_text)."""
    rahmen = QFrame()
    rahmen.setObjectName("leerzustand")
    v = QVBoxLayout(rahmen)
    v.setContentsMargins(design.ABSTAND_GROSS, design.ABSTAND_GROSS * 2, design.ABSTAND_GROSS, design.ABSTAND_GROSS)
    v.setSpacing(design.ABSTAND)
    v.addStretch(1)
    rahmen.text = QLabel(text)
    rahmen.text.setObjectName("nebentext")
    rahmen.text.setAlignment(Qt.AlignCenter)
    rahmen.text.setWordWrap(True)
    v.addWidget(rahmen.text)
    rahmen.knopf = knopf(knopf_text or " ", klick=klick)
    rahmen.knopf.setVisible(bool(knopf_text))
    v.addWidget(rahmen.knopf, 0, Qt.AlignHCenter)
    v.addStretch(2)

    def setzen(text_, knopf_text_=""):
        rahmen.text.setText(text_)
        rahmen.knopf.setText(knopf_text_ or " ")
        rahmen.knopf.setVisible(bool(knopf_text_))
    rahmen.setzen = setzen
    return rahmen


def aktionsmenue(eintraege, text="Weitere Aktionen"):
    """Knopf „Weitere Aktionen ▾“ mit Menü. eintraege = [(Schlüssel, Text, klick, gefaehrlich), …]; None = Trennlinie.
    Gefährliche Einträge (z. B. Löschen …) stehen mit Trennlinie abgesetzt am Ende. Der Knopf ist ausgeblendet, wenn
    kein Eintrag sichtbar ist (aktualisieren() nach setVisible einzelner Einträge).
    Ergebnis: QPushButton (Objektname weitere) mit .menue (QMenu), .aktionen {Schlüssel: QAction}, aktualisieren()."""
    from PySide6.QtWidgets import QMenu
    k = QPushButton(f"{text} ▾")
    k.setObjectName("weitere")
    k.menue = QMenu(k)
    k.menue.setObjectName("aktionsmenue")
    k.aktionen = {}
    normal = [e for e in eintraege if e is None or not (len(e) > 3 and e[3])]
    gefahr = [e for e in eintraege if e is not None and len(e) > 3 and e[3]]
    for e in normal + ([None] if gefahr and normal else []) + gefahr:
        if e is None:
            k.menue.addSeparator()
            continue
        key, t, klick = e[0], e[1], e[2]
        a = k.menue.addAction(t)
        a.setObjectName("aktion_" + key)
        a.setProperty("gefaehrlich", bool(len(e) > 3 and e[3]))
        if klick is not None:
            a.triggered.connect(lambda _=False, f=klick: f())
        k.aktionen[key] = a
    k.setMenu(k.menue)

    def aktualisieren():
        k.setVisible(any(a.isVisible() for a in k.aktionen.values()))
    k.aktualisieren = aktualisieren
    return k
