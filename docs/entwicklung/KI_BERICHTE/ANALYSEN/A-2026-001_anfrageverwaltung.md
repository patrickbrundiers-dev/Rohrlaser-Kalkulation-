# ANALYSEBERICHT A-2026-001: Anfrageverwaltung modernisieren (Ergänzung Q2)

| Feld | Inhalt |
|---|---|
| Auftragsnummer | A-2026-001 |
| GitHub-Issue | n. v. (Auftrag P-2026-001 im Projektthread) |
| Bereich / Risikostufe | Anfrageverwaltung / mittel (Analyse) |
| Analysiert von / am | Copilot / 03.12.2026 |
| Ergänzung | 2. unabhängige Qualitätsprüfung (Q2) |
| Stand des Codes | Branch `copilot/anfrageverwaltung-analyse` (Analyse ohne Produktivcode-Änderung) |

## 1. Zusammenfassung

Die Anfrageverwaltung hat eine belastbare Basis (Akte, Outlook-Sync, Zuordnung, Nachfassen, Phasenmodell, PostgreSQL-Serverbetrieb). Die Q2-Prüfung korrigiert den ersten Bericht in vier Punkten: Testfehler-Ursachen, Deduplizierung, atomare Übergabe-Idempotenz und belastbare Recherchequellen.

Zentrale Korrektur: Die vier dokumentierten Testfehler wurden in einer vorbereiteten Testumgebung erneut ausgeführt und sind dort grün. Damit ist der zuvor angenommene Parser-/Funktionsfehler als Primärursache widerlegt; es handelte sich um Umgebungs-/Abhängigkeitsprobleme.

## 1.1 Konsolidierung PR #772 -> PR #773

- PR #773 enthält den Commit aus PR #772 (`ac8391a`) plus die Q2-Korrekturen (`e865969`) und ist damit der vollständige Nachfolger.
- In der Endfassung wurden die wesentlichen Erkenntnisse aus #772 beibehalten (Architektur, Bestandsaufnahme, Risiken, Maßnahmenplan) und um belastbare Korrekturen ergänzt.
- Ergebnis: **ein konsolidierter Dokumentationsstand in #773**, kein fachlicher Parallelstand erforderlich.

## 2. Vorgehen und Nachweise

**Codeanalyse (Schwerpunkte):**
- `programm/rohrlaser/outlook_anfragen.py`
- `programm/rohrlaser/anfragen_akten.py`
- `programm/rohrlaser/anfragen_sammeln.py`
- `programm/rohrlaser/mail_zuordnung.py`
- `programm/rohrlaser/mail.py`
- `programm/rohrlaser/anfrage_nachfassen.py`
- `programm/rohrlaser/anfrage_phase.py`
- `programm/rohrlaser/anfragen_db.py`

**Gezielte lokale Läufe (Q2):**
```bash
python3 -m venv .venv-q2
.venv-q2/bin/python -m pip install olefile PySide6 reportlab psycopg
apt-get install postgresql   # liefert /usr/lib/postgresql/16/bin
runuser -u nobody -- env HOME=/tmp QT_QPA_PLATFORM=offscreen .venv-q2/bin/python tests/test_outlook_kein_verlust.py
runuser -u nobody -- env HOME=/tmp QT_QPA_PLATFORM=offscreen .venv-q2/bin/python tests/test_anfragen_sammeln.py
runuser -u nobody -- env HOME=/tmp QT_QPA_PLATFORM=offscreen .venv-q2/bin/python tests/test_kundenerkennung.py
runuser -u nobody -- env HOME=/tmp QT_QPA_PLATFORM=offscreen .venv-q2/bin/python tests/test_nachfassen.py
```

## 3. Vollständige Bestandsaufnahme (komprimiert)

