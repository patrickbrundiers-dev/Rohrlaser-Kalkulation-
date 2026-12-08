# Prüfbericht: Updates nur aus .rlupdate, keine Verbindung nach außen (0.9.603, PR #752)

Stand: 01.12.2026. Geprüft in der Cloud (Linux, PostgreSQL 16, Qt offscreen). Nicht unter Windows.

| # | Prüfpunkt | Ergebnis | Nachweis |
|---|-----------|----------|----------|
| 1 | Kein Internet-Code im Updatepfad (Desktop, Server, Auslastung) | erfüllt | `update.py` ohne urllib, http.client, ssl, socket. `update_netz.py` ist entfernt. Quelltext-Prüfung in `test_update`, `test_server_fernupdate`, `test_rlupdate_offline` |
| 2 | Adressen (http, https, ftp, file) als Quelle abgelehnt, auch `RL_UPDATE_QUELLE` und `RLA_UPDATE_QUELLE` | erfüllt | `test_update_offline`, `test_update_download`, `test_rl_auslastung` R13 |
| 3 | Keine Suche beim Start, einmalige und idempotente Migration der alten Einstellungen, alte Downloads verworfen | erfüllt | `test_update_offline` (Migration), `test_rlupdate_offline` Abschnitt 4 |
| 4 | Manifest mit Produkt, Komponente, Version, Update-ID, Herausgeber und Signatur; falsche Komponente, Produkt oder Mindestversion abgelehnt; keine Option „Signatur ignorieren“, auch nicht im Entwicklermodus | erfüllt | `test_rlupdate_offline` Abschnitt 2, `test_update_signatur`, `test_echtheit` |
| 5 | Datei-Härtung: ZIP-Bombe, Symlink-Eintrag, Path Traversal, doppelte Namen, Symlink oder Junction im Programmordner | erfüllt | `test_rlupdate_offline` Abschnitt 3, `test_update_haertung` |
| 6 | Server: erneute Prüfung am Server, Pflichtsicherung, Journal und Rollback, Sperre gegen parallele Updates, Rechte über den Login-Trigger, nur `<Ablage>/_Update`, `--quelle online` abgelehnt, lokales Update am Server mit demselben Kern | erfüllt | `test_server_fernupdate` mit echtem PostgreSQL und Rechner-Dienst |
| 7 | Desktop: „Update aus .rlupdate installieren …“ und Drag-and-drop über denselben Weg, Prüfdialog mit allen Angaben, Download-Knopf, Link und „Aus dem Internet bereitstellen“ entfernt | erfüllt | `test_update_center`, Vorher-Nachher-Bilder https://claude.ai/artifact/6ekyQeVCtjpQkdjxnDXoeT |
| 8 | Protokoll je Updateversuch (Update-ID, Version, Signatur, Benutzer, Ergebnis, Rollback), ohne Passwörter | erfüllt | Verlauf `update_verlauf.json`, Serverprotokoll Art `update`; Tests prüfen das Maskieren von Zugangsdaten |
| 9 | Keine sonstigen Verbindungen nach außen: Netzschutz in jedem Programmprozess, Fracht-Live, OCI/Shop, Browser-Links abgeschaltet | **für Python-Sockets erfüllt** | `test_rlupdate_offline`: Desktop von Anfang bis Ende mit 0 öffentlichen DNS-Abfragen und 0 öffentlichen Verbindungen. Server-Lauf unter Netzschutz: alle Verbindungen auf Loopback |
| 10 | Doku: Bedienungsanleitung, IT-Handbuch (Offline-Serverupdate, `Netz-intern.txt`, Schlüsselrotation, Fehlerbilder), AGENTS.md-Regel, Version und Neuerungen | erfüllt | `test_anleitung` grün |

## Was ausdrücklich offen ist

- **Kein Nachweis „vollständig offline“ unter Windows.** Nicht gelaufen sind:
  - Windows-Dienst und `Neustart.cmd`;
  - gesperrte Dateien unter Windows;
  - der Inno-Setup-Installer;
  - ein echter Paketmitschnitt (Firewall-Log oder Wireshark) am Arbeitsplatz und am Server.
  Empfehlung: einmal am Test-PC mit ausgehend gesperrter Firewall starten, ein Update einspielen und im Firewall-Log prüfen, dass nichts nach außen ging.
- Der Netzschutz wirkt auf Python-Sockets. PostgreSQL (libpq), Outlook (COM) und Windows selbst sind eigene Programme und werden davon nicht erfasst. Sie verbinden sich nur im Firmennetz.
- Plätze bis 0.9.602 suchen weiter online, bis sie 0.9.603 haben.
- Schon auf `main` rot, nicht durch diesen PR: `test_ui_update_1911` (Profil-Import).
- `test_server_rechnen` ist einmal beim Beenden abgestürzt (Segfault nach „alle Prüfungen bestanden“). Zwei weitere Läufe waren grün, auf `main` ebenfalls grün.

## Gelaufene Tests (alle grün)

- **Update und Lizenz**: `test_update`, `test_update_offline`, `test_rlupdate_offline` (neu), `test_update_center`, `test_update_download`, `test_update_haertung`, `test_update_klein`, `test_update_signatur`, `test_update_sperre`, `test_update_testplan`, `test_update_eigene_griffe`, `test_update_reste`, `test_echtheit`, `test_release_pruefen`, `test_quellcode_schutz`, `test_lizenz`, `test_lizenz2_fenster`, `test_lizenz_module`, `test_lizenz_sicherheit`, `test_lizenz_werkzeug`, `test_zugang_lizenz`.
- **Server**: `test_server_fernupdate`, `test_server_ablage`, `test_server_assistent`, `test_server_audit_2911`, `test_server_befunde_2911`, `test_server_betrieb`, `test_server_dienst`, `test_server_installation`, `test_server_mehrplatz`, `test_server_rechnen`, `test_server_update`, `test_server_verwaltung`, `test_server_uebertragen`, `test_server_uebernahme`, `test_zugang_server`.
- **Fracht, Kunden, Online-Preise**: `test_fracht`, `test_fracht_angebot`, `test_fracht_auto`, `test_fracht_test_2911`, `test_fracht_verpackung_2`, `test_onlinepreise`, `test_kunden_import`, `test_kundenverwaltung`, `test_kundenverwaltung_ui`, `test_anfrage_kunde_ui`.
- **Übrige**: `test_rl_auslastung`, `test_anleitung`, `test_diagnose_1811`, `test_ki_plattform`, `test_ki_bedienung`, `test_ordner_pruefung`, `test_support_1911`, `test_support_2411`, `test_support_2611`, `test_supportpaket_3011`, `test_stammdaten_pruefung`, `test_performance_update`, `test_system_update_1911`.
- `ruff check programm tests werkzeuge anleitung`: sauber.

Die ganze Suite `tests/alle.py` lief hier nicht. Sie läuft im Check `tests`, sobald der PR nicht mehr Entwurf ist.
