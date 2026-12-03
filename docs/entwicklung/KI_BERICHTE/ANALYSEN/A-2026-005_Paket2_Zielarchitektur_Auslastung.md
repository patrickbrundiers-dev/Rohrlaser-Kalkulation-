# A-2026-005 Paket 2 – Zielarchitektur, Versions-, Build- und Update-Konzept

Grundlage: [Paket 1 Audit](A-2026-005_Paket1_Audit_Auslastung.md). Stand `main` `43670a2`, 03.12.2026.
**Nur Konzept.** Kein Code, keine Verzeichnisse, kein Schema und keine Installation werden vor Patricks Freigabe
verändert. Die Fragen D-1 bis D-7 (Abschnitt 8) entscheidet Patrick; je Frage steht eine Empfehlung.

## 1. Zielbild in einem Satz

Eine Auslastungsanwendung: **ein Paket `programm/rl_auslastung`** als gemeinsamer Kern (Daten, Fachlogik,
Oberfläche als einbettbarer Arbeitsbereich), **ein Datenbestand** in der PostgreSQL der Kalkulation, **ein
Release-Lauf** aus einem Commit, und zwei dünne Starthüllen: die Seitenleiste der Kalkulation und
`Rohrlaser-Auslastung.exe`.

## 2. Alternativen

| | A: Fenster einbetten, Daten wie heute | **B: gemeinsamer Kern im Paket `rl_auslastung`, Daten in PostgreSQL (Empfehlung)** | C: Kern als eigenes Python-Paket/Repository mit Versionsbindung |
|---|---|---|---|
| Codebasis | `Hauptfenster` als Widget in der Kalkulation | Arbeitsbereich herauslösen, beide Hüllen nutzen ihn | Paket mit eigener Version, beide Programme binden eine Version ein |
| Daten | eigene SQLite-Datei bleibt, Kalkulation öffnet sie mit | Tabellen der Auslastung als eigenes Schema `auslastung` in der PostgreSQL der Kalkulation (Einzelplatz: PG des PCs; Serverbetrieb: zentraler Server) | wie B |
| Erfüllt „ein Datenbestand“, E-07, Notbetrieb | nein (SQLite im Netzordner, kein Notbetrieb) | ja | ja |
| Aufwand / Risiko | klein / Daten- und Rechtelücken bleiben | mittel / Migration nötig | groß / widerspricht E-06 (flache Struktur), neue Paketverwaltung ohne Nutzen, da ein Repository |
| Bewertung | nur als Zwischenschritt | **empfohlen** | verworfen |

Begründung für B: Der Code liegt bereits in einem Repository; Fachlogik und Daten sind schon ohne Qt
(Paket 1, Abschnitt 6). Es fehlt nur der einbettbare Arbeitsbereich, ein gemeinsamer Datenzugang und ein gemeinsamer
Release. Das ist mit Umbauten innerhalb der bestehenden Module erreichbar, ohne Verzeichnisse zu verschieben (E-06).

## 3. Modulgrenzen (Ziel)

```text
                       programm/rl_auslastung  (gemeinsamer Kern, Version 3.x = Auslastungsmodul-Version)
  ┌──────────────────────────────────────────────────────────────────────────────────────────────┐
  │ arbeitsbereich.py   AuslastungArbeitsbereich(QWidget): Reiter Aufträge, Auslastung, Soll/Ist,  │
  │                     Kennzahlen, Einstellungen, Werkstatt-Ansicht, Glocke  (heute in fenster.py)│
  │ fenster.py          Dialoge, Plantafeln (unverändert, nur verschoben aus Hauptfenster heraus)  │
  │ rechnung · warnungen · zusatz · laufzeit · xlsx       Fachlogik ohne Qt (unverändert)          │
  │ schnittstelle · austausch                              Übergabe Format 2 / Rückmeldung         │
  │ daten.py            Datenzugang (eine Klasse Daten, Verbindung kommt von außen)                │
  │ rechte.py (neu)     eine Rechteprüfung für beide Hüllen (siehe 5)                              │
  └──────────────────────────────────────────────────────────────────────────────────────────────┘
          ▲                                                              ▲
          │ Starthülle „integriert“                                      │ Starthülle „eigenständig“
  rohrlaser/auslastung_modul.py (neu, dünn)                    rl_auslastung/__main__.py + StandaloneFenster
  - Seitenleisten-Eintrag „Auslastung“ (Paket M, #787)          (QMainWindow nur als Rahmen: Titel, Menü,
  - lädt den Arbeitsbereich erst beim ersten Öffnen              Updater .rlupdate, Lizenz, Platz/INI)
  - Verbindung, Benutzer, Rechte, Lizenz aus der Kalkulation    - Verbindung über dieselbe Merkdatei/Server-
  - Ladefehler → Meldung im Bereich, Hauptprogramm läuft          verbindung wie die Kalkulation (D-1)
          │                                                              │
          └──────────────────── PostgreSQL (Schema auslastung) ──────────┘
```

