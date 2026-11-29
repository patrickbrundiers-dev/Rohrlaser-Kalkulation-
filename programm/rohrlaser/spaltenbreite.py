"""Spaltenbreite und Zeilenhöhe der Tabellen automatisch an den Inhalt anpassen.

Regeln (für alle Tabellen gleich, damit das Layout ruhig und übersichtlich bleibt):
- Spalte so breit wie Inhalt bzw. Kopf (Kopf höchstens zweizeilig, kein Wort abgeschnitten), höchstens MAX_BREITE.
  Bricht ein Titel bei der Spaltenbreite in drei oder vier Zeilen um, wird der Kopf so hoch (kopf_hoehe).
- Beim ersten Füllen werden alle Spalten eingepasst, danach wachsen sie nur noch (nie schmaler), damit die Tabelle
  beim Tippen nicht springt.
- Eine Spalte, die der Benutzer mit der Maus breiter oder schmaler zieht, bleibt so – auch nach einem Neustart
  (Layout-Plan L15): die Breite wird je Tabelle und Spaltentitel in der Einstellung SPEICHER_NAME gemerkt (nur
  dieser Arbeitsplatz). Rechtsklick auf den Spaltenkopf → „Spaltenbreiten zurücksetzen“ passt wieder alles an.
- Zeilen mit langem Text werden höher (Text umgebrochen), höchstens MAX_ZEILEN Textzeilen; der Rest wird mit …
  gekürzt und steht vollständig im Tooltip. Zeilen ohne langen Text bleiben einzeilig, damit wenig gescrollt wird.
- Bei sehr vielen Zeilen (über MAX_ANZAHL) bleiben die Zeilen einzeilig (Geschwindigkeit), nur Unterzeilen
  (Zusatzarbeiten unter der Position, unterzeilen.py) machen sie höher.
- Die Spaltenbreite richtet sich nach den sichtbaren und höchstens PRUEF_ZEILEN Zeilen (Geschwindigkeit: die
  Angebotsliste mit 1.000 Angeboten brauchte sonst 4,6 s je Taste im Suchfeld; Performance-Audit F1, 23.10.2026).
  Ein sehr langer Eintrag weiter unten kann dann gekürzt sein, er steht vollständig im Tooltip.
- Eine Tabelle, die gerade nicht zu sehen ist (anderer Reiter), wird erst beim Zeigen eingepasst (Performance-Audit
  22.10.2026: das Einpassen verdeckter Tabellen kostete beim Angebots-PDF eines Angebots mit 200 Positionen ~20 s).
"""
from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction, QFont, QFontMetrics, QGuiApplication

MAX_BREITE = 260
MIN_BREITE = 40
MAX_ZEILEN = 3
MAX_ANZAHL = 500
PRUEF_ZEILEN = 100
SPEICHER_NAME = "ansicht_spaltenbreiten"     # {Tabelle: {Spaltentitel: Breite}}; keine EINSTELLUNG, daher nie geteilt
_db = None                                   # Datenbank fürs Merken, setzt das Hauptfenster (speicher_setzen)


def speicher_setzen(db):
    global _db
    _db = db


def _gemerkt():
    try:
        return dict(_db.einstellung(SPEICHER_NAME) or {}) if _db is not None else {}
    except Exception:           # z. B. Datendatei gerade nicht lesbar: dann eben ohne gemerkte Breiten
        return {}


def _merken(schluessel, breiten):
    if _db is None or getattr(_db, "nur_lesen", False):
        return
    alle = _gemerkt()
    if breiten:
        alle[schluessel] = breiten
    else:
        alle.pop(schluessel, None)
    try:
        _db.einstellung_setzen(SPEICHER_NAME, alle)
    except Exception:
        pass


SPALTEN_NAME = "ansicht_spalten"     # {Tabelle: {"aus": [Spaltentitel], "folge": [Spaltentitel]}}; nur dieser Platz


def _spalten_gemerkt():
    try:
        return dict(_db.einstellung(SPALTEN_NAME) or {}) if _db is not None else {}
    except Exception:           # noqa: BLE001
        return {}


