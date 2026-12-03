# ANALYSEBERICHT A-2026-001: Anfrageverwaltung modernisieren

| Feld | Inhalt |
|---|---|
| Auftragsnummer | A-2026-001 |
| GitHub-Issue | n. v. (Auftrag P-2026-001 im Projektthread) |
| Bereich / Risikostufe | Anfrageverwaltung / mittel (Analyse) |
| Analysiert von / am | Copilot / 03.12.2026 |
| Stand des Codes | Branch `copilot/anfrageverwaltung-analyse` (Analyse ohne Produktivcode-Änderung) |

## 1. Zusammenfassung

Die Anfrageverwaltung ist bereits deutlich weiter als eine reine Mailablage: sie deckt Aktenführung, Outlook-Synchronisation, Dublettenlogik, Zuordnung, Status-/Phasenführung, Rückfragen, Zusammenführen/Trennen, Nachfassen und Serverbetrieb mit PostgreSQL ab (`programm/rohrlaser/anfragen*.py`, `outlook_anfragen.py`, `mail_zuordnung.py`, `anfrage_phase.py`, `anfragen_db.py`).

Die größten Lücken gegenüber dem Zielbild liegen nicht im „ob“, sondern im **Grad der Prozessführung**: fehlendes zentrales Aufgaben-/Wiedervorlage-Board über den gesamten Anfrage→Angebot→Auftrag→Fertigung-Flow, begrenzte Erkennungsbreite strukturierter Fachdaten, fehlende harte Guardrails gegen Doppel-Übergaben in nachgelagerten Prozessen und uneinheitliche Nachvollziehbarkeit auf UI-Ebene bei unsicheren Extraktionen.

## 2. Vorgehen und Quellenlage

**Codeanalyse (Schwerpunkte):**
- Anfrageeingang und Gruppierung: `programm/rohrlaser/anfragen.py`
- Aktenmodell/Status/Events: `programm/rohrlaser/anfragen_akten.py`
- Outlook-Abruf und Synchronisation: `programm/rohrlaser/outlook_anfragen.py`
- Zusammenführen/Dokumentlogik: `programm/rohrlaser/anfragen_sammeln.py`
- Kunden-/Kontaktzuordnung: `programm/rohrlaser/mail_zuordnung.py`
- Erkennung + Rückfrage: `programm/rohrlaser/anfrage_erkennung.py`, `anfrage_nachfassen.py`, `anfrage_phase.py`
- UI-Flows: `programm/rohrlaser/anfragen_seite.py`, `anfragen_karte.py`, `anfragen_anzeige.py`
- Serverbetrieb mit PostgreSQL: `programm/rohrlaser/anfragen_db.py`

**Testanalyse (bestehende Absicherung):**
- Tests in `tests/alle.py:215` (u. a. `test_outlook_*`, `test_anfragen_*`, `test_kundenerkennung.py`, `test_nachfassen.py`, `test_anfrage_import_master.py`).
- Kern-Testdateien direkt gelesen: `tests/test_outlook_anfragen.py`, `test_outlook_kein_verlust.py`, `test_outlook_ordner_kategorien.py`, `test_anfragen_sammeln.py`, `test_anfrage_kunde.py`, `test_kundenerkennung.py`, `test_nachfassen.py`, `test_anfrage_import_master.py`, `test_anfragen_db_0212.py`.

**Gezielte lokale Läufe (Ist-Stand in dieser Umgebung):**
```bash
QT_QPA_PLATFORM=offscreen python tests/test_outlook_kein_verlust.py
QT_QPA_PLATFORM=offscreen python tests/test_anfragen_sammeln.py
QT_QPA_PLATFORM=offscreen python tests/test_kundenerkennung.py
QT_QPA_PLATFORM=offscreen python tests/test_nachfassen.py
```
- `test_outlook_kein_verlust.py`: Fehlschlag bei K2-Assertion (`tests/test_outlook_kein_verlust.py:65`).
- `test_anfragen_sammeln.py`: Fehlschlag bei Erwartung ausgepackter Mail-Anhänge (`tests/test_anfragen_sammeln.py:72`).
- `test_kundenerkennung.py`: Fehlschlag beim Mail-Objektaufbau (`tests/test_kundenerkennung.py:61`).
- `test_nachfassen.py`: `ModuleNotFoundError: No module named 'PySide6'` (Umgebung).

