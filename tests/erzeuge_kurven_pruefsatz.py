"""Kurven-Prüfsatz (NexTube-Recherche „STEP-Import und Konturerkennung“, Patrick 30.11.2026, Paket K2).

Die Recherche verlangt Testfälle CURVE-001 … 010 je Kurvenart (Gerade, Kreis, Ellipse, Hyperbel/Parabel, B-Spline,
Bézier, Offset, beschnittene Kurve, gemischte Kontur, Naht) und dazu Rohrfälle mit Freiformfenster, Fasen und
veränderlichem Querschnitt. Die Konturtypen je Profilart prüft die Konturen-Matrix (eigener Prüfsatz); hier geht es
nur um die Kurvenarten.

Jedes Fenster geht senkrecht durch die obere Wand eines Quadratrohrs QR 50×3 R 6 (L 400, Mitte z = 200): die
Schnittkante auf der Außenfläche ist dann genau die Konstruktionskurve. Der Sollwert der Schnittlänge kommt aus der
Konstruktionskurve (GCPnts_AbscissaPoint auf der Geom-Kurve), nicht aus der Messung.

Grenze: OpenCascade 8.0.1 schreibt Flächen über Offsetkurven nicht in die STEP; C08 ist deshalb der Fall „STEP mit
fehlerhaften Flächen“ (muss klar als nicht messbar kommen). Die Ellipse (C03) kommt nach dem Schneiden als B-Spline in
die Datei, 0,07 mm kürzer als die ideale Ellipse: Abweichung des Erzeugens, nicht des Einlesens.

Ausgabe: tests/step_kurven/*.step und tests/daten/kurven_pruefsatz_soll.json.
Aufruf: python tests/erzeuge_kurven_pruefsatz.py [ZIEL]
"""
import json
import math
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER))

from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace,  # noqa: E402
                                BRepBuilderAPI_MakeWire)
from OCP.BRepFilletAPI import BRepFilletAPI_MakeChamfer  # noqa: E402
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism  # noqa: E402
from OCP.GC import GC_MakeArcOfCircle, GC_MakeSegment  # noqa: E402
from OCP.GCPnts import GCPnts_AbscissaPoint  # noqa: E402
from OCP.Geom import (Geom_BezierCurve, Geom_Circle, Geom_Ellipse, Geom_Hyperbola, Geom_OffsetCurve,  # noqa: E402
                      Geom_Parabola, Geom_TrimmedCurve)
from OCP.GeomAdaptor import GeomAdaptor_Curve  # noqa: E402
from OCP.GeomAPI import GeomAPI_Interpolate  # noqa: E402
try:  # OCP >= 7.8
    from OCP.collections import Array1_gp_Pnt as TColgp_Array1OfPnt, HArray1_gp_Pnt as TColgp_HArray1OfPnt
except ImportError:  # ältere OCP-Versionen
    from OCP.TColgp import TColgp_Array1OfPnt, TColgp_HArray1OfPnt
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Vec  # noqa: E402

import erzeuge_testteile as et  # noqa: E402

ZIEL = Path(sys.argv[1]) if len(sys.argv) > 1 else HIER / "step_kurven"
SOLL_DATEI = HIER / "daten" / "kurven_pruefsatz_soll.json"
L, Z0 = 400.0, 200.0
B, T, R = 50.0, 3.0, 6.0
Y = 0.0     # Ebene der Konstruktion; das Prisma läuft in +Y durch die obere Wand


def p(x, z):
    """Punkt der Konstruktion: x quer, z längs ab Rohrmitte."""
    return gp_Pnt(x, Y, Z0 + z)


def ebene(x0=0.0, z0=0.0):
    """Achse der Konstruktionsebene (Normale +Y, X-Richtung längs = Rohrachse)."""
    return gp_Ax2(p(x0, z0), gp_Dir(0, 1, 0), gp_Dir(0, 0, 1))


