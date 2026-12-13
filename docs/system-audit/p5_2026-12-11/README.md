# Algorithmus 2.0 – Paket 5: eine Regeltabelle für Loch und Steg (11.12.2026)

Entscheidung E-4 (Patrick 11.12.2026): ein Wert je Maschine, Vorgabe 0,7 × Wand, darüber eine Hinweisstufe.
Befund AA-04: dieselben Grenzen standen mit eigenen Zahlen in `fertigbarkeit.py` (0,7), `rechnen.py`/`bohrbild.py`
(0,7) und `dfm.py` (1,0 bzw. 1,5, alles WARNUNG).

## Umsetzung

- Neu `programm/rohrlaser/fertigungsregeln.py`: Tabelle (Loch 0,7/1,0, Steg 0,7/1,5 × Wand), Quelle je Grenze,
  `maschinengrenzen(maschine)` (aus `fertigbarkeit.grenzen`: `fb_loch_faktor`, `fb_steg_faktor`; leer = 0,7, 0 = aus).
- `fertigbarkeit.LOCH_FAKTOR/STEG_FAKTOR` und `rechnen.KONTUR_MIN_WAND` lesen die Tabelle (Wert unverändert 0,7).
- `dfm.rohr`: „Bohrung zu klein“ und „Steg zu schmal“ teilen in Bänder – unter der Maschinengrenze die Stufe der
  Regel, darüber bis zum Grenzwert der Regel HINWEIS mit Zusatz „knapp: über der Grenze der Maschine …“.
  Regelstufe von Hand auf HINWEIS oder Maschinengrenze ≥ Grenzwert: ein Befund wie bisher (ohne Zusatz).
- Blech unverändert. Preise unverändert (die Prüfung setzt nur Stufe und Text).

## Vorher/Nachher

Skript `dfm_liste.py` (alter Stand = Maschinengrenze 99, im selben Programmstand gerechnet).

- Raster: Werte genau zwischen 0,7 und 1,0 × Wand (Bohrung) bzw. 0,7 und 1,5 × Wand (Steg) wechseln von WARNUNG
  auf HINWEIS; darunter bleibt WARNUNG, ab dem Grenzwert kein Befund (wie bisher). Tabelle: `raster.md`.
- STEP-Benchmark (193 Dateien, 240 Rohrteile): 8 Teile mit Loch-/Steg-Befund, alle unter 0,7 × Wand → 240/240 gleich.

Tests: `test_dfm` (neue Fälle für Bänder, Maschinengrenze 1,0 und 0, Regelstufe HINWEIS) und die Nachbartests
der Fertigungsprüfung grün.
