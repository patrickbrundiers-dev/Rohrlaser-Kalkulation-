"""Enden direkt im Bild bearbeiten (Plan „Jede Kontur bearbeitbar“, Paket P3, Patrick 15.12.2026).
Ohne Oberfläche, damit testbar; Abwicklung (skizze_widget) und 3D (editor_griffe) legen die Griffe nur an ihre Stelle.

Ein Griff sitzt auf der Schnittlinie des Endes in der Abwicklung: (s am Umfang wie skizze.ende_abwicklung, d =
Abstand von der Spitze ins Teil). Er wirkt längs (richtung "d"), am Umfang ("s") oder in beide Richtungen ("sd").
- Gehrung (auch gerade): ein Griff gegenüber der längsten Seite, wie die Schnittebene im 3D (editor_griffe): tan(w) =
  Abstand / Hebel 2 · Ausdehnung; über die Spitze hinaus kippt sie auf die Gegenseite (negativer Winkel).
- Endkontur (endkontur.py): Tiefe an der tiefsten Stelle, Breite am Rand der Kerbe/Zunge, Versatz an ihrer Mitte,
  Radius des Bogens (an der tiefsten Stelle), je Stufe Breite (an ihrer Kante) und Tiefe, je Punkt der Freiform
  beide Werte. Die Maße gelten in der Richtung w der Kontur auf der echten Außenhaut (skizze.rund_ort) – genau so,
  wie endkontur den Verlauf rechnet; der Griff übersetzt nur die Mausstelle in w.
- Gegenrohr/Sattel und Schrägschnitt zweiachsig (Stufe 2 S2, 16.12.2026): Griffe für Gegenrohr-Ø, Winkel zum
  Gegenrohr, Versatz, Drehung (Rundrohr) bzw. Winkel über Höhe und über Breite. Jeder sitzt dort am Umfang, wo sein
  Wert die Schnittkante am stärksten verschiebt; beim Ziehen sucht der Kern den Wert, bei dem die Kante unter der Maus
  liegt (Halbierung über skizze.schnitt_x – dieselbe Kante, die Abwicklung und 3D zeichnen).
- frei_aus(): jedes Ende mit Verlauf (gemessenes komplexes STEP-Ende, jede Endkontur) als „Freiform Abwicklung“
  mit denselben Punkten (vereinfacht bis 0,005 mm), danach Punkt für Punkt bearbeitbar.
Ein nicht gezogenes Ende bleibt unberührt (Rechnung bitgleich)."""
import math

from . import durchdringung as dd, endkontur as ek, rechnen, schneidweg as sw, skizze as sk

RASTER = 0.5            # Maße fangen auf 0,5 mm (Alt = frei, 0,01 mm)
WINKEL_FANG = 15.0
MIN_MASS = 0.5
FREI_TOL = 0.005        # In Freiform-Ende umwandeln: so genau bleibt der Verlauf [mm]
EBENE_FORMEN = (None, "", "gerade", "Gehrung", "Schrägschnitt zweiachsig")
NAMEN = dict(winkel="Gehrung", tiefe="Tiefe t", breite="Breite b", versatz="Versatz", radius="Radius R",
             stufe_b="Stufe {n}: Breite", stufe_t="Stufe {n}: Tiefe", punkt="Punkt {n}",
             gegen_d="Gegenrohr Ø", gegen_winkel="Winkel zum Gegenrohr", gegen_versatz="Versatz",
             gegen_drehung="Drehung", winkel_h="Schräg über Höhe", winkel_b="Schräg über Breite",
             gegen2_d="2. Gegenrohr Ø", gegen2_winkel="2. Gegenrohr Winkel", gegen2_abstand="2. Gegenrohr Abstand")
GEGEN_FELD = dict(gegen_d="d", gegen_winkel="winkel", gegen_versatz="versatz", gegen_drehung="drehung",
                  gegen2_d="d", gegen2_winkel="winkel", gegen2_abstand="abstand")
ZWEI_FELDER = ("winkel_h", "winkel_b")
GRAD_FELDER = ("gegen_winkel", "gegen_drehung", "gegen2_winkel") + ZWEI_FELDER
PROBEN = 72             # Stellen am Umfang, an denen ein Griff sitzen kann
_MIT_VERSATZ = (ek.V_SPITZE, ek.V_KERBE, ek.U_KERBE, ek.U_ZUNGE, ek.S_KURVE, ek.BOGEN_VEX, ek.BOGEN_KAV)
_MIT_BREITE = (ek.V_KERBE, ek.U_KERBE, ek.U_ZUNGE)


