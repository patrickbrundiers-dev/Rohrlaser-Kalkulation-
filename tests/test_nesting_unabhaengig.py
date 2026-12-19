"""C-2026-008 Paket 9 (C8-13): unabhängige Kontrollrechnung der Stangenoptimierung.

optimierung.pruefe und die Staffel-Gegenprobe rechnen mit demselben Kern wie die Optimierung (verbrauch); ein Fehler
im Kern fiele dort nicht auf. Dieser Test rechnet die Belegung jeder Stange mit einer EIGENEN Formel nach (Endbeschnitt,
Teile, gemeinsamer Schnitt bei zwei geraden Enden, sonst zwei Schnitte + Teileabstand, Schnitt + Greiferrest) und
prüft je Zufallsfall (gerade/schräge Enden, ohne Gehrungsverschachtelung; feste Startwerte, reproduzierbar):
1. jedes Teil genau einmal verplant,
2. keine Stange überlastet (eigene Formel),
3. Stangenzahl nicht unter der Untergrenze (Summe der Längen / Nutzlänge),
4. nicht schlechter als ein eigenes First-Fit-Decreasing,
5. gleiche Eingabe = gleiches Ergebnis; gemischte Eingabereihenfolge = gleiche Stangenzahl.
Grundlage: docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-008_proben/nesting_fuzz.py (2.000 Fälle, 0 Abweichungen).

Aufruf: python tests/test_nesting_unabhaengig.py [Anzahl Fälle, Vorgabe 300]
"""
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
from rohrlaser import optimierung as O  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)

FAELLE = int(sys.argv[1]) if len(sys.argv) > 1 else 300


def eigene_belegung(g, folge):
    """Belegte Länge einer Stange, unabhängig vom Kern gerechnet."""
    pos = g.endbeschnitt
    for i, (t, _r) in enumerate(folge):
        if i:
            v = folge[i - 1][0]
            pos += g.kerf if (v.b_gerade and t.a_gerade) else 2 * g.kerf + g.abstand
        pos += t.laenge
    return pos + g.kerf + g.greiferrest


def ffd(g, teile):
    stangen = []
    for t in sorted(teile, key=lambda t: -t.laenge):
        for s in stangen:
            if eigene_belegung(g, [(x, 0) for x in s + [t]]) <= g.stange + 1e-6:
                s.append(t)
                break
        else:
            stangen.append([t])
    return len(stangen)


def fall(seed):
    rnd = random.Random(seed)
    stange = rnd.choice([6000, 6000, 6500, 12000])
    g = O.Gruppe(profil="RE 40x20x2", werkstoff="S235", stange=stange, endbeschnitt=rnd.choice([0, 5, 10]),
                 greiferrest=rnd.choice([0, 80, 150, 250]), kerf=rnd.choice([0, 0.3, 1.0, 2.0]),
                 abstand=rnd.choice([0, 1, 5]))
    teile = []
    for p in range(rnd.randint(1, 6)):
        laenge = round(rnd.uniform(30, min(stange - 400, 5800)), rnd.choice([0, 1, 2]))
        n = rnd.choice([1, 2, 3, 7, 13, 40, 150])
        ag, bg = rnd.random() < 0.7, rnd.random() < 0.7
        for k in range(n):
            teile.append(O.Teil(zeile=p, pos=None, artikel=f"A{p}", nr=k + 1, laenge=laenge, a_gerade=ag,
                                b_gerade=bg, a_schnitt=100, b_schnitt=100))
    g.teile = teile
    return g


def lauf(g):
    O.merker_leeren()
    return O.optimiere(g)


t0 = time.time()
befunde, teile_n, besser = [], 0, 0
for seed in range(FAELLE):
    g = fall(seed)
    erg = lauf(g)
    teile_n += len(g.teile)
    if sorted((t.zeile, t.nr) for f in erg for t, _ in f) != sorted((t.zeile, t.nr) for t in g.teile):
        befunde.append((seed, "Teile fehlen oder doppelt"))
    for f in erg:
        b = eigene_belegung(g, f)
        if b > g.stange + 1e-6:
            befunde.append((seed, f"Stange überlastet: {b:.3f} > {g.stange}"))
    unten = math.ceil(sum(t.laenge for t in g.teile) / (g.stange - g.endbeschnitt - g.greiferrest))
    if len(erg) < unten:
        befunde.append((seed, f"unter der Untergrenze: {len(erg)} < {unten}"))
    f = ffd(g, g.teile)
    if len(erg) > f:
        befunde.append((seed, f"schlechter als First-Fit-Decreasing: {len(erg)} > {f}"))
    besser += len(erg) < f
    a = [[(t.zeile, t.nr, r) for t, r in s] for s in erg]
    if a != [[(t.zeile, t.nr, r) for t, r in s] for s in lauf(fall(seed))]:
        befunde.append((seed, "nicht reproduzierbar"))
    g3 = fall(seed)
    random.Random(seed + 99).shuffle(g3.teile)
    if len(lauf(g3)) != len(erg):
        befunde.append((seed, "Stangenzahl hängt von der Eingabereihenfolge ab"))
dauer = time.time() - t0
assert not befunde, befunde[:20]
print(f"OK     {FAELLE} Zufallsfälle, {teile_n} Teile: alle Teile genau einmal, keine Stange überlastet (eigene Formel), "
      f"nie unter der Untergrenze, nie schlechter als FFD ({besser}× besser), reproduzierbar – {dauer:.1f} s")
assert unter(dauer, 30), f"zu langsam: {dauer:.1f} s"
print("\nAlle Prüfungen bestanden.")
