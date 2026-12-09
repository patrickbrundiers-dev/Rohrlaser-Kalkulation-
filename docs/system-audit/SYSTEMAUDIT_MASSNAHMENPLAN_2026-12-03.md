# Systemaudit A-2026-008 – Maßnahmenplan (03.12.2026)

Grundlage: [Befundregister](SYSTEMAUDIT_BEFUNDE_2026-12-03.md). **Nichts davon ist freigegeben.** Jedes Paket wird
ein eigener PR (Entwurf), mit Tests, Doku, Version main + 1 und vollständiger PR-Vorlage. Hochrisikobereiche (Server,
DB-Schema, Netzschutz, Update) zuerst mit kurzem Konzept im PR, Umsetzung nach Patricks Freigabe. Offene PRs anderer
Threads werden nicht angefasst; bei Dateiüberschneidung wird deren Merge abgewartet.

Empfohlene Reihenfolge: **A → B → G (CI-Teil) → H → C → D → F → E**. A und B betreffen unterschiedliche Dateien und
können parallel laufen.

| Paket | Befunde | Größe | Freigabe nötig |
|---|---|---|---|
| A – P0/P1 Sicherheit und Datenintegrität | SYS-001, SYS-002, SYS-003, SYS-005, SYS-006, SYS-007, SYS-004 | L | ja, Konzept zuerst (Server-Rechte) |
| B – Server, DB, Notbetrieb, Sicherung | SYS-013, SYS-014, SYS-015, SYS-016, SYS-017, SYS-024 | M | ja |
| C – Fachliche Richtigkeit | SYS-022 | M | ja (Referenzwerte nur mit Patrick) |
| D – STEP-/Importstabilität | SYS-020 | S | ja |
| E – Performance | (SYS-011 Zeitgrenzen-Teil), Messreihe | M | ja |
| F – UI und End-to-End | Szenarien aus der Testmatrix | M | ja |
| G – QS, CI, Windows | SYS-010, SYS-011, SYS-012, SYS-018, SYS-021, SYS-023 | M | ja; Ruleset ändert nur Patrick |
| H – Doku/Wartbarkeit | SYS-008, SYS-019 (Doku-Teil), SYS-009 (nach Entscheidung) | S | ja |

---

## Paket A – Sicherheit und Datenintegrität

- **Befunde:** SYS-001 (A1), SYS-002 + SYS-005 + SYS-006 (A2), SYS-003 + SYS-004 (A3), SYS-007 (A4).
- **Ziel:** Mitarbeiter-Logins können Systemtabellen, Protokolle und das Nummernregister am Server nicht mehr am
  Programm vorbei ändern; der Netzschutz verbindet nur mit geprüften Adressen; kein UNC-/WebDAV-Weg nach außen;
  jeder Programmprozess hat den Netzschutz.
- **Nicht-Ziele:** keine Änderung an Kalkulation, Notbetrieb-Logik, Benutzerverwaltung im Programm; kein neues
  Rechtemodell für Angebotsinhalte.
- **Dateien:** `server_rechte.py`, `server_betrieb.py`, ggf. `server_mehrplatz.py`, `nummern.py` (A1);
  `netzschutz.py`, `db_verbindung.py` (A2); `netzschutz.py` + Stellen, die Ordner-Einstellungen speichern (A3);
  `step_messung/step_start.py` (A4).
- **Lösungsidee:**
  - A1: Trigger „nur Verwalter/Server“ für `server_info` (Schlüssel `programm`, `schema`), `server_nummern` nur über
    eine SECURITY-DEFINER-Funktion „Nummer vergeben“; Protokolltabellen nur INSERT für `rl_…`; Löschen von
    Positionen ohne zugehöriges Angebotslöschen prüfen. Vorher Bestandsaufnahme aller Programmstellen, die diese
    Tabellen schreiben.
  - A2: `_connect`/`_connect_ex` verbinden mit dem geprüften IP-Tupel; `db_verbindung` gibt libpq `hostaddr`; nicht
    auflösbar = abweisen; `sendmsg` mitprüfen; 6to4/Teredo nicht intern.
  - A3: UNC-Rechnername ohne `@SSL`/`@Port`, nicht auflösbar = abweisen; eine Funktion „Ordner eintragen“ für alle
    Pfad-Einstellungen am Arbeitsplatz.
  - A4: `netzschutz.aktivieren()` in `step_start.py`.