def winkel_fangen(w, an=True):
    """Gehrungswinkel beim Ziehen: 1°-Schritte, Vielfache von 15° fangen auf ±2°; 0 … 79,9°."""
    w = max(0.0, min(79.9, w))
    if not an:
        return round(w, 1)
    f = round(w / WINKEL_FANG) * WINKEL_FANG
    return float(min(79.9, f if abs(w - f) <= 2 else round(w)))


def fangen(wert, an=True):
    return round(round(wert / RASTER) * RASTER, 3) if an else round(wert, 2)


def art(e):
    """Was am Ende e im Bild bearbeitbar ist: "gehrung", "kontur", "umriss" (gemessen, erst umwandeln), "gegen"
    (Gegenrohr bzw. Ausklinkung auf Rundrohr), "zwei" (Schrägschnitt zweiachsig) oder None."""
    e = e or {}
    if dd.gegen_lesen(e) or sw._z(e.get("sattel")):
        return "gegen"
    if ek.lesen(e.get("kontur")):
        return "kontur"
    w = abs(sw._z(e.get("winkel")))
    if e.get("umriss") and (not w or w >= 80):
        return "umriss"
    if e.get("form") not in EBENE_FORMEN or w >= 80:
        return None
    if e.get("achse") == sw.ACHSE_ZWEI:
        return "zwei" if sw.gesamtwinkel(e.get("winkel_h"), e.get("winkel_b")) < 80 else None
    return "gehrung"


# ---------------------------------------------------------------------- Hilfen am Umfang
def _w_fn(qs, k):
    """w(s): Lage der Stelle s der Außenhaut in Richtung der Kontur (wie endkontur._verlauf_fn)."""
    r = math.radians(sw._z(k.get("richtung")) % 360)
    sn, cs = math.sin(r), math.cos(r)
    U = qs.umfang

    def w(s):
        (u, v), _ = qs.s_zu_uv(min(s % U, U - 1e-9))
        ur, vr, _ = sk.rund_ort(qs, u, v)
        return ur * sn + vr * cs
    return w


def _s_bei_w(qs, k, wz, n=720):
    """Stelle s, an der w den Wert wz erreicht; von mehreren die, an der sich w am stärksten mit s ändert (Fläche
    statt Eckbogen), bei gleicher die erste. None, wenn wz außerhalb liegt."""
    wf, U = _w_fn(qs, k), qs.umfang
    kand = []
    vor = (0.0, wf(0.0))
    for i in range(1, n + 1):
        s = U * i / n
        w = wf(s)
        s0, w0 = vor
        if (w0 - wz) * (w - wz) <= 0 and abs(w - w0) > 1e-12:
            a, b, wa = s0, s, w0
            for _ in range(40):
                m = (a + b) / 2
                wm = wf(m)
                if (wa - wz) * (wm - wz) <= 0:
                    b = m
                else:
                    a, wa = m, wm
            kand.append((-round(abs(w - w0), 6), (a + b) / 2))
        vor = (s, w)
    return min(kand)[1] if kand else None


def _d_bei(pk, s, U):
    """Abstand d des Verlaufs [[s, d]] an der Stelle s (linear, über die Naht)."""
    if not pk:
        return 0.0
    s %= U
    ring = [(pk[-1][0] - U, pk[-1][1])] + [(a, b) for a, b in pk] + [(pk[0][0] + U, pk[0][1])]
    for (s0, d0), (s1, d1) in zip(ring, ring[1:]):
        if s0 <= s <= s1:
            return d0 + (d1 - d0) * ((s - s0) / (s1 - s0) if s1 > s0 else 0.0)
    return pk[-1][1]


def _bereich(qs, k):
    return ek._wbereich(qs, sw._z(k.get("richtung")) % 360)


def _mitte(k, wmin, wmax):
    return min(max((wmin + wmax) / 2 + sw._z(k.get("versatz")), wmin + 1e-6), wmax - 1e-6)


def _tiefe_w(k, wmin, wmax, n=400):
    """Größte Tiefe der Kontur über den Bereich w (ohne Abtasten der Außenhaut, schnell beim Ziehen)."""
    ws = [wmin + (wmax - wmin) * i / n for i in range(n + 1)] + [w for w, _ in ek._knicke_w(k, wmin, wmax)
                                                                  if wmin <= w <= wmax]
    ds = [ek._roh_w(k, w, wmin, wmax) for w in ws]
    return max(ds) - min(ds) if ds else 0.0


