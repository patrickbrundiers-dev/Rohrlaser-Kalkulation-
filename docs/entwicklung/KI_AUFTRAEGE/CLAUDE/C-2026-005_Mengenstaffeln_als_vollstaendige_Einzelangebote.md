# C-2026-005 – Mengenstaffeln als vollständige Einzelangebote

**Projekt:** Rohrlaser Kalkulation  
**Auftraggeber:** Patrick Brundiers  
**Adressat:** Claude (Entwicklung)  
**Ausgangsbasis:** GitHub `patrickbrundiers-dev/Rohrlaser-Kalkulation-`, aktueller Stand beim Abruf am 04.12.2026  
**Untersuchter Code-Stand:** `fc59a322cbf9c92d895cee9cb7f08acd459ca058`  
**Status:** **freigegeben** (Patrick 04.12.2026, Entscheidungskarte „Alle Empfehlungen freigeben“: Variante B+, Nummer -S1, E3–E6 nach Empfehlung); Umsetzung P1–P8 je eigener PR  
**Priorität:** Hoch – Angebotswesen / Kalkulation

---

## 1. Ziel und fachliche Vorstellung

Die Mengenstaffel soll künftig nicht mehr nur eine zusätzliche Preisübersicht innerhalb eines Hauptangebots sein.

**Jede Staffelstufe soll sich wie ein eigenes, vollständiges Angebot rechnen und bedienen lassen – mit den gleichen Einstellungs- und Angebotsmöglichkeiten wie ein normales Angebot.**

Beispiel:

Ein Kunde fragt 10, 25, 50 und 100 Stück an. Im Angebot werden vier Staffelstufen angelegt:

- Staffel 1: 10 Stück
- Staffel 2: 25 Stück
- Staffel 3: 50 Stück
- Staffel 4: 100 Stück

Jede dieser vier Stufen muss unabhängig kalkulierbar sein. Für jede Staffel sollen die normalen Angebotsparameter vollständig zur Verfügung stehen. Es darf nicht sein, dass eine Einstellung nur im Hauptangebot existiert und deshalb ungewollt für alle Staffeln gilt.

Die Staffel soll alle Positionen, Stammdaten und technischen Ausgangsdaten des Hauptangebots übernehmen können. Ihre Angebots- und Kalkulationseinstellungen müssen aber eigenständig sein.

**Leitgedanke:** Eine Staffel ist ein eigenständiges Angebots-Szenario mit eigener Menge, eigener Kalkulation, eigenen Konditionen und eigenem Angebotsergebnis. Das Hauptangebot dient als Ausgangspunkt und Vorlage, nicht als dauerhaft bindende Konfiguration.

## 2. Bestandsaufnahme des vorhandenen Codes

Die folgenden Feststellungen stammen aus dem untersuchten Repository-Stand. Claude muss vor Beginn prüfen, ob sich `main` inzwischen verändert hat.

### 2.1 Bereits vorhandene Umsetzung

Die Staffel-Funktion ist bereits deutlich umfangreicher als eine einfache Mengen-Preis-Tabelle:

- `programm/rohrlaser/staffeln.py`
  - eigener Mengenlauf je Stufe
  - eigene Optimierung und Kalkulation
  - Mengenzeilen je Position oder Satz
  - mehrere Mengenzeilen können gemeinsam als ein Auftrag gerechnet werden
  - eigene Preis-/Kalkulationswerte und Prüfsumme
  - Materialpreise je Abmessung
  - eigene Fracht, Skonto, Rüst- und Zusatzwerte
  - Preis von Hand und Zukauf-Einstand mit Protokoll
- `programm/rohrlaser/staffel_seite.py`
  - eigener `StufeDialog`
  - Reiter Positionen, Kalkulation, Schnittplan, Einstellungen und Übersicht
  - Mengen einer Stufe können je Position/Satz bearbeitet werden
  - Einstellungen können vom Hauptangebot abweichen
- `programm/rohrlaser/datenbank.py`
  - getrennte Tabellen `staffel_stufen` und `staffeln`
  - Schema-/Migrationslogik für Stufen
- `programm/rohrlaser/pdf.py`
  - Staffelpreise werden im Angebots-PDF dargestellt
