"""P3 Plan „Jede Kontur bearbeitbar“ (Patrick 15.12.2026, weiter 16.12.): Enden im Bild bearbeiten.
- K1 Griffe je Endkontur (V, U, S, Bogen, Schräg, Stufen, Freiform, Freiform Abwicklung) an Rund-, Quadrat- und
  Rechteckrohr: Griff liegt auf der Schnittlinie, Ziehen ohne Weg ändert nichts, Tiefe folgt der Maus genau, Breite
  und Versatz setzen die Kante bzw. Mitte genau an die Mausstelle (Richtung w auf der echten Außenhaut).
- K2 Gehrung: Griff gegenüber der längsten Seite, tan(w) = Abstand / Hebel wie die Schnittebene im 3D, über die
  Spitze hinaus andersherum; zweiachsig, Gegenrohr, Ausklinkung haben seit Stufe 2 S2 Griffe (test_enden_s2_1612).
- K3 In Freiform-Ende umwandeln: gemessener Verlauf (auch offenes Profil mit Lücken) und jede Endkontur als
  Freiform Abwicklung bis 0,01 mm; verschobener Verlauf abgelehnt. Punkt einfügen (Form bleibt), löschen (2 bleiben).
- K4 Befund B4: T-Profil/I-Träger Schnittlinie springt am Übergang Flansch – Steg als Stufe; Kastenrohr, L, U, C
  und Rundrohr bitgleich wie vorher (keine zusätzlichen Punkte).
- E1 Abwicklung: Tiefe einer V-Kerbe ziehen (ein Rückgängig-Schritt, Maß am Mauszeiger), Gehrungsgriff, Punkt der
  Freiform löschen (Rechtsklick) und einfügen (Doppelklick), gemessenes Ende umwandeln.
- E2 3D: Griffe der Endkontur auf der Schnittkante, Ziehen (ein Schritt), Menü „In Freiform-Ende umwandeln“ und
  „Punkt N löschen“, Doppelklick fügt ein.

Aufruf: python tests/test_enden_p3_1612.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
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

from rohrlaser import ende_kern as ec, endkontur as ek, schneidweg as sw, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


def qs_von(p):
    return sk.Querschnitt(sw.mit_radius(p, {}))


PROFILE = (dict(form="Quadratrohr", a=40, b=40, wand=3), dict(form="Rundrohr", a=48.3, wand=3),
           dict(form="Rechteckrohr", a=60, b=40, wand=3))
KONTUREN = (dict(typ=ek.V_KERBE, tiefe=10, breite=20, versatz=2), dict(typ=ek.U_KERBE, tiefe=6, breite=16),
            dict(typ=ek.U_ZUNGE, tiefe=8, breite=15), dict(typ=ek.V_SPITZE, tiefe=7, versatz=-2),
            dict(typ=ek.BOGEN_VEX, radius=40), dict(typ=ek.BOGEN_KAV, tiefe=5), dict(typ=ek.SCHRAEG, tiefe=12),
            dict(typ=ek.S_KURVE, tiefe=9, versatz=-3), dict(typ=ek.STUFEN, stufen=[[30, 0], [30, 15]]),
            dict(typ=ek.FREI_S, punkte=[[0, 0], [40, 10], [80, 0]]),
            dict(typ=ek.FREI, punkte=[[-10, 0], [0, 8], [10, 0]]),
            dict(typ=ek.V_KERBE, tiefe=10, breite=20, richtung=90))

# ------------------------------------------------------------------ K1 Endkonturen
n = 0
for prof in PROFILE:
    qs = qs_von(prof)
    U = qs.umfang
    for k in KONTUREN:
        e = dict(kontur=k)
        e_vor = copy.deepcopy(e)
        gs = ec.griffe(qs, e)
        assert e == e_vor, "griffe ändert das Ende nicht"
        assert gs, (prof, k)
        pk = ek.umriss(qs, k)
        for g in gs:
            if not (g["feld"] == "versatz" and g["d"] == 0.0):
                assert abs(ec._d_bei(pk, g["s"], U) - g["d"]) < 0.02, (prof, k, g)    # Griff auf der Linie
            neu, txt = ec.zug(qs, e, g, g["s"], g["d"], an=False)
            assert neu["kontur"] == k, (prof, k, g, neu)                            # ohne Weg keine Änderung
            assert txt and g["name"].split(":")[0] in txt
            if g["feld"] == "tiefe":
                neu, _ = ec.zug(qs, e, g, g["s"], g["d"] + 3.0, an=False)
                assert abs(ek.tiefe(qs, neu["kontur"]) - (g["d"] + 3.0)) < 0.02, (prof, k, neu)
            if g["feld"] in ("breite", "versatz"):
                s1 = (g["s"] + 2.0) % U
                neu, _ = ec.zug(qs, e, g, s1, g["d"], an=False)
                g1 = next(x for x in ec.griffe(qs, dict(kontur=neu["kontur"])) if x["feld"] == g["feld"])
                assert min(abs(g1["s"] - s1), U - abs(g1["s"] - s1)) < 0.05, (prof, k, g, g1, s1)
            if g["feld"] == "punkt":
                neu, _ = ec.zug(qs, e, g, g["s"] + 2.0, g["d"] + 1.5, an=False)
                g1 = [x for x in ec.griffe(qs, dict(kontur=neu["kontur"])) if x["feld"] == "punkt"]
                assert any(abs(x["s"] - (g["s"] + 2.0) % U) < 0.05 and abs(x["d"] - (g["d"] + 1.5)) < 0.05
                           for x in g1), (prof, k, g, g1)
            if g["feld"] == "radius":
                neu, _ = ec.zug(qs, e, g, g["s"], g["d"] + 2.0, an=False)
                assert abs(ek.tiefe(qs, neu["kontur"]) - (g["d"] + 2.0)) < 0.05, (prof, k, neu)
            n += 1
        felder = {g["feld"] for g in gs}
        if k["typ"] in (ek.V_KERBE, ek.U_KERBE, ek.U_ZUNGE):
            assert {"tiefe", "breite", "versatz"} <= felder, felder
# Fangen auf 0,5 mm
qs = qs_von(PROFILE[0])
g = next(x for x in ec.griffe(qs, dict(kontur=KONTUREN[0])) if x["feld"] == "tiefe")
assert ec.zug(qs, dict(kontur=KONTUREN[0]), g, g["s"], g["d"] + 1.3)[0]["kontur"]["tiefe"] == 11.5
assert ec.griffe(qs, dict(kontur=dict(typ=ek.KOMBI, teile=[KONTUREN[0], KONTUREN[3]]))) == []
ok(f"K1 {n} Griffe an 12 Endkonturen × 3 Profilen: auf der Linie, ohne Weg unverändert, Tiefe/Breite/Versatz/"
   "Punkte genau an der Maus, Fangen 0,5 mm")

# ------------------------------------------------------------------ K2 Gehrung
for prof in PROFILE:
    qs = qs_von(prof)
    for w in (0.0, 30.0, 45.0):
        e = dict(winkel=w)
        gs = ec.griffe(qs, e)
        assert len(gs) == 1 and gs[0]["feld"] == "winkel", gs
        g = gs[0]
        ext = qs.ausdehnung(sk._richtung(qs, e))
        assert abs(g["abstand"] - 2 * ext) < 1e-9
        assert abs(g["d"] - sk.schnitt_x(qs, e, *qs.s_zu_uv(g["s"])[0])) < 1e-6
        neu, _ = ec.zug(qs, e, g, g["s"], g["d"] + 5.0, an=False)
        soll = math.degrees(math.atan2(math.tan(math.radians(w)) * 2 * ext + 5.0, 2 * ext))
        assert abs(neu["winkel"] - round(soll, 1)) < 1e-9, (neu, soll)
    neu, txt = ec.zug(qs, dict(winkel=10), ec.griffe(qs, dict(winkel=10))[0], 0, -30.0)
    assert neu["winkel"] < 0 and "andersherum" in txt
    assert ec.gehrung_eingabe(qs, dict(winkel=10), -20)["richtung"] == (sk._richtung(qs, {}) + 180) % 360
g = ec.griffe(qs, {})[0]
assert ec.zug(qs, {}, g, 0, g["d"] + g["abstand"] * math.tan(math.radians(44.2)))[0] == dict(winkel=45.0), "15°"
for e, a_ in ((dict(winkel=20, achse=sw.ACHSE_ZWEI, winkel_h=10, winkel_b=10), "zwei"), (dict(sattel=60), "gegen"),
              (dict(gegen=dict(form="Rundrohr", d=60)), "gegen")):     # seit Stufe 2 S2 mit Griffen (test_enden_s2)
    assert ec.art(e) == a_ and ec.griffe(qs_von(PROFILE[1]), e), e
ok("K2 Gehrung: Griff gegenüber der längsten Seite, tan(w) = Abstand/Hebel wie im 3D, andersherum, Fangen 15°; "
   "zweiachsig/Sattel/Gegenrohr mit Griffen (S2)")

# ------------------------------------------------------------------ K3 Freiform-Ende
for prof in PROFILE:
    qs = qs_von(prof)
    U = qs.umfang
    for k in KONTUREN + (dict(typ=ek.KOMBI, teile=[KONTUREN[0], KONTUREN[3]]),):
        if k["typ"] == ek.FREI_S:
            assert not ec.frei_moeglich(qs, dict(kontur=k))
            continue
        um = ek.umriss(qs, k)
        for e in (dict(form="komplex", umriss=um), dict(kontur=k)):
            neu, ab = ec.frei_aus(qs, e)
            assert neu and neu["kontur"]["typ"] == ek.FREI_S, (prof, k, ab)
            assert ab <= 0.01, (prof, k, ab)
            um2 = ek.umriss(qs, neu["kontur"])
            assert max(abs(ec._d_bei(um2, s, U) - d) for s, d in um) <= 0.01
            assert len(neu["kontur"]["punkte"]) < len(um)
            assert ec.griffe(qs, neu)
neu, f = ec.frei_aus(qs, dict(form="komplex", umriss=[[s, d + 2.0] for s, d in um]))
assert neu is None and "hinter dem Teilende" in f
neu, f = ec.frei_aus(qs, dict(form="komplex", umriss=[[0, 0], [20, 5], None, [40, 5], [60, 0]]))
assert neu and len(neu["kontur"]["punkte"]) == 4, neu
assert ec.frei_aus(qs, dict(winkel=30))[0] is None
qs = qs_von(PROFILE[0])
e = dict(kontur=dict(typ=ek.FREI_S, punkte=[[0, 0], [40, 10], [80, 0]]))
k2 = ec.punkt_eingefuegt(qs, e, 20.0)
assert len(k2["punkte"]) == 4 and k2["punkte"][1] == [20.0, 5.0], k2


def gleich(k_a, k_b):
    ua, ub = ek.umriss(qs, k_a), ek.umriss(qs, k_b)
    return max(abs(ec._d_bei(ua, qs.umfang * i / 997, qs.umfang) - ec._d_bei(ub, qs.umfang * i / 997, qs.umfang))
               for i in range(997))


assert gleich(e["kontur"], k2) < 1e-3
k3 = ec.punkt_geloescht(dict(kontur=k2), 1)
assert k3["punkte"] == [[0, 0], [40, 10], [80, 0]] or k3["punkte"] == [[0.0, 0.0], [40.0, 10.0], [80.0, 0.0]], k3
assert ec.punkt_geloescht(dict(kontur=dict(typ=ek.FREI_S, punkte=[[0, 0], [40, 10]])), 0) is None
e = dict(kontur=dict(typ=ek.FREI, punkte=[[-10, 0], [0, 8], [10, 0]]))
g = [x for x in ec.griffe(qs, e) if x["feld"] == "punkt"]
k4 = ec.punkt_eingefuegt(qs, e, (g[0]["s"] + g[1]["s"]) / 2)
assert len(k4["punkte"]) == 4
assert gleich(e["kontur"], k4) < 1e-3
# Codex #929: offenes Profil – beide Schenkelenden bleiben eigene Punkte (kein Rücklauf zum ersten Punkt)
qu = qs_von(dict(form="U-Profil", a=60, b=30, wand=4))
Uu = qu.umfang
assert sk._offen(qu)
schief = [[0, 0], [Uu / 2, 3], [Uu, 8]]                  # freie Schenkelenden mit verschiedener Tiefe
neu, ab = ec.frei_aus(qu, dict(form="komplex", umriss=schief))
assert neu and ab <= 0.01, (neu, ab)
um_u = ek.umriss(qu, neu["kontur"])
soll = 8 - 5 * 0.5 / (Uu / 2)                            # linear zwischen (U/2, 3) und (U, 8)
assert abs(ec._d_bei(um_u, Uu - 0.5, Uu) - soll) < 0.02, (ec._d_bei(um_u, Uu - 0.5, Uu), soll)
# Naht: am geschlossenen Rohr zählt der Abschnitt letzter -> erster Punkt, am offenen nicht
qk = qs_von(PROFILE[0])
ek_n = dict(kontur=dict(typ=ek.FREI_S, punkte=[[10, 0], [qk.umfang / 2, 6], [qk.umfang - 10, 0]]))
pk_n = sorted((p[0], p) for p in ek_n["kontur"]["punkte"])
assert abs(ec.naht_paar(qk, ek_n, pk_n)[2] - 0.0) < 1e-6
assert ec.naht_paar(qu, ek_n, pk_n) is None
k_n = ec.punkt_eingefuegt(qk, ek_n, ec.naht_paar(qk, ek_n, pk_n)[2])
assert k_n and len(k_n["punkte"]) == 4 and k_n["punkte"][0][0] == 0.0, k_n
ok("K3 In Freiform-Ende umwandeln (gemessen, offen mit Lücke, jede Endkontur) bis 0,01 mm, verschoben abgelehnt; "
   "Punkt einfügen ohne Formänderung, löschen (2 bleiben)")

# ------------------------------------------------------------------ K4 B4 T-Profil
for form, spruenge in (("T-Profil", 1), ("I-/H-Träger", 2)):
    qs = qs_von(dict(form=form, a=60, b=60, wand=7))
    sp = sk._streifen_spruenge(qs)
    assert len(sp) == spruenge, sp
    for ach in sw.ACHSEN:
        li = sk.ende_abwicklung(qs, dict(winkel=30, achse=ach))
        for s0 in sp:
            a_ = [p for p in li if s0 - 1e-5 < p[0] < s0 + 1e-5]
            assert len(a_) >= 2, (form, ach, a_)
            vor, nach = max(p for p in li if p[0] < s0), min(p for p in li if p[0] > s0)
            assert nach[0] - vor[0] < 1e-5, "Stufe senkrecht, keine schräge Linie über den Rand"
for prof in PROFILE + (dict(form="L-Profil", a=60, b=60, wand=5), dict(form="U-Profil", a=60, b=30, wand=4),
                       dict(form="C-Profil", a=60, b=30, wand=3)):
    qs = qs_von(prof)
    assert sk._streifen_spruenge(qs) == []
    assert len(sk.ende_abwicklung(qs, dict(winkel=30))) == 121, prof
ok("K4 B4: T-Profil/I-Träger Flansch–Steg als Stufe, Kastenrohr/Rundrohr/L/U/C unverändert (121 Punkte)")

# ------------------------------------------------------------------ Oberfläche
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import editor_griffe  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
kx = db.kontext()
KERBE = dict(typ=ek.V_KERBE, tiefe=10, breite=20)
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0, kontur=KERBE), b=dict(winkel=30),
               konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=250, seite="oben")])
p = dict(profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=500, stueck=10, technik=json.dumps(technik))


def warten():
    for _ in range(5):
        app.processEvents()
    QTest.qWait(200)                    # Rückgängig-Schritt kommt nach kurzer Ruhe (teile_editor.zeitgeber)
    for _ in range(60):
        r_ = getattr(globals().get("d"), "editor", None)
        if r_ is None or not r_.zeitgeber.isActive():
            break
        QTest.qWait(50)


d = SchneidwegDialog(None, p, kx.profile["QR 40x40x3"], dict(maschine="T11", stange=6000), kx, db.tabellen(), db)
ed = d.editor
d.resize(1600, 1000)
d.show()
warten()
assert d.eingaben()["a"].get("kontur") == KERBE, d.eingaben()["a"]
ed.abwicklung_knopf.click()
warten()
f = ed.abwicklung_fenster
f.resize(1400, 700)
b = f.bild
b.zeigen(d.eingaben())
b.grab()
ga = [x for x in b._end_griffe if x[1] == "a"]
gb = [x for x in b._end_griffe if x[1] == "b"]
assert {x[2]["feld"] for x in ga} == {"tiefe", "breite", "versatz"}, [x[2]["feld"] for x in ga]
assert [x[2]["feld"] for x in gb] == ["winkel"], gb
gt = next(x for x in ga if x[2]["feld"] == "tiefe")
s = b.massstab()
schritte = ed.verlauf.count()
QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, gt[0].toPoint())
ziel = QPointF(gt[0].x() + 4.0 * s, gt[0].y())
QTest.mouseMove(b, ziel.toPoint())
warten()
assert "Tiefe t" in b.live, b.live
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, ziel.toPoint())
warten()
assert d.eingaben()["a"]["kontur"]["tiefe"] == 14.0, d.eingaben()["a"]
assert ed.verlauf.count() == schritte + 1, (ed.verlauf.count(), schritte)
ed.verlauf.undo()
warten()
assert d.eingaben()["a"]["kontur"]["tiefe"] == 10, d.eingaben()["a"]
ed.verlauf.redo()
warten()
# Gehrung an Ende B: Griff 10 mm weiter ins Teil (nach links)
b.zeigen(d.eingaben())
b.grab()
gw = next(x for x in b._end_griffe if x[1] == "b")
w0 = gw[2]["wert"]
ziel = QPointF(gw[0].x() - 10.0 * s, gw[0].y())
QTest.mousePress(b, Qt.LeftButton, Qt.NoModifier, gw[0].toPoint())
QTest.mouseMove(b, ziel.toPoint())
warten()
assert "Gehrung" in b.live, b.live
QTest.mouseRelease(b, Qt.LeftButton, Qt.NoModifier, ziel.toPoint())
warten()
soll = ec.winkel_fangen(math.degrees(math.atan2(math.tan(math.radians(w0)) * gw[2]["abstand"] + 10.0,
                                                gw[2]["abstand"])))
assert abs(d.winkel["b"].value() - soll) < 1e-9, (d.winkel["b"].value(), soll)
# Ende A in Freiform-Ende umwandeln, Punkt löschen und einfügen
b.zeigen(d.eingaben())
ab, fehler = b.frei_umwandeln("a")
warten()
assert not fehler and ab <= 0.01 and d.eingaben()["a"]["kontur"]["typ"] == ek.FREI_S, (ab, fehler)
b.zeigen(d.eingaben())
b.grab()
pkt = [x for x in b._end_griffe if x[1] == "a" and x[2]["feld"] == "punkt"]
n0 = len(pkt)
assert n0 >= 3, pkt
QTest.mouseClick(b, Qt.RightButton, Qt.NoModifier, pkt[1][0].toPoint())
warten()
assert ec.punkte_anzahl(d.eingaben()["a"]) == n0 - 1
b.zeigen(d.eingaben())
b.grab()
pkt = sorted((x for x in b._end_griffe if x[1] == "a" and x[2]["feld"] == "punkt"), key=lambda x: x[2]["s"])
mitte = (pkt[0][0] + pkt[1][0]) / 2
QTest.mouseDClick(b, Qt.LeftButton, Qt.NoModifier, mitte.toPoint())
warten()
assert ec.punkte_anzahl(d.eingaben()["a"]) == n0, d.eingaben()["a"]
ok("E1 Abwicklung: Tiefe ziehen (ein Schritt, Maß am Mauszeiger), Gehrung am Griff, Umwandeln, Punkt löschen "
   "(Rechtsklick) und einfügen (Doppelklick)")

# ------------------------------------------------------------------ E2 3D
d.endkontur("a", dict(KERBE))
warten()
a = d.ansicht3d.ansicht
w = ed.werkzeug
ed.modus_setzen("3D")
warten()
ed.waehlen("ende:a")
a.grab()
g3 = [x for x in w._griffe if x["art"] == "ende_k" and x["seite"] == "a"]
assert {x["griff"]["feld"] for x in g3} == {"tiefe", "breite", "versatz"}, [x["griff"]["feld"] for x in g3]
gt = next(x for x in g3 if x["griff"]["feld"] == "tiefe")
assert w.treffer(gt["punkt"]) is gt
schritte = ed.verlauf.count()
assert w.druck(gt["punkt"], Qt.LeftButton) and ed._still
w.ziehen(gt["punkt"] + gt["ed"] * 3.0)
assert "Tiefe t" in w.live, w.live
w.loslassen()
assert d.eingaben()["a"]["kontur"]["tiefe"] == 13.0, d.eingaben()["a"]
assert ed.verlauf.count() == schritte + 1 and not ed._still
m = editor_griffe.menue_bauen(ed, "ende:a", None, d)
texte = [x.text() for x in m.actions()]
assert "In Freiform-Ende umwandeln" in texte, texte
next(x for x in m.actions() if x.text() == "In Freiform-Ende umwandeln").trigger()
warten()
assert d.eingaben()["a"]["kontur"]["typ"] == ek.FREI_S
ed.waehlen("ende:a")
a.grab()
pk3 = sorted((x for x in w._griffe if x["art"] == "ende_k" and x["griff"]["feld"] == "punkt"),
             key=lambda x: x["griff"]["s"])
n0 = len(pk3)
m = editor_griffe.menue_bauen(ed, "ende:a", pk3[1]["punkt"], d)
eintrag = next(x for x in m.actions() if x.text().endswith("löschen") and x.text().startswith("Punkt"))
eintrag.trigger()
warten()
assert ec.punkte_anzahl(d.eingaben()["a"]) == n0 - 1
ed.waehlen("ende:a")
a.grab()
pk3 = sorted((x for x in w._griffe if x["art"] == "ende_k" and x["griff"]["feld"] == "punkt"),
             key=lambda x: x["griff"]["s"])
g0, g1 = max(zip(pk3, pk3[1:]), key=lambda x: math.dist(x[0]["punkt"].toTuple(), x[1]["punkt"].toTuple()))
mitte = (g0["punkt"] + g1["punkt"]) / 2
assert w.ende_punkt_einfuegen(mitte)     # Doppelklick ohne Griff darunter (offscreen ist das Bild sehr klein)
warten()
assert ec.punkte_anzahl(d.eingaben()["a"]) == n0
ok("E2 3D: Griffe an der Endkontur, Tiefe ziehen (ein Schritt), Menü Umwandeln und Punkt löschen, Doppelklick "
   "fügt ein")
d.reject()
print("Alles in Ordnung.")
