"""Toleranzregister (Desktop Next Generation M1.5, Patrick 25.12.2026, docs/project/MILESTONES.md).

1. docs/calculation/TOLERANZEN.md passt zum Code: jede Toleranz-Konstante (Name mit TOL, TOLERANZ, FUZZY oder EPS)
   steht dort mit ihrem aktuellen Wert. Wer eine Toleranz ändert oder neu anlegt, schreibt die Übersicht im selben PR
   neu (python werkzeuge/toleranzregister.py --schreiben); so bleibt jede Änderung im Diff sichtbar.
2. Sperrklinke: die Zahl der Toleranzen ohne erklärenden Kommentar (Einheit, Bedeutung) steigt nicht. Sinkt sie,
   die Grenze OHNE_KOMMENTAR im selben PR senken.
3. Das Werkzeug liest nur den Quelltext: es findet auch negative Werte und übergeht Wahrheitswerte und Texte.

Aufruf: python tests/test_toleranzregister.py
"""
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
import toleranzregister  # noqa: E402

OHNE_KOMMENTAR = 29          # Stand 25.12.2026 (0.9.825): 171 Toleranzen, 29 ohne Kommentar

liste = toleranzregister.toleranzen()
assert len(liste) > 100, len(liste)
namen = {(d, n) for d, n, _, _ in liste}
assert ("step_messung/step_geometrie.py", "BILANZ_TOL") in namen, "Schneidweg-Bilanz fehlt im Register"
print(f"OK    {len(liste)} Toleranzen gefunden")

soll = toleranzregister.markdown(liste)
ist = toleranzregister.DATEI.read_text(encoding="utf-8")
assert ist == soll, ("docs/calculation/TOLERANZEN.md passt nicht zum Code – "
                     "python werkzeuge/toleranzregister.py --schreiben")
print("OK    docs/calculation/TOLERANZEN.md passt zum Code")

ohne = [f"{d}:{n}" for d, n, _, k in liste if not k]
assert len(ohne) <= OHNE_KOMMENTAR, (f"{len(ohne)} Toleranzen ohne Kommentar (Grenze {OHNE_KOMMENTAR}): neue Toleranz "
                                     f"mit Kommentar (Einheit, Bedeutung) anlegen", ohne)
if len(ohne) < OHNE_KOMMENTAR:
    print(f"HINWEIS nur noch {len(ohne)} ohne Kommentar: OHNE_KOMMENTAR senken")
print(f"OK    {len(ohne)} Toleranzen ohne Kommentar (Grenze {OHNE_KOMMENTAR})")

with tempfile.TemporaryDirectory() as tmp:
    (Path(tmp) / "rohrlaser").mkdir()
    (Path(tmp) / "rohrlaser" / "probe.py").write_text(
        "WAND_TOL = 0.05  # mm: Probe\nNEG_EPS = -1e-3\nTOL_AN = True\nTOL_TEXT = 'x'\nklein_tol = 1\n"
        "def f():\n    INNEN_TOL = 2\n", encoding="utf-8")
    probe = toleranzregister.toleranzen(tmp)
assert probe == [("rohrlaser/probe.py", "NEG_EPS", -0.001, ""), ("rohrlaser/probe.py", "WAND_TOL", 0.05, "mm: Probe")], probe
print("OK    Werkzeug: negative Werte ja, Wahrheitswerte/Texte/kleingeschriebene/lokale Namen nein")
print("Alles in Ordnung.")
