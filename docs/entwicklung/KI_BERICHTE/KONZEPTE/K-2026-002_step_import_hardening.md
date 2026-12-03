# KONZEPT K-2026-002: STEP-Importkern härten

| Feld | Inhalt |
|---|---|
| Auftrag | C-2026-002 (Patrick, 03.12.2026) |
| Grundlage | Bestandsbericht [A-2026-002](../ANALYSEN/A-2026-002_step_import_hardening.md) (Befunde B1-1 … B5-2) |
| Testplan | [T-2026-002](../TESTPLAENE/T-2026-002_step_import_hardening.md) |
| Stand des Codes | `main` `43670a2`, Version 0.9.618, OpenCascade 8.0.1 (`cadquery-ocp==8.0.1.1.0`) |
| Risikoklasse | hoch (Geometrie, Messung, Viewer) |
| Status | **Vorschlag – wartet auf Patricks Freigabe.** Keine Umsetzung vorher. |

## 1. Leitsätze

1. **Messwerte bleiben bitgleich**, solange ein Paket nicht ausdrücklich als „ändert Messwerte“ freigegeben ist.
   Nachweis je Paket mit `werkzeuge/step_benchmark.py vergleich` (Toleranz 0) über alle Prüf-STEPs, neue Felder mit
   `--ohne`.
2. **Ehrlichkeit vor Geschwindigkeit:** Jede ausgelassene oder nur stichprobenhaft ausgeführte Prüfung steht im
   Ergebnis, mit Grund. Kein Feld behauptet mehr, als gemessen wurde.
3. **Keine neuen Toleranzen, keine geänderten Grenzen** (20 MB, 5.000 Kanten, 5.000 Flächen, 1 mm, Klasse-1-Werte)
   ohne eigene Freigabe. Wo das Konzept eine Änderung vorschlägt, ist sie als eigenes Teilpaket „…b“ abgetrennt.
4. **Nur OpenCascade-Mittel**, die in OCP 8.0.1 vorhanden und geprüft sind; kein fremder Code, keine Netzverbindung,
   alles am Arbeitsplatz (Server rechnet nie).
5. **Bestehende Statuswerte bleiben** (`korrekt`, `unsicher`, `reparierbar`, `fehlerhaft`; `plausibel`/`prüfen`/
   `nicht messbar`). Neu kommt nur ein **zusätzliches** Merkmal „Prüfumfang“ dazu (Abschnitt 3).

## 2. Zielarchitektur

```
STEP-Datei
  │ datei_kopf ─────────────────────────────► Datei-Genauigkeit, Geometrieart, Kanten laut Datei   (wie heute)
  │ lies_step_info
  │   ├─ Leser + Leseprofil (NEU) ──────────► pruefprofil.lesen {leser, rueckfall, shapefix, ausgelassen, grund,
  │   │                                         dateigroesse_mb, parameter{precision, maxprecision}}
  │   └─ Nähen                       ───────► pruefprofil.naehen {flaechen, toleranz}
  │ je Körper
  │   ├─ koerper_pruefen (wie heute) ───────► status, toleranz, fehler, reparatur
  │   │    └─ reparatur_probe + Protokoll ──► reparatur.schritte (ShapeFix-Status, soweit zugänglich), lokal{…} (P2b)
  │   ├─ Messung (unverändert)
  │   └─ Kantenkatalog
  │        ├─ Prüfung 3D/2D: Methode exakt/stichprobe/keine (P3) ─► je Kante abw_2d3d + nachweis
  │        └─ Anzeige-Linie toleranzgebunden (P4)         ────────► je Kante z + abw_anzeige + reduziert
  │ _datei_pruefung
  │   └─ pruefumfang je Körper (NEU, P1) ──► vollständig | eingeschränkt + einschraenkungen[]
  ▼
JSON (Felder ergänzt, Version bleibt) → Importanalyse (Reiter Geometrieprüfung) → STEP-Viewer (Ebenen, Inspektor)
```

