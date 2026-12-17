"""Vorkalkulation einer Schweißbaugruppe (Plan Vorkalkulation, Patrick 24.10.2026, Freigabe „alles a außer 8b“):
Rüsten, Positionieren, Wenden, Heften und Verputzen aus Struktur, Einzelteilen und den Regeln der Stammdaten
(Tabelle schweiss_regeln) als Vorschläge.

Rechenweg (alle Werte aus schweiss_regeln, kursiv im Plan):
  Positionierhilfe   je Einzelteil die beste aus Steckverbindung (Stecker oder Aufnahme einer Steckverbindung der
                     Baugruppe), Vorrichtung (Arbeitsgang 'Vorrichtung' an seiner Unterbaugruppe), Gravur (Zukaufteil
                     in einer Unterbaugruppe, deren Rohre so viele Anbauteile mit Umriss, Positions- oder Punktmarke
                     tragen, wie das Teil Stück hat), sonst frei; Spalte bg_hilfe der Position = bestätigt bzw. von Hand
  Rüsten einmalig    Grundrüstzeit + Zeit je Teilenummer × Einzelteil-Positionen (+ Vorrichtung, wenn die Baugruppe
                     einen Arbeitsgang 'Vorrichtung' hat), Umlage je Auftrag
  Positionieren      je Unterbaugruppe (und Baugruppe selbst) × Menge bis zur Baugruppe: ein Stück des schwersten
                     Einzelteils als Basisteil, alle übrigen Stück × Zeit ihrer Positionierhilfe × Faktor nach
                     Stückgewicht (Regeln 'Faktor bis … kg', Patrick 03.11.2026; ohne Regeln oder Gewicht 1);
                     eingebaute Unterbaugruppen zählen als Teil 'frei' mit ihrem Gewicht
  Wenden             Wendevorgänge je Baugruppe (bg['wenden'], Vorschlag aus der Erreichbarkeit im STEP:
                     baugruppe.wenden_aus_step) × Zeit je Wenden × Faktor nach Gewicht (Gewicht der
                     Baugruppe aus den Stammdaten der Baugruppe, sonst Summe der Einzelteile, bg_mengen)
  Heften             je Naht max(Mindestzahl, aufrunden(Nahtlänge ÷ Heftabstand) + 1 (beide Enden; rundum ohne +1,
                     Mindestzahl rundum auch Umfang ÷ 'Umfang je Heftpunkt rundum')); Edelstahl/Aluminium Abstand ×
                     Faktor; Heftabstand nach der kleineren
                     Wanddicke (Nahtgruppe 'dicke', bei Stumpf- und Ecknaht das Maß), gesteckt × Faktor; Mindestzahl
                     gerade, rundum (Umfangsnaht) bzw. gesteckt
  Zugänglichkeit     je Nahtgruppe aus der Erreichbarkeit im STEP (zugang_step; nicht erreichbar = schlecht)
  Verputzen          Σ Nahtgruppen Naht [m] × min/m der Nacharbeitsstufe × Faktor Zugänglichkeit × Menge bis zur
                     Baugruppe; Stufe aus Qualität (erhöht = verschleifen, Sichtnaht = bündig) und Oberfläche der
                     Baugruppe (beschichtet, verzinkt = Spritzer entfernen), sonst keine; Außennähte (Stumpf-,
                     Ecknaht) immer mindestens verschleifen, Kehlnähte (Innenecke) nicht (Patrick 04.11.2026)
Schritt 2 (Plan Schweißbaugruppen 28.10.2026, Freigabe „Ja alles“):
  Werkstoff          je Nahtgruppe die häufigste Werkstoff-Kategorie der Teile ihrer (Unter-)Baugruppe, wenn nicht
                     Stahl (Faktor Werkstoff der Schweiß-Faktoren auf die Lichtbogenzeit)
  Beizen             Σ Naht [m] der Nahtgruppen aus Edelstahl × min je m (Nachbehandlung 'Beizen Edelstahl')
  Richten            nur bei Naht je kg ≥ 'ab Naht je kg' und kleinster Wanddicke ≤ 'bis Wanddicke': Naht [m] ×
                     'Zeit je m Naht'; Gewicht wie beim Wenden
  Prüfen             'Sichtprüfung je Baugruppe' + Naht [m] × 'je m Naht'
  Fehlen diese Regeln (ältere Dateien), gibt es keinen Vorschlag; nur Edelstahl ohne Beiz-Regel meldet einen Hinweis.

Plan Schweißbaugruppe 10.11.2026 (Freigabe „Alles umsetzen“), nur mit den Regeln Ansatz, Schweißlage, Nahtvorbereitung:
  Schweißlage        je Nahtgruppe aus dem Nahtverlauf im STEP (linien) und den Auflagelagen der Baugruppe
                     (baugruppe.lagen_aus_step): überwiegend senkrecht = PF, waagerecht Stumpfnaht = PA, sonst PB;
                     Rundnaht (rundum bzw. gemischter Verlauf): Baugruppe bis 'Rundnaht drehbar bis' kg = PA (wird
                     gedreht), sonst PF; liegt die Naht in keiner erlaubten Lage oben (Wenden von Hand kleiner als
                     nötig) = PE
  Ansatzzeit         steckt im Stand der Nahtgruppe (baugruppe.naht_stand, Regel Ansatz 'Zeit je Naht')
  Nahtvorbereitung   Σ Stumpf- und Ecknähte ab 'Fase ab Dicke' Naht [m] × 'Zeit je m Naht'; entfällt, wenn ein Teil
                     der (Unter-)Baugruppe die Fase schon als Zusatzarbeit trägt

Jeder Wert ist ein Vorschlag mit Begründung (Nahtgruppe bzw. Arbeitsgang: Schlüssel 'vk'). Der gemerkte Wert erkennt
Änderungen von Hand: weicht das Feld davon ab, gilt es als 'hand' und eine neue Vorkalkulation lässt es stehen, ebenso
'bestätigt'. Fehlt eine Regel, gibt es keinen Vorschlag, sondern einen Hinweis (nichts erfinden). Gerechnet wird
weiter nur in baugruppe.rechnen: die Vorschläge sind gewöhnliche Heftpunkte und Arbeitsgänge.
"""
import math

from . import anbau, baugruppe, bg_mengen, vorrichtung
from .stammdaten import NACHARBEIT_STUFEN, POSITIONIERHILFEN

VORSCHLAG, BESTAETIGT, HAND = "vorschlag", "bestätigt", "hand"
BASISTEIL = "Basisteil"
RUESTEN, POSITIONIEREN, WENDEN, VERPUTZEN = "ruesten", "positionieren", "wenden", "verputzen"
BEIZEN, RICHTEN, PRUEFEN = "beizen", "richten", "pruefen"
FASE = "fase"                                                   # Nahtvorbereitung (Plan 10.11.2026, G4)
VORWAERMEN, ZFP = "vorwaermen", "zfp"                           # Plan Teil 2 (13.11.2026, G5, G6)
GEWINDE = "gewinde"             # Gewinde der Einzelteile „nach dem Schweißen“ (Plan Gewinde mit Zeiten 16.12.2026, F7a)
AG_NAMEN = {RUESTEN: "Rüsten Schweißplatz", POSITIONIEREN: "Teile positionieren", WENDEN: "Wenden / Umspannen",
            VERPUTZEN: "Verputzen", BEIZEN: "Beizen / Passivieren", RICHTEN: "Richten", PRUEFEN: "Sichtprüfung",
            FASE: "Nahtvorbereitung (Fase)", VORWAERMEN: "Vorwärmen",
            ZFP: "Oberflächenrissprüfung (Farbeindringen)", GEWINDE: "Gewindeschneiden"}
NAHT_FELDER = ("heftpunkte", "nacharbeit", "werkstoff", "zugang", "lage")
EDELSTAHL = "Edelstahl"
AG_FELDER = ("zeit_min", "ruest_min", "menge")
MARKEN = tuple(b for b in anbau.BEARBEITUNGEN if b != "keine")       # Gravur, an der ein Teil angelegt wird
# Außennähte (Stoß in der Fläche, Gehrung über Eck) werden immer verschliffen, Kehlnähte in der Innenecke nicht
# (Patrick 04.11.2026)
AUSSEN_NAEHTE = ("Stumpfnaht", "Ecknaht")
BESCHICHTET = ("pulver", "lack", "beschicht", "verzink", "ktl", "eloxi")

