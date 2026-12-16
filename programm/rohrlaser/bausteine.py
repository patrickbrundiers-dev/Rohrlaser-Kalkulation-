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


def platzhalter_lesbar(feld):
    """Eingabefeld mindestens so breit, dass sein Platzhalter ganz lesbar ist, plus Platz für den Löschknopf; nach der
    Schrift gerechnet, nicht in festen Pixeln (UI-Funktionsprüfung 13.12.2026, F-02: Platzhalter in Formularen
    abgeschnitten, weil das Feld nur seine Standardbreite bekam). Ergebnis: das Feld."""
    fm = feld.fontMetrics()
    feld.setMinimumWidth(max(feld.minimumWidth(), fm.horizontalAdvance(feld.placeholderText()) + 3 * fm.height()))
    return feld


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
    v.addWidget(rahmen.knopf, 0, Qt.AlignHCenter)
    rahmen.knopf.setVisible(bool(knopf_text))         # erst im Layout einblenden, sonst kurz eigenes Fenster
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


# ---------------------------------------------------------------- UI-Masterplan P2 (Freigabe Patrick 11.12.2026)
# Bausteine für die drei Seitenmuster (Arbeitsplatz, Startseite als Arbeitsliste, Vorgangsliste mit Detailpanel).
# Wie oben: nur Objektnamen, Aussehen aus stil.py; keine Rechnung in der Darstellung.

def aufklappbereich(titel, offen=False, inhalt=None):
    """Bereich mit Titelzeile ▸/▾, der Details erst bei Bedarf zeigt (progressive Offenlegung, z. B. Rechenweg).
    inhalt = Widget (optional); weitere Widgets mit .inhalt.addWidget. Ergebnis: QFrame (Objektname aufklappbereich)
    mit .knopf (QToolButton), .koerper (QWidget), .inhalt (QVBoxLayout), aufklappen(bool) und offen()."""
    from PySide6.QtWidgets import QToolButton
    rahmen = QFrame()
    rahmen.setObjectName("aufklappbereich")
    v = QVBoxLayout(rahmen)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(design.ABSTAND_KLEIN)
    rahmen.knopf = QToolButton()
    rahmen.knopf.setObjectName("aufklapp_knopf")
    rahmen.knopf.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    rahmen.knopf.setCheckable(True)
    rahmen.knopf.setAutoRaise(True)
    rahmen.koerper = QWidget()
    rahmen.inhalt = QVBoxLayout(rahmen.koerper)
    rahmen.inhalt.setContentsMargins(design.ABSTAND + 4, 0, 0, 0)
    rahmen.inhalt.setSpacing(design.ABSTAND_KLEIN)
    if inhalt is not None:
        rahmen.inhalt.addWidget(inhalt)
    v.addWidget(rahmen.knopf, 0, Qt.AlignLeft)
    v.addWidget(rahmen.koerper)

    def aufklappen(an):
        rahmen.knopf.setChecked(bool(an))
        rahmen.knopf.setText(f"{'▾' if an else '▸'} {titel}")
        rahmen.knopf.setAccessibleName(f"{titel} {'zuklappen' if an else 'aufklappen'}")
        rahmen.koerper.setVisible(bool(an))
    rahmen.knopf.toggled.connect(aufklappen)
    rahmen.aufklappen = aufklappen
    rahmen.offen = lambda: rahmen.knopf.isChecked()
    aufklappen(offen)
    return rahmen


