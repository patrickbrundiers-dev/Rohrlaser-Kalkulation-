# Wo SQLite nach dem Datenbank-Auftrag noch vorkommt (Stand 03.12.2026, Systemaudit SYS-019)

Die Hauptdaten liegen nur noch in PostgreSQL (je PC ein eigener Server, `pg_lokal`). Es gibt keinen Rückfall auf
SQLite und keinen Menüpunkt dafür. SQLite bleibt nur als **Dateiformat**. Jede Stelle unten ist bewusst so.

| Stelle | Wozu | Warum SQLite |
| --- | --- | --- |
| `datenspeicher.umstellen`, `Datenbank.__init__` | alte Datendatei einmal nach PostgreSQL übernehmen | Bestand vor 0.9.407 ist eine SQLite-Datei |
| `Datenbank.sicherung`, `db_kopie.pg_nach_sqlite` | jede Sicherung als Datei (dazu `.pgdump`, Schritt 4) | auf jedem PC lesbar und prüfbar, auch ohne PostgreSQL |
| `Datenbank.wiederherstellen`, `db_kopie.sqlite_nach_pg` | Sicherung, Export, Abbild einlesen | einziger Rückweg, geprüft (ein Abbild wird erst zur Datei) |
| `pruef_wiederherstellung` | wöchentliche Probe der neuesten Sicherung | prüft genau die Datei, die man zurückholen würde |
| `Datenbank.exportieren` | Umzug, Weitergabe (ZIP mit Datendatei) | Format für andere Rechner und Versionen |
| `teilen` (gemeinsamer Ordner) | Austauschdateien der Kollegen | alte und neue Versionen müssen sie lesen |
| `archiv` | Jahresarchiv alter Angebote | eigenständige Datei je Jahr |
| `dauermerker` (Daten/Rechenmerker) | Angebots-Cache je PC | Zwischenspeicher, kein Datenbestand |
| `pg_abbild` | Abbild neben jeder Sicherung zurückholen: Probe-Datenbank → SQLite-Datei → einlesen | ein einziger, geprüfter Rückweg für alle Sicherungen |
| `server_uebernahme` | Daten eines Arbeitsplatzes (Sicherung/Export) auf den zentralen Server übernehmen; Stand des Servers vorher als SQLite-Datei sichern | Quelle ist eine Sicherungs-/Exportdatei; Sicherung auf jedem PC lesbar |
| `server_uebertragen` | Export vom Server für einen Arbeitsplatz (Einstellungen je Platz/Benutzer umbenennen) | Exportformat wie `Datenbank.exportieren` |
| `db_verbindung.SqliteVerbindung` | Zugriff auf die Dateien oben | dieselbe Schicht wie für PostgreSQL |
| Fehlerklassen (`DbFehler` erbt von `sqlite3.DatabaseError`) | bestehende `except sqlite3.…` greifen weiter | reine Klassenhierarchie, kein Datenzugriff |

Entfernt in Schritt 6: Schnellprüfung der SQLite-Datendatei beim Start (`PruefLauf`, `PRAGMA quick_check`), die mit
PostgreSQL nie mehr lief; veralteter Hinweis „Datenbank wird modernisiert“ in der Anleitung.

Nicht SQLite: Notbetrieb-Spiegel (`notbetrieb`) ist ein `pg_dump`-Abbild, der Notbetrieb selbst läuft im
eingebetteten PostgreSQL dieses PCs.

## Ausnahme: Rohrlaser Auslastung (Patrick 03.12.2026)

Rohrlaser Auslastung ist ein eigenes Programm mit eigenem Datenspeicher und bleibt bewusst bei SQLite als Standard
(Entscheidung nach Systemaudit SYS-019, Empfehlung übernommen):

| Stelle | Wozu | Warum SQLite |
| --- | --- | --- |
| `rl_auslastung/speicher.py`, `rl_auslastung/daten.py` | Datenspeicher der Auslastung (Aufträge, Planung, Einstellungen) | kleiner Datenbestand; mehrere Werkstatt-Plätze teilen sich die Datei im gemeinsamen Ordner, PostgreSQL lässt sich nicht von mehreren PCs aus einem Netzordner öffnen |

- Wahlweise eingebettetes PostgreSQL je PC (Umstellen durch den Hauptadmin, `speicher.umstellen`); liegt die Datei im
  Netz, wird nicht umgestellt.
- Risiko: SQLite über SMB mit mehreren Schreibern kann bei Netzstörungen Sperr- oder Beschädigungsprobleme haben.
  Abhilfe: regelmäßige Sicherung (`Daten.sichern`), wenige gleichzeitige Schreiber, gemeinsamer Ordner auf einem
  stabilen Datei-Server (kein WLAN-Laufwerk).
- Austausch mit der Kalkulation nur über die CSV-Schnittstelle (`docs/schnittstelle-auslastung.md`).
