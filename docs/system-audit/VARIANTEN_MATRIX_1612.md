# Varianten-Matrix Editor-3D

Stand 16.12.2026, Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Phase 3, Paket J1
(Plan https://claude.ai/artifact/6sb1AFAvkscknpPTdYTWPd). Werkzeug `werkzeuge/varianten_matrix.py`, Test
`tests/test_varianten_matrix.py` (Auszug von 392 Fällen in rund 4 s).

Gemessen auf dem Stand mit der Korrektur „Bohrungen am Kastenrohr ohne Radius gerade“ (PR 953). Ohne sie
(main 0.9.740) hatten 386 von 1.152 Fällen einen Befund: schräge Lochwand (I2) bei 384 Fällen an Kastenrohren mit
Außenradius bis zur Wandstärke, dazu die Folgen in I3, I4, I5 und I6. Weitere Abweichungen gab es nicht.

Offen: offene Profile (U, Winkel) zeigen eine Kontur im 3D nur als Linie, die Fläche ist nicht ausgeschnitten
(O1, eigene Korrektur). Der STEP-Export schneidet dort richtig (Werkzeugkörper).

## Ergebnis

1152 Fälle in 4 s, 1150 ohne Befund, 2 mit Befund.

Regeln: I1 dicht, I2 Lochwand gerade, I3 Lochwand-Fläche, I4 Lage, I5 Schnittlänge, I6 Flächenbilanz, I7 Stirnfläche, O1 offene Profile ausgeschnitten.

| Regel | Fälle | Beispiel |
|---|---|---|
| O1 | 2 | U 60x30x4 Bohrung |

## Befunde je Fall

- **U 60x30x4 Bohrung**: O1 Loch nicht in der Fläche ausgeschnitten (Außenhaut 0 mm² kleiner)
- **L 40x40x4 Bohrung**: O1 Loch nicht in der Fläche ausgeschnitten (Außenhaut 0 mm² kleiner)
