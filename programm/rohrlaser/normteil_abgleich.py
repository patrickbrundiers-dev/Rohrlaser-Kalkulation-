"""Abgleich eines STEP-Teils mit dem Normteilkatalog (A-2026-007 Paket P2b, Konzept 6.1/6.2, Befund B06).

Beweisquellen getrennt:
- Geometrie: gemessene Merkmale (messmerkmale) gegen die Parameter der Varianten mit ihren Toleranzen. Ein fehlender
  Parameter auf einer Seite gilt als „nicht geprüft“ und zählt nicht als Treffer.
- Name: Norm im Bauteilnamen (gleichwertige Normen, z. B. DIN 933 = ISO 4017), Größe im Namen, Aliasse.

Stufen (Auftrag 6.5): 1 exakt (Name eindeutig, Maße widersprechen nicht) · 2 geometrisch (genau eine Variante in
Toleranz, Name allgemein) · 3 kombiniert (Name nennt die Familie, Maße treffen genau eine Variante) · 4 mehrdeutig ·
5 nur Formähnlichkeit (Vorschlag, nie automatisch Normteil) · 6 kein Treffer. Eine Messung mit Näherung (Maße aus dem
Hüllquader) ergibt nie Stufe 1–3.

Gemessene Parameter-Namen (so in der Familie benennen, damit der Abgleich sie prüft): d (Haupt- bzw. Schaft-Ø,
Kugel-Ø), s (Schlüsselweite), m (Mutterhöhe), l_gesamt (Gesamtlänge entlang der Achse), d_innen (Bohrung). Nur Lesen,
ohne Qt; der Katalog kommt als Schnappschuss (katalog_laden), das Ergebnis aus einem Zwischenspeicher je
Fingerabdruck, Katalogstand und ABGLEICH_VERSION.
"""
import math
import re

ABGLEICH_VERSION = 1
STUFE_TEXT = {1: "exakt", 2: "geometrisch", 3: "kombiniert", 4: "mehrdeutig", 5: "nur Formähnlichkeit",
              6: "kein Treffer"}
SICHER_BIS = 3          # Stufen 1–3 dürfen ein Teil sicher zum Normteil machen
_CACHE = {}
_CACHE_MAX = 2000


