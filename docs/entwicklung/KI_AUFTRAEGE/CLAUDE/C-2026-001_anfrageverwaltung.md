# Entwicklungsauftrag C-2026-001: Anfrageverwaltung modernisieren (paketiert)

| Feld | Inhalt |
|---|---|
| Auftragsnummer | C-2026-001 |
| GitHub-Issue | n. v. (abgeleitet aus P-2026-001) |
| Analyse | A-2026-001 |
| Erstellt von / am | Copilot / 03.12.2026 |
| Verantwortlicher Entwickler | Claude |
| Risikostufe | mittel (mehrere P0/P1-Pakete) |
| Freigabestatus | offen |

## 1. Ziel

Die bestehende Anfrageverwaltung soll zu einem durchgängigen, robusten Anfrage-zu-Auftrag-Prozess ausgebaut werden, ohne bestehende Kernlogik zu brechen. Schwerpunkt: Importrobustheit, Idempotenz kritischer Übergaben, aktive Prozessführung (Aufgaben/SLA) und zentrale Arbeitsoberfläche.

## 2. Ausgangssituation und Problemstellung

- Solide Basis ist vorhanden (Akte, Outlook-Sync, Zuordnung, Nachfassen, Phasenmodell).
- P0-Risiken liegen in potenziellen Kollisionen/Fallbacks beim Mailimport und in nicht durchgängig erzwungener Idempotenz nachgelagerter Übergaben.
- Prozessführung ist funktional vorhanden, aber nicht als einheitliches Aufgaben-/Fristenmodell sichtbar.

## 3. Fehlerursache

Nachgewiesene Befunde aus Analyse A-2026-001:
- `tests/test_outlook_kein_verlust.py:65`: lokaler Fehlschlag K2-Assertion.
- `tests/test_anfragen_sammeln.py:72`: lokaler Fehlschlag beim erwarteten Anhang.
- `tests/test_kundenerkennung.py:61`: lokaler Fehlschlag beim Mail-Objektaufbau.

**Vermutung:** parser-/umgebungsabhängige Unterschiede in Mail-/Anhangspfaden verstärken Fragilität.  
**Vermutung:** Fallback-Mailschlüssel ohne Message-ID kann bei gleichen Metadaten kollidieren.

## 4. Gewünschtes Verhalten

1. Mailimport ist idempotent, nachvollziehbar und fehlertolerant; Anhänge gehen nicht verloren.
2. Angebot-/Auftragsübergaben sind technisch gegen Doppelverarbeitung abgesichert.
3. Anwender sehen jederzeit: nächste Pflichtaktion, Friststatus, Eskalation, Vertretung.
4. Erkennungen sind mit Confidence-Status über Felder hinweg transparent.
5. Performance bleibt stabil bei großen Postfächern und vielen Anfragen.

## 5. Technische Lösung (Pakete)

## Paket 1 (P0): Import- und Parserhärtung

**Ziel**  
Robuste, idempotente Verarbeitung von E-Mails/Anhängen auch bei unvollständigen oder fehlerhaften Mailobjekten.

**Ausgangslage**  
Outlook-Abruf und Dublettenpfad bestehen (`outlook_anfragen.py`), aber lokale Fehlbilder zeigen Parserfragilität.

**Betroffene Dateien und Module**  
- `programm/rohrlaser/outlook_anfragen.py`
- `programm/rohrlaser/anfragen_sammeln.py`
- `programm/rohrlaser/mail.py` (falls Parserpfad dort konzentriert)
- Tests: `tests/test_outlook_kein_verlust.py`, `tests/test_anfragen_sammeln.py`, neue fokussierte Repro-Tests

**Konkrete Änderungen**  
- Fallback-Schlüssel für ID-lose Mails um robuste Fingerprints ergänzen (Body-/Anhanghash, sofern lokal verfügbar).
- Parserfehler in Klassen aufteilen (temporär/retrybar vs. definitiv defekt) und sauber protokollieren.
- Quarantänepfad für defekte Mails/Anhänge mit sichtbarer Benutzerinformation statt stiller Teilverarbeitung.

**Abhängigkeiten**  
Keine DB-Schemaänderung erforderlich.

**Testanforderungen**  
- Bestehende Outlook-/Sammeltests grün.
- Neue Tests: Kollision ID-loser Mails, defekter Anhang, Retry-/Quarantäneverhalten.

**Abnahmekriterien**  
- Keine verlorenen Anhänge im Repro-Satz.
- Keine Doppelimporte im Repro-Satz.

**Risiken**  
Zu strenge Dublettenerkennung könnte legitime Nachträge unterdrücken.

**Rückfallstrategie**  
Feature-Flag für neuen Fallback-Schlüssel; schneller Rückbau auf bisherigen Schlüsselpfad.

## Paket 2 (P0): Idempotenz Angebot-/Auftragsübergabe

**Ziel**  
Doppeltes Erzeugen/Übergeben technisch verhindern.

