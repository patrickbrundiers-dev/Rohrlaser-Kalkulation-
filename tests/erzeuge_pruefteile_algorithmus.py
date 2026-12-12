"""Prüfteile Algorithmus 2.0 Paket 1 (Audit 11.12.2026 AA-08, AA-09, AA-15): Lücken des Prüfkorpus schließen.

V6/V8  Vieleckrohr 6-kant SW 40 × 2 und 8-kant SW 60 × 3, L 1000, Bohrung Ø 10 (AA-08)
K1     Kegelrohr Ø 60 → Ø 40 × 2, L 500 (AA-09: wird nie als plausibles Rohr gemessen)
W1-W3  RR 42,4 × 2 L 1000 mit Bohrung, 10 / 100 / 1000 km vom Ursprung (große Koordinaten)
W0     dasselbe Rohr im Ursprung (Bezug für W1-W3)
S1/S2  QR 40 × 3 r 6 mit Gehrung 30° und Bohrung Ø 8 außermittig, und dasselbe gespiegelt (Spiegelung an der
       YZ-Ebene: Schneidweg, Länge, Konturen gleich, Lage gespiegelt)

Aufruf: python tests/erzeuge_pruefteile_algorithmus.py   (schreibt tests/step_algorithmus/*.step)
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_Transform  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCone, BRepPrimAPI_MakePrism  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec  # noqa: E402

import erzeuge_testteile as et  # noqa: E402

ZIEL = HIER / "step_algorithmus"


def vieleck_prisma(n, sw, laenge):
    r = sw / 2 / math.cos(math.pi / n)
    p = BRepBuilderAPI_MakePolygon()
    for i in range(n):
        w = 2 * math.pi * i / n + math.pi / n
        p.Add(gp_Pnt(r * math.cos(w), r * math.sin(w), 0))
    p.Close()
    return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(p.Wire()).Face(), gp_Vec(0, 0, laenge)).Shape()


def vieleckrohr(n, sw, t, laenge):
    s = BRepAlgoAPI_Cut(vieleck_prisma(n, sw, laenge), vieleck_prisma(n, sw - 2 * t, laenge)).Shape()
    return et.cut(s, et.zylinder((0, -sw, 300), (0, 1, 0), 10, 2 * sw))


def verschoben(s, d):
    tr = gp_Trsf()
    tr.SetTranslation(gp_Vec(d, -d, d))
    return BRepBuilderAPI_Transform(s, tr, True).Shape()


def gespiegelt(s):
    tr = gp_Trsf()
    tr.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)))      # Spiegelung an der YZ-Ebene (x -> -x)
    return BRepBuilderAPI_Transform(s, tr, True).Shape()


def teile():
    out = [("V6_Vieleckrohr6_SW40x2_L1000", vieleckrohr(6, 40, 2, 1000)),
           ("V8_Vieleckrohr8_SW60x3_L1000", vieleckrohr(8, 60, 3, 1000))]
    kegel = BRepAlgoAPI_Cut(BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 30, 20, 500).Shape(),
                            BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 28, 18, 500).Shape()).Shape()
    out.append(("K1_Kegelrohr_D60-40x2_L500", kegel))
    rr = et.cut(et.rundrohr(42.4, 2, 1000), et.zylinder((0, -50, 300), (0, 1, 0), 10, 100))
    out.append(("W0_RR42-4x2_L1000_Ursprung", rr))
    for km in (10, 100, 1000):
        out.append((f"W{len(str(km)) - 1}_RR42-4x2_L1000_{km}km", verschoben(rr, km * 1e6 / 1.7320508)))
    qr = et.gehrung(et.kastenrohr(40, 40, 3, 800, 6), 800, 30)
    qr = et.cut(qr, et.zylinder((8, -50, 200), (0, 1, 0), 8, 100))
    out += [("S1_QR40x3_Gehrung30_Bohrung", qr), ("S2_QR40x3_Gehrung30_Bohrung_gespiegelt", gespiegelt(qr))]
    return out


def main():
    for name, s in teile():
        et.schreibe(s, name, ZIEL)
        print("geschrieben:", ZIEL / f"{name}.step")


if __name__ == "__main__":
    main()