## 3. Vollständige Bestandsaufnahme (Ist)

| Bereich | Vorhandene Funktion | Technischer Zustand | Verbesserungspotenzial |
|---|---|---|---|
| E-Mail-Eingang | Outlook-Abruf mit Lease/Ein-Rechner-Logik (`marke_nehmen`) und Delta-Stand (`stand.json`) | Robust, idempotent angelegt (`outlook_anfragen.py:187`, `:222`, `:257`, `:634`) | Explizitere Queue-Transparenz bei Backlog > 50 pro Zyklus (`HOECHSTENS=50`, `outlook_anfragen.py:70`) |
| Kundenidentifikation | 4-stufige Zuordnung (eindeutig/wahrscheinlich/mehrdeutig/unbekannt) + Regelwerk | Fachlich stark, nachvollziehbar (`mail_zuordnung.py:28-31`, `:175`, `:251-283`) | Stufenmodell auf weitere Felder als Kunde/Ansprechpartner ausweiten |
| Anhänge | Inhaltsbasierte Dateityperkennung, Rollen, Revision, Nachtragsvergleich | Gut strukturiert (`anhang_analyse.py:54`, `:96`, `:124`, `:165`, `:239`) | Besseres Monitoring bei Parser-Ausfällen / beschädigten Mails |
| Anfrageakte | Event-Sourcing-Akte inkl. Historie, Dubletten-Schlüssel, Datei-Hash, Wiederherstellung | Sehr gut (`anfragen_akten.py:216`, `:745`, `:893`, `:918`, `:969`) | Einheitliche Ereignis-IDs auch für alle externen Übergaben |
| Bearbeiter | Übernahme-Sperre, Zuweisung, Bearbeiterwechsel, Auto-Zuweisung | Mehrplatzfähig (`anfragen_akten.py:918`, `:1161`; `anfrage_phase.py:173`) | Konflikt-UI bei gleichzeitiger Bearbeitung klarer visualisieren |
| Status | Neu/In Bearbeitung/Erledigt + Gelöscht/Keine Anfrage | Stabil (`anfragen_akten.py:974`, `:981`, `:988`, `:1015`, `:1034`) | Zusätzliche operative Zwischenzustände (z. B. „wartet auf interne Freigabe“) |
| Kalkulation | Übergabe aus Anfrage in Angebot inkl. Verknüpfung | Vorhanden über Seite/Karte (`anfragen_karte.py:618`, `anfragen_seite.py:1443`) | Schrittweise Checklistenführung vor Kalkulationsfreigabe |
| Angebot | Verknüpfung, Versandstatus vorbereitet/gesendet/nicht gesendet | Gute Nachvollziehbarkeit (`anfragen_akten.py:56`, `:59`, `:60`, `:1070`, `:1081`) | Pflicht-Validierungen vor „versendet“-Markierung (Doppelversand-Schutz) |
| Auftrag | Phasenableitung aus Angebots-/Auftragsstatus | Teilweise indirekt (`anfrage_phase.py:44`, `:75`) | Direkte, sichtbare Auftragsschritte in Anfrageakte (statt nur abgeleitet) |
| Fertigung | Phase „Produktion“ über Auftragsstatus | Vorhanden, aber aggregiert (`anfrage_phase.py:44`, `:75`) | Granulare Fertigungsfortschritte (Meilensteine) in Anfragekontext |
| Wiedervorlage | Rückfrage-Nachfassen mit Arbeitstagen, Erinnerungstext, Liefervalidierung | Gut (`anfrage_nachfassen.py:15-16`, `:32`, `:61`, `:78`) | Einheitliches Aufgaben-Center inkl. Eskalation/Vertretung |

