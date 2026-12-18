"""Importbericht als Fenster (Masterplan STEP-Import-Dialog, Paket S9, 18.12.2026).

Nach dem STEP-Import stand der Bericht bisher als Text in einer Meldung („Bericht …“ → Textfenster mit aufklappbaren
Einzelheiten). Jetzt öffnet „Bericht …“ ein Ergebnisfenster:
- oben Kennzahlen (Positionen neu, Dateien, offene Punkte, Hinweise)
- Liste „Offene Punkte“: Positionen dieses Imports mit Status ungleich OK; Klick springt zur Position
- Liste „Dateien“: eine Zeile je STEP-Datei (step.importbericht)
- Liste „Hinweise“: die Zeilen des bisherigen Berichts; Zeilen mit „Pos. N“ oder Artikelnummer springen zur Position
- „Text kopieren“ legt den ganzen Bericht wie bisher als Text in die Zwischenablage (Supportpaket, E-Mail)

Nur Anzeige: Import, Positionen und Preise bleiben unverändert.
"""
import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QListWidget, QListWidgetItem, QSplitter, QVBoxLayout

from . import bausteine, step_neben

ROLLE_ZEILE = Qt.UserRole + 1
_POS = re.compile(r"^\s*Pos\.\s*([0-9]+[A-Za-z]?)\b")


def zeile_zu_position(text, positionen):
    """Index der Position, auf die sich eine Berichtszeile bezieht (Pos. N am Anfang oder Artikelnummer am Anfang
    der Zeile), sonst None."""
    m = _POS.match(str(text or ""))
    if m:
        nr = m.group(1)
        return next((r for r, p in enumerate(positionen) if str(p.get("pos") or "") == nr), None)
    kopf = str(text or "").split(":", 1)[0].strip()
    if not kopf:
        return None
    return next((r for r, p in enumerate(positionen) if kopf in (str(p.get("artikel") or ""),
                                                                    str(p.get("bezeichnung") or ""))), None)


def als_text(text, dateien, hinweise):
    """Bericht als Text wie bisher (Titelzeile der Meldung, dann Dateien und Hinweise)."""
    return "\n".join([str(text or "")] + ([""] if dateien or hinweise else []) + list(dateien) + list(hinweise))


class ImportberichtFenster(QDialog):
    """text = Meldung des Imports; dateien = step.importbericht-Zeilen; hinweise = Berichtszeilen; positionen = alle
    Positionen des Angebots; neu = Zeilen (Indizes) der Positionen dieses Imports; status(zeile) = Status der
    Positionszeile oder ""; springen(zeile) = zur Position (Angebot)."""

    def __init__(self, parent, text, dateien=(), hinweise=(), positionen=(), neu=(), status=None, springen=None):
        super().__init__(parent)
        self.setWindowTitle("STEP-Import: Bericht")
        self.resize(900, 600)
        self.text, self.dateien, self.hinweise = str(text or ""), list(dateien), list(hinweise)
        self.positionen, self.springen = list(positionen), springen
        lay = QVBoxLayout(self)
        self.kopf = step_neben.kopf("STEP-Import abgeschlossen", self.text)
        lay.addWidget(self.kopf)
        offen = []
        for r in neu:
            s = str((status(r) if status is not None else "") or "").strip()
            if s and s != "OK" and 0 <= r < len(self.positionen):
                offen.append((r, s))
        self.offen = offen
        self.kennzahlen = bausteine.kennzahlleiste([
            ("neu", "Positionen neu", str(len(neu))), ("dateien", "Dateien", str(len(self.dateien))),
            ("offen", "Offene Punkte", str(len(offen))), ("hinweise", "Hinweise", str(len(self.hinweise)))])
        lay.addWidget(self.kennzahlen)
        teiler = QSplitter(Qt.Vertical)
        self.offen_liste = self._liste()
        for r, s in offen:
            p = self.positionen[r]
            self._eintrag(self.offen_liste, f"Pos. {p.get('pos') or ''}  {p.get('artikel') or ''} – {s}", r)
        self.offen_karte = bausteine.karte("Offene Punkte")
        self.offen_stapel = step_neben.ListeOderLeer(self.offen_liste)
        if not offen:
            self.offen_stapel.leer("Keine offenen Punkte: alle neuen Positionen sind berechnet und ohne Hinweis.")
        self.offen_karte.inhalt.addWidget(self.offen_stapel)
        teiler.addWidget(self.offen_karte)
        self.datei_liste = self._liste()
        for z in self.dateien:
            self._eintrag(self.datei_liste, z, None)
        self.datei_karte = bausteine.karte("Dateien")
        self.datei_karte.inhalt.addWidget(self.datei_liste)
        self.datei_karte.setVisible(bool(self.dateien))
        teiler.addWidget(self.datei_karte)
        self.hinweis_liste = self._liste()
        for z in self.hinweise:
            self._eintrag(self.hinweis_liste, z, zeile_zu_position(z, self.positionen))
        self.hinweis_karte = bausteine.karte("Hinweise")
        self.hinweis_stapel = step_neben.ListeOderLeer(self.hinweis_liste)
        if not self.hinweise:
            self.hinweis_stapel.leer("Keine weiteren Hinweise zum Import.")
        self.hinweis_karte.inhalt.addWidget(self.hinweis_stapel)
        teiler.addWidget(self.hinweis_karte)
        lay.addWidget(teiler, 1)
        self.kopieren_knopf = bausteine.knopf("Text kopieren", klick=lambda: self.kopieren())
        self.kopieren_knopf.setToolTip("Den ganzen Bericht als Text in die Zwischenablage (wie bisher, z. B. für eine "
                                       "E-Mail oder das Supportpaket)")
        self.fuss = step_neben.fuss([self.kopieren_knopf], schliessen=self.accept)
        lay.addWidget(self.fuss)

    def _liste(self):
        w = QListWidget()
        w.setWordWrap(True)
        w.setAlternatingRowColors(True)
        w.itemClicked.connect(self._geklickt)
        w.itemActivated.connect(self._geklickt)
        return w

    def _eintrag(self, liste, text, zeile):
        it = QListWidgetItem(("➜ " if zeile is not None and self.springen is not None else "") + str(text))
        it.setData(ROLLE_ZEILE, zeile)
        it.setToolTip("Klick zeigt die Position im Angebot" if zeile is not None and self.springen is not None
                      else str(text))
        liste.addItem(it)
        return it

    def _geklickt(self, it):
        zeile = it.data(ROLLE_ZEILE)
        if zeile is not None and self.springen is not None:
            self.springen(zeile)

    def als_text(self):
        return als_text(self.text, self.dateien, self.hinweise)

    def kopieren(self):
        QApplication.clipboard().setText(self.als_text())
        bausteine.einblenden(self, "Bericht als Text kopiert")
