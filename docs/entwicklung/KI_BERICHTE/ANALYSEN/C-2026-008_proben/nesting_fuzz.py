"""C-2026-008 Probe D1: unabhängige Kontrollrechnung der Stangenoptimierung (gerade/schräge Enden ohne Gehrungsverschachtelung).
Prüft je Zufallsfall: jedes Teil genau einmal, keine Stange überlastet (eigene Formel), Stangenzahl >= Untergrenze,
nicht schlechter als eigenes First-Fit-Decreasing, reproduzierbar (zweiter Lauf, gemischte Eingabe)."""
import math, random, sys, json, time
sys.path.insert(0, sys.argv[1])
from rohrlaser import optimierung as O

def eigene_belegung(g, folge):
    pos = g.endbeschnitt
    for i, (t, r) in enumerate(folge):
        if i:
            v = folge[i-1][0]
            pos += g.kerf if (v.b_gerade and t.a_gerade) else 2*g.kerf + g.abstand
        pos += t.laenge
    return pos + g.kerf + g.greiferrest

def ffd(g, teile):
    stangen = []
    for t in sorted(teile, key=lambda t: -t.laenge):
        for s in stangen:
            if eigene_belegung(g, [(x, 0) for x in s + [t]]) <= g.stange + 1e-6:  # konservativ: Reihenfolge wie gelegt
                s.append(t); break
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
        L = round(rnd.uniform(30, min(stange - 400, 5800)), rnd.choice([0, 1, 2]))
        n = rnd.choice([1, 2, 3, 7, 13, 40, 150])
        ag, bg = rnd.random() < 0.7, rnd.random() < 0.7
        for k in range(n):
            teile.append(O.Teil(zeile=p, pos=None, artikel=f"A{p}", nr=k + 1, laenge=L, a_gerade=ag, b_gerade=bg,
                                a_schnitt=100, b_schnitt=100))
    g.teile = teile
    return g

def lauf(g):
    O.merker_leeren()
    return O.optimiere(g)

befunde = []
stat = dict(faelle=0, teile=0, stangen=0, besser_als_ffd=0, gleich_ffd=0, schlechter_als_ffd=0, unbewiesen=0)
t0 = time.time()
for seed in range(int(sys.argv[2]) if len(sys.argv) > 2 else 300):
    g = fall(seed)
    erg = lauf(g)
    stat["faelle"] += 1; stat["teile"] += len(g.teile); stat["stangen"] += len(erg)
    ids = sorted((t.zeile, t.nr) for f in erg for t, _ in f)
    if ids != sorted((t.zeile, t.nr) for t in g.teile):
        befunde.append((seed, "Teile fehlen/doppelt"))
    for f in erg:
        b = eigene_belegung(g, f)
        if b > g.stange + 1e-6:
            befunde.append((seed, f"überlastet {b:.3f} > {g.stange}"))
    lb = math.ceil((sum(t.laenge for t in g.teile)) / (g.stange - g.endbeschnitt - g.greiferrest))
    if len(erg) < lb:
        befunde.append((seed, f"unter Untergrenze {len(erg)} < {lb}"))
    f = ffd(g, g.teile)
    stat["besser_als_ffd" if len(erg) < f else "gleich_ffd" if len(erg) == f else "schlechter_als_ffd"] += 1
    if not g.bewiesen: stat["unbewiesen"] += 1
    # Reproduzierbarkeit: gleiche Eingabe, und gemischte Reihenfolge
    g2 = fall(seed); erg2 = lauf(g2)
    a = [[(t.zeile, t.nr, r) for t, r in s] for s in erg]
    b = [[(t.zeile, t.nr, r) for t, r in s] for s in erg2]
    if a != b:
        befunde.append((seed, "nicht reproduzierbar"))
    g3 = fall(seed); random.Random(seed + 99).shuffle(g3.teile); erg3 = lauf(g3)
    if len(erg3) != len(erg):
        befunde.append((seed, f"Stangenzahl hängt von Eingabereihenfolge ab {len(erg)} vs {len(erg3)}"))
stat["sekunden"] = round(time.time() - t0, 1)
print(json.dumps(dict(stat=stat, befunde=befunde[:50], anzahl_befunde=len(befunde)), ensure_ascii=False, indent=1))
