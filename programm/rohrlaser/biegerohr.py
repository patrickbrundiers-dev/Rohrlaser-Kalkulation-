"""Biegerohre (Plan S9): gestreckte Länge, Biegezonen und Biegedaten aus der STEP-Messung (STEP-JSON 1.15, Block
'biegerohr'; step_messung/step_biegerohr.py).

Die Messung liefert die Mittellinie aus Geraden und Bögen (Länge, Radius, Winkel) und die Konturen mit ihrer Lage
auf der Mittellinie. Das Programm rechnet die gestreckte Länge mit dem Faktor der neutralen Faser (Einstellung
'biegerohr_faktor', 1,0 = Rohrmitte):  gestreckte Länge = Σ Geraden + Faktor × Σ (Radius × Winkel).
Konturen und Enden werden auf das gestreckte Rohr umgerechnet (in einem Bogen anteilig). Der Block steht in
positionen.technik unter 'biegerohr' (mit dem Faktor), so bleiben Skizze, Teile-Editor und Prüfung beim Teil."""
import json
import math

from .stammdaten import ZUSATZ_BIEGEN  # noqa: F401  (Zusatzarbeit je Biegung)

FAKTOR = 1.0            # Vorgabe Faktor neutrale Faser


def lesen(x):
    """Block 'biegerohr' aus Messwert (JSON-Text), technik (dict oder JSON) oder None."""
    if isinstance(x, str):
        try:
            x = json.loads(x) if x else None
        except ValueError:
            return None
    if isinstance(x, dict) and "biegerohr" in x and "elemente" not in x:
        x = x.get("biegerohr")
    return x if isinstance(x, dict) and isinstance(x.get("elemente"), list) and x["elemente"] else None


def _f(br, faktor=None):
    if faktor is None:
        faktor = br.get("faktor", FAKTOR)
    try:
        faktor = float(faktor)
    except (TypeError, ValueError):
        faktor = FAKTOR
    return faktor if faktor > 0 else FAKTOR


def gestreckt(s, br, faktor=None):
    """Lage s auf der Mittellinie -> Lage x am gestreckten Rohr [mm]."""
    f = _f(br, faktor)
    x = 0.0
    for e in br["elemente"]:
        s0, s1 = float(e["s0"]), float(e["s1"])
        k = f if e["art"] == "bogen" else 1.0
        if s <= s1 + 1e-9:
            return x + k * max(0.0, s - s0)
        x += k * (s1 - s0)
    return x + (s - float(br["elemente"][-1]["s1"]))


def laenge(br, faktor=None):
    """Gestreckte Länge [mm]."""
    return gestreckt(float(br["elemente"][-1]["s1"]), br, faktor)


def biegungen(br, faktor=None):
    """Bögen am gestreckten Rohr: [{nr, x0, x1, winkel, radius, drehung, gerade (davor)}] (x ab Ende A)."""
    lra = [z for z in br.get("lra") or () if z.get("winkel")]
    out = []
    for e in br["elemente"]:
        if e["art"] != "bogen":
            continue
        z = lra[len(out)] if len(out) < len(lra) else {}
        out.append(dict(nr=len(out) + 1, x0=gestreckt(float(e["s0"]), br, faktor),
                        x1=gestreckt(float(e["s1"]), br, faktor), winkel=float(e.get("winkel") or 0),
                        radius=float(e.get("radius") or 0), drehung=float(z.get("drehung") or 0),
                        gerade=float(z.get("gerade") or 0)))
    return out


def geraden_zwischen(br):
    """Geraden zwischen zwei Biegungen: [(nr der Biegung davor, Länge)] (am Anfang und Ende nicht)."""
    el = br["elemente"]
    boegen = [i for i, e in enumerate(el) if e["art"] == "bogen"]
    out = []
    for n, (i, j) in enumerate(zip(boegen, boegen[1:]), start=1):
        out.append((n, sum(float(e["laenge"]) for e in el[i + 1:j] if e["art"] == "gerade")))
    return out


def in_zone(x0, x1, br, faktor=None, abstand=0.0):
    """Nummern der Biegungen, deren Zone (± abstand) der Bereich x0..x1 am gestreckten Rohr berührt."""
    return [b["nr"] for b in biegungen(br, faktor) if x1 > b["x0"] - abstand + 1e-6 and x0 < b["x1"] + abstand - 1e-6]


