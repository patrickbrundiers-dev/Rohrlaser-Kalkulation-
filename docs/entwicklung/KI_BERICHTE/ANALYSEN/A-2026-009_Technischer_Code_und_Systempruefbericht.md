# A-2026-009 – Technischer Code- und Systemprüfbericht

**Repository:** `patrickbrundiers-dev/Rohrlaser-Kalkulation-`  
**Prüfdatum:** 04.12.2026  
**Branch:** `main`  
**Commit:** `1f88e0f0d60ad99c3ee62478d4d530441b20fa8a`  
**Programmversion:** `0.9.651` · **Schema:** `110` · **staffeln.VERSION:** `6`  
**Art:** Statische Querschnittsprüfung, GitHub-Bestandsaufnahme und Abgleich mit den aktuellen Projektberichten. Keine Programmdatei verändert.

---

## 1. Zusammenfassung

Der aktuelle `main`-Stand ist umfangreicher und neuer als die älteren Systemprüfungen vom 17.11.2026. Die damaligen Berichte zur Version 0.9.372 sind historische Nachweise, keine aktuelle Bestandsaufnahme.

**Wesentliche Ergebnisse:**

1. Der zentrale Kalkulationskern wird in den Staffeln wiederverwendet. Es gibt bereits einen Gleichheitstest zwischen normalem Angebot und Staffel bei gleichen Mengen und ohne Staffel-Sonderwerte.
2. Die Staffel bleibt technisch eine Unterstruktur des Hauptangebots. Ein vollständiger Angebotslebenszyklus je Staffel (eigene Dokumentnummer, Versandstatus, Preisbasis, Angebotsakte und Auftragsübernahme) fehlt.
3. In `staffeln._gemeinsam()` ist eine mögliche Lücke der Prüfsumme erkennbar: Mehrere potenziell preis-/fertigungsrelevante Angebotsfelder werden nicht ausdrücklich in die gemeinsame Kennung aufgenommen. Die Auslassung ist im Code sichtbar; die konkrete Auswirkung muss feldweise reproduziert werden.
4. `rabatt` und `bemerkung` haben im normalen Angebot und in der Staffel unterschiedliche Bedeutungen. Das ist eine belegte Namenskollision.
5. Allgemeine Zusatzarbeiten werden über `zusatz_global.ohne(kopf)` aus dem Staffel-Rechenlauf ausgeschlossen. Das ist dokumentiertes Verhalten, muss aber zum Ziel „Staffel wie vollständiges Angebot“ fachlich entschieden werden.
6. Das Speichern einer Staffel zeigt in den geprüften Pfaden keine Versionssperre gegen parallele Bearbeitung. Ein Überschreiben durch zwei Sitzungen muss gezielt getestet und verhindert werden.
7. Ein Packfehler ist in offenem PR #821 beschrieben: Teile ohne Querschnittsmaße konnten nach Gewicht in eine zu kurze Gitterbox gelangen. Der Fix ist noch nicht auf `main`.
8. PR #819 enthält Supportkorrekturen für einen ERP-Prüflisten-Absturz und Performanceprobleme bei 3D und Angebotsdokumenten. Der PR ist noch nicht in `main`.
9. Mehrere Audit-, Performance- und Testberichte sind veraltet. `datenbank.py` beschreibt den Hauptspeicher noch als SQLite-Datei, obwohl `AGENTS.md` PostgreSQL als Hauptdatenbank festlegt.
10. Das Repository ist öffentlich (`private=false`) und GitHub erkennt keine Lizenz (`license=null`). Das ist ein Eigentums-/Veröffentlichungsthema, kein Fehler der Programmlogik.

**CI des geprüften Commits:** GitHub meldet `teil (1)`, `teil (2)`, `teil (3)`, `pruefen` und den Pflichtcheck `tests` als `success`. `windows`, `auslastung` und `produktiv` waren `skipped`. Ein grüner Linux-Pflichtcheck ist kein Windows-Buildnachweis.

## 2. Umfang und Grenzen

GitHub meldete 2.059 Tree-Einträge: 740 Dateien unter `programm/rohrlaser`, 30 unter `programm/step_messung`, 17 unter `programm/rl_auslastung`, 983 Einträge unter `tests` (einschließlich Testdaten/Unterordner) und 35 Werkzeuge. Die Repository-Größe beträgt rund 295.940 KB.