- `programm/rohrlaser/bg_prozess.py`
  - Mengenläufe für Baugruppenvarianten bzw. Mengen
- `programm/rohrlaser/angebot.py`
  - enthält den normalen Angebotskopf und die normalen Kalkulationsfelder als Referenz für den Funktionsumfang.

### 2.2 Wichtige Architekturgrenze im aktuellen Stand

Die vorhandene Staffel ist zwar wie ein eigenes Angebot aufgebaut, bleibt technisch aber eine **Unterstruktur des Hauptangebots**:

- Sie übernimmt die Positionen und viele Stammdaten aus dem Hauptangebot.
- Leere Staffelwerte bedeuten vielfach ausdrücklich „Wert des Hauptangebots“.
- Die Staffel besitzt eine eigene Auswahl an Feldern, aber nicht automatisch den vollständigen Angebotskopf.
- Die Prüfsumme und der Mengenlauf berücksichtigen eine Kombination aus Hauptangebotsdaten und Staffelwerten.
- Das Ergebnis wird als Staffelpreis in das Hauptangebot eingebettet und im normalen Angebots-PDF als Staffelblock ausgegeben.

Das ist die zentrale Lücke gegenüber Patricks Ziel: Die Staffel ist derzeit kein vollständig unabhängiges Angebotsobjekt mit sämtlichen normalen Angebotsfunktionen.

### 2.3 Bereits vorhandene Felder und Funktionen, die geprüft werden müssen

In `staffeln.py` existieren unter anderem:

- `EINSTELLUNG_FELDER`
- `LAUF_FELDER`
- `STAFFEL_EXTRA`
- `HAUPT`
- `ERWEITERT`
- `EINST_LAUF`
- `EINST_LAENGEN`
- `EINST_NICHT_RECHNEN`
- `stufe_rechnen(...)`
- `stufe_bepreisen(...)`
- `rechnen_alle(...)`
- `stufe_kennung(...)`

Die aktuelle Feldaufteilung ist nicht einfach blind zu erweitern. Sie muss gegen den kompletten Angebotsumfang abgeglichen werden.

In `angebot.py` sind insbesondere Angebotskopf und Kalkulation zu berücksichtigen. Dazu gehören neben Gewinn und Zuschlägen auch Maschine, Stangenlänge, Fracht, Zahlungsbedingungen, Kundenreferenz, Projekt, Lieferzeit, Materialvorgabe, Mindestauftragswert, Muster-Darstellung, Abruf-/Rahmenangebot, Verpackung, Werkszeugnis, einmalige Rüst-/Programmierzeile, Teilbestellvorbehalt, lose Einzelteile einer Schweißbaugruppe, Sprache, Ansprechpartner, Lieferadresse sowie sämtliche Kalkulationsfelder.

Nicht jedes Feld muss fachlich zwingend je Staffel abweichbar sein. Claude muss aber jedes Feld einzeln klassifizieren und begründen, statt es stillschweigend wegzulassen.

---

## 3. Soll-Verhalten

### 3.1 Vollständige Eigenständigkeit der Staffel-Konfiguration

Jede Staffel erhält eine vollständige, eigene Konfiguration auf Basis des normalen Angebots.

Beim Anlegen einer Staffel werden die aktuellen Werte des Hauptangebots als **Startkopie** übernommen. Danach kann Patrick die Staffel unabhängig ändern.

Wichtig:

- Eine spätere Änderung im Hauptangebot darf eine bereits individuell bearbeitete Staffel nicht unbemerkt überschreiben.
- Es muss klar erkennbar sein, welche Werte von der Vorlage übernommen wurden und welche individuell abweichen.
- Es muss eine gezielte Funktion geben: „Werte aus Hauptangebot übernehmen“.
- Diese Übernahme muss eine Vorschau bzw. Bestätigung bieten und darf individuelle Werte nicht ungefragt löschen.
- Es muss möglich sein, eine Staffel auf den aktuellen Stand des Hauptangebots zurückzusetzen.
- Die Herkunft eines Wertes muss nachvollziehbar sein: Vorlage, individuell geändert oder systemseitig berechnet.

### 3.2 Vollständiger Angebotsumfang je Staffel

