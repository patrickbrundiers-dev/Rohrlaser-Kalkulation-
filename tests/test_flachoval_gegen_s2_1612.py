"""Stufe 2 Paket S2 Teil 3 Plan „Jede Kontur bearbeitbar“ (Patrick 16.12.2026, Katalog B08): Ende eines Flachovals
auf einem Gegenrohr.
- K1 Prüfteil GK06 (Flachoval 60×30×2, Ende als Sattel an Rundrohr Ø88,9): Schnittlänge = Katalog-Soll 162,93 mm
  (Integral) bis 0,1 %, Ausschnitt 11,65 mm tief = R − √(R² − 30²) analytisch.
- K2 Grenzen: Durchbruch und STEP-Erkennung bleiben bei Rund-/Quadrat-/Rechteckrohr; offene Profile weiter mit
  Meldung; bestehende Formen bitgleich.
- K3 Griffe am Flachoval-Ende (Winkel, Ø, Versatz) und Abwicklung zeichnet den Sattel.

Aufruf: python tests/test_flachoval_gegen_s2_1612.py
"""
import json
import math
import os
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import durchdringung as dd, ende_kern as ec, schneidweg as sw, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


FO = sw.mit_radius(dict(form="Flachoval", a=60, b=30, wand=2), {})
qs = sk.Querschnitt(FO)
G = dict(d=88.9, lage=dd.SENKRECHT)
katalog = json.loads((HIER / "daten" / "geometrie_katalog.json").read_text(encoding="utf-8"))
soll = next(e for e in katalog["eintraege"] if e["id"] == "B08")["soll_schnitt"]["laenge"]

# ------------------------------------------------------------------ K1
lg, sch = sw.ende(FO, 0, sw.ACHSEN[0], None, None, G)
assert not sch and abs(lg - soll) / soll < 0.001, (lg, soll)
r = dd.ende_gegen(qs, G)
R = 88.9 / 2
assert abs(r["tiefe"] - (R - math.sqrt(R * R - 30 ** 2))) < 0.01, r["tiefe"]
# Skizze/Abwicklung legt die Punkte auf den Halbkreis wie ende_gegen (Codex-Befund PR 950: vorher 169,21 mm)
from rohrlaser import abwicklung as ab  # noqa: E402
m_ = ab.Mantel(qs)
pk = [(m_.t(s), d) for s, d in sk.ende_abwicklung(qs, dict(gegen=G), 720)]
lg2d = sum(math.dist(a, b) for a, b in zip(pk, pk[1:]))
assert abs(lg2d - r["laenge"]) / r["laenge"] < 0.0005, (lg2d, r["laenge"])
ok(f"K1 GK06: Flachoval an Ø88,9 {lg:.2f} mm (Soll {soll}), Tiefe {r['tiefe']:.2f} mm wie analytisch")

# ------------------------------------------------------------------ K2
assert "Flachoval" in dd.ENDE_FORMEN and "Flachoval" not in dd.GESCHLOSSEN
try:
    dd.durchbruch_umriss(qs, "oben", dict(d=20))
    raise AssertionError("Durchbruch am Flachoval darf (noch) nicht gehen")
except ValueError:
    pass
FL = sw.mit_radius(dict(form="Flachstahl", a=60, wand=4), {})     # offene Profile seit S2 Teil 4 (GK09) mit Gegenrohr
try:
    sw.ende(FL, 0, sw.ACHSEN[0], None, None, G)
    raise AssertionError("Flachstahl ohne Meldung")
except ValueError as f:
    assert "Flachoval" in str(f), f
QR = sw.mit_radius(dict(form="Quadratrohr", a=40, b=40, wand=3), {})
assert sw.ende(QR, 0, sw.ACHSEN[0], None, None, dict(d=60)) == \
    (dd.ende(dd.querschnitt_rohr(sk.Querschnitt(QR)), dd.querschnitt_gegen(dict(d=60)), 90.0, 0.0)["laenge"], False)
ok("K2 Durchbruch/STEP-Erkennung unverändert, Flachstahl mit Meldung, Quadratrohr bitgleich")

# ------------------------------------------------------------------ K3
e = dict(gegen=dict(G))
gs = {g["feld"]: g for g in ec.griffe(qs, e)}
assert set(gs) == {"gegen_winkel", "gegen_d", "gegen_versatz"}, set(gs)
g = gs["gegen_d"]
neu, _ = ec.zug(qs, e, g, g["s"], g["d"] + 2.0, an=False)
assert abs(ec._d_an(qs, dict(e, **neu), g["s"]) - g["d"] - 2.0) < 0.05, neu
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import skizze_widget as skw  # noqa: E402
app = QApplication.instance() or QApplication([])
b = skw.Skizze(FO, 300)
b.modus = skw.ABWICKLUNG
b.resize(1100, 560)
b.zeigen(dict(a=dict(winkel=0), b=dict(winkel=0, gegen=dict(G)), konturen=[]))
b.grab()
assert {x[2]["feld"] for x in b._end_griffe if x[1] == "b"} == set(gs), b._end_griffe
ok("K3 Griffe am Flachoval-Ende (Winkel, Ø, Versatz), Abwicklung zeigt sie")
print("Alles in Ordnung.")
from testende import beenden  # noqa: E402
beenden()
