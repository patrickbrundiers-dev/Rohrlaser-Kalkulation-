"""Abwicklungskern gegen mathematische Sollwerte (Auftrag Abwicklungskern Geschwindigkeit/Genauigkeit, Patrick
01.12.2026, Abschnitte 3.1, 15 und 19.3).

Die Prüfbasis (tests/daten/abwicklungskern_soll.json) vergleicht mit alten Programmausgaben. Diese Tests rechnen
dagegen mit Formeln, die unabhängig vom Programm stimmen:

G1 Rundrohr Ø40×2, gerade Enden: Länge, Querschnitt π(R² − r²), Schnittlänge je Ende = Umfang 2πR.
G2 Radiale Bohrungen Ø8 an bekannten Winkeln: Kantenlänge auf der Außenhaut (Schnitt zweier Zylinder, numerisch
   integriert) = Summe der STEP-Kanten (Bilanz); 2D-Schnittlänge = dreid.bohrung_2d_rundrohr; Lage z exakt;
   Umfangsposition u = R · Winkel (Abbildung u = R·θ, v = z) und Abstand zweier Bohrungen am Umfang = R · Δθ.
G3 Quadratrohr 40×3 scharfkantig, Ende B Gehrung 45°: Schnittlänge = 2 · 40 + 2 · 40 · √2, Ende A = 4 · 40.
G4 Rechteckrohr 60×40×3 scharfkantig, Bohrung Mitte breite Seite: Umfangsposition auf der Seitenmitte (0 oder
   halber Umfang 100 mm), Seite 0°/180°.
G5 Starre Drehung und Verschiebung (drei Lagen, bis 5 m vom Ursprung): Profil, Maße, Querschnitt, Schneidweg, Enden
   und Konturen bleiben gleich (Rundungsrauschen bis 1e-6 mm), Abstände der Bohrungen am Umfang bleiben gleich.
G7 Naht und Freiform (Entscheidungen Patrick 01.12.2026): Bohrung genau auf 0° liegt bei u = 0 (nicht beim Umfang);
   Freiform-Rundrohr R02 (RR42,4×2 als B-Spline) hat in jeder Lage den Querschnitt π(21,2² − 19,2²).
G6 Tempo bitgleich: Fläche/Volumen je Shape nur einmal (Ablage liefert genau den gerechneten Wert, eine andere
   Orientierung zählt als anderes Shape), Endwertung je lok einmal, Zähler für Schnitte und Boolesche Operationen.

Aufruf: python tests/test_abwicklung_analytisch.py
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung"), str(HIER)]

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec  # noqa: E402

import erzeuge_testteile as et  # noqa: E402
import step_abwicklungskern as ak  # noqa: E402
import step_geometrie as g  # noqa: E402
from rohrlaser import dreid  # noqa: E402

ak.modus_setzen("an")
g.ENDE_A = "datei"


def ok(text):
    print("OK  " + text)


def nah(a, b, tol, was):
    assert abs(a - b) <= tol, f"{was}: {a!r} statt {b!r} (Toleranz {tol})"


def kante_zylinder_zylinder(R, r, n=200000):
    """Länge der Schnittkurve eines Zylinders Radius r (radial, Achse quer) mit dem Rohrmantel Radius R: Punkte
    (x, y, z) = (√(R² − (r sin φ)²), r sin φ, r cos φ), Mittelpunktregel über φ (glatt und periodisch: sehr genau)."""
    lg, dt = 0.0, 2 * math.pi / n
    for i in range(n):
        f = (i + 0.5) * dt
        y = r * math.sin(f)
        dy, dz = r * math.cos(f), -r * math.sin(f)
        dx = -y * dy / math.sqrt(R * R - y * y)
        lg += math.sqrt(dx * dx + dy * dy + dz * dz) * dt
    return lg


def messen(shape, name="analytisch"):
    return g.analysiere(shape, name)


def bohrungen(t):
    return sorted((k for k in t.konturen_liste if k.get("art") == "Bohrung"), key=lambda k: k["z"])


# G1/G2: Rundrohr Ø40 × 2 × 300 mit vier radialen Bohrungen Ø8 bei 0°, 37°, 123,4°, 250° (z = 50, 100, 150, 200)
R, WAND, L, D = 20.0, 2.0, 300.0, 8.0
WINKEL = (0.0, 37.0, 123.4, 250.0)
rohr = et.rundrohr(2 * R, WAND, L)
glatt = messen(rohr)
assert glatt.profilform == "Rundrohr", glatt.profilform
nah(glatt.laenge, L, 1e-5, "Länge")
nah(glatt.flaeche, math.pi * (R * R - (R - WAND) ** 2), 1e-6 * glatt.flaeche, "Querschnitt")
nah(glatt.ende_a, 2 * math.pi * R, 1e-6, "Ende A = Umfang")
nah(glatt.ende_b, 2 * math.pi * R, 1e-6, "Ende B = Umfang")
nah(glatt.schneidweg, 4 * math.pi * R, 1e-6, "Schneidweg gerades Rohr")
ok("G1 Rundrohr Ø40×2: Länge, Querschnitt π(R²−r²), Schnittlänge je Ende 2πR")

for i, w in enumerate(WINKEL):
    d = (math.sin(math.radians(w)), math.cos(math.radians(w)), 0.0)
    rohr = et.cut(rohr, et.zylinder((0, 0, 50 + 50 * i), d, D, 30))
t = messen(rohr)
b = bohrungen(t)
assert len(b) == 4 and t.konturen == 6, (len(b), t.konturen)
k3d = kante_zylinder_zylinder(R, D / 2)
nah(t.bilanz["laenge_kanten"], 4 * math.pi * R + 4 * k3d, 2e-3, "Summe der STEP-Kanten (Bilanz)")
assert t.bilanz["ok"], t.bilanz
soll_2d = dreid.bohrung_2d_rundrohr(D, 2 * R, WAND, schritte=20000)
for k in b:
    nah(k["schnittlaenge"], round(soll_2d, 2), 0.011, "2D-Schnittlänge Bohrung")
    nah(k["durchmesser"], D, 1e-3, "Bohrungs-Ø")
for i, k in enumerate(b):
    nah(k["z"], 50 + 50 * i, 0.01, "Lage z")
    # Abbildung u = R · θ (θ = gemessener Umfangswinkel); Naht: u = 0 und u = Umfang sind dieselbe Stelle
    u_soll = math.radians(k["winkel"]) * R
    du = (k["u"] - u_soll + math.pi * R) % (2 * math.pi * R) - math.pi * R
    nah(du, 0.0, 0.015, f"u = R·θ (Bohrung {i + 1})")
for i in range(1, 4):
    soll = math.radians((WINKEL[0] - WINKEL[i]) % 360) * R       # gemessen rechtsdrehend zur Achse A→B
    ist = (b[i]["u"] - b[0]["u"]) % (2 * math.pi * R)
    nah(min(abs(ist - soll), 2 * math.pi * R - abs(ist - soll)), 0.0, 0.021, f"Abstand am Umfang Bohrung 1→{i + 1}")      # zwei Rundungen 0,01
assert b[0]["winkel"] in (0.0, 360.0) and b[0]["u"] < 0.02, (b[0]["winkel"], b[0]["u"])      # G7 Naht
ok(f"G2 radiale Bohrungen: STEP-Kanten = 4·2πR + 4·{k3d:.5f} (Zylinder∩Zylinder), 2D {soll_2d:.3f}, "
   "z exakt, u = R·θ, Abstände R·Δθ")
rund_mit_bohrungen = (rohr, t)

# G3: Quadratrohr 40 × 3 scharfkantig, Ende B Gehrung 45° (Ebene um Y gekippt)
qr = et.gehrung(et.kastenrohr(40, 40, 3, 600, 0), 500, 45)      # Ebene z = 500 + x: ganz im Rohr
t = messen(qr)
assert t.profilform in ("Quadratrohr", "Rechteckrohr"), t.profilform
enden = sorted([t.ende_a, t.ende_b])
nah(enden[0], 160.0, 1e-4, "gerades Ende 4 · 40")
nah(enden[1], 80 + 80 * math.sqrt(2), 1e-4, "Gehrung 45°: 2·40 + 2·40·√2")
ok(f"G3 Quadratrohr 40×3 Gehrung 45°: Schnittlängen {enden[0]:.4f} / {enden[1]:.4f} (Soll 160 / "
   f"{80 + 80 * math.sqrt(2):.4f})")
qr_gehrung = (qr, t)

# G4: Rechteckrohr 60 × 40 × 3 scharfkantig, Bohrung Ø10 mittig auf der breiten Seite (y = +20)
re = et.bohrung_quer(et.kastenrohr(60, 40, 3, 400, 0), 10, 200, achse=(0, 1, 0))
t = messen(re)
assert t.profilform == "Rechteckrohr" and (t.abm_a, t.abm_b) == (60.0, 40.0), (t.profilform, t.abm_a, t.abm_b)
b = bohrungen(t)
assert len(b) == 2, b         # durch beide breiten Seiten
for k in b:
    assert k["seite"] in ("0°", "180°"), k["seite"]
    u = k["u"] % 200.0
    nah(min(u, abs(u - 100.0), 200.0 - u), 0.0, 0.01, "u auf der Seitenmitte (0 bzw. halber Umfang)")
    nah(k["z"], 200.0, 0.01, "Lage z")
assert {k["seite"] for k in b} == {"0°", "180°"}
ok("G4 Rechteckrohr 60×40×3: Bohrung Seitenmitte bei u = 0 / 100 mm (Umfang 200), Seiten 0°/180°")


# G5: starre Drehung + Verschiebung: gleiche Messung
def kern(t):
    ks = sorted((("Ende" if str(k.get("art", "")).startswith("Ende") else k.get("art", "")),
                 round(k.get("schnittlaenge") or 0.0, 2)) for k in t.konturen_liste)
    return dict(profil=t.profilform, a=t.abm_a, b=t.abm_b, s=t.wandstaerke, fl=t.flaeche, l=t.laenge,
                sw=t.schneidweg, n=t.konturen, enden=sorted([t.ende_a, t.ende_b]), innen=t.innen, ks=ks)


def vergleich(a, b, was):
    for k, x in a.items():
        y = b[k]
        if isinstance(x, float):
            nah(y, x, 1e-6 * max(1.0, abs(x)), f"{was} {k}")
        elif k == "enden":
            for p, q in zip(x, y):
                nah(q, p, 1e-6 * max(1.0, p), f"{was} {k}")
        else:
            assert x == y, f"{was} {k}: {x!r} != {y!r}"


LAGEN = (((1, 1, 0), 33.0, (0, 0, 0)), ((0.3, -0.7, 0.65), 141.0, (1234.5, -987.25, 4321.0)),
         ((-0.2, 0.9, -0.4), 271.5, (-5000.0, 2500.0, -750.0)))
UMFANG = 2 * math.pi * R


def abstaende(t):
    """Abstände aller Bohrungspaare am Umfang (kürzerer Weg) und längs: unabhängig von Bezugsrichtung, Drehsinn und
    davon, welches Ende Ende A ist."""
    b = bohrungen(t)
    out = []
    for i in range(len(b)):
        for j in range(i + 1, len(b)):
            du = abs(b[i]["u"] - b[j]["u"]) % UMFANG
            out.append((round(abs(b[i]["z"] - b[j]["z"]), 2), round(min(du, UMFANG - du), 2)))
    return sorted(out)


for name, (shape, t0) in (("Rundrohr mit Bohrungen", rund_mit_bohrungen), ("Quadratrohr Gehrung", qr_gehrung)):
    a = kern(t0)
    abst0 = abstaende(t0)
    for achse, grad, versatz in LAGEN:
        tr = gp_Trsf()
        tr.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*achse)), math.radians(grad))
        tv = gp_Trsf()
        tv.SetTranslation(gp_Vec(*versatz))
        t1 = messen(BRepBuilderAPI_Transform(shape, tv.Multiplied(tr), True).Shape())
        vergleich(a, kern(t1), f"{name}, gedreht {grad}°")
        for (z0, u0), (z1, u1) in zip(abst0, abstaende(t1)):
            nah(z1, z0, 0.011, f"{name} Abstand längs")
            nah(u1, u0, 0.021, f"{name} Abstand am Umfang")
ok("G5 Drehung/Verschiebung (3 Lagen, bis 5 m): Profil, Maße, Querschnitt, Schneidweg, Enden, Konturen gleich")

# G6: Ablage und Zähler
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox  # noqa: E402
from OCP.TopAbs import TopAbs_FACE  # noqa: E402

g.ZAEHLER.clear()
g._EIGENSCHAFTEN.clear()
kiste = BRepPrimAPI_MakeBox(10.0, 20.0, 30.0).Shape()
f0 = g._liste(kiste, TopAbs_FACE)[0]
a1 = g._flaeche(f0)
assert a1 == g._flaeche_rechnen(f0) and g.ZAEHLER.get("ablage_treffer", 0) == 0
assert g._flaeche(f0) == a1 and g.ZAEHLER["ablage_treffer"] == 1
assert g._flaeche(f0.Reversed()) == a1 and g.ZAEHLER["ablage_treffer"] == 1      # andere Orientierung: neu gerechnet
assert g._volumen(kiste) == 6000.0 == g._volumen(kiste) and g.ZAEHLER["ablage_treffer"] == 2
lok = kiste
w1 = g.ende_a_wertung(lok, 0.0, 30.0)
n0 = g.ZAEHLER["ablage_treffer"]
assert g.ende_a_wertung(lok, 0.0, 30.0) is w1 and g.ZAEHLER["ablage_treffer"] == n0 + 1
assert g.ende_a_wertung(lok, 0.0, 29.0) == g._ende_a_wertung(lok, 0.0, 29.0)
g._schnitt(kiste, 15.0)
assert g.ZAEHLER["schnitte"] == 1 and g.ZAEHLER["schnitte_s"] > 0
ok("G6 Ablage Fläche/Volumen/Endwertung bitgleich, Zähler Schnitte")

# G7: Freiform-Rundrohr in mehreren Lagen
r02 = g.lies_step(str(HIER / "step_regression" / "R02_RR42-4x2_L1000_Freiform.step"))[0]
soll = math.pi * (21.2 ** 2 - 19.2 ** 2)
for achse, grad, versatz in ((((0, 0, 1), 0.0, (0, 0, 0)),) + LAGEN[:2]):
    tr = gp_Trsf()
    tr.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*achse)), math.radians(grad))
    tv = gp_Trsf()
    tv.SetTranslation(gp_Vec(*versatz))
    t = messen(BRepBuilderAPI_Transform(r02, tv.Multiplied(tr), True).Shape(), "R02")
    nah(t.flaeche, soll, 0.01, f"Freiform-Querschnitt R02 gedreht {grad}°")
ok(f"G7 Naht: Bohrung auf 0° bei u = 0; Freiform R02 in 3 Lagen Querschnitt {soll:.2f} mm²")
print("Alle Prüfungen bestanden.")
