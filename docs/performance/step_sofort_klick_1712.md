# STEP sofort beim Klick anzeigen – Messreihe vorher/nachher (17.12.2026)

Plan „STEP sofort beim Klick anzeigen“ (Patrick 16.12., freigegeben 17.12. 04:53 UTC, Pakete V0–V7).
PRs: #980 (V0–V3), #981 (V4), #983 (V5), #985 (V6), dieser Bericht (V7).

## Ergebnis

Gemessen wurde die Zeit **vom Klick bis zum gezeichneten 3D-Bild**: Fenster sichtbar, OpenGL (xvfb, llvmpipe), Testcontainer
mit 4 Kernen, frischer Zwischenspeicher. Vorher = main 9698698 (0.9.752), nachher = Kette bis #985.
Werkzeug: `werkzeuge/step_klick_vergleich.py` (dasselbe Skript für beide Stände).

| Datei | Stelle | vorher | nachher |
|---|---|---:|---:|
| I05 Baugruppe, 48 Teile, 2,6 MB | Anhang-Vorschau, 1. Klick | 24,6 s | 1,9 s |
| | Anhang-Vorschau, 2. Klick | 1,9 s | 0,7 s |
| | STEP-Viewer | 3,7 s | 1,9 s |
| K07 U-Profil | Anhang-Vorschau, 1. Klick | 26,1 s | 1,4 s |
| | Anhang-Vorschau, 2. Klick | 3,9 s | 0,2 s |
| | STEP-Viewer, 1. / 2. Klick | 1,4 / 1,4 s | 0,4 / 0,2 s |
| REF02 Quadratrohr | Anhang-Vorschau, 1. / 2. Klick | 1,7 / 1,7 s | 0,3 / 0,2 s |
| | STEP-Viewer, 1. / 2. Klick | 1,2 / 1,3 s | 0,2 / 0,2 s |
| T04 Rechteckrohr Gehrung | Anhang-Vorschau, 1. / 2. Klick | 2,0 / 1,7 s | 0,2 / 0,3 s |
| | STEP-Viewer, 1. Klick / gleiche Datei noch einmal | 1,1 / 1,3 s | 0,2 / 0,0 s |

Lesart:

- **Anhang-Vorschau** wartete vorher auf die ganze Messung (K07 und I05 je rund 25 s mit einem Prozess). Nachher kommt
  das Vorschaubild; beim zweiten Klick direkt aus dem Speicher (V3), bei vorab gerechneten Dateien (V4) schon beim ersten.
- Ab dem zweiten Klick überhaupt fällt der Prozessstart weg (Vorschau-Dienst, V6). Darum sind die kleinen Dateien
  nach dem ersten Klick der Reihe alle bei 0,2–0,3 s; davon ist der größte Teil das Fenster und der erste OpenGL-Aufbau.
- **STEP-Viewer** in der Messreihe ohne Datenbank, also ohne Zwischenspeicher: das sind die Zeiten über den Dienst.
  Im Programm (mit Zwischenspeicher) kommt eine schon gezeigte Datei wie in der Anhang-Vorschau aus dem Speicher.
- Für große Baugruppen bleibt das Zeichnen der größte Teil (I05 fein 12.032 Dreiecke: ~0,45 s, V5 vorher 0,65 s).

## Teilschritte (Messzeile im Programm)

Seit V0 schreibt jede Klickstelle eine Zeile ins Tempo-Protokoll, z. B.

```
Messung STEP-Bild 1.6 s | Anhang-Vorschau, Weg Vorschau-Dienst, grob, Speicher –, Prozessstart 0.05 s, Lesen 0.95 s,
Netz 0.29 s, bis Netz 1.32 s, Zeichnen 0.24 s, 7296 Dreiecke, I05_Baugruppe_48Teile.step 2.61 MB
```

Weg = Speicher (ohne Prozess), Vorschau-Dienst, Speicher über Dienst, Vorschau-Prozess (Dienst aus) bzw. Speicher über
Prozess. Mit den Zeilen aus einem Supportpaket lässt sich am PC nachmessen, was der Container nicht zeigt (echte
Grafikkarte, Netzlaufwerke, große Kunden-STEPs). Einzelmessung im Container: `werkzeuge/step_klick_messen.py`.

## Bitgleich

- Die Messung (Maße, Konturen, Schneidweg, Preise) ist in keinem Paket angefasst; Vorschaunetze bleiben reine Darstellung
  (Messen gesperrt).
- V5 ändert `ansicht3d.Modell._kanten_rechnen_roh`: Körperkanten repr-gleich zum alten Stand
  (`tests/test_erstes_bild_v5.py`, 16 Netze × 2 Kantenwinkel; lokal zusätzlich 80/80).
- Vormessung mit und ohne Vorab-Netz liefert dieselben Messwerte (`tests/test_vorab_netz.py`).

## Offen

- `step_normersatz` (Gewindestangen ohne Heilung, #955) auch im Vorschau-Prozess: sobald #955 auf main ist.
- Messung am PC mit Patricks Daten (tempo.log „Messung STEP-Bild“ im nächsten Supportpaket).