# ---------------------------------------------------------------------- Griffe
def _gehrung_griff(qs, e):
    th = sk._richtung(qs, e)
    ext = qs.ausdehnung(th)
    u, v = -math.sin(math.radians(th)) * ext, -math.cos(math.radians(th)) * ext
    s = sk.uv_zu_s(qs, u, v)
    d = sk.schnitt_x(qs, e, u, v)
    w = sw._z(e.get("winkel"))
    return [dict(feld="winkel", name=NAMEN["winkel"], s=s, d=d, richtung="d", wert=w, abstand=2 * ext)]


def griffe(qs, e):
    """Griffe des Endes e: [{feld, name, s, d, richtung, wert, i}] (leer, wenn nichts im Bild bearbeitbar ist)."""
    a = art(e)
    if a == "gehrung":
        try:
            return _gehrung_griff(qs, e)
        except (ValueError, ZeroDivisionError, TypeError):
            return []
    if a in ("gegen", "zwei"):
        try:
            return _ebene_griffe(qs, e) if a == "zwei" else _gegen_griffe(qs, e)
        except (ValueError, ZeroDivisionError, TypeError):
            return []
    if a != "kontur" or not qs.umfang:
        return []
    k = ek.lesen(e["kontur"])
    pk = ek.umriss(qs, k)
    if not pk:
        return []
    U, typ = qs.umfang, k["typ"]
    out = []

    def griff(feld, s, d, richtung, wert, i=None, n=None):
        name = NAMEN[feld].format(n=n) if n else NAMEN[feld]
        out.append(dict(feld=feld, name=name, s=s % U, d=d, richtung=richtung, wert=wert, i=i))
    if typ == ek.KOMBI:
        return []
    if typ == ek.FREI_S:
        pts = sorted((p[0] % U, abs(p[1])) for p in ek.paare(k.get("punkte")))
        mn = min((p[1] for p in pts), default=0.0)
        for i, (s, d) in enumerate(pts):
            griff("punkt", s, d - mn, "sd", (s, d), i, i + 1)
        return out
    wmin, wmax = _bereich(qs, k)
    mn = min(ek._roh_w(k, w, wmin, wmax) for w in (wmin + (wmax - wmin) * i / 400 for i in range(401)))
    if typ == ek.FREI:
        mitte = (wmin + wmax) / 2
        for i, (x, d) in enumerate(sorted(ek.paare(k.get("punkte")))):
            s = _s_bei_w(qs, k, x + mitte)
            if s is not None:
                griff("punkt", s, d - mn, "sd", (x, d), i, i + 1)
        return out
    if typ == ek.STUFEN:
        pos = wmax
        for i, (b, t) in enumerate(ek.paare(k.get("stufen"))):
            s_m = _s_bei_w(qs, k, max(wmin, pos - b / 2))
            if s_m is not None:
                griff("stufe_t", s_m, abs(t) - mn, "d", abs(t), i, i + 1)
            pos -= b
            s_k = _s_bei_w(qs, k, pos) if wmin < pos < wmax else None
            if s_k is not None:
                griff("stufe_b", s_k, _d_bei(pk, s_k, U), "s", b, i, i + 1)
        return out
    s_t, d_t = max(pk, key=lambda p: (p[1], -p[0]))
    tief_feld = "radius" if typ in (ek.BOGEN_VEX, ek.BOGEN_KAV) and sw._z(k.get("radius")) > 0 else "tiefe"
    griff(tief_feld, s_t, d_t, "d", sw._z(k.get(tief_feld)))
    m = _mitte(k, wmin, wmax)
    if typ in _MIT_BREITE:
        b = sw._z(k.get("breite")) or ((wmax - wmin) / 2 if typ == ek.U_ZUNGE else wmax - wmin)
        s_b = _s_bei_w(qs, k, m + b / 2) if m + b / 2 < wmax else None
        if s_b is not None:
            griff("breite", s_b, _d_bei(pk, s_b, U), "s", b)
    if typ in _MIT_VERSATZ:
        s_m = _s_bei_w(qs, k, m)
        if s_m is not None:
            d_m = _d_bei(pk, s_m, U)
            if math.hypot(s_m - s_t, d_m - d_t) < 3.0:      # Mitte = tiefste Stelle (Kerbe): Griff am Rand des Endes
                d_m = 0.0
            griff("versatz", s_m, d_m, "s", sw._z(k.get("versatz")))
    return out


