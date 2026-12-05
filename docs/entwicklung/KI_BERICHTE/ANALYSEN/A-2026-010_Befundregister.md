# A-2026-010 – Befundregister und Zwischenbericht zu A-2026-009

**Stand:** 05.12.2026 · `main` `d4ad1d6` · Version 0.9.652 · Schema 110 · Bearbeiter: Claude
**Grundlage:** [A-2026-009 Technischer Code- und Systemprüfbericht](A-2026-009_Technischer_Code_und_Systempruefbericht.md)
(Patrick, Prüfstand `1f88e0f`, 0.9.651), Auftrag [A-2026-010](../../KI_AUFTRAEGE/CLAUDE/A-2026-010_Arbeitsauftrag_Auditbefunde.md).
**Freigabe:** Patrick 05.12.2026 17:20 Uhr: „Alle Empfehlungen umsetzen“. Merge je PR weiterhin nur mit Patricks
ausdrücklicher Freigabe (A-2026-010 Abschnitt 2.6).

> Nummernhinweis: Die Nummer A-2026-009 ist doppelt vergeben – Patricks Code- und Systemprüfbericht (dieses Register)
> und der Bericht GitHub-Sicherheit/Actions-Kosten in PR #823. Gemeint ist hier immer der Code- und Systemprüfbericht.

Methode: Abgleich mit `main` und allen offenen PRs, Nachstellung mit Skripten und Tests im Linux-Container (Python
3.13, PostgreSQL 16 über `werkzeuge/mit_pg.py`, Qt offscreen). **Nicht** ausgeführt: Windows, Outlook-COM, echter
Mehrplatz-/Serverbetrieb, Kunden-STEPs.

## Register

