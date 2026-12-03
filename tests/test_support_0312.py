"""Supportpaket 03.12.2026 15:29 (Angebot 2026-00208):
- G1 Gewindedarstellung: A751_1241_5 (8 × M8 in Muttern) und A751_1203_5 (M16 im Blech) haben das Gewinde als offene
  Zylinderfläche ohne Volumen. Bisher rot „Flächenmodell nicht geschlossen, nicht messbar“, jetzt grau
  „Gewindedarstellung … kein Teil“ und im Programm „nicht übernommen: kein eigenes Teil“.
- G2 eine offene Fläche, die kein Gewinde ist (eben), bleibt „nicht messbar“.
- D1 Scheibe Ø50 × 20 mit Mittelbohrung und 3-mm-Fasen außen (3001450017_1 Körper 5) kam als Flachstahl; von Hand
  wurde Drehteil gewählt. Eine Fase am Außendurchmesser ist gedreht: jetzt Drehteil Ø50, innen Ø10,2.
- D2 dieselbe Scheibe nur mit Senkung an der Bohrung bleibt wie bisher (kein Drehteil, Senkung im Blech).

Aufruf: python tests/test_support_0312.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
from formen_baukasten import _kanten, fase, ohne, quader, schreibe, zyl  # noqa: E402
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface  # noqa: E402
from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Cylinder, GeomAbs_Plane  # noqa: E402
from OCP.TopAbs import TopAbs_FACE  # noqa: E402
from OCP.TopExp import TopExp_Explorer  # noqa: E402
from OCP.TopoDS import TopoDS  # noqa: E402
from step_geometrie import analysiere_datei  # noqa: E402

from rohrlaser import step  # noqa: E402


def _flaeche(s, typ):
    ex = TopExp_Explorer(s, TopAbs_FACE)
    while ex.More():
        f = TopoDS.Face(ex.Current())
        if BRepAdaptor_Surface(f).GetType() == typ:
            return f
        ex.Next()
    raise AssertionError(typ)


def _kreis(r_von, r_bis, z_werte):
    def w(e):
        c = BRepAdaptor_Curve(e)
        if c.GetType() != GeomAbs_Circle:
            return False
        k = c.Circle()
        return r_von <= k.Radius() <= r_bis and any(abs(k.Location().Z() - z) < 1e-6 for z in z_werte)
    return w


def main():
    tmp = Path(tempfile.mkdtemp())
    scheibe = ohne(zyl(25, 20), zyl(5.1, 20))
    assert list(_kanten(scheibe, _kreis(24, 26, (0, 20))))
    schreibe({"gewinde": _flaeche(zyl(4, 13), GeomAbs_Cylinder),
              "eben": _flaeche(quader(30, 20, 5), GeomAbs_Plane),
              "scheibe_fase": fase(scheibe, _kreis(24, 26, (0, 20)), 3),
              "scheibe_senkung": fase(scheibe, _kreis(5, 6, (20,)), 2)}, tmp)

    g = analysiere_datei(str(tmp / "gewinde.step"))[0]
    assert g.profilform == "Gewindedarstellung", (g.profilform, g.hinweise)
    assert abs(g.abm_a - 8) < 0.01 and abs(g.laenge - 13) < 0.01, (g.abm_a, g.laenge)
    assert g.pruefstatus != "nicht messbar", g.pruefstatus
    assert any(h.startswith("Gewindedarstellung Ø8.0 × 13.0 mm") for h in g.hinweise), g.hinweise
    assert "Gewindedarstellung" in step.NICHT_KALKULIERT
    print("OK     G1 Gewindedarstellung Ø8 × 13: kein Teil, nicht rot")

    e = analysiere_datei(str(tmp / "eben.step"))[0]
    assert e.profilform != "Gewindedarstellung", e.profilform
    assert any("nicht messbar" in h for h in e.hinweise), e.hinweise
    print("OK     G2 offene ebene Fläche bleibt nicht messbar")

    d = analysiere_datei(str(tmp / "scheibe_fase.step"))[0]
    assert d.profilform == "Drehteil" and abs(d.abm_a - 50) < 0.01 and abs(d.abm_b - 10.2) < 0.01, \
        (d.profilform, d.abm_a, d.abm_b, d.hinweise)
    print("OK     D1 Scheibe Ø50 × 20 mit Außenfasen: Drehteil")

    s = analysiere_datei(str(tmp / "scheibe_senkung.step"))[0]
    assert s.profilform != "Drehteil", (s.profilform, s.hinweise)
    print(f"OK     D2 Scheibe nur mit Senkung bleibt {s.profilform}")


if __name__ == "__main__":
    main()
    print("Alle Tests Supportpaket 03.12. bestanden.")
