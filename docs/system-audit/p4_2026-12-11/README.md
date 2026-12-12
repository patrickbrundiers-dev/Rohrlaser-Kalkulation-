# Algorithmus 2.0 – Paket 4: Nesting und Materialoptimierung (11.12.2026)

Grundlage: Audit ([ALGORITHMUS_AUDIT_2026.md](../ALGORITHMUS_AUDIT_2026.md), Abschnitt 7.4). Der exakte Kern bleibt:
400 von 400 Zufallsgruppen nachweislich minimal, Nesting-Benchmark gleich. Kein neues Verfahren (Auftrag 8.1).
Entscheidung E-3: kein Restelager.

## 1. Wenden bei über 40 Teilen je Stange (STEP_ENDEN_2911, Abschnitt 5)

Bisher bekamen Stangen mit mehr als `WENDEN_MAX_TEILE = 40` Teilen nur die vier Grundvarianten (wie aus der STEP,
komplexe Enden nach vorn, ausgeglichene Paare, beides). Passte die Variante „alle komplexen Enden nach vorn“ nicht
auf die Stange (gerade Enden teilen sich dann keinen Schnitt mehr), blieben alle komplexen Enden hinten liegen:
Abschnittsschnitt, Kriterium 2 der Bewertung (Auftrag 7.3) und damit wichtiger als Material.

Neu: Über 40 Teilen läuft der Einzelvergleich je Teil nur für die Teile mit komplexem Ende B in Lage. Die Zahl der
Vergleiche ist höchstens die Zahl dieser Teile. Ohne solche Teile rechnet der Kern genau wie bisher.
`WENDEN_KOMPLEX_IMMER = False` stellt den alten Stand für Vergleiche her.

[wenden_probe.py](wenden_probe.py) → [wenden_probe.txt](wenden_probe.txt), 12 Gruppen mit 45 bis 120 Teilen
(Spalten: Fall, Stangen, Verbrauch mm, Bewertung, gewendet, Rechenzeit s):

- 11 von 12 Fällen gleich, gleiche Zeit.
- Fall 07 (80 Teile mit komplexem Ende B): Stangen 2 → 2. Komplexes Ende hinten 22 → 12 Teile, Bewertung
  22.037 → 17.110. Der Verbrauch steigt um 63 mm auf denselben 2 Stangen: Eingekauft bleibt gleich, nur der
  Reststreifen wird kürzer.
- Gegenprobe Einzelvergleich für alle Teile ohne Grenze: dasselbe Ergebnis wie neu, aber bis +3,5 s
  (100 Teile gemischt, 6,6 → 10,1 s). Deshalb nur die Teile mit komplexem Ende.

## 2. Transparenz im Nesting-Arbeitsplatz (Auftrag 8.3: Umspannungen)

`nesting.kennzahlen` liefert neu `gewendet` (Teile mit Ende B vorn, also umlegen) und `komplex_hinten` (Teile mit
komplexem Ende als Abschnittsschnitt). Der Strategievergleich zeigt sie als Spalten *Gewendet* und *Komplexes Ende
hinten*. Die Bewertung X und „übertroffen“ (DOMINANZ) bleiben unverändert.

## 3. Große Aufträge

`werkzeuge/nesting_benchmark.py` (je 3 Wiederholungen), alter Stand (Zweig P6) gegen neu, nacheinander im selben
Container → [nesting_vergleich.md](nesting_vergleich.md): alle 10 Fälle (10 bis 500 Teile, Baugruppe mit 6
Abmessungen, 6 m und 6/12 m) haben gleiche Stangen und gleiche Einkaufsmenge. Die Zeit ist gleich (Faktor 0,9–1,0,
größter Fall 2,85 → 2,76 s). Gegen die Basis vom 08.12. (`messung_2026-12-08/nesting.json`) sind Stangen und
Einkauf ebenfalls gleich.

## Vorher/Nachher Kalkulation

Preise können sich nur ändern, wenn eine Stange über 40 Teile mit komplexem Ende B hat. Dann bleiben Stangenzahl und
Einkauf gleich, und weniger komplexe Enden werden hinten geschnitten. Kein Fall im Benchmark ist betroffen.
