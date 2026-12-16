# Jede Kontur bearbeitbar, Schnittweg 2D: Abnahme (16.12.2026)

Auftrag Patrick 15.12.2026 19:24 UTC: „Plan entwickeln jeden Kontur 2D oder 3D bearbeitbar machen mit Visualisierung im
Editor. Den korrekten Schnittweg bei 2D prüfen, ob dieser richtig umgesetzt wird.“ Plan freigegeben 15.12. 19:40 UTC
(P0–P6, E1 und E2). Plan-Seite mit Vorher/Nachher je Paket: https://claude.ai/artifact/TuhvFN28WooYm7oUmVXGM7

## Pakete

| Paket | PR | Inhalt |
|---|---|---|
| P0 | #917 (0.9.725) | Befunde B1, B2, B3 (E1: offene Profile rechnen ohne Ringschluss), B6 behoben |
| P4 | #921 (0.9.726) | Schneidfolge in der Abwicklung (B8) |
| P1 | #925 (0.9.728) | Griffe für Maße und Drehung in Abwicklung und 3D; gespiegelte gedrehte Konturen behoben (max. 0,019 %, Patrick „Korrigieren“) |
| P2 | #927 | Eckpunkte im Bild ziehen, einfügen, löschen; „In freie Kontur umwandeln“ |
| P3 | #929 | Enden im Bild (Gehrung, jede Endkontur, Freiform); „In Freiform-Ende umwandeln“; B4 T-Profil-Stufe |
| P5 | #930 | Griffe im Blech-Editor (Abwicklung und gefaltetes Blech); B9 Lage der Blech-Innenkonturen im 3D/STEP-Export |
| P6 | dieser PR | Abnahmetest `tests/test_abnahme_p6_1612.py`, dieser Bericht |

## Befunde der Prüfung des 2D-Schnittwegs

| Nr. | Befund | Ergebnis |
|---|---|---|
| B1 | Abwicklung/Rechner ohne Eckradius aus der STEP (r_step) | behoben P0 |
| B2 | Kastenrohr mit r < Wand streckte Konturen auf der ebenen Wand | behoben P0 (Anzeige), Rechnung war richtig |
| B3 | Endkontur schloss den Ring auch bei offenen Profilen (Rechnung +9,5…15 mm je Ende) | behoben P0 (E1) |
| B4 | T-Profil/I-Träger: Sprung Flansch–Steg als schräge Linie | behoben P3 (nur Zeichnung) |
| B5 | Rundrohr-Bohrung aus STEP | kein Fehler (Regel: innen maßhaltig) |
| B6 | ungültige Enden wurden trotzdem gezeichnet | behoben P0 |
| B7 | Rundrohr-Gehrung 2D −0,6…1,9 % | bekannt, bleibt (E2) |
| B8 | Schneidfolge fehlte in 2D | behoben P4 |
| B9 | Blech: Polygon-Zuschnitt nicht ab 0/0 → Innenkonturen im 3D/STEP-Export versetzt | behoben P5, Rechnung unberührt |

## Abnahmematrix (`tests/test_abnahme_p6_1612.py`)

- **Rohr-Editor**: Kastenrohr, Rundrohr, U-Profil × Bohrung, Rechteck (gedreht), Langloch, Polygon = 24 Konturen mit
  Griffen in der Abwicklung und im 3D (Maßgriff des Hauptmaßes vorhanden, Treffer unter dem Griff); je Profil
  Gehrung, V-Kerbe, Stufen, Freiform = 12 Enden mit Griffen in beiden Ansichten.
- **Biegerohr**: Griffe in der Abwicklung; im 3D bewusst keine (der 3D zeigt den STEP-Körper, es gibt keine Abbildung
  Eingabe → gebogener Körper).
- **Blech-Editor**: Zuschnitt und Kantteil × Bohrung, Rechteck, Langloch, Polygon = 8 Konturen mit Griffen in der
  Abwicklung und am gefalteten Blech.
- **Baugruppe / Satz in 3D**: „Bearbeiten“ öffnet über `editor_oeffnen` den Rohr- bzw. Blech-Editor der Position, also
  dieselben Griffe.
- **STEP-Ansicht**: reine Anzeige, ohne Griffe (gewollt).

Dazu die Paket-Tests `test_griffe_p1_1512`, `test_punkte_p2_1612`, `test_enden_p3_1612`, `test_blech_griffe_p5_1612`,
`test_folge_abwicklung_1512`, `test_schnittweg_2d_1512`.

## Rechengenauigkeit

`test_regression_ergebnisse` bitgleich nach jedem Paket. Geändert hat sich die Rechnung nur dort, wo Patrick es
freigegeben hat: E1 (offene Profile, P0) und die gedrehten Konturen im Eckradius (P1, max. 0,019 %).
