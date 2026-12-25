# Grundentscheidungen (ADR)

Wichtige Entscheidungen mit Kontext und Folgen, damit spätere Änderungen sie nicht unbeabsichtigt umkehren.
Eine neue Entscheidung bekommt die nächste Nummer; eine geänderte Entscheidung wird nicht gelöscht, sondern als
„ersetzt durch E-xx“ markiert. Entschieden hat jeweils Patrick.

| Nr. | Entscheidung | Datum | Stand |
|---|---|---|---|
| E-01 | Merge automatisch nach grünem `tests`, Freigabe beim Release | 29.11.2026 | ersetzt durch E-13 |
| E-02 | Kein Zweig `develop`, `main` ist die Integrationsstufe | 29.11.2026 | gilt |
| E-03 | Versionsreihe 0.9.x bleibt, 1.0.0 als Meilenstein | 29.11.2026 | gilt |
| E-04 | Staging über Testkanal vor jedem produktiven Release | 29.11.2026 | gilt |
| E-05 | Codex nur nach `AGENTS.md`, eigene Zweige, anfangs ohne Merge | 29.11.2026 | gilt, Merge geschärft durch E-13 (Codex mergt nie) |
| E-06 | Keine Umstrukturierung nach `src/…` | 29.11.2026 | ersetzt durch E-15 |
| E-07 | PostgreSQL einzige Datenbank für Hauptdaten | 19.11.2026 | gilt |
| E-08 | Zentraler Server zusätzlich zum Einzelplatz | 29.11.2026 | gilt |
| E-09 | Konturen immer 100 % wie die STEP | 25.10.2026 | gilt |
| E-10 | KI-Funktionen nur lokal, nie ins Internet | 20.11.2026 | gilt |
| E-11 | Update signiert (bis 01.12.2026 online aus `Rohrlaser-Updates`) | 10/2026 | Programm: nur `.rlupdate` (01.12.2026) |
| E-12 | Claude und GitHub Copilot als zwei Entwickler, Zusammenarbeit nur über GitHub | 02.12.2026 | gilt |
| E-13 | Merge nur nach Patricks Freigabe je PR | 02.12.2026 | gilt |
| E-14 | Auslastung und Kalkulation teilen einen Auslastungskern | 03.12.2026 | gilt |
| E-15 | Desktop Next Generation: Python/Qt/OpenCascade bleiben, neue Schichten im Paket `programm/nextube/` | 25.12.2026 | gilt |
| E-16 | Rechte in der zentralen PostgreSQL erzwingen, Serverdienst statt eigenem API-Server | 25.12.2026 | gilt |
| E-17 | Betriebsart „lokal + Ordnerabgleich“ wird nur noch gepflegt, Serverbetrieb ist Standard | 25.12.2026 | gilt |

## E-01 Merge automatisch nach grünem `tests`, Freigabe beim Release

**Ersetzt durch E-13 (02.12.2026):** Das Ruleset bleibt, die Dauerfreigabe für den Merge entfällt.

- **Kontext:** Viele KI-Sitzungen arbeiten parallel; Patrick hat eine Dauerfreigabe für fertige PRs erteilt.
  Alle PRs laufen über Patricks GitHub-Konto, GitHub verbietet die Freigabe des eigenen PRs. Eine Pflicht-Freigabe
  je PR (Review, CODEOWNERS) würde jeden Merge blockieren. `main` war bis 29.11.2026 ohne Schutz.
- **Entscheidung:** Ruleset auf `main`: nur per PR, Pflicht-Check `tests`, kein Force-Push, kein Löschen; ohne
  Pflicht-Review. Patricks Freigabe sitzt beim produktiven Release (E-04).
- **Folgen:** Ein roter oder ungeprüfter Stand kann nicht mehr auf `main`. Entwurfs-PRs lassen sich erst nach
  „Ready for review“ und grünem Lauf mergen.

## E-02 Kein Zweig `develop`

- **Kontext:** Plan NexTube Entwicklungsarchitektur 1.0 schlug `develop` vor. Produktiv ist bei uns nicht `main`,
  sondern erst das Sammel-Release.
