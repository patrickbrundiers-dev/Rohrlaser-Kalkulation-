# C-2026-008 Befundregister

Auftrag: [C-2026-008 Gesamtprüfung](../../KI_AUFTRAEGE/CLAUDE/C-2026-008_Gesamtpruefung_Arbeitsauftrag.md) ·
Bericht: [C-2026-008_Gesamtpruefung.md](C-2026-008_Gesamtpruefung.md) · Plan: [C-2026-008_Massnahmenplan.md](C-2026-008_Massnahmenplan.md)

Prüfstand: `main` 7a8745bd (Merge #856), Version 0.9.680, Schema 113, Prüftag 08.12.2026, Linux-Container mit 4 Kernen,
Python 3.13, PySide6 6.12, PostgreSQL 16. Nur Phase 0: es wurde **kein Produktivcode geändert**.

Einordnung je Befund: **bestätigt** (im Code eindeutig belegt), **reproduziert** (mit Probe/Test nachgestellt),
**begründeter Verdacht** (Code spricht dafür, Nachweis fehlt), **Architekturproblem**, **fehlender Test**, **Verbesserung**.
Prioritäten: P0 sofort (Datenverlust/falsche Preise ohne Hinweis im Normalfall), P1 vor dem nächsten Sammel-Update,
P2 geplant, P3 bei Gelegenheit.

Bereits behobene Befunde aus A-2026-008 (SYS-001…024), A-2026-009 (A9-01…16) und A-2026-010 werden **nicht** erneut
als offen gemeldet. Nachgeprüft: SYS-001 (Mitarbeiterrechte am Server) für die Systemtabellen behoben, für
Positionen/Angebote **nicht** (C8-17, nach Korrektur der Probe auf Copilot-Review); SYS-005 (Netzschutz) wirksam;
E-1 (doppelte Angebotsnummern) bei 25 Benutzern 0 Doppelte.

## Übersicht

| ID | Prio | Einordnung | Bereich | Kurzbeschreibung | Überschneidung |
|---|---|---|---|---|---|
| C8-01 | P1 | reproduziert | Ausgabe/ERP | CSV/ERP-Export mit „Satz als Zeile“ verliert Einmal- und Mindermengenbeträge (bis −3.738 €) | – |
| C8-02 | P2 | reproduziert | Ausgabe/ERP | CSV-Stückpreise ≠ PDF bei Einmal-/Mindermengenzeile, Cent-Abweichungen | – |
| C8-03 | P2 | reproduziert | Kalkulation/PDF | Satz mit ungleicher Satzanzahl: PDF-Netto ≠ Kopf/Kalkulation (2.313 € statt 1.738 €) | – |
| C8-04 | P1 | reproduziert | Tests/CI | `test_automationen.py` rot seit 07.12. (feste „KW 49/2026“) – blockiert die CI aller PRs | wie #848 |
| C8-05 | P2 | reproduziert (Messebene) | STEP | Datei ohne Körper / beschädigte Datei: rc 0, 0 Körper, kein Fehlertext | – |
| C8-06 | P3 | bestätigt + gemessen | Datenbank/Last | A10-01: neues Angebot bei 25 Benutzern Median 2,72 s, P95 5,29 s | A-2026-010 offen |
| C8-07 | P3 | reproduziert (Funktion), latent | Kalkulation | Alternativzeile in der Liste senkt Material der Hauptpositionen | C-2026-007 |
| C8-08 | P3 | bestätigt | Staffeln | Stufenfenster speichert ohne Versionsprüfung und nicht atomar (Rest A9-07) | C-2026-005 |
| C8-09 | P3 | Architekturproblem | Datenbank | Optimistische Sperre nur in 2 Schreibpfaden | – |
| C8-10 | P3 | Architekturproblem | Fehlerbehandlung | 61× `except Exception: pass`, 54× `suppress(Exception)` | – |
| C8-11 | P3 | bestätigt | Doku/Regeln | AGENTS.md verlangt `zugang_daten.SCHEMA` mitzuzählen – würde Migration erneut auslösen | – |
| C8-12 | P3 | fehlender Test | Prüfwerkzeuge | A-2026-008-Proben liefern Scheinbefunde (leere Tabellen) bzw. sind veraltet | #799 |
| C8-13 | P3 | fehlender Test | Nesting/Staffeln | `optimierung.pruefe` und Staffel-Gegenprobe nutzen denselben Rechenkern | – |
| C8-14 | P3 | reproduziert (lokal) | Tests | `test_blech_zeichnen.py` hängt an Pixelmaßstab (57 statt 55 mm) | – |
| C8-15 | P3 | begründeter Verdacht | Tests | Instabil unter Parallellast: `test_satz3d.py` (rc −11), `test_rl_auslastung.py` | – |
| C8-17 | P2 | reproduziert | Server-Rechte | Rest von SYS-001: Login „Bearbeiten“ ohne Einzelrechte löscht per direkter SQL alle Positionen (auch TRUNCATE) und ändert alle Angebote | A-2026-008 SYS-001 (3) |
| C8-16 | P3 | Verbesserung | Messung/Doku | Rechen-Baseline „Staffeln“ nach C-2026-005 nicht mehr bitgleich vergleichbar; Container-Pakete für GL-Tests undokumentiert | – |

Kein P0. Keine Hinweise auf falsche Kalkulationsformeln im Normalfall: Kostenerhaltung (40 Fälle), Nesting
(2.000 Zufallsfälle, 221.671 Teile) und STEP-Messwerte (3 Formate × 3 Einheiten, mit 45°-Gehrung und Bohrung,
Programmvorgaben) ohne Befund.

---

## C8-01 · P1 · reproduziert – CSV/ERP-Export mit „Satz als Zeile“ verliert Einmal- und Mindermengenbeträge

- **Datei/Zeile:** `programm/rohrlaser/export.py` Zeile 362 (`saetze_zusammenfassen`), `export.py:189` (`kopf_zeile`);
  Vergleich `programm/rohrlaser/ausgabe.py` Zeile 341 (`angebot`), `ausgabe.py:297` (`einmal_abziehen`).
- **Funktion:** CSV-/ERP-Export (`export.daten`) eines Angebots mit zusammengefassten Sätzen.
- **Beschreibung:** Ist „Rüsten/Programmierung als eigene Zeile“ (`einmal_zeile`) oder „Mindermengenzuschlag als
  Zeile“ (`mindermenge_zeile`) aktiv **und** wird ein Satz als eine Zeile exportiert, fehlen diese Zusatzbeträge in den
  Positionszeilen des CSV. Der Kopf („Preis“) zeigt dagegen das volle PDF-Netto.
- **Ursache:** `saetze_zusammenfassen` übernimmt den Satzpreis aus dem PDF-Stückpreis (ohne Einmalanteil), die
  Zusatzzeilen vom Typ „einmal“/„mindermenge“ werden beim Zusammenfassen nicht mit ausgegeben.
- **Voraussetzungen:** Angebot mit Satz, Einstellung Satz als Zeile, `einmal_zeile` oder `mindermenge_zeile` an.
- **Schritte:** `python3 C-2026-008_proben/kanal_vergleich.py <repo>` (Beispielangebot `tests/beispiel_angebot.py`).
- **Ist:** `einmal_zeile`: PDF 1.224,36 €, CSV-Kopf 1.224,36 €, Summe CSV-Positionen 1.108,84 € (−115,52 €).
  `mindermenge_zeile`: PDF 8.163,24 €, Summe CSV-Positionen 4.424,88 € (−3.738,36 €).
- **Soll:** Summe der CSV-Positionszeilen = PDF-Netto = CSV-Kopf (auf den Cent).
- **Auswirkungen:** Im ERP angelegter Auftrag zu niedrig; Rüst-/Mindermengenkosten gehen verloren, wenn das ERP
  die Zeilen summiert. Kein Hinweis im Programm.
- **Vorhandene Tests:** `tests/test_csv_export.py` prüft den Standardfall (Abweichung 0 – bestätigt).
- **Fehlende Tests:** Kanalvergleich PDF ↔ CSV für alle Ausgabeoptionen × Satz als Zeile.
- **Korrektur (Vorschlag):** Einmal-/Mindermengenzeilen im Satzexport als eigene Zeilen ausgeben oder in den Satzpreis
  einrechnen – genau wie im PDF; dazu Kanalvergleich als Regressionstest.
- **Risiko der Korrektur:** mittel – ERP-Import (PPEASE) erwartet ein festes Format; Format vorher mit Patrick klären.
- **Abnahmekriterien:** Kanalvergleich für alle 6 Optionen × mit/ohne Satzzeile: Abweichung 0,00 €; bestehende
  Export-Tests grün.

## C8-02 · P2 · reproduziert – CSV-Stückpreise ≠ PDF bei Einmal-/Mindermengenzeile

- **Datei/Zeile:** `programm/rohrlaser/export.py` Zeile 156 (`_stueckpreis`) gegen `ausgabe.py:347` (`preis` in `angebot`).
- **Funktion:** Stückpreis je Position im CSV.
- **Beschreibung:** `_stueckpreis` dupliziert die PDF-Preislogik, berücksichtigt aber weder `einmal_zeile` noch
  `mindermenge_zeile` (im PDF werden diese Anteile aus dem Stückpreis herausgezogen).
- **Ursache:** doppelte Preislogik in zwei Modulen.
- **Voraussetzungen:** `einmal_zeile` oder `mindermenge_zeile` an (auch ohne Satz).
- **Schritte:** wie C8-01, Fälle „ohne Satzzeile“ und „Mindestpreis“.
- **Ist:** Stückpreis z. B. PDF 6,64 € gegen CSV 44,29 €; Summenabweichung +0,28 € (einmal), −0,60 € (mindermenge),
  −0,24 € (Mindestpreis).
- **Soll:** CSV-Stückpreis = PDF-Stückpreis; Summen centgenau gleich.
- **Auswirkungen:** Auftragsbestätigung im ERP zeigt andere Stückpreise als das Angebot; Rückfragen beim Kunden.
- **Vorhandene Tests:** Standardfall. **Fehlende Tests:** Stückpreis-Gleichheit je Option.
- **Korrektur:** `export` nutzt dieselbe Funktion wie `ausgabe.angebot` (eine Quelle), statt eigener Kopie.
- **Risiko:** gering bis mittel (nur Export). **Abnahme:** Kanalvergleich Stückpreise und Summen identisch.

## C8-03 · P2 · reproduziert – Satz mit ungleicher Satzanzahl: PDF-Netto ≠ Kalkulation/Kopf

- **Datei/Zeile:** `programm/rohrlaser/ausgabe.py` Zeile 442 (`saetze = max(1, int(n + 0.5))`, n = max(Stück / je Satz)),
  Kopf: `angebot_fenster.py:10726` (`mit_cent_rundung`).
- **Funktion:** Satzpreis im Angebotsdokument.
- **Beschreibung:** Haben Positionen eines Satzes unterschiedliche Satzanzahlen (z. B. Pos. 30 reicht für 4 Sätze,
  Pos. 40 für 12), rechnet das PDF Satzpreis × 12, die Kalkulation die tatsächlichen Stückzahlen.
- **Ursache:** Satzanzahl wird im PDF als Maximum gebildet; die Kalkulation kennt keinen Satz-Multiplikator.
- **Voraussetzungen:** Satz, dessen Positionen nicht im Verhältnis „je Satz“ stehen. Das Programm zeigt bereits den
  Hinweis „unterschiedliche Anzahl Sätze (4 / 12)“.
- **Schritte:** `python3 C-2026-008_proben/kalk_befunde.py <repo>` (Teil B2).
- **Ist:** Kalkulation 1.738,21 €, Kopf 1.738,42 €, PDF-Netto 2.313,36 € (12 × 146,60 €).
- **Soll:** Entweder Ausgabe gesperrt, bis die Satzanzahl stimmt, oder PDF-Netto = Kopf.
- **Auswirkungen:** Angebotssumme im Dokument weicht vom Fenster ab; der Hinweis existiert, verhindert die Ausgabe aber
  nicht. Priorität P2, weil der Fall sichtbar gewarnt wird.
- **Vorhandene Tests:** Hinweistext. **Fehlende Tests:** Summengleichheit Kopf ↔ PDF bei Satz.
- **Korrektur:** Entscheidung Patrick (E-03): Ausgabe sperren/bestätigen lassen oder Satzpreis nur bei glatter
  Satzanzahl, sonst Einzelpositionen ausgeben.
- **Risiko:** mittel (Kundendokument). **Abnahme:** Probe B2 ergibt Gleichheit oder Sperre mit Meldung.

## C8-04 · P1 · reproduziert – `test_automationen.py` ist seit 07.12. rot (Datumsfalle)

- **Datei/Zeile:** `tests/test_automationen.py` Zeile 144–149 (Text „Liefertermin: KW 49/2026“), `programm/rohrlaser/bestellung.py` Zeile 61 (`termin`).
- **Funktion:** Erkennung einer Bestellung (Bestellnummer + Wunschtermin).
- **Beschreibung:** Der Test nutzt eine feste Kalenderwoche. Liegt sie in der Vergangenheit, liefert `termin` richtig
  `None`, die Prüfung `er["termin"]` schlägt fehl.
- **Nachweis:** `bestellung.termin("Liefertermin: KW 49/2026", heute)` → 01.12.: `2026-12-04`; 07.12.: `None`; 08.12.: `None`.
  In der CI war der Test am 06.12. noch grün (Lauf 47658551390), lokal am 08.12. rot.
- **Auswirkungen:** Jede CI-Prüfung (Check `tests`) und der Wochenlauf werden ab jetzt rot – blockiert alle PRs.
  Kein Produktfehler.
- **Vorhandene Tests:** dieser. **Fehlend:** Wächter gegen feste Daten in Tests (gleiches Muster wie #848).
- **Korrektur:** KW relativ zu `heute` erzeugen (z. B. aktuelle KW + 2) oder `heute` übergeben.
- **Risiko:** sehr gering (nur Test). **Abnahme:** Test grün mit Systemdatum 01.12., 08.12. und 28.12.2026.

## C8-05 · P2 · reproduziert (Messebene) – STEP ohne Körper / beschädigt ohne Fehlertext

- **Datei/Zeile:** `programm/step_messung/step_messen.py` (Spalte „fehler“, Rückgabe-Code 1 nur bei Fehler).
- **Funktion:** STEP-Messung (Unterprozess wie im Programm).
- **Beschreibung:** Eine gültige STEP ohne Körper sowie beschädigte Dateien (Bytes gekippt, Zahlen unsinnig, Zeilen
  entfernt) liefern rc 0, 0 Körper, Einheit „unbekannt“ und **keinen** Fehlertext. Leere Datei liefert korrekt einen
  Fehlertext.
- **Schritte:** `C-2026-008_proben/step_synthetisch.py` (nach Copilot-Review mit den Programmvorgaben
  `--abwicklungskern an --enden geometrie` wiederholt: Datei ohne Körper weiter rc 0 ohne Fehlertext);
  Robustheitsprobe auf T04/T07 (Varianten bytes_kippen, zahlen_unsinn, zeilen_weg, ohne Programmvorgaben gemessen).
  Das Robustheitswerkzeug wertet diese Fälle als „OK“.
- **Soll:** 0 Körper → Fehler bzw. klarer Hinweis „Datei enthält keine Volumenkörper“.
- **Auswirkungen:** Im Programm ungeprüft (begründeter Verdacht): Anwender sieht evtl. nur „0 Teile“ ohne Grund.
  Kein falscher Preis, da keine Position entsteht.
- **Fehlende Tests:** STEP ohne Körper, beschädigte Datei mit Erwartung „Fehlertext“.
- **Korrektur:** in `step_messen` 0 Körper als Fehler „keine Körper“ melden; Robustheitswerkzeug wertet 0 Körper ohne
  Meldung als Befund. STEP-Algorithmus selbst bleibt unverändert.
- **Risiko:** gering (Meldung), aber Hochrisikobereich STEP → Einzel-Freigabe. **Abnahme:** alle Varianten liefern
  Fehlertext; Referenz-STEPs unverändert bitgleich (`step_benchmark vergleich`, 28/28 gleich).

## C8-06 · P3 · bestätigt + gemessen – A10-01 neue Angebotsnummer unter Last

- **Datei/Zeile:** `programm/rohrlaser/datenbank.py` Zeile 3040 (`angebot_neu`), `nummern.py:45` (`hoechster_lokal`),
  `nummern.py:124` (`neue_nummer`).
- **Beschreibung:** `angebot_neu` ruft `neue_nummer` zweimal auf (vor und unter der Sperre `FOR UPDATE` auf
  `letzte_angebotsnummer`); `hoechster_lokal` liest dabei **alle** Angebotsnummern (`SELECT nummer FROM angebote`).
  Unter der globalen Zeilensperre laufen alle Anlagen nacheinander.
- **Messung (08.12., 10.000 Angebote, 4 Kerne, `werkzeuge/last_messung.py`):**

  | Benutzer | Median neu (alt 05.12.) | P95 neu (alt) | Fehler | doppelte Nummern |
  |---|---|---|---|---|
  | 1 | 54 ms (53) | 71 ms (68) | 0 | 0 |
  | 5 | 141 ms (211) | 300 ms (446) | 0 | 0 |
  | 10 | 717 ms (802) | 1.143 ms (1.101) | 0 | 0 |
  | 25 | **2.719 ms (3.372)** | **5.288 ms (6.866)** | 0 | 0 |

- **Ist/Soll:** Korrekt (0 Doppelte), aber bei 25 gleichzeitigen Anlagen deutlich > 1 s. A-2026-010 nennt keinen
  Grenzwert (dort P3, „vor einer Änderung mit Profil nachweisen“); Vorschlag Soll: Median < 1 s bei 25 Benutzern.
  Gegenüber 05.12. rund 19 % schneller (Streuung der Messung, keine gezielte Änderung).
- **Gemessener Pfad:** lokale PostgreSQL ohne Server/Notbetrieb/gemeinsamen Ordner – nur dort greift die Sperre
  (`datenbank.py` Bedingung `sperre`). Im Serverbetrieb vergibt der Server die Nummer; dieser Pfad ist nicht gemessen.
- **Ursache (begründeter Verdacht):** Volllesen aller Nummern unter der Sperre; skaliert mit Datenmenge × Wartenden.
- **Auswirkungen:** Nur im Lastfall mit vielen gleichzeitigen Anlagen spürbar; real (wenige Plätze) unkritisch.
- **Fehlende Tests:** Lastgrenze als Messwert im Bericht (kein CI-Test, Laufzeit zu lang).
- **Korrektur:** Höchste Nummer per `MAX()`/Index auf dem laufenden Jahr bzw. nur Zähler `letzte_angebotsnummer`
  unter der Sperre; zweiten Aufruf vor der Sperre entfernen.
- **Risiko:** mittel (Nummernvergabe = Hochrisiko, Doppelvergabe muss ausgeschlossen bleiben).
- **Abnahme:** `last_messung.py --benutzer 1,5,10,25`: 0 Doppelte, 0 Fehler, Median „neu“ bei 25 < 1 s.

## C8-07 · P3 · reproduziert (Funktion), latent – Alternativzeile im Materialnenner

- **Datei/Zeile:** `programm/rohrlaser/rechnen.py` Zeile 5573–5575 (`laenge_gr` über alle übergebenen Positionen).
- **Beschreibung:** Wird `rechnen.kalkulation` eine Liste **mit** Alternativzeile übergeben, zählt deren Länge in den
  Verteilschlüssel der Stangenkosten; Material sinkt von 759,51 € auf 692,85 €, Verkauf von 1.224,11 € auf 1.145,06 €
  (Stangen unverändert 28).
- **Heute erreichbar?** Nein: alle 8 Aufrufer mit `mit_alternativen=True` geprüft, Austauschlauf nutzt die Hauptliste.
- **Auswirkungen:** latent – erst bei einem künftigen Aufrufer mit gemischter Liste.
- **Fehlende Tests:** Wächter „kalkulation ignoriert Alternativ-/inaktive Zeilen“ oder Abbruch mit Fehler.
- **Korrektur:** in `_kalkulation` nur `angebot.aktiv(x)`-Positionen zählen oder bei Alternativen eine Ausnahme werfen.
- **Risiko:** gering, aber Kalkulationskern → Einzelfreigabe. **Abnahme:** Probe B3: Werte mit/ohne Alternative gleich;
  Regressionstest `test_regression_ergebnisse.py` bitgleich.

## C8-08 · P3 · bestätigt – Stufenfenster ohne Versionsprüfung, nicht atomar (Rest A9-07)

- **Datei/Zeile:** `programm/rohrlaser/staffel_seite.py` Zeile 2345 (`stufe_speichern`, Aufrufe Zeile 2353–2354).
- **Beschreibung:** Jedes Feld wird einzeln über `db.staffel_stufe_aendern` geschrieben, ohne `version`/`erwartet`
  und ohne gemeinsame Transaktion.
- **Auswirkungen:** Bei gleichzeitiger Bearbeitung derselben Stufe an zwei Plätzen gewinnt der letzte Schreiber je Feld
  (Mischstand möglich). Im Serverbetrieb mindert die Reservierung (`server_sperren`) das Risiko.
- **Fehlende Tests:** Zwei Verbindungen ändern dieselbe Stufe.
- **Korrektur:** ein Schreibaufruf je Stufe in einem `with self.con` mit Versionsprüfung.
- **Risiko:** gering bis mittel. **Abnahme:** Konfliktmeldung im Zwei-Verbindungs-Test; Staffel-Tests grün.

## C8-09 · P3 · Architekturproblem – optimistische Sperre nur in 2 Pfaden

- **Datei/Zeile:** `datenbank.py` `_konflikt_pruefen` / `VERSION_TABELLEN`; genutzt in `position_speichern` und
  `_kopf_speichern`, nicht in den übrigen 98 `position_aendern`- und 58 `angebot_aendern`-Aufrufen.
- **Auswirkungen:** Einzelfeld-Änderungen überschreiben ohne Konfliktmeldung. Im Serverbetrieb durch Reservierung
  abgemildert, im Mehrfenster-Betrieb auf einer lokalen DB nicht.
- **Korrektur:** schrittweise – zuerst die Pfade mit Mehrfeld-Schreiben; Entscheidung E-09.
- **Risiko:** mittel (breit). **Abnahme:** Konflikttest je umgestelltem Pfad.

## C8-10 · P3 · Architekturproblem – verschluckte Ausnahmen

- **Belege:** `except Exception` 1.010×, davon `except Exception: pass` 61× (z. B. `angebot_fenster.py:4566`, `5218`,
  `5289`, `5315`), `contextlib.suppress(Exception)` 54×.
- **Auswirkungen:** Fehler bleiben unsichtbar; Diagnose erschwert. Kein konkreter Fehlerfall nachgewiesen.
- **Korrektur:** schrittweise mindestens protokollieren (`logging.exception`), Liste nach Risiko abarbeiten.
- **Risiko:** gering je Stelle. **Abnahme:** ruff-Regel `S110`/`BLE001` für neue Stellen; Anzahl sinkt je Paket.

## C8-11 · P3 · bestätigt – Regel „`zugang_daten.SCHEMA` mitzählen“ ist falsch

- **Datei/Zeile:** `AGENTS.md:48`; Gegenbeleg `programm/rohrlaser/datenbank.py` Zeile 896 (`if version < zugang_daten.SCHEMA:`).
- **Beschreibung:** `zugang_daten.SCHEMA` (109) ist die Schema-Version, ab der die Zugangsdaten-Migration läuft.
  Würde man sie wie verlangt mit `SCHEMA_VERSION` hochzählen, liefe die Migration bei jedem Schema-Sprung erneut.
- **Korrektur:** AGENTS.md-Satz streichen bzw. richtigstellen (nur Doku).
- **Risiko:** keins. **Abnahme:** Text korrigiert; kein Code geändert.

## C8-12 · P3 · fehlender Test – A-2026-008-Proben liefern Scheinbefunde / sind veraltet

- **Belege:** `probe_serverrechte` (in #799) testet die Systemtabellen leer (Zeilen-Trigger feuern nie) und wertet
  jeden PostgreSQL-Fehler als Abwehr. Meine erste Fassung von `probe_serverrechte_gefuellt.py` hatte dieselben
  Schwächen (Copilot-Review #857: Position wurde nicht angelegt, WL scheiterte schon am Rollenwechsel, jeder Fehler
  galt als Abwehr, AB-Stammdaten-Ausnahme) und meldete deshalb fälschlich 0 Befunde. Korrigierte Fassung: Angebot und
  Position über das Programm angelegt, Zeilen vorher gezählt, WL unter `rohrlaser_lesen`, nur SQLSTATE 42501 gilt als
  Abwehr → 3 Befunde (C8-17). `probe_netzschutz` bricht ab, weil `ziel_pruefen` nicht auflösbare Namen jetzt ablehnt
  (SYS-005 behoben).
- **Korrektur:** Proben aktualisieren (vorher füllen; neues Verhalten erwarten) und als Abnahmeprüfung behalten.
- **Überschneidung:** PR #799 (Doku-Entwurf, fremder Zweig – nicht geändert).

## C8-17 · P2 · reproduziert – Rest von SYS-001: Positionen und Angebote per direkter SQL

- **Datei/Zeile:** `programm/rohrlaser/server_rechte.py` (`SYSTEM_TABELLEN` Zeile 32: nur `server_info`,
  `server_nummern`, `server_protokoll`, `zg_protokoll`; `angebote` nur gegen DELETE/TRUNCATE mit Recht
  `angebot.loeschen`).
- **Beschreibung:** Ein Mitarbeiter mit Recht „Bearbeiten“ ohne Einzelrechte kann mit eigener Verbindung am Programm
  vorbei (`SET ROLE rohrlaser_app`) `DELETE FROM positionen` (1 von 1 Zeile), `TRUNCATE positionen CASCADE` und
  `UPDATE angebote SET …` (1 von 1) ausführen. Systemtabellen, Protokolle, Nummern und Stammdaten lehnt der Server
  richtig mit 42501 ab; Login „Lesen“ (WL) ist überall abgelehnt, auch der Wechsel in die Schreibrolle.
- **Ursache:** A-2026-008 SYS-001 Korrekturpunkt (3) „Löschen von Positionen nur zusammen mit dem Angebot oder mit
  Recht“ wurde nicht umgesetzt; Paket A schützte nur die Systemtabellen.
- **Voraussetzungen:** Serverbetrieb, gültiger Mitarbeiter-Login, absichtliches Handeln mit psql o. ä.
- **Schritte:** `python3 C-2026-008_proben/probe_serverrechte_gefuellt.py <Repo>` (eigener Wegwerf-Server, alles
  zurückgerollt).
- **Soll:** Massenlöschen/Leeren von Positionen und Ändern fremder Angebote nur mit Recht oder über das Programm.
- **Auswirkungen:** Datenverlust ohne Spur möglich (nur absichtlich, nicht im Normalbetrieb). Das normale Bearbeiten
  braucht Schreibrecht auf Positionen; eine vollständige Lösung ist daher Architektur (Schreiben nur über
  Serverfunktionen) – nicht im Rahmen eines kleinen Pakets.
- **Fehlende Tests:** die korrigierte Probe als Test in `test_server_audit_2911`.
- **Korrektur (Vorschlag):** kleiner Schritt: TRUNCATE auf `positionen` wie bei `angebote` nur mit Recht; Statement-
  Trigger gegen DELETE ohne WHERE auf Angebot. Größerer Schritt nur nach Konzept und Freigabe.
- **Risiko:** hoch (Sicherheit/Server = Hochrisiko, Einzel-Freigabe). **Abnahme:** Probe 0 Befunde; alle Server-Tests grün.

## C8-13 · P3 · fehlender Test – Prüfungen nicht unabhängig

- **Belege:** `optimierung.py:2179` `pruefe` nutzt denselben `verbrauch` wie die Optimierung; die Staffel-Gegenprobe
  rechnet mit demselben Kern. Eine eigene unabhängige Formel (C-2026-008 Nesting-Fuzz) fand 0 Abweichungen.
- **Korrektur:** die unabhängige Prüfung aus `C-2026-008_proben/nesting_fuzz.py` als Test übernehmen (kleine Fallzahl).
- **Abnahme:** Test in `tests/alle.py`, Laufzeit < 30 s.

## C8-14 · P3 · reproduziert (lokal) – `test_blech_zeichnen.py` hängt am Pixelmaßstab

- **Datei/Zeile:** `tests/test_blech_zeichnen.py` Zeile 167–168.
- **Ist:** Ziehen der oberen Kante um 5 mm ergibt lokal 57 statt 55 mm (Toleranz ±1); erster Zug 61/69 statt 60/70.
  In der CI grün (06.12.).
- **Ursache (Verdacht):** Fenstergröße/Schriftmetrik im Container → anderer Maßstab mm↔px; Mausweg wird auf ganze Pixel
  gerundet. Möglicherweise auch im Programm: bei kleinem Maßstab springt die Länge in groben Schritten.
- **Korrektur:** Testfenster mit fester Größe; Toleranz aus Maßstab ableiten; Rasterung beim Ziehen prüfen.

## C8-15 · P3 · begründeter Verdacht – instabile Tests unter Parallellast

- `test_satz3d.py` (rc −11 = Absturz im Unterprozess) und `test_rl_auslastung.py` waren im Parallellauf rot, allein
  wiederholt grün. Ursache nicht ermittelt (Verdacht: Speicher/OpenGL-Software-Renderer unter Last, Zeitgrenzen).
- **Korrektur:** bei erneutem Auftreten Kern-Dump/Protokoll sichern; keine Änderung ohne Nachweis.

## C8-16 · P3 · Verbesserung – Mess-Baseline und Testumgebung

- `rechen_benchmark vergleich` gegen 05.12.: alle Messungen bitgleich **außer „Staffeln kalt“ [S/M/L]** – erwartet,
  weil C-2026-005 P4–P6 (S-Kennung, Fracht je Stufe, Stufe rechnet wie Angebot) das Ergebnis bewusst erweitert hat.
  Die Baseline `messung_2026-12-05/rechen2.json` ist für Staffeln damit nicht mehr nutzbar → neue Baseline
  `messung_2026-12-08/rechen.json`.
- `test_ansicht_gl.py`/`test_schnittkoerper.py` brauchen lokal `libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1` (in
  der CI installiert); nach Installation grün. Fehlt in der Anleitung für lokale Tests.