- **Risiko/Rückfall:** A1 kann Programmabläufe brechen, die direkt schreiben → mit `test_server_*` und einem
  Gesamtlauf absichern; Rückfall: Trigger per Serverfunktion abschaltbar machen ist **nicht** vorgesehen (würde den
  Schutz aushebeln), stattdessen Rücknahme per Folge-Update. A2: Verbindungen mit TLS (`server_hostname`) prüfen.
- **Tests:** beide Audit-Proben als reguläre Tests (`tests/test_server_audit_2911.py` erweitern,
  `tests/test_netzschutz_dns.py` neu, in `tests/alle.py`); Gegenprobe ohne Fix muss rot sein.
- **Doku:** IT-Handbuch (Rechte am Server, Netz-Prüfung von Ordnern), Anleitung (Meldung bei abgewiesenem Ordner).
- **Abnahme:** Probe `probe_serverrechte.py` meldet 0 Befunde; `probe_netzschutz.py` meldet 0 Befunde; alle
  Server-, Update- und Netz-Tests grün.

## Paket B – Server, Datenbank, Notbetrieb, Sicherung

- **Befunde:** SYS-013, SYS-014, SYS-015, SYS-016, SYS-017, SYS-024.
- **Ziel:** Rückübertragung exakt einmal auch bei Abbruch; keine stille Überschreibung im Schreibfenster;
  Offline-Anmeldung mit Uhrschutz; Sicherungsinhalte auf dem Zweitziel geschützt; Zurückholen ändert nichts vor der
  Prüfung; reale Verbindungszahl gemessen.
- **Nicht-Ziele:** kein neues Synchronisationsverfahren, keine Änderung an der 14-Tage-Regel.
- **Dateien:** `notbetrieb.py`, `server_sicherung.py`, `server_last.py`.
- **Lösungsidee:** Herkunfts-uid am neu angelegten Angebot; `FOR UPDATE` + erneuter Abdruckvergleich in der
  Schreibtransaktion; `lizenz.uhr_zurueck`-Datum mitbenutzen; Rollen-Datei verschlüsselt wie die Schlüssel;
  `rollen_ergaenzen` nach der Probe; `pg_stat_activity` im Lasttest.
- **Risiko:** Notbetrieb ist selten benutzt, aber kritisch → Tests mit simuliertem Abbruch nach jedem Schreibschritt.
- **Tests:** `test_notbetrieb` (Abbruch-Wiederholung ohne Duplikat, gleichzeitige Änderung), `test_server_sicherung`
  (verschlüsselte Rollen, abgelehnte Sicherung ändert keine Rollen).
- **Doku:** IT-Handbuch Sicherung (Kennwort auch für Rollen), Notbetrieb-Kapitel.
- **Abnahme:** Wiederholung nach jedem Abbruchpunkt → genau ein Angebot; Restore auf frischem Testsystem (Paket G).

## Paket C – Fachliche Richtigkeit

- **Befunde:** SYS-022 (und die offene Frage nach echten Referenzangeboten).
- **Ziel:** Rechenbeleg je Positionsart (Rohr, Blech, Dreh/Fräs, Baugruppe, Zukauf) mit Eingaben, Zwischenwerten,
  Rundung; gleicher Wert in Rechenkern, DB, Angebots-PDF, ERP-Export, Auftrag, Nachkalkulation.
- **Nicht-Ziele:** keine Änderung an Formeln oder Referenzwerten; Abweichungen werden als Befund vorgelegt.
- **Dateien:** nur neue Tests (`tests/test_rechenbeleg_kanaele.py`), ggf. Hilfsfunktion zum Auslesen der PDF-Werte.
- **Abnahme:** Test grün oder jede Abweichung als Befund mit Patrick-Entscheidung.
- **Voraussetzung:** 10–20 bestätigte echte Angebote (Patrick), sonst nur synthetisch.

