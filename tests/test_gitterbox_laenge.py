"""Test: Teile ohne Packmaße nie in einen zu kurzen Ladungsträger (Patrick 04.12.2026: „Bei mehreren Sätzen werden
Gitterboxen verwendet, obwohl die Teile gar nicht in die Gitterboxen passen“).

Ursache: Packstücke ohne Packmaße (Profil ohne Querschnittsmaße, Schweißbaugruppe ohne Abmessungen) wurden nur nach
Gewicht gepackt; der Ladungsträger wurde ohne Länge gewählt, also passte scheinbar alles in die Gitterbox, und die
war im Vergleich oft die günstigste. Jetzt entscheidet die bekannte Länge (Position bzw. längstes Einzelteil der
Baugruppe) über den Ladungsträger wie bei Teilen mit Maßen: zu lang -> Langgut.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))

from rohrlaser import baugruppe, paletten  # noqa: E402
from rohrlaser.angebot import BAUGRUPPE  # noqa: E402


def ok(text):
    print("OK    ", text)


EUR = dict(lht_id="EUR", bezeichnung="Europalette", art="Palette", laenge=1200, breite=800, hoehe=144,
           eigengewicht=25, nutzlast=1000, max_laenge=3000, aktiv="ja")
GB = dict(lht_id="GB", bezeichnung="Gitterbox", art="Gitterbox", laenge=1240, breite=835, hoehe=970, eigengewicht=85,
          nutzlast=1000, max_laenge=1240, aktiv="ja")
LG = dict(lht_id="LG", bezeichnung="Langgut", art="Langgut", laenge=6000, breite=800, hoehe=144, eigengewicht=40,
          nutzlast=1500, max_laenge=12000, aktiv="ja")
LHT = [EUR, GB, LG]


def ohne_masse(nr, laenge, n, kg):
    """Position ohne Querschnittsmaße (z. B. Teil eines Satzes aus STEP ohne erkanntes Profil)."""
    return dict(id=nr, pos=nr * 10, artikel=f"A{nr}", stueck=n, laenge=laenge), dict(gewicht=kg, profil_abm=None)


def inhalt_je(r):
    out = {}
    for p in r["paletten"]:
        for k, n in p["inhalt"]:
            out.setdefault(p["lht_id"], {}).setdefault(r["stuecke"][k]["pos"], 0)
            out[p["lht_id"]][r["stuecke"][k]["pos"]] += n
    return out


for kern in ({"palette_packkern": "ja"}, {"palette_packkern": "nein"}):
    teile = [ohne_masse(1, 2150, 12, 4.0), ohne_masse(2, 860, 40, 1.5), ohne_masse(3, 1795, 16, 3.0)]
    assert all(paletten.packmass(p, w) is None for p, w in teile)
    r = paletten.packen([t[0] for t in teile], [t[1] for t in teile], LHT, "GB", "LG", kern)
    je = inhalt_je(r)
    assert set(je.get("GB", {})) == {20}, je
    assert je["LG"] == {10: 12, 30: 16}, je
    assert sum(n for p in r["paletten"] for _, n in p["inhalt"]) == 68
    assert any("Länge 2.150 mm beim Ladungsträger berücksichtigt" in h for h in r["hinweise"]), r["hinweise"]
    ok(f"Packkern {kern['palette_packkern']}: Teile ohne Maße 2.150 und 1.795 mm auf Langgut, 860 mm in der "
       "Gitterbox (1.240 mm), Hinweis nennt die berücksichtigte Länge")

# günstigste Ladung: die Gitterbox gewinnt nicht mehr mit Teilen, die nicht hineinpassen
teile = [ohne_masse(1, 2150, 12, 4.0), ohne_masse(2, 1250, 24, 2.5)]


def preis(lht):          # Gitterbox absichtlich am billigsten, wie im gemeldeten Fall
    return sum({"GB": 10.0, "EUR": 50.0, "LG": 80.0}[x["lht_id"]] * x["anzahl"] for x in lht)


v = paletten.guenstigste([t[0] for t in teile], [t[1] for t in teile], LHT, "EUR", "LG",
                         {"palette_packkern": "ja"}, preis)
for x in v:
    for p in x["packliste"]["paletten"]:
        if p["lht_id"] == "GB":
            langs = [x["packliste"]["stuecke"][k]["laenge_min"] for k, _ in p["inhalt"]]
            assert all(lm <= 1240 for lm in langs), (x["std_id"], langs)
# C-2026-012 F1 (Patrick 16.12.2026, E4 A): passt ein Teil nicht in die Gitterbox, wird sie gar nicht angeboten
# (bisher: Gitterbox-Variante mit allen Teilen auf Langgut)
assert all(x["std_id"] != "GB" for x in v), [x["std_id"] for x in v]
assert [x["std_id"] for x in v][0] == "EUR", [x["std_id"] for x in v]
ok("Vergleich der Ladungsträger: in keiner Variante liegt ein zu langes Teil in der Gitterbox, und die Gitterbox wird "
   "nicht angeboten, wenn ein Teil nicht hineinpasst (auch wenn sie am billigsten wäre)")
v_gb = paletten.guenstigste([t[0] for t in teile], [t[1] for t in teile], LHT, "GB", "LG", {},
                            lambda lht: 10.0 * sum(t["anzahl"] for t in lht))
assert v_gb and all("GB" != x["std_id"] for x in v_gb)
assert all(x["hinweise"][0].startswith("Betriebsstandard ") and "passt nicht hinein" in x["hinweise"][0]
           for x in v_gb), v_gb[0]["hinweise"][:2]
gb_lang = dict(next(z for z in LHT if z["lht_id"] == "GB"), max_laenge=3000)
st = paletten.packstuecke([t[0] for t in teile], [t[1] for t in teile])
assert paletten.passt_nicht(st, gb_lang), "max. Länge über der Innenlänge darf nicht durchlassen"
ok("Gitterbox als Betriebsstandard zu klein: jede Variante nennt den Grund; eine max. Länge über der Innenlänge "
   "lässt zu lange Teile nicht durch (Codex #939)")

# Schweißbaugruppe ohne Abmessungen: längstes Einzelteil zählt
g = baugruppe.leer()
g["id"] = "bgtestlang"
bg_pos = dict(id=100, pos=100, art=BAUGRUPPE, stueck=3, baugruppe=baugruppe.speichern(g))
teil = dict(id=101, pos=110, stueck=6, laenge=1900.0, bg_knoten=baugruppe.zuordnung_text("bgtestlang"))
positionen = [bg_pos, teil]
assert baugruppe.teile(positionen, "bgtestlang") == [1]
werte = [dict(gewicht=25.0), dict(gewicht=3.0, profil_abm=None)]
st = paletten.packstuecke(positionen, werte)
assert len(st) == 1 and st[0]["masse"] is None and st[0]["laenge_min"] == 1900.0, st
r = paletten.packen(positionen, werte, LHT, "GB", "LG", {"palette_packkern": "ja"})
assert {p["lht_id"] for p in r["paletten"]} == {"LG"}, [p["lht_id"] for p in r["paletten"]]
ok("Schweißbaugruppe ohne Abmessungen: längstes Einzelteil 1.900 mm -> Langgut statt Gitterbox")

# Europalette als Standard (Codex-Review #821): ohne Maße wie mit Maßen – bis zur max. Teillänge mit Überstand auf der
# Palette und Hinweis „Überlänge … Langgut prüfen“ (D-1), nicht still auf Langgut
EUR_K = dict(EUR, max_laenge=1160)
teile = [ohne_masse(1, 2150, 12, 4.0), ohne_masse(2, 860, 40, 1.5)]
r = paletten.packen([t[0] for t in teile], [t[1] for t in teile], [EUR_K, GB, LG], "EUR", "LG",
                    {"palette_packkern": "ja"})
assert {p["lht_id"] for p in r["paletten"]} == {"EUR"}, [p["lht_id"] for p in r["paletten"]]
assert any(paletten.UEBERLAENGE in h and "2.150" in h for h in r["hinweise"]), r["hinweise"]
assert r["stuecke"][0].get("ueberlaenge") == 2150
r = paletten.packen([t[0] for t in teile], [t[1] for t in teile], [EUR_K, GB, LG], "EUR", "LG",
                    {"palette_packkern": "ja", "palette_max_teillaenge": 2000})
assert {p["lht_id"] for p in r["paletten"]} == {"EUR", "LG"}, [p["lht_id"] for p in r["paletten"]]
ok("Europalette: Teil ohne Maße 2.150 mm bleibt mit Überstand und Hinweis „Überlänge“ (D-1); über der max. "
   "Teillänge auf Langgut")

# Teile mit Maßen unverändert
mit = [(dict(id=1, pos=10, artikel="A1", stueck=20, laenge=860), dict(gewicht=1.5, profil_abm=("Quadratrohr", 40.0,
                                                                                                40.0, 2.0)))]
r = paletten.packen([t[0] for t in mit], [t[1] for t in mit], LHT, "GB", "LG", {"palette_packkern": "ja"})
st = r["stuecke"][0]
assert st["masse"] and st["laenge_min"] is None and {p["lht_id"] for p in r["paletten"]} == {"GB"}
ok("Teile mit Maßen: wie bisher (keine Mindestlänge nötig)")
print("OK: Gitterbox nur, wenn die Teile hineinpassen")
