"""Test: Frachtkosten-Optimierung (C-2026-012, Freigabe Patrick 16.12.2026 „Alle Empfehlungen umsetzen“, E1–E5 A).

1. Zwei echte Angebote, auf Zahlen reduziert (nur Stück, Länge, Gewicht, Profil, Grundwerkstoff; keine Kunden-
   oder Artikeldaten): vorher 4 bzw. 12 Europaletten, jetzt 1 bzw. 2 (= Untergrenze), Packlisten geometrisch geprüft.
2. F1/E4 A: Gitterbox, Karton und Aufsetzrahmen werden nie angeboten, wenn ein Teil nicht hineinpasst.
3. F4: Untergrenze je Sendung und Anzeige im Packplan-Editor „N Packstücke, mindestens M nötig“.
4. 150 feste Lohnfertiger-Fälle: Summe der Europaletten höchstens 10 % über der Summe der Untergrenzen, kein
   Prüffehler, kein Teil verloren, je Packstück ein Grundwerkstoff.
Nur synthetische bzw. anonymisierte Zahlen, Richtwert-Ladungsträger aus den Stammdaten-Vorgaben.
"""
import math
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import packplan, paletten  # noqa: E402


def ok(text):
    print("OK    ", text)


EUR = dict(lht_id="EUR", bezeichnung="Europalette 1200 × 800", art="Europalette", laenge=1200, breite=800, hoehe=144,
           eigengewicht=25.0, nutzlast=800.0, max_laenge=3000, stellplaetze=1.0, aktiv="ja", preis=15.0)
EW = dict(lht_id="EW", bezeichnung="Einwegpalette 1200 × 800", art="Einwegpalette", laenge=1200, breite=800,
          hoehe=140, eigengewicht=15.0, nutzlast=800.0, max_laenge=3000, stellplaetze=1.0, aktiv="ja", preis=9.0)
GB = dict(lht_id="GB", bezeichnung="Gitterbox 1240 × 835 × 970", art="Gitterbox", laenge=1240, breite=835, hoehe=970,
          eigengewicht=85.0, nutzlast=1000.0, max_laenge=1200, stellplaetze=1.0, aktiv="ja")
GB_EP = dict(lht_id="GB-EP", bezeichnung="Gitterbox EPAL", art="Gitterbox", laenge=1200, breite=800, hoehe=800,
             eigengewicht=85.0, nutzlast=1500.0, max_laenge=1200, stellplaetze=1.0, aktiv="ja")
EUR_R = dict(lht_id="EUR-R", bezeichnung="Europalette mit Aufsetzrahmen", art="Palette mit Aufsetzrahmen",
             laenge=1160, breite=760, hoehe=144, eigengewicht=25.0, nutzlast=1000.0, max_laenge=1160, stellplaetze=1.0,
             aktiv="ja", rahmen_hoehe=200, rahmen_gewicht=10.0, rahmen_max=5)
K_M = dict(lht_id="K-M", bezeichnung="Karton M 600 × 400 × 400", art="Karton", laenge=600, breite=400, hoehe=400,
           eigengewicht=0.6, nutzlast=19.4, max_laenge=600, aktiv="ja", preis=3.0)
K_R2 = dict(lht_id="K-R2", bezeichnung="Rohrkarton 2000 × 150 × 150", art="Karton", laenge=2000, breite=150,
            hoehe=150, eigengewicht=1.2, nutzlast=30.0, max_laenge=2000, aktiv="ja")
LG = dict(lht_id="LG", bezeichnung="Langgut bis 6,5 m", art="Langgut", laenge=6500, breite=800, hoehe=300,
          eigengewicht=30.0, nutzlast=2000.0, max_laenge=6500, stellplaetze=3.0, aktiv="nein")
LHT = [EUR, EW, GB, GB_EP, EUR_R, K_M, K_R2, LG]
EINST = {"palette_hoehe_gesamt": 1200, "palette_max_brutto": 1500.0, "palette_mischen": "Reste zusammenpacken",
         "palette_fuellgrad": 0.9, "palette_zwischenlage": 0.0, "palette_packkern": "ja", "palette_ueberstand": 50.0,
         "palette_max_teillaenge": 6500, "palette_rand": 0.0, "palette_abstand": 0.0, "palette_sortenrein": "normal",
         "palette_max_artikel": 0, "palette_verschachteln": "ja", "palette_drehen": "ja",
         "palette_modus": "automatisch (beste Variante)"}

