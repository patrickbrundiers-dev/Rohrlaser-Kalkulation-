"""Stufe 2, Paket S4 Teil 1 (Plan „Jede Kontur bearbeitbar“, Patrick 16.12.2026): Bezugsmaße und Fangpunkte.

- B1 bezug_kern Rohr: Maßkette ab Ende A, bis Ende B, zur Teilmitte, zur Nachbarkontur, quer ab den Kanten der
  Fläche; setzen_rohr rückt die Kontur so, dass das Maß stimmt (längs und quer).
- B2 bezug_kern Blech: Ränder links/rechts/unten/oben, Nachbar; setzen_blech.
- B3 fangen: Teilmitte, Lage anderer Konturen, Mitte der Fläche (Toleranz), sonst unverändert.
- B4 Abwicklung Rohr: gewählte Kontur zeigt die Kette (Felder), Doppelklick-Wert setzt die Lage (Signal
  verschoben); Verschieben fängt auf der Teilmitte (Hilfslinie), mit Alt nicht.
- B5 Abwicklung Blech: Kette am Zuschnitt, Maß setzen in einem Rückgängig-Schritt.
- B6 Rohr-Editor 3D: Maß „zur Teilmitte“ neben A/B/Nachbar, setzen verschiebt.

Aufruf: python tests/test_bezug_s4_2412.py
"""
import json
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


# ------------------------------------------------------------------ B1 Rohr
RE = dict(form="Rechteckrohr", a=60, b=40, wand=3)
qs = sk.Querschnitt(RE)
L = 300
k = [dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, seite="oben", q=5),
     dict(art=sw.RECHTECK, anzahl=1, b=20, h=10, x=180, seite="oben"),
     dict(art=sw.BOHRUNG, anzahl=1, d=8, x=120, seite="vorne")]
lagen = sk.lagen(k, L, qs)
kette = {m["art"]: m for m in bk.kette_rohr(qs, lagen, 0, L)}
assert set(kette) == {"a", "b", "mitte", "nachbar", "kante_1", "kante_2"}, set(kette)
assert kette["a"]["wert"] == 100 and kette["b"]["wert"] == 200 and kette["mitte"]["wert"] == 50
assert kette["nachbar"]["wert"] == 80 and kette["nachbar"]["zeile_bezug"] == 1        # vorne zählt nicht
br = qs.flaeche("oben").breite
assert abs(kette["kante_1"]["wert"] - (br / 2 + 5)) < 1e-9 and abs(kette["kante_2"]["wert"] - (br / 2 - 5)) < 1e-9
d0 = lagen[0]
assert bk.setzen_rohr(qs, k[0], d0, kette["a"], 90, L) == {"x": 90.0}
assert bk.setzen_rohr(qs, k[0], d0, kette["b"], 150, L) == {"x": 150.0}
assert bk.setzen_rohr(qs, k[0], d0, kette["mitte"], 20, L) == {"x": 130.0}
assert bk.setzen_rohr(qs, k[0], d0, kette["nachbar"], 30, L) == {"x": 150.0}
neu_q = bk.setzen_rohr(qs, k[0], d0, kette["kante_1"], 10, L)
assert abs(neu_q["q"] - (10 - br / 2)) < 1e-9, neu_q
assert sk.s_lage(qs, dict(k[0], **neu_q)) - kette["kante_1"]["bezug"] == 10
assert bk.setzen_rohr(qs, k[0], d0, kette["kante_2"], br / 2, L)["q"] is None              # Mitte der Fläche
mitte = {m["art"] for m in bk.kette_rohr(qs, sk.lagen([dict(k[0], x=150)], L, qs), 0, L)}
assert "mitte" not in mitte and "nachbar" not in mitte
rr = sk.Querschnitt(dict(form="Rundrohr", a=60.3, wand=3))
assert {m["achse"] for m in bk.kette_rohr(rr, sk.lagen([dict(k[0], seite=None, q=None)], L, rr), 0, L)} == {"x"}
ok("B1 Rohr: Kette A 100 / B 200 / Mitte 50 / Nachbar 80 / Kanten quer; setzen längs und quer")

# ------------------------------------------------------------------ B2 Blech
from rohrlaser import blech  # noqa: E402

eb = dict(dicke=2, laenge=200, breite=100,
          konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=60, y=40), dict(art=sw.BOHRUNG, anzahl=1, d=10, x=110, y=45)])
zs = blech.zuschnitt(eb)
kb = {m["art"]: m for m in bk.kette_blech(eb, zs, 0)}
assert (kb["links"]["wert"], kb["rechts"]["wert"], kb["unten"]["wert"], kb["oben"]["wert"]) == (60, 140, 40, 60), kb
assert kb["nachbar"]["achse"] == "x" and kb["nachbar"]["wert"] == 50
assert bk.setzen_blech(eb, zs, 0, kb["rechts"], 100) == {"x": 100.0, "y": 40.0}
assert bk.setzen_blech(eb, zs, 0, kb["oben"], 20) == {"x": 60.0, "y": 80.0}
assert bk.setzen_blech(eb, zs, 0, kb["nachbar"], 30) == {"x": 80.0, "y": 40.0}
ok("B2 Blech: Ränder 60/140/40/60, Nachbar 50; setzen")

