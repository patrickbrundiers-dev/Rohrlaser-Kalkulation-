# Algorithmus 2.0 – Paket 1a: Prüfkorpus und Prüfsammlung (11.12.2026)

Grundlage: `ALGORITHMUS_AUDIT_2026.md` AA-08, AA-09, AA-14/E-2, AA-15; Freigabe Patrick 11.12.2026 („wie empfohlen“).

- **Prüfteile** `tests/step_algorithmus` (Generator `tests/erzeuge_pruefteile_algorithmus.py`, Test
  `tests/test_step_pruefteile_algorithmus.py`): Vieleckrohr 6-/8-kant, Kegelrohr, RR 10/100/1000 km vom Ursprung,
  QR mit Gehrung und gespiegelt. Alle neun messen wie erwartet; sie laufen ab jetzt im STEP-Benchmark mit.
- **AA-08**: Vieleckrohre bleiben Sonderprofil (keine Stammdatenform), der Hinweis nennt Seitenzahl, Schlüsselweite,
  Seite und Wand. Schneidweg je Ende = n × Seite genau (138,56 / 198,82 mm).
- **E-2 Heilungsgrenze**: Messschalter `RL_HEILUNG_MAX_MM` (nur Werkzeuge, das Programm setzt ihn nie; eigener
  Lese-Cache-Schlüssel; im Prüfprofil sichtbar). `werkzeuge/pruefsammlung.py heilung ORDNER --mm 0.01` misst eine
  Sammlung zweimal und listet die Unterschiede. Entscheidung erst nach Messung an echten Dateien (Patrick).
- **AA-15 Prüfsammlung**: `werkzeuge/pruefsammlung.py lauf ORDNER [--als-basis]` misst einen Ordner AUSSERHALB des
  Repositorys (im Repository abgelehnt), vergleicht bitgleich mit der gemerkten Basis und macht die Längenbilanz.

STEP-Benchmark der bisherigen 184 Prüf-STEPs: 184 gleich (bitgleich zum Stand nach Paket 3c).
