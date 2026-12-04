"""Unterarten von Dreh-, Fräs- und Kantteilen (A-2026-007 P3, Konzept Kapitel 2.2/2.3; Patrick 03.12.2026, E1-E7).

Nur Lesen aus vorhandenen Kennwerten der Messung (Spalte drehfraes: durchmesser_liste, innen, laenge, kennwerte
aussen/innen/querbohrungen, merkmale; Spalte blech: abwicklung kantungen/mehrachsig). Keine neue Messung, die Art
(Messart) bleibt unverändert: die Unterart steht in „Klasse – Unterart“, im Fenster Klassifizierung und im Tooltip.

Drehteil (Regeln Konzept 2.3, Toleranzen unten):
- Flansch: L ≤ 0,3 × D, Bohrung mittig und Lochkreis aus ≥ 3 gleichen Achsbohrungen. Ring: L ≤ 0,3 × D, eine
  Bohrung, kein Lochkreis. Beide **mehrdeutig** (auch als Laserteil aus Blech denkbar): die Art bleibt wie gemessen,
  der Zustand sagt „mehrdeutig“.
- Bundbuchse: Bund am Ende (Ø ≥ 1,3 × Schaft-Ø, Länge ≤ 0,5 × Schaft-Ø) mit Bohrung; Drehbund: Bund mittig (beidseitig
  kleinerer Ø) oder am Ende, ohne Bohrung.
- Buchse/Hülse: ein Außen-Ø, ein Innen-Ø, L ≤ 3 × D. Welle: ein Außen-Ø, ohne Bohrung, L ≥ 2 × D. Stufenwelle: ≥ 2
  Außen-Ø nacheinander nur zu- bzw. abnehmend.
- sonst „Drehteil allgemein“. Querbohrung, Schlüsselfläche, Gewinde ändern die Unterart nicht.

Frästeil: Winkelblock (dickes L/U/T aus dem Vollen), Platte mit Taschen (Absatz/Tasche, Höhe ≤ ¼ der Breite),
Fräsblock (Absatz/Tasche oder Bohrungen aus mehreren Richtungen), sonst „Frästeil allgemein“; Maße nur aus dem
Hüllquader: „Frästeil (Näherung)“.

Kantteil: Sonderkantteil bei Biegungen um mehrere Achsen, sonst Kantteil. Blech: runde Scheibe mit einer Bohrung =
Ring, mit Mittelbohrung und Lochkreis = Flansch (beide mehrdeutig, die Messung nennt sie heute Blech), sonst „Blech
eben“.
"""
import json

FLACH = 0.3                 # Flansch/Ring: Länge ≤ FLACH × Ø
BUND_D = 1.3                # Bund: Ø ≥ BUND_D × Schaft-Ø
BUND_L = 0.5                # Bund am Ende: Länge ≤ BUND_L × Schaft-Ø
BUCHSE_L = 3.0              # Buchse: L ≤ BUCHSE_L × Ø
WELLE_L = 2.0               # Welle: L ≥ WELLE_L × Ø
LOCHKREIS_MIN = 3           # so viele gleiche Achsbohrungen = Lochkreis
TOL = 0.1                   # mm: gleiche Durchmesser

DREHTEIL, FRAESTEIL = "Drehteil", "Frästeil"
FLANSCH, RING = "Flansch", "Ring"
MEHRDEUTIG = {FLANSCH: "Laserteil aus Blech oder Drehteil", RING: "Laserteil aus Blech oder Drehteil"}


