"""Einheitliche Stangen-Bausteine (Auftrag „Einheitliches UI Nesting“, Patrick 30.11.2026, DESIGNVORSCHLAG zur
Freigabe): EINE Stangentabelle, EIN Detailbereich und EINE Kennzahlleiste für Stangenbild, Nesting-Arbeitsplatz,
Abmessungs-Fenster und Popup. Alles setzt auf dem Designsystem „Klar“ auf (design.py, stil.py, bausteine.py):
keine eigenen Farben außer den Teilfarben des Stangenbilds, Status nie nur über die Farbe.

Nur Oberfläche: alle Werte kommen aus dem Schnittplan bzw. Nesting-Ergebnis (stangen_bereiche, kennwerte), es wird
nichts neu gerechnet.

- StangenModell / StangenTabelle: je Stange eine Zeile gleicher Höhe (Nr., Abmessung, Länge, Belegung als Balken,
  Teile, Belegt, Rest, Ausnutzung mit Balken, Status-Chip); sortierbar, Filter über StangenFilter.
- StangenFilter: Suchfeld (Pos./Artikel), Abmessung, „Nur auffällige“; Zähler „x von y Stangen“.
- StangenZeichnung: das gemeinsame Stangenbild (stangen_ansicht.stange_zeichnen) einer Stange.
- StangenDetailBereich: Kopf (Stange n von m, Blättern, Status), Kennzahlleiste, Stangenbild, Teile-Tabelle,
  Hinweise. kompakt=True für schmale Spalten (Arbeitsplatz rechts, Popup).
- tabelle_einheitlich(view): gleiche Zeilenhöhe, keine doppelte Zeilennummer, Zahlen rechtsbündig.
"""
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, QSize, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QSizePolicy, QStyle, QStyledItemDelegate, QTableView, QTableWidget, QTableWidgetItem,
                               QToolButton, QVBoxLayout, QWidget)

from . import bausteine, design, rechnen, stil
from .stangen_bereiche import bereiche

ZEILE = 30                  # px: eine Zeilenhöhe für alle Stangen- und Teiletabellen dieses Bereichs
GUT, MITTEL = 0.85, 0.60    # Ausnutzung: ab GUT grün, ab MITTEL gelb, darunter rot (wie AnteilBalken bisher)
ROLLE_SORT = Qt.UserRole + 10
ROLLE_STANGE = Qt.UserRole + 11

NR, ABM, LAENGE, BELEGUNG, TEILE, BELEGT, REST, NUTZUNG, STATUS = range(9)
SPALTEN = {NR: "Nr.", ABM: "Abmessung · Werkstoff", LAENGE: "Länge [mm]", BELEGUNG: "Belegung", TEILE: "Teile",
           BELEGT: "Belegt bis [mm]", REST: "Rest [mm]", NUTZUNG: "Ausnutzung", STATUS: "Status"}
ALLE = tuple(SPALTEN)
KOMPAKT = (NR, BELEGUNG, TEILE, REST, NUTZUNG)
ZAHLEN = (NR, LAENGE, TEILE, BELEGT, REST)


def _z(w, n=0):
    from .stammdaten import zahl_als_text
    return "–" if w is None else zahl_als_text(w, n)


def ausnutzung_stufe(a):
    """ok / warnung / fehler für die Ausnutzung a (0..1): dieselben Schwellen überall."""
    return "ok" if a >= GUT else "warnung" if a >= MITTEL else "fehler"


def werte(s, rest_ok=None):
    """Kennzahlen einer Stange, gleiche Begriffe wie Schnittplan und Stangenbild (stangen_ansicht.kennwerte):
    laenge, teile_mm (Summe Teillängen), belegt (bis zum Ende des letzten Schnitts, inkl. Endbeschnitt und Fugen),
    rest (= Länge − belegt, inkl. Greiferrest), nutzung (Teile / Länge), teile, gemeinsam, rest_ok, status."""
    teile_mm = sum(float(t["laenge"]) for t in s["teile"])
    laenge = float(s["stange"])
    rest = laenge - float(s["end"]) - teile_mm - float(s.get("verlust") or 0.0)
    nutzung = teile_mm / laenge if laenge else 0.0
    gemeinsam = sum(1 for t in s["teile"] if t.get("trennung") == "gemeinsamer Schnitt")
    if not s["teile"]:
        status = ("neutral", "leer")
    elif nutzung < MITTEL:
        status = ("warnung", "geringe Ausnutzung")
    elif rest_ok:
        status = ("info", "Rest verwertbar")
    else:
        status = ("ok", "OK")
    return dict(laenge=laenge, teile_mm=teile_mm, belegt=laenge - rest, rest=rest, nutzung=nutzung,
                teile=len(s["teile"]), gemeinsam=gemeinsam, rest_ok=rest_ok, status=status)


