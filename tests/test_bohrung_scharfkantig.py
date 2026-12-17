"""Bohrungen am Kastenrohr ohne Radius gerade durch die Wand (Patrick 16.12.2026: Alurohr, alle Bohrungen schräg).

Beim Quadrat-/Rechteckrohr mit Außenradius 0 (Aluminium-Vorgabe) bzw. bis zur Wandstärke sind die Wände innen kürzer
als außen. Das 3D-Netz legte den Lochrand innen mit gleichem Anteil je Stück auf die Innenwand: eine Bohrung 8 mm neben
der Wandmitte lag bei 40x2 innen nur 7,2 mm daneben und lief schräg durch die Wand.

- B1 Bohrung neben der Mitte (oben und hinten, QR und RE, Außenradius 0 / 0,5 / 4): Mitte und Breite innen = außen
- B2 Außenradius 0,5: Bohrung außen wie gezeichnet (Ø 10, nicht 10,4 durch Umrechnung je Stück)
- B3 Lochwand geschlossen: Innenwand = volle Innenwand minus Loch (Flächenbilanz)
- B4 Langloch über die Kante (Ecke ohne Radius) baut ohne Fehler, Punkte innen in der Wand

Aufruf: python tests/test_bohrung_scharfkantig.py
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import rohr3d, schneidweg as sw  # noqa: E402

FEHLER = []


def pruefe(bed, text):
    print("OK    " if bed else "FEHLER", text)
    if not bed:
        FEHLER.append(text)


def bauen(form, a, b, r, konturen, laenge=500):
    prof = dict(form=form, a=a, b=b, wand=2, r_aussen=r)
    e = sw.v_ergaenzen(dict(a={}, b={}, laenge=laenge, konturen=konturen), prof)
    return rohr3d.netz(e, prof, laenge)


def lochpunkte(n, art="K"):
    p, idx = n["p"], n["t"][art]
    return {(p[3 * k], p[3 * k + 1], p[3 * k + 2]) for k in idx}


def flaeche(n, art):
    p, t = n["p"], n["t"][art]
    f = 0.0
    for i in range(0, len(t), 3):
        a, b, c = [(p[3 * t[i + j]], p[3 * t[i + j] + 1], p[3 * t[i + j] + 2]) for j in range(3)]
        u = [b[k] - a[k] for k in range(3)]
        v = [c[k] - a[k] for k in range(3)]
        f += 0.5 * math.sqrt((u[1] * v[2] - u[2] * v[1]) ** 2 + (u[2] * v[0] - u[0] * v[2]) ** 2
                             + (u[0] * v[1] - u[1] * v[0]) ** 2)
    return f


def rand(pts, z, achse, hoehe):
    """Punkte der Lochwand bei z (±8) auf der Höhe |achse| = hoehe: (Mitte quer, Breite quer)."""
    o = 1 - achse
    sel = [q for q in pts if abs(q[2] - z) < 8 and abs(abs(q[achse]) - hoehe) < 0.05]
    if not sel:
        return None, None
    lo, hi = min(q[o] for q in sel), max(q[o] for q in sel)
    return (lo + hi) / 2, hi - lo


def b1_b2():
    ks = [dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, q=8),
          dict(art=sw.BOHRUNG, anzahl=1, d=10, x=300, seite="hinten", q=-8)]
    for r in (0, 0.5, 4):
        for form, a, b in (("Quadratrohr", 40, 40), ("Rechteckrohr", 60, 40)):
            n = bauen(form, a, b, r, ks)
            pts = lochpunkte(n)
            # oben: Wand senkrecht zu y (Höhe b/2); hinten: Wand senkrecht zu x (Höhe a/2)
            for z, achse, h in ((100, 1, b / 2), (300, 0, a / 2)):
                ma, ba = rand(pts, z, achse, h)
                mi, bi = rand(pts, z, achse, h - 2)
                pruefe(ma is not None and mi is not None and abs(ma - mi) < 0.01 and abs(ba - bi) < 0.01,
                       f"B1 {form} r={r} z={z}: Mitte außen {ma:.3f} innen {mi:.3f}, Breite {ba:.3f}/{bi:.3f}")
                if r == 0.5:
                    pruefe(abs(ba - 10.0) < 0.01, f"B2 {form} r=0,5 z={z}: Bohrung außen Ø {ba:.3f}")


def b3():
    ks = [dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, q=8)]
    for r in (0, 0.5):
        voll = flaeche(bauen("Rechteckrohr", 60, 40, r, []), "I")
        mit = flaeche(bauen("Rechteckrohr", 60, 40, r, ks), "I")
        loch = voll - mit
        soll = math.pi * 25          # Kreis Ø 10 (Vieleck etwas kleiner)
        pruefe(abs(loch - soll) < 0.02 * soll, f"B3 r={r}: Innenwand minus Loch {loch:.2f} mm² (Kreis {soll:.2f})")


def b4():
    ks = [dict(art=sw.LANGLOCH, anzahl=1, l=30, b=8, x=250, q=22)] if hasattr(sw, "LANGLOCH") else []
    n = bauen("Quadratrohr", 40, 40, 0, ks)
    pts = lochpunkte(n)
    innen_ok = all(max(abs(q[0]), abs(q[1])) <= 20 + 1e-6 and max(abs(q[0]), abs(q[1])) >= 18 - 1e-6
                   for q in pts)
    pruefe(bool(pts) and innen_ok, f"B4 Langloch über die Kante: {len(pts)} Punkte der Lochwand in der Wand")


if __name__ == "__main__":
    b1_b2()
    b3()
    b4()
    if FEHLER:
        print(f"\n{len(FEHLER)} Fehler")
        sys.exit(1)
    print("\nAlle Prüfungen bestanden.")
