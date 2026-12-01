# Abwicklungskern: Geschwindigkeit und Genauigkeit (Audit und Umsetzung)

Entwicklungsauftrag Patrick, 01.12.2026 („NexTube Abwicklungskern Geschwindigkeit Genauigkeit, erweitert“).
Programmstand: main 0.9.609 + dieser PR (0.9.610). Grundlage: Abwicklungskern #650 (Plan 2.0 N1–N7), Konturrolle und
Bilanz #663, exakte Rohrabwicklung #600, Kantenkatalog #740/#744 (Bericht `ABWICKLUNGSKERN_2411.md`,
`STEP_KONTURABDECKUNG_3011.md`).

Regeln für diesen Auftrag: Konturen 100 % wie die STEP; Optimierungen nur bitgleich; echte Genauigkeitsänderungen nur
mit gemessener Wirkung und Patricks Entscheidung; das Programm geht nie ins Internet.

## 1. Kurzfassung

- **Messbasis:** alle 170 Prüf-STEPs unter `tests/`, gemessen wie im Programm (Abwicklungskern an, Ende A nach
  Geometrie: neuer Schalter `step_benchmark.py lauf … --wie-programm`). Bisher maß der Benchmark ohne diesen Schalter
  im Modus „aus“ mit Ende A nach Datei, also nicht das, was das Programm rechnet.
- **Engpass:** Ein Drittel der Messzeit sind ebene Schnitte durch OpenCascade (`_schnitt`, 4.427 Schnitte, je ≈ 9 ms).
  Boolesche Operationen ≈ 10 %. Die eigentliche Abwicklung (Umfangsposition u, Länge z) kostet unter 5 %.
- **Bitgleich gebaut:** Fläche/Volumen je Shape nur einmal (im Mittel wurde jede Fläche 2,6-mal ausgemessen),
  Endwertung je Rohrsystem nur einmal (lief mit Ende A = Geometrie zweimal), Zähler im Tempo-Protokoll.
  **170 von 170 Dateien bitgleich**, reine Messzeit ≈ 19 % kürzer (Summe mit Programmstart 324 → 301 s).
- **Genauigkeit geprüft:** neue Solltests aus Formeln (`tests/test_abwicklung_analytisch.py`), Drehproben (starre
  Drehung + Verschiebung bis 5 m, je 3 Lagen) an 114 Prüfteilen mit einem Körper: 336 von 342 Lagen gleich (Profil,
  Maße, Querschnitt, Schneidweg, Enden, Konturen auf 0,01 mm); die 6 Abweichungen betreffen nur den Querschnitt der
  Freiform-/Ovalrohre R02 und I02.
- **Befunde** (Abschnitt 8): Freiform- und Ovalrohre haben je nach Lage im Raum einen um bis zu 0,7 % anderen
  Querschnitt (Schnittkurve nur grob angenähert); Rundrohr-Umfangsposition über ein Vieleck statt exakt (≤ 0,01 mm,
  Bohrung auf 0° bei u = Umfang statt 0); Prüfbasis bei 8 von 124 Dateien veraltet. Beide Genauigkeitsänderungen
  (G-A, G-B) hat Patrick am 01.12.2026 nach Messung freigegeben; sie sind gebaut. Gegenüber dem bitgleichen Stand
  ändern sich genau 9 der 170 Prüf-STEPs, nur Lage am Umfang/Umriss (5) und Querschnitt der Freiformrohre (4).

## 2. Architektur und Datenfluss (tatsächliche Funktionen)

