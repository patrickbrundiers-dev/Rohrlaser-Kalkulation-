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
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse  # noqa: E402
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
        # Phase 3 J3 (Patrick 16.12.2026): scharfkantig, Radius unter der Wand, großer Radius, dünne Wand
        Profil("QR40s", "Quadratrohr", et.kastenrohr(40, 40, 2, L, 0), ((0, 20, 0), (0, 1, 0), (1, 0, 0), 38), 2),
        Profil("QR40r1", "Quadratrohr", et.kastenrohr(40, 40, 2, L, 1), ((0, 20, 0), (0, 1, 0), (1, 0, 0), 38), 2),
        Profil("QR50r9", "Quadratrohr", et.kastenrohr(50, 50, 3, L, 9), ((0, 25, 0), (0, 1, 0), (1, 0, 0), 32), 3,
               ((25 - 9 + 9 * W, 25 - 9 + 9 * W, 0), (W, W, 0))),
        Profil("RE60d", "Rechteckrohr", et.kastenrohr(60, 40, 1.5, L, 1.5), ((0, 20, 0), (0, 1, 0), (1, 0, 0), 57),
               1.5),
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

    def wq(pr, dq, z, lz, bq, extra=0.0):
        """Werkzeug-Quader auf der Prüffläche: quer dq, längs Mitte z, Länge lz, Breite bq."""
        return quader(_p(pr.c, pr.n, pr.q, dq=dq, dz=z), pr.n, pr.q, lz, bq, pr.tiefe + extra)

    def vereint(*teile):
        w = teile[0]
        for t in teile[1:]:
            w = BRepAlgoAPI_Fuse(w, t).Shape()
        return w

    def k_t_nase(pr):
        # Bild Steckverbindung (Patrick 30.11.2026): T-Nase mit Hinterschnitt steht am Ende B über, Rest der
        # Prüfwand 12 mm zurück; Hals 6 breit, Kopf 16 breit 5 lang
        weg = wq(pr, 0, L - 5, 14, pr.breite)
        weg = BRepAlgoAPI_Cut(weg, vereint(wq(pr, 0, L - 8.5, 7.2, 6, 10), wq(pr, 0, L - 1.5, 7, 16, 10))).Shape()
        return et.cut(pr.koerper, weg)

    def k_t_schlitz(pr):
        # Gegenstück der T-Nase: geschlossener T-Schlitz (Hinterschnitt) in der Wand
        return et.cut(pr.koerper, vereint(wq(pr, 0, 200, 10, 6.4), wq(pr, 0, 207.5, 5.4, 16.4)))

    def k_haken(pr):
        # Schlitz vom Ende B längs, dann seitlich (Haken/Lasche einhängen)
        return et.cut(pr.koerper, vereint(wq(pr, -6, L - 8, 18, 4), wq(pr, -1, L - 15, 4, 14)))

    def k_bajonett(pr):
        # Bild Bajonett: Stufen-/Zickzack-Schlitz 4 breit vom Ende B schräg ins Rohr
        return et.cut(pr.koerper, vereint(wq(pr, -9, L - 4, 10, 4), wq(pr, -6, L - 9, 4, 10), wq(pr, -3, L - 14, 10, 4),
                                          wq(pr, 0, L - 19, 4, 10), wq(pr, 3, L - 24, 10, 4)))

    def k_lochbild(pr):
        # Bild Blechrahmen: dichtes Lochbild (Ø4/6/8, Stege 2 mm) und Fenster mit Eckradius (Langloch 24 × 10)
        f, r, gesetzt = pr.koerper, pr.breite / 2 - 6, []
        for i, (d, dq) in enumerate(((8, -r + 4), (6, -r + 13), (4, -r + 20), (6, r - 13), (8, r - 4))):
            z = 120 + 3 * (i % 2)
            # schmale Fläche (QR50r9): Bohrungen, die eine andere schneiden oder berühren, auslassen (Steg ≥ 1 mm)
            if abs(dq) + d / 2 <= pr.breite / 2 - 2 and all(math.hypot(dq - q0, z - z0) >= (d + d0) / 2 + 1
                                                            for q0, z0, d0 in gesetzt):
                gesetzt.append((dq, z, d))
                f = bohrung(f, _p(pr.c, pr.n, pr.q, dq=dq, dz=z), pr.n, d, pr.tiefe)
        for z in (132, 142):
            f = bohrung(f, _p(pr.c, pr.n, pr.q, dz=z), pr.n, 8, pr.tiefe)
        return et.cut(f, _langloch_bei(pr, 160, 24, 10))

    def k_zahn(pr):
        # Gegenstück Bajonett: Ende A mit drei Zähnen (V-Kerben 8 breit, 10 tief) auf der Prüffläche
        from test_rohr_aufgeschnitten import prisma
        f = pr.koerper
        for dq in (-10, 0, 10):
            tri = [(dq - 4, -1), (dq + 4, -1), (dq, 10)]
            if abs(pr.n[1]) > 0.5:
                f = et.cut(f, prisma([(pr.c[0] + u, z) for u, z in tri], "xz", pr.c[1] + 5 * pr.n[1],
                                     -(pr.tiefe + 5) * pr.n[1]))
            else:
                f = et.cut(f, prisma([(pr.c[1] + u, z) for u, z in tri], "yz", pr.c[0] + 5 * pr.n[0],
                                     -(pr.tiefe + 5) * pr.n[0]))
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
        # aus Patricks Bildern 30.11.2026 (Steckverbindung, Blechrahmen, Bajonett)
        "T_Nase_Ende": k_t_nase,
        "T_Schlitz": k_t_schlitz,
        "Haken_Schlitz": k_haken,
        "Bajonett_Stufen": k_bajonett,
        "Lochbild": k_lochbild,
        "Zahnende_A": k_zahn,
    }


def _langloch_bei(pr, z, lg, br):
    from test_step_kritisch import langloch
    return langloch(_p(pr.c, pr.n, pr.q, dz=z), tuple(-v for v in pr.n), lg, br, (0, 0, 1), tiefe=2 * (pr.tiefe + 5))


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
