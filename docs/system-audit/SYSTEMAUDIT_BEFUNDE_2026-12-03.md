# Systemaudit A-2026-008 – Befundregister (03.12.2026)

Geprüfter Stand: `main` = `fa534ba` (0.9.627, Schema 109). Gesamtbericht: [SYSTEMAUDIT_2026-12-03.md](SYSTEMAUDIT_2026-12-03.md).

Status: BESTÄTIGT, WAHRSCHEINLICH, RISIKO/LÜCKE, NICHT GEPRÜFT, BEHOBEN. Belegstufe: A reproduziert, B Codepfad
eindeutig, C strukturelles Risiko, D Hinweis. Kein P0 stützt sich auf C/D; es gibt keinen bestätigten P0.

## Übersicht

| ID | P | Status | Beleg | Komponente | Titel |
|---|---|---|---|---|---|
| SYS-001 | P1 | BESTÄTIGT | A | Server/DB-Rechte | Bearbeiter-Login ändert Versionssperre, löscht Protokolle, Positionen und Nummernregister |
| SYS-002 | P1 | BESTÄTIGT | A | Netzschutz | Hostname wird nach der Prüfung erneut aufgelöst (DNS-Rebinding) |
| SYS-003 | P2 | BESTÄTIGT | A | Netzschutz | UNC mit WebDAV-Zusatz (`@SSL`, `@Port`) passiert `pfad_pruefen` |
| SYS-004 | P2 | RISIKO/LÜCKE | B | Desktop-Pfade | Arbeitsplatz-Pfade (Update-Ordner, gemeinsamer Ordner, ERP-Ablage …) ohne Netzprüfung |
| SYS-005 | P2 | BESTÄTIGT | A | Netzschutz/libpq | `ziel_pruefen` lässt nicht auflösbare Namen durch |
| SYS-006 | P3 | BESTÄTIGT | A | Netzschutz | `sendmsg` ungeprüft; 6to4/Teredo gelten als intern |
| SYS-007 | P2 | BESTÄTIGT | B | Prozesse | STEP-Import.exe und Entwicklerstart ohne Netzschutz |
| SYS-008 | P2 | BESTÄTIGT | A | Doku | Update-/Release-Doku beschreibt noch Online-Update (SYS-PRE-001) |
| SYS-009 | P1 | BESTÄTIGT | A | Repository | Repository öffentlich |
| SYS-010 | P2 | BESTÄTIGT | A | CI/Ruleset | main nach Merge ungeprüft, Check nicht strict, 0 Reviews |
| SYS-011 | P2 | BESTÄTIGT | A | CI | Wöchentlicher Lauf „abdeckung“ seit zwei Wochen rot |
| SYS-012 | P2 | BESTÄTIGT | B | CI/Release | Auslastung-Release ohne Environment `produktiv` |
| SYS-013 | P2 | WAHRSCHEINLICH | B | Notbetrieb | Rückübertragung „als neues Angebot“ nicht idempotent |
| SYS-014 | P3 | RISIKO/LÜCKE | B | Notbetrieb | Schreibfenster zwischen Abdruckprüfung und Schreiben |
| SYS-015 | P3 | RISIKO/LÜCKE | B | Notbetrieb | Offline-Anmeldung ohne Schutz gegen zurückgestellte Uhr |
| SYS-016 | P2 | RISIKO/LÜCKE | B | Sicherung | Rollen-Prüfwerte und Geschäftsdaten auf Zweitziel ohne Schutz |
| SYS-017 | P3 | BESTÄTIGT | B | Sicherung | Zurückholen legt Rollen an, bevor die Sicherung geprüft ist |
| SYS-018 | P3 | RISIKO/LÜCKE | B | Update | Neue Dateien ohne fsync vor dem Löschen des Journals |
| SYS-019 | P2 | BESTÄTIGT | B | Auslastung/DB | Auslastung mit SQLite als Hauptspeicher (auch im Netzordner); SQLite-Liste veraltet |
| SYS-020 | P3 | RISIKO/LÜCKE | B | STEP-Prozess | Kein Zeitabbruch der Messung ohne Benutzer |
| SYS-021 | P1 | RISIKO/LÜCKE | C | QS/Windows | Kein Nachweis unter Windows: Server-Befehle, Installer, Dienst, Lasttest 10–25 |
| SYS-022 | P2 | RISIKO/LÜCKE | C | Kalkulation | Kein Gleichheitsnachweis UI ↔ DB ↔ PDF ↔ Export ↔ Nachkalkulation |
| SYS-023 | P3 | BESTÄTIGT | A | CI | Ersatzkennwort des Signatur-PFX steht im öffentlichen Workflow |
| SYS-024 | P3 | NICHT GEPRÜFT | – | Server | Tatsächliche Verbindungen je Platz gegen `MAX_VERBINDUNGEN = 150` |

