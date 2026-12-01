"""Automatische Werte für jeden Arbeitsgang einer Schweißbaugruppe, von Hand überschreibbar (Patrick 01.12.2026:
„für jeden Punkt eine automatische Berechnung und die Option, Wert oder Zeit manuell zu überschreiben, wenn z. B.
Angebote dazu vorliegen“).

Regel: Ein Arbeitsgang rechnet automatisch, solange keines der Felder AUTO_FELDER (Zeit je Einheit, Rüstzeit, Kosten je
Einheit, Einmalbetrag) eingetragen ist. Sobald eines eingetragen ist, gilt der Wert von Hand (z. B. aus einem
Lieferantenangebot, Herkunft im Preisstand); der automatische Wert wird trotzdem gerechnet und daneben gezeigt.
„Auf automatisch“ leert die AUTO_FELDER wieder. Arbeitsgänge der Vorkalkulation (Rüsten, Positionieren, Wenden,
Verputzen, Beizen, Richten, Prüfen, Fase, Vorwärmen, ZfP) haben ihre eigene Automatik (vorkalk.py) und bleiben so.

Rechenweg je Art (alle Werte aus den Regeln der Schweiß-Vorkalkulation, Tabelle schweiss_regeln, änderbar; fehlt eine
Zeile, gilt der Richtwert aus AUTO_RICHTWERTE und das Ergebnis ist „Richtwert“; Preise ohne Wert werden nie erfunden):
- Bohren, Gewinde, Senken, Flowdrill: Anzahl (Menge) × Preis je Stück der passenden Zusatzarbeit aus den Stammdaten
  (Regel Patrick: diese Arbeiten nur in €/Stück).
- Fräsen: Planfräsen der Fläche [cm²] × Abtrag [mm] mit den Schnittwerten der Dreh-/Frästeil-Schätzung
  (Werkstoffgruppe aus dem Werkstoff der Baugruppe): Zeitspanvolumen Q = 0,7·D·ap·fz·6·n·Nutzungsgrad, Zeit = V ÷ Q;
  Rüsten und Stundensatz Fräsen aus deren Einstellungen. Ohne Fläche: wie Bohren über eine Zusatzarbeit.
- Oberfläche (Pulverbeschichten, KTL, Nasslack, Strahlen, Eloxieren je m², Feuerverzinken je kg): Preis je Einheit aus
  den Regeln × Fläche bzw. Gewicht der Baugruppe, Mindestbetrag und Transport je Los aus den Regeln, Fremdleistung.
- Montage: Zeit je Teil × Teile; Verpacken: Zeit je Baugruppe + Zeit je kg × Gewicht.
- Schleifen/Verputzen, Beizen, Prüfen (eigene Arbeitsgänge, wenn die Vorkalkulation sie nicht schon anlegt): wie die
  Vorkalkulation aus den Nahtgruppen.
"""
import re

from . import baugruppe, bg_prozess

AUTO_FELDER = ("zeit_min", "ruest_min", "kosten_einheit", "einmal_eur")
ZUSATZ, FRAESEN, OBERFLAECHE, MONTAGE, VERPACKEN, VERPUTZEN, BEIZEN, PRUEFEN = (
    "zusatz", "fraesen", "oberflaeche", "montage", "verpacken", "verputzen", "beizen", "pruefen")
# Oberflächenverfahren: (Wortteil im Namen, Regel-Ausprägung, Bezug)
OB_VERFAHREN = (("pulver", "Pulverbeschichten €/m²", "Oberfläche"), ("ktl", "KTL €/m²", "Oberfläche"),
                ("tauchlack", "KTL €/m²", "Oberfläche"), ("lack", "Nasslackieren €/m²", "Oberfläche"),
                ("verzink", "Feuerverzinken €/kg", "Gewicht"), ("strahl", "Strahlen €/m²", "Oberfläche"),
                ("eloxi", "Eloxieren €/m²", "Oberfläche"))
