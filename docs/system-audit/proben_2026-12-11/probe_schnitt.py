"""Gegenprobe Paket 0: Schnittlängen des Schneidweg-Rechners / Endkontur / Durchdringung gegen OpenCascade (B-Rep)."""
import math, sys, json
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "programm"))
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeBox, BRepPrimAPI_MakePrism
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Transform
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopoDS import TopoDS
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.GCPnts import GCPnts_AbscissaPoint
from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir, gp_Vec, gp_Trsf, gp_Ax1
from rohrlaser import schneidweg as sw, durchdringung as dd, endkontur as ek, skizze as sk, optimierung as opt

def rohr_aussen(form, a, b, r, z0, z1):
    if form == "Rundrohr":
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, z0), gp_Dir(0, 0, 1)), a / 2, z1 - z0).Shape()
    box = BRepPrimAPI_MakeBox(gp_Pnt(-a / 2, -b / 2, z0), a, b, z1 - z0).Shape()   # a in x, b in y
    if r <= 0:
        return box
    f = BRepFilletAPI_MakeFillet(box)
    ex = TopExp_Explorer(box, TopAbs_EDGE)
    while ex.More():
        e = TopoDS.Edge(ex.Current()); c = BRepAdaptor_Curve(e)
        p0, p1 = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        if abs(p0.X() - p1.X()) < 1e-9 and abs(p0.Y() - p1.Y()) < 1e-9:
            f.Add(r, e)
        ex.Next()
    return f.Shape()

def kanten_laenge(shape, zmax=None, zmin=None):
    lg = 0.0; ex = TopExp_Explorer(shape, TopAbs_EDGE)
    while ex.More():
        c = BRepAdaptor_Curve(TopoDS.Edge(ex.Current()))
        zs = [c.Value(c.FirstParameter() + (c.LastParameter() - c.FirstParameter()) * i / 8).Z() for i in range(9)]
        if (zmax is None or max(zs) <= zmax) and (zmin is None or min(zs) >= zmin):
            lg += GCPnts_AbscissaPoint.Length_s(c)
        ex.Next()
    return lg

def schnitt(a_, b_):
    s = BRepAlgoAPI_Section(a_, b_); s.Build(); return s.Shape()

def ebene_halbraum(nx, ny, nz):
    """grosser Quader als Werkzeug, untere Seite = Ebene durch 0 mit Normale n"""
    n = gp_Dir(nx, ny, nz)
    box = BRepPrimAPI_MakeBox(gp_Pnt(-500, -500, 0), 1000, 1000, 500).Shape()
    t = gp_Trsf(); z = gp_Dir(0, 0, 1)
    ax = z.Crossed(n) if abs(z.Dot(n)) < 1 - 1e-12 else None
    if ax is not None:
        t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), ax), z.Angle(n))
    return BRepBuilderAPI_Transform(box, t, True).Shape()

erg = []
def zeile(fall, programm, occt):
    d = programm - occt
    erg.append(dict(fall=fall, programm=round(programm, 4), occt=round(occt, 4), diff=round(d, 4),
                    rel=round(100 * d / occt, 4) if occt else None))

# --- A Gehrung einachsig (schneidweg.ende) ---------------------------------------------------------
for form, a, b, wand in (("Rundrohr", 42.4, None, 2.0), ("Quadratrohr", 40, 40, 3), ("Rechteckrohr", 60, 40, 3)):
    prof = dict(form=form, a=a, b=b, wand=wand)
    r = sw.radius(prof)
    tool_solid = rohr_aussen(form, a, b or a, r, -300, 300)
    for w in (15, 30, 45, 60):
        t = math.tan(math.radians(w))
        prog, sch = sw.ende(prof, winkel=w)
        n = (-math.sin(math.radians(w)), 0, math.cos(math.radians(w)))      # Ebene z = tan(w) * x (über a)
        occt = kanten_laenge(schnitt(tool_solid, ebene_halbraum(*n)), zmax=250, zmin=-250)
        zeile(f"Gehrung {form} {a}x{b or a} r={r:g} {w}°", prog, occt)

