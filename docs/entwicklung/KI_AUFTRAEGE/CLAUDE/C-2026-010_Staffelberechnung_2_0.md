> **Kennung:** C-2026-010 (von Patrick am 11.12.2026 als „C-2026-009“ geschickt; C-2026-009 ist bereits „Intelligente Berechnungssteuerung“).
> **Freigabestatus:** **freigegeben** und **umgesetzt**. Paket A (Audit und Baseline) beauftragt 11.12.2026, Bericht: [docs/system-audit/STAFFEL_2_0_PAKET_A.md](../../../system-audit/STAFFEL_2_0_PAKET_A.md). Pakete B–F von Patrick am 11.12.2026 freigegeben („Alle Empfehlungen freigeben“) und gemergt: D #880 (0.9.698), B #884 (0.9.699), C #885 (0.9.700), E #886 (0.9.701), F #889 (0.9.702). Abschluss: [docs/system-audit/STAFFEL_2_0_ABSCHLUSS.md](../../../system-audit/STAFFEL_2_0_ABSCHLUSS.md).

# C-2026-010 – Entwicklungsauftrag: Staffelberechnung 2.0
## Benutzeroberfläche modernisieren, Rechenabläufe optimieren und die Staffel fachlich robuster machen

**Projekt:** Rohrlaser-Kalkulation  
**Repository:** `patrickbrundiers-dev/Rohrlaser-Kalkulation-`  
**Adressat:** Claude (Entwicklung)  
**Priorität:** Hoch  
**Arbeitsmodus:** Controlled Development – erst aktueller Stand und Baseline, dann Umsetzung in getrennten Paketen  
**Schwerpunkte:** UI/UX, Staffel-Rechenlogik, Performance, Preisrichtigkeit, Regression

---

# 1. Ziel des Auftrags

Der Bereich **Staffeln** soll auf ein neues Niveau gebracht werden. Die Bedienung soll übersichtlicher, moderner und schneller werden. Gleichzeitig soll die Berechnung mehrerer Mengenstufen effizienter ablaufen, ohne dass Preise, Materialverbrauch, Schnittpläne oder Fertigungszeiten ungenauer werden.

Die Staffel soll für den Anwender auf einen Blick verständlich machen:

- Welche Mengenstufen sind angelegt?
- Welche Positionen und Sätze gehören zu jeder Stufe?
- Was kostet eine Einheit bzw. ein Satz?
- Wie hoch ist der Gesamtpreis?
- Wie entwickeln sich Selbstkosten, Gewinn und Marge?
- Welche Stufe ist veraltet, fehlerhaft oder noch nicht gerechnet?
- Welche Einstellungen weichen vom Hauptangebot ab?
- Was ändert sich, wenn eine Menge oder ein Preis geändert wird?
- Welche Berechnungen wurden tatsächlich neu ausgeführt?

**Leitbild:** Die Staffel ist ein eigener, nachvollziehbarer Mengenlauf je Stufe – mit einer gemeinsamen technischen Datenbasis und einer einheitlichen Kalkulationslogik. Der Benutzer soll nicht durch technische Einzelheiten navigieren müssen, um Preise sicher vergleichen zu können.

## 1.1 Verbindliche Qualitätsziele

1. Keine zweite Kalkulationslogik neben `rechnen.optimieren` und `rechnen.kalkulation`.
2. Keine Änderung an bestehenden Formeln, Rundungen, Toleranzen oder fachlichen Regeln ohne gesonderte Freigabe.
3. Identische Eingaben müssen identische Ergebnisse liefern – kalt, warm, nach Neustart und unter paralleler Nutzung.
4. Eine Änderung darf nur die davon abhängigen Staffelberechnungen invalidieren.
5. Die Oberfläche darf keine vollständigen Berechnungen allein durch Reiterwechsel, Sortieren oder Darstellungsänderungen auslösen.
6. Ergebnisse und Status müssen immer zum sichtbaren Eingabestand gehören.
7. Keine automatische Anlage oder Veränderung von Mengenstufen ohne ausdrückliche Benutzeraktion.
8. Vorhandene Funktionen aus C-2026-005 und C-2026-008 erhalten und weiterverwenden.

---

# 2. Aktueller Repository-Stand und bereits vorhandene Funktionen

Die Analyse wurde anhand des GitHub-Repositorys `patrickbrundiers-dev/Rohrlaser-Kalkulation-` und der aktuell abrufbaren Dateien durchgeführt. Claude muss vor Beginn den aktuellen `main`-Commit, die Programmversion, offene PRs und parallel laufende Änderungen erneut erfassen. Historische Auditstände dürfen nicht als heutiger HEAD ausgegeben werden.

## 2.1 Bereits vorhandene Staffel-Funktionen

Folgende Funktionen sind bereits vorhanden und dürfen nicht parallel neu gebaut werden:

### Angebots-/Staffelmodell
- Eigene Staffelstufen mit mehreren Mengenzeilen je Stufe.
- Mengen je Position bzw. Satz.
- Eigene Kalkulations- und Angebotsdaten je Stufe.
- Herkunft von Werten: wie Hauptangebot, individuell oder berechnet.
- Übernahme aus dem Hauptangebot mit Vorschau.
- Zurücksetzen auf Hauptangebotswerte.
- Versionsprüfung und transaktionales Speichern der Stufe.
- Eigene Frachtziele und Frachtberechnung je Stufe.
- Materialpreise je Abmessung.
- Eigene Zukauf-Einstandspreise und Preis-von-Hand-Felder mit Begründung.
- Eigene Staffel-Sonderwerte unter „Erweitert“.

### Berechnung
- `staffeln.rechnen_alle(...)` als zentraler Mengenlauf.
- `staffeln.stufe_lauf(...)` bzw. die darin aufgerufene zentrale Optimierung und Kalkulation.
- `rechnen.optimieren(...)` und `rechnen.kalkulation(...)` als gemeinsamer Rechenkern.
- Eigene Stangenoptimierung pro Stufe.
- Eigene Material-, Fertigungs-, Rüst-, Zusatz- und Frachtwerte.
- Preisbildung über `staffel_bepreisen` und die zentrale Preisschicht.
- Prüfsumme über gemeinsame und stufenspezifische Eingaben.
- Übernahme unveränderter Stufen aus den vorherigen Ergebnissen (`alt`).
- Berechnung ohne Mengenlauf für reine Preis-/Vergleichsansichten (`ohne_lauf=True`).

