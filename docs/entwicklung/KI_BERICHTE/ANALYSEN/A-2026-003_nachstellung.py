"""Nachstellung der Befunde aus A-2026-003 (Frachtkosten / Packvorschlag). Nur lesend: ändert nichts am Programm.

Start aus dem Repository-Wurzelordner:  python3 docs/entwicklung/KI_BERICHTE/ANALYSEN/A-2026-003_nachstellung.py
Synthetische Teile (keine Kundendaten). Jede Zeile „BEFUND …“ zeigt das heutige Verhalten (main 43670a2, 0.9.618).
"""
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "programm"))

from rohrlaser import paletten  # noqa: E402

EUR = dict(lht_id="EUR", bezeichnung="Europalette", art="Palette", laenge=1200, breite=800, hoehe=144,
           eigengewicht=25, nutzlast=1000, max_laenge=1160, aktiv="ja")
LG = dict(lht_id="LG", bezeichnung="Langgut", art="Langgut", laenge=6000, breite=800, hoehe=100, eigengewicht=40,
          nutzlast=2000, max_laenge=7000, aktiv="ja")
GB = dict(lht_id="GB", bezeichnung="Gitterbox", art="Gitterbox", laenge=1200, breite=800, hoehe=800, eigengewicht=70,
          nutzlast=1500, aktiv="ja")
K3 = {"palette_packkern": "ja"}          # Vorgabe der Einstellung seit 25.11.2026


def pos(nr, form, a, b, w, laenge, n, kg, ws="Stahl"):
    return (dict(id=nr, pos=nr * 10, artikel=f"A{nr}", stueck=n, laenge=laenge),
            dict(gewicht=kg, profil_abm=(form, a, b, w), grundwerkstoff=ws))


def packen(teile, einst=None, std="EUR", lg=None, lz=(EUR, LG)):
    return paletten.packen([t[0] for t in teile], [t[1] for t in teile], list(lz), std, lg, dict(K3, **(einst or {})))


def kurz(r):
    return [(p["nr"], p["bezeichnung"], [n for _, n in p["inhalt"]], round(p["brutto"])) for p in r["paletten"]]


def summe(r):
    out = {}
    for p in r["paletten"]:
        for k, n in p["inhalt"]:
            out[k] = out.get(k, 0) + n
    return out


# K1: 6-m-Rohre mit Packkern 3.0 auf der Europalette statt Langgut
t = [pos(1, "Rechteckrohr", 60, 40, 3, 6000, 30, 27.0)]
r = packen(t, lg="LG")
alt = paletten.packen([x[0] for x in t], [x[1] for x in t], [EUR, LG], "EUR", "LG", {})
print("K1 Packkern 3.0:", kurz(r), "Außenmaß", r["paletten"][0]["aussen"], "Hinweise", r["hinweise"])
print("K1 alte Lagenrechnung:", kurz(alt))
assert r["paletten"][0]["lht_id"] == "EUR" and alt["paletten"][0]["lht_id"] == "LG" and not r["hinweise"]
print("BEFUND K1 bestätigt: 6.000-mm-Teile auf Europalette (6.000 × 800 mm), Langgut übergangen, kein Hinweis\n")

# K2: Hand-Rezept wirkt auf jeden Ladungsträger im Vergleich (guenstigste)
GB4 = dict(GB, hoehe=400)               # Gitterbox mit 400 mm Innenhöhe: 10 Lagen je Box
t = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 250, 3.5)]
r = packen(t, lz=(EUR, GB4))
hand = {"variante": r["variante"], "verschieben": [[1, 12, 0]]}    # auf der Europalette: Lage 12 auf ein neues


def preis(lht):                          # Modellpreis: Europalette 100 €, Gitterbox 60 € je Stück
    return sum(x["anzahl"] * (100.0 if x["lht_id"] == "EUR" else 60.0) for x in lht)


vor = paletten.guenstigste([a[0] for a in t], [a[1] for a in t], [EUR, GB4], "EUR", None, K3, preis)
nach = paletten.guenstigste([a[0] for a in t], [a[1] for a in t], [EUR, GB4], "EUR", None,
                            dict(K3, palette_hand=hand), preis)
