# Erkennungsquote je Merkmalsart (Stand 30.11.2026)

goCAD-Abgleich, Paket 2 (Lücke L2). Gemessen mit `werkzeuge/merkmal_quote.py --pruefsatz`; der Test
`tests/test_merkmal_quote.py` hält den Stand fest.

## Was gezählt wird

Je Merkmalsart: **richtig** (Art und Schnittlänge stimmen), **Länge daneben** (Art stimmt, Schnittlänge außerhalb
0,5 mm bzw. 1 %), **verwechselt** (mit welcher Art), **fehlt**, **zu viel**. Trefferquote = richtig ÷ Soll,
Genauigkeit = richtig ÷ alles, was als diese Art gemeldet wurde. Es wird nur gemessen und eingeordnet wie im Programm
(`step_geometrie`, `konturrolle`), kein zweites Erkennungssystem.

## Ergebnis

10 Referenzteile mit Sollwerten aus der Konstruktion, 45 Sollkonturen, Messzeit 3.4 s.

| Merkmalsart | Soll | richtig | Länge daneben | verwechselt | fehlt | zu viel | Trefferquote | Genauigkeit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Ende gerade | 15 | 15 | 0 | 0 | 0 | 0 | 100,0 % | 100,0 % |
| Ende Gehrung/schräg | 2 | 2 | 0 | 0 | 0 | 0 | 100,0 % | 100,0 % |
| Ende Sattel/Rohranschluss | 2 | 2 | 0 | 0 | 0 | 0 | 100,0 % | 100,0 % |
| Ende mit Ausklinkung | 1 | 1 | 0 | 0 | 0 | 0 | 100,0 % | 100,0 % |
| Bohrung | 6 | 6 | 0 | 0 | 0 | 0 | 100,0 % | 100,0 % |
| Langloch | 2 | 2 | 0 | 0 | 0 | 0 | 100,0 % | 100,0 % |
| Schlitz | 13 | 13 | 0 | 0 | 0 | 0 | 100,0 % | 100,0 % |
| Rechteckausschnitt | 4 | 4 | 0 | 0 | 0 | 0 | 100,0 % | 100,0 % |

### Konturen mit Schneidbarkeit 3 oder 4 (im Programm „prüfen“)

- R09_RE60x40x3_Ende_mehrfach: Ende mit Ausklinkung Stufe 3 – Endschnitt ohne Grundform (mehrere Flächen), Schnittlänge aus dem STEP

### Endkontur-Art (Prüfsatz)

25 von 25 richtig.

### Sonderkontur-Form (Prüfsatz)

17 von 17 richtig.

## Einordnung

- Alle Prüfteile sind **konstruierte** Teile mit bekannten Sollwerten. 100 % heißt: was wir bisher als Prüfteil
  gebaut haben, wird richtig erkannt. Es ist **keine** Aussage über echte Kundendateien.
- Neu ist das Prüfteil R11 (Quadratrohr 100 × 100 × 3, Länge 484, 13 Schlitze, 2 Ausschnitte, 1 Langloch,
  2 Bohrungen Ø4, 2 gerade Enden): alle 20 Konturen richtig und eindeutig (Schneidbarkeit 1).
- Dünn besetzt sind Gehrung (2), Sattel (2), Ausklinkung am Ende (1), Langloch (2); Sonderkonturen kommen nur im
  erzeugten Prüfsatz vor (17). Die Konturen-Matrix für alle Profilarten (74 Teile, `tests/test_konturen_matrix.py`,
  seit 0.9.588) prüft Lage und Form gegen die STEP mit eigenem Test; sie hat keine Sollwerte je Merkmalsart und wird
  hier deshalb nicht mitgezählt.

## Echte Dateien

Für eine belastbare Quote fehlen 10 bis 20 typische echte STEP-Dateien. Ohne Sollwerte zeigt
`python werkzeuge/merkmal_quote.py --ordner ORDNER [--csv DATEI]` je Merkmalsart die Anzahl und jede Kontur mit
Schneidbarkeit 3 oder 4 mit Grund zum Durchsehen. Die Dateien werden nur gelesen und gehören nicht ins Repo.