# ---------------------------------------------------------------------- Gegenrohr und Schrägschnitt zweiachsig
def _gegen(e):
    """Gegenrohr des Endes als neues dict (die alte Ausklinkung sattel = rundes Gegenrohr)."""
    return dict(dd.gegen_lesen(e) or {})


def mit_wert(e, feld, wert):
    """Ende e mit dem neuen Wert des Feldes (Griff S2) – so, wie die Eingabe es speichert."""
    if feld in ZWEI_FELDER:
        n = dict(e, **{feld: wert})
        n["winkel"] = round(sw.gesamtwinkel(n.get("winkel_h"), n.get("winkel_b")), 2)
        return n
    if feld == "gegen_d" and not e.get("gegen"):
        return dict(e, sattel=wert)                 # alte Ausklinkung bleibt Ausklinkung
    g = _gegen(e)
    if feld.startswith("gegen2_"):              # Y-/K-Knoten: Wert des zweiten Gegenrohrs
        z = dict(g.get("zweites") or {})
        z[GEGEN_FELD[feld]] = wert
        g["zweites"] = z
    else:
        g[GEGEN_FELD[feld]] = wert
    return dict(e, gegen=g, sattel=None)


def _wert(e, feld):
    if feld in ZWEI_FELDER:
        return sw._z(e.get(feld))
    g = _gegen(e)
    return sw._z((g.get("zweites") or {}).get(GEGEN_FELD[feld]) if feld.startswith("gegen2_") else
                 g.get(GEGEN_FELD[feld]))


def _d_an(qs, e, s):
    """Schnittkante des Endes e an der Stelle s: d hinter der Spitze (wie Abwicklung und 3D zeichnen)."""
    (u, v), _ = qs.s_zu_uv(s % qs.umfang)
    return sk.schnitt_x(qs, e, u, v)


def _proben(qs):
    U = qs.umfang
    return [U * (i + 0.5) / PROBEN for i in range(PROBEN)]


def _wirkt(qs, e, feld, lo, hi, frei):
    """Stelle s, an der der Wert des Feldes die Kante am stärksten verschiebt (nicht in 'frei' belegt): (s, Steigung)
    oder None; bei gleicher Wirkung die Stelle, an der ein größerer Wert die Kante tiefer ins Teil legt."""
    w = _wert(e, feld)
    h = max(0.5, abs(w) * 0.02)
    a, b = max(lo, w - h), min(hi, w + h)
    if b - a < 1e-9:
        return None
    e0, e1 = mit_wert(e, feld, a), mit_wert(e, feld, b)
    U = qs.umfang
    best = None
    for s in _proben(qs):
        if any(min(abs(s - f), U - abs(s - f)) < U / 16 for f in frei):
            continue
        st = (_d_an(qs, e1, s) - _d_an(qs, e0, s)) / (b - a)
        k = (round(abs(st), 4), st > 0)
        if best is None or k > best[0]:
            best = (k, s, st)
    return (best[1], best[2]) if best and best[0][0] > 1e-6 else None


def _grenzen(qs, e, feld):
    if feld in ZWEI_FELDER:
        return 0.0, 79.9
    if feld in ("gegen_winkel", "gegen2_winkel"):
        return -79.9, 79.9
    if feld == "gegen2_d":
        return 1.0, 2000.0
    if feld == "gegen2_abstand":
        m = 10 * max(qs.B or 0, qs.H or 0, 2 * (qs.r or 0), 10)
        return -m, m
    lo = dd.querschnitt_rohr(qs, _gegen(e).get("lage")).quer + 0.01    # rundes Gegenrohr breiter als das Rohr
    return lo, max(20 * lo, 2000.0)


def _num_griff(qs, e, feld, frei, out):
    lo, hi = _grenzen(qs, e, feld)
    x = _wirkt(qs, e, feld, lo, hi, frei)
    if x is None:
        return
    s, st = x
    frei.append(s)
    out.append(dict(feld=feld, name=NAMEN[feld], s=s, d=_d_an(qs, e, s), richtung="d", wert=_wert(e, feld),
                    lo=lo, hi=hi, steigung=st))


def _ebene_griffe(qs, e):
    """Schrägschnitt zweiachsig: je ein Griff für den Winkel über Höhe und über Breite."""
    out, frei = [], []
    for f in ZWEI_FELDER:
        _num_griff(qs, e, f, frei, out)
    return out


