"""Drehprobe der STEP-Messung (Auftrag Abwicklungskern 01.12.2026, Abschnitt 19.3 Rotationsinvarianz).

Jeder Körper einer Prüf-STEP mit genau einem Körper wird starr gedreht und verschoben (feste Zufallslagen, bis 5 m
vom Ursprung), erneut gemessen und mit der Messung in Dateilage verglichen: Profil, Maße, Querschnitt, Länge,
Schneidweg, Enden (ohne Reihenfolge A/B), Innenkonturen, Bohrungen und je Kontur Art und Schnittlänge. Ein Teil darf
durch eine andere Lage im Raum keine andere Abwicklung bekommen.

Aufruf:
    python werkzeuge/drehprobe.py ORDNER_ODER_DATEI … [--lagen 3] [--modus an|aus] [--json ERGEBNIS.json]
Rückgabewert 0 = alle Lagen gleich, 1 = mindestens eine Abweichung. Reine Netz-STEP (Name mit „Netz“) werden
ausgelassen (die Messung im Programm misst sie nicht, koerper_messen/nur_netz).
"""
import argparse
import json
import random
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(WURZEL / "programm" / "step_messung")]

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec  # noqa: E402

import step_abwicklungskern as ak  # noqa: E402
import step_geometrie as g  # noqa: E402

TOL_MM = 0.01
TOL_REL = 1e-5


def werte(t):
    ks = sorted((("Ende" if str(k.get("art", "")).startswith("Ende") else str(k.get("art", ""))),
                 round(k.get("schnittlaenge") or 0.0, 2)) for k in (t.konturen_liste or []))
    return dict(profil=t.profilform, a=t.abm_a, b=t.abm_b, s=t.wandstaerke, fl=t.flaeche, l=t.laenge,
                sw=t.schneidweg, n=t.konturen, enden=sorted([t.ende_a, t.ende_b]), innen=t.innen,
                bohrungen=sorted((t.bohrungen or {}).items()), ks=ks)


def _zahl_gleich(x, y):
    return abs(x - y) <= max(TOL_MM, TOL_REL * abs(x))


def unterschiede(a, b):
    out = []
    for k, x in a.items():
        y = b[k]
        if isinstance(x, float):
            ok = _zahl_gleich(x, y)
        elif k == "enden":
            ok = all(_zahl_gleich(p, q) for p, q in zip(x, y))
        elif k == "ks":
            ok = len(x) == len(y) and all(p[0] == q[0] and abs(p[1] - q[1]) <= 2 * TOL_MM for p, q in zip(x, y))
        else:
            ok = x == y
        if not ok:
            out.append([k, repr(x)[:120], repr(y)[:120]])
    return out


def lagen(n, zufall):
    for _ in range(n):
        tr = gp_Trsf()
        achse = gp_Dir(zufall.uniform(-1, 1), zufall.uniform(-1, 1), zufall.uniform(-1, 1) or 0.1)
        tr.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), achse), zufall.uniform(0.1, 6.2))
        tv = gp_Trsf()
        tv.SetTranslation(gp_Vec(*(zufall.uniform(-5000, 5000) for _ in range(3))))
        yield tv.Multiplied(tr)


def probe(pfad, n=3, zufall=None):
    zufall = zufall or random.Random(7)
    koerper = g.lies_step(str(pfad))
    if len(koerper) != 1:
        return None
    a = werte(g.analysiere(koerper[0], pfad.name))
    out = []
    for nr, tr in enumerate(lagen(n, zufall)):
        try:
            b = werte(g.analysiere(BRepBuilderAPI_Transform(koerper[0], tr, True).Shape(), pfad.name))
            out.append(dict(lage=nr, unterschiede=unterschiede(a, b)))
        except Exception as e:  # noqa: BLE001 – ein Fehler in einer Lage ist selbst ein Befund
            out.append(dict(lage=nr, unterschiede=[["fehler", f"{type(e).__name__}: {e}"[:120], ""]]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pfade", nargs="+")
    ap.add_argument("--lagen", type=int, default=3)
    ap.add_argument("--modus", choices=("an", "aus"), default="an")
    ap.add_argument("--json")
    x = ap.parse_args(argv)
    ak.modus_setzen(x.modus)
    dateien = []
    for p in map(Path, x.pfade):
        dateien += sorted(q for q in p.rglob("*") if q.suffix.lower() in (".step", ".stp")) if p.is_dir() else [p]
    zufall = random.Random(7)
    erg, n_lagen, n_gleich = {}, 0, 0
    for p in dateien:
        if "Netz" in p.name:
            continue
        try:
            r = probe(p, x.lagen, zufall)
        except Exception as e:  # noqa: BLE001 – nicht lesbare Prüfdateien sind gewollt
            print(f"{p.name}: nicht messbar ({type(e).__name__})", flush=True)
            continue
        if r is None:
            continue
        erg[p.name] = r
        for lage in r:
            n_lagen += 1
            n_gleich += not lage["unterschiede"]
            if lage["unterschiede"]:
                print(f"{p.name} Lage {lage['lage']}: {lage['unterschiede']}", flush=True)
    print(f"Drehprobe: {len(erg)} Teile, {n_lagen} Lagen, gleich {n_gleich}, abweichend {n_lagen - n_gleich}")
    if x.json:
        Path(x.json).write_text(json.dumps(erg, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0 if n_gleich == n_lagen else 1


if __name__ == "__main__":
    sys.exit(main())
