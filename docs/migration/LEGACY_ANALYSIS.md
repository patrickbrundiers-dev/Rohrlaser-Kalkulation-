# Bestandsanalyse (M0, Schritt 1): technischer Ist-Zustand

Auftrag: Patrick 25.12.2026, „Desktop Next Generation“ (ersetzt am selben Abend den Webplattform-Auftrag). Nur Analyse,
kein Programmcode geändert. Geprüfter Stand: `main` = `cba356f` (Merge #1031), Programm **0.9.825**, Schema **116**,
Rohrlaser Auslastung **3.19.0**.

Grundlage: eigener Blick in Code und Workflows plus die vorhandenen, belegten Audits in `docs/system-audit/`
(Software-Audit 26.11., Systemaudit 03.12., Algorithmus-Audit 11.12., Datenhaltung 14.12., Lückenregister).
Was dort belegt ist, wird hier zusammengefasst und nicht neu bewiesen; neu gemessen sind die Zahlen mit „[M0]“.

## 1. Kurzbild

Die Rohrlaser-Kalkulation (Marke NexTube) ist **bereits eine Windows-Desktopsoftware mit zentralem Server**:
Python + Qt am Arbeitsplatz, OpenCascade für STEP, PostgreSQL je PC oder zentral, signierte `.rlupdate`-Dateien,
Notbetrieb bei Serverausfall. Das Zielbild „Desktop Next Generation“ ist deshalb **kein Neubau**, sondern das
Ordnen, Härten und Erweitern dieser Basis. Die größte Schwäche ist die innere Struktur (ein großes flaches Paket,
Funktions-Importe zu einem Knäuel), nicht die Rechenqualität.

## 2. Sprachen, Größe, Aufbau [M0]

| Teil | Ordner | Dateien | Zeilen Python |
|---|---|---:|---:|
| Kalkulation (Desktop, Server-Befehle) | `programm/rohrlaser` | 786 | 352.392 |
| STEP-Messung (eigener Prozess) | `programm/step_messung` | 31 | 23.075 |
| Rohrlaser Auslastung (eigene EXE + Modul) | `programm/rl_auslastung` | 17 | 15.518 |
| Tests | `tests` | 948 | 184.759 |
| Werkzeuge (Messung, Benchmarks, Lizenz-Werkzeug) | `werkzeuge` | 59 | 12.830 |
| Bedienungsanleitung, IT-Handbuch (Generatoren) | `anleitung` | 4 | 24.059 |

- Sprache: **Python 3.12** (Windows-Build), 3.13 in Entwicklung/CI. Eine Cython-Deklaration (`optimierung.pxd`).
  Kein C++, C#, JavaScript im Produkt.
- 301 Module in `rohrlaser` importieren PySide6 (Oberfläche), 485 nicht (Kern, Daten, Dienste). 29 Module nutzen
  OpenCascade (OCP), fast alle davon in `step_messung`.
- 131 Module führen SQL direkt aus (1.475 `execute`-Stellen): die Datenschicht ist nicht hinter einer Schnittstelle
  gekapselt, sondern über das ganze Paket verteilt.
- Struktur flach (Entscheidung E-06, „kein Umbau nach `src/…`“). Software-Audit 26.11.: 508 von 687 Modulen über
  Importe in Funktionen zu einem Zyklus verbunden; eine Sperrklinke im Test senkt die Importe Kern → Oberfläche.

## 3. Frameworks und Abhängigkeiten (`requirements.txt`, fest gepinnt)

| Zweck | Paket | Version |
|---|---|---|
| Oberfläche | PySide6-Essentials (Qt 6) | 6.12.0 |
| CAD-Kern | cadquery-ocp (OpenCascade 8.0.1) | 8.0.1.1.0 |
| PDF erzeugen | reportlab + rl_accel | 5.1.0 / 0.9.1 |
| Kryptografie (Ed25519, AES, scrypt) | cryptography | 50.0.1 |
| PDF lesen / Seitenbilder | pypdfium2 | 5.13.0 |
| Outlook-.msg lesen | olefile | 0.47 |
| PostgreSQL-Treiber | psycopg[binary] (libpq) | 3.3.9 |
| Entwicklung | ruff, coverage, pip-audit, pypdf | fest |

PostgreSQL 16 wird mitgeliefert (aus dem Wheel `pgserver`, `paket.yml`); OCR über eine lokale Tesseract-Installation
(optional). Keine Webframeworks, kein Node, kein .NET.

## 4. Prozesse und Programme

| Programm | Einstieg | Aufgabe |
|---|---|---|
| `Rohrlaser-Angebotskalkulation.exe` | `programm/start.py` → `rohrlaser.__main__` | Desktop-Oberfläche, Kalkulation, Server-Befehle (`--server …`), Server-Assistent, Optimierer-Hilfsprozess (`--optimierer`) |
| `STEP-Import.exe` | `programm/step_messung/step_start.py` | STEP/IGES messen, Vorschau, Export – eigener Prozess je Datei, Ergebnis als JSON (Prozessgrenze `QProcess`) |
| `Rohrlaser-Auslastung.exe` | `programm/start_auslastung.py` | Maschinenauslastung, derselbe Kern `rl_auslastung` wie im Desktop (E-14) |
| `Lizenz-Werkzeug.exe` | `werkzeuge/lizenz_werkzeug.py` | nur bei Patrick: Lizenzen und Notfallcodes signieren |
| Server-Dienst | `start.py --server …` per Windows-Aufgabenplanung | nur Infrastruktur: Übernahme, Server-Update, Sicherung (Regel „Server rechnet nie“, #767) |

Der **lokale Rechenprozess existiert also schon** (STEP-Import.exe + Optimierer-Hilfsprozess); er ist die natürliche
Grundlage für den „Local Agent“/die lokale CAD-Engine des Zielbilds.

## 5. EXE-Erstellung und Auslieferung (`.github/workflows/paket.yml`)

1. Windows-Runner, Python 3.12, PyInstaller 6.22.3 (aus Quelle gebaut).
2. `programm/kompilieren.py`: jedes eigene Modul wird mit **Cython 3.2.4 nach C übersetzt** (.pyd); kein
   Python-Quelltext oder Bytecode des eigenen Codes im Paket (`release_pruefen.py` prüft das). Rechenintensive Module
   (`optimierung`, `rechnen`, `schneidweg`, `step_geometrie` …) mit voller C-Optimierung.
3. `rohrlaser.spec`, `step_messung.spec`, `auslastung.spec` → Programmordner; dazu PostgreSQL-Binärdateien.
4. Inno Setup 6: `Rohrlaser-Angebotskalkulation-Setup.exe` (Benutzerinstallation) und `NexTube-Server-Setup.exe`
   (Adminrechte), portables ZIP; Code-Signatur über Secrets.
5. Update-Pakete (`update_paket.py`), signierte Dateiliste, `.rlupdate`; Staging über Testkanal `update-test`,
   Freigabe nur durch Patrick im Environment `produktiv` (E-04, AGENTS.md Abschnitt 7).

CI: Check `tests` (Ubuntu, alle Tests auf echtem PostgreSQL 16 über `werkzeuge/mit_pg.py`, in Teilen parallel),
`ruff`, Geheimnis- und KI-Regel-Tests, wöchentlicher Coverage-Lauf (`pruefung.yml`), Windows-Fenstertest
(`fenster-windows.yml`), eigenes Release der Auslastung (`auslastung.yml`).

## 6. Update-System (`update.py`, `update_verteilen.py`, `server_fernupdate.py`, `server_update.py`)

- Dateiliste `Update.json` mit SHA-256 und Größe je Datei, **Ed25519-signiert** (fest eingebauter Schlüssel),
  inhaltsadressierte ZIP-Pakete (nur geänderte Pakete), `.rlupdate` = Liste + Signatur + Pakete in einer Datei.
- Seit 01.12.2026 **nur aus Dateipfaden** (lokal, USB, Firmennetz-Ordner); jede URL wird abgewiesen (`quelle_pruefen`).
- Prüfungen: Windows-Pfadregeln, keine Junctions, Größengrenzen, Produkt/Komponente, freier Platz.
- Austausch erst nach geordnetem Programmende, gesperrte Dateien werden erkannt, **Journal** `_update/journal.json`
  mit Rückweg nach Absturz; alte Dateien in `_update/alt`.
- Server-Update vom Arbeitsplatz oder am Server, mit **Pflichtsicherung vorher** und Rücksicherungsprobe.
- Datenbankschema: Hebung beim Öffnen (`datenbank.py`, `SCHEMA_VERSION`), vorher Sicherung `vor_schema`; im
  Serverbetrieb nur durch einen Verwalter; Pflichtversion je Server (`server_info.programm`).

Bewertung: erfüllt bereits Signatur, Versions- und Integritätsprüfung, Protokoll, Sicherung vor Update und Rollback
der Programmdateien. Lücken siehe `docs/architecture/SYSTEM_ARCHITECTURE.md` Abschnitt 7.

## 7. Lizenzsystem (`lizenz.py`, `lizenz_schluessel.py`, `echtheit.py`)

- Lizenzdatei `.lizenz` (JSON, Ed25519-signiert), Arten admin/benutzer/test, Rechner-ID, Ablaufdatum.
- Offline, kein Lizenzserver; Sperrliste kommt signiert mit der Update-Datei. Uhr-Rückstellschutz.
- Abgelaufen/fehlend/Programm verändert → **Lesemodus**, nie Datenverlust.
- Hauptadmin-Lizenz mit Passwort, Notfallcode, Lizenzart „Nur Auslastung“. Privater Schlüssel nur bei Patrick.

## 8. Datenbank und lokale Datenhaltung (Kurz, Details `DATA_ARCHITECTURE.md`, `DATABASE_MIGRATION.md`)

- **PostgreSQL 16 ist bereits die einzige Hauptdatenbank** (E-07). Zwei Betriebsarten (E-08):
  1. *lokal*: eingebettetes PostgreSQL je PC (`pg_lokal`) + Abgleich über gemeinsamen Ordner (`teilen.py`, feldweise);
  2. *Server*: zentrale PostgreSQL im Firmennetz, TLS `verify-full`, eigener DB-Login je Mitarbeiter (`server_betrieb`).
- Frische Datenbank [M0]: **122 Tabellen, 294 Indizes, 737 Trigger, 6 Fremdschlüssel**, Schema `public`.
- Dateien außerhalb der DB: Angebotsablage, Anfrage-Akten, STEP-Cache (500 MB), Angebots-Cache (1 GiB), Sicherungen.
- SQLite nur als Austausch-/Sicherungsformat; Ausnahme Auslastung (eigener Speicher, SQLite Standard).

## 9. Serverkommunikation

Es gibt **keinen eigenen Anwendungsserver mit API**. Der Arbeitsplatz spricht direkt per libpq mit PostgreSQL:

- Rechte: DB-Rollen je Mitarbeiter, Trigger auf 57 Stammdatentabellen, SECURITY-DEFINER-Funktionen für
  Benutzerpflege und Nummern (`server_nummern`, Advisory-Lock), Löschprotokoll.
- Mehrplatz: Reservierung mit 90-s-Lease, Puls 15 s, LISTEN/NOTIFY `rl_aenderung`, Zeilenversion
  (`zeilen_version`, Konfliktdialog), Vorgänge/Übergaben (`server_vorgaenge`).
- Dateien: Netzwerkfreigabe „Ablage am Server“, Infrastruktur-Aufträge über Tabelle `server_auftraege`.
- Lasttest 25 simulierte Plätze: p95 641 ms (lokal, `server_last.py`); kein Test mit echten Plätzen.

## 10. Externe Schnittstellen

| Schnittstelle | Richtung | Technik | Module |
|---|---|---|---|
| STEP/STP, IGES | ein | OpenCascade im eigenen Prozess | `step_messung/*`, `step.py`, `cad_import.py` |
| DXF (Rohr, Blech) | ein/aus | eigener Leser/Schreiber | `dxf*.py` |
| TRUMPF LST, TubeX | ein | eigener Leser, Lernen aus Schneidweg | `lst_*.py`, `step_lst.py`, `step_tubx.py` |
| BLM ArTube (.artube/.bpf) | ein | XML | `bpf_xml.py`, `step_blm.py` |
| STEP/STL-Export | aus | OCCT | `step_export.py`, `stl_export.py` |
| Outlook (klassisch) | ein/aus | **PowerShell → COM**, ohne Azure/Graph | `outlook_anfragen.py`, `materialanfrage*.py`, `angebot_mail.py` |
| E-Mail-Dateien .msg/.eml | ein | olefile | `mail.py` |
| ERP (PPEASE) | ein/aus | CSV (Preise, Käufe, Stammdaten, Anlage) | `erp*.py`, `material_import.py` |
| Lieferantenpreise | ein | Preislisten, OCI-Punchout (vorbereitet), kein Scraping | `onlinepreise*.py` |
| Kunden-/Angebots-CSV | ein/aus | CSV | `kunden_csv.py`, `export.py`, `csv_import.py` |
| PDF | aus | reportlab | `pdf*.py`, `akte_pdf.py`, `rahmen_pdf.py` |
| Auslastung ↔ Kalkulation | intern | gemeinsamer Kern, Übergabe beim Beauftragen | `rl_auslastung`, `docs/schnittstelle-auslastung.md` |
| Lokale KI | intern | Modelle nur per Datei/Netzwerkordner | `ki_*.py` |

Netzschutz: `netzschutz.aktivieren()` sperrt Python-Sockets zu öffentlichen Zielen; offene Restbefunde aus dem
Systemaudit: SYS-002 (DNS-Rebinding) siehe `RISKS.md`; SYS-007 ist behoben (STEP-Import.exe aktiviert den Netzschutz über `step_netz` vor jeder Messung, `step_start.py`).

## 11. Sicherheitskonzept (Ist)

Signierte Updates und Lizenzen (Ed25519), TLS verify-full zur Server-DB, Zertifikatsverwaltung, DB-Login je
Mitarbeiter, Rollen/Einzelrechte (`zugang_*`, TOTP für Konten), Offline-Anmeldung 14 Tage (scrypt, DPAPI),
Zugangsdaten nur in der Windows-Anmeldeinformationsverwaltung, Geheimnis-Test im CI, Cython statt Quelltext,
kein Internet. Offene P1/P2 siehe Systemaudit: SYS-001 (Mitarbeiter-Login kann am Programm vorbei Systemtabellen
ändern; teilweise behoben, Rest L05), SYS-002, SYS-009 (Repository öffentlich, ruht auf Patricks Entscheidung).

## 12. Sicherung und Wiederherstellung (Ist)

- Lokal: Sicherung beim Start/Beenden/vor Update/Schema/Import, SQLite-Kopie **und** pg_dump (doppelt, DH-01),
  Staffelung, zweiter Ordner, Dokumentenspiegel, wöchentliche Probe-Wiederherstellung.
- Server: täglich `pg_dump` mit Snapshot und Prüfsummen je Tabelle, **Rücksicherungsprobe**, Warnung > 36 h;
  kein WAL-Archiv (Verlust bis ~14 h möglich) – wird im laufenden Plan „Serverbetrieb robuster“ (S1) gebaut.

## 13. Technische Schulden (priorisiert)

| Nr. | Schuld | Beleg | Wirkung |
|---|---|---|---|
| TS-01 | Flaches Paket, Import-Knäuel, SQL in 131 Modulen | Software-Audit A-02, [M0] | Module nicht einzeln austauschbar, Datenschicht nicht kapselbar |
| TS-02 | Sehr große Fenster/Funktionen (`angebot_fenster.py` > 11.000 Zeilen, `rechnen._kalkulation` 553 Zeilen) | Software-Audit W-01 | Änderungsrisiko |
| TS-03 | Zwei Rechenwelten (STEP-Kanten vs. Formeln) ohne Längenbilanz gegeneinander | Algorithmus-Audit 3.1 | Fehler wie AA-01/AA-02 bleiben unbemerkt (beide behoben) |
| TS-04 | Rechte im Serverbetrieb teils nur im Programm | SYS-001, L05 | Mitarbeiter-Login am Programm vorbei |
| TS-05 | Notbetrieb nur nach Neustart, Eingaben nur im RAM gemerkt | Serverbetrieb-Plan B2/B3 | Offline nicht nahtlos |
| TS-06 | Sicherungen doppelt (SQLite + pg_dump), Dateien mehrfach abgelegt | DH-01…05 | Speicherwachstum (4 GB bei 200 Angeboten) |
| TS-07 | Viele Kopien kleiner Hilfsfunktionen, 826 `except Exception` | Software-Audit R-01, W-03 | Wartung |
| TS-08 | Wenige echte Referenzfälle aus der Praxis (nur synthetische) | Lückenregister „Braucht Patrick“ | fachliche Sollwerte fehlen |
| TS-09 | Windows-/Mehrplatz-Abnahme nur teilweise | Systemaudit 9, Windows-Abnahme-Checkliste | Restrisiko Echtbetrieb |
