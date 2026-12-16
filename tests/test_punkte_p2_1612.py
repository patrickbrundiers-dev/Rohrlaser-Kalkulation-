"""P2 Plan „Jede Kontur bearbeitbar“ (Patrick 15.12.2026, weiter 16.12.): Eckpunkte im Bild, freie Kontur.
- K1 frei(): Bohrung, Langloch, Rechteck (scharf, Eckradius, Radius = halbe Seite, Fase) als Polygon mit gleicher
  Form (Hüllmaß gleich, Abweichung zum Umriss nur dessen Sehnenfehler, Schnittlänge bis 0,03 mm), auch quer und
  gedreht; nicht für Schlitz (zum Ende offen), Bohrung am Rundrohr, schräge/gemessene Konturen.
- K2 ecken(): Eckpunkte liegen auf skizze.umriss_kontur (Polygon mit Bögen, quer, Drehung, Spiegeln;
  Sonderkontur); einen Punkt ziehen lässt alle anderen am Rohr stehen (Lage wird nachgeführt), Kasten und Rundrohr.
- K3 Einfügen auf Bogen und Gerade ohne Formänderung, Löschen, ungültige Form (Kanten kreuzen) wird abgelehnt;
  Sonderkontur: neuer Umriss, Schnittlänge = Umfang, Ränder der Messung entfallen.
- E1 Abwicklung: Punkt ziehen (ein Rückgängig-Schritt, Original grau, Abweichung zur STEP), Rechtsklick löscht,
  Doppelklick auf eine Kante fügt ein.
- E2 3D: Punkte als Griffe, Ziehen, Einfügen per Doppelklick, Menü „Punkt löschen“ und „In freie Kontur
  umwandeln“ (Rechteck -> Polygon, gleiche Form).

Aufruf: python tests/test_punkte_p2_1612.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import copy
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import punkt_kern as pk, schneidweg as sw, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


def mit(e, neu):
    out = dict(e)
    for k_, v in neu.items():
        if v is None:
            out.pop(k_, None)
        else:
            out[k_] = v
    return out


# ------------------------------------------------------------------ K1 frei
n_fall = 0
for basis, sehne in ((dict(art=sw.RECHTECK, b=30, h=20, r=4), 0.06), (dict(art=sw.RECHTECK, b=30, h=20), 1e-6),
                     (dict(art=sw.RECHTECK, b=20, h=20, r=10), 0.13), (dict(art=sw.RECHTECK, b=30, h=20, fase=3), 1e-6),
                     (dict(art=sw.LANGLOCH, l=40, b=12), 0.01), (dict(art=sw.LANGLOCH, l=12, b=12), 0.01),
                     (dict(art=sw.BOHRUNG, d=10), 0.01)):
    for extra in ({}, dict(quer=True), dict(drehung=30), dict(quer=True, drehung=110)):
        e = dict(basis, anzahl=2, abstand=50, x=100, seite="vorne", q=3, **extra)
        neu = pk.frei(e)
        assert neu and neu["art"] == sw.POLYGON, (e, neu)
        p = mit(e, neu)
        assert all(p.get(k_) == e.get(k_) for k_ in ("x", "seite", "q", "anzahl", "abstand", "quer", "drehung"))
        l0, h0, _ = sw.kontur(e)
        l1, h1, _ = sw.kontur(p)
        assert abs(h1 - h0) < 1e-6 and -0.03 < l1 - l0 <= 1e-6, (e, l0, l1, h0, h1)
        ab = pk.abweichung(sk.umriss_kontur(e, n=720), sk.umriss_kontur(p))
        assert ab < sehne, (e, ab)
        n_fall += 1
qr = sk.Querschnitt(dict(form="Rundrohr", a=40, wand=2))
assert pk.frei(dict(art=sw.SCHLITZ, l=30, b=8, anzahl=1)) is None
assert pk.frei(dict(art=sw.BOHRUNG, d=10, anzahl=1), qr) is None
assert pk.frei(dict(art=sw.LANGLOCH, l=20, b=6, anzahl=1), qr)
assert pk.frei(dict(art=sw.BOHRUNG, d=10, anzahl=1, neigung_l=20)) is None
assert pk.frei(dict(art=sw.RECHTECK, b=10, h=6, anzahl=1, umriss=[[0, 0], [1, 0], [0, 1]])) is None
ok(f"K1 In freie Kontur umwandeln: gleiche Form und Hüllmaß, Schnittlänge bis 0,03 mm ({n_fall} Fälle); "
   "Schlitz, Rundrohr-Bohrung, schräg, gemessen nicht")

# ------------------------------------------------------------------ K2 Eckpunkte und Ziehen
POLY = "0,0; 40,0; 40,20,0.4142; 10,30"
for extra in ({}, dict(quer=True), dict(drehung=25), dict(quer=True, drehung=200), dict(spiegeln=True, drehung=40)):
    e = dict(art=sw.POLYGON, punkte=POLY, anzahl=1, **extra)
    um = sk.umriss_kontur(e)
    ek = pk.ecken(e)
    assert len(ek) == 4
    for c in ek:
        assert min(math.dist(c, u) for u in um) < 1e-6, (extra, c)
    for i, c in enumerate(ek):
        assert pk.verschoben(e, i, c) == [(round(x, 3), round(y, 3), b) for x, y, b in pk.punkte_von(e)]
son = dict(art=sw.SONDERKONTUR, umriss=[[-10, -5], [10, -5], [12, 6], [-8, 5]], laenge=70, huelle=22, anzahl=1)
assert pk.ecken(son) == [(-10.0, -5.0), (10.0, -5.0), (12.0, 6.0), (-8.0, 5.0)]
assert pk.ecken(dict(son, muendung=True)) == []
n_fall = 0
for prof in (dict(form="Quadratrohr", a=60, b=60, wand=3), dict(form="Rundrohr", a=60, wand=3)):
    qs = sk.Querschnitt(prof)
    for extra in ({}, dict(drehung=30), dict(quer=True)):
        e0 = dict(art=sw.POLYGON, punkte=POLY, anzahl=1, x=200, seite="oben" if qs.flaechen else 0, **extra)

        def am_rohr(e):
            x0, s0 = e["x"], sk.s_lage(qs, e)
            return [(x0 + dx, s0 + dq) for dx, dq in pk.ecken(e)]
        vorher = am_rohr(e0)
        ziel = (pk.ecken(e0)[2][0] + 7.0, pk.ecken(e0)[2][1] - 4.0)      # Punkt 3 nach außen: Hüllrechteck wächst
        neu, t = pk.zug_neu(qs, e0, 2, ziel, 600)
        assert neu and "Punkt 3" in t, t
        e1 = mit(e0, neu)
        nachher = am_rohr(e1)
        for i in (0, 1, 3):
            tol = 0.002
            assert math.dist(vorher[i], nachher[i]) < tol, (prof["form"], extra, i, vorher[i], nachher[i])
        assert math.dist(nachher[2], (vorher[2][0] + 7.0, vorher[2][1] - 4.0)) < 0.002
        n_fall += 1
ok(f"K2 Eckpunkte liegen auf dem Umriss (quer, Drehung, Spiegeln, Sonderkontur); Punkt ziehen lässt die anderen am "
   f"Rohr stehen ({n_fall} Fälle Kasten/Rundrohr)")

# ------------------------------------------------------------------ K3 Einfügen, Löschen, Prüfen, Sonderkontur
e = dict(art=sw.POLYGON, punkte=POLY, anzahl=1)
for i in range(4):
    neu_pk, j = pk.eingefuegt(e, i)
    p = mit(e, pk.aenderung(e, neu_pk)[0][0])
    assert len(pk.punkte_von(p)) == 5 and j == i + 1
    assert pk.abweichung(sk.umriss_kontur(e), sk.umriss_kontur(p)) < 0.03, (i, pk.punkte_von(p))
assert len(pk.geloescht(e, 1)) == 3
res, f = pk.aenderung(e, pk.verschoben(e, 3, (0.0, -60.0)))     # Punkt 4 unter die Unterkante: Kanten kreuzen
assert res is None and "schneiden sich" in f, f
(neu, dx, dq), f = pk.aenderung(dict(son, umriss_innen=[[0, 0]], umriss_step=[[0, 0]]),
                                pk.verschoben(son, 2, (14.0, 6.0)))
assert not f and neu["umriss"][2] == [14.0, 6.0] and neu["umriss_innen"] is None and neu["umriss_step"] is None
z = [tuple(p_) for p_ in neu["umriss"]]
assert abs(neu["laenge"] - round(sum(math.dist(z[i], z[(i + 1) % 4]) for i in range(4)), 2)) < 1e-9
assert dx == dq == 0.0
assert pk.kante_bei(e, pk.ecken(e)[0], 0.5) in (0, 3)
# Codex #927: Rundrohr über die Naht 0°/360° den kurzen Weg vergleichen; Polygon aus Umwandlung behält den Vergleich
qn = sk.Querschnitt(dict(form="Rundrohr", a=60, wand=3))
r1 = dict(art=sw.RECHTECK, anzahl=1, b=20, h=10, x=100, seite="359")
r2 = dict(r1, seite="1")
ab_naht = pk.abweichung_eingaben(qn, r2, r1)
assert ab_naht is not None and ab_naht < 1.1, ab_naht          # 2° am Ø60 = 1,05 mm, nicht fast ein Umfang
assert pk.ursprung_passt(dict(art=sw.POLYGON), dict(art=sw.RECHTECK))
assert not pk.ursprung_passt(dict(art=sw.POLYGON), dict(art=sw.SCHLITZ))
assert not pk.ursprung_passt(dict(art=sw.RECHTECK), dict(art=sw.LANGLOCH))
ok("K3 Einfügen auf Bogen und Gerade ohne Formänderung, Löschen, Kreuzung abgelehnt; Sonderkontur neuer Umriss, "
   "Schnittlänge = Umfang, Ränder der Messung entfallen")

# ------------------------------------------------------------------ Oberfläche
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import editor_griffe  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
k = db.kontext()
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0),
               konturen=[dict(art=sw.POLYGON, anzahl=1, punkte="0,0; 40,0; 40,20; 0,20", x=150, seite="oben"),
                         dict(art=sw.RECHTECK, anzahl=1, b=30, h=16, r=3, x=330, seite="oben", drehung=20)])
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
b.ursprung = copy.deepcopy(d.eingaben())        # wie ein STEP-Import (Original für Abweichung)
b.markieren(0)
b.grab()
ecken2d = [x for x in b._griffe if x[1]["feld"] == "ecke"]
assert len(ecken2d) == 4, [x[1]["feld"] for x in b._griffe]
g2 = ecken2d[2]                                  # Punkt (40, 20)
s = b.massstab()
schritte = ed.verlauf.count()
QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, g2[0].toPoint())
QTest.mouseMove(b, QPointF(g2[0].x() + 5.0 * s, g2[0].y()).toPoint())
warten()
assert "Punkt 3" in b.live and "Abweichung zur STEP max" in b.live, b.live
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, QPointF(g2[0].x() + 5.0 * s, g2[0].y()).toPoint())
warten()
e_neu = d.eingaben()["konturen"][0]
assert pk.punkte_von(e_neu)[2][:2] == (45.0, 20.0), e_neu
assert abs(e_neu["x"] - 152.5) < 0.01, e_neu                    # Mitte wandert mit, Punkte 1, 2, 4 bleiben
assert ed.verlauf.count() == schritte + 1
ed.verlauf.undo()
warten()
assert d.eingaben()["konturen"][0]["punkte"] == "0,0; 40,0; 40,20; 0,20"
ed.verlauf.redo()
warten()
# Rechtsklick auf Punkt 2 löscht ihn
b.markieren(0)
b.grab()
g1 = [x for x in b._griffe if x[1]["feld"] == "ecke"][1]
QTest.mouseClick(b, Qt.RightButton, Qt.NoModifier, g1[0].toPoint())
warten()
assert len(pk.punkte_von(d.eingaben()["konturen"][0])) == 3, d.eingaben()["konturen"][0]
# Doppelklick auf die Mitte einer Kante fügt einen Punkt ein
b.markieren(0)
b.grab()
ek = [x for x in b._griffe if x[1]["feld"] == "ecke"]
mitte = (ek[0][0] + ek[1][0]) / 2
QTest.mouseDClick(b, Qt.LeftButton, Qt.NoModifier, mitte.toPoint())
warten()
assert len(pk.punkte_von(d.eingaben()["konturen"][0])) == 4, d.eingaben()["konturen"][0]
ok("E1 Abwicklung: Punkt ziehen (ein Schritt, Abweichung zur STEP), Rechtsklick löscht, Doppelklick fügt ein")

# ------------------------------------------------------------------ E2 3D
a = d.ansicht3d.ansicht
w = ed.werkzeug
ed.modus_setzen("3D")
warten()
ed.waehlen("kontur:0")
a.grab()
e3 = [x for x in w._griffe if x["art"] == "ecke"]
assert len(e3) == 4, [x["art"] for x in w._griffe]
g3 = e3[0]
assert w.treffer(g3["punkt"]) is g3
vorher = pk.punkte_von(d.eingaben()["konturen"][0])
schritte = ed.verlauf.count()
assert w.druck(g3["punkt"], Qt.LeftButton) and ed._still
w.ziehen(g3["punkt"] + (g3["ex"] * -4.0))                      # Punkt 1 4 mm Richtung Ende A
assert "Punkt 1" in w.live, w.live
w.loslassen()
nachher = pk.punkte_von(d.eingaben()["konturen"][0])
assert abs(nachher[0][0] - (vorher[0][0] - 4.0)) < 0.01 and nachher[1:] == vorher[1:], (vorher, nachher)
assert ed.verlauf.count() == schritte + 1 and not ed._still
# Menü: Punkt löschen, In freie Kontur umwandeln
ed.waehlen("kontur:0")
a.grab()
g3 = [x for x in w._griffe if x["art"] == "ecke"][3]
m = editor_griffe.menue_bauen(ed, "kontur:0", g3["punkt"], d)
texte = [x.text() for x in m.actions()]
assert "Punkt 4 löschen" in texte and "In freie Kontur umwandeln" not in texte, texte
next(x for x in m.actions() if x.text() == "Punkt 4 löschen").trigger()
warten()
assert len(pk.punkte_von(d.eingaben()["konturen"][0])) == 3
rechteck = d.eingaben()["konturen"][1]
m = editor_griffe.menue_bauen(ed, "kontur:1", None, d)
next(x for x in m.actions() if x.text() == "In freie Kontur umwandeln").trigger()
warten()
poly = d.eingaben()["konturen"][1]
assert poly["art"] == sw.POLYGON and poly.get("drehung") == 20 and poly["x"] == 330, poly
assert pk.abweichung(sk.umriss_kontur(rechteck, n=720), sk.umriss_kontur(poly)) < 0.06
assert d.tabelle.cellWidget(1, 0).currentText() == sw.POLYGON and d.tabelle.item(1, 3).text() == ""
ed.waehlen("kontur:1")
a.grab()
assert len([x for x in w._griffe if x["art"] == "ecke"]) == 8
ok("E2 3D: Punkte ziehen (ein Schritt), Menü Punkt löschen und In freie Kontur umwandeln (gleiche Form)")
d.reject()
print("Alles in Ordnung.")
