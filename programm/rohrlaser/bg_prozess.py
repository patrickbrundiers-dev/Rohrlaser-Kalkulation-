"""Fertigungsfolge und Fertigungsvarianten einer Schweißbaugruppe (Entwicklungsauftrag Schweißbaugruppen-Kalkulation
auf Profi-Niveau, Patrick 01.12.2026, Paket 1).

Keine zweite Rechnung: baugruppe.rechnen bleibt der Rechenkern. Dieses Modul ordnet jeden Arbeitsgang einer
Prozessgruppe zu, prüft die Reihenfolge und legt fest, welche Arbeitsgänge eine Fertigungsvariante enthält.

Prozessgruppen (GRUPPEN, Rang = übliche Reihenfolge; Feld 'gruppe' am Arbeitsgang, leer = automatisch aus dem Namen):
  schweissen    Vorbereitung und Schweißen (Vorrichten, Heften, Rüsten, Vorrichtung …)        immer enthalten
  nacharbeit    Nachbearbeitung nach dem Schweißen (Verputzen, Schleifen, Richten, Beizen …)   immer enthalten
  mechanik      Mechanische Bearbeitung nach dem Schweißen (Bohren, Gewinde, Fräsen, Drehen …) Schalter Mechanik
  ob_vor        Oberflächenvorbereitung (Strahlen, Gleitschleifen, Entfetten)                  Schalter Oberfläche
  oberflaeche   Oberfläche / Beschichtung (Pulvern, Lackieren, Verzinken, KTL, Eloxieren …)    Schalter Oberfläche
  pruefung      Prüfung (Sicht-, Maß-, Rissprüfung, Erstmuster)                                immer enthalten
  abschluss     Abschluss (Montage, Verpacken, Versand)                                        immer enthalten
Ein Arbeitsgang mit 'nur_oberflaeche' (z. B. Nähte bündig schleifen nur für die Beschichtung) gehört nur zu
Varianten mit Oberfläche; Pflichtarbeiten (Spritzer entfernen) verschwinden nie wegen „ohne Oberfläche“.

Varianten: vier feste Standardvarianten A–D (STANDARD) und eigene unter bg['varianten'] ([{id, name, mech, ob, an
{Arbeitsgang-ID: True/False}}], 'an' schaltet einzelne Arbeitsgänge abweichend von der Gruppe). Eigene Varianten
überschreiben die Standardvarianten nie. bg['variante'] = ID der für das Angebot übernommenen Variante; leer =
alle Arbeitsgänge wie bisher (bitgleich). Eine Variante ist nur eine Auswahl: die Baugruppe selbst ändert sich nicht,
jede Variante rechnet auf einer eigenen Kopie (fuer_variante).

Einzelteile: Oberflächen-Zusatzarbeiten der Einzelteile (Kategorie Oberfläche) gehören in Varianten ohne Oberfläche
nicht dazu (wie ASM-005 „ohne Oberfläche“); teile_angleichen nimmt sie dann aus der Rechnung. Ohne übernommene
Variante bleibt alles wie bisher. Ohne Qt.
"""
import copy
import json
import re

SCHWEISSEN, NACHARBEIT, MECHANIK, OB_VOR, OBERFLAECHE, PRUEFUNG, ABSCHLUSS = (
    "schweissen", "nacharbeit", "mechanik", "ob_vor", "oberflaeche", "pruefung", "abschluss")
# (Kennung, Titel, Rang)
GRUPPEN = ((SCHWEISSEN, "Vorbereitung und Schweißen", 10),
           (NACHARBEIT, "Nachbearbeitung nach dem Schweißen", 20),
           (MECHANIK, "Mechanische Bearbeitung", 30),
           (OB_VOR, "Oberflächenvorbereitung", 40),
           (OBERFLAECHE, "Oberfläche / Beschichtung", 50),
           (PRUEFUNG, "Prüfung", 60),
           (ABSCHLUSS, "Abschluss (Montage, Verpackung)", 70))
TITEL = {g: t for g, t, _ in GRUPPEN}
RANG = {g: r for g, _, r in GRUPPEN}
SCHALTER_MECH, SCHALTER_OB = (MECHANIK,), (OB_VOR, OBERFLAECHE)