REGEL_OB = "Oberfläche"
REGEL_ABSCHLUSS = "Abschluss"
# Richtwerte (Zeiten der Werkstatt, bitte anpassen); Preise der Oberfläche bewusst ohne Wert (keine erfundenen
# Marktpreise): Art, Ausprägung, bis, Wert, Einheit
AUTO_RICHTWERTE = (
    (REGEL_ABSCHLUSS, "Montage je Teil", None, 2.0, "min je Teil"),
    (REGEL_ABSCHLUSS, "Verpacken je Baugruppe", None, 5.0, "min je Baugruppe"),
    (REGEL_ABSCHLUSS, "Verpacken je kg", None, 0.05, "min je kg"),
    (REGEL_OB, "Pulverbeschichten €/m²", None, None, "€ je m²"),
    (REGEL_OB, "KTL €/m²", None, None, "€ je m²"),
    (REGEL_OB, "Nasslackieren €/m²", None, None, "€ je m²"),
    (REGEL_OB, "Strahlen €/m²", None, None, "€ je m²"),
    (REGEL_OB, "Eloxieren €/m²", None, None, "€ je m²"),
    (REGEL_OB, "Feuerverzinken €/kg", None, None, "€ je kg"),
    (REGEL_OB, "Mindestbetrag je Los", None, None, "€ je Los"),
    (REGEL_OB, "Transport je Los", None, None, "€ je Los"),
)
_ZUSATZ_WORTE = ("bohr", "gewinde", "senk", "flowdrill", "fließloch", "fliessloch", "reib")


def _text(w, st=2):
    return baugruppe._text(round(w, st)) if isinstance(w, (int, float)) else str(w or "")


def von_hand(ag):
    """True, wenn der Arbeitsgang eigene Werte hat (Zeit, Rüstzeit, Kosten je Einheit oder Einmalbetrag)."""
    return any(baugruppe._zahl((ag or {}).get(f)) for f in AUTO_FELDER)


def vorkalk_art(ag):
    return ((ag or {}).get("vk") or {}).get("art")


def art(ag, bg=None):
    """Automatik-Art des Arbeitsgangs oder None (keine Automatik: Vorrichtung, Vorkalkulation, unbekannt)."""
    if vorkalk_art(ag):
        return None
    name = str(ag.get("name") or "").lower()
    if "vorricht" in name or "lehre" in name or "programm" in name:
        return None
    g = bg_prozess.gruppe(ag)
    if g in (bg_prozess.OBERFLAECHE, bg_prozess.OB_VOR) and any(w in name for w, _, _ in OB_VERFAHREN):
        return OBERFLAECHE
    if g == bg_prozess.MECHANIK:
        if re.search(r"fräs|fraes", name) and not any(w in name for w in _ZUSATZ_WORTE):
            return FRAESEN
        return ZUSATZ
    if "montag" in name:
        return MONTAGE
    if "verpack" in name:
        return VERPACKEN
    vk = {(a.get("vk") or {}).get("art") for a in (bg or {}).get("arbeitsgaenge") or ()}
    if g == bg_prozess.NACHARBEIT:
        if "beiz" in name and "beizen" not in vk:
            return BEIZEN
        if re.search(r"schleif|verputz|spritzer", name) and "verputzen" not in vk:
            return VERPUTZEN
    if g == bg_prozess.PRUEFUNG and re.search(r"prüf|pruef|sicht", name) and "pruefen" not in vk:
        return PRUEFEN
    return None


class _Regeln:
    """Regelwerte mit Rückfall auf AUTO_RICHTWERTE; richtwert = ein benutzter Wert ist Richtwert."""

    def __init__(self, tabellen):
        from . import vorkalk
        self.r = vorkalk.Regeln(tabellen)
        self.richtwert = False

    def wert(self, art_, auspraegung):
        w = self.r.wert(art_, auspraegung)
        if w is not None:
            self.richtwert |= self.r.richtwert
            return w
        z = next((z for z in AUTO_RICHTWERTE if z[0] == art_ and z[1] == auspraegung), None)
        if z and z[3] is not None:
            self.richtwert = True
            return z[3]
        return None