## 4. Vorhandene Funktionen (Architektur und Aufrufketten)

1. **Eingangspfad Anfrageordner/Outlook**  
   Anfrageordner-Erkennung mit Zeitfenster und Mail-Zusammenführung (`anfragen.py:26`, `:39`, `:166`, `:281`) plus Outlook-Abrufpipeline (`outlook_anfragen.py:634`).

2. **Akte als führendes Domänenobjekt**  
   Aktenzustand wird über Verlauf rekonstruiert (`anfragen_akten.py:216`), Aktionen schreiben Ereignisse (`:893`), Übernahmen sind exklusiv (`:918`).

3. **Dokument-/Mail-Lebenszyklus**  
   Hinzufügen/Verschieben/Zusammenführen/Trennen mit Journal-Recovery (`anfragen_sammeln.py:172`, `:211`, `:312`, `:394`, `:432`).

4. **UI-Orchestrierung**  
   `AnfragenSeite` lädt, filtert, steuert Aktionen und Outlook-Hintergrundabruf (`anfragen_seite.py:402`, `:1443`, `:2130`, `:2196`, `:2496`), Startseite bindet Akten automatisch an (`anfragen_karte.py:217`, `:236`).

5. **Serverbetrieb PostgreSQL**  
   Separate Tabellen für Kopf/Ereignisse/Schlüssel/Sperren/Info (`anfragen_db.py:35-38`) plus Übernahme-Lock (`UEBERNAHME_SPERRE`, `:37`, `:489`), mit idempotenten Inserts (`INSERT OR IGNORE`, mehrfach, z. B. `:287`, `:317`).

## 5. Festgestellte Fehler (nachgewiesen) / Vermutungen

| ID | Fundstelle | Beschreibung | Ursache | Auswirkung | Reproduzierbarkeit / Nachweis | Lösungsvorschlag |
|---|---|---|---|---|---|---|
| F-01 | `tests/test_outlook_kein_verlust.py:65` | K2-Test schlägt lokal fehl (erwarteter Betreff stimmt nicht) | **Vermutung:** nichtdeterministische Zuordnung/Benennung im Testpfad oder Parser-Varianz | Risiko für instabile Regressionserkennung | Reproduziert via lokalem Lauf (03.12.2026) | Test auf stabilere Invariante umbauen (ID/Anzahl statt Betreffstring) und Importpfad instrumentieren |
| F-02 | `tests/test_anfragen_sammeln.py:72` | Erwarteter Mail-Anhang (`Stueckliste_G-100.xlsx`) fehlt im Testlauf | **Vermutung:** Mail-Anhangsextraktion abhängig von Parser/Umgebung | Nachträge können unvollständig in Akte landen | Reproduziert via lokalem Lauf | Explizite Parserdiagnostik + Fallback-Pfad + separates Integrationstest-Set pro Mailformat |
| F-03 | `tests/test_kundenerkennung.py:61` | `mail.aus_bytes(...)` liefert `None` im Testlauf | Parser-/Umgebungsproblem bei Testmailaufbau | Kunden-/Kontaktzuordnungskette bricht früh | Reproduziert via lokalem Lauf | Vorstufe „mail parse health check“ im Test und im Produktlog ergänzen |
| F-04 | Lauf `test_nachfassen.py` | Test nicht lauffähig wegen fehlendem `PySide6` | Testumgebung unvollständig | Reduzierte Integritätsprüfung UI/Wiedervorlage | Reproduziert (`ModuleNotFoundError`) | CI/Dev-Check: Abbruch mit klarer Abhängigkeitsmeldung vor Teststart |
| S-01 | `outlook_anfragen.py:70` | Abruf limitiert auf 50 neue Mails je Zyklus | Fester Schwellwert `HOECHSTENS` | Backlog wird abgearbeitet, aber ohne sichtbare ETA/Queue | Quellcode-Nachweis | UI-Queue-Metrik „noch ausstehend“ + adaptive Batchgröße |
| S-02 | `outlook_anfragen.py` PowerShell `Mid()` (`ABRUF_PS`, siehe Kommentar in Datei, und Retry-Logik `:74`, `:820ff`) | Fallback-Schlüssel ohne Internet-ID basiert auf Zeit/Absender/Betreff | Kollision bei identischem Muster möglich | Falsch-Zusammenführung oder Duplikatunterdrückung | **Vermutung** aus Implementationslogik | Zusätzliche Fingerprints (Body-Hash/Attachment-Hash) in Fallback-Schlüssel |

