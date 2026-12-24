"""Staffelpreise: jede Stufe als eigener Auftrag neu rechnen, mit eigenen Einstellungen je Stufe.

Eine Stufe (Tabelle staffel_stufen, Schema 36) hat Einstellungen wie das Hauptangebot (Gewinn, Zuschlag
Fremdleistung, Rüstzeit und Pauschale je Abmessung, Programmierkosten, Angebotsaufschlag, Handling Kundenmaterial,
Fracht, Skonto, Materialpreis €/m je Abmessung; leer = Wert des Angebots) und Mengenzeilen (Tabelle staffeln):
je Zeile ein Schlüssel (Satzbezeichnung aus der Spalte 'Satz' oder eine Positionsnummer) und eine Menge (Anzahl
Sätze bzw. Stück, „Menge ab“). Im Rechenlauf einer Stufe sind genau die Positionen ihrer Mengenzeilen besetzt
(Satz: Menge × 'Stück je Satz', Position: die Menge), alle anderen Stückzahlen sind leer. Die Stufe wird
gemeinsam optimiert und kalkuliert wie ein Auftrag: Rüsten, Stangenwechsel, Verschnitt, Programmierkosten,
Pauschalen, Angebotsaufschlag, Fracht und Mindestpreis verteilen sich auf alle Positionen der Stufe wie im
Hauptangebot. Hat eine Stufe dieselben Mengen wie das Hauptangebot und keine eigenen Werte, ergibt sie genau
dessen Preise. Mengenzeilen ohne Stufe (ältere Aufrufe) rechnen je Zeile als eigene Stufe.

Zwei Rechenschichten:
- Mengenlauf (stufe_rechnen, langsam): Optimierung und Kalkulation der Stufe. Ergebnis sind die Kostenbausteine
  ohne Zuschläge (bausteine), dazu Teile, Stangen und Hinweise. Eine Prüfsumme je Stufe (stufe_kennung) sagt,
  ob der Lauf noch zu den Eingaben passt.
- Preisschicht (preise, sofort): wendet die Werte der Stufe (leer = Wert des Angebots) auf die Bausteine an.
  Rechenreihenfolge, alle Beträge ungerundet bis zur Ausgabe:
    1 Material-Grundkosten M0 (Stangenkosten inkl. echtem Verschnitt) oder Grundpreis abweichend × Menge
    2 Materialverlust: M1 = M0 × (1 + Verlust)
    3 Materialzuschlag: M2 = M1 × (1 + Zuschlag %) oder M1 + Zuschlag € × Menge  (ersetzt 'Zuschlag Material')
    4 Fertigung (Zeit × Stundensatz je Arbeitsschritt, laufend) und Rüsten (einmal je Stufe) getrennt
    5 Gemeinkosten = (Fertigung + Rüsten) × Zuschlag Fertigung, Fremdleistung × Zuschlag Fremdleistung
    6 Selbstkosten = M2 + Fertigung + Rüsten + Gemeinkosten + Fremdleistung + Nebenkosten
    7 Gewinn = Selbstkosten × Gewinn
    8 Netto = Selbstkosten + Gewinn + Pauschalen, Programmierung, Aufschlag, Fracht (ohne Zuschläge)
      + Zukaufteile (Einstand + Aufschlag nach der Regel des Artikels, Staffel nach dem Verbrauch der Stufe),
      Skonto eingerechnet; liegt Netto unter dem Mindestpreis, gilt der Mindestpreis (Stückpreis aufgerundet);
      MwSt = Netto gesamt × MwSt-Satz
  Ohne Werte in der Stufe ergibt das genau den Verkaufspreis der Kalkulation (rechnen.kalkulation).

Blechteile aus dem Blech-Editor (Patrick 22.10.2026): weicht die Stückzahl in der Stufe von der des Angebots ab,
gilt der EK aus dem Einkauf (Staffelzeile des Preisstands ab ≤ Stückzahl, nicht vom Blech-Editor), sonst wird der
Richtpreis für die Stückzahl der Stufe neu gerechnet (Rüsten verteilt sich auf mehr oder weniger Teile; blech_stand).
Dreh-/Frästeile mit Richtpreis (drehfraes_preis, 03.11.2026) genauso (drehfraes_stand).
"""
import bisect
import hashlib
import json

from . import blech, fracht_angebot, rechnen, satzgruppen, zukauf, zusatz_global, zusatz_mehr
from .angebot_spalten import kompakt_zeilen
from .angebot import KALKULATION, ZAHLUNG, KOPF as ANGEBOT_KOPF
ABRUF_FELDER = tuple(f.name for f in ANGEBOT_KOPF if f.name == "abruf" or f.name.startswith("abruf_"))
from .angebot import aktiv as position_aktiv, ist_muster
from .ausgabe import aufrunden, kaufm_runden, preiseinheit
from .stammdaten import Feld, kontext_aus

SPALTEN = ("schluessel", "bezeichnung", "einheit", "menge", "teile", "stangen", "material", "laser", "ruesten",
           "herstell", "herstell_einheit", "preis_einheit", "preis_gesamt", "hinweis")
MAX_STUFEN = 200
VERSION = 6          # 2: Bausteine je Stufe und Preisschicht; 3: Stufen mit mehreren Mengenzeilen als ein Auftrag;
                     # 4: Schnittschema je Stufe; 5: Kalkulation und Zeiten je Stufe; 6: Preis der Stufe = Preis der
                     # zentralen Kalkulation (Preisschicht des Angebots, alle Einstellungen in der Prüfsumme)
                     # (ältere gespeicherte Staffelpreise gelten als veraltet und werden einmal neu gerechnet)

PROZENT, EURO = "%", "€/Einheit"
UMLEGEN, SEPARAT = "umlegen", "separat"
# Felder einer Stufe (Tabelle staffeln). Leere Werte = Wert des Angebots.
STUFE_FELDER = (
    Feld("schluessel", "Satz oder Pos.", pflicht=True, breite=120),
    Feld("menge", "Menge ab [Sätze bzw. Stück]", "ganz", 1, 10000000, pflicht=True, breite=95),
    Feld("bis", "Menge bis", "ganz", 1, 10000000, breite=75),
    Feld("mat_zuschlag", "Materialzuschlag", "zahl", -100000, 100000, stellen=2, breite=90),
    Feld("mat_art", "Zuschlag in", "auswahl", auswahl="zuschlag_art", breite=80),
    Feld("gewinn", "Gewinn [%]", "zahl", -100, 500, stellen=1, breite=70),
    Feld("verlust", "Materialverlust / Ausschuss [%]", "zahl", 0, 100, stellen=1, breite=95),
    Feld("mat_grundpreis", "Material-Grundpreis abweichend [€/Einheit]", "zahl", 0, 1000000, stellen=2, breite=110),
    Feld("zuschlag_fertigung", "Gemeinkosten Fertigung [%]", "zahl", 0, 500, stellen=1, breite=95),
    Feld("ruesten", "Rüstkosten", "auswahl", auswahl="ruesten", breite=80),
    Feld("arbeitsgang", "Zusätzlicher Arbeitsgang", breite=140),
    Feld("arbeitsgang_min", "Arbeitsgang [min/Einheit]", "zahl", 0, 100000, stellen=2, breite=90),
    Feld("arbeitsgang_satz", "Arbeitsgang Stundensatz [€/h]", "zahl", 0, 10000, stellen=2, breite=95),
    Feld("arbeitsgang_eur", "Arbeitsgang [€/Einheit]", "zahl", 0, 1000000, stellen=2, breite=90),
    Feld("neben_einheit", "Verpackung / Nebenkosten [€/Einheit]", "zahl", 0, 1000000, stellen=2, breite=110),
    Feld("neben_pauschal", "Nebenkosten pauschal [€]", "zahl", 0, 1000000, stellen=2, breite=95),
    Feld("rabatt", "Rabatt erlaubt", "auswahl", auswahl="janein", breite=70),
    Feld("bemerkung", "Bemerkung", breite=200),
    # Angebotswesen P1 (Patrick 20.11.2026): Staffelrabatt je Stufe, Zukauf-Einstand und Preis von Hand je Mengenzeile
    Feld("rabatt_proz", "Staffelrabatt [%]", "zahl", 0, 100, stellen=1, breite=80),
    Feld("zukauf_ek", "Zukauf-Einstand abweichend [€/Einheit]", "zahl", 0, 100000000, stellen=2, breite=110),
    Feld("preis_hand", "Preis von Hand [€/Einheit]", "zahl", 0, 100000000, stellen=2, breite=100),
    Feld("preis_hand_grund", "Grund für den Preis von Hand", breite=180),
    Feld("preis_hand_von", "Preis von Hand gesetzt von", breite=100),
    Feld("preis_hand_am", "Preis von Hand gesetzt am", breite=120),
    Feld("preis_hand_alt", "Berechneter Preis beim Festsetzen [€/Einheit]", "zahl", 0, 100000000, stellen=2, breite=100),
)
STUFE_FELD = {f.name: f for f in STUFE_FELDER}
# Mengenzeile einer Stufe (Tabelle staffeln; die übrigen Spalten der Tabelle stammen aus Schema 13–35)
MENGE_FELDER = tuple(STUFE_FELD[n] for n in ("schluessel", "menge", "bis"))
# je Mengenzeile (nicht je Stufe): Zukauf-Einstand und Preis von Hand mit Protokoll (Wer, Wann, Grund, berechnet)
MENGE_PREIS = ("zukauf_ek", "preis_hand", "preis_hand_grund", "preis_hand_von", "preis_hand_am", "preis_hand_alt")
# Einstellungen einer Stufe (Tabelle staffel_stufen): wie im Angebot, dazu die Sonderwerte der Preisschicht
_KOPF_FELD = {f.name: f for f in ANGEBOT_KOPF}
EINSTELLUNG_FELDER = (
    Feld("bezeichnung", "Bezeichnung", breite=160),
    STUFE_FELD["gewinn"],
    *[f for f in KALKULATION if f.name not in ("gewinn", "gewinn_material", "aufschlag_blech", "aufschlag_zukauf", "ruesten_abmessung_eur",
                                               "ruesten_angebot_eur", "rabatt", "frachtfrei_ab", "mindestwert")],
    _KOPF_FELD["fracht"], _KOPF_FELD["skonto"],
    *(STUFE_FELD[n] for n in ("mat_zuschlag", "mat_art", "verlust", "mat_grundpreis", "zuschlag_fertigung", "ruesten",
                              "arbeitsgang", "arbeitsgang_min", "arbeitsgang_satz", "arbeitsgang_eur", "neben_einheit",
                              "neben_pauschal", "rabatt", "rabatt_proz", "bemerkung")),
    Feld("laenge_auto", "Lieferlänge je Stufe wählen", "auswahl", auswahl="janein", breite=80),
    Feld("meterpreise", "Materialpreis je Abmessung [€/m]"),     # JSON {Abmessung: €/m}
)
EINSTELLUNG_FELD = {f.name: f for f in EINSTELLUNG_FELDER}
# C-2026-005 (Patrick 04.12.2026, Konzept freigegeben: Variante B+): jede Stufe ein vollständiges Einzelangebot. Jedes
# Feld des Angebotskopfs (angebot.KOPF inkl. Kalkulation) ist hier eingeordnet (tests/test_staffel_kontext.py prüft das):
#   EIGEN     = je Stufe einstellbar; leer = wie Hauptangebot (gekoppelt), Wert = individuell
#   GEMEINSAM = bewusst immer der Wert des Hauptangebots (Kunde, Varianten, Abruf/Rahmen, Positionsvorgaben)
#   NUMMER    = Nummer der Stufe ist Hauptnummer + "-S" + Stufennummer (staffel_stufen.kennung), nie frei
# Die Werte der eigenen Felder stehen in den Spalten von staffel_stufen (EINSTELLUNG_FELDER, wie bisher) oder, für alle
# übrigen, als JSON in staffel_stufen.kopf (KOPF_JSON). Namen im JSON = Namen des Angebotskopfs: "rabatt" ist dort der
# Rabatt in %, "bemerkung" die Angebotsbemerkung (die Spalten rabatt = „Rabatt erlaubt“ und bemerkung = Notiz der Stufe
# behalten ihre Bedeutung).
EIGEN, GEMEINSAM, NUMMER = "eigen", "gemeinsam", "nummer"
_GEMEINSAM = {"kundennr", "kunde", "varianten", "material_vorgabe", "neuteile", "wiederholt", *ABRUF_FELDER}
STUFE_KOPF_KLASSE = {f.name: NUMMER if f.name == "nummer" else GEMEINSAM if f.name in _GEMEINSAM else EIGEN
                     for f in ANGEBOT_KOPF}
# eigene Felder, die schon eine Spalte in staffel_stufen haben (gleiche Bedeutung wie im Angebot)
SPALTEN_EIGEN = tuple(n for n in EINSTELLUNG_FELD if STUFE_KOPF_KLASSE.get(n) == EIGEN and n not in ("rabatt", "bemerkung"))
KOPF_JSON = tuple(n for n, k in STUFE_KOPF_KLASSE.items() if k == EIGEN and n not in SPALTEN_EIGEN)
# Weitere Werte im JSON der Stufe, die kein Feld des Angebotskopfs sind (C-2026-005 P4, Entscheidung E6): IDs der
# allgemeinen Zusatzarbeiten des Hauptangebots, die im Einzelangebot der Stufe NICHT stehen (leer = alle wie Hauptangebot)
ZUSATZ_AUS = "zusatz_aus"
# Zusatzarbeiten je Staffel (Patrick 16.12.2026): Preise der Zusatzarbeiten in dieser Stufe {Name: {preis, kosten, fix,
# mindest, pos: {Pos.-Nr.: {…}}}} (zusatz_mehr.preise_lesen; leer = wie Hauptangebot) und Menge/Preis der allgemeinen
# Zusatzarbeiten im Einzelangebot der Stufe {ID: {menge, preis}}
ZUSATZ_PREISE = zusatz_mehr.ZUSATZ_PREISE
ZUSATZ_GLOBAL = "zusatz_global_stufe"
GEWINDE_PREISE = zusatz_mehr.GEWINDE_PREISE         # Paket H (24.12.2026): Gewinde je Stufe
JSON_FELDER = KOPF_JSON + (ZUSATZ_AUS, ZUSATZ_PREISE, ZUSATZ_GLOBAL, GEWINDE_PREISE)
# eigene Felder ohne Einfluss auf Preis und Schnittplan (nur Text im Angebot): nicht in der Prüfsumme der Mengenläufe.
# Allgemeine Zusatzarbeiten laufen nicht in der Staffel (zusatz_global.ohne), nur im Einzelangebot als eigene Zeilen
OHNE_RECHNUNG = (ZUSATZ_AUS, ZUSATZ_GLOBAL, "bemerkung", "kundenreferenz", "projekt", "lieferzeit_art", "lieferzeit_wert", "lieferzeit_zusatz",
                 "bearbeiter", "teilbestell_vorbehalt", "englisch", "kunde_ansprech_uid", "kunde_ansprech", "liefer_uid",
                 "lieferadresse", "skonto_tage")
# Verwaltung der Stufe als Einzelangebot (Schema 111): Werte, Vorlage, Kennung, Status, Versand. Die Sperre gegen
# Überschreiben läuft über die Versionsnummer je Zeile (datenbank.VERSION_TABELLEN), keine eigene Spalte
STUFE_VERWALTUNG = (
    Feld("kopf", "Angebotswerte der Stufe (JSON)"),
    Feld("kopf_vorlage", "Werte des Hauptangebots bei der letzten Übernahme (JSON)"),
    Feld("kennung", "Unterkennung der Stufe (z. B. S1)"),
    Feld("status", "Status der Stufe"),
    Feld("versand", "Erzeugte Dokumente der Stufe (JSON)"),
    Feld("geaendert", "Geändert am"),
)


