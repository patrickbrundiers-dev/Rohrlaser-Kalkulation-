"""Gegenprobe Paket 0 (AA-01): Länge jeder Kante aller Prüf-STEPs mit OpenCascade-Standardgenauigkeit gegen Toleranz 1e-9."""
import glob, json
from OCP.STEPControl import STEPControl_Reader
from OCP.TopExp import TopExp
from OCP.TopAbs import TopAbs_EDGE
from OCP.collections import IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as TopTools_IndexedMapOfShape
from OCP.TopoDS import TopoDS
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.GCPnts import GCPnts_AbscissaPoint
from OCP.BRep import BRep_Tool
WURZEL = __import__("pathlib").Path(__file__).resolve().parents[3]
dateien = sorted(glob.glob(str(WURZEL / "tests" / "**" / "*.st*p"), recursive=True))
stat = {}; schlimm = []
for d in dateien:
    r = STEPControl_Reader()
    if r.ReadFile(d) != 1: continue
    r.TransferRoots(); s = r.OneShape()
    m = TopTools_IndexedMapOfShape(); TopExp.MapShapes_s(s, TopAbs_EDGE, m)
    for i in range(1, m.Extent() + 1):
        e = TopoDS.Edge(m.FindKey(i))
        if BRep_Tool.Degenerated_s(e): continue
        try:
            c = BRepAdaptor_Curve(e)
        except Exception:
            continue
        typ = str(c.GetType()).split('_')[-1]
        l0 = GCPnts_AbscissaPoint.Length_s(c); l1 = GCPnts_AbscissaPoint.Length_s(c, 1e-9)
        st = stat.setdefault(typ, dict(n=0, ueber_001=0, max_abw=0.0))
        st["n"] += 1; a = abs(l0 - l1)
        if a > 0.001: st["ueber_001"] += 1; schlimm.append((round(a, 4), typ, d.split('tests/')[1]))
        st["max_abw"] = max(st["max_abw"], round(a, 6))
schlimm.sort(reverse=True)
print(json.dumps(dict(dateien=len(dateien), typen=stat, groesste=schlimm[:15]), indent=1, ensure_ascii=False))
