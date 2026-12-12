"""Exakte Kurvenprüfung im Kantenkatalog (Entwicklungsauftrag C-2026-002, Pakete 3 und 3b, Patrick 03.12.2026).

Prüft (Testplan T-2026-002, TP-3.x):
- 3D-Kurve gegen Flächenkurve exakt (BRepLib_ValidateEdge): eine Beule von 0,05 mm, die 23 feste Stellen übersehen,
  wird gefunden; ohne Beule kein Fehlalarm; 20 Beulen an zufälligen Stellen alle gefunden (TP-3.1 bis 3.3).
- Kurven-Prüfsatz: exakt nie kleiner als die Stichprobe, Nachweis exakt, nie fehlgeschlagen (TP-3.4, TP-3.5).
- abw_linie mit Maximumsuche: Knick eines B-Splines zwischen den festen Stellen gefunden; Kreis unter der
  analytischen Obergrenze und nicht kleiner als vorher (TP-3.6, TP-3.7).
- Zeitbudget: Modellkanten Stichprobe (Hinweis), Schnittkanten exakt (TP-3.8); Dauer je Kante (TP-3.9).
- Über MAX_KANTEN_2D3D: Schnittkanten geprüft, Modellkanten nicht (TP-3.10, auch tests/test_step_pruefprofil.py).

Aufruf: python tests/test_step_kurvenpruefung.py
"""
import math
import os
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
import step_geometrie as g  # noqa: E402
import step_kantenkatalog as kk  # noqa: E402

KURVEN = HIER / "step_kurven"
SATZ = ["C01_QR50x3_Gerade", "C02_QR50x3_Kreisbogen", "C03_QR50x3_Ellipse", "C04_QR50x3_Hyperbel",
        "C05_QR50x3_Parabel", "C06_QR50x3_BSpline", "C07_QR50x3_Bezier", "C08_QR50x3_Offset", "C09_QR50x3_Beschnitten",
        "C10_QR50x3_Gemischt", "C11_RR60-3x3_Naht", "T09_QR50x3_Fase_Ende", "T13_Kegelrohr_60_40"]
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


def kante_mit_beulen(beulen, laenge=100.0):
    """Gerade Kante auf einer Ebene; die Flächenkurve hat Beulen [(x, Höhe, Breite)] (gerade Abschnitte dazwischen)."""
    from OCP.BRep import BRep_Builder
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeFace
    from OCP.collections import (Array1_double as TColStd_Array1OfReal, Array1_gp_Pnt2d as TColgp_Array1OfPnt2d,
                                 Array1_int as TColStd_Array1OfInteger)
    from OCP.Geom import Geom_Line, Geom_Plane
    from OCP.Geom2d import Geom2d_BSplineCurve
    from OCP.gp import gp_Dir, gp_Pln, gp_Pnt, gp_Pnt2d
    pts = [(0.0, 0.0)]
    for x, h, b in sorted(beulen):
        pts += [(x - b / 2, 0.0), (x, h), (x + b / 2, 0.0)]
    pts.append((laenge, 0.0))
    n = len(pts)
    P, K, M = TColgp_Array1OfPnt2d(1, n), TColStd_Array1OfReal(1, n), TColStd_Array1OfInteger(1, n)
    for i, (x, y) in enumerate(pts, 1):
        P.SetValue(i, gp_Pnt2d(x, y))
        K.SetValue(i, x)
        M.SetValue(i, 2 if i in (1, n) else 1)
    pc = Geom2d_BSplineCurve(P, K, M, 1)
    flaeche = BRepBuilderAPI_MakeFace(Geom_Plane(gp_Pln(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1))), -10, laenge + 10, -10, 10,
                                      1e-7).Face()
    e = BRepBuilderAPI_MakeEdge(Geom_Line(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)), 0.0, laenge).Edge()
    b = BRep_Builder()
    b.UpdateEdge(e, pc, flaeche, 1e-7)
    b.SameParameter(e, True)
    b.SameRange(e, True)
    return e, flaeche


@fall("TP-3.1 Beule 0,05 mm bei u = 2,27: exakt gefunden, 23 Stellen übersehen sie, Kante unter Warnung")
def _():
    from rohrlaser import step_viewer as sv
    e, f = kante_mit_beulen([(2.27, 0.05, 0.95)])
    m, ohne, nw = kk._abw_2d3d(e, [f])
    assert m >= 0.049 and nw == kk.EXAKT and ohne == 0, (m, nw)
    alt, _, nw2 = kk._abw_2d3d(e, [f], exakt=False)
    assert alt < 0.01 and nw2 == kk.STICHPROBE, alt          # das war der Befund B3-1
    assert sv.kante_warnungen(dict(abw_2d3d=round(m, 6))), "keine Warnung"


@fall("TP-3.1b Kante ohne SameParameter: OpenCascade rechnet nur genähert, Nachweis stichprobe (Codex #794)")
def _():
    from OCP.BRep import BRep_Builder
    e, f = kante_mit_beulen([(50.0, 0.05, 2.0)])
    BRep_Builder().SameParameter(e, False)
    m, _, nw = kk._abw_2d3d(e, [f])
    assert nw == kk.STICHPROBE and m is not None, (m, nw)


