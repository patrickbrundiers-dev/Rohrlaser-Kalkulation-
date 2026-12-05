# A-2026-010 – Arbeitsauftrag zur Behebung und Absicherung der Audit-Befunde

**Grundlage:** A-2026-009 Technischer Code- und Systemprüfbericht  
**Repository:** `patrickbrundiers-dev/Rohrlaser-Kalkulation-`  
**Ausgangsstand:** `main` `1f88e0f0d60ad99c3ee62478d4d530441b20fa8a`, Version `0.9.651`, Schema `110`  
**Adressat:** Claude; Codex kann unabhängig prüfen, ohne fremde Zweige zu verändern.  
**Status:** Arbeitsauftrag. Vor Änderungen offene PRs abgleichen. Hochrisikoarbeiten zuerst planen und Patricks Freigabe abwarten.

---

## 1. Gesamtziel

Alle Befunde aus A-2026-009 reproduzieren, beheben oder als bewusstes Verhalten fachlich entscheiden. Ziel sind korrekte Preise, nachvollziehbare Rechenstände, vollständige Staffelangebote, fehlerfreie Packpläne, sichere Daten-/Server-/Update-Prozesse und aktuelle Dokumentation.

Keine zweite Kalkulationslogik, kein paralleler Staffel-Editor und kein zweiter Packplan-Editor. Bestehende Funktionen wiederverwenden.

## 2. GitHub zuerst aktualisieren

1. `main`, Commit, Version und Schema neu abrufen.
2. Offene PRs erneut prüfen: #819, #820, #821, #799, #777, #773, #772, #751.
3. Änderungen aus offenen PRs nicht duplizieren und keine fremden Branches überschreiben.
4. Eigener Zweig je Arbeitspaket; nie direkt auf `main`.
5. Keine Schema-, Kalkulations-, STEP-, Server-, Netzwerk-, Update- oder größeren UI-Änderungen ohne Konzept und Patricks Freigabe.
6. Kein Merge ohne ausdrückliche Freigabe durch Patrick für genau diesen PR.

## 3. P0 – Staffel-Prüfsumme und Preisrichtigkeit

Betroffene Dateien:
- `programm/rohrlaser/staffeln.py`
- `programm/rohrlaser/rechnen.py`
- `programm/rohrlaser/angebot.py`
- `tests/test_staffelpreise.py`
- `tests/test_staffel_wie_angebot.py`

Feldweise verfolgen und testen:
- `zeugnis_31`
- `wiederholt`
- `nesting`
- `radien`
- `rohrarten`
- `erp_preise`
- alle weiteren Werte, die Rechenkern, Preisschicht, Fracht oder Kalkulation lesen, aber nicht in `_gemeinsam()`/`einst_rechnen()` eingehen.

Für jedes Feld:
1. lesende Funktionen und Preis-/Fertigungswirkung dokumentieren
2. Angebot mit Staffel rechnen und Ergebnis speichern
3. ausschließlich dieses Feld ändern
4. prüfen, ob Staffel veraltet wird
5. frischen Lauf berechnen
6. gespeichertes und frisches Ergebnis vergleichen
7. Regressionstest ergänzen

**Abnahme:** Kein preis-/fertigungsrelevanter Wert kann geändert werden, ohne den abhängigen Staffel-Lauf zu invalidieren. Keine unnötige Invalidierung durch reine UI-Felder.

Zusätzlich Preisgegenprobe für Material, Verschnitt, Laserzeit, Rüsten, Programmierung, Fremdleistung, Zusatzarbeiten, Zukauf, Blech-/Dreh-Fräs-Preise, Verpackung, Fracht, Skonto, Rabatt, Mindestpreis, Muster und Abruf.

## 4. P1 – Offene Support-PRs prüfen, nicht doppelt bauen

### PR #819 – ERP-Prüfliste / 3D / Angebotsdokument

- Auswahlfeld darf nicht während seines eigenen Signals zerstört werden.
- 3D-Normalen/Kanten nur bei identischer Geometrie wiederverwenden.
- Änderungen an Punkten, Dreiecken, Flächennummern oder Innen-/Außenzuordnung invalidieren Cache.
- Angebotsdokument-Bilder nur bei unverändertem Geometrie-/Technik-Fingerprint wiederverwenden.
- keine veralteten Bilder nach STEP-/Positionsänderung.
- Zeitabschnitte des Angebots-Checks nachvollziehbar.
- Windows Access Violation soweit möglich auf echtem Windows prüfen.
- vollständiger CI-Pflichtlauf grün.

