# Risiken

| Nr. | Risiko | Wahrsch. | Wirkung | Maßnahme |
|---|---|---|---|---|
| R-01 | Rechenergebnisse ändern sich unbemerkt beim Umbau | mittel | hoch | Golden Master R1–R8 im Pflicht-Check, bitgleich-Regel, Schattenbetrieb, Codex |
| R-02 | Fachliche Sollwerte fehlen (nur synthetische Referenzen) | hoch | hoch | Praxisfälle RS-3 von Patrick; bis dahin keine Rechenänderung ohne Vorher/Nachher |
| R-03 | Datenverlust bei Offline-Sync oder Migration | niedrig | sehr hoch | Vorgänge erst nach Bestätigung löschen, Konflikte mit beiden Fassungen, Sicherung + Probe vor jeder Migration |
| R-04 | Mitarbeiter-Login umgeht Programmrechte (SYS-001/L05) | mittel | hoch | M2.1 vor breitem Rollout |
| R-05 | Großer Umbau bricht Cython-Bau, Update-Dateiliste, parallele PRs | mittel | hoch | kein Massenumzug, Weiterleitungsmodule, `FRUEHERE_MODULE`, kleine PRs |
| R-06 | Windows-/Mehrplatzverhalten im Container nicht prüfbar | hoch | mittel | Windows-Abnahme-Checkliste, Feldtest, Staging-PC |
| R-07 | 50 Benutzer überlasten Verbindungen/Sperren | mittel | mittel | Grenzen je Login, Messung, Pool nur nach Befund |
| R-08 | Speicherwachstum (Dateien bis 8-fach, Sicherungen doppelt) | hoch | mittel | M6, Messung am PC |
| R-09 | Repository öffentlich (SYS-009) | – | mittel | Entscheidung Patrick (ruht seit 06.12.) |
| R-10 | Abhängigkeit von klassischem Outlook (COM), neues Outlook ohne COM | mittel | mittel | Graph-Weg als Option dokumentieren, Entscheidung bei Wechsel |
| R-11 | Zwei Betriebsarten verdoppeln Testaufwand | hoch | mittel | Ordnerabgleich einfrieren (D4) |
| R-12 | Codex-Prüfung verzögert Meilensteine | mittel | niedrig | Prüfauftrag je Meilenstein früh bereitstellen |
| R-13 | Überschneidung mit laufenden Plänen (S0–S10, Update-Plan 24.12.) | mittel | mittel | S0–S10 als Teil von M2, Abstimmung über Thread-Nachrichten |