@fall("TP-3.1c Instanz (verschobene Kopie): exakte Prüfung misst nicht die Verschiebung mit (CI #794)")
def _():
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Trsf, gp_Vec
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(300, 0, 0))
    s = BRepPrimAPI_MakeBox(10, 20, 30).Shape().Moved(TopLoc_Location(t))
    m = g.TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(s, TopAbs_EDGE, TopAbs_FACE, m)
    for i in range(1, m.Extent() + 1):
        w, _, nw = kk._abw_2d3d(TopoDS.Edge(m.FindKey(i)), [TopoDS.Face(f) for f in m.FindFromIndex(i)])
        assert w < 1e-6 and nw == kk.EXAKT, (i, w, nw)
    # Kante und Fläche in verschiedenen Lagen (nur die Kante bewegt): exakt im System der Fläche
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    e = TopoDS.Edge(m.FindKey(1))
    f = TopoDS.Face(m.FindFromIndex(1).First())
    k = kk._kurve_im_flaechensystem(BRepAdaptor_Curve(e), BRepAdaptor_Curve(e, f))
    assert k is not None


@fall("TP-3.2 ohne Beule: kein Fehlalarm")
def _():
    e, f = kante_mit_beulen([])
    m, _, nw = kk._abw_2d3d(e, [f])
    assert m <= 1e-6 and nw == kk.EXAKT, (m, nw)


@fall("TP-3.3 20 Beulen 0,02 mm an zufälligen Stellen (Seed 2026002): jede gefunden")
def _():
    rnd = random.Random(2026002)
    for _ in range(20):
        x = rnd.uniform(1.0, 99.0)
        e, f = kante_mit_beulen([(x, 0.02, 0.5)])
        m, _, nw = kk._abw_2d3d(e, [f])
        assert m >= 0.0195 and nw == kk.EXAKT, (x, m, nw)


def _kanten_flaechen(pfad):
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopExp import TopExp
    TopTools_IndexedDataMapOfShapeListOfShape = g.TopTools_IndexedDataMapOfShapeListOfShape
    from OCP.TopoDS import TopoDS
    koerper, _ = g.lies_step_info(str(pfad))
    for _, k in koerper:
        m = TopTools_IndexedDataMapOfShapeListOfShape()
        TopExp.MapShapesAndAncestors_s(k, TopAbs_EDGE, TopAbs_FACE, m)
        for i in range(1, m.Extent() + 1):
            e = TopoDS.Edge(m.FindKey(i))
            if not g.BRep_Tool.Degenerated_s(e):
                yield e, [TopoDS.Face(f) for f in m.FindFromIndex(i)]


@fall("TP-3.4/3.5 Kurven-Prüfsatz: exakt nie kleiner als die Stichprobe, nie fehlgeschlagen")
def _():
    for name in SATZ:
        n = 0
        for e, fl in _kanten_flaechen(KURVEN / f"{name}.step"):
            neu, _, nw = kk._abw_2d3d(e, fl)
            alt, _, _ = kk._abw_2d3d(e, fl, exakt=False)
            if neu is None:
                continue
            assert nw == kk.EXAKT, (name, nw)
            assert neu >= alt - 1e-6, (name, neu, alt)
            n += 1
        assert n, name


def _alt_linie(e, abw):
    """abw_linie wie vor Paket 3 (drei feste Stellen je Abschnitt)."""
    c, us = kk.linien_parameter(e, abw)
    pk = [kk._xyz(c.Value(u)) for u in us]
    m = 0.0
    for i in range(len(us) - 1):
        for t in (0.25, 0.5, 0.75):
            m = max(m, kk._abstand_strecke(kk._xyz(c.Value(us[i] + (us[i + 1] - us[i]) * t)), pk[i], pk[i + 1]))
    return m + 0.005 * math.sqrt(3)


@fall("TP-3.6 B-Spline mit Knick (C0-Knoten) und kurzem Abschnitt 0,1 mm: Maximum am Knoten")
def _():
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.collections import (Array1_double as TColStd_Array1OfReal, Array1_gp_Pnt as TColgp_Array1OfPnt,
                                 Array1_int as TColStd_Array1OfInteger)
    from OCP.Geom import Geom_BSplineCurve
    from OCP.gp import gp_Pnt
    pts = [(0.0, 0.0, 0.0), (41.37, 0.0, 0.0), (41.42, 0.3, 0.0), (41.47, 0.0, 0.0), (100.0, 0.0, 0.0)]
    knoten = [0.0, 41.37, 41.42, 41.47, 100.0]
    n = len(pts)
    P, K, M = TColgp_Array1OfPnt(1, n), TColStd_Array1OfReal(1, n), TColStd_Array1OfInteger(1, n)
    for i, (p, u) in enumerate(zip(pts, knoten), 1):
        P.SetValue(i, gp_Pnt(*p))
        K.SetValue(i, u)
        M.SetValue(i, 2 if i in (1, n) else 1)
    e = BRepBuilderAPI_MakeEdge(Geom_BSplineCurve(P, K, M, 1)).Edge()
    c, us = kk.linien_parameter(e, 0.1)
    i = next(j for j in range(len(us) - 1) if us[j] <= 41.42 < us[j + 1])
    pk = [kk._xyz(c.Value(u)) for u in us]
    soll = kk._abstand_strecke((41.42, 0.3, 0.0), pk[i], pk[i + 1]) + 0.005 * math.sqrt(3)
    neu, alt = kk.linien_abweichung(e, 0.1), _alt_linie(e, 0.1)
    assert neu >= soll - 1e-9, (neu, soll)
    assert alt < soll - 0.01, (alt, soll)       # die drei Stellen lagen neben dem Knick