### Oberfläche und Ausgabe
- Stufenübersicht mit Status, Prüfung, Fracht, Einzelangebot und Vorgang.
- Stufendialog mit Positionen, Kalkulation, Schnittplan, Einstellungen und Übersicht.
- Angebotsdaten je Stufe.
- Vergleichsansicht mit Abweichungen in Euro und Prozent.
- Staffelkurve.
- Einzelangebot erstellen/öffnen, PDF, E-Mail, Beauftragen und neue Fassung.
- Angebotsübersicht mit eingerückten Staffel-Einzelangeboten.
- Speichern mit Versionsprüfung in einer Transaktion.

### Relevante Dateien
- `programm/rohrlaser/staffeln.py`
- `programm/rohrlaser/staffel_seite.py`
- `programm/rohrlaser/staffel_vergleich.py`
- `programm/rohrlaser/staffel_angebotsdaten.py`
- `programm/rohrlaser/staffel_einzelangebot.py`
- `programm/rohrlaser/rechnen.py`
- `programm/rohrlaser/optimierung.py`
- `programm/rohrlaser/angebot_fenster.py`
- `programm/rohrlaser/angebot_ui.py`
- `programm/rohrlaser/angebot_spalten.py`
- `programm/rohrlaser/angebot_oben.py`
- `programm/rohrlaser/leistung.py`
- `programm/rohrlaser/diagnose.py`

Die tatsächlichen Aufrufketten müssen im aktuellen Code verfolgt werden. Die Liste ist ein Einstieg, keine vollständige Dateiliste.

## 2.2 Bereits erledigte Projekte, die nicht wiederholt werden sollen

### C-2026-005 – Staffel als vollständiges Einzelangebot
P1 bis P6-G sind laut GitHub-Historie umgesetzt bzw. abgeschlossen. Dazu gehören insbesondere:
- Eigene Angebotsdaten und Feldherkunft.
- Eigenständige Angebotskonfiguration.
- Staffel-Fracht.
- Eigene Kennung `S1`, `S2` usw.
- Einzelangebot aus einer Staffel erzeugen.
- PDF, E-Mail und Versandverlauf über die vorhandene Angebotskette.
- Beauftragung über den normalen Auftragsweg.
- Vergleichsansicht.
- Oberfläche mit Nummer, Status und Aktionen.
- Sicherung/Wiederherstellung und Abnahmetests mit 20 Stufen.

**Diese Funktionen nicht neu planen oder ersetzen.** Die vorhandene Umsetzung soll visuell und funktional verbessert werden, nicht durch eine zweite Architektur.

### C-2026-008 – Transaktionssicherheit
Die Stufe speichert Angebotsdaten, Einstellungen, Materialpreise und Mengen bereits gemeinsam in einer Transaktion mit Versionsprüfung. Diese Sicherheit muss erhalten bleiben.

### Rechenkern-Audit / Staffel-Performance
Der Audit `docs/system-audit/RECHENKERN_2_2411.md` dokumentiert:
- Ursprünglich wurde die Schnittzeit je Position für jede Stufe erneut berechnet.
- Das wurde mit `rechnen.schnittzeiten_teilen` und `rechnen.SCHNITTZEITEN_TEILEN` gezielt behoben.
- Im damaligen L-Benchmark sank die Zahl der Schnittzeitberechnungen bei sechs Stufen von 1.200 auf 204.
- Die Stangenoptimierung muss weiterhin je Stufe laufen, weil die Menge den Schnittplan und Materialverbrauch beeinflusst.
- Parallele Staffelberechnung in Hilfsprozessen wurde damals bewusst nicht umgesetzt: unterschiedliche Hash-Reihenfolgen könnten die Reihenfolge von Gleitkomma-Summen und damit die Bitgleichheit verändern.

Diese Ergebnisse sind Ausgangsbasis und müssen auf dem aktuellen Stand reproduziert werden. Bereits erledigte R1-Optimierung nicht zurückbauen.

## 2.3 Bekannte Performance-Messung mit 20 Stufen

`tests/test_staffel_p6_abnahme.py` enthält einen vorhandenen 20-Stufen-Test. Der dokumentierte Messlauf erfasste:
- Mengenlauf: etwa 0,69 s
- Anzeige ohne Einzelangebot: etwa 0,049 s
- Anzeige mit Einzelangebot: etwa 0,053 s
- Vergleich: etwa 0,004 s
- Einzelangebot erstellen: etwa 0,72 s

Das sind historische Referenzwerte des damaligen Testsystems, keine Garantie für den heutigen Stand. Claude muss den Benchmark auf dem aktuellen `main` erneut ausführen und die Messbedingungen dokumentieren.

---

# 3. Phase 0 – Aktuellen Stand, UI und Berechnungsabläufe vollständig analysieren

Vor Änderungen ausschließlich analysieren und messen.

## 3.1 GitHub und parallele Arbeiten

1. Aktuellen `main`-Commit, Programmversion und Datenbankschema dokumentieren.
2. Offene und kürzlich gemergte PRs zu Staffeln, Angebotsfenster, Kalkulation, Performance und UI prüfen.
3. Prüfen, ob neue Änderungen in `staffel_seite.py`, `staffeln.py`, `staffel_vergleich.py` oder `rechnen.py` noch nicht in den historischen Auditberichten stehen.
4. Keine bereits erledigte P6-/Paketfunktion erneut bauen.
5. Keine fremden Branches überschreiben.
6. Vor Schemaänderungen, neuen Tabellen oder einer Änderung der Angebots-/Staffelarchitektur einen separaten Plan vorlegen und Patricks Freigabe abwarten.

## 3.2 UI-Bestandsaufnahme

Den gesamten Staffelbereich vom Hauptangebot bis zum Einzelangebot untersuchen:

