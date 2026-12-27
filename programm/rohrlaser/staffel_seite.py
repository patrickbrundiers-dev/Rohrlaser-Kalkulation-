"""Reiter 'Staffeln' im Angebot: Mengenstufen mit eigenen Werten (Materialzuschlag, Gewinn, Nebenkosten …) und
Ergebnis je Stufe mit allen Kostenpositionen bis zum Bruttopreis.

Rechnung in staffeln.py: Stufen legt nur der Mensch an (Patrick 26.10.2026: nie automatisch anlegen). Sind Stufen da
und ändert sich etwas am Angebot, rechnet der Mengenlauf (Optimierung je Stufe) die veralteten Stufen kurz nach der
letzten Änderung im Hintergrund neu (Patrick 28.10.2026), vor dem Angebots-PDF sofort; Mengen und Werte der Stufen
bleiben, wie sie eingetragen sind. Seit 24.11.2026 ist der Preis jeder Stufe der Preis der zentralen Kalkulation (wie
ein normales Angebot mit derselben Menge); nur die Sonderwerte der Stufe unter „Erweitert“ wirken sofort als Zu- bzw.
Abschlag. Unterreiter „Übersicht“: je Staffel Herstellkosten, Material, Maschine, Personal, Zusatz, Gemeinkosten,
Gewinn, Netto, Deckungsbeitrag, Marge und die Gegenprobe gegen die Angebotskalkulation.
"""
import copy
import datetime
import threading

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QObject, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox, QProgressDialog,
                               QPushButton, QSplitter, QTabWidget, QTableView, QTableWidget, QTableWidgetItem,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import abruf, ek_anzeige, fracht_angebot, hilfe, hintergrund, protokoll, rechnen, staffeln, stil, tempo
from .datenbank import AenderungsKonflikt
from .klartext import fehler_text
from .fenster import FARBE_BERECHNET, FARBE_STATUS
from .spaltenbreite import AutoGroesse
from .sichtbarkeit import ohne_wert
from .staffeln import EURO, PROZENT, UMLEGEN
from .stammdaten import Feld, wert_aus_text, zahl_als_text

GRAU = stil.farbe_fest(stil.TEXT_GRAU)
MATRIX_MAX = 8              # bis zu so vielen Stufen zeigt die Kostenmatrix alle nebeneinander (U-03)
MAX_ZEILEN_TABELLE = 8      # Stufentabelle wächst bis zu so vielen Zeilen mit (U-01)
FARBE_SUMME = stil.farbe_fest("#DDEBF7")
ZEILENHOEHE = 20


def _z(w, stellen=2):
    return zahl_als_text(w, stellen) if isinstance(w, (int, float)) and not isinstance(w, bool) else ""


def _zeit(iso):
    try:
        return datetime.datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M")
    except (TypeError, ValueError):
        return ""


def angebotspreise(positionen, zeilen):
    """Preis je Einheit im Angebot (Hauptmenge): je Position ohne Satz der Stückpreis, je Satz die Summe der
    Stückpreise × Stück je Satz (wie im Angebots-PDF). zeilen = rechnen.kalkulation(...)[0]."""
    out = {}
    for p, z in zip(positionen, zeilen):
        if not z or not staffeln.position_aktiv(p) or not isinstance(z.get("preis_teil"), (int, float)):
            continue
        satz = staffeln.txt(p.get("satz"))
        if satz:
            out[satz] = out.get(satz, 0.0) + z["preis_teil"] * staffeln.je_satz(p)
        elif staffeln.txt(p.get("pos")):
            out[staffeln.txt(p.get("pos"))] = z["preis_teil"]
    return out


# ------------------------------------------------------------------ Stufentabelle (Übersicht)
# Kennzahlen je Stufe (C-2026-010 Paket B, U-02): Preis je Einheit, Selbstkosten, Gewinn und Marge aus
# staffel_vergleich.betraege – derselbe Gewinn (inkl. Mindestpreis, Rabatt, Rundung) wie im Reiter Vergleich (U-05).
# Ein-/ausblenden: Rechtsklick auf den Spaltenkopf (spaltenbreite.AutoGroesse).
STUFEN_SPALTEN = ("Stufe", "Bezeichnung", "Mengen", "Eigene Werte", "Netto gesamt [€]", "€ je Einheit",
                  "Selbstkosten [€]", "Gewinn [€]", "Marge", "Prüfung", "Fracht", "Einzelangebot", "Status")
NETTO, JE_EINHEIT, SELBST, GEWINN, MARGE = 4, 5, 6, 7, 8
PRUEFUNG, FRACHT, EINZEL, STATUS = 9, 10, 11, 12       # Einzelangebot und Status: C-2026-005 P6-F
ZAHLEN_SPALTEN = (NETTO, JE_EINHEIT, SELBST, GEWINN, MARGE)


# Aktionen für das Einzelangebot einer Stufe (C-2026-005 P6) stehen im Menü „Einzelangebot ▾“ statt als eigene Knöpfe
EINZEL_MENUE = ("Als Einzelangebot erstellen", "Einzelangebot öffnen", "Neue Fassung aus Stufe", "PDF der Stufe",
                "E-Mail der Stufe …", "Stufe beauftragen …")