# Wortteile im Namen (klein, reguläre Ausdrücke) -> Gruppe; die erste passende Zeile gilt (Reihenfolge wichtig:
# Prüfung vor Oberfläche „Prüfen Pulverbeschichtung“, Gleitschleifen vor Schleifen, Vorrichten ist kein Richten)
WORTE = ((PRUEFUNG, ("prüf", "pruef", "kontroll", "zfp", "messen", "erstmuster", "eindring", "magnetpulver")),
         (OB_VOR, ("strahl", "gleitschleif", "entfett", "trowal")),
         (OBERFLAECHE, ("pulver", "lack", "beschicht", "verzink", "zink", "ktl", "eloxi", "brünier", "bruenier",
                        "phosphat", "grundier", "chrom", "nickel", "pvd", "elektropolier", r"\bral\b")),
         (MECHANIK, ("bohr", "gewinde", "fräs", "fraes", r"\bdreh", "reiben", r"\bsenk", "cnc", "bearbeitungszentrum",
                     "spindel")),
         (ABSCHLUSS, ("verpack", "montage", "versand", "schutzfolie", "schutzabdeck")),
         (NACHARBEIT, ("verputz", "schleif", r"(?<!vor)richt", "spritzer", "entgrat", "reinig", "beiz", "passivier",
                       "glüh", "glueh", "wärmebehandl", "waermebehandl", "kanten brechen", "nacharbeit", "bürst",
                       "buerst")))

STANDARD = (dict(id="A", name="A – geschweißt roh", mech=False, ob=False),
            dict(id="B", name="B – geschweißt + mechanisch", mech=True, ob=False),
            dict(id="C", name="C – geschweißt + Oberfläche", mech=False, ob=True),
            dict(id="D", name="D – komplett bearbeitet", mech=True, ob=True))
STANDARD_IDS = tuple(v["id"] for v in STANDARD)

# Reihenfolge-Regeln: (Gruppe des späteren Arbeitsgangs, Gruppe des früheren, Grund, Wortteile im Namen des späteren
# Arbeitsgangs oder None = alle). Meldung, wenn ein Arbeitsgang nach einem der früheren Gruppe steht. Richten nach dem
# Verzinken (Verzug) und Vorrichtungen (nur Einmalkosten) sind zulässig und melden nichts.
_NAHT_NACH = ("verputz", "schleif", "spritzer", "bürst", "buerst")
_SCHWEISS = ("heft", "schweiß", "schweiss")
REGELN = (
    (MECHANIK, OBERFLAECHE, "Bohren/Fräsen nach der Beschichtung ist ein Sonderfall: die Beschichtung wird verletzt, "
                            "Nachbeschichtung bzw. Korrosionsschutz einplanen", None),
    (NACHARBEIT, OBERFLAECHE, "Nahtnacharbeit nach der Beschichtung beschädigt die Oberfläche", _NAHT_NACH),
    (OB_VOR, OBERFLAECHE, "Oberflächenvorbereitung gehört vor die Beschichtung", None),
    (SCHWEISSEN, OBERFLAECHE, "Schweißen nach der Beschichtung zerstört die Beschichtung an der Naht", _SCHWEISS),
    (SCHWEISSEN, NACHARBEIT, "Schweißen nach der Nahtnacharbeit: die neue Naht ist nicht nachbearbeitet", _SCHWEISS),
    (SCHWEISSEN, MECHANIK, "Schweißen nach der mechanischen Bearbeitung: Verzug kann Passungen und Bohrungen "
                           "verschieben", _SCHWEISS),
)

def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0


def gruppe(ag):
    """Prozessgruppe eines Arbeitsgangs: Feld 'gruppe', sonst aus dem Namen bzw. der Vorlage, sonst Schweißen."""
    g = (ag or {}).get("gruppe")
    if g in RANG:
        return g
    return gruppe_auto(ag)


