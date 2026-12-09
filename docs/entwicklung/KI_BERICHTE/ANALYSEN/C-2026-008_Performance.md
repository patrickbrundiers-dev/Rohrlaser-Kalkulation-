# C-2026-008 Performancebericht

Messung 08.12.2026 auf dem Prüfstand 7a8745bd (0.9.680), Linux-Container mit 4 Kernen (wie Baseline 05.12.),
PostgreSQL 16 lokal, jeweils allein auf dem Rechner (keine Parallellast). Rohdaten:
[docs/system-audit/messung_2026-12-08/](../../../system-audit/messung_2026-12-08/). Baseline:
[messung_2026-12-05](../../../system-audit/messung_2026-12-05/).

Wiederholen: `runuser -u nobody -- env HOME=/tmp ROHRLASER_PG_BIN=/usr/lib/postgresql/16/bin python3 …` mit den unten
genannten Aufrufen (initdb verweigert root).

## 1. Mehrplatz-Last (A10-01)

`python3 werkzeuge/last_messung.py --angebote 10000 --benutzer 1,5,10,25 --json last.json` (Aufbau der Ausgangs-DB
246 s, gesamt 534 s). Je Zelle Median / P95 in ms, in Klammern 05.12.

| Benutzer | Dauer s | Liste | Suche | Öffnen | Ändern | **Neu** | Fehler | Doppelte |
|---|---|---|---|---|---|---|---|---|
| 1 | 2,39 (2,39) | 146 / 153 (161 / 184) | 269 / 281 (254 / 267) | 1,5 / 3,5 | 4,1 / 6,9 | 54 / 71 (53 / 68) | 0 | 0 |
| 5 | 4,08 (5,12) | 170 / 351 (231 / 439) | 223 / 293 (268 / 410) | 1,8 / 37 | 8,6 / 89 | 141 / 300 (211 / 446) | 0 | 0 |
| 10 | 9,74 (9,30) | 333 / 891 (259 / 720) | 331 / 642 (260 / 383) | 10,6 / 71 | 44 / 153 | 717 / 1.143 (802 / 1.101) | 0 | 0 |
| 25 | 24,32 (28,26) | 330 / 2.416 (384 / 2.333) | 319 / 1.099 (330 / 1.083) | 13 / 244 | 84 / 465 | **2.719 / 5.288 (3.372 / 6.866)** | 0 | 0 |

Abgleich über gemeinsamen Ordner (Median ms): 1 PC 167, 5 PCs 488, 10 PCs 544, 25 PCs 812; überall gleicher Stand,
alle Feldänderungen angekommen, 0 doppelte Nummern; Konflikte 3 (10 PCs) bzw. 18 (25 PCs) erkannt.

**Bewertung:** A10-01 besteht weiter (C8-06). Korrekt, aber „Neu“ bei 25 gleichzeitigen Benutzern im Median 2,7 s.
Unterschiede zum 05.12. von ±20 % liegen im Rahmen der Streuung (gleiche Codebasis der Nummernvergabe).

### Paket 6a/6b (09.12.2026): Nummernvergabe

Profil (6a, [nummern_profil.py](C-2026-008_proben/nummern_profil.py), 10.000 Angebote, ein Benutzer): `angebot_neu`
26,6 ms im Median, davon zweimal `neue_nummer` je ~10 ms; `hoechster_lokal` las jedes Mal alle Nummern und prüfte sie in
Python (50 Anlagen = 1 Mio. Aufrufe von `zaehler`). Unter der Sperre der Nummernvergabe warten alle anderen so lange.

Änderung (6b): die Datenbank sucht das Maximum selbst (gleiche Regel wie `zaehler`, Test `test_nummern_hoechste` mit
Fassungen, vorläufigen, alten und kaputten Nummern), und mit Sperre sucht nur noch die Transaktion die Nummer (der erste,
umsonst gemachte Aufruf entfällt). Nach der Änderung `angebot_neu` 21 ms.

