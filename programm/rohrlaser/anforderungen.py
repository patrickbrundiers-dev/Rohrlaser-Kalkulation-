"""Zusatzarbeiten als Anforderungen lesen (A-2026-006 P3, Patrick 03.12.2026 „Plan freigegeben alle Empfehlungen“).

Bisher lieferte die Erkennung nur „Name + Wort“ (zusatz_erkennung.treffer). Hier wird jede Nennung als Anforderung
gelesen:
  art        forderung | optional („als Option“, „alternativ“, „ggf.“) | verneint („nicht verzinken“, „entfällt“) |
             zustand („bereits verzinkt“) – nur Forderungen und Optionen werden Vorschläge, der Rest bleibt sichtbar
  umfang     Positionen („nur Pos. 2“, „Pos. 1 und 3“), Artikel („nur MG-02“), innen/außen/einseitig/beidseitig
  parameter  RAL-Farbe, Schichtdicke (µm), Gewinde (M8), Anzahl („4x“)
  unbekannt  ein Verfahren steht im Text, der Katalog hat dafür keine Zusatzarbeit („lackiert RAL 9005“ ist kein
             Pulverbeschichten): sichtbar als „unbekannte Anforderung“, nie still einer anderen Zusatzarbeit
             zugeschlagen
Alles bleibt Vorschlag (gelb), gerechnet wird erst nach Übernehmen. Ohne Qt, ohne Datenbank, ohne Netz.
"""
import json
import re

FORDERUNG, OPTIONAL, VERNEINT, ZUSTAND = "forderung", "optional", "verneint", "zustand"
ART_TEXT = {FORDERUNG: "gefordert", OPTIONAL: "optional", VERNEINT: "nicht gefordert", ZUSTAND: "Zustand"}

# Verfahren: an der Wortform erkennbar, unabhängig vom Katalog. Reihenfolge = Vorrang („pulverlackiert“ = Pulvern).
VERFAHREN = (
    ("Pulverbeschichten", r"pulver\w*|eps\b"),
    ("KTL-Beschichten", r"ktl\b|kathodisch\w*\s+tauch\w*|tauchlack\w*"),
    ("Lackieren", r"(?:nass|spritz)?lack(?:ier\w*|e|en)?\b"),
    ("Verzinken", r"(?:feuer|galvanisch\s+|spritz)?verzink\w*|fvz\b|galvanisier\w*|tzn\b"),
    ("Eloxieren", r"eloxi\w*|anodisier\w*"),
    ("Verchromen", r"verchrom\w*"),
    ("Vernickeln", r"vernickel\w*"),
    ("Passivieren", r"passivier\w*"),
    ("Beizen", r"(?:ge)?beiz(?:en|t|te)\b"),
    ("Brünieren", r"brünier\w*|bruenier\w*|schwarzoxid\w*"),
    ("Grundieren", r"grundier\w*|primer\b"),
    ("Strahlen", r"(?:sand|kugel|glasperl)?(?:ge)?strahl(?:en|t|te)\b"),
    ("Polieren", r"polier(?:en|t|te)\b"),
    ("Schleifen", r"geschliffen|schleifen\b"),
    ("Härten", r"gehärtet|härten\b|vergütet|einsatzgehärtet"),
)
_VERFAHREN = [(n, re.compile(r"(?<![a-zäöüß])(?:" + m + ")", re.I)) for n, m in VERFAHREN]

OPTION = re.compile(r"\b(?:optional|als\s+option|option(?:al)?\s*:|alternativ|auf\s+wunsch|ggf\.?|gegebenenfalls|"
                    r"wahlweise|(?:bitte\s+)?(?:auch\s+|zusätzlich\s+|separat\s+)?mit\s+anbieten|"
                    r"(?:zusätzlich|separat|getrennt)\s+anbieten|als\s+alternative)", re.I)
POS = re.compile(r"\bpos(?:ition(?:en)?)?\.?\s*(\d+(?:\s*(?:,|und|u\.|bis|-|–|/)\s*\d+)*)", re.I)
NUR_ARTIKEL = re.compile(r"\bnur\s+(?:für\s+|bei\s+|die\s+|das\s+|den\s+|teil\s+|artikel\s+)?"
                         r"([A-Z0-9][A-Z0-9_.-]*\d[A-Z0-9_.-]*)", re.I)
