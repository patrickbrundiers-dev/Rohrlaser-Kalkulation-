# TESTPLAN T-2026-002: STEP-Importkern härten

| Feld | Inhalt |
|---|---|
| Auftrag | C-2026-002 |
| Grundlage | [A-2026-002](../ANALYSEN/A-2026-002_step_import_hardening.md), [K-2026-002](../KONZEPTE/K-2026-002_step_import_hardening.md) |
| Stand | Entwurf 03.12.2026, wartet mit dem Konzept auf Freigabe |

## 1. Grundsätze

- Alle neuen Tests deterministisch: feste Seeds, keine Zeitabhängigkeit in Sollwerten, keine Internetverbindung.
- Keine Kundendateien. Prüfteile werden aus Konstruktionsdaten erzeugt (Generatoren unter `tests/erzeuge_*.py`,
  wie `erzeuge_kurven_pruefsatz.py`, `erzeuge_spezialenden.py`); Sollwerte stammen aus der Konstruktion, nie aus der
  Messung des neuen Codes.
- Große Prüfdateien (≥ 20 MB, > 5.000 Kanten) werden **beim Testlauf erzeugt** (temporär), nicht eingecheckt.
- Jede neue `tests/test_*.py` in `tests/alle.py` (`TESTS`, langsame in `LANGSAM`).
- Regression: `werkzeuge/step_benchmark.py lauf` vorher/nachher über alle Prüf-STEPs in `tests/step*/`,
  `vergleich --toleranz 0 --ohne <neue Felder>` → **0 Abweichungen**, außer ein Paket ist ausdrücklich als
  messwertändernd freigegeben.
- Bestehende Tests bleiben unverändert grün: `test_kantenkatalog`, `test_cad_importkern_2411`, `test_cad_kern_3_2411`,
  `test_step_viewer`, `test_step_enden_lage`, `test_step_enden_pruefung`, `test_step_regression`,
  `test_step_referenz` (EIGEN), `test_regression_ergebnisse`.

## 2. Testfälle je Bereich

### Paket 1 – Prüftransparenz (neue Datei `tests/test_step_pruefprofil.py`)

| Nr. | Prüfdaten | Erwartet | Begründung |
|---|---|---|---|
| TP-1.1 | `tests/step/T02_…` (klein) | `pruefprofil.shapefix = vollständig`, `ausgelassen = []`, `leser = STEPCAFControl`, `rueckfall = false` | Normalfall |
| TP-1.2 | erzeugte 21-MB-Datei (Generator: Vierkantrohr mit Bohrungen, Größe über Bohrungszahl) | Profil gibt den **tatsächlich** zurückgelesenen Zustand wieder (heute: `vollständig`, A-2026-002 B1-1) | kein Wunsch-Status |
| TP-1.3 | Leser mit erzwungenem Rückfall (Monkeypatch `_caf_uebertragen → None`) | `rueckfall = true`, `leser = STEPControl`, Hinweis vorhanden | B1-4 |
| TP-1.4 | künstlicher Katalog mit 5.001 Kanten (Rohr mit vielen Bohrungen oder Monkeypatch `MAX_KANTEN_2D3D = 3` an C01) | `pruefumfang = eingeschränkt`, Code `kurve_2d3d_ausgelassen`; `kanten_zeilen` nicht grün; `kante_ungeprueft` nennt den Grund | B2-4 |
| TP-1.5 | P08 offene Schale, G01 facettiert | bestehender Status unverändert; G01 `einschraenkungen` enthält `netzbegrenzt` | keine Statusänderung |
| TP-1.6 | alle Prüf-STEPs | `status`, `pruefstatus`, Messwerte bitgleich (Benchmark-Vergleich) | Leitsatz 1 |
| TP-1.7 | Lese-Zwischenspeicher an, zweimal lesen | Profil auch aus dem Speicher vollständig; `LESER_STAND` erhöht (Prüfsummentest `test_cad_kern_3_2411` angepasst) | B1-5 |
| TP-1.8 | Importanalyse offscreen (wie `test_cad_importkern_2411`) | Kopfzeile nennt Lesemodus; Statusspalte zeigt Zusatz „eingeschränkt geprüft“ | Darstellung |

### Paket 1b – Schnellmodus (nur nach Freigabe F1)

