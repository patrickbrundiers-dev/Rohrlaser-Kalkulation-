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

## Paket 1b – offene Profile (AA-10)

Befund: In 9 von 213 Prüf-STEPs (K06–K10, REF15–REF17, TR09) hatten Konturen offener Profile weder `u` noch
`umriss`; `fertigbarkeit.pruefen` meldete deshalb „nicht vollständig prüfbar“ und prüfte Steg/Abstand zum Ende nicht.

Umsetzung: `fertigbarkeit.offene_umrisse(m, konturen)` legt für die Prüfung (auf Kopien, Messung unverändert)
einen Umriss `(s, x)` auf die Außenseite der Skizze – mit derselben Lage wie der Schneidweg-Rechner
(`step.offen_lage`, `offen_s`, `_offen_laeufe`): aus den gemessenen Zügen (längster geschlossener Lauf) bzw. bei
Bohrung/Senkung ohne Züge als umschriebenes Vieleck um die Lage im Querschnitt (höchstens 0,002 mm über dem Kreis, Stege also nie zu breit; nach Review auf #894, vorher 48 Punkte einbeschrieben bis 0,021 mm bei Ø 20).

Vorher/Nachher (`/tmp`-Lauf über die 193 Benchmark-Messungen, alle offenen Profile):
9 Teile vorher „nicht vollständig prüfbar“, nachher ohne Befund (K06, K07, K08, K09, K10, REF15, REF16, REF17,
TR09); keine neuen Steg-/Rand-Befunde, alle anderen Teile gleich.
Kontrolle: Mitte jedes Umrisses = `skizze.s_lage` der Zeile im Schneidweg-Rechner (K07: s 100/145/25 mm).
Test `test_fertigbarkeit` F9 (K07, REF15 ohne Befund; zusätzliche Bohrung 2 mm daneben → Steg-Befund).
Preise unverändert (Fertigbarkeit ist nur Ampel/Grund).
