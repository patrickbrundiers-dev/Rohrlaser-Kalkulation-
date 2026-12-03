"""Kleine dauerhafte Anzeige offener Anfragen über der Taskleiste (Patrick 02.12.2026).

Statt wiederholter Windows-Meldungen steht unten rechts, direkt über der Taskleiste, ein kleines Feld
„3 offene Anfragen · 1 für Sie · 1 überfällig“. Es ist zu sehen, solange Anfragen offen sind und das Programm nicht im
Vordergrund ist (im Programm zeigt die Seitenleiste dieselbe Zahl). Ein Klick holt das Programm nach vorn und öffnet
die Seite Anfragen; „×“ blendet das Feld aus, bis eine weitere Anfrage dazukommt. Abschaltbar mit der Einstellung
anfragen_anzeige (Mein Arbeitsplatz → Gemeinsamer Ordner).

Das Feld nimmt nie den Fokus (Arbeit in anderen Programmen wird nicht unterbrochen) und steht immer oben.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QToolButton

from . import stil

EINSTELLUNG = "anfragen_anzeige"
RAND = 12                       # Abstand zum Bildschirmrand bzw. zur Taskleiste [px]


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
            "QToolButton { border: none; background: transparent; padding: 0 2px; }")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 4, 6)
        lay.setSpacing(6)
        self.symbol = QLabel("✉")
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.zu = QToolButton()
        self.zu.setText("×")
        self.zu.setToolTip("Ausblenden, bis eine weitere Anfrage dazukommt")
        self.zu.setCursor(Qt.CursorShape.ArrowCursor)
        self.zu.clicked.connect(self.ausblenden)
        lay.addWidget(self.symbol)
        lay.addWidget(self.label)
        lay.addWidget(self.zu)
        self.setToolTip("Klick: Programm nach vorn, Seite Anfragen öffnen")
        self.offen = set()              # Nummern der offenen Anfragen beim letzten Setzen
        self.ausgeblendet = None        # Nummern beim Klick auf „×“ (None = nicht ausgeblendet)
        self._text = ""
        app = QApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self._zustand)    # Methode, keine lambda: Qt trennt beim Löschen

    def _zustand(self, _zustand=None):
        self.aktualisieren()

    # ------------------------------------------------------------------ Stand
    def setzen(self, offen, meine=0, spaet=0):
        """Offene Anfragen (Nummern), davon meine und überfällige (Zahlen) setzen und das Feld zeigen/ausblenden."""
        offen = set(offen)
        if self.ausgeblendet is not None and offen - self.ausgeblendet:
            self.ausgeblendet = None    # eine weitere Anfrage: wieder zeigen
        self.offen = offen
        self._text = text(len(offen), meine, spaet)
        self.label.setText(self._text)
        rot = bool(spaet)
        self.symbol.setStyleSheet(f"color: {stil.ROT if rot else stil.AKZENT}; font-weight: bold;")
        self.aktualisieren()

    def soll_sichtbar(self):
        """Sichtbar, wenn eingeschaltet, etwas offen, nicht ausgeblendet und das Programm nicht im Vordergrund."""
        if not self._text or self.ausgeblendet is not None or not an(self.f.db):
            return False
        if getattr(self.f, "anzeige_immer", False):        # Tests
            return True
        return QGuiApplication.applicationState() != Qt.ApplicationState.ApplicationActive or self.f.isMinimized()

    def aktualisieren(self):
        try:
            if self.soll_sichtbar():
                self.adjustSize()
                self._platzieren()
                if not self.isVisible():
                    self.show()
                if QGuiApplication.platformName() != "offscreen":
                    self.raise_()
            elif self.isVisible():
                self.hide()
        except RuntimeError:            # Fenster beim Beenden schon weg
            pass

    def _platzieren(self):
        """Unten rechts über der Taskleiste (verfügbare Fläche des Bildschirms des Hauptfensters)."""
        sc = self.f.screen() if hasattr(self.f, "screen") else None
        sc = sc or QGuiApplication.primaryScreen()
        if sc is None:
            return
        g = sc.availableGeometry()
        self.move(g.right() - self.width() - RAND + 1, g.bottom() - self.height() - RAND + 1)

    # ------------------------------------------------------------------ Bedienung
    def ausblenden(self):
        self.ausgeblendet = set(self.offen)
        self.hide()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.oeffnen()
            e.accept()
            return
        super().mousePressEvent(e)

    def oeffnen(self):
        """Programm nach vorn, Seite Anfragen (Ordner Neu)."""
        f = self.f
        if f.isMinimized():
            f.showNormal()
        f.raise_()
        f.activateWindow()
        seite = getattr(f, "anfragen_seite", None)
        if seite is not None:
            try:
                f.reiter.setCurrentWidget(seite)
                seite.ordner = "neu"
                seite.filter_setzen("")
            except Exception:           # noqa: BLE001
                from . import protokoll
                protokoll.warnung("Anfragen: Seite konnte nicht geöffnet werden")
        self.hide()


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
            a.hide()
            a.deleteLater()
        except RuntimeError:
            pass
