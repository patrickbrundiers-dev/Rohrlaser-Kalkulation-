"""Testteile der Konturen-Matrix (Patrick 30.11.2026: „Kann man solche Tests im Allgemeinen für jede Profilart einführen
mit solch speziellen Konturen“): jede Profilart × dieselben kritischen Konturen, hier erzeugt (OCP, Rohrachse Z,
Länge L ab z = 0).

Je Profil eine Prüffläche (Mitte c, Normale n nach außen, Querrichtung q) und, wo es eine gibt, eine Rundung bzw. Ecke
(Punkt, Normale). Die Konturen liegen immer auf der Prüffläche, damit jede Profilart dieselben Fälle bekommt.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import erzeuge_testteile as et  # noqa: E402
import importengine_teile as it  # noqa: E402

L = 400.0
W = math.sqrt(0.5)


def _p(c, n, q, dn=0.0, dq=0.0, dz=0.0):
    return tuple(c[i] + dn * n[i] + dq * q[i] + (dz if i == 2 else 0.0) for i in range(3))


def quader(mitte, n, q, laenge_z, breite_q, tiefe):
    """Quader um mitte: längs (Z) laenge_z, quer (q) breite_q, in Richtung −n tiefe (von außen 5 mm darüber)."""
    o = _p(mitte, n, q, dn=5.0, dq=-breite_q / 2, dz=-laenge_z / 2)
    return _quader_achsen(o, n, q, laenge_z, breite_q, tiefe)


def _quader_achsen(o, n, q, lz, bq, tiefe):
    # gp_Ax2(Ursprung, Z-Richtung = −n, X-Richtung = q): Box dx = quer, dy = längs (Z), dz = Tiefe
    zr = tuple(-v for v in n)
    y = (zr[1] * q[2] - zr[2] * q[1], zr[2] * q[0] - zr[0] * q[2], zr[0] * q[1] - zr[1] * q[0])
    vorz = 1.0 if y[2] > 0 else -1.0
    oo = o if vorz > 0 else tuple(o[i] + (lz if i == 2 else 0.0) for i in range(3))
    return BRepPrimAPI_MakeBox(gp_Ax2(gp_Pnt(*oo), gp_Dir(*zr), gp_Dir(*q)), bq, lz, tiefe + 5.0).Shape()


def bohrung(form, p, n, d, tiefe):
    """Bohrung Ø d an p (Außenfläche) in Richtung −n, tiefe mm (über die Fläche hinaus 5 mm)."""
    return et.cut(form, et.zylinder(tuple(p[i] + 5 * n[i] for i in range(3)), tuple(-v for v in n), d, tiefe + 5))


class Profil:
    def __init__(self, name, form, koerper, flaeche, wand, rundung=None, tiefe=None):
        self.name, self.form, self.koerper = name, form, koerper
        self.c, self.n, self.q, self.breite = flaeche     # Prüffläche: Mitte, Normale, Querrichtung, Breite
        self.wand, self.rundung = wand, rundung            # rundung: (Punkt, Normale) einer Rundung/Ecke
        self.tiefe = tiefe or wand + 0.5                   # Werkzeug nur durch die Prüfwand


def profile():
    """Profilarten der Matrix: Rohre (Rund, Quadrat, Rechteck, Flachoval) und offene Profile (L, U, Flachstahl)."""
    out = [
        Profil("RR60", "Rundrohr", et.rundrohr(60.3, 3, L), ((0, 30.15, 0), (0, 1, 0), (1, 0, 0), 40), 3,
               ((30.15 * W, 30.15 * W, 0), (W, W, 0))),
        Profil("QR50", "Quadratrohr", et.kastenrohr(50, 50, 3, L, 6), ((0, 25, 0), (0, 1, 0), (1, 0, 0), 38), 3,
               ((25 - 6 + 6 * W, 25 - 6 + 6 * W, 0), (W, W, 0))),
        Profil("RE80", "Rechteckrohr", et.kastenrohr(80, 40, 3, L, 5), ((0, 20, 0), (0, 1, 0), (1, 0, 0), 70), 3,
               ((40 - 5 + 5 * W, 20 - 5 + 5 * W, 0), (W, W, 0))),
        Profil("FO60", "Flachoval", it.rohr(it.flachoval(60, 30), it.flachoval(56, 26), L),
               ((0, 15, 0), (0, 1, 0), (1, 0, 0), 30), 2, ((30, 0, 0), (1, 0, 0))),
        # offene Profile mit Walzradien innen (sonst gelten sie als Kantteil)
        Profil("L60", "L-Profil", et.profil([(0, 0), (40, 0), (40, 5), (5, 5), (5, 60), (0, 60)], L, {(5, 5): 5}),
               ((0, 35, 0), (-1, 0, 0), (0, 1, 0), 40), 5),
        Profil("U80", "U-Profil", et.profil([(0, 0), (40, 0), (40, 5), (5, 5), (5, 75), (40, 75), (40, 80), (0, 80)], L,
                                            {(5, 5): 5, (5, 75): 5}),
               ((0, 40, 0), (-1, 0, 0), (0, 1, 0), 60), 5),
        Profil("FL60", "Flachstahl", et.profil([(-30, -4), (30, -4), (30, 4), (-30, 4)], L),
               ((0, 4, 0), (0, 1, 0), (1, 0, 0), 56), 8),
    ]
    return out


def konturen():
    """Kritische Konturen: Name -> Funktion(Profil) -> Körper (oder None, wenn die Profilart sie nicht hat)."""
    def stern(pr, z0, r1=9, r2=4, n=6):
        pts = []
        for i in range(2 * n):
            r, w = (r1 if i % 2 == 0 else r2), math.pi * i / n
            pts.append((r * math.cos(w), z0 + r * math.sin(w)))
        return pts

    def k_stern(pr):
        c, nn = pr.c, pr.n
        if abs(nn[1]) > 0.5:      # Fläche oben/unten: Ebene xz
            from test_rohr_aufgeschnitten import prisma
            y0 = c[1] + 5 * nn[1]
            return et.cut(pr.koerper, prisma([(c[0] + u, z) for u, z in stern(pr, 200)], "xz", y0,
                                             -(pr.tiefe + 5) * nn[1]))
        from test_rohr_aufgeschnitten import prisma
        x0 = c[0] + 5 * nn[0]
        return et.cut(pr.koerper, prisma([(c[1] + u, z) for u, z in stern(pr, 200)], "yz", x0, -(pr.tiefe + 5) * nn[0]))

    def k_rundung(pr):
        if not pr.rundung:
            return None
        p, n = pr.rundung
        return bohrung(pr.koerper, _p(p, (0, 0, 0), (0, 0, 0), dz=150), n, 8, pr.wand + 1)

    def k_nasen(pr):
        # Ende B: Wand der Prüffläche ab z = L − 10 weg, zwei Nasen 6 breit bleiben stehen, Freistich R 0,5
        f = pr.koerper
        weg = quader(_p(pr.c, pr.n, pr.q, dz=L - 5), pr.n, pr.q, 10.0, pr.breite, pr.tiefe)
        for dq in (-pr.breite / 4, pr.breite / 4):
            weg = BRepAlgoAPI_Cut(weg, quader(_p(pr.c, pr.n, pr.q, dq=dq, dz=L - 5), pr.n, pr.q, 10.0, 6.0,
                                              pr.tiefe + 10)).Shape()
        f = et.cut(f, weg)
        for dq in (-pr.breite / 4 - 3, -pr.breite / 4 + 3, pr.breite / 4 - 3, pr.breite / 4 + 3):
            f = bohrung(f, _p(pr.c, pr.n, pr.q, dq=dq, dz=L - 10), pr.n, 1.0, pr.tiefe)
        return f

    return {
        "Bohrung": lambda pr: bohrung(pr.koerper, _p(pr.c, pr.n, pr.q, dz=100), pr.n, 10, pr.tiefe),
        "Bohrung_versetzt": lambda pr: bohrung(pr.koerper, _p(pr.c, pr.n, pr.q, dq=pr.breite / 4, dz=120), pr.n, 6,
                                               pr.tiefe),
        "Bohrung_Rundung": k_rundung,
        "Langloch_laengs": lambda pr: et.cut(pr.koerper, _langloch(pr, 40, 10, laengs=True)),
        "Langloch_quer": lambda pr: et.cut(pr.koerper, _langloch(pr, min(30, pr.breite - 6), 8, laengs=False)),
        "Rechteck": lambda pr: et.cut(pr.koerper, quader(_p(pr.c, pr.n, pr.q, dz=250), pr.n, pr.q, 30,
                                                         min(20, pr.breite - 6), pr.tiefe)),
        "Stern": k_stern,
        "Schlitz_Ende": lambda pr: et.cut(pr.koerper, quader(_p(pr.c, pr.n, pr.q, dz=L - 20), pr.n, pr.q, 41, 8,
                                                             pr.tiefe)),
        "Nasen_Freistich": k_nasen,
        "Gehrung30": lambda pr: et.gehrung(pr.koerper, L, 30),
        "Ausklinkung": lambda pr: et.cut(pr.koerper, quader(_p(pr.c, pr.n, pr.q, dq=pr.breite / 4 + 10, dz=L - 15),
                                                            pr.n, pr.q, 31, pr.breite / 2 + 20, pr.tiefe)),
    }


def _langloch(pr, lg, br, laengs):
    from test_step_kritisch import langloch
    richtung = (0, 0, 1) if laengs else pr.q
    return langloch(_p(pr.c, pr.n, pr.q, dz=300), tuple(-v for v in pr.n), lg, br, richtung, tiefe=2 * (pr.tiefe + 5))


def alle(ordner, nur=None):
    """Schreibt alle Teile (oder nur die, deren Name ein Muster aus nur enthält); Ergebnis {Name: Pfad}."""
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    out = {}
    ks = konturen()
    for pr in profile():
        for kname, fn in ks.items():
            name = f"{pr.name}_{kname}"
            if nur and not any(m in name for m in nur):
                continue
            f = fn(pr)
            if f is None:
                continue
            w = STEPControl_Writer()
            w.Transfer(f, STEPControl_AsIs)
            out[name] = Path(ordner) / f"{name}.step"
            w.Write(str(out[name]))
    return out