def _gegen_griffe(qs, e):
    """Gegenrohr bzw. Ausklinkung: Winkel, Gegenrohr-Ø (rund), Versatz, Drehung (nur Rundrohr) – siehe Kopf."""
    g = _gegen(e)
    if not (qs.r or e.get("gegen")) or qs.form not in dd.GESCHLOSSEN:
        return []
    if not e.get("gegen") and sw._z(e.get("sattel")) < 2 * qs.r - 1e-9:
        return []                       # Ausklinkung kleiner als das Rohr = gerade (wie die Rechnung, Befund B6)
    out, frei = [], []
    _num_griff(qs, e, "gegen_winkel", frei, out)
    if not sw._z(g.get("t")):
        _num_griff(qs, e, "gegen_d", frei, out)
    z = dd.zweites(g)
    if z:                                       # Y-/K-Knoten: Winkel, Ø, Abstand des zweiten Gegenrohrs
        for f in ("gegen2_winkel",) + (() if sw._z(z.get("t")) else ("gegen2_d",)) + ("gegen2_abstand",):
            _num_griff(qs, e, f, frei, out)
    ds = [(_d_an(qs, e, s), s) for s in _proben(qs)]
    d_max, s_max = max(ds)
    h = qs.umfang / PROBEN                      # tiefste Stelle zwischen den Nachbarn genau suchen
    a_, b_ = s_max - h, s_max + h
    for _ in range(40):
        m1, m2 = a_ + (b_ - a_) / 3, b_ - (b_ - a_) / 3
        if _d_an(qs, e, m1) < _d_an(qs, e, m2):
            a_ = m1
        else:
            b_ = m2
    if _d_an(qs, e, (a_ + b_) / 2) > d_max:
        s_max = ((a_ + b_) / 2) % qs.umfang
        d_max = _d_an(qs, e, s_max)
    if d_max < 1e-6:
        return out
    if qs.r:
        out.append(dict(feld="gegen_drehung", name=NAMEN["gegen_drehung"], s=s_max, d=0.0, richtung="s",
                        wert=sw._z(g.get("drehung"))))
    out.append(dict(feld="gegen_versatz", name=NAMEN["gegen_versatz"], s=s_max, d=d_max / 2 if qs.r else 0.0,
                    richtung="s", wert=sw._z(g.get("versatz")), dyds=_dy_ds(qs, g, s_max)))
    return out


def _quer_gegen(qs, g, s):
    """Lage quer zum Gegenrohr (y der Durchdringung) der Stelle s."""
    (u, v), _ = qs.s_zu_uv(s % qs.umfang)
    return dd._xy(*dd._ins_gegen(u, v, dd.drehung(qs, g)), g.get("lage"))[1]


def _dy_ds(qs, g, s, h=0.5):
    return (_quer_gegen(qs, g, s + h) - _quer_gegen(qs, g, s - h)) / (2 * h)


def _suchen(qs, e, g, ziel):
    """Wert des Feldes, bei dem die Kante an der Stelle des Griffs bei d = ziel liegt (Halbierung)."""
    feld, s = g["feld"], g["s"]
    lo, hi = g["lo"], g["hi"]

    def f(w):
        try:
            return _d_an(qs, mit_wert(e, feld, w), s) - ziel
        except (ValueError, ZeroDivisionError):
            return None
    fa, fb = f(lo), f(hi)
    if fa is None or fb is None or fa * fb > 0:
        w = g["wert"] + (ziel - g["d"]) / g["steigung"] if g.get("steigung") else g["wert"]
        return min(max(w, lo), hi)
    for _ in range(50):
        m = (lo + hi) / 2
        fm = f(m)
        if fm is None:
            break
        if fa * fm <= 0:
            hi = m
        else:
            lo, fa = m, fm
    return (lo + hi) / 2


def _drehung_fangen(w, an=True):
    w = (w + 180) % 360 - 180
    if not an:
        return round(w, 1)
    f = round(w / WINKEL_FANG) * WINKEL_FANG
    return float(f if abs(w - f) <= 2 else round(w))


