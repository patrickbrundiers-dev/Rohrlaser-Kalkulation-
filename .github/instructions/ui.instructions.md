---
applyTo: "programm/rohrlaser/fenster*.py,programm/rohrlaser/editor_*.py,programm/rohrlaser/*_fenster.py,programm/rohrlaser/*_dialog.py,programm/rohrlaser/ansicht3d*.py,programm/rohrlaser/werkzeugleiste*.py,anleitung/**"
---
# Oberfläche

- Schritte aus einem Editor gelten in allen Editoren (Rohr, Blech, Baugruppe, Satz in 3D).
- Hell- und Dunkelmodus prüfen; Link-Ziele (`href='x:…'`) nie mit Unterstrich (QUrl verwirft sie still).
- Kein Hänger im Hauptthread; Fensterverwaltung nicht ohne Test `tests/test_fensterverwaltung.py` ändern.
- Jede sichtbare Änderung: Bedienungsanleitung anpassen (`anleitung/erzeuge_anleitung.py`) und Vorher-Nachher-Bilder
  im PR (z. B. mit `werkzeuge/oberflaeche_bilder.py`). Die PDF nie einchecken.
- Tests ohne Bildschirm: `QT_QPA_PLATFORM=offscreen`.