```
STEP/IGES/TUBX/LST/BPF ─ step_geometrie.lies_step_info / datei_lesen          OCCT STEPCAFControl_Reader, ShapeFix
   │                     (Einheit → mm, Heilen, Nähen _naehen tol 0,01, Struktur, Kopien)
   └ analysiere_datei → koerper_messen → analysiere → _analysiere_naht → _analysiere
        ├ Blech/Kantteil (step_abwicklung, _blech_daten), Biegerohr, Kerbbiegen, Dreh-/Frästeil, Normteil
        └ _analysiere_profil → _profil_messen(solid)                                  Weiche Abwicklungskern
             ├ an: step_abwicklungskern.profil_vorgabe → lage()                         Achse aus Flächen
             │      flaechen/analytisch (Ebene, Zylinder, Extrusion, Freiform→GeomConvert 1e-4)
             │      achse (Längsflächenanteil ≥ 60 %, eindeutig ≥ 15 %), freie_bereiche (Merkmalskarte),
             │      3 Schnitte _schnitt, Gegenproben (gleich 1e-5, Volumen ≤ A·L), Lage _min_rechteck
             │   → _profil_messen_kern(vorgabe) → gegenproben (Vertrauen 100/80/0) → Stichprobe jedes 20. bisher
             ├ Rückfall/aus: _lage (_achse_grob Netz, _regelquerschnitt 7/41 Schnitte) + suche (bis 49 Schnitte)
             └ _profil_messen_kern: Querschnitt (best/passend), Profilform, Wand (_wand_messungen),
                  _Abwicklung(s_aussen, ref)  ── u(x, y), punkt(u), Umfang      Abwicklung Außenkontur
                  Merkmale = Schnittflächen, Kanten zur Außenhaut → Schneidweg = Σ Kantenlänge (GCPnts, exakt)
                  lage_auf_rohr: _u_entrollen (Naht in größte Lücke), _form_2d, _umriss_uv (0,05 mm, ≤ 300 Pkt.)
                  Enden: _endform, ende_pruefen + ende_a_wertung (Topologie), Bilanz _schneidweg_bilanz (0,01 mm)
        └ step_offenes_rohr.schliessen (U/C/Kantteil „aus dem Rohr“: Booleans), _anbau_trennen (25 Schnitte)
   └ datei_abschliessen (Kopien, Anbauteile, Verbund, Nähte, Erreichbarkeit)
Programm: rohrlaser/abwicklung.py (Mantel s↔t mit Eckradien, Bemaßung, DXF), schneidweg.py (einzige
Schnittlängen-Rechnung), dreid.py (2D-Rundrohr-Bohrung), Nesting/Export lesen die Messung (STEP-JSON).
```

Bibliothek: OpenCascade 8.0.1 über `cadquery-ocp==8.0.1.1.0` (fest). Einheiten: intern mm (Umrechnung nur beim Lesen,
`_einheit`). Koordinaten: Messsystem `ax3` mit Z = Rohrachse (Ende A bei zmin), X = längere Seite des kleinsten
umschreibenden Rechtecks; 0°-Bezug `_bezug` (Kasten: Mitte der breiten Seite nach oben, Rundrohr: oberste Stelle der
Datei); Umfangswinkel rechtsdrehend um A→B; u = Bogenlänge auf der Außenkontur ab 0°.

## 3. Profiling (gemessen, nicht vermutet)

py-spy 50 Hz über `abwicklungskern_vergleich.py tests --soll …` (Modus an, 124 Dateien, 98 s Rechenzeit), Anteil an
der Gesamtzeit:

| Rang | Funktion | Anteil | Bemerkung |
|---:|---|---:|---|
| 1 | `_schnitt` (BRepAlgoAPI_Section.Build) | 33,0 % | 4.427 Schnitte, Selbstzeit fast ganz in OCCT |
| 2 | `_anbau_trennen` → `_hohl_regel` | 14,6 % / 10,4 % | 25 Schnitte je Versuch, nur Rohre mit möglichen Anbauteilen |
| 3 | `step_offenes_rohr.schliessen` | 8,9 % | Booleans der Variante „aus dem Rohr“ |
| 4 | `step_abwicklungskern.lage` | 8,0 % | davon 4,3 % die drei Schnitte |
| 5 | `_profil_messen_kern.suche` | 6,6 % | Rückfall und Stichprobe (jedes 20. Teil) |
| 6 | `_lage` / `_regelquerschnitt` | 6,1 % | Rückfall, `_anbau_trennen` |
| 7 | `_boolesch` | 6,5 % | |
| 8 | `_min_rechteck`, `_strecken` | 4,7 % / 4,1 % | Python |
| 9 | `datei_lesen` | 4,9 % | |
| 10 | `_flaeche` | 3,8 % | davon 2,2 s Doppelrechnung (jetzt Ablage) |
| 11 | `ende_a_wertung` | 3,4 % | mit Ende A = Geometrie doppelt (jetzt einmal) |

Schnitte je Aufrufer (in-process, Summe 37 s): `_hohl_regel` 550 (9,1 s), `suche` 1.166 (7,4 s), `_regelquerschnitt`
1.000 (7,6 s), `lage` 702 (5,6 s), `vorgegeben` 678 (5,1 s), `step_knickrahmen.erkennen` 234 (1,5 s).
Kein Schnitt wurde doppelt gerechnet (gleiches Shape, gleiche Höhe: 0 von 4.427).

