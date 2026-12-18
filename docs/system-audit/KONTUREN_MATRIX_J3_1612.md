# Konturen-Matrix erweitert (J3, 16.12.2026)

Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Phase 3, Paket J3 (freigegeben von Patrick am 16.12.2026).

## Neue Profile in tests/konturen_matrix_teile.py

| Name | Profil | Zweck |
|---|---|---|
| QR40s | Quadratrohr 40x2 scharfkantig (r = 0) | Alu-/scharfkantige Rohre |
| QR40r1 | Quadratrohr 40x2, r = 1 (unter der Wand) | Radius kleiner als die Wand, innen scharfkantig |
| QR50r9 | Quadratrohr 50x3, r = 9 (3 × Wand) | großer Radius, schmale ebene Wand |
| RE60d | Rechteckrohr 60x40x1,5, r = 1,5 | dünne Wand |

Jedes Profil bekommt alle 18 kritischen Konturen der Matrix (Bohrung, versetzt, auf der Rundung, Langloch längs/quer,
Rechteck, Stern, Schlitz bis zum Ende, Nasen mit Freistich, Gehrung 30°, Ausklinkung, T-Nase, T-Schlitz, Haken,
Bajonett, Lochbild, Zahnende). Ganze Matrix: 181 Teile.

## Befunde (erster Lauf, 65 neue Teile)

| Teil | Befund | Ursache | Korrektur |
|---|---|---|---|
| QR40r1/RE60d Zahnende_A | Gegenprobe 0,11 mm | `step._ende_umriss` tastet das Ende im Raster 0,05 mm ab und nimmt je Stelle den kleinsten Abstand: der Grund einer V-Kerbe lag um Flanke × 0,025 mm zu kurz (9,93 statt 10) | Spitzen ins Teil hinein übernehmen die Ecke der Messung (alle Zahnenden jetzt ≤ 0,07 mm) |
| RE60d Nasen_Freistich | Gegenprobe 0,16 mm | Vergleich mit der groben Anzeige-Tessellierung | behoben mit PR 966 (Gegenprobe mit genauen Linien); der Test vergleicht ebenfalls mit den genauen Linien |
| QR50r9 Lochbild | Gegenprobe 3,0 mm | Testteil: auf der schmalen Fläche schneiden bzw. berühren sich die Bohrungen des Lochbilds genau (zwei Ø 6 mit 6 mm Abstand) | Testteil lässt Bohrungen aus, die sich schneiden würden. Offen als Grenzfall: zwei Bohrungen, die sich genau in einem Punkt berühren, kommen als Sonderkontur mit nur einem Teil des Umrisses |

Danach: 181 von 181 Teilen wie in der STEP (Gegenprobe und Editor höchstens 0,086 mm). Die Sondertoleranz 0,15 mm für
Freistich und Zahnende entfällt.

## Wirkung auf alle Test-STEPs (241 Positionen)

Vorher/nachher: Schneidweg, Konturen und Gegenprobe gleich; der Umriss des Endes ändert sich bei 4 Positionen
(GK01, GK06, S04 V-Kerbe, S09 Halbkreis: Spitze bzw. Scheitel genau an der Ecke). Keine Preisänderung.
