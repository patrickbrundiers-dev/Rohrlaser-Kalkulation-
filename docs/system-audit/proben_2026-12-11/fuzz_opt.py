"""Gegenprobe Paket 0 (7.4): 400 zufällige Stangengruppen, Ergebnis nachweislich minimal? Überbelegung? (fester Startwert)."""
import random, sys, time, json
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "programm"))
from rohrlaser import optimierung as o
random.seed(20261211)
res = dict(faelle=0, bewiesen=0, luecke=[], fehler=0, gegenprobe_fehler=0, zeit_max=0.0, ueber_schranke=[])
for fall in range(400):
    g = o.Gruppe(profil="QR 40x40x3", werkstoff="S235", stange=6000.0, endbeschnitt=5.0, greiferrest=random.choice([80.0, 150.0, 250.0]),
                 kerf=random.choice([0.2, 0.5, 2.0]), abstand=random.choice([0.0, 1.0, 5.0]))
    n_pos = random.randint(1, 8); teile = []
    for z in range(n_pos):
        L = round(random.uniform(30, 3000) if random.random() < .8 else random.uniform(3000, 5700), 1)
        for nr in range(1, random.randint(1, 40) + 1):
            teile.append(o.Teil(zeile=z, pos=None, artikel=f"A{z}", nr=nr, laenge=L, a_gerade=True, b_gerade=True, a_schnitt=150.0, b_schnitt=150.0))
    g.teile = teile
    t0 = time.perf_counter()
    try:
        folgen = o._optimiere(g)
        o.pruefe([g], [folgen])
    except Exception as e:
        res["fehler"] += 1; print("FEHLER", fall, e); continue
    dt = time.perf_counter() - t0
    res["zeit_max"] = max(res["zeit_max"], dt)
    # eigene Gegenprobe: Summe Teillängen + Abstände je Stange <= Stange - Endbeschnitt - Greiferrest (konservativ: kerf+abstand je Teil)
    for f in folgen:
        roh = sum(t.laenge for t, _ in f)
        if roh > g.stange - g.greiferrest - g.endbeschnitt + 1e-6:
            res["gegenprobe_fehler"] += 1
    res["faelle"] += 1
    res["bewiesen"] += bool(g.bewiesen)
    if not g.bewiesen:
        res["ueber_schranke"].append(len(folgen) - g.schranke)
print(json.dumps(dict(res, ueber_schranke=sorted(res["ueber_schranke"])), ensure_ascii=False))