## 6. Fehlende Funktionen (gegen Zielprozess)

1. **Durchgängiges Aufgabenmanagement in der Anfrageakte**  
   Nachfassen existiert, aber kein zentrales Aufgaben-/SLA-Board für technische Prüfung, Kalkulation, Rückmeldung, Übergabe, Vertretung.

2. **Breitere strukturierte Erkennung im Kernmodul**  
   `anfrage_erkennung.py` fokussiert auf `("anfrage_nr", "termin", "werkstoff", "staffel")` (`anfrage_erkennung.py:16`). Für gewünschte Felder wie Zeichnungsnummer/Artikelnummer/Lieferterminvarianten/Reklamationstypen fehlen einheitliche Confidence-Pipelines.

3. **Direkte Anfrage→Auftrag→Fertigung-Objekte in der Akte**  
   Der Auftragsfortschritt ist phasenbasiert abgeleitet (`anfrage_phase.py:44`, `:75`), aber nicht als vollständiger, operativer Aufgabenfluss in der Anfrageansicht geführt.

4. **Verbindliche Doppel-Übergabe-Schutzregeln über alle Übergabepunkte**  
   Für Import/Akte stark, für nachgelagerte Übergänge (Angebot mehrfach erzeugt, Auftrag doppelt übergeben) kein durchgängiges dediziertes Sperrkonzept in einer Stelle.

## 7. Schwachstellen im Arbeitsablauf

- **Medienbruch zwischen „erkannt“ und „entschieden“:** Erkennung ist teils vorhanden, aber die Prüfungspflicht/Restaufgaben sind nicht als einheitliche To-do-Liste sichtbar.
- **Mehrdeutige Zuordnungen erfordern manuelle Entscheidung**, aber der Gesamtstatus „prüfbedürftig“ ist nicht zentral aggregiert.
- **Antwort-/Nachtragsfluss ist robust**, jedoch für Anwender nicht immer klar, wann eine Anfrage „vollständig prüfbar“ ist.

## 8. Outlook- und E-Mail-Analyse (Checkliste)

| Prüffrage | Ist-Befund |
|---|---|
| Neue E-Mails zuverlässig erkannt? | Ja, mit Lease + Delta-Stand (`outlook_anfragen.py:187`, `:222`, `:257`, `:634`) |
| Mehrfach-Import? | Schutz über Schlüssel/Dublettenpfad vorhanden (`outlook_anfragen.py:726-733`) |
| E-Mails verloren? | Design zielt auf „nicht löschen“, Wiederholversuch (`WARTEN_MIN`) (`outlook_anfragen.py:74`, `:820ff`), Tests vorhanden |
| Anhänge vollständig? | Mechanismen vorhanden (`anfragen_sammeln.py:172`), aber lokaler Fehlschlag F-02 zeigt Prüfbedarf |
| Dateitypen korrekt erkannt? | Inhalts-/Endungsprüfung vorhanden (`anhang_analyse.py:54`, `:124`) |
| Antworten/Weiterleitungen zuordnen? | Ja (`anfragen_akten.py:1699`, `outlook_anfragen.py:733-740`) |
| Original-Mail erhalten? | Ja (Akte + Dateien, kein Löschen laut Testkriterien) |
| Kategorien/Ordner synchron? | Ja (`outlook_anfragen.py`, getestet in `test_outlook_ordner_kategorien.py`) |
| Outlook-Absturz/Netzausfall | Retry-Mechanik + Statusdatei (`outlook_anfragen.py:860ff`), keine harte Transaktionssicht über Outlook selbst |
| Programm schließen während Import | Lease/Status/Journal reduzieren Risiko; harte In-Flight-Commit-Grenzen sollten transparenter werden |

