"""Rohr als Vollkörper gezeichnet (Supportpaket 10.12.2026, „Laserteile Annahmestation“: Rahmenrohre QR 50 × 50 als
volle Stäbe mit Rohr-Ecken r 3 und Gehrungen; die Messung meldete Vierkantstahl, Patrick stellte alle von Hand auf
Quadratrohr um, die Gehrungen fehlten).
- VR1 Vierkant mit Rohr-Ecken und Gehrung: als Quadratrohr gemessen, Außenmaß und Länge wie STEP, Gehrung gemessen,
  Wand angenommen (unsicher, Hinweis, „prüfen“), Vollmaterial als Auswahl (Spalte Art).
- VR2 Rechteck 60 × 30 mit Rohr-Ecken: Rechteckrohr.
- VR3 bleibt Vollmaterial: scharfkantig, Querbohrung, kurzer Block.
- VR4 Programm: Profil mit gleicher Außenabmessung und nächstliegender Wand; ohne Kennzeichen wie bisher nur die
  genaue Wand; Umschalten auf Vierkantstahl.

Aufruf: python tests/test_vollkoerper_rohr.py
"""
import json
import math
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER), str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]

from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402

import formen_baukasten as fb  # noqa: E402
import step_messen  # noqa: E402
import step_vollrohr  # noqa: E402

tmp = Path(tempfile.mkdtemp())


def ok(text):
    print("OK    ", text)


def stab(a, b, lg, r=3.0, gehrung=False):
    """Voller Stab a × b × lg längs z, Längskanten mit Radius r (0 = scharf), Ende B wahlweise 45° Gehrung."""
    s = fb.quader(a, b, lg, -a / 2, -b / 2, 0)
    if r:
        s = fb.radius(s, fb.gerade_kanten_parallel((0, 0, 1)), r)
    if gehrung:     # Keil weg: Ebene durch (0, b/2, lg - b), 45° um die x-Achse
        k = fb.quader(4 * a, 4 * b, 4 * b, -2 * a, -2 * b, 0)
        t = gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)), math.radians(-45))
        k = BRepBuilderAPI_Transform(k, t, True).Shape()
        s = fb.ohne(s, fb.verschiebe(k, 0, b / 2, lg - b / 2 - b / 2))
    return s


def messen(name, form):
    fb.schreibe({name: form}, tmp)
    zeilen, _ = step_messen.messen(tmp / f"{name}.step")
    return [dict(zip(step_messen.SPALTEN, z)) for z in zeilen][0]


def z(m, k):
    return float(str(m.get(k) or 0).replace(",", "."))


# ------------------------------------------------------------------ VR1
m = messen("qr50", stab(50, 50, 400, gehrung=True))
assert m["profilform"] == "Quadratrohr", (m["profilform"], m["hinweise"])
assert abs(z(m, "abm_a") - 50) < 0.01 and abs(z(m, "laenge") - 400) < 0.05, (m["abm_a"], m["laenge"])
assert abs(z(m, "wandstaerke") - 2.0) < 0.01, m["wandstaerke"]
assert "wandstaerke=unsicher" in m["sicherheit"] and "vollkoerper=" in m["sicherheit"], m["sicherheit"]
assert m["hinweise"].startswith(step_vollrohr.HINWEIS) and "2 mm angenommen" in m["hinweise"], m["hinweise"]
assert m["pruefstatus"] == "prüfen", m["pruefstatus"]
gerade = {m["ende_a_gerade"], m["ende_b_gerade"]}
assert gerade == {"True", "False"} or gerade == {True, False} or gerade == {"1", "0"}, (m["ende_a_gerade"],
                                                                                         m["ende_b_gerade"])
umfang = 4 * (50 - 6) + 2 * math.pi * 3                    # gerader Schnitt außen
lg_enden = sorted([z(m, "ende_a"), z(m, "ende_b")])
assert abs(lg_enden[0] - umfang) < 0.5 and lg_enden[1] > umfang * 1.15, lg_enden      # Gehrung 45°: länger
alt = json.loads(m["alternative"])
assert alt["profilform"] == "Vierkantstahl" and "Als Quadratrohr wählbar" in alt["hinweise"], alt
ok("VR1 Vierkant mit Rohr-Ecken und Gehrung: Quadratrohr 50, 400 mm, Gehrung gemessen, Wand 2 angenommen, "
   "Vierkantstahl als Auswahl")

# ------------------------------------------------------------------ VR2
m2 = messen("re60", stab(60, 30, 500))
assert m2["profilform"] == "Rechteckrohr" and abs(z(m2, "abm_a") - 60) < 0.01 and abs(z(m2, "abm_b") - 30) < 0.01, \
    (m2["profilform"], m2["abm_a"], m2["abm_b"])
ok("VR2 Rechteck 60 × 30 mit Rohr-Ecken: Rechteckrohr")

# ------------------------------------------------------------------ VR3
for name, form, erwartet in (
        ("scharf", stab(50, 50, 400, r=0), "Vierkantstahl"),
        ("bohrung", fb.ohne(stab(50, 50, 400), fb.zyl(5, 100, x=-50, z=200, d=(1, 0, 0))), "Vierkantstahl"),
        ("block", stab(50, 50, 150), "Vierkantstahl")):
    mx = messen(name, form)
    assert mx["profilform"] != "Quadratrohr" and "vollkoerper=" not in mx["sicherheit"], \
        (name, mx["profilform"], mx["hinweise"])
    assert mx["profilform"] == erwartet or name == "bohrung", (name, mx["profilform"])
ok("VR3 bleibt Vollmaterial: scharfkantig, mit Querbohrung, kurzer Block")

# ------------------------------------------------------------------ VR4
from rohrlaser import step  # noqa: E402

profile = {"QR 50x50x3": dict(form="Quadratrohr", a=50, b=50, wand=3),
           "QR 50x50x2,5": dict(form="Quadratrohr", a=50, b=50, wand=2.5),
           "QR 40x40x2": dict(form="Quadratrohr", a=40, b=40, wand=2),
           "RE 60x30x3": dict(form="Rechteckrohr", a=60, b=30, wand=3)}
assert step.wand_angenommen(m) and step.finde_profil(m, profile) == "QR 50x50x2,5"
assert step.finde_profil(m2, profile) == "RE 60x30x3"
ohne = dict(m, sicherheit="")
assert not step.wand_angenommen(ohne) and step.finde_profil(ohne, profile) is None
assert step.finde_profil(dict(m, abm_a="60"), profile) is None
w = dict(m)
assert step.art_wechseln(w) and w["profilform"] == "Vierkantstahl"
assert step.art_wechseln(w) and w["profilform"] == "Quadratrohr"
ok("VR4 Programm: Profil mit gleicher Außenabmessung, nächste Wand; ohne Kennzeichen genaue Wand; Umschalten")

assert step_vollrohr.wand_annehmen(3.0, 50) == 2.0 and step_vollrohr.wand_annehmen(8.0, 50) == 4.0
assert step_vollrohr.wand_annehmen(1.5, 50) < 1.5 and step_vollrohr.wand_annehmen(6.0, 15) == 3.0
ok("VR5 angenommene Wand zur Eckrundung")
print("Alle Tests Rohr als Vollkörper bestanden.")
