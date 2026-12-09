# Systemaudit A-2026-008 – Gesamtbericht (03.12.2026)

Auftrag: `A-2026-008_Vollstaendiges_Systemaudit_und_Arbeitsauftrag_Claude` (Patrick, 03.12.2026).
Ausführender: Claude (Hauptentwickler). Art: nur lesend. Keine Produktdatei geändert, keine Datenbank, kein Release,
kein fremder Zweig angefasst. Ergebnisse nur unter `docs/system-audit/` auf `claude/project-thread-k6jtve`.

Zugehörige Dateien:

- [Befundregister](SYSTEMAUDIT_BEFUNDE_2026-12-03.md) (SYS-001 bis SYS-024, mit Fundstelle und Beleg)
- [Maßnahmenplan](SYSTEMAUDIT_MASSNAHMENPLAN_2026-12-03.md) (Pakete A bis H)
- [Testmatrix](SYSTEMAUDIT_TESTMATRIX_2026-12-03.md) (Komponenten, 12 Pflicht-Szenarien, gelaufene Tests)
- Audit-Proben (ohne Produktänderung, wiederholbar): [proben_2026-12-03/](proben_2026-12-03/)

---

## 1. Management-Zusammenfassung

**Gesamtzustand.** Die Kernregeln des Projekts (Updates nur aus signierten `.rlupdate`, kein Rechnen am Server,
PostgreSQL als Hauptdatenbank der Kalkulation, Notbetrieb mit Konfliktablage, Modul-Ausblendung) sind im Code
umgesetzt und durch Tests abgesichert; 30 dafür einschlägige Testdateien liefen in diesem Audit mit echtem
PostgreSQL 16 grün. Die früheren Audit-Befunde (Netz 02.12., RLUPDATE 01.12., Systemaudit 29.11.) sind bis auf die
unten genannten Reste behoben.

Das Audit hat trotzdem **reale Lücken mit Laufzeitbeleg** gefunden. Die wichtigsten:

| Rang | ID | P | Status | Kurz |
|---|---|---|---|---|
| 1 | SYS-001 | P1 | BESTÄTIGT (A) | Ein Mitarbeiter mit Recht „Bearbeiten“ kann am zentralen Server mit eigener Verbindung die Versionssperre (`server_info.programm`) ändern, das Server- und das Zugangsprotokoll löschen, alle Positionen löschen, das Nummernregister `server_nummern` leeren und Angebote ändern. Geschützt sind serverseitig nur Stammdaten und das Löschen von Angeboten. |
| 2 | SYS-002 | P1 | BESTÄTIGT (A) | Netzschutz prüft einen Rechnernamen, verbindet danach aber mit dem Namen statt mit der geprüften Adresse: das Betriebssystem löst ein zweites Mal auf (DNS-Rebinding möglich). |
| 3 | SYS-009 | P1 | BESTÄTIGT (A) | Das Repository ist **öffentlich** (GitHub `visibility: public`). Quellcode, Sicherheitsmechanismen und Kalkulationslogik sind für jeden lesbar; Workflow-Kommentare behaupten „dieses ist privat“. Entscheidung Patrick (offener Punkt seit November). |
| 4 | SYS-010 | P2 | BESTÄTIGT (A) | `main` wird nach dem Merge nicht mehr geprüft (Merge-Commit `fa534ba` hat keinen einzigen Check-Lauf), der Pflicht-Check ist nicht „strict“ und verlangt 0 Reviews. Zwei einzeln grüne PRs können `main` gemeinsam rot machen; Patricks Freigabe ist nur organisatorisch. |
| 5 | SYS-011 | P2 | BESTÄTIGT (A) | Der wöchentliche Lauf „Pruefung/abdeckung“ ist am 23.11. und 30.11. **rot** (3 rote, 6 instabile Tests) – ohne erkennbare Behandlung. |
| 6 | SYS-003/-004/-005 | P2 | BESTÄTIGT (A) bzw. RISIKO | UNC-Pfade mit WebDAV-Zusatz (`\\host@SSL\…`) und nicht auflösbare Namen passieren die Pfad- und libpq-Prüfung; Pfade am Arbeitsplatz (Update-Ordner, gemeinsamer Ordner, ERP-Ablage …) werden gar nicht geprüft. |
| 7 | SYS-013 | P2 | WAHRSCHEINLICH (B) | Notbetrieb-Rückübertragung ist im Pfad „als neues Angebot“ nicht idempotent: Abbruch zwischen Schreiben und Merken erzeugt beim Wiederholen ein Duplikat. |

