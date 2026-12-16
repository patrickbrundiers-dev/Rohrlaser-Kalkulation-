"""P1 Plan „Jede Kontur bearbeitbar“ (15.12.2026): Griffe für Maße, Drehung und Teilung in Abwicklung und 3D.
- K1 griff_kern: Griffe je Art (Bohrung Ø, Langloch l/b, Rechteck b/h/r, Ausklinkung b/r, Schlitz b, Drehung,
  Teilung), Fangen 0,5 mm, Grenzen (Langloch b ≤ l, Radius ≤ halbe Seite), Drehwinkel mit 15°-Fang.
- K2 Jeder Maß-Griff liegt auf dem Umriss der Kontur (skizze.umriss_kontur), auch quer und gedreht.
- K3 Lochkontur in Abwicklung/Schnittkörper (abwicklung.kontur_s = rohr3d.loch_poly) liegt wie Skizze, 3D-Linie
  (skizze.platzieren) und STEP-Export, nicht gespiegelt (gedrehtes Rechteck, Polygon; Kastenrohr und Rundrohr).
- E1 Abwicklung: Griff Ø ziehen ändert Maß 1 der Zeile (ein Schritt beim Loslassen), Alt = frei; Drehgriff dreht
  ein Rechteck; Doppelklick öffnet ein Eingabefeld (Rechnung geht).
- E2 3D: dieselben Griffe am Modell, Ziehen ändert das Maß live, ein Rückgängig-Schritt; Doppelklick = Eingabe.

Aufruf: python tests/test_griffe_p1_1512.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import griff_kern as gk, schneidweg as sw, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


def strecke(p, a, b):
    dx, dq = b[0] - a[0], b[1] - a[1]
    lg = dx * dx + dq * dq
    t = 0.0 if lg < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dq) / lg))
    return math.hypot(a[0] + t * dx - p[0], a[1] + t * dq - p[1])


def felder(e):
    return [g["feld"] for g in gk.griffe(e)]


# ------------------------------------------------------------------ K1 Griffe je Art
assert felder(dict(art=sw.BOHRUNG, d=10)) == ["d"]
assert felder(dict(art=sw.LANGLOCH, l=30, b=10)) == ["l", "b", "drehung"]
assert felder(dict(art=sw.RECHTECK, b=30, h=20, r=2)) == ["b", "h", "r", "drehung"]
assert felder(dict(art=sw.AUSKLINKUNG, l=30, b=20, r=3)) == ["b", "r", "drehung"]
assert felder(dict(art=sw.SCHLITZ, l=30, b=8)) == ["b", "drehung"]
assert felder(dict(art=sw.POLYGON, punkte="0,0; 10,0; 5,8")) == []
assert felder(dict(art=sw.SONDERKONTUR, laenge=50, huelle=20)) == []
assert felder(dict(art=sw.BOHRUNG, d=10, umriss=[(0, 0), (5, 0), (5, 5)])) == []       # Umriss aus der STEP
assert felder(dict(art=sw.BOHRUNG, d=10, anzahl=3, x=50, abstand=40)) == ["d", "abstand"]
assert felder(dict(art=sw.BOHRUNG, d=10, anzahl=3)) == ["d"]       # verteilt: keine Teilung zum Ziehen
g = gk.griffe(dict(art=sw.BOHRUNG, d=10))[0]
assert g["punkt"] == (5.0, 0.0) and gk.wert_neu(g, 1.0) == 12.0 and gk.wert_neu(g, 1.13) == 12.5
assert gk.wert_neu(g, 1.13, an=False) == 12.3 and gk.wert_neu(g, -10) == gk.MIN_MASS
ll = {g["feld"]: g for g in gk.griffe(dict(art=sw.LANGLOCH, l=30, b=10))}
assert gk.wert_neu(ll["b"], 20) == 30 and gk.wert_neu(ll["l"], -20) == 10       # b ≤ l, l ≥ b
re_ = {g["feld"]: g for g in gk.griffe(dict(art=sw.RECHTECK, b=30, h=20, r=2))}
assert gk.wert_neu(re_["r"], 100) == 10 and gk.wert_neu(re_["r"], -100) == 0     # r ≤ halbe kleinere Seite
assert gk.wert_neu(re_["b"], -100) == 4                                          # b ≥ 2 r
e = dict(art=sw.RECHTECK, b=30, h=20)
assert gk.drehung_neu(e, (1, 1)) == 45 and gk.drehung_neu(e, (math.cos(math.radians(47)), math.sin(math.radians(47)))) == 45
assert gk.drehung_neu(e, (math.cos(math.radians(50.4)), math.sin(math.radians(50.4)))) == 50
assert gk.drehung_neu(dict(e, quer=True), (0, 1)) == 0 and gk.drehung_neu(e, (0, -1)) == 270
assert gk.aenderung({"feld": "drehung"}, 0) == {"drehung": None} and gk.aenderung(g, 12) == {"d": 12}
assert gk.text(g, 12) == "Ø d 12 mm" and gk.vorschau(dict(e, drehung=30), {"feld": "drehung"}, 0) == e
ok("K1 Griffe je Art, Fangen 0,5 mm, Grenzen, Drehwinkel mit 15°-Fang, Teilung nur bei Muster")

# ------------------------------------------------------------------ K2 Griffe auf dem Umriss
n_fall = 0
for basis in (dict(art=sw.BOHRUNG, d=12), dict(art=sw.LANGLOCH, l=40, b=12), dict(art=sw.RECHTECK, b=30, h=20, r=4),
              dict(art=sw.RECHTECK, b=30, h=20), dict(art=sw.AUSKLINKUNG, l=30, b=20, r=5),
              dict(art=sw.SCHLITZ, l=30, b=8)):
    for extra in ({}, dict(quer=True), dict(drehung=30), dict(quer=True, drehung=110)):
        e = dict(basis, **extra)
        um = sk.umriss_kontur(e, n=720)
        for g in gk.griffe(e):
            if g["feld"] in ("drehung", "abstand"):
                continue
            ab = min(strecke(g["punkt"], um[i], um[(i + 1) % len(um)]) for i in range(len(um)))
            assert ab < 0.1, (e, g["feld"], g["punkt"], ab)     # Bogen im Umriss als Sehnen
            n_fall += 1
ok(f"K2 Jeder Maß-Griff liegt auf dem Umriss der Kontur ({n_fall} Griffe, auch quer und gedreht)")

# ------------------------------------------------------------------ K3 Lochkontur nicht gespiegelt
from rohrlaser import abwicklung as abw  # noqa: E402


def neigung(pts, x0, s0):
    """Vorzeichen der Kreuzkorrelation längs/quer: zeigt, wohin eine gedrehte Kontur geneigt ist."""
    return sum((x - x0) * (s - s0) for x, s in pts)


n_fall = 0
for prof in (dict(form="Quadratrohr", a=40, b=40, wand=3), dict(form="Rechteckrohr", a=60, b=40, wand=3),
             dict(form="Rundrohr", a=40, wand=2)):
    qs = sk.Querschnitt(prof)
    ring = abw.ringe(qs)
    for seite in [f.name for f in qs.flaechen] or ["0°", "90°", "200°"]:
        for basis in (dict(art=sw.RECHTECK, b=16, h=6, drehung=30), dict(art=sw.LANGLOCH, l=20, b=6, drehung=-40),
                      dict(art=sw.POLYGON, punkte="0,0; 12,0; 0,6")):
            e = dict(basis, x=100, seite=seite, q=2 if qs.flaechen else 0)
            d = dict(eingabe=e, x=100, zeile=0)
            s0 = sk.s_lage(qs, e)
            loch = abw.kontur_s(qs, d, {}, ring)
            if not loch:
                continue
            linie = []
            for x, u, v in sk.platzieren(qs, d)[0]:
                s_ = sk.uv_zu_s(qs, u, v)
                linie.append((x, s_ + qs.umfang * round((s0 - s_) / qs.umfang)))
            skizze = [(100 + dx, s0 + dq) for dx, dq in sk.umriss_kontur(e)]
            a, b_, c = neigung(skizze, 100, s0), neigung(linie, 100, s0), neigung(loch, 100, s0)
            assert a * b_ > 0 and a * c > 0, (prof["form"], seite, basis, a, b_, c)
            n_fall += 1
assert n_fall >= 24, n_fall
ok(f"K3 Lochkontur in Abwicklung/Schnittkörper liegt wie Skizze und 3D-Linie, nicht gespiegelt ({n_fall} Fälle)")

# ------------------------------------------------------------------ E1 Abwicklung
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
k = db.kontext()
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0),
               konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=120, seite="oben"),
                         dict(art=sw.RECHTECK, anzahl=1, b=40, h=20, r=2, x=300, seite="oben")])
p = dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=500, stueck=10, technik=json.dumps(technik))


def warten():
    for _ in range(5):
        app.processEvents()


d = SchneidwegDialog(None, p, k.profile["QR 40x40x3"], dict(maschine="T11", stange=6000), k, db.tabellen(), db)
ed = d.editor
d.resize(1600, 1000)
d.show()
warten()
ed.abwicklung_knopf.click()
warten()
f = ed.abwicklung_fenster
f.resize(1400, 700)
b = f.bild
b.markieren(0)
b.grab()
gr = next(x for x in b._griffe if x[1]["feld"] == "d")
p0 = gr[0]
s = b.massstab()
schritte = ed.verlauf.count()
QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, p0.toPoint())
QTest.mouseMove(b, QPointF(p0.x() + 2.1 * s, p0.y()).toPoint())          # 2,1 mm nach außen: Ø 10 + 4,2 -> 14
warten()
assert "Ø d 14 mm" in b.live, b.live
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, QPointF(p0.x() + 2.1 * s, p0.y()).toPoint())
warten()
assert d.eingaben()["konturen"][0]["d"] == 14, d.eingaben()["konturen"][0]
assert d.tabelle.item(0, 2).text() == "14", d.tabelle.item(0, 2).text()
assert ed.verlauf.count() == schritte + 1, (ed.verlauf.count(), schritte)
assert f.bild.eingaben["konturen"][0]["d"] == 14 and b.live == ""
ed.verlauf.undo()
warten()
assert d.eingaben()["konturen"][0]["d"] == 10
ed.verlauf.redo()
warten()
# Drehgriff am Rechteck: auf 90° ziehen
b.markieren(1)
b.grab()
gd = next(x for x in b._griffe if x[1]["feld"] == "drehung")
m = gd[3]
QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, gd[0].toPoint())
ziel = QPointF(m.x(), m.y() + 40)                       # unter der Mitte: +q (s nach unten) = 90°
QTest.mouseMove(b, ziel.toPoint())
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, ziel.toPoint())
warten()
assert d.eingaben()["konturen"][1].get("drehung") == 90, d.eingaben()["konturen"][1]
# die Griffe eines gedrehten Rechtecks liegen auf seinem Rand, wie die Abwicklung ihn zeichnet (Kontur auf der
# Fläche; über die Kante hinaus folgt der Rand dem Eckradius, die Griffe bleiben in der Ebene der Kontur)
d._verschoben(1, dict(b=16, h=10, drehung=30))
warten()
b.markieren(1)
b.grab()
lage = next(x for x in b.lagen() if x["zeile"] == 1)
rand = b._abw_kontur(lage)
s0 = sk.s_lage(b.qs, lage["eingabe"])
for g in gk.griffe(lage["eingabe"]):
    if g["feld"] in ("drehung", "abstand"):
        continue
    pm = (lage["x"] + g["punkt"][0], s0 + g["punkt"][1])
    ab = min(strecke(pm, rand[i], rand[(i + 1) % len(rand)]) for i in range(len(rand)))
    assert ab < 0.2, (g["feld"], pm, ab)
# Doppelklick auf den Griff b: Eingabefeld, Rechnung 50/2
b.markieren(1)
b.grab()
gb = next(x for x in b._griffe if x[1]["feld"] == "h")
feld = b.griff_bearbeiten(gb)
feld.setText("50/2")
QTest.keyClick(feld, Qt.Key_Return)
warten()
assert d.eingaben()["konturen"][1]["h"] == 25, d.eingaben()["konturen"][1]
assert d.eingaben()["konturen"][1]["drehung"] == 30
# Kontur über der Naht der Abwicklung (Mitte bei s = 0): jeder Griff liegt im sichtbaren Streifen 0 … Umfang
f0 = b.qs.flaechen[0]
d._verschoben(1, dict(seite=f0.name, q=-f0.breite / 2 + 2, drehung=210))
warten()
assert d.eingaben()["konturen"][1].get("seite", f0.name) == f0.name, d.eingaben()["konturen"][1]
b.markieren(1)
b.grab()
av = b._ansichten()[0]
oben, unten = sorted((b._bild(av, 300, 0.0).y(), b._bild(av, 300, b.qs.umfang).y()))
assert len(b._griffe) >= 4
for x in b._griffe:
    assert oben - 0.5 <= x[0].y() <= unten + 0.5, (x[1]["feld"], x[0], oben, unten)
ok("E1 Abwicklung: Griff Ø ziehen (ein Schritt, Rückgängig), Drehgriff 90°, Doppelklick mit Rechnung")
ok("E1b Kontur über der Naht: alle Griffe im sichtbaren Streifen der Abwicklung")

# ------------------------------------------------------------------ E2 3D
a = d.ansicht3d.ansicht
w = ed.werkzeug
ed.modus_setzen("3D")
warten()
ed.waehlen("kontur:0")
a.grab()
mg = [x for x in w._griffe if x["art"] == "mass"]
assert [x["griff"]["feld"] for x in mg] == ["d"], [x["griff"]["feld"] for x in mg]
g3 = mg[0]
assert w.treffer(g3["punkt"]) is g3
schritte = ed.verlauf.count()
assert w.druck(g3["punkt"], Qt.LeftButton) and ed._still
w.ziehen(g3["punkt"] + g3["richtung"] * 3.0)             # 3 mm nach außen: Ø 14 + 6 -> 20
assert d.eingaben()["konturen"][0]["d"] == 20 and "Ø d 20 mm" in w.live, (d.eingaben()["konturen"][0], w.live)
w.loslassen()
assert ed.verlauf.count() == schritte + 1 and not ed._still
ed.waehlen("kontur:0")
a.grab()
g3 = next(x for x in w._griffe if x["art"] == "mass")
feld = w.griff_bearbeiten(g3)
feld.setText("16")
QTest.keyClick(feld, Qt.Key_Return)
warten()
assert d.eingaben()["konturen"][0]["d"] == 16
ed.waehlen("kontur:1")
a.grab()
assert {x["griff"]["feld"] for x in w._griffe if x["art"] == "mass"} == {"b", "h", "r", "drehung"}
ok("E2 3D: dieselben Griffe am Modell, Ziehen ändert das Maß live, ein Rückgängig-Schritt, Doppelklick = Eingabe")
d.reject()
print("Alles in Ordnung.")