def zusatz_finden(ag, tabellen):
    """(Zusatzarbeit, Grund) für einen Arbeitsgang: Feld 'zusatz' (Name) oder eindeutige Zusatzarbeit, deren Name im
    Namen des Arbeitsgangs steht bzw. umgekehrt; nur aktive mit Preis je Stück."""
    liste = [z for z in (tabellen or {}).get("zusatzarbeiten") or ()
             if z.get("name") and z.get("aktiv", "ja") != "nein" and z.get("art") not in ("€/h", "s/Stück")]
    wahl = str(ag.get("zusatz") or "").strip().lower()
    if wahl:
        z = next((z for z in liste if str(z["name"]).strip().lower() == wahl), None)
        return (z, None) if z else (None, f"Zusatzarbeit „{ag['zusatz']}“ fehlt in den Stammdaten")
    name = str(ag.get("name") or "").strip().lower()
    gleich = [z for z in liste if str(z["name"]).strip().lower() == name]
    if gleich:
        return gleich[0], None
    pass_ = [z for z in liste if str(z["name"]).strip().lower() in name or name in str(z["name"]).strip().lower()]
    if len(pass_) == 1:
        return pass_[0], None
    if pass_:
        return None, "mehrere Zusatzarbeiten passen (" + ", ".join(z["name"] for z in pass_[:4]) + "), bitte wählen"
    return None, "keine passende Zusatzarbeit (Feld Zusatzarbeit wählen oder in den Stammdaten anlegen)"


def _einst(tabellen):
    from . import drehfraes_preis
    e = dict(drehfraes_preis.EINSTELLUNGEN)
    e.update({k: v for k, v in ((tabellen or {}).get("einstellungen") or {}).items()
              if k in drehfraes_preis.EINSTELLUNGEN and v not in (None, "")})
    return e


def fraesen(ag, bg, tabellen):
    """(zeit_min, ruest_min, satz, Text) oder (None, …, Grund) für Planfräsen einer Fläche."""
    from . import drehfraes_preis as dp
    flaeche = baugruppe._n(ag.get("flaeche_cm2"))
    if flaeche <= 0:
        return None
    e = _einst(tabellen)
    abtrag = baugruppe._n(ag.get("abtrag_mm")) if baugruppe._zahl(ag.get("abtrag_mm")) else baugruppe._n(
        e["df_aufmass_fraes"])
    sw = dp.gruppe(((bg or {}).get("stamm") or {}).get("werkstoff"), dp.schnittwerte(e.get("df_schnittwerte")))
    d = 3 * baugruppe._n(e["df_fraeser"])
    n = sw["fraes_vc"] * 1000 / (3.141592653589793 * d)
    q = 0.7 * d * min(3.0, abtrag + 0.5) * sw["fraes_fz"] * 6 * n * baugruppe._n(e["df_nutzung"]) / 1000
    v = flaeche * abtrag / 10                                  # cm² × mm ÷ 10 = cm³
    t = max(v / q if q > 0 else 0.0, baugruppe._n(e["df_mindestzeit"]))
    text = (f"Planfräsen {_text(flaeche)} cm² × {_text(abtrag)} mm = {_text(v)} cm³ ÷ {_text(q)} cm³/min "
            f"({sw['gruppe']}, Planfräser Ø{_text(d, 0)}) = {_text(t)} min, Rüsten {_text(e['df_ruesten_fraesen'])} min")
    return t, baugruppe._n(e["df_ruesten_fraesen"]), baugruppe._n(e["df_stundensatz_fraesen"]), text