**Anzahl:** 0 × P0, 4 × P1 (SYS-001, -002, -009, SYS-021 als Nachweislücke), 12 × P2, 8 × P3. Kein P0 bestätigt:
Es wurde kein Weg gefunden, die Signaturprüfung zu umgehen, ein Programm ins Internet zu bringen ohne
Fehlkonfiguration durch einen Verwalter, oder Daten unbemerkt zu verlieren. SYS-001 ist der Grenzfall: Er braucht
einen gültigen Mitarbeiter-Login und absichtliches Handeln am Programm vorbei; dann ist Datenverlust (Positionen,
Nummernregister, Protokolle) möglich. Deshalb P1 mit höchster Dringlichkeit.

**Release-/Betriebsfähigkeit.** Lokaler Betrieb (PostgreSQL je PC): keine blockierenden Befunde. Zentraler
Serverbetrieb mit mehreren Mitarbeitern: betreibbar, wenn den Mitarbeitern vertraut wird; SYS-001 sollte vor einem
breiteren Rollout (10–25 Plätze) behoben sein.

**Grenzen.** Keine Windows-Umgebung, kein Installer-/Dienst-Test, kein Lasttest mit 10–25 echten Plätzen, kein
Paketmitschnitt, keine echten Kundendateien, keine Ausgabekanal-Vergleiche (UI/PDF/Export) über synthetische
Referenzen hinaus, keine Benchmarks neu gemessen. Diese Bereiche sind in der Testmatrix als „nicht möglich“ bzw.
„nicht ausgeführt“ markiert.

**Abschlussentscheidung (Abschnitt 17 des Auftrags):** **4 – Audit nicht vollständig – wesentliche Bereiche konnten
nicht geprüft werden** (Windows, Installer/Dienst, Mehrplatz-Last, Ausgabekanäle, Performance). Für die geprüften
Bereiche gilt: **betriebsbereit nach Behebung der P1-Befunde SYS-001 und SYS-002** (SYS-009 ist eine
Entscheidung, kein Codefehler). Das ist keine Release- oder Merge-Freigabe.

---

## 2. Geprüfter Stand

