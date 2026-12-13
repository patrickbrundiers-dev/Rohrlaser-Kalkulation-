"""Algorithmus 2.0 Paket 5 (E-4): Vorher/Nachher der Fertigungsprüfung Loch/Steg.

Vorher = alles unter dem Grenzwert der Regel (1,0 bzw. 1,5 × Wand) in der Regelstufe (WARNUNG).
Nachher = unter der Maschinengrenze (0,7 × Wand) WARNUNG, darüber bis zum Grenzwert HINWEIS.
Der alte Stand entspricht genau einer Maschine mit sehr hoher Maschinengrenze (fb_loch_faktor/fb_steg_faktor 99),
deshalb rechnet das Skript beide Stände im selben Programmstand.

Aufruf: python docs/system-audit/p5_2026-12-11/dfm_liste.py MESSORDNER [...]   (Ordner mit *.txt der STEP-Messung,
z. B. aus werkzeuge/step_benchmark.py lauf); ohne Ordner nur das Raster.
Preise ändern sich nicht: die Prüfung setzt nur Stufe und Text der Befunde (Ampel, Status der Position).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "programm"))

from rohrlaser import dfm, schneidweg as sw, step  # noqa: E402

ALT = dict(fb_loch_faktor=99, fb_steg_faktor=99)
REGELN = (dfm.BOHRUNG_KLEIN, dfm.STEG)


def stufen(p, profil, maschine):
    return [(b.regel, b.stufe) for b in dfm.rohr(p, profil, maschine) if b.regel in REGELN]


def raster():
    print("## Raster Quadratrohr 40 × 40, Bohrung allein bzw. drei Bohrungen Ø 10 mit Steg s\n")
    print("| Wand | Bohrung Ø | vorher | nachher |\n|---:|---:|---|---|")
    for w in (1.5, 2, 3, 4, 5):
        prof = dict(form="Quadratrohr", a=40, b=40, wand=w)
        for f in (0.6, 0.7, 0.8, 0.9, 1.0):
            d = round(f * w, 2)
            p = dict(laenge=500, technik=json.dumps(dict(quelle=sw.QUELLE, konturen=[
                dict(art=sw.BOHRUNG, anzahl=1, d=d, x=100, seite="oben")])))
            print(f"| {w:g} | {d:g} | {stufen(p, prof, ALT) or '–'} | {stufen(p, prof, None) or '–'} |")
    print("\n| Wand | Steg mm | vorher | nachher |\n|---:|---:|---|---|")
    for w in (1.5, 2, 3, 4):
        prof = dict(form="Quadratrohr", a=40, b=40, wand=w)
        for f in (0.5, 0.7, 1.0, 1.4, 1.5):
            s = round(f * w, 2)
            p = dict(laenge=500, technik=json.dumps(dict(quelle=sw.QUELLE, konturen=[
                dict(art=sw.BOHRUNG, anzahl=3, d=10, x=100, abstand=10 + s, seite="oben")])))
            print(f"| {w:g} | {s:g} | {stufen(p, prof, ALT) or '–'} | {stufen(p, prof, None) or '–'} |")


def messungen(ordner):
    gleich = anders = 0
    zeilen = []
    dateien = sorted(t for o in ordner for t in Path(o).glob("*.txt"))
    for txt in dateien:
        for i, m in enumerate(step.lies_messwerte(txt)):
            form = m.get("form")
            try:
                wand = step._wand(m)
                rechner = step.rechner_eingaben(m, form, m.get("abm_a"), m.get("abm_b"))
            except Exception:       # Messzeile ohne Rohr (Blech, Sonderteil): nicht Teil der Prüfung
                continue
            if not rechner or not wand:
                continue
            prof = dict(form=form, a=step._z(m, "abm_a"), b=step._z(m, "abm_b") or step._z(m, "abm_a"), wand=wand)
            p = dict(laenge=step._z(m, "laenge"), technik=json.dumps(rechner))
            try:
                vor, nach = stufen(p, prof, ALT), stufen(p, prof, None)
            except Exception as ex:
                zeilen.append(f"| {txt.stem} #{i + 1} | Fehler {ex} | |")
                continue
            if vor == nach:
                gleich += 1
            else:
                anders += 1
                zeilen.append(f"| {txt.stem} #{i + 1} | {vor} | {nach} |")
    print(f"\n## STEP-Messungen: {gleich + anders} Rohrteile, {gleich} gleich, {anders} anders\n")
    if zeilen:
        print("| Teil | vorher | nachher |\n|---|---|---|")
        print("\n".join(zeilen))


if __name__ == "__main__":
    raster()
    if sys.argv[1:]:
        messungen(sys.argv[1:])