| Nr. | Prüfdaten | Erwartet |
|---|---|---|
| TP-1b.1 | erzeugte 21-MB-Datei | nach `TransferRoots`: 54 Parameter, beide Schalter `0`, übrige 52 = Standard (Vergleich mit Leser ohne Schnellmodus) |
| TP-1b.2 | dieselbe Datei, Rückfall-Leser | gleicher Modus wie der Baugruppenleser |
| TP-1b.3 | Messung saubere große Datei: Modus an vs. aus | Messwerte bitgleich (V2: Körper gleich) |
| TP-1b.4 | erzeugte große Datei mit Selbstüberschneidung (Draht mit kreuzender Kante, wie P07, aufgeblasen auf 21 MB durch zusätzliche Körper) | Unterschied wird **erkannt und angezeigt** (Status/Einschränkung), nicht still |
| TP-1b.5 | Vorschau (`step_vorschau3d`) | gleicher Modus, Schlüssel ändert sich |
| TP-1b.6 | Abnahme mit 2–3 echten großen Dateien von Patrick (eigene Phase) | Messwerte und Zeit dokumentiert |

### Paket 2 – Heilungsprotokoll (tests/test_step_herkunft.py (neu))

| Nr. | Prüfdaten | Erwartet |
|---|---|---|
| TP-2.1 | P04 Genauigkeit 0,05 mm | `herkunft.datei_genauigkeit_mm = 0,05`, Status unsicher wie heute |
| TP-2.2 | P06 verdrehte Fläche | `reparatur.schritte` nicht leer (ShapeFix-Status), Klasse 1 wie heute |
| TP-2.3 | P08 offen | `gemessen_mit = gelesen`, Klasse 3 wie heute |
| TP-2.4 | Flächenmodell-Prüfteil (genäht) | `naehen` mit Nähtoleranz 0,01 mm und Flächenzahl |
| TP-2.5 | beliebiges B-Rep | `protokoll_umfang = Endzustand` (bis F5 entschieden) und Text sagt das |
| TP-2.6 | `Interface_Static`/Leser | `parameter.maxprecision_mode = Preferred` wird angezeigt |
| TP-2.7 (P2b) | künstliche Reparatur, die eine Bohrung Ø 2 um 0,05 mm verschiebt, Hülle gleich | `reparatur.lokal ≥ 0,05`, Klasse ≠ 1 |

### Paket 3 – Kurvenprüfung (tests/test_kurven_nachweis.py (neu), Erweiterung `tests/test_kantenkatalog.py`)

| Nr. | Prüfdaten | Erwartet | Grenzwert / Begründung |
|---|---|---|---|
| TP-3.1 | V3: Gerade + Flächenkurve mit Beule 0,05 mm bei u = 2,27 | `abw_2d3d ≥ 0,049`, `nachweis = exakt`, Kante unter „Warnung“ | Beule muss gefunden werden; 0,049 = Beule − 2 % |
| TP-3.2 | dieselbe Kante ohne Beule | `abw_2d3d ≤ 1e-6` | kein Fehlalarm |
| TP-3.3 | Beulen an 20 zufälligen Stellen (Seed 2026002), Höhe 0,02 mm, Breite 0,5 mm | jede gefunden (≥ 0,0195) | Lageunabhängigkeit der Suche |
| TP-3.4 | Kurven-Prüfsatz C01–C11, T09, T13 | Werte ≤ heutige Werte + 1e-6 oder höher mit Begründung; Messwerte bitgleich | Regressionsvergleich |
| TP-3.5 | periodische Kurve (Kreis voll, Naht C11), beschnittene Kurve (C09), rationaler B-Spline | `nachweis = exakt`, kein `fehlgeschlagen` | Sonderfälle 3.2/4 |
| TP-3.6 | B-Spline mit C0-Knoten (Knick) und kurzem Abschnitt 0,1 mm | Maximum am Knoten gefunden | Spline-Knoten |
| TP-3.7 | `abw_linie` an Kreis Ø 100 mit abw 0,5 | ≥ heutiger Wert, ≤ analytischer Wert r(1 − cos(Δφ/2)) + 0,0087 + 1e-6 | analytische Obergrenze |
| TP-3.8 | Zeitbudget 0,001 s erzwingen | Modellkanten `stichprobe`, Schnittkanten `exakt`, Einschränkung gemeldet | nie still |
| TP-3.9 | Laufzeit Prüfbasis | Gesamtzeit Kantenkatalog dokumentiert; Ziel < +10 % Gesamtmessung | Performance |
| TP-3.10 (P3b) | Rohr > 5.000 Kanten | Schnittkanten geprüft, Modellkanten `keine` mit Einschränkung | 5.000-Grenze |

### Paket 4 – Viewer (tests/test_kanten_anzeige.py (neu))

