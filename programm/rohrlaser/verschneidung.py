"""Verschneidungen in der Abwicklung zeigen (Abwicklungsplan 20.11.2026 P3.2, Update-Plan 24.12.2026 Paket 5). Ohne Qt.

Ein Rohr eines Satzes aus einer STEP-Baugruppe stößt an andere Rohre (Sattelschnitt, Gegenrohr, Stoß auf eine
Fläche). Die Einbaulagen der Körper kennt das Angebot aus dem STEP-Import (Netz mit lage/lagen, wie Satz in 3D).
Hier wird für jedes Nachbarrohr die Linie bestimmt, an der dessen Außenhaut die Außenhaut dieses Rohrs schneidet,
und auf die Abwicklung gelegt: (x längs, s am Umfang) wie abwicklung.punkt_2d.

Nur Anzeige: an Konturen, Enden und Preis ändert sich nichts. Gerechnet wird mit den scharfkantigen Umrissen
(skizze.Querschnitt.umriss) und der ersten Einbaulage jedes Körpers; Steckverbindungen und Montage bleiben außen vor.
"""
import math

from . import skizze as sk

SCHRITT_S = 72          # Stützstellen am Umfang
SCHRITT_X = 2.0         # mm: Raster längs, verfeinert durch Halbieren
GENAU = 0.05            # mm: Genauigkeit längs
LUECKE = 3              # Stützstellen ohne Treffer, ab denen ein neuer Linienzug beginnt


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _xyz(x, u, v):
    """Rohrsystem wie editor_griffe._xyz / rohr3d: (−u, v, x)."""
    return (-u, v, x)


def in_lage(p, lage):
    """Punkt (x, y, z) im Rohrsystem -> Dateilage (wie baugruppe_ansicht.in_lage, ohne Qt)."""
    o, z, x = lage[0:3], lage[3:6], lage[6:9]
    y = (z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0])
    return tuple(o[k] + p[0] * x[k] + p[1] * y[k] + p[2] * z[k] for k in range(3))


def aus_lage(p, lage):
    """Punkt der Dateilage -> Rohrsystem (Umkehr von baugruppe_ansicht.in_lage)."""
    o, z, x = lage[0:3], lage[3:6], lage[6:9]
    y = (z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0])
    d = _sub(p, o)
    return _dot(d, x), _dot(d, y), _dot(d, z)


def _innen_poly(pt, poly):
    """Punkt im Polygon (gerade/ungerade Regel)."""
    u, v = pt
    drin = False
    n = len(poly)
    for i in range(n):
        (u1, v1), (u2, v2) = poly[i], poly[(i + 1) % n]
        if (v1 > v) != (v2 > v) and u < u1 + (v - v1) * (u2 - u1) / (v2 - v1):
            drin = not drin
    return drin


class Nachbar:
    """Ein anderes Rohr des Satzes: Name, Einbaulage (9 Zahlen), Länge [mm], Querschnitt (skizze.Querschnitt)."""

    def __init__(self, name, lage, laenge, qs):
        self.name, self.lage, self.laenge, self.qs = name, lage, float(laenge), qs
        self.aussen = qs.umriss[0] if qs.umriss else []
        r = max((math.hypot(u, v) for u, v in self.aussen), default=0.0)
        self.halb = r

    def innen(self, p):
        """Liegt der Punkt p (Dateilage) im Vollkörper der Außenhaut dieses Rohrs (Länge 0 … L)?"""
        x, y, z = aus_lage(p, self.lage)
        if z < -1e-6 or z > self.laenge + 1e-6:
            return False
        u, v = -x, y                    # Rohrsystem (−u, v, x) wie editor_griffe._xyz
        if u * u + v * v > self.halb * self.halb + 1e-9:
            return False
        if self.qs.r is not None and self.qs.form == "Rundrohr":
            return u * u + v * v <= self.qs.r * self.qs.r
        return _innen_poly((u, v), self.aussen)


def _stuetzstellen(qs, n=SCHRITT_S):
    """Punkte (u, v, s) auf dem Außenumriss, gleichmäßig über den Umfang."""
    poly = qs.umriss[0] if qs.umriss else []
    if len(poly) < 2:
        return []
    laengen = [math.dist(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]
    gesamt = sum(laengen) or 1.0
    out, i, weg = [], 0, 0.0
    for k in range(n):
        ziel = gesamt * k / n
        while i < len(poly) - 1 and weg + laengen[i] < ziel:
            weg += laengen[i]
            i += 1
        t = (ziel - weg) / laengen[i] if laengen[i] else 0.0
        a, b = poly[i], poly[(i + 1) % len(poly)]
        u, v = a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])
        out.append((u, v, sk.uv_zu_s(qs, u, v)))
    return out


def _rand(nb, lage, u, v, x0, x1):
    """Übergang innen/außen zwischen x0 und x1 (genau auf GENAU) oder None."""
    def drin(x):
        return nb.innen(in_lage(_xyz(x, u, v), lage))
    a, b = drin(x0), drin(x1)
    if a == b:
        return None
    while x1 - x0 > GENAU:
        m = (x0 + x1) / 2
        if drin(m) == a:
            x0 = m
        else:
            x1 = m
    return (x0 + x1) / 2