## 9. Datenintegrität und Ausfallsicherheit (Fehlerfallmatrix)

| Fehlerfall | Bestehendes Verhalten | Risiko | Mögliche Folgen | Empfohlene technische Lösung | Erforderliche Tests |
|---|---|---|---|---|---|
| Outlook nicht verfügbar | Klarer Fehlerstatus (`status_text`, `outlook_fehlt`) | mittel | Abrufstop | Health-Status prominenter + Auto-Hinweis in UI | Ausfall-/Recovery-Test |
| Netzwerk unterbrochen | Teilweise abgefangen, Retry-Queue | mittel | Verzögerung/Teilimporte | Import-Checkpoint je Mail + sichtbare Retry-ETA | Netzabbruch-Test je Schritt |
| Server nicht erreichbar | Bei DB-Akte kein stiller Rückfall (`anfragen_db.py` Doku) | hoch | Bearbeitungsblockade | Read-only-Notpfad mit expliziter Sperrung kritischer Aktionen | Server-Down-Test |
| PostgreSQL nicht erreichbar | Fehler statt stiller Ordnerfallback | hoch | Prozessstopp | Betriebsstatus + Notbetrieb-Anzeige | DB-Down-Test |
| Absturz während Import | Journal-/Retry-Mechanismen vorhanden | mittel | unvollständige Sicht | Crash-Recovery-Bericht im UI | Crash-Recovery-Szenarien |
| Doppelte E-Mail | Dublettenerkennung vorhanden | niedrig-mittel | Zusatzaufwand/Fehlzuordnung | Fallback-Schlüssel härten (S-02) | ID-loser-Dublettentest |
| Doppelte Anfrage | Schlüssel + Dublettelogik vorhanden | mittel | Doppelte Arbeit | Reconciliation-View „warum zusammengeführt“ | Merge-/Split-Regression |
| Beschädigter Anhang | Erkennung „beschädigt/unbekannt“ | mittel | Fehlkalkulation bei Übersehen | Pflichtwarnung vor Kalkulation | Defektdatei-Flow-Test |
| Mitarbeiter abgemeldet | Sperren/Events erhalten Zustand | niedrig-mittel | Verzögerung | Übergabe-/Vertretungsautomatik | Session-Ende-Test |
| Zwei Mitarbeiter bearbeiten gleichzeitig | Übernahmesperre + Events | niedrig | Bearbeiterkonflikte | Konfliktdialog mit Side-by-Side-Hinweis | Parallelübernahme-Test |
| Anfrage versehentlich gelöscht | Soft-delete + Wiederherstellung (`anfragen_akten.py:1015`, `:1034`) | niedrig | temporärer Sichtverlust | 4-Augen optional für Löschung „in Bearbeitung“ | Restore-Test |
| Angebot mehrfach erzeugt / Auftrag doppelt übergeben | Nur teilweise abgefangen | mittel-hoch | doppelte Vorgänge | Übergabe-Idempotenzschlüssel und „already transitioned“-Check | End-to-end Übergabetests |

## 10. UI-Verbesserungsvorschläge (ohne Umsetzung)

