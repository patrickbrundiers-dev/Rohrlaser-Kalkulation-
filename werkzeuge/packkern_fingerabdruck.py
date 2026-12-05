"""Fingerabdruck des Packkerns (C-2026-004 P5): packt einen festen Satz synthetischer Fälle und gibt je Fall eine
Prüfsumme des vollständigen Ergebnisses von paletten.packen aus (Paletten, Inhalt, Gewichte, Höhen, Geometrie,
Hinweise). Vor und nach einer Optimierung aufrufen; die Ausgaben müssen gleich sein (bitgleich).

    python3 werkzeuge/packkern_fingerabdruck.py [Anzahl Fälle, Vorgabe 400] > fingerabdruck.txt
"""
import hashlib
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "programm"))
from rohrlaser import paletten  # noqa: E402

EUR = dict(lht_id="EUR", bezeichnung="Europalette", art="Palette", laenge=1200, breite=800, hoehe=144,
           eigengewicht=25, nutzlast=1000, max_laenge=1160, aktiv="ja")
IND = dict(lht_id="IND", bezeichnung="Industriepalette", art="Palette", laenge=1200, breite=1000, hoehe=144,
           eigengewicht=30, nutzlast=1200, max_laenge=1160, aktiv="ja")
GB = dict(lht_id="GB", bezeichnung="Gitterbox", art="Gitterbox", laenge=1240, breite=835, hoehe=970, eigengewicht=85,
          nutzlast=1000, max_laenge=1240, aktiv="ja")
LG = dict(lht_id="LG", bezeichnung="Langgut", art="Langgut", laenge=6000, breite=800, hoehe=144, eigengewicht=40,
          nutzlast=1500, max_laenge=12000, aktiv="ja")
LHT = [EUR, IND, GB, LG]
FORMEN = [("Quadratrohr", 20, 20), ("Quadratrohr", 40, 40), ("Quadratrohr", 60, 60), ("Rechteckrohr", 60, 40),
          ("Rechteckrohr", 80, 40), ("Rundrohr", 30, 30), ("Rundrohr", 48.3, 48.3), ("U-Profil", 50, 38),
          ("Winkel", 40, 40), ("Flachstahl", 40, 8)]


def fall(rnd):
    n = rnd.choice([1, 2, 3, 5, 8, 15, 40, 120])
    pos, werte = [], []
    for i in range(n):
        form, a, b = rnd.choice(FORMEN)
        laenge = rnd.choice([150, 400, 800, 1100, 1500, 2400, 3000, 6000])
        pos.append(dict(id=i + 1, pos=(i + 1) * 10, artikel=f"A{i + 1}", stueck=rnd.randint(1, 400 if n < 10 else 30),
                        laenge=laenge))
        werte.append(dict(gewicht=round(rnd.uniform(0.1, 30), 3), profil_abm=(form, a, b, rnd.choice([2, 3, 4])),
                          grundwerkstoff=rnd.choice(["Stahl", "Stahl", "Edelstahl"])))
    einst = dict(palette_packkern="ja", palette_mischen=rnd.choice(["alle", "rest", "nein", None]),
                 palette_drehen=rnd.choice(["ja", "nein"]), palette_max_artikel=rnd.choice([None, 0, 2, 4]),
                 palette_verschachteln=rnd.choice(["ja", "nein"]))
    return pos, werte, rnd.choice(["EUR", "IND", "GB"]), rnd.choice(["LG", None]), einst


def abdruck(e):
    return hashlib.sha256(json.dumps(e, sort_keys=True, default=repr).encode("utf-8")).hexdigest()[:20]


def main(anzahl):
    rnd = random.Random(2026004)
    for k in range(anzahl):
        pos, werte, std, lg, einst = fall(rnd)
        print(k, abdruck(paletten.packen(pos, werte, LHT, std, lg, einst)))


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 400)
