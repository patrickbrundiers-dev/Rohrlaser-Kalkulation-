"""Zeitgrenzen in Tests immer über zeitgrenzen.unter (Lückenplan 17.12.2026, L01).

Der wöchentliche Lauf mit coverage (Pruefung/abdeckung) war ab 14.12.2026 rot, weil 16 Tests ihre Zeitgrenze mit
einem nackten `assert dauer < 30` prüften: Unter coverage läuft alles zwei- bis dreimal langsamer, die Grenze riss,
obwohl nichts langsamer geworden war (ohne coverage: Angebots-PDF 3,1 s bei Grenze 6 s). tests/zeitgrenzen.py setzt
die Grenzen nur unter coverage aus; im Pflicht-Check `tests` gelten sie unverändert.

Diese Prüfung sucht in allen Testdateien `assert <Zeitwert> < <Grenze>` und `pruef(<Zeitwert> < <Grenze>, …)`
(auch mit <=, auch in `and`-Ketten), bei denen der Zeitwert eine gemessene Laufzeit ist (Name wie dauer, mitte,
zeit…, laufzeit…, dt… oder t_…, zugewiesen aus
perf_counter, monotonic oder time.time). Der Wochenlauf 21./24.12.2026 war an
test_kontur_erkennung rot, weil `pruef(dt < 2.0, …)` an der alten Suche vorbeiging. Ausnahme: Tests, die eine Zeitgrenze
des Programms selbst prüfen (Messung bricht rechtzeitig ab) – dort ist die Zeit das fachliche Ergebnis.

Aufruf: python tests/test_zeitgrenzen_regel.py
"""
import ast
import re
from pathlib import Path

HIER = Path(__file__).resolve().parent
ZEITNAME = re.compile(r"^(dauer\w*|mitte|zeit\w*|laufzeit\w*|t_\w+|dt\w*)$")
# Prüfhelfer der Tests, deren erstes Argument wie ein assert wirkt (z. B. pruef(dt < 2.0, text))
PRUEFHELFER = {"pruef", "check", "pruefe"}
# fachliche Zeitgrenzen des Programms (Abbruch einer Messung nach X s), keine Tempo-Grenze des Testrechners
AUSNAHMEN = {"test_messung_zeitlimit.py", "test_zeitgrenzen_regel.py"}


UHR = ("perf_counter", "monotonic", "time.time", "time()")


def uhr_namen(baum):
    """Namen, denen eine gemessene Laufzeit zugewiesen wird (Ausdruck mit perf_counter, monotonic oder time.time)."""
    namen = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Assign) and any(u in ast.unparse(knoten.value) for u in UHR):
            for ziel in knoten.targets:
                for n in ast.walk(ziel):
                    if isinstance(n, ast.Name):
                        namen.add(n.id)
    return namen


def zeitvergleiche(baum):
    """Zeilen mit nackten Zeitgrenzen: [(Zeile, Text)]. Nur gemessene Laufzeiten zählen; berechnete Zeiten des
    Programms (z. B. Verfahrzeit der Maschine in test_schneidfolge) sind fachliche Werte und bleiben."""
    gemessen = uhr_namen(baum)
    funde = []
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Assert):
            test = knoten.test
        elif (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name) and knoten.func.id in PRUEFHELFER
              and knoten.args):
            test = knoten.args[0]
        else:
            continue
        teile = test.values if isinstance(test, ast.BoolOp) else [test]
        for t in teile:
            if (isinstance(t, ast.Compare) and isinstance(t.left, ast.Name) and t.left.id in gemessen
                    and ZEITNAME.match(t.left.id) and all(isinstance(o, (ast.Lt, ast.LtE)) for o in t.ops)):
                funde.append((knoten.lineno, ast.unparse(t)))
    return funde


# Selbstprobe: die Suche erkennt nackte Grenzen und lässt unter(...) stehen
probe = ast.parse("dauer = time.perf_counter() - t0\nt_bau = time.time() - t\nt_zeit = 3.0\n"
                  "assert dauer < 30, dauer\nassert unter(dauer, 30)\nassert t_bau < 8 and ok\nassert t_zeit < 3.2\n"
                  "dt = time.perf_counter() - t0\npruef(dt < 2.0, 'x')\npruef(unter(dt, 2.0), 'x')\n")
assert [z for z, _ in zeitvergleiche(probe)] == [4, 6, 9], zeitvergleiche(probe)

fehler = []
for datei in sorted(HIER.glob("test_*.py")):
    if datei.name in AUSNAHMEN:
        continue
    for zeile, text in zeitvergleiche(ast.parse(datei.read_text(encoding="utf-8"), str(datei))):
        fehler.append(f"{datei.name}:{zeile}: assert {text} -> assert unter(…) aus tests/zeitgrenzen.py")
assert not fehler, "Zeitgrenzen ohne zeitgrenzen.unter (unter coverage rot):\n" + "\n".join(fehler)
print(f"OK: alle Zeitgrenzen in {len(list(HIER.glob('test_*.py')))} Testdateien laufen über zeitgrenzen.unter")
