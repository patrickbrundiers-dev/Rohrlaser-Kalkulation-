"""Gewindeerkennung G3 (Plan „Gewindeerkennung deutlich verbessern“, Patrick 18.12.2026): mehr aus der STEP.
- Gewindedarstellung (Zylinderfläche ohne Volumen, Creo/SolidWorks) wird der Bohrung auf derselben Achse zugeordnet:
  Spalte gewinde_merkmale mit Bohrungs-Ø, Nenn-Ø und Gewindelänge, im Bohrbild Gewinde sicher („im STEP dargestellt“,
  ohne Doppelsinn) und die Gewindelänge geht in die Gewindeliste (Gewindezeit)
- Bohrung mit eigener Farbe (anders als der Körper): nur Hinweis an der Zeile, entscheidet nichts
- Gegenprobe: Rohr mit und ohne Gewindedarstellung misst bis auf die neuen Angaben gleich (Schneidweg, Konturen)
Die STEPs baut der Test selbst (keine Kundendaten).

Aufruf: python tests/test_gewinde_step.py
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))

from OCP.BRepAdaptor import BRepAdaptor_Surface  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.GeomAbs import GeomAbs_Cylinder  # noqa: E402
from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB  # noqa: E402
from OCP.STEPCAFControl import STEPCAFControl_Writer  # noqa: E402
from OCP.STEPControl import STEPControl_AsIs  # noqa: E402
from OCP.TCollection import TCollection_ExtendedString  # noqa: E402
from OCP.TDataStd import TDataStd_Name  # noqa: E402
from OCP.TDocStd import TDocStd_Document  # noqa: E402
from OCP.TopAbs import TopAbs_FACE  # noqa: E402
from OCP.TopExp import TopExp_Explorer  # noqa: E402
from OCP.TopoDS import TopoDS  # noqa: E402
from OCP.XCAFDoc import XCAFDoc_ColorSurf, XCAFDoc_DocumentTool  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import step_messen  # noqa: E402
from rohrlaser import bohrbild, gewinde  # noqa: E402

KERN = list(bohrbild.step_kernloch())
GTAB = [dict(gewinde=g, kernloch=k) for g, k in KERN]       # Stammdaten Gewinde (Zeilen)
# Rechteckrohr 60x40x3, 500 lang (Achse X), Bohrungen von oben durch die obere Wand (z 37..40)
BOHRUNGEN = [(100, 6.8), (200, 6.8), (300, 6.6), (400, 5.0)]


def ok(t):
    print("OK    ", t)


def rohr():
    aussen = BRepPrimAPI_MakeBox(500, 60, 40).Shape()
    innen = BRepPrimAPI_MakeBox(gp_Pnt(-1, 3, 3), 502, 54, 34).Shape()
    s = BRepAlgoAPI_Cut(aussen, innen).Shape()
    for x, d in BOHRUNGEN:
        s = BRepAlgoAPI_Cut(s, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 30, 30), gp_Dir(0, 0, 1)), d / 2, 15)
                            .Shape()).Shape()
    return s


def mantel(x, d, z0=37.0, h=3.0):
    """Gewindedarstellung: nur die Zylinderfläche (ohne Deckel) Ø d auf der Achse der Bohrung bei x."""
    zyl = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 30, z0), gp_Dir(0, 0, 1)), d / 2, h).Shape()
    ex = TopExp_Explorer(zyl, TopAbs_FACE)
    while ex.More():
        f = TopoDS.Face(ex.Current())
        if BRepAdaptor_Surface(f).GetType() == GeomAbs_Cylinder:
            return f
        ex.Next()
    raise AssertionError("keine Zylinderfläche")


def schreiben(pfad, darstellungen=(), farbig=(), grau_je_flaeche=False):
    """STEP mit dem Rohr, Gewindedarstellungen [(x, Ø)] und roten Bohrungen [x]; grau_je_flaeche: jede Fläche in
    der Körperfarbe (wie SolidWorks)."""
    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    r = rohr()
    lab = st.AddShape(r, False)
    TDataStd_Name.Set_s(lab, TCollection_ExtendedString("Rohr"))
    ct.SetColor(lab, Quantity_Color(0.7, 0.7, 0.7, Quantity_TOC_RGB), XCAFDoc_ColorSurf)
    ex = TopExp_Explorer(r, TopAbs_FACE)
    while ex.More():
        f = TopoDS.Face(ex.Current())
        sf = BRepAdaptor_Surface(f)
        if grau_je_flaeche:
            ct.SetColor(f, Quantity_Color(0.7, 0.7, 0.7, Quantity_TOC_RGB), XCAFDoc_ColorSurf)
        elif sf.GetType() == GeomAbs_Cylinder and round(sf.Cylinder().Location().X()) in farbig:
            ct.SetColor(f, Quantity_Color(1, 0, 0, Quantity_TOC_RGB), XCAFDoc_ColorSurf)
        ex.Next()
    for x, d in darstellungen:
        lab_d = st.AddShape(mantel(x, d), False)
        TDataStd_Name.Set_s(lab_d, TCollection_ExtendedString(f"Gewinde_{x}"))
    w = STEPCAFControl_Writer()
    w.SetColorMode(True)
    w.SetNameMode(True)
    w.Transfer(doc, STEPControl_AsIs)
    w.Write(str(pfad))


def messen(pfad):
    return [dict(zip(step_messen.SPALTEN, z)) for z in step_messen.zeilen(Path(pfad))]


ORD = Path(tempfile.mkdtemp(prefix="gewinde_step_"))
ohne, mit = ORD / "ohne.step", ORD / "mit.step"
schreiben(ohne)
schreiben(mit, darstellungen=[(100, 8.0), (200, 8.0)])
m0, m1 = messen(ohne), messen(mit)
assert len(m0) == 1 and len(m1) == 3, (len(m0), len(m1))
rohr0, rohr1 = m0[0], m1[0]
assert rohr1["profilform"] == "Rechteckrohr", rohr1["profilform"]
assert rohr0["gewinde_merkmale"] == "", rohr0["gewinde_merkmale"]
mm = json.loads(rohr1["gewinde_merkmale"])
assert mm == [dict(d=6.8, nenn=8.0, laenge=3.0, anzahl=2, quelle="Gewindedarstellung")], mm
for t in m1[1:]:
    assert t["profilform"] == "Gewindedarstellung" and "gehört zur Bohrung Ø6,8 in Körper 1" in t["hinweise"], t
ok("Gewindedarstellung der Bohrung Ø6,8 zugeordnet: Nenn-Ø 8, Gewindelänge 3, Anzahl 2")

# Gegenprobe: alle Messwerte des Rohrs gleich bis auf die neue Spalte (Schneidweg, Konturen, Bohrungen …)
for s in step_messen.SPALTEN:
    if s in ("datei", "artikel", "gewinde_merkmale", "netz", "pruefung", "pruefung_datei", "meldungen"):
        continue        # Herkunft/Datei-Prüfung: die Datei hat Flächen außerhalb von Körpern
    assert rohr0[s] == rohr1[s], (s, rohr0[s][:200], rohr1[s][:200])
ok("Gegenprobe: Rohr mit und ohne Gewindedarstellung gleich gemessen (Schneidweg, Konturen, Bohrungen)")

# Bohrbild: 2 × M8 sicher mit Länge, Ø6,6 ohne Vorschlag (G1), Ø5 M6 wie bisher
z = bohrbild.aus_messung(rohr1, KERN)
m8 = [x for x in z if x.get("gewinde") == "M8"]
assert len(m8) == 1 and m8[0]["anzahl"] == 2 and m8[0]["laenge"] == 3.0 and m8[0]["quelle"] == "Gewindedarstellung"
assert m8[0]["sicher"] == "Gewinde M8 im STEP dargestellt, Gewindelänge 3 mm" and not m8[0].get("doppelsinn")
assert not any(x.get("d") == 6.6 and x.get("gewinde") for x in z)
assert [x for x in z if x.get("gewinde") == "M6"][0].get("sicher") is None
ohne_z = bohrbild.aus_messung(rohr0, KERN)
assert [(x["d"], x["anzahl"], x["gewinde"]) for x in ohne_z if x.get("gewinde")] == \
    [(x["d"], x["anzahl"], x["gewinde"]) for x in z if x.get("gewinde")]
ok("Bohrbild: M8 aus der Darstellung sicher (2×, Länge 3 mm), Vorschläge sonst wie ohne Darstellung")

# nur ein Teil der Bohrungen dargestellt: 1 sicher + 1 Vorschlag wie bisher
teil = dict(rohr1, gewinde_merkmale=json.dumps([dict(d=6.8, nenn=8.0, laenge=12.0, anzahl=1,
                                                     quelle="Gewindedarstellung")]))
z2 = [x for x in bohrbild.aus_messung(teil, KERN) if x.get("d") == 6.8]
assert [(x["anzahl"], bool(x.get("sicher"))) for x in z2] == [(1, True), (1, False)], z2
assert bohrbild.gewinde_aus_nenn(8.0, 6.8, KERN) == "M8" and bohrbild.gewinde_aus_nenn(8.0, 9.0, KERN) is None
assert bohrbild.gewinde_aus_nenn(10.0, 8.5, KERN) == "M10" and bohrbild.gewinde_aus_nenn(7.0, 6.0, KERN) is None
assert bohrbild.merkmale_lesen("kaputt") == [] and bohrbild.merkmale_lesen("") == []
ok("teilweise dargestellt: sichere Zeile + bisheriger Vorschlag; Nenn-Ø → Größe nur mit kleinerer Bohrung")

# Gewindelänge in die Gewindeliste (Gewindezeit), Preis bleibt €/Stück
bild = [dict(m8[0], status=bohrbild.BESTAETIGT)]
p = dict(gewinde="2xM8", bohrbild=bohrbild.schreiben(bild))
liste = gewinde.ableiten(p, GTAB)
assert [(x["groesse"], x["anzahl"], x["laenge"]) for x in liste] == [("M8", 2, 3.0)], liste
assert gewinde.laenge(liste[0], 5.0) == 3.0
p_alt = dict(gewinde="2xM8", bohrbild=bohrbild.schreiben([dict(art="Bohrung", d=6.8, anzahl=2, gewinde="M8",
                                                               status=bohrbild.BESTAETIGT)]))
assert gewinde.ableiten(p_alt, GTAB)[0]["laenge"] is None      # bestehende Bohrbilder: wie bisher aus der Wand
ok("Gewindelänge aus der STEP in der Gewindeliste; bestehende Bohrbilder unverändert")

# Farbe: rote Bohrung Ø5 im grauen Rohr = Hinweis an der M6-Zeile
fb = ORD / "farbe.step"
schreiben(fb, farbig=[400])
r = messen(fb)[0]
mm = json.loads(r["gewinde_merkmale"])
assert mm == [dict(d=5.0, nenn=None, laenge=None, anzahl=1, quelle="Farbe", farbe="#FF0000")], mm
z = bohrbild.aus_messung(r, KERN)
m6 = [x for x in z if x.get("gewinde") == "M6"][0]
assert not m6.get("sicher") and "farbig markiert (#FF0000, 1×)" in m6["markiert"], m6
assert [(x["d"], x["anzahl"], x["gewinde"]) for x in z if x.get("gewinde")] == \
    [(x["d"], x["anzahl"], x["gewinde"]) for x in ohne_z if x.get("gewinde")]
assert r["schneidweg"] == rohr0["schneidweg"] and r["konturen_liste"] == rohr0["konturen_liste"]
ok("rote Bohrung Ø5 nur Hinweis an der M6-Zeile, Vorschläge und Schneidweg unverändert")

# alle Flächen in der Farbe des Körpers (SolidWorks schreibt Farben je Fläche): nichts markiert
alle = ORD / "alle.step"
schreiben(alle, grau_je_flaeche=True)
assert messen(alle)[0]["gewinde_merkmale"] == ""
ok("Flächenfarben gleich der Körperfarbe: nichts markiert")

# Fenster: Zeile zeigt „im STEP dargestellt“ mit Tooltip
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402
app = QApplication.instance() or QApplication([])
from rohrlaser import bohrbild_dialog  # noqa: E402
liste = bohrbild.aus_messung(messen(mit)[0], KERN) + [m6]
dlg = bohrbild_dialog.BohrbildDialog(None, dict(pos=10, bohrbild=bohrbild.schreiben(liste)), KERN, wand=3.0)
texte = [dlg.tabelle.item(r, 0).text() for r in range(dlg.tabelle.rowCount())]
assert any(t.endswith("im STEP dargestellt") for t in texte) and any(t.endswith("im STEP markiert") for t in texte), \
    texte
r = next(i for i, t in enumerate(texte) if t.endswith("im STEP dargestellt"))
assert "Gewindelänge 3 mm" in dlg.tabelle.item(r, 0).toolTip()
ok("Fenster Bohrungen prüfen: „im STEP dargestellt“ / „im STEP markiert“ mit Erklärung")
dlg.deleteLater()
shutil.rmtree(ORD, ignore_errors=True)
print("Alle Tests bestanden.")
