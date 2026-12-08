# C-2026-008 -- Vollständige Fehlersuche und technische Tiefenprüfung der Rohrlaser Kalkulation

**Projekt:** Rohrlaser Kalkulation\
**Auftraggeber:** Patrick Brundiers\
**Auftragnehmer:** Claude (Hauptentwickler)\
**Repository:**
https://github.com/patrickbrundiers-dev/Rohrlaser-Kalkulation-\
**Ausgangsbasis:** Aktueller `main`-Branch\
**Bekannter Ausgangscommit:**
`7a8745bdab6c8aed49ae370e4d3739fa4d3f88db`\
**Bekannte Programmversion zum Prüfzeitpunkt:** 0.9.680 -- vor
Arbeitsbeginn zwingend erneut ermitteln\
**Auftragsnummer:** C-2026-008\
**Priorität:** Sehr hoch\
**Risikostufe:** Hoch\
**Freigabestatus:** Phase 0 -- Analyse beauftragt, Änderungen am
Programm noch nicht freigegeben.

------------------------------------------------------------------------

## 1. Ziel des Auftrags

Führe eine systematische technische Fehlersuche im gesamten Repository
durch.

Das Ziel ist nicht, lediglich nach offensichtlichen Programmierfehlern
zu suchen. Untersuche das Programm aus der Sicht eines erfahrenen
Softwareentwicklers, Softwaretesters, Fertigungsingenieurs und
Systemarchitekten.

Finde insbesondere:

-   Programmfehler und Abstürze
-   falsche oder unvollständige Berechnungen
-   fehlerhafte Datenverarbeitung
-   nicht abgefangene Ausnahmefälle
-   Fehler bei paralleler Nutzung
-   Datenverlust und Dateninkonsistenzen
-   Sicherheitslücken
-   fehlerhafte Schnittstellen
-   Performanceprobleme
-   unvollständige Funktionen
-   widersprüchliche Programmzustände
-   Fehler zwischen Desktop, Datenbank und Server
-   Fehler zwischen STEP-Import, Editor, Abwicklung und Kalkulation
-   Probleme, die erst bei großen Datenmengen oder längerer Nutzung
    auftreten.

**Grundgedanke: Nicht nur prüfen, ob das Programm funktioniert, sondern
herausfinden, wo es unter realen Bedingungen falsche Ergebnisse liefert
oder ausfallen kann.**

## 2. Verbindliche Ausgangsbedingungen

Vor Beginn:

1.  Aktuellen `main`-Branch abrufen.
2.  Commit, Programmversion und Datenbankschema dokumentieren.
3.  Alle offenen Pull Requests erfassen.
4.  Prüfen, welche Änderungen seit dem letzten Systemaudit gemergt
    wurden.
5.  Die bisherigen Audit-Berichte A-2026-009 und A-2026-010 vollständig
    berücksichtigen.
6.  Bereits behobene Fehler nicht erneut als offene Fehler melden.
7.  Offene Fehler und noch nicht geprüfte Risiken ausdrücklich
    unterscheiden.
8.  Überschneidungen mit offenen PRs kennzeichnen.

Wichtige Regeln aus `AGENTS.md` sind verbindlich.

Insbesondere:

-   Niemals direkt auf `main` arbeiten.
-   Keine fremden offenen Branches verändern.
-   Keine Produktivdaten für Tests verwenden.
-   Keine eigenmächtigen Änderungen an Hochrisikobereichen.
-   Keine Änderungen am Server-Rechenmodell.
-   Keine Internetkommunikation des Programms einführen.
-   Updates ausschließlich über signierte `.rlupdate`-Dateien.
-   Keine Änderungen an Lizenz-, Rechte- oder Sicherheitsmechanismen
    ohne Freigabe.
-   Bestehende fachliche Referenzwerte nicht verändern, nur um Tests
    grün zu bekommen.

## 3. Prüfbereich A -- Gesamte Programmarchitektur

Untersuche die gesamte Projektstruktur.

Prüfe:

-   Modulabhängigkeiten
-   zyklische Imports
-   doppelte Funktionen
-   doppelte Berechnungslogiken
-   veraltete Funktionen
-   ungenutzte Module
-   ungenutzte Variablen
-   fehlerhafte Importpfade
-   fehlende Fehlerbehandlung
-   unsaubere Zustandsverwaltung
-   globale Zustände
-   Seiteneffekte
-   nicht abgeschlossene Hintergrundprozesse
-   Speicherlecks
-   unkontrolliertes Wachstum von Caches
-   nicht freigegebene Ressourcen
-   fehlende Aufräumarbeiten nach Fehlern.