def abm_text(s):
    return f"{s.get('profil', '')} · {rechnen.material_text(s.get('werkstoff', ''), s.get('oberflaeche'))}".strip(" ·")


def tabelle_einheitlich(view, zeile=ZEILE):
    """Gleiche Gestaltung aller Tabellen dieses Bereichs: feste Zeilenhöhe, ohne Zeilennummern links (die Nummer
    steht als Spalte), Kopf einzeilig, ganze Zeile wählen, keine Bearbeitung."""
    view.verticalHeader().setVisible(False)
    view.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
    view.verticalHeader().setDefaultSectionSize(zeile)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.setAlternatingRowColors(False)
    view.setShowGrid(False)
    view.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    view.horizontalHeader().setHighlightSections(False)
    view.setProperty("einheitlich", True)
    return view


def ist_zahl(text):
    """True, wenn die Zelle eine Zahl (mit Einheit) zeigt: dann rechtsbündig, damit Stellen untereinander stehen."""
    import re
    return bool(re.fullmatch(r"[−+-]?[\d.,]+( ?(%|mm|m|€|kg|s))?( ?[×x] ?[\d.,]+ ?m)?", str(text).strip()))


def zahlen_rechts(item):
    if ist_zahl(item.text()):
        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    return item


# ------------------------------------------------------------------ Belegungsbalken (eine Zeichenregel)
FARBE_ART = {"end": design.Z_GRAU_HELL, "schnitt": design.Z_SCHIEFER, "greif": design.Z_ROSA}


def balken_malen(p, r, s, farben, rest_ok=None):
    """Belegung der Stange s als flacher Balken im Rechteck r: Teile in Positionsfarbe, Fugen dunkel, Rest grün
    (verwertbar) bzw. hellrot (Verschnitt), Endbeschnitt grau, Greiferrest rot – wie das große Stangenbild."""
    L = max(float(s["stange"]), 1.0)
    for art, von, bis, t in bereiche(s):
        if art == "teil":
            f = farben.get(t["ref"], design.Z_BLAU) if t else design.Z_BLAU
        elif art == "rest":
            f = design.Z_GRUEN_HELL if rest_ok else "#F0B4B4"
        else:
            f = FARBE_ART.get(art, design.EINGABE_RAHMEN)
        a = r.left() + r.width() * von / L
        b = r.left() + r.width() * bis / L
        p.fillRect(QRectF(a, r.top(), max(b - a, 0.8), r.height()), stil.farbe(QColor(f).name()))
    p.setPen(QPen(stil.farbe("#8A96A3"), 0.8))
    p.drawRect(r)


def meter_malen(p, r, anteil, text):
    """Ausnutzung: Zahl rechts, davor ein schmaler Balken in der Stufenfarbe."""
    stufe = ausnutzung_stufe(anteil)
    farbe = {"ok": design.GRUEN, "warnung": "#B7791F", "fehler": design.ROT}[stufe]
    bw = max(24.0, r.width() - 58)
    b = QRectF(r.left() + 6, r.center().y() - 3, bw, 6)
    p.fillRect(b, stil.farbe(design.LINIE))
    p.fillRect(QRectF(b.left(), b.top(), b.width() * max(0.0, min(1.0, anteil)), b.height()), stil.farbe(farbe))
    p.setPen(stil.farbe(design.TEXT))
    p.drawText(QRectF(b.right() + 4, r.top(), r.right() - b.right() - 10, r.height()),
               Qt.AlignRight | Qt.AlignVCenter, text)