---

## SYS-001 – Bearbeiter-Login umgeht Versionssperre, Protokolle und Nummernregister

- **Status/P:** BESTÄTIGT (A), P1.
- **Komponente/Fundstelle:** `programm/rohrlaser/server_betrieb.py` Kopfkommentar Z. 11–25 (Mitarbeiter arbeiten als
  `rohrlaser_app`, Eigentümer aller Tabellen); `server_rechte.py:205-206` (Trigger nur auf
  `zugang_rechte.TABELLEN` mit Recht = 57 Stammdatentabellen, plus `angebote` DELETE/TRUNCATE).
- **Ursache:** Die Versionssperre („nur Arbeitsplätze mit genau dieser Version dürfen schreiben“) entscheidet das
  Programm selbst beim Verbindungsaufbau (`SET ROLE rohrlaser_app` oder `rohrlaser_lesen`). Der Login jedes
  Bearbeiters ist Mitglied von `rohrlaser_app` und darf diese Rolle jederzeit selbst setzen. Für alle Tabellen
  außerhalb der Stammdaten gibt es keine serverseitige Prüfung.
- **Beleg:** `docs/system-audit/proben_2026-12-03/probe_serverrechte.py` (eigener Server, PG 16, alles in
  zurückgerollten Transaktionen). Login AB (Bearbeiten, ohne Einzelrechte), `SET ROLE rohrlaser_app`:
  `UPDATE server_info SET wert='9.9.9' WHERE schluessel='programm'` **ausgeführt**; `DELETE FROM server_protokoll`
  **ausgeführt**; `DELETE FROM positionen` **ausgeführt**; `DELETE FROM server_nummern` **ausgeführt**;
  `UPDATE angebote …` **ausgeführt**; `DELETE FROM zg_protokoll` **ausgeführt**. Abgelehnt: `TRUNCATE positionen`
  (Fremdschlüssel), Stammdaten löschen (Trigger). Login WL (Lesen): alles abgelehnt.
- **Soll/Ist:** Soll: „Rechte werden serverseitig erzwungen; Nummern bleiben eindeutig“ (SYS-PRE-006). Ist: Ein
  Bearbeiter kann mit psql (oder einer veränderten Programmdatei) die Pflichtversion des Servers umstellen, das
  Nummernregister leeren (danach doppelte Angebotsnummern möglich), Spuren im Server-/Zugangsprotokoll löschen und
  Angebotsinhalte massenhaft löschen.
- **Auswirkung:** Datenverlust und fehlende Nachvollziehbarkeit; widerspricht dem Ziel des Audits 29.11. („weder eine
  veränderte Programmdatei noch eine eigene Verbindung hilft“).
- **Eintritt:** nur mit gültigem Mitarbeiter-Login und absichtlichem Handeln am Programm vorbei; im Normalbetrieb
  nicht.
- **Korrektur (ohne Großumbau):** (1) `server_info`, `server_nummern` für `rl_…`-Logins nur über
  SECURITY-DEFINER-Funktionen (Nummer vergeben, Version heben nur Verwalter); (2) `server_protokoll`, `zg_protokoll`,
  `angebot_aenderungen`/`aenderungsverlauf` nur anfügen (Trigger lehnt UPDATE/DELETE von `rl_…` ab); (3) Löschen von
  Positionen/Staffeln nur zusammen mit dem Angebot oder mit Recht; (4) Versionssperre serverseitig: Trigger prüft
  `application_name`/Sitzungsvariable gegen `server_info.programm` ist nicht fälschungssicher – daher eher
  Trigger, der Schreiben ablehnt, solange der Login nicht in einer Sitzungstabelle mit passender Version steht, die
  nur eine Serverfunktion füllt. Konzept vor Umsetzung.
