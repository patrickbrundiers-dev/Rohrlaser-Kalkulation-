"""Aufbau der Stammdaten: Tabellen, Felder, Prüfregeln und berechnete Spalten.

Eine Beschreibung je Tabelle dient für alles: Datenbankschema, Anzeige im Programm und Prüfung.
"""
import datetime
import math
import re
from dataclasses import dataclass, field

from . import dfm, feiertage, funktionen, naht, navigation3d, normprofile, ovalprofile, rp_profile, vieleckprofile, \
    visualisierung, zeit_zusatz
from . import geometrie as _geometrie
from . import packkern
from .stil import DICHTEN, THEMES
from .drehfraes_preis import SCHNITTWERTE_VORGABE

EINGABE_RICHTUNGEN = ("nach unten", "nach rechts")      # Einstellung eingabe_richtung (tabellen_eingabe.py)

PREISBASIS = ("€/kg", "€/Stange", "€/m")
PROFILFORMEN = ("Rundrohr", "Quadratrohr", "Rechteckrohr", "U-Profil", "C-Profil", "L-Profil", "Flachstahl",
                "I-/H-Träger", "T-Profil", rp_profile.FORM, *ovalprofile.FORMEN, vieleckprofile.FORM, "Sonderprofil")
# Vieleckrohr (Algorithmus 3.0 Q2, E-4): A = Schlüsselweite, B = Seitenzahl (vieleckprofile.py)
# Offene Profile: A = Höhe (U, C: Steg; L: längerer Schenkel; Flachstahl: Breite), B = Breite (U, C: Flansch; L:
# kürzerer Schenkel; Flachstahl leer), Wandstärke = Blechdicke. C-Profil: Querschnitt über 'Fläche manuell'
# (Abkantung nicht in den Maßen).
# I-/H-Träger und T-Profil (seit 20.10.2026): A = Höhe, B = Flanschbreite, Wandstärke = Stegdicke; Querschnitt aus
# der Normtabelle (Profil-ID wie 'IPE 200', 'HEB 160', 'T 50'), sonst über 'Fläche manuell' (der STEP-Import trägt
# sie ein), weil die Flanschdicke nicht in den Maßen steht.
TRAEGER = ("I-/H-Träger", "T-Profil")
OFFENE_PROFILE = ("U-Profil", "C-Profil", "L-Profil", "Flachstahl") + TRAEGER
MIT_B = ("Rechteckrohr", "U-Profil", "C-Profil", "L-Profil", rp_profile.FORM, vieleckprofile.FORM) + TRAEGER
KATEGORIEN = ("Stahl", "Edelstahl", "Aluminium", "Buntmetall")
# Lasereigenschaften je Werkstoff (Patrick 24.10.2026 „Werkstoffliste spezifischer auf Rohrlaser“, alle leer = wie
# bisher): Schneidgas-Vorgabe, nur Faserlaser (reflektierende Werkstoffe), Rohrart (ohne Naht: keine Nahtvorgabe)
GAS_VORGABEN = ("automatisch", "nur N₂", "nur O₂")
LASERARTEN = ("Faser + CO₂", "nur Faser")
NUR_FASER = "nur Faser"
# „Naht innen geschabt“ (Patrick 31.10.2026, Plan 7a): geschweißt mit innen entfernter Naht – die Naht bleibt für
# Nahtlage und Drehen wie bei geschweißt, die Angabe steht in Materialanfrage, Angebot und Werkstattpapier
GESCHABT = "Naht innen geschabt"
ROHRARTEN = ("geschweißt", "nahtlos", "stranggepresst", GESCHABT)
OHNE_NAHT = ("nahtlos", "stranggepresst")
# Rohrart je Abmessung im Angebot (angebote.rohrarten, Plan 6a): nur Hohlprofile, leer = wie der Werkstoff
ROHR_FORMEN = ("Rundrohr", "Quadratrohr", "Rechteckrohr")
# Teuerungs-/Legierungszuschlag je Werkstoff (Plan 29.10.2026 1a, Patrick „4c“: Prozent oder €/kg wählbar)
TEUERUNG_PROZENT, TEUERUNG_KG = "%", "€/kg"
TEUERUNG_ARTEN = (TEUERUNG_PROZENT, TEUERUNG_KG)
# Schneidgas: N₂ gilt, solange es eine N₂-Zeile mit passender Wandstärke gibt, darüber O₂
GASE = ("N₂", "O₂")
# Druckluft als drittes Schneidgas (Plan ArTube-Unterlagen D3): Zeilen mit Druckluft gelten nur mit der Einstellung
# „Schneiden mit Druckluft“ = ja, dann vor N₂ (billiger, dünne Wände); Vorgabe aus
LUFT = "Druckluft"
ROH = "roh"     # Oberfläche ohne Aufpreis; leer in der Position heißt ebenfalls roh
# Abrechnung einer Zusatzarbeit: Betrag je kg, m² Außenfläche, m Länge, Stück oder einmal je Angebot (pauschal,
# auf die Teile umgelegt); 's/Stück' = Zeit in Sekunden je Stück, die zur Schneidzeit addiert wird (z. B. Gravur,
# die nicht im STEP-Modell ist); '€/h' = Zeit in Sekunden je Teil (je Position im Angebot) × Stundensatz (Schweißen)
ZUSATZARTEN = ("€/kg", "€/m²", "€/m", "€/Stück", "s/Stück", "€/Angebot", "€/h")
ZUSATZART_TEXT = {"€/Stück": "pro Stück", "€/Angebot": "pauschal je Angebot", "€/kg": "nach Gewicht",
                  "€/m²": "nach Außenfläche", "€/m": "nach Länge", "s/Stück": "Maschinenzeit zur Laserzeit",
                  "€/h": "Zeit in s je Teil × Stundensatz"}
ZEITEINHEITEN = {"s": 1, "min": 60, "h": 3600}
ZUSCHLAG_ARTEN = ("%", "€")
ZUSCHLAG_BASIS = ("Arbeit", "Material", "Arbeit und Material")
ZUSATZ_KATEGORIEN = ("Oberfläche", "Nachbearbeitung", "Laser", "Montage", "Prüfung", "Verpackung", "Sonstiges")
# Betriebsart je Maschine (Paket C mannloser Betrieb, Patrick 11.12.2026): leer = mannlose Laufzeit wie bisher (J3),
# 'Bediener erforderlich' = nie mannlos, 'mannlos freigegeben' = vom Betrieb bestätigter unbeaufsichtigter Lauf
BETRIEB_BEDIENER, BETRIEB_MANNLOS = "Bediener erforderlich", "mannlos freigegeben"
BETRIEBSARTEN = (BETRIEB_BEDIENER, BETRIEB_MANNLOS)
# Verpackung bzw. Schutz der Lieferstangen (Paket D Materialvorbereitung); leer = unbekannt
VERPACKUNGSARTEN = ("Schutzfolie", "Papier", "Karton", "ohne", "sonstige")
# Arbeitsschritte: Stundensatz 'Maschine' = Stundensatz der im Angebot gewählten Maschine (Stammdaten Maschinen)
SATZ_MASCHINE = "Maschine"
ZEITARTEN = ("Maschine", "Personal")
RUESTBEZUG = ("Angebot", "Abmessung")
RUESTBEZUG_ZUSATZ = ("Angebot", "Position", "Abmessung")    # Plan X5 (12.11.2026): Rüstzeit je Los der Zusatzarbeit
ZEITBEZUG = ("Teil", "Stange", "Position")
# Arbeitsschritte, deren Zeit das Programm selbst ermittelt (Schneiddaten, Gewinde, Maschinen, Einstellungen):
# in der Tabelle Arbeitsschritte zählen für sie nur Stundensatz, Art und 'parallel'
SCHRITTE_FEST = {
    "Laser schneiden": "Schneidweg, Konturen und Einstiche mit den Schneiddaten bzw. Schneidzeit von Hand, dazu "
                       "Zusatzarbeiten in s/Stück",
    "Gewinde": "Zeit aus der Gewindeliste je Position (Grundzeit + Länge ÷ Steigung ÷ Drehzahl × Werkstoff, "
               "Einstellungen Gewinde); im Preis zählt nur der Preis je Stück (Stammdaten Gewinde)",
    "Rüsten Maschine": "Rüstzeit je Angebot der Maschine (Stammdaten Maschinen)",
    "Rüsten je Abmessung": "Rüstzeit je Abmessung aus dem Angebot (Vorgabe Einstellungen)",
    "Stangenwechsel": "Stangenwechsel je Stange der Maschine × Anzahl Stangen; Stangen mit einem Teil mit fester "
                      "Schweißnaht-Lage rechnen mit 'Stangenwechsel SN'",
    "Programmierung": "Programmierzeit je Position mit Stückzahl: Grundzeit + Zeit je Innenkontur aus dem Angebot "
                      "(Vorgabe Einstellungen) oder von Hand je Position; Stundensatz Vorgabe 'Programmierung'",
}
# Stundensatz der vom Programm gerechneten Schritte, wenn die Tabelle Arbeitsschritte keinen nennt (sonst Maschine)
SCHRITT_SATZ = {"Programmierung": "Programmierung"}
SCHRITTE_PERSONAL = ("Gewinde",)       # vom Programm gerechnet, Vorgabe Personal und parallel (16.12.2026)
# Zukaufartikel (Rechnung in zukauf.py): Aufschlagsmethoden, Herkunft des Aufschlags am Artikel, Status
ZUKAUF_METHODEN = ("% auf Einstand", "€ je Einheit", "€ je Bestellung", "Mengenstaffel %", "Zielmarge %")
ZUKAUF_QUELLEN = ("Kategorie", "individuell", "Standard")
ZUKAUF_STATUS = ("aktiv", "archiviert")
ZUKAUF_TYPEN = ("Blech", "Rundstahl", "Vierkantstahl", "Drehteil", "Frästeil", "Normteil")   # besondere Artikeltypen (leer = normal)
ZUSATZ_EINHEIT = {"€/kg": "kg", "€/m²": "m²", "€/m": "m", "€/Stück": "Stk", "s/Stück": "Stk", "€/Angebot": "Angebot",
                  "€/h": "s"}


@dataclass(frozen=True)
class Feld:
    name: str               # Spalte in der Datenbank
    titel: str              # Spaltenkopf im Programm
    art: str = "text"       # text | zahl | ganz | datum | auswahl | mehrfach (mehrere aus der Liste, „; “ getrennt)
    von: float = None       # zulässiger Bereich
    bis: float = None
    auswahl: str = None     # Quelle der Auswahlliste: profilform, preisbasis, profil, werkstoff, maschine, …
    stellen: int = None     # Nachkommastellen in der Anzeige
    breite: int = 110       # Spaltenbreite in Pixeln
    pflicht: bool = False
    muster: tuple = None    # (regulärer Ausdruck, Meldung) für Textfelder


@dataclass(frozen=True)
class Tabelle:
    name: str               # Tabelle in der Datenbank
    titel: str              # Reiter im Programm
    felder: tuple
    schluessel: tuple       # eindeutige Felder (zusammen)
    hinweis: str
    berechnet: tuple = ()      # (Titel, Funktion(zeile, kontext), Nachkommastellen)
    pruefung: object = None    # weitere Prüfung: Funktion(zeile, kontext) -> 'WARNUNG: …'/'FEHLER: …' oder None

    def feld(self, name):
        return next(f for f in self.felder if f.name == name)


# ------------------------------------------------------------------ berechnete Werte
def flaeche_berechnet(p):
    """Querschnitt ohne Eckradien."""
    form, a, b, s = p.get("form"), p.get("a"), p.get("b"), p.get("wand")
    if not p.get("profil_id") or a is None or s is None:
        return None
    if form == "Rundrohr":
        return math.pi / 4 * (a ** 2 - (a - 2 * s) ** 2)
    if form == "Quadratrohr" or (form == "Rechteckrohr" and b is not None):
        hb = a if form == "Quadratrohr" else b
        return a * hb - (a - 2 * s) * (hb - 2 * s)
    if form == "U-Profil" and b is not None:
        return s * (a + 2 * (b - s))
    if form == "L-Profil" and b is not None:
        return s * (a + b - s)
    if form == "Flachstahl":
        return a * s
    if form in TRAEGER:
        n = normprofile.daten(p.get("profil_id"))
        return n["flaeche"] if n and n["form"] == form and n["flaeche"] else None
    if form == rp_profile.FORM:       # aus der Kontur (MegaCAD-Makro), mit Radien und Anschlägen
        r = rp_profile.daten(p.get("profil_id"))
        return r["flaeche"] if r else None
    if form in ovalprofile.FORMEN:    # Flachoval, Halbflachoval, Elliptisch (Plan ArTube G1)
        return ovalprofile.flaeche(form, a, b, s)
    if form == vieleckprofile.FORM:     # Schlüsselweite, Seitenzahl, Wand (Q2)
        return vieleckprofile.flaeche(a, b, s)
    return None


def wand_schneiden(p):
    """Wandstärke für die Schneiddaten (Schneidzeit, Vorschub, Gas): die größte Wandstärke des Profils, also die
    größere von Wandstärke und Wandstärke max.; ohne Wandstärke max. bei Normprofilen die Flanschdicke der Tabelle
    (Träger, T, UPN). None ohne beide Werte. Halfenschiene: die Wand (die dicken Lippen rechnet die Laserzeit
    getrennt, rechnen.halfen_lippen, Patrick 03.12.2026)."""
    if str(p.get("profil_id") or "").startswith(normprofile.HALFEN_NAME) and isinstance(p.get("wand"), (int, float)) \
            and p.get("form") == "C-Profil":
        return p["wand"]
    werte = [w for w in (p.get("wand"), p.get("wand_max")) if isinstance(w, (int, float))]
    if not isinstance(p.get("wand_max"), (int, float)):
        n = normprofile.daten(p.get("profil_id"))
        if n and n.get("tf") and n["form"] == p.get("form"):
            werte.append(n["tf"])
    return max(werte) if werte else None


def huellkreis(p):
    """Durchmesser des Kreises um den Profilquerschnitt: Rundrohr Ø, Quadrat-/Rechteckrohr Diagonale, RP-Profil
    Diagonale des Hüllmaßes. Sonderprofile ohne Angabe (None)."""
    form, a, b = p.get("form"), p.get("a"), p.get("b")
    if a is None:
        return None
    if form == "Rundrohr":
        return a
    if form == "Quadratrohr":
        return a * math.sqrt(2)
    if form in ("Rechteckrohr", "U-Profil", "C-Profil", "L-Profil", rp_profile.FORM) + TRAEGER and b is not None:
        return math.hypot(a, b)
    if form == "Flachstahl" and p.get("wand") is not None:
        return math.hypot(a, p["wand"])
    if form in (ovalprofile.FLACHOVAL, ovalprofile.ELLIPTISCH) and b is not None:
        return max(a, b)
    if form == ovalprofile.HALBFLACHOVAL and b is not None:
        return math.hypot(a, b)                 # wie das Hüllrechteck (sichere Seite)
    if form == vieleckprofile.FORM:
        return vieleckprofile.huellkreis(a, b)  # Eckmaß
    return None


def _radius_wirksam(z):
    from .optimierung import aussenradius
    if z.get("form") not in ("Quadratrohr", "Rechteckrohr"):
        return None
    return aussenradius(z.get("form"), z.get("a"), z.get("b"), z.get("wand"), z.get("r_aussen"))


def flaeche_wirksam(p):
    """Herstellerwert (Fläche manuell) vor berechnetem Querschnitt."""
    if not p.get("profil_id"):
        return None
    return p["flaeche_manuell"] if p.get("flaeche_manuell") is not None else flaeche_berechnet(p)


def preis_je_m_automatisch(z, k):
    """Preis €/m aus Querschnitt × Dichte × Tonnenpreis."""
    p, w = k.profile.get(z.get("profil_id")), k.werkstoffe.get(z.get("werkstoff_id"))
    if not p or not w:
        return None
    fl, dichte, tonne = flaeche_wirksam(p), w.get("dichte"), w.get("tonnenpreis")
    if fl is None or dichte is None or tonne is None:
        return None
    return fl * dichte / 1000 * tonne / 1000


# ------------------------------------------------------------------ Tabellen
KUNDEN = Tabelle(
    "kunden", "Kunden",
    (Feld("kundennr", "Kundennummer", pflicht=True, breite=100),
     Feld("name", "Kundenname", pflicht=True, breite=200),
     Feld("strasse", "Straße", breite=170),
     Feld("plz_ort", "PLZ Ort", breite=150),
     Feld("plz", "PLZ", breite=65),
     Feld("land", "Land", muster=(r"^[A-Z]{2}$", "Land als zweistelliger Ländercode, z. B. DE"), breite=50),
     Feld("ansprechpartner", "Ansprechpartner", breite=130),
     Feld("telefon", "Telefon", breite=110),
     Feld("email", "E-Mail", breite=170),
     Feld("skonto", "Skonto [%]", "zahl", 0, 20, stellen=1, breite=70),
     Feld("skonto_tage", "Skontofrist [Tage]", "ganz", 0, 365, breite=75),
     Feld("zahlungsziel", "Zahlungsziel netto [Tage]", "ganz", 0, 365, breite=85),
     Feld("liefer_plz", "Liefer-PLZ abweichend", breite=85),
     Feld("liefer_land", "Lieferland abweichend", muster=(r"^[A-Z]{2}$", "Land als zweistelliger Ländercode, z. B. DE"),
          breite=70),
     Feld("lieferbedingung", "Lieferbedingung", "auswahl", auswahl="lieferbedingung", breite=110),
     # Anfragen automatisch zuweisen (Paket D, E7): Kürzel des zuständigen Kollegen (gemeinsamer Ordner)
     Feld("zustaendig", "Zuständig (Kürzel)", breite=80),
     Feld("bemerkung", "Bemerkung", breite=200),
     # Kundenhinweis (Plan PROfirst G1, 12.11.2026): groß im Angebotskopf, wahlweise auf den Werkstattpapieren
     Feld("hinweis", "Kundenhinweis", breite=220),
     Feld("hinweis_werkstatt", "Hinweis auf Werkstattpapiere", "auswahl", auswahl="janein", breite=80),
     # Kundenverwaltung (Patrick 23.11.2026, Schema 102, kunden_daten.py): leer = wie bisher
     Feld("firmenzusatz", "Firmenzusatz", breite=140),
     Feld("rechtsform", "Rechtsform", breite=90),
     Feld("kundentyp", "Kundentyp", "auswahl", auswahl="kundentyp", breite=90),
     Feld("branche", "Branche", breite=110),
     Feld("website", "Website", breite=150),
     Feld("status", "Kundenstatus", "auswahl", auswahl="kundenstatus", breite=80),
     Feld("kundengruppe", "Kundengruppe", breite=100),
     Feld("ort", "Ort", breite=120),
     Feld("bundesland", "Bundesland", breite=100),
     Feld("ust_id", "Umsatzsteuer-ID", breite=110),
     Feld("steuernr", "Steuernummer", breite=100),
     Feld("waehrung", "Währung", "auswahl", auswahl="waehrung", breite=60),
     Feld("kreditlimit", "Kreditlimit [€]", "zahl", 0, 1000000000, stellen=2, breite=90),
     Feld("zahlungsbedingung", "Zahlungsbedingungen (Text)", breite=170),
     Feld("preisvereinbarung", "Individuelle Preisvereinbarungen", breite=200),
     Feld("notizen", "Interne Kundennotizen", breite=200),
     Feld("archiviert", "Archiviert", "auswahl", auswahl="janein", breite=70),
     Feld("angelegt", "Angelegt", breite=130),
     Feld("angelegt_von", "Angelegt von", breite=60),
     Feld("geaendert", "Geändert", breite=130)),
    ("kundennr",),
    "Kunden für den Angebotskopf: Kundennummer wählen, dann kommen Name, Anschrift und Zahlungsbedingungen ins "
    "Angebot. Skonto, Skontofrist und Zahlungsziel leer = Vorgabe aus den Einstellungen. PLZ und Land (leer = PLZ aus "
    "'PLZ Ort' und DE) bzw. die abweichende Lieferanschrift bestimmen die Frachtzone. Kundenhinweis (z. B. „nur "
    "gebürstet liefern“) steht groß im Angebotskopf jedes Angebots dieses Kunden, mit 'Hinweis auf Werkstattpapiere' "
    "= ja auch oben auf den Werkstattpapieren. Doppelklick auf einen Kunden zeigt seine Angebote; ändern durch Tippen "
    "oder F2.")

PROFILE = Tabelle(
    "profile", "Profile",
    (Feld("profil_id", "Profil-ID", pflicht=True, breite=130),
     Feld("form", "Profilform", "auswahl", auswahl="profilform", pflicht=True),
     Feld("a", "Abmessung A [mm]", "zahl", 1, 1000, stellen=1, pflicht=True),
     Feld("b", "Abmessung B [mm]", "zahl", 1, 1000, stellen=1),
     Feld("wand", "Wandstärke [mm]", "zahl", 0, 500, stellen=2, pflicht=True),
     Feld("flaeche_manuell", "Fläche manuell [mm²]", "zahl", 1, 100000, stellen=1),
     Feld("endbeschnitt", "Endbeschnitt abweichend [mm]", "zahl", 0, 2000, stellen=0),
     Feld("greiferrest", "Greiferrest abweichend [mm]", "zahl", 0, 2000, stellen=0),
     Feld("bemerkung", "Bemerkung", breite=220),
     # hinten angefügt: Beispieldaten und Import älterer Dateien zählen die Felder nach Reihenfolge
     Feld("wand_max", "Wandstärke max. [mm]", "zahl", 0, 500, stellen=2),
     Feld("laengenvergleich", "Lieferlängen vergleichen", "auswahl", auswahl="janein", breite=85),
     Feld("r_aussen", "Außenradius [mm]", "zahl", 0, 100, stellen=1),
     # Materialplattform (Schema 103, 23.11.2026): archiviert = nicht mehr in neuen Auswahllisten, leer = aktiv
     Feld("archiviert", "Archiviert", "auswahl", auswahl="janein", breite=75)),
    ("profil_id",),
    "Abmessung A = Ø (Rundrohr) bzw. Breite, Abmessung B = Höhe (nur Rechteckrohr). U- und C-Profil: A = Steg, "
    "B = Flansch; L-Profil: A und B = Schenkel; Flachstahl: A = Breite, Wandstärke = Dicke; I-/H-Träger und "
    "T-Profil: A = Höhe, B = Flanschbreite, Wandstärke = Stegdicke (Querschnitt aus der Normtabelle bei IPE, IPN, "
    "HEA, HEB, HEM, T, sonst Fläche manuell). Wandstärke max. = dickste Stelle (z. B. Flanschdicke): die "
    "Schneidzeit rechnet mit der größeren der beiden Wandstärken; leer = Normtabelle bzw. Wandstärke. RP-Profil (Rohr "
    "mit Anschlag, Profil-ID 'RP 0106-35'): A = Breite, B = Höhe, Wandstärke = Blechdicke; Fläche, Umfang und "
    "Schnittlänge aus der Kontur der RP-Bibliothek bzw. des geladenen MegaCAD-Makros. Endbeschnitt und "
    "Greiferrest nur eintragen, wenn sie vom Maschinenwert abweichen. Fläche manuell = Herstellerwert "
    "(Eckradien, Sonderprofile, C-Profil). Lieferlängen vergleichen = nein: das Profil wird nur mit der "
    "Stangenlänge des Angebots geplant, weitere Lieferlängen (z. B. 12 m) werden nicht verglichen. Außenradius "
    "(Quadrat- und Rechteckrohr): Radius der Außenecken für Schnittlänge, Skizze und 3D; leer = Vorgabe nach EN 10219 "
    "(2 × Wand bis 6 mm, 2,5 × Wand bis 10 mm, darüber 3 × Wand), bei Werkstoff Aluminium leer = 0; "
    "0 = scharfkantig; je Teil im Schneidweg-Rechner änderbar.",
    berechnet=(("Fläche berechnet [mm²]", lambda z, k: flaeche_berechnet(z), 1),
               ("Fläche wirksam [mm²]", lambda z, k: flaeche_wirksam(z), 1),
               ("Hüllkreis-Ø [mm]", lambda z, k: huellkreis(z), 1),
               ("Außenradius wirksam [mm]", lambda z, k: _radius_wirksam(z), 1)))

WERKSTOFFE = Tabelle(
    "werkstoffe", "Werkstoffe",
    (Feld("werkstoff_id", "Werkstoff-ID", pflicht=True, breite=120),
     Feld("kategorie", "Kategorie", "auswahl", auswahl="kategorie", breite=90),
     Feld("werkstoff", "Werkstoff", breite=130),
     Feld("werkstoff_nr", "Werkstoff-Nr."),
     Feld("norm", "Norm / Qualität", breite=220),
     Feld("dichte", "Dichte [kg/dm³]", "zahl", 0.5, 25, stellen=2, pflicht=True),
     Feld("bemerkung", "Bemerkung", breite=160),
     Feld("tonnenpreis", "Tonnenpreis [€/t]", "zahl", 0.01, 1000000, stellen=0),
     Feld("angebotstext", "Text im Angebot", breite=160),
     # Anforderungen in der Materialanfrage (unter der Materialzeile); leer = keine
     Feld("anfrage_zeugnis", "Anfrage: Prüfbescheinigung", "auswahl", auswahl="zeugnis", breite=100),
     Feld("anfrage_herkunft_eu", "Anfrage: Herkunft EU", "auswahl", auswahl="janein", breite=80),
     Feld("anfrage_toleranz", "Anfrage: Maßtoleranzen nach Norm", "auswahl", auswahl="janein", breite=100),
     # Rohrlaser (Schema 55, leer = wie bisher)
     Feld("rohrart", "Rohrart", "auswahl", auswahl="rohrart", breite=95),
     Feld("gas_vorgabe", "Schneidgas", "auswahl", auswahl="gasvorgabe", breite=90),
     Feld("vorschub_faktor", "Vorschub-Faktor", "zahl", 0.1, 3, stellen=2, breite=75),
     Feld("laser", "Laser", "auswahl", auswahl="laserart", breite=85),
     Feld("laser_hinweis", "Laser-Hinweis", breite=220),
     # Teuerungs-/Legierungszuschlag (Schema 68, leer = kein Zuschlag; Plan 29.10.2026 1a)
     Feld("teuerung_art", "Teuerungszuschlag je", "auswahl", auswahl="teuerung", breite=95),
     Feld("teuerung_wert", "Teuerungszuschlag", "zahl", -50, 10000, stellen=2, breite=85),
     Feld("teuerung_stand", "Teuerung Stand", "datum", breite=95),
     # CO₂-Bilanz (Vorschlag K3, Schema 72, leer = Richtwert der Kategorie; co2.py)
     Feld("co2_faktor", "CO₂ [kg/kg]", "zahl", 0, 100, stellen=2, breite=80),
     # Materialplattform (Schema 103, 23.11.2026): archiviert = nicht mehr in neuen Auswahllisten, leer = aktiv
     Feld("archiviert", "Archiviert", "auswahl", auswahl="janein", breite=75)),
    ("werkstoff_id",),
    "Die Werkstoff-ID ist der Schlüssel für Preise, Schneiddaten und Angebot. Die Kategorie (Stahl, Edelstahl, "
    "Aluminium) ordnet die Auswahl im Angebot und liefert Schneiddaten und Oberflächen, wenn der Werkstoff keine "
    "eigenen hat. Der Tonnenpreis ergibt automatisch den Preis je kg, je m und je Stange; Abweichungen unter "
    "'Preise' eintragen. Die Spalten 'Anfrage: …' setzen die Anforderungen, die in der Materialanfrage unter dem "
    "Werkstoff stehen (Prüfbescheinigung nach EN 10204, Herkunft EU, Maßtoleranzen nach Norm). Rohrlaser: "
    "Rohrart nahtlos oder stranggepresst = ohne Schweißnaht (eine Nahtvorgabe der Teile entfällt, kein "
    "Stangenwechsel SN); Schneidgas 'nur N₂'/'nur O₂' nimmt nur die Schneiddaten-Zeilen dieses Gases; "
    "Vorschub-Faktor wirkt auf die Schneiddaten der Kategorie (nicht auf eigene Zeilen des Werkstoffs); Laser "
    "'nur Faser' warnt auf einer CO₂-Maschine; der Laser-Hinweis steht in Werkstoffwahl, Angebots-Check, "
    "Kalkulation und Werkstattpapieren. Teuerungszuschlag (Legierungs-/Materialteuerungszuschlag, z. B. bei "
    "Edelstahl und Aluminium): je '%' auf den Materialpreis aus Lieferlängen, Preisen oder Tonnenpreis oder je "
    "'€/kg' auf das Stangengewicht; nicht auf Preise von Hand und Oberflächen-Aufpreise. Stand = Stichtag des "
    "Zuschlags (z. B. Monat des Lieferanten); festgeschriebene Angebote behalten ihren Zuschlag. CO₂ [kg/kg]: "
    "kg CO₂ je kg Material für die CO₂-Bilanz (Funktion CO₂-Bilanz), leer = Richtwert der Kategorie.")

OBERFLAECHEN = Tabelle(
    "oberflaechen", "Oberflächen",
    (Feld("oberflaeche", "Oberfläche", pflicht=True, breite=120),
     Feld("kategorie", "Kategorie (leer = alle)", "auswahl", auswahl="kategorie", breite=110),
     Feld("aufpreis_m", "Aufpreis [€ je Basis]", "zahl", 0, 10000, stellen=2, breite=80),
     Feld("angebotstext", "Text im Angebot", breite=160),
     Feld("bemerkung", "Bemerkung", breite=260),
     # Plan Abrechnungsregeln 28.10.2026 (Schritt 1): Basis des Aufpreises, leer = €/m wie bisher
     Feld("aufpreis_basis", "Aufpreis je", "auswahl", auswahl="aufpreisbasis", breite=70),
     # MAT-014 (Roadmap Phase 2, 13.11.2026), leer = kein Vergleich: Werkstoff des schon veredelten Vormaterials
     # (z. B. sendzimirverzinkt) und Arbeitstage für das Veredeln nach dem Laser
     Feld("vormaterial", "Vormaterial schon veredelt (Werkstoff-ID)", "auswahl", auswahl="werkstoff", breite=130),
     Feld("veredeln_tage", "Veredeln nach dem Laser [Arbeitstage]", "ganz", 0, 365, breite=80)),
    ("oberflaeche",),
    "Oberfläche des Rohmaterials, je Position wählbar (leer = roh). Teile mit unterschiedlicher Oberfläche "
    "kommen nie auf dieselbe Stange. Der Aufpreis kommt auf den Materialpreis der Stange (mit Verschnitt), je "
    "nach 'Aufpreis je' in €/m (leer, wie bisher), €/kg (× Metergewicht) oder €/m² (× Umfang); ein "
    "abweichender Materialpreis in der Position ersetzt Preis und Aufpreis. Kategorie: für welche Werkstoffe "
    "die Oberfläche passt (sonst Warnung im Angebot).")

PREISE = Tabelle(
    "preise", "Preise",
    (Feld("profil_id", "Profil-ID", "auswahl", auswahl="profil", pflicht=True, breite=130),
     Feld("werkstoff_id", "Werkstoff-ID", "auswahl", auswahl="werkstoff", pflicht=True, breite=120),
     Feld("basis", "Preisbasis", "auswahl", auswahl="preisbasis", pflicht=True, breite=80),
     Feld("preis", "Preis [€]", "zahl", 0.01, 100000, stellen=2, pflicht=True, breite=80),
     Feld("lieferlaenge", "Liefer-Stangenlänge [mm]", "ganz", 500, 20000),
     Feld("gueltig_ab", "Gültig ab", "datum", breite=90),
     Feld("lieferant", "Lieferant", breite=140),
     Feld("bemerkung", "Bemerkung", breite=160),
     # MAT-013 (Roadmap Phase 2, 13.11.2026): Mindestabnahme des Lieferanten (Bund), leer = keine
     Feld("mindest_stangen", "Mindestabnahme [Stangen]", "ganz", 0, 10000, breite=80)),
    ("profil_id", "werkstoff_id"),
    "Je Kombination Profil + Werkstoff höchstens eine Zeile. Preisbasis €/kg, €/m oder €/Stange "
    "(bezogen auf die Liefer-Stangenlänge). Ohne Zeile gilt der Tonnenpreis des Werkstoffs.",
    berechnet=(("Preis €/m automatisch", preis_je_m_automatisch, 2),))

LIEFERLAENGEN = Tabelle(
    "lieferlaengen", "Lieferlängen",
    (Feld("profil_id", "Profil-ID", "auswahl", auswahl="profil", pflicht=True, breite=130),
     Feld("werkstoff_id", "Werkstoff-ID", "auswahl", auswahl="werkstoff", pflicht=True, breite=120),
     Feld("laenge", "Lieferlänge [mm]", "ganz", 500, 30000, pflicht=True, breite=90),
     Feld("basis", "Preisbasis (leer = wie Preise)", "auswahl", auswahl="preisbasis", breite=95),
     Feld("preis", "Preis [€]", "zahl", 0.01, 100000, stellen=2, breite=80),
     Feld("gueltig_ab", "Gültig ab", "datum", breite=90),
     Feld("lieferant", "Lieferant", breite=140),
     Feld("bemerkung", "Bemerkung", breite=200),
     Feld("mindest_stangen", "Mindestabnahme [Stangen]", "ganz", 0, 10000, breite=80)),
    ("profil_id", "werkstoff_id", "laenge"),
    "Weitere lieferbare Stangenlängen je Profil + Werkstoff (z. B. 12.000 mm). Das Angebot vergleicht sie mit der "
    "Stangenlänge des Angebots und empfiehlt sie nur bei ausreichender Kostenersparnis (Einstellungen, Gruppe "
    "Lieferlängen). Längen über der max. Stangenlänge der Maschine schneidet der Lieferant auf die geplanten "
    "Stangenlängen zu. Preis leer = €/kg- bzw. €/m-Preis aus 'Preise', ohne Zeile dort der Tonnenpreis. Gibt es "
    "für Profil + Werkstoff Zeilen, ist die Stangenlänge des Angebots nur lieferbar, wenn sie hier oder als "
    "Liefer-Stangenlänge in 'Preise' steht. Ohne Zeile gelten Profile über dem Hüllkreis-Ø aus den Einstellungen "
    "(Vorgabe 70 mm) zusätzlich als 12 m lieferbar, Preis wie 'Preise'; kleinere ohne Zeile nie. Profile: "
    "Lieferlängen vergleichen = nein schließt ein Profil ganz aus.")

# Mehrere Lieferanten je Material (Materialplattform, Schema 103, Patrick 23.11.2026): Angebote, Preislisten und
# Konditionen der Lieferanten. Gerechnet wird weiter mit 'Preise' bzw. 'Lieferlängen' (aktiver Preis); „Als aktiven
# Preis übernehmen“ auf der Seite Material schreibt eine Zeile dorthin (materialplattform.lieferant_uebernehmen).
MATERIAL_LIEFERANTEN = Tabelle(
    "material_lieferanten", "Material-Lieferanten",
    (Feld("profil_id", "Profil-ID", "auswahl", auswahl="profil", pflicht=True, breite=130),
     Feld("werkstoff_id", "Werkstoff-ID", "auswahl", auswahl="werkstoff", pflicht=True, breite=120),
     Feld("lieferant", "Lieferant", "auswahl", auswahl="zukauflieferant", pflicht=True, breite=150),
     Feld("artikelnr", "Artikelnr. des Lieferanten", breite=120),
     Feld("basis", "Preisbasis", "auswahl", auswahl="preisbasis", breite=80),
     Feld("preis", "Preis [€]", "zahl", 0.01, 100000, stellen=2, breite=80),
     Feld("laenge", "Lieferlänge [mm]", "ganz", 500, 30000, breite=90),
     Feld("gueltig_ab", "Gültig ab", "datum", breite=90),
     Feld("gueltig_bis", "Gültig bis", "datum", breite=90),
     Feld("lieferzeit", "Lieferzeit [Tage]", "ganz", 0, 3650, breite=75),
     Feld("mindest_stangen", "Mindestabnahme [Stangen]", "ganz", 0, 10000, breite=80),
     Feld("ab_menge", "Staffel ab [m]", "zahl", 0, 1000000, stellen=0, breite=75),
     Feld("ve_stangen", "Verpackungseinheit [Stangen]", "ganz", 0, 10000, breite=85),
     Feld("bevorzugt", "Bevorzugter Lieferant", "auswahl", auswahl="janein", breite=80),
     Feld("bemerkung", "Bemerkung", breite=200)),
    ("profil_id", "werkstoff_id", "lieferant", "laenge", "ab_menge"),
    "Weitere Lieferanten je Profil + Werkstoff mit Preis, Gültigkeit, Lieferzeit, Bestellnummer und Mindestabnahme "
    "(Preislisten, Angebote). Die Kalkulation rechnet mit 'Preise' bzw. 'Lieferlängen'; auf der Seite Material "
    "übernimmt „Als aktiven Preis übernehmen“ eine Zeile dorthin. Lieferanten stammen aus dem Lieferantenstamm der "
    "Zukaufartikel. Lieferlänge leer = Stangenlänge der Preise-Zeile. Staffel ab: der Preis gilt ab dieser Menge in "
    "Metern (leer = ab der ersten Stange); Verpackungseinheit: nur in Vielfachen bestellbar (Bund).")

# Materialstamm (Patrick 23.11.2026, Master-Auftrag Materialdatenbank): die ausdrückliche Zuordnung Werkstoff ×
# Abmessung (viele zu viele) mit Materialnummer aus dem ERP. Preise, Lieferlängen und Lieferanten hängen weiter an
# Profil + Werkstoff; der Materialstamm sagt, welche Kombinationen es gibt, wie sie im ERP heißen und ob sie aktiv sind.
MATERIALSTAMM = Tabelle(
    "materialstamm", "Materialstamm",
    (Feld("profil_id", "Profil-ID", "auswahl", auswahl="profil", pflicht=True, breite=130),
     Feld("werkstoff_id", "Werkstoff-ID", "auswahl", auswahl="werkstoff", pflicht=True, breite=120),
     Feld("oberflaeche", "Oberfläche", "auswahl", auswahl="oberflaeche", breite=90),
     Feld("materialnr", "Materialnummer (ERP)", breite=110),
     Feld("bezeichnung", "Materialbezeichnung", breite=220),
     Feld("handelsname", "Handelsbezeichnung", breite=140),
     Feld("lieferant", "Hersteller / Lieferant", "auswahl", auswahl="zukauflieferant", breite=140),
     # Paket D Materialvorbereitung (Patrick 11.12.2026): Verpackung bzw. Schutz der Lieferstangen; leer = unbekannt
     Feld("verpackung", "Verpackung / Schutz (leer = unbekannt)", "auswahl", auswahl="verpackungsart", breite=110),
     Feld("aktiv", "Aktiv", "auswahl", auswahl="janein", breite=60),
     Feld("angelegt", "Angelegt am", "datum", breite=90),
     Feld("geaendert", "Geändert am", "datum", breite=90),
     Feld("quelle", "Herkunft", breite=120),
     Feld("bemerkung", "Bemerkung", breite=200)),
    ("profil_id", "werkstoff_id", "oberflaeche"),
    "Welche Werkstoffe es in welcher Abmessung gibt (eine Abmessung in mehreren Werkstoffen, ein Werkstoff in "
    "mehreren Abmessungen), mit Materialnummer und Bezeichnung aus dem ERP, Handelsbezeichnung, Hersteller bzw. "
    "Lieferant und Aktiv. Inaktive Materialien stehen in neuen Positionen nicht zur Auswahl; bestehende Angebote "
    "rechnen unverändert. Werkstoffdaten (Werkstoff-Nr., Gruppe, Dichte, Güte) stehen in 'Werkstoffe', Maße in "
    "'Profile', Preise in 'Preise' und 'Material-Lieferanten'. Der ERP-Stammdaten-Import füllt die Tabelle.")

# Materialvorbereitung (Paket D, Patrick 11.12.2026): Auspacken und Bereitstellen der Lieferstangen je Werkstoff-
# Kategorie, Oberfläche und Verpackung (Materialstamm). Zeit je Verpackungseinheit (Bund, Material-Lieferanten) und je
# Stange, nie je Teil; ohne Verpackungsangabe am Material kein Zeitwert (rechnen.materialvorbereitung)
MATERIALVORBEREITUNG = Tabelle(
    "materialvorbereitung", "Materialvorbereitung",
    (Feld("regel", "Arbeitsschritt", pflicht=True, breite=280),
     Feld("kategorie", "Kategorie (leer = alle)", "auswahl", auswahl="kategorie", breite=100),
     Feld("oberflaeche", "Oberfläche (leer = alle)", "auswahl", auswahl="oberflaeche", breite=90),
     Feld("verpackung", "Verpackung / Schutz", "auswahl", auswahl="verpackungsart", pflicht=True, breite=110),
     Feld("satz", "Stundensatz", "auswahl", auswahl="stundensatz", pflicht=True, breite=120),
     Feld("personen", "Personen", "ganz", 1, 20, breite=70),
     Feld("ruestzeit", "Je Verpackungseinheit [min]", "zahl", 0, 1440, stellen=1, breite=85),
     Feld("zeit_stange", "Je Stange [s]", "zahl", 0, 36000, stellen=1, breite=75),
     Feld("zeit_m", "Je Meter Stange [s]", "zahl", 0, 3600, stellen=1, breite=75),
     Feld("schaetzwert", "Schätzwert", "auswahl", auswahl="janein", breite=70),
     Feld("aktiv", "Aktiv", "auswahl", auswahl="janein", breite=60),
     Feld("bemerkung", "Bemerkung", breite=260)),
    ("regel",),
    "Auspacken und Bereitstellen des Rohmaterials vor dem Laser, je Werkstoff-Kategorie, Oberfläche und Verpackung "
    "des Materials (Spalte 'Verpackung / Schutz' im Materialstamm). Zeit = Je Verpackungseinheit × Anzahl Bunde "
    "(Verpackungseinheit aus 'Material-Lieferanten', sonst ein Bund je Material) + Je Stange × Stangen + Je Meter × "
    "Stangenlänge; Kosten = Zeit × Personen × Stundensatz, auf die Teile des Materials nach Länge verteilt. Nie je "
    "Teil. Ohne Verpackungsangabe am Material rechnet nichts (das Programm rät keine Verpackung). Die genaueste "
    "passende Regel gilt (Kategorie und Oberfläche gefüllt vor leer). Schätzwert = ja: Richtwert, bitte durch eigene "
    "Zeiten ersetzen. Es geht um das Entfernen vorhandener Schutzfolie bzw. Papierverpackung, nicht um das Verpacken "
    "der Fertigteile (Tabelle Verpackung).")

MATERIAL_INDEX = Tabelle(
    "material_index", "Materialindex",
    (Feld("monat", "Monat (JJJJ-MM)", pflicht=True, breite=90),
     Feld("kategorie", "Kategorie (leer = alle)", "auswahl", auswahl="kategorie", breite=110),
     Feld("werkstoff_id", "Werkstoff-ID (leer = ganze Kategorie)", "auswahl", auswahl="werkstoff", breite=130),
     Feld("zuschlag", "Zuschlag [€/t]", "zahl", -100000, 100000, stellen=0, pflicht=True, breite=90),
     Feld("quelle", "Quelle", breite=160),
     Feld("bemerkung", "Bemerkung", breite=200)),
    ("monat", "kategorie", "werkstoff_id"),
    "Legierungszuschlag bzw. Stahlindex je Monat (von Hand oder per CSV, Werte vom Lieferanten). Der "
    "Tonnenpreis des Werkstoffs gilt als Basis; neue Angebote rechnen mit Basis + Zuschlag des laufenden Monats "
    "(Werkstoff-Zeile vor Kategorie vor „alle“; ohne Zeile für den Monat gilt der letzte frühere Monat). Zeilen in "
    "'Preise' und 'Lieferlängen' bleiben unverändert. Festgeschriebene Angebote behalten ihren Preis, der "
    "Preiswächter meldet sie. Leere Tabelle = kein Zuschlag.")

MASCHINEN = Tabelle(
    "maschinen", "Maschinen",
    (Feld("maschinen_id", "Maschinen-ID", pflicht=True, breite=100),
     Feld("bezeichnung", "Bezeichnung", breite=170),
     Feld("endbeschnitt", "Endbeschnitt [mm]", "zahl", 0, 2000, stellen=0),
     Feld("greiferrest", "Greiferrest [mm]", "zahl", 0, 2000, stellen=0),
     Feld("schnittverlust", "Schnittverlust je Schnitt [mm]", "zahl", 0, 20, stellen=1),
     Feld("max_stange", "Max. Stangenlänge [mm]", "ganz", 500, 20000),
     Feld("stundensatz", "Stundensatz [€/h]", "zahl", 0, 10000, stellen=2),
     Feld("kontur_klein", "Kontur klein bis [mm]", "zahl", 0.1, 5000, stellen=1),
     Feld("kontur_mittel", "Kontur mittel bis [mm]", "zahl", 0.1, 5000, stellen=1),
     Feld("kontur_klein_wand", "Kontur klein bis [× Wand]", "zahl", 0.1, 1000, stellen=1),
     Feld("kontur_mittel_wand", "Kontur mittel bis [× Wand]", "zahl", 0.1, 1000, stellen=1),
     Feld("abstand", "Abstand getrennte Schnitte [mm]", "zahl", 0, 100, stellen=1),
     Feld("ruestzeit", "Rüstzeit je Angebot [min]", "zahl", 0, 1440, stellen=0),
     Feld("stangenwechsel", "Stangenwechsel je Stange [s]", "zahl", 0, 3600, stellen=0),
     Feld("stangenwechsel_sn", "Stangenwechsel SN je Stange [s]", "zahl", 0, 3600, stellen=0),
     Feld("bemerkung", "Bemerkung", breite=160),
     Feld("max_huellkreis", "Max. Hüllkreis-Ø [mm]", "zahl", 1, 2000, stellen=1),
     Feld("max_kg_m", "Max. Metergewicht [kg/m]", "zahl", 0.1, 1000, stellen=1),
     Feld("min_stange", "Min. Stangenlänge Zuschnitt [mm]", "ganz", 0, 20000),
     Feld("d3", "3D: Bearbeitung verfügbar", "auswahl", auswahl="janein", breite=80),
     Feld("schwenk_min", "3D: Schwenkwinkel min. [°]", "zahl", -89, 0, stellen=0, breite=85),
     Feld("schwenk_max", "3D: Schwenkwinkel max. [°]", "zahl", 0, 89, stellen=0, breite=85),
     Feld("greif_3d", "3D: Greifmaß [mm]", "zahl", 0, 5000, stellen=0, breite=80),
     Feld("zeit_3d", "3D: Zusatzzeit je Bearbeitung [s]", "zahl", 0, 600, stellen=1, breite=95),
     Feld("faktor_3d", "3D: Faktor Schneidzeit", "zahl", 0.1, 10, stellen=2, breite=80),
     Feld("sonder_spannbar", "RP-/Sonderprofile spannbar", "auswahl", auswahl="janein", breite=85),
     Feld("ruest_sonder", "Rüstzuschlag Sonderprofil [min je Abmessung]", "zahl", 0, 1440, stellen=0, breite=95),
     Feld("duese_min", "Mindestabstand Düse [mm]", "zahl", 0, 200, stellen=1, breite=85),
     Feld("min_teil", "Kürzestes Teil [mm]", "zahl", 0, 20000, stellen=0, breite=80),
     Feld("zeit_kontur", "Zeit je Kontur (Anfahren/Drehen) [s]", "zahl", 0, 60, stellen=2, breite=95),
     # Plan „Kalkulation und Berechnung verbessern“ (Patrick 29.10.2026, alles a): Nebenzeit, Schneidgas, Profilwechsel
     Feld("zeit_teil", "Nebenzeit je Teil (Ausschieben/Entnehmen) [s]", "zahl", 0, 600, stellen=1, breite=95),
     Feld("gas_n2", "Schneidgas N₂ [€/h]", "zahl", 0, 1000, stellen=2, breite=85),
     Feld("gas_o2", "Schneidgas O₂ [€/h]", "zahl", 0, 1000, stellen=2, breite=85),
     Feld("ruest_form", "Rüstzuschlag je weiterer Profilform [min]", "zahl", 0, 1440, stellen=0, breite=95),
     # Schichtkalender der Wochenauslastung (Plan 29.10.2026 2b, auslastung.py); leer = Einstellung
     Feld("schicht_stunden", "Schicht: Stunden je Arbeitstag", "zahl", 0, 24, stellen=1, breite=90),
     # Sperrtage je Maschine (Vorschlag F7, 02.11.2026): Wartung, Umbau, Stillstand wie die Betriebsruhe
     Feld("sperrtage", "Schicht: Sperrtage (Wartung, Stillstand; z. B. 10.11.2026; 01.12.2026-03.12.2026)",
          breite=170),
     # Mannlose Laufzeit (Vorschlag J3, 02.11.2026): ab so vielen Laserstunden je Los läuft die Maschine allein
     # (Bundlader, Nacht) mit dem kleineren Satz; leer = aus
     Feld("mannlos_ab", "Mannlos: ab Laufzeit je Los [h] (leer = aus)", "zahl", 0, 1000, stellen=1, breite=90),
     Feld("mannlos_satz", "Mannlos: Stundensatz [€/h]", "zahl", 0, 10000, stellen=2, breite=85),
     # Mannloser Betrieb (Paket C, Patrick 11.12.2026): Betriebsart und betriebliche Freigabe; mit 'mannlos
     # freigegeben' gilt 'Mannlos: ab Laufzeit je Los' als gebundene Anlaufzeit je Lauf, Nebenzeit bleibt gebunden,
     # 'Mannlos: Stundensatz' leer = Satz ohne Personalanteil. Das Programm behauptet keine technische Zulässigkeit.
     Feld("betriebsart", "Mannlos: Betriebsart (leer = wie bisher)", "auswahl", auswahl="betriebsart", breite=130),
     Feld("mannlos_max_h", "Mannlos: höchstens unbeaufsichtigt je Lauf [h] (leer = ohne Grenze)", "zahl", 0, 1000,
          stellen=1, breite=95),
     Feld("mannlos_freigabe", "Mannlos: Freigabe (wer, Datum, Bedingungen)", breite=200),
     # Besetzung der Maschine (Paket B mannloser Betrieb/Personal, Patrick 11.12.2026): Standard 1 Bediener, 0 Helfer
     # (leer = Standard); in der Stundensatz-Ermittlung je Person mit dem Betreuungsanteil. Beim Satz von Hand sagt
     # 'davon Bediener', wie viel des Satzes Personal ist (leer = unbekannt; Grundlage für mannlosen Betrieb)
     Feld("bediener", "Besetzung: Bediener [Personen] (leer = 1)", "ganz", 0, 10, breite=85),
     Feld("helfer", "Besetzung: Helfer [Personen] (leer = 0)", "ganz", 0, 10, breite=85),
     Feld("satz_bediener", "Stundensatz von Hand: davon Bediener und Helfer [€/h]", "zahl", 0, 10000, stellen=2,
          breite=95),
     # Stundensatz-Ermittlung je Maschine (Patrick 29.10.2026, stundensatz.py): von Hand (leer) oder ermittelt
     Feld("satz_art", "Stundensatz von Hand/ermittelt", "auswahl", auswahl="satzart", breite=95),
     Feld("gas_zusatz", "Gas zusätzlich zum Stundensatz", "auswahl", auswahl="janein", breite=90),
     Feld("anschaffung", "Ermittlung: Anschaffung [€]", "zahl", 0, 1e8, stellen=0, breite=95),
     Feld("nutzungsdauer", "Ermittlung: Nutzungsdauer [Jahre]", "zahl", 0, 50, stellen=0, breite=90),
     Feld("flaeche", "Ermittlung: Fläche [m²]", "zahl", 0, 10000, stellen=0, breite=80),
     Feld("instandhaltung", "Ermittlung: Instandhaltung [% je Jahr]", "zahl", 0, 50, stellen=1, breite=95),
     Feld("wartung", "Ermittlung: Wartung, Versicherung [€/Jahr]", "zahl", 0, 1e7, stellen=0, breite=100),
     Feld("leistung_kw", "Ermittlung: Anschlussleistung [kW]", "zahl", 0, 1000, stellen=1, breite=90),
     Feld("verschleiss", "Ermittlung: Verschleiß [€/h]", "zahl", 0, 1000, stellen=2, breite=85),
     Feld("bediener_anteil", "Ermittlung: Bediener [% Betreuung]", "zahl", 0, 100, stellen=0, breite=90),
     # Prüfung Kalkulationsbasis 7 (Patrick 02.11.2026): Strom nach mittlerer Last statt voller Anschlussleistung
     Feld("last_anteil", "Ermittlung: mittlere Last [% der Anschlussleistung]", "zahl", 1, 100, stellen=0, breite=95),
     # Teil am Stangenende (Plan ArTube-Unterlagen A1, Patrick 12.11.2026; stangenende.py): Abfall vor dem letzten
     # Teil abtrennen, das letzte Teil nutzt den Greiferrest; Spannbereich = Greiferrest
     Feld("stangenende", "Teil am Stangenende (Abfall vorziehen)", "auswahl", auswahl="janein", breite=95),
     Feld("stangenende_min", "Stangenende: Mindestabfall [mm] (leer = 5)", "zahl", 0, 1000, stellen=0, breite=90),
     Feld("stangenende_max", "Stangenende: höchster Abfall [mm] (leer = 300)", "zahl", 0, 5000, stellen=0, breite=90),
     # Machbarkeit je Maschine (Plan ArTube-Unterlagen C2, 12.11.2026): kleinstes spannbares Profil, Lader
     Feld("min_huellkreis", "Min. Hüllkreis-Ø [mm] (kleinstes spannbares Profil)", "zahl", 0, 2000, stellen=1),
     Feld("max_stange_kg", "Max. Stangengewicht Lader [kg]", "zahl", 0, 10000, stellen=0),
     # MAT-021 (Roadmap Phase 2, 13.11.2026, leer = aus): schwere Stangen (Kran, zweite Person) brauchen länger
     Feld("schwer_ab_kg", "Schwere Stange ab [kg] (Stangenwechsel länger)", "zahl", 0, 10000, stellen=0, breite=90),
     Feld("zeit_schwer", "Mehrzeit je schwerer Stange [s]", "zahl", 0, 3600, stellen=0, breite=90),
     # Laserzeit genauer (Plan ArTube-Unterlagen Paket 2 und 7, 12.11.2026; zeit_zusatz.py): leer = aus
     Feld("zeit_drehen", "Drehzeit je Seitenwechsel [s]", "zahl", 0, 600, stellen=1, breite=85),
     Feld("zeit_messen_schnell", "Messzyklus schnell [s] (leer = 4)", "zahl", 0, 600, stellen=1, breite=85),
     Feld("zeit_messen_sorgfaeltig", "Messzyklus sorgfältig [s] (leer = 8)", "zahl", 0, 600, stellen=1, breite=85),
     Feld("zeit_ausrichten", "Ausrichtzeit asymmetrische Profile je Stange [s]", "zahl", 0, 3600, stellen=0, breite=95),
     Feld("lademinimum", "Lademinimum [mm] (kürzer = von Hand laden)", "zahl", 0, 20000, stellen=0, breite=90),
     Feld("zeit_hand_laden", "Laden von Hand je Stange [s] (leer = 60)", "zahl", 0, 3600, stellen=0, breite=90),
     Feld("active_tilt", "Active Tilt (Lochfelder bis 3 mm Wand)", "auswahl", auswahl="janein", breite=85),
     Feld("abfall_max", "Größter Abfall ohne Sichern [mm] (leer = Einstellung)", "zahl", 0, 2000, stellen=0, breite=90),
     Feld("anfahrweg", "Anfahrweg je Innenkontur [mm]", "zahl", 0, 100, stellen=1, breite=85),
     Feld("beschleunigung_dick", "Langsamer ab 6 mm Wand mit N₂", "auswahl", auswahl="janein", breite=90),
     Feld("kleines_rohr_bis", "Kleines Rohr bis Hüllkreis-Ø [mm]", "zahl", 0, 500, stellen=1, breite=85),
     Feld("entlade_laenge", "Entladegrenze Länge [mm]", "zahl", 0, 20000, stellen=0, breite=85),
     Feld("entlade_kg", "Entladegrenze Gewicht [kg]", "zahl", 0, 5000, stellen=1, breite=85),
     Feld("zeit_entnahme", "Entnahme von Hand je Teil [s] (leer = 30)", "zahl", 0, 3600, stellen=0, breite=90),
     # CALC-015 (Roadmap Phase 2, 13.11.2026), leer = aus: Kran bzw. zweite Person beim Entladen und Sortieren
     Feld("handling_laenge", "Handling-Zuschlag ab Teillänge [mm]", "zahl", 0, 20000, stellen=0, breite=85),
     Feld("handling_kg", "Handling-Zuschlag ab Teilgewicht [kg]", "zahl", 0, 5000, stellen=1, breite=85),
     Feld("zeit_handling", "Handling-Zuschlag je Teil [s]", "zahl", 0, 3600, stellen=0, breite=80),
     # Plan ArTube-Unterlagen A3: Teil in Lieferlänge ohne Trennschnitt (stangenende.ganze_stange)
     Feld("ganze_stange", "Ganze Stange ohne Trennschnitt", "auswahl", auswahl="janein", breite=90),
     # 2D/3D-Schnitt (Plan ArTube-Unterlagen H1, H3, Patrick 12.11.2026): leer = wie bisher
     Feld("param_3d", "3D: Schnittparameter", "auswahl", auswahl="param3d", breite=110),
     Feld("kanten_innen", "Eckzeit für Innenkonturen über die Kante", "auswahl", auswahl="janein", breite=95),
     # Plan ArTube-Unterlagen G5: 3D-Winkel über dem Schwenkwinkel; leer = begrenzen mit WARNUNG (wie bisher)
     Feld("schwenk_ueber", "3D: Winkel über Schwenkwinkel", "auswahl", auswahl="schwenkueber", breite=110),
     Feld("rand_ohne_einstich", "Ausklinkung offener Profile ohne Einstich", "auswahl", auswahl="janein", breite=95),
     # Dynamik statt fester Zeiten (dynamik.py, Patrick 12.11.2026); leer = feste Zeiten
     Feld("eilgang_x", "Dynamik: Eilgang X [m/min]", "zahl", 0, 500, stellen=0, breite=80),
     Feld("beschl_x", "Dynamik: Beschleunigung X [m/s²]", "zahl", 0, 100, stellen=1, breite=85),
     Feld("drehzahl", "Dynamik: Drehzahl Spannfutter [U/min]", "zahl", 0, 1000, stellen=0, breite=90),
     Feld("beschl_dreh", "Dynamik: Drehbeschleunigung [°/s²]", "zahl", 0, 100000, stellen=0, breite=90),
     Feld("beschl_schnitt", "Dynamik: Schneidbeschleunigung [m/s²]", "zahl", 0, 100, stellen=1, breite=90),
     Feld("gas_luft", "Schneidgas Druckluft [€/h]", "zahl", 0, 1000, stellen=2, breite=85),
     # Laserzeit vollständig berechnen (Patrick 16.11.2026), Phase 1 E1: Einstechzeit aus Wand, Leistung, Werkstoff
     # (einstechen.py); Grundzeit leer = Einstechzeit der Schneiddaten wie bisher
     Feld("laser_kw", "Laserleistung [kW]", "zahl", 0, 100, stellen=1, breite=75),
     Feld("einstich_grund", "Einstechen berechnen: Grundzeit Gas/Höhe [s] (leer = Schneiddaten)", "zahl", 0, 10,
          stellen=2, breite=110),
     Feld("einstich_ueberwachung", "Einstichüberwachung (z. B. PierceLine)", "auswahl", auswahl="janein",
          breite=95),
     # Phase 3 (E4-E6): Kopfhub Z je Kontur, Stangenwechsel und Nebenzeit, Messen und Handarbeit berechnet;
     # leer = feste Zeiten wie bisher (zeit_zusatz.py)
     Feld("hub_z", "Kopfhub Z je Kontur [mm]", "zahl", 0, 200, stellen=1, breite=80),
     Feld("eilgang_z", "Dynamik: Eilgang Z [m/min]", "zahl", 0, 500, stellen=0, breite=80),
     Feld("beschl_z", "Dynamik: Beschleunigung Z [m/s²]", "zahl", 0, 100, stellen=1, breite=85),
     Feld("zeit_regelung", "Einschwingen Abstandsregelung [s]", "zahl", 0, 10, stellen=2, breite=85),
     Feld("zeit_laden", "Stangenwechsel berechnen: Laden [s] (leer = fester Stangenwechsel)", "zahl", 0, 600,
          stellen=1, breite=110),
     Feld("laden_parallel", "Laden parallel zum letzten Teil", "auswahl", auswahl="janein", breite=85),
     Feld("zeit_spannen", "Spannen [s]", "zahl", 0, 600, stellen=1, breite=70),
     Feld("zeit_vermessen", "Vermessen der Stange [s]", "zahl", 0, 600, stellen=1, breite=80),
     Feld("zeit_naht", "Schweißnaht suchen je Stange [s]", "zahl", 0, 600, stellen=1, breite=85),
     Feld("zeit_entladen", "Nebenzeit berechnen: Entladen je Teil [s] (leer = Nebenzeit je Teil)", "zahl", 0, 600,
          stellen=1, breite=110),
     # Entladen berechnet (Patrick 16.11.2026 „Entladen auch automatisch berechnen“): Grundzeit + je m + je kg
     Feld("entladen_grund", "Entladen berechnen: Grundzeit Klappe/Auflage [s] (leer = Entladen je Teil)", "zahl",
          0, 600, stellen=1, breite=110),
     Feld("entladen_je_m", "Entladen: Zeit je m Teillänge [s]", "zahl", 0, 600, stellen=2, breite=80),
     Feld("entladen_je_kg", "Entladen: Zeit je kg Teilgewicht [s]", "zahl", 0, 600, stellen=2, breite=80),
     # Anfahrweg (Anschnitt) immer Materialstärke + Zugabe (Patrick 16.11.2026: „Anfahrtswege immer Materialstärke+1mm“)
     Feld("anfahrweg_zugabe", "Anfahrweg berechnen: Materialstärke + Zugabe [mm] (leer = fester Anfahrweg)", "zahl",
          0, 50, stellen=1, breite=110),
     Feld("antast_weg", "Messen: Antastweg [mm]", "zahl", 0, 500, stellen=1, breite=75),
     Feld("antast_v", "Messen: Antastgeschwindigkeit [mm/min]", "zahl", 0, 100000, stellen=0, breite=90),
     Feld("hand_grund", "Von Hand: Grundzeit [s] (leer = feste Zeiten)", "zahl", 0, 600, stellen=1, breite=90),
     Feld("hand_je_kg", "Von Hand: Zeit je kg [s]", "zahl", 0, 600, stellen=2, breite=75),
     Feld("hand_je_m", "Von Hand: Zeit je m [s]", "zahl", 0, 600, stellen=2, breite=75),
     # Phase 5 (Patrick 16.11.2026): Leerwege wie der Kopf fährt – kurz unten bleiben, lang Froschsprung, über die Kante
     # drehen nur mit gehobenem Kopf (dynamik.leerweg_art)
     Feld("hub_ab_weg", "Kopfweg: Kopf heben ab Weg [mm] (leer = Kopfhub je Kontur)", "zahl", 0, 5000, stellen=0,
          breite=100),
     Feld("hub_sicherheit", "Kopfweg: Sicherheitsabstand über der Ecke beim Drehen [mm]", "zahl", 0, 100, stellen=1,
          breite=95),
     Feld("froschsprung", "Kopfweg: Froschsprung (Heben während der Fahrt)", "auswahl", auswahl="janein", breite=90),
     Feld("vorschub_ausnutzung", "Vorschub-Ausnutzung [%] (Puffer, leer = 100)", "zahl", 10, 100, stellen=0,
          breite=90),
     Feld("vorschub_rest", "Vorschub-Restpuffer mit Bahnrechnung [%] (Konturen mit Lage, leer = 100)", "zahl", 10, 100,
          stellen=0, breite=95),
     Feld("dyn_voll_kg", "Dynamik: volle Beschleunigung bis Stangengewicht [kg] (leer = immer voll)", "zahl", 0, 10000,
          stellen=0, breite=110),
     Feld("dyn_min", "Dynamik: Mindestanteil bei schweren Stangen [%]", "zahl", 1, 100, stellen=0, breite=90),
     # Phase 4 E7: Faktoren je Zeitbaustein aus der Kalibrierung mit Ist-Zeiten (leer = 1, nur per „Übernehmen“)
     Feld("faktor_schneiden", "Kalibrierung: Faktor Schneiden (leer = 1)", "zahl", 0.2, 5, stellen=3, breite=75),
     Feld("faktor_einstechen", "Kalibrierung: Faktor Einstechen (leer = 1)", "zahl", 0.2, 5, stellen=3, breite=75),
     Feld("faktor_ecken", "Kalibrierung: Faktor Ecken und Radien (leer = 1)", "zahl", 0.2, 5, stellen=3, breite=75),
     Feld("faktor_bewegen", "Kalibrierung: Faktor Verfahren, Drehen, Kopfhub (leer = 1)", "zahl", 0.2, 5, stellen=3,
          breite=75),
     Feld("faktor_neben", "Kalibrierung: Faktor Nebenzeit, Messen, Entnahme (leer = 1)", "zahl", 0.2, 5, stellen=3,
          breite=75),
     # Phase 7 (Patrick 16.11.2026 „Aluminium mindestens doppelt“): Faktoren je Baustein zusätzlich je Werkstoffgruppe
     # (wirken auf die allgemeinen Faktoren oben; Stahl = allgemein); leer = 1
     *[Feld(f"faktor_{b}_{kurz}", f"Kalibrierung {kat}: Faktor {text} (leer = 1)", "zahl", 0.2, 5, stellen=3, breite=75)
       for kat, kurz in (("Edelstahl", "es"), ("Aluminium", "alu"), ("Buntmetall", "bunt"))
       for b, text in (("schneiden", "Schneiden"), ("einstechen", "Einstechen"), ("ecken", "Ecken und Radien"),
                       ("bewegen", "Verfahren, Drehen, Kopfhub"), ("neben", "Nebenzeit, Messen, Entnahme"))],
     # Fertigbarkeit beim STEP-Import (Laserhub-Vergleich L1/L3, Patrick 20.11.2026, fertigbarkeit.py): leer =
     # Vorgabe, 0 = Prüfung aus; nur Hinweis (gelb), ändert nichts am Teil
     Feld("fb_loch_faktor", "Fertigbarkeit: kleinstes Loch/Schlitz [× Wand] (leer = 0,7)", "zahl", 0, 10, stellen=2,
          breite=85),
     Feld("fb_steg_faktor", "Fertigbarkeit: schmalster Steg [× Wand] (leer = 0,7)", "zahl", 0, 10, stellen=2,
          breite=85),
     Feld("fb_eckradius", "Fertigbarkeit: kleinster Innen-Eckradius [mm] (leer = aus)", "zahl", 0, 50, stellen=2,
          breite=85),
     Feld("fb_gravur_tiefe", "Fertigbarkeit: tiefste Lasergravur [mm] (leer = 0,5)", "zahl", 0, 20, stellen=2,
          breite=85),
     # 247TailorSteel-Vergleich (Patrick 20.11.2026 „Alles einbauen nach Empfehlungen“): eigene Grenzwerte, leer =
     # Vorgabe, 0 = Prüfung aus
     Feld("fb_gravur_abstand", "Fertigbarkeit: Gravur Mindestabstand zur Schnittlinie [mm] (leer = 1,5)", "zahl", 0,
          50, stellen=2, breite=85),
     Feld("fb_umfang_offen", "Fertigbarkeit: Umfang gilt als offen ab [% des Umfangs] (leer = 15)", "zahl", 0, 100,
          stellen=1, breite=85),
     Feld("fb_nm_profil", "Fertigbarkeit: Einnietmuttern bis Profilgröße [mm] (leer = 150)", "zahl", 0, 1000,
          stellen=1, breite=85),
     Feld("fb_nm_wand", "Fertigbarkeit: Einnietmuttern bis Wand [mm] (leer = 3)", "zahl", 0, 50, stellen=2,
          breite=85),
     Feld("schneidtechnik", "Schneidtechnik Standard (leer = 2,5D)", "auswahl", auswahl="schneidtechnik",
          breite=80),
     Feld("fb_xy_faktor", "Fertigbarkeit: Loch im Rundrohr bei XY bis [× Rohr-Ø] (leer = 0,5)", "zahl", 0, 1,
          stellen=2, breite=85)),
    ("maschinen_id",),
    "Endbeschnitt = Anschnitt am Stangenanfang, Greiferrest = nicht nutzbares Ende im Greifer, "
    "Schnittverlust = Materialverlust je Trennschnitt. Konturgrenzen: größtes Hüllmaß der Innenkontur. Kontur "
    "klein/mittel bis × Wand: zusätzlich nach Hüllmaß ÷ Wandstärke (Vorgabe 3 und 8), die strengere Klasse gilt. "
    "Max. Hüllkreis-Ø und max. Metergewicht: größere oder schwerere Profile bekommen im Angebot FEHLER "
    "und werden nicht eingeplant (leer = keine Grenze). Min. Stangenlänge Zuschnitt: kürzeste Stange, die die "
    "automatische Stangenladung nimmt; keine aus einer Lieferstange (z. B. 12 m) zugeschnittene Stange wird kürzer "
    "(leer oder 0 = keine Grenze). Stangenwechsel SN: Zeit je Stange, auf der ein Teil eine feste "
    "Schweißnaht-Lage hat (Naht ausrichten), alle anderen Stangen mit 'Stangenwechsel' (leer = wie Stangenwechsel). "
    "3D (geschwenkter Laserkopf für Gehrungen in 3D und schräge Bohrungen): nur mit 'ja' kalkuliert; Winkel "
    "außerhalb min./max. werden auf die Grenze begrenzt. Greifmaß: Abstand, den eine 3D-Bearbeitung am letzten Teil "
    "einer Stange vom Stangenende braucht (zählt statt des Greiferrests, wenn größer, nie zusätzlich). Schneidzeit "
    "3D = Schneiddaten bei Wand ÷ cos(Winkel) × Faktor + Zusatzzeit je Bearbeitung. RP-/Sonderprofile spannbar: "
    "'nein' = Positionen mit RP-Profil oder Sonderprofil bekommen WARNUNG (Maschine prüfen), leer = ja. "
    "Rüstzuschlag Sonderprofil: zusätzliche Rüstzeit je RP-/Sonderprofil-Abmessung (wie Rüsten je Abmessung). "
    "Mindestabstand Düse: tiefer als dieses Maß steht der Anschlag eines RP-Profils über; Innenkonturen können "
    "darunter liegen und bekommen WARNUNG (prüfen), leer = keine Prüfung. Kürzestes Teil: kürzere Teile kann die "
    "Maschine nicht fertigen; sie bekommen die Stufe der Prüfregel 'Teil zu kurz für die Maschine' (leer = keine "
    "Grenze). Zeit je Kontur (Anfahren/Drehen): Zuschlag je Einstich für das Anfahren der Kontur und das Drehen des "
    "Rohrs dazwischen (jede Innenkontur und jedes Ende), leer = 0; mit echten Schnittzeiten abgleichen. "
    "Nebenzeit je Teil: Ausschieben, Abtrennen und Entnehmen jedes Teils, leer = 0. Schneidgas N₂/O₂: Gaskosten je "
    "Stunde Laserzeit zusätzlich zum Stundensatz, je nach Gas der Schneiddaten (Stickstoff für Edelstahl und Alu ist "
    "teurer), leer = 0; nur bei Stundensatz 'ermittelt' oder 'Gas zusätzlich zum Stundensatz' = ja. Rüstzuschlag je weiterer Profilform: Spannbacken bzw. Spannmittel tauschen, wenn ein Angebot "
    "mehrere Profilformen hat (z. B. Rundrohr und Rechteckrohr), je Form ab der zweiten, leer = 0. "
    "Schicht: Stunden je Arbeitstag für die Wochenauslastung (Analyse → Maschinenauslastung …; leer = Einstellung). "
    "Stundensatz von Hand/ermittelt: leer bzw. 'von Hand' = der eingetragene Stundensatz gilt und enthält Gas und "
    "Strom (Schneidgas nur mit 'Gas zusätzlich zum Stundensatz' = ja); 'ermittelt' = der Satz aus den Feldern "
    "'Ermittlung: …' und den Einstellungen (Knopf 'Stundensatz ermitteln …'), Schneidgas kommt je Teil dazu.")

SCHNEIDDATEN = Tabelle(
    "schneiddaten", "Schneiddaten",
    (Feld("maschinen_id", "Maschinen-ID", "auswahl", auswahl="maschine", pflicht=True, breite=100),
     Feld("werkstoff_id", "Werkstoff-ID", "auswahl", auswahl="werkstoff", breite=120),
     Feld("kategorie", "Kategorie", "auswahl", auswahl="kategorie", breite=90),
     Feld("gas", "Schneidgas", "auswahl", auswahl="gas", breite=70),
     Feld("wand_bis", "Wandstärke bis [mm]", "zahl", 0.1, 50, stellen=1, pflicht=True),
     Feld("vorschub_gross", "Vorschub groß / Trennschnitt [mm/min]", "zahl", 1, 100000, stellen=0, pflicht=True),
     Feld("vorschub_mittel", "Vorschub mittel [mm/min]", "zahl", 1, 100000, stellen=0),
     Feld("vorschub_klein", "Vorschub klein [mm/min]", "zahl", 1, 100000, stellen=0),
     Feld("einstechzeit", "Einstechzeit [s]", "zahl", 0, 60, stellen=1),
     Feld("vorschub_gravur", "Vorschub Gravur [mm/min]", "zahl", 1, 100000, stellen=0),
     Feld("bemerkung", "Bemerkung", breite=160),
     Feld("zeit_ecke", "Zeit je Ecke [s]", "zahl", 0, 60, stellen=2, breite=75),
     Feld("duese", "Düse Ø [mm]", "zahl", 0.3, 10, stellen=1, breite=65),
     Feld("gasdruck", "Gasdruck [bar]", "zahl", 0.1, 40, stellen=1, breite=70),
     # MACH-014 (Patrick 12.11.2026 „Alle Empfehlungen“): Herkunft und Stand jeder Zeile
     Feld("quelle", "Quelle der Werte", "auswahl", auswahl="sd_quelle", breite=105),
     Feld("datum", "Stand", "datum", breite=90)),
    ("maschinen_id", "werkstoff_id", "kategorie", "gas", "wand_bis"),
    "Je Maschine + Werkstoff (oder Kategorie) + Schneidgas gestaffelt nach Wandstärke: es gilt die Zeile mit der "
    "kleinsten 'Wandstärke bis', die mindestens der Profilwandstärke entspricht. Zeilen mit Werkstoff-ID gehen "
    "vor; hat der Werkstoff keine passende Zeile, gelten die Zeilen seiner Kategorie (Werkstoff-ID leer). "
    "Schneidgas: N₂, solange es eine N₂-Zeile für die Wandstärke gibt, darüber O₂ (so endet N₂ ab einer "
    "gewissen Wandstärke). Leere Vorschübe mittel/klein/Gravur nehmen den nächstgrößeren. Zeit je Ecke: Zuschlag "
    "je Ecke im Anfangs- und Endschnitt (der Laser bremst ab): RP-Profile nach ihrer Kontur, Quadrat- und "
    "Rechteckrohr 4, andere 0; leer = 0. Düse Ø und Gasdruck (Überdruck): daraus rechnet das Programm den "
    "Gasverbrauch in m³/h, wenn in den Einstellungen ein Gaspreis €/m³ für das Gas steht (Richtwerte N₂ 1,5-3 mm bei "
    "10-20 bar, O₂ 1-2 mm bei 0,5-1,5 bar); leer = Schneidgas-Zuschlag €/h der Maschine. Quelle der Werte (Hersteller, eigene Messung, Nachkalkulation, Richtwert, geschätzt) und "
    "Stand: die Kalkulation zeigt sie je Teil mit der Sicherheit (hoch/mittel/niedrig); leer = unbekannt.")

GEWINDE = Tabelle(
    "gewinde", "Gewinde",
    (Feld("gewinde", "Gewinde", pflicht=True, breite=80),
     Feld("kernloch", "Kernloch Ø [mm]", "zahl", 0.5, 100, stellen=1, pflicht=True),
     Feld("zeit", "Zeit je Gewinde [s] (alt, wird nicht gerechnet)", "zahl", 0, 3600, stellen=0),
     Feld("bemerkung", "Bemerkung", breite=260),
     Feld("preis", "Preis je Gewinde [€]", "zahl", 0, 1000, stellen=2, breite=90),
     # Plan Gewinde mit Zeiten (16.12.2026, Schema 115): Drehzahl für die Gewindezeit (gewinde.py), leer = Richtwert
     Feld("drehzahl_schneiden", "Drehzahl schneiden [1/min]", "zahl", 1, 20000, stellen=0, breite=85),
     Feld("drehzahl_formen", "Drehzahl formen [1/min]", "zahl", 1, 20000, stellen=0, breite=85)),
    ("gewinde",),
    "ISO-Regelgewinde, Kernloch nach DIN 336. Der STEP-Import vergleicht Bohrungsdurchmesser mit dieser "
    "Tabelle (±0,05 mm). Im Preis zählt nur der Preis je Gewinde (€ je Stück); in 'Bohrungen prüfen' und in den "
    "Zusatzarbeiten lässt er sich je Position ändern. Ohne Preis rechnet das Gewinde mit 0 € (Warnung). Die Zeit je "
    "Gewinde (nur für Zeiten, Auslastung und Arbeitsvorbereitung) rechnet das Programm: Grundzeit + Gewindelänge × "
    "2 ÷ (Steigung × Drehzahl) × Werkstofffaktor; Grundzeit, Faktoren und Rüstzeit stehen in den Einstellungen "
    "(Gewinde), leere Drehzahl = Richtwert.")

# Richtwerte Drehzahl [1/min] (schneiden, formen) je Gewindegröße, wie gewinde.DREHZAHL (16.12.2026, Annahmen)
GEWINDE_DREHZAHL = {"M3": (600, 2000), "M4": (500, 1800), "M5": (450, 1600), "M6": (400, 1500), "M8": (300, 1200),
                    "M10": (250, 1000), "M12": (200, 800), "M14": (180, 700), "M16": (150, 600), "M20": (120, 450),
                    "M24": (100, 350)}


def _pruefung_zusatz(z, k):
    from .zusatz_regeln import pruefung_zusatz
    return pruefung_zusatz(z, k)


def _pruefung_regel(z, k):
    from .zusatz_regeln import pruefung
    return pruefung(z, k)


ZUSATZARBEITEN = Tabelle(
    "zusatzarbeiten", "Zusatzarbeiten",
    (Feld("name", "Zusatzarbeit", pflicht=True, breite=160),
     Feld("art", "Abrechnung", "auswahl", auswahl="zusatzart", pflicht=True, breite=80),
     Feld("preis", "Festpreis [€] bzw. Zeit [s] je Einheit", "zahl", 0, 100000, stellen=2, breite=95),
     Feld("mindest", "Mindestbetrag je Angebot [€]", "zahl", 0, 100000, stellen=2, breite=95),
     Feld("fremd", "Fremdleistung", "auswahl", auswahl="janein", breite=80),
     Feld("angebotstext", "Text im Angebot", breite=170),
     Feld("bemerkung", "Beschreibung", breite=260),
     # Schema 15 (alle leer = wie bisher nur Festpreis): Kategorie, Status, Arbeitszeit × Stundensatz, Material mit
     # Zuschlag, weiterer Zuschlag; rechnen.zusatz_preis bildet daraus den Preis je Einheit
     Feld("kategorie", "Kategorie", breite=110),
     Feld("aktiv", "Aktiv", "auswahl", auswahl="janein", breite=60),
     Feld("zeit", "Zeitaufwand je Einheit", "zahl", 0, 100000, stellen=2, breite=80),
     Feld("zeit_einheit", "Zeiteinheit", "auswahl", auswahl="zeiteinheit", breite=60),
     Feld("satz_id", "Stundensatz-ID", "auswahl", auswahl="zusatzsatz", breite=110),
     Feld("satz", "Stundensatz eigener [€/h]", "zahl", 0, 10000, stellen=2, breite=80),
     Feld("material", "Materialkosten je Einheit [€]", "zahl", 0, 100000, stellen=2, breite=80),
     Feld("zuschlag_material", "Materialzuschlag", "zahl", 0, 100000, stellen=2, breite=80),
     Feld("zuschlag_material_art", "Materialzuschlag in", "auswahl", auswahl="zuschlagart", breite=60),
     Feld("zuschlag_weitere", "Weiterer Zuschlag [%]", "zahl", 0, 1000, stellen=2, breite=80),
     Feld("zuschlag_weitere_basis", "Weiterer Zuschlag auf", "auswahl", auswahl="zuschlagbasis", breite=110),
     # Plan Abrechnungsregeln 28.10.2026 (leer = wie bisher): Menge aus (Bezug), Faktor, Mindestbetrag je Teil
     Feld("bezug", "Menge aus", "auswahl", auswahl="regelmenge", breite=120),
     Feld("faktor", "Faktor Menge", "zahl", 0.01, 100, stellen=3, breite=70),
     Feld("mindest_teil", "Mindestbetrag je Teil [€]", "zahl", 0, 100000, stellen=2, breite=90),
     # Plan Zusatzarbeiten erkennen 03.11.2026: Wörter, an denen das Programm die Zusatzarbeit erkennt (Vorschlag)
     Feld("erkennung", "Erkennungswörter (; getrennt)", breite=200),
     # Plan PROfirst G3 (12.11.2026): Preis je Teil aus Formel und Wertetabelle (zusatz_formel.py), nur €/Stück
     Feld("formel", "Formel Preis je Teil [€]", breite=180),
     Feld("wertetabelle", "Wertetabelle (bis = €; …)", breite=180),
     Feld("tabelle_nach", "Tabelle nach Größe", "auswahl", auswahl="formelgroesse", breite=70),
     # Plan X5 (12.11.2026): Rüstzeit je Los (einmal je Angebot, Position oder Abmessung, je Staffel neu) und
     # Zeitart Personal/Maschine; leer = wie bisher. Nicht bei Gewinde, Senken, Flowdrill, Bohren (nur €/Stück)
     Feld("ruestzeit", "Rüstzeit je Los [min]", "zahl", 0, 10000, stellen=1, breite=80),
     Feld("ruest_bezug", "Rüstzeit je", "auswahl", auswahl="ruestbezug_zusatz", breite=80),
     Feld("zeitart", "Zeitart", "auswahl", auswahl="zeitart", breite=70),
     # Roadmap Phase 2, Paket 2c (13.11.2026), leer = wie bisher (zusatz_mehr.py)
     Feld("werkzeug", "Werkzeugkosten je Einheit [€]", "zahl", 0, 100000, stellen=3, breite=80),          # CALC-006
     Feld("lernkurve", "Lernkurve (ab Stück = Faktor; …)", breite=150),                                    # CALC-007
     Feld("staffel", "Preisstaffel (ab Menge im Angebot = Preis; …)", breite=170),                          # CALC-008
     Feld("fracht_fremd", "Fracht hin und zurück je Angebot [€]", "zahl", 0, 100000, stellen=2, breite=85),  # CALC-016
     Feld("tage_fremd", "Zusätzliche Lieferzeit [Arbeitstage]", "ganz", 0, 365, breite=75),
     Feld("sperr_ab_m", "Sperrgut ab Teillänge [m]", "zahl", 0, 100, stellen=2, breite=75),                 # CALC-019
     Feld("sperr_ab_kg", "Sperrgut ab Teilgewicht [kg]", "zahl", 0, 100000, stellen=1, breite=75),
     Feld("sperr_zuschlag", "Sperrgut-Zuschlag [%]", "zahl", 0, 1000, stellen=1, breite=70),
     Feld("folge", "Schlägt zusätzlich vor (; getrennt)", breite=160),                                      # CALC-024
     Feld("hinweis_mit", "Hinweis zusammen mit (Name = Text; …)", breite=200)),
    ("name",),
    "Auswahl für 'Zusatzarbeiten …' im Angebot. Abrechnung: €/kg (Teilegewicht), €/m² (Außenfläche = "
    "Umfang × Länge), €/m (Teilelänge), €/Stück, €/Angebot (einmal je Angebot, auf die Teile umgelegt), s/Stück "
    "(Zeit je Stück, wird zur Schneidzeit addiert, z. B. Gravur, die nicht im Teil ist), €/h (Zeit in Sekunden je "
    "Teil, im Angebot je Position eingetragen, × Stundensatz, z. B. Schweißen). Preis je Einheit = "
    "Festpreis + Zeitaufwand × Stundensatz + Material mit Materialzuschlag + weiterer Zuschlag. Mindestbetrag: "
    "liegt die Summe im Angebot darunter, wird auf den Mindestbetrag angehoben. Fremdleistung = ja: Zuschlag "
    "Fremdleistung, sonst Zuschlag Fertigung. Menge aus: leer = nach der Abrechnung, sonst z. B. Innen- + "
    "Außenfläche (Strahlen, Verzinken innen) oder Anzahl Bohrungen; Faktor: Menge × Faktor (z. B. 1,05 für "
    "Gehänge); Mindestbetrag je Teil: ein Teil kostet mindestens diesen Betrag. Abweichende Preise je Werkstoff, "
    "Profil oder Kunde und automatisches Zuordnen: Arbeitsgang-Regeln. Erkennungswörter (z. B. verzinkt; fvz): steht "
    "eines in Bezeichnung, Artikelnummer, STEP-Name, Anfrage-Mail oder Zeichnung, schlägt das Programm die "
    "Zusatzarbeit gelb vor (gerechnet erst nach Übernehmen). Formel (nur €/Stück): Preis je Teil aus Größen "
    "der Position, z. B. 2,50 + 0,004 * L; Größen L Länge, A/B Abmessung, W Wand, Q Querschnitt, U Umfang [mm], "
    "G Gewicht [kg], F Fläche [m²], N Bohrungen, I Innenkonturen, S Stückzahl, H Stundensatz, T Wert der "
    "Wertetabelle; Wertetabelle z. B. 1000 = 1,20; 3000 = 1,80 nach der Größe in 'Tabelle nach' (Vorgabe L). "
    "Rüstzeit je Los (min): einmal je Angebot, je Position oder je Abmessung (Rüstzeit je), mit dem Stundensatz "
    "der Zusatzarbeit, auf die Teile umgelegt, in jeder Staffel neu; Zeitart Personal oder Maschine teilt die "
    "Zusatzarbeiten im Preisaufbau auf. Gewinde, Senken, Flowdrill und Bohren rechnen nur € je Stück (ohne "
    "Rüstzeit).",
    pruefung=_pruefung_zusatz)

STUNDENSAETZE = Tabelle(
    "stundensaetze", "Stundensätze",
    (Feld("satz_id", "Stundensatz-ID", pflicht=True, breite=130),
     Feld("bezeichnung", "Bezeichnung", breite=180),
     Feld("satz", "Stundensatz [€/h]", "zahl", 0, 10000, stellen=2, pflicht=True, breite=90),
     Feld("bemerkung", "Bemerkung", breite=300)),
    ("satz_id",),
    "Stundensätze für die Arbeitsschritte. Der Satz 'Maschine' steht nicht hier: er ist immer der Stundensatz der "
    "im Angebot gewählten Maschine (Stammdaten Maschinen). Neue Angebote übernehmen die Sätze beim Anlegen; "
    "spätere Änderungen wirken nur auf neue Angebote (oder im Angebot nach 'Stundensätze aus Einstellungen').")

ARBEITSSCHRITTE = Tabelle(
    "arbeitsschritte", "Arbeitsschritte",
    (Feld("schritt", "Arbeitsschritt", pflicht=True, breite=170),
     Feld("satz", "Stundensatz", "auswahl", auswahl="stundensatz", pflicht=True, breite=130),
     Feld("art", "Art", "auswahl", auswahl="zeitart", pflicht=True, breite=75),
     Feld("parallel", "Parallel zur Maschine", "auswahl", auswahl="janein", breite=75),
     # Personalbesetzung je Schritt (Paket B mannloser Betrieb/Personal, Patrick 11.12.2026): Personen mit dem
     # Stundensatz des Schritts (leer = 1) und Helfer (leer = 0) mit 'Stundensatz Helfer' (leer = Satz des Schritts).
     # Die Zeit bleibt die verstrichene Zeit; Kosten = Zeit × (Personen × Satz + Helfer × Satz Helfer)
     Feld("personen", "Personen", "ganz", 1, 20, breite=70),
     Feld("helfer", "Helfer [Personen]", "ganz", 0, 20, breite=70),
     Feld("satz_helfer", "Stundensatz Helfer", "auswahl", auswahl="stundensatz", breite=120),
     Feld("ruestzeit", "Rüstzeit [min]", "zahl", 0, 100000, stellen=1, breite=70),
     Feld("ruest_bezug", "Rüstzeit je", "auswahl", auswahl="ruestbezug", breite=80),
     Feld("zeit", "Zeit je Einheit [s]", "zahl", 0, 100000, stellen=1, breite=75),
     Feld("bezug", "Einheit", "auswahl", auswahl="zeitbezug", breite=70),
     Feld("bemerkung", "Bemerkung", breite=330)),
    ("schritt",),
    "Zeitvorgaben je Arbeitsschritt. Gesamtzeit = Rüstzeit × Anzahl (je Angebot einmal, je Abmessung je Profil-ID) "
    "+ Zeit je Einheit × Menge (je Teil = Stückzahl, je Stange, je Position); Kosten = Gesamtzeit / 60 × "
    "Stundensatz, mit Zuschlag Fertigung in die Herstellkosten. Laser schneiden, Gewinde, Rüsten Maschine, "
    "Rüsten je Abmessung und Stangenwechsel rechnet das Programm selbst; bei ihnen zählen nur Stundensatz, Art "
    "und Parallel. Art Personal mit Parallel = ja läuft neben der Maschine und verlängert die Durchlaufzeit nicht (die "
    "Kosten zählen trotzdem). Personen (leer = 1) und Helfer (leer = 0): Kosten = Gesamtzeit / 60 × (Personen × "
    "Stundensatz + Helfer × Stundensatz Helfer), die Zeit bleibt die verstrichene Zeit (Personenminuten = Zeit × "
    "Personen und Helfer). Stundensatz Helfer leer = Stundensatz des Schritts.")

# Blech-Editor (Patrick 22.10.2026): nur Richtpreis für Blech- und Kantteile vom Blechlaser (Zukaufteil), eigene
# Werkstoffe und Schneiddaten, getrennt von den Rohrlaser-Daten
BLECH_WERKSTOFFE = Tabelle(
    "blech_werkstoffe", "Blech-Werkstoffe",
    (Feld("blech_werkstoff_id", "Blech-Werkstoff", pflicht=True, breite=140),
     Feld("kategorie", "Kategorie", "auswahl", auswahl="kategorie", pflicht=True, breite=90),
     Feld("bezeichnung", "Bezeichnung / Norm", breite=220),
     Feld("dichte", "Dichte [kg/dm³]", "zahl", 0.5, 25, stellen=2, pflicht=True),
     Feld("preis_kg", "Preis [€/kg]", "zahl", 0.01, 1000, stellen=2, pflicht=True),
     Feld("k_faktor", "K-Faktor", "zahl", 0.1, 0.5, stellen=2),
     Feld("bemerkung", "Bemerkung", breite=160)),
    ("blech_werkstoff_id",),
    "Werkstoffe nur für den Blech-Editor (Richtpreis für Blech- und Kantteile als Zukaufteil), getrennt von den "
    "Rohr-Werkstoffen. Preis je kg Tafelmaterial; die Kategorie wählt die Blechlaser-Richtwerte. K-Faktor = Lage der "
    "neutralen Faser (Anteil der Blechdicke von innen) für die Abwicklung von Kantteilen; leer = 0,33.")

# Dreh-/Frästeil-Richtpreis (Patrick 03.11.2026 „eigene Werkstofftabelle wie bei Blechteilen“): Stangenmaterial je
# Werkstoff mit Gruppe der Schnittwerte, Dichte, Preis und Zerspanbarkeit, getrennt von den Rohr-Werkstoffen
DF_GRUPPEN = ("Stahl", "Vergütungsstahl", "Edelstahl", "Aluminium", "Messing", "Kunststoff")
DREHFRAES_WERKSTOFFE = Tabelle(
    "drehfraes_werkstoffe", "Dreh-/Fräs-Werkstoffe",
    (Feld("drehfraes_werkstoff_id", "Dreh-/Fräs-Werkstoff", pflicht=True, breite=140),
     Feld("gruppe", "Werkstoffgruppe (Schnittwerte)", "auswahl", auswahl="dfgruppe", pflicht=True, breite=120),
     Feld("bezeichnung", "Bezeichnung / Norm", breite=220),
     Feld("dichte", "Dichte [kg/dm³]", "zahl", 0.5, 25, stellen=2, pflicht=True),
     Feld("preis_kg", "Stangenpreis [€/kg]", "zahl", 0.01, 1000, stellen=2, pflicht=True),
     Feld("zerspanbarkeit", "Zerspanbarkeit [%]", "zahl", 10, 400, stellen=0),
     Feld("bemerkung", "Bemerkung", breite=160)),
    ("drehfraes_werkstoff_id",),
    "Werkstoffe nur für den Richtpreis der Dreh- und Frästeile (Zukaufteile), getrennt von den Rohr- und "
    "Blech-Werkstoffen. Preis je kg Stangen- bzw. Flachmaterial; die Werkstoffgruppe wählt die Schnittwerte "
    "(Einstellungen → Dreh-/Frästeil-Richtpreis). Zerspanbarkeit in % der Gruppe (100 = wie die Gruppe, "
    "Automatenstahl 150, schwer zerspanbar 70; leer = 100) verändert die Schnittgeschwindigkeiten. Der Werkstoff "
    "eines Teils findet seine Zeile über den Namen (S235-10219 → S235JR, 1.4301, CW614N); sonst gilt die Gruppe "
    "nach Erkennungsbegriff.")

BLECHLASER = Tabelle(
    "blechlaser", "Blechlaser (Richtwerte)",
    (Feld("kategorie", "Kategorie", "auswahl", auswahl="kategorie", pflicht=True, breite=90),
     Feld("gas", "Schneidgas", "auswahl", auswahl="gas", pflicht=True, breite=70),
     Feld("dicke_bis", "Blechdicke bis [mm]", "zahl", 0.1, 100, stellen=1, pflicht=True),
     Feld("vorschub", "Vorschub Außenkontur [mm/min]", "zahl", 1, 200000, stellen=0, pflicht=True),
     Feld("vorschub_innen", "Vorschub Innenkonturen [mm/min]", "zahl", 1, 200000, stellen=0),
     Feld("einstechzeit", "Einstechzeit [s]", "zahl", 0, 60, stellen=1),
     Feld("vorschub_gravur", "Vorschub Gravur [mm/min]", "zahl", 1, 200000, stellen=0),
     Feld("bemerkung", "Bemerkung", breite=160)),
    ("kategorie", "gas", "dicke_bis"),
    "Schneiddaten eines Flachbettlasers nur für den Richtpreis im Blech-Editor; sie gehören nicht zu den Rohrlaser-"
    "Maschinen. Je Kategorie und Schneidgas gestaffelt nach Blechdicke: es gilt die Zeile mit der kleinsten "
    "'Blechdicke bis', die mindestens der Blechdicke entspricht; N₂, solange es dafür eine Zeile gibt, darüber O₂. "
    "Leerer Vorschub Innenkonturen = halber Vorschub Außenkontur. Vorschub Gravur gilt für Text-Gravuren (z. B. "
    "Artikelnummer); leer = die Gravur kostet keine Zeit, der Blech-Editor zeigt einen Hinweis. Vorbelegt sind Richtwerte eines Faserlasers mit "
    "etwa 6 kW, bitte an den eigenen Blechlaser bzw. Lieferanten anpassen.")

# K-Faktoren der Abwicklung je Kategorie, Blechdicke und Innenradius ÷ Dicke (Plan S4, Patrick 23.10.2026 „2a“)
BLECH_KFAKTOREN = Tabelle(
    "blech_kfaktoren", "K-Faktoren (Abwicklung)",
    (Feld("kategorie", "Kategorie", "auswahl", auswahl="kategorie", pflicht=True, breite=90),
     Feld("dicke_bis", "Blechdicke bis [mm]", "zahl", 0.1, 100, stellen=1, pflicht=True),
     Feld("ri_s_bis", "Innenradius ÷ Dicke bis", "zahl", 0.01, 1000, stellen=2, pflicht=True),
     Feld("k_faktor", "K-Faktor", "zahl", 0.1, 0.5, stellen=3, pflicht=True),
     Feld("bemerkung", "Bemerkung", breite=200)),
    ("kategorie", "dicke_bis", "ri_s_bis"),
    "K-Faktor = Lage der neutralen Faser (Anteil der Blechdicke von innen) für die Abwicklung von Kantteilen im "
    "Blech-Editor, je Biegung nachgeschlagen: Zeile der Kategorie mit der kleinsten 'Blechdicke bis' ≥ Dicke, darin "
    "die kleinste 'Innenradius ÷ Dicke bis' ≥ Innenradius ÷ Dicke (größer als alle: die größte). Ohne passende Zeile "
    "gilt der K-Faktor des Blech-Werkstoffs. Vorbelegt sind Beispielwerte nach DIN 6935, bitte an die eigene "
    "Abkantpresse bzw. den Lieferanten anpassen. Einstellung 'Abwicklung: K-Faktor aus' = je Werkstoff schaltet "
    "die Tabelle ab.")

# Fertigungsprüfung (dfm.py, Plan S5): Regel, aktiv, Grenzwert, Stufe; Vorgaben und Beispielzeilen in dfm.REGELN
PRUEFREGELN = Tabelle(
    "pruefregeln", "Prüfregeln (Fertigung)",
    (Feld("regel", "Regel", "auswahl", auswahl="pruefregel", pflicht=True, breite=190),
     Feld("aktiv", "Aktiv", "auswahl", auswahl="janein", breite=60),
     Feld("grenzwert", "Grenzwert [× Wand bzw. Dicke]", "zahl", 0, 100, stellen=2, breite=95),
     Feld("stufe", "Stufe", "auswahl", auswahl="pruefstufe", breite=90),
     Feld("bemerkung", "Bemerkung", breite=360)),
    ("regel",),
    "Fertigungsprüfung für Rohr- und Blechteile: jede Regel einzeln an- oder abschaltbar, mit Grenzwert und Stufe "
    "(HINWEIS, WARNUNG oder FEHLER), die im Status der Position erscheint. Bohrung zu klein, Steg zu schmal und "
    "Kontur zu nah am Rand rechnen mit Grenzwert × Wandstärke bzw. Blechdicke; Teil zu kurz mit 'Kürzestes Teil' "
    "der Maschine; Kantbarkeit mit den Faktoren unter Einstellungen. Fehlt eine Regel, gilt ihre Vorgabe; leerer "
    "Grenzwert = Vorgabe. Alle Vorgaben sind Startwerte, bitte an die eigene Fertigung anpassen.")

# Schweißbaugruppen (Patrick 23.10.2026, Plan 3a/4a): Schweißzeit je Nahtgruppe aus Lichtbogenzeit je m Naht
# (Verfahren × Nahtart × a-Maß bzw. Blechdicke) × Faktoren, geteilt durch den Lichtbogenzeitfaktor des Verfahrens,
# dazu Heftpunkte. Neue Dateien bekommen die Tabellen leer; 'Richtwerte laden' (baugruppe.richtwerte) trägt
# hergeleitete Richtwerte mit Status 'Richtwert' ein, die die Kalkulation als HINWEIS kennzeichnet.
NAHTARTEN = ("Kehlnaht", "Stumpfnaht", "Ecknaht")
SCHWEISS_FAKTORARTEN = ("Schweißlage", "Zugänglichkeit", "Qualität", "Werkstoff")    # Werkstoff: Plan 28.10.2026
KENNWERT_STATUS = ("Richtwert", "geprüft")

SCHWEISSVERFAHREN = Tabelle(
    "schweissverfahren", "Schweißverfahren",
    (Feld("verfahren", "Verfahren", pflicht=True, breite=110),
     Feld("bezeichnung", "Bezeichnung", breite=220),
     Feld("satz_id", "Stundensatz-ID", "auswahl", auswahl="zusatzsatz", pflicht=True, breite=110),
     Feld("lichtbogen", "Lichtbogenzeitfaktor [%]", "zahl", 1, 100, stellen=0, pflicht=True, breite=95),
     Feld("heft_s", "Zeit je Heftpunkt [s]", "zahl", 0, 600, stellen=1, breite=80),
     Feld("aktiv", "Aktiv", "auswahl", auswahl="janein", breite=60),
     Feld("status", "Status", "auswahl", auswahl="kennwertstatus", breite=85),
     Feld("bemerkung", "Bemerkung", breite=260),
     # Verbrauch (P5, Schema 50): leer = Schweißzusatz und Gas stecken im Stundensatz
     Feld("dichte", "Dichte Schweißzusatz [kg/dm³]", "zahl", 0.5, 25, stellen=2, breite=90),
     Feld("draht_eur_kg", "Preis Schweißzusatz [€/kg]", "zahl", 0, 1000, stellen=2, breite=90),
     Feld("gas_l_min", "Schutzgas [l/min]", "zahl", 0, 100, stellen=1, breite=80),
     Feld("gas_eur_l", "Preis Schutzgas [€/l]", "zahl", 0, 100, stellen=4, breite=80)),
    ("verfahren",),
    "Schweißverfahren der Baugruppen-Kalkulation (MAG, MIG, WIG, E-Hand, Heften, Roboter … frei erweiterbar). "
    "Lichtbogenzeitfaktor = Anteil der Lichtbogenzeit an der Schweißarbeitszeit: Arbeitszeit = Lichtbogenzeit ÷ "
    "Faktor (Nebenzeiten wie Brenner ansetzen, Schlacke entfernen, Drahtwechsel). Heftpunkte rechnen mit der Zeit "
    "je Heftpunkt. Kosten = Zeit × Stundensatz. Status 'Richtwert' = noch nicht an der eigenen Fertigung geprüft. "
    "Schweißzusatz und Schutzgas (optional): Draht = Nahtquerschnitt × Nahtlänge × Dichte, Gas = Lichtbogenzeit × "
    "l/min, jeweils × Preis; leer = steckt im Stundensatz. Fehlt nur ein Teil der Werte, zählt er 0 € mit Hinweis.")

SCHWEISS_KENNWERTE = Tabelle(
    "schweiss_kennwerte", "Schweiß-Kennwerte",
    (Feld("verfahren", "Verfahren", "auswahl", auswahl="schweissverfahren", pflicht=True, breite=100),
     Feld("nahtart", "Nahtart", "auswahl", auswahl="nahtart", pflicht=True, breite=100),
     Feld("mass_bis", "a-Maß bzw. Blechdicke bis [mm]", "zahl", 0.5, 100, stellen=1, pflicht=True, breite=95),
     Feld("min_m", "Lichtbogenzeit [min je m Naht]", "zahl", 0.01, 1000, stellen=2, pflicht=True, breite=100),
     Feld("status", "Status", "auswahl", auswahl="kennwertstatus", breite=85),
     Feld("bemerkung", "Herkunft / Bemerkung", breite=300)),
    ("verfahren", "nahtart", "mass_bis"),
    "Lichtbogenzeit je m Naht (eine Lage bzw. alle Lagen zusammen) nach Verfahren, Nahtart und Nahtgröße: Kehlnaht "
    "nach a-Maß, Stumpf- und Ecknaht nach Blechdicke. Es gilt die Zeile mit dem kleinsten 'bis', das mindestens der "
    "Nahtgröße entspricht; größer als alle Zeilen = kein Kennwert (Warnung, Zeit von Hand eintragen). Beidseitige "
    "Nähte zählen doppelt.")

SCHWEISS_FAKTOREN = Tabelle(
    "schweiss_faktoren", "Schweiß-Faktoren",
    (Feld("art", "Art", "auswahl", auswahl="schweissfaktorart", pflicht=True, breite=110),
     Feld("wert", "Ausprägung", pflicht=True, breite=200),
     Feld("faktor", "Faktor auf die Lichtbogenzeit", "zahl", 0.1, 10, stellen=2, pflicht=True, breite=100),
     Feld("status", "Status", "auswahl", auswahl="kennwertstatus", breite=85),
     Feld("bemerkung", "Bemerkung", breite=260)),
    ("art", "wert"),
    "Zuschläge auf die Lichtbogenzeit je Nahtgruppe: Schweißlage (PA Wannenlage … PE Überkopf), Zugänglichkeit, "
    "Qualitätsanforderung und Werkstoff (Kategorie der Teile: Stahl, Edelstahl, Aluminium, Buntmetall). Leer bzw. "
    "nicht gefunden = Faktor 1.")

# Vorkalkulation der Schweißbaugruppe (Plan Vorkalkulation, Patrick 24.10.2026 „alles a außer 8b“, vorkalk.py):
# Regelwerte für Rüsten, Positionieren je Positionierhilfe, Heften, Wenden und Nacharbeit; neue Dateien leer,
# 'Richtwerte laden' trägt Richtwerte mit Status 'Richtwert' ein
SCHWEISSREGEL_ARTEN = ("Rüsten", "Positionieren", "Heften", "Heftabstand", "Wenden", "Nacharbeit",
                       "Nachbehandlung", "Richten", "Prüfen",         # Plan 28.10.2026, Schritt 2
                       "Heftzeit", "Mehrlagig",                       # Plan 28.10.2026, Schritt 5
                       "Stichnaht",                                   # Patrick 03.11.2026
                       "Ansatz", "Schweißlage", "Nahtvorbereitung",   # Plan 10.11.2026 (G1, G2, G4)
                       "Vorwärmen", "Prüfumfang", "Vorrichtung")      # Plan Teil 2, 13.11.2026 (G5, G6, G7)
POSITIONIERHILFEN = ("Steckverbindung", "Vorrichtung", "Gravur", "frei")      # beste zuerst
NACHARBEIT_STUFEN = ("keine", "Spritzer entfernen", "Naht verschleifen", "bündig planschleifen")

SCHWEISS_REGELN = Tabelle(
    "schweiss_regeln", "Schweiß-Vorkalkulation",
    (Feld("art", "Art", "auswahl", auswahl="schweissregelart", pflicht=True, breite=100),
     Feld("wert", "Ausprägung", pflicht=True, breite=190),
     Feld("bis", "bis Wanddicke [mm] bzw. Gewicht [kg]", "zahl", 0, 100000, stellen=1, breite=95),
     Feld("zahl", "Wert", "zahl", 0, 100000, stellen=2, pflicht=True, breite=80),
     Feld("einheit", "Einheit", breite=90),
     Feld("status", "Status", "auswahl", auswahl="kennwertstatus", breite=85),
     Feld("bemerkung", "Bemerkung", breite=260)),
    ("art", "wert"),
    "Regeln der Vorkalkulation im Baugruppen-Editor (Knopf 'Vorkalkulation rechnen'): Rüsten einmalig je Auftrag = "
    "Grundrüstzeit + Zeit je Teilenummer (+ Vorrichtung); Positionieren je Baugruppe = Teile × Zeit je Teil nach "
    "Positionierhilfe (Steckverbindung, Vorrichtung, Gravur, frei; das schwerste Teil jeder Unterbaugruppe als "
    "Basisteil) × Faktor nach Stückgewicht ('Faktor bis … kg'); Stichnaht: Länge je Stich (Ansätze); "
    "Heftpunkte je Naht = größer von Mindestzahl und aufrunden(Nahtlänge ÷ Heftabstand) + 1 für die Enden (nach "
    "kleinerer Wanddicke, gesteckt bzw. Edelstahl/Aluminium × Faktor; rundum ohne + 1, mindestens Umfang ÷ Umfang je "
    "Heftpunkt); Heftzeit × Faktor nach Wanddicke; Mehrlagig: Nähte über 'a je Lage' mit Zeit je Zusatzlage; Wenden = Anzahl × Zeit × Faktor nach Gewicht; Nacharbeit in min je m Naht je Stufe; Beizen bei "
    "Edelstahl, Richten (viel Naht je kg bei dünner Wand) und Sichtprüfung in min je m Naht; Ansatz: Zeit je Naht "
    "und Seite (Brenner ansetzen, Endkrater); Schweißlage aus dem STEP (Rundnaht bis zu diesem Gewicht wird gedreht "
    "= PA, sonst steigend PF); Nahtvorbereitung: Fase an Stumpf- und Ecknähten ab Dicke in min je m Naht; Vorwärmen: "
    "Stahlnähte ab Wanddicke in min je m Naht; Prüfumfang: Oberflächenrissprüfung in % der Nahtlänge je Qualität, "
    "als eigene Zeit oder (Wert > 0) als Fremdleistung in € je m; Vorrichtung – Bauzeit: Vergleich, ab welcher "
    "Stückzahl sich eine Vorrichtung rechnet (nur Hinweis); Vorrichtung – Grundbetrag, Betrag je Teil, Größe klein/"
    "mittel bis, Faktor mittel/groß/enge Toleranz: Vorschlag für den Einmalbetrag einer Vorrichtung (Übernehmen im "
    "Editor der Schweißbaugruppe). Das "
    "Ergebnis sind "
    "Vorschläge, die man im Editor bestätigt oder überschreibt. Status 'Richtwert' = noch nicht geprüft.")

# STEP-Import je Kunde (importprofil.py): wie Artikelnummern entstehen, Normteile, Vorgaben des Prüfdialogs
BENENNUNGEN = ("Bauteilname", "Dateiname", "Dateiname + Bauteilname")
ABWICKLUNGSKERN = ("aus", "vergleich", "an")      # step_messung/step_abwicklungskern.MODI
STEP_ENDEN = ("datei", "geometrie")      # step_messung/step_geometrie.ENDE_A_MODI (Auftrag STEP-Enden 29.11.2026)
DARSTELLUNG_3D = ("Automatisch", "Software", "OpenGL")       # wie ansicht3d.RENDERER
ABWICKLUNG_K = ("K-Faktor-Tabelle", "je Werkstoff")            # wie blech.ABWICKLUNG_K
MATERIAL_AUS = ("Tafelausnutzung", "pauschaler Verschnitt")    # wie blech.MATERIAL_AUS
IMPORTPROFILE = Tabelle(
    "importprofile", "Importprofile (STEP)",
    (Feld("kundennr", "Kunde", "auswahl", auswahl="kunde", pflicht=True, breite=110),
     Feld("benennung", "Artikel aus", "auswahl", auswahl="benennung", breite=170),
     Feld("muster", "Artikelnummer im Namen (Muster)", breite=170),
     Feld("normteile", "Normteile zusätzlich (Begriffe mit ; getrennt)", breite=200),
     Feld("werkstoff_id", "Werkstoff Rohre/Profile", "auswahl", auswahl="werkstoff", breite=120),
     Feld("flach_als", "Flache Teile als", "auswahl", auswahl="flachals", breite=150),
     Feld("anbau_weglassen", "Anbauteile nicht übernehmen", "auswahl", auswahl="janein", breite=90),
     # Plan Angebotsablauf V4: Zusatzarbeiten für alle Teile dieses Kunden (Namen mit ; getrennt, z. B. Feuerverzinken)
     Feld("zusatz", "Zusatzarbeiten für alle Teile (mit ; getrennt)", breite=180),
     Feld("bemerkung", "Bemerkung", breite=160)),
    ("kundennr",),
    "Vorgaben für den STEP-Import je Kunde; sie gelten in Angeboten dieses Kunden, leere Felder wie in den "
    "Einstellungen. Artikel aus: Bauteilname (Name in der Konstruktion, ohne Namen wie bisher der Dateiname), "
    "Dateiname oder beides. Artikelnummer im Namen: regulärer Ausdruck, sein erster Klammerausdruck (sonst der ganze "
    "Treffer) wird die Artikelnummer und der ganze Name die Bezeichnung, z. B. ^(\\d+) für führende Ziffern. "
    "Normteile zusätzlich: Begriffe zu denen aus der Einstellung, Teile mit diesen Wörtern im Namen sind im "
    "Prüfdialog abgewählt.")

# Regeln für Arbeitsgang-Vorschläge (Wettbewerbsvergleich P1-4, arbeitsgaenge.py): Bedingungen aus Profil, Werkstoff,
# Oberfläche, Kunde, Stichwort und Merkmal der Position schlagen eine Zusatzarbeit vor; gerechnet wird sie erst, wenn
# sie im Angebot angenommen ist (dann steht sie mit Preisstand in den Zusatzarbeiten der Position)
REGEL_MERKMALE = ("immer", "Gewinde", "Bohrungen", "Innenkonturen", "Schräges Ende", "Zukaufteil",
                  "Schweißbaugruppe", "Rohr/Profil", "Blech")
REGEL_MENGEN = ("automatisch", "Innen- + Außenfläche", "Anzahl Gewinde", "Anzahl Bohrungen", "Anzahl Innenkonturen",
                "Schnittlänge [m]", "Kantenlänge außen [m]")       # CALC-011: Entgraten/Trovalisieren je m
# Plan Abrechnungsregeln 28.10.2026: Zuordnung der Regel (leer = Vorschlag wie bisher), siehe zusatz_regeln.py
REGEL_ZUORDNUNGEN = ("Vorschlag", "automatisch", "nur Preis")
AUFPREIS_BASEN = ("€/m", "€/kg", "€/m²")
ARBEITSGANG_REGELN = Tabelle(
    "arbeitsgang_regeln", "Arbeitsgang-Regeln",
    (Feld("name", "Regel", pflicht=True, breite=150),
     Feld("zusatzarbeit", "Zusatzarbeit", pflicht=True, breite=150),
     Feld("zuordnung", "Zuordnung", "auswahl", auswahl="regelzuordnung", breite=95),
     Feld("merkmal", "Wenn Merkmal", "auswahl", auswahl="regelmerkmal", breite=110),
     Feld("stichwort", "Stichwörter in Bezeichnung/Artikel (; getrennt)", breite=170),
     Feld("profilform", "Profilform", "auswahl", auswahl="profilform", breite=100),
     Feld("kategorie", "Werkstoff-Kategorie", "auswahl", auswahl="kategorie", breite=100),
     Feld("werkstoff_id", "Werkstoff-ID", "auswahl", auswahl="werkstoff", breite=110),
     Feld("oberflaeche", "Oberfläche", "auswahl", auswahl="oberflaeche", breite=90),
     Feld("kundennr", "Kunde", "auswahl", auswahl="kunde", breite=100),
     Feld("min_stueck", "ab Stückzahl", "ganz", 0, 1000000, breite=70),
     Feld("menge_art", "Menge je Teil", "auswahl", auswahl="regelmenge", breite=120),
     Feld("aktiv", "Aktiv", "auswahl", auswahl="janein", breite=60),
     Feld("bemerkung", "Bemerkung", breite=200),
     # Plan Abrechnungsregeln 28.10.2026 (leer = wie die Zusatzarbeit): Abmessung, Preis, Faktor, Mindest je Teil
     Feld("a_von", "Abmessung von [mm]", "zahl", 0, 100000, stellen=1, breite=75),
     Feld("a_bis", "Abmessung bis [mm]", "zahl", 0, 100000, stellen=1, breite=75),
     Feld("art", "Abrechnung (leer = wie Zusatzarbeit)", "auswahl", auswahl="zusatzart", breite=90),
     Feld("preis", "Preis je Einheit [€] (leer = wie Zusatzarbeit)", "zahl", 0, 100000, stellen=2, breite=95),
     Feld("faktor", "Faktor Menge", "zahl", 0.01, 100, stellen=3, breite=70),
     Feld("mindest_teil", "Mindestbetrag je Teil [€]", "zahl", 0, 100000, stellen=2, breite=90),
     # Plan Kalkulation 11.11.2026 A2 (Schema 81, leer = wie die Zusatzarbeit): z. B. Verzinkerei mind. 80 € je Auftrag
     Feld("mindest", "Mindestbetrag je Angebot [€] (leer = wie Zusatzarbeit)", "zahl", 0, 100000, stellen=2,
          breite=95),
     # GEO-009 Merkmal-Regeln (Roadmap Phase 2, Schema 86, leer = egal): Bohrungen nur in einem Ø-Bereich (dann zählt
     # „Anzahl Bohrungen“ nur diese) und Wandstärke des Profils
     Feld("bohr_von", "Bohrung Ø von [mm]", "zahl", 0, 1000, stellen=2, breite=70),
     Feld("bohr_bis", "Bohrung Ø bis [mm]", "zahl", 0, 1000, stellen=2, breite=70),
     Feld("wand_von", "Wand von [mm]", "zahl", 0, 1000, stellen=2, breite=70),
     Feld("wand_bis", "Wand bis [mm]", "zahl", 0, 1000, stellen=2, breite=70)),
    ("name",),
    "Regeln für „Arbeitsgänge vorschlagen …“ im Angebot: Trifft eine Position alle ausgefüllten Bedingungen "
    "(leer = egal; Stichwörter: eines genügt, Groß-/Kleinschreibung egal), schlägt das Programm die Zusatzarbeit vor. "
    "Ein Vorschlag kostet nichts, bis er im Angebot angenommen ist; dann steht er mit Preisstand und Herkunft "
    "„Regel: …“ in den Zusatzarbeiten der Position. Abgelehnte Vorschläge merkt sich die Position. Menge je Teil: "
    "automatisch = wie in den Zusatzarbeiten (kg, m², m bzw. 1 Stück), sonst Innen- + Außenfläche oder die Anzahl "
    "Gewinde, Bohrungen oder Innenkonturen des Teils. Zuordnung: Vorschlag (leer, wie bisher), automatisch (die "
    "Zusatzarbeit gilt ohne Klick, gelb markiert „automatisch“, abwählbar in „Arbeitsgänge vorschlagen …“) oder "
    "nur Preis (ordnet nichts zu). Abrechnung, Preis je Einheit, Faktor und Mindestbetrag je Teil gelten für die "
    "Zusatzarbeit an jeder passenden Position, gleich wie sie dorthin kam (leer = wie die Zusatzarbeit); "
    "Abmessung = größtes Außenmaß des Profils (Ø, Höhe oder Breite). Passen mehrere Regeln, gewinnt die genaueste "
    "(meiste Bedingungen), bei Gleichstand die obere. Beispiel: Strahlen Stahl 0,35 €/kg, Edelstahl 0,55 €/kg. "
    "Gewinde, Senken, Flowdrill und Bohren rechnen immer € je Stück. Bohrung Ø von/bis: die Regel gilt nur, wenn "
    "das Teil Bohrungen in diesem Bereich hat, und „Anzahl Bohrungen“ zählt nur diese (z. B. Ø 8,4–8,6 → Senken "
    "M8). Wand von/bis: Wandstärke des Profils. „Alle Merkmal-Regeln …“ zeigt alle Regeln des Programms auf einen "
    "Blick.",
    pruefung=_pruefung_regel)


# Plan Arbeitsabläufe W2 (Freigabe F3b): Vorgaben je Kunde für den Angebotskopf, getrennt von den Importprofilen;
# angewandt von kundenvorgabe.py beim Anlegen eines Angebots und beim Wählen des Kunden
KUNDENVORGABEN = Tabelle(
    "kundenvorgaben", "Kundenvorgaben",
    (Feld("kundennr", "Kunde", "auswahl", auswahl="kunde", pflicht=True, breite=110),
     Feld("maschine", "Maschine", "auswahl", auswahl="maschine", breite=110),
     Feld("stange", "Stangenlänge [mm]", "ganz", 500, 20000, breite=85),
     Feld("gewinn", "Gewinn [%]", "zahl", 0, 500, stellen=1, breite=70),
     # Roadmap Phase 1 (13.11.2026, Schema 85): MAT-011 Gewinn auf Material, MAT-016 Werkszeugnis 3.1, CALC-025
     # Artikelnummer gravieren (Schrifthöhe; leer/0 = nein); leer = Einstellungen bzw. wie bisher
     Feld("gewinn_material", "Gewinn auf Material [%]", "zahl", 0, 500, stellen=1, breite=80),
     Feld("zeugnis_31", "Werkszeugnis 3.1", "auswahl", auswahl="janein", breite=80),
     Feld("englisch", "Angebote auf Englisch", "auswahl", auswahl="janein", breite=80),      # OFFER-015, leer = deutsch
     Feld("gravur_artikel", "Artikelnr. gravieren, Schrifthöhe [mm]", "zahl", 0, 200, stellen=1, breite=95),
     Feld("lieferzeit_art", "Lieferzeit als", "auswahl", auswahl="lieferzeitart", breite=110),
     Feld("lieferzeit_wert", "Lieferzeit", breite=80),
     Feld("lieferzeit_zusatz", "Lieferbedingungen (Freitext)", breite=170),
     Feld("material_vorgabe", "Material neuer Positionen", "auswahl", auswahl="materialherkunft", breite=120),
     Feld("staffeln", "Standard-Staffeln (Faktoren, 0 = keine)", breite=120),
     # Kundenkonditionen (Vorschlag G7, 02.11.2026)
     Feld("rabatt", "Rabatt [%]", "zahl", 0, 50, stellen=1, breite=70),
     # OFFER-013 (Roadmap Phase 2, 13.11.2026): Vorschlag im Angebots-Check, leer = aus
     Feld("rabatt_staffel", "Rabattstaffel (ab Jahresumsatz € = %; …)", breite=170),
     Feld("frachtfrei_ab", "Frachtfrei ab Warenwert [€ netto]", "zahl", 0, 10000000, stellen=2, breite=95),
     Feld("mindestwert", "Mindestauftragswert [€ netto]", "zahl", 0, 10000000, stellen=2, breite=95),
     # Anfrage-Ampel (Automationen 03.11.2026, Vorschlag 4): leer = Einstellung anfrage_frist
     Feld("antwort_frist", "Anfrage beantworten in [Arbeitstagen]", "ganz", 0, 60, breite=95),
     Feld("bemerkung", "Bemerkung", breite=160)),
    ("kundennr",),
    "Vorgaben je Kunde für neue Angebote: Wählen Sie im Angebot den Kunden, übernimmt das Programm Maschine, "
    "Stangenlänge, Gewinn, Gewinn auf Material, Werkszeugnis 3.1, Lieferzeit, Material, Standard-Staffeln, Rabatt, "
    "Frachtfrei ab und Mindestauftragswert von hier. Artikelnr. gravieren: Schrifthöhe, mit der das Programm die "
    "Artikelnummer auf alle Rohr- und Blechteile des Kunden graviert (nach dem STEP-Import und über den "
    "Angebots-Check). Ein Feld im Angebot wird nur "
    "ersetzt, solange es noch die Vorgabe aus den Einstellungen (oder des vorher gewählten Kunden) hat. Leere "
    "Felder = Einstellungen.")

# Baugruppen-Vorlagen (Verbesserung P1): Struktur, Nahtgruppen und Arbeitsgänge einer Schweißbaugruppe ohne
# Einzelteile (JSON in 'daten', baugruppe.vorlage_aus). Gepflegt im Editor der Baugruppe, nicht als Stammdaten-Reiter;
# mit den übrigen Stammdaten zwischen Arbeitsplätzen geteilt.
BAUGRUPPEN_VORLAGEN = Tabelle(
    "baugruppen_vorlagen", "Baugruppen-Vorlagen",
    (Feld("name", "Vorlage", pflicht=True, breite=200),
     Feld("inhalt", "Inhalt", breite=260),
     Feld("daten", "Daten", breite=100),
     Feld("angelegt", "Angelegt", breite=130),
     Feld("bemerkung", "Bemerkung", breite=200)),
    ("name",),
    "Vorlagen für Schweißbaugruppen: im Editor der Baugruppe speichern und in neue Baugruppen einsetzen.")


# Kontur-Vorlagen (Plan 3D-Editor E1, Schritt 3E-6): Konturzeilen als JSON in 'konturen' (konturvorlagen.py). Gepflegt
# im Teile-Editor, nicht als Stammdaten-Reiter; mit den übrigen Stammdaten zwischen Arbeitsplätzen geteilt.
KONTUR_VORLAGEN = Tabelle(
    "kontur_vorlagen", "Kontur-Vorlagen",
    (Feld("name", "Vorlage", pflicht=True, breite=200),
     Feld("art", "Rohr/Blech", breite=70),
     Feld("kunde", "Nur für Kunde", breite=110),
     Feld("profilform", "Profilform", breite=110),
     Feld("inhalt", "Inhalt", breite=260),
     Feld("konturen", "Konturen", breite=100),
     Feld("angelegt", "Angelegt", breite=130),
     Feld("bemerkung", "Bemerkung", breite=200)),
    ("name", "art", "kunde"),
    "Kontur-Vorlagen (z. B. Bohrbild, Steckverbindung): im Teile-Editor speichern und in andere Teile einsetzen.")

# Verpackung (Vorschlag G2, 02.11.2026): Packmittel mit Preis; die Kalkulation nimmt das billigste passende
# (längstes Teil ≤ max. Länge, Anzahl = Gewicht ÷ max. Gewicht), preisschicht.py
VERPACKUNG = Tabelle(
    "verpackung", "Verpackung",
    (Feld("name", "Packmittel", pflicht=True, breite=170),
     Feld("preis", "Preis je Stück [€]", "zahl", 0, 100000, stellen=2, breite=85),
     Feld("max_kg", "Max. Gewicht [kg]", "zahl", 0, 100000, stellen=1, breite=85),
     Feld("max_laenge", "Max. Teillänge [mm]", "zahl", 0, 100000, stellen=0, breite=85),
     # CALC-026 (Roadmap Phase 2, 13.11.2026): Bündeln, Umreifen, Kantenschutz je Packmittel; leer = wie bisher
     Feld("zeit_bund", "Bündeln/Umreifen je Stück [min]", "zahl", 0, 1440, stellen=1, breite=85),
     Feld("material_bund", "Umreifung/Kantenschutz je Stück [€]", "zahl", 0, 10000, stellen=2, breite=85),
     Feld("aktiv", "Aktiv", "auswahl", auswahl="janein", breite=60),
     Feld("bemerkung", "Bemerkung", breite=160)),
    ("name",),
    "Packmittel für die Kostenart Verpackung im Angebot (z. B. Europalette, Einwegpalette, Karton S/M/L). Das "
    "Programm nimmt je Angebot das billigste Packmittel, in das das längste Teil passt; Anzahl = Gewicht ÷ max. "
    "Gewicht. Je Stück zusätzlich Bündeln/Umreifen (Zeit × Stundensatz „Verpackung“) und Material. Leere Tabelle = "
    "keine Verpackungskosten. Im Angebot abschaltbar (Verpackung berechnen = nein).")

# Qualitätsstufen (Plan X1–X8, X4, Patrick 12.11.2026; Schema 84, qualitaet.py): Qualitätskosten aus dem Prüfplan,
# leer ausgeliefert (Patrick legt die Stufen an); Position ohne Stufe = keine Qualitätskosten
PRUEFANTEILE = ("alle Teile", "jedes n-te Teil", "erste n Teile")


def _pruefung_qualitaet(z, k):
    from .qualitaet import pruefung
    return pruefung(z, k)


QUALITAETSSTUFEN = Tabelle(
    "qualitaetsstufen", "Qualitätsstufen",
    (Feld("name", "Qualitätsstufe", pflicht=True, breite=150),
     Feld("aktiv", "Aktiv", "auswahl", auswahl="janein", breite=60),
     Feld("zeit_merkmal", "Messzeit je Merkmal [s]", "zahl", 0, 3600, stellen=1, breite=85),
     Feld("pruefanteil", "Prüfanteil", "auswahl", auswahl="pruefanteil", breite=110),
     Feld("pruef_n", "n (jedes n-te bzw. erste n)", "ganz", 1, 100000, breite=80),
     Feld("erstmuster", "Erstmusterprüfung je Los [min]", "zahl", 0, 10000, stellen=1, breite=95),
     Feld("protokoll", "Messprotokoll je Los [min]", "zahl", 0, 10000, stellen=1, breite=90),
     Feld("satz_id", "Stundensatz-ID QS", "auswahl", auswahl="zusatzsatz", breite=110),
     Feld("satz", "Stundensatz eigener [€/h]", "zahl", 0, 10000, stellen=2, breite=80),
     Feld("bemerkung", "Bemerkung", breite=220)),
    ("name",),
    "Qualitätskosten je Position aus dem Prüfplan: Q = (Merkmale × Messzeit je Merkmal × geprüfte Teile + 60 × "
    "(Erstmusterprüfung + Messprotokoll)) / 3600 × Stundensatz QS. Merkmale = Zeilen des Prüfplans der Position "
    "(Länge, Gehrungen, je Kontur Maß, Lage und Teilung). Geprüfte Teile: alle, jedes n-te (Stückzahl ÷ n "
    "aufgerundet) oder die ersten n. Erstmuster und Protokoll einmal je Los (Position, in jeder Staffel neu). Die "
    "Position wählt die Stufe in der Spalte Qualitätsstufe; leer = keine Qualitätskosten. Neue Kostenart Qualität im "
    "Preisaufbau, mit Zuschlag Fertigung und Gewinn. Kein Prozentaufschlag. Der Messzyklus an der Maschine bleibt "
    "Maschinenzeit; hier zählt die Messung von Hand. Steht an der Position die Zusatzarbeit Erstmusterprüfung, "
    "zählt die Erstmusterzeit der Stufe nicht (keine Doppelzählung).",
    pruefung=_pruefung_qualitaet)

# Angebotsregeln (Vorschläge 11.11.2026 V4, Schema 82; angebotsregeln.py): eigene Wenn-Dann-Regeln im Angebots-Check
ANGEBOTSREGEL_WIRKUNGEN = ("Hinweis", "Warnung", "Rückfrage", "Zuschlag", "Nicht anbieten")
ANGEBOTSREGELN = Tabelle(
    "angebotsregeln", "Angebotsregeln",
    (Feld("name", "Regel", pflicht=True, breite=170),
     Feld("aktiv", "Aktiv", "auswahl", auswahl="janein", breite=60),
     Feld("kundennr", "Kunde", "auswahl", auswahl="kunde", breite=100),
     Feld("kategorie", "Werkstoff-Kategorie", "auswahl", auswahl="kategorie", breite=100),
     Feld("werkstoff_id", "Werkstoff-ID", "auswahl", auswahl="werkstoff", breite=110),
     Feld("profilform", "Profilform", "auswahl", auswahl="profilform", breite=100),
     Feld("wand_von", "Wand von [mm]", "zahl", 0, 1000, stellen=2, breite=70),
     Feld("wand_bis", "Wand bis [mm]", "zahl", 0, 1000, stellen=2, breite=70),
     Feld("laenge_von", "Teilelänge von [mm]", "zahl", 0, 100000, stellen=1, breite=80),
     Feld("laenge_bis", "Teilelänge bis [mm]", "zahl", 0, 100000, stellen=1, breite=80),
     Feld("stueck_von", "Stückzahl von", "ganz", 0, 100000000, breite=70),
     Feld("stueck_bis", "Stückzahl bis", "ganz", 0, 100000000, breite=70),
     Feld("konturen_ab", "Innenkonturen ab [Stk]", "ganz", 0, 100000, breite=70),
     Feld("merkmal", "Merkmal", "auswahl", auswahl="regelmerkmal", breite=110),
     Feld("zusatzarbeit", "Zusatzarbeit an der Position", breite=140),
     Feld("wirkung", "Dann", "auswahl", auswahl="angebotswirkung", pflicht=True, breite=100),
     Feld("zuschlag", "Zuschlag [%] (nur „Zuschlag“)", "zahl", 0, 500, stellen=1, breite=80),
     Feld("text", "Text im Angebots-Check / in der Rückfrage", breite=280),
     Feld("bemerkung", "Bemerkung", breite=160)),
    ("name",),
    "Eigene Wenn-Dann-Regeln für den Angebots-Check: Trifft eine Position ALLE ausgefüllten Bedingungen (leer = "
    "egal), wirkt die Regel. Dann: Hinweis oder Warnung mit dem eigenen Text; Rückfrage = Warnung, die in die "
    "„Rückfrage an den Kunden“ übernommen wird; Zuschlag = Zuschlag in % auf den Preis der betroffenen Positionen "
    "(immer sichtbar im Angebots-Check und als Kostenart „Angebotsregeln“, nur für neue bzw. noch nicht "
    "festgeschriebene Angebote, mehrere Zuschläge addieren sich); Nicht anbieten = Fehler im Angebots-Check. "
    "Beispiel: Edelstahl UND Wand ab 4 mm UND Merkmal „Schräges Ende“ -> Zuschlag 8 %. Die Beispielzeilen sind aus.")

# Positionsvorlagen (Vorschlag H6a, 02.11.2026): eine Position ohne Stückzahl und Preis als Vorlage (JSON in 'daten'),
# für alle Arbeitsplätze (mit den Stammdaten geteilt), kein eigener Reiter (positionsvorlagen.py)
POSITIONSVORLAGEN = Tabelle(
    "positionsvorlagen", "Positionsvorlagen",
    (Feld("name", "Vorlage", pflicht=True, breite=200),
     Feld("inhalt", "Inhalt", breite=260),
     Feld("daten", "Daten", breite=100),
     Feld("angelegt", "Angelegt", breite=130),
     Feld("bemerkung", "Bemerkung", breite=200),
     # Bauteilbibliothek (19.11.2026): Kategorie und Favorit („ja“), leer = ohne
     Feld("kategorie", "Kategorie", breite=140),
     Feld("favorit", "Favorit", breite=70)),
    ("name",),
    "Positionsvorlagen = Bauteilbibliothek: im Angebot „Als Vorlage speichern“ und „Neue Position aus Vorlage …“.")

TABELLEN = (KUNDEN, PROFILE, WERKSTOFFE, OBERFLAECHEN, PREISE, LIEFERLAENGEN, MATERIAL_LIEFERANTEN, MATERIALSTAMM,
            MATERIALVORBEREITUNG,
            MATERIAL_INDEX, MASCHINEN, SCHNEIDDATEN, GEWINDE,
            ZUSATZARBEITEN, STUNDENSAETZE, ARBEITSSCHRITTE, BLECH_WERKSTOFFE, BLECHLASER, BLECH_KFAKTOREN,
            DREHFRAES_WERKSTOFFE,
            PRUEFREGELN, SCHWEISSVERFAHREN,
            SCHWEISS_KENNWERTE, SCHWEISS_FAKTOREN, SCHWEISS_REGELN, IMPORTPROFILE, KUNDENVORGABEN,
            ARBEITSGANG_REGELN, VERPACKUNG, ANGEBOTSREGELN, QUALITAETSSTUFEN)
TABELLE = {t.name: t for t in TABELLEN}

# Schlüssel, auf die andere Tabellen verweisen: beim Umbenennen werden die Verweise mitgeändert
VERWEISE = {
    ("kunden", "kundennr"): (("angebote", "kundennr"), ("importprofile", "kundennr"), ("kundenvorgaben", "kundennr")),
    ("profile", "profil_id"): (("preise", "profil_id"), ("lieferlaengen", "profil_id"),
                               ("material_lieferanten", "profil_id"), ("materialstamm", "profil_id")),
    ("werkstoffe", "werkstoff_id"): (("preise", "werkstoff_id"), ("lieferlaengen", "werkstoff_id"),
                                     ("schneiddaten", "werkstoff_id"), ("material_lieferanten", "werkstoff_id"),
                                     ("materialstamm", "werkstoff_id")),
    # Angebote: dazu die Snapshots im Angebot und die Standard-Maschine (Datenbank._maschine_umbenannt)
    ("maschinen", "maschinen_id"): (("schneiddaten", "maschinen_id"), ("angebote", "maschine"),
                                    ("kundenvorgaben", "maschine")),
    ("stundensaetze", "satz_id"): (("arbeitsschritte", "satz"), ("zusatzarbeiten", "satz_id"),
                                   ("schweissverfahren", "satz_id"), ("qualitaetsstufen", "satz_id")),
    ("schweissverfahren", "verfahren"): (("schweiss_kennwerte", "verfahren"),),
}


# Lieferzeit im Angebot (angebot.lieferzeit_wert / lieferzeit_text): Art der Angabe
ARBEITSTAGE, WOCHEN, KALENDERWOCHE, LIEFERDATUM, NUR_TEXT = (
    "Arbeitstage", "Wochen", "Kalenderwoche", "Lieferdatum", "nur Text")
LIEFERZEIT_ARTEN = (ARBEITSTAGE, WOCHEN, KALENDERWOCHE, LIEFERDATUM, NUR_TEXT)
# Was der Laser an einer Fließlochbohrung (Flowdrill) macht (bohrbild.py): Markierung als Gravur oder kleines Loch
FLIESSLOCH_LASER = ("Gravur Ø0,5", "Loch Ø0,5")
# Bohrung kleiner als 0,7 × Wand (Bohren): wie Flowdrill markieren und aufbohren, oder als 3. Option den Ø trotzdem
# schneiden, ohne anschließendes Bohren (Patrick 27.10.2026)
BOHREN_SCHNEIDEN = "Ø schneiden (ohne Bohren)"
BOHREN_LASER = FLIESSLOCH_LASER + (BOHREN_SCHNEIDEN,)
# STEP-Import, Vorgabe für ebene flache Teile (Patrick 22.10.2026: vorerst immer Blech, Flachstahl im Prüfdialog wählbar)
FLACH_ALS = ("Blech", "Flachstahl bis Breite (Einstellung darunter)")
# Herkunft des Materials je Position (angebot.POSITIONEN 'material_herkunft'): leer = Eigenmaterial (wie bisher);
# Kundenmaterial: keine Materialkosten, eigene Stangengruppe, Bearbeitung wie sonst
EIGENMATERIAL, KUNDENMATERIAL = "Eigenmaterial", "Kunde beigestellt"
MATERIAL_HERKUNFT = (EIGENMATERIAL, KUNDENMATERIAL)
# Musterkosten im Angebot (angebot.KOPF 'muster_darstellung'): leer = auf die Serie umlegen (Patrick 28.10.2026, F1 a)
MUSTER_UMLEGEN, MUSTER_ZEILE = "auf die Serie umlegen", "eigene Zeile Musterkosten"
MUSTER_DARSTELLUNG = (MUSTER_UMLEGEN, MUSTER_ZEILE)
# Abruf-/Rahmenangebot (angebot.KOPF 'abruf_material', Patrick 30.10.2026, 4 a und b): leer = Material je Abruf zum
# Tagespreis mit Materialklausel, ABRUF_LAGER = Jahresbedarf bevorraten mit Lagerzins
ABRUF_JE, ABRUF_LAGER = "je Abruf (Materialklausel)", "Jahresbedarf bevorraten"
ABRUF_MATERIAL = (ABRUF_JE, ABRUF_LAGER)
# Löschschutz der Angebote (Patrick 28.10.2026): einmal optimierte Angebote lassen sich nicht mehr löschen (Admin schon)
LOESCHSCHUTZ_AUS, LOESCHSCHUTZ_JEDES, LOESCHSCHUTZ_HAND = "aus", "immer", "nur von Hand"
LOESCHSCHUTZ = (LOESCHSCHUTZ_AUS, LOESCHSCHUTZ_JEDES, LOESCHSCHUTZ_HAND)
# Zeitraum der Angebotsliste (Patrick 29.10.2026): Angebote mit Datum oder Änderung in den letzten N Tagen
ZEITRAUM_ALLE = "Alle"
ZEITRAUM = {"30 Tage": 30, "60 Tage": 60, "100 Tage": 100, "150 Tage": 150, "365 Tage": 365, ZEITRAUM_ALLE: None}


# ------------------------------------------------------------------ Einstellungen
# Arbeitsschritte des Palettenscheins (wie im Palettenschein-Tool v97): je Zeile 'Gruppe: Schritt'
VERSAND_SCHRITTE = "\n".join(
    [f"Intern: {x}" for x in ("Rohrlaser", "Entgraten", "Bohren", "Flowdrill", "Senken", "Passungen", "Gewinde",
                              "Schweißen", "Schleifen", "Einziehmuttern")]
    + [f"Extern: {x}" for x in ("Blechzukauf", "CNC-Bearbeitung", "Rohr biegen", "Schweißen", "Glühen")]
    + [f"Oberfläche: {x}" for x in ("Strahlen", "Feuerverzinken", "galvanisch Verzinken", "Lackieren",
                                    "Pulverbeschichten", "Polieren", "Brünieren", "Bürsten", "Gleitschleifen",
                                    "KTL-Beschichtung", "Nasslackierung", "Grundieren", "Beizen", "Passivieren",
                                    "Elektropolieren", "Eloxieren", "Harteloxieren", "Phosphatieren", "Laserpolieren",
                                    "Verchromen", "Vernickeln")])


@dataclass(frozen=True)
class Einstellung:
    name: str
    titel: str
    gruppe: str
    art: str                # text | zahl | ganz | anteil | mehrzeilig | auswahl | passwort | bild | ordner
    vorgabe: object
    von: float = None
    bis: float = None
    auswahl: str = None


# Strategien der Verschachtelung (nesting.STRATEGIEN), erste Stelle = Kennbuchstabe
STEP_CACHE_WAHL = ("ja", "ja, mit gelesenen Körpern", "nein")     # [1] = Vorgabe     # Einstellung step_cache (CAD-Kern 3.0)
NESTING_AUSWAHL = ("bisher", "A Minimaler Materialverbrauch", "B Geringste Materialkosten",
                   "C Maximale Reststückverwertung", "D Schnellste Fertigung", "E Ausgewogen",
                   "N Gleiche Teile nacheinander", "S Satzweise schneiden", "X Automatisch (alle Ziele)")

EINSTELLUNGEN = (
    Einstellung("zuschlag_material", "Zuschlag Material", "Kalkulation", "anteil", 0, 0, 5),
    Einstellung("zuschlag_fertigung", "Zuschlag Fertigung", "Kalkulation", "anteil", 0, 0, 5),
    Einstellung("zuschlag_fremdleistung", "Zuschlag Fremdleistung", "Kalkulation", "anteil", 0.10, 0, 5),
    # Vorgabe neuer Angebote: Aufschlag auf alle Bleche bzw. alle übrigen Zukaufteile (ersetzt Artikel-/Kategorie-
    # und Standardaufschlag im Angebot; Patrick 25.10.2026)
    Einstellung("aufschlag_blech", "Aufschlag Bleche im Angebot", "Kalkulation", "anteil", 0.10, 0, 10),
    Einstellung("aufschlag_zukauf", "Aufschlag Zukaufteile im Angebot", "Kalkulation", "anteil", 0.10, 0, 10),
    Einstellung("gewinn", "Gewinn", "Kalkulation", "anteil", 0.10, 0, 5),
    # Standardaufschlag der Anwendung für Zukaufteile (gilt, wenn weder Artikel noch Kategorie einen haben);
    # leer = keiner (das Programm warnt dann)
    Einstellung("zukauf_aufschlag", "Standardaufschlag Zukaufteile [% auf Einstand] (leer = keiner)", "Kalkulation",
                "zahl_leer", None, 0, 1000),
    Einstellung("ruesten_abmessung", "Rüstzeit je Abmessung [min]", "Kalkulation", "zahl", 15.0, 0, 1440),
    # Rüsten als fester Betrag statt Minuten × Stundensatz (Patrick 26.10.2026), Vorgabe neuer Angebote; leer = Minuten
    Einstellung("ruesten_abmessung_eur", "Rüsten je Abmessung als Betrag [€] (leer = Minuten)", "Kalkulation",
                "zahl_leer", None, 0, 100000),
    Einstellung("ruesten_angebot_eur", "Rüsten je Angebot als Betrag [€] (leer = Minuten der Maschine)", "Kalkulation",
                "zahl_leer", None, 0, 100000),
    Einstellung("pauschale_abmessung", "Pauschale je Abmessung [€]", "Kalkulation", "zahl", 0.0, 0, 100000),
    # MAT-016 (Roadmap Phase 1, 13.11.2026): Kosten eines Abnahmeprüfzeugnisses 3.1 je Abmessung, nur in Angeboten mit
    # „Werkszeugnis 3.1 verlangt“; wie die Pauschale je Abmessung auf die Teile umgelegt. 0 = keine Kosten
    Einstellung("zeugnis_preis", "Werkszeugnis 3.1 je Abmessung [€] (nur wenn verlangt)", "Kalkulation", "zahl", 0.0, 0,
                10000),
    # Programmierung als Zeit × Stundensatz 'Programmierung' (Patrick 22.10.2026; bis 0.8.21: 8,50 € je Position):
    # Grundzeit je Position + Zeit je Innenkontur, je Position von Hand überschreibbar
    Einstellung("programmierung_zeit", "Programmierzeit je Position [min]", "Kalkulation", "zahl", 5.0, 0, 1440),
    Einstellung("programmierung_kontur", "Programmierzeit je Innenkontur [min]", "Kalkulation", "zahl", 0.5, 0, 1440),
    # CALC-020 (Roadmap Phase 2, 13.11.2026): zusätzlich je schrägem Ende (Gehrung); 0 = wie bisher
    Einstellung("programmierung_ende", "Programmierzeit je schrägem Ende (Gehrung) [min]", "Kalkulation", "zahl", 0.0,
                0, 1440),
    Einstellung("angebotsaufschlag", "Angebotsaufschlag je Angebot [€]", "Kalkulation", "zahl", 50.0, 0, 100000),
    # Patrick 22.10.2026 (F4 a): eigene Zeit je Teil, dessen Anbauteile unsicher erkannt sind (Stundensatz Laser)
    # Prüfung Kalkulationsbasis (Patrick 02.11.2026 „Alle Empfehlungen“): eigener Gewinn auf Material (8), weniger
    # Rüsten bei gleicher Außenkontur mit anderer Wand (4), Programmierung von Wiederholteilen (3); leer = wie bisher
    Einstellung("gewinn_material", "Gewinn auf Material [%] (leer = wie Gewinn)", "Kalkulation", "zahl_leer", None, 0,
                500),
    Einstellung("ruesten_abmessung_wand", "Rüstzeit je Abmessung, nur Wand anders [min] (leer = volle Rüstzeit)",
                "Kalkulation", "zahl_leer", None, 0, 1440),
    Einstellung("programmierung_wiederholteil", "Programmierzeit Wiederholteil mit Programm [min] (leer = volle Zeit)",
                "Kalkulation", "zahl_leer", 1.0, 0, 1440),
    # Plan Kalkulation 11.11.2026 A3: gleiches Teil (Artikel-Nr. + Geometrie) in mehreren Positionen einmal
    # programmieren; von Hand eingetragene Programmierzeiten bleiben je Position
    Einstellung("programmierung_gleich", "Gleiches Teil in mehreren Positionen nur einmal programmieren", "Kalkulation",
                "auswahl", "ja", auswahl="janein"),
    # Plan Phase 3 und 4, Paket C (PART-012): Hinweis im Angebots-Check auf gerade Rohrteile ohne Endkappe
    Einstellung("endkappen_hinweis", "Angebots-Check: Hinweis auf offene Rohrenden ohne Endkappe", "Kalkulation",
                "auswahl", "ja", auswahl="janein"),
    Einstellung("pruefzeit_anbau", "Prüfzeit je Teil mit unsicher erkannten Anbauteilen [min]", "Kalkulation",
                "zahl", 0.0, 0, 1000),
    # Laserzeit genauer (Patrick 16.11.2026, 3a): Hochrechnung der berechneten Laserzeit; 1,0 = wie berechnet
    Einstellung("faktor_laserzeit", "Faktor Laserzeit (Hochrechnung der berechneten Laserzeit)", "Kalkulation",
                "zahl", 1.0, 0.1, 5),
    # Plan „Kalkulation und Berechnung verbessern“ (Patrick 29.10.2026): Ausschuss auf Material und Laserzeit,
    # Schrotterlös des Verschnitts als Gutschrift, Preiseinheit 100/1000 Stück für Kleinteile im Angebots-PDF
    Einstellung("ausschuss", "Ausschuss Rohrlaserteile [%]", "Kalkulation",
                "anteil", 0, 0, 0.5),
    Einstellung("schrott_anteil", "Schrotterlös Verschnitt [%]",
                "Kalkulation", "anteil", 0, 0, 1),
    # CALC-018 (Roadmap Phase 2, 13.11.2026): Ausschuss nach Regel, leer = für alle Positionen der Ausschuss oben
    Einstellung("ausschuss_regeln", "Ausschuss mehr nach Regel (z. B. Edelstahl bis 1,5 = 2; Aluminium = 1)",
                "Kalkulation", "text", ""),
    # CALC-010 (Roadmap Phase 2, 13.11.2026): Vergleich Sägen statt Lasern im Angebots-Check, leer = aus
    Einstellung("saege_satz", "Säge: Stundensatz [€/h] (leer = kein Vergleich)", "Kalkulation", "zahl", 0.0, 0, 1000),
    Einstellung("saege_s_schnitt", "Säge: Zeit je Schnitt inkl. Vorschub [s]", "Kalkulation", "zahl", 0.0, 0, 3600),
    Einstellung("saege_ruesten_min", "Säge: Rüsten je Position [min]", "Kalkulation", "zahl", 0.0, 0, 1440),
    Einstellung("preiseinheit_ab", "Preis je 100 Stück unter [€]", "Kalkulation", "zahl", 0.0, 0, 100),
    # Schneidgas aus Düse und Gasdruck der Schneiddaten (Patrick 29.10.2026): Preis je Norm-m³, 0 = Zuschlag €/h der
    # Maschine; Korrekturfaktor gleicht die Rechnung an den gemessenen Verbrauch an
    # Gestaffelter Gewinn (Patrick 29.10.2026): bis Auftragswert (Selbstkosten des Angebots bzw. der Staffelstufe ohne
    # Zukaufteile) Grenze 1 gilt Satz 1 usw.; Grenze 1 = 0 (Vorgabe) = aus, dann gilt der feste Gewinn
    Einstellung("gewinn_bis_1", "Gewinn gestaffelt: Grenze 1 bis Auftragswert [€]", "Kalkulation", "zahl", 0.0, 0, 1e7),
    Einstellung("gewinn_satz_1", "Gewinn gestaffelt: Satz 1 bis Grenze 1", "Kalkulation", "anteil", 0.0, 0, 5),
    Einstellung("gewinn_bis_2", "Gewinn gestaffelt: Grenze 2 bis Auftragswert [€]", "Kalkulation", "zahl", 0.0, 0, 1e7),
    Einstellung("gewinn_satz_2", "Gewinn gestaffelt: Satz 2 bis Grenze 2", "Kalkulation", "anteil", 0.0, 0, 5),
    Einstellung("gewinn_bis_3", "Gewinn gestaffelt: Grenze 3 bis Auftragswert [€]", "Kalkulation", "zahl", 0.0, 0, 1e7),
    Einstellung("gewinn_satz_3", "Gewinn gestaffelt: Satz 3 bis Grenze 3", "Kalkulation", "anteil", 0.0, 0, 5),
    Einstellung("gewinn_bis_4", "Gewinn gestaffelt: Grenze 4 bis Auftragswert [€]", "Kalkulation", "zahl", 0.0, 0, 1e7),
    Einstellung("gewinn_satz_4", "Gewinn gestaffelt: Satz 4 bis Grenze 4", "Kalkulation", "anteil", 0.0, 0, 5),
    Einstellung("gewinn_satz_5", "Gewinn gestaffelt: Satz über der letzten Grenze", "Kalkulation", "anteil", 0.0, 0, 5),
    Einstellung("gas_rechnen", "Schneidgas rechnen (nein = für alle Maschinen aus)", "Kalkulation", "auswahl", "ja",
                auswahl="janein"),
    # Schneidvorschau, Anfahrweg und Abfall (Patrick 16.11.2026: Anfahrweg immer Wandstärke + 1 mm, sonst Punkt;
    # große Ausschnitte zu gleichen Teilen mit Mikrostegen festsetzen oder klein schneiden; schneidfolge.py)
    # Patrick 19.11.2026: Entladen langer schwerer Teile über 50 s je Teil gerechnet – höchstens 5 s; „Entnahme von
    # Hand kommt in der Regel nie vor, nur automatisch entladen“
    Einstellung("entnahme_max", "Entladen je Teil höchstens [s] (automatisch und von Hand, 0 = ohne Grenze)",
                "Kalkulation", "zahl", 5.0, 0, 3600),
    Einstellung("entnahme_hand", "Teile über der Entladegrenze von Hand entnehmen (Zeit „Entnahme von Hand“)",
                "Kalkulation", "auswahl", "nein", auswahl="janein"),
    Einstellung("abfall_art", "Abfall großer Ausschnitte", "Kalkulation", "auswahl", "Mikrostege",
                auswahl="abfallart"),
    Einstellung("abfall_ab", "Abfall sichern ab Länge [mm] (Maschinenfeld geht vor)", "Kalkulation", "zahl", 80.0,
                1, 5000),
    Einstellung("steg_staffel", "Breite je Mikrosteg nach Wand-/Blechdicke (ab Dicke mm: Breite mm; …)", "Kalkulation",
                "text", "0: 0,3; 2: 0,5; 4: 0,7; 6: 0,8; 10: 1,2"),
    Einstellung("steg_abstand", "Mikrostege: größter Abstand am Umfang [mm] (0 = 2 × Abfall-Länge)", "Kalkulation",
                "zahl", 0.0, 0, 5000),
    Einstellung("ende_abfall_ab", "Abfallschnitte am Rohrende ab Tiefe des Endes [mm] (0 = nie)", "Kalkulation",
                "zahl", 20.0, 0, 1000),
    Einstellung("ende_sichern", "Abfall am Rohrende mit Mikrostegen sichern (gegen Kollision)", "Kalkulation",
                "auswahl", "nein", auswahl="janein"),
    Einstellung("ueberfahren_max", "Schneidfolge: hinter dem Kopf höchstens so weit unbearbeitete Konturen [mm] "
                "(0 = ohne Grenze)", "Kalkulation", "zahl", 100.0, 0, 10000),
    Einstellung("mikrosteg_einstich", "Mikrosteg: Anteil Einstichzeit [%] (neuer Einstich je Steg)", "Kalkulation",
                "zahl", 100.0, 0, 200),
    Einstellung("gaspreis_n2", "Gaspreis N₂ [€/m³]", "Kalkulation", "zahl", 0.0, 0, 100),
    Einstellung("gaspreis_o2", "Gaspreis O₂ [€/m³]", "Kalkulation", "zahl", 0.0, 0, 100),
    Einstellung("druckluft", "Schneiden mit Druckluft (Schneiddaten mit Gas Druckluft vor N₂)", "Kalkulation",
                "auswahl", "nein", auswahl="janein"),
    Einstellung("gaspreis_luft", "Gaspreis Druckluft [€/m³]", "Kalkulation", "zahl", 0.0, 0, 100),
    Einstellung("gas_faktor", "Korrekturfaktor Gasverbrauch", "Kalkulation", "zahl", 1.0, 0.1, 5),
    # Stundensatz-Ermittlung je Maschine (Patrick 29.10.2026, stundensatz.py): für alle Maschinen gleich
    # CO₂-Bilanz je Teil (Vorschlag K3, co2.py)
    Einstellung("co2_strom", "CO₂-Bilanz: Strommix [kg CO₂ je kWh]", "Kalkulation", "zahl", 0.38, 0, 2),
    Einstellung("co2_kw", "CO₂-Bilanz: Leistung der Maschine, wenn dort keine steht [kW]", "Kalkulation", "zahl", 20.0,
                0, 500),
    Einstellung("strompreis", "Stundensatz-Ermittlung: Strompreis [€/kWh]", "Kalkulation", "zahl", 0.25, 0, 10),
    Einstellung("raumkosten", "Stundensatz-Ermittlung: Raumkosten [€/m² im Monat]", "Kalkulation", "zahl", 8.0, 0,
                1000),
    Einstellung("zinssatz", "Stundensatz-Ermittlung: Zinssatz [%]", "Kalkulation", "anteil", 0.06, 0, 0.5),
    Einstellung("bediener_satz", "Stundensatz-Ermittlung: Bedienerlohn [€/h]", "Kalkulation", "zahl", 38.0, 0, 1000),
    Einstellung("helfer_satz", "Stundensatz-Ermittlung: Helferlohn [€/h]", "Kalkulation", "zahl", 32.0, 0, 1000),
    Einstellung("gemeinkosten", "Stundensatz-Ermittlung: Gemeinkosten [%]", "Kalkulation", "anteil", 0.25, 0, 5),
    Einstellung("arbeitstage", "Stundensatz-Ermittlung: Arbeitstage je Jahr", "Kalkulation", "zahl", 220.0, 0, 366),
    Einstellung("auslastung_jahr", "Stundensatz-Ermittlung: Auslastung [%]", "Kalkulation", "anteil", 0.75, 0, 1),
    # Mindestangebotspreis netto (nach Skonto, vor MwSt) für neue Angebote; darunter werden die Stückpreise anteilig
    # angehoben. 0 = keiner.
    # Kundenmaterial (Spalte Material: Kunde beigestellt): keine Materialkosten; optional Handling je m der
    # beigestellten Stangen mit Zuschlag Fertigung und Gewinn. Vorgabe 0 = aus
    Einstellung("handling_beistellung", "Handling Kundenmaterial je m Stangenlänge [€/m] (0 = keins)",
                "Kalkulation", "zahl", 0.0, 0, 1000),
    # im Angebots-PDF: Hinweis, welche Stangen der Kunde beistellen muss
    Einstellung("beistellung_hinweis", "Angebots-PDF: Hinweis zum Kundenmaterial mit Stangenbedarf", "Angebots-PDF",
                "auswahl", "ja", auswahl="janein"),
    # Musterteile (Patrick 28.10.2026, F6 a): Hinweis im Angebots-PDF, was die Muster ohne Serienbestellung kosten;
    # {betrag} = Musterkosten netto, {datum} = Angebotsdatum + Frist, {pos} = Positionen der Muster. Leer = kein Hinweis
    Einstellung("muster_hinweis", "Angebots-PDF: Hinweis zu Musterteilen (leer = keiner)", "Angebots-PDF", "mehrzeilig",
                "Die Muster (Pos. {pos}) sind im Serienpreis enthalten. Wird bis {datum} keine Serie bestellt, "
                "berechnen wir die Muster mit {betrag} € netto."),
    Einstellung("muster_frist", "Angebots-PDF: Frist für die Serienbestellung nach Musterlieferung [Tage]",
                "Angebots-PDF", "ganz", 90, 0, 3650),
    # Abruf-/Rahmenangebot (Patrick 30.10.2026, 4 und 6a): Vorgaben für neue Abruf-Angebote und Textbausteine des
    # Blocks „Rahmenbedingungen“ im Angebots-PDF. Platzhalter siehe abruf.rahmentext
    # OFFER-016 (Roadmap Phase 2, 13.11.2026): drei Liefertermine mit Preis; 0 = aus
    Einstellung("express_tage", "Liefertermine zur Wahl: Express so viele Arbeitstage früher (mit Eilzuschlag Stufe "
                "1, 0 = aus)", "Angebot", "ganz", 0, 0, 100),
    Einstellung("flexibel_tage", "Liefertermine zur Wahl: flexibel so viele Arbeitstage später (0 = aus)", "Angebot",
                "ganz", 0, 0, 200),
    Einstellung("flexibel_abschlag", "Liefertermine zur Wahl: Abschlag bei flexiblem Termin [%]", "Angebot", "zahl",
                0.0, 0, 50),
    Einstellung("abruf_lagerzins", "Abruf-Angebot: Lagerzins bei bevorratetem Material [% p. a.]", "Kalkulation",
                "zahl", 8.0, 0, 100),
    Einstellung("abruf_laufzeit", "Abruf-Angebot: Laufzeit und Preisbindung [Monate]", "Kalkulation", "ganz", 12, 1,
                120),
    Einstellung("abruf_klausel", "Abruf-Angebot: Materialklausel ab Preisänderung [%]", "Angebots-PDF", "zahl", 5.0, 0,
                100),
    Einstellung("abruf_text", "Abruf-Angebot: Rahmenbedingungen im PDF", "Angebots-PDF", "mehrzeilig",
                "Rahmenangebot über {jahr} Stück je Jahr, Abruf in Losen von {abruf} Stück (ca. {abrufe} Abrufe je "
                "Jahr). Die Preise gelten {laufzeit} Monate ab Auftrag je Abruf ab der kleinsten Abrufmenge; die "
                "Lieferzeit gilt je Abruf. {material} {muster} Wird die Mindestjahresmenge bis zum Ende der Laufzeit "
                "nicht abgenommen, behalten wir uns vor, die anteiligen Einmalkosten nachzuberechnen."),
    Einstellung("abruf_text_klausel", "Abruf-Angebot: Text Material je Abruf (Materialklausel)", "Angebots-PDF",
                "mehrzeilig", "Die Preise beruhen auf den Materialpreisen vom {datum}; ändern sich diese um mehr als "
                "{klausel} %, passen wir die Preise entsprechend an."),
    Einstellung("abruf_text_lager", "Abruf-Angebot: Text Material bevorratet", "Angebots-PDF", "mehrzeilig",
                "Das Material für die Mindestjahresmenge kaufen wir nach Auftrag ein und halten es für Ihre Abrufe "
                "vor; die Materialpreise sind für die Laufzeit fest."),
    Einstellung("abruf_text_muster", "Abruf-Angebot: Text Muster vorab", "Angebots-PDF", "mehrzeilig",
                "Die Muster liefern wir vorab; die Serie fertigen wir nach Ihrer Musterfreigabe."),
    Einstellung("mindestpreis", "Mindestpreis je Angebot netto, Ware ohne Fracht nach Skonto [€] (0 = keiner)", "Kalkulation", "zahl", 200.0, 0,
                1000000),
    # Lieferlängen-Vergleich (z. B. 6 m gegen 12 m): eine andere Lieferlänge wird nur empfohlen, wenn beide
    # Mindestwerte erreicht sind
    # Vergleich mit anderen Lieferlängen (z. B. 12 m) beim Optimieren: kostet bei großen Gruppen Zeit, daher
    # Vorgabe aus (Patrick 22.10.2026). Ist die Stangenlänge des Angebots nicht lieferbar, wird trotzdem mit einer
    # lieferbaren Länge geplant.
    Einstellung("laenge_vergleich", "Lieferlängen: beim Optimieren andere Lieferlängen vergleichen (z. B. 12 m)",
                "Lieferlängen", "auswahl", "nein", auswahl="janein"),
    # Patrick 24.11.2026: die wirtschaftlichste Lieferlänge selbst wählen (12 m nur bei echtem Gesamtkostenvorteil),
    # im Angebot und je Staffelmenge gleich; von Hand gewählte Länge geht vor. Wirkt nur mit laenge_vergleich = ja
    Einstellung("laenge_automatisch", "Lieferlängen: empfohlene Lieferlänge automatisch wählen (nur bei Kostenvorteil)",
                "Lieferlängen", "auswahl", "ja", auswahl="janein"),
    # Mehraufwand für lange Lieferstangen (Kran/Stapler, Transport, Lagerplatz) je Stange über der Länge; 0 = keiner
    Einstellung("laenge_handling_eur", "Lieferlängen: Handhabung/Transport je langer Lieferstange [€]", "Lieferlängen",
                "zahl", 0.0, 0, 10000),
    Einstellung("laenge_handling_ab", "Lieferlängen: als lang gilt eine Lieferstange über [mm]", "Lieferlängen", "ganz",
                6500, 0, 30000),
    Einstellung("laenge_mindest_eur", "Lieferlängen: Mindestersparnis je Gruppe in €", "Lieferlängen", "zahl", 20.0,
                0, 100000),
    Einstellung("laenge_mindest_anteil", "Lieferlängen: Mindestersparnis je Gruppe in %", "Lieferlängen", "anteil",
                0.03, 0, 1),
    # Plan PROfirst H1 (12.11.2026): weniger verschiedene Stangenbelegungen, solange höchstens so viele Stangen mehr
    # gebraucht werden (Anteil der Stangenzahl der Gruppe). Schalter: 0 = aus (Vorgabe, damit offene Angebote beim
    # nächsten Optimieren ihren Preis behalten); empfohlener Wert beim Einschalten 2 %
    Einstellung("muster_mehrverschnitt", "Schnittplan: weniger verschiedene Belegungen bis Mehrverschnitt [%] (0 = aus)",
                "Lieferlängen", "anteil", 0.0, 0, 0.2),
    # CAM-006 (Plan Phase 3 und 4, Paket D, 13.11.2026): bei leicht geänderter Menge bleibt der Schnittplan so weit wie
    # möglich gleich (nie mit mehr Stangen als neu gerechnet); nein = jedes Optimieren rechnet den Plan neu
    Einstellung("stangenplan_stabil", "Schnittplan: bei kleiner Mengenänderung möglichst gleich lassen", "Lieferlängen",
                "auswahl", "ja", auswahl="janein"),
    # Nesting-Engine (Patrick 23.11.2026, nesting.py): Strategie je Abmessung für neue Optimierungen. Vorgabe
    # „bisher“: offene Angebote behalten ihren Schnittplan und Preis; je Abmessung wählt man im Nesting-Arbeitsplatz
    Einstellung("nesting_strategie", "Verschachtelung: Strategie für alle Abmessungen (bisher = wie bisher)",
                "Lieferlängen", "auswahl", "bisher", auswahl="nesting"),
    # Universelle Konturverschachtelung (endkontur.py, Patrick 25.11.2026): beliebige Endkonturen (V, U, S, Bogen,
    # Stufen, Freiform, STEP-Umriss, Gegenrohr) ineinanderlegen. Gruppen nur mit ebenen Gehrungen rechnen wie bisher
    Einstellung("kontur_verschachtelung", "Verschachtelung: beliebige Endkonturen ineinanderlegen (nicht nur Gehrungen)",
                "Lieferlängen", "auswahl", "ja", auswahl="janein"),
    Einstellung("kontur_sicherheit", "Verschachtelung Endkonturen: Sicherheitsabstand zusätzlich zu 2 × Schnittverlust "
                "+ Abstand (Toleranzen) [mm]", "Lieferlängen", "zahl", 0.5, 0, 20),
    # Wenden im Nesting (Auftrag STEP-Import und Abwicklung, Patrick 29.11.2026 „Freigeben wie empfohlen“): Ausnahme
    # zur Regel 21.10. „nie wenden“ für Teile ohne Sperre (Position „Wenden nein“); Drehen um die Achse unverändert
    Einstellung("nesting_wenden", "Verschachtelung: Teile selbst wenden (Ende B vorn), wo es besser ist",
                "Lieferlängen", "auswahl", "ja", auswahl="janein"),
    Einstellung("nesting_wenden_strafe", "Wenden im Nesting: Mindestersparnis je gewendetes Teil [mm]",
                "Lieferlängen", "zahl", 1.0, 0, 10000),
    Einstellung("nesting_wenden_komplex", "Wenden im Nesting: Gewicht komplexer Abschnittsschnitt (Sattel, 3D, "
                "Ausklinkung als Ende B) [mm]", "Lieferlängen", "zahl", 500.0, 0, 100000),
    Einstellung("nesting_eur_belegung", "Verschachtelung ausgewogen: € je verschiedene Stangenbelegung (Programm)",
                "Lieferlängen", "zahl", 5.0, 0, 10000),
    # Nesting-Kern (Patrick 25.11.2026): Mehrzielbewertung der Strategie X „Automatisch“ und Variantenzahl im Vergleich
    Einstellung("nesting_eur_artikelwechsel", "Verschachtelung automatisch: € je Artikelwechsel in der Schnittfolge "
                "(Umstellen, Sortieren bei der Entnahme)", "Lieferlängen", "zahl", 0.5, 0, 1000),
    Einstellung("nesting_eur_zwischenlager", "Verschachtelung automatisch: € je Teil, das auf einen fertigen Satz "
                "wartet (Zwischenlager, höchster Stand)", "Lieferlängen", "zahl", 0.2, 0, 1000),
    Einstellung("nesting_zeit_bewerten", "Verschachtelung automatisch: Schneidzeit der Trennschnitte mit dem "
                "Stundensatz der Maschine bewerten", "Lieferlängen", "auswahl", "ja", auswahl="janein"),
    Einstellung("nesting_saetze", "Verschachtelung satzweise: Zahl der Sätze (0 = aus den Mengen erkennen)",
                "Lieferlängen", "ganz", 0, 0, 100000),
    Einstellung("nesting_varianten_max", "Nesting-Arbeitsplatz: höchstens so viele verschiedene Strategien zeigen "
                "(0 = alle; gleiche Pläne stehen immer in einer Zeile)", "Lieferlängen", "ganz", 0, 0, 20),
    Einstellung("rest_min_nutz", "Reststücke: verwertbar erst, wenn nach Endbeschnitt und Greiferrest so viel bleibt "
                "[mm]", "Lager und Fertigung", "zahl", 100.0, 0, 20000),
    Einstellung("laenge_auto_huellkreis", "Lieferlängen: ohne Eintrag lieferbar ab Hüllkreis-Ø [mm] (0 = aus)",
                "Lieferlängen", "zahl", 70.0, 0, 2000),
    Einstellung("laenge_auto", "Lieferlängen: Länge für Profile ab diesem Hüllkreis-Ø [mm]", "Lieferlängen", "ganz",
                12000, 500, 30000),
    Einstellung("zuschnitt_verlust", "Lieferlängen: Schnittverlust je Zuschnitt beim Lieferanten [mm]",
                "Lieferlängen", "zahl", 3.0, 0, 50),
    Einstellung("zuschnitt_puffer", "Lieferlängen: Puffer je zugeschnittener Stange [mm]", "Lieferlängen", "ganz",
                50, 0, 1000),
    Einstellung("haendler_mehr_kurz", "Materialpreis: Mehrlänge je Stange, die der Händler berechnet, bis zur "
                "Grenze (z. B. 6 m) [mm]", "Lieferlängen", "ganz", 50, 0, 1000),
    Einstellung("haendler_mehr_lang", "Materialpreis: Mehrlänge je Stange über der Grenze (z. B. 12 m) [mm]",
                "Lieferlängen", "ganz", 100, 0, 1000),
    Einstellung("haendler_mehr_grenze", "Materialpreis: Grenze kurze/lange Stange [mm]", "Lieferlängen", "ganz",
                6500, 0, 30000),
    Einstellung("zuschnitt_kosten", "Lieferlängen: Kosten je Zuschnitt beim Lieferanten [€]", "Lieferlängen", "zahl",
                0.0, 0, 10000),
    # Blech-Editor: Richtpreis je Blech-/Kantteil = (Material + Laser + Kanten + Rüsten je Stück) × (1 + Aufschlag)
    Einstellung("blech_stundensatz", "Stundensatz Blechlaser [€/h]", "Blech-Richtpreis", "zahl", 120.0, 0, 10000),
    Einstellung("blech_ruesten", "Rüsten und Programmieren Blechlaser je Auftrag [€]", "Blech-Richtpreis", "zahl",
                30.0, 0, 100000),
    Einstellung("blech_verschnitt", "Verschnitt Tafel (auf das Hüllrechteck)", "Blech-Richtpreis", "anteil", 0.15,
                0, 5),
    # Tafelausnutzung (blech.tafelbedarf): Material je Losgröße aus den Tafelformaten statt pauschalem Verschnitt
    Einstellung("blech_material", "Material: Tafelausnutzung oder pauschaler Verschnitt", "Blech-Richtpreis",
                "auswahl", MATERIAL_AUS[0], auswahl="blechmaterial"),
    Einstellung("blech_tafeln", "Tafelformate: Länge × Breite in mm, mit ; getrennt (Beispiel, bitte anpassen)",
                "Blech-Richtpreis", "text", "3000 × 1500; 2500 × 1250"),
    Einstellung("blech_tafel_rand", "Tafel: Randabstand [mm]", "Blech-Richtpreis", "zahl", 10.0, 0, 200),
    Einstellung("blech_tafel_steg", "Tafel: Steg zwischen den Teilen [mm]", "Blech-Richtpreis", "zahl", 5.0, 0, 100),
    Einstellung("blech_kantung", "Kanten: Preis je Kantung [€]", "Blech-Richtpreis", "zahl", 1.20, 0, 10000),
    Einstellung("blech_ruesten_kanten", "Kanten: Rüsten je Auftrag [€]", "Blech-Richtpreis", "zahl", 25.0, 0, 100000),
    Einstellung("blech_aufschlag", "Aufschlag des Lieferanten (Gewinn)", "Blech-Richtpreis", "anteil", 0.15, 0, 5),
    # Kantbarkeit (blech.kantbarkeit): nur Hinweise im Blech-Editor, Faktor 0 = Regel aus
    Einstellung("blech_kant_v", "Kantbarkeit: V-Öffnung = Faktor × Blechdicke", "Blech-Richtpreis", "zahl", 8.0, 0,
                50),
    Einstellung("blech_kant_schenkel", "Kantbarkeit: kleinstes Schenkel-Außenmaß = Faktor × V-Öffnung",
                "Blech-Richtpreis", "zahl", 0.7, 0, 5),
    Einstellung("blech_kant_loch", "Kantbarkeit: Abstand Innenkontur–Biegelinie mindestens Innenradius + Faktor × "
                "Dicke", "Blech-Richtpreis", "zahl", 2.0, 0, 20),
    Einstellung("blech_kant_radius", "Kantbarkeit: kleinster Innenradius = Faktor × Dicke", "Blech-Richtpreis",
                "zahl", 0.5, 0, 20),
    Einstellung("blech_abwicklung", "Abwicklung: K-Faktor aus (K-Faktor-Tabelle, je Werkstoff oder nach Formel)",
                "Blech-Richtpreis", "auswahl", ABWICKLUNG_K[0], auswahl="abwicklung"),
    # Plan PROfirst J1 (12.11.2026): Gesenke und Abkantpresse (leer/0 = keine Prüfung)
    Einstellung("blech_gesenke", "Kantbarkeit: Gesenke (je Zeile V-Weite; kleinster Schenkel; max. t/m, z. B. 16; 11; "
                "100)", "Blech-Richtpreis", "mehrzeilig", ""),
    Einstellung("blech_presse_t", "Kantbarkeit: Presskraft der Abkantpresse [t] (0 = keine Prüfung)",
                "Blech-Richtpreis", "zahl", 0.0, 0, 10000),
    Einstellung("blech_presse_laenge", "Kantbarkeit: größte Biegelänge der Abkantpresse [mm] (0 = keine Prüfung)",
                "Blech-Richtpreis", "zahl", 0.0, 0, 20000),
    # DXF-Export der Abwicklung (Blech-Editor, dxf.py): Layernamen in fester Reihenfolge, Biegelinien ja/nein
    Einstellung("blech_dxf_layer", "DXF: Layernamen (Außenkontur; Innenkontur; Biegelinie hoch; Biegelinie runter; "
                "Gravur; Beschriftung)", "Blech-Richtpreis", "text",
                "AUSSENKONTUR; INNENKONTUR; BIEGUNG_HOCH; BIEGUNG_RUNTER; GRAVUR; BESCHRIFTUNG"),
    Einstellung("blech_dxf_biegelinien", "DXF: Biegelinien ausgeben", "Blech-Richtpreis", "auswahl", "ja",
                auswahl="janein"),
    # DXF-Import (Plan DXF-Import verbessern, Patrick 25.10.2026): Layer MASSE, VERDECKT, SCHRAFFUR, RAHMEN … sind fest
    Einstellung("dxf_weg_layer", "DXF-Import: weitere Layer ohne Schnitt (Namen oder Wortteile, mit ; getrennt)",
                "Blech-Richtpreis", "text", ""),
    Einstellung("dxf_splitter", "DXF-Import: Teile kleiner als [mm] nicht anhaken (Maßpfeile, Splitter)",
                "Blech-Richtpreis", "zahl", 5.0, 0, 100),
    # Paket K1 (PROfirst-Plan, Patrick 12.11.2026): Kreise in dieser AutoCAD-Farbe (1-255, 0 = aus) bekommen die Ausführung
    Einstellung("dxf_farbe_gewinde", "DXF-Import: Farbe für Gewinde schneiden (AutoCAD-Nummer, 0 = aus)",
                "Blech-Richtpreis", "zahl", 0, 0, 255),
    Einstellung("dxf_farbe_senkung", "DXF-Import: Farbe für Senkung (AutoCAD-Nummer, 0 = aus)",
                "Blech-Richtpreis", "zahl", 0, 0, 255),
    Einstellung("dxf_farbe_bohren", "DXF-Import: Farbe für Bohren (AutoCAD-Nummer, 0 = aus)",
                "Blech-Richtpreis", "zahl", 0, 0, 255),
    # Richtpreis Dreh-/Frästeile (drehfraes_preis.py, Patrick 03.11.2026): Vorgaben aus Schnittwert-Tabellen
    Einstellung("df_stundensatz_drehen", "Stundensatz CNC-Drehen [€/h]", "Dreh-/Frästeil-Richtpreis", "zahl", 85.0, 0, 10000),
    Einstellung("df_stundensatz_fraesen", "Stundensatz CNC-Fräsen 3-Achs [€/h]", "Dreh-/Frästeil-Richtpreis", "zahl", 95.0, 0, 10000),
    Einstellung("df_ruesten_drehen", "Rüsten Drehen je Auftrag [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 45.0, 0, 10000),
    Einstellung("df_ruesten_fraesen", "Rüsten Fräsen je Auftrag [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 60.0, 0, 10000),
    Einstellung("df_ruesten_aufspannung", "Fräsen: Rüsten je weitere Aufspannung [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 15.0, 0, 1000),
    Einstellung("df_programm_drehen", "Programmieren Drehen je Teil [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 20.0, 0, 10000),
    Einstellung("df_programm_fraesen", "Programmieren Fräsen je Teil [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 30.0, 0, 10000),
    Einstellung("df_programm_element", "Programmieren je Konturelement (Absatz, Bohrung …) [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 2.0,
                0, 100),
    Einstellung("df_aufmass_d", "Drehen: Aufmaß auf den Durchmesser [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 2.0, 0, 50),
    Einstellung("df_aufmass_l", "Drehen: Aufmaß Länge je Planseite [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 2.0, 0, 50),
    Einstellung("df_aufmass_fraes", "Fräsen: Aufmaß je Seite [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 1.5, 0, 50),
    Einstellung("df_stange_bis", "Drehen von der Stange bis Ø [mm] (darüber gesägt)", "Dreh-/Frästeil-Richtpreis", "zahl", 65.0, 0, 1000),
    Einstellung("df_abstich", "Abstechbreite [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 3.0, 0, 20),
    Einstellung("df_bohr_max", "Größter Bohrer [mm] (darüber ausdrehen)", "Dreh-/Frästeil-Richtpreis", "zahl", 32.0, 1, 200),
    Einstellung("df_fraeser", "Fräser-Ø Schruppen/Schlichten [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 16.0, 1, 100),
    Einstellung("df_nutzung", "Nutzungsgrad der Schnittwerte (Anfahren, wechselnde Zustellung)", "Dreh-/Frästeil-Richtpreis", "anteil", 0.6,
                0.05, 1),
    Einstellung("df_werkzeugwechsel", "Werkzeugwechsel je Werkzeug [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 0.15, 0, 10),
    Einstellung("df_handhabung", "Handhabung/Messen je Stück [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 0.5, 0, 60),
    Einstellung("df_entgraten", "Entgraten je Stück [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 0.3, 0, 60),
    Einstellung("df_einstich", "Einstechen je Einstich [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 0.25, 0, 60),
    Einstellung("df_fase", "Je Fase/Radius/Absatz [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 0.05, 0, 60),
    Einstellung("df_aufspannen_fraesen", "Fräsen: Aufspannen je Aufspannung und Stück [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 1.0, 0, 60),
    Einstellung("df_angetrieben", "Drehmaschine mit angetriebenen Werkzeugen (Querbohrung, Schlüsselfläche)", "Dreh-/Frästeil-Richtpreis",
                "auswahl", "ja", auswahl="janein"),
    Einstellung("df_mindestzeit", "Mindestzeit je Stück [min]", "Dreh-/Frästeil-Richtpreis", "zahl", 0.5, 0, 60),
    Einstellung("df_verschnitt", "Materialzuschlag (Stangenrest, Sägeverlust)", "Dreh-/Frästeil-Richtpreis", "anteil", 0.05, 0, 5),
    Einstellung("df_aufschlag", "Aufschlag des Lieferanten (Gewinn)", "Dreh-/Frästeil-Richtpreis", "anteil", 0.15, 0, 5),
    Einstellung("df_max_d", "Machbarkeit: größter Drehdurchmesser [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 320.0, 0, 10000),
    Einstellung("df_max_l", "Machbarkeit: größte Drehlänge [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 1000.0, 0, 100000),
    Einstellung("df_fraes_x", "Machbarkeit: Verfahrweg Fräsen X [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 1000.0, 0, 100000),
    Einstellung("df_fraes_y", "Machbarkeit: Verfahrweg Fräsen Y [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 500.0, 0, 100000),
    Einstellung("df_fraes_z", "Machbarkeit: Verfahrweg Fräsen Z [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 500.0, 0, 100000),
    Einstellung("df_bohr_gelb", "Machbarkeit: Bohrung tiefer als × Ø = Mehraufwand", "Dreh-/Frästeil-Richtpreis", "zahl", 5.0, 0, 100),
    Einstellung("df_bohr_rot", "Machbarkeit: Bohrung tiefer als × Ø = Tieflochbohren", "Dreh-/Frästeil-Richtpreis", "zahl", 10.0, 0, 100),
    Einstellung("df_schlank_gelb", "Machbarkeit: Drehteil länger als × Ø = Reitstock", "Dreh-/Frästeil-Richtpreis", "zahl", 4.0, 0, 100),
    Einstellung("df_schlank_rot", "Machbarkeit: Drehteil länger als × Ø = Lünette/Langdreher", "Dreh-/Frästeil-Richtpreis", "zahl", 12.0, 0,
                100),
    Einstellung("df_tasche_gelb", "Machbarkeit: Tasche tiefer als × Fräser-Ø = langer Fräser", "Dreh-/Frästeil-Richtpreis", "zahl", 4.0, 0,
                100),
    Einstellung("df_tasche_rot", "Machbarkeit: Tasche tiefer als × Fräser-Ø = Sonderwerkzeug", "Dreh-/Frästeil-Richtpreis", "zahl", 8.0, 0,
                100),
    Einstellung("df_wand_min", "Machbarkeit: dünnste Wand [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 1.0, 0, 100),
    Einstellung("df_radius_min", "Machbarkeit: kleinster Innenradius ohne Erodieren [mm]", "Dreh-/Frästeil-Richtpreis", "zahl", 0.5, 0, 100),
    Einstellung("df_schnittwerte", "Schnittwerte je Werkstoffgruppe (eine Zeile je Gruppe, mit ; getrennt; erste "
                "passende Erkennung gilt, * = Rückfall)", "Dreh-/Frästeil-Richtpreis", "mehrzeilig",
                SCHNITTWERTE_VORGABE),
    Einstellung("standard_maschine", "Standard-Maschine", "Angebot", "auswahl", "T03",
                auswahl="maschine"),
    Einstellung("standard_stange", "Standard-Stangenlänge [mm]", "Angebot", "ganz", 6000, 500, 20000),
    Einstellung("letzte_angebotsnummer", "Letzte Angebotsnummer", "Angebot", "text", "A-2026-0001"),
    Einstellung("auftrag_letzte_nummer", "Letzte Auftragsnummer (AU-Jahr-Zähler)", "Angebot", "text", ""),
    Einstellung("flach_als", "STEP-Import: ebene flache Teile vorgeben als", "STEP-Import", "auswahl", FLACH_ALS[0],
                auswahl="flachals"),
    # Schweißbaugruppen (P6): a-Maß-Vorschlag für Kehlnaht-Kandidaten aus STEP, nur mit Häkchen im Editor
    Einstellung("schweiss_a_regel", "Schweißbaugruppen: a-Maß-Regel, a = Faktor × kleinere Wanddicke (Vorschlag)",
                "Schweißbaugruppen", "zahl", 0.7, 0.1, 2),
    Einstellung("schweiss_a_min", "Schweißbaugruppen: a-Maß-Regel mindestens [mm] (EN 1993-1-8: 3 mm, höchstens die "
                "dünnere Wand; 0 = aus)", "Schweißbaugruppen", "zahl", 3.0, 0, 10),
    # Spalt zwischen zwei Teilen (Patrick 26.10.2026): bis step_naht_spalt noch Naht und Gravur aus dem STEP, über
    # schweiss_spalt_max eine Warnung „Konstruktion prüfen“
    Einstellung("step_naht_spalt", "STEP-Import: Spalt zwischen zwei Teilen bis [mm] gilt noch als Schweißstoß (Naht "
                "und Gravur)", "STEP-Import", "zahl", 3.0, 0, 10),
    # Schnitt „auf 0“ (Patrick 25.11.2026, Transportschiene): endet ein Schnitt genau in der Ebene einer Innenwand,
    # wird er so weit vor der Wand gemessen; bewusste Ausnahme von „Konturen 100 % wie STEP“, am Teil als Hinweis
    Einstellung("step_null_aufmass", "STEP-Import: Schnitt auf 0: Aufmaß [mm] (Schnitt genau in der Ebene der "
                "Innenwand; 0 = wie STEP, nur Hinweis)", "STEP-Import", "zahl", 0.1, 0, 2),
    Einstellung("schweiss_spalt_max", "Schweißbaugruppen: Warnung, wenn der Spalt einer Naht größer ist als [mm]",
                "Schweißbaugruppen", "zahl", 2.0, 0, 10),
    # Vorkalkulation (vorkalk.py): Stundensätze der vorgeschlagenen Arbeitsgänge
    Einstellung("schweiss_vk_satz", "Schweißbaugruppen: Stundensatz für Rüsten, Positionieren und Wenden",
                "Schweißbaugruppen", "auswahl", "Schweißen", auswahl="zusatzsatz"),
    Einstellung("schweiss_vk_satz_nacharbeit", "Schweißbaugruppen: Stundensatz für Verputzen und Schleifen",
                "Schweißbaugruppen", "auswahl", "Schweißen", auswahl="zusatzsatz"),
    Einstellung("schweiss_vk_step", "Schweißbaugruppen: Vorkalkulation automatisch (Vorgabe je Baugruppe, auch beim "
                "STEP-Import: Nahtvorschläge, a-Maß nach Regel, Schweißen, Heften, Positionieren, Wenden, Verputzen, "
                "Rüsten)",
                "Schweißbaugruppen", "auswahl", "ja", auswahl="janein"),
    # Positionsgravur (gravur_text.py): Artikelnummer auf Bleche und Rohre gravieren, Höhe je Teil änderbar
    Einstellung("gravur_artikel", "Gravur: Artikelnummer auf Bleche und Rohre einer Schweißbaugruppe gravieren "
                "(Vorgabe des Häkchens im Baugruppen-Editor)", "Schweißbaugruppen", "auswahl", "nein", auswahl="janein"),
    Einstellung("gravur_schrifthoehe", "Gravur: Schrifthöhe der Artikelnummer [mm]", "Schweißbaugruppen", "zahl", 10.0,
                1, 200),
    # Patrick 19.11.2026: Artikelnummer automatisch platziert mit 3 mm Sicherheitsabstand zu anderen Konturen
    Einstellung("gravur_abstand", "Gravur: Sicherheitsabstand der automatisch platzierten Artikelnummer zu Konturen, "
                "Enden und Rand [mm]", "Schweißbaugruppen", "zahl", 3.0, 0, 50),
    # Plan W7 Stufe 1 (Patrick 26.10.2026: erst optional zum Testen): Neue Position aus dem Schriftfeld einer PDF
    Einstellung("pdf_zeichnung", "Testfunktion PDF-Zeichnungen: Neue Position „Aus PDF-Zeichnung“", "STEP-Import",
                "auswahl", "nein", auswahl="janein"),
    Einstellung("flachstahl_bis", "STEP-Import: Flachstahl bis Breite [mm] (breitere flache Teile sind Bleche)",
                "STEP-Import", "zahl", 150.0, 1, 10000),
    # Ordner, in dem der Dateidialog „STEP importieren …“ startet; leer = zuletzt benutzter STEP-Ordner
    Einstellung("step_ordner", "STEP-Import: Standardordner (leer = zuletzt benutzter Ordner)", "STEP-Import",
                "ordner",
                ""),
    # Ordner je Angebot (B3): Vorgabe für das Häkchen im STEP-Prüfdialog (Kopie in <Angebotsordner>\\STEP)
    Einstellung("step_kopieren", "STEP-Import: STEP-Dateien in den Ordner des Angebots kopieren (Vorgabe)",
                "STEP-Import", "auswahl", "nein", auswahl="janein"),
    # Übersicht vor dem Messen (CAD-Plan Paket 5): Baugruppen, Bauteile, Zukaufteile, geschätzte Messzeit
    Einstellung("step_vorschau", "STEP-Import: Übersicht vor dem Messen zeigen (ab 20 Körpern oder 30 s Messzeit)",
                "STEP-Import", "auswahl", "ja", auswahl="janein"),
    # Sofortige 3D-Vorschau (Patrick 01.12.2026, sofort3d.py): grobes Modell schon während der Messung, nur Darstellung
    Einstellung("step_3d_vorschau", "STEP-Import: 3D-Vorschau sofort zeigen, während gemessen wird, und Vorschaubilder "
                "neuer STEP-Dateien vorab rechnen (nur Darstellung, Werte kommen aus der Messung)", "STEP-Import", "auswahl", "ja", auswahl="janein"),
    Einstellung("step_vorschau_dienst", "STEP-Vorschau: Vorschau-Dienst nach dem ersten Klick 10 Minuten offen halten "
                "(nächstes 3D-Bild ohne Startzeit, rund 300 MB Arbeitsspeicher)", "STEP-Import", "auswahl", "ja",
                auswahl="janein"),
    # Schnellimport (Patrick 24.11.2026 „Schneidweg & Zusatzarbeiten ohne editierbare 3D-Geometrie“, schnellimport.py)
    Einstellung("step_importmodus", "STEP-Import: Importmodus als Vorgabe (vollständig oder Schnellkalkulation)",
                "STEP-Import", "auswahl", "vollständig", auswahl="importmodus"),
    Einstellung("step_importmodus_fragen", "STEP-Import: bei jedem Import nach dem Importmodus fragen", "STEP-Import",
                "auswahl", "ja", auswahl="janein"),
    # Vorbelegung im STEP-Prüfdialog für Rohre und Profile (nicht für Bleche); leer = keine Vorgabe
    # MAT-015 eigene Werkstoff-Gleichnamen für Mail-, Formular-, Stücklisten- und STEP-Erkennung (leer = eingebaute)
    Einstellung("werkstoff_gleichnamen", "Werkstoff-Gleichnamen, z. B. 1.4301 = V2A = A2; 1.0038 = RSt37-2 "
                "(leer = nur die eingebaute Liste)", "STEP-Import", "text", ""),
    # TRUMPF-Rohrprogramme einlesen (trumpf_programm.py, Patrick 20.11.2026)
    # Patrick 24.11.2026: Laser-an-Zeit der LST als reine Laserzeit, Verfahren/Drehen/Nebenzeit wie bisher dazu;
    # „ganz“ = ganze TRUMPF-Zeit je Teil als Schneidzeit von Hand (wie bis 0.9.466), „nein“ = alles berechnen
    Einstellung("trumpf_zeit", "TRUMPF-Programm: Laserzeit aus dem Programm (ja = Laser-an-Zeit als reine "
                "Laserzeit, Rest berechnet; ganz = ganze Programmzeit als Schneidzeit; nein = berechnen)",
                "STEP-Import", "auswahl", "ja", auswahl="trumpfzeit"),
    # Patrick 24.11.2026 (Entscheidung): „Laser-an-Zeit enthält alles“ – Einstiche stecken in der Programmzeit
    Einstellung("programmzeit_einstiche", "TRUMPF-Programm: Einstiche (enthalten = in der Laser-an-Zeit enthalten; "
                "eigen = eigener Posten, aus der Laser-an-Zeit herausgerechnet)", "STEP-Import",
                "auswahl", "enthalten", auswahl="programmeinstiche"),
    # Lernsystem L1 (produktion_lst.py): Ordner mit den gelaufenen LST-Programmen (mit Unterordnern)
    Einstellung("lst_ordner", "Maschinendaten: Ordner der gefertigten LST- und BPF-Dateien fürs Lernen (leer = aus)",
                "STEP-Import", "ordner", ""),
    Einstellung("step_werkstoff", "STEP-Import: Standard-Werkstoff für Rohre und Profile (leer = keiner)",
                "STEP-Import", "auswahl", "S235-10219", auswahl="werkstoff"),
    # Vorgabe im Bohrbild (Dialog Bohrungen prüfen) für Fließlochbohrungen aus dem STEP-Import
    Einstellung("fliessloch_laser", "STEP-Import: Flowdrill-Bohrung am Laser", "STEP-Import", "auswahl",
                FLIESSLOCH_LASER[0], auswahl="fliesslochlaser"),
    # Vorgabe für Bohrungen kleiner als 0,7 × Wandstärke (STEP-Import und alle Editoren): markieren + Bohren oder
    # den Ø trotzdem schneiden, ohne Bohren (bohrbild.SCHNEIDEN)
    Einstellung("bohren_laser", "Bohrung kleiner als 0,7 × Wandstärke am Laser", "STEP-Import", "auswahl",
                BOHREN_LASER[0], auswahl="bohrenlaser"),
    # Vorschläge für die Ausführung einer Bohrung (Bohrungen prüfen, Eigenschaft Ausführung in den Editoren;
    # Patrick 03.11.2026): Grenzen der Richtwerte, bohrbild.vorschlaege
    Einstellung("bohr_gewinde_gaenge", "Vorschlag Gewinde schneiden: trägt ab so vielen Gewindegängen in der Wand "
                "(Alu × 1,5)", "STEP-Import", "zahl", 3.0, 0.5, 20),
    Einstellung("bohr_flowdrill_min", "Vorschlag Flowdrill: ab Wandstärke [mm]", "STEP-Import", "zahl", 1.0, 0, 20),
    Einstellung("bohr_flowdrill_faktor", "Vorschlag Flowdrill: bis Wandstärke = Faktor × Gewinde-Nenn-Ø",
                "STEP-Import", "zahl", 0.5, 0.05, 5),
    # Teile mit diesen Wörtern im Bauteilnamen sind Normteile: im Prüfdialog abgewählt (importprofil.py)
    Einstellung("step_normteile", "Normteile: Begriffe im Bauteilnamen (mit ; getrennt)", "STEP-Import", "text",
                "ISO; DIN; Schraube; Mutter; Scheibe; Stift; Niet; Normteil"),
    # Paket 1 (Patrick 12.11.2026): eingebaute Begriffe (deutsch/englisch) und bekannte Normen, zukaufteile.py
    Einstellung("step_zukauf_begriffe", "Zukaufteile auch an eingebauten Begriffen und Normen erkennen (Schraube, "
                "washer, Niet, DIN 125 …)", "STEP-Import", "auswahl", "ja", auswahl="janein"),
    Einstellung("step_benennung", "Artikelnummer aus (Bauteilname, Dateiname oder beides)", "STEP-Import", "auswahl", BENENNUNGEN[0], auswahl="benennung"),
    # Messung (STEP-Import.exe): Prozesse, Zeitlimit je Körper, Zwischenspeicher; siehe step_einstellungen.py
    Einstellung("step_prozesse", "Messung: gleichzeitige Messprozesse (0 = automatisch, Kerne − 1)", "STEP-Import",
                "ganz", 0, 0, 64),
    Einstellung("step_zeitlimit", "Messung: Zeitlimit je Körper [s] (0 = ohne; länger = Körper vereinfacht gemessen)",
                "STEP-Import", "ganz", 600, 0, 3600),
    # CAD-Kern 3.0 (24.11.2026): Wahl „ja, mit gelesenen Körpern“ (step_lesecache, große Baugruppen lesen beim zweiten
    # Mal in Sekunden statt Minuten, alle Messprozesse rechnen bitgleich); Vorgabe laut Patrick 24.11.2026 21:53 UTC
    Einstellung("step_cache", "Messung: Zwischenspeicher (gleiche Datei nicht neu messen)", "STEP-Import", "auswahl",
                "ja, mit gelesenen Körpern", auswahl="stepcache"),
    Einstellung("step_cache_mb", "Messung: Zwischenspeicher höchstens [MB]", "STEP-Import", "ganz", 500, 10, 100000),
    # Abwicklungskern (Patrick 24.11.2026): Profil-Lage aus den Flächen statt vieler Schnitte, Endlinien offener Rohre
    # in der Abwicklung bereinigt; aus = bisherige Rechnung, vergleich = beide rechnen (Protokoll), an = neu mit Rückfall.
    # Vorgabe an: Patrick-Entscheidung 24.11.2026 21:47 UTC
    Einstellung("step_abwicklungskern", "Messung: Abwicklungskern (schnelle Rohrmessung; aus = bisher, vergleich = "
                "beide rechnen und protokollieren, an = neu mit automatischem Rückfall)", "STEP-Import", "auswahl",
                ABWICKLUNGSKERN[2], auswahl="abwicklungskern"),  # Vorgabe an (Patrick 24.11.2026)
    # Ende A/B aus der Geometrie (Patrick 29.11.2026 „Freigeben wie empfohlen“): geometrie = das aufwändigere Ende ist
    # Ende A, Ende B der Abschnittsschnitt, unabhängig von der Lage in der Datei; datei = wie bisher (kleinere Koordinate)
    Einstellung("step_enden", "Messung: Ende A/B (geometrie = aufwändigeres Ende ist Ende A, unabhängig von der Lage in "
                "der Datei; datei = wie bisher nach der Lage in der Datei)", "STEP-Import", "auswahl", STEP_ENDEN[1],
                auswahl="stependen"),
    # Toleranzen der Erkennung (Vorgaben = bisher feste Werte)
    Einstellung("step_tol_profil", "Toleranz Profil aus den Stammdaten ± [mm]", "STEP-Import", "zahl", 0.15, 0, 5),
    Einstellung("step_tol_gleich", "Toleranz gleiche Teile einer Baugruppe ± [mm]", "STEP-Import", "zahl", 0.2, 0, 5),
    Einstellung("step_tol_kernloch", "Toleranz Kernloch für Gewinde-Vorschlag ± [mm]", "STEP-Import", "zahl", 0.05, 0,
                1),
    # Gewindeerkennung G1 (18.12.2026): CAD-Gewindebohrung mit Kern-Ø D1 (M8: 6,647) enger als das Kernloch, damit
    # Durchgangslöcher (M6: 6,6) kein Gewinde-Vorschlag werden
    Einstellung("step_tol_d1", "Toleranz Kern-Ø D1 für Gewinde-Vorschlag ± [mm]", "STEP-Import", "zahl", 0.02, 0,
                1),
    Einstellung("biegerohr_faktor", "Biegerohr: Faktor neutrale Faser für die gestreckte Länge (1,0 = Rohrmitte)",
                "STEP-Import", "zahl", 1.0, 0.5, 1.5),
    Einstellung("knick_z", "Knickrahmen: Knickzugabe je Knick [mm] (+ = Rohr länger)", "Knickrahmen", "zahl", 0.0,
                -20, 20),
    Einstellung("knick_freistich", "Knickrahmen: Freistich-Ø an den Spitzen des V [mm] (0 = ohne)", "Knickrahmen",
                "zahl", 0.0, 0, 20),
    Einstellung("knick_k", "Knickrahmen: K-Faktor der Stegwand (0,5 = Wandmitte)", "Knickrahmen", "zahl", 0.5, 0.1,
                1),
    Einstellung("steck_anzahl", "Steckverbindung: Nasen je Verbindung (1, 2 oder 4)", "Steckverbindung", "ganz", 2,
                1, 4),
    Einstellung("steck_nase_min", "Steckverbindung: Nasenbreite mindestens [mm] (Vorgabe halbe Wandbreite)",
                "Steckverbindung", "zahl", 10.0, 1, 100),
    Einstellung("steck_nase_rand", "Steckverbindung: Abstand der Nase zum Eckradius je Seite [mm] (größte Nase = "
                "gerade Wandfläche − 2 × Wert)", "Steckverbindung", "zahl", 2.0, 0, 50),
    Einstellung("steck_spiel", "Steckverbindung: Spiel je Seite im Schlitz [mm]", "Steckverbindung", "zahl", 0.1, 0,
                2),
    Einstellung("steck_ueberstand", "Steckverbindung: Überstand der Nase über die Aufnahme [mm]", "Steckverbindung",
                "zahl", 0.0, 0, 20),
    # Montagemarke (Plan Baugruppen automatisch A4, Patrick 25.10.2026 „4a“: Zahl je Verbindung, Vorgabe aus)
    Einstellung("steck_marke", "Steckverbindung: neue Verbindungen bekommen eine Montagemarke (Zahl als Gravur an "
                "Schlitz und Nase)", "Steckverbindung", "auswahl", "nein", auswahl="janein"),
    Einstellung("step_flach_laenge", "Experte: Flachstahl ab Länge × Breite", "STEP-Import", "zahl", 3.0, 1, 100),
    Einstellung("step_gekantet_anteil", "Experte: gekantetes Blech statt Profil, wenn Volumen unter Anteil von Querschnitt × Länge", "STEP-Import",
                "anteil", 0.85, 0.1, 1),
    # Zahlungsbedingungen neuer Angebote, wenn der Kunde keine eigenen hat. Skonto wird in den Preis eingerechnet.
    Einstellung("skonto", "Skonto [%]", "Angebot", "zahl", 2.0, 0, 20),
    Einstellung("skonto_tage", "Skontofrist [Tage]", "Angebot", "ganz", 10, 0, 365),
    Einstellung("zahlungsziel", "Zahlungsziel netto [Tage]", "Angebot", "ganz", 30, 0, 365),
    # Lieferzeit neuer Angebote (im Angebot änderbar); 'nur Text' + 'nach Absprache' entspricht dem bisherigen Satz
    Einstellung("lieferzeit_art", "Lieferzeit neuer Angebote: Angabe als", "Angebot", "auswahl", "nur Text",
                auswahl="lieferzeitart"),
    Einstellung("lieferzeit_wert", "Lieferzeit neuer Angebote: Wert (Arbeitstage, Wochen, KW/Jahr oder Datum)",
                "Angebot", "text", ""),
    Einstellung("lieferzeit_zusatz", "Lieferzeit neuer Angebote: Freitext", "Angebot", "text", "nach Absprache"),
    # Zusatzarbeiten flexibel (Patrick 23.11.2026, zusatz_global.py): Vorgabe für Angebote ohne eigene Wahl
    Einstellung("zusatz_darstellung", "Zusatzarbeiten im Kundenangebot", "Angebot", "auswahl", "zusammengefasst",
                auswahl="zusatzdarstellung"),
    # Patrick 23.11.2026: freie allgemeine Zusatzarbeiten ohne eigene Zeit bekommen Zeit = Kosten (ohne Kosten: Preis)
    # je Einheit ÷ Stundensatz; nur Anzeige/Summe Zeit, ändert keinen Preis. 0 = keine Zeit aus dem Preis
    # Plan Gewinde mit Zeiten (Patrick 16.12.2026, gewinde.py): Zeit je Gewinde nur für Zeiten, Auslastung und
    # Arbeitsvorbereitung (nie im Preis). Vorgaben sind Annahmen, mit gestoppten Zeiten anpassen.
    Einstellung("gewinde_zeiten", "Gewindezeiten berechnen (nur Zeiten, nicht im Preis)", "Gewinde", "auswahl", "ja",
                auswahl="janein"),
    Einstellung("gewinde_verfahren", "Gewinde ohne Bohrbild (von Hand, Zeichnung): Verfahren", "Gewinde", "auswahl",
                "schneiden", auswahl="gewindeverfahren"),
    Einstellung("gewinde_grund_schneiden", "Grundzeit je Gewinde schneiden [s] (Ansetzen, Ausrichten)", "Gewinde",
                "zahl", 8.0, 0, 600),
    Einstellung("gewinde_grund_formen", "Grundzeit je Gewinde formen [s] (nach Flowdrill)", "Gewinde", "zahl", 6.0, 0,
                600),
    Einstellung("gewinde_kragen", "Gewindelänge formen = Wand × Kragenfaktor (Flowdrill)", "Gewinde", "zahl", 2.0, 1,
                10),
    Einstellung("gewinde_faktor_edelstahl", "Werkstofffaktor Edelstahl", "Gewinde", "zahl", 1.6, 0.1, 10),
    Einstellung("gewinde_faktor_alu", "Werkstofffaktor Aluminium", "Gewinde", "zahl", 0.7, 0.1, 10),
    Einstellung("gewinde_ruest_min", "Rüstzeit Gewinde je Position [min] (0 = aus)", "Gewinde", "zahl", 0.0, 0, 600),
    Einstellung("zeit_bohren_grund", "Bohren: Grundzeit je Stück [s]", "Gewinde", "zahl", 6.0, 0, 600),
    Einstellung("zeit_bohren_vorschub", "Bohren: Vorschub [mm/min]", "Gewinde", "zahl", 150.0, 1, 5000),
    Einstellung("zeit_senken_grund", "Senken: Zeit je Stück [s]", "Gewinde", "zahl", 8.0, 0, 600),
    Einstellung("zeit_flowdrill_grund", "Flowdrill: Grundzeit je Stück [s]", "Gewinde", "zahl", 5.0, 0, 600),
    Einstellung("zeit_flowdrill_vorschub", "Flowdrill: Vorschub [mm/min]", "Gewinde", "zahl", 200.0, 1, 5000),
    Einstellung("zeit_einniet_grund", "Einnietmuttern: Zeit je Stück [s]", "Gewinde", "zahl", 10.0, 0, 600),
    Einstellung("zeit_reiben_grund", "Reiben: Grundzeit je Stück [s]", "Gewinde", "zahl", 6.0, 0, 600),
    Einstellung("zeit_reiben_vorschub", "Reiben: Vorschub [mm/min]", "Gewinde", "zahl", 150.0, 1, 5000),
    Einstellung("zusatz_stundensatz", "Zusatzarbeiten: Stundensatz für die Zeit [€/h]", "Angebot", "zahl", 60.0, 0,
                1000),
    # zusammengefasst: „inkl. …“ im Positionstext (wie bisher); detailliert: Aufstellung je Position mit Menge,
    # Einheitspreis und Gesamt; nur Gesamtpreis: keine Zusatzarbeiten im Text. Je Angebot im Reiter änderbar
    # Patrick 28.10.2026: einmal optimierte Angebote nicht mehr löschbar (Positionen schon; der Admin darf löschen).
    # Vorgabe aus; „von Hand“ zählt nur F9/Optimieren, nicht das automatische Optimieren der Entwürfe
    Einstellung("loeschschutz", "Löschschutz: optimierte Angebote nicht löschbar (immer = auch automatisch "
                "optimierte)", "Angebot", "auswahl", LOESCHSCHUTZ_AUS, auswahl="loeschschutz"),
    # Zeitraum der Angebotsliste (Patrick 29.10.2026, nur dieser Arbeitsplatz): ältere Angebote ausblenden; offene
    # Wiedervorlagen, nicht versendete Aufträge und geöffnete bleiben, die Suche findet alle
    Einstellung("angebote_zeitraum", "Angebotsliste: Zeitraum (Angebote mit Datum oder Änderung in den letzten Tagen)",
                "Angebot", "auswahl", "150 Tage", auswahl="zeitraum"),
    # Plan Arbeitsabläufe W1: Entwürfe bis zu so vielen Positionen nach jeder Änderung selbst optimieren
    Einstellung("auto_optimieren_bis", "Automatisch optimieren: Entwürfe bis Positionen (0 = aus)", "Angebot", "ganz",
                100, 0, 10000),
    # Angebots-Check (Plan A2): Warnung, wenn der Gewinn unter diesem Anteil am Verkaufspreis liegt
    # OFFER-021 (Patrick 12.11.2026): offene Fragen einer Position nur in die Rückfrage, wenn sich die Antworten im
    # Preis um mindestens diesen Anteil unterscheiden (rueckfrage_wirkung.py)
    Einstellung("rueckfrage_schwelle", "Rückfrage: offene Frage nur ab diesem Preisunterschied der Antworten", "Angebot",
                "anteil", 0.03, 0, 1),
    Einstellung("mindestmarge", "Angebots-Check: Mindestmarge (Gewinn am Warenwert ohne Fracht und Skonto, 0 = aus)", "Angebot", "anteil",
                0.0, 0, 1),
    # Master-Prompt Angebotserstellung (Patrick 21.11.2026, Punkt 4): Zielmarge für die Preisleiter und die Ampel
    Einstellung("zielmarge", "Angebots-Check: Zielmarge (Marge vom Warenwert, die ein Angebot erreichen soll, 0 = aus)",
                "Angebot", "anteil", 0.0, 0, 1),
    # Angebotswesen P1 (Patrick 20.11.2026): Mindestmarge als Preisuntergrenze jeder Staffel (Anhebung als eigener Posten)
    Einstellung("mindestmarge_staffel", "Staffeln: Preis auf die Mindestmarge anheben", "Angebot", "auswahl", "ja",
                auswahl="janein"),
    # Plan Kalkulation 11.11.2026 A1 (preisluecke.py): Warnung, wenn ein Profil ohne eigenen Preis mit dem Tonnenpreis
    # um mehr als diesen Anteil billiger rechnet als ein ähnliches Profil mit Preis
    Einstellung("preisluecke_schwelle", "Angebots-Check: Preislücke beim Tonnenpreis ab [%] (0 = aus)", "Angebot",
                "zahl", 10.0, 0, 100),
    # Roadmap Kalkulation Phase 1, MAT-009 (preisalter.py): Hinweis, wenn ein Materialpreis aus 'Preise' oder
    # 'Lieferlängen' älter ist als so viele Tage (nach „Gültig ab“; ohne Datum kein Hinweis)
    Einstellung("preisalter_tage", "Angebots-Check: Materialpreis alt ab [Tage] (0 = aus)", "Angebot", "ganz", 30, 0,
                3650),
    # Angebotsvergleich (Plan CSV-Angebotsvergleich 30.10.2026, 5a): Position markiert ab dieser Abweichung des
    # Stückpreises oder des Positionspreises (0 = dieses Merkmal aus)
    Einstellung("vergleich_schwelle_anteil", "Angebotsvergleich: markieren ab Abweichung Stückpreis (0 = aus)",
                "Angebot", "anteil", 0.05, 0, 1),
    Einstellung("vergleich_schwelle_eur", "Angebotsvergleich: markieren ab Abweichung je Position [€] (0 = aus)",
                "Angebot", "zahl", 50.0, 0, 1000000),
    # Standard-Staffeln (Plan Arbeitsabläufe W3): Faktoren auf die Bestellmenge, angelegt per Knopf
    Einstellung("staffeln_standard", "Standard-Staffeln: Faktoren auf die Bestellmenge, z. B. 1; 2; 5 (leer = aus)",
                "Angebot", "text", "1; 2; 5"),
    Einstellung("briefkopf_1", "Briefkopf Zeile 1 (Firma)", "Angebots-PDF", "text", "Firmenname"),
    # intern weitergeleitete Anfrage-Mails erkennen (Patrick 31.10.2026, F1 a): zusätzlich zu Briefkopf, Benutzer-E-Mail
    # und den Adressen der Arbeitsplätze im gemeinsamen Ordner
    Einstellung("eigene_domains", "Weitere eigene E-Mail-Domains (z. B. firma-gruppe.de; mehrere mit Komma)",
                "Angebots-PDF", "text", ""),
    Einstellung("briefkopf_2", "Briefkopf Zeile 2", "Angebots-PDF", "text", "Straße Nr."),
    Einstellung("briefkopf_3", "Briefkopf Zeile 3", "Angebots-PDF", "text", "PLZ Ort"),
    Einstellung("briefkopf_4", "Briefkopf Zeile 4", "Angebots-PDF", "text", "Telefon / E-Mail"),
    # Bild als Base64-PNG in der Datendatei (wandert mit Sicherung und Export mit); leer = ohne Logo
    Einstellung("logo", "Firmenlogo (rechts oben im Angebot)", "Angebots-PDF", "bild", ""),
    Einstellung("mwst", "MwSt.-Satz", "Angebots-PDF", "anteil", 0.19, 0, 1),
    Einstellung("gueltigkeit", "Gültigkeit [Tage]", "Angebots-PDF", "ganz", 30, 0, 3650),
    # Roadmap Kalkulation Phase 1 (12.11.2026), alle leer/nein = wie bisher:
    # OFFER-018 kürzere Gültigkeit je Werkstoff-Kategorie, z. B. „Edelstahl 14; Aluminium 21“ (die kürzeste gilt)
    Einstellung("gueltigkeit_kategorie", "Gültigkeit je Werkstoff-Kategorie, z. B. Edelstahl 14; Aluminium 21 "
                "(leer = überall die Gültigkeit oben)", "Angebots-PDF", "text", ""),
    # OFFER-017 Anhebung auf den Mindestauftragswert als eigene Zeile „Mindermengenzuschlag“
    Einstellung("mindermenge_zeile", "Mindestauftragswert als eigene Zeile „Mindermengenzuschlag“ zeigen",
                "Angebots-PDF", "auswahl", "nein", auswahl="janein"),
    # C-2026-007 P5: Alternativpositionen (10A, 10B …) im Angebots-PDF, nie in der Angebotssumme
    Einstellung("pdf_alternativen", "Alternativpositionen im Angebot zeigen", "Angebots-PDF", "auswahl",
                "unter der Hauptposition", auswahl="altdarstellung"),
    # OFFER-020 Zeile „Bearbeitung: Gehrung 45°, 6 × Bohrung …“ aus den Merkmalen im Angebotstext jeder Position
    Einstellung("angebotstext_bearbeitung", "Angebotstext: Bearbeitung aus den Merkmalen nennen (Gehrung, Bohrungen, "
                "Konturen)", "Angebots-PDF", "auswahl", "nein", auswahl="janein"),
    # OFFER-005 Preisaufteilung je Stück im Angebots-PDF (Material, Bearbeitung, Fracht), Vorgabe aus
    Einstellung("preis_aufteilung", "Angebot: Preisaufteilung je Stück nennen (Material, Bearbeitung)", "Angebots-PDF",
                "auswahl", "nein", auswahl="janein"),
    # OFFER-010 Text unter Positionen aus dem STEP-Import, die noch gelb (ungeprüft) bzw. vereinfacht gemessen sind
    Einstellung("vorbehalt_ungeprueft", "Text bei ungeprüften STEP-Teilen, z. B. „Preis unter Vorbehalt der "
                "Zeichnungsprüfung“ (leer = aus)", "Angebots-PDF", "text", ""),
    # Roadmap Kalkulation Phase 2 (13.11.2026), 0 bzw. leer = wie bisher: OFFER-003 Teilbestell-Risiko (jede Position
    # bzw. jeder Satz zusätzlich allein gerechnet, Hinweis im Angebots-Check ab der Schwelle; teilbestellung.py)
    Einstellung("teilbestell_schwelle", "Teilbestell-Risiko im Angebots-Check ab [%] (allein bestellt teurer; 0 = aus)",
                "Angebots-PDF", "zahl", 0.0, 0, 1000),
    Einstellung("teilbestell_text", "Text „Vorbehalt bei Teilbestellung“ im Angebot (leer = Standardtext)",
                "Angebots-PDF", "text", ""),
    # Paket 2b Material (13.11.2026), Vorgabe aus: MAT-013 Mehrmenge bis zur Mindestabnahme in den Preis (nein = nur
    # Hinweis im Angebots-Check), MAT-019 Gewicht aus STEP-Volumen gegen gerechnetes Gewicht, PART-013 EK-Preissprung
    Einstellung("mindestabnahme_kosten", "Mindestabnahme des Lieferanten: Mehrstangen in den Preis rechnen "
                "(nein = nur Hinweis im Angebots-Check)", "Angebot", "auswahl", "nein", auswahl="janein"),
    Einstellung("step_gewicht_abweichung", "Angebots-Check: Gewicht aus STEP-Volumen weicht ab um mehr als [%] "
                "(0 = aus, z. B. 15)", "Angebot", "zahl", 0.0, 0, 1000),
    Einstellung("zukauf_preissprung", "Zukauf: Hinweis bei EK-Preissprung über [%] (0 = aus, z. B. 10)", "Angebot",
                "zahl", 0.0, 0, 1000),
    # Online-Preise der Lieferanten (18.11.2026, onlinepreise.py): ab wann ein Abruf als veraltet gilt und ab welcher
    # Änderung ein Preis als ungewöhnlich markiert wird
    Einstellung("online_veraltet_tage", "Online-Preise: veraltet nach [Tage]", "Angebot", "ganz", 7, 1, 3650),
    Einstellung("online_sprung", "Online-Preise: ungewöhnliche Preisänderung ab [%] (0 = aus)", "Angebot", "zahl",
                10.0, 0, 1000),
    # OFFER-015 englisches Angebot (Paket 2e, 13.11.2026), leer = deutscher Text bzw. nur eingebaute Wörter
    Einstellung("bedingungen_en", "Bedingungen auf Englisch (englisches Angebot; leer = deutscher Text)",
                "Angebots-PDF", "mehrzeilig", ""),
    Einstellung("ab_text_en", "Auftragsbestätigung auf Englisch: Text über den Positionen (leer = deutscher Text)",
                "Angebots-PDF", "mehrzeilig", ""),
    Einstellung("englisch_woerter", "Eigene Übersetzungen für englische Angebote (Deutsch = English; …)",
                "Angebots-PDF", "mehrzeilig", ""),
    Einstellung("bedingungen", "Bedingungen", "Angebots-PDF", "mehrzeilig",
                "Lieferzeit nach Absprache. Preise in Euro zuzüglich Mehrwertsteuer."),
    # Auftragsbestätigung (Plan 29.10.2026 1c): Nummer wie das Angebot oder eigener Nummernkreis AB-2026-00001
    Einstellung("ab_nummer", "Auftragsbestätigung: Nummer", "Angebots-PDF", "auswahl", "wie Angebot",
                auswahl="abnummer"),
    # Vorschau vor dem Speichern von Angebot und Auftragsbestätigung (PDF-Design 12.11.2026, F4)
    Einstellung("pdf_vorschau", "Vorschau vor dem Speichern (Angebot, Auftragsbestätigung)", "Angebots-PDF",
                "auswahl", "ja", auswahl="janein"),
    # Angebotsakte (18.11.2026): beim Angebots-PDF die Akte (Kunden- und internes Dokument) still erneuern, wenn
    # sich die Kalkulation seit der letzten Akte geändert hat
    # Angebotswesen P3 (20.11.2026): Satz zu den AGB am Ende des Kundenangebots der Angebotsakte (leer = keiner)
    Einstellung("agb_hinweis", "Angebotsakte: Hinweis auf die AGB im Kundenangebot (leer = keiner)", "Angebots-PDF",
                "text", "Es gelten unsere Allgemeinen Geschäftsbedingungen."),
    Einstellung("akte_automatisch", "Angebotsakte mit dem Angebots-PDF erneuern", "Angebots-PDF", "auswahl", "ja",
                auswahl="janein"),
    Einstellung("ab_text", "Auftragsbestätigung: Text über den Positionen", "Angebots-PDF", "mehrzeilig",
                "Vielen Dank für Ihren Auftrag. Wir bestätigen ihn zu den folgenden Preisen und Bedingungen."),
    # Materialanfrage per Outlook: Vorlagen mit Platzhaltern, Signatur
    Einstellung("anfrage_betreff", "Materialanfrage: Betreff", "Materialanfrage", "text",
                "Materialanfrage zu Angebot {angebot}"),
    Einstellung("anfrage_text", "Materialanfrage: Text der E-Mail", "Materialanfrage", "mehrzeilig",
                "Sehr geehrte Damen und Herren,\n\nbitte senden Sie uns ein Angebot für folgendes Material "
                "(unser Angebot {angebot}):\n\n{positionen}\n\nBitte mit Preis, Lieferzeit und Angabe der "
                "Lieferlänge."),
    # Materialbestellung beim gewählten Lieferanten (Automationen 03.11.2026, Vorschlag 8)
    Einstellung("bestellung_betreff", "Materialbestellung: Betreff", "Materialanfrage", "text",
                "Bestellung Material zu Auftrag {angebot}"),
    Einstellung("bestellung_text", "Materialbestellung: Text der E-Mail", "Materialanfrage", "mehrzeilig",
                "Sehr geehrte Damen und Herren,\n\nhiermit bestellen wir zu Ihrem Angebot folgendes Material "
                "(unser Auftrag {angebot}):\n\n{positionen}\n\nBitte bestätigen Sie uns den Liefertermin."),
    Einstellung("anfrage_outlook_signatur", "Materialanfrage: Signatur aus Outlook verwenden", "Materialanfrage",
                "auswahl", "ja", auswahl="janein"),
    Einstellung("anfrage_signatur", "Materialanfrage: eigene Signatur (E-Mail-Datei; leer = Briefkopf)",
                "Materialanfrage", "mehrzeilig", ""),
    # Interner Einkauf als Empfänger der Materialanfrage (Patrick 13.11.2026): verteilt die Anfragen weiter
    Einstellung("einkauf_email", "Interner Einkauf: E-Mail-Adresse Rohr und übriges Material (leer = nicht als "
                "Empfänger anbieten)", "Materialanfrage", "text", ""),
    Einstellung("einkauf_blech_email", "Interner Einkauf: E-Mail-Adresse Blech (leer = alles an die Adresse oben)",
                "Materialanfrage", "text", ""),
    Einstellung("einkauf_name", "Interner Einkauf: Name in der Empfängerliste", "Materialanfrage", "text",
                "Interner Einkauf"),
    Einstellung("einkauf_anrede", "Interner Einkauf: Anrede", "Materialanfrage", "text", "Hallo zusammen"),
    # Angebot per E-Mail an den Kunden (Vorschlag V1, 31.10.2026, angebot_mail.py): Vorlagen mit Platzhaltern
    Einstellung("angebot_mail_betreff", "Angebot per E-Mail: Betreff",
                "Angebot per E-Mail", "text", "Angebot {angebot}{referenz}"),
    Einstellung("angebot_mail_text", "Angebot per E-Mail: Text", "Angebot per E-Mail", "mehrzeilig",
                "{anrede}\n\nvielen Dank für Ihre Anfrage. Anbei erhalten Sie unser Angebot {angebot}{referenz}.\n\n"
                "Das Angebot gilt bis {gueltig}. Für Rückfragen stehen wir Ihnen gerne zur Verfügung.\n\n"
                "Mit freundlichen Grüßen"),
    # Automationen im Arbeitsablauf (Patrick 03.11.2026 „Alle Empfehlungen“, automatik.py)
    Einstellung("anfrage_frist", "Anfrage-Ampel: Anfrage beantworten in [Arbeitstagen] (0 = aus; je Kunde in den "
                "Kundenvorgaben)", "Automatik", "ganz", 2, 0, 60),
    Einstellung("anfragen_nachfassen_tage", "Anfragen: Rückfrage an den Kunden nachfassen nach [Arbeitstagen] ohne "
                "Antwort (0 = aus)", "Automatik", "ganz", 3, 0, 30),
    # Vorschläge 11.11.2026 V2/V3 (vertrieb.py)
    Einstellung("anfragen_sortierung", "Anfrage-Karte: offene Anfragen sortieren nach", "Automatik", "auswahl",
                "Dringlichkeit", auswahl="anfragensortierung"),
    Einstellung("stille_kunden", "Startseite: Stammkunden melden, die viel länger als sonst nicht bestellt haben",
                "Automatik", "auswahl", "ja", auswahl="janein"),
    Einstellung("anfrage_zuweisen", "Neue Anfragen automatisch zuweisen (gemeinsamer Ordner)", "Automatik", "auswahl", "ja", auswahl="janein"),
    Einstellung("angebot_automatik", "Nach dem Import automatisch ergänzen (Maschine, Lieferzeit, Mail)", "Automatik", "auswahl", "ja", auswahl="janein"),
    Einstellung("anfrage_vormessen", "Neue Anfragen im Hintergrund vormessen (Teile, Profile, Richtpreis)",
                "Automatik", "auswahl", "ja", auswahl="janein"),
    # Patrick 17.11.2026: Mails nur mit PDF, nur DXF oder ohne Anhang trotzdem als Anfrage (anfrage_ohne_step.py)
    Einstellung("anfragen_ohne_step", "Anfragen ohne STEP (nur PDF, DXF, ohne Anhang) in die Liste und als Angebot "
                "ohne Positionen", "Automatik", "auswahl", "ja", auswahl="janein"),
    Einstellung("preiswaechter_schwelle", "Preiswächter: offene Angebote melden ab Abweichung", "Automatik",
                "anteil", 0.03, 0, 1),
    Einstellung("nachkalk_schwelle", "Nachkalkulation: vorbelegte Aufträge zum Prüfen zeigen ab Abweichung",
                "Automatik", "anteil", 0.10, 0, 1),
    Einstellung("auftrag_schritte", "Auftrag starten: Schritte beim Beauftragen (gemerkt je Arbeitsplatz)",
                "Automatik", "text", "ab werkstatt material"),
    # Nachfassen verschickter Angebote (Plan A9): Wiedervorlage nach Tagen ohne Entscheidung
    Einstellung("nachfassen_tage", "Nachfassen: Wiedervorlage nach Tagen ohne Entscheidung (0 = aus)", "Nachfassen",
                "ganz", 10, 0, 365),
    # je Angebot ein Ordner darin (angebotsordner.py): '2026-00042 Kunde', Fassungen als 'Fassung 2'
    Einstellung("ablageordner", "Ablageordner (leer = Ordner 'Angebote' neben dem Programm)", "Ablage", "ordner", ""),
    # Dokumentenablage nach PPEASE-Angebotsnummer (Patrick 19.11.2026, ppease_ablage.py): eigener Hauptordner (lokal,
    # Netzlaufwerk, NAS, \\SERVER\Freigabe) mit Ordnern je PPEASE-Angebot; gilt für alle Arbeitsplätze
    # Name des ERP-Systems (Patrick 30.11.2026, erp.py): im Programm allgemein „ERP“, eigener Name z. B. „PPEASE“
    Einstellung("erp_name", "ERP-System: Name im Programm (leer = ERP, z. B. PPEASE)", "ERP-Ablage", "text", ""),
    Einstellung("ppease_ordner", "ERP-Ablage: Hauptordner (leer = noch nicht eingerichtet)", "ERP-Ablage",
                "ordner", ""),
    Einstellung("ppease_jahresordner", "ERP-Ablage: Jahresordner anlegen (2026\\2026-44327)", "ERP-Ablage",
                "auswahl", "nein", auswahl="janein"),
    Einstellung("ppease_ordnername", "ERP-Ablage: Name des Angebotsordners", "ERP-Ablage", "auswahl",
                "nur Nummer", auswahl="ppease_ordnername"),
    Einstellung("ppease_praefix", "ERP-Ablage: Vorsatz vor der Nummer (leer = Ordner heißt wie die Nummer)",
                "ERP-Ablage", "text", ""),
    Einstellung("ppease_nummer_muster", "ERP-Ablage: Muster der Angebotsnummer (regulärer Ausdruck, nur Hinweis)",
                "ERP-Ablage", "text", r"^\d{4}-\d{3,7}$"),
    Einstellung("ppease_kategorien", "ERP-Ablage: Unterordner (Zeile 1–8 = Angebot, Kalkulation, Schnittschema, "
                "Zeichnungen, 3D-Modelle, Materiallisten, Kundenunterlagen, Sonstige; weitere Zeilen = eigene)",
                "ERP-Ablage", "mehrzeilig", "01_Angebot\n02_Kalkulation\n03_Schnittschema\n04_Zeichnungen\n"
                "05_3D_Modelle\n06_Materiallisten\n07_Kundenunterlagen\n08_Sonstige_Dokumente"),
    # Anfrage-Ordner (Plan W6a): neue STEP-Anfragen erscheinen auf der Startseite (anfragen.py)
    Einstellung("anfrage_ordner", "Anfrage-Ordner (leer = aus)", "Ablage", "ordner", ""),
    # CSV-Export (Patrick 24.10.2026): zuletzt gewählter Zielordner, nur dieser Arbeitsplatz
    Einstellung("csv_ordner", "CSV-Export: zuletzt gewählter Ordner (leer = Ordner des Angebots)", "Ablage", "ordner",
                ""),
    # CSV-Export nach der PROfirst-Vorlage (Patrick 20.11.2026), „bisher“ = Format vom 23.10.2026
    Einstellung("csv_format", "CSV-Export: Format", "Ablage", "auswahl", "PROfirst", auswahl="csvformat"),
    # Supportpaket 23.11.2026: Satz als eine Zeile wie PROfirst (Vorlage 2613000575.CSV)
    Einstellung("csv_satz_zeile", "CSV-Export: jeden Satz als eine Zeile", "Ablage", "auswahl", "ja",
                auswahl="janein"),
    Einstellung("sicherung_ordner2", "Zweiter Sicherungsordner (leer = keiner, z. B. Netzlaufwerk oder USB-Stick)",
                "Ablage", "text", ""),
    # Supportpaket 09.12.2026 (Patrick: „Sicherungen nur die letzten 3 behalten sollte doch reichen“): 0 = gestaffelt
    # (7 Tage, 4 Wochen, 12 Monate), sonst so viele laufende und je Art geschützte Sicherungen; nur dieser Arbeitsplatz
    Einstellung("sicherungen_behalten", "Sicherungen behalten: so viele je Ordner (0 = gestaffelt: 7 Tage, 4 Wochen, "
                "12 Monate)", "Ablage", "ganz", 0, 0, 100),
    # Datenbank-Auftrag 19.11.2026, Schritt 4: Angebotsdokumente (Ablage) mit jeder Sicherung spiegeln
    Einstellung("sicherung_dokumente", "Angebotsdokumente (Ablage) mit jeder Sicherung sichern", "Ablage", "auswahl",
                "ja", auswahl="janein"),
    # Archiv alter Angebote (archiv.py, Vorschlag 5b 28.10.2026): Angebote älter als so viele volle Jahre
    Einstellung("archiv_jahre", "Archiv: archivierbar ab Alter in Jahren",
                "Ablage", "ganz", 2, 1, 20),
    # Datenschutz (datenschutz.py, Vorschlag S3a 02.11.2026): abgelehnte Angebote ab so vielen Jahren ohne Mail-Adressen
    Einstellung("datenschutz_jahre", "Datenschutz: abgelehnte Angebote nach so vielen Jahren anonymisieren "
                "(0 = aus)", "Ablage", "ganz", 0, 0, 30),
    Einstellung("profilformen", "Profilformen (eine je Zeile)", "Auswahllisten", "mehrzeilig",
                "\n".join(PROFILFORMEN)),
    Einstellung("kategorien", "Werkstoff-Kategorien (eine je Zeile)", "Auswahllisten", "mehrzeilig",
                "\n".join(KATEGORIEN)),
    # Frachtkosten (Reiter Frachtkosten → Historie und Einstellungen)
    Einstellung("absender_plz", "Absender-PLZ (Versandort)", "Frachtkosten", "text", ""),
    Einstellung("absender_land", "Absender-Land", "Frachtkosten", "text", "DE"),
    Einstellung("fracht_versandart", "Versandart für automatische Fracht", "Frachtkosten", "text", None),
    # Entfernung nach PLZ (Patrick 11.11.2026, entfernung.py): Straßen-km = Luftlinie × Umwegfaktor
    Einstellung("fracht_umwegfaktor", "Umwegfaktor Straße zu Luftlinie (Entfernung nach PLZ)", "Frachtkosten", "zahl",
                1.25, 1.0, 2.0),
    # Lieferdatum ab Werk und frei Haus (Patrick 10.11.2026, frachtzeit.py): Laufzeit, wenn der Tarif keine hat
    Einstellung("frachtzeit_inland", "Frachtlaufzeit Inland bis frei Haus [Arbeitstage]",
                "Frachtkosten", "ganz", 1, 0, 60),
    Einstellung("frachtzeit_ausland", "Frachtlaufzeit Ausland bis frei Haus [Arbeitstage]",
                "Frachtkosten", "ganz", 3, 0, 60),
    Einstellung("fracht_lht_standard", "Ladungsträger im Packvorschlag", "Frachtkosten", "auswahl", "EUR",
                auswahl="lht"),
    Einstellung("fracht_lht_langgut", "Ladungsträger für lange Teile (Langgut)", "Frachtkosten", "auswahl", "LG",
                auswahl="lht"),
    # Fracht + Verpackung 2.0 (Patrick 25.11.2026): Packmittelkosten aus der Packliste (Preis, Sicherung, Packzeit,
    # Aufsetzrahmen der Packmittel) statt der Tabelle Verpackung – nur für neu berechnete Fracht, Vorgabe aus.
    # Live-Preise über Schnittstellen (fracht_api.py) nur auf Knopfdruck und nur, wenn eingeschaltet (Vorgabe aus).
    # Packmittelmanagement (26.11.2026): Vorgabe ja, damit Tausch und nicht getauschte Packmittel automatisch in die
    # Kalkulation kommen; ohne Packmittelpreise gilt weiter die Tabelle Verpackung (nur neu berechnete Fracht).
    Einstellung("fracht_packmittel_kosten", "Verpackungskosten aus den Packmitteln der Packliste rechnen",
                "Frachtkosten", "auswahl", "ja", auswahl="janein"),
    # Seit 01.12.2026 ohne Wirkung: das Programm verbindet sich nicht mit dem Internet (fracht_api.GESPERRT).
    Einstellung("fracht_api_aktiv", "Live-Frachtpreise über Schnittstellen (abgeschaltet: keine Verbindung ins "
                "Internet)", "Frachtkosten", "auswahl", "nein", auswahl="janein"),
    # Versand und Palettenschein (Plan Palettenbegleitschein 24.10.2026): Paletten nach Gewicht und Packraum
    # (paletten.py, auch im Packvorschlag der Fracht), Feiertage für Arbeitstage, Arbeitsschritte des Scheins
    # Richtwerte Stückgut/Palettennetz (Recherche 24.10.2026): Europalette 1200 × 800, Eigenhöhe 144 mm, Nutzlast
    # 1.500 kg; Sammelgut meist bis 2,20 m und 1.200 kg je Vollpalette, stapelbar oft nur bis 1,20 m. Vorgabe nach
    # Patrick 24.10.: 1.200 mm und 1.500 kg, Positionen einzeln packen, angefangene Paletten zusammen, wenn Platz ist
    # Reiter Versand mit Palettenschein ein/aus (Patrick 25.10.): aus = Reiter, Menüeinträge „Palettenbegleitschein …“,
    # Hinweis bei Beauftragt und Anhang an die Werkstattpapiere ausgeblendet; gespeicherte Versanddaten bleiben
    Einstellung("versand_aktiv", "Reiter Versand und Palettenbegleitschein verwenden", "Versand", "auswahl", "ja",
                auswahl="janein"),
    # Materialbestand und Reststücke (Wettbewerbsvergleich P0-1, lager.py; Patrick 27.10.2026: Reststücke optional,
    # Vorgabe aus). Ohne 'lager_aktiv' kein Reiter Lager, Angebote wie bisher
    Einstellung("lager_aktiv", "Materialbestand verwenden (Reiter Lager)", "Lager und Fertigung", "auswahl", "nein",
                auswahl="janein"),
    # Plan PROfirst H3 (12.11.2026): Füllteile für freie Stangenenden, nur Vorschlag (fuellteile.py)
    Einstellung("fuellteile", "Füllteile auf Lager (je Zeile Artikel; Profil-ID; Werkstoff-ID; Länge; höchstens Stück)",
                "Lager und Fertigung", "mehrzeilig", ""),
    Einstellung("reste_aktiv", "Reststücke verwalten (lagern und wieder einplanen)", "Lager und Fertigung", "auswahl",
                "nein", auswahl="janein"),
    Einstellung("rest_min_laenge", "Reststücke: kürzester Rest, der ins Lager kommt [mm]", "Lager und Fertigung",
                "zahl", 500.0, 0, 20000),
    Einstellung("restwert_anteil", "Reststücke und Lagerstangen: Wert in Prozent des Materialpreises",
                "Lager und Fertigung", "anteil", 1.0, 0, 1),
    # Auftragsverwaltung (Plan Auftragsworkflow 13.11.2026, auftraege.py)
    Einstellung("auftraege_aktiv", "Seite Aufträge verwenden (Angebot in Auftrag übernehmen, Auftragsverwaltung)",
                "Lager und Fertigung", "auswahl", "ja", auswahl="janein"),
    Einstellung("auftrag_nach_beauftragt", "Nach „Beauftragt“ gleich in Auftrag übernehmen (Zusammenfassung zeigen)",
                "Lager und Fertigung", "auswahl", "ja", auswahl="janein"),
    # A-2026-004 Ergänzung A (Patrick 03.12.2026): bisher nur intern, jetzt auf der Seite Funktionen schaltbar
    Einstellung("rahmen_aktiv", "Seite Rahmenaufträge verwenden (Rahmenaufträge und Abrufe)", "Lager und Fertigung",
                "auswahl", "ja", auswahl="janein"),
    # Vorlage der Arbeitsgänge je Auftragsposition (Paket 3, auftrag_av.py): ein Schritt je Zeile
    Einstellung("produktionsschritte", "Produktionsschritte (Vorlage der Arbeitsgänge, ein Schritt je Zeile)",
                "Lager und Fertigung", "mehrzeilig", "Materialbereitstellung\nRohrlaser\nEntgraten\n"
                "Bohren / Nachbearbeitung\nSchweißbaugruppe\nMontage\nQualitätskontrolle\nVerpackung"),
    # Fertigungsstatus beauftragter Angebote (Wettbewerbsvergleich P1-6, fertigung.py)
    # CALC-009 (Roadmap Phase 2, 13.11.2026): Arbeitsplan je Position, 0 = aus
    Einstellung("liegezeit_tage", "Arbeitsplan: Liege- und Transportzeit zwischen zwei Arbeitsgängen [Arbeitstage] "
                "(0 = aus)", "Lager und Fertigung", "zahl", 0.0, 0, 30),
    Einstellung("fertigung_aktiv", "Reiter Fertigung verwenden (Status beauftragter Angebote)", "Lager und Fertigung",
                "auswahl", "ja", auswahl="janein"),
    Einstellung("fertigung_status", "Fertigungsstatus (je Zeile ein Status, in dieser Reihenfolge)",
                "Lager und Fertigung", "mehrzeilig", "Freigegeben\nArbeitsvorbereitung\nMaterial bereit\nIn Fertigung\n"
                "Fremdvergabe\nQualitätsprüfung\nFertig gemeldet"),
    # Etiketten mit QR-Code und Rückmeldung per Scan (Plan 29.10.2026 2a, etiketten.py)
    Einstellung("etikett_format", "Etiketten: Format", "Lager und Fertigung",
                "auswahl", "A4, 3 × 8 Etiketten (70 × 37 mm)",
                auswahl="etikettformat"),
    Einstellung("rueckmeldung_schritte", "Rückmeldung per Scan: Arbeitsschritte (eine Zeile je Schritt, der letzte "
                "= fertig)", "Lager und Fertigung", "mehrzeilig", "Geschnitten\nEntgratet\nVerpackt"),
    # Reklamationen (Plan 29.10.2026 2c, reklamation.py)
    Einstellung("reklamation_fehlerarten", "Reklamationen: Fehlerarten (eine Zeile je Fehlerart)",
                "Lager und Fertigung", "mehrzeilig", "Maß außerhalb der Toleranz\nKontur fehlt oder falsch\nGrat oder "
                "Schlacke\nOberfläche, Kratzer, Anlauffarben\nFalscher Werkstoff oder falsches Profil\nFalsche "
                "Menge\nTransportschaden\nSonstiges"),
    # Wochenauslastung je Maschine mit Schichtkalender (Plan 29.10.2026 2b, auslastung.py)
    Einstellung("schicht_stunden", "Auslastung: Stunden je Arbeitstag und Maschine (Maschine leer = dieser Wert)",
                "Lager und Fertigung", "zahl", 8.0, 0, 24),
    Einstellung("schicht_samstag", "Auslastung: Stunden am Samstag", "Lager und Fertigung", "zahl", 0.0, 0, 24),
    Einstellung("schicht_verfuegbar", "Auslastung: nutzbarer Anteil der Schichtzeit (Wartung, Störungen)",
                "Lager und Fertigung", "anteil", 0.85, 0.1, 1),
    Einstellung("betriebsruhe", "Auslastung: Betriebsruhe (Tage und Zeiträume, z. B. 24.12.2026-31.12.2026; "
                "02.10.2026)", "Lager und Fertigung", "text", ""),
    Einstellung("termin_material_tage", "Termin nach Auslastung: Material-Lieferzeit [Arbeitstage] (0 = vorrätig)",
                "Lager und Fertigung", "ganz", 3, 0, 120),
    # Eilzuschlag (Vorschlag K2, Patrick 02.11.2026): Vorschlag bei „Termin prüfen …“, wenn der Wunschtermin vor dem
    # frühesten freien Termin liegt; gilt erst, wenn er im Angebot übernommen ist
    # Angebotswesen P3 (20.11.2026): Preis des Angebots je Liefertermin im Kundenangebot der Angebotsakte
    # (termin_staffel.py), z. B. „1 Woche: +15; 3 Wochen: 0; 6 Wochen: -3“; leer = aus. Ändert keine Kalkulation.
    Einstellung("termin_staffel", "Termin-Staffel: Preis je Liefertermin (Termin: Zu-/Abschlag %; …, leer = aus)",
                "Kalkulation", "text", ""),
    Einstellung("eil_tage", "Eilzuschlag: Stufe 1 bis so viele Arbeitstage zu früh", "Kalkulation", "ganz", 2, 1, 60),
    Einstellung("eil_zuschlag_1", "Eilzuschlag Stufe 1 (auf die Fertigung)", "Kalkulation", "anteil", 0.15, 0, 5),
    Einstellung("eil_zuschlag_2", "Eilzuschlag Stufe 2 (mehr Arbeitstage zu früh)", "Kalkulation", "anteil", 0.30, 0,
                5),
    # Vorschläge vom 02.11.2026 (F/G/H/J): Preisschicht (preisschicht.py), Freigabe, Auslastung
    Einstellung("finanz_zins", "Finanzierung: Kalkulationszins p. a. (0 = aus)", "Kalkulation", "anteil", 0, 0, 1),
    Einstellung("runden_stueck", "Runden: Stückpreis aufwärts auf [€] (0 = aus)", "Kalkulation", "zahl", 0, 0, 1000),
    Einstellung("runden_gesamt", "Runden: Gesamtpreis aufwärts auf [€] (0 = aus, nur ohne Stückrundung)",
                "Kalkulation", "zahl", 0, 0, 100000),
    Einstellung("untergrenze_variabel", "Preisuntergrenze: variabler Anteil der Laserkosten (Strom, Gas, Verschleiß)",
                "Kalkulation", "anteil", 0.30, 0, 1),
    Einstellung("neuteil_zuschlag", "Neuteil-Zuschlag auf Material und Laser (0 = aus)", "Kalkulation", "anteil", 0,
                0, 2),
    Einstellung("freigabe_ab", "Vier-Augen-Freigabe ab Netto [€] (0 = aus)", "Kalkulation", "zahl", 0, 0, 100000000),
    # Plan PROfirst G5 (12.11.2026): Programm/Skript beim Beauftragen mit dem Fertigungsauftrag (JSON) als Parameter
    Einstellung("auftrag_skript", "Schnittstelle beim Beauftragen: Programm oder Skript (leer = aus)", "Kalkulation",
                "text", ""),
    Einstellung("freigabe_marge", "Vier-Augen-Freigabe unter Marge (0 = aus)", "Kalkulation", "anteil", 0, 0, 1),
    Einstellung("auslastung_hoch", "Gewinn nach Auslastung: Hinweis „voll“ ab Belegung", "Kalkulation", "anteil",
                0.90, 0, 5),
    Einstellung("auslastung_niedrig", "Gewinn nach Auslastung: Hinweis „Spielraum“ unter Belegung", "Kalkulation",
                "anteil", 0.50, 0, 5),
    # Prüfplan und Messprotokoll (Vorschlag S1, pruefplan.py)
    Einstellung("pruef_toleranz", "Prüfplan: Toleranzen", "Lager und Fertigung", "auswahl", "ISO 2768-m",
                auswahl="prueftoleranz"),
    Einstellung("erstmuster_preis", "Prüfplan: Preis Erstmusterprüfung je Angebot [€] (0 = nicht anbieten)",
                "Lager und Fertigung", "zahl", 85.0, 0, 100000),
    Einstellung("auslastung_vorlauf", "Auslastung: Laserzeit so viele Arbeitstage vor dem Liefertermin",
                "Lager und Fertigung", "ganz", 2, 0, 60),
    # Schnittstelle zur Rohrlaser Auslastung (Plan 11.11.2026, auslastung_austausch.py)
    Einstellung("auslastung_austausch", "Rohrlaser Auslastung: Aufträge automatisch übergeben und Rückmeldung lesen",
                "Lager und Fertigung", "auswahl", "ja", auswahl="janein"),
    Einstellung("auslastung_ordner", "Rohrlaser Auslastung: gemeinsamer Ordner (leer = Unterordner 'Auslastung')",
                "Lager und Fertigung", "ordner", ""),
    Einstellung("termin_aus_auslastung", "Liefertermin-Vorschlag nach dem Plan der Rohrlaser Auslastung (Rückmeldung "
                "höchstens 3 Tage alt)", "Lager und Fertigung", "auswahl", "ja", auswahl="janein"),
    Einstellung("palette_hoehe_gesamt", "Paletten: max. Höhe beladen inkl. Ladungsträger [mm]", "Versand", "ganz",
                1200, 200, 3000),
    Einstellung("fracht_paket_max", "Paketversand: höchstens so viele Pakete je Sendung, darüber Palette "
                "(0 = keine Grenze)", "Versand", "ganz", 10, 0, 999),
    Einstellung("palette_max_brutto", "Paletten: max. Bruttogewicht je Palette [kg] (leer = Nutzlast)", "Versand",
                "zahl_leer", 1500.0, 0, 100000),
    Einstellung("palette_mischen", "Paletten: verschiedene Positionen gemeinsam auf eine Palette", "Versand",
                "auswahl", "Reste zusammenpacken", auswahl="palettenmischen"),
    Einstellung("palette_fuellgrad", "Paletten: Lagenausnutzung (Bündel, Umreifung, Kantenschutz)", "Versand",
                "anteil", 0.9, 0.1, 1),
    Einstellung("palette_zwischenlage", "Paletten: Zwischenlage zwischen zwei Lagen [mm] (0 = keine)", "Versand",
                "zahl", 0.0, 0, 200),
    # Packkern 3.0 (25.11.2026, packkern.py): nur neue Frachtberechnungen; gespeicherte packen wie bisher
    Einstellung("palette_packkern", "Packkern 3.0: Ladung mit Lagen, Reihen, Überstand und Verschachtelung "
                "berechnen (nein = bisherige Lagenrechnung)", "Versand", "auswahl", "ja", auswahl="janein"),
    Einstellung("palette_ueberstand", "Packkern: Überstand je Stirnseite an der langen Seite [mm] (kurze Seite nie)",
                "Versand", "zahl", 50.0, 0, 500),
    Einstellung("palette_max_teillaenge", "Packkern: lange Teile bis zu dieser Länge auf Palette, Überstand nur an der "
                "langen Seite [mm] (max. Teillänge der Maschine)", "Versand", "ganz", 6500, 0, 30000),
    Einstellung("palette_rand", "Packkern: Sicherheitsabstand zum Rand der Breite [mm]", "Versand", "zahl", 0.0, 0, 200),
    Einstellung("palette_abstand", "Packkern: Mindestabstand zwischen den Teilen [mm]", "Versand", "zahl", 0.0, 0, 100),
    Einstellung("palette_sortenrein", "Packkern: Sortenreinheit (stark = möglichst je Artikel, aus = nur Platz)",
                "Versand", "auswahl", "normal", auswahl="palettensorten"),
    Einstellung("palette_max_artikel", "Packkern: max. Artikel je Packstück (0 = ohne Grenze)", "Versand", "ganz", 0,
                0, 100),
    Einstellung("palette_verschachteln", "Packkern: Rohre und Profile ineinander verschachteln", "Versand", "auswahl",
                "ja", auswahl="janein"),
    Einstellung("palette_drehen", "Packkern: Teile hochkant drehen erlaubt", "Versand", "auswahl", "ja",
                auswahl="janein"),
    Einstellung("palette_modus", "Packkern: Variante", "Versand", "auswahl", packkern.AUTOMATISCH,
                auswahl="palettenmodus"),
    Einstellung("versand_bundesland", "Feiertage für Arbeitstage (Bundesland)", "Versand", "auswahl",
                "Nordrhein-Westfalen", auswahl="bundesland"),
    Einstellung("versand_schritte", "Palettenschein: Arbeitsschritte (je Zeile 'Gruppe: Schritt')", "Versand",
                "mehrzeilig", VERSAND_SCHRITTE),
    Einstellung("palettenschein_werkstatt", "Palettenscheine an die Werkstattpapiere anhängen (beauftragte Angebote)",
                "Versand", "auswahl", "ja", auswahl="janein"),
    # Der Reiter Einstellungen (mit den Stammdaten außer Kunden) öffnet nur mit diesem Passwort; leer = ohne
    # Hilfetexte über den Tabellen: aufklappbar (erster Satz, 'mehr') oder nur als Tooltip (siehe hilfe.py)
    Einstellung("ansicht_hilfe", "Hilfetexte über Tabellen und Seiten", "Ansicht", "auswahl", "aufklappbar",
                auswahl="hilfeart"),
    # 3D-Ansicht zeichnen mit OpenGL (Grafikkarte) oder QPainter (Software); Automatisch = OpenGL, wenn möglich
    Einstellung("ansicht_3d", "3D-Ansicht: Darstellung (Automatisch, Software oder OpenGL)", "Ansicht", "auswahl",
                DARSTELLUNG_3D[0], auswahl="renderer"),
    # Freie 3D-Navigation (navigation3d, Patrick 19.11.2026): nur dieser Arbeitsplatz
    Einstellung("nav_drehart", "3D-Navigation: Drehart (frei um alle Achsen oder Drehteller um die Hochachse)", "Ansicht",
                "auswahl", "frei (alle Achsen)", auswahl="drehart"),
    Einstellung("nav_dreh_tempo", "3D-Navigation: Drehgeschwindigkeit (1 = normal)", "Ansicht", "zahl", 1.0, 0.1, 5),
    Einstellung("nav_umkehren_h", "3D-Navigation: Drehrichtung waagrecht umkehren", "Ansicht", "auswahl", "nein",
                auswahl="janein"),
    Einstellung("nav_umkehren_v", "3D-Navigation: Drehrichtung senkrecht umkehren", "Ansicht", "auswahl", "nein",
                auswahl="janein"),
    Einstellung("nav_zoom_tempo", "3D-Navigation: Zoomgeschwindigkeit (1 = normal)", "Ansicht", "zahl", 1.0, 0.1, 5),
    Einstellung("nav_schiebe_tempo", "3D-Navigation: Verschiebegeschwindigkeit (1 = normal)", "Ansicht", "zahl", 1.0,
                0.1, 5),
    Einstellung("nav_drehzentrum", "3D-Navigation: Drehzentrum", "Ansicht", "auswahl", "Punkt unter der Maus",
                auswahl="drehzentrum"),
    Einstellung("nav_traegheit", "3D-Navigation: Nachlauf nach dem Loslassen (Trägheit)", "Ansicht", "auswahl", "nein",
                auswahl="janein"),
    # V4 (3D-Visualisierungsupdate 19.11.2026): Mausbelegung wie die bekannten CAD-Programme, Zoomrichtung, Nachlauf
    Einstellung("nav_maus", "3D-Navigation: Mausbelegung (Drehen/Verschieben wie im Programm, Inventor, SolidWorks oder "
                "Creo)", "Ansicht", "auswahl", "Programm (links drehen, rechts/Mitte verschieben)", auswahl="mausbelegung"),
    Einstellung("nav_zoom_umkehren", "3D-Navigation: Zoomrichtung des Mausrads umkehren", "Ansicht", "auswahl", "nein",
                auswahl="janein"),
    Einstellung("nav_nachlauf", "3D-Navigation: Stärke des Nachlaufs (0,5 kurz bis 0,97 lang)", "Ansicht", "zahl", 0.9,
                0.5, 0.97),
    # Aussehen der 3D-Ansichten (3D-Visualisierungsupdate V2, 19.11.2026): nur dieser Arbeitsplatz, gilt sofort
    Einstellung("ansicht3d_material", "3D-Ansicht: Material (färbt Außen-/Innenwand und Blech; Konturfarben bleiben)",
                "Ansicht", "auswahl", "Standard (Farben nach Fläche)", auswahl="material3d"),
    Einstellung("ansicht3d_licht", "3D-Ansicht: Lichtprofil", "Ansicht", "auswahl", "Werkstatt", auswahl="licht3d"),
    Einstellung("ansicht3d_hintergrund", "3D-Ansicht: Hintergrund (im Dunkelmodus immer dunkel)", "Ansicht", "auswahl",
                "Verlauf", auswahl="hintergrund3d"),
    Einstellung("ansicht3d_schatten", "3D-Ansicht: weicher Schatten unter dem Modell", "Ansicht", "auswahl", "ja",
                auswahl="janein"),
    # Kanten und Durchsicht (Auftrag Kantenvisualisierung, 20.11.2026): nur dieser Arbeitsplatz, gelten sofort
    Einstellung("ansicht3d_kanten", "3D-Ansicht: Körperkanten zeigen", "Ansicht", "auswahl", "ja", auswahl="janein"),
    Einstellung("ansicht3d_verdeckt", "3D-Ansicht: verdeckte Kanten gestrichelt zeigen (in allen Darstellungen mit "
                "Kanten)", "Ansicht", "auswahl", "nein", auswahl="janein"),
    Einstellung("ansicht3d_innenkanten", "3D-Ansicht: Innenkanten blau zeigen (Kanten der Rohr-Innenwand)", "Ansicht",
                "auswahl",
                "ja", auswahl="janein"),
    Einstellung("ansicht3d_kantenfarbe", "3D-Ansicht: Kantenfarbe", "Ansicht", "auswahl", "Anthrazit (Vorgabe)",
                auswahl="kantenfarbe3d"),
    Einstellung("ansicht3d_kantenstaerke", "3D-Ansicht: Kantenstärke", "Ansicht", "auswahl", "normal",
                auswahl="kantenstaerke3d"),
    Einstellung("ansicht3d_kantenwinkel", "3D-Ansicht: Kantenwinkel [°] (ab diesem Knick ist es eine Kante, 5 bis 80)",
                "Ansicht", "zahl", 25.0, 5, 80),
    Einstellung("ansicht3d_deckkraft", "3D-Ansicht: Deckkraft durchsichtiger Teile [%] (5 bis 95)", "Ansicht", "zahl",
                32.0, 5, 95),
    # Fangarten beim Messen (Messplan M2, 19.11.2026): einzeln ein/aus, nur dieser Arbeitsplatz
    Einstellung("fang_kreismitte", "Messen: Kreismitte fangen", "Ansicht", "auswahl", "ja", auswahl="janein"),
    Einstellung("fang_konturmitte", "Messen: Konturmitte fangen", "Ansicht", "auswahl", "ja", auswahl="janein"),
    Einstellung("fang_kantenmitte", "Messen: Kantenmitte fangen", "Ansicht", "auswahl", "ja", auswahl="janein"),
    Einstellung("fang_ecke", "Messen: Ecke fangen (Endpunkt)", "Ansicht", "auswahl", "ja", auswahl="janein"),
    Einstellung("fang_punkt", "Messen: Punkt auf einer Linie fangen", "Ansicht", "auswahl", "ja", auswahl="janein"),
    Einstellung("fang_flaeche", "Messen: Punkt auf einer Fläche fangen", "Ansicht", "auswahl", "ja", auswahl="janein"),
    # Theme, Schriftgröße und Dichte (stil.anwenden, Layout-Plan D2): nur dieser Arbeitsplatz, gelten sofort (Hauptfenster.ansicht_anwenden)
    Einstellung("ansicht_thema", "Farbschema (Hell, Dunkel, Hoher Kontrast, Wie Windows)", "Ansicht", "auswahl", "Hell",
                auswahl="thema"),
    Einstellung("ansicht_schrift", "Schriftgröße [%] (90 bis 150)", "Ansicht", "ganz", 100, 90, 150),
    Einstellung("ansicht_dichte", "Dichte (kompakt, normal, komfortabel)", "Ansicht", "auswahl", "normal",
                auswahl="dichte"),
    # Tabellen-Eingabe wie Excel (Plan Arbeitsabläufe W5, tabellen_eingabe.py): wohin Eingabe in der Positionsliste springt
    Einstellung("eingabe_richtung", "Positionsliste: Eingabe springt (nach unten oder nach rechts)", "Ansicht",
                "auswahl", EINGABE_RICHTUNGEN[0], auswahl="eingaberichtung"),
    # (stangenbild_popup entfällt 30.11.2026: das Detail steht in der Übersicht neben der Stangentabelle, Freigabe F1)
    Einstellung("passwort", "Admin-Passwort (gilt an allen Arbeitsplätzen; leer = kein Admin-Schutz)", "Zugang",
                "passwort", "av"),
    # Benutzer dieses Arbeitsplatzes (teilen.py, Patrick 22.10.2026): das Kürzel zeigt den Bearbeiter (die Nummer ist
    # seit 23.10.2026 ohne Kürzel, nummern.py); über den gemeinsamen Ordner sehen alle die Angebote der anderen und
    # teilen die Stammdaten.
    # Gelten nur für diesen Arbeitsplatz (teilen.LOKAL), werden also nicht mit den anderen abgeglichen.
    Einstellung("benutzer_name", "Name", "Benutzer", "text", ""),
    Einstellung("benutzer_kuerzel", "Kürzel (Bearbeiter, z. B. PB)", "Benutzer", "text", ""),
    Einstellung("benutzer_email", "E-Mail (im Angebots-PDF)", "Benutzer", "text", ""),
    Einstellung("benutzer_telefon", "Telefon (im Angebots-PDF)", "Benutzer", "text", ""),
    Einstellung("teilen_ordner", "Gemeinsamer Ordner der Mitarbeiter (leer = nicht teilen)", "Benutzer", "ordner", ""),
    Einstellung("teilen_takt", "Automatischer Abgleich alle [min] (0 = aus)", "Benutzer", "zahl", 1.0, 0, 60),
    # Austauschordner 2.0 (austausch_dateien.py, Patrick 24.11.2026)
    Einstellung("austausch_aktiv", "Seite Austausch verwenden (gemeinsame Dateien, Zuordnung, Aufgaben, Versionen)",
                "Benutzer", "auswahl", "ja", auswahl="janein"),
    Einstellung("anfragen_verwaltung", "Anfrageverwaltung verwenden (Seite Anfragen, Anfragen auf der Startseite)",
                "Benutzer", "auswahl", "ja", auswahl="janein"),
    Einstellung("teilen_meldung", "Windows-Meldung bei Übergaben, Anfragen, Notizen und fälligen Wiedervorlagen",
                "Benutzer", "auswahl", "ja", auswahl="janein"),
    # Patrick 02.12.2026: statt wiederholter Meldungen ein kleines Feld über der Taskleiste (anfragen_anzeige.py)
    # 03.12.2026: dauerhaft, immer im Vordergrund, mit der Maus verschiebbar
    Einstellung("anfragen_anzeige", "Offene Anfragen dauerhaft als kleines Feld anzeigen (immer im Vordergrund, "
                "verschiebbar)", "Benutzer", "auswahl", "ja", auswahl="janein"),
    Einstellung("nummern_vorrat", "Angebotsnummern im Vorrat für Arbeiten ohne gemeinsamen Ordner (0 = vorläufige "
                "Nummer V-…)", "Benutzer", "zahl", 0, 0, 20),
    # Was zusätzlich im gemeinsamen Ordner liegt (Patrick 28.10.2026 „Alle“); gilt für alle Mitarbeiter
    Einstellung("teilen_anfragen", "Anfrage-Ordner im gemeinsamen Ordner (wenn oben keiner eingetragen ist)",
                "Benutzer", "auswahl", "ja", auswahl="janein"),
    Einstellung("teilen_ablage", "Angebotsordner im gemeinsamen Ordner (PDF, CSV, STEP)",
                "Benutzer", "auswahl", "ja", auswahl="janein"),
    Einstellung("teilen_sicherung", "Sicherung beim Beenden auch im gemeinsamen Ordner",
                "Benutzer", "auswahl", "ja", auswahl="janein"),
    # Plan B Server-/Netzausfall (Patrick 02.12.2026): Spiegel der Serverdaten für den Notbetrieb (notbetrieb.py)
    Einstellung("notbetrieb_spiegel_std", "Serverbetrieb: Abstand der Spiegel für den Notbetrieb in Stunden (0 = aus)",
                "Benutzer", "ganz", 2, 0, 24),
    # Serverversion S3 (26.11.2026): Pfad der Ablage am Server trägt der Verwalter ein (Fenster Server); hier nur,
    # wenn dieser Arbeitsplatz die Freigabe unter einem anderen Pfad erreicht
    Einstellung("server_ablage_hier", "Serverbetrieb: Ablage am Server von diesem Arbeitsplatz aus (leer = wie am "
                "Server eingetragen)", "Benutzer", "ordner", ""),
    # rechnen_ort (S4, „lange Rechnungen am Server“) gibt es seit 02.12.2026 nicht mehr: gerechnet wird nur am
    # Arbeitsplatz. Ein gespeicherter alter Wert bleibt in der Datenbank liegen und wirkt nicht.
) + tuple(
    # Funktionen ein/aus (funktionen.py, Patrick 29.10.2026): ja = sichtbar, nein = ausgeblendet, Daten bleiben
    Einstellung(f.name, f.titel, "Funktionen", "auswahl", f.vorgabe, auswahl="janein") for f in funktionen.FUNKTIONEN)
EINSTELLUNGEN += (
    # Materialpreise aus ERP-CSV (erp_preise.py, Plan 30.10.2026): Zeitraum der Käufe, Ausreißer der Übersicht
    Einstellung("erp_monate", "ERP-Preise: Zeitraum der Käufe [Monate]", "ERP-Preisimport", "ganz", 12, 1, 120),
    Einstellung("erp_ausreisser", "ERP-Preise: Ausreißer ab Abweichung vom Median", "ERP-Preisimport", "anteil",
                0.25, 0.01, 5),
    # Patrick 23.11.2026: ERP-Kauf nur direkt einsetzen, wenn er jung ist und die Stangenzahl passt; sonst Vorschlag
    Einstellung("erp_direkt_tage", "ERP-Preise: direkt einsetzen, wenn der Kauf höchstens so alt ist [Tage]",
                "ERP-Preisimport", "ganz", 28, 0, 365),
    Einstellung("erp_direkt_stangen", "ERP-Preise: direkt einsetzen bei Stangenzahl ± [Stangen]", "ERP-Preisimport",
                "ganz", 2, 0, 100),
    # Patrick 23.11.2026: Werkstoff je Profil nach dem EK vorwählen (erp_anlegen.werkstoff_je_profil)
    Einstellung("erp_werkstoff_vorwahl", "ERP-Preise: Werkstoff je Profil nach dem Einkauf vorwählen (STEP-Import)",
                "ERP-Preisimport", "auswahl", "ja", auswahl="janein"),
    # Master-Auftrag EK-CSV-Import 25.11.2026: Preisprüfung im Importassistenten (EK-Käufe und Preislisten)
    Einstellung("ek_preis_markierung", "EK-Import: Preisänderung markieren ab [%]", "ERP-Preisimport", "zahl", 10.0,
                0, 1000),
)
EINSTELLUNG = {e.name: e for e in EINSTELLUNGEN}


# ------------------------------------------------------------------ Werte lesen und anzeigen
def zahl_aus_text(text):
    """'1.234,5' / '1234,5' / '1234.5' -> 1234.5; '6.000' (Punkt als Tausendertrennung) -> 6000"""
    t = str(text).strip().replace(" ", "").replace(" ", "")
    if "," in t or re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "").replace(",", ".")
    w = float(t)
    if not math.isfinite(w):        # „inf“, „nan“, „1e999“ (Fehler-Durchgang 01.11.2026): sonst Preise „nan“
        raise ValueError(f"'{text}' ist keine endliche Zahl.")
    return w


def rechnung_aus_text(text):
    """Wert einer Rechnung wie „6000/4“ oder „1.250 − 2×3“ (Punkt vor drei Ziffern = Tausender); keine Rechnung
    oder nicht auswertbar = None."""
    t = str(text).strip()
    if not re.fullmatch(r"[\d\s.,+\-−*/×÷:()xX]+", t) or not re.search(r"(?<=[\d)\s])[+\-−*/×÷:xX]|[()]", t):
        return None
    t = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", t)
    from .rechenformel import auswerten
    try:
        return auswerten(t)
    except ValueError:
        return None


def wert_aus_text(f, text):
    """Eingabe im Programm in den gespeicherten Wert umwandeln. ValueError mit Meldung bei ungültiger
    Eingabe. Leere Eingabe = None."""
    t = "" if text is None else str(text).strip()
    if t == "":
        return None
    if f.art in ("zahl", "ganz"):
        try:
            w = zahl_aus_text(t)
        except ValueError:
            w = rechnung_aus_text(t)        # Rechnen im Feld, z. B. „6000/4“ (Plan Eingabefelder E4)
            if w is None:
                raise ValueError(f"{f.titel}: '{t}' ist keine Zahl.")
        if f.art == "ganz":
            if w != int(w):
                raise ValueError(f"{f.titel}: bitte eine ganze Zahl eingeben.")
            w = int(w)
        if (f.von is not None and w < f.von) or (f.bis is not None and w > f.bis):
            raise ValueError(f"{f.titel}: Wert zwischen {zahl_als_text(f.von)} und {zahl_als_text(f.bis)} eingeben.")
        return w
    if f.art == "datum":
        for fmt in ("%d.%m.%Y", "%d.%m.%y", "%Y-%m-%d"):
            try:
                return datetime.datetime.strptime(t, fmt).date().isoformat()
            except ValueError:
                pass
        raise ValueError(f"{f.titel}: Datum als TT.MM.JJJJ eingeben.")
    if f.muster and not re.search(f.muster[0], t):
        raise ValueError(f"{f.titel}: {f.muster[1]}")
    return t


def zahl_als_text(w, stellen=None, tausender=True):
    if w is None:
        return ""
    g = "," if tausender else ""
    if stellen is None:
        s = f"{w:{g}.6f}".rstrip("0").rstrip(".") if isinstance(w, float) else f"{w:{g}}"
    else:
        s = f"{w:{g}.{stellen}f}"
    if s.startswith("-") and not s.strip("-0.,"):     # „-0,00“ (gerundet null) ohne Minus (Bugfix 11.11.2026)
        s = s[1:]
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def wert_als_text(f, w, bearbeiten=False):
    """Anzeige mit Tausenderpunkt; zum Bearbeiten ohne Tausenderpunkt und mit allen Stellen."""
    if w is None:
        return ""
    if f.art in ("zahl", "ganz"):
        if bearbeiten:
            return zahl_als_text(w, None, tausender=False)
        return zahl_als_text(w, 0 if f.art == "ganz" else f.stellen)
    if f.art == "datum":
        try:
            return datetime.date.fromisoformat(w).strftime("%d.%m.%Y")
        except ValueError:
            return str(w)
    return str(w)


# ------------------------------------------------------------------ Prüfung
def _leer(v):
    return v is None or v == ""


def _archiviert(z):
    return str((z or {}).get("archiviert") or "").strip().lower() == "ja"


@dataclass
class Kontext:
    """Nachschlagewerte für Prüfung, berechnete Spalten und Auswahllisten."""
    profile: dict = field(default_factory=dict)       # Profil-ID -> Zeile
    werkstoffe: dict = field(default_factory=dict)
    maschinen: dict = field(default_factory=dict)
    oberflaechen: dict = field(default_factory=dict)
    stundensaetze: dict = field(default_factory=dict)
    schneiddaten: tuple = ()        # Zeilen der Schneiddaten (Plausibilität in der Prüfspalte)
    profilformen: tuple = PROFILFORMEN
    kategorien: tuple = KATEGORIEN
    zukauf_kategorien: tuple = ()     # Namen der Kategorien und Lieferanten der Zukaufartikel
    zukauf_lieferanten: tuple = ()
    materialgruppen: tuple = ()       # Namen der Materialgruppen und E-Mail-Vorlagen (Materialanfrage, 13.11.2026)
    mail_vorlagen: tuple = ()
    listen: dict = field(default_factory=dict)        # weitere Auswahllisten (Frachtkosten: Zonen, Tarife …)
    schweissverfahren: tuple = ()     # Namen der Schweißverfahren (Auswahl in den Schweiß-Kennwerten)
    qualitaetsstufen: tuple = ()      # Namen der aktiven Qualitätsstufen (Auswahl in der Position, Plan X4)

    _merk: dict = field(default_factory=dict, init=False, repr=False, compare=False)    # Auswahllisten (_marke)

    def _marke(self):
        """Stand der Nachschlagewerte: gleiche Tabellen-Objekte mit gleicher Länge = gleiche Auswahllisten."""
        return tuple((id(d), len(d)) for d in (self.profile, self.werkstoffe, self.maschinen, self.oberflaechen,
                                               self.stundensaetze, self.listen)) + \
            tuple(id(x) for x in (self.profilformen, self.kategorien, self.zukauf_kategorien,
                                  self.zukauf_lieferanten, self.materialgruppen, self.mail_vorlagen,
                                  self.schweissverfahren, self.qualitaetsstufen))

    def _gemerkt(self, quelle):
        """(Gruppen, Menge aller Werte) aus dem Merker. Supportpaket 24.11.2026: die Prüfspalte jeder Stammdaten-
        Tabelle baute je Zeile und Auswahlfeld alle Auswahllisten neu (sortierte Profil-Liste je Zeile), beim
        Programmstart mit vielen Profilen viele Sekunden."""
        marke = self._marke()
        if self._merk.get("") != marke:
            self._merk.clear()
            self._merk[""] = marke
        e = self._merk.get(quelle)
        if e is None:
            g = self._gruppiert_bauen(quelle)
            e = self._merk[quelle] = (g, {w for _, werte in g for w in werte})
        return e

    def auswahl(self, quelle):
        return [w for _, werte in self._gemerkt(quelle)[0] for w in werte]

    def in_auswahl(self, quelle, wert):
        """Steht wert in der Auswahlliste quelle? (schnell, für die Prüfspalte)"""
        try:
            return wert in self._gemerkt(quelle)[1]
        except TypeError:           # nicht hashbarer Wert
            return wert in self.auswahl(quelle)

    def gruppiert(self, quelle):
        """Auswahlliste in Gruppen [(Überschrift oder None, [Werte])]: Werkstoffe und Oberflächen nach Kategorie."""
        return [(g, list(werte)) for g, werte in self._gemerkt(quelle)[0]]

    def _gruppiert_bauen(self, quelle):
        if quelle in ("werkstoff", "oberflaeche"):
            zeilen = self.werkstoffe if quelle == "werkstoff" else self.oberflaechen
            reihe = {kat: i for i, kat in enumerate(self.kategorien)}
            kat = lambda z: z.get("kategorie") or ("ohne Kategorie" if quelle == "werkstoff" else "alle Werkstoffe")
            gruppen = {}
            for name, z in zeilen.items():
                if _archiviert(z):          # archivierte Werkstoffe nicht in neuen Auswahllisten (Schema 103)
                    continue
                gruppen.setdefault(kat(z), []).append(name)
            # Oberflächen: 'roh' und die für alle Werkstoffe zuerst
            erst = (lambda g: 0 if g == "alle Werkstoffe" else 1) if quelle == "oberflaeche" else (lambda g: 0)
            folge = sorted(gruppen, key=lambda g: (erst(g), reihe.get(g, len(reihe)), g))
            return [(g, sorted(gruppen[g], key=lambda n: (n != ROH, n.lower()))) for g in folge]
        if quelle in self.listen:
            return [(None, list(self.listen[quelle]))]
        from .fracht_daten import AUSWAHL_FEST
        if quelle in AUSWAHL_FEST:
            return [(None, list(AUSWAHL_FEST[quelle]))]
        return [(None, {"profilform": list(self.profilformen), "preisbasis": list(PREISBASIS),
                         "zusatzart": list(ZUSATZARTEN), "profil": sorted(n for n, z in self.profile.items() if not _archiviert(z)), "janein": ["ja", "nein"], "altdarstellung": ["unter der Hauptposition", "eigene Zeilen"], "importmodus": ["vollständig", "Schnellkalkulation"], "stepcache": list(STEP_CACHE_WAHL), "trumpfzeit": ["ja", "ganz", "nein"], "programmeinstiche": ["enthalten", "eigen"], "nesting": list(NESTING_AUSWAHL), "kundentyp": ["Firma", "Privatkunde", "Händler", "Lieferant"], "kundenstatus": ["Aktiv", "Inaktiv", "Gesperrt"], "waehrung": ["EUR", "CHF", "USD", "GBP", "PLN", "CZK"], "csvformat": ["PROfirst", "bisher"], "ppease_ordnername": ["nur Nummer", "Nummer und Kunde", "Nummer, Kunde und Bezeichnung"], "zeugnis": ["2.2", "3.1", "3.2"], "teuerung": list(TEUERUNG_ARTEN), "hilfeart": ["aufklappbar", "nur Tooltip"],
                         "maschine": sorted(self.maschinen), "kategorie": list(self.kategorien),
                         "gas": list(GASE) + [LUFT], "gasvorgabe": list(GAS_VORGABEN), "satzart": ["von Hand", "ermittelt"], "betriebsart": list(BETRIEBSARTEN),
                         "verpackungsart": list(VERPACKUNGSARTEN), "sd_quelle": list(SD_QUELLEN),
                         "laserart": list(LASERARTEN), "rohrart": list(ROHRARTEN), "stundensatz": [SATZ_MASCHINE] + sorted(self.stundensaetze),
                         "zeitart": list(ZEITARTEN), "dfgruppe": list(DF_GRUPPEN), "ruestbezug": list(RUESTBEZUG),
                         "ruestbezug_zusatz": list(RUESTBEZUG_ZUSATZ), "pruefanteil": list(PRUEFANTEILE),
                         "qualitaetsstufe": list(self.qualitaetsstufen),
                         "zeitbezug": list(ZEITBEZUG), "zeiteinheit": list(ZEITEINHEITEN),
                         "zusatzsatz": sorted(self.stundensaetze), "zuschlagart": list(ZUSCHLAG_ARTEN),
                         "zuschlagbasis": list(ZUSCHLAG_BASIS), "zukaufmethode": list(ZUKAUF_METHODEN),
                         "zukaufquelle": list(ZUKAUF_QUELLEN), "zukaufstatus": list(ZUKAUF_STATUS),
                         "zukauftyp": list(ZUKAUF_TYPEN), "positionsart": ["Rohrlaserteil", "Zukaufteil", "Schweißbaugruppe"],
                         "lieferzeitart": list(LIEFERZEIT_ARTEN),
                         "loeschschutz": list(LOESCHSCHUTZ), "zeitraum": list(ZEITRAUM),
                         "abnummer": ["wie Angebot", "eigener Nummernkreis"],
                         "prueftoleranz": ["ISO 2768-f", "ISO 2768-m", "ISO 2768-c", "nach Kundenvorgabe"],
                         "etikettformat": ["A4, 3 × 8 Etiketten (70 × 37 mm)", "A4, 2 × 7 Etiketten (105 × 42,3 mm)",
                                           "Etikettendrucker 100 × 50 mm", "Etikettendrucker 62 × 29 mm"], "fliesslochlaser": list(FLIESSLOCH_LASER), "gewindeverfahren": ["schneiden", "formen"],
                         "bohrenlaser": list(BOHREN_LASER),
                         "flachals": list(FLACH_ALS), "benennung": list(BENENNUNGEN), "abwicklungskern": list(ABWICKLUNGSKERN), "stependen": list(STEP_ENDEN), "renderer": list(DARSTELLUNG_3D), "drehart": ["frei (alle Achsen)", "Drehteller (Hochachse bleibt)"], "drehzentrum": ["Punkt unter der Maus", "Modellmitte", "Gewähltes (Auswahl)"], **visualisierung.AUSWAHL, "mausbelegung": list(navigation3d.MAUSBELEGUNGEN), "thema": list(THEMES), "dichte": list(DICHTEN), "eingaberichtung": list(EINGABE_RICHTUNGEN), "abwicklung": list(ABWICKLUNG_K), "blechmaterial": list(MATERIAL_AUS), "pruefregel": list(dfm.REGELN), "pruefstufe": list(dfm.STUFEN), "materialherkunft": list(MATERIAL_HERKUNFT), "messart": list(zeit_zusatz.MESSARTEN), "param3d": list(zeit_zusatz.PARAM_3D), "schwenkueber": ["begrenzen (WARNUNG)", "FEHLER"], "schnittqualitaet": list(zeit_zusatz.QUALITAETEN), "musterdarstellung": list(MUSTER_DARSTELLUNG), "zusatzdarstellung": ["zusammengefasst", "detailliert", "nur Gesamtpreis"], "abrufmaterial": list(ABRUF_MATERIAL),
                         "nahtquelle": list(naht.QUELLEN), "geometrie": list(_geometrie.WERTE), "schneidtechnik": ["2,5D", "XY"], "querschnittlage": list(naht.LAGEN),
                         "nahtstange": list(naht.NAHT_STANGE),
                         "zukaufkategorie": list(self.zukauf_kategorien),
                         "zukauflieferant": list(self.zukauf_lieferanten),
                         "materialgruppe": list(self.materialgruppen), "mailvorlage": list(self.mail_vorlagen),
                         "vorlagenart": ["Materialanfrage", "Materialbestellung"],
                         "schweissverfahren": list(self.schweissverfahren), "nahtart": list(NAHTARTEN),
                         "schweissfaktorart": list(SCHWEISS_FAKTORARTEN),
                         "kennwertstatus": list(KENNWERT_STATUS),
                         "regelmerkmal": list(REGEL_MERKMALE), "regelmenge": list(REGEL_MENGEN), "formelgroesse": ["L", "A", "B", "W", "Q", "U", "G", "F", "N", "I", "S"],
                         "regelzuordnung": list(REGEL_ZUORDNUNGEN), "angebotswirkung": list(ANGEBOTSREGEL_WIRKUNGEN), "anfragensortierung": ["Dringlichkeit", "Wichtigste zuerst"], "aufpreisbasis": list(AUFPREIS_BASEN),
                         "schweissregelart": list(SCHWEISSREGEL_ARTEN),
                         "positionierhilfe": list(POSITIONIERHILFEN), "bundesland": list(feiertage.AUSWAHL),
                         "palettenmischen": ["Reste zusammenpacken", "nie", "immer"], "palettensorten": list(packkern.SORTEN), "palettenmodus": list(packkern.MODI), "abfallart": ["Mikrostege", "Zerschneiden"], "nacharbeitsstufe": list(NACHARBEIT_STUFEN)}.get(quelle, []))]


def kontext_aus(daten, profilformen=PROFILFORMEN, kategorien=KATEGORIEN):
    """Kontext aus Stammdatenzeilen {Tabelle: [Zeile]} (Zukaufartikel: zukauf_kategorien, zukauf_lieferanten)."""
    k = Kontext()
    k.profile = {z["profil_id"]: z for z in daten.get("profile", []) if z.get("profil_id")}
    k.werkstoffe = {z["werkstoff_id"]: z for z in daten.get("werkstoffe", []) if z.get("werkstoff_id")}
    k.maschinen = {z["maschinen_id"]: z for z in daten.get("maschinen", []) if z.get("maschinen_id")}
    k.oberflaechen = {z["oberflaeche"]: z for z in daten.get("oberflaechen", []) if z.get("oberflaeche")}
    k.stundensaetze = {z["satz_id"]: z for z in daten.get("stundensaetze", []) if z.get("satz_id")}
    k.schneiddaten = tuple(daten.get("schneiddaten", []))
    k.profilformen = tuple(profilformen)
    k.kategorien = tuple(kategorien)
    k.zukauf_kategorien = tuple(z["name"] for z in daten.get("zukauf_kategorien", []) if z.get("name"))
    k.zukauf_lieferanten = tuple(z["name"] for z in daten.get("zukauf_lieferanten", []) if z.get("name"))
    k.materialgruppen = tuple(z["name"] for z in daten.get("materialgruppen", []) if z.get("name"))
    k.mail_vorlagen = tuple(z["name"] for z in daten.get("mail_vorlagen", []) if z.get("name"))
    k.schweissverfahren = tuple(z["verfahren"] for z in daten.get("schweissverfahren", []) if z.get("verfahren"))
    k.qualitaetsstufen = tuple(z["name"] for z in daten.get("qualitaetsstufen", []) if z.get("name")
                               and z.get("aktiv") != "nein")
    return k


def kategorie_raten(z):
    """Kategorie eines Werkstoffs ohne Angabe (ältere Datendateien): Dichte unter 4 = Aluminium,
    Werkstoff-Nr. 1.4… = Edelstahl, Kupfer und Messing (CW…, Cu…) = Buntmetall, sonst Stahl."""
    texte = " ".join(str(z.get(n) or "") for n in ("werkstoff_id", "werkstoff", "werkstoff_nr"))
    if isinstance(z.get("dichte"), (int, float)) and z["dichte"] < 4:
        return "Aluminium"
    if re.search(r"(?<![\d.])1\.4\d{3}", texte) or re.search(r"(?i)\bX\d+Cr", texte):
        return "Edelstahl"
    if re.search(r"\bCW\d{3}[A-Z]\b|\bCu(Zn|-|\b)|(?i:messing|kupfer)", texte):
        return "Buntmetall"
    return "Stahl"


def co2_maschine(m):
    """Maschine mit CO₂-Laser: ID, Bezeichnung oder Bemerkung nennt CO₂ (z. B. T03 'CO₂-Laser')."""
    m = m or {}
    text = " ".join(str(m.get(n) or "") for n in ("maschinen_id", "bezeichnung", "bemerkung")).upper()
    return "CO₂" in text or "CO2" in text or LASER.get(m.get("maschinen_id")) == "CO₂"


def werkstoff_info(z):
    """Kurzinfo eines Werkstoffs für den Tooltip der Werkstoffwahl: Norm, Rohrart, Schneidgas, Faktor, Laser und
    Laser-Hinweis (leer = nichts zu sagen)."""
    z = z or {}
    teile = [str(z[n]) for n in ("werkstoff", "norm") if z.get(n)]
    laser = [str(z["rohrart"])] if z.get("rohrart") else []
    if z.get("gas_vorgabe") in GAS_VORGABEN[1:]:
        laser.append(z["gas_vorgabe"])
    f = z.get("vorschub_faktor")
    if isinstance(f, (int, float)) and f > 0 and abs(f - 1) > 1e-9:
        laser.append(f"Vorschub × {zahl_als_text(f)}")
    if z.get("laser") == NUR_FASER:
        laser.append(NUR_FASER)
    zeilen = [" · ".join(teile)] if teile else []
    if laser:
        zeilen.append("Rohrlaser: " + ", ".join(laser))
    if z.get("laser_hinweis"):
        zeilen.append(str(z["laser_hinweis"]))
    return "\n".join(zeilen)


def pruefen(t, z, k):
    """Prüftext je Zeile (Spalte 'Prüfung'): 'OK', 'WARNUNG: …' oder 'FEHLER: …'."""
    for f in t.felder:
        if f.pflicht and z.get(f.name) in (None, ""):
            if t is PROFILE and f.name in ("a", "wand") and z.get("form") == "Sonderprofil":
                continue
            return f"FEHLER: {f.titel} fehlt"
        w = z.get(f.name)
        if w is not None and f.art in ("zahl", "ganz") and (
                (f.von is not None and w < f.von) or (f.bis is not None and w > f.bis)):
            return f"FEHLER: {f.titel} außerhalb {zahl_als_text(f.von)}–{zahl_als_text(f.bis)}"
        if w not in (None, "") and f.art == "auswahl" and not (
                k.in_auswahl(f.auswahl, w) if hasattr(k, "in_auswahl") else w in k.auswahl(f.auswahl)):
            return f"FEHLER: {f.titel} unbekannt"
    if t is ZUSATZARBEITEN:
        if z.get("art") == "s/Stück":
            if z.get("preis") in (None, ""):
                return "FEHLER: Zeit je Stück fehlt"
        elif z.get("art") == "€/h":
            if z.get("satz_id") in (None, "") and z.get("satz") in (None, ""):
                return "FEHLER: Stundensatz fehlt"
        elif all(z.get(n) in (None, "", 0) for n in ("preis", "zeit", "material")):
            return "FEHLER: Festpreis, Zeitaufwand oder Materialkosten fehlen"
        if z.get("zeit") and z.get("satz_id") in (None, "") and z.get("satz") in (None, ""):
            return "FEHLER: Stundensatz fehlt"
    if t.name == "zukauf_kategorien":
        m = z.get("aufschlag_methode")
        if m == "Mengenstaffel %":
            return "FEHLER: Mengenstaffeln nur am Artikel"
        if m == "Zielmarge %" and (z.get("aufschlag_wert") or 0) >= 100:
            return "FEHLER: Zielmarge muss unter 100 % liegen"
        if z.get("aufschlag_wert") is not None and not m:
            return "WARNUNG: Methode fehlt, es gilt % auf Einstand"
    if t is ARBEITSSCHRITTE:
        if z.get("schritt") in SCHRITTE_FEST and (z.get("ruestzeit") or z.get("zeit")):
            return "WARNUNG: Zeit rechnet das Programm selbst, Rüstzeit und Zeit je Einheit hier werden nicht verwendet"
        if z.get("zeit") and not z.get("bezug"):
            return "FEHLER: Einheit fehlt"
    if t is PROFILE:
        a, s = z.get("a"), z.get("wand")
        if z.get("form") == "Flachstahl":
            if a is not None and s is not None and not 0 < s < a:
                return "FEHLER: Dicke muss kleiner als die Breite sein"
        elif a is not None and s is not None and not (0 < s and 2 * s < a):
            return "FEHLER: Wandstärke muss kleiner als die halbe Abmessung A sein"
        if z.get("form") in MIT_B and z.get("b") is None and z.get("flaeche_manuell") is None:
            return "FEHLER: Abmessung B fehlt"
        if flaeche_wirksam(z) is None:
            return "FEHLER: Querschnitt fehlt (Fläche manuell eintragen)"
        wm = z.get("wand_max")
        if wm is not None and s is not None and wm < s:
            return "FEHLER: Wandstärke max. kleiner als die Wandstärke"
        if wand_schneiden(z) is None:
            return "WARNUNG: Wandstärke fehlt, ohne sie keine Schneidzeit (Wandstärke max. eintragen)"
    if t is PREISE and z.get("basis") == "€/Stange" and not z.get("lieferlaenge"):
        return "FEHLER: Stangenlänge fehlt"
    if t is LIEFERLAENGEN:
        if _leer(z.get("basis")) != _leer(z.get("preis")):
            return "FEHLER: Preisbasis und Preis nur zusammen (beide leer = Preis wie 'Preise')"
    if t is SCHNEIDDATEN:
        if _leer(z.get("werkstoff_id")) == _leer(z.get("kategorie")):
            return "FEHLER: Werkstoff-ID oder Kategorie eintragen (eins von beiden)"
        if _leer(z.get("gas")):
            return "WARNUNG: Schneidgas fehlt"
        meldung = schneiddaten_plausibel(z, k)
        if meldung:
            return meldung
    if t is WERKSTOFFE and _leer(z.get("kategorie")):
        return "WARNUNG: Kategorie fehlt"
    if t is WERKSTOFFE and z.get("tonnenpreis") is None:
        return "WARNUNG: kein Tonnenpreis (Preis nur über 'Preise')"
    if t is MASCHINEN and z.get("satz_art") == "ermittelt" and not any(
            isinstance(z.get(n), (int, float)) and z.get(n) for n in ("anschaffung", "wartung", "leistung_kw",
                                                                         "verschleiss", "bediener_anteil", "flaeche")):
        return "WARNUNG: Stundensatz ermittelt, aber keine Werte 'Ermittlung: …' (es gilt der eingetragene Satz)"
    if t is MASCHINEN and z.get("stundensatz") is None and z.get("satz_art") != "ermittelt":
        return "WARNUNG: Stundensatz fehlt"
    if t is MASCHINEN and isinstance(z.get("faktor_3d"), (int, float)) and z["faktor_3d"] > 1 + 1e-9:
        # Plan ArTube-Unterlagen H4: die 3D-Zeit rechnet schon mit der Schnittdicke Wand ÷ cos(Winkel)
        return ("HINWEIS: 3D: Faktor Schneidzeit über 1 bremst doppelt (die 3D-Zeit rechnet schon mit der dickeren "
                "Schnittdicke bei schrägem Kopf) – Vorschlag 1,0")
    if t is MASCHINEN and k.schneiddaten:
        da = {s.get("kategorie") or (k.werkstoffe.get(s.get("werkstoff_id")) or {}).get("kategorie")
              for s in k.schneiddaten if s.get("maschinen_id") == z.get("maschinen_id")}
        # auf einem CO₂-Laser fehlen Kategorien nicht, deren Werkstoffe alle nur mit Faserlaser gehen (Buntmetall)
        nur_faser = {kat for kat in k.kategorien if co2_maschine(z) and (ws := [w for w in k.werkstoffe.values()
                     if w.get("kategorie") == kat]) and all(w.get("laser") == NUR_FASER for w in ws)}
        fehlt = [kat for kat in k.kategorien if kat not in da and kat not in nur_faser]
        if len(fehlt) == len(k.kategorien):
            return "WARNUNG: keine Schneiddaten"
        if fehlt:
            return "WARNUNG: keine Schneiddaten für " + ", ".join(fehlt)
    if t.pruefung:
        meldung = t.pruefung(z, k)
        if meldung:
            return meldung
    return "OK"


def schneiddaten_plausibel(z, k):
    """Warnung, wenn der Vorschub nicht zur Wandstärke passt: mittel/klein schneller als groß, oder schneller als
    eine dünnere Stufe derselben Maschine, desselben Werkstoffs bzw. derselben Kategorie und desselben Gases."""
    g = z.get("vorschub_gross")
    if g is None:
        return None
    for name, titel in (("vorschub_mittel", "mittel"), ("vorschub_klein", "klein")):
        if z.get(name) is not None and z[name] > g:
            return f"WARNUNG: Vorschub {titel} größer als groß"
    if z.get("wand_bis") is None:
        return None
    schl = lambda s: tuple(s.get(n) or None for n in ("maschinen_id", "werkstoff_id", "kategorie", "gas"))
    duenner = [s for s in k.schneiddaten if schl(s) == schl(z) and s.get("wand_bis") is not None
               and s["wand_bis"] < z["wand_bis"] and s.get("vorschub_gross") is not None]
    if duenner:
        s = max(duenner, key=lambda s: s["wand_bis"])
        if g > s["vorschub_gross"]:
            return f"WARNUNG: Vorschub höher als bei {zahl_als_text(s['wand_bis'])} mm"
    return None


# ------------------------------------------------------------------ Beispieldaten
# Quelle einer Schneiddaten-Zeile (MACH-014): hoch = Hersteller, eigene Messung, Nachkalkulation; mittel = Richtwert,
# unbekannt; niedrig = geschätzt
SD_QUELLEN = ("Hersteller", "eigene Messung", "Nachkalkulation", "Richtwert", "geschätzt")


def richtwerte_maschine(z):
    """Maschine mit den Richtwerten für Dynamik, Einstechen, Kopfhub, Stangenwechsel, Nebenzeit, Entladen, Messen und
    Handarbeit in leeren Feldern (Patrick 16.11.2026: alles berechnet mit vorbelegten, änderbaren Werten); die
    Felder mit Bedingung (ZEITEN_NUR_WENN) nur, solange der feste Wert leer bzw. der Werkswert ist."""
    z = dict(z)
    for felder, richtwerte in ((DYNAMIK_FELDER, DYNAMIK_RICHTWERTE), (EINSTICH_FELDER, EINSTICH_RICHTWERTE),
                               (ZEITEN_FELDER, ZEITEN_RICHTWERTE), (KOPFWEG_FELDER, KOPFWEG_RICHTWERTE),
                               (WERKSTOFF_FELDER, WERKSTOFF_RICHTWERTE), (WEITERE_FELDER, WEITERE_RICHTWERTE)):
        for feld, wert in zip(felder, richtwerte.get(z.get("maschinen_id")) or ()):
            if z.get(feld) not in (None, ""):
                continue
            bed = ZEITEN_NUR_WENN.get(feld)
            if bed and z.get(bed[0]) not in ((None, "") if bed[1] is None else (bed[1], float(bed[1]))):
                continue
            z[feld] = wert
    return z


def beispieldaten():
    """Beispielwerte einer neuen Datenbank."""
    def zeilen(t, werte):
        return [{f.name: (w[i] if i < len(w) else None) for i, f in enumerate(t.felder)} for w in werte]
    d = datetime.date(2026, 10, 1).isoformat()
    gewinde = [("M3", 2.5, 0.60), ("M4", 3.3, 0.70), ("M5", 4.2, 0.80), ("M6", 5.0, 0.90), ("M8", 6.8, 1.10),
               ("M10", 8.5, 1.30), ("M12", 10.2, 1.60), ("M14", 12.0, 1.90), ("M16", 14.0, 2.20), ("M20", 17.5, 2.80)]
    return {
        "kunden": zeilen(KUNDEN, [
            ("K-1001", "Beispiel Metallbau GmbH", "Musterstraße 1", "12345 Musterstadt", "12345", "DE", "Herr Muster",
             "01234 56789", "info@beispiel-metallbau.de", 2, 10, 30, None, None, "frei Haus", "Beispiel"),
            ("K-1002", "Muster Anlagenbau KG", "Industrieweg 5", "54321 Beispielstadt", "54321", "DE", "Frau Beispiel",
             "05432 1234", "einkauf@muster-anlagenbau.de", 3, 14, 45, None, None, "frei Haus", "Beispiel")]),
        "profile": zeilen(PROFILE, [
            ("RR 42,4x2,0", "Rundrohr", 42.4, None, 2.0, None, None, None, "Beispiel"),
            ("RR 48,3x2,6", "Rundrohr", 48.3, None, 2.6, None, None, None, "Beispiel"),
            ("QR 40x40x3", "Quadratrohr", 40, None, 3.0, None, None, None, "Beispiel"),
            ("RE 60x40x3", "Rechteckrohr", 60, 40, 3.0, None, None, None, "Beispiel"),
            ("RE 120x60x4", "Rechteckrohr", 120, 60, 4.0, None, 30, 120,
             "Beispiel: profilspezifischer Endbeschnitt/Greiferrest")]),
        "werkstoffe": zeilen(WERKSTOFFE, beispiel_werkstoffe()),
        "oberflaechen": zeilen(OBERFLAECHEN, beispiel_oberflaechen()),
        "materialvorbereitung": beispiel_materialvorbereitung(),
        "preise": zeilen(PREISE, [
            ("RR 42,4x2,0", "S235-10219", "€/kg", 1.45, 6000, d, "Beispiel-Lieferant", "Beispiel"),
            ("RR 48,3x2,6", "S235-10219", "€/kg", 1.45, 6000, d, "Beispiel-Lieferant", "Beispiel"),
            ("QR 40x40x3", "S235-10219", "€/kg", 1.50, 6000, d, "Beispiel-Lieferant", "Beispiel"),
            ("RE 60x40x3", "S355-10219", "€/kg", 1.60, 6000, d, "Beispiel-Lieferant", "Beispiel"),
            ("RR 42,4x2,0", "1.4301", "€/Stange", 62.00, 6000, d, "Beispiel-Lieferant", "Beispiel")]),
        "maschinen": [richtwerte_maschine(z) for z in zeilen(MASCHINEN, [*BEISPIEL_MASCHINEN])],
        "schneiddaten": [dict(z, quelle="Richtwert") for z in zeilen(SCHNEIDDATEN, beispiel_schneiddaten())],
        "gewinde": zeilen(GEWINDE, [(g, k, None, "Zeit je Gewinde für Kalkulation in Schritt 4" if i == 0 else None, p,
                                     *GEWINDE_DREHZAHL.get(g, (None, None)))
                                    for i, (g, k, p) in enumerate(gewinde)]),
        "zusatzarbeiten": beispiel_zusatzarbeiten(),
        "stundensaetze": beispiel_stundensaetze(),
        "arbeitsschritte": beispiel_arbeitsschritte(),
        "blech_werkstoffe": zeilen(BLECH_WERKSTOFFE, beispiel_blech_werkstoffe()),
        "drehfraes_werkstoffe": zeilen(DREHFRAES_WERKSTOFFE, beispiel_drehfraes_werkstoffe()),
        "blechlaser": zeilen(BLECHLASER, beispiel_blechlaser()),
        "blech_kfaktoren": zeilen(BLECH_KFAKTOREN, beispiel_blech_kfaktoren()),
        "pruefregeln": zeilen(PRUEFREGELN, dfm.beispiel_regeln()),
        "arbeitsgang_regeln": beispiel_arbeitsgang_regeln(),
        "angebotsregeln": _angebotsregeln_beispiele(),
    }


def _angebotsregeln_beispiele():
    from .angebotsregeln import beispiele
    return beispiele()


def beispiel_arbeitsgang_regeln():
    """Vorbelegung Arbeitsgang-Regeln (Beispiele, bitte an die eigene Fertigung anpassen)."""
    def r(name, zusatzarbeit, **w):
        return dict({f.name: None for f in ARBEITSGANG_REGELN.felder}, **dict(
            dict(name=name, zusatzarbeit=zusatzarbeit, aktiv="ja", menge_art="automatisch"), **w))
    return [r("Verzinkt laut Bezeichnung", "Feuerverzinken", stichwort="verzinkt;feuerverzinkt;fvz",
              kategorie="Stahl", bemerkung="Beispiel: Stichwort in Bezeichnung oder Artikelnummer"),
            r("Pulver laut Bezeichnung", "Pulverbeschichten", stichwort="pulver;RAL",
              bemerkung="Beispiel: Farbe je Position als Text ergänzen"),
            r("Entgraten bei Innenkonturen", "Entgraten", merkmal="Innenkonturen", aktiv="nein",
              bemerkung="Beispiel, aus: bei Bedarf aktivieren")] + strahl_regeln()


def beispiel_drehfraes_werkstoffe():
    """Dreh-/Fräs-Werkstoffe (Stangenpreise je kg und Zerspanbarkeit: Richtwerte 2026, bitte durch eigene ersetzen)."""
    b = "Richtwert, bitte anpassen"
    return [("S235JR", "Stahl", "S235JR EN 10025-2 Rund-/Flachstahl blank", 7.85, 1.60, 100, b),
            ("S355J2", "Stahl", "S355J2 EN 10025-2", 7.85, 1.80, 95, b),
            ("11SMnPb30", "Stahl", "1.0718 Automatenstahl", 7.85, 1.90, 150, b),
            ("C45", "Vergütungsstahl", "1.0503 C45 / C45E", 7.85, 2.20, 100, b),
            ("42CrMo4", "Vergütungsstahl", "1.7225 42CrMo4 vergütet", 7.85, 2.90, 85, b),
            ("1.4301", "Edelstahl", "X5CrNi18-10 (V2A)", 7.90, 5.00, 100, b),
            ("1.4305", "Edelstahl", "X8CrNiS18-9 Automaten-Edelstahl", 7.90, 5.40, 130, b),
            ("1.4404", "Edelstahl", "X2CrNiMo17-12-2 (V4A)", 8.00, 6.20, 85, b),
            ("EN AW-6082", "Aluminium", "AlMgSi1 / AlSi1MgMn T6", 2.70, 5.50, 100, b),
            ("EN AW-7075", "Aluminium", "AlZn5,5MgCu T651", 2.81, 9.50, 110, b),
            ("CW614N", "Messing", "CuZn39Pb3 Automatenmessing", 8.47, 9.00, 150, b),
            ("POM", "Kunststoff", "POM-C natur", 1.41, 9.00, 100, b),
            ("PA6", "Kunststoff", "PA6 natur", 1.14, 7.50, 100, b)]


def beispiel_blech_werkstoffe():
    """Blech-Werkstoffe für den Richtpreis (Beispielpreise je kg Tafel, bitte durch eigene ersetzen)."""
    st, es, al, b = "Stahl", "Edelstahl", "Aluminium", "Richtwert, bitte anpassen"
    return [("S235JR", st, "S235JR EN 10025-2 warmgewalzt", 7.85, 1.10, 0.33, b),
            ("S355MC", st, "S355MC EN 10149-2", 7.85, 1.25, 0.33, b),
            ("DC01", st, "DC01 EN 10130 kaltgewalzt", 7.85, 1.20, 0.33, b),
            ("DX51D+Z275", st, "DX51D+Z275 feuerverzinkt", 7.85, 1.35, 0.33, b),
            ("1.4301 2B", es, "X5CrNi18-10 kaltgewalzt 2B", 7.90, 3.80, 0.33, b),
            ("1.4301 K240", es, "X5CrNi18-10 geschliffen K240, foliert", 7.90, 4.40, 0.33, b),
            ("1.4571 2B", es, "X6CrNiMoTi17-12-2 kaltgewalzt 2B", 8.00, 5.50, 0.33, b),
            ("AlMg3", al, "EN AW-5754 H111", 2.66, 4.20, 0.33, b),
            ("AlMg4,5Mn", al, "EN AW-5083 H111", 2.66, 4.80, 0.33, b)]


# Richtwerte Faserlaser etwa 6 kW, Flachbett: (Dicke bis, Vorschub Außenkontur, Einstechzeit); Innenkonturen halb
BLECHLASER_RICHTWERTE = {
    ("Stahl", "N₂"): [(1, 30000, 0.2), (2, 18000, 0.3), (3, 10000, 0.3), (4, 6500, 0.5), (5, 4500, 0.6),
                      (6, 3200, 0.8)],
    ("Stahl", "O₂"): [(8, 2600, 1.0), (10, 2000, 1.5), (12, 1600, 2.0), (15, 1200, 3.0), (20, 800, 4.0)],
    ("Edelstahl", "N₂"): [(1, 32000, 0.2), (2, 16000, 0.3), (3, 8500, 0.3), (4, 5500, 0.5), (5, 3800, 0.6),
                          (6, 2600, 0.8), (8, 1400, 1.2), (10, 900, 1.8), (12, 600, 2.5), (15, 400, 3.5),
                          (20, 200, 5.0)],
    ("Aluminium", "N₂"): [(1, 30000, 0.2), (2, 15000, 0.3), (3, 8000, 0.3), (4, 5500, 0.5), (5, 3800, 0.6),
                          (6, 2500, 0.8), (8, 1300, 1.2), (10, 800, 1.8), (12, 550, 2.5), (15, 350, 3.5),
                          (20, 180, 5.0)]}


def beispiel_blech_kfaktoren():
    """K-Faktoren nach DIN 6935 (k = (0,65 + 0,5·lg(ri/s)) / 2, höchstens 0,5) an der oberen Grenze je Bereich
    Innenradius ÷ Dicke; ri = s ergibt wie bisher 0,33. Beispielwerte, gleich für alle Kategorien und Dicken."""
    b = "Beispiel nach DIN 6935, bitte anpassen"
    stufen = ((0.5, 0.25), (1, 0.33), (2, 0.4), (3, 0.44), (5, 0.5), (1000, 0.5))
    return [(kat, 100, ri, k, b) for kat in ("Stahl", "Edelstahl", "Aluminium") for ri, k in stufen]


def beispiel_blechlaser():
    return [(kat, gas, d, v, round(v * 0.5, -1), ein, None, "Richtwert Faser 6 kW")
            for (kat, gas), stufen in BLECHLASER_RICHTWERTE.items() for d, v, ein in stufen]


def beispiel_werkstoffe():
    """Werkstoffe mit Kategorie (Beispiel-Tonnenpreise, bitte durch eigene ersetzen) und Lasereigenschaften
    (Rohrart, Schneidgas, Vorschub-Faktor, Laser, Laser-Hinweis; Richtwerte, Patrick 24.10.2026). Je Zeile alle
    Felder der Tabelle Werkstoffe in deren Reihenfolge (Anfrage-Spalten, Teuerungszuschlag, CO₂-Faktor und
    Archiviert leer)."""
    return [w[:9] + (None, None, None) + w[9:] + (None, None, None, None, None) for w in _BEISPIEL_WERKSTOFFE]


_ST, _ES, _AL, _BM = "Stahl", "Edelstahl", "Aluminium", "Buntmetall"
_ROHR_S, _PRAEZ = "EN 10219 kaltgefertigt, geschweißt", "EN 10305-3 Präzisionsstahlrohr, geschweißt, maßgewalzt"
_ROHR_W, _ROHR_E = "EN 10210 warmgefertigt", "EN 10217-7 / ASTM A554"
_GS, _NL, _SP = ROHRARTEN[:3]
_N2, _O2 = GAS_VORGABEN[1:]
_ZINK = "verzinkt: Zinkdampf, Absaugung prüfen; nur N₂ (O₂ brennt die Zinkschicht ab), leichter Grat innen"
_ZUNDER = "warmgefertigt: Zunder auf der Oberfläche, Vorschub etwas geringer, Einstich unruhiger"
_HOCHFEST = "hochfest: Vorschub etwas geringer, Kante bei O₂ härter (Gewinde/Senkungen prüfen)"
_BUNT = "stark reflektierend: nur Faserlaser"
# (Werkstoff-ID, Kategorie, Werkstoff, Werkstoff-Nr., Norm, Dichte, Bemerkung, Tonnenpreis, Angebotstext,
#  Rohrart, Schneidgas, Vorschub-Faktor, Laser, Laser-Hinweis)
_BEISPIEL_WERKSTOFFE = [
    ("S235-10219", _ST, "S235JRH", "1.0039", _ROHR_S, 7.85, "Beispiel", 1000, "S235 EN10219", _GS),
    ("S355-10219", _ST, "S355J2H", "1.0576", _ROHR_S, 7.85, "Beispiel", 1050, "S355 EN10219", _GS),
    ("E235-10305", _ST, "E235", "1.0308", _PRAEZ, 7.85, "Beispiel", 1150, "E235 EN10305-3", _GS),
    ("E355-10305", _ST, "E355", "1.0580", _PRAEZ, 7.85, "Beispiel", 1250, "E355 EN10305-3", _GS),
    ("1.4301", _ES, "X5CrNi18-10", "1.4301", _ROHR_E, 7.90, "Beispiel", 4200, "1.4301 EN10217-7", _GS),
    ("1.4307", _ES, "X2CrNi18-9", "1.4307", _ROHR_E, 7.90, "Beispiel", 4300, "1.4307 EN10217-7", _GS),
    ("1.4404", _ES, "X2CrNiMo17-12-2", "1.4404", _ROHR_E, 8.00, "Beispiel", 5600, "1.4404 EN10217-7", _GS),
    ("1.4571", _ES, "X6CrNiMoTi17-12-2", "1.4571", _ROHR_E, 8.00, "Beispiel", 5900, "1.4571 EN10217-7", _GS, None,
     0.95),
    ("1.4509", _ES, "X2CrTiNb18", "1.4509", "EN 10296-2 (ferritisch)", 7.70, "Beispiel", 3600, "1.4509 EN10296-2",
     _GS),
    ("AW6060-T66", _AL, "EN AW-6060 T66", "3.3206", "EN 755-2", 2.70, "Beispiel", 4500, "EN AW-6060 T66", _SP),
    ("AW6063-T66", _AL, "EN AW-6063 T66", None, "EN 755-2", 2.70, "Beispiel", 4600, "EN AW-6063 T66", _SP),
    ("AW6082-T6", _AL, "EN AW-6082 T6", "3.2315", "EN 755-2", 2.70, "Beispiel", 4800, "EN AW-6082 T6", _SP),
    # seit 24.10.2026: typische Rohr- und Profilwerkstoffe am Rohrlaser
    ("S355-10210", _ST, "S355J2H", "1.0576", _ROHR_W, 7.85, "Beispiel", 1100, "S355 EN10210", _GS, None, 0.95, None,
     _ZUNDER),
    ("DX51D+Z275", _ST, "DX51D+Z275", "1.0226", "EN 10305-3 / EN 10346 sendzimirverzinkt", 7.85, "Beispiel", 1300,
     "DX51D+Z275 sendzimirverzinkt", _GS, _N2, 0.90, None, _ZINK),
    ("E195-10305", _ST, "E195", "1.0034", _PRAEZ, 7.85, "Beispiel", 1150, "E195 EN10305-3", _GS),
    ("P235TR1", _ST, "P235TR1", "1.0254", "EN 10217-1 geschweißt (Leitungsrohr)", 7.85, "Beispiel", 1100,
     "P235TR1 EN10217-1", _GS),
    ("P235GH-10216", _ST, "P235GH", "1.0345", "EN 10216-2 nahtlos (Kesselrohr)", 7.85, "Beispiel", 1400,
     "P235GH EN10216-2 nahtlos", _NL),
    ("S420MH", _ST, "S420MH", "1.8750", _ROHR_S + " (Feinkorn)", 7.85, "Beispiel", 1250, "S420MH EN10219", _GS, None,
     0.95, None, _HOCHFEST),
    ("S460MH", _ST, "S460MH", "1.8953", _ROHR_S + " (Feinkorn)", 7.85, "Beispiel", 1350, "S460MH EN10219", _GS, None,
     0.95, None, _HOCHFEST),
    ("S355J2WH", _ST, "S355J2WH", "1.8965", "EN 10219 wetterfest (Corten)", 7.85, "Beispiel", 1600,
     "S355J2WH wetterfest", _GS, None, 0.95, None, "wetterfest: Kante mit N₂ schneiden, damit die Patina gleichmäßig "
     "wächst"),
    ("1.4541", _ES, "X6CrNiTi18-10", "1.4541", _ROHR_E, 7.90, "Beispiel", 4600, "1.4541 EN10217-7", _GS, None, 0.95),
    ("1.4016", _ES, "X6Cr17", "1.4016", "EN 10296-2 (ferritisch)", 7.70, "Beispiel", 2900, "1.4016 EN10296-2", _GS),
    ("1.4003", _ES, "X2CrNi12", "1.4003", "EN 10296-2 (ferritisch, 3CR12)", 7.70, "Beispiel", 2600,
     "1.4003 EN10296-2", _GS, None, 0.95),
    ("1.4462", _ES, "X2CrNiMoN22-5-3", "1.4462", "EN 10217-7 (Duplex)", 7.80, "Beispiel", 8000, "1.4462 Duplex", _GS,
     _N2, 0.80, None, "Duplex: zäh, Vorschub rund 20 % geringer, nur N₂"),
    ("AW6061-T6", _AL, "EN AW-6061 T6", "3.3211", "EN 755-2", 2.70, "Beispiel", 5000, "EN AW-6061 T6", _SP),
    ("AW6005A-T6", _AL, "EN AW-6005A T6", "3.3210", "EN 755-2", 2.70, "Beispiel", 4700, "EN AW-6005A T6", _SP),
    ("CuZn37", _BM, "CuZn37 (Messing)", "CW508L", "EN 12449 nahtlos gezogen", 8.44, "Beispiel", 7500,
     "Messing CuZn37", _NL, _N2, None, NUR_FASER, "Messing " + _BUNT + ", N₂"),
    ("Cu-DHP", _BM, "Cu-DHP (Kupfer)", "CW024A", "EN 12449 / EN 1057 nahtlos", 8.94, "Beispiel", 9500,
     "Kupfer Cu-DHP", _NL, _O2, None, NUR_FASER, "Kupfer " + _BUNT + ", mit O₂, Vorschub gering"),
    # seit 20.11.2026: Güten aus Patricks ERP-Export (S235 EN 10210 gibt es nicht, entfernt)
    ("S275-10219", _ST, "S275J0H", "1.0149", _ROHR_S, 7.85, "Beispiel", 1030, "S275 EN10219", _GS),
    ("S195T-10255", _ST, "S195T", "1.0026", "EN 10255 / EN 10217-1 geschweißt (Gewinderohr)", 7.85, "Beispiel", 1000,
     "S195T EN10255", _GS),
    ("P235TR2-10216", _ST, "P235TR2", "1.0255", "EN 10216-1 nahtlos (Leitungsrohr)", 7.85, "Beispiel", 1350,
     "P235TR2 EN10216-1 nahtlos", _NL)]
ERP_BEISPIEL_WERKSTOFFE = ("S275-10219", "S195T-10255", "P235TR2-10216")
_BEISPIEL_WERKSTOFFE = [w + (None,) * (14 - len(w)) for w in _BEISPIEL_WERKSTOFFE]
# bis Schema 54 vorhandene Beispielwerkstoffe (bekommen beim Update nur ihre leeren Lasereigenschaften)
ALTE_BEISPIEL_WERKSTOFFE = tuple(w[0] for w in _BEISPIEL_WERKSTOFFE[:12])


def beispiel_oberflaechen():
    """Oberflächen des Rohmaterials (Beispiel-Aufpreise, bitte durch eigene ersetzen)."""
    return [(ROH, None, 0.0, None, "ohne Aufpreis; leer in der Position heißt ebenfalls roh"),
            ("gestrahlt", None, 1.50, "gestrahlt", "Beispielpreis; Stahl SA 2½, Edelstahl glasperlgestrahlt"),
            ("K240", "Edelstahl", 2.20, "Oberfläche K240 geschliffen", "Beispielpreis"),
            ("K320", "Edelstahl", 2.80, "Oberfläche K320 geschliffen", "Beispielpreis"),
            ("gebeizt", "Edelstahl", 1.20, "gebeizt und passiviert", "Beispielpreis"),
            ("E6/EV1", "Aluminium", 3.50, "E6/EV1 eloxiert", "Beispielpreis")]


# 3D-Bearbeitung je Maschine (Patrick 22.10.2026, F2 a): keine vorbelegt; Grenzen ±45°, Greifmaß 300 mm, Zusatzzeit
# 0 s, Faktor 1 – (verfügbar, Schwenk min., Schwenk max., Greifmaß, Zusatzzeit, Faktor)
MASCHINE_3D = ("nein", -45, 45, 300, 0, 1.0)
# Maschinen (Werte von Patrick, 20.10.2026): T03 Trumpf CO₂-Laser, T11 Trumpf und LT7 Adige Faserlaser
BEISPIEL_MASCHINEN = [
    ("T03", "Trumpf", 10, 142, 0.2, 6500, 150.00, 10, 50, 3, 8, 5, 5, 24, 29, "CO₂-Laser", 255, 36, 2500, *MASCHINE_3D),
    ("T11", "Trumpf", 10, 142, 0.2, 6500, 150.00, 10, 50, 3, 8, 5, 5, 24, 29, "Faserlaser", 255, 36, 2500, *MASCHINE_3D),
    ("LT7", "Adige", 10, 120, 0.2, 6500, 150.00, 10, 50, 3, 8, 5, 5, 24, 29, "Faserlaser", 214, 23, 2500, *MASCHINE_3D)]
# Dynamik-Richtwerte (Patrick 12.11.2026 „T03 T11 LT7 eintragen“): Trumpf und Adige veröffentlichen keine Achswerte;
# geschätzt aus Vergleichsmaschinen (Mazak FT-150 150 m/min/150 U/min, RVD 120 m/min/2 G/200 U/min, ART 510 schwer
# 60 m/min/0,5 G/40 U/min). (Eilgang X [m/min], Beschleunigung X [m/s²], Drehzahl [U/min], Drehbeschl. [°/s²],
# Schneidbeschleunigung [m/s²]); beim Update nur in leere Felder eingetragen (datenbank._dynamik_ergaenzen)
DYNAMIK_FELDER = ("eilgang_x", "beschl_x", "drehzahl", "beschl_dreh", "beschl_schnitt")
DYNAMIK_RICHTWERTE = {"T03": (80, 8, 100, 600, 2), "T11": (100, 10, 120, 3000, 3), "LT7": (100, 10, 150, 3000, 3)}
# Drehbeschleunigung bis 0.9.349 (T11 800, LT7 1000 °/s²): unverändert ersetzt das Update einmalig durch 3.000 °/s²
# (Plan „Laserzeit vollständig berechnen“ F1a, Patrick 16.11.2026; Datenblätter 0,6–2,7 G, XT bis 7.000 °/s²)
ALTE_DREHBESCHL = {"T11": 800, "LT7": 1000}
# Einstechen berechnen (Plan „Laserzeit vollständig berechnen“ E1, Patrick 16.11.2026): Laserleistung [kW], Grundzeit
# [s], Einstichüberwachung (T11: Trumpf PierceLine); beim Update nur in leere Felder (datenbank._einstich_ergaenzen)
EINSTICH_FELDER = ("laser_kw", "einstich_grund", "einstich_ueberwachung")
EINSTICH_RICHTWERTE = {"T03": (3.2, 0.15, "nein"), "T11": (4.0, 0.15, "ja"), "LT7": (3.0, 0.15, "nein")}
# Phase 3 (E4-E6, Patrick 16.11.2026): Richtwerte, beim Update nur in leere Felder und nur dort, wo der feste Wert noch
# der Werkswert ist (datenbank._zeiten_ergaenzen). Kopfhub: Bodor SK Z 60 m/min, ~1 G; Hub 3 mm und Einschwingen
# 0,05 s geschätzt. Stangenwechsel: Laden 8 s (Bodor SK), Spannen 3 s, Vermessen so, dass 6,5-m-Stangen wie bisher
# 24 s (SN + 5 s = 29 s) ergeben; Länge und Eilgang X ändern den Wert. Entladen 2 s. Messen: 10 mm mit 600 mm/min
# je Punkt hin und zurück (schnell 2 Punkte = 4 s, sorgfältig 4 = 8 s wie bisher). Von Hand (Schätzung nach MTM-Art):
# 5 s + 1,5 s je kg + 2 s je m (6-m-Stange 30 kg ≈ 62 s, Teil 2 m 15 kg ≈ 31 s wie bisher 60/30 s).
ZEITEN_FELDER = ("hub_z", "eilgang_z", "beschl_z", "zeit_regelung", "zeit_laden", "laden_parallel", "zeit_spannen",
                 "zeit_vermessen", "zeit_naht", "zeit_entladen", "antast_weg", "antast_v", "hand_grund", "hand_je_kg",
                 "hand_je_m", "entladen_grund", "entladen_je_m", "entladen_je_kg", "anfahrweg_zugabe")
ZEITEN_RICHTWERTE = {m: (3, 60, 10, 0.05, 8, "nein", 3, 8 if m == "T03" else 9, 5, 2, 10, 600, 5, 1.5, 2, 1, 0.3, 0.1, 1)
                     for m in ("T03", "T11", "LT7")}
# Phase 5 (Patrick 16.11.2026 „Kopf heben bei Drehung um das Material und bei längeren Wegen“): Kopf heben ab 20 mm
# Weg, 5 mm Sicherheitsabstand über der Ecke, Froschsprung ja (Faserlaser-Rohrmaschinen heben während der Fahrt);
# beim Update einmal in leere Felder (datenbank._richtwerte_vorbelegen, Merker richtwerte_kopfweg)
# Vorschub-Ausnutzung 90 % (Puffer: der Vorschub der Tabelle wird im Mittel nicht erreicht), volle Dynamik bis 30 kg
# bewegtes Gewicht, darunter höchstens auf 30 % (Schätzung; Patrick 16.11.2026 „je länger, umso langsamer“)
# Phase 6 G2: mit Bahnrechnung (Anfahren/Bremsen je Kontur) nur noch 97 % Restpuffer für die Regelung
KOPFWEG_FELDER = ("hub_ab_weg", "hub_sicherheit", "froschsprung", "vorschub_ausnutzung", "dyn_voll_kg", "dyn_min",
                  "vorschub_rest")
KOPFWEG_RICHTWERTE = {m: (20, 5, "ja", 90, 30, 30, 97) for m in ("T03", "T11", "LT7")}
# 0.9.368 hatte „Kopf heben ab Weg“ 100 mm vorbelegt (Missverständnis); Patrick 17.11.2026 „Nein 100 mm darf keine
# unbearbeitete Geometrie liegen“ -> wieder 20 mm, die 100 mm sind die Einstellung „ueberfahren_max“ (Schneidfolge)
FALSCHER_HUB_AB_WEG = 100
# Phase 7 (Patrick 16.11.2026 „bei Aluminium passen die Zeiten von PROfirst und BLM/Adige nicht, mindestens doppelt“,
# Freigabe „Faktoren je Werkstoff, Alu 2,0“): Aluminium Schneiden, Einstechen, Ecken × 2,0; Verfahren und Nebenzeit
# bleiben (leer = 1). Beim Update einmal in leere Felder (datenbank._richtwerte_vorbelegen, Merker richtwerte_werkstoff)
KATEGORIE_KURZ = {"Edelstahl": "es", "Aluminium": "alu", "Buntmetall": "bunt"}
WERKSTOFF_FELDER = ("faktor_schneiden_alu", "faktor_einstechen_alu", "faktor_ecken_alu")
WERKSTOFF_RICHTWERTE = {m: (2.0, 2.0, 2.0) for m in ("T03", "T11", "LT7")}
# Weitere Rechenwerte (Patrick 16.11.2026 „Alle Werte zur Berechnung mit recherchierten Werten füllen, dass kein
# fester Wert genommen wird“): Grenzen aus den Datenblättern (Trumpf TruLaser Tube 5000 fiber: Rohr ab 0,5 in ≈ 13 mm,
# Rohteil bis 162,5 kg mit LoadMaster Tube 6,5 m, Entladeeinheit 3 m; BLM Adige LT7: Rohr bis 152,4 mm (ab 12 mm),
# 23 kg/m ≈ 150 kg je 6,5-m-Stange, Laden ab 1,9 m, Entladen 4,5 m); T03 (CO₂, Trumpf) wie T11. Übrige Werte
# geschätzt: Entladen von Hand über 25 kg (Lastenhandhabung), schwere Stange ab 100 kg + 30 s (Kran), Ausrichten
# asymmetrischer Profile 10 s, Handling ab 3 m oder 15 kg + 10 s, Abfall über 100 mm zerteilen, langsamer ab 6 mm mit
# N₂, kleines Rohr bis Hüllkreis 20 mm, Rüsten je weiterer Profilform 5 min, Sonderprofil 15 min. Beim Update einmal
# in leere Felder (datenbank._richtwerte_vorbelegen, Merker richtwerte_weitere); später „Richtwerte aktualisieren …“
WEITERE_FELDER = ("min_huellkreis", "max_stange_kg", "lademinimum", "entlade_laenge", "entlade_kg", "schwer_ab_kg",
                  "zeit_schwer", "zeit_ausrichten", "handling_laenge", "handling_kg", "zeit_handling", "abfall_max",
                  "beschleunigung_dick", "kleines_rohr_bis", "ruest_form", "ruest_sonder")
_WEITERE_TRUMPF = (13, 162, 2000, 3000, 25, 100, 30, 10, 3000, 15, 10, 100, "ja", 20, 5, 15)
WEITERE_RICHTWERTE = {"T03": _WEITERE_TRUMPF, "T11": _WEITERE_TRUMPF,
                      "LT7": (12, 150, 1900, 4500, 25, 100, 30, 10, 3000, 15, 10, 100, "ja", 20, 5, 15)}
# Herkunft der Richtwerte je Feld (Fenster „Richtwerte aktualisieren“); nicht genannte Felder: Schätzung
RICHTWERT_QUELLE = {
    "min_huellkreis": "Datenblatt (Trumpf: Rohr ab 0,5 in; BLM LT7 ab 12 mm)",
    "max_stange_kg": "Datenblatt (Trumpf LoadMaster Tube 6,5 m 162,5 kg; BLM LT7 23 kg/m × 6,5 m)",
    "lademinimum": "Datenblatt BLM LT7 (Laden ab 1,9 m); Trumpf geschätzt 2 m",
    "entlade_laenge": "Datenblatt (Trumpf Entladeeinheit 3 m; BLM LT7 4,5 m)",
    "entlade_kg": "Lastenhandhabung von Hand bis 25 kg",
    "eilgang_x": "geschätzt aus Vergleichsmaschinen (Mazak, RVD)", "beschl_x": "geschätzt aus Vergleichsmaschinen",
    "drehzahl": "geschätzt aus Vergleichsmaschinen", "beschl_dreh": "geschätzt (Plan Laserzeit F1)",
    "laser_kw": "Angabe Patrick (20.10.2026)", "faktor_schneiden_alu": "Erfahrung Patrick: Alu mindestens doppelt",
    "faktor_einstechen_alu": "Erfahrung Patrick: Alu mindestens doppelt",
    "faktor_ecken_alu": "Erfahrung Patrick: Alu mindestens doppelt",
    "zeit_laden": "Bodor SK (Laden 8 s)", "eilgang_z": "Bodor SK (Z 60 m/min)"}
# Felder, die nur eingetragen werden, solange der feste Wert der Maschine leer bzw. der Werkswert ist
ZEITEN_NUR_WENN = {"zeit_laden": ("stangenwechsel", 24), "laden_parallel": ("stangenwechsel", 24),
                   "zeit_spannen": ("stangenwechsel", 24), "zeit_vermessen": ("stangenwechsel", 24),
                   "zeit_naht": ("stangenwechsel_sn", 29), "zeit_entladen": ("zeit_teil", None),
                   "antast_weg": ("zeit_messen_schnell", None), "antast_v": ("zeit_messen_schnell", None),
                   "hand_grund": ("zeit_hand_laden", None), "hand_je_kg": ("zeit_hand_laden", None),
                   "hand_je_m": ("zeit_hand_laden", None), "entladen_grund": ("zeit_teil", None),
                   "entladen_je_m": ("zeit_teil", None), "entladen_je_kg": ("zeit_teil", None)}
# Stangenwechsel bis 0.8.9 (ein Wert je Maschine); seit 0.8.10 normal 24 s und mit Schweißnaht-Vorgabe (SN) 29 s
ALTER_STANGENWECHSEL = {"T03": 29, "T11": 29, "LT7": 25}
LASER = {"T03": "CO₂", "T11": "Faser", "LT7": "Faser"}
# Laserleistung laut Patrick (20.10.2026): T03 3,2 kW, T11 4 kW, LT7 3 kW
LEISTUNG = {"T03": 3.2, "T11": 4.0, "LT7": 3.0}

# Bis 0.5.8: Beispielmaschinen RL-1/RL-2 (Werte ab 'endbeschnitt'); unverändert werden sie beim Update zu T03/T11
ALTE_MASCHINEN = {"RL-1": ("T03", (20, 80, 0.3, 6500, 120.00, 10, 50, 2, 15, 30)),
                  "RL-2": ("T11", (15, 120, 0.3, 8500, 140.00, 10, 50, 2, 20, 40))}
MASCHINE_WERTE = ("endbeschnitt", "greiferrest", "schnittverlust", "max_stange", "stundensatz", "kontur_klein",
                  "kontur_mittel", "abstand", "ruestzeit", "stangenwechsel")

# Richtwerte Schneiddaten je Maschine, Kategorie und Gas: [(Wandstärke bis, Vorschub groß, Einstechzeit)].
# Herkunft (Stand 21.10.2026): Rohr-Schnitttabellen Faserlaser 3 und 4 kW (GWEIKE, Fiber Laser Tube Cutting
# Parameters), keine Trumpf- oder Adige-Werte. Am Rohr begrenzt bei dünnen Wänden die Drehachse (bis 2 mm höchstens
# 7.000–8.000 mm/min), mehr Leistung hilft erst ab 3 mm: T11 (4 kW) hat bis 2 mm die Werte von LT7 (3 kW), darüber
# rund 30 % mehr. Stahl mit N₂ bis 4 mm (Patrick 21.10.2026: saubere Kante), darüber O₂; Edelstahl und Aluminium nur
# N₂. CO₂ (T03): Schätzwerte (keine öffentliche Tabelle), Stahl mit N₂ bis 2 mm, Aluminium nur bis 6 mm.
_FASER_3KW = {
    ("Stahl", "N₂"): [(1, 8000, 0.1), (1.5, 7500, 0.15), (2, 7000, 0.2), (3, 4500, 0.3), (4, 3500, 0.5)],
    ("Stahl", "O₂"): [(5, 2200, 0.8), (6, 2000, 1.0), (8, 1300, 1.5), (10, 1200, 2.0), (12, 800, 3.0)],
    ("Edelstahl", "N₂"): [(1, 7000, 0.1), (1.5, 6500, 0.15), (2, 6000, 0.2), (3, 4500, 0.3), (4, 3500, 0.5),
                          (5, 2200, 0.7), (6, 1500, 0.8), (8, 800, 1.2), (10, 500, 1.6)],
    ("Aluminium", "N₂"): [(1, 7000, 0.1), (1.5, 6500, 0.15), (2, 6000, 0.2), (3, 4000, 0.3), (4, 3000, 0.5),
                          (5, 2000, 0.7), (6, 1100, 0.8), (8, 550, 1.2)]}
_FASER_4KW = {
    ("Stahl", "N₂"): [(1, 8000, 0.1), (1.5, 7500, 0.15), (2, 7000, 0.2), (3, 5800, 0.3), (4, 4500, 0.5)],
    ("Stahl", "O₂"): [(5, 2700, 0.8), (6, 2600, 1.0), (8, 2100, 1.5), (10, 1300, 2.0), (12, 1100, 3.0)],
    ("Edelstahl", "N₂"): [(1, 7000, 0.1), (1.5, 6500, 0.15), (2, 6000, 0.2), (3, 5800, 0.3), (4, 4500, 0.5),
                          (5, 2900, 0.7), (6, 2000, 0.8), (8, 1000, 1.2), (10, 650, 1.6)],
    ("Aluminium", "N₂"): [(1, 7000, 0.1), (1.5, 6500, 0.15), (2, 6000, 0.2), (3, 5200, 0.3), (4, 3900, 0.5),
                          (5, 2600, 0.7), (6, 1400, 0.8), (8, 700, 1.2)]}
_CO2 = {
    ("Stahl", "N₂"): [(1, 6000, 0.15), (1.5, 5000, 0.2), (2, 4000, 0.3)],
    ("Stahl", "O₂"): [(3, 3000, 0.5), (4, 2600, 0.7), (5, 2300, 1.0), (6, 2000, 1.3), (8, 1500, 1.8),
                      (10, 1100, 2.5), (12, 850, 3.5)],
    ("Edelstahl", "N₂"): [(1, 6000, 0.15), (1.5, 5000, 0.2), (2, 4000, 0.3), (3, 2500, 0.5), (4, 1700, 0.8),
                          (5, 1200, 1.0), (6, 900, 1.2), (8, 500, 1.8)],
    ("Aluminium", "N₂"): [(1, 5500, 0.15), (1.5, 4500, 0.2), (2, 3500, 0.3), (3, 2000, 0.5), (4, 1300, 0.8),
                          (5, 900, 1.0), (6, 600, 1.2)]}
# Buntmetall (24.10.2026): nur Faser (CO₂ reflektiert), Messing mit N₂, Kupfer mit O₂; Schätzwerte nach Faser-
# Rohrtabellen, bitte mit echten Schnitten abgleichen. T03 (CO₂) bekommt keine Zeilen.
_FASER_3KW[("Buntmetall", "N₂")] = [(1, 6000, 0.2), (1.5, 5000, 0.3), (2, 3500, 0.4), (3, 1800, 0.6), (4, 1000, 0.8),
                                   (5, 600, 1.0)]
_FASER_3KW[("Buntmetall", "O₂")] = [(1, 4000, 0.2), (1.5, 3000, 0.3), (2, 1800, 0.5), (3, 900, 0.8), (4, 500, 1.2)]
_FASER_4KW[("Buntmetall", "N₂")] = [(1, 6000, 0.2), (1.5, 5000, 0.3), (2, 3500, 0.4), (3, 2300, 0.6), (4, 1300, 0.8),
                                   (5, 800, 1.0)]
_FASER_4KW[("Buntmetall", "O₂")] = [(1, 4000, 0.2), (1.5, 3000, 0.3), (2, 1800, 0.5), (3, 1200, 0.8), (4, 650, 1.2)]
# Stand 21.10.2026 (0.6.19 bis 0.9.196): unveränderte Zeilen dieser Fassung ersetzt das Update einmalig
_RICHTWERTE_2110 = {m: {k: list(v) for k, v in t.items()} for m, t in
                    (("T03", _CO2), ("T11", _FASER_4KW), ("LT7", _FASER_3KW))}
# Abgleich mit Schneidtabellen 29.10.2026 (Freigabe Patrick „1a 2a 3a 4a 5c“): V1 Stahl N₂ 3–4 mm vorsichtig
# geschätzt (keine Herstellerwerte bei 3–4 kW, N₂ bleibt bis 4 mm), V2/V3 Edelstahl auf die Untergrenze der GWEIKE-
# Rohrtabellen, V5 Einstechzeit Edelstahl nach Hypertherm HFL030 (3 kW, Flachbett)
_VORSCHUB_2910 = {("LT7", "Stahl", "N₂"): {3: 3500, 4: 2500}, ("T11", "Stahl", "N₂"): {3: 4000, 4: 3000},
                  ("LT7", "Edelstahl", "N₂"): {3: 5000, 4: 4500}, ("T11", "Edelstahl", "N₂"): {6: 2200}}
EINSTECHEN_EDELSTAHL = {1: 0.2, 1.5: 0.2, 2: 0.2, 3: 0.5, 4: 0.5, 5: 0.5, 6: 1.0, 8: 1.5, 10: 2.0}
# V4: Trumpf TruLaser Tube 5000 fiber mit TruFiber 4001 (T11) schneidet am Rohr höchstens 10 mm Baustahl, 6 mm
# Edelstahl und Aluminium, 5 mm Kupfer/Messing (Technische Daten Trumpf); Zeilen darüber entfallen, das Programm
# warnt dann statt zu rechnen (rechnen.wand_ueber_schneiddaten)
GRENZE_WAND = {"T11": {"Stahl": 10, "Edelstahl": 6, "Aluminium": 6, "Buntmetall": 5}}
GRENZE_TEXT = {"T11": "Grenze Trumpf TruLaser Tube 5000 fiber 4 kW"}
for (_m, _kat, _gas), _neu in _VORSCHUB_2910.items():
    {"LT7": _FASER_3KW, "T11": _FASER_4KW}[_m][(_kat, _gas)] = [
        (w, _neu.get(w, v), e) for w, v, e in {"LT7": _FASER_3KW, "T11": _FASER_4KW}[_m][(_kat, _gas)]]
for _t in (_FASER_3KW, _FASER_4KW):
    _t[("Edelstahl", "N₂")] = [(w, v, EINSTECHEN_EDELSTAHL.get(w, e)) for w, v, e in _t[("Edelstahl", "N₂")]]
for _m, _grenzen in GRENZE_WAND.items():
    _t = {"T11": _FASER_4KW}[_m]
    for (_kat, _gas), _stufen in list(_t.items()):
        _t[(_kat, _gas)] = [z for z in _stufen if z[0] <= _grenzen.get(_kat, 1000)]
RICHTWERTE = {"T03": _CO2, "T11": _FASER_4KW, "LT7": _FASER_3KW}
# Herkunft je Zeile für die Bemerkung (V6): Wandstärken mit Werten aus den GWEIKE-Rohrtabellen je Leistung
_GWEIKE = {("Stahl", "N₂"): {3: (1, 1.5, 2), 4: (1, 1.5, 2)}, ("Stahl", "O₂"): {3: (6, 8, 10, 12), 4: (6, 8, 10, 12)},
           ("Edelstahl", "N₂"): {3: (1, 1.5, 2, 3, 4, 6), 4: (1, 1.5, 2, 3, 4, 6)}}
# Richtwerte 0.5.13 bis 0.6.18 (Flachbett-Tabellen mit ≈ 40 % Rohrabschlag, T11 = Faser × 1,2); unveränderte Zeilen
# dieser Fassung ersetzt das Update einmalig (Datenbank._richtwerte_anpassen)
_ALTE_FAKTOR = {"T03": 1.0, "T11": 1.2, "LT7": 1.0}
_ALTE_RICHTWERTE = {
    "Faser": {
        ("Stahl", "N₂"): [(1, 12000, 0.1), (1.5, 10000, 0.15), (2, 8000, 0.2), (3, 5000, 0.3), (4, 3200, 0.5)],
        ("Stahl", "O₂"): [(5, 2600, 0.8), (6, 2200, 1.0), (8, 1600, 1.5), (10, 1200, 2.0), (12, 900, 3.0)],
        ("Edelstahl", "N₂"): [(1, 11000, 0.1), (1.5, 9000, 0.15), (2, 7000, 0.2), (3, 4200, 0.3), (4, 2800, 0.5),
                              (5, 1900, 0.7), (6, 1300, 0.8), (8, 700, 1.2), (10, 450, 1.6)],
        ("Aluminium", "N₂"): [(1, 10000, 0.1), (1.5, 8500, 0.15), (2, 7000, 0.2), (3, 4000, 0.3), (4, 2600, 0.5),
                              (5, 1700, 0.7), (6, 1100, 0.8), (8, 550, 1.2)]},
    "CO₂": {
        ("Stahl", "N₂"): [(1, 6000, 0.15), (1.5, 5000, 0.2), (2, 4000, 0.3)],
        ("Stahl", "O₂"): [(3, 3000, 0.5), (4, 2600, 0.7), (5, 2300, 1.0), (6, 2000, 1.3), (8, 1500, 1.8),
                          (10, 1100, 2.5), (12, 850, 3.5)],
        ("Edelstahl", "N₂"): [(1, 6000, 0.15), (1.5, 5000, 0.2), (2, 4000, 0.3), (3, 2500, 0.5), (4, 1700, 0.8),
                              (5, 1200, 1.0), (6, 900, 1.2), (8, 500, 1.8)],
        ("Aluminium", "N₂"): [(1, 5500, 0.15), (1.5, 4500, 0.2), (2, 3500, 0.3), (3, 2000, 0.5), (4, 1300, 0.8),
                              (5, 900, 1.0), (6, 600, 1.2)]}}
# Vorschub Gravur: 3.000 mm/min für alle Maschinen (Patrick, 21.10.2026); bis 0.6.3 Faser 15.000, CO₂ 10.000
GRAVUR = {"Faser": 3000, "CO₂": 3000}
ALTE_GRAVUR = (15000, 10000)
RICHTWERT_TEXT = {"Faser": "Beispiel: Richtwert Faserlaser", "CO₂": "Beispiel: Richtwert CO₂-Laser"}


def richtwert_quelle(m, kat, gas, wand):
    """Herkunft einer Richtwert-Zeile für die Bemerkung (Patrick 29.10.2026, V6): Herstellerwert oder Schätzung."""
    if LASER.get(m) != "Faser":
        return "Vorschub: Schätzung; Einstechen: Schätzung"
    kw = round(LEISTUNG[m])
    if float(wand) in _GWEIKE.get((kat, gas), {}).get(kw, ()):
        v = f"GWEIKE Rohr {3 if (kat, gas) == ('Stahl', 'N₂') else kw} kW"    # Stahl N₂ dünn: Drehachse begrenzt
    elif (kat, gas) == ("Stahl", "N₂"):
        v = "Schätzung (N₂ bis 4 mm, kein Herstellerwert)"
    else:
        v = "Schätzung"
    e = "Hypertherm 3 kW Flachbett" if kat == "Edelstahl" else "Schätzung"
    text = f"Vorschub: {v}; Einstechen: {e}"
    if wand == GRENZE_WAND.get(m, {}).get(kat):
        text += f"; {GRENZE_TEXT[m]}: bis {zahl_als_text(wand)} mm"
    return text
# Zeit je Ecke im Anfangs- und Endschnitt (Patrick 29.10.2026, S2 „nach Wandstärke“): 0,2 s + 0,05 s je mm
# 'Wandstärke bis' der Zeile (1 mm 0,25 s, 3 mm 0,35 s, 8 mm 0,6 s, 12 mm 0,8 s); bis 0.9.195 leer
ECKE_GRUND, ECKE_JE_MM = 0.2, 0.05


def zeit_ecke(wand_bis):
    """Standard 'Zeit je Ecke' [s] einer Schneiddaten-Zeile mit dieser 'Wandstärke bis' [mm]."""
    return round(ECKE_GRUND + ECKE_JE_MM * float(wand_bis), 2)


def beispiel_schneiddaten():
    """Schneiddaten je Kategorie (Werkstoff-ID leer) für T03 (CO₂) sowie T11 und LT7 (Faser) aus den Richtwerten.
    Vorschub mittel 60 %, klein 30 % von groß: kleine Konturen begrenzt am Rohr die Dynamik, nicht die Leistung.
    Zeit je Ecke nach Wandstärke (zeit_ecke: Quadrat-/Rechteckrohr bremsen und drehen an jeder Ecke)."""
    out = []
    for m, laser in LASER.items():
        text = f"{RICHTWERT_TEXT[laser]} {zahl_als_text(LEISTUNG[m])} kW, Rohr"
        for (kat, gas), stufen in RICHTWERTE[m].items():
            for wand, v, ein in stufen:
                out.append((m, None, kat, gas, wand, v, round(v * 0.6, -1), round(v * 0.3, -1), ein, GRAVUR[laser],
                            f"{text}; {richtwert_quelle(m, kat, gas, wand)}", zeit_ecke(wand)))
    return out


def richtwerte_2110():
    """{(Maschine, Kategorie, Gas, Wandstärke bis): (Vorschub groß, mittel, klein, Einstechzeit)} der Richtwerte
    0.6.19 bis 0.9.196 (Stand 21.10.2026)."""
    return {(m, kat, gas, float(wand)): (float(v), float(round(v * 0.6, -1)), float(round(v * 0.3, -1)), float(ein))
            for m, tab in _RICHTWERTE_2110.items() for (kat, gas), stufen in tab.items() for wand, v, ein in stufen}


def alte_richtwerte():
    """{(Maschine, Kategorie, Gas, Wandstärke bis): (Vorschub groß, mittel, klein, Einstechzeit)} der Richtwerte 0.5.13
    bis 0.6.18."""
    out = {}
    for m, laser in LASER.items():
        for (kat, gas), stufen in _ALTE_RICHTWERTE[laser].items():
            for wand, v, ein in stufen:
                v = round(v * _ALTE_FAKTOR[m], -1)
                out[(m, kat, gas, float(wand))] = (float(v), float(round(v * 0.6, -1)), float(round(v * 0.3, -1)),
                                                   float(ein))
    return out


# Bis 0.5.8: Beispiel-Schneiddaten (RL-1, RL-2 = RL-1 × 1,2); unveränderte Zeilen ersetzt das Update
ALTE_VORSCHUB = {
    ("Stahl", "N₂"): [(1, 9000), (1.5, 8000), (2, 7000), (3, 5000), (4, 3500)],
    ("Stahl", "O₂"): [(1, 5500), (1.5, 5000), (2, 4500), (3, 3600), (4, 3000), (5, 2500), (6, 2100), (8, 1500),
                      (10, 1100)],
    ("Edelstahl", "N₂"): [(1, 8000), (1.5, 7000), (2, 6000), (3, 4000), (4, 3000), (5, 2200), (6, 1700), (8, 1000)],
    ("Edelstahl", "O₂"): [(10, 900)],
    ("Aluminium", "N₂"): [(1, 10000), (1.5, 9000), (2, 8000), (3, 5500), (4, 4000), (5, 3000), (6, 2300)],
    ("Aluminium", "O₂"): [(8, 1400), (10, 1000)],
}


def alte_beispiel_schneiddaten():
    """Werte (kategorie, gas, wand_bis, vorschub groß, mittel, klein, einstechzeit, gravur) der Beispielzeilen bis
    0.5.8, unabhängig von der Maschinen-ID (RL-1/RL-2 können von Hand umbenannt sein)."""
    out = set()
    for faktor in (1.0, 1.2):
        for (kat, gas), stufen in ALTE_VORSCHUB.items():
            for wand, v in stufen:
                v = round(v * faktor, -1)
                ein = round(0.1 + wand * (0.18 if gas == "O₂" else 0.12), 1)
                out.add((kat, gas, float(wand), float(v), float(round(v * 0.7, -1)), float(round(v * 0.4, -1)),
                         float(ein), float(12000 if gas == "N₂" else 10000)))
    return out


def beispiel_stundensaetze():
    """Vorbelegung der Stundensätze (Beispielwerte, bitte durch eigene ersetzen)."""
    werte = [("Programmierung", "Programmierung / CAD", 60.0), ("Rüstpersonal", "Rüsten und Materialbereitstellung", 48.0),
             ("Nachbearbeitung", "Entgraten, manuelle Nacharbeit", 45.0), ("Qualitätskontrolle", "Prüfen, Messen", 50.0),
             ("Verpackung", "Verpacken, Kommissionieren", 40.0), ("Sonstige", "Sonstige Arbeitsplätze", 45.0),
             ("Helfer", "Helfer an Maschine und Material", 40.0),
             (SATZ_SCHWEISSEN, "Schweißen (Zusatzarbeit Schweißen)", 75.0)]
    return [dict(satz_id=i, bezeichnung=b, satz=w, bemerkung="Beispielwert, bitte anpassen") for i, b, w in werte]


def beispiel_materialvorbereitung():
    """Vorbelegung der Materialvorbereitung (Paket D, Schätzwerte, bitte durch eigene Zeiten ersetzen). Wirkt nur bei
    Materialien mit Verpackungsangabe im Materialstamm."""
    werte = [("Edelstahl K240 – Auspacken und Schutzfolie abziehen", "Edelstahl", "K240", "Schutzfolie", 5.0, 180.0,
              "Verpackung öffnen, Rohr vorsichtig entnehmen, vorhandene Schutzfolie vollständig abziehen und "
              "entsorgen, Oberfläche K240 prüfen, kennzeichnen, bereitstellen (Folie abziehen, nicht aufbringen)"),
             ("Aluminiumrohr – Auspacken aus Papierverpackung", "Aluminium", None, "Papier", 3.0, 90.0,
              "Papierverpackung öffnen und entfernen, Rohr entnehmen, Papier entsorgen, auf Druckstellen und "
              "Kratzer prüfen, kennzeichnen, bereitstellen")]
    return [dict(regel=r, kategorie=k, oberflaeche=o, verpackung=v, satz="Rüstpersonal", personen=None, ruestzeit=ve,
                 zeit_stange=st, zeit_m=None, schaetzwert="ja", aktiv="ja", bemerkung=b)
            for r, k, o, v, ve, st, b in werte]


def beispiel_arbeitsschritte():
    """Vorbelegung der Arbeitsschritte: die vom Programm gerechneten mit dem Maschinenstundensatz (wie bisher),
    weitere Schritte mit Zeit 0 (rechnen erst, wenn eine Zeit eingetragen ist)."""
    # Gewinde (16.12.2026, F4a): Personal, parallel zur Maschine (Bediener schneidet, während der Laser läuft)
    fest = [dict(schritt=n, satz=SCHRITT_SATZ.get(n, SATZ_MASCHINE),
                 art="Personal" if n in SCHRITT_SATZ or n in SCHRITTE_PERSONAL else "Maschine",
                 parallel="ja" if n in SCHRITT_SATZ or n in SCHRITTE_PERSONAL else "nein", bemerkung="Zeit: " + t)
            for n, t in SCHRITTE_FEST.items()]
    weitere = [("Materialbereitstellung", "Rüstpersonal", "Personal", "ja", "Angebot", "Stange",
                "Stangen holen und auflegen, soweit nicht im Stangenwechsel enthalten"),
               ("Entgraten / Nachbearbeitung", "Nachbearbeitung", "Personal", "ja", "Angebot", "Teil",
                "nicht zusätzlich zur Zusatzarbeit Entgraten ansetzen"),
               ("Qualitätskontrolle", "Qualitätskontrolle", "Personal", "ja", "Angebot", "Position",
                "z. B. Erstteilprüfung je Position"),
               ("Verpackung", "Verpackung", "Personal", "nein", "Angebot", "Teil", ""),
               ("Sonstige Arbeiten", "Sonstige", "Personal", "nein", "Angebot", "Teil", "")]
    zeilen = fest + [dict(schritt=n, satz=s, art=a, parallel=p, ruestzeit=0.0, ruest_bezug=rb, zeit=0.0, bezug=b,
                          bemerkung=bem or None) for n, s, a, p, rb, b, bem in weitere]
    return [{f.name: z.get(f.name) for f in ARBEITSSCHRITTE.felder} for z in zeilen]


def beispiel_zusatzarbeiten():
    """Vorbelegung der Zusatzarbeiten (Beispielpreise, bitte durch eigene ersetzen)."""
    werte = [("Feuerverzinken", "€/kg", 0.65, 120.0, "ja", "feuerverzinkt", "Beispielpreis; Mindestbetrag der Verzinkerei",
              "Oberfläche"),
             ("Galvanisch verzinken", "€/kg", 1.20, 80.0, "ja", "galvanisch verzinkt", "Beispielpreis", "Oberfläche"),
             ("Pulverbeschichten", "€/m²", 18.00, 90.0, "ja", "pulverbeschichtet",
              "Beispielpreis; Farbe je Position als Text eintragen, z. B. RAL 7016", "Oberfläche"),
             ("Entgraten", "€/Stück", 0.50, None, "nein", "entgratet", "Beispielpreis", "Nachbearbeitung"),
             ("Gravur extra", "s/Stück", 20.0, None, "nein", "Gravur",
              "Zeit je Gravur in s, wird zur Schneidzeit addiert (Gravur, die nicht im STEP-Modell ist)", "Laser")]
    zeilen = [{f.name: (w[i] if i < len(w) else None) for i, f in enumerate(ZUSATZARBEITEN.felder)} for w in werte] \
        + bohr_zusatzarbeiten() + schweiss_zusatzarbeiten() + biege_zusatzarbeiten() + knick_zusatzarbeiten() \
        + saege_zusatzarbeiten() + stege_zusatzarbeiten() + strahl_zusatzarbeiten() + niet_zusatzarbeiten() + rohrlaser_zusatzarbeiten()
    for z in zeilen:
        z["erkennung"] = z.get("erkennung") or ERKENNUNG_VORGABE.get(z["name"])
    return zeilen


# Erkennungswörter der Beispiel-Zusatzarbeiten (Plan Zusatzarbeiten erkennen 03.11.2026, Freigabe 1a 2a): steht eines
# im Text, schlägt das Programm die Zusatzarbeit vor; das längere Wort gewinnt („galvanisch verzinkt“ vor „verzinkt“)
ERKENNUNG_VORGABE = {
    "Feuerverzinken": "verzinkt; feuerverzinkt; feuerverzinken; fvz; tZn; ISO 1461",
    "Galvanisch verzinken": "galvanisch verzinkt; galv. verzinkt; galvanisiert; elektrolytisch verzinkt; Zn-Ni; ZnNi",
    "Pulverbeschichten": "pulver; pulverbeschichtet; RAL; beschichtet; lackiert",
    "Strahlen": "gestrahlt; strahlen; SA 2,5; SA2,5; Sa 2½; Sa2½; Sa 2 1/2",
    "Entgraten": "entgratet; entgraten; gratfrei; Kanten gebrochen; scharfkantig gebrochen",
}

# Vorlagen typischer Zusatzarbeiten (Plan Zusatzarbeiten erkennen 03.11.2026, 5a): im Kurzformular „Neue
# Zusatzarbeit …“ und in den Einstellungen per Klick einfügen; erst danach stehen sie in der Auswahl.
# (Name, Abrechnung, Beispielpreis, Fremdleistung, Kategorie, Angebotstext, Erkennungswörter)
ZUSATZ_VORLAGEN = (
    ("Eloxieren", "€/m²", 14.50, "ja", "Oberfläche", "eloxiert", "eloxiert; eloxieren; anodisiert; E6; EV1"),
    ("Beizen und Passivieren", "€/kg", 1.80, "ja", "Oberfläche", "gebeizt und passiviert",
     "gebeizt; beizen; passiviert; passivieren"),
    ("Glasperlstrahlen", "€/m²", 9.00, "ja", "Oberfläche", "glasperlgestrahlt", "glasperl; glasperlgestrahlt"),
    ("Schleifen / Bürsten", "€/m²", 12.00, "nein", "Oberfläche", "geschliffen", "geschliffen; gebürstet; K240; K320"),
    ("Nieten", "€/Stück", 0.35, "nein", "Montage", "genietet", "genietet; blindniet; popniet"),
    ("Gewindeformen", "€/Stück", 0.60, "nein", "Nachbearbeitung", "Gewinde geformt", "gewindeformen; geformt"),
    ("Reinigen / Entfetten", "€/kg", 0.30, "nein", "Oberfläche", "gereinigt und entfettet",
     "entfettet; gereinigt; ölfrei"),
    ("Sonderverpackung", "€/Angebot", 45.00, "nein", "Verpackung", "Sonderverpackung", "seemäßig; sonderverpackung"),
)


def zusatz_vorlage(name):
    """Stammdatenzeile der Vorlage name (alle Felder, aktiv) oder None."""
    for n, art, preis, fremd, kat, text, worte in ZUSATZ_VORLAGEN:
        if n == name:
            return dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=n, art=art, preis=preis, fremd=fremd,
                        kategorie=kat, angebotstext=text, erkennung=worte, aktiv="ja",
                        bemerkung="Vorlage, Beispielpreis: bitte anpassen")
    return None


# Schweißen (Patrick 23.10.2026): Abrechnung nach Zeit, Sekunden je Teil im Angebot × Stundensatz 75 €/h
ZUSATZ_SCHWEISSEN = SATZ_SCHWEISSEN = "Schweißen"


def schweiss_zusatzarbeiten():
    """Vorbelegung Schweißen: Abrechnung €/h, die Sekunden je Teil stehen je Position im Angebot (keine
    Vorgabezeit), Stundensatz 'Schweißen' aus den Stundensätzen."""
    return [dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=ZUSATZ_SCHWEISSEN, art="€/h",
                 zeit_einheit="s", satz_id=SATZ_SCHWEISSEN, fremd="nein", angebotstext="geschweißt",
                 bemerkung="Schweißzeit in Sekunden je Teil im Angebot eintragen (Zusatzarbeiten …)",
                 kategorie="Montage", aktiv="ja")]


# Zusatzarbeiten, die 'Bohrungen prüfen' (bohrbild.py) nach dem Bestätigen mit der Anzahl je Teil einträgt
ZUSATZ_SENKEN, ZUSATZ_FLOWDRILL, ZUSATZ_BOHREN = "Senken", "Flowdrill", "Bohren"


BOHR_PREISE = {ZUSATZ_SENKEN: 0.40, ZUSATZ_FLOWDRILL: 0.60, ZUSATZ_BOHREN: 0.40}   # Beispielpreise € je Stück


ZUSATZ_BIEGEN, BIEGEN_PREIS = "Biegen", 1.50     # € je Biegung (Beispielpreis)


def biege_zusatzarbeiten():
    """Vorbelegung Biegen (Biegerohre aus dem STEP-Import, Plan S9): € je Biegung, die Menge (Zahl der Biegungen
    je Teil) trägt der STEP-Import ein. Beispielpreis, bitte anpassen."""
    return [dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=ZUSATZ_BIEGEN, art="€/Stück", preis=BIEGEN_PREIS,
                 fremd="nein", angebotstext="gebogen",
                 bemerkung="Preis je Biegung; Menge = Zahl der Biegungen je Teil (STEP-Import Biegerohr)",
                 kategorie="Nachbearbeitung", aktiv="ja")]


def saege_zusatzarbeiten():
    """Vorbelegung Sägen (Vollmaterial als Zukaufteil, Patrick 25.10.2026 F4 b): € je Schnitt, Menge 1 je Teil
    (STEP-Import und Schnellanlage tragen sie ein). Beispielpreis, bitte anpassen."""
    from .vollmaterial import SAEGEN_PREIS, ZUSATZ_SAEGEN
    return [dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=ZUSATZ_SAEGEN, art="€/Stück",
                 preis=SAEGEN_PREIS, fremd="nein", angebotstext="gesägt",
                 bemerkung="Preis je Schnitt; Menge = Schnitte je Teil (Vollmaterial Rund-/Vierkantstahl)",
                 kategorie="Nachbearbeitung", aktiv="ja")]


def stege_zusatzarbeiten():
    """Vorbelegung Stege abtrennen (virtuelles Bauteil, Patrick 26.10.2026: je Position wählbar): € je Teil, Menge 1
    (Schneidweg-Rechner bzw. Rechtsklick trägt sie ein). Beispielpreis, bitte anpassen."""
    from .virtuell import STEGE_PREIS, ZUSATZ_STEGE
    return [dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=ZUSATZ_STEGE, art="€/Stück",
                 preis=STEGE_PREIS, fremd="nein", angebotstext="Stege abgetrennt und entgratet",
                 bemerkung="Preis je Teil: Stege 2 mm an Ende A und B (virtuelles Bauteil) abtrennen und entgraten",
                 kategorie="Nachbearbeitung", aktiv="ja")]


# Strahlen (Patrick 28.10.2026, Plan Abrechnungsregeln): der Strahler rechnet nach Gewicht, also € je kg Fertigteil
ZUSATZ_STRAHLEN = "Strahlen"


ZUSATZ_EINNIETMUTTERN = "Einnietmuttern setzen"


def niet_zusatzarbeiten():
    """Vorbelegung Einnietmuttern (Patrick 03.11.2026): € je Mutter, Menge je Teil. Vorschlag auch aus der Geometrie:
    Sechskantloch und Senkung im STEP bzw. Editor (zusatz_erkennung.geometrie). Beispielpreis, bitte anpassen."""
    return [dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=ZUSATZ_EINNIETMUTTERN, art="€/Stück",
                 preis=0.60, fremd="nein", angebotstext="mit Einnietmuttern", kategorie="Montage", aktiv="ja",
                 bemerkung="Beispielpreis je Mutter; Menge = Muttern je Teil. Vorschlag bei Sechskantlöchern und "
                           "Senkungen", erkennung="einnietmutter; einnietmuttern; nietmutter; blindnietmutter; "
                                              "rivkle; Nietmuttern")]


# Weitere Zusatzarbeiten rund um den Rohrlaser (Patrick 03.11.2026 „Alle Empfehlungen“ + Brünieren, Trennmittel,
# Drehen/Fräsen): fest in der Auswahl, Beispielpreise, bitte anpassen. Richten, Einpressmuttern und Prüfbericht 3.1
# waren bis 0.9.242 nur Vorlagen.
# (Name, Abrechnung, Beispielpreis, Mindest, Fremdleistung, Kategorie, Angebotstext, Bemerkung, Erkennungswörter)
ROHRLASER_ZUSATZ = (
    ("Innengrat entfernen", "€/Stück", 0.60, None, "nein", "Nachbearbeitung", "innen entgratet",
     "Beispielpreis je Teil; Innengrat/Schweißnaht im Rohr entfernen", "innen entgratet; Innengrat; innengratfrei"),
    ("Schweißfase anfasen", "€/Stück", 0.80, None, "nein", "Nachbearbeitung", "mit Schweißfase",
     "Beispielpreis je Ende; Menge = angefaste Enden je Teil", "angefast; Schweißfase; Schweißfasen; Fase für Naht"),
    ("Schlacke/Spritzer innen entfernen", "€/Stück", 0.30, None, "nein", "Nachbearbeitung", "innen spritzerfrei",
     "Beispielpreis je Teil; Schlacke und Spritzer an der Innenwand entfernen", "spritzerfrei; schlackefrei"),
    ("Trennmittel innen", "€/Stück", 0.20, None, "nein", "Laser", "mit Trennmittel gegen Spritzer im Rohr",
     "Beispielpreis je Teil; Trennmittel vor dem Lasern ins Rohr, damit Spritzer nicht an der Gegenwand haften",
     "Trennmittel; Antispritz; Anti-Spritz; Spritzschutz"),
    ("Richten", "€/Stück", 2.50, None, "nein", "Nachbearbeitung", "gerichtet", "Beispielpreis je Teil",
     "gerichtet; richten"),
    ("Drehen/Fräsen", "€/Stück", 5.00, None, "ja", "Nachbearbeitung", "gedreht/gefräst",
     "Beispielpreis je Teil; Preis laut Angebot der Dreherei/Fräserei eintragen", "gedreht; gefräst; drehen; fräsen"),
    ("Brünieren", "€/kg", 1.50, 60.0, "ja", "Oberfläche", "brüniert",
     "Beispielpreis; Mindestbetrag des Brünierers", "brüniert; brünieren; schwarz brüniert; schwarzoxidiert"),
    ("Ölen/Konservieren", "€/m²", 0.80, None, "nein", "Oberfläche", "geölt",
     "Beispielpreis; Korrosionsschutzöl auf blanken Teilen", "geölt; eingeölt; konserviert; Korrosionsschutzöl"),
    ("Grundieren", "€/m²", 6.00, 60.0, "ja", "Oberfläche", "grundiert", "Beispielpreis",
     "grundiert; Grundierung; Primer; Grundanstrich"),
    ("Endkappen/Stopfen einsetzen", "€/Stück", 0.25, None, "nein", "Montage", "mit Endkappen",
     "Beispielpreis je Kappe ohne Material; Menge = Kappen je Teil", "Endkappe; Endkappen; Stopfen; Lamellenstopfen"),
    ("Einpressmuttern setzen", "€/Stück", 0.45, None, "nein", "Montage", "mit Einpressmuttern",
     "Beispielpreis je Mutter; Menge = Muttern je Teil", "einpressmutter; einpressmuttern; Einpressbolzen; PEM"),
    ("Etikettieren/Beschriften", "€/Stück", 0.15, None, "nein", "Verpackung", "etikettiert",
     "Beispielpreis je Teil; Etikett oder Beschriftung mit Artikelnummer", "etikettiert; beschriftet; Etikett"),
    ("Erstmusterprüfbericht", "€/Angebot", 45.00, None, "nein", "Prüfung", "mit Erstmusterprüfbericht (EMPB)",
     "Beispielpreis je Angebot", "EMPB; Erstmuster; Erstmusterprüfbericht; Erstbemusterung"),
    ("Prüfbericht 3.1", "€/Angebot", 25.00, None, "nein", "Prüfung", "mit Abnahmeprüfzeugnis 3.1",
     "Beispielpreis je Angebot", "Prüfbericht 3.1; Abnahmeprüfzeugnis; APZ 3.1; Zeugnis 3.1; EN 10204"),
    # CALC-021 (Roadmap Phase 1, 12.11.2026): Reiben je Bohrung, wie Gewinde/Senken/Bohren nur € je Stück
    ("Reiben", "€/Stück", 0.80, None, "nein", "Nachbearbeitung", "Bohrungen gerieben",
     "Beispielpreis je Bohrung; Menge = geriebene Bohrungen je Teil (Passbohrung, z. B. H7)",
     "gerieben; reiben; Reibahle; Passbohrung"),
    # GEO-012 (Plan Phase 3 und 4, 13.11.2026): Schweißfase nach Länge; Vorschlag aus der Fase im STEP (step.py)
    ("Schweißfase je m", "€/m", 4.00, None, "nein", "Nachbearbeitung", "mit Schweißfase",
     "Beispielpreis je m Fasenlänge; Menge = Außenumfang × angefaste Enden (aus dem STEP vorgeschlagen)",
     "Fasenlänge; Fase je Meter; V-Naht-Fase"),
    # CAD-008 (Plan Phase 3 und 4, 13.11.2026): Flächen im 3D markieren (flaechen_markieren.py)
    ("Abkleben/Abdecken", "€/m²", 8.00, None, "nein", "Oberfläche", "Flächen abgeklebt",
     "Beispielpreis je m² abgeklebter Fläche; Menge = markierte Flächen im 3D (Abkleben, Schweißfläche freihalten)",
     "abkleben; abgeklebt; maskieren; Schweißfläche freihalten"),
    ("Sichtfläche schützen", "€/m²", 3.00, None, "nein", "Nachbearbeitung", "Sichtflächen geschützt",
     "Beispielpreis je m² Sichtfläche (Schutzfolie, vorsichtige Handhabung); Menge = markierte Flächen im 3D",
     "Sichtfläche; Sichtseite; Schutzfolie; kratzerfrei"),
    # CALC-017/CALC-012 (Plan Phase 3 und 4, Paket C, 13.11.2026): Vorschlag aus den Zukaufteilen
    # (verbindungselemente.py); Menge = Elemente je Teil; Beispielpreise 1,00 € (Patrick 14.11.2026)
    ("Montage Verbindungselemente", "€/Stück", 1.00, None, "nein", "Montage", "verschraubt/vormontiert",
     "Beispielpreis je Schraube/Mutter/Scheibe (Richtzeit ca. 1 min bei 60 €/h); Menge = Verbindungselemente je Teil "
     "(aus den Zukaufteilen vorgeschlagen)", "vormontiert; verschraubt; montiert geliefert"),
    ("Bolzenschweißen", "€/Stück", 1.00, None, "nein", "Montage", "mit aufgeschweißten Bolzen",
     "Beispielpreis je Bolzen (Hubzündung/Spitzenzündung); Menge = Schweißbolzen je Teil",
     "Schweißbolzen; Bolzenschweißen; Bolzen aufgeschweißt"),
)


def rohrlaser_zusatzarbeiten():
    """Vorbelegung der weiteren Zusatzarbeiten rund um den Rohrlaser (ROHRLASER_ZUSATZ, Beispielpreise)."""
    return [dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=n, art=art, preis=preis, mindest=mindest,
                 fremd=fremd, kategorie=kat, angebotstext=text, bemerkung=bem, erkennung=worte, aktiv="ja")
            for n, art, preis, mindest, fremd, kat, text, bem, worte in ROHRLASER_ZUSATZ]


def strahl_zusatzarbeiten():
    """Vorbelegung Strahlen: € je kg Teilegewicht (ohne Verschnitt), Fremdleistung. Beispielpreis, bitte anpassen;
    Preise je Werkstoff über die Arbeitsgang-Regeln (Beispielregeln, aus)."""
    return [dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=ZUSATZ_STRAHLEN, art="€/kg", preis=0.40,
                 mindest=60.0, fremd="ja", angebotstext="gestrahlt",
                 bemerkung="Beispielpreis; Strahler rechnet nach Gewicht der fertigen Teile. Preise je Werkstoff: "
                           "Arbeitsgang-Regeln", kategorie="Oberfläche", aktiv="ja")]


def strahl_regeln():
    """Beispielregeln Strahlen (aus): Preis je Werkstoff-Kategorie und automatisch nach Stichwort."""
    def r(name, **w):
        return dict({f.name: None for f in ARBEITSGANG_REGELN.felder}, **dict(
            dict(name=name, zusatzarbeit=ZUSATZ_STRAHLEN, aktiv="nein", menge_art="automatisch"), **w))
    return [r("Strahlen Stahl", zuordnung="nur Preis", kategorie="Stahl", art="€/kg", preis=0.35, mindest_teil=0.50,
              bemerkung="Beispiel: Preis für Stahl, bei Bedarf aktivieren"),
            r("Strahlen Edelstahl", zuordnung="nur Preis", kategorie="Edelstahl", art="€/kg", preis=0.55,
              mindest_teil=0.80, bemerkung="Beispiel: Glasperlstrahlen Edelstahl teurer"),
            r("Strahlen laut Bezeichnung", zuordnung="automatisch", stichwort="gestrahlt;strahlen;SA 2",
              bemerkung="Beispiel: Strahlen automatisch, wenn es in Bezeichnung oder Artikel steht")]


def knick_zusatzarbeiten():
    """Vorbelegung Knicken (Knickrahmen, Plan K1): € je Knick, die Menge (Zahl der V-Ausschnitte je Teil) trägt der
    Schneidweg-Rechner ein. Beispielpreis, bitte anpassen."""
    from .knickrahmen import KNICKEN_PREIS, ZUSATZ_KNICKEN
    return [dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=ZUSATZ_KNICKEN, art="€/Stück",
                 preis=KNICKEN_PREIS, fremd="nein", angebotstext="geknickt",
                 bemerkung="Preis je Knick; Menge = Zahl der Knicke je Teil (Knickrahmen im Schneidweg-Rechner)",
                 kategorie="Nachbearbeitung", aktiv="ja")]


def bohr_zusatzarbeiten():
    """Vorbelegung Senken, Flowdrill und Bohren: Festpreis € je Stück, keine Zeit (Patrick 22.10.2026;
    Beispielpreise, bitte anpassen)."""
    werte = [(ZUSATZ_SENKEN, "Senken", "Senkung nachträglich senken; Vorschlag aus 'Bohrungen prüfen'"),
             (ZUSATZ_FLOWDRILL, "Fließlochbohren (Flowdrill)",
              "Fließlochbohrung mit Kragen; Vorschlag aus 'Bohrungen prüfen'"),
             (ZUSATZ_BOHREN, "Bohren",
              "Bohrung kleiner 0,7 × Wandstärke: der Laser markiert nur, danach aufbohren; Vorschlag aus "
              "'Bohrungen prüfen'")]
    return [dict({f.name: None for f in ZUSATZARBEITEN.felder}, name=n, art="€/Stück", preis=BOHR_PREISE[n],
                 fremd="nein", angebotstext=t, bemerkung=b, kategorie="Nachbearbeitung", aktiv="ja")
            for n, t, b in werte]

