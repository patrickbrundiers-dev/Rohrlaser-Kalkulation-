"""Gemeinsamer Rahmen der Nebenfenster des STEP-Imports (Masterplan STEP-Import-Dialog, Paket S8, 18.12.2026).

Zukaufteile, Positionen in 3D, Importanalyse, Klassifizierung und die Schnellimport-Übersicht bekommen dieselben
Bausteine wie der Prüfdialog: Seitenkopf (Titel + eine Zeile Stand), Liste mit Leerzustand statt leerer Tabelle und
unten eine Aktionsleiste (links die Aktionen, rechts Schließen bzw. die Hauptaktion).

Nur Anzeige: Erkennung, Werte und Preise bleiben unverändert.
"""
from PySide6.QtWidgets import QStackedWidget

from . import bausteine


def kopf(titel, untertitel=""):
    """Seitenkopf eines Nebenfensters (bausteine.seitenkopf)."""
    return bausteine.seitenkopf(titel, untertitel)


def untertitel_setzen(k, text):
    k.untertitel.setText(text)
    k.untertitel.setVisible(bool(text))


def fuss(links=(), haupt=None, schliessen=None, schliessen_text="Schließen"):
    """Aktionsleiste unten: links = Knöpfe der Aktionen, haupt = Hauptknopf (Text oder QPushButton);
    schliessen = Funktion für einen Knopf „Schließen“ rechts (vor dem Hauptknopf; ohne Hauptknopf ist er es selbst).
    Ergebnis: bausteine.aktionsleiste mit .schliessen (QPushButton oder None)."""
    zu = None
    if schliessen is not None:
        zu = bausteine.knopf(schliessen_text, haupt=haupt is None, klick=lambda: schliessen())
        zu.setAutoDefault(False)            # Enter schließt das Fenster nicht
    leiste = bausteine.aktionsleiste(haupt=haupt if haupt is not None else zu, links=links)
    if haupt is not None and zu is not None:
        leiste.rechts_layout.insertWidget(max(0, leiste.rechts_layout.indexOf(leiste.haupt)), zu)
    for k in list(links) + ([leiste.haupt] if leiste.haupt is not None else []):
        k.setAutoDefault(False)
    leiste.schliessen = zu
    return leiste


class ListeOderLeer(QStackedWidget):
    """Liste und Leerzustand an einer Stelle: leer(text, knopf_text, klick) zeigt den Leerzustand, liste() die
    Liste. .leerzustand = bausteine.leerzustand."""

    def __init__(self, liste, text=""):
        super().__init__()
        self._liste = liste
        self.leerzustand = bausteine.leerzustand(text)
        self._klick = None
        self.leerzustand.knopf.clicked.connect(lambda: self._klick() if self._klick is not None else None)
        self.addWidget(liste)
        self.addWidget(self.leerzustand)

    def leer(self, text, knopf_text="", klick=None):
        z = self.leerzustand
        self._klick = klick
        z.setzen(text, knopf_text)
        self.setCurrentWidget(z)

    def liste(self):
        self.setCurrentWidget(self._liste)

    def ist_leer(self):
        return self.currentWidget() is self.leerzustand
