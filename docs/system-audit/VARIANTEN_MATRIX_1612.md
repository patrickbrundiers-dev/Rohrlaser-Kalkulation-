# Varianten-Matrix Editor-3D

Stand 16.12.2026, Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Phase 3, Paket J1
(Plan https://claude.ai/artifact/6sb1AFAvkscknpPTdYTWPd). Werkzeug `werkzeuge/varianten_matrix.py`, Test
`tests/test_varianten_matrix.py` (Auszug von 546 Fällen in rund 6 s).

Gemessen auf dem Stand mit der Korrektur „Bohrungen am Kastenrohr ohne Radius gerade“ (PR 953). Ohne sie
(main 0.9.740) hatten 386 von 1.152 Fällen einen Befund: schräge Lochwand (I2) bei 384 Fällen an Kastenrohren mit
Außenradius bis zur Wandstärke, dazu die Folgen in I3, I4, I5 und I6. Weitere Abweichungen gab es nicht.

Offene Profile (U, C, L, T, I/H) zeigten eine Kontur im 3D nur als Linie, die Fläche war nicht ausgeschnitten
(138 von 156 Fällen, O1). Seit 0.9.745 ist das Loch durch die Wand ausgeschnitten; liegt es über einer anderen Wand
(Flansch über dem Steg, 18 Fälle), bleibt es eine Linie. Der STEP-Export schnitt dort schon vorher richtig.

## Ergebnis

1306 Fälle in 4 s, 1306 ohne Befund, 0 mit Befund.

Regeln: I1 dicht, I2 Lochwand gerade, I3 Lochwand-Fläche, I4 Lage, I5 Schnittlänge, I6 Flächenbilanz, I7 Stirnfläche, O1 offene Profile ausgeschnitten.

