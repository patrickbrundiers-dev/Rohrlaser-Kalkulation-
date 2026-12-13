"""Probeteile Paket 0 (7.5): Polygonrohre, Kegelrohr, Rundrohr weit vom Ursprung. Aufruf: neu_teile.py [ZIELORDNER]."""
import math
import os
import sys
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Transform
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.gp import gp_Pnt, gp_Vec, gp_Ax2, gp_Dir, gp_Trsf
O = (sys.argv[1] if len(sys.argv) > 1 else "/tmp/neu_step").rstrip("/") + "/"
os.makedirs(O, exist_ok=True)
def schreiben(s, name):
    w = STEPControl_Writer(); w.Transfer(s, STEPControl_AsIs); w.Write(O + name)
def vieleck_prisma(n, sw, L):
    R = sw / 2 / math.cos(math.pi / n)
    p = BRepBuilderAPI_MakePolygon()
    for i in range(n):
        w = 2 * math.pi * i / n + math.pi / n
        p.Add(gp_Pnt(R * math.cos(w), R * math.sin(w), 0))
    p.Close()
    return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(p.Wire()).Face(), gp_Vec(0, 0, L)).Shape()
for n, sw, t in ((6, 40, 2), (8, 60, 3)):
    s = BRepAlgoAPI_Cut(vieleck_prisma(n, sw, 1000), vieleck_prisma(n, sw - 2 * t, 1000)).Shape()
    loch = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, -50, 300), gp_Dir(0, 1, 0)), 5, 100).Shape()
    schreiben(BRepAlgoAPI_Cut(s, loch).Shape(), f"N{n}_Vieleckrohr{n}_SW{sw}x{t}_L1000_Bohrung.step")
# Konus: Rohr Ø60 -> Ø40, Wand 2, L 500
k = BRepAlgoAPI_Cut(BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 30, 20, 500).Shape(),
                    BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 28, 18, 500).Shape()).Shape()
schreiben(k, "N3_Konus_D60-40x2_L500.step")
# Rundrohr 42,4x2 L1000 weit weg (100 km) mit Bohrung
r = BRepAlgoAPI_Cut(BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 21.2, 1000).Shape(),
                    BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 19.2, 1000).Shape()).Shape()
r = BRepAlgoAPI_Cut(r, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, -50, 300), gp_Dir(0, 1, 0)), 5, 100).Shape()).Shape()
schreiben(r, "N4_RR42-4x2_L1000_Ursprung.step")
for d in (1e4, 1e5, 1e6):
    t = gp_Trsf(); t.SetTranslation(gp_Vec(d, -d, d))
    schreiben(BRepBuilderAPI_Transform(r, t, True).Shape(), f"N5_RR42-4x2_L1000_weg_{int(d/1000)}m.step")