# --- B Durchdringung (durchdringung.ende) -------------------------------------------------------------
def gegen_koerper(g, alpha, versatz):
    k = rohr_aussen("Rundrohr" if g.form == dd.RUND else "Kasten", g.tief, g.quer, g.r if g.form != dd.RUND else 0, -400, 400)
    t1 = gp_Trsf(); t1.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)), math.radians(alpha))
    t2 = gp_Trsf(); t2.SetTranslation(gp_Vec(0, versatz, 0))
    return BRepBuilderAPI_Transform(BRepBuilderAPI_Transform(k, t1, True).Shape(), t2, True).Shape()

for (rf, rq, rt, rr), (gf, gq, gt, gr), alpha, e in (
        (("rund", 33.7, None, 0), ("rund", 48.3, None, 0), 90, 0),
        (("rund", 33.7, None, 0), ("rund", 48.3, None, 0), 60, 0),
        (("rund", 33.7, None, 0), ("rund", 48.3, None, 0), 60, 5),
        (("rund", 33.7, None, 0), ("rund", 48.3, None, 0), 45, 3),
        (("rechteck", 40, 40, 6), ("rund", 60.3, None, 0), 90, 0),
        (("rechteck", 40, 40, 6), ("rund", 60.3, None, 0), 60, 0),
        (("rund", 33.7, None, 0), ("rechteck", 60, 60, 6), 60, 5),
        (("rechteck", 40, 30, 4), ("rechteck", 60, 60, 6), 75, 0)):
    rohr = dd.Querschnitt(rf, rq, rt, rr); gegen = dd.Querschnitt(gf, gq, gt, gr)
    prog = dd.ende(rohr, gegen, alpha, e)["laenge"]
    rk = rohr_aussen("Rundrohr" if rohr.form == dd.RUND else "Kasten", rohr.tief, rohr.quer, rohr.r if rohr.form != dd.RUND else 0, -300, 0)
    occt = kanten_laenge(schnitt(rk, gegen_koerper(gegen, 90 - alpha if False else alpha, e)), zmax=-1e-6)
    zeile(f"Durchdringung {rf} {rq}x{rt or rq} r{rr} auf {gf} {gq}x{gt or gq} r{gr} α={alpha}° e={e}", prog, occt)

# --- C Endkontur V-Kerbe / Bogen konkav (endkontur.schnittlaenge) ---------------------------------------
def kontur_werkzeug(qs_fn_d, B, H, n=400):
    """Werkzeug: oberhalb der Fläche z = -d(v), durch das ganze Rohr in u (= x)"""
    pts = []
    for i in range(n + 1):
        v = -H / 2 - 1 + (H + 2) * i / n
        pts.append((v, -qs_fn_d(v)))
    poly = BRepBuilderAPI_MakePolygon()
    for v, z in pts:
        poly.Add(gp_Pnt(-200, v, z))
    poly.Add(gp_Pnt(-200, pts[-1][0], 100)); poly.Add(gp_Pnt(-200, pts[0][0], 100)); poly.Close()
    f = BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    return BRepPrimAPI_MakePrism(f, gp_Vec(400, 0, 0)).Shape()

for form, a, wand, k in (("Quadratrohr", 40, 3, dict(typ="V-Kerbe", breite=20, tiefe=15, versatz=0, richtung=0)),
                         ("Quadratrohr", 40, 3, dict(typ="U-Kerbe", breite=20, tiefe=15, versatz=0, richtung=0)),
                         ("Rundrohr", 42.4, 2, dict(typ="V-Kerbe", breite=20, tiefe=15, versatz=0, richtung=0))):
    prof = dict(form=form, a=a, b=a, wand=wand)
    qs = sk.Querschnitt(prof)
    gerade = opt.schnittlaenge(form, a, a, wand)
    prog = ek.schnittlaenge(qs, k, gerade)
    b, t = k["breite"], k["tiefe"]
    if k["typ"] == "V-Kerbe":
        dfn = lambda v: max(0.0, t * (1 - abs(v) / (b / 2)))
    else:
        dfn = lambda v: ek._kerbe_u(v, b, t)
    r = sw.radius(prof)
    rk = rohr_aussen(form, a, a, r, -300, 50)
    occt = kanten_laenge(schnitt(rk, kontur_werkzeug(dfn, a, a)), zmax=1e-6)
    zeile(f"Endkontur {k['typ']} {b}x{t} auf {form} {a} r={r:g}", prog, occt)

print(json.dumps(erg, indent=1, ensure_ascii=False))