Prüfe und ermögliche – soweit fachlich sinnvoll – die normalen Angebotsfunktionen je Staffel:

**A. Angebotskopf und Kundenangaben**
- Kunde, Kundennummer und Ansprechpartner
- Kundenreferenz / Anfragezeichen
- Projekt / Bauvorhaben
- Lieferadresse
- Angebotsdatum und Lieferzeit
- Lieferbedingungen und Freitext
- Bearbeiter
- Sprache des Angebots
- Angebotsbemerkung

**B. Technische und fertigungsspezifische Grundlagen**
- Maschine
- Standard-Stangenlänge
- Lieferlängenwahl und automatische Längenoptimierung
- Materialvorgabe / Kundenmaterial
- Verpackung
- Werkszeugnis
- Musterteil-Darstellung
- Rüst- und Programmierkosten als Stückpreis oder separate Angebotszeile
- Schweißbaugruppen- und Einzelteil-Darstellung
- sonstige vorhandene technische Angebotsoptionen

**C. Kalkulation und Preisbildung**
- Gewinn und Gewinn auf Material
- Zuschlag Fremdleistung
- Aufschläge für Bleche und Zukaufteile
- Rüstzeiten und Rüstkosten
- Pauschalen je Abmessung
- Programmierzeiten und Programmierkosten
- Faktor Laserzeit
- Angebotsaufschlag
- Handling Kundenmaterial
- Eilzuschlag
- Rabatt
- Mindestauftragswert / Mindestpreis und dessen Aktivierung
- Frachtkosten und vollständige Frachtberechnung
- Frachtumlage und Frachtfrei-Grenze
- Skonto, Skontofrist und Zahlungsziel
- Verpackungs- und Nebenkosten
- Zukaufteile einschließlich Einstand, Staffelpreis und Aufschlag
- Materialpreise je Abmessung
- kundenspezifische Regeln, sofern sie im normalen Angebot preiswirksam sind

**D. Angebotsvarianten und Zusatzfunktionen**
- vorhandene Varianten A–E prüfen: Können sie je Staffel unabhängig genutzt werden?
- Zusatzarbeiten und deren Mengen-/Preislogik
- Abruf-/Rahmenangebot: fachlich klären, ob eine Staffel ein eigenes Rahmenangebot sein darf oder ob diese Funktion nur am Gesamtangebot liegt
- Angebotsbedingungen und rechtliche Texte
- Teilbestellvorbehalt
- weitere aktuelle und künftige Angebotsoptionen

### 3.3 Eigene Berechnung und Ergebnis je Staffel

Jede Staffel muss einen vollständigen Rechenlauf ausführen:

1. Mengen der Staffel auf die Positionen bzw. Sätze anwenden.
2. Eigenständige Optimierung der Stangen und Abschnitte ausführen.
3. Materialverbrauch, Verschnitt und Materialkosten neu bestimmen.
4. Maschinenzeiten, Laserzeiten, Rüstzeiten und Arbeitsgänge neu berechnen.
5. Zusatzarbeiten, Fremdleistungen und Zukaufteile neu bewerten.
6. Fracht mit den Einstellungen und Mengen dieser Staffel neu berechnen.
7. Alle Zuschläge, Rabatte, Gewinn, Skonto und Mindestpreise anwenden.
8. Netto, MwSt. und Brutto ermitteln.
9. Deckungsbeitrag und Marge ausweisen.
10. Alle Ergebnisse und verwendeten Eingaben als nachvollziehbaren Rechenstand speichern.

Es darf keine unbemerkte Mischung aus Staffelwerten und veralteten Hauptangebotswerten geben.

### 3.4 Eigenes Kundenangebot je Staffel

Aus jeder Staffel soll ein eigenes Angebotsdokument erzeugt werden können.

Anforderungen:

- „Angebot für Staffel 1 erstellen“
- „Angebot für Staffel 2 erstellen“ usw.
- Das Dokument enthält nur die Mengen und Positionen dieser Staffel.
- Es verwendet die Angebotsdaten, Konditionen, Lieferzeit, Sprache, Fracht, Zahlungsbedingungen und Texte dieser Staffel.
- Die Preisangaben entsprechen exakt dem gespeicherten Rechenergebnis der Staffel.
- Das Dokument muss optisch und strukturell ein normales Angebot sein, nicht nur eine herausgelöste Staffelpreistabelle.
- Optional zusätzlich: ein Gesamt-PDF mit mehreren Staffelangeboten als Vergleich. Dieses darf die Einzelangebote nicht ersetzen.

