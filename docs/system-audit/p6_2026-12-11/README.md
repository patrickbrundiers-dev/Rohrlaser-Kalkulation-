# Algorithmus 2.0 – Paket 6: Rechenschrittgrenzen statt Zeitbudgets (11.12.2026)

Befund AA-06 aus dem Audit ([ALGORITHMUS_AUDIT_2026.md](../ALGORITHMUS_AUDIT_2026.md)): Zwei Prüfungen im STEP-Import
brachen nach Sekunden ab. Auf einem langsamen oder ausgelasteten PC wurde dieselbe Datei dadurch weniger geprüft;
das Ergebnis (Prüfumfang, Zugänglichkeit/Wenden der Nähte) hing an der Rechnerlast.

| Stelle | vorher | jetzt |
|---|---|---|
| `step_kantenkatalog`: 2D/3D-Kurvenprüfung der Modellkanten je Körper | 2 s, danach Stichprobe | `ARBEIT_2D3D = 50.000` Einheiten, Gewicht je Kurve: Gerade/Kreis 1, Ellipse 4, sonst 50 |
| `step_geometrie._erreichbarkeit`: Brenner-Erreichbarkeit je Baugruppe | 20 s (Stufe 60 s) | `ERREICH_STRAHLEN = 120.000` Strahltests |

Schnittkanten (Kontur, Schnitt, Naht) waren und bleiben immer exakt geprüft. Die Grenze über `MAX_KANTEN_2D3D`
(5.000 Kanten) bleibt unverändert.

## Messung (alle STEPs unter `tests/`, Messrechner Container)

`kanten_zeit.py` – Zeit von `_abw_2d3d(exakt=True)` je Kurvenart:

| Kurve | Mittel | Max |
|---|---|---|
| Gerade | 0,026 ms | 1,17 ms |
| Kreis | 0,027 ms | – |
| Ellipse | 0,094 ms | – |
| B-Spline | 1,166 ms | 13,4 ms |

Größte Datei 0,12 s (I05). Höchstens 333 Modellkanten je Körper (RP04) – selbst als B-Spline gewichtet ≤ 16.650
Einheiten, also weit unter 50.000. 50.000 Einheiten entsprechen rund 1,3 s (Geraden) bis 1,2 s (B-Splines) auf dem
Messrechner, also etwa dem alten Budget. In keinem Prüfkörper griff das alte Budget (`stichprobe` 0 überall).

`erreich_zaehlen.py` → [erreich.log](erreich.log) (Datei, Strahltests, s, Nähte, vollständig):

| Datei | Strahltests | Zeit | Nähte |
|---|---|---|---|
| S04 Gestell Unterbaugruppe | 5.634 | 0,89 s | 14 |
| S03 Rahmen geschweißt | 2.321 | 0,42 s | 6 |
| R08 | 1.516 | – | – |

Rund 0,16 ms je Strahltest: 120.000 ≈ 19 s, entspricht den alten 20 s. Alle Prüfdateien laufen vollständig.

## Vorher/Nachher

Bitgleich: Weil an keiner Prüfdatei eine Grenze greift, ändert sich kein Ergebnis (Kantenkatalog, Nachweis je
Kante, Zugänglichkeit, Wenden). Neu ist nur `stand["erreich_strahlen"]` (verbrauchte Strahltests) für das
Tempo-Protokoll.

## AA-07 (Heilungsgrenze)

Gehört laut Plan zu Paket 6, ist aber Entscheidung E-2: erst messen. Das Werkzeug `werkzeuge/pruefsammlung.py heilung`
(Paket 1a) liegt bereit; die Grenze wird erst nach Patricks Lauf mit Kunden-STEPs festgelegt.
