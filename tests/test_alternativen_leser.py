"""Wächter für Alternativpositionen (C-2026-007 P1): wer liest die Tabelle positionen?

Alternativen sind eigene Zeilen in positionen. db.positionen() liefert sie nur mit mit_alternativen=True; wer die
Tabelle per eigenem SQL liest, muss selbst entscheiden, ob Alternativen dazugehören (Statistik, Auftrag, Material:
nein -> 'alt_kennung IS NULL'; Wartung aller Zeilen, Abgleich, Export: ja). Diese Datei hält fest, welche Stellen
geprüft sind. Kommt eine neue Stelle dazu (oder fällt eine weg), wird der Test rot: Stelle prüfen, Bedingung setzen
oder bewusst weglassen, dann die Zahl hier anpassen.

Aufruf: python tests/test_alternativen_leser.py
"""
import re
import sys
from pathlib import Path

PROGRAMM = Path(__file__).parent.parent / "programm"

# Datei -> Anzahl geprüfter Stellen "FROM positionen" / "JOIN positionen" (Stand C-2026-007 P1, 05.12.2026;
# angebote(): Anzahl Positionen/Teile der Angebotsliste ohne Alternativen)
GEPRUEFT = {
    # Alternativen ausgeschlossen (alt_kennung IS NULL): Auswertungen, Kataloge, Lernen, Suche ähnlicher Teile
    "aehnliche_teile.py": 1, "archiv.py": 4, "einsichten.py": 1, "ki_wissen.py": 1, "lst_vergleich.py": 1,
    "materialplattform.py": 1, "muster.py": 1, "rueckverfolgung.py": 1, "teilekatalog.py": 1, "vertrieb.py": 1,
    "vorrichtung.py": 1, "wiederholteile.py": 1,
    # einzelne Position über ID/uid, Wartung aller Zeilen, Abgleich, Export: Alternativen gehören dazu bzw. stören nicht
    "aenderungsverlauf.py": 1, "angebot_papierkorb.py": 1, "auftraege.py": 1, "auftrag_qs.py": 1,
    "austausch_zuordnung.py": 1,
    "datenbank.py": 28, "lst_lernen.py": 1, "material_import.py": 1, "material_seite.py": 1,
    "nachkalk_rueckmeldung.py": 1, "onlinepreise.py": 1, "produktion_abgleich.py": 1, "server_last.py": 1,
    "reklamation.py": 1, "teilen.py": 4, "zukauf_seite.py": 1,
}
# Leser, die Alternativen bewusst mitnehmen (db.positionen(..., mit_alternativen=True))
MIT_ALTERNATIVEN = {"datenbank.py": 2, "support.py": 1, "alternativen.py": 2, "angebot_fenster.py": 1,
                    "staffel_einzelangebot.py": 2}     # je inkl. Erwähnung im Docstring


def zaehlen(muster):
    out = {}
    for f in sorted(PROGRAMM.rglob("*.py")):
        n = len(re.findall(muster, f.read_text(encoding="utf-8")))
        if n:
            out[f.name] = out.get(f.name, 0) + n
    return out


fehler = []
ist = zaehlen(r"(?:FROM|JOIN) positionen\b")
for datei in sorted(set(ist) | set(GEPRUEFT)):
    if ist.get(datei, 0) != GEPRUEFT.get(datei, 0):
        fehler.append(f"{datei}: {ist.get(datei, 0)} Stellen 'FROM/JOIN positionen', geprüft {GEPRUEFT.get(datei, 0)} – "
                      "Stelle auf Alternativpositionen prüfen (alt_kennung IS NULL?) und GEPRUEFT anpassen")
mit = zaehlen(r"mit_alternativen=True")
for datei in sorted(set(mit) | set(MIT_ALTERNATIVEN)):
    if mit.get(datei, 0) != MIT_ALTERNATIVEN.get(datei, 0):
        fehler.append(f"{datei}: {mit.get(datei, 0)} Aufrufe mit_alternativen=True, erwartet "
                      f"{MIT_ALTERNATIVEN.get(datei, 0)} – bewusst? Dann MIT_ALTERNATIVEN anpassen")
if fehler:
    print("\n".join("FEHLER " + f for f in fehler))
    sys.exit(1)
print(f"OK     {sum(ist.values())} SQL-Stellen auf positionen in {len(ist)} Dateien geprüft, "
      f"{sum(mit.values())} Leser mit Alternativen")
print("Alle Prüfungen bestanden.")
