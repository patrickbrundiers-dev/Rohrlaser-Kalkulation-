# Entwicklung: einrichten, testen, veröffentlichen

Stand 29.11.2026 (0.9.567). Regeln für die Arbeit stehen in [AGENTS.md](../../AGENTS.md), Grundentscheidungen in
[docs/entscheidungen/](../entscheidungen/README.md).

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

## Prüfungen auf GitHub

| Workflow | Wann | Was |
|---|---|---|
| `paket.yml` Jobs `teil` (3×), `pruefen`, `tests` | jeder PR, sobald nicht mehr Entwurf | Tests gegen PostgreSQL 16, STEP-Referenz, ruff, Abnahme, Anleitung/IT-Handbuch erzeugen, „Anleitung geändert?“. `tests` ist der Pflicht-Check |
| `paket.yml` Job `windows` | nur von Hand (Sammel-Release) | Windows-Bau, Selbsttests, Signatur, Update-Test, Setup, Veröffentlichen |
| `pruefung.yml` | wöchentlich, von Hand, PRs an der Datenschicht | Tests aus `tests/pg_liste.txt`, Testabdeckung, `pip-audit` |
| `fenster-windows.yml` | PRs an der Fensterverwaltung | Fensterprobe unter echtem Windows |
| `auslastung.yml` | nur von Hand | Release NexTube Auslastung |

## Veröffentlichen

1. Fertige PRs sind auf `main` gemergt (jeweils mit grünem `tests`).
2. Actions → Paket → Run workflow, Zweig `main`, Kanal `produktiv` (oder `test` für den Vorabkanal).
3. Der Job `windows` baut, prüft und veröffentlicht: Release `aktuell` in diesem Repository, Update-Dateien und
   Download im öffentlichen Repository `Rohrlaser-Updates`.
4. Testinstallationen holen den Vorabkanal mit der Umgebungsvariable
   `RL_UPDATE_QUELLE=https://github.com/patrickbrundiers-dev/Rohrlaser-Updates/releases/download/update-test/Update.json`.

Geplant (Entscheidung E-04): erst Testkanal, dann Freigabe durch Patrick im Environment `produktiv`, dazu ein fester
Tag `v0.9.x` je Release.

## Geheimnisse

Liegen nur als Repository-Secrets (`SIGNATUR_PFX`, `SIGNATUR_PFX_PASSWORT`, `UPDATE_SIGNATUR`, `UPDATES_TOKEN`) bzw.
bei Patrick (privater Lizenzschlüssel). Nie einchecken; `.gitignore` sperrt `*.pem` und `*.lizenz`,
`release_pruefen.py` sucht vor jedem Veröffentlichen nach Schlüsseln und Secret-Werten im Paket.