### PR #821 – Gitterbox / Langgut

- Länge auch ohne Querschnittsmaße berücksichtigen.
- Baugruppe ohne eigene Abmessung: längstes Einzelteil.
- keine Gitterbox kürzer als bekannte Teilelänge.
- Langgut-/Überlängenhinweis.
- bekannte Profile unverändert.
- manuell bestätigter Packplan bleibt erhalten.
- Packbilanz `bestellt = gepackt + offen`.
- keine fehlenden/doppelten Teile.
- Palettenschein, Packliste und Frachtangebot verwenden denselben Packplan.
- mehrere Sätze, Mischladungen und Extremfälle testen.

## 5. P1 – Staffel als vollständiges Einzelangebot

**PR #820 und dessen Konzept B+ sind die Grundlage.** Vor Umsetzung mit Patrick abstimmen.

### 5.1 Feldkollisionen und Migration

- Staffel-Boolean `rabatt` in eindeutigen Namen wie `rabatt_erlaubt` überführen.
- Prozent-Rabatt des normalen Angebots eindeutig getrennt halten.
- `angebote.bemerkung` (Kundentext) und `staffel_stufen.bemerkung` (interne Notiz) trennen.
- Migration additiv, Altwerte erhalten, Rückweg dokumentieren.
- keine Schemaänderung ohne Freigabe.

### 5.2 Vollständige Konfiguration

Alle normalen Angebotsfelder klassifizieren: eigen je Staffel, bewusst gemeinsam oder nicht anwendbar. Mindestens:
- Datum, Maschine, Stangenlänge
- Frachtart, Umlage, Ziel, Land, Kilometer, eigener Tarif-Snapshot
- Skonto, Skontofrist, Zahlungsziel
- Lieferzeit, Bedingungen, Projekt, Kundenreferenz, Bearbeiter
- Verpackung, Werkszeugnis, Muster-Darstellung
- Rüst-/Programmierkosten als Einmalzeile
- Rabatt, Gewinn auf Material, Blech-/Zukaufaufschlag
- Rüsten als Zeit und Festbetrag
- Frachtfrei-Grenze, Mindestwert, Mindestpreis-Anwendung
- Sprache, Ansprechpartner, Lieferadresse
- Teilbestellvorbehalt, Baugruppen-Darstellung
- Zusatzarbeiten und kundenspezifische Regeln

Kundenidentität und technische Positionsdaten bleiben grundsätzlich gemeinsam, sofern Patrick nichts anderes freigibt.

### 5.3 Allgemeine Zusatzarbeiten

Vor Umsetzung fachlich entscheiden:
- je Staffel neu berechnen,
- einmalig auf Stufe/Positionen verteilen,
- oder ausdrücklich ausschließen und im Staffelangebot als nicht enthalten kennzeichnen.

Keine stille Auslassung und keine Doppelberechnung.

### 5.4 Herkunft und Synchronisierung

- Werteherkunft: Vorlage / individuell / berechnet / veraltet.
- „Werte aus Hauptangebot übernehmen“ mit Vorschau.
- Rücksetzen auf Vorlage.
- individuelle Werte nie ungefragt überschreiben.
- Hauptangebotsänderung zeigt betroffene Staffeln/Felder.
- technische Positionsdaten bleiben eine gemeinsame Wahrheit.
- versendete Dokumente behalten ihren damaligen Stand.

### 5.5 Eigenständiger Angebotslebenszyklus

Konzept B+ aus PR #820:
- Staffel-Kontext für vorhandene Ausgabe-/PDF-Funktionen
- eigene Dokument-Unterkennung je Staffel
- eigener Versandverlauf und eingefrorene Preisbasis
- eigene Angebotsakte/Archivierung
- „Stufe beauftragen“ erzeugt eine echte Fassung mit Kopf und Mengen der Stufe
- danach normale Auftragskette: Auftrag, AB, AV, Produktion, QS, Nachkalkulation
- keine doppelten STEP-/Positionsdaten
- kein zweiter Angebots-/Kalkulationskern

### 5.6 Parallelbearbeitung

- Versionsfeld/optimistische Sperre je Staffel
- Speichern nur mit erwarteter Vorversion
- Konfliktanzeige statt stilles Überschreiben
- zwei Sitzungen gleichzeitig testen und beide Fassungen erhalten

## 6. P2 – Fracht und Packplanung

Betroffene Module: `fracht_angebot.py`, `fracht_seite.py`, `packplan.py`, `packplan_editor.py`, `packkern.py`, `paletten.py`, `palettenschein.py`.

