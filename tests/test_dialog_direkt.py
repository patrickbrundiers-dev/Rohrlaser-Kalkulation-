"""Dialog-Direktaufruf als Regressionstest (UI-Funktionsprüfung 13.12.2026, Paket F).

werkzeuge/dialog_direkt.py baut jede Dialogklasse des Programms mit erfundenen Testdaten und prüft sie wie der
Layout-Rundgang. Hier wird geprüft (Hauptfenster 1366 × 728, Laptop):
F1 mindestens 95 Dialogklassen lassen sich direkt bauen (Abdeckung fällt nicht unbemerkt);
F2 kein gebautes Fenster verlangt mehr Platz als das Hauptfenster (Befund F-01: Konstruktion 1.714 px breit, PPEASE-
   Ablage 802 px und Normteilkatalog 828 px hoch – Knöpfe unten lagen außerhalb des Bildschirms);
F3 die behobenen Fenster haben keine abgeschnittenen Spaltenköpfe oder Platzhalter mehr (Befund F-02);
F4 Bau und Prüfung werfen keine Ausnahme.
Aufruf: python tests/test_dialog_direkt.py
"""
import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path[:0] = [str(HIER.parent / "werkzeuge")]
ziel = Path(tempfile.mkdtemp(prefix="dialog_direkt_")) / "bericht.json"
sys.argv = [sys.argv[0], str(ziel), "--groesse", "1366x728"]
import dialog_direkt  # noqa: E402

dialog_direkt.main()
b = json.loads(ziel.read_text(encoding="utf-8"))
k = b["klassen"]
gebaut = {n: e for n, e in k.items() if "nicht_gebaut" not in e}
assert len(gebaut) >= 95, (len(gebaut), len(k))
print(f"OK     F1 {len(gebaut)} von {len(k)} Dialogklassen direkt gebaut")
zu_gross = {n: x for n, e in gebaut.items() for x in e.get("lebenszyklus", []) if x.startswith("Mindestgröße")}
assert not zu_gross, zu_gross
print("OK     F2 kein Fenster verlangt mehr Platz als das Hauptfenster 1366 × 728")
BEHOBEN = ("absage_dialog.AuswertungDialog", "preisverlauf_dialog.PreisverlaufDialog",
           "server_verwaltung_fenster.VerwaltungDialog", "zugang_uebersicht_fenster.UebersichtDialog",
           "auftrag.AuftragDialog", "rollen_seite.BenutzerDialog", "normteil_katalog_dialog.NormteilKatalogDialog",
           "ppease_dialog.PpeaseDialog", "konstruktion_dialog.KonstruktionDialog")
rest = {n: [f for f in k[n].get("funde", []) if f.startswith(("Spaltenkopf", "Platzhalter", "Knopf"))]
        for n in BEHOBEN if n in gebaut}
rest = {n: f for n, f in rest.items() if f}
assert len([n for n in BEHOBEN if n in gebaut]) == len(BEHOBEN), [n for n in BEHOBEN if n not in gebaut]
assert not rest, rest
print(f"OK     F3 {len(BEHOBEN)} behobene Fenster ohne abgeschnittene Spaltenköpfe, Platzhalter und Knöpfe")
fehler = {n: e["fehler"] for n, e in gebaut.items() if e.get("fehler")}
assert not fehler, fehler
print("OK     F4 Bau und Prüfung ohne Ausnahme")
print("Alle Dialog-Direktprüfungen bestanden.")