def eingabegruppe(titel, felder=(), hilfe=""):
    """Zusammengehörige Eingaben als Karte mit Beschriftung links und Feld rechts (statt langer Formulare).
    felder = [(Schlüssel, Beschriftung, Widget, Hilfetext)]; der Hilfetext steht klein unter dem Feld.
    Ergebnis: Karte mit .felder {Schlüssel: Widget}, .form (QFormLayout) und feld(schluessel, text, widget, hilfe)."""
    from PySide6.QtWidgets import QFormLayout
    k = karte(titel)
    k.setObjectName("eingabegruppe")
    if hilfe:
        h = QLabel(hilfe)
        h.setObjectName("nebentext")
        h.setWordWrap(True)
        k.inhalt.addWidget(h)
    k.form = QFormLayout()
    k.form.setHorizontalSpacing(design.ABSTAND)
    k.form.setVerticalSpacing(design.ABSTAND_KLEIN)
    k.form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
    k.form.setRowWrapPolicy(QFormLayout.WrapLongRows)
    k.inhalt.addLayout(k.form)
    k.felder = {}

    def feld(key, text, widget, hilfe_=""):
        if hilfe_:
            box = QWidget()
            bv = QVBoxLayout(box)
            bv.setContentsMargins(0, 0, 0, 0)
            bv.setSpacing(1)
            bv.addWidget(widget)
            hl = QLabel(hilfe_)
            hl.setObjectName("hilfetext")
            hl.setWordWrap(True)
            bv.addWidget(hl)
            k.form.addRow(text, box)
        else:
            k.form.addRow(text, widget)
        k.felder[key] = widget
        return widget
    k.feld = feld
    for e in felder:
        feld(e[0], e[1], e[2], e[3] if len(e) > 3 else "")
    return k


def ergebniskarte(titel, zeilen=(), summe=None, rechts=()):
    """Ergebnis einer Rechnung als Karte: Zeilen „Bezeichnung … Wert“ und darunter abgesetzt die Summe (fett).
    zeilen = [(Text, Wert)], summe = (Text, Wert) oder None. Werte kommen fertig formatiert aus dem Rechenkern.
    Ergebnis: Karte mit setzen(zeilen, summe), .werte {Text: QLabel} und .summe (QLabel-Paar oder None)."""
    k = karte(titel, rechts)
    k.setObjectName("ergebniskarte")
    k.koerper = QWidget()
    k.inhalt.addWidget(k.koerper)
    QVBoxLayout(k.koerper).setContentsMargins(0, 0, 0, 0)

    def setzen(zeilen_, summe_=None):
        lay = k.koerper.layout()
        while lay.count():
            w = lay.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        tab = wertzeilen(list(zeilen_))
        lay.addWidget(tab)
        k.werte = dict(tab.werte)
        k.summe = None
        if summe_ is not None:
            linie = QFrame()
            linie.setObjectName("trennlinie")
            linie.setFixedHeight(1)
            lay.addWidget(linie)
            s = wertzeilen([summe_])
            s.setObjectName("ergebnissumme")
            lay.addWidget(s)
            k.summe = s.werte[summe_[0]]
            k.werte[summe_[0]] = k.summe
    k.setzen = setzen
    setzen(zeilen, summe)
    return k


def moderne_tabelle(tabelle, zeilenhoehe=None):
    """Ruhige Tabelle statt Excel-Anmutung: keine Zeilennummern, keine Gitterlinien, ganze Zeile wählen, Zebra,
    gleichmäßige Zeilenhöhe. Gilt für QTableWidget/QTableView; Rückgabe: dieselbe Tabelle (Objektname bleibt, wenn
    gesetzt; sonst moderne_tabelle)."""
    from PySide6.QtWidgets import QAbstractItemView
    if not tabelle.objectName():
        tabelle.setObjectName("moderne_tabelle")
    tabelle.setProperty("modern", True)
    tabelle.verticalHeader().setVisible(False)
    tabelle.setShowGrid(False)
    tabelle.setAlternatingRowColors(True)
    tabelle.setSelectionBehavior(QAbstractItemView.SelectRows)
    tabelle.setWordWrap(False)
    tabelle.verticalHeader().setDefaultSectionSize(zeilenhoehe or design.ZEILENHOEHE)
    tabelle.horizontalHeader().setHighlightSections(False)
    tabelle.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)
    tabelle.horizontalHeader().setStretchLastSection(True)     # keine leere graue Fläche rechts
    return tabelle


