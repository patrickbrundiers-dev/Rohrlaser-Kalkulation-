"""Zusatzarbeiten genauer rechnen (Roadmap Kalkulation Phase 2, Paket 2c; Freigabe Patrick 13.11.2026 „Ganze Phase 2
nach Empfehlung“). Alle Felder sind in den Stammdaten der Zusatzarbeiten optional; leer = wie bisher. Ohne Qt.

CALC-006 Werkzeugkosten je Einheit (Gewindebohrer, Senker, Reibahle …): eigener Bestandteil des Preises je Einheit
         (rechnen.zusatz_preis), getrennt von Zeit und Material.
CALC-007 Lernkurve „ab Stück = Faktor; …“, z. B. „11 = 0,9; 51 = 0,8“: der Betrag je Teil sinkt mit der Stückzahl der
         Position (wirkt damit auch in den Staffeln). Nicht für Gewinde, Senken, Flowdrill und Bohren (nur € je Stück).
CALC-008 Preisstaffel „ab Menge = Preis; …“ nach der Menge der Zusatzarbeit im ganzen Angebot (Charge beim
         Fremdleister: kg, m², m oder Stück aller Positionen zusammen); ein Preis von Hand oder aus einer Regel geht vor.
CALC-016 Fremdleistung: Fracht hin und zurück je Angebot (einmal, auf die Teile umgelegt) und zusätzliche Lieferzeit
         in Arbeitstagen (Hinweis im Angebots-Check).
CALC-019 Sperrgut: ab Teillänge bzw. Teilgewicht ein Zuschlag in % auf die Zusatzarbeit (Ofen-/Kabinenmaß).
CALC-024 Folge- und Hinweisregeln: „Schlägt zusätzlich vor“ (Namen, ; getrennt) erscheint gelb wie ein Vorschlag
         der Erkennung; „Hinweis zusammen mit“ („Name = Text; …“) nennt der Angebots-Check, wenn beide an einer
         Position stehen (z. B. Verzinken + Pulvern = Duplex).

Zusatzarbeiten je Staffel (Patrick 16.12.2026, Plan „Zusatzarbeiten je Staffel“, alle Empfehlungen): drei Wege, einen
Preis zu setzen, der sich mit der Menge ändert. Alle sind optional, ohne Eintrag bleibt jede Zahl bitgleich.
- Preis je Stufe: Werte {Zusatzarbeit: {preis, kosten, fix, mindest, pos: {Pos.-Nr.: {...}}}} im Kopf
  (Schlüssel ZUSATZ_PREISE in angebote.zusatz bzw. staffel_stufen.kopf); geht allen anderen Preisen vor.
- Preisstaffel am Eintrag (Feld preis_staffel der Zusatzarbeit an der Position, „ab Menge = Preis; …“): Menge der
  Zusatzarbeit in ihrer Abrechnungseinheit über alle Positionen des Laufs (Stück, kg, m², m), wie CALC-008.
- Fixanteil je Auftrag (Feld fix am Eintrag bzw. je Stufe): einmal je Zusatzarbeit und Lauf, auf deren Teile umgelegt.
Preis je Stufe und Staffel am Eintrag gelten schon für die Menge: die Lernkurve entfällt; Sperrgut, Mindestbeträge,
Rüstzeit und Fracht bleiben. Gewinde, Senken, Flowdrill, Bohren, Reiben: nur ein anderer €/Stück, kein Fixanteil, kein
Mindestbetrag.
Gewinde je Stufe (Paket H, 24.12.2026): Gewinde sind keine Zusatzarbeit (eigene Liste je Position, gewinde.py); ihr
Preis je Stück kann je Stufe abweichen: {Gewindegröße: {preis, pos: {Pos.-Nr.: {preis}}}} unter GEWINDE_PREISE im Kopf,
geht dem Preis der Position (Bohrungen prüfen, Gewindeliste) und dem der Einstellungen vor (rechnen.gewinde_preise_position)."""
import json
import re
from .zahlen import float_oder_0 as _n  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion

EPS = 1e-9


def _leer(v):
    return v is None or v == ""


def ab_tabelle(text):
    """„ab = Wert; …“ -> [(ab, Wert)] aufsteigend; unlesbare Teile entfallen."""
    out = []
    for teil in re.split(r"[;\n]+", str(text or "")):
        m = re.match(r"\s*(?:ab\s*)?([0-9]+(?:[.,][0-9]+)?)\s*(?:=|:|->)\s*([0-9]+(?:[.,][0-9]+)?)\s*$", teil,
                     re.IGNORECASE)
        if m:
            out.append((float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))))
    return sorted(out)