def gruppe_auto(ag):
    """Prozessgruppe nur aus dem Namen (bzw. der Vorlage) des Arbeitsgangs."""
    text = " ".join(str((ag or {}).get(n) or "") for n in ("name", "vorlage")).lower() + " "
    for g, worte in WORTE:
        if any(re.search(w, text) for w in worte):
            return g
    return SCHWEISSEN


# ------------------------------------------------------------------ Varianten
def varianten(bg):
    """Alle Varianten: Standard A–D, dann die eigenen (ohne doppelte bzw. Standard-Kennungen)."""
    out = [dict(v, standard=True) for v in STANDARD]
    ids = set(STANDARD_IDS)
    for v in (bg or {}).get("varianten") or ():
        if isinstance(v, dict) and v.get("id") and v["id"] not in ids:
            ids.add(v["id"])
            out.append(dict(v, mech=bool(v.get("mech")), ob=bool(v.get("ob")), standard=False))
    return out


def variante(bg, vid):
    return next((v for v in varianten(bg) if v["id"] == vid), None) if vid else None


def gewaehlt(bg):
    """Für das Angebot übernommene Variante oder None (alle Arbeitsgänge wie bisher)."""
    return variante(bg, (bg or {}).get("variante"))


def aktiv(ag, v):
    """Gehört der Arbeitsgang zur Variante v? Ohne Variante: ja."""
    if v is None:
        return True
    an = v.get("an") or {}
    if ag.get("id") in an:
        return bool(an[ag["id"]])
    g = gruppe(ag)
    if g in SCHALTER_MECH:
        return bool(v.get("mech"))
    if g in SCHALTER_OB:
        return bool(v.get("ob"))
    if ag.get("nur_oberflaeche"):
        return bool(v.get("ob"))
    return True


def fuer_variante(bg, v):
    """Kopie der Baugruppe nur mit den Arbeitsgängen der Variante (Original bleibt unverändert)."""
    out = copy.deepcopy(bg)
    if v is not None:
        out["arbeitsgaenge"] = [a for a in out.get("arbeitsgaenge") or () if aktiv(a, v)]
    return out


def anwenden(bg):
    """(Baugruppe für die Rechnung, übernommene Variante oder None, IDs der nicht enthaltenen Arbeitsgänge)."""
    v = gewaehlt(bg)
    if v is None:
        return bg, None, []
    weg = [a.get("id") for a in bg.get("arbeitsgaenge") or () if not aktiv(a, v)]
    return dict(bg, arbeitsgaenge=[a for a in bg["arbeitsgaenge"] if aktiv(a, v)]), v, weg


def neue_variante(bg, name, mech=False, ob=False, an=None):
    """Eigene Variante anlegen (Kennung E1, E2 …) und zurückgeben."""
    vs = bg.setdefault("varianten", [])
    ids = {v.get("id") for v in vs} | set(STANDARD_IDS)
    n = 1
    while f"E{n}" in ids:
        n += 1
    v = dict(id=f"E{n}", name=str(name or f"Variante E{n}").strip(), mech=bool(mech), ob=bool(ob), an=dict(an or {}))
    vs.append(v)
    return v


def variante_entfernen(bg, vid):
    """Eigene Variante entfernen (Standardvarianten bleiben); war sie übernommen, gilt wieder 'alle Arbeitsgänge'."""
    if vid in STANDARD_IDS:
        return False
    vor = len(bg.get("varianten") or ())
    bg["varianten"] = [v for v in bg.get("varianten") or () if v.get("id") != vid]
    if bg.get("variante") == vid:
        bg.pop("variante", None)
    if not bg["varianten"]:
        bg.pop("varianten")
    return len(bg.get("varianten") or ()) != vor


def inhalt_text(bg, v):
    """Kurztext, welche Arbeitsgänge die Variante hat: 'Mechanik ja, Oberfläche nein, 5 von 7 Arbeitsgängen'."""
    ags = bg.get("arbeitsgaenge") or ()
    n = sum(1 for a in ags if aktiv(a, v))
    return (f"Mechanik {'ja' if v.get('mech') else 'nein'}, Oberfläche {'ja' if v.get('ob') else 'nein'}, "
            f"{n} von {len(ags)} Arbeitsgängen")