**Angebotsnummern:** Vor Umsetzung klären, ob jede Staffel eine eigene offizielle Angebotsnummer erhält oder ob sie als Unterangebot mit Hauptnummer und eindeutigem Suffix geführt wird. Keine Nummernlogik eigenmächtig ändern. Vorschlag für das Konzept: eigene Unterangebotskennung, z. B. `A-12345-01`, `A-12345-02`, solange die bestehende Nummernlogik und externe ERP-Anforderungen dies erlauben. Entscheidung Patrick vor Datenbank-/Nummernänderung.

### 3.5 Unabhängige Bearbeitung nach dem Anlegen

Eine Staffel muss später wieder geöffnet und vollständig bearbeitet werden können.

- Änderungen an Staffel 1 dürfen Staffel 2 nicht verändern.
- Die Hauptangebotspositionen bleiben gemeinsame technische Ausgangsdaten, sofern keine eigenständige Positionsbearbeitung ausdrücklich vorgesehen wird.
- Wird eine Position im Hauptangebot gelöscht oder technisch verändert, muss das Programm betroffene Staffeln erkennen und eine kontrollierte Konflikt-/Aktualisierungsentscheidung anbieten.
- Eine Staffel darf nicht unbemerkt mit nicht mehr vorhandenen oder veralteten Positionen rechnen.
- Änderungen an Geometrie, Material, Arbeitsgängen oder Zukaufdaten müssen den betroffenen Staffel-Rechenstand invalidieren.
- Bereits erzeugte/versendete Staffelangebote müssen ihren damaligen Stand behalten.

---

## 4. Benutzeroberfläche – Zielbild

Der vorhandene Reiter „Staffeln“ und der `StufeDialog` sollen weiterentwickelt werden. Keine parallele zweite Staffelverwaltung bauen.

### 4.1 Staffelübersicht

Die Übersicht soll je Staffel mindestens zeigen:

- Staffelnummer und Bezeichnung
- Mengenbereich und Mengen je Position/Satz
- Status (Entwurf, gerechnet, veraltet, geprüft, Angebot erstellt, versendet)
- Netto und Brutto
- Stückpreis bzw. Satzpreis
- Material, Fertigung, Rüsten, Fremdleistung, Zukauf, Fracht
- Deckungsbeitrag und Marge
- Kennzeichnung individueller Einstellungen
- Datum/Stand der letzten Berechnung
- Angebotsnummer bzw. Unterangebotskennung

### 4.2 Staffel-Editor

Der Editor soll sich wie das normale Angebotsfenster anfühlen. Vorhandene Reiter weiterverwenden, sinnvoll erweitern und visuell vereinheitlichen.

Vorgesehene Reiter:

1. **Angebotsdaten** – Kunden-/Projekt-/Liefer-/Angebotskopf
2. **Positionen** – Mengen, Aktivierung und Positionsübersicht
3. **Kalkulation** – alle normalen Kalkulationsfelder
4. **Schnittplan** – eigenständige Optimierung und Stangenübersicht dieser Staffel
5. **Fracht und Versand** – vollständige Frachtoptionen und Berechnung
6. **Einstellungen** – Zahlungsbedingungen, Sprache, Angebotsoptionen, Texte
7. **Übersicht** – Kosten, Preise, Marge, Deckungsbeitrag und Prüfung
8. **Historie** – Änderungen, Rechenstände und erzeugte Angebotsdokumente

Die endgültige Reiteraufteilung darf angepasst werden, wenn die normale Angebotsoberfläche dadurch konsistenter wiederverwendet werden kann.

### 4.3 Werte-Herkunft sichtbar machen

Für jedes Feld, das vom Hauptangebot übernommen werden kann:

- „Wie Hauptangebot“ (nur solange es tatsächlich gekoppelt ist)
- „Individuell“ (eigener Wert)
- „Berechnet“ (automatisch ermittelter Wert)
- optional „veraltet“ (Quelle hat sich geändert)

