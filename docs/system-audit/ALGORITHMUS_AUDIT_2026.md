# Algorithmus-Audit 2026 (Paket 0 „Algorithmus- und Berechnungskern 2.0“)

Auftrag: Patrick, 11.12.2026, „Rohrlaser-Kalkulation – Algorithmus- und Berechnungskern 2.0“, ausdrücklich **nur Paket 0**:
vollständiges Audit, **keine Änderung der Rechenlogik**, danach Freigabe der Pakete 1–6 durch Patrick.

Grundregeln für das ganze Vorhaben (Patrick): keine neue Funktion auf Kosten der Berechnungsgenauigkeit, keine
Performanceoptimierung ohne Messung, keine Geometrieübernahme ohne Prüfung; lokale Berechnung, keine Kommunikation nach
außen, keine Cloud oder externe KI. Dazu die bestehenden Projektregeln: Optimierungen nur bitgleich, sonst
Ergebnisänderung mit Vorher/Nachher zur Freigabe; Konturen immer 100 % wie die STEP; Kunden-STEPs nie einchecken.

> **Stand 12.12.2026 – umgesetzt.** Dieser Bericht beschreibt den Stand `e118a424` (0.9.691) vor der Umsetzung.
> Patrick hat P1–P6 und E-1..E-5 am 11.12. nach Empfehlung freigegeben; alle Befunde sind inzwischen behoben und
> gemergt: AA-01/AA-02 mit P3a/b (PR 875, 0.9.694), AA-16/AA-03/AA-05 mit P3c (PR 876, 0.9.695), P1a (PR 879, 0.9.696),
> AA-04 mit P5 (PR 882, 0.9.697), AA-10 mit P1b (PR 894, 0.9.707), P2a (PR 895), P2b (PR 896, 0.9.709),
> AA-06 mit P6 (PR 897, 0.9.710) und P4 (PR 898, 0.9.711). Die Fehlerbeschreibungen und die Reihenfolge in
> Abschnitt 13 sind deshalb historisch und **kein offener Auftrag** mehr. Offen ist nur E-2, die Heilungsgrenze, die
> mit Patricks Lauf `werkzeuge/pruefsammlung.py heilung` an Kunden-STEPs gemessen wird.

## 1. Kurzfassung

- **Untersucht:** `main` = `e118a424` (0.9.691, Schema 113), Zweig `claude/project-thread-8uvr42`. Rund 50.000 Zeilen
  Rechenkern: STEP-Messung (30 Module, 21.400 Zeilen) und 24 Rechenmodule des Programms ohne Oberfläche (28.900 Zeilen,
  Liste Abschnitt 4), alle 184 Prüf-STEPs unter `tests/`, die vorhandenen Audits seit 20.11.
- **Gesamturteil:** Der Kern ist in großen Teilen messbar korrekt. Gehrungen am Kastenrohr, Rohr-Rohr-Durchdringungen
  und die Stangenoptimierung halten jeder unabhängigen Gegenprobe stand (Abschnitt 7). Die Messung ist bei gleicher
  Eingabe reproduzierbar und unabhängig von der Lage im Raum (Abschnitt 7.2/7.3).
- **Zwei Rechenfehler nachgewiesen** (beide nicht durch Tests gedeckt, beide ändern Kalkulationswerte, daher nur mit
  Patricks Freigabe zu beheben):
  - **AA-01** Länge elliptischer Kanten wird in der STEP-Messung zu lang gemessen (OpenCascade-Standardgenauigkeit
    der Kurvenlänge). Steile Gehrung am Rundrohr E08 (RR 60,3, 80°): Ende A **730,27 statt 722,37 mm (+7,9 mm,
    +1,1 %)**, bei 45° +0,03 mm, bei 60° +0,27 mm. Der Status sagt trotzdem „Schneidweg geprüft“.
  - **AA-02** Endkonturen (V-, U-Kerbe, Stufen, Freiform …) am **Quadrat-/Rechteckrohr mit Eckradius** sind im
    Schneidweg-Rechner zu kurz: QR 40×3 (r 6) mit V-Kerbe 20×15 **179,74 statt 181,76 mm (−1,1 %)**, U-Kerbe −1,3 %.
- **Weitere Befunde:** Abfall-Trennschnitte am Ende werden aus dem Anzeige-Netz gerechnet und fallen bei einem Fehler
  still auf 0 (AA-03); drei verschiedene Grenzwerte für dieselbe Loch-/Stegregel (AA-04); Zeitbudgets statt
  Rechenschrittgrenzen an drei Stellen der Messung (AA-06); Polygonrohre, konische Rohre und offene Profile mit
  Bohrungen sind weiter Grenzen (sauber gekennzeichnet, nicht still falsch).
- **Performance:** Kein Algorithmus ist nach Messung ein dringender Engpass. Die STEP-Messung braucht im Median
  1,8 s je Prüfdatei (184 Dateien), davon rund 1,2 s Prozessstart; die Stangenoptimierung braucht bei
  500 Positionen höchstens 6,8 s (kalt), die Kalkulation 0,8 s. Größter Hebel bleibt das Einlesen großer Freiform-Baugruppen in OpenCascade.
- **Empfehlung:** Reihenfolge **P3 (Abwicklung/Schneidweg-Bilanz, inkl. AA-01/AA-02) → P1 (Geometriequalität,
  Prüfkorpus) → P2 (Verschneidung/Endkontur) → P5 → P6 → P4**, jeweils kleine PRs, je Ergebnisänderung Vorher/Nachher
  zur Freigabe (Abschnitt 13).

## 2. Untersuchungsbasis und Methode

