"""Kleine dauerhafte Anzeige offener Anfragen über der Taskleiste (Patrick 02.12.2026, ausgebaut 03.12.2026).

Statt wiederholter Windows-Meldungen steht unten rechts, direkt über der Taskleiste, ein kleines Feld
„3 offene Anfragen · 1 für Sie · 1 überfällig“. Es ist dauerhaft zu sehen, solange Anfragen offen sind, immer im
Vordergrund, auch wenn das Programm vorn ist und nach einem Klick (Patrick 03.12.2026). Mit der Maus lässt es sich
verschieben; die Stelle merkt sich das Programm je Arbeitsplatz (in fenster_geometrie, „Fenstergrößen zurücksetzen“
vergisst sie). Abschaltbar mit der Einstellung anfragen_anzeige (Mein Arbeitsplatz → Gemeinsamer Ordner).

Ausbau 03.12.2026 (Patrick „Weiterentwickeln“):
- Die Teile sind einzeln anklickbar: „3 offene Anfragen“ öffnet den Ordner Neu, „1 für Sie“ den Filter Meine Anfragen,
  „1 überfällig“ (rot) den Filter Überfällig.
- Der Pfeil klappt eine Kurzliste auf: bis zu 5 offene Anfragen (zuerst meine, dann überfällige, dann die neuesten) mit
  Kunde bzw. Absender, Betreff und Alter; ein Klick öffnet genau diese Anfrage.
- Kommt eine Anfrage dazu, steht 30 Sekunden lang „+1 neu“ hervorgehoben im Feld (kein Ton, kein Fokuswechsel).
- „×“ bietet: ausblenden bis zur nächsten neuen Anfrage, 1 Stunde Ruhe, Ruhe bis morgen, Position zurücksetzen,
  Anzeige abschalten. Dasselbe Menü gibt es per Rechtsklick auf das Feld.

Das Feld nimmt nie den Fokus (Arbeit in anderen Programmen wird nicht unterbrochen) und steht immer oben.
"""
import datetime

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QToolButton, QVBoxLayout

from . import stil

EINSTELLUNG = "anfragen_anzeige"
RAND = 12                       # Abstand zum Bildschirmrand bzw. zur Taskleiste [px]
LISTE_MAX = 5                   # Zeilen der aufgeklappten Kurzliste
NEU_SEKUNDEN = 30               # so lange steht „+1 neu“ im Feld
BETREFF_MAX = 42                # Zeichen des Betreffs in der Kurzliste
ZIEHEN_AB = 6                   # ab so vielen Pixeln Mausweg ist ein Klick ein Verschieben
POSITION = "AnfragenAnzeige"    # Schlüssel in fenster_merken.GEOMETRIE (ohne „|“: gilt je Arbeitsplatz)


def an(db):
    try:
        from . import funktionen        # Anfrageverwaltung aus: keine Anzeige (A-2026-004 Ergänzung A)
        return (db.einstellung(EINSTELLUNG) or "ja") != "nein" and funktionen.an(funktionen.ANFRAGEN, db)
    except Exception:           # noqa: BLE001 – Anzeige ist Komfort
        return False


def text(offen, meine=0, spaet=0):
    """Text der Anzeige, z. B. „3 offene Anfragen · 1 für Sie · 1 überfällig“ ("" = nichts offen)."""
    if offen <= 0:
        return ""
    t = f"{offen} offene Anfrage{'' if offen == 1 else 'n'}"
    if meine:
        t += f" · {meine} für Sie"
    if spaet:
        t += f" · {spaet} überfällig"
    return t


def alter(eingang, jetzt=None):
    """„vor 5 Min.“, „vor 2 Std.“, „vor 3 Tagen“ ("" ohne Eingang)."""
    if not eingang:
        return ""
    s = max(0, int(((jetzt or datetime.datetime.now()) - eingang).total_seconds()))
    if s < 60:
        return "gerade eben"
    if s < 3600:
        return f"vor {s // 60} Min."
    if s < 86400:
        return f"vor {s // 3600} Std."
    t = s // 86400
    return "vor 1 Tag" if t == 1 else f"vor {t} Tagen"


def kurz(t, n=BETREFF_MAX):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def wer(a):
    """Kunde (Name aus der Zuordnung) oder Absender einer Anfrage."""
    try:
        z = a.zuordnung or {}
    except Exception:           # noqa: BLE001
        z = {}
    return (z.get("kunde_name") or getattr(a, "kopf", {}).get("kunde_name") or getattr(a, "absender", "")
            or getattr(a, "kunde", "") or "")


