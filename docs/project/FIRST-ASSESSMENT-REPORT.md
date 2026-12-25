# M0 Abschlussbericht: Bestandsanalyse und Zielarchitektur „Desktop Next Generation“

| | |
|---|---|
| Auftrag | Patrick 25.12.2026: Master Development Order, 20:36 UTC präzisiert zu „Desktop Next Generation“ (Windows-EXE, keine Webplattform) |
| Meilenstein | M0 – nur Analyse und Architektur, **kein Programmcode geändert** |
| Geprüfter Stand | `main` `cba356f`, Programm 0.9.825, Schema 116, Auslastung 3.19.0 |
| Ausführender | Claude (Hauptentwickler) |
| Unabhängige Prüfung | Codex, Auftrag [X-2026-001](../entwicklung/KI_AUFTRAEGE/CODEX/X-2026-001_M0_Zielarchitektur_pruefen.md) – **steht noch aus** |

## 1. Ergebnis in einem Satz

Die Rohrlaser-Kalkulation ist schon heute eine Windows-Desktopsoftware mit lokalem CAD/Rechnen, zentraler PostgreSQL,
Notbetrieb und signierten Updates; „Desktop Next Generation“ ist deshalb **eine geordnete Weiterentwicklung in
Meilensteinen, kein Neubau** – mit den Schwerpunkten Rechte am Server, nahtloser Offlinebetrieb, reproduzierbare
Kalkulation mit Stammdaten-Stempel, zentraler Dateispeicher und klare Modulgrenzen.

## 2. Ist-Zustand (Kurz)

Python 3.12 + Qt 6 + OpenCascade 8.0.1, Cython-Maschinencode, PyInstaller + Inno Setup; ~390.000 Zeilen Programm,
~185.000 Zeilen Tests (rund 900 Testdateien, echtes PostgreSQL im CI). PostgreSQL 16 je PC oder zentral, 122 Tabellen.
STEP-Messung in eigenem Prozess. Updates nur aus `.rlupdate` (Ed25519), Lizenz offline signiert, kein Internet.
Details: [LEGACY_ANALYSIS.md](../migration/LEGACY_ANALYSIS.md).

**Stärken:** reproduzierbare, gut getestete Kalkulation (Referenzsätze heute grün), robuste STEP-Messung mit Katalog,
durchdachtes Update/Lizenz, Serverbetrieb mit Sicherung und Rücksicherungsprobe, Notbetrieb.
**Schwächen:** flache Struktur mit Import-Knäuel und SQL in 131 Modulen; Rechte teils nur im Programm; Offline nur nach
Neustart; Dateien und Sicherungen mehrfach abgelegt; keine Praxis-Referenzfälle; Windows-/Mehrplatz-Abnahme unvollständig.

## 3. Funktionsinventar

Alle 15 vom Auftrag genannten Bereiche sind vorhanden, dazu 14 weitere (Fracht, Staffeln, Alternativen, Nachkalkulation,
Auslastung, Lager/Versand, KI, Austausch …). Acht Lücken gegenüber dem Zielbild (G-01…G-08).
Details: [FEATURE_INVENTORY.md](../migration/FEATURE_INVENTORY.md).

## 4. Architektur

Desktop-EXE (Oberfläche, Anwendung, Fachlogik, Kalkulations-Engine, lokaler Cache + Vorgangs-Warteschlange) +
lokaler Rechendienst (STEP-Import.exe, Optimierer) + Server (PostgreSQL mit serverseitigen Rechten, NexTube-Serverdienst
für Dateien, Sync, Updates, Sicherung, Monitoring; rechnet nie CAD). Neun versionierte Schnittstellen IF-1…IF-9.
Details: [SYSTEM_ARCHITECTURE.md](../architecture/SYSTEM_ARCHITECTURE.md), [TECHNOLOGY_STACK.md](../architecture/TECHNOLOGY_STACK.md),
[MODULE_ARCHITECTURE.md](../architecture/MODULE_ARCHITECTURE.md).

## 5. Datenbankstrategie

Migration zu PostgreSQL ist erledigt. Ziel: Serverbetrieb als Standard, lokaler Teilspiegel als Cache, Versionsspalte
überall, Stammdaten-Stände, zentrales Audit, Dateien nach SHA-256 außerhalb der DB, WAL-Archiv.
Details: [DATA_ARCHITECTURE.md](../architecture/DATA_ARCHITECTURE.md), [DATABASE_MIGRATION.md](../migration/DATABASE_MIGRATION.md).

## 6. Berechnungsstrategie

