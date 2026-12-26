"""Architekturtest Paket nextube (Desktop Next Generation M1.2, Entscheidung E-15, docs/architecture/MODULE_ARCHITECTURE.md).

1. Paketköpfe: jedes __init__.py unter programm/nextube enthält nur einen Beschreibungstext. Sie bleiben beim Übersetzen
   Python (kompilieren.koepfe), deshalb darf dort kein Code stehen.
2. Schichten: jedes Unterpaket steht in SCHICHTEN; ein Modul importiert nur nextube-Pakete seiner Schicht oder darunter
   (auch Importe in Funktionen). Qt (PySide6) nur in nextube.oberflaeche, OpenCascade (OCP) nirgends in nextube
   (die CAD-Engine bleibt step_messung, eigener Prozess). nextube importiert nichts aus dem Bestand rohrlaser: der
   Bestand darf nextube nutzen, nicht umgekehrt (Ausnahmen nur über AUSNAHMEN, Sperrklinke 0).
3. Laden: jedes nextube-Modul außerhalb der Oberfläche lässt sich einzeln laden, ohne PySide6 oder OCP nachzuziehen.
4. Weiterleitungen: ein umgezogenes Bestandsmodul (WEITERLEITUNGEN) gibt dieselben Objekte weiter wie sein Ziel,
   enthält selbst keine Logik, und jedes öffentliche Objekt des Ziels ist weitergeleitet (Ergebnisse bitgleich).
5. Gegenprobe: die Prüfung erkennt einen eingeschleusten Verstoß.

Aufruf: python tests/test_architektur_nextube.py
"""
import ast
import importlib
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
PROGRAMM = HIER.parent / "programm"
NEXTUBE = PROGRAMM / "nextube"
sys.path.insert(0, str(PROGRAMM))

S1 = {"kalkulation", "geometrie", "gemeinsam"}
S2 = {"infrastruktur", "server", "update"}
S3 = {"fach", "fach.material", "fach.fertigung"}
# Unterpaket -> erlaubte nextube-Unterpakete (eigenes Paket ist immer erlaubt)
SCHICHTEN = {
    "oberflaeche": {"oberflaeche", "anwendung", "rechendienst"} | S3 | S2 | S1,
    "anwendung": {"anwendung", "rechendienst"} | S3 | S2 | S1,
    **{p: S3 | S1 for p in S3},
    **{p: S2 | S1 for p in S2},
    "rechendienst": {"rechendienst"} | S1,
    **{p: S1 for p in S1},
}
QT_ERLAUBT = {"oberflaeche"}
# (Modul, Ziel) – begründete Ausnahmen von Regel 2; Sperrklinke: Liste darf nicht wachsen
AUSNAHMEN = set()
# umgezogene Bestandsmodule: alter Name -> neuer Ort
WEITERLEITUNGEN = {"rohrlaser.zahlen": "nextube.gemeinsam.zahlen"}


def ok(text):
    print("OK    ", text)


def modulname(p):
    teile = p.relative_to(PROGRAMM).with_suffix("").parts
    return ".".join(teile[:-1] if teile[-1] == "__init__" else teile)


def unterpaket(name):
    """'nextube.fach.material.x' -> 'fach.material', 'nextube.gemeinsam.zahlen' -> 'gemeinsam', 'nextube' -> ''."""
    teile = name.split(".")[1:]
    if teile[:1] == ["fach"] and len(teile) > 1 and teile[1] in ("material", "fertigung"):
        return "fach." + teile[1]
    return teile[0] if teile else ""


def importe(name, baum, ist_paket):
    """Alle importierten Modulnamen (absolut aufgelöst), auch in Funktionen."""
    for k in ast.walk(baum):
        if isinstance(k, ast.Import):
            yield from (a.name for a in k.names)
        elif isinstance(k, ast.ImportFrom):
            if k.level:
                basis = name.split(".")[:len(name.split(".")) - k.level + (1 if ist_paket else 0)]
                b = ".".join(basis + ([k.module] if k.module else []))
            else:
                b = k.module or ""
            yield b
            yield from (f"{b}.{a.name}" for a in k.names)


def verstoesse(name, baum, ist_paket):
    eigen = unterpaket(name)
    erlaubt = SCHICHTEN.get(eigen, set()) | {eigen}
    out = set()
    for z in importe(name, baum, ist_paket):
        wurzel = z.split(".")[0]
        if wurzel == "PySide6" and eigen not in QT_ERLAUBT:
            out.add((name, "PySide6"))
        elif wurzel == "OCP":
            out.add((name, "OCP"))
        elif wurzel in ("rohrlaser", "step_messung") or z.startswith("step_"):
            out.add((name, wurzel))
        elif wurzel == "nextube" and z.count(".") >= 1:
            ziel = unterpaket(z)
            if ziel in SCHICHTEN and ziel not in erlaubt:
                out.add((name, "nextube." + ziel))
    return {v for v in out if v not in AUSNAHMEN}