Besonders große Module gezielt untersuchen, ohne pauschal einen Umbau zu
empfehlen. Dazu gehören unter anderem:

-   `angebot_fenster.py`
-   `rechnen.py`
-   `datenbank.py`
-   `fenster.py`
-   `step.py`
-   `step_dialog.py`
-   `staffel_seite.py`
-   `baugruppe_dialog.py`
-   `neuerungen.py`

Prüfe, ob die Architektur noch konsequent eingehalten wird oder ob sich
im Laufe der Entwicklung unterschiedliche Wege für dieselbe Funktion
gebildet haben.

## 4. Prüfbereich B -- Kalkulationskern und kaufmännische Richtigkeit

Der Kalkulationskern ist besonders kritisch.

Prüfe jede wesentliche Kostenart und ihre Weitergabe durch die
Anwendung.

Untersuche:

-   Materialkosten
-   Materialverbrauch
-   Stangenlängen
-   Schnittverluste
-   Greiferrest
-   Laserzeit
-   Einstiche
-   Maschinenkosten
-   Rüstzeiten
-   Rüsten je Abmessung
-   Stangenwechsel
-   Gewinde
-   Zusatzarbeiten
-   Schweißbaugruppen
-   Zukaufteile
-   Blech- und Dreh-Fräs-Positionen
-   Oberflächenbearbeitung
-   Zuschläge
-   Gewinn
-   Aufschläge
-   Rabatt
-   Skonto
-   Mindestauftragswert
-   Programmierkosten
-   Frachtkosten
-   Rundungen
-   Staffelpreise
-   Preisbasis und gespeicherte Kalkulationsstände.

Prüfe insbesondere:

1.  Werden alle Kosten genau einmal berücksichtigt?
2.  Gibt es Kosten, die ungewollt doppelt eingerechnet werden?
3.  Werden Kosten bei bestimmten Positionsarten vergessen?
4.  Werden Änderungen an Stammdaten korrekt berücksichtigt?
5.  Werden festgeschriebene Preise bei späteren Stammdatenänderungen
    geschützt?
6.  Stimmen Angebot, Kalkulationsübersicht, PDF und CSV exakt überein?
7.  Sind die Berechnungen bei großen Mengen weiterhin korrekt?
8.  Gibt es Grenzfälle bei Nullwerten, negativen Werten, Rundungen und
    fehlenden Stammdaten?

Erstelle unabhängige Gegenrechnungen für repräsentative Angebote.

Ein Preis darf nicht allein deshalb als richtig gelten, weil derselbe
Rechenkern ihn an mehreren Stellen ausgibt.

## 5. Prüfbereich C -- STEP-Import und Geometrie

Dieser Bereich muss besonders gründlich untersucht werden.

Prüfe die gesamte Verarbeitungskette:

**STEP-Datei → Import → Vermessung → Bauteilerkennung → Konturen →
Abwicklung → Editor → Kalkulation → Export.**

Untersuche:

-   AP203
-   AP214
-   AP242
-   unterschiedliche Maßeinheiten
-   mehrere Körper
-   Baugruppen
-   offene Flächen
-   fehlerhafte Topologien
-   beschädigte STEP-Dateien
-   Sonderprofile
-   Rundrohre
-   Rechteckrohre
-   U-Profile
-   Winkelprofile
-   Halfenschienen
-   Gehrungen
-   Anfangs- und Endschnitte
-   Ausklinkungen
-   Innenkonturen
-   Langlöcher
-   Gravuren
-   Gewinde
-   Normteile
-   Schweißbaugruppen
-   Kantteile
-   Dreh- und Frästeile.

Prüfe besonders:

-   Wird jede Kontur vollständig erkannt?
-   Werden Anfangs- und Endkonturen korrekt unterschieden?
-   Werden Konturen an den richtigen Stellen abgewickelt?
-   Gibt es Abweichungen zwischen STEP und Editor?
-   Werden Konturen beim Speichern oder erneuten Laden verändert?
-   Werden Bauteile im Export verschoben?
-   Werden Bauteile mit Gravuren fälschlich als Frästeile erkannt?
-   Werden mehrere Körper fälschlich automatisch als Satz behandelt?
-   Funktioniert die Erkennung bei ungewöhnlichen Geometrien?
-   Werden fehlerhafte Modelle sauber gemeldet, statt falsche Ergebnisse
    zu erzeugen?

