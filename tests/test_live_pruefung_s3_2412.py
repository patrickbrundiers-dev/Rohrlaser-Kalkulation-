"""Stufe 2, Paket S3 (Plan „Jede Kontur bearbeitbar“, Patrick 16.12.2026): Live-Prüfung beim Ziehen.

- L1 Kern live_pruefung.Rohr: Steg zwischen zwei Bohrungen unter 1,5 × Wand -> „Steg 2,0 mm < 4,5 mm“, Abstand zu
  Ende A, Überlappung; fangen() schiebt die Kontur genau auf den Mindestabstand (E4), danach keine Verletzung.
- L2 Kern live_pruefung.Blech: Steg und Abstand zur Blechkante (Grenze × Blechdicke), fangen wie am Rohr.
- L3 Abwicklung Rohr (Skizze): Kontur zum Nachbarn ziehen -> sie fängt am Mindestabstand, Text am Mauszeiger rot;
  mit Alt bleibt sie unter der Grenze und die Warnung steht; Loslassen räumt auf (ein Rückgängig-Schritt bleibt).
- L4 Abwicklung Blech (BlechSkizze): dasselbe am Blech.
- L5 Rohr-Editor 3D: Verschiebepfeil längs fängt ebenso, Text mit Regel am Mauszeiger.
- L6 Tempo: 200 Konturen, eine Mausbewegung (fangen + prüfen) unter 10 ms.

Aufruf: python tests/test_live_pruefung_s3_2412.py
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import dfm, live_pruefung as lp, schneidweg as sw, skizze as sk  # noqa: E402

R = dfm.regeln()            # Werkseinstellung ohne Datenbank: Steg 1,5 × Wand, Rand 1,0 × Wand


def ok(t):
    print("OK    ", t)


# ------------------------------------------------------------------ L1 Kern Rohr
RE = dict(form="Rechteckrohr", a=60, b=40, wand=3)
qs = sk.Querschnitt(RE)
b1 = dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, seite="oben")
b2 = dict(art=sw.BOHRUNG, anzahl=1, d=10, x=112, seite="oben")
e = dict(konturen=[b1, b2], a=dict(winkel=0), b=dict(winkel=0))
pr = lp.Rohr(qs, e, 300, 3, 1, R)
v = pr.pruefen(b2)
assert v and v[0]["regel"] == dfm.STEG and v[0]["text"] == "Steg 2,0 mm < 4,5 mm", v
assert abs(v[0]["ist"] - 2.0) < 0.01 and v[0]["soll"] == 4.5 and v[0].get("linie"), v[0]
f = pr.fangen(b2, ("x", "s"))
assert 114.5 <= f["x"] <= 114.7 and not pr.pruefen(f), (f, pr.pruefen(f))
assert f["seite"] == "oben" and b2["x"] == 112              # nur Kopie geändert, nichts sonst
links = dict(b2, x=89)                                       # von der anderen Seite: nach links fangen
fl = pr.fangen(links, ("x",))
assert 85.3 <= fl["x"] <= 85.5 and not pr.pruefen(fl), fl
ueber = dict(b2, x=103)
vu = pr.pruefen(ueber)
assert vu and vu[0]["text"] == "Kontur überlappt", vu
rand = dict(art=sw.RECHTECK, anzahl=1, b=8, h=8, x=4, seite="oben")
pr_r = lp.Rohr(qs, dict(konturen=[rand], a=dict(winkel=0), b=dict(winkel=0)), 300, 3, 0, R)
vr = pr_r.pruefen(rand)
assert vr and vr[0]["regel"] == dfm.RAND and "Ende A" in vr[0]["text"] and "< 3,0 mm" in vr[0]["text"], vr
fr = pr_r.fangen(rand, ("x", "s"))
assert 6.9 <= fr["x"] <= 7.2 and not pr_r.pruefen(fr), fr
assert lp.kurztext(v) == "Steg 2,0 mm < 4,5 mm" and lp.kurztext(v + vr) == "Steg 2,0 mm < 4,5 mm (+1)"
assert lp.kurztext([]) == ""
ok("L1 Kern Rohr: Steg 2,0 < 4,5 mm, Ende A, Überlappung; fangen auf Mindestabstand (114,6 / 85,4 / 7,1)")

# ------------------------------------------------------------------ L2 Kern Blech
eb = dict(dicke=2, laenge=200, breite=100,
          konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=60, y=50), dict(art=sw.BOHRUNG, anzahl=1, d=10, x=72, y=50)])
from rohrlaser import blech  # noqa: E402

zs = blech.zuschnitt(eb)
pb = lp.Blech(eb, zs, 1, R)
vb = pb.pruefen(eb["konturen"][1])
assert vb and vb[0]["text"] == "Steg 2,0 mm < 3,0 mm", vb
fb = pb.fangen(eb["konturen"][1], ("x", "s"))
assert 72.9 <= fb["x"] <= 73.2 and not pb.pruefen(fb), fb
kante = dict(art=sw.BOHRUNG, anzahl=1, d=10, x=60, y=6)
pk = lp.Blech(dict(eb, konturen=[kante]), zs, 0, R)
vk = pk.pruefen(kante)
assert vk and "Blechkante" in vk[0]["text"] and "1,0 mm < 2,0 mm" in vk[0]["text"], vk
fk = pk.fangen(kante, ("x", "s"))
assert 6.9 <= fk["y"] <= 7.2 and not pk.pruefen(fk), fk
ok("L2 Kern Blech: Steg 2,0 < 3,0 mm, Blechkante 1,0 < 2,0 mm, fangen")

# ------------------------------------------------------------------ L3 Abwicklung Rohr
from rohrlaser import skizze_widget  # noqa: E402

b = skizze_widget.Skizze(dict(profil_id=None, **RE), 300)
b.modus = skizze_widget.ABWICKLUNG
b.zeigen(dict(konturen=[dict(b1), dict(b2, x=130)], a=dict(winkel=0), b=dict(winkel=0)))
b.resize(1200, 500)
b.show()
b.grab()
m = b.massstab()
poly = next(p_ for p_, d_, _ in b.treffer if d_["zeile"] == 1)
p0 = poly.boundingRect().center()
ziel = QPointF(p0.x() - 18 * m, p0.y())                    # x 130 -> 112 = 2 mm Steg
QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, p0.toPoint())
QTest.mouseMove(b, QPointF(p0.x() - 9 * m, p0.y()).toPoint())
QTest.mouseMove(b, ziel.toPoint())
xk = b.eingaben["konturen"][1]["x"]
assert 114.4 <= xk <= 114.8, xk                             # gefangen am Mindestabstand
assert not b.verletzt and b.live == "", (b.verletzt, b.live)


class _Alt:                         # Mausbewegung mit gedrückter Alt-Taste (QTest.mouseMove kennt keine Tasten)
    def __init__(self, pos):
        self._p = pos

    def position(self):
        return self._p

    def modifiers(self):
        return Qt.AltModifier

    def buttons(self):
        return Qt.LeftButton


b.mouseMoveEvent(_Alt(QPointF(ziel.x() + 0.5, ziel.y())))
xa = b.eingaben["konturen"][1]["x"]
assert xa < 113, xa                                         # Alt: frei, unter der Grenze
assert b.verletzt and b.live.startswith("Steg ") and "< 4,5 mm" in b.live, (b.verletzt, b.live)
warnung = b.live
img = b.grab().toImage()                                    # rote Umrandung + Maß im Bild (zeichnet ohne Fehler)
assert not img.isNull()
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, ziel.toPoint())
assert b.verletzt == [] and b.live == "" and b._live_pr is None
ok(f"L3 Abwicklung Rohr: fängt bei x {xk} (Steg 4,5 mm), mit Alt x {xa} und rote Warnung „{warnung}“")

# ------------------------------------------------------------------ L4/L5 Editoren mit Datenbank
from rohrlaser.blech_dialog import BlechDialog  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
start = dict(dicke=2, laenge=200, breite=100,
             konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=60, y=50),
                       dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, y=50)])
d = BlechDialog(None, db, start)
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
bs = d.skizze
bs.markieren("teil")                       # nichts gewählt: Klick auf die Kontur verschiebt sie
bs.grab()
q1 = bs.px(100, 50)
px_mm = bs.px(1, 0).x() - bs.px(0, 0).x()
schritte = ed.verlauf.count()
ziel = QPointF(q1.x() - 28 * px_mm, q1.y())                # x 100 -> 72: Steg 2 mm
QTest.mousePress(bs, Qt.LeftButton, Qt.NoModifier, q1.toPoint())
QTest.mouseMove(bs, QPointF(q1.x() - 14 * px_mm, q1.y()).toPoint())
QTest.mouseMove(bs, ziel.toPoint())
xb = bs.eingaben["konturen"][1]["x"]
assert 72.9 <= xb <= 73.2 and not bs.verletzt, (xb, bs.verletzt)
QTest.mouseRelease(bs, Qt.LeftButton, Qt.NoModifier, ziel.toPoint())
warten(ed)
assert 72.9 <= d.eingaben()["konturen"][1]["x"] <= 73.2, d.eingaben()["konturen"][1]
assert ed.verlauf.count() == schritte + 1 and bs.verletzt == []
ok(f"L4 Abwicklung Blech: fängt bei x {xb} (Steg 3,0 mm), ein Rückgängig-Schritt")
d.reject()

from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

kx = db.kontext()
pid = next(k_ for k_, p_ in kx.profile.items() if p_.get("form") == "Rechteckrohr" and p_.get("wand") == 3
           and (p_.get("a") or 0) >= 50)
w_ = float(kx.profile[pid]["wand"])
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0),
               konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, seite="oben"),
                         dict(art=sw.BOHRUNG, anzahl=1, d=10, x=140, seite="oben")])
p = dict(profil_id=pid, werkstoff_id="S235-10219", laenge=300, stueck=1, technik=json.dumps(technik))
d = SchneidwegDialog(None, p, kx.profile[pid], dict(maschine="T11", stange=6000), kx, db.tabellen(), db)
ed = d.editor
d.resize(1600, 1000)
d.show()
warten(ed)
ed.modus_setzen("3D")
warten(ed)
a = d.ansicht3d.ansicht
w = ed.werkzeug
ed.waehlen("kontur:1")
a.grab()
gl = next(x for x in w._griffe if x["art"] == "laengs" and x.get("zeile") == 1)
start_ = gl["a"] * 0.85 + gl["b"] * 0.15               # am Pfeil, nicht an der Mitte (dort liegt quer)
richt = gl["richtung"]
assert w.druck(start_, Qt.LeftButton)
grenze = 100 + 10 + 1.5 * w_
stelle = None
for px_ in range(2, 400, 2):                                # mit Alt frei zum Nachbarn, bis der Steg zu schmal ist
    w.ziehen(start_ - richt * px_, Qt.AltModifier)
    if any(v_["regel"] == dfm.STEG for v_ in w.verletzt):
        stelle = start_ - richt * px_
        break
warnung = lp.kurztext(w.verletzt)
assert stelle is not None and warnung.startswith("Steg ") and "< 4,5 mm" in warnung, (w.live, w.verletzt)
assert "Steg" not in w.live                                 # am Mauszeiger nur das Maß, die Regel steht an der Kontur
assert not d.ansicht3d.grab().isNull()                      # rote Umrandung und Maß im 3D zeichnen ohne Fehler
w.ziehen(stelle)                                            # dieselbe Stelle ohne Alt: fängt am Mindestabstand
assert w.verletzt == [], w.verletzt
w.loslassen()
warten(ed)
xs_ende = d.eingaben()["konturen"][1]["x"]
assert grenze - 0.05 <= xs_ende <= grenze + max(w.raster, 1.0), (xs_ende, grenze)   # Raster oder Mindestabstand
assert w.verletzt == []
ok(f"L5 Rohr-Editor 3D: längs bleibt über dem Mindestabstand (x {xs_ende}), mit Alt Warnung „{warnung}“")
d.reject()

# ------------------------------------------------------------------ L6 Tempo
viele = []
for i in range(200):
    viele.append(dict(art=sw.BOHRUNG if i % 2 else sw.RECHTECK, anzahl=1, d=6, b=8, h=6,
                      x=20 + (i // 4) * 25, seite=("oben", "unten", "vorne", "hinten")[i % 4]))
ev = dict(konturen=viele, a=dict(winkel=0), b=dict(winkel=0))
L = 20 + 50 * 25 + 20
t0 = time.perf_counter()
prv = lp.Rohr(qs, ev, L, 3, 101, R)
t_start = time.perf_counter() - t0
k = dict(viele[101])
zeiten = []
for j in range(60):
    k["x"] = viele[101]["x"] + (j % 20) * 0.7
    t0 = time.perf_counter()
    f = prv.fangen(k, ("x", "s"))
    prv.pruefen(f)
    zeiten.append(time.perf_counter() - t0)
zeiten.sort()
med = zeiten[len(zeiten) // 2] * 1000
assert med < 10, med
ok(f"L6 Tempo 200 Konturen: Start {t_start * 1000:.1f} ms, je Mausbewegung {med:.2f} ms (Ziel < 10 ms)")
print("Alle Prüfungen bestanden.")
from testende import beenden  # noqa: E402
beenden()
