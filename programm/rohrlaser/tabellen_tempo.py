"""Tabellen schnell neu füllen (Supportpaket 30.11.2026: 51 s Hänger je Taste im Fenster „Kunde für das Angebot
wählen“).

Qt rechnet bei Spalten mit Breite „nach Inhalt“ (QHeaderView.ResizeToContents) die Breite über alle Zeilen neu, sobald
eine vorhandene Zelle ersetzt wird. Eine Tabelle mit 500 Zeilen × 6 Spalten neu zu füllen kostet so rund 50 s, in eine
leere Tabelle nur 0,05 s. Das Programm füllt Tabellen an über hundert Stellen mit setRowCount(n) + setItem neu.

einschalten() hüllt QTableWidget.setRowCount: hat die Tabelle schon Zeilen, stehen ihre „nach Inhalt“-Spalten bis zum
Ende des laufenden Aufrufs auf „frei“ und werden danach einmal nach Inhalt gerechnet. Inhalt, Auswahl und Ergebnis
(Spaltenbreiten) bleiben wie vorher, nur das Rechnen kommt einmal statt bei jeder Zelle.
"""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QHeaderView, QTableWidget

_ORIGINAL = None
_MERKER = "_rl_breiten_pause"


def _zurueck(t):
    try:
        modi = getattr(t, _MERKER, None)
        setattr(t, _MERKER, None)
        if not modi:
            return
        kopf = t.horizontalHeader()
        for c, m in enumerate(modi):
            if c < t.columnCount() and m == QHeaderView.ResizeToContents:
                kopf.setSectionResizeMode(c, m)
    except RuntimeError:        # Tabelle inzwischen geschlossen
        pass


def pausieren(t):
    """„Nach Inhalt“-Spalten von t bis zum Ende des laufenden Aufrufs aussetzen (dann einmal rechnen)."""
    if getattr(t, _MERKER, None):
        return
    kopf = t.horizontalHeader()
    modi = [kopf.sectionResizeMode(c) for c in range(t.columnCount())]
    if QHeaderView.ResizeToContents not in modi:
        return
    setattr(t, _MERKER, modi)
    for c, m in enumerate(modi):
        if m == QHeaderView.ResizeToContents:
            kopf.setSectionResizeMode(c, QHeaderView.Interactive)
    QTimer.singleShot(0, lambda: _zurueck(t))


def _set_row_count(self, n):
    if self.rowCount():
        try:
            pausieren(self)
        except Exception:       # noqa: BLE001  nie wegen der Beschleunigung scheitern
            from . import protokoll
            protokoll.warnung("Tabelle: Spaltenbreite nicht ausgesetzt")
    _ORIGINAL(self, n)


def einschalten():
    """Einmal beim Start (stil.anwenden); mehrfacher Aufruf schadet nicht."""
    global _ORIGINAL
    if _ORIGINAL is None:
        _ORIGINAL = QTableWidget.setRowCount
        QTableWidget.setRowCount = _set_row_count