def _zug_s2(qs, e, g, s_neu, d_neu, an):
    feld = g["feld"]
    U = qs.umfang
    ds = (s_neu - g["s"] + U / 2) % U - U / 2
    if feld == "gegen_drehung":
        # s läuft im Abwicklungssinn (u = r·sin φ, v = r·cos φ), die Drehung von u zu v: gegenläufig (Codex-Befund PR 946)
        phi = -math.degrees(ds / qs.r) if qs.r else 0.0
        wert = _drehung_fangen(g["wert"] + phi, an)
    elif feld == "gegen_versatz":
        wert = fangen(g["wert"] + ds * (g.get("dyds") or 1.0), an)
    else:
        w = _suchen(qs, e, g, max(0.0, d_neu))
        if feld in GRAD_FELDER:
            wert = math.copysign(winkel_fangen(abs(w), an), w)
        else:
            wert = max(g["lo"], fangen(w, an))
    n = mit_wert(e, feld, wert)
    if feld in ZWEI_FELDER:
        aend = dict(winkel=n["winkel"], winkel_h=sw._z(n.get("winkel_h")), winkel_b=sw._z(n.get("winkel_b")))
    elif feld == "gegen_d" and not e.get("gegen"):
        aend = dict(sattel=n["sattel"])
    else:
        aend = dict(gegen=n["gegen"], sattel=None)
    einheit = "°" if feld in GRAD_FELDER else " mm"
    return aend, f"{g['name']} {rechnen.zahl(wert, 1)}{einheit}"


# ---------------------------------------------------------------------- Ziehen
def zug(qs, e, g, s_neu, d_neu, an=True):
    """Neue Werte, wenn der Griff g an die Stelle (s_neu, d_neu) gezogen wird: (Änderung des Endes, Text).
    Änderung: {"winkel": w} (mit Vorzeichen: < 0 = auf die Gegenseite gekippt), {"kontur": neue Kontur}, beim
    Schrägschnitt zweiachsig {"winkel", "winkel_h", "winkel_b"}, beim Gegenrohr {"gegen", "sattel": None} bzw. bei der
    Ausklinkung {"sattel": Ø}."""
    if g["feld"] in NAMEN and (g["feld"] in GEGEN_FELD or g["feld"] in ZWEI_FELDER):
        return _zug_s2(qs, e, g, s_neu, d_neu, an)
    dd_ = d_neu - g["d"]
    if g["feld"] == "winkel":
        alt = math.tan(math.radians(g["wert"])) * g["abstand"]
        w = math.degrees(math.atan2(alt + dd_, g["abstand"]))
        w = math.copysign(winkel_fangen(abs(w), an), w)
        text = (f"Gehrung {rechnen.zahl(abs(w), 1)}°" + (" (andersherum)" if w < 0 else "")) if w else "gerade"
        return dict(winkel=w), text
    k = dict(ek.lesen(e["kontur"]))
    U = qs.umfang
    feld = g["feld"]
    if k["typ"] == ek.FREI_S:
        pts = sorted([p[0] % U, abs(p[1])] for p in ek.paare(k.get("punkte")))
        s1 = round(s_neu % U, 3) if not an else fangen(s_neu % U)
        d1 = max(0.0, fangen(g["wert"][1] + dd_, an))
        pts[g["i"]] = [s1, d1]
        k["punkte"] = [[round(a, 3), round(b, 3)] for a, b in pts]
        return dict(kontur=k), f"{g['name']}: s {rechnen.zahl(s1, 2)} · d {rechnen.zahl(d1, 2)} mm"
    wmin, wmax = _bereich(qs, k)
    w_neu = _w_fn(qs, k)(s_neu)
    if k["typ"] == ek.FREI:
        pts = sorted([a, b] for a, b in ek.paare(k.get("punkte")))
        x1 = fangen(w_neu - (wmin + wmax) / 2, an)
        d1 = max(0.0, fangen(g["wert"][1] + dd_, an))
        pts[g["i"]] = [x1, d1]
        k["punkte"] = [[round(a, 3), round(b, 3)] for a, b in pts]
        return dict(kontur=k), f"{g['name']}: w {rechnen.zahl(x1, 2)} · d {rechnen.zahl(d1, 2)} mm"
    if k["typ"] == ek.STUFEN:
        st = [[b, t] for b, t in ek.paare(k.get("stufen"))]
        i = g["i"]
        if feld == "stufe_b":
            pos = wmax - sum(b for b, _ in st[:i])
            st[i][0] = max(MIN_MASS, fangen(pos - w_neu, an))
            wert = st[i][0]
        else:
            st[i][1] = max(0.0, fangen(g["wert"] + dd_, an))
            wert = st[i][1]
        k["stufen"] = [[round(b, 3), round(t, 3)] for b, t in st]
        return dict(kontur=k), f"{g['name']} {rechnen.zahl(wert, 2)} mm"
    if feld == "versatz":
        wert = fangen(min(max(w_neu, wmin), wmax) - (wmin + wmax) / 2, an)
    elif feld == "breite":
        wert = max(MIN_MASS, fangen(2 * abs(w_neu - _mitte(k, wmin, wmax)), an))
    elif feld == "tiefe":
        ziel = max(0.0, g["d"] + dd_)
        t0 = abs(sw._z(k.get("tiefe")))
        d0 = _tiefe_w(k, wmin, wmax)
        wert = max(0.0, fangen(t0 * ziel / d0 if d0 > 1e-9 and t0 > 0 else ziel, an))
    else:                                       # Radius des Bogens: Tiefe an der tiefsten Stelle folgt der Maus
        wert = _radius_fuer(k, wmin, wmax, max(1e-3, g["d"] + dd_), an)
    k[feld] = wert if wert else None
    k = {a: b for a, b in k.items() if b is not None}
    return dict(kontur=k), f"{g['name']} {rechnen.zahl(wert, 2)} mm"