class StufenModell(QAbstractTableModel):
    """Stufen der Staffelpreise, eine Zeile je Stufe (nur Anzeige; Doppelklick öffnet das Fenster der Stufe)."""

    def __init__(self, seite):
        super().__init__()
        self.s, self.daten, self.einzel, self._betraege = seite, [], {}, {}

    def setzen(self, daten, einzel=None):
        """daten: Stufen; einzel: {Stufen-ID: gültiges Einzelangebot (dict nummer, vorgang)} (P6-F)."""
        self.beginResetModel()
        self.daten, self.einzel, self._betraege = daten, einzel or {}, {}
        self.endResetModel()

    def status_neu(self):
        """Nur die Spalte Prüfung neu zeichnen (Hintergrundlauf beginnt/endet, U-10)."""
        if self.daten:
            self.dataChanged.emit(self.index(0, PRUEFUNG), self.index(len(self.daten) - 1, PRUEFUNG))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.daten)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(STUFEN_SPALTEN)

    def headerData(self, abschnitt, richtung, rolle=Qt.ItemDataRole.DisplayRole):
        if rolle == Qt.ItemDataRole.DisplayRole:
            return STUFEN_SPALTEN[abschnitt] if richtung == Qt.Horizontal else str(abschnitt + 1)
        return None

    def mengen(self, st):
        return [z for z in self.s.s.stufen if z.get("stufe_id") == st["id"]]

    def zeilen(self, st):
        return [z for z in self.s.zeilen if z.get("stufe") == st["id"]]

    def betraege(self, st):
        """(Summen der Stufe, Grund) aus staffel_vergleich.betraege; je Anzeige einmal je Stufe (gemerkt)."""
        from . import staffel_vergleich
        if st["id"] not in self._betraege:
            self._betraege[st["id"]] = staffel_vergleich.betraege(self.zeilen(st))
        return self._betraege[st["id"]]

    def text(self, r, c):
        st = self.daten[r]
        if c == 0:          # mit Kennung des Einzelangebots (C-2026-005 P6-B): „Stufe 2 · -S2“
            return f"Stufe {r + 1}" + (f" · -{st['kennung']}" if st.get("kennung") else "")
        if c == 1:
            return st.get("bezeichnung") or ""
        if c == 2:
            return mengen_text(self.mengen(st), self.s.s.positionen) or "keine Mengen"
        if c == 3:
            return eigene_werte(st) or "wie Angebot"
        if c == NETTO:
            z = self.zeilen(st)
            return _z(sum(x["preis_gesamt"] for x in z)) if z and all(x.get("preis_gesamt") is not None for x in z) else ""
        if c == JE_EINHEIT:     # eine Mengenzeile: ihr Preis; mehrere: Tooltip mit allen
            z = self.zeilen(st)
            if len(z) == 1 and isinstance(z[0].get("preis_einheit"), (int, float)):
                return _z(z[0]["preis_einheit"], 3 if abs(z[0]["preis_einheit"]) < 1 else 2)
            return "mehrere" if len(z) > 1 and all(isinstance(x.get("preis_einheit"), (int, float)) for x in z) else ""
        if c in (SELBST, GEWINN, MARGE):
            b, _ = self.betraege(st)
            if b is None:
                return ""
            w = b[{SELBST: "herstell", GEWINN: "gewinn", MARGE: "marge"}[c]]
            return "" if w is None else _pct(w) if c == MARGE else _z(w)
        if c == FRACHT:
            return fracht_text(self.zeilen(st), abruf.aktiv(self.s.s.kopf))
        if c == EINZEL:
            return (self.einzel.get(st.get("id")) or {}).get("nummer") or ""
        if c == STATUS:         # Vorgang des Einzelangebots; ohne Einzelangebot ist die Stufe Teil des Angebots
            e = self.einzel.get(st.get("id"))
            return (e.get("vorgang") or "Entwurf") if e else ""
        return self.pruefung(st)

    def pruefung(self, st):
        mz = self.mengen(st)
        if not staffeln.gueltige(mz):
            return "FEHLER: keine Menge eingetragen"
        hinweise = [x.get("hinweis") or "" for x in self.zeilen(st)]
        fehler = next((h for h in hinweise if h.startswith("FEHLER")), None)
        if fehler:
            return fehler
        veraltet = next((h for h in hinweise if h.startswith("VERALTET")), "")
        if veraltet and self.s.laeuft():                # Zustand je Stufe (U-10)
            return "wird gerechnet …"
        if veraltet and self.s.abgebrochen:
            return "VERALTET – Berechnung abgebrochen"
        return veraltet or ("gemeinsamer Auftrag" if len(mz) > 1 else "eine Position")

    def data(self, index, rolle=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        if rolle in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            t = self.text(r, c)
            if rolle == Qt.ItemDataRole.ToolTipRole and c in (EINZEL, STATUS):
                return ("Einzelangebot der Stufe (öffnen: „Einzelangebot öffnen“) und sein Vorgang" if t else
                        "Noch kein Einzelangebot: die Stufe ist Teil des Hauptangebots („Als Einzelangebot erstellen“)")
            if rolle == Qt.ItemDataRole.ToolTipRole and c in (0, 1, 2, 3):
                return "Doppelklick: Stufe bearbeiten (Einstellungen, Materialpreise, Mengen)"
            if rolle == Qt.ItemDataRole.ToolTipRole and c == JE_EINHEIT:
                return "\n".join(f"{zeile_name(z)}: {_z(z['preis_einheit'])} € je {z.get('einheit') or 'Einheit'}"
                                  for z in self.zeilen(self.daten[r])
                                  if isinstance(z.get("preis_einheit"), (int, float))) or t
            if rolle == Qt.ItemDataRole.ToolTipRole and c in (SELBST, GEWINN, MARGE):
                b, grund = self.betraege(self.daten[r])
                return grund if b is None else {
                    SELBST: "Material, Fertigung, Zusatz und Gemeinkosten (ohne Gewinn, Fracht, Skonto)",
                    GEWINN: "Gewinn inkl. Mindestpreis, Rabatt und Rundung (wie im Reiter Vergleich)",
                    MARGE: "Gewinn ÷ Warenwert (Selbstkosten + Gewinn)"}[c]
            if rolle == Qt.ItemDataRole.ToolTipRole and c == FRACHT:     # Grund des Vertrauensstatus (P2)
                info = next((z.get("fracht_info") for z in self.zeilen(self.daten[r]) if z.get("fracht_info")), None)
                st = (info or {}).get("status")
                return t + (f"\nStatus {st['status']}: {st['grund']}" if st and st.get("grund") else "")
            return t
        if rolle == Qt.ItemDataRole.TextAlignmentRole and c in ZAHLEN_SPALTEN:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if rolle == Qt.ItemDataRole.BackgroundRole and c == STATUS:      # Farbe wie in der Angebotsübersicht
            from .angebot_fenster import VORGANG_FARBE
            farbe = VORGANG_FARBE.get(self.text(r, c))
            return QBrush(stil.farbe(farbe)) if farbe else None
        if rolle == Qt.ItemDataRole.BackgroundRole and c == PRUEFUNG:
            t = self.text(r, c)
            return QBrush(FARBE_STATUS["FEHLER"] if t.startswith("FEHLER") else FARBE_STATUS["WARNUNG"]
                          if t.startswith(("VERALTET", "wird gerechnet")) else FARBE_BERECHNET)
        return None

    def flags(self, index):
        return Qt.ItemIsEnabled | Qt.ItemIsSelectable


def fracht_text(zeilen, je_abruf=False):
    """Fracht einer Stufe für die Spalte Fracht (Patrick 17.11.2026, F3): '115,00 € · 1 × EUR (Palette) ·
    0,58 €/Stk. · Berechnet' (zuletzt der Vertrauensstatus, C-2026-004 P2); leer ohne berechnete Fracht (manuell:
    Betrag des Angebots)."""
    info = next((z.get("fracht_info") for z in zeilen if z.get("fracht_info")), None)
    if not info or info.get("betrag") is None:
        return ""
    teile = [f"{_z(info['betrag'])} €" + (" je Abruf" if je_abruf else "")]
    if info.get("ladung"):
        teile.append(info["ladung"] + (f" ({info['versand']})" if info.get("versand") else ""))
    menge = sum(z.get("menge") or 0 for z in zeilen if z.get("einheit") != "Satz")
    if menge and info["betrag"]:
        teile.append(f"{_z(info['betrag'] / menge)} €/Stk.")
    if info.get("status"):          # Vertrauensstatus (C-2026-004 P2)
        teile.append(info["status"]["status"])
    return " · ".join(teile)


def mengen_text(mz, positionen):
    """Kurztext der Mengen einer Stufe: 'Satz Rahmen 4 · Pos. 10 24 Stk.'."""
    saetze = {staffeln.txt(p.get("satz")) for p in positionen if staffeln.txt(p.get("satz"))}
    teile = []
    for z in sorted(mz, key=lambda z: staffeln.txt(z.get("schluessel"))):
        schl = staffeln.txt(z.get("schluessel"))
        if schl and isinstance(z.get("menge"), (int, float)):
            teile.append(f"Satz {schl}: {_z(z['menge'], 0)}" if schl in saetze else f"Pos. {schl}: {_z(z['menge'], 0)} Stk.")
    return " · ".join(teile)


def eigene_werte(st):
    """Kurztext der Werte, die eine Stufe abweichend vom Angebot hat."""
    teile = []
    for f in staffeln.EINSTELLUNG_FELDER:
        w = st.get(f.name)
        if f.name in ("bezeichnung", "bemerkung", "mat_art") or w in (None, ""):
            continue
        if f.name == "meterpreise":
            n = len(staffeln.meterpreise(st))
            if n:
                teile.append(f"€/m für {n} Abmessung{'en' if n > 1 else ''}")
            continue
        titel = f.titel.split(" [")[0]
        if f.name == "mat_zuschlag":
            teile.append(f"{titel} {_z(w)} {'€/Einheit' if st.get('mat_art') == EURO else '%'}")
        elif f.art in ("zahl", "ganz"):
            einheit = f.titel.split("[")[1].rstrip("]") if "[" in f.titel else ""
            teile.append(f"{titel} {_z(w, f.stellen if f.art == 'zahl' else 0)} {einheit}".strip())
        else:
            teile.append(f"{titel}: {w}")
    # C-2026-005 P3: eigene Angebotsdaten der Stufe (JSON)
    from .staffel_angebotsdaten import KOPF_FELD, wert_text
    for name, w in staffeln.kopf_werte(st).items():
        f = KOPF_FELD.get(name)
        if f is not None and name not in ("kunde_ansprech_uid", "liefer_uid", "fracht_sendung"):
            teile.append(f"{f.titel.split(' [')[0]}: {wert_text(f, w)}")
    aus = staffeln.kopf_werte(st).get(staffeln.ZUSATZ_AUS)
    if aus:
        teile.append(f"ohne {len(aus)} allgemeine Zusatzarbeit{'en' if len(aus) > 1 else ''}")
    zp = staffeln.zusatz_preise(st)
    if zp:          # Zusatzarbeiten je Staffel (16.12.2026)
        teile.append(f"Zusatzarbeiten: {', '.join(sorted(zp))}")
    gp = staffeln.gewinde_preise(st)
    if gp:          # Gewinde je Stufe (Paket H, 24.12.2026)
        teile.append(f"Gewinde: {', '.join(sorted(gp))}")
    if staffeln.zusatz_global_stufe(st):
        teile.append("allgemeine Zusatzarbeiten mit eigener Menge/Preis")
    return ", ".join(teile)


TIPPS = {
    "menge": "Kalkulationsmenge der Stufe (Mindestmenge), in Sätzen bzw. Stück",
    "bis": "Höchstmenge; leer = bis zur nächsten Stufe desselben Satzes bzw. derselben Position",
    "mat_zuschlag": "Zuschlag auf die Materialkosten nach Verlust; leer = 'Zuschlag Material' der Einstellungen. "
                    "Ersetzt den Zuschlag Material des Angebots für diese Stufe.",
    "mat_art": "% = Prozent auf die Materialkosten nach Verlust, €/Einheit = fester Betrag je Satz bzw. Stück",
    "gewinn": "Gewinn in % auf die Selbstkosten; leer = Gewinn des Angebots",
    "verlust": "Materialverlust / Ausschuss in % auf die Material-Grundkosten (zusätzlich zum echten Verschnitt "
               "der Stangen, der schon in den Grundkosten steckt)",
    "mat_grundpreis": "Fester Material-Grundpreis je Satz bzw. Stück statt der gerechneten Stangenkosten",
    "zuschlag_fertigung": "Gemeinkosten in % auf Fertigung und Rüsten (nicht auf Material); leer = Einstellungen",
    "ruesten": "umlegen = Rüstkosten im Stückpreis; separat = einmalige Position, nicht im Stückpreis",
    "arbeitsgang_min": "Zeit des zusätzlichen Arbeitsgangs je Satz bzw. Stück, mit dem Stundensatz bewertet",
    "arbeitsgang_satz": "Stundensatz des zusätzlichen Arbeitsgangs; leer = Maschinenstundensatz",
    "arbeitsgang_eur": "Fester Betrag des zusätzlichen Arbeitsgangs je Satz bzw. Stück",
    "neben_einheit": "Verpackung und Nebenkosten je Satz bzw. Stück (in den Selbstkosten, mit Gewinn)",
    "neben_pauschal": "Nebenkosten pauschal für die ganze Stufe (in den Selbstkosten, mit Gewinn)",
    "rabatt": "ja = negative Materialzuschläge und Gewinne sind erlaubt (Rabatt)",
}


TIPPS.update({
    "bezeichnung": "Freier Name der Stufe, z. B. „Rahmenauftrag 2027“",
    "zuschlag_fremdleistung": "Zuschlag auf Zusatzarbeiten als Fremdleistung; leer = Wert des Angebots",
    "ruesten_abmessung": "Rüstzeit je Abmessung in der Stufe; leer = Wert des Angebots",
    "pauschale_abmessung": "Pauschale je Abmessung in der Stufe; leer = Wert des Angebots",
    "programmierung_zeit": "Programmierzeit je Position mit Stückzahl × Stundensatz Programmierung; leer = Wert des "
                           "Angebots",
    "programmierung_kontur": "Programmierzeit je Innenkontur, zur Zeit je Position; leer = Wert des Angebots",
    "programmierung_teil": "Betrag je Position verschickter Angebote vor 0.8.22; zählt nur ohne Programmierzeit",
    "angebotsaufschlag": "Angebotsaufschlag einmal je Stufe; leer = Wert des Angebots",
    "handling_beistellung": "Handling Kundenmaterial je m; leer = Wert des Angebots",
    "fracht": "Fester Frachtbetrag für die ganze Stufe; leer = Fracht wie im Angebot (berechnet für die Mengen der Stufe)",
    "skonto": "Skonto der Stufe in %; leer = Skonto des Angebots",
    "laenge_auto": "ja = für diese Stufe die empfohlene Lieferlänge je Profil wählen (z. B. 12 m erst bei großen "
                   "Mengen), auch gegen eine von Hand gewählte Länge; leer = Lieferlängen wie im Angebot (mit "
                   "der Einstellung 'empfohlene Lieferlänge automatisch wählen' dort ebenfalls je Menge nach "
                   "Gesamtkosten)",
})


def _feld_text(f, w):
    if w is None or w == "":
        return ""
    if f.art in ("zahl", "ganz"):
        return _z(w, None if f.art == "zahl" else 0)
    return str(w)


class StufeDialog(QDialog):
    """Fenster einer Stufe, aufgebaut und bedient wie ein eigenes Angebot (Patrick 24.11.2026): oben der Kopf der
    Stufe mit dem Stand, darunter die Reiter des Angebots – Positionen (Mengen je Satz bzw. Position, Häkchen = in
    dieser Stufe, neue Stufe: alle angehakt, dazu der Preis der Stufe), Kalkulation (Kalkulation, Zeiten &
    Arbeitskosten), Schnittplan (Stangen), Einstellungen (wie im Angebotskopf, leer = Wert des Angebots grau;
    Erweitert, Materialpreise, Wirksame Werte) und Übersicht – unten die Summenzeile. „Speichern und rechnen“
    speichert und rechnet die Stufe sofort neu, ohne das Fenster zu schließen. Die ganze Stufe wird als ein
    Auftrag gerechnet."""

    def __init__(self, seite, stufe, neu=False):
        super().__init__(seite)
        self.s, self.stufe = seite, dict(stufe)
        a = seite.s
        self.setWindowTitle(f"Stufe {seite.nummer(stufe)} bearbeiten")
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint)
        # Reiter wie im Angebot (Patrick 24.11.2026: „so wie ein eigenes Angebot bedient und aufgebaut“): Positionen,
        # Kalkulation, Schnittplan, Einstellungen, Übersicht
        self.reiter = QTabWidget()
        einst_seite = QWidget()
        lay = QVBoxLayout(einst_seite)
        lay.addWidget(hilfe.Hinweis("Einstellungen der Stufe wie im Kopf des Angebots. Leere Felder (grau) nehmen den "
                                    "Wert des Angebots. Gleiche Mengen und Werte wie im Angebot ergeben dessen Preise."))
        # C-2026-005 P2: Herkunft der Werte, Übernehmen mit Vorschau, Zurücksetzen
        self.herkunft_text = QLabel()
        self.herkunft_text.setWordWrap(True)
        self.herkunft_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        knopf_zeile = QHBoxLayout()
        knopf_zeile.addWidget(self.herkunft_text, 1)
        self.uebernahme_knopf = QPushButton("Werte aus Hauptangebot übernehmen …")
        self.uebernahme_knopf.setToolTip("Vorschau: je Feld Wert der Stufe und Wert des Hauptangebots; angehakte Felder "
                                         "folgen danach wieder dem Hauptangebot. Eigene Werte sind nie vorgehakt.")
        self.uebernahme_knopf.clicked.connect(self.werte_uebernehmen)
        self.zurueck_knopf = QPushButton("Auf Hauptangebot zurücksetzen")
        self.zurueck_knopf.setToolTip("Alle eigenen Werte der Stufe löschen: alle Felder wie im Hauptangebot "
                                      "(mit Rückfrage, Rückgängig möglich)")
        self.zurueck_knopf.clicked.connect(self.zuruecksetzen)
        knopf_zeile.addWidget(self.uebernahme_knopf)
        knopf_zeile.addWidget(self.zurueck_knopf)
        lay.addLayout(knopf_zeile)
        self.felder = {}
        # Stand der Stufe beim Öffnen (Sperre für Übernehmen/Zurücksetzen, C-2026-005 P2)
        self.version = seite.s.db.version("staffel_stufen", self.stufe["id"]) if self.stufe.get("id") else None
        form = QGridLayout()
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(4)
        haupt = ("bezeichnung",) + staffeln.HAUPT
        for i, name in enumerate(haupt):
            self._feld(form, i // 2, 2 * (i % 2), name)
        lay.addLayout(form)
        er = QWidget()
        eg = QGridLayout(er)
        eg.setContentsMargins(16, 0, 0, 0)
        eg.setHorizontalSpacing(8)
        eg.setVerticalSpacing(4)
        erweitert = [f.name for f in staffeln.EINSTELLUNG_FELDER if f.name not in haupt + ("meterpreise",)]
        for i, name in enumerate(erweitert):
            self._feld(eg, i // 2, 2 * (i % 2), name)
        from .angebot_oben import Aufklapper
        self.erweitert = Aufklapper("Erweitert: Materialzuschlag, Verlust, Grundpreis, Gemeinkosten, Rüsten separat, "
                                    "Arbeitsgang, Nebenkosten, Rabatt, Lieferlänge", er,
                                    offen=any(not ohne_wert(stufe.get(n)) for n in erweitert))
        lay.addWidget(self.erweitert)
        # Materialpreis je Abmessung
        self.abm = staffeln.abmessungen(a.positionen)
        angebot_m = {}
        for p, mp in zip(a.positionen, getattr(a.pos_modell, "meterpreise", []) or []):
            if mp and mp[1] is not None:
                angebot_m.setdefault(staffeln.abmessung(p), mp[1])
        eigene = staffeln.meterpreise(stufe)
        self.preise = QTableWidget(len(self.abm), 3)
        self.preise.setHorizontalHeaderLabels(["Abmessung (Positionen)", "€/m im Angebot", "€/m in der Stufe"])
        for r, (abm, pos) in enumerate(self.abm):
            t = QTableWidgetItem(f"{abm} (Pos. {', '.join(pos)})")
            t.setFlags(Qt.ItemIsEnabled)
            w = QTableWidgetItem(_z(angebot_m.get(abm)))
            w.setFlags(Qt.ItemIsEnabled)
            w.setForeground(QBrush(GRAU))
            e = QTableWidgetItem(_z(eigene.get(abm)) if abm in eigene else "")
            for it in (w, e):
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.preise.setItem(r, 0, t)
            self.preise.setItem(r, 1, w)
            self.preise.setItem(r, 2, e)
        self._tabelle_einrichten(self.preise)
        lay.addStretch(1)
        preis_seite = QWidget()
        pl = QVBoxLayout(preis_seite)
        if ek_anzeige.sichtbar(getattr(a, "db", None)):
            pl.addWidget(QLabel("<b>Materialpreis je Abmessung</b> (leer = Preis des Angebots)"))
            pl.addWidget(self.preise, 1)
        else:                               # Meterpreise sind Einkaufspreise (M2.1 E, 27.12.2026)
            hinweis = QLabel(ek_anzeige.EK_GRUND)
            hinweis.setWordWrap(True)
            pl.addWidget(hinweis)
            pl.addWidget(self.preise, 1)
            self.preise.hide()
            pl.addStretch(1)
        # Zusatzarbeiten je Staffel (Patrick 16.12.2026): Preis, Kosten, Fixanteil, Mindestbetrag in dieser Stufe
        from .staffel_zusatz import ZusatzPreiseSeite, arbeiten
        _k, _pos, _st, _kk, _tab, _e = seite._args()
        self.zusatz_seite = ZusatzPreiseSeite(arbeiten(_k, _pos, _kk, _tab), self.stufe)
        # Mengen je Satz bzw. Position
        self.auswahl = staffeln.auswahl(a.positionen)
        da = {staffeln.txt(z.get("schluessel")): z for z in a.stufen if z.get("stufe_id") == stufe.get("id")}
        self.mengen = QTableWidget(len(self.auswahl), 9)
        self.mengen.setHorizontalHeaderLabels(["Satz bzw. Position", "Menge im\nAngebot", "Menge ab", "Menge bis",
                                               "Zukauf-EK\n[€/Einheit]", "Preis von Hand\n[€/Einheit]",
                                               "Grund\n(Preis von Hand)", "Preis je\nEinheit [€]", "Gesamt [€]"])
        self.mengen.horizontalHeader().setMinimumHeight(40)
        for c, tipp in ((4, "Einstand der Zukaufteile je Satz bzw. Stück in dieser Stufe (leer = Preis des Angebots). "
                            "Zukaufteile bekommen nur ihren Aufschlag, keinen Gewinn."),
                        (5, "Stückpreis von Hand (leer = berechnet). Wer, wann und der berechnete Preis werden "
                            "gespeichert; unter der Mindestmarge erscheint eine Warnung."),
                        (6, "Pflicht bei einem Preis von Hand, z. B. „Zielpreis Kunde“.")):
            self.mengen.horizontalHeaderItem(c).setToolTip(tipp)
        for r, (schl, text, menge) in enumerate(self.auswahl):
            z = da.get(schl) or {}
            t = QTableWidgetItem(text)
            t.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            t.setCheckState(Qt.Checked if neu or schl in da else Qt.Unchecked)
            t.setToolTip("Häkchen = Satz bzw. Position gehört zu dieser Stufe")
            m = QTableWidgetItem(_z(menge, 0))
            m.setFlags(Qt.ItemIsEnabled)
            m.setForeground(QBrush(GRAU))
            ab = QTableWidgetItem(_z(z.get("menge"), 0))
            bis = QTableWidgetItem(_z(z.get("bis"), 0))
            zk = QTableWidgetItem(_z(z.get("zukauf_ek")))
            ph = QTableWidgetItem(_z(z.get("preis_hand")))
            if z.get("preis_hand") is not None:
                ph.setToolTip(f"Gesetzt von {z.get('preis_hand_von') or '?'} am {_zeit(z.get('preis_hand_am'))}, "
                              f"berechnet waren {_z(z.get('preis_hand_alt'))} €")
            grund = QTableWidgetItem(z.get("preis_hand_grund") or "")
            for it in (m, ab, bis, zk, ph):
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            for c, it in enumerate((t, m, ab, bis, zk, ph, grund)):
                self.mengen.setItem(r, c, it)
            for c in (7, 8):                 # Preis der Stufe aus dem letzten Mengenlauf (nur Anzeige)
                it = QTableWidgetItem("")
                it.setFlags(Qt.ItemIsEnabled)
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.mengen.setItem(r, c, it)
        self._tabelle_einrichten(self.mengen)
        self.mengen.itemChanged.connect(self._menge_geaendert)
        pos_seite = QWidget()
        pos_lay = QVBoxLayout(pos_seite)
        pos_lay.addWidget(hilfe.Hinweis("Die Stufe wird wie ein eigenes Angebot gerechnet: alle angehakten Sätze und "
                                        "Positionen mit ihrer Menge zusammen optimiert und kalkuliert."))
        zeile = QHBoxLayout()
        zeile.addWidget(QLabel("<b>Positionen und Mengen</b> in Sätzen bzw. Stück (Häkchen = in dieser Stufe)"), 1)
        for text, an in (("Alle", True), ("Keine", False)):
            b = QPushButton(text)
            b.setToolTip("Alle Sätze und Positionen an- bzw. abhaken")
            b.clicked.connect(lambda _=False, a=an: self.alle_haken(a))
            zeile.addWidget(b)
        for text, faktor in (("Mengen des Angebots", 1), ("× 2", 2), ("× 5", 5), ("× 10", 10)):
            b = QPushButton(text)
            b.setToolTip("Menge ab = Menge im Angebot × Faktor für alle Sätze und Positionen")
            b.clicked.connect(lambda _=False, f=faktor: self.mengen_aus_angebot(f))
            zeile.addWidget(b)
        pos_lay.addLayout(zeile)
        pos_lay.addWidget(self.mengen, 1)
        self.mengen_fehler = QLabel()       # U-09: Fehler der Mengen sofort, nicht erst beim Speichern
        self.mengen_fehler.setWordWrap(True)
        self.mengen_fehler.setObjectName("mengen_fehler")
        pos_lay.addWidget(self.mengen_fehler)
        self.ergebnis = e = StufeErgebnis(seite, stufe)
        self.uebersicht = UebersichtTabelle()
        ue_seite = QWidget()
        ul = QVBoxLayout(ue_seite)
        ul.addWidget(QLabel("<b>Übersicht der Stufe</b> je Satz bzw. Position: Herstellkosten = Material + Maschine + "
                            "Personal + Zusatz + Gemeinkosten; Gegenprobe gegen die Angebotskalkulation"))
        ul.addWidget(self.uebersicht, 1)
        # C-2026-005 P3: Angebotsdaten der Stufe als Einzelangebot (JSON staffel_stufen.kopf)
        from .staffel_angebotsdaten import AngebotsdatenSeite
        self.daten_seite = AngebotsdatenSeite(a.k, a.kopf, self.stufe)
        self.daten_seite.fracht_knopf.clicked.connect(self.fracht_berechnen)
        # U-07 (C-2026-010): alle Kalkulationswerte an einem Ort – die Gruppe Kalkulation der Angebotsdaten (Maschine,
        # Stangenlänge, Aufschläge …) steht im Reiter Einstellungen; gespeichert wird sie weiter mit den Angebotsdaten
        kalk_box = self.daten_seite.boxen["Kalkulation"]
        kalk_box.setTitle("Kalkulation wie im Angebotskopf (Maschine, Stangenlänge, Aufschläge, Rüsten in €, Optionen)")
        lay.insertWidget(lay.count() - 1, kalk_box)         # vor dem Abstand am Ende
        self.reiter.addTab(self.daten_seite, "Angebotsdaten")
        self.reiter.addTab(pos_seite, "Positionen")
        self.gruppen = {}
        for titel, seiten in (("Kalkulation", ((e.kalk_seite, "Kalkulation"), (e.zeiten_seite, "Zeiten & Arbeitskosten"))),
                              ("Schnittplan", ((e.stangen, "Stangen"),)),
                              ("Einstellungen", ((einst_seite, "Einstellungen"), (preis_seite, "Materialpreise"),
                                                 (self.zusatz_seite, "Zusatzarbeiten"),
                                                 (e.werte_seite, "Wirksame Werte")))):
            g = QTabWidget()
            g.setDocumentMode(True)
            for w, t in seiten:
                g.addTab(w, t)
            self.gruppen[titel] = g
            self.reiter.addTab(g, titel)
        self.reiter.addTab(ue_seite, "Übersicht")
        self.reiter.setCurrentWidget(pos_seite)
        # Kopf der Stufe (wie der Angebotskopf) und Summenzeile unten (wie im Angebot)
        self.kopf = QLabel()
        self.kopf.setWordWrap(True)
        self.kopf.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.summenzeile = QLabel()
        self.summenzeile.setObjectName("summenzeile")
        self.summenzeile.setWordWrap(True)
        self.summenzeile.setTextInteractionFlags(Qt.TextSelectableByMouse)
        # U-08 (C-2026-010): drei Knöpfe mit eindeutigem Text statt OK/Übernehmen
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Speichern und schließen")
        knoepfe.button(QDialogButtonBox.Ok).setToolTip(
            "Eingaben speichern und das Fenster schließen; veraltete Stufen rechnet das Programm danach selbst neu")
        knoepfe.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        knoepfe.button(QDialogButtonBox.Cancel).setToolTip("Fenster schließen, nichts speichern")
        self.rechnen_knopf = knoepfe.addButton("Speichern und rechnen", QDialogButtonBox.ApplyRole)
        self.rechnen_knopf.setToolTip("Eingaben speichern und die Stufe sofort neu rechnen – das Fenster bleibt offen, "
                                      "Kalkulation, Schnittplan und Übersicht zeigen danach den neuen Stand")
        self.knoepfe = knoepfe
        self.rechnen_knopf.clicked.connect(self.uebernehmen)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        unten = QHBoxLayout()
        unten.addWidget(self.summenzeile, 1)
        unten.addWidget(knoepfe)
        aussen = QVBoxLayout(self)
        # C-2026-005 P6-B (E8): mit Einzelangebot wird dort bearbeitet; die Stufe bleibt zum Ansehen
        from . import staffel_einzelangebot as se
        e = se.aktuelles(a.db, a.id, self.stufe["id"]) if self.stufe.get("id") and getattr(a, "id", None) else None
        self.gesperrt = None
        if e:
            self.gesperrt = (f"Einzelangebot {e['nummer']} erstellt – Änderungen dort. Neuen Stand des "
                             "Hauptangebots übernehmen: „Neue Fassung aus Stufe“.")
            sperre = QLabel(f"<b>{self.gesperrt}</b>")
            sperre.setWordWrap(True)
            sperre.setObjectName("stufe_gesperrt")
            aussen.addWidget(sperre)
            for w in (self.daten_seite, einst_seite, preis_seite, pos_seite, self.rechnen_knopf, kalk_box):
                w.setEnabled(False)
        aussen.addWidget(self.kopf)
        aussen.addWidget(self.reiter, 1)
        aussen.addLayout(unten)
        self.anzeigen()
        self.mengen_pruefen()
        self.resize(1200, 800)

    def reiter_titel(self):
        """Haupt- und Unterreiter wie im Angebot: ["Positionen", "Kalkulation › Kalkulation", …]."""
        out = []
        for i in range(self.reiter.count()):
            w, t = self.reiter.widget(i), self.reiter.tabText(i)
            if isinstance(w, QTabWidget) and w in self.gruppen.values():
                out += [f"{t} › {w.tabText(j)}" for j in range(w.count())]
            else:
                out.append(t)
        return out

    def zeigen(self, w):
        """Reiter (auch Unterreiter) mit dem Widget w nach vorne holen."""
        for g in self.gruppen.values():
            if g.indexOf(w) >= 0:
                g.setCurrentWidget(w)
                self.reiter.setCurrentWidget(g)
                return
        self.reiter.setCurrentWidget(w)

    def herkunft_zeigen(self):
        """Herkunft der Werte (C-2026-005 P2): eigene Felder fett, Zahl der eigenen Werte, Hinweis auf geänderte
        Werte des Hauptangebots (gekoppelte Felder rechnen schon mit dem neuen Wert)."""
        kopf = self.s.s.kopf
        h = staffeln.herkunft(kopf, self.stufe)
        eigen = [n for n, (art, _, _) in h.items() if art == staffeln.INDIVIDUELL]
        for name, w in self.felder.items():
            lab = getattr(w, "_beschriftung", None)
            if lab is not None:
                f = lab.font()
                f.setBold(name in eigen)
                lab.setFont(f)
                art = h.get(name, (staffeln.WIE_HAUPT,))[0] if name in staffeln.SPALTEN_EIGEN else None
                lab.setToolTip(((TIPPS.get(name) or "") + (f"\nHerkunft: {art}" if art else "")).strip())
        geaendert = staffeln.hauptangebot_geaendert(kopf, self.stufe)
        text = (f"<b>{len(eigen)} eigene Werte</b> (fett), alle übrigen wie Hauptangebot." if eigen else
                "Alle Werte wie Hauptangebot.")
        if geaendert:
            namen = {f.name: f.titel for f in angebot_felder()}
            liste = ", ".join(namen.get(n, n) for n, _, _ in geaendert[:4]) + (" …" if len(geaendert) > 4 else "")
            text += (f" <span style='color:{stil.umsetzen(stil.ROT)}'>Hauptangebot seit der letzten Übernahme geändert: "
                     f"{liste}</span> (die Stufe rechnet schon damit; bestätigen über „Werte übernehmen …“).")
        self.herkunft_text.setText(text)
        self.zurueck_knopf.setEnabled(bool(eigen))

    def werte_uebernehmen(self):
        """„Werte aus Hauptangebot übernehmen …“ mit Vorschau (C-2026-005 P2)."""
        kopf = self.s.s.kopf
        zeilen = staffeln.uebernahme_vorschau(kopf, self.stufe)
        if not zeilen:
            self.s.s.db.staffel_stufe_vorlage_setzen(self.stufe["id"], staffeln.vorlage_text(kopf))
            self._neu_lesen()
            QMessageBox.information(self, self.windowTitle(), "Die Stufe hat keine abweichenden Werte, und das "
                                    "Hauptangebot hat sich nicht geändert.")
            return False
        d = UebernahmeDialog(self, zeilen)
        if d.exec() != QDialog.Accepted:
            return False
        return self._koppeln(d.gewaehlt())

    def zuruecksetzen(self):
        """Alle eigenen Werte der Stufe löschen (Rückfrage)."""
        if not self.s.s.f.stumm and QMessageBox.question(
                self, self.windowTitle(), "Alle eigenen Werte dieser Stufe löschen? Danach gelten überall die Werte "
                "des Hauptangebots (Mengen und Materialpreise bleiben).") != QMessageBox.Yes:
            return False
        return self._koppeln(None)

    def _alle_felder(self):
        """Eingaben der Reiter Einstellungen ("e") und Angebotsdaten ("d", P3) als {(Reiter, Feld): Widget}. Getrennt
        nach Reiter, weil rabatt und bemerkung in beiden vorkommen (Spalte „Rabatt erlaubt“/Notiz der Stufe bzw.
        Rabatt %/Angebotsbemerkung im JSON; Codex-Befund #832)."""
        out = {("e", n): w for n, w in self.felder.items()}
        ds = getattr(self, "daten_seite", None)
        if ds is not None:
            out.update({("d", n): w for n, w in ds.felder.items()})
        return out

    def _eingaben(self):
        """Aktuelle (auch noch nicht gespeicherte) Eingaben: {(Reiter, Feld): Text bzw. Auswahl}."""
        return {n: (w.currentIndex() if isinstance(w, QComboBox) else w.text()) for n, w in self._alle_felder().items()}

    def _eingaben_setzen(self, werte):
        felder = self._alle_felder()
        for n, v in werte.items():
            w = felder.get(n)
            if isinstance(w, QComboBox):
                w.setCurrentIndex(v)
            elif w is not None:
                w.setText(v)

    @staticmethod
    def _wird_gekoppelt(schluessel, felder):
        """Gehört die Eingabe (Reiter, Feld) zu den gekoppelten Feldern? Im Reiter Einstellungen nur die Spalten der
        Stufe (rabatt/bemerkung dort sind Spalten ohne Kopplung; gleichnamige Felder meinen das JSON)."""
        reiter, n = schluessel
        return n in felder and (reiter == "d" or n in staffeln.SPALTEN_EIGEN)

    def _koppeln(self, felder):
        """Felder wieder an das Hauptangebot koppeln (None = alle). Mit der Version beim Öffnen bzw. letzten Lesen:
        hat ein anderer Platz die Stufe inzwischen geändert, Meldung und nichts geändert. Noch nicht gespeicherte
        Eingaben in den übrigen Feldern bleiben stehen (Codex-Befund #827)."""
        offen = {} if felder is None else {n: v for n, v in self._eingaben().items()
                                         if not self._wird_gekoppelt(n, felder)}
        try:
            self.s.s.db.staffel_stufe_zuruecksetzen(self.stufe["id"], felder, staffeln.vorlage_text(self.s.s.kopf),
                                                    version=self.version)
        except Exception as e:      # noqa: BLE001 – Konflikt oder Datenbankfehler: melden, nichts halb geändert
            QMessageBox.warning(self, self.windowTitle(), fehler_text(e))
            return False
        self.s.s.verlauf.merken()
        self._neu_lesen()
        self._eingaben_setzen(offen)
        self.herkunft_zeigen()
        if self.s.anzahl_veraltet():
            self.s.rechnen(alle=False)
        self.ergebnis.neu_laden(self.stufe)
        self.anzeigen()
        return True

    def _neu_lesen(self):
        """Stufe aus der Datenbank neu lesen und die Felder füllen (nach Übernehmen/Zurücksetzen)."""
        self.s.s.neu_laden()
        neu = next((x for x in self.s.modell.daten if x.get("id") == self.stufe.get("id")), None)
        if neu is not None:
            self.stufe = dict(neu)
        self.daten_seite.setzen(self.stufe)
        self.zusatz_seite.setzen(self.stufe)
        self.version = self.s.s.db.version("staffel_stufen", self.stufe["id"])
        for name, w in self.felder.items():
            if isinstance(w, QComboBox):
                i = w.findData(self.stufe.get(name)) if self.stufe.get(name) else 0
                w.setCurrentIndex(max(i, 0))
            else:
                w.setText(_feld_text(staffeln.EINSTELLUNG_FELD[name], self.stufe.get(name)))
        self.herkunft_zeigen()

    def anzeigen(self):
        """Kopf, Preisspalten der Positionen, Übersicht und Summenzeile aus dem letzten Mengenlauf der Stufe."""
        self.herkunft_zeigen()
        e = self.ergebnis
        e.werte_setzen(self)
        name = self.stufe.get("bezeichnung") or ""
        self.kopf.setText(f"<span style='font-size:13pt'><b>Stufe {self.s.nummer(self.stufe)}</b>"
                          f"{' · ' + name if name else ''}</span> · {e.stand.text()}")
        je = {staffeln.txt(z.get("schluessel")): z for z in e.zeilen}
        for r, (schl, _, _) in enumerate(self.auswahl):
            z = je.get(schl) or {}
            pe, pg = z.get("preis_einheit"), z.get("preis_gesamt")
            self.mengen.item(r, 7).setText(_z(pe) if isinstance(pe, (int, float)) else "")
            self.mengen.item(r, 8).setText(_z(pg) if isinstance(pg, (int, float)) else "")
        self.uebersicht.setzen(e.zeilen)
        werte = [staffeln.uebersicht(z) for z in e.zeilen]
        werte = [u for u in werte if u]
        if not werte:
            self.summenzeile.setText("")
            return
        summe = {k: sum(u[k] or 0 for u in werte) for k in ("herstell", "material", "gewinn", "netto")}
        marge = [u["marge"] for u in werte if isinstance(u.get("marge"), (int, float))]
        proben = {u["gegenprobe"] for u in werte if u.get("gegenprobe")}
        teile = [f"Material {_z(summe['material'])} €", f"Herstellkosten {_z(summe['herstell'])} €",
                 f"Gewinn {_z(summe['gewinn'])} €", f"<b>Netto gesamt {_z(summe['netto'])} €</b>"]
        if len(werte) == 1 and len(marge) == 1:
            teile.append(f"Marge {_pct(marge[0])}")
        # C-2026-005 P4 (E6): allgemeine Zusatzarbeiten stehen im Einzelangebot als eigene Zeilen
        z, zs = staffeln.stufe_zusatz_zeilen(self.s.s.kopf, self.stufe, summe["netto"])
        if z:
            teile.append(f"Einzelangebot zzgl. {len(z)} allgemeine Zusatzarbeit{'en' if len(z) > 1 else ''} "
                         f"{_z(zs)} € = <b>{_z(summe['netto'] + zs)} €</b>")
        if proben:
            teile.append(" · ".join(sorted(proben)))
        self.summenzeile.setText(" · ".join(teile))

    def speichern(self):
        """Alle Eingaben der Stufe speichern (Angebotsdaten, Einstellungen, Materialpreise, Mengen) in einer
        Transaktion mit Sperre: hat ein anderer Platz die Stufe seit dem Öffnen geändert, Meldung, nichts gespeichert."""
        if getattr(self, "gesperrt", None):     # Einzelangebot erstellt (E8): nichts speichern
            return True
        try:
            daten = self.daten_seite.werte()
            daten[staffeln.ZUSATZ_PREISE] = self.zusatz_seite.werte() or None
            daten[staffeln.GEWINDE_PREISE] = self.zusatz_seite.werte_gewinde() or None
            werte, preise, mengen = self.werte()
        except ValueError as e:
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return False
        bisher = staffeln.kopf_werte(self.stufe)
        geaendert = {n: w for n, w in daten.items() if not staffeln._gleich(w, bisher.get(n))}
        try:
            # C-2026-008 (C8-08): Angebotsdaten, Einstellungen, Materialpreise und Mengen in EINER Transaktion mit
            # Versionsprüfung – nie ein Mischstand aus zwei Plätzen
            self.version = self.s.stufe_speichern(self.stufe["id"], werte, preise, mengen, kopf=geaendert or None,
                                                  version=self.version)
        except AenderungsKonflikt:
            QMessageBox.warning(self, self.windowTitle(), "Die Stufe wurde inzwischen an einem anderen Platz "
                                "geändert. Bitte das Fenster schließen und die Stufe neu öffnen; es wurde nichts "
                                "gespeichert.")
            return False
        return True

    def fracht_berechnen(self):
        """„Fracht der Stufe berechnen“ (C-2026-005 P5): Eingaben speichern, dann Zone, Tarif und Tarifkopie für Ziel
        und Menge der Stufe festhalten (Frachtart danach „berechnet“) und die Stufe neu rechnen."""
        if not self.speichern():
            return False
        self._neu_lesen()
        a, db = self.s.s, self.s.s.db
        kopf, positionen, stufen, k, tab, _ = self.s._args()
        mz = [z for z in staffeln.gueltige(stufen) if z.get("stufe_id") == self.stufe["id"]]
        if not mz:
            QMessageBox.warning(self, self.windowTitle(), "Die Stufe hat keine Menge: bitte zuerst Mengen eintragen.")
            return False
        d = staffeln.stufe_fracht_berechnen(db.fracht_daten(), kopf, positionen, self.stufe, mz, k, tab,
                                            db.kunde(kopf.get("kundennr")), db.fracht_einst())
        neu = {"fracht_sendung": d}
        if fracht_angebot.modus(staffeln.stufe_kopf(kopf, self.stufe)) != fracht_angebot.BERECHNET:
            neu["fracht_modus"] = fracht_angebot.BERECHNET      # sonst gilt schon „berechnet“ (wie Hauptangebot)
        try:
            db.staffel_stufe_kopf_setzen(self.stufe["id"], neu, version=self.version)
        except Exception as e:      # noqa: BLE001 – Konflikt oder Datenbankfehler: melden, nichts geändert
            QMessageBox.warning(self, self.windowTitle(), fehler_text(e))
            return False
        a.verlauf.merken()
        self._neu_lesen()
        if self.s.anzahl_veraltet():
            self.s.rechnen(alle=False)
        self.ergebnis.neu_laden(self.stufe)
        self.anzeigen()
        if d.get("fehler"):
            a.f.meldung("Fracht der Stufe nicht berechnet: " + d["fehler"], fehler=True)
        else:
            a.f.meldung(f"Fracht der Stufe berechnet: {d.get('text')}.")
        return True

    def uebernehmen(self):
        """Wie im Angebot: Eingaben übernehmen und die Stufe sofort neu rechnen, das Fenster bleibt offen."""
        if not self.speichern():
            return False
        if self.s.anzahl_veraltet():
            self.s.rechnen(alle=False)
        neu = next((x for x in self.s.modell.daten if x.get("id") == self.stufe.get("id")), None)
        if neu is not None:
            self.stufe = dict(neu)
        self.daten_seite.setzen(self.stufe)
        self.ergebnis.neu_laden(self.stufe)
        self.anzeigen()
        return True

    @staticmethod
    def _tabelle_einrichten(t):
        t.verticalHeader().setVisible(False)
        t.verticalHeader().setDefaultSectionSize(22)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, t.columnCount()):
            t.setColumnWidth(c, 110)

    def vorgabe(self, name):
        """Grauer Text eines leeren Felds: der Wert des Angebots."""
        a = self.s.s
        e, kopf = a.einst, a.kopf
        if name in ("gewinn", "zuschlag_fremdleistung", "zuschlag_fertigung", "mat_zuschlag"):
            quelle = {"mat_zuschlag": "zuschlag_material"}.get(name, name)
            return f"{_z(100 * (e.get(quelle) or 0), 1)} % (Angebot)"
        if name in ("ruesten_abmessung", "pauschale_abmessung", "programmierung_zeit", "programmierung_kontur", "programmierung_teil", "angebotsaufschlag",
                    "handling_beistellung"):
            f = staffeln.EINSTELLUNG_FELD[name]
            return f"{_z(e.get(name) or 0, f.stellen)} (Angebot)"
        if name == "fracht":
            return (f"{_z(fracht_angebot.wirksam(kopf))} (Angebot)" if fracht_angebot.modus(kopf) != fracht_angebot.BERECHNET
                    else "berechnet für die Mengen der Stufe")
        if name == "skonto":
            return f"{_z(kopf.get('skonto') or 0, 1)} % (Angebot)"
        if name == "mat_art":
            return PROZENT
        if name == "ruesten":
            return UMLEGEN
        if name == "arbeitsgang_satz":
            return "Maschine"
        return ""

    def _feld(self, raster, r, c, name):
        f = staffeln.EINSTELLUNG_FELD[name]
        if f.art == "auswahl":
            w = QComboBox()
            w.addItem("", None)
            for x in staffeln.AUSWAHL[f.auswahl]:
                w.addItem(x, x)
            i = w.findData(self.stufe.get(name)) if self.stufe.get(name) else 0
            w.setCurrentIndex(max(i, 0))
        else:
            w = QLineEdit(_feld_text(f, self.stufe.get(name)))
            w.setPlaceholderText(self.vorgabe(name))
            if f.art in ("zahl", "ganz"):
                w.setAlignment(Qt.AlignRight)
        w.setToolTip(TIPPS.get(name) or "")
        b = QLabel(f.titel)
        b.setToolTip(TIPPS.get(name) or "")
        raster.addWidget(b, r, c)
        raster.addWidget(w, r, c + 1)
        w._beschriftung = b          # Herkunft (fett = eigener Wert, C-2026-005 P2)
        self.felder[name] = w

    def mengen_aus_angebot(self, faktor=1):
        for r, (_, _, menge) in enumerate(self.auswahl):
            if self.drin(r):
                self.mengen.item(r, 2).setText(_z(menge * faktor, 0) if menge else "")

    def drin(self, r):
        """Satz bzw. Position der Zeile r ist angehakt (gehört zur Stufe)."""
        return self.mengen.item(r, 0).checkState() == Qt.Checked

    def alle_haken(self, an=True):
        for r in range(self.mengen.rowCount()):
            self.mengen.item(r, 0).setCheckState(Qt.Checked if an else Qt.Unchecked)

    def _menge_geaendert(self, it):
        """Eine Menge eintragen hakt die Zeile an; abgehakte Zeilen grau; Fehler sofort an der Zelle (U-09)."""
        r = it.row()
        if it.column() == 2 and it.text().strip() and not self.drin(r):
            self.mengen.item(r, 0).setCheckState(Qt.Checked)
        elif it.column() == 0:
            self.mengen.blockSignals(True)
            for c in (2, 3, 4, 5, 6):
                self.mengen.item(r, c).setData(Qt.ItemDataRole.ForegroundRole, None if self.drin(r) else QBrush(GRAU))
            self.mengen.blockSignals(False)
        if it.column() in (0, 2, 3, 5, 6):
            self.mengen_pruefen()

    def zeile_fehler(self, r):
        """(Spalte, Text) des ersten Fehlers der Mengenzeile r, sonst None. Dieselben Regeln wie beim Speichern
        (werte) und in der Prüfspalte der Stufen (staffeln.fehler: Menge doppelt, Bereiche überschneiden sich mit
        einer anderen Stufe) – nur früher sichtbar; gespeichert wird wie bisher."""
        if not self.drin(r):
            return None
        schl, text, _ = self.auswahl[r]
        ab_f, bis_f = staffeln.STUFE_FELD["menge"], staffeln.STUFE_FELD["bis"]
        try:
            ab = wert_aus_text(ab_f, self.mengen.item(r, 2).text())
        except ValueError as e:
            return 2, f"{text}: {e}"
        try:
            bis = wert_aus_text(bis_f, self.mengen.item(r, 3).text())
        except ValueError as e:
            return 3, f"{text}: {e}"
        if ab is None:
            return 2, f"{text}: Menge ab eintragen oder das Häkchen entfernen."
        if bis is not None and bis < ab:
            return 3, f"{text}: Menge bis kleiner als Menge ab."
        if self.mengen.item(r, 5).text().strip() and not self.mengen.item(r, 6).text().strip():
            return 6, f"{text}: Bitte einen Grund für den Preis von Hand eintragen."
        sid = self.stufe.get("id")
        andere = [z for z in self.s.s.stufen if z.get("stufe_id") != sid]
        ich = dict(schluessel=schl, menge=ab, bis=bis, stufe_id=sid)
        for feld, t in staffeln.fehler(ich, self.s.s.positionen, andere + [ich]):
            if feld in ("menge", "bis"):
                return (2 if feld == "menge" else 3), f"{text}: {t}"
        return None

    def mengen_pruefen(self):
        """Alle Mengenzeilen prüfen, fehlerhafte Zellen rot mit Tooltip, erster Fehler unter der Tabelle."""
        erste = None
        self.mengen.blockSignals(True)
        for r in range(self.mengen.rowCount()):
            f = self.zeile_fehler(r)
            for c in (2, 3, 6):
                it = self.mengen.item(r, c)
                rot = f is not None and f[0] == c
                it.setBackground(QBrush(FARBE_STATUS["FEHLER"]) if rot else QBrush())
                it.setToolTip(f[1] if rot else "")
            erste = erste or (f[1] if f else None)
        self.mengen.blockSignals(False)
        self.mengen_fehler.setText(f"<b style='color:{stil.ROT}'>{erste}</b>" if erste else "")
        return erste

    def werte(self):
        """Eingaben prüfen. Ergebnis: (Einstellungen, {Abmessung: €/m}, [(Schlüssel, Menge ab, Menge bis)]);
        ValueError mit Meldung bei ungültiger Eingabe."""
        werte = {}
        for name, w in self.felder.items():
            f = staffeln.EINSTELLUNG_FELD[name]
            werte[name] = (w.currentData() if isinstance(w, QComboBox) else wert_aus_text(f, w.text()))
        rabatt = werte.get("rabatt") == "ja"
        for name in ("mat_zuschlag", "gewinn"):
            if isinstance(werte.get(name), (int, float)) and werte[name] < 0 and not rabatt:
                raise ValueError(f"{staffeln.EINSTELLUNG_FELD[name].titel}: negative Werte nur als Rabatt – unter "
                                 "Erweitert 'Rabatt erlaubt' auf ja setzen.")
        if isinstance(werte.get("mat_zuschlag"), (int, float)) and (werte.get("mat_art") or PROZENT) == PROZENT \
                and not -100 <= werte["mat_zuschlag"] <= 500:
            raise ValueError("Materialzuschlag: zwischen −100 % und 500 % eingeben.")
        preis_f = Feld("meterpreis", "Materialpreis [€/m]", "zahl", 0, 100000, stellen=2)
        preise = {}
        for r, (abm, _) in enumerate(self.abm):
            w = wert_aus_text(preis_f, self.preise.item(r, 2).text())
            if w:
                preise[abm] = w
        mengen = []
        ab_f, bis_f = staffeln.STUFE_FELD["menge"], staffeln.STUFE_FELD["bis"]
        for r, (schl, text, _) in enumerate(self.auswahl):
            if not self.drin(r):            # nicht angehakt: nicht in dieser Stufe (Mengen zählen nicht)
                continue
            ab = wert_aus_text(ab_f, self.mengen.item(r, 2).text())
            bis = wert_aus_text(bis_f, self.mengen.item(r, 3).text())
            if ab is None:
                raise ValueError(f"{text}: Menge ab eintragen oder das Häkchen entfernen.")
            if bis is not None and bis < ab:
                raise ValueError(f"{text}: Menge bis kleiner als Menge ab.")
            zk = wert_aus_text(staffeln.STUFE_FELD["zukauf_ek"], self.mengen.item(r, 4).text())
            ph = wert_aus_text(staffeln.STUFE_FELD["preis_hand"], self.mengen.item(r, 5).text())
            grund = self.mengen.item(r, 6).text().strip()
            if ph is not None and not grund:
                raise ValueError(f"{text}: Bitte einen Grund für den Preis von Hand eintragen.")
            mengen.append((schl, ab, bis, dict(zukauf_ek=zk, preis_hand=ph, preis_hand_grund=grund or None)))
        if not mengen:
            raise ValueError("Bitte mindestens einen Satz bzw. eine Position anhaken und eine Menge eintragen.")
        return werte, preise, mengen

    def accept(self):
        if self.speichern():
            super().accept()


# Werte der Preisschicht unter „Erweitert“: wirken erst im Staffelpreis, nicht in der Kalkulation des Mengenlaufs
_NUR_PREISSCHICHT = ("mat_zuschlag", "verlust", "mat_grundpreis", "zuschlag_fertigung", "arbeitsgang_min",
                     "arbeitsgang_eur", "neben_einheit", "neben_pauschal")


def angebot_felder():
    """Felder des Angebotskopfs (für Titel)."""
    from .angebot import KOPF
    return KOPF


def _wert_text(w):
    if w is None or w == "":
        return "–"
    if isinstance(w, str) and w.startswith("{"):        # gespeicherte Frachtberechnung (JSON-Text im Angebot)
        w = fracht_angebot.daten({"fracht_sendung": w}) or w
    if isinstance(w, dict):                             # Frachtberechnung: ihr Text statt der Rohdaten (P5)
        return w.get("text") or w.get("fehler") or "Frachtberechnung"
    if isinstance(w, float):
        return zahl_als_text(w, 2)
    return str(w)


class UebernahmeDialog(QDialog):
    """Vorschau „Werte aus Hauptangebot übernehmen“ (C-2026-005 P2, Konzept 4.1): je Feld Wert der Stufe und Wert
    des Hauptangebots; angehakte Felder folgen danach dem Hauptangebot. Eigene Werte sind nie vorgehakt."""

    def __init__(self, parent, zeilen):
        super().__init__(parent)
        self.setWindowTitle("Werte aus Hauptangebot übernehmen")
        self.zeilen = zeilen
        lay = QVBoxLayout(self)
        lay.addWidget(hilfe.Hinweis("Angehakte Felder übernehmen den Wert des Hauptangebots und folgen ihm danach "
                                    "wieder. Eigene Werte der Stufe sind nicht vorgehakt und bleiben ohne Haken "
                                    "unverändert. Vorgehakt sind Felder, die sich im Hauptangebot geändert haben."))
        self.tabelle = QTableWidget(len(zeilen), 4)
        self.tabelle.setHorizontalHeaderLabels(["Feld", "Herkunft", "Stufe bisher", "Hauptangebot"])
        for r, z in enumerate(zeilen):
            t = QTableWidgetItem(z["titel"])
            t.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            t.setCheckState(Qt.Checked if z["haken"] else Qt.Unchecked)
            self.tabelle.setItem(r, 0, t)
            h = z["herkunft"] if z["herkunft"] == staffeln.INDIVIDUELL else "Hauptangebot geändert"
            for c, text in ((1, h), (2, _wert_text(z["stufe"])), (3, _wert_text(z["haupt"]))):
                it = QTableWidgetItem(text)
                it.setFlags(Qt.ItemIsEnabled)
                self.tabelle.setItem(r, c, it)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in (1, 2, 3):
            self.tabelle.setColumnWidth(c, 150)
        lay.addWidget(self.tabelle, 1)
        zeile = QHBoxLayout()
        for text, an in (("Alle", True), ("Keine", False)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, a=an: self.alle(a))
            zeile.addWidget(b)
        zeile.addStretch(1)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Übernehmen")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        zeile.addWidget(knoepfe)
        lay.addLayout(zeile)
        self.resize(720, 420)

    def alle(self, an=True):
        for r in range(self.tabelle.rowCount()):
            self.tabelle.item(r, 0).setCheckState(Qt.Checked if an else Qt.Unchecked)

    def gewaehlt(self):
        """Namen der angehakten Felder."""
        return [z["feld"] for r, z in enumerate(self.zeilen) if self.tabelle.item(r, 0).checkState() == Qt.Checked]


def zeile_name(z):
    """'Satz Rahmen' bzw. 'Pos. 10' einer Ergebniszeile."""
    return f"{'Satz' if z.get('einheit') == 'Satz' else 'Pos.'} {z.get('schluessel')}"


def kalk_vergleich(z, kalk, stufe=None):
    """Preis je Einheit laut Kalkulation des Mengenlaufs (Summe Verkaufspreis der Positionen des Satzes bzw. der
    Position ÷ Menge) gegen den Staffelpreis der Preisschicht. Ergebnis: (Kalkulation, Staffelpreis, Unterschied,
    Grund) – Grund nennt, warum beide abweichen (Mindestpreis, gestaffelter Gewinn, Werte unter Erweitert …)."""
    idx = set(z.get("kalk_idx") or ())
    menge = z.get("menge") or 0
    teile = [x for x in (kalk or {}).get("zeilen") or () if x.get("zeile") in idx]
    kv = sum((x.get("preis_teil") or 0) * (x.get("stueck") or 0) for x in teile) / menge if teile and menge else None
    sp = z.get("preis_einheit")
    if not isinstance(kv, (int, float)) or not isinstance(sp, (int, float)):
        return kv, sp, None, ""
    d = sp - kv
    if abs(d) < 0.01:
        return kv, sp, d, "gleich (nur Rundung)" if abs(d) >= 0.0005 else "gleich"
    p, w = z.get("preis") or {}, z.get("wirksam") or {}
    grund = []
    if (p.get("mindest_anhebung") or 0) > 0.005:
        grund.append(f"Mindestpreis der Stufe (+{_z(p['mindest_anhebung'])} € für die Stufe)")
    if w.get("gewinn_stufen"):
        grund.append("gestaffelter Gewinn nach dem Wert der ganzen Stufe")
    if any(not ohne_wert((stufe or {}).get(n)) for n in _NUR_PREISSCHICHT):
        grund.append("Werte der Stufe unter „Erweitert“")
    if (p.get("einmalig") or 0) > 0.005:
        grund.append("Einmalkosten als eigene Position")
    if (p.get("mindestmarge_anhebung") or 0) > 0.005:
        grund.append(f"Mindestmarge {_z(100 * p['mindestmarge'], 1)} % (+{_z(p['mindestmarge_anhebung'])} €)")
    if (p.get("staffelrabatt") or 0) > 0.005:
        grund.append("Staffelrabatt")
    if p.get("preis_hand") is not None:
        grund.append("Preis von Hand")
    if not grund:
        grund.append("Gewinn oder Zuschläge nach dem Mengenlauf geändert")
    return kv, sp, d, ", ".join(grund)


class StufeErgebnis:
    """Kalkulation, Zeiten und wirksame Werte einer Stufe aus ihrem gespeicherten Mengenlauf (Patrick 09.11.2026:
    beim Öffnen einer Staffel alle für die Kalkulation ausschlaggebenden Werte wie im Angebot, auch die Zeiten).
    Nur Anzeige: gerechnet wird im Reiter Staffeln (automatisch nach Änderungen)."""

    def __init__(self, seite, stufe):
        from .angebot_fenster import Liste, _breiten, _tabelle
        from .angebot_spalten import KALK_SPALTEN, KOMPAKT_SPALTEN
        self.s, self.stufe = seite, stufe
        self._daten_holen()
        stand = self._stand()
        # ---- Kalkulation
        self.kalk_seite = QWidget()
        kl = QVBoxLayout(self.kalk_seite)
        self.stand = QLabel(stand)
        self.stand.setWordWrap(True)
        kl.addWidget(self.stand)
        self.summen = QLabel()
        self.summen.setWordWrap(True)
        self.summen.setObjectName("summenzeile")
        kl.addWidget(self.summen)
        kl.addWidget(QLabel("<b>Preis der Stufe</b> je Satz bzw. Position: Kalkulation des Mengenlaufs und "
                            "Staffelpreis (maßgeblich, mit Gewinn und Zuschlägen der Stufe)"))
        self.preis = QTableWidget(0, 6)
        self.preis.setHorizontalHeaderLabels(["Satz bzw. Position", "Menge", "VK laut Kalkulation\nje Einheit [€]",
                                              "Staffelpreis\nje Einheit [€]", "Unterschied\nje Einheit [€]", "Grund"])
        StufeDialog._tabelle_einrichten(self.preis)
        self.preis.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.preis.horizontalHeader().setMinimumHeight(40)
        self.preis.setColumnWidth(0, 160)
        for c in (2, 3):
            self.preis.setColumnWidth(c, 130)
        self.preis.horizontalHeader().setStretchLastSection(True)
        self.preis.setEditTriggers(QAbstractItemView.NoEditTriggers)
        kl.addWidget(self.preis)
        # Zusatzarbeiten je Staffel (16.12.2026): Aufstellung je Zusatzarbeit statt nur der Summe
        self.zusatz_titel = QLabel("<b>Zusatzarbeiten der Stufe</b> je Arbeit: Menge aller Teile, Preis je Einheit "
                                   "und woher er kommt, Betrag inkl. Fixanteil, Rüsten und Mindestbetrag")
        self.zusatz = QTableWidget(0, 6)
        self.zusatz.setHorizontalHeaderLabels(["Zusatzarbeit", "Menge", "Einheit", "Preis je\nEinheit [€]", "Quelle",
                                               "Betrag in\nder Stufe [€]"])
        StufeDialog._tabelle_einrichten(self.zusatz)
        self.zusatz.horizontalHeader().setMinimumHeight(40)
        self.zusatz.setColumnWidth(4, 180)
        self.zusatz.setEditTriggers(QAbstractItemView.NoEditTriggers)
        kl.addWidget(self.zusatz_titel)
        kl.addWidget(self.zusatz)
        zeile = QHBoxLayout()
        self.kalk_info = QLabel("<b>Kalkulation je Bauteil</b> wie im Reiter Kalkulation des Angebots, mit den "
                                "Stückzahlen der Stufe")
        zeile.addWidget(self.kalk_info, 1)
        self.kompakt_haken = QCheckBox("Kompakt")
        self.kompakt_haken.setToolTip("Kompakt: das Wichtigste je Bauteil. Ohne Häkchen: alle Spalten der Kalkulation "
                                      "(leere Spalten ausgeblendet)")
        self.kompakt_haken.setChecked(True)
        zeile.addWidget(self.kompakt_haken)
        kl.addLayout(zeile)
        self.kompakt = Liste(KOMPAKT_SPALTEN, max_stellen=2)
        self.kompakt.ohne_nummer = True
        self.kompakt_ansicht = _tabelle(self.kompakt, name="staffel_kalk_kompakt")
        _breiten(self.kompakt_ansicht, KOMPAKT_SPALTEN)
        self.alle = Liste(KALK_SPALTEN, max_stellen=3)
        self.alle.ohne_nummer = True
        self.alle_ansicht = _tabelle(self.alle, name="staffel_kalkulation")
        _breiten(self.alle_ansicht, KALK_SPALTEN)
        kl.addWidget(self.kompakt_ansicht, 1)
        kl.addWidget(self.alle_ansicht, 1)
        self.kompakt_haken.toggled.connect(self._umschalten)
        # ---- Stangenoptimierung der Stufe (Patrick 09.11.2026), daneben die des Angebots
        self.stangen = StangenAnzeige(seite)
        # ---- Zeiten
        self.zeiten_seite = QWidget()
        zl = QVBoxLayout(self.zeiten_seite)
        self.stand_zeiten = QLabel(stand)
        self.stand_zeiten.setWordWrap(True)
        zl.addWidget(self.stand_zeiten)
        quer = QHBoxLayout()
        from .zeiten_seite import SPALTEN as ZEIT_SPALTEN
        self.zeiten = QTableWidget(0, len(ZEIT_SPALTEN))
        self.zeiten.setHorizontalHeaderLabels([t for t, _ in ZEIT_SPALTEN])
        self.zeiten.verticalHeader().setVisible(False)
        self.zeiten.verticalHeader().setDefaultSectionSize(22)
        self.zeiten.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for i, (_, b) in enumerate(ZEIT_SPALTEN):
            self.zeiten.setColumnWidth(i, b)
        self.zeiten.horizontalHeader().setStretchLastSection(True)
        quer.addWidget(self.zeiten, 3)
        self.zeit_summen = QLabel()
        self.zeit_summen.setWordWrap(True)
        self.zeit_summen.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.zeit_summen.setMinimumWidth(300)
        self.zeit_summen.setTextInteractionFlags(Qt.TextSelectableByMouse)
        quer.addWidget(self.zeit_summen, 1)
        zl.addLayout(quer, 1)
        # ---- wirksame Werte
        self.werte_seite = QWidget()
        wl = QVBoxLayout(self.werte_seite)
        wl.addWidget(QLabel("Mit diesen Werten rechnet die Stufe: eigener Wert der Stufe oder Wert des Angebots "
                            "(Spalte Quelle). Materialpreis und Lieferlänge je Abmessung und die Stundensätze aus "
                            "dem letzten Mengenlauf."))
        self.werte = QTableWidget(0, 3)
        self.werte.setHorizontalHeaderLabels(["Wert", "in der Stufe", "Quelle"])
        StufeDialog._tabelle_einrichten(self.werte)
        self.werte.setColumnWidth(1, 220)
        self.werte.setEditTriggers(QAbstractItemView.NoEditTriggers)
        wl.addWidget(self.werte, 1)
        self.fuellen()

    def _daten_holen(self):
        seite, sid = self.s, self.stufe.get("id")
        self.zeilen = [z for z in seite.zeilen if sid is not None and z.get("stufe") == sid]
        self.kalk = next((k for k in (staffeln.kalkulation_der_zeile(seite.zeilen, z) for z in self.zeilen) if k),
                         None)
        self.schema = next((sch for sch in (staffeln.schema_der_zeile(seite.zeilen, z) for z in self.zeilen) if sch),
                           None)

    def neu_laden(self, stufe):
        """Nach „Speichern und rechnen“: Mengenlauf der Stufe neu holen und alle Seiten neu füllen."""
        self.stufe = stufe
        self._daten_holen()
        stand = self._stand()
        self.stand.setText(stand)
        self.stand_zeiten.setText(stand)
        self.fuellen()

    def _stand(self):
        if not self.zeilen:
            return ("<b style='color:#7A5A00'>Diese Stufe ist noch nicht gerechnet</b> (Mengen eintragen, mit OK "
                    "speichern – das Programm rechnet sie danach selbst bzw. mit „Staffelpreise rechnen“).")
        if any(str(z.get("hinweis") or "").startswith("VERALTET") for z in self.zeilen):
            return ("<b style='color:#B42318'>VERALTET</b> – die Stufe wird gerade neu gerechnet; danach stehen hier "
                    "Kalkulation und Zeiten.")
        if self.kalk is None:
            return ("<b style='color:#7A5A00'>Kalkulation dieser Stufe fehlt</b> (Mengenlauf älterer Version) – "
                    "„Staffelpreise rechnen“ im Reiter Staffeln.")
        am = (self.s.s.kopf.get("staffelpreise") or {}).get("am")
        return (f"<span style='color:#1E6B34'><b>Stand: Mengenlauf {_zeit(am)}</b></span> · {_z(self.kalk.get('teile'), 0)} "
                f"Teile · {_z(self.zeilen[0].get('stangen'), 0)} Stangen")

    def _umschalten(self, kompakt):
        self.kompakt_ansicht.setVisible(kompakt)
        self.alle_ansicht.setVisible(not kompakt)

    def fuellen(self):
        from .angebot_fenster import leere_ausblenden
        k = self.kalk or {}
        self.summen.setText(" · ".join(f"<b>{t} {_z(w)} €</b>" if fett else f"{t} {_z(w)} €"
                                       for t, w, fett in k.get("kosten") or () if fett or not ohne_wert(w)))
        self.summen.setVisible(bool(k.get("kosten")))
        zus = k.get("zusatz") or []
        self.zusatz.setRowCount(len(zus))
        for r, (name, menge, einheit, preis, quelle, betrag) in enumerate(zus):
            for c, t in enumerate((name, _z(menge), einheit, _z(preis) if preis is not None else "verschieden",
                                   quelle or "Angebot", _z(betrag))):
                it = QTableWidgetItem(t)
                if c in (1, 3, 5):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.zusatz.setItem(r, c, it)
        self.zusatz.setFixedHeight(min(44 + 22 * len(zus), 200))
        self.zusatz.setVisible(bool(zus))
        self.zusatz_titel.setVisible(bool(zus))
        self.preis.setRowCount(len(self.zeilen))
        for r, z in enumerate(self.zeilen):
            kv, sp, d, grund = kalk_vergleich(z, k, self.stufe)
            texte = [zeile_name(z), f"{_z(z.get('menge'), 0)} {z.get('einheit') or ''}", _z(kv), _z(sp),
                     (f"{'+' if d > 0.005 else ''}{_z(d if abs(d) >= 0.005 else 0)}" if isinstance(d, (int, float))
                      else ""), grund]
            for c, t in enumerate(texte):
                it = QTableWidgetItem(t)
                if 1 <= c <= 4:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == 5 and isinstance(d, (int, float)) and abs(d) >= 0.01:
                    it.setBackground(QBrush(FARBE_STATUS["WARNUNG"]))
                    it.setToolTip("Maßgeblich ist der Staffelpreis. Die Kalkulation je Bauteil zeigt Gewinn und "
                                  "Zuschläge so, wie sie beim Mengenlauf galten.")
                self.preis.setItem(r, c, it)
        self.preis.setFixedHeight(44 + 22 * max(1, len(self.zeilen)) + 4)
        self.kompakt.setzen(k.get("kompakt") or [])
        self.alle.setzen(k.get("zeilen") or [])
        for ansicht, liste in ((self.kompakt_ansicht, self.kompakt), (self.alle_ansicht, self.alle)):
            if liste.zeilen:
                leere_ausblenden(ansicht, liste, immer=("pos", "stueck", "preis_teil"))
        self._umschalten(self.kompakt_haken.isChecked())
        # Zeiten
        zeiten = [z for z in k.get("zeiten") or () if rechnen.schritt_sichtbar(z)]
        self.zeiten.setRowCount(len(zeiten))
        for r, z in enumerate(zeiten):
            texte = [z["schritt"], z["art"] + (" (parallel)" if z.get("parallel") and z["art"] != "Maschine" else ""),
                     *rechnen.schritt_texte(z), _z(z.get("kosten")), z.get("quelle") or "", z.get("formel") or ""]
            for c, t in enumerate(texte):
                it = QTableWidgetItem(str(t))
                it.setToolTip(str(t))
                if 2 <= c <= 7:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.zeiten.setItem(r, c, it)
        self.zeit_summen.setText(self.zeit_html(k))
        self.stangen.zeigen(self.zeilen[0] if self.zeilen else None, self.schema,
                            angebot_schema(getattr(self.s, "s", None)) if self.schema else None)

    def zeit_html(self, k):
        """Summen der Zeiten der Stufe wie im Reiter Zeiten des Angebots, dazu die Laserzeit je Satz bzw. Position."""
        if not k.get("zeiten"):
            return ""
        s = rechnen.zeit_summen(k["zeiten"], k.get("teile"))
        zeilen = [("Maschinenzeit", s["maschine_min"], False), ("davon Rüsten Maschine", s["ruest_maschine_min"], False),
                  ("Personalzeit", s["personal_min"], False), ("davon parallel zur Maschine", s["parallel_min"], False),
                  ("Arbeitszeit gesamt", s["bearbeitung_min"], True),
                  ("Durchlaufzeit (Maschine + Personal, das nicht parallel läuft)", s["durchlauf_min"], False),
                  ("Ø Arbeitszeit je Teil", s["je_teil_min"], False)]
        html = "<table cellpadding='1'>"
        for t, w, fett in zeilen:
            if t.startswith(("davon", "Personal", "Ø")) and ohne_wert(w):
                continue
            w = rechnen.zeit_text(w)
            html += (f"<tr><td>{'<b>' + t + '</b>' if fett else t}</td><td width='12'></td>"
                     f"<td align='right'>{'<b>' + w + '</b>' if fett else w}</td></tr>")
        for t, w, fett in (("Arbeitskosten", s["arbeitskosten"], True), ("davon Maschinenkosten", s["maschinenkosten"], False),
                           ("davon Personalkosten", s["personalkosten"], False)):
            if fett or not ohne_wert(w):
                html += (f"<tr><td>{'<b>' + t + '</b>' if fett else t}</td><td></td>"
                         f"<td align='right'>{'<b>' if fett else ''}{_z(w)} €{'</b>' if fett else ''}</td></tr>")
        html += "<tr><td colspan='3'><br><b>Laserzeit genutzt je Satz bzw. Position</b></td></tr>"
        for z in self.zeilen:
            je, ges = laserzeit(z, k)
            if ges is not None:
                html += (f"<tr><td>{zeile_name(z)} ({_z(z.get('menge'), 0)})</td><td></td><td align='right'>"
                         f"{rechnen.zeit_text(je)} je {z.get('einheit') or 'Einheit'} · {rechnen.zeit_text(ges)}</td></tr>")
        return html + "</table>"

    def werte_setzen(self, dialog):
        """Tabelle Wirksame Werte: je Einstellung der Wert der Stufe oder (leer) der des Angebots, dazu aus dem
        letzten Mengenlauf €/m und Lieferlänge je Abmessung und die Stundensätze."""
        zeilen = []
        for f in staffeln.EINSTELLUNG_FELDER:
            if f.name in ("bezeichnung", "bemerkung", "meterpreise"):
                continue
            w = self.stufe.get(f.name)
            titel = f.titel
            if f.name == "mat_zuschlag":
                titel = "Materialzuschlag [" + (self.stufe.get("mat_art") or PROZENT) + "]"
            if not ohne_wert(w) and w != "":
                text = _z(w, f.stellen if f.art == "zahl" else 0) if f.art in ("zahl", "ganz") else str(w)
                zeilen.append((titel, text + (" %" if "[%]" in titel else ""), "Stufe"))
            else:
                v = dialog.vorgabe(f.name)
                if v:
                    zeilen.append((titel, v.replace(" (Angebot)", ""), "Angebot"))
        w = (self.zeilen[0].get("wirksam") if self.zeilen else None) or {}
        if w:
            if w.get("gewinn_stufen"):
                zeilen.append(("Gewinn gestaffelt nach dem Wert der Stufe", "ja", "Angebot"))
            zeilen.append(("Gemeinkosten Fertigung wirksam (mit Eilzuschlag)", f"{_z(100 * w['zuschlag_fertigung'], 1)} %",
                           "Stufe" if not ohne_wert(self.stufe.get("zuschlag_fertigung")) else "Angebot"))
            if w.get("mindestpreis"):
                zeilen.append(("Mindestpreis je Stufe [€]", _z(w["mindestpreis"]), "Angebot"))
            zeilen.append(("Umsatzsteuer", f"{_z(100 * w['mwst'], 1)} %", "Angebot"))
        eigen = staffeln.meterpreise(self.stufe)
        for a in (self.schema or {}).get("abmessungen") or ():
            name = schnitt_name(a)
            abm = " · ".join([str(a["profil"]), str(a["werkstoff"])] + ([a["oberflaeche"]] if a.get("oberflaeche")
                                                                         and a["oberflaeche"] != "roh" else []))
            zeilen.append((f"Materialpreis {name} [€/m]", "Kundenmaterial" if a.get("kunde") else
                           ek_anzeige.wert(_z(a.get("preis_m"))),
                           "Stufe" if abm in eigen else "Angebot"))
            zeilen.append((f"Lieferlänge {name} [mm]", _z(a.get("stange"), 0),
                           "Stufe (Lieferlänge je Stufe)" if self.stufe.get("laenge_auto") == "ja" else "Angebot"))
        saetze = {}
        for z in (self.kalk or {}).get("zeiten") or ():
            if z.get("satz") is not None and z.get("satz_id"):
                saetze.setdefault(z["satz_id"], z["satz"])
        for n, satz in saetze.items():
            zeilen.append((f"Stundensatz {n} [€/h]", _z(satz), "Angebot"))
        self.werte.setRowCount(len(zeilen))
        for r, texte in enumerate(zeilen):
            for c, t in enumerate(texte):
                it = QTableWidgetItem(t)
                if c == 1:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == 2 and t.startswith("Stufe"):
                    it.setBackground(QBrush(FARBE_STATUS["WARNUNG"]))
                self.werte.setItem(r, c, it)


def laserzeit(z, kalk):
    """(Laserzeit genutzt je Einheit, gesamt) in Minuten des Satzes bzw. der Position einer Ergebniszeile."""
    idx = set(z.get("kalk_idx") or ())
    teile = [x for x in (kalk or {}).get("zeilen") or () if x.get("zeile") in idx
             and isinstance(x.get("laser_netto"), (int, float))]
    if not teile or not z.get("menge"):
        return None, None
    ges = sum(x["laser_netto"] * (x.get("stueck") or 0) for x in teile) / 60
    return ges / z["menge"], ges


# ------------------------------------------------------------------ Ergebnis (Kostenpositionen je Stufe)
def _p(z):
    return z.get("preis") or {}


def _liste(z, art, name):
    return sum(x for n, x, _ in _p(z).get(art) or () if n == name)


def _pct(w):
    return f"{_z(100 * w, 1)} %"


# (Schlüssel, Titel, Betrag(z) für die ganze Stufe, Art) – Art: gruppe, kind, summe, info
ERGEBNIS = (
    ("material", "Materialkosten", lambda z: _p(z).get("m_gesamt"), "gruppe"),
    ("m_grund", "Material-Grundkosten (Stangen inkl. Verschnitt)", lambda z: _p(z).get("m_grund"), "kind"),
    ("m_verlust", "Materialverlust / Ausschuss", lambda z: _p(z).get("m_verlust"), "kind"),
    ("m_zuschlag", "Materialzuschlag", lambda z: _p(z).get("m_zuschlag"), "kind"),
    ("fertigung", "Fertigungskosten (Zeit × Stundensatz)", lambda z: _p(z).get("fert_gesamt"), "gruppe"),
    ("ruesten", "Rüstkosten", lambda z: _p(z).get("ruest_gesamt"), "gruppe"),
    ("gemeinkosten", "Gemeinkosten", lambda z: (_p(z).get("gk_fertigung") or 0) + (_p(z).get("gk_fremd") or 0)
     if _p(z) else None, "gruppe"),
    ("gk_fertigung", "Gemeinkosten Fertigung (auf Fertigung + Rüsten)", lambda z: _p(z).get("gk_fertigung"), "kind"),
    ("gk_fremd", "Zuschlag Fremdleistung", lambda z: _p(z).get("gk_fremd"), "kind"),
    ("fremd", "Fremdleistungen", lambda z: _p(z).get("fremd"), "gruppe"),
    ("neben", "Verpackung / Nebenkosten", lambda z: _p(z).get("neben"), "gruppe"),
    ("herstell", "Herstellkosten", lambda z: _p(z).get("herstell"), "summe"),
    ("weitere", "Programmierung, Pauschalen, Aufschlag (ohne Zuschläge)", lambda z: sum(_p(z).get(n) or 0 for n in (
        "pauschalen", "programmierung", "angebotsaufschlag")) if _p(z) else None, "gruppe"),
    ("pauschalen", "Pauschale je Abmessung", lambda z: _p(z).get("pauschalen"), "kind"),
    ("programmierung", "Programmierkosten", lambda z: _p(z).get("programmierung"), "kind"),
    ("angebotsaufschlag", "Angebotsaufschlag", lambda z: _p(z).get("angebotsaufschlag"), "kind"),
    ("zukauf", "Zukaufteile (eigener Aufschlag statt Zuschläge)", lambda z: (
        (_p(z).get("zukauf_einstand") or 0) + (_p(z).get("zukauf_aufschlag") or 0)) if _p(z) else None, "gruppe"),
    ("zukauf_einstand", "Einstand Zukaufteile (Einkauf + Bezugskosten)", lambda z: _p(z).get("zukauf_einstand"), "kind"),
    ("zukauf_aufschlag", "Aufschlag Zukaufteile", lambda z: _p(z).get("zukauf_aufschlag"), "kind"),
    ("selbst", "Selbstkosten", lambda z: _p(z).get("selbst"), "summe"),
    ("gewinn", "Gewinn aus der Kalkulation (vor Mindestpreis, Rabatt, Rundung)", lambda z: _p(z).get("gewinn"), "gruppe"),
    ("staffelrabatt", "Staffelrabatt (auf die Ware)", lambda z: -_p(z)["staffelrabatt"] if _p(z).get("staffelrabatt")
     else None, "gruppe"),
    ("mindestmarge_anhebung", "Anhebung auf die Mindestmarge", lambda z: _p(z).get("mindestmarge_anhebung") or None,
     "gruppe"),
    ("preis_hand", "Preis von Hand (Unterschied zum berechneten Preis)", lambda z: (
        (z["preis_einheit"] - _p(z)["preis_berechnet"]) * z["menge"]) if _p(z).get("preis_hand") is not None
     else None, "gruppe"),
    # Preisschicht des Angebots aus der zentralen Kalkulation (24.11.2026): wie im Angebot, ohne Skonto
    ("preisschicht", "Preisschicht des Angebots (Verpackung, Finanzierung, Rabatt, Runden …)",
     lambda z: _p(z).get("preisschicht_summe") or None, "gruppe"),
    *((f"ps_{n}", staffeln.PREISSCHICHT_NAME[n], lambda z, n=n: (_p(z).get("preisschicht") or {}).get(n), "kind")
      for n in staffeln.PREISSCHICHT),
    # ein Gewinn-Begriff für die Stufe (C-2026-010 U-05): derselbe wie Marge, Stufentabelle und Reiter Vergleich
    ("gewinn_gesamt", "Gewinn gesamt (inkl. Mindestpreis, Rabatt, Rundung)", lambda z: _p(z).get("gewinn_gesamt"),
     "summe"),
    ("marge", "Gewinnmarge (Gewinn gesamt ÷ Warenwert)", lambda z: _p(z).get("marge"), "prozent"),
    ("deckungsbeitrag", "Deckungsbeitrag (Warenwert − variable Kosten)", lambda z: _p(z).get("deckungsbeitrag"),
     "gruppe"),
    ("db_quote", "Deckungsbeitragsquote", lambda z: _p(z).get("db_quote"), "prozent"),
    ("fracht", "Fracht (ohne Gewinn)", lambda z: _p(z).get("fracht"), "gruppe"),
    ("skonto", "Skonto (eingerechnet)", lambda z: _p(z).get("skonto"), "gruppe"),
    ("vk", "Verkaufspreis netto je Einheit", lambda z: z.get("preis_einheit"), "summe_einheit"),
    ("einsparung", "Einsparung je Einheit gegenüber der kleinsten Menge", lambda z: z.get("einsparung"), "prozent"),
    ("einmalig", "Einmalige Rüstkosten (separat)", lambda z: _p(z).get("einmalig"), "gruppe"),
    ("netto", "Gesamtpreis netto", lambda z: z.get("preis_gesamt"), "summe"),
    ("mwst", "Umsatzsteuer", lambda z: _p(z).get("mwst"), "gruppe"),
    ("brutto", "Gesamtpreis brutto", lambda z: _p(z).get("brutto"), "summe"),
)
IMMER = {"material", "fertigung", "ruesten", "herstell", "selbst", "gewinn", "gewinn_gesamt", "vk", "netto", "mwst",
         "brutto", "deckungsbeitrag"}


class UebersichtTabelle(QTableWidget):
    """Vergleichsansicht (Master-Prompt 24.11.2026, Punkt 4): je Staffel eine Zeile mit Menge, Herstellkosten,
    Material, Maschine, Personal, Zusatz, Gemeinkosten, Gewinn, Netto gesamt und je Einheit, Deckungsbeitrag, Marge,
    Einsparung zur kleinsten Menge und der Gegenprobe gegen die zentrale Kalkulation."""
    KOPF = (("stufe", "Stufe", ""), ("name", "Satz bzw. Position", ""), ("menge", "Menge", "")) + staffeln.UEBERSICHT[:-1] \
        + (("einsparung", "Einsparung je Einheit", "gegenüber der kleinsten Menge desselben Satzes bzw. derselben "
                                                    "Position"),) + staffeln.UEBERSICHT[-1:]

    def __init__(self):
        super().__init__(0, len(self.KOPF))
        self.setHorizontalHeaderLabels([t for _, t, _ in self.KOPF])
        for c, (_, _, tipp) in enumerate(self.KOPF):
            if tipp:
                self.horizontalHeaderItem(c).setToolTip(tipp)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(22)
        self.horizontalHeader().setDefaultAlignment(Qt.AlignCenter | Qt.TextWordWrap)
        self.horizontalHeader().setMinimumHeight(40)
        self.horizontalHeader().setStretchLastSection(True)
        for c, (schl, _, _) in enumerate(self.KOPF):
            self.setColumnWidth(c, {"stufe": 50, "name": 150, "menge": 80, "gegenprobe": 170, "db": 112}.get(schl, 96))

    def setzen(self, zeilen):
        zeilen = list(zeilen or [])
        staffeln.einsparung(zeilen)
        self.setRowCount(len(zeilen))
        for r, z in enumerate(zeilen):
            u = staffeln.uebersicht(z) or {}
            werte = dict(u, stufe=str(z.get("stufe_nr") or ""), name=zeile_name(z),
                         menge=f"{_z(z.get('menge'), 0)} {z.get('einheit') or ''}", einsparung=z.get("einsparung"))
            if not u:
                werte["gegenprobe"] = (z.get("hinweis") or "").split("; ")[0]
            for c, (schl, _, _) in enumerate(self.KOPF):
                w = werte.get(schl)
                if schl in ("marge", "einsparung"):
                    text = _pct(w) if isinstance(w, (int, float)) else ""
                elif isinstance(w, (int, float)) and not isinstance(w, bool):
                    text = _z(w)
                else:
                    text = "" if w is None else str(w)
                it = QTableWidgetItem(text)
                if isinstance(w, (int, float)) and not isinstance(w, bool):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if schl in ("herstell", "netto", "netto_einheit"):
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                if schl == "gegenprobe":
                    if text.startswith("="):
                        it.setForeground(QBrush(stil.farbe(stil.GRUEN)))
                    elif text.startswith(("FEHLER", "VERALTET", "WARNUNG")):
                        it.setBackground(QBrush(FARBE_STATUS["FEHLER"] if text.startswith(("FEHLER", "WARNUNG"))
                                                else FARBE_STATUS["WARNUNG"]))
                    it.setToolTip(z.get("hinweis") or text)
                self.setItem(r, c, it)

    def werte(self, zeile):
        """{Spaltentitel: Text} einer Zeile (Tests, Bildschirmfotos)."""
        return {t: (self.item(zeile, c).text() if self.item(zeile, c) else "") for c, (_, t, _) in enumerate(self.KOPF)}


def schnitt_name(a):
    """'QR 40x40x3 · S235 roh' (+ Kundenmaterial) einer Abmessung aus staffeln.schnittschema."""
    return f"{a['profil']} · {rechnen.material_text(a['werkstoff'], a.get('oberflaeche'))}" + \
        (" · Kundenmaterial" if a.get("kunde") else "")


def laengen_kurz(a):
    """'3 × 6.000 · 87 %' (Stangen je Lieferlänge und Ausnutzung)."""
    t = " + ".join(f"{n} × {_z(ln, 0)}" for ln, n in a["laengen"])
    return t + (f" · {_z(100 * a['ausnutzung'], 0)} %" if a.get("ausnutzung") is not None else "")


def schnitt_tipp(a):
    zeilen = [schnitt_name(a), "Pos. " + ", ".join(a["positionen"]),
              "Stangen: " + " + ".join(f"{n} × {_z(ln, 0)} mm" for ln, n in a["laengen"]),
              f"Material {_z(a['meter'], 2)} m, davon Teile {_z(a['nutz_m'], 2)} m, "
              f"Verschnitt {_z(a['meter'] - a['nutz_m'], 2)} m"]
    if a.get("preis_m") is not None and ek_anzeige.sichtbar():
        zeilen.append(f"Meterpreis {_z(a['preis_m'], 2)} €/m")
    zeilen.append(f"Stangenkosten inkl. Verschnitt {_z(a['kosten'])} €")
    return "\n".join(zeilen)


SCHEMA_SPALTEN = ("Abmessung", "Pos.", "Stangen", "Material [m]", "Teile [m]", "Verschnitt [m]", "Ausnutzung",
                  "€/m", "Materialkosten €")


def stufen_der_zeilen(zeilen):
    """[(Titel, erste Zeile der Stufe, Schnittschema oder None)] je Stufe in der Reihenfolge der Ergebnisspalten."""
    out, da = [], set()
    for z in zeilen:
        schl = ("s", z["stufe"]) if z.get("stufe") is not None else ("z", z.get("stufe_id"), id(z))
        if schl in da:
            continue
        da.add(schl)
        mengen = " / ".join(f"{'Satz ' if x.get('einheit') == 'Satz' else 'Pos. '}{x['schluessel']}: {_z(x['menge'], 0)}"
                            for x in zeilen if x is z or (z.get("stufe") is not None and x.get("stufe") == z["stufe"]))
        out.append((f"Stufe {z.get('stufe_nr') or ''} · {mengen}", z, staffeln.schema_der_zeile(zeilen, z)))
    return out


VERGLEICH_SPALTEN = ("Stangen im Angebot", "Ausnutzung im Angebot", "Verschnitt im Angebot [m]")


def angebot_schema(seite):
    """Schnittschema der Optimierung des Angebots (Vergleich je Abmessung) oder None (nicht optimiert)."""
    try:
        erg = getattr(seite, "ergebnis", None)
        return staffeln.schnittschema(seite.kopf, seite.positionen, erg, seite.k, seite.tabellen) if erg else None
    except (KeyError, TypeError, ValueError, AttributeError):       # unvollständiges Angebot: ohne Vergleich
        return None


def vergleich_je_abmessung(angebot):
    """{Abmessung (schnitt_name): dict(stangen, meter, nutz_m)} aus dem Schnittschema des Angebots."""
    out = {}
    for a in (angebot or {}).get("abmessungen") or ():
        v = out.setdefault(schnitt_name(a), dict(stangen=0, meter=0.0, nutz_m=0.0))
        for n in v:
            v[n] += a[n] or 0
    return out


class StangenAnzeige(QWidget):
    """Stangenoptimierung einer Stufe (Patrick 26.10. und 09.11.2026): je Abmessung Stangen, Meter, Verschnitt,
    Ausnutzung, €/m und Materialkosten, daneben derselbe Stand im Angebot, darunter die Stangen wie im Reiter
    Stangenbild (Muster / Übersicht / Detail). Für das Fenster der Stufe, den Reiter Staffeln und das Fenster
    Schnittschema."""

    def __init__(self, seite):
        super().__init__()
        self.seite = seite
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.info = QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        teiler = QSplitter(Qt.Vertical)
        spalten = SCHEMA_SPALTEN + VERGLEICH_SPALTEN
        self.tabelle = QTableWidget(0, len(spalten))
        self.tabelle.setHorizontalHeaderLabels(spalten)
        self.tabelle.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.verticalHeader().setDefaultSectionSize(22)
        for c in range(len(SCHEMA_SPALTEN), len(spalten)):
            self.tabelle.horizontalHeaderItem(c).setToolTip("Stangenoptimierung des Angebots (Menge des Angebots) "
                                                            "für dieselbe Abmessung")
        teiler.addWidget(self.tabelle)
        from .stangen_ansicht import StangenSeite
        s = getattr(seite, "s", None)
        db = getattr(s, "db", None)
        from .angebot_fenster import STANGENBILD_EINSTELLUNG
        self.stangen_seite = StangenSeite(db.einstellung(STANGENBILD_EINSTELLUNG) if db else None,
                                          (lambda a: db.einstellung_setzen(STANGENBILD_EINSTELLUNG, a)) if db else None)
        teiler.addWidget(self.stangen_seite)
        teiler.setSizes([200, 600])
        lay.addWidget(teiler, 1)

    def zeigen(self, z, sch, angebot=None):
        """Schnittschema sch der Stufe der Ergebniszeile z; angebot = Schnittschema des Angebots (Vergleich)."""
        ab = (sch or {}).get("abmessungen") or []
        verg = vergleich_je_abmessung(angebot)
        self.tabelle.setColumnCount(len(SCHEMA_SPALTEN) + (len(VERGLEICH_SPALTEN) if verg else 0))
        ek_anzeige.spalten_ausblenden(self.tabelle, (SCHEMA_SPALTEN.index("€/m"),))     # Einkaufspreis (M2.1 E)
        self.tabelle.setRowCount(len(ab) + (1 if ab else 0))
        summe = dict(stangen=0, meter=0.0, nutz_m=0.0, kosten=0.0)
        gezeigt = set()
        for r, a in enumerate(ab):
            for n in summe:
                summe[n] += a[n] or 0
            name = schnitt_name(a)
            v = verg.get(name) if name not in gezeigt else None
            gezeigt.add(name)
            self._zeile(r, [name, ", ".join(a["positionen"]),
                            " + ".join(f"{n} × {_z(ln, 0)} mm" for ln, n in a["laengen"]), _z(a["meter"]),
                            _z(a["nutz_m"]), _z(a["meter"] - a["nutz_m"]),
                            f"{_z(100 * a['ausnutzung'], 1)} %" if a.get("ausnutzung") is not None else "",
                            _z(a["preis_m"]) if a.get("preis_m") is not None else
                            ("Kundenmaterial" if a.get("kunde") else ""), _z(a["kosten"])]
                       + (self._vergleich(v) if verg else []))
        if ab:
            nutz = summe["nutz_m"] / summe["meter"] if summe["meter"] else None
            mit = [v for n, v in verg.items() if n in gezeigt]      # nur Abmessungen dieser Stufe vergleichen
            va = dict(stangen=sum(v["stangen"] for v in mit), meter=sum(v["meter"] for v in mit),
                      nutz_m=sum(v["nutz_m"] for v in mit))
            self._zeile(len(ab), ["Summe", "", f"{summe['stangen']} Stangen", _z(summe["meter"]), _z(summe["nutz_m"]),
                                  _z(summe["meter"] - summe["nutz_m"]), f"{_z(100 * nutz, 1)} %" if nutz else "", "",
                                  _z(summe["kosten"])] + (self._vergleich(va) if verg else []), fett=True)
        self.tabelle.resizeColumnsToContents()          # Abmessung ganz lesbar, die letzte Spalte füllt auf
        self.tabelle.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.tabelle.horizontalHeader().setStretchLastSection(True)
        if sch:
            self.info.setText(f"Gemeinsam optimiert wie ein eigener Auftrag: {(z or {}).get('teile') or 0:g} Teile auf "
                              f"{len(sch['stangen'])} Lieferstangen. Materialkosten = Stangenkosten inkl. Verschnitt "
                              "(Grundlage der Material-Grundkosten der Stufe, vor Verlust und Zuschlag)."
                              + (" Rechts daneben die Stangenoptimierung des Angebots." if verg else ""))
            paare = rechnen.anzeige_stangen(dict(stangen=sch["stangen"]), sch.get("werte"))
        else:
            self.info.setText("Für diese Stufe gibt es noch keine Stangenoptimierung – sie wird nach dem Speichern "
                              "gerechnet (oder „Staffelpreise rechnen“; bei FEHLER erst den Fehler beheben).")
            paare = []
        s = getattr(self.seite, "s", None)
        self.stangen_seite.setzen(paare, s._abwicklung_funktion() if paare and hasattr(s, "_abwicklung_funktion")
                                  else None)

    @staticmethod
    def _vergleich(v):
        if not v:
            return ["–", "", ""]
        nutz = v["nutz_m"] / v["meter"] if v["meter"] else None
        return [f"{v['stangen']:g}", f"{_z(100 * nutz, 1)} %" if nutz else "", _z(v["meter"] - v["nutz_m"])]

    def _zeile(self, r, werte, fett=False):
        for c, w in enumerate(werte):
            it = QTableWidgetItem(w)
            if c >= 2:
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if c >= len(SCHEMA_SPALTEN):
                it.setForeground(QBrush(GRAU))
            if fett:
                f = it.font()
                f.setBold(True)
                it.setFont(f)
            self.tabelle.setItem(r, c, it)


class SchnittschemaFenster(QDialog):
    """Schnittschema je Staffel (Patrick 26.10.2026): Auswahl der Stufe und darunter ihre Stangenoptimierung
    (StangenAnzeige)."""

    def __init__(self, seite, zeilen, start=None):
        super().__init__(seite)
        self.seite = seite
        self.setWindowTitle("Schnittschema je Staffel")
        self.resize(1250, 860)
        self.stufen = stufen_der_zeilen(zeilen)
        self.angebot = angebot_schema(getattr(seite, "s", None))
        lay = QVBoxLayout(self)
        oben = QHBoxLayout()
        oben.addWidget(QLabel("Stufe:"))
        self.wahl = QComboBox()
        for titel, _, _ in self.stufen:
            self.wahl.addItem(titel)
        oben.addWidget(self.wahl, 1)
        lay.addLayout(oben)
        self.anzeige = StangenAnzeige(seite)
        self.info, self.tabelle, self.stangen_seite = self.anzeige.info, self.anzeige.tabelle, self.anzeige.stangen_seite
        lay.addWidget(self.anzeige, 1)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.wahl.currentIndexChanged.connect(self.zeigen)
        i = next((i for i, (_, z, _) in enumerate(self.stufen) if start is not None and (
            z is start or (z.get("stufe") is not None and z.get("stufe") == start.get("stufe")))), 0)
        self.wahl.setCurrentIndex(i)
        self.zeigen(i)

    def zeigen(self, i):
        if not 0 <= i < len(self.stufen):
            return
        _, z, sch = self.stufen[i]
        self.anzeige.zeigen(z, sch, self.angebot)


class ErgebnisBaum(QTreeWidget):
    """Kostenpositionen (Zeilen, aufklappbar gruppiert) × Stufen (je Stufe € je Einheit und gesamt)."""

    def __init__(self):
        super().__init__()
        self.setAlternatingRowColors(True)
        self.setUniformRowHeights(True)
        self.header().setDefaultAlignment(Qt.AlignCenter | Qt.TextWordWrap)
        self.header().setMinimumHeight(52)
        self.offen = {"material", "fertigung", "zeiten"}

    def setzen(self, zeilen, vorher=None, angebot=None, einsparung=True):
        """zeilen: bepreiste Zeilen aus staffeln.rechnen_alle; vorher: {stufe_id: Preis je Einheit vorher};
        angebot: {Schlüssel: Preis je Einheit im Angebot} (angebotspreise) für die Zeile 'Δ zum Angebotspreis';
        einsparung=False: Einsparung schon über alle Stufen gesetzt (Matrix zeigt nur einen Teil, U-03)."""
        for i in range(self.topLevelItemCount()):
            it = self.topLevelItem(i)
            if it.data(0, Qt.ItemDataRole.UserRole):
                (self.offen.add if it.isExpanded() else self.offen.discard)(it.data(0, Qt.ItemDataRole.UserRole))
        self.clear()
        titel = ["Kostenposition"]
        for z in zeilen:
            bis = z.get("bis")
            menge = f"ab {_z(z['menge'], 0)}" if bis is None else _z(z["menge"], 0) if bis <= z["menge"] \
                else f"{_z(z['menge'], 0)}–{_z(bis, 0)}"
            kopf = f"Stufe {z.get('stufe_nr') or ''} · {'Satz ' if z.get('einheit') == 'Satz' else 'Pos. '}{z['schluessel']} · " \
                   f"{menge} {z.get('einheit') or ''}"
            titel += [f"{kopf}\n€ je {z.get('einheit') or 'Einheit'}", f"{kopf}\ngesamt €"]
        self.setColumnCount(len(titel))
        self.setHeaderLabels(titel)
        self.setColumnWidth(0, 330)
        for i in range(1, len(titel)):
            self.setColumnWidth(i, 105)
        if not zeilen:
            return
        if einsparung:
            staffeln.einsparung(zeilen)

        def zelle(it, z, j, w, art):
            m = z["menge"]
            if art == "prozent":
                it.setText(1 + 2 * j, _pct(w) if isinstance(w, (int, float)) else "")
            elif art == "summe_einheit":
                it.setText(1 + 2 * j, _z(w))
                it.setText(2 + 2 * j, _z(w * m) if isinstance(w, (int, float)) else "")
            else:
                it.setText(1 + 2 * j, _z(w / m, 3 if abs(w / m) < 1 else 2) if isinstance(w, (int, float)) else "")
                it.setText(2 + 2 * j, _z(w))
            for c in (1 + 2 * j, 2 + 2 * j):
                it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)

        def neu(eltern, titel, art, schl=None):
            it = QTreeWidgetItem([titel])
            it.setSizeHint(0, QSize(-1, ZEILENHOEHE))       # sonst stoßen die Zeilen aneinander
            (eltern.addChild if eltern is not None else self.addTopLevelItem)(it)
            if schl:
                it.setData(0, Qt.ItemDataRole.UserRole, schl)
            if art.startswith("summe"):
                f = it.font(0)
                f.setBold(True)
                for c in range(self.columnCount()):
                    it.setFont(c, f)
                    it.setBackground(c, QBrush(FARBE_SUMME))
            return it

        oben = neu(None, "Mengen", "info", "mengen")
        for titel, f in (("Bestellmenge", lambda z: f"{_z(z['menge'], 0)} {z.get('einheit') or ''}"),
                         ("Teile gesamt", lambda z: _z(z.get("teile"), 0)), ("Stangen", lambda z: _z(z.get("stangen"), 0))):
            it = neu(oben, titel, "info")
            for j, z in enumerate(zeilen):
                it.setText(2 + 2 * j, f(z))
                it.setTextAlignment(2 + 2 * j, Qt.AlignRight | Qt.AlignVCenter)
        self._schnittschema(neu, zeilen)
        self._zeiten(neu, zeilen)
        gruppe = None
        for schl, titel, f, art in ERGEBNIS:
            werte = [f(z) for z in zeilen]
            if schl not in IMMER and all(ohne_wert(w) for w in werte):
                continue
            if schl == "m_zuschlag":
                arten = {(_p(z).get("wirksam") or z.get("wirksam") or {}).get("mat_art") for z in zeilen if _p(z)}
                titel += " (auf Material nach Verlust" + (", €/Einheit" if EURO in arten else "") + ")"
            it = neu(gruppe if art == "kind" else None, titel, art, schl)
            if art != "kind":
                gruppe = it
            for j, (z, w) in enumerate(zip(zeilen, werte)):
                if isinstance(w, (int, float)):
                    zelle(it, z, j, w, art)
            if schl in ("fertigung", "ruesten"):            # Arbeitsschritte je Stufe
                namen = list(dict.fromkeys(n for z in zeilen for n, _, _ in _p(z).get(schl) or ()))
                for n in namen:
                    if n != "Laser schneiden" and all(ohne_wert(_liste(z, schl, n)) for z in zeilen):
                        continue
                    k = neu(it, n, "kind")
                    tipp = []
                    for j, z in enumerate(zeilen):
                        if _p(z):
                            zelle(k, z, j, _liste(z, schl, n), "kind")
                            tipp += [f"{z['schluessel']} {z['menge']}: {e}" for n2, _, e in _p(z)[schl] if n2 == n and e]
                    k.setToolTip(0, "\n".join(tipp))
        # Unterschied zum Preis je Einheit im Angebot (Hauptmenge): jede Stufe ist eine eigene Bestellung (B-3)
        if angebot and any(z.get("schluessel") in angebot for z in zeilen):
            it = neu(None, "Δ zum Angebotspreis je Einheit", "info", "delta")
            it.setToolTip(0, "Preis je Einheit der Stufe minus Preis je Einheit im Angebot (Hauptmenge). Jede Stufe "
                             "rechnet als eigener Auftrag mit allen Sätzen und Positionen der Stufe.")
            for j, z in enumerate(zeilen):
                ang, jetzt = angebot.get(z.get("schluessel")), z.get("preis_einheit")
                if isinstance(ang, (int, float)) and isinstance(jetzt, (int, float)):
                    d = jetzt - ang
                    it.setText(1 + 2 * j, f"{'+' if d > 0.005 else ''}{_z(d)} €")
                    it.setText(2 + 2 * j, f"{'+' if d > 0.005 else ''}{_z(100 * d / ang, 1)} %" if ang else "")
                    it.setToolTip(1 + 2 * j, f"Angebot {_z(ang)} €, Stufe {_z(jetzt)} € je Einheit")
        # Hinweise und Änderung zum vorherigen Stand
        if vorher:
            it = neu(None, "Änderung Preis je Einheit (zur letzten Eingabe)", "info", "aenderung")
            for j, z in enumerate(zeilen):
                alt, jetzt = vorher.get(z.get("stufe_id")), z.get("preis_einheit")
                if isinstance(alt, (int, float)) and isinstance(jetzt, (int, float)) and abs(jetzt - alt) >= 0.005:
                    it.setText(1 + 2 * j, f"{'+' if jetzt > alt else ''}{_z(jetzt - alt)} €")
                    it.setText(2 + 2 * j, f"{'+' if jetzt > alt else ''}{_z(100 * (jetzt - alt) / alt, 1)} %" if alt else "")
                    it.setToolTip(1 + 2 * j, f"vorher {_z(alt)} €, jetzt {_z(jetzt)} €")
        it = neu(None, "Hinweis", "info", "hinweis")
        for j, z in enumerate(zeilen):
            h = z.get("hinweis") or ""
            it.setText(1 + 2 * j, h)
            it.setToolTip(1 + 2 * j, h)
            if h.startswith(("FEHLER", "VERALTET", "WARNUNG")):
                it.setBackground(1 + 2 * j, QBrush(FARBE_STATUS["FEHLER"] if h.startswith(("FEHLER", "WARNUNG"))
                                                   else FARBE_STATUS["WARNUNG"]))
        for i in range(self.topLevelItemCount()):
            t = self.topLevelItem(i)
            t.setExpanded(t.data(0, Qt.ItemDataRole.UserRole) in self.offen)

    def _schnittschema(self, neu, zeilen):
        """Gruppe 'Schnittschema': je Abmessung Stangen × Lieferlänge und Ausnutzung (Spalte je Einheit) und die
        Stangenkosten inkl. Verschnitt (Spalte gesamt) der Stufe. Doppelklick öffnet das Schnittschema der Stufe."""
        schemata = [staffeln.schema_der_zeile(zeilen, z) for z in zeilen]
        if not any(schemata):
            return
        oben = neu(None, "Schnittschema (Stangen je Abmessung, Materialkosten inkl. Verschnitt)", "info", "schnitt")
        oben.setToolTip(0, "Doppelklick: Schnittplan der Stufe mit allen Stangen (Knopf „Schnittschema …“)")
        # je Gruppe (Abmessung + Stangenlänge des Angebots): andere Stangenlänge je Position = eigene Zeile
        namen = list(dict.fromkeys((schnitt_name(a), a["stange"]) for sch in schemata if sch for a in sch["abmessungen"]))
        mehrfach = {n for n, _ in namen if sum(1 for x, _ in namen if x == n) > 1}
        for j, sch in enumerate(schemata):
            if not sch:
                oben.setText(1 + 2 * j, "–")
                continue
            ab = sch["abmessungen"]
            oben.setText(1 + 2 * j, f"{sum(a['stangen'] for a in ab)} Stangen")
            oben.setText(2 + 2 * j, _z(sum(a["kosten"] or 0 for a in ab)))
            for c in (1 + 2 * j, 2 + 2 * j):
                oben.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
        for name, stange in namen:
            it = neu(oben, name + (f" · {_z(stange, 0)} mm" if name in mehrfach else ""), "kind")
            for j, sch in enumerate(schemata):
                a = next((a for a in (sch or {}).get("abmessungen", ())
                          if (schnitt_name(a), a["stange"]) == (name, stange)), None)
                if a is None:
                    continue
                it.setText(1 + 2 * j, laengen_kurz(a))
                it.setToolTip(1 + 2 * j, schnitt_tipp(a))
                it.setText(2 + 2 * j, _z(a["kosten"]))
                for c in (1 + 2 * j, 2 + 2 * j):
                    it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)

    def _zeiten(self, neu, zeilen):
        """Gruppe 'Zeiten' (Patrick 09.11.2026: Zeiten auch in den Staffeln): Laserzeit genutzt je Einheit und gesamt
        des Satzes bzw. der Position, dazu Maschinen-, Personal-, Arbeits- und Durchlaufzeit der ganzen Stufe."""
        kalk = [staffeln.kalkulation_der_zeile(zeilen, z) for z in zeilen]
        if not any(k and k.get("zeiten") for k in kalk):
            return
        summen = [rechnen.zeit_summen(k["zeiten"], k.get("teile")) if k and k.get("zeiten") else None for k in kalk]
        oben = neu(None, "Zeiten (Laserzeit je Einheit, Arbeitszeit der Stufe)", "info", "zeiten")
        oben.setToolTip(0, "Zeiten aus dem Mengenlauf der Stufe wie im Reiter Zeiten des Angebots; Doppelklick auf die "
                           "Stufe zeigt alle Arbeitsschritte (Reiter Zeiten im Fenster der Stufe)")
        werte = [("Laserzeit genutzt", "laser", lambda j: laserzeit(zeilen[j], kalk[j]))]
        for titel, n in (("Maschinenzeit der Stufe", "maschine_min"), ("davon Rüsten Maschine", "ruest_maschine_min"),
                         ("Personalzeit der Stufe", "personal_min"), ("Arbeitszeit gesamt der Stufe", "bearbeitung_min"),
                         ("Durchlaufzeit der Stufe", "durchlauf_min")):
            werte.append((titel, n, lambda j, n=n: (None, summen[j][n] if summen[j] else None)))
        for j, z in enumerate(zeilen):
            je, ges = laserzeit(z, kalk[j])
            if summen[j]:
                oben.setText(1 + 2 * j, rechnen.zeit_text(je) if je is not None else "")
                oben.setText(2 + 2 * j, rechnen.zeit_text(summen[j]["bearbeitung_min"]))
                for c in (1 + 2 * j, 2 + 2 * j):
                    oben.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
        for titel, schl, f in werte:
            paare = [f(j) for j in range(len(zeilen))]
            if schl not in ("laser", "maschine_min", "bearbeitung_min") and all(ohne_wert(g) for _, g in paare):
                continue
            it = neu(oben, titel, "kind", "zeit_" + schl)
            for j, (je, ges) in enumerate(paare):
                if je is not None:
                    it.setText(1 + 2 * j, rechnen.zeit_text(je))
                if ges is not None:
                    it.setText(2 + 2 * j, rechnen.zeit_text(ges))
                for c in (1 + 2 * j, 2 + 2 * j):
                    it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)

    def zeile(self, schl):
        """Eintrag einer Kostenposition (für Tests und Bildschirmfotos)."""
        for i in range(self.topLevelItemCount()):
            t = self.topLevelItem(i)
            if t.data(0, Qt.ItemDataRole.UserRole) == schl:
                return t
            for c in range(t.childCount()):
                if t.child(c).data(0, Qt.ItemDataRole.UserRole) == schl:
                    return t.child(c)
        return None