def sortiert(eintraege):
    """[(akte, meine, spaet)] für die Kurzliste: meine zuerst, dann überfällige, dann die neuesten."""
    def schluessel(e):
        a, meine, spaet = e
        eing = getattr(a, "eingang", None)
        return (not meine, not spaet, -(eing.timestamp() if eing else 0))
    return sorted(eintraege, key=schluessel)


def _link(ziel, inhalt, farbe=None):
    stil_ = f"color: {farbe or stil.TEXT}; text-decoration: none;"
    return f'<a href="{ziel}" style="{stil_}">{inhalt}</a>'


class _Liste(QFrame):
    """Aufgeklappte Kurzliste über dem Feld (eigenes Fenster, ohne Fokus)."""

    def __init__(self, anzeige):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.anzeige = anzeige
        self.setObjectName("anfragenliste")
        self.setWindowTitle("Offene Anfragen")
        self.setProperty("eigenes_fenster", True)          # gewolltes eigenes Fenster (geister.py)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setStyleSheet(
            f"QFrame#anfragenliste {{ background: palette(base); border: 1px solid palette(mid); "
            f"border-left: 4px solid {stil.AKZENT}; border-radius: 6px; }}"
            "QLabel { border: none; background: transparent; }"
            "QLabel#zeile { padding: 4px 6px; border-radius: 4px; }"
            "QLabel#zeile:hover { background: palette(alternate-base); }")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(8, 6, 8, 6)
        self.lay.setSpacing(2)
        self.zeilen = []                # [(nr, QLabel)] – Tests

    def fuellen(self, eintraege, gesamt):
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.zeilen = []
        jetzt = datetime.datetime.now()
        for a, meine, spaet in sortiert(eintraege)[:LISTE_MAX]:
            zeichen = []
            if spaet:
                zeichen.append(f'<span style="color: {stil.ROT};">überfällig</span>')
            if meine:
                zeichen.append(f'<span style="color: {stil.AKZENT};">für Sie</span>')
            unten = " · ".join([x for x in (alter(getattr(a, "eingang", None), jetzt),) if x] + zeichen)
            html = (f"<b>{_esc(kurz(wer(a), 32)) or _esc(a.nr)}</b><br>{_esc(kurz(getattr(a, 'betreff', '')))}"
                    + (f'<br><span style="color: {stil.TEXT_GRAU};">{unten}</span>' if unten else ""))
            z = QLabel(html)
            z.setObjectName("zeile")
            z.setTextFormat(Qt.TextFormat.RichText)
            z.setToolTip(f"{a.nr}: Anfrage öffnen")
            z.setCursor(Qt.CursorShape.PointingHandCursor)
            z.mousePressEvent = (lambda e, nr=a.nr: self.anzeige._link(f"akte:{nr}"))
            self.lay.addWidget(z)
            self.zeilen.append((a.nr, z))
        mehr = gesamt - len(self.zeilen)
        if mehr > 0:
            z = QLabel(f"… {mehr} weitere: alle offenen Anfragen zeigen")
            z.setObjectName("zeile")
            z.setCursor(Qt.CursorShape.PointingHandCursor)
            z.mousePressEvent = (lambda e: self.anzeige._link("neu"))
            self.lay.addWidget(z)
        if not self.zeilen and gesamt:
            self.lay.addWidget(QLabel("Liste gerade nicht verfügbar."))
        self.adjustSize()


