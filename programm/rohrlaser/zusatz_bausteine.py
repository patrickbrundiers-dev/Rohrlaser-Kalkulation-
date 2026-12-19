"""Bausteine des gemeinsamen Zusatzarbeiten-Fensters (Plan „Zusatzarbeiten, Bohrungen prüfen und Vorschläge
zusammenführen“, Paket Z2, Patrick 16.12.2026, Freigabe „Alle Empfehlungen“).

Aus den alten Fenstern gelöst, damit das neue Fenster (Z3) und die alten dieselben Teile nutzen; die alten Fenster
sehen damit genau gleich aus wie vorher (Bildvergleich in tests/test_zusatz_bausteine.py):

- gruppen(): Überschriften und Namen der Auswahlliste (ohne Qt)
- Suchliste: Suchfeld und Liste mit Häkchen nach Gruppen (ZusatzDialog links, ZusatzWahl im Baugruppen-Editor)
- Bohrungstafel: Tabelle „Bohrungen prüfen“ mit Textspalten und Bedienelementen je Zeile (eine und mehrere Positionen)
- Pruefliste: Tabelle der Arbeitsgänge mit Statusfarbe (Fenster „Arbeitsgänge je Position“)

Die Bedienungsanleitung bleibt dafür unverändert: sichtbar ändert sich nichts.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QLineEdit, QListWidget, QListWidgetItem, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .stil import GELB_FLAECHE

VORSCHLAEGE = "Vorschläge (erkannt)"
OHNE_KATEGORIE = "ohne Kategorie"


def gruppen(katalog, vorschlaege=(), haeufig=None, kunde_haeufig=None, eigene=None):
    """[(Überschrift, [Name])]: Vorschläge, häufig verwendet, bei diesem Kunden (je höchstens 5, nur bei mehr als 5
    Zusatzarbeiten), Kategorien, nur in diesem Angebot. katalog: {Name: Zeile} der wählbaren Zusatzarbeiten,
    vorschlaege: erkannte Namen (nur solche aus dem Katalog), haeufig/kunde_haeufig: {Name: Anzahl}, eigene: {Name: …}
    nur in diesem Angebot."""
    haeufig, kunde_haeufig = haeufig or {}, kunde_haeufig or {}
    namen = set(katalog)
    out = []
    vs = [n for n in vorschlaege if n in namen]
    if vs:
        out.append((VORSCHLAEGE, vs))
    if len(katalog) > 5:
        for titel, zahl in (("Häufig verwendet", haeufig), ("Bei diesem Kunden", kunde_haeufig)):
            oft = sorted((n for n in namen if zahl.get(n)), key=lambda n: (-zahl[n], n.lower()))[:5]
            if oft:
                out.append((titel, oft))
    kat = {}
    for n, z in katalog.items():
        kat.setdefault(z.get("kategorie") or OHNE_KATEGORIE, []).append(n)
    for g in sorted(kat, key=lambda g: (g == OHNE_KATEGORIE, g.lower())):
        out.append((g, sorted(kat[g], key=str.lower)))
    if eigene:
        out.append(("Nur in diesem Angebot", list(eigene)))
    return out


def suchtext(name, zeile):
    """Text, in dem die Suche sucht: Name, Kategorie, Erkennungswörter (klein)."""
    z = zeile or {}
    return " ".join(str(x or "") for x in (name, z.get("kategorie"), z.get("erkennung"))).lower()


class Suchliste(QWidget):
    """Suchfeld und Liste mit Häkchen nach Gruppen. Überschriften fett und nicht wählbar, Vorschläge gelb; die Suche
    blendet Überschriften ohne Treffer aus. umgeschaltet(Name, an) kommt nur bei einem Klick, nicht bei fuellen()
    oder abgleichen()."""
    umgeschaltet = Signal(str, bool)

    def __init__(self, parent=None, katalog=None):
        super().__init__(parent)
        self.katalog = katalog or {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen …")
        self.suche.setToolTip("Sucht in Name, Kategorie und Erkennungswörtern")
        self.suche.setClearButtonEnabled(True)
        self.suche.textChanged.connect(self.filtern)
        self.liste = QListWidget()
        self.liste.itemChanged.connect(self._geklickt)
        lay.addWidget(self.suche)
        lay.addWidget(self.liste, 1)
        self._sync = False

    def fuellen(self, gruppen_, gewaehlt=(), tipps=None):
        """gruppen_ wie gruppen(); gewaehlt: angehakte Namen; tipps: {Name: Tooltip}."""
        self._sync = True
        self.liste.clear()
        gewaehlt, tipps = set(gewaehlt), tipps or {}
        for titel, namen in gruppen_:
            it = QListWidgetItem(titel)
            it.setFlags(Qt.NoItemFlags)
            f = QFont()
            f.setBold(True)
            it.setFont(f)
            it.setData(Qt.UserRole, None)
            self.liste.addItem(it)
            for n in namen:
                it = QListWidgetItem("   " + n)
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked if n in gewaehlt else Qt.Unchecked)
                it.setData(Qt.UserRole, n)
                if tipps.get(n):
                    it.setToolTip(tipps[n])
                if titel == VORSCHLAEGE:
                    it.setBackground(QBrush(QColor(GELB_FLAECHE)))
                self.liste.addItem(it)
        self._sync = False
        self.filtern()

    def _eintraege(self):
        for i in range(self.liste.count()):
            yield self.liste.item(i)

    def filtern(self, *_):
        such = self.suche.text().strip().lower()
        titel, sichtbar = None, False
        for it in self._eintraege():
            n = it.data(Qt.UserRole)
            if n is None:
                if titel is not None:
                    titel.setHidden(not sichtbar)
                titel, sichtbar = it, False
                continue
            zeigen = not such or such in suchtext(n, self.katalog.get(n))
            it.setHidden(not zeigen)
            sichtbar = sichtbar or zeigen
        if titel is not None:
            titel.setHidden(not sichtbar)

    def _geklickt(self, it):
        if not self._sync and it.data(Qt.UserRole) is not None:
            self.umgeschaltet.emit(it.data(Qt.UserRole), it.checkState() == Qt.Checked)

    def abgleichen(self, gewaehlt):
        """Häkchen wie gewaehlt setzen, ohne umgeschaltet auszulösen."""
        gewaehlt = set(gewaehlt)
        self._sync = True
        for it in self._eintraege():
            if it.data(Qt.UserRole) is not None:
                it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in gewaehlt else Qt.Unchecked)
        self._sync = False

    def anhaken(self, name, an=True):
        """Erste Zeile mit name an- bzw. abhaken (wie ein Klick). False: nicht in der Liste."""
        it = next((x for x in self._eintraege() if x.data(Qt.UserRole) == name), None)
        if it is None:
            return False
        it.setCheckState(Qt.Checked if an else Qt.Unchecked)
        return True

    def gewaehlt(self):
        """Angehakte Namen (jeder einmal, in Listenreihenfolge)."""
        out = []
        for it in self._eintraege():
            n = it.data(Qt.UserRole)
            if n and it.checkState() == Qt.Checked and n not in out:
                out.append(n)
        return out


class Bohrungstafel(QTableWidget):
    """Tabelle „Bohrungen prüfen“: Textspalten (rechtsbündig wählbar, gelb mit Tooltip für Vorschläge aus der
    Zeichnung) und je Zeile Bedienelemente (Ausführung, Vorschlag, Gewinde, Preise, Laser, Bestätigen/Ablehnen).
    Zeilenhöhe 46, Spalten nach Inhalt, letzte füllt den Rest."""

    def __init__(self, spalten, zeilen=0, parent=None):
        super().__init__(zeilen, len(spalten), parent)
        self.setHorizontalHeaderLabels(spalten)
        self.verticalHeader().setVisible(False)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)

    def text(self, r, c, text, rechts=False, gelb=None):
        """Textzelle; gelb = Tooltip, die Zelle wird gelb (Vorschlag aus der Zeichnung)."""
        it = QTableWidgetItem(text)
        if rechts:
            it.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
        if gelb:
            it.setBackground(QBrush(QColor(GELB_FLAECHE)))
            it.setToolTip(gelb)
        self.setItem(r, c, it)
        return it

    def elemente(self, r, spalten):
        """{Spalte: Widget} in Zeile r."""
        for c, w in spalten.items():
            self.setCellWidget(r, c, w)

    def kopf_setzen(self, breiten=None):
        """Spalten nach Inhalt, letzte füllt; breiten: {Spalte: feste Startbreite, von Hand änderbar}."""
        kopf = self.horizontalHeader()
        kopf.setSectionResizeMode(QHeaderView.ResizeToContents)
        for c, b in (breiten or {}).items():
            kopf.setSectionResizeMode(c, QHeaderView.Interactive)
            self.setColumnWidth(c, b)
        kopf.setStretchLastSection(True)
        self.verticalHeader().setDefaultSectionSize(46)

    def verdichten(self, vorschlag_spalte, kurz=None):
        """Schmale Fassung im Fenster „Zusatzarbeiten“ (1240 px, Plan Z3): die Spalte Vorschlag entfällt (der Grund
        steht als zweite Zeile unter der Ausführung, die Spalte davor, und die bekommt den freien Platz), kurz =
        {Spalte: kürzere Überschrift}, Zeilen höher."""
        self.setColumnHidden(vorschlag_spalte, True)
        kopf = self.horizontalHeader()
        kopf.setStretchLastSection(False)
        kopf.setSectionResizeMode(vorschlag_spalte - 1, QHeaderView.Stretch)
        for c, text in (kurz or {}).items():
            self.horizontalHeaderItem(c).setText(text)
        self.verticalHeader().setDefaultSectionSize(72)


class Pruefliste(QTableWidget):
    """Tabelle offener Punkte mit Statusfarbe je Zeile (Arbeitsgänge je Position): Zeilen markierbar (mehrere),
    nicht bearbeitbar, Spalten nach Inhalt, letzte füllt."""

    def __init__(self, spalten, parent=None):
        super().__init__(0, len(spalten), parent)
        self.setHorizontalHeaderLabels(spalten)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.horizontalHeader().setStretchLastSection(True)

    def fuellen(self, zeilen):
        """zeilen: [(Werte, Hintergrund oder None)]; None-Werte bleiben leer."""
        self.setRowCount(len(zeilen))
        for r, (werte, farbe) in enumerate(zeilen):
            for c, w in enumerate(werte):
                it = QTableWidgetItem("" if w is None else str(w))
                if farbe is not None:
                    it.setBackground(QBrush(farbe))
                self.setItem(r, c, it)
