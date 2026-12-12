# Algorithmus 2.0 – Paket 2 (11.12.2026)

## 2a – Gegenprobe gegen OpenCascade als Dauertest

`tests/test_schnitt_occt.py`: Gehrung (12 Fälle) und Rohr-Durchdringung (8 Fälle) gegen `BRepAlgoAPI_Section` +
`GCPnts_AbscissaPoint` (Toleranz 1e-9), V-/U-Kerbe am Kastenrohr gegen die geschlossene Formel. Größte Abweichung
0,0024 mm (Durchdringung, Integration 720 Schritte). Hinweis zur Probe 7.1 im Audit: dort lag die OCCT-Kerbe 0,05
bzw. 0,3 mm unter dem Programm, weil das Werkzeug selbst ein Vieleck war; gegen die Formel stimmt das Programm
(V exakt, U −0,016 mm).

## 2b – Restwand je Verschneidung: Kontur zu nah am Ende

Befund: `dfm` „Kontur zu nah am Rand“ rechnete bei Gehrung, Sattel, Gegenrohr und Endkontur mit der Spitze des Endes
(x = 0 bzw. Länge). Eine Kontur auf der kurzen Seite einer Gehrung kann dem Schnitt aber viel näher sein oder im
Abfall liegen, ohne Befund.

Umsetzung: `dfm._endlinien` (Schnittlinien aus `skizze.ende_abwicklung`, wie Abwicklung und Stangenabwicklung) und
`_rest_zum_ende`: kleinster Abstand der Kontur (Umriss auf 0,5 mm unterteilt) zur Linie an derselben Stelle s.
Gerade Enden unverändert (gleiche Formel wie bisher).

Vorher/Nachher (`rand_liste.py` über 193 Benchmark-Messungen, 240 Rohrteile): 240 gleich (keine Prüfdatei hat eine
Kontur nahe an einem schrägen Ende). Beispiel im Test (`test_dfm` P3): QR 40 × 3, Gehrung 45° an A, Bohrung Ø 10
unten bei x = 47: vorher kein Befund (42 mm zur Spitze), nachher „kleinster Abstand 2 mm“; bei x = 30 unten liegt
sie im Abfall (vorher kein Befund).
Preise unverändert (nur Befunde).
