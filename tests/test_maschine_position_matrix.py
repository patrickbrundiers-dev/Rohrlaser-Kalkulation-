"""Maschine je Position (MACH-006), Testmatrix Rechenkern (Fehleranalyse und Reparatur, Patrick 11.12.2026, Paket C):

- K1 drei Maschinen in einem Angebot: drei getrennte Stangengruppen, keine gemeinsame Stange, jedes Teil genau einmal
  eingeplant, Rüsten Maschine je eingesetzter Maschine genau einmal, Laserzeit je Position = Position allein auf ihrer Maschine
  (Gegenprobe; im ganzen Angebot auf einer Maschine sparen gemeinsame Schnitte mit anderen Längen)
- K2 zwei Positionen auf derselben abweichenden Maschine: gemeinsam optimiert (eine Gruppe)
- K3 Zukaufteil und Alternative mit eingetragener Maschine: keine Stange, kein Rüsten dieser Maschine
- K4 Konturklassen je Maschine: abweichende Position mit den Kontur-Grenzen ihrer Maschine (Maschinenvergleich wie
  Angebotsfenster), nie mit denen des Kopfs
- K5 Staffel: der Lauf einer Stufe behält die Maschine der Position
- K6 explizit gleiche Maschine wie der Kopf = leer (bitgleich), auch mit drei Maschinen

Aufruf: python tests/test_maschine_position_matrix.py
"""
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import maschinen_vergleich as mv, rechnen, staffeln  # noqa: E402
from rohrlaser.angebot import ZUKAUFTEIL  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
import copy  # noqa: E402


def ok(t):
    print("OK    ", t)


db = Datenbank(Path(tempfile.mkdtemp()) / "r.db")
k, tab = db.kontext(), db.tabellen()
assert {"T03", "T11", "LT7"} <= set(k.maschinen)
kopf = dict(maschine="T03", stange=6000, skonto=0)
einst = rechnen.einstellungen_angebot(kopf, db.einstellungen())
KONT = "A:42,4x140; E:42,4x140; 4x12,6; 8x25,1; 12x37,7; 18x56,5; 25x78,5; 30x94,2"


def rr(pos, art, m=None, stueck=10, laenge=1000, **w):
    return dict(dict(pos=pos, artikel=art, profil_id="RR 42,4x2,0", werkstoff_id="S235-10219", laenge=laenge,
                     stueck=stueck, schneidweg=200, einstiche=1, maschine=m), **w)


def rechne(kp, pos, k_=k):
    erg = rechnen.optimieren(kp, pos, k_, tab, einst)
    z, s = rechnen.kalkulation(kp, pos, erg, k_, tab, einst)
    return erg, z, s


def teile_je(erg):
    out = {}
    for st in erg["stangen"]:
        for t in st["teile"]:
            out[t["artikel"]] = out.get(t["artikel"], 0) + 1
    return out


# ------------------------------------------------------------------ K1 drei Maschinen
pos3 = [rr(10, "A"), rr(20, "B", "LT7", laenge=1100), rr(30, "C", "T11", laenge=1200)]
erg, z, s = rechne(kopf, pos3)
assert not erg["fehler"], erg["fehler"]
gr = {}
for st in erg["stangen"]:
    gr.setdefault(st.get("maschine"), set()).update(t["artikel"] for t in st["teile"])
assert gr == {None: {"A"}, "LT7": {"B"}, "T11": {"C"}}, gr
assert teile_je(erg) == {"A": 10, "B": 10, "C": 10}
assert s["maschinen"] == ["T03", "LT7", "T11"]
ref = {}
for art, mid in (("A", "T03"), ("B", "LT7"), ("C", "T11")):
    kp = dict(kopf, maschine=mid)
    e1, z1, s1 = rechne(kp, [dict(p, maschine=None) for p in pos3 if p["artikel"] == art])    # nur diese Position
    ref[art] = (z1[0], s1)
    zi = z[[p["artikel"] for p in pos3].index(art)]
    assert zi["laser_netto"] == ref[art][0]["laser_netto"], (art, zi["laser_netto"], ref[art][0]["laser_netto"])
rm = sum(ref[a][1]["ruesten_maschine"] for a in "ABC")
assert abs(s["ruesten_maschine"] - rm) < 1e-6, (s["ruesten_maschine"], rm)
ok(f"K1 drei Maschinen: drei Gruppen, je 10 Teile genau einmal, Laserzeit je Position = Position allein auf ihrer "
   f"Maschine, Rüsten Maschine {s['ruesten_maschine']:.2f} € = Summe je Maschine einmal")

