"""Gewinde als eigene Zusatzarbeitszeilen mit berechneter Zeit (Plan „Gewinde als eigene Zusatzarbeit mit Zeiten“,
Patrick 16.12.2026, Freigabe „Alle Empfehlungen“: F1a-F8a).

Gewindeliste einer Position (positionen.gewinde_liste, JSON, Schema 115): je Zeile
  {groesse, anzahl, verfahren, laenge, zeit, preis, quelle, nach_schweissen}
  - groesse: Name aus den Stammdaten Gewinde (M6, M8 …), anzahl: Gewinde je Teil
  - verfahren: VERFAHREN (schneiden | formen; formen = nach Flowdrill), laenge: Gewindelänge [mm] (leer = automatisch)
  - zeit: Zeit je Gewinde [s] von Hand (leer = berechnet), preis: € je Gewinde von Hand (leer = Stammdaten bzw.
    Bohrungen prüfen), quelle: Herkunft (QUELLEN), nach_schweissen: True = wird erst an der Schweißbaugruppe
    geschnitten (zählt dort, nicht am Teil; F7a)

Die Anzahl je Gewindegröße bestimmt weiter die Spalte „Gewinde geprüft“ (Text '4xM8; 2xM6'): alle bisherigen Wege
(Bohrungen prüfen, Zeichnung, Editoren, Eingabe von Hand) schreiben den Text. liste() leitet die Zeilen aus Text und
Bohrbild ab und übernimmt aus der gespeicherten Liste nur die Angaben je Zeile (Verfahren, Länge, Zeit, Preis,
Schweißen). Ohne gespeicherte Liste (alle Positionen vor 0.9.7xx) ergibt das dieselben Gewinde wie bisher.

Preis (F3a, Regel Patrick 22.10.2026): Gewinde rechnen weiter nur € je Stück (rechnen.gewinde_preis). Die Zeit zählt
nur für die Zeiten (Kalkulation Zeiten, Auslastung, Arbeitsvorbereitung, Nachkalkulation), nie für den Preis.
preis_unter_zeit() meldet, wenn der Preis je Gewinde unter Zeit × Stundensatz liegt (Hinweis, keine Änderung).

Zeit je Gewinde (F2a, „berechnet aus vorbelegten, änderbaren Werten“ wie die Laserzeit):
  t = (Grundzeit[Verfahren] + Länge × 2 × 60 ÷ (Steigung × Drehzahl[Größe, Verfahren])) × Werkstofffaktor
  Länge: Wand an der Bohrung (Rohr: Profilwand, Blech: Dicke), formen: Wand × Kragenfaktor (Flowdrill-Kragen).
  Steigung nach ISO 261 (bohrbild.STEIGUNG), Drehzahl aus den Stammdaten Gewinde (leer = DREHZAHL), Faktor 2 = hinein
  und zurück. Dazu einmal je Position die Rüstzeit Gewinde (Einstellung, Vorgabe 0 = aus).

Festgeschriebene Angebote ohne den Merker 'gewinde_zeiten' (vor dieser Version) rechnen weiter ohne Gewindezeit
(rechnen.preisbasis_anwenden), damit ihre Zeiten unverändert bleiben.
"""
import json

from . import bohrbild
from .zahlen import float_oder_0, ist_zahl

SCHNEIDEN, FORMEN = "schneiden", "formen"
VERFAHREN = (SCHNEIDEN, FORMEN)
VERFAHREN_TEXT = {SCHNEIDEN: "geschnitten", FORMEN: "geformt"}
HAND, BOHRBILD = "Hand", bohrbild.QUELLE
QUELLEN = (HAND, BOHRBILD, "STEP", "Zeichnung")
MERKER = "gewinde_zeiten"           # Einstellung: Gewindezeiten berechnen (ja/nein); Snapshot ohne Merker = nein
ZEITEN_AN = "ja"