- **Regressionstest:** Probe als Test in `test_server_audit_2911` übernehmen: alle sechs Befehle müssen mit 42501
  scheitern; normaler Programmablauf (Angebot anlegen, Nummer vergeben, Position löschen im Programm) bleibt grün.
- **Abhängigkeiten/Risiko:** Hochrisikobereich Server/DB-Schema → Plan + Freigabe. Risiko: Programmabläufe, die heute
  direkt in diese Tabellen schreiben, müssen auf Funktionen umgestellt werden.

## SYS-002 – Netzschutz: zweite DNS-Auflösung nach der Prüfung

- **Status/P:** BESTÄTIGT (A), P1.
- **Fundstelle:** `programm/rohrlaser/netzschutz.py:181-188` (`_connect`, `_connect_ex`), `_ips` Z. 140-147.
- **Ursache:** `pruefen()` löst den Namen mit `getaddrinfo` auf und prüft die Adressen; danach wird die echte
  `socket.connect` mit dem **Namen** aufgerufen, die ihn im Betriebssystem erneut auflöst.
- **Beleg:** `probe_netzschutz.py` P1: erste Auflösung liefert `10.1.2.3`, die echte connect-Funktion bekam
  `('rebind.beispiel.test', 443)`.
- **Soll/Ist:** Verbindung nur zur geprüften Adresse; tatsächlich zur Adresse der zweiten Antwort.
- **Auswirkung:** Wer die DNS-Antwort für einen vom Programm benutzten Namen steuert (z. B. Name eines lokalen
  KI-Servers `*.local`, Rechnername), kann nach bestandener Prüfung eine öffentliche Adresse liefern.
- **Eintritt:** selten, setzt manipulierte oder fehlerhafte Namensauflösung voraus.
- **Korrektur:** in `_connect`/`_connect_ex` einmal auflösen, prüfen und mit dem geprüften `(ip, port)`-Tupel
  verbinden (bei TLS bleibt `server_hostname` der Name, Zertifikatsprüfung unverändert).
- **Regressionstest:** Probe P1 als Test: Spion an der echten connect-Funktion muss eine IP erhalten.
- **Risiko:** gering; Hochrisiko-Netzschutz → Freigabe nötig.

## SYS-003 – UNC mit WebDAV-Zusatz passiert die Pfadprüfung

- **Status/P:** BESTÄTIGT (A, Python); Windows-Verbindung NICHT GEPRÜFT. P2.
- **Fundstelle:** `netzschutz.py:118-131` (`pfad_pruefen`: nicht auflösbarer Name → `return`), `unc_rechner`.
- **Beleg:** Probe P3: `\\8.8.8.8@SSL\freigabe`, `\\8.8.8.8@SSL@443\freigabe`, `\\8.8.8.8@80\freigabe` werden
  durchgelassen; `\\8.8.8.8\freigabe` wird gesperrt.
- **Auswirkung:** Windows baut für solche Pfade über den WebClient-Dienst HTTP(S) auf. Betroffen: Ablage, zweites
  Sicherungsziel, NAS im Assistenten (nur Verwalter).
- **Korrektur:** `@…`-Zusätze und Port im Rechnernamen ablehnen bzw. abtrennen und den Rest prüfen; nicht
  auflösbare Namen beim Eintragen ablehnen statt durchlassen.
- **Test:** Probe P3 als Test (alle drei Formen gesperrt).

## SYS-004 – Arbeitsplatz-Pfade ohne Netzprüfung

- **Status/P:** RISIKO/LÜCKE (B), P2.
- **Fundstelle:** `pfad_pruefen`/`pfad_intern` werden nur in `server_betrieb`, `server_sicherung`,
  `server_assistent` aufgerufen (grep). Nicht geprüft: Update-Ordner (`update_quellen.py:45,135`), gemeinsamer Ordner
  (`teilen.ordner`, Einstellung `teilen_ordner`), ERP-Ablage (`ppease_*`), Anfrage-/Mail-Ordner, KI-Modelle per
  Netzwerkordner.
- **Auswirkung:** Ein eingetragener UNC-Pfad auf einen Rechner im Internet führt zu SMB-/WebDAV-Verkehr nach außen
  (nicht über Python-Sockets, also am Netzschutz vorbei).
