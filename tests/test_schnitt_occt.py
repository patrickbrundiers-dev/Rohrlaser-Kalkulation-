"""Gegenprobe Schneidweg gegen OpenCascade als Dauertest (Algorithmus 2.0 Paket 2, Probe 7.1 aus
docs/system-audit/ALGORITHMUS_AUDIT_2026.md).

Der Schneidweg-Rechner rechnet Gehrungen und Rohr-Durchdringungen mit Formeln bzw. Integration. Hier baut OpenCascade
dieselben Körper (Außenmantel mit Eckradius nach schneidweg.radius), schneidet sie (BRepAlgoAPI_Section) und misst die
Schnittkurve mit GCPnts_AbscissaPoint, Toleranz 1e-9 (ohne Toleranz misst OCCT Ellipsen zu lang, AA-01).
Endkonturen (V-/U-Kerbe) gegen die geschlossene Formel: das OCCT-Werkzeug wäre selbst nur ein Vieleck.

Grenzen: Gehrung 0,001 mm, Durchdringung 0,005 mm (Integration 720 Schritte), Endkontur 0,02 mm.
Aufruf: python tests/test_schnitt_occt.py
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from OCP.BRepAdaptor import BRepAdaptor_Curve  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.GCPnts import GCPnts_AbscissaPoint  # noqa: E402
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec  # noqa: E402
from OCP.TopAbs import TopAbs_EDGE  # noqa: E402
from OCP.TopExp import TopExp_Explorer  # noqa: E402
from OCP.TopoDS import TopoDS  # noqa: E402

from rohrlaser import durchdringung as dd, endkontur as ek, optimierung as opt, schneidweg as sw, skizze as sk  # noqa: E402,E501

fehler = []


def pruef(fall, programm, soll, grenze):
    d = programm - soll
    print(f"{'ok    ' if abs(d) <= grenze else 'FEHLER'} {d:+.4f} mm  {programm:10.4f} gegen {soll:10.4f}  {fall}")
    if abs(d) > grenze:
        fehler.append(fall)


def mantel(form, a, b, r, z0, z1):
    """Außenkörper: Zylinder bzw. Quader a (x) × b (y) mit gerundeten Längskanten."""
    if form == "Rundrohr":
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, z0), gp_Dir(0, 0, 1)), a / 2, z1 - z0).Shape()
    box = BRepPrimAPI_MakeBox(gp_Pnt(-a / 2, -b / 2, z0), a, b, z1 - z0).Shape()
    if r <= 0:
        return box
    f = BRepFilletAPI_MakeFillet(box)
    ex = TopExp_Explorer(box, TopAbs_EDGE)
    while ex.More():
        e = TopoDS.Edge(ex.Current())
        c = BRepAdaptor_Curve(e)
        p0, p1 = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        if abs(p0.X() - p1.X()) < 1e-9 and abs(p0.Y() - p1.Y()) < 1e-9:
            f.Add(r, e)
        ex.Next()
    return f.Shape()


def schnittlaenge(a_, b_, zmin=None, zmax=None):
    s = BRepAlgoAPI_Section(a_, b_)
    s.Build()
    lg, ex = 0.0, TopExp_Explorer(s.Shape(), TopAbs_EDGE)
    while ex.More():
        c = BRepAdaptor_Curve(TopoDS.Edge(ex.Current()))
        zs = [c.Value(c.FirstParameter() + (c.LastParameter() - c.FirstParameter()) * i / 8).Z() for i in range(9)]
        if (zmax is None or max(zs) <= zmax) and (zmin is None or min(zs) >= zmin):
            lg += GCPnts_AbscissaPoint.Length_s(c, 1e-9)
        ex.Next()
    return lg


def halbraum(n):
    """Großer Quader, untere Seite = Ebene durch 0 mit Normale n."""
    box = BRepPrimAPI_MakeBox(gp_Pnt(-500, -500, 0), 1000, 1000, 500).Shape()
    z, nd = gp_Dir(0, 0, 1), gp_Dir(*n)
    t = gp_Trsf()
    if abs(z.Dot(nd)) < 1 - 1e-12:
        t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), z.Crossed(nd)), z.Angle(nd))
    return BRepBuilderAPI_Transform(box, t, True).Shape()


# A Gehrung (schneidweg.ende): Ebene z = tan(w) · x
for form, a, b, wand in (("Rundrohr", 42.4, None, 2.0), ("Quadratrohr", 40, 40, 3), ("Rechteckrohr", 60, 40, 3)):
    prof = dict(form=form, a=a, b=b, wand=wand)
    r = sw.radius(prof)
    koerper = mantel(form, a, b or a, r, -300, 300)
    for w in (15, 30, 45, 60):
        prog = sw.ende(prof, winkel=w)[0]
        occt = schnittlaenge(koerper, halbraum((-math.sin(math.radians(w)), 0, math.cos(math.radians(w)))), -250, 250)
        pruef(f"Gehrung {form} {a} r {r:g} {w}°", prog, occt, 0.001)


# B Durchdringung (durchdringung.ende): Gegenrohr um y gedreht (alpha) und in y versetzt (e)
def gegenrohr(g, alpha, e):
    k = mantel("Rundrohr" if g.form == dd.RUND else "Kasten", g.tief, g.quer, 0 if g.form == dd.RUND else g.r,
               -400, 400)
    t1, t2 = gp_Trsf(), gp_Trsf()
    t1.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)), math.radians(alpha))
    t2.SetTranslation(gp_Vec(0, e, 0))
    return BRepBuilderAPI_Transform(BRepBuilderAPI_Transform(k, t1, True).Shape(), t2, True).Shape()


for rohr_, gegen_, alpha, e in (
        (("rund", 33.7, None, 0), ("rund", 48.3, None, 0), 90, 0),
        (("rund", 33.7, None, 0), ("rund", 48.3, None, 0), 60, 0),
        (("rund", 33.7, None, 0), ("rund", 48.3, None, 0), 60, 5),
        (("rund", 33.7, None, 0), ("rund", 48.3, None, 0), 45, 3),
        (("rechteck", 40, 40, 6), ("rund", 60.3, None, 0), 90, 0),
        (("rechteck", 40, 40, 6), ("rund", 60.3, None, 0), 60, 0),
        (("rund", 33.7, None, 0), ("rechteck", 60, 60, 6), 60, 5),
        (("rechteck", 40, 30, 4), ("rechteck", 60, 60, 6), 75, 0)):
    rq, gq = dd.Querschnitt(*rohr_), dd.Querschnitt(*gegen_)
    prog = dd.ende(rq, gq, alpha, e)["laenge"]
    rk = mantel("Rundrohr" if rq.form == dd.RUND else "Kasten", rq.tief, rq.quer, 0 if rq.form == dd.RUND else rq.r,
                -300, 0)
    occt = schnittlaenge(rk, gegenrohr(gq, alpha, e), zmax=-1e-6)
    pruef(f"Durchdringung {rohr_[0]} {rohr_[1]} auf {gegen_[0]} {gegen_[1]} {alpha}° e {e}", prog, occt, 0.005)

# C Endkontur durch beide Wände (Kerbe Breite 20, Tiefe 15, ganz auf der ebenen Fläche): gerade + 2 × Mehrlänge
for form, a, wand in (("Quadratrohr", 40, 3), ("Rechteckrohr", 60, 3)):
    prof = sw.mit_radius(dict(form=form, a=a, b=a if form == "Quadratrohr" else 40, wand=wand), {})
    r = prof.get("radius") or sw.radius(prof)
    gerade = opt.schnittlaenge(form, prof["a"], prof["b"], wand, r=r)
    qs = sk.Querschnitt(prof)
    b, t = 20, 15
    for typ, mehr in ((ek.V_KERBE, 2 * math.hypot(b / 2, t) - b), (ek.U_KERBE, 2 * (t - b / 2) + math.pi * b / 2 - b)):
        k = dict(typ=typ, breite=b, tiefe=t, versatz=0, richtung=0)
        pruef(f"Endkontur {typ} {b}×{t} auf {form} {a} r {r:g}", ek.schnittlaenge(qs, k, gerade), gerade + 2 * mehr,
              0.02)

print("ALLE OK" if not fehler else f"{len(fehler)} FEHLER: {fehler}")
sys.exit(1 if fehler else 0)
