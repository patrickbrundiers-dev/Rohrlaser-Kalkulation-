# Entwicklung: einrichten, testen, veröffentlichen

Stand 29.11.2026 (0.9.567). Regeln für die Arbeit stehen in [AGENTS.md](../../AGENTS.md), Grundentscheidungen in
[docs/entscheidungen/](../entscheidungen/README.md).

Zusammenarbeit von Claude und GitHub Copilot (seit 02.12.2026): Kurzanleitung
[ANLEITUNG_CLAUDE_UND_COPILOT.md](ANLEITUNG_CLAUDE_UND_COPILOT.md), Abläufe in [PROZESSE/](PROZESSE/KI_ZUSAMMENARBEIT.md),
Aufträge in `KI_AUFTRAEGE/`, Berichte in `KI_BERICHTE/`, Vorlagen in `VORLAGEN/`, Konzepte in `ARCHITEKTUR/`.

## Aufbau des Repositorys

| Ordner | Inhalt |
|---|---|
| `programm/rohrlaser/` | Das Programm (rund 700 Module, flach; Bereiche über Dateinamen: `rechnen*`, `nesting_*`, `step_*`, `server_*`, `db_*`, `lizenz*`, `update*`, `fenster_*` …) |
| `programm/step_messung/` | STEP-Messung (OpenCascade), läuft als eigenes `STEP-Import.exe` |
| `programm/rl_auslastung/` | Eigenes Programm NexTube Auslastung (eigenes Release, `auslastung.yml`) |
| `programm/installer/` | Inno-Setup-Skripte (Arbeitsplatz `rohrlaser.iss`, Server `server.iss`) |
| `programm/*.spec`, `kompilieren.py`, `update_paket.py`, `release_pruefen.py` | Windows-Bau, Cython, Update-Pakete, Prüfung vor dem Veröffentlichen |
| `tests/` | Testskripte (je Datei ein Prozess, ohne Testframework), Referenzdaten, `alle.py` |
| `werkzeuge/` | Hilfen für Entwicklung und Messung (`mit_pg.py`, Benchmarks, Lizenz-Werkzeug) |
| `anleitung/` | Erzeugt Bedienungsanleitung, Kurzanleitung und IT-Handbuch (PDF nie einchecken) |
| `docs/` | Prüfberichte (`system-audit/`), Datenbank, Server, Lizenz, diese Anleitung |

## Lokal einrichten (Windows oder Linux)

1. Python 3.12 installieren (genau diese Hauptversion, so baut auch der Workflow).
2. `pip install -r requirements.txt -r programm/requirements.txt -r requirements-dev.txt` (alle Versionen fest).
3. PostgreSQL 16 bereitstellen: unter Linux das Paket `postgresql-16`, unter Windows reicht das mitgelieferte
   `pgsql/` aus einem Programmordner. Den Ordner mit `initdb`/`postgres` in `ROHRLASER_PG_BIN` eintragen.
4. Programm starten: `python programm/start.py`.

Tests nie gegen Produktivdaten: `werkzeuge/mit_pg.py` startet für jeden Lauf einen eigenen Prüfserver in einem
Zeitordner und löscht ihn danach.

## Tests

| Zweck | Befehl |
|---|---|
| Alle schnellen Tests | `python werkzeuge/mit_pg.py -- python tests/alle.py` |
| Ein Teil (wie im Workflow) | `… tests/alle.py --teil 1/3` |
| Mit den langsamen Tests | `… tests/alle.py --langsam` |
| Nur bestimmte Tests | `… tests/alle.py --nur kalkulation step_referenz` |
| Eine Datei direkt | `QT_QPA_PLATFORM=offscreen python tests/test_xyz.py` |
| STEP-Referenz mit Bericht | `python werkzeuge/mit_pg.py -- python tests/test_step_referenz.py --bericht STEP-Testbericht.json` |
| Abnahme mit Protokoll | `python werkzeuge/mit_pg.py -- python tests/test_abnahme.py --protokoll Abnahmeprotokoll.md` |
| Lint | `ruff check programm tests werkzeuge anleitung` |