def ab_wert(text, x):
    """Wert der Zeile mit dem größten ab <= x oder None (unter der ersten Zeile bzw. ohne Tabelle)."""
    w = None
    for ab, wert in ab_tabelle(text):
        if x + EPS >= ab:
            w = wert
    return w


# ---------------------------------------------------------------- CALC-007 Lernkurve
def lernfaktor(kz, stueck):
    """Faktor der Lernkurve für die Stückzahl (1.0 ohne Tabelle oder unter der ersten Zeile)."""
    f = ab_wert((kz or {}).get("lernkurve"), _n(stueck))
    return f if f is not None and f > 0 else 1.0


# ---------------------------------------------------------------- CALC-019 Sperrgut
def sperr_faktor(kz, laenge_mm, gewicht_kg):
    """1 + Zuschlag/100, wenn das Teil die Länge [m] bzw. das Gewicht [kg] der Zusatzarbeit erreicht, sonst 1."""
    z = _n((kz or {}).get("sperr_zuschlag"))
    if z <= 0:
        return 1.0
    ab_m, ab_kg = _n((kz or {}).get("sperr_ab_m")), _n((kz or {}).get("sperr_ab_kg"))
    lang = ab_m > 0 and _n(laenge_mm) >= ab_m * 1000 - EPS
    schwer = ab_kg > 0 and gewicht_kg is not None and _n(gewicht_kg) >= ab_kg - EPS
    return 1.0 + z / 100 if lang or schwer else 1.0


# ---------------------------------------------------------------- CALC-008 Preisstaffel im Angebot
def staffeln_anwenden(zus, positionen, aktiv):
    """Preise der Einträge mit Staffel nach der Menge im ganzen Angebot (rechnen._zusatz_umlegen vor dem
    Mindestbetrag): Menge je Teil × Stückzahl aller Positionen; betrag neu = Menge × Staffelpreis (× Lern- und
    Sperrgut-Faktor, mindestens Mindestbetrag je Teil)."""
    summe = {}
    for i in aktiv:
        c = _n(positionen[i].get("stueck"))
        for e in zus[i]:
            if e.get("staffel"):
                summe[e["name"]] = summe.get(e["name"], 0.0) + _n(e.get("menge")) * c
    for i in aktiv:
        for e in zus[i]:
            if not e.get("staffel"):
                continue
            p = ab_wert(e["staffel"], summe.get(e["name"], 0.0))
            if p is None:
                continue
            e["preis"], e["staffel_menge"] = p, summe.get(e["name"], 0.0)
            wert = _n(e.get("menge")) * p * _n(e.get("faktor_mehr") or 1.0)
            if e.get("mindest_teil"):
                wert = max(wert, e["mindest_teil"])
            e["betrag"] = wert
    return zus


# ---------------------------------------------------------------- CALC-016 Fracht der Fremdleistung
def fracht_umlegen(zus, positionen, aktiv):
    """Fracht hin und zurück einmal je Zusatzarbeit und Angebot (höchster Betrag), auf alle Teile mit dieser
    Zusatzarbeit umgelegt: e['fracht_teil'] kommt zu e['teil']."""
    fr, teile = {}, {}
    for i in aktiv:
        c = _n(positionen[i].get("stueck"))
        for e in zus[i]:
            if e.get("fracht") and c:
                fr[e["name"]] = max(fr.get(e["name"], 0.0), e["fracht"])
                teile[e["name"]] = teile.get(e["name"], 0.0) + c
    for i in aktiv:
        c = _n(positionen[i].get("stueck"))
        for e in zus[i]:
            e["fracht_teil"] = fr[e["name"]] / teile[e["name"]] if e.get("fracht") and c and teile.get(e["name"]) \
                else 0.0
            e["teil"] = _n(e.get("teil")) + e["fracht_teil"]
    return zus


def lieferzeit_tage(positionen, tabellen):
    """Größte zusätzliche Lieferzeit [Arbeitstage] der Fremdleistungen im Angebot und deren Name: (Tage, Name)."""
    from .rechnen import zusatz_liste
    katalog = {z.get("name"): z for z in (tabellen or {}).get("zusatzarbeiten") or ()}
    beste = (0, None)
    for p in positionen or ():
        if not _n(p.get("stueck")):
            continue
        for e in zusatz_liste(p):
            st = e.get("stand") if isinstance(e.get("stand"), dict) else None
            kz = katalog.get(e["name"]) or {}
            t = int(_n((st or {}).get("tage_fremd", kz.get("tage_fremd"))))
            if t > beste[0]:
                beste = (t, e["name"])
    return beste


