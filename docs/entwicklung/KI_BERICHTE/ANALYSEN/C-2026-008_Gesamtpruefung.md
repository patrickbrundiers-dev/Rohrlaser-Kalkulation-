# C-2026-008 Gesamtprüfung – Hauptbericht (Phase 0)

Auftrag: [C-2026-008](../../KI_AUFTRAEGE/CLAUDE/C-2026-008_Gesamtpruefung_Arbeitsauftrag.md) (Patrick, 08.12.2026) ·
[Befundregister](C-2026-008_Befundregister.md) · [Maßnahmenplan](C-2026-008_Massnahmenplan.md) ·
[Testmatrix](C-2026-008_Testmatrix.md) · [Performance](C-2026-008_Performance.md) ·
Proben: [C-2026-008_proben/](C-2026-008_proben/) · Messdaten: [messung_2026-12-08](../../../system-audit/messung_2026-12-08/)

**Status: Phase 0 abgeschlossen. Es wurde kein Produktivcode, kein Schema, keine Sicherheits-, Kalkulations-, STEP-,
Nesting-, Server-, Lizenz-, Update- oder Installer-Datei geändert. Phase 1 erst nach Patricks Freigabe.**

## 1. Zusammenfassung

- **Kein P0.** Die Kernrechnung ist in allen Proben stimmig: Kostenerhaltung (40 Fälle), Nesting (2.000 Zufallsfälle,
  221.671 Teile, nie schlechter als FFD, reproduzierbar, reihenfolgeunabhängig), STEP-Messwerte über AP203/214/242 ×
  mm/inch/m identisch, Rechen- und Nesting-Ergebnisse bitgleich zur Baseline vom 05.12. (außer der bewusst geänderten
  Staffelrechnung).
- **2 × P1:**
  - **C8-01** CSV/ERP-Export mit „Satz als Zeile“ verliert Einmal- bzw. Mindermengenbeträge (reproduziert, bis
    −3.738,36 € im Beispielangebot).
  - **C8-04** `test_automationen.py` ist seit 07.12. rot (feste „KW 49/2026“). Das blockiert ab sofort den Check
    `tests` aller PRs und den Wochenlauf. Reiner Testfehler.
- **4 × P2:** CSV-Stückpreise ≠ PDF bei Einmal-/Mindermengenzeile (C8-02), PDF-Netto ≠ Kopf bei Sätzen mit
  ungleicher Satzanzahl (C8-03, wird schon als Hinweis gezeigt), STEP ohne Körper bzw. beschädigt ohne Fehlertext (C8-05),
  Rest von SYS-001: Mitarbeiter-Login löscht Positionen / ändert Angebote per direkter SQL (C8-17, nachgetragen nach
  Copilot-Review).
- **11 × P3:** u. a. A10-01 neu gemessen (25 Benutzer: Median 2,72 s statt 3,37 s, 0 Doppelte), latente
  Alternativzeile im Materialnenner, Staffelstufe ohne Versionsprüfung, optimistische Sperre nur in 2 Pfaden,
  verschluckte Ausnahmen, Doku-Regel `zugang_daten.SCHEMA`, veraltete Audit-Proben, Testrobustheit.
- **Testsuite:** 763 von 767 grün. Die 4 roten sind eingeordnet: 2 × fehlende Container-Bibliotheken (nach Installation
  grün), 1 × Datumsfalle (C8-04), 1 × Pixelmaßstab lokal (C8-14, in CI grün).

## 2. Prüfstand