def kopf_werte(stufe):
    """Individuelle Werte der Stufe aus dem JSON staffel_stufen.kopf: {Feld: Wert}, nur Felder aus KOPF_JSON und
    nur gesetzte Werte (leer = wie Hauptangebot). Kaputtes JSON gilt als leer."""
    roh = (stufe or {}).get("kopf")
    if isinstance(roh, str):
        try:
            roh = json.loads(roh) if roh.strip() else {}
        except ValueError:
            roh = {}
    if not isinstance(roh, dict):
        return {}
    return {n: w for n, w in roh.items() if n in JSON_FELDER and w is not None and w != "" and w != [] and w != {}}


def kopf_werte_text(werte):
    """{Feld: Wert} als gespeicherter JSON-Text (leere Werte weg, unbekannte Felder: KeyError); None = keine Werte."""
    fremd = [n for n in werte or {} if n not in JSON_FELDER]
    if fremd:
        raise KeyError(", ".join(sorted(fremd)))
    w = {n: v for n, v in (werte or {}).items() if v is not None and v != "" and v != [] and v != {}}
    return json.dumps(w, ensure_ascii=False, sort_keys=True, default=str) if w else None


# Herkunft eines Werts der Stufe (C-2026-005 P2, Konzept 4.1): sichtbar am Feld
WIE_HAUPT, INDIVIDUELL, BERECHNET = "wie Hauptangebot", "individuell", "berechnet"


def _leer(w):
    return w is None or w == ""


def stufe_werte(stufe):
    """Alle individuellen Angebotswerte der Stufe: Spalten (SPALTEN_EIGEN) und JSON, {Feld: Wert}."""
    out = {n: stufe.get(n) for n in SPALTEN_EIGEN if not _leer((stufe or {}).get(n))}
    out.update(kopf_werte(stufe))
    return out


def vorlage(kopf):
    """Werte des Hauptangebots für alle eigenen Felder ({Feld: Wert}, leere weg): Stand, gegen den eine Stufe ihre
    gekoppelten Werte bestätigt hat (staffel_stufen.kopf_vorlage)."""
    return {n: kopf.get(n) for n, k in STUFE_KOPF_KLASSE.items() if k == EIGEN and not _leer((kopf or {}).get(n))}


def vorlage_text(kopf):
    return json.dumps(vorlage(kopf), ensure_ascii=False, sort_keys=True, default=str)


def _vorlage_lesen(stufe):
    roh = (stufe or {}).get("kopf_vorlage")
    if not roh:
        return None
    try:
        v = json.loads(roh) if isinstance(roh, str) else roh
    except ValueError:
        return None
    return v if isinstance(v, dict) else None


def _gleich(a, b):
    if _leer(a) and _leer(b):
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) < 1e-9
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def herkunft(kopf, stufe):
    """Herkunft jedes eigenen Felds der Stufe: {Feld: (Herkunft, Wert der Stufe, Wert des Hauptangebots)}.
    Individuell = eigener Wert; Berechnet = Fracht ohne eigenen Wert, wenn das Angebot sie berechnet (Menge der
    Stufe); sonst wie Hauptangebot (gekoppelt)."""
    eigen = stufe_werte(stufe)
    out = {}
    for n, k in STUFE_KOPF_KLASSE.items():
        if k != EIGEN:
            continue
        haupt = (kopf or {}).get(n)
        if n in eigen:
            out[n] = (INDIVIDUELL, eigen[n], haupt)
        elif n == "fracht" and fracht_angebot.modus(kopf or {}) == fracht_angebot.BERECHNET:
            out[n] = (BERECHNET, None, haupt)
        else:
            out[n] = (WIE_HAUPT, None, haupt)
    return out


def hauptangebot_geaendert(kopf, stufe):
    """Gekoppelte Felder, die sich im Hauptangebot seit der letzten Bestätigung bzw. Übernahme der Stufe geändert
    haben: [(Feld, alter Wert, neuer Wert)]. Die Stufe rechnet schon mit dem neuen Wert (gekoppelt, E3); das ist nur
    der Hinweis darauf. Ohne gespeicherte Vorlage (ältere Stufen): keine."""
    v = _vorlage_lesen(stufe)
    if v is None:
        return []
    eigen = stufe_werte(stufe)
    jetzt = vorlage(kopf)
    return [(n, v.get(n), jetzt.get(n)) for n, k in STUFE_KOPF_KLASSE.items()
            if k == EIGEN and n not in eigen and not _gleich(v.get(n), jetzt.get(n))]


def uebernahme_vorschau(kopf, stufe):
    """Vorschau für „Werte aus Hauptangebot übernehmen …“: je Feld mit eigenem Wert oder geändertem Hauptangebot
    dict(feld, titel, stufe, haupt, herkunft, haken). Individuelle Werte sind nicht vorgehakt (werden nie ungefragt
    überschrieben), geänderte gekoppelte schon (sie gelten ohnehin; der Haken bestätigt sie). Stufe = bisheriger
    Wert der Stufe (eigener Wert bzw. Stand bei der letzten Übernahme)."""
    titel = {f.name: f.titel for f in ANGEBOT_KOPF}
    titel.update({n: f.titel for n, f in EINSTELLUNG_FELD.items() if n in SPALTEN_EIGEN})
    geaendert = {n: (alt, neu) for n, alt, neu in hauptangebot_geaendert(kopf, stufe)}
    out = []
    for n, (h, w, haupt) in herkunft(kopf, stufe).items():
        if h == INDIVIDUELL:            # auch bei gleichem Wert: Übernehmen koppelt ihn wieder
            out.append(dict(feld=n, titel=titel.get(n, n), stufe=w, haupt=haupt, herkunft=h, haken=False))
        elif n in geaendert:
            out.append(dict(feld=n, titel=titel.get(n, n), stufe=geaendert[n][0], haupt=haupt, herkunft=h,
                            haken=True))
    return out


def zuruecksetzen_werte(stufe, felder=None):
    """Änderungen, die Felder der Stufe wieder an das Hauptangebot koppeln: (Spalten {Feld: None}, JSON-Felder
    {Feld: None}); felder=None = alle eigenen Felder."""
    alle = stufe_werte(stufe)
    wahl = set(alle) if felder is None else set(felder) & set(alle)
    return ({n: None for n in wahl if n in SPALTEN_EIGEN}, {n: None for n in wahl if n in JSON_FELDER})


def nummer_der_stufe(nummer, kennung):
    """Nummer des Einzelangebots einer Stufe: '2026-00042' + 'S1' -> '2026-00042-S1' (Entscheidung E2)."""
    return f"{str(nummer or '').strip()}-{kennung}" if kennung else str(nummer or "").strip()
# gehen in den Mengenlauf (Kalkulation) ein: seit VERSION 6 alle Kalkulationswerte der Stufe wie im Angebot (Gewinn,
# Zuschlag Fremdleistung, Faktor Laserzeit, Eilzuschlag …), damit der Preis der Stufe immer der Preis der zentralen
# Kalkulation ist; nur die Sonderwerte unter „Erweitert“ (STAFFEL_EXTRA) wirken sofort in der Preisschicht
LAUF_FELDER = ("ruesten_abmessung", "pauschale_abmessung", "programmierung_zeit", "programmierung_kontur", "programmierung_teil",
               "angebotsaufschlag", "handling_beistellung", "fracht", "skonto", "meterpreise", "laenge_auto",
               *(f.name for f in KALKULATION if f.name in EINSTELLUNG_FELD and f.name not in (
                   "ruesten_abmessung", "pauschale_abmessung", "programmierung_zeit", "programmierung_kontur",
                   "programmierung_teil", "angebotsaufschlag", "handling_beistellung")))
# Sonderwerte der Staffel, die es im normalen Angebot nicht gibt: sie wirken als Zu- bzw. Abschlag auf den Preis der
# zentralen Kalkulation (Unterschied der Preisschicht mit und ohne diese Werte, staffeln.stufe_bepreisen)
STAFFEL_EXTRA = ("mat_zuschlag", "mat_art", "verlust", "mat_grundpreis", "zuschlag_fertigung", "ruesten", "arbeitsgang",
                 "arbeitsgang_min", "arbeitsgang_satz", "arbeitsgang_eur", "neben_einheit", "neben_pauschal",
                 "rabatt_proz", "zukauf_ek", "preis_hand")
# in der Stufe wie im Angebot (Hauptwerte), die übrigen unter „Erweitert“
HAUPT = ("gewinn", "zuschlag_fremdleistung", "ruesten_abmessung", "pauschale_abmessung", "programmierung_zeit",
         "programmierung_kontur", "angebotsaufschlag", "handling_beistellung", "fracht", "skonto")
assert ZAHLUNG[0] == "skonto"
# unter 'Erweiterte Einstellungen' (ausgeblendet, solange keine Stufe einen Wert hat)
ERWEITERT = ("bis", "programmierung_teil", "verlust", "mat_grundpreis", "zuschlag_fertigung", "ruesten", "arbeitsgang", "arbeitsgang_min",
             "arbeitsgang_satz", "arbeitsgang_eur", "neben_einheit", "neben_pauschal", "rabatt", "rabatt_proz")
AUSWAHL = {"zuschlag_art": [PROZENT, EURO], "ruesten": [UMLEGEN, SEPARAT], "janein": ["ja", "nein"]}
# Einstellungen, die in den Mengenlauf eingehen (Zuschläge und Gewinn wirken erst in der Preisschicht)
EINST_LAUF = ("ruesten_abmessung", "pauschale_abmessung", "programmierung_zeit", "programmierung_kontur", "programmierung_teil", "angebotsaufschlag",
              "handling_beistellung")
EINST_LAENGEN = ("laenge_mindest_eur", "laenge_mindest_anteil", "zuschnitt_verlust", "zuschnitt_puffer", "zuschnitt_kosten",
                 "haendler_mehr_kurz", "haendler_mehr_lang", "haendler_mehr_grenze", "laenge_auto_huellkreis",
                 "laenge_auto", "laenge_vergleich")
# Einstellungen ohne Einfluss auf die Rechnung (Oberfläche, Texte, Ordner, Nummernkreise, Import): gehören nicht in die
# Prüfsumme der Mengenläufe, sonst würde z. B. jede neue Angebotsnummer alle Staffeln veralten lassen. Alle übrigen
# Einstellungen zählen (seit VERSION 6): eine Änderung an Gewinn, Zuschlägen, Gaspreisen, Runden, Verpackung … rechnet
# die Stufen neu, die Staffel zeigt nie Werte von gestern.
EINST_NICHT_RECHNEN = ("ansicht", "nav_", "fang_", "letzte_", "_letzte_", "benutzer_", "briefkopf_", "anfrage", "einkauf_",
                       "_text", "text_", "_betreff", "ordner", "logo", "passwort", "mail", "etikett", "pdf_", "ppease",
                       "sicherung", "step_", "auslastung", "csv_", "lst_", "nummern_vorrat", "akte_", "archiv",
                       "datenschutz", "reklamation", "nachfassen", "wiedervorlage", "signatur", "bedingungen", "agb_",
                       "eigene_domains", "englisch", "_hinweis", "online_", "erp_",
                       "preiswaechter", "preisalter", "loeschschutz", "fenster", "spalten", "merker", "dxf_", "blech_dxf",
                       "staffeln_standard", "angebote_zeitraum", "anfragen_", "rueckfrage_", "auftraege_aktiv",
                       "lager_aktiv", "fertigung_status", "nachkalk_schwelle", "preisluecke", "rueckmeldung_")


def einst_rechnen(einst):
    """Einstellungen, die in die Prüfsumme der Mengenläufe gehören (alle außer EINST_NICHT_RECHNEN)."""
    out = {n: w for n, w in (einst or {}).items() if not any(t in n for t in EINST_NICHT_RECHNEN)}
    # Reststücke in der Verschachtelung nur mit Lager UND Reststücken (rechnen.reste_an): lager_aktiv zählt dann mit
    # (A-2026-010, A9-01); ohne Reststücke bleibt die Prüfsumme wie bisher
    if (einst or {}).get("reste_aktiv") == "ja":
        out["lager_aktiv"] = einst.get("lager_aktiv")
    return out