# ------------------------------------------------------------------ B3 fangen
assert bk.fangen(149.0, [150.0, 100.0], 1.5) == (150.0, 150.0)
assert bk.fangen(147.0, [150.0, 100.0], 1.5) == (147.0, None)
assert bk.ziele_rohr_x(lagen, 0, L) == [150.0, 120.0, 180.0]
assert bk.ziele_rohr_q(lagen, 1, "oben") == [0.0, 5.0]
ok("B3 fangen: Teilmitte, andere Lagen, Fläche Mitte; außerhalb der Toleranz unverändert")

# ------------------------------------------------------------------ B4 Abwicklung Rohr
from rohrlaser import skizze_widget  # noqa: E402

b = skizze_widget.Skizze(dict(profil_id=None, **RE), L)
b.modus = skizze_widget.ABWICKLUNG
b.zeigen(dict(konturen=[dict(z) for z in k], a=dict(winkel=0), b=dict(winkel=0)))
b.resize(1200, 500)
b.show()
b.markieren(0)
b.grab()
arten = {m_["art"] for _, m_, _ in b._bezug_felder}
assert arten == {"a", "b", "mitte", "nachbar", "kante_1", "kante_2"}, arten
r_a = next(r for r, m_, _ in b._bezug_felder if m_["art"] == "a")
assert b.bezug_bei(r_a.center()) is not None
gemeldet = []
b.verschoben.connect(lambda z, neu: gemeldet.append((z, neu)))
f = b.bezug_bearbeiten(b.bezug_bei(r_a.center()))
f.setText("110")
f.wert_geaendert.emit(110.0)
assert gemeldet == [(0, {"x": 110.0})], gemeldet
b.markieren(None)
b.grab()
assert b._bezug_felder == []
# Verschieben fängt auf der Teilmitte (150) mit Hilfslinie, Alt nicht
b.zeigen(dict(konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, seite="oben")], a=dict(winkel=0),
              b=dict(winkel=0)))
b.markieren(None)
b.grab()
m = b.massstab()
poly = next(p_ for p_, d_, _ in b.treffer if d_["zeile"] == 0)
p0 = poly.boundingRect().center()
QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, p0.toPoint())
QTest.mouseMove(b, QPointF(p0.x() + 25 * m, p0.y()).toPoint())
QTest.mouseMove(b, QPointF(p0.x() + 49.4 * m, p0.y()).toPoint())
assert b.eingaben["konturen"][0]["x"] == 150, b.eingaben["konturen"][0]
assert ("x", 150.0) in b._fang_linien, b._fang_linien
assert not b.grab().isNull()


class _Alt:
    def __init__(self, pos):
        self._p = pos

    def position(self):
        return self._p

    def modifiers(self):
        return Qt.AltModifier

    def buttons(self):
        return Qt.LeftButton


b.mouseMoveEvent(_Alt(QPointF(p0.x() + 49.4 * m, p0.y())))
xa = b.eingaben["konturen"][0]["x"]
assert xa != 150 and abs(xa - 149.4) < 0.25 and not b._fang_linien, (xa, b._fang_linien)
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, p0.toPoint())
assert b._fang_linien == []
ok(f"B4 Abwicklung Rohr: Kette mit 6 Maßen, Doppelklick setzt x 110, Verschieben fängt bei 150 (Alt: {xa})")

# ------------------------------------------------------------------ B5/B6 Editoren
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
bs.markieren("kontur:0")
bs.grab()
assert {m_["art"] for _, m_, _ in bs._bezug_felder} >= {"links", "rechts", "unten", "oben", "nachbar"}
schritte = ed.verlauf.count()
rf = next(x for x in bs._bezug_felder if x[1]["art"] == "links")
assert bs.bezug_setzen(0, rf[1], 30)
warten(ed)
assert (d.eingaben()["konturen"][0]["x"], d.eingaben()["konturen"][0]["y"]) == (30, 40), d.eingaben()["konturen"][0]
assert ed.verlauf.count() == schritte + 1
ok("B5 Abwicklung Blech: Kette am Zuschnitt, Maß links 30 in einem Rückgängig-Schritt")
d.reject()

from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

kx = db.kontext()
pid = next(k_ for k_, p_ in kx.profile.items() if p_.get("form") == "Rechteckrohr" and (p_.get("a") or 0) >= 50)
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0),
               konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, seite="oben")])
p = dict(profil_id=pid, werkstoff_id="S235-10219", laenge=300, stueck=1, technik=json.dumps(technik))
d = SchneidwegDialog(None, p, kx.profile[pid], dict(maschine="T11", stange=6000), kx, db.tabellen(), db)
ed = d.editor
d.resize(1600, 1000)
d.show()
warten(ed)
ed.modus_setzen("3D")
warten(ed)
w = ed.werkzeug
w.masse = True
ed.waehlen("kontur:0")
d.ansicht3d.ansicht.grab()
felder = {m_["art"]: m_ for m_ in w._mass_felder}
assert {"a", "b", "mitte"} <= set(felder), set(felder)
assert felder["mitte"]["wert"] == 50 and felder["mitte"]["bezug"] == 150
w.mass_setzen(felder["mitte"], 0, 10)
warten(ed)
assert d.eingaben()["konturen"][0]["x"] == 140, d.eingaben()["konturen"][0]
ok("B6 Rohr-Editor 3D: Maß zur Teilmitte 50, auf 10 gesetzt -> x 140")
d.reject()
print("Alle Prüfungen bestanden.")
from testende import beenden  # noqa: E402
beenden()
