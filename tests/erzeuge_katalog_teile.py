"""Prüfteile des Geometrie-Katalogs (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Patrick 15.12.2026,
Paket G0): Geometriearten, für die es bisher kein Prüfteil gab. Sie halten fest, was das Programm mit diesen Formen
heute macht; ob es das richtig macht, steht im Katalog (tests/daten/geometrie_katalog.json, Feld „erwartet“).

Alle Teile mit OpenCascade erzeugt (keine Kundendaten), Rohrachse Z ab z = 0:
- GK01 Rundrohr 42,4×2, Ende B an zwei Rohren (Eckknoten: zwei Gurte Ø60,3 quer und längs)
- GK02 Rundrohr 42,4×2, Ende B eingezogen (Kegel auf Ø30 über 40 mm)
- GK03 Rundrohr 42,4×2, Ende B abgeflacht (Übergang Kreis → flach über 40 mm)
- GK04 Quadratrohr 40×3, Ausschnitt über die Ecke (zwei Wände)
- GK05 Rechteckrohr 60×40×3, kegelige Bohrung durch die ganze Wand (Schweißfase 45°, außen Ø24, innen Ø18)
- GK06 Flachoval 60×30×2, Ende B als Sattel an Rundrohr Ø88,9
- GK07 Rundrohr 42,4×2 mit umlaufender Sicke (Wulst nach außen 2 mm, 10 mm breit)
- GK08 Rundrohr 25×4 L 300, beide Enden innen auf Ø18,63 aufgebohrt, 25,4 mm tief (wie Supportpaket 14.12.)
- GK09 U-Profil 60×30×4 (scharfkantig, offen nach +y), Ende B als Sattel an Rundrohr Ø88,9 (Phase 2, für den Editor)

Aufruf: python tests/erzeuge_katalog_teile.py [ZIEL]   (Vorgabe tests/step_katalog)
"""
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER))

from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse  # noqa: E402
from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace,  # noqa: E402
                                BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeWire)
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeRevol  # noqa: E402
from OCP.GC import GC_MakeArcOfCircle  # noqa: E402
from OCP.gp import gp_Ax1, gp_Ax2, gp_Circ, gp_Dir, gp_Pnt  # noqa: E402

import erzeuge_testteile as et  # noqa: E402
import importengine_teile as it  # noqa: E402

ZIEL = Path(sys.argv[1]) if len(sys.argv) > 1 else HIER / "step_katalog"
L = 300.0


def _drehkoerper(punkte):
    """Rotationskörper um Z aus einem geschlossenen Polygon [(r, z)] in der x-z-Ebene."""
    p = BRepBuilderAPI_MakePolygon()
    for r, z in punkte:
        p.Add(gp_Pnt(r, 0, z))
    p.Close()
    f = BRepBuilderAPI_MakeFace(p.Wire()).Face()
    return BRepPrimAPI_MakeRevol(f, gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1))).Shape()


def _kreis(r, z):
    e = BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(gp_Pnt(0, 0, z), gp_Dir(0, 0, 1)), r)).Edge()
    return BRepBuilderAPI_MakeWire(e).Wire()


def _langrund(breite, dicke, z):
    """Flachgedrückter Querschnitt: zwei Geraden längs X, Halbkreise r = dicke/2 an den Enden (gegen den Uhrzeiger)."""
    r, g = dicke / 2, breite / 2 - dicke / 2
    a, b, c, d = gp_Pnt(-g, -r, z), gp_Pnt(g, -r, z), gp_Pnt(g, r, z), gp_Pnt(-g, r, z)
    w = BRepBuilderAPI_MakeWire()
    w.Add(BRepBuilderAPI_MakeEdge(a, b).Edge())
    w.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(b, gp_Pnt(g + r, 0, z), c).Value()).Edge())
    w.Add(BRepBuilderAPI_MakeEdge(c, d).Edge())
    w.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(d, gp_Pnt(-g - r, 0, z), a).Value()).Edge())
    return w.Wire()


def _loft(*drahte):
    ts = BRepOffsetAPI_ThruSections(True, False)
    for w in drahte:
        ts.AddWire(w)
    ts.Build()
    return ts.Shape()


def _zyl(mitte, richtung, d, lg):
    p = tuple(mitte[i] - richtung[i] * lg / 2 for i in range(3))
    return et.zylinder(p, richtung, d, lg)


