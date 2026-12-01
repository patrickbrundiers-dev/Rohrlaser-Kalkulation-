"""Doppelflächen ohne Volumen (Bühler-IGES, Patrick 01.12.2026): SolidWorks schrieb die Ringflächen an 96 Rohrenden
doppelt. Das Nähen macht daraus geschlossene Schalen ohne Volumen; jede kostete 2-5 s Messung ohne Ergebnis.
Geprüft: zwei deckungsgleiche Ringflächen werden als Doppelfläche erkannt und nicht gemessen (Hinweis), ein
echter genähter Körper und ein Volumenkörper nicht; der SolidWorks-IGES-Kopf („SolidWorks IGES file…“) gilt als
IGES, nicht als STL (Test in test_importengine_2611.py).
Aufruf: python tests/test_step_doppelflaeche.py
"""
import sys
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))

import step_geometrie as g  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox  # noqa: E402
from OCP.gp import gp_Ax2, gp_Circ, gp_Dir, gp_Pnt  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire  # noqa: E402
from OCP.TopoDS import TopoDS  # noqa: E402

fehler = []


def pruefe(bedingung, text):
    print(("ok    " if bedingung else "FEHLER ") + text)
    if not bedingung:
        fehler.append(text)


def kreis(r):
    return BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), r)).Edge()).Wire()


def ring():
    """Ring Ø38,1 × 2,03 (Rohrende) als Fläche."""
    mf = BRepBuilderAPI_MakeFace(kreis(19.05), True)
    mf.Add(TopoDS.Wire(kreis(17.02).Reversed()))
    return mf.Face()


class Gelesen:
    def __init__(self, koerper):
        self.koerper, self.name = koerper, "test.igs"
        self.info = dict(einheit="mm", meldungen=[], bauteile={}, struktur=None)


def main():
    f = ring()
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Shell, TopoDS_Solid
    bb, schale, koerper = BRep_Builder(), TopoDS_Shell(), TopoDS_Solid()
    bb.MakeShell(schale)
    bb.Add(schale, f)
    bb.Add(schale, f.Reversed())
    schale.Closed(True)
    bb.MakeSolid(koerper)
    bb.Add(koerper, schale)
    art = "aus Flächenmodell genäht"
    pruefe(g.doppelflaeche(koerper, art), "geschlossene Schale aus zwei deckungsgleichen Ringen erkannt")
    pruefe(not g.doppelflaeche(koerper, "Volumenkörper"), "nur bei genähten Körpern")
    t0 = time.time()
    t = g.koerper_messen(Gelesen([(art, koerper)]), 1, False)
    pruefe(g.DOPPELFLAECHE_HINWEIS in t.hinweise and not t.bauteiltyp, f"nicht gemessen, mit Hinweis: {t.hinweise}")
    pruefe(time.time() - t0 < 2.0, "schnell")
    box = TopoDS.Solid(g._liste(BRepPrimAPI_MakeBox(10, 20, 30).Shape(), g.TopAbs_SOLID)[0])
    pruefe(not g.doppelflaeche(box, "Volumenkörper"), "Volumenkörper nie Doppelfläche")
    flaechen = [TopoDS.Face(x) for x in g._liste(box, g.TopAbs_FACE)]
    kasten = [k for a, k in g._naehen(flaechen) if a == "aus Flächenmodell genäht"]
    pruefe(len(kasten) == 1 and not g.doppelflaeche(kasten[0], "aus Flächenmodell genäht"),
           "genähter Quader (6 Flächen, mit Volumen) wird gemessen")
    flach = BRepPrimAPI_MakeBox(10, 20, 0.5).Shape()
    vier = [TopoDS.Face(x) for x in g._liste(flach, g.TopAbs_FACE)]
    pruefe(not g.doppelflaeche(TopoDS.Solid(g._liste(flach, g.TopAbs_SOLID)[0]), "aus Flächenmodell genäht")
           and len(vier) == 6, "dünnes Blech mit Volumen bleibt messbar")
    if fehler:
        print(f"{len(fehler)} Fehler")
        sys.exit(1)
    print("Alle Tests Doppelflächen bestanden.")


if __name__ == "__main__":
    main()