def laenge(kurve, u0=None, u1=None):
    a = GeomAdaptor_Curve(kurve)
    if u0 is None:
        return GCPnts_AbscissaPoint.Length_s(a)
    return GCPnts_AbscissaPoint.Length_s(a, u0, u1)


def kante(kurve, u0=None, u1=None):
    if u0 is None:
        return BRepBuilderAPI_MakeEdge(kurve).Edge()
    return BRepBuilderAPI_MakeEdge(kurve, u0, u1).Edge()


def fenster(shape, kanten):
    """Obere Wand mit dem geschlossenen Umriss aus kanten senkrecht schneiden."""
    w = BRepBuilderAPI_MakeWire()
    for e in kanten:
        w.Add(e)
    face = BRepBuilderAPI_MakeFace(w.Wire()).Face()
    return et.cut(shape, BRepPrimAPI_MakePrism(face, gp_Vec(0, 100, 0)).Shape())


def rohr():
    return et.kastenrohr(B, B, T, L, R)


def strecke(a, b):
    k = GC_MakeSegment(p(*a), p(*b)).Value()
    return kante(k), math.dist(a, b)


def interpol(punkte, periodisch):
    arr = TColgp_HArray1OfPnt(1, len(punkte))
    for i, q in enumerate(punkte, start=1):
        arr.SetValue(i, p(*q))
    ip = GeomAPI_Interpolate(arr, periodisch, 1e-7)
    ip.Perform()
    return ip.Curve()