# Drehzahl [1/min] je Gewindegröße (schneiden, formen): Richtwerte für Gewindeschneidarm/Säulenbohrmaschine in Stahl;
# gilt, wenn die Stammdaten Gewinde keine haben. Annahmen (16.12.2026), bitte mit gestoppten Zeiten anpassen.
DREHZAHL = {"M3": (600, 2000), "M4": (500, 1800), "M5": (450, 1600), "M6": (400, 1500), "M8": (300, 1200),
            "M10": (250, 1000), "M12": (200, 800), "M14": (180, 700), "M16": (150, 600), "M20": (120, 450),
            "M24": (100, 350)}
# Vorgaben der Einstellungen (stammdaten.EINSTELLUNGEN, Gruppe Gewinde)
VORGABEN = dict(gewinde_grund_schneiden=8.0, gewinde_grund_formen=6.0, gewinde_faktor_edelstahl=1.6,
                gewinde_faktor_alu=0.7, gewinde_kragen=2.0, gewinde_ruest_min=0.0, gewinde_verfahren=SCHNEIDEN,
                # P6 (F6a): Zeit je Stück für Bohren, Senken, Flowdrill, Einnietmuttern, Reiben [s bzw. mm/min]
                zeit_bohren_grund=6.0, zeit_bohren_vorschub=150.0, zeit_senken_grund=8.0, zeit_flowdrill_grund=5.0,
                zeit_flowdrill_vorschub=200.0, zeit_einniet_grund=10.0, zeit_reiben_grund=6.0,
                zeit_reiben_vorschub=150.0)


_n, _zahl = float_oder_0, ist_zahl


def einstellung(einst, name):
    """Wert der Einstellung name (dict oder Funktion name -> Wert); fehlt er oder ist er ungültig, die Vorgabe."""
    try:
        v = einst(name) if callable(einst) else (einst or {}).get(name)
    except Exception:  # noqa: BLE001 – Einstellung fehlt (ältere Datenbank)
        v = None
    vorgabe = VORGABEN[name]
    if isinstance(vorgabe, str):
        return v if v in VERFAHREN else vorgabe
    return float(v) if _zahl(v) and v >= 0 else vorgabe


def zeiten_an(einst):
    """True: Gewindezeiten werden gerechnet (Einstellung 'gewinde_zeiten', Vorgabe ja; alte Snapshots: nein)."""
    try:
        v = einst(MERKER) if callable(einst) else (einst or {}).get(MERKER, ZEITEN_AN)
    except Exception:  # noqa: BLE001 – Einstellung fehlt (ältere Datenbank)
        v = ZEITEN_AN
    return (v or ZEITEN_AN) == ZEITEN_AN


# --- Liste lesen und schreiben ------------------------------------------------------------------------------------

def lesen(text):
    """Gespeicherte Gewindeliste (JSON-Text oder Liste) als Liste gültiger Zeilen."""
    if isinstance(text, list):
        roh = text
    else:
        try:
            roh = json.loads(text) if text else []
        except (TypeError, ValueError):
            return []
    out = []
    for z in roh if isinstance(roh, list) else ():
        if not isinstance(z, dict) or not z.get("groesse"):
            continue
        try:
            anzahl = int(z.get("anzahl") or 0)
        except (TypeError, ValueError):
            anzahl = 0
        out.append(dict(groesse=str(z["groesse"]), anzahl=anzahl,
                        verfahren=z.get("verfahren") if z.get("verfahren") in VERFAHREN else SCHNEIDEN,
                        laenge=float(z["laenge"]) if _zahl(z.get("laenge")) and z["laenge"] > 0 else None,
                        zeit=float(z["zeit"]) if _zahl(z.get("zeit")) and z["zeit"] >= 0 else None,
                        preis=float(z["preis"]) if _zahl(z.get("preis")) and z["preis"] >= 0 else None,
                        quelle=str(z.get("quelle") or HAND), nach_schweissen=bool(z.get("nach_schweissen"))))
    return out


def schreiben(liste):
    """Gewindeliste als JSON-Text (leere Angaben weggelassen) oder None."""
    out = []
    for z in liste or ():
        if not z.get("groesse") or int(z.get("anzahl") or 0) <= 0:
            continue
        e = dict(groesse=z["groesse"], anzahl=int(z["anzahl"]), verfahren=z.get("verfahren") or SCHNEIDEN)
        for n in ("laenge", "zeit", "preis"):
            if _zahl(z.get(n)):
                e[n] = float(z[n])
        if z.get("quelle"):
            e["quelle"] = z["quelle"]
        if z.get("nach_schweissen"):
            e["nach_schweissen"] = True
        out.append(e)
    return json.dumps(out, ensure_ascii=False) if out else None


