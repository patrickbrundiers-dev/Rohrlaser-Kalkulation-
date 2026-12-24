"""Spaltenbreite und Zeilenhöhe der Tabellen automatisch an den Inhalt anpassen.

Regeln (für alle Tabellen gleich, damit das Layout ruhig und übersichtlich bleibt):
- Spalte so breit wie Inhalt bzw. Kopf (Kopf höchstens zweizeilig, kein Wort abgeschnitten), höchstens MAX_BREITE.
  Bricht ein Titel bei der Spaltenbreite in drei oder vier Zeilen um, wird der Kopf so hoch (kopf_hoehe).
- Beim ersten Füllen werden alle Spalten eingepasst, danach wachsen sie nur noch (nie schmaler), damit die Tabelle
  beim Tippen nicht springt.
- Eine Spalte, die der Benutzer mit der Maus breiter oder schmaler zieht, bleibt so – auch nach einem Neustart
  (Layout-Plan L15): die Breite wird je Tabelle und Spalte in der Einstellung SPEICHER_NAME gemerkt (nur
  dieser Arbeitsplatz). Rechtsklick auf den Spaltenkopf → „Spaltenbreiten zurücksetzen“ passt wieder alles an.
- Spalten ein-/ausblenden und per Ziehen am Kopf verschieben, gemerkt unter SPALTEN_NAME (nur dieser Arbeitsplatz).
  Kennung einer Spalte: ansicht.spalten_kennung(c), wenn die Tabelle feste Namen hat (Positionsliste: Feldnamen wie
  „bezeichnung“), sonst der Spaltentitel. Früher unter dem Titel Gemerktes gilt weiter, wenn der Titel eindeutig ist,
  und wird beim nächsten Merken auf die Kennung umgestellt; unbekannte und doppelte Einträge fallen dabei weg.
  Tabellen mit eigener Sichtbarkeitsregel (Positionsliste: „Weitere Spalten“, Ansichten Erfassen/Prüfen/Preis)
  setzen ansicht.spalte_waehlen_hook(kennung, an) und ansicht.sichtbarkeit_standard_hook(): das Menü schaltet dann
  über deren Speicher statt über SPALTEN_NAME, es gibt nur eine Spaltenverwaltung (Angebotsspalten je Arbeitsplatz,
  11.12.2026, C-2026-011). Speicherweg je Arbeitsplatz:
  docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-011_Angebotsspalten_Arbeitsplatz.md.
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
    except Exception as ausnahme:
        from . import protokoll
        protokoll.warnung(f"Spaltenbreite: Breiten nicht gespeichert ({type(ausnahme).__name__}: {ausnahme})")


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
    if daten.get("aus") or daten.get("folge") or daten.get("an"):
        alle[schluessel] = daten
    else:
        alle.pop(schluessel, None)
    try:
        _db.einstellung_setzen(SPALTEN_NAME, alle)
    except Exception:           # noqa: BLE001
        from . import protokoll
        protokoll.warnung("Gewählte Spalten nicht gemerkt")


def gemerkte_wahl(schluessel):
    """Gemerkte Spaltenwahl einer Liste ohne Spaltenansicht (z. B. STEP-Prüfdialog): {"an": [...], ...}."""
    return dict(_spalten_gemerkt().get(schluessel) or {})


def wahl_merken(schluessel, daten):
    """Spaltenwahl einer Liste ohne Spaltenansicht merken (nur dieser Arbeitsplatz)."""
    _spalten_setzen(schluessel, daten)


def schluessel_umziehen(alt, neu, behalten=False):
    """Gemerkte Breiten und Spaltenwahl einer Tabelle von Schlüssel alt nach neu übernehmen (einmalig, wenn eine
    Tabelle einen festen Namen bekommt); vorhandene Einträge unter neu bleiben. behalten: alt nicht löschen (der
    alte Schlüssel „Modell:Titel“ kann mehreren Tabellen gehört haben)."""
    if _db is None or getattr(_db, "nur_lesen", False) or not alt or alt == neu:
        return
    for name, lesen in ((SPEICHER_NAME, _gemerkt), (SPALTEN_NAME, _spalten_gemerkt)):
        alle = lesen()
        if alt in alle and neu not in alle:
            alle[neu] = alle[alt] if behalten else alle.pop(alt)
            try:
                _db.einstellung_setzen(name, alle)
            except Exception:       # noqa: BLE001
                from . import protokoll
                protokoll.warnung(f"Gemerkte Spalten nicht übernommen ({name})")


def tabellen_schluessel(ansicht):
    """Kennung einer Tabelle fürs Merken: Name der Ansicht, sonst Modellklasse und Titel der ersten Spalte."""
    if ansicht.objectName():
        return ansicht.objectName()
    m = ansicht.model()
    quelle = m.sourceModel() if hasattr(m, "sourceModel") and m.sourceModel() is not None else m
    return f"{type(quelle).__name__}:{m.headerData(0, Qt.Horizontal, Qt.DisplayRole) or ''}"


def _titel(ansicht, c):
    return str(ansicht.model().headerData(c, Qt.Horizontal, Qt.DisplayRole) or "")


def kennung(ansicht, c):
    """Feste Kennung der Spalte c fürs Merken: ansicht.spalten_kennung(c) (z. B. Feldname), sonst der Titel."""
    f = getattr(ansicht, "spalten_kennung", None)
    if f is not None:
        try:
            k = f(c)
        except Exception:       # noqa: BLE001  Spalte gibt es (gerade) nicht: dann wie früher der Titel
            k = None
        if k:
            return str(k)
    return _titel(ansicht, c)


def spalten_nach_kennung(ansicht):
    """{Kennung oder eindeutiger alter Titel: Spalte}. Titel nur, wenn genau eine Spalte ihn trägt und er keine
    Kennung ist (alte, unter dem Titel gemerkte Einstellungen); Kennungen haben Vorrang."""
    m = ansicht.model()
    n = m.columnCount() if m is not None else 0
    out = {kennung(ansicht, c): c for c in range(n)}
    titel = {}
    for c in range(n):
        titel.setdefault(_titel(ansicht, c), []).append(c)
    for t, cs in titel.items():
        if t and len(cs) == 1 and t not in out:
            out[t] = cs[0]
    return out


def reihenfolge_ziel(gemerkt, spalten, anzahl):
    """Gemerkte Reihenfolge (Liste von Kennungen) → vollständige Folge der Spalten 0..anzahl-1. Unbekannte und
    doppelte Kennungen fallen weg; neue (nicht gemerkte) Spalten kommen gleich hinter ihren Vorgänger in der
    Standardfolge, damit eine neue Spalte die gespeicherte Anordnung nicht durcheinanderbringt."""
    folge = []
    for k in gemerkt if isinstance(gemerkt, (list, tuple)) else ():
        c = spalten.get(k) if isinstance(k, str) else None
        if c is not None and c < anzahl and c not in folge:
            folge.append(c)
    if not folge:
        return list(range(anzahl))
    for c in range(anzahl):
        if c in folge:
            continue
        vorher = next((v for v in range(c - 1, -1, -1) if v in folge), None)
        folge.insert(0 if vorher is None else folge.index(vorher) + 1, c)
    return folge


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


def koepfe_ganz(ansicht):
    """Keine sichtbare Spalte schmaler als ihr Kopf (höchstens zweizeilig, kein Wort abgeschnitten), Kopfhöhe passend
    (UI-Masterplan P1/P7: Layout-Matrix und Dialog-Rundgang fanden gekürzte Spaltenköpfe)."""
    from PySide6.QtWidgets import QHeaderView
    m = ansicht.model()
    if m is None:
        return
    kopf = ansicht.horizontalHeader()
    for c in range(m.columnCount()):
        if ansicht.isColumnHidden(c):
            continue
        soll = int(kopfbreite(ansicht, c)) + 1
        if kopf.sectionSize(c) < soll:
            if kopf.sectionResizeMode(c) in (QHeaderView.Stretch, QHeaderView.ResizeToContents):
                kopf.setSectionResizeMode(c, QHeaderView.Interactive)    # sonst greift resizeSection nicht
            kopf.resizeSection(c, soll)
    kopf_hoehe_setzen(ansicht)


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
        zuruecksetzen.triggered.connect(lambda: self.zuruecksetzen())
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
            folge.triggered.connect(lambda: self.reihenfolge_zuruecksetzen())
            kopf.addAction(folge)
            standard = QAction("Standardansicht wiederherstellen", kopf)
            standard.setToolTip("Reihenfolge, Sichtbarkeit und Breiten der Spalten wie vorgegeben (nur dieser "
                                "Arbeitsplatz)")
            standard.triggered.connect(self.standard_wiederherstellen)
            kopf.addAction(standard)
            kopf.setSectionsMovable(True)
            # gebündelt merken (nicht bei jedem Verschieben schreiben); beim Verbergen der Tabelle sofort
            kopf.sectionMoved.connect(lambda *_: None if self._selbst else self._folge_timer.start())
        self._folge_timer = QTimer(self)
        self._folge_timer.setSingleShot(True)
        self._folge_timer.setInterval(400)
        self._folge_timer.timeout.connect(self._spalten_merken)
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
        """Breiten der von Hand gezogenen Spalten unter der Kennung der Spalte speichern (alter Titel-Eintrag weg)."""
        self._merk_timer.stop()
        a = self.ansicht
        if a.model() is None:
            return
        schl = tabellen_schluessel(a)
        alt = _gemerkt().get(schl)
        breiten = {k: b for k, b in alt.items() if isinstance(b, int) and b > 0} if isinstance(alt, dict) else {}
        for c in self.von_hand:
            k = kennung(a, c)
            if c < a.model().columnCount() and not a.isColumnHidden(c) and k:
                breiten[k] = a.columnWidth(c)
                if _titel(a, c) != k:
                    breiten.pop(_titel(a, c), None)
        _merken(schl, breiten)

    # -------------------------------------------------------------- Spalten ein/aus, Reihenfolge
    def _spalten_menue_fuellen(self):
        a, m = self.ansicht, self.ansicht.model()
        menue = self.spalten_menue
        menue.clear()
        sichtbar = [c for c in range(m.columnCount()) if not a.isColumnHidden(c)]
        gruppe = getattr(a, "spalten_gruppe", None)     # lange Spaltenlisten in Untermenüs (Laptop-Höhe)
        unter = {}
        for c in range(m.columnCount()):
            titel = _titel(a, c).replace("\n", " ")
            if not titel:
                continue
            g = gruppe(c) if gruppe is not None else None
            ziel = menue
            if g:
                if g not in unter:
                    unter[g] = menue.addMenu(g)
                ziel = unter[g]
            x = ziel.addAction(titel)
            x.setCheckable(True)
            x.setChecked(not a.isColumnHidden(c))
            x.setEnabled(a.isColumnHidden(c) or len(sichtbar) > 1)     # die letzte sichtbare bleibt
            x.toggled.connect(lambda an, c=c: self.spalte_zeigen(c, an))

    def spalte_zeigen(self, c, an):
        """Spalte c ein- oder ausblenden und merken. Die letzte sichtbare Spalte bleibt. Tabellen mit eigener
        Sichtbarkeitsregel (spalte_waehlen_hook) merken die Wahl selbst und blenden selbst ein/aus."""
        a, m = self.ansicht, self.ansicht.model()
        if not an and sum(not a.isColumnHidden(x) for x in range(m.columnCount())) <= 1:
            return
        hook = getattr(a, "spalte_waehlen_hook", None)
        if hook is not None:
            hook(kennung(a, c), bool(an))      # blendet selbst ein/aus und passt neu gezeigte Spalten ein
            return
        self.ansicht.setColumnHidden(c, not an)
        t = kennung(self.ansicht, c)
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
        self._folge_timer.stop()
        kopf = a.horizontalHeader()
        benutzer_aus = self._von_benutzer_aus()
        daten = {"aus": [kennung(a, c) for c in range(m.columnCount()) if a.isColumnHidden(c) and kennung(a, c)
                         and (kennung(a, c) in benutzer_aus or _titel(a, c) in benutzer_aus)],
                 "folge": [kennung(a, kopf.logicalIndex(v)) for v in range(kopf.count())]}
        if not any(kopf.logicalIndex(v) != v for v in range(kopf.count())):
            daten["folge"] = []
        if getattr(a, "benutzer_an_merken", False):     # vom Programm leer/gleich ausgeblendet, vom Benutzer gezeigt
            an = self._von_benutzer_an()
            daten["an"] = [kennung(a, c) for c in range(m.columnCount()) if not a.isColumnHidden(c)
                           and (kennung(a, c) in an or _titel(a, c) in an)]
        _spalten_setzen(tabellen_schluessel(a), daten)

    def _von_benutzer_an(self):
        """Kennungen der Spalten, die der Benutzer ausdrücklich eingeblendet hat (nur Tabellen mit
        benutzer_an_merken: dort blendet das Programm leere oder gleiche Spalten nur vorübergehend aus)."""
        gemerkt = _spalten_gemerkt().get(tabellen_schluessel(self.ansicht))
        an = gemerkt.get("an") if isinstance(gemerkt, dict) else None
        an = {t for t in an if isinstance(t, str)} if isinstance(an, list) else set()
        return (an | getattr(self, "_benutzer_an", set())) - getattr(self, "_benutzer_aus", set())

    def _von_benutzer_aus(self):
        """Titel der vom Benutzer ausgeblendeten Spalten: gemerkte plus gerade im Menü ausgeschaltete. Vom Programm
        ausgeblendete Spalten (z. B. Funktion aus) gelten nicht als Benutzerwahl."""
        if self.spalten_menue is None or getattr(self.ansicht, "spalte_waehlen_hook", None) is not None:
            return set()
        gemerkt = _spalten_gemerkt().get(tabellen_schluessel(self.ansicht))
        aus = gemerkt.get("aus") if isinstance(gemerkt, dict) else None
        aus = {t for t in aus if isinstance(t, str)} if isinstance(aus, list) else set()
        return (aus | getattr(self, "_benutzer_aus", set())) - getattr(self, "_benutzer_an", set())

    def ohne_spaltenwahl(self):
        """Für Tabellen mit eigener Spaltenwahl (Positionen: „Weitere Spalten“): kein Menü, nicht verschiebbar."""
        if self.spalten_menue is None:
            return
        kopf = self.ansicht.horizontalHeader()
        for x in list(kopf.actions()):
            if x is self.spalten_menue.menuAction() or x.text() in ("Spaltenreihenfolge zurücksetzen",
                                                                    "Standardansicht wiederherstellen"):
                kopf.removeAction(x)
        kopf.setSectionsMovable(False)
        self.spalten_menue = None

    def _spalten_anwenden(self, folge=True):
        """Gemerkte Wahl anwenden: ausgeblendete Spalten (nach jedem Füllen, denn manche Tabellen zeigen Spalten mit
        Inhalt von selbst wieder) und beim ersten Füllen die Reihenfolge."""
        if self.spalten_menue is None or self.ansicht.model() is None:
            return
        a, m = self.ansicht, self.ansicht.model()
        daten = _spalten_gemerkt().get(tabellen_schluessel(a))
        if not daten or not isinstance(daten, dict):     # nichts gemerkt oder kaputt: Standardansicht
            return
        spalten = spalten_nach_kennung(a)
        self._selbst = True
        try:
            an = daten.get("an") if getattr(a, "benutzer_an_merken", False) else None
            for t in an if isinstance(an, list) else ():      # Benutzerwahl vor vorübergehender Automatik
                c = spalten.get(t) if isinstance(t, str) else None
                if c is not None and a.isColumnHidden(c):
                    a.setColumnHidden(c, False)
            aus = daten.get("aus") if getattr(a, "spalte_waehlen_hook", None) is None else None
            for t in aus if isinstance(aus, list) else ():
                c = spalten.get(t) if isinstance(t, str) else None
                if c is not None and not a.isColumnHidden(c) and \
                        sum(not a.isColumnHidden(x) for x in range(m.columnCount())) > 1:
                    a.setColumnHidden(c, True)
            kopf = a.horizontalHeader()
            if folge and daten.get("folge"):
                for ziel, c in enumerate(reihenfolge_ziel(daten.get("folge"), spalten, kopf.count())):
                    if kopf.visualIndex(c) != ziel:
                        kopf.moveSection(kopf.visualIndex(c), ziel)
        finally:
            self._selbst = False

    def reihenfolge_zuruecksetzen(self, melden=True):
        """Spalten wieder in der Standardfolge; Sichtbarkeit und Breiten bleiben."""
        kopf = self.ansicht.horizontalHeader()
        self._selbst = True
        try:
            for c in range(kopf.count()):
                kopf.moveSection(kopf.visualIndex(c), c)
        finally:
            self._selbst = False
        self._spalten_merken()
        if melden:
            self._melden("Spaltenreihenfolge zurückgesetzt (Standardfolge)")

    def standard_wiederherstellen(self):
        """Standardansicht: Reihenfolge, Sichtbarkeit und Breiten dieser Tabelle zurück (nur dieser Arbeitsplatz)."""
        a, m = self.ansicht, self.ansicht.model()
        self.reihenfolge_zuruecksetzen(melden=False)
        hook = getattr(a, "sichtbarkeit_standard_hook", None)
        if hook is not None:
            hook()
        elif m is not None:
            self._benutzer_aus, self._benutzer_an = set(), set()
            self._selbst = True
            try:
                for c in range(m.columnCount()):
                    a.setColumnHidden(c, False)
            finally:
                self._selbst = False
            _spalten_setzen(tabellen_schluessel(a), {})
        self.zuruecksetzen(melden=False)
        self._melden("Standardansicht wiederhergestellt: Reihenfolge, Sichtbarkeit und Breiten wie vorgegeben")

    def _melden(self, text):
        """Kurze Rückmeldung im Hauptfenster (Einblendung/Statusleiste), sonst nichts."""
        w = self.ansicht.window()
        f = getattr(w, "meldung", None) or getattr(getattr(w, "f", None), "meldung", None)
        try:
            if f is not None:
                f(text)
            elif hasattr(w, "statusBar"):
                w.statusBar().showMessage(text, 6000)
        except RuntimeError:        # Fenster schon zu
            pass

    def _gemerkte_anwenden(self):
        a, m = self.ansicht, self.ansicht.model()
        breiten = _gemerkt().get(tabellen_schluessel(a))
        if not breiten or not isinstance(breiten, dict):
            return
        kopf = a.horizontalHeader()
        letzte = kopf.logicalIndex(kopf.count() - 1) if kopf.stretchLastSection() else None
        titel_zahl = {}
        for c in range(m.columnCount()):
            titel_zahl[_titel(a, c)] = titel_zahl.get(_titel(a, c), 0) + 1
        self._selbst = True
        try:
            for c in range(m.columnCount()):
                b = breiten.get(kennung(a, c))
                if b is None and titel_zahl.get(_titel(a, c)) == 1:     # alt: unter dem eindeutigen Titel gemerkt
                    b = breiten.get(_titel(a, c))
                if isinstance(b, int) and b > 0 and c != letzte and not a.isColumnHidden(c):
                    # gemerkte Breite nie schmaler als das längste Wort des Kopfes (sonst „Programmierzei“)
                    a.setColumnWidth(c, max(b, MIN_BREITE // 2, min(wortbreite(a, c), self.max_breite)))
                    self.von_hand.add(c)
        finally:
            self._selbst = False

    def zuruecksetzen(self, melden=True):
        """Gemerkte Breiten dieser Tabelle löschen und alle Spalten neu einpassen; Reihenfolge und Sichtbarkeit
        bleiben."""
        self._merk_timer.stop()
        _merken(tabellen_schluessel(self.ansicht), {})
        self.von_hand.clear()
        self.eingepasst = False
        self._nur_breiten = True        # beim Neu-Einpassen nicht die gemerkte Reihenfolge erneut anwenden
        try:
            self.anpassen()
        finally:
            self._nur_breiten = False
        if melden:
            self._melden("Spaltenbreiten zurückgesetzt (passend zum Inhalt)")

    def spaeter(self, *_):
        self._timer.start()

    def eventFilter(self, obj, ereignis):
        if obj is self.ansicht and ereignis.type() == QEvent.Show and self._offen:
            self.anpassen()          # vor dem ersten Zeichnen: die Tabelle erscheint gleich passend
        elif obj is self.ansicht and ereignis.type() == QEvent.Hide:
            self.ausstehendes_merken()     # Angebot geschlossen/Reiter gewechselt: nichts geht verloren
        return False

    def ausstehendes_merken(self):
        """Gebündelte, noch nicht geschriebene Änderungen (Breite, Reihenfolge) sofort speichern."""
        if self._folge_timer.isActive():
            self._spalten_merken()
        if self._merk_timer.isActive():
            self.merken()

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
        self._spalten_anwenden(folge=not self.eingepasst and not getattr(self, "_nur_breiten", False))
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
