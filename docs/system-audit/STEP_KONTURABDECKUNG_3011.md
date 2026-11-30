# STEP-Import: Konturabdeckung und Kantenkatalog (30.11.2026)

Auftrag Patrick 30.11.2026: „Kompletten MD lesen und ausführlichen Plan erstellen alle Empfehlungen umsetzten“
(NexTube-Recherche „STEP-Import und Konturerkennung“). Plan: https://claude.ai/artifact/27ce4oBrzshuPeR7G3nc4h

Grundregeln bleiben: Konturen 100 % wie die STEP, nichts verschieben, Rohre mit Gravur bleiben Rohre, KI nur lokal,
kein fremder Code. Kein Paket ändert einen Messwert oder Preis (Vergleich unten).

## Pakete

| Paket | Inhalt | Wo |
| --- | --- | --- |
| K1 Kantenkatalog | jede B-Rep-Kante des Rohrs mit Kurvenart, Länge, Rolle, Flächen, Toleranz, 3D-/Flächenkurve, Abweichung der 3D-Linie, Kennung; Abdeckung; Kanten laut Datei gegen gelesen | `step_messung/step_kantenkatalog.py`, Prüfprotokoll der Importanalyse |
| K2 Kurven-Prüfsatz | 13 Prüfteile (Gerade, Kreisbogen, Ellipse, Hyperbel, Parabel, B-Spline, Bézier, Offset, beschnitten, gemischt, Naht, Fase, Kegelrohr) mit Sollwerten aus der Konstruktion | `tests/step_kurven/`, `tests/erzeuge_kurven_pruefsatz.py`, `tests/test_kantenkatalog.py` |
| K3 Geometrieart | B-Rep, Flächenmodell, facettiert, Netz, Draht, gemischt; Kurven-/Flächenarten und externe Verweise laut Datei; facettiert = „Maße netzbegrenzt“ (höchstens unsicher), reines Netz nicht messbar | `step_qualitaet.geometrie_art`, `step_geometrie.nur_netz`, Prüfteile G01/G02 (`tests/erzeuge_netz_pruefsatz.py`) |
| K5 nicht prüfbar | Schnittkontur ohne Umriss oder mit Schneidbarkeit 4 gilt nicht mehr still als fertigbar | `rohrlaser/fertigbarkeit.py` |
| K4 Viewer | Ebenen „Alle Kanten“, „Ungeprüfte Kanten“, „Kanten mit Warnung“; Klick auf eine Kante zeigt ihren Datensatz | `rohrlaser/step_viewer.py`, `step_viewer_fenster.py`, Netz-Ebene `ka` nur mit `--netze-kanten` |

## Ergebnisse auf der Prüfbasis (169 STEP-Dateien aus tests/step*/, 218 Rohre)

- Kanten im Katalog: 12.745, davon mit Datensatz 12.745 (Abdeckung 100 %), Schnittkanten ohne Kontur: 0.
- Kurvenarten: 9.816 Gerade, 2.341 Kreis, 373 Ellipse, 215 B-Spline.
- Rollen: 4.893 Kontur, 3.909 Modellkante, 3.520 Schnittkante innen, 253 Schnittflächenkante, 170 Naht.
- 3D-Kurve gegen Flächenkurve: höchstens 0,000002 mm.
- 3D-Linie (Anzeige) gegen exakte Konturkurve: höchstens 0,111 mm (P07 C-Profil 100, Kreis). 8 Rohre über 0,05 mm, alle
  größere Profile mit groberem Anzeigenetz. Das betrifft nur das Bild; Schnittlänge und Messung rechnen mit der
  exakten Kurve. Diese Kanten erscheinen im Viewer unter „Kanten mit Warnung“.
- Kanten laut Datei = gelesene Kanten in 165 von 167 Dateien. Abweichend: P07_Prisma_Kontur_kreuzt (12 in der Datei,
  16 gelesen; die Heilung teilt die kreuzenden Kanten) und G01 facettiert (POLY_LOOP statt EDGE_CURVE).
- Geometrieart: 162 B-Rep, 3 Flächenmodell, 1 facettiert, 1 Netz (die beiden neuen Prüfteile).
- Fertigbarkeit „nicht vollständig prüfbar“: 9 von 213 Rohren, alle offene Profile (U, L, T, Flachstahl, IPE) mit
  Bohrungen; offene Profile haben in der Messung keinen Umriss je Kontur, deshalb lief die Stegprüfung dort bisher nie.

## Vergleich alt gegen neu

`werkzeuge/step_benchmark.py vergleich` über alle 154 Prüf-STEPs, die es vor dem Umbau gab: gleich 154, anders 0
(ohne die neuen Felder kantenkatalog, kantenzahl, geometrie). Laufzeit 394,6 s → 378,6 s, also im Rauschen.

## Fund: reine Netz-STEP brachte den Messprozess zum Absturz