Die Konturlinien `netz["l"]` (Schneidfolge, 3D-Messen) bleiben in allen Paketen unverändert (A-2026-002 B3-6).

## 3. Statusmodell für eingeschränkte Prüfungen (Paket 1)

### 3.1 Prüfprofil je Datei

Neues Feld `pruefprofil` in `info` (Leser) und in `pruefung_datei` (JSON „genauigkeit“):

| Feld | Inhalt | Quelle |
|---|---|---|
| `leser` | `STEPCAFControl` oder `STEPControl` | `lies_step_info` |
| `rueckfall` | `true`, wenn die Baugruppen-Übertragung scheiterte und neu ohne Struktur gelesen wurde (B1-4) | `lies_step_info` |
| `dateigroesse_mb` | Größe der Datei | `stat()` |
| `shapefix` | `vollständig` oder `beschleunigt` – **gelesen aus `GetShapeFixParameters()` nach der Übertragung**, nicht aus der Absicht | Leser |
| `ausgelassen` | Liste der ShapeFix-Schalter, die nach der Übertragung auf `0` stehen | Leser |
| `grund` | z. B. „Datei ≥ 20 MB (Schnellmodus)“ | Konstante |
| `parameter` | `FixShape.Tolerance3d`, `FixShape.MaxTolerance3d`, `FixShape.MinTolerance3d` wie tatsächlich verwendet (nur Werte am eigenen Leser, kein `Interface_Static`: Lesecode bleibt frei von globalem Zustand) | Leser |
| `nachgelagert` | Liste der danach ausgeführten Prüfungen (Gültigkeit, Schale, Fehlerarten, Reparatur-Probe, Kantenkatalog 3D/2D, Bilanz, CAD-Prüfwerte) mit „ausgeführt / ausgelassen (Grund)“ | `_datei_pruefung` |

Wichtig: Der Zustand wird **zurückgelesen**, nicht aus `_grosse_datei_einstellen` übernommen. So zeigt das Profil
heute korrekt `vollständig` (B1-1), und ein späterer Fehler beim Setzen fällt sofort auf.

### 3.2 Prüfumfang je Körper

Zusätzlich zum Status (der unverändert bleibt) je Körper in `qualitaet`:

```json
"pruefumfang": "eingeschränkt",
"einschraenkungen": [
  {"code": "kurve_2d3d_ausgelassen", "text": "3D-/Flächenkurve nicht geprüft (über 5.000 Kanten)", "wert": 7312},
  {"code": "lesen_beschleunigt", "text": "Einlesen ohne Prüfung sich kreuzender Kanten (Datei ≥ 20 MB)"}
]
```

| Code | Wann | Ebene |
|---|---|---|
| `lesen_beschleunigt` | `pruefprofil.shapefix == beschleunigt` | Einschränkung |
| `lesen_rueckfall` | Rückfall ohne Struktur | Hinweis (Prüfung vollständig, nur Struktur fehlt) |
| `kurve_2d3d_ausgelassen` | `pruefung_2d3d == False` | Einschränkung |
| `kurve_2d3d_stichprobe` | Kanten nur mit Stichprobe geprüft (nach P3: Modellkanten, Zeitbudget) | Einschränkung, wenn Schnittkanten betroffen |
| `kurve_nicht_nachgewiesen` | exakte Prüfung ohne Ergebnis (`IsDone() == False`) | Einschränkung |
| `reparatur_ausgelassen` | > 5.000 Flächen | Einschränkung (heute nur Hinweis) |
| `fehlerarten_gekuerzt` | > 300 ungültige Flächen | Hinweis |
| `kein_kantenkatalog` | Körper ohne Katalog (kein Rohr) | Hinweis |
| `netzbegrenzt` | Facetten/Netz (heute schon „unsicher“) | Einschränkung |
| `heilung_nur_endzustand` | immer, solange P2 keine Schritte liefert | Hinweis (technische Grenze, nicht pro Körper anzeigen) |

`pruefumfang = eingeschränkt`, sobald mindestens eine **Einschränkung** vorliegt; Hinweise allein lassen ihn
`vollständig`.