- **Korrektur:** zentrale Hilfsfunktion „Ordner eintragen“ mit `pfad_pruefen` für alle Pfad-Einstellungen; gespeicherte
  Pfade beim Benutzen mit `pfad_intern` prüfen.
- **Test:** je Einstellung ein öffentlicher UNC-Pfad wird abgewiesen.

## SYS-005 – `ziel_pruefen` lässt nicht auflösbare Namen für libpq durch

- **Status/P:** BESTÄTIGT (A), P2.
- **Fundstelle:** `netzschutz.py:92-105` (`except socket.gaierror: continue`); Aufrufer `db_verbindung.py:496`,
  `server_betrieb.py:675`.
- **Beleg:** Probe P2.
- **Auswirkung:** libpq löst selbst auf (anderer Resolver, Split-Horizon, Zeitpunkt). Dazu kommt dieselbe
  Doppelauflösung wie SYS-002.
- **Korrektur:** in `db_verbindung` auflösen, prüfen und libpq `hostaddr=<geprüfte IP>` mitgeben (`host` bleibt für
  `verify-full`); nicht auflösbar → Fehlermeldung statt Durchlass.
- **Test:** Name ohne Auflösung wird abgewiesen; mit Auflösung kommt `hostaddr` bei libpq an.

## SYS-006 – `sendmsg` ungeprüft; 6to4/Teredo als intern

- **Status/P:** BESTÄTIGT (A), P3.
- **Fundstelle:** `netzschutz.aktivieren` ersetzt nur `connect`, `connect_ex`, `sendto`; `intern()` nutzt
  `is_private`, das in Python 3.13 `2002::/16` und `2001::/32` einschließt (Probe P4: `2002:808:808::1` = intern).
- **Auswirkung:** gering (kein Programmcode nutzt `sendmsg`; 6to4/Teredo selten aktiv).
- **Korrektur:** `sendmsg` mitprüfen; `2002::/16` und `2001::/32` ausdrücklich als nicht intern.

## SYS-007 – Prozesse ohne Netzschutz

- **Status/P:** BESTÄTIGT (B), P2.
- **Fundstelle:** `programm/step_messung/step_start.py` (STEP-Import.exe: Messung, `--export`, `--vorschau`) ruft
  `netzschutz.aktivieren()` nicht auf; `programm/rohrlaser/__main__.py` (Entwicklerstart) ebenfalls nicht.
- **Auswirkung:** Die Regel „Netzschutz in jedem Programmprozess“ ist für den Messprozess nicht erfüllt. Ein
  Netzzugriff dort wurde nicht gefunden; der Schutz fehlt nur vorsorglich.
- **Korrektur:** `netzschutz.aktivieren()` als erste Zeile in `step_start.py` (Modul ohne Qt/DB, unkritisch);
  Prozessmatrix als Test (jede `.spec`-Startdatei importiert und aktiviert den Netzschutz).

## SYS-008 – Doku beschreibt noch Online-Update (SYS-PRE-001)

- **Status/P:** BESTÄTIGT (A), P2 (nur Doku; kein Produktivpfad).
- **Treffer und Einordnung:**
  - `docs/entwicklung/README.md:63-91`: Testkanal per `RL_UPDATE_QUELLE=https://github.com/…/update-test/Update.json`,
    Job `produktiv` „Online-Update“ – **veraltete Doku** (Programm lehnt https ab).
  - `docs/WINDOWS_BETRIEB.md:47`: `update.systemproxy` „nur Online-Update“ – **Option existiert nicht mehr**.
  - `AGENTS.md:167-169`, `docs/entscheidungen/README.md` E-04/E-11, `FREIGABEVERFAHREN.md:53`: „Online-Update
    `update-dateien`“ – **Veröffentlichungspfad** (Build legt Dateien im Repo `Rohrlaser-Updates` ab) mit
    irreführendem Wort.
  - `README.md:33,109`: „Online-Update funktioniert …“ – **veraltet**.
  - `programm/rohrlaser/__main__.py:14` („Adresse oder Pfad“), `lizenz.py:999` („Datum des Update-Servers“) –
    **veraltete Kommentare**.
  - `.github/workflows/paket.yml` Z. 194 „dieses ist privat“ – **falsch** (SYS-009).
  - `anleitung/erzeuge_anleitung.py:17306` – **aktuell** (Variable nur Ordner).
  - Code: `update.quelle_pruefen`, `update_quellen.py:45,135`, `update_fenster.py:124,261`,
    `rl_auslastung/aktualisierung.py:38` lehnen Adressen ab – **kein aktiver Internetpfad**.