R60 = ("Rundrohr", 60.3, None, 2.9)
RE14 = ("Rechteckrohr", 140.0, 40.0, 4.0)
Q150 = ("Quadratrohr", 150.0, None, 8.0)
RE15 = ("Rechteckrohr", 150.0, 100.0, 8.0)
Q80 = ("Quadratrohr", 80.0, None, 8.0)
# (Stück, Länge mm, kg je Stück, Profil) – Angebot A (Supportpaket 16.12.2026: 4 Europaletten statt 1)
ANGEBOT_A = [(1, 280.2, 1.1502, R60), (9, 150.0, 0.5479, R60), (3, 1100.2, 4.5161, R60), (1, 2926.3, 12.0118, R60),
             (1, 2135.2, 8.7645, R60), (1, 1180.3, 4.8449, R60), (25, 1064.5, 4.3695, R60), (6, 4000.0, 16.4191, R60),
             (1, 4030.2, 16.543, R60), (1, 1641.0, 6.7359, R60), (1, 1622.2, 6.6587, R60)]
# Angebot B (Supportpaket 16.12.2026: 12 Europaletten statt 2)
ANGEBOT_B = [(1, 2925.0, 31.5947, RE14), (1, 1285.0, 13.8801, RE14), (1, 1055.0, 11.3957, RE14),
             (1, 1205.0, 13.0159, RE14), (1, 2250.0, 24.3036, RE14), (1, 635.0, 6.859, RE14), (1, 2250.0, 24.3036, RE14),
             (1, 800.0, 8.6413, RE14), (1, 800.0, 8.6413, RE14), (1, 1115.0, 12.0438, RE14),
             (1, 1115.0, 12.0438, RE14), (2, 315.0, 3.4025, RE14), (1, 325.0, 3.5105, RE14), (2, 720.0, 7.7772, RE14),
             (1, 3100.0, 110.5782, Q150), (2, 410.0, 12.0501, RE15), (4, 410.0, 14.6249, Q150),
             (3, 600.0, 17.6342, RE15), (1, 1890.0, 55.5479, RE15), (1, 3100.0, 110.5782, Q150),
             (1, 600.0, 17.6342, RE15), (1, 3100.0, 110.5782, Q150), (1, 3100.0, 110.5782, Q150),
             (3, 3016.0, 54.5486, Q80), (1, 1973.0, 35.6845, Q80), (1, 1469.0, 15.8676, RE14),
             (1, 517.0, 5.5844, RE14), (1, 711.5, 7.6853, RE14), (2, 815.0, 8.8033, RE14), (1, 540.0, 5.8329, RE14),
             (1, 855.0, 9.2354, RE14), (1, 616.6, 6.6603, RE14), (1, 516.5, 5.579, RE14),
             (1, 1890.0, 44.3795, ("Rechteckrohr", 150.0, 100.0, 6.3))]


def ware(zeilen, werkstoff="Stahl"):
    pos = [dict(id=k + 1, pos=(k + 1) * 10, stueck=n, laenge=lg) for k, (n, lg, _, _) in enumerate(zeilen)]
    werte = [dict(gewicht=g, profil_abm=p, grundwerkstoff=werkstoff) for _, _, g, p in zeilen]
    return pos, werte


def gepackt(erg):
    return sum(n for p in erg["paletten"] for _, n in p["inhalt"])


def pruefen(erg, pos, name):
    assert gepackt(erg) == sum(p["stueck"] for p in pos), name
    for p in erg["paletten"]:
        assert "pruefung" in p and not p["pruefung"], (name, p["nr"], p.get("pruefung"))
        lagen = p.get("lagen") or []
        assert all(lg["voll"] for lg in lagen[:-1]), (name, p["nr"], [lg["voll"] for lg in lagen])
        werkstoffe = {erg["stuecke"][k]["werkstoff"] for k, _ in p["inhalt"]}
        assert len(werkstoffe) == 1, (name, werkstoffe)


# ------------------------------------------------------------------ 1. die beiden Angebote
for name, zeilen, soll in (("A", ANGEBOT_A, 1), ("B", ANGEBOT_B, 2)):
    pos, werte = ware(zeilen)
    erg = paletten.packen(pos, werte, LHT, "EUR", "LG", EINST)
    assert erg["je_lht"] == {"EUR": soll} and erg["untergrenze"] == soll, (name, erg["je_lht"], erg["untergrenze"])
    pruefen(erg, pos, name)
    ok(f"Angebot {name}: {soll} Europalette(n) (vorher {4 if name == 'A' else 12}), gleich der Untergrenze, "
       "Packliste geometrisch geprüft, neue Lagen nur auf tragfähigen Lagen")