| Bereich | Vorhandene Funktion | Zustand | Potenzial |
|---|---|---|---|
| E-Mail-Eingang | Outlook-Abruf, Lease, Delta-Stand (`outlook_anfragen.py:187`, `:222`, `:634`) | stabil | Backlog-Transparenz |
| Kundenidentifikation | Stufenmodell + Regeln (`mail_zuordnung.py:28-31`, `:175`) | gut | Stufen auf weitere Felder ausweiten |
| Anhänge | Auspacken + Dokumentmetadaten (`anfragen_akten.py:601-624`) | gut | Fehlerdiagnose schärfen |
| Anfrageakte | Event-/Standmodell (`anfragen_akten.py:216`, `:893`) | sehr gut | Übergabe-Events atomar absichern |
| Bearbeiter | Übernahme exklusiv (`anfragen_db.py:305-334`) | gut | Konflikt-UI |
| Status/Phasen | Status + Phasenmodell (`anfrage_phase.py:23-90`) | gut | feinere Zwischenzustände |
| Wiedervorlage | Arbeitstag-basierte Rückfrage (`anfrage_nachfassen.py:32-53`) | gut | SLA/Vertretung zentralisieren |

## 4. Vorhandene Funktionen (relevante Aufrufketten)

1. Outlook-Abruf -> Kopfaufbau -> Antwort/Dublette -> Akte (`outlook_anfragen.py:634-760`)
2. Aktenanlage + Mailherkunft + Anhangauspacken (`anfragen_akten.py:745-770`, `:585-624`)
3. Dokument hinzufügen/zusammenführen mit Protokoll (`anfragen_sammeln.py:172-205`, `:312-394`)
4. Antworten/Threadzuordnung über Header + Conversation (`anfragen_akten.py:1699-1712`)
5. Übernahme (Mehrplatz) atomar per DB-Transaktion + Sperre (`anfragen_db.py:305-334`)

## 5. Testfehleranalyse (Q2, eindeutig klassifiziert)

| Fall | Fundstelle | Beobachtung vor Q2 | Ursache vor Q2 | Q2-Re-Run | Klassifikation final |
|---|---|---|---|---|---|
| T1 | `tests/test_outlook_kein_verlust.py:65` | Betreff-Abweichung | fehlendes `olefile` | grün („Alle Tests bestanden.“) | **Umgebungsfehler behoben, kein Produktfehler** |
| T2 | `tests/test_anfragen_sammeln.py:72` | fehlender Mail-Anhang | fehlendes `olefile` | grün („Alle Tests bestanden.“) | **Umgebungsfehler behoben, kein Produktfehler** |
| T3 | `tests/test_kundenerkennung.py:61` | `mail.aus_bytes(...)=None` | fehlendes `olefile` | grün („Alle Tests bestanden.“) | **Umgebungsfehler behoben, kein Produktfehler** |
| T4 | `tests/test_nachfassen.py:12` | Import-/Startfehler | fehlendes `PySide6`; danach zusätzlich `reportlab`, `psycopg`, PostgreSQL-Binaries, non-root Lauf | grün („OK: Nachfassen“) | **Umgebungsfehler behoben, kein Produktfehler** |

**Wichtige Korrektur:** Keine Parseränderung nur wegen der ursprünglichen Assertions. Nach vollständiger Umgebung sind alle vier Tests grün.

## 6. Deduplizierung: sauber trennen

### 6.1 E-Mail-Deduplizierung (Transportebene)
- Signale: `nachrichten_id`, `internet_id`, `in_reply_to`, `referenzen`, `konversation`
- Fundstellen: `mail.py:214-215`, `:276-277`; `outlook_anfragen.py:312`, `:724-736`; `anfragen_akten.py:1699-1712`

### 6.2 Geschäftsvorgangs-Deduplizierung (Fachebene)
- Bestehende Heuristik: `mail_zuordnung.dublette(...)` nutzt `internet_id` oder (Original-Absender + Betreffkern + Zeitfenster) (`mail_zuordnung.py:317-336`)

### 6.3 Q2-Bewertung
- Identischer Inhalt darf nicht automatisch „identische Anfrage“ bedeuten.
- Mehrere legitime gleichartige Anfragen desselben Kunden müssen möglich bleiben.
- Empfehlung: Transport-Dedupe strikt technisch; Vorgangsabgleich nur als Vorschlag/Prüfhinweis.

## 7. Durchgängiger Arbeitsprozess: Lücken