### 3.3 Darstellung

- Importanalyse, Reiter Geometrieprüfung: Statusspalte z. B. „korrekt erkannt · eingeschränkt geprüft“ (Farbe des
  Status, Zusatz orange); Kopfzeile je Datei: „Einlesen: vollständige Prüfung (STEPCAFControl)“ bzw. „beschleunigt:
  ohne …“; Protokoll: Liste der Einschränkungen mit Grund.
- `kanten_zeilen`: grün nur, wenn zusätzlich `pruefung_2d3d` wahr ist; sonst orange „3D-/Flächenkurve nicht geprüft
  (über 5.000 Kanten)“.
- STEP-Viewer: `kante_ungeprueft` liefert „3D-/Flächenkurve nicht geprüft“, wenn der Katalog `pruefung_2d3d = False`
  hat bzw. die Kante `nachweis != "exakt"`; Statuszeile nennt den Prüfumfang.
- **`Teil.pruefstatus` und `t.hinweise` bleiben in Paket 1 unberührt**: ein neuer Hinweis in `t.hinweise` würde
  „plausibel“ zu „prüfen“ machen und damit Ampeln und Angebots-Checks ändern. Ob eine Einschränkung künftig
  `prüfen` auslösen soll, ist Frage F2 (Abschnitt 10).

### 3.4 Alternativen

| Variante | Bewertung |
|---|---|
| A Zusatzmerkmal `pruefumfang` (Empfehlung) | keine Änderung bestehender Status, bitgleiche Messwerte, klar sichtbar |
| B „korrekt“ bei Einschränkung automatisch zu „unsicher“ | strenger, aber ändert Statuszählungen, Farben, ggf. Prüfstatus → Freigabe F2 |
| C nur Hinweistexte | billig, aber nicht auswertbar (Filter, Zählung), leicht übersehen |

## 4. Schnellmodus für große Dateien (Paket 1b, eigene Freigabe)

Befund: wirkt heute nicht (B1-1), naive Korrektur würde alle anderen Heilungsparameter verwerfen (B1-2), Rückfall
ohne Modus (B1-4), Logik doppelt (B1-5).

| Option | Wirkung | Risiko | Empfehlung |
|---|---|---|---|
| a) Ist-Zustand festschreiben: `_grosse_datei_einstellen` und Kopie in `step_vorschau3d` entfernen, Profil zeigt „vollständig“ | keine Messwertänderung (es wirkte ja nie), Code ehrlich | keins | **wenn keine schnelleren großen Dateien gebraucht werden** |
| b) Reparieren: nach `ReadFile` die vollständige Standardtabelle holen (`GetShapeFixParameters` nach einer Übertragung bzw. Standardwerte des STEP-Providers), zwei Schlüssel auf `0`, `SetShapeFixParameters`; gleiche Einstellung im Rückfall-Leser und in der Vorschau, eine gemeinsame Funktion; Profil liest zurück | Übertragen bis ~24× schneller (V2: 131 → 5,5 s) | **Geometrie großer Dateien kann sich ändern** (weniger Heilung). Messwerte ab 20 MB nicht mehr bitgleich zum Ist-Stand | nur nach Paket 1, mit Vergleich (T-2026-002 TP-1b) und Patricks Freigabe |
| c) Wie b), aber nur, wenn die Datei nach dem Lesen gültig ist; sonst mit voller Heilung neu lesen | schnell für saubere Dateien, volle Heilung für kaputte | doppelte Lesezeit bei kaputten großen Dateien | Alternative zu b, falls der Vergleich Abweichungen zeigt |

Jede Option zählt `LESER_STAND` hoch (Lese-Zwischenspeicher) und ändert den Schlüssel der Vorschau.

## 5. Adaptive Kurvenprüfung (Paket 3)

### 5.1 Prüfung 3D-Kurve gegen Flächenkurve

