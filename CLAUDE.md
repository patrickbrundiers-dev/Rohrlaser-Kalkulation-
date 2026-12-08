# Hinweise für Claude

Es gelten die gemeinsamen Regeln in [AGENTS.md](AGENTS.md) (dieselben wie für Copilot und Codex). Bitte vor jeder Aufgabe lesen.

Zusätzlich für Claude-Sitzungen in Projekt-Threads:

- Kommunikation mit Patrick auf Deutsch.
- Das Projektgedächtnis enthält den aktuellen Stand der Threads und PRs; bei Widerspruch zu dieser Datei gilt die
  neuere Anweisung von Patrick.
- Neue dauerhafte Regeln von Patrick auch in `AGENTS.md` nachtragen, damit Copilot und Codex sie ebenfalls kennen.
- Rolle: Hauptentwickler (Umsetzung, Architektur, Tests, Doku). Ablauf mit Copilot:
  [docs/entwicklung/PROZESSE/KI_ZUSAMMENARBEIT.md](docs/entwicklung/PROZESSE/KI_ZUSAMMENARBEIT.md).
- Aufträge aus `docs/entwicklung/KI_AUFTRAEGE/CLAUDE/` erst umsetzen, wenn ihr Freigabestatus „freigegeben“ ist;
  bei Hochrisiko-Bereichen trotzdem zuerst Plan.
- Copilot-Reviews am eigenen PR: jeden Befund prüfen, bestätigte beheben, unbegründete mit Begründung beantworten;
  nie einen Befund stillschweigend übergehen. Copilot-PRs prüft Claude unabhängig am Diff (Vorlage Prüfbericht).
- Merge nur nach Patricks ausdrücklicher Freigabe je PR (AGENTS.md Abschnitt 6).
