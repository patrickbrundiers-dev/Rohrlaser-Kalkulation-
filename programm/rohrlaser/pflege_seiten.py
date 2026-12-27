"""Bereiche „Bauteile“ und „Stammdaten“ in der Navigation (Entwurf 4 „Premium Kalkulation“, UI-M1; Patrick 27.12.2026:
Bauteile und Stammdaten als eigene Einträge, der 3D-Editor öffnet sich weiter aus dem Angebot).

Beide Seiten sind nur neue Wege zu Vorhandenem, keine zweite Verwaltung:
- BauteileSeite zeigt die Bauteilbibliothek (bibliothek_dialog.BibliothekDialog) als Seite statt als Fenster aus dem
  Angebot. Einsetzen als Position bleibt im Angebot; hier: suchen, ansehen, Favorit, Kategorie, kopieren, löschen.
- StammdatenUebersicht zeigt je Stammdatentabelle eine Karte mit Anzahl; „Öffnen“ springt zur selben Seite unter
  Einstellungen (Admin-Schutz und Rechte gelten dort unverändert).
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from . import bausteine

SPALTEN = 3             # Karten je Zeile der Stammdaten-Übersicht


class BauteileSeite(QWidget):
    """Bauteilbibliothek als Bereich. Die Bibliothek entsteht erst beim ersten Zeigen (Programmstart bleibt schnell)."""
    titel = "Bauteile"

    def __init__(self, fenster):
        super().__init__()
        self.f = fenster
        self.bibliothek = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

    def bibliothek_erzeugen(self):
        if self.bibliothek is None:
            from .bibliothek_dialog import BibliothekDialog
            self.bibliothek = BibliothekDialog(self.f.db, self, einsetzen=False)
            self.bibliothek.setWindowFlags(Qt.Widget)
            # „Schließen“ gehört zum Fenster aus dem Angebot; als Seite gibt es nichts zu schließen
            self.bibliothek.knoepfe["schliessen"].hide()
            self.layout().addWidget(self.bibliothek, 1)
        return self.bibliothek

    def showEvent(self, e):
        super().showEvent(e)
        b = self.bibliothek
        if b is None:
            self.bibliothek_erzeugen()
        else:
            b.kategorien_laden()
            b.laden()

    def neu_laden(self):
        if self.bibliothek is not None:
            self.bibliothek.kategorien_laden()
            self.bibliothek.laden()


class StammdatenUebersicht(QWidget):
    """Karten je Stammdatentabelle; „Öffnen“ zeigt die Seite unter Einstellungen. eintraege = [(Titel, Seite,
    Tabellenname oder None)] in der Reihenfolge der Einstellungen."""
    titel = "Stammdaten"

    def __init__(self, fenster, eintraege):
        super().__init__()
        self.f = fenster
        self.eintraege = list(eintraege)
        self.anzahl = {}
        lay = QVBoxLayout(self)
        flaeche = QScrollArea()
        flaeche.setWidgetResizable(True)
        flaeche.setFrameShape(QScrollArea.NoFrame)
        innen = QWidget()
        raster = QGridLayout(innen)
        raster.setSpacing(12)
        for i, (titel, seite, tabelle) in enumerate(self.eintraege):
            knopf = bausteine.knopf("Öffnen")
            knopf.setProperty("eintrag", i)
            knopf.clicked.connect(self._geklickt)      # gebundene Methode statt Lambda: kein Zyklus beim Beenden
            k = bausteine.karte(titel, [knopf])
            zahl = QLabel("")
            zahl.setObjectName("nebentext")
            k.inhalt.addWidget(zahl)
            self.anzahl[titel] = (zahl, tabelle)
            raster.addWidget(k, i // SPALTEN, i % SPALTEN)
        raster.setRowStretch(len(self.eintraege) // SPALTEN + 1, 1)
        flaeche.setWidget(innen)
        lay.addWidget(flaeche, 1)

    def _geklickt(self):
        i = self.sender().property("eintrag")
        if isinstance(i, int) and 0 <= i < len(self.eintraege):
            self.oeffnen(self.eintraege[i][1])

    def oeffnen(self, seite):
        """Zur Seite unter Einstellungen wechseln (Schutz und Rechte wie beim Weg über Einstellungen)."""
        self.f.reiter.setCurrentWidget(self.f.bereich)
        self.f.bereich.zeigen(seite)

    def neu_laden(self):
        for zahl, tabelle in self.anzahl.values():
            if tabelle is None:
                zahl.setText("Vorgaben und Zeiten")
                continue
            n = self.f.db.anzahl(tabelle)
            zahl.setText(f"{n} Einträge" if n != 1 else "1 Eintrag")

    def showEvent(self, e):
        super().showEvent(e)
        self.neu_laden()