Statt 23 fester Stellen die in OpenCascade vorhandene **exakte Methode**:
`BRepLib_ValidateEdge(BRepAdaptor_Curve(e), Adaptor3d_CurveOnSurface(pcurve, fläche), sameParameter)` mit
`SetExactMethod(True)`; intern `GeomLib_CheckCurveOnSurface` (Zerlegung an Knoten/Unstetigkeiten der Kurven,
globale Suche + lokale Optimierung des Abstands). V3 zeigt: findet die Beule (0,05 mm), die 23 Stellen übersehen; Dauer
je Kante < 1 ms.

Je Kante neu: `abw_2d3d` (Höchstwert), `nachweis` = `exakt` | `stichprobe` | `keine` | `fehlgeschlagen`,
`abw_2d3d_stelle` (Parameter). Die alte 23-Stellen-Rechnung bleibt als Rückfall, wenn `IsDone()` falsch ist (dann
`nachweis = stichprobe` → Einschränkung).

Prüftiefe nach Rolle:

| Rolle | Prüfung | Begründung |
|---|---|---|
| Kontur, Schnittkante ohne Kontur, Schnittkante innen, Schnittflächenkante | immer exakt | bestimmen Schnittlänge, Schneidweg, Konturform |
| Naht | exakt | billig, Nähte laufen durch Konturen (C11) |
| Modellkante | exakt bis Zeitbudget, danach Stichprobe mit Kennzeichnung | beeinflusst keine Messgröße direkt |

Zeitbudget je Körper (Vorschlag 2 s, einstellbar); überschritten → restliche Modellkanten `stichprobe`, nie still.

**Paket 3b (eigene Freigabe):** Bei über 5.000 Kanten mindestens die Schnittkanten exakt prüfen (heute: keine Kante).
Das berührt die 5.000-Grenze und braucht deshalb Patricks Zustimmung (F3).

Grenzwert der Warnung bleibt `WARN_2D3D = 0,01 mm` (= Messgenauigkeit). Die Werte selbst können steigen (die exakte
Methode findet mehr) – das ändert **Prüfwerte, keine Messwerte**.

### 5.2 Prüfung Linienzug gegen Kurve (`abw_linie`)

Die drei Zwischenstellen je Abschnitt werden durch eine **lokale Maximumsuche** ersetzt: je Abschnitt
[uᵢ, uᵢ₊₁] Abstand Kurve–Sehne maximieren (Startwerte 25/50/75 % und alle Kurvenknoten im Abschnitt, dann
eindimensionale Optimierung, z. B. `math_BrentMinimum` auf −Abstand). Die Stützpunkte des Linienzugs (`linien_parameter`)
bleiben **unverändert**, also auch Netz und Schneidfolge. Nur der gemeldete Wert `abw_linie` wird genauer (größer oder
gleich dem heutigen). Mehr Kanten können dadurch unter „Kanten mit Warnung“ erscheinen.

### 5.3 Nicht vorgeschlagen

Feste Erhöhung der Stellen (z. B. 100 statt 23): kein Nachweis, nur Wahrscheinlichkeit; lineare Mehrkosten.

## 6. Toleranzgebundene Viewer-Vereinfachung (Paket 4)

Nur die Ebene „Alle Kanten“ (`ka[].z`, `anzeige_linie`). `netz["l"]` bleibt bitgleich (B3-6).

Ablauf je Kante:

1. Stützpunkte wie heute aus `GCPnts_TangentialDeflection(winkel, abw)` (mit Parametern).
2. Pflichtpunkte markieren: Anfang, Ende, Knoten mit Knick (Stetigkeit < G1 im B-Spline), lokale Krümmungsspitzen.
3. Wenn mehr als 400 Punkte: **greedy Zusammenfassen gegen die Originalkurve** – zwei benachbarte Abschnitte werden nur
   verbunden, wenn die exakte Abweichung (Maximumsuche aus 5.2) der neuen Sehne ≤ `abw` bleibt; Pflichtpunkte werden
   nie entfernt.
4. Bleiben danach mehr als 400 Punkte: Grenze **kontrolliert überschreiten** bis zu einer harten Obergrenze (Vorschlag
   2.000); erst darüber gleichmäßig auf 2.000 reduzieren und die erreichte Abweichung messen.