- **Korrektur:** Doku-Paket H; Begriffe „Update-Datei bereitstellen“ statt „Online-Update“.
- **Abnahme:** grep nach `RL_UPDATE_QUELLE=http`, `Online-Update`, `systemproxy` in Doku ohne aktiven Treffer.

## SYS-009 – Repository öffentlich

- **Status/P:** BESTÄTIGT (A: `gh api repos/… → visibility: public`), P1 (Entscheidung, kein Codefehler).
- **Auswirkung:** Quellcode, Kalkulationslogik, Sicherheitsmechanismen, Tests, Dokus und Projektabläufe
  sind öffentlich. Die eigene Doku geht von „privat“ aus (`paket.yml`).
- **Empfehlung:** Repository privat stellen (Patrick, offener Punkt seit November). Update-Bereitstellung bleibt im
  eigenen Repository `Rohrlaser-Updates`. Ob Tests oder Dokus echte Kundendaten enthalten, wurde in diesem Audit nicht geprüft.

## SYS-010 – main nach dem Merge ungeprüft, Ruleset schwach

- **Status/P:** BESTÄTIGT (A), P2.
- **Beleg:** Check-Runs für `fa534ba` = leer; `paket.yml:13` „Ein Push auf main startet nichts mehr“; Ruleset
  `strict_required_status_checks_policy: false`, `required_approving_review_count: 0`.
- **Auswirkung:** Bei parallelen Merges (heute 17 offene PRs) ist der kombinierte Stand nie getestet; Patricks
  Freigabe je PR ist nur Absprache.
- **Korrektur:** entweder „strict“ (PR muss aktuell zu main sein) oder ein kurzer Lauf `tests` bei Push auf main;
  optional 1 Pflicht-Review durch Patrick (verträgt sich mit „Merge nur nach Freigabe“).

## SYS-011 – Wöchentlicher Coverage-Lauf rot

- **Status/P:** BESTÄTIGT (A), P2.
- **Beleg:** Lauf 46432640217 (30.11.) und 45179135300 (23.11.), Job `abdeckung`: rot `test_rl_auslastung`,
  `test_angebot_leistung` (`AssertionError: [1.20, 1.19, 1.36]`), `test_performance_1011` (`1.70`); 6 instabile.
- **Ursache:** Zeitgrenzen-Tests messen unter `coverage` langsamer; `test_rl_auslastung` Ursache offen.
- **Korrektur:** Zeitgrenzen unter `COVERAGE_RUN` überspringen oder Faktor; `test_rl_auslastung` unter coverage
  untersuchen; roter Wochenlauf muss eine Meldung erzeugen (Issue).

## SYS-012 – Auslastung-Release ohne Freigabe-Environment

- **Status/P:** BESTÄTIGT (B), P2.
- **Fundstelle:** `.github/workflows/auslastung.yml:17-18` (`contents: write` für alle Jobs), Upload nach
  `Rohrlaser-Updates` Z. 186 ff. nur mit `if: github.ref == 'refs/heads/main'`, kein `environment: produktiv`.
- **Auswirkung:** Abweichung von E-04 (Freigabe durch Patrick vor Veröffentlichung).
- **Korrektur:** Veröffentlichungsschritte in eigenen Job mit `environment: produktiv` verschieben.

## SYS-013 – Notbetrieb: Wiederholung erzeugt Duplikat

- **Status/P:** WAHRSCHEINLICH (B), P2.
- **Fundstelle:** `notbetrieb.py:631-663`. Pfade `wahl == "neu"`, „Nummer am Server schon vergeben“ (Z. 631) und
  „Konflikt, am Server gelöscht“: Das Angebot wird mit `uid=None` und neuer Nummer eingesetzt (Z. 632-641, Commit),
  der Merker `z["uebertragen"][uid]` wird erst Z. 663 geschrieben.
