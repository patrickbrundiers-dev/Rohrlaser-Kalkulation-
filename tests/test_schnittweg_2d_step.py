"""Schnittweg in 2D gegen die STEP (Plan „Jede Kontur im Editor bearbeitbar machen“, Stufe 2 Paket S5, Patrick
16.12.2026): Werkzeug werkzeuge/schnittweg_2d_step.py und die damit gefundenen Fehler der exakten Abwicklung.

Prüft:
- K1 Vergleich (ohne STEP): gleiche Linien = 0 mm; um 0,05 mm verschoben = Befund; Länge je Art; Naht der
  Abwicklung (t läuft um).
- K2 Rundrohr-Bohrung mit Umriss wie STEP (Patrick 16.11.2026): die Abwicklung zeichnet den Schnitt nach der Regel
  innen maßhaltig (Bolzen Ø d passt durch), Länge = analytisch 67,013 mm für Ø 20 in RR 60,3×3 (vorher doppelt
  umgerechnet: 67,51 mm, 0,2 mm zu breit).
- K3 Kreise der exakten Abwicklung fein (KREIS_PUNKTE): Bohrung Ø 10 auf ebener Wand höchstens 0,005 mm neben dem
  Kreis; Ende im Eckradius am echten Ort (rund=True), ohne rund wie bisher (Skizze, Stangenabwicklung bitgleich).
- K4 STEP-Prüfteile (braucht PostgreSQL wie das Programm): Lage und Schnittlänge in 2D gegen die STEP –
  Ausschnitt über die Ecke, Gehrung 30° am QR (vorher 0,64 mm im Eckradius), Bohrung mit Schweißfase (Senkung
  ausgelassen), schräges Langloch (2D an der Innenkante, ausgelassen), Rundrohr-Bohrungen (Regel innen maßhaltig).
  Grenze 0,02 mm / 0,1 %; Rundrohr-Bohrungen mit gemessenem Umriss 0,06 mm (Auflösung des Umrisses aus der Messung,
  Stufe 2 Paket S7).
- K5 offene Profile (S5 Teil 2): die STEP misst sie in eigener Lage, das Werkzeug richtet das Modell wie die
  Gegenprobe aus und zieht nach; gezählt wird nur die Außenfläche (nicht Innenseite und Stirn der Schenkel),
  Flachstahl mit Bohrung nur eine Seite (die Gegenseite deckt sich). U/L/Flachstahl höchstens 0,05 mm (Lage und
  Winkel der Konturen aus dem Import gerundet), Länge 0,1 %. Kantprofil C: Lippen und Biegeradien zeichnet die
  Skizze nicht (Befund bleibt, Paket S7). Flachstahl: Kante der Schmalseite in der Abwicklung nicht quer über den
  Streifen (abwicklung.zug_2d, vorher Schneidfolge in 2D mit Strich von s = 85 auf 0).

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_schnittweg_2d_step.py
"""
import math
import os
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
for p in (WURZEL / "werkzeuge", WURZEL / "programm", WURZEL / "programm" / "step_messung"):
    sys.path.insert(0, str(p))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import schnittweg_2d_step as sw2d  # noqa: E402
from rohrlaser import abwicklung as ab  # noqa: E402
from rohrlaser import schneidweg as sw  # noqa: E402
from rohrlaser import skizze as sk  # noqa: E402


def ok(text):
    print(f"OK     {text}")


# ------------------------------------------------------------------ K1
kreis = [(100 + 5 * math.cos(2 * math.pi * i / 200), 50 + 5 * math.sin(2 * math.pi * i / 200)) for i in range(201)]
ende = [(0.0, 0.0), (0.0, 120.0)]
st = {"K": [kreis], "EA": [ende]}
v = sw2d.vergleich(st, {"K": [kreis], "EA": [ende]}, 120.0)
assert v["lage_max"] < 1e-9 and v["zusatz_max"] < 1e-9 and abs(v["laenge_abw_proz"]) < 1e-9, v
verschoben = [(x + 0.05, t) for x, t in kreis]
v = sw2d.vergleich(st, {"K": [verschoben], "EA": [ende]}, 120.0)
assert abs(v["lage_max"] - 0.05) < 1e-3, v["lage_max"]
b = sw2d.befunde("T", v)
assert len(b) == 1 and "Kontur 1" in b[0] and "0.050 mm" in b[0], b
v = sw2d.vergleich(st, {"K": [kreis], "EA": [[(0.0, 0.0), (0.0, 118.0)]]}, 120.0)
assert any("Ende A: Länge 2D 118.00" in x for x in sw2d.befunde("T", v)), sw2d.befunde("T", v)
# über die Naht: Linie bei t = 119,99 liegt neben t = 0,01 (Umfang 120)
v = sw2d.vergleich({"EA": [[(5.0, 119.99)]]}, {"EA": [[(5.0, 0.01), (6.0, 0.01)]]}, 120.0)
assert v["lage_max"] < 0.03, v
ok("K1 Vergleich: gleich = 0, verschoben = Befund 0,05 mm, Länge je Art, Naht")