Lastmessung `--nur a` alt (main 0.9.682) und neu, derselbe Container, direkt nacheinander. Median / P95 „Neu“ in ms:

| Benutzer | alt | neu | Doppelte | Fehler |
|---|---|---|---|---|
| 1 | 37 / 43 | 23 / 29 | 0 | 0 |
| 5 | 226 / 326 | 62 / 194 | 0 | 0 |
| 10 | 644 / 932 | 530 / 753 | 0 | 0 |
| 25 | 2.386 / 5.161 | **1.901 / 3.703** | 0 | 0 |

**Bewertung:** besser (25 Benutzer Median −20 %, P95 −28 %), keine doppelten Nummern, aber das Ziel „Median < 1 s bei
25“ ist **nicht erreicht**. Der Rest ist Warten auf die Sperre (jede Anlage hält sie ~10–15 ms) bei 25 Prozessen auf
4 Kernen. Weiter ginge es nur mit einem eigenen Zähler bzw. Index für die Nummern (Schemaänderung, Hochrisiko) – das
gehört zu A10-01, das nach E-04 bis zum Serverbetrieb mit vielen Plätzen zurückgestellt ist.

## 2. Rechnen (Optimieren, Kalkulation, Staffeln, Maschinenvergleich)

`python3 werkzeuge/mit_pg.py -- python3 werkzeuge/rechen_benchmark.py lauf <baum> rechen.json`, Vergleich:
[rechen_vergleich.md](../../../system-audit/messung_2026-12-08/rechen_vergleich.md). Auszug (Median s, alt → neu, RAM MB neu):

| Messung | S (5 Pos.) | M (50) | L (200) | XL (500 Pos., 5.224 Teile) | bitgleich |
|---|---|---|---|---|---|
| Optimieren kalt | 0,00 → 0,00 | 0,03 → 0,04 | 0,45 → 0,44 | 5,87 → 5,37 (P95 5,48) | ja |
| Optimieren kalt, ein Prozess | 0,00 → 0,00 | 0,03 → 0,04 | 0,69 → 0,60 | 8,72 → 9,52 | ja |
| Optimieren warm | 0,00 | 0,02 | 0,10 → 0,06 | 0,18 → 0,17 | ja |
| Kalkulation kalt | 0,02 → 0,01 | 0,06 | 0,29 → 0,26 | 0,64 → 0,66 (144 → 137 MB) | ja |
| Kalkulation warm | 0,00 | 0,01 | 0,03 | 0,07 | ja |
| Staffeln kalt | 0,08 → 0,12 | 0,29 → 0,26 | 1,05 → 1,04 | – | **nein (erwartet, C-2026-005)** |
| Maschinenvergleich kalt | 0,04 → 0,05 | 0,30 → 0,27 | 1,90 → 1,70 | – | ja |

Kein Tempoverlust außerhalb der Streuung; alle Ergebnisse außer Staffeln bitgleich. Staffeln: das Ergebnis enthält seit
C-2026-005 P4–P6 zusätzliche Angaben (S-Kennung, Fracht je Stufe), daher anderer Fingerabdruck – neue Baseline ist
`messung_2026-12-08/rechen.json` (C8-16). Staffeln/Maschinenvergleich laufen standardmäßig nur einmal (`--wdh-lang 1`),
P95 dort ohne Aussage.

## 3. Nesting

`python3 werkzeuge/nesting_benchmark.py lauf nesting.json --baum <baum>`, Vergleich:
[nesting_vergleich.md](../../../system-audit/messung_2026-12-08/nesting_vergleich.md).

| Fall | Lieferlängen | s alt → neu | Stangen | eingekauft m |
|---|---|---|---|---|
| 10 Teile | 6 m | 0,00 → 0,01 | 5 → 5 | 30 → 30 |
| 100 Teile | 6/12 m | 0,09 → 0,09 | 16 → 16 | 186 → 186 |
| 500 Teile | 6 m | 0,36 → 0,44 | 144 → 144 | 864 → 864 |
| 500 Teile | 6/12 m | 1,36 → 1,29 | 71 → 71 | 852 → 852 |
| Baugruppe 6 Abmessungen | 6/12 m | 2,44 → 2,54 | 145 → 145 | 1.728 → 1.728 |

