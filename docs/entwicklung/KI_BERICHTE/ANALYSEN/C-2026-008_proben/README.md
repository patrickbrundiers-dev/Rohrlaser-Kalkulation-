# C-2026-008 Proben

Nur Testdaten (Beispielangebot aus `tests/beispiel_angebot.py`, Zufallsfälle, synthetische STEPs), keine Kundendaten.
Aufruf jeweils mit dem Repo-Pfad als erstem Argument, Datenbank-Proben als Nicht-root-Benutzer
(`runuser -u nobody -- env HOME=/tmp ROHRLASER_PG_BIN=/usr/lib/postgresql/16/bin python3 …`).

| Datei | Befund | Inhalt |
|---|---|---|
| `kosten_erhaltung.py` | – (0 Befunde) | Material = Stangenkosten, Preisidentität, Netto = Verkauf + Rundung, 40 Fälle |
| `kalk_befunde.py` | C8-03, C8-07 | B2 Satz mit ungleicher Satzanzahl; B3 Alternativzeile in der Kalkulationsliste |
| `kanal_vergleich.py` | C8-01, C8-02 | PDF (`ausgabe.angebot`) gegen CSV (`export.daten`) für 6 Ausgabeoptionen |
| `nesting_fuzz.py` | C8-13 (0 Befunde) | 2.000 Zufallsfälle mit unabhängiger Prüfformel und FFD-Vergleich |
| `nesting_grenz.py` | – | Teil zu lang, Länge 0/negativ, NaN |
| `step_synthetisch.py` | C8-05 | AP203/214/242 × mm/inch/m, zwei Körper, leer, ohne Körper |
| `probe_serverrechte_gefuellt.py` | C8-12 | A-2026-008-Rechteprobe mit vorher gefüllten Tabellen |