SEITE = re.compile(r"\b(innen(?:seitig)?|au(?:ß|ss)en(?:seitig)?|einseitig|beidseitig|allseitig|sichtseite\w*|"
                   r"rückseite\w*|vorderseite\w*)\b", re.I)
RAL = re.compile(r"\bRAL[\s-]*(\d{4})\b", re.I)
DICKE = re.compile(r"\b(\d+(?:[,.]\d+)?)\s*(?:µm|my|mym|mikrometer|um)\b", re.I)
GEWINDE = re.compile(r"\bM\s?(\d{1,2}(?:[,.]\d+)?)(?:\s*x\s*\d+(?:[,.]\d+)?)?\b")
ANZAHL = re.compile(r"\b(\d{1,3})\s*(?:x|×|stk\.?|stück)\s", re.I)
_SATZ = re.compile(r"[;!?\n]|\.(?=\s+[A-ZÄÖÜ]|\s*$)")


def verfahren(text):
    """Verfahren zu einem Wort oder Namen („lackiert“ → Lackieren, „Feuerverzinken“ → Verzinken) oder None."""
    t = str(text or "")
    return next((n for n, m in _VERFAHREN if m.search(t)), None)


def _saetze(text):
    """[(Anfang, Satz)] – Sätze bzw. Satzteile (nicht an „Pos. 2“ getrennt)."""
    out, a = [], 0
    for m in _SATZ.finditer(text):
        out.append((a, text[a:m.start()]))
        a = m.end()
    out.append((a, text[a:]))
    return [(a, s) for a, s in out if s.strip()]


def _positionen(t):
    """„1, 3 und 5“, „2-4“ → [1, 3, 5] bzw. [2, 3, 4]."""
    out = []
    for teil in re.split(r"\s*(?:,|und|u\.|/)\s*", t):
        von, _, bis = re.sub(r"\s*(?:bis|-|–)\s*", "|", teil.strip(), count=1).partition("|")
        if von.isdigit() and bis.isdigit() and 0 < int(bis) - int(von) < 50:
            out += list(range(int(von), int(bis) + 1))
        elif von.isdigit():
            out.append(int(von))
    return list(dict.fromkeys(out))


def _umfang(satz):
    u = {}
    p = POS.search(satz)
    if p:
        u["pos"] = _positionen(p.group(1))
    a = NUR_ARTIKEL.search(satz)
    if a and not (p and a.start() <= p.start() <= a.end()) and not re.match(r"pos", a.group(1), re.I):
        u["artikel"] = a.group(1).rstrip(".")
    s = SEITE.search(satz)
    if s and not re.match(r"\s*(?:nicht|ohne|frei)\b", satz[s.end():], re.I) and \
            not re.search(r"\b(?:nicht|ohne)\s*$", satz[:s.start()], re.I):
        u["seite"] = s.group(1).lower().replace("ss", "ß") if s.group(1).lower().startswith("auss") else \
            s.group(1).lower()
    return u


def _parameter(satz):
    p = {}
    if (m := RAL.search(satz)):
        p["ral"] = f"RAL {m.group(1)}"
    if (m := DICKE.search(satz)):
        p["dicke_um"] = float(m.group(1).replace(",", "."))
    if (m := GEWINDE.search(satz)):
        p["gewinde"] = "M" + m.group(1)
    if (m := ANZAHL.search(satz + " ")):
        p["anzahl"] = int(m.group(1))
    return p


def _art(text, a, e, satz):
    from . import zusatz_erkennung as ze
    if ze.FLOSKEL.match(text[a:]):
        return None
    if ze.ZUSTAND_DAVOR.search(text[max(0, a - 40):a]):
        return ZUSTAND
    if ze.VERNEINUNG.search(text[max(0, a - 30):a]) or ze.VERNEINUNG_DANACH.match(text[e:]):
        return VERNEINT
    return OPTIONAL if OPTION.search(satz) else FORDERUNG