**Ausgangslage**  
Akte/Phasenmodell vorhanden; idempotente Guardrails für Übergaben nicht zentral erzwungen.

**Betroffene Dateien und Module**  
- `programm/rohrlaser/anfragen_akten.py`
- `programm/rohrlaser/anfrage_phase.py`
- `programm/rohrlaser/anfragen_seite.py`
- ggf. `programm/rohrlaser/angebot*.py`, `auftrag*.py`

**Konkrete Änderungen**  
- Übergabe-Operationen mit eindeutigen Idempotenzschlüsseln versehen.
- Vor jeder Übergabe „already transitioned“-Check mit klarer UI-Meldung.
- Ereignisprotokoll um dedizierte Übergabe-Events erweitern.

**Abhängigkeiten**  
Kann ohne Schemaänderung starten; falls persistenter Key im DB-Modell nötig ist: als separates Konzept (siehe Paket 6).

**Testanforderungen**  
- Neue End-to-end-Tests für doppelte Klicks, Retry nach Fehler, Parallelbearbeitung.

**Abnahmekriterien**  
- Kein doppeltes Angebot / kein doppelter Auftrag im Repro.

**Risiken**  
Zu aggressive Sperren könnten legitime Korrekturen blockieren.

**Rückfallstrategie**  
Guardrail nur warnend aktivierbar (Read-only-Warnmodus), danach scharf schalten.

## Paket 3 (P1): Aufgaben-, Wiedervorlage- und Eskalationsmodell

**Ziel**  
Anfragen bleiben nicht liegen; Verantwortlichkeit und Fristen sind sichtbar.

**Ausgangslage**  
Nachfassen vorhanden (`anfrage_nachfassen.py`), aber kein zentrales Task-/SLA-Board.

**Betroffene Dateien und Module**  
- `programm/rohrlaser/anfrage_nachfassen.py`
- `programm/rohrlaser/anfragen_seite.py`
- `programm/rohrlaser/anfragen_anzeige.py`
- ggf. `programm/rohrlaser/ansichten.py`

**Konkrete Änderungen**  
- Einheitliches Aufgabenobjekt in UI (technische Prüfung, Kalkulation, Rückfrage offen, Kunde wartet).
- Eskalationsregeln (Frist überschritten, Vertretung bei Abwesenheit).
- Filter „Meine Aufgaben“, „Überfällig“, „Warten auf Kunde“.

**Abhängigkeiten**  
Auf Paket 1/2 aufbauen (stabile Eingangs- und Übergabeevents).

**Testanforderungen**  
- Tests für Fristlogik, Eskalation, Vertretung, Persistenz über Neustart.

**Abnahmekriterien**  
- Jede offene Anfrage hat eine nächste Aktion oder einen klaren Wartezustand.

**Risiken**  
Zu viele neue Status können UI überladen.

**Rückfallstrategie**  
Stufenweise Rollout: zunächst nur Read-only-Hinweise, dann Interaktion.

## Paket 4 (P1/P2): Zentrale Anfrageübersicht und Confidence-UI

**Ziel**  
Moderne, fokussierte Oberfläche mit klarer Informationshierarchie.

**Ausgangslage**  
Viele Funktionen vorhanden, aber verteilt über Listen/Dialogs.

**Betroffene Dateien und Module**  
- `programm/rohrlaser/anfragen_seite.py`
- `programm/rohrlaser/anfragen_karte.py`
- `programm/rohrlaser/anfragen_anzeige.py`
- `programm/rohrlaser/fenster*.py` (falls nötig)

**Konkrete Änderungen**  
- Drei-Zonen-Layout: Liste / Detail / Kontext.
- Confidence-Badges (`sicher/wahrscheinlich/unsicher/nicht erkannt`) über alle erkannten Felder.
- Schnellaktionen ohne Fensterwechsel für Standardpfade.

**Abhängigkeiten**  
Sollte auf Paket 3 aufsetzen, da Aufgabenpanel zentraler Bestandteil ist.

**Testanforderungen**  
- UI-Tests für Filter, Sortierung, Badge-Anzeige, Schnellaktionen.

**Abnahmekriterien**  
- „Neu“, „Unbearbeitet“, „Technische Prüfung“, „Kalkulation“, „Warten auf Kunde“, „Überfällig“, „Meine Aufgaben“ sofort filterbar.

**Risiken**  
Regressionen in etablierter Bedienung.

**Rückfallstrategie**  
Neue Übersicht schaltbar; alte Ansicht vorübergehend parallel.

## Paket 5 (P1): Performance- und Stabilitätsausbau

**Ziel**  
Skalierung für große Postfächer und hohe Last ohne GUI-Blockaden.

**Ausgangslage**  
Timer-/Delta-Ansätze vorhanden, aber wenig sichtbare Metriken.