- Hauptreiter „Staffeln“.
- Stufenübersicht und Tabellenmodell.
- Stufendialog.
- Reiter Angebotsdaten.
- Positionen/Mengen.
- Kalkulation.
- Schnittplan/Stangen.
- Einstellungen und „Erweitert“.
- Materialpreise.
- Übersicht/Kosten.
- Vergleichsansicht.
- Staffelkurve.
- Einzelangebot-Aktionen.
- Fehlermeldungen, Status und Fortschrittsanzeige.
- Verhalten bei kleinen und großen Bildschirmauflösungen.
- Tastaturbedienung, Fokus und Tab-Reihenfolge.
- Verhalten bei 1, 5, 10 und 20 Stufen.
- Verhalten bei mehreren Mengenzeilen innerhalb einer Stufe.

Für jeden Bereich dokumentieren:
- Was ist verständlich?
- Was ist zu breit, zu hoch oder zu verschachtelt?
- Wo muss zu viel gescrollt werden?
- Welche Kennzahlen fehlen?
- Wo sind gleiche Informationen mehrfach dargestellt?
- Wo sind Aktionen schwer auffindbar?
- Welche Tabellen sind schwer lesbar?
- Welche Eingaben sind fehleranfällig?
- Welche Aktualisierung löst unnötig Rechenarbeit aus?

## 3.3 Berechnungslandkarte

Alle Aufrufwege für eine Staffel verfolgen:

1. Änderung einer Mengenzeile.
2. Änderung der Stufeneinstellungen.
3. Änderung von Angebotskopf oder Stammdaten.
4. Klick auf „Staffelpreise rechnen“.
5. automatischer Hintergrundlauf.
6. Öffnen einer Stufe.
7. Wechsel zwischen Reitern.
8. Öffnen der Kalkulations-/Stangen-/Übersichtsansicht.
9. Vergleichsansicht.
10. Staffelkurve.
11. Frachtberechnung.
12. Einzelangebot erzeugen.
13. PDF und E-Mail.
14. Hauptangebots-PDF.

Für jeden Aufruf festhalten:
- Startfunktion und Aufruferkette.
- Rechenstufe und Verbraucher.
- Eingaben und Fingerprint.
- Cache-/Merker-Treffer.
- Anzahl Optimierungen.
- Anzahl Kalkulationen.
- Anzahl Schnittzeitberechnungen.
- Anzahl Preisbildungsdurchläufe.
- Anzahl Datenbankabfragen.
- Laufzeit und CPU-Zeit.
- Ergebnis-Fingerprint.
- Ob das Ergebnis tatsächlich angezeigt oder verwendet wird.

**Ergebnis Phase 0:** UI-Audit, Berechnungslandkarte, Benchmark-Baseline, konkrete Fehler-/Verbesserungsliste und priorisierter Umsetzungsplan. Noch keine Änderung an Rechenformeln.

---

# 4. UI-Zielbild – Staffelbereich als moderner Arbeitsbereich

Die vorhandene Oberfläche soll weiterentwickelt werden. Keine neue parallele Staffelverwaltung erstellen.

## 4.1 Hauptansicht: klare Staffelübersicht

Die Hauptansicht soll die wichtigsten Informationen ohne ständiges Wechseln zwischen Unterreitern sichtbar machen.

### Kopfbereich
Oben eine kompakte Kennzahlenleiste mit:
- Anzahl der Stufen.
- Anzahl gültig gerechnet.
- Anzahl veraltet/noch zu rechnen.
- niedrigster Stück-/Satzpreis.
- höchster Stück-/Satzpreis.
- Gesamtpreis der ausgewählten Stufe.
- Bezugsstufe für den Vergleich.

Keine Kennzahl anzeigen, wenn sie nicht aus gültigen Ergebnissen abgeleitet werden kann. Fehlerhafte oder veraltete Stufen dürfen nicht mit alten Preisen als aktuell erscheinen.

### Stufentabelle

Vorgeschlagene Spalten:

| Spalte | Inhalt |
|---|---|
| Kennung | Stufe 1 / S1 usw. |
| Bezeichnung | frei gewählter Name |
| Mengen | Positionen/Sätze und jeweilige Menge |
| Einheitspreis | Stück- bzw. Satzpreis |
| Gesamt netto | gesamter Nettopreis der Stufe |
| Selbstkosten | Summe der relevanten Kosten |
| Gewinn | absoluter Gewinn |
| Marge | nachvollziehbar berechnete Marge |
| Material | Materialkosten |
| Fertigung | Fertigung und Rüsten |
| Fracht | Betrag bzw. Status |
| Status | Entwurf, aktuell, veraltet, Fehler, Einzelangebot/Status |
| Einzelangebot | Nummer, falls vorhanden |

Die Tabelle soll konfigurierbare Spaltenbreiten, Sortierung, Auswahl, verständliche Tooltips und eine gute Darstellung bei vielen Stufen haben.

Nicht jede Spalte muss dauerhaft sichtbar sein. Häufig benötigte Werte sollen standardmäßig sichtbar sein; Detailwerte können über Spaltenauswahl oder Detailbereich eingeblendet werden.

### Aktionsleiste

Aktionen klar nach ihrer Funktion gruppieren:
- **Stufe anlegen**
- **Stufe bearbeiten**
- **Stufe kopieren**
- **Stufe löschen**
- **Mengen bearbeiten**
- **Staffelpreise rechnen**
- **Vergleich**
- **Einzelangebot** (bestehendes Menü mit Öffnen, Erstellen, PDF, E-Mail, Beauftragen und Fassung)

Löschen und Überschreiben mit Rückfrage. Keine Aktion darf still andere Stufen ändern.

## 4.2 Detailbereich zur ausgewählten Stufe

Nach Auswahl einer Stufe soll ein gut strukturierter Detailbereich die wichtigsten Informationen zeigen.

Oben:
- Stufenkennung und Bezeichnung.
- Status und letzter Rechenstand.
- Gesamtpreis netto/brutto.
- Preis je Stück bzw. Satz.
- Selbstkosten, Gewinn und Marge.
- Hinweis auf individuelle Werte und Abweichungen zum Hauptangebot.

Darunter klar getrennte Bereiche:
1. Mengen und Positionen.
2. Kalkulation und Kostenstruktur.
3. Material/Stangen/Schnittplan.
4. Einstellungen und Angebotsdaten.
5. Prüfung und Hinweise.
6. Historie/Einzelangebot.