def lesen(text, katalog, liste=None):
    """Anforderungen im Text: [dict(name, wort, art, umfang, parameter, unbekannt, verfahren, kandidat, satz)].
    name = Zusatzarbeit des Katalogs (bei unbekannt das Verfahren); je Name und Art einmal, längster Treffer gewinnt
    bei Überdeckung. Ein Erkennungswort, dessen Verfahren nicht zum Namen der Zusatzarbeit passt („lackiert“ bei
    Pulverbeschichten), zählt nicht als Treffer, sondern als unbekannte Anforderung mit kandidat = dieser Name."""
    from . import zusatz_erkennung as ze
    text = str(text or "")
    if not text.strip():
        return []
    saetze = _saetze(text)

    def satz_bei(i):
        return next(((a, s) for a, s in reversed(saetze) if a <= i), (0, text))

    funde = []
    fremd = {}          # Stelle → Katalogname, dessen Erkennungswort zu einem anderen Verfahren gehört
    for name, _, m in liste if liste is not None else ze._muster_liste(katalog):
        v_name = verfahren(name)
        for t in m.finditer(text):
            v_wort = verfahren(t.group(0))
            if v_name and v_wort and v_name != v_wort:
                fremd[(t.start(), t.end())] = name
                continue
            funde.append((t.start(), t.end(), name, t.group(0), False))
    for v, m in _VERFAHREN:
        for t in m.finditer(text):
            funde.append((t.start(), t.end(), v, t.group(0), True))
    funde.sort(key=lambda f: (f[4], -(f[1] - f[0]), f[0]))       # Katalog vor Verfahren, länger zuerst
    je_verfahren = {}       # Verfahren → Zusatzarbeiten des Katalogs dazu
    for z in katalog or ():
        if z.get("name") and z.get("aktiv") != "nein" and verfahren(z["name"]):
            je_verfahren.setdefault(verfahren(z["name"]), []).append(z["name"])
    belegt, alle = [], []
    for a, e, name, wort, ist_verfahren in funde:
        if any(a < e2 and a2 < e for a2, e2 in belegt):
            continue
        sa, satz = satz_bei(a)
        art = _art(text, a, e, satz)
        belegt.append((a, e))
        if art is None:             # Floskel („richten Sie Ihr Angebot an …“)
            continue
        alle.append(dict(name=name, wort=wort, art=art, unbekannt=False, kandidat=None, satz=satz.strip()[:160],
                         verfahren=name if ist_verfahren else verfahren(name) or verfahren(wort),
                         _a=a, _sa=sa, _satz=satz, _verfahren_wort=ist_verfahren or bool(verfahren(wort)),
                         _nur_verfahren=ist_verfahren, _fremd=next((n for (fa, fe), n in fremd.items()
                                                                   if fa < e and a < fe), None)))
    for x in alle:          # Satzteil bis zum Komma
        rel = x["_a"] - x["_sa"]
        anfang = x["_satz"].rfind(",", 0, rel) + 1
        ende = x["_satz"].find(",", rel)
        x["_klausel"] = x["_satz"][anfang:ende if ende >= 0 else None]
    for x in alle:          # Umfang/Parameter: der Satzteil, wenn im Satz mehrere Anforderungen stehen oder dieselbe
        nachbarn = [y for y in alle if y["_sa"] == x["_sa"]]   # mit verschiedenem Umfang („nur MG-01 …, nur MG-02 …“)
        mehrere = len({y["name"] for y in nachbarn}) > 1 or len(
            {json.dumps(_umfang(y["_klausel"]), sort_keys=True, default=str) for y in nachbarn}) > 1
        x["_teil"] = x["_klausel"] if mehrere else x["_satz"]
        x["umfang"], x["parameter"] = _umfang(x["_teil"]), _parameter(x["_teil"])
    # Erkennungswort ohne eigenes Verfahren („RAL“, „beschichtet“) neben einem anderen Verfahren im selben Satzteil
    # („lackiert RAL 9005“): gehört zu dem anderen Verfahren
    alle = [x for x in alle if x["_nur_verfahren"] or x["_verfahren_wort"] or not x["verfahren"] or not any(
        y is not x and y["_verfahren_wort"] and y["verfahren"] != x["verfahren"] and y["_teil"] == x["_teil"]
        and y["_sa"] == x["_sa"] for y in alle)]
    gedeckt = {x["verfahren"] for x in alle if not x["_nur_verfahren"]}
    out = []
    for x in alle:
        if x["_nur_verfahren"]:         # Verfahren ohne Erkennungswort-Treffer
            if x["verfahren"] in gedeckt:
                continue
            passend = je_verfahren.get(x["verfahren"]) or []
            if len(passend) == 1 and not x["_fremd"]:   # genau eine Zusatzarbeit dazu („eloxiert“ → Eloxieren)
                x["name"] = passend[0]
            else:           # keine oder mehrere („verzinken“: Feuer- oder galvanisch?) – Rückfrage statt Raten
                x.update(unbekannt=True, kandidat=x["_fremd"] or (passend[0] if len(passend) == 1 else None),
                         kandidaten=passend if len(passend) > 1 else [])
        out.append(x)
    beste = {}              # je Name, Art und Umfang einmal: das längste Wort, Reihenfolge wie im Text
    for x in sorted(out, key=lambda x: x["_a"]):     # („nur MG-01 …, nur MG-02 …“ bleiben zwei Anforderungen)
        k = (x["name"], x["art"], json.dumps(x["umfang"], sort_keys=True, default=str))
        if k not in beste or len(x["wort"]) > len(beste[k]["wort"]):
            beste[k] = dict(x, _a=beste[k]["_a"]) if k in beste else x
    return [{k: v for k, v in x.items() if not k.startswith("_")} for x in sorted(beste.values(), key=lambda x: x["_a"])]


