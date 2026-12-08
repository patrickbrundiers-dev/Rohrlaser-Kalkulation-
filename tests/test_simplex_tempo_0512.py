"""Nesting-Vergleich schneller bei gleichem Ergebnis (Patrick 04.12.2026: „Nesting-Vergleich war bei einem Angebot sehr
langsam, prüf das und beschleunige bei gleichem Ergebnis“, 0.9.653).

Viele verschiedene Teile in einer Abmessung: der Nesting-Vergleich rechnete über eine Minute, fast alles im Simplex der
Schnittmuster (optimierung.muster_optimierung) für die Zuschnitt-Variante aus 12-m-Stangen. Die Zeilen des Tableaus
sind jetzt array("d") statt Listen von float-Objekten; im übersetzten Programm (kompilieren.py) liest und schreibt
Cython sie über optimierung.pxd als double-Speicheransicht. Dieselben Operationen in derselben Reihenfolge, also
bitgleich (Hauptprüfung: tests/test_rechenkerne_2111.py gegen die Rechnung bis 0.9.447).

Geprüft:
1. optimierung.pxd passt zu optimierung.py (jede Funktion vorhanden, gleiche Parameter, jede typisierte Variable ist
   eine lokale Variable): sonst bricht erst der Release-Build ab.
2. Zeilen, Zielzeile und gemerkte Schritte/Zwischenstände sind array("d") – eine Liste würde übersetzt als
   Speicheransicht abgelehnt.
3. Schnittmuster einer Gruppe mit vielen Typen: jede Runde des Simplex (mit Fortsetzung) gleich der Rechnung von vorn
   mit dem bisherigen Code, Plan wie bisher.
4. Ist Cython installiert (nicht im Workflow tests): optimierung.py übersetzen und denselben Plan prüfen.

Aufruf: python tests/test_simplex_tempo_0512.py
"""
import ast
import inspect
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from array import array
from pathlib import Path

HIER = Path(__file__).parent
PROGRAMM = HIER.parent / "programm"
sys.path.insert(0, str(PROGRAMM))
from rohrlaser import optimierung as opt  # noqa: E402


def ok(text):
    print("OK    ", text)


# ---------------------------------------------------------------- 1. pxd passt zum Quelltext
pxd = (PROGRAMM / "rohrlaser" / "optimierung.pxd").read_text(encoding="utf-8")
quelle = (PROGRAMM / "rohrlaser" / "optimierung.py").read_text(encoding="utf-8")
baum = {f.name: f for f in ast.walk(ast.parse(quelle)) if isinstance(f, ast.FunctionDef)}
bloecke = re.findall(r"@cython\.locals\((.*?)\)\s*\ncpdef\s+(?:[\w.]+\s+)?(\w+)\(([^)]*)\)", pxd, re.S)
assert len(bloecke) == pxd.count("cpdef "), "jede cpdef-Zeile braucht @cython.locals davor"
assert len(bloecke) >= 5, bloecke
for lokal, name, parameter in bloecke:
    assert name in baum, f"{name} fehlt in optimierung.py"
    fn = getattr(opt, name)
    erwartet = list(inspect.signature(fn).parameters)
    gefunden = [p.split()[-1] for p in parameter.split(",")]
    assert gefunden == erwartet, (name, gefunden, erwartet)
    variablen = set(fn.__code__.co_varnames)
    for v in re.findall(r"(\w+)\s*=\s*(?:cython\.|list|tuple)", lokal):
        assert v in variablen, f"{name}: {v} ist keine lokale Variable"
ok(f"optimierung.pxd: {len(bloecke)} Funktionen mit gleichen Parametern und lokalen Variablen wie optimierung.py")


# ---------------------------------------------------------------- 2. Zeilen sind array("d")
def simplex_max_alt(c, a, b):
    """Rechnung bis 0.9.447 (wie tests/test_rechenkerne_2111.py)."""
    m, n = len(a), len(c)
    tab = [list(a[i]) + [1.0 if j == i else 0.0 for j in range(m)] + [b[i]] for i in range(m)]
    z = [-x for x in c] + [0.0] * (m + 1)
    basis = [n + i for i in range(m)]
    geloest = False
    for _ in range(20 * (m + n) + 100):
        e = next((j for j in range(n + m) if z[j] < -1e-9), None)
        if e is None:
            geloest = True
            break
        r, best = None, None
        for i in range(m):
            if tab[i][e] > 1e-9:
                q = tab[i][-1] / tab[i][e]
                if best is None or q < best - 1e-12 or (abs(q - best) <= 1e-12 and basis[i] < basis[r]):
                    r, best = i, q
        if r is None:
            break
        p = tab[r][e]
        zeile = [x / p for x in tab[r]]
        tab[r] = zeile
        nz = [j for j, y in enumerate(zeile) if y != 0.0]
        for i in range(m):
            ti = tab[i]
            if i != r and abs(ti[e]) > 1e-12:
                f = ti[e]
                for j in nz:
                    ti[j] = ti[j] - f * zeile[j]
        f = z[e]
        for j in nz:
            z[j] = z[j] - f * zeile[j]
        basis[r] = e
    y = [0.0] * n
    for i, bi in enumerate(basis):
        if bi < n:
            y[bi] = tab[i][-1]
    return y, z[-1], z[n:n + m], geloest


