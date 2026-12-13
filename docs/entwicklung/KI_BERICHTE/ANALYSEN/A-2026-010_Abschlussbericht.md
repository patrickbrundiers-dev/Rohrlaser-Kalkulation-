# A-2026-010 – Abschlussbericht zu den Audit-Befunden A9-01 bis A9-16

Auftrag: [A-2026-010](../../KI_AUFTRAEGE/CLAUDE/A-2026-010_Arbeitsauftrag_Auditbefunde.md), Grundlage:
[A-2026-009 Code- und Systemprüfbericht](A-2026-009_Technischer_Code_und_Systempruefbericht.md), Zwischenstand und
Messbasis: [Befundregister](A-2026-010_Befundregister.md). Stand 05.12.2026, main 0.9.660 (+ #843 offen).

Patrick 05.12.2026: „Alle Empfehlungen umsetzen“; Merge je PR nur mit seiner ausdrücklichen Freigabe.

## Ergebnis je Befund

| ID | Befund | Endstand | Wo | Nachweis |
|---|---|---|---|---|
| A9-01 | Staffel-Prüfsumme unvollständig | **behoben** | #824 (Kern, Staffel-Thread), #826 (Rest: Nahtlage, Satz-Zusatzarbeiten ohne ihre Darstellung, Lager aktiv mit Reststücken, Datum bei Auto-Fracht, feste Zuordnung aller Kopfspalten), 0.9.657 | `test_staffel_pruefsumme.py`, `test_staffel_kontext.py`; Preisgegenprobe `test_staffel_gegenprobe.py` (#830): 56 Preise auf den Cent gleich |
| A9-02 | Vollständiger Kopf je Staffel fehlt | in Arbeit (Funktionsausbau) | C-2026-005 P1 #824 gemergt, P2 #827 ff. | Thread „Staffeln als vollständige Einzelangebote“ |
| A9-03 | Lebenszyklus je Staffel fehlt | offen, geplant | C-2026-005 P5–P7 | dort |
| A9-04 | Allgemeine Zusatzarbeiten nicht im Staffel-Lauf | bewusstes Verhalten | `zusatz_global.ohne`; Entscheidung E6 in C-2026-005 | – |
| A9-05 | `rabatt` doppeldeutig | **behoben** | #824 (Stufen-JSON mit Kopfnamen) | `test_staffel_kontext.py` |
| A9-06 | `bemerkung` doppeldeutig | **behoben** | wie A9-05 | wie A9-05 |
| A9-07 | Keine Versionssperre je Staffel | **behoben** (Datenbank), Nutzung im Stufenfenster folgt | #824 `VERSION_TABELLEN` | dort |
| A9-08 | Zu kurze Gitterbox für Teile ohne Maße | **behoben** | #821 (Fracht-Thread), unabhängig geprüft | `test_gitterbox_laenge.py`; Hinweis D-1 im PR |
| A9-09 | ERP-Prüfliste löscht Widget im Signal | **behoben** | #819, nachgeprüft | `test_support_0412.py`; Windows: Checkliste A1 |
| A9-10 | 3D/Angebotsdokument unnötig teuer | **behoben** | #819, nachgeprüft | wie A9-09 |
| A9-11 | Berichte veraltet | **behoben** | #829: historische Berichte gekennzeichnet | – |
| A9-12 | Docstring `datenbank.py` nennt SQLite | **behoben** | #829 | – |
| A9-13 | Repo öffentlich, keine Lizenz | Entscheidung Patrick | #823 gemergt (Plan C-2026-006), P3–P6 #831 | Sichtbarkeit nicht von Claude geändert |
| A9-14 | Notbetrieb/Server/Update brauchen Fehler-/Windows-Abnahme | **Linux-Teil erledigt, Fehler gefunden und behoben**; Windows-Teil als Checkliste | #835 (Sperre beim Einrichten der Dienst-Tabellen, 0.9.659), #843 (Fehlerinjektion + Fix Datenbank-Hülle, offen) | `test_server_dienst.py` (ohne Sperre rot), `test_notbetrieb_fehler.py` (ohne Fix rot); [Windows-Checkliste](../../../system-audit/WINDOWS_ABNAHME_CHECKLISTE.md) A1–A6 |
| A9-15 | Keine STEP-Kundendateien ausgeführt | Prüfumgebungsgrenze | – | STEP-Kurzsuite ohne Fehler; Kundendateien nur in vertraulicher Sammlung |
| A9-16 | Baseline 0.9.629 | **neu gemessen** (0.9.652, bitgleich) | #829 `docs/system-audit/messung_2026-12-05/` | siehe Register |

## Neu gefundene Fehler (während der Abarbeitung)

1. **Paralleles Einrichten der Dienst-Tabellen** (CI-Fund aus #833, behoben in #835): Server-Dienst und Verwalter
   (Update) legten dieselben Tabellen gleichzeitig an, PostgreSQL brach mit `UniqueViolation` ab. Jetzt
   `pg_advisory_xact_lock` vor dem Anlegen. Codex fand dabei, dass die Sperre über die Programmverbindung
   (autocommit) sofort wieder frei war; behoben (Transaktion vorher öffnen).
2. **Datenbank-Hülle nach Verbindungsabbruch festgefahren** (Fehlerinjektion, Fix in #843): Fiel die Verbindung in
   einer Transaktion aus und war vor der nächsten Anweisung wieder da, scheiterte jede weitere Aktion bis zum
   Neustart (`SAVEPOINT can only be used in transaction blocks`), auch der Verbindungswächter fing das nicht.
3. **Darstellung der Zusatzarbeiten in der Staffel-Prüfsumme** (Codex, vor dem Merge von #826 behoben): ein Wechsel
   „zusammengefasst/detailliert“ hätte alle Staffeln unnötig neu rechnen lassen.

## A10-01 „Neues Angebot“ unter 25 Benutzern (Profil)

Profil auf 10.000 Angeboten (lokale PostgreSQL-Betriebsart wie im Lasttest), 20 neue Angebote mit Position unter
cProfile: je Angebot rund 90 ms, davon rund 56 ms (gut 60 %) in `nummern.hoechster_lokal` – 40 Aufrufe zu je rund
28 ms unter dem Profiler (ohne Profiler gemessen 11,5 ms je Aufruf). Die Funktion liest **alle** Angebotsnummern in
Python und wertet sie aus, und zwar je neuem Angebot **zweimal**: einmal vor und einmal unter der
Zeilensperre der Nummernvergabe aus dem Systemaudit A-2026-008. Unter der Sperre warten alle anderen. Im Lasttest
laufen die 25 Benutzer als Threads in einem Prozess, die Python-Arbeit unter der Sperre konkurriert dort zusätzlich um
den GIL; an echten Arbeitsplätzen (eigene Prozesse) ist die Wirkung kleiner, aber vorhanden.

Empfehlung (eigener PR mit Plan, Nummernvergabe ist Hochrisiko): höchsten Zähler in SQL bestimmen statt alle Nummern
zu laden, und die Suche vor der Sperre entfallen lassen. Nachweis: gleicher Lasttest, 0 doppelte Nummern, Median
„Neu“ bei 25 Benutzern. Keine Änderung in diesem Auftrag.

## Offene Punkte

- Windows-Abnahme A1–A6 (Arbeitsplatz) und W1–W7/L1–L5 (Server) beim nächsten Sammel-Release auf Patricks PC.
- Preisgegenprobe für Aufschläge auf Blech/Zukauf fehlt (Beispielangebot nur Rohre; Hinweis aus #830).
- A10-01: SQL-Maximum umgesetzt in C-2026-008 6b (0.9.688). Messung im Serverbetrieb 11.12.2026: 25 Plätze Median
  0,78 s, P95 1,25 s, 0 Doppelte – im Betrieb nicht relevant, geschlossen ([Plan A10-01](A-2026-010_Plan_A10-01.md)).
- A9-02/03/07 (Nutzung im Stufenfenster) im Thread C-2026-005, A9-13 Entscheidung Patrick.

## PRs dieses Auftrags

| PR | Inhalt | Stand |
|---|---|---|
| #829 | Befundregister, Messbasis 0.9.652, Berichte gekennzeichnet | gemergt |
| #826 | Staffel-Prüfsumme Rest (A9-01) | gemergt, 0.9.657 |
| #830 | Preisgegenprobe Staffel = Angebot (Test) | gemergt |
| #835 | Sperre beim Einrichten der Dienst-Tabellen | gemergt, 0.9.659 |
| #843 | Notbetrieb-Fehlerinjektion + Fix Datenbank-Hülle | offen, Freigabe Patrick |
| dieser PR | Abschlussbericht, Windows-Checkliste Arbeitsplatz | Doku |