Die Oberfläche darf nicht alle Detailtabellen gleichzeitig in voller Höhe darstellen. Stattdessen gezielte Unterbereiche, ausklappbare Details oder eine klare Detailnavigation.

## 4.3 Stufen-Editor: Eingaben vereinfachen

Der Stufendialog soll in der Bedienung konsequent vereinheitlicht werden.

### Mengen- und Positionstabelle
- Eine Zeile je Satz oder Position.
- Auswahl, ob die Position in dieser Stufe enthalten ist.
- Menge ab und Menge bis.
- Menge im Hauptangebot als Referenz.
- Zukauf-EK und Preis von Hand nur dort, wo fachlich relevant.
- Berechneter Stück-/Satzpreis und Gesamtpreis als nicht editierbare Ergebnisfelder.
- Einheit (Stück/Satz) immer eindeutig sichtbar.
- Eingabefehler direkt an der betreffenden Zelle anzeigen.
- Bei ungültiger Menge keine scheinbar gültigen Preise anzeigen.

### Einstellungen
- Häufig verwendete Werte zuerst.
- „Erweitert“ für seltene Sonderwerte beibehalten, aber verständlicher strukturieren.
- Feldherkunft direkt am Feld erkennbar: Hauptangebot, individuell, berechnet.
- Einheiten und Rechenwirkung direkt am Feld erklären.
- Werte des Hauptangebots dezent als Referenz zeigen.
- Individuelle Werte optisch unterscheidbar, aber nicht mit übertriebenen Farben.
- Materialpreise je Abmessung in einer eigenen übersichtlichen Tabelle.

### Angebotsdaten
- Bestehende P3-Funktionen beibehalten.
- Angebotsdaten, Lieferung, Zahlung, Fracht und Kalkulationswerte logisch gruppieren.
- Übernahme aus Hauptangebot mit Vorschau und Schutz individueller Werte erhalten.
- Änderungen des Hauptangebots sichtbar machen.
- Keine automatische Überschreibung individueller Einstellungen.

### Speichern und Rechnen
Die Aktionen eindeutig trennen:
- „Speichern“ – Eingaben speichern, ohne unnötig zu rechnen.
- „Speichern und rechnen“ – speichern und betroffene Stufe aktualisieren.
- „Abbrechen“ – nicht gespeicherte Änderungen verwerfen.
- Fortschritt und Abbruchmöglichkeit bei längeren Berechnungen.
- Bei paralleler Änderung verständlicher Versionskonflikt; keine stillen Überschreibungen.

## 4.4 Vergleichsansicht verbessern

Die bestehende Vergleichsansicht aus P6-E bleibt die fachliche Basis. Sie soll optisch und in der Bedienung verbessert werden.

- Stufen als Spalten oder alternativ als gut lesbare Zeilenansicht.
- Bezugsstufe eindeutig auswählbar.
- Unterschiede in Euro und Prozent.
- Marge als Prozentpunkte, nicht als missverständlicher Prozentwert.
- Niedrigster Preis und beste Marge nicht automatisch gleichsetzen.
- Kostenarten Material, Fertigung, Rüsten, Zusatzarbeiten, Gemeinkosten, Fracht und Zukauf getrennt zeigen.
- Lieferzeit, Zahlungsbedingungen und Status als kaufmännische Vergleichswerte.
- Fehlerhafte/veraltete Stufen klar markieren.
- Fehlende Werte mit „–“ und konkretem Grund darstellen, niemals schätzen.
- Die Ansicht muss ausschließlich gespeicherte Ergebnisse lesen und darf keinen Mengenlauf starten.

## 4.5 Visualisierung der Mengenentwicklung

Die Staffelkurve soll verständlicher werden:
- X-Achse: Menge.
- Y-Achse wählbar: Stück-/Satzpreis, Gesamtpreis, Selbstkosten oder Marge.
- Mengenpunkte anklickbar; Auswahl markiert die zugehörige Stufe.
- Bei mehreren Positionen/Sätzen eindeutig kennzeichnen, auf welche Einheit sich die Kurve bezieht.
- Fehlerhafte Stufen nicht mit falschen Werten verbinden.
- Keine interpolierten Preise als echte Kalkulation ausgeben.
- Bei Bedarf zweite Kurve für Selbstkosten und Verkaufspreis.
- Tooltip mit Menge, Preis, Gesamtpreis, Gewinn und Marge.
- Darstellung darf keine Neuberechnung auslösen.

## 4.6 Einheitliches UI-Design

Die Staffeloberfläche soll die vorhandenen modernen UI-Bausteine des Programms nutzen:
- gleiche Typografie und Abstände wie aktuelle Angebotsoberfläche,
- kompakte Kennzahlenkarten,
- klare Tabellenköpfe,
- ruhige Statusfarben,
- konsistente Buttons und Menüs,
- keine unnötigen Rahmen und verschachtelten Gruppen,
- gute Darstellung im Hell- und Dunkelmodus,
- keine horizontalen Scrollorgien bei normaler Bildschirmbreite,
- sinnvolle Mindestbreiten und flexible Größenverteilung.

Vorhandene `angebot_ui`-, Tabellen- und Stilkomponenten prüfen und wiederverwenden. Keine zweite Designbibliothek einführen.

**Vorher-/Nachher-Screenshots** für Hauptansicht, Stufendialog, Vergleich und 20-Stufen-Fall bereitstellen.

---

# 5. Algorithmus-Zielbild – Staffelberechnung effizienter und nachvollziehbarer machen

## 5.1 Rechenablauf fachlich in Stufen trennen

Der Mengenlauf muss klar zwischen gemeinsamen und mengenabhängigen Berechnungen unterscheiden.

### A. Gemeinsame Daten
Nur einmal je gültigem Eingabestand vorbereiten:
- Angebots-/Stammdatenkontext.
- Relevante Tabellen und wirksame Einstellungen.
- Geometrie-/STEP-Ergebnisse.
- Positionsgrunddaten.
- Schnittzeiten, soweit sie nachweislich unabhängig von der Stufenmenge sind.
- Material-/Profilgrunddaten.
- unveränderliche Vorbereitungsdaten.

