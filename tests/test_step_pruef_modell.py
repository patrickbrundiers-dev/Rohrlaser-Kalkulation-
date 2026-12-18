"""Logik des STEP-Prüfdialogs ohne Qt (Masterplan STEP-Import-Dialog, Paket S1, 16.12.2026): step_pruef_modell.

- lädt kein PySide6 (Regeln ohne Fenster prüfbar)
- Satz am Namen, Stichwort, Filter der 3D-Ansicht
- SatzModell: Vorgabe Einzelpositionen (nie automatisch Satz), Anzahl, Sätze, Unterbaugruppe nur eine Ebene
- werte_eintragen schreibt dieselben Schlüssel wie bisher der Dialog
- StepPruefDialog nutzt dieselben Wörterbücher (saetze/anzahl/baugruppe/bg_ziel)

Aufruf: python tests/test_step_pruef_modell.py
"""
import os
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

# 1) ohne Qt
code = "import sys; import rohrlaser.step_pruef_modell; print(any(m.startswith('PySide6') for m in sys.modules))"
aus = subprocess.run([sys.executable, "-c", code], cwd=HIER.parent / "programm", capture_output=True, text=True)
assert aus.returncode == 0 and aus.stdout.strip() == "False", (aus.stdout, aus.stderr)
print("OK     step_pruef_modell lädt kein PySide6")

from rohrlaser import step_pruef_modell as sm  # noqa: E402

# 2) Hilfen
assert sm.satz_aus_namen("Rahmen_geschweisst.step") == ("schweiss", "geschweisst")
assert sm.satz_aus_namen("Satz Tisch.stp") == ("satz", "Satz")
assert sm.satz_aus_namen("Zusatzblech.step") == (None, None)            # Zusatz ist kein Satz
assert sm.satz_aus_namen("Teil.step", ["Gestell Schweißbaugruppe/K1"])[0] == "schweiss"
assert sm.stichwort("Profil fehlt in den Stammdaten") == "Profil fehlt"
assert sm.stichwort("a; b; c") == "a +2" and sm.stichwort("") == ""
fert, norm, vor = {}, {"_normteil": 1}, {"_zukaufteil": {"vertrauen": "Vorschlag"}}
assert [sm.zk_sichtbar(m, 1) for m in (fert, norm, vor)] == [True, False, True]
assert [sm.zk_sichtbar(m, 3) for m in (fert, norm, vor)] == [False, False, True]
assert sm.zahl({"x": "2.5"}, "x") == 2.5 and sm.zahl({"x": "?"}, "x") == 0.0 and sm.zahl({}, "x") == 0.0
assert sm.hat_huelle({"huelle": "1|2|3"}) and not sm.hat_huelle({"huelle": "1|2"})
print("OK     Hilfen (Satz am Namen, Stichwort, Filter, Zahl)")

# 3) SatzModell
mw = [dict(datei="A.step"), dict(datei="A.step"), dict(datei="B.step"), dict(datei="B.step"), dict(datei="C.step")]
mehr = {"A.step": (2, 1), "B.step": (2, 2)}
mo = sm.SatzModell(mw, ["A.step", "B.step", "C.step"], mehr)
assert mo.saetze == {"A.step": 0, "B.step": 0, "C.step": 0}          # Grundregel: nie automatisch Satz
assert mo.anzahl == {"A.step": 1, "B.step": 1, "C.step": 1} and mo.modus("A.step") == "einzeln"
assert mo.anzahl_setzen("A.step", 0) == 1 and mo.anzahl_setzen("A.step", 4) == 4
try:
    mo.anzahl_setzen("C.step", 2)
    raise AssertionError("Datei mit einem Teil hat kein Feld Anzahl")
except KeyError:
    pass