def _json(x):
    if isinstance(x, dict):
        return x
    try:
        d = json.loads(x) if x else {}
    except (TypeError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _lochkreis(kw):
    """Gleiche Achsbohrungen (parallel zur Drehachse, außermittig) – Anzahl der häufigsten Größe."""
    axial = [round(_f(b.get("d")), 1) for b in kw.get("querbohrungen") or () if b.get("axial")]
    return max((axial.count(d) for d in set(axial)), default=0)


def _bund(aussen, laenge):
    """(Bund mittig, Bund am Ende) aus den Außenabschnitten [{d, l, z}] (z aufsteigend)."""
    ds = [_f(a.get("d")) for a in aussen]
    mitte = any(ds[i] > ds[i - 1] + TOL and ds[i] > ds[i + 1] + TOL for i in range(1, len(ds) - 1))
    ende = False
    for i, j in ((0, 1), (len(ds) - 1, len(ds) - 2)):
        if len(ds) >= 2 and 0 <= j < len(ds):
            schaft = ds[j]
            if schaft > 0 and ds[i] >= BUND_D * schaft and _f(aussen[i].get("l")) <= BUND_L * schaft + TOL:
                ende = True
    return mitte, ende


def drehteil(d):
    """Unterart eines Drehteils aus den Messdaten d (drehfraes-JSON)."""
    kw = d.get("kennwerte") or {}
    aussen = kw.get("aussen") or [dict(d=x) for x in d.get("durchmesser_liste") or ()]
    durchm = _f(d.get("durchmesser")) or max((_f(a.get("d")) for a in aussen), default=0.0)
    laenge, innen = _f(d.get("laenge")), _f(d.get("innen")) > 0 or bool(kw.get("innen"))
    if durchm <= 0 or laenge <= 0:
        return "Drehteil allgemein"
    if laenge <= FLACH * durchm + TOL and innen:
        return FLANSCH if _lochkreis(kw) >= LOCHKREIS_MIN else RING
    ds = sorted({round(_f(a.get("d")), 1) for a in aussen})
    mitte, ende = _bund(aussen, laenge)
    if (mitte or ende) and innen:
        return "Bundbuchse" if ende else "Drehteil allgemein"
    if mitte or ende:
        return "Drehbund"
    if len(ds) <= 1 and innen and laenge <= BUCHSE_L * durchm + TOL:
        return "Buchse/Hülse"
    if len(ds) <= 1 and not innen and laenge >= WELLE_L * durchm - TOL:
        return "Welle"
    folge = [_f(a.get("d")) for a in aussen]
    if len(ds) >= 2 and not innen and (all(b >= a - TOL for a, b in zip(folge, folge[1:]))
                                       or all(b <= a + TOL for a, b in zip(folge, folge[1:]))):
        return "Stufenwelle"
    return "Drehteil allgemein"


def fraesteil(d):
    """Unterart eines Frästeils aus den Messdaten d (drehfraes-JSON)."""
    merk = [str(x) for x in d.get("merkmale") or ()]
    if any("Hüllquader" in x or x == "von Hand gewählt" for x in merk):
        return "Frästeil (Näherung)"
    if any("dicker Wand" in x for x in merk):
        return "Winkelblock"
    tasche = "Absatz/Tasche" in merk
    hoehe, breite = _f(d.get("hoehe")), _f(d.get("breite"))
    if tasche and breite > 0 and hoehe <= breite / 4:
        return "Platte mit Taschen"
    if tasche or "Bohrungen aus mehreren Richtungen" in merk:
        return "Fräsblock"
    return "Frästeil allgemein"


def blech_eben(blech):
    """Unterart eines ebenen Blechs: runde Scheibe mit einer Bohrung = Ring, mit Mittelbohrung und Lochkreis
    (≥ 3 gleiche Bohrungen) = Flansch (beide mehrdeutig zum Drehteil), sonst „Blech eben“."""
    b = _json(blech)
    d, breite, umfang = _f(b.get("laenge")), _f(b.get("breite")), _f(b.get("umfang_aussen"))
    rund = d > 0 and abs(d - breite) <= 0.5 and abs(umfang - 3.141592653589793 * d) <= 0.01 * umfang
    bohr = {round(_f(k), 1): int(_f(v)) for k, v in (b.get("bohrungen") or {}).items()} \
        if isinstance(b.get("bohrungen"), dict) else {}
    if not rund or not bohr or _f(b.get("dicke")) > FLACH * d or int(_f(b.get("innen"))) != sum(bohr.values()):
        return "Blech eben"
    if sum(bohr.values()) == 1:
        return RING
    gross = max(bohr)
    if bohr[gross] == 1 and any(n >= LOCHKREIS_MIN for k, n in bohr.items() if k != gross):
        return FLANSCH
    return "Blech eben"


def kantteil(blech):
    """Unterart eines Kantteils aus der Spalte blech (JSON)."""
    abw = (_json(blech).get("abwicklung") or {}) if blech else {}
    if isinstance(abw, dict) and abw.get("mehrachsig"):
        return "Sonderkantteil"
    return "Kantteil"


def unterart(m):
    """Unterart der Messung m (Messwert-dict) oder '' (dann gilt die Profilform)."""
    form = m.get("profilform") or m.get("bauteiltyp") or ""
    if form == "Blech gekantet":
        return kantteil(m.get("blech"))
    if form == "Blech":
        return blech_eben(m.get("blech"))
    d = _json(m.get("drehfraes")) if form in (DREHTEIL, FRAESTEIL, "") else {}
    if d.get("art") == DREHTEIL:
        return drehteil(d)
    if d.get("art") == FRAESTEIL:
        return fraesteil(d)
    return form