Keine unklare Mischung aus leerem Feld, Null und automatisch übernommenem Wert. Leere Werte müssen fachlich eindeutig bleiben.

---

## 5. Datenmodell und Architektur

Das ist eine Architekturänderung mit möglicher Datenbankmigration. Erst Konzept vorlegen und Patricks Freigabe abwarten.

Claude soll mindestens zwei Varianten bewerten:

### Variante A – Staffel als eigenständiges Angebotsobjekt

Jede Staffel wird intern als eigenes Angebot geführt, mit Verknüpfung zum Ursprungsangebot.

Vorteile:
- normale Angebotslogik kann weitgehend wiederverwendet werden
- Angebotskopf und Kalkulationsfelder sind bereits vorhanden
- PDF, Angebotserstellung, Prüfung, Historie und Folgeprozesse können auf bestehende Funktionen aufsetzen

Risiken:
- doppelte Positionen/technische Daten
- Synchronisierung mit Ursprungsangebot
- eigenständige Nummern und Status
- Änderungen an gemeinsamen STEP-/Positionsdaten
- Auftragsübernahme und Archivierung

### Variante B – eigenständiger Staffel-Datensatz mit vollständigem Angebots-Snapshot

Die Staffel bleibt eine Unterstruktur, bekommt aber einen vollständigen Snapshot der Angebotsdaten und eine eigene Konfigurations-/Rechenbasis.

Vorteile:
- gemeinsame technische Positionsdaten bleiben erhalten
- Staffelkonfiguration ist klar getrennt
- keine künstlichen Duplikate im Angebotsbestand

Risiken:
- viele bestehende Funktionen erwarten eine Angebots-ID
- PDF, Angebotsprüfung, Auftrag, Versand, Historie und Kundenverwaltung müssten mit Staffelkontext umgehen können
- langfristig besteht die Gefahr einer zweiten, abweichenden Angebotslogik

### Architekturentscheidung

Bevorzugt wird die Lösung, die **denselben zentralen Angebots- und Kalkulationskern** nutzt wie ein normales Angebot. Keine zweite Kalkulationslogik und keine Kopie des Rechenkerns.

Claude soll in der Konzeptphase nachweisen:
- welche vorhandenen Funktionen direkt wiederverwendet werden können
- welche Funktionen aktuell zwingend eine `angebot_id` erwarten
- wie eine Staffel als vollständiger Angebotskontext an diese Funktionen übergeben werden kann
- wie Historie, Versionierung, PDF, Prüfung und Auftrag damit umgehen
- wie Datenmigration und Rückwärtskompatibilität funktionieren

Keine Schemaänderung und keine Umsetzung vor Patricks Freigabe.

---

## 6. Rechenlogik – verbindliche Anforderungen

1. **Ein Rechenkern:** Normales Angebot und Staffel verwenden denselben zentralen Kalkulationskern.
2. **Gleiche Eingaben, gleiche Ergebnisse:** Eine Staffel mit identischer Menge und identischen Einstellungen muss centgenau das Ergebnis eines normalen Angebots mit denselben Mengen liefern.
3. **Keine versteckten Hauptangebotswerte:** Jede preiswirksame Einstellung muss entweder explizit aus der Staffelkonfiguration oder nachvollziehbar aus der Vorlage kommen.
4. **Eigenständige Fracht:** Fracht darf nicht nur als Betrag übernommen werden, wenn im normalen Angebot eine Berechnung möglich ist. Die Staffel muss ihre eigenen Mengen und Versandparameter verwenden.
5. **Eigenständige Optimierung:** Jede Staffel optimiert ihre Mengen neu. Keine Übernahme des Schnittplans einer anderen Staffel.
6. **Zukauf und Material:** Verbrauchsabhängige Einkaufspreise und Staffelpreise müssen mit der Staffelmenge neu bewertet werden.
7. **Keine Doppelberechnung:** Rüstkosten, Programmierung, Mindestauftragswert, Verpackung, Fracht und Zuschläge dürfen nicht doppelt angesetzt werden.
8. **Rundung:** Erst an denselben zentralen Stellen wie im normalen Angebot runden.
9. **Rechenstand:** Prüfsumme muss alle tatsächlich preis-/fertigungsrelevanten Eingaben enthalten, einschließlich Staffel-Konfiguration, Material-/Maschinenstände und verwendeter Fracht-Tarif-Snapshots.
10. **Bitgleiche Ergebnisse:** Performance-Verbesserungen dürfen Ergebnisse nicht verändern.