mo.saetze_setzen("A.step", 3)
assert mo.saetze["A.step"] == 3 and mo.anzahl["A.step"] == 3 and mo.modus("A.step") == "satz"
assert mo.ziele("A.step") == ["B.step"]
assert mo.ziel_setzen("A.step", "B.step") and mo.baugruppe["B.step"] and mo.saetze["B.step"] == 1
assert not mo.ziel_setzen("B.step", "A.step")                       # nur eine Ebene
assert mo.ziele("B.step") == []
assert "2 Teile, 2 verschieden – 1 Satz als Schweißbaugruppe" in mo.kopfzeile("B.step", "B")
assert mo.kopfzeile("A.step", "A", ("satz", "Satz")).endswith("(vorgewählt: „Satz“ im Namen)")
mo.saetze_setzen("A.step", 0)
assert mo.kopfzeile("A.step", "A", ("satz", "Satz")).endswith("als Einzelteile")
assert mo.ziel_setzen("A.step", None) and "A.step" not in mo.bg_ziel
vorbelegt = sm.SatzModell([dict(datei="A.step", _saetze=2, _baugruppe=True)], ["A.step"], {"A.step": (2, 1)})
assert vorbelegt.saetze["A.step"] == 2 and vorbelegt.anzahl["A.step"] == 2 and vorbelegt.baugruppe["A.step"]
print("OK     SatzModell (Einzelpositionen als Vorgabe, Anzahl, Sätze, eine Ebene)")

# 4) werte_eintragen
m = {"_je_satz": 9}
assert sm.werte_eintragen(m, uebernehmen=True, d3=False, anbau_weglassen=True, werkstoff="", saetze=0,
                          baugruppe=True, ziel="X", je_satz=2, einzeln=5)
assert m == {"_uebernehmen": True, "_d3": False, "_anbau_weglassen": True, "_werkstoff": None, "_baugruppe": False,
             "_in_baugruppe": None, "_saetze": 0, "_stueck": 5}, m
m = {}
assert not sm.werte_eintragen(m, uebernehmen=False, d3=True, anbau_weglassen=False, werkstoff="S235", saetze=2,
                              baugruppe=True, ziel="X", je_satz=3, einzeln=0, blech=True, blech_artikel=7)
assert m == {"_uebernehmen": False, "_d3": True, "_anbau_weglassen": False, "_werkstoff": "S235",
             "_baugruppe": True, "_in_baugruppe": "X", "_saetze": 2, "_stueck": 2, "_je_satz": 3,
             "_blech_artikel": 7}, m
m = {}
sm.werte_eintragen(m, uebernehmen=True, d3=False, anbau_weglassen=True, werkstoff="S", saetze=0, baugruppe=False,
                   ziel=None, je_satz=1, einzeln=0)
assert m["_stueck"] is None
print("OK     werte_eintragen")

# 4b) Fuß (S6)
mw = [dict(datei="A", _uebernehmen=True, _saetze=2, _baugruppe=True), dict(datei="A", _uebernehmen=True, _saetze=2),
      dict(datei="B", _uebernehmen=False), dict(datei="C", _uebernehmen=True, _saetze=0),
      dict(datei="C", _uebernehmen=False, _knick_von=0)]
z = sm.fuss_zahlen(mw)
assert z == dict(teile=3, gesamt=4, saetze=1, baugruppen=1), z
assert sm.fuss_text(z) == "3 von 4 Teilen werden übernommen · 1 Satz, davon 1 Schweißbaugruppe"
assert sm.fuss_text(dict(teile=1, gesamt=1, saetze=0, baugruppen=0)) == "1 von 1 Teil werden übernommen"
print("OK     Fuß: übernommene Teile, Sätze, Schweißbaugruppen (Knickrahmen-Rohre zählen nicht)")

# 5) Dialog nutzt das Modell (gleiche Wörterbücher, alte Namen)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rohrlaser import step_dialog  # noqa: E402

assert step_dialog.stichwort is sm.stichwort and step_dialog.satz_aus_namen is sm.satz_aus_namen
assert step_dialog.grund is sm.grund and step_dialog.ZK_FILTER is sm.ZK_FILTER
assert isinstance(step_dialog.StepPruefDialog.saetze, property)
print("OK     step_dialog verwendet step_pruef_modell")
