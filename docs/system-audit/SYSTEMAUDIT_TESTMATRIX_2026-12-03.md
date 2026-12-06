# Systemaudit A-2026-008 – Testmatrix (03.12.2026)

Stand `main` = `fa534ba`. Umgebung: Linux-Container, Python 3.13.18, PostgreSQL 16.15, PySide6 6.12 offscreen,
cadquery-ocp 8.0.1.1.0. Werte: **bestanden**, **fehlgeschlagen** (Befund), **nicht ausgeführt** (möglich, aber in
diesem Audit nicht gemacht), **nicht möglich** (Umgebung fehlt).

## 1. Komponenten

| Modulcluster | Prüftiefe in diesem Audit | Ergebnis | Belege / Befunde |
|---|---|---|---|
| Programmstart / Konfiguration | Einstiege gelesen, Netzschutz-Zeitpunkt | bestanden (Linux) | `start.py:8`; Windows-Start nicht möglich |
| STEP-Import-Unterprozess | Prozessgrenze gelesen, Fehlerpfade | fehlgeschlagen (Lücken) | SYS-007, SYS-020; `test_step_einheit` bestanden |
| STEP-Geometrie / Klassifizierung | nur vorhandene Berichte | nicht ausgeführt | STEP_KONTURABDECKUNG_3011, STEP_ENDEN_2911; offene Kette #792–#796 |
| Abwicklung / Fertigbarkeit | – | nicht ausgeführt | – |
| Nesting / Stangenoptimierung | Regressionstest | bestanden | `test_regression_ergebnisse` |
| Kalkulation / Preisbildung | Referenzaufträge | bestanden; Kanäle nicht ausgeführt | `test_referenz_kalkulation`; SYS-022 |
| Baugruppen / Schweißen | – | nicht ausgeführt | – |
| Anfrage / Outlook / Import | – | nicht möglich (Outlook COM) / nicht ausgeführt | offene PRs #783–#798 |
| Material-/Zukaufstamm | Serverrechte auf Stammdaten | bestanden | Probe: Stammdaten-Löschen abgelehnt |
| PostgreSQL / Datenspeicher | Verbindung, Verweise, Rollen | bestanden | `test_db_verbindung`, `test_db_verweise`, `test_db_neutral`, `test_pg_rollen` |
| Server / Dienst / Rechte | echter Server, direkte SQL-Verbindung | **fehlgeschlagen** | SYS-001 (Probe), `test_server_audit_2911` bestanden |
| Notbetrieb / Synchronisation | Code + Test | bestanden mit Befunden | `test_notbetrieb`; SYS-013/-014/-015 |
| Sicherung / Wiederherstellung | Code + Test (Rücksicherungsprobe im Container) | bestanden mit Befunden | `test_server_sicherung`; SYS-016/-017; Ersatzhardware nicht möglich |
| Lizenz | Tests | bestanden | `test_lizenz`, `test_lizenz_sicherheit` |
| Update / Paketierung | Code + Negativtests | bestanden | `test_update*`, `test_rlupdate_offline`, `test_echtheit`; SYS-018 |
| Netzschutz | Code + Probe | **fehlgeschlagen** | SYS-002/-003/-005/-006; `test_server_netz_aussen` bestanden |
| Auslastung | Kern-Test | bestanden; Datenspeicher abweichend | `test_auslastung_kern`; SYS-019 |
| UI / Module / Rechte | Modul-Rundgang | bestanden | `test_module_ausblenden` |
| Installer / Windows-Dienst | – | nicht möglich | SYS-021 |
| CI/CD / Lieferkette | Workflows, Ruleset, Läufe | fehlgeschlagen (Befunde) | SYS-010/-011/-012/-023; `test_ki_regeln`, `test_keine_geheimnisse` bestanden |
| Dokumentation / Betrieb | grep + Stichproben | fehlgeschlagen (Drift) | SYS-008, SYS-019 |

## 2. Pflicht-Szenarien (Abschnitt 6 des Auftrags)