- **Ablauf:** Abbruch (Netz, Prozessende) zwischen Commit und `_zustand_schreiben` → beim Wiederholen findet der
  Server kein Angebot mit dieser `uid` → es entsteht ein zweites neues Angebot.
- **Auswirkung:** doppelte Angebote am Server (kein Verlust).
- **Korrektur:** vor dem Einsetzen eine Herkunftskennung (Notbetriebs-uid) am neuen Angebot speichern und bei
  Wiederholung danach suchen; oder Merker vor dem Commit „in Arbeit“ setzen.
- **Test:** Abbruch nach `angebot_einsetzen` simulieren, Wiederholung darf kein zweites Angebot anlegen.

## SYS-014 – Notbetrieb: Schreibfenster

- **Status/P:** RISIKO/LÜCKE (B), P3. `notbetrieb.py` liest `server_abdruck` (Konfliktentscheidung) und schreibt
  danach in einer eigenen Transaktion, ohne den Stand in dieser Transaktion erneut zu prüfen oder zu sperren. Ändert
  ein Kollege das Angebot genau dazwischen, wird seine Fassung ersetzt (sie liegt aber als `server_vorher`-Datei ab).
- **Korrektur:** in der Schreibtransaktion `SELECT … FOR UPDATE` und Abdruck erneut vergleichen.

## SYS-015 – Offline-Anmeldung ohne Uhrprüfung

- **Status/P:** RISIKO/LÜCKE (B), P3. `notbetrieb.anmeldung_pruefen` (Z. 213-251) prüft nur „Uhr vor letzter
  Anmeldung“ (Z. 231). Eine zurückgestellte Uhr verlängert die 14 Tage beliebig; die Lizenz hat dafür
  `lizenz.uhr_zurueck` mit spätestem gesehenem Datum. Fehlversuchszähler liegt in einer Datei, die derselbe
  Windows-Benutzer entschlüsseln kann (DPAPI Benutzer).
- **Korrektur:** spätestes gesehenes Datum der Lizenz mitbenutzen.

## SYS-016 – Sicherungsinhalte auf dem Zweitziel ungeschützt

- **Status/P:** RISIKO/LÜCKE (B), P2. `server_sicherung._schuetzen` (Z. 74-79) wirkt nur außerhalb Windows;
  `zweitkopie` (Z. 262 ff.) kopiert `.pgdump` (alle Geschäftsdaten) und `.rollen.sql` (SCRAM-Prüfwerte aller Logins)
  ohne Verschlüsselung auf das NAS; Unabhängigkeit des Zweitziels (anderer Datenträger/Rechner, Schreibschutz) wird
  nicht geprüft. Positiv: private Schlüssel nur verschlüsselt (Z. 143-166).
- **Korrektur:** Rollen-Datei mit dem Sicherungskennwort verschlüsseln (wie die Schlüssel); Hinweis/Prüfung „Zweitziel
  liegt auf demselben Laufwerk“.

## SYS-017 – Zurückholen ändert Rollen vor der Prüfung

- **Status/P:** BESTÄTIGT (B), P3. `server_sicherung.zurueckholen` Z. 578 `rollen_ergaenzen` läuft vor dem Einspielen
  und dem Vergleich der Prüfwerte. Nur fehlende Rollen werden angelegt, bestehende nicht geändert; trotzdem verändert
  ein später abgelehntes Zurückholen den Server.
- **Korrektur:** Rollen erst nach erfolgreicher Probe anlegen.

## SYS-018 – Update: fsync und Fehlerarten

- **Status/P:** RISIKO/LÜCKE (B), P3. `update.einspielen` kopiert mit `shutil.copyfile` (kein fsync) und löscht danach
  das Journal (Z. 1047); nur `OSError` löst den sofortigen Rückweg aus (Z. 1023). Stromausfall kurz nach dem Update
  kann halbe Dateien ohne Journal hinterlassen; `echtheit.py` erkennt das beim Start (Lesemodus), stellt aber nicht
  automatisch zurück.
- **Korrektur:** fsync je Datei vor dem Löschen des Journals; `except BaseException` für den Rückweg.

## SYS-019 – Auslastung mit SQLite als Hauptspeicher; SQLite-Liste veraltet

