# Abnahme „Serverversion professionell ausbauen“ (Stand 0.9.567, ergänzt 0.9.837)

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

## Serverbetrieb robuster und besser (Plan 25.12.2026, S0–S9, ab 0.9.826)

Freigegeben von Patrick am 25.12.2026 („Ganzer Plan nach Empfehlung“, E1–E6). Gleiches Schema: automatischer Beleg mit
echtem PostgreSQL-Server, dazu was nur vor Ort geht (Windows-Checkliste W8–W12).

| # | Kriterium | Beleg (automatisch) | Vor Ort noch zu tun |
|---|-----------|---------------------|---------------------|
| S0 | Messung vor jedem Umbau | `test_server_bericht`: Bericht nur lesend, Zeilen vorher = nachher, unter 10 s trotz Sperre, anonymisiert | `--server bericht` am echten Server, ZIP an Patrick |
| S1 | Verlust bei Plattendefekt höchstens 5 Minuten | `test_server_wal`: WAL-Archiv, Basissicherung mit Probe, Zeitpunkt, zweites Ziel per SHA-256, Archivziel fehlt | W9 |
| S2 | Keine Eingabe geht bei Server-Ausfall verloren, Notbetrieb ohne Neustart | `test_eingaben_datei`, `test_notbetrieb`, `test_verbindung_waechter` | W10 |
| S3 | Oberfläche hängt nicht am Server, Grenzen je Login | `test_server_puls` | L4/L5 der Checkliste |
| S4 | Spiegel schlank | `test_teilspiegel`: Teil wenige KB, voll einmal am Tag je Platz | – |
| S5 | Störungen werden aktiv gemeldet | `test_server_ampel`, `test_server_puls` (Ampel über den Puls) | W8 |
| S6 | Leistung messbar | `test_server_leistung` | – |
| S7 | Ablage geprüft, Rückweg aus dem Notbetrieb vollständig | `test_server_ablage` (Ablage prüfen, atomares PDF), `test_notbetrieb` (Dateien, Rückkehr-Liste) | W10 |
| S8 | Server auf neuem Rechner wiederherstellbar | `test_server_wiederherstellen`: leerer Ordner, Zeitpunkt, Fingerabdruck gleich, Login mit altem Passwort | W11 |
| S9 | PostgreSQL-Versionen beherrscht | `test_server_pg_version`: Version, Weg 16 → 17 (CI) bzw. 16 → 16, Umstellen, Rückweg | W12 |

Windows-Testbau vor dem Merge von S9 (Lauf 4803, 26.12.2026): `werkzeuge/server_befehle_probe.py` am fertigen Programm grün,
nachdem `--server sichern` mit der Basis-Probe aus S1 zuerst hing (`pg_ctl start` mit gelesener Ausgabe erbt unter Windows
die Pipes; seit 0.9.836 ohne Pipes wie in `pg_lokal`). In der CI läuft PostgreSQL 17 nicht (kein Paket im Runner): dort prüft
`test_server_pg_version` den Weg 16 → 16; 16 → 17 bleibt für W12 vor Ort.

Was bewusst nicht automatisch passiert: kein Wechsel in den Notbetrieb ohne Knopf (E4), keine Übernahme offline geänderter
Stammdaten ohne Verwalter, kein Aufräumen der Ablage ohne Bestätigung (und nie löschend), keine Zeitpunkt-Rücksicherung
vom Arbeitsplatz aus, kein Hauptversionswechsel vor dem Update mit PostgreSQL 17, keine Indizes oder Autovacuum-Werte
aus der Leistungsmessung.
