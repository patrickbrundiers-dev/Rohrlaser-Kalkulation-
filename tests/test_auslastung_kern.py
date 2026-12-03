"""Gemeinsamer Auslastungskern, Versionsmanifest und Importgrenzen (A-2026-005 Paket 3, Entscheidung E-14). Ohne Qt.

- K1 Versionsmanifest kommt aus dem Quellstand: Produkt-/Auslastungsversion, Schemastände, Commit, Build
- K2 Manifest schreiben, lesen, vergleichen (Release-Lauf), Kurzanzeige
- K3 die Kalkulation lädt den Auslastungskern nur über den einen Einstieg (bis Paket 5: gar nicht)
- K4 keine Kopie der Auslastungslogik außerhalb von programm/rl_auslastung
- K5 beide Pakete schreiben das Manifest beim Build, der Release-Lauf vergleicht beide

Aufruf: python tests/test_auslastung_kern.py
"""
import ast
import datetime
import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
PROGRAMM = HIER.parent / "programm"
sys.path.insert(0, str(PROGRAMM))
import rl_auslastung  # noqa: E402
import rohrlaser  # noqa: E402
from rl_auslastung import daten as rla_daten  # noqa: E402
from rohrlaser import versionsmanifest as vm  # noqa: E402

# Module der Kalkulation, die rl_auslastung importieren dürfen. Paket 5 trägt hier den Modul-Einstieg ein
# (rohrlaser/auslastung_modul.py); jeder andere Import des Kerns aus der Kalkulation ist ein Fehler.
EINSTIEG = set()
# Starthülle der eigenständigen Auslastung (nicht Kern): Start, Ort der Datei, Lizenz, Update
HUELLE = {"__main__.py", "ort.py", "lizenzen.py", "aktualisierung.py", "aktualisierung_fenster.py"}
MIN_ANWEISUNGEN = 6             # kürzere Funktionen dürfen zufällig gleich aussehen


def ok(text):
    print("ok", text)


# ---------------------------------------------------------------- K1 Manifest aus dem Quellstand
jetzt = datetime.datetime(2026, 12, 3, 12, 0, tzinfo=datetime.timezone.utc)
m = vm.erzeugen(umgebung={"RL_COMMIT": "a" * 40, "RL_BUILD": "987-65"}, jetzt=jetzt)
assert m["produkt"] == rohrlaser.VERSION, m
assert m["auslastung"] == rl_auslastung.VERSION, m
assert m["schema_auslastung"] == rla_daten.SCHEMA == m["auslastung_db_bis"], m
text_db = (PROGRAMM / "rohrlaser" / "datenbank.py").read_text(encoding="utf-8")
assert f"\nSCHEMA_VERSION = {m['schema_kalkulation']} " in text_db, m["schema_kalkulation"]
assert m["commit"] == "a" * 40 and m["build"] == "987-65" and m["datum"] == "2026-12-03T12:00:00Z", m
assert vm.erzeugen(umgebung={}, commit="x")["build"] == "lokal"
ok("K1 Manifest aus dem Quellstand: Versionen, Schemastände, Commit und Build aus der Umgebung")

# ---------------------------------------------------------------- K2 schreiben, lesen, vergleichen, kurz
with tempfile.TemporaryDirectory() as tmp:
    a = vm.schreiben(Path(tmp) / "a" / vm.DATEI, m)
    assert vm.lesen(a) == m
    b = dict(m, produkt="0.0.1", build="1-1", datum="x", schema_kalkulation=1)
    vm.schreiben(Path(tmp) / "b.json", b)
    assert vm.vergleichen(m, b) == []            # Produkt, Build, Datum dürfen sich unterscheiden
    assert vm.main(["vergleichen", str(a), str(Path(tmp) / "b.json")]) == 0
    c = dict(m, auslastung="0.0.0", commit="b" * 40)
    vm.schreiben(Path(tmp) / "c.json", c)
    fehler = vm.vergleichen(m, c)
    assert len(fehler) == 2 and fehler[0].startswith("auslastung") and fehler[1].startswith("commit"), fehler
    assert vm.main(["vergleichen", str(a), str(Path(tmp) / "c.json")]) == 1
    assert vm.main([]) == 2
    kaputt = Path(tmp) / "kaputt.json"
    kaputt.write_text("{", encoding="utf-8")
    q = vm.lesen(kaputt)                          # kaputt oder fehlend: frisch aus dem Quellstand
    assert q["commit"] == vm.QUELLTEXT and q["auslastung"] == rl_auslastung.VERSION, q
