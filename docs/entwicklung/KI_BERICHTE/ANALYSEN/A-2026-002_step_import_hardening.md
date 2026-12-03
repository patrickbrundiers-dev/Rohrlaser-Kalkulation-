# ANALYSEBERICHT A-2026-002: STEP-Importkern härten (Bestandsaufnahme)

| Feld | Inhalt |
|---|---|
| Auftragsnummer | A-2026-002 (zu Entwicklungsauftrag C-2026-002) |
| GitHub-Issue | – (Auftrag von Patrick im Projekt-Thread, 03.12.2026) |
| Bereich / Risikostufe | STEP-Import, Geometrie, Messgenauigkeit, Viewer / **hoch** |
| Analysiert von / am | Claude / 03.12.2026 |
| Stand des Codes | `main` Commit `43670a2f440b6c53101e7095fad398d4c54a0184`, Version 0.9.618 |
| Offene Änderungen am selben Code | PR #778 (Supportpaket 03.12., offen): ändert `step_geometrie.py` an der Profil-/Halfenschienen-Erkennung, Gewindedarstellung und `koerper_messen`, **nicht** an `lies_step_info`, Kantenkatalog, Geometrieprüfung oder Endenwertung. Nach dessen Merge verschieben sich die Zeilennummern in `step_geometrie.py` um bis zu etwa 75 Zeilen; die Befunde bleiben gleich. |
| Produktiver Code geändert | **Nein** |

Begleitdokumente: Konzept [K-2026-002](../KONZEPTE/K-2026-002_step_import_hardening.md), Testplan
[T-2026-002](../TESTPLAENE/T-2026-002_step_import_hardening.md).

## 1. Fragestellung und Umfang

Untersucht wurden die fünf Bereiche aus C-2026-002 am Quellcode von `main` und mit kleinen, reproduzierbaren Versuchen
in derselben OpenCascade-Version, die das Programm ausliefert:

1. Prüftransparenz bei großen STEP-Dateien (Schnellmodus ab 20 MB),
2. Kanten- und Kurvenprüfung (23 Prüfstellen, 5.000-Kanten-Grenze, Linienzug-Prüfung),
3. 3D-Viewer: Genauigkeit nach der Punktreduzierung (400 Punkte je Kante),
4. Geometrieheilung und Toleranzen,
5. Endenerkennung und Sonderkonturen.

Jede Aussage ist gekennzeichnet:

- **[N] nachgewiesen** – durch Codepfad eindeutig belegt oder durch einen reproduzierbaren Versuch (Anhang A),
- **[R] Risiko** – technisch möglich, aber nicht an einer realen oder Prüfdatei gezeigt,
- **[F] offene Frage** – braucht eine Entscheidung oder weitere Daten.

## 2. Vorgehen