# Richtwerte (Knopf 'Richtwerte laden'): übliche Werkstattwerte zum Start, bitte an die eigene Fertigung anpassen
RICHTWERTE = (
    # Art, Ausprägung, bis, Wert, Einheit
    ("Rüsten", "Grundrüstzeit", None, 15.0, "min je Auftrag"),
    ("Rüsten", "je Teilenummer", None, 1.0, "min je Teilenummer"),
    ("Rüsten", "Vorrichtung", None, 10.0, "min je Auftrag"),
    ("Positionieren", BASISTEIL, None, 0.5, "min je Teil"),
    ("Positionieren", "frei", None, 2.0, "min je Teil"),
    ("Positionieren", "Gravur", None, 1.2, "min je Teil"),
    ("Positionieren", "Vorrichtung", None, 0.8, "min je Teil"),
    ("Positionieren", "Steckverbindung", None, 0.5, "min je Teil"),
    ("Positionieren", "Faktor bis 1 kg", 1.0, 0.5, "Faktor"),          # Patrick 03.11.2026: nach Teilgewicht
    ("Positionieren", "Faktor bis 5 kg", 5.0, 1.0, "Faktor"),
    ("Positionieren", "Faktor bis 20 kg", 20.0, 1.5, "Faktor"),
    ("Positionieren", "Faktor über 20 kg (Kran)", None, 3.0, "Faktor"),
    ("Stichnaht", "Länge je Stich", None, 50.0, "mm"),                  # Spalte geschweißt % der Nahtgruppe
    ("Heftabstand", "bis 2 mm", 2.0, 40.0, "mm"),
    ("Heftabstand", "bis 4 mm", 4.0, 50.0, "mm"),
    ("Heftabstand", "bis 8 mm", 8.0, 60.0, "mm"),
    ("Heftabstand", "über 8 mm", None, 80.0, "mm"),
    ("Heften", "Mindestzahl gerade", None, 2.0, "Heftpunkte"),
    ("Heften", "Mindestzahl rundum", None, 3.0, "Heftpunkte"),
    ("Heften", "Mindestzahl gesteckt", None, 1.0, "Heftpunkte"),
    ("Heften", "Faktor Abstand gesteckt", None, 2.0, "Faktor"),
    ("Heften", "Umfang je Heftpunkt rundum", None, 100.0, "mm"),           # Schritt 5: große Rohre mehr Punkte
    ("Heften", "Faktor Abstand Edelstahl/Aluminium", None, 0.7, "Faktor"),  # mehr Verzug: enger heften
    ("Heftzeit", "bis 3 mm", 3.0, 1.0, "Faktor"),                          # Zeit je Heftpunkt nach Wanddicke
    ("Heftzeit", "bis 6 mm", 6.0, 1.3, "Faktor"),
    ("Heftzeit", "über 6 mm", None, 1.6, "Faktor"),
    ("Mehrlagig", "a je Lage", None, 6.0, "mm"),                           # dickere Nähte mehrlagig
    ("Mehrlagig", "Zeit je Zusatzlage", None, 1.0, "min je m Naht"),       # Reinigen, Ansetzen je weitere Lage
    ("Wenden", "Zeit je Wenden", None, 1.5, "min"),
    ("Wenden", "Faktor bis 20 kg", 20.0, 1.0, "Faktor"),
    ("Wenden", "Faktor bis 50 kg", 50.0, 1.5, "Faktor"),
    ("Wenden", "Faktor über 50 kg (Kran)", None, 3.0, "Faktor"),
    ("Nacharbeit", "Spritzer entfernen", None, 1.5, "min je m Naht"),
    ("Nacharbeit", "Naht verschleifen", None, 4.0, "min je m Naht"),
    ("Nacharbeit", "bündig planschleifen", None, 8.0, "min je m Naht"),
    ("Nachbehandlung", "Beizen Edelstahl", None, 3.0, "min je m Naht"),
    ("Richten", "ab Naht je kg", None, 0.1, "m Naht je kg"),
    ("Richten", "bis Wanddicke", None, 3.0, "mm"),
    ("Richten", "Zeit je m Naht", None, 2.0, "min je m Naht"),
    ("Prüfen", "Sichtprüfung je Baugruppe", None, 1.0, "min je Baugruppe"),
    ("Prüfen", "je m Naht", None, 0.3, "min je m Naht"),
    # Plan Schweißbaugruppe 10.11.2026 (G1, G2, G4)
    ("Ansatz", "Zeit je Naht", None, 10.0, "s je Naht und Seite"),          # Brenner ansetzen, Endkrater füllen
    ("Schweißlage", "Rundnaht drehbar bis", None, 20.0, "kg"),               # leichte Baugruppe wird gedreht: PA
    ("Nahtvorbereitung", "Fase ab Dicke", None, 4.0, "mm"),                  # Stumpf- und Ecknaht: Fase anbringen
    ("Nahtvorbereitung", "Zeit je m Naht", None, 3.0, "min je m Naht"),
    # Plan Schweißbaugruppe Teil 2, 13.11.2026 (G5, G6, G7)
    ("Vorwärmen", "ab Wanddicke", None, 20.0, "mm"),                         # nur Stahl (nicht Edelstahl, Aluminium)
    ("Vorwärmen", "Zeit je m Naht", None, 2.0, "min je m Naht"),
    ("Prüfumfang", "Qualität erhöht", None, 10.0, "% der Nahtlänge"),        # Oberflächenrissprüfung über Sicht hinaus
    ("Prüfumfang", "Qualität Sichtnaht", None, 0.0, "% der Nahtlänge"),
    ("Prüfumfang", "Zeit je m geprüfte Naht", None, 15.0, "min je m Naht"),
    ("Prüfumfang", "Fremdleistung je m geprüfte Naht", None, 0.0, "€ je m Naht"),   # > 0: Fremdleistung statt Zeit
    ("Vorrichtung", "Bauzeit", None, 120.0, "min je Vorrichtung"),           # Vergleich: ab welcher Stückzahl lohnt sie
) + vorrichtung.RICHTWERTE      # ASM-006 (Plan N4 16.11.2026): Vorschlag Einmalbetrag einer Vorrichtung
NEU_1011 = ("Ansatz", "Schweißlage", "Nahtvorbereitung")      # Regel-Arten des Plans 10.11.2026
NEU_1311 = ("Vorwärmen", "Prüfumfang", "Vorrichtung")         # Regel-Arten des Plans Teil 2, 13.11.2026


def richtwerte(neu=True):
    """Zeilen der Tabelle schweiss_regeln mit Status 'Richtwert'. neu=False: ohne die Regeln des Plans 10.11.2026
    (Ansatz, Schweißlage, Nahtvorbereitung), also der Stand bis 0.9.277."""
    from .bg_auto import AUTO_RICHTWERTE        # Automatik je Arbeitsgang (01.12.2026): Abschluss, Oberfläche
    return [dict(art=a, wert=w, bis=b, zahl=z, einheit=e, status="Richtwert",
                 bemerkung="Richtwert, bitte an die eigene Fertigung anpassen" if z is not None else
                 "Preis aus Ihren Lieferantenangeboten eintragen (leer = Preis fehlt)")
            for a, w, b, z, e in RICHTWERTE + (AUTO_RICHTWERTE if neu else ())
            if neu or a not in NEU_1011 + NEU_1311]


_zahl, _n, _text = baugruppe._zahl, baugruppe._n, baugruppe._text


class Regeln:
    """Regelwerte aus schweiss_regeln: wert(art, ausprägung) und stufe(art, bis-Wert) (kleinstes 'bis' ≥ x, sonst
    die Zeile ohne 'bis'); richtwert = mindestens ein benutzter Wert ist noch Richtwert."""

    def __init__(self, tabellen):
        self.zeilen = [z for z in (tabellen or {}).get("schweiss_regeln") or () if _zahl(z.get("zahl"))]
        self.richtwert = False

    def _merken(self, z):
        if z is not None and z.get("status") == "Richtwert":
            self.richtwert = True
        return z

    def wert(self, art, auspraegung):
        z = self._merken(next((z for z in self.zeilen if z.get("art") == art
                               and str(z.get("wert") or "").strip() == auspraegung), None))
        return z["zahl"] if z else None

    def stufe(self, art, x, praefix=""):
        """Wert der Zeile mit dem kleinsten 'bis' ≥ x (Heftabstand nach Wanddicke, Wenden nach Gewicht); ohne
        passende Zeile die ohne 'bis'. praefix: nur Ausprägungen, die so beginnen."""
        kand = [z for z in self.zeilen if z.get("art") == art and str(z.get("wert") or "").startswith(praefix)]
        mit = [z for z in kand if _zahl(z.get("bis")) and _zahl(x) and z["bis"] >= x - 1e-9]
        z = min(mit, key=lambda z: z["bis"]) if mit else next((z for z in kand if not _zahl(z.get("bis"))), None)
        z = self._merken(z)
        return (z["zahl"], z.get("wert")) if z else (None, None)


# ------------------------------------------------------------------ Positionierhilfe
def _ist_rohr(p):
    return not baugruppe.ist_baugruppe(p) and (p.get("art") or "Rohrlaserteil") == "Rohrlaserteil"


def _schluessel(p):
    """Wie eine Steckverbindung ein Teil nennt: Pos.-Nummer oder Artikelnummer."""
    return {str(p.get("pos") or ""), str(p.get("artikel") or "").strip()} - {""}


