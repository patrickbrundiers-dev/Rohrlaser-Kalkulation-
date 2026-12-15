"""P4 Plan „Jede Kontur bearbeitbar“ (15.12.2026): Schneidfolge auch in der Abwicklung.
- F1 abwicklung.folge_2d legt die Schritte der 3D-Schneidvorschau (schneidfolge.schritte, Netz aus den Eingaben)
  genau auf die Abwicklung: Kontur je Fläche dort, wo die Abwicklung sie zeichnet; Enden bei x = 0 bzw. L; kein
  Strich quer über den Streifen (Naht geteilt). Nur Anzeige, Reihenfolge und Zahl der Schritte unverändert.
- F2 Leerweg auf dem kürzeren Weg um das Rohr (über die Naht geteilt), offenes Profil gerade.
- F3 Editor: Häkchen „Schneidfolge“ im Abwicklungs-Fenster schaltet die Schneidvorschau mit, ◀ ▶ gehen Schritt für
  Schritt wie im 3D, aus = keine Folge in der Abwicklung.

Aufruf: python tests/test_folge_abwicklung_1512.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import abwicklung as ab, rohr3d, schneidfolge as sf, schneidweg as sw, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


L = 400.0
PROFILE = {
    "RE 60x40x3": dict(form="Rechteckrohr", a=60, b=40, wand=3),
    "QR 40x2 r6": dict(form="Quadratrohr", a=40, b=40, wand=2, r_aussen=6),
    "RR 42,4x2": dict(form="Rundrohr", a=42.4, wand=2),
    "U 80x45x6": dict(form="U-Profil", a=80, b=45, wand=6),
    "L 60x40x5": dict(form="L-Profil", a=60, b=40, wand=5),
}

# ------------------------------------------------------------------ F1 Lage der Schritte in der Abwicklung
n_fall = 0
for name, prof in PROFILE.items():
    qs = sk.Querschnitt(prof)
    seiten = [f.name for f in qs.flaechen] if qs.flaechen else ["oben"]
    for seite in seiten:
        e = dict(laenge=L, a={}, b={}, konturen=[dict(art=sw.BOHRUNG, d=10, anzahl=1, x=120, seite=seite),
                                                 dict(art=sw.RECHTECK, b=30, h=12, r=2, anzahl=1, x=260, seite=seite)])
        netz = rohr3d.netz(e, prof, L)
        schritte = sf.schritte(e, netz, "rohr")
        folge = ab.folge_2d(qs, schritte)
        assert [x["nr"] for x in folge] == [x["nr"] for x in schritte], (name, seite)
        assert [x["text"] for x in folge] == [x["text"] for x in schritte], (name, seite)
        m = ab.Mantel(qs)
        zeichnung = {li["zeile"]: li["punkte"] for li in ab.linien(qs, e, L) if li.get("zeile") is not None}
        for x in folge:
            for z in x["zuege"]:
                assert all(abs(b[1] - a[1]) < qs.umfang / 2 for a, b in zip(z, z[1:])), (name, seite, x["text"])
            if x["mid"] in (sf.ENDE_A, sf.ENDE_B):
                soll = 0.0 if x["mid"] == sf.ENDE_A else L
                assert all(abs(p[0] - soll) < 0.01 for z in x["zuege"] for p in z), (name, seite, x["text"])
                continue
            j = int(x["mid"].split(":")[1])
            pts = zeichnung[j]
            sx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2       # Mitte der Hülle
            st = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
            fp = [p for z in x["zuege"] for p in z]
            fx = (min(p[0] for p in fp) + max(p[0] for p in fp)) / 2
            ft = (m.t(min(p[1] for p in fp)) + m.t(max(p[1] for p in fp))) / 2
            assert abs(fx - sx) < 0.05 and abs(ft - st) < 0.05, (name, seite, x["text"], (fx, ft), (sx, st))
            n_fall += 1
ok(f"F1 Schneidfolge liegt in der Abwicklung auf den gezeichneten Konturen ({n_fall} Konturen, 5 Profile, alle "
   "Flächen), Enden bei 0 und L, Naht geteilt")

# ------------------------------------------------------------------ F2 Leerweg
qs = sk.Querschnitt(PROFILE["RE 60x40x3"])
w = ab.leerweg_2d(qs, (0.0, 190.0), (100.0, 10.0))
assert w == [[(0.0, 190.0), (50.0, 200.0)], [(50.0, 0.0), (100.0, 10.0)]], w
assert ab.leerweg_2d(qs, (0.0, 20.0), (100.0, 60.0)) == [[(0.0, 20.0), (100.0, 60.0)]]
qu = sk.Querschnitt(PROFILE["U 80x45x6"])
assert ab.leerweg_2d(qu, (0.0, 5.0), (100.0, 160.0)) == [[(0.0, 5.0), (100.0, 160.0)]]
assert ab.leerweg_2d(qs, None, (1.0, 1.0)) == []
m = ab._mitte_2d(qs, [(10.0, 198.0), (10.0, 2.0), (12.0, 196.0), (12.0, 4.0)])     # Kontur an der Naht
assert min(m[1], qs.umfang - m[1]) < 0.01, m
# nach einem offenen Abfallschnitt fährt der Kopf vom Ende des Schnitts weiter (schneidfolge: vorher = zug[-1])
f = ab.folge_2d(qs, [dict(nr=1, mid="kontur:0", trenn=True, punkte=[[(-30.4, 0.0, 100.0), (-30.4, 10.0, 100.0)]],
                          start=(-30.4, 0.0, 100.0))])
assert f[0]["weiter"] == f[0]["zuege"][-1][-1] != f[0]["start"], f[0]
ok("F2 Leerweg auf dem kürzeren Weg um das Rohr, über die Naht geteilt (auch Anfahrweg), nach Abfallschnitt ab "
   "dessen Ende; Mitte einer Kontur an der Naht an der Naht; offenes Profil gerade")

# ------------------------------------------------------------------ F3 Editor
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
k = db.kontext()
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0),
               konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, seite="oben"),
                         dict(art=sw.BOHRUNG, anzahl=1, d=8, x=300, seite="unten")])
p = dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=500, stueck=10, technik=json.dumps(technik))


def warten():
    for _ in range(5):
        app.processEvents()


d = SchneidwegDialog(None, p, k.profile["QR 40x40x3"], dict(maschine="T11", stange=6000), k, db.tabellen(), db)
ed = d.editor
d.show()
warten()
ed.abwicklung_knopf.click()
warten()
f = ed.abwicklung_fenster
assert f.isVisible() and not f.bild.folge and not f.folge.isChecked() and not f.folge_vor.isEnabled()
f.folge.setChecked(True)
warten()
assert ed.folge_an and ed.folge_knopf.isChecked()
n = len(ed.folge_liste)
assert n >= 4, n                     # Anfangsschnitt, zwei Bohrungen, Endschnitt
assert len(f.bild.folge) == n and f.bild.folge_akt is None, (len(f.bild.folge), n)
assert f.folge_text.isVisibleTo(f) and "Schritte" in f.folge_text.text(), f.folge_text.text()
assert [x["text"] for x in f.bild.folge] == [x["text"] for x in ed.folge_liste]
f.bild.grab()
f.folge_vor.click()
warten()
assert ed.folge_i == 0 and f.bild.folge_akt == 0 and f.folge_text.text().startswith("Schritt 1 von"), \
    f.folge_text.text()
f.folge_vor.click()
f.folge_vor.click()
warten()
assert f.bild.folge_akt == 2 == ed.folge_i
f.folge_zurueck.click()
warten()
assert f.bild.folge_akt == 1
f.bild.grab()
ed.folge_knopf.setChecked(False)          # im Editor aus: auch in der Abwicklung aus
warten()
assert not f.folge.isChecked() and not f.bild.folge and not f.folge_text.isVisibleTo(f)
ok("F3 Häkchen Schneidfolge im Abwicklungs-Fenster schaltet die Schneidvorschau mit, ◀ ▶ Schritt für Schritt "
   "wie im 3D, aus = keine Folge")
d.reject()
print("Alles in Ordnung.")