def _esc(t):
    return str(t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class AnfragenAnzeige(QFrame):
    """Das Feld selbst (eigenes kleines Fenster ohne Rahmen, immer oben, ohne Fokus)."""

    def __init__(self, fenster):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.f = fenster
        self.setObjectName("anfragenanzeige")
        self.setWindowTitle("Offene Anfragen")
        self.setProperty("eigenes_fenster", True)          # gewolltes eigenes Fenster (geister.py)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"QFrame#anfragenanzeige {{ background: palette(base); border: 1px solid palette(mid); "
            f"border-left: 4px solid {stil.AKZENT}; border-radius: 6px; }}"
            "QLabel { border: none; background: transparent; }"
            f"QLabel#neu {{ background: {stil.AKZENT}; color: white; border-radius: 8px; padding: 0 6px; "
            "font-weight: bold; }"
            "QToolButton { border: none; background: transparent; padding: 0 2px; }"
            "QToolButton::menu-indicator { image: none; width: 0; }"
            "QToolButton:hover { background: palette(alternate-base); border-radius: 3px; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 4, 6)
        lay.setSpacing(6)
        self.symbol = QLabel("✉")
        self.label = QLabel()           # „3 offene Anfragen“ (Klick: Ordner Neu)
        self.meine = QLabel()           # „1 für Sie“ (Klick: Filter Meine)
        self.spaet = QLabel()           # „1 überfällig“ (Klick: Filter Überfällig)
        for w, ziel, tipp in ((self.label, "neu", "Ordner Neu öffnen"),
                              (self.meine, "meine", "Meine Anfragen öffnen"),
                              (self.spaet, "ueberfaellig", "Überfällige Anfragen öffnen")):
            w.setTextFormat(Qt.TextFormat.RichText)
            w.setToolTip(tipp)
            w.setProperty("ziel", ziel)
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)   # Klick/Ziehen macht das Feld
        self.neu = QLabel()
        self.neu.setObjectName("neu")
        self.neu.setToolTip("Gerade dazugekommen")
        self.neu.hide()
        self.pfeil = QToolButton()
        self.pfeil.setText("▴")
        self.pfeil.setToolTip("Kurzliste der offenen Anfragen auf- bzw. zuklappen")
        self.pfeil.setCursor(Qt.CursorShape.ArrowCursor)
        self.pfeil.clicked.connect(self.liste_umschalten)
        self.zu = QToolButton()
        self.zu.setText("×")
        self.zu.setToolTip("Ausblenden …")
        self.zu.setCursor(Qt.CursorShape.ArrowCursor)
        self.zu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menue = self._menue_bauen()
        self.zu.setMenu(self.menue)
        lay.addWidget(self.symbol)
        lay.addWidget(self.label)
        lay.addWidget(self.meine)
        lay.addWidget(self.spaet)
        lay.addWidget(self.neu)
        lay.addWidget(self.pfeil)
        lay.addWidget(self.zu)
        self.setToolTip("Klick: Seite Anfragen öffnen · Ziehen: Feld verschieben · Rechtsklick: Ausblenden …")
        self.offen = set()              # Nummern der offenen Anfragen beim letzten Setzen
        self.ausgeblendet = None        # Nummern beim Ausblenden bis zur nächsten Anfrage (None = nicht ausgeblendet)
        self.ruhe_bis = None            # 1 Stunde Ruhe / Ruhe bis morgen: bis dahin nicht zeigen (datetime)
        self.gesetzt = False            # erstes Setzen nach dem Start: keine „+N neu“-Markierung
        self.neu_nrn = set()            # gerade dazugekommene Anfragen („+N neu“)
        self.liste_fenster = None
        self._text = ""
        self.abgeschaltet = False       # „Anzeige abschalten“ im Lesemodus: bis zum Neustart aus
        self._druck = None              # (Mausposition global, Fensterposition) beim Drücken
        self._gezogen = False
        self.position = self._position_lesen()      # vom Benutzer verschobene Stelle (QPoint) oder None
        self._neu_uhr = QTimer(self)
        self._neu_uhr.setSingleShot(True)
        self._neu_uhr.timeout.connect(self._neu_aus)
        self._ruhe_uhr = QTimer(self)
        self._ruhe_uhr.setSingleShot(True)
        self._ruhe_uhr.timeout.connect(self._ruhe_aus)
        app = QApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self._zustand)    # Methode, keine lambda: Qt trennt beim Löschen

    def _zustand(self, _zustand=None):
        self.aktualisieren()

    def _menue_bauen(self):
        m = QMenu(self)
        m.addAction("Ausblenden bis zur nächsten neuen Anfrage", self.ausblenden)
        m.addAction("1 Stunde Ruhe", lambda: self.ruhe(datetime.timedelta(hours=1)))
        m.addAction("Ruhe bis morgen", self.ruhe_bis_morgen)
        m.addSeparator()
        m.addAction("Position zurücksetzen (unten rechts)", self.position_zuruecksetzen)
        m.addAction("Anzeige abschalten (wieder einschalten: Einstellungen → Gemeinsamer Ordner)", self.abschalten)
        return m

    # ------------------------------------------------------------------ Stand
    def setzen(self, offen, meine=0, spaet=0):
        """Offene Anfragen (Nummern), davon meine und überfällige (Zahlen) setzen und das Feld zeigen/ausblenden."""
        offen = set(offen)
        dazu = offen - self.offen if self.gesetzt else set()
        if self.ausgeblendet is not None and offen - self.ausgeblendet:
            self.ausgeblendet = None    # eine weitere Anfrage: wieder zeigen
        self.offen = offen
        self.gesetzt = True
        self._text = text(len(offen), meine, spaet)
        n = len(offen)
        self.label.setText(_link("neu", f"<b>{n}</b> offene Anfrage{'' if n == 1 else 'n'}") if n else "")
        self.meine.setText(_link("meine", f"· <b>{meine}</b> für Sie") if meine else "")
        self.meine.setVisible(bool(meine))
        self.spaet.setText(_link("ueberfaellig", f"· <b>{spaet}</b> überfällig", stil.ROT) if spaet else "")
        self.spaet.setVisible(bool(spaet))
        self.symbol.setStyleSheet(f"color: {stil.ROT if spaet else stil.AKZENT}; font-weight: bold;")
        self.neu_nrn = (self.neu_nrn | dazu) & offen
        if dazu:
            self._neu_uhr.start(NEU_SEKUNDEN * 1000)
        self._neu_zeigen()
        if self.liste_fenster is not None and self.liste_fenster.isVisible():
            self._liste_fuellen()
        self.aktualisieren()

    def anzeige_text(self):
        """Der Text des Feldes ohne Auszeichnung, z. B. „3 offene Anfragen · 1 für Sie“."""
        return self._text

    def _neu_zeigen(self):
        n = len(self.neu_nrn)
        self.neu.setText(f"+{n} neu" if n else "")
        self.neu.setVisible(bool(n))
        if self.isVisible():
            self.adjustSize()
            self._platzieren()

    def _neu_aus(self):
        self.neu_nrn = set()
        try:
            self._neu_zeigen()
        except RuntimeError:            # Fenster beim Beenden schon weg
            pass

    def soll_sichtbar(self):
        """Sichtbar, wenn eingeschaltet, etwas offen, nicht ausgeblendet und keine Ruhe – dauerhaft, auch wenn das
        Programm vorn ist (Patrick 03.12.2026)."""
        if not self._text or self.ausgeblendet is not None or self.abgeschaltet or not an(self.f.db):
            return False
        if self.ruhe_bis is not None:
            if datetime.datetime.now() < self.ruhe_bis:
                return False
            self.ruhe_bis = None
        return True

    def aktualisieren(self):
        try:
            if self.soll_sichtbar():
                self.adjustSize()
                self._platzieren()
                if not self.isVisible():
                    self.show()
                if QGuiApplication.platformName() != "offscreen":
                    self.raise_()
            else:
                if self.isVisible():
                    self.hide()
                self.liste_zu()
        except RuntimeError:            # Fenster beim Beenden schon weg
            pass

    def _platzieren(self):
        """An der vom Benutzer gewählten Stelle (rechte untere Ecke des Feldes), sonst unten rechts über der
        Taskleiste. Immer ganz auf dem Bildschirm; die Kurzliste darüber, ohne Platz oben darunter."""
        g = self._flaeche()
        if g is None:
            return
        if self.position is not None:       # gemerkt wird die rechte untere Ecke: Feld wächst nach links/oben
            x, y = self.position.x() - self.width() + 1, self.position.y() - self.height() + 1
        else:
            x, y = g.right() - self.width() - RAND + 1, g.bottom() - self.height() - RAND + 1
        x = max(g.left(), min(x, g.right() - self.width() + 1))
        y = max(g.top(), min(y, g.bottom() - self.height() + 1))
        self.move(x, y)
        if self.liste_fenster is not None and self.liste_fenster.isVisible():
            lf = self.liste_fenster
            lx = max(g.left(), min(x + self.width() - lf.width(), g.right() - lf.width() + 1))
            ly = y - lf.height() - 6
            if ly < g.top():
                ly = y + self.height() + 6
            lf.move(lx, ly)

    def _flaeche(self):
        """Verfügbare Fläche des Bildschirms, auf dem das Feld (gemerkte Stelle) bzw. das Hauptfenster liegt."""
        sc = QGuiApplication.screenAt(self.position) if self.position is not None else None
        if sc is None:
            if self.position is not None:   # Bildschirm gibt es nicht mehr: wieder unten rechts
                self.position = None
            sc = self.f.screen() if hasattr(self.f, "screen") else None
        sc = sc or QGuiApplication.primaryScreen()
        return sc.availableGeometry() if sc is not None else None

    # ------------------------------------------------------------------ Position merken
    def _position_lesen(self):
        try:
            from . import fenster_merken
            d = self.f.db.einstellung(fenster_merken.GEOMETRIE)
            p = (d.get(POSITION) or {}).get("p") if isinstance(d, dict) else None
            return QPoint(int(p[0]), int(p[1])) if p else None
        except Exception:               # noqa: BLE001 – Komfort
            return None

    def _position_schreiben(self):
        try:
            from . import fenster_merken
            db = self.f.db
            if getattr(db, "nur_lesen", False):
                return
            d = db.einstellung(fenster_merken.GEOMETRIE)
            d = dict(d) if isinstance(d, dict) else {}
            if self.position is None:
                d.pop(POSITION, None)
            else:
                d[POSITION] = {"p": [self.position.x(), self.position.y()]}
            db.einstellung_setzen(fenster_merken.GEOMETRIE, d)
        except Exception:               # noqa: BLE001
            from . import protokoll
            protokoll.warnung("Anfragen: Stelle der Anzeige nicht gemerkt")

    def verschieben(self, nach):
        """Feld an eine Stelle (linke obere Ecke, global) verschieben und die Stelle merken."""
        self.move(nach)
        self.position = QPoint(self.x() + self.width() - 1, self.y() + self.height() - 1)
        self._platzieren()              # auf dem Bildschirm halten, Kurzliste mitnehmen
        self.position = QPoint(self.x() + self.width() - 1, self.y() + self.height() - 1)

    def position_zuruecksetzen(self):
        self.position = None
        self._position_schreiben()
        self._platzieren()

    # ------------------------------------------------------------------ Kurzliste
    def akten_quelle(self):
        """[(akte, meine, spaet)] der offenen (neuen) Anfragen aus der Seite Anfragen – wie die Zahlen im Feld."""
        seite = getattr(self.f, "anfragen_seite", None)
        if seite is None:
            return []
        from . import anfragen_akten as ak
        ich = seite.ich()
        out = []
        for a in seite.akten:
            if a.status != ak.NEU or a.nr not in self.offen:
                continue
            out.append((a, bool(ich and a.stand.get("zugewiesen") == ich), bool(seite.passt_filter(a, "ueberfaellig"))))
        return out

    def _liste_fuellen(self):
        try:
            eintraege = self.akten_quelle()
        except Exception:               # noqa: BLE001 – Liste ist Komfort
            from . import protokoll
            protokoll.warnung("Anfragen: Kurzliste über der Taskleiste nicht lesbar")
            eintraege = []
        self.liste_fenster.fuellen(eintraege, len(self.offen))

    def liste_zeigen(self):
        if self.liste_fenster is None:
            self.liste_fenster = _Liste(self)
        self._liste_fuellen()
        self.liste_fenster.show()
        self.pfeil.setText("▾")
        self._platzieren()

    def liste_zu(self):
        if self.liste_fenster is not None and self.liste_fenster.isVisible():
            self.liste_fenster.hide()
        self.pfeil.setText("▴")

    def liste_umschalten(self):
        if self.liste_fenster is not None and self.liste_fenster.isVisible():
            self.liste_zu()
        else:
            self.liste_zeigen()

    # ------------------------------------------------------------------ Bedienung
    def ausblenden(self):
        """Ausblenden, bis eine weitere Anfrage dazukommt."""
        self.ausgeblendet = set(self.offen)
        self.liste_zu()
        self.hide()

    def ruhe(self, dauer):
        """Für eine Zeit nicht zeigen (auch nicht bei neuen Anfragen); danach wieder mit aktuellem Stand."""
        self.ruhe_bis = datetime.datetime.now() + dauer
        self._ruhe_uhr.start(int(dauer.total_seconds() * 1000) + 500)
        self.liste_zu()
        self.hide()

    def ruhe_bis_morgen(self, jetzt=None):
        jetzt = jetzt or datetime.datetime.now()
        morgen = datetime.datetime.combine(jetzt.date() + datetime.timedelta(days=1), datetime.time())
        self.ruhe(morgen - jetzt)

    def _ruhe_aus(self):
        self.aktualisieren()

    def abschalten(self):
        """Einstellung anfragen_anzeige auf „nein“ (wieder einschalten in Mein Arbeitsplatz → Gemeinsamer Ordner)."""
        self.abgeschaltet = True        # gilt sofort und bleibt, auch wenn nicht gespeichert werden kann (Lesemodus)
        try:
            if not getattr(self.f.db, "nur_lesen", False):
                self.f.db.einstellung_setzen(EINSTELLUNG, "nein")
                self.abgeschaltet = False   # gespeichert: ab jetzt gilt die Einstellung (wieder einschaltbar)
        except Exception:               # noqa: BLE001
            from . import protokoll
            protokoll.warnung("Anfragen: Anzeige konnte nicht abgeschaltet werden")
        self.liste_zu()
        self.hide()

    def contextMenuEvent(self, e):
        self.menue.popup(e.globalPos())
        e.accept()

    def ziel_bei(self, pos):
        """Klickziel an einer Stelle im Feld: „meine“, „ueberfaellig“ oder „neu“."""
        for w in (self.meine, self.spaet):
            if w.isVisible() and w.geometry().contains(pos):
                return w.property("ziel")
        return "neu"

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._druck = (e.globalPosition().toPoint(), self.pos())
            self._gezogen = False
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._druck is not None and e.buttons() & Qt.MouseButton.LeftButton:
            weg = e.globalPosition().toPoint() - self._druck[0]
            if self._gezogen or weg.manhattanLength() >= ZIEHEN_AB:
                if not self._gezogen:
                    self._gezogen = True
                    self.setCursor(Qt.CursorShape.SizeAllCursor)
                self.verschieben(self._druck[1] + weg)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self._druck is not None:
            gezogen, self._druck, self._gezogen = self._gezogen, None, False
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            if gezogen:
                self._position_schreiben()
            else:
                self.oeffnen(self.ziel_bei(e.position().toPoint()))
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def _link(self, ziel):
        if str(ziel).startswith("akte:"):
            self.oeffnen("neu", nr=str(ziel)[5:])
        else:
            self.oeffnen(ziel)

    def oeffnen(self, ziel="neu", nr=None):
        """Programm nach vorn, Seite Anfragen: Ordner Neu, Filter Meine/Überfällig oder genau eine Anfrage (nr)."""
        f = self.f
        if f.isMinimized():
            f.showNormal()
        f.raise_()
        f.activateWindow()
        seite = getattr(f, "anfragen_seite", None)
        if seite is not None:
            try:
                f.reiter.setCurrentWidget(seite)
                if ziel in ("meine", "ueberfaellig"):
                    seite.filter_setzen(ziel)
                else:
                    seite.ordner = "neu"
                    seite.filter_setzen("")
                if nr:
                    seite.waehlen(nr)
            except Exception:           # noqa: BLE001
                from . import protokoll
                protokoll.warnung("Anfragen: Seite konnte nicht geöffnet werden")
        self.liste_zu()                 # das Feld selbst bleibt stehen (dauerhaft, Patrick 03.12.2026)


