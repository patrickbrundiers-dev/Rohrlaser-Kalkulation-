"""Formular rechts neben einer Stammdatentabelle (UI 3.0, Paket U7, Freigabe Patrick 16.12.2026).

Seitenmuster „Formularseite“: links die Tabelle, rechts die gewählte Zeile als Formular mit einer Zeile je Spalte,
Einheit rechts neben dem Feld (aus dem Spaltentitel, z. B. „Wandstärke [mm]“) und Prüfung beim Tippen.
Gespeichert wird über denselben Weg wie in der Tabelle (Sortierung.setData -> StammdatenModell.setData), also mit
denselben Prüfungen, Konfliktabfragen, Admin-Sperren und demselben Änderungsverlauf. Werte und Rechenwege ändern
sich dadurch nicht.
"""
import re

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QStyleOptionViewItem

from . import bausteine
from .stammdaten import wert_aus_text

EINHEIT = re.compile(r"^(.*?)\s*\[([^\]]+)\]\s*$")
BREITE_AB = 1400        # erst ab dieser Seitenbreite steht das Formular rechts (darunter nur die Tabelle wie bisher)
OHNE = ("maschinen", "kunden")      # eigene Ansichten: Maschinen-Editor bzw. Kunden-CRM


def titel_und_einheit(titel):
    """„Wandstärke [mm]“ -> („Wandstärke“, „mm“); ohne Klammer -> (titel, "")."""
    m = EINHEIT.match(titel or "")
    return (m.group(1), m.group(2)) if m else (titel or "", "")


def pruefmeldung(feld, text):
    """Fehlertext für die Eingabe text im Stammdatenfeld feld ("" = in Ordnung); dieselbe Regel wie beim Speichern."""
    try:
        wert_aus_text(feld, text)
    except ValueError as fehler:
        return str(fehler)
    if feld.pflicht and not str(text or "").strip():
        return f"{feld.titel}: Pflichtfeld."
    return ""