def kurven(qs, laenge, lage, nachbarn, schritt_x=SCHRITT_X):
    """Verschneidungslinien dieses Rohrs (Querschnitt qs, Länge, Einbaulage) mit den Nachbarn: [dict(name, ende,
    zuege=[[(x, s)]])], ende = "A", "B" oder "" (Durchdringung in der Mitte). Nachbarn, die das Rohr nicht berühren,
    fehlen. Gesucht wird nur dort, wo die Achsen nah genug liegen (Rohrlänge in Stücken, Halbieren je Stütze)."""
    out = []
    stuetzen = _stuetzstellen(qs)
    if not stuetzen or not laenge or not lage:
        return out
    eigen_halb = max((math.hypot(u, v) for u, v, _ in stuetzen), default=0.0)
    for nb in nachbarn:
        # Bereich längs, in dem sich die Hüllen berühren können (grob über Achsenpunkte des Nachbarn)
        weite = nb.halb + eigen_halb
        bereich = []
        n_nb = max(2, int(nb.laenge / max(5.0, nb.halb)) + 1)
        for k in range(n_nb + 1):
            p = in_lage((0.0, 0.0, nb.laenge * k / n_nb), nb.lage)
            x, y, z = aus_lage(p, lage)
            if math.hypot(x, y) <= weite + nb.laenge / n_nb:
                bereich.append(z)
        if not bereich:
            continue
        x_min = max(0.0, min(bereich) - weite)
        x_max = min(float(laenge), max(bereich) + weite)
        if x_max <= x_min:
            continue
        n_x = max(1, int(math.ceil((x_max - x_min) / schritt_x)))
        raster = [x_min + (x_max - x_min) * i / n_x for i in range(n_x + 1)]
        treffer = []                    # je Stütze: [x] der Übergänge
        for u, v, s in stuetzen:
            xs = []
            for x0, x1 in zip(raster, raster[1:]):
                x = _rand(nb, lage, u, v, x0, x1)
                if x is not None:
                    xs.append(x)
            # Ein Ende liegt im Nachbarn: das Ende selbst ist kein Rand der Verschneidung
            treffer.append((s, xs))
        if not any(xs for _, xs in treffer):
            continue
        zuege = _zuege(treffer, qs)
        alle_x = [x for _, xs in treffer for x in xs]
        mitte = sum(alle_x) / len(alle_x)
        ende = "A" if mitte < laenge * 0.25 else "B" if mitte > laenge * 0.75 else ""
        out.append(dict(name=nb.name, ende=ende, zuege=zuege))
    return out


def _zuege(treffer, qs):
    """Treffer je Stütze zu Linienzügen: gleiche Reihenfolge der Übergänge je Stütze bildet einen Zug; eine Lücke von
    LUECKE Stützen oder ein Sprung über die halbe Abwicklung beginnt einen neuen."""
    stufen = max((len(xs) for _, xs in treffer), default=0)
    out = []
    for k in range(stufen):
        zug, leer = [], 0
        for s, xs in treffer:
            if len(xs) > k:
                if zug and leer >= LUECKE:
                    out.append(zug)
                    zug = []
                zug.append((xs[k], s))
                leer = 0
            else:
                leer += 1
        if zug:
            out.append(zug)
    # an der Naht der Abwicklung (s = Umfang -> 0) zusammenhängende Stücke verbinden
    if not sk._offen(qs) and qs.umfang:
        fertig = []
        for z in out:
            if len(z) < 2:
                fertig.append(z)
                continue
            teil = [z[0]]
            for a, b in zip(z, z[1:]):
                if abs(b[1] - a[1]) > qs.umfang / 2:
                    fertig.append(teil)
                    teil = []
                teil.append(b)
            fertig.append(teil)
        out = fertig
    return [z for z in out if z]


def nachbarn_im_satz(p, positionen, profile, netze):
    """Einbaulage dieses Rohrs und die anderen Rohre seines Satzes mit Einbaulage aus den Netzen des STEP-Imports:
    (lage, [Nachbar]) oder (None, []). profile {Profil-ID: Profil}, netze {Positions-ID: Netz-Bytes}."""
    from .netz_daten import entpacken
    from .baugruppe import ist_baugruppe
    satz = p.get("satz")
    if not satz or ist_baugruppe(p):
        return None, []

    def lage_von(q):
        n = entpacken(netze.get(q.get("id"))) if netze.get(q.get("id")) else None
        lg = (n or {}).get("lage")
        return lg if lg and len(lg) == 9 else None
    eigen = lage_von(p)
    if eigen is None:
        return None, []
    out = []
    for q in positionen:
        if q is p or q.get("id") == p.get("id") or (q.get("satz") or None) != satz or ist_baugruppe(q):
            continue
        prof = profile.get(q.get("profil_id")) or {}
        lg = lage_von(q)
        try:
            L = float(q.get("laenge") or 0)
        except (TypeError, ValueError):
            L = 0.0
        if lg is None or not L or not prof.get("form"):
            continue
        try:
            qs = sk.Querschnitt(prof)
        except (ValueError, TypeError, ZeroDivisionError):
            continue
        if not qs.umriss:
            continue
        name = (f"Pos. {q['pos']} " if q.get("pos") not in (None, "") else "") + str(q.get("profil_id") or "")
        out.append(Nachbar(name, lg, L, qs))
    return eigen, out


def text(liste):
    """Kurztext für die Statuszeile: „Ende A: Pos. 3 RR 60,3x2,0; Mitte: Pos. 4 …“."""
    teile = []
    for k in liste:
        wo = f"Ende {k['ende']}" if k["ende"] else "Mitte"
        teile.append(f"{wo}: {k['name']}")
    return "; ".join(dict.fromkeys(teile))