Regeln:

- Fachliche Änderungen nur im Kern. Die Hüllen enthalten keine Rechnung, keine SQL und keine Fachdialoge.
- Die Kalkulation importiert `rl_auslastung` nur an einer Stelle (`auslastung_modul.py`) und erst beim Öffnen.
- Die eigenständige Hülle importiert aus `rohrlaser` weiter nur die Positivliste in `auslastung.spec`
  (Test R6 wird zu „Positivliste bleibt, Kern ist gemeinsam“).
- Die heutige Seite *Fertigung → Auslastung* der Kalkulation geht im Modul auf (D-2): ihre zusätzliche Funktion
  „verschickte Angebote gewichtet“ wird eine Sicht des Kerns, gespeist über die Schnittstelle (Abschnitt 6).

## 4. Datenzugriff und Datenbestand

Ziel (D-1, Empfehlung a):

| Betriebsart | Ort der Auslastungsdaten | Wer greift zu |
|---|---|---|
| Serverbetrieb (E-08) | Schema `auslastung` auf dem zentralen Server | Kalkulation (Modul) und eigenständige Auslastung an allen Plätzen; Werkstatt-PCs mit Lizenz „Nur Auslastung“ melden sich mit eigenem Login am Server an |
| Einzelplatz (PostgreSQL je PC) | Schema `auslastung` im PostgreSQL dieses PCs | Modul und eigenständige Auslastung **auf diesem PC**; Mehrplatz-Planung braucht den Serverbetrieb |
| Notbetrieb (Plan B) | lokaler Spiegel enthält das Schema `auslastung` mit | Lesen und Melden wie in der Kalkulation; Rückübertragung nie still überschreibend |

- Datenzugang über `rohrlaser.db_verbindung` (Transaktionen, Savepoints, Platzhalter) – dieselbe Schicht nutzt
  `daten.py` heute schon (`dv.schema_version`, `dv.aenderungsstand`).
- Schema-Stände der Auslastung bleiben eigene Schritte (`SCHRITTE` 1…22, danach 23 = „im Schema auslastung“); die
  Kalkulations-`SCHEMA_VERSION` zählt mit, wenn die Kalkulation die Tabellen anlegt.
- Migration (Paket 7): vorhandene SQLite-Datei bzw. `Auslastung_PG` → Schema `auslastung` mit dem Muster aus
  `speicher.umstellen` (geprüfte Sicherung, Kopie, Zeile-für-Zeile-Vergleich, alte Datei bleibt als
  `Auslastung_SQLite_bis_<Datum>.db`, Rückweg `zurueck`). Keine Daten werden gelöscht oder umgedeutet.
- Mehrbenutzer: bestehender Konfliktschutz (`auftrag_stand` + `Konflikt`) bleibt; in PostgreSQL zusätzlich
  Spalte `revision` je Auftrag (UPDATE … WHERE revision = alt) statt Zeitstempelvergleich; Protokoll bleibt.
- Aktualisierung zwischen Varianten: beide lesen denselben Bestand; `stand()` (Änderungsstand) löst das Neuladen aus
  wie heute zwischen zwei Plätzen.
- Verbindungsverlust: Speichern meldet nur nach COMMIT Erfolg (heute schon kurze Transaktionen); im Serverbetrieb
  greift der Verbindungswächter der Kalkulation (`verbindung_waechter`), im Notbetrieb gilt dessen Konfliktregel.

## 5. Rechte (D-3)

Heute zwei Systeme (Paket 1, H3). Ziel: eine Prüfung `rl_auslastung.rechte.darf(recht)` mit zwei Quellen, aber
gleicher Auswertung:

- Ist das Zugangssystem der Kalkulation aktiv (Anmeldung, Einzelrechte, im Serverbetrieb serverseitig per
  `server_rechte`), gelten neue Einzelrechte `auslastung_ansehen`, `auslastung_melden`, `auslastung_planen`,
  `auslastung_einstellungen` – in beiden Hüllen, weil auch die eigenständige Auslastung sich dann am Zugangssystem
  anmeldet.
- Ohne Zugangssystem gilt die bestehende Tabelle `benutzer` der Auslastung (Rollen Verwaltung/Planung/Werkstatt/
  Nur lesen) unverändert weiter, ebenfalls in beiden Hüllen.
- Abbildung der Rollen auf Einzelrechte ist fest (Verwaltung = alle vier, Planung = ansehen/melden/planen,
  Werkstatt = ansehen/melden, Nur lesen = ansehen). Keine Erweiterung bestehender Rechte.
- Modulaktivierung (`funktionen.an("funktion_auslastung")` inkl. Lizenzmodul) und Benutzerrecht sind zwei getrennte
  Prüfungen; beide sitzen zusätzlich an der Einstiegsfunktion des Moduls (direkte Aufrufe, Kürzel).

## 6. Verbindung Kalkulation ↔ Auslastung (Prozess, D-4)

```text
 Angebot beauftragt ──► Übergabe-Dienst (Kern: schnittstelle.uebernehmen)
   │                      integriert, gleiche DB: direkt in einer Transaktion  ─┐
   │                      getrennte Installation: Datei Format 2 wie heute      ├─► Auftrag in auslastung.auftraege
   │                      Doppelte Übergabe: Schlüssel Auftragsnummer +          │   (Werkstattdaten bleiben, F2a)
   │                      Freigabe + Inhalts-Hash (heute schon)                 ─┘
 Änderung (Menge, Termin, Freigabe) ─► dieselbe Übergabe, nur bei geändertem Inhalt
 Storno ─► Papierkorb der Auslastung; gelaufene Zeiten bleiben, nur Meldung
 Rückmeldung ◄── Ist-Zeiten, Status läuft/fertig, frühester Fertig-Tag, freie Kapazität
               integriert: Lesefunktion des Kerns statt Rueckmeldung.csv; getrennt: Datei wie heute
```

- Sichtbar für die Planung wird ein Auftrag weiterhin **automatisch beim Beauftragen** (F1a, 11.11.2026).
- Die Auslastung ändert in der Kalkulation nichts: keine Preise, keine Neuberechnung, keine Freigaben, keine STEP-
  oder Maschinendaten. Rückmeldungen sind nur Anzeigen bzw. Vorschläge (Nachkalkulation, Terminvorschlag), wie heute.
- Neu ist nur der direkte Weg ohne Datei, wenn beide am selben Datenbestand hängen. Das Dateiformat 2 bleibt für
  getrennte Installationen und als Prüfweg im Test (gleiches Ergebnis direkt und per Datei).
- Kapazität für den Terminvorschlag der Kalkulation (D-6): Empfehlung, bei aktivem Modul die Kapazität des Kerns
  (Schichten, Ausnahmen, Wartung) zu verwenden; vorher Befund mit Beispiel vorlegen, weil sich Termine ändern können.

## 7. Versions-, Build- und Update-Konzept (Paket 3 vorbereitet)

### 7.1 Versionen

- **Auslastungsmodul-Version** = `rl_auslastung.VERSION` (Reihe 3.x bleibt, Empfehlung D-5). Sie gilt für beide
  Hüllen; es gibt keine zweite Nummer für den Kern.
- **Produktversion Kalkulation** = `rohrlaser.VERSION` (0.9.x, E-03).
- Regel: Jede PR, die `programm/rl_auslastung` ändert, zählt die Modulversion hoch (wie die Versionsregel der
  Kalkulation: direkt vor dem Merge `main` + 1) und ändert damit beide Varianten gleichzeitig.

### 7.2 Manifest (beim Build erzeugt, nie von Hand)

`versionsmanifest.json` neben beiden `.exe` und in beiden `.rlupdate`:

```json
{"produkt": "0.9.6xx", "auslastung": "3.16.0", "commit": "<git sha>", "build": "<run_id>-<run_number>",
 "schema_kalkulation": 1xx, "schema_auslastung": 23, "kompatibel_auslastung_db": [23, 23]}
```