def hilfen_vorschlag(bg, positionen, bg_id):
    """{Index: (Positionierhilfe, Begründung)} für alle Einzelteile der Baugruppe nach dem Rechenweg oben."""
    idx = baugruppe.teile(positionen, bg_id)
    gesteckt = set()
    for v in bg.get("steckverbindungen") or ():
        if isinstance(v, dict):
            gesteckt |= {str(v.get("aufnahme") or "").strip(), str(v.get("stecker") or "").strip()} - {""}
    vorrichtung = {ag.get("knoten") or "" for ag in bg["arbeitsgaenge"] if "vorrichtung" in str(ag.get("name") or "").lower()}
    marken = {}                     # Knoten -> Anbauteile mit Marke je Stück des Knotens
    for i in idx:
        p = positionen[i]
        if _ist_rohr(p):
            n = sum(1 for a in anbau.lesen(p.get("anbauteile")) if a.get("bearbeitung") in MARKEN
                    and a.get("status") != anbau.AUSGESCHLOSSEN)
            kn = baugruppe.zuordnung(p)[1]
            marken[kn] = marken.get(kn, 0) + n * (p.get("je_knoten") if _zahl(p.get("je_knoten")) else 1)
    out = {}
    for i in sorted(idx, key=lambda i: (_n(positionen[i].get("pos")), i)):
        p = positionen[i]
        kn = baugruppe.zuordnung(p)[1]
        je = p.get("je_knoten") if _zahl(p.get("je_knoten")) and p["je_knoten"] >= 1 else 1
        if _schluessel(p) & gesteckt:
            out[i] = ("Steckverbindung", "Teil einer Steckverbindung der Baugruppe")
        elif kn in vorrichtung or "" in vorrichtung:
            out[i] = ("Vorrichtung", "Arbeitsgang Vorrichtung an " + ("der Baugruppe" if "" in vorrichtung
                                                                       else "seiner Unterbaugruppe"))
        elif not _ist_rohr(p) and marken.get(kn, 0) >= je:
            marken[kn] -= je
            out[i] = ("Gravur", "Lage auf dem Rohr graviert (Anbauteil mit Umriss bzw. Marke)")
        else:
            out[i] = ("frei", "keine Positionierhilfe erkannt")
    return out


def hilfe(p, vorschlag):
    """(Positionierhilfe, Herkunft, Begründung) eines Einzelteils: Spalte bg_hilfe (bestätigt/von Hand), sonst der
    Vorschlag."""
    if p.get("bg_hilfe") in POSITIONIERHILFEN:
        return p["bg_hilfe"], HAND, "bestätigt bzw. von Hand"
    h, grund = vorschlag or ("frei", "keine Positionierhilfe erkannt")
    return h, VORSCHLAG, grund


# ------------------------------------------------------------------ Rüsten, Positionieren, Wenden
def ruesten(bg, positionen, bg_id, regeln):
    """(Minuten einmalig je Auftrag, Begründung) oder (None, was fehlt)."""
    grund, je = regeln.wert("Rüsten", "Grundrüstzeit"), regeln.wert("Rüsten", "je Teilenummer")
    if grund is None or je is None:
        return None, "Regel Rüsten (Grundrüstzeit, je Teilenummer) fehlt"
    n = len(baugruppe.teile(positionen, bg_id))
    t, text = grund + je * n, f"{_text(grund)} + {_text(je)} × {n} Teilenummer{'n' if n != 1 else ''}"
    if any("vorrichtung" in str(ag.get("name") or "").lower() for ag in bg["arbeitsgaenge"]):
        v = regeln.wert("Rüsten", "Vorrichtung")
        if v is None:
            return None, "Regel Rüsten Vorrichtung fehlt"
        t, text = t + v, text + f" + {_text(v)} Vorrichtung"
    return t, text + f" = {_text(round(t, 2))} min je Auftrag"


def positionieren(bg, positionen, bg_id, regeln, hilfen, k=None):
    """(Minuten je Baugruppe, Begründung) oder (None, was fehlt); hilfen = {Index: Positionierhilfe}. k: Profile und
    Werkstoffe für das Stückgewicht (Basisteil = schwerstes Teil, Faktor nach Gewicht)."""
    zeiten = {h: regeln.wert("Positionieren", h) for h in POSITIONIERHILFEN + (BASISTEIL,)}
    mit_faktor = any(z.get("art") == "Positionieren" and str(z.get("wert") or "").startswith("Faktor")
                     for z in regeln.zeilen)
    teile_kn = {}
    for i in sorted(baugruppe.teile(positionen, bg_id), key=lambda i: (_n(positionen[i].get("pos")), i)):
        teile_kn.setdefault(baugruppe.zuordnung(positionen[i])[1], []).append(i)
    kinder = {}
    for kn_ in bg["knoten"]:
        kinder.setdefault(kn_.get("parent") or "", []).append(kn_)

    def stufe(g):
        if not mit_faktor or g is None:
            return 1.0, None
        f, name = regeln.stufe("Positionieren", g, "Faktor")
        return (f, name) if f is not None else (1.0, None)

    summe, stueck, fehlt = 0.0, {}, set()
    for kn in [""] + [x["id"] for x in bg["knoten"]]:
        f = baugruppe.faktor(bg, kn) or 0
        posten = [(hilfen.get(i, "frei"), positionen[i].get("je_knoten") if _zahl(positionen[i].get("je_knoten"))
                   else 1, bg_mengen.teil_werte(positionen[i], k)["gewicht"]) for i in teile_kn.get(kn, ())]
        posten += [("frei", _n(x.get("menge")) or 1, (bg_mengen.mengen(bg, positionen, k, x["id"])["gewicht"] or None)
                    if k is not None else None) for x in kinder.get(kn, ())]
        if not posten:
            continue
        # Basisteil: das schwerste Teil (gleich schwer oder ohne Gewicht: das erste nach Pos.)
        b = max(range(len(posten)), key=lambda j: (posten[j][2] or 0, -j))
        h_b, n_b, g_b = posten[b]
        posten = [(BASISTEIL, 1, g_b)] + ([(h_b, n_b - 1, g_b)] if n_b > 1 else []) + posten[:b] + posten[b + 1:]
        for h, n, g in posten:
            if zeiten[h] is None:
                fehlt.add(h)
                continue
            fg, name = stufe(g)
            summe += zeiten[h] * fg * n * f
            schl = (h, fg, name if fg != 1 else None)
            stueck[schl] = stueck.get(schl, 0) + n * f
    if fehlt:
        return None, "Regel Positionieren fehlt: " + ", ".join(sorted(fehlt))
    if not stueck:
        return None, "keine Einzelteile"
    teile = " + ".join(f"{_text(n)} × {_text(zeiten[h])} ({h})"
                       + (f" × {_text(fg)} ({name.replace('Faktor ', '')})" if name and fg != 1 else "")
                       for (h, fg, name), n in stueck.items())
    return summe, f"{teile} = {_text(round(summe, 2))} min je Baugruppe"


def gewicht(bg, positionen=None, k=None):
    """Gewicht der Baugruppe [kg]: Stammdaten der Baugruppe (Feld Gewicht, Komma erlaubt), sonst Summe der
    Einzelteile (bg_mengen, nur mit positionen), sonst None."""
    return bg_mengen.gewicht(bg, positionen, k)[0]


def wenden(bg, regeln, positionen=None, k=None):
    """(Minuten je Wenden, Anzahl, Begründung) oder (None, None, was fehlt bzw. None ohne Wendevorgänge). Gewicht wie
    gewicht()."""
    n = bg.get("wenden")
    if not _zahl(n) or n <= 0:
        return None, None, None
    zeit = regeln.wert("Wenden", "Zeit je Wenden")
    if zeit is None:
        return None, None, "Regel Wenden (Zeit je Wenden) fehlt"
    g, herkunft = bg_mengen.gewicht(bg, positionen, k)
    if g is None:
        return None, None, ("Gewicht der Baugruppe fehlt (Stammdaten der Baugruppe oder Gewicht der Einzelteile) für "
                            "den Faktor beim Wenden")
    f, stufe = regeln.stufe("Wenden", g, "Faktor")
    if f is None:
        return None, None, "Regel Wenden (Faktor nach Gewicht) fehlt"
    return zeit * f, int(n), (f"{int(n)} × {_text(zeit)} min × {_text(f)} ({stufe}, {_text(round(g, 1))} kg aus "
                              f"{herkunft})")


# ------------------------------------------------------------------ Heften und Nacharbeit
def dicke(naht):
    """Maßgebende (kleinere) Wanddicke einer Nahtgruppe: Feld dicke, bei Stumpf- und Ecknaht sonst das Maß."""
    if _zahl(naht.get("dicke")) and naht["dicke"] > 0:
        return naht["dicke"]
    if naht.get("nahtart") != "Kehlnaht" and _zahl(naht.get("mass")) and naht["mass"] > 0:
        return naht["mass"]
    return None