def vorschlaege(text, katalog, ziel=None):
    """Nur die Anforderungen, die Vorschläge werden (gefordert/optional, aus dem Katalog), passend zu ziel
    (dict artikel): steht im Text „nur MG-02“, bekommt ein anderer Artikel den Vorschlag nicht. Positionen („nur
    Pos. 2“) bleiben als Umfang am Vorschlag, weil die Positionsnummern des Kunden nicht unsere sind."""
    return [x for x in lesen(text, katalog)
            if not x["unbekannt"] and x["art"] in (FORDERUNG, OPTIONAL) and _fuer_ziel(x, ziel)]


def _fuer_ziel(x, ziel):
    """False, wenn die Anforderung nur für einen anderen Artikel gilt („nur MG-02“, ziel = MG-01)."""
    from .artikelnr import schluessel
    art = (x.get("umfang") or {}).get("artikel")
    return not (art and ziel and ziel.get("artikel") and schluessel(art) != schluessel(ziel["artikel"]))


def unbekannte(text, katalog, ziel=None):
    """Geforderte Verfahren ohne eindeutige Zusatzarbeit im Katalog: [dict(name, wort, kandidat, kandidaten, satz)];
    mit ziel nur die, die für diesen Artikel gelten (wie vorschlaege)."""
    return [x for x in lesen(text, katalog)
            if x["unbekannt"] and x["art"] in (FORDERUNG, OPTIONAL) and _fuer_ziel(x, ziel)]


def umfang_text(u):
    """„nur Pos. 2“, „nur MG-02, innen“ oder ''."""
    teile = []
    if (u or {}).get("pos"):
        teile.append("nur Pos. " + ", ".join(map(str, u["pos"])))
    if (u or {}).get("artikel"):
        teile.append("nur " + u["artikel"])
    if (u or {}).get("seite"):
        teile.append(u["seite"])
    return ", ".join(teile)


def text(x):
    """Eine Zeile für Bericht/Prüfdialog: „Lackieren RAL 9005 (unbekannt, Katalog: Pulverbeschichten?) „lackiert““."""
    zusatz = [ART_TEXT[x["art"]]] if x["art"] != FORDERUNG else []
    if x.get("unbekannt") and x.get("kandidaten"):
        zusatz.append("mehrdeutig: " + " oder ".join(x["kandidaten"]))
    elif x.get("unbekannt"):
        zusatz.append("keine Zusatzarbeit im Katalog" + (f", ähnlich: {x['kandidat']}" if x.get("kandidat") else ""))
    if umfang_text(x.get("umfang")):
        zusatz.append(umfang_text(x["umfang"]))
    p = x.get("parameter") or {}
    par = " ".join(str(p[k]) if k != "dicke_um" else f"{p[k]:g} µm" for k in ("ral", "dicke_um", "gewinde") if k in p)
    return f"{x['name']}{' ' + par if par else ''}" + (f" ({'; '.join(zusatz)})" if zusatz else "") + \
        f" – „{x['wort']}“"