Erzeugt von `programm/rohrlaser/versionsmanifest.py` (Paket 3) aus `git rev-parse HEAD`, den beiden `VERSION`-Konstanten
und den Schema-Konstanten. Anzeige: Kalkulation (Info/Update-Center) „Auslastung 3.16.0 · Commit abc1234“,
eigenständige Auslastung (Titel/Hilfe) „Auslastung 3.16.0 · Commit abc1234“.

### 7.3 Ein Release-Lauf

Empfehlung D-7: `paket.yml` baut im selben Lauf aus demselben Commit beide Programme:

1. Tests: Kern (`test_rl_auslastung.py` u. a.), Kalkulation, neu `test_auslastung_gleichheit.py`.
2. Build Kalkulation (enthält `rl_auslastung` als gemeinsamen Kern) und Build Auslastung (`auslastung.spec`).
3. Smoke-Tests: `Rohrlaser-Auslastung.exe --selbsttest`, `--selbsttest-pg`; Kalkulation öffnet das Modul im
   Selbsttest.
4. Manifest prüfen: in beiden Paketen gleiche `auslastung`-Version und gleicher Commit, sonst Abbruch.
5. Beide `.rlupdate` signieren (Signatur-Kontexte bleiben getrennt, damit kein Paket im falschen Programm gilt).
6. Testkanal `update-test` mit beiden Dateien, dann Patricks Freigabe im Environment `produktiv` (E-04).

`auslastung.yml` bleibt nur als Probe-Lauf von Zweigen (ohne Veröffentlichung), bis der gemeinsame Lauf stabil ist.

### 7.4 CI-Prüfplan (laufen im Pflichtcheck `tests`)

| Prüfung | Wie |
|---|---|
| Kern nur einmal vorhanden | Test sucht nach Kopien von Kern-Funktionen außerhalb `rl_auslastung` (z. B. zweite `ZiehTafel`, zweites `rechnung.planen`) |
| Kalkulation bindet den Kern nur über `auslastung_modul.py` und erst beim Öffnen | Importtest: nach dem Start der Kalkulation ist `rl_auslastung` nicht geladen |
| Eigenständige Hülle zieht keine Kalkulationsmodule | Test R6 (Positivliste) bleibt |
| Funktionsgleichheit | gleiche Testdaten → `rechnung.rechnen`, `zahlen`, `warnungen.liste`, `freie_kapazitaet` in beiden Hüllen bitgleich |
| Manifest | Werte aus dem Quellstand, nicht von Hand; Abweichung = rot |
| Unsichtbarkeit | Rundgang M1 aus #787 mit `funktion_auslastung = nein` |

### 7.5 Update und Rollback

- Kalkulation: der Kern kommt mit dem normalen `Rohrlaser-Update.rlupdate` (gleiche Dateiliste, gleiche
  Signaturprüfung, Journal und Zurückstellen aus `rohrlaser.update`).
- Eigenständige Auslastung: weiter eigenes `Rohrlaser-Auslastung-Update.rlupdate`, aber aus demselben Lauf.
- Gemischte Stände: Die Datenbank trägt `schema_auslastung`; ein Programm mit kleinerem Stand öffnet nur lesend
  (heute bricht es ab, `daten.py:451`) und nennt die nötige Version. Eine Schema-Hebung führt nur der Server-Update-
  Weg bzw. der Hauptadmin aus, mit Pflichtsicherung (wie beim Server-Fernupdate der Kalkulation).
- Rollback: Programm über das vorige `.rlupdate`; Daten über die Pflichtsicherung vor der Schema-Hebung.
- Unverändert: keine Verbindung nach außen, keine Online-Prüfung, nur signierte `.rlupdate`.

## 8. Entscheidungen für Patrick