def txt(v):
    """Schlüssel immer als Text vergleichen; ganze Zahlen ohne Nachkommastellen (Txt in Staffel.bas)."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        return str(int(v)) if float(v) == int(v) else repr(float(v))
    return str(v).strip()


def _zahl(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def je_satz(p):
    n = _zahl(p.get("je_satz"))
    return n if n >= 1 else 1


def pruefen(stufe, positionen, alle=None):
    """Prüfspalte der Staffeln: erster Fehler der Stufe oder Art des Schlüssels. alle = alle Stufen des Angebots
    (für doppelte und überlappende Mengenbereiche)."""
    schl = txt(stufe.get("schluessel"))
    if not schl:
        return ""
    fehl = fehler(stufe, positionen, alle)
    if fehl:
        return "FEHLER: " + fehl[0][1]
    n = sum(1 for p in positionen if txt(p.get("satz")) == schl)
    if n:
        return f"Satz mit {n} Positionen"
    return "Position"


def _hat_schluessel(schl, positionen):
    return any(txt(p.get("satz")) == schl for p in positionen) or any(txt(p.get("pos")) == schl for p in positionen)


def _wert(stufe, name):
    w = stufe.get(name)
    return None if w is None or w == "" else w


def mengen_je_schluessel(alle):
    """{Schlüssel: Mengen ab aufsteigend} aller Stufen (für bis_wirksam). Gleiche Mengen behalten ihre Reihenfolge
    (stabil sortiert), damit die erste gefundene Menge dieselbe ist wie mit min() über die ganze Liste. NaN fällt weg
    (war mit '>' nie 'nächste Menge')."""
    out = {}
    for s in alle or ():
        m = _zahl(s.get("menge"))
        out.setdefault(txt(s.get("schluessel")), [])
        if m == m:
            out[txt(s.get("schluessel"))].append(m)
    for m in out.values():
        m.sort()
    return out


def bis_wirksam(stufe, alle, mengen=None):
    """Höchstmenge der Stufe: eingetragen oder (leer) nächste Menge ab desselben Schlüssels − 1; None = offen.
    mengen: mengen_je_schluessel(alle), wenn schon vorhanden (C-2026-010 R-01: sonst durchsucht jeder Aufruf alle
    Stufen, und fehler() ruft bis_wirksam für jede andere Stufe – bei 100 Stufen 50.500 Suchen je Anzeige)."""
    if isinstance(_wert(stufe, "bis"), (int, float)):
        return stufe["bis"]
    schl, ab = txt(stufe.get("schluessel")), _zahl(stufe.get("menge"))
    if ab != ab:                    # NaN: kein Vergleich trifft zu
        return None
    m = (mengen if mengen is not None else mengen_je_schluessel(alle)).get(schl) or ()
    i = bisect.bisect_right(m, ab)
    return m[i] - 1 if i < len(m) else None


def fehler(stufe, positionen, alle=None):
    """Eingabefehler einer Stufe: [(Feld, Text)]. Leere Liste = in Ordnung."""
    out = []
    schl = txt(stufe.get("schluessel"))
    if schl and not _hat_schluessel(schl, positionen):
        out.append(("schluessel", "Satz/Pos. nicht im Angebot"))
    ab = stufe.get("menge")
    if not isinstance(ab, (int, float)) or ab < 1 or ab != int(ab):
        out.append(("menge", "Menge fehlt"))
        return out
    bis = _wert(stufe, "bis")
    if isinstance(bis, (int, float)) and bis < ab:
        out.append(("bis", "Menge bis kleiner als Menge ab"))
    for f in STUFE_FELDER:          # Zahlen im zulässigen Bereich (z. B. aus einer geänderten Datei)
        w = _wert(stufe, f.name)
        if f.art in ("zahl", "ganz") and w is not None:
            if not isinstance(w, (int, float)) or (f.von is not None and w < f.von) or (f.bis is not None and w > f.bis):
                out.append((f.name, f"{f.titel}: unzulässiger Wert"))
        elif f.art == "auswahl" and w is not None and w not in AUSWAHL[f.auswahl]:
            out.append((f.name, f"{f.titel}: unzulässiger Wert"))
    rabatt = stufe.get("rabatt") == "ja"
    mz = _wert(stufe, "mat_zuschlag")
    if isinstance(mz, (int, float)):
        if mz < 0 and not rabatt:
            out.append(("mat_zuschlag", "negativer Materialzuschlag nur mit 'Rabatt erlaubt'"))
        elif (stufe.get("mat_art") or PROZENT) == PROZENT and not -100 <= mz <= 500:
            out.append(("mat_zuschlag", "Materialzuschlag zwischen −100 % und 500 %"))
    g = _wert(stufe, "gewinn")
    if isinstance(g, (int, float)) and g < 0 and not rabatt:
        out.append(("gewinn", "negativer Gewinn nur mit 'Rabatt erlaubt'"))
    if schl and alle:
        gleich = [s for s in alle if s is not stufe and s.get("id", object()) != stufe.get("id", 0)
                  and txt(s.get("schluessel")) == schl and isinstance(s.get("menge"), (int, float))]
        if any(s["menge"] == ab for s in gleich):
            out.append(("menge", "Menge doppelt"))
        else:
            mengen = mengen_je_schluessel(alle)
            ende = bis_wirksam(stufe, alle, mengen)
            for s in gleich:
                s_ende = bis_wirksam(s, alle, mengen)
                if (s["menge"] > ab and ende is not None and ende >= s["menge"]) \
                        or (s["menge"] < ab and s_ende is not None and s_ende >= ab):
                    out.append(("bis", "Mengenbereich überschneidet sich mit einer anderen Stufe"))
                    break
    return out


def auswahl(positionen):
    """Was sich als Stufe wählen lässt: jeder Satz und jede Position ohne Satz (mit Profil oder Zukaufteil).
    Ergebnis: [(Schlüssel, Anzeigetext, aktuelle Menge in Sätzen bzw. Stück oder None)]."""
    saetze, einzeln = {}, []
    for p in positionen:
        if not position_aktiv(p):
            continue
        s = txt(p.get("satz"))
        if s:
            saetze.setdefault(s, []).append(p)
        elif txt(p.get("pos")):
            menge = int(_zahl(p.get("stueck"))) if _zahl(p.get("stueck")) >= 1 else None
            text = f"Pos. {txt(p.get('pos'))}" + "".join(f" – {p[n]}" for n in ("artikel", "bezeichnung") if p.get(n))
            einzeln.append((txt(p.get("pos")), text, menge))
    out = []
    for s, ps in saetze.items():
        mengen = {int(_zahl(p.get("stueck")) // je_satz(p)) for p in ps if _zahl(p.get("stueck")) >= 1}
        menge = mengen.pop() if len(mengen) == 1 else None
        pos = ", ".join(txt(p.get("pos")) for p in ps)
        out.append((s, f"Satz {s} ({len(ps)} Pos.: {pos})", menge or None))
    return out + einzeln


def aus_anfrage(positionen, je_artikel=None, mengen=None):
    """Stufen aus einer sicher erkannten Staffel der Anfrage (Patrick 17.11.2026: „Wenn Staffeln sicher erkannt werden,
    dann sollen diese auch direkt angelegt werden“). je_artikel = {Artikel: [50, 100, 250]} aus der Mengenzelle des
    Anfrageformulars (genau dieser Artikel), mengen = [10, 50, 100] aus der Mail („Preise für 10 / 50 / 100 Stk“, gilt
    für alle Positionen und Sätze, nur ohne Staffel je Artikel). Stufe i: Teile mit Staffel die i-te Menge, alle
    anderen ihre Menge im Angebot. Nicht sicher (nur Hinweis, keine Stufe): Staffeln unterschiedlich lang, ein Teil
    mit Staffel steckt in einem Satz bzw. ist nicht im Angebot, eine Position ohne Menge.
    Ergebnis (Stufen [[(Schlüssel, Menge)]], Hinweis oder '')."""
    from .formular import _schluessel
    wahl = auswahl(positionen)
    je = {_schluessel(a): list(v) for a, v in (je_artikel or {}).items() if a and v and len(v) >= 2}
    if je:
        laengen = {len(v) for v in je.values()}
        if len(laengen) != 1:
            return [], "Staffeln je Teil unterschiedlich lang – Stufen bitte von Hand anlegen"
        n = laengen.pop()
        pos_je = {}
        for p in positionen:
            k = _schluessel(p.get("artikel"))
            if k in je and position_aktiv(p):
                if txt(p.get("satz")):
                    return [], f"Staffel für {p.get('artikel')} (in Satz {txt(p.get('satz'))}) – Stufen bitte von Hand anlegen"
                pos_je[txt(p.get("pos"))] = je[k]
        if not pos_je:
            return [], ""
        stufen = []
        for i in range(n):
            zeilen = []
            for schl, _, menge in wahl:
                m = pos_je[schl][i] if schl in pos_je else menge
                if not m:
                    return [], "Staffel angefragt, eine Position hat keine Stückzahl – Stufen bitte von Hand anlegen"
                zeilen.append((schl, m))
            stufen.append(zeilen)
        return stufen, ""
    mengen = [int(m) for m in mengen or () if m]
    if len(mengen) >= 2 and mengen == sorted(set(mengen)) and wahl:
        return [[(schl, m) for schl, _, _ in wahl] for m in mengen], ""
    return [], ""


def standard_faktoren(text):
    """Faktoren der Standard-Staffeln aus der Einstellung, z. B. '1; 2; 5' -> [1, 2, 5]. Trennzeichen ; oder
    Leerzeichen, Komma als Dezimalzeichen; ungültige, doppelte und Werte ≤ 0 entfallen, höchstens 10 Faktoren."""
    out = []
    for t in str(text or "").replace(";", " ").split():
        try:
            f = float(t.replace(",", "."))
            f = int(f) if f == int(f) else f
        except (ValueError, OverflowError):        # auch "inf" und "nan"
            continue
        if f > 0 and f not in out:
            out.append(f)
    return out[:10]


def standard_menge(menge, faktor):
    """Menge einer Standard-Staffel: Menge × Faktor, kaufmännisch gerundet, mindestens 1."""
    return max(1, int(menge * faktor + 0.5))


def gueltige(stufen):
    """Stufen, die gerechnet werden: Schlüssel gefüllt und Menge ≥ 1 (höchstens MAX_STUFEN)."""
    return [s for s in stufen if txt(s.get("schluessel")) and _zahl(s.get("menge")) >= 1][:MAX_STUFEN]


def szenario(schl, menge, positionen):
    """Stückzahlen eines Rechenlaufs. Ergebnis: (ist_satz, {Index: Stückzahl}, Bezeichnung)."""
    ist_satz = any(txt(p.get("satz")) == schl for p in positionen) and bool(schl)
    mengen, bez = {}, ""
    for i, p in enumerate(positionen):
        if not position_aktiv(p):
            continue
        if (txt(p.get("satz")) == schl) if ist_satz else (txt(p.get("pos")) == schl):
            mengen[i] = menge * (je_satz(p) if ist_satz else 1)
            if len(bez) < 60:
                if ist_satz:
                    bez += (", " if bez else "Pos. ") + txt(p.get("pos"))
                else:
                    bez = txt(p.get("bezeichnung"))
    return ist_satz, mengen, bez




# ------------------------------------------------------------------ Kennung und Nummer der Stufe (C-2026-005 P6-A)
KENNUNG_VORN = "S"


def kennung_text(n):
    """Kennung der n-ten vergebenen Stufe: 1 -> 'S1'."""
    return f"{KENNUNG_VORN}{int(n)}"


def kennung_zahl(kennung):
    """'S2' -> 2; alles andere (leer, 'S', 'X1') -> 0."""
    k = str(kennung or "").strip().upper()
    return int(k[1:]) if k.startswith(KENNUNG_VORN) and k[1:].isdigit() else 0


def bezug_lesen(text):
    """angebote.staffel_bezug (JSON) als dict; leer oder unlesbar = {}."""
    if isinstance(text, dict):
        return text
    try:
        d = json.loads(text) if text else {}
    except (TypeError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


# ------------------------------------------------------------------ Prüfsumme: Kopffelder (A-2026-010, A9-01)
# Jedes Feld des Angebotskopfs ist genau einer Gruppe zugeordnet (tests/test_staffel_pruefsumme.py prüft das gegen die
# Spalten der Tabelle angebote): ein neues Kopffeld ohne Zuordnung zählt vorsichtshalber mit (lieber einmal zu viel
# rechnen als ein veralteter Preis).
KOPF_FEST = ("maschine", "stange", "fracht", "skonto", "zeitbasis")
# Preisschicht des Angebots (Verpackung je Angebot, Neuteile, Zahlungsziel, Kundenregeln) nur, wenn gesetzt
KOPF_PREIS = ("verpackung", "neuteile", "zahlungsziel", "kundennr", "bg_lose")
# Frachtfelder nur, wenn gesetzt: ältere Angebote behalten ihre Prüfsumme (keine unnötigen Mengenläufe)
KOPF_FRACHT = ("fracht_modus", "fracht_umlage", "fracht_sendung", "fracht_auto", "fracht_plz", "fracht_land",
               "fracht_km",
               "laengenwahl",      # übernommene Lieferlängen gelten auch in den Stufen
               "aufschlag_blech", "aufschlag_zukauf",      # Aufschlag Bleche bzw. Zukaufteile des Angebots
               "ruesten_abmessung_eur", "ruesten_angebot_eur",     # Rüsten als fester Betrag
               "muster_darstellung",       # Musterkosten umlegen oder als eigene Zeile
               # C-2026-005 Befund B1 = A9-01 (#824): liest der Rechenkern aus dem Kopf, fehlten in der Prüfsumme
               "zeugnis_31", "wiederholt", "nesting", "radien", "rohrarten", "erp_preise",
               *ABRUF_FELDER)              # Abruf-/Rahmenangebot: Einmalkosten auf die Jahresmenge, Lagerzins
# Weitere Kopffelder, die der Mengenlauf liest (A-2026-010, Ergänzung zu A9-01): naht_stangen (Nahtlage der
# Lieferstange, Prüfung der Nahtvorgabe je Position) und die Zusatzarbeiten des Kopfs außer den allgemeinen (z. B. je
# Satz). Sie zählen nur, wenn gesetzt: ältere Angebote ohne den Wert behalten ihre Prüfsumme.
KOPF_RECHNEN = ("naht_stangen", "zusatz")
# datum nur mit automatisch berechneter Fracht (Tarif und Dieselzuschlag gelten nach Datum)
KOPF_RECHNEN_FRACHT_AUTO = ("datum",)
# Kopffelder ohne Einfluss auf den Mengenlauf: Nummern, Kunde/Ansprechpartner (Kundenregeln laufen über kundennr),
# Texte, Lieferzeit, Status, Zeitstempel, Versand, gespeicherte Ergebnisse und Felder, die stufe_kopf ausdrücklich
# entfernt (Stangen von Hand gelten nur für die Menge des Angebots). Ihre Änderung lässt keine Stufe veralten.
KOPF_NICHT_RECHNEN = ("id", "uid", "nummer", "angelegt", "geaendert", "stand", "kunde", "kunde_ansprech", "kunde_ansprech_uid",
                      "kundenreferenz", "projekt", "bearbeiter", "bemerkung", "auftragsnr", "englisch", "lieferadresse",
                      "liefer_uid", "liefertermin", "liefertermin_frei_haus", "lieferzeit_art", "lieferzeit_wert",
                      "lieferzeit_zusatz", "skonto_tage", "teilbestell_vorbehalt", "einmal_zeile", "material_vorgabe",
                      "vorgang", "freigabe", "versand", "vk_am", "vk_netto", "vk_gewinn", "optimiert_am",
                      "optimiert_erstmals", "optimiert_hand", "ergebnis", "staffelpreise", "nachkalkulation",
                      "palettenschein", "ersetzt_durch", "fassung_basis", "fremd", "fremd_stand", "varianten",
                      "satz_daten", "stangen_vorgabe", "stangen_hand",
                      "staffel_bezug")     # Kennungszähler bzw. Verknüpfung des Einzelangebots (P6-A)
# Kalkulationswerte des Kopfs (angebot.KALKULATION, Mindestauftragswert an/aus) gehen über die Einstellungen des
# Angebots (rechnen.einstellungen_angebot) in die Prüfsumme ein, nicht noch einmal über den Kopf.
KOPF_UEBER_EINST = tuple(f.name for f in KALKULATION) + ("mindestpreis_anwenden",)
# Festgeschriebene Preisbasis: das Angebot rechnet mit den Stammdaten nach rechnen.preisbasis_anwenden; diese (k,
# tabellen) stehen schon in der Prüfsumme. Der Snapshot selbst ändert sich auch beim Versand (verschickt), das allein
# soll keine Stufe veralten lassen.
KOPF_UEBER_STAMM = ("preisbasis",)


def _leer(w):
    return w is None or w == "" or w == {} or w == [] or w == "[]" or w == "{}"


def kopf_rechnen(kopf, bekannt=()):
    """Kopffelder für die Prüfsumme außer den schon ausdrücklich gehashten (bekannt): KOPF_RECHNEN und jedes nicht
    zugeordnete Feld, jeweils nur wenn gesetzt; datum nur mit automatischer Fracht; Zusatzarbeiten ohne die
    allgemeinen (die laufen nicht in der Staffel, zusatz_global.ohne) und ohne ihre Darstellung im Kundenangebot. Felder mit „_“ vorn sind Laufzeitwerte der
    Oberfläche und zählen nie."""
    kopf = kopf or {}
    out = {}
    for n, w in kopf.items():
        if n in bekannt or n.startswith("_") or n in KOPF_NICHT_RECHNEN or n in KOPF_UEBER_EINST \
                or n in KOPF_UEBER_STAMM or n in KOPF_RECHNEN_FRACHT_AUTO:
            continue
        if n == "zusatz":           # Darstellung im Kundenangebot (zusammengefasst/detailliert …) rechnet nicht
            w = {a: b for a, b in zusatz_global._zusatz(zusatz_global.ohne(kopf)).items()
                 if a != zusatz_global.SCHLUESSEL_DARSTELLUNG}
        if not _leer(w):
            out[n] = w
    if fracht_angebot.auto(kopf):
        out.update({n: kopf.get(n) for n in KOPF_RECHNEN_FRACHT_AUTO})
    return out


# ------------------------------------------------------------------ Mengenlauf
def _gemeinsam(kopf, positionen, k, tabellen, einst):
    """Eingaben, die für alle Stufen gleich in den Mengenlauf eingehen."""
    felder, preis_felder, fracht_felder = KOPF_FEST, KOPF_PREIS, KOPF_FRACHT
    # Blech-Daten (Richtpreis je Stufe) nur, wenn ein Blechteil aus dem Blech-Editor im Angebot ist
    if "blech" in tabellen and not any(blech.lesen(p.get("technik")) for p in positionen):
        tabellen = {n: w for n, w in tabellen.items() if n != "blech"}
    kopf_werte = {f: kopf.get(f) for f in felder + tuple(n for n in fracht_felder + preis_felder if kopf.get(n) is not None)}
    kopf_werte.update(kopf_rechnen(kopf, bekannt=felder + fracht_felder + preis_felder))     # A9-01
    return [kopf_werte,
            [{a: b for a, b in p.items() if a not in ("id", "angebot_id", "nr", "zeile")} for p in positionen],
            [k.profile, k.werkstoffe, k.maschinen, k.oberflaechen], tabellen,
            einst_rechnen(einst), VERSION]


def _hash(daten):
    return hashlib.sha1(json.dumps(daten, default=str, sort_keys=True).encode()).hexdigest()


def gruppieren(mengenzeilen, stufen_daten=None):
    """[(Stufe, [Mengenzeilen])] in der Reihenfolge der Stufen (nur Stufen mit gültigen Mengenzeilen). Mengenzeilen
    ohne bekannte Stufe bilden je eine eigene Stufe mit ihren eigenen Werten (ältere Aufrufe)."""
    nach = {st["id"]: (st, []) for st in sorted(stufen_daten or (), key=lambda x: (_zahl(x.get("nr")), x["id"]))}
    lose = []
    for z in gueltige(mengenzeilen):
        if z.get("stufe_id") in nach:
            nach[z["stufe_id"]][1].append(z)
        else:
            lose.append((z, [z]))
    return [(st, mz) for st, mz in nach.values() if mz] + lose


def stufe_nummern(stufen_daten):
    """{Stufen-ID: laufende Nummer 1, 2, 3 …}."""
    return {st["id"]: n for n, st in enumerate(sorted(stufen_daten or (), key=lambda x: (_zahl(x.get("nr")), x["id"])), 1)}


def abmessung(p):
    """Abmessung für den Materialpreis einer Stufe: 'Profil · Werkstoff' (mit Oberfläche, wenn nicht roh)."""
    ob = rechnen.oberflaeche_von(p)
    return " · ".join([txt(p.get("profil_id")), txt(p.get("werkstoff_id"))] + ([ob] if ob else []))


def abmessungen(positionen):
    """Abmessungen der Rohrlaserteile mit eigenem Material: [(Abmessung, [Positionsnummern])]."""
    out = {}
    for p in positionen:
        if position_aktiv(p) and not rechnen.kein_laserteil(p) and not rechnen.beigestellt(p) and txt(p.get("profil_id")):
            out.setdefault(abmessung(p), []).append(txt(p.get("pos")))
    return list(out.items())


def meterpreise(stufe):
    """Materialpreise der Stufe {Abmessung: €/m} (nur Werte > 0)."""
    m = (stufe or {}).get("meterpreise")
    if isinstance(m, str):
        try:
            m = json.loads(m)
        except ValueError:
            m = None
    return {a: w for a, w in (m or {}).items() if isinstance(w, (int, float)) and not isinstance(w, bool) and w > 0}


def stufe_kopf(kopf, stufe):
    """Angebotskopf mit den Werten der Stufe (leer = Angebot): Kalkulationswerte, Fracht (fester Betrag) und Skonto."""
    k2 = dict(kopf)
    k2.pop("stangen_vorgabe", None)     # von Hand vorgegebene Stangen gelten nur für die Menge des Angebots
    k2.pop("stangen_hand", None)        # Belegung von Hand ebenso (die Strategie je Abmessung gilt für alle Stufen)
    for f in KALKULATION:
        w = (stufe or {}).get(f.name)
        if isinstance(w, (int, float)) and not isinstance(w, bool):
            k2[f.name] = w
    w = (stufe or {}).get("fracht")
    if isinstance(w, (int, float)) and not isinstance(w, bool) and stufe.get("schluessel") is None:
        k2.update(fracht=w, fracht_modus=fracht_angebot.MANUELL, fracht_auto=None)
    w = (stufe or {}).get("skonto")
    if isinstance(w, (int, float)) and not isinstance(w, bool) and stufe.get("schluessel") is None:
        k2["skonto"] = w
    if stufe and stufe.get("schluessel") is None:       # C-2026-005: übrige eigene Felder der Stufe (JSON)
        eigen = kopf_werte(stufe)
        k2.update({n: w for n, w in eigen.items() if n in KOPF_JSON})
        if isinstance(stufe.get("fracht"), (int, float)) and not isinstance(stufe.get("fracht"), bool):
            # fester Betrag der Stufe (Reiter Einstellungen) geht der Frachtart im JSON vor
            k2.update(fracht=stufe["fracht"], fracht_modus=fracht_angebot.MANUELL, fracht_auto=None)
        else:
            k2["fracht_sendung"] = _fracht_der_stufe(kopf, eigen)
        zp = zusatz_mehr.preise_lesen(eigen.get(ZUSATZ_PREISE))
        gp = zusatz_mehr.gewinde_preise_lesen(eigen.get(GEWINDE_PREISE))
        if zp or gp:    # Preise der Zusatzarbeiten/Gewinde in dieser Stufe (Rechenkern liest sie aus dem Kopf)
            z = dict(zusatz_global._zusatz(k2))
            if zp:
                z[ZUSATZ_PREISE] = zp
            if gp:
                z[GEWINDE_PREISE] = gp
            k2["zusatz"] = z
    return k2


def zusatz_preise(stufe):
    """Preise der Zusatzarbeiten in der Stufe (bereinigt, leer = wie Hauptangebot)."""
    if not stufe or stufe.get("schluessel") is not None:
        return {}
    return zusatz_mehr.preise_lesen(kopf_werte(stufe).get(ZUSATZ_PREISE))


def gewinde_preise(stufe):
    """Preise der Gewinde in der Stufe (bereinigt, leer = wie Hauptangebot), Paket H."""
    if not stufe or stufe.get("schluessel") is not None:
        return {}
    return zusatz_mehr.gewinde_preise_lesen(kopf_werte(stufe).get(GEWINDE_PREISE))


FRACHT_ZIEL = ("fracht_plz", "fracht_land", "fracht_km")
FRACHT_ZIEL_FEHLT = ("Ziel der Fracht weicht vom Hauptangebot ab: im Fenster der Stufe (Reiter Angebotsdaten) "
                     "„Fracht der Stufe berechnen“ ausführen")


def _ziel(kopf):
    """(PLZ, Land, km) einer Fracht wie fracht_angebot.auto_rechnen sie liest."""
    km = kopf.get("fracht_km")
    return ((kopf.get("fracht_plz") or "").strip(), (kopf.get("fracht_land") or "DE").upper(),
            km if isinstance(km, (int, float)) and not isinstance(km, bool) and km > 0 else None)


def fracht_ziel_eigen(kopf, stufe):
    """Hat die Stufe ein eigenes Frachtziel (PLZ, Land oder km anders als das Hauptangebot)? (C-2026-005 P5)"""
    eigen = kopf_werte(stufe or {})
    if not any(eigen.get(n) not in (None, "") for n in FRACHT_ZIEL):
        return False
    return _ziel(dict(kopf, **{n: eigen.get(n) for n in FRACHT_ZIEL if eigen.get(n) not in (None, "")})) != _ziel(kopf)


def _sendung_passt(d, ziel):
    s = (d or {}).get("sendung") or {}
    from . import entfernung
    km = s.get("km") if s.get("km_quelle") == entfernung.QUELLE_HAND else None
    return ((s.get("plz") or "").strip(), (s.get("land") or "DE").upper()) == ziel[:2] and (ziel[2] is None or
                                                                                         km == ziel[2])


def _fracht_der_stufe(kopf, eigen):
    """Frachtberechnung, mit der die Stufe rechnet (P5, Konzept 4.3): die eigene der Stufe, solange ihr Ziel gilt;
    ohne eigenes Ziel die des Hauptangebots (dessen Tarifkopie mit der Menge der Stufe, wie bisher); mit eigenem Ziel
    und ohne passende eigene Berechnung ein Fehler (nie still mit dem Ziel des Hauptangebots rechnen)."""
    ziel = _ziel(dict(kopf, **{n: eigen.get(n) for n in FRACHT_ZIEL if eigen.get(n) not in (None, "")}))
    d = fracht_angebot.daten({"fracht_sendung": eigen.get("fracht_sendung")})
    if d and _sendung_passt(d, ziel):
        return d
    if ziel == _ziel(kopf):
        return kopf.get("fracht_sendung")
    return {"fehler": FRACHT_ZIEL_FEHLT}


def stufe_positionen(kopf, positionen, stufe, mz, k, tabellen):
    """Positionen mit den Stückzahlen der Stufe und ihre Werte (für die Fracht der Stufe): (lauf, werte)."""
    kopf = stufe_kopf(kopf, stufe)
    mengen = {}
    for z in mz:
        mengen.update(szenario(txt(z.get("schluessel")), z["menge"], positionen)[1])
    lauf = [dict(p, stueck=mengen.get(i), abruf_basis=p.get("stueck")) for i, p in enumerate(positionen)]
    for i, p in enumerate(positionen):
        if ist_muster(p):
            lauf[i] = dict(lauf[i], muster=None) if i in mengen else dict(lauf[i], stueck=p.get("stueck"))
    return lauf, [rechnen.position_werte(p, kopf, k, tabellen) if position_aktiv(p) else None for p in lauf]


def stufe_fracht_berechnen(fdaten, kopf, positionen, stufe, mz, k, tabellen, kunde, einst):
    """„Fracht der Stufe berechnen“ (P5): Zone, Tarif und Tarifkopie für das Ziel und die Menge der Stufe über
    denselben Frachtweg wie das Angebot (fracht_angebot.auto_rechnen). Ein Packplan von Hand gilt nicht je Stufe
    (Konzept 4.3), gewählte Zusatzleistungen schon. Ergebnis: dict für fracht_sendung der Stufe."""
    k2 = stufe_kopf(kopf, stufe)
    haupt = dict(fracht_angebot.daten(kopf) or {})
    haupt.pop("packplan", None)
    k2["fracht_sendung"] = haupt
    lauf, werte = stufe_positionen(kopf, positionen, stufe, mz, k, tabellen)
    return fracht_angebot.auto_rechnen(fdaten, k2, lauf, werte, kunde, einst)


def stufe_kontext(kopf, stufe):
    """Vollständiger Angebotskopf der Stufe als Einzelangebot (C-2026-005): Hauptangebot, darüber alle individuellen
    Werte der Stufe (Spalten und JSON); gemeinsame Felder und die Nummer bleiben die des Hauptangebots. Rechnet wie
    stufe_kopf; dazu nur die allgemeinen Zusatzarbeiten, die im Einzelangebot der Stufe stehen (E6)."""
    k2 = stufe_kopf(kopf, stufe)
    if stufe and stufe.get("schluessel") is None and (kopf_werte(stufe).get(ZUSATZ_AUS)
                                                     or kopf_werte(stufe).get(ZUSATZ_GLOBAL)):
        z = dict(zusatz_global._zusatz(k2))      # k2: mit den Preisen der Zusatzarbeiten der Stufe
        z[zusatz_global.SCHLUESSEL] = stufe_zusatz(kopf, stufe)
        k2["zusatz"] = z
    return k2


def stufe_zusatz(kopf, stufe):
    """Allgemeine Zusatzarbeiten im Einzelangebot der Stufe: die des Hauptangebots ohne die abgewählten (E6), mit
    Menge und Preis der Stufe, wo gesetzt (16.12.2026)."""
    aus = set(kopf_werte(stufe or {}).get(ZUSATZ_AUS) or [])
    eigen = zusatz_global_stufe(stufe)
    out = []
    for e in zusatz_global.liste(kopf):
        if e.get("id") in aus:
            continue
        w = eigen.get(e.get("id")) or {}
        out.append(dict(e, **w) if w else e)
    return out


def zusatz_global_stufe(stufe):
    """Menge/Preis der allgemeinen Zusatzarbeiten in der Stufe {ID: {menge, preis}} (nur gültige Zahlen >= 0)."""
    roh = kopf_werte(stufe or {}).get(ZUSATZ_GLOBAL)
    if isinstance(roh, str):
        try:
            roh = json.loads(roh)
        except ValueError:
            roh = None
    out = {}
    for i, w in (roh or {}).items() if isinstance(roh, dict) else ():
        e = {n: zusatz_mehr.zahl(w.get(n)) for n in ("menge", "preis")
             if isinstance(w, dict) and zusatz_mehr.zahl(w.get(n)) is not None}
        if e:
            out[str(i)] = e
    return out


def stufe_zusatz_zeilen(kopf, stufe, basis_netto):
    """Gerechnete Zeilen der allgemeinen Zusatzarbeiten im Einzelangebot der Stufe (zusatz_global.zeilen) und ihre
    Summe: ([Zeile], Summe €). basis_netto = Netto der Positionen der Stufe (für %-Einträge)."""
    z = zusatz_global.zeilen(stufe_zusatz(kopf, stufe), basis_netto or 0)
    return z, round(sum(r["gesamt"] for r in z), 2)


def stufe_einst(kopf, stufe, einst):
    """Einstellungen einer Stufe: die des Angebots mit den Kalkulationswerten der Stufe."""
    kalk = {f.name: (stufe or {}).get(f.name) for f in KALKULATION}
    if stufe and stufe.get("schluessel") is None:       # C-2026-005: Kalkulationswerte aus dem JSON (z. B. Rabatt %)
        kalk.update({n: w for n, w in kopf_werte(stufe).items() if n in kalk or n == "mindestpreis_anwenden"})
    return rechnen.einstellungen_angebot(kalk, einst)


def lauf_kennung(gemeinsam, stufe, mz):
    """Prüfsumme eines Mengenlaufs: gemeinsame Eingaben, Mengenzeilen und die Werte der Stufe, die in die
    Kalkulation eingehen (LAUF_FELDER)."""
    g = gemeinsam if isinstance(gemeinsam, str) else _hash(gemeinsam)
    werte = {f: stufe.get(f) for f in LAUF_FELDER if stufe.get(f) not in (None, "")} \
        if stufe.get("schluessel") is None else {}
    if stufe.get("schluessel") is None:     # C-2026-005: rechenwirksame Werte aus dem JSON (leer: Prüfsumme wie bisher)
        werte.update({"kopf:" + n: w for n, w in kopf_werte(stufe).items() if n not in OHNE_RECHNUNG})
    return _hash([g, sorted((txt(z.get("schluessel")), z.get("menge")) for z in mz), werte])


def stufe_kennung(gemeinsam, schl, menge):
    """Prüfsumme des Mengenlaufs einer einzelnen Mengenzeile (eigene Stufe ohne Werte)."""
    return lauf_kennung(gemeinsam, {"schluessel": schl}, [dict(schluessel=schl, menge=menge)])


def _zusammen(stufe, z):
    """Werte einer Mengenzeile für die Preisschicht: Einstellungen der Stufe + Schlüssel, Menge, bis, ID."""
    if stufe is z:
        return z
    out = {f.name: stufe.get(f.name) for f in EINSTELLUNG_FELDER}
    out.update({n: z.get(n) for n in ("id", "schluessel", "menge", "bis") + MENGE_PREIS})
    return out


def rechnen_alle(kopf, positionen, stufen, k, tabellen, einst, fortschritt=None, alt=None, ohne_lauf=False,
                 stufen_daten=None):
    """Alle gültigen Stufen rechnen. stufen = Mengenzeilen (Tabelle staffeln), stufen_daten = Stufen mit ihren
    Einstellungen (Tabelle staffel_stufen). Ergebnis: je Mengenzeile ein dict (Spalten aus SPALTEN, bausteine,
    Preise, stufe_nr, gemeinsam = Stufe mit mehreren Mengenzeilen).
    alt: bisherige Zeilen; Stufen mit unveränderter Prüfsumme werden übernommen statt neu optimiert.
    ohne_lauf: nur die Preisschicht; Stufen ohne passenden Mengenlauf bekommen Zeilen 'VERALTET'.
    fortschritt(i, n) wird vor jedem Mengenlauf aufgerufen und kann mit False abbrechen (Ergebnis dann None)."""
    from . import diagnose          # Rechenzeit je Rechenkern (Performance-Monitoring 21.11.2026)
    # Mengenläufe teilen die Schnittzeiten je Position (Stückzahl geht nicht ein, rechnen.schnittzeiten_teilen)
    with diagnose.messen("Staffeln" if not ohne_lauf else "Staffeln (nur Preise)"), rechnen.schnittzeiten_teilen():
        return _rechnen_alle(kopf, positionen, stufen, k, tabellen, einst, fortschritt, alt, ohne_lauf, stufen_daten)


def _rechnen_alle(kopf, positionen, stufen, k, tabellen, einst, fortschritt=None, alt=None, ohne_lauf=False,
                  stufen_daten=None):
    g = _hash(_gemeinsam(kopf, positionen, k, tabellen, einst))
    vorher = {(z.get("kennung_stufe"), txt(z.get("schluessel")), z.get("menge")): z for z in alt or ()
              if z.get("bausteine") or z.get("hinweis")}
    gruppen = gruppieren(stufen, stufen_daten)
    nummer = stufe_nummern(stufen_daten)

    # Prüfsumme je Stufe einmal (C-2026-010 R-03: vorher dreimal je Stufe und Lauf)
    kennungen = [lauf_kennung(g, st, mz) for st, mz in gruppen]
    da = [all((kenn, txt(z["schluessel"]), z["menge"]) in vorher for z in mz)
          for kenn, (_, mz) in zip(kennungen, gruppen)]
    neu = [x for x, d in zip(gruppen, da) if not d]
    # doppelte Mengen und Mengenbereiche nur unter Stufen mit denselben Sätzen und Positionen vergleichen
    art = {id(st): frozenset(txt(z["schluessel"]) for z in mz) for st, mz in gruppen}
    vergleich = {a: [z for st, mz in gruppen if art[id(st)] == a for z in mz] for a in set(art.values())}
    zeilen, n = [], 0
    for lfd, (st, mz) in enumerate(gruppen, 1):
        kenn = kennungen[lfd - 1]
        if da[lfd - 1]:
            lz = [dict(vorher[(kenn, txt(z["schluessel"]), z["menge"])]) for z in mz]
        elif ohne_lauf:
            lz = []
            for z in mz:
                ist_satz = any(txt(p.get("satz")) == txt(z["schluessel"]) for p in positionen)
                x = dict.fromkeys(SPALTEN)
                x.update(schluessel=txt(z["schluessel"]), menge=z["menge"], einheit="Satz" if ist_satz else "Stück",
                         bausteine=None, hinweis="VERALTET – wird neu gerechnet")
                lz.append(x)
        else:
            if fortschritt and fortschritt(n, len(neu)) is False:
                return None
            n += 1
            lz = stufe_lauf(kopf, positionen, st, mz, k, tabellen, einst)
            for x in lz:
                x["kennung_stufe"] = kenn
        for x, z in zip(lz, mz):
            x.update(stufe_id=z.get("id"), stufe=st.get("id") if st is not z else None,
                     stufe_nr=nummer.get(st.get("id"), lfd) if st is not z else lfd, gemeinsam=len(mz) > 1,
                     stufe_name=st.get("bezeichnung") if st is not z else None)
        zeilen += stufe_bepreisen(lz, st, mz, stufe_einst(kopf, st, einst), vergleich[art[id(st)]], positionen)
    return zeilen


def stufe_bepreisen(lz, stufe, mz, einst, alle=None, positionen=None):
    """Preis jeder Mengenzeile einer Stufe = Preis der zentralen Kalkulation (Master-Prompt Patrick 24.11.2026:
    „eine Staffelmenge muss exakt so kalkuliert werden wie ein normales Angebot mit derselben Menge“).

    Der Mengenlauf rechnet die Stufe mit rechnen.optimieren und rechnen.kalkulation wie ein Angebot (mit
    Preisschicht des Angebots: Verpackung, Finanzierung, Rabatt, Runden, Frachtfrei, Mindestauftragswert …); deren
    Verkaufspreis (bausteine['verkauf']) ist der Preis der Stufe. Die Preisschicht der Staffel (preise) zerlegt ihn in
    Material, Fertigung, Gemeinkosten, Gewinn … und rechnet die Sonderwerte der Stufe unter „Erweitert“
    (STAFFEL_EXTRA, Mindestmarge der Staffel), die es im Angebot nicht gibt: als Unterschied der Preisschicht mit und
    ohne diese Werte, also als Zu- bzw. Abschlag auf den Preis der Kalkulation. Ohne Sonderwerte ist der Preis der
    Stufe der Preis der Kalkulation bis auf den Cent (tests/test_staffel_wie_angebot.py)."""
    fertig = _bepreisen(lz, stufe, mz, einst, alle, positionen)
    neutral = _bepreisen(lz, stufe, mz, einst, alle, positionen, neutral=True)
    out = []
    for (x, w, e, anh), (xn, _, _, _) in zip(fertig, neutral):
        b = x.get("bausteine") or {}
        if x.get("preis") and xn.get("preis") and isinstance(b.get("verkauf"), (int, float)):
            # Musterkosten als eigene Zeile stehen in der Kalkulation neben den Teilen (summen: verkauf + einmalig)
            vk = b["verkauf"] + _zahl(xn["preis"].get("muster_einmalig"))
            angleich = dict(betrag=vk - xn["preis"]["netto"], gehoben=_zahl(b.get("mindest_angebot")) > 0,
                            extra=any(_wert(w, n) is not None for n in STAFFEL_EXTRA)
                            or xn["preis"]["netto"] != x["preis"]["netto"])
            x = preise_anwenden(x, w, e, alle, positionen, anhebung=anh, angleich=angleich)
        out.append(x)
    return out


def _bepreisen(lz, stufe, mz, einst, alle=None, positionen=None, neutral=False):
    """Preisschicht der Staffel für alle Mengenzeilen einer Stufe; der Mindestpreis gilt für die ganze Stufe (alle
    Stückpreise anteilig angehoben), Nebenkosten pauschal nach Anteil am Verkaufspreis. neutral: ohne die Sonderwerte
    der Staffel (STAFFEL_EXTRA, Mindestmarge), so wie die Kalkulation des Angebots rechnet.
    Ergebnis: [(bepreiste Zeile, Werte, Einstellungen, Anhebung auf den Mindestpreis)]."""
    vk = [_zahl((x.get("bausteine") or {}).get("verkauf")) for x in lz]
    summe_vk = sum(vk)
    werte = []
    for x, z, v in zip(lz, mz, vk):
        w = _zusammen(stufe, z)
        if neutral:
            w = {n: (None if n in STAFFEL_EXTRA else v_) for n, v_ in w.items()}
        if len(mz) > 1 and _zahl(w.get("neben_pauschal")):
            w = dict(w, neben_pauschal=w["neben_pauschal"] * (v / summe_vk if summe_vk else 1 / len(mz)))
        werte.append(w)
    if neutral:
        einst = dict(einst, mindestmarge_staffel="nein")
    ohne = dict(einst, mindestpreis=0)
    erste = [preise_anwenden(x, w, ohne, alle, positionen) for x, w in zip(lz, werte)]
    if rechnen.gewinn_stufen(einst):
        # gestaffelter Gewinn (Patrick 29.10.2026): ein Satz nach dem Wert der ganzen Stufe, wie im Angebot; Zeilen
        # mit eigenem Gewinn der Stufe rechnen mit diesem und zählen nicht mit
        basis = sum(x["preis"]["gewinn_basis"] for x in erste if x.get("preis") and x["wirksam"]["gewinn_stufen"])
        einst = dict(einst, gewinn=gewinn_satz(basis, rechnen.gewinn_stufen(einst)), gewinn_bis_1=0)
        ohne = dict(einst, mindestpreis=0)
        erste = [preise_anwenden(x, w, ohne, alle, positionen) for x, w in zip(lz, werte)]
    mindest = _zahl(einst.get("mindestpreis"))
    netto = sum(x["preis"]["ware"] for x in erste if x.get("preis"))      # ab 26.10.2026 Ware, davor Verkaufspreis
    if not (mindest > 0 and 0 < netto < mindest):
        return [(preise_anwenden(x, w, einst, alle, positionen, anhebung=0.0), w, einst, 0.0) for x, w in zip(lz, werte)]
    faktor = mindest / netto
    neu = rechnen.neue_preisregeln(einst)
    out = []
    for x, w, e in zip(lz, werte, erste):
        anh = (e["preis"]["ware"] * (faktor - 1) / (1 - e["preis"]["skonto_anteil"] if neu else 1)
               if e.get("preis") else 0.0)
        out.append((preise_anwenden(x, w, einst, alle, positionen, anhebung=anh), w, einst, anh))
    return out


def stufe_rechnen(kopf, positionen, schl, menge, k, tabellen, einst, mit_preis=True, stufe=None):
    """Mengenlauf einer einzelnen Mengenzeile als eigene Stufe; mit_preis: gleich mit den Werten der Stufe (stufe,
    leer = Angebot) bepreisen."""
    z = dict(stufe or {}, schluessel=schl, menge=menge)
    x = stufe_lauf(kopf, positionen, z, [z], k, tabellen, einst)[0]
    return stufe_bepreisen([x], z, [z], stufe_einst(kopf, z, einst))[0] if mit_preis else x


# (Name, Feld je Teil, Erklärung) der Fertigung und des Rüstens je Satz bzw. Position
_FERTIGUNG = (("Laser schneiden", "laser_schneiden_teil", "Schneidzeit × Stundensatz Laser"),
              ("Schneidgas", "schneidgas_teil", "Gas aus Düse und Druck × €/m³ bzw. Schneidzeit × Zuschlag €/h"),
              ("Gewinde", "gewinde_teil", "Gewindezeit × Stundensatz bzw. Festpreis"),
              ("Weitere Arbeitsschritte", "arbeit_teil", "Reiter Zeiten & Arbeitskosten"),
              ("Zusatzarbeiten", "zusatz_eigen_teil", "Stammdaten Zusatzarbeiten"),
              ("Handling Kundenmaterial", "handling_teil", "€/m × Stangenlänge Kundenmaterial"),
              ("Qualität (Prüfplan)", "qualitaet_teil", "Merkmale × Messzeit × geprüfte Teile + Erstmuster + Protokoll"),
              ("Schweißbaugruppe", "bg_laufend_eigen_teil", "Nahtgruppen und Arbeitsgänge der Baugruppe"),
              ("Ausschuss", "ausschuss_fert_teil", "Ausschuss auf Laserzeit, Gewinde und Schneidgas"))
_RUESTEN = (("Rüsten Maschine", "ruesten_maschine_teil", "Rüstzeit der Maschine, auf alle Teile der Stufe umgelegt"),
            ("Rüsten je Abmessung", "ruesten_abm_teil", "Rüstzeit je Abmessung, auf deren Teile umgelegt"),
            ("Stangenwechsel", "stangenwechsel_teil", "Stangenwechsel der Stufe, auf alle Teile umgelegt"),
            ("Schweißbaugruppe einmalig", "bg_einmal_ruesten_teil",
             "Rüstzeit und Einmalbeträge der Arbeitsgänge (Vorrichtung …), einmal je Stufe"))


# Bausteine der letzten Preisschicht der Kalkulation (preisschicht.FELDER + Preis von Hand je Baugruppe) mit Anzeigename
PREISSCHICHT = ("mannlos", "neuteil", "regel", "verpackung", "finanzierung", "frachtfrei", "rabatt", "rundung", "preis_hand")
PREISSCHICHT_NAME = {"mannlos": "Mannlose Laufzeit", "neuteil": "Neuteil-Zuschlag", "regel": "Angebotsregeln (Zuschlag)",
                     "verpackung": "Verpackung (Stammdaten)", "finanzierung": "Finanzierung", "frachtfrei": "Frachtfrei ab Warenwert",
                     "rabatt": "Rabatt des Angebots", "rundung": "Preis gerundet", "preis_hand": "Preis von Hand je Baugruppe"}
# als Kosten (ohne Gewinn) zählen Verpackung und Finanzierung, Frachtfrei mindert die Fracht; die übrigen ändern den Gewinn
PREISSCHICHT_KOSTEN = ("verpackung", "finanzierung")


def _bausteine_teil(kz, idx, summen):
    """Kostenbausteine der Positionen idx (ein Satz bzw. eine Position) aus der Kalkulation der Stufe."""
    zeilen = [kz[i] for i in idx if kz[i] is not None]

    def summe(n):
        return sum(_zahl(z.get(n)) * _zahl(z.get("stueck")) for z in zeilen)
    fert = [(n, summe(f), e) for n, f, e in _FERTIGUNG if n == "Laser schneiden" or abs(summe(f)) >= 0.005]
    ruest = [(n, summe(f), e) for n, f, e in _RUESTEN if n == "Rüsten Maschine" or abs(summe(f)) >= 0.005]
    ohne_preis = sum(1 for z in zeilen if not z["material_gruppe"] and not z.get("zukaufteil") and not z.get("baugruppe")
                     and not (z.get("kundenmaterial") and z["eingeplant"]))      # Kundenmaterial: 0 € ist richtig
    # Material mit Schrotterlös (Gutschrift, negativ) und Ausschuss wie in der Kalkulation (Plan B2, B5)
    material = summe("material_teil") + summe("schrott_teil") + summe("ausschuss_mat_teil") + summe("lagerzins_teil")
    return dict(material=material, material_fehlt=ohne_preis, fertigung=fert, ruesten=ruest,
                fremd=summe("zusatz_fremd_teil") + summe("bg_fremd_staffel_teil"),
                bg_getrennt=(summe("bg_getrennt_eigen_teil"), summe("bg_getrennt_fremd_teil")),
                pauschalen=summe("pauschale_abm_teil"),
                programmierung=summe("programmierung_anteil"), angebotsaufschlag=summe("angebotsaufschlag_teil"),
                fracht=summe("fracht_teil"), skonto_satz=summen["skonto_satz"], satz_maschine=summen["satz_maschine"],
                zukauf_einstand=summe("zukauf_einstand_teil"), zukauf_aufschlag=summe("zukauf_aufschlag_teil"),
                zukauf_fehlt=sum(_zahl(z.get("zukauf_fehlt")) for z in zeilen), verkauf=summe("preis_teil"),
                # Musterteile: umgelegter Anteil (Selbstkosten mit Gewinn, Zukaufteile ohne; Fracht steckt in
                # fracht_teil) bzw. als eigene Zeile (Selbstkosten, Zukaufteile, Fracht)
                muster=(summe("muster_selbst_teil"), summe("muster_zukauf_teil")),
                muster_getrennt=(summe("muster_getrennt_selbst_teil"), summe("muster_getrennt_zukauf_teil"),
                                 summe("muster_getrennt_fracht_teil")),
                # Material der Muster für den Gewinn auf Material (Prüfung Kalkulationsbasis 8)
                muster_mat=(summe("muster_mat_teil"), summe("muster_getrennt_mat_teil")),
                # Preisschicht des Angebots (preisschicht.anwenden: Verpackung, Finanzierung, Rabatt, Runden …), Beträge
                # ohne Skonto wie dort; der Preis der Stufe ist die Kalkulation (verkauf), diese Teile zeigen woraus
                preisschicht={n: summe(f"{n}_teil") for n in PREISSCHICHT if abs(summe(f"{n}_teil")) >= 1e-9},
                mindest_angebot=summe("mindestpreis_teil"))


def richtpreis_zeilen(e, p, daten):
    """Staffelzeilen (ab, Preis) des Preisstands, die vom Blech-Editor stammen: die beim Übernehmen gemerkten
    (e['richtpreise']); ältere Positionen ohne Merkliste: (None, Richtpreis für die Stückzahl der Position) = jede
    Zeile mit diesem Preis."""
    out = {(float(r["ab"]), round(float(r["preis"]), 2)) for r in e.get("richtpreise") or ()
           if isinstance(r, dict) and isinstance(r.get("ab"), (int, float)) and isinstance(r.get("preis"), (int, float))}
    if not out and daten:
        rp = blech.rechnen(dict(e, stueck=p.get("stueck") or e.get("stueck")), daten.get("werkstoffe") or {},
                           daten.get("laser") or [], daten.get("einst")).get("richtpreis")
        if rp:
            out |= {(None, round(rp, 2))}
    return out


def blech_stand(p, stueck, daten):
    """Zukaufliste eines Blechteils aus dem Blech-Editor für die Stückzahl einer Stufe: EK aus dem Einkauf, wenn
    eine Staffelzeile ab ≤ Stückzahl nicht vom Blech-Editor stammt, sonst der Richtpreis für diese Stückzahl neu
    gerechnet (daten = tabellen['blech']: werkstoffe, laser, einst). Ergebnis: (Liste, Hinweis) oder (None, None),
    wenn alles bleibt (gleiche Stückzahl wie im Angebot, kein Blechteil, Daten fehlen)."""
    e = blech.lesen(p.get("technik"))
    liste = zukauf.json_liste(p.get("zukauf"))
    if e is None or not liste or not rechnen.ist_zukaufteil(p) or not stueck or stueck == p.get("stueck"):
        return None, None
    st = dict(liste[0].get("stand") or {})
    bezug = dict(st.get("bezug") or {})
    richt = richtpreis_zeilen(e, p, daten)
    preise_rp = {pr for ab, pr in richt if ab is None}         # nur ältere Positionen: am Preis erkannt

    def vom_editor(z):
        return (float(z["ab"]), round(float(z["preis"]), 2)) in richt or round(float(z["preis"]), 2) in preise_rp
    verbrauch = float(zukauf.dez(liste[0].get("menge")) or 1) * zukauf.bezugsmenge(liste[0], p, stueck)
    einkauf = [z for z in zukauf.staffel_sortiert(bezug.get("preise")) if z["preis"] > 0 and not vom_editor(z)]
    pos = txt(p.get("pos"))
    if any(float(z["ab"]) <= verbrauch for z in einkauf):
        bezug["preise"] = [dict(ab=float(z["ab"]), preis=float(z["preis"])) for z in einkauf]
        z = zukauf.staffel_wahl(einkauf, verbrauch)
        text = f"Pos. {pos} Blech: EK Einkauf ab {rechnen.zahl(float(z['ab']), 0)} St"
    else:
        if not daten:
            return None, None
        erg = blech.rechnen(dict(e, stueck=stueck), daten.get("werkstoffe") or {}, daten.get("laser") or [],
                            daten.get("einst"))
        if not erg.get("richtpreis"):
            return None, None
        # Richtpreis je Stück: ohne Preiseinheit und Rabatt des Lieferanten
        bezug.update(preise=[dict(ab=1, preis=erg["richtpreis"])], preiseinheit=1, rabatt=None)
        text = f"Pos. {pos} Blech: Richtpreis {rechnen.zahl(erg['richtpreis'], 2)} € für {stueck:g} St"
    st["bezug"] = bezug
    return [dict(liste[0], stand=st)] + liste[1:], text


def drehfraes_stand(p, stueck, einst, kaufm=True):
    """Wie blech_stand für ein Dreh-/Frästeil mit Richtpreis (drehfraes_preis): EK aus dem Einkauf, wenn eine
    Staffelzeile ab ≤ Stückzahl nicht vom Richtpreis stammt (gemerkt in technik['richtpreise']), sonst der
    Richtpreis für die Stückzahl der Stufe neu gerechnet (Rüsten verteilt sich auf mehr oder weniger Teile).
    Ergebnis: (Liste, Hinweis) oder (None, None)."""
    from . import drehfraes_preis
    e = drehfraes_preis.lesen(p.get("technik"))
    liste = zukauf.json_liste(p.get("zukauf"))
    if e is None or not liste or not rechnen.ist_zukaufteil(p) or not stueck or stueck == p.get("stueck") \
            or einst is None:
        return None, None
    st = dict(liste[0].get("stand") or {})
    bezug = dict(st.get("bezug") or {})
    richt = {(float(r["ab"]), round(float(r["preis"]), 2)) for r in e.get("richtpreise") or ()
             if isinstance(r, dict) and isinstance(r.get("ab"), (int, float)) and isinstance(r.get("preis"), (int, float))}
    verbrauch = float(zukauf.dez(liste[0].get("menge")) or 1) * zukauf.bezugsmenge(liste[0], p, stueck)
    einkauf = [z for z in zukauf.staffel_sortiert(bezug.get("preise")) if z["preis"] > 0
               and (float(z["ab"]), round(float(z["preis"]), 2)) not in richt]
    pos = txt(p.get("pos"))
    if any(float(z["ab"]) <= verbrauch for z in einkauf):
        bezug["preise"] = [dict(ab=float(z["ab"]), preis=float(z["preis"])) for z in einkauf]
        z = zukauf.staffel_wahl(einkauf, verbrauch)
        text = f"Pos. {pos} Dreh-/Frästeil: EK Einkauf ab {rechnen.zahl(float(z['ab']), 0)} St"
    else:
        if not richt:           # EK nicht vom Richtpreis (von Hand, kleinere Mengen): bleibt
            return None, None
        rp = drehfraes_preis.rechnen(dict(e, stueck=stueck), einst, kaufm=kaufm).get("richtpreis")
        if not rp:
            return None, None
        bezug.update(preise=[dict(ab=1, preis=rp)], preiseinheit=1, rabatt=None)
        text = f"Pos. {pos} Dreh-/Frästeil: Richtpreis {rechnen.zahl(rp, 2)} € für {stueck:g} St"
    st["bezug"] = bezug
    return [dict(liste[0], stand=st)] + liste[1:], text


def stufe_lauf(kopf, positionen, stufe, mz, k, tabellen, einst):
    """Mengenlauf einer Stufe: alle Mengenzeilen zusammen optimieren und kalkulieren wie ein Auftrag (mit den
    Werten der Stufe). Ergebnis: je Mengenzeile eine Zeile mit den Bausteinen ihres Satzes bzw. ihrer Position
    (noch ohne Preisschicht)."""
    kopf = stufe_kopf(kopf, stufe)
    einst = stufe_einst(kopf, stufe, einst)
    mengen, je, doppelt = {}, [], set()
    for z in mz:
        schl = txt(z.get("schluessel"))
        ist_satz, m, bez = szenario(schl, z["menge"], positionen)
        doppelt |= set(m) & set(mengen)
        mengen.update(m)
        x = dict.fromkeys(SPALTEN)
        x.update(schluessel=schl, einheit="Satz" if ist_satz else "Stück", menge=z["menge"], bausteine=None,
                 bezeichnung=bez)
        je.append((x, m))

    def alle_mit(hinweis):
        for x, m in je:
            x["hinweis"] = hinweis if m else "FEHLER: Satz/Pos. nicht im Angebot"
        return [x for x, _ in je]
    if not mengen:
        return alle_mit("FEHLER: Satz/Pos. nicht im Angebot")
    if doppelt:
        pos = ", ".join(sorted({txt(positionen[i].get("pos")) for i in doppelt}))
        return alle_mit(f"FEHLER: Pos. {pos} steht in der Stufe doppelt (als Satz und als Position)")
    # abruf_basis: Stückzahl des Angebots; im Abruf-Angebot bleibt die Jahresmenge der Position in jeder Stufe gleich
    lauf = [dict(p, stueck=mengen.get(i), abruf_basis=p.get("stueck")) for i, p in enumerate(positionen)]
    # Musterteile (Patrick 28.10.2026, F5 a): laufen in jeder Stufe mit der Stückzahl des Angebots mit, ihre Kosten
    # gehen einmal je Stufe auf deren Menge wie Rüsten; eine Stufe für das Muster selbst rechnet es als Serienteil
    for i, p in enumerate(positionen):
        if ist_muster(p):
            lauf[i] = dict(lauf[i], muster=None) if i in mengen else dict(lauf[i], stueck=p.get("stueck"))
    blech_text = {}
    for i, p in enumerate(positionen):          # Blechteile: EK aus dem Einkauf oder Richtpreis für die Stufe
        neu, text = blech_stand(p, mengen.get(i), tabellen.get("blech"))
        if neu is None:
            neu, text = drehfraes_stand(p, mengen.get(i), tabellen.get("drehfraes"), rechnen.rundung_kaufm(tabellen))
        if neu is not None:
            lauf[i]["zukauf"] = json.dumps(neu, ensure_ascii=False)
            blech_text[i] = text
    mp = meterpreise(stufe) if stufe.get("schluessel") is None else {}
    for p in lauf:                  # Materialpreis der Stufe je Abmessung (statt des Angebots)
        if mp.get(abmessung(p)) and not rechnen.beigestellt(p):
            p["preis_m"] = mp[abmessung(p)]
    werte = [rechnen.position_werte(p, kopf, k, tabellen) if position_aktiv(p) else None for p in lauf]
    fi = fracht_angebot.stufe_details(kopf, lauf, werte)
    betrag, fracht_text, fracht_fehler = fi["betrag"], fi["text"], fi["fehler"]
    if fracht_fehler:           # nie still mit 0 € Fracht rechnen
        return alle_mit(fracht_fehler)
    if fracht_angebot.modus(kopf) == fracht_angebot.BERECHNET:     # Spalte Fracht im Reiter Staffeln (F3)
        for x, _ in je:
            x["fracht_info"] = {n: fi[n] for n in ("betrag", "ladung", "versand", "brutto", "status")}
    kopf = dict(kopf, fracht=betrag)
    # wie das Angebot: dieselben Lieferlängen, damit gleiche Mengen den gleichen Preis ergeben; auf Wunsch je Stufe
    # die empfohlene Lieferlänge (z. B. 12 m erst bei großen Mengen)
    erg = rechnen.optimieren(kopf, lauf, k, tabellen, einst, auto=stufe.get("laenge_auto") == "ja")
    if erg["neue_profile"]:      # Profil aus dem Namen gilt für diesen Lauf als angelegt
        k = kontext_aus({"profile": list(k.profile.values()) + erg["neue_profile"],
                         "werkstoffe": list(k.werkstoffe.values()), "maschinen": list(k.maschinen.values()),
                         "oberflaechen": list(k.oberflaechen.values())}, k.profilformen, k.kategorien)
    from . import zusatz_global      # Stückpreise der Stufe nur aus den Positionen (allgemeine Zusatzarbeiten extra)
    if fracht_angebot.umlage(kopf) == fracht_angebot.EIGENE:   # Fracht 2.0: Fracht als eigene Zeile, Stufen ohne
        kopf = dict(kopf, fracht_position_aus="ja")
    kz, summen = rechnen.kalkulation(zusatz_global.ohne(kopf), lauf, erg, k, tabellen, einst)
    gemeinsam = []
    if summen.get("fracht_hinweis"):
        gemeinsam.append(summen["fracht_hinweis"])
    if fracht_text:
        gemeinsam.append(fracht_text)
    je[0][0]["schnittschema"] = schnittschema(kopf, lauf, erg, k, tabellen)    # einmal je Stufe
    je[0][0]["kalkulation"] = kalkulation_der_stufe(lauf, kz, summen, einst)   # einmal je Stufe (09.11.2026)
    for x, m in je:
        if not m:
            x["hinweis"] = "FEHLER: Satz/Pos. nicht im Angebot"
            continue
        b = _bausteine_teil(kz, m, summen)
        offen = sum(_zahl(kz[i]["nicht_eingeplant"]) for i in m if kz[i] is not None)
        hinweise = sum(1 for i in m if kz[i] is not None and kz[i]["hinweis"])
        text = [f"WARNUNG: {offen:.0f} Teile nicht eingeplant"] if offen > 0 else []
        if hinweise:
            text.append(f"{hinweise} Hinweis(e) in der Kalkulation")
        text += [blech_text[i] for i in sorted(m) if i in blech_text]
        x["kalk_idx"] = sorted(m)          # Positionen des Satzes bzw. der Position (Index im Angebot)
        x.update(teile=summen["teile"], stangen=summen["stangen"], material=b["material"],
                 laser=sum(w for _, w, _ in b["fertigung"]), ruesten=sum(w for _, w, _ in b["ruesten"]), bausteine=b,
                 hinweis="; ".join(text + gemeinsam) or None)
    return [x for x, _ in je]


def schnittschema(kopf, positionen, erg, k, tabellen):
    """Schnittschema eines Mengenlaufs (Patrick 26.10.2026: je Staffel sehen, woraus der Materialpreis kommt):
    stangen = Stangen des Schnittplans (wie rechnen.optimieren), werte = rechnen.stangen_werte, abmessungen = je
    Abmessung dict(profil, werkstoff, oberflaeche, stange, kunde, positionen, stangen, laengen [[Länge, Anzahl]],
    meter, nutz_m, kg, preis_m (€/m, mit dem die Stangen rechnen), kosten (Stangenkosten inkl. Verschnitt),
    ausnutzung). None ohne Stangen."""
    if not (erg or {}).get("stangen"):
        return None
    abm = []
    for g in rechnen.material_abmessungen(kopf, positionen, erg, k, tabellen):
        if not g["stangen"]:
            continue
        abm.append(dict(profil=g["profil"], werkstoff=g["werkstoff"], oberflaeche=g["oberflaeche"], stange=g["stange"],
                        kunde=bool(g["kunde"]), positionen=[txt(x) for x in g["positionen"]], stangen=g["stangen"],
                        laengen=sorted([[ln, n] for ln, n in g["laengen"].items()]), meter=g["meter"],
                        nutz_m=g["nutz_m"], kg=g["kg"], preis_m=None if g["kunde"] else g["wirksam"],
                        kosten=g["kosten"], ausnutzung=g["ausnutzung"]))
    return dict(stangen=erg["stangen"], werte=rechnen.stangen_werte(erg, kopf, positionen, k, tabellen),
                abmessungen=abm)


def _knapp(z, leer=False):
    """Kalkulations- bzw. Zeitzeile für die Ablage: nur einfache Werte, Zahlen auf 6 Stellen gerundet; leere Werte
    nur mit leer=True (Zeitzeilen brauchen alle Schlüssel)."""
    out = {}
    for n, w in z.items():
        if isinstance(w, bool) or w is None or isinstance(w, str):
            if leer or w not in (None, ""):
                out[n] = w
        elif isinstance(w, int):
            out[n] = w
        elif isinstance(w, float):
            out[n] = round(w, 6)
    return out


def kalkulation_der_stufe(positionen, kz, summen, einst):
    """Kalkulation einer Stufe zum Anzeigen (Patrick 09.11.2026: beim Öffnen einer Staffel alle Werte wie im Angebot):
    zeilen = Kalkulationszeilen der Positionen mit Stückzahl (Spalten wie der Reiter Kalkulation, 'zeile' = Index im
    Angebot), kompakt = Zeilen der kompakten Übersicht, kosten = [(Kostenart, Betrag, fett)] wie die Summenzeile des
    Angebots, zeiten = Arbeitsschritte mit Zeiten und Kosten wie der Reiter Zeiten, teile = Teile der Stufe.
    Gewinn und Zuschläge stehen darin mit den Werten beim Mengenlauf; maßgeblich für den Preis ist die Preisschicht."""
    markiert = satzgruppen.zeilen_markieren(positionen, kz)
    mit = [z if z is not None and _zahl(z.get("stueck")) > 0 else None for z in markiert]
    return dict(zeilen=[_knapp(z) for z in mit if z is not None],
                kompakt=[_knapp(z) for z in kompakt_zeilen(positionen, mit)],
                kosten=[[t, round(w, 6) if isinstance(w, float) else w, fett]
                        for t, w, fett in rechnen.kostenarten(summen, einst)],
                zeiten=[_knapp(z, leer=True) for z in summen.get("zeiten") or ()], teile=summen.get("teile"),
                **({"zusatz": z} if (z := zusatz_aufstellung(mit)) else {}))


def zusatz_aufstellung(kz):
    """Zusatzarbeiten einer Stufe je Name (Plan Zusatzarbeiten je Staffel, Paket C): [[Name, Menge gesamt, Einheit,
    Preis je Einheit (bei verschiedenen Preisen None), Quelle, € gesamt inkl. Fixanteil/Rüsten/Mindestbetrag]]; leer
    ohne Zusatzarbeiten. € gesamt = Kosten der Zusatzarbeit (bei Preis = Verkauf der Verkaufspreis)."""
    out = {}
    for z in kz or ():
        if z is None:
            continue
        c = _zahl(z.get("stueck"))
        for e in z.get("zusatzarbeiten") or ():
            q = e.get("quelle_preis") or (f"Regel {e['regel']}" if e.get("regel") else
                                          "Preisstaffel der Stammdaten" if e.get("staffel") else "")
            a = out.setdefault(e["name"], [e["name"], 0.0, e.get("einheit") or "", e.get("preis"), q, 0.0])
            a[1] += _zahl(e.get("menge")) * c
            a[5] += _zahl(e.get("teil")) * c
            if a[3] is not None and not _gleich(a[3], e.get("preis")):
                a[3] = None
            if q and q not in a[4].split(" / "):
                a[4] = " / ".join(x for x in (a[4], q) if x)
    return [[n, round(m, 6), ei, p, q, round(g, 6)] for n, m, ei, p, q, g in out.values()]


def kalkulation_der_zeile(zeilen, z):
    """Kalkulation der Stufe einer Ergebniszeile (gespeichert an einer Zeile der Stufe) oder None."""
    if z.get("kalkulation"):
        return z["kalkulation"]
    if z.get("stufe") is None:
        return None
    return next((x["kalkulation"] for x in zeilen if x.get("stufe") == z["stufe"] and x.get("kalkulation")), None)


def schema_der_zeile(zeilen, z):
    """Schnittschema der Stufe einer Ergebniszeile (gespeichert an einer Zeile der Stufe) oder None."""
    if z.get("schnittschema"):
        return z["schnittschema"]
    if z.get("stufe") is None:
        return None
    return next((x["schnittschema"] for x in zeilen if x.get("stufe") == z["stufe"] and x.get("schnittschema")), None)


def bausteine(summen, ohne_materialpreis=0):
    """Kostenbausteine eines Mengenlaufs ohne Zuschläge und Gewinn (Beträge für die ganze Stufe).
    fertigung/ruesten: [(Arbeitsschritt, Betrag, Erklärung)]; die Arbeitsschritte kommen aus summen['zeiten'],
    Rüstzeiten der weiteren Arbeitsschritte zählen zum Rüsten, ihre Zeit je Einheit zur Fertigung."""
    fert, ruest = [], []
    for z in summen["zeiten"]:
        if z["schritt"] in ("Programmierung", "Zusatzarbeiten (€)"):
            continue
        texte = rechnen.schritt_texte(z)
        if z["schritt"] in ("Rüsten Maschine", "Rüsten je Abmessung"):
            ruest.append((z["schritt"], z["kosten"], f"{texte[1]} × {texte[4]} €/h"))
        elif z["fest"]:
            fert.append((z["schritt"], z["kosten"], f"{texte[0]}, {texte[2]} je Einheit, {texte[3]}, {texte[4]} €/h"
                         if z["satz"] is not None else "ohne Zeit (Festpreis)"))
        else:
            r = _zahl(z["ruest_min"]) / 60 * _zahl(z["satz"])
            if abs(r) >= 0.005:
                ruest.append((f"{z['schritt']} (Rüsten)", r, f"{texte[1]} × {texte[4]} €/h"))
            if abs(z["kosten"] - r) >= 0.005:
                fert.append((z["schritt"], z["kosten"] - r, f"{texte[0]} × {texte[2]}, {texte[4]} €/h"))
    zr = summen.get("zusatz_ruesten", 0.0)          # Plan X5: Rüstzeit je Los der Zusatzarbeiten zum Rüsten
    if abs(zr) >= 0.005:
        ruest.append(("Zusatzarbeiten (Rüsten je Los)", zr, "Rüstzeit je Los × Stundensatz der Zusatzarbeit"))
    if abs(summen["zusatz_eigen"] - zr) >= 0.005:
        fert.append(("Zusatzarbeiten", summen["zusatz_eigen"] - zr, "Stammdaten Zusatzarbeiten"))
    if abs(summen.get("handling_beistellung", 0)) >= 0.005:
        fert.append(("Handling Kundenmaterial", summen["handling_beistellung"], "€/m × Stangenlänge Kundenmaterial"))
    if abs(summen.get("qualitaet", 0)) >= 0.005:      # Plan X4
        fert.append(("Qualität (Prüfplan)", summen["qualitaet"],
                     "Merkmale × Messzeit × geprüfte Teile + Erstmuster + Protokoll, × Stundensatz QS"))
    if abs(summen.get("baugruppe_laufend_eigen", 0)) >= 0.005:
        fert.append(("Schweißbaugruppen", summen["baugruppe_laufend_eigen"], "Nahtgruppen und Arbeitsgänge"))
    if abs(summen.get("baugruppe_einmal_ruesten", 0)) >= 0.005:
        ruest.append(("Schweißbaugruppen einmalig", summen["baugruppe_einmal_ruesten"],
                      "Rüstzeit und Einmalbeträge der Arbeitsgänge"))
    material = summen["material"] + summen.get("schrott", 0.0) + summen.get("ausschuss_material", 0.0) \
        + summen.get("lagerzins", 0.0)
    return dict(material=material, material_fehlt=ohne_materialpreis, fertigung=fert, ruesten=ruest,
                fremd=summen["zusatz_fremd"] + summen.get("baugruppe_fremd_staffel", 0.0),
                bg_getrennt=(summen.get("baugruppe_getrennt_eigen", 0.0), summen.get("baugruppe_getrennt_fremd", 0.0)),
                pauschalen=summen["pauschalen"],
                programmierung=summen["programmierung"], angebotsaufschlag=summen["angebotsaufschlag"],
                fracht=summen["fracht"], skonto_satz=summen["skonto_satz"], satz_maschine=summen["satz_maschine"],
                zukauf_einstand=summen.get("zukauf_einstand", 0), zukauf_aufschlag=summen.get("zukauf_aufschlag", 0),
                zukauf_fehlt=summen.get("zukauf_fehlt", 0), verkauf=summen["verkauf"])


# ------------------------------------------------------------------ Preisschicht
def wirksam(stufe, einst):
    """Werte der Stufe, leere Werte aus dem Angebot (einst = rechnen.einstellungen_angebot, Prozent als Anteil).
    Ergebnis in Anteilen bzw. Euro."""
    w = lambda n: _wert(stufe, n)
    art = w("mat_art") or PROZENT
    mz = w("mat_zuschlag")
    if mz is None:
        art, mz = PROZENT, 100 * _zahl(einst.get("zuschlag_material"))
    return dict(mat_art=art, mat_zuschlag=mz / 100 if art == PROZENT else mz,
                verlust=_zahl(w("verlust")) / 100, mat_grundpreis=w("mat_grundpreis"),
                zuschlag_fertigung=(w("zuschlag_fertigung") / 100 if w("zuschlag_fertigung") is not None
                                    else _zahl(einst.get("zuschlag_fertigung")))
                + _zahl(einst.get("eilzuschlag")),      # Eilzuschlag des Angebots (Vorschlag K2)
                zuschlag_fremdleistung=_zahl(einst.get("zuschlag_fremdleistung")),
                gewinn=w("gewinn") / 100 if w("gewinn") is not None else _zahl(einst.get("gewinn")),
                # gestaffelter Gewinn nach dem Wert der Stufe, nur ohne eigenen Gewinn der Stufe (Patrick 29.10.2026)
                gewinn_stufen=[] if w("gewinn") is not None else rechnen.gewinn_stufen(einst),
                ruesten=w("ruesten") or UMLEGEN, arbeitsgang=w("arbeitsgang"),
                arbeitsgang_min=_zahl(w("arbeitsgang_min")), arbeitsgang_satz=w("arbeitsgang_satz"),
                arbeitsgang_eur=_zahl(w("arbeitsgang_eur")), neben_einheit=_zahl(w("neben_einheit")),
                neben_pauschal=_zahl(w("neben_pauschal")), mwst=_zahl(einst.get("mwst")),
                mindestpreis=_zahl(einst.get("mindestpreis")), preiseinheit_ab=_zahl(einst.get("preiseinheit_ab")),
                selbst_basis=rechnen.gewinn_auf_selbstkosten(einst), neu=rechnen.neue_preisregeln(einst),
                gewinn_material=rechnen.gewinn_material(einst),      # Prüfung Kalkulationsbasis 8 (leer = wie Gewinn)
                # Angebotswesen P1: Staffelrabatt, Zukauf-Einstand je Mengenzeile, Preis von Hand, Mindestmarge
                rabatt_proz=_zahl(w("rabatt_proz")) / 100, zukauf_ek=w("zukauf_ek"), preis_hand=w("preis_hand"),
                mindestmarge=mindestmarge(einst))


def mindestmarge(einst):
    """Mindestmarge (Anteil) als Preisuntergrenze der Staffeln: Einstellung „mindestmarge“, solange
    „mindestmarge_staffel“ nicht nein ist; 0 = aus."""
    if str((einst or {}).get("mindestmarge_staffel") or "ja") == "nein":
        return 0.0
    m = _zahl((einst or {}).get("mindestmarge"))
    return m if 0 < m < 1 else 0.0


def marge_anhebung(gewinn, anhebung_ware, selbst, m):
    """Anhebung auf die Ware (ohne Fracht und Skonto), damit die Marge (Gewinn + Anhebung) ÷ Warenwert genau die
    Mindestmarge m erreicht: m·S/(1−m) − Gewinn − bisherige Anhebung; 0, wenn die Marge schon reicht."""
    if not m or selbst <= 0:
        return 0.0
    return max(0.0, m * selbst / (1 - m) - gewinn - anhebung_ware)


def marge(gewinn, anhebung, selbst):
    """Marge am Warenwert (Patrick 26.10.2026, 3a): (Gewinn + Anhebung auf den Mindestpreis) ÷ (Selbstkosten + Gewinn +
    Anhebung), ohne Fracht und Skonto; anhebung ohne Skonto. None ohne Warenwert."""
    basis = selbst + gewinn + anhebung
    return (gewinn + anhebung) / basis if basis else None


def gewinn_satz(basis, stufen):
    """Einheitlicher Gewinnsatz für den gestaffelten Gewinn auf die Basis (rechnen.gewinn_gestaffelt)."""
    return rechnen.gewinn_gestaffelt(basis, stufen) / basis if basis > 0 else stufen[0][1]


def preise(b, menge, w, anhebung=None, angleich=None):
    """Preisschicht: Bausteine b eines Mengenlaufs, Menge der Stufe, Werte w (wirksam). Beträge für die ganze
    Stufe, ungerundet; gerundet sind nur preis_einheit, einmalig, preis_gesamt, mwst und brutto.
    Fehler (Materialpreis fehlt, Rabatt zu groß): dict mit 'fehler' und ohne Preise.
    anhebung: Anhebung auf den Mindestpreis (€, aus stufe_bepreisen für die ganze Stufe); None = Mindestpreis
    für diese Zeile allein.
    angleich: dict(betrag, gehoben, extra) aus stufe_bepreisen: Unterschied zwischen dem Verkaufspreis der zentralen
    Kalkulation und dieser Preisschicht ohne Sonderwerte (Preisschicht des Angebots: Verpackung, Rabatt, Runden …);
    er kommt auf den Preis, so dass ohne Sonderwerte genau der Preis der Kalkulation herauskommt."""
    if b["material_fehlt"] and w["mat_grundpreis"] is None:
        return dict(fehler="Materialpreis fehlt (kein Preis in den Stammdaten oder kein Schnittplan)")
    if b.get("zukauf_fehlt") and w.get("zukauf_ek") is None:
        return dict(fehler="Zukaufteil ohne Einkaufspreis")
    m0 = b["material"] if w["mat_grundpreis"] is None else w["mat_grundpreis"] * menge
    verlust = m0 * w["verlust"]
    m1 = m0 + verlust
    mz = m1 * w["mat_zuschlag"] if w["mat_art"] == PROZENT else w["mat_zuschlag"] * menge
    if m1 + mz < -1e-9:
        return dict(fehler="Materialrabatt größer als die Materialkosten")
    fert = [(n, x, e) for n, x, e in b["fertigung"]]
    if w["arbeitsgang_min"] or w["arbeitsgang_eur"]:
        satz = w["arbeitsgang_satz"] if w["arbeitsgang_satz"] is not None else b["satz_maschine"]
        x = w["arbeitsgang_min"] * menge / 60 * _zahl(satz) + w["arbeitsgang_eur"] * menge
        e = (f"{rechnen.zahl(w['arbeitsgang_min'], 2)} min × {rechnen.zahl(menge, 0)} / 60 × {rechnen.zahl(satz, 2)} €/h"
             if w["arbeitsgang_min"] else "") + (" + " if w["arbeitsgang_min"] and w["arbeitsgang_eur"] else "") \
            + (f"{rechnen.zahl(w['arbeitsgang_eur'], 2)} € × {rechnen.zahl(menge, 0)}" if w["arbeitsgang_eur"] else "")
        fert.append((w["arbeitsgang"] or "Zusätzlicher Arbeitsgang", x, e))
    f_sum = sum(x for _, x, _ in fert)
    r_sum = sum(x for _, x, _ in b["ruesten"])
    gk_f = (f_sum + r_sum) * w["zuschlag_fertigung"]
    gk_fl = b["fremd"] * w["zuschlag_fremdleistung"]
    neben = w["neben_einheit"] * menge + w["neben_pauschal"]
    ge, gf = b.get("bg_getrennt") or (0.0, 0.0)          # Einmalkosten der Baugruppen mit eigener Zeile
    bg_selbst = ge * (1 + w["zuschlag_fertigung"]) + gf * (1 + w["zuschlag_fremdleistung"])
    herstell = m0 + verlust + mz + f_sum + r_sum + gk_f + b["fremd"] + gk_fl + neben + bg_selbst
    zk_e, zk_a = b.get("zukauf_einstand", 0), b.get("zukauf_aufschlag", 0)     # fehlt in älteren Mengenläufen
    if w.get("zukauf_ek") is not None:      # Zukauf-Einstand der Staffel (P1): Aufschlag im selben Verhältnis
        neu_e = _zahl(w["zukauf_ek"]) * menge
        zk_a = zk_a * neu_e / zk_e if zk_e > 0 else 0.0
        zk_e = neu_e
    sk = min(max(b["skonto_satz"], 0), 50) / 100
    # Selbstkosten = Herstellkosten + Pauschalen + Programmierung + Angebotsaufschlag + Zukaufteile; Gewinn darauf,
    # Fracht ohne Gewinn danach (festgeschrieben vor dem 23.10.2026: Gewinn nur auf die Herstellkosten, wie bisher)
    selbst = herstell + b["pauschalen"] + b["programmierung"] + b["angebotsaufschlag"] + zk_e + zk_a
    # Musterteile: Selbstkosten der Muster einmal je Stufe (Gewinn darauf, Zukaufteile ohne); als eigene Zeile
    # zusätzlich die Fracht der Muster, alles als einmaliger Betrag (fehlt in älteren Mengenläufen)
    ms, mz_ = b.get("muster") or (0.0, 0.0)
    gs, gz, gf = b.get("muster_getrennt") or (0.0, 0.0, 0.0)
    selbst += ms + mz_ + gs + gz
    zk_e_g = zk_e + mz_ + gz            # ohne Gewinn
    gb = selbst - zk_e_g - zk_a if w.get("neu", True) else selbst      # Basis des Gewinns
    if w.get("gewinn_stufen"):          # gestaffelter Gewinn für diese Zeile allein (stufe_bepreisen: ganze Stufe)
        w = dict(w, gewinn=gewinn_satz(gb, w["gewinn_stufen"]))
    if w.get("selbst_basis", True):
        # ab 26.10.2026: Zukaufteile ohne Gewinn, nur mit ihrem Aufschlag
        gewinn, ohne = rechnen.gewinn_fracht(selbst, selbst - zk_e_g - zk_a if w.get("neu", True) else selbst,
                                             b["fracht"], w["gewinn"])
        if w.get("gewinn_material") is not None:      # eigener Gewinnsatz auf das Material (wie rechnen._kalkulation)
            mm, mg_ = b.get("muster_mat") or (0.0, 0.0)
            plus = (m1 + mz + mm + mg_) * (w["gewinn_material"] - w["gewinn"])
            gewinn, ohne = gewinn + plus, ohne + plus
        ohne += gf
    else:
        gewinn = herstell * w["gewinn"]
        weitere = b["pauschalen"] + b["programmierung"] + b["angebotsaufschlag"] + b["fracht"]
        ohne = herstell + gewinn + weitere + zk_e + zk_a + (ms + gs) * (1 + w["gewinn"]) + mz_ + gz + gf
    netto = ohne / (1 - sk)
    skonto0 = netto - ohne
    # Staffelrabatt (P1): Anteil der Ware (Selbstkosten + Gewinn, ohne Fracht), vor Mindestpreis und Mindestmarge
    rab_ware = (selbst + gewinn) * w.get("rabatt_proz", 0) if w.get("neu", True) else netto * w.get("rabatt_proz", 0)
    netto -= rab_ware / (1 - sk) if w.get("neu", True) else rab_ware
    # Mindestpreis netto je Stufe (jede Stufe ist ein eigenes Angebot): Stückpreis anheben, auf den Cent aufgerundet;
    # ab 26.10.2026 für die Ware ohne Fracht nach Skonto (ware = Selbstkosten + Gewinn), davor für den Verkaufspreis
    ware = selbst + gewinn - rab_ware if w.get("neu", True) else netto
    if anhebung is None:
        mindest = _zahl(w.get("mindestpreis"))
        anhebung = (mindest - ware) / (1 - sk if w.get("neu", True) else 1) if mindest > 0 and 0 < ware < mindest \
            else 0.0
    netto += anhebung
    # Mindestmarge als Preisuntergrenze (P1, Patrick 20.11.2026): größere Mengen nie unter die Mindestmarge
    gew_eff = gewinn - rab_ware
    mm_ware = (marge_anhebung(gew_eff, anhebung * (1 - sk), selbst, w.get("mindestmarge", 0))
               if w.get("neu", True) else 0.0)
    mm_netto = mm_ware / (1 - sk)
    netto += mm_netto
    # Preisschicht des Angebots aus der zentralen Kalkulation (Verpackung, Finanzierung, Rabatt, Runden, Frachtfrei …)
    ps = {}
    ps_kosten = ps_gewinn = ps_fracht = rest = 0.0
    gehoben = bool(anhebung or mm_netto)
    if angleich is not None:
        netto += angleich["betrag"]
        skonto0 += angleich["betrag"] * sk
        ps = dict(b.get("preisschicht") or {})
        ps_kosten = sum(v for n, v in ps.items() if n in PREISSCHICHT_KOSTEN)
        ps_fracht = ps.get("frachtfrei", 0.0)
        ps_gewinn = sum(v for n, v in ps.items() if n not in PREISSCHICHT_KOSTEN and n != "frachtfrei")
        rest = angleich["betrag"] * (1 - sk) - sum(ps.values())     # ohne Skonto, Rundung des Mindestpreises u. Ä.
        if not angleich.get("extra"):
            gehoben = bool(angleich.get("gehoben"))       # wie das Angebots-PDF: auf den Mindestpreis aufgerundet
        elif angleich.get("gehoben"):
            gehoben = True
    einmalig = 0.0
    if w["ruesten"] == SEPARAT:     # Rüsten mit Gemeinkosten, Gewinn und Skonto als einmalige Position
        einmalig = kaufm_runden(r_sum * (1 + w["zuschlag_fertigung"]) * (1 + w["gewinn"]) / (1 - sk), 2)
    # Einmalkosten von Schweißbaugruppen mit eigener Zeile: immer einmalig, nicht im Stückpreis
    bg_einmalig = kaufm_runden(bg_selbst * (1 + w["gewinn"]) / (1 - sk), 2) if bg_selbst else 0.0
    einmalig += bg_einmalig
    # Musterkosten als eigene Zeile: einmalig, nicht im Stückpreis
    gm_plus = ((b.get("muster_mat") or (0.0, 0.0))[1] * (w["gewinn_material"] - w["gewinn"])
               if w.get("gewinn_material") is not None and w.get("selbst_basis", True) else 0.0)
    muster_einmalig = (kaufm_runden((gs * (1 + w["gewinn"]) + gm_plus + gz + gf) / (1 - sk), 2) if gs or gz or gf
                       else 0.0)
    einmalig += muster_einmalig
    # Preiseinheit für Kleinteile (Plan B3): Preis je 100 bzw. 1000 Stück, auf den Cent gerundet
    pe = preiseinheit((netto - einmalig) / menge, w.get("preiseinheit_ab"))
    preis_pe = (aufrunden((netto - einmalig) / menge * pe) if gehoben
                else kaufm_runden((netto - einmalig) / menge * pe, 2))
    preis_einheit = preis_pe / pe if pe > 1 else preis_pe
    gesamt = kaufm_runden(preis_pe * menge / pe + einmalig, 2) if pe > 1 else kaufm_runden(preis_einheit * menge + einmalig, 2)
    berechnet, hand_ware = preis_einheit, 0.0
    if w.get("preis_hand") is not None:     # Preis von Hand (P1): ersetzt den Stückpreis, Unterschied auf den Gewinn
        ph = _zahl(w["preis_hand"])
        diff = (ph - preis_einheit) * menge
        preis_einheit, netto, hand_ware = ph, netto + diff, diff * (1 - sk)
        preis_pe = ph * pe if pe > 1 else ph
        gesamt = kaufm_runden(ph * menge + einmalig, 2)
    mwst = kaufm_runden(gesamt * w["mwst"], 2)
    gewinn_gesamt = gew_eff + anhebung * (1 - sk) + mm_ware + hand_ware + ps_gewinn + rest
    selbst_gesamt = selbst + ps_kosten
    ware_ende = selbst_gesamt + gewinn_gesamt
    marge_ende = gewinn_gesamt / ware_ende if ware_ende else None
    variabel = m1 + mz + f_sum + b["fremd"] + zk_e + w["neben_einheit"] * menge + ps.get("verpackung", 0.0)
    m_min = w.get("mindestmarge", 0)
    return dict(fehler=None, m_grund=m0, m_verlust=verlust, m_zuschlag=mz, m_gesamt=m1 + mz, fertigung=fert,
                fert_gesamt=f_sum, ruesten=b["ruesten"], ruest_gesamt=r_sum, gk_fertigung=gk_f, fremd=b["fremd"],
                gk_fremd=gk_fl, neben=neben, herstell=herstell, selbst=selbst, gewinn=gewinn,
                marge=marge_ende, ware=ware, gewinn_basis=gb, skonto_anteil=sk,
                staffelrabatt=rab_ware, mindestmarge=m_min, mindestmarge_anhebung=mm_netto, variabel=variabel,
                deckungsbeitrag=ware_ende - variabel, db_quote=(ware_ende - variabel) / ware_ende if ware_ende else None,
                gewinn_gesamt=gewinn_gesamt, preis_berechnet=berechnet, preis_hand=w.get("preis_hand"),
                unter_mindestmarge=bool(m_min) and marge_ende is not None and marge_ende < m_min - 1e-9,
                pauschalen=b["pauschalen"], preisschicht=ps, preisschicht_summe=sum(ps.values()), angleich_rest=rest,
                selbst_gesamt=selbst_gesamt, angleich=angleich["betrag"] if angleich is not None else None,
                angleich_extra=bool(angleich and angleich.get("extra")),
                gk_gesamt=gk_f + gk_fl + ge * w["zuschlag_fertigung"] + gf * w["zuschlag_fremdleistung"],
                programmierung=b["programmierung"], angebotsaufschlag=b["angebotsaufschlag"], fracht=b["fracht"] + ps_fracht,
                zukauf_einstand=zk_e, zukauf_aufschlag=zk_a,
                skonto=skonto0, mindest_anhebung=anhebung, netto=netto, einmalig=einmalig,
                bg_einmalig=bg_einmalig, muster_einmalig=muster_einmalig, preiseinheit=pe, preis_pe=preis_pe, muster_umlage=(ms + mz_) and
                (ms * (1 + w["gewinn"]) + mz_) / (1 - sk), preis_einheit=preis_einheit,
                preis_gesamt=gesamt, mwst=mwst, brutto=kaufm_runden(gesamt + mwst, 2))


def preise_anwenden(z, stufe, einst, alle=None, positionen=None, anhebung=None, angleich=None):
    """Zeile eines Mengenlaufs mit den Werten der Stufe bepreisen (ohne neue Optimierung)."""
    z = dict(z)
    w = wirksam(stufe, einst)
    z.update(wirksam=w, preis=None, herstell=None, herstell_einheit=None, preis_einheit=None, preis_gesamt=None,
             bis=bis_wirksam(stufe, alle) if alle is not None else _wert(stufe, "bis"))
    hinweis = [t for t in (z.get("hinweis") or "").split("; ") if t and not t.startswith(("FEHLER: ", "WARNUNG: Marge ",
                                                                                          "Mindestmarge "))
               or t == "FEHLER: Satz/Pos. nicht im Angebot"]
    fehl = fehler(stufe, positionen, alle) if positionen is not None else []
    if not z.get("bausteine"):
        z["hinweis"] = "; ".join(hinweis) or None
        return z
    if fehl:
        hinweis.insert(0, "FEHLER: " + fehl[0][1])
    else:
        p = preise(z["bausteine"], z["menge"], w, anhebung, angleich)
        if p["fehler"]:
            hinweis.insert(0, "FEHLER: " + p["fehler"])
        else:
            z.update(preis=p, herstell=p["herstell"], herstell_einheit=p["herstell"] / z["menge"],
                     preis_einheit=p["preis_einheit"], preis_gesamt=p["preis_gesamt"])
            if p.get("unter_mindestmarge"):
                hinweis.insert(0, f"WARNUNG: Marge {rechnen.zahl(100 * p['marge'], 1)} % unter der Mindestmarge "
                                  f"{rechnen.zahl(100 * p['mindestmarge'], 1)} % (Preis von Hand)")
            elif p.get("mindestmarge_anhebung", 0) > 0.005:
                hinweis.append(f"Mindestmarge {rechnen.zahl(100 * p['mindestmarge'], 1)} %: Preis angehoben")
    z["hinweis"] = "; ".join(hinweis) or None
    return z


# Übersicht je Staffel (Master-Prompt 24.11.2026, Punkt 4): Fertigung und Rüsten nach Maschine und Personal
MASCHINE = ("Laser schneiden", "Schneidgas", "Gewinde", "Ausschuss", "Rüsten Maschine", "Rüsten je Abmessung",
            "Stangenwechsel")
UEBERSICHT = (("herstell", "Herstellkosten gesamt [€]", "Selbstkosten der Stufe: Material, Maschine, Personal, Zusatz und "
                                                          "Gemeinkosten (ohne Gewinn, Fracht und Skonto)"),
              ("material", "Material [€]", "Stangen inkl. Verschnitt nach dem Schnittplan der Stufe, Verlust, Zuschlag"),
              ("maschine", "Maschine [€]", "Laserzeit, Schneidgas, Gewinde, Rüsten Maschine und je Abmessung, Stangenwechsel"),
              ("personal", "Personal [€]", "Weitere Arbeitsschritte, Schweißen, Qualität, Handling, Arbeitsgang der Stufe"),
              ("zusatz", "Zusatz [€]", "Zusatzarbeiten, Fremdleistungen, Zukaufteile, Pauschalen, Programmierung, "
                                     "Angebotsaufschlag, Muster, Verpackung, Finanzierung, Nebenkosten"),
              ("gemeinkosten", "Gemeinkosten [€]", "Zuschlag Fertigung (+ Eilzuschlag) und Zuschlag Fremdleistung"),
              ("gewinn", "Gewinn [€]", "Gewinn inkl. Mindestpreis, Rabatt und Rundung des Angebots"),
              ("fracht_skonto", "Fracht + Skonto [€]", "Fracht ohne Gewinn und eingerechnetes Skonto"),
              ("netto", "Netto gesamt [€]", "Gesamtpreis netto der Mengenzeile"),
              ("netto_einheit", "Netto je Einheit [€]", "Verkaufspreis netto je Stück bzw. Satz"),
              ("db", "Deckungsbeitrag [€]", "Warenwert − variable Kosten (Material, Fertigung, Fremd, Zukauf, Verpackung)"),
              ("marge", "Marge", "Gewinn ÷ Warenwert (ohne Fracht und Skonto)"),
              ("gegenprobe", "Gegenprobe", "Preis der Stufe gegen den Preis der zentralen Kalkulation mit derselben Menge"))


def uebersicht(z):
    """Werte einer bepreisten Staffelzeile für die Übersicht (UEBERSICHT), Beträge für die ganze Mengenzeile; None
    ohne Preis. Material + Maschine + Personal + Zusatz + Gemeinkosten = Herstellkosten gesamt; + Gewinn + Fracht und
    Skonto = Netto gesamt (bis auf die Rundung des Stückpreises)."""
    p = z.get("preis") or {}
    if not p or not isinstance(z.get("preis_einheit"), (int, float)):
        return None
    alle = list(p.get("fertigung") or ()) + list(p.get("ruesten") or ())
    maschine = sum(x for n, x, _ in alle if n in MASCHINE)
    personal = sum(x for n, x, _ in alle if n not in MASCHINE and not n.startswith("Zusatzarbeiten"))
    herstell = p.get("selbst_gesamt", p.get("selbst")) or 0.0
    material, gk = p.get("m_gesamt") or 0.0, p.get("gk_gesamt", (p.get("gk_fertigung") or 0) + (p.get("gk_fremd") or 0))
    zusatz = herstell - material - maschine - personal - gk
    gewinn = p.get("gewinn_gesamt", p.get("gewinn")) or 0.0
    netto = z.get("preis_gesamt") or 0.0
    if p.get("angleich_extra"):
        probe = "mit Sonderwerten der Stufe (Erweitert)"
    elif p.get("preis_hand") is not None:
        probe = "Preis von Hand"
    elif p.get("angleich") is not None:
        probe = "= Angebotskalkulation"
    else:
        probe = ""
    return dict(herstell=herstell, material=material, maschine=maschine, personal=personal, zusatz=zusatz,
                gemeinkosten=gk, gewinn=gewinn, fracht_skonto=netto - herstell - gewinn, netto=netto,
                netto_einheit=z["preis_einheit"], db=p.get("deckungsbeitrag"), marge=p.get("marge"), gegenprobe=probe)


def einsparung(zeilen):
    """Einsparung je Einheit gegenüber der kleinsten Menge desselben Satzes bzw. derselben Position (P1): setzt
    z['einsparung'] = 1 − Preis ÷ Preis der kleinsten Menge (Anteil; None bei der kleinsten Menge selbst)."""
    kleinste = {}
    for z in zeilen:
        if isinstance(z.get("preis_einheit"), (int, float)) and z.get("menge"):
            k = txt(z.get("schluessel"))
            if k not in kleinste or z["menge"] < kleinste[k]["menge"]:
                kleinste[k] = z
    for z in zeilen:
        b = kleinste.get(txt(z.get("schluessel")))
        z["einsparung"] = (1 - z["preis_einheit"] / b["preis_einheit"]
                           if b is not None and b is not z and b["preis_einheit"] and
                           isinstance(z.get("preis_einheit"), (int, float)) else None)
    return zeilen


def kennung(kopf, positionen, stufen, k, tabellen, einst, stufen_daten=None):
    """Prüfsumme über alle Mengenläufe; weicht sie ab, sind die Staffelpreise veraltet. Zuschläge und Gewinn
    gehören nicht dazu: sie wirken sofort über die Preisschicht."""
    g = _hash(_gemeinsam(kopf, positionen, k, tabellen, einst))
    return _hash([g] + [lauf_kennung(g, st, mz) for st, mz in gruppieren(stufen, stufen_daten)])


def veraltet(sp, kopf, positionen, stufen, k, tabellen, einst, stufen_daten=None):
    """Anzahl der Stufen, deren Mengenlauf fehlt oder nicht mehr zu den Eingaben passt."""
    g = _hash(_gemeinsam(kopf, positionen, k, tabellen, einst))
    da = {(z.get("kennung_stufe"), txt(z.get("schluessel")), z.get("menge")) for z in (sp or {}).get("zeilen") or ()}
    return sum(1 for st, mz in gruppieren(stufen, stufen_daten)
               if any((lauf_kennung(g, st, mz), txt(z["schluessel"]), z["menge"]) not in da for z in mz))