Ergebnisse identisch, Zeiten im Rahmen der Streuung.

## 4. Programm (Einzelplatz, 10.000 Angebote)

`python3 werkzeuge/programm_messung.py --angebote 10000 --nur postgres --json programm.json` (223 s), ms, alt → neu:

| Vorgang | 05.12. | 08.12. |
|---|---|---|
| Öffnen (neue DB) | 243 | 159 |
| Anlegen je Angebot | 24,6 | 21,4 |
| Öffnen (10.000) | 190 | 178 |
| Liste | 137 | 126 |
| Suche | 181 | 194 |
| Angebot mit 5 / 50 Pos. öffnen | 1,1 / 1,4 | 1,2 / 1,9 |
| Zelle ändern | 1,4 | 1,4 |
| Kopieren 50 Pos. | 119 | 97 |
| Sicherung | 1.784 | 1.882 |

Einzelwerte (je ein Lauf), daher kein P95; Unterschiede in der Streuung.

## 5. STEP-Import (Referenz- und Kontur-STEPs, 28 Dateien)

**a) Mit den Vorgaben des Programms** (`--wie-programm`: Abwicklungskern an, Enden aus der Geometrie) – das ist die
Produkt-Baseline (Rohdaten `step_programm_kalt.json`/`step_programm_warm.json`):

| Lauf | Summe s | Median je Datei s | P95 s | Max s | RAM-Spitze |
|---|---|---|---|---|---|
| kalt | 43,2 | 1,3 | 2,9 | 3,2 (REF15 U50x30x3) | 286 MB |
| warm | 42,6 | 1,3 | 3,0 | 3,1 | 286 MB |

`vergleich kalt warm`: 28 gleich, 0 anders.

**b) Ohne Programmvorgaben** (alter Abwicklungspfad, dateibasierte Enden; Copilot-Review #857 – nicht als
Produkt-Baseline verwenden): `python3 werkzeuge/step_benchmark.py lauf <baum> <ziel> tests/step_referenz tests/step_konturen`, zweimal
nacheinander („kalt“ = erster Lauf nach Start, „warm“ = zweiter Lauf, Dateicache des Systems gefüllt; das Programm
selbst hat zwischen den Läufen keinen Ergebnis-Cache benutzt).

| Lauf | Summe s | Median je Datei s | P95 s | Max s | RAM-Spitze |
|---|---|---|---|---|---|
| kalt | 81,3 | 1,4 | 13,6 | 15,8 (K08 U80x40x4 gedreht) | 299 MB |
| warm | 89,1 | 1,5 | 16,1 | 17,3 (K08) | 299 MB |

`step_benchmark vergleich kalt warm`: **28 gleich, 0 anders, 0 fehlen** (Messwerte bitgleich). Ausreißer sind die
U-Profile K06–K08 (11–17 s gegenüber 1,5 s Median) – nur im alten Pfad; mit den Programmvorgaben höchstens 3,2 s.
Die RAM-Angabe ist die Spitze des Messprozesses über den ganzen Lauf.

## 6. Testsuite-Laufzeit

767 Tests in 2.622 s (Summe 10.227 s, 4 parallel). Langsamste: `test_anleitung` 547 s, `test_kantteile_vielfalt`
187 s, `test_offenes_rohr` 177 s, `test_layout_rundgang` 171 s, `test_step_messung_robust` 164 s. Laut Gedächtnis
liegt die CI-Teil-1-Dauer nahe der 30-Minuten-Grenze – ein Engpass für künftige Tests.

## 7. Nicht gemessen

Windows-Zeiten, Serverbetrieb mit mehreren PCs, Programmstart mit Oberfläche, Speicherverbrauch der Oberfläche über
lange Sitzungen.