| # | Frage | Empfehlung | Auswirkung |
|---|---|---|---|
| D-1 | Wo liegen die Auslastungsdaten künftig? | **a)** Schema `auslastung` in der PostgreSQL der Kalkulation; Mehrplatz nur im Serverbetrieb. b) eigene SQLite-Datei im Netzordner bleibt (Variante A) | a erfüllt „ein Datenbestand“, E-07 und Notbetrieb; Werkstatt-PCs brauchen dann Serverzugang |
| D-2 | Was passiert mit der Seite *Fertigung → Auslastung* der Kalkulation? | **a)** geht im Modul auf (Prognose aus verschickten Angeboten wird eine Sicht des Kerns). b) bleibt parallel | b ließe zwei Plantafeln mit verschiedenen Zahlen bestehen |
| D-3 | Rechte | **a)** eine Prüfung im Kern: Zugangssystem der Kalkulation, wenn aktiv, sonst Rollen der Auslastung (feste Abbildung) | keine Rechte werden erweitert |
| D-4 | Übergabe Kalkulation → Auslastung | **a)** weiter automatisch beim Beauftragen; bei gleichem Datenbestand direkt, sonst Datei Format 2 | Prozess bleibt für die Mitarbeiter gleich |
| D-5 | Versionsnummer des Kerns | **a)** Reihe 3.x bleibt als Auslastungsmodul-Version, sichtbar in beiden Programmen | kein Bruch für vorhandene Installationen |
| D-6 | Terminvorschlag der Kalkulation | **a)** nutzt bei aktivem Modul die Kapazität des Kerns, erst nach Befund mit Beispielen | Termine können sich ändern, darum vorher Befund |
| D-7 | Release | **a)** beide Programme im Sammel-Release `paket.yml` (Testkanal, `produktiv`) | `auslastung.yml` nur noch Probe |

Zusätzlich zu bestätigen: **E-14** „Auslastung und Kalkulation teilen den Auslastungskern“ ersetzt die Regel vom
11.11.2026 („kein gemeinsamer Code außer Rechenkern“, Test R6) – wird nach Freigabe in
`docs/entscheidungen/README.md` und `AGENTS.md` eingetragen.

Offene Fragen an Patrick (Auswirkung in Klammern):

1. Läuft der Betrieb im Serverbetrieb oder im Einzelplatzbetrieb, und an wie vielen PCs wird die Auslastung heute
   benutzt? (entscheidet, ob D-1 a sofort geht oder ein Übergang für Werkstatt-PCs nötig ist)
2. Liegt die Auslastungsdatei heute im Netzordner? (Migrationsweg Paket 7)
3. Sollen Werkstatt-PCs mit Lizenz „Nur Auslastung“ künftig ein eigenes Server-Login bekommen? (Rechte am Server)

## 9. Migrations- und Einführungsplan (Pakete 3 bis 9)

Jedes Paket ein eigener Entwurfs-PR, Merge je PR nur nach Freigabe.

| Paket | Inhalt | Verhalten für Benutzer | Version |
|---|---|---|---|
| 3 | Manifest-Werkzeug, Versionsanzeige, CI-Prüfungen (Gleichheit, Kopien, Importgrenzen); `paket.yml` baut Auslastung mit (noch ohne Veröffentlichung) | unverändert (nur Anzeige der Version) | Kalk +1, Auslastung +1 |
| 4 | Kern: `AuslastungArbeitsbereich` aus `Hauptfenster` herauslösen, `StandaloneFenster` als Rahmen, `rechte.py`; Fachlogik unverändert, alle R-Tests grün | eigenständige Auslastung sieht gleich aus | Auslastung +1 |
| 5 | Integration: `rohrlaser/auslastung_modul.py`, Seitenleisten-Eintrag „Auslastung“ (über Paket M), Lazy Load, Ladeschutz, Rechte- und Modulprüfung; **vorher** Vorher/Nachher-Konzept der 5 Ansichten (Abschnitt 9 des Auftrags) zur Designfreigabe | neues Modul in der Kalkulation (zunächst mit Daten wie D-1 entschieden) | Kalk +1 |
| 6 | Eigenständiger Start auf denselben Kern (Abschluss aus 4), Parallelbetrieb-Test | gleich | Auslastung +1 |
| 7 | Daten: Schema `auslastung` in PostgreSQL, Migration mit Sicherung/Vergleich/Rückweg, Notbetrieb-Spiegel, Konflikt-Revision; Übergabe direkt statt Datei bei gleichem Bestand | einmalige Umstellung je Standort | Schema Kalk +1, Auslastung +1 |
| 8 | Gemeinsamer Release, beide `.rlupdate`, Kompatibilitätsprüfung, Rollback-Probe | Update wie gewohnt per `.rlupdate` | – |
| 9 | Abnahme: Regression, Bilder, Performance (Startzeit Kalkulation vorher/nachher), Installations-/Admin-Doku, IT-Handbuch | – | – |

Reihenfolge-Abhängigkeit: Paket 5 nach Paket M (#787) oder mit dessen Registratur; Paket 7 nur mit Entscheidung D-1.
