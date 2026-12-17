"""Reiter „Angebotsdaten“ im Fenster einer Stufe (C-2026-005 P3, Konzept Kap. 8).

Alle Angebotswerte, die eine Stufe als Einzelangebot eigen haben kann und die nicht schon im Reiter Einstellungen
stehen: Angebot (Datum, Bearbeiter, Zeichen, Projekt, Sprache, Bemerkung), Lieferung, Zahlung und Konditionen,
Kalkulation (Maschine, Stangenlänge, Aufschläge, Rüsten in €, Optionen; im Fenster der Stufe steht diese Gruppe seit
C-2026-010 U-07 im Reiter Einstellungen bei den übrigen Kalkulationswerten). Gespeichert als JSON in
staffel_stufen.kopf (staffeln.KOPF_JSON). Leer = wie Hauptangebot (grau steht der Wert des Hauptangebots), eigene
Werte fett. Fracht je Stufe (P5): Frachtart, Verteilung und Ziel; mit eigenem Ziel rechnet „Fracht der Stufe
berechnen“ Zone, Tarif und Tarifkopie über denselben Frachtweg wie das Angebot. Kunde, Varianten und Abruf bleiben
gemeinsam (Entscheidung E4/E5).
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QGroupBox, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QVBoxLayout, QWidget)

from . import fracht_angebot, hilfe, staffeln, zusatz_global
from .angebot import KOPF
from .stammdaten import wert_aus_text, zahl_als_text, zahl_aus_text

KOPF_FELD = {f.name: f for f in KOPF}

# Gruppen des Reiters; jedes Feld genau einmal und nur aus KOPF_JSON
GRUPPEN = (
    ("Angebot", ("datum", "bearbeiter", "kundenreferenz", "projekt", "englisch", "bemerkung")),
    ("Lieferung", ("lieferzeit_art", "lieferzeit_wert", "lieferzeit_zusatz", "kunde_ansprech", "lieferadresse",
                   "teilbestell_vorbehalt")),
    ("Zahlung und Konditionen", ("zahlungsziel", "skonto_tage", "rabatt", "mindestwert", "mindestpreis_anwenden",
                                 "frachtfrei_ab")),
    ("Fracht", ("fracht_modus", "fracht_umlage", "fracht_plz", "fracht_land", "fracht_km")),
    ("Kalkulation", ("maschine", "stange", "gewinn_material", "aufschlag_blech", "aufschlag_zukauf",
                     "ruesten_abmessung_eur", "ruesten_angebot_eur", "zeugnis_31", "verpackung", "einmal_zeile",
                     "bg_lose", "muster_darstellung")),
)
FELDER = tuple(n for _, namen in GRUPPEN for n in namen)
# nicht im Reiter: interne Kennungen (zur Anzeige gehört der Text daneben), die gespeicherte Frachtberechnung der
# Stufe (Knopf „Fracht der Stufe berechnen“) und der Haken „automatisch“ (gilt nur im Hauptangebot)
NICHT_IM_REITER = ("kunde_ansprech_uid", "liefer_uid", "fracht_sendung", "fracht_auto")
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


def fracht_text(kopf, stufe):
    """Stand der Fracht der Stufe als Satz (P5)."""
    st = stufe or {}
    if isinstance(st.get("fracht"), (int, float)) and not isinstance(st.get("fracht"), bool):
        return (f"Fracht von Hand {zahl_als_text(st['fracht'], 2)} € (Reiter Einstellungen); Frachtart und Ziel hier "
                "gelten erst ohne diesen Betrag.")
    k2 = staffeln.stufe_kopf(kopf, st)
    m = fracht_angebot.modus(k2)
    if m != fracht_angebot.BERECHNET:
        return f"Frachtart der Stufe: {m}."
    d = fracht_angebot.daten(k2) or {}
    if d.get("fehler"):
        return "Fracht nicht berechnet: " + d["fehler"]
    eigen = fracht_angebot.daten({"fracht_sendung": staffeln.kopf_werte(st).get("fracht_sendung")})
    ziel = (d.get("sendung") or {}).get("plz") or "–"
    if eigen and d == eigen:
        return f"Eigene Frachtberechnung der Stufe (Ziel {ziel}): {d.get('text') or ''}".strip()
    return f"Fracht mit der Tarifkopie des Hauptangebots (Ziel {ziel}) und der Menge der Stufe."


class AngebotsdatenSeite(QWidget):
    """Eingaben je Feld; werte() liefert {Feld: Wert oder None} (None = wie Hauptangebot)."""

    def __init__(self, k, kopf, stufe):
        super().__init__()
        self.k, self.kopf = k, kopf
        self.felder, self.boxen = {}, {}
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
            self.boxen[titel] = box
            g = QGridLayout(box)
            g.setHorizontalSpacing(8)
            g.setVerticalSpacing(4)
            for i, name in enumerate(namen):
                self._feld(g, i // 2, 2 * (i % 2), name)
            if titel == "Fracht":       # P5: Stand der Fracht der Stufe und Knopf zum Berechnen
                self.fracht_info = QLabel()
                self.fracht_info.setWordWrap(True)
                self.fracht_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
                self.fracht_knopf = QPushButton("Fracht der Stufe berechnen")
                self.fracht_knopf.setToolTip(
                    "Zone, Tarif und Tarifkopie für das Ziel und die Menge dieser Stufe festhalten (wie „Fracht "
                    "berechnen“ im Angebot). Nötig, wenn das Ziel vom Hauptangebot abweicht.")
                n = (len(namen) + 1) // 2
                g.addWidget(self.fracht_info, n, 0, 1, 3)
                g.addWidget(self.fracht_knopf, n, 3)
            lay.addWidget(box)
        # C-2026-005 P4 (E6): allgemeine Zusatzarbeiten des Hauptangebots im Einzelangebot der Stufe an/abwählen
        box = QGroupBox("Allgemeine Zusatzarbeiten im Einzelangebot")
        zl = QGridLayout(box)
        self.zusatz, self.zusatz_werte = {}, {}
        eintraege = zusatz_global.liste(kopf)
        if not eintraege:
            zl.addWidget(QLabel("Das Hauptangebot hat keine allgemeinen Zusatzarbeiten."), 0, 0)
        else:       # Zusatzarbeiten je Staffel (16.12.2026): Menge und Preis je Stufe, leer = wie Hauptangebot
            for c, t in enumerate(("Leistung (Hauptangebot)", "Menge in der Stufe", "Preis je Einheit [€]")):
                zl.addWidget(QLabel(f"<b>{t}</b>"), 0, c)
        for r, e in enumerate(eintraege, 1):
            text = f"{e['name']} – {zahl_als_text(e.get('menge') or 0)} {e.get('einheit') or ''}"
            if e.get("einheit") != zusatz_global.PROZENT:
                text += f" × {zahl_als_text(e.get('preis') or 0, 2)} €"
            cb = QCheckBox(text)
            cb.setToolTip("Angehakt: steht im Einzelangebot dieser Stufe als eigene Zeile (wie im Hauptangebot). "
                          "Die Staffelpreise je Stück enthalten allgemeine Zusatzarbeiten nie.")
            zl.addWidget(cb, r, 0)
            self.zusatz[e.get("id")] = cb
            felder = {}
            for c, (n, stellen) in enumerate((("menge", None), ("preis", 2)), 1):
                w = QLineEdit()
                w.setAlignment(Qt.AlignRight)
                w.setPlaceholderText(f"{zahl_als_text(e.get(n) or 0, stellen)} (Hauptangebot)")
                w.setToolTip("Leer = wie Hauptangebot. Gilt nur im Einzelangebot dieser Stufe (eigene Zeile).")
                if n == "preis" and e.get("einheit") == zusatz_global.PROZENT:
                    w.setEnabled(False)
                    w.setPlaceholderText("% (Menge)")
                zl.addWidget(w, r, c)
                felder[n] = w
            self.zusatz_werte[e.get("id")] = felder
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
        self.fracht_info.setText(fracht_text(self.kopf, stufe))
        aus = set(eigen.get(staffeln.ZUSATZ_AUS) or [])
        gw = staffeln.zusatz_global_stufe(stufe)
        for id_, cb in self.zusatz.items():
            cb.setChecked(id_ not in aus)
            fo = cb.font()
            fo.setBold(id_ in aus or id_ in gw)
            cb.setFont(fo)
            for n, w in self.zusatz_werte.get(id_, {}).items():
                v = (gw.get(id_) or {}).get(n)
                w.setText(f"{v:.15g}".replace(".", ",") if v is not None else "")    # alle Stellen

    def werte(self):
        """{Feld: Wert} aller Felder des Reiters, None = wie Hauptangebot; ValueError mit Meldung bei ungültiger
        Eingabe."""
        out = {}
        for name, w in self.felder.items():
            f = KOPF_FELD[name]
            out[name] = w.currentData() if isinstance(w, QComboBox) else wert_aus_text(f, w.text())
        out[staffeln.ZUSATZ_AUS] = sorted(i for i, cb in self.zusatz.items() if not cb.isChecked()) or None
        gw = {}
        for id_, felder in self.zusatz_werte.items():
            for n, w in felder.items():
                t = w.text().strip()
                if not t or not w.isEnabled():
                    continue
                try:
                    v = zahl_aus_text(t)
                except ValueError:
                    raise ValueError(f"Allgemeine Zusatzarbeiten: „{t}“ ist keine Zahl.") from None
                if v < 0:
                    raise ValueError("Allgemeine Zusatzarbeiten: Menge und Preis dürfen nicht negativ sein.")
                gw.setdefault(id_, {})[n] = v
        out[staffeln.ZUSATZ_GLOBAL] = gw or None
        return out

    def eigene(self):
        """Namen der Felder mit eigenem Wert (Eingabe, nicht gespeichert)."""
        return [n for n, v in self.werte().items() if v not in (None, "")]