| Punkt | Stand |
|---|---|
| Commit | `e118a424ec007c2038566afaad48d1631281c2e3` (main, 0.9.691, Merge #871), derselbe Stand wie die Voranalyse; es kam seit der Voranalyse kein Commit hinzu |
| Zweig | `claude/project-thread-8uvr42` (nur dieser Bericht und die Probeskripte, kein Programmcode) |
| Umgebung | Linux-Container, 4 Kerne, Python 3.13, OpenCascade 8.0.1 (`cadquery-ocp==8.0.1.1.0`), PySide6 6.12, PostgreSQL 16 für Tests |
| Prüfkorpus | 184 Prüf-STEPs unter `tests/` (alle aus OpenCascade erzeugt, keine Kundendateien), dazu 7 neue Probeteile nur im Container (Abschnitt 7.5) |
| Werkzeuge | `werkzeuge/step_benchmark.py --wie-programm`, `werkzeuge/drehprobe.py`, `werkzeuge/nesting_benchmark.py`, `werkzeuge/rechen_benchmark.py`, `tests/test_abnahme.py`, `tests/test_step_referenz.py`, Auswahl `tests/alle.py --nur …` |
| Neue Gegenproben | `docs/system-audit/proben_2026-12-11/` (nur lesen und messen, ändern nichts am Programm) |

Gelesen wurden die Module und Aufrufketten in Abschnitt 4 sowie die Berichte `3D_ABWICKLUNG_ANALYSE_2011`,
`ABWICKLUNGSKERN_2411`, `ABWICKLUNGSKERN_TEMPO_0112`, `ENDKONTUR_2511`, `STEP_KONTURABDECKUNG_3011`, `NESTING_2311`,
`NESTING_ARBEITSPLATZ_2411`, `RECHENKERN_2_2411`, `RECHENKERNE_2111`, `CAD_IMPORTKERN_2411`, `CAD_KERN_3_2411`,
`STEP_ENDEN_2911`, `STEP_ENGINE_2_2411`, `KONTUREN_ALLE_2511`, `KONTUR_ERKENNUNG_2511` und
`docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-008_*`.

## 3. Ist-Architektur

### 3.1 Zwei Rechenwelten

Das Programm rechnet Rohrgeometrie auf **zwei getrennten Wegen**, die über Brücken verbunden sind:

```
A) STEP-Welt (B-Rep, OpenCascade, eigener Prozess STEP-Import.exe)
   step_messen.py ─ Prozesse, Zeitlimit, Ergebnis-Cache (SHA-256 Datei + Programmversion + Einstellungen)
     └ step_geometrie.lies_step_info / datei_lesen (Einheit, Heilen ≤ 1 mm, Nähen 0,01) ─ step_lesecache (BinTools)
     └ analysiere_datei → koerper_messen → _analysiere_profil → _profil_messen
          ├ step_abwicklungskern (Achse aus Flächen, Merkmalskarte, 3 Schnitte, Gegenproben)  [Modus „an“]
          ├ Rückfall _lage/_regelquerschnitt/Suchschnitte                                     [Modus „aus“]
          └ _profil_messen_kern: Querschnitt, Wand, _Abwicklung u(x,y), Merkmale = Kanten zur Außenhaut,
             Schneidweg = Σ Kantenlänge (_kantenlaenge, GCPnts), Bilanz 0,01 mm, Enden (_endform, ende_a_wertung)
     └ Sonderwege: step_offenes_rohr, step_biegerohr, step_kerbbiegen, step_knickrahmen, step_drehfraes, Bleche
     └ step_kantenkatalog (100 % Kantenabdeckung), step_qualitaet (Prüfstatus), Erreichbarkeit/Nähte (Baugruppe)
   → STEP-JSON (Messwerte) ──────────────────────────────────────────────────────────────┐
                                                                                         │ Brücke step.py
B) Parameter-Welt (Programm, reines Python, keine B-Rep)                                 ▼ (umfang_skizze, endkontur.erkennen,
   schneidweg.rechnen ─ Enden: ende() → schraeg/ellipse/zerlegung, sattel, durchdringung.ende_gegen,   aus_position)
                        endkontur.schnittlaenge; Konturen: _kontur (Formeln Bohrung, Langloch, Rechteck …)
   endkontur.py   d(s)-Modell aller Endkonturen + Verschachtelungsabstände
   durchdringung.py  Rohr-Rohr-Schnittkurve (Polygon 720 Punkte), Durchbruch
   skizze.py      Querschnitt (scharfkantiger Mantel), Abwicklung, Lage der Konturen
   abwicklung.py  Mantel s↔t mit Eckradien, Bemaßung, DXF
   rohr3d.py      3D-Netz aus den Eingaben (Anzeige, Editor, Nesting-Bild)
   schneidfolge.py  Schneidfolge, Abfall zerschneiden (Trennschnitte, Mikrostege)
   optimierung.py / nesting.py / nesting_abwicklung.py  Stangenoptimierung, Verschachtelung, Prüfung
   rechnen.py     Schneidzeit, Laserzeit, Kalkulation (liest nur Positionsfelder)
   fertigbarkeit.py (STEP-Import), dfm.py (Positionen), step_gegenprobe.py (STEP ↔ Editor, Grenze 0,1 mm)
```

Konsequenz: Für **dasselbe Teil** kann die Schnittlänge aus zwei unabhängigen Rechnungen kommen – aus den Kanten der
STEP (Welt A) oder aus Formeln (Welt B, Teile ohne STEP, nach Änderung im Editor, Generatoren wie Rahmen/Rohrzug).
Das ist gewollt (Teile ohne STEP), aber die beiden Wege werden heute **nicht gegeneinander geprüft**: Die
`step_gegenprobe` vergleicht nur die Lage der Linien (0,1 mm), nicht die Schnittlängen. Die zwei Rechenfehler dieses
Audits (AA-01 in Welt A, AA-02 in Welt B) wären mit einer solchen Längenbilanz aufgefallen.

### 3.2 Ebenen nach Auftrag (4.2) – Zuordnung

| Ebene | Inhalt | Module | Befund |
|---|---|---|---|
| 1 Originalgeometrie | B-Rep, Topologie, Einheiten, Toleranzen | `step_geometrie` (Lesen, Heilen, Nähen), `step_heilung`, `step_lesecache`, `step_kantenkatalog` | sauber getrennt; Heilung ≤ 1 mm (Entscheidung offen) |
| 2 Fertigungsgeometrie | Achse, Querschnitt, Wand, Enden, Konturen | `step_abwicklungskern`, `_profil_messen_kern`, Sonderwege; Welt B: `schneidweg`, `endkontur`, `durchdringung`, `skizze.Querschnitt` | zwei Welten (3.1) |
| 3 Abgeleitete Daten | Abwicklung, Schneidweg, Nesting, Kosten | `abwicklung`, `schneidweg`, `schneidfolge`, `optimierung`, `nesting*`, `rechnen` | eine Stelle liest Ebene 4 (AA-03) |
| 4 Darstellung | Netz, Skizze, DXF, Viewer | `rohr3d`, `step_vorschau3d`, `step_viewer`, `skizze_widget`, `dxf*` | Umriss-Ausdünnung 0,05 mm nur Anzeige (dokumentiert) |

## 4. Algorithmus-Inventar

Zeilen = Länge des Moduls; Tests = Testdateien, die das Modul nennen. Genauigkeitsklassen nach Auftrag 11.5:
**E** analytisch exakt, **N** numerisch mit Toleranz, **K** aus STEP-Kanten, **A** angenähert (Anzeige), **U** unsicher.

| Bereich | Modul / Funktion | Verfahren | Klasse | Zeilen | Tests | Status / Befund |
|---|---|---|---|---:|---:|---|
| Lesen/Heilen | `step_geometrie.lies_step_info`, `_naehen`, `step_heilung` | OCCT STEPCAFControl, ShapeFix (MaxTol 1 mm), Nähen 0,01 mm | N | 7.831 (ganzes Modul) | 82 | Heilungsgrenze offen (AA-14) |
| Lese-Cache | `step_lesecache` | BinTools, Schlüssel SHA-256 + LESER_STAND + OCCT | – | 172 | – | bitgleich, Empfindlichkeit dokumentiert (AA-07) |
| Achse/Lage | `step_abwicklungskern.lage`, Rückfall `_lage`, `_achse_grob` | Achse aus analytischen Flächen, Merkmalskarte, 3 Schnitte | E/N | 642 | 3 | Drehprobe Abschnitt 7.3 |
| Querschnitt/Wand | `_profil_messen_kern`, `_wand_messungen`, `_regelquerschnitt` | OCCT Section, Freiform mit Approximation (G-B) | N | – | – | Oval/Freiform seit 01.12. lagestabil |
| Profilerkennung | `step_geometrie` Klassifizierung, `normprofile`, `rp_profile`, `ovalprofile`, `step_schenkel` | Formregeln, Bibliothek, Konfidenz | U→sicher | 289/615/107/240 | – | Polygonrohr nur „Sonderprofil“ (AA-08) |
| Abwicklung (Messung) | `_Abwicklung` (u(x,y), Naht in größter Lücke), `_umriss_uv` | exakte Bogenlänge, Rundrohr u = R·θ (G-A) | E | – | 5 | ok |
| Schneidweg (Messung) | `_kantenlaenge`, `_schneidweg_bilanz` | Σ Länge der STEP-Kanten (GCPnts), Bilanz 0,01 mm | K | – | – | **AA-01** Ellipsen zu lang |
| Kantenabdeckung | `step_kantenkatalog` | jede Kante → Rolle, 2D/3D-Abweichung | K | 506 | 4 | Zeitbudget 2 s (AA-06) |
| Enden (Messung) | `_endform`, `ende_pruefen`, `ende_a_wertung` | Flächenart, Topologie | E/K | – | 4 | 0 unsichere von 412 (#729) |
| Offene/aufgeschnittene Rohre | `step_offenes_rohr` | Booleans, `_anbau_trennen` (25 Schnitte) | N | 1.218 | 4 | Konturen ohne Umfangslage (AA-10) |
| Biegerohr/Kerbbiegen/Knickrahmen | `step_biegerohr`, `step_kerbbiegen`, `step_knickrahmen` | Bogenzerlegung, gestreckte Länge | N | 521/410/649 | 1/1/1 | dünn getestet (AA-15) |
| Dreh-/Frästeil, Normteil | `step_drehfraes`, `step_aufteilen`, Normteilkatalog | Regeln, Hüllmaße | – | 938/393 | 6/2 | nicht Gegenstand |
| Gehrung/Schräg (Parameter) | `schneidweg.ende/schraeg/ellipse/zerlegung` | Ramanujan II, Kanten × √(1+t²), Ecken als Ellipse | E | 1.431 | 292 | **exakt** (7.1) |
| Sattel/Gegenrohr | `schneidweg.sattel`, `durchdringung.kurve/ende/durchbruch` | Integration 720 Schritte | N (≤ 0,002 mm) | 340 | 5 | **genau** (7.1) |
| Endkonturen | `endkontur.umriss/schnittlaenge/pruefen`, Verschachtelung `kleinster_abstand`, `echter_abstand` | d(s)-Verlauf auf scharfkantigem Mantel, Verhältnis auf gerade Länge | N/A | 1.213 | 3 | **AA-02** Kastenrohr mit Radius zu kurz |
| 3D-Ende aus Messung | `schneidweg.ende_3d` | Höhen über Kontur, Verhältnis Raum/eben auf gerade Länge | N/A | – | – | gleiches Verhältnisprinzip wie AA-02 (Verdacht, nicht gemessen) |
| Skizze/Abwicklung (Programm) | `skizze.Querschnitt`, `abwicklung.linien/bemassung/dxf_elemente`, `step.umfang_skizze` | scharfkantiger Mantel + Abbildung auf gerundeten | E | 1.030/407 | 46/17 | Umfang-Definitionen (AA-05) |
| 3D-Netz | `rohr3d.netz` | Netz aus Eingaben | A | 1.111 | 64 | wird in AA-03 zum Rechnen benutzt |
| Schneidfolge/Abfall | `schneidfolge.zuege/ende_abfall/abfall` | Züge aus Netz, Trennschnitte, Mikrostege | A | 1.145 | 3 | **AA-03** |
| Stangenoptimierung | `optimierung.optimiere` (First/Best Fit, Muster+Simplex, exakt B&B, Schranken) | deterministische Grenzen (Knoten/Runden) | E (bewiesen) | 2.213 | 28 | **optimal** in 400/400 Zufallsfällen (7.4) |
| Nesting | `nesting.py` (Strategien, Lieferlängen, Reste), `nesting_abwicklung`, `nesting_vergleich`, `nesting_machbarkeit` | unabhängige Prüfung `nesting.pruefe` | E | 1.105/450/589/102 | 12 | Benchmark unverändert (7.4) |
| Kalkulation | `rechnen.schneidzeit`, `_schneidzeit_teile`, Laserzeit, Staffeln | Felder der Position, Merker je Eingabe | E | 6.495 | 284 | Regression bitgleich (7.4) |
| Fertigbarkeit | `fertigbarkeit.py` (Import), `dfm.py` (Positionen), 247-Regeln | Regeln mit Grenzwerten | – | 547/854 | 4/14 | **AA-04** Doppelregeln |
| Gegenprobe STEP↔Editor | `step_gegenprobe` | Linienabstand ≤ 0,1 mm beidseitig | K/A | 373 | 10 | prüft keine Längen (3.1) |
| Baugruppe | `step_geometrie` Nähte/Verbund/Erreichbarkeit, `baugruppe.py`, `steckverbindung.py` | Kontakte, Strahlen 48 Richtungen | N | 1.601/770 | 71/7 | Zeitbudget 20/60 s (AA-06) |

## 5. Doppelimplementierungen und abweichende Definitionen

| Nr. | Größe | Stellen | Unterschied | Wirkung |
|---|---|---|---|---|
| D1 | Schnittlänge eines Endes | Welt A: Σ STEP-Kanten (`_kantenlaenge`); Welt B: `schneidweg.ende` (Formeln), `endkontur.schnittlaenge`, `durchdringung` | gewollt zwei Wege, aber ohne Längenbilanz zwischen beiden; jede Welt hat einen eigenen Fehler (AA-01, AA-02) | Kalkulation hängt davon ab, ob ein Teil aus der STEP oder aus dem Editor kommt |
| D2 | Kurve auf dem Kastenmantel | `endkontur` und `ende_3d` rechnen auf dem **scharfkantigen** Mantel und strecken mit gerade/Umfang; `step.umfang_skizze` und `abwicklung` kennen die exakte Abbildung auf den **gerundeten** Mantel | zwei Abbildungen derselben Fläche | AA-02 |
| D3 | Außenumfang Quadrat-/Rechteckrohr | `optimierung.umfang` (Radius der Stammdaten, sonst Normradius 2·t…3·t), `step_viewer.umfang` (nur gemessener Radius, sonst scharfkantig 2·(a+b)), `skizze.Querschnitt.umfang` (immer scharfkantig, gewollt) | QR 40×3 ohne Messradius: 160,00 gegen 154,85 mm (3,3 %) | nur 2D-Abwicklung im Viewer (Anzeige) |
| D4 | Mindestloch / Mindeststeg | `fertigbarkeit` (fb_loch_faktor 0,7·Wand, fb_steg_faktor 0,7·Wand), `dfm` („Bohrung zu klein“ 1,0·Wand, „Steg zu schmal“ 1,5·Wand), Schneidweg-Rechner/Bohrbild (Bohrung < 0,7·Wand → Bohren) | drei Grenzwerte für dieselbe Größe | ein Teil kann im Import „fertigbar“ und in der Prüfliste „Warnung“ sein (AA-04) |
| D5 | Schneidweg „gemessen“ vs. LST | `step_lst` (TRUMPF-Programm), Messung | getrennt ausgewiesen (Laser-an-Zeit) | ok, kein Befund |
| D6 | Gewicht | `rechnen.kg_je_m`, `vorkalk.gewicht`, `bg_mengen.gewicht`, `vollmaterial.gewicht`, `step.blech_gewicht` | verschiedene Zwecke (Profil je m, Baugruppe, Vollmaterial, Blech) | nicht verglichen; Prüfung in Paket 6 empfohlen |

Keine zweite Schneidweg-Berechnung im Nesting oder in der Kalkulation gefunden: `rechnen` liest nur die Felder der
Position, das Nesting nur Längen, Enden und Verläufe.

## 6. Abgleich mit den bestehenden Berichten

**Geschlossen (nicht erneut als offen führen):** B1/B2 Fläche/Volumen und Endwertung doppelt (#760); G-A Rundrohr
u = R·θ; G-B Freiform-Schnittkurven mit Approximation (R02 Spanne 1,68 → 0,0001 mm²); Prüfbasis aktualisiert (124/124);
Benchmark `--wie-programm`; reine Netz-STEP stürzt nicht mehr ab (`nur_netz`); Kantenabdeckung 100 % (12.745 Kanten);
0 unsichere Enden von 412; Wandnormale Rundrohr exakt radial (Abwicklungskern); Fertigbarkeit offener Profile nicht
mehr still „fertigbar“ (Befund „nicht prüfbar“, K5); Stangenoptimierung je Lieferlänge optimal.

**Weiter offen (bestätigt am aktuellen Stand):**

| Punkt aus Bericht | Stand 11.12. | Hier |
|---|---|---|
| Heilungsgrenze 1 mm (STEP_KONTURABDECKUNG_3011) | unverändert 1 mm, Entscheidung Patrick | AA-14 |
| Offene Profile mit Bohrungen ohne Umriss je Kontur (9 von 213) | Konturen der U-/L-/T-Profile haben weiter `u = None`, `seite = None` (z. B. REF15) | AA-10 |
| Polygonale Querschnitte nicht belegt | kein Prüfteil im Korpus; Probe: Maße und Schneidweg exakt, Profil „unsicher“ | AA-08 |
| Weniger Schnitte (≈ 5–10 %), bewusst nicht gebaut (nicht bitgleich) | unverändert | nicht erneut vorschlagen |
| Anbauteile/lange Fenster im Kern (N4) | Rückfall auf bisherige Rechnung | Paket 1 nur bei Anlass |
| Variante „aus dem Rohr“ in 2D (Plan Stufe 3) | nicht gebaut | Paket 6 nur nach Messung |
| Echte CAD-Exporte mit Validierungseigenschaften (CAD_IMPORTKERN 11.1) | fehlen weiter | AA-15 |
| Mehr als 40 Teile je Stangenfolge nur 4 Grundvarianten (STEP_ENDEN_2911) | unverändert | Paket 4 |
| Geometriegleiche Körper ohne gemeinsame TShape | bleibt einzeln gemessen (21.11. abgelehnt) | nicht erneut vorschlagen |

## 7. Messungen und Gegenproben

### 7.1 Schnittlängen der Parameter-Welt gegen OpenCascade

Probe `proben_2026-12-11/probe_schnitt.py`: Außenkörper mit OCCT gebaut (Zylinder bzw. Quader mit Eckradius nach
`schneidweg.radius`), Schnittkurve mit `BRepAlgoAPI_Section`, Länge mit `GCPnts_AbscissaPoint` **Toleranz 1e-9**
(siehe AA-01: ohne Toleranz ist OCCT selbst ungenau).

| Fall | Programm mm | OCCT mm | Abweichung |
|---|---:|---:|---:|
| Gehrung QR 40×40 r 6, 15/30/45/60° | 152,34 / 161,33 / 181,04 / 226,13 | gleich | 0,0000 |
| Gehrung RE 60×40 r 6, 15/30/45/60° | 193,75 / 207,52 / 237,61 / 306,13 | gleich | 0,0000 |
| Gehrung RR 42,4, 15…60° (Ramanujan) | 135,56 … 205,40 | gleich (Integral 200.000 Schritte) | < 1e-6 |
| Durchdringung RR 33,7 auf RR 48,3, 90°/60°/60° e 5/45° e 3 | 110,118 / 118,749 / 122,598 / 135,123 | 110,118 / 118,750 / 122,599 / 135,123 | ≤ 0,0004 |
| Durchdringung QR 40 r 6 auf RR 60,3, 90°/60° | 155,881 / 168,888 | 155,882 / 168,891 | ≤ 0,0024 (0,0014 %) |
| Durchdringung RR 33,7 auf QR 60 r 6, 60° e 5 | 114,208 | 114,209 | 0,0017 |
| Durchdringung RE 40×30 r 4 auf QR 60 r 6, 75° | 135,128 | 135,130 | 0,0023 |
| **Endkontur V-Kerbe 20×15 auf QR 40 r 6** | **179,74** | **181,76** | **−2,01 (−1,1 %)** |
| **Endkontur U-Kerbe 20×15 auf QR 40 r 6** | **189,76** | **192,21** | **−2,45 (−1,3 %)** |
| Endkontur V-Kerbe 20×15 auf RR 42,4 | 164,60 | 164,58 | +0,03 (Polygon) |

### 7.2 STEP-Messung: Laufzeit und Reproduzierbarkeit

`step_benchmark.py lauf … tests --wie-programm` (Programmvorgaben: Abwicklungskern an, Enden aus Geometrie), 184 Dateien:

| Lauf | Dateien | Summe s | Median je Datei s | P95 s | Max s | RAM-Spitze | Fehler |
|---|---:|---:|---:|---:|---:|---:|---:|
| a: Messprozesse automatisch (wie Programm), parallel zu anderen Proben | 184 | 390,0 | 1,77 | 3,68 | 8,4 (RP03 Gehrung 45° RP-Profil) | 299 MB | 0 (2 „kein Kopf“ = absichtlich kaputte Dateien) |
| b: ein Messprozess | 184 | 385,0 | 1,74 | 3,56 | 14,7 (I05 Baugruppe 48 Teile) | 291 MB | 0 |

- **Reproduzierbarkeit:** `vergleich a b` (Toleranz 0): **184 gleich, 0 anders, 0 fehlen** – gleiche Messwerte bei
  anderer Prozesszahl und anderer Rechnerlast.
- **Zeitanteile:** rund 1,2 s je Datei sind Prozessstart (fest). Der größte Einzelposten bleibt „Körper messen“; die
  Aufteilung (Schnitte ≈ ⅓, Booleans ≈ 10 %, Abwicklung < 5 %) aus `ABWICKLUNGSKERN_TEMPO_0112` gilt unverändert,
  seither wurde am Messkern nichts geändert.
- Parallele Körpermessung wirkt: I05 (48 Körper) 8,3 s gegen 14,7 s mit einem Prozess.
- Gegen die Programm-Baseline vom 08.12. (`messung_2026-12-08`, 28 Referenz-/Kontur-STEPs, Summe 43,2 s): dieselben
  28 Dateien brauchen hier 54,4–55,2 s. Die Messwerte vom 08.12. sind dort nur als Kennzahlen gespeichert, ein
  bitgenauer Vergleich ist nicht möglich. Seit dem 08.12. änderte sich die Messung nur bei Knickrahmen und Vollkörper-
  Rohren (#861, #871, 0.9.683–0.9.691); die Zeitdifferenz ist ohne Wiederholung auf derselben Maschine **nicht als
  Verlangsamung belegt** (anderer Container, Proben liefen parallel). Paket 6 beginnt deshalb mit einer neuen
  Baseline: beide Stände gleichzeitig auf derselben Maschine, `--wdh 3`.

### 7.3 Drehprobe (Lageunabhängigkeit)

`drehprobe.py tests --lagen 3 --modus an`: jeder Einzelkörper starr gedreht und bis 5 m verschoben, neu gemessen
(Profil, Maße, Querschnitt, Länge, Schneidweg, Enden, Konturen auf 0,01 mm):

- **165 Teile, 495 Lagen: 494 gleich, 1 abweichend** (01.12.: 336 von 342 auf 114 Teilen).
- Einzige Abweichung: I02 Ellipsenrohr EO 60×30×2, Querschnittsfläche 278,126 gegen 278,102 mm² (0,009 %); Maße,
  Schneidweg und Konturen gleich. Rest der Freiform-Näherung, unter jeder Fertigungsrelevanz.
- I05_defekt/I06_leer sind absichtlich kaputte Dateien (nicht messbar, wie erwartet).
- Zusätzlich 7.5: Verschiebung bis 1 km ohne jede Änderung der Messwerte.
- Einheiten (Zoll, Meter) prüft `test_step_referenz` (I01/I02, grün); Spiegelung prüft niemand (Auftrag 11.3) → Paket 1.

### 7.4 Stangenoptimierung, Nesting, Kalkulation

- **Zufallsprobe** `proben_2026-12-11/fuzz_opt.py`: 400 zufällige Gruppen (1–8 Positionen, 1–40 Stück, 30–5.700 mm,
  Greiferrest 80/150/250, Schnittverlust 0,2/0,5/2, Abstand 0/1/5): **400 von 400 nachweislich minimal**
  (Stangenzahl = Schranke), 0 Prüffehler, eigene Gegenprobe (Summe Teillängen ≤ nutzbare Länge) 0 Fehler, längste
  Rechnung 0,02 s.
- **Nesting-Benchmark** gegen `messung_2026-12-08/nesting.json`: alle 10 Fälle **gleiche Stangenzahl und gleiche
  Einkaufsmenge** (10 bis 500 Teile, 6 m und 6/12 m, Baugruppe 6 Abmessungen: 145 Stangen / 1.728 m); Zeiten
  0,00–2,80 s, Faktor 0,8–1,2 (Streuung, anderer Container).
- **Rechen-Benchmark** gegen `messung_2026-12-08/rechen.json` (S/M/L/XL bis 500 Positionen, 5.224 Teile):
  Optimieren, Kalkulation, Stangenwerte und Maschinenvergleich **bitgleich**. Staffeln melden „nicht gleich“; Ursache
  geprüft (`staffeln.rechnen_alle` für S mit Stand #856 und heute als JSON verglichen): **alle Zahlen gleich**, nur
  die Prüfsumme `kennung_stufe` je Stufe ist anders (Prüfsumme über die Eingaben, kein Rechenwert). Zeiten:
  Optimieren XL kalt 6,8 s (08.12.: 5,4 s), ein Prozess 10,8 s (9,5 s), Kalkulation XL kalt 0,77 s (0,66 s) – je
  2 Läufe in einem anderen Container; eine Verlangsamung ist damit **nicht belegt**, aber Paket 6 misst beide Stände
  gleichzeitig.

### 7.5 Neue Probeteile (nur im Container, nicht eingecheckt)

`proben_2026-12-11/neu_teile.py` erzeugt sie reproduzierbar.

| Teil | Ergebnis | Bewertung |
|---|---|---|
| Sechskantrohr SW 40×2, L 1000, Bohrung Ø 10 über eine Kante | „Sonderprofil“, Profil **unsicher**, Schneidweg Ende 138,56 mm = 6 × 23,094 (exakt), Wand 2,0, Bohrung 33,89 mm (läuft über die Kante) | Geometrie richtig, Profilidentität fehlt (AA-08) |
| Achtkantrohr SW 60×3, Bohrung Ø 10 | Ende 198,82 mm = 8 × 24,853 (exakt), Bohrung 31,42 = π·10 | wie oben |
| Kegelrohr Ø 60→40 × 2 (wie T13) | „Erkennung unsicher … keine Maße übernommen“ | Grenze, sauber gemeldet (AA-09) |
| RR 42,4×2 am Ursprung und 10 m / 100 m / 1 km verschoben | alle Messwerte gleich (Länge, Schneidweg 332,87, Wand, Bohrungen) | große Koordinaten ok |

### 7.6 Referenz- und Regressionstests

Alle Läufe am unveränderten Stand `e118a424`, als Benutzer `nobody` mit eingebettetem PostgreSQL (`werkzeuge/mit_pg.py`):

| Lauf | Ergebnis |
|---|---|
| `tests/test_abnahme.py` (8 Abnahmeangebote, unabhängige Nachrechnung) | **bestanden**: 102 Stangen statt 108 bei manueller Einteilung, keine Überlast, Bilanzen stimmen |
| `tests/test_step_referenz.py` (Referenz-STEPs, Soll aus Formeln) | **58/58 Fälle, 567/567 Merkmale ok** (darunter Einheit Zoll/Meter, gedrehtes Teil, Freiform) |
| `tests/alle.py --nur …` 34 Rechenkern-Tests: Abwicklung (4), STEP-Enden/Kurven/Kantenkatalog/robust/Regression (8), offene Profile (2), Gehrung (3), Endkontur, Schneidweg, Schneidfolge, Optimierung (2), Nesting (4), Rechenkern (2), Referenz-Kalkulation/-Konturen, Regression Ergebnisse, Staffel-Gegenprobe, Fertigbarkeit, DFM, Messkern | **34/34 grün** in 262 s (4 parallel) |

Nicht ausgeführt: die übrigen rund 730 Tests (Oberfläche, Datenbank, Anfragen, Server …), weil dieser Auftrag keinen
Programmcode ändert (der PR enthält nur diesen Bericht und die Probeskripte). Die
**Tests decken AA-01 und AA-02 nicht ab** (Abschnitt 8): grün heißt hier nicht fehlerfrei.

## 8. Nachgewiesene Fehler

### AA-01 (P1) Länge elliptischer Kanten zu lang – steile Gehrungen am Rundrohr, Ovalrohre

- **Ort:** `programm/step_messung/step_geometrie.py:1015` `_kantenlaenge` und `:6358` (je
  `GCPnts_AbscissaPoint.Length_s(c)` **ohne Toleranz**), ebenso `step_kantenkatalog.py:85/382` und
  `step_qualitaet.py:509`. Alle Schneidweg-Summen, `_draht_laenge` (Konturumfang) und die Bilanz nutzen diese Länge.
- **Ursache:** Ohne Toleranz integriert OpenCascade mit fester Stützstellenzahl. Für Kreise, Geraden und
  B-Splines ist das genau; für eine ganze Ellipse mit großem Achsenverhältnis nicht.
- **Nachweis:** `proben_2026-12-11/kantenlaenge.py` über alle 184 Prüf-STEPs: 433 Ellipsen-Kanten, 12 davon in
  5 Dateien weichen um mehr als 0,001 mm von der genauen Länge (Toleranz 1e-9) ab; alle anderen Kurvenarten
  ≤ 0,001 mm. Größte Fälle: E08 RR 60,3×3 Gehrung 80° (+7,90 / +7,12 mm je Kante), I02 Ellipsenrohr EO 60×30
  (+0,19 mm je Kante), R02/E04/R10 Gehrung 45° (+0,03 mm). Messung E08: Ende A **730,27 mm**, analytisch
  π-Formel (Ramanujan) **722,37 mm** (= Schneidweg-Rechner); `erkennungssicherheit.schneidweg = geprüft`, weil die
  Bilanz dieselbe ungenaue Länge auf beiden Seiten summiert.
- **Wirkung:** Schneidweg und damit Schneidzeit/Preis zu hoch, nur bei Ellipsen: Rundrohr-Gehrungen ab ≈ 45°
  (+0,02 %), 60° (+0,13 %), 80° (+1,1 %), Ovalrohre. Für dasselbe Teil liefern STEP-Import und Editor verschiedene
  Längen.
- **Behebung (Vorschlag Paket 3):** Länge mit expliziter Toleranz (z. B. 1e-7 mm) an allen Stellen; ändert Messwerte
  der 5 betroffenen Prüf-STEPs (Vorher/Nachher-Liste, Prüfbasis-Einträge mit Begründung), **Freigabe Patrick nötig**.

### AA-02 (P1) Endkonturen am Kastenrohr mit Eckradius zu kurz

- **Ort:** `programm/rohrlaser/endkontur.py:337` `schnittlaenge` (Kurve auf dem scharfkantigen Mantel von
  `skizze.Querschnitt`, danach × gerade Schnittlänge / scharfkantiger Umfang), aufgerufen von
  `schneidweg.rechnen` (`schneidweg.py:898`).
- **Ursache:** Das Verhältnis wird auf die **ganze** Kurvenlänge angewandt, auch auf die schrägen Flanken der Kontur,
  die gar nicht im Eckbereich liegen. Richtig wäre die Kurve auf dem gerundeten Mantel (die Abbildung gibt es schon:
  `step.umfang_skizze`).
- **Nachweis:** Tabelle 7.1. Fehler = (1 − U_rund/U_scharf) × Mehrlänge der Kontur, bei QR 40×3 (r 6): 6,4 % der
  Mehrlänge. Der Test `tests/test_endkontur.py:74` prüft nur eine Untergrenze (× 1,8 statt × 2), deshalb fiel es
  nicht auf.
- **Wirkung:** Schneidweg zu niedrig für Positionen ohne STEP bzw. mit im Editor gesetzter Endkontur (V, U, S, Bogen,
  Stufen, Freiform, Kombination) an Quadrat-/Rechteckrohren mit Radius; Rundrohr und scharfkantige Profile nicht
  betroffen. `schneidweg.ende_3d` (3D-Ende aus der Messung nach Profilwechsel) nutzt dasselbe Verhältnisprinzip –
  Verdacht, in Paket 3 messen.
- **Behebung (Vorschlag Paket 3):** Kurvenlänge auf dem gerundeten Mantel; Vorher/Nachher über alle Endkonturarten
  und Profile; **Freigabe Patrick nötig** (Kalkulationswerte ändern sich).

### AA-03 (P2) Abfall-Trennschnitte aus dem Anzeige-Netz, stiller Rückfall

- **Ort:** `programm/rohrlaser/zeit_zusatz.py:309` – `rohr3d.netz(...)` (Darstellung, Ebene 4) liefert die Züge, aus
  denen `schneidfolge.ende_abfall` Trennschnitte, Millimeter und Mikrostege für die Kalkulation rechnet;
  `except Exception: return 0, 0.0, 0` ohne Meldung.
- **Wirkung:** Verstößt gegen „Darstellung nie maßgebliche Quelle“ und „keine stillen Rückfälle“; misslingt das Netz,
  fehlen Trennschnitte und Einstiche im Preis ohne Hinweis. Ob das Netz die Konturen exakt genug trifft, ist nicht
  gemessen.
- **Behebung (Paket 3):** Züge aus der Fertigungsgeometrie (Endverlauf d(s) bzw. Messung) statt aus dem Netz; Rückfall
  mit `protokoll.warnung` und Hinweis an der Position. Erst messen, ob sich Werte ändern (bitgleich anstreben).

### AA-04 (P2) Dieselbe Fertigungsregel mit drei Grenzwerten

Siehe D4. Vorschlag Paket 5: eine Regeltabelle mit ID, Quelle, Grenzwert je Maschine; `dfm` und `fertigbarkeit`
lesen dieselbe Regel. Welcher Wert gilt (0,7 oder 1,0 × Wand für Löcher, 0,7 oder 1,5 × Wand für Stege), entscheidet
Patrick (E-4).

### AA-05 (P3) Umfang ohne gemessenen Radius in der 2D-Abwicklung des Viewers scharfkantig

Siehe D3; nur Anzeige (`step_viewer.umfang`), Kalkulation nicht betroffen. Bei Paket 3 auf `optimierung.umfang`
umstellen.

## 9. Offene Genauigkeitsgrenzen

| Nr. | Grenze | Verhalten heute | Bewertung |
|---|---|---|---|
| AA-06 | Zeitbudgets: Kantenkatalog 2 s je Körper (`step_kantenkatalog.py:66`, danach Stichprobe), Erreichbarkeit 20 s / Baugruppe 60 s (`step_geometrie.py:6504f`), Zeitlimit 120 s je Körper (`step_messen`) | Ergebnis bzw. Prüftiefe hängt von der Rechnerlast ab; wird gemeldet | gegen Auftrag 10.5 (Rechenschrittgrenzen); Paket 6 |
| AA-07 | Numerische Empfindlichkeit: 1e-16 andere Flächenkurve → bis 0,23 mm anderer Umriss einer Kontur (K08, `step_lesecache` Kopf) | abgefangen, weil immer die gemerkte Form gemessen wird | Ursache (Stützstellenwahl) ungeklärt; Paket 1 |
| AA-08 | Polygonrohre (6-/8-kant) | Maße exakt, Profil „Sonderprofil, unsicher“ | Paket 1 |
| AA-09 | Konische Rohre | „keine Maße übernommen“, gemeldet | Grenze; nur bei Bedarf |
| AA-10 | Offene Profile: Konturen ohne Lage am Umfang | Fertigbarkeit „nicht prüfbar“ | Paket 1 |
| AA-11 | Mehrflächen-Enden, Freiform-Enden aus STEP | „Endkontur unsicher“ möglich | Paket 2 |
| AA-12 | Kollision Schneidkopf/Spannfutter | nur geometrische Vorprüfung (Kopfweg, Schneidvorschau); keine Maschinenkinematik vorhanden | ohne Maschinendaten keine Maschinensicherheit behaupten (Auftrag 9.2) |
| AA-14 | Heilungsgrenze 1 mm | Probe 0,01 mm ohne Wirkung auf 169 Prüf-STEPs | Entscheidung Patrick (E-2) |
| AA-15 | Prüfkorpus | 184 STEPs, alle aus OpenCascade (1e-7 mm), keine echten Inventor/SolidWorks/Creo-Exporte, keine Polygonrohre, 1 Kegel, wenige Biege-/Kerbrohre (je 1 Testdatei) | Paket 1 (vertrauliche Prüfsammlung lokal, nie im Repo) |

## 10. Performance-Engpässe (gemessen)

| Bereich | Messung (diesem Audit) | Engpass? | Hebel |
|---|---|---|---|
| STEP-Messung je Prüfdatei | Median 1,74–1,77 s, P95 3,6 s, Max 8,4 s (RP-Profil Gehrung) | nein für Einzelteile; ≈ 1,2 s davon Prozessstart | Prozess wiederverwenden (bitgleich), nur nach Messung |
| Große Freiform-Baugruppen (Bericht CAD_KERN_3) | U_29MB: 297 s Einlesen, fast alles OCCT-Heilung | **ja**, größter Posten | Lese-Cache vorhanden; Normteile vor dem Heilen erkennen nur mit Freigabe (ändert Messung) |
| Schnitte in der Messung | ≈ ⅓ der Messzeit, 4.427 Schnitte je ≈ 9 ms (01.12.) | mittel | „weniger Schnitte“ nicht bitgleich → nur mit Freigabe |
| Stangenoptimierung | XL 500 Pos. kalt 6,8 s, warm 0,19 s; Zufallsproben ≤ 0,02 s | nein | – |
| Nesting | ≤ 2,8 s (Baugruppe 6 Abmessungen, 6/12 m) | nein | – |
| Kalkulation | XL kalt 0,77 s, warm 0,09 s | nein | – |
| Staffeln / Maschinenvergleich | L 1,25 s / 1,91 s | nein | – |
| Erreichbarkeit/Kantenkatalog | Zeitbudgets 20 s / 2 s | Laufzeit begrenzt, aber nicht reproduzierbar (AA-06) | Schrittgrenzen |

Nicht erneut vorschlagen (bewusst nicht gebaut, Gründe in den Berichten): weniger Schnitte (nicht bitgleich), Python-
Threads in der Messung, GPU, Simplex-Warmstart anderer Pivotregel, Übernahme gleicher Geometrie ohne gemeinsame TShape.

## 11. Risiken

| Risiko | Wo | Gegenmaßnahme |
|---|---|---|
| Ergebnisänderungen beim Beheben von AA-01/AA-02 ändern Preise bestehender Angebote | Kalkulation | Angebots-Cache und dauermerker hängen an der Programmversion (werden neu gerechnet); Vorher/Nachher-Liste, Freigabe je Paket |
| Prüfbasis aus OpenCascade-Dateien bestätigt sich selbst | Tests | Gegenproben mit unabhängiger Rechnung (Formel, Integral) statt nur Referenzwerte |
| Zwei Welten driften weiter auseinander | Schneidweg | Längenbilanz STEP ↔ Editor als Test (Paket 3) |
| Parallele Arbeit Rahmengenerator 2.0 nutzt `durchdringung` | `konstruktion*.py` | `durchdringung` ist genau (7.1); Änderungen daran nur abgestimmt (Abschnitt 12) |
| Zeitbudgets machen Ergebnisse lastabhängig | Messung | Rechenschrittgrenzen (Paket 6), dabei bitgleich bei normaler Last |
| Hoher Testaufwand (Teil 1 nahe 30 min) | CI | neue Gegenproben schlank halten, große Läufe als Werkzeug statt Pflichttest |

## 12. Überschneidungen mit laufenden Arbeiten

- **Rahmengenerator 2.0** (Phase 1 Skelettkern `konstruktion*.py`, Phase 3 Verbindungen über `durchdringung` für
  T/Kreuz/Sattel): nutzt die hier als genau bestätigte Durchdringung. Paket 2 dieses Vorhabens baut **keine zweite**
  Verschneidungsrechnung, sondern erweitert `durchdringung`/`endkontur`; Änderungen an deren Schnittstellen erst nach
  Absprache mit dem Rahmengenerator-Thread. AA-02 betrifft auch Rahmen mit Endkonturen am Kastenrohr.
- **Supportpaket 11.12.:** keine Überschneidung mit den Rechenkernen festgestellt.
- **C-2026-008 Gesamtprüfung:** deren Performance-Baseline `messung_2026-12-08` ist hier der Vergleich (Abschnitt 7.4).

## 13. Priorisierte Empfehlungen und Umsetzungsreihenfolge

_Stand 12.12.2026: vollständig umgesetzt (siehe Hinweis am Anfang), nur E-2 offen._

Jedes Paket in kleinen PRs, jede Ergebnisänderung mit Vorher/Nachher zur Freigabe, bitgleiche Teile getrennt von
Ergebnisänderungen, Messung vor und nach jeder Optimierung.

| Reihenfolge | Paket | Inhalt (konkret) | Ergebnisänderung? | Aufwand |
|---|---|---|---|---|
| 1 | **P3 Abwicklung und Schneidweg** | AA-01 Kantenlänge mit Toleranz; AA-02 Endkontur auf gerundetem Mantel (auch `ende_3d` prüfen); **Längenbilanz STEP ↔ Editor** als Test (jede Prüf-STEP: Messung gegen Schneidweg-Rechner aus `aus_position`); AA-03 Abfall-Züge aus Fertigungsgeometrie + Meldung; AA-05 | ja (AA-01, AA-02) → Freigabe | mittel |
| 2 | **P1 Geometriequalität und Prüfkorpus** | Polygonrohr als Profilart (AA-08); Umfangslage der Konturen offener Profile (AA-10); Prüfteile Polygon, Kegel, Biege-/Kerbrohr, große Koordinaten, Spiegelung ergänzen; lokale vertrauliche Prüfsammlung echter Kunden-STEPs (nie im Repo) mit Lauf-Werkzeug; Heilungsgrenze nach E-2 | teils | mittel |
| 3 | **P2 Verschneidung und Endkontur** | Gegenproben `durchdringung`/`endkontur` gegen OCCT als dauerhafter Test (Probe aus 7.1); Mehrfachknoten/Y/X auf Basis `durchdringung`, abgestimmt mit Rahmengenerator; Restwand-/Stegprüfung je Verschneidung | neue Funktion | groß |
| 4 | **P5 Baugruppen und Fertigungsprüfung** | eine Regeltabelle (AA-04) mit ID/Quelle/Grenzwert; Befund mit Ort; Erreichbarkeit ohne Zeitbudget | ja (Grenzwerte) → E-4 | mittel |
| 5 | **P6 Performance und QS** | Zeitbudgets → Rechenschrittgrenzen (AA-06); Messung großer Baugruppen; Gewichtsfunktionen vergleichen (D6); Ursache AA-07 | bitgleich anstreben | mittel |
| 6 | **P4 Nesting/Materialoptimierung** | bestehender Kern bleibt (optimal in allen Proben); nur Transparenz der Strategien und große Aufträge > 40 Teile je Folge; Reststücke nach E-3 | nein | klein |

### Entscheidungspunkte für Patrick

| Nr. | Frage | Empfehlung |
|---|---|---|
| E-1 | Pakete 1–6 in der Reihenfolge P3 → P1 → P2 → P5 → P6 → P4 freigeben? | ja |
| E-2 | Heilungsgrenze 1 mm → 0,01 mm (nur messen an echten Dateien zuerst)? | erst Messung mit Kunden-STEPs lokal, dann entscheiden |
| E-3 | Auftrag 8.2 nennt „Reststücke und Lagerzustände berücksichtigen“; Projektregel ist „Kein Restelager, Verschnitt nur melden“ (Lager/Reste heute nur als abschaltbare Einstellung, Vorgabe aus). Gilt die Regel weiter? | Regel bleibt; P4 ohne Restelager |
| E-4 | Welche Grenzwerte gelten für Mindestloch/-steg (0,7 / 1,0 / 1,5 × Wand)? | je Maschine ein Wert, Vorgabe 0,7 × Wand (Laserhub-Regel), Hinweisstufe darüber |
| E-5 | AA-01 und AA-02 beheben, obwohl Preise bestehender Teile sich ändern (steile Gehrungen günstiger, Endkonturen am Kastenrohr teurer)? | ja, mit Vorher/Nachher-Liste |

## 14. Reproduktion

```
python3 werkzeuge/step_benchmark.py lauf <baum> a.json tests --wie-programm
python3 werkzeuge/step_benchmark.py lauf <baum> b.json tests --wie-programm --prozesse 1
python3 werkzeuge/step_benchmark.py vergleich a.json b.json
python3 werkzeuge/drehprobe.py tests --lagen 3 --modus an
python3 werkzeuge/nesting_benchmark.py lauf nesting.json --baum <baum>
python3 werkzeuge/mit_pg.py -- python3 werkzeuge/rechen_benchmark.py lauf <baum> rechen.json
python3 docs/system-audit/proben_2026-12-11/probe_schnitt.py      # 7.1
python3 docs/system-audit/proben_2026-12-11/kantenlaenge.py       # AA-01
python3 docs/system-audit/proben_2026-12-11/fuzz_opt.py           # 7.4
python3 docs/system-audit/proben_2026-12-11/neu_teile.py          # 7.5 (schreibt nach /tmp)
```