### B. Je Stufe neu berechnen
Jede Stufe benötigt ihre eigene Rechnung, wenn die Menge oder eine stufenspezifische Eingabe den Ablauf beeinflusst:
- Szenario/Mengen auf Positionen und Sätze anwenden.
- Stangenoptimierung.
- Stangenbelegung und Verschnitt.
- Materialverbrauch.
- mengenabhängige Rüst- und Wechselzeiten.
- Mengen-/Staffelpreise.
- stufenspezifische Fracht, wenn deren Berechnungsbasis abweicht.
- Staffel-Sonderwerte, Mindestpreis und Mindestmarge.
- Endpreis, Gewinn und Marge.

### C. Nur bei Bedarf
- Detailansicht Kalkulation.
- Stangen-/Schnittplanvisualisierung.
- Vergleichstabelle.
- Diagramm.
- Einzelangebot/PDF/E-Mail.

Die Anzeige dieser Daten darf die fachliche Rechnung nicht erneut starten, wenn die Ergebnisse bereits gültig gespeichert sind.

## 5.2 Vorhandene Schnittzeit-Wiederverwendung erhalten

Die bereits implementierte gemeinsame Schnittzeitberechnung ist verbindlich zu erhalten.

Prüfen:
- Wird `rechnen.schnittzeiten_teilen` in jedem Staffel-Mengenlauf korrekt verwendet?
- Sind die Schlüssel weiterhin vollständig und fachlich richtig?
- Werden nur tatsächlich mengenunabhängige Schnittzeiten geteilt?
- Werden Maschinenwechsel, Wandstärke, Enden, Gehrung, Naht, Kontur und wirksame Schneiddaten korrekt berücksichtigt?
- Werden Änderungen der Schnittdaten oder der Maschine zuverlässig invalidiert?
- Bleibt die Gegenprobe für S/M/L und Konturangebote bitgleich?

Keine erneute Schnittzeitberechnung pro Stufe einführen, wenn die Eingaben identisch sind und der bestehende Nachweis gilt.

## 5.3 Gemeinsame Eingaben und Prüfsummen präzisieren

Aktuell bildet `staffeln._gemeinsam(...)` den gemeinsamen Fingerprint aus Angebotskopf, Positionen, Stammdaten, Tabellen, Einstellungen und Version. Die Positionen werden dabei weitgehend vollständig übernommen, abgesehen von technischen Identitätsfeldern.

Das ist auf mögliche Überinvalidierung zu untersuchen.

Aufgaben:
1. Für jede Positionsspalte nachvollziehen, welche Rechenfunktion sie tatsächlich liest.
2. Rechenrelevante Felder von Anzeige-/Text-/Organisationsfeldern unterscheiden.
3. Nur dann Felder aus dem gemeinsamen Fingerprint herausnehmen, wenn Tests beweisen, dass sie keinen Einfluss auf Mengenlauf, Preis, Fertigung oder Prüfstatus haben.
4. Neue Felder müssen standardmäßig sicher invalidieren, bis ihre Relevanz klassifiziert ist.
5. Bestehende `KOPF_FEST`, `KOPF_PREIS`, `KOPF_FRACHT`, `KOPF_RECHNEN`, `KOPF_NICHT_RECHNEN`, `KOPF_UEBER_EINST` und `KOPF_UEBER_STAMM` nicht umgehen.
6. Den Test `test_staffel_pruefsumme.py` erweitern, nicht ersetzen.

Ziel: Eine Änderung an einer reinen Bezeichnung oder UI-Notiz soll nicht den vollständigen Mengenlauf auslösen, sofern sie nachweislich keine fachliche Wirkung hat. Eine Änderung an Geometrie, Werkstoff, Profil, Wand, Maschine, Schneiddaten, Materialpreis oder einer sonstigen gelesenen Eingabe muss die betroffenen Ergebnisse zuverlässig invalidieren.

## 5.4 Mengenlauf-Schlüssel je Stufe nur einmal ermitteln

In `_rechnen_alle(...)` wird die Prüfsumme über `lauf_kennung(...)` verwendet, um alte Ergebnisse zu übernehmen und neue Mengenläufe zu bestimmen.

Prüfen:
- Wird dieselbe Kennung mehrfach pro Stufe berechnet?
- Kann die Kennung einmalig je Gruppe berechnet und im Lauf wiederverwendet werden?
- Werden `gruppieren`, `stufe_nummern`, Mengenvergleich und `vorher`-Zuordnung unnötig mehrfach durchlaufen?
- Werden dieselben Mengen-/Satzinformationen mehrfach aus Positionen abgeleitet?
- Werden identische Gruppen/Stufen innerhalb desselben Aufrufs mehrfach verarbeitet?

Wenn ja, lokale unveränderliche Vorbereitungsstrukturen erstellen und wiederverwenden. Keine globale Cache-Struktur einführen, wenn ein lokaler vorbereiteter Kontext ausreicht.

Abnahmekriterium: exakt gleiche Ergebnisse, weniger Fingerprint-/Vorbereitungsdurchläufe und messbar weniger Laufzeit bei 20/50/100 Stufen.

## 5.5 Preisbildung: doppelte Arbeit untersuchen

`staffel_bepreisen(...)` berechnet die Preisschicht aktuell sowohl mit den Sonderwerten der Stufe als auch neutral ohne diese Werte, um den Unterschied zur zentralen Angebotskalkulation zu ermitteln.

Das ist fachlich nachvollziehbar, kann aber bei vielen Stufen und Mengenzeilen einen relevanten Aufwand verursachen.

Auftrag:
1. Profilieren, wie viel Zeit `_bepreisen`, `preise_anwenden` und die neutrale Gegenrechnung benötigen.
2. Prüfen, ob gemeinsame Zwischenergebnisse zwischen neutraler und tatsächlicher Preisschicht sicher wiederverwendet werden können.
3. Prüfen, ob die neutrale Preisbasis einmal pro Stufe statt unnötig je Mengenzeile ermittelt werden kann.
4. Prüfen, ob die Aufteilung von pauschalen Nebenkosten, Mindestpreis, Mindestmarge, gestaffeltem Gewinn und Staffelrabatt dabei unverändert bleibt.
5. Nur eine mathematisch identische Optimierung übernehmen.
6. Bei jeder Änderung Gegenprobe gegen das normale Angebot und gegen die bisherige Staffelrechnung durchführen.

