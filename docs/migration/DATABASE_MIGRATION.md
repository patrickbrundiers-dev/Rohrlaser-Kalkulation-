# Datenbankmigration (M0)

## 1. Ausgangslage

Die vom Auftrag geforderte Migration zu PostgreSQL ist **bereits erledigt**: SQLite → PostgreSQL in 9 Phasen
(14.11.2026, #507–#515), danach „PostgreSQL Pflicht, kein SQLite-Rückfall“ (#575–#589), zentraler Server mit Übernahme
(#695, `server_uebernahme`: übernehmen/dazunehmen/vergleichen mit Zeilenvergleich und Rücknahme). Offen bleiben nur
Restpunkte, keine Grundmigration.

## 2. Restpunkte

| Nr. | Punkt | Vorgehen |
|---|---|---|
| DM-1 | Auslastung noch SQLite (bewusste Ausnahme) | nur nach eigener Entscheidung; Schema in der Kalkulations-PG ist vorbereitet (E-14 D-1) |
| DM-2 | Versionsspalte nicht in allen Tabellen | Schema +1 je Bereich, vorhandene Zeilen Version 1, Sicherung vorher |
| DM-3 | Stammdaten-Stände (gültig ab) | neue Tabellen neben den bestehenden, alte Spalten bleiben lesbar |
| DM-4 | Vorgangs-Warteschlange und Vorgangsprotokoll am Server | neue Tabellen, kein Umbau bestehender |
| DM-5 | Datei-Verweise nach SHA-256 | Migration in zwei Schritten: (a) Prüfsummen aller vorhandenen Dateien erfassen, nichts verschieben; (b) Kopien zusammenführen nur nach Bestätigung, Originale bleiben bis zur Probe |
| DM-6 | bytea auslagern | nur nach Messung der Größen am PC |
| DM-7 | PG 16 → 17 | Lebenszyklus-Paket S9 (`pg_upgrade` mit Probe) |

## 3. Regeln für jede Migration

1. Sicherung vorher, Rücksicherungsprobe, Zählung und Prüfsumme je Tabelle vorher/nachher (Werkzeug wie `server_sicherung`).
2. Nur vorwärts, aber jede Hebung verträglich mit der vorherigen Programmversion, solange möglich (Spalten ergänzen,
   nicht umbenennen/löschen).
3. Probelauf auf einer Kopie realer Daten (Patricks PC), Bericht mit Abweichungen.
4. Keine Originaldatei und keine Dokumentversion wird gelöscht, bevor die neue Ablage geprüft ist.
5. Schema-Nummer eindeutig hochzählen (AGENTS.md Abschnitt 2), `zugang_daten.SCHEMA` nie mitzählen.