def berechnen(ag, bg, tabellen, saetze=None, mengen=None):
    """Automatischer Vorschlag für einen Arbeitsgang: dict(art, werte {Feld: Wert}, text, richtwert, fehlt) oder None,
    wenn es für diesen Arbeitsgang keine Automatik gibt. werte sind die Felder, die der Arbeitsgang ohne eigene Werte
    bekommt; fehlt = Grund, warum nichts gerechnet werden kann (dann werte leer)."""
    a = art(ag, bg)
    if a is None:
        return None
    rg = _Regeln(tabellen)
    m = (mengen or {}).get(ag.get("knoten") or "") if mengen is not None else None
    out = dict(art=a, werte={}, text="", richtwert=False, fehlt=None)
    if a == FRAESEN:
        f = fraesen(ag, bg, tabellen)
        if f is not None:
            t, ruest, satz, text = f
            out["werte"] = dict(zeit_min=round(t, 4), ruest_min=ruest)
            if not ag.get("satz_id") and not baugruppe._zahl(ag.get("satz")):
                out["werte"]["satz"] = satz
            out.update(text=text, richtwert=True)
            return out
        a = ZUSATZ
    if a == ZUSATZ:
        z, grund = zusatz_finden(ag, tabellen)
        if z is None:
            out["fehlt"] = grund
            return out
        from . import rechnen
        p = rechnen.zusatz_preis(z, saetze)["preis"]
        if not p:
            out["fehlt"] = f"Zusatzarbeit „{z['name']}“ hat keinen Preis"
            return out
        out["werte"] = dict(kosten_einheit=p)
        if z.get("fremd") in (True, "ja") and not ag.get("fremd"):
            out["werte"]["fremd"] = True
        out["text"] = f"Zusatzarbeit „{z['name']}“: {_text(p)} € je Stück × Anzahl"
        return out
    if a == OBERFLAECHE:
        name = str(ag.get("name") or "").lower()
        _, regel, bezug = next(v for v in OB_VERFAHREN if v[0] in name)
        p = rg.wert(REGEL_OB, regel)
        if p is None:
            out["fehlt"] = (f"Preis {regel} fehlt: in den Regeln der Schweiß-Vorkalkulation (Art Oberfläche) "
                            "eintragen oder Preis aus dem Angebot von Hand")
            return out
        out["werte"] = dict(kosten_einheit=p, bezug=bezug, fremd=True)
        for feld, aus in (("mindestbetrag", "Mindestbetrag je Los"), ("transport_eur", "Transport je Los")):
            w = rg.wert(REGEL_OB, aus)
            if w and not baugruppe._zahl(ag.get(feld)):
                out["werte"][feld] = w
        out.update(text=f"{regel.replace(' €/', ' ')}: {_text(p)} € je {'m²' if bezug == 'Oberfläche' else 'kg'} "
                        f"× {'Fläche' if bezug == 'Oberfläche' else 'Gewicht'} der Baugruppe", richtwert=rg.richtwert)
        return out
    if a in (MONTAGE, VERPACKEN):
        if m is None:
            out["fehlt"] = "Teile bzw. Gewicht der Baugruppe unbekannt"
            return out
        if a == MONTAGE:
            je = rg.wert(REGEL_ABSCHLUSS, "Montage je Teil")
            n = baugruppe._n(m.get("teile"))
            if je is None or not n:
                out["fehlt"] = "Regel Montage je Teil fehlt" if je is None else "keine Teile"
                return out
            t, text = je * n, f"{_text(n, 0)} Teile × {_text(je)} min = {_text(je * n)} min"
        else:
            je_bg, je_kg = rg.wert(REGEL_ABSCHLUSS, "Verpacken je Baugruppe"), rg.wert(REGEL_ABSCHLUSS,
                                                                                         "Verpacken je kg")
            if je_bg is None and je_kg is None:
                out["fehlt"] = "Regel Verpacken fehlt"
                return out
            kg = baugruppe._n(m.get("gewicht"))
            t = baugruppe._n(je_bg) + baugruppe._n(je_kg) * kg
            text = f"{_text(baugruppe._n(je_bg))} min + {_text(kg)} kg × {_text(baugruppe._n(je_kg))} min = {_text(t)} min"
        out["werte"] = dict(zeit_min=round(t, 4), menge=1, bezug=None)
        out.update(text=text, richtwert=rg.richtwert)
        return out
    from . import vorkalk
    vr = vorkalk.Regeln(tabellen)
    t, text = {VERPUTZEN: lambda: vorkalk.verputzen(bg, vr, tabellen), BEIZEN: lambda: vorkalk.beizen(bg, vr),
               PRUEFEN: lambda: vorkalk.pruefen(bg, vr)}[a]()
    if t is None:
        out["fehlt"] = text or "keine Nahtgruppen bzw. Regeln dafür"
        return out
    out["werte"] = dict(zeit_min=round(t, 4), menge=1, bezug=None)
    out.update(text=text, richtwert=vr.richtwert)
    return out