rnd = random.Random(512)
n_typen = 12
bedarf = [float(rnd.randint(1, 40)) for _ in range(n_typen)]
muster = [[float(rnd.randint(1, 9)) if j == i else 0.0 for j in range(n_typen)] for i in range(n_typen)]
v = opt.SimplexVerlauf()
for _ in range(25):
    erg = opt.simplex_max(list(bedarf), [list(m) for m in muster], [1.0] * len(muster), v)
    assert repr(erg) == repr(simplex_max_alt(list(bedarf), [list(m) for m in muster], [1.0] * len(muster)))
    assert all(type(x) is list for x in (erg[0], erg[2])) and type(erg[1]) is float
    for tab_s, z_s, _ in v.staende.values():
        assert all(isinstance(t, array) and t.typecode == "d" for t in tab_s) and isinstance(z_s, array)
    assert all(isinstance(s[3], array) and s[3].typecode == "d" for s in v.schritte)
    muster.append([float(rnd.choice([0, 0, 1, 2, 3])) for _ in range(n_typen)])
    if not any(muster[-1]):
        muster[-1][0] = 1.0
assert v.uebernommen > 0
ok(f"Simplex: Tableau, Zielzeile, Schritte und Zwischenstände als array('d'), Ergebnis wie bisher "
   f"({v.uebernommen} Schritte übernommen, {v.gerechnet} gerechnet)")


# ---------------------------------------------------------------- 3. Schnittmuster einer großen Gruppe
def gruppe(stange=6000.0, n=45, saat=3):
    r = random.Random(saat)
    g = opt.Gruppe("RR 42,4x2,0", "S235", stange, 10.0, 142.0, 0.2, 0.0)
    for zeile in range(n):
        laenge = float(r.choice([r.randint(80, 600), r.randint(600, 2500), r.randint(2500, 5500)]))
        gerade = r.random() > 0.3
        for nr in range(1, r.choice([1, 2, 4, 6, 8]) + 1):
            g.teile.append(opt.Teil(zeile, 10 * (zeile + 1), f"A{zeile}", nr, laenge, gerade, gerade, 130.0, 130.0))
    return g


runden = [0]
neu_simplex = opt.simplex_max


def beide(c, a, b, verlauf=None):
    erg = neu_simplex(c, a, b, verlauf)
    assert repr(erg) == repr(simplex_max_alt(c, a, b)), len(a)
    runden[0] += 1
    return erg


def plan_text(g):
    st, schranke = opt.muster_optimierung(g)
    return repr(([[(t.zeile, t.nr) for t in s] for s in st], schranke))


opt.simplex_max = beide
try:
    plan = plan_text(gruppe())
finally:
    opt.simplex_max = neu_simplex
assert runden[0] > 20, runden
ok(f"Schnittmuster 45 Positionen in einem Profil: {runden[0]} Simplex-Runden gleich der Rechnung bis 0.9.447")

# ---------------------------------------------------------------- 4. übersetzt (nur mit Cython)
try:
    import Cython  # noqa: F401
except ImportError:
    ok("Cython nicht installiert: Vergleich übersetzt/Python übersprungen (läuft im Release-Build)")
else:
    tmp = Path(tempfile.mkdtemp())
    try:
        shutil.copytree(PROGRAMM / "rohrlaser", tmp / "rohrlaser", ignore=shutil.ignore_patterns("__pycache__"))
        bau = ("from setuptools import setup, Extension\nfrom Cython.Build import cythonize\n"
               "setup(script_args=['build_ext', '--inplace', '-q'], ext_modules=cythonize("
               "[Extension('rohrlaser.optimierung', ['rohrlaser/optimierung.py'])], quiet=True, compiler_directives="
               "dict(language_level=3, annotation_typing=False, binding=True, embedsignature=False, infer_types=False)))\n")
        subprocess.run([sys.executable, "-c", bau], cwd=tmp, check=True, capture_output=True)
        pruef = ("import sys; sys.path.insert(0, sys.argv[1]); sys.path.insert(1, sys.argv[2]);"
                 "import test_simplex_tempo_0512_hilfe as h; print(h.plan())")
        hilfe = tmp / "test_simplex_tempo_0512_hilfe.py"
        hilfe.write_text("from rohrlaser import optimierung as opt\nimport random\n"
                         + inspect.getsource(gruppe) + inspect.getsource(plan_text)
                         + "def plan():\n    assert opt.__file__.endswith(('.so', '.pyd')), opt.__file__\n"
                           "    return plan_text(gruppe())\n", encoding="utf-8")
        aus = subprocess.run([sys.executable, "-c", pruef, str(tmp), str(tmp)], capture_output=True, text=True,
                             env=dict(os.environ, PYTHONPATH=""), check=True).stdout.strip()
        assert aus == plan, (aus[:200], plan[:200])
        ok("übersetzt mit Cython (optimierung.pxd): derselbe Plan wie als Python")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

print("Alle Prüfungen bestanden.")
