"""Stufe 2, Paket S4 Teil 2 (Plan „Jede Kontur bearbeitbar“, Patrick 16.12.2026): Mehrfachauswahl und Messen.

- M1 bezug_kern: Gruppe mitziehen (längs, am Umfang über die Naht), längs/am Umfang ausrichten, gleichmäßig
  verteilen; Blech ebenso (waagerecht/senkrecht); Messtext.
- M2 Abwicklung Rohr: Umschalt+Klick wählt mehrere, Ziehen einer Kontur nimmt die anderen mit (ein Signal je
  Kontur beim Loslassen), Rechtsklick-Menü richtet aus und verteilt; Klick ohne Umschalt hebt die Auswahl auf.
- M3 Messen in der Abwicklung: zwei Klicks, fängt auf Konturmitten, Text längs/am Umfang/direkt.
- M4 Blech-Editor: Umschalt+Klick, Ausrichten und Verteilen in einem Rückgängig-Schritt.

Aufruf: python tests/test_mehrfach_s4b_2412.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import bezug_kern as bk, schneidweg as sw, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


# ------------------------------------------------------------------ M1 Kern
RE = dict(form="Rechteckrohr", a=60, b=40, wand=3)
qs = sk.Querschnitt(RE)
L = 300
k = [dict(art=sw.BOHRUNG, anzahl=1, d=8, x=50, seite="oben"),
     dict(art=sw.BOHRUNG, anzahl=1, d=8, x=90, seite="oben", q=10),
     dict(art=sw.BOHRUNG, anzahl=1, d=8, x=200, seite="vorne")]
e = dict(konturen=k)
g = bk.gruppe_rohr(qs, e, [1, 2], 10, 0, L)
assert g == {1: {"x": 100.0}, 2: {"x": 210.0}}, g
g = bk.gruppe_rohr(qs, e, [1], 0, 5, L)
assert g[1]["q"] == 15 and g[1]["seite"] is None, g                 # oben bleibt erste Seite (None)
s_naht = bk.gruppe_rohr(qs, dict(konturen=[dict(k[0], q=-25)]), [0], 0, -10, L)[0]
assert s_naht["seite"] is not None and abs(sk.s_lage(qs, dict(k[0], **s_naht)) - (qs.umfang - 5)) < 0.01, s_naht
lagen = sk.lagen(k, L, qs)
assert bk.ausrichten_rohr(qs, lagen, [0, 1, 2], 0, "x") == {1: {"x": 50.0}, 2: {"x": 50.0}}
assert bk.ausrichten_rohr(qs, lagen, [0, 2], 0, "s") == {2: {"seite": "oben", "q": None}}
assert bk.verteilen_rohr(lagen, [0, 1, 2]) == {1: {"x": 125.0}}
assert bk.verteilen_rohr(lagen, [0, 1]) == {}
from rohrlaser import blech  # noqa: E402

eb = dict(dicke=2, laenge=200, breite=100,
          konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=8, x=20, y=30), dict(art=sw.BOHRUNG, anzahl=1, d=8, x=70, y=50),
                    dict(art=sw.BOHRUNG, anzahl=1, d=8, x=180, y=60)])
zs = blech.zuschnitt(eb)
assert bk.gruppe_blech(eb, zs, [1, 2], 5, -5) == {1: {"x": 75.0, "y": 45.0}, 2: {"x": 185.0, "y": 55.0}}
assert bk.ausrichten_blech(eb, zs, [0, 1, 2], 0, "y") == {1: {"x": 70.0, "y": 30.0}, 2: {"x": 180.0, "y": 30.0}}
assert bk.verteilen_blech(eb, zs, [0, 1, 2], "x") == {1: {"x": 100.0, "y": 50.0}}
assert bk.messen_text(30, -40) == "längs 30 mm · am Umfang 40 mm · direkt 50 mm"
ok("M1 Kern: Gruppe längs/Umfang (über die Naht), ausrichten, verteilen; Blech; Messtext")

# ------------------------------------------------------------------ M2/M3 Abwicklung Rohr
from rohrlaser import skizze_widget  # noqa: E402

b = skizze_widget.Skizze(dict(profil_id=None, **RE), L)
b.modus = skizze_widget.ABWICKLUNG
b.zeigen(dict(konturen=[dict(z) for z in k], a=dict(winkel=0), b=dict(winkel=0)))
b.resize(1200, 500)
b.show()
b.grab()


def mitte(zeile):
    return next(p_ for p_, d_, _ in b.treffer if d_["zeile"] == zeile).boundingRect().center()


gemeldet = []
b.verschoben.connect(lambda z, neu: gemeldet.append((z, dict(neu))))
QTest.mouseClick(b, Qt.LeftButton, Qt.NoModifier, mitte(0).toPoint())
QTest.mouseClick(b, Qt.LeftButton, Qt.ShiftModifier, mitte(1).toPoint())
QTest.mouseClick(b, Qt.LeftButton, Qt.ShiftModifier, mitte(2).toPoint())
assert b.mehrfach == [0, 1, 2] and b.markiert == 0, (b.mehrfach, b.markiert)
assert not b.grab().isNull()
m = b.massstab()
p0 = mitte(1)
QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, p0.toPoint())
QTest.mouseMove(b, QPointF(p0.x() + 10 * m, p0.y()).toPoint())
QTest.mouseMove(b, QPointF(p0.x() + 20.3 * m, p0.y()).toPoint())
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, QPointF(p0.x() + 20.3 * m, p0.y()).toPoint())
z = dict(gemeldet)
assert set(z) == {0, 1, 2}, gemeldet
dx = z[1]["x"] - 90
assert 19.5 < dx < 21 and abs(z[0]["x"] - (50 + dx)) < 1e-6 and abs(z[2]["x"] - (200 + dx)) < 1e-6, gemeldet
for r, n in z.items():
    b.eingaben["konturen"][r].update(n)
gemeldet.clear()
menue = b.gruppe_menue(b.mapToGlobal(mitte(0).toPoint()))
texte = [a.text() for a in menue.actions() if a.text()]
assert texte[0].startswith("Längs ausrichten") and "Längs gleichmäßig verteilen" in texte, texte
menue.close()
assert b.gruppe_ausrichten("x") and {r for r, _ in gemeldet} == {1, 2}
gemeldet.clear()
b.eingaben["konturen"][1]["x"], b.eingaben["konturen"][2]["x"] = 90.0, 250.0
b.eingaben["konturen"][0]["x"] = 50.0
neu = b.gruppe_verteilen()
assert neu == {1: {"x": 150.0}}, neu
QTest.mouseClick(b, Qt.LeftButton, Qt.NoModifier, mitte(2).toPoint())
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, mitte(2).toPoint())
assert b.mehrfach == [], b.mehrfach
ok(f"M2 Abwicklung Rohr: drei gewählt, gemeinsam {dx:.1f} mm gezogen, ausrichten und verteilen im Menü")

b.markieren(None)
b.messen_setzen(True)
b.grab()
QTest.mouseClick(b, Qt.LeftButton, Qt.NoModifier, (mitte(0) + QPointF(2, 1)).toPoint())
QTest.mouseClick(b, Qt.LeftButton, Qt.NoModifier, (mitte(1) + QPointF(-2, 2)).toPoint())
assert len(b._mess) == 2, b._mess
dxm = b._mess[1][0] - b._mess[0][0]
assert abs(dxm - (b.eingaben["konturen"][1]["x"] - b.eingaben["konturen"][0]["x"])) < 0.6, (b._mess, dxm)
mtext = b.mess_text()
assert mtext.startswith("längs ") and "direkt" in mtext, mtext
assert not b.grab().isNull()
b.messen_setzen(False)
assert b._mess == [] and not b.messen
ok(f"M3 Messen: zwei Klicks auf Konturmitten (gefangen): {mtext}")

# ------------------------------------------------------------------ M4 Blech
from rohrlaser.blech_dialog import BlechDialog  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
d = BlechDialog(None, db, eb)
ed = d.editor
d.resize(1366, 728)
d.show()


def warten(ed_):
    for _ in range(8):
        app.processEvents()
    for _ in range(100):
        if not ed_.zeitgeber.isActive():
            break
        QTest.qWait(20)
    app.processEvents()


warten(ed)
ed.abwicklung_knopf.click()
warten(ed)
fb = ed.abwicklung_fenster
fb.resize(1000, 560)
warten(ed)
bs = fb.bild
bs.markieren("teil")
bs.grab()
for i, (x, y) in enumerate(((20, 30), (70, 50), (180, 60))):
    QTest.mouseClick(bs, Qt.LeftButton, Qt.ShiftModifier if i else Qt.NoModifier, bs.px(x, y).toPoint())
    warten(ed)
assert bs.mehrfach == [0, 1, 2], bs.mehrfach
m2 = bs.menue(bs.px(70, 50).toPoint())
assert "Waagerecht ausrichten (Höhe wie Kontur 1)" in [a.text() for a in m2.actions()]
schritte = ed.verlauf.count()
bs.gruppe_ausrichten("y")
warten(ed)
assert [z_["y"] for z_ in d.eingaben()["konturen"]] == [30, 30, 30], d.eingaben()["konturen"]
assert ed.verlauf.count() == schritte + 1
bs.gruppe_verteilen("x")
warten(ed)
assert d.eingaben()["konturen"][1]["x"] == 100, d.eingaben()["konturen"]
ok("M4 Blech: drei gewählt, waagerecht ausrichten (y 30) und verteilen (x 100), je ein Rückgängig-Schritt")
d.reject()
print("Alle Prüfungen bestanden.")
from testende import beenden  # noqa: E402
beenden()