**Unveränderliche Grundregel:** Die Konturen müssen in Lage und Form zur
STEP-Datei passen. Bauteile dürfen im Export niemals verschoben oder
skaliert werden.

Nutze die vorhandenen STEP-Referenztests und erstelle zusätzliche
synthetische Grenzfälle, wenn diese fehlen.

Keine echten Kundendateien ohne ausdrückliche Freigabe verwenden.

## 6. Prüfbereich D -- Stangenoptimierung und Nesting

Untersuche die Optimierung auf fachliche und technische Fehler.

Prüfe:

-   First-Fit
-   Best-Fit-Decreasing
-   Schnittmusteroptimierung
-   Simplex
-   Branch and Bound
-   Untergrenzen
-   Abbruchgrenzen
-   Greiferrest
-   Endbeschnitt
-   Schnittverlust
-   Trennschnitte
-   gemeinsame Schnitte
-   Gehrungen
-   Drehregeln
-   Materialgruppen
-   Profilgruppen
-   Werkstoffgruppen
-   unterschiedliche Stangenlängen
-   Baugruppen
-   sehr große Stückzahlen.

Besonders wichtig:

-   Geht ein Bauteil verloren?
-   Wird ein Bauteil doppelt eingeplant?
-   Wird eine Stange überlastet?
-   Wird ein falscher Schnittverlust angesetzt?
-   Werden gerade Enden korrekt gemeinsam geschnitten?
-   Werden Gehrungen korrekt mit Abstand berücksichtigt?
-   Werden nicht einplanbare Teile eindeutig ausgewiesen?
-   Ist das Ergebnis reproduzierbar?
-   Liefert eine Optimierung bei gleicher Eingabe immer dasselbe
    Ergebnis?

Vergleiche das Ergebnis mit einer unabhängigen Kontrollrechnung.

## 7. Prüfbereich E -- Schweißbaugruppen, Zukaufteile und Zusatzarbeiten

Untersuche alle Wege für Baugruppen und Zusatzarbeiten.

Prüfe:

-   Erkennung von Baugruppen
-   Zusammenführung von Einzelteilen
-   Stückzahlen und Satzmengen
-   Materialzuordnung
-   Schweißkosten
-   Arbeitsgänge
-   Oberflächenbearbeitung
-   mechanische Bearbeitung
-   Zukaufteile
-   Schrauben, Muttern und Normteile
-   Zukaufpreise
-   Aufschläge
-   Gewinde
-   Bohrungen
-   Senkungen
-   Flowdrill
-   manuelle Zusatzarbeiten
-   globale Zusatzarbeiten
-   positionsbezogene Zusatzarbeiten.

Prüfe, ob Änderungen an einem Bauteil ungewollt andere Bauteile oder
Baugruppen verändern.

Kontrolliere insbesondere, ob Zusatzarbeiten an einer Baugruppe in
Angebot, Staffel, PDF und Nachkalkulation vollständig und ohne
Doppelberechnung erscheinen.

## 8. Prüfbereich F -- Angebotswesen, Alternativen und Staffeln

Untersuche das gesamte Angebotswesen.

Dazu gehören:

-   Angebotserstellung
-   Angebot kopieren
-   Angebotsfassungen
-   Angebotsvarianten
-   Alternativpositionen
-   Was-wäre-wenn
-   Mengenstaffeln
-   Fracht je Staffel
-   PDF-Ausgabe
-   Angebotsakte
-   E-Mail-Versand
-   Angebotsstatus
-   Übernahme in Auftrag
-   Nachkalkulation.

Prüfe die neu gemergten Änderungen aus C-2026-007 P1--P7 besonders
sorgfältig.

Bei Alternativen:

-   Ist der Preis der Vorschau identisch mit dem gespeicherten Ergebnis?
-   Bleibt die Hauptposition unverändert?
-   Werden Alternativen korrekt aus der STEP neu berechnet?
-   Werden veraltete Alternativen erkannt?
-   Sind Status und Angebotssumme korrekt?
-   Werden versendete Fassungen unverändert erhalten?

Bei Staffeln:

-   Werden alle preisrelevanten Eingaben in der Prüfsumme
    berücksichtigt?
-   Werden Änderungen korrekt erkannt?
-   Können parallele Bearbeitungen Daten überschreiben?
-   Werden Hauptangebot und Staffel sauber getrennt?
-   Sind die Ergebnisse bei gleicher Eingabe identisch?
-   Gibt es ungewollte Abhängigkeiten zwischen einzelnen Stufen?

Bereits erledigte Befunde aus A-2026-010 nicht nochmals als offen
einstufen.

## 9. Prüfbereich G -- Fracht, Packplanung und Versand

Untersuche den vollständigen Versandweg.

Prüfe:

-   Packplan
-   Packstücke
-   Gitterboxen
-   Europaletten
-   Langgut
-   Überlängen
-   Gewichte
-   Abmessungen
-   manuelle Packplanung
-   automatische Packplanung
-   Frachtzonen
-   Postleitzahlen
-   Tarife
-   Dieselzuschläge
-   Zusatzleistungen
-   Währungen
-   Kundentarife
-   Frachtverteilung
-   Fracht je Stück
-   Fracht nach Gewicht
-   Fracht je Staffel
-   Fracht im Angebots-PDF.

Es darf kein Teil verschwinden oder in eine ungeeignete Verpackung
eingeplant werden.

Die Bilanz muss jederzeit nachvollziehbar sein:

**Bestellte Menge = gepackte Menge + offene Menge.**

Ein manuell bestätigter Packplan darf nicht ungefragt überschrieben
werden.

## 10. Prüfbereich H -- PostgreSQL, Datenbank und Mehrplatzbetrieb

Prüfe die gesamte Datenbankarchitektur.

PostgreSQL ist die Hauptdatenbank der Kalkulation. SQLite ist nur
Austausch- und Sicherungsformat, mit der dokumentierten Ausnahme
Rohrlaser Auslastung.

Untersuche:

-   Transaktionen
-   Commit und Rollback
-   Sperren
-   Deadlocks
-   parallele Schreibvorgänge
-   Versionskontrolle
-   optimistische Sperren
-   Datenbankverbindungen
-   Wiederverbindung
-   Verbindungsabbrüche
-   Migrationen
-   Indizes
-   Fremdschlüssel
-   verwaiste Datensätze
-   Archivieren
-   Löschen
-   Kopieren
-   Sicherungen
-   Wiederherstellung
-   Datenintegrität.

Simuliere mehrere gleichzeitige Benutzer.

Prüfe mindestens:

-   1 Benutzer
-   5 Benutzer
-   10 Benutzer
-   25 Benutzer.

Besonders kritisch sind:

-   doppelte Angebotsnummern
-   verlorene Änderungen
-   Überschreiben fremder Änderungen
-   unvollständige Transaktionen
-   blockierte Datenbankverbindungen
-   beschädigte oder unvollständige Datensätze nach einem Absturz.

Den Befund A10-01 zur Nummernvergabe erneut am aktuellen `main` messen.
Die damalige Messung von 3,4 Sekunden Median bei 25 Benutzern ist nur
eine historische Vergleichsbasis, kein aktueller Messwert.

## 11. Prüfbereich I -- Server, Notbetrieb und Netzwerksicherheit

Die Geschäftslogik muss lokal auf den Arbeitsplätzen laufen.

Der Server darf keine STEP-Messung, Geometrie, Abwicklung, Vorschau oder
Kalkulation übernehmen.

Prüfe:

-   Serverdienst
-   Serverinstallation
-   Serverstart
-   Serverupdate
-   Anmeldung
-   Benutzerrechte
-   Zugriffsprüfungen
-   Datenbankrechte
-   Versionssperren
-   Verbindungsabbrüche
-   Notbetrieb
-   lokalen Spiegel
-   Rücksynchronisierung
-   Konfliktbehandlung
-   Protokollierung.

Fehlerszenarien:

-   Server während einer Schreiboperation abschalten
-   Netzwerkverbindung während einer Transaktion trennen
-   Verbindung während der Rücksynchronisierung verlieren
-   Client während der Übertragung beenden
-   Datenträger voll
-   beschädigter lokaler Spiegel
-   beschädigte Datenbankverbindung
-   parallele Änderung derselben Daten auf Client und Server.

Notbetrieb muss 14 Tage Offline-Anmeldung ermöglichen.