# ---------------------------------------------------------------- CALC-024 Folge- und Hinweisregeln
def namen(text):
    return [x.strip() for x in str(text or "").split(";") if x.strip()]


def folge_vorschlaege(p, tabellen):
    """Namen der Zusatzarbeiten, die eine Zusatzarbeit der Position zusätzlich vorschlägt und die die Position noch
    nicht hat (und nicht abgelehnt sind)."""
    from .rechnen import zusatz_liste
    from .zusatz_regeln import abgelehnt
    katalog = {z.get("name"): z for z in (tabellen or {}).get("zusatzarbeiten") or ()}
    vorhanden = {e["name"] for e in zusatz_liste(p)}
    weg = set(abgelehnt(p) or ())
    out = []
    for n in sorted(vorhanden):
        for f in namen((katalog.get(n) or {}).get("folge")):
            if f in katalog and f not in vorhanden and f not in weg and f not in out \
                    and (katalog[f].get("aktiv") or "ja") != "nein":
                out.append(f)
    return out


def hinweise(p, tabellen):
    """[(Zusatzarbeit, andere, Text)] für Paare an der Position, die „Hinweis zusammen mit“ nennt."""
    from .rechnen import zusatz_liste
    katalog = {z.get("name"): z for z in (tabellen or {}).get("zusatzarbeiten") or ()}
    vorhanden = {e["name"] for e in zusatz_liste(p)}
    out = []
    for n in sorted(vorhanden):
        for teil in re.split(r"[;\n]+", str((katalog.get(n) or {}).get("hinweis_mit") or "")):
            name, _, text = teil.partition("=")
            name = name.strip()
            if name and name in vorhanden and name != n:
                out.append((n, name, text.strip() or f"{n} und {name} zusammen"))
    return out


# ---------------------------------------------------------------- Zusatzarbeiten je Staffel (16.12.2026)
ZUSATZ_PREISE = "zusatz_preise"
# Werte je Zusatzarbeit (je Stufe bzw. Ausnahme je Position); nur_stueck-Arbeiten nehmen nur preis
WERTE = ("preis", "kosten", "fix", "mindest")
QUELLE_STUFE, QUELLE_STAFFEL = "Preis der Stufe", "Preisstaffel am Eintrag"


def zahl(w):
    """Zahl (int/float, nicht bool, nicht NaN, nicht negativ) oder None."""
    if isinstance(w, bool) or not isinstance(w, (int, float)) or w != w or w < 0:
        return None
    return float(w)