def text(liste):
    """Text der Spalte Gewinde geprüft ('4xM8; 2xM6'): Anzahl je Gewindegröße in der Reihenfolge der Zeilen."""
    summe = {}
    for z in liste or ():
        if z.get("groesse") and int(z.get("anzahl") or 0) > 0:
            summe[z["groesse"]] = summe.get(z["groesse"], 0) + int(z["anzahl"])
    return "; ".join(f"{n}x{g}" for g, n in summe.items()) or None


def _anzahl(liste):
    out = {}
    for z in liste:
        if int(z.get("anzahl") or 0) > 0:
            out[z["groesse"]] = out.get(z["groesse"], 0) + int(z["anzahl"])
    return out


def ableiten(p, gewinde_tab, einst=None):
    """Zeilen aus 'Gewinde geprüft' und dem Bohrbild: je Gewindegröße die nach Flowdrill geformten (bestätigte Zeilen
    'Flowdrill + Gewinde formen') als formen, die übrigen als Standardverfahren (Einstellung, Vorgabe schneiden);
    Quelle Bohrungen prüfen, soweit das Bohrbild sie trägt, sonst Hand."""
    from . import rechnen
    soll = rechnen.gewinde_lesen(p.get("gewinde"), gewinde_tab)[0]
    bild = bohrbild.lesen(p.get("bohrbild")) if p.get("bohrbild") else []
    geformt, aus_bild, lang = {}, {}, {}
    for z in bild:
        if bohrbild._gewinde_zeile(z):
            g, n = z["gewinde"], int(z.get("anzahl") or 0)
            aus_bild[g] = aus_bild.get(g, 0) + n
            if bohrbild.wirkung(z) == bohrbild.FLOWDRILL:
                geformt[g] = geformt.get(g, 0) + n
            elif _zahl(z.get("laenge")) and z["laenge"] > 0:     # G3: Gewindelänge aus der Gewindedarstellung
                lang[g] = max(lang.get(g, 0.0), float(z["laenge"]))
    standard = einstellung(einst, "gewinde_verfahren")
    out = []
    for g, n in soll.items():
        n = int(round(n))
        f = min(n, geformt.get(g, 0))
        b = min(n, aus_bild.get(g, 0))
        if f:
            out.append(dict(groesse=g, anzahl=f, verfahren=FORMEN, laenge=None, zeit=None, preis=None,
                            quelle=BOHRBILD, nach_schweissen=False))
        geschnitten = max(0, b - f)             # bestätigte Zeilen 'Gewinde schneiden' des Bohrbilds
        hand = n - f - geschnitten              # von Hand bzw. aus der Zeichnung, ohne Bohrbild-Zeile
        if geschnitten:
            out.append(dict(groesse=g, anzahl=geschnitten, verfahren=SCHNEIDEN, laenge=lang.get(g), zeit=None,
                            preis=None, quelle=BOHRBILD, nach_schweissen=False))
        if hand > 0:
            out.append(dict(groesse=g, anzahl=hand, verfahren=standard, laenge=None, zeit=None, preis=None,
                            quelle=HAND, nach_schweissen=False))
    return out


