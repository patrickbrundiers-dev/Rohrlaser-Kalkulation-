"""Prüft die Regeldateien der KI-Zusammenarbeit (Claude + GitHub Copilot, Patrick-Auftrag 02.12.2026):

- AGENTS.md, CLAUDE.md und .github/copilot-instructions.md sind vorhanden und verweisen aufeinander; die
  Zweig-Präfixe claude/, copilot/, codex/, patrick/ stehen in AGENTS.md; Copilot mergt nie.
- Jede .github/instructions/*.instructions.md hat einen Kopf mit applyTo, jedes Muster trifft mindestens eine Datei.
- Jeder Agent in .github/agents/ hat name und description; die Prüf-Agenten (*-reviewer) haben nur read und search,
  der Koordinator rohrlaser-lead-engineer zusätzlich edit/shell, aber kein web; alle mergen nie.
- Jede Issue-Vorlage hat name und about.
- Alle relativen Markdown-Links und alle in Backticks genannten Repository-Pfade in den neuen Dateien existieren.
- Kein Workflow ruft eine KI-API auf (Zusammenarbeit ohne zusätzliche API-Kosten, keine KI in GitHub Actions);
  alle Actions sind auf Commit-SHA gepinnt, Dependabot prüft sie monatlich.
- Die Prozessdokumente und Vorlagen existieren, der Prüfbericht hat alle Pflichtabschnitte und Bewertungen.

Aufruf: python tests/test_ki_regeln.py
"""
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
GH = WURZEL / ".github"
ENTW = WURZEL / "docs" / "entwicklung"
FEHLER = []


def ok(text):
    print("OK    ", text)


def fehler(text):
    print("FEHLER", text)
    FEHLER.append(text)


def kopf(pfad):
    """YAML-Kopf (--- … ---) als einfache Schlüssel-Wert-Liste."""
    text = pfad.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    werte = {}
    for zeile in m.group(1).splitlines():
        if ":" in zeile:
            k, v = zeile.split(":", 1)
            werte[k.strip()] = v.strip().strip('"')
    return werte


def regeldateien():
    agents = (WURZEL / "AGENTS.md").read_text(encoding="utf-8")
    claude = (WURZEL / "CLAUDE.md").read_text(encoding="utf-8")
    copilot = (GH / "copilot-instructions.md").read_text(encoding="utf-8")
    for praefix in ("claude/", "copilot/", "codex/", "patrick/"):
        if f"`{praefix}…`" not in agents:
            fehler(f"AGENTS.md nennt das Zweig-Präfix {praefix} nicht")
    if "AGENTS.md" not in claude or "AGENTS.md" not in copilot:
        fehler("CLAUDE.md und copilot-instructions.md müssen auf AGENTS.md verweisen")
    if "copilot-instructions.md" not in agents:
        fehler("AGENTS.md verweist nicht auf .github/copilot-instructions.md")
    if "**Copilot und Codex mergen nie**" not in agents or "Nie mergen" not in copilot:
        fehler("Regel „Copilot mergt nie“ fehlt in AGENTS.md oder copilot-instructions.md")
    for satz in ("netzschutz.aktivieren()", ".rlupdate", "PostgreSQL ist die Hauptdatenbank", "100 % wie in der STEP"):
        if satz not in copilot:
            fehler(f"copilot-instructions.md: Grundregel fehlt ({satz})")
    ok("AGENTS.md, CLAUDE.md, copilot-instructions.md: Verweise, Präfixe, Grundregeln")


def instruktionen():
    dateien = sorted((GH / "instructions").glob("*.instructions.md"))
    if len(dateien) < 7:
        fehler(f"nur {len(dateien)} Bereichsanweisungen in .github/instructions/")
    for d in dateien:
        k = kopf(d)
        if not k or not k.get("applyTo"):
            fehler(f"{d.name}: Kopf mit applyTo fehlt")
            continue
        for muster in k["applyTo"].split(","):
            if muster == "**/*.py":
                continue
            treffer = list(WURZEL.glob(muster.rstrip("/") if not muster.endswith("**") else muster[:-3]))
            if not treffer:
                fehler(f"{d.name}: Muster {muster} trifft keine Datei")
    ok(f"{len(dateien)} Bereichsanweisungen mit gültigem applyTo")


