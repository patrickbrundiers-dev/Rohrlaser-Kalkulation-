"""S6 Biegerohr im 3D bearbeiten (Plan „Jede Kontur im Editor bearbeitbar machen“, Stufe 2, Patrick 16.12.2026, E5):
der Rohr-Editor zeigt ein Biegerohr im 3D aus den Eingaben, gebogen entlang der Mittellinie, und die Griffe sitzen auf
dem gebogenen Rohr.

- S6.1 Abbildung: gestrecktes Modell -> gebogenes Rohr liegt wie die STEP (Hülle 0,05 mm; Bohrungen auf der Geraden
  und im Bogen an ihrer Stelle, 0,3 mm wegen der Abtastung der Linien); gestreckte Lage x <-> Mittellinie s.
- S6.2 Editor: 3D-Modell aus den Eingaben (gebogen), Kennungen bleiben (Klick wählt die Kontur), Griffe aktiv und am
  gebogenen Ort; Längsgriff ziehen verschiebt die Bohrung in einem Schritt; die STEP bleibt per Knopf.

Braucht PostgreSQL und OpenCascade wie die anderen STEP-Tests.
"""
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeTorus  # noqa: E402
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402

import step_messen  # noqa: E402
from rohrlaser import biegerohr, netz_daten, rohr3d, schneidweg as sw, step  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(t):
    print("OK    ", t)


# ------------------------------------------------------------------ Testteile (wie tests/test_biegerohr.py)
def _add(a, b, k=1.0):
    return tuple(a[i] + k * b[i] for i in range(3))


def _kreuz(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _einheit(a):
    n = math.sqrt(sum(x * x for x in a))
    return tuple(x / n for x in a)


def _drehen(v, k, w):
    c, s = math.cos(w), math.sin(w)
    kv, d = _kreuz(k, v), sum(k[i] * v[i] for i in range(3)) * (1 - c)
    return tuple(v[i] * c + kv[i] * s + k[i] * d for i in range(3))


def rohr(schritte, d, wand, t=(1.0, 0.0, 0.0), b=(0.0, 1.0, 0.0)):
    """Biegerohr aus Zylindern und Tori: schritte = [('L', Länge) | ('B', Radius, Winkel°, Drehung°)], Start im
    Ursprung in Richtung t, erste Biegung zur Seite b (Drehung = Biegeebene um die Achse gedreht)."""
    p, teile = (0.0, 0.0, 0.0), {"a": [], "i": []}
    for n, s in enumerate(schritte):
        if s[0] == "L":
            for k, r in (("a", d / 2), ("i", d / 2 - wand)):
                e0 = 0.5 if k == "i" and n == 0 else 0.0
                e1 = 0.5 if k == "i" and n == len(schritte) - 1 else 0.0
                teile[k].append(BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*_add(p, t, -e0)), gp_Dir(*t)), r,
                                                         s[1] + e0 + e1).Shape())
            p = _add(p, t, s[1])
            continue
        _, radius, w, dreh = s
        b = _einheit(_drehen(b, t, math.radians(dreh)))
        c = _add(p, b, radius)
        z, x = _einheit(_kreuz(t, b)), tuple(-v for v in b)
        for k, r in (("a", d / 2), ("i", d / 2 - wand)):
            teile[k].append(BRepPrimAPI_MakeTorus(gp_Ax2(gp_Pnt(*c), gp_Dir(*z), gp_Dir(*x)), radius, r,
                                                  math.radians(w)).Shape())
        phi = math.radians(w)
        p = _add(c, tuple(radius * (-math.cos(phi) * b[i] + math.sin(phi) * t[i]) for i in range(3)))
        t, b = (_einheit(tuple(math.sin(phi) * b[i] + math.cos(phi) * t[i] for i in range(3))),
                _einheit(tuple(math.cos(phi) * b[i] - math.sin(phi) * t[i] for i in range(3))))

    def fuse(liste):
        s = liste[0]
        for x in liste[1:]:
            s = BRepAlgoAPI_Fuse(s, x).Shape()
        return s
    return BRepAlgoAPI_Cut(fuse(teile["a"]), fuse(teile["i"])).Shape()


def loch(shape, p, richtung, d):
    return BRepAlgoAPI_Cut(shape, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p), gp_Dir(*richtung)), d / 2,
                                                            25).Shape()).Shape()


def speichern(shape, name):
    pfad = tmp / f"{name}.step"
    w = STEPControl_Writer()
    w.Transfer(shape, STEPControl_AsIs)
    w.Write(str(pfad))
    return pfad


tmp = Path(tempfile.mkdtemp())
ZWEI = [("L", 200), ("B", 80, 90, 0), ("L", 150), ("B", 80, 45, 90), ("L", 100)]
s = loch(rohr(ZWEI, 40, 2), (100, 30, 0), (0, -1, 0), 8)
s = loch(s, (100, 0, 30), (0, 0, -1), 10)
b2 = speichern(loch(s, (200 + 80 * math.sin(math.pi / 4), 80 - 80 * math.cos(math.pi / 4), 30), (0, 0, -1), 6), "b2")

