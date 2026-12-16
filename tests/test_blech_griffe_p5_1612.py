"""P5 (Plan „Jede Kontur bearbeitbar“, Patrick 15.12.2026): dieselben Griffe im Blech-Editor.

- B1 Kern (blech_zeichnen): Maß-/Drehgriffe einer Innenkontur, Eckpunkte eines Polygons ziehen, löschen, einfügen;
  die übrigen Punkte bleiben an ihrer Stelle im Blech (Lage x/y wird nachgeführt), auch gedreht.
- B2 Lage im 3D: Polygon-Zuschnitt nicht ab (0, 0) -> Innenkonturen im 3D und im STEP-Export an derselben Stelle zur
  Außenkontur wie in der Abwicklung (vorher um die Ecke des Polygons versetzt).
- B3 Abwicklung (BlechSkizze): Griffe der gewählten Kontur ziehen (ein Rückgängig-Schritt), Rechtsklick-Menü
  „Punkt N löschen“ / „Punkt einfügen“.
- B4 3D (editor_griffe_blech.BlechWerkzeug): Griffe auf dem gefalteten Blech, Maß ziehen, Eckpunkt ziehen, löschen und
  per Doppelklick auf eine Kante einfügen; Rechnung danach wie bei Eingabe in der Tabelle.

Aufruf: python tests/test_blech_griffe_p5_1612.py
"""
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rohrlaser import blech, blech3d, blech_zeichnen as bz, schneidweg as sw  # noqa: E402


def ok(t):
    print("OK    ", t)


def absolut(z):
    """Eckpunkte des Polygons z im Blech (Lage + gedrehte Punkte um die Mitte)."""
    return [(float(z["x"]) + x, float(z["y"]) + y) for x, y in bz.polygon_ecken(z)]


def gleich(a, b, tol=0.002):
    return len(a) == len(b) and all(math.dist(p, q) <= tol for p, q in zip(a, b))


# ------------------------------------------------------------------ B1 Kern
rechteck = dict(art=sw.RECHTECK, anzahl=1, b=30, h=16, r=3, x=60, y=50)
felder = sorted(g["feld"] for g in bz.kontur_griffe(rechteck))
assert "b" in felder and "h" in felder and "drehung" in felder and "abstand" not in felder, felder
gb = next(g for g in bz.kontur_griffe(rechteck) if g["feld"] == "b")
neu, text = bz.griff_gezogen(rechteck, gb, gb["richtung"][0] * 5, gb["richtung"][1] * 5)
assert neu.get("b") and neu["b"] > 30 and text, (neu, text)
assert not [g for g in bz.kontur_griffe(dict(art=sw.BOHRUNG, anzahl=1, d=10)) if g["feld"] == "drehung"]

for dreh in (0, 30):
    poly = dict(art=sw.POLYGON, anzahl=1, punkte="0,0; 20,0; 20,10; 0,10", x=140, y=50, drehung=dreh)
    alt = absolut(poly)
    lokal = bz.polygon_ecken(poly)[2]
    aend = bz.polygon_ecke_neu(poly, 2, (lokal[0] + 4, lokal[1] + 3), raster=0)
    p2 = dict(poly, **aend)
    jetzt = absolut(p2)
    assert gleich([jetzt[i] for i in (0, 1, 3)], [alt[i] for i in (0, 1, 3)]), (dreh, alt, jetzt)
    assert math.dist(jetzt[2], (alt[2][0] + 4, alt[2][1] + 3)) < 0.01, (dreh, jetzt[2])
    weg = dict(poly, **bz.polygon_ecke_weg(poly, 1))
    assert len(bz.polygon_ecken(weg)) == 3 and gleich(absolut(weg), [alt[i] for i in (0, 2, 3)])
    dazu = dict(poly, **bz.polygon_ecke_dazu(poly, 0))
    assert len(bz.polygon_ecken(dazu)) == 5
    assert gleich([absolut(dazu)[i] for i in (0, 2, 3, 4)], alt)
assert bz.polygon_ecke_weg(dict(art=sw.POLYGON, punkte="0,0; 10,0; 0,10", x=0, y=0), 0) is None
assert bz.polygon_ecke_neu(poly, 2, bz.polygon_ecken(poly)[1], raster=0) is None      # auf Punkt 2
# Codex #930: Drehgriff am Polygon; Polygon ohne Lage: Eckpunkt bearbeiten lässt alles an seiner Stelle
pd = [g for g in bz.kontur_griffe(dict(art=sw.POLYGON, anzahl=1, punkte="0,0; 20,0; 20,10; 0,10", x=0, y=0))
      if g["feld"] == "drehung"]