def _zahl(w):
    try:
        return float(str(w).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _gr(text):
    return re.sub(r"\s+", "", str(text or "")).upper().replace("×", "X")


# ------------------------------------------------------------------ Katalog
def katalog_laden(db):
    """Schnappschuss des Katalogs für viele Abgleiche: dict(stand, eintraege=[dict(familie, variante, aliasse)]).
    None, wenn der Katalog leer ist oder fehlt (dann wird nichts abgeglichen)."""
    from . import normteil_katalog as nk
    try:
        if not db.con.execute(f'SELECT 1 FROM "{nk.VARIANTE}" LIMIT 1').fetchone():
            return None
        fam = {f["kennung"]: f for f in nk.familien(db)}
        al = {}
        for a in nk.aliasse(db):
            al.setdefault(a["ziel"], []).append(a["text"])
        eintraege = []
        for v in nk.varianten(db):
            f = fam.get(v["familie"])
            if not f or v.get("status") == nk.GESPERRT or f.get("status") == nk.GESPERRT:
                continue
            eintraege.append(dict(familie=f, variante=v, aliasse=al.get(v["kennung"], []) + al.get(f["kennung"], []),
                                  parameter=nk.parameter(v), toleranzen=nk.toleranzen(f, v)))
        return dict(stand=nk.katalogstand(db), eintraege=eintraege)
    except Exception:       # Katalog fehlt (ältere Datenbank) oder nicht lesbar: kein Abgleich, kein Fehler
        return None


# ------------------------------------------------------------------ Messung
def messmerkmale(m):
    """Gemessene Merkmale des Teils: dict(werte={Name: mm}, form (Normteil-Art der Messung oder ''), naeherung).
    Nur aus der Spalte drehfraes (Dreh-/Normteilmessung); andere Teile haben keine Normteil-Merkmale."""
    from . import drehfraes, step
    d = drehfraes.daten(m) or {}
    werte = {}
    form = str(d.get("normteil") or "")
    text = " ".join(str(x) for x in [d.get("text") or ""] + list(d.get("merkmale") or ()))
    sw = re.search(r"SW\s*(\d+(?:[.,]\d+)?)", text)
    bohrung = re.search(r"Bohrung\s*Ø\s*(\d+(?:[.,]\d+)?)", text)
    if form == "Mutter":
        if sw:
            werte["s"] = _zahl(sw.group(1))
        elif _zahl(d.get("durchmesser")):
            werte["s"] = round(_zahl(d["durchmesser"]) * math.sqrt(3) / 2, 2)
        if _zahl(d.get("laenge")):
            werte["m"] = _zahl(d["laenge"])
        if bohrung:
            werte["d_innen"] = _zahl(bohrung.group(1))
    elif d:
        if _zahl(d.get("durchmesser")):
            werte["d"] = _zahl(d["durchmesser"])
        if _zahl(d.get("laenge")):
            werte["l_gesamt"] = _zahl(d["laenge"])
        if sw:
            werte["s"] = _zahl(sw.group(1))
        if _zahl(d.get("innen")):
            werte["d_innen"] = _zahl(d["innen"])
    return dict(werte={k: v for k, v in werte.items() if v}, form=form, naeherung=step._naeherung(m)
                or bool(d.get("nur_abmessung") and not form))


# ------------------------------------------------------------------ Abgleich
def _name_beweis(name, e):
    """(Familie passt, Variante passt) laut Name/Alias."""
    from . import normteil, zukaufteile
    f, v = e["familie"], e["variante"]
    n = str(name or "")
    nl = n.lower()
    for a in e["aliasse"]:
        if a and a.lower() in nl:
            return True, True
    fam_norm = f"{f.get('normfamilie') or ''} {f.get('normnummer') or ''}".strip()
    treffer = False
    kenn_f = normteil.norm_kennung(fam_norm)
    for text, _, _ in zukaufteile.normen(n):
        if kenn_f and normteil.norm_kennung(text) == kenn_f:
            treffer = True
    if not treffer and f.get("normnummer") and str(f["normnummer"]).lower() in nl:
        treffer = True
    if not treffer:
        return False, False
    g = normteil.merkmale(n)
    gr_name = _gr((g.get("groesse") or "") + (f"X{g['laenge']:g}" if g.get("laenge") else ""))
    gr_var = _gr(v.get("groesse"))
    if not gr_var:
        return True, False
    kompakt = re.sub(r"\s*[xX×]\s*", "X", n.upper())       # „M8 x 20“ = „M8X20“
    frei = re.search(r"(?<![A-Z0-9.,])" + re.escape(gr_var) + r"(?![0-9.,X])", kompakt)
    return True, bool(gr_name == gr_var or frei)


def _vergleich(werte, e):
    """[(Name, Soll, Ist, plus, minus, in Toleranz)] für die Parameter, die beide Seiten haben."""
    out = []
    for name, soll in e["parameter"].items():
        ist = werte.get(name)
        if soll is None or ist is None:
            continue
        plus, minus = e["toleranzen"].get(name, (None, None))
        plus, minus = plus or 0.0, minus or 0.0
        out.append((name, soll, ist, plus, minus, soll - minus - 1e-9 <= ist <= soll + plus + 1e-9))
    return out


def abgleichen(m, katalog, name=None):
    """Ergebnis des Abgleichs: dict(stufe, stufe_text, kennung (Variante bei eindeutigem Treffer), familie, groesse,
    kandidaten [dict(kennung, familie, text, groesse, name_familie, name_variante, geo (None/True/False),
    vergleich)], grund, stand, version). Ohne Katalog None."""
    if not katalog or not katalog.get("eintraege"):
        return None
    mm = messmerkmale(m)
    name = str(name if name is not None else m.get("bauteil") or "")
    schl = (str(m.get("drehfraes") or "")[:400], name, tuple(sorted(mm["werte"].items())), mm["naeherung"],
            katalog.get("stand"), ABGLEICH_VERSION)
    if schl in _CACHE:
        return _CACHE[schl]
    from . import normteil_katalog as nk
    kand = []
    for e in katalog["eintraege"]:
        nf, nv = _name_beweis(name, e)
        vgl = _vergleich(mm["werte"], e)
        geo = None if not vgl else all(x[5] for x in vgl)
        if not (nf or geo or (mm["form"] and vgl)):
            continue
        kand.append(dict(kennung=e["variante"]["kennung"], familie=e["familie"]["kennung"],
                         text=nk.familie_text(e["familie"]), groesse=e["variante"].get("groesse") or "",
                         status=e["variante"].get("status") or "", name_familie=nf, name_variante=nv, geo=geo,
                         vergleich=vgl))
    name_eindeutig = [k for k in kand if k["name_variante"] and k["geo"] is not False]
    geo_treffer = [k for k in kand if k["geo"] is True and k["status"] != nk.MASSE_FEHLEN]
    if mm["naeherung"]:
        geo_treffer = []
    stufe, wahl, grund = 6, None, "kein Katalogeintrag passt"
    if len(name_eindeutig) == 1 and not mm["naeherung"]:
        stufe, wahl, grund = 1, name_eindeutig[0], "Name nennt Norm und Größe, Maße widersprechen nicht"
    elif any(k["name_variante"] and k["geo"] is False for k in kand) and not name_eindeutig:
        stufe, grund = 4, "Name nennt Norm und Größe, aber die Maße widersprechen" + (
            f" (Maße passen zu {geo_treffer[0]['groesse']})" if len(geo_treffer) == 1 else "")
    elif len(geo_treffer) == 1:
        wahl = geo_treffer[0]
        stufe = 3 if wahl["name_familie"] else 2
        grund = ("Name nennt die Familie, Maße treffen genau eine Größe" if stufe == 3
                 else "Maße treffen genau einen Eintrag in Toleranz")
    elif len(name_eindeutig) > 1 or len(geo_treffer) > 1:
        stufe, grund = 4, f"{max(len(name_eindeutig), len(geo_treffer))} Einträge passen"
    elif any(k["name_variante"] for k in kand):
        stufe, grund = 4, ("Name nennt Norm und Größe, aber die Maße widersprechen" if not mm["naeherung"]
                           else "Name nennt Norm und Größe, Maße nur genähert")
    elif kand and mm["form"]:
        stufe, grund = 5, f"nur die Form ({mm['form']}) ähnelt, kein Eintrag in Toleranz"
    elif kand:
        stufe, grund = 5, "nur die Familie laut Name, Maße nicht geprüft"
    erg = dict(stufe=stufe, stufe_text=STUFE_TEXT[stufe], kennung=wahl["kennung"] if wahl else "",
               familie=wahl["text"] if wahl else "", groesse=wahl["groesse"] if wahl else "",
               kandidaten=kand, grund=grund, stand=katalog.get("stand"), version=ABGLEICH_VERSION)
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.clear()
    _CACHE[schl] = erg
    return erg


def anwenden(m, katalog):
    """Abgleich in die Messwerte schreiben (_katalog) und die Einordnung (_zukaufteil) anheben: Stufe 1–3 macht ein
    Normteil sicher mit Norm und Größe aus dem Katalog. Ergebnis: das Abgleich-Ergebnis oder None."""
    erg = abgleichen(m, katalog)
    if erg is None:
        m.pop("_katalog", None)
        return None
    m["_katalog"] = {k: erg[k] for k in ("stufe", "stufe_text", "kennung", "familie", "groesse", "grund", "stand",
                                         "version")}
    from . import zukaufteile
    info = m.get("_zukaufteil")
    if erg["stufe"] <= SICHER_BIS and not m.get("_fertigung_hand"):
        neu = dict(info or dict(kategorie=zukaufteile.SONST, groesse_quelle="Katalog"),
                   norm=erg["familie"], groesse=erg["groesse"], groesse_quelle="Katalog", vertrauen=zukaufteile.SICHER,
                   grund=f"Katalog {erg['kennung']} ({erg['stufe_text']}: {erg['grund']})")
        m["_zukaufteil"] = neu
        m.setdefault("_normteil", neu.get("kategorie") or "Normteil")
    elif info and erg["stufe"] in (4, 5):
        m["_zukaufteil"] = dict(info, grund=f"{info.get('grund')}; Katalog: {erg['stufe_text']} ({erg['grund']})")
    return erg