def chip_malen(p, r, stufe, text):
    schrift, flaeche, zeichen = design.CHIPS.get(stufe, design.CHIPS["neutral"])
    t = f"{zeichen} {text}".strip()
    fm = p.fontMetrics()
    w = min(r.width() - 8, fm.horizontalAdvance(t) + 16)
    c = QRectF(r.left() + 6, r.center().y() - 10, w, 20)
    p.setPen(Qt.NoPen)
    p.setBrush(stil.farbe(flaeche))
    p.drawRoundedRect(c, design.CHIP_ECKE, design.CHIP_ECKE)
    p.setPen(stil.farbe(schrift))
    p.drawText(c, Qt.AlignCenter, t)


# ------------------------------------------------------------------ Tabelle
class StangenModell(QAbstractTableModel):
    def __init__(self, spalten=ALLE):
        super().__init__()
        self.spalten = tuple(spalten)
        self.stangen, self.w, self.farben = [], [], {}

    def setzen(self, stangen, farben, rest_regel=None):
        self.beginResetModel()
        self.stangen = list(stangen)
        self.farben = farben
        self.w = []
        for s in self.stangen:
            try:
                ok = rest_regel(s) if rest_regel else None
            except (KeyError, TypeError, ValueError):
                ok = None
            self.w.append(werte(s, ok))
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.stangen)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.spalten)

    def headerData(self, c, o, rolle=Qt.DisplayRole):
        if o != Qt.Horizontal:
            return None
        sp = self.spalten[c]
        if rolle == Qt.DisplayRole:
            return SPALTEN[sp]
        if rolle == Qt.TextAlignmentRole:
            return int((Qt.AlignRight if sp in ZAHLEN else Qt.AlignLeft) | Qt.AlignVCenter)
        return None

    def data(self, i, rolle=Qt.DisplayRole):
        if not i.isValid():
            return None
        s, w, sp = self.stangen[i.row()], self.w[i.row()], self.spalten[i.column()]
        if rolle == ROLLE_STANGE:
            return s
        if rolle == Qt.DisplayRole:
            return {NR: str(s.get("nr", i.row() + 1)), ABM: abm_text(s), LAENGE: _z(w["laenge"]),
                    TEILE: str(w["teile"]), BELEGT: _z(w["belegt"], 1), REST: _z(w["rest"], 1),
                    NUTZUNG: rechnen.zahl(100 * w["nutzung"], 1) + " %", STATUS: w["status"][1]}.get(sp, "")
        if rolle == ROLLE_SORT:
            return {NR: s.get("nr", i.row()), ABM: abm_text(s), LAENGE: w["laenge"], BELEGUNG: w["nutzung"],
                    TEILE: w["teile"], BELEGT: w["belegt"], REST: w["rest"], NUTZUNG: w["nutzung"],
                    STATUS: w["status"][1]}[sp]
        if rolle == Qt.TextAlignmentRole:
            return int((Qt.AlignRight if sp in ZAHLEN else Qt.AlignLeft) | Qt.AlignVCenter)
        if rolle == Qt.ToolTipRole:
            return (f"Stange {s.get('nr')}: {w['teile']} Teile · belegt {_z(w['belegt'], 1)} mm · Rest "
                    f"{_z(w['rest'], 1)} mm · Ausnutzung {rechnen.zahl(100 * w['nutzung'], 1)} %")
        return None


class _Delegate(QStyledItemDelegate):
    def __init__(self, tabelle):
        super().__init__(tabelle)
        self.t = tabelle

    def paint(self, p, option, index):
        modell = self.t.modell
        quelle = self.t.proxy.mapToSource(index)
        sp = modell.spalten[quelle.column()]
        if sp not in (BELEGUNG, NUTZUNG, STATUS):
            return super().paint(p, option, index)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if option.state & QStyle.State_Selected:
            p.fillRect(option.rect, stil.farbe(design.AUSWAHL))
        r = QRectF(option.rect).adjusted(0, 0, -2, 0)
        s, w = modell.stangen[quelle.row()], modell.w[quelle.row()]
        if sp == BELEGUNG:
            balken_malen(p, QRectF(r.left() + 6, r.center().y() - 5, r.width() - 12, 10), s, modell.farben,
                         w["rest_ok"])
        elif sp == NUTZUNG:
            meter_malen(p, r, w["nutzung"], rechnen.zahl(100 * w["nutzung"], 1) + " %")
        else:
            chip_malen(p, r, *w["status"])
        p.restore()

    def sizeHint(self, option, index):
        return QSize(super().sizeHint(option, index).width(), ZEILE)


