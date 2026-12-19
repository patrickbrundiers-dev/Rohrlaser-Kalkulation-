"""Fenster „Klassifizierung …“ im STEP-Prüfdialog (A-2026-007 P1d, Konzept 3.1): woher die Art kommt (automatisch,
gelernt, von Hand, Normteil laut Name, Näherung), alle Klassen mit ihrer Messung bzw. dem Grund, warum sie nicht
gemessen ist, der Verlauf der Artwechsel und die Knöpfe Übernehmen, Letzte Änderung zurücknehmen und Automatische
Erkennung wiederherstellen. Der Dialog ändert die Messwerte nicht selbst: er ruft die Funktionen des Prüfdialogs auf
(setzen(klasse), zuruecknehmen(), automatisch()), damit Prüfdialog und 3D-Ansicht denselben Weg nehmen (B05)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFormLayout, QLabel, QSplitter, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from . import bausteine, step, step_neben

KANDIDAT_SPALTEN = ("Klasse", "Unterart", "Messung", "Grund")
VERLAUF_SPALTEN = ("Zeit", "von", "nach", "Weg")
WEG_TEXT = {"alternative": "andere Messung", "gruppe": "andere Klasse"}
_WEG = {"nachmessen": "nicht gemessen – wird nachgemessen", "Näherung": "nicht gemessen – Näherung aus dem Hüllquader"}


def _zeit(t):
    t = str(t or "")
    if len(t) >= 16 and t[4] == "-":
        return f"{t[8:10]}.{t[5:7]}.{t[:4]} {t[11:16]}"
    return t


def _kennung(k):
    gr, _, form = str(k or "").partition("|")
    form = step.unterart(dict(profilform=form)) if form else ""
    return f"{gr} – {form}" if form else gr


class KlassifizierungDialog(QDialog):
    """m: Messwerte des Teils (Leitkörper der Zeile); name: Anzeige im Titel; setzen/zuruecknehmen/automatisch:
    Rückrufe des Prüfdialogs (je True, wenn etwas geändert wurde); danach liest der Dialog m neu."""

    def __init__(self, parent, m, name="", setzen=None, zuruecknehmen=None, automatisch=None):
        super().__init__(parent)
        self.m, self._setzen, self._zurueck, self._auto = m, setzen, zuruecknehmen, automatisch
        self.setWindowTitle(f"Klassifizierung – {name}" if name else "Klassifizierung")
        self.resize(820, 560)
        lay = QVBoxLayout(self)
        self.kopf = step_neben.kopf("Klassifizierung", name)
        lay.addWidget(self.kopf)
        jetzt = bausteine.karte("Jetzt")
        form = QFormLayout()
        self.l_klasse, self.l_zustand, self.l_grund, self.l_katalog = QLabel(), QLabel(), QLabel(), QLabel()
        self.l_grund.setWordWrap(True)
        self.l_katalog.setWordWrap(True)
        form.addRow("Klasse:", self.l_klasse)
        form.addRow("Zustand:", self.l_zustand)
        form.addRow("Grund:", self.l_grund)
        form.addRow("Normteilkatalog:", self.l_katalog)
        jetzt.inhalt.addLayout(form)
        lay.addWidget(jetzt)
        teiler = QSplitter(Qt.Vertical)
        klassen = bausteine.karte("Klassen dieses Teils")
        hilfe = QLabel("Jede gemessene Klasse ist wählbar; die Messung bleibt unverändert, Haken, Profil und Werkstoff "
                       "merkt sich das Programm je Klasse. Doppelklick übernimmt.")
        hilfe.setObjectName("nebentext")
        hilfe.setWordWrap(True)
        klassen.inhalt.addWidget(hilfe)
        self.kandidaten = QTableWidget(0, len(KANDIDAT_SPALTEN))
        self.kandidaten.setHorizontalHeaderLabels(KANDIDAT_SPALTEN)
        self.kandidaten.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.kandidaten.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.kandidaten.setSelectionMode(QAbstractItemView.SingleSelection)
        self.kandidaten.verticalHeader().setVisible(False)
        self.kandidaten.itemSelectionChanged.connect(self._knoepfe)
        self.kandidaten.cellDoubleClicked.connect(lambda *_: self.uebernehmen())
        klassen.inhalt.addWidget(self.kandidaten, 1)
        teiler.addWidget(klassen)
        verlauf = bausteine.karte("Verlauf der Änderungen")
        self.verlauf = QTableWidget(0, len(VERLAUF_SPALTEN))
        self.verlauf.setHorizontalHeaderLabels(VERLAUF_SPALTEN)
        self.verlauf.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.verlauf.verticalHeader().setVisible(False)
        self.verlauf_stapel = step_neben.ListeOderLeer(self.verlauf)
        verlauf.inhalt.addWidget(self.verlauf_stapel, 1)
        teiler.addWidget(verlauf)
        teiler.setSizes([260, 140])
        lay.addWidget(teiler, 1)
        self.k_uebernehmen = bausteine.knopf("Klasse übernehmen", haupt=True, klick=lambda: self.uebernehmen())
        self.k_zurueck = bausteine.knopf("Letzte Änderung zurücknehmen", klick=lambda: self.zuruecknehmen())
        self.k_auto = bausteine.knopf("Automatische Erkennung wiederherstellen", klick=lambda: self.automatisch())
        self.fuss = step_neben.fuss([self.k_zurueck, self.k_auto], haupt=self.k_uebernehmen, schliessen=self.reject)
        lay.addWidget(self.fuss)
        self.lesen()

    def lesen(self):
        """Anzeige aus den Messwerten neu aufbauen."""
        k = self.k = step.klassifizierung(self.m)
        self.l_klasse.setText(f"<b>{k['klasse']}</b>" + (f" – {k['unterart']}" if k["unterart"] else ""))
        from . import unterarten
        self.l_zustand.setText(k["zustand"] + (f" (erkannt: {k['gemessen']})" if k["gemessen"] != k["klasse"] else "")
                               + (f" – {k['unterart']}: {unterarten.MEHRDEUTIG[k['unterart']]}"
                                  if k["zustand"] == step.KL_MEHRDEUTIG else ""))
        self.l_grund.setText(k["grund"] or "wie gemessen")
        kat = k.get("katalog") or {}
        self.l_katalog.setText(
            "kein Abgleich (Katalog leer)" if not kat else
            f"Stufe {kat.get('stufe')} {kat.get('stufe_text')}: "
            + (f"{kat.get('kennung')} {kat.get('familie')} {kat.get('groesse')} – " if kat.get("kennung") else "")
            + str(kat.get("grund") or "") + f" (Katalogstand {kat.get('stand')})")
        self.kandidaten.setRowCount(len(k["kandidaten"]))
        for r, x in enumerate(k["kandidaten"]):
            werte = (x["klasse"] + (" (jetzt)" if x["aktuell"] else ""), x["unterart"],
                     x["text"] if x["messbar"] else _WEG.get(x.get("weg"), "nicht gemessen"), x["grund"])
            for c, w in enumerate(werte):
                it = QTableWidgetItem(w)
                if not x["messbar"] and not x.get("weg"):
                    it.setFlags(it.flags() & ~Qt.ItemIsEnabled)
                self.kandidaten.setItem(r, c, it)
        self.kandidaten.resizeColumnsToContents()
        self.kandidaten.horizontalHeader().setStretchLastSection(True)
        self.verlauf.setRowCount(len(k["verlauf"]))
        for r, v in enumerate(reversed(k["verlauf"])):
            for c, w in enumerate((_zeit(v.get("zeit")), _kennung(v.get("von")), _kennung(v.get("nach")),
                                   WEG_TEXT.get(v.get("weg"), str(v.get("weg") or "")))):
                self.verlauf.setItem(r, c, QTableWidgetItem(w))
        self.verlauf.resizeColumnsToContents()
        if k["verlauf"]:
            self.verlauf_stapel.liste()
        else:
            self.verlauf_stapel.leer("Noch keine Änderungen: die Klasse ist so, wie die Messung sie erkannt hat.")
        self._knoepfe()

    def gewaehlt(self):
        """Gewählte Klasse in der Tabelle oder None."""
        r = self.kandidaten.currentRow()
        if r < 0 or r >= len(self.k["kandidaten"]) or not self.kandidaten.selectionModel().hasSelection():
            return None
        return self.k["kandidaten"][r]["klasse"]

    def _knoepfe(self):
        gw = self.gewaehlt()
        x = next((x for x in self.k["kandidaten"] if x["klasse"] == gw), None)
        self.k_uebernehmen.setEnabled(bool(self._setzen and x and (x["messbar"] or x.get("weg"))
                                           and not x["aktuell"]))
        self.k_zurueck.setEnabled(bool(self._zurueck and self.k["verlauf"]))
        self.k_auto.setEnabled(bool(self._auto and self.k["gemessen"] != self.k["klasse"]))

    def waehlen(self, klasse):
        """Zeile der Klasse markieren (Tests, Bedienung per Tastatur); True, wenn vorhanden."""
        for r, x in enumerate(self.k["kandidaten"]):
            if x["klasse"] == klasse:
                self.kandidaten.selectRow(r)
                return True
        return False

    def uebernehmen(self):
        gw = self.gewaehlt()
        if gw and self.k_uebernehmen.isEnabled() and self._setzen(gw):
            self.lesen()
            return True
        return False

    def zuruecknehmen(self):
        if self.k_zurueck.isEnabled() and self._zurueck():
            self.lesen()
            return True
        return False

    def automatisch(self):
        if self.k_auto.isEnabled() and self._auto():
            self.lesen()
            return True
        return False
