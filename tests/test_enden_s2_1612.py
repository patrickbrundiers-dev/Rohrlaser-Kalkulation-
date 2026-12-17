"""Stufe 2 Paket S2 Plan „Jede Kontur bearbeitbar“ (Patrick 16.12.2026): Griffe für Gegenrohr/Sattel und
Schrägschnitt zweiachsig.
- K1 Kern (ende_kern): Rund-, Quadrat-, Rechteckrohr × Ausklinkung (sattel), Gegenrohr rund (gerade, schräg mit
  Versatz), Gegenrohr rechteckig, zweiachsig. Jede Art hat Griffe; Griff liegt auf der Schnittkante; Ziehen ohne Weg
  ändert nichts; Ziehen um 3 mm legt die Kante an der Griffstelle 3 mm tiefer (±0,1 mm, Winkel auf 0,1° gerundet);
  Ausklinkung bleibt Ausklinkung beim Ø, wird Gegenrohr bei Winkel/Versatz/Drehung; Drehung nur am Rundrohr.
- K2 Rechnung: Enden ohne Zug bitgleich (Schnittlänge wie vorher), Ausklinkung zu klein (Befund B6) ohne Griff.
- E1 Abwicklung: Gegenrohr-Ø ziehen (ein Rückgängig-Schritt, Maß am Mauszeiger).
- E2 3D: Winkel über Höhe am zweiachsigen Ende ziehen (ein Schritt), Ausklinkung Ø am Rundrohr.

Aufruf: python tests/test_enden_s2_1612.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import ende_kern as ec, schneidweg as sw, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


def qs_von(p):
    return sk.Querschnitt(sw.mit_radius(p, {}))


PROFILE = (dict(form="Rundrohr", a=48.3, wand=2.6), dict(form="Quadratrohr", a=60, b=60, wand=3),
           dict(form="Rechteckrohr", a=80, b=40, wand=3))
ENDEN = (dict(sattel=60), dict(gegen=dict(form="Rundrohr", d=100)), dict(gegen=dict(d=100, winkel=20, versatz=3)),
         dict(gegen=dict(d=80, t=60, r=4, winkel=15)),
         dict(winkel=20.0, achse=sw.ACHSE_ZWEI, winkel_h=10.0, winkel_b=15.0))

# ------------------------------------------------------------------ K1 Kern
n = 0
for prof in PROFILE:
    qs = qs_von(prof)
    for e in ENDEN:
        if "sattel" in e and not qs.r:
            assert ec.art(e) == "gegen" and ec.griffe(qs, e) == [], e     # Ausklinkung nur am Rundrohr
            continue
        e = dict(e, winkel=round(sw.gesamtwinkel(e["winkel_h"], e["winkel_b"]), 2)) if "winkel_h" in e else e
        gs = ec.griffe(qs, e)
        felder = {g["feld"] for g in gs}
        if "winkel_h" in e:
            assert ec.art(e) == "zwei" and felder == {"winkel_h", "winkel_b"}, (prof, felder)
        else:
            soll = {"gegen_winkel", "gegen_versatz"} | ({"gegen_drehung"} if qs.r else set()) | \
                ({"gegen_d"} if not (e.get("gegen") or {}).get("t") else set())
            assert ec.art(e) == "gegen" and felder == soll, (prof, e, felder)
        for g in gs:
            assert abs(g["d"] - ec._d_an(qs, e, g["s"])) < 1e-9 or g["richtung"] == "s", g
            neu, _ = ec.zug(qs, e, g, g["s"], g["d"], an=False)
            e0 = dict(e, **neu)
            assert abs(ec._wert(e0, g["feld"]) - g["wert"]) < 0.15, (prof, e, g["feld"], neu)
            if g["richtung"] == "d":
                neu, txt = ec.zug(qs, e, g, g["s"], g["d"] + 3.0, an=False)
                e2 = dict(e, **neu)
                tol = 0.1 if g["feld"] == "gegen_d" else 0.2
                assert abs(ec._d_an(qs, e2, g["s"]) - g["d"] - 3.0) < tol, (prof, e, g["feld"], neu)
                assert g["name"] in txt
            else:
                neu, txt = ec.zug(qs, e, g, g["s"] + 4.0, g["d"])
                assert ec._wert(dict(e, **neu), g["feld"]) != g["wert"], (g["feld"], neu)
            if "sattel" in e:
                assert ("sattel" in neu and "gegen" not in neu) == (g["feld"] == "gegen_d"), (g["feld"], neu)
            n += 1
ok(f"K1 Kern: {n} Griffe an Rund-, Quadrat-, Rechteckrohr (Ausklinkung, Gegenrohr rund/schräg/rechteckig, "
   "zweiachsig) auf der Kante, Zug 0 ändert nichts, 3 mm tiefer genau")

# ------------------------------------------------------------------ K2 Rechnung
qs = qs_von(PROFILE[0])
assert ec.griffe(qs, dict(sattel=40)) == []          # kleiner als das Rohr: gerade (B6), kein Griff
for prof in PROFILE:
    for e in ENDEN[1:]:
        e = dict(e, winkel=round(sw.gesamtwinkel(e["winkel_h"], e["winkel_b"]), 2)) if "winkel_h" in e else e
        kipp = (e.get("winkel_h"), e.get("winkel_b")) if "winkel_h" in e else None
        vorher = sw.ende(prof, e.get("winkel"), e.get("achse") or sw.ACHSEN[0], None, kipp, e.get("gegen"))
        ec.griffe(qs_von(prof), e)
        nachher = sw.ende(prof, e.get("winkel"), e.get("achse") or sw.ACHSEN[0], None, kipp, e.get("gegen"))
        assert vorher == nachher, (prof, e)
# Drehung folgt der Maus: tiefste Stelle wandert mit dem Zug am Umfang (Codex #946)
qs = qs_von(PROFILE[0])
e = dict(gegen=dict(d=100))
g = next(x for x in ec.griffe(qs, e) if x["feld"] == "gegen_drehung")
neu, _ = ec.zug(qs, e, g, g["s"] + 4.0, 0.0, an=False)
e2 = dict(e, **neu)
s_tief = max((ec._d_an(qs, e2, g["s"] + i * 0.05), g["s"] + i * 0.05) for i in range(-200, 201))[1]
assert abs(s_tief - (g["s"] + 4.0)) < 0.3, (s_tief, g["s"], neu)
ok("K2 Rechnung: Enden ohne Zug bitgleich, Ausklinkung kleiner als das Rohr ohne Griff (B6)")

# ------------------------------------------------------------------ Oberfläche
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
kx = db.kontext()


def warten(d=None):
    for _ in range(5):
        app.processEvents()
    QTest.qWait(200)                    # Rückgängig-Schritt kommt nach kurzer Ruhe (teile_editor.zeitgeber)
    for _ in range(60):
        r_ = getattr(d, "editor", None)
        if r_ is None or not r_.zeitgeber.isActive():
            break
        QTest.qWait(50)


def dialog(profil_id, a, b):
    technik = dict(quelle=sw.QUELLE, a=a, b=b, konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=250, seite="oben")])
    p = dict(profil_id=profil_id, werkstoff_id="S235-10219", laenge=500, stueck=10, technik=json.dumps(technik))
    d = SchneidwegDialog(None, p, kx.profile[profil_id], dict(maschine="T11", stange=6000), kx, db.tabellen(), db)
    d.resize(1600, 1000)
    d.show()
    warten(d)
    return d


GEGEN = dict(form="Rundrohr", d=100.0)
d = dialog("QR 40x40x3", dict(winkel=0, gegen=dict(GEGEN)),
           dict(winkel=0, achse=sw.ACHSE_ZWEI, winkel_h=10, winkel_b=15))
ed = d.editor
assert d.eingaben()["a"]["gegen"]["d"] == 100, d.eingaben()["a"]
assert d.eingaben()["b"]["achse"] == sw.ACHSE_ZWEI, d.eingaben()["b"]
ed.abwicklung_knopf.click()
warten(d)
f = ed.abwicklung_fenster
f.resize(1400, 700)
b = f.bild
b.zeigen(d.eingaben())
b.grab()
ga = [x for x in b._end_griffe if x[1] == "a"]
gb = [x for x in b._end_griffe if x[1] == "b"]
assert {x[2]["feld"] for x in ga} == {"gegen_winkel", "gegen_d", "gegen_versatz"}, [x[2]["feld"] for x in ga]
assert {x[2]["feld"] for x in gb} == {"winkel_h", "winkel_b"}, [x[2]["feld"] for x in gb]
gd = next(x for x in ga if x[2]["feld"] == "gegen_d")
assert b.ende_griff_bei(gd[0])[2]["feld"] == "gegen_d"
s = b.massstab()
schritte = ed.verlauf.count()
QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, gd[0].toPoint())
ziel = QPointF(gd[0].x() + 3.0 * s, gd[0].y())
QTest.mouseMove(b, ziel.toPoint())
warten(d)
assert "Gegenrohr Ø" in b.live, b.live
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, ziel.toPoint())
warten(d)
d_neu = d.eingaben()["a"]["gegen"]["d"]
assert d_neu < 100 and d.eingaben()["a"]["gegen"].get("form") == "Rundrohr", d.eingaben()["a"]
assert ed.verlauf.count() == schritte + 1, (ed.verlauf.count(), schritte)
ed.verlauf.undo()
warten(d)
assert d.eingaben()["a"]["gegen"]["d"] == 100, d.eingaben()["a"]
ed.verlauf.redo()
warten(d)
ok(f"E1 Abwicklung: Griffe Gegenrohr und zweiachsig, Gegenrohr-Ø 100 -> {d_neu} (ein Rückgängig-Schritt)")

# ------------------------------------------------------------------ E2 3D
a = d.ansicht3d.ansicht
w = ed.werkzeug
ed.modus_setzen("3D")
warten(d)
ed.waehlen("ende:b")
a.grab()
g3 = [x for x in w._griffe if x["art"] == "ende_k" and x["seite"] == "b"]
assert {x["griff"]["feld"] for x in g3} == {"winkel_h", "winkel_b"}, [x["griff"]["feld"] for x in g3]
gh = next(x for x in g3 if x["griff"]["feld"] == "winkel_h")
assert w.treffer(gh["punkt"]) is gh
schritte = ed.verlauf.count()
assert w.druck(gh["punkt"], Qt.LeftButton)
w.ziehen(gh["punkt"] + gh["ed"] * 4.0)
assert "Schräg über Höhe" in w.live, w.live
w.loslassen()
warten(d)
e_b = d.eingaben()["b"]
assert e_b["achse"] == sw.ACHSE_ZWEI and e_b["winkel_h"] != 10 and e_b["winkel_b"] == 15, e_b
assert ed.verlauf.count() == schritte + 1, (ed.verlauf.count(), schritte)
d.reject()

d = dialog("RR 42,4x2,0", dict(winkel=0, sattel=60), dict(winkel=0))
ed = d.editor
a = d.ansicht3d.ansicht
w = ed.werkzeug
ed.modus_setzen("3D")
warten(d)
ed.waehlen("ende:a")
a.grab()
g3 = [x for x in w._griffe if x["art"] == "ende_k" and x["seite"] == "a"]
assert {x["griff"]["feld"] for x in g3} == {"gegen_winkel", "gegen_d", "gegen_versatz", "gegen_drehung"}, g3
gd = next(x for x in g3 if x["griff"]["feld"] == "gegen_d")
assert w.druck(gd["punkt"], Qt.LeftButton)
w.ziehen(gd["punkt"] + gd["ed"] * 3.0)
w.loslassen()
warten(d)
e_a = d.eingaben()["a"]
assert e_a.get("sattel") and e_a["sattel"] != 60 and not e_a.get("gegen"), e_a
ok(f"E2 3D: Winkel über Höhe {e_b['winkel_h']}° (ein Schritt), Ausklinkung Ø 60 -> {e_a['sattel']} bleibt Ausklinkung")
d.reject()
print("Alles in Ordnung.")
from testende import beenden  # noqa: E402
beenden()