---

## 7. Konkrete Prüfaufträge an Claude

### Phase 0 – vollständige Codeanalyse (noch keine Änderungen)

Untersuche auf aktuellem `main`:

- `programm/rohrlaser/staffeln.py`
- `programm/rohrlaser/staffel_seite.py`
- `programm/rohrlaser/angebot.py`
- `programm/rohrlaser/angebot_fenster.py` bzw. aktuelle Angebotsfenster-Module
- `programm/rohrlaser/ausgabe.py`
- `programm/rohrlaser/pdf.py`
- `programm/rohrlaser/angebot_check.py`
- `programm/rohrlaser/datenbank.py`
- `programm/rohrlaser/verlauf.py`
- `programm/rohrlaser/fracht_angebot.py`
- `programm/rohrlaser/abruf.py`
- `programm/rohrlaser/angebot_varianten.py`
- Auftragsübernahme, Angebotsakte, E-Mail-/Outlook-Versand und Archivierung
- alle Tests zu Staffeln, Angebots-PDF, Kalkulation, Fracht, Auftrag und Datenmigration.

Erstelle eine Feldmatrix mit **jedem Feld aus `angebot.KOPF`, `angebot.KALKULATION` und allen relevanten Angebotsoptionen**:

| Feld | Normales Angebot | Staffel aktuell | Soll je Staffel | Rechenwirkung | PDF-/Auftragswirkung |
|---|---|---|---|---|---|

Kennzeichne jede Abweichung und jede nicht unterstützte Funktion.

### Phase 1 – fachliches und technisches Konzept

Lieferumfang:
- Ist-/Soll-Vergleich
- Feldmatrix vollständig
- Datenmodell-Entscheidung mit Vor- und Nachteilen
- Ablaufdiagramm für Erstellen, Kopieren, Bearbeiten, Rechnen, Prüfen, PDF, Versenden und Auftragsübernahme
- Nummernkonzept
- Umgang mit gemeinsam genutzten Positionen und technischen Daten
- Migrations- und Rückwärtskompatibilitätsplan
- Testkonzept
- grobe Aufteilung in kleine PRs

**Danach stoppen und Patricks Freigabe abwarten.**

### Phase 2 – Umsetzung nach Freigabe

Voraussichtliche Arbeitspakete:

- **P1:** Datenmodell und vollständige Staffel-Konfiguration
- **P2:** Werteübernahme, Vererbung und Herkunftskennzeichnung
- **P3:** Vollständiger Angebotseditor je Staffel
- **P4:** Rechenlauf mit allen normalen Angebotsparametern
- **P5:** Fracht, Material, Zukauf und Zusatzarbeiten je Staffel
- **P6:** vollständiges Einzel-Angebots-PDF je Staffel
- **P7:** Angebotsprüfung, Historie, Versand, Archiv und Auftragsübernahme
- **P8:** Migration, Tests, Handbuch und UI-Abnahme

Jedes Paket erhält einen eigenen kleinen PR, sofern Abhängigkeiten das erlauben. Keine riesige Sammeländerung.

---

## 8. Test- und Abnahmekriterien

Mindestens folgende Tests ergänzen:

### A. Gleichheit zum normalen Angebot
- Hauptangebot duplizieren bzw. identische Eingaben verwenden.
- Staffel mit identischen Mengen und Einstellungen rechnen.
- Netto, Brutto, Material, Maschinenkosten, Rüsten, Fremdleistung, Zukauf und Fracht centgenau vergleichen.

### B. Unabhängigkeit
- Staffel 1 ändern: Staffel 2 und Hauptangebot bleiben unverändert.
- Staffel 2 ändern: Staffel 1 bleibt unverändert.
- Hauptangebot nachträglich ändern: individuell gespeicherte Staffelwerte bleiben erhalten; gekoppelte Werte werden als geändert/veraltet markiert.
- „Werte aus Hauptangebot übernehmen“ mit Vorschau testen.
- Rücksetzen auf Vorlage testen.