`initdb` verweigert root. Im Cloud-Container deshalb:
`runuser -u nobody -- env HOME=/tmp QT_QPA_PLATFORM=offscreen python3 tests/test_xyz.py`.

Reproduzierbare Testumgebung unter Linux mit einem Befehl (C-2026-001 Paket 0, 03.12.2026):
`werkzeuge/testumgebung.sh einrichten` legt ein venv mit Python 3.12 und den festen Versionen aller drei
requirements-Dateien an und installiert fehlende Systempakete (libegl1 …, postgresql-16); `werkzeuge/testumgebung.sh
pruefen` zeigt, was fehlt; `werkzeuge/testumgebung.sh alle --nur muster` bzw. `… test tests/test_xyz.py` startet Tests
über `mit_pg.py` (als root automatisch als `nobody`). Ohne `olefile` sind `.msg`-Mails unlesbar, ohne `cadquery-ocp`
bleibt z. B. `tests/test_mail.py` an der Meldung „STEP-Import.exe wurde nicht gefunden“ hängen.

## Prüfungen auf GitHub

| Workflow | Wann | Was |
|---|---|---|
| `paket.yml` Jobs `teil` (3×), `pruefen`, `tests` | jeder PR, sobald nicht mehr Entwurf, und jeder Push auf `main` (Stand nach dem Merge, SYS-010) | Tests gegen PostgreSQL 16, STEP-Referenz, ruff, Abnahme, Anleitung/IT-Handbuch erzeugen, „Anleitung geändert?“. `tests` ist der Pflicht-Check |
| `paket.yml` Job `meldung` | nur wenn der Lauf nach einem Merge auf `main` rot ist | legt das Issue „Prüfung auf main rot“ an oder ergänzt es |
| `paket.yml` Jobs `teil`, `pruefen`, `tests` (von Hand) | beim Sammel-Release | wie oben, zusätzlich die langsamen Tests (`--langsam`) |
| `paket.yml` Job `windows` | nur von Hand (Sammel-Release) | Windows-Bau, Selbsttests, Signatur, Update-Test, Setup, Testkanal `update-test` |
| `paket.yml` Job `auslastung` | nur von Hand (Sammel-Release) | Rohrlaser-Auslastung aus demselben Commit bauen und mit der Kalkulation abgleichen (ohne Veröffentlichung) |
| `paket.yml` Job `produktiv` | nach Patricks Freigabe: Environment `produktiv` (nur solange das Repo öffentlich ist) oder Start mit `freigabe_lauf` | Release `aktuell`, fester Tag `v0.9.x`, Update-Datei `.rlupdate`, Update-Dateien `update-dateien`, Download |
| `pruefung.yml` | wöchentlich, von Hand; PRs an Paketlisten | Tests aus `tests/pg_liste.txt` (nur wöchentlich/von Hand, C-2026-006 P1), `pip-audit` (Paketlisten), Testabdeckung (nur wöchentlich/von Hand) |
| Eigener Runner (C-2026-006 P4) | nur wenn das Repository privat ist und die Variable `CI_RUNNER` gesetzt ist | `teil`, `pruefen`, `postgres`, `abdeckung` laufen dann auf dem isolierten eigenen Runner ([RUNNER_ANLEITUNG.md](PROZESSE/RUNNER_ANLEITUNG.md)); Jobs mit Secrets, Windows und Veröffentlichen immer bei GitHub. Variable löschen = zurück zu GitHub |
| `dependabot.yml` | monatlich | Vorschläge für neue Versionen der GitHub Actions (PRs `dependabot/…`, Merge nur nach Freigabe) |
| `fenster-windows.yml` | PRs an der Fensterverwaltung | Fensterprobe unter echtem Windows |
| `auslastung.yml` | nur von Hand | Job `windows` baut und prüft; Job `veroeffentlichen` (Release Auslastung) erst nach Freigabe im Environment `produktiv` |