assert len(pd) == 1 and pd[0]["punkt"][0] > 11, pd
aend, _ = bz.griff_gezogen(dict(art=sw.POLYGON, punkte="0,0; 20,0; 20,10; 0,10", x=0, y=0), pd[0],
                           -pd[0]["punkt"][0], pd[0]["punkt"][0])        # Griff auf 90° ziehen
assert aend == {"drehung": 90.0}, aend
ef = dict(dicke=2, laenge=200, breite=100, konturen=[dict(art=sw.POLYGON, anzahl=1, punkte="0,0; 20,0; 20,10; 0,10"),
                                                     dict(art=sw.BOHRUNG, anzahl=1, d=8)])
zsf = blech.zuschnitt(ef)
vorher = {r: (x, y) for r, x, y in bz.kontur_mitten(ef, zsf)}
fest = bz.festgehalten(ef, zsf)
assert all(fest["konturen"][r].get("x") is not None for r in vorher)
assert {r: (x, y) for r, x, y in bz.kontur_mitten(fest, zsf)} == {r: (round(x, 3), round(y, 3)) for r, (x, y)
                                                                    in vorher.items()}
alt_f = absolut(fest["konturen"][0])
p0 = dict(fest["konturen"][0], **bz.polygon_ecke_weg(fest["konturen"][0], 1))
assert gleich(absolut(p0), [alt_f[i] for i in (0, 2, 3)])
assert "x" not in ef["konturen"][0]                       # Original unverändert
ok("B1 Kern: Maß-/Drehgriffe, Eckpunkt ziehen/löschen/einfügen, übrige Punkte bleiben (auch 30° gedreht)")

# ------------------------------------------------------------------ B2 Lage im 3D
e = dict(dicke=2, werkstoff="S235", form=blech.POLYGON, punkte="10,10; 210,10; 210,110; 10,110",
         konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=60, y=40)])
zs = blech.zuschnitt(e)
(_, cx, cy), = blech3d.kontur_mitten(e, zs)
assert (cx, cy) == (50.0, 30.0), (cx, cy)                     # 50 vom linken Rand wie in der Abwicklung
(_, sx, sy), = [m for m in bz.kontur_mitten(e, zs)]
assert (sx - 10, sy - 10) == (cx, cy)
gleich_e = dict(e, punkte="0,0; 200,0; 200,100; 0,100", konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=50, y=30)])
assert blech3d.netz(e, zs)["p"] == blech3d.netz(gleich_e, blech.zuschnitt(gleich_e))["p"]
zwei = dict(e, konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10), dict(art=sw.BOHRUNG, anzahl=1, d=10)])
assert [round(m[1], 3) for m in blech3d.kontur_mitten(zwei, zs)] == [66.667, 133.333]    # gleiche Zeilen getrennt
ok("B2 Lage im 3D/STEP: Polygon ab (10, 10) -> Bohrung 50 mm vom Rand wie in der Abwicklung (vorher 60)")

# ------------------------------------------------------------------ B3/B4 Oberfläche
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser.blech_dialog import BlechDialog  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.editor_griffe_blech import BlechWerkzeug  # noqa: E402

db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
start = dict(dicke=2, laenge=200, breite=100,
             konturen=[dict(art=sw.RECHTECK, anzahl=1, b=30, h=16, r=3, x=60, y=50),
                       dict(art=sw.POLYGON, anzahl=1, punkte="0,0; 20,0; 20,10; 0,10", x=140, y=50)])
d = BlechDialog(None, db, start)
ed = d.editor
d.resize(1366, 728)
d.show()


def warten():
    for _ in range(8):
        app.processEvents()
    for _ in range(100):
        if not ed.zeitgeber.isActive():
            break
        QTest.qWait(20)
    app.processEvents()


warten()
assert isinstance(ed.werkzeug, BlechWerkzeug)

