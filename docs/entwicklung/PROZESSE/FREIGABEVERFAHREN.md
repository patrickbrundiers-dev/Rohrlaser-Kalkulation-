# Freigabeverfahren

Wer was freigibt. Regeln: [AGENTS.md](../../../AGENTS.md) Abschnitte 1, 6 und 7. Entscheidungen:
[E-12, E-13](../../entscheidungen/README.md).

## Was Patrick freigibt

| Was | Wie | Wer setzt danach um |
|---|---|---|
| Auftrag (Analyse → Umsetzung) | Freigabestatus im Auftrag, Label `ready-for-claude`, oder Auftrag im Projekt-Thread | Claude (oder Copilot bei niedrigem/mittlerem Risiko) |
| Plan für Hochrisiko-Bereiche | „Freigabe“ im Thread oder am Issue | Claude |
| **Merge eines PRs** | „Merge“/„freigegeben“ im Projekt-Thread oder als Kommentar am PR, oder Patrick mergt selbst | Claude mergt eigene PRs nach Freigabe; Copilot und Codex nie |
| Release | Actions → Paket → Run workflow; danach Review deployments → `produktiv` oder (privat) Run workflow mit `freigabe_lauf` | nur Patrick |
| Rulesets, Rechte, Secrets, Labels, Workflows mit Releasewirkung | Patrick selbst oder ausdrückliche Freigabe je Änderung | Patrick bzw. Claude mit Freigabe |

Voraussetzungen für einen Merge: `tests` grün (per Ruleset erzwungen), kein Konflikt, KI-Review-Befunde erledigt oder
begründet, Versionsregel (direkt vor dem Merge `main` + 1).

## Merge-Regel (E-13)

Bis 02.12.2026 galt eine Dauerfreigabe: Claude mergte eigene PRs nach grünem `tests` (E-01). Mit diesem Auftrag ist
das auf **Freigabe je PR durch Patrick** umgestellt. Eine Dauerfreigabe für einen bestimmten Zeitraum oder eine
bestimmte Art von PR (z. B. „Supportpakete bis zum nächsten Sammel-Update“) kann Patrick ausdrücklich erteilen; sie
gilt nur, wenn sie mit Datum und Umfang in AGENTS.md Abschnitt 6 eingetragen ist.

## GitHub-Schutz: heute und vorbereitet

Ruleset „main schützen“ (Stand 02.12.2026):

| Einstellung | heute | Ziel laut Auftrag | Hinweis |
|---|---|---|---|
| Pull Request erforderlich | ja | ja | – |
| Pflicht-Check `tests` | ja | ja | – |
| Branch aktuell halten (strict) | nein | empfohlen | Jeder PR müsste vor dem Merge `main` hereinholen und neu testen; bei vielen parallelen PRs viele zusätzliche Läufe |
| Force-Push verboten | ja | ja | – |
| Löschen verboten | ja | ja | – |
| Review-Diskussionen auflösen | **ja (seit 02.12.2026)** | ja | von Patrick eingeschaltet; Review-Kommentare (auch von Copilot/Codex) müssen vor dem Merge aufgelöst sein |
| Umgehung (Bypass) | keine | keine | – |
| Pflicht-Freigaben (Anzahl) | 0 | 0 | Patrick kann eigene PRs nicht freigeben (gleiches Konto) |
| Code-Owner-Freigabe | nein | später | CODEOWNERS ist angelegt, Pflicht erst mit zweitem menschlichem Prüfer |
| Automatisches Copilot-Review | nein | optional | Ruleset-Regel „Copilot code review“, verbraucht Copilot-Kontingent |

**„Review-Diskussionen auflösen“ (von Patrick am 02.12.2026 eingeschaltet, zum Nachlesen):** GitHub → Repository → Settings → Rules →
Rulesets → „main schützen“ → bei „Require a pull request before merging“ den Haken **„Require conversation
resolution before merging“** setzen → unten „Save changes“. Sonst nichts ändern (Pflicht-Freigaben bleiben 0).
Claude kann Rulesets technisch nicht ändern (kein Schreibzugriff über die Sitzung).

Änderungen am Ruleset macht nur Patrick (Einstellungen → Rules → Rulesets → „main schützen“) oder Claude nach
ausdrücklicher Freigabe genau dieser Änderung.

## Release

Unverändert nach E-04: Sammel-Release nur von Hand durch Patrick, Testkanal `update-test`, Freigabe im Environment
`produktiv`. Zweiter Weg ohne Environment-Reviewer (C-2026-006 P2, Pflicht wenn das Repository privat ist):
Patrick startet Paket bzw. Auslastung erneut mit `freigabe_lauf` = ID des geprüften Laufs; nur sein Konto darf das.
Ein PR löst nie ein produktives Release aus. KI startet kein Release und gibt nie frei.