5. Je Kante speichern: `abw_anzeige` (erreichte Abweichung inkl. Rundung 0,0087 mm), `reduziert` (bool),
   `punkte_original`.
6. Viewer: Ebene „Kanten mit Warnung“ nimmt Kanten mit `abw_anzeige > abw` auf; Inspektor zeigt
   „Darstellung: höchstens x mm neben der exakten Kurve (vereinfacht)“; Legende „Linien sind Darstellung, Maße aus der
   exakten Kurve“.

V4-Wendel nach diesem Verfahren: erwartet ≤ 0,02 mm mit etwa 1.300 Punkten statt 0,40 mm mit 324 (Nachweis im
Testplan TP-4.1).

Spätere, getrennte Frage (nicht in diesem Auftrag): Schneidfolge und 3D-Messen von `netz["l"]` lösen und auf die
exakten Kanten stützen. Das ändert Schneidfolgen und braucht einen eigenen Auftrag.

## 7. Heilungs- und Toleranzprotokoll (Paket 2)

Ziel: je Körper nachvollziehbar, **was** gelesen, **wie** geheilt und **womit** gemessen wurde – ohne mehr zu
behaupten, als OpenCascade liefert.

Neues Feld `herkunft` in `qualitaet`:

| Feld | Inhalt | Zugänglich? |
|---|---|---|
| `datei_genauigkeit_mm` | `UNCERTAINTY_MEASURE_WITH_UNIT` | ja (heute in `kopf`) |
| `lesen` | Verweis auf `pruefprofil.lesen` (Modus, Parameter) | ja (P1) |
| `toleranz_gelesen` | Toleranzen nach dem Einlesen (heute `toleranz`) | ja |
| `naehen` | bei genähten Körpern: Nähtoleranz 0,01 mm, Flächen vorher/nachher, ob `_ohne_natuerliche_grenze` griff | ja (Rückgabe ergänzen) |
| `heilung_lesen` | Meldungen der Heilung je Eintrag, falls der Übertragungsprozess sie liefert | **Machbarkeitsprobe** (F5); sonst `"nur Endzustand"` |
| `reparatur.schritte` | `ShapeFix_Shape.Status(ShapeExtend_DONE1…8)` der Probe = welche Reparaturgruppen gegriffen haben | ja (OCP bietet `Status`) |
| `reparatur.lokal` (P2b) | größte Verschiebung je Kante zwischen Original und Kopie über die Zuordnung von `ShapeBuild_ReShape` (Kontext von ShapeFix) | Machbarkeit zu prüfen |
| `gemessen_mit` | `gelesen` oder `reparierte Kopie` | ja (heute `gemessen_mit_reparatur`) |
| `protokoll_umfang` | `Endzustand` oder `Schritte` | ja |

Text in der Importanalyse, wenn nur Endzustände da sind: „OpenCascade legt die einzelnen Heilungsschritte beim
Einlesen nicht offen; gezeigt werden Datei-Genauigkeit und Toleranzen danach.“

**Paket 2b (eigene Freigabe):** Klasse 1 zusätzlich an `reparatur.lokal ≤ 0,001 mm` binden (B4-5). Folge: weniger
Klasse-1-Reparaturen → in seltenen Fällen „nicht gemessen“ statt „mit Kopie gemessen“. Ändert Messergebnisse in
genau diesen Fällen.

Dokumentation berichtigen (ohne Codeänderung, in P2): „bis 1 mm“ → „Vorgabe 1 mm, darf zur Gültigkeit überschritten
werden (Preferred)“ (B4-1).

## 8. Grenzfallstrategie Endenerkennung (Paket 5)

1. **Erst Tests, dann Code.** Neue Prüfteile mit Sollwerten aus der Konstruktion (Generator wie
   `tests/erzeuge_spezialenden.py`), feste Drehungen und Zufallsdrehungen mit festem Seed, große Verschiebungen
   (T-2026-002 TP-5).