Gelesene Kernbereiche: `AGENTS.md`, `angebot.py`, `rechnen.py`, `ausgabe.py`, `pdf.py`, `datenbank.py`, `staffeln.py`, `staffel_seite.py`, `fracht_angebot.py`, `packplan.py`, `netzschutz.py`, `update_quellen.py`, `notbetrieb.py`, relevante CI-Workflows, `tests/alle.py`, Systemberichte und die aktuelle Staffel-Analyse aus PR #820.

**Nicht ausgeführt:** vollständige Testsuite, Ruff, Windows-Build, echte STEP-Kundendateien, Outlook-COM, echter Netz-/Mehrplatzbetrieb und Sicherungswiederherstellung. Es wurde auch keine zeilenweise manuelle Prüfung jeder einzelnen Datei des 2.059-Einträge-Trees durchgeführt. Die Ergebnisse sind eine tiefe Querschnittsprüfung kritischer Pfade; unbewiesene Punkte sind ausdrücklich als Risiko markiert.

## 3. GitHub-Stand und offene Arbeiten

| PR | Status am Prüfzeitpunkt | Inhalt |
|---|---|---|
| #821 | Draft, offen | Gitterbox-/Langgutfehler bei Teilen ohne Querschnittsmaße |
| #820 | Draft, offen | C-2026-005 Staffel als vollständiges Einzelangebot, Analyse/Konzept |
| #819 | Offen, nicht Draft | ERP-Prüflisten-Absturz, 3D-Cache und Angebotsdokument-Performance |
| #799 | Draft, offen | Systemaudit A-2026-008 |
| #777 | Offen | Dependabot Actions-Updates |
| #773/#772 | Draft, offen | Anfrageverwaltung |
| #751 | Draft, offen | Netzwerk-/Offline-Sicherheitsaudit |

Diese PRs vor jeder Umsetzung erneut prüfen. Keine parallele Änderung derselben Dateien und keine fremden Zweige überschreiben.

### PR #819

Beschreibt einen konkreten Access-Violation-Fall: Ein Auswahlfeld wurde während seines eigenen `currentTextChanged`-Signals durch `setRowCount(0)` gelöscht. Zusätzlich werden 3D-Normalen/Kanten bei reiner Farbänderung unnötig neu aufgebaut und 3D-Bilder im Angebotsdokument bei erneutem Öffnen neu gezeichnet. Der PR ergänzt Tests und Zeitmessabschnitte. Er ist noch nicht Teil von `main`.

### PR #821

Beschreibt einen nachgestellten Fehler: Teile ohne Querschnittsmaße wurden nur nach Gewicht gepackt; dadurch konnte eine Gitterbox mit 1.240 mm Innenlänge Teile bis 2.150 mm aufnehmen. Der Fix ergänzt eine wirksame Mindestlänge je Packstück. Vor Freigabe müssen Sätze, Baugruppen ohne eigene Abmessungen, Mischladungen, Langgut und manuelle Packpläne geprüft werden.

### PR #820

Enthält bereits die Phase-0-Feldmatrix und das Konzept B+ für vollständige Einzelangebote je Staffel. Dieses Konzept ist die Grundlage für die Weiterarbeit. Kein zweites paralleles Konzept erstellen.

## 4. Architektur – positive Befunde und Risiken

**Positiv:**
- Kalkulation weitgehend ohne Qt-Oberfläche testbar.
- STEP-Messung in eigenem Prozess.
- Umfangreiche STEP-, Kontur-, Enden-, Kantteil-, Normteil- und Regressionstests.
- Staffel verwendet `rechnen.optimieren` und `rechnen.kalkulation`.
- Projektregeln in `AGENTS.md` definieren Branches, Freigaben, Tests, Versionsregel, Dokumentation und KI-Grenzen.
- CI pinnt Actions auf Commit-SHAs und führt einen Pflichtcheck aus.
- Produktregeln: keine Internetkommunikation, keine Cloud-KI, Server rechnet nicht, PostgreSQL Hauptdatenbank.