print("K2 ohne Hand:", [(x["std_id"], x["gesamt"], kurz(x["packliste"])) for x in vor])
print("K2 mit Hand: ", [(x["std_id"], x["gesamt"], kurz(x["packliste"])) for x in nach])
assert vor[0]["std_id"] == "EUR" and nach[0]["std_id"] == "GB"
print("BEFUND K2 bestätigt: eine Lage auf der Europalette verschoben -> derselbe Schritt läuft auf jedem Kandidaten, "
      "der Vorschlag springt still auf 2 Gitterboxen (dort gibt es Lage 12 nicht)\n")

# H1: Rezept nach Mengenänderung: ungültiger Schritt entfällt still
t = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 400, 3.5)]
r = packen(t)
hand = {"variante": r["variante"], "verschieben": [[2, 3, 0]]}
r2 = packen([pos(1, "Quadratrohr", 40, 40, 2, 1000, 150, 3.5)], {"palette_hand": hand})
print("H1 400 Stück mit Hand:", kurz(packen(t, {"palette_hand": hand})))
print("H1 150 Stück, gleiches Rezept:", kurz(r2), "Hinweise", r2["hinweise"])
assert not r2["hinweise"]
print("BEFUND H1 bestätigt: Schritt auf Packstück 2 / Lage 3 existiert nicht mehr und entfällt ohne Hinweis\n")

# H2: Verschieben auf ein Packstück einer anderen Werkstoffgruppe
t = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 200, 3.5, "Stahl"), pos(2, "Quadratrohr", 40, 40, 2, 1000, 30, 3.5,
                                                                    "Edelstahl")]
r = packen(t)
r2 = packen(t, {"palette_hand": {"variante": r["variante"], "verschieben": [[2, 1, 1]]}})
print("H2 vorher:", kurz(r), "nachher:", kurz(r2), "Hinweise", r2["hinweise"])
assert kurz(r) == kurz(r2) and not r2["hinweise"]
print("BEFUND H2 bestätigt: Ziel wird in der Liste angeboten, Schritt wird still ignoriert\n")

# H7: Lage mit verschiedenen Höhen, Prüfung meldet nichts
t = [pos(1, "Rechteckrohr", 100, 20, 2, 1100, 6, 2.0), pos(2, "Quadratrohr", 80, 80, 3, 1100, 3, 6.0)]
r = packen(t, {"palette_sortenrein": "aus"})
p = r["paletten"][0]
hoehen = sorted({(round(x["z0"]), round(x["z1"]), x["k"]) for x in p["teile"]})
print("H7 Teile (z0, z1, Pos.-Index):", hoehen, "Prüfung", p["pruefung"])
assert (0, 20, 0) in hoehen and any(z0 == 80 for z0, _, _ in hoehen) and not p["pruefung"]
print("BEFUND H7 bestätigt: 20 mm hohe Teile in einer 80 mm hohen Lage, darüber 60 mm Luft, Prüfung leer\n")

# Positiv: Mengenbilanz des Packkerns auch mit (zufälligen) Schritten von Hand
random.seed(3)
fehler = 0
for _ in range(300):
    t = [pos(i + 1, random.choice(["Quadratrohr", "Rundrohr", "Rechteckrohr", "Flachstahl"]),
             random.choice([20, 30, 40, 60, 80]), random.choice([20, 40]), 2,
             random.choice([300, 800, 1100, 1500, 2500, 6000]), random.randint(1, 120), random.uniform(0.5, 20),
             random.choice(["Stahl", "Edelstahl"])) for i in range(random.randint(1, 4))]
    r = packen(t)
    ops = [[random.randint(1, max(1, len(r["paletten"]))), random.randint(1, 6), random.randint(0, len(r["paletten"]))]
           for _ in range(3)]
    r2 = packen(t, {"palette_hand": {"variante": r["variante"], "verschieben": ops}})
    if summe(r2) != {k: x[0]["stueck"] for k, x in enumerate(t)}:
        fehler += 1
print("POSITIV: 300 Zufallsfälle mit Schritten von Hand, Mengenabweichungen:", fehler)
assert fehler == 0
