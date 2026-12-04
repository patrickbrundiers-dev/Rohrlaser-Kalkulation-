"""Prüf-STEPs für Grenzfälle der Endenerkennung (Entwicklungsauftrag C-2026-002, Paket 5, Patrick 03.12.2026).

Ergänzt tests/step_sonderkonturen (erzeuge_spezialenden.py) um Fälle nahe den Schwellen der Regel „aufwändigeres Ende
= Ende A“ (step_geometrie ENDE_A_GLEICH, ENDE_A_SCHWERPUNKT, ENDE_A_TOL) und um Formen, an denen die Endform kippen
kann. Die Sollwerte stehen in SOLL und kommen aus der Konstruktion, nicht aus einer Messung. Ende A der Konstruktion
liegt bei z = 0, Ende B bei z = L (der Test dreht und verschiebt die Teile).

E01 QR 40×3, L 1000, beide Enden Gehrung 30°, punktsymmetrisch (Flächen gleich)
E02 wie E01, Ende A 30,00°, Ende B 30,05° (Endflächen innerhalb 1e-4 gleich groß)
E03 RR 42,4×2, Ende A Sattel gegen Ø 60 (R 30), Ende B Fischmaul gegen Ø 48 (R 24)
E04 RR 42,4×2 sehr kurz: Gehrung 45°, kurze Seite 20 mm
E05 QR 40×3, L 400, Ausklinkung nur 2 mm tief an einem Ende
E06 QR 40×3, L 500, Gehrung 0,5°
E07 QR 40×3, L 500, Gehrung 1°
E08 RR 60,3×3, steile Gehrung 80° (Schnitt fast längs, 342 mm lang)
E09 QR 40×3, L 400, Ende B mit zwei Stufen 0,03 mm und 0,08 mm hinter dem Ende
E10 RR 60,3×3 → 48,3×3 mit Absatz (Querschnittswechsel)
E11 L 50×50×5, L 600, Gehrung 45°
E12 T 50×50×6, L 600, Gehrung 30°
E13 IPE 100 (ohne Walzradien), L 800, Gehrung 45°
E14 Flachoval 80×40×3, L 600, Gehrung 30°

Aufruf: python tests/erzeuge_enden_grenzfaelle.py – schreibt nach tests/step_enden_grenzfaelle.
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.argv[1:] = []                       # erzeuge_testteile liest sonst den Zielordner aus den Argumenten
sys.path.insert(0, str(HIER))
import erzeuge_testteile as et  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf  # noqa: E402

ZIEL = HIER / "step_enden_grenzfaelle"

# Sollwerte aus der Konstruktion: länge (größte Länge längs der Achse), Endform Ende A/B (Wortanfang genügt),
# Gehrung je Ende in Grad (None = keine Angabe), Ende A an z = 0 („a“) oder frei („frei“: Enden gleichwertig)
SOLL = {
    "E01_QR40x3_Gehrung30_symmetrisch": dict(laenge=1000.0 + 40 * math.tan(math.radians(30)), gehrung=(30.0, 30.0),
                                             ende_a="frei"),
    "E02_QR40x3_Gehrung30_30-05": dict(laenge=1000.0 + 20 * (math.tan(math.radians(30)) + math.tan(math.radians(30.05))),
                                       gehrung=(30.0, 30.05), ende_a="frei"),
    "E03_RR42-4x2_Sattel_R30_Fischmaul_R24": dict(laenge=600.0 - math.sqrt(24 ** 2 - 21.2 ** 2)
                                                  - math.sqrt(30 ** 2 - 21.2 ** 2), gehrung=(None, None), ende_a="frei"),
    "E04_RR42-4x2_kurz_Gehrung45": dict(laenge=20.0 + 42.4, gehrung=(45.0, None), ende_a="gehrung"),
    "E05_QR40x3_Ausklinkung_2mm": dict(laenge=400.0, gehrung=(None, None), ende_a="ausklinkung"),
    "E06_QR40x3_Gehrung0-5": dict(laenge=500.0 + 20 * math.tan(math.radians(0.5)), gehrung=(0.5, None),
                                  ende_a="gehrung"),
    "E07_QR40x3_Gehrung1": dict(laenge=500.0 + 20 * math.tan(math.radians(1.0)), gehrung=(1.0, None),
                                ende_a="gehrung"),
    "E08_RR60-3x3_Gehrung80": dict(laenge=None, gehrung=(80.0, None), ende_a="gehrung"),
    "E09_QR40x3_Stufen_0-03_0-08": dict(laenge=400.0, gehrung=(None, None), ende_a="frei"),
    "E10_RR60-3_48-3_Absatz": dict(laenge=400.0, gehrung=(None, None), ende_a="frei"),
    "E11_L50x50x5_Gehrung45": dict(laenge=None, gehrung=(45.0, None), ende_a="gehrung"),
    "E12_T50x50x6_Gehrung30": dict(laenge=None, gehrung=(30.0, None), ende_a="gehrung"),
    "E13_IPE100_Gehrung45": dict(laenge=None, gehrung=(45.0, None), ende_a="gehrung"),
    "E14_Flachoval80x40x3_Gehrung30": dict(laenge=None, gehrung=(30.0, None), ende_a="gehrung"),
}


def _box(x0, y0, z0, dx, dy, dz):
    return BRepPrimAPI_MakeBox(gp_Pnt(x0, y0, z0), dx, dy, dz).Shape()


def _umdrehen(s, laenge):
    """Teil um 180° um X drehen und wieder auf z = 0 … laenge legen (Ende A ↔ Ende B)."""
    tr = gp_Trsf()
    tr.SetRotation(gp_Ax1(gp_Pnt(0, 0, laenge / 2), gp_Dir(1, 0, 0)), math.pi)
    return BRepBuilderAPI_Transform(s, tr, True).Shape()


def _beide_gehrungen(s, laenge, w_a, w_b):
    """Gehrung w_b oben (z = laenge), dann umdrehen und Gehrung w_a oben, wieder umdrehen: Ende A unten."""
    s = et.gehrung(s, laenge, w_b)
    return _umdrehen(et.gehrung(_umdrehen(s, laenge), laenge, w_a), laenge)


def _flachoval(b, h, t, laenge):
    def voll(bb, hh, z0, ll):
        r = hh / 2
        k = _box(-(bb / 2 - r), -r, z0, bb - 2 * r, hh, ll)
        for x in (-(bb / 2 - r), bb / 2 - r):
            k = BRepAlgoAPI_Fuse(k, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 0, z0), gp_Dir(0, 0, 1)), r, ll)
                                 .Shape()).Shape()
        return k
    return et.cut(voll(b, h, 0, laenge), voll(b - 2 * t, h - 2 * t, -1, laenge + 2))


def teile():
    out = []
    lang = et.verschiebe(et.kastenrohr(40, 40, 3, 1200, 4), 0, 0, -100)     # Gehrungen ganz im Material
    out.append(("E01_QR40x3_Gehrung30_symmetrisch", _beide_gehrungen(lang, 1000, 30, 30)))
    out.append(("E02_QR40x3_Gehrung30_30-05", _beide_gehrungen(lang, 1000, 30, 30.05)))
    # E03 RR 42,4×2: Sattel unten gegen Ø 60 (Achse quer auf z = 0), Fischmaul oben gegen Ø 48 (Achse auf z = 600)
    s = et.rundrohr(42.4, 2, 600)
    s = et.cut(s, et.zylinder((-150, 0, 0), (1, 0, 0), 60.0, 300))
    s = et.cut(s, et.zylinder((-150, 0, 600), (1, 0, 0), 48.0, 300))
    out.append(("E03_RR42-4x2_Sattel_R30_Fischmaul_R24", s))
    # E04 Gehrung 45° durch (0, 0, 41,2): kurze Seite 20, lange 62,4
    out.append(("E04_RR42-4x2_kurz_Gehrung45", et.gehrung(et.rundrohr(42.4, 2, 80), 20 + 21.2, 45)))
    # E05 Ausklinkung 2 mm tief, 20 breit über die obere Wand am Ende A (z = 0)
    out.append(("E05_QR40x3_Ausklinkung_2mm", et.cut(et.kastenrohr(40, 40, 3, 400, 4), _box(-10, 10, -1, 20, 20, 3))))
    for name, w in (("E06_QR40x3_Gehrung0-5", 0.5), ("E07_QR40x3_Gehrung1", 1.0)):
        out.append((name, _umdrehen(et.gehrung(et.kastenrohr(40, 40, 3, 600, 4), 500, w), 500 + 20 * math.tan(
            math.radians(w)))))
    # E08 steile Gehrung 80° an RR 60,3: Schnitt über 60,3 · tan 80° ≈ 342 mm
    out.append(("E08_RR60-3x3_Gehrung80", et.gehrung(et.rundrohr(60.3, 3, 1200), 600, 80, breite=3000)))
    # E09 Ende B: obere Hälfte 0,03 mm kürzer, rechte untere Ecke 0,08 mm kürzer
    s = et.cut(et.kastenrohr(40, 40, 3, 400, 0), _box(-30, 0, 400 - 0.03, 60, 30, 1))
    out.append(("E09_QR40x3_Stufen_0-03_0-08", et.cut(s, _box(0, -30, 400 - 0.08, 30, 30, 1))))
    # E10 Absatz: RR 60,3×3 über 200, dann RR 48,3×3 über 200 (ein Körper)
    gross = et.rundrohr(60.3, 3, 200)
    klein = et.verschiebe(et.rundrohr(48.3, 3, 200), 0, 0, 200)
    ring = et.cut(BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 197), gp_Dir(0, 0, 1)), 30.15, 3).Shape(),
                  BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 196), gp_Dir(0, 0, 1)), 21.15, 5).Shape())
    out.append(("E10_RR60-3_48-3_Absatz", BRepAlgoAPI_Fuse(BRepAlgoAPI_Fuse(gross, ring).Shape(), klein).Shape()))
    lw = et.profil([(0, 0), (50, 0), (50, 5), (5, 5), (5, 50), (0, 50)], 700)
    out.append(("E11_L50x50x5_Gehrung45", et.gehrung(lw, 600, 45)))
    tw = et.profil([(-25, 50), (25, 50), (25, 44), (3, 44), (3, 0), (-3, 0), (-3, 44), (-25, 44)], 700)
    out.append(("E12_T50x50x6_Gehrung30", et.gehrung(tw, 600, 30)))
    b, h, s_, t = 55.0, 100.0, 4.1, 5.7
    ipe = et.profil([(-b / 2, 0), (b / 2, 0), (b / 2, t), (s_ / 2, t), (s_ / 2, h - t), (b / 2, h - t), (b / 2, h),
                     (-b / 2, h), (-b / 2, h - t), (-s_ / 2, h - t), (-s_ / 2, t), (-b / 2, t)], 900)
    out.append(("E13_IPE100_Gehrung45", et.gehrung(ipe, 800, 45)))
    out.append(("E14_Flachoval80x40x3_Gehrung30", et.gehrung(_flachoval(80, 40, 3, 700), 600, 30)))
    return out


def main():
    liste = teile()
    for name, shape in liste:
        assert name in SOLL, name
        et.schreibe(shape, name, ZIEL)
    print(f"{len(liste)} Grenzfälle in {ZIEL}")


if __name__ == "__main__":
    main()
