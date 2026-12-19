"""STEP-Vorschau liest Gewindestangen wie die Messung als Zylinder (Plan „STEP sofort beim Klick anzeigen“, V6 Rest).

- G1 Bauteil „Gewindestange M10“ mit Freiformfläche: die Vorschau liest einen Körper ohne B-Spline-Fläche (Ersatzzylinder)
- G2 die Kopie von step_normersatz ist danach gelöscht
- G3 anderer Name („Welle“): die Vorschau liest die Freiformfläche wie bisher
- G4 Vorschau-Zeilen: auf der Konsole stehen nur VORSCHAU-Zeilen (die Ausgabe von OpenCascade beim Ersetzen nicht)
- G5 VERFAHREN 3: alte Vorschau-Netze im Speicher gelten nicht mehr

Nur erzeugte Teile, keine Kundendateien. ERSATZ_AB_PUNKTE wird wie in test_normersatz für die kleinen Prüfteile auf 1
gesetzt.
"""
import glob
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))

from OCP.BRepAdaptor import BRepAdaptor_Surface  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.GeomAbs import GeomAbs_BSplineSurface  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID  # noqa: E402
from OCP.TopExp import TopExp_Explorer  # noqa: E402
from OCP.TopoDS import TopoDS  # noqa: E402

import erzeuge_testteile as et  # noqa: E402
import step_normersatz as ne  # noqa: E402
import step_vorschau3d as v  # noqa: E402
from rohrlaser import vorschau_netz  # noqa: E402

fehler = []


def pruef(bed, text):
    print(("OK     " if bed else "FEHLER ") + text)
    if not bed:
        fehler.append(text)


ne.ERSATZ_AB_PUNKTE = 1


def stange():
    unten = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 5, 50).Shape()
    oben = BRepBuilderAPI_NurbsConvert(
        BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 50), gp_Dir(0, 0, 1)), 5, 50).Shape(), True).Shape()
    return BRepAlgoAPI_Fuse(unten, oben).Shape()


def datei(tmp, name, produkt):
    et.schreibe(stange(), name, tmp)
    p = tmp / f"{name}.step"
    import re
    text = p.read_text(encoding="latin-1")
    text = re.sub(r"PRODUCT\(\s*'[^']*'\s*,\s*'[^']*'", f"PRODUCT('{produkt}','{produkt}'", text)
    p.write_text(text, encoding="latin-1")
    return p


def zaehlen(form):
    koerper = freiform = 0
    ex = TopExp_Explorer(form, TopAbs_SOLID)
    while ex.More():
        koerper += 1
        ex.Next()
    ex = TopExp_Explorer(form, TopAbs_FACE)
    while ex.More():
        freiform += BRepAdaptor_Surface(TopoDS.Face(ex.Current()), False).GetType() == GeomAbs_BSplineSurface
        ex.Next()
    return koerper, freiform


def kopien():
    return set(glob.glob(os.path.join(tempfile.gettempdir(), "rl_normersatz_*")))


with tempfile.TemporaryDirectory() as t:
    tmp = Path(t)
    p1 = datei(tmp, "g1", "Gewindestange M10")
    vorher = kopien()
    k, ff = zaehlen(v.lesen(p1))
    pruef(k == 1 and ff == 0, f"G1 Gewindestange: 1 Körper ohne Freiformfläche ({k} Körper, {ff} Freiform)")
    pruef(kopien() == vorher, "G2 Kopie nach dem Lesen gelöscht")

    p3 = datei(tmp, "g3", "Welle")
    k, ff = zaehlen(v.lesen(p3))
    pruef(k == 1 and ff > 0, f"G3 anderer Name: Freiformfläche wie bisher ({k} Körper, {ff} Freiform)")

    ziel = tmp / "netze"
    ziel.mkdir()
    sys.stdout.flush()
    alt = os.dup(1)
    with open(tmp / "konsole.txt", "wb") as aus:
        os.dup2(aus.fileno(), 1)
        try:
            v.datei_vorschau(p1, 1, 1, str(ziel), None, ("grob",))
            sys.stdout.flush()
        finally:
            os.dup2(alt, 1)
            os.close(alt)
    zeilen = [z for z in (tmp / "konsole.txt").read_text(encoding="utf-8", errors="replace").splitlines() if z.strip()]
    pruef(bool(zeilen) and all(z.startswith("VORSCHAU") for z in zeilen),
          f"G4 nur VORSCHAU-Zeilen ({len(zeilen)} Zeilen: {[z[:40] for z in zeilen if not z.startswith('VORSCHAU')]})")
    pruef(any('"fehler"' not in z and "grob" in z for z in zeilen), "G4 Netz grob gemeldet, ohne Fehler")

pruef(vorschau_netz.VERFAHREN == 3, f"G5 VERFAHREN {vorschau_netz.VERFAHREN}")

print()
print("FEHLER:" if fehler else "Alles OK", len(fehler) if fehler else "")
sys.exit(1 if fehler else 0)
