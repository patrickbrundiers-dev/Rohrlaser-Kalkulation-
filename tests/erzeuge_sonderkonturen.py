"""Prüf-STEPs mit spezielleren Endkonturen (Patrick 29.11.2026 „Auch speziellere Konturen in die Test mit aufnehmen“).

Ergänzt tests/step_referenz_konturen um Enden, wie sie in der Fertigung vorkommen und die Zuordnung Ende A/B sowie die
Prüfwerte je Ende fordern: Ausklinkung, Stufe, Sattel mit Gehrung am anderen Ende, V-Kerbe, Zapfen, schräger Abzweig,
zweiachsige Schräge mit Bohrung nahe am Ende, Fischmaul mit Langloch, Halbkreis-Ausklinkung und ein Teil mit zwei
komplexen Enden. Ende A der Konstruktion liegt bei z = 0, Ende B bei z = L (die Tests drehen die Teile ohnehin).

S01 QR 40×3 Ende B Schlitz 10 × 25 quer durch beide Seitenwände (Ausklinkung)
S02 RE 60×40×3 Ende B Stufe: obere Hälfte über 50 mm weg
S03 RR 48,3×3 Ende A Sattel gegen Ø 60,3, Ende B Gehrung 30°
S04 QR 50×3 Ende B V-Kerbe 90°, 20 tief, quer durch zwei Wände
S05 RE 80×40×3 Ende B Zapfen: Seiten außerhalb ±15 über 30 mm weg
S06 RR 60,3×3 Ende B Abzweig 45° auf Ø 88,9
S07 QR 40×3 Ende B schräg um X 15°, um Y 25°, Bohrung Ø 8 25 mm vor dem Ende
S08 RR 42,4×2 Ende B Fischmaul (Sattel Ø 42,4 durchgehend), Langloch 30 × 8 in der Mitte
S09 RE 60×40×3 Ende B Halbkreis-Ausklinkung Ø 30 durch die Breitseiten
S10 QR 60×3 Ende A Ausklinkung 20 × 20 oben, Ende B Sattel gegen Ø 76,1

Aufruf: python tests/erzeuge_sonderkonturen.py – schreibt nach tests/step_sonderkonturen.
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.argv[1:] = []                       # erzeuge_testteile liest sonst den Zielordner aus den Argumenten
sys.path.insert(0, str(HIER))
import erzeuge_testteile as et  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakePrism  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse  # noqa: E402
from OCP.gp import gp_Pnt, gp_Vec  # noqa: E402

ZIEL = HIER / "step_sonderkonturen"


def _box(x0, y0, z0, dx, dy, dz):
    return BRepPrimAPI_MakeBox(gp_Pnt(x0, y0, z0), dx, dy, dz).Shape()


def _prisma_x(punkte_yz, breite=300):
    """Prisma quer (Richtung X) aus einem Vieleck in der Ebene y-z."""
    m = BRepBuilderAPI_MakePolygon()
    for y, z in punkte_yz:
        m.Add(gp_Pnt(-breite / 2, y, z))
    m.Close()
    return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(m.Wire()).Face(), gp_Vec(breite, 0, 0)).Shape()


def _richtung(winkel):
    w = math.radians(winkel)
    return math.cos(w), 0.0, math.sin(w)


def teile():
    out = []
    # S01 Schlitz quer durch beide Seitenwände (Achse X), 10 breit, 25 tief ab Ende B
    s = et.kastenrohr(40, 40, 3, 400, 4)
    out.append(("S01_QR40x3_Schlitz_Ende", et.cut(s, _box(-100, -5, 375, 200, 10, 50))))
    # S02 Stufe: obere Hälfte (y > 0) über 50 mm am Ende B weg
    s = et.kastenrohr(60, 40, 3, 450, 6)
    out.append(("S02_RE60x40x3_Stufe", et.cut(s, _box(-100, 0, 400, 200, 100, 100))))
    # S03 Ende A Sattel gegen Ø 60,3 (Achse X durch z = 0), Ende B Gehrung 30°
    s = et.gehrung(et.rundrohr(48.3, 3, 500), 420, 30)
    s = et.cut(s, et.zylinder((-150, 0, 0), (1, 0, 0), 60.3, 300))
    out.append(("S03_RR48-3x3_Sattel_Gehrung30", s))
    # S04 V-Kerbe 90°, 20 tief, Spitze auf der Achse, quer durch die Seitenwände (Prisma in X)
    s = et.kastenrohr(50, 50, 3, 400, 0)
    out.append(("S04_QR50x3_V_Kerbe", et.cut(s, _prisma_x([(-20, 410), (0, 380), (20, 410)]))))
    # S05 Zapfen: außerhalb |x| > 15 über 30 mm weg
    s = et.kastenrohr(80, 40, 3, 400, 0)
    s = et.cut(et.cut(s, _box(15, -50, 370, 50, 100, 50)), _box(-65, -50, 370, 50, 100, 50))
    out.append(("S05_RE80x40x3_Zapfen", s))
    # S06 schräger Abzweig 45° auf Ø 88,9: Achse des Gegenrohrs in XZ, 45° aus X, durch (0, 0, 380);
    # was jenseits der Achse liegt, ist weg (sonst bliebe ein zweiter Körper)
    d = _richtung(45)
    p0 = (-200 * d[0], 0.0, 380 - 200 * d[2])
    s = et.cut(et.cut(et.rundrohr(60.3, 3, 520), et.zylinder(p0, d, 88.9, 400)), _box(-100, -100, 380, 200, 200, 200))
    out.append(("S06_RR60-3x3_Abzweig45", s))
    # S07 zweiachsig schräg + Bohrung Ø 8 quer 25 mm vor dem Ende (Achse X)
    s = et.schraeg_ende(et.kastenrohr(40, 40, 3, 500, 4), 400, 15, 25)
    out.append(("S07_QR40x3_schraeg_Bohrung", et.bohrung_quer(s, 8, 375)))
    # S08 Fischmaul: Zylinder Ø 42,4 quer (Achse X) mit Mitte auf z = 400 schneidet das Ende rund aus; Langloch
    s = et.cut(et.rundrohr(42.4, 2, 400 + 21.2), et.zylinder((-100, 0, 400 + 21.2), (1, 0, 0), 42.4, 200))
    loch = BRepAlgoAPI_Fuse(BRepAlgoAPI_Fuse(et.zylinder((0, 0, 189), (0, 1, 0), 8, 50),
                                             et.zylinder((0, 0, 211), (0, 1, 0), 8, 50)).Shape(),
                            _box(-4, 0, 189, 8, 50, 22)).Shape()
    out.append(("S08_RR42-4x2_Fischmaul_Langloch", et.cut(s, loch)))
    # S09 Halbkreis-Ausklinkung Ø 30 durch die Breitseiten (Achse Y), Mitte auf dem Ende B
    s = et.kastenrohr(60, 40, 3, 400, 0)
    out.append(("S09_RE60x40x3_Halbkreis", et.cut(s, et.zylinder((0, -100, 400), (0, 1, 0), 30, 200))))
    # S10 zwei komplexe Enden: Ende A Ausklinkung 20 × 20 oben, Ende B Sattel gegen Ø 76,1
    s = et.cut(et.kastenrohr(60, 60, 3, 520, 0), et.zylinder((-150, 0, 480), (1, 0, 0), 76.1, 300))
    s = et.cut(s, _box(-100, -100, 480, 200, 200, 100))         # Rest jenseits der Gegenrohr-Achse weg
    out.append(("S10_QR60x3_Ausklinkung_Sattel", et.cut(s, _box(-10, 15, -10, 20, 30, 30))))
    return out


def main():
    liste = teile()
    for name, shape in liste:
        et.schreibe(shape, name, ZIEL)
    print(f"{len(liste)} Sonderkonturen in {ZIEL}")


if __name__ == "__main__":
    main()