def liste(p, gewinde_tab, einst=None):
    """Gewindeliste der Position. Die Anzahl je Größe kommt aus 'Gewinde geprüft': stimmt die gespeicherte Liste
    damit überein, gilt sie so; sonst werden die Zeilen neu abgeleitet und behalten je (Größe, Verfahren) die Angaben
    der gespeicherten Zeile (Länge, Zeit, Preis, Quelle, Schweißen)."""
    from . import rechnen
    gespeichert = lesen(p.get("gewinde_liste"))
    soll = {g: int(round(n)) for g, n in rechnen.gewinde_lesen(p.get("gewinde"), gewinde_tab)[0].items() if n}
    if gespeichert and _anzahl(gespeichert) == soll:
        return gespeichert
    neu = ableiten(p, gewinde_tab, einst)
    if not gespeichert:
        return neu
    alt = {(z["groesse"], z["verfahren"]): z for z in gespeichert}
    alt_g = {}
    for z in gespeichert:
        alt_g.setdefault(z["groesse"], z)
    for z in neu:
        a = alt.get((z["groesse"], z["verfahren"]))
        if a is None and z["quelle"] == HAND and z["groesse"] in alt_g:
            a = alt_g[z["groesse"]]         # von Hand: Verfahren der gespeicherten Zeile gleicher Größe
            z["verfahren"] = a["verfahren"]
        if a is not None:
            z.update({n: a[n] for n in ("laenge", "zeit", "preis", "nach_schweissen")
                      if not (n == "laenge" and a[n] is None and z.get("laenge"))})
            if a.get("quelle") and z["quelle"] == HAND:
                z["quelle"] = a["quelle"]
    return neu


def preise(liste_):
    """{Größe: € je Gewinde} der Zeilen mit Preis von Hand (gehen den Preisen aus Bohrungen prüfen vor). Der Preis
    gilt je Größe: mehrere Zeilen einer Größe haben denselben Preis (GewindeTabelle.fehler weist verschiedene ab)."""
    return {z["groesse"]: z["preis"] for z in liste_ if _zahl(z.get("preis"))}


# --- Zeit ---------------------------------------------------------------------------------------------------------

def _tab_zeile(groesse, gewinde_tab):
    g = str(groesse or "").upper().replace(" ", "")
    return next((z for z in gewinde_tab or () if str(z.get("gewinde") or "").upper().replace(" ", "") == g), {})


def drehzahl(groesse, verfahren, gewinde_tab=()):
    """Drehzahl [1/min] je Größe und Verfahren: Stammdaten Gewinde, sonst DREHZAHL, sonst None."""
    z = _tab_zeile(groesse, gewinde_tab)
    v = z.get("drehzahl_formen" if verfahren == FORMEN else "drehzahl_schneiden")
    if _zahl(v) and v > 0:
        return float(v)
    d = DREHZAHL.get(str(groesse or "").upper().replace(" ", ""))
    return float(d[1 if verfahren == FORMEN else 0]) if d else None


def werkstofffaktor(kategorie, werkstoff_text=None, einst=None):
    """Faktor auf die Zeit: Edelstahl und Aluminium aus den Einstellungen, sonst 1. Ohne Kategorie (Blech) nach dem
    Werkstoffnamen (1.4xxx = Edelstahl, Alu wie bohrbild.ist_alu)."""
    kat = str(kategorie or "")
    w = str(werkstoff_text or "").upper().replace(" ", "")
    if kat == "Edelstahl" or (not kat and (w.startswith("1.4") or "V2A" in w or "V4A" in w or "EDELSTAHL" in w)):
        return einstellung(einst, "gewinde_faktor_edelstahl")
    if kat == "Aluminium" or (not kat and bohrbild.ist_alu(werkstoff_text)):
        return einstellung(einst, "gewinde_faktor_alu")
    return 1.0


def laenge(z, wand, einst=None):
    """Gewindelänge [mm]: von Hand, sonst Wand (formen: Wand × Kragenfaktor); ohne Wand 0."""
    if _zahl(z.get("laenge")) and z["laenge"] > 0:
        return float(z["laenge"])
    w = _n(wand)
    return w * einstellung(einst, "gewinde_kragen") if z.get("verfahren") == FORMEN else w


def zeit_je_gewinde(z, wand, kategorie=None, werkstoff_text=None, gewinde_tab=(), einst=None):
    """Zeit je Gewinde [s] nach dem Zeitmodell (Kopf des Moduls); von Hand eingetragene Zeit geht vor."""
    if _zahl(z.get("zeit")):
        return float(z["zeit"])
    verfahren = z.get("verfahren") if z.get("verfahren") in VERFAHREN else SCHNEIDEN
    grund = einstellung(einst, "gewinde_grund_formen" if verfahren == FORMEN else "gewinde_grund_schneiden")
    steigung = bohrbild.STEIGUNG.get(str(z.get("groesse") or "").upper().replace(" ", ""))
    n = drehzahl(z.get("groesse"), verfahren, gewinde_tab)
    lauf = laenge(z, wand, einst) * 2 * 60 / (steigung * n) if steigung and n else 0.0
    return (grund + lauf) * werkstofffaktor(kategorie, werkstoff_text, einst)