Bei Konflikten darf niemals stillschweigend eine Fassung die andere
überschreiben.

**Sicherheitsgrundregel:** Desktop, Server, Serverdienst und Auslastung
kommunizieren nicht mit dem öffentlichen Internet.

Prüfe alle möglichen Netzwerkpfade, nicht nur offensichtliche
`requests`- oder `urllib`-Aufrufe.

## 12. Prüfbereich J -- Updates, Lizenz und Installation

Prüfe die komplette Update- und Installationskette.

-   signierte `.rlupdate`-Dateien
-   Signaturprüfung
-   Manifestprüfung
-   Hashprüfung
-   Produktzuordnung
-   Komponentenprüfung
-   Rollback
-   Abbruch während eines Updates
-   parallele Updates
-   alte Programmdateien
-   gelöschte Module
-   Update bei laufendem Programm
-   Serverupdate
-   Lizenzdateien
-   Lizenzprüfung
-   Lesemodus
-   Adminrechte
-   Rechteprüfungen
-   Erstinstallation
-   Neuinstallation
-   Deinstallation
-   portable Installation
-   Datenerhalt.

Es darf keinen Weg geben, mit einer manipulierten Update-Datei eine
unsignierte Programmversion einzuspielen.

Updates dürfen ausschließlich aus geprüften und signierten
`.rlupdate`-Dateien installiert werden.

Keine Online-Lizenzprüfung und keine Internet-Updatefunktion einführen.

## 13. Prüfbereich K -- Oberfläche und Bedienung

Untersuche die Oberfläche auf:

-   Abstürze
-   eingefrorene Fenster
-   blockierenden Hauptthread
-   fehlerhafte Signale
-   doppelte Ereignisse
-   veraltete Anzeigen
-   nicht aktualisierte Tabellen
-   falsche Auswahlzustände
-   fehlerhafte Dialoge
-   nicht erreichbare Funktionen
-   nicht funktionierende Knöpfe
-   fehlende Bestätigungen
-   ungewolltes Löschen
-   falsche Statusanzeigen.

Prüfe außerdem:

-   unterschiedliche Bildschirmauflösungen
-   Skalierung
-   lange Listen
-   große Angebote
-   viele Positionen
-   viele Staffelstufen
-   parallele Hintergrundberechnungen.

Ausgeschaltete Module müssen vollständig unsichtbar sein.

Die Anwendung darf nicht nur optisch reagieren, sondern muss den
zugrunde liegenden Datenzustand korrekt aktualisieren.

## 14. Prüfbereich L -- PDF, CSV, E-Mail und externe Daten

Vergleiche sämtliche Ausgabekanäle.

Prüfe:

-   Angebots-PDF
-   Kalkulations-PDF
-   Werkstattpapiere
-   Angebotsakte
-   CSV
-   ERP-Import
-   ERP-Export
-   Outlook-Anfragen
-   E-Mail-Versand
-   Materialanfragen.

Ein Angebot darf in verschiedenen Ausgabekanälen keine unterschiedlichen
Preise, Mengen oder Konditionen enthalten.

Prüfe Sonderzeichen, Umlaute, lange Texte, leere Felder, große
Datenmengen und beschädigte Eingabedateien.

## 15. Prüfbereich M -- Performance und Stabilität

Erstelle eine neue Performance-Baseline für den aktuellen `main`-Stand.

Nutze reproduzierbare Datensätze und wiederholbare Messungen.

Prüfe insbesondere:

-   Programmstart
-   Öffnen eines Angebots
-   Speichern eines Angebots
-   Erstellen eines Angebots
-   STEP-Import
-   STEP-Messung
-   Abwicklung
-   3D-Ansicht
-   Stangenoptimierung
-   Kalkulation
-   PDF-Erstellung
-   Angebotsliste
-   Suche
-   Datenbankzugriffe
-   Mehrplatzbetrieb.

Messungen müssen enthalten:

-   Median
-   P95
-   Speicherverbrauch
-   kalter und warmer Lauf
-   Anzahl Datensätze
-   Anzahl Positionen
-   Anzahl Bauteile
-   Anzahl Benutzer.

Suche nach unnötigen Wiederholungsberechnungen, ineffizienten
Datenbankabfragen, unnötigem Rendering und Cache-Fehlern.