def anwenden(ag, bg, tabellen, saetze=None, mengen=None):
    """(Arbeitsgang zum Rechnen, Info) – ohne eigene Werte mit den automatischen Werten. Info = dict(art, text,
    richtwert, fehlt, hand) oder None ohne Automatik; hand=True: Werte von Hand gehen vor (Automatik nur zur Anzeige)."""
    v = berechnen(ag, bg, tabellen, saetze, mengen)
    if v is None:
        return ag, None
    info = dict(art=v["art"], text=v["text"], richtwert=v["richtwert"], fehlt=v["fehlt"], hand=von_hand(ag),
                werte=v["werte"])
    if info["hand"] or not v["werte"]:
        return ag, info
    neu = dict(ag)
    for f, w in v["werte"].items():
        if w is None:
            neu.pop(f, None)
        else:
            neu[f] = w
    return neu, info


def auf_automatisch(ag):
    """Arbeitsgang ohne die Werte von Hand (AUTO_FELDER und Preisstand): rechnet wieder automatisch."""
    return {k: w for k, w in ag.items() if k not in AUTO_FELDER + ("preis_quelle", "lieferant", "angebot_nr",
                                                                     "preis_datum", "preis_gueltig_bis")}


def herkunft(ag, info):
    """Kurztext für die Tabelle: 'automatisch', 'automatisch (Richtwert)', 'von Hand', 'Angebot Lieferant …' oder ''."""
    if info is None:
        return ""
    if info["hand"]:
        q = str(ag.get("preis_quelle") or "")
        if q:
            return " ".join(x for x in (q, str(ag.get("lieferant") or ""), str(ag.get("angebot_nr") or "")) if x)
        return "von Hand"
    if info["fehlt"]:
        return "automatisch: " + info["fehlt"]
    return "automatisch" + (" (Richtwert)" if info["richtwert"] else "")


def ohne_oberflaeche(bg, tabellen):
    """Baugruppe für eine Variante ohne Oberfläche (Verputzen je Variante): Nahtgruppen, deren Nacharbeitsstufe die
    Vorkalkulation nur wegen der Beschichtung vorgeschlagen hat („Spritzer entfernen“, Grund „Oberfläche …“), brauchen
    sie roh nicht; der Arbeitsgang Verputzen der Vorkalkulation wird dafür neu gerechnet (Wert von Hand bleibt).
    Ergebnis: (Kopie der Baugruppe, Text oder '')."""
    import copy
    from . import vorkalk
    neu = copy.deepcopy(bg)
    n = 0
    for nt in neu["naehte"]:
        vk = (nt.get("vk") or {}).get("nacharbeit") or {}
        if vorkalk.naht_status(nt, "nacharbeit") in (vorkalk.VORSCHLAG, vorkalk.BESTAETIGT) \
                and str(vk.get("text") or "").startswith("Oberfläche "):
            nt["nacharbeit"] = "keine"
            nt["vk"]["nacharbeit"] = dict(vk, wert="keine")
            n += 1
    if not n:
        return bg, ""
    ag = next((a for a in neu["arbeitsgaenge"] if vorkalk_art(a) == vorkalk.VERPUTZEN), None)
    if ag is None or vorkalk.ag_status(ag) == vorkalk.HAND:
        return neu, ""
    t, _ = vorkalk.verputzen(neu, vorkalk.Regeln(tabellen), tabellen)
    alt = baugruppe._n(ag.get("zeit_min"))
    if t is None:
        neu["arbeitsgaenge"].remove(ag)
        t = 0.0
    else:
        ag["zeit_min"] = round(t, 4)
        ag["vk"] = dict(ag["vk"], wert=dict(ag["vk"].get("wert") or {}, zeit_min=ag["zeit_min"]))
    return neu, f"ohne Oberfläche: Spritzer entfernen an {n} Nahtgruppe(n) entfällt, Verputzen {_text(alt)} → {_text(t)} min"