- manuellen und automatischen Frachtweg mit gleichen Eingaben vergleichen
- Zusatzleistungen/Zuschläge überall identisch behandeln
- Tarif-Snapshot und Herkunft/Datum sichtbar
- Vertragspreis, Tarifberechnung, Richtwert und manuellen Preis unterscheiden
- PLZ-/Land-/Lieferlängen-/Packplanänderung invalidiert Fracht
- bestätigter manueller Packplan wird nicht ungefragt ersetzt
- Packstückbilanz und Grenzen als Invarianten testen
- PDF, Palettenschein, Packliste und Angebot müssen dieselben Versanddaten ausweisen
- Testgrößen 10/100/500/1000 Teile, mehrere Sätze, fehlende Maße

Ältere Frachtbefunde nur dann als aktuelle Fehler einstufen, wenn sie auf aktuellem `main` reproduziert wurden.

## 7. P2 – Datenbank und Synchronisierung

Betroffene Module: `datenbank.py`, `db_verbindung.py`, `pg_lokal.py`, `datenspeicher.py`, `teilen.py`, `archiv.py`, `verlauf.py`, `notbetrieb.py`.

- fachliche Tabellenverweise inventarisieren
- Löschen/Archivieren/Wiederherstellen/Kopieren ohne verwaiste Daten
- PostgreSQL-Pfad im Pflichtlauf beibehalten
- Migration idempotent und abbrechbar
- Sicherung/Wiederherstellung auf frischer Installation
- parallele Änderungen/Konflikte
- Staffel-Versionsschutz
- Modulbeschreibung in `datenbank.py` auf PostgreSQL-Hauptbetrieb korrigieren

Fehlerfälle: Prozessabbruch in Transaktion, voller Datenträger, Verbindungsverlust, Serverneustart, halbe Migration, Archiv mit Reklamation/Scan/STEP/Packplan/Staffel.

## 8. P2 – Netzschutz, Server und Notbetrieb

Betroffene Module: `netzschutz.py`, `db_verbindung.py`, `server_betrieb.py`, `server_dienst.py`, `server_assistent.py`, `server_sicherung.py`, `server_finden.py`, `notbetrieb.py`, `zugang_*`.

- alle Netzwerkzugriffe inventarisieren
- Python-Sockets und libpq getrennt prüfen
- tatsächlichen Verbindungszielhost mit geprüfter Adresse vergleichen
- DNS-Wechsel, mehrere Hosteinträge, IPv4/IPv6 und Unix-Sockets testen
- TLS-Zertifikatsprüfung
- alle Desktop-/CLI-/Dienststarts
- `RL_NETZ_INTERN`/`Netz-intern.txt` streng validieren; keine zu breiten Freigaben
- Server nur für Firmennetz
- keine Server-Rechenaufträge
- Notbetrieb mit Fehler-Injektion an jedem Schreib-/Sync-Schritt
- Rückübertragung idempotent; Konflikte nie still überschreiben
- 14-Tage-Anmeldung, Sperrung und Uhrmanipulation
- vollständige Wiederherstellung praktisch abnehmen

Keine Internetkommunikation, Telemetrie, Cloud-KI oder Online-Lizenzprüfung einführen.

## 9. P2 – `.rlupdate` und Lieferkette

Betroffene Module: `update.py`, `update_quellen.py`, `update_verteilen.py`, `update_center.py`, `server_fernupdate.py`, `.github/workflows/paket.yml`.

Testen:
- manipuliertes Manifest, ungültige/fremde Signatur
- Produkt-/Komponentenverwechslung
- Hash-/Größenabweichung
- ZIP Slip, absolute/UNC-/Laufwerk-/ADS-Pfade
- Case-/Unicode-Kollisionen
- Symlink/Junction/Reparse Point
- ZIP-Bombe
- Abbruch in Journal/Rollback
- paralleles Update
- Schema-Rückweg
- Server-Update mit demselben Signaturkern
- Windows-Build und Staging-Installation einer `.rlupdate`

## 10. P2 – STEP/Geometrie und 3D

- Referenzsuite vollständig ausführen
- anonymisierte Kundendateien nur in vertraulicher Prüfsammlung, nicht ins öffentliche Repository
- AP203/AP214/AP242, Einheiten, Mehrkörper, Instanzen, offene Flächen, Shells, Meshes, defekte Topologie
- extreme Koordinaten und kleine Geometrien
- Endkonturen, Gehrungen, Drehbund, Kantteile, Gravuren, Gewinde, Normteile, Halfenschienen
- OCP-Abbruch, Zeitlimit, IPC-Abbruch
- Konturidentität STEP → Editor → Export
- Cache-Invalidierung bei Geometrieänderung
- Performance nur mit Fingerabdruckvergleich