class _Proxy(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.suche, self.abm, self.auffaellig = "", "", False
        self.setSortRole(ROLLE_SORT)

    def filterAcceptsRow(self, r, _parent):
        m = self.sourceModel()
        s, w = m.stangen[r], m.w[r]
        if self.abm and abm_text(s) != self.abm:
            return False
        if self.auffaellig and w["status"][0] in ("ok", "neutral"):
            return False
        if self.suche:
            such = self.suche.casefold()
            return any(such in f"{t.get('pos', '')} {t.get('artikel', '')}".casefold() for t in s["teile"])
        return True


class StangenTabelle(QTableView):
    """Stangenliste in einheitlicher Form. Signal gewaehlt(Nr.) bei Wahl einer Zeile, doppelklick(Nr.)."""
    gewaehlt = Signal(object)
    doppelklick = Signal(object)

    def __init__(self, spalten=ALLE):
        super().__init__()
        self.modell = StangenModell(spalten)
        self.proxy = _Proxy()
        self.proxy.setSourceModel(self.modell)
        self.setModel(self.proxy)
        self.setItemDelegate(_Delegate(self))
        tabelle_einheitlich(self)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setSortingEnabled(True)
        self.sortByColumn(0, Qt.AscendingOrder)
        self.setMouseTracking(True)
        k = self.horizontalHeader()
        k.setStretchLastSection(False)
        for c, sp in enumerate(self.modell.spalten):
            if sp == BELEGUNG:
                k.setSectionResizeMode(c, QHeaderView.Stretch)
            else:
                k.setSectionResizeMode(c, QHeaderView.Interactive)
                self.setColumnWidth(c, {NR: 48, ABM: 210, LAENGE: 86, TEILE: 56, BELEGT: 116, REST: 86, NUTZUNG: 124,
                                        STATUS: 170}[sp])
        self.selectionModel().currentRowChanged.connect(self._zeile)
        self.doubleClicked.connect(lambda i: self.doppelklick.emit(self._nr(i)))

    aktion = Signal(str, object)         # (Name, Nr.): "detail", "nesting", "position"

    def menue(self, nr, nesting=True):
        """Kontextmenü einer Stange, gleich in allen Stangenlisten (Einträge mit Symbol, Hauptaktion zuerst)."""
        from PySide6.QtWidgets import QMenu
        from . import nesting_ansicht_ui as ui
        m = QMenu(self)
        for name, text, sym, an in (("detail", f"Stange {nr} im Detail zeigen", "blick", True),
                                    ("nesting", f"Stange {nr} im Nesting-Arbeitsplatz bearbeiten …", "muster", nesting),
                                    ("position", "Zur ersten Position dieser Stange", "liste", True)):
            if an:
                a = m.addAction(ui.symbol(sym, 16), text)
                a.triggered.connect(lambda _=False, n=name: self.aktion.emit(n, nr))
        return m

    def contextMenuEvent(self, e):
        nr = self._nr(self.indexAt(e.pos()))
        if nr is not None:
            self.menue(nr, getattr(self, "nesting_an", True)).exec(e.globalPos())

    def setzen(self, stangen, farben, rest_regel=None):
        nr = self.aktuelle()
        self.modell.setzen(stangen, farben, rest_regel)
        if nr is not None:
            self.waehlen(nr, melden=False)

    def _nr(self, i):
        s = self.proxy.data(i, ROLLE_STANGE) if i.isValid() else None
        return None if s is None else s.get("nr")

    def _zeile(self, i, _alt=None):
        nr = self._nr(i)
        if nr is not None:
            self.gewaehlt.emit(nr)

    def aktuelle(self):
        return self._nr(self.currentIndex())

    def waehlen(self, nr, melden=True):
        for r in range(self.proxy.rowCount()):
            i = self.proxy.index(r, 0)
            if self._nr(i) == nr:
                if not melden:
                    self.selectionModel().blockSignals(True)
                self.setCurrentIndex(i)
                self.selectionModel().blockSignals(False)
                self.scrollTo(i)
                return True
        return False


class StangenFilter(QWidget):
    """Filterzeile über der Stangentabelle: Suche nach Pos./Artikel, Abmessung, nur auffällige Stangen, Zähler."""

    def __init__(self, tabelle):
        super().__init__()
        self.t = tabelle
        z = QHBoxLayout(self)
        z.setContentsMargins(0, 0, 0, 0)
        z.setSpacing(design.ABSTAND_KLEIN)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Pos. oder Artikel")
        self.suche.setClearButtonEnabled(True)
        self.suche.setMaximumWidth(240)
        self.suche.setMinimumWidth(170)            # Platzhalter bleibt lesbar, auch im schmalen Staffel-Reiter
        self.abm = QComboBox()
        self.abm.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.abm.setMinimumContentsLength(12)      # lange Abmessungen kürzen statt die Zeile zu verbreitern
        self.abm.setMaximumWidth(260)
        self.auff = QToolButton()
        self.auff.setText("Nur auffällige")
        self.auff.setCheckable(True)
        self.auff.setObjectName("nestwz")
        self.auff.setToolTip("Nur Stangen mit geringer Ausnutzung oder verwertbarem Rest zeigen")
        self.zaehler = QLabel("")
        self.zaehler.setObjectName("nebentext")
        for w in (self.suche, self.abm, self.auff):
            z.addWidget(w)
        z.addStretch(1)
        z.addWidget(self.zaehler)
        self.suche.textChanged.connect(self._neu)
        self.abm.currentIndexChanged.connect(self._neu)
        self.auff.toggled.connect(self._neu)

    def setzen(self):
        namen = sorted({abm_text(s) for s in self.t.modell.stangen})
        alt = self.abm.currentText()
        self.abm.blockSignals(True)
        self.abm.clear()
        self.abm.addItem("Alle Abmessungen")
        self.abm.addItems(namen)
        self.abm.setCurrentText(alt if alt in namen else "Alle Abmessungen")
        self.abm.blockSignals(False)
        self.abm.setVisible(len(namen) > 1)
        self._neu()

    def _neu(self, *_):
        p = self.t.proxy
        p.suche = self.suche.text().strip()
        p.abm = "" if self.abm.currentIndex() <= 0 else self.abm.currentText()
        p.auffaellig = self.auff.isChecked()
        p.invalidateFilter()
        n, alle = p.rowCount(), self.t.modell.rowCount()
        self.zaehler.setText(f"{n} {'Stange' if alle == 1 else 'Stangen'}" if n == alle else f"{n} von {alle} Stangen")


# ------------------------------------------------------------------ Stangenbild einer Stange
class StangenZeichnung(QWidget):
    """Eine Stange groß, gezeichnet mit dem gemeinsamen Stangenbild (Maßkette, Lineal, Fugen, Rest grün/rot)."""
    teil = Signal(int)

    def __init__(self, hoehe=96):
        super().__init__()
        self.s, self.farben, self.rest_ok, self.markiert, self.treffer = None, {}, None, None, []
        self.setMinimumHeight(hoehe)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def setzen(self, s, farben, rest_ok=None, markiert=None):
        self.s, self.farben, self.rest_ok, self.markiert = s, farben, rest_ok, markiert
        self.update()

    def paintEvent(self, _):
        if not self.s:
            return
        from .stangen_ansicht import MASS_HOEHE, stange_zeichnen
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x0, breite = 8, max(self.width() - 16, 10)
        hb = max(24, self.height() - MASS_HOEHE - 34)
        m = breite / max(float(self.s["stange"]), 1.0)
        self.treffer = stange_zeichnen(p, self.s, x0, 16, hb, m, self.farben, rest_verwertbar=self.rest_ok,
                                       gewaehlt=self.markiert) or []
        p.end()

    def mousePressEvent(self, e):
        for r, _t, platz in self.treffer:
            if r.contains(e.position()):
                self.teil.emit(platz)
                return


# ------------------------------------------------------------------ Detailbereich
TEILE_SPALTEN = ("Platz", "Pos.", "Artikel", "Länge [mm]", "von [mm]", "bis [mm]", "Trennung")


class StangenDetailBereich(QFrame):
    """Detail einer Stange, überall gleich aufgebaut: Kopf (Stange n von m, Status, Blättern), Kennzahlleiste,
    Stangenbild, Teile-Tabelle, Hinweise. kompakt=True: Kennzahlen als Wertzeilen, ohne Teile-Tabelle."""
    blaettern = Signal(object)
    teil = Signal(str)
    doppelklick = Signal(str)

    def __init__(self, kompakt=False):
        super().__init__()
        self.setObjectName("detailbereich")
        self.kompakt = kompakt
        self.nummern, self.s = [], None
        v = QVBoxLayout(self)
        v.setContentsMargins(design.ABSTAND_GROSS, design.ABSTAND, design.ABSTAND_GROSS, design.ABSTAND)
        v.setSpacing(design.ABSTAND)
        kopf = QHBoxLayout()
        kopf.setSpacing(design.ABSTAND_KLEIN)
        self.zurueck, self.vor = QToolButton(), QToolButton()
        for k, pfeil, tipp in ((self.zurueck, "◀  Vorige", "Vorige Stange"), (self.vor, "Nächste  ▶", "Nächste Stange")):
            k.setText(pfeil.split()[0] if kompakt and pfeil.startswith("◀") else pfeil.split()[-1] if kompakt else pfeil)
            k.setObjectName("nestwz")
            k.setToolTip(tipp)
        self.zurueck.clicked.connect(lambda: self._blaettern(-1))
        self.vor.clicked.connect(lambda: self._blaettern(1))
        self.titel = QLabel("")
        self.titel.setObjectName("abschnitt_gross")
        self.von = QLabel("")
        self.von.setObjectName("nebentext")
        self.status = bausteine.chip("", "neutral")
        kopf.addWidget(self.titel)
        kopf.addWidget(self.von)
        kopf.addWidget(self.status)
        kopf.addStretch(1)
        kopf.addWidget(self.zurueck)
        kopf.addWidget(self.vor)
        v.addLayout(kopf)
        self.unter = QLabel("")
        self.unter.setObjectName("nebentext")
        v.addWidget(self.unter)
        eintraege = [("laenge", "Ausgangslänge", ""), ("belegt", "Belegt bis", ""), ("rest", "Rest inkl. Greiferrest", ""),
                     ("nutzung", "Ausnutzung", ""), ("teile", "Teile", ""), ("gemeinsam", "gem. Schnitte", "")]
        self.kz_titel = {k: titel for k, titel, _ in eintraege}
        if kompakt:
            self.kz = bausteine.wertzeilen([(t, "") for _, t, _ in eintraege])
            self.kz.werte = {k: self.kz.werte[t] for k, t, _ in eintraege}
        else:
            self.kz = bausteine.kennzahlleiste(eintraege)
            self.kz.setObjectName("kennzahlleiste_innen")       # im Detailbereich ohne eigenen Rahmen
            self.kz.layout().setContentsMargins(0, 0, 0, 0)
        self.bild = StangenZeichnung(82 if kompakt else 104)
        if kompakt:
            self.setMinimumWidth(0)
            self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            self.bild.setMinimumWidth(0)
            self.bild.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            self.unter.setWordWrap(True)
        self.bild.teil.connect(self._teil_platz)
        v.addWidget(self.bild)
        v.addWidget(self.kz)
        self.hinweis = bausteine.hinweisband("", "info")
        self.hinweis.hide()
        v.addWidget(self.hinweis)
        self.teile = None
        if not kompakt:
            t = QLabel("Teile auf der Stange")
            t.setObjectName("abschnitt")
            v.addWidget(t)
            self.teile = tabelle_einheitlich(QTableWidget(0, len(TEILE_SPALTEN)))
            self.teile.setHorizontalHeaderLabels(TEILE_SPALTEN)
            self.teile.horizontalHeader().setStretchLastSection(True)
            self.teile.setWordWrap(False)
            for c, b in enumerate((56, 56, 160, 96, 96, 96)):
                self.teile.setColumnWidth(c, b)
            self.teile.itemSelectionChanged.connect(self._teil_zeile)
            self.teile.cellDoubleClicked.connect(self._teil_doppel)
            self.teile.setToolTip("Zeile wählen: Teil im Bild hervorheben · Doppelklick: zur Position")
            v.addWidget(self.teile, 1)
        else:
            v.addStretch(1)

    def _blaettern(self, schritt):
        if self.s is None or self.s.get("nr") not in self.nummern:
            return
        i = self.nummern.index(self.s["nr"]) + schritt
        if 0 <= i < len(self.nummern):
            self.blaettern.emit(self.nummern[i])

    def _teil_platz(self, platz):
        if self.s and 0 <= platz < len(self.s["teile"]):
            self.teil.emit(self.s["teile"][platz]["ref"])
            if self.teile is not None:
                self.teile.selectRow(platz)

    def _teil_doppel(self, r, _c=None):
        if self.s and 0 <= r < len(self.s["teile"]):
            self.doppelklick.emit(self.s["teile"][r]["ref"])

    def markieren(self, ref):
        """Teil ref hervorheben (Bild und Zeile), None = keins."""
        platz = next((i for i, t in enumerate(self.s["teile"]) if t["ref"] == ref), None) if self.s and ref else None
        self.bild.setzen(self.s, self.bild.farben, self.bild.rest_ok, platz)
        if self.teile is not None and platz is not None and self.teile.currentRow() != platz:
            self.teile.blockSignals(True)
            self.teile.selectRow(platz)
            self.teile.blockSignals(False)

    def _teil_zeile(self):
        r = self.teile.currentRow()
        if self.s and 0 <= r < len(self.s["teile"]):
            self.bild.setzen(self.s, self.bild.farben, self.bild.rest_ok, r)
            self.teil.emit(self.s["teile"][r]["ref"])

    def setzen(self, s, farben, nummern, rest_ok=None, zusatz=None):
        """s = Stange des Schnittplans, nummern = alle Nummern zum Blättern, zusatz = [(Titel, Wert)] weitere
        Werte (z. B. Gewicht, Material €) nur wenn berechnet."""
        self.s, self.nummern = s, list(nummern)
        if s is None:
            self.titel.setText("Keine Stange gewählt")
            self.von.setText("")
            self.status.hide()
            self.bild.setzen(None, {})
            return
        w = werte(s, rest_ok)
        nr = s.get("nr")
        self.titel.setText(f"Stange {nr}" if not s.get("rest") else f"Reststück {s.get('rest')}")
        self.von.setText(f"von {len(self.nummern)}" if self.nummern else "")
        bausteine.chip_setzen(self.status, w["status"][1], w["status"][0])
        self.status.show()
        i = self.nummern.index(nr) if nr in self.nummern else -1
        self.zurueck.setEnabled(i > 0)
        self.vor.setEnabled(0 <= i < len(self.nummern) - 1)
        self.unter.setText(f"{abm_text(s)} · {_z(w['laenge'])} mm"
                           + "".join(f" · {a} {b}" for a, b in (zusatz or [])))
        txt = dict(laenge=f"{_z(w['laenge'])} mm", belegt=f"{_z(w['belegt'], 1)} mm", rest=f"{_z(w['rest'], 1)} mm",
                   nutzung=f"{rechnen.zahl(100 * w['nutzung'], 1)} %", teile=str(w["teile"]),
                   gemeinsam=str(w["gemeinsam"]))
        for k, t in txt.items():
            self.kz.werte[k].setText(t)
        self.bild.setzen(s, farben, rest_ok)
        hinweise = []
        if w["status"][0] == "warnung":
            hinweise.append(f"Geringe Ausnutzung ({rechnen.zahl(100 * w['nutzung'], 1)} %): Rest "
                            f"{_z(w['rest'], 1)} mm ist Verschnitt.")
        if rest_ok:
            hinweise.append(f"Rest {_z(w['rest'], 1)} mm ist verwertbar (nur Meldung, kein Restelager).")
        self.hinweis.setVisible(bool(hinweise))
        if hinweise:
            self.hinweis.text.setText(" ".join(hinweise))
        if self.teile is not None:
            self.teile.setRowCount(len(s["teile"]))
            for r, t in enumerate(s["teile"]):
                zellen = (str(r + 1), "" if t.get("pos") is None else str(t["pos"]), t.get("artikel") or "",
                          _z(t["laenge"], 1), _z(t["von"], 1), _z(t["bis"], 1), t.get("trennung") or "")
                for c, x in enumerate(zellen):
                    it = QTableWidgetItem(x)
                    if c in (0, 1, 3, 4, 5):
                        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    self.teile.setItem(r, c, it)

    def text(self):
        return " ".join([self.titel.text(), self.von.text(), self.status.text(), self.unter.text()]
                        + [f"{self.kz_titel[k]} {w.text()}" for k, w in self.kz.werte.items()])
