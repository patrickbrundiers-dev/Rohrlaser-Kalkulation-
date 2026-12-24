"""S2 Teil 4 (Plan „Jede Kontur bearbeitbar“ Stufe 2, Patrick 16.12.2026; Katalog B12, Prüfteil GK09): Ende eines
offenen Profils auf einem Gegenrohr.

- G1 Rechnung: die ganze Wand (Außen-, Innenkante, Stirnseiten der Schenkel) liegt auf dem Gegenrohr; Schnittlänge =
  halber Rand der Schnittfläche wie bei offenen Profilen üblich. U 60×30×4 an RR 88,9 = 121,86 mm wie das Prüfteil
  (Katalog-Soll), L/C/T/I gleich gerechnet wie ein unabhängiges feines Integral. Zweites Gegenrohr und Flachstahl
  melden sich. Geschlossene Profile bitgleich.
- G2 Abwicklung und 3D: Ende B im 2D (schnitt_x) und im 3D-Netz mit der Tiefe des Sattels; Griffe am Ende (Winkel,
  Ø, Versatz) ziehen das Maß wie die Rechnung.
- G3 GK09 (braucht PostgreSQL wie das Programm): das gemessene Ende als Gegenrohr Ø 88,9 eingetragen liegt in 2D bis
  0,02 mm an der STEP, Länge bis 0,01 %.
- G4 Rohr-Editor: Knopf Gegenrohr beim U-Profil frei.

Aufruf: python tests/test_offen_gegen_s2d_2412.py
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import durchdringung as dd, ende_kern as ec, rohr3d, schneidweg as sw, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


def integral(qs, g, n=40000):
    """Halber Rand der Schnittfläche, fein und unabhängig von durchdringung.kurve gerechnet (nur rechtwinklig)."""
    R = g["d"] / 2
    e = g.get("versatz") or 0.0
    lage = g.get("lage") or dd.WAAGERECHT
    pk = qs.umriss[0]
    kanten = [(pk[i], pk[(i + 1) % len(pk)]) for i in range(len(pk))]
    umfang = sum(math.dist(a, b) for a, b in kanten)
    lg = 0.0
    for a, b in kanten:
        k = max(2, int(n * math.dist(a, b) / umfang))
        pts = []
        for j in range(k + 1):
            u, v = a[0] + (b[0] - a[0]) * j / k, a[1] + (b[1] - a[1]) * j / k
            q = (u if lage == dd.SENKRECHT else v) - e
            pts.append((u, v, -math.sqrt(R * R - q * q)))
        lg += sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
    return lg / 2


katalog = json.loads((HIER / "daten" / "geometrie_katalog.json").read_text(encoding="utf-8"))
soll = next(e for e in katalog["eintraege"] if e["id"] == "B12")["soll_schnitt"]["laenge"]
U = sw.mit_radius(dict(form="U-Profil", a=60, b=30, wand=4), {})
G = dict(d=88.9)
lg, sch = sw.ende(U, 0, sw.ACHSEN[0], None, None, G)
assert not sch and abs(lg - 121.8616) < 0.001 and abs(round(lg, 2) - soll) < 1e-9, (lg, soll)
assert abs(lg - integral(sk.Querschnitt(U), G)) < 0.001
faelle = 0
for prof in (dict(form="L-Profil", a=60, b=40, wand=5), dict(form="C-Profil", a=80, b=40, wand=3, lippe=15),
             dict(form="T-Profil", a=50, b=50, wand=6), dict(form="I-/H-Träger", a=100, b=50, wand=5),
             dict(form="U-Profil", a=80, b=45, wand=6)):
    qs = sk.Querschnitt(sw.mit_radius(prof, {}))
    for g in (dict(d=168.3), dict(d=168.3, lage=dd.SENKRECHT), dict(d=219.1, versatz=12.0)):
        r = dd.ende_gegen(qs, g)
        assert abs(r["laenge"] - integral(qs, g)) < 0.005, (prof["form"], g, r["laenge"], integral(qs, g))
        faelle += 1
for falsch, text in ((dict(d=88.9, zweites=dict(d=60, winkel=30)), "Y-/K"),):
    try:
        dd.ende_gegen(sk.Querschnitt(U), falsch)
        raise AssertionError("ohne Meldung")
    except ValueError as f:
        assert text in str(f), f
try:
    sw.ende(sw.mit_radius(dict(form="Flachstahl", a=60, wand=4), {}), 0, sw.ACHSEN[0], None, None, G)
    raise AssertionError("Flachstahl ohne Meldung")
except ValueError:
    pass
QR = sk.Querschnitt(sw.mit_radius(dict(form="Quadratrohr", a=40, b=40, wand=3), {}))
assert dd.ende_gegen(QR, dict(d=60))["laenge"] == dd.ende(dd.querschnitt_rohr(QR), dd.querschnitt_gegen(dict(d=60)),
                                                          90.0, 0.0)["laenge"]
ok(f"G1 U 60×30×4 an RR 88,9: {lg:.4f} mm (Soll {soll}), {faelle} Fälle L/C/T/I/U wie das Integral, Y/K und "
   "Flachstahl mit Meldung, Quadratrohr bitgleich")

qs = sk.Querschnitt(U)
R = 44.45
tiefe = R - math.sqrt(R * R - 30 ** 2)
e = dict(laenge=300, a=dict(winkel=0), b=dict(winkel=0, gegen=dict(G)), konturen=[])
assert abs(dd.ende_gegen(qs, G)["tiefe"] - tiefe) < 0.001
assert abs(sk.schnitt_x(qs, e["b"], 15.0, 0.0) - tiefe) < 0.01 and sk.schnitt_x(qs, e["b"], 15.0, 30.0) < 1e-6
netz = rohr3d.netz(e, U, 300)
eb = [c for z in netz["l"]["EB"] for c in z]
zs = eb[2::3]
assert abs((max(zs) - min(zs)) - tiefe) < 0.05 and abs(max(zs) - 300) < 0.01, (min(zs), max(zs))
assert netz["l"].get("HK"), "Gegenrohr als Hilfskörper im 3D"
gs = {g["feld"]: g for g in ec.griffe(qs, e["b"])}
assert {"gegen_winkel", "gegen_d", "gegen_versatz"} <= set(gs), set(gs)
g = gs["gegen_d"]
neu, _ = ec.zug(qs, e["b"], g, g["s"], g["d"] + 2.0, an=False)
assert abs(ec._d_an(qs, dict(e["b"], **neu), g["s"]) - g["d"] - 2.0) < 0.05, neu
ok(f"G2 Abwicklung und 3D: Sattel {tiefe:.2f} mm tief, Gegenrohr als Hilfskörper, Griffe ziehen das Maß")

import schnittweg_2d_step as s2  # noqa: E402

r = s2.abgleich(HIER / "step_katalog" / "GK09_U60x30x4_Sattel_an_RR88-9.step",
                anpassen=lambda _a, ein: dict(ein, b=dict(gegen=dict(G))))
t = r["teile"][0]
assert not r["befunde"] and t["lage_max"] <= 0.02 and abs(t["laenge_abw_proz"]) <= 0.01, r
ok(f"G3 GK09 als Gegenrohr eingetragen: 2D {t['lage_max']:.3f} mm an der STEP, Länge {t['laenge_abw_proz']:+.4f} %")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
k = db.kontext()
prof_id = next(p_ for p_, v in k.profile.items() if v.get("form") == "U-Profil")
p = dict(profil_id=prof_id, werkstoff_id="S235-10219", laenge=500, stueck=1,
         technik=json.dumps(dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0), konturen=[])))
d = SchneidwegDialog(None, p, k.profile[prof_id], dict(maschine="T11", stange=6000), k, db.tabellen(), db)
assert d.gegen_knopf["b"].isEnabled() and d.gegen_knopf["a"].isEnabled()
d.reject()
ok("G4 Rohr-Editor: Gegenrohr am U-Profil wählbar")
print("Alles in Ordnung.")