**Wichtig:** Performanceverbesserungen dürfen keine fachlichen
Ergebnisse verändern. Rechenoptimierungen müssen bitgleiche Ergebnisse
liefern, sofern Patrick keine andere fachliche Entscheidung trifft.

## 16. Teststrategie und Nachweise

Führe zunächst eine vollständige Bestandsaufnahme der vorhandenen Tests
durch.

Nutze die Projektvorgaben:

``` bash
python werkzeuge/mit_pg.py -- python tests/alle.py
```

Zusätzlich:

``` bash
ruff check programm tests werkzeuge anleitung
```

Prüfe:

-   welche Tests fehlen
-   welche Funktionen nur oberflächlich getestet werden
-   welche Tests nicht in `tests/alle.py` registriert sind
-   welche Tests falsche Erwartungen prüfen
-   welche Tests dieselbe Logik wie der Produktivcode verwenden und
    deshalb Fehler nicht unabhängig erkennen
-   welche Grenzfälle fehlen.

Tests dürfen nicht durch Abschwächung von Assertions künstlich grün
gemacht werden.

Jeder neue Test muss in `tests/alle.py` aufgenommen werden.

Wenn die vollständige Testsuite nicht ausgeführt werden kann, müssen die
Gründe und alle tatsächlich ausgeführten Tests dokumentiert werden.

Keine Testresultate erfinden.

## 17. Fehlerklassifizierung

Jeder gefundene Fehler bekommt eine eindeutige ID und Priorität.

  -----------------------------------------------------------------------
  Priorität                           Bedeutung
  ----------------------------------- -----------------------------------
  P0                                  Kritisch: Datenverlust, falsche
                                      Fertigungsdaten, gravierende
                                      Sicherheitslücke oder falsche
                                      Abrechnung mit unmittelbarer Gefahr

  P1                                  Hoch: reproduzierbarer Fehler mit
                                      erheblicher Auswirkung auf
                                      Kalkulation, Produktion, Daten oder
                                      Betrieb

  P2                                  Mittel: Funktionsfehler,
                                      fehlerhafte Bedienung, Performance-
                                      oder Integritätsproblem mit
                                      begrenzter Auswirkung

  P3                                  Niedrig: kleinere Fehler,
                                      Wartbarkeit, Dokumentation und
                                      Verbesserungspotenzial
  -----------------------------------------------------------------------

Jeder Befund muss enthalten:

1.  Fehler-ID
2.  Priorität
3.  betroffene Datei und Zeile
4.  betroffene Funktion
5.  konkrete Fehlerbeschreibung
6.  technische Ursache
7.  Voraussetzungen
8.  reproduzierbare Schritte
9.  tatsächliches Ergebnis
10. erwartetes Ergebnis
11. Auswirkungen auf den Anwender
12. Auswirkungen auf Daten und Kalkulation
13. vorhandene Tests
14. fehlende Tests
15. empfohlene Korrektur
16. geschätztes Risiko der Korrektur
17. Abnahmekriterien.

Unterscheide klar zwischen:

-   bestätigtem Fehler
-   reproduziertem Fehler
-   begründetem Verdacht
-   Architekturproblem
-   fehlendem Test
-   Verbesserungsvorschlag.

Eine Vermutung darf niemals als bestätigter Fehler dargestellt werden.

## 18. Abgleich mit bestehenden Prüfungen

Folgende vorhandene Arbeiten sind zwingend zu berücksichtigen:

-   A-2026-009 -- Technischer Code- und Systemprüfbericht
-   A-2026-010 -- Befundregister und Abschlussbericht
-   A-2026-008 -- Systemaudit
-   A-2026-007 -- STEP-Bauteilerkennung und Normteile
-   A-2026-004 -- Anfrageverwaltung
-   A-2026-005 -- Rohrlaser Auslastung
-   C-2026-005 -- Mengenstaffeln als vollständige Einzelangebote
-   C-2026-007 -- Alternativpositionen im Angebot
-   bestehende Sicherheits- und Performanceberichte.

Offene Pull Requests sind ebenfalls zu berücksichtigen.

Es darf keine Doppelarbeit entstehen. Wenn ein Befund bereits in einem
offenen PR bearbeitet wird, dokumentiere den Zusammenhang und prüfe, ob
der Fix ausreichend ist.

## 19. Ergebnisdokumentation

Erstelle folgende Dokumente:

**1. Hauptbericht**

`docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-008_Gesamtpruefung.md`

Inhalt: - Zusammenfassung - geprüfter Commit - geprüfte Bereiche -
Methoden - Testergebnisse - alle Befunde - Risiken - offene Punkte -
Gesamtbewertung.

**2. Befundregister**

`docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-008_Befundregister.md`

Alle Fehler mit Priorität, Fundstelle und Status.

**3. Maßnahmenplan**

`docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-008_Massnahmenplan.md`

Sortiere die notwendigen Korrekturen nach P0 bis P3 und teile sie in
kleine, unabhängige Arbeitspakete.

**4. Testmatrix**

`docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-008_Testmatrix.md`

Zeige für jeden Prüfbereich: - vorhandene Tests - neue Tests -
tatsächlich ausgeführte Tests - Ergebnis - nicht geprüfte Szenarien -
noch notwendige Windows- und Praxistests.

**5. Performancebericht**

`docs/entwicklung/KI_BERICHTE/ANALYSEN/C-2026-008_Performance.md`

Mit reproduzierbaren Messwerten und Vergleich zur bisherigen Baseline.

Alle Dokumente müssen im Verzeichnis der vorhandenen Berichte
eingetragen werden.

## 20. Arbeitsablauf und Freigabe

### Phase 0 -- Analyse

Nur lesen, untersuchen, testen und dokumentieren.

Keine Änderungen am Produktivcode.

Keine Datenbankschemaänderungen.

Keine Änderungen an Sicherheitsmechanismen.

Keine Änderungen an Kalkulationsformeln.

Keine Änderungen an STEP- oder Nesting-Algorithmen.

Keine Änderungen an Server, Lizenz, Update oder Installer.

Nach Abschluss der Analyse vollständigen Bericht und Maßnahmenplan
vorlegen.

**Danach zwingend STOPP und auf Patricks Freigabe warten.**

### Phase 1 -- Fehlerkorrektur nach Freigabe

Erst nach Patricks Freigabe:

-   Fehler nach Priorität beheben
-   für jeden Fehler eigene Tests erstellen
-   kleine, nachvollziehbare PRs
-   keine fremden Branches verändern
-   keine unfreigegebenen Architekturänderungen.

Hochrisikobereiche werden einzeln geplant und freigegeben.

### Phase 2 -- Unabhängige Nachprüfung

Nach der Umsetzung:

-   alle Fehler erneut reproduzieren
-   Tests wiederholen
-   Regressionen prüfen
-   Performance erneut messen
-   Ausgabekanäle vergleichen
-   Bericht aktualisieren.

## 21. Abschlusskriterien

Der Auftrag ist erst abgeschlossen, wenn:

-   der aktuelle `main` vollständig als Prüfstand dokumentiert ist
-   alle wesentlichen Programmteile untersucht wurden
-   alle bestätigten Fehler mit Fundstellen belegt sind
-   alle offenen Audit-Befunde abgeglichen wurden
-   alle ausgeführten Tests mit echten Ergebnissen dokumentiert sind
-   nicht geprüfte Bereiche ausdrücklich genannt sind
-   die Risiken nach Priorität sortiert sind
-   ein vollständiger und umsetzbarer Maßnahmenplan vorliegt
-   keine unfreigegebenen Produktänderungen vorgenommen wurden.

## 22. Abschließende Anweisung

Arbeite gründlich und kritisch.

Versuche nicht, das Programm besser darzustellen, als es tatsächlich
ist.

Suche aktiv nach Fehlern, auch wenn sie in einem Bereich liegen, der
bereits viele Tests besitzt.

Vertraue nicht blind auf bestehende Kommentare, Dokumentationen oder
frühere Audit-Berichte. Prüfe den tatsächlichen Code.

Wenn ein Berechnungsweg korrekt aussieht, versuche ihn mit Grenzfällen
zu widerlegen.

Wenn eine Funktion in der Oberfläche funktioniert, prüfe zusätzlich
Datenbank, PDF, Export und erneutes Laden.

Wenn ein Test grün ist, prüfe, ob er tatsächlich den kritischen
Fehlerfall abdeckt.

**Ich möchte einen ehrlichen, technisch tiefgehenden Prüfbericht. Lieber
20 sauber nachgewiesene Fehler als 100 unbelegte Vermutungen.**

Nach Phase 0 keine Änderungen ohne meine Freigabe.