2. Die Regel „aufwändigeres Ende = A“ wird **nicht** geändert. Fällt ein Test rot, wird der Fall mit Ursache
   dokumentiert und einzeln zur Freigabe vorgelegt (Paket 5b).
3. Vorschlag für 5b, falls Schwellen-Fälle auftreten: keine Hysterese, sondern nahe an den Schwellen
   (`ENDE_A_GLEICH`, `ENDE_A_SCHWERPUNKT`) das Ende-Vertrauen auf „unsicher“ setzen (Feld `pruefung.vertrauen` gibt es
   schon) – dann sieht der Benutzer, dass A/B eine Wahl ist; die Zuordnung selbst bleibt deterministisch.
4. Rundungsgrenze der Ebenen-Kennung (B5-1): zuerst Test mit Verschiebungen 10⁵–10⁶ mm; nur bei rotem Test Änderung.

## 9. Umsetzungspakete

Reihenfolge begründet: P1 ist Voraussetzung für alles, was Einschränkungen meldet; P1b ändert Geometrie und kommt erst,
wenn P1 den Modus sichtbar macht; P2 vor P3, weil die Toleranzen den Kontext der Kurvenwerte liefern; P3 vor P4, weil
P4 dieselbe Maximumsuche nutzt; P5 ist unabhängig und kann jederzeit parallel laufen.

| Paket | Ziel | Betroffene Dateien | Risiko | Tests | Laufzeit | Messergebnisse | Freigabe |
|---|---|---|---|---|---|---|---|
| **P1 Prüftransparenz** | Prüfprofil je Datei, Prüfumfang je Körper, Anzeige in Importanalyse/Viewer, Dokufehler `ohne_2d3d_pruefung` | `step_geometrie.py` (`lies_step_info`, `_datei_pruefung`), `step_lesecache.py` (`LESER_STAND`+1, Profil mitspeichern), `step_qualitaet.py`, `step_kantenkatalog.py` (nur Doku/Feld), `step_ergebnis.py` (Doku), `importanalyse_dialog.py`, `step_viewer.py`, Anleitung, `neuerungen.py` | mittel | TP-1.1–1.8 | < 1 % (Parameter zurücklesen) | **bitgleich** (nur neue Felder) | Konzept-Freigabe |
| **P1b Schnellmodus** | Option a (entfernen) oder b/c (reparieren) | `step_geometrie.py`, `step_vorschau3d.py`, `step_lesecache.py` | a niedrig / b,c **hoch** | TP-1b | a: 0; b: Übertragen großer Dateien bis 24× schneller | a: bitgleich; b/c: **große Dateien können abweichen** | **eigene Freigabe nach P1** |
| **P2 Heilungsprotokoll** | Feld `herkunft`, ShapeFix-Status der Probe, Nähdaten, Machbarkeitsprobe Lese-Meldungen, Doku 1 mm | `step_qualitaet.py`, `step_geometrie.py` (`_naehen`, `_geometrie_pruefen`), `importanalyse_dialog.py`, Doku | mittel | TP-2.1–2.6 | gering (nur bei Fehlern) | bitgleich | Konzept-Freigabe |
| **P2b Lokale Reparaturprüfung** | Klasse 1 nur bei lokaler Verschiebung ≤ 0,001 mm | `step_qualitaet.py` | hoch | TP-2.7 | nur bei Fehlern | **kann Klasse und damit „gemessen mit Kopie“ ändern** | eigene Freigabe |
| **P3 Kurvenprüfung exakt** | `BRepLib_ValidateEdge` exakt je Kante, Nachweisstatus, Zeitbudget, `abw_linie` per Maximumsuche | `step_kantenkatalog.py`, `step_viewer.py`, `importanalyse_dialog.py` | mittel | TP-3.1–3.9 | Kantenkatalog langsamer (Messung im Benchmark, Budget 2 s/Körper) | Messwerte bitgleich; **Prüfwerte** `abw_2d3d`/`abw_linie` können steigen | Konzept-Freigabe |
| **P3b Schnittkanten über 5.000** | auch bei > 5.000 Kanten die Schnittkanten prüfen | `step_kantenkatalog.py` | mittel | TP-3.10 | große Rohre langsamer | Prüfwerte | eigene Freigabe (5.000-Grenze) |
| **P4 Viewer toleranzgebunden** | Ebene „Alle Kanten“ mit Abweichungsgarantie, Kennzeichnung „vereinfacht“ | `step_kantenkatalog.py` (`anzeige_linie`), `step_viewer.py`, `step_viewer_fenster.py` | niedrig–mittel | TP-4.1–4.7 | nur mit `--netze-kanten`; mehr Punkte bei Wendeln | bitgleich (`l` unverändert) | Konzept-Freigabe |
| **P5 Endentests** | Grenzfall-Prüfteile und Lagetests | `tests/erzeuge_*`, neue tests/test_step_enden_grenzfaelle.py (neu), `tests/alle.py` | niedrig (nur Tests) | TP-5.x | Testlauf + ca. 2–4 min (LANGSAM-Liste möglich) | keine | Konzept-Freigabe |
| **P5b Endenkorrekturen** | nur wenn P5 rot | je Befund | hoch | je Befund | – | ja, je Befund | je Befund |