def _wand_werkstoff(p, k):
    """(Wand [mm], Kategorie, Werkstofftext) der Position: Blech aus den Eingaben des Blech-Editors, sonst Profil und
    Werkstoff der Stammdaten."""
    from . import blech
    e = blech.lesen(p.get("technik"))
    if e is not None:
        return _n(e.get("dicke")), None, e.get("werkstoff")
    pr = (getattr(k, "profile", None) or {}).get(p.get("profil_id")) or {}
    w = (getattr(k, "werkstoffe", None) or {}).get(p.get("werkstoff_id")) or {}
    return _n(pr.get("wand")), w.get("kategorie"), p.get("werkstoff_id")


def zeilen_mit_zeit(p, k, tabellen):
    """Gewindeliste mit Zeit je Gewinde [s] ('zeit_s') und je Teil ('teil_s', Zeit × Anzahl)."""
    einst = (tabellen or {}).get("einstellungen") or {}
    tab = (tabellen or {}).get("gewinde") or ()
    wand, kat, wtext = _wand_werkstoff(p, k)
    out = []
    for z in liste(p, tab, einst):
        t = zeit_je_gewinde(z, wand, kat, wtext, tab, einst)
        out.append(dict(z, zeit_s=t, teil_s=t * z["anzahl"], laenge_mm=laenge(z, wand, einst)))
    return out


def zeit_teil(p, k, tabellen, stueck=None):
    """Gewindezeit je Teil [s] für die Zeiten: Summe der Zeilen ohne 'nach dem Schweißen' + Rüstzeit Gewinde je
    Position ÷ Stückzahl. 0 ohne Gewinde oder wenn die Gewindezeiten aus sind (alte Snapshots)."""
    einst = (tabellen or {}).get("einstellungen") or {}
    if not zeiten_an(einst) or not str(p.get("gewinde") or "").strip():
        return 0.0
    zl = [z for z in zeilen_mit_zeit(p, k, tabellen) if not z["nach_schweissen"]]
    s = sum(z["teil_s"] for z in zl)
    c = _n(p.get("stueck") if stueck is None else stueck)
    ruest = einstellung(einst, "gewinde_ruest_min") * 60
    if zl and ruest and c > 0:
        s += ruest / c
    return s


def nach_schweissen_s(p, k, tabellen):
    """Gewindezeit je Teil [s] der Zeilen, die erst an der Schweißbaugruppe geschnitten werden (F7a)."""
    einst = (tabellen or {}).get("einstellungen") or {}
    if not zeiten_an(einst) or not str(p.get("gewinde") or "").strip():
        return 0.0
    alle = zeilen_mit_zeit(p, k, tabellen)
    s = sum(z["teil_s"] for z in alle if z["nach_schweissen"])
    c = _n(p.get("stueck"))
    ruest = einstellung(einst, "gewinde_ruest_min") * 60
    if s and ruest and c > 0 and all(z["nach_schweissen"] for z in alle):
        s += ruest / c          # alle Gewinde erst an der Baugruppe: Rüstzeit dort (zeit_teil rechnet sie dann nicht)
    return s


def preis_unter_zeit(zeilen, preise_, satz):
    """Größen, deren Preis je Gewinde unter Zeit × Stundensatz liegt: [(Größe, Preis, Kosten aus Zeit)] (F3a,
    Hinweis ohne Preisänderung). preise_ = {Größe: € je Gewinde}, satz = Stundensatz Gewinde [€/h]."""
    out = []
    if not _zahl(satz) or satz <= 0:
        return out
    for z in zeilen:
        kosten = _n(z.get("zeit_s")) / 3600 * satz
        preis = preise_.get(z["groesse"])
        if _zahl(preis) and kosten > preis + 0.005:
            out.append((z["groesse"], float(preis), kosten))
    return out