- Aufgaben- und Wartezustände nicht als einheitliches SLA-Objekt geführt.
- Unsichere Erkennungen sind vorhanden, aber nicht zentral als „Prüfpflicht“ über alle Felder aggregiert.
- Auftrag/Fertigung in Anfrageakte überwiegend phasenbasiert abgeleitet, nicht als expliziter Aufgabenfluss.

## 8. Outlook- und E-Mail-Analyse (Q2-Kernpunkte)

| Prüffrage | Ist-Befund |
|---|---|
| Neue E-Mails erfasst? | Ja (Lease + Delta-Stand, `outlook_anfragen.py:187`, `:222`, `:634`) |
| Dubletten auf Mail-Ebene? | Ja (Schlüssel + Verlauf, `outlook_anfragen.py:726-733`) |
| Antworten/Weiterleitungen? | Ja (`anfragen_akten.py:1699-1712`) |
| Anhänge vollständig? | Mechanismus vorhanden und nach Q2-Re-Run in den betroffenen Tests bestätigt |
| Absturz/Retry | Fehlerliste + Retryfenster (`outlook_anfragen.py:74`, `:820-850`) |

## 9. Datenintegrität und Ausfallsicherheit

| Fehlerfall | Bestehendes Verhalten | Risiko | Q2-Empfehlung |
|---|---|---|---|
| Outlook/Netzfehler | Retry + Fehlerspeicher | mittel | Retry-Zustände in UI sichtbar machen |
| Zwei Bearbeiter übernehmen | atomar gelöst (`anfragen_db.py:305-334`) | niedrig | beibehalten, besser visualisieren |
| Doppelte Übergabe Angebot/Auftrag | nicht durchgehend als atomarer Guard ersichtlich | hoch | transaktionale Idempotenz mit Unique-Key + Request-Key |
| Absturz während Übergabe | teilweise abgesichert, kein einheitlicher Übergabe-Checkpoint | hoch | Übergabejournal + Wiederanlaufregeln definieren |

### 9.1 Konkrete Übergabe-Idempotenzstrategie (Soll)

1. Jeder Übergabeversuch erzeugt einen `request_key` (UUIDv7), der in UI und Ereignis mitgeführt wird.  
2. In **einer** DB-Transaktion:
   - Übergabe-Intent mit `request_key` schreiben (`pending`),
   - Unique-Constraint auf `(akte_nr, uebergabe_art, fachschluessel)` prüfen,
   - Fachobjekt (Angebot/Auftrag) anlegen/verknüpfen,
   - Intent auf `committed` setzen.
3. Bei Restart:
   - `pending` ohne Fachobjekt -> sauber neu starten (idempotent über `request_key`),
   - `pending` mit Fachobjekt -> auf `committed` heilen.
4. Pflichttests: zwei parallele Clients + Crash mitten in der Transaktion.

## 10. UI-Vorschlag (ohne Umsetzung)

- Zentrale Liste: Neu / Meine / Prüfbedürftig / Kalkulation / Warten / Überfällig / Erledigt
- Detailbereich: nächste Pflichtaktion + offene Prüfungen
- Kontextbereich: Aktenverlauf, Mailthread, Dokumente, Rückfragen

## 11. Aufgabenmanagement (Q2 konkretisiert)

Erforderliche fachliche Ergänzungen:
- Zuständigkeit (Owner) und Stellvertretung je Aufgabe
- Fristen mit Arbeitszeit-/Feiertagslogik (Land/Kalender)
- Wartezustände: „wartet auf Kunde“, „wartet intern“, „wartet Lieferant“
- Eskalationsstufen (Info, Warnung, Eskalation)
- Persistenz über Neustart und Mehrbenutzerbetrieb
- Verhalten bei Serverausfall/Wiederanlauf (keine stillen Überschreibungen)

## 12. Performanceanalyse (mit messbaren Zielwerten)

