"""Zugangssystem Paket F: Fenster „Entwickler-Übersicht“ und Menü „Entwickler“ (nur mit Entwickler-Ausweis).

Die Daten sammelt zugang_uebersicht.py. Das Fenster zeigt sie in Reitern (je Reiter eine Tabelle und eine Zeile
Zusammenfassung) und springt für Änderungen auf die bestehenden Seiten: Benutzer und Rollen, Arbeitsplätze und
Rechte, Lizenz. Die prüfen ihre Rechte selbst; der Entwickler darf dort alles.
"""
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHeaderView, QLabel, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from . import zugang_uebersicht as U
from . import spaltenbreite

TASTE = "Ctrl+Alt+E"


class UebersichtDialog(QDialog):
    def __init__(self, f, db, lizenz_stelle=None):
        super().__init__(f)
        self.f, self.db, self.lizenz_stelle = f, db, lizenz_stelle
        self.setWindowTitle("Entwickler-Übersicht")
        self.resize(1100, 640)
        lay = QVBoxLayout(self)
        self.kopf = QLabel("Nur für den Entwickler: Stand dieser Installation. Ändern über die Knöpfe unten.")
        self.kopf.setWordWrap(True)
        lay.addWidget(self.kopf)
        self.reiter = QTabWidget()
        lay.addWidget(self.reiter, 1)
        self.knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        self.knoepfe.button(QDialogButtonBox.Close).setText("Schließen")
        self.knoepfe.rejected.connect(self.reject)
        for text, ziel in (("Aktualisieren", self.laden),
                           ("Als Text kopieren", self.kopieren),
                           ("Arbeitsplätze, Benutzer und Rechte …", lambda: self._springen("plaetze_seite")),
                           ("Lizenz …", lambda: self._lizenz())):
            k = self.knoepfe.addButton(text, QDialogButtonBox.ActionRole)
            k.clicked.connect(ziel)
        lay.addWidget(self.knoepfe)
        self.teile = []
        self.laden()

    def laden(self):
        aktuell = self.reiter.currentIndex()
        self.reiter.clear()
        self.teile = U.sammeln(self.db, self.lizenz_stelle)
        for t in self.teile:
            self.reiter.addTab(self._seite(t), f"{t.titel} ({len(t.zeilen)})" if t.name not in ("system", "rechte")
                               else t.titel)
        if aktuell >= 0:
            self.reiter.setCurrentIndex(aktuell)

    def _seite(self, t):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(4, 6, 4, 4)
        if t.text:
            z = QLabel(t.text)
            z.setWordWrap(True)
            z.setTextInteractionFlags(z.textInteractionFlags() | z.textInteractionFlags().TextSelectableByMouse)
            lay.addWidget(z)
        tab = QTableWidget(len(t.zeilen), len(t.spalten))
        tab.setHorizontalHeaderLabels(list(t.spalten))
        tab.setEditTriggers(QTableWidget.NoEditTriggers)
        tab.setSelectionBehavior(QTableWidget.SelectRows)
        tab.verticalHeader().setVisible(False)
        for r, zeile in enumerate(t.zeilen):
            for c, wert in enumerate(zeile):
                tab.setItem(r, c, QTableWidgetItem("" if wert is None else str(wert)))
        tab.resizeColumnsToContents()
        tab.horizontalHeader().setSectionResizeMode(len(t.spalten) - 1, QHeaderView.Stretch)
        spaltenbreite.koepfe_ganz(tab)  # kein Spaltenkopf gekürzt (UI-Funktionsprüfung F-02)
        lay.addWidget(tab, 1)
        w.tabelle = tab
        return w

    def text(self):
        """Ganze Übersicht als Text (für Support und Abnahme)."""
        aus = []
        for t in self.teile:
            aus.append(f"== {t.titel} ==")
            if t.text:
                aus.append(t.text)
            aus.append(" | ".join(t.spalten))
            aus += [" | ".join("" if w is None else str(w) for w in z) for z in t.zeilen]
            aus.append("")
        return "\n".join(aus)

    def kopieren(self):
        QApplication.clipboard().setText(self.text())
        if hasattr(self.f, "meldung"):
            self.f.meldung("Entwickler-Übersicht als Text in die Zwischenablage kopiert.")

    def _springen(self, attr):
        seite = getattr(self.f, attr, None)
        if seite is not None and hasattr(self.f, "zeigen"):
            self.f.zeigen(seite)
            self.accept()

    def _lizenz(self):
        if hasattr(self.f, "lizenz_zeigen"):
            self.accept()
            self.f.lizenz_zeigen()


# ------------------------------------------------------------------ Menü im Hauptfenster
def einrichten(f):
    """Menü „Entwickler“ an die Menüleiste hängen (zunächst verborgen; anwenden() zeigt es nach der Anmeldung mit
    dem Entwickler-Ausweis)."""
    m = f.menuBar().addMenu("&Entwickler")
    a = QAction("Entwickler-Übersicht …", f)
    a.setShortcut(QKeySequence(TASTE))
    a.triggered.connect(lambda: oeffnen(f))
    m.addAction(a)
    f.addAction(a)
    for text, attr in (("Arbeitsplätze, Benutzer und Rechte", "plaetze_seite"),
                       ("Admin-Schutz der Einstellungen", "admin_seite")):
        b = QAction(text, f)
        b.triggered.connect(lambda _=False, x=attr: f.zeigen(getattr(f, x)) if getattr(f, x, None) else None)
        m.addAction(b)
    c = QAction("Lizenz …", f)
    c.triggered.connect(lambda: f.lizenz_zeigen())
    m.addAction(c)
    f.entwickler_menue, f.entwickler_aktion = m, a
    anwenden(f)
    return m


def _pruefstelle(f):
    an = getattr(f, "_anmeldung", None)
    return getattr(an, "ps", None) if an is not None else None


def anwenden(f):
    """Menü und Tastenkürzel nur für die Sitzung mit Entwickler-Ausweis."""
    m = getattr(f, "entwickler_menue", None)
    if m is None:
        return
    an = U.darf(_pruefstelle(f)) == ""
    from . import kopfleiste
    kopfleiste.menue_erlauben(f, m, an)
    f.entwickler_aktion.setEnabled(an)


def oeffnen(f):
    """Übersicht öffnen. Ergebnis: Dialog oder None (ohne Recht: Meldung)."""
    grund = U.darf(_pruefstelle(f))
    if grund:
        f.meldung(f"Entwickler-Übersicht: {grund}", fehler=True)
        return None
    d = UebersichtDialog(f, f.db, getattr(f, "lizenz", None))
    if not getattr(f, "stumm", False):
        d.show()
    return d
