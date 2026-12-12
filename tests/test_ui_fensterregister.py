"""UI-Masterplan 11.12.2026, Paket P1: Fensterregister – kein Fenster wird bei der Modernisierung vergessen.

werkzeuge/fenster_inventar.py findet im Quelltext jedes Fenster (Dialogklassen, direkt erzeugte Dialoge, Menüs) der
Kalkulation und der Auslastung. Jedes muss in tests/ui_fensterregister.json mit Paket und Stand stehen:
- ein neues Fenster ohne Eintrag macht den Lauf rot (Eintrag ergänzen: fenster_inventar.py --register-ergaenzen),
- ein Eintrag ohne Fenster im Code ebenfalls (Fenster entfernt oder umbenannt: Eintrag nachziehen),
- Stand nur aus STAENDE, Paket nur aus PAKETE; zum Abschluss (P10) steht kein Eintrag mehr auf „offen“.

Aufruf: python tests/test_ui_fensterregister.py
"""
import json
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
import fenster_inventar  # noqa: E402

PAKETE = {"P3", "P4", "P5", "P6", "P7", "P8", "Staffeln 2.0", "Nachkalkulation 2.0", "Rahmengenerator 2.0"}
STAENDE = {"offen", "umgebaut", "geprüft", "bleibt"}

inv = fenster_inventar.inventar()
code = fenster_inventar.schluessel(inv)
reg = json.loads(fenster_inventar.REGISTER.read_text(encoding="utf-8"))
neu = sorted(code - set(reg))
weg = sorted(set(reg) - code)
assert not neu, ("Fenster ohne Eintrag in tests/ui_fensterregister.json (python werkzeuge/fenster_inventar.py "
                 "--register-ergaenzen): " + ", ".join(neu))
assert not weg, "Register-Einträge ohne Fenster im Code: " + ", ".join(weg)
print(f"OK     Register vollständig: {len(inv['klassen'])} Fensterklassen, {len(inv['adhoc'])} direkt erzeugte "
      f"Fenster, {len(inv['menues'])} Menü-Stellen")
falsch = [f"{k}: {v}" for k, v in reg.items() if v.get("paket") not in PAKETE or v.get("stand") not in STAENDE]
assert not falsch, "Ungültiges Paket oder Stand: " + "; ".join(falsch)
print("OK     jedes Fenster hat ein Paket des UI-Masterplans und einen gültigen Stand")
ohne = [c for c, v in inv["klassen"].items() if not v["stellen"] and c not in ("_Mit3D", "KundenImportDialog")]
assert not ohne, "Fensterklassen ohne Erzeugungsstelle (unbenutzt? dann entfernen): " + ", ".join(ohne)
print("OK     jede Fensterklasse wird im Programm erzeugt (Ausnahmen: Basisklasse _Mit3D, KundenImportDialog nur im Test)")
print("Alle Fensterregister-Prüfungen bestanden.")