Eine STEP nur mit Dreiecken (AP242, TESSELLATED_SOLID/TRIANGULATED_FACE) liest OpenCascade als Flächen ohne Geometrie.
`ShapeAnalysis_ShapeContents.Perform` in der Geometrieprüfung brach daran mit Speicherzugriffsfehler ab (Prozess weg,
kein Hinweis). Jetzt: `nur_netz` erkennt solche Körper vor jeder Prüfung, das Teil ist „nicht messbar“ mit dem Hinweis,
eine STEP mit Volumenkörper anzufordern. Prüfteil G02.

## Heilungsgrenze beim Einlesen (nur gemessen, nicht eingebaut)

OpenCascade darf beim Einlesen Toleranzen bis 1 mm vergrößern (MaxTolerance3d der Formheilung). Probe mit 0,01 mm über
`SetShapeFixParameters` an beiden Lesern: alle 169 Prüf-STEPs liefern dasselbe Ergebnis wie mit 1 mm, Laufzeit gleich.
Die Prüfteile sind sauber und brauchen die Heilung nicht; ob Kundendateien mit groben Toleranzen anders würden, zeigt
erst ein Lauf über echte Kunden-STEPs. Ohne Patricks Freigabe bleibt 1 mm. (Über `Interface_Static` wirkt die Einstellung
nicht: der Leser von OCP 8.0.1 nutzt eigene Parameter.)

## Antworten auf die 16 Fragen der Recherche

| Nr. | Frage | Antwort |
| --- | --- | --- |
| 1 | Welcher CAD-Kern? | OpenCascade 8.0.1 über cadquery-ocp 8.0.1.1.0, eigener Messprozess (STEP-Import.exe). |
| 2 | Echte B-Rep oder nur Netz? | B-Rep für alle Messungen; das Netz ist nur Anzeige. Facettierte Dateien heißen jetzt „Maße netzbegrenzt“, reine Netze sind nicht messbar (K3). |
| 3 | Welche AP-Versionen? | AP203, AP214, AP242, dazu IGES, TUBX, LST, BPF, ArTube. Die Geometrieart je Datei steht im Prüfprotokoll (K3). |
| 4 | Welche Kurvenarten? | Alle, die OpenCascade liefert; je Kante jetzt im Kantenkatalog (K1), Prüfsatz K2 für jede Art. |
| 5 | Bleiben 3D-Kurven und Flächenkurven? | Ja; K1 prüft je Kante die Abweichung (höchstens 0,000002 mm auf der Prüfbasis). |
| 6 | Werden Splines zu Polylinien? | Nur für die Anzeige. Die Ebene „Alle Kanten“ zeichnet nach Sehnenabweichung (wie das Netz), die alten Konturlinien bleiben unverändert (Schneidfolge bitgleich). |
| 7 | Wie wird die Abweichung beim Zeichnen gemessen? | Netz 0,02–0,5 mm Sehnenabweichung; die Abweichung der Konturlinien misst K1 je Kante (höchstens 0,111 mm). |
| 8 | Werden kleine Kanten entfernt? | Nicht vom Programm. Kanten laut Datei gegen gelesen zeigt, wo die Heilung teilt oder zusammenlegt (P07). |
| 9 | Welche Toleranzen? | Lesen: Datei-Genauigkeit, Heilung bis 1 mm (0,01 mm gemessen ohne Unterschied). Messung 0,01 mm, Bilanz 0,01 mm, Warnung im Viewer ab 0,01 mm Kantentoleranz. |
| 10 | Nahtkanten? | Rolle „Naht“, nie Schnitt (C11: Naht läuft durch die Bohrung). |
| 11 | Instanzen und Lagen? | XCAF, gleiche Teile einmal gemessen, Lage je Instanz. |
| 12 | Wie viele Kanten gehen verloren? | 0 von 12.745 (Abdeckung 100 %). |
| 13 | Welche Enden fehlen? | 0 unsicher von 412 (#729); Fase am Ende ohne fehlende Kante (T09). |
| 14 | Modellkante oder Laserschnitt? | Rolle je Kante; im Viewer getrennt sichtbar (K4). |
| 15 | Was braucht 100 % Abdeckung? | K1 + K2 + K4, erfüllt auf der Prüfbasis. |
| 16 | Welche Grenzen bleiben? | Reine Netz-STEPs bleiben nicht messbar; die Heilung protokolliert OpenCascade nicht Schritt für Schritt; native Formate (SAT, X_T, JT) nur über kostenpflichtige Zusatzmodule. |

## Nicht gebaut (mit Grund)

- Eigener neuer Kern: OpenCascade deckt alle Kurvenarten ab, Abdeckung 100 %.
- Konturlinien neu abtasten: würde die Schneidfolge ändern (nicht bitgleich); die genauere Darstellung kommt als Ebene.
- NIST-Testdateien: keine Rohrteile, Nutzungsbedingungen unklar; K2 deckt die Kurvenarten ab.
- Heilungsgrenze 0,01 mm: ohne Wirkung auf der Prüfbasis, Entscheidung bei Patrick.
