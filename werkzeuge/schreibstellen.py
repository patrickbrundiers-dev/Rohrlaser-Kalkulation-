"""Schreibstellen an angebote/positionen finden (Plan „Serverbetrieb robuster“, S0 = Stufe A des Konzepts
„Schreiben nur über Serverfunktionen“, Update-Plan E4 vom 24.12.2026: Server-Rechte zunächst nur messen).

Nur lesend: durchsucht programm/rohrlaser/*.py nach SQL, das die Tabellen angebote oder positionen schreibt
(INSERT, UPDATE, DELETE, auch mit Tabellennamen aus Konstanten wie ANGEBOTE/POSITIONEN), und ordnet jede Stelle
der umgebenden Funktion zu. Ausgabe als Markdown-Tabelle (für docs/system-audit/SCHREIBSTELLEN_ANGEBOTE_2512.md)
oder mit --json als Liste.

  python werkzeuge/schreibstellen.py [--json]
"""
import ast
import json
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent / "programm" / "rohrlaser"
TABELLEN = ("angebote", "positionen")
_ART = r"(INSERT\s+(?:OR\s+\w+\s+)?INTO|UPDATE|DELETE\s+FROM)"
_MUSTER = re.compile(_ART + r"\s+[\"'{]?(\w+)", re.IGNORECASE)


def _konstanten(baum):
    """Modulweite Konstanten NAME = "angebote" (für f"UPDATE {NAME} …")."""
    out = {}
    for k in baum.body:
        if isinstance(k, ast.Assign) and isinstance(k.value, ast.Constant) and isinstance(k.value.value, str):
            for z in k.targets:
                if isinstance(z, ast.Name):
                    out[z.id] = k.value.value
    return out


def _funktionen(baum):
    """[(erste, letzte Zeile, Name)] aller Funktionen (Methoden als Klasse.Name)."""
    out = []

    def gehen(knoten, praefix=""):
        for k in ast.iter_child_nodes(knoten):
            if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append((k.lineno, k.end_lineno, praefix + k.name))
                gehen(k, praefix + k.name + ".")
            elif isinstance(k, ast.ClassDef):
                gehen(k, praefix + k.name + ".")
            else:
                gehen(k, praefix)
    gehen(baum)
    return out


def _funktion(funktionen, zeile):
    passend = [f for f in funktionen if f[0] <= zeile <= f[1]]
    return min(passend, key=lambda f: f[1] - f[0])[2] if passend else "(Modul)"


def finden(wurzel=WURZEL):
    stellen = []
    for p in sorted(Path(wurzel).glob("*.py")):
        quelle = p.read_text(encoding="utf-8", errors="replace")
        try:
            baum = ast.parse(quelle)
        except SyntaxError:
            continue
        konst = _konstanten(baum)
        funk = _funktionen(baum)
        for nr, zeile in enumerate(quelle.splitlines(), 1):
            for m in _MUSTER.finditer(zeile):
                name = m.group(2)
                tabelle = konst.get(name, name).lower()
                if tabelle not in TABELLEN:
                    continue
                art = m.group(1).split()[0].upper()
                stellen.append(dict(datei=p.name, zeile=nr, funktion=_funktion(funk, nr), art=art, tabelle=tabelle))
    return stellen


def markdown(stellen):
    je_datei = {}
    for s in stellen:
        je_datei.setdefault(s["datei"], []).append(s)
    z = [f"{len(stellen)} Stellen in {len(je_datei)} Dateien.", "",
         "| Datei | Stellen | INSERT | UPDATE | DELETE | Funktionen |", "|---|---|---|---|---|---|"]
    for d, liste in sorted(je_datei.items(), key=lambda x: -len(x[1])):
        n = {a: sum(1 for s in liste if s["art"] == a) for a in ("INSERT", "UPDATE", "DELETE")}
        funk = sorted({s["funktion"] for s in liste})
        z.append(f"| `{d}` | {len(liste)} | {n['INSERT']} | {n['UPDATE']} | {n['DELETE']} | "
                 + ", ".join(f"`{f}`" for f in funk) + " |")
    return "\n".join(z) + "\n"


if __name__ == "__main__":
    st = finden()
    print(json.dumps(st, ensure_ascii=False, indent=1) if "--json" in sys.argv else markdown(st))