| Punkt | Wert |
|---|---|
| Repository | `patrickbrundiers-dev/Rohrlaser-Kalkulation-` (öffentlich) |
| Geprüfter Commit | `main` = `fa534ba9d5f59fab58f8aa997aac985bb3ba82ad` (Merge #785, 03.12.2026). Der Auftrag nennt `bb6ddf1` (#789); danach kam nur #785 (Packplan) hinzu. |
| Zeitpunkt | 03.12.2026, 20:31–22:30 UTC |
| Programmversion | Kalkulation `0.9.627`, Auslastung `3.17.0`, Schema `109` (`datenbank.SCHEMA_VERSION` = `zugang_daten.SCHEMA`, stimmen überein) |
| Umfang | 1.898 Dateien im Git-Baum (programm 787, tests 930, docs 114, werkzeuge 30); `programm/rohrlaser` 718 Dateien; 348.485 Zeilen Python in `programm`, 151.383 in `tests`. Die Zahl 1.955 im Auftrag zählt offenbar Ordner mit. |
| Tests | 705 Testdateien, alle registriert (TESTS 700, LANGSAM 3, EIGEN 2; keine fehlt, keine verwaist) |
| Arbeitszweig | `claude/project-thread-k6jtve` (nur Berichte und Proben) |

### 2.1 Offene PRs zum Prüfzeitpunkt (Basis, Konflikt, Checks)

Checks nach GitHub-API, je Head-Commit. „skipped“ ist kein grüner Nachweis (Entwürfe werden nicht geprüft).

| PR | Entwurf | Basis | Zustand | Checks | Inhalt |
|---|---|---|---|---|---|
| #798 | ja | `claude/anfragen-abschlusspruefung` | clean | alle skipped | A-2026-004 P3 Anfrageverwaltung |
| #797 | ja | main | clean | skipped | A-2026-007 Phase 0 + P1a/P1b (0.9.628) |
| #796 | ja | #795 | clean | skipped | C-2026-002 P5 |
| #795 | ja | #794 | clean | skipped | C-2026-002 P4 |
| #794 | ja | #793 | clean | skipped | C-2026-002 P3 |
| #793 | ja | #792 | **dirty** | skipped | C-2026-002 P2 |
| #792 | nein | main | **dirty** | tests success | C-2026-002 P1b Schnellmodus |
| #791 | nein | main | **dirty** | keine | A-2026-006 Anfrageerkennung |
| #790 | nein | main | blocked | teil 1–3 in_progress | Laserzeit je Wanddicke |
| #787 | ja | main | clean | skipped | A-2026-004 Phase 0 (Doku) |
| #786 | ja | #784 | clean | skipped | C-2026-003 |
| #784 | ja | #783 | clean | skipped | C-2026-001 P5 |
| #783 | nein | main | blocked | teil 1–3 in_progress | C-2026-001 P4 |
| #777 | nein | main | unknown | tests success | Dependabot Actions |
| #773, #772 | ja | main | – | keine | Copilot-Analysen |
| #751 | ja | main | unknown | skipped | Codex Netzwerk-/Offline-Audit |

Keine fremden Zweige wurden geändert. Inhalte offener PRs gelten in diesem Bericht nicht als „in main“.

### 2.2 CI-Lage

| Lauf | Ergebnis |
|---|---|
| Merge-Commit `fa534ba` auf main | **keine Check-Runs** (Push auf main startet laut `paket.yml` Z. 13 nichts) |
| Pruefung (wöchentlich) 23.11. und 30.11. | **failure**, Job `abdeckung`: rot `test_rl_auslastung`, `test_angebot_leistung`, `test_performance_1011`; instabil `test_layout_rundgang`, `test_kontur_erkennung`, `test_packkern`, `test_visualisierung_v2`, `test_lesemodus`, `test_werkzeugleiste` |
| Paket (von Hand) 30.11.–03.12. | 5 × success, 1 × cancelled (30.11. 20:56) |
| Ruleset „main schützen“ | Pflicht-Check `tests`, `strict_required_status_checks_policy: false`, `required_approving_review_count: 0`, keine Bypass-Akteure |

## 3. Testumgebung und ausgeführte Befehle

Linux-Container (Ubuntu 24.04), Python 3.13.18, PostgreSQL 16.15, PySide6-Essentials 6.12.0 (offscreen),
cadquery-ocp 8.0.1.1.0, cryptography 50.0.1. Kein Windows, kein Outlook, keine GPU.

| Befehl | Exit | Dauer |
|---|---|---|
| `ruff check programm tests werkzeuge anleitung` | 0 („All checks passed“) | < 1 s |
| Registrierungsprüfung `tests/alle.py` (TESTS/LANGSAM/EIGEN gegen `tests/test_*.py`) | 0, nichts fehlt | < 1 s |
| `werkzeuge/mit_pg.py -- tests/alle.py -j 4 --nur …` (30 Testdateien, Liste in der Testmatrix) als Benutzer `nobody` | 1 → 25 grün, 5 rot | 171 s |
| Wiederholung der 5 roten + 4 instabilen nach Installation von `libegl1` | **0, alle 9 grün** | ca. 60 s |
| `probe_netzschutz.py` | 0, 7 Befunde in 15 Proben | < 1 s |
| `probe_serverrechte.py` (eigener Wegwerf-Server, Transaktionen zurückgerollt) | 0, 6 Befunde in 16 Proben | ca. 40 s |

Die 5 roten Tests im ersten Lauf waren Umgebungsfehler (`ImportError: libEGL.so.1`), keine Programmfehler; nach
Installation der Systembibliothek liefen sie grün. Die ganze Suite (`alle.py` ohne `--nur`) lief **nicht**.

## 4. Architektur (Phase 1)

### 4.1 Einstiegspunkte und Prozesse

| Prozess | Einstieg | Netzschutz | Anmerkung |
|---|---|---|---|
| Kalkulation (Desktop) | `programm/start.py` → `rohrlaser.__main__.main` | ja, Zeile 8, vor jedem anderen Import | |
| Optimierer-Hilfsprozess | `start.py --optimierer` (`rohrlaser.parallel`) | ja (gleicher Start) | |
| Server-Befehle, Rechner-Dienst | `start.py --server …` → `server_betrieb.konsole_main` | ja | Dienst = Aufgabenplanung mit `--server` |
| Server-Assistent | `start.py --server-assistent` | ja | |
| Auslastung (eigenständig) | `start_auslastung.py` → `rl_auslastung.__main__` | ja, Z. 132 | |
| STEP-Import.exe (Messung, Export, Vorschau) | `step_messung/step_start.py` | **nein** | SYS-007 |
| Entwicklerstart `python -m rohrlaser` | `rohrlaser/__main__.py` | **nein** | nur Entwicklung, SYS-007 |
| Installer (Inno Setup) | `programm/installer/*.iss` | – | keine Download-/HTTP-Stellen gefunden |

Prozessgrenze Desktop ↔ Messung: `QProcess` mit Fortschrittszeilen auf stdout und Ergebnisdatei
(`angebot_fenster._messen`, Z. 11912 ff.). Absturz und Rückgabewert ≠ 0/1 werden gemeldet; beim Abbruch wird eine halb
geschriebene Zeile verworfen (`_teilergebnis`). Es gibt keinen festen Zeitabbruch; der Benutzer bricht ab.

### 4.2 Datenfluss und Kerne

- **Rechenkern** (`rechnen`, `kalkulation`, Nesting, Fracht) ohne Qt, an Arbeitsplatz gebunden; der Server rechnet
  nicht (`server_auftraege` kennt nur `uebernahme`, `server_update`; Test `test_server_audit_2911` SA-03 grün).
- **Datenhaltung Kalkulation:** PostgreSQL je PC (`pg_lokal`) oder zentral (`server_betrieb`); SQLite nur als Datei
  für Sicherung/Austausch/Cache (SYS-019 zu Lücken in der Liste).
- **Auslastung:** ein Kern `programm/rl_auslastung` (`test_auslastung_kern` grün); eigener Datenspeicher mit
  **SQLite als Standard**, auch im Netzordner geteilt (SYS-019).
- **Arbeitsplatz ↔ Server ↔ Notbetrieb:** libpq/TLS `verify-full` zum Server; Spiegel per `pg_dump` lokal; Notbetrieb
  im eingebetteten PG; Rückübertragung je Angebot über Fingerabdrücke (`notbetrieb.uebertragen`).
- **Kopplung:** Stand 29.11. (H-01): 551 Module in einer Importgruppe über Funktions-Imports; nicht neu gemessen.

### 4.3 Werden die Architekturregeln im Code durchgesetzt?

| Regel | Durchsetzung im Code | Ergebnis |
|---|---|---|
| Kein Internet | `netzschutz` (Python-Sockets), `ziel_pruefen` (libpq), `pfad_pruefen` (nur Server-Pfade) | weitgehend; Lücken SYS-002 bis -007 |
| Nur `.rlupdate` | `update.quelle_pruefen`, Signatur vor Verwendung der Liste, Pakete nur nach Prüfsumme | ja (Tests grün) |
| Server rechnet nicht | CHECK in DB, Dienst ohne Messprogramm | ja |
| PG Hauptdatenbank | Kalkulation ja; Auslastung nein (SYS-019) | teilweise |
| Versionssperre im Serverbetrieb | nur im Programm; DB-Wert vom Mitarbeiter änderbar | **nein** (SYS-001) |
| Einzelrechte am Server | Trigger auf 57 Stammdatentabellen + Angebot löschen | teilweise (SYS-001) |
| Module unsichtbar | `funktionen.an()` (87 Aufrufstellen), `test_module_ausblenden` mit `modul_rundgang` | ja (Test grün) |

## 5. Ergebnisse je Phase (Kurzfassung, Details im Befundregister)

**Phase 2 – Fachliche Korrektheit.** `test_referenz_kalkulation` (12 von Hand nachgerechnete Aufträge),
`test_regression_ergebnisse` und `test_step_einheit` grün. Kein Vergleich UI ↔ PDF ↔ Export ↔ Nachkalkulation
durchgeführt (SYS-PRE-008 bleibt RISIKO/LÜCKE, SYS-022). Es fehlen weiterhin fachliche Sollwerte aus echten
Angeboten (offene Frage 1 aus dem Audit 29.11.). Keine Referenzwerte verändert.

**Phase 3 – Datenbank/Notbetrieb/Sicherung.** Nummernvergabe mit Advisory-Lock, Notbetrieb mit Konfliktablage,
Sicherung mit Rücksicherungsprobe und Zweitziel-Prüfsumme sind vorhanden und getestet (`test_notbetrieb`,
`test_server_sicherung`, `test_server_zusammenarbeit` grün). Befunde: SYS-013 (Duplikat bei Wiederholung), SYS-014
(Schreibfenster), SYS-015 (Offline-Anmeldung ohne Uhrprüfung), SYS-016 (Sicherungsinhalt auf Zweitziel ungeschützt),
SYS-017 (Rollen vor Prüfung angelegt).

**Phase 4 – Netz/Sicherheit.** SYS-001 bis SYS-007, SYS-009. Bind/`pg_hba`: nur interne Netze (Test
`test_server_netz_aussen` grün). SQL: keine Nutzerwerte in f-Strings gefunden (Stand 29.11. bestätigt durch Stichprobe
der neuen Serverdateien).

**Phase 5 – Lizenz/Update.** Signatur Ed25519 mit fest eingebautem Schlüssel `U1`; Update-Datei wird erst auf
erlaubte Namen geprüft, nur Liste+Signatur ausgepackt, Signatur geprüft, dann Pakete mit Größen- und
SHA-256-Grenzen; Journal und Rückweg. Lizenz mit Uhr-Rückstellschutz. Befund nur SYS-018 (P3). Windows-spezifische
Fälle (Junction, gesperrte Datei, Virenscanner) nicht prüfbar.

**Phase 6 – Desktop/UI.** Modul-Ausblendung durch Test belegt. Browser-Links: nur `mailto:` und lokale Dateien
(`kunden_seite._link` lehnt Webadressen ab). Bedienung, Skalierung, Tastatur nicht geprüft.

**Phase 7 – Performance.** Nicht neu gemessen. Belegt ist nur: Zeitgrenzen-Tests fallen unter `coverage` um
(SYS-011). Werte vom 29.11. (STEP 1,2–9,9 s, Optimieren XL 4,6 s) gelten als „nicht neu bestätigt“.

**Phase 8 – Tests/CI.** SYS-010, SYS-011, SYS-012, SYS-021. Positiv: Actions auf Commit-SHA gepinnt (geprüft durch
`test_ki_regeln`, grün), `permissions: contents: read` als Vorgabe, Releases in `paket.yml` nur über Environment
`produktiv`.

**Phase 9 – Doku/Betrieb.** SYS-008 (SYS-PRE-001 bestätigt), SYS-019 (SQLite-Liste veraltet), SYS-023.

## 6. Abgleich früherer Audit-Berichte

| Früherer Befund | Quelle | Stand auf `fa534ba` |
|---|---|---|
| N-01 libpq ohne Netzschutz | SERVER_NETZ_AUSSEN_0212 | BEHOBEN (`db_verbindung.py:496`, `server_betrieb.py:675`), Rest: SYS-005 |
| N-02/N-03 pg_hba/Firewall öffentlich | dto. | BEHOBEN (`test_server_netz_aussen` grün) |
| N-04 UNC öffentlich | dto. | TEILWEISE: Server-Pfade geprüft, aber `@SSL`-Umgehung (SYS-003); Arbeitsplatz-Pfade ungeprüft (SYS-004) |
| N-05/N-06 | dto. | BEHOBEN bzw. Warnung vorhanden |
| RLUPDATE 1–10 | RLUPDATE_PRUEFBERICHT_0112 | BEHOBEN, Tests grün; Windows-Nachweis weiter offen (SYS-021) |
| SA-01…SA-04 | SYSTEMAUDIT_2911 | BEHOBEN (`test_server_audit_2911` grün); aber Schutzumfang zu eng: SYS-001 |
| S-01 Schlüsselrechte | dto. | BEHOBEN im Code (`server_assistent.py:330`, `icacls /inheritance:r`); am Windows-Server nicht erneut geprüft |
| B5-02 Dialog Serverausfall | dto. | BEHOBEN (`fenster.py:3479`) |
| ST-01 STEP in Metern | dto. | BEHOBEN (`test_step_einheit` grün) |
| T-01 Absturz `test_server_rechnen` | dto. | ERLEDIGT durch Entfernen des Tests mit dem Server-Rechnen (#767) |
| Maßnahme 5 CI: Server-Befehle am Windows-Build | dto. | OFFEN (kein `--server`-Aufruf in `paket.yml`) → SYS-021 |
| Lasttest 10–25 Plätze | dto. | OFFEN → SYS-021 |
| SEC-03 Admin-Schutz lokal | OPEN_ISSUES | unverändert offen (bewusst) |
| PR #751 (Codex Netzwerk-Audit) | – | weiter Entwurf, nicht in main; nicht als erledigt gewertet |

## 7. Vorbefunde SYS-PRE-001 bis SYS-PRE-010

| Vorbefund | Ergebnis | Überführt in |
|---|---|---|
| PRE-001 Doku-Drift Update | **bestätigt** (Doku); kein aktiver Produktivpfad ins Internet gefunden (`quelle_pruefen` lehnt jede Adresse ab, `RL_UPDATE_QUELLE` mit https wird abgewiesen, Test `test_update_offline` grün) | SYS-008 |
| PRE-002 DNS/TOCTOU | **bestätigt** (Probe P1, P2) | SYS-002, SYS-005, SYS-006 |
| PRE-003 Prozessmatrix | **teilweise bestätigt**: STEP-Import.exe ohne Netzschutz; alle übrigen Einstiege aktivieren ihn vor dem ersten Netzzugriff | SYS-007 |
| PRE-004 Notbetrieb | Konzept und Tests vorhanden (grün); Idempotenzlücke im Neu-Pfad, Schreibfenster, Uhr | SYS-013, -014, -015; Szenarien 1–12 überwiegend NICHT GEPRÜFT |
| PRE-005 Sicherung | Rücksicherungsprobe und Zweitziel-Prüfsumme vorhanden (Test grün); Schutz der Inhalte und Reihenfolge beim Zurückholen | SYS-016, -017; Neuaufbau auf Ersatzhardware NICHT GEPRÜFT |
| PRE-006 DB-Rechte | **bestätigt** (Probe, echter Server) | SYS-001; Verbindungszahl SYS-024 |
| PRE-007 `.rlupdate` | Negativfälle in `test_rlupdate_offline`, `test_update_haertung` grün; NFC/NFD-Dubletten sind unter NTFS verschiedene Namen (kein Befund) | SYS-018; Windows-Fälle NICHT GEPRÜFT |
| PRE-008 Ausgabekanäle | nicht durchgeführt | SYS-022 (RISIKO/LÜCKE) |
| PRE-009 STEP-Prozess | Absturz, Rückgabewert, abgeschnittene Zeile behandelt; kein Zeitabbruch ohne Benutzer; kein Netzschutz | SYS-007, SYS-020 |
| PRE-010 Testarchitektur | Registrierung vollständig; wöchentlicher Coverage-Lauf rot; kritische Regeln ohne Negativtest (SYS-001) | SYS-011, SYS-021 |

## 8. Nicht reproduzierbare Hinweise

- Instabile Tests aus dem Wochenlauf (`test_layout_rundgang`, `test_kontur_erkennung`, `test_packkern`,
  `test_visualisierung_v2`, `test_lesemodus`, `test_werkzeugleiste`): hier nicht gelaufen, Ursache unbekannt.
- `test_server_mehrplatz`, `test_server_zusammenarbeit`, `test_server_sicherung`, `test_server_fernupdate`,
  `test_notbetrieb` waren im ersten Lauf rot und allein grün – Ursache war die fehlende Systembibliothek, nicht
  Instabilität (zweiter Lauf mit Bibliothek grün).

## 9. Nicht verfügbare Testumgebungen

Windows 10/11 und Windows Server (Installer, Dienst, Aufgabenplanung, Dateisperren, Virenscanner, ACL, WebClient),
klassisches Outlook (COM), echtes Netzlaufwerk mit mehreren PCs, 10–25 echte Plätze, Paketmitschnitt/Firewall-Log,
Ersatzhardware für Restore, echte Kunden-STEP und bestätigte Angebote.

## 10. Offene Fragen an Patrick (nur fachliche Entscheidungen)

1. **Repository privat stellen?** (SYS-009) Empfehlung: ja; der Update-Kanal liegt ohnehin im eigenen Repository
   `Rohrlaser-Updates`.
2. **Wie weit sollen Mitarbeiter-Logins am Server beschränkt werden?** (SYS-001) Empfehlung: Systemtabellen
   (`server_info`, `server_nummern`, Protokolle) nur über Serverfunktionen; Angebots-/Positionsdaten weiter frei,
   aber Massenlöschen und Protokoll-Manipulation gesperrt.
3. **Auslastung auf SQLite lassen?** (SYS-019) Die Regel „PostgreSQL einzige Datenbank“ gilt laut AGENTS.md für
   Hauptdaten; die Auslastung ist bisher bewusst ausgenommen. Empfehlung: Ausnahme ausdrücklich in AGENTS.md und
   `sqlite-verwendung.md` eintragen, Umstellung separat planen.
4. **Soll `main` nach jedem Merge wieder geprüft werden?** (SYS-010) Empfehlung: Check „strict“ einschalten oder
   einen kurzen Push-Lauf auf main ergänzen.