# ------------------------------------------------------------------ Reihenfolge
def reihenfolge(bg):
    """Arbeitsgänge in der Reihenfolge der Fertigungsfolge (Listenreihenfolge)."""
    return list(bg.get("arbeitsgaenge") or ())


def reihenfolge_pruefen(bg, v=None):
    """Widersprüche der Reihenfolge: [dict(ag, vor, gruppe, vor_gruppe, text)] – ein Arbeitsgang steht nach einem, vor
    dem er nach REGELN kommen sollte. Bewusst so gewollt ('reihenfolge_ok' am Arbeitsgang): keine Meldung.
    v: nur die Arbeitsgänge dieser Variante prüfen."""
    ags = [a for a in reihenfolge(bg) if aktiv(a, v)]
    out = []
    for j, a in enumerate(ags):
        if a.get("reihenfolge_ok") or not (_zahl(a.get("zeit_min")) or _zahl(a.get("kosten_einheit"))):
            continue            # bewusst so gewollt bzw. nur Rüsten/Einmalbetrag (Vorrichtung, Lehre): keine Meldung
        ga = gruppe(a)
        name = " ".join(str(a.get(n) or "") for n in ("name", "vorlage")).lower()
        regeln = {gb: t for g_, gb, t, worte in REGELN
                  if g_ == ga and (worte is None or a.get("gruppe") == ga and ga != SCHWEISSEN
                                   or any(w in name for w in worte))}
        for b in ags[:j]:
            gb = gruppe(b)
            text = regeln.get(gb)
            if text:
                out.append(dict(ag=a.get("id"), vor=b.get("id"), gruppe=ga, vor_gruppe=gb,
                                text=f"„{a.get('name') or 'Arbeitsgang'}“ steht nach „{b.get('name') or 'Arbeitsgang'}“: "
                                     f"{text}"))
                break
    return out


def reihenfolge_vorschlag(bg):
    """Arbeitsgänge nach dem Rang ihrer Gruppe sortiert (innerhalb einer Gruppe bleibt die Reihenfolge)."""
    ags = reihenfolge(bg)
    return sorted(ags, key=lambda a: (RANG[gruppe(a)], ags.index(a)))


# ------------------------------------------------------------------ Einzelteile in der Variante
def _ob_aus(positionen, tabellen):
    """{Index: Baugruppen-ID} der Einzelteile, deren Baugruppe eine Variante ohne Oberfläche übernommen hat."""
    from . import baugruppe
    ohne = set()
    for bg_id, (_, bg) in baugruppe.baugruppen(positionen).items():
        v = gewaehlt(bg)
        if v is not None and not v.get("ob"):
            ohne.add(bg_id)
    if not ohne:
        return {}
    out = {}
    for i, p in enumerate(positionen):
        b, _ = baugruppe.zuordnung(p)
        if b in ohne:
            out[i] = b
    return out


def teile_oberflaeche(positionen, tabellen, indizes=None):
    """Einzelteile mit Oberflächen-Zusatzarbeit: [(Index, Pos., [Namen])]; indizes = nur diese Positionen."""
    from . import rechnen
    from .satz_varianten import _ist_oberflaeche
    katalog = {z.get("name"): z for z in (tabellen or {}).get("zusatzarbeiten") or ()}
    out = []
    for i, p in enumerate(positionen):
        if indizes is not None and i not in indizes or not p:
            continue
        namen = [z.get("name") or "?" for z in rechnen.zusatz_liste(p) if _ist_oberflaeche(z, katalog)]
        if namen:
            out.append((i, p.get("pos"), namen))
    return out


def ohne_teile_oberflaeche(positionen, indizes, tabellen):
    """Kopie der Positionen: die mit Index in indizes ohne Oberflächen-Zusatzarbeiten (satz_varianten.abwandeln)."""
    from .satz_varianten import abwandeln
    katalog = {z.get("name"): z for z in (tabellen or {}).get("zusatzarbeiten") or ()}
    return abwandeln(positionen, indizes, katalog, True, False, {})


