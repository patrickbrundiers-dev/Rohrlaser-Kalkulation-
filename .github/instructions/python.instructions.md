---
applyTo: "**/*.py"
---
# Python im ganzen Repository

- Python 3.12, PySide6 (Qt). Versionen fest in `requirements.txt`, `programm/requirements.txt`, `requirements-dev.txt`;
  neue Pakete nur mit Begründung im PR (Lizenz, Größe, offline nutzbar, kein Netzzugriff beim Import).
- Lint: `ruff check programm tests werkzeuge anleitung` (Regeln in `ruff.toml`), keine `# noqa` ohne Grund.
- Namen und Texte auf Deutsch, wie im übrigen Code. Anzeigetexte für das ERP über `erp.t()`/`erp_t()`.
- Suchen ohne Groß-/Kleinschreibung über `suchtext()`.
- Kein neuer Netzwerkcode (`urllib`, `requests`, `http.client`, `socket` nach außen, `webbrowser` mit Internetadresse).
- Fehler nicht still verschlucken: protokollieren (`protokoll`) oder dem Benutzer melden.
- Lange Arbeiten nicht im Qt-Hauptthread (Hintergrund über `hintergrund.py`), Fenster dürfen nicht hängen.
- Wird ein Modul in `programm/rohrlaser` oder `programm/step_messung` gelöscht: Namen in `update.FRUEHERE_MODULE`.
- Optimierungen müssen bitgleiche Ergebnisse liefern; sonst Patrick fragen.