def agenten():
    dateien = sorted((GH / "agents").glob("*.agent.md"))
    if not {"code-reviewer.agent.md", "geometry-reviewer.agent.md", "security-reviewer.agent.md",
            "rohrlaser-lead-engineer.agent.md"} <= {d.name for d in dateien}:
        fehler("Prüf-Agenten fehlen in .github/agents/")
    for d in dateien:
        k = kopf(d) or {}
        if not k.get("name") or not k.get("description"):
            fehler(f"{d.name}: name/description fehlt")
        werkzeuge = set(re.findall(r"[\w-]+", k.get("tools", "")))
        text = d.read_text(encoding="utf-8")
        if d.name.endswith("-reviewer.agent.md"):
            if not werkzeuge or werkzeuge - {"read", "search"}:
                fehler(f"{d.name}: Prüf-Agent nur mit read/search (kein edit/shell, die Dateien ändern können)")
        elif d.name == "rohrlaser-lead-engineer.agent.md":
            if werkzeuge - {"read", "search", "edit", "shell"}:
                fehler(f"{d.name}: nur read/search/edit/shell (kein web, keine weiteren Werkzeuge)")
            for pflicht in ("AGENTS.md", "alleinige Freigabestelle", "mergen", "KI_AUFTRAEGE/CLAUDE",
                            "PRUEFBERICHT.md", "ANALYSEBERICHT.md", "Hochrisiko"):
                if pflicht not in text:
                    fehler(f"{d.name}: Pflichtinhalt fehlt ({pflicht})")
        else:
            fehler(f"{d.name}: unbekannter Agent (Prüf-Agenten heißen *-reviewer, Koordinator rohrlaser-lead-engineer)")
        if "nie" not in text.lower() or "merg" not in text.lower():
            fehler(f"{d.name}: Hinweis „mergt nie“ fehlt")
    ok(f"{len(dateien)} Agenten: Prüfer nur Lesen/Suchen, Koordinator ohne Web")


def issue_vorlagen():
    dateien = sorted((GH / "ISSUE_TEMPLATE").glob("*.md"))
    namen = {d.name for d in dateien}
    for pflicht in ("bug_report.md", "feature_request.md", "copilot_analysis.md", "claude_development.md"):
        if pflicht not in namen:
            fehler(f"Issue-Vorlage {pflicht} fehlt")
    for d in dateien:
        k = kopf(d) or {}
        if not k.get("name") or not k.get("about"):
            fehler(f"{d.name}: name/about fehlt")
    ok(f"{len(dateien)} Issue-Vorlagen")


def dokumente():
    pflicht = ["PROZESSE/KI_ZUSAMMENARBEIT.md", "PROZESSE/AUFTRAGSABLAUF.md", "PROZESSE/FREIGABEVERFAHREN.md",
               "VORLAGEN/AUFTRAG.md", "VORLAGEN/PRUEFBERICHT.md", "VORLAGEN/ANALYSEBERICHT.md",
               "ANLEITUNG_CLAUDE_UND_COPILOT.md", "ARCHITEKTUR/README.md", "KI_AUFTRAEGE/CLAUDE/README.md",
               "KI_AUFTRAEGE/COPILOT/README.md", "KI_BERICHTE/ANALYSEN/README.md",
               "KI_BERICHTE/CODE_REVIEWS/README.md", "KI_BERICHTE/PERFORMANCE/README.md"]
    for p in pflicht:
        if not (ENTW / p).is_file():
            fehler(f"docs/entwicklung/{p} fehlt")
    bericht = (ENTW / "VORLAGEN/PRUEFBERICHT.md").read_text(encoding="utf-8")
    abschnitte = ["Zusammenfassung", "Geprüfte Dateien", "Gefundene Fehler", "Kritische Sicherheitsprobleme",
                  "Performanceauswirkungen", "Fehlende Tests", "Architekturabweichungen", "Dokumentationsmängel",
                  "Erforderliche Nachbesserungen", "Testergebnisse", "Restrisiken"]
    for i, a in enumerate(abschnitte, 1):
        if f"## {i}. {a}" not in bericht:
            fehler(f"Prüfbericht: Abschnitt {i}. {a} fehlt")
    for b in ("FREIGABEFÄHIG", "FREIGABEFÄHIG MIT HINWEISEN", "NACHBESSERUNG ERFORDERLICH", "NICHT FREIGABEFÄHIG"):
        if b not in bericht:
            fehler(f"Prüfbericht: Bewertung {b} fehlt")
    labels = (ENTW / "PROZESSE/KI_ZUSAMMENARBEIT.md").read_text(encoding="utf-8")
    for label in ("copilot-analysis", "ready-for-claude", "claude-in-progress", "ready-for-copilot-review",
                  "copilot-review", "patrick-approval", "completed", "blocked"):
        if f"`{label}`" not in labels:
            fehler(f"Label {label} nicht dokumentiert")
    ok("Prozessdokumente, Vorlagen und Labels vollständig")