| Nr. | Prüfdaten | Erwartet |
|---|---|---|
| TP-4.1 | V4-Wendel r 5, P 1,5, L 100, abw 0,02 | `abw_anzeige ≤ 0,02 + 0,0087`, `reduziert = false` (≤ 2.000 Punkte) |
| TP-4.2 | Wendel L 1.000 (über 2.000 Punkte nötig) | `reduziert = true`, `abw_anzeige` gemessen und > abw, Kante in „Kanten mit Warnung“ |
| TP-4.3 | B-Spline mit Knick (C0) | Knickpunkt im Zug enthalten |
| TP-4.4 | alle Prüf-STEPs | `netz["l"]` bitgleich; `ka[].z` für Kanten ≤ 400 Punkte bitgleich zu heute |
| TP-4.5 | Kennung | jede Linie `kante:<nr>` = Katalogindex (wie `test_step_viewer`) |
| TP-4.6 | Inspektor | Zeile „Darstellung: höchstens x mm neben der exakten Kurve“ |
| TP-4.7 | Schneidfolge eines Prüfangebots | unverändert (`test_regression_ergebnisse`) |

### Paket 5 – Endenerkennung

Ergebnis 03.12.2026 (E01–E14 + S03/S07/S08/T09, je 7 Lagen bis 10⁶ mm verschoben, 126 Lagen): alle grün, keine
Endenkorrektur (P5b) nötig. Der Querschnittswechsel E10 wird als Drehteil erkannt, nicht als Rohrprofil.

#### Testfälle (tests/test_step_enden_grenzfaelle.py, Generator tests/erzeuge_enden_grenzfaelle.py)

Neue Prüfteile (Sollwerte aus der Konstruktion: Länge, Endform, Gehrung, Schnittlänge je Ende, Konturen, Ende A):

| Nr. | Teil | Sollwerte / Erwartung |
|---|---|---|
| TP-5.1 | QR40×3, L 1000, beide Enden Gehrung 30°, Flächen gleich (symmetrisch) | Ende A stabil in allen Lagen (Schwerpunkt-/Datei-Regel), Maße gleich |
| TP-5.2 | wie 5.1, ein Ende 30,0°, anderes 30,05° (Flächen innerhalb 1e-4) | Ende A in allen Lagen gleich **oder** Vertrauen „unsicher“ (nach P5b); Maße gleich |
| TP-5.3 | zwei verschiedene komplexe Enden (Sattel R30 / Fischmaul R24; umgesetzt an RR 42,4×2, weil R24 an RR 48,3 Grate stehen ließe) | Ende A = größere Endfläche, alle Lagen gleich |
| TP-5.4 | sehr kurz: RR42×2, L 20 mit Gehrung 45° | Länge, Endform korrekt; nicht „nicht messbar“ |
| TP-5.5 | sehr kurzer Endabschnitt: Ausklinkung 2 mm tief | gehört zu Ende A |
| TP-5.6 | Gehrung 0,5° und 1° | als Gehrung mit Winkel ± 0,05°; Schnittlänge Soll aus Konstruktion |
| TP-5.7 | steile Gehrung am RR (umgesetzt mit 80° an RR 60,3: Schnitt 342 mm lang; 89,5° ergäbe einen Schnitt über 6,9 m) | Endform plausibel oder „prüfen“, nie falscher Winkel ohne Hinweis |
| TP-5.8 | zwei Schnittflächen 0,03 mm und 0,08 mm vom Ende | Zuordnung nach `ENDE_A_TOL` = 0,05 dokumentiert, Lagen gleich |
| TP-5.9 | Sattel + Gehrung, Fischmaul + Bohrung + Langloch, Fase am Ende, zweiachsige Schräge | wie S03/S08/T09/S07, zusätzlich in festen Lagen |
| TP-5.10 | Kegelrohr, Rohr mit Querschnittswechsel (Absatz) | nie „plausibel“, Hinweis |
| TP-5.11 | L-, T-, IPE-Profil, Flachoval mit Gehrung | Endform und Ende A je Lage gleich |

Lagen je Teil:

- fest: Drehung 90°/180°/270° um X, Y, Z; Drehung 180° um die Teilachse (Spiegel A↔B); Drehung 45° um (1, 1, 1);
- zufällig: 3 Lagen, `random.Random(2026002)`;
- Verschiebung: (0,0,0), (1e5, −1e5, 1e5), (1e6, 0, 0) mm.

Verglichen wie `kennung()` in `test_step_enden_lage.py` (Länge 0,05 mm, Schneidweg/Schnittlänge 0,1 mm, Gehrung
0,1°), zusätzlich Schneidweg je Ende und Ende-A-Form explizit gegen den Sollwert. Ende-A/B-Zuordnung der bestehenden
48 Prüf-STEPs des Lagetests muss gleich bleiben (Regression).

## 3. Grenzwerte mit Begründung