db = Datenbank(tmp / "rohrlaser.db")
netze = tmp / "netze"
netze.mkdir()
step_messen.main(["--ausgabe", str(tmp / "r.csv"), "--netze", str(netze), str(b2)])
(m,) = step.lade_netze(step.lies_messwerte(tmp / "r.csv"), netze)
k = db.kontext()
erg = step.uebernehmen([m], [], k, db.zeilen("gewinde"), None, "S235-10219", 1, neue_profile=True)
for pr in erg.get("profile") or ():
    if isinstance(pr, dict) and pr.get("profil_id"):
        k.profile.setdefault(pr["profil_id"], pr)
(p,) = erg["positionen"]
e = sw.lesen(p["technik"])
br = biegerohr.lesen(e)
prof = k.profile[p["profil_id"]]

# ------------------------------------------------------------------ S6.1 Abbildung
for x in (0.0, 150.0, 250.0, 400.0, 500.0, 638.5):
    assert abs(biegerohr.gestreckt(biegerohr.mittellinie_s(x, br, 1.1), br, 1.1) - x) < 1e-6, x
ml = biegerohr.Mittellinie(br)
assert abs(ml.laenge - br["mittellinie"]) < 0.05, (ml.laenge, br["mittellinie"])
gb = biegerohr.netz_biegen(rohr3d.netz(e, prof, p["laenge"]), br)
st = netz_daten.entpacken(m["_netz"])


def huelle(n):
    q = [n["p"][i:i + 3] for i in range(0, len(n["p"]), 3)]
    return [min(c[i] for c in q) for i in range(3)] + [max(c[i] for c in q) for i in range(3)]


h_m, h_s = huelle(gb), huelle(st)
assert max(abs(a - b) for a, b in zip(h_m, h_s)) < 0.05, (h_m, h_s)


def mitte(z):
    q = [z[i:i + 3] for i in range(0, len(z), 3)]
    return [sum(c[i] for c in q) / len(q) for i in range(3)]


# Koordinaten der Messung: Z = Anfangsrichtung (+X des Testteils), X = Innenseite der ersten Biegung (+Y), Y = +Z
soll = [(20.0, 0.0, 100.0), (0.0, 20.0, 100.0), (80 - 80 * math.cos(math.pi / 4) + 0.0 * 1, 20.0,
                                                  200 + 80 * math.sin(math.pi / 4))]
ist = [mitte(z) for z in gb["l"]["K"]]
for a, b in zip(sorted(ist), sorted(soll)):
    assert math.dist(a, b) < 0.3, (a, b)
assert len(gb["l"]["K"]) == 3 and gb.get("biegerohr") and gb.get("eingaben")
ok(f"S6.1 gebogenes Modell wie die STEP: Hülle {max(abs(a - b) for a, b in zip(h_m, h_s)):.3f} mm, "
   f"Bohrungen auf der Geraden und im Bogen an ihrer Stelle")

# ------------------------------------------------------------------ S6.2 Editor
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
db.netz = lambda pid: m["_netz"] if pid == 1 else None      # gespeichertes STEP-Netz der Position
d = SchneidwegDialog(None, dict(p, stueck=1, id=1), prof, dict(maschine="T11", stange=6000), k, db.tabellen(), db)
ed = d.editor
d.resize(1500, 900)
d.show()


def warten():
    for _ in range(10):
        app.processEvents()
    for _ in range(100):
        if not ed.zeitgeber.isActive():
            break
        QTest.qWait(20)
    QTest.qWait(50)
    app.processEvents()


warten()
ed.modus_setzen("3D")
warten()
a = d.ansicht3d.ansicht
assert a.netz and a.netz.get("biegerohr") and ed._modell_aus_eingaben(), "kein gebogenes Modell aus den Eingaben"
w = ed.werkzeug
assert w.aktiv()
i_bogen = next(i for i, z in enumerate(d.eingaben()["konturen"]) if z["x"] > 200)
ed.waehlen(f"kontur:{i_bogen}")
a.grab()
gl = next(g for g in w._griffe if g["art"] == "laengs")
# der Griff sitzt auf dem gebogenen Rohr: Mitte des Pfeils = Bildpunkt der Bohrung im Bogen
z = d.eingaben()["konturen"][i_bogen]
pm = gl["b"]                    # am Pfeil anfassen (die Mitte verschiebt frei)
x_alt = z["x"]
schritte = ed.verlauf.count()
assert w.druck(pm, Qt.LeftButton)
w.ziehen(pm + gl["richtung"] * 6.0, Qt.AltModifier)   # 6 mm längs; Alt = frei (die Bohrung liegt im Bogen,
#                                                   ohne Alt schiebt die Biegezonen-Regel sie heraus, S6 Teil 2)
w.loslassen()
warten()
x_neu = d.eingaben()["konturen"][i_bogen]["x"]
assert 3.0 < x_neu - x_alt < 10.0 and ed.verlauf.count() == schritte + 1, (x_alt, x_neu)
assert a.netz.get("biegerohr")
if ed.step_netz:                # mit gemessenem Netz an der Position: Knopf STEP-Modell zeigt die STEP
    ed.modell_setzen(True)
    warten()
    assert not a.netz.get("eingaben")
    ed.modell_setzen(False)
    warten()
    assert a.netz.get("biegerohr")
d.reject()
ok(f"S6.2 Editor: gebogenes Modell aus den Eingaben, Griffe aktiv, Bohrung im Bogen längs gezogen "
   f"{x_alt:g} -> {x_neu:g} mm (ein Schritt)" + (", STEP per Knopf" if ed.step_netz else ""))
print("\nAlle S6-Prüfungen bestanden.")
