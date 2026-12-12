"""Längenbilanz STEP ↔ Schneidweg-Rechner (Algorithmus 2.0 Paket 3, Audit 11.12.2026 Empfehlung P3).

Für jedes ebene Ende (gerade, Gehrung über eine Achse) jedes Rohrs (Rund-, Quadrat-, Rechteckrohr) einer
STEP-Benchmark-Messung (werkzeuge/step_benchmark.py lauf … ZIEL) wird die gemessene Schnittlänge mit der Formel des
Schneidweg-Rechners (schneidweg.ende) für dasselbe Profil, denselben Winkel und den gemessenen Eckradius verglichen.
Der Eckradius steht nicht im JSON; er folgt aus dem gemessenen Konturumfang: U = 2 (a + b) − (8 − 2π) r.
Beide Welten müssen dieselbe Länge liefern; eine Abweichung über TOL zeigt einen Rechenfehler in einer von beiden
(so wurde AA-01 gefunden: E08 RR 60,3 Gehrung 80° 730,27 statt 722,37 mm).

Aufruf: python werkzeuge/laengenbilanz.py MESSUNG_ORDNER [--tol 0.02] [--bericht DATEI.md]
Ergebnis 0 = alle Enden in der Toleranz, 1 = Abweichungen (Liste im Bericht bzw. auf der Konsole).
"""
import argparse
import glob
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))

from rohrlaser import schneidweg as sw  # noqa: E402

FORMEN = ("Rundrohr", "Quadratrohr", "Rechteckrohr")
# Prüfteile, deren STEP bewusst von der Profilformel abweicht (die STEP ist maßgeblich, Grundregel 25.10.)
AUSNAHMEN = {"G01_RR60x3_facettiert": "Rohr aus ebenen Facetten: Umfang der STEP ist nicht π · d"}


def eckradius(k, form, a, b):
    """Gemessener Außenradius aus dem Konturumfang (0 = scharfkantig); None, wenn nicht bestimmbar."""
    u = k.get("kontur_umfang")
    if form == "Rundrohr" or not isinstance(u, (int, float)) or u <= 0:
        return None
    r = (2 * (a + b) - u) / (8 - 2 * math.pi)
    return max(0.0, round(r, 3)) if r > -0.05 else None


def enden(messung):
    """[(Datei, Körper, Ende, Form, Winkel, gemessen, Rechner)] aller vergleichbaren Enden."""
    out = []
    for f in sorted(glob.glob(str(Path(messung) / "*.json"))):
        try:
            d = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for dat in d.get("dateien") or ():
            if any(n in str(dat.get("datei")) for n in AUSNAHMEN):
                continue
            for k in dat.get("koerper") or ():
                form = k.get("profiltyp")
                masse = k.get("aussenmasse") or {}
                a = masse.get("a") or masse.get("durchmesser")
                if form not in FORMEN or not a:
                    continue
                a = float(a)
                b = float(masse.get("b") or a)
                prof = dict(form=form, a=a, b=b, wand=(k.get("wandstaerke") or {}).get("wert"))
                r = eckradius(k, form, a, b)
                if form != "Rundrohr":
                    if r is None:
                        continue
                    prof["r_aussen"] = r
                for e in k.get("enden") or ():
                    if e.get("form") not in ("gerade", "Gehrung") or not e.get("schnittlaenge"):
                        continue
                    w = float(e.get("gehrung") or 0.0)
                    if w >= 89:
                        continue
                    t = math.tan(math.radians(w))       # schraeg statt ende: auch Gehrungen ab 80° (E08)
                    werte = [sw.schraeg(prof, t, 0.0)[0], sw.schraeg(prof, 0.0, t)[0]]
                    rechner = min(werte, key=lambda v: abs(v - e["schnittlaenge"]))
                    out.append((Path(str(dat.get("datei") or f)).stem, k.get("nr"), e.get("art"), e.get("form"), w,
                                float(e["schnittlaenge"]), round(rechner, 3)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("messung")
    ap.add_argument("--tol", type=float, default=0.02)
    ap.add_argument("--bericht")
    x = ap.parse_args()
    liste = enden(x.messung)
    schlecht = [z for z in liste if abs(z[5] - z[6]) > x.tol]
    zeilen = ["# Längenbilanz STEP ↔ Schneidweg-Rechner", "",
              f"{len(liste)} ebene Enden verglichen, **{len(schlecht)}** über {x.tol} mm.", "",
              "| Datei | Körper | Ende | Form | Winkel | STEP mm | Rechner mm | Δ mm |", "|---|---:|---|---|---:|---:|---:|---:|"]
    for z in sorted(liste, key=lambda z: -abs(z[5] - z[6]))[:max(20, len(schlecht))]:
        zeilen.append(f"| {z[0]} | {z[1]} | {z[2]} | {z[3]} | {z[4]:g} | {z[5]:.2f} | {z[6]:.2f} | {z[5] - z[6]:+.3f} |")
    text = "\n".join(zeilen) + "\n"
    if x.bericht:
        Path(x.bericht).write_text(text, encoding="utf-8")
    print(text if schlecht or not x.bericht else zeilen[2])
    return 1 if schlecht else 0


if __name__ == "__main__":
    sys.exit(main())