Jedes Paket = eigener Branch und eigener Draft-PR, Version main + 1 beim Merge, Anleitung angepasst (bzw. Begründung),
Copilot-Review, Merge nur mit Patricks Freigabe je PR.

## 10. Offene Fragen an Patrick

| Nr. | Frage | Empfehlung |
|---|---|---|
| F1 | Schnellmodus: entfernen (a) oder reparieren (b/c)? | Erst P1, dann b mit Vergleich an Prüfdateien **und** 2–3 echten großen Dateien; wenn Abweichungen: c; ohne echte Dateien: a |
| F2 | Soll „eingeschränkt geprüft“ den Status „korrekt“ senken (Variante B) oder nur dazugeschrieben werden (A)? | A |
| F3 | Dürfen bei über 5.000 Kanten die Schnittkanten trotzdem geprüft werden (P3b)? | ja, mit Zeitbudget |
| F4 | Obergrenze Punkte je Kante in der Anzeige: 400 weich / 2.000 hart? | ja |
| F5 | Lese-Heilungsmeldungen: lohnt die Machbarkeitsprobe (ca. ½ Tag), oder gleich „nur Endzustand“? | Probe machen |
| F6 | Echte Kundendateien als spätere Abnahmephase (große Dateien, Freiform, fehlerhafte Exporte)? | ja, als eigene Phase nach P1–P4 |
| F7 | Branchname: der Auftrag nennt `claude/step-import-prueftransparenz`; diese Sitzung arbeitet auf dem zugewiesenen Zweig `claude/project-thread-erysmp`. Für P1 ff. eigene Zweige je Paket. | ok |

## 11. Risiken und Gegenmaßnahmen

| Risiko | Gegenmaßnahme |
|---|---|
| Neue Felder vergrößern JSON/Cache | nur Zusammenfassungen je Körper; Detail je Kante nur mit `--netze-kanten` (wie heute) |
| Exakte Kurvenprüfung langsam bei Freiform-Großteilen | Zeitbudget, Kennzeichnung `stichprobe`, Benchmark-Klasse 6 |
| Zwischenspeicher liefert alten Stand ohne Profil | `LESER_STAND` + Ergebnis-Cache-Version hochzählen, Test TP-1.7 |
| Neue Warnungen verunsichern Benutzer | Texte mit Grund und „Maße aus exakter Kurve“, Anleitung |
| P1b ändert Geometrie großer Dateien | eigenes Teilpaket, Vergleich, Freigabe; Option a als sicherer Ausweg |
| PR #778 (offen) ändert `step_geometrie.py` | P1 erst nach Merge von #778 beginnen oder `main` hineinmergen; Bereiche überschneiden sich nicht |
| Exakte Methode in OCP-Version anders | `_ocp_version` im Prüfprofil; Test TP-3.1 auf künstlicher Beule hält das Verhalten fest |