def heftpunkte(naht, regeln):
    """(Heftpunkte je Naht, Begründung) oder (None, was fehlt)."""
    if not _zahl(naht.get("laenge")) or naht["laenge"] <= 0:
        return None, "Nahtlänge fehlt"
    d = dicke(naht)
    if d is None:
        return None, "Wanddicke fehlt (Spalte Dicke)"
    abstand, stufe = regeln.stufe("Heftabstand", d)
    if not abstand:
        return None, "Regel Heftabstand fehlt"
    art = "gesteckt" if naht.get("gesteckt") else "rundum" if naht.get("rundum") else "gerade"
    mind = regeln.wert("Heften", f"Mindestzahl {art}")
    if mind is None:
        return None, f"Regel Heften Mindestzahl {art} fehlt"
    text = ""
    if art == "gesteckt":
        f = regeln.wert("Heften", "Faktor Abstand gesteckt")
        if f is None:
            return None, "Regel Heften Faktor Abstand gesteckt fehlt"
        abstand, text = abstand * f, f" × {_text(f)} (gesteckt)"
    if naht.get("werkstoff") in ("Edelstahl", "Aluminium"):       # mehr Verzug: enger heften (Schritt 5)
        f = regeln.wert("Heften", "Faktor Abstand Edelstahl/Aluminium")
        if f:
            abstand, text = abstand * f, text + f" × {_text(f)} ({naht['werkstoff']})"
    mind, mtext = int(mind), str(int(mind))
    if art == "rundum":           # geschlossene Naht: keine Enden; große Rohre je Umfang einen Punkt mehr
        je = regeln.wert("Heften", "Umfang je Heftpunkt rundum")
        if je:
            mind = max(mind, math.ceil(naht["laenge"] / je - 1e-9))
            mtext = f"{mtext}, {_text(naht['laenge'])} ÷ {_text(je)}"
        n = max(mind, math.ceil(naht["laenge"] / abstand - 1e-9))
        formel = f"aufrunden({_text(naht['laenge'])} ÷ {_text(round(abstand, 2))})"
    else:                         # offene Naht: Punkte an beiden Enden, dazwischen im Heftabstand
        n = max(mind, math.ceil(naht["laenge"] / abstand - 1e-9) + 1)
        formel = f"aufrunden({_text(naht['laenge'])} ÷ {_text(round(abstand, 2))}) + 1"
    return n, f"max({mtext}, {formel}) = {n}; Heftabstand {stufe}{text}, Wand {_text(d)} mm"


def stufe_vorschlag(naht, bg):
    """(Nacharbeitsstufe, Begründung) aus Qualität der Nahtgruppe und Oberfläche der Baugruppe."""
    q = str(naht.get("qualitaet") or "").strip().lower()
    if q == "sichtnaht":
        return "bündig planschleifen", "Qualität Sichtnaht"
    if q == "erhöht":
        return "Naht verschleifen", "Qualität erhöht"
    if naht.get("nahtart") in AUSSEN_NAEHTE:
        return "Naht verschleifen", f"{naht['nahtart']} liegt außen in der Fläche (Kehlnaht innen: nicht schleifbar)"
    ob = str((bg.get("stamm") or {}).get("oberflaeche") or "").lower()
    if any(w in ob for w in BESCHICHTET):
        return "Spritzer entfernen", f"Oberfläche {bg['stamm'].get('oberflaeche')}"
    return "keine", "Oberfläche roh, Qualität normal"


def verputzen(bg, regeln, tabellen):
    """(Minuten je Baugruppe, Begründung) oder (None, was fehlt) aus den Nacharbeitsstufen der Nahtgruppen."""
    summe, teile, fehlt = 0.0, [], set()
    for nt in bg["naehte"]:
        st = nt.get("nacharbeit")
        if not st or st == "keine":
            continue
        min_m = regeln.wert("Nacharbeit", st)
        if min_m is None:
            fehlt.add(st)
            continue
        m = baugruppe.naht_meter(nt, baugruppe.faktor(bg, nt.get("knoten") or "") or 0)
        z = baugruppe._faktor_zeile(tabellen or {}, "Zugänglichkeit", nt.get("zugang"))
        fz = _n((z or {}).get("faktor")) or 1.0
        summe += m * min_m * fz
        teile.append(f"{_text(round(m, 3))} m × {_text(min_m)}" + (f" × {_text(fz)}" if fz != 1 else ""))
    if fehlt:
        return None, "Regel Nacharbeit fehlt: " + ", ".join(sorted(fehlt))
    if not teile:
        return None, None
    return summe, " + ".join(teile) + f" = {_text(round(summe, 2))} min je Baugruppe"


# ------------------------------------------------------------------ Werkstoff, Beizen, Richten, Prüfen (Schritt 2)
def teile_wand(bg, positionen, k, knoten_id=""):
    """Kleinste Wanddicke der Rohre einer (Unter-)Baugruppe aus den Profil-Stammdaten (k), wenn die Nahtgruppe
    keine Dicke hat (Patrick 03.11.2026: sonst keine Heftpunkte); None ohne Teile oder Stammdaten."""
    if k is None:
        return None
    bereich = bg_mengen._unter(bg, knoten_id)
    waende = []
    for i in baugruppe.teile(positionen, bg["id"]):
        p = positionen[i]
        if bereich is not None and baugruppe.zuordnung(p)[1] not in bereich:
            continue
        w = (k.profile.get(p.get("profil_id")) or {}).get("wand")
        if _zahl(w) and w > 0:
            waende.append(float(w))
    return min(waende) if waende else None


def werkstoff_vorschlag(bg, positionen, k, knoten_id=""):
    """(Kategorie, Begründung) der Teile einer (Unter-)Baugruppe: häufigste Werkstoff-Kategorie (Stück je Baugruppe)
    der Teile darin; None bei Stahl, ohne Teile oder ohne Stammdaten (k)."""
    if k is None:
        return None
    bereich = bg_mengen._unter(bg, knoten_id)
    zahl = {}
    for i in baugruppe.teile(positionen, bg["id"]):
        p = positionen[i]
        kn = baugruppe.zuordnung(p)[1]
        if bereich is not None and kn not in bereich:
            continue
        kat = (k.werkstoffe.get(p.get("werkstoff_id")) or {}).get("kategorie")
        if kat:
            zahl[kat] = zahl.get(kat, 0) + (p.get("je_knoten") if _zahl(p.get("je_knoten")) else 1)
    if not zahl:
        return None
    kat = max(sorted(zahl), key=lambda x: zahl[x])
    if kat == "Stahl":
        return None
    andere = sorted(x for x in zahl if x != kat)
    return kat, f"Werkstoff der Teile: {kat}" + (f" (auch {', '.join(andere)})" if andere else "")


def _naht_m(nt, bg):
    return baugruppe.naht_meter(nt, baugruppe.faktor(bg, nt.get("knoten") or "") or 0)


def beizen(bg, regeln):
    """(Minuten je Baugruppe, Begründung) oder (None, was fehlt bzw. None ohne Edelstahl)."""
    m = sum(_naht_m(nt, bg) for nt in bg["naehte"] if nt.get("werkstoff") == EDELSTAHL)
    if not m:
        return None, None
    z = regeln.wert("Nachbehandlung", "Beizen Edelstahl")
    if z is None:
        return None, "Regel Nachbehandlung Beizen Edelstahl fehlt (Richtwerte laden)"
    return m * z, f"{_text(round(m, 3))} m Naht Edelstahl × {_text(z)} min/m = {_text(round(m * z, 2))} min je Baugruppe"


def richten(bg, regeln, positionen=None, k=None):
    """(Minuten je Baugruppe, Begründung) oder (None, Grund bzw. None, wenn nicht zu richten oder Regeln fehlen)."""
    ab, bis, zeit = (regeln.wert("Richten", w) for w in ("ab Naht je kg", "bis Wanddicke", "Zeit je m Naht"))
    m = sum(_naht_m(nt, bg) for nt in bg["naehte"])
    if None in (ab, bis, zeit) or not m:
        return None, None
    wand = min((d for d in (dicke(nt) for nt in bg["naehte"]) if d), default=None)
    if wand is None or wand > bis + 1e-9:
        return None, None
    g, _ = bg_mengen.gewicht(bg, positionen, k)
    if g is None:
        return None, "Richten: Gewicht der Baugruppe fehlt"
    if m / g < ab - 1e-9:
        return None, None
    return m * zeit, (f"{_text(round(m, 3))} m Naht ÷ {_text(round(g, 1))} kg = {_text(round(m / g, 3))} m/kg ≥ "
                      f"{_text(ab)}, Wand {_text(wand)} mm ≤ {_text(bis)} mm: {_text(round(m, 3))} m × {_text(zeit)} "
                      f"min/m = {_text(round(m * zeit, 2))} min je Baugruppe")