## Veröffentlichen

Ablauf nach Entscheidung E-04 (Staging vor jedem produktiven Release):

1. Fertige PRs sind auf `main` gemergt (jeweils mit grünem `tests`), die Version ist hochgezählt.
2. Patrick: Actions → Paket → Run workflow, Zweig `main`, Kanal `produktiv`.
3. Job `windows` baut und prüft, legt den Stand in den Testkanal `update-test` (Dateiliste mit Adresse
   `update-test`, dieselben Pakete) und speichert alle Dateien als Artefakt `Freigabe-Paket` (14 Tage).
4. Patrick prüft am Staging-PC. Das Programm lädt seit 01.12.2026 nichts aus dem Internet: die Test-Update-Datei
   `Rohrlaser-Update.rlupdate` aus dem Artefakt `Freigabe-Paket` am Lauf (der Release `update-test` enthält nur
   Dateiliste, Signatur und Pakete für das Online-Update) auf einem freigegebenen PC herunterladen und am Staging-PC unter Hilfe → Update-Center → „Update aus .rlupdate installieren …“
   einspielen. `RL_UPDATE_QUELLE` darf nur auf einen Ordner oder eine Datei zeigen. Für eine Neuinstallation liegen
   Setup und ZIP im Artefakt am Lauf.
5. In Ordnung: im Lauf **Review deployments → produktiv → Approve and deploy**. Nicht in Ordnung: **Reject**, nichts
   geht online; Fehler beheben, neuer Lauf.
6. Job `produktiv` prüft die Prüfsummen und veröffentlicht genau diese Dateien: Release `aktuell`, fester Release
   `v0.9.x` (nie überschrieben, nicht „Latest“), Update-Datei `Rohrlaser-Update.rlupdate`, Update-Dateien
   `update-dateien` und Download `download` im Repository `Rohrlaser-Updates`. Die Programme greifen darauf nicht
   zu; die Firma holt die `.rlupdate`-Datei von Hand und legt sie in den Update-Ordner im Firmennetz.

**Zweiter Freigabeweg** (C-2026-006 P2, Pflicht sobald das Repository privat ist; privat gibt es mit Free/Pro/Team
keine Required reviewers, deshalb läuft der automatische Weg dann nicht): statt Schritt 5 startet Patrick
Actions → Paket → Run workflow, Zweig `main`, Kanal `produktiv`, Feld `freigabe_lauf` = ID des geprüften Laufs (Zahl
aus der Adresse `…/actions/runs/<ID>`). Der Lauf baut nichts, prüft den Bau-Lauf (Paket, von Hand, `main`, Job
`windows` grün, Commit auf `main`), lädt dessen `Freigabe-Paket` und veröffentlicht es wie Schritt 6. Nur Patricks
Konto darf so starten. Das Artefakt hält 14 Tage, danach neuer Bau-Lauf. Für Rohrlaser Auslastung gilt dasselbe mit
Actions → Auslastung → Run workflow und `freigabe_lauf`.

Kanal `test` (auch von anderen Zweigen) bestückt nur `update-test`, ohne Freigabe-Schritt. Solange ein Lauf auf die
Freigabe wartet, wartet ein neu gestarteter Lauf dahinter.

Zurück auf eine ältere Version: Setup bzw. ZIP aus dem Release `v0.9.x` installieren (Daten bleiben erhalten).
Ein Update geht nie rückwärts.

## Geheimnisse

Liegen nur als Repository-Secrets (`SIGNATUR_PFX`, `SIGNATUR_PFX_PASSWORT`, `UPDATE_SIGNATUR`, `UPDATES_TOKEN`) bzw.
bei Patrick (privater Lizenzschlüssel). Nie einchecken; `.gitignore` sperrt `*.pem` und `*.lizenz`,
`release_pruefen.py` sucht vor jedem Veröffentlichen nach Schlüsseln und Secret-Werten im Paket.
