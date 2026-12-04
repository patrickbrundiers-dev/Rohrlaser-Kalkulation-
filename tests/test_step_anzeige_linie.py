"""Linienzüge der Kantenebene im STEP-Viewer mit nachgewiesener Abweichung (Entwicklungsauftrag C-2026-002, Paket 4,
Patrick 03.12.2026, Empfehlung F4: 400 Punkte weich, 2.000 hart).

Prüft (Testplan T-2026-002, TP-4.x):
- Wendel (V4) bleibt mit etwa 1.300 Punkten unter abw + Rundung statt 0,40 mm mit 324 Punkten (TP-4.1).
- Über 2.000 nötige Punkte: gleichmäßig reduziert, Abweichung gemessen, Kante unter „Kanten mit Warnung“ (TP-4.2).
- Knick eines B-Splines bleibt im Linienzug (TP-4.3).
- Kanten bis 400 Punkte und netz["l"] unverändert gegen das bisherige Verfahren (TP-4.4); Kennung kante:<Nr> (TP-4.5).
- Inspektor zeigt „Darstellung: höchstens x mm neben der exakten Kurve“ (TP-4.6).

Aufruf: python tests/test_step_anzeige_linie.py
"""
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
import step_geometrie as g  # noqa: E402
import step_kantenkatalog as kk  # noqa: E402

KURVEN = HIER / "step_kurven"
fehler = 0


def fall(name):
    def deko(fn):
        global fehler
        try:
            fn()
            print(f"OK     {name}")
        except AssertionError as e:
            fehler += 1
            print(f"FEHLER {name}: {e}")
        return fn
    return deko


def wendel(laenge, r=5.0, steigung=1.5):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.BRepLib import BRepLib
    from OCP.Geom import Geom_CylindricalSurface
    from OCP.Geom2d import Geom2d_Line
    from OCP.gp import gp_Ax3, gp_Dir, gp_Dir2d, gp_Pnt, gp_Pnt2d
    fl = Geom_CylindricalSurface(gp_Ax3(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), r)
    w = laenge / steigung * 2 * math.pi
    e = BRepBuilderAPI_MakeEdge(Geom2d_Line(gp_Pnt2d(0, 0), gp_Dir2d(2 * math.pi, steigung)), fl, 0.0,
                                math.hypot(w, laenge)).Edge()
    BRepLib.BuildCurves3d_s(e)
    return e


def abweichung_zug(e, z, k=40):
    """Unabhängig nachgemessen: größter Abstand der Kurve vom Linienzug z (je Abschnitt k Stellen der Kurve gegen
    den nächsten Abschnitt in der Nähe)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.TopoDS import TopoDS
    c = BRepAdaptor_Curve(TopoDS.Edge(e))
    pts = [tuple(z[i:i + 3]) for i in range(0, len(z), 3)]
    u0, u1 = c.FirstParameter(), c.LastParameter()
    m, j = 0.0, 0
    for s in range(k * len(pts) + 1):
        q = kk._xyz(c.Value(u0 + (u1 - u0) * s / (k * len(pts))))
        lo, hi = max(0, j - 3), min(len(pts) - 1, j + 4)
        d, jj = min((kk._abstand_strecke(q, pts[i], pts[i + 1]), i) for i in range(lo, hi))
        m, j = max(m, d), jj
    return m


def alt_anzeige(e, abw, winkel):
    """Linienzug wie vor Paket 4 (jeder n-te Punkt)."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GCPnts import GCPnts_TangentialDeflection
    from OCP.TopoDS import TopoDS
    c = BRepAdaptor_Curve(TopoDS.Edge(e))
    td = GCPnts_TangentialDeflection(c, winkel, abw, 2)
    n = td.NbPoints()
    schritt = max(1, math.ceil(n / 400))
    idx = list(range(1, n + 1, schritt))
    if idx[-1] != n:
        idx.append(n)
    out = []
    for q in (td.Value(i) for i in idx):
        out += [round(q.X(), 2), round(q.Y(), 2), round(q.Z(), 2)]
    return out


