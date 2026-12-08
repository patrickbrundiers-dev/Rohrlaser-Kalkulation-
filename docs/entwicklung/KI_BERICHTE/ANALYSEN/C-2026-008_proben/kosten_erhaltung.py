"""C-2026-008 Probe B1: Kostenerhaltung und Preisidentitäten der Kalkulation (Beispielangebot, Zufallseinstellungen).
Prüft: (1) Summe Material je Position = Summe Stangenkosten; (2) preis_teil = selbst + gewinn + fracht + skonto
+ mindestpreis je Zeile; (3) Summe Programmierung je Position = summen.programmierung; (4) Angebotszeilen
(ausgabe.angebot) netto = Verkauf + Rundung; (5) Alternativposition in der Liste verändert die Hauptpreise nicht."""
import json, random, sys, tempfile
from pathlib import Path
REPO = Path(sys.argv[1])
sys.path.insert(0, str(REPO / "programm")); sys.path.insert(0, str(REPO / "tests"))
import beispiel_angebot
from rohrlaser import ausgabe, rechnen
from rohrlaser.datenbank import Datenbank

tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
kopf0, pos0 = db.angebot(aid), db.positionen(aid)
k, tab = db.kontext(), db.tabellen()
E0 = rechnen.einstellungen_fest(tab, db.einstellungen())
befunde, n = [], 0
GEMISCHT = len(sys.argv) > 3

def lauf(kopf, pos, e):
    kopf = dict(kopf)
    erg = rechnen.optimieren(kopf, pos, k, tab, e)
    kopf["ergebnis"] = erg
    zeilen, summen = rechnen.kalkulation(kopf, pos, erg, k, tab, e)
    return kopf, erg, zeilen, summen

for seed in range(int(sys.argv[2]) if len(sys.argv) > 2 else 40):
    rnd = random.Random(seed)
    werte = dict(skonto=rnd.choice([0, 2, 3]),)
    kopf = dict(kopf0, **werte)
    e = dict(rechnen.einstellungen_angebot(kopf, E0))
    e.update(zuschlag_material=rnd.choice([0, 0.05, 0.1]), zuschlag_fertigung=rnd.choice([0, 0.1, 0.2]),
             gewinn=rnd.choice([0, 0.1, 0.25]), angebotsaufschlag=rnd.choice([0, 25]),
             pauschale_abmessung=rnd.choice([0, 15]), mindestpreis=rnd.choice([0, 0, 50000]))
    f_ = rnd.choice([0.25, 1, 3]) if not GEMISCHT else None
    pos = [dict(p, stueck=max(1, int(p["stueck"] * (f_ or rnd.choice([0.1, 1, 3]))))) for p in pos0]
    kopf2, erg, zeilen, summen = lauf(kopf, pos, e)
    sw = rechnen.stangen_werte(erg, kopf2, pos, k, tab)
    st = sum(x["kosten"] or 0 for x in sw)
    mat = sum((z or {}).get("material_position", 0) for z in zeilen)
    if abs(st - mat) > 0.01:
        befunde.append((seed, "Material", round(st, 4), round(mat, 4)))
    for z in zeilen:
        if not z: continue
        rechts = z["selbst_teil"] + z["gewinn_teil"] + z["fracht_teil"] + z["skonto_teil"] + z.get("mindestpreis_teil", 0)
        if abs(rechts - z["preis_teil"]) > 1e-6:
            befunde.append((seed, "Preisidentität", z["pos"], z["preis_teil"], rechts))
    prog = sum((z or {}).get("programmierung_anteil", 0) * (z or {}).get("stueck", 0) for z in zeilen)
    if abs(prog - summen["programmierung"]) > 0.01:
        befunde.append((seed, "Programmierung", prog, summen["programmierung"]))
    a = ausgabe.angebot(kopf2, pos, zeilen, k, e)
    if abs(a["netto"] - (summen["verkauf"] + a["rundung_cent"])) > 0.011:
        befunde.append((seed, "Netto", a["netto"], summen["verkauf"], a["rundung_cent"]))
    n += 1

# (5) Alternativposition (alt_kennung) in derselben Liste: Hauptpreise unverändert?
kopf = dict(kopf0); e = rechnen.einstellungen_angebot(kopf, E0)
_, erg1, z1, s1 = lauf(kopf, pos0, e)
p10 = next(p for p in pos0 if p["pos"] == 10)
alt = dict(p10, id=999999, alt_gruppe=p10["id"], alt_kennung="A", alt_status="offen", werkstoff_id="S235-10219")
_, erg2, z2, s2 = lauf(kopf, pos0 + [alt], e)
haupt1 = {z["pos"]: round(z["preis_teil"], 6) for z in z1 if z}
haupt2 = {z["pos"]: round(z["preis_teil"], 6) for z, p in zip(z2, pos0 + [alt]) if z and p.get("id") != 999999}
stangen_alt = sum(1 for s in erg2["stangen"] for t in s["teile"] if t.get("zeile") == len(pos0))
import collections
print(json.dumps(dict(faelle=n, arten=collections.Counter(b[1] for b in befunde), befunde=befunde[:6], anzahl=len(befunde),
                      alternative=dict(preise_gleich=haupt1 == haupt2, stangen_vorher=len(erg1["stangen"]),
                                       stangen_mit_alt=len(erg2["stangen"]), alt_teile_eingeplant=stangen_alt,
                                       verkauf_vorher=round(s1["verkauf"], 2), verkauf_mit_alt=round(s2["verkauf"], 2),
                                       abweichung={p: (haupt1[p], haupt2.get(p)) for p in haupt1 if haupt1[p] != haupt2.get(p)})),
                 ensure_ascii=False, indent=1, default=str))
db.schliessen()