| Nr | Szenario | Ergebnis | Begründung |
|---|---|---|---|
| 1 | Outlook-Anfrage mit STEP/PDF bis Versand | nicht möglich | kein Outlook (COM); Teile in offenen PRs |
| 2 | Anfrage ohne STEP bis Angebot | nicht ausgeführt | Zeit; Kandidat für Paket F |
| 3 | STEP mit allen Bauteilarten | nicht ausgeführt | nur Einheitenprobe (`test_step_einheit`) |
| 4 | Gravur, Gewinde, Mehrkörper, beschädigte Geometrie | nicht ausgeführt | Berichte 29.11./30.11. vorhanden, nicht wiederholt |
| 5 | Angebot → Auftrag → Rückmeldung → Nachkalkulation | nicht ausgeführt | SYS-022 |
| 6 | Nesting mit Wenden, Rest, Packeditor | nicht ausgeführt | Packplan #785 frisch gemergt |
| 7 | Materialanfrage mit Staffeln, Outlook-Versand | nicht möglich | Outlook |
| 8 | Zentraler Server mit 10–25 Benutzern | teilweise: Rechte mit 2 Logins geprüft (fehlgeschlagen, SYS-001); Last nicht möglich | `test_server_last` nur Probe-Plätze |
| 9 | Netz-/Serverausfall, Wiederanlauf, Konflikt | teilweise: `test_notbetrieb` bestanden; Abbruch nach jedem Schreibschritt nicht ausgeführt | SYS-013 |
| 10 | Backup, Integrität, Restore auf separatem System | teilweise: Rücksicherungsprobe im Container bestanden; separates System nicht möglich | SYS-016/-017 |
| 11 | Update gültig/ungültig/Hash/Komponente/beschädigt/Abbruch | bestanden (Linux, Tests); Windows-Dateisperren nicht möglich | `test_rlupdate_offline`, `test_update_haertung`, `test_update_signatur` |
| 12 | Modul aus: UI, Suche, Kürzel, Direktaufruf | bestanden | `test_module_ausblenden` (Rundgang) |

Zusätzliche Störfälle (Abschnitt 14): Nr. 1 (voller Datenträger), 2 (Prozessende), 3 (Uhrsprung) nur im Code
betrachtet (SYS-015, SYS-018); alle übrigen nicht ausgeführt.

## 3. Tatsächlich ausgeführte Tests

Befehl (als Benutzer `nobody`, Kopie des Repositorys):
`python3 werkzeuge/mit_pg.py -- python3 tests/alle.py -j 4 --nur <Muster>`

| Test | Lauf 1 | Lauf 2 (nach `libegl1`) |
|---|---|---|
| test_auslastung_kern, test_db_neutral, test_db_verbindung, test_db_verweise, test_echtheit, test_keine_geheimnisse, test_ki_regeln, test_lizenz_sicherheit, test_pg_rollen, test_referenz_kalkulation, test_regression_ergebnisse, test_server_audit_2911, test_server_last, test_server_netz_aussen, test_step_einheit, test_update_haertung, test_update_offline, test_update_signatur, test_zertifikate | bestanden | – |
| test_server_mehrplatz, test_server_zusammenarbeit | rot, allein grün | – |
| test_server_sicherung, test_server_fernupdate, test_notbetrieb, test_module_ausblenden | rot, allein grün | bestanden |
| test_update, test_rlupdate_offline, test_lizenz, test_zugang_server, test_server_betrieb | rot (`ImportError: libEGL.so.1`) | bestanden |

Summe: 30 Testdateien, alle bestanden, nachdem die fehlende Systembibliothek installiert war. Die ganze Suite lief
**nicht**. Weitere Prüfungen: `ruff check programm tests werkzeuge anleitung` bestanden; Registrierung `tests/alle.py`
vollständig.

Audit-Proben (keine Produktänderung):

| Probe | Ergebnis |
|---|---|
| `proben_2026-12-03/probe_netzschutz.py` | 15 Proben, 7 Befunde (SYS-002, -003, -005, -006) |
| `proben_2026-12-03/probe_serverrechte.py` | 16 Proben, 6 Befunde (SYS-001) |

## 4. Nur unter Windows bzw. echter Umgebung prüfbar

Installer und Deinstallation, Windows-Dienst/Aufgabenplanung und Neustart, ACL der Schlüsseldateien, gesperrte Dateien
und Virenscanner beim Update, WebClient/WebDAV (SYS-003), Outlook COM, Netzlaufwerk mit mehreren PCs (Auslastung
SQLite), Firewall-Log/Paketmitschnitt, Lasttest 10–25 Plätze, Restore auf Ersatzhardware, Skalierung 125/150 %.
