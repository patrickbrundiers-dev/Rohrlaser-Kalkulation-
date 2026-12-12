"""Messung Algorithmus 2.0 Paket 6 (AA-06): Zeit je Kurvenart für die 2D/3D-Kurvenprüfung. Aufruf aus programm/step_messung: python3 ../../docs/system-audit/p6_2026-12-11/kanten_zeit.py"""
from pathlib import Path
WURZEL = Path(__file__).resolve().parents[3]
import sys,time,glob,collections
sys.path.insert(0,".")
from OCP.STEPControl import STEPControl_Reader
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
from OCP.TopoDS import TopoDS
from OCP.BRepAdaptor import BRepAdaptor_Curve
import step_kantenkatalog as kk
zeit=collections.defaultdict(float); n=collections.Counter(); mx=collections.defaultdict(float); proDatei=[]
for f in sorted(glob.glob(str(WURZEL / "tests") + "/**/*.st*p",recursive=True)):
    r=STEPControl_Reader()
    if r.ReadFile(f)!=1: continue
    r.TransferRoots(); s=r.OneShape(); t0=time.perf_counter(); k=0
    ex=TopExp_Explorer(s,TopAbs_FACE)
    while ex.More():
        fa=TopoDS.Face(ex.Current()); e2=TopExp_Explorer(fa,TopAbs_EDGE)
        while e2.More():
            e=TopoDS.Edge(e2.Current()); art=kk.kurvenart(BRepAdaptor_Curve(e))
            t=time.perf_counter(); kk._abw_2d3d(e,[fa],True); dt=time.perf_counter()-t
            zeit[art]+=dt; n[art]+=1; mx[art]=max(mx[art],dt); k+=1
            e2.Next()
        ex.Next()
    proDatei.append((round(time.perf_counter()-t0,3),k,f.split("/")[-1]))
for a in n: print(f"{a:10} n={n[a]:6} mittel={zeit[a]/n[a]*1000:.3f} ms  max={mx[a]*1000:.2f} ms")
proDatei.sort(reverse=True); print(proDatei[:5])
