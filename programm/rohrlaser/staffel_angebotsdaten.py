"""Reiter „Angebotsdaten“ im Fenster einer Stufe (C-2026-005 P3, Konzept Kap. 8).

Alle Angebotswerte, die eine Stufe als Einzelangebot eigen haben kann und die nicht schon im Reiter Einstellungen
stehen: Angebot (Datum, Bearbeiter, Zeichen, Projekt, Sprache, Bemerkung), Lieferung, Zahlung und Konditionen,
Kalkulation (Maschine, Stangenlänge, Aufschläge, Rüsten in €, Optionen). Gespeichert als JSON in
staffel_stufen.kopf (staffeln.KOPF_JSON). Leer = wie Hauptangebot (grau steht der Wert des Hauptangebots), eigene
Werte fett. Fracht je Stufe folgt mit Paket P5 (Reiter „Fracht und Versand“); Kunde, Varianten und Abruf bleiben
gemeinsam (Entscheidung E4/E5).
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QGroupBox, QLabel, QLineEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from . import hilfe, staffeln, zusatz_global
from .angebot import KOPF
from .stammdaten import wert_aus_text, zahl_als_text

KOPF_FELD = {f.name: f for f in KOPF}

# Gruppen des Reiters; jedes Feld genau einmal und nur aus KOPF_JSON
GRUPPEN = (
    ("Angebot", ("datum", "bearbeiter", "kundenreferenz", "projekt", "englisch", "bemerkung")),
    ("Lieferung", ("lieferzeit_art", "lieferzeit_wert", "lieferzeit_zusatz", "kunde_ansprech", "lieferadresse",
                   "teilbestell_vorbehalt")),
    ("Zahlung und Konditionen", ("zahlungsziel", "skonto_tage", "rabatt", "mindestwert", "mindestpreis_anwenden",
                                 "frachtfrei_ab")),
    ("Kalkulation", ("maschine", "stange", "gewinn_material", "aufschlag_blech", "aufschlag_zukauf",
                     "ruesten_abmessung_eur", "ruesten_angebot_eur", "zeugnis_31", "verpackung", "einmal_zeile",
                     "bg_lose", "muster_darstellung")),
)
FELDER = tuple(n for _, namen in GRUPPEN for n in namen)
# nicht im Reiter: interne Kennungen (zur Anzeige gehört der Text daneben) und die Fracht (Paket P5)
NICHT_IM_REITER = ("kunde_ansprech_uid", "liefer_uid", "fracht_modus", "fracht_umlage", "fracht_sendung",
                   "fracht_auto", "fracht_plz", "fracht_land", "fracht_km")
assert set(FELDER) | set(NICHT_IM_REITER) == set(staffeln.KOPF_JSON) and len(FELDER) == len(set(FELDER))

WIE_HAUPT_TEXT = "wie Hauptangebot"
JANEIN = ("ja", "nein")


def wert_text(f, w):
    """Gespeicherter Wert als Text im Feld (Zahl deutsch, Datum TT.MM.JJJJ)."""
    if w is None or w == "":
        return ""
    if f.art in ("zahl", "ganz") and isinstance(w, (int, float)):
        return zahl_als_text(w, 0 if f.art == "ganz" else (f.stellen if f.stellen is not None else 2))
    if f.art == "datum" and len(str(w)) == 10 and str(w)[4] == "-":
        j, m, t = str(w).split("-")
        return f"{t}.{m}.{j}"
    return str(w)


def auswahl_werte(k, f):
    """Werte einer Auswahl (Stammdaten); ja/nein fest."""
    if f.auswahl == "janein":
        return list(JANEIN)
    try:
        return [w for w in k.auswahl(f.auswahl) if w not in (None, "")]
    except (AttributeError, KeyError, TypeError):
        return []


class AngebotsdatenSeite(QWidget):
    """Eingaben je Feld; werte() liefert {Feld: Wert oder None} (None = wie Hauptangebot)."""

    def __init__(self, k, kopf, stufe):
        super().__init__()
        self.k, self.kopf = k, kopf
        self.felder = {}
        aussen = QVBoxLayout(self)
        aussen.setContentsMargins(0, 0, 0, 0)
        aussen.addWidget(hilfe.Hinweis(
            "Angebotsdaten dieser Stufe als eigenes Angebot. Leere Felder gelten wie im Hauptangebot (grau steht "
            "dessen Wert) und folgen ihm, eigene Werte stehen fett und bleiben. Kunde, Varianten und Abruf gelten "
            "für alle Stufen gemeinsam."))
        inhalt = QWidget()
        lay = QVBoxLayout(inhalt)
        for titel, namen in GRUPPEN:
            box = QGroupBox(titel)
            g = QGridLayout(box)
            g.setHorizontalSpacing(8)
            g.setVerticalSpacing(4)
            for i, name in enumerate(namen):
                self._feld(g, i // 2, 2 * (i % 2), name)
            lay.addWidget(box)
        # C-2026-005 P4 (E6): allgemeine Zusatzarbeiten des Hauptangebots im Einzelangebot der Stufe an/abwählen
        box = QGroupBox("Allgemeine Zusatzarbeiten im Einzelangebot")
        zl = QVBoxLayout(box)
        self.zusatz = {}
        eintraege = zusatz_global.liste(kopf)
        if not eintraege:
            zl.addWidget(QLabel("Das Hauptangebot hat keine allgemeinen Zusatzarbeiten."))
        for e in eintraege:
            text = f"{e['name']} – {zahl_als_text(e.get('menge') or 0)} {e.get('einheit') or ''}"
            if e.get("einheit") != zusatz_global.PROZENT:
                text += f" × {zahl_als_text(e.get('preis') or 0, 2)} €"
            cb = QCheckBox(text)
            cb.setToolTip("Angehakt: steht im Einzelangebot dieser Stufe als eigene Zeile (wie im Hauptangebot). "
                          "Die Staffelpreise je Stück enthalten allgemeine Zusatzarbeiten nie.")
            zl.addWidget(cb)
            self.zusatz[e.get("id")] = cb
        lay.addWidget(box)
        lay.addStretch(1)
        rahmen = QScrollArea()
        rahmen.setWidgetResizable(True)
        rahmen.setWidget(inhalt)
        aussen.addWidget(rahmen, 1)
        self.setzen(stufe)

    def _feld(self, raster, r, c, name):
        f = KOPF_FELD[name]
        if f.art == "auswahl":
            w = QComboBox()
        else:
            w = QLineEdit()
            if f.art in ("zahl", "ganz"):
                w.setAlignment(Qt.AlignRight)
        b = QLabel(f.titel)
        raster.addWidget(b, r, c)
        raster.addWidget(w, r, c + 1)
        w._beschriftung = b
        self.felder[name] = w

    def haupt_text(self, name):
        f = KOPF_FELD[name]
        t = wert_text(f, self.kopf.get(name))
        if not t and f.auswahl == "janein":
            return "nein"           # leer bedeutet bei ja/nein-Feldern nein
        return t if t else "leer"

    def setzen(self, stufe):
        """Felder aus der Stufe füllen (eigene Werte) und die Werte des Hauptangebots grau dahinter."""
        eigen = staffeln.kopf_werte(stufe or {})
        for name, w in self.felder.items():
            f = KOPF_FELD[name]
            v = eigen.get(name)
            if isinstance(w, QComboBox):
                w.blockSignals(True)
                w.clear()
                w.addItem(f"{WIE_HAUPT_TEXT}: {self.haupt_text(name)}", None)
                werte = auswahl_werte(self.k, f)
                if v not in (None, "") and v not in werte:
                    werte.append(v)
                for x in werte:
                    w.addItem(str(x), x)
                w.setCurrentIndex(max(w.findData(v), 0) if v not in (None, "") else 0)
                w.blockSignals(False)
            else:
                w.setText(wert_text(f, v))
                w.setPlaceholderText(f"{self.haupt_text(name)} (Hauptangebot)")
            lab = w._beschriftung
            fo = lab.font()
            fo.setBold(name in eigen)
            lab.setFont(fo)
            lab.setToolTip(f"Herkunft: {staffeln.INDIVIDUELL if name in eigen else staffeln.WIE_HAUPT}"
                           f"\nHauptangebot: {self.haupt_text(name)}")
        aus = set(eigen.get(staffeln.ZUSATZ_AUS) or [])
        for id_, cb in self.zusatz.items():
            cb.setChecked(id_ not in aus)
            fo = cb.font()
            fo.setBold(id_ in aus)
            cb.setFont(fo)

    def werte(self):
        """{Feld: Wert} aller Felder des Reiters, None = wie Hauptangebot; ValueError mit Meldung bei ungültiger
        Eingabe."""
        out = {}
        for name, w in self.felder.items():
            f = KOPF_FELD[name]
            out[name] = w.currentData() if isinstance(w, QComboBox) else wert_aus_text(f, w.text())
        out[staffeln.ZUSATZ_AUS] = sorted(i for i, cb in self.zusatz.items() if not cb.isChecked()) or None
        return out

    def eigene(self):
        """Namen der Felder mit eigenem Wert (Eingabe, nicht gespeichert)."""
        return [n for n, v in self.werte().items() if v not in (None, "")]