**Wartungsrisiko:** Mehrere Module sind sehr groß: `angebot_fenster.py` ca. 725 KB, `neuerungen.py` ca. 605 KB, `rechnen.py` ca. 396 KB, `fenster.py` ca. 337 KB, `datenbank.py` ca. 270 KB, `baugruppe_dialog.py` ca. 262 KB, `step.py` ca. 256 KB, `step_dialog.py` ca. 208 KB, `staffel_seite.py` ca. 121 KB. Das ist kein automatisch nachgewiesener Laufzeitfehler, erhöht aber Review- und Änderungsrisiken. Keine pauschale Zerlegung; neue Funktionen fachlich trennen und bestehende Funktionen nur mit konkretem Anlass umbauen.

## 5. Tiefenprüfung Staffeln

### 5.1 Was bereits vorhanden ist

Nicht neu bauen:
- eigener Mengenlauf je Stufe
- gemeinsame Optimierung der aktivierten Positionen/Sätze
- zentraler Rechenkern und getrennte Staffel-Preisschicht
- Mengenbereiche und Positionsauswahl
- Materialpreis je Abmessung und Lieferlängenwahl
- Frachtberechnung für Staffelmenge
- Blech-/Dreh-Fräs-Richtpreis je Stufenmenge
- Preis von Hand und Zukauf-Einstand mit Protokoll
- Prüfsumme, Hintergrund-Neuberechnung und Status „veraltet“
- Staffel-Editor mit Positionen, Kalkulation, Schnittplan, Einstellungen, Materialpreisen und Übersicht
- Staffelblock im Hauptangebots-PDF
- Mitnahme beim Kopieren, Fassungen, Rückgängig, Archiv und Teilen (laut aktueller Analyse)
- Gleichheitstest `tests/test_staffel_wie_angebot.py`

### 5.2 Fehlender Angebotsumfang

Die aktuelle Analyse C-2026-005 zählt 48 Kopffelder ohne Kalkulation. Die Staffel kann nur einen kleinen Teil eigenständig führen. Wichtige Lücken:
- Angebotsnummer/Unterkennung und Datum
- Maschine und Standard-Stangenlänge
- vollständige Frachtart, Umlage, Ziel, Land, Kilometer und eigener Tarif-Snapshot
- Skontofrist und Zahlungsziel
- Kundenreferenz, Projekt, Lieferzeit und Bedingungen
- Bearbeiter
- Mindestauftragswert an/aus
- Muster-Darstellung, Verpackung, Werkszeugnis
- einmalige Rüst-/Programmierzeile
- Teilbestellvorbehalt und Baugruppen-Darstellung
- Sprache, Ansprechpartner und Lieferadresse

Bei den 19 normalen Kalkulationsfeldern fehlen acht als eigenständige Staffelwerte:
`aufschlag_blech`, `aufschlag_zukauf`, `gewinn_material`, `ruesten_abmessung_eur`, `ruesten_angebot_eur`, `rabatt` (Prozent), `frachtfrei_ab`, `mindestwert`.

Kundenidentität und technische Positionsdaten sollten normalerweise gemeinsam bleiben. Die genaue Feldmatrix aus PR #820 muss als Arbeitsgrundlage verwendet werden.

### 5.3 A9-01 – Prüfsummenlücke

`staffeln._gemeinsam()` erstellt den gemeinsamen Hash des Staffel-Mengenlaufs. In der dort ausdrücklich aufgeführten Kopffeldliste fehlen nach der aktuellen Analyse:
- `zeugnis_31`
- `wiederholt`
- `nesting`
- `radien`
- `rohrarten`
- `erp_preise`

`lauf_kennung()` baut auf diesem Hash auf. Wenn ein ausgelassenes Feld den Mengenlauf oder Preis beeinflusst und keine andere gehashte Eingabe sich ändert, könnte eine gespeicherte Staffel als aktuell gelten, obwohl eine Grundlage geändert wurde.

**Status:** Auslassung in der Hash-Eingabeliste belegt. Die konkrete Preisfolge ist je Feld zu reproduzieren; nicht alle sechs Felder als bestätigten Preisfehler deklarieren.

### 5.4 A9-05/A9-06 – Namenskollisionen

- `angebote.rabatt` bedeutet Rabatt in Prozent.
- `staffel_stufen.rabatt` bedeutet „Rabatt erlaubt“ (ja/nein).
- `angebote.bemerkung` ist Angebots-/Kundentext.
- `staffel_stufen.bemerkung` ist interne Notiz.