def _spalten_setzen(schluessel, daten):
    if _db is None or getattr(_db, "nur_lesen", False):
        return
    alle = _spalten_gemerkt()
    if daten.get("aus") or daten.get("folge"):
        alle[schluessel] = daten
    else:
        alle.pop(schluessel, None)
    try:
        _db.einstellung_setzen(SPALTEN_NAME, alle)
    except Exception:           # noqa: BLE001
        from . import protokoll
        protokoll.warnung("Gewählte Spalten nicht gemerkt")


def tabellen_schluessel(ansicht):
    """Kennung einer Tabelle fürs Merken: Name der Ansicht, sonst Modellklasse und Titel der ersten Spalte."""
    if ansicht.objectName():
        return ansicht.objectName()
    m = ansicht.model()
    quelle = m.sourceModel() if hasattr(m, "sourceModel") and m.sourceModel() is not None else m
    return f"{type(quelle).__name__}:{m.headerData(0, Qt.Horizontal, Qt.DisplayRole) or ''}"


def _titel(ansicht, c):
    return str(ansicht.model().headerData(c, Qt.Horizontal, Qt.DisplayRole) or "")


def _kopf_rand(ansicht):
    """Platz im Spaltenkopf neben dem Text: Innenabstand je nach Dichte und der Sortierpfeil (der fehlte bisher,
    dann stand z. B. „Programmierzei“ im Kopf; Dunkelmodus verbessern 24.10.2026)."""
    from . import stil
    rand = {"kompakt": 16, "komfortabel": 26}.get(stil._dichte, 20)
    kopf = ansicht.horizontalHeader()
    if kopf.isSortIndicatorShown() or getattr(ansicht, "isSortingEnabled", lambda: False)():
        rand += 14
    return rand


def wortbreite(ansicht, c):
    """Breite des längsten Worts im Spaltenkopf samt Rand: schmaler wird eine Spalte nie (auch nicht von Hand)."""
    schrift = QFont(ansicht.horizontalHeader().font())
    schrift.setBold(True)
    fm = QFontMetrics(schrift)
    return max([fm.horizontalAdvance(w) for w in _titel(ansicht, c).split()] or [0]) + _kopf_rand(ansicht)


def kopfbreite(ansicht, c):
    """Breite, die der Spaltenkopf mindestens braucht: höchstens zweizeilig, kein Wort abgeschnitten."""
    schrift = QFont(ansicht.horizontalHeader().font())
    schrift.setBold(True)           # Spaltenköpfe sind fett (STIL), sonst wird der Kopf abgeschnitten
    fm = QFontMetrics(schrift)
    titel = _titel(ansicht, c)
    woerter = [fm.horizontalAdvance(w) for w in titel.split()] or [0]
    return max(max(woerter), fm.horizontalAdvance(titel) / 2) + _kopf_rand(ansicht)


def kopf_zeilen(ansicht, c, breite=None):
    """Textzeilen, die der Spaltenkopf bei seiner Breite umgebrochen braucht (fett, wie im STIL)."""
    titel = _titel(ansicht, c)
    if not titel:
        return 1
    schrift = QFont(ansicht.horizontalHeader().font())
    schrift.setBold(True)
    fm = QFontMetrics(schrift)
    frei = max(10, int((ansicht.columnWidth(c) if breite is None else breite) - _kopf_rand(ansicht)))
    r = fm.boundingRect(0, 0, frei, 100000, int(Qt.AlignCenter | Qt.TextWordWrap), titel)
    return max(1, round(r.height() / max(1, fm.lineSpacing())))


def kopf_hoehe(ansicht):
    """Höhe des Spaltenkopfs, damit auch drei- und vierzeilige Titel ganz zu sehen sind (Laptop-Test 29.11.2026:
    „Laserzeit berechnet je Teil [s]“ unten abgeschnitten); mindestens zweizeilig wie bisher, höchstens vier Zeilen."""
    kopf = ansicht.horizontalHeader()
    schrift = QFont(kopf.font())
    schrift.setBold(True)
    zeile = QFontMetrics(schrift).lineSpacing()
    m = ansicht.model()
    zeilen = 2
    if m is not None:
        for c in range(m.columnCount()):
            if not ansicht.isColumnHidden(c):
                zeilen = max(zeilen, min(4, kopf_zeilen(ansicht, c)))
                if zeilen >= 4:
                    break
    return zeilen * zeile + 12