### C. Vollständiger Angebotsumfang
- Rabatt, Skonto, Zahlungsziel, Lieferzeit, Sprache, Ansprechpartner, Lieferadresse und Projekt je Staffel abweichend testen.
- Maschine, Stangenlänge, Material, Kundenmaterial, Verpackung und Werkszeugnis testen.
- Mindestauftragswert, Muster, einmalige Rüst-/Programmierzeile und Schweißbaugruppen-Darstellung testen.
- Fracht mit abweichender PLZ, Land, Frachtart und Tarif-Snapshot testen.
- Zusatzarbeiten, Zukaufteile und Materialstaffeln testen.

### D. Dokumente und Folgeprozesse
- Für jede Staffel ein vollständiges PDF erzeugen.
- PDF-Daten mit dem gespeicherten Rechenstand vergleichen.
- Sprache und Konditionen je Staffel kontrollieren.
- Einzelstaffel versenden und archivieren.
- Auftragsübernahme einer Staffel testen.
- Nachträgliche Änderungen dürfen bereits versendete Angebote nicht rückwirkend verändern.

### E. Fehlerfälle
- Hauptangebot gelöscht/archiviert
- Position im Hauptangebot geändert/gelöscht
- Staffel veraltet
- parallele Bearbeitung derselben Staffel
- Datenbankabbruch während Speichern/Rechnen
- PDF-Erstellung schlägt fehl
- Fracht-/Materialdaten nicht verfügbar
- alte Datenbank mit bestehenden Staffeln migrieren

**Abnahme nur, wenn alle Preiswerte nachvollziehbar, reproduzierbar und ohne unbemerkte Kopplung sind.**

---

## 9. Regeln und Grenzen

- Kein direkter Commit auf `main`.
- Eigener Claude-Zweig `claude/staffeln-vollangebote`.
- Vorhandene Funktionen wiederverwenden, keinen zweiten Angebots- oder Kalkulationskern bauen.
- Hochrisikoänderung: erst Konzept, dann Freigabe.
- Datenbankmigrationen müssen vorhandene Angebote und Staffeln vollständig erhalten.
- PostgreSQL bleibt Hauptdatenbank; SQLite nur Austausch/Sicherung gemäß Projektregeln.
- Alle Berechnungen laufen lokal auf dem Arbeitsplatz-PC; der Server rechnet nicht.
- Keine Internetkommunikation und keine Cloud-Dienste einführen.
- Version nach Projektregel erst unmittelbar vor Merge erhöhen.
- Neue Tests in `tests/alle.py` registrieren.
- Pflichtprüfungen gemäß `AGENTS.md` ausführen und echte Ergebnisse nennen.
- Bedienungsanleitung aktualisieren; UI-Änderungen mit Vorher-/Nachher-Bildern dokumentieren.
- PR als Entwurf mit ausgefüllter Vorlage öffnen.
- Kein Merge ohne Patricks ausdrückliche Freigabe.

---

## 10. Ergebnis, das Claude zuerst liefern muss

Vor jeder Programmänderung einen Bericht mit:

1. Aktueller Commit und Programmversion.
2. Vollständige Feldmatrix Normalangebot gegen Staffel.
3. Liste aller Angebotsfunktionen, die heute nicht oder nur teilweise je Staffel funktionieren.
4. Konkrete Codepfade mit Datei und Funktion.
5. Empfehlung Variante A oder B mit Begründung.
6. Datenmodell und Nummernkonzept.
7. Rechen- und PDF-Konzept.
8. Migrations-/Rückwärtskompatibilitätsplan.
9. Testfälle und Risiken.
10. Aufteilung in PRs mit Reihenfolge.

**Wichtig:** Nicht bereits vorhandene Funktionen neu bauen. Erst feststellen, was der aktuelle Staffel-Editor schon kann. Ziel ist nicht bloß ein größerer Einstellungsdialog, sondern ein vollständiges, unabhängiges Angebots-Szenario je Staffel, das den normalen Angebotsprozess konsequent wiederverwendet.