# ------------------------------------------------------------------ K2
RR = dict(form="Rundrohr", a=60.3, wand=3)
qs = sk.Querschnitt(RR)
R, ri = qs.r, qs.r - qs.wand
umriss = [[round(10 * math.cos(2 * math.pi * i / 72), 4), round(R * math.asin(10 * math.sin(2 * math.pi * i / 72) / R),
                                                                   4)] for i in range(72)]
soll = 0.0
alt = None
for i in range(20001):          # Rand des radialen Schnitts mit Innenkante Ø 20 in der Draufsicht
    th = 2 * math.pi * i / 20000
    p = (10 * math.cos(th), R * math.asin(10 * math.sin(th) / ri))
    soll += math.dist(alt, p) if alt else 0.0
    alt = p
for mit_umriss in (False, True):
    k = dict(art=sw.BOHRUNG, d=20, x=200, seite=0, anzahl=1)
    if mit_umriss:
        k["umriss"] = umriss
    li = next(x for x in ab.linien(qs, dict(a={}, b={}, konturen=[k]), 400) if x["kennung"].startswith("kontur:"))
    pk = li["punkte"] + li["punkte"][:1]
    lg = sum(math.dist(a, b) for a, b in zip(pk, pk[1:]))
    ts = [t for _, t in pk]
    assert abs(lg - soll) / soll < 0.0005, (mit_umriss, lg, soll)
    assert abs((max(ts) - min(ts)) - 2 * R * math.asin(10 / ri)) < 0.01, (mit_umriss, max(ts) - min(ts))
ok(f"K2 RR-Bohrung Ø20 mit und ohne STEP-Umriss: Abwicklung {lg:.3f} mm = Regel innen maßhaltig {soll:.3f} mm")

# ------------------------------------------------------------------ K3
RE = sw.mit_radius(dict(form="Rechteckrohr", a=60, b=40, wand=3), {})
qs = sk.Querschnitt(RE)
li = next(x for x in ab.linien(qs, dict(a={}, b={}, konturen=[dict(art=sw.BOHRUNG, d=10, x=200, anzahl=1)]), 400)
          if x["kennung"].startswith("kontur:"))
xm = sum(p[0] for p in li["punkte"]) / len(li["punkte"])
tm = sum(p[1] for p in li["punkte"]) / len(li["punkte"])
pk = li["punkte"] + li["punkte"][:1]
abw = max(abs(math.dist((xm, tm), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) - 5) for a, b in zip(pk, pk[1:]))
assert abw < 0.005, abw
QR = sw.mit_radius(dict(form="Quadratrohr", a=40, b=40, wand=3), {})
qs = sk.Querschnitt(QR)
e = dict(winkel=30, achse=sw.ACHSEN[0], d3=True)
scharf, rund = sk.ende_abwicklung(qs, e), sk.ende_abwicklung(qs, e, ab.ENDE_PUNKTE, True)
assert scharf == sk.ende_abwicklung(qs, e, 120, False)
for s, d in rund:
    (u, v_), _ = qs.s_zu_uv(s % qs.umfang)
    u, v_, _ = sk.rund_ort(qs, u, v_)
    assert abs(d - sk.schnitt_x(qs, e, u, v_)) < 1e-9
assert max(abs(d1 - d2) for (_, d1), (_, d2) in zip(scharf, sk.ende_abwicklung(qs, e, 120, True))) > 0.3
ok(f"K3 Kreise fein ({abw:.4f} mm), Ende im Eckradius am echten Ort, ohne rund unverändert")