Engine bleibt lokal und bitgleich; Ein-/Ausgabe als Datenklassen, Stammdaten als übergebener Stand mit Prüfsumme,
Versionsstempel je Ergebnis, Längenbilanz STEP ↔ Formel, Golden Master R1–R8, Schattenbetrieb bei jeder Ablösung.
Details: [CALCULATION_ARCHITECTURE.md](../architecture/CALCULATION_ARCHITECTURE.md), [CALCULATION_INVENTORY.md](../calculation/CALCULATION_INVENTORY.md),
[REFERENCE_CASES.md](../calculation/REFERENCE_CASES.md), [VALIDATION_STRATEGY.md](../calculation/VALIDATION_STRATEGY.md),
CAD: [CAD_ANALYSIS.md](../cad/CAD_ANALYSIS.md), [STEP_IMPORT.md](../cad/STEP_IMPORT.md), [GEOMETRY_ENGINE.md](../cad/GEOMETRY_ENGINE.md).

## 7. Migrationsplan, Prioritäten, Zeit

Strangler im eigenen Repository: neue Bausteine in `programm/nextube/`, alte Module werden Weiterleitungen und
verschwinden erst nach Referenzbeweis. Meilensteine M1–M9, grob 16 Wochen bis Release-Kandidat (ohne Wartezeiten auf
Daten/Windows-Tests). Details: [MIGRATION_STRATEGY.md](../migration/MIGRATION_STRATEGY.md),
[MILESTONES.md](MILESTONES.md), [ROADMAP.md](ROADMAP.md).

## 8. Risiken

13 Risiken, die größten: unbemerkte Rechenänderung (R-01), fehlende Praxis-Sollwerte (R-02), Rechte am Server (R-04),
Speicherwachstum (R-08). Details: [RISKS.md](RISKS.md).

## 9. Abweichungen vom Auftragstext (bewusst, mit Begründung)

| Auftrag | Empfehlung | Grund |
|---|---|---|
| Repo-Struktur `rohrlaser-platform/src/…` | Schichten übernehmen, aber als Paket `programm/nextube/` im bestehenden Repository, schrittweise | E-06, Cython-/Update-Bau, laufende PRs; kein Big Bang (Grundregel 1, 8) |
| „Geometrie C++“ | OCCT (C++) bleibt, eigene Algorithmen in Python/Cython | Fachregeln erhalten; kein Messbefund für C++ |
| „Zentraler Anwendungsserver“ | PostgreSQL mit serverseitigen Rechten/Funktionen + NexTube-Serverdienst, kein eigener API-Server vorerst | 1.475 SQL-Stellen; Rechte lassen sich in PG erzwingen; API-Server später möglich, Schnittstellen vorbereitet |
| Outlook über Microsoft Graph | klassisches Outlook per COM bleibt | Patrick ist kein M365-Admin; Graph als dokumentierte Option |
| Branches `develop`, `release/*` (Web-Auftrag) | nicht eingeführt | E-02; Desktop-Auftrag nennt sie nicht |

## 10. Entscheidungen für Patrick (Freigabe M0)

| Nr. | Frage | Empfehlung |
|---|---|---|
| D1 | Technik | Python/Qt/OpenCascade weiterentwickeln, kein Neuaufbau in C#/.NET |
| D2 | Struktur | im bestehenden Repository, neues Paket `programm/nextube/` nach deiner Gliederung, schrittweiser Umzug (E-06 → E-15) |
| D3 | Anwendungsserver | PostgreSQL mit serverseitigen Rechten + NexTube-Serverdienst; eigener API-Server erst bei Bedarf |
| D4 | Betriebsart „lokal + Ordnerabgleich“ | einfrieren (nur Fehlerbehebung), Serverbetrieb wird Standard ab mehreren Plätzen |

**Entschieden:** Patrick hat am 25.12.2026 alle vier Empfehlungen freigegeben (Karte „Alle vier freigeben“); M1 startet,
Codex-Befunde werden danach eingearbeitet. Eingetragen als ADR E-15 bis E-17 und in AGENTS.md Abschnitt 5.

## 11. Codex-Prüfung (Schritt 6)

Claude kann Codex nicht selbst starten. Der Prüfauftrag liegt als Datei bereit
([X-2026-001](../entwicklung/KI_AUFTRAEGE/CODEX/X-2026-001_M0_Zielarchitektur_pruefen.md)); Patrick startet Codex auf dem
Pull Request dieses Pakets. Gefundene Probleme werden in diesem Bericht in Abschnitt 12 nachgetragen; KRITISCH und HOCH
werden vor der M0-Abnahme behoben.

## 12. Befunde der Codex-Prüfung

(offen – wird nach dem Prüfbericht ergänzt)

## 13. Was in M0 gelaufen ist

- Referenzsätze im Container (PostgreSQL 16): `test_referenz_kalkulation`, `test_referenz_konturen`,
  `test_regression_ergebnisse`, `test_step_regression` – alle grün.
- Frische Datenbank angelegt und gezählt (Tabellen, Indizes, Trigger, Fremdschlüssel).
- Nicht gelaufen: ganze Testsuite (keine Codeänderung), Windows, Outlook, echte Mehrplatz-Last, Kunden-STEPs.
