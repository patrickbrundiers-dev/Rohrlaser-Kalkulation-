"""C-2026-008 Paket 7 (C8-05): STEP ohne Körper meldet einen Fehlertext.

Vorher lieferte eine gültige STEP-Datei ohne Körper und Flächen Rückgabe 0, 0 Körper und KEINEN Fehlertext; im
Programm stand nur „0 Teile“ ohne Grund. Jetzt: Spalte „fehler“ und JSON-Feld „fehler“ mit klarem Text, Rückgabe 1
(wie eine unlesbare Datei). Die Messung selbst (step_geometrie) ist unverändert.
Geprüft wird über den Unterprozess wie im Programm: Datei ohne Körper, leere Datei (wie bisher Fehler).

Aufruf: python tests/test_step_ohne_koerper.py
"""
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
MESSEN = HIER.parent / "programm" / "step_messung" / "step_messen.py"
sys.path.insert(0, str(MESSEN.parent))
import step_messen  # noqa: E402

OHNE = ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('x','',(''),(''),'','','');\n"
        "FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n")


def messen(datei):
    aus, js = datei.with_suffix(".txt"), datei.with_suffix(".json")
    r = subprocess.run([sys.executable, str(MESSEN), "--ausgabe", str(aus), "--json", str(js), "--prozesse", "1",
                        "--abwicklungskern", "an", "--enden", "geometrie", str(datei)],
                       capture_output=True, text=True, timeout=300)
    zeilen = list(csv.DictReader(open(aus, encoding="utf-8"), delimiter="\t"))
    return r.returncode, zeilen, json.loads(js.read_text(encoding="utf-8"))


tmp = Path(tempfile.mkdtemp())
(tmp / "ohne_koerper.step").write_text(OHNE, encoding="utf-8")
rc, zeilen, erg = messen(tmp / "ohne_koerper.step")
assert rc == 1, rc
assert len(zeilen) == 1 and zeilen[0]["fehler"] == step_messen.KEINE_KOERPER, zeilen
datei = (erg.get("dateien") or [erg])[0]
assert datei["fehler"] == step_messen.KEINE_KOERPER and datei["anzahl_koerper"] == 0, datei
print("OK     STEP ohne Körper: Rückgabe 1, Fehlertext in Spalte und JSON")

(tmp / "leer.step").write_text("", encoding="utf-8")
rc, zeilen, erg = messen(tmp / "leer.step")
assert rc == 1 and zeilen[0]["fehler"], zeilen
print("OK     leere Datei: weiterhin Fehler mit Text")
print("\nAlle Prüfungen bestanden.")
