---
applyTo: "tests/**,werkzeuge/mit_pg.py,werkzeuge/pg_testlauf.py"
---
# Tests

- Jede Testdatei ist ein eigenes Skript ohne Testframework (`ok(...)`/`fehler(...)`, Rückgabewert ≠ 0 bei Fehler).
- Jede neue `tests/test_*.py` in `tests/alle.py` eintragen (`TESTS`, `LANGSAM` oder `EIGEN`), sonst wird der Lauf rot.
- Start: `python werkzeuge/mit_pg.py -- python tests/alle.py --nur MUSTER` (eigener PostgreSQL-Prüfserver;
  `initdb` verweigert root). Qt ohne Bildschirm: `QT_QPA_PLATFORM=offscreen`.
- **Referenzwerte** (Kalkulation, STEP-Messung, Abnahme `tests/abnahme_angebote.py`, Rundung) nur mit fachlicher
  Begründung ändern, nie um einen Fehler grün zu machen.
- Keine Produktivdaten, keine echten Kundendaten, keine Netzwerkzugriffe in Tests.
- Im PR das echte Ergebnis nennen; übersprungene oder nicht gelaufene Tests ausdrücklich nennen.