def statusfilter(eintraege, bei_wahl=None):
    """Statusfilter als Chips mit Zähler über einer Liste (statt vieler Reiter), genau einer gewählt.
    eintraege = [(Schlüssel, Text)]; bei_wahl(schluessel) bei Klick. Bricht bei schmalem Fenster um.
    Ergebnis: QWidget (Objektname statusfilter) mit zahl(schluessel, n), waehlen(schluessel), gewaehlt(),
    knoepfe {Schlüssel: QPushButton} und zeigen(schluessel, an) (ausgeschaltete Module ganz ausblenden)."""
    from PySide6.QtWidgets import QButtonGroup

    from .fluss import FlussLayout
    w = QWidget()
    w.setObjectName("statusfilter")
    lay = FlussLayout(w, abstand=design.ABSTAND_KLEIN)
    gruppe = QButtonGroup(w)
    gruppe.setExclusive(True)
    w.knoepfe, w._texte = {}, {}
    for key, text in eintraege:
        b = QPushButton(text)
        b.setObjectName("statuschip")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        gruppe.addButton(b)
        lay.addWidget(b)
        w.knoepfe[key], w._texte[key] = b, text
        b.clicked.connect(lambda _=False, k=key: bei_wahl(k) if bei_wahl is not None else None)

    def zahl(key, n):
        b = w.knoepfe.get(key)
        if b is not None:
            b.setText(w._texte[key] + (f"  {n}" if n is not None else ""))

    def waehlen(key):
        """Eintrag wählen; ein unbekannter Schlüssel (z. B. seltener Filter aus einer Auswahlliste) wählt keinen."""
        b = w.knoepfe.get(key)
        if b is not None:
            b.setChecked(True)
            return
        gruppe.setExclusive(False)
        for k in w.knoepfe.values():
            k.setChecked(False)
        gruppe.setExclusive(True)

    def gewaehlt():
        return next((k for k, b in w.knoepfe.items() if b.isChecked()), None)

    def zeigen(key, an):
        b = w.knoepfe.get(key)
        if b is not None:
            b.setVisible(bool(an))
    w.zahl, w.waehlen, w.gewaehlt, w.zeigen = zahl, waehlen, gewaehlt, zeigen
    if eintraege:
        waehlen(eintraege[0][0])
    return w


def vorgangskette(glieder=()):
    """Kette eines Vorgangs, z. B. Anfrage 2026-118 → A-2026-02 → AU-2026-017; jedes Glied mit Klick springt dorthin.
    glieder = [(Text, klick oder None)]; das letzte Glied ist das aktuelle (fett, ohne Klick).
    Ergebnis: QWidget (Objektname vorgangskette) mit setzen(glieder)."""
    w = QWidget()
    w.setObjectName("vorgangskette")
    zeile = QHBoxLayout(w)
    zeile.setContentsMargins(0, 0, 0, 0)
    zeile.setSpacing(design.ABSTAND_KLEIN)

    def setzen(glieder_):
        while zeile.count():
            x = zeile.takeAt(0).widget()
            if x is not None:
                x.deleteLater()
        glieder_ = list(glieder_)
        for i, (text, klick) in enumerate(glieder_):
            if i:
                pfeil = QLabel("→")
                pfeil.setObjectName("nebentext")
                zeile.addWidget(pfeil)
            if i == len(glieder_) - 1 or klick is None:
                t = QLabel(f"<b>{text}</b>" if i == len(glieder_) - 1 else text)
                zeile.addWidget(t)
            else:
                b = QPushButton(text)
                b.setObjectName("verweisknopf")
                b.setFlat(True)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=False, f=klick: f())
                zeile.addWidget(b)
        zeile.addStretch(1)
        w.setVisible(bool(glieder_))
    w.setzen = setzen
    setzen(glieder)
    return w


def zustand(art, text, knopf_text="", klick=None):
    """Lade- oder Fehlerzustand einer Ansicht (art = "laden" oder "fehler"); wie leerzustand, aber mit Zeichen und
    Farbe der Stufe. Ergebnis: leerzustand-Rahmen (Objektname ladezustand/fehlerzustand)."""
    r = leerzustand(("⏳ " if art == "laden" else "✕ ") + text, knopf_text, klick)
    r.setObjectName("ladezustand" if art == "laden" else "fehlerzustand")
    r.text.setObjectName("nebentext" if art == "laden" else "fehlertext")
    return r