def pos_text(v):
    """Pos.-Nr. als Text wie im Schlüssel der Staffeln: 10 / 10.0 / "10" -> "10"."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def preise_lesen(roh):
    """Werte je Zusatzarbeit aus JSON/dict bereinigt: {Name: {preis, kosten, fix, mindest, pos: {Pos.: {…}}}};
    nur gültige Zahlen, leere Einträge entfallen."""
    if isinstance(roh, str):
        try:
            roh = json.loads(roh) if roh.strip() else {}
        except ValueError:
            return {}
    if not isinstance(roh, dict):
        return {}
    out = {}
    for name, w in roh.items():
        if not isinstance(w, dict) or not str(name or "").strip():
            continue
        e = {n: zahl(w.get(n)) for n in WERTE if zahl(w.get(n)) is not None}
        pos = {}
        for pn, pw in (w.get("pos") or {}).items() if isinstance(w.get("pos"), dict) else ():
            pe = {n: zahl(pw.get(n)) for n in WERTE if isinstance(pw, dict) and zahl(pw.get(n)) is not None}
            if pe:
                pos[pos_text(pn)] = pe
        if pos:
            e["pos"] = pos
        if e:
            out[str(name)] = e
    return out


def preise_im_kopf(kopf):
    """Preise je Stufe, die im Kopf des Laufs stehen (angebote.zusatz bzw. Kopf der Stufe), oder {}. Schnell ohne
    Schlüssel (kein JSON-Lesen, wenn der Text den Schlüssel nicht enthält)."""
    z = (kopf or {}).get("zusatz")
    if not z:
        return {}
    if isinstance(z, str):
        if ZUSATZ_PREISE not in z:
            return {}
        try:
            z = json.loads(z)
        except ValueError:
            return {}
    return preise_lesen(z.get(ZUSATZ_PREISE)) if isinstance(z, dict) else {}


GEWINDE_PREISE = "gewinde_preise"
GEWINDE_TITEL = "Gewinde "          # Anzeige der Gewinde in den Tabellen je Stufe („Gewinde M8“)


def gewinde_preise_lesen(roh):
    """Preise der Gewinde je Stufe bereinigt: {Größe: {preis, pos: {Pos.: {preis}}}} (nur € je Stück)."""
    out = {}
    for g, w in preise_lesen(roh).items():
        e = {"preis": w["preis"]} if "preis" in w else {}
        pos = {pn: {"preis": pw["preis"]} for pn, pw in (w.get("pos") or {}).items() if "preis" in pw}
        if pos:
            e["pos"] = pos
        if e:
            out[g] = e
    return out


def gewinde_preise_im_kopf(kopf):
    """Preise der Gewinde je Stufe im Kopf des Laufs (angebote.zusatz bzw. Kopf der Stufe) oder {}; ohne Schlüssel
    kein JSON-Lesen (bitgleich und schnell)."""
    z = (kopf or {}).get("zusatz")
    if not z:
        return {}
    if isinstance(z, str):
        if GEWINDE_PREISE not in z:
            return {}
        try:
            z = json.loads(z)
        except ValueError:
            return {}
    return gewinde_preise_lesen(z.get(GEWINDE_PREISE)) if isinstance(z, dict) else {}


def preis_fuer(preise, name, pos):
    """Werte für eine Zusatzarbeit an einer Position: die der Zusatzarbeit, darüber die Ausnahme der Position."""
    w = preise.get(name) if preise else None
    if not w:
        return {}
    out = {n: v for n, v in w.items() if n != "pos"}
    out.update((w.get("pos") or {}).get(pos_text(pos)) or {})
    return out


def eintrag_staffeln_anwenden(zus, positionen, aktiv):
    """Preisstaffel am Eintrag (rechnen._zusatz_umlegen, vor dem Mindestbetrag): Menge der Zusatzarbeit in ihrer
    Abrechnungseinheit über alle Positionen des Laufs (gleicher Name und gleiche Abrechnung); Preis = Zeile mit dem
    größten ab <= Menge. Unter der ersten Zeile gilt der Preis ohne Staffel. betrag neu = Menge × Staffelpreis ×
    Sperrgut-Faktor (ohne Lernkurve), mindestens Mindestbetrag je Teil; Zeit eigener Arbeiten ohne Zeitaufwand folgt
    dem Preis (Preis ÷ Stundensatz)."""
    if not any(e.get("preis_staffel") for i in aktiv for e in zus[i]):
        return zus
    summe = {}
    for i in aktiv:
        c = _n(positionen[i].get("stueck"))
        for e in zus[i]:
            schl = (e["name"], e.get("art"))
            summe[schl] = summe.get(schl, 0.0) + _n(e.get("menge")) * c
    for i in aktiv:
        for e in zus[i]:
            if not e.get("preis_staffel"):
                continue
            m = summe.get((e["name"], e.get("art")), 0.0)
            p = ab_wert(e["preis_staffel"], m)
            if p is None:
                continue
            e["preis"], e["staffel_menge"], e["quelle_preis"] = p, m, QUELLE_STAFFEL
            wert = _n(e.get("menge")) * p * _n(e.get("faktor_sperr") or 1.0)
            if e.get("mindest_teil"):
                wert = max(wert, e["mindest_teil"])
            e["betrag"] = wert
            if e.get("arbeit_satz"):         # Zeit aus dem Preis (Einstellung zusatz_stundensatz)
                basis = _n(e.get("menge")) * _n(e.get("kosten_einheit")) if e.get("vk") else wert
                e["arbeit_s"] = basis / e["arbeit_satz"] * 3600
    return zus


def fix_umlegen(zus, positionen, aktiv):
    """Fixanteil je Auftrag einmal je Zusatzarbeit und Lauf (höchster Betrag), auf alle Teile mit dieser Zusatzarbeit
    umgelegt: e['fix_teil'] kommt zu e['teil']. Ohne Fixanteil im Lauf bleibt alles unverändert."""
    if not any(e.get("fix") for i in aktiv for e in zus[i]):
        return zus
    fx, teile = {}, {}
    for i in aktiv:
        c = _n(positionen[i].get("stueck"))
        for e in zus[i]:
            if c:
                teile[e["name"]] = teile.get(e["name"], 0.0) + c
                if e.get("fix"):
                    fx[e["name"]] = max(fx.get(e["name"], 0.0), e["fix"])
    for i in aktiv:
        c = _n(positionen[i].get("stueck"))
        for e in zus[i]:
            if e["name"] in fx:
                e["fix_teil"] = fx[e["name"]] / teile[e["name"]] if c and teile.get(e["name"]) else 0.0
                e["teil"] = _n(e.get("teil")) + e["fix_teil"]
    return zus
