# C-2026-008 Maßnahmenplan (Vorschlag, wartet auf Freigabe)

Grundlage: [Befundregister](C-2026-008_Befundregister.md). **Nichts davon ist umgesetzt.** Jedes Paket = eigener
kleiner PR (Entwurf) mit eigenem Test; Hochrisikobereiche (Kalkulationskern, STEP, Nummernvergabe, Datenbank-Sperren)
werden einzeln freigegeben. Merge je PR nur mit Patricks Freigabe.

## Entscheidungen für Patrick

| Nr. | Frage | Empfehlung |
|---|---|---|
| E-01 | Phase 1 freigeben (Pakete 1–4 jetzt, 5–9 einzeln später)? | ja |
| E-02 | Format im ERP-Export für Einmal-/Mindermengenbeträge bei Satz als Zeile: eigene Zeilen (wie PDF) oder in den Satzpreis einrechnen? | eigene Zeilen wie im PDF (Summe = PDF, nachvollziehbar) |
| E-03 | Satz mit ungleicher Satzanzahl: Ausgabe sperren/bestätigen lassen oder automatisch Einzelpositionen statt Satzpreis? | Einzelpositionen ausgeben + Hinweis (kein falsches Netto möglich) |
| E-04 | A10-01 jetzt angehen oder bis Serverbetrieb mit vielen Plätzen zurückstellen? | zurückstellen, nur Profil-Messung (Paket 6a) |
| E-05 | Optimistische Sperre schrittweise ausweiten (C8-09)? | ja, zuerst Staffelstufe (Paket 5), Rest nach Bedarf |

## Pakete nach Priorität

| Paket | Prio | Befunde | Inhalt | Bereich/Risiko | Test/Abnahme |
|---|---|---|---|---|---|
| 1 | P1 | C8-04 | Test `test_automationen` mit relativer KW; Wächter gegen feste Kalenderdaten in Tests (Suchmuster „KW nn/JJJJ“) | nur Tests, sehr gering | Test grün bei Datum 01.12./08.12./28.12. |
| 2 | P1/P2 | C8-01, C8-02 | Export nutzt dieselbe Preisfunktion wie das PDF; Einmal-/Mindermengenzeilen im Satzexport (nach E-02) | Export, mittel | neuer Test `test_kanal_pdf_csv` (6 Optionen × Satzzeile): Abweichung 0,00 €; `test_csv_export` grün |
| 3 | P2 | C8-03 | Satzpreis nur bei glatter Satzanzahl (nach E-03) | Kundendokument, mittel | Probe B2: PDF-Netto = Kopf; bestehende Satz-Tests grün |
| 4 | P3 | C8-11, C8-16 | AGENTS.md-Satz zu `zugang_daten.SCHEMA` richtigstellen; neue Mess-Baseline 08.12. als Referenz; Container-Pakete für GL-Tests in die Anleitung für lokale Tests | nur Doku | Durchsicht |
| 5 | P3 | C8-08 | Stufenfenster schreibt eine Stufe in einer Transaktion mit Versionsprüfung | DB/Staffeln, gering–mittel, **einzeln freigeben** | Zwei-Verbindungen-Test meldet Konflikt; Staffel-Tests grün |
| 6a | P3 | C8-06 | Profil der Nummernvergabe unter 25 Benutzern (nur Messung) | keine Änderung | Profil im Bericht |
| 6b | P3 | C8-06 | Höchste Nummer per `MAX()`/Zähler statt Volllesen, zweiter Aufruf weg (nach 6a) | Nummernvergabe = **Hochrisiko** | `last_messung` 0 Doppelte, Median neu < 1 s bei 25 |
| 7 | P2 | C8-05 | STEP ohne Körper/beschädigt → Fehlertext; Robustheitswerkzeug wertet 0 Körper als Befund | STEP = **Hochrisiko** (nur Meldung, Algorithmus unverändert) | Varianten mit Fehlertext; `step_benchmark vergleich` 28/28 gleich; `test_step_referenz` 58/58 |
| 8 | P3 | C8-07 | `_kalkulation` zählt nur aktive Positionen bzw. wirft bei Alternativen | Kalkulationskern = **Hochrisiko** | Probe B3 gleich; `test_regression_ergebnisse` bitgleich |
| 9 | P3 | C8-12, C8-13 | Audit-Proben aktualisieren (gefüllte Tabellen, neues Netzschutz-Verhalten); unabhängige Nesting-Prüfung als Test | Tests/Werkzeuge, gering | Proben 0 Befunde; neuer Test < 30 s |
| 10 | P3 | C8-14, C8-15 | Pixeltest mit fester Fenstergröße; instabile Tests beobachten (Kern-Dump sichern) | Tests, gering | `test_blech_zeichnen` lokal und CI grün |
| 12 | P2 | C8-17 | TRUNCATE/Massen-DELETE auf `positionen` nur mit Recht (Trigger wie bei `angebote`); Schreiben fremder Angebote nur nach Konzept | Server/Sicherheit = **Hochrisiko**, einzeln freigeben | korrigierte Rechteprobe 0 Befunde; Server-Tests grün |
| 11 | P3 | C8-10, C8-09 | Verschluckte Ausnahmen schrittweise protokollieren; Sperre auf weitere Mehrfeld-Pfade | breit, je Teilpaket freigeben | ruff-Regel für neue Stellen; Zähler sinkt |

## Reihenfolge

1 → 2 → 3 → 4 (zusammen kleiner Doku-PR möglich) → 5 → 9 → 10 → 6a → danach je Freigabe 7, 8, 6b, 11.
Paket 1 zuerst, weil sonst jeder weitere PR rot ist.

## Phase 2 (nach Umsetzung)

Alle C8-Proben erneut laufen lassen, gesamte Testsuite, Messungen wie in
[Performance](C-2026-008_Performance.md) wiederholen, Kanalvergleich PDF ↔ CSV, Bericht aktualisieren.

## Umsetzungsstand

Freigabe Patrick 08.12.2026 14:35 UTC „Alle Empfehlungen umsetzen“ (E-01 bis E-05 wie empfohlen).

| Paket | Stand |
|---|---|
| 1 | PR #858 (nur Test) |
| 2 | PR #859 (0.9.681, E-02: eigene Zeilen wie im PDF) |
| 3 | PR #860 (0.9.682, E-03: Einzelpositionen, Hinweis bleibt) |
| 4 | in diesem Doku-PR: AGENTS.md (Schema-Regel), `werkzeuge/testumgebung.sh` (Pakete für GL-Tests), neue Baseline `messung_2026-12-08` |
| 5–12 | Freigabe Patrick 09.12.2026 20:56 UTC „Alles freigeben“: 5 = #862, 9 = #863, 10 = #864, 7 = #865, 8 = #866, 12 = #867, 11 = #868, 6a/6b = eigener PR (Neu bei 25 Benutzern 2,4 → 1,9 s, Ziel < 1 s nicht erreicht, siehe [Performance](C-2026-008_Performance.md)); A10-01 zurückgestellt (E-04) |