- **Entscheidung:** Kein `develop`. Feature-Zweige → PR → `main` → Sammel-Release.
- **Folgen:** Ein Merge pro Änderung statt zwei, weniger Konflikte zwischen parallelen Sitzungen.

## E-03 Versionsreihe 0.9.x bleibt

- **Kontext:** Programm, Update, Lizenz und Sicherungen vergleichen die Versionsnummer; jede PR zählt die
  letzte Stelle hoch.
- **Entscheidung:** 0.9.x bleibt. 1.0.0 setzt Patrick bewusst, z. B. nach Einführung von Staging und Abnahme.
- **Folgen:** Kein Umbau der Versionsprüfungen. Jedes Release bekommt zusätzlich einen festen Tag `v0.9.x` (E-04).

## E-04 Staging über Testkanal

- **Kontext:** Das Sammel-Release ging bisher direkt an alle Installationen. Der Kanal `update-test` existiert.
  Die Release-Tags `aktuell` und `update-dateien` werden bei jedem Release überschrieben.
- **Entscheidung:** Bau einmal → Testkanal `update-test` → Patrick prüft am Staging-PC → Freigabe im Environment
  `produktiv` → dieselben Dateien gehen online, dazu ein fester Release-Tag `v0.9.x`.
- **Folgen:** Release dauert länger, ist aber nachvollziehbar und vorher geprüft. Staging-PC und Testdaten legt Patrick fest.
- **Umsetzung (29.11.2026):** `paket.yml` Job `windows` legt den Stand in `update-test` (zweite Dateiliste über
  `update_paket.py kanal`, nur die Adresse anders, neu signiert) und als Artefakt `Freigabe-Paket` ab (14 Tage).
  Job `produktiv` (Environment `produktiv`) prüft die Prüfsummen und veröffentlicht `aktuell`, `v0.9.x`,
  `update-dateien` und `download`. Hochladen der Update-Dateien gemeinsam in `werkzeuge/update_hochladen.ps1`.
  Schreibrechte im eigenen Repository hat nur noch der Job `produktiv`. Ohne eingerichtetes Environment läuft er
  ohne Halt; Pflicht-Freigaben gibt es bei GitHub Free nur für öffentliche Repositorys.

## E-05 Codex

- **Kontext:** Codex soll neben Claude mitarbeiten; die Arbeitsregeln standen nur im Claude-Projektgedächtnis.
- **Entscheidung:** Regeln in `AGENTS.md` (beide lesen sie). Codex auf Zweigen `codex/…`, anfangs Prüfungen und
  kleine Aufgaben, kein eigener Merge ohne Patricks Freigabe; nie dieselben Dateien wie ein laufender Claude-PR.

## E-06 Keine Umstrukturierung nach `src/…`

- **Kontext:** Das Zielbild des Plans (`src/domain`, `src/infrastructure` …) würde rund 700 Module verschieben.
- **Entscheidung:** Struktur bleibt flach. Neue Module folgen den bestehenden Namensgruppen.
- **Folgen:** Keine Import-Brüche für Cython-Bau, Update-Paketliste, Tests und parallele PRs.

**Ersetzt durch E-15 (25.12.2026):** Kein Massenumzug, aber neue Schichten im Paket `programm/nextube/`; alte
Module wandern einzeln mit Weiterleitung.

## E-07 PostgreSQL einzige Datenbank

- **Entscheidung (19.11.2026):** PostgreSQL für alle Hauptdaten, je PC eingebettet; SQLite nur als Datei für
  Austausch, Sicherung und Cache. Kein SQLite-Rückfall.

## E-08 Zentraler Server

- **Entscheidung (29.11.2026, Serverausbau A–E):** Zusätzlich zum Einzelplatz ein zentraler PostgreSQL-Server im
  Firmennetz (NexTube-Server-Setup, Einrichtungs-Assistent, Update mit Pflichtsicherung und Rückweg). Beide
  Betriebsarten bleiben.

## E-09 Konturen 100 % wie die STEP