class Vergleich(QWidget):
    """Staffelkurve (Layout-Plan L22): Verkaufspreis netto je Einheit über die Mengen, je Satz bzw. Position ein
    eigenes Feld untereinander mit eigenem Maßstab (ein Satz zu 200 € und eine Position zu 5 € blieben in einem
    gemeinsamen Feld nicht lesbar). Die Mengen stehen in gleichen Abständen, die senkrechte Achse beginnt bei 0,
    damit der Preisrückgang nicht übertrieben wirkt."""
    FARBEN = stil.BALKEN_FARBEN
    OBEN = 24               # Titel
    RAND = (52, 20, 16, 30)     # je Feld: links, oben (Name), rechts, unten (Mengen)
    # Master-Prompt 21.11.2026, Punkt 5: Stückpreis, Gesamtpreis und Gewinn über die Menge (Auswahl über der Kurve)
    GROESSEN = (("preis_einheit", "VK netto je Einheit"), ("preis_gesamt", "Gesamtpreis netto"),
                ("gewinn_gesamt", "Gewinn gesamt"), ("marge", "Marge vom Warenwert [%]"))

    def __init__(self):
        super().__init__()
        self.reihen, self.mengen, self._zeilen, self._tipp_alle = [], [], [], ""
        self.groesse = "preis_einheit"
        self.mindestmarge = None
        self.setMinimumWidth(260)
        self.setMouseTracking(True)         # Wert des nächsten Punkts als Tooltip (U-04)

    @staticmethod
    def jeder(abstand, breite):
        """Bei engen Punkten nur jede k-te Beschriftung (U-04: ab ~10 Stufen überlappten Mengen und Preise)."""
        return max(1, int(-(-(breite + 4) // max(abstand, 1))))

    def punkt_bei(self, x, y, radius=12):
        """(Kennung, Menge, Wert) des Punkts nahe (x, y) oder None."""
        best = None
        for k, _, pk in self.punkte(self.width(), self.height()):
            for px, py, m, w in pk:
                d = (px - x) ** 2 + (py - y) ** 2
                if d <= radius ** 2 and (best is None or d < best[0]):
                    best = (d, k, m, w)
        return best[1:] if best else None

    def tipp(self, x, y):
        """Tooltip-Text am Punkt (x, y): Satz/Position, Menge und Wert, sonst die Übersicht aller Punkte."""
        p = self.punkt_bei(x, y)
        if p is None:
            return self._tipp_alle
        k, m, w = p
        return f"{self.name(k)} · {_z(m, 0)}: " + (f"{_z(w, 1)} %" if self.groesse == "marge" else f"{_z(w)} €")

    def mouseMoveEvent(self, e):
        from PySide6.QtWidgets import QToolTip
        pos = e.position() if hasattr(e, "position") else e.pos()
        QToolTip.showText(e.globalPosition().toPoint() if hasattr(e, "globalPosition") else e.globalPos(),
                          self.tipp(pos.x(), pos.y()), self)
        super().mouseMoveEvent(e)

    @staticmethod
    def wert(z, groesse):
        """Wert einer Staffelzeile für die Kurve (Marge in %), None ohne Preis."""
        if not isinstance(z.get("preis_einheit"), (int, float)):
            return None
        if groesse in ("preis_einheit", "preis_gesamt"):
            w = z.get(groesse)
        else:
            w = (z.get("preis") or {}).get(groesse)
            if groesse == "marge" and isinstance(w, (int, float)):
                w = 100 * w
        return w if isinstance(w, (int, float)) else None

    def groesse_setzen(self, groesse):
        self.groesse = groesse
        self.setzen(self._zeilen)

    def setzen(self, zeilen):
        self._zeilen = list(zeilen or [])
        reihen = {}
        mm = set()
        for z in self._zeilen:
            w = self.wert(z, self.groesse)
            if w is not None:
                reihen.setdefault((z.get("einheit"), z["schluessel"]), []).append((z["menge"], w))
                m = (z.get("preis") or {}).get("mindestmarge")
                if m:
                    mm.add(m)
        self.mindestmarge = 100 * max(mm) if self.groesse == "marge" and mm else None
        self.reihen = [(k, sorted(v)) for k, v in reihen.items()]
        self.mengen = sorted({m for _, punkte in self.reihen for m, _ in punkte})
        self._tipp_alle = "\n".join(f"{self.name(k)}: " + ", ".join(f"{_z(m, 0)} × {_z(w)} €" for m, w in punkte)
                                     for k, punkte in self.reihen)
        self.setToolTip(self._tipp_alle)
        self.update()

    @staticmethod
    def name(kennung):
        einheit, schl = kennung
        return f"{'Satz' if einheit == 'Satz' else 'Pos.'} {schl}"

    def punkte(self, breite, hoehe):
        """Je Reihe ihr Feld und ihre Bildpunkte: [(Kennung, (oben, unten, Höchstwert), [(x, y, Menge, Preis)])]."""
        li, ob, re, un = self.RAND
        je = (hoehe - self.OBEN) / max(1, len(self.reihen))
        aus = []
        for r, (k, pk) in enumerate(self.reihen):
            top = self.OBEN + r * je
            y0, y1 = top + ob, top + je - un
            maxp = max([w for _, w in pk] + [0.01] + ([self.mindestmarge] if self.mindestmarge else []))
            n = len(pk)
            aus.append((k, (y0, y1, maxp), [(li + (breite - li - re) * (i + 0.5) / n,
                                              y1 - (y1 - y0) * w / (maxp * 1.15), m, w)
                                             for i, (m, w) in enumerate(pk)]))
        return aus

    def paintEvent(self, _):
        from PySide6.QtGui import QPen
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), stil.farbe("#FFFFFF"))
        text, grau, linie = stil.farbe(stil.TEXT), stil.farbe(stil.TEXT_GRAU), stil.farbe(stil.LINIE)
        p.setPen(text)
        titel = dict(self.GROESSEN).get(self.groesse, "")
        p.drawText(QRectF(8, 4, self.width() - 16, 18), Qt.AlignLeft, f"Staffelkurve: {titel}")
        einheit = " %" if self.groesse == "marge" else " €"
        if not self.reihen:
            p.setPen(grau)
            p.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignCenter, "noch keine Staffelpreise")
            return
        li, _, re, _ = self.RAND
        rechts = self.width() - re
        for i, (k, (y0, y1, maxp), pk) in enumerate(self.punkte(self.width(), self.height())):
            farbe = QColor(stil.umsetzen(self.FARBEN[i % len(self.FARBEN)]))
            p.setPen(text)
            p.drawText(QRectF(8, y0 - 18, self.width() - 16, 16), Qt.AlignLeft | Qt.AlignVCenter, self.name(k))
            p.setPen(linie)
            p.drawLine(int(li), int(y1), int(rechts), int(y1))
            p.setPen(grau)
            p.drawText(QRectF(0, y1 - 9, li - 6, 18), Qt.AlignRight | Qt.AlignVCenter, "0")
            y_max = y1 - (y1 - y0) / 1.15            # Höhe des größten Preises: feine Hilfslinie mit Wert
            p.setPen(QPen(linie, 1, Qt.DotLine))
            p.drawLine(int(li), int(y_max), int(rechts), int(y_max))
            p.setPen(grau)
            p.drawText(QRectF(0, y_max - 9, li - 6, 18), Qt.AlignRight | Qt.AlignVCenter, _z(maxp, 0))
            fm = p.fontMetrics()
            abstand = (pk[1][0] - pk[0][0]) if len(pk) > 1 else self.width()
            k_menge = self.jeder(abstand, max(fm.horizontalAdvance(_z(m, 0)) for _, _, m, _ in pk))
            for j, (px, _, m, _) in enumerate(pk):
                if (len(pk) - 1 - j) % k_menge == 0:     # vom letzten Punkt aus jede k-te Menge
                    p.drawText(QRectF(px - 30, y1 + 2, 60, 14), Qt.AlignHCenter, _z(m, 0))
            if self.mindestmarge:          # Mindestmarge als rote gestrichelte Linie
                y_mm = y1 - (y1 - y0) * self.mindestmarge / (maxp * 1.15)
                p.setPen(QPen(stil.farbe(stil.ROT), 1, Qt.DashLine))
                p.drawLine(int(li), int(y_mm), int(rechts), int(y_mm))
                p.drawText(QRectF(li + 2, y_mm - 15, 140, 14), Qt.AlignLeft, f"Mindestmarge {_z(self.mindestmarge, 1)} %")
            p.setPen(QPen(farbe, 2))
            for (x1, ya, _, _), (x2, yb, _, _) in zip(pk, pk[1:]):
                p.drawLine(int(x1), int(ya), int(x2), int(yb))
            p.setBrush(farbe)
            p.setPen(Qt.NoPen)
            for px, py, _, _ in pk:
                p.drawEllipse(QRectF(px - 3, py - 3, 6, 6))
            schilder = [f"{_z(w, 1 if einheit == ' %' else 2)}{einheit}" for _, _, _, w in pk]
            k_wert = self.jeder(abstand, max(fm.horizontalAdvance(t) + 6 for t in schilder))
            belegt = []                 # vom letzten Punkt aus: kein Schild über einem schon gezeichneten
            for j in range(len(pk) - 1, -1, -1):    # Preis über dem Punkt, auf hellem Grund über der Linie
                if (len(pk) - 1 - j) % k_wert:         # eng: nur jeder k-te (ab dem letzten), Rest im Tooltip
                    continue
                px, py, _, w = pk[j]
                t = schilder[j]
                b = fm.horizontalAdvance(t) + 6
                # nach rechts fallende Linie: Schild rechts oberhalb des Punkts, sonst mittig darüber
                x = px + 4 if j + 1 < len(pk) and pk[j + 1][1] > py else px - b / 2
                x = min(max(x, 2), self.width() - b - 2)
                r = QRectF(x, py - 19, b, 15)
                if any(r.intersects(q) for q in belegt):
                    continue
                belegt.append(r)
                p.setPen(Qt.NoPen)
                p.setBrush(stil.farbe("#FFFFFF"))
                p.drawRoundedRect(r, 3, 3)
                p.setPen(text)
                p.drawText(r, Qt.AlignCenter, t)
        p.setPen(grau)
        p.drawText(QRectF(li, self.height() - 14, rechts - li, 14), Qt.AlignRight, "Menge")