| ID | Befund | Ergebnis | Datei / Funktion | Änderung, PR | Tests (echt gelaufen) | Rest |
|---|---|---|---|---|---|---|
| A9-01 | Staffel-Prüfsumme unvollständig | **bestätigt** für zeugnis_31, wiederholt, radien, rohrarten, erp_preise (Preis ändert sich, Prüfsumme nicht); nesting, naht_stangen, Satz-Zusatzarbeiten im Kopf, Einstellung lager_aktiv (mit Reststücken), Datum bei Auto-Fracht ebenfalls nicht in der Prüfsumme | `staffeln._gemeinsam`, `einst_rechnen` | Kern in #824 (C-2026-005 P1, anderer Thread), Rest + feste Zuordnung aller 104 Kopffelder in **#826** | `test_staffel_pruefsumme.py` neu, `alle.py --nur staffel` 6/6 grün, `--nur anleitung` grün | keine |
| A9-02 | Vollständiger Kopf je Staffel fehlt | bestätigt (Funktionslücke) | `staffeln`, `staffel_seite` | C-2026-005 P1/P2 (#824, #827, Thread „Staffeln als vollständige Einzelangebote“) | dort | P3–P8 dort |
| A9-03 | Lebenszyklus je Staffel fehlt | bestätigt | – | C-2026-005 P5–P7 (dort geplant) | – | offen dort |
| A9-04 | Allgemeine Zusatzarbeiten nicht im Staffel-Lauf | bewusstes Verhalten (`zusatz_global.ohne`) | `staffeln.stufe_lauf` | Entscheidung E6 im C-2026-005-Thread | – | Entscheidung dort |
| A9-05 | `rabatt` doppeldeutig | bestätigt | `staffel_stufen.rabatt` | #824: Stufen-JSON nutzt Kopfnamen (`rabatt` = %), Spalte bleibt „Rabatt erlaubt“ | `test_staffel_kontext.py` (#824) | Umbenennung der Spalte nicht nötig |
| A9-06 | `bemerkung` doppeldeutig | bestätigt | `staffel_stufen.bemerkung` | wie A9-05 | wie A9-05 | – |
| A9-07 | Keine Versionssperre je Staffel | bestätigt auf 0.9.652 (`staffel_stufe_aendern` ohne Version) | `datenbank.staffel_stufe_aendern` | #824: `staffel_stufen` in `VERSION_TABELLEN`, `erwartet`/`version` | dort | Nutzung im Stufenfenster (#827 ff.) |
| A9-08 | Zu kurze Gitterbox für Teile ohne Maße | bestätigt, Fix in #821 | `paletten.packstuecke`, `_packen` | #821 (Fracht-Thread) – unabhängig geprüft, Kommentar im PR | `test_gitterbox_laenge.py`, `alle.py --nur pack`, `--nur fracht` grün | Teile ohne Maße nie mit Überstand auf der Europalette (D-1) – Hinweis im PR |
| A9-09 | ERP-Prüfliste löscht Widget im Signal | bestätigt, behoben in #819 (0.9.652) | `erp_preise_dialog.zuordnung_geaendert` | nachgeprüft, Kommentar in #819 | `test_support_0412.py` (CI) | zwei Wahlen ohne Ereignisschleife (niedrig); Windows nicht geprüft |
| A9-10 | 3D/Angebotsdokument unnötig teuer | bestätigt, behoben in #819 | `ansicht3d.Modell.geometrie_uebernehmen`, `akte_ausgabe` | nachgeprüft: Wiederverwendung nur bei identischer Geometrie, Schlüssel = Eingaben von `rohr3d.netz` + Aussehen | wie A9-09 | – |
| A9-11 | Berichte veraltet | bestätigt | `docs/system-audit/*` | AUDIT_REPORT, BUGS, OPEN_ISSUES, PERFORMANCE_REPORT, TEST_COVERAGE als historisch gekennzeichnet, Messbericht 03.12. als ältere Baseline (dieser PR) | – | – |
| A9-12 | Docstring `datenbank.py` nennt SQLite | bestätigt | `datenbank.py` Modulkopf | korrigiert (dieser PR) | – | – |
| A9-13 | Repo öffentlich, keine Lizenz | bestätigt | GitHub-Metadaten | Entscheidungsvorlage in #823 (Thread „Repository privat stellen prüfen“) | – | Entscheidung Patrick |
| A9-14 | Notbetrieb/Server/Update brauchen Fehler-/Windows-Abnahme | teilweise: Update-Kern geprüft (`update.sicherer_pfad`, `liste_pruefen`: `..`, Laufwerk, UNC, ADS über `:`, reservierte Namen, Punkt/Leerzeichen am Ende, Groß-/Kleinschreibung doppelt, Größen/Hash, Produkt/Komponente) – Tests vorhanden (`test_update_haertung`, `test_rlupdate_offline`) | `update.py` | keine Änderung nötig | vorhandene Tests (CI) | Junction/Reparse, Staging-Installation, Notbetrieb-Fehlerinjektion, 14-Tage-Uhr nur auf Windows/Server: Plan unten |
| A9-15 | Keine STEP-Kundendateien ausgeführt | Prüfumgebungsgrenze; STEP-Kurzsuite (7 Dateien `tests/step`) auf 0.9.652 alle rc 0, 1,3–2,4 s, 301 MB | `step_benchmark` | – | Messung unten | Referenzsuite mit Kundendateien nur in vertraulicher Sammlung |
| A9-16 | Baseline 0.9.629 | neue Baseline 0.9.652 gemessen | `werkzeuge/*_benchmark.py`, `programm_messung`, `last_messung` | `docs/system-audit/messung_2026-12-05/` (dieser PR) | siehe unten | Container-Messung, Einzelläufe; Preisgegenprobe weiterer Kopfwerte in #830 (kein Fehler) |

## Neue Baseline 0.9.652 (05.12.2026, gleiche Daten/Befehle wie Messbericht 03.12.)

Rohdaten: [`docs/system-audit/messung_2026-12-05/`](../../../system-audit/messung_2026-12-05/). Vergleich mit
`rechen_benchmark.py vergleich` bzw. `nesting_benchmark.py vergleich` gegen `messung_2026-12-03`.

- **Kalkulation: alle Fingerabdrücke gleich (bitgleich zu 0.9.629).** S/M/L im Rahmen der Messstreuung. XL (500
  Positionen, 5.224 Teile): Optimieren kalt 5,9 s (vorher 5,5 s), Kalkulation kalt 0,64 s (0,62 s), warm 0,07 s
  (0,07 s). Ein erster Lauf unter Parallellast (Packplan-/Frachttests im selben Container) ergab 7,4 s; die
  Wiederholung ohne Parallellast (`rechen2.json`) gilt. Abweichung im Rahmen der Container-Streuung.
- **Nesting:** alle Fälle gleiche Stangen und gleiche eingekaufte Meter; 500 Teile 6/12 m 1,36 s (1,53 s), Baugruppe
  6 Abmessungen 6/12 m 2,44 s (2,37 s).
- **Datenbank, 10.000 Angebote, ein Benutzer:** Liste 137 ms (118), Suche 181 ms (180), Öffnen 50 Pos. 1,4 ms,
  Zelle ändern 1,4 ms, Kopieren 50 Pos. 119 ms, Sicherung 1,8 s – praktisch unverändert.
- **Last (gleichzeitige Benutzer):** **0 Fehler** bei 5/10/25 Benutzern (03.12.: 6/18/85 Fehler „Angebotsnummer gibt
  es schon“, behoben im Systemaudit A-2026-008). Dafür dauert „Neues Angebot“ bei 25 Benutzern jetzt median 3,4 s
  (P95 6,9 s), vorher 1,4 s – die Nummernvergabe wartet statt zu scheitern. Liste bei 25 Benutzern median 384 ms (728),
  P95 2,3 s (2,0 s).
- **STEP-Kurzsuite** (7 Dateien): 1,3–2,4 s je Datei, Speicher 301 MB, alle ohne Fehler.

Neuer Befund aus der Messung (P3, keine Fehlfunktion): **A10-01** „Neues Angebot“ unter 25 gleichzeitigen Benutzern
3,4 s median. Nur relevant für den Serverbetrieb mit vielen gleichzeitigen Neuanlagen; Ursache (Sperre der
Nummernvergabe) vor einer Änderung mit Profil nachweisen.

## Plan für die übrigen Pakete (Empfehlungen, freigegeben mit „Alle Empfehlungen umsetzen“)

Keine Doppelarbeit: Staffel-Lebenszyklus (A9-02 bis A9-07) bleibt im Thread C-2026-005, Fracht/Packplan (A9-08,
Abschnitt 6) im Fracht-Thread C-2026-004, Repo-Sichtbarkeit (A9-13) in #823.

1. **#826 abschließen** (A9-01 Rest): nach Merge von #824 auf `main` umstellen, Version main+1, CI grün, Merge nur mit
   Patricks Freigabe.
2. **Preisgegenprobe** (A-2026-010 Abschnitt 3, zweiter Teil): `test_staffel_wie_angebot.py` deckt Rabatt, Verpackung,
   Finanzierung, Runden, Frachtfrei, Gewinn, Skonto, Eilzuschlag, Zuschläge, Programmierung, Aufschlag, Mindestwert,
   feste Fracht, Preiseinheit, Neuteil, Muster und Baugruppe mit Zukauf schon ab. Ergänzen: Werkszeugnis,
   Wiederholteil, ERP-Preis, Zusatzarbeiten je Satz, Blech-/Dreh-Fräs-Richtpreis, automatische Fracht, Abruf – je
   Staffel = normales Angebot gleicher Menge. Nur Tests; findet ein Test eine Abweichung, kommt der Fix als eigener PR.
3. **Notbetrieb-Fehlerinjektion** (A9-14): Tests ohne Programmänderung, die an jedem Schreib-/Sync-Schritt von
   `notbetrieb.py` abbrechen (Ausnahme injizieren) und danach Wiederholung, keine doppelten/verlorenen Datensätze und
   Konflikt mit beiden Fassungen prüfen. Fixes nur nach eigenem Plan.
4. **A10-01 profilieren** (XL-Messung ohne Parallellast ist wiederholt: 5,9 s, bitgleich).
5. **Windows-Abnahme** (A9-09, A9-14, Update Junction/Reparse, Staging-`.rlupdate`): als Checkliste für den nächsten
   Sammel-Release-Selbsttest auf Patricks PC (`docs/system-audit/WINDOWS_ABNAHME_CHECKLISTE.md` ergänzen).
6. **Abschlussbericht** je A9-ID nach diesem Register, wenn die Pakete durch sind.