**Zentrale Anfrageübersicht (Vorschlag):**
1. Linke Hauptliste mit festen Tabs: Neu / Meine / Prüfbedürftig / Kalkulation fällig / Warten auf Kunde / Überfällig / Erledigt.
2. Mittlere Detailspalte mit „nächste Pflichtaktion“ (Checklist-Widget).
3. Rechte Kontextspalte: Dokumente, E-Mail-Thread, Ereignisprotokoll, offene Rückfragen.

**Wichtige UX-Verbesserungen:**
- Einheitliches Badge-System für Confidence (`sicher/wahrscheinlich/unsicher/nicht erkannt`) über alle erkannten Felder.
- One-click-Filter „nur unvollständig“ (fehlende Pflichtangaben).
- Sichtbare Queue „Outlook-Backlog / Retry wartet auf …“.
- Aufgaben-/Fristenpanel mit Vertretung/Eskalation.

## 11. Performanceanalyse

### Beobachtete Stärken
- 30s-Takt mit Cache-/Delta-Ansatz statt Voll-Neuaufbau (`anfragen_seite.py:402`, `AKTUALISIEREN_S=30` bei `:54`).
- Serverseitig DB-Akte mit „nur geänderte Akten lesen“-Ansatz (`tests/test_anfragen_db_0212.py`, D6).

### Engpässe / Risiken
- Fester Outlook-Batch `HOECHSTENS=50` (`outlook_anfragen.py:70`) kann bei Peak-Aufkommen Nachlauf erzeugen.
- Große Anhänge/Parserpfade verursachen potenziell UI-Wartezeiten, wenn Diagnosepfade nicht klar getrennt sind.

### Priorisierte Performance-Maßnahmen
- **P1:** Adaptive Abrufbatchgröße + Telemetrie „offene Import-Queue“.  
- **P1:** Strukturierte Parser-Fehlerklassen mit schneller Quarantäne statt wiederholtem Vollversuch.  
- **P2:** Vorab-Caching extrahierter Mail-Metadaten für wiederholte Prüfpfade.  
- **P2:** UI-Detailbereiche lazy laden (Thread/Mailbody erst bei Auswahl).  

## 12. Testabdeckung

### Bestehende starke Abdeckung
- Outlook-Abruf und Verlustschutz: `test_outlook_anfragen.py`, `test_outlook_kein_verlust.py`, `test_outlook_ordner_kategorien.py`
- Akten-/Zusammenführungslogik: `test_anfragen.py`, `test_anfragen_akten.py`, `test_anfragen_sammeln.py`
- Kunden-/Zuordnung: `test_anfrage_kunde.py`, `test_kundenerkennung.py`
- Phasen/Nachfassen: `test_anfrage_phase.py`, `test_nachfassen.py`
- Serverbetrieb: `test_anfragen_db_0212.py`

### Fehlende oder auszubauende Fälle (neu vorzuschlagen)

| Bereich | Fehlender Testfall | Priorität |
|---|---|---|
| Outlook Import | ID-lose Mails mit gleichem Zeitstempel/Betreff/Absender (Kollisionsschutz) | P0 |
| Anhänge | Parser-Fallback bei beschädigten/teilweise lesbaren MSG mit Anhängen | P0 |
| Übergaben | Doppelte Angebots-/Auftragsübergabe idempotent verhindern | P0 |
| Wiedervorlage | Eskalationsketten/Vertretung bei Abwesenheit | P1 |
| Parallelität | Gleichzeitige Bearbeitung inkl. Kategorie-/Status-Rennen | P1 |
| Performance | Große Postfächer (10k+) mit Messwerten für Abruflatenz und UI-Reaktionszeit | P1 |

## 13. Externe Recherche und Marktvergleich (mit Quellen)

> Hinweis: Direkter `web_fetch` war in dieser Laufumgebung DNS-seitig blockiert; daher Quellen über `web_search` ausgewertet.

