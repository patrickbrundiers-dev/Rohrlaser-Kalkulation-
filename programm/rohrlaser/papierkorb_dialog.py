"""Fenster „Papierkorb“ der Angebotsliste (Lückenplan L04, Patrick 17.12.2026): gelöschte Angebote der letzten 30 Tage
mit Nummer, Kunde, Bearbeiter, Löschzeit und Resttagen. „Wiederherstellen“ holt das markierte Angebot zurück;
„Endgültig löschen“ gibt es nur mit Admin-Rechten. Nach 30 Tagen löscht das Programm beim Start selbst."""
import datetime

from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import angebot_papierkorb, bausteine

SPALTEN = ("Nummer", "Kunde", "Bearbeiter", "Gelöscht am", "Gelöscht von", "Noch Tage")


def _zeit(iso):
    try:
        return datetime.datetime.fromisoformat(str(iso)).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return str(iso or "")


class PapierkorbDialog(QDialog):
    def __init__(self, eltern, db, admin=False, wiederherstellen=None):
        super().__init__(eltern)
        self.db, self.admin, self._wiederherstellen = db, admin, wiederherstellen
        self.eintraege = []
        self.setWindowTitle("Papierkorb (gelöschte Angebote)")
        self.setProperty("groesse", "mittel")       # UI 3.0 U8: Tabelle = mittel
        self.resize(760, 480)
        lay = QVBoxLayout(self)
        kopf = QLabel(f"Gelöschte Angebote bleiben {angebot_papierkorb.TAGE} Tage hier und lassen sich mit allen "
                      "Positionen und Staffeln wiederherstellen. Danach löscht das Programm sie endgültig."
                      + ("" if admin else " Vorher endgültig löschen geht nur mit Admin-Rechten."))
        kopf.setWordWrap(True)
        lay.addWidget(kopf)
        self.liste = QTableWidget(0, len(SPALTEN))
        self.liste.setHorizontalHeaderLabels(SPALTEN)
        self.liste.verticalHeader().setVisible(False)
        self.liste.setAlternatingRowColors(True)
        self.liste.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.liste.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.liste.setSelectionMode(QAbstractItemView.SingleSelection)
        kopf_leiste = self.liste.horizontalHeader()
        kopf_leiste.setSectionResizeMode(QHeaderView.ResizeToContents)     # Spalten nie schmaler als ihr Inhalt
        kopf_leiste.setSectionResizeMode(1, QHeaderView.Stretch)            # Kunde nimmt den Rest
        kopf_leiste.setMinimumSectionSize(100)      # fette Spaltenköpfe ganz lesbar (dialog_rundgang)
        self.liste.itemSelectionChanged.connect(self._knoepfe)
        self.liste.itemDoubleClicked.connect(lambda _: self.zurueckholen())
        lay.addWidget(self.liste, 1)
        self.leer = QLabel("Der Papierkorb ist leer.")
        lay.addWidget(self.leer)
        unten = QHBoxLayout()
        self.zurueck_knopf = QPushButton("Wiederherstellen")
        self.zurueck_knopf.setObjectName("primaer")
        self.zurueck_knopf.clicked.connect(self.zurueckholen)
        self.endgueltig_knopf = QPushButton("Endgültig löschen …")
        self.endgueltig_knopf.setObjectName("gefaehrlich")
        self.endgueltig_knopf.clicked.connect(lambda: self.endgueltig())     # nie checked an bestaetigt
        schliessen = QPushButton("Schließen")
        schliessen.clicked.connect(self.reject)
        unten.addWidget(self.zurueck_knopf)
        unten.addWidget(self.endgueltig_knopf)
        self.endgueltig_knopf.setHidden(not admin)      # erst nach dem Einsetzen (test_tooltip_windows W9)
        unten.addStretch(1)
        unten.addWidget(schliessen)
        lay.addLayout(unten)
        self.laden()

    def laden(self):
        self.eintraege = self.db.papierkorb_liste()
        self.liste.setRowCount(len(self.eintraege))
        for z, e in enumerate(self.eintraege):
            werte = (e["nummer"], e["kunde"], e["bearbeiter"], _zeit(e["geloescht_am"]), e["geloescht_von"],
                     str(e["rest_tage"]))
            for s, w in enumerate(werte):
                self.liste.setItem(z, s, QTableWidgetItem("" if w is None else str(w)))
        self.leer.setVisible(not self.eintraege)
        if self.eintraege:
            self.liste.setCurrentCell(0, 0)
        self._knoepfe()

    def gewaehlt(self):
        z = self.liste.currentRow()
        return self.eintraege[z] if 0 <= z < len(self.eintraege) else None

    def _knoepfe(self):
        da = self.gewaehlt() is not None
        self.zurueck_knopf.setEnabled(da)
        self.endgueltig_knopf.setEnabled(da)

    def zurueckholen(self):
        e = self.gewaehlt()
        if e is None:
            return None
        neu = self._wiederherstellen(e["id"]) if self._wiederherstellen else self.db.angebot_wiederherstellen(e["id"])
        self.laden()
        return neu

    def endgueltig(self, bestaetigt=False):
        e = self.gewaehlt()
        if e is None or not self.admin:
            return False
        if not bestaetigt and not bausteine.entscheiden(
                self, "Endgültig löschen", f"Angebot {e['nummer']} endgültig löschen? Das lässt sich nicht "
                "rückgängig machen; nur die tägliche Datensicherung enthält es dann noch.", ja="Endgültig löschen",
                nein="Behalten", gefaehrlich=True):
            return False
        self.db.papierkorb_endgueltig(e["id"])
        self.laden()
        return True
