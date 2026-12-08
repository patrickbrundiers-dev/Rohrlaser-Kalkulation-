# C-2026-008 Testmatrix

Prüfstand 7a8745bd (0.9.680, Schema 113), Linux-Container, 4 Kerne. Alle Ergebnisse sind echte Läufe vom 08.12.2026.
Volle Liste der Suite: [testlauf_alle.md](../../../system-audit/messung_2026-12-08/testlauf_alle.md).

## Gesamtsuite

| Lauf | Ergebnis |
|---|---|
| `ruff check` | grün |
| `tests/alle.py` (767 Tests, 4 parallel, PostgreSQL 16) | 763 grün, 4 rot, 2 instabil, 2.622 s |
| `test_ansicht_gl.py`, `test_schnittkoerper.py` allein | rot ohne `libxcb-cursor0/-icccm4/-keysyms1`; nach Installation **grün** (OpenGL Mesa llvmpipe) |
| `test_automationen.py` allein | **rot** (C8-04, Datum) |
| `test_blech_zeichnen.py` allein (3×) | **rot** lokal (57 statt 55 mm, C8-14); in CI 06.12. grün |
| `test_satz3d.py`, `test_rl_auslastung.py` | im Parallellauf rot, allein grün (C8-15) |
| EIGEN `test_step_referenz.py` | **grün**: 58/58 Fälle, 567/567 Merkmale |
| EIGEN `test_abnahme.py`, LANGSAM (3) | nicht gelaufen |

## Je Prüfbereich

| Bereich | Vorhandene Tests (Auswahl) | Neue Proben (C8) | Ausgeführt | Ergebnis | Nicht geprüft | Windows-/Praxistest nötig |
|---|---|---|---|---|---|---|
| A Architektur | ruff, `test_alternativen_leser` (Wächter) | Metriken (Module, Importe, Ausnahmen) | ja | keine Zyklen; C8-10 | Laufzeit-Importfehler in seltenen Pfaden | – |
| B Kalkulation | `test_regression_ergebnisse`, Kalkulationstests | `kosten_erhaltung.py` (40 Fälle), `kalk_befunde.py` (B2/B3) | ja | 0 Befunde Kern; C8-03, C8-07 | Preisgegenprobe Blech/Zukauf mit echten Preisen | Preisgegenprobe mit Patricks Angeboten |
| C STEP | `test_step_*`, `test_step_referenz` (EIGEN), `test_step_messung_robust` | `step_synthetisch.py` (3 Formate × 3 Einheiten, 2 Körper, leer, ohne Körper), Robustheitsvarianten | ja | Messwerte identisch; C8-05 | echte Kundendateien; Wirkung in der Oberfläche | 10–20 typische STEPs (offener Patrick-Punkt) |
| D Nesting | Optimierungstests, `nesting_benchmark` | `nesting_fuzz.py` (2.000 Fälle, unabhängige Formel), `nesting_grenz.py` | ja | 0 Befunde; Länge 0/negativ nur über `rechnen` abgefangen | sehr große Fälle > 5.000 Teile ohne Zeitlimit | – |
| E Baugruppen/Zukauf/Zusatz | BG-, Zukauf-, Zusatzarbeiten-Tests | keine | nur Suite | grün | eigene Gegenprobe fehlt | BG mit echten Zeiten |
| F Angebote/Alternativen/Staffeln | `test_alternativen_*`, Staffel-Tests | Leser-Prüfung aller 8 `mit_alternativen`-Aufrufer, Code `stufe_speichern` | ja | C8-07 latent, C8-08 | Zwei-Platz-Bearbeitung derselben Stufe (Test fehlt) | Mehrplatz am Server |
| G Fracht/Packplan | Fracht-/Packtests | keine | nur Suite | grün | eigene Gegenprobe; echte Frachtpreise | Patricks Frachtdaten (P3/P4 offen) |
| H Datenbank/Mehrplatz | DB-Tests, Lasttest | `last_messung` 1/5/10/25, Abgleich 1/5/10/25 | ja | 0 Fehler, 0 Doppelte; C8-06, C8-09 | Serverbetrieb unter Last | mehrere echte PCs am Server |
| I Server/Netz | Server-Tests, Netzschutz | `probe_serverrechte_gefuellt.py` (korrigiert nach Review); Lesen aller Netzwege | ja | Systemtabellen geschützt; 3 Befunde Positionen/Angebote (C8-17); C8-12 | Notbetrieb-Umschaltung real | Server-PC, Firewall, TLS |
| J Update/Lizenz/Installer | `test_update_signatur` (Schlüsselliste nicht leer), Update-Tests | Code gelesen (Signatur, Hash, Größe, ZIP-Bombe) | Lesen + Suite | keine Lücke gefunden | Austausch auf Windows, Installer, Lizenz am Gerät | Windows-Abnahme A1–A6 |
| K Oberfläche | Qt-Tests offscreen, Rundgänge | keine | Suite | grün außer C8-14 | echte Bildschirme/DPI | Sichtprüfung am PC |
| L PDF/CSV/Mail | `test_csv_export`, PDF-Tests | `kanal_vergleich.py` (6 Optionen × Satzzeile) | ja | Standard 0 Abweichung; C8-01, C8-02 | Outlook-Versand | Outlook-Echttest |
| M Performance | Benchmarks | Messreihe 08.12. | ja | siehe Performancebericht | Windows-Zeiten | Zeiten auf Patricks PC |

## Neue Tests, die Phase 1 anlegen soll

`test_kanal_pdf_csv` (C8-01/02), Satz-Summengleichheit (C8-03), relative KW in `test_automationen` + Datumswächter
(C8-04), STEP ohne Körper / beschädigt mit Fehlertext (C8-05), Zwei-Verbindungen-Konflikt Staffelstufe (C8-08),
Kalkulation ignoriert Alternativen (C8-07), unabhängige Nesting-Prüfung (C8-13).