# ------------------------------------------------------------------ K2 gleiche abweichende Maschine
erg, z, s = rechne(kopf, [rr(10, "A"), rr(20, "B", "LT7", stueck=3, laenge=2500), rr(30, "C", "LT7", stueck=3,
                                                                                       laenge=2500)])
lt7 = [st for st in erg["stangen"] if st.get("maschine") == "LT7"]
assert any({"B", "C"} <= {t["artikel"] for t in st["teile"]} for st in lt7), [
    [t["artikel"] for t in st["teile"]] for st in lt7]
assert s["maschinen"] == ["T03", "LT7"]
ok(f"K2 zwei Positionen auf LT7: gemeinsam optimiert ({len(lt7)} LT7-Stangen mit B und C gemischt)")

# ------------------------------------------------------------------ K3 Zukaufteil und Alternative
zk = dict(pos=40, artikel="ZK", art=ZUKAUFTEIL, stueck=5, maschine="LT7")
alt = rr(50, "ALT", "T11", alt_kennung="10A")
e0, z0, s0 = rechne(kopf, [rr(10, "A")])
e1, z1, s1 = rechne(kopf, [rr(10, "A"), zk, alt])
assert {st.get("maschine") for st in e1["stangen"]} == {None}
assert teile_je(e1) == {"A": 10}
assert abs(s1["ruesten_maschine"] - s0["ruesten_maschine"]) < 1e-9, (s1["ruesten_maschine"], s0["ruesten_maschine"])
assert z1[0]["laser_netto"] == z0[0]["laser_netto"]
ok("K3 Zukaufteil (LT7) und Alternative (T11): keine Stange, kein Rüsten dieser Maschinen")

# ------------------------------------------------------------------ K4 Konturklassen je Maschine
maschinen = {mid: dict(m) for mid, m in k.maschinen.items()}
maschinen["LT7"].update(kontur_klein=15.0, kontur_mittel=60.0)
k2 = copy.copy(k)
k2.maschinen = maschinen
w = rechnen.wand_position(rr(1, "x"), k2)
p_lt7 = rr(20, "B", "LT7", konturen=KONT, einstiche=8)
p_lt7.update(rechnen.konturklassen_neu(p_lt7, k2.maschinen["T03"], w))          # wie bisher mit dem Kopf eingeteilt
neu = mv._konturen([rr(10, "A", konturen=KONT, einstiche=8), p_lt7], k2.maschinen["T03"], k2, kopf)
assert neu[1]["kontur_grenzen"] == rechnen.grenzen_text(rechnen.kontur_regel(k2.maschinen["LT7"], w))
assert neu[0]["kontur_grenzen"] == rechnen.grenzen_text(rechnen.kontur_regel(k2.maschinen["T03"], w))
assert (neu[1]["klein_n"], neu[1]["mittel_n"]) != (p_lt7["klein_n"], p_lt7["mittel_n"])
ref = mv._konturen([dict(p_lt7, maschine=None)], k2.maschinen["LT7"], k2)[0]
assert {n: neu[1][n] for n in ("klein_n", "mittel_n", "gross_n", "kontur_grenzen")} == \
    {n: ref[n] for n in ("klein_n", "mittel_n", "gross_n", "kontur_grenzen")}
ok(f"K4 Konturklassen der LT7-Position mit den Grenzen der LT7 ({neu[1]['kontur_grenzen']}), "
   f"nicht der T03 ({p_lt7['kontur_grenzen']})")

# ------------------------------------------------------------------ K5 Staffel
lauf, werte = staffeln.stufe_positionen(kopf, [rr(10, "A"), rr(20, "B", "LT7")], dict(menge=50), [], k, tab)
assert [p.get("maschine") for p in lauf] == [None, "LT7"]
ok("K5 Staffellauf behält die Maschine der Position")

# ------------------------------------------------------------------ K6 gleich wie Kopf = leer
e_a, z_a, s_a = rechne(kopf, pos3)
e_b, z_b, s_b = rechne(kopf, [dict(pos3[0], maschine="T03")] + pos3[1:])
assert e_a["stangen"] == e_b["stangen"] and s_a["verkauf"] == s_b["verkauf"]
assert [x["preis_position"] for x in z_a] == [x["preis_position"] for x in z_b]
ok(f"K6 T03 explizit wie der Kopf = leer, bitgleich auch mit drei Maschinen ({s_a['verkauf']:.2f} €)")

print("Alle Prüfungen bestanden.")