class StufenVergleich(QWidget):
    """Reiter Vergleich (C-2026-005 P6-E): Stufen als Spalten, Kennzahlen als Zeilen, Unterschied zur Bezugsstufe in
    € und % (Marge in Prozentpunkten). Nur gespeicherte Ergebnisse, fehlende Werte als „–“ mit Grund
    (staffel_vergleich)."""

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        oben = QHBoxLayout()
        oben.addWidget(QLabel("Unterschiede zu:"))
        self.bezug = QComboBox()
        self.bezug.setToolTip("Bezugsstufe: die anderen Stufen zeigen ihren Unterschied dazu in € und %")
        self.bezug.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.bezug.currentIndexChanged.connect(lambda _i: self._fuellen())
        oben.addWidget(self.bezug)
        self.info = QLabel("Nur gespeicherte Staffelergebnisse, nichts geschätzt: ohne Preis steht „–“ mit Grund.")
        self.info.setStyleSheet(f"color:{stil.TEXT_GRAU}")
        oben.addWidget(self.info, 1)
        lay.addLayout(oben)
        self.tabelle = QTableWidget(0, 0)
        self.tabelle.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabelle.setAlternatingRowColors(True)
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.horizontalHeader().setDefaultAlignment(Qt.AlignCenter | Qt.TextWordWrap)
        self.tabelle.horizontalHeader().setMinimumHeight(40)
        lay.addWidget(self.tabelle, 1)
        self.daten = dict(spalten=[], zeilen=[])

    def setzen(self, daten):
        self.daten = daten or dict(spalten=[], zeilen=[])
        alt = self.bezug.currentData()
        self.bezug.blockSignals(True)
        self.bezug.clear()
        for sp in self.daten["spalten"]:
            self.bezug.addItem(sp["titel"].replace("\n", " · "), sp["id"])
        i = self.bezug.findData(alt)
        self.bezug.setCurrentIndex(i if i >= 0 else 0)
        self.bezug.blockSignals(False)
        self._fuellen()

    @staticmethod
    def _text(w, art):
        from . import staffel_vergleich as sv
        if art == sv.PROZENT:
            return _pct(w)
        return _z(w) if art == sv.EURO else str(w)

    def _fuellen(self):
        from . import staffel_vergleich as sv
        spalten, zeilen = self.daten["spalten"], self.daten["zeilen"]
        b = max(self.bezug.currentIndex(), 0)
        t = self.tabelle
        t.clear()
        t.setColumnCount(len(spalten) + 1)        # Spalte 0: Kennzahl, danach je Stufe eine Spalte
        t.setRowCount(len(zeilen))
        t.setHorizontalHeaderLabels(["Kennzahl"] + [sp["titel"] + ("\n(Bezug)" if c == b else "")
                                                    for c, sp in enumerate(spalten)])
        for r, z in enumerate(zeilen):
            kz = QTableWidgetItem(z["titel"])
            kz.setToolTip(z.get("tipp") or "")
            kz.setForeground(QBrush(QColor(stil.TEXT_GRAU)))
            t.setItem(r, 0, kz)
            for c, w in enumerate(z["werte"]):
                g = z["gruende"][c]
                if z["art"] in (sv.EURO, sv.PROZENT) and sv._zahl(w) is None:
                    it = QTableWidgetItem(sv.STRICH + (f"  {g}" if g else ""))
                    it.setForeground(QBrush(QColor(stil.TEXT_GRAU)))
                    it.setToolTip(g or "")
                elif z["art"] in (sv.EURO, sv.PROZENT):
                    text = self._text(w, z["art"])
                    ref = z["werte"][b] if b < len(z["werte"]) else None
                    d, rel = sv.unterschied(w, ref, z["art"]) if c != b else (None, None)
                    if d is not None:
                        if z["art"] == sv.PROZENT:
                            text += f"\n{'+' if d >= 0 else '−'}{_z(abs(100 * d), 1)} Pp."
                        else:
                            text += f"\n{'+' if d >= 0 else '−'}{_z(abs(d))} €" + (
                                f" · {'+' if rel >= 0 else '−'}{_z(abs(100 * rel), 1)} %" if rel is not None else "")
                    it = QTableWidgetItem(text)
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                else:
                    it = QTableWidgetItem(str(w))
                if c == b:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                t.setItem(r, c + 1, it)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        t.setColumnWidth(0, 250)
        for c in range(len(spalten)):
            t.setColumnWidth(c + 1, 180)
        t.resizeRowsToContents()

    def werte(self, titel):
        """{Spaltentitel: Zellentext} der Zeile titel (Tests, Bildschirmfotos)."""
        r = next(i for i, z in enumerate(self.daten["zeilen"]) if z["titel"] == titel)
        return {sp["titel"]: (self.tabelle.item(r, c + 1).text() if self.tabelle.item(r, c + 1) else "")
                for c, sp in enumerate(self.daten["spalten"])}