### 12.1 Ziele als Qualitätsgates (nicht als Versprechen)
- Import-Delta: 50 neue Mails, Anhänge gesamt <=100 MB -> `p95 <= 5 s` pro Abrufzyklus
- Backlog-Katalogisierung: 10.000 Eingangsmails -> `<= 15 min`
- UI-Reaktion (Filter/Sortierung/Selektion): `p95 <= 200 ms`, `p99 <= 500 ms`
- Detailansicht große Akte (200+ Dokumente): `p95 <= 1,0 s`

### 12.2 Benchmark-Pflicht
- Vorher-Baseline (mind. 3 Läufe)
- Nach jeder Paketlieferung Vorher/Nachher
- Berichtspflicht: Datensatzgröße, Hardware, Verteilung (p50/p95/p99), Abweichung

### 12.3 Messbedingungen (verbindlich zu protokollieren)

- **Hardware:** CPU-Modell/Kerne, RAM, Datenträgertyp (NVMe/SATA), Windows-Version.
- **Netzwerk:** LAN/WLAN, nominelle Bandbreite, Latenz zum Server (ms).
- **Datenbankstandort:** lokal eingebettetes PostgreSQL vs. zentraler Server (Hostname, Segment).
- **Messgrenzen:** Warm-/Cold-Start getrennt; je Messung mindestens 3 Wiederholungen; Ausreißerkennzeichnung.

### 12.4 100-MB-Anforderung (gesonderte Bewertung)

- Die Grenze „50 neue Mails, Anhänge gesamt <=100 MB“ ist ein **Testprofil**, kein Freifahrtschein.
- Es sind zusätzlich zwei Profile verpflichtend:
  - **A:** viele kleine Anhänge (z. B. 500 Dateien),
  - **B:** wenige große Anhänge (z. B. 5–10 Dateien mit je 10–20 MB).
- Zielwerte gelten erst als erreicht, wenn alle drei Profile (Standard/A/B) dokumentiert bestanden sind.

## 13. Testabdeckung

Stark abgedeckt: `test_outlook_*`, `test_anfragen_*`, `test_kundenerkennung.py`, `test_anfrage_phase.py`, `test_nachfassen.py`, `test_anfragen_db_0212.py`.

Q2-Pflichtergänzungen:
- Übergabe-Idempotenz mit 2+ parallelen Clients
- Crash mitten in Angebot-/Auftragsübergabe
- Dedupe-Trennung: gleicher Mailinhalt, aber neue legitime Anfrage
- Serverausfall/Wiederanlauf bei offenen Aufgaben
- Performance-Benchmarks mit festen Datensätzen

## 14. Externe Recherche und Marktvergleich (Q2, verifiziert)

Vorige drei Quellen ersetzt durch belastbare Primärquellen:

1. RFC 5322 (Message-ID, In-Reply-To, References)  
   https://www.rfc-editor.org/rfc/rfc5322.html

2. Microsoft Learn (Exchange/EWS, InternetMessageId, Conversations)  
   https://learn.microsoft.com/en-us/exchange/client-developer/web-service-reference/internetmessageid  
   https://learn.microsoft.com/en-us/exchange/client-developer/exchange-web-services/how-to-work-with-conversations-by-using-ews-in-exchange

3. PostgreSQL Doku (Unique Constraints, Explicit/Advisory Locking)  
   https://www.postgresql.org/docs/current/ddl-constraints.html  
   https://www.postgresql.org/docs/16/explicit-locking.html

4. Dynamics 365 Sales Prozesskette (Quote -> Order -> Invoice)  
   https://learn.microsoft.com/en-us/dynamics365/sales/sales-transactions

**Übertragbarkeit auf lokale Windows-Desktop-Anwendung:**
- Threading/Zuordnung ohne Cloud-Abhängigkeit über Mailheader lokal auswertbar.
- Idempotenz/Parallelität über lokale PostgreSQL-Transaktionen umsetzbar.
- Prozessmodell (Quote->Order) als interne Status-/Aufgabenkette adaptierbar, ohne externe Dienste.

## 15. Priorisierte Maßnahmen (P0-P3)

### P0
- Testumgebung vollständig herstellen (`olefile`, `PySide6`) und 4 Fehlerfälle neu klassifizieren.
- Atomare Übergabe-Idempotenz (Angebot/Auftrag), parallel- und absturzsicher.
- Dedupe-Trennung Transport vs. Geschäftsvorgang technisch erzwingen.