@fall("TP-3.7 Kreis Ø 100, abw 0,5: nicht kleiner als vorher, unter der analytischen Obergrenze")
def _():
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.gp import gp_Ax2, gp_Circ, gp_Dir, gp_Pnt
    e = BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 50.0)).Edge()
    _, us = kk.linien_parameter(e, 0.5)
    dphi = max(us[i + 1] - us[i] for i in range(len(us) - 1))
    grenze = 50.0 * (1 - math.cos(dphi / 2)) + 0.005 * math.sqrt(3) + 1e-6
    neu, alt = kk.linien_abweichung(e, 0.5), _alt_linie(e, 0.5)
    assert alt - 1e-12 <= neu <= grenze, (alt, neu, grenze)
    assert neu >= grenze - 1e-5, (neu, grenze)       # die Maximumsuche trifft die Mitte des Abschnitts


def _messen(name, kanten=True):
    g.einstellen({"netz_kanten": kanten})
    try:
        return g.analysiere_datei(str(KURVEN / f"{name}.step"), True)[0]
    finally:
        g.einstellen({})


@fall("TP-3.8 Rechenschrittgrenze erschöpft (P6, statt Zeitbudget): Modellkanten Stichprobe (Hinweis), "
      "Schnittkanten exakt, Messwerte gleich")
def _():
    alt = kk.ARBEIT_2D3D
    kk.ARBEIT_2D3D = 0
    try:
        t = _messen("C01_QR50x3_Gerade")
    finally:
        kk.ARBEIT_2D3D = alt
    ka = [d for d in t.netz["ka"] if d["rolle"] != kk.ENTARTET]
    modell = [d for d in ka if d["rolle"] == kk.MODELL]
    assert modell and all(d["nachweis"] == kk.STICHPROBE for d in modell), modell[:2]
    assert all(d["nachweis"] == kk.EXAKT for d in ka if d["rolle"] != kk.MODELL)
    q = t.qualitaet
    e = next(x for x in q["einschraenkungen"] if x["code"] == "kurve_2d3d_stichprobe_modell")
    assert e["ebene"] == "Hinweis" and e["wert"] == len(modell), e
    assert q["pruefumfang"] == "vollständig", q["einschraenkungen"]
    t2 = _messen("C01_QR50x3_Gerade")
    assert all(d["nachweis"] == kk.EXAKT for d in t2.netz["ka"] if d["rolle"] != kk.ENTARTET)
    assert (t.laenge, t.konturen_liste, t.netz["l"]) == (t2.laenge, t2.konturen_liste, t2.netz["l"])


@fall("TP-3.9 Dauer der exakten Prüfung je Kante (Kurven-Prüfsatz)")
def _():
    n, s_exakt, s_stich = 0, 0.0, 0.0
    for name in SATZ:
        for e, fl in _kanten_flaechen(KURVEN / f"{name}.step"):
            u = time.perf_counter()
            kk._abw_2d3d(e, fl)
            s_exakt += time.perf_counter() - u
            u = time.perf_counter()
            kk._abw_2d3d(e, fl, exakt=False)
            s_stich += time.perf_counter() - u
            n += 1
    print(f"       {n} Kanten: exakt {s_exakt * 1000 / n:.2f} ms je Kante, 23 Stellen {s_stich * 1000 / n:.2f} ms")
    assert s_exakt / n < 0.02, s_exakt / n


@fall("TP-3.10 über MAX_KANTEN_2D3D: Schnittkanten exakt, Modellkanten nicht geprüft (Einschränkung)")
def _():
    alt = kk.MAX_KANTEN_2D3D
    kk.MAX_KANTEN_2D3D = 3
    try:
        t = _messen("C11_RR60-3x3_Naht")
    finally:
        kk.MAX_KANTEN_2D3D = alt
    ka = [d for d in t.netz["ka"] if d["rolle"] != kk.ENTARTET]
    assert all(d["nachweis"] == kk.EXAKT for d in ka if d["rolle"] != kk.MODELL), ka[:3]
    assert all(d.get("pruefung_2d3d") is False for d in ka if d["rolle"] == kk.MODELL)
    assert any(d["rolle"] == kk.NAHT for d in ka), "Naht fehlt im Prüfsatz"


if __name__ == "__main__":
    print("Fehler:", fehler)
    sys.exit(1 if fehler else 0)