class DetailPanel(QFrame):
    """Detailpanel rechts neben einer Liste (Seitenmuster Arbeitsplatz und Vorgangsliste): Kopf mit Titel, Chips und
    Aktionen, darunter rollbarer Inhalt aus Karten. Ohne Auswahl zeigt es einen Leerzustand.
    - kopf_setzen(titel, chips=[(text, stufe)], aktionen=[QWidget]); leeren(text)
    - karte(titel) -> neue Karte im Inhalt (Rückgabe karte()); abschnitt(widget) fügt ein beliebiges Widget an
    - inhalt_leeren(): alle Karten entfernen (vor dem Füllen für eine neue Auswahl)"""

    def __init__(self, leer_text="Links einen Eintrag wählen.", parent=None):
        from PySide6.QtWidgets import QScrollArea
        super().__init__(parent)
        self.setObjectName("detailpanel")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.kopf = QFrame()
        self.kopf.setObjectName("detailkopf")
        kz = QVBoxLayout(self.kopf)
        kz.setContentsMargins(design.ABSTAND_GROSS, design.ABSTAND, design.ABSTAND_GROSS, design.ABSTAND)
        kz.setSpacing(design.ABSTAND_KLEIN)
        zeile = QHBoxLayout()
        self.titel = QLabel()
        self.titel.setObjectName("detailtitel")
        self.titel.setWordWrap(True)
        zeile.addWidget(self.titel, 1)
        self.aktionen = QHBoxLayout()
        self.aktionen.setSpacing(design.ABSTAND_KLEIN)
        zeile.addLayout(self.aktionen)
        kz.addLayout(zeile)
        self.chips = QWidget()
        from .fluss import FlussLayout
        self._chips = FlussLayout(self.chips, abstand=design.ABSTAND_KLEIN)
        kz.addWidget(self.chips)
        v.addWidget(self.kopf)
        self.rolle = QScrollArea()
        self.rolle.setObjectName("detailrolle")
        self.rolle.setWidgetResizable(True)
        self.rolle.setFrameShape(QFrame.NoFrame)
        self.koerper = QWidget()
        self.koerper.setObjectName("detailkoerper")
        self.inhalt = QVBoxLayout(self.koerper)
        self.inhalt.setContentsMargins(design.ABSTAND, design.ABSTAND, design.ABSTAND, design.ABSTAND)
        self.inhalt.setSpacing(design.ABSTAND)
        self.inhalt.addStretch(1)
        self.rolle.setWidget(self.koerper)
        v.addWidget(self.rolle, 1)
        self.leer = leerzustand(leer_text)
        v.addWidget(self.leer, 1)
        self.leeren(leer_text)

    def kopf_setzen(self, titel, chips=(), aktionen=()):
        self.titel.setText(titel)
        while self._chips.count():
            w = self._chips.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        for text, stufe in chips:
            self._chips.addWidget(chip(text, stufe))
        self.chips.setVisible(bool(chips))
        while self.aktionen.count():
            w = self.aktionen.takeAt(0).widget()
            if w is not None:
                w.setParent(None)
        for a in aktionen:
            self.aktionen.addWidget(a)
        self.kopf.show()
        self.rolle.show()
        self.leer.hide()

    def leeren(self, text=None):
        self.inhalt_leeren()
        if text:
            self.leer.setzen(text)
        self.kopf.hide()
        self.rolle.hide()
        self.leer.show()

    def inhalt_leeren(self):
        while self.inhalt.count() > 1:
            w = self.inhalt.takeAt(0).widget()
            if w is not None:
                w.deleteLater()

    def abschnitt(self, widget):
        self.inhalt.insertWidget(self.inhalt.count() - 1, widget)
        return widget

    def karte(self, titel="", rechts=()):
        return self.abschnitt(karte(titel, rechts))