def _zahl(x, n=1):
    t = f"{round(float(x), n):.{n}f}".replace(".", ",")
    return t[:-2] if t.endswith(",0") else t


def lra_zeilen(br):
    """Biegedaten als Textzeilen: 'B1: L 200 · R 0° · A 90° · Radius 80' und zuletzt 'Ende: L 100'."""
    out = []
    for i, z in enumerate(br.get("lra") or (), start=1):
        if z.get("winkel"):
            out.append(f"B{i}: L {_zahl(z['gerade'])} · R {_zahl(z['drehung'])}° · A {_zahl(z['winkel'])}° · "
                       f"Radius {_zahl(z.get('radius') or 0)}")
        else:
            out.append(f"Ende: L {_zahl(z['gerade'])}")
    return out


def xyz_zeilen(br):
    """Eckpunkte des Tangentenzugs: 'P1: 0 / 0 / 0' …"""
    return [f"P{i}: " + " / ".join(_zahl(v) for v in p) for i, p in enumerate(br.get("xyz") or (), start=1)]


def kurz(br, faktor=None):
    """z. B. '2 Biegungen, gestreckt 638,5 mm (Mittellinie 638,5 mm, Faktor 1)'."""
    n = len(biegungen(br, faktor))
    return (f"{n} Biegung{'en' if n != 1 else ''}, gestreckt {_zahl(laenge(br, faktor))} mm (Mittellinie "
            f"{_zahl(br.get('mittellinie') or laenge(br, 1.0))} mm, Faktor {_zahl(_f(br, faktor), 3)})")


def technik_umrechnen(eing, br, faktor):
    """Eingaben des Schneidweg-Rechners (aus der Messung, x = Lage auf der Mittellinie) auf das gestreckte Rohr
    umrechnen und den Block 'biegerohr' mit dem Faktor anhängen. Ändert eing."""
    for k in eing.get("konturen") or ():
        if k.get("x") is not None:
            k["x"] = round(gestreckt(float(k["x"]), br, faktor), 1)
    eing["biegerohr"] = dict(br, faktor=_f(br, faktor))
    return eing


# ---------------------------------------------------------------------- 3D: gestrecktes Modell biegen (S6)
# Plan „Jede Kontur im Editor bearbeitbar“, Stufe 2, Paket S6 (Patrick 16.12.2026, E5): der Rohr-Editor zeigt ein
# Biegerohr im 3D aus den Eingaben (gerade gebaut wie jedes Rundrohr, dann entlang der Mittellinie gebogen), damit
# die Griffe auf dem gebogenen Rohr sitzen. Koordinaten wie die Messung (step_biegerohr): Ursprung Mitte Ende A,
# Z = Richtung am Anfang, X = Innenseite der ersten Biegung (Winkel 0° am Umfang), Y = Z × X (90°).
BOGEN_TEIL = 3.0            # °: so fein wird ein Bogen geteilt (Dreiecke, Linien)


def _v_add(a, b, k=1.0):
    return (a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2])