1. **Dedup + Conversation Preservation**  
   Clear Anvil: „Deduplicate inbound enquiries without losing the conversation“  
   https://clearanvil.com/insights/deduplicate-inbound-enquiries-without-losing-the-conversation/  
   **Übertragbar:** Reconciliation-Sicht je Eingangsnachricht, Begründung der Verknüpfung, Undo-Pfad bei Fehlverknüpfung.

2. **Operational Email Ingestion**  
   Latch Workflow: „Email Ingestion for Operational Triage“  
   https://latchworkflow.com/blog/email-ingestion-pipeline-operational-triage/  
   **Übertragbar:** klare Zustandsübergänge `received -> processed -> triaged`, expliziter Backpressure-Status.

3. **Quote/RFQ Tracking Praxis**  
   AuraVMS: „Supplier Quote Tracking…“  
   https://www.auravms.com/blogs/supplier-quote-tracking-rfq-responses  
   **Übertragbar:** Reminder-/Eskalationsregeln und Versionierung von Quote-Revisionen.

## 14. Priorisierte Maßnahmen (P0–P3)

### P0 – Kritisch
- Parser-/Importhärtung für MSG/EML inkl. Anhänge + belastbare Fallback-Strategie.
- Idempotenzschutz für Angebot-/Auftragsübergaben (kein Doppelübergang).
- Kollisionshärtung für Fallback-Mailschlüssel ohne Message-ID.

### P1 – Hoch
- Zentrales Aufgaben-/SLA-Board für Anfragebearbeitung inkl. Vertretung/Eskalation.
- Adaptive Outlook-Importqueue mit Backlog-Sichtbarkeit.
- End-to-end-Regressionstests für Parallel- und Ausfallszenarien.

### P2 – Mittel
- Einheitliche Confidence-UI über alle erkannten Felder.
- Erweiterte Erkennung (Artikel/Zeichnung/Liefertermin-Varianten/Anfragearten) mit Prüfstatus.
- Verbessertes UI-Layout mit „nächste Aktion“-Panel.

### P3 – Optional
- Komfortdashboards (Trendanalyse, Teamlast, Durchlaufzeit je Kundensegment).
- Langfristige Wissensbasis für häufige Rückfragen/Antwortmuster.

## 15. Risiken

- **Umsetzungsrisiko Parser/Import:** Änderungen an MSG/EML-Verarbeitung können Dublettenerkennung beeinflussen.
- **Prozessrisiko:** Zusätzliche Status/Tasks ohne klare UX können Komplexität steigern.
- **Mehrplatzrisiko:** Neue Übergaberegeln müssen atomar und rückwärtskompatibel bleiben.

## 16. Konkrete Umsetzungsempfehlung (Pakete)

1. **Paket A (P0): Import- und Parserhärtung**  
   Diagnose/Quarantäne/Kollisionsschutz für Mailschlüssel, Regressionen auf bestehende Dublettenfälle.
2. **Paket B (P0): Übergabe-Idempotenz**  
   Technische Guardrails gegen doppelte Angebots-/Auftragsübergaben.
3. **Paket C (P1): Aufgaben- und SLA-Workflow**  
   Sichtbare Pflichtaktionen, Eskalation, Vertretung, Fristampel je Anfrage.
4. **Paket D (P1/P2): UI-Zentralübersicht + Confidence**  
   Einheitliche Arbeitsoberfläche für „neu/prüfen/kalkulieren/warten/überfällig“.
5. **Paket E (P1): Performance-Transparenz**  
   Backlog-/Latenzmetriken, adaptive Abrufbatchs, gezielte Performance-Tests.

---

### Befundklassifikation
- **Nachgewiesen:** F-01 bis F-04 (lokal reproduziert), Architektur- und Funktionsbefunde mit Fundstellen.
- **Vermutung:** S-02 (Fallback-Schlüssel-Kollision), einzelne Ursachenzuordnungen zu parserabhängigen Fehlschlägen.
