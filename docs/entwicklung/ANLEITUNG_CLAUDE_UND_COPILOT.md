# Wie arbeite ich mit Claude und Copilot an der Rohrlaser Kalkulation?

Kurzanleitung für Patrick, spätere Mitarbeiter und weitere Entwickler. Ausführlich:
[PROZESSE/KI_ZUSAMMENARBEIT.md](PROZESSE/KI_ZUSAMMENARBEIT.md).

## Das Wichtigste in fünf Sätzen

1. **Claude** baut, **Copilot** prüft (und baut kleine, abgegrenzte Dinge), **Patrick** entscheidet.
2. Alles läuft über GitHub: Issues für Aufgaben, Pull Requests für Änderungen, Markdown-Dateien für Aufträge und Berichte.
3. Niemand schreibt direkt auf `main`; jeder arbeitet auf seinem Zweig (`claude/…`, `copilot/…`, `codex/…`, `patrick/…`).
4. Gemergt wird nur mit grünem Check `tests` **und** Patricks Freigabe; online geht eine Version erst über das Sammel-Release.
5. Es entstehen keine zusätzlichen API-Kosten: genutzt werden nur Claude (Projekt-Threads) und Patricks Copilot-Zugang.

## Einen Auftrag starten

| Ich will … | So geht's |
|---|---|
| etwas schnell umsetzen lassen | Im Claude-Projekt schreiben, wie bisher. Claude öffnet einen PR. |
| erst wissen, was los ist (Copilot Chat mit Agent `rohrlaser-lead-engineer`) | Issue → „New issue“ → **Copilot-Analyse**, Thema eintragen. Dann Copilot Chat: „Bearbeite Issue #… nach .github/copilot-instructions.md“ (oder Issue an Copilot zuweisen, falls im Tarif). |
| einen fertigen Auftrag an Claude geben | Issue „Claude-Entwicklungsauftrag“ (oft schreibt Copilot ihn). Wenn er passt: Label `ready-for-claude` setzen und Claude im Projekt sagen „Setze Auftrag #… um“. |
| einen Fehler melden | Issue „Fehlerbericht“, Version und Schritte angeben, keine Kundendaten oder Lizenzdateien anhängen. |

## Einen Pull Request prüfen lassen

- **Claude-PR von Copilot prüfen lassen:** im PR rechts bei „Reviewers“ **Copilot** auswählen. Für eine tiefere
  Prüfung in Copilot Chat: „Prüfe PR #… mit dem Agenten code-reviewer“ (Geometrie: `geometry-reviewer`,
  Sicherheit: `security-reviewer`). Claude liest die Befunde, behebt sie oder begründet, warum nicht.
- **Copilot-PR von Claude prüfen lassen:** im Claude-Projekt „Prüfe PR #… unabhängig“. Claude schreibt einen Prüfbericht.
- Ein KI-Review ist nie die Freigabe.

## Freigeben

- Im PR ist `tests` grün, Befunde sind erledigt, die Checkliste „Unabhängige Prüfung“ ist ausgefüllt.
- Patrick schreibt im Claude-Projekt „Merge #…“ (oder kommentiert am PR „freigegeben“). Claude holt `main`, zählt die
  Version hoch und mergt. Copilot und Codex mergen nie.
- Online geht es erst mit dem Sammel-Release (Actions → Paket → Run workflow), siehe [README.md](README.md).

## Wo liegt was?

| Was | Wo |
|---|---|
| Regeln für alle | `AGENTS.md` |
| Regeln nur für Claude / Copilot | `CLAUDE.md` / `.github/copilot-instructions.md` |
| Regeln je Bereich (STEP, Datenbank, Server …) | `.github/instructions/` |
| Copilot-Agenten: Koordinator `rohrlaser-lead-engineer`, Lese-Prüfer `*-reviewer` | `.github/agents/` |
| Vorlagen für Issues und PR | `.github/ISSUE_TEMPLATE/`, `.github/PULL_REQUEST_TEMPLATE.md` |
| Aufträge, Berichte, Vorlagen | `docs/entwicklung/KI_AUFTRAEGE/`, `KI_BERICHTE/`, `VORLAGEN/` |
| Abläufe | `docs/entwicklung/PROZESSE/` |
| Grundentscheidungen | `docs/entscheidungen/README.md` |

## Ein neuer Entwickler (Mensch oder KI) kommt dazu

1. `AGENTS.md` lesen, dann diese Anleitung und [README.md](README.md) (Einrichten, Tests).
2. Eigenes Zweig-Präfix in AGENTS.md eintragen lassen (Patrick).
3. Erste Aufgabe mit niedrigem Risiko (Doku, Tests), PR als Entwurf.