## 11. P2 – Dokumentation, Repository und CI

- historische Berichte 17.11.2026 als historisch markieren
- aktuelle Systemübersicht ergänzen
- Messbericht 03.12. auf Version 0.9.651 neu messen oder als ältere Baseline kennzeichnen
- `TEST_COVERAGE.md` und `PERFORMANCE_REPORT.md` aktualisieren
- `datenbank.py`-Docstring korrigieren
- jeden Bericht mit Commit, Version, Datum, Methode und Teststatus kennzeichnen

Repository-Sichtbarkeit ist eine Entscheidung von Patrick. Vorlage erstellen: öffentlich/privat, vertrauliche Inhalte, Claude-/Copilot-/Actions-Verbindungen, Releases und Update-Repository. Keine KI ändert die Sichtbarkeit.

CI:
- Pflichtcheck `tests` erhalten
- PostgreSQL-Tests nicht entfernen
- Actions auf SHA pinnen
- Dependabot #777 prüfen
- pip-audit dokumentieren
- Windows-Build beim Sammel-Release
- übersprungene Tests ausdrücklich nennen
- keine KI-API-Aufrufe in Actions

## 12. P3 – Performance und Wartbarkeit

- neue Baseline auf 0.9.651
- `rechnen.py`, `angebot_fenster.py`, `datenbank.py`, `staffeln.py`, `staffel_seite.py` profilieren
- keine Komplettzerlegung ohne konkreten Nutzen
- neue Funktionen fachlich trennen
- Angebotsliste, Suche, Öffnen, Kopieren, PDF, 3D, Staffeln und Packplanung messen
- 10/100/500/1000 Positionen und Mehrbenutzerlast wo relevant
- bitgleiche Ergebnisse sicherstellen

## 13. Testpflicht

Pflicht gemäß `AGENTS.md`:
```bash
python werkzeuge/mit_pg.py -- python tests/alle.py
ruff check programm tests werkzeuge anleitung
```

Je nach Änderung zusätzlich:
- `tests/test_step_referenz.py`
- `tests/test_abnahme.py`
- STEP-/Nesting-Benchmarks mit Fingerabdruck
- PostgreSQL-Lasttest
- Windows-Sammel-Release-Selbsttest
- reale Staging-Abnahme

Jeder neue Test in `tests/alle.py` registrieren. Echte Resultate nennen. Übersprungene Tests offenlegen. Bedienungsanleitung und Neuerungen pflegen; Serveränderungen auch IT-Handbuch. Sichtbare UI-Änderungen mit Vorher-/Nachher-Bildern.

## 14. Reihenfolge

1. PR #819 und #821 unabhängig prüfen, keine Doppelarbeit.
2. Staffel-Prüfsumme feldweise reproduzieren und absichern.
3. Preis-/Kosten-Gegenprobe.
4. C-2026-005 Feldmodell, Feldkollisionen und Vererbung nach Freigabe.
5. Allgemeine Zusatzarbeiten fachlich entscheiden.
6. Einzel-PDF, Versand und Auftragsfassung je Staffel.
7. Parallelbearbeitung und DB-Synchronisierung.
8. Netzschutz, Notbetrieb und Update-Fehler-Injektion.
9. Fracht-/Packintegration.
10. STEP-/3D-Regression.
11. Berichte und Repository-Entscheidungsvorlage.
12. Performance-/Wartbarkeitsmaßnahmen.

## 15. Freigabepunkte

Vor Datenbankschema, Kalkulation, Staffel-Lebenszyklus, Nummern, STEP/Geometrie, Server/Netzwerk/Notbetrieb, Update/Signatur/Installer oder großem UI-Umbau: erst konkreter Plan mit Dateien, Migration, Risiken, Tests und Rückweg; dann Patricks Freigabe abwarten.

## 16. Abschlussbericht

Je A9-ID angeben:
- bestätigt / widerlegt / bewusstes Verhalten
- Datei und Funktion
- Reproduktion
- Änderung und PR
- Testfälle und echte Ergebnisse
- Performance vorher/nachher
- Windows-/PostgreSQL-/STEP-Abdeckung
- Restgrenzen
- Dokumentationsänderungen

**Keine Änderung direkt auf `main`. Kein Merge ohne Patricks ausdrückliche Freigabe.**