Die Bedeutung muss durch eindeutige Feldnamen getrennt werden. Migration nur additiv und nach Freigabe.

### 5.5 A9-04 – allgemeine Zusatzarbeiten

`staffel_lauf` ruft `zusatz_global.ohne(kopf)` auf. Allgemeine Zusatzarbeiten werden dadurch aus dem Staffel-Rechenlauf entfernt. `docs/ZUSATZARBEITEN_FLEXIBEL.md` dokumentiert diesen Ausschluss ausdrücklich.

Das ist bewusstes aktuelles Verhalten, aber fachlich zu entscheiden: je Staffel neu rechnen, einmalig verteilen oder explizit außerhalb der Staffel ausweisen. Keine stille Änderung und keine Doppelberechnung.

### 5.6 A9-07 – paralleles Speichern

`staffel_seite.stufe_speichern()` schreibt Staffelwerte feldweise über `db.staffel_stufe_aendern()`. In diesem Pfad ist keine erwartete Versionsnummer/optimistische Sperre erkennbar. Zwei Sitzungen könnten Änderungen überschreiben. Reproduzieren und Versionsschutz mit Konfliktanzeige ergänzen.

### 5.7 Fehlender Lebenszyklus

Rechnen und PDF-Inhaltsaufbereitung können weitgehend mit einem Stufenkontext wiederverwendet werden. Versand, Status, Angebotsakte, Festschreiben der Preisbasis und Auftrag sind an `angebot_id` gebunden. Heute gibt es keinen eigenständigen Staffelversand und keine Auftragsübernahme einer Staffel. PR #820 schlägt B+ vor: Staffel-Kontext beim Angebot, echte Fassung beim Auftrag. Dieses Konzept mit Patrick abstimmen.

### 5.8 Weitere Staffelprüfungen

- `MAX_STUFEN = 200`: Eingaben oberhalb des Limits dürfen nicht still verschwinden.
- Mengenbereiche, doppelte „Menge ab“-Werte, Satz-/Positionsmischungen konsistent prüfen.
- Preis-Hand-Eingaben nach relevanten Änderungen als potenziell veraltet kennzeichnen.
- Geometrie, Material, Maschine, ERP-Preis, Fracht-Tarif und Preisbasis müssen die betroffenen Läufe invalidieren.
- Muster, Abruf, Mindestmarge, Mindestauftragswert, Fracht, Blech-/Dreh-Fräs-Preise und Mengenstaffeln weiter regressionsprüfen.

## 6. Packplanung und Fracht

`packplan.py` enthält bereits einen strukturierten Packplan mit Packstückinhalt, Bündeln, Sicherung und manuellen Werten. Der Packplan wird von Fracht-/Versand-/Palettenscheinpfaden verwendet. Den Editor nicht neu bauen.

Für PR #821 abnehmen:
- keine Gitterbox kürzer als die bekannte Teilelänge
- Baugruppe ohne eigene Maße: längstes Einzelteil berücksichtigen
- bekannte Profile unverändert
- Langgut/Überlänge mit deutlichem Hinweis
- manuell bestätigter Packplan wird nicht ungefragt ersetzt
- Bilanz `bestellt = gepackt + offen`
- keine fehlenden oder doppelt gepackten Teile
- Frachtangebot, Packliste und Palettenschein verwenden denselben Packplan

Ältere Frachtanalysen beschrieben abweichende Wege zwischen manuellem Fracht-Rechner und automatischer Angebotsberechnung sowie Richtwerte bei Entfernung/Tarifen. Diese Punkte müssen auf `main` erneut nachgestellt werden; sie werden hier nicht ungeprüft als aktuelle Fehler bestätigt.

## 7. STEP/Geometrie/3D

Der Tree zeigt eine große STEP-Landschaft: `step_geometrie.py` ca. 408 KB sowie getrennte Module für Messen, Schreiben, Dreh-/Frästeile, Blech, Qualität, Abwicklung, Kantenkatalog, Biegerohr und Klassifizierung. Die Tests decken viele Grenzfälle ab.

In dieser Sitzung wurde keine echte STEP-Datei mit OpenCascade ausgeführt. Deshalb keine Behauptung, alle Sonderkonturen seien fehlerfrei. Nächster Durchgang muss AP203/AP214/AP242, Einheiten, Mehrkörper/Baugruppen, offene Flächen, Shells, Meshes, beschädigte Topologie, extreme Koordinaten, Endkonturen, Gehrungen, Drehbund, Kantteile, Gravuren, Gewinde, Normteile, Halfenschienen, Prozessabbruch, Zeitlimit und Konturidentität STEP → Editor → Export prüfen.