def teile_angleichen(positionen, tabellen):
    """Positionen für die Kalkulation: Einzelteile einer Baugruppe mit übernommener Variante ohne Oberfläche ohne ihre
    Oberflächen-Zusatzarbeiten. Ohne solche Baugruppe dieselbe Liste (bitgleich wie bisher)."""
    m = _ob_aus(positionen, tabellen)
    if not m:
        return positionen
    idx = [i for i, _, _ in teile_oberflaeche(positionen, tabellen, set(m))]
    return ohne_teile_oberflaeche(positionen, idx, tabellen) if idx else positionen


# ------------------------------------------------------------------ Vergleich
MENGEN = (1, 5, 10, 25, 50, 100)
GEPRUEFT, RICHTWERT, OFFEN = "geprüft", "Richtwert", "offen"


def mit_variante(positionen, bg_index, vid, tabellen):
    """Kopie der Positionen mit der Variante vid an der Baugruppe positionen[bg_index]; ohne Oberfläche auch ohne die
    Oberflächen-Zusatzarbeiten ihrer Einzelteile."""
    from . import baugruppe
    p = positionen[bg_index]
    bg = baugruppe.lesen(p.get("baugruppe")) or {}
    bg = dict(bg, variante=vid) if vid else {k: x for k, x in bg.items() if k != "variante"}
    out = list(positionen)
    out[bg_index] = dict(p, baugruppe=baugruppe.speichern(bg))
    return teile_angleichen(out, tabellen)


def status(r, sicherheit=None):
    """(Status, Gründe) einer Variante aus baugruppe.rechnen: offen bei Fehler/Warnung (fehlender Preis, Menge,
    Stundensatz …), Richtwert bei Richtwerten bzw. offenen Vorschlägen, sonst geprüft."""
    gruende = ([r["fehler"]] if r.get("fehler") else []) + list(r.get("warnungen") or ())
    if gruende:
        return OFFEN, gruende
    if r.get("richtwert") or any(z.get("vorschlag") for z in r.get("zeilen") or ()):
        return RICHTWERT, ["enthält Richtwerte bzw. offene Vorschläge der Vorkalkulation"]
    if sicherheit and sicherheit.get("ampel") == "rot":
        return RICHTWERT, [sicherheit.get("kurz") or ""]
    return GEPRUEFT, []


def gruppen_kosten(r, bg):
    """Kosten je Prozessgruppe je Baugruppe aus baugruppe.rechnen (Nähte zählen zu Schweißen; Einmalkosten umgelegt):
    {Gruppe: dict(eigen, fremd)}."""
    gr = {a.get("id"): gruppe(a) for a in (bg or {}).get("arbeitsgaenge") or ()}
    out = {g: dict(eigen=0.0, fremd=0.0) for g, _, _ in GRUPPEN}
    n_einmal = (r.get("einmal") or 0.0) / r["einmal_gesamt"] if r.get("einmal_gesamt") else 0.0
    for z in r.get("zeilen") or ():
        g = SCHWEISSEN if z["art"] == "Naht" else gr.get(z.get("id"), SCHWEISSEN)
        out[g]["fremd" if z.get("fremd") else "eigen"] += z["kosten"] + z.get("einmal", 0.0) * n_einmal
    return out


def vergleich(positionen, bg_index, tabellen, saetze, k=None, kopf=None, ergebnis=None, einst=None, nur=None):
    """Varianten der Baugruppe positionen[bg_index] nebeneinander, jede auf einer eigenen Kopie gerechnet: eigene
    Leistungen mit baugruppe.rechnen, Preis je Baugruppe (mit Einzelteilen, Zuschlägen, Gewinn) mit der vollen
    Angebotskalkulation, wenn kopf/einst da sind (sonst None). Ergebnis: [dict(id, name, standard, preis, gesamt,
    diff, diff_pct (zu A), eigen, fremd, einmal, zeit_min, gruppen, status, gruende, reihenfolge, inhalt,
    guenstigste)]. nur = Kennungen (sonst alle). Günstigste nur unter den Varianten mit Preis und Status nicht offen."""
    from . import baugruppe, bg_mengen
    p = positionen[bg_index]
    bg = baugruppe.lesen(p.get("baugruppe")) or {}
    if not bg.get("id"):
        return []
    n_bg = p.get("stueck") or 0
    out = []
    for v in varianten(bg):
        if nur is not None and v["id"] not in nur:
            continue
        pos = mit_variante(positionen, bg_index, v["id"], tabellen)
        try:
            mengen = bg_mengen.je_knoten(baugruppe.lesen(pos[bg_index]["baugruppe"]), pos, k)
        except Exception:       # noqa: BLE001 – ohne Mengen rechnen die Arbeitsgänge mit der eingetragenen Menge
            mengen = None
        r = baugruppe.rechnen(pos[bg_index], tabellen, saetze, None, mengen)
        out.append(_eintrag(v, bg, r, preis_je_bg(kopf, pos, ergebnis, k, tabellen, einst, bg_index), n_bg))
    return _abschluss(out)