Versuche am Schnitt selbst (alle 4.427 Schnitte nachgerechnet): ohne Parallelmodus 37,0 s statt 30,8 s (langsamer),
Flächenfilter für jede Flächenzahl 29,9 s statt 30,8 s (Rauschen). **Der Schnitt ist nicht schneller zu machen**, ohne
weniger Schnitte zu rechnen; weniger Schnitte ändern die Ergebnisse in den letzten Stellen (Abschnitt 9).

Programmstart je Messprozess: 1,2 s, davon 0,69 s Laden von OpenCascade (nicht kürzbar).

Neu im Tempo-Protokoll je Datei (`phasen.zaehler`, Support-Paket): `schnitte`, `schnitte_s`, `boolesch`,
`boolesch_s`, `ablage_treffer`.

## 4. Toleranzen (zentrale Übersicht)

| Stufe | Wert | Ort |
|---|---|---|
| STEP lesen / Heilen | OCCT-Vorgabe, Heilgrenze 1 mm (unverändert, Entscheidung #744) | `lies_step_info`, `_grosse_datei_einstellen` |
| Nähen offener Flächenmodelle | 0,01 mm | `_naehen` |
| Freiform → Ebene/Zylinder | 1e-4 mm | `step_abwicklungskern.FREIFORM_TOL` |
| Achse parallel / senkrecht | 1 − \|cos\| ≤ 1e-6 / \|cos\| ≤ 1e-6 | `PARALLEL`, `SENKRECHT` |
| Merkmalskarte | Rand 0,5 mm, Ende 0,05 mm, frei ≥ 2 mm | `RAND`, `ENDE`, `FREI_MIN` |
| Querschnitte gleich | 1e-5 relativ (Gravur 2 %) | `QUER_GLEICH`, `QUER_GRAVUR` |
| Volumen-Gegenprobe | 1e-6 relativ | `TOL_VOLUMEN` |
| Schnitt: Kanten zu Drähten | 1e-4 mm | `_schnitt` |
| Kontur-Umriss: Kanten zu Drähten | 1e-3 mm | `_umriss_uv`, `_zuege_xyz` |
| Boolesche Operationen | Fuzzy 1e-3 mm | `FUZZY` |
| Punkt auf Wand | 0,05 mm | `TOL_WAND` |
| Abwicklung Außenkontur | Vieleck: Bögen 0,5 mm, Geraden 1 mm | `_strecken` → `_Abwicklung` |
| Naht u = 0 | 0,005 mm | `lage_auf_rohr` |
| Umriss ausdünnen | 0,05 mm, nur bei > 300 Punkten gröber (in allen 170 Prüf-STEPs nie nötig) | `UMRISS_PUNKTE` |
| Schneidweg | exakte Kantenlänge (GCPnts), Bilanz 0,01 mm | `_kantenlaenge`, `BILANZ_TOL` |
| 3D-Bearbeitung | ab 0,5° Schrägstellung | `SCHRAEG_3D`, `SCHWENK_3D` |
| Ausgabe | Lage/Maße auf 0,01 mm, Winkel 0,1° gerundet (nur in der Ausgabe) | `round(…, 2)` |
| Vergleich alt/neu | 0,01 mm bzw. 1e-5 relativ | `TOL_MM`, `TOL_REL` |

Geprüft auf Widersprüche: keine Stufe rundet ein Zwischenergebnis, das später weiterverwendet wird (gerundet wird nur
beim Schreiben der Ergebnisfelder; die Schnittlängen laufen ungerundet in `schneidweg`). Die Toleranzen der Konturkette
(1e-4 → 1e-3) liegen alle unter der Ausgaberundung 0,01 mm.

## 5. Geometrie-Matrix (Unterstützung laut Prüf-STEPs)

Status: **u** = unterstützt (Prüf-STEP vorhanden, Kern oder geprüfter Rückfall), **e** = unterstützt mit Einschränkung,
**n** = nicht unterstützt (Meldung), **?** = nicht geprüft (kein Prüf-STEP).

| Dimension | Fälle |
|---|---|
| Querschnitt | rund **u**, rechteckig **u**, quadratisch **u**, oval (FO/EO/HFO) **u** (EO: Querschnitt lageabhängig, G-B), RP-Sonderprofile **u** (Kern 6/7), offene Profile U/C/L/T/I **u**, polygonal **?** |
| Längsverlauf | gerade **u**, gebogen (Biegerohr, Kerbbiegen) **e** (eigene Module), konisch (T13 Kegelrohr) **e** (Drehteil/Freiform), segmentiert/Knickrahmen **e** |
| Endbearbeitung | rechtwinklig **u**, Gehrung **u**, Schrägschnitt zweiachsig **u**, Fischmaul/Sattel **u**, Mehrflächen-Ende **u** (Endprüfung meldet „unsicher“) |
| Innenbearbeitung | Bohrung **u**, Langloch **u**, Schlitz **u**, Fenster **u** (lange Fenster: Rückfall), Senkung/Fließloch/Gewinde **u**, Gravur **u** |
| Durchdringung | Rohr/Rohr (Stutzen) **u**, mehrere **u**, schräge Achsen **u** (3D) |
| Topologie | ein Solid **u**, mehrere Solids/Baugruppe **u**, offene Shell **e** (genäht oder „Flächenmodell offen“), reine Netz-STEP **n** (Meldung, nicht messbar) |
| Kurven | Linie, Kreis, Ellipse, Hyperbel, Parabel, B-Spline, Bezier, Offset, beschnitten (step_kurven C01–C11) **u** |
| Maßstab | kleine Details **u**, lange Teile (bis 6 m) **u**, große Koordinaten (Drehprobe bis 5 m Versatz) **u** |
| STEP-Aufbau | Einzelteil **u**, verschachtelte Baugruppe **u**, transformierte Komponenten **u**, Einheiten mm/cm/m/inch **u** |

Kern-Quote (Modus an, 210 Profilmessungen): 183 Abwicklungskern, 27 geprüfter Rückfall (Bleche/Flachstahl 11,
Anbauteile 8, sonst 8) – Rückfall heißt bisherige, ebenso genaue Rechnung, nur langsamer.

## 6. Mathematik der Abwicklung

- **Rundrohr:** Soll ist u = R·θ, v = z (θ rechtsdrehend um A→B ab der 0°-Bezugsrichtung). Ist: `_Abwicklung`
  interpoliert θ → u über das Vieleck der Außenkontur (Bögen in 0,5-mm-Schritten). Der Umfang des Vielecks ist bei
  Ø40 um 0,003 mm zu kurz; Lagen weichen um bis zu 0,01 mm ab. Die Naht (0°) wird mit 0,005 mm Fangweite auf u = 0
  gelegt; das reicht nicht immer: I10 (Bohrung Ø25 auf 0°) steht bei u = 125,66 statt 0 (gleiche Stelle, aber in der
  Abwicklung am rechten statt am linken Rand). → **G-A**.
- **Rechteck-/Quadratrohr, Ovale, Sonderprofile:** u = Bogenlänge des tatsächlichen Außenumrisses (Geraden exakt,
  Radien in 0,5-mm-Schritten); kein Radiusmodell. Der Mantel im Programm (`rohrlaser/abwicklung.py`) rechnet die
  Eckradien exakt (#600).
- **Nicht abwickelbare Flächen:** werden nicht abgewickelt. Freiform-Mäntel gelten nur als Zylinder/Ebene, wenn sie
  auf 1e-4 mm passen (`analytisch`); sonst bisherige Rechnung oder Dreh-/Frästeil. Gebogene Rohre: eigene Module.
- **Rückabbildung:** Die Konturen sind die Kanten der STEP (nichts wird projiziert oder zurückgerechnet); geprüft wird
  die Summe der Kantenlängen gegen die Konturen (Bilanz 0,01 mm) und neu u = R·θ gegen den gemessenen Winkel.

## 7. Referenzdaten

- **Analytische Sollfälle** (neu, `tests/test_abwicklung_analytisch.py`, in `tests/alle.py`):
  G1 Rundrohr Ø40×2 (Länge, π(R²−r²), Enden 2πR); G2 vier radiale Bohrungen Ø8 (Kanten = Schnitt zweier Zylinder,
  numerisch 25,19674 mm je Bohrung; 2D-Länge 26,640 mm; z exakt; u = R·θ; Abstände R·Δθ); G3 Quadratrohr Gehrung 45°
  (160 / 193,1371 mm); G4 Rechteckrohr Seitenmitte (u = 0 / 100 mm); G5 drei starre Lagen bis 5 m; G6 Ablage/Zähler.
- **Prüfbasis** `tests/daten/abwicklungskern_soll.json` (124 Dateien): 8 Dateien weichen vom heutigen main ab, alle
  durch spätere, gemergte PRs (Abschnitt 8, B3). Erneuert mit diesem PR, jede Änderung begründet.
- **Benchmark** `werkzeuge/step_benchmark.py` (bitgleich, alle Felder) und `werkzeuge/abwicklungskern_vergleich.py`
  (Toleranz 0,01 mm, Prüfbasis). Laufzeiten nur unter gleicher Last vergleichen (beide Stände gleichzeitig).

## 8. Befunde und Maßnahmen

| Nr. | Befund | Wirkung | Maßnahme |
|---|---|---|---|
| B1 | Fläche jeder Fläche im Mittel 2,6-mal gerechnet (29.530 doppelte von 47.471), Volumen 492 doppelt | ≈ 2,8 s je Prüflauf | **gebaut**, bitgleich (Ablage je Shape, IsEqual) |
| B2 | `ende_a_wertung` mit Ende A = Geometrie zweimal je Profil | ≈ 3 % | **gebaut**, bitgleich |
| B3 | Prüfbasis veraltet: A02, A11, B17 (neuer Hinweis „Endkontur unsicher“, #729), OR1, OR2, P02 (Hinweise offenes Rohr), S01 K9 (Rundstahl → Drehteil), I09 (Schneidweg 802,23 → 799,93 mm) | Abnahme meldet 8 Abweichungen | **erneuert**; I09: heutiger Wert = Summe der STEP-Kanten (Bilanz ok), alter Wert war vor der Lochrand-Regel am Eckradius |
| B4 | Benchmark ohne Programm-Einstellungen | falsche Messbasis | **gebaut**: `--wie-programm` |
| B5 | Freiform-/Ovalrohre: Schnittkurve nur als Rohpolygon (OCCT ohne Approximation) | Querschnitt lageabhängig: R02 253,83–255,51 mm² (0,7 %), I02 277,91–280,09 mm² | **gebaut** (G-B, freigegeben 01.12.) |
| B6 | Rundrohr-Umfangsposition über Vieleck, Naht-Fangweite 0,005 mm | ≤ 0,01 mm, I10 u = Umfang statt 0 | **gebaut** (G-A, freigegeben 01.12.) |
| B7 | Radiale Bohrung im Rundrohr zeigt „schräg 0,01°“ | unter der 3D-Grenze 0,5°, ohne Folgen | nur dokumentiert (mit G-A 0,01°) |
| B8 | Drehprobe: reine Netz-STEP (G02) stürzt in `analysiere` ab | im Programm abgefangen (`nur_netz` in `koerper_messen`) | nur dokumentiert |

Prüfbasis nach diesem PR: 15 der 124 Einträge erneuert (8 veraltet durch frühere PRs; I02, R01, R02, R05 durch G-B;
I10 durch G-A; A05 nur Reihenfolge zweier Hinweise; REF15 7e-6 mm im Schneidweg der Variante „aus dem Rohr“), Abnahme
124/124 gleich.

**G-A exakte Rundrohr-Abbildung** (gemessen, 170 Prüf-STEPs): bei Rundrohr-Außenkontur (alle Punkte auf einem Kreis,
1e-6) u = R·θ und Umfang 2πR. Ändert in 5 Dateien nur Umrisspunkte um 0,01 mm und die Naht (I10: u 125,66 → 0,01,
Umriss an die 0°-Seite); Maße, Schneidwege, Konturzahl bleiben gleich.

**G-B genaue Schnittkurven an Freiformflächen** (gemessen): `BRepAlgoAPI_Section.Approximation(True)` nur für Körper
mit Flächen außer Ebene/Zylinder/Kegel/Torus. Drehprobe R02: Spanne 1,68 → 0,0001 mm²; I02: 0,32 → 0,02 mm². Im
Benchmark ändern sich nur die 4 Freiform-Prüfteile, alle zum Sollwert: R02 Querschnitt 253,76 → 253,84 (exakt
π·(21,2² − 19,2²) = 253,84), Wand 1,998…2,001 → 1,999…2,001, Mitte Ende A 0,009 → 0,0; I02 Innenmaß 55,999 → 56,0;
R01/R05 Querschnitt −0,02 mm². Diese 4 Dateien rechnen sogar schneller (1,1–1,6×).

## 9. Bewusst nicht gebaut

- **Weniger Schnitte** (Schnitte der Merkmalskarte in `vorgegeben` wiederverwenden ≈ 5 %, `_hohl_regel` mit
  Frühabbruch ≈ 8 %, Rückfälle auf den Kern ≈ 10 %): ändert Ergebnisse in den letzten Stellen (andere
  Koordinatensysteme der Schnittkurven) – Regel „nur bitgleich“ (Patrick 21.11.2026). Nicht erneut vorschlagen ohne
  Anlass.
- **Parallelisierung innerhalb einer Messung**: OCCT rechnet Schnitte und Booleans schon parallel
  (`SetRunParallel`), Dateien und Körper laufen in eigenen Prozessen (`step_messen`). Python-Threads würden den
  GIL teilen und gemeinsame OCCT-Objekte berühren – kein Nutzen ohne Risiko.
- **Ergebnis-Zwischenspeicher je Datei**: gibt es (Lese-Cache `step_lesecache`, Angebots-Cache), Schlüssel enthält die
  wirksamen Einstellungen samt Abwicklungskern-Modus.
- **Kerf/Maschinenkorrektur** im Kern: liegt getrennt in Programm und NC (Schnittspalt nur in Nesting/Export), der Kern
  liefert nominale Geometrie.

## 10. Messung vorher / nachher

`step_benchmark.py lauf … --wie-programm --wdh 3 --prozesse 1`, beide Stände gleichzeitig (gleiche Last), Median
je Datei, 170 Prüf-STEPs, je Datei ein eigener Messprozess wie STEP-Import.exe:

| | main 0.9.604 | dieser PR | Faktor |
|---|---:|---:|---:|
| Summe Dauer | 324,1 s | 301,2 s | 1,08 |
| davon Programmstart (≈ 1,2 s je Prozess, fest) | ≈ 204 s | ≈ 204 s | – |
| Messen ohne Programmstart | ≈ 120 s | ≈ 97 s | ≈ 1,24 |
| größter Arbeitsspeicher | 303,6 MB | 299,8 MB | – |
| Messwerte | | **170 von 170 bitgleich** | |

Größte Gewinne: I05 Baugruppe 48 Teile 13,21 → 11,78 s, RP06 5,66 → 4,56 s, RP04 7,53 → 6,86 s, S04 3,72 → 3,05 s,
RP05 5,92 → 5,32 s, R08 3,71 → 3,29 s. Jede der drei Wiederholungen lieferte dieselben Messwerte (reproduzierbar).

## 11. Fehlerbudget

| Quelle | Größe | Bemerkung |
|---|---|---|
| STEP-Datei | Genauigkeit des CAD-Exports (meist 1e-6 mm), Heilen ≤ 1 mm nur bei kaputten Kanten | Kantenkatalog meldet |
| Schnittkurve analytisch (Ebene ∩ Zylinder/Ebene) | exakt (Kreis/Gerade) | |
| Schnittkurve Freiform | bisher bis ≈ 5 µm (0,7 % Fläche), mit G-B < 0,1 µm | B5 |
| Konturkette | 1e-4 … 1e-3 mm | |
| Abwicklung Rundrohr | ≤ 0,01 mm (mit G-A exakt) | B6 |
| Abwicklung Kasten/Sonder | Radien ≤ 0,002 mm Sehnenfehler | |
| Umriss ausdünnen | ≤ 0,05 mm (Anzeige/DXF-Umriss, nicht Schneidweg) | |
| Ausgabe | Rundung 0,01 mm / 0,1° | nur beim Schreiben |
| Schneidweg | exakt aus Kanten, Bilanz ≤ 0,01 mm | |

Die Stufen addieren sich nicht: die Schnittlängen kommen direkt aus den STEP-Kanten, Abwicklung und Umriss dienen nur
Lage und Darstellung.

## 12. Rückweg

Alles in einem PR. Bitgleiche Teile: rückgängig per Revert ohne Datenfolgen (Ablage/Zähler sind nur im Speicher).
G-A/G-B in einem eigenen Commit mit Schalter im Modul (`KREIS_EXAKT` bzw. `SCHNITT_FREIFORM_GENAU` auf False = Stand
0.9.606); dann auch die Prüfbasis-Einträge I02, I10, R01, R02, R05 zurücksetzen.
