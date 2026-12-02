# KI-Zusammenarbeit: Claude und GitHub Copilot

Stand 02.12.2026 (Auftrag Patrick Nr. 002 „Gemeinsame KI-Entwicklungsarchitektur“ und „GitHub Copilot Integration“).
Regeln: [AGENTS.md](../../../AGENTS.md). Ablauf eines Auftrags: [AUFTRAGSABLAUF.md](AUFTRAGSABLAUF.md).
Freigaben: [FREIGABEVERFAHREN.md](FREIGABEVERFAHREN.md). Kurzanleitung:
[ANLEITUNG_CLAUDE_UND_COPILOT.md](../ANLEITUNG_CLAUDE_UND_COPILOT.md).

## Rollen

| Rolle | Wer | Aufgaben |
|---|---|---|
| Projektleiter | Patrick | Prioritäten, Freigabe von Aufträgen, Architekturentscheidungen, Merge-Freigabe, Releases |
| Hauptentwickler | Claude | Umsetzung freigegebener Aufträge, Architektur und Konzept, Fehlerbehebung, Tempo, Tests, Doku, PRs, Behebung von Copilot-Befunden, unabhängige Prüfung von Copilot-PRs |
| Unabhängiger Entwickler und Prüfer | GitHub Copilot | Analyse des Codes, Fehler- und Architektursuche, Recherche, Aufträge für Claude schreiben, abgegrenzte Aufgaben selbst umsetzen (nach Freigabe), unabhängige Prüfung von Claude-PRs, Prüfberichte |
| Weiterer Entwickler | Codex | wie bisher (E-05): Prüfungen und kleine Aufgaben auf `codex/…` |

Keine KI übernimmt Patricks Freigabeverantwortung. Ein KI-Review ist eine Prüfung, keine Freigabe.

## Was Copilot selbst umsetzen darf

| Risiko | Aufgaben | Ablauf |
|---|---|---|
| niedrig | Doku verbessern, zusätzliche Unit-Tests, UI-Kleinigkeiten, Performance messen, Fehlerberichte untersuchen, Code-Duplikate finden | eigener Zweig `copilot/…`, PR als Entwurf |
| mittel | neue Funktionen in abgegrenzten Modulen, Datenvalidierung, Schnittstellen testen, Anfrageverwaltung erweitern, Optimierungsalgorithmen benchmarken | Issue mit Ziel und Abnahmekriterien, Freigabe durch Patrick, dann PR |
| hoch | STEP-Abwicklungskern, Geometrieerkennung, Nesting, Datenbankschema, Serverarchitektur, Lizenz, Update, Installer/Release | **nur Analyse und Änderungsvorschlag**; Umsetzung erst nach ausdrücklicher Freigabe (meist als Auftrag an Claude) |

## Keine zusätzlichen API-Kosten

Die Zusammenarbeit läuft ausschließlich über GitHub und die vorhandenen Zugänge:

- **GitHub Repository, Issues, Pull Requests, Markdown-Auftrags- und Berichtsdateien** sind die einzige Schnittstelle
  zwischen Claude und Copilot. Es gibt keine direkte KI-zu-KI-Kommunikation.
- **Claude** arbeitet über die Projekt-Threads (claude.ai), wie bisher.
- **Copilot** arbeitet über Patricks Copilot-Zugang: Copilot Chat (VS Code oder github.com), Copilot-Code-Review
  (im PR rechts bei „Reviewers“ → Copilot) und – falls im Tarif enthalten – den Copilot-Coding-Agent (Issue an
  Copilot zuweisen). Diese Funktionen verbrauchen Kontingent aus dem Copilot-Tarif, verursachen aber keine
  zusätzlichen API-Kosten.
- **GitHub Actions** führt nur normale Tests und Prüfungen aus. Keine KI-API-Aufrufe in Workflows, keine KI-Server,
  keine Orchestrierungsdienste. Eine automatische Copilot-Prüfung jedes PRs (Ruleset-Regel „Copilot code review“)
  wird erst nach Patricks Freigabe und Prüfung des Tarifs eingeschaltet.
- In das **Programm** wird nichts davon eingebaut: Programm und Server bleiben ohne Internetverbindung.

## Labels und Statusablauf

Jede Aufgabe hat ein GitHub-Issue (Ausnahme: kleine Aufträge, die Patrick direkt im Projekt-Thread erteilt; dann
nennt der PR Datum und Wortlaut). Der Status steht als Label am Issue bzw. PR:

| Label | Bedeutung | gesetzt von |
|---|---|---|
| `copilot-analysis` | Copilot untersucht ein Thema | Patrick oder Copilot |
| `patrick-approval` | Entscheidung durch Patrick erforderlich | jeder |
| `ready-for-claude` | Auftrag freigegeben und für Claude vorbereitet | Patrick |
| `claude-in-progress` | Claude arbeitet am Auftrag | Claude |
| `ready-for-copilot-review` | Umsetzung wartet auf unabhängige Prüfung | Claude |
| `copilot-review` | Copilot prüft die Umsetzung | Copilot |
| `completed` | Aufgabe vollständig abgeschlossen (PR gemergt) | Patrick oder Claude nach Merge |
| `blocked` | Aufgabe ist blockiert (Grund im Kommentar) | jeder |

Vorhandene Labels bleiben: `bug` und `enhancement` beschreiben die Art, die neuen Labels den Status.

```
copilot-analysis → patrick-approval → ready-for-claude → claude-in-progress
      → ready-for-copilot-review → copilot-review → (Nachbesserung ↺) → patrick-approval → completed
                                                     blocked: jederzeit, mit Grund
```

Die Labels legt Patrick einmal an (oder gibt Claude dafür frei, siehe FREIGABEVERFAHREN.md); bis dahin steht der
Status als erste Zeile im Issue-Text.

## Nummern und Ablage

| Art | Nummer | Ablage |
|---|---|---|
| Analyse (Copilot) | `A-JJJJ-NNN` | `docs/entwicklung/KI_BERICHTE/ANALYSEN/A-JJJJ-NNN_kurztitel.md` |
| Auftrag an Claude | `C-JJJJ-NNN` | `docs/entwicklung/KI_AUFTRAEGE/CLAUDE/C-JJJJ-NNN_kurztitel.md` |
| Auftrag an Copilot | `P-JJJJ-NNN` | `docs/entwicklung/KI_AUFTRAEGE/COPILOT/P-JJJJ-NNN_kurztitel.md` |
| Prüfbericht | `R-JJJJ-NNN` | `docs/entwicklung/KI_BERICHTE/CODE_REVIEWS/R-JJJJ-NNN_pr<Nr>.md` |
| Performance-Bericht | `L-JJJJ-NNN` | `docs/entwicklung/KI_BERICHTE/PERFORMANCE/L-JJJJ-NNN_kurztitel.md` |

Die nächste Nummer ist die höchste vorhandene + 1 im jeweiligen Ordner. Vorlagen: [VORLAGEN/](../VORLAGEN/).
Kurze Prüfberichte dürfen auch nur als Review-Kommentar am PR stehen; der Ordner ist für Berichte, die bleiben sollen.

## Zweige

`claude/…`, `copilot/…`, `codex/…`, `patrick/…`. Keine Änderungen an fremden offenen Zweigen, kein Force-Push,
nichts direkt auf `main`. Ein Befund am fremden PR wird als Review-Kommentar gemeldet, nicht selbst eingespielt.