class ListeMitDetail(QWidget):
    """Liste links, Detailpanel rechts; unter breite_ab Pixeln steht das Panel unter der Liste (kleines Fenster,
    1024 × 640 und Skalierung 150 %). Mit verbergen_unter (Pixel) entfällt das Panel unter dieser Breite ganz, wenn
    die Liste selbst schon alles zeigt (breite Tabellen). Der Teiler bleibt verschiebbar. Ergebnis: QWidget mit
    .teiler (QSplitter), .liste, .detail und quer() (True = nebeneinander)."""

    def __init__(self, liste, detail, breite_ab=1100, anteil=(3, 2), verbergen_unter=None, parent=None):
        from PySide6.QtWidgets import QSplitter
        super().__init__(parent)
        self.setObjectName("listemitdetail")
        self.liste, self.detail, self.breite_ab, self.anteil = liste, detail, breite_ab, anteil
        self.verbergen_unter = verbergen_unter
        self.teiler = QSplitter(Qt.Horizontal)
        self.teiler.setChildrenCollapsible(False)
        self.teiler.addWidget(liste)
        self.teiler.addWidget(detail)
        self.teiler.setStretchFactor(0, anteil[0])
        self.teiler.setStretchFactor(1, anteil[1])
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.teiler)

    def quer(self):
        return self.teiler.orientation() == Qt.Horizontal

    def detail_sichtbar(self):
        return not self.detail.isHidden()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.verbergen_unter:
            an = self.width() >= self.verbergen_unter
            if an != self.detail_sichtbar():
                self.detail.setVisible(an)
        soll = Qt.Horizontal if self.width() >= self.breite_ab else Qt.Vertical
        if self.teiler.orientation() != soll:
            self.teiler.setOrientation(soll)
            ganz = self.width() if soll == Qt.Horizontal else self.height()
            a, b = self.anteil
            self.teiler.setSizes([ganz * a // (a + b), ganz * b // (a + b)])


# ---------------------------------------------------------------- UI 3.0, Paket U2 (Freigabe Patrick 16.12.2026)
# Bausteine 2.0: Aktionsleiste, Auswahlleiste, Einblendung, Entscheidungsfrage, Formularzeile, Editorrahmen,
# Auswahl-Delegat. Wie oben: Aussehen nur über Objektnamen aus stil.py, Werte aus design.py.

def aktionsleiste(haupt=None, weitere=(), links=(), mitte=None):
    """Knopfleiste einer Seite oder eines Bereichs nach der Regel „eine Hauptaktion“: links normale Knöpfe (links),
    optional ein dehnbares Element in der Mitte (z. B. Suche), rechts „Weitere Aktionen ▾“ (weitere = Einträge wie
    aktionsmenue) und ganz rechts der Hauptknopf (haupt = Text oder QPushButton). Bricht bei zu wenig Breite um
    (UmbruchLeiste). Ergebnis: UmbruchLeiste mit .haupt (QPushButton oder None) und .weitere (aktionsmenue oder None)."""
    from .leiste import UmbruchLeiste
    leiste = UmbruchLeiste()
    leiste.setObjectName("aktionsleiste")
    for w in links:
        leiste.links_layout.addWidget(w)
    if mitte is not None:
        leiste.mitte_setzen(mitte)
    leiste.weitere = aktionsmenue(list(weitere)) if weitere else None
    if leiste.weitere is not None:
        leiste.rechts_layout.addWidget(leiste.weitere)
        leiste.weitere.aktualisieren()
    if isinstance(haupt, str):
        haupt = knopf(haupt, haupt=True)
    elif haupt is not None and not haupt.objectName():
        haupt.setObjectName("primaer")
    leiste.haupt = haupt
    if haupt is not None:
        leiste.rechts_layout.addWidget(haupt)
    return leiste


def auswahlleiste(aktionen=(), einzahl="Eintrag", mehrzahl="Einträge", aufheben=None):
    """Leiste für Sammelaktionen bei Mehrfachauswahl: „3 Einträge ausgewählt · [Aktion] [Aktion] · Auswahl aufheben“.
    Nur sichtbar ab zwei gewählten Zeilen. aktionen = [(Text, klick)], aufheben = Funktion für „Auswahl aufheben“.
    Ergebnis: QFrame (Objektname auswahlleiste) mit .text, .knoepfe {Text: QPushButton} und setzen(anzahl)."""
    rahmen = QFrame()
    rahmen.setObjectName("auswahlleiste")
    zeile = QHBoxLayout(rahmen)
    zeile.setContentsMargins(design.ABSTAND, design.ABSTAND_KLEIN, design.ABSTAND, design.ABSTAND_KLEIN)
    zeile.setSpacing(design.ABSTAND)
    rahmen.text = QLabel()
    rahmen.text.setObjectName("auswahltext")
    zeile.addWidget(rahmen.text)
    rahmen.knoepfe = {}
    for t, klick in aktionen:
        k = knopf(t, klick=klick)
        rahmen.knoepfe[t] = k
        zeile.addWidget(k)
    zeile.addStretch(1)
    if aufheben is not None:
        weg = QPushButton("Auswahl aufheben")
        weg.setObjectName("verweisknopf")
        weg.setFlat(True)
        weg.clicked.connect(lambda: aufheben())
        zeile.addWidget(weg)

    def setzen(anzahl):
        rahmen.text.setText(f"{anzahl} {einzahl if anzahl == 1 else mehrzahl} ausgewählt")
        rahmen.setVisible(anzahl >= 2)
    rahmen.setzen = setzen
    rahmen.setVisible(False)
    return rahmen


class Einblendung(QFrame):
    """Kurze, nicht blockierende Meldung unten rechts im Fenster (Toast) für Erfolg und Info, z. B. „Angebot
    gespeichert“ oder „Position gelöscht · Rückgängig“. Verschwindet nach dauer_ms von selbst; mit Maus darüber bleibt
    sie stehen. Warnungen gehören ins Hinweisband, Entscheidungen in entscheiden()."""

    LISTE = []          # sichtbare Einblendungen (Tests, Stapeln übereinander)

    def __init__(self, fenster, text, stufe="ok", aktion=None, dauer_ms=4000):
        from PySide6.QtCore import QTimer
        super().__init__(fenster)
        self.setObjectName("einblendung")
        self.setProperty("stufe", _stufe(stufe))
        self.setAttribute(Qt.WA_DeleteOnClose)
        zeile = QHBoxLayout(self)
        zeile.setContentsMargins(design.ABSTAND_GROSS, design.ABSTAND, design.ABSTAND, design.ABSTAND)
        zeile.setSpacing(design.ABSTAND)
        zeichen = design.CHIPS[_stufe(stufe)][2]
        self.text = QLabel((zeichen + "  " if zeichen else "") + text)
        self.text.setObjectName("einblendungstext")
        self.text.setWordWrap(True)
        self.text.setMaximumWidth(420)
        self.text.setMinimumWidth(min(420, self.text.fontMetrics().horizontalAdvance(self.text.text()) + 4))
        zeile.addWidget(self.text, 1)
        self.knopf = None
        if aktion is not None:
            t, klick = aktion
            self.knopf = QPushButton(t)
            self.knopf.setObjectName("verweisknopf")
            self.knopf.setFlat(True)
            self.knopf.clicked.connect(lambda: (klick(), self.close()))
            zeile.addWidget(self.knopf)
        zu = QPushButton("✕")
        zu.setObjectName("einblendung_zu")
        zu.setFlat(True)
        zu.setToolTip("Schließen")
        zu.clicked.connect(self.close)
        zeile.addWidget(zu)
        self.uhr = QTimer(self)
        self.uhr.setSingleShot(True)
        self.uhr.timeout.connect(self.close)
        self.dauer_ms = dauer_ms
        Einblendung.LISTE.append(self)
        self.adjustSize()
        self._platzieren()
        self.show()
        self.raise_()
        if dauer_ms:
            self.uhr.start(dauer_ms)

    def _platzieren(self):
        f = self.parentWidget()
        if f is None:
            return
        y = f.height() - design.ABSTAND_GROSS
        for e in Einblendung.LISTE:
            if e is self:
                break
            if e.parentWidget() is f and e.isVisible():
                y -= e.height() + design.ABSTAND_KLEIN
        self.move(max(0, f.width() - self.width() - design.ABSTAND_GROSS), max(0, y - self.height()))

    def enterEvent(self, ev):
        self.uhr.stop()
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        if self.dauer_ms:
            self.uhr.start(max(1500, self.dauer_ms // 2))
        super().leaveEvent(ev)

    def closeEvent(self, ev):
        if self in Einblendung.LISTE:
            Einblendung.LISTE.remove(self)
        super().closeEvent(ev)


def einblenden(w, text, stufe="ok", aktion=None, dauer_ms=4000):
    """Einblendung im Fenster von w zeigen (w = beliebiges Element des Fensters). aktion = (Text, klick), z. B.
    ("Rückgängig", rueck). Ergebnis: Einblendung (oder None ohne Fenster)."""
    fenster = w.window() if w is not None else None
    if fenster is None:
        return None
    return Einblendung(fenster, text, stufe, aktion, dauer_ms)


def entscheiden(eltern, titel, text, ja="OK", nein="Abbrechen", gefaehrlich=False, standard_nein=None):
    """Rückfrage mit klaren Verben statt Ja/Nein, z. B. entscheiden(self, "Position löschen?", "…", ja="Löschen",
    nein="Behalten", gefaehrlich=True). Bei gefährlichen Schritten ist „nein“ vorgewählt (Enter löscht nichts).
    Ergebnis: True = ja-Knopf gewählt."""
    from PySide6.QtWidgets import QMessageBox
    box = QMessageBox(QMessageBox.Warning if gefaehrlich else QMessageBox.Question, titel, text, parent=eltern)
    k_ja = box.addButton(ja, QMessageBox.AcceptRole)
    k_nein = box.addButton(nein, QMessageBox.RejectRole)
    if gefaehrlich:
        k_ja.setObjectName("gefaehrlich")
    box.setDefaultButton(k_nein if (gefaehrlich if standard_nein is None else standard_nein) else k_ja)
    box.setEscapeButton(k_nein)
    box.exec()
    return box.clickedButton() is k_ja


def formularzeile(titel, feld, einheit="", hilfe="", pruefen=None):
    """Eingabezeile: Bezeichnung über dem Feld, Einheit rechts daneben, Hilfe und Prüfmeldung darunter. pruefen(text)
    gibt "" (in Ordnung) oder einen Fehlertext zurück; geprüft wird beim Verlassen des Felds und mit .pruefen().
    Ergebnis: QWidget (Objektname formularzeile) mit .feld, .einheit, .hilfe, .fehler (QLabel) und pruefen() -> bool."""
    w = QWidget()
    w.setObjectName("formularzeile")
    v = QVBoxLayout(w)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(2)
    w.titel = QLabel(titel)
    w.titel.setObjectName("feldtitel")
    w.titel.setBuddy(feld)
    v.addWidget(w.titel)
    zeile = QHBoxLayout()
    zeile.setSpacing(design.ABSTAND_KLEIN)
    zeile.addWidget(feld, 1)
    w.feld = feld
    w.einheit = QLabel(einheit)
    w.einheit.setObjectName("nebentext")
    if not einheit:     # nur ausblenden (setVisible(True) ohne Eltern öffnete kurz ein eigenes Fenster)
        w.einheit.hide()
    zeile.addWidget(w.einheit)
    v.addLayout(zeile)
    w.hilfe = QLabel(hilfe)
    w.hilfe.setObjectName("hilfetext")
    w.hilfe.setWordWrap(True)
    if not hilfe:
        w.hilfe.hide()
    v.addWidget(w.hilfe)
    w.fehler = QLabel()
    w.fehler.setObjectName("fehlertext")
    w.fehler.setWordWrap(True)
    w.fehler.hide()
    v.addWidget(w.fehler)

    def text_von(f):
        for name in ("text", "currentText", "toPlainText"):
            if hasattr(f, name):
                return getattr(f, name)()
        return ""

    def pruefen_():
        meldung = pruefen(text_von(feld)) if pruefen is not None else ""
        w.fehler.setText(meldung or "")
        w.fehler.setVisible(bool(meldung))
        feld.setProperty("ungueltig", bool(meldung))
        feld.style().unpolish(feld)
        feld.style().polish(feld)
        return not meldung
    w.pruefen = pruefen_
    if pruefen is not None and hasattr(feld, "editingFinished"):
        feld.editingFinished.connect(pruefen_)
    return w


class EditorRahmen(QWidget):
    """Gemeinsamer Rahmen der Editoren (Rohr, Blech, Baugruppe, Satz in 3D, Konstruktion, Schneidweg): Werkzeugleiste
    oben, Ebenen/Schritte links, Ansicht in der Mitte, Eigenschaften rechts, Statuszeile unten. Die Seitenteile sind
    über Teiler verschiebbar und ein-/ausklappbar; unter schmal_ab Pixeln Breite klappt die linke Seite ein.
    - werkzeug (QHBoxLayout als FlussLayout-Zeile), links/rechts (QVBoxLayout), mitte_setzen(widget), status (QLabel)
    - seite_zeigen("links"|"rechts", bool)"""

    def __init__(self, schmal_ab=1200, parent=None):
        from PySide6.QtWidgets import QSplitter
        super().__init__(parent)
        self.setObjectName("editorrahmen")
        self.schmal_ab = schmal_ab
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(design.ABSTAND_KLEIN)
        self.werkzeugleiste = QFrame()
        self.werkzeugleiste.setObjectName("editor_werkzeugleiste")
        self.werkzeug = FlussLayout(self.werkzeugleiste)
        v.addWidget(self.werkzeugleiste)
        self.teiler = QSplitter(Qt.Horizontal)
        self.teiler.setObjectName("editor_teiler")
        self.links_rahmen, self.links = self._seite("editor_links")
        self.mitte_rahmen = QWidget()
        self.mitte_layout = QVBoxLayout(self.mitte_rahmen)
        self.mitte_layout.setContentsMargins(0, 0, 0, 0)
        self.rechts_rahmen, self.rechts = self._seite("editor_rechts")
        for w in (self.links_rahmen, self.mitte_rahmen, self.rechts_rahmen):
            self.teiler.addWidget(w)
        self.teiler.setStretchFactor(0, 1)
        self.teiler.setStretchFactor(1, 4)
        self.teiler.setStretchFactor(2, 1)
        self.teiler.setCollapsible(1, False)
        v.addWidget(self.teiler, 1)
        self.status = QLabel()
        self.status.setObjectName("editor_status")
        v.addWidget(self.status)
        self._links_von_hand = None

    def _seite(self, name):
        rahmen = QFrame()
        rahmen.setObjectName(name)
        lay = QVBoxLayout(rahmen)
        lay.setContentsMargins(design.ABSTAND_KLEIN, 0, design.ABSTAND_KLEIN, 0)
        lay.setSpacing(design.ABSTAND_KLEIN)
        return rahmen, lay

    def mitte_setzen(self, w):
        self.mitte_layout.addWidget(w)
        return w

    def seite_zeigen(self, seite, an):
        r = self.links_rahmen if seite == "links" else self.rechts_rahmen
        r.setVisible(bool(an))
        if seite == "links":
            self._links_von_hand = bool(an)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self._links_von_hand is None and self.links.count():
            self.links_rahmen.setVisible(self.width() >= self.schmal_ab)


class AuswahlDelegat:
    """Fabrik für einen Tabellen-Delegaten, der Text zeigt und erst beim Bearbeiten eine Auswahlliste öffnet (statt
    einer dauerhaft eingebetteten QComboBox je Zeile: schneller, ruhiger, gleich hoch wie die übrigen Zeilen).
    AuswahlDelegat.neu(eltern, werte) -> QStyledItemDelegate; werte = Liste Texte oder Funktion (index) -> Liste."""

    @staticmethod
    def neu(eltern, werte):
        from PySide6.QtWidgets import QComboBox, QStyledItemDelegate

        class _Delegat(QStyledItemDelegate):
            def createEditor(self, parent, option, index):
                c = QComboBox(parent)
                c.addItems(list(werte(index) if callable(werte) else werte))
                return c

            def setEditorData(self, editor, index):
                t = index.data(Qt.EditRole) or index.data(Qt.DisplayRole) or ""
                i = editor.findText(str(t))
                editor.setCurrentIndex(max(0, i))

            def setModelData(self, editor, model, index):
                model.setData(index, editor.currentText(), Qt.EditRole)

        return _Delegat(eltern)