### P1
- Aufgaben-/SLA-Modell inkl. Vertretung, Fristen, Feiertage/Arbeitszeiten, Wartezustände.
- Performance-Gates + reproduzierbare Benchmarks.
- UI-Transparenz für Backlog/Retry/Prüfpflichten.

### P2
- Erweiterte Confidence-Anzeigen und Feldabdeckung.
- Zentralere Übersicht und weniger Medienbrüche.

### P3
- Komfortauswertungen (Teamlast/Trend/KPIs).

## 16. Architekturregeln (verbindlich)

- Keine Cloud-/KI-API-Aufrufe aus dem Programm.
- Keine Kommunikation von Programm oder Server ins öffentliche Internet.
- PostgreSQL bleibt zentrale Datenbank.
- STEP und Kalkulation bleiben lokal auf Arbeitsplatz-PCs.
- Server nur Datenhaltung/Synchronisation, keine Rechenaufträge.

## 17. Konkrete Umsetzungsempfehlung (Pakete)

1. **Paket A (P0): Revalidierung Testbasis**  
   Umgebung fixen, vier Fälle erneut laufen, Befunde trennen in Produktfehler/Testfehler/Umgebung.
2. **Paket B (P0): Dedupe-Architektur trennen**  
   Transport-Dedupe strikt, Vorgangs-Dedupe als Vorschlag.
3. **Paket C (P0): Übergabe-Idempotenz atomar**  
   Unique-Key + Transaktion + Request-Key + Wiederanlaufjournal.
4. **Paket D (P1): Aufgaben/SLA Mehrbenutzer**  
   Persistente Aufgaben inkl. Vertretung/Fristen/Wartezustand.
5. **Paket E (P1): Performance-Transparenz**  
   Metriken + Benchmark-Gates + Regression.

## 18. Klare Abschlussliste (angefordert)

### Was ist nachgewiesen?
- Die 4 dokumentierten Testfehler waren umgebungsbedingt; nach Ergänzung der Abhängigkeiten sind alle 4 Tests grün.
- Mail-Threading-Signale sind im Code vorhanden und nutzbar.
- Übernahmekonflikte (wer übernimmt eine Akte) sind bereits atomar abgesichert.

### Was ist noch Vermutung?
- Wie häufig Fallback-Kollisionen in Praxisdaten auftreten.

### Was muss Claude zuerst umsetzen?
1. Umgebung vollständig reproduzierbar herstellen und T1-T4 neu klassifizieren.
2. Dedupe-Trennung Transport/Vorgang implementieren.
3. Atomare Übergabe-Idempotenz für Angebot/Auftrag inkl. Crashszenarien.
4. Aufgaben-/SLA-Modell mit Persistenz und Mehrbenutzerfähigkeit.
5. Performance-Baseline + Nachher-Benchmarks mit festen Gates.

### Welche Punkte benötigen Patricks gesonderte Freigabe?
- Jede Datenbankschema-Änderung für Übergabe-/Aufgabenpersistenz.
- Änderungen an Serverabläufen über reine Synchronisation hinaus.
- Größere UI-Architekturumbauten (neue Hauptarbeitsansicht).

## 19. GitHub- und Workflow-Befund

- Workflow-Run mit `action_required`: `Paket` / Run `47039983621` auf Branch `copilot/anfrageverwaltung-analyse-q2`.
- Befund: Run ist sofort abgeschlossen, `jobs: []`, keine Logs.
- Ursache: PR ist Draft; Workflow hat Job-Guards `if: github.event_name != 'pull_request' || !github.event.pull_request.draft` (`.github/workflows/paket.yml:58`, `:98`, `:108`).  
  Damit werden für Draft-PRs die Prüfjobs bewusst nicht gestartet.
- PR #773 ist als Nachfolger von #772 verwendbar (enthält dessen Commit + Q2-Commit) und konfliktfrei gegenüber `main` weiterbearbeitbar; es wurde nichts gemergt/geschlossen.
