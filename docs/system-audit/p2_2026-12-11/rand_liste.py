"""Algorithmus 2.0 Paket 2b: Vorher/Nachher der Regel „Kontur zu nah am Rand“ mit der echten Schnittlinie der Enden.

Vorher = Abstand zur Spitze (x = 0 bzw. Länge), nachher = Abstand zur Schnittlinie an der Stelle der Kontur
(Gehrung, Sattel, Durchdringung, Endkontur). Beide Stände im selben Programmstand (vorher: dfm._endlinien aus).

Aufruf: python docs/system-audit/p2_2026-12-11/rand_liste.py MESSORDNER [...]   (*.txt der STEP-Messung)
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "programm"))

from rohrlaser import dfm, step  # noqa: E402

NEU = dfm._endlinien


def befunde(p, prof, alt):
    dfm._endlinien = (lambda qs, e: [None, None]) if alt else NEU
    dfm._rohr.cache_clear()
    try:
        return [(b.regel, b.stufe, b.text) for b in dfm.rohr(p, prof) if b.regel == dfm.RAND]
    finally:
        dfm._endlinien = NEU


def main(ordner):
    gleich, zeilen = 0, []
    for txt in sorted(t for o in ordner for t in Path(o).glob("*.txt")):
        for i, m in enumerate(step.lies_messwerte(txt)):
            try:
                wand = step._wand(m)
                r = step.rechner_eingaben(m, m.get("profilform"), m.get("abm_a"), m.get("abm_b"))
            except Exception:       # kein Rohr (Blech, Sonderteil)
                continue
            if not r or not wand:
                continue
            prof = dict(form=m.get("profilform"), a=step._z(m, "abm_a"),
                        b=step._z(m, "abm_b") or step._z(m, "abm_a"), wand=wand)
            p = dict(laenge=step._z(m, "laenge"), technik=json.dumps(r))
            try:
                vor, nach = befunde(p, prof, True), befunde(p, prof, False)
            except Exception as ex:
                zeilen.append(f"| {txt.stem} #{i + 1} | Fehler {type(ex).__name__} | |")
                continue
            if vor == nach:
                gleich += 1
            else:
                zeilen.append(f"| {txt.stem} #{i + 1} | {vor[0][2] if vor else '–'} | {nach[0][2] if nach else '–'} |")
    print(f"{gleich + len(zeilen)} Rohrteile, {gleich} gleich, {len(zeilen)} anders\n")
    if zeilen:
        print("| Teil | vorher | nachher |\n|---|---|---|\n" + "\n".join(zeilen))


if __name__ == "__main__":
    main(sys.argv[1:])
