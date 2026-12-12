"""UI-Masterplan 11.12.2026, Paket P1: Obergrenzen für Design-Altlasten (dürfen nur sinken).

Gezählt in programm/rohrlaser/*.py (ohne die zentralen Designquellen design.py und stil.py):
  FARBEN       feste Farbwerte #RRGGBB/#RGB im Quelltext (3D-Körper und PDF dürfen eigene Farben haben, zählen mit)
  STYLESHEETS  Aufrufe setStyleSheet( außerhalb der Designquellen
  MELDUNGEN    QMessageBox.information/warning/question/critical (Ziel P8: eine zentrale Meldungsfunktion)
Steigt eine Zahl, ist neuer Code an den Bausteinen vorbeigebaut worden: bausteine.py/design.py benutzen. Sinkt eine
Zahl, die Grenze hier im selben PR senken, damit sie nicht wieder steigen kann.

Aufruf: python tests/test_ui_obergrenzen.py
"""
import re
from pathlib import Path

P = Path(__file__).resolve().parent.parent / "programm" / "rohrlaser"
GRENZE = {"FARBEN": 1110, "STYLESHEETS": 227, "MELDUNGEN": 229}
ZENTRAL = {"design.py", "stil.py"}

farben = stylesheets = meldungen = 0
for d in sorted(P.glob("*.py")):
    t = d.read_text(encoding="utf-8")
    if d.name not in ZENTRAL:
        farben += len(re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", t))
        stylesheets += t.count("setStyleSheet(")
    meldungen += len(re.findall(r"QMessageBox\.(?:information|warning|question|critical)\(", t))
ist = {"FARBEN": farben, "STYLESHEETS": stylesheets, "MELDUNGEN": meldungen}
for k, g in GRENZE.items():
    assert ist[k] <= g, f"{k}: {ist[k]} > Obergrenze {g} – neue feste Werte vermeiden, Bausteine benutzen"
    if ist[k] < g:
        print(f"HINWEIS {k}: {ist[k]} < {g}, Grenze in tests/test_ui_obergrenzen.py senken")
    print(f"OK     {k}: {ist[k]} (Obergrenze {g})")
print("Alle UI-Obergrenzen eingehalten.")