def pruefen(bg, regeln):
    """(Minuten je Baugruppe, Begründung) oder (None, None) ohne Regeln bzw. Nahtgruppen."""
    grund, je_m = regeln.wert("Prüfen", "Sichtprüfung je Baugruppe"), regeln.wert("Prüfen", "je m Naht")
    if grund is None or je_m is None or not bg["naehte"]:
        return None, None
    m = sum(_naht_m(nt, bg) for nt in bg["naehte"])
    t = grund + m * je_m
    return t, f"{_text(grund)} + {_text(round(m, 3))} m × {_text(je_m)} min/m = {_text(round(t, 2))} min je Baugruppe"


# ------------------------------------------------------------------ Schweißlage, Nahtvorbereitung (Plan 10.11.2026)
_OBEN = {"+Z": (0, 0, 1), "-Z": (0, 0, -1), "+X": (1, 0, 0), "-X": (-1, 0, 0), "+Y": (0, 1, 0), "-Y": (0, -1, 0)}
SENKRECHT_COS = 0.7          # Nahtstück steiler als ~45° zur Auflage zählt als senkrecht
SENKRECHT_AB, GEMISCHT_AB = 0.75, 0.25     # Anteil senkrechter Länge: ab 75 % steigend, 25–75 % gemischt (Rundnaht)


def _senkrecht_anteil(linien, oben):
    """Anteil der Nahtlänge (0..1), der in der Lage 'oben' senkrecht verläuft; None ohne Nahtverlauf."""
    u = _OBEN[oben]
    gesamt = senkrecht = 0.0
    for z in linien or ():
        if not isinstance(z, (list, tuple)):
            continue
        pk = [z[i:i + 3] for i in range(0, len(z) - 2, 3)]
        for a, b in zip(pk, pk[1:]):
            d = [b[j] - a[j] for j in range(3)]
            lg = math.sqrt(sum(x * x for x in d))
            if lg <= 1e-9:
                continue
            gesamt += lg
            if abs(sum(d[j] * u[j] for j in range(3))) / lg >= SENKRECHT_COS:
                senkrecht += lg
    return senkrecht / gesamt if gesamt else None


def lagen_erlaubt(bg):
    """Auflagelagen der Baugruppe beim Schweißen: die aus dem STEP nötigen (baugruppe.lagen_aus_step); sind die
    Wendevorgänge von Hand oder bestätigt kleiner, nur so viele Lagen (dann bleiben Nähte über Kopf)."""
    lagen, _ = baugruppe.lagen_aus_step(bg)
    if not lagen:
        return None
    if wenden_status(bg) in (HAND, BESTAETIGT):
        lagen = lagen[:max(1, int(bg.get("wenden") or 0) + 1)]
    return lagen


def lage_vorschlag(nt, bg, regeln, tabellen, gewicht=None, lagen=None):
    """(Schweißlage PA/PB/PF/PE, Begründung) einer Nahtgruppe aus Nahtverlauf und Erreichbarkeit im STEP oder
    (None, None) ohne STEP-Angaben bzw. ohne die Regel Schweißlage; (None, was fehlt), wenn die Lage in den
    Schweiß-Faktoren fehlt (nichts erfinden)."""
    drehbar = regeln.wert("Schweißlage", "Rundnaht drehbar bis")
    if drehbar is None or not nt.get("linien") or not nt.get("seiten"):
        return None, None
    lagen = lagen if lagen is not None else lagen_erlaubt(bg)
    if not lagen:
        return None, None
    punkte = [set(s) for s in nt["seiten"] if isinstance(s, list) and s]
    if not punkte:
        return None, None
    treffer = {x: sum(1 for p in punkte if x in p) for x in lagen}
    oben = max(lagen, key=lambda x: treffer[x])          # Lage, in der die meisten Nahtpunkte erreichbar sind
    anteil = _senkrecht_anteil(nt["linien"], oben)
    if anteil is None:
        return None, None
    if not treffer[oben]:
        lage, text = "PE", f"STEP: in den Lagen {', '.join(lagen)} oben nur von unten erreichbar (über Kopf)"
    elif nt.get("rundum") or GEMISCHT_AB <= anteil < SENKRECHT_AB:
        if _zahl(gewicht) and gewicht <= drehbar + 1e-9:
            lage, text = "PA", (f"Rundnaht, Baugruppe {_text(round(gewicht, 1))} kg ≤ {_text(drehbar)} kg: wird "
                                "gedreht (Wannenlage)")
        else:
            lage = "PF"
            text = ("Rundnaht, " + (f"Baugruppe {_text(round(gewicht, 1))} kg > {_text(drehbar)} kg" if _zahl(gewicht)
                                    else "Gewicht der Baugruppe unbekannt") + ": nicht drehbar, teils steigend")
    elif anteil >= SENKRECHT_AB:
        lage, text = "PF", f"STEP: {_text(round(anteil * 100))} % der Naht senkrecht in Lage {oben} oben (steigend)"
    elif nt.get("nahtart") == "Stumpfnaht":
        lage, text = "PA", f"STEP: Stumpfnaht waagerecht in Lage {oben} oben (Wannenlage)"
    else:
        lage, text = "PB", f"STEP: {nt.get('nahtart') or 'Naht'} waagerecht in Lage {oben} oben"
    if baugruppe._faktor_zeile(tabellen or {}, "Schweißlage", lage) is None:
        return None, f"Schweißlage „{lage}“ fehlt in den Schweiß-Faktoren"
    return lage, text


def _fase_am_teil(bg, positionen, knoten_id=""):
    """Name der Zusatzarbeit, wenn ein Einzelteil der (Unter-)Baugruppe die Schweißfase schon trägt, sonst None."""
    from . import rechnen
    bereich = bg_mengen._unter(bg, knoten_id)
    for i in baugruppe.teile(positionen or [], bg["id"]):
        p = positionen[i]
        if bereich is not None and baugruppe.zuordnung(p)[1] not in bereich:
            continue
        try:
            liste = rechnen.zusatz_liste(p)
        except (TypeError, ValueError):
            continue
        for e in liste or ():
            name = str((e or {}).get("name") or "")
            if "fase" in name.lower():
                return name
    return None


def nahtvorbereitung(bg, regeln, positionen=None):
    """(Minuten je Baugruppe, Begründung) für das Anfasen der Stumpf- und Ecknähte ab 'Fase ab Dicke' oder
    (None, None) ohne Regeln bzw. ohne solche Nähte."""
    ab, zeit = regeln.wert("Nahtvorbereitung", "Fase ab Dicke"), regeln.wert("Nahtvorbereitung", "Zeit je m Naht")
    if ab is None or zeit is None:
        return None, None
    m, schon = 0.0, set()
    for nt in bg["naehte"]:
        d = dicke(nt)
        if nt.get("nahtart") not in AUSSEN_NAEHTE or d is None or d < ab - 1e-9:
            continue
        name = _fase_am_teil(bg, positionen, nt.get("knoten") or "")
        if name:
            schon.add(name)
            continue
        m += _naht_m(nt, bg)
    if not m:
        return None, None
    text = (f"{_text(round(m, 3))} m Stumpf-/Ecknaht ab {_text(ab)} mm × {_text(zeit)} min/m = "
            f"{_text(round(m * zeit, 2))} min je Baugruppe")
    if schon:
        text += f" (ohne Nähte mit Zusatzarbeit {', '.join(sorted(schon))} am Teil)"
    return m * zeit, text


# ------------------------------------------------------------------ Vorwärmen, Prüfumfang, Vorrichtung (Teil 2)
OHNE_VORWAERMEN = (EDELSTAHL, "Aluminium")


def vorwaermen(bg, regeln):
    """(Minuten je Baugruppe, Begründung) für das Vorwärmen dicker Stahlnähte ab 'ab Wanddicke' oder (None, None)
    ohne Regeln bzw. ohne solche Nähte (G5)."""
    ab, zeit = regeln.wert("Vorwärmen", "ab Wanddicke"), regeln.wert("Vorwärmen", "Zeit je m Naht")
    if ab is None or zeit is None or ab <= 0:
        return None, None
    m = sum(_naht_m(nt, bg) for nt in bg["naehte"]
            if nt.get("werkstoff") not in OHNE_VORWAERMEN and (dicke(nt) or 0) >= ab - 1e-9)
    if not m:
        return None, None
    return m * zeit, (f"{_text(round(m, 3))} m Naht in Stahl ab {_text(ab)} mm Wand × {_text(zeit)} min/m = "
                      f"{_text(round(m * zeit, 2))} min je Baugruppe")