def Kennzahlen():
    """Kennzahlenkopf über der Stufentabelle (C-2026-010 Paket B, U-06): Stufen, aktuell, veraltet, Fehler und die
    Spannen von Gesamt netto, Gewinn und Marge über die Stufen. Ergebnis: kennzahlleiste mit setzen([(Titel, Wert,
    Art)]); Art ok/warnung/fehler färbt den Wert."""
    from .bausteine import kennzahlleiste
    titel = ("Stufen", "Aktuell", "Veraltet", "Fehler", "Gesamt netto", "Gewinn", "Marge")
    leiste = kennzahlleiste([(t, t, "–") for t in titel])
    leiste.setToolTip("Gewinn inkl. Mindestpreis, Rabatt und Rundung (wie im Reiter Vergleich); Spannen von der "
                      "kleinsten bis zur größten Stufe, nur aktuelle Stufen")
    farben = {"ok": stil.GRUEN, "warnung": stil.GELB_TEXT, "fehler": stil.ROT}

    def setzen(werte):
        leiste.stand = {t: w for t, w, _ in werte}
        for t, w, art in werte:
            lbl = leiste.werte[t]
            lbl.setText(w)
            lbl.setStyleSheet(f"color: {stil.umsetzen(farben[art])};" if art in farben else "")
    leiste.setzen, leiste.stand = setzen, {}
    return leiste