# B3 Abwicklung
sk = d.skizze
sk.markieren("kontur:0")
sk.grab()
gr = [x for x in sk._k_griffe if x[2]["feld"] == "b"]
assert gr, [x[2]["feld"] for x in sk._k_griffe]
q, _, g = gr[0]
schritte = ed.verlauf.count()
px_mm = sk.px(1, 0).x() - sk.px(0, 0).x()
ziel = QPointF(q.x() + g["richtung"][0] * 4 * px_mm, q.y())
QTest.mousePress(sk, Qt.LeftButton, Qt.NoModifier, q.toPoint())
QTest.mouseMove(sk, ziel.toPoint())
assert sk.live and "30" not in sk.live.split()[0], sk.live
QTest.mouseRelease(sk, Qt.LeftButton, Qt.NoModifier, ziel.toPoint())
warten()
b_neu = d.eingaben()["konturen"][0]["b"]
assert b_neu > 30, b_neu
assert ed.verlauf.count() == schritte + 1, (ed.verlauf.count(), schritte)
sk.markieren("kontur:1")
sk.grab()
ecken = [x for x in sk._k_griffe if x[2]["feld"] == "ecke"]
assert len(ecken) == 4
m = sk.menue(ecken[0][0].toPoint())
assert [a.text() for a in m.actions()][0] == "Punkt 1 löschen"
mitte = (ecken[0][0] + ecken[1][0]) / 2
m2 = sk.menue(mitte.toPoint())
assert "Punkt einfügen" in [a.text() for a in m2.actions()]
next(a for a in m2.actions() if a.text() == "Punkt einfügen").trigger()
warten()
assert len(bz.polygon_ecken(d.eingaben()["konturen"][1])) == 5
ok("B3 Abwicklung: Maßgriff ziehen (ein Rückgängig-Schritt), Menü Punkt löschen/einfügen")

# B4 3D
a = ed.ansicht()
w = ed.werkzeug
ed.waehlen("kontur:0")
warten()
a.grab()
assert w.aktiv() and w._griffe, w._griffe
gh = next(x for x in w._griffe if x["griff"]["feld"] == "h")
b0, h0 = d.eingaben()["konturen"][0]["b"], d.eingaben()["konturen"][0]["h"]
ux, uy = gh["griff"]["richtung"]
schritte = ed.verlauf.count()
ziel = gh["punkt"] + gh["ex"] * (ux * 3) + gh["eq"] * (uy * 3)
assert w.druck(gh["punkt"], Qt.LeftButton)
w.ziehen(ziel)
assert w.live, w.live
w.loslassen(ziel)
warten()
k0 = d.eingaben()["konturen"][0]
assert k0["h"] > h0 and k0["b"] == b0, (k0, h0)
assert ed.verlauf.count() == schritte + 1
assert d.ergebnis["richtpreis"] and not d.ergebnis["fehler"]

ed.waehlen("kontur:1")
warten()
a.grab()
ecken3 = [x for x in w._griffe if x["griff"]["feld"] == "ecke"]
assert len(ecken3) == 5, len(ecken3)
z1 = d.eingaben()["konturen"][1]
alt = absolut(z1)
ge = ecken3[2]
assert w.druck(ge["punkt"], Qt.LeftButton)
w.ziehen(ge["punkt"] + ge["ex"] * 3.0, Qt.AltModifier)
w.loslassen()
warten()
jetzt = absolut(d.eingaben()["konturen"][1])
assert gleich([jetzt[i] for i in (0, 1, 3, 4)], [alt[i] for i in (0, 1, 3, 4)], 0.01), (alt, jetzt)
assert abs(jetzt[2][0] - alt[2][0] - 3.0) < 0.05 and abs(jetzt[2][1] - alt[2][1]) < 0.05, (alt[2], jetzt[2])
a.grab()
ecken3 = [x for x in w._griffe if x["griff"]["feld"] == "ecke"]
assert w.ecke_loeschen(ecken3[4]) == ""
warten()
assert len(bz.polygon_ecken(d.eingaben()["konturen"][1])) == 4
ed2 = ecken3[0]["punkt"]
a.zoomen(4.0, ed2.x(), ed2.y())                # Bild groß genug, dass die Kantenmitte nicht am Punkt fängt
a.grab()
ecken3 = [x for x in w._griffe if x["griff"]["feld"] == "ecke"]
mitte = (ecken3[0]["punkt"] + ecken3[1]["punkt"]) / 2
assert w.doppelklick(mitte)
warten()
assert len(bz.polygon_ecken(d.eingaben()["konturen"][1])) == 5
assert d.ergebnis["richtpreis"] and not d.ergebnis["fehler"]
d.reject()
ok("B4 3D: Griffe auf dem gefalteten Blech, Maß ziehen (ein Schritt), Eckpunkt ziehen/löschen/Doppelklick einfügen")
