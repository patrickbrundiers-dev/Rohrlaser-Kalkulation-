"""Algorithmus 2.0 Paket 3: Schnittlängen aller Endkonturarten und 3D-Enden je Profil als JSON (Vorher/Nachher AA-02).

Aufruf: python docs/system-audit/p3_2026-12-11/endkontur_liste.py ZIEL.json
Vorher/Nachher: einmal auf dem alten Stand, einmal auf dem neuen ausführen und die zwei Dateien vergleichen
(python docs/system-audit/p3_2026-12-11/endkontur_liste.py --vergleich VORHER.json NACHHER.json).
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "programm"))

from rohrlaser import endkontur as ek, optimierung as opt, schneidweg as sw, skizze as sk  # noqa: E402

PROFILE = [dict(form="Quadratrohr", a=40, b=40, wand=3), dict(form="Quadratrohr", a=60, b=60, wand=3),
           dict(form="Quadratrohr", a=100, b=100, wand=6), dict(form="Rechteckrohr", a=60, b=40, wand=3),
           dict(form="Rechteckrohr", a=80, b=40, wand=3), dict(form="Rechteckrohr", a=120, b=60, wand=5),
           dict(form="Rundrohr", a=42.4, b=42.4, wand=2), dict(form="Rundrohr", a=60.3, b=60.3, wand=3),
           dict(form="Flachoval", a=60, b=30, wand=2)]
KONTUREN = [dict(typ=ek.SCHRAEG, tiefe=20), dict(typ=ek.V_SPITZE, tiefe=25), dict(typ=ek.V_KERBE, tiefe=15, breite=20),
            dict(typ=ek.U_KERBE, tiefe=15, breite=20), dict(typ=ek.U_ZUNGE, tiefe=20, breite=30),
            dict(typ=ek.S_KURVE, tiefe=15), dict(typ=ek.BOGEN_VEX, tiefe=10), dict(typ=ek.BOGEN_KAV, tiefe=10),
            dict(typ=ek.STUFEN, stufen=[[20, 10], [40, 20]]), dict(typ=ek.FREI, punkte=[[-30, 0], [0, 15], [30, 5]]),
            dict(typ=ek.FREI_S, punkte=[[0, 0], [60, 12], [120, 0], [180, 12]]),
            dict(typ=ek.KOMBI, teile=[dict(typ=ek.SCHRAEG, tiefe=10), dict(typ=ek.V_KERBE, tiefe=15, breite=20)])]


def liste():
    out = {}
    for p in PROFILE:
        prof = sw.mit_radius(p, {})
        name = f"{p['form']} {p['a']:g}x{p['b']:g}x{p['wand']:g}"
        try:
            qs = sk.Querschnitt(prof)
            gerade = opt.schnittlaenge(p["form"], p["a"], p["b"], p["wand"], r=prof.get("radius") or None)
        except Exception as ex:      # Profil hier nicht darstellbar: vermerken
            out[name] = f"nicht prüfbar: {ex}"
            continue
        out[f"{name} | gerade"] = round(gerade, 4)
        for k in KONTUREN:
            out[f"{name} | {k['typ']}"] = round(ek.schnittlaenge(qs, k, gerade), 4)
        if p["form"] in sw.GESCHLOSSEN_3D:
            for w in (30, 45, 60):
                t = math.tan(math.radians(w))
                for ach, f in (("x", ["E", t, 0.0, 0.0]), ("y", ["E", 0.0, t, 0.0])):
                    v = sw.ende_3d(prof, [f], "max")
                    out[f"{name} | 3D-Ende eben {w}° {ach}"] = None if v is None else round(v, 4)
    return out


def vergleich(a, b):
    va, vb = json.load(open(a)), json.load(open(b))
    print("| Fall | vorher mm | nachher mm | Δ mm | Δ % |\n|---|---:|---:|---:|---:|")
    gleich = 0
    for k in va:
        x, y = va[k], vb.get(k)
        if x == y:
            gleich += 1
            continue
        if isinstance(x, float) and isinstance(y, float):
            print(f"| {k} | {x:.2f} | {y:.2f} | {y - x:+.2f} | {100 * (y - x) / x:+.2f} |")
        else:
            print(f"| {k} | {x} | {y} | | |")
    print(f"\n{gleich} von {len(va)} Werten unverändert.")


if __name__ == "__main__":
    if sys.argv[1] == "--vergleich":
        vergleich(sys.argv[2], sys.argv[3])
    else:
        json.dump(liste(), open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
