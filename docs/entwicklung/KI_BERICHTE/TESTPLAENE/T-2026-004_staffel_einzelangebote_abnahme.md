# T-2026-004 Abnahmeliste: Staffel als eigenständiges Angebot (C-2026-005 P6)

Auftrag: [C-2026-005 P6](../../KI_AUFTRAEGE/CLAUDE/C-2026-005_P6_Staffel_als_eigenstaendiges_Angebot.md),
Phase-A-Bericht und Plan freigegeben von Patrick am 06.12.2026 um 09:11 UTC (E7–E12, Pakete P6-A bis P6-G).

## Pakete und PRs

| Paket | Inhalt | PR | Test |
|---|---|---|---|
| P6-A | Nummer `…-S1` mit Sperre bei parallelem Zugriff, Schema-Spalte `staffel_bezug` | #849 | `test_staffel_nummer` |
| P6-B | „Als Einzelangebot erstellen“, Cent-Prüfung, eine Transaktion, „Neue Fassung aus Stufe“ | #850 | `test_staffel_einzelangebot` |
| P6-C | PDF-Zeile „Mengenstaffel S1 zu Angebot …“, Mail und Versandverlauf nur beim Einzelangebot | #851 | `test_staffel_einzelangebot_pdf` |
| P6-D | „Stufe beauftragen …“, Rückfrage bei der zweiten Stufe, nie zwei Stufen in einem Auftrag | #852 | `test_staffel_beauftragen` |
| P6-E | Unterreiter Vergleich in € und %, nur gespeicherte Ergebnisse | #853 | `test_staffel_vergleich` |
| P6-F | Spalten Einzelangebot/Status, PDF/E-Mail je Stufe, Einrückung, Auswertungen je Vorgang | #854 | `test_staffel_oberflaeche` |
| P6-G | Sicherung/Wiederherstellung, Messung mit 20 Stufen, Lernen je Vorgang, diese Liste | dieser PR | `test_staffel_p6_abnahme` |

## Testmatrix (Auftragsteil 13), alle automatisch

| Nr. | Fall | Test |
|---|---|---|
| 1, 2 | geerbter und eigener Kopf | `test_staffel_kontext`, `test_staffel_angebotsdaten` |
| 3, 4 | Änderung von Haupt oder Stufe; das Einzelangebot bleibt | `test_staffel_herkunft`, `test_staffel_einzelangebot` (5) |
| 5 | unterschiedliche Fracht je Stufe | `test_staffel_fracht_je_stufe` |
| 6, 7 | Lieferzeit und Zahlung je Stufe, auch im PDF | `test_staffel_einzelangebot` (1), `test_staffel_einzelangebot_pdf` |
| 8, 9 | eigene Nummern, parallele Vergabe | `test_staffel_nummer` (zwei Verbindungen, PostgreSQL) |
| 10 | eigene Fassungen `…-S2-2` | `test_staffel_einzelangebot` (5) |
| 11 | PDF jeder Stufe | `test_staffel_einzelangebot_pdf`, `test_staffel_oberflaeche` (2) |
| 12 | Alternativpositionen in der Stufe | `test_staffel_einzelangebot` (6) |
| 13, 14 | Mail und Versandprotokoll | `test_staffel_einzelangebot_pdf` |
| 15–17 | eine Stufe beauftragen; Haupt und andere Stufen bleiben unverändert | `test_staffel_beauftragen` |
| 18 | Vergleich ohne Schätzwerte | `test_staffel_vergleich` |
| 19, 20 | Migration, Sicherung und Wiederherstellung | `test_staffel_nummer` (6), `test_staffel_p6_abnahme` (1) |
| 21 | Rechte | `test_zugang_rechte` (R1) |
| 22 | Regression | `test_staffelpreise`, `test_staffel_wie_angebot`, `test_regression_ergebnisse` und alle oben |
| 23 | Stufe gleich Einzelangebot, auf den Cent | `test_staffel_einzelangebot_rechnung`, `test_staffel_einzelangebot` (2) |

## Messung mit 20 Stufen

Aus `test_staffel_p6_abnahme` (2), im Cloud-Container mit PostgreSQL, Python-Code ohne Cython:

| Schritt | Zeit |
|---|---|
| Mengenlauf aller 20 Stufen | 0,69 s |
| Anzeige Reiter Staffeln ohne Einzelangebot | 0,049 s |
| Anzeige mit Einzelangebot (eine Abfrage mehr) | 0,053 s |
| Vergleich füllen | 0,004 s |
| Einzelangebot erstellen (mit Cent-Prüfung) | 0,72 s |

Ohne Einzelangebote macht die Anzeige keine zusätzliche Abfrage. Gerechnet wird nur am Arbeitsplatz, der Server rechnet
nie.

## Rundgang für Patrick (am PC, nach dem Sammel-Update)

1. Ein Angebot mit 2–3 Stufen öffnen und im Reiter Staffeln „Staffelpreise rechnen“ drücken.
2. Eine Stufe markieren und „Als Einzelangebot erstellen“ drücken. Das neue Angebot `…-S1` öffnet sich optimiert, und
   sein Preis ist der Staffelpreis der Stufe.
3. Im Hauptangebot zeigt die Tabelle der Stufen die Spalten Einzelangebot und Status. In der Angebotsübersicht steht
   `↳ …-S1` unter dem Angebot.
4. „PDF der Stufe“ drücken. Das PDF trägt die Zeile „Mengenstaffel S1 zu Angebot …“, und das Hauptangebot bleibt Entwurf.
5. Unterreiter Vergleich: Die Unterschiede zur gewählten Stufe stehen in € und %.
6. „Stufe beauftragen …“ fragt Auftragsnummer und Liefertermin ab. Bei einer zweiten Stufe kommt zusätzlich eine
   Rückfrage.
7. Auf der Startseite zählt die Pipeline das Angebot einmal als beauftragt.

## Bewusst offen

- Die Prüfung beim Erstellen lehnt Sonderwerte „Erweitert“ (E9), einen Preis von Hand je Mengenzeile und Lieferlänge
  je Stufe ab. Die Meldung nennt sie jeweils.
- Die Auftragschance in der Angebotsliste bleibt je Angebot, damit ein verschicktes `…-S1` seine eigene Chance zeigt.
  Gelernt wird aus Vorgängen.
