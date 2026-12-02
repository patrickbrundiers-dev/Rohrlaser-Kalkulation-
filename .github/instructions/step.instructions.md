---
applyTo: "programm/step_messung/**,programm/rohrlaser/step_*.py,programm/rohrlaser/abwicklung*.py,programm/rohrlaser/geometrie.py,programm/rohrlaser/*kontur*.py,programm/rohrlaser/nesting_*.py,programm/rohrlaser/mess_*.py,programm/rohrlaser/dxf_*.py,tests/step_referenz/**,tests/step_referenz_konturen/**"
---
# STEP, Geometrie, Abwicklung, Nesting (Hochrisiko)

Änderungen hier nur nach **Konzept und Patricks Freigabe** (Issue „Copilot-Analyse“). Analysieren und vorschlagen ist
immer erlaubt.

- Konturen stimmen **immer zu 100 % mit der STEP** überein (Lage und Form). Bauteile im Export nie verschieben.
- Keine stillen Vereinfachungen: jede Toleranz, Näherung oder weggelassene Fläche im PR begründen und testen.
- Rohre mit Gravuren immer als Rohr erkennen, nie automatisch als Frästeil. STEP mit mehreren Teilen nie automatisch
  als Satz. Sicher erkannte Normteile nicht messen (nur Art, Hüllmaße, Volumen, 3D).
- Stecknasen nie in die Außenwand; Rohre mit Konturen, Gehrung oder Nahtvorgabe nie drehen.
- Schnitt: zwei benachbarte gerade Enden teilen einen Schnitt; Gehrungen mit Teileabstand. Kein Restelager.
- Packen: nie Rohr in Rohr.
- Pflichttests: `tests/test_step_referenz.py` (Referenzbericht), `tests/test_step_regression.py`,
  `tests/test_abwicklung_exakt.py`, Nesting-Tests `tests/test_nesting_*.py`. Referenzwerte nie anpassen, um grün zu werden.
- Laufzeit messen (`werkzeuge/step_benchmark.py`, `werkzeuge/nesting_benchmark.py`), Ergebnisse bitgleich.