def pruefumfang(bg, regeln):
    """Oberflächenrissprüfung nach Qualität der Nahtgruppen (G6): dict(m, zeit_min, eur_m, text) oder None ohne
    Regeln bzw. ohne zu prüfende Naht. eur_m > 0: Fremdleistung in € je m geprüfte Naht, sonst eigene Zeit."""
    zeit = regeln.wert("Prüfumfang", "Zeit je m geprüfte Naht")
    eur = regeln.wert("Prüfumfang", "Fremdleistung je m geprüfte Naht")
    if zeit is None and not eur:
        return None
    m, teile = 0.0, []
    for q in ("erhöht", "Sichtnaht"):
        anteil = regeln.wert("Prüfumfang", f"Qualität {q}")
        if not anteil or anteil <= 0:
            continue
        lang = sum(_naht_m(nt, bg) for nt in bg["naehte"] if str(nt.get("qualitaet") or "").strip() == q)
        if lang:
            m += lang * min(anteil, 100.0) / 100
            teile.append(f"{_text(round(lang, 3))} m {q} × {_text(anteil)} %")
    if not m:
        return None
    kopf = " + ".join(teile) + f" = {_text(round(m, 3))} m geprüft"
    if eur and eur > 0:
        return dict(m=m, zeit_min=None, eur_m=eur,
                    text=f"{kopf} × {_text(eur)} €/m = {_text(round(m * eur, 2))} € Fremdleistung je Baugruppe")
    return dict(m=m, zeit_min=m * zeit, eur_m=None,
                text=f"{kopf} × {_text(zeit)} min/m = {_text(round(m * zeit, 2))} min je Baugruppe")


def _zfp_setzen(bg, pr, satz_id, richtwert, out):
    """Arbeitsgang der Oberflächenrissprüfung als Zeit oder als Fremdleistung (€ je m geprüfte Naht × Menge)."""
    if pr is None:
        return _ag_setzen(bg, ZFP, None, None, satz_id, richtwert, out)
    if pr["eur_m"]:
        _ag_setzen(bg, ZFP, dict(menge=round(pr["m"], 4)), pr["text"], None, richtwert, out)
    else:
        _ag_setzen(bg, ZFP, dict(zeit_min=round(pr["zeit_min"], 4)), pr["text"], satz_id, richtwert, out)
    ag = next((a for a in bg["arbeitsgaenge"] if (a.get("vk") or {}).get("art") == ZFP), None)
    if ag is None or ag_status(ag) != VORSCHLAG:
        return None
    if pr["eur_m"]:
        ag.update(fremd=True, kosten_einheit=pr["eur_m"])
        ag.pop("satz_id", None)
    elif ag.get("fremd"):               # zurück von Fremdleistung auf eigene Zeit
        ag.pop("fremd", None)
        ag.pop("kosten_einheit", None)
    return None


def vorrichtung_vergleich(bg, positionen, regeln, hilfen, anzahl, k=None):
    """Lohnt sich eine Vorrichtung (G7)? Vergleicht das Positionieren wie jetzt mit dem Positionieren in einer
    Vorrichtung (alle frei angelegten Teile): dict(frei, ersparnis_min (je Baugruppe), bau_min, ab_stueck, lohnt,
    text) oder None (keine Regel 'Vorrichtung – Bauzeit', schon eine Vorrichtung, kein frei angelegtes Teil oder
    keine Ersparnis). Nur ein Vorschlag: es wird nichts angelegt."""
    bau = regeln.wert("Vorrichtung", "Bauzeit")
    if bau is None or bau <= 0 or not hilfen:
        return None
    if any("vorrichtung" in str(ag.get("name") or "").lower() for ag in bg["arbeitsgaenge"]):
        return None
    frei = [i for i, h in hilfen.items() if h == "frei"]
    if not frei:
        return None
    t_ist, _ = positionieren(bg, positionen, bg["id"], regeln, hilfen, k)
    t_vor, _ = positionieren(bg, positionen, bg["id"], regeln,
                             {i: ("Vorrichtung" if h == "frei" else h) for i, h in hilfen.items()}, k)
    if t_ist is None or t_vor is None or t_ist - t_vor <= 1e-9:
        return None
    ruest = regeln.wert("Rüsten", "Vorrichtung") or 0.0
    ersparnis = t_ist - t_vor
    ab = max(1, math.ceil((bau + ruest) / ersparnis - 1e-9))
    n = int(anzahl or 0)
    lohnt = n >= ab
    text = (f"Vorrichtung: {len(frei)} frei angelegte(s) Teil(e) sparen {_text(round(ersparnis, 2))} min je Baugruppe; "
            f"Bau {_text(bau)} min" + (f" + Rüsten {_text(ruest)} min" if ruest else "")
            + f" rechnen sich ab {ab} Baugruppen"
            + (f" (jetzt {n}: lohnt sich, spart zusammen {_text(round(ersparnis * n - bau - ruest, 1))} min)" if lohnt
               else f" (jetzt {n}: lohnt sich noch nicht)" if n else ""))
    return dict(frei=len(frei), ersparnis_min=ersparnis, bau_min=bau + ruest, ab_stueck=ab, lohnt=lohnt, text=text)


# ------------------------------------------------------------------ Vorschläge setzen, bestätigen, zählen
def _status(gemerkt, aktuell):
    """Herkunft eines Felds: hand, wenn es vom gemerkten Vorschlag abweicht, sonst der gemerkte Status."""
    if not isinstance(gemerkt, dict):
        return None
    if aktuell != gemerkt.get("wert"):
        return HAND
    return gemerkt.get("status") or VORSCHLAG


def naht_status(naht, feld):
    """Herkunft eines Felds einer Nahtgruppe (vorschlag, bestätigt, hand) oder None (nicht vorkalkuliert)."""
    return _status(((naht.get("vk") or {}).get(feld)), naht.get(feld))


def ag_status(ag):
    """Herkunft eines Arbeitsgangs der Vorkalkulation (vorschlag, bestätigt, hand) oder None."""
    vk = ag.get("vk")
    if not isinstance(vk, dict) or not vk.get("art"):
        return None
    werte = vk.get("wert") or {}
    if any(ag.get(f) != werte.get(f) for f in AG_FELDER):
        return HAND
    return vk.get("status") or VORSCHLAG


def _naht_setzen(nt, feld, wert, text, out, entfernen=False):
    st = naht_status(nt, feld)
    if st in (HAND, BESTAETIGT) or (st is None and nt.get(feld) not in (None, "")):
        if st is None:           # von Hand eingetragen, bevor vorkalkuliert wurde
            nt.setdefault("vk", {})[feld] = dict(wert=nt.get(feld), status=HAND, text="von Hand")
        elif st == HAND:
            nt["vk"][feld].update(status=HAND)
        return
    if wert is None:
        if entfernen and st == VORSCHLAG:       # Vorschlag ohne Grundlage mehr (z. B. Teile jetzt Stahl)
            nt.pop(feld, None)
            nt["vk"].pop(feld, None)
            out.append(f"Nahtgruppe {nt.get('nr') or ''}: {feld} entfernt".replace("  ", " "))
        return
    if nt.get(feld) != wert:
        out.append(f"Nahtgruppe {nt.get('nr') or ''}: {feld} {_text(wert) if _zahl(wert) else wert}".replace("  ", " "))
    nt[feld] = wert
    nt.setdefault("vk", {})[feld] = dict(wert=wert, status=VORSCHLAG, text=text)


def zugang_vorschlag(nt, tabellen):
    """(Zugänglichkeit, Begründung) aus der Erreichbarkeit im STEP (Feld zugang_step der Nahtgruppe, Schritt 4) oder
    (None, None) ohne STEP; (None, was fehlt), wenn die Stufe in den Schweiß-Faktoren fehlt (nichts erfinden)."""
    stufe = nt.get("zugang_step")
    wert = baugruppe.zugang_wert(stufe)
    if wert is None:
        return None, None
    if baugruppe._faktor_zeile(tabellen or {}, "Zugänglichkeit", wert) is None:
        return None, f"Zugänglichkeit „{wert}“ fehlt in den Schweiß-Faktoren"
    n = len(nt.get("seiten") or ())
    text = f"STEP: Brenner {stufe}" + (f", {n} freie Nahtpunkte" if n else "")
    if stufe == baugruppe.NICHT_ERREICHBAR:
        text += " (rechnet wie schlecht, Konstruktion prüfen)"
    return wert, text


def wenden_status(bg):
    """Herkunft der Wendevorgänge (vorschlag, bestätigt, hand) oder None (nicht aus STEP vorgeschlagen)."""
    return _status((bg.get("vk") or {}).get("wenden"), int(bg.get("wenden") or 0))