@fall("TP-4.1 Wendel r 5, P 1,5, L 100, abw 0,02: höchstens 0,02 + Rundung, nicht reduziert")
def _():
    e = wendel(100)
    info = {}
    z = kk.anzeige_linie(e, 0.02, 0.35, 0.0, info)
    assert not info["reduziert"] and 400 < len(z) // 3 <= kk.MAX_PUNKTE_HART, (len(z) // 3, info)
    assert info["abw_anzeige"] <= 0.02 + kk.RUNDUNG_NETZ + 1e-4, info
    assert abweichung_zug(e, z) <= 0.02 + kk.RUNDUNG_NETZ + 1e-4, abweichung_zug(e, z)
    alt = alt_anzeige(e, 0.02, 0.35)
    assert abweichung_zug(e, alt) > 0.2, "Befund B3-4 nicht nachgestellt"


@fall("TP-4.2 Wendel L 1.000: reduziert auf 2.000 Punkte, Abweichung gemessen, Kante mit Warnung")
def _():
    from rohrlaser import step_viewer as sv
    e = wendel(1000)
    info = {}
    z = kk.anzeige_linie(e, 0.02, 0.35, 0.0, info)
    assert info["reduziert"] and len(z) // 3 <= kk.MAX_PUNKTE_HART, (len(z) // 3, info)
    assert info["abw_anzeige"] > 0.02 + kk.RUNDUNG_NETZ, info
    assert abweichung_zug(e, z) <= info["abw_anzeige"] + 1e-3, (abweichung_zug(e, z), info)
    d = dict(info, nr=0, rolle=kk.MODELL)
    assert sv.darstellung_grob(d) and any("Darstellung bis" in w for w in sv.kante_warnungen(d))


@fall("TP-4.3 B-Spline mit Knick und dichten Stützpunkten: Knickpunkt bleibt im Zug")
def _():
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.collections import (Array1_double as TColStd_Array1OfReal, Array1_gp_Pnt as TColgp_Array1OfPnt,
                                 Array1_int as TColStd_Array1OfInteger)
    from OCP.Geom import Geom_BSplineCurve
    from OCP.gp import gp_Pnt
    # Grad 2, Knoten 0..100, an Knoten 50 Vielfachheit 2 (= Grad): Tangente springt dort (Knick)
    knoten = [float(u) for u in range(101)]
    mult = [3] + [2 if u == 50 else 1 for u in range(1, 100)] + [3]
    n_pol = sum(mult) - 2 - 1
    P = TColgp_Array1OfPnt(1, n_pol)
    for i in range(n_pol):
        x = 100.0 * i / (n_pol - 1)
        P.SetValue(i + 1, gp_Pnt(x, 3.0 * math.sin(x / 2.0) + max(0.0, x - 50) * 0.8, 0.0))
    K, M = TColStd_Array1OfReal(1, len(knoten)), TColStd_Array1OfInteger(1, len(knoten))
    for i, (u, m) in enumerate(zip(knoten, mult), 1):
        K.SetValue(i, u)
        M.SetValue(i, m)
    kurve = Geom_BSplineCurve(P, K, M, 2)
    e = BRepBuilderAPI_MakeEdge(kurve).Edge()
    knick = kurve.Value(50.0)
    info = {}
    z = kk.anzeige_linie(e, 0.0005, 0.05, 0.0, info)
    assert info, f"nur {len(z) // 3} Punkte: Test braucht über 400"
    pts = [tuple(z[i:i + 3]) for i in range(0, len(z), 3)]
    ziel = (round(knick.X(), 2), round(knick.Y(), 2), round(knick.Z(), 2))
    assert ziel in pts, (ziel, len(pts))