dateien = sorted(p for p in NEXTUBE.rglob("*.py") if "__pycache__" not in p.parts)
assert dateien, "Paket nextube fehlt"

# ------------------------------------------------------------------ 1. Paketköpfe nur Beschreibungstext
for p in dateien:
    if p.name != "__init__.py":
        continue
    baum = ast.parse(p.read_text(encoding="utf-8"))
    assert len(baum.body) == 1 and ast.get_docstring(baum), f"{p.relative_to(PROGRAMM)}: nur Beschreibungstext erlaubt"
koepfe = [p for p in dateien if p.name == "__init__.py"]
ok(f"{len(koepfe)} Paketköpfe enthalten nur ihren Beschreibungstext")

# ------------------------------------------------------------------ 2. Schichten
pakete = {unterpaket(modulname(p)) for p in koepfe} - {""}
assert pakete == set(SCHICHTEN), f"Unterpakete und Schichtentabelle passen nicht: {pakete ^ set(SCHICHTEN)}"
alle = []
for p in dateien:
    name = modulname(p)
    alle += verstoesse(name, ast.parse(p.read_text(encoding="utf-8")), p.name == "__init__.py")
assert not alle, "Schichtregel verletzt (Modul -> Ziel):\n" + "\n".join(f"  {a} -> {b}" for a, b in sorted(alle))
assert not AUSNAHMEN, "Ausnahmen nur mit Begründung im Kommentar; Sperrklinke steht auf 0"
ok(f"{len(dateien)} Dateien in {len(pakete)} Unterpaketen: Schichtregel, Qt nur in der Oberfläche, kein OCP, "
   "kein Rückgriff auf rohrlaser")

# ------------------------------------------------------------------ 3. einzeln laden ohne Qt/OCP
code = ("import sys, importlib; importlib.import_module(sys.argv[1]); "
        "print(int('PySide6' in sys.modules), int('OCP' in sys.modules), int('rohrlaser' in sys.modules))")
geladen = 0
for p in dateien:
    name = modulname(p)
    if unterpaket(name) in QT_ERLAUBT:
        continue
    r = subprocess.run([sys.executable, "-c", code, name], capture_output=True, text=True, cwd=PROGRAMM)
    assert r.returncode == 0, f"{name}: {r.stderr.strip().splitlines()[-1:]}"
    assert r.stdout.split() == ["0", "0", "0"], f"{name} zieht nach (PySide6, OCP, rohrlaser): {r.stdout.split()}"
    geladen += 1
ok(f"{geladen} Module einzeln geladen: ohne PySide6, OCP und rohrlaser")

# ------------------------------------------------------------------ 4. Weiterleitungen
for alt, neu in WEITERLEITUNGEN.items():
    a, n = importlib.import_module(alt), importlib.import_module(neu)
    quelle = Path(a.__file__).read_text(encoding="utf-8")
    baum = ast.parse(quelle)
    rumpf = baum.body[1:] if ast.get_docstring(baum) else baum.body
    for k in rumpf:
        erlaubt = (isinstance(k, ast.ImportFrom) and k.module == neu and not k.level) or (
            isinstance(k, ast.Assign) and [getattr(t, "id", "") for t in k.targets] == ["__all__"])
        assert erlaubt, f"{alt}: Weiterleitung enthält mehr als den Import aus {neu}: {ast.unparse(k)[:80]}"
    oeffentlich = {x for x, w in vars(n).items() if not x.startswith("_") and getattr(w, "__module__", None) == neu}
    assert oeffentlich, neu
    assert set(a.__all__) == oeffentlich, f"{alt}.__all__ und {neu} passen nicht: {set(a.__all__) ^ oeffentlich}"
    for x in oeffentlich:
        assert getattr(a, x) is getattr(n, x), f"{alt}.{x} ist nicht dasselbe Objekt wie {neu}.{x}"
    assert a.__doc__.startswith("Weiterleitung"), alt
ok(f"{len(WEITERLEITUNGEN)} Weiterleitung(en) geben dieselben Objekte weiter, ohne eigene Logik")

# ------------------------------------------------------------------ 5. Gegenprobe
probe = ast.parse("import PySide6\nfrom ..anwendung import x\nfrom rohrlaser import rechnen\n"
                  "def f():\n    import OCP\n    from nextube.server import y\n")
gefunden = {z for _, z in verstoesse("nextube.kalkulation.probe", probe, False)}
assert gefunden == {"PySide6", "nextube.anwendung", "rohrlaser", "OCP", "nextube.server"}, gefunden
assert not verstoesse("nextube.oberflaeche.probe", ast.parse("import PySide6\nfrom ..anwendung import x\n"), False)
assert unterpaket("nextube.fach.material.werkstoff") == "fach.material" and unterpaket("nextube.fach.regeln") == "fach"
ok("Gegenprobe: eingeschleuste Verstöße erkannt, erlaubte Importe der Oberfläche nicht")

print("Architektur nextube in Ordnung.")
