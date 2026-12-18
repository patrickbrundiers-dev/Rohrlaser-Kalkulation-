# Rundreise Editor → STEP → Messung (J2, 16.12.2026)

Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Phase 3, Paket J2 (freigegeben von Patrick am 16.12.2026,
Plan https://claude.ai/artifact/6sb1AFAvkscknpPTdYTWPd).

## Ablauf

`werkzeuge/rundreise.py` baut 25 Teile wie im Rohr-Editor, schreibt sie mit dem Programm als STEP
(`step_export.schreiben`), misst sie wie eine Kunden-STEP (`step_messen`) und übernimmt sie (`step.uebernehmen`).
Verglichen werden Profil und Radius (R1), Länge (R2), Schneidweg auf 0,1 % (R3), Konturarten (R4) und die
Gegenprobe Editor gegen STEP (R5, Grenze 0,1 mm).

Teile:
- Quadrat-/Rechteckrohr QR 40x2, QR 30x1,5, RE 60x40x3, RE 120x60x6, je mit Eckradius 0, ½, 1, 2 und 3 × Wand,
  Gehrung 30° in 3D an Ende A, Bohrung am Rand der ebenen Wand, Langloch und Rechteck mit Eckradius.
- Rundrohr RR 42,4x2 und RR 88,9x3 mit Bohrung und Langloch.
- U-, L- und T-Profil mit Bohrungen auf zwei Wänden.

Aufruf: `python werkzeuge/mit_pg.py -- python werkzeuge/rundreise.py [--bericht DATEI.md] [--nur QR,U]`.
Ein Auszug von 5 Teilen läuft in `tests/test_rundreise.py` (in alle.py).

## Befunde und Korrekturen

Erster Lauf auf main (0.9.740): 11 von 25 Teilen ohne Befund.

| Befund | Ursache | Korrektur |
|---|---|---|
| Exaktes Langloch auf ebener Kastenwand wird Sonderkontur (QR 40x2 mit Radius, RE 60x40x3 u. a.) | Messung dünnt den Umriss auf 0,05 mm aus und rundet auf 0,01 mm; an Bögen liegen Punkte als Sehnenzug bis 0,054 mm innen. `GRUNDFORM_TOL` ist ebenfalls 0,05 mm. | `step.UMRISS_AUSDUENNUNG` (0,055) und `UMRISS_RUNDUNG` (0,01) zählen auf der ebenen Wand eines Kastenprofils nicht als Abweichung. Am Rundrohr bleibt es streng (S08: parallel geschnittenes Langloch braucht die Sonderkontur). |
| Exakte Bohrung Ø 7,5 am Rand der Wand von QR 30x1,5 wird Sonderkontur „auf der Rundung“ | Gleiche Ursache in `_kreis_abweichung`: Lücke zwischen zwei Umrisspunkten über 18,9° = 0,051 mm Sehne | Derselbe Spielraum für die Kreisprüfung auf der Kastenwand (auch Stutzen-Bohrung) |
| Gegenprobe RE 120x60x6 r3 (Gehrung 30° 3D) 0,12 mm | Gegenprobe verglich mit der Anzeige-Tessellierung der STEP (`netz["l"]`), die an kleinen Eckradien mit Gehrung grob ist | `step_gegenprobe.GENAUE_LINIEN`: Vergleich mit `netz["lg"]` (genaue Linien, G1a, höchstens 0,02 mm neben der Kante) |

Danach: 25 von 25 Teilen ohne Befund (37 s).

## Wirkung auf alle Test-STEPs (240 Positionen)

Verglichen vorher/nachher über alle STEP-Dateien unter `tests/` (240 Positionen):
- Schneidweg und Preise: alle gleich.
- Konturarten: eine Position anders, T07_QR40x3_L1000_Gewinde_Gravur: 4 Kernlöcher Ø 5 mitten auf der ebenen Wand waren
  Sonderkontur „Bohrung Ø5 auf der Rundung“, jetzt Bohrung Ø 5 (wie konstruiert). Schneidweg 452,2 mm und Einstiche 7
  gleich, Gewinde-Vorschlag 4xM6 gleich.
- Gegenprobe: 85 Werte anders, 83 kleiner (meist 0,03 → 0,01 mm), 2 größer; ein Teil der Baugruppe I05 geht von
  0,10 auf 0,11 mm und bekommt den Hinweis „Editor weicht … ab“ (vorher genau an der Grenze).

## Ergebnis nach den Korrekturen

25 Teile in 38 s, 25 ohne Befund, 0 mit Befund.

Regeln: R1 Profil, R2 Länge, R3 Schneidweg, R4 Konturen, R5 Gegenprobe.

| Teil | Profil | Schneidweg Editor | nach Rundreise | Gegenprobe | Befund |
|---|---|---|---|---|---|
| QR 40x2 r0 | QR 40x40x2 | 489.5 | 489.5 | 0.010 | ok |
| QR 40x2 r1 | QR 40x40x2 | 485.9 | 485.9 | 0.010 | ok |
| QR 40x2 r2 | QR 40x40x2 | 482.4 | 482.4 | 0.020 | ok |
| QR 40x2 r4 | QR 40x40x2 | 475.3 | 475.3 | 0.010 | ok |
| QR 40x2 r6 | QR 40x40x2 | 468.1 | 468.1 | 0.010 | ok |
| QR 30x1,5 r0 | QR 30x30x1,5 | 367.1 | 367.1 | 0.010 | ok |
| QR 30x1,5 r0.75 | QR 30x30x1,5 | 364.5 | 364.4 | 0.010 | ok |
| QR 30x1,5 r1.5 | QR 30x30x1,5 | 361.8 | 361.8 | 0.010 | ok |
| QR 30x1,5 r3 | QR 30x30x1,5 | 356.4 | 356.4 | 0.010 | ok |
| QR 30x1,5 r4.5 | QR 30x30x1,5 | 351.1 | 351.1 | 0.010 | ok |
| RE 60x40x3 r0 | RE 60x40x3 | 575.7 | 575.7 | 0.010 | ok |
| RE 60x40x3 r1.5 | RE 60x40x3 | 570.3 | 570.3 | 0.010 | ok |
| RE 60x40x3 r3 | RE 60x40x3 | 565.0 | 565.0 | 0.010 | ok |
| RE 60x40x3 r6 | RE 60x40x3 | 554.3 | 554.3 | 0.020 | ok |
| RE 60x40x3 r9 | RE 60x40x3 | 543.7 | 543.7 | 0.020 | ok |
| RE 120x60x6 r0 | RE 120x60x6 | 914.2 | 914.2 | 0.010 | ok |
| RE 120x60x6 r3 | RE 120x60x6 | 903.6 | 903.6 | 0.010 | ok |
| RE 120x60x6 r6 | RE 120x60x6 | 892.9 | 892.9 | 0.010 | ok |
| RE 120x60x6 r12 | RE 120x60x6 | 871.6 | 871.6 | 0.030 | ok |
| RE 120x60x6 r18 | RE 120x60x6 | 850.2 | 850.2 | 0.040 | ok |
| RR 42,4x2 | RR 42,4x2,0 | 356.5 | 356.4 | 0.020 | ok |
| RR 88,9x3 | RR 88,9x3 | 745.6 | 745.5 | 0.050 | ok |
| U 60x30x4 | U 60x30x4 | 282.3 | 282.3 | 0.000 | ok |
| L 40x40x4 | L 40x40x4 | 210.3 | 210.3 | 0.000 | ok |
| T 50x50x5 | T 50x50x5x5 | 250.3 | 250.3 |  | ok |