**Nicht erlaubt:** Die neutrale Gegenrechnung einfach entfernen oder durch eine Näherung ersetzen. Die Differenz zur zentralen Kalkulation muss weiterhin korrekt ausgewiesen werden.

## 5.6 Stufen mit mehreren Mengenzeilen

Eine Stufe kann mehrere Positionen und Sätze umfassen, die gemeinsam einen Auftrag bilden.

Prüfen:
- Wird eine Stufe mit mehreren Mengenzeilen wirklich als ein gemeinsamer Auftrag optimiert?
- Werden Material, Stangen, Rüstkosten und pauschale Nebenkosten korrekt auf die Mengenzeilen verteilt?
- Werden gemeinsame Mindestpreise und Mindestmargen korrekt aufgeteilt?
- Werden unterschiedliche Mengenbereiche und Satz-/Positionsarten korrekt behandelt?
- Wird die Fracht auf Basis der gesamten Stufe berechnet, nicht versehentlich je Zeile mehrfach?
- Werden Musterteile, Kundenmaterial, Zukaufteile, Baugruppen, Alternativen und Abruf-/Rahmenangebote korrekt berücksichtigt?

Die bestehende fachliche Regel „eine Stufe = ein gemeinsamer Mengenlauf“ ist zu erhalten.

## 5.7 Wiederverwendung zwischen Stufen nur bei identischen Abhängigkeiten

Nicht pauschal annehmen, dass zwei Stufen ähnliche Ergebnisse wiederverwenden dürfen.

- Gleiche Geometrie kann gemeinsame geometrische Grunddaten teilen.
- Gleiche Schnittzeit kann geteilt werden, wenn sämtliche gelesenen Eingaben identisch sind.
- Optimierungsergebnisse nur teilen, wenn sämtliche optimierungsrelevanten Eingaben inklusive Mengen, Maschine, Material, Stangenlänge, Strategie und wirksamen Regeln identisch sind.
- Preisbildung nur teilen, wenn Mengen, Stufenwerte, gemeinsame Eingaben und Preisschicht identisch sind.
- Gleiche Mengenzeilen in unterschiedlichen Stufen können bei identischem vollständigem Fingerprint ggf. wiederverwendet werden; dies muss mit einem eigenen Test nachgewiesen werden.

Keine ungeprüfte Wiederverwendung von Schnittplänen zwischen unterschiedlichen Mengen.

## 5.8 Parallelisierung nicht voreilig einführen

Die frühere Analyse hat parallele Staffelberechnung wegen möglicher Abweichungen in der Gleitkomma-Summenreihenfolge bewusst abgelehnt.

Daher:
- Zuerst algorithmische Doppelarbeit, Fingerprints, Datenaufbereitung und Wiederverwendung optimieren.
- Erst danach prüfen, ob eine parallele Berechnung fachlich sicher und deterministisch möglich ist.
- Falls Parallelisierung untersucht wird: identische Hash-/Sortierreihenfolge, feste Ergebniszusammenführung und bitgleiche Tests über wiederholte Läufe.
- Keine parallele Berechnung über Hilfsprozesse allein aufgrund einer theoretischen CPU-Auslastung.
- Keine gemeinsame Mutation von Eingaben oder Cache-Ergebnissen.

## 5.9 Fehler- und Statuslogik

Jede Stufe muss einen eindeutigen Zustand haben:
- nicht gerechnet,
- wird gerechnet,
- aktuell,
- veraltet,
- Fehler,
- abgebrochen.

Regeln:
- Alte Ergebnisse während einer Neuberechnung nicht als aktuell darstellen.
- Fehler einer Stufe dürfen die anderen Stufen nicht mit falschen Werten überschreiben.
- Bei Abbruch keine halbfertigen Ergebnisse als gültig speichern.
- Ein fehlender Materialpreis, eine fehlende Frachtberechnung oder eine ungültige Menge darf niemals durch einen geschätzten Wert ersetzt werden.
- Die Hauptangebots-PDF darf keine veralteten Staffelpreise als aktuelle Preise ausgeben.
- Einzelangebote dürfen nur aus einem konsistenten, geprüften Staffelstand erzeugt werden.

---

# 6. Berechnungsdiagnose und Performance-Werkzeuge

Vorhandene Werkzeuge verwenden und gezielt erweitern:

- `werkzeuge/rechen_benchmark.py`
- `werkzeuge/speicher_dauerlauf.py`
- `leistung.py`
- `diagnose.py`
- `tests/test_staffel_p6_abnahme.py`
- `tests/test_staffel_pruefsumme.py`

## 6.1 Messgrößen pro Staffelrechnung

Mindestens erfassen:
- Anzahl Stufen.
- Anzahl Mengenzeilen.
- Anzahl aktiver Positionen.
- Anzahl Teile.
- Anzahl Optimierungsläufe.
- Anzahl Kalkulationsläufe.
- Anzahl Schnittzeitberechnungen.
- Anzahl Cache-Treffer und Cache-Misses.
- Anzahl Preisbildungsdurchläufe (normal/neutral).
- Anzahl Datenbankzugriffe.
- Dauer je Stufe und insgesamt.
- Median, p90, p95 und längster Lauf.
- CPU-Zeit und RAM-Spitze.
- Anzahl Fehler und abgebrochener Läufe.

Diagnose darf keine vertraulichen Kundendaten, Geometrieinhalte oder Preise unnötig protokollieren. Technische Kennungen, Hashes, Funktionsnamen, Zähler und Zeiten genügen.

## 6.2 Benchmark-Szenarien

Mindestens:
- 1 Stufe / 1 Mengenzeile.
- 5 Stufen / je 1 Zeile.
- 20 Stufen / je 1 Zeile.
- 20 Stufen / mehrere Mengenzeilen je Stufe.
- 50 Stufen.
- 100 Stufen, sofern die fachlich definierte Obergrenze und UI dies zulassen.
- viele gleiche Positionen/Abmessungen.
- viele unterschiedliche Profile/Werkstoffe.
- mehrere Sätze.
- Baugruppen mit Unterbaugruppen.
- Zukaufteile und Normteile.
- Blechteile sowie Dreh-/Frästeile.
- Fracht je Stufe mit unterschiedlichen Zielen.
- individuelle Kalkulationswerte und Staffel-Sonderwerte.
- Materialpreise je Abmessung.
- Musterteile und Kundenmaterial.
- Alternativpositionen.
- fehlerhafte/unvollständige Stufen.