**Betroffene Dateien und Module**  
- `programm/rohrlaser/outlook_anfragen.py`
- `programm/rohrlaser/anfragen_seite.py`
- `tests/test_anfrage_import_master.py` + neue Performance-Szenarien

**Konkrete Änderungen**  
- Adaptive Batchgröße statt starrer 50.
- Backlog-/Latenzmetriken sichtbar in UI/Status.
- Entkopplung schwerer Analysepfade vom GUI-Thread, wo noch nötig.

**Abhängigkeiten**  
Unabhängig startbar, ideal nach Paket 1.

**Testanforderungen**  
- Lasttests (großes Postfach, viele Anhänge, Parallelnutzer).

**Abnahmekriterien**  
- Definierte Zielwerte für Reaktionszeit und Durchsatz im Lastprofil.

**Risiken**  
Asynchronisierung kann Reihenfolgeeffekte erzeugen.

**Rückfallstrategie**  
Takt-/Batch-Parameter konfigurierbar, konservative Defaults.

## Paket 6 (Freigabepflichtig, Hochrisiko): Optionales DB-/Server-Konzept

**Wichtig**  
Nur falls für robuste Idempotenz/Aufgabenpersistenz zwingend nötig.  
Gemäß AGENTS.md erst nach expliziter Patrick-Freigabe als separates Konzept umsetzen.

**Mögliche Inhalte (konzeptionell, noch nicht umsetzen)**  
- Neue DB-Felder/Tabellen für Übergabe-Idempotenzschlüssel und Aufgaben-SLA.
- Migrationsstrategie ohne Datenverlust.
- Keine Verlagerung von STEP/Kalkulation auf Server.

## 6. Betroffene Dateien und Module (gesamt)

- `programm/rohrlaser/outlook_anfragen.py`
- `programm/rohrlaser/anfragen_sammeln.py`
- `programm/rohrlaser/anfragen_akten.py`
- `programm/rohrlaser/anfrage_phase.py`
- `programm/rohrlaser/anfrage_nachfassen.py`
- `programm/rohrlaser/anfragen_seite.py`
- `programm/rohrlaser/anfragen_karte.py`
- `programm/rohrlaser/anfragen_anzeige.py`
- Tests unter `tests/test_outlook_*`, `tests/test_anfragen_*`, `tests/test_anfrage_*`, `tests/test_kundenerkennung.py`, `tests/test_nachfassen.py`

## 7. Änderungsumfang

**In Scope**
- Robustheit, Idempotenz, UI-Prozessführung, Testausbau, Performance-Metriken.

**Nicht in Scope**
- Internet-/Cloud-Integration.
- Verlagerung von STEP-Messung oder Kalkulation auf Server.
- Merge/Release/Freigaben.

## 8. Technische Einschränkungen

- Kein Internetzugriff des Programms, keine Cloud-KI/APIs.
- PostgreSQL bleibt Hauptdatenbank.
- Geometrie-/Kalkulationsergebnisse dürfen fachlich nicht verändert werden.
- Hochrisiko-Themen (DB-Schema/Serverarchitektur) nur nach gesonderter Freigabe.

## 9. Testanforderungen

- Relevante bestehende Tests für Anfrage/Outlook/Nachfassen/Zuordnung.
- Neue zielgerichtete Regressionstests je Paket.
- Lint sauber (`ruff check programm tests werkzeuge anleitung`).
- Bei GUI-Tests: reproduzierbare Umgebung mit PySide6 sicherstellen.

## 10. Abnahmekriterien

- [ ] Keine doppelten Anfrageimporte bei Repro-Datensätzen.
- [ ] Keine verlorenen Anhänge in den definierten Importtests.
- [ ] Keine doppelte Angebots-/Auftragsübergabe in End-to-end-Tests.
- [ ] Aufgaben-/Fristenstatus je Anfrage eindeutig sichtbar.
- [ ] Wichtige Filter (Neu, Prüfbedürftig, Kalkulation, Warten, Überfällig, Meine) funktionieren stabil.
- [ ] Lastszenarien erfüllen definierte Zielwerte ohne GUI-Blockade.

## 11. Risiken

- Parser-/Importänderungen mit potenziellen Nebenwirkungen auf Altpfade.
- UX-Umstellung kann Gewohnheiten brechen.
- Asynchrone Optimierungen können Reihenfolge-/Race-Effekte einführen.

## 12. Rückfallstrategie

- Paketweise Umsetzung mit klaren Zwischenfreigaben.
- Feature-Flags für kritische Guardrails/Neue UI-Ansichten.
- Rollback je Paket durch isolierte Commits und unveränderte Kernpfade.

## 13. Dokumentationsanforderungen

- Bedienungsanleitung anpassen (`anleitung/erzeuge_anleitung.py`) oder begründen.
- IT-Handbuch anpassen, falls serverrelevante Bedienänderungen entstehen.
- PR-Dokumentation je Paket mit Testnachweisen und offenen Risiken.