Gelesen: `AGENTS.md`, `CLAUDE.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `.github/copilot-instructions.md`,
`docs/entwicklung/` (Prozesse, Vorlagen), `docs/system-audit/CAD_IMPORTKERN_2411.md`,
`docs/system-audit/STEP_KONTURABDECKUNG_3011.md`, `docs/system-audit/STEP_ENDEN_2911.md`, `tests/alle.py`.

Untersuchte Dateien und Funktionen (Zeilen auf Commit `43670a2`):

| Datei | Funktionen / Stellen |
|---|---|
| `programm/step_messung/step_geometrie.py` | `GROSS_AB_MB`, `SCHNELL_OHNE`, `_grosse_datei_einstellen` (264–284), `lies_step_info` (314–394), `_caf_uebertragen` (588), `_naehen` (717), `_ohne_natuerliche_grenze` (753), `Teil.pruefstatus` (171), Endenwertung `ENDE_A_*` (2947–2954), `ende_a_wertung`/`_ende_a_wertung` (2960–3057), `ende_a_umdrehen`/`_ende_b_aufwaendiger` (3060–3082), `linien_kennung` (6416), `netz_abweichung` (6433), `kanten_katalog` (6444), `dreiecksnetz` (6460–6520), `REPARATUR_MESSEN` (7208), `_geometrie_pruefen` (7237–7270), `_datei_pruefung` (7273–7325) |
| `programm/step_messung/step_kantenkatalog.py` | Konstanten (55–57), `linien_parameter` (65), `linien_abweichung` (88), `_abw_2d3d` (101), `anzeige_linie` (127), `katalog` (148), `_kante` (166), `zusammenfassung` (210) |
| `programm/step_messung/step_qualitaet.py` | Grenzwerte (33–45), `geometrie_art` (88), `datei_kopf` (127), `_toleranzen` (269), `_fehlerarten` (298), `reparatur_probe` (366–424), `koerper_pruefen` (427–487), `datei_zusammenfassung` (606) |
| `programm/step_messung/step_vorschau3d.py` | `GROSS_AB_MB`/`SCHNELL_OHNE` (51–52), `lesen` (130–162) |
| `programm/step_messung/step_lesecache.py` | Schlüssel und `LESER_STAND` (15–17, 40, 72) |
| `programm/rohrlaser/step_viewer.py` | `WARN_*` (89–91), `kante_ungeprueft` (630), `kante_warnungen` (641), `kanten_ebene` (653) |
| `programm/rohrlaser/importanalyse_dialog.py` | `geometrie_zeilen` (540), `pruefung_kopf_html` (576), `protokoll_html` (618), `kanten_zeilen` (667–690) |
| `programm/rohrlaser/schneidfolge.py` | `zuege` (339) – liest die Konturlinienzüge `netz["l"]` |
| `programm/rohrlaser/messen3d.py` | Kreis-Einpassung aus `netz["l"]` (150–160) |
| `tests/test_step_enden_lage.py`, `tests/test_kantenkatalog.py`, `tests/test_cad_importkern_2411.py`, `tests/daten/kurven_pruefsatz_soll.json` | Abdeckung der Tests |

Umgebung der Versuche: Cloud-Container Linux x86_64, 4 Kerne, 15 GB RAM, Python 3.13, `cadquery-ocp==8.0.1.1.0`
(OpenCascade 8.0.1, wie `requirements.txt`). Die Versuche liegen nicht im Repository; ihr Kern steht in Anhang A.

Ausgeführte Tests (unveränderter Code, `runuser -u nobody`, `tests/alle.py --nur …`): siehe Abschnitt 4.

## 3. Befunde

### 3.1 Große STEP-Dateien: Schnellmodus (Bereich 1)

**Was der Code vorsieht.** Ab `GROSS_AB_MB = 20` MB (Dateigröße) sollen beim Einlesen die zwei ShapeFix-Prüfungen
`FixShape.FixNonAdjacentIntersectingEdgesMode` und `FixShape.FixSelfIntersectionMode` aus sein
(`step_geometrie.py:264–284`). `lies_step_info` ruft `_grosse_datei_einstellen([caf, r], pfad)` **vor**
`r.ReadFile(...)` auf und verwirft den Rückgabewert (`step_geometrie.py:340`). Dieselbe Logik steht ein zweites Mal in
`step_vorschau3d.lesen` (Zeilen 144–151), dort ebenfalls vor `ReadFile`.

**B1-1 [N] Der Schnellmodus wirkt in OpenCascade 8.0.1 nicht.** Versuch V1 (Anhang A): Werte vor `ReadFile` gesetzt
sind direkt danach nicht mehr im Leser (`GetShapeFixParameters()` leer), und nach dem Übertragen stehen die
54 Standardwerte mit `FixSelfIntersectionMode = -1` (an) im Leser – für `STEPControl_Reader` und für
`STEPCAFControl_Reader` samt innerem Leser gleich. Zeitmessung mit einer künstlichen 26-MB-Datei (Vierkantrohr
50 × 50 × 3, 6.000 mm, 3.000 Bohrungen Ø 4 auf einer Seite, V2):

| Variante | Übertragen (TransferRoots) | Parameter danach |
|---|---|---|
| A Standard (kleine Datei, wie heute) | 133,7 s | 54 Werte, Prüfung an |
| B wie `lies_step_info` (Werte vor `ReadFile`) | 131,5 s | 54 Werte, Prüfung **an** |
| C Werte nach `ReadFile`, Standardwerte + zwei Schalter aus | 5,5 s | 54 Werte, Prüfung aus |
| D Werte nach `ReadFile`, nur die zwei Schlüssel | 4,6 s | **2** Werte |

Für diese saubere Prüfdatei liefern A, C und D denselben Körper (Volumen 3.270.976,4421 mm³, 6.008 Flächen, 18.018
Kanten, größte Toleranz 1e-7 mm, gültig). Bei einer Datei mit echten Fehlern kann das anders sein; das ist nicht
gemessen [R].

Folge: Heute laufen auch bei Dateien ab 20 MB **alle** Prüfungen. Für die Messgenauigkeit ist das der sichere
Zustand; die Zeitersparnis aus „Performance-Update P5“ (0.9.123, 80 → 13 min, `neuerungen.py:4005`) gibt es mit
OpenCascade 8.0.1 nicht mehr. Wann sie verloren ging, lässt sich im (flachen) Klon nicht nachvollziehen; vermutlich mit
dem Wechsel auf OCCT 8.0.1. Es kann also nirgends eine Datei „als vollständig geprüft erscheinen, obwohl Prüfungen aus
waren“ – sie waren nie aus.

**B1-2 [N] Würde man nur die Reihenfolge korrigieren, gingen alle übrigen Heilungs-Parameter verloren.** Variante D:
Eine Tabelle mit nur zwei Schlüsseln ersetzt die ganze Parametertabelle; die übrigen 52 STEP-Standardwerte
(u. a. `FixShape.Tolerance3d`, `MaxTolerance3d`, Flächen-/Drahtmodi) fehlen dann. Welche Werte die Heilung in diesem
Fall nimmt, ist nicht dokumentiert. Ein korrekter Schnellmodus muss die vollständige Standardtabelle übernehmen und nur
die zwei Schlüssel ändern (Variante C).

**B1-3 [N] Der Rückgabewert wird verworfen; es gibt keinen Prüfstatus „beschleunigter Import“.** Weder `info`
(`lies_step_info`), noch `qualitaet`, `pruefung_datei`, JSON, Importanalyse oder Viewer kennen ein Feld dafür.
Die Messdauer je Phase steht in `info["phasen"]`, der Lesemodus nicht.

**B1-4 [N] Rückfallpfad.** Scheitert die Übertragung mit Baugruppenstruktur (`_caf_uebertragen` gibt `None`), liest
`lies_step_info` die Datei mit einem **neuen** `STEPControl_Reader` ohne `_grosse_datei_einstellen` noch einmal
(`step_geometrie.py:362–367`). Selbst ein funktionierender Schnellmodus gälte im Rückfall also nicht; die beiden Wege
hätten unterschiedliche Prüftiefe. Auch der Rückfall selbst wird nur still ausgeführt (kein Hinweis „ohne Struktur
gelesen“).

**B1-5 [N] Zwei Kopien derselben Logik** (`step_geometrie` und `step_vorschau3d`). Der Vorschau-Schlüssel enthält das
Merkmal „groß“ (`step_vorschau3d.py:83`), der Lese-Zwischenspeicher hängt an `LESER_STAND`
(`step_lesecache.py:40`, Prüfsumme über `_grosse_datei_einstellen` in `tests/test_cad_kern_3_2411.py` (Zeilen 47, 63)). Jede
Änderung am Schnellmodus muss `LESER_STAND` hochzählen, sonst kommen alte Körper aus dem Speicher.

**Antworten auf die Fragen 3.1 des Auftrags**

| Nr. | Frage | Antwort |
|---|---|---|
| 1 | Welche Prüfungen bei welcher Größe? | Heute alle ShapeFix-Standardschritte bei jeder Größe (B1-1). Gedacht war: ab 20 MB ohne die zwei Schnittprüfungen. |
| 2 | Gilt es für beide Leser gleich? | Gesetzt wird an beiden, wirksam an keinem (V1). |
| 3 | Rückfall Baugruppenleser → normaler Leser? | Neuer Leser ohne Schnellmodus (B1-4). |
| 4 | Kann eine Datei trotz deaktivierter Prüfungen als vollständig geprüft erscheinen? | Heute nein (nichts ist deaktiviert). Sobald der Schnellmodus repariert wird: ja, weil kein Status existiert (B1-3) – deshalb Paket 1 vor jeder Reparatur. |
| 5 | Welche nachgelagerten Prüfungen erkennen Probleme trotzdem? | `koerper_pruefen`: `BRepCheck_Analyzer` (Gültigkeit), `ShapeAnalysis_Wire.CheckSelfIntersection` je ungültiger Fläche (bis 300 Flächen, `step_qualitaet.py:309`), offene/falsch orientierte Kanten, Toleranzstufen; Kantenkatalog; Bilanz der Schnittkanten; Abgleich mit CAD-Prüfwerten (GVP). Sie erkennen eine Selbstüberschneidung nur, wenn der Körper dadurch ungültig ist. |
| 6 | Folgen des Abschaltens? | Sich kreuzende Kanten in einem Draht bleiben ungeheilt; der Körper ist dann meist ungültig → Status „fehlerhaft“/„reparierbar“ und Reparatur-Probe. Ob Messwerte dabei anders würden, ist nicht gemessen [R]. |
| 7 | Wie transparent darstellen? | Konzept K-2026-002, Abschnitt 3 (Prüfprofil je Datei). |

### 3.2 Kanten- und Kurvenprüfung (Bereich 2)

**B2-1 [N] 23 Prüfstellen gleichmäßig im Parameter.** `_abw_2d3d` vergleicht 3D-Kurve und Flächenkurve an
`u0 + (u1 − u0)·k/22`, k = 0…22 (`step_kantenkatalog.py:101–117`), wie `BRepCheck`/`ShapeAnalysis_Edge.CheckSameParameter`
mit 23 Stellen. Die Stellen hängen weder von Krümmung noch von Knoten oder Bogenlänge ab.

**B2-2 [N] Lokale Abweichungen zwischen den Stellen bleiben unentdeckt.** Versuch V3: Kante 100 mm (3D-Gerade) auf
einer Ebene, Flächenkurve mit einer 0,05 mm hohen, 1 mm breiten Beule bei u = 2,27 mm (zwischen Stelle 0 und 1).
Ergebnis: Kantenkatalog `abw_2d3d = 0,000000 mm`, `ShapeAnalysis_Edge.CheckSameParameter(…, 23)` meldet keine
Abweichung, `BRepLib_ValidateEdge` mit `SetExactMethod(True)` findet **0,050001 mm**, `GeomLib_CheckCurveOnSurface`
**0,050000 mm bei u = 2,270** (je unter 1 ms). Das ist ein künstlicher Fall; auf der Prüfbasis (169 Dateien) liegt der
gemeldete Höchstwert bei 0,000002 mm (`STEP_KONTURABDECKUNG_3011.md`). Ob reale Kundendateien solche Spitzen haben,
ist offen [F].

**B2-3 [N] Gleicher Parameter für 3D- und Flächenkurve.** Der Vergleich bei gleichem `u` ist nur bei
SameParameter-Kanten sinnvoll. Kanten ohne SameParameter-Kennung würden mit zu großer Abweichung gemeldet (falscher
Alarm, keine verdeckte Abweichung) [R, Richtung „zu vorsichtig“]. Periodische und beschnittene Kurven: der Bereich
kommt aus der Kante (`FirstParameter`/`LastParameter` des Adapters), das ist korrekt; nichtlinearer Parameterverlauf
(B-Spline, rational) verdichtet die Stellen dort, wo der Parameter langsam läuft – auf langen Abschnitten mit schnellem
Parameter liegen sie weit auseinander [R].

**B2-4 [N] Über 5.000 Kanten je Rohr keine 3D/2D-Prüfung, und das bleibt in Importanalyse und Viewer unsichtbar.**
`pruefen_2d3d = len(kanten_info) <= MAX_KANTEN_2D3D` (`step_kantenkatalog.py:155`). Dann ist je Kante
`abw_2d3d = None`, `ohne_flaechenkurve = 0` (`:194–197`), in der Zusammenfassung `pruefung_2d3d = False` und
`max_abw_2d3d_mm = None` (`:227, 231`). Folgen:
- `importanalyse_dialog.kanten_zeilen` (667–690) wertet `pruefung_2d3d` nicht aus; die Zeile „3D-Kurve zu
  Flächenkurve“ entfällt einfach, die Kantenzeile bleibt **grün**, wenn die Abdeckung 1,0 ist.
- `step_viewer.kante_ungeprueft` (630–638) prüft nur Rolle, `ohne_flaechenkurve` und Kurvenart; eine Kante ohne
  3D/2D-Prüfung gilt dort als **geprüft**.
- `koerper_pruefen` und `pruefstatus` kennen den Kantenkatalog nicht; der Körperstatus bleibt „korrekt“.

Der Docstring nennt ein Feld `ohne_2d3d_pruefung` (`:56`), das es nicht gibt. Die Prüfbasis enthält kein Rohr mit mehr
als 5.000 Kanten (größtes laut `STEP_KONTURABDECKUNG_3011.md` deutlich darunter), der Pfad ist also ungetestet.

**B2-5 [N] Linienzug-Prüfung mit drei Zwischenstellen.** `linien_abweichung` (88–98) misst je Abschnitt bei 25/50/75 %
den Abstand Kurve–Sehne und addiert die Rundung 0,0087 mm. Die Abschnitte sind gleichmäßig im Parameter, 2 bis 120
(`linien_parameter`, 65–72); bei langen oder stark gekrümmten Kanten ist die Sehnenabweichung dadurch nicht begrenzt,
sondern nur gemessen. Gemessen auf der Prüfbasis: höchstens 0,111 mm (P07, Kreis), 8 Rohre über 0,05 mm
(Viewer-Warnung `WARN_LINIE = 0,05`). Drei Stellen erkennen das Maximum für Kreise und flache Kurven gut, für
Kurven mit Wendepunkten oder Knoten innerhalb eines Abschnitts nicht sicher [R].

**B2-6 [N] Kantenkatalog nur für Rohre.** `q["kantenkatalog"]` wird nur gesetzt, wenn `t.kanten` existiert
(`step_geometrie.py:7264–7265`); Bleche, Dreh-/Frästeile und nicht messbare Körper haben keinen. Ihr Status sagt
darüber nichts.

**Antworten auf die Fragen 3.2**

| Nr. | Antwort |
|---|---|
| 1 | Gleichmäßig im Kantenparameter, 23 Stellen inkl. Enden (B2-1). |
| 2 | Nein, enge Radien, Krümmungswechsel und Spline-Knoten werden nicht gezielt erfasst (B2-1, B2-3). |
| 3 | Ja, nachgewiesen am künstlichen Fall (B2-2). |
| 4 | Periodisch/beschnitten: Bereich korrekt. Nichtlinearer Parameter: ungleiche Dichte (B2-3). |
| 5 | Keine Prüfung, nur `pruefung_2d3d = False` im JSON (B2-4). |
| 6 | Nein: weder Importanalyse noch Viewer noch Körperstatus zeigen es (B2-4). Ausnahmen je Kante stehen in `ausnahmen` und werden angezeigt. |
| 7 | Zwingend für Kanten mit Rolle Kontur, Schnittkante ohne Kontur, Schnittkante innen, Schnittflächenkante (sie bestimmen Schnittlänge und Schneidweg). Reduzierbar für Modellkanten und Nähte – Vorschlag im Konzept, Freigabe nötig. |

### 3.3 3D-Viewer und Punktreduzierung (Bereich 3)

Es gibt **zwei** Linienzug-Arten, die man auseinanderhalten muss:

| | Konturlinien `netz["l"]` | Ebene „Alle Kanten“ `netz["ka"][i]["z"]` |
|---|---|---|
| Erzeugt in | `dreiecksnetz` (`step_geometrie.py:6497–6510`) über `linien_parameter` | `anzeige_linie` (`step_kantenkatalog.py:127–145`), nur mit `--netze-kanten` |
| Abtastung | 2–120 Abschnitte gleichmäßig im Parameter | `GCPnts_TangentialDeflection(winkel, abw)` |
| Reduzierung | keine | jeder k-te Punkt, k = ⌈n/400⌉ |
| Geprüft | `abw_linie` nur für Konturkanten | gar nicht |
| Genutzt von | 3D-Ansicht, **Schneidfolge** (`schneidfolge.zuege`, 339–355), **3D-Messen** (`messen3d`, Kreis-Einpassung 150–160) | nur Viewer-Ebenen KA/KU/KW |

**B3-1 [N] Nach der Ausdünnung wird nicht erneut geprüft, und die Abweichung wird größer als die Vorgabe.** Versuch V4:
Gewinde-Wendel (B-Spline, r = 5 mm, Steigung 1,5 mm, 100 mm lang):

| abw (Vorgabe) | Punkte TangentialDeflection | Punkte Anzeige | Abweichung vorher | Abweichung nach Ausdünnung |
|---|---|---|---|---|
| 0,02 mm | 1.292 | 324 | 0,020 mm | **0,404 mm** |
| 0,16 mm | 733 | 367 | 0,153 mm | **0,355 mm** |
| 0,50 mm | 744 | 373 | 0,170 mm | 0,497 mm |

Ein Lauf über alle 170 Prüf-STEPs in `tests/` fand **keine** Kante über 400 Punkte; auf der Prüfbasis greift die
Ausdünnung also nie. Betroffen sind lange Wendeln (modellierte Gewinde, Spiralen) und lange Freiformkanten.

**B3-2 [N] Ecken innerhalb einer Kante können verschwinden.** Die Ausdünnung nimmt jeden k-ten Punkt ohne Rücksicht
auf Knick (C0-Knoten eines B-Splines) oder kurze Abschnitte. Eine Ecke zwischen zwei Kanten bleibt erhalten, weil
Anfang und Ende jeder Kante immer im Zug stehen (`idx[-1] != n` → Endpunkt ergänzt).

**B3-3 [N] Rundung.** Alle Linienzüge und Netzpunkte werden auf 0,01 mm gerundet (höchstens 0,0087 mm räumlich);
`linien_abweichung` rechnet das ein, `anzeige_linie` nicht.

**B3-4 [N] Zuordnung bleibt eindeutig.** Jede Linie der Ebene trägt `kante:<nr>` (`step_viewer.kanten_ebene`), `nr` ist
der Index des Katalogs; die Konturlinien tragen `kontur:<nr>` über `linien_kennung`. Die Kennung `sig` (Kurvenart,
Länge 0,01 mm, Mitte 0,1 mm) ist zusätzlich lageabhängig (Dateilage), also nur für dieselbe Datei stabil.

**B3-5 [N] Viewer unterscheidet heute nicht sichtbar zwischen exakter Messgeometrie und Darstellung.** Es gibt keinen
Hinweis „Darstellung vereinfacht“; `kante_warnungen` warnt nur über `abw_linie` (Konturlinie), nicht über die
Anzeige-Linie der Ebene „Alle Kanten“.

**B3-6 [N] Die Konturlinien sind keine reine Darstellung.** Schneidfolge und 3D-Messwerkzeug lesen `netz["l"]`. Jede
Änderung an `linien_parameter` ändert damit Startpunkte/Wege der Schneidfolge (nicht bitgleich) – so auch in
`STEP_KONTURABDECKUNG_3011.md` („Konturlinien neu abtasten: würde die Schneidfolge ändern“) und im Test
`test_kantenkatalog.py` („Abtastung geändert“). Die Schnittlänge selbst kommt aus der exakten Kurve.

**B3-7 [R] Falscher Eindruck einer anderen Kontur.** Bei B3-1 kann eine Wendel im Viewer als Zickzack mit bis zu
0,4 mm Abweichung erscheinen; Messwerte und Schneidweg ändert das nicht (die Ebene `ka` wird nirgends gerechnet).

### 3.4 Geometrieheilung und Toleranzen (Bereich 4)

Ablauf heute:

1. `datei_kopf` liest `UNCERTAINTY_MEASURE_WITH_UNIT` (gröbste Angabe, `step_qualitaet.py:150–154`).
2. Leser mit OpenCascade-Standard: `read.precision.mode = File`, `read.maxprecision.mode = Preferred`,
   `read.maxprecision.val = 1 mm` (V5: Werte aus `Interface_Static`). Die Heilung (ShapeFix) läuft **während**
   `Transfer`, am einzigen vorhandenen Körper; einen ungeheilten Körper gibt es im Programm nicht.
3. Lose Flächen: `_naehen` mit 0,01 mm, `ShapeFix_Solid`, ggf. `_ohne_natuerliche_grenze`.
4. `koerper_pruefen`: Toleranzen **nach** dem Einlesen (`_toleranzen`), Schale, Gültigkeit, Fehlerarten.
5. Reparatur-Probe an einer Kopie (`reparatur_probe`), nur bei Fehlern und bis 5.000 Flächen.
6. `_geometrie_pruefen`: gemessen wird der gelesene Körper; nur wenn dessen Messung scheitert und die Probe Klasse 1
   ist, die reparierte Kopie (`gemessen_mit_reparatur`).
7. JSON `geometriepruefung`, Importanalyse (Reiter Geometrieprüfung, Protokoll), Viewer.

**B4-1 [N] „Toleranzen bis 1 mm“ ist keine harte Grenze.** Mit `read.maxprecision.mode = Preferred` darf OpenCascade
1 mm überschreiten, um die Form gültig zu halten. Der Docstring `step_qualitaet.py:10–11` und
`STEP_KONTURABDECKUNG_3011.md` („bis 1 mm“) sind ungenau; `CAD_IMPORTKERN_2411.md:29–31` beschreibt es richtig. Da die
Toleranzen nach dem Einlesen gemessen und gestuft werden (> 0,1 mm = „kritisch“ → Status „unsicher“), wird eine
Überschreitung angezeigt.

**B4-2 [N] Toleranzen „vor“ der Heilung sind nicht messbar,** nur die Datei-Genauigkeit als Bezug. Der Hinweis
„Toleranz durch Heilung vergrößert“ (`koerper_pruefen`, 468–469) vergleicht Endzustand gegen Datei-Angabe. Toleranzen
nach dem Nähen sind dieselben wie in Schritt 4 (keine Messung zwischen Nähen und Prüfung nötig, weil `koerper_pruefen`
den genähten Körper sieht). Einzelne Heilungsschritte des Lesers protokolliert das Programm nicht. Ob OpenCascade sie
über die Meldungen des Übertragungsprozesses (`TransferReader`/`TransientProcess`) je Eintrag zugänglich macht, ist
ungeprüft [F] – Machbarkeitsprobe im Konzept.

**B4-3 [N] Original oder Reparatur ist nachvollziehbar.** `q["gemessen_mit_reparatur"]`, Hinweistext an erster Stelle
und Protokollzeile in der Importanalyse (`importanalyse_dialog.py:647–648`). Der Status ist dann „reparierbar“.

**B4-4 [N] Mehrere Reparaturschritte kumulieren nicht im Messweg:** die Probe arbeitet immer an einer Kopie des
gelesenen Körpers, es wird höchstens einmal repariert. Kumuliert sind aber Leser-Heilung + Nähen + Probe; nur der
letzte Schritt wird verglichen [R].

**B4-5 [R] Globale Kennwerte reichen nicht für lokale Konturtreue.** Klasse 1 verlangt Hülle ≤ 0,001 mm, Volumen und
Oberfläche ≤ 1e-5 relativ, Toleranz ≤ 0,01 mm (`reparatur_probe`, 411–412). Eine Reparatur, die eine kleine Kontur
(z. B. Bohrung Ø 2 in einem großen Rohr) um 0,05 mm verschiebt, ändert Volumen und Oberfläche um weniger als 1e-5 und
die Hülle gar nicht – sie wäre Klasse 1. Bei falsch orientierten Flächen wird das Volumen bewusst nicht verglichen
(`or v_falsch`). Kein Vergleich je Fläche oder je Kante.

**B4-6 [N] Über 5.000 Flächen: keine Reparatur-Probe, Status eindeutig.** Hinweis „keine Reparatur-Probe (über 5000
Flächen)“ und Status „fehlerhaft“ (476–480). `_fehlerarten` untersucht höchstens 300 ungültige Flächen
(`FEHLER_FLAECHEN_MAX`); darüber werden die Zahlen ohne Hinweis abgeschnitten [N, kleiner Transparenzmangel].

**B4-7 [N] Statuswerte je Fehlerpfad.**

| Pfad | Status |
|---|---|
| keine Fehler, Toleranz ≤ 0,01 mm, Datei-Genauigkeit ≤ 0,01 mm, kein Nähen | korrekt |
| Toleranz grob/kritisch, genäht, Datei gröber als 0,01 mm | unsicher |
| Fehler + Probe Klasse 1/2 | reparierbar |
| Fehler + Probe Klasse 3, keine Probe (> 5.000 Flächen, `reparatur=False`) | fehlerhaft |
| Ausnahme in `koerper_pruefen` | unsicher + Hinweis |
| Ausnahme in `_geometrie_pruefen` vor der Prüfung | kein `qualitaet` → Importanalyse „nicht geprüft“ |
| Datei netzbegrenzt, doppelt, CAD-Prüfwerte „prüfen“ | korrekt → unsicher (`_datei_pruefung`) |
| CAD-Prüfwerte „abweichung“ | fehlerhaft (außer reparierbar) |
| nur Netz | fehlerhaft, nicht messbar |

Eindeutig ist das in allen Pfaden. **Nicht** berücksichtigt werden: Lesemodus (B1-3), fehlende 3D/2D-Prüfung (B2-4),
Kantenzahl Datei ≠ gelesen (nur Hinweis), Rückfall ohne Struktur (B1-4).

**B4-8 [N] Gültigkeit nur mit Standardmethode.** `BRepCheck_Analyzer` läuft ohne `SetExactMethod` (Stichprobenprüfung
der Kurven auf Flächen); OCP 8.0.1 bietet die exakte Methode an. Ob sie auf der Prüfbasis andere Ergebnisse liefert,
ist nicht gemessen [F].

**B4-9 [F] Frühere Messung „Heilungsgrenze 0,01 mm ohne Unterschied“.** `STEP_KONTURABDECKUNG_3011.md` berichtet,
`MaxTolerance3d = 0,01` über `SetShapeFixParameters` an beiden Lesern habe auf 169 Dateien nichts geändert. Wurde
dabei wie in `lies_step_info` vor `ReadFile` gesetzt, war die Einstellung nach B1-1 wirkungslos; das Ergebnis ist dann
nicht belastbar. Der Versuchscode ist nicht im Repository.

### 3.5 Endenerkennung und Sonderkonturen (Bereich 5)

Regel (`_ende_a_wertung`, `_ende_b_aufwaendiger`): Klasse je Ende 0 gerade / 1 eben schräg / 2 sonst; bei gleicher
Klasse entscheidet die Fläche des Endmerkmals (`ENDE_A_GLEICH = 1e-4` relativ), dann der Schwerpunkt
(`ENDE_A_SCHWERPUNKT = 1e-6` der Länge), sonst bleibt die Dateilage. Flächen gehören zum Ende, wenn sie bis
`ENDE_A_TOL = 0,05 mm` an das Ende reichen; Wände sind Trägerflächen über mehr als `ENDE_WAND = 0,5` der Länge;
Längsflächen kürzer als `KURZ = 0,1` der Länge zählen zur Endzone.

**Bestehende Abdeckung** (`tests/test_step_enden_lage.py`): 48 Prüf-STEPs × 3 zufällige Lagen (Seed 20261129,
Drehachse/-winkel zufällig, Verschiebung ±2.000 mm); verglichen werden Profil, Länge (0,05 mm), Schneidweg gesamt/je
Ende/innen (0,1 mm), Endform, Schnittlänge und Gehrung je Ende, Konturen (Art, z), Prüfstatus. Dazu feste Sollwerte
für 14 Teile (L2), Rundrohr-Gehrung (L3), Modus „datei“ (L4), Einstellung (L5). Lauf am 03.12.: grün, 63 s.

**Abdeckungslücken [N] (kein Testfall vorhanden):**

| Grenzfall | Abgedeckt? |
|---|---|
| nahezu symmetrische Enden (Flächen innerhalb 1e-4, Schwerpunkt innerhalb 1e-6) | nein – genau an den Schwellen kann numerisches Rauschen Ende A/B tauschen [R] |
| zwei unterschiedliche komplexe Enden | teilweise (R09, S03) |
| sehr kurze Bauteile (L < 10 × Profil), sehr kurze Endabschnitte | nein |
| sehr kleine Gehrungswinkel (< 1°), nahezu rechtwinklig (89,9°) | nein; R03 nur 20/10° |
| nahezu tangentiale Übergänge, Schnittflächen < 0,05 mm vom Ende | nein; `ENDE_A_TOL` = 0,05 mm |
| Sattel + Gehrung, Fischmaul + Langloch, Fase am Ende, zweiachsig | ja (S03, S08, REF08/T09, R03/S07) |
| nicht konstanter Querschnitt | nur T13 Kegelrohr (nicht plausibel) im Kantenkatalog-Test, nicht im Lagetest |
| große Koordinaten (> 10⁵ mm vom Ursprung) | nein; nur ±2.000 mm |
| feste Drehungen um Hauptachsen (90°/180°, Spiegelsymmetrie) | nein, nur zufällige |
| offene Profile | U-Profil (REF15), nicht L/T/IPE |
| Ovalrohre | nein |

**B5-1 [R] Rundung in der Ebenen-Kennung.** `wertung` fasst Querflächen über `_richtung_key` und den auf 0,01 mm
gerundeten Ebenenabstand zusammen; liegt der Abstand nahe einer Rundungsgrenze, können zwei koplanare Flächen in
verschiedenen Lagen als zwei Ebenen gelten (Klasse 2 statt 0/1). Nicht beobachtet; mit großen Verschiebungen
wahrscheinlicher.

**B5-2 [N] Orientierung ändert nur die Benennung.** Der Lagetest zeigt auf der Prüfbasis gleiche Maße, Schneidwege und
Endformen in allen Lagen. Ob ein Tausch A↔B bei gleichen Maßen die Schneidfolge (Startende) ändert, prüft er nicht.

### 3.6 Abhängigkeiten zwischen den Bereichen

```
Bereich 1 (Prüfprofil/Status) ──► Grundlage für 2, 3, 4: alle melden ihre Einschränkungen in dasselbe Prüfprofil
Bereich 4 (Heilungsprotokoll) ──► braucht den Lesemodus aus 1; liefert Toleranzen für die Grenzwerte von 2
Bereich 2 (Kurvenprüfung)     ──► liefert je Kante „nachgewiesen bis x mm“; 3 nutzt dieselbe Prüffunktion
Bereich 3 (Viewer)            ──► nur Ebene „ka“ frei änderbar; „l“ hängt an Schneidfolge (B3-6)
Bereich 5 (Enden)             ──► unabhängig; Tests zuerst, braucht keine Codeänderung an 1–4
```

Reparatur des Schnellmodus (B1-1) ist **keine** reine Transparenzfrage: sie ändert, welche Heilung große Dateien
bekommen, und damit potenziell Geometrie. Sie darf erst nach Paket 1 (Status) und nur mit eigenem Vergleich kommen.

## 4. Messwerte und Testläufe

| Lauf | Ergebnis |
|---|---|
| `tests/alle.py --nur test_step_regression` | grün, 28,6 s |
| `test_step_enden_lage` | grün, 63,1 s |
| `test_step_enden_pruefung` | grün, 22,7 s |
| `test_cad_importkern_2411` | grün, 11,0 s |
| `test_step_viewer` | grün, 30,6 s |
| `test_kantenkatalog` | grün, 28,3 s |
| `test_cad_kern_3_2411` | grün, 88,0 s |
| V1 Parameter vor/nach `ReadFile` | Anhang A |
| V2 Zeit Schnellmodus 26 MB | A 133,7 s, B 131,5 s, C 5,5 s, D 4,6 s (je ein Lauf, kalt) |
| V3 Beule in der Flächenkurve | Katalog 0,000000 mm, exakt 0,050 mm |
| V4 Wendel | bis 0,404 mm statt 0,02 mm |
| Prüfbasis: Kanten > 400 Punkte | 0 von 170 Dateien |

Nicht ausgeführt: Benchmarks nach Abschnitt 4.3 des Auftrags (p50/p95/p99, Speicher, Hardware Windows) – das ist Teil
des Testplans T-2026-002 und braucht feste Prüfdateien. Keine Kundendateien verwendet.

Hinweis zum ersten Lauf: `test_step_viewer` und zwei Fälle von `test_cad_importkern_2411` brachen zuerst mit
`ImportError: libEGL.so.1` ab (Qt-Bibliothek fehlte im Container). Nach `apt-get install libegl1 …` (wie im Workflow
`pruefung.yml`) liefen beide grün; das war ein Umgebungs-, kein Codefehler. `test_step_referenz` steht in `EIGEN`
(eigener Aufruf) und wurde nicht ausgeführt. Der volle Lauf `tests/alle.py` wurde nicht gestartet (nur Doku geändert).

## 5. Alternativen (Kurzfassung, Details im Konzept)

| Variante | Vorteile | Nachteile | Aufwand | Risiko |
|---|---|---|---|---|
| Nur Transparenz (Status, Hinweise), Messwege unverändert | bitgleiche Messwerte, sofort wirksam | löst B2-2/B3-1 nicht | klein | niedrig |
| Transparenz + exakte Prüfmethoden von OpenCascade (`BRepLib_ValidateEdge` exakt, `GeomLib_CheckCurveOnSurface`) | belastbare Höchstwerte, OCCT-eigen | Laufzeit je Kante höher (V3: 0,2 ms) | mittel | mittel (nur Prüfwerte, keine Messwerte) |
| Feste Stichproben erhöhen (z. B. 100 statt 23) | einfach | kein Nachweis, Laufzeit linear | klein | täuscht Sicherheit vor |
| Schnellmodus reparieren | große Dateien bis 24× schneller beim Übertragen | andere Heilung → Messwerte können abweichen | klein | hoch |
| Schnellmodus entfernen (Ist-Zustand festschreiben) | ehrlich, einfacher Code | Zeit bleibt hoch | klein | niedrig |

## 6. Empfehlung

Reihenfolge wie im Auftrag mit einer Ergänzung: **Paket 1 (Prüfprofil) zuerst, Schnellmodus erst danach und getrennt
(Paket 1b) entscheiden.** Kurvenprüfung (Paket 3) vor Viewer (Paket 4), weil der Viewer dieselbe Prüffunktion nutzt.
Endentests (Paket 5) können parallel laufen, da sie keinen Code der anderen Pakete brauchen. Details:
K-2026-002 Abschnitt 9.

## 7. Vorgeschlagene Tests und Prüffälle

Siehe T-2026-002.

## 8. Nächster Schritt

Patrick entscheidet über das Konzept K-2026-002 und die offenen Fragen dort (Abschnitt 10). Ohne Freigabe keine
Änderung am Code.

## Anhang A: Versuche (reproduzierbar, OCP 8.0.1)

V1/V2 – Parameter des Lesers und Zeit:

```python
from OCP.STEPControl import STEPControl_Reader
from OCP.TCollection import TCollection_AsciiString as A
from OCP.collections import DataMap_TCollection_AsciiString_TCollection_AsciiString as W
K = ("FixShape.FixNonAdjacentIntersectingEdgesMode", "FixShape.FixSelfIntersectionMode")
r = STEPControl_Reader()
w = W(); [w.Bind(A(k), A("0")) for k in K]
r.SetShapeFixParameters(w)              # wie lies_step_info: VOR ReadFile
print(r.GetShapeFixParameters().Extent())   # 0  – Einstellung schon weg
r.ReadFile(pfad); r.TransferRoots()
p = r.GetShapeFixParameters()
print(p.Extent(), p.Find(A(K[1])).ToCString())   # 54 -1  (Standard, Prüfung an)
# Variante C: nach ReadFile die vollständige Standardtabelle (aus einem Leser nach TransferRoots) nehmen,
# die zwei Schlüssel auf "0" setzen, SetShapeFixParameters(...) -> danach 54 Werte, Schalter 0
```

Prüfdatei V2: `BRepAlgoAPI_Cut` von Kasten 6000 × 50 × 50 minus Innenkasten (Wand 3 mm) minus 3.000 Zylinder Ø 4 auf der
Oberseite (zwei Reihen à 1.500, gleichmäßig), `STEPControl_Writer`, 26,2 MB.

V3 – Beule in der Flächenkurve: 3D-Gerade (0,0,0)–(100,0,0), Flächenkurve als `Geom2d_BSplineCurve` Grad 1 mit
Knoten = x und Polen (0,0) (1,8,0) (2,27,0,05) (2,75,0) (100,0) auf `Geom_Plane` z = 0, `BRep_Builder.UpdateEdge`,
SameParameter/SameRange gesetzt. Dann `step_kantenkatalog._abw_2d3d(e, [face])` gegen
`BRepLib_ValidateEdge(BRepAdaptor_Curve(e), Adaptor3d_CurveOnSurface(...), True)` mit `SetExactMethod(True)`.

V4 – Wendel: `Geom2d_Line` mit Richtung (2π, 1,5) auf `Geom_CylindricalSurface` r = 5, Länge 100 mm Achse,
`BRepLib.BuildCurves3d_s`, dann `step_kantenkatalog.anzeige_linie(e, abw, 0,35)`; Abweichung des Zugs gegen die Kurve
mit 40 Zwischenstellen je Abschnitt.

V5 – Lesestandard: `Interface_Static.CVal_s("read.maxprecision.mode")` → `Preferred`, `read.maxprecision.val` → `1.`,
`read.precision.mode` → `File`.