Je Szenario kalt und warm, mindestens drei Wiederholungen. Gleicher Rechner, gleiche Daten, keine konkurrierende Last.

---

# 7. Test- und Abnahmestrategie

## 7.1 Ergebnisgleichheit

Vorher-/Nachher-Vergleich muss mindestens diese Werte abdecken:
- Mengen und Zuordnung der Positionen/Sätze.
- Optimierungsergebnis und Stangenbelegung.
- Materialverbrauch und Verschnitt.
- Schnittzeiten und Maschinenzeiten.
- Rüstzeiten und Arbeitsgänge.
- Kostenarten.
- Netto, MwSt. und Brutto.
- Stück-/Satzpreis und Gesamtpreis.
- Gewinn und Marge.
- Mindestpreis und Mindestmarge.
- Fracht.
- Preis von Hand.
- Staffel-Sonderwerte.
- Status und Prüfhilfen.

Ergebnisse typgenau vergleichen. Keine Rundung vor dem Vergleich einführen. Bereits vorhandene Tests mit `repr`/Fingerprints weiterverwenden.

## 7.2 Änderungstests / Invalidierung

Für jedes relevante Feld:
1. Baseline berechnen.
2. Nur dieses Feld ändern.
3. Aufrufzähler zurücksetzen und neu messen.
4. Prüfen, welche Stufen neu berechnet werden.
5. Unabhängige Stufen müssen gültig bleiben.
6. Vollständige Neuberechnung ohne Cache als Referenz.
7. Ergebnisse vergleichen.

Fälle:
- Bezeichnung ändern.
- Lieferzeit/Text ändern.
- Menge einer Stufe ändern.
- Menge einer einzelnen Mengenzeile ändern.
- Position aktivieren/deaktivieren.
- Maschine ändern.
- Stangenlänge ändern.
- Profil/Werkstoff/Wand/Geometrie ändern.
- Schneiddaten ändern.
- Materialpreis ändern.
- Gewinn/Rabatt/Mindestpreis ändern.
- Frachtziel ändern.
- Zusatzarbeit ändern.
- Staffel-Sonderwert ändern.
- nur Darstellung/Spaltenbreite/Reiter ändern.

## 7.3 Parallelität und Stabilität

- Zwei Benutzer öffnen dieselbe Stufe und speichern nacheinander.
- Zwei Benutzer rechnen unterschiedliche Stufen desselben Angebots.
- Gleiche Stufe wird zweimal gleichzeitig angefordert.
- Hauptangebot ändert sich während des Staffel-Laufs.
- Benutzer ändert eine Menge während der Hintergrundrechnung.
- Programm wird während der Rechnung geschlossen.
- Datenbankverbindung fällt aus.
- Cache wird geleert oder ist beschädigt.
- Lauf wird abgebrochen.
- 500 aufeinanderfolgende Staffeländerungen zur Speicherprüfung.

Keine veralteten oder halbfertigen Ergebnisse übernehmen.

## 7.4 UI-Abnahmetests

- Hauptansicht bei 1280×720, 1920×1080 und 2560×1440.
- Hell- und Dunkelmodus.
- 1, 5, 20 und 50 Stufen.
- sehr lange Bezeichnungen und viele Mengenzeilen.
- Tastaturbedienung und Tab-Reihenfolge.
- Auswahl, Sortierung, Filter und Spaltenbreiten.
- Fehler-/Veraltet-/Berechnet-Status.
- Speichern, Abbrechen und Versionskonflikt.
- Einzelangebot erstellen und öffnen.
- Vergleich und Diagramm ohne neue Berechnung.
- keine horizontalen Scrollleisten für die wichtigsten Kennzahlen bei normaler Auflösung.

---

# 8. Priorisierte Umsetzungspakete

## Paket A – Audit und Baseline
- Aktuellen Stand prüfen.
- UI-Rundgang und Aufrufgraph erstellen.
- Performance messen.
- vorhandene Tests ausführen.
- konkrete Schwachstellen und Umsetzungsplan dokumentieren.
- Noch keine fachliche Änderung.

## Paket B – UI-Modernisierung Hauptansicht
- Kennzahlenkopf.
- überarbeitete Stufentabelle.
- klare Aktionsleiste.
- besserer Detailbereich.
- Status und Fehlerdarstellung.
- Vergleichsansicht optisch verbessern.
- vorhandene P6-Funktionen erhalten.

## Paket C – UI-Modernisierung Stufeneditor
- Mengen-/Positionstabelle vereinfachen.
- Einstellungen gruppieren.
- Herkunft je Feld verständlicher machen.
- „Erweitert“ strukturieren.
- Materialpreise übersichtlich.
- Speichern/Rechnen/Abbrechen klar trennen.
- Responsive Darstellung und Tastaturbedienung.

## Paket D – Algorithmus-Audit und lokale Wiederverwendung
- `lauf_kennung`-Mehrfachberechnungen messen.
- Gruppen-/Szenario-Vorbereitung prüfen.
- `_gemeinsam` auf Überinvalidierung prüfen.
- gemeinsame unveränderliche Daten einmal vorbereiten.
- vorhandene Schnittzeit-Wiederverwendung erhalten.
- lokale Wiederverwendung innerhalb eines Staffelaufrufs ergänzen, falls nachweislich nötig.

## Paket E – Preisbildungslogik optimieren
- normale und neutrale Preisbildung profilieren.
- gemeinsame Zwischenergebnisse identifizieren.
- doppelte Preisbildungsarbeit nur mathematisch identisch reduzieren.
- Mindestpreis, Mindestmarge, Gewinnstaffel, Rabatt und Nebenkosten absichern.
- Cent-genaue Gegenprobe gegen normales Angebot.

