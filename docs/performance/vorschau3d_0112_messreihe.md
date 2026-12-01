# Messreihe sofortige 3D-Vorschau (01.12.2026)

Werkzeug: `python werkzeuge/step_vorschau_messen.py DATEI … --bericht …`. Je Datei: ALT = nur Messung, NEU = Messung und Vorschau gleichzeitig, SPEICHER = Vorschau noch einmal aus dem Zwischenspeicher. „Erstes Modell alt“ ohne den Aufbau des Prüfdialogs (zu Gunsten des alten Stands). „Messwerte gleich“ = JSON der Messung ungerundet gleich (step_benchmark.unterschiede).

G01_Baugruppe_486Koerper.step ist für die Last zusammengesetzt (10 × I05 verschoben + 6 × K07, mit OpenCascade als STEP geschrieben, 28 MB) und liegt nicht im Repository; T04_als_IGES.igs ist T04 als IGES. Die übrigen Dateien liegen unter tests/.

| Datei | MB | Körper | Messung alt s | Erstes Modell alt s | Vorschau grob s | Vorschau fein s | Faktor | Messung neben Vorschau s | Dreiecke grob/fein | Netz aufbereiten s | aus Speicher s | RAM Vorschau MB | Messwerte gleich |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---|
| T01_RR42-4x2_L1250.step | 0,01 | 1 | 1,1 | ≥ 1,1 | 0,95 | 0,95 | 1,2 | 1,4 | 112/224 | 0,00 | 0,07 | 307 | ja |
| T04_RE60x40x3_Gehrung.step | 0,03 | 1 | 1,2 | ≥ 1,2 | 0,70 | 0,70 | 1,7 | 1,2 | 32/32 | 0,00 | 0,07 | 307 | ja |
| K01_RE60x40x3_Konturen.step | 0,08 | 1 | 1,2 | ≥ 1,2 | 0,60 | 0,61 | 2,0 | 1,1 | 300/520 | 0,00 | 0,07 | 308 | ja |
| K07_U80x40x4_Lage.step | 0,04 | 1 | 2,5 | ≥ 2,5 | 0,73 | 0,74 | 3,4 | 2,6 | 208/376 | 0,01 | 0,07 | 308 | ja |
| RP04_0106-35_2xD8_L700.step | 1,47 | 1 | 6,2 | ≥ 6,2 | 0,99 | 1,07 | 6,3 | 6,3 | 2892/2988 | 0,01 | 0,07 | 323 | ja |
| C02_QR50x3_Kreisbogen.step | 0,08 | 1 | 1,6 | ≥ 1,6 | 0,69 | 0,69 | 2,4 | 1,4 | 228/380 | 0,00 | 0,08 | 309 | ja |
| I01_RE60x40x2_L1000_Zoll.step | 0,07 | 1 | 1,4 | ≥ 1,4 | 0,72 | 0,73 | 1,9 | 1,4 | 160/256 | 0,00 | 0,06 | 308 | ja |
| I03_QR40x2_L800_Flaechenmodell.step | 0,06 | 1 | 1,2 | ≥ 1,2 | 0,73 | 0,74 | 1,7 | 1,2 | 144/256 | 0,00 | 0,07 | 307 | ja |
| I05_defekt.step | 0,00 | – | 1,1 | ≥ 1,1 | – | – | – | 1,0 | –/– | – | – | 301 | ja |
| T04_als_IGES.igs | 0,02 | 1 | 1,1 | ≥ 1,1 | 0,74 | 0,75 | 1,5 | 1,2 | 32/32 | 0,00 | 0,07 | 306 | ja |
| I05_Baugruppe_48Teile.step | 2,61 | 48 | 6,3 | ≥ 6,3 | 1,59 | 1,83 | 3,9 | 6,0 | 7296/12032 | 0,02 | 0,08 | 328 | ja |
| I06_Baugruppe_gemischt.step | 0,14 | 4 | 1,4 | ≥ 1,4 | 0,69 | 0,73 | 2,1 | 1,4 | 392/656 | 0,00 | 0,07 | 309 | ja |
| G01_Baugruppe_486Koerper.step | 27,83 | 486 | 57,2 | ≥ 57,2 | 8,23 | – | 7,0 | 57,4 | 74208/– | 0,26 | 0,25 | 508 | ja |

Abbruch der Vorschau (G01_Baugruppe_486Koerper.step, nach 1 s beendet): Prozess nach 0,010 s weg.
Rechner: 4 Kerne, Python 3.13.18.

Erstes Bild im Fenster: Das Zeichnen der Vorschau kostet beim ersten Bild in dieser Umgebung zusätzlich etwa 1,5–2 s bei 7.000–12.000 Dreiecken (Darstellung „Mit Kanten“, wie beim gemessenen Modell); große Vorschauen (über 20.000 Dreiecke) zeichnet das Fenster „Schattiert“ (74.000 Dreiecke: 1,3 s statt 6,1 s).