def anzeige(fenster, erzeugen=True):
    """Die Anzeige des Hauptfensters (einmal je Fenster) oder None."""
    a = fenster.__dict__.get("_anfragen_anzeige")
    if a is None and erzeugen:
        a = AnfragenAnzeige(fenster)
        fenster._anfragen_anzeige = a
    return a


def melden(fenster, offen, meine=0, spaet=0):
    """Stand an die Anzeige geben (aus der Seite Anfragen). Ohne offene Anfragen und ohne Anzeige: nichts erzeugen.
    Nur Anzeige: Fehler stören nie die Seite."""
    try:
        a = anzeige(fenster, erzeugen=bool(offen) and an(fenster.db))
        if a is not None:
            a.setzen(offen, meine, spaet)
        tray = fenster.__dict__.get("_tray")      # Symbol im Infobereich (teilen_fenster._tray): Zahl im Tooltip
        if tray is not None:
            t = text(len(set(offen)), meine, spaet)
            tray.setToolTip(fenster.windowTitle() + (f"\n{t}" if t else ""))
    except Exception:           # noqa: BLE001
        from . import protokoll
        protokoll.warnung("Anfragen: Anzeige über der Taskleiste nicht gesetzt")
    return fenster.__dict__.get("_anfragen_anzeige")


def schliessen(fenster):
    a = fenster.__dict__.pop("_anfragen_anzeige", None)
    if a is not None:
        try:
            app = QApplication.instance()
            if app is not None:
                try:
                    app.applicationStateChanged.disconnect(a._zustand)
                except (RuntimeError, TypeError):
                    pass
            a.liste_zu()
            if a.liste_fenster is not None:
                a.liste_fenster.deleteLater()
            a.hide()
            a.deleteLater()
        except RuntimeError:
            pass