def _wenden_setzen(bg, n, text, out):
    """Wendevorgänge aus STEP (baugruppe.wenden_aus_step) als Vorschlag; Wert von Hand und bestätigter bleiben."""
    st = wenden_status(bg)
    if st == BESTAETIGT or (n is None and st != VORSCHLAG):
        return
    if st == HAND or (st is None and bg.get("wenden")):
        bg.setdefault("vk", {})["wenden"] = dict(wert=int(bg.get("wenden") or 0), status=HAND, text="von Hand")
        return
    if n is None:
        if st == VORSCHLAG:          # keine Angaben aus STEP mehr: Vorschlag entfernen
            bg.pop("wenden", None)
            bg["vk"].pop("wenden", None)
            out.append("Wendevorgänge entfernt")
        return
    if int(bg.get("wenden") or 0) != n:
        out.append(f"Wendevorgänge {n}")
    if n:
        bg["wenden"] = n
    else:
        bg.pop("wenden", None)
    bg.setdefault("vk", {})["wenden"] = dict(wert=n, status=VORSCHLAG, text=text)


def _ag_setzen(bg, art, werte, text, satz_id, richtwert, out):
    ag = next((a for a in bg["arbeitsgaenge"] if (a.get("vk") or {}).get("art") == art), None)
    st = ag_status(ag) if ag else None
    if st in (HAND, BESTAETIGT):
        if st == HAND:
            ag["vk"]["status"] = HAND
        return
    if werte is None:
        if ag is not None:       # Vorschlag ohne Grundlage mehr: entfernen
            bg["arbeitsgaenge"].remove(ag)
            out.append(f"{AG_NAMEN[art]} entfernt")
        return
    if ag is None:
        ag = dict(id=baugruppe.neue_id(), name=AG_NAMEN[art], knoten="", umlage=baugruppe.UMLAGE_AUFTRAG)
        bg["arbeitsgaenge"].append(ag)
    for f in AG_FELDER:
        ag.pop(f, None)
    ag.update({f: w for f, w in werte.items() if w is not None})
    if satz_id:
        ag["satz_id"] = satz_id
        ag.pop("satz", None)
    ag["vk"] = dict(art=art, status=VORSCHLAG, text=text, richtwert=richtwert,
                    wert={f: ag.get(f) for f in AG_FELDER})
    out.append(f"{AG_NAMEN[art]}: {text}")


def gewinde_nach_schweissen(bg, positionen, tabellen, k=None):
    """(Minuten je Baugruppe, Begründung) der Gewinde, die erst an der Baugruppe geschnitten werden (Haken „nach dem
    Schweißen“ in der Gewindeliste der Einzelteile, F7a), oder (None, ''). Zeit je Teil aus gewinde.nach_schweissen_s
    × Stück je Baugruppe (wie bg_mengen.mengen)."""
    if k is None:
        return None, ""
    from . import gewinde as gw
    s, teile = 0.0, []
    for i in baugruppe.teile(positionen, bg["id"]):
        p = positionen[i]
        t = gw.nach_schweissen_s(p, k, tabellen)
        f = baugruppe.faktor(bg, baugruppe.zuordnung(p)[1])
        if t <= 0 or not f:
            continue
        je = p.get("je_knoten") if _zahl(p.get("je_knoten")) and p["je_knoten"] >= 1 else 1
        s += t * je * f
        teile.append(f"Pos. {p.get('pos') or i + 1} {_text(round(t, 1))} s × {_text(je * f)}")
    if s <= 0:
        return None, ""
    return s / 60, ("Gewinde nach dem Schweißen: " + ", ".join(teile) + f" = {_text(round(s, 1))} s je Baugruppe")


def vorkalkulieren(p, positionen, tabellen, einstellungen=None, k=None):
    """Vorkalkulation der Baugruppen-Position p (Index in positionen egal, Einzelteile über bg_knoten): setzt in
    ihrer Baugruppe Heftpunkte und Nacharbeitsstufe der Nahtgruppen und die Arbeitsgänge Rüsten, Positionieren,
    Wenden und Verputzen als Vorschläge; Werte von Hand und bestätigte bleiben. Ändert nichts an den Positionen.
    Ergebnis: dict(bg (neue Baugruppe), aenderungen [Text], hinweise [Text], hilfen {Index: (Hilfe, Herkunft,
    Grund)}, richtwert)."""
    einst = einstellungen or {}
    bg = baugruppe.lesen(p.get("baugruppe"))
    if bg is None:
        return dict(bg=None, aenderungen=[], hinweise=["Baugruppendaten fehlen"], hilfen={}, richtwert=False)
    regeln = Regeln(tabellen)
    out, hinweise = [], []
    if not regeln.zeilen:
        hinweise.append("Keine Regeln der Vorkalkulation (Einstellungen → Schweiß-Vorkalkulation, Richtwerte laden)")
    vorschlag = hilfen_vorschlag(bg, positionen, bg["id"])
    hilfen = {i: hilfe(positionen[i], v) for i, v in vorschlag.items()}
    for nt in bg["naehte"]:
        wand = None if dicke(nt) is not None else teile_wand(bg, positionen, k, nt.get("knoten") or "")
        n, text = heftpunkte(dict(nt, dicke=wand) if wand else nt, regeln)
        if wand and n is not None:
            text += f" (Wand der Teile {_text(wand)} mm)"
        if n is None and not _zahl(nt.get("heftpunkte")):
            hinweise.append(f"Nahtgruppe {nt.get('nr') or ''}: Heftpunkte ohne Vorschlag, {text}".replace("  ", " "))
        _naht_setzen(nt, "heftpunkte", n, text, out)
        st, grund = stufe_vorschlag(nt, bg)
        _naht_setzen(nt, "nacharbeit", st, grund, out)
        w = werkstoff_vorschlag(bg, positionen, k, nt.get("knoten") or "")
        _naht_setzen(nt, "werkstoff", w[0] if w else None, w[1] if w else None, out, entfernen=True)
        z, text = zugang_vorschlag(nt, tabellen)
        if text and z is None:
            hinweise.append(f"Nahtgruppe {nt.get('nr') or ''}: {text}".replace("  ", " "))
        _naht_setzen(nt, "zugang", z, text, out, entfernen=True)
    satz = einst.get("schweiss_vk_satz") or "Schweißen"
    satz_na = einst.get("schweiss_vk_satz_nacharbeit") or satz
    t, text = ruesten(bg, positionen, bg["id"], regeln)
    _ag_setzen(bg, RUESTEN, None if t is None else dict(ruest_min=round(t, 2)), text, satz, regeln.richtwert, out)
    if t is None:
        hinweise.append(text)
    t, text = positionieren(bg, positionen, bg["id"], regeln, {i: h[0] for i, h in hilfen.items()}, k)
    _ag_setzen(bg, POSITIONIEREN, None if t is None else dict(zeit_min=round(t, 4)), text, satz, regeln.richtwert,
               out)
    if t is None:
        hinweise.append(text)
    _wenden_setzen(bg, *baugruppe.wenden_aus_step(bg), out)
    lagen = lagen_erlaubt(bg)                    # Schweißlage (G1): nach dem Wenden, das die Lagen festlegt
    if lagen:
        g_bg, _ = bg_mengen.gewicht(bg, positionen, k)
        for nt in bg["naehte"]:
            lg, text = lage_vorschlag(nt, bg, regeln, tabellen, g_bg, lagen)
            if text and lg is None:
                hinweise.append(f"Nahtgruppe {nt.get('nr') or ''}: {text}".replace("  ", " "))
            _naht_setzen(nt, "lage", lg, text, out, entfernen=True)
    t, n, text = wenden(bg, regeln, positionen, k)
    _ag_setzen(bg, WENDEN, None if t is None else dict(zeit_min=round(t, 4), menge=n), text, satz, regeln.richtwert,
               out)
    if text and t is None:
        hinweise.append(text)
    t, text = verputzen(bg, regeln, tabellen)
    _ag_setzen(bg, VERPUTZEN, None if t is None else dict(zeit_min=round(t, 4)), text, satz_na, regeln.richtwert,
               out)
    if text and t is None:
        hinweise.append(text)
    for art, (t, text), s in ((BEIZEN, beizen(bg, regeln), satz_na), (RICHTEN, richten(bg, regeln, positionen, k), satz),
                              (PRUEFEN, pruefen(bg, regeln), satz),
                              (FASE, nahtvorbereitung(bg, regeln, positionen), satz_na),
                              (VORWAERMEN, vorwaermen(bg, regeln), satz)):
        _ag_setzen(bg, art, None if t is None else dict(zeit_min=round(t, 4)), text, s, regeln.richtwert, out)
        if text and t is None:
            hinweise.append(text)
    _zfp_setzen(bg, pruefumfang(bg, regeln), satz, regeln.richtwert, out)
    t, text = gewinde_nach_schweissen(bg, positionen, tabellen, k)
    if t is not None:
        text += " (nur Zeit: der Preis je Gewinde steht am Einzelteil, Stundensatz hier 0 €/h)"
    _ag_setzen(bg, GEWINDE, None if t is None else dict(zeit_min=round(t, 4)), text, None, False, out)
    ag = next((a for a in bg["arbeitsgaenge"] if (a.get("vk") or {}).get("art") == GEWINDE), None)
    if ag is not None and ag_status(ag) == VORSCHLAG:       # Preis bleibt € je Gewinde (F3a): nicht doppelt
        ag["satz"] = 0.0
        ag.pop("satz_id", None)
    vv = vorrichtung_vergleich(bg, positionen, regeln, {i: h[0] for i, h in hilfen.items()}, p.get("stueck"), k)
    n = bg_mengen.anwenden(bg, positionen, k)        # Arbeitsgänge mit Bezug: Menge aus den Einzelteilen
    if n:
        out.append(f"Menge aus den Einzelteilen: {n} Arbeitsgang/-gänge")
    return dict(bg=bg, aenderungen=out, hinweise=hinweise, hilfen=hilfen, richtwert=regeln.richtwert, vorrichtung=vv)