def teile():
    out = {}
    # GK01: Ende an zwei Rohren – Gurt längs X und Gurt längs Y, beide Mitte auf z = L + 30,15
    rr = et.rundrohr(42.4, 2, L + 40)
    z0 = L + 30.15
    gurte = BRepAlgoAPI_Fuse(_zyl((0, 0, z0), (1, 0, 0), 60.3, 400), _zyl((0, 0, z0), (0, 1, 0), 60.3, 400)).Shape()
    out["GK01_RR42-4x2_Ende_an_zwei_Rohren"] = et.cut(rr, gurte)
    # GK02: eingezogenes Ende (Kegel von Ø42,4 auf Ø30 über 40 mm, Wand 2)
    out["GK02_RR42-4x2_Ende_eingezogen"] = _drehkoerper(
        [(19.2, 0), (21.2, 0), (21.2, L - 40), (15.0, L), (13.0, L), (19.2, L - 40)])
    # GK03: abgeflachtes Ende (Kreis → flach 64 × 4 über 40 mm; innen bleibt ein Spalt 0,5 mm)
    aussen = BRepAlgoAPI_Fuse(et.zylinder((0, 0, 0), (0, 0, 1), 42.4, L - 40),
                              _loft(_kreis(21.2, L - 40), _langrund(64.0, 4.0, L))).Shape()
    innen = BRepAlgoAPI_Fuse(et.zylinder((0, 0, -1), (0, 0, 1), 38.4, L - 39),
                             _loft(_kreis(19.2, L - 40), _langrund(60.0, 0.5, L + 0.01))).Shape()
    out["GK03_RR42-4x2_Ende_abgeflacht"] = et.cut(aussen, innen)
    # GK04: Ausschnitt über die Ecke (Würfel 30 mm um die Längskante x = y = 20 bei z = 150)
    qr = et.kastenrohr(40, 40, 3, L, 6)
    out["GK04_QR40x3_Ausschnitt_ueber_Ecke"] = et.cut(qr, BRepPrimAPI_MakeBox(gp_Pnt(10, 10, 135), 30, 30, 30).Shape())
    # GK05: kegelige Bohrung durch die ganze obere Wand (y = 20 … 17), außen Ø24, innen Ø18 (45°)
    re = et.kastenrohr(60, 40, 3, L, 5)
    kegel = BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0, 21, 150), gp_Dir(0, -1, 0)), 13.0, 8.0, 5.0).Shape()
    out["GK05_RE60x40x3_Bohrung_Schweissfase"] = et.cut(re, kegel)
    # GK06: Flachoval-Ende als Sattel an Rundrohr Ø88,9 (Achse Y, Mitte z = L + 44,45; das Rohr endet ganz im Gegenrohr)
    fo = it.rohr(it.flachoval(60, 30), it.flachoval(56, 26), L + 40)
    out["GK06_FO60x30x2_Sattel_an_RR88-9"] = et.cut(fo, _zyl((0, 0, L + 44.45), (0, 1, 0), 88.9, 400))
    # GK07: umlaufende Sicke (Wulst 2 mm nach außen, 10 mm breit, Mitte z = 150)
    out["GK07_RR42-4x2_Sicke"] = _drehkoerper(
        [(19.2, 0), (21.2, 0), (21.2, 145), (23.2, 148), (23.2, 152), (21.2, 155), (21.2, L), (19.2, L),
         (19.2, 155), (21.2, 152), (21.2, 148), (19.2, 145)])
    # GK08: aufgebohrte Enden (innen Ø17 → Ø18,63 auf 25,4 mm an beiden Enden)
    rr = et.rundrohr(25.0, 4.0, L)
    rr = et.cut(rr, et.zylinder((0, 0, -1), (0, 0, 1), 18.63, 26.4))
    out["GK08_RR25x4_Enden_aufgebohrt"] = et.cut(rr, et.zylinder((0, 0, L - 25.4), (0, 0, 1), 18.63, 26.4))
    # GK09: U 60×30×4 offen nach +y, Ende B als Sattel an Rundrohr Ø88,9 (Achse Y, Mitte z = L + 44,45 wie GK06)
    u = et.profil([(-30, -15), (30, -15), (30, 15), (26, 15), (26, -11), (-26, -11), (-26, 15), (-30, 15)], L + 40)
    out["GK09_U60x30x4_Sattel_an_RR88-9"] = et.cut(u, _zyl((0, 0, L + 44.45), (0, 1, 0), 88.9, 400))
    return out


def main():
    for name, form in teile().items():
        et.schreibe(form, name, ZIEL)
        print(name)


if __name__ == "__main__":
    main()
