# Abnahme „Serverversion professionell ausbauen“ (Stand 0.9.567)

Auftrag von Patrick vom 29.11.2026, Betriebsart „beide, PostgreSQL zentral“. Pakete A bis E.
Jede Zeile nennt den Beleg (automatischer Test mit echtem PostgreSQL-Server) und was nur vor Ort geht.

| # | Kriterium | Beleg (automatisch) | Vor Ort noch zu tun |
|---|-----------|---------------------|---------------------|
| 1 | Server lässt sich auf einem sauberen System installieren | `test_server_assistent`, `test_server_installation`: Assistent Standard/Benutzerdefiniert/Erweitert/Update, Funktionstest, Wiederholen ab Schritt N, Pflichtschritt-Fehler mit Grund | Einmal auf einer frischen Windows-Server-VM mit `NexTube-Server-Setup.exe` (Handbuch A) |
| 2 | Clients einfach verbinden | `test_server_installation`: Serversuche per UDP mit Nonce und Fingerabdruck, Adresse prüfen, Name des PCs, Verbindungstest vor Anmeldung | Ein echter Arbeitsplatz im Firmennetz (Handbuch B) |
| 3 | Mindestens 25 gleichzeitige Benutzer | `test_server_last`: 25 Plätze × 4 Runden, keine Fehler, keine doppelte Nummer, 95 % unter 3 s (Prüfrechner); `--server lasttest` am echten Server | `lasttest --plaetze 25` auf der echten VM (Ziel: 95 % unter 1 s) |
| 4 | Kalkulationen und Datenbankzugriffe zuverlässig | `test_server_mehrplatz`, `test_server_zusammenarbeit`, `test_server_rechnen`, Regressionstests; Berechnungskern unverändert | – |
| 5 | Backups erstellen und wiederherstellen | `test_server_sicherung` (Probe, zweites Ziel, Zurückholen mit Ablage), `test_server_verwaltung` (Jetzt sichern über den Dienst) | Wiederherstellung einmal auf einer Test-VM üben (Handbuch E) |
| 6 | Updates inklusive Rollback | `test_server_update`: kein Heben ohne frische Sicherung, Sicherung „vor-update“ über den Dienst, Protokoll, `rollback` mit Sicherung „vor-rollback“ | Erstes echtes Update mit dem Assistenten (Art Update) |
| 7 | Serverausfälle ohne unkontrollierten Datenverlust | `test_server_stabilitaet`: Last + Dienst + Sicherung gleichzeitig, Neustart mitten in der Arbeit, Eingabe bei Ausfall gemerkt und nachgetragen, Abbruch beim Heben; `test_verbindung_waechter` | – |
| 8 | Administrationsoberfläche vollständig nutzbar | `test_server_verwaltung`: 7 Reiter (Status, Benutzer, Sitzungen, Anmeldungen, Arbeitsplätze, Protokolle, Sicherungen) mit allen Knöpfen | – |
| 9 | Gesamte Dokumentation erstellt | `test_it_handbuch`: IT-Handbuch und Handbücher A–E (`python anleitung/erzeuge_it_handbuch.py --alle ORDNER`); Bedienungsanleitung (`test_anleitung`) | – |
| 10 | Unabhängiger Administrator installiert nach Doku | – | Die IT installiert nur mit Handbuch A und B; Fragen und Lücken an Patrick |

## Sicherheit (Abschnitt 8 des Auftrags)

- TLS mit eigener Zertifizierungsstelle, `verify-ca`, Fingerabdruck-Vergleich (auch bei der Serversuche).
- Passwörter nur als SCRAM-SHA-256 im Server, Zugangsdatei ohne Passwörter, Protokolle ohne Passwörter.
- Rollen: Verwalter, Bearbeiten, Lesen (Zugangssystem); Anmeldeschutz nach Fehlversuchen je Kürzel und Adresse.
- Nur freigegebene Netze, Verwalter nur am Server-Rechner.

## Was bewusst nicht automatisch passiert

- Daten werden beim Deinstallieren nie ohne Bestätigung „DATEN LÖSCHEN“ und eine Kopie der Sicherung gelöscht.
- Kein Heben der Datenbank ohne gute, frische Sicherung.
- Kein Rückweg ohne vorherige Sicherung des jetzigen Stands.