## Paket F – Last, Stabilität und Abschluss
- Benchmarks 1/5/20/50/100 Stufen.
- Parallel- und Abbruchtests.
- Speicher-Dauerlauf.
- UI-Rundgang und Screenshots.
- vollständiger Regressionstest.
- Abschlussbericht und Dokumentation.

Pakete getrennt umsetzen und reviewen. Keine gleichzeitige Änderung an UI, Datenmodell und Preisformeln ohne einzeln nachvollziehbare Tests.

---

# 9. Konkrete Abnahmekriterien

Der Auftrag gilt erst als erfolgreich, wenn:

### Oberfläche
- Die wichtigsten Staffelkennzahlen ohne Öffnen jeder Stufe sichtbar sind.
- Die Stufentabelle auch bei vielen Stufen übersichtlich bleibt.
- Eine Stufe mit wenigen klaren Aktionen bearbeitet und gerechnet werden kann.
- Herkunft und Status individueller Werte verständlich sind.
- Vergleich und Mengenentwicklung lesbar und eindeutig sind.
- Reiterwechsel und reine Anzeigeänderungen keine fachlichen Berechnungen auslösen.
- Bestehende Einzelangebotsfunktionen unverändert funktionieren.

### Berechnungslogik
- Jede Stufe wird fachlich korrekt als eigener Mengenlauf behandelt.
- Gemeinsame, mengenunabhängige Berechnungen werden nicht unnötig wiederholt.
- Die Schnittzeit-Wiederverwendung bleibt wirksam.
- Unveränderte Stufen werden aus gültigen Ergebnissen übernommen.
- Nur tatsächlich betroffene Stufen werden invalidiert.
- Keine veralteten Preise werden als aktuell angezeigt.
- Keine unvollständigen oder geschätzten Werte gelangen in PDF oder Einzelangebot.

### Performance
- Vorher-/Nachher-Messung für alle definierten Größen.
- Weniger unnötige Berechnungsaufrufe.
- Messbar weniger Zeit für die tatsächlich identifizierten Engpässe.
- Kein unverhältnismäßiger RAM-Anstieg.
- Keine Verschlechterung bei kleinen Angeboten zugunsten großer Extremfälle.

### Korrektheit
- Alle Preis- und Mengenwerte bitgleich, soweit die Berechnung unverändert bleibt.
- Staffel = normales Angebot bei identischen Eingaben und Mengen, Cent-genau gemäß bestehender Testdefinition.
- Alle bestehenden Staffeltests grün.
- Neue Tests für UI, Invalidierung, Wiederverwendung und Parallelität grün.
- Keine Regression bei Angebots-PDF, Einzelangebot, Fracht, Auftrag oder Auswertung.

---

# 10. Verbindliche Regeln für Claude

1. Zuerst aktuellen GitHub-Stand und offene PRs prüfen.
2. C-2026-005 P1–P6-G nicht erneut bauen.
3. C-2026-008 transaktionales Speichern und Versionsprüfung erhalten.
4. Vorhandene zentrale Kalkulation wiederverwenden.
5. Keine zweite Staffel- oder Angebotsarchitektur.
6. Keine Formeln, Toleranzen, Rundungen oder Preisregeln still ändern.
7. Keine Berechnung auslassen, die fachlich notwendig ist.
8. Keine geschätzten Preise oder stillen Fallbacks.
9. Keine automatische Anlage/Änderung von Stufen ohne Benutzeraktion.
10. Keine unkontrollierte Parallelisierung der Stufen.
11. Keine neuen globalen, unbegrenzten Caches.
12. Cache-Schlüssel müssen alle tatsächlichen Rechenabhängigkeiten enthalten.
13. UI-Darstellung und fachliche Berechnung strikt trennen.
14. Alle fachlichen Berechnungen bleiben lokal auf den Arbeitsplatz-PCs.
15. Server bleibt Infrastruktur und führt keine Kalkulation aus.
16. Keine externe Kommunikation, Cloud-KI oder externen Rechendienste ergänzen.
17. Keine Datenbankschemaänderung ohne gesonderten Plan und Freigabe.
18. Keine großen Modulumbauten ohne nachgewiesenen Nutzen.
19. Vorher-/Nachher-Benchmarks und Ergebnisgleichheit sind Pflicht.
20. Nach jedem Paket einen Bericht mit Commit, Dateien, Tests, Messwerten, Risiken und Screenshots liefern.

---

# 11. Erwarteter Abschlussbericht

Claude liefert nach Abschluss:

1. Aktueller Commit, Programmversion und Schema.
2. UI-Audit mit Screenshots vorher/nachher.
3. Liste der konkreten UX-Probleme und deren Behebung.
4. Berechnungslandkarte und Aufrufgraph.
5. Liste der gefundenen doppelten bzw. unnötigen Rechenschritte.
6. Erklärung der optimierten Algorithmen und mathematische Begründung.
7. Cache-/Prüfsummenänderungen und Invalidierungsregeln.
8. Benchmarktabellen für 1/5/20/50/100 Stufen.
9. Anzahl Optimierungen, Kalkulationen, Schnittzeitberechnungen und Preisbildungsdurchläufe vorher/nachher.
10. CPU-/RAM-Messungen.
11. Ergebnisgleichheit und vollständiges Testprotokoll.
12. Liste nicht umgesetzter Vorschläge mit Begründung.
13. Offene Risiken und Empfehlungen für den nächsten Schritt.

---

# 12. Startanweisung

**Claude beginnt ausschließlich mit Paket A.**

Zuerst den aktuellen Stand prüfen, alle Staffelbereiche durchgehen, den Rechenpfad aufzeichnen und die Performance messen. Danach einen konkreten Umsetzungsplan mit Screenshots, Befunden, Dateien, Risiken und messbaren Zielen vorlegen.

Erst danach die UI-Modernisierung und Algorithmusoptimierung paketweise umsetzen.

**Das gewünschte Endergebnis:** Eine moderne, übersichtliche Staffeloberfläche, in der alle Mengenstufen schnell verglichen und sicher bearbeitet werden können. Im Hintergrund rechnet das Programm nur das, was tatsächlich erforderlich ist, nutzt gemeinsame Berechnungsergebnisse intelligent und hält jede Stufe fachlich korrekt und nachvollziehbar.
