---
applyTo: "programm/rohrlaser/db_*.py,programm/rohrlaser/datenbank.py,programm/rohrlaser/datenspeicher.py,programm/rohrlaser/pg_*.py,programm/rohrlaser/zugang_daten.py,programm/rohrlaser/teilen*.py,programm/rohrlaser/archiv.py,tests/pg_liste.txt"
---
# Datenbank (Hochrisiko bei Schemaänderungen)

- **PostgreSQL ist die einzige Datenbank für Hauptdaten** (je PC eingebettet oder zentraler Server). SQLite nur als
  Austausch- und Sicherungsformat, kein SQLite-Rückfall.
- Schemaänderung nur nach Freigabe: `SCHEMA_VERSION` in `datenbank.py` und `SCHEMA` in `zugang_daten.py` eindeutig
  hochzählen, Hebung in `datenbank.py`; vorhandene Daten bleiben erhalten (Hebung testen).
- Abfragen parametrisiert, nie Werte in SQL-Text einsetzen.
- Suchen ohne Groß-/Kleinschreibung über `suchtext()`.
- Tests nie gegen Produktivdaten: `werkzeuge/mit_pg.py` startet einen eigenen Prüfserver. PostgreSQL-Liste:
  `tests/pg_liste.txt` (Workflow `pruefung.yml`).
