# A-2026-005 Paket 1 – Bestandsaufnahme Rohrlaser-Auslastung und Kalkulation

Auftrag: [A-2026-005](../../KI_AUFTRAEGE/CLAUDE/A-2026-005_Integration_Rohrlaser-Auslastung.md) (Patrick 03.12.2026).
Stand der Prüfung: `main` = `43670a2` (Merge #766), 03.12.2026. Nur gelesen, nichts am Programm, an Daten, Schemata
oder Installationen geändert. Jede Aussage hat eine Fundstelle (Datei:Zeile oder Datei/Funktion); was nicht im
Repository prüfbar war, ist als „nicht prüfbar“ oder „laut Projektgedächtnis“ gekennzeichnet.

Zielarchitektur, Versions-, Build- und Update-Konzept: [Paket 2](A-2026-005_Paket2_Zielarchitektur_Auslastung.md).

## Kurzfassung

1. **Es gibt kein zweites Repository.** Die eigenständige Auslastung liegt im selben Repository wie die Kalkulation
   (`programm/rl_auslastung`, 17 Module, rund 15.300 Zeilen) und hat ein eigenes Release (`auslastung.yml`).
2. **Es gibt heute schon zwei Auslastungen**, nicht eine:
   - das Programm *Rohrlaser Auslastung* (Planungswerkzeug mit eigener Datenbank, Plantafel zum Ziehen, Rückmeldungen,
     Werkstatt-Ansicht, Auswertungen) und
   - die Seite *Fertigung → Auslastung* in der Kalkulation (rechnet die Auslastung lesend aus den beauftragten
     Angeboten der Kalkulationsdatenbank, mit eigenem Schichtkalender in den Einstellungen der Kalkulation).
   Beide nutzen denselben Rechenkern `rohrlaser.einlastung` und dieselbe Grafik `rohrlaser.auslastung_grafik`, aber
   **verschiedene Daten, verschiedene Kapazitätsdefinitionen und verschiedene Rechte**. Das ist genau der Zustand, den
   Abschnitt 2.2 des Auftrags ausschließt.
3. **Die Trennung war bisher gewollt** (Patrick 11.11.2026: „läuft ohne die Kalkulation“, Test R6 „kein gemeinsamer
   Code außer Rechenkern“, `auslastung_austausch.py:5`). A-2026-005 kehrt diese Entscheidung um; das muss als neue
   Entscheidung E-14 festgehalten werden.
4. Die Maschinen **T03, T11 und LT7 existieren in beiden Datenbeständen mit exakt diesen Namen**, aber mit
   unterschiedlichen Inhalten (Kalkulation: Technik und Preise; Auslastung: Stunden, Schichten, Leistung, Gruppen).
5. Größtes Integrationshindernis ist die **Datenhaltung**: Auslastung = SQLite-Datei (auch im gemeinsamen Ordner für
   mehrere Plätze) oder eigenes PostgreSQL je PC; Kalkulation = PostgreSQL je PC oder zentraler Server mit Notbetrieb.
   Die Auslastung ist heute die einzige Hauptdatenhaltung mit SQLite (Ausnahme zu E-07, laut Projektgedächtnis
   bewusst „außen vor“).
6. Der Code ist gut integrierbar: Fachlogik und Daten sind ohne Qt (`daten.py`, `rechnung.py`, `schnittstelle.py`,
   `warnungen.py`, `zusatz.py` …); gebunden an den eigenständigen Start sind nur `__main__.py`, `ort.py`,
   `lizenzen.py`, `aktualisierung*.py` und der Rahmen von `fenster.Hauptfenster` (ein `QMainWindow`).

## 1. Repository- und Versionsübersicht

| Punkt | Kalkulation | Auslastung (eigenständig) |
|---|---|---|
| Repository | `patrickbrundiers-dev/Rohrlaser-Kalkulation-` | dasselbe Repository |
| Code | `programm/rohrlaser` (709 Module, ~309.000 Zeilen), `programm/step_messung` | `programm/rl_auslastung` (17 Module, ~15.300 Zeilen) |
| Start | `programm/start.py`, `python -m rohrlaser` | `programm/start_auslastung.py`, `python -m rl_auslastung` (`__main__.py`) |
| Version im Code (`main`) | `0.9.618` (`rohrlaser/__init__.py:6`); offene PRs bis 0.9.625 | `3.15.0` (`rl_auslastung/__init__.py:9`) |
| Version online | laut Projektgedächtnis 0.9.613 (Lauf 3043) | **3.14.0** (Release `auslastung`, Lauf 41 vom 27.11.2026, Commit `ebc13dc6`); 3.15.0 (Umstellung auf nur `.rlupdate`, #752) ist gebaut, aber nicht veröffentlicht |
| Sprache / UI | Python 3.12, PySide6 (Qt 6) | dasselbe |
| Build | `rohrlaser.spec`, Cython (`kompilieren.py`), Workflow `paket.yml` (Sammel-Release, Testkanal, Environment `produktiv`) | `auslastung.spec`, Bytecode (kein Cython), Workflow `auslastung.yml` (von Hand, **ohne** Testkanal und ohne `produktiv`-Freigabe) |
| Paket | `Rohrlaser-Angebotskalkulation.zip` + Setup.exe | `Rohrlaser-Auslastung.zip` |
| Update | `Rohrlaser-Update.rlupdate` | `Rohrlaser-Auslastung-Update.rlupdate` (eigene Signatur-Domäne `KONTEXT = b"Rohrlaser-Auslastung/1\n"`, `aktualisierung.py:31`) |
| Datenbank | PostgreSQL je PC (eingebettet) oder zentraler Server (E-07, E-08) | SQLite-Datei; optional PostgreSQL je PC (`speicher.py`), nie im Netzordner |
| Schema | `SCHEMA_VERSION` in `datenbank.py` | 22 Schritte (`daten.SCHRITTE`, `SCHEMA = len(SCHRITTE)`, `daten.py:242`) |
| Tests | `tests/alle.py` | `tests/test_rl_auslastung.py` (61 Prüfgruppen R1…R43), `test_auslastung_datenspeicher.py`, `test_schnittstelle_auslastung.py`; Kalkulationsseite: `test_auslastung.py` |

Offene PRs mit Berührungspunkten: #787 (A-2026-004, Paket M „Module vollständig ausblenden“, nur Doku). Abgestimmt
mit dem Thread: zentrale Prüfung bleibt `funktionen.an(name)`, `funktion_auslastung` läuft im Rundgangtest M1 mit,
„Auslastung“ wird eigener Seitenleisten-Eintrag in der Registratur M2. Kein anderer offener PR ändert
`programm/rl_auslastung` oder die Auslastungsseiten der Kalkulation.

## 2. Funktionsinventar

### 2.1 Eigenständige Auslastung (vorhanden, mit Fundstelle)

Oberfläche: Reiter Aufträge, Auslastung, Soll und Ist, Kennzahlen, Einstellungen, Hilfe (`fenster.py:3311-3316`),
umschaltbar auf die Werkstatt-Ansicht (`fenster.py:3292`), Glocke mit Warnungen.

| Bereich | Bestand | Fundstelle |
|---|---|---|
| Maschinenverwaltung | Name, Stunden je Tag, aktiv, Reihenfolge, Sperrtage, Schichten (Schichtfolge je Woche), Leistung %, Arbeitstage, Typ, Gruppe, Ausweichmaschine | `daten.maschine_speichern`, `maschinen`, `gruppen`, `schichten*` |
| T03, T11, LT7 | beim Anlegen einer neuen Datei mit 8 h/Tag angelegt (Reihenfolge LT7, T03, T11) | `daten.py:53` |
| Kapazität / Schichten | Schichten mit Uhrzeit und Pause (Vorgabe Früh/Spät/Nacht), Samstagsstunden, Nutzungsgrad, Betriebsruhe, Feiertage je Bundesland (Vorgabe NRW), Ausnahmen je Maschine und Zeitraum, Zusatzstunden je Woche | `daten.VORGABEN` (`daten.py:28-39`), `ausnahmen`, `zusatzstunden`, `rechnung.Kalender`, `tagesstunden` |
| Wartung, Bediener | Wartung einmalig/alle X Wochen/alle X Laufstunden; Personen mit Maschinen, Urlaub/Krankheit, Einrichter | `wartungen`, `personen`, `rechnung.wartung_tage`, `Besetzung` |
| Auftragsvorrat | Auftrag: Nummer (eindeutig, Trigger), Kunde, Maschine, kalkulierte/tatsächliche Laufzeit, Liefertermin, Status, Stückzahl, Abmessung, Material da ab, Vorgänger („erst nach“), Teillieferungen, Arbeitsgänge, Zusatzfelder frei, Papierkorb 30 Tage | `daten.auftrag_speichern`, Tabellen `auftraege`, `gaenge`, `lieferungen`, `zusatzfelder/-werte` |
| Planung / Zuordnung | Einlastung je Maschine, Ziehen in der Plantafel, fester Platz, Vorrang, Maschine wechseln, Optimieren (Vorschlag, die nächsten 2 Arbeitstage eingefroren), Bündeln gleicher Abmessung, Rückgängig | `rechnung.planen`, `optimieren`, `buendel`, `daten.festlegen`, `optimierung_uebernehmen/zurueck`, `fenster.ZiehTafel`, `OptimierenDialog`, `BuendelDialog` |
| Auslastungsberechnung | Einlastung über `rohrlaser.einlastung.rechnen`, Auslastung je Zeitraum, Kennzahlenzeile, freie Kapazität, frühester Termin | `rechnung.rechnen`, `zahlen`, `freie_kapazitaet`, `KapazitaetDialog` |
| Zeit- und Terminlogik | Puffer, spätester Start, Terminrisiko ok/knapp/überschritten, Kundenpriorität A/B/C, Mindest-Restzeit bei Überlauf, Fremdarbeit mit Arbeitstagen und Abholtagen | `rechnung.kritische`, `_rest`, `fremd_tag`, `zusatz.py` |
| Status / Fortschritt | Start, Stopp mit Grund, Fertig melden (Ist-Zeit, Rüsten), Stück melden („35 von 50“), wieder öffnen, Verlauf je Auftrag | `daten.starten`, `stoppen`, `fertig_melden`, `stueck_melden`, `verlauf` |
| Filter / Ansichten | Plantafel Tag/Woche/Monat, Vollbild, Maschinengruppen-Filter, Text im Balken je Platz, Monatsplan A3 (PDF), Suche | `ZiehTafel`, `TafelVollbild`, `MonatsTafel`, `fenster` |
| Konflikt / Überlast | Glocke (Termin in Gefahr, Material fehlt, Maschine steht, Fremdarbeit, länger als kalkuliert, Wartung, Bediener fehlen, über 100 % mit Ausweich-Empfehlung), Wirkung beim Ziehen | `warnungen.liste`, `rechnung.engpaesse`, `empfehlung` |
| Was-wäre-wenn | Varianten speichern/vergleichen, ändert keine Planung | `daten.varianten`, `WasWaereWennDialog` |
| Mehrbenutzer | kurze Transaktionen, Änderungsstand (`stand()`), Konflikt beim Speichern statt stillem Überschreiben (`auftrag_stand`, `Konflikt`) | `daten.py`, Plan 3.4 (#487) |
| Benutzer / Rechte | eigene Tabelle `benutzer` (Windows-Anmeldename), Rollen Verwaltung, Planung, Werkstatt, Nur lesen; Rechte `einstellungen`, `auftraege`, `melden` | `daten.ROLLEN`, `RECHTE` (`daten.py:248-251`), `rolle`, `darf` |
| Historie | Protokoll (Maschinen, Wartung, Bediener, Benutzer, Einstellungen), Verlauf je Auftrag | Tabellen `protokoll`, `verlauf`, `ProtokollDialog` |
| Import / Export | CSV/XLSX/Einfügen aus Excel, Schnelleingabe („A-2701 LT7 3:30 25.11. Kunde“), Übergabedateien der Kalkulation (Format 2), Rückmeldung.csv, Excel-Export | `austausch.py`, `schnittstelle.py`, `xlsx.py` |
| Berichte | Soll/Ist, Auswertung und Maschinenvergleich je Tag/Woche/Monat, Produktivität, Termintreue, Materialbedarf je Woche | `rechnung.auswertung`, `kennzahlen`, `soll_ist`, `materialbedarf` |
| Einstellungen | Funktionen ein/aus innerhalb der Auslastung (Material, Teillieferungen, Arbeitsgänge, Werkstatt-Ansicht, Zusatzschritte) | `daten.funktion`, `funktion_setzen` |
| Lizenz | Kalkulations-Lizenz gilt mit; eigene Lizenzart „auslastung“ (Nur Auslastung); ohne Lizenz nur ansehen; Hauptadmin | `lizenzen.py` |
| Datenbank / Sync | SQLite-Datei (Ort über `Auslastung.ini`/`RLA_DATENBANK`, auch Netzordner), Sicherungen (10), Umstellen auf PostgreSQL je PC und zurück (nur Hauptadmin, nicht im Netz) | `ort.py`, `speicher.py`, `daten.sichern` |
| Update | nur `.rlupdate`, Signatur mit eigenem Kontext, Austausch mit Journal | `aktualisierung.py` |

### 2.2 Auslastung innerhalb der Kalkulation (vorhanden)

| Bestand | Fundstelle |
|---|---|
| Seite Fertigung → Auslastung und Datei → Maschinenauslastung (dieselbe Ansicht als Fenster) | `fertigung_seite.py:128-138`, `auslastung_dialog.py`, `fenster.py:5853` |
| Wochenbalken je Maschine, Sichten „eingelastet“ und „Terminwoche“, lesende Plantafel, Zahlentabelle, Doppelklick öffnet das Angebot | `auslastung_ansicht.py` |
| Bedarf aus beauftragten Angeboten (Laserzeit der Kalkulation, Maschine je Position), gemeldete Teile ziehen ab, **verschickte Angebote gewichtet mit Trefferquote** | `auslastung.py` (Docstring) |
| Kapazität aus Einstellungen der Kalkulation: `schicht_stunden` (je Maschine oder global), `schicht_samstag`, `schicht_verfuegbar`, `betriebsruhe`, Feiertage `versand_bundesland`, Sperrtage je Maschine | `auslastung.py:13-17` |
| Was-wäre-wenn (nur Anzeige) | `einlastung.py`, `auslastung_ansicht.py` |
| Startseiten-Kachel Auslastung | `fenster.py:2885`, `auslastung_laden` 3272 |
| Liefertermin-Vorschlag nach freier Kapazität („Termin prüfen …“) | `terminplan.py`, `angebot_oben.py:1404` |
| Übergabe an die Auslastung (Format 2, automatisch beim Beauftragen, Storno), Rückmeldung lesen (Ist-Zeiten, Kapazität, frühester Fertig-Tag, Ist-Stangen) | `auslastung_austausch.py` |
| Schalter `funktion_auslastung`, Lizenzmodul `auslastung` | `funktionen.py:56`, `module.py:30` |

### 2.3 Nicht vorhanden (nur als Zukunftsthema)

Keine zentrale Datenbank für die Auslastung im Serverbetrieb; keine gemeinsame Rechteverwaltung; kein Notbetrieb
für die Auslastung; kein gemeinsamer Release; keine Anzeige der Auslastungsversion in der Kalkulation; kein
Format 3 (Ereigniszeilen, laut Projektgedächtnis nicht freigegeben); keine automatische Rückmeldung in die
Kalkulation außer über `Rueckmeldung.csv`.

## 3. Architektur heute

```text
 Kalkulation (Rohrlaser-Angebotskalkulation.exe)                 Rohrlaser-Auslastung.exe
 ┌─────────────────────────────────────────────┐                ┌──────────────────────────────────────┐
 │ Fertigung → Auslastung (lesend)              │                │ Hauptfenster (QMainWindow)           │
 │  auslastung_ansicht ─ auslastung.py          │                │  fenster.py (7.889 Zeilen)           │
 │  terminplan, Startseiten-Kachel              │                │  rechnung.py ─ warnungen ─ zusatz    │
 │          │                                   │                │          │                           │
 │          ▼  gemeinsam genutzt (aus rohrlaser) ◄───────────────┤  einlastung, wochen, feiertage,      │
 │  einlastung · wochen · feiertage ·           │   import       │  auslastung_grafik, stil, lizenz,    │
 │  auslastung_grafik · stil · lizenz · update  │                │  update, db_verbindung, datenspeicher│
 │          │                                   │                │          │                           │
 │  auslastung_austausch (Format 2) ──CSV──► Ordner „Auslastung“ ──► schnittstelle/austausch            │
 │                                  ◄── Rueckmeldung.csv ◄──────────────────┘                           │
 │          │                                   │                │          │                           │
 │  PostgreSQL je PC / zentraler Server         │                │  SQLite-Datei (lokal oder Netzordner)│
 │  (Tabellen angebote, maschinen, …)           │                │  oder PostgreSQL je PC (Auslastung_PG)│
 └─────────────────────────────────────────────┘                └──────────────────────────────────────┘
```

Gemeinsam ist heute nur Code aus `rohrlaser` (Rechenkern, Grafik, Lizenz, Update, Datenbankschicht); die Grenze
erzwingen Test R6 (`tests/test_rl_auslastung.py`, Abschnitt R6 ab Zeile 2126) und die Positivliste in `auslastung.spec`.

## 4. Datenfluss heute

```text
 Angebot beauftragt / geändert / storniert
        │ automatisch (F1a), nur bei geändertem Inhalt (Hash in Einstellung auslastung_export_stand)
        ▼
 Auftrag-<Nr>-<Zeit>.csv  (Format 2: Position, Zusatzarbeit, Stangen, Storno)
        │ Auslastung liest beim Laden neue Dateien (austausch.neue_dateien), höchste Freigabe gewinnt
        ▼
 Auslastungs-DB: Auftrag anlegen/aktualisieren; Werkstattdaten (Maschine eingeplant, gelaufen, Start,
                 fertig gemeldet, fester Platz, Reihenfolge) bleiben (F2a); Storno → Papierkorb
        │ Werkstatt plant, meldet Start/Stopp/Fertig/Stück
        ▼
 Rueckmeldung.csv  (Ist-Zeiten je Auftrag/Arbeitsgang, freie Kapazität je Maschine/Woche,
                    frühester Fertig-Tag für 1/4/8/16 h, Ist-Stangen)
        │ Kalkulation liest: Nachkalkulation (Ist-Laserzeit ohne Scans), Liefertermin-Vorschlag
        ▼      (termin_aus_auslastung), Ist-Stangen
 Kalkulation
```

Schlüssel: Auftragsnummer (`auftraege.nummer` UNIQUE + Trigger), Teilaufträge je Maschine als
„<Nummer> @ <Maschine>“ (`auslastung_austausch.py:42`, `teil_nummer`). Eine Angebots-ID der Kalkulation steht nur in
der Exportliste der Kalkulation (`auslastung_export_stand`), nicht in der Auslastung.

## 5. Datenmodell und Schlüssel

| Auslastung (Tabelle) | Schlüssel | Bezug |
|---|---|---|
| `maschinen` | `id`, `name` UNIQUE | Name = Maschinen-ID der Kalkulation (T03, T11, LT7); keine technische Verknüpfung |
| `auftraege` | `id`, `nummer` UNIQUE (Trigger `auftrag_nummer_neu/aendern`) | Auftragsnummer aus der Kalkulation; `maschine` als Text |
| `gaenge`, `lieferungen`, `stopps`, `verlauf`, `stangenbedarf`, `zusatzwerte` | `auftrag_id` | Kinder des Auftrags |
| `ausnahmen`, `wartungen` | `maschine` als Text | Kapazität |
| `personen`, `benutzer`, `protokoll`, `einstellungen`, `richtzeiten`, `vorlagen`, `zusatzfelder` | eigene IDs/Namen | Stammdaten der Auslastung |

Zeiten: Laufzeiten in ganzen Minuten, Tage als ISO-Text, Zeitstempel lokal ohne Zeitzone (`daten._jetzt`).
Revision je Eintrag: `auftraege.geaendert` + `auftrag_stand` (Vergleich beim Speichern). Fremdschlüssel sind nicht
deklariert (Beziehungen über `auftrag_id` und Maschinenname als Text).

Kalkulation (Ausschnitt): Tabelle `maschinen` mit ID T03/T11/LT7 und technischen Werten (`stammdaten.py:3016-3020`),
Angebote mit Maschine je Position (MACH-006), Auftragsstatus (`auftraege.py`), Kapazitätseinstellungen siehe 2.2.

## 6. Wiederverwendbare Komponenten

| Komponente | Qt | an den Einzelstart gebunden | wiederverwendbar |
|---|---|---|---|
| `daten.py`, `rechnung.py`, `schnittstelle.py`, `austausch.py`, `warnungen.py`, `zusatz.py`, `laufzeit.py`, `xlsx.py` | nein | nein (Pfad der Datei kommt von außen) | ja, unverändert |
| `fenster.py`: Dialoge, `ZiehTafel`, `MonatsTafel` …, Seiten `_seite_*` | ja | nur der Rahmen `Hauptfenster(QMainWindow)`: Titel, Menü, Updater, Lizenzhinweis, Werkstatt-Umschalter | ja, nach Herauslösen eines Arbeitsbereichs (Paket 4) |
| `speicher.py` | nein | teilweise (Merkdatei neben der Datei, eigener PG-Ordner `Auslastung_PG`) | ersetzt durch die Datenbankschicht der Kalkulation (Paket 7) |
| `ort.py`, `__main__.py`, `aktualisierung*.py`, `lizenzen.py` | teils | ja | bleiben Teil der eigenständigen Starthülle |
| `rohrlaser.einlastung`, `wochen`, `feiertage`, `auslastung_grafik` | teils | nein | schon gemeinsam |

## 7. Integrationshindernisse

| # | Hindernis | Beleg | Folge |
|---|---|---|---|
| H1 | Zwei Datenbestände (Auslastungs-DB vs. Angebote der Kalkulation) für „die Auslastung“ | 2.1/2.2 | Seite der Kalkulation und Programm zeigen verschiedene Belegungen |
| H2 | Zwei Kapazitätsdefinitionen (Einstellungen der Kalkulation vs. Schichten/Ausnahmen/Wartung/Bediener der Auslastung) | `auslastung.py:13-17` vs. `daten.VORGABEN` | Terminvorschlag der Kalkulation rechnet mit anderer Kapazität als die Planung |
| H3 | Zwei Rechtesysteme (Rollen/Zugangssystem der Kalkulation vs. `benutzer`-Tabelle der Auslastung mit Windows-Anmeldenamen) | `rollen.py`, `zugang_rechte.py`, `server_rechte.py` vs. `daten.ROLLEN` | Abschnitt 4.3 verlangt eine Auswertung |
| H4 | Datenhaltung SQLite im Netzordner (Mehrplatz) – E-07 erlaubt SQLite nur als Austauschformat; PostgreSQL je PC lässt sich nicht von mehreren PCs teilen | `speicher.py:9-13` | Gemeinsamer Datenbestand nur über den zentralen Server sauber lösbar |
| H5 | Getrennte Releases und Updates, verschiedene Signatur-Kontexte; Auslastung ohne Testkanal/`produktiv` | `auslastung.yml`, `aktualisierung.py:31` | Stände können auseinanderlaufen (heute: online 3.14.0, Code 3.15.0) |
| H6 | Testregel R6 und Kommentar „kein gemeinsamer Code“ | `test_rl_auslastung.py:2126`, `auslastung_austausch.py:5` | muss mit E-14 ersetzt werden |
| H7 | `Hauptfenster` ist ein `QMainWindow` mit eigenem Updater, Lizenz- und Platzlogik | `fenster.py:3273-3300` | vor dem Einbetten Arbeitsbereich herauslösen |
| H8 | Einige Kalkulationsmodule sind im Auslastungspaket bewusst ausgeschlossen (`auslastung.spec` `excludes`) | `auslastung.spec` | die Kalkulation darf die Auslastung einbinden, nicht umgekehrt |
| H9 | Schema-Hebung durch einen neueren Platz sperrt ältere Plätze (`stand > SCHEMA` → Fehler) | `daten.py:451-453` | gemischte Stände müssen im Release ausgeschlossen werden |
| H10 | Auftrag ↔ Angebot nur über die Auftragsnummer, keine Angebots-ID in der Auslastung | `auslastung_austausch.py:109` | Rückmeldung in die Kalkulation über Nummer, Umbenennung riskant |

## 8. Risiken

| Risiko | Wirkung | Gegenmittel (Paket 2) |
|---|---|---|
| Datenmigration SQLite → PostgreSQL verliert oder verdoppelt Planungsdaten | hoch | Muster aus `speicher.umstellen` (Sicherung, Zeile-für-Zeile-Vergleich, Rückweg), Probelauf mit Kopie |
| Mischbetrieb alter Auslastung 3.14 (SQLite) und neuer Stand auf derselben Datei | hoch | Kompatibilitätsbereich im Manifest, alte Stände nur lesend, Umstellung je Standort an einem Termin |
| Werkstattplätze ohne Kalkulation verlieren den Zugriff (heute SQLite im Netzordner) | hoch | Mehrplatz nur im Serverbetrieb; Übergang klären (Frage D-1) |
| Terminvorschlag der Kalkulation ändert sich, wenn er die Kapazität der Auslastung nutzt | mittel | als Befund mit Beispiel vorlegen, Umschaltung nur nach Freigabe (D-6) |
| Startzeit der Kalkulation steigt | mittel | Modul erst beim Öffnen laden (wie heute `auslastung_ansicht` in `fertigung_seite`) |
| Fehler im Modul reißt die Kalkulation mit | mittel | Ladeschutz mit Meldung, Absturz-Isolierung wie bei der Startseiten-Kachel (`fenster.py:3274-3280`) |
| Zwei Plantafeln/Ansichten bleiben parallel bestehen | mittel | Kalkulationsseite durch das Modul ersetzen (D-2) |

## 9. Was nicht geprüft werden konnte

- Wie viele Plätze die Auslastung heute nutzen und ob die Datei im Netzordner liegt (keine Produktivdaten im Repo).
- Ob Patricks Betrieb im Serverbetrieb (zentraler Server) oder im Einzelplatzbetrieb läuft.
- Tatsächliche Werte von Schichten, Leistung und Kapazität für T03/T11/LT7 in den Produktivdaten (im Code nur die
  Startwerte 8 h/Tag).

## 10. Bestandstests (tatsächliches Ergebnis)

Siehe PR-Beschreibung: Lauf von `tests/alle.py --nur auslastung` im Cloud-Container auf diesem Stand.
