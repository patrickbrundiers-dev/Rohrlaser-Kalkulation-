# Architektur

Grundentscheidungen stehen als ADR in [docs/entscheidungen/](../../entscheidungen/README.md) (E-01 …); dort werden
neue Architekturentscheidungen eingetragen, nicht hier doppelt. Dieser Ordner nimmt Architekturkonzepte auf, die
Copilot oder Claude vor einer Hochrisiko-Änderung vorlegen (`KONZEPT_JJJJ-MM-TT_kurztitel.md`).

Feste Eckpunkte (nie ohne Patrick ändern):

- Alle STEP-Auswertungen und Kalkulationen laufen lokal am Arbeitsplatz-PC.
- Der Server verwaltet und synchronisiert Daten; er misst keine STEP und kalkuliert nicht.
- PostgreSQL ist die Hauptdatenbank (E-07); SQLite nur für Austausch und Sicherung.
- Keine ausgehende Internetverbindung durch Programm oder Server; KI-Funktionen nur lokal (E-10).
- Updates nur über signierte `.rlupdate`-Dateien; keine Umgehung von Lizenz- oder Signaturprüfungen.
- Konturen immer 100 % wie die STEP (E-09).

Aufbau des Repositorys: [../README.md](../README.md).
