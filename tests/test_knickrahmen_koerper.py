"""Knickrahmen aus einem Körper (Plan K1-3, Fall A): derselbe Rahmen wie in test_knickverbindung.py (QR 40 × 40 × 2,
500 × 300 außen, Bohrung im dritten Schenkel), aber als ein verschmolzener Körper.
- R1 Messung: Körper erkannt, an den Ecken in vier Schenkel geteilt und je Schenkel gemessen, Prüfstatus „prüfen“,
  STEP-JSON 1.17 mit knick_schenkel; ein gerades Rohr bleibt ohne.
- R2 Übernahme: eine Position mit 1592,7 mm, 3 V-Ausschnitten, Bohrung an der richtigen Stelle, Knicken × 3,
  Herkunft STEP-Körper, Netz des Körpers.
- R3 U-Rahmen offen: drei Schenkel, zwei Knicke.
- R4 Prüfdialog: eine Zeile „Knickrahmen (3 Knicke) aus einem Körper“ mit der gestreckten Länge, bearbeiten.
- R5 gestreckt gezeichnet (gerades Rohr mit drei V-Ausschnitten, Enden 45°): Knickwinkel, Schenkel 500/300/500/300,
  geschlossen; Übernahme mit V-Ausschnitten statt Sonderkonturen und Knicken × 3; ein Schlitz ist kein V.
- R6 Teile-Editor: Gruppe „Knicke“ mit Rahmen und je Knick einem Eintrag (Herkunft STEP), Klick wählt die V-Zeile.
- R10 Stoß mitten im Schenkel (Supportpaket 09.12.2026, Türrahmen CI170114): Rohrenden treffen sich in der Mitte
  der unteren Seite mit 1 mm bzw. 0,02 mm Spalt (der kleine Spalt wurde als Blechnaht geschlossen): offener Rahmen mit
  fünf Schenkeln, gerade Enden am Stoß, vier V-Ausschnitte, Bohrung an der richtigen Stelle; Schlitz im Rohrende am
  Stoß bleibt auf dem gestreckten Rohr (gedreht und gespiegelt).
- R11 V-Ausschnitt aus der STEP (Supportpaket 10.12.2026, CI170114): halbe V am Eckende nicht mehr als Sonderkontur
  (gemerkt mit Freistich), Stücke bis zur Außenecke verlängert, Schenkel = Außenmaß auch bei gerundeter Ecke.

Aufruf: python tests/test_knickrahmen_koerper.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "programm"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "programm" / "step_messung"))

from OCP.BRep import BRep_Builder  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_Transform  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism  # noqa: E402
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer  # noqa: E402
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain  # noqa: E402
from OCP.TopoDS import TopoDS_Compound  # noqa: E402
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec  # noqa: E402

import step_ergebnis  # noqa: E402
import step_messen  # noqa: E402
from rohrlaser import knickrahmen as kn, knickverbindung as kv, schneidweg as sw, step  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(t):
    print("OK  ", t)


def prisma(punkte, z0, z1):
    poly = BRepBuilderAPI_MakePolygon()
    for x, y in punkte:
        poly.Add(gp_Pnt(x, y, z0))
    poly.Close()
    return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(poly.Wire()).Face(), gp_Vec(0, 0, z1 - z0)).Shape()


def schenkel(L, a=40.0, s=2.0, loch=None):
    """Rohr a × a × s entlang x von 0 bis L, Außenseite y = 0, 45°-Gehrung an beiden Enden."""
    aussen = prisma([(0, 0), (L, 0), (L - a, a), (a, a)], 0, a)
    innen = prisma([(s, s), (L - s, s), (L - a + s, a - s), (a - s, a - s)], s, a - s)
    k = BRepAlgoAPI_Cut(aussen, innen).Shape()
    if loch:
        k = BRepAlgoAPI_Cut(k, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(loch, a / 2, -5), gp_Dir(0, 0, 1)), 4.25,
                                                        a + 10).Shape()).Shape()
    return k


def lage(shape, grad, dx, dy):
    t = gp_Trsf()
    t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), math.radians(grad))
    v = gp_Trsf()
    v.SetTranslation(gp_Vec(dx, dy, 0))
    return BRepBuilderAPI_Transform(BRepBuilderAPI_Transform(shape, t).Shape(), v).Shape()


def koerper(teile):
    """Teile zu einem Körper verschmelzen (gemeinsame Flächen zusammengefasst)."""
    s = teile[0]
    for t in teile[1:]:
        s = BRepAlgoAPI_Fuse(s, t).Shape()
    u = ShapeUpgrade_UnifySameDomain(s, True, True, True)
    u.Build()
    return u.Shape()


def speichern(teile, name):
    c, b = TopoDS_Compound(), BRep_Builder()
    b.MakeCompound(c)
    for t in teile:
        b.Add(c, t)
    pfad = tmp / f"{name}.step"
    w = STEPControl_Writer()
    w.Transfer(c, STEPControl_AsIs)
    w.Write(str(pfad))
    return pfad


def messen(pfad):
    netze = tmp / f"netze_{pfad.stem}"
    netze.mkdir()
    txt = tmp / f"{pfad.stem}.txt"
    step_messen.main(["--ausgabe", str(txt), "--json", str(txt.with_suffix(".json")), "--netze", str(netze),
                      str(pfad)])
    mw = step.struktur_anhaengen(step.lade_netze(step.lies_messwerte(txt), netze), txt.with_suffix(".json"))
    return mw, json.loads(txt.with_suffix(".json").read_text(encoding="utf-8"))


tmp = Path(tempfile.mkdtemp())
RAHMEN = [lage(schenkel(500), 0, 0, 0), lage(schenkel(300), 90, 500, 0), lage(schenkel(500, loch=100), 180, 500, 300),
          lage(schenkel(300), 270, 0, 300)]
PROFIL = dict(form="Quadratrohr", a=40, b=40, wand=2)

# ------------------------------------------------------------------ R1 Messung
mw, js = messen(speichern([koerper(RAHMEN)], "rahmen"))
(m,) = mw
assert m["profilform"] == "Quadratrohr" and m["pruefstatus"] == "prüfen" and float(m["laenge"]) == 1600.0, m["laenge"]
teile = kv.stuecke(m)
assert len(teile) == 4 and sorted(round(float(t["laenge"]), 1) for t in teile) == [300.0, 300.0, 500.0, 500.0]
assert all(kv.lage(t) for t in teile) and "Knickrahmen aus einem Körper" in m["hinweise"]
assert sum(1 for t in teile if t["bohrungen"]) == 1
(kj,) = js["dateien"][0]["koerper"]
assert js["schema_version"] == step_ergebnis.SCHEMA_VERSION >= "1.17" and len(kj["knick_schenkel"]) == 4
mg, jg = messen(speichern([schenkel(500)], "gerade"))
assert not mg[0].get("knick_schenkel") and jg["dateien"][0]["koerper"][0]["knick_schenkel"] is None
ok("R1 Messung: ein Körper, vier Schenkel 500/300/500/300 je gemessen, prüfen, JSON 1.17; gerades Rohr ohne")

# ------------------------------------------------------------------ R2 Übernahme ins Angebot
db = Datenbank(tmp / "rohrlaser.db")
assert kv.koerper_vorbereiten(m, dict(k=0.5)) and m["_knick_laenge"] == 1592.7 and kv.ist_koerper(m)
k = kv.kette(teile, range(4))
assert k["geschlossen"] and k["beta"] == 90.0
m["_uebernehmen"] = True
erg = step.uebernehmen(mw, [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 2, neue_profile=True,
                       zusatz_katalog=db.zeilen("zusatzarbeiten"))
(p,) = erg["positionen"]
assert p["laenge"] == 1592.7, p["laenge"]
e = sw.lesen(p["technik"])
r = kn.rahmen(kn.lesen(e), PROFIL)
vs = [z for z in e["konturen"] if z["art"] == "V-Ausschnitt"]
assert [z["x"] for z in vs] == [x["x"] for x in r["knicke"]] and e["knickrahmen"]["herkunft"] == kv.HERKUNFT_KOERPER
nr3 = next(n for n, t in enumerate(m["_knick_teile"]) if teile[t["i"]]["bohrungen"])
start = sum(r["schenkel"][:nr3]) - nr3 * r["vs"][0]
bohr = [z for z in e["konturen"] if z["art"] == "Bohrung"]     # 100 mm hinter der Ecke, an der der Schenkel beginnt
assert len(bohr) == 2 and all(abs(z["x"] - (start + 100)) < 0.6 for z in bohr), (bohr, start)
assert abs(bohr[0]["x"] - 895.1) < 0.1      # wie aus vier Einzelrohren (test_knickverbindung.py)
assert p["einstiche"] == 2 + 3 + 2 and e["a"]["winkel"] == 45.0 and e["b"]["winkel"] == 45.0
(zu,) = json.loads(p["zusatz"])
assert zu["name"] == kn.ZUSATZ_KNICKEN and zu["menge"] == 3
assert "Knickrahmen aus einem Körper" in "; ".join(erg["bericht"])
from rohrlaser.ansicht3d import entpacken  # noqa: E402
assert entpacken(p["_netz"])["p"] and entpacken(p["_netz"])["lage"]
TECHNIK_R2 = p["technik"]
ok("R2 Übernahme: 1592,7 mm, 3 V-Ausschnitte, Bohrung am Schenkel, Knicken × 3, Herkunft STEP-Körper, Netz")

# ------------------------------------------------------------------ R3 offener U-Rahmen
mu, _ = messen(speichern([koerper(RAHMEN[:3])], "u_rahmen"))
assert kv.koerper_vorbereiten(mu[0]), mu[0].get("_knick_fehler")
blk = mu[0]["_knickrahmen"]
assert not blk["geschlossen"] and len(blk["schenkel"]) == 3 and blk["schenkel"][1] == 300.0, blk
assert "2 Knicke" in kv.text(mu[0]), kv.text(mu[0])
ok("R3 U-Rahmen: offen, drei Schenkel, zwei Knicke")

# ------------------------------------------------------------------ R4 Prüfdialog
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402
from rohrlaser.step_dialog import StepPruefDialog  # noqa: E402
app = QApplication.instance() or QApplication([])
mw, _ = messen(speichern([koerper(RAHMEN)], "rahmen2"))
d = StepPruefDialog(None, mw, db.kontext(), "S235-10219", 1, knick_vorgaben=dict(z=0, freistich=0, k=0.5))
assert len(d.zeilen) == 1 and not d.fehler_gruppen and not d.knick_zeile.isVisibleTo(d)
it = d.zeilen[0].it
assert it.text(d.SP_LAENGE) == "1.592,7" and "Knickrahmen (3 Knicke) aus einem Körper" in it.text(d.SP_HINWEIS), \
    it.text(d.SP_HINWEIS)
vorher = [t["i"] for t in mw[0]["_knick_teile"]]
assert d.knick_bearbeiten(0, dialog=lambda dlg: (dlg.umkehren.setChecked(True), dlg.schraeg.setChecked(True),
                                                 QDialog.Accepted)[2])
nachher = [t["i"] for t in mw[0]["_knick_teile"]]
assert nachher[0] == vorher[0] and nachher[1:] == vorher[:0:-1] and mw[0]["_knickrahmen"]["schraeg"]
assert mw[0]["_knick_laenge"] == 1592.7 and len(d.zeilen) == 1
ok("R4 Prüfdialog: eine Zeile mit 1.592,7 mm, Knickrahmen (3 Knicke) aus einem Körper, bearbeiten")

# ------------------------------------------------------------------ R5 gestreckt gezeichnet (vor dem Knicken)
r = kn.rahmen(dict(schenkel=[500, 300, 500, 300], beta=90, geschlossen=True, steg="oben", k=0.5), PROFIL)
L, a, s_ = r["laenge"], 40.0, 2.0


def gestreckt(v_form=True):
    rohr = BRepAlgoAPI_Cut(prisma([(0, 0), (L, 0), (L, a), (0, a)], 0, a),
                           prisma([(0, s_), (L, s_), (L, a - s_), (0, a - s_)], s_, a - s_)).Shape()
    for kn_ in r["knicke"]:
        x, hw = kn_["x"], kn_["w"] / 2 * (a + 1 - s_) / (a - s_)
        form = [(x, s_), (x + hw, a + 1), (x - hw, a + 1)] if v_form else \
            [(x - 5, s_), (x + 5, s_), (x + 5, a + 1), (x - 5, a + 1)]
        rohr = BRepAlgoAPI_Cut(rohr, prisma(form, -1, a + 1)).Shape()
    rohr = BRepAlgoAPI_Cut(rohr, prisma([(-1, -1), (a + 1, a + 1), (-1, a + 1)], -1, a + 1)).Shape()
    return BRepAlgoAPI_Cut(rohr, prisma([(L + 1, -1), (L + 1, a + 1), (L - a - 1, a + 1)], -1, a + 1)).Shape()


mw, _ = messen(speichern([gestreckt()], "gestreckt"))
(m,) = mw
assert not m.get("knick_schenkel") and len(kv.v_ausschnitte(m)) == 3, m["konturen_liste"]
assert kv.koerper_vorbereiten(m, dict(k=0.5)) and m["_knick_v"] and m["pruefstatus"] == "prüfen"
blk = m["_knickrahmen"]
assert blk["beta"] == 90.0 and blk["geschlossen"] and [round(x) for x in blk["schenkel"]] == [500, 300, 500, 300], blk
assert abs(m["_knick_laenge"] - 1592.7) < 0.05 and "gestreckt gezeichnet" in kv.text(m)
m["_uebernehmen"] = True
erg = step.uebernehmen(mw, [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 2, neue_profile=True,
                       zusatz_katalog=db.zeilen("zusatzarbeiten"))
(p,) = erg["positionen"]
e = sw.lesen(p["technik"])
arten = [z["art"] for z in e["konturen"]]
assert arten.count("V-Ausschnitt") == 3 and "Sonderkontur" not in arten and abs(p["laenge"] - 1592.7) < 0.05, arten
(zu,) = json.loads(p["zusatz"])
assert zu["menge"] == 3 and p["einstiche"] == 2 + 3
schlitz, _ = messen(speichern([gestreckt(False)], "schlitz"))
assert not kv.v_ausschnitte(schlitz[0]) or not kv.koerper_vorbereiten(schlitz[0])
ok("R5 gestreckt gezeichnet: β 90°, Schenkel 500/300/500/300, geschlossen, V-Ausschnitte statt Sonderkonturen, "
   "Knicken × 3; Schlitz kein V")

# ------------------------------------------------------------------ R6 Teile-Editor, Gruppe Knicke
from rohrlaser import teile_editor as te  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402
e = sw.lesen(TECHNIK_R2)
knicke = [x for x in te.merkmale_rohr(e, 1592.7) if x.gruppe == "Knicke"]
assert len(knicke) == 4 and all(x.herkunft == te.STEP for x in knicke), knicke
assert knicke[-1].id == "knickrahmen" and "4 Schenkel 500 / 300 / 500 / 300" in knicke[-1].text, knicke[-1].text
assert not any(x.gruppe == "Innenkonturen" and "V-Ausschnitt" in x.text for x in te.merkmale_rohr(e, 1592.7))
k_ = db.kontext()
pd = dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=1592.7, stueck=10, technik=TECHNIK_R2)
dlg = SchneidwegDialog(None, pd, k_.profile["QR 40x40x3"], dict(maschine="T11", stange=6000), k_, db.tabellen(), db)
ed = dlg.editor
gruppen = [ed.baum.topLevelItem(i).text(0) for i in range(ed.baum.topLevelItemCount())]
assert gruppen.index("Knicke") == gruppen.index("Innenkonturen") + 1, gruppen
ed.waehlen(knicke[1].id)
r = int(knicke[1].id.split(":")[1])
assert dlg.tabelle.currentRow() == r or r in {i.row() for i in dlg.tabelle.selectedIndexes()}
ed.waehlen("knickrahmen")
dlg.reject()
ok("R6 Teile-Editor: Gruppe Knicke (3 Knicke + Rahmen, Herkunft STEP), Auswahl zeigt die V-Zeile")

# ------------------------------------------------------------------ R7 Bohrungen nur in einer Wand (Fehler 24.10.)
# Bohrungen nur durch die Oberwand, gehäuft an einem Ende: die Hauptträgheitsachse kippt leicht aus der
# Rahmennormalen, der Strahl quer zur Ebene traf die Wände nicht mehr an zmin/zmax und der Rahmen wurde nicht erkannt.
# Die Normale kommt jetzt von der größten ebenen Wand.
lang_ = schenkel(1200)
for x in range(60, 400, 20):
    lang_ = BRepAlgoAPI_Cut(lang_, BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, 20, 30), gp_Dir(0, 0, 1)), 4.0,
                                                            20).Shape()).Shape()
from step_knickrahmen import _ebene  # noqa: E402
L_RAHMEN = koerper([lage(lang_, 0, 0, 0), lage(schenkel(800), 90, 1200, 0)])
assert abs(_ebene(L_RAHMEN).Direction().Z()) > 1 - 1e-9
mk, _ = messen(speichern([L_RAHMEN], "einseitig"))
assert mk[0].get("knick_schenkel") and "2 Schenkel 1200,0 / 800,0 mm" in mk[0]["hinweise"], mk[0]["hinweise"]
ok("R7 Bohrungen nur in der Oberwand: Rahmenebene aus der Wand, L-Rahmen 1200/800 erkannt")

# ------------------------------------------------------------------ R8 Außenkante der Ecke gerundet (Fehler 25.10.)
# Knick mit Radius an der Außenkante: die Gehrungsenden der Stücke sahen aus wie eine Fase („komplex“), die
# Knickverbindung fand keine Ecke („nicht verbindbar“). Die Eckenden kommen jetzt aus der Eckgeometrie.
from OCP.BRep import BRep_Tool  # noqa: E402
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet  # noqa: E402
from OCP.TopAbs import TopAbs_EDGE  # noqa: E402
from OCP.TopExp import TopExp, TopExp_Explorer  # noqa: E402
from OCP.TopoDS import TopoDS  # noqa: E402
L2 = koerper([lage(schenkel(800), 0, 0, 0), lage(schenkel(600), 90, 800, 0)])
fil = BRepFilletAPI_MakeFillet(L2)
ex = TopExp_Explorer(L2, TopAbs_EDGE)
while ex.More():        # senkrechte Außenkante der Ecke bei (800, 0)
    kante = TopoDS.Edge(ex.Current())
    p0, p1 = (BRep_Tool.Pnt_s(v) for v in (TopExp.FirstVertex_s(kante), TopExp.LastVertex_s(kante)))
    if all(abs(p.X() - 800) < 1e-6 and abs(p.Y()) < 1e-6 for p in (p0, p1)):
        fil.Add(1.5, kante)
    ex.Next()
mr, _ = messen(speichern([fil.Shape()], "radius"))
assert mr[0].get("knick_schenkel") and "Fase" not in mr[0]["hinweise"], mr[0]["hinweise"]
assert kv.koerper_vorbereiten(mr[0], dict(k=0.5)), mr[0].get("_knick_fehler")
assert mr[0]["_knickrahmen"]["beta"] == 90.0 and not mr[0]["_knickrahmen"]["geschlossen"]
ok("R8 Außenkante der Ecke gerundet: Gehrung 45° an beiden Stücken, als Knickrahmen verbindbar")

# ------------------------------------------------------------------ R9 verschiedene Knickwinkel (Support 20.11.)
# Rahmen RE 60 × 40 × 2 mit 55° und 35° (STEP 10186133 aus dem Supportpaket 20.11.2026): alle Ecken mussten gleich
# sein, sonst war der Körper „nicht messbar“. Jetzt Knickwinkel je Ecke, Gehrung je Ende mit der halben Ecke.


def schenkel_w(L, a, h_, s, wa, wb):
    """Rohr a (in der Ebene) × h_ (quer) × s entlang x, Außenseite y = 0, Gehrung wa/2 an x = 0, wb/2 an x = L."""
    ta, tb = math.tan(math.radians(wa / 2)), math.tan(math.radians(wb / 2))
    aussen = prisma([(0, 0), (L, 0), (L - a * tb, a), (a * ta, a)], 0, h_)
    xa = (lambda y: y * ta) if wa else (lambda y: -1.0)        # gerades Ende: innen ganz durch
    xb = (lambda y: L - y * tb) if wb else (lambda y: L + 1.0)
    innen = prisma([(xa(s), s), (xb(s), s), (xb(a - s), a - s), (xa(a - s), a - s)], s, h_ - s)
    return BRepAlgoAPI_Cut(aussen, innen).Shape()


st1 = schenkel_w(2190.6, 60, 40, 2, 0, 55)
st2 = schenkel_w(399.9, 60, 40, 2, 55, 35)
st3 = schenkel_w(1007.4, 60, 40, 2, 35, 0)
x2, y2 = 2190.6 + 399.9 * math.cos(math.radians(55)), 399.9 * math.sin(math.radians(55))
SCHRAEG = koerper([st1, lage(st2, 55, 2190.6, 0), lage(st3, 90, x2, y2)])
ms, _ = messen(speichern([SCHRAEG], "schraeg"))
assert ms[0].get("knick_schenkel") and "2 Ecken mit 55,0° / 35,0°" in ms[0]["hinweise"], ms[0]["hinweise"]
assert ms[0]["profilform"] == "Rechteckrohr" and len(kv.stuecke(ms[0])) == 3
gehrungen = sorted(round(float(d.get("gehrung") or 0), 1) for t in kv.stuecke(ms[0])
                   for d in json.loads(t["konturen_liste"]) if d.get("form") == "Gehrung")
assert gehrungen == [17.5, 17.5, 27.5, 27.5], gehrungen
assert kv.koerper_vorbereiten(ms[0], dict(k=0.5)), ms[0].get("_knick_fehler")
assert ms[0]["_knickrahmen"]["beta"] == [55.0, 35.0] and not ms[0]["_knickrahmen"]["geschlossen"], ms[0]["_knickrahmen"]
ok("R9 verschiedene Knickwinkel: RE 60 × 40 × 2 mit 55° und 35° erkannt, Gehrung je Ende halbe Ecke")


# ------------------------------------------------------------------ R10 Stoß mitten im Schenkel (Support 09.12.)
def mit_stoss(spalt, x=250.0):
    """RAHMEN, die untere Seite (0 … 500 entlang x) bei x mit spalt mm Spalt quer durchgeschnitten."""
    schnitt = prisma([(x - spalt / 2, -5), (x + spalt / 2, -5), (x + spalt / 2, 50), (x - spalt / 2, 50)], -5, 50)
    return BRepAlgoAPI_Cut(koerper(RAHMEN), schnitt).Shape()


for spalt in (1.0, 0.02):
    mt, _ = messen(speichern([mit_stoss(spalt)], f"stoss_{spalt}"))
    (m10,) = mt
    teile10 = kv.stuecke(m10)
    assert "offen, Stoß mitten im Schenkel" in m10["hinweise"], m10["hinweise"]
    assert len(teile10) == 5, [t["laenge"] for t in teile10]
    lg = [round(float(t["laenge"]), 2) for t in teile10]
    assert sorted(lg) == sorted([250 - spalt / 2, 300.0, 500.0, 300.0, 250 - spalt / 2]), lg
    assert abs(float(m10["laenge"]) - (1600 - spalt)) < 0.01, m10["laenge"]
    for t in (teile10[0], teile10[-1]):     # Enden am Stoß gerade, an der Ecke Gehrung
        formen = sorted(str(d.get("form")) for d in json.loads(t["konturen_liste"]) if d.get("art") in
                        ("Ende A", "Ende B"))
        assert formen == ["Gehrung", "gerade"], formen
    assert kv.koerper_vorbereiten(m10, dict(k=0.5)), m10.get("_knick_fehler")
    blk = m10["_knickrahmen"]
    assert not blk["geschlossen"] and len(blk["schenkel"]) == 5, blk
    m10["_uebernehmen"] = True
    erg = step.uebernehmen(mt, [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 2, neue_profile=True,
                           zusatz_katalog=db.zeilen("zusatzarbeiten"))
    (p10,) = erg["positionen"]
    e10 = sw.lesen(p10["technik"])
    r10 = kn.rahmen(kn.lesen(e10), PROFIL)
    assert sum(1 for z in e10["konturen"] if z["art"] == "V-Ausschnitt") == 4 and not e10.get("a") \
        and not e10.get("b"), e10.get("a")
    # Bohrung im dritten Schenkel (500er oben), 100 mm hinter der Ecke, an der er beginnt: gleicher Abstand zum Knick
    # davor wie im geschlossenen Rahmen (R2)
    bohr = [z for z in e10["konturen"] if z["art"] == "Bohrung"]
    knick = [x["x"] for x in r10["knicke"]]
    abst = sorted(round(min(abs(z["x"] - k_) for k_ in knick), 1) for z in bohr)
    vs2 = [z for z in sw.lesen(TECHNIK_R2)["konturen"] if z["art"] == "V-Ausschnitt"]
    soll = sorted(round(min(abs(z["x"] - v["x"]) for v in vs2), 1) for z in sw.lesen(TECHNIK_R2)["konturen"]
                  if z["art"] == "Bohrung")
    assert len(bohr) == 2 and all(abs(a_ - b_) <= 0.15 for a_, b_ in zip(abst, soll)), (abst, soll)
    (zu,) = json.loads(p10["zusatz"])
    assert zu["menge"] == 4, zu
ok("R10 Stoß mitten im Schenkel (1 mm und 0,02 mm Spalt): offen, 5 Schenkel, Enden gerade, 4 V, Bohrung wie R2")

# Ende am Stoß mit Schlitz: Umriss auf das gestreckte Rohr gedreht (Seite) und gespiegelt (Laufrichtung)
PROFIL45 = dict(form="Quadratrohr", a=45, b=45, wand=2)
um = [[0.0, 0.0], [84.0, 0.0], [84.0, 35.0], [97.0, 35.0], [97.0, 0.0], [180.0, 0.0]]
assert kv._ende(dict(form="komplex", umriss=um), 90, 90, False, PROFIL45)["umriss"] == um
gedreht = kv._ende(dict(form="komplex", umriss=um), 0, 90, False, PROFIL45)["umriss"]    # eine Seite weiter
assert [p_ for p_ in gedreht if p_[1] == 35.0] == [[129.0, 35.0], [142.0, 35.0]], gedreht
assert gedreht[0][0] == 0.0 and gedreht[-1][0] == 180.0
gespiegelt = kv._ende(dict(form="komplex", umriss=um), 90, 90, True, PROFIL45)["umriss"]
# Laufrichtung umgekehrt: Seiten wie _drehen (vorne bleibt, unten wird oben), in der Seite gespiegelt
assert [p_ for p_ in gespiegelt if p_[1] == 35.0] == [[38.0, 35.0], [51.0, 35.0]], gespiegelt
ok("R10 Schlitz im Rohrende am Stoß: Umriss gedreht und gespiegelt auf dem gestreckten Rohr")

# ------------------------------------------------------------------ R11 V-Ausschnitt aus der STEP (Support 10.12.)
# Türrahmen CI170114: Jedes Stück trug an der Ecke die halbe V (gefaltet gemessen) als Sonderkontur, die
# Knickverbindung setzte das Formel-V noch dazu – doppelte Schnitte an falscher Stelle. Außerdem wurden die Schenkel
# mit der Stücklänge statt mit dem Außenmaß gerechnet (Ecke außen gerundet), die V lagen dadurch verschoben.
assert [round(x, 1) for x in mr[0]["_knickrahmen"]["schenkel"]] == [800.0, 600.0], mr[0]["_knickrahmen"]
# Halbe V am Eckende (gefaltet gemessen, durch drei Wände) wie im CI170114: als v_step gemerkt, nicht mehr als Kontur
from types import SimpleNamespace  # noqa: E402
import step_knickrahmen  # noqa: E402
halb = dict(art="Sonderkontur", durchgehend=True, waende=["oben", "innen", "unten"], z=20.0, schnittlaenge=212.0,
            huellmass=175.0)
bohr = dict(art="Sonderkontur", durchgehend=True, waende=["oben", "innen", "unten"], z=400.0, schnittlaenge=60.0,
            huellmass=20.0)
st = SimpleNamespace(_ecke=dict(A=True, B=False), laenge=1000.0, abm_a=45.0, abm_b=45.0, innen=300.0, schneidweg=600.0, konturen=3,
                     innen_konturen=2, innen_liste=[(175.0, 212.0), (20.0, 60.0)],
                     konturen_liste=[dict(art="Ende A", z=0.0), halb, bohr, dict(art="Ende B", z=1000.0)])
assert step_knickrahmen._ecken_v(st, 45.0, 3.0) == [dict(ende="A", schnittlaenge=212.0, freistich=3.0)]
assert st.konturen_liste == [dict(art="Ende A", z=0.0), bohr, dict(art="Ende B", z=1000.0)]
assert (st.innen, st.schneidweg, st.konturen, st.innen_konturen, st.innen_liste) == (88.0, 388.0, 2, 1, [(20.0, 60.0)])
assert kv.step_freistich([dict(v_step=st.v_step), dict(v_step=None)]) == 3.0 and not kv.step_freistich([{}])
# Stück 1,17 mm vor der Außenecke (Steg gebogen): bis zum Außenmaß verlängert, Konturen mitgeschoben
st = SimpleNamespace(_ecke=dict(A=True, B=True), laenge=997.66, abm_a=45.0, abm_b=45.0, ende_a_global=(0.0, 0.0, 0.0),
                     achse_global=(1.0, 0.0, 0.0), konturen_liste=[dict(art="Ende A", z=0.0), dict(art="Bohrung", z=100.0),
                                                                    dict(art="Ende B", z=997.66)])
assert abs(step_knickrahmen._bis_zur_ecke(st, 1000.0) - 2.34) < 1e-9 and st.laenge == 1000.0
assert [d["z"] for d in st.konturen_liste] == [0.0, 101.17, 1000.0] and abs(st.ende_a_global[0] + 1.17) < 1e-9
ok("R11 V-Ausschnitt aus der STEP: halbe V nicht doppelt (v_step, Freistich), Schenkel = Außenmaß bis zur Ecke")

# V genau wie in der STEP (Patrick 10.12.): Hälften abgewickelt, Stegwand innen r 2 gebogen. Halbe V als Umlauf um das
# Rohr mit der Naht der Abwicklung mitten in der Innenwand (wie das 1000er-Stück des CI170114)
umlauf = [[239.6, 44.4], [199.6, 44.4], [160.6, 5.4], [158.0, 5.4], [158.0, 2.8], [106.4, 2.8], [106.4, 5.4],
          [103.8, 5.4], [64.6, 44.4]]
hv = step_knickrahmen._v_halb_umriss(dict(umriss=umlauf), "A", 1000.0, 45.0)
assert hv["umriss"][0][1] < 6 and hv["umriss"][-1][1] < 6 and abs(hv["u_innen"] - 44.6) < 1e-6, hv
assert [p_ for p_ in hv["umriss"] if p_[1] == 44.4] == [[64.6, 44.4], [24.6, 44.4]], hv     # stetig über die Naht
halbe = dict(umriss=[[69.3, 4.5], [72.8, 7.0], [110.0, 45.6], [150.0, 45.6], [190.7, 7.0], [194.3, 4.5]],
             u_innen=130.0, ri=2.0)
tk = [dict(v_step=[dict(halbe, ende="B")]), dict(v_step=[dict(halbe, ende="A")])]
kk = dict(teile=[dict(i=0, umgekehrt=False), dict(i=1, umgekehrt=False)])
blk = dict(schenkel=[800.0, 600.0], beta=90.0, steg="unten", k=0.5)
fm = kv.step_v_form(tk, kk, blk, dict(profilform="Quadratrohr", abm_a=45, abm_b=45, wandstaerke=2))
assert fm and fm["ri"] == 2.0 and len(fm["v_form"]) == 1, fm
v2 = kn.ausgleich(90, 2, 0.5, None, 2.0)
assert abs(v2 - (8 - math.pi / 2 * 3)) < 1e-9          # 2 · Außenradius − Bogen der Wandmitte
(um2,) = fm["v_form"]
assert abs(max(p_[0] for p_ in um2) - (45.6 - v2 / 2)) < 1e-3 and abs(min(p_[0] for p_ in um2) + 45.6 - v2 / 2) < 1e-3
r2 = kn.rahmen(dict(blk, **fm), dict(form="Quadratrohr", a=45, b=45, wand=2))
assert abs(r2["laenge"] - (1400 - v2)) < 1e-6 and r2["knicke"][0]["umriss_step"] == um2
(vz,) = kn.konturen(r2)
assert vz["umriss_step"] == um2 and kn.kontur(dict(vz, qs=[45, 45, 2]))[0] == kn._form_masse(um2, 43)["laenge"]
assert kn.zeile_ergaenzen(vz, dict(form="Quadratrohr", a=45, b=45, wand=2))["umriss"][0] == [round(um2[0][0], 2),
                                                                                             round(um2[0][1], 2)]
assert "Form wie STEP" in kn.schliessung_text(vz)
assert kv.step_v_form([dict(v_step=[dict(halbe, ende="B", ri=0.0)]), dict(v_step=[dict(halbe, ende="A", ri=0.0)])],
                      kk, blk, dict(profilform="Quadratrohr", abm_a=45, abm_b=45, wandstaerke=2)) is None
ok("R11 V genau wie in der STEP: Hälften abgewickelt (Stegwand innen r 2), Knick und Ausgleich mit dem Biegeradius")