## Paket D – STEP-/Importstabilität

- **Befunde:** SYS-020.
- **Ziel:** jede Messung endet mit eindeutigem Status, auch ohne Benutzer (Zeitlimit je Datei).
- **Dateien:** `angebot_fenster._messen`, Hintergrund-Vormessung der Anfragen.
- **Abnahme:** Testdatei mit künstlich hängender Messung endet nach Zeitlimit als „nicht messbar (Zeitlimit)“.
- **Abhängigkeit:** nach Merge der STEP-Kette #792–#796 (gleiche Dateien möglich).

## Paket E – Performance und Skalierung

- **Ziel:** Messreihe mit Median/P95: Start, STEP je Größenklasse, Nesting S/M/L, Kalkulation 100/500 Positionen,
  Listen mit 10.000 Angeboten, Lasttest 5/10/25 Plätze (Container) – vorher/nachher bitgleich.
- **Nicht-Ziele:** keine Optimierung ohne Messung.
- **Abnahme:** Bericht mit Datensätzen, Prüfsummen und Werten; Zeitgrenzen-Tests robust gegen `coverage`.

## Paket F – UI und End-to-End

- **Ziel:** die zwölf Pflicht-Szenarien als halbautomatische Rundgänge (Qt offscreen, synthetische Daten): Anfrage →
  Angebot → Auftrag → Nachkalkulation, Modul aus (Suche, Kürzel, Direktaufruf), Notbetrieb-Ausfall mitten im
  Speichern.
- **Abnahme:** Szenarien in der Testmatrix von „nicht ausgeführt“ auf „bestanden“.

## Paket G – Qualitätssicherung, CI, Windows

- **Befunde:** SYS-010, SYS-011, SYS-012, SYS-018, SYS-021, SYS-023.
- **Ziel/Lösungsidee:**
  - SYS-010: Vorschlag an Patrick: Ruleset „strict“ oder kurzer Push-Lauf auf main (Workflow-Änderung durch Claude,
    Ruleset nur Patrick).
  - SYS-011: Zeitgrenzen unter coverage, `test_rl_auslastung` unter coverage klären, roter Wochenlauf erzeugt Issue.
  - SYS-012: Veröffentlichung der Auslastung hinter `environment: produktiv`.
  - SYS-018: fsync und Rückweg bei jeder Ausnahme in `update.einspielen`.
  - SYS-021: im Windows-Job `--server`-Befehle des IT-Handbuchs mit Exit 0 prüfen; Checkliste für Patricks Test-PC
    (Installer, Dienst, Firewall ausgehend gesperrt + Log, Update, Restore auf Ersatzrechner).
  - SYS-023: Ersatzkennwort entfernen.
- **Risiko:** Workflow-Änderungen kosten Actions-Minuten; Windows-Job nur beim Sammel-Release.
- **Abnahme:** Wochenlauf grün; main-Stand nach Merge geprüft; Windows-Checkliste von Patrick abgehakt.

## Paket H – Dokumentation und Wartbarkeit

- **Befunde:** SYS-008, SYS-019 (Doku), SYS-009 (Folgen nach Entscheidung).
- **Ziel:** keine Anleitung mehr, die ein Online-Update oder `RL_UPDATE_QUELLE=https` beschreibt; `WINDOWS_BETRIEB.md`
  ohne `update.systemproxy`; `sqlite-verwendung.md` vollständig; AGENTS.md: Ausnahme Auslastung ausdrücklich.
- **Abnahme:** ein Admin kann allein mit der Doku ein `.rlupdate` vom freigegebenen Rechner ins Firmennetz bringen und
  auf Desktop und Server einspielen (SYS-PRE-001-Abnahme).
- **Größe:** S, kein Programmcode → keine neue Version.
