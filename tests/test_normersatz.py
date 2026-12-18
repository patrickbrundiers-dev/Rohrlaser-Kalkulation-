"""Gewindestangen ohne Heilung als Normteil-Zylinder (Algorithmus 3.0, Patrick 16.12.2026 „Normteil ohne Heilung“).

- N1 Bauteil „Gewindestange M10“ mit Freiformfläche: Kopie mit Ersatzzylinder, gleiche Körperzahl, Zylinder Ø10 × 100
- N2 gleicher Körper, Name ohne Gewindestange: Datei bleibt (keine Kopie)
- N3 Name Gewindestange, aber ohne Freiformfläche: Datei bleibt
- N4 Datei in Zoll: Datei bleibt
- N5 Messung: der Ersatzkörper ist ein Normteil (Gewindestange), der andere Körper wird wie bisher gemessen
- N6 Namen: Esparrago, varilla roscada, tige filetée sind Gewindestangen, Esparto nicht

Echte Kundendateien liegen nie im Repository; hier nur erzeugte Teile. ERSATZ_AB_PUNKTE wird für die kleinen Prüfteile
auf 1 gesetzt (die echte Grenze zielt auf Gewinde mit Tausenden Stützpunkten).
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))

from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import erzeuge_testteile as et  # noqa: E402
import step_geometrie as g  # noqa: E402
import step_normersatz as ne  # noqa: E402
from rohrlaser import zukaufteile  # noqa: E402

fehler = []


def pruef(bed, text):
    print(("OK     " if bed else "FEHLER ") + text)
    if not bed:
        fehler.append(text)


ne.ERSATZ_AB_PUNKTE = 1
os.environ.pop("STEP_LESECACHE", None)


def stange():
    """Zylinder Ø10 × 50 mit aufgesetztem Freiform-Stück Ø10 × 50 (wie ein Gewinde): ein Körper, Achse z."""
    unten = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 5, 50).Shape()
    oben = BRepBuilderAPI_NurbsConvert(
        BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 50), gp_Dir(0, 0, 1)), 5, 50).Shape(), True).Shape()
    return BRepAlgoAPI_Fuse(unten, oben).Shape()


def datei(tmp, shape, name, produkt, einheit=None):
    if einheit:
        et.schreibe_einheit(shape, name, tmp, einheit)
    else:
        et.schreibe(shape, name, tmp)
    p = tmp / f"{name}.step"
    text = p.read_text(encoding="latin-1")
    import re
    text = re.sub(r"PRODUCT\(\s*'[^']*'\s*,\s*'[^']*'", f"PRODUCT('{produkt}','{produkt}'", text)
    p.write_text(text, encoding="latin-1")
    return p


with tempfile.TemporaryDirectory() as t:
    tmp = Path(t)
    platte = BRepPrimAPI_MakeBox(gp_Pnt(100, 0, 0), 40, 20, 5).Shape()

    p1 = datei(tmp, stange(), "n1", "Gewindestange M10")
    kopie, liste = ne.ersetzen(p1)
    pruef(kopie is not None and len(liste) == 1, f"N1 Ersatz gefunden: {liste}")
    if liste:
        pruef(abs(liste[0]["durchmesser"] - 10) < 1e-9 and abs(liste[0]["laenge"] - 100) < 1e-9,
              f"N1 Zylinder Ø{liste[0]['durchmesser']} × {liste[0]['laenge']}")
    k_alt, _ = g.lies_step_info(p1, _ersatz=())
    k_neu, info = g.lies_step_info(p1)
    pruef(len(k_alt) == len(k_neu) == 1, f"N1 Körperzahl gleich ({len(k_alt)} / {len(k_neu)})")
    pruef(info.get("normersatz") == liste, "N1 info nennt den Ersatz")
    if k_neu:
        pruef(g.normersatz_von(k_neu[0][1], info.get("normersatz"), "Gewindestange M10") is not None,
              "N1 gelesener Körper ist der Ersatzzylinder")
    if kopie:
        os.unlink(kopie)

    p2 = datei(tmp, stange(), "n2", "Welle")
    pruef(ne.ersetzen(p2) == (None, []), "N2 anderer Name: keine Kopie")

    p3 = datei(tmp, BRepPrimAPI_MakeCylinder(5, 100).Shape(), "n3", "Gewindestange M10")
    pruef(ne.ersetzen(p3) == (None, []), "N3 ohne Freiformfläche: keine Kopie")

    p4 = datei(tmp, stange(), "n4", "Gewindestange M10", einheit="inch")
    pruef(ne.ersetzen(p4) == (None, []), "N4 Zoll: keine Kopie")

    # N5: Messung über das Messprogramm (Körper 1 = Stange, Körper 2 = Platte, eigener Bauteilname)
    p5 = datei(tmp, et.baugruppe(stange(), platte), "n5", "Gewindestange M10")
    gel = g.datei_lesen(p5)
    info = gel.info
    pruef(len(info.get("normersatz") or ()) == 1, f"N5 ein Ersatz ({info.get('normersatz')})")
    import step_messen
    zeilen = step_messen.zeilen(p5)
    m = [dict(zip(step_messen.SPALTEN, z)) for z in zeilen]
    stg = [x for x in m if "Gewinde nicht gelesen" in str(x.get("art_grund"))]
    pruef(len(stg) == 1, f"N5 Stange als Normteil ohne Gewinde gelesen ({[x.get('art_grund') for x in m]})")
    pruef(len(m) == 2 and len(stg) == 1 and stg[0].get("bauteiltyp") in ("Drehteil", "Frästeil"),
          f"N5 Normteil als Dreh-/Frästeil: {[x.get('bauteiltyp') for x in m]}")

for n, soll in (("Esparrago", True), ("Esparrago1", True), ("varilla roscada M12", True), ("tige filetée", True),
                ("Esparto", False), ("Welle", False)):
    pruef((zukaufteile.begriff(n)[0] == zukaufteile.GEWINDE) == soll, f"N6 {n}: Gewindestange {soll}")

if fehler:
    print(f"{len(fehler)} Fehler")
    sys.exit(1)
print("Alles in Ordnung.")
