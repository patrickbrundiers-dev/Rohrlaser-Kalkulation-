# NexTube Systemaudit (Claude), 29.11.2026

Grundlage: Testauftrag „NexTube_Claude_Systemaudit_Testauftrag.md“ (Patrick, 29.11.2026), Abschnitt 15.
Zwei Prüfer haben gearbeitet: dieser Code-Thread (Repository, Container mit PostgreSQL 16) und der Laptop-Thread
(Programm und Test-Server auf dem Laptop FAM_BRUNDIERS). Die Laptop-Berichte sind eingearbeitet:
`NexTube_Systemaudit_Etappe1_Bestandsbericht.md` und `Etappe5_Server_Laufzeittests.md` (Projektordner).

Keine Passwörter, Schlüssel oder Tokens in diesem Bericht. Keine produktiven Daten verändert.

---

## 1. Management-Zusammenfassung

- **Kritisch, behoben (PR #728):** Am zentralen Server ließen sich die Einzelrechte umgehen. Ein Mitarbeiter mit
  Bearbeiten-Recht konnte die Rechteprüfung abschalten (SA-01). Ein Verwalter konnte über einen eigenen Trigger
  Superuser werden, sobald der Server selbst als Superuser in den Programmdaten schrieb (SA-02). Beides ist im
  Container mit echtem PostgreSQL nachgestellt und durch Tests abgesichert.
- **Hoch, behoben (PR #728):** Rechenaufträge gaben Angaben und Dateipfade ungeprüft an das Messprogramm (SA-03).
  „Daten übertragen“ glaubte dem Kürzel in den Angaben statt dem Login (SA-04). Die Statusabfrage meldete „Server
  läuft nicht“, obwohl der Dienst lief (B5-01).
- **Hoch, im Laptop-Test gefunden und behoben bzw. in Arbeit:** S-01 (Schlüsseldateien für alle Windows-Benutzer
  lesbar) am Laptop korrigiert; B5-02 und B5-03 baut der Server-Thread (PR #727); B5-04 war schon behoben (#723).
- **Berechnungskern:** 12 von Hand nachgerechnete Referenzaufträge stimmen; Ergebnisse mit verschiedenen
  Hash-Startwerten bitgleich. Es fehlen fachliche Sollwerte aus echten Angeboten (offene Frage 1).
- **STEP-Import:** 18 Referenzdateien in 1,2 bis 9,9 s. Kaputte Dateien werden sauber als „nicht lesbar“ gemeldet.
  Eine Datei in Metern wird aber als 60 m breites Rohr „plausibel“ gemessen und braucht 189 s (ST-01, Mittel).
- **Nicht geprüft:** Lasttest 5/10/15/25 Plätze, saubere Installation auf frischem Windows, Arbeits-PC. Gründe in
  Abschnitt 20.

## 2. Untersuchte Commit-ID und Branch

| Punkt | Wert |
|---|---|
| Repository | `patrickbrundiers-dev/Rohrlaser-Kalkulation-` |
| Basis der Prüfung | `main` bei `ae911b9` (Version 0.9.577, Merge #726) |
| Arbeitsbranch | `claude/project-thread-mciufk` (PR #728, Entwurf) |
| Mit eingearbeitet | Branch von PR #727 (`claude/project-thread-swfzii`, 0.9.578), weil dieselben Server-Dateien betroffen sind |
| Laptop | installiert 0.9.571.2853 (Arbeitsplatz und Server) |

## 3. Architekturübersicht

Python 3.12, Oberfläche PySide6 (Qt 6), Datenhaltung PostgreSQL 16 (je PC oder zentraler Server), Windows-Paket
über PyInstaller und Cython, Online-Update aus dem Repository Rohrlaser-Updates (signiert).

| Messwert (Stand ae911b9) | Wert |
|---|---|
| Module in `programm/rohrlaser` | 694, zusammen 300.305 Zeilen |
| Module mit Qt-Import / ohne Qt | 258 / 436 |
| Größte Module | `angebot_fenster` 11.759, `rechnen` 6.243, `fenster` 6.078 Zeilen |
| Am häufigsten importiert | `stammdaten` und `rechnen` (je 161 Module) |
| Import-Zyklen auf Modulebene | keine; mit Imports in Funktionen eine große Gruppe von 551 Modulen |
| Breite `except Exception` | 803, davon 533 mit Begründung (`noqa: BLE001`), 48 nur mit `pass` |
| Module mit Threads oder Prozessen | 28 (47 Stellen) |
| `shell=True` | keine Stelle |
| SQL aus f-Strings mit Nutzereingaben | keine gefunden (nur Konstanten für Tabellennamen, Werte immer als Parameter) |

Schichten: Rechenkern (`rechnen`, `kalkulation`, Nesting, Fracht) ist von Qt getrennt und direkt testbar. Die
großen Fenstermodule mischen Darstellung und Ablaufsteuerung; das erschwert Tests der Oberfläche. Der Server-Teil
(`server_*`, `zugang_server`, `pg_lokal`) ist klar abgegrenzt und hat eigene Integrationstests mit echtem
PostgreSQL.

Bewertung: Die tiefen Funktions-Imports verbergen eine sehr enge Kopplung (551 Module in einer Gruppe). Kein
akuter Fehler, aber jede Änderung an `stammdaten` oder `rechnen` wirkt potentiell überall (Hinweis H-01).

## 4. Geprüfte Module und nicht geprüfte Bereiche

| Bereich | Geprüft | Wie |
|---|---|---|
| Server-Rechte, Rollen, Trigger (`server_rechte`, `server_betrieb`, `server_dienst`) | ja | Angriffe mit eigenen Verbindungen nachgestellt, Code gelesen |
| Rechner-Dienst, Übertragen, Übernahme, Sicherung, Update-Rückweg, Assistent | ja | Code gelesen, Tests mit Fallen-Triggern |
| Berechnungskern | ja | Referenzaufträge, Regressionstest, Reproduzierbarkeit |
| STEP-Import | ja | Benchmark mit Referenz- und kaputten Dateien |
| Oberfläche | nur Laptop-Test | 149 Ansichten und 79 Einstellungsseiten ohne Absturz (Laptop-Thread) |
| Lizenz und Admin-Signatur | nein, nur Stand übernommen | im Audit vom 17.11. geprüft (SEC-01/02, #546) |
| Installation, Deinstallation auf frischem System | nein | keine VM (Abschnitt 20) |
| Fracht, Verpackung, Nesting im Einzelnen | nein | außerhalb der Zeit; Regressionstests laufen in der CI |

## 5. Berechnungskern

| Prüfung | Ergebnis |
|---|---|
| `tests/test_referenz_kalkulation.py` (12 Referenzaufträge, Material, Zeit, Zuschläge, Skonto, Rundung von Hand nachgerechnet) | alle stimmen |
| `tests/test_regression_ergebnisse.py` mit `PYTHONHASHSEED` 0 und 4711 | Exit 0, Ergebnisse bitgleich |
| Rundung | erst am Ende je Position und Summe (bereits im Audit 17.11. geprüft, #550) |
| Reproduzierbarkeit lokal ↔ Server | gleiche Rechenfunktion an beiden Stellen; am echten Server nicht verglichen |

Aus dem Laptop-Test (vor dem Audit, an Fix-Threads gegeben): 12 ct Abweichung PDF ↔ Angebot, Preisuntergrenze ohne
Skonto, Preis bei Stange länger als Maschine. Diese Punkte sind laut Projektstand in eigenen PRs bearbeitet und hier
nicht erneut geprüft.

Fachliche Sollwerte: Die Referenzfälle sind mathematisch nachgerechnet, nicht mit echten Angebotspreisen
abgeglichen. Dafür fehlen bestätigte Angebote (offene Frage 1). Es wurden keine Sollwerte erfunden.

## 6. STEP-/CAD-Import

Werkzeug: `werkzeuge/step_benchmark.py lauf … --prozesse 1`, Container (4 Kerne).

| Datei | Ergebnis | Zeit | RAM |
|---|---|---|---|
| 18 Referenz-STEPs | alle gemessen (rc 0) | 1,2 bis 2,1 s, REF15 9,9 s | etwa 300 MB |
| leer, abgeschnitten, Zufallsbytes | „nicht lesbar“ mit Syntaxfehler-Text im Ergebnis | < 2 s | klein |
| ohne Geometrie | „nicht messbar“, Hinweis „Kein Körper und keine Fläche in der Datei“ | < 2 s | klein |
| Einheit Meter (Rohr 60×40×2 mm in m) | als Rechteckrohr 60.000 × 40.000 × 2.000 mm, 1.000 m lang, Prüfstatus **plausibel** | **188,9 s** | **801 MB** |

Befund ST-01 (Mittel): Die Einheit wird richtig in mm umgerechnet, die Datei war absichtlich falsch skaliert.
Trotzdem darf ein Rohr mit 60 m Kantenlänge und 2 m Wand nicht „plausibel“ sein, und die Messung blockiert drei
Minuten. Vorschlag: Plausibilitätsgrenzen (z. B. Kantenlänge > 1.000 mm oder Wand > 50 mm ⇒ „unplausibel, Einheit
prüfen“) vor der teuren Messung, mit Abbruch. Regressionstest: Meterdatei endet in < 10 s mit Hinweis Einheit.

## 7. Desktop-Anwendung

Aus dem Laptop-Thread: Start, Ende, alle Ansichten und Einstellungsseiten ohne Absturz. Beim Serverausfall stürzt das
Programm nicht ab und verbindet sich selbst wieder, zeigt aber „Unerwarteter Fehler“ statt der Auswahl „Noch
einmal / Lokal arbeiten / Beenden“ (B5-02, in PR #727). Skalierung 125/150 % und Tastaturbedienung wurden nicht
gesondert geprüft.

## 8. Serveranbindung

| Thema | Ergebnis |
|---|---|
| TLS | eigenes CA-Zertifikat, Fingerabdruck in der Zugangsdatei; unverändert |
| Ausfall 60 s (Laptop) | Wiederverbindung gut, Fehlerdialog unklar (B5-02) |
| Server-Befehle | auf 0.9.571 stumm mit Exit 2 (B5-01). Ursache teils fehlendes `--ordner`, teils `pg_ctl status` auf nicht lesbarem Datenordner. Ausgabe seit #723, `laeuft()` in #728 |
| Rechte am Server | SA-01 bis SA-04, Abschnitt 13 |

## 9. Mehrbenutzerbetrieb

Nicht gemessen. Der eingebaute Lasttest (`--server lasttest`) startete auf 0.9.571 nicht (B5-01), Test-Mitarbeiter
hätten eine Admin-Freischaltung gebraucht. Im Container laufen `test_server_mehrplatz`, `test_server_last` und
`test_server_zusammenarbeit` (mehrere Logins, Sperren, gleichzeitiges Bearbeiten) grün; das sind
Funktionsprüfungen, keine Lastwerte. Der Laptop-Thread holt den Lasttest nach dem Sammel-Update nach.

## 10. Datenbank

Laptop: Sicherung in eine isolierte Test-Datenbank zurückgespielt, vollständig gelesen, REINDEX und VACUUM ohne
Befund. Code: Schema-Version, Migrationen und Rücksicherungsprobe sind getestet (`test_server_sicherung`,
`test_server_update`, Rückweg `rollback`). Die Sicherung läuft weiter als Superuser (pg_dump, Zählprüfung nur auf
Basistabellen); `pg_restore` als Superuser bleibt ein geringer Verdacht (H-02).

## 11. Installation, Updates und Betrieb

Server-Update 0.9.570 → 0.9.571 brach auf dem Laptop nach 10 min ab, weil der Rechner-Dienst nicht lief (B5-03, PR
#727). Update-Rückweg `rollback` ist getestet; er schreibt sein Protokoll jetzt als Programmkonto. Saubere
Installation und Deinstallation auf frischem System nicht geprüft (keine VM).

## 12. Lizenzierung und Rechte

Lizenz und signierte Admin-Vorgaben: Stand aus dem Audit 17.11. (#546), nicht erneut geprüft. Rechte am Server:
neu geprüft und gehärtet (Abschnitt 13).

## 13. Sicherheitsbefunde

| ID | Prio | Modul | Befund | Nachweis | Lösung | Regressionstest | Stand |
|---|---|---|---|---|---|---|---|
| SA-01 | Kritisch | `server_rechte` | Mitarbeiter (Bearbeiten, ohne Einzelrecht) schaltet Rechteprüfung ab: `SET session_replication_role = replica` oder als Tabelleneigentümer `ALTER TABLE … DISABLE TRIGGER` | PoC gegen 0.9.577 | Trigger `ENABLE ALWAYS`; Ereignis-Trigger `rl_ddl_schutz` lässt Strukturänderungen nur Verwaltern zu | `test_server_audit_2911` SA-01 | behoben #728 |
| SA-02 | Kritisch | `server_betrieb`, `server_sicherung`, `server_dienst`, `server_update`, `server_assistent`, `server_last`, `server_uebernahme` | Server schrieb und las als Superuser in Programmdaten (auch nach `SET ROLE`). Ein Trigger eines Verwalters mit `RESET ROLE` lief dann als Superuser und machte einen Login zum Superuser | PoC: `rl_ab` wurde Superuser | Datenzugriffe über `programm_verbinden()` als `rohrlaser_app`; `rl_sitzung_beenden` gehört der neuen Rolle `rohrlaser_dienst` (kein Superuser) | SA-02-Fall mit Fallen auf allen Tabellen: einrichten, Zugang, ablage, status, schutz, abmelden, Sicherung, Assistent, Rückweg | behoben #728 |
| SA-03 | Hoch | `server_rechnen` | Rechenauftrag (darf jeder mit Leserecht anlegen) gab beliebige Angaben (z. B. `--json` an fremden Ort) und Pfade (`../`, absolut) an das Messprogramm | Test mit Fake-Messprogramm | Liste erlaubter Angaben mit Wertprüfung, Dateien nur in der Ablage | SA-03 | behoben #728 |
| SA-04 | Hoch | `server_uebertragen` | Verwalter-Prüfung nach Kürzel in den Angaben statt nach Login | Test: AB reicht „--kuerzel PB“ ein | Login aus der Spalte `login` (setzt ein Trigger) | SA-04 | behoben #728 |
| S-01 | Hoch | Server-Assistent | `ca.key`, `server.key`, `pg_zugang.json` erben Rechte von C:\ (alle Benutzer) | `icacls` am Laptop | Vererbung aus, nur Dienstkonto/Admins/SYSTEM; Prüfung in „Zustand prüfen“ | ACL-Prüfung nach Einrichtung | am Laptop korrigiert; im Code durch Server-Thread |
| H-02 | Hinweis | `server_sicherung` | `pg_restore` und `pg_dump` als Superuser | Code | als `rohrlaser_app` mit `--no-owner` prüfen | – | **geprüft 30.11.2026, bleibt**: die Serversicherung schreibt bewusst Eigentümer, Rechte und Zugänge (`pg_dumpall --roles-only`) mit und legt für die Rücksicherungsprobe eine Datenbank an und löscht sie; das kann nur der Verwalter. Sie läuft nur am Server-Rechner über 127.0.0.1. Ohne Eigentümer und Rechte wäre ein neuer Server nach dem Zurückholen nicht sofort benutzbar |

## 14. Liste aller Fehler mit Priorität

| ID | Prio | Kurz | Stand |
|---|---|---|---|
| SA-01 | Kritisch | Rechteprüfung am Server abschaltbar | behoben #728 |
| SA-02 | Kritisch | Weg zum Superuser über Trigger | behoben #728 |
| SA-03 | Hoch | Rechenauftrag ungeprüft | behoben #728 |
| SA-04 | Hoch | Übernahme im Namen eines Verwalters | behoben #728 |
| S-01 | Hoch | Schlüsseldateien für alle lesbar | Laptop korrigiert, Code im Server-Thread |
| B5-01 | Hoch | Server-Befehle stumm, „läuft nicht“ trotz Dienst | #723 (Ausgabe), #728 (`laeuft()`) |
| B5-02 | Mittel | Unklarer Dialog bei Serverausfall | PR #727 |
| B5-03 | Mittel | Update bricht ab, wenn Rechner-Dienst fehlt | PR #727 |
| B5-04 | Mittel | Rechnername in Zugangsdatei nicht auflösbar | #723 |
| ST-01 | Mittel | STEP in Metern: absurde Maße „plausibel“, 189 s | **behoben 0.9.589** (30.11.2026): Größenprüfung vor der Messung (`step_geometrie.masse_unplausibel`, über 10 m³ Material oder 100 m Raumdiagonale), rot mit Hinweis „Maße unplausibel … Einheit der Datei prüfen“; Prüfdatei 60 s → 1 s; `tests/test_step_einheit.py` |
| T-01 | Niedrig | `test_server_rechnen` stürzt gelegentlich beim Interpreter-Ende ab (nach „alle Prüfungen bestanden“; 5 von 7 Läufen Exit 0, auf main 3 von 3) | offen, Ursache vermutlich Thread beim Beenden |

## 15. Performance-Engpässe mit Messwerten

| Stelle | Messwert | Bewertung |
|---|---|---|
| STEP REF15 | 9,9 s (andere 1,2 bis 2,1 s) | bekannt, akzeptabel |
| STEP in falscher Einheit | 188,9 s, 801 MB | ST-01 |
| Optimieren XL | 4,6 s (aus #618) | nicht erneut gemessen |
| Server-Befehle | eine zusätzliche Verbindung je Befehl durch `programm_verbinden` | vernachlässigbar |

## 16. Testabdeckung und fehlende Tests

- 656 Testdateien, alle in `tests/alle.py`. Pflicht-Check `tests` (Linux, Job `paket.yml`: Tests, STEP-Referenz,
  ruff, Abnahme, Anleitung). Wöchentlich `pruefung.yml` mit allen Tests gegen PostgreSQL, Abdeckung und
  `pip-audit`. Windows-Fenstertest `fenster-windows.yml` bei PRs.
- Neu: `tests/test_server_audit_2911.py` (SA-01 bis SA-04, B5-01).
- Fehlend: (1) Server-Befehle am gebauten Windows-Programm, jeder Befehl aus dem IT-Handbuch mit Exit 0 (hätte
  B5-01 gefunden). (2) Plausibilitätsgrenze STEP (ST-01). (3) Lasttest mit Messwerten in isolierter Umgebung.
  (4) Installation/Deinstallation auf frischem Windows. (5) Typprüfung (mypy o. ä.) gibt es nicht.

## 17. Empfohlene Maßnahmen

| Nr | Maßnahme | Aufwand | Stand |
|---|---|---|---|
| 1 | PR #727 und #728 mergen, Sammel-Update | klein | läuft |
| 2 | Laptop: Server-Befehle und Lasttest 1/5/10 mit neuer Version wiederholen | klein | Laptop-Thread |
| 3 | S-01 im Assistenten fest einbauen | klein | Server-Thread |
| 4 | ST-01 Plausibilitätsgrenze vor der STEP-Messung | klein | erledigt 0.9.589 |
| 5 | CI-Job: Server-Befehle am Windows-Build | mittel | offen |
| 6 | Sicherung/Rücksicherung ohne Superuser (H-02) | mittel | geprüft 30.11.2026: kein Umbau (siehe H-02) |
| 7 | T-01 Absturz beim Beenden von `test_server_rechnen` klären | klein | offen |
| 8 | Große Fenstermodule schrittweise teilen (H-01) | groß | offen |

## 18. Offene Fragen und benötigte Freigaben

1. Gibt es fachliche Referenzrechnungen (alte Excel-Kalkulation, bestätigte Angebote), gegen die der Rechenkern
   geprüft werden soll?
2. Soll der Arbeits-PC mit den über 200 Angeboten einbezogen werden (nur lesend, nur Sicherungskopie)?
3. Gibt es eine VM oder einen zweiten Rechner für saubere Installation und Lasttests über 10 Plätze?
4. Test-Mitarbeiter am Test-Server brauchen Patricks Admin-Freischaltung (für Mehrbenutzer- und Lasttest).

## 19. Tatsächlich ausgeführte Tests

| Test | Ort | Ergebnis |
|---|---|---|
| `test_server_audit_2911` (neu) | Container, PostgreSQL 16 | grün; Gegenprobe ohne Fix schlägt fehl |
| 22 bestehende Server- und Zugangstests (betrieb, zugang_server, mehrplatz, ablage, rechnen, zusammenarbeit, uebernahme, last, sicherung, assistent, dienst, verwaltung, update, uebertragen, fernupdate, stabilitaet, pg_rollen, installation, befunde_2911 u. a.) | Container | grün (siehe PR #728 für den letzten Lauf) |
| `test_referenz_kalkulation` | Container | alle Referenzaufträge stimmen |
| `test_regression_ergebnisse` (Seed 0 und 4711) | Container | bitgleich |
| STEP-Benchmark 18 Referenz- + 5 kaputte Dateien | Container | Abschnitt 6 |
| ruff | Container | bestanden |
| Statische Messungen (Module, Imports, except, Threads, shell, SQL) | Container | Abschnitt 3 |
| S-01 Rechte, Sicherung, Ausfall 60 s | Laptop | Etappe-5-Bericht |
| Selbsttest, DB-Prüfung, 149 Ansichten | Laptop | Etappe-1-Bericht |

## 20. Nicht ausgeführte Tests mit Begründung

| Test | Grund |
|---|---|
| Lasttest 1/5/10/15/25 Plätze | Lasttest-Befehl startete auf 0.9.571 nicht; Test-Zugänge brauchen Admin-Freischaltung; 15/25 brauchen eine VM |
| Gleichzeitiges Bearbeiten durch zwei echte Benutzer am Laptop | keine Test-Mitarbeiter (Freischaltung) |
| Netzwerktrennung am Client | Server und Client auf demselben Laptop |
| Installation/Update/Deinstallation auf frischem System | keine VM |
| Windows-Build mit den neuen Server-Änderungen | Release-Bau nur als Sammel-Release, nicht von Claude |
| Lizenz offline/ungültig | im Audit 17.11. geprüft, keine Testlizenz für diesen Lauf |
| Arbeits-PC | nicht erreichbar, nicht freigegeben |
| Skalierung 125/150 %, Tastaturbedienung | nicht in der Zeit |
