"""Rundreise Editor → STEP-Export → Messung → Übernahme (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“,
Phase 3, Paket J2; Patrick 16.12.2026). Volle Liste: werkzeuge/rundreise.py.

- RD1 Toleranz der Grundformen: ein exakter Kreis/ein exaktes Langloch aus der Messung (ausgedünnt auf 0,05 mm,
  gerundet auf 0,01 mm) bleibt auf der ebenen Wand eines Kastenprofils Bohrung/Langloch; eine echte Abweichung
  (Ellipse, verschobene Kante) bleibt Sonderkontur; ohne Spielraum (Rundrohr) bleibt es streng.
- RD2 Rundreise ausgewählter Teile: Profil, Länge, Schneidweg, Konturarten und Gegenprobe wie im Editor
  (QR 40x2 r4 Langloch, QR 30x1,5 scharfkantig Bohrung am Rand, RE 120x60x6 r3 Gehrung 3D, Rundrohr, U-Profil).
- RD3 Gegenprobe mit genauen Linien der STEP (netz 'lg').

Braucht PostgreSQL und OpenCascade wie die anderen STEP-Tests.
"""
import math
import os
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import step, step_gegenprobe  # noqa: E402

FEHLER = []


def ok(t):
    print("OK    ", t)


def pruefe(bed, text):
    if bed:
        ok(text)
    else:
        print("FEHLER", text)
        FEHLER.append(text)


# RD1 – gemessener Umriss der Bohrung Ø 7,5 auf QR 30x1,5 scharfkantig (Rundreise 16.12.2026): Lücke zwischen
# (-3,46|-1,46) und (-2,80|-2,50) über 18,9° = 0,051 mm Sehne – war Sonderkontur
KREIS = [[-3.75, 0.0], [-3.68, -0.74], [-3.46, -1.46], [-2.8, -2.5], [-2.25, -3.0], [-1.62, -3.39], [-0.92, -3.64],
         [-0.19, -3.75], [0.56, -3.71], [1.28, -3.53], [1.95, -3.21], [2.54, -2.76], [3.03, -2.21], [3.41, -1.57],
         [3.65, -0.86], [3.75, -0.13], [3.7, 0.61], [3.5, 1.33], [3.17, 2.0], [2.72, 2.58], [2.15, 3.07],
         [1.51, 3.43], [0.8, 3.66], [0.06, 3.75], [-0.68, 3.69], [-1.39, 3.48], [-2.05, 3.13], [-2.63, 2.67],
         [-3.11, 2.1], [-3.46, 1.44], [-3.68, 0.74]]
A = step.UMRISS_AUSDUENNUNG
T = step.GRUNDFORM_TOL
pruefe(step._kreis_abweichung(KREIS, 7.5) > T, "RD1 Kreis streng (Rundrohr): Sehne 0,051 zählt")
pruefe(step._kreis_abweichung(KREIS, 7.5, A) <= T, "RD1 Kreis auf ebener Kastenwand: bleibt Bohrung")
ellipse = [[3.75 * 1.03 * math.cos(t), 3.75 / 1.03 * math.sin(t)] for t in (2 * math.pi * i / 48 for i in range(48))]
pruefe(step._kreis_abweichung(ellipse, 7.5, A) > T, "RD1 Ellipse ±3 % bleibt Sonderkontur trotz Spielraum")


def langloch(lg, br, n=96, innen=0.0, dx=0.0):
    """Langloch lg × br als Punktfolge (Halbkreise mit n/2 Punkten), Bogen links um innen nach innen gerückt."""
    r, h = br / 2, (lg - br) / 2
    pts = []
    for i in range(n):
        t = 2 * math.pi * i / n
        cx, cy = math.cos(t), math.sin(t)
        rr = r - (innen if cx < 0 else 0.0)
        pts.append([round(math.copysign(h, cx) + rr * cx + dx, 2), round(rr * cy, 2)])
    return pts


# Messpunkte bis 0,054 innen (Sehnenzug am Bogen, Rundreise QR 40x2 r4: 0,0534) -> Langloch; 0,1 daneben -> nicht
pruefe(step._grundform_abweichung(langloch(30, 8, innen=0.053), "Langloch", 30, 8, True) > T,
       "RD1 Langloch streng: 0,053 innen zählt")
pruefe(step._grundform_abweichung(langloch(30, 8, innen=0.053), "Langloch", 30, 8, True, ausduennung=A) <= T,
       "RD1 Langloch auf ebener Kastenwand: 0,053 innen bleibt Langloch")
pruefe(step._grundform_abweichung(langloch(30, 8, dx=0.1), "Langloch", 30, 8, True, ausduennung=A) > T,
       "RD1 Langloch 0,1 mm verschoben bleibt Sonderkontur")

# RD3 – Gegenprobe vergleicht gegen die genauen Linien
pruefe(step_gegenprobe.GENAUE_LINIEN, "RD3 Gegenprobe mit genauen Linien der STEP")

# RD2 – Rundreise
import rundreise  # noqa: E402

TEILE = ("QR 40x2 r4", "QR 30x1,5 r0", "RE 120x60x6 r3", "RR 42,4x2", "U 60x30x4")
faelle = [f for f in rundreise.faelle() if f["id"] in TEILE]
pruefe(len(faelle) == len(TEILE), f"RD2 {len(faelle)} Teile ausgewählt")
for e in rundreise.lauf(faelle, melden=lambda t: None):
    w = e["werte"]
    pruefe(not e["befunde"], f"RD2 {e['id']}: {'; '.join(e['befunde']) or 'wie im Editor'} "
                             f"(Schneidweg {w.get('schnitt_alt')} / {w.get('schnitt_neu')}, "
                             f"Gegenprobe {w.get('gegenprobe')})")

if FEHLER:
    print(f"\n{len(FEHLER)} Fehler")
    sys.exit(1)
print("\nAlle Rundreise-Prüfungen bestanden.")
