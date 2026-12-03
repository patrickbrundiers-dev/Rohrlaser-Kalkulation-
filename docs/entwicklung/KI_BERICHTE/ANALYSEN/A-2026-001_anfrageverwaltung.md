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

Zentrale Korrektur: Die vier dokumentierten Testfehler sind in dieser Laufumgebung **nicht als Produktfehler nachgewiesen**, sondern als Umgebungs-/Abhängigkeitsproblem klassifiziert (`olefile`, `PySide6` fehlen). Parseränderungen nur wegen der bisherigen Assertions sind fachlich nicht gerechtfertigt.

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
QT_QPA_PLATFORM=offscreen python tests/test_outlook_kein_verlust.py
QT_QPA_PLATFORM=offscreen python tests/test_anfragen_sammeln.py
QT_QPA_PLATFORM=offscreen python tests/test_kundenerkennung.py
QT_QPA_PLATFORM=offscreen python tests/test_nachfassen.py
python - <<'PY'
import importlib
for m in ("olefile", "PySide6"):
    try:
        importlib.import_module(m); print(m, "OK")
    except Exception as e:
        print(m, "FAIL", type(e).__name__)
PY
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

| Fall | Fundstelle | Beobachtung | Ursache | Klassifikation | Ergebnis |
|---|---|---|---|---|---|
| T1 | `tests/test_outlook_kein_verlust.py:65` | statt „Anfrage Halter“ kommt „Anfrage aus Outlook“ | `.msg` wird nicht gelesen, weil `olefile` fehlt (`mail.py:130`), Fallback-Betreff aus `kopf_aus_mail` (`outlook_anfragen.py:526-529`) | fehlende Abhängigkeit / Umgebung | **kein Programmfehler nachgewiesen** |
| T2 | `tests/test_anfragen_sammeln.py:72` | erwarteter XLSX-Anhang fehlt | ohne lesbare Mail entfällt `anhaenge_auspacken` (`anfragen_akten.py:611-614`) | fehlende Abhängigkeit / Umgebung | **kein Programmfehler nachgewiesen** |
| T3 | `tests/test_kundenerkennung.py:61` | `mail.aus_bytes(..., ".msg") == None` | Parserpfad bricht wegen fehlendem `olefile` ab, `aus_bytes` liefert `None` (`mail.py:108-118`, `:130`) | fehlende Abhängigkeit / Umgebung | **kein Programmfehler nachgewiesen** |
| T4 | `tests/test_nachfassen.py:12` | `ModuleNotFoundError: PySide6` | GUI-Abhängigkeit fehlt | fehlende Abhängigkeit / Umgebung | **kein Programmfehler nachgewiesen** |

**Wichtige Korrektur:** Keine Parseränderung nur aufgrund dieser vier Fehlschläge empfehlen. Zuerst Umgebung vervollständigen, dann Re-Validierung.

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
| Anhänge vollständig? | Mechanismus vorhanden, Q2-Testurteil wegen fehlendem `olefile` offen |
| Absturz/Retry | Fehlerliste + Retryfenster (`outlook_anfragen.py:74`, `:820-850`) |

## 9. Datenintegrität und Ausfallsicherheit

| Fehlerfall | Bestehendes Verhalten | Risiko | Q2-Empfehlung |
|---|---|---|---|
| Outlook/Netzfehler | Retry + Fehlerspeicher | mittel | Retry-Zustände in UI sichtbar machen |
| Zwei Bearbeiter übernehmen | atomar gelöst (`anfragen_db.py:305-334`) | niedrig | beibehalten, besser visualisieren |
| Doppelte Übergabe Angebot/Auftrag | nicht durchgehend als atomarer Guard ersichtlich | hoch | transaktionale Idempotenz mit Unique-Key + Request-Key |
| Absturz während Übergabe | teilweise abgesichert, kein einheitlicher Übergabe-Checkpoint | hoch | Übergabejournal + Wiederanlaufregeln definieren |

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
- Die 4 dokumentierten Testfehler sind in dieser Umgebung durch fehlende Abhängigkeiten bedingt (`olefile`, `PySide6`).
- Mail-Threading-Signale sind im Code vorhanden und nutzbar.
- Übernahmekonflikte (wer übernimmt eine Akte) sind bereits atomar abgesichert.

### Was ist noch Vermutung?
- Ob nach vollständiger Testumgebung verbleibende echte Produktfehler in T1-T3 bestehen.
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