- **Entscheidung (25.10.2026):** Konturen stimmen immer zu 100 % mit der STEP überein (Lage und Form); Bauteile
  im Export werden nie verschoben. Optimierungen müssen bitgleiche Ergebnisse liefern.

## E-10 KI nur lokal

- **Entscheidung (20.11.2026):** KI-Funktionen im Programm arbeiten nur auf dem PC bzw. im Firmennetz; keine
  Cloud-APIs, keine Downloads, Modelle nur per Datei oder Netzwerkordner.

## E-11 Update (früher Online-Update)

- **Entscheidung (10/2026):** Update-Dateiliste Ed25519-signiert (eigener Schlüssel), Pakete im öffentlichen
  Repository `Rohrlaser-Updates`, nur geänderte Dateien, Prüfsumme je Datei, atomares Ersetzen; zusätzlich
  Offline-Update-Datei `.rlupdate`.
- **Geändert 01.12.2026 (Patrick):** Das Programm lädt keine Updates mehr aus dem Internet; Updates nur aus signierten
  `.rlupdate`-Dateien (lokal, USB, Firmennetz-Ordner). Der Release-Workflow legt die Dateien weiterhin
  in `Rohrlaser-Updates` ab; das Programm selbst greift nicht darauf zu (AGENTS.md Abschnitt 5).

## E-12 Claude und GitHub Copilot als zwei Entwickler

- **Kontext:** Patrick-Aufträge 02.12.2026 „GitHub Copilot Integration“ und Nr. 002 „Gemeinsame
  KI-Entwicklungsarchitektur“. Copilot soll unabhängig prüfen und eigene abgegrenzte Aufgaben übernehmen, ohne
  zusätzliche API-Kosten.
- **Entscheidung:** Claude Hauptentwickler, Copilot unabhängiger Entwickler und Prüfer, Patrick Projektleiter.
  Zusammenarbeit nur über GitHub (Issues, PRs, Markdown-Aufträge und -Berichte); keine KI-Aufrufe in Actions,
  keine KI-API-Kosten. Zweige `claude/`, `copilot/`, `codex/`, `patrick/`. Regeln: `AGENTS.md`,
  `.github/copilot-instructions.md`, `.github/instructions/`. Ablauf: `docs/entwicklung/PROZESSE/`.
- **Folgen:** Jede größere Änderung bekommt eine unabhängige Prüfung. Hochrisiko-Bereiche ändert Copilot nur nach
  Konzept und Freigabe.

## E-13 Merge nur nach Patricks Freigabe je PR

- **Kontext:** E-01 erlaubte Claude den Merge nach grünem `tests`. Patrick empfiehlt im Auftrag vom 02.12.2026, die
  Freigabe vollständig in menschlicher Hand zu halten. Pflicht-Reviews im Ruleset gehen weiter nicht, weil alle PRs
  über Patricks Konto laufen.
- **Entscheidung:** Gemergt wird nur nach Patricks ausdrücklicher Freigabe für den jeweiligen PR (Thread, PR-Kommentar
  oder eigener Merge). Claude mergt dann selbst (Versionsregel); Copilot und Codex nie. Dauerfreigaben nur
  ausdrücklich und mit Eintrag in AGENTS.md. Ruleset unverändert; CODEOWNERS nur als Zuordnung.
- **Folgen:** Fertige PRs warten auf Patrick. Mögliche Erweiterungen (strict, Diskussionen auflösen, automatisches
  Copilot-Review) sind in `docs/entwicklung/PROZESSE/FREIGABEVERFAHREN.md` vorbereitet und brauchen je eine Freigabe.

## E-14 Auslastung und Kalkulation teilen einen Auslastungskern

- **Kontext:** Seit 11.11.2026 lief die Rohrlaser Auslastung bewusst getrennt („kein gemeinsamer Code außer
  Rechenkern“, Test R6). Daneben rechnete die Kalkulation eine eigene lesende Auslastung. Auftrag A-2026-005
  (03.12.2026): die Auslastung als Modul in die Kalkulation, die eigenständige Auslastung bleibt.