| Merkmal | Wert |
|---|---|
| Commit | `7a8745bdab6c8aed49ae370e4d3739fa4d3f88db` (Merge #856) |
| Version / Schema | 0.9.680 / `SCHEMA_VERSION` 113 (`zugang_daten.SCHEMA` 109) |
| Seit A-2026-010 (`d4ad1d6`) | 174 Merge-Commits (C-2026-005 P5–P6g, C-2026-007 P1–P7, #825 u. a.) |
| Umgebung | Linux-Container, 4 Kerne, Python 3.13, PySide6 6.12, PostgreSQL 16, OCP, `QT_QPA_PLATFORM=offscreen` |
| Online-Stand | 0.9.638; Sammel-Update 0.9.680 wartet (laut Koordinator) |

Offene PRs zum Prüfzeitpunkt (nicht verändert): #834 (C-2026-007 Doku), #820 (C-2026-005 Doku), #799 (A-2026-008
Doku), #777 (Dependabot), #773/#772 (Copilot Anfrageverwaltung), #751 (Codex Netzwerk-Audit). Überschneidungen sind im
Register je Befund vermerkt; keiner der offenen PRs behebt einen C8-Befund.

## 3. Methoden

1. **Code lesen** mit Fundstellen (Zeilennummern auf dem Prüfstand).
2. **Gesamte Testsuite** (`tests/alle.py`, 767 Tests, 4 parallel, PostgreSQL über `werkzeuge/mit_pg.py`), rote Tests
   allein wiederholt und Ursache bestimmt; EIGEN-Test `test_step_referenz.py` zusätzlich.
3. **Eigene Proben** (Ordner `C-2026-008_proben/`, nur Testdaten, keine Kundendaten):
   `kosten_erhaltung.py`, `kalk_befunde.py`, `kanal_vergleich.py`, `nesting_fuzz.py`, `nesting_grenz.py`,
   `step_synthetisch.py`, `probe_serverrechte_gefuellt.py`.
4. **Messungen** mit den vorhandenen Werkzeugen (`last_messung`, `rechen_benchmark`, `nesting_benchmark`,
   `programm_messung`, `step_benchmark`) und Vergleich zur Baseline vom 05.12.
5. **Abgleich** mit A-2026-008 (SYS-001…024), A-2026-009 (A9-01…16), A-2026-010 (Register, Abschlussbericht).

## 4. Ergebnisse je Prüfbereich

| Bereich | Geprüft | Ergebnis | Befunde |
|---|---|---|---|
| A Architektur | 733 Module, Importe, Fehlerbehandlung | keine Importzyklen auf Modulebene; 3.565 Importe in Funktionen; 1.010 × `except Exception` | C8-10 |
| B Kalkulation | Kostenerhaltung, Preisidentität, Rundung, Satz, Skonto | Kern stimmig (0 Befunde in 40 Fällen); Satz-Sonderfall | C8-03, C8-07 |
| C STEP | Formate × Einheiten, 2 Körper, Robustheit, Referenz-STEPs | Messwerte identisch; 28/28 Referenzdateien bitgleich in 2 Läufen | C8-05 |
| D Nesting | 2.000 Zufallsfälle, Grenzfälle, Benchmark | 0 Befunde; Länge 0/negativ nur durch Vorprüfung in `rechnen` abgefangen | C8-13 |
| E Baugruppen/Zukauf/Zusatz | nur vorhandene Tests (alle grün) | keine eigene Probe | – (nicht vertieft) |
| F Angebote/Alternativen/Staffeln | Alternativen-Leser, Staffel-Speichern | Alternativen heute korrekt ausgeschlossen; latente Stelle | C8-07, C8-08 |
| G Fracht/Packplan | nur vorhandene Tests (alle grün) | keine eigene Probe | – (nicht vertieft) |
| H Datenbank/Mehrplatz | Last 1/5/10/25, Abgleich, Sperren | 0 Fehler, 0 Doppelte; Konflikte im Abgleich erkannt | C8-06, C8-09 |
| I Server/Netz | Rechte-Probe gefüllt (korrigiert), Netzwege | SYS-001 für Systemtabellen behoben, Positionen/Angebote offen (C8-17); nur lokale Netzziele (KI lokal, Outlook, mailto) | C8-12 |
| J Update/Lizenz/Installer | Signatur, Hash, Größe, ZIP-Bombe gelesen; Schlüsseltest | keine Lücke gefunden; Windows-Teile nicht prüfbar | – |
| K Oberfläche | Qt-Tests offscreen | grün bis auf Pixelmaßstab-Test | C8-14 |
| L PDF/CSV/Mail | Kanalvergleich PDF ↔ CSV, 6 Optionen | Standard 0 Abweichung; Optionen weichen ab | C8-01, C8-02 |
| M Performance/Stabilität | siehe Performancebericht | Rechnen/Nesting/Programm gleich oder schneller; A10-01 bleibt | C8-06, C8-15, C8-16 |

## 5. Testergebnisse (Kurz)

- `ruff`: grün.
- `tests/alle.py`: 767 Tests in 2.622 s (4 parallel), **763 grün**; rot: `test_ansicht_gl.py`, `test_schnittkoerper.py`
  (fehlende `libxcb-*`-Pakete im Container, danach grün), `test_automationen.py` (C8-04), `test_blech_zeichnen.py`
  (C8-14). Instabil: `test_satz3d.py`, `test_rl_auslastung.py` (C8-15). Volle Liste:
  [testlauf_alle.md](../../../system-audit/messung_2026-12-08/testlauf_alle.md).
- Details je Bereich: [Testmatrix](C-2026-008_Testmatrix.md).

## 6. Abgleich mit früheren Prüfungen

- A-2026-008: SYS-001 (Mitarbeiterrechte) für Systemtabellen, Protokolle, Nummern und Stammdaten behoben; **offen**
  bleibt Korrekturpunkt (3): Positionen löschen/leeren und Angebote ändern per direkter SQL (C8-17). Meine erste
  Probe meldete hier fälschlich 0 Befunde (Copilot-Review #857, korrigiert). SYS-005 (Netzschutz) wirksam – die alte
  Probe bricht deshalb ab (C8-12).
- A-2026-009/010: A9-07 teilweise offen (Stufenfenster, C8-08); A10-01 neu gemessen (C8-06); Windows-Abnahme A1–A6 und
  Preisgegenprobe Blech/Zukauf weiterhin offen (nicht im Container prüfbar).

## 7. Risiken (nach Priorität)

1. P1 – ERP erhält zu niedrige Beträge bei bestimmten Ausgabeoptionen (C8-01).
2. P1 – CI rot für alle PRs, bis der Test korrigiert ist (C8-04); Gefahr, echte Fehler zu übersehen.
3. P2 – Dokument- und Exportpreise weichen in Sonderfällen vom Fenster ab (C8-02, C8-03).
4. P2 – stille STEP-Fehlschläge (C8-05); Positionen/Angebote am Server per direkter SQL änderbar (C8-17).
5. P3 – Mehrplatz-Überschreiben einzelner Felder (C8-08, C8-09), unsichtbare Fehler (C8-10), Last bei Neuanlage (C8-06).

## 8. Nicht geprüft (ausdrücklich)

- Windows (Installer, Update-Austausch, Outlook/COM, PowerShell, Pfade/UNC) – im Linux-Container nicht ausführbar.
- Echte Kundendaten und echte STEPs von Patrick (keine Freigabe; nur Repo-Testdaten und synthetische Dateien).
- Bereiche E und G nur über vorhandene Tests, ohne eigene Gegenprobe.
- Serverbetrieb unter Last (Nummernvergabe am Server), Notbetrieb-Umschaltung im Echtbetrieb.
- EIGEN-Test `test_abnahme.py` und LANGSAM-Tests (`gehrung`, `belastung`, `konturen_matrix_alle`) nicht gelaufen.
- Wirkung von C8-05 in der Oberfläche (nur Messebene nachgewiesen).

## 9. Gesamtbewertung

Der Rechenkern (Kalkulation, Nesting, STEP-Messung) ist nach allen hier durchgeführten Proben korrekt und
reproduzierbar. Die gefundenen Fehler liegen an den **Rändern**: in den Ausgabekanälen (Export ≠ PDF in Sonderoptionen),
in einem zeitabhängigen Test und in Robustheit/Fehlermeldungen. Architektonisch bleiben die schwache Konfliktprüfung
im Mehrplatzbetrieb und viele verschluckte Ausnahmen die größten Dauerbaustellen. Empfohlene Reihenfolge siehe
[Maßnahmenplan](C-2026-008_Massnahmenplan.md): zuerst C8-04 (CI wieder grün), dann C8-01/C8-02 (ein Paket Export),
dann C8-03 nach Entscheidung.