def _radius_fuer(k, wmin, wmax, ziel, an):
    """Radius des Bogens, bei dem die Kontur die Tiefe ziel hat (größerer Radius = flacher)."""
    def tiefe_bei(r):
        return _tiefe_w(dict(k, radius=r), wmin, wmax)
    lo, hi = (wmax - wmin) / 2 + 1e-3, max(sw._z(k.get("radius")), (wmax - wmin)) * 2
    for _ in range(60):
        if tiefe_bei(hi) <= ziel:
            break
        hi *= 2
    if tiefe_bei(lo) <= ziel:
        return max(MIN_MASS, fangen(lo, an))
    for _ in range(50):
        m = (lo + hi) / 2
        if tiefe_bei(m) > ziel:
            lo = m
        else:
            hi = m
    return max(MIN_MASS, fangen((lo + hi) / 2, an))


def gehrung_eingabe(qs, e, w):
    """Ende e mit Gehrung w (Vorzeichen wie zug) für die Vorschau beim Ziehen: andersherum = längste Seite + 180°."""
    neu = dict(e or {}, winkel=abs(w))
    if w < 0:
        neu["richtung"] = (sk._richtung(qs, e or {}) + 180.0) % 360
    return neu


# ---------------------------------------------------------------------- Punkte der Freiform
def punkte_anzahl(e):
    k = ek.lesen((e or {}).get("kontur"))
    return len(ek.paare(k.get("punkte"))) if k and k["typ"] in (ek.FREI, ek.FREI_S) else 0


def punkt_geloescht(e, i):
    """Kontur ohne Punkt i (Freiform, Freiform Abwicklung; mindestens 2 bleiben) oder None."""
    k = dict(ek.lesen(e["kontur"]))
    pts = sorted([a, b] for a, b in ek.paare(k.get("punkte")))
    if len(pts) <= 2 or not 0 <= i < len(pts):
        return None
    del pts[i]
    k["punkte"] = pts
    return k


def naht_paar(qs, e, pk):
    """Freiform Abwicklung am geschlossenen Rohr: der Abschnitt vom letzten zum ersten Punkt über die Naht
    0/Umfang zählt mit (Codex-Prüfung PR 929). pk: Punkte nach s sortiert; -> (letzter, erster, s der Mitte) oder None."""
    k = ek.lesen((e or {}).get("kontur"))
    if not k or k["typ"] != ek.FREI_S or len(pk) < 2 or sk._offen(qs):
        return None
    return pk[-1], pk[0], ((pk[-1][0] + pk[0][0] + qs.umfang) / 2) % qs.umfang


def punkt_eingefuegt(qs, e, s):
    """Kontur mit neuem Punkt an der Stelle s auf dem jetzigen Verlauf (die Form bleibt) oder None."""
    k = dict(ek.lesen(e["kontur"]))
    if k["typ"] not in (ek.FREI, ek.FREI_S):
        return None
    U = qs.umfang
    pk = ek.umriss(qs, k)
    pts = sorted([a, b] for a, b in ek.paare(k.get("punkte")))
    if k["typ"] == ek.FREI_S:
        mn = min((abs(b) for _, b in pts), default=0.0)
        neu = [round(s % U, 3), round(_d_bei(pk, s, U) + mn, 3)]
    else:
        wmin, wmax = _bereich(qs, k)
        x = _w_fn(qs, k)(s) - (wmin + wmax) / 2
        neu = [round(x, 3), round(ek._roh_w(k, x + (wmin + wmax) / 2, wmin, wmax), 3)]
    if any(abs(p[0] - neu[0]) < 0.01 for p in pts):
        return None
    k["punkte"] = sorted(pts + [neu])
    return k