assert vm.kurz(m) == f"Auslastung {rl_auslastung.VERSION} · Commit aaaaaaa · Build 987-65", vm.kurz(m)
assert vm.kurz(q) == f"Auslastung {rl_auslastung.VERSION} · Commit Quelltext", vm.kurz(q)
assert not (PROGRAMM / "rohrlaser" / vm.DATEI).exists(), "versionsmanifest.json gehört nicht in den Quellbaum"
ok("K2 Manifest schreiben/lesen, Vergleich nur auf Auslastungsversion, Commit und Schema, Kurzanzeige")


# ---------------------------------------------------------------- K3 Importgrenze Kalkulation -> Kern
def importiert_kern(pfad):
    for n in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import) and any(a.name.split(".")[0] == "rl_auslastung" for a in n.names):
            return True
        if isinstance(n, ast.ImportFrom) and not n.level and (n.module or "").split(".")[0] == "rl_auslastung":
            return True
    return False


fremd = sorted(str(p.relative_to(PROGRAMM)) for ordner in ("rohrlaser", "step_messung")
               for p in (PROGRAMM / ordner).rglob("*.py") if importiert_kern(p))
assert set(fremd) == EINSTIEG, f"Kalkulation importiert den Auslastungskern außerhalb des Einstiegs: {fremd}"
ok(f"K3 Kalkulation lädt den Auslastungskern nur über den Einstieg ({len(EINSTIEG)} Datei(en))")


# ---------------------------------------------------------------- K4 keine Kopie der Kernlogik
def rumpfe(pfad):
    """(Name, normierter Rumpf ohne Docstring) je Funktion mit mindestens MIN_ANWEISUNGEN Anweisungen."""
    for n in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            rumpf = n.body
            if rumpf and isinstance(rumpf[0], ast.Expr) and isinstance(getattr(rumpf[0], "value", None), ast.Constant) \
                    and isinstance(rumpf[0].value.value, str):
                rumpf = rumpf[1:]
            anzahl = sum(1 for s in rumpf for x in ast.walk(s) if isinstance(x, ast.stmt))
            if anzahl >= MIN_ANWEISUNGEN:
                yield n.name, ast.dump(ast.Module(body=rumpf, type_ignores=[]), include_attributes=False)


kern = {}
for p in sorted((PROGRAMM / "rl_auslastung").glob("*.py")):
    if p.name not in HUELLE:
        for name, rumpf in rumpfe(p):
            kern.setdefault(rumpf, f"rl_auslastung/{p.name}:{name}")
assert len(kern) > 300, len(kern)               # die Prüfung sieht den Kern wirklich
kopien = [f"{p.relative_to(PROGRAMM)}:{name} = {kern[r]}"
          for ordner in ("rohrlaser", "step_messung") for p in sorted((PROGRAMM / ordner).rglob("*.py"))
          for name, r in rumpfe(p) if r in kern]
for p in sorted((PROGRAMM / "rl_auslastung").glob("*.py")):        # auch die Hülle kopiert keinen Kern
    if p.name in HUELLE:
        kopien += [f"rl_auslastung/{p.name}:{name} = {kern[r]}" for name, r in rumpfe(p) if r in kern]
assert not kopien, "Kopie der Auslastungslogik außerhalb des Kerns:\n" + "\n".join(kopien)
ok(f"K4 keine Kopie der Auslastungslogik ({len(kern)} Kernfunktionen geprüft)")

# ---------------------------------------------------------------- K5 Build und Release-Lauf
for spec in ("rohrlaser.spec", "auslastung.spec"):
    t = (PROGRAMM / spec).read_text(encoding="utf-8")
    assert "versionsmanifest.schreiben(" in t and '(str(MANIFEST), "rohrlaser")' in t, spec
assert '"rohrlaser.versionsmanifest"' in (PROGRAMM / "auslastung.spec").read_text(encoding="utf-8")
paket = (HIER.parent / ".github" / "workflows" / "paket.yml").read_text(encoding="utf-8")
assert "versionsmanifest.py vergleichen" in paket and "auslastung.spec" in paket, "paket.yml prüft das Manifest nicht"
ausl = (HIER.parent / ".github" / "workflows" / "auslastung.yml").read_text(encoding="utf-8")
assert "versionsmanifest.json" in ausl
for wf in (paket, ausl):
    assert "RL_COMMIT: ${{ github.sha }}" in wf and "RL_BUILD: ${{ github.run_id }}-${{ github.run_number }}" in wf
json.dumps(m)                                    # Manifest ist reines JSON
ok("K5 beide Pakete schreiben das Manifest, paket.yml baut die Auslastung mit und vergleicht beide Manifeste")

print("Alles in Ordnung.")