def preis_je_bg(kopf, positionen, ergebnis, k, tabellen, einst, bg_index):
    """Verkaufspreis je Baugruppe mit Einzelteilen aus der Angebotskalkulation (bg_kosten.uebersicht), sonst None."""
    if kopf is None or einst is None:
        return None
    from . import bg_kosten, rechnen
    try:
        zeilen, _ = rechnen.kalkulation(kopf, positionen, ergebnis, k, tabellen, einst)
        u = bg_kosten.uebersicht(positionen, zeilen, bg_index)
    except Exception:           # noqa: BLE001 – Variante nicht rechenbar: kein Preis, Status offen
        return None
    return u.get("verkauf") if u else None


def staffel(kopf, positionen, k, tabellen, einst, bg_index, vids, mengen=MENGEN, fortschritt=None):
    """Preis je Baugruppe der Varianten vids bei den Mengen (je Menge ein eigener Mengenlauf wie eine Staffelstufe:
    Optimierung und Kalkulation neu, staffeln.stufe_rechnen). {Variante: {Menge: Preis oder None}}. Legt keine
    Staffel an."""
    from . import baugruppe, staffeln
    p = positionen[bg_index]
    bg = baugruppe.lesen(p.get("baugruppe")) or {}
    schl = staffeln.txt(p.get("satz")) or baugruppe.name(p, bg)
    out = {}
    schritt, gesamt = 0, len(vids) * len(mengen)
    for vid in vids:
        pos = mit_variante(positionen, bg_index, vid, tabellen)
        out[vid] = {}
        for m in mengen:
            try:
                x = staffeln.stufe_rechnen(kopf, pos, schl, m, k, tabellen, einst)
                pr = (x.get("preis") or {}).get("preis_einheit") if not (x.get("preis") or {}).get("fehler") else None
            except Exception:   # noqa: BLE001 – Menge nicht rechenbar
                pr = None
            out[vid][m] = pr
            schritt += 1
            if fortschritt is not None:
                fortschritt(schritt, gesamt)
    return out


def _eintrag(v, bg, r, preis, n_bg):
    st, gruende = status(r)
    bgv = fuer_variante(bg, v)
    return dict(id=v["id"], name=v["name"], standard=v.get("standard", False), preis=preis,
                gesamt=preis * n_bg if preis is not None else None, eigen=r.get("eigen") or 0.0,
                fremd=r.get("fremd") or 0.0, einmal=r.get("einmal") or 0.0, zeit_min=r.get("zeit_min") or 0.0,
                gruppen=gruppen_kosten(r, bgv), status=st, gruende=gruende,
                reihenfolge=reihenfolge_pruefen(bg, v), inhalt=inhalt_text(bg, v))


def _abschluss(out):
    basis = next((x["preis"] for x in out if x["id"] == "A"), None)
    for x in out:
        x["diff"] = x["preis"] - basis if x["preis"] is not None and basis is not None else None
        x["diff_pct"] = x["diff"] / basis * 100 if x["diff"] is not None and basis else None
        x["guenstigste"] = False
    ok = [x for x in out if x["preis"] is not None and x["status"] != OFFEN]
    if ok:
        min(ok, key=lambda x: x["preis"])["guenstigste"] = True
    return out


def json_text(bg):
    return json.dumps({k: bg.get(k) for k in ("variante", "varianten") if bg.get(k)}, ensure_ascii=False)