def komplett(p, positionen, tabellen, einstellungen=None, k=None):
    """Vorkalkulation automatisch: erst alle Nahtvorschläge aus dem STEP als Nahtgruppen (a-Maß nach der Regel
    schweiss_a_regel, Verfahren = erstes aktives), dann vorkalkulieren. Ergebnis wie vorkalkulieren, zusätzlich
    naehte_neu (Anzahl)."""
    einst = einstellungen or {}
    bg = baugruppe.lesen(p.get("baugruppe"))
    if bg is None:
        return vorkalkulieren(p, positionen, tabellen, einst)
    regel = einst.get("schweiss_a_regel")
    regel = regel if _zahl(regel) and regel > 0 else baugruppe.A_REGEL_VORGABE
    verfahren = next((z["verfahren"] for z in tabellen.get("schweissverfahren") or ()
                      if z.get("verfahren") and z.get("aktiv", True) is not False), None)
    n = baugruppe.vorschlaege_anlegen(bg, regel, verfahren)
    r = vorkalkulieren(dict(p, baugruppe=baugruppe.speichern(bg)), positionen, tabellen, einst, k)
    r["naehte_neu"] = n
    if n:
        r["aenderungen"].insert(0, f"{n} Nahtgruppe(n) aus den STEP-Vorschlägen")
    return r


# ------------------------------------------------------------------ Automatik außerhalb des Editors (Plan 10.11.2026)
NAHT_SCHLUESSEL = ("verfahren", "nahtart", "mass", "lage", "zugang", "qualitaet", "werkstoff", "dicke")
TEIL_FELDER = ("art", "bg_knoten", "je_knoten", "profil_id", "werkstoff_id", "laenge", "gewicht_teil", "bg_hilfe",
               "zusatz", "technik", "anbau", "virtuell")


def teile_kennung(bg, positionen):
    """Kennung der Einzelteile einer Baugruppe: ändert sie sich (Teil dazu oder weg, Profil, Werkstoff, Länge, Wand,
    Stück je Baugruppe, Zusatzarbeiten), sind die Vorschläge der Vorkalkulation neu zu rechnen (A1)."""
    def wert(p, f):
        w = p.get(f)
        if f == "zusatz":                   # nur die Schweißfase am Teil ändert die Vorkalkulation (G4)
            return "fase" if "fase" in str(w or "").lower() else ""
        return "" if w is None else str(w)
    return tuple(sorted((str(positionen[i].get("id")),) + tuple(wert(positionen[i], f) for f in TEIL_FELDER)
                        for i in baugruppe.teile(positionen, bg["id"])))


def naht_offen(nt):
    """True, wenn die Nahtgruppe noch ungeprüft ist: ein Feld ist offener Vorschlag oder das a-Maß kommt aus der
    Regel. Solche Nahtgruppen folgen geänderten Stammdaten selbst (A3), geprüfte nur per Knopf."""
    return any(naht_status(nt, feld) == VORSCHLAG for feld in NAHT_FELDER) or bool(baugruppe.regel_offen(nt))


def laengen_aus(bg, positionen, k):
    """Länge je Naht aus dem gewählten Einzelteil nachführen (Spalte 'Länge aus'): nur Nahtgruppen, deren Länge noch
    die zuletzt gerechnete ist (von Hand geändert = bleibt). Ergebnis: Anzahl geänderter Nahtgruppen."""
    teile = {positionen[i].get("id"): positionen[i] for i in baugruppe.teile(positionen, bg["id"])}
    n = 0
    for nt in bg["naehte"]:
        art = nt.get("laenge_aus")
        if art not in bg_mengen.LAENGE_AUS or nt.get("laenge_teil") not in teile:
            continue
        if _zahl(nt.get("laenge_auto")) and nt.get("laenge") != nt["laenge_auto"]:
            continue
        wert, text = bg_mengen.naht_laenge_aus(art, teile[nt["laenge_teil"]], k)
        if wert is None:
            continue
        if nt.get("laenge") != wert:
            nt["laenge"] = wert
            n += 1
        nt["laenge_auto"], nt["laenge_text"] = wert, text
    return n


def kennwerte_nachfuehren(bg, tabellen):
    """Geänderte Kennwerte der Stammdaten (A3): ungeprüfte Nahtgruppen (naht_offen) bekommen den neuen Stand,
    geprüfte bleiben und werden gezählt. Ergebnis: (übernommen, geprüft mit altem Stand)."""
    neu = alt = 0
    for nt in bg["naehte"]:
        if not baugruppe.stand_veraltet(nt, tabellen):
            continue
        if naht_offen(nt):
            nt["stand"] = baugruppe.naht_stand(nt, tabellen)
            neu += 1
        else:
            alt += 1
    return neu, alt


def nachfuehren(p, positionen, tabellen, einstellungen=None, k=None):
    """Baugruppe ohne offenen Editor aktuell halten (A1, A3): Nahtlängen 'Länge aus Teil', alle Vorschläge der
    Vorkalkulation (komplett) und der gemerkte Stand ungeprüfter Nahtgruppen. Werte von Hand und bestätigte
    bleiben. Ergebnis wie vorkalkulieren, zusätzlich laengen, kennwerte_neu, kennwerte_alt und geaendert (True, wenn
    die Baugruppe danach anders ist als vorher)."""
    bg = baugruppe.lesen(p.get("baugruppe"))
    if bg is None:
        return dict(bg=None, aenderungen=[], hinweise=[], hilfen={}, richtwert=False, geaendert=False,
                    laengen=0, kennwerte_neu=0, kennwerte_alt=0)
    vorher = baugruppe.speichern(bg)
    schluessel = {nt.get("id"): tuple(nt.get(f) for f in NAHT_SCHLUESSEL) for nt in bg["naehte"]}
    n_laengen = laengen_aus(bg, positionen, k)
    r = komplett(dict(p, baugruppe=baugruppe.speichern(bg)), positionen, tabellen, einstellungen, k)
    bg = r["bg"]
    for nt in bg["naehte"]:                 # Schlüsselwert geändert (Lage, Zugang, Werkstoff …): neuer Stand
        if "stand" in nt and nt.get("id") in schluessel \
                and schluessel[nt["id"]] != tuple(nt.get(f) for f in NAHT_SCHLUESSEL):
            nt["stand"] = baugruppe.naht_stand(nt, tabellen)
    neu, alt = kennwerte_nachfuehren(bg, tabellen)
    if n_laengen:
        r["aenderungen"].insert(0, f"{n_laengen} Nahtlänge(n) aus den Teilen")
    if neu:
        r["aenderungen"].append(f"Kennwerte aus den Stammdaten: {neu} Nahtgruppe(n)")
    r.update(laengen=n_laengen, kennwerte_neu=neu, kennwerte_alt=alt, geaendert=baugruppe.speichern(bg) != vorher)
    return r


def bestaetigen(bg):
    """Alle offenen Vorschläge der Baugruppe als bestätigt merken (Werte bleiben). Ergebnis: Anzahl."""
    n = 0
    if wenden_status(bg) == VORSCHLAG:
        bg["vk"]["wenden"]["status"] = BESTAETIGT
        n += 1
    for nt in bg["naehte"]:
        for feld in NAHT_FELDER:
            if naht_status(nt, feld) == VORSCHLAG:
                nt["vk"][feld]["status"] = BESTAETIGT
                n += 1
    for ag in bg["arbeitsgaenge"]:
        if ag_status(ag) == VORSCHLAG:
            ag["vk"]["status"] = BESTAETIGT
            n += 1
    return n


def offen(bg):
    """Anzahl offener Vorschläge (Nahtgruppen-Felder und Arbeitsgänge) einer Baugruppe."""
    if not bg:
        return 0
    return (sum(1 for nt in bg["naehte"] for feld in NAHT_FELDER if naht_status(nt, feld) == VORSCHLAG)
            + sum(1 for ag in bg["arbeitsgaenge"] if ag_status(ag) == VORSCHLAG)
            + (wenden_status(bg) == VORSCHLAG))


__all__ = ["vorkalkulieren", "bestaetigen", "offen", "richtwerte", "Regeln", "NACHARBEIT_STUFEN", "nachfuehren",
           "teile_kennung"]