- **Status/P:** BESTÄTIGT (B), P2.
- **Fundstelle:** `programm/rl_auslastung/speicher.py:1-13` (SQLite Standard, mehrere Plätze teilen die Datei im
  Netzordner). `docs/datenbank/sqlite-verwendung.md` (Stand 19.11.) nennt nicht: `server_uebernahme`,
  `server_uebertragen`, `notbetrieb`/`pg_abbild`, Auslastung.
- **Auswirkung:** Widerspruch zu AGENTS.md/Auftrag Regel 4; SQLite über SMB mit mehreren Schreibern ist anfällig für
  Sperr- und Beschädigungsprobleme.
- **Korrektur:** Entscheidung Patrick (Frage 3); Doku nachziehen.

## SYS-020 – STEP-Messung ohne Zeitabbruch

- **Status/P:** RISIKO/LÜCKE (B), P3. `angebot_fenster._messen` wartet ohne Zeitgrenze (Abbruch nur durch Benutzer);
  `step_export` hat eine Grenze. Hintergrundmessungen (Anfrage-Vormessung) wurden nicht geprüft.
- **Korrektur:** großzügige Zeitgrenze je Datei mit klarer Meldung „nicht messbar (Zeitlimit)“.

## SYS-021 – Kein Windows-/Last-Nachweis

- **Status/P:** RISIKO/LÜCKE (C), P1 (fehlender Nachweis für Betriebsfreigabe, kein Fehler).
- **Inhalt:** Maßnahme 5 aus dem Audit 29.11. (Server-Befehle am Windows-Build in der CI) ist offen (kein `--server`
  in `paket.yml`); Lasttest 10/15/25 Plätze, Installer/Deinstallation, Dienst-Neustart, Firewall-Log nie gemessen.
- **Korrektur:** Paket G.

## SYS-022 – Ausgabekanäle nicht abgeglichen

- **Status/P:** RISIKO/LÜCKE (C), P2. Kein Test vergleicht für dieselbe Position Rechenkern, gespeicherte Werte,
  Angebots-PDF, ERP-Export, Auftrag und Nachkalkulation (SYS-PRE-008). Früherer Fund „12 ct PDF ↔ Angebot“ (29.11.)
  zeigt, dass solche Abweichungen vorkommen.
- **Korrektur:** ein Rechenbeleg-Test je Positionsart (Paket C).

## SYS-023 – Ersatzkennwort des Signatur-PFX im öffentlichen Workflow

- **Status/P:** BESTÄTIGT (A), P3. `paket.yml:204`, `auslastung.yml:29`:
  `secrets.SIGNATUR_PFX_PASSWORT || 'rohrlaser-signatur'`. Das Zertifikat selbst liegt als Secret; ohne das Secret
  nützt das Kennwort nichts (Audit B11). Durch SYS-009 ist es öffentlich.
- **Korrektur:** Ersatzwert entfernen, Secret Pflicht.

## SYS-024 – Verbindungen je Platz nicht gemessen

- **Status/P:** NICHT GEPRÜFT, P3. `MAX_VERBINDUNGEN = 150` (`server_betrieb.py:56`) beruht auf der Annahme 3 je
  Platz; `test_server_last` (grün) prüft nur Probe-Plätze. Echte Zahl (Hauptfenster, Hintergrund-Threads, Spiegel,
  Optimierer-Prozesse) unbekannt.
- **Korrektur:** im Lasttest `pg_stat_activity` je Platz protokollieren.

---

## Liste der überprüften und nicht bestätigten Vermutungen

- ZIP-Slip, absolute Pfade, Laufwerke, ADS, reservierte Namen in `.rlupdate`: abgefangen (`update.sicherer_pfad`,
  `update_verteilen._ERLAUBT`), Tests grün.
- Groß-/Kleinschreibung-Dubletten in der Dateiliste: abgefangen (`casefold`). NFC/NFD: unter NTFS verschiedene
  Dateien, kein Befund.
- Signatur ohne Schlüssel: Schlüssel `U1` ist eingetragen, unsignierte Listen werden abgelehnt.
- Browser-/Web-Links: nur `mailto:` und lokale Dateien.
- Live-Fracht/OCI: `fracht_api.abfragen` sendet nichts (Kommentar und Code).
- Lokale KI: nur Loopback/private Adressen/`.local` (`anfrage_ki_lokal.erlaubt`), Rest SYS-002.
