# Entwicklungsauftrag C-2026-001: Anfrageverwaltung modernisieren (Q2-korrigiert)

| Feld | Inhalt |
|---|---|
| Auftragsnummer | C-2026-001 |
| GitHub-Issue | n. v. (abgeleitet aus P-2026-001) |
| Analyse | A-2026-001 (inkl. Ergänzung Q2) |
| Erstellt von / am | Copilot / 03.12.2026 |
| Verantwortlicher Entwickler | Claude |
| Risikostufe | mittel (mehrere P0-Pakete) |
| Freigabestatus | offen |

## 1. Ziel

Die Anfrageverwaltung soll robust und durchgängig von Anfrage bis Auftrag/Fertigung geführt werden, mit klarer Trennung von E-Mail-Deduplizierung und Vorgangslogik, atomarer Mehrplatz-Übergabe und belastbarer Performance-/SLA-Transparenz.

## 2. Ausgangssituation und Problemstellung

- Starke Basis vorhanden (Akte, Outlook-Sync, Zuordnung, Nachfassen, Phasenmodell).
- Q2 hat vier Testfehler neu bewertet und in vorbereiteter Umgebung erneut ausgeführt: alle vier Läufe grün.
- Kritisch offen: durchgehende atomare Idempotenz für Angebot-/Auftragsübergaben im Mehrplatzbetrieb.
- Dieser Auftrag ist die konsolidierte Fortsetzung der Erstfassung (PR #772 -> #773), kein konkurrierender Stand.

## 3. Fehlerursache (Q2-Status)

Nachgewiesen:
- `olefile` fehlt -> `.msg`-Parsing fällt aus (`mail.py:130`), Folgefehler in `test_outlook_kein_verlust.py`, `test_anfragen_sammeln.py`, `test_kundenerkennung.py`.
- `PySide6` fehlt -> `test_nachfassen.py` startet nicht.
- Re-Run mit ergänzten Abhängigkeiten (`olefile`, `PySide6`, `reportlab`, `psycopg`, PostgreSQL-Binaries, unprivilegierter Nutzer): alle vier betroffenen Tests bestehen.

Vermutung:
- praktische Häufigkeit möglicher Fallback-Kollisionen in Produktivdaten.

## 4. Gewünschtes Verhalten

1. Tests sind reproduzierbar und trennen sauber zwischen Produkt-, Test- und Umgebungsfehlern.
2. E-Mail-Dedupe verhindert doppelte technische Übernahme, ohne legitime Mehrfachanfragen zu verschmelzen.
3. Angebot-/Auftragsübergaben sind atomar idempotent (parallel- und crash-sicher).
4. Aufgabenmanagement deckt Zuständigkeit, Vertretung, Fristen, Feiertage/Arbeitszeiten und Wartezustände ab.
5. Performance wird mit messbaren Zielwerten und Vorher/Nachher-Benchmarks nachgewiesen.

## 5. Technische Lösung (Pakete)

## Paket 0 (P0): Testbasis und Ursachenrevalidierung

**Ziel**  
Vor allen Produktänderungen belastbare Befundlage herstellen.

**Betroffene Dateien/Module**  
- `tests/test_outlook_kein_verlust.py`
- `tests/test_anfragen_sammeln.py`
- `tests/test_kundenerkennung.py`
- `tests/test_nachfassen.py`
- ggf. Testumgebungs-/Setup-Dateien

**Konkrete Änderungen**  
- Reproduzierbare Testumgebung inkl. `olefile` und `PySide6`.
- Vier Fälle erneut ausführen und als Produktfehler/Testfehler/Umgebung klassifizieren.
- Ergebnisprotokoll mit Rohausgabe je Fall.

**Abhängigkeiten**  
Keine Produktcodeänderung erforderlich.

**Abnahme**  
Klare Klassifikation aller vier Fälle; keine parserbezogene Produktmaßnahme ohne erneuten Nachweis.

**Risiko / Rückfall**  
Niedrig; bei Abweichungen zwischen Umgebungen Testcontainer-Definition nachziehen.

## Paket 1 (P0): Dedupe-Trennung Transport vs. Geschäftsvorgang

**Ziel**  
Keine fälschliche Vorgangszusammenführung bei ähnlichen Inhalten.

**Betroffene Dateien/Module**  
- `programm/rohrlaser/outlook_anfragen.py`
- `programm/rohrlaser/mail_zuordnung.py`
- `programm/rohrlaser/anfragen_akten.py`
- relevante Tests unter `tests/test_outlook_*`, `tests/test_anfragen_*`

**Konkrete Änderungen**  
- Transport-Dedupe ausschließlich über technische Mail-Signale (`Message-ID`, Headerkette, Conversation-Hilfen).
- Vorgangsabgleich als eigener Pfad: nur Vorschlag, kein Auto-Merge ohne explizite Regel/Bestätigung.
- UI-Hinweis „ähnlicher Vorgang“ mit Begründung statt automatischer Zusammenführung.

**Testanforderungen**  
- gleicher Inhalt, aber neue legitime Anfrage bleibt eigenständig.
- identische Mail auf zweitem Zustellweg wird transportseitig dedupliziert.

**Abnahme**  
Keine ungewollte Zusammenführung legitimer Mehrfachanfragen.

## Paket 2 (P0): Übergabe-Idempotenz atomar (Angebot/Auftrag)

**Ziel**  
Keine doppelte Angebots-/Auftragsübergabe bei Parallelklicks oder Absturz.

**Betroffene Dateien/Module**  
- `programm/rohrlaser/anfragen_akten.py`
- `programm/rohrlaser/anfragen_db.py`
- `programm/rohrlaser/anfragen_seite.py`
- ggf. angebots-/auftragsnahe Module

**Konkrete Änderungen**  
- Übergabeaufruf mit eindeutigem Request-Key.
- Persistente Idempotenzprüfung innerhalb einer DB-Transaktion.
- Eindeutige technische Schlüssel für Übergabeereignisse.
- Crash-Verhalten: „pending/committed/failed“ klar modellieren, Wiederanlauf ohne Doppelübergabe.

**Transaktions-/Unique-Key-Strategie (verbindlich zu spezifizieren)**
1. `request_key` pro Übergabeversuch (UUIDv7), in UI und Ereignis protokolliert.
2. Transaktionale Reihenfolge:
   - Intent schreiben (`pending`, mit `request_key`),
   - Unique-Prüfung auf `(akte_nr, uebergabe_art, fachschluessel)` (z. B. Angebotsnummer oder Auftragsnummer),
   - Fachobjekt anlegen/verknüpfen,
   - Intent auf `committed`.
3. Wiederanlauf:
   - `pending` ohne Fachobjekt -> idempotent fortsetzen,
   - `pending` mit Fachobjekt -> heilen auf `committed`.
4. Bei Parallelaufrufen gewinnt exakt ein Client; Verlierer erhält fachliche „bereits übergeben“-Rückmeldung.

**Wichtige Randbedingung**  
Wenn hierfür Schemaänderungen nötig sind -> separates Konzept + Patrick-Freigabe vor Umsetzung.

**Testanforderungen**  
- 2+ Clients lösen gleichzeitig Übergabe aus.
- Absturz zwischen Request-Annahme und Abschluss.
- Wiederanlauf mit identischem Request-Key.

**Abnahme**  
Nachweislich keine doppelten Angebote/Aufträge.

## Paket 3 (P1): Aufgabenmanagement und Wiedervorlage erweitern

**Ziel**  
Keine „liegen gebliebenen“ Anfragen im Mehrplatzbetrieb.

**Betroffene Dateien/Module**  
- `programm/rohrlaser/anfrage_nachfassen.py`
- `programm/rohrlaser/anfragen_seite.py`
- `programm/rohrlaser/anfragen_anzeige.py`
- ggf. `programm/rohrlaser/anfrage_phase.py`

**Konkrete Änderungen**  
- Aufgabenobjekte mit Owner, Stellvertretung, Frist, Zustand, Eskalationsstufe.
- Arbeitszeit-/Feiertagslogik für Fristen.
- Wartezustände (`wartet auf Kunde`, `wartet intern`, `wartet Lieferant`).
- Persistenz über Neustart und Mehrbenutzerbetrieb.
- Verhalten bei Serverausfall und Wiederanlauf definieren.

**Testanforderungen**  
- Vertretung bei Abwesenheit.
- Fristberechnung über Wochenenden/Feiertage.
- Serverausfall mit anschließender Wiederaufnahme.

**Abnahme**  
Jede aktive Anfrage besitzt eine nächste Aktion oder einen expliziten Wartezustand.

## Paket 4 (P1): Performance-Gates und Benchmarks

**Ziel**  
Messbare, reproduzierbare Leistungsverbesserung statt unbelegter Aussagen.

**Betroffene Dateien/Module**  
- `programm/rohrlaser/outlook_anfragen.py`
- `programm/rohrlaser/anfragen_seite.py`
- `tests` (Benchmark-/Lasttests)

**Konkrete Änderungen**  
- Messpipeline (Baseline vs. Nachher) mit p50/p95/p99.
- Zielwerte als Gates:
  - Delta-Import (50 Mails, <=100 MB): p95 <= 5 s
  - Backlog 10.000 Mails: <= 15 min
  - UI Filter/Sortierung/Selektion: p95 <= 200 ms, p99 <= 500 ms
- Ergebnisbericht je Paket obligatorisch.

**Messbedingungen (pflichtig im Bericht)**
- Hardwareprofil (CPU, RAM, Datenträger, OS-Build)
- Netzwerkprofil (LAN/WLAN, Bandbreite, Latenz)
- DB-Standort (lokal eingebettet vs. zentraler Server)
- Messgrenzen (Cold/Warm getrennt, mind. 3 Läufe, Ausreißerkennzeichnung)

**100-MB-Anforderung (gesondert)**
- Das 100-MB-Profil gilt als Standardfall, nicht als Vollabdeckung.
- Zusätzlich verpflichtend:
  - Profil A: viele kleine Anhänge,
  - Profil B: wenige große Anhänge.
- Zielwerte gelten erst als erreicht, wenn Standard + A + B dokumentiert bestanden sind.

**Abnahme**  
Vorher/Nachher-Messung mit gleichen Datensätzen und dokumentiertem Hardwareprofil.

## Paket 5 (P2): Zentrale Übersicht und Confidence-Darstellung

**Ziel**  
Klarer, reduzierter Workflow mit Prüfpflicht-Transparenz.

**Betroffene Dateien/Module**  
- `programm/rohrlaser/anfragen_seite.py`
- `programm/rohrlaser/anfragen_karte.py`
- `programm/rohrlaser/anfragen_anzeige.py`

**Konkrete Änderungen**  
- Zentrale Statusfilter (Neu/Meine/Prüfbedürftig/Kalkulation/Warten/Überfällig/Erledigt).
- Einheitliche Confidence-Badges.
- Sichtbare Backlog-/Retry-Informationen.

## Paket 6 (Freigabepflichtig, Hochrisiko): optionales DB-/Server-Konzept

Nur falls Paket 2/3 nicht schemafrei umsetzbar:
- DB-Schema-Erweiterung für Idempotenz-/Aufgabenpersistenz
- Migrationsstrategie ohne Datenverlust
- **vor Umsetzung zwingend Patrick-Freigabe**

## 6. Betroffene Dateien und Module (gesamt)

- `programm/rohrlaser/outlook_anfragen.py`
- `programm/rohrlaser/mail_zuordnung.py`
- `programm/rohrlaser/anfragen_akten.py`
- `programm/rohrlaser/anfragen_db.py`
- `programm/rohrlaser/anfrage_nachfassen.py`
- `programm/rohrlaser/anfrage_phase.py`
- `programm/rohrlaser/anfragen_seite.py`
- `programm/rohrlaser/anfragen_karte.py`
- `programm/rohrlaser/anfragen_anzeige.py`
- passende Testdateien unter `tests/test_outlook_*`, `tests/test_anfragen_*`, `tests/test_kundenerkennung.py`, `tests/test_nachfassen.py`

## 7. Änderungsumfang

**In Scope**  
Testrevalidierung, Dedupe-Trennung, atomare Übergabe, Aufgaben/SLA, Performance-Gates, UI-Transparenz.

**Out of Scope**  
Internet-/Cloud-Kommunikation, Server-Rechenaufgaben, Release/Merge/Freigaben.

## 8. Technische Einschränkungen (verbindlich)

- Keine Cloud-/KI-API-Aufrufe.
- Keine Internetkommunikation von Programm oder Server.
- PostgreSQL bleibt Hauptdatenbank.
- STEP und Kalkulation lokal auf Arbeitsplatz-PCs.
- Server nur zentrale Datenhaltung/Synchronisation.

## 9. Testanforderungen

- Vor Produktarbeit: Paket 0 vollständig.
- Danach pro Paket gezielte Regressionstests.
- Parallel-/Crash-Szenarien verpflichtend für Paket 2.
- Performance-Benchmarks verpflichtend für Paket 4.
- Für Paket 2 zwingend: zwei parallele Clients + ein Absturz während Übergabe als Pflichtszenarien.

## 10. Abnahmekriterien

- [ ] Vier Q2-Testfälle eindeutig klassifiziert, nach vollständiger Umgebung erneut validiert.
- [ ] Keine ungewollte Zusammenführung legitimer Mehrfachanfragen.
- [ ] Keine doppelte Angebots-/Auftragsübergabe bei Parallel- oder Crash-Szenarien.
- [ ] Aufgaben bleiben über Neustart/Mehrbenutzerbetrieb konsistent.
- [ ] Performance-Gates mit Vorher/Nachher-Bericht erreicht oder transparent verfehlt/begründet.

## 11. Risiken

- Falsche Dedupe-Regeln können echte Nachträge unterdrücken oder Vorgänge vermischen.
- Asynchrone Optimierungen können Reihenfolgeeffekte erzeugen.
- Schemafreie Umsetzung von Paket 2/3 evtl. nicht ausreichend robust.

## 12. Rückfallstrategie

- Paketweise Umsetzung mit separaten Commits.
- Kritische Änderungen hinter Feature-Flags.
- Bei Problemen: Rollback pro Paket, keine Sammel-Rücknahme.

## 13. Dokumentationsanforderungen

- Bedienungsanleitung/IT-Handbuch nur bei betroffenen Änderungen anpassen oder begründen.
- PR je Paket mit echten Test-/Benchmarkergebnissen.
- Befunde immer mit Fundstelle oder reproduzierbarem Testnachweis.