def neue_dateien():
    return ([WURZEL / "AGENTS.md", WURZEL / "CLAUDE.md", GH / "copilot-instructions.md",
             GH / "PULL_REQUEST_TEMPLATE.md"]
            + sorted(GH.glob("instructions/*.md")) + sorted(GH.glob("agents/*.md"))
            + sorted(GH.glob("ISSUE_TEMPLATE/*.md")) + sorted(ENTW.rglob("*.md")))


def links_und_pfade():
    anzahl = 0
    for d in neue_dateien():
        text = d.read_text(encoding="utf-8")
        for ziel in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
            if ziel.startswith(("http://", "https://", "mailto:")):
                continue
            anzahl += 1
            if not (d.parent / ziel).exists():
                fehler(f"{d.relative_to(WURZEL)}: Link {ziel} zeigt ins Leere")
        # Repository-Pfade in Backticks (tests/…, werkzeuge/…, programm/…, anleitung/…) ohne Platzhalter
        for pfad in re.findall(r"`((?:tests|werkzeuge|programm|anleitung)/[^`\s*…<>]+)`", text):
            pfad = pfad.rstrip("/")
            if "MUSTER" in pfad or "xyz" in pfad:
                continue
            anzahl += 1
            if not (WURZEL / pfad).exists():
                fehler(f"{d.relative_to(WURZEL)}: Pfad {pfad} gibt es nicht")
    ok(f"{anzahl} Links und Pfade in den Regeldateien gültig")


KI_API = re.compile(r"api\.anthropic\.com|api\.openai\.com|generativelanguage\.googleapis|anthropics/claude-code-action"
                    r"|openai/|ANTHROPIC_API_KEY|OPENAI_API_KEY|models\.github\.ai|models\.inference\.ai", re.I)


def workflows_ohne_ki():
    uses = 0
    for d in sorted((GH / "workflows").glob("*.yml")):
        for nr, zeile in enumerate(d.read_text(encoding="utf-8").splitlines(), 1):
            if KI_API.search(zeile):
                # nur Fundstelle, nie den Zeileninhalt (könnte einen Schlüssel ins CI-Protokoll schreiben)
                fehler(f"{d.name}:{nr}: KI-API-Aufruf im Workflow")
            m = re.search(r"uses:\s*([^\s#]+)", zeile)
            if m and not m.group(1).startswith("./"):
                uses += 1
                if not re.search(r"@[0-9a-f]{40}$", m.group(1)):
                    fehler(f"{d.name}:{nr}: Action nicht auf Commit-SHA gepinnt ({m.group(1)})")
    if not (GH / "dependabot.yml").is_file() or "github-actions" not in (GH / "dependabot.yml").read_text("utf-8"):
        fehler(".github/dependabot.yml für github-actions fehlt")
    ok(f"keine KI-API-Aufrufe in .github/workflows, {uses} Actions auf Commit-SHA gepinnt")


def main():
    for pruefung in (regeldateien, instruktionen, agenten, issue_vorlagen, dokumente, links_und_pfade,
                     workflows_ohne_ki):
        pruefung()
    if FEHLER:
        print(f"\n{len(FEHLER)} Fehler")
        return 1
    print("\nAlle Prüfungen bestanden.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
