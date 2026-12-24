"""S5 Teil 3 (Plan „Jede Kontur bearbeitbar“ Stufe 2, Patrick 16.12.2026): Schneidfolge in 2D auch für Blech und
STEP-Teile.

- C1 blech3d.flach faltet Punkte des gefalteten Netzes genau zurück in den Zuschnitt (Konturen exakt, Einstich und
  Mikrostege über Gauß-Newton < 0,001 mm), auch beim Kantteil mit zwei Biegungen; Anfahrweg wie im 3D gebaut (innen
  zur Mitte der Kontur, außen vom Blech weg). Reihenfolge, Zahl und Text der Schritte unverändert (nur Anzeige).
- C2 BlechSkizze zeichnet die Folge (aktueller Schritt orange), ohne Folge kein Orange.
- C3 Blech-Editor: Häkchen „Schneidfolge“ im Abwicklungs-Fenster (jetzt auch beim Blech) schaltet die
  Schneidvorschau mit, ◀ ▶ Schritt für Schritt.
- C4 Rohr-Editor mit STEP-Modell: die Schritte kommen aus dem Netz der Eingaben (Konturen wie die STEP, mit Enden;
  das STEP-Netz hat Innen- und Außenkanten ohne Enden) und stehen in der Abwicklung; im 3D über der STEP beim
  geschlossenen Querschnitt, beim offenen Profil (eigene Lage im STEP) nur in der Abwicklung mit Hinweis.

Aufruf: python tests/test_folge_2d_s5c_2412.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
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

from rohrlaser import blech, blech3d, schneidfolge as sf, schneidweg as sw  # noqa: E402


def ok(t):
    print("OK    ", t)


KANT = dict(art=blech.KANTTEIL, dicke=2, kantlaenge=300, werkstoff="S235JR",
            schenkel=[dict(laenge=50, winkel=90), dict(laenge=80, winkel=-90), dict(laenge=40)],
            konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=30, y=20),
                      dict(art=sw.LANGLOCH, anzahl=1, l=40, b=10, x=150, y=100),
                      dict(art=sw.RECHTECK, anzahl=1, b=30, h=20, x=200, y=150, mikrostege=2)],
            aussen_schneiden=dict(mikrostege=2, anschnitt=10))
FLACH = dict(art=blech.ZUSCHNITT, form=blech.RECHTECK, laenge=300, breite=200, dicke=3, werkstoff="S235JR",
             konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=30, y=30),
                       dict(art=sw.LANGLOCH, anzahl=1, l=40, b=10, x=150, y=100, mikrostege=2)],
             aussen_schneiden=dict(mikrostege=2, anschnitt=10))

for name, e in (("Kantteil", KANT), ("Zuschnitt", FLACH)):
    zs = blech.zuschnitt(e)
    netz = blech3d.netz(e, zs)
    sb = sf.schritte(e, netz, "blech")
    f2 = blech3d.folge_2d(e, zs, sb)
    assert [(x["nr"], x["text"], x["mid"]) for x in f2] == [(x["nr"], x["text"], x["mid"]) for x in sb], name
    bg = blech3d.biegungen(e, zs, blech3d.aussenkontur(e, zs))
    s = e["dicke"]
    soll = {f"kontur:{i}": zug for i, (_, zug) in enumerate(blech3d.konturzuege(e, zs))}
    lg, br = zs["laenge"], zs["breite"]
    for x, y in zip(sb, f2):
        punkte = [(x["start"], y["start"])] + [(a, b) for st, st2 in zip(x["stege"], y["stege"]) for a, b in zip(st, st2)]
        punkte += [(a, b) for pk, z in zip(x["punkte"], y["zuege"]) for a, b in zip(pk, z)]
        for p3, p2 in punkte:
            assert math.dist(blech3d._oben(p2, bg, s), p3) < 0.001, (name, y["mid"], p3, p2)
        if y["mid"] in soll:    # Kontur genau wie in der Abwicklung gezeichnet
            z = soll[y["mid"]]
            assert all(min(math.dist(p, q) for q in z) < 0.001 for p in y["zuege"][0]), (name, y["mid"])
        a0, a1 = y["anfahrt"]
        assert abs(math.dist(a0, a1) - math.dist(*x["anfahrt"])) < 1e-6, (name, y["mid"])
        drinnen = 0 <= a0[0] <= lg and 0 <= a0[1] <= br
        assert drinnen == (y["mid"] != sf.AUSSEN), (name, y["mid"], a0)
    if name == "Kantteil":
        assert len(zs["biegungen"]) == 2
        assert len(f2[0]["stege"]) == 2 and f2[-1]["mid"] == sf.AUSSEN and len(f2[-1]["stege"]) == 2
assert blech3d.folge_2d(FLACH, None, sb) == [] and blech3d.folge_2d(FLACH, zs, []) == []
ok("C1 Blech-Schneidfolge genau zurück in den Zuschnitt gefaltet (Kantteil 2 Biegungen + Zuschnitt), Anfahrweg "
   "innen zur Mitte, außen vom Blech weg, Schritte unverändert")

from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser.ansicht3d import FOLGE_AKTUELL  # noqa: E402
from rohrlaser.blech_dialog import BlechDialog, BlechSkizze  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def orange(widget):
    bild = widget.grab().toImage()
    ziel = QColor(FOLGE_AKTUELL)
    n = 0
    for yy in range(0, bild.height(), 2):
        for xx in range(0, bild.width(), 2):
            c = bild.pixelColor(xx, yy)
            n += abs(c.red() - ziel.red()) + abs(c.green() - ziel.green()) + abs(c.blue() - ziel.blue()) < 40
    return n


zs = blech.zuschnitt(KANT)
sk_ = BlechSkizze()
sk_.resize(900, 520)
sk_.setzen(KANT, zs)
assert orange(sk_) == 0
f2 = blech3d.folge_2d(KANT, zs, sf.schritte(KANT, blech3d.netz(KANT, zs), "blech"))
sk_.folge_setzen(f2, 1)
assert sk_.folge_akt == 1 and orange(sk_) > 20
sk_.folge_setzen()
assert not sk_.folge and orange(sk_) == 0
ok("C2 BlechSkizze zeichnet die Schneidfolge (aktueller Schritt orange), aus = nichts")

db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
d = BlechDialog(None, db, dict(dicke=2, laenge=200, breite=100,
                               konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=40, y=50),
                                         dict(art=sw.RECHTECK, anzahl=1, b=30, h=16, r=3, x=140, y=50)]))
ed = d.editor
d.resize(1366, 728)
d.show()


def warten():
    for _ in range(8):
        app.processEvents()
    for _ in range(100):
        if not getattr(ed, "zeitgeber", None) or not ed.zeitgeber.isActive():
            break
        QTest.qWait(20)
    app.processEvents()


warten()
ed.abwicklung_knopf.click()
warten()
f = ed.abwicklung_fenster
assert f.isVisible() and isinstance(f.bild, BlechSkizze) and not f.bild.folge and not f.folge.isChecked()
f.folge.setChecked(True)
warten()
assert ed.folge_an and ed.folge_knopf.isChecked()
n = len(ed.folge_liste)
assert n == 3 and len(f.bild.folge) == n and len(d.skizze.folge) == n, (n, len(f.bild.folge))
assert f.folge_text.isVisibleTo(f) and "Schritte" in f.folge_text.text(), f.folge_text.text()
f.folge_vor.click()
f.folge_vor.click()
warten()
assert ed.folge_i == 1 and f.bild.folge_akt == 1 and f.folge_text.text().startswith("Schritt 2 von")
assert orange(f.bild) > 20
ed.folge_knopf.setChecked(False)
warten()
assert not f.folge.isChecked() and not f.bild.folge and not d.skizze.folge
ok("C3 Blech-Editor: Schneidfolge im Abwicklungs-Fenster und in der Skizze, Schritt für Schritt, aus = aus")
d.reject()

from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

k = db.kontext()
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0),
               konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, seite="oben"),
                         dict(art=sw.BOHRUNG, anzahl=1, d=8, x=300, seite="unten")])
for prof_id, geschlossen in (("QR 40x40x3", True), ("U 80x45x6", False)):
    if prof_id not in k.profile:
        prof_id = next(p_ for p_, v in k.profile.items() if (v.get("form") == "U-Profil") != geschlossen)
    p = dict(profil_id=prof_id, werkstoff_id="S235-10219", laenge=500, stueck=10, technik=json.dumps(technik))
    d = SchneidwegDialog(None, p, k.profile[prof_id], dict(maschine="T11", stange=6000), k, db.tabellen(), db)
    ed = d.editor
    d.show()
    warten()
    # wie ein STEP-Netz: Kanten ohne Enden und ohne Kennung der Konturen (die Vorschau darauf hätte keine Schritte)
    ed.step_netz = {kk: v for kk, v in ed.ansicht().netz.items() if kk not in ("eingaben", "li")}
    ed.modell_setzen(True)
    warten()
    assert not ed._modell_aus_eingaben()
    ed.abwicklung_knopf.click()
    warten()
    f = ed.abwicklung_fenster
    f.folge.setChecked(True)
    warten()
    assert ed.folge_liste, prof_id
    soll = sf.schritte(d.eingaben(), ed._netz_eingaben(d.eingaben()), "rohr", rg=ed._folge_regel()[0],
                       wand=ed._folge_regel()[1], profil=d.profil, zeiten={mid: s_ for mid, (s_, _) in
                                                                          (ed._bearbeitungen() or [{}])[0].items()})
    assert [x["text"] for x in ed.folge_liste] == [x["text"] for x in soll], prof_id    # aus den Eingaben
    assert {x["mid"] for x in ed.folge_liste} >= {sf.ENDE_A, sf.ENDE_B, "kontur:0", "kontur:1"}, prof_id
    assert len(f.bild.folge) == len(ed.folge_liste) and len(d.skizze.folge) == len(ed.folge_liste), prof_id
    assert "Schritte" in f.folge_text.text(), f.folge_text.text()
    a3 = ed.ansicht()
    if geschlossen:
        assert a3.folge and len(a3.folge) == len(ed.folge_liste), prof_id
    else:
        assert not a3.folge and "nur in der Abwicklung" in ed.mass.text(), ed.mass.text()
    ed.folge_knopf.setChecked(False)
    warten()
    d.reject()
ok("C4 Rohr mit STEP-Modell: Schritte aus den Eingaben in der Abwicklung, im 3D beim geschlossenen Querschnitt, "
   "offenes Profil nur 2D mit Hinweis")
print("Alles in Ordnung.")