def _v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _v_kreuz(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _v_einheit(a):
    n = math.sqrt(_v_dot(a, a)) or 1.0
    return (a[0] / n, a[1] / n, a[2] / n)


def _v_drehen(v, k, w):
    c, s = math.cos(w), math.sin(w)
    kv, d = _v_kreuz(k, v), _v_dot(k, v) * (1 - c)
    return tuple(v[i] * c + kv[i] * s + k[i] * d for i in range(3))


class Mittellinie:
    """Mittellinie aus dem Tangentenzug 'xyz' und den Radien der Bögen: stuecke [(s0, s1, art, p0, t0, n0, achse,
    mitte, radius)], ort(s) -> (Punkt, Tangente, Richtung 0°)."""

    def __init__(self, br):
        pts = [tuple(float(c) for c in p) for p in br.get("xyz") or ()]
        radien = [float(e.get("radius") or 0) for e in br["elemente"] if e["art"] == "bogen"]
        if len(pts) < 2:
            raise ValueError("Biegerohr ohne Tangentenzug")
        self.stuecke = []
        d = [_v_einheit(_v_sub(pts[i + 1], pts[i])) for i in range(len(pts) - 1)]
        s, p, t = 0.0, pts[0], d[0]
        n = (1.0, 0.0, 0.0)
        n = _v_einheit(_v_sub(n, tuple(_v_dot(n, t) * c for c in t)))
        for i in range(1, len(pts) - 1):
            r = radien[i - 1] if i - 1 < len(radien) else 0.0
            th = math.acos(max(-1.0, min(1.0, _v_dot(d[i - 1], d[i]))))
            k = r * math.tan(th / 2) if th > 1e-9 else 0.0
            a = _v_add(pts[i], d[i - 1], -k)
            lg = math.dist(p, a)
            self.stuecke.append((s, s + lg, "gerade", p, t, n, None, None, 0.0))
            s += lg
            if th > 1e-9 and r > 0:
                quer = _v_einheit(_v_sub(d[i], tuple(_v_dot(d[i], d[i - 1]) * c for c in d[i - 1])))
                achse = _v_einheit(_v_kreuz(d[i - 1], d[i]))
                mitte = _v_add(a, quer, r)
                self.stuecke.append((s, s + r * th, "bogen", a, d[i - 1], n, achse, mitte, r))
                s += r * th
                n = _v_einheit(_v_drehen(n, achse, th))
            p, t = _v_add(pts[i], d[i], k), d[i]
        lg = math.dist(p, pts[-1])
        self.stuecke.append((s, s + lg, "gerade", p, t, n, None, None, 0.0))
        self.laenge = s + lg

    def ort(self, s):
        for s0, s1, art, p0, t0, n0, achse, mitte, r in self.stuecke:
            if s <= s1 + 1e-9 or (s0, s1) == self.stuecke[-1][:2]:
                ds = s - s0
                if art == "gerade":
                    return _v_add(p0, t0, ds), t0, n0
                w = ds / r
                return (_v_add(mitte, _v_drehen(_v_sub(p0, mitte), achse, w)), _v_drehen(t0, achse, w),
                        _v_drehen(n0, achse, w))
        raise ValueError("leere Mittellinie")


def mittellinie_s(x, br, faktor=None):
    """Lage x am gestreckten Rohr -> Lage s auf der Mittellinie (Umkehrung von gestreckt)."""
    f = _f(br, faktor)
    s = 0.0
    for e in br["elemente"]:
        s0, s1 = float(e["s0"]), float(e["s1"])
        k = f if e["art"] == "bogen" else 1.0
        lg = k * (s1 - s0)
        if x <= lg + 1e-9:
            return s0 + x / k
        x -= lg
        s = s1
    return s + x


def schnitte_x(br, faktor=None):
    """Lagen x am gestreckten Rohr, an denen Dreiecke und Linien geteilt werden: Grenzen der Bögen und Teilung je
    BOGEN_TEIL Grad im Bogen."""
    out = []
    for b in biegungen(br, faktor):
        n = max(1, math.ceil(abs(b["winkel"]) / BOGEN_TEIL))
        out += [b["x0"] + (b["x1"] - b["x0"]) * i / n for i in range(n + 1)]
    return sorted(set(round(x, 6) for x in out))


class Biegung:
    """Abbildung gestrecktes Modell (Koordinaten des Editors (−u, v, x)) -> gebogenes Rohr (Koordinaten der
    Messung)."""

    def __init__(self, br, faktor=None):
        self.br, self.faktor = br, faktor
        self.ml = Mittellinie(br)
        self.x_teil = schnitte_x(br, faktor)

    def rahmen(self, x):
        p, t, n = self.ml.ort(mittellinie_s(x, self.br, self.faktor))
        return p, t, n, _v_kreuz(t, n)

    def punkt(self, q):
        """(X, Y, Z) des geraden Modells: Z = Lage am gestreckten Rohr, Y = v (0°), −X = u (90°)."""
        p, t, n, q90 = self.rahmen(q[2])
        return _v_add(_v_add(p, n, q[1]), q90, -q[0])

    def richtung(self, q, d):
        """Richtung d (z. B. Normale) an der Stelle q des geraden Modells, gebogen."""
        _, t, n, q90 = self.rahmen(q[2])
        return _v_add(_v_add(tuple(d[2] * c for c in t), n, d[1]), q90, -d[0])


def _teilen_linie(zug, x_teil):
    """Linienzug [(X, Y, Z), …] an den Lagen x_teil (Z) unterteilen."""
    out = []
    for a, b in zip(zug, zug[1:]):
        out.append(a)
        lo, hi = sorted((a[2], b[2]))
        zw = [z for z in x_teil if lo + 1e-6 < z < hi - 1e-6]
        if b[2] < a[2]:
            zw = zw[::-1]
        for z in zw:
            f = (z - a[2]) / (b[2] - a[2])
            out.append(tuple(a[i] + (b[i] - a[i]) * f for i in range(3)))
    out.append(zug[-1])
    return out


def _teilen_dreieck(tri, x_teil):
    """Dreieck [(X, Y, Z)×3] an den Ebenen Z = x_teil zerschneiden: Liste von Dreiecken (Nachbarn werden an
    denselben Ebenen geteilt, es entstehen keine Spalten)."""
    zs = [p[2] for p in tri]
    ebenen = [z for z in x_teil if min(zs) + 1e-6 < z < max(zs) - 1e-6]
    if not ebenen:
        return [tri]
    teile = [list(tri)]
    for z in ebenen:
        neu = []
        for poly in teile:
            unten, oben = [], []
            for i, a in enumerate(poly):
                b = poly[(i + 1) % len(poly)]
                (unten if a[2] <= z else oben).append(a)
                if (a[2] - z) * (b[2] - z) < 0:
                    f = (z - a[2]) / (b[2] - a[2])
                    c = tuple(a[k] + (b[k] - a[k]) * f for k in range(3))
                    unten.append(c)
                    oben.append(c)
            neu += [x for x in (unten, oben) if len(x) >= 3]
        teile = neu
    return [(poly[0], poly[i], poly[i + 1]) for poly in teile for i in range(1, len(poly) - 1)]


def netz_biegen(netz, br, faktor=None):
    """Netz des geraden Modells (rohr3d.netz, Länge = gestreckt) auf das gebogene Rohr abbilden: Dreiecke und Linien
    in den Bögen fein geteilt, Kennungen bleiben (Klick wählt dieselbe Kontur). Schnittkörper (wk) entfallen.
    Ergebnis: neues Netz mit 'biegerohr' = True."""
    b = Biegung(br, faktor)
    p = netz["p"]
    alt = [(p[i], p[i + 1], p[i + 2]) for i in range(0, len(p), 3)]
    punkte, index = [], {}

    def nr(q):
        k = (round(q[0], 4), round(q[1], 4), round(q[2], 4))
        i = index.get(k)
        if i is None:
            i = index[k] = len(punkte) // 3
            punkte.extend(round(c, 3) for c in b.punkt(q))
        return i
    dreiecke, fid = {}, {}
    for art, idx in (netz.get("t") or {}).items():
        ids = (netz.get("ti") or {}).get(art) or []
        for j in range(0, len(idx), 3):
            tri = (alt[idx[j]], alt[idx[j + 1]], alt[idx[j + 2]])
            for t_ in _teilen_dreieck(tri, b.x_teil):
                dreiecke.setdefault(art, []).extend(nr(q) for q in t_)
                if ids:
                    fid.setdefault(art, []).append(ids[j // 3] if j // 3 < len(ids) else ids[-1])
    linien, normalen = {}, {}
    for art, zuege in (netz.get("l") or {}).items():
        for k, z in enumerate(zuege):
            zug = _teilen_linie([(z[i], z[i + 1], z[i + 2]) for i in range(0, len(z), 3)], b.x_teil)
            linien.setdefault(art, []).append([round(c, 3) for q in zug for c in b.punkt(q)])
            n_ = ((netz.get("ln") or {}).get(art) or [None] * (k + 1))[k]
            if n_:
                mitte = zug[len(zug) // 2]
                normalen.setdefault(art, []).append([round(c, 3) for c in b.richtung(mitte, n_)])
    out = {k: v for k, v in netz.items() if k not in ("p", "t", "ti", "l", "ln", "wk")}
    out.update(p=punkte, t=dreiecke, ti=fid, l=linien, ln=normalen, biegerohr=True)
    return out
