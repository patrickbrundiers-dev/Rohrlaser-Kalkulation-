"""Einkaufspreise nur mit Recht anzeigen (Desktop Next Generation M2.1 E, Patrick 27.12.2026: „Im Programm
ausblenden“).

Ohne das Recht „Einkaufspreise anzeigen“ (zugang_rechte.ek_sichtbar) zeigt das Programm keine Einkaufspreise: Fenster,
die nur aus Einkaufspreisen bestehen, öffnen sich nicht (NurMitEk), gemischte Tabellen blenden die Spalten aus
(spalten_ausblenden), einzelne Werte erscheinen als „–“ (wert). Gerechnet wird unverändert mit den Einkaufspreisen;
Angebots-PDF und Verkaufspreise bleiben, wie sie sind. Grenze: Mit einer eigenen Verbindung zum Server (psql, Excel)
bleiben die Preise lesbar, weil jeder Arbeitsplatz selbst rechnet. Oberflächen-Modul (Qt); Qt-freie Teile wie
pdf.py bekommen das Ergebnis von sichtbar() als Parameter.
"""
from PySide6.QtWidgets import QDialog

from . import bausteine
from . import zugang_rechte as ZR

VERBORGEN = "–"
TITEL = "Einkaufspreise ausgeblendet"
EK_GRUND = ZR.EK_GRUND


# Stammdaten-Spalten mit Einkaufspreisen: Tabelle -> Feldnamen bzw. Titel berechneter Spalten. Verkaufspreise
# (Gewinde, Zusatzarbeiten) und Frachtkosten zählen nicht.
EK_SPALTEN = {"preise": {"preis", "Preis €/m automatisch"}, "werkstoffe": {"tonnenpreis"},
              "oberflaechen": {"aufpreis_m", "aufpreis_basis"}, "lieferlaengen": {"preis"},
              "material_lieferanten": {"preis"}, "blech_werkstoffe": {"preis_kg"},
              "drehfraes_werkstoffe": {"preis_kg"}, "zukauf_artikel": {"preis_kg"}, "zukauf_bezug": {"preise"},
              "online_preise": {"preis"}}


def ek_spalte(tabelle, name):
    """Ist diese Stammdaten-Spalte (Feldname oder Titel einer berechneten Spalte) ein Einkaufspreis?"""
    return name in EK_SPALTEN.get(tabelle, ())


def sichtbar(db=None):
    return ZR.ek_sichtbar(db)


def wert(text, db=None):
    """Anzeigetext eines Einkaufspreises: der Text oder „–“ ohne Recht."""
    return text if sichtbar(db) else VERBORGEN


def melden(eltern):
    bausteine.mitteilen(eltern, TITEL, ZR.EK_GRUND)


def pruefen(eltern=None, db=None):
    """Vor dem Öffnen eines Fensters mit Einkaufspreisen: True = darf, sonst Hinweis und False."""
    if sichtbar(db):
        return True
    melden(eltern)
    return False


def spalten_ausblenden(tabelle, spalten, db=None):
    """Spalten (Indizes) einer QTableView/QTableWidget ohne Recht ausblenden, mit Recht wieder zeigen."""
    weg = not sichtbar(db)
    for s in spalten:
        if s is not None and 0 <= s:
            tabelle.setColumnHidden(s, weg)
    return weg


class NurMitEk:
    """Mixin für Fenster, die nur Einkaufspreise zeigen (vor QDialog in die Basisklassen): ohne Recht öffnen exec(),
    open() und show() das Fenster nicht, sondern nennen den Grund."""
    ek_db = None

    def _ek_frei(self):
        if sichtbar(getattr(self, "db", None) or self.ek_db):
            return True
        melden(self.parent() if hasattr(self, "parent") else None)
        return False

    def exec(self):
        if not self._ek_frei():
            return QDialog.Rejected
        return super().exec()

    def open(self):
        if self._ek_frei():
            super().open()

    def show(self):
        if self._ek_frei():
            super().show()
