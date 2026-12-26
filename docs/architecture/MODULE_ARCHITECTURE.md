# Modularchitektur (M0)

## 1. Schichten (Abhängigkeit nur nach unten)

Aufbauend auf der Zielarchitektur des Software-Audits 26.11. (Abschnitt 6) und Patricks Strukturvorschlag:

| Schicht | Patricks Name | Inhalt | darf importieren |
|---|---|---|---|
| S5 Oberfläche | DesktopApp | Fenster, Dialoge, Editoren, 3D-Ansicht (Qt) | alle darunter |
| S4 Anwendung | Application | Abläufe/Anwendungsfälle: Anfrage anlegen, Angebot kalkulieren, in Auftrag übernehmen, synchronisieren | S3, S2, S1 |
| S3 Fachlogik | Domain, Material, Production | Fachobjekte und Regeln (Angebot, Position, Material, Maschine, Auftrag, Fertigung) | S1 |
| S2 Infrastruktur | Infrastructure, Server, UpdateService | Datenbank/Repository, Dateispeicher, Sync, Outlook, ERP, PDF, Update, Lizenz | S1 |
| S1 Engines | CalculationEngine, CadEngine, Geometry, Shared | Kalkulation, Optimierung, Schneidweg, Formel-Geometrie; STEP-Engine (eigener Prozess); gemeinsame Typen | nur S1 |
| Prozess | LocalAgent | STEP-Import.exe, Optimierer-Prozess, Vorschau-Prozess | S1 |

Regel: Kein Modul unter S5 importiert Qt; kein Modul außer CadEngine importiert OCCT. Durchsetzung über
Architekturtests (Ausbau von `test_architektur_2611`, Sperrklinke bis 0).

## 2. Abbildung auf das Repository

Entscheidung E-06 („kein Umbau nach `src/…`“) gilt bisher. Ein Massenumzug von ~800 Modulen würde Cython-Bau,
Update-Dateiliste (`update.FRUEHERE_MODULE`), Tests und alle laufenden PRs brechen. Empfehlung (Entscheidung D2):

- **Kein neues Repository**, kein Big Bang. Im bestehenden Repository ein neues Paket `programm/nextube/` mit
  Unterpaketen nach Patricks Gliederung (Namen deutsch nach AGENTS.md, Zuordnung unten).
- **Neuer Code** entsteht nur dort. **Alter Code** wandert modulweise, wenn er ohnehin fachlich angefasst wird; das alte
  Modul bleibt als Weiterleitung (`from nextube.… import *`) stehen, bis kein Aufrufer mehr übrig ist; dann Eintrag in
  `update.FRUEHERE_MODULE`.
- E-06 wird dafür durch eine neue Entscheidung E-15 ersetzt (nur mit Patricks Freigabe).

| Patricks Ordner | Paket | Erste Inhalte (aus Bestand) |
|---|---|---|
| src/DesktopApp | `nextube.oberflaeche` | neue Fenster; später `angebot_fenster` in Bereiche geteilt |
| src/Application | `nextube.anwendung` | Abläufe, die heute in Fenstern stecken (`step.uebernehmen`, Auftrag übernehmen) |
| src/Domain | `nextube.fach` | Datenklassen Angebot/Position/Teil, Regeln |
| src/Material | `nextube.fach.material` | `material*`, `stammdaten` (Regeln) |
| src/Production | `nextube.fach.fertigung` | `auftrag*`, `produktion*`, `fertigung*` (Regeln) |
| src/Infrastructure | `nextube.infrastruktur` | `db_verbindung`, `datenbank` (Repository je Bereich), `mail`, `outlook_anfragen`, `erp*`, `pdf*` |
| src/CalculationEngine | `nextube.kalkulation` | `rechnen`, `optimierung`, `nesting*`, `schneidfolge`, `dynamik`, `staffeln` |
| src/Geometry | `nextube.geometrie` | `schneidweg`, `endkontur`, `durchdringung`, `skizze`, `rohr3d` |
| src/CadEngine | `step_messung` (bleibt eigenes Paket/Prozess) | unverändert, Schnittstelle IF-1 versioniert |
| src/LocalAgent | `nextube.rechendienst` | Prozesssteuerung STEP-Import/Optimierer (`parallel`, `step_messen`-Aufruf) |
| src/Server | `nextube.server` | `server_*`, `notbetrieb` |
| src/UpdateService | `nextube.update` | `update*`, `server_update`, `server_fernupdate` |
| src/Shared | `nextube.gemeinsam` | `zahlen`, `protokoll`, `zeitgrenzen`, Typen |
| tests/Unit … Security | `tests/` bleibt flach, Marker je Gruppe in `tests/alle.py` | – |
| database/Migrations | `programm/nextube/infrastruktur/migrationen/` | Hebungen aus `datenbank.py` je Schema-Version |
| installer/, updates/ | `programm/installer/`, `update_paket.py` | unverändert |
| legacy/ | nicht nötig: `programm/rohrlaser` *ist* der Bestand | – |

Stand M1.1/M1.2 (25.12.2026): Paket `programm/nextube/` mit allen Unterpaketen angelegt (Paketköpfe nur Text),
Bau-Einbindung in `kompilieren.py` (übersetzt wie `rohrlaser`, Köpfe bleiben Python), Echtheitsprüfung
(`echtheit.py`, Ordner `_internal/nextube`), Reste früherer Module (`update.RESTE_ORDNER`) und Release-Prüfung
(`release_pruefen.py`). Erster Umzug als Muster: `rohrlaser.zahlen` → `nextube.gemeinsam.zahlen` (Weiterleitung,
dieselben Objekte). Schichtregeln prüft `tests/test_architektur_nextube.py`.

## 3. Reihenfolge der Entkopplung

1. Kalkulations-Engine (schon Qt-frei, größter Nutzen für Referenzprüfung).
2. Repository-Schicht für Angebote/Positionen (Voraussetzung für Offline-Warteschlange).
3. Abläufe aus großen Fenstern in `anwendung` (Übernehmen, Beauftragen).
4. Restliche Bereiche nach fachlichem Anlass.