def _vereinfacht(pts, tol):
    """Douglas-Peucker auf dem offenen Zug [(s, d)]: Punkte, die höchstens tol vom Zug abweichen, fallen weg."""
    if len(pts) < 3:
        return list(pts)
    behalten = [False] * len(pts)
    behalten[0] = behalten[-1] = True
    stapel = [(0, len(pts) - 1)]
    while stapel:
        a, b = stapel.pop()
        (s0, d0), (s1, d1) = pts[a], pts[b]
        bester, ab = None, tol
        for i in range(a + 1, b):
            s, d = pts[i]
            if s1 > s0:                         # senkrecht in d (Abstand vom Ende ist das Maß)
                f = d0 + (d1 - d0) * (s - s0) / (s1 - s0)
            else:
                f = d0
            x = abs(d - f)
            if x > ab:
                bester, ab = i, x
        if bester is not None:
            behalten[bester] = True
            stapel += [(a, bester), (bester, b)]
    return [p for p, k in zip(pts, behalten) if k]


OFFEN_RAND = 1e-4                  # offenes Profil: Endpunkt bei s = Umfang so knapp davor [mm]


def frei_moeglich(qs, e):
    """Lässt sich das Ende als „Freiform Abwicklung“ bearbeiten (gemessenes Ende, Endkontur außer Freiform
    Abwicklung)?"""
    a = art(e)
    if a == "umriss":
        return bool(qs.umfang)
    k = ek.lesen((e or {}).get("kontur")) if a == "kontur" else None
    return bool(k and k["typ"] != ek.FREI_S)


def frei_aus(qs, e):
    """Ende als Freiform Abwicklung: ({"kontur": …}, Abweichung [mm]) oder (None, Fehlertext). Der Verlauf ist der
    jetzige (gemessen bzw. aus der Kontur), vereinfacht bis FREI_TOL; Spitze bleibt bei 0."""
    if not frei_moeglich(qs, e):
        return None, "Dieses Ende hat keinen Verlauf zum Umwandeln."
    U = qs.umfang
    liste = sk.ende_umriss_von(qs, e) if art(e) == "kontur" else e.get("umriss")
    offen = sk._offen(qs)
    roh = [(float(p[0]), float(p[1])) for p in (liste or ()) if p is not None]
    if offen:
        # offenes Profil: s = 0 und s = Umfang sind die beiden Schenkelenden (skizze._ende_umriss verbindet sie
        # nicht); das Ende bei s = Umfang bleibt als eigener Punkt knapp davor, sonst liefe der letzte Abschnitt
        # zum ersten Punkt zurück (Codex-Prüfung PR 929)
        pts = sorted((min(max(s, 0.0), U - OFFEN_RAND), d) for s, d in roh)
        if pts and pts[0][0] > 0:
            pts.insert(0, (0.0, pts[0][1]))
        if pts and pts[-1][0] < U - OFFEN_RAND:
            pts.append((U - OFFEN_RAND, pts[-1][1]))
    else:
        pts = sorted((s % U, d) for s, d in roh if s < U - 1e-9)
    if len(pts) < 2:
        return None, "Dieses Ende hat keinen Verlauf zum Umwandeln."
    mn = min(d for _, d in pts)
    if mn > 0.01:                       # Freiform beginnt an der Spitze: das Ende läge sonst um mn verschoben
        return None, f"Der Verlauf beginnt {rechnen.zahl(mn, 2)} mm hinter dem Teilende."
    pts = [(s, d - mn) for s, d in pts]
    if offen:                           # beide Schenkelenden bleiben Punkte
        vk = _vereinfacht(pts, FREI_TOL)
    else:
        # zu und durch die Naht: erster Punkt am Ende noch einmal, damit der letzte Abschnitt mit vereinfacht wird
        zug_ = pts + [(pts[0][0] + U, pts[0][1])]
        vk = _vereinfacht(zug_, FREI_TOL)[:-1]
    k = dict(typ=ek.FREI_S, punkte=[[round(s, 6), round(d, 4)] for s, d in vk])      # steile Flanken: s genau
    neu = ek.umriss(qs, k) or []
    ab = max((abs(_d_bei(neu, s, U) - d) for s, d in pts), default=0.0)
    return dict(kontur=k), round(ab, 4)