def zeilen_text(zeilen):
    """Kurztext der Zeilen: '4× M8 geschnitten, 2× M6 geformt'."""
    return ", ".join(f"{z['anzahl']}× {z['groesse']} {VERFAHREN_TEXT.get(z['verfahren'], z['verfahren'])}"
                     + (" (nach dem Schweißen)" if z.get("nach_schweissen") else "") for z in zeilen)


# --- P6: Zeit je Stück der übrigen Bohrarbeiten (nur Zeit, Preis bleibt € je Stück) -------------------------------
# Zusatzarbeit (Name) -> (Grundzeit, Vorschub oder None, Wege durch die Wand): t = (Grundzeit + Wand × Wege × 60 ÷
# Vorschub) × Werkstofffaktor. Bohren/Flowdrill einmal hinein, Reiben hinein und zurück; Senken und Einnietmuttern
# nur Grundzeit (Senktiefe bzw. Setzen hängen nicht von der Wand ab).
BOHR_ZEITEN = {"Bohren": ("zeit_bohren_grund", "zeit_bohren_vorschub", 1),
               "Senken": ("zeit_senken_grund", None, 0),
               "Flowdrill": ("zeit_flowdrill_grund", "zeit_flowdrill_vorschub", 1),
               "Einnietmuttern setzen": ("zeit_einniet_grund", None, 0),
               "Reiben": ("zeit_reiben_grund", "zeit_reiben_vorschub", 2)}


def zusatz_zeit(name, p, k, einst=None):
    """Zeit je Stück [s] der Bohrarbeit name (BOHR_ZEITEN) oder None (andere Zusatzarbeit, Zeiten aus, alte
    Snapshots ohne Merker). Nur für die Zeiten (rechnen.zusatz_werte arbeit_s), nie für den Preis."""
    if name not in BOHR_ZEITEN or not zeiten_an(einst):
        return None
    grund, vorschub, wege = BOHR_ZEITEN[name]
    wand, kat, wtext = _wand_werkstoff(p, k) if k is not None else (0.0, None, None)
    t = einstellung(einst, grund)
    v = einstellung(einst, vorschub) if vorschub else 0.0
    if v > 0 and wand > 0:
        t += wand * wege * 60 / v
    return t * werkstofffaktor(kat, wtext, einst)


# --- Widerspruchsprüfung G2 (Plan „Gewindeerkennung deutlich verbessern“, Patrick 18.12.2026 „Alle Empfehlungen“) ----
# Angebot 2026-00260 Pos. 50: „6xM8“ stand in Gewinde geprüft, im STEP gab es aber nur Ø6,6 (Durchgangsloch M6), kein
# Kernloch M8. Die Prüfung vergleicht die Gewinde der Position mit ihren Bohrungen und meldet Abweichungen (nur Hinweis,
# ändert nichts). Ohne gemessene Bohrungen und ohne Bohrbild (Position ohne STEP) gibt es nichts zu vergleichen.

def _gemessen(text):
    """[(Ø, Anzahl)] aus der Spalte Bohrungen ('6xØ5; 6xØ6,6; 2x Senkung Ø6,6/12,4' -> nur die einfachen Bohrungen)."""
    import re
    out = []
    for teil in str(text or "").split(";"):
        m = re.fullmatch(r"\s*(\d+)\s*[x×]\s*Ø\s*(\d+(?:[.,]\d+)?)\s*", teil)
        if m:
            out.append((float(m.group(2).replace(",", ".")), int(m.group(1))))
    return out


def _kernloch(g, stamm):
    for z in stamm or ():
        if z.get("gewinde") == g and _zahl(z.get("kernloch")):
            return float(z["kernloch"])
    return dict(bohrbild.step_kernloch()).get(g)


def _tabelle(stamm):
    """[(Gewinde, Kernloch)] der Stammdaten, sonst DIN 336."""
    return [(z["gewinde"], float(z["kernloch"])) for z in stamm or () if z.get("gewinde") and _zahl(z.get("kernloch"))] \
        or list(bohrbild.step_kernloch())