def bauen():
    teile = {}

    def ablegen(name, shape, kurven, soll, art, hinweis):
        et.schreibe(shape, name, ZIEL)
        teile[name] = dict(kurven=kurven, schnittlaenge=round(soll, 4), art=art, hinweis=hinweis)

    # C01 Gerade: Rechteckfenster 30 × 16, nur Strecken
    ecken = [(-8, -15), (8, -15), (8, 15), (-8, 15)]
    ks = [strecke(ecken[i], ecken[(i + 1) % 4]) for i in range(4)]
    ablegen("C01_QR50x3_Gerade", fenster(rohr(), [k for k, _ in ks]), ["Gerade"], sum(n for _, n in ks),
            "Fenster", "Rechteck 30 × 16 aus vier Strecken")

    # C02 Kreis und Kreisbogen: Langloch 40 × 12 (zwei Halbkreise, zwei Strecken)
    r, h = 6.0, 14.0
    s1, _ = strecke((-r, -h), (-r, h))
    b1 = kante(GC_MakeArcOfCircle(p(-r, h), p(0, h + r), p(r, h)).Value())
    s2, _ = strecke((r, h), (r, -h))
    b2 = kante(GC_MakeArcOfCircle(p(r, -h), p(0, -h - r), p(-r, -h)).Value())
    ablegen("C02_QR50x3_Kreisbogen", fenster(rohr(), [s1, b1, s2, b2]), ["Gerade", "Kreis"],
            4 * h + 2 * math.pi * r, "Langloch", "Langloch 40 × 12: 2 × 28 + π · 12")

    # C03 Ellipse: Fenster Halbachsen 15 (längs) × 8 (quer)
    el = Geom_Ellipse(ebene(), 15.0, 8.0)
    ablegen("C03_QR50x3_Ellipse", fenster(rohr(), [kante(el)]), ["Ellipse"], laenge(el), "Fenster",
            "Ellipse 30 × 16, Umfang numerisch an der Konstruktionskurve")

    # C04 Hyperbel: Ast a = 10, b = 6, t von −1 bis 1, mit einer Strecke geschlossen
    hy = Geom_Hyperbola(ebene(0.0, -12.0), 10.0, 6.0)
    q0, q1 = hy.Value(-1.0), hy.Value(1.0)
    sh = kante(GC_MakeSegment(q1, q0).Value())
    ablegen("C04_QR50x3_Hyperbel", fenster(rohr(), [kante(hy, -1.0, 1.0), sh]), ["Hyperbel", "Gerade"],
            laenge(hy, -1.0, 1.0) + q0.Distance(q1), "Fenster", "Hyperbelast a 10 b 6, t −1 … 1, Sehne")

    # C05 Parabel: Brennweite 4, Parameter −8 … 8, mit einer Strecke geschlossen
    pa = Geom_Parabola(ebene(0.0, -4.0), 4.0)
    q0, q1 = pa.Value(-8.0), pa.Value(8.0)
    ablegen("C05_QR50x3_Parabel", fenster(rohr(), [kante(pa, -8.0, 8.0), kante(GC_MakeSegment(q1, q0).Value())]),
            ["Parabel", "Gerade"], laenge(pa, -8.0, 8.0) + q0.Distance(q1), "Fenster",
            "Parabel f 4, Parameter −8 … 8, Sehne")

    # C06 B-Spline: geschlossener Freiformumriss durch 7 Punkte (Freiformfenster, TUBE-006)
    bs = interpol([(0, -22), (10, -14), (13, 0), (6, 16), (-4, 20), (-12, 6), (-10, -12)], True)
    ablegen("C06_QR50x3_BSpline", fenster(rohr(), [kante(bs)]), ["B-Spline"], laenge(bs), "Freiform",
            "periodischer B-Spline durch 7 Punkte")

    # C07 Bézier: Bogen über 5 Pole, mit einer Strecke geschlossen
    pole = TColgp_Array1OfPnt(1, 5)
    for i, q in enumerate([(-8, -18), (14, -10), (16, 6), (2, 20), (-8, 18)], start=1):
        pole.SetValue(i, p(*q))
    bz = Geom_BezierCurve(pole)
    sb, nb = strecke((-8, 18), (-8, -18))
    ablegen("C07_QR50x3_Bezier", fenster(rohr(), [kante(bz), sb]), ["Bézier", "Gerade"], laenge(bz) + nb,
            "Freiform", "Bézier mit 5 Polen, Sehne")

    # C08 Offset: Offsetkurve 3 mm um einen geschlossenen B-Spline
    basis = interpol([(0, -14), (8, -6), (8, 8), (0, 14), (-8, 8), (-8, -6)], True)
    of = Geom_OffsetCurve(basis, 3.0, gp_Dir(0, -1, 0))     # nach außen (Normale der Ebene ist +Y)
    # OpenCascade 8.0.1 schreibt die Wandflächen über einer Offsetkurve nicht in die STEP (die Datei hat dann eine
    # offene Schale). Der Fall bleibt als „fehlerhafte Flächen“ im Satz: das Programm muss es klar melden.
    et.schreibe(fenster(rohr(), [kante(of)]), "C08_QR50x3_Offset", ZIEL)
    teile["C08_QR50x3_Offset"] = dict(kurven=["Offset"], schnittlaenge=None, art="fehlerhaft",
                                      erwartet="nicht messbar",
                                      hinweis="Offsetkurve 3 mm um einen B-Spline; der STEP-Schreiber lässt die "
                                              "Wandflächen weg (offene Schale): muss als nicht messbar mit Grund kommen")

    # C09 beschnittene Kurve: Halbkreis R 12 (Geom_TrimmedCurve) und Strecke (D-Form)
    kr = Geom_TrimmedCurve(Geom_Circle(ebene(), 12.0), 0.0, math.pi)
    a_, e_ = kr.Value(kr.FirstParameter()), kr.Value(kr.LastParameter())
    ablegen("C09_QR50x3_Beschnitten", fenster(rohr(), [kante(kr), kante(GC_MakeSegment(e_, a_).Value())]),
            ["Kreis", "Gerade"], math.pi * 12 + 24, "Fenster", "Halbkreis R 12 als beschnittene Kurve + 24")

    # C10 gemischte Kontur: Strecke + Kreisbogen + B-Spline in einem Umriss
    g, ng = strecke((-12, -10), (6, -10))
    bo = GC_MakeArcOfCircle(p(6, -10), p(14, -2), p(6, 6)).Value()
    sp = interpol([(6, 6), (0, 16), (-10, 12), (-14, 0), (-12, -10)], False)
    ablegen("C10_QR50x3_Gemischt", fenster(rohr(), [g, kante(bo), kante(sp)]), ["Gerade", "Kreis", "B-Spline"],
            ng + laenge(bo) + laenge(sp), "Freiform", "Strecke + Kreisbogen + B-Spline")

    # C11 Naht: Rundrohr 60,3 × 3, Bohrung Ø 20 radial genau über der Naht des Außenzylinders (+X)
    rr = et.cut(et.rundrohr(60.3, 3.0, L), et.zylinder((0, 0, Z0), (1, 0, 0), 20.0, 100.0))
    et.schreibe(rr, "C11_RR60-3x3_Naht", ZIEL)
    teile["C11_RR60-3x3_Naht"] = dict(kurven=["B-Spline"], schnittlaenge=67.0129, art="Bohrung",
                                      hinweis="wie R04 (2D-Schnitt radial), die Naht des Mantels läuft durch die "
                                              "Bohrung und darf nicht als Schnitt zählen")

    # T09 Fase am Ende: QR 50 × 3, Außenkanten von Ende B 2 mm gefast (konstruktive Kanten, kein Laserschnitt)
    q = rohr()
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool
    fa = BRepFilletAPI_MakeChamfer(q)
    ex = TopExp_Explorer(q, TopAbs_EDGE)
    while ex.More():
        e = TopoDS.Edge(ex.Current())
        from OCP.TopExp import TopExp
        v0, v1 = TopExp.FirstVertex_s(e), TopExp.LastVertex_s(e)
        z0, z1 = BRep_Tool.Pnt_s(v0).Z(), BRep_Tool.Pnt_s(v1).Z()
        x0 = BRep_Tool.Pnt_s(v0)
        if abs(z0 - L) < 1e-6 and abs(z1 - L) < 1e-6 and max(abs(x0.X()), abs(x0.Y())) > B / 2 - T / 2:
            fa.Add(2.0, e)
        ex.Next()
    et.schreibe(fa.Shape(), "T09_QR50x3_Fase_Ende", ZIEL)
    teile["T09_QR50x3_Fase_Ende"] = dict(kurven=[], schnittlaenge=None, art="Ende",
                                         hinweis="Fase 2 mm an Ende B: keine Kante darf fehlen, Schneidweg-Bilanz ohne "
                                                 "fehlende Kante")

    # T13 veränderlicher Querschnitt: Rundrohr, das sich von Ø 60 auf Ø 40 verjüngt (Wand 3)
    def kreisdraht(rad, z):
        return BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(Geom_Circle(gp_Ax2(gp_Pnt(0, 0, z), gp_Dir(0, 0, 1)),
                                                                           rad)).Edge()).Wire()
    aus = BRepOffsetAPI_ThruSections(True, True)
    aus.AddWire(kreisdraht(30.0, 0.0))
    aus.AddWire(kreisdraht(20.0, L))
    inn = BRepOffsetAPI_ThruSections(True, True)
    inn.AddWire(kreisdraht(27.0, -1e-3))
    inn.AddWire(kreisdraht(17.0, L + 1e-3))
    et.schreibe(et.cut(aus.Shape(), inn.Shape()), "T13_Kegelrohr_60_40", ZIEL)
    teile["T13_Kegelrohr_60_40"] = dict(kurven=[], schnittlaenge=None, art="Profil",
                                        hinweis="Querschnitt nicht konstant: darf nicht als Rundrohr Ø 60 oder Ø 40 "
                                                "ohne Hinweis gelten")

    SOLL_DATEI.write_text(json.dumps(dict(
        stand="30.11.2026", toleranz=dict(laenge_mm=0.1, laenge_rel=0.002),
        hinweis="Sollwerte aus den Konstruktionskurven (GCPnts_AbscissaPoint), nicht aus der Messung",
        teile=teile), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return teile


if __name__ == "__main__":
    for n, d in bauen().items():
        print(n, d["schnittlaenge"], d["hinweis"])
