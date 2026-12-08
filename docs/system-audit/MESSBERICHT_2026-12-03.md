# Systemaudit A-2026-008 – Messbericht Paket E (03.12.2026)

> **Ältere Baseline** (gekennzeichnet am 05.12.2026, A-2026-010, Befund A9-16): gemessen auf 0.9.629. Für Vergleiche ab 0.9.652 gilt die neue Messung im Befundregister A-2026-010.

Stand: `main` mit 0.9.629 (nach #784), gemessen im Linux-Container (4 Kerne, Python 3.13, PostgreSQL 16, Qt offscreen),
nur erzeugte Testdaten. Ziel laut Maßnahmenplan: Messreihe mit Median/P95 als Ausgangswert für künftige Änderungen,
Fingerabdrücke für den Bitgleich-Vergleich. Es wurde **nichts optimiert** (Nicht-Ziel: keine Optimierung ohne Messung).
Rohdaten liegen in [`messung_2026-12-03/`](messung_2026-12-03/).

Wiederholen (als Nicht-root-Benutzer, PostgreSQL über `werkzeuge/mit_pg.py`):

```
python3 werkzeuge/mit_pg.py -- python3 werkzeuge/rechen_benchmark.py lauf . rechen.json --wdh 3 --wdh-lang 3
python3 werkzeuge/nesting_benchmark.py lauf nesting.json --wdh 3
python3 werkzeuge/step_benchmark.py lauf . step.json tests/step --wdh 3      (dazu suite … --bericht)
python3 werkzeuge/programm_messung.py --angebote 10000 --nur postgres --json programm.json
python3 werkzeuge/last_messung.py --angebote 10000 --benutzer 1,5,10,25 --nur a --json last.json
```

Ein neuer Stand wird mit `rechen_benchmark.py vergleich alt.json neu.json` bzw. `nesting_benchmark.py vergleich` gegen
diese Dateien geprüft (gleicher Fingerabdruck = bitgleiches Ergebnis).

## Ergebnis in Kürze

- **Kalkulation**: 500 Positionen / 5.224 Teile: Optimieren kalt 5,5 s (P95 5,6 s), Kalkulation kalt 0,62 s, warm
  0,07 s. 200 Positionen: Optimieren 0,43 s, Kalkulation 0,25 s. Kalt, warm und „ein Prozess“ liefern je Größe
  denselben Fingerabdruck (bitgleich).
- **Nesting**: bis 500 Teile unter 1,6 s, Baugruppe mit 6 Abmessungen (über 1.000 Teile) 2,4 s mit 6/12-m-Längen.
- **STEP-Messung**: kleine Dateien (bis 1 MB, 1 Körper) 1,2–2,4 s, Baugruppe 48 Teile (2,6 MB) 5,8 s, alle ohne Fehler.
  Größte Arbeitsspeicher-Spitze 294 MB.
- **Datenbank mit 10.000 Angeboten** (ein Benutzer): Angebotsliste 118 ms, Suche 180 ms, Angebot öffnen 1–2 ms,
  Zelle ändern 2 ms, Kopieren (50 Positionen) 116 ms, Sicherung 1,7 s. Liste und Suche wachsen linear mit der Zahl der
  Angebote (bekannter Punkt D-02 aus SOFTWARE_AUDIT_2611: 3.000 Angebote 31/48 ms; 19.11.: 2.000 Angebote 23/8 ms).
- **Gleichzeitig auf einer Datenbank** (5/10/25 Benutzer): Liste P95 0,56/0,71/2,0 s, Ändern P95 93/130/642 ms.
  **Befund E-1** siehe unten.

## Befund E-1 – „Neues Angebot“ scheitert bei gleichzeitigem Anlegen auf einer Datenbank

| Benutzer | „Neu“ erfolgreich | „Neu“ mit Fehler „Angebotsnummer … gibt es schon“ | doppelte Nummern |
|---:|---:|---:|---:|
| 1 | 4 | 0 | 0 |
| 5 | 14 | 6 | 0 |
| 10 | 22 | 18 | 0 |
| 25 | 15 | 85 | 0 |

Am 19.11. (2.000 Angebote) war es 1 von 99 bei 25 Benutzern. Es wird nie etwas doppelt gespeichert, aber der Benutzer
bekommt eine Fehlermeldung und muss neu anlegen. Betroffen ist der Weg `Datenbank.angebot_neu` mit lokaler
Nummernvergabe (`nummern.neue_nummer` ohne Server, ohne gemeinsamen Ordner), also mehrere Fenster bzw. Prozesse auf
derselben Datenbank. Der Serverbetrieb vergibt Nummern in einer Transaktion am Server (`server_betrieb.nummer_vergeben`)
und ist von dieser Messung nicht erfasst; der Server-Lasttest (`server_last`) läuft in `test_server_last` grün.
**Priorität P3** (im Betrieb selten: je PC eine Datenbank). Ursache: Nummernvergabe max+1 ohne Sperre; behoben in
#814 (Zeilensperre auf `letzte_angebotsnummer`, Test mit 25 gleichzeitigen Neu-Anlagen, 100 von 100 erfolgreich).

## 1. Rechenkern (Optimieren, Kalkulation, Staffeln, Maschinenvergleich)

Testangebote S/M/L/XL aus `tests/testangebote_gross.py`. Spalte „Läufe“ = tatsächliche Zahl der Messungen: mit `--wdh 3` je 3 Läufe, XL nur 2 (`wdh - 1`), Staffeln und Maschinenvergleich 1 (`--wdh-lang` blieb beim Standard 1). Bei 1–2 Läufen sind Median/P95 nur Einzelwerte, keine belastbare Streuung.

| Messung | Größe | Positionen | Teile | Läufe | Median s | P95 s | max s | Fingerabdruck |
|---|---|---:|---:|---:|---:|---:|---:|---|
| Optimieren kalt | S | 5 | 24 | 3 | 0.003 | 0.018 | 0.020 | `70015756597ec0a2` |
| Optimieren kalt, ein Prozess | S | 5 | 24 | 3 | 0.003 | 0.003 | 0.003 | `70015756597ec0a2` |
| Optimieren warm | S | 5 | 24 | 3 | 0.002 | 0.002 | 0.002 | `70015756597ec0a2` |
| Kalkulation kalt | S | 5 | 24 | 3 | 0.012 | 0.065 | 0.071 | `f51a1f55b858a064` |
| Kalkulation warm | S | 5 | 24 | 3 | 0.001 | 0.001 | 0.001 | `f51a1f55b858a064` |
| Stangenwerte kalt | S | 5 | 24 | 3 | 0.000 | 0.000 | 0.000 | `03cd4e82fe8841b0` |
| Staffeln kalt | S | 5 | 24 | 1 | 0.099 | 0.099 | 0.099 | `c5f1ad4bac190281` |
| Maschinenvergleich kalt | S | 5 | 24 | 1 | 0.044 | 0.044 | 0.044 | `3cedceb6c2baed29` |
| Optimieren kalt | M | 50 | 504 | 3 | 0.037 | 0.047 | 0.048 | `af2fdc0e5a3834f5` |
| Optimieren kalt, ein Prozess | M | 50 | 504 | 3 | 0.029 | 0.030 | 0.030 | `af2fdc0e5a3834f5` |
| Optimieren warm | M | 50 | 504 | 3 | 0.015 | 0.016 | 0.016 | `af2fdc0e5a3834f5` |
| Kalkulation kalt | M | 50 | 504 | 3 | 0.066 | 0.066 | 0.066 | `c56e6451a8e36d5a` |
| Kalkulation warm | M | 50 | 504 | 3 | 0.007 | 0.009 | 0.009 | `c56e6451a8e36d5a` |
| Stangenwerte kalt | M | 50 | 504 | 3 | 0.001 | 0.002 | 0.002 | `619da33fa60c7536` |
| Staffeln kalt | M | 50 | 504 | 1 | 0.278 | 0.278 | 0.278 | `58376896af7c22a0` |
| Maschinenvergleich kalt | M | 50 | 504 | 1 | 0.290 | 0.290 | 0.290 | `fbac215127b3119c` |
| Optimieren kalt | L | 200 | 2091 | 3 | 0.435 | 0.437 | 0.437 | `78728d86ea706be3` |
| Optimieren kalt, ein Prozess | L | 200 | 2091 | 3 | 0.693 | 0.772 | 0.781 | `78728d86ea706be3` |
| Optimieren warm | L | 200 | 2091 | 3 | 0.063 | 0.063 | 0.063 | `78728d86ea706be3` |
| Kalkulation kalt | L | 200 | 2091 | 3 | 0.254 | 0.254 | 0.254 | `e0e8e4d17a9b2497` |
| Kalkulation warm | L | 200 | 2091 | 3 | 0.032 | 0.032 | 0.032 | `e0e8e4d17a9b2497` |
| Stangenwerte kalt | L | 200 | 2091 | 3 | 0.003 | 0.003 | 0.003 | `7a41d7d464dd6dea` |
| Staffeln kalt | L | 200 | 2091 | 1 | 0.938 | 0.938 | 0.938 | `53492a936bf01548` |
| Maschinenvergleich kalt | L | 200 | 2091 | 1 | 1.662 | 1.662 | 1.662 | `2c1b31ce0b16183b` |
| Optimieren kalt | XL | 500 | 5224 | 2 | 5.494 | 5.625 | 5.639 | `f24c742c2a5a80b7` |
| Optimieren kalt, ein Prozess | XL | 500 | 5224 | 2 | 8.424 | 8.449 | 8.452 | `f24c742c2a5a80b7` |
| Optimieren warm | XL | 500 | 5224 | 2 | 0.145 | 0.145 | 0.145 | `f24c742c2a5a80b7` |
| Kalkulation kalt | XL | 500 | 5224 | 2 | 0.617 | 0.628 | 0.629 | `239f401c07950859` |
| Kalkulation warm | XL | 500 | 5224 | 2 | 0.074 | 0.076 | 0.076 | `239f401c07950859` |
| Stangenwerte kalt | XL | 500 | 5224 | 2 | 0.007 | 0.007 | 0.007 | `c74c1d61c662a123` |

Staffeln und Maschinenvergleich misst das Werkzeug für XL nicht (zu lang für die Wiederholung).

## 2. Nesting (Stangenoptimierung)

Feste Zufallsteile, je 3 Läufe; Stangen und Ausnutzung der Strategie A, Untergrenze = Mindestbedarf / Nutzlänge 6 m.

| Fall | Teile | Abmessungen | Lieferlängen | Median s | Stangen (A) | Ausnutzung (A) | Untergrenze 6 m | Fingerabdruck |
|---|---:|---:|---|---:|---:|---:|---:|---|
| 10 Teile | 10 | 1 | 6 m | 0.004 | 5 | 74.1 % | 4 | `f073d85a50640c1e` |
| 10 Teile | 10 | 1 | 6/12 m | 0.003 | 2 | 92.7 % | 4 | `d1e0f04c51ed29b7` |
| 50 Teile | 50 | 1 | 6 m | 0.009 | 9 | 90.1 % | 9 | `f99bb91545a00ba4` |
| 50 Teile | 50 | 1 | 6/12 m | 0.029 | 5 | 90.1 % | 9 | `6031b297e9ced7b8` |
| 100 Teile | 100 | 1 | 6 m | 0.041 | 33 | 90.4 % | 31 | `6a690f288903d857` |
| 100 Teile | 100 | 1 | 6/12 m | 0.115 | 16 | 96.3 % | 31 | `70913ee4009ee610` |
| 500 Teile | 500 | 1 | 6 m | 0.437 | 144 | 97.0 % | 144 | `7eab28720de3002e` |
| 500 Teile | 500 | 1 | 6/12 m | 1.532 | 71 | 98.3 % | 144 | `83eae182b3a6cfbc` |
| Baugruppe 6 Abmessungen | 1200 | 6 | 6 m | 0.320 | 292 | 95.9 % | 291 | `4db78f610f45e58a` |
| Baugruppe 6 Abmessungen | 1200 | 6 | 6/12 m | 2.365 | 145 | 97.2 % | 291 | `8d0679b445881364` |

## 3. STEP-Messung

Je Datei 3 Läufe, eigener Messprozess wie STEP-Import.exe. Dauer = Median.


| Datei | Schema | MB | s | CPU | RAM MB | Körper | Normteile | Fehler | Treffer | STEP lesen | umwandeln/heilen | nähen | Struktur | Kopien suchen | Körper messen | Baugruppe auswerten |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| T06_QR40x3_L1000_Langloch.step | AP214 | 0.08 | 2.364 | 1.16 | 285.1 | 1 | 0 | 0 |  | 0.01 | 0.01 |  | 0.00 | 0.00 | 1.12 | 0.01 |
| T03_QR40x3_L2150_Bohrung.step | AP214 | 0.07 | 2.04 | 1.02 | 285.0 | 1 | 0 | 0 |  | 0.01 | 0.02 |  | 0.00 | 0.00 | 0.81 | 0.01 |
| T02_RR42-4x2_L860_Bohrung.step | AP214 | 0.1 | 1.53 | 1.01 | 286.0 | 1 | 0 | 0 |  | 0.01 | 0.01 |  | 0.00 | 0.00 | 0.45 | 0.00 |
| T07_QR40x3_L1000_Gewinde_Gravur.step | AP214 | 0.12 | 1.52 | 1.04 | 285.7 | 1 | 0 | 0 |  | 0.01 | 0.02 |  | 0.00 | 0.00 | 0.34 | 0.00 |
| T04_RE60x40x3_Gehrung.step | AP214 | 0.03 | 1.492 | 1.01 | 286.7 | 1 | 0 | 0 |  | 0.00 | 0.01 |  | 0.00 | 0.00 | 0.23 | 0.00 |
| T05_RR33-7x2-6_L500.step | AP214 | 0.01 | 1.303 | 1.0 | 286.0 | 1 | 0 | 0 |  | 0.00 | 0.00 |  | 0.00 | 0.00 | 0.20 | 0.00 |
| T01_RR42-4x2_L1250.step | AP214 | 0.01 | 1.242 | 1.01 | 287.0 | 1 | 0 | 0 |  | 0.00 | 0.00 |  | 0.00 | 0.00 | 0.24 | 0.00 |

|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| I05_Baugruppe_48Teile.step | AP214 | 2.61 | 5.841 | 2.34 | 293.6 | 48 | 0 | 0 |  | 0.15 | 0.34 |  | 0.00 | 0.00 |  |  |
| RP04_0106-35_2xD8_L700.step | AP214 | 1.47 | 5.575 | 1.15 | 285.8 | 1 | 0 | 0 |  | 0.09 | 0.18 |  | 0.00 | 0.00 | 3.91 | 0.01 |
| R08_Rahmen_4xRE80x40x3_Gehrung.step | AP242 | 0.3 | 4.417 | 1.81 | 286.2 | 4 | 0 | 0 |  | 0.02 | 0.04 |  | 0.00 | 0.00 |  |  |
| S03_Rahmen_geschweisst.step | AP214 | 0.21 | 2.333 | 1.31 | 287.4 | 6 | 0 | 0 |  | 0.02 | 0.04 |  | 0.00 | 0.00 |  |  |

Leere Spalten: Schritt kommt in dieser Datei nicht vor bzw. wird bei Baugruppen in Unterprozessen gemessen.
Eine Größenklasse über 10 MB gibt es in den Testdaten nicht; sie bleibt für echte Kundendateien offen (Patrick).

## 4. Datenbank mit 10.000 Angeboten (ein Benutzer, Median)

| Vorgang | ms |
|---|---:|
| Datenbank neu öffnen (Programmstart ohne Fenster) | 134.0 |
| Anlegen je Angebot (Aufbau) | 22.2 |
| Datenbank öffnen | 166.1 |
| Angebotsliste | 118.5 |
| Suche | 180.4 |
| Angebot öffnen, 5 Positionen | 1.2 |
| Angebot öffnen, 50 Positionen | 1.5 |
| Zelle ändern | 1.8 |
| Angebot kopieren, 50 Positionen | 116.0 |
| Sicherung | 1741.9 |

## 5. Gleichzeitig auf einer Datenbank (10.000 Angebote, je Benutzer 30 Vorgänge)

| Benutzer | Liste Median/P95 ms | Suche | Öffnen | Ändern | Neu | Fehler | doppelte Nummern |
|---:|---|---|---|---|---|---:|---:|
| 1 | 121 / 135 | 200 / 229 | 1 / 3 | 4 / 5 | 33 / 47 | 0 | 0 |
| 5 | 180 / 556 | 245 / 391 | 4 / 87 | 19 / 93 | 166 / 340 | 6 | 0 |
| 10 | 358 / 710 | 275 / 416 | 11 / 57 | 44 / 130 | 484 / 824 | 18 | 0 |
| 25 | 728 / 2018 | 468 / 857 | 45 / 291 | 185 / 642 | 1421 / 2021 | 85 | 0 |

## Nicht gemessen (nur unter Windows bzw. echter Umgebung)

Programmstart der Windows-exe bis Hauptfenster, Lasttest 10–25 Plätze gegen den zentralen Server über das Netz,
Installer/Dienst, Netzlaufwerk. Dafür gibt es die Abnahme-Checkliste `WINDOWS_ABNAHME_CHECKLISTE.md` (#804).
Bildschirm-Skalierung 125/150 % ist nur am PC prüfbar.