def kopf_hoehe_setzen(ansicht):
    """Kopf auf kopf_hoehe bringen; nur wachsen lassen, was ein anderer (setMinimumHeight in der Tabelle) vorgibt."""
    kopf = ansicht.horizontalHeader()
    vorgabe = getattr(ansicht, "_kopf_vorgabe", None)
    if vorgabe is None:
        vorgabe = ansicht._kopf_vorgabe = kopf.minimumHeight()
    h = max(vorgabe, kopf_hoehe(ansicht))
    if kopf.minimumHeight() != h:
        kopf.setMinimumHeight(h)


def passende_breite(ansicht, c, max_breite=MAX_BREITE):
    inhalt = ansicht.sizeHintForColumn(c) + 8
    return int(min(max(kopfbreite(ansicht, c), inhalt, MIN_BREITE), max_breite))


class AutoGroesse(QObject):
    """Hält Spaltenbreiten und Zeilenhöhen einer QTableView passend zum Inhalt (Regeln oben).
    Wird an die Ansicht gehängt (ansicht.auto_groesse); Änderungen am Modell lösen die Anpassung gesammelt aus."""

    def __init__(self, ansicht, max_breite=MAX_BREITE, max_zeilen=MAX_ZEILEN, max_anzahl=MAX_ANZAHL):
        super().__init__(ansicht)
        self.ansicht, self.max_breite, self.max_zeilen, self.max_anzahl = ansicht, max_breite, max_zeilen, max_anzahl
        self.von_hand = set()          # vom Benutzer gezogene Spalten
        self.eingepasst = False        # erstes Einpassen mit Daten erledigt
        self._selbst = False
        self._offen = False            # Anpassen steht aus, bis die Tabelle zu sehen ist
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(0)
        self._timer.timeout.connect(self.anpassen)
        ansicht.setWordWrap(True)
        ansicht.setAlternatingRowColors(True)      # Zebra-Zeilen wie in den PDF-Listen
        ansicht.setTextElideMode(Qt.ElideRight)
        kopf = ansicht.horizontalHeader()
        kopf.sectionResized.connect(self._gezogen)
        kopf.setResizeContentsPrecision(PRUEF_ZEILEN)      # sizeHintForColumn: sichtbare + bis zu so viele Zeilen
        zuruecksetzen = QAction("Spaltenbreiten zurücksetzen", kopf)
        zuruecksetzen.triggered.connect(self.zuruecksetzen)
        kopf.addAction(zuruecksetzen)
        if kopf.contextMenuPolicy() == Qt.DefaultContextMenu:
            kopf.setContextMenuPolicy(Qt.ActionsContextMenu)
        # Spalten ein-/ausblenden und verschieben (Design- und Layout-Update 19.11.2026), gemerkt je Tabelle und
        # Benutzer-Arbeitsplatz unter SPALTEN_NAME; Tabellen mit eigener Spaltenwahl (Positionen: „Weitere Spalten“)
        # setzen ansicht.spalten_selbst = True vor AutoGroesse und bleiben außen vor.
        self.spalten_menue = None
        if not getattr(ansicht, "spalten_selbst", False):
            from PySide6.QtWidgets import QMenu
            self.spalten_menue = QMenu("Spalten ein-/ausblenden", kopf)
            self.spalten_menue.aboutToShow.connect(self._spalten_menue_fuellen)
            kopf.addAction(self.spalten_menue.menuAction())
            folge = QAction("Spaltenreihenfolge zurücksetzen", kopf)
            folge.triggered.connect(self.reihenfolge_zuruecksetzen)
            kopf.addAction(folge)
            kopf.setSectionsMovable(True)
            kopf.sectionMoved.connect(lambda *_: None if self._selbst else self._spalten_merken())
        self._merk_timer = QTimer(self)
        self._merk_timer.setSingleShot(True)
        self._merk_timer.setInterval(400)
        self._merk_timer.timeout.connect(self.merken)
        # Köpfe zweizeilig (Regel oben), sonst wird ein langer Kopf trotz passender Breite abgeschnitten
        kopf.setDefaultAlignment(Qt.AlignCenter | Qt.TextWordWrap)
        kopf.setMinimumHeight(max(kopf.minimumHeight(), 2 * kopf.fontMetrics().lineSpacing() + 12))
        m = ansicht.model()
        for signal in (m.modelReset, m.layoutChanged, m.rowsInserted, m.rowsRemoved, m.dataChanged, m.columnsInserted):
            signal.connect(self.spaeter)
        ansicht.auto_groesse = self
        ansicht.installEventFilter(self)
        self.spaeter()

    @staticmethod
    def _maus():
        return QGuiApplication.mouseButtons() != Qt.NoButton

    def _gezogen(self, c, alt, neu):
        # Ein- und Ausblenden (Breite 0) und die gestreckte letzte Spalte sind keine Benutzeränderung
        if self._selbst or not alt or not neu or not self._maus():
            return
        kopf = self.ansicht.horizontalHeader()
        if kopf.stretchLastSection() and c == kopf.logicalIndex(kopf.count() - 1):
            return
        self.von_hand.add(c)
        self._merk_timer.start()
        kopf_hoehe_setzen(self.ansicht)      # schmaler gezogen: Titel braucht ggf. eine Zeile mehr

    def merken(self):
        """Breiten der von Hand gezogenen Spalten unter dem Spaltentitel speichern."""
        a = self.ansicht
        if a.model() is None:
            return
        schl = tabellen_schluessel(a)
        breiten = dict(_gemerkt().get(schl) or {})
        for c in self.von_hand:
            if c < a.model().columnCount() and not a.isColumnHidden(c) and _titel(a, c):
                breiten[_titel(a, c)] = a.columnWidth(c)
        _merken(schl, breiten)

    # -------------------------------------------------------------- Spalten ein/aus, Reihenfolge
    def _spalten_menue_fuellen(self):
        a, m = self.ansicht, self.ansicht.model()
        menue = self.spalten_menue
        menue.clear()
        sichtbar = [c for c in range(m.columnCount()) if not a.isColumnHidden(c)]
        for c in range(m.columnCount()):
            titel = _titel(a, c).replace("\n", " ")
            if not titel:
                continue
            x = menue.addAction(titel)
            x.setCheckable(True)
            x.setChecked(not a.isColumnHidden(c))
            x.setEnabled(a.isColumnHidden(c) or len(sichtbar) > 1)     # die letzte sichtbare bleibt
            x.toggled.connect(lambda an, c=c: self.spalte_zeigen(c, an))

    def spalte_zeigen(self, c, an):
        """Spalte c ein- oder ausblenden und merken."""
        self.ansicht.setColumnHidden(c, not an)
        t = _titel(self.ansicht, c)
        self._benutzer_aus = (getattr(self, "_benutzer_aus", set()) | {t}) if not an else \
            (getattr(self, "_benutzer_aus", set()) - {t})
        self._benutzer_an = (getattr(self, "_benutzer_an", set()) | {t}) if an else \
            (getattr(self, "_benutzer_an", set()) - {t})
        if an:
            self.einpassen([c])
        self._spalten_merken()

    def _spalten_merken(self):
        a, m = self.ansicht, self.ansicht.model()
        if m is None:
            return
        kopf = a.horizontalHeader()
        daten = {"aus": [_titel(a, c) for c in range(m.columnCount()) if a.isColumnHidden(c) and _titel(a, c)
                         and _titel(a, c) in self._von_benutzer_aus()],
                 "folge": [_titel(a, kopf.logicalIndex(v)) for v in range(kopf.count())]}
        if not any(kopf.logicalIndex(v) != v for v in range(kopf.count())):
            daten["folge"] = []
        _spalten_setzen(tabellen_schluessel(a), daten)

    def _von_benutzer_aus(self):
        """Titel der vom Benutzer ausgeblendeten Spalten: gemerkte plus gerade im Menü ausgeschaltete. Vom Programm
        ausgeblendete Spalten (z. B. Funktion aus) gelten nicht als Benutzerwahl."""
        if self.spalten_menue is None:
            return set()
        aus = set((_spalten_gemerkt().get(tabellen_schluessel(self.ansicht)) or {}).get("aus") or ())
        return (aus | getattr(self, "_benutzer_aus", set())) - getattr(self, "_benutzer_an", set())

    def ohne_spaltenwahl(self):
        """Für Tabellen mit eigener Spaltenwahl (Positionen: „Weitere Spalten“): kein Menü, nicht verschiebbar."""
        if self.spalten_menue is None:
            return
        kopf = self.ansicht.horizontalHeader()
        for x in list(kopf.actions()):
            if x is self.spalten_menue.menuAction() or x.text() == "Spaltenreihenfolge zurücksetzen":
                kopf.removeAction(x)
        kopf.setSectionsMovable(False)
        self.spalten_menue = None

    def _spalten_anwenden(self, folge=True):
        """Gemerkte Wahl anwenden: ausgeblendete Spalten (nach jedem Füllen, denn manche Tabellen zeigen Spalten mit
        Inhalt von selbst wieder) und beim ersten Füllen die Reihenfolge."""
        if self.spalten_menue is None or self.ansicht.model() is None:
            return
        a, m = self.ansicht, self.ansicht.model()
        daten = _spalten_gemerkt().get(tabellen_schluessel(a)) or {}
        if not daten:
            return
        titel = {_titel(a, c): c for c in range(m.columnCount())}
        self._selbst = True
        try:
            for t in daten.get("aus") or ():
                if t in titel and not a.isColumnHidden(titel[t]) and \
                        sum(not a.isColumnHidden(c) for c in range(m.columnCount())) > 1:
                    a.setColumnHidden(titel[t], True)
            kopf = a.horizontalHeader()
            for ziel, t in enumerate(daten.get("folge") or () if folge else ()):
                if t in titel and ziel < kopf.count():
                    kopf.moveSection(kopf.visualIndex(titel[t]), ziel)
        finally:
            self._selbst = False

    def reihenfolge_zuruecksetzen(self):
        kopf = self.ansicht.horizontalHeader()
        self._selbst = True
        try:
            for c in range(kopf.count()):
                kopf.moveSection(kopf.visualIndex(c), c)
        finally:
            self._selbst = False
        self._spalten_merken()

    def _gemerkte_anwenden(self):
        a, m = self.ansicht, self.ansicht.model()
        breiten = _gemerkt().get(tabellen_schluessel(a)) or {}
        if not breiten:
            return
        kopf = a.horizontalHeader()
        letzte = kopf.logicalIndex(kopf.count() - 1) if kopf.stretchLastSection() else None
        self._selbst = True
        try:
            for c in range(m.columnCount()):
                b = breiten.get(_titel(a, c))
                if isinstance(b, int) and b > 0 and c != letzte and not a.isColumnHidden(c):
                    # gemerkte Breite nie schmaler als das längste Wort des Kopfes (sonst „Programmierzei“)
                    a.setColumnWidth(c, max(b, MIN_BREITE // 2, min(wortbreite(a, c), self.max_breite)))
                    self.von_hand.add(c)
        finally:
            self._selbst = False

    def zuruecksetzen(self):
        """Gemerkte Breiten dieser Tabelle löschen und alle Spalten neu einpassen."""
        self._merk_timer.stop()
        _merken(tabellen_schluessel(self.ansicht), {})
        self.von_hand.clear()
        self.eingepasst = False
        self.anpassen()

    def spaeter(self, *_):
        self._timer.start()

    def eventFilter(self, obj, ereignis):
        if obj is self.ansicht and ereignis.type() == QEvent.Show and self._offen:
            self.anpassen()          # vor dem ersten Zeichnen: die Tabelle erscheint gleich passend
        return False

    def neu_einpassen(self):
        """Alles neu einpassen (auch schmaler); gemerkte Breiten (merken) gelten weiter."""
        self.von_hand.clear()
        self.eingepasst = False
        self.anpassen()

    def _modell_merkt(self, an):
        """Modelle mit merken_an (z. B. die Positionsliste) rechnen während des Einpassens jede Zelle nur einmal."""
        m = self.ansicht.model()
        quelle = m.sourceModel() if hasattr(m, "sourceModel") and m.sourceModel() is not None else m
        if hasattr(quelle, "merken_an"):
            quelle.merken_an(an)

    def einpassen(self, spalten):
        """Nur diese Spalten neu einpassen (auch schmaler), z. B. gerade eingeblendete."""
        self._modell_merkt(True)
        try:
            self._breiten(set(spalten), wachsen=False)
            self._zeilen()
        finally:
            self._modell_merkt(False)

    def anpassen(self):
        self._timer.stop()
        if self.ansicht.model() is None:
            return
        if not self.ansicht.isVisible():      # verdeckt: beim Zeigen nachholen (eventFilter)
            self._offen = True
            return
        self._offen = False
        self._spalten_anwenden(folge=not self.eingepasst)
        if self.ansicht.model().rowCount() == 0:      # leere Tabelle: wenigstens die Spaltenköpfe ganz zeigen
            self._koepfe()
            return
        self._modell_merkt(True)
        try:
            if not self.eingepasst:
                self._gemerkte_anwenden()
            self._breiten(None, wachsen=self.eingepasst)
            self.eingepasst = True
            self._zeilen()
        finally:
            self._modell_merkt(False)

    def _breiten(self, nur, wachsen):
        a, m = self.ansicht, self.ansicht.model()
        kopf = a.horizontalHeader()
        letzte = kopf.logicalIndex(kopf.count() - 1) if kopf.stretchLastSection() else None
        self._selbst = True
        try:
            for c in range(m.columnCount()):
                if a.isColumnHidden(c) or c in self.von_hand or c == letzte or (nur is not None and c not in nur):
                    continue
                b = passende_breite(a, c, self.max_breite)
                if wachsen:
                    b = max(b, a.columnWidth(c))
                if b != a.columnWidth(c):
                    a.setColumnWidth(c, b)
        finally:
            self._selbst = False
        kopf_hoehe_setzen(a)

    def _koepfe(self):
        a = self.ansicht
        kopf = a.horizontalHeader()
        letzte = kopf.logicalIndex(kopf.count() - 1) if kopf.stretchLastSection() else None
        self._selbst = True
        try:
            for c in range(a.model().columnCount()):
                if a.isColumnHidden(c) or c in self.von_hand or c == letzte:
                    continue
                b = int(min(max(kopfbreite(a, c), MIN_BREITE), self.max_breite))
                if b > a.columnWidth(c):
                    a.setColumnWidth(c, b)
        finally:
            self._selbst = False
        kopf_hoehe_setzen(a)

    def _zeilen(self):
        a, m = self.ansicht, self.ansicht.model()
        kopf = a.verticalHeader()
        standard = kopf.defaultSectionSize()
        n = m.rowCount()
        unter = getattr(a, "unterzeilen", None)      # Zusatzarbeiten unter der Position (unterzeilen.py)
        if n > self.max_anzahl and unter is None:
            return
        hoechst = max(standard, self.max_zeilen * a.fontMetrics().lineSpacing() + 8)
        for r in range(n):
            if a.isRowHidden(r):
                continue
            if unter is not None and unter.kopf_zu(r):          # zugeklappte Gruppe: nur das Kopfband
                h = unter.kopf_hoehe(r)
            else:
                h = standard if n > self.max_anzahl else max(standard, min(a.sizeHintForRow(r), hoechst))
                h += (unter.hoehe(r) + unter.kopf_hoehe(r)) if unter is not None else 0
            if h != a.rowHeight(r):
                a.setRowHeight(r, h)