| Wert | Grenze | Begründung |
|---|---|---|
| Messwerte (Benchmark-Vergleich) | 0 (bitgleich) | Leitsatz 1, AGENTS.md 3 |
| Länge in Lagetests | 0,05 mm | wie bestehender Lagetest; Rundung der Messung |
| Schneidweg/Schnittlänge in Lagetests | 0,1 mm | wie bestehender Lagetest |
| 3D/2D-Warnung | 0,01 mm | = Messgenauigkeit `TOL_NORMAL`, unverändert |
| Linienzug-Warnung | 0,05 mm | unverändert (`WARN_LINIE`) |
| Anzeige-Abweichung | `abw` + 0,0087 mm | Vorgabe des Netzes + Rundung auf 0,01 mm |
| Beulen-Nachweis | 98 % der Beulenhöhe | Optimierer konvergiert numerisch, nicht exakt |
| Laufzeit P1 | < 1 % | nur Zurücklesen von Parametern |
| Laufzeit P3 | < 10 % der Gesamtmessung, Budget 2 s je Körper | Vorschlag, Freigabe |

## 4. Benchmark-Matrix

Werkzeug: `werkzeuge/step_benchmark.py lauf … --wdh 3 --prozesse 1` (reproduzierbar) und zusätzlich `--prozesse 0`
(wie Programm). Je Lauf: Hardware (CPU, Kerne, RAM), Betriebssystem, OCP-/OCCT-Version (`_ocp_version`), kalter Lauf
(Lese-Zwischenspeicher leer) und warmer Lauf getrennt; p50/p95/p99 über die Wiederholungen und Dateien der Klasse;
Zeit je Phase (`phasen`: lesen, übertragen, nähen, Struktur, messen, prüfen), Spitzenspeicher, Kanten/Flächen/Körper,
Prüfstatus und Messwertvergleich.

| Klasse | Prüfdaten | Anmerkung |
|---|---|---|
| 1 kleines Einzelteil | `tests/step/T02_RR42-4x2_L860_Bohrung.step`, C01 | Basis |
| 2 großes Einzelteil | erzeugt: QR100×4, 6.000 mm, 500 Konturen | Messung lang, Datei < 20 MB |
| 3 Baugruppe viele Instanzen | `tests/step_importengine/I05_Baugruppe_48Teile.step`, R10 | Instanzen/Struktur |
| 4 sehr viele Kanten | erzeugt: Rohr mit 2.000 Bohrungen | Kantenkatalog |
| 5 viele kleine Konturen | `R11_QR100x3_viele_Merkmale`, erzeugt 1.000 × Ø3 | Konturen |
| 6 wenige komplexe Freiformkonturen | C06, C07, C08, R01/R02 Freiform | exakte Kurvenprüfung |
| 7 Datei ≥ 20 MB | erzeugt (V2, 26 MB) | Schnellmodus |
| 8 > 5.000 Kanten | erzeugt (V2 hat 18.018 Kanten) | 5.000-Grenze |

Messpunkte je Paket: vor dem Paket (Stand `main`) und nach dem Paket auf **demselben Rechner**. Ergebnis als
`docs/entwicklung/KI_BERICHTE/PERFORMANCE/L-2026-00x_….md`. Auffällige Laufzeit (> +10 %): Profil mit `cProfile` bzw.
`py-spy`, Befund im Bericht.

Windows-Messung (Arbeitsplatz-PC) gehört zur Abnahmephase durch Patrick; Cloud-Messungen sind nur relativ vergleichbar.

## 5. Regressionserwartungen

| Paket | Messwerte | Prüfwerte / Status | Anzeige |
|---|---|---|---|
| P1 | bitgleich | Status gleich, neue Felder | neue Texte |
| P1b a | bitgleich | Profil „vollständig“ | – |
| P1b b/c | Dateien ≥ 20 MB können abweichen → jede Abweichung mit Datei, Feld, Ursache | Profil „beschleunigt“ | – |
| P2 | bitgleich | neue Felder | Protokoll länger |
| P2b | nur Körper mit gescheiterter Messung + Reparatur können „nicht messbar“ werden | Klasse kann sinken | – |
| P3 | bitgleich | `abw_2d3d`, `abw_linie` ≥ heute | mehr Warnungen möglich |
| P4 | bitgleich, `l` bitgleich | – | Ebene „Alle Kanten“ genauer |
| P5 | keine | keine | keine |

## 6. Abnahmekriterien

Je Paket:

1. Alle Testfälle des Pakets grün, bestehende Tests grün (Liste Abschnitt 1), `ruff check programm tests werkzeuge
   anleitung` ohne Befund.
2. Benchmark-Vergleich: keine unerklärte Abweichung; jede erlaubte Abweichung einzeln mit Datei, Feld, alt/neu, Ursache.
3. Laufzeit gemessen und im PR genannt.
4. Anleitung angepasst (oder begründet), Version main + 1, `neuerungen.py`.
5. Vorher-Nachher-Bilder für sichtbare Änderungen (Importanalyse, Viewer).
6. Copilot-Review bearbeitet; Merge nur mit Patricks Freigabe.

Für die ganze Härtung zusätzlich: Abnahmephase mit echten Dateien (F6), getrennt freigegeben.
