"""Algorithmus 2.0 Paket 4: Wenden bei über 40 Teilen je Stange, vorher/nachher. Aufruf: python3 wenden_probe.py"""
import random
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "programm"))
from rohrlaser import optimierung as o

def faelle():
    r = random.Random(7)
    for k in range(12):
        n = r.choice([45, 60, 80, 120])
        art = r.choice(["sg", "geh", "komplex", "misch"])
        L = r.choice([60, 80, 100, 120])
        qs = ("Kasten", 40, 40)
        teile = []
        for i in range(n):
            a = art if art != "misch" else r.choice(["sg", "geh", "komplex", "gerade"])
            if a == "sg":
                t = o.Teil(1, 1, "SG", i, L, False, True, 50, 50, wendbar=True)
            elif a == "geh":
                t = o.Teil(2, 2, "G", i, L + 20, False, True, 50, 50, a_gehrung=(30, 0), wendbar=True)
            elif a == "komplex":
                t = o.Teil(3, 3, "K", i, L + 10, True, False, 50, 50, wendbar=True, b_komplex=True)
            else:
                t = o.Teil(4, 4, "R", i, L - 10, True, True, 50, 50, wendbar=True)
            teile.append(t)
        yield f"{k:02d} {art:7} n={n} L={L}", qs, teile

def lauf(komplex):
    o.merker_leeren()
    o._ANORDNUNG.clear()
    o.WENDEN_KOMPLEX_IMMER = komplex
    erg = []
    for name, qs, teile in faelle():
        g = o.Gruppe("QR40", "S235", 6000, 10, 100, 2, 5, querschnitt=qs, wenden=True)
        g.teile = [o.replace(t) for t in teile]
        t0 = time.perf_counter(); f = o.optimiere(g); dt = time.perf_counter() - t0
        o.pruefe([g], [f])
        kosten = sum(o.wende_kosten(g, x)[1] for x in f)
        erg.append((name, len(f), round(sum(o.verbrauch(g, x) for x in f), 1), round(kosten, 1), sum(1 for x in f for t, _ in x if t.gewendet), round(dt, 2)))
    return erg

if __name__ == "__main__":
    for modus, komplex in (("vorher (ohne Einzelvergleich über 40 Teile)", False), ("nachher", True)):
        print(modus)
        for e in lauf(komplex):
            print("  ", e)