- **Entscheidung (Patrick 03.12.2026, „Alle Empfehlungen“ D-1 bis D-7):** Eine Auslastungsanwendung mit einem
  gemeinsamen Kern im Paket `programm/rl_auslastung`, zwei Starthüllen (Seitenleiste der Kalkulation, eigene .exe).
  Daten als eigenes Schema in der PostgreSQL der Kalkulation, Mehrplatz nur im Serverbetrieb (D-1). Die Seite
  *Fertigung → Auslastung* geht im Modul auf (D-2). Eine Rechteprüfung im Kern (D-3). Übergabe weiter automatisch
  beim Beauftragen (D-4). Reihe 3.x bleibt als Auslastungsmodul-Version (D-5). Terminvorschlag nutzt die Kapazität
  des Kerns erst nach Befund (D-6). Beide Programme im Sammel-Release `paket.yml` (D-7).
- **Folgen:** Fachliche Änderungen nur im Kern; die Kalkulation lädt ihn nur über einen Einstieg; keine Kopien
  (`tests/test_auslastung_kern.py`). Ein Versionsmanifest aus dem Quellstand weist den gemeinsamen Stand nach.
  Konzept: `docs/entwicklung/KI_BERICHTE/ANALYSEN/A-2026-005_Paket2_Zielarchitektur_Auslastung.md`.

## E-15 Desktop Next Generation: Technik und Struktur

- **Kontext:** Master-Auftrag „Desktop Next Generation“ (Patrick 25.12.2026): Programm bleibt Windows-EXE, wird
  schrittweise modernisiert; Patrick schlug eine Gliederung `src/DesktopApp`, `Application`, `Domain`,
  `Infrastructure`, `CalculationEngine`, `CadEngine`, `Geometry`, `Material`, `Production`, `LocalAgent`, `Server`,
  `UpdateService`, `Shared` vor. M0-Analyse: `docs/project/FIRST-ASSESSMENT-REPORT.md`.
- **Entscheidung (Patrick 25.12.2026, Karte „Alle vier freigeben“, D1 + D2):** Python, Qt (PySide6) und OpenCascade
  bleiben, kein Neuaufbau in einer anderen Sprache. Die Gliederung wird als Paket `programm/nextube/` im bestehenden
  Repository umgesetzt (Zuordnung in `docs/architecture/MODULE_ARCHITECTURE.md`). Neuer Code entsteht dort; alte
  Module wandern einzeln, wenn sie fachlich angefasst werden, und bleiben als Weiterleitung, bis kein Aufrufer mehr
  übrig ist (dann Eintrag in `update.FRUEHERE_MODULE`).
- **Folgen:** Schichtregeln werden durch Architekturtests durchgesetzt (keine Oberfläche unter der Oberflächenschicht,
  OpenCascade nur in der CAD-Engine). Kein neues Repository, kein Big Bang.

## E-16 Rechte in PostgreSQL, Serverdienst statt API-Server

- **Entscheidung (Patrick 25.12.2026, D3):** Der Arbeitsplatz spricht weiter direkt mit der zentralen PostgreSQL;
  Rechte werden dort erzwungen (Rollen, Serverfunktionen, Row-/Column-Level-Rechte), nicht nur im Programm. Ein
  NexTube-Serverdienst aus derselben Codebasis übernimmt Dateien, Synchronisierung, Update-Bereitstellung, Sicherung,
  Monitoring und zentrale Protokolle; er rechnet nie CAD. Ein eigener API-Server kommt erst, wenn eine Messung oder
  Sicherheitsprüfung ihn verlangt; die Schnittstellen werden dafür versioniert beschrieben.

## E-17 Ordnerabgleich nur noch pflegen

- **Entscheidung (Patrick 25.12.2026, D4):** Die Betriebsart „PostgreSQL je PC + Abgleich über gemeinsamen Ordner“
  bleibt lauffähig und bekommt Fehlerbehebungen, aber keine neuen Mehrplatzfunktionen. Neue Mehrplatz- und
  Offlinefunktionen (Vorgangs-Warteschlange, Teilspiegel, serverseitige Rechte) nur im Serverbetrieb, der Standard
  ab mehreren Plätzen wird. Der Umstieg lokal → Server bleibt über `server_uebernahme`.