@fall("TP-4.3b Polylinie mit 2.500 Knicken: harte Grenze 2.000 Punkte gilt trotzdem (Codex #795)")
def _():
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.collections import (Array1_double as TColStd_Array1OfReal, Array1_gp_Pnt as TColgp_Array1OfPnt,
                                 Array1_int as TColStd_Array1OfInteger)
    from OCP.Geom import Geom_BSplineCurve
    from OCP.gp import gp_Pnt
    n = 2500                                    # Grad 1: jeder innere Knoten ist ein Knick (Zickzack 1 mm)
    P = TColgp_Array1OfPnt(1, n)
    K, M = TColStd_Array1OfReal(1, n), TColStd_Array1OfInteger(1, n)
    for i in range(n):
        P.SetValue(i + 1, gp_Pnt(float(i), 1.0 if i % 2 else 0.0, 0.0))
        K.SetValue(i + 1, float(i))
        M.SetValue(i + 1, 2 if i in (0, n - 1) else 1)
    e = BRepBuilderAPI_MakeEdge(Geom_BSplineCurve(P, K, M, 1)).Edge()
    info = {}
    z = kk.anzeige_linie(e, 0.01, 0.05, 0.0, info)
    assert len(z) // 3 <= kk.MAX_PUNKTE_HART and info.get("reduziert"), (len(z) // 3, info)
    assert info["abw_anzeige"] > 0.01, info               # der Verlust steht gemessen in der Anzeige


@fall("TP-4.4/4.5 Prüf-STEPs: Kanten bis 400 Punkte und netz['l'] unverändert, Kennung = Katalognummer")
def _():
    from rohrlaser import step_viewer as sv
    for name in ("C02_QR50x3_Kreisbogen", "C06_QR50x3_BSpline", "C11_RR60-3x3_Naht", "T13_Kegelrohr_60_40"):
        g.einstellen({"netz_kanten": True})
        try:
            t = g.analysiere_datei(str(KURVEN / f"{name}.step"), True)[0]
        finally:
            g.einstellen({})
        g.einstellen({"netz_kanten": False})
        try:
            t0 = g.analysiere_datei(str(KURVEN / f"{name}.step"), True)[0]
        finally:
            g.einstellen({})
        assert t.netz["l"] == t0.netz["l"], name
        if name.startswith("C02"):
            assert t.netz.get("ka"), "Kantenkatalog fehlt"
        for d in t.netz.get("ka") or ():
            if "abw_anzeige" not in d and d["rolle"] != kk.ENTARTET:
                assert len(d["z"]) // 3 <= kk.MAX_PUNKTE_ANZEIGE, (name, d["nr"])
        if t.netz.get("ka"):
            anzeige = sv.kanten_ebene(dict(t.netz), t.netz, sv.KANTEN_ALLE)
            assert anzeige["li"]["KA"] == [f"{sv.KANTE}{d['nr']}" for d in t.netz["ka"] if len(d.get("z") or ()) >= 6]


@fall("TP-4.4 bis 400 Punkte bitgleich zum bisherigen Verfahren")
def _():
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.gp import gp_Ax2, gp_Circ, gp_Dir, gp_Pnt
    e = BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 50.0)).Edge()
    info = {}
    assert kk.anzeige_linie(e, 0.05, 0.35, 0.0, info) == alt_anzeige(e, 0.05, 0.35) and not info


@fall("TP-4.6 Inspektor: Darstellung höchstens x mm neben der exakten Kurve")
def _():
    from rohrlaser import step_viewer as sv
    info = {}
    kk.anzeige_linie(wendel(100), 0.02, 0.35, 0.0, info)
    d = dict(info, nr=0, kurve="B-Spline", laenge=1.0, rolle=kk.MODELL, flaechen="A", tol=1e-7)
    zeilen = dict(sv.kante_info(dict(ka=[d]), 0))
    assert zeilen["Darstellung"].startswith("höchstens 0,0") and "exakten Kurve" in zeilen["Darstellung"], zeilen
    assert not sv.darstellung_grob(d)


if __name__ == "__main__":
    print("Fehler:", fehler)
    sys.exit(1 if fehler else 0)