PR #819 muss 3D-Cache-Invalidierung bei jeder Geometrieänderung nachweisen. Nur identische Geometrie darf wiederverwendet werden.

## 8. Datenbank und Synchronisierung

**Belegter Dokumentationsfehler:** Der Modul-Docstring in `datenbank.py` beschreibt eine SQLite-Datei mit Stammdaten und Angeboten. `AGENTS.md` legt PostgreSQL als Hauptdatenbank und SQLite nur als Austausch-/Sicherungsformat fest (Ausnahme Rohrlaser Auslastung). Docstring korrigieren.

Die historische Systemprüfung dokumentiert wenige echte Fremdschlüssel und viele fachliche Verweise, die im Code gepflegt werden. Das kann bewusst so gewählt sein, macht aber Archivieren, Löschen, Kopieren und Wiederherstellen besonders fehleranfällig.

Pflicht:
- abhängige Tabellen je Angebot vollständig inventarisieren
- keine verwaisten Datensätze nach Archivieren/Löschen
- PostgreSQL und Austausch-/Sicherungsformat konsistent
- Migration idempotent, gesichert und abbrechbar
- Wiederherstellung auf frischer Installation
- parallele Änderungen und Konflikte testen
- Staffel-Versionsschutz ergänzen

## 9. Server, Netzschutz und Notbetrieb

`AGENTS.md` verbietet Server-seitige STEP-/Geometrie-/Kalkulationsarbeit und öffentliche Internetkommunikation. `netzschutz.py` sperrt Python-Sockets zu nicht freigegebenen Zielen. Für PostgreSQL/libpq existiert `ziel_pruefen()`; der geprüfte Host wird laut Codekommentar als `hostaddr` weitergegeben, um eine zweite DNS-Auflösung zu vermeiden.

Restprüfung:
- tatsächlicher Zielhost = zuvor geprüfter Zielhost
- mehrere Hosteinträge, IPv4/IPv6, DNS-Wechsel, Unix-Sockets
- TLS-Zertifikatsprüfung
- alle Desktop-, Server-CLI- und Dienststarts
- `RL_NETZ_INTERN` und `Netz-intern.txt` streng validieren; breite Netze dürfen die Sperre nicht versehentlich aufheben
- keine Freigabe durch normale Benutzereinstellungen

`notbetrieb.py` implementiert Spiegel, 14-Tage-Offline-Anmeldung und Rückübertragung über Fingerabdrücke. Der Code beschreibt Konfliktbehandlung ohne stilles Überschreiben. Abzunehmen sind Prozessabbruch an jedem Schreib-/Sync-Schritt, idempotente Wiederholung, Serverausfall während Übertragung, beidseitige Änderung, voller Datenträger, beschädigter Spiegel, Benutzer-Sperrung, Uhrmanipulation und vollständige Wiederherstellung.

## 10. Update und Lieferkette

`update_quellen.py` dokumentiert Offline-Update über lokale `.rlupdate` oder internen Update-Ordner. Signatur, Produkt, Komponente und Prüfsummen laufen über den zentralen Update-Kern. Das entspricht `AGENTS.md`.

Abzunehmen sind: manipuliertes Manifest, fremde/ungültige Signatur, Produkt-/Komponentenverwechslung, Hash-/Größenabweichung, ZIP Slip, absolute/UNC-/Laufwerk-/ADS-Pfade, Case-/Unicode-Kollisionen, Symlink/Junction/Reparse Point, ZIP-Bombe, Abbruch in Journal/Rollback, paralleles Update, Schema-Rückweg und Server-Update.

## 11. Dokumentationsstand und Performance

Historisch/überholt:
- `AUDIT_REPORT.md`
- `BUGS.md`
- `OPEN_ISSUES.md`
- `PERFORMANCE_REPORT.md`
- `TEST_COVERAGE.md`

Diese nennen 17.11.2026, `ba3cdc2`, Version 0.9.372. Der Messbericht vom 03.12. basiert auf 0.9.629, also 22 Versionen vor aktuellem `main`.

