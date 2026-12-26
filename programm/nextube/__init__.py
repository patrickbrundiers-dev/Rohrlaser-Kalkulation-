"""Paket nextube: neuer Code der Desktop Next Generation (Patrick 25.12.2026, Entscheidung E-15).

Das Programm bleibt die Windows-Desktop-Anwendung. Neuer Code entsteht hier, Bestandscode aus programm/rohrlaser wandert
modulweise nach, wenn er fachlich angefasst wird; das alte Modul bleibt als Weiterleitung stehen, bis kein Aufrufer
mehr übrig ist (docs/architecture/MODULE_ARCHITECTURE.md). Unterpakete nach Schichten, Abhängigkeit nur nach unten:

  S5 oberflaeche                         Fenster, Dialoge (einzige Schicht mit Qt)
  S4 anwendung                           Abläufe/Anwendungsfälle
  S3 fach (fach.material, fach.fertigung) Fachobjekte und Regeln
  S2 infrastruktur, server, update       Datenbank, Dateien, Abgleich, Update
  S1 kalkulation, geometrie, gemeinsam   Rechenkern, Formelgeometrie, gemeinsame Hilfen
  Prozess rechendienst                   Steuerung der Hilfsprozesse (STEP-Import, Optimierer)

Die Regeln prüft tests/test_architektur_nextube.py. Paketköpfe (__init__.py) enthalten nur diesen Beschreibungstext:
sie bleiben beim Übersetzen Python (kompilieren.koepfe)."""
