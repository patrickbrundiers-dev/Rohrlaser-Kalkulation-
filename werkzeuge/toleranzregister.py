"""Toleranzregister (Desktop Next Generation M1.5, Patrick 25.12.2026). Nur Entwicklung, ohne Qt und ohne OpenCascade.

Auftrag: „Geometrische Toleranzen müssen definiert sein.“ Die Toleranzen des Programms stehen als Konstanten in vielen
Modulen (STEP-Messung, Schneidweg, Erkennung …). Dieses Werkzeug liest den Quelltext (ohne ihn auszuführen), findet
jede Konstante auf Modulebene, deren Name eine Toleranz bezeichnet (Namensteil TOL, TOLERANZ, FUZZY oder EPS, z. B.
BILANZ_TOL, TOL_WAND, FUZZY), und schreibt die Übersicht docs/calculation/TOLERANZEN.md mit Wert und Kommentar der
Quellzeile. Die Werte bleiben an ihrer Stelle im Code: das Register doppelt sie nicht, es macht sie sichtbar.

tests/test_toleranzregister.py prüft, dass die Übersicht zum Code passt (eine geänderte oder neue Toleranz muss
im selben PR in der Übersicht erscheinen, damit Änderungen nachvollziehbar sind) und dass die Zahl der Toleranzen ohne
erklärenden Kommentar nicht steigt.

Aufruf: python werkzeuge/toleranzregister.py [--schreiben] [--pruefen]
  ohne Schalter  Übersicht auf stdout
  --schreiben    docs/calculation/TOLERANZEN.md neu schreiben
  --pruefen      Rückgabewert 1, wenn die Datei nicht zum Code passt
"""
import argparse
import ast
import re
import sys
import tokenize
from pathlib import Path

HIER = Path(__file__).resolve().parent
PROGRAMM = HIER.parent / "programm"
ORDNER = ("step_messung", "rohrlaser", "rl_auslastung")
DATEI = HIER.parent / "docs" / "calculation" / "TOLERANZEN.md"
MUSTER = re.compile(r"(^|_)(TOL|TOLERANZ|FUZZY|EPS)(_|$)")


def _kommentare(pfad):
    """{Zeilennummer: Kommentartext} der Datei (Kommentar am Zeilenende, ohne '#')."""
    erg = {}
    with open(pfad, "rb") as f:
        for tok in tokenize.tokenize(f.readline):
            if tok.type == tokenize.COMMENT:
                erg[tok.start[0]] = tok.string.lstrip("#").strip()
    return erg


def _zahl(knoten):
    """Zahlenwert eines Ausdrucks aus Zahlen (auch -1e-3), sonst None."""
    if isinstance(knoten, ast.Constant) and isinstance(knoten.value, (int, float)) \
            and not isinstance(knoten.value, bool):
        return knoten.value
    if isinstance(knoten, ast.UnaryOp) and isinstance(knoten.op, ast.USub):
        w = _zahl(knoten.operand)
        return None if w is None else -w
    return None


def toleranzen(programm=PROGRAMM):
    """Liste von (Ordner/Datei, Name, Wert, Kommentar), sortiert nach Datei und Name."""
    erg = []
    for ordner in ORDNER:
        for pfad in sorted((Path(programm) / ordner).glob("*.py")):
            baum = ast.parse(pfad.read_text(encoding="utf-8"))
            kommentare = None
            for s in baum.body:
                if not (isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name)):
                    continue
                name = s.targets[0].id
                wert = _zahl(s.value)
                if not name.isupper() or wert is None or not MUSTER.search(name):
                    continue
                if kommentare is None:
                    kommentare = _kommentare(pfad)
                erg.append((f"{ordner}/{pfad.name}", name, wert, kommentare.get(s.lineno, "")))
    return sorted(erg, key=lambda z: (z[0], z[1]))


def _zelle(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def markdown(liste):
    ohne = sum(1 for z in liste if not z[3])
    zeilen = [
        "# Toleranzregister",
        "",
        "Automatisch erzeugt aus dem Quelltext (`python werkzeuge/toleranzregister.py --schreiben`), nicht von Hand",
        "bearbeiten. Erfasst sind Konstanten auf Modulebene, deren Name eine Toleranz bezeichnet (TOL, TOLERANZ, FUZZY,",
        "EPS). Einheit und Bedeutung stehen im Kommentar der Quellzeile. Eine Toleranz zu ändern ist eine fachliche",
        "Änderung: nur mit Begründung im PR und, wenn sich Ergebnisse ändern, mit Vorher/Nachher und Patricks Freigabe",
        "(`docs/calculation/VALIDATION_STRATEGY.md`).",
        "",
        f"{len(liste)} Toleranzen in {len({z[0] for z in liste})} Modulen, davon {ohne} ohne Kommentar.",
        "",
        "| Modul | Name | Wert | Kommentar im Code |",
        "|---|---|---:|---|",
    ]
    zeilen += [f"| `{z[0]}` | `{z[1]}` | {z[2]!r} | {_zelle(z[3])} |" for z in liste]
    return "\n".join(zeilen) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--schreiben", action="store_true")
    ap.add_argument("--pruefen", action="store_true")
    a = ap.parse_args(argv)
    text = markdown(toleranzen())
    if a.schreiben:
        DATEI.write_text(text, encoding="utf-8")
        print(f"geschrieben: {DATEI}")
        return 0
    if a.pruefen:
        alt = DATEI.read_text(encoding="utf-8") if DATEI.exists() else ""
        if alt != text:
            print("Toleranzregister passt nicht zum Code: python werkzeuge/toleranzregister.py --schreiben")
            return 1
        print("Toleranzregister aktuell")
        return 0
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