# ------------------------------------------------------------------ 2. F1: Ladungsträger nur, wenn alles passt
pos, werte = ware(ANGEBOT_A)
v = paletten.guenstigste(pos, werte, LHT, "EUR", "LG", EINST, lambda lht: 10.0 * sum(x["anzahl"] for x in lht))
ids = [x["std_id"] for x in v]
assert ids and not {"GB", "GB-EP", "EUR-R", "K-M", "K-R2"} & set(ids), ids
assert {"EUR", "EW"} <= set(ids), ids
kurz = [(5, 900.0, 3.7, R60), (10, 400.0, 1.6, R60)]
pos_k, werte_k = ware(kurz)
v = paletten.guenstigste(pos_k, werte_k, LHT, "EUR", "LG", EINST, lambda lht: 10.0 * sum(x["anzahl"] for x in lht))
assert {"GB", "GB-EP", "EUR-R"} <= {x["std_id"] for x in v}, [x["std_id"] for x in v]
st = paletten.packstuecke(pos, werte)
assert paletten.passt_nicht(st, GB) and not paletten.passt_nicht(st, EUR)
z, h = paletten.traeger_waehlen((4030.2, 60.3, 60.3), GB, None)
assert "passt nicht in Gitterbox" in (h or ""), h
ok("Gitterbox, Aufsetzrahmen und Karton nie mit Teilen, die nicht hineinpassen (4.030 mm); kurze Teile weiter "
   "in Gitterbox möglich; ohne Langgut Hinweis „passt nicht in …, Sonderladung prüfen“")

# ------------------------------------------------------------------ 3. Untergrenze und Anzeige im Editor
schwer = [(40, 1000.0, 24.0, Q150)]                # 960 kg -> mindestens 2 Europaletten (800 kg)
pos_s, werte_s = ware(schwer)
assert packplan.untergrenze(pos_s, werte_s, LHT, "EUR", EINST) == 2
assert packplan.untergrenze(pos_s, werte_s, LHT, None, EINST) is None
gemischt = ware(kurz)[0], ware(kurz)[1]
werte_m = [dict(w, grundwerkstoff=g) for w, g in zip(gemischt[1], ("Stahl", "Edelstahl"))]
assert packplan.untergrenze(gemischt[0], werte_m, LHT, "EUR", EINST) == 2     # je Grundwerkstoff ein Packstück

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser.packplan_editor import PackplanDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
pos, werte = ware(ANGEBOT_A)
erg = paletten.packen(pos, werte, LHT, "EUR", "LG", EINST)
plan = packplan.aus_packliste(erg, pos, werte, EINST, LHT)
plan = packplan.ausfuehren(plan, "neues_packstueck", (pos, werte), LHT, EINST, lht_id="EUR")
plan = packplan.ausfuehren(plan, "verschieben", (pos, werte), LHT, EINST, pos_id=7, stueck=10,
                           von=plan["packstuecke"][0]["id"], nach=plan["packstuecke"][1]["id"])
d = PackplanDialog(None, plan, (pos, werte), LHT, EINST, "EUR", "LG", stumm=True)
assert "2 Packstücke, " in d.fracht.text() and "mindestens 1 nötig" in d.fracht.text(), d.fracht.text()
ok("Untergrenze je Sendung (Gewicht und Volumen je Grundwerkstoff); Packplan-Editor zeigt "
   "„2 Packstücke, mindestens 1 nötig“ hervorgehoben")

# ------------------------------------------------------------------ 4. 150 Lohnfertiger-Fälle
FORMEN = [("Quadratrohr", 40, 40, 3), ("Quadratrohr", 60, 60, 3), ("Quadratrohr", 80, 80, 4),
          ("Rechteckrohr", 60, 40, 3), ("Rechteckrohr", 80, 40, 3), ("Rechteckrohr", 100, 50, 4),
          ("Rechteckrohr", 140, 40, 4), ("Rundrohr", 33.7, 33.7, 2.6), ("Rundrohr", 48.3, 48.3, 2.9),
          ("Rundrohr", 60.3, 60.3, 2.9), ("Quadratrohr", 150, 150, 8)]


def kg(f, lg):
    t, a, b, w = f
    return round((math.pi * a if t == "Rundrohr" else 2 * (a + b)) * w * lg * 7.85e-6, 3)


def fall(rnd):
    zeilen = []
    for _ in range(rnd.choice([3, 5, 8, 12, 20, 35])):
        f = rnd.choice(FORMEN)
        lg = rnd.choice([150, 300, 500, 700, 900, 1100, 1400, 1800, 2300, 2900])
        zeilen.append((rnd.choice([1, 1, 1, 2, 2, 3, 5, 10, 25]), float(lg), kg(f, lg), f))
    return ware(zeilen)


rnd = random.Random(7)
summe = grenze = 0
for k in range(150):
    pos, werte = fall(rnd)
    erg = paletten.packen(pos, werte, LHT, "EUR", "LG", EINST)
    pruefen(erg, pos, f"Fall {k}")
    assert erg["anzahl"] >= erg["untergrenze"], (k, erg["anzahl"], erg["untergrenze"])
    summe += erg["anzahl"]
    grenze += erg["untergrenze"]
assert summe <= 1.10 * grenze, (summe, grenze)
ok(f"150 Lohnfertiger-Fälle: {summe} Europaletten bei Untergrenze {grenze} ({(summe / grenze - 1) * 100:.1f} % "
   "darüber, Ziel höchstens 10 %; vorher 581), alle geprüft, kein Teil verloren, je Packstück ein Grundwerkstoff")

print("OK: Frachtkosten-Optimierung (C-2026-012)")