# ------------------------------------------------------------------ K4
FAELLE = [   # Prüfteil, Grenze Lage [mm], Grenze Länge [%], ausgelassen
    ("step_katalog/GK04_QR40x3_Ausschnitt_ueber_Ecke", 0.02, 0.1, 0),
    ("step_enden_grenzfaelle/E01_QR40x3_Gehrung30_symmetrisch", 0.02, 0.1, 0),
    ("step_katalog/GK05_RE60x40x3_Bohrung_Schweissfase", 0.02, 0.1, 1),
    ("step_sonderkonturen/S08_RR42-4x2_Fischmaul_Langloch", 0.02, 0.1, 1),
    ("step_referenz_konturen/R04_RR60-3x3_Seitenloch20", 0.06, 0.1, 0),
    ("step_konturen/K03_RR42-4x2_Konturen", 0.06, 0.1, 0),
]
for name, g_lage, g_lg, aus in FAELLE:
    erg = sw2d.abgleich(HIER / f"{name}.step")
    assert erg["teile"], (name, erg["nicht_vergleichbar"])
    t = erg["teile"][0]
    assert erg["lage_max"] <= g_lage, (name, erg["lage_max"], erg["befunde"])
    assert abs(erg["laenge_abw_proz"]) <= g_lg, (name, erg["laenge_abw_proz"], erg["befunde"])
    assert t["ausgelassen"] == aus, (name, t["ausgelassen"])
    ok(f"K4 {name.split('/')[1]}: Lage {erg['lage_max']:.3f} mm, Länge {erg['laenge_abw_proz']:+.3f} %")

# ------------------------------------------------------------------ K5
qs = sk.Querschnitt({"form": "Flachstahl", "a": 40, "wand": 5})
zuege = ab.zug_2d(qs, [(20.0, -2.5 + i * 1.25, 0.0) for i in range(5)])
assert abs(sum(math.dist(a, b) for z in zuege for a, b in zip(z, z[1:])) - 5.0) < 1e-6, zuege
qs = sk.Querschnitt({"form": "U-Profil", "a": 50, "b": 30, "wand": 3})
assert ab.zug_2d(qs, [(-15.0, 25.0, 0.0), (15.0, 25.0, 0.0)]) and len(ab.zug_2d(qs, [(-15.0, 25.0, 0.0), (15.0, 25.0, 0.0), (15.0, -25.0, 0.0)])) == 1
OFFENE = [   # Prüfteil, Grenze Lage [mm], Gegenseite (Flachstahl)
    ("step_konturen/K07_U80x40x4_Lage", 0.05, 0),
    ("step_konturen/K08_U80x40x4_Lage_gedreht", 0.05, 0),
    ("step_konturen/K09_L60x40x5_Lage", 0.05, 0),
    ("step_referenz/REF15_U50x30x3_Konturen", 0.05, 0),
    ("step_referenz/REF17_FL40x5_Bohrungen", 0.05, 2),
    ("step_enden_grenzfaelle/E11_L50x50x5_Gehrung45", 0.02, 0),
    ("step_profile/P06_L50x50x5_Radien_L600", 0.02, 0),
]
for name, g_lage, gegen in OFFENE:
    erg = sw2d.abgleich(HIER / f"{name}.step")
    assert erg["teile"], (name, erg["nicht_vergleichbar"])
    t = erg["teile"][0]
    assert erg["lage_max"] <= g_lage and erg["zusatz_max"] <= g_lage, (name, erg["lage_max"], erg["befunde"])
    assert abs(erg["laenge_abw_proz"]) <= 0.1, (name, erg["laenge_abw_proz"], erg["befunde"])
    assert t["gegenseite"] == gegen, (name, t["gegenseite"])
    ok(f"K5 {name.split('/')[1]}: Lage {erg['lage_max']:.3f} mm, Länge {erg['laenge_abw_proz']:+.3f} %")
erg = sw2d.abgleich(HIER / "step_profile/P07_C100x50x20x3_L700.step")
assert erg["lage_max"] <= 0.02 and erg["zusatz_max"] > 1 and erg["befunde"], erg      # Lippen fehlen in 2D (S7)
ok("K5 Kantprofil C: Lippen/Biegeradien nicht in 2D als Befund gemeldet")

from testende import beenden  # noqa: E402
print("Alle Prüfungen bestanden.")
beenden()