class StammdatenFormular(bausteine.DetailPanel):
    """Formular der gewählten Zeile einer StammdatenSeite (seite.ansicht, seite.filter, seite.modell)."""

    def __init__(self, seite):
        super().__init__("Links eine Zeile wählen, um sie hier zu bearbeiten.")
        self.seite = seite
        self.zeilen = {}            # Feldname -> formularzeile
        self._quelle_zeile = None
        self._zid = None            # id der gezeigten Zeile: nach dem Neuladen (jede Speicherung) wieder wählen
        self.setMinimumWidth(300)
        self.setMaximumWidth(460)
        seite.ansicht.selectionModel().currentRowChanged.connect(lambda *_: self.zeigen())
        seite.modell.modelReset.connect(self._nach_neuladen)
        seite.modell.dataChanged.connect(lambda *_: self._werte_nachziehen())

    # ------------------------------------------------------------------ Aufbau
    def _index(self, spalte):
        idx = self.seite.ansicht.currentIndex()
        if not idx.isValid():
            return None
        return self.seite.filter.index(idx.row(), spalte)

    def _nach_neuladen(self):
        """Das Modell lädt nach jeder Speicherung neu (Auswahl der Tabelle geht dabei verloren): dieselbe Zeile wieder
        wählen, damit Formular und Fokus bleiben; ist sie weg, wird das Formular leer."""
        modell = self.seite.modell
        r = next((i for i, z in enumerate(modell.daten) if self._zid is not None and z.get("id") == self._zid), None)
        idx = self.seite.filter.mapFromSource(modell.index(r, 0)) if r is not None else None
        if idx is not None and idx.isValid():
            self.seite.ansicht.selectionModel().setCurrentIndex(
                idx, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        self.zeigen()

    def zeigen(self, neu=False):
        """Formular für die aktuelle Zeile bauen (leer, wenn keine gewählt ist); dieselbe Zeile wie zuvor: nur die
        Werte nachziehen (neu=True baut trotzdem neu, z. B. nach Admin-Sperre)."""
        idx = self.seite.ansicht.currentIndex()
        if not idx.isValid():
            self.zeilen = {}
            self._quelle_zeile = self._zid = None
            self.leeren()
            return
        modell = self.seite.modell
        self._quelle_zeile = self.seite.filter.mapToSource(idx).row()
        z = modell.daten[self._quelle_zeile]
        if not neu and self.zeilen and z.get("id") == self._zid:
            self._werte_nachziehen()
            return
        self._zid = z.get("id")
        self.zeilen = {}
        schl = [str(z.get(n) or "") for n in self.seite.t.schluessel]
        titel = " · ".join(s for s in schl if s) or "Neue Zeile"
        pruefung = None
        if self.seite.pruefspalte is not None:
            pruefung = str(modell.roh(self._quelle_zeile, self.seite.pruefspalte) or "")
        chips = []
        if pruefung and pruefung.startswith("FEHLER"):
            chips.append(("Fehler", "fehler"))
        elif pruefung and pruefung.startswith("WARNUNG"):
            chips.append(("Warnung", "warnung"))
        self.inhalt_leeren()
        self.kopf_setzen(titel, chips)
        karte = self.karte(self.seite.t.titel)
        lay = karte.inhalt if hasattr(karte, "inhalt") else karte.layout()
        if pruefung and pruefung.startswith(("FEHLER", "WARNUNG")):
            hinweis = QLabel(pruefung)
            hinweis.setWordWrap(True)
            hinweis.setObjectName("fehlertext" if pruefung.startswith("FEHLER") else "warntext")
            lay.addWidget(hinweis)
        for spalte, (art, f) in enumerate(modell.spalten):
            if art != "feld" or self.seite.ansicht.isColumnHidden(spalte):
                continue
            zeile = self._feldzeile(spalte, f)
            if zeile is not None:
                lay.addWidget(zeile)
                self.zeilen[f.name] = zeile

    def _feldzeile(self, spalte, f):
        idx = self._index(spalte)
        if idx is None:
            return None
        name, einheit = titel_und_einheit(f.titel)
        frei = bool(idx.flags() & Qt.ItemIsEditable)
        if f.art == "mehrfach":         # Mehrfachauswahl öffnet einen eigenen Dialog: hier nur anzeigen
            feld = QLineEdit(str(idx.data(Qt.ItemDataRole.EditRole) or ""))
            feld.setReadOnly(True)
            feld.setToolTip("Mehrfachauswahl: in der Tabelle doppelklicken, um sie zu ändern")
            return bausteine.formularzeile(name, feld, einheit)
        if f.art == "auswahl":
            if f.auswahl == "janein":
                feld = QComboBox()
                feld.addItems(["", "ja", "nein"])
            else:
                feld = self.seite.ansicht.itemDelegate().createEditor(None, QStyleOptionViewItem(), idx)
                if feld is None:
                    return None
            feld.setCurrentText(str(idx.data(Qt.ItemDataRole.EditRole) or ""))
            feld.setEnabled(frei)
            feld.activated.connect(lambda _=0, s=spalte, w=feld: self._speichern(s, w.currentText()))
            if feld.isEditable():
                feld.lineEdit().editingFinished.connect(
                    lambda s=spalte, w=feld: self._speichern(s, w.currentText()))
            return bausteine.formularzeile(name, feld, einheit)
        feld = QLineEdit(str(idx.data(Qt.ItemDataRole.EditRole) or ""))
        feld.setReadOnly(not frei)
        feld.setEnabled(frei)           # gesperrt grau wie die Auswahlfelder (Admin-Sperre)
        if f.art in ("zahl", "ganz"):
            feld.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if f.von is not None and f.bis is not None:
                from .stammdaten import zahl_als_text
                feld.setToolTip(f"Erlaubt: {zahl_als_text(f.von)} bis {zahl_als_text(f.bis)}")
        elif f.art == "datum":
            feld.setPlaceholderText("TT.MM.JJJJ")
        zeile = bausteine.formularzeile(name, feld, einheit, pruefen=lambda t, f=f: pruefmeldung(f, t))
        feld.textEdited.connect(lambda _t, z=zeile: z.pruefen())        # Prüfung beim Tippen
        feld.editingFinished.connect(lambda s=spalte, w=feld, z=zeile: self._fertig(s, w, z))
        return zeile

    # ------------------------------------------------------------------ Speichern
    def _fertig(self, spalte, feld, zeile):
        if feld.isReadOnly() or not zeile.pruefen():
            return
        self._speichern(spalte, feld.text())

    def _speichern(self, spalte, text):
        """Wert über das Tabellenmodell speichern (gleiche Prüfung, Sperre und Verlauf wie beim Tippen in der Zelle)."""
        idx = self._index(spalte)
        if idx is None or not (idx.flags() & Qt.ItemIsEditable):
            return False
        if str(idx.data(Qt.ItemDataRole.EditRole) or "") == str(text or ""):
            return False
        return bool(self.seite.filter.setData(idx, text, Qt.ItemDataRole.EditRole))

    def _werte_nachziehen(self):
        """Nach einer Änderung (Tabelle oder Formular) die Felder auf den gespeicherten Stand bringen."""
        if self._quelle_zeile is None or not self.zeilen:
            return
        for spalte, (art, f) in enumerate(self.seite.modell.spalten):
            z = self.zeilen.get(f.name) if art == "feld" else None
            idx = self._index(spalte) if z is not None else None
            if idx is None or z.feld.hasFocus():
                continue
            text = str(idx.data(Qt.ItemDataRole.EditRole) or "")
            if isinstance(z.feld, QComboBox):
                z.feld.setCurrentText(text)
            elif z.feld.text() != text:
                z.feld.setText(text)
                z.pruefen()
