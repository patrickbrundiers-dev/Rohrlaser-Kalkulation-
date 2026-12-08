"""C-2026-008 Probe C1: synthetische STEP-Grenzfälle (keine Kundendaten). RE 60x40x3 L=1000 mit Bohrung Ø10 und 45°-
Gehrung an Ende B, geschrieben als AP203/AP214/AP242 in mm, inch und m; dazu zwei Körper in einer Datei, leere Datei,
Datei ohne Körper. Danach STEP-Messung wie im Programm (step_messen.py) und Vergleich der Messwerte."""
import sys, subprocess, csv
from pathlib import Path
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCP.gp import gp_Pnt, gp_Ax2, gp_Dir, gp_Trsf, gp_Vec
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.Interface import Interface_Static
from OCP.TopoDS import TopoDS_Compound
from OCP.BRep import BRep_Builder

ZIEL = Path(sys.argv[1]); MESSEN = Path(sys.argv[2])
ZIEL.mkdir(parents=True, exist_ok=True)

def rohr(laenge=1000.0, gehrung=True):
    aussen = BRepPrimAPI_MakeBox(gp_Pnt(0, -30, -20), laenge, 60, 40).Shape()
    innen = BRepPrimAPI_MakeBox(gp_Pnt(-1, -27, -17), laenge + 2, 54, 34).Shape()
    s = BRepAlgoAPI_Cut(aussen, innen).Shape()
    loch = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(300, 0, -30), gp_Dir(0, 0, 1)), 5.0, 60).Shape()
    s = BRepAlgoAPI_Cut(s, loch).Shape()
    if gehrung:   # 45°-Schnitt an Ende B: Keil abziehen
        keil = BRepPrimAPI_MakeBox(gp_Pnt(0, -100, -100), 200, 200, 200).Shape()
        t = gp_Trsf(); t.SetRotation(gp_Ax2(gp_Pnt(laenge, 0, 0), gp_Dir(0, 0, 1)).Axis(), 0.7853981633974483)
        keil = BRepBuilderAPI_Transform(keil, t).Shape()
        t2 = gp_Trsf(); t2.SetTranslation(gp_Vec(-30, 0, 0)); keil = BRepBuilderAPI_Transform(keil, t2).Shape()
        s = BRepAlgoAPI_Cut(s, keil).Shape()
    return s

def schreiben(form, datei, schema="AP214CD", einheit="MM"):
    Interface_Static.SetCVal_s("write.step.schema", schema)
    Interface_Static.SetCVal_s("write.step.unit", einheit)
    w = STEPControl_Writer(); w.Transfer(form, STEPControl_AsIs); w.Write(str(datei))

faelle = {}
r = rohr()
for schema in ("AP203", "AP214CD", "AP242DIS"):
    for einheit in ("MM", "INCH", "M"):
        n = f"re60_{schema}_{einheit}.step"; schreiben(r, ZIEL / n, schema, einheit); faelle[n] = "1 Körper"
# zwei Körper (Baugruppe, nie automatisch Satz)
c = TopoDS_Compound(); b = BRep_Builder(); b.MakeCompound(c); b.Add(c, rohr(1000)); 
t = gp_Trsf(); t.SetTranslation(gp_Vec(0, 200, 0)); b.Add(c, BRepBuilderAPI_Transform(rohr(500, False), t).Shape())
schreiben(c, ZIEL / "zwei_koerper.step"); faelle["zwei_koerper.step"] = "2 Körper"
(ZIEL / "leer.step").write_text(""); faelle["leer.step"] = "leer"
(ZIEL / "ohne_koerper.step").write_text("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('x','',(''),(''),'','','');\nFILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n"); faelle["ohne_koerper.step"] = "ohne Körper"

aus = ZIEL / "messwerte.txt"
liste = ZIEL / "liste.txt"; liste.write_text("\n".join(str(ZIEL / n) for n in faelle), encoding="utf-8")
r = subprocess.run([sys.executable, str(MESSEN), "--ausgabe", str(aus), "--json", str(ZIEL / "erg.json"), "--zeitlimit", "120", "--prozesse", "4", "--liste", str(liste)], capture_output=True, text=True, timeout=1800)
print("rc", r.returncode, r.stderr[-800:])
zeilen = list(csv.DictReader(open(aus, encoding="utf-8"), delimiter="\t"))
spalten = ["datei", "koerper", "profil", "laenge", "schneidweg", "einstiche", "einheit", "fehler", "hinweis", "art", "ende_b", "gehrung_b"]
print("Spalten:", [s for s in zeilen[0].keys()][:60] if zeilen else None)
for z in zeilen:
    print({k: z.get(k) for k in z if k in spalten or k.startswith("gehr") or k in ("winkel_b", "b_winkel", "bohrungen", "konturen")})