def _passt(d, g, stamm):
    """Bohrung Ø d ist Kernloch (± TOL_KERNLOCH) oder Kern-Ø D1 (± TOL_D1) des Gewindes g."""
    kern, d1 = _kernloch(g, stamm), bohrbild.KERN_D1.get(g)
    return (kern is not None and abs(d - kern) <= bohrbild.TOL_KERNLOCH + 1e-9) or \
        (d1 is not None and abs(d - d1) <= min(bohrbild.TOL_D1, bohrbild.TOL_KERNLOCH) + 1e-9)


def _durchgang_text(d):
    dg = bohrbild.durchgang_zu(d, 0.05)
    return f" (Ø{bohrbild.dez(d)} = Durchgangsloch {dg[0][0]})" if dg else ""


def widersprueche(p, stamm=None):
    """Gewinde der Position (Spalte Gewinde geprüft), die nicht zu ihren Bohrungen passen: [Text] (leer = passt oder
    nichts zu vergleichen). stamm = Stammdaten Gewinde [{gewinde, kernloch}] (leer = Kernloch nach DIN 336).
    Gemeldet wird je Gewindegröße einmal: ein als Gewinde bestätigtes Bohrbild-Loch, dessen Ø der Laser schneidet und
    das kein Kernloch dieser Größe ist, oder (Position ohne Bohrbild: Gewinde direkt in die Spalte geschrieben) mehr
    Gewinde als passende Bohrungen. Gewinde, die in „Bohrungen prüfen“ von Hand ergänzt sind, gelten als gewollt
    (z. B. Gewinde in einer angeschweißten Mutter)."""
    from .rechnen import gewinde_anzahl
    namen = [{"gewinde": z.get("gewinde")} for z in stamm or () if z.get("gewinde")] or \
        [{"gewinde": g} for g in bohrbild.KERN_D1]
    soll = {g: int(n) for g, n in gewinde_anzahl(p.get("gewinde"), namen).items() if n}
    gemessen = _gemessen(p.get("bohrungen"))
    bild = bohrbild.lesen(p.get("bohrbild")) if p.get("bohrbild") else []
    if not soll or (not gemessen and not bild):
        return []
    out = []
    for g, n in soll.items():
        kern = _kernloch(g, stamm)
        kern_text = f"Kernloch {g} ist Ø{bohrbild.dez(kern)}" if kern else f"kein Kernloch für {g} bekannt"
        belegt, falsch = 0, []
        for z in bild:
            if z.get("status") != bohrbild.BESTAETIGT or bohrbild.groesse(z) != g or \
                    bohrbild.ausfuehrung(z) not in bohrbild.MIT_GROESSE:
                continue
            d = float(z.get("d") or 0)
            # nur wenn der Laser den gemessenen Ø schneidet: ein von Hand gewähltes Gewinde auf einer anderen Bohrung
            # schneidet der Laser mit dem Kernloch der Stammdaten (bohrbild.laser_d), das passt
            if z.get("art") == "Bohrung" and bohrbild.ausfuehrung(z) == bohrbild.GEWINDE_SCHNEIDEN and \
                    not _passt(d, g, stamm) and bohrbild.laser_d(z, bohrbild.GEWINDE_SCHNEIDEN, _tabelle(stamm)) == d:
                falsch.append(d)
            else:
                belegt += int(z.get("anzahl") or 0)
        frei = sum(k for d, k in gemessen if _passt(d, g, stamm))
        if falsch:
            d = falsch[0]
            out.append(f"{n}x{g}: Ø{bohrbild.dez(d)} als {g} bestätigt, {kern_text}{_durchgang_text(d)}")
        elif gemessen and not bild and n > max(belegt, frei):
            andere = [d for d, _ in gemessen if bohrbild.durchgang_zu(d, 0.05)]
            hinweis = _durchgang_text(andere[0]) if andere else ""
            out.append(f"{n}x{g} eingetragen, im STEP {max(belegt, frei)} passende Bohrung"
                       f"{'en' if max(belegt, frei) != 1 else ''} ({kern_text}){hinweis}")
    return out
