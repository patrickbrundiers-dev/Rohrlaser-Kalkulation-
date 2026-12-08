# Auftragsablauf

Vom Thema bis zum Merge. Rollen und Labels: [KI_ZUSAMMENARBEIT.md](KI_ZUSAMMENARBEIT.md).

## Einstieg

Patrick startet auf einem von drei Wegen:

1. **Direkt an Claude** im Projekt-Thread (wie bisher). Weiter bei Phase C; der PR nennt Datum und Wortlaut.
2. **Analyse durch Copilot:** Issue mit Vorlage „Copilot-Analyse“ anlegen und Copilot beauftragen (Copilot Chat mit
   Verweis auf das Issue oder Issue an Copilot zuweisen). Weiter bei Phase A.
3. **Fertiger Auftrag:** Issue mit Vorlage „Claude-Entwicklungsauftrag“ oder „Funktionswunsch“. Weiter bei Phase B/C.

## Phase A – Analyse (Copilot)

Copilot untersucht einen konkreten Bereich: Code lesen, Fehler suchen, Performance messen, Alternativen vergleichen,
Prüffälle vorschlagen. Ergebnis: Analysebericht nach [VORLAGEN/ANALYSEBERICHT.md](../VORLAGEN/ANALYSEBERICHT.md) unter
`KI_BERICHTE/ANALYSEN/`, verlinkt im Issue. Label `copilot-analysis`. Nur Lesen und Messen, keine Programmänderung.

## Phase B – Entwicklungsauftrag (Copilot)

Copilot schreibt daraus einen Auftrag nach [VORLAGEN/AUFTRAG.md](../VORLAGEN/AUFTRAG.md) unter
`KI_AUFTRAEGE/CLAUDE/` (über einen eigenen PR `copilot/auftrag-…` oder direkt als Issue-Text). Der Auftrag ist so
konkret, dass Claude ohne neue Grundsatzanalyse beginnen kann: Problem, nachgewiesene Ursache, gewünschtes
Verhalten, Lösung, Dateien, Umfang, Tests, Abnahmekriterien, Risiken, Rückfallstrategie.
Label `patrick-approval`. **Patrick gibt frei** (Freigabestatus im Auftrag, Label `ready-for-claude`).

## Phase C – Umsetzung (Claude)

Claude liest den ganzen Auftrag und die Regeln, prüft die Annahmen kurz am Code (Widersprüche werden gemeldet,
nicht übergangen), arbeitet auf `claude/…`, setzt die freigegebenen Änderungen um, lässt Tests laufen, passt Doku an
und öffnet einen PR als Entwurf (Vorlage ausfüllen, Issue verknüpfen). Label `claude-in-progress`, danach
„Ready for review“ und `ready-for-copilot-review`.

## Phase D – Unabhängige Prüfung (Copilot)

Copilot prüft den **Diff und die Tests**, nicht nur die Beschreibung: Funktion, Fehlerfreiheit, Sicherheit,
Performance, Datenbankverträglichkeit, Kompatibilität, Testabdeckung, Architektur, Doku, Regressionen. Hilfen:
Lese-Prüfer `code-reviewer`, `geometry-reviewer`, `security-reviewer` in `.github/agents/` (nur Lesen/Suchen);
Phasen A, B und eigene Umsetzungen übernimmt der Koordinator `rohrlaser-lead-engineer`. Ergebnis: Review am PR und
bei größeren Aufträgen Prüfbericht nach [VORLAGEN/PRUEFBERICHT.md](../VORLAGEN/PRUEFBERICHT.md). Label `copilot-review`.

## Phase E – Nachbesserung (Claude)

Claude prüft jeden Befund: bestätigte beheben, unbegründete mit Begründung beantworten. Danach erneute Prüfung
(Phase D) bis FREIGABEFÄHIG oder FREIGABEFÄHIG MIT HINWEISEN.

## Phase F – Freigabe (Patrick)

Patrick entscheidet über den Merge ([FREIGABEVERFAHREN.md](FREIGABEVERFAHREN.md)). Grünes `tests` allein ist keine
Freigabe. Nach dem Merge: Label `completed`, Issue schließen.

## Umgekehrt: Copilot-PR

1. Copilot entwickelt auf `copilot/…` (nur freigegebene Risikostufe), PR als Entwurf.
2. GitHub Actions prüft (`tests`).
3. Claude prüft unabhängig (Prüfbericht), Patrick sieht das Ergebnis im PR.
4. Copilot bessert nach.
5. Patrick prüft und gibt frei; Copilot mergt nie.