Der Messbericht 03.12. dokumentiert als Baseline:
- 500 Positionen / 5.224 Teile: Optimieren kalt ca. 5,5 s, warm ca. 0,145 s
- Kalkulation kalt ca. 0,62 s, warm ca. 0,074 s
- Nesting 500 Teile, 6/12 m ca. 1,53 s
- 1.200 Teile / sechs Abmessungen ca. 2,37 s
- 10.000 Angebote: Liste ca. 118 ms, Suche ca. 180 ms im Einbenutzerfall
- 25 Benutzer: damalige P95-Liste ca. 2,0 s, Ändern ca. 642 ms

Das sind keine Messwerte für 0.9.651. Neue Baseline mit gleichen Daten/Fingerabdrücken erstellen. Vorher/Nachher Median/P95, Speicher und bitgleiche Ergebnisse ausweisen.

## 12. Repository-Sichtbarkeit

GitHub meldet `private=false` und `license=null`. Quellcode ist öffentlich einsehbar; eine erkannte Lizenz ist nicht hinterlegt. Öffentlich einsehbar bedeutet nicht automatisch freie Nutzung. Patrick muss entscheiden, ob das Repository öffentlich bleiben soll. Keine KI darf die Sichtbarkeit selbst ändern. Vor einer Umstellung Claude-/Copilot-Zugänge, Actions, Releases und das separate Update-Repository prüfen.

## 13. Befundregister

| ID | P | Befund | Status |
|---|---|---|---|
| A9-01 | P1 | Staffel-Prüfsumme listet nicht alle möglichen rechenrelevanten Kopffelder | Auslassung belegt; Preisfolge je Feld reproduzieren |
| A9-02 | P1 | Vollständiger Angebotskopf je Staffel fehlt | Funktionslücke |
| A9-03 | P1 | Eigenständiger Versand-/Status-/Auftragslebenszyklus je Staffel fehlt | Funktionslücke |
| A9-04 | P1 | Allgemeine Zusatzarbeiten werden aus Staffel-Lauf entfernt | Bewusstes Verhalten; fachliche Entscheidung nötig |
| A9-05 | P2 | `rabatt` hat unterschiedliche Bedeutungen | Namenskollision belegt |
| A9-06 | P2 | `bemerkung` hat unterschiedliche Bedeutungen | Namenskollision belegt |
| A9-07 | P2 | Keine erkennbare Versionssperre je Staffel | Codepfad ohne erwartete Version; paralleler Test nötig |
| A9-08 | P1 | Teile ohne Maße können zu kurze Gitterbox erhalten | Konkreter Fall in offenem PR #821 |
| A9-09 | P1 | ERP-Prüfliste kann aktives Widget während Signal löschen | Konkreter Supportfall; Fix in PR #819 |
| A9-10 | P2 | 3D-/Angebotsdokument-Rendering unnötig teuer | Supportfall; Optimierung in PR #819 |
| A9-11 | P2 | Audit-/Performance-/Testberichte veraltet | Versions-/Datumsangaben belegt |
| A9-12 | P2 | Datenbank-Docstring nennt SQLite als Hauptdatei | Dokumentationswiderspruch belegt |
| A9-13 | P2 | Repository öffentlich, keine Lizenz erkannt | GitHub-Metadaten belegt; Entscheidung Patrick |
| A9-14 | P2 | Notbetrieb/Server/Update benötigen weitere Fehler-/Windows-Abnahmen | Abnahmelücke; keine konkrete Sicherheitslücke behauptet |
| A9-15 | P2 | STEP-Kundendateien hier nicht ausgeführt | Prüfumgebungsgrenze |
| A9-16 | P2 | Performance-Baseline 0.9.629 statt 0.9.651 | Versionsabstand belegt |

## 14. Fazit

Keine pauschale Generalüberholung. Die nächsten sinnvollen Schritte sind: offene PRs #819/#821 prüfen, Staffel-Prüfsumme feldweise absichern, C-2026-005 aus PR #820 weiterführen, allgemeine Zusatzarbeiten fachlich entscheiden, Datenbank-/Notbetrieb-/Update-Fehlerfälle praktisch testen und Berichte aktualisieren.

**Keine Programmänderung, kein Merge und keine Änderung an offenen PRs wurde durch diese Prüfung vorgenommen.**