class _Bote(QObject):
    """Bringt das Ergebnis des Hintergrundlaufs in den Programmablauf zurück."""
    fertig = Signal(int, object, object)


# ------------------------------------------------------------------ Reiter
class StaffelSeite(QWidget):
    KUERZEL = {"neu": "neu", "loeschen": ("loeschen", "ansicht")}     # Tastenkürzel, siehe tastatur.py

    def __init__(self, seite):
        super().__init__()
        self.s = seite
        self.modell = StufenModell(self)
        self.ansicht = QTableView()
        self.ansicht.setModel(self.modell)
        self.ansicht.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.ansicht.verticalHeader().setDefaultSectionSize(22)
        self.ansicht.horizontalHeader().setStretchLastSection(True)
        self.ansicht.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.ansicht.doubleClicked.connect(lambda i: self.bearbeiten(i.row()))
        for i, breite in enumerate((110, 150, 260, 220, 100, 85, 100, 90, 65, 150, 200, 130, 90)):     # „Stufe 2 · -S2“
            self.ansicht.setColumnWidth(i, breite)
        AutoGroesse(self.ansicht)        # Breite und Höhe passend zum Inhalt (spaltenbreite.py)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.baum = ErgebnisBaum()
        self.vergleich = Vergleich()
        self.knoepfe = {}
        from .fluss import FlussLayout      # bricht um statt dem maximierten Fenster Breite aufzuzwingen (20.11.2026)
        leiste = FlussLayout()
        self.einzel_knopf = self.einzel_menue = None
        for text, ziel in (("Neue Stufe …", self.neu), ("Standard-Staffeln", self.standard),
                           ("Abrufstufen anlegen", self.abrufstufen),
                           ("Stufe bearbeiten …", self.bearbeiten),
                           ("Stufen löschen", self.loeschen), ("Staffelpreise rechnen", self._rechnen_knopf),
                           ("Schnittschema …", self.schnittschema),
                           ("Als Einzelangebot erstellen", self.einzelangebot_erstellen),
                           ("Einzelangebot öffnen", self.einzelangebot_oeffnen),
                           ("Neue Fassung aus Stufe", lambda: self.einzelangebot_erstellen(neue_fassung=True)),
                           ("PDF der Stufe", self.einzelangebot_pdf),
                           ("E-Mail der Stufe …", self.einzelangebot_mail),
                           ("Stufe beauftragen …", self.stufe_beauftragen)):
            if text in EINZEL_MENUE:    # Einzelangebot der Stufe: ein Knopf mit Menü, damit die Leiste bei
                if self.einzel_menue is None:       # Laptop-Breite nicht umbricht und das Ergebnis Platz behält
                    self.einzel_knopf = QToolButton()
                    self.einzel_knopf.setText("Einzelangebot ▾")
                    self.einzel_knopf.setToolTip("Stufe als eigenes Angebot: erstellen, öffnen, neue Fassung …")
                    self.einzel_knopf.setPopupMode(QToolButton.InstantPopup)
                    self.einzel_menue = QMenu(self.einzel_knopf)
                    self.einzel_menue.setToolTipsVisible(True)
                    self.einzel_knopf.setMenu(self.einzel_menue)
                    leiste.addWidget(self.einzel_knopf)
                b = self.einzel_menue.addAction(text)
                b.triggered.connect(lambda _=False, ziel=ziel: ziel())
            elif text == "Staffelpreise rechnen":     # U-08: Klick rechnet nur Veraltetes, Menü alle neu
                b = QToolButton()
                b.setText(text)
                b.setPopupMode(QToolButton.MenuButtonPopup)
                b.setToolButtonStyle(Qt.ToolButtonTextOnly)
                b.clicked.connect(lambda _=False, ziel=ziel: ziel())
                m = QMenu(b)
                m.addAction("Alle Stufen neu rechnen").triggered.connect(lambda _=False: self.rechnen(alle=True))
                b.setMenu(m)
                b.setToolTip("Rechnet die Stufen, die nicht mehr zu Angebot, Mengen oder Stammdaten passen (aktuelle "
                             "bleiben, wie sie sind – gleiches Ergebnis, schneller). Pfeil: „Alle Stufen neu rechnen“.")
                leiste.addWidget(b)
            else:
                b = QPushButton(text)
                b.clicked.connect(lambda _=False, ziel=ziel: ziel())
                leiste.addWidget(b)
            self.knoepfe[text] = b
        self.knoepfe["Standard-Staffeln"].setToolTip(
            "Je Faktor aus Einstellungen → Angebot („Standard-Staffeln“) eine Stufe mit Menge des Angebots × Faktor. "
            "Angelegt werden sie nur mit diesem Knopf; gerechnet werden sie danach automatisch.")
        # OFFER-004: eigene Zeile unter der Tabelle (die Leiste oben ist bei 1280 px voll)
        self.knoepfe["Sinnvolle Stufen …"] = QPushButton("Sinnvolle Stufen …")
        self.knoepfe["Sinnvolle Stufen …"].clicked.connect(lambda: self.sinnvolle_stufen())
        self.knoepfe["Sinnvolle Stufen …"].setToolTip(
            "Rechnet das Angebot probeweise mit Menge × 2, 3, 5, 10, 20, 50 und zeigt, wo der Stückpreis spürbar "
            "sinkt, wo Rüsten und Programmierung unter 5 % fallen und wie viele Teile ohne weitere Stange passen. "
            "Angelegt werden nur die Zeilen, die du anhakst.")
        # Zusatzarbeiten je Staffel (16.12.2026): Preise aller Stufen in einer Tabelle (eigene Zeile, Leiste ist voll)
        self.knoepfe["Zusatzarbeiten je Stufe …"] = QPushButton("Zusatzarbeiten je Stufe …")
        self.knoepfe["Zusatzarbeiten je Stufe …"].clicked.connect(lambda: self.zusatz_matrix())
        self.knoepfe["Zusatzarbeiten je Stufe …"].setToolTip(
            "Preise der Zusatzarbeiten (Verzinken, Pulvern, Entgraten …) und Gewinde in allen Stufen auf einen Blick: eintragen "
            "oder ein Lieferantenangebot mit Strg+V einfügen; leer = wie Hauptangebot.")
        self.knoepfe["Abrufstufen anlegen"].setToolTip(
            "Abruf-/Rahmenangebot: je größerem Abruf (Mitte und größter Abruf) eine Stufe mit den Mengen des Angebots "
            "× Abrufmenge ÷ kleinster Abruf, ohne Musterteile. Programmierung und Muster bleiben auf die Jahresmenge "
            "des Angebots verteilt.")
        self.knoepfe["Als Einzelangebot erstellen"].setToolTip(
            "Aus der markierten Stufe ein eigenes Angebot mit Nummer …-S1, -S2 … machen (C-2026-005): Kopf mit allen "
            "Werten der Stufe, Positionen mit ihren Mengen. Angelegt wird nur, wenn jeder Preis auf den Cent dem "
            "Staffelpreis entspricht. Danach PDF, Mail, Vorgang und Auftrag wie bei jedem Angebot.")
        self.knoepfe["Einzelangebot öffnen"].setToolTip("Das Einzelangebot der markierten Stufe öffnen")
        self.knoepfe["PDF der Stufe"].setToolTip(
            "Angebots-PDF des Einzelangebots der markierten Stufe erzeugen (öffnet das Einzelangebot; ohne "
            "Einzelangebot erst „Als Einzelangebot erstellen“)")
        self.knoepfe["E-Mail der Stufe …"].setToolTip(
            "E-Mail mit dem PDF des Einzelangebots der markierten Stufe vorbereiten, wie im Angebot selbst")
        self.knoepfe["Stufe beauftragen …"].setToolTip(
            "Nur die markierte Stufe in einen Auftrag übernehmen: ihr Einzelangebot (wird bei Bedarf erst erstellt) "
            "bekommt den Vorgang Beauftragt mit Auftragsnummer und Liefertermin. Hauptangebot und andere Stufen "
            "bleiben unverändert; ist schon eine Stufe beauftragt, kommt eine Rückfrage.")
        self.knoepfe["Neue Fassung aus Stufe"].setToolTip(
            "Neue Fassung des Einzelangebots (…-S2-2) mit dem aktuellen Stand von Hauptangebot und Stufe; die "
            "bisherige Fassung gilt als ersetzt")
        self.knoepfe["Schnittschema …"].setToolTip(
            "Schnittplan je Stufe: Stangen je Abmessung, Verschnitt, €/m und Materialkosten – daraus kommt der "
            "Materialpreis der Staffel")
        self.baum.itemDoubleClicked.connect(self._baum_doppelklick)
        leiste.addStretch(1)
        self.hinweis = hilfe.Hinweis("Je Zeile eine Stufe, gerechnet wie ein eigener Auftrag: alle Sätze und "
                                     "Positionen mit Menge zusammen. Doppelklick öffnet die Stufe mit Einstellungen, "
                                     "Materialpreisen und Mengen sowie Kalkulation, Zeiten und wirksamen Werten. "
                                     "Leere Werte nehmen den Wert des Angebots.",
                                     getattr(self.s, "db", None), "staffeln")
        aufklappen = QPushButton("Alle aufklappen")
        aufklappen.clicked.connect(lambda: self.baum.expandAll())
        # U-03: bei vielen Stufen zeigt die Kostenmatrix nur Stufe 1 (Bezug) und die markierte Stufe
        self.matrix_alle = QCheckBox("Alle Stufen in der Kostenmatrix")
        self.matrix_alle.setToolTip(f"Ab {MATRIX_MAX + 1} Stufen zeigt die Kostenmatrix nur Stufe 1 und die oben "
                                    "markierte Stufe; mit Haken alle nebeneinander. Alle Stufen auf einen Blick: "
                                    "Unterreiter Übersicht und Vergleich.")
        self.matrix_alle.toggled.connect(lambda _: self.matrix_zeigen())
        unten = QWidget()
        ul = QVBoxLayout(unten)
        ul.setContentsMargins(0, 0, 0, 0)
        zeile = QHBoxLayout()
        zeile.addWidget(self.info, 1)
        zeile.addWidget(self.matrix_alle)
        zeile.addWidget(self.knoepfe["Sinnvolle Stufen …"])
        zeile.addWidget(self.knoepfe["Zusatzarbeiten je Stufe …"])
        zeile.addWidget(aufklappen)
        ul.addLayout(zeile)
        quer = QSplitter(Qt.Horizontal)
        quer.addWidget(self.baum)
        kurve = QWidget()
        kl = QVBoxLayout(kurve)
        kl.setContentsMargins(0, 0, 0, 0)
        self.kurve_wahl = QComboBox()
        for schl, titel in Vergleich.GROESSEN:
            self.kurve_wahl.addItem(titel, schl)
        self.kurve_wahl.setToolTip("Was die Staffelkurve zeigt: Stückpreis, Gesamtpreis, Gewinn oder Marge je Menge")
        self.kurve_wahl.currentIndexChanged.connect(lambda _i: self.vergleich.groesse_setzen(self.kurve_wahl.currentData()))
        kl.addWidget(self.kurve_wahl)
        kl.addWidget(self.vergleich, 1)
        quer.addWidget(kurve)
        quer.setStretchFactor(0, 4)
        quer.setStretchFactor(1, 1)
        quer.setSizes([900, 280])
        # Ergebnis in Unterreitern (Patrick 09.11.2026): Kosten wie bisher, Stangen = Stangenoptimierung der
        # markierten Stufe direkt im Reiter, daneben die des Angebots
        self.ergebnis_reiter = QTabWidget()
        self.ergebnis_reiter.setDocumentMode(True)
        self.ergebnis_reiter.addTab(quer, "Kosten")
        stangen = QWidget()
        sl = QVBoxLayout(stangen)
        sl.setContentsMargins(0, 4, 0, 0)
        self.stangen_titel = QLabel()
        sl.addWidget(self.stangen_titel)
        self.stangen = StangenAnzeige(self)
        sl.addWidget(self.stangen, 1)
        self.ergebnis_reiter.addTab(stangen, "Stangen")
        # Übersicht (24.11.2026): Staffelstufen nebeneinander verglichen, mit Gegenprobe zur Angebotskalkulation
        self.uebersicht = UebersichtTabelle()
        self.ergebnis_reiter.addTab(self.uebersicht, "Übersicht")
        # Vergleich (C-2026-005 P6-E): Stufen nebeneinander, Unterschiede zur Bezugsstufe in € und %
        self.stufen_vergleich = StufenVergleich()
        self.ergebnis_reiter.addTab(self.stufen_vergleich, "Vergleich")
        self.ergebnis_reiter.currentChanged.connect(lambda _: self.stangen_zeigen())
        self.ergebnis_reiter.currentChanged.connect(lambda _: self.vergleich_zeigen())
        self.ansicht.selectionModel().currentRowChanged.connect(lambda *_: self.stangen_zeigen())
        self.ansicht.selectionModel().currentRowChanged.connect(lambda *_: self.matrix_zeigen(nur_auswahl=True))
        ul.addWidget(self.ergebnis_reiter, 1)
        # Kennzahlenkopf (U-06) kostet Höhe: die Tabelle darf dafür im kleinsten Fenster schrumpfen, damit das
        # maximierte Hauptfenster bei 1280×720 nicht wächst (test_fenster_maximiert); tabelle_hoehe() setzt
        # die eigentliche Höhe.
        self.ansicht.setMinimumHeight(12)
        self.teiler = QSplitter(Qt.Vertical)          # Stufen oben (wenige Zeilen), Ergebnis bekommt den Platz
        self.teiler.addWidget(self.ansicht)
        self.teiler.addWidget(unten)
        self.teiler.setStretchFactor(0, 0)
        self.teiler.setStretchFactor(1, 1)
        self.teiler.setSizes([150, 600])
        self.kennzahlen = Kennzahlen()          # U-06: Zustand und Spannen auf einen Blick
        lay = QVBoxLayout(self)
        lay.addWidget(self.hinweis)
        lay.addLayout(leiste)
        lay.addWidget(self.kennzahlen)
        lay.addWidget(self.teiler, 1)
        self.zeilen, self.vorher, self._angebot, self._hoehe_zeilen = [], {}, None, None
        self._lauf, self._laeuft = 0, False
        self.abgebrochen = False        # letzte Berechnung abgebrochen (Zustand je Stufe, U-10)
        self.im_stummen = False         # Tests: Hintergrundlauf auch ohne Fenster (stummer Modus)
        self._bote = _Bote()
        self._bote.fertig.connect(self._hintergrund_fertig)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._hintergrund_starten)

    # -------------------------------------------------------------- Anzeige
    def setzen(self):
        """Nach dem Laden des Angebots: Stufen, Preise (ohne neuen Mengenlauf) und Stand anzeigen."""
        self.stand()

    def _args(self):
        s = self.s
        tab = dict(s.tabellen, blech=s.blech_daten) if getattr(s, "blech_daten", None) else s.tabellen
        if getattr(s, "drehfraes_einst", None) is not None:
            tab = dict(tab, drehfraes=s.drehfraes_einst)
        return s.kopf, s.positionen, s.stufen, s.k, tab, s.einst

    def _daten(self):
        return getattr(self.s, "stufen_daten", None)

    def kennung(self):
        return staffeln.kennung(*self._args(), stufen_daten=self._daten())

    def anzahl_veraltet(self):
        return staffeln.veraltet(self.s.kopf.get("staffelpreise"), *self._args(), stufen_daten=self._daten())

    def nummer(self, stufe):
        return staffeln.stufe_nummern(self._daten()).get(stufe.get("id"), "")

    def stand(self, speichern=False):
        """Preisschicht auf die gespeicherten Mengenläufe anwenden, anzeigen; speichern: Ergebnis sichern."""
        sp = self.s.kopf.get("staffelpreise")
        alt = (sp or {}).get("zeilen") or []
        self.zeilen = staffeln.rechnen_alle(*self._args(), alt=alt, ohne_lauf=True, stufen_daten=self._daten()) \
            if staffeln.gueltige(self.s.stufen) else []
        daten = list(self._daten() or [])
        self.einzel = self._einzelangebote(daten)
        self.modell.setzen(daten, self.einzel)
        self.knoepfe["Abrufstufen anlegen"].setVisible(abruf.aktiv(self.s.kopf))
        offen = self.anzahl_veraltet()
        if speichern and sp and not offen:
            self.speichern(self.zeilen, am=sp.get("am"))
        try:
            angebot = angebotspreise(self.s.positionen, self.s._rechnung()[0]) if self.zeilen else None
        except (ValueError, TypeError, KeyError):         # unvollständiges Angebot: ohne Vergleich
            angebot = None
        self._angebot = angebot
        self.matrix_zeigen()
        self.tabelle_hoehe()
        self.uebersicht.setzen(self.zeilen)
        self.vergleich.setzen(self.zeilen)
        self.stangen_zeigen()
        self.vergleich_zeigen()
        if not staffeln.gueltige(self.s.stufen):
            text, farbe = "Keine Mengenstufen eingetragen.", "#5F6B7A"
        elif not sp:
            text, farbe = "Staffelpreise noch nicht gerechnet – bitte „Staffelpreise rechnen“.", "#7A5A00"
        elif offen:
            text = f"VERALTET – {offen} Stufe(n) passen nicht mehr zu Angebot, Mengen oder Stammdaten" + (
                " und werden gleich neu gerechnet …" if self.laeuft() else
                ". Sie werden automatisch neu gerechnet (spätestens vor dem Angebots-PDF)." if self.automatisch()
                else ". Ohne Preis nicht im Angebot – „Staffelpreise rechnen“.")
            farbe = "#B42318"
        else:
            text, farbe = f"Staffelpreise aktuell (Mengenlauf {_zeit(sp.get('am'))}).", "#1E6B34"
        fehler = sum(1 for z in self.zeilen if str(z.get("hinweis") or "").startswith("FEHLER"))
        if fehler:
            text += f" {fehler} Stufe(n) mit FEHLER – ohne Preis, nicht im Angebot."
            farbe = "#B42318" if not offen else farbe
        self.info.setText(f"<b style='color:{farbe}'>{text}</b>")
        self.kennzahlen.setzen(self.kennzahlen_werte(offen, fehler))

    def kennzahlen_werte(self, offen, fehler):
        """Kopfzeile (U-06): [(Titel, Wert, Art)] – Art farbe: ok, warnung, fehler oder ''."""
        daten = self.modell.daten
        b = [self.modell.betraege(st)[0] for st in daten]
        b = [x for x in b if x]

        def spanne(werte, f):
            werte = [w for w in werte if w is not None]
            if not werte:
                return "–"
            lo, hi = min(werte), max(werte)
            return f(lo) if abs(hi - lo) < 5e-7 else f"{f(lo)} – {f(hi)}"
        laeuft = offen and self.laeuft()
        return [("Stufen", str(len(daten)), ""),
                ("Aktuell", str(len(b)), "ok" if daten and len(b) == len(daten) else ""),
                ("Veraltet", "wird gerechnet …" if laeuft else str(offen), "warnung" if offen else ""),
                ("Fehler", str(fehler), "fehler" if fehler else ""),
                ("Gesamt netto", spanne([x["netto"] for x in b], lambda w: f"{_z(w)} €"), ""),
                ("Gewinn", spanne([x["gewinn"] for x in b], lambda w: f"{_z(w)} €"), ""),
                ("Marge", spanne([x["marge"] for x in b], _pct), "")]

    def matrix_zeigen(self, nur_auswahl=False):
        """Kostenmatrix füllen: bis MATRIX_MAX Stufen alle, darüber Stufe 1 und die markierte (U-03).
        nur_auswahl: Aufruf beim Markieren – nur nötig, wenn die Matrix gerade gefiltert ist."""
        ids = list(dict.fromkeys(z.get("stufe") for z in self.zeilen))
        viele = len(ids) > MATRIX_MAX
        self.matrix_alle.setVisible(viele)
        if nur_auswahl and (not viele or self.matrix_alle.isChecked()):
            return
        zeilen = self.zeilen
        if viele and not self.matrix_alle.isChecked():
            staffeln.einsparung(self.zeilen)            # Einsparung gegenüber der kleinsten Menge aller Stufen
            i = self.ansicht.currentIndex()
            daten = self.modell.daten
            markiert = daten[i.row()].get("id") if i.isValid() and 0 <= i.row() < len(daten) else None
            zeige = {ids[0], markiert}
            zeilen = [z for z in self.zeilen if z.get("stufe") in zeige]
        self.baum.setzen(zeilen, self.vorher, self._angebot, einsparung=zeilen is self.zeilen)

    def tabelle_hoehe(self):
        """Stufentabelle so hoch wie ihre Zeilen, höchstens MAX_ZEILEN_TABELLE (U-01); nur wenn sich die Anzahl
        ändert, damit ein von Hand gezogener Teiler bleibt."""
        n = min(max(len(self.modell.daten), 3), MAX_ZEILEN_TABELLE)
        if n == self._hoehe_zeilen:
            return
        self._hoehe_zeilen = n
        kopf = self.ansicht.horizontalHeader().sizeHint().height()
        hoehe = kopf + n * self.ansicht.verticalHeader().defaultSectionSize() + 2 * self.ansicht.frameWidth() + 18
        gesamt = sum(self.teiler.sizes()) or 750
        self.teiler.setSizes([hoehe, max(gesamt - hoehe, 300)])

    def _einzelangebote(self, daten):
        """{Stufen-ID: gültiges Einzelangebot} mit einer Abfrage, und nur wenn eine Stufe schon eine Kennung hat
        (Hauptangebote ohne Einzelangebote: keine zusätzliche Abfrage)."""
        if not any(st.get("kennung") for st in daten) or not getattr(self.s, "id", None):
            return {}
        return {e["stufe_id"]: e for e in self.s.db.staffel_einzelangebote(self.s.id)
                if e.get("stufe_id") is not None and not e.get("ersetzt_durch")}

    def vergleich_daten(self):
        """Daten des Reiters Vergleich (staffel_vergleich.vergleich): nur gespeicherte Ergebnisse; Nummer und Status
        der Einzelangebote wie in der Tabelle der Stufen (eine Abfrage je Stand)."""
        from . import staffel_vergleich
        daten = list(self._daten() or [])
        einzel = self._einzelangebote(daten)
        kontexte = {st["id"]: staffeln.stufe_kontext(self.s.kopf, st) for st in daten}
        return staffel_vergleich.vergleich(daten, self.zeilen, kontexte, einzel)

    def vergleich_zeigen(self, immer=False):
        """Unterreiter Vergleich füllen; nur wenn er offen ist (immer=True: trotzdem, für Tests)."""
        if not immer and self.ergebnis_reiter.currentWidget() is not self.stufen_vergleich:
            return
        self.stufen_vergleich.setzen(self.vergleich_daten())

    def stangen_zeigen(self, immer=False):
        """Unterreiter Stangen: Stangenoptimierung der markierten Stufe (sonst der ersten). Gerechnet wird nur,
        wenn der Unterreiter offen ist (immer=True: trotzdem, für Tests)."""
        if not immer and self.ergebnis_reiter.currentIndex() != 1:
            return
        daten = self.modell.daten
        i = self.ansicht.currentIndex()
        r = i.row() if i.isValid() and 0 <= i.row() < len(daten) else 0
        stufe = daten[r] if daten else None
        z = next((z for z in self.zeilen if stufe is not None and z.get("stufe") == stufe.get("id")), None)
        sch = staffeln.schema_der_zeile(self.zeilen, z) if z else None
        if stufe is None:
            titel = "Noch keine Stufe angelegt."
        else:
            mz = [m for m in self.s.stufen if m.get("stufe_id") == stufe.get("id")]
            titel = " · ".join(t for t in (f"<b>Stufe {r + 1}</b>", stufe.get("bezeichnung") or "",
                                           mengen_text(mz, self.s.positionen)) if t)
            titel += " – andere Stufe: oben in der Tabelle markieren"
        self.stangen_titel.setText(titel)
        self.stangen.zeigen(z, sch, angebot_schema(self.s) if sch else None)

    # -------------------------------------------------------------- Stufen
    def neu(self):
        """Neue Stufe mit den Mengen des Angebots anlegen und ihr Fenster öffnen (Mengen dort ändern)."""
        sid = self.aus_angebot(leer=True)
        if sid and not self.s.f.stumm:
            self.bearbeiten(next(r for r, st in enumerate(self.modell.daten) if st["id"] == sid), neu=True)
        return sid

    def aus_angebot(self, faktor=1, leer=False):
        """Eine Stufe mit den Mengen des Angebots (× faktor) für alle Sätze und Positionen anlegen. Ergebnis: ID der
        Stufe oder None (keine Mengen im Angebot; leer=True: dann eine Stufe ohne Mengen)."""
        mengen = [(schl, menge) for schl, _, menge in staffeln.auswahl(self.s.positionen) if menge]
        if not mengen and not leer:
            self.s.f.meldung("Im Angebot hat noch kein Satz und keine Position eine Stückzahl.", fehler=True)
            return None
        sid = self.s.db.staffel_stufe_neu(self.s.id)
        # C-2026-005 P2: Stand des Hauptangebots, mit dem die Stufe startet (Hinweis „Hauptangebot geändert“)
        self.s.db.staffel_stufe_vorlage_setzen(sid, staffeln.vorlage_text(self.s.kopf))
        for schl, menge in mengen:
            self.s.db.staffel_neu(self.s.id, dict(schluessel=schl, menge=menge * faktor, stufe_id=sid))
        self.s.neu_laden()
        self.s.reiter.setCurrentWidget(self)
        r = next(r for r, st in enumerate(self.modell.daten) if st["id"] == sid)
        self.ansicht.setCurrentIndex(self.modell.index(r, 0))
        self.s.f.meldung(f"Stufe {r + 1} mit den Mengen des Angebots angelegt." if mengen else
                         f"Stufe {r + 1} angelegt: bitte im Fenster der Stufe Mengen eintragen.")
        self.s.verlauf.merken()
        return sid

    def zusatz_matrix(self):
        """Fenster „Zusatzarbeiten je Stufe“ (Plan Zusatzarbeiten je Staffel, Paket D)."""
        from .staffel_zusatz import ZusatzMatrixDialog
        d = ZusatzMatrixDialog(self)
        return d.exec() == QDialog.Accepted

    def bearbeiten(self, zeile=None, neu=False):
        """Fenster der Stufe (zeile = Zeile der Stufentabelle, sonst die markierte)."""
        if zeile is None or isinstance(zeile, bool):
            i = self.ansicht.currentIndex()
            zeile = i.row() if i.isValid() else None
        if zeile is None or not 0 <= zeile < len(self.modell.daten):
            self.s.f.meldung("Bitte zuerst eine Stufe markieren.", fehler=True)
            return False
        d = StufeDialog(self, self.modell.daten[zeile], neu=neu)
        return d.exec() == QDialog.Accepted

    def stufe_speichern(self, sid, werte, preise, mengen, kopf=None, version=None):
        """Werte, Materialpreise und Mengen einer Stufe speichern (Mengenzeilen werden angepasst, nicht neu
        angelegt, damit der Vergleich zur letzten Eingabe bleibt). mengen: (Schlüssel, ab, bis[, Preiswerte]) –
        Preiswerte = Zukauf-EK, Preis von Hand und Grund; ein neuer Preis von Hand wird mit Bearbeiter, Zeit und dem
        berechneten Preis protokolliert (P1, Patrick 20.11.2026). kopf: geänderte Angebotsdaten der Stufe.
        Alles in einer Transaktion (Datenbank.staffel_stufe_speichern, C-2026-008 C8-08); version: Stand beim
        Öffnen, sonst AenderungsKonflikt und nichts gespeichert. Ergebnis: neue Version der Stufe."""
        self.vorher = {z.get("stufe_id"): z.get("preis_einheit") for z in self.zeilen}
        db = self.s.db
        da = {staffeln.txt(z.get("schluessel")): z for z in self.s.stufen if z.get("stufe_id") == sid}
        zeilen, meldungen = [], []
        for schl, ab, bis, *extra in mengen:
            z = da.pop(schl, None)
            felder = dict(menge=ab, bis=bis)
            if z is None:
                z, felder = {}, dict(felder, schluessel=schl)
            if extra:
                pf, text = self._preiswerte(sid, schl, z, extra[0])
                felder.update(pf)
                if text:
                    meldungen.append(text)
            zeilen.append(dict(felder, id=z.get("id")) if z.get("id") else felder)
        version, _ = db.staffel_stufe_speichern(sid, kopf=kopf, werte=dict(werte, meterpreise=preise or None),
                                                mengen=zeilen, loeschen=[z["id"] for z in da.values()],
                                                version=version)
        for text in meldungen:          # Protokoll erst nach dem Speichern (bei Konflikt nichts protokollieren)
            protokoll.info(text)
        self.s.neu_laden()
        self.stand(speichern=True)
        self.s.verlauf.merken()         # Schritt für Rückgängig
        return version

    def _preiswerte(self, sid, schl, z, pw):
        """Zukauf-EK und Preis von Hand einer Mengenzeile: (zu schreibende Felder, Protokolltext oder None). Ein
        geänderter Preis von Hand bekommt Bearbeiter, Zeit und den zuletzt berechneten Stückpreis (Protokoll), ohne
        Preis wird alles geleert. z: bisherige Mengenzeile ({} = neu)."""
        felder = {}
        if pw.get("zukauf_ek") != z.get("zukauf_ek"):
            felder["zukauf_ek"] = pw.get("zukauf_ek")
        ph, alt = pw.get("preis_hand"), z.get("preis_hand")
        if ph is None:
            if alt is not None or z.get("preis_hand_grund"):
                felder.update({n: None for n in staffeln.MENGE_PREIS[1:]})
                return felder, f"Staffel Stufe {sid} {schl}: Preis von Hand entfernt (war {_z(alt)} €)"
            return felder, None
        if pw.get("preis_hand_grund") != z.get("preis_hand_grund"):
            felder["preis_hand_grund"] = pw.get("preis_hand_grund")
        if alt is not None and abs(float(alt) - ph) < 0.0005:
            return felder, None
        berechnet = next((_p(x).get("preis_berechnet") for x in self.zeilen
                          if x.get("stufe") == sid and staffeln.txt(x.get("schluessel")) == schl and _p(x)), None)
        import getpass
        from . import rollen
        try:
            von = rollen.name(self.s.db) or getpass.getuser()
        except Exception:       # noqa: BLE001 – ohne Benutzername: Arbeitsplatz unbekannt
            von = "unbekannt"
        werte = dict(preis_hand=ph, preis_hand_von=von, preis_hand_alt=berechnet,
                     preis_hand_am=datetime.datetime.now().isoformat(timespec="seconds"))
        felder.update(werte)
        return felder, (f"Staffel Stufe {sid} {schl}: Preis von Hand {_z(ph)} € (berechnet {_z(berechnet)} €), "
                        f"Grund: {pw.get('preis_hand_grund')}, von {werte['preis_hand_von']}")

    def _markierte_stufe(self):
        i = self.ansicht.currentIndex()
        if not i.isValid() or not 0 <= i.row() < len(self.modell.daten):
            self.s.f.meldung("Bitte zuerst eine Stufe markieren.", fehler=True)
            return None
        return self.modell.daten[i.row()]

    def einzelangebot_erstellen(self, neue_fassung=False, oeffnen=True):
        """„Als Einzelangebot erstellen“ bzw. „Neue Fassung aus Stufe“ (C-2026-005 P6-B) für die markierte Stufe.
        Ergebnis: ID des neuen Angebots oder None (Grund als Meldung)."""
        from . import staffel_einzelangebot as se
        st = self._markierte_stufe()
        if st is None:
            return None
        s = self.s
        _kopf, _pos, _stufen, k, tab, _e = self._args()
        einst = rechnen.einstellungen_fest(tab, s.db.einstellungen())
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            neu = se.erstellen(s.db, s.id, st["id"], k, tab, einst, neue_fassung=neue_fassung)
        except (se.EinzelangebotFehler, ValueError, AenderungsKonflikt) as e:
            titel = "Neue Fassung aus Stufe" if neue_fassung else "Als Einzelangebot erstellen"
            if s.f.stumm:
                s.f.meldung(f"{titel}: {e}", fehler=True)
            else:
                QMessageBox.warning(self, titel, f"Es wurde nichts angelegt.\n\n{e}")
            self.letzter_fehler = str(e)
            return None
        finally:
            QApplication.restoreOverrideCursor()
        s.neu_laden()
        self.stand()
        nummer = (s.db.angebot(neu) or {}).get("nummer")
        protokoll.info(f"Staffel: Einzelangebot {nummer} aus Stufe {st['id']} von {s.kopf.get('nummer')} erstellt")
        s.f.meldung(f"Einzelangebot {nummer} erstellt – Preise je Zeile = Staffelpreis.")
        if oeffnen and not s.f.stumm:
            w = s.f.angebot_oeffnen(neu)
            if w is not None and hasattr(w, "optimieren"):     # gleich mit Schnittplan: Preis = Staffelpreis (P6-F)
                w.optimieren()
        return neu

    def stufe_beauftragen(self, auftrag=None, zweite_stufe=None, schritte=None):
        """„Stufe beauftragen …“ (C-2026-005 P6-D): Einzelangebot der markierten Stufe (bei Bedarf erst erstellen)
        über den normalen Weg beauftragen (Auftragsfenster bzw. auftrag = (Nummer, ISO-Termin)). Ergebnis: True."""
        from . import staffel_einzelangebot as se
        st = self._markierte_stufe()
        if st is None:
            return False
        e = se.aktuelles(self.s.db, self.s.id, st["id"])
        eid = e["id"] if e else self.einzelangebot_erstellen(oeffnen=False)
        if not eid:
            return False
        if (self.s.db.angebot(eid) or {}).get("vorgang") == "Beauftragt":
            self.s.f.meldung(f"{e['nummer'] if e else 'Das Einzelangebot'} ist schon beauftragt.", fehler=True)
            return False
        ok = self.s.f.angebote.vorgang_setzen("Beauftragt", angebot_id=eid, auftrag=auftrag,
                                              zweite_stufe=zweite_stufe, schritte=schritte)
        if ok is not False:
            self.s.neu_laden()
            self.stand()
        return ok is not False

    def einzelangebot_pdf(self):
        """„PDF der Stufe“ (P6-F): PDF des Einzelangebots der markierten Stufe, wie im Angebotsfenster."""
        w = self.einzelangebot_oeffnen()
        return w.angebot_pdf() if w is not None else None

    def einzelangebot_mail(self):
        """„E-Mail der Stufe …“ (P6-F): Mail des Einzelangebots der markierten Stufe, wie im Angebotsfenster."""
        w = self.einzelangebot_oeffnen()
        return w.angebot_mail() if w is not None else None

    def einzelangebot_oeffnen(self):
        from . import staffel_einzelangebot as se
        st = self._markierte_stufe()
        if st is None:
            return None
        e = se.aktuelles(self.s.db, self.s.id, st["id"])
        if e is None:
            self.s.f.meldung("Die Stufe hat noch kein Einzelangebot („Als Einzelangebot erstellen“).", fehler=True)
            return None
        return self.s.f.angebot_oeffnen(e["id"])

    def loeschen(self):
        zeilen = sorted({i.row() for i in self.ansicht.selectionModel().selectedIndexes()})
        if not zeilen:
            self.s.f.meldung("Bitte zuerst die Stufen markieren, die gelöscht werden sollen.", fehler=True)
            return
        self.s.db.staffel_stufen_loeschen([self.modell.daten[r]["id"] for r in zeilen])
        self.s.neu_laden()
        self.s.rueckgaengig_anbieten(f"{len(zeilen)} Stufe(n) gelöscht.")

    def standard(self):
        """Standard-Staffeln (Plan Arbeitsabläufe W3, Knopf): je Faktor der Einstellung 'staffeln_standard' eine Stufe
        mit den Mengen des Angebots × Faktor (ohne Mengenlauf). Ergebnis: IDs der neuen Stufen."""
        from .kundenvorgabe import staffeln_text      # Faktoren des Kunden (W2), sonst der Einstellung
        faktoren = staffeln.standard_faktoren(staffeln_text(self.s.db, self.s.kopf.get("kundennr")))
        mengen = [(schl, menge) for schl, _, menge in staffeln.auswahl(self.s.positionen) if menge]
        if not faktoren or not mengen:
            self.s.f.meldung("Keine Standard-Staffeln eingestellt (Einstellungen → Angebot bzw. Kundenvorgaben)." if not faktoren else
                             "Im Angebot hat noch kein Satz und keine Position eine Stückzahl.", fehler=True)
            return []
        ids = []
        for f in faktoren:
            sid = self.s.db.staffel_stufe_neu(self.s.id)
            for schl, menge in mengen:
                self.s.db.staffel_neu(self.s.id, dict(schluessel=schl, menge=staffeln.standard_menge(menge, f),
                                                      stufe_id=sid))
            ids.append(sid)
        self.s.neu_laden()
        self.s.f.meldung(f"{len(ids)} Standard-Staffeln angelegt (Menge × " + "; ".join(
            zahl_als_text(f, 2 if f != int(f) else 0) for f in faktoren) + "). Preise mit „Staffelpreise rechnen“.")
        return ids

    def sinnvolle_stufen(self, dialog=None):
        """OFFER-004 (Roadmap Phase 2): Fenster „Sinnvolle Stufen“ (stufen_vorschlag.vorschlaege) mit Haken je Zeile;
        „Anlegen“ legt nur die angehakten Zeilen als Stufen an (nie automatisch). dialog(d) bedient das Fenster statt
        exec (Tests). Ergebnis: IDs der neuen Stufen."""
        from . import stufen_vorschlag as sv
        if self.s.fremd() or self.s.db.nur_lesen:
            self.s.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return []
        kopf, positionen, _, k, tab, einst = self._args()
        if not self.s.f.stumm:
            QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            zeilen = sv.vorschlaege(kopf, positionen, k, tab, einst)
        finally:
            if not self.s.f.stumm:
                QApplication.restoreOverrideCursor()
        if not zeilen:
            self.s.f.meldung("Keine Vorschläge: im Angebot fehlen Stückzahlen oder die Probe-Optimierung hat Fehler.",
                             fehler=True)
            return []
        d = QDialog(self)
        d.setWindowTitle("Sinnvolle Staffelstufen")
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel("Probe-Rechnung mit größeren Mengen (Mengen des Angebots × Faktor). Vorangehakt sind die "
                             "empfohlenen Zeilen; angelegt wird nur, was angehakt ist."))
        t = QTableWidget(len(zeilen), 6)
        t.setHorizontalHeaderLabels(["Anlegen", "Mengen", "Stangen", "Preis je Teil", "Rüsten + Progr.", "Warum"])
        t.verticalHeader().setVisible(False)
        d.haken = []
        for r, z in enumerate(zeilen):
            c = QCheckBox()
            c.setChecked(z["empfohlen"])
            t.setCellWidget(r, 0, c)
            d.haken.append(c)
            for spalte, text in ((1, sv.mengen_text(z["mengen"], positionen)), (2, zahl_als_text(z["stangen"], 0)),
                                 (3, f"{zahl_als_text(100 * (z['preis_index'] - 1), 0)} % zum Angebot"),
                                 (4, f"{zahl_als_text(100 * z['einmal_anteil'], 1)} %"), (5, z["grund"])):
                it = QTableWidgetItem(text)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                t.setItem(r, spalte, it)
        t.resizeColumnsToContents()
        t.setMinimumWidth(min(980, t.horizontalHeader().length() + 30))
        lay.addWidget(t)
        d.tabelle, d.zeilen = t, zeilen
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Angehakte als Stufen anlegen")
        knoepfe.accepted.connect(d.accept)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        ok = dialog(d) if dialog else d.exec() == QDialog.Accepted
        if not ok:
            return []
        wahl = [z for z, c in zip(zeilen, d.haken) if c.isChecked()]
        if not wahl:
            return []
        ids = sv.anlegen(self.s.db, self.s.id, wahl)
        self.s.neu_laden()
        self.s.f.meldung(f"{len(ids)} Stufe(n) angelegt. Preise mit „Staffelpreise rechnen“.")
        self.s.verlauf.merken()
        return ids

    def abrufstufen(self):
        """Abrufstufen (Patrick 30.10.2026, 1a; Knopf, nie automatisch): je Abrufmenge aus abruf.stufen_mengen eine
        Stufe „Abruf … Stk.“ mit den Mengen des Angebots × Abrufmenge ÷ kleinster Abruf; Sätze und Positionen nur
        aus Musterteilen bleiben draußen, schon vorhandene Abrufstufen werden nicht doppelt angelegt. Ergebnis: IDs."""
        ab = abruf.daten(self.s.kopf)
        if not ab:
            self.s.f.meldung("Bitte zuerst im Angebotskopf „Abruf-/Rahmenangebot“ mit Jahres- und Abrufmenge "
                             "eintragen.", fehler=True)
            return []
        abrufe = abruf.stufen_mengen(self.s.kopf)
        muster = {rechnen.ist_muster(p) for p in self.s.positionen}
        nur_muster = set()
        if True in muster:
            je = {}
            for p in self.s.positionen:
                je.setdefault(staffeln.txt(p.get("satz")) or staffeln.txt(p.get("pos")), set()).add(rechnen.ist_muster(p))
            nur_muster = {schl for schl, w in je.items() if w == {True}}
        mengen = [(schl, menge) for schl, _, menge in staffeln.auswahl(self.s.positionen)
                  if menge and schl not in nur_muster]
        if not abrufe or not mengen:
            self.s.f.meldung("Kleinster und größter Abruf sind gleich: keine Abrufstufen nötig." if not abrufe else
                             "Im Angebot hat noch kein Satz und keine Position eine Stückzahl.", fehler=not mengen)
            return []
        da = {str(st.get("bezeichnung") or "") for st in self._daten() or ()}
        ids = []
        for m in abrufe:
            name = f"Abruf {zahl_als_text(m, 0)} Stk."
            if name in da:
                continue
            sid = self.s.db.staffel_stufe_neu(self.s.id, dict(bezeichnung=name))
            for schl, menge in mengen:
                self.s.db.staffel_neu(self.s.id, dict(schluessel=schl, menge=staffeln.standard_menge(menge, m / ab["von"]),
                                                      stufe_id=sid))
            ids.append(sid)
        self.s.neu_laden()
        self.s.f.meldung(f"{len(ids)} Abrufstufe(n) angelegt ({', '.join(zahl_als_text(m, 0) for m in abrufe)} Stk.)."
                         if ids else "Die Abrufstufen sind schon angelegt.")
        if ids:
            self.s.verlauf.merken()
        return ids

    def schnittschema(self, zeile=None):
        """Fenster Schnittschema je Staffel (zeile = Ergebniszeile, deren Stufe zuerst gezeigt wird)."""
        if not self.zeilen:
            self.s.f.meldung("Keine Staffelpreise gerechnet (Reiter Staffeln).", fehler=True)
            return None
        d = SchnittschemaFenster(self, self.zeilen, zeile)
        if not self.s.f.stumm:
            d.exec()
        return d

    def _baum_doppelklick(self, it, spalte):
        if spalte >= 1 and (it.data(0, Qt.ItemDataRole.UserRole) == "schnitt" or (
                it.parent() is not None and it.parent().data(0, Qt.ItemDataRole.UserRole) == "schnitt")):
            j = (spalte - 1) // 2
            self.schnittschema(self.zeilen[j] if j < len(self.zeilen) else None)

    # -------------------------------------------------------------- Rechnen
    def speichern(self, zeilen, am=None):
        sp = dict(zeilen=zeilen, kennung=self.kennung(), version=staffeln.VERSION,
                  am=am or datetime.datetime.now().isoformat(timespec="seconds")) if zeilen else None
        self.s.db.staffelpreise_speichern(self.s.id, sp)
        self.s.kopf["staffelpreise"] = sp

    def _rechnen_knopf(self):
        """Knopf „Staffelpreise rechnen“: nur veraltete Stufen (U-08); sind alle aktuell, sagt er das."""
        if staffeln.gueltige(self.s.stufen) and self.s.kopf.get("staffelpreise") and not self.anzahl_veraltet():
            self.stand()
            self.s.f.meldung("Alle Staffelpreise sind aktuell – neu rechnen: Pfeil am Knopf › „Alle Stufen neu "
                             "rechnen“.")
            return self.zeilen
        return self.rechnen(alle=False)

    def rechnen(self, alle=True):
        """Mengenläufe rechnen (alle=True: alle Stufen neu, sonst nur veraltete) und speichern.
        Ergebnis: bepreiste Zeilen oder None (abgebrochen)."""
        stufen = staffeln.gueltige(self.s.stufen)
        if not stufen:
            self.s.f.meldung("Keine Mengenstufe eingetragen (Reiter Staffeln).", fehler=True)
            self.speichern([])
            self.stand()
            return []
        self._timer.stop()
        self._lauf += 1                 # ein laufender Hintergrundlauf gilt nicht mehr
        fortschritt = QProgressDialog("Staffelpreise werden gerechnet …", "Abbrechen", 0, len(stufen), self)
        fortschritt.setWindowModality(Qt.WindowModal)
        fortschritt.setMinimumDuration(500)

        def weiter(i, n):
            fortschritt.setMaximum(max(n, 1))
            fortschritt.setValue(i)
            QApplication.processEvents()
            return not fortschritt.wasCanceled()
        alt = None if alle else ((self.s.kopf.get("staffelpreise") or {}).get("zeilen"))
        try:
            zeilen = staffeln.rechnen_alle(*self._args(), fortschritt=weiter, alt=alt, stufen_daten=self._daten())
        except (ValueError, AssertionError) as e:
            fortschritt.close()
            self.abgebrochen = True
            QMessageBox.warning(self, "Staffelpreise", f"Staffelpreise abgebrochen:\n{fehler_text(e)}")
            self.modell.status_neu()
            return None
        fortschritt.close()
        if zeilen is None:
            self.abgebrochen = True
            self.s.f.meldung("Staffelpreise abgebrochen.", fehler=True)
            self.modell.status_neu()
            return None
        self.abgebrochen = False
        self.speichern(zeilen)
        self.stand()
        self.s.f.meldung(f"{len(zeilen)} Mengenstufe(n) gerechnet.")
        return self.zeilen

    def aktuell(self):
        """Staffelpreise fürs Angebot: vorhandene, veraltete Stufen werden vorher neu gerechnet (Patrick 28.10.2026),
        im Lesemodus und bei Angeboten anderer nicht – dort fehlen sie, und der Angebots-Check warnt.
        None = abgebrochen."""
        if not staffeln.gueltige(self.s.stufen):
            return []
        if self.automatisch():
            self.hintergrund_abwarten()
        if self.automatisch() and self.anzahl_veraltet():
            return self.rechnen(alle=False)
        self.stand()
        return self.zeilen

    # -------------------------------------------------------------- automatisch neu rechnen
    PAUSE_MS = 1500         # so lange nach der letzten Änderung warten: Tippen und Klicken bündeln
    WARTEN_S = 300          # vor dem PDF höchstens so lange auf einen laufenden Hintergrundlauf warten

    def automatisch(self):
        """Dürfen die Stufen dieses Angebots selbst neu gerechnet werden? Nicht im Lesemodus, nicht bei Angeboten
        anderer (dort bleibt der gespeicherte Stand)."""
        s = self.s
        return not s.db.nur_lesen and not (s.fremd() if hasattr(s, "fremd") else False)

    def laeuft(self):
        return self._laeuft or self._timer.isActive()

    def planen(self):
        """Nach jeder Änderung am Angebot (AngebotSeite.neu_laden): sind Stufen angelegt, den Mengenlauf der
        veralteten nach einer kurzen Pause im Hintergrund starten. Jede weitere Änderung schiebt ihn hinaus. Legt nie
        Stufen an und ändert keine Mengen."""
        if not staffeln.gueltige(self.s.stufen or ()) or not self.automatisch() or \
                (self.s.f.stumm and not self.im_stummen):
            self._timer.stop()
            return
        self._timer.start(self.PAUSE_MS)

    def _hintergrund_starten(self):
        """Veraltete Mengenläufe in einem eigenen Ablauf rechnen (mit Kopien der Eingaben)."""
        if self._laeuft:
            self._timer.start(self.PAUSE_MS)     # erst den laufenden fertig werden lassen
            return
        if not staffeln.gueltige(self.s.stufen or ()) or not self.anzahl_veraltet():
            return
        self._lauf += 1
        nr, self._laeuft = self._lauf, True
        args = copy.deepcopy(self._args())
        daten = copy.deepcopy(self._daten())
        alt = copy.deepcopy((self.s.kopf.get("staffelpreise") or {}).get("zeilen"))
        kenn = self.kennung()

        def lauf():
            try:
                with tempo.abschnitt("Staffelpreise"):      # Zeitwächter, Hintergrund (P0 15.12.2026)
                    zeilen = staffeln.rechnen_alle(*args, alt=alt, stufen_daten=daten)
                self._bote.fertig.emit(nr, zeilen, kenn)
            except Exception as e:          # noqa: BLE001 – Fehler im Programmablauf melden
                self._bote.fertig.emit(nr, None, str(e))
        t = threading.Thread(target=lauf, name="Staffelpreise", daemon=True)     # Name: update_fenster
        t.start()
        hintergrund.melden(t)
        self.modell.status_neu()        # „wird gerechnet …“ je Stufe sofort (U-10)
        self._anzeigen()

    def _hintergrund_fertig(self, nr, zeilen, kenn):
        self._laeuft = False
        try:
            self._uebernehmen(nr, zeilen, kenn)
        except RuntimeError:            # Angebot inzwischen geschlossen (Qt-Objekte gelöscht)
            pass

    def _uebernehmen(self, nr, zeilen, kenn):
        if zeilen is None:
            self.abgebrochen = True
            self.s.f.meldung(f"Staffelpreise: automatische Neuberechnung abgebrochen ({kenn}).", fehler=True)
            self._anzeigen()
            return
        if nr != self._lauf or kenn != self.kennung():
            self.planen()               # Eingaben inzwischen geändert: mit dem neuen Stand noch einmal
            return
        v = getattr(self.s, "verlauf", None)
        gemerkt = v is not None and v.stand is not None and v._lesen() == v.stand
        self.speichern(zeilen)
        if gemerkt:                     # neue Preise gehören zum selben Schritt, kein eigener Rückgängig-Schritt
            v.stand = v._lesen()
        self.abgebrochen = False
        n = sum(1 for z in zeilen if z.get("preis_einheit"))
        self.s.f.meldung(f"Staffelpreise automatisch neu gerechnet ({n} Stufe(n)).")
        self._anzeigen()

    def _anzeigen(self):
        """Stand zeigen; ist der Reiter gerade verdeckt, erst beim nächsten Zeigen (Performance-Plan P9)."""
        fuellen = getattr(self.s, "_spaeter_fuellen", None)
        if fuellen is None:
            self.stand()
        else:
            fuellen("st_seite", self.setzen)

    def hintergrund_abwarten(self, sekunden=None):
        """Vor dem PDF (aktuell): rechnet der Hintergrund gerade, auf ihn warten statt dieselben Stufen im Vordergrund
        ein zweites Mal parallel zu rechnen (C-2026-010 F, Messung Berechnungslandkarte: kalkulation 5×, optimieren
        4× doppelt). Er übernimmt sein Ergebnis selbst; passt es nicht mehr, rechnet aktuell danach wie bisher. Ein
        nur geplanter Lauf (Pause nach der letzten Änderung) wird nicht gestartet – aktuell rechnet gleich selbst.
        True = kein Lauf mehr offen."""
        self._timer.stop()
        if not self._laeuft:
            return True
        self.s.f.meldung("Staffelpreise werden gerade im Hintergrund gerechnet – kurz warten …")
        ende = datetime.datetime.now() + datetime.timedelta(seconds=self.WARTEN_S if sekunden is None else sekunden)
        while self._laeuft and datetime.datetime.now() < ende:
            QApplication.processEvents()
            threading.Event().wait(0.02)
        self._timer.stop()          # neu geplant (Eingaben inzwischen geändert): aktuell rechnet selbst
        return not self._laeuft

    def warten(self, sekunden=120):
        """Auf den Hintergrundlauf warten (Tests). True = fertig."""
        ende = datetime.datetime.now() + datetime.timedelta(seconds=sekunden)
        while self.laeuft() and datetime.datetime.now() < ende:
            QApplication.processEvents()
            threading.Event().wait(0.02)
        return not self.laeuft()
