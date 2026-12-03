# A-2026-005 – Integration der Rohrlaser-Auslastung als eigenes Modul in die Rohrlaser-Kalkulation

**Projekt:** Rohrlaser Kalkulation / Rohrlaser-Auslastung  
**Auftragnehmer:** Claude (Analyse und Implementierung)  
**Auftraggeber / Freigabe:** Patrick Brundiers  
**Priorität:** Hoch  
**Status:** Entwicklungsauftrag – zuerst Bestandsaufnahme und Integrationskonzept, danach Freigabe  
**Freigabestatus:** Paket 1 und 2 beauftragt (03.12.2026); Pakete 3 bis 9 warten auf Freigabe  
**Ziel:** Das bisher eigenständige Programm „Rohrlaser-Auslastung“ vollständig und sauber als eigenes Modul in die Rohrlaser-Kalkulation integrieren. Die eigenständige Programmversion soll weiterhin nutzbar bleiben. Beide Bereitstellungsformen müssen dauerhaft auf demselben Funktions-, Daten- und Versionsstand gehalten werden.

---

## 1. Ausgangslage und Ziel

Die Auslastungsplanung wurde bisher über Excel abgebildet. Daraus ist ein eigenständiges, mehrbenutzerfähiges Programm zur Rohrlaser-Auslastung entstanden bzw. in Entwicklung.

Die Auslastung soll künftig:
1. als eigenständiges Modul innerhalb der Rohrlaser-Kalkulation verfügbar sein,
2. weiterhin bei Bedarf als separates Programm gestartet werden können,
3. in beiden Varianten dieselben Funktionen und dieselbe fachliche Logik verwenden,
4. bei jeder Weiterentwicklung automatisch in beiden Varianten denselben Stand erhalten,
5. dieselben Daten und denselben zentralen Datenbestand verwenden, soweit die vorhandene Architektur dies vorsieht und die Bestandsaufnahme bestätigt.

Bekannte Maschinen aus dem bisherigen Planungskontext:
- T03
- T11
- LT7

Diese Maschinenbezeichnungen sind im bestehenden Programm und Datenbestand zu prüfen und exakt zu übernehmen. Keine Maschinen, Kapazitäten, Schichtmodelle oder Leistungswerte erfinden.

**Kernanforderung:** Es darf keine dauerhaft getrennte Entwicklung zweier Programme entstehen. Die eigenständige Anwendung und das integrierte Modul sind zwei Start- bzw. Bereitstellungsformen derselben Auslastungsanwendung – nicht zwei unabhängig gepflegte Produkte.

---

## 2. Verbindliche Grundentscheidung: Eine gemeinsame Implementierung

Claude soll eine Architektur umsetzen, in der es nur eine fachliche Implementierung der Auslastung gibt.

### 2.1 Zielarchitektur

Bevorzugtes Zielbild:

```text
                    Gemeinsame Codebasis
                            │
              ┌─────────────┴─────────────┐
              │                           │
       Rohrlaser-Kalkulation       Standalone-Auslastung
       integriertes Modul          eigenständiger Start
              │                           │
              └─────────────┬─────────────┘
                            │
                  Gemeinsamer Auslastungs-
                    Anwendungskern
                            │
              ┌─────────────┴─────────────┐
              │                           │
        Gemeinsame UI- und          Gemeinsame Fachlogik
        Komponenten                 / Berechnungen
              │                           │
              └─────────────┬─────────────┘
                            │
                  Gemeinsame Services
                            │
                  Gemeinsamer Datenzugriff
                            │
                  Gemeinsame Datenbasis
```

Das Diagramm ist ein Zielbild. Claude muss anhand des aktuellen Repositorys prüfen, wie es technisch am saubersten umgesetzt wird.

### 2.2 Nicht zulässig

- Zwei getrennte Kopien der Auslastungslogik.
- Separate Berechnungsalgorithmen für Standalone und integriertes Modul.
- Manuelle Übertragung von Funktionen von einem Programm in das andere.
- Unterschiedliche Datenmodelle ohne klaren, getesteten Migrations-/Adapterpfad.
- Unterschiedliche Maschinen-, Schicht-, Kapazitäts- oder Statusdefinitionen.
- Ein integriertes Modul, das nur eine abgespeckte oder veraltete Version der Standalone-Anwendung darstellt.
- Eine Standalone-Version, die nach der Integration nicht mehr weiterentwickelt wird.
- Unkontrollierte Datenbankänderungen oder parallele Schreibpfade.

**Ein gemeinsamer Kern ist die maßgebliche Quelle der Wahrheit.** Änderungen an der Auslastung werden am gemeinsamen Kern bzw. an den gemeinsamen Modulen vorgenommen und stehen danach in beiden Bereitstellungsformen zur Verfügung.

---

## 3. Phase 0 – Bestandsaufnahme beider Programme

Vor jeder Implementierung müssen beide Codebasen und ihre tatsächliche Laufzeitarchitektur geprüft werden.

### 3.1 Repositorys und Versionen identifizieren

Ermitteln und dokumentieren:
- Repository der Rohrlaser-Kalkulation,
- Repository der eigenständigen Rohrlaser-Auslastung,
- aktuelle Branches und Commits,
- aktuelle Programmversionen,
- verwendete Programmiersprache und UI-Technologie,
- Startpunkte und Build-Prozesse,
- Datenbanktechnologie und Datenbankzugriff,
- Server-/Client-Aufteilung,
- Installations- und Updateverfahren,
- externe und interne Abhängigkeiten.

Keine Repository-Namen, Technologien oder Versionsnummern erraten. Falls der Zugriff auf eines der Repositorys fehlt, dies ausdrücklich melden und die fehlenden Informationen anfordern.

### 3.2 Funktionen vollständig erfassen

Die Standalone-Auslastung vollständig inventarisieren:
- Maschinenverwaltung,
- Maschinen T03, T11 und LT7, soweit im aktuellen Stand vorhanden,
- Kapazitäts- und Schichtdefinitionen,
- Auftrags-/Arbeitsvorrat,
- Planung und Zuordnung,
- Auslastungsberechnung,
- Zeit- und Terminlogik,
- Status und Fortschritt,
- Filter und Ansichten,
- Kalender-/Zeitachsenansichten,
- Konflikt- und Überlastungsanzeigen,
- Benutzer und Mehrbenutzerverhalten,
- Historie und Änderungsverfolgung,
- Import-/Exportfunktionen,
- Berichte und Auswertungen,
- Einstellungen,
- Rechte und Rollen,
- Datenbank- und Synchronisationsfunktionen.

Nur tatsächlich vorhandene Funktionen als Bestand dokumentieren. Geplante oder gewünschte Funktionen getrennt als Zukunftsthemen aufführen.

### 3.3 Integrationsfähigkeit prüfen

Untersuchen:
- Welche Komponenten können direkt wiederverwendet werden?
- Welche Komponenten sind an den Standalone-Start gebunden?
- Welche Funktionen sind an die Rohrlaser-Kalkulation gekoppelt?
- Gibt es bereits gemeinsame Bibliotheken oder Services?
- Welche Daten werden benötigt und wo liegen sie?
- Welche Daten müssen zwischen Kalkulation und Auslastung ausgetauscht werden?
- Gibt es bereits eindeutige Auftrags-/Angebots-/Bauteil-IDs?
- Wie werden gleichzeitige Änderungen mehrerer Benutzer behandelt?
- Wie werden Verbindungsabbrüche und Serverausfälle behandelt?
- Wie werden Datenbankversionen und Migrationen verwaltet?

### 3.4 Ergebnis Phase 0

Ein Audit-Bericht mit:
1. Repository- und Versionsübersicht,
2. vollständigem Funktionsinventar,
3. Architekturdiagramm des aktuellen Zustands,
4. Datenflussdiagramm,
5. Datenmodell und Schlüsselbeziehungen,
6. wiederverwendbaren Komponenten,
7. Integrationshindernissen,
8. Risiken,
9. konkretem Zielarchitekturvorschlag,
10. Migrations- und Einführungsplan.

**In Phase 0 keine produktiven Daten, Datenbankschemata oder bestehenden Installationen verändern.**

---

## 4. Modul in der Rohrlaser-Kalkulation

### 4.1 Eigenständiger Navigationseintrag

Die Auslastung wird als klar erkennbares eigenes Modul in die Rohrlaser-Kalkulation eingebunden.

Anforderungen:
- eigener Eintrag in der linken Hauptnavigation,
- konsistente Gestaltung mit den übrigen Programm-Modulen,
- eigener Arbeitsbereich mit vollständiger Auslastungsoberfläche,
- einheitliche Fenster- und Navigationslogik,
- kein unnötiges zusätzliches externes Programmfenster, sofern die bestehende UI-Architektur eine echte Integration ermöglicht,
- vorhandene Standalone-Bedienung bleibt erhalten.

### 4.2 Moduloption und Sichtbarkeit

Die Auslastung muss als optionales Modul über die vorhandene zentrale Modul-/Optionenverwaltung steuerbar sein.

Wenn das Modul deaktiviert ist:
- kein Eintrag in der linken Seitenleiste,
- keine Untermenüs, Reiter oder Buttons,
- keine Dashboard-Kacheln,
- keine Such- oder Filtereinträge,
- keine Kontextmenüeinträge,
- keine sonstigen sichtbaren Einstiegspunkte im Programm.

Es darf nicht lediglich ausgegraut oder mit „Modul deaktiviert“ angezeigt werden. Die Sichtbarkeit muss zentral und konsistent gesteuert werden.

Direkte interne Aufrufe müssen den Modulstatus und die bestehenden Berechtigungen prüfen. Das Ausblenden der Navigation ersetzt keine Sicherheitsprüfung.

### 4.3 Berechtigungen

- Bestehende Benutzer- und Rollenrechte aus beiden Programmen prüfen.
- Vorhandene Berechtigungen nicht stillschweigend erweitern.
- Modulaktivierung und Benutzerberechtigung sind zwei unterschiedliche Prüfungen.
- Nur berechtigte Benutzer dürfen planen, ändern, freigeben oder Einstellungen verwalten.
- Rechte und Rollen müssen in Standalone und integrierter Variante identisch ausgewertet werden.
- Keine separate Rechteverwaltung schaffen, die zu unterschiedlichen Ergebnissen führt.

---

## 5. Gemeinsamer Datenbestand und Datenintegration

Die Datenhaltung ist besonders sorgfältig zu planen, weil mehrere Benutzer und beide Programmvarianten auf denselben Planungsstand zugreifen können.

### 5.1 Grundsatz

Beide Varianten müssen denselben verbindlichen Datenbestand nutzen. Es darf nicht passieren, dass:
- die Standalone-Version andere Maschinenbelegungen zeigt,
- die integrierte Version einen älteren Planungsstand zeigt,
- Änderungen nur in einer Anwendung gespeichert werden,
- Benutzer unbemerkt auf getrennten Datenbanken arbeiten.

### 5.2 Datenbank zuerst analysieren

Vorhandene Datenbanktechnologie, Tabellen, IDs, Constraints und Migrationen untersuchen. Nicht ohne Analyse eine neue Datenbank einführen.

Falls beide Programme bereits dieselbe zentrale Serverdatenbank nutzen können, diesen Weg bevorzugt prüfen.

Wenn eine gemeinsame Datenbank nicht unmittelbar möglich ist:
- einen klaren gemeinsamen Datenservice definieren,
- keine unkontrollierte direkte Datenbankkopie,
- Synchronisationsregeln, Konfliktauflösung und Wiederanlauf dokumentieren,
- keine zwei voneinander unabhängigen Wahrheiten zulassen.

### 5.3 Datenmodell und Integrität

Prüfen und absichern:
- stabile IDs für Maschinen und Planungsobjekte,
- eindeutige Auftragsreferenzen,
- Zeiträume und Zeitzonen,
- Kapazitäts- und Schichtzuordnung,
- Status und Fortschritt,
- Benutzer und Änderungszeitpunkte,
- Version/Revision eines Planungseintrags,
- Historie und Auditierbarkeit.

Keine vorhandenen Daten löschen oder umdeuten. Migrationen müssen nachvollziehbar, getestet und rückrollbar sein.

### 5.4 Gleichzeitige Benutzer

- Änderungen müssen transaktionssicher gespeichert werden.
- Konflikte zwischen zwei Benutzern müssen erkannt werden.
- Keine stille Überschreibung neuerer Planungsdaten.
- Änderungen mit Benutzer, Zeitpunkt und betroffenen Objekten protokollieren, soweit fachlich und datenschutzrechtlich zulässig.
- Aktualisierung in beiden Programmvarianten muss zeitnah und konsistent erfolgen.
- Bei Verbindungsverlust keine falsche Erfolgsmeldung.
- Nicht synchronisierte Änderungen müssen klar gekennzeichnet sein.

---

## 6. Verbindung zur Rohrlaser-Kalkulation

Die Integration soll einen sinnvollen Datenfluss zwischen Kalkulation und Auslastungsplanung ermöglichen. Dabei darf die Auslastung nicht unkontrolliert in die bestehende Kalkulationslogik eingreifen.

### 6.1 Datenübergabe untersuchen

Zuerst feststellen, welche Informationen aus der Rohrlaser-Kalkulation zuverlässig zur Auslastungsplanung übergeben werden können, z. B.:
- Angebots-/Auftragsreferenz,
- Auftragsposition,
- Bauteil-/Artikelreferenz,
- Stückzahl,
- Material,
- Maschine bzw. Maschinengruppe, sofern bereits bestimmt,
- kalkulierte Bearbeitungszeit, sofern vorhanden und fachlich freigegeben,
- Termin- und Prioritätsinformationen,
- Fertigungsstatus.

Nur Felder übernehmen, die im aktuellen Datenmodell vorhanden und fachlich eindeutig sind. Keine Bearbeitungszeiten oder Maschinenzuordnungen schätzen, wenn diese nicht belastbar vorliegen.

### 6.2 Übergabe und Aktualisierung

Prüfen und definieren:
- wann ein Auftrag für die Auslastung sichtbar wird,
- ob die Übergabe automatisch oder bewusst durch einen Benutzer erfolgt,
- wie Änderungen an Stückzahl, Termin oder Auftragsstatus übertragen werden,
- wie Stornierungen behandelt werden,
- wie doppelte Übergaben verhindert werden,
- wie bereits eingeplante Aufträge bei Änderungen behandelt werden,
- wie Rückmeldungen aus der Auslastung in der Kalkulation angezeigt werden.

Die genaue fachliche Regelung ist vor Umsetzung als Prozessdiagramm vorzulegen.

### 6.3 Keine ungewollte Rückwirkung

Die Auslastungsplanung darf ohne explizite Freigabe:
- keine Angebotspreise verändern,
- keine Kalkulation neu berechnen,
- keine Aufträge freigeben,
- keine Produktionsdaten überschreiben,
- keine Maschinenprogramme oder STEP-Daten verändern.

Eine spätere Rückmeldung von Planungsstatus oder geplantem Termin muss über klar definierte Schnittstellen erfolgen.

---

## 7. Standalone und integrierte Variante dauerhaft synchron halten

Dies ist eine der wichtigsten Anforderungen des Auftrags.

### 7.1 Gemeinsame Version

- Beide Varianten verwenden dieselbe fachliche Modulversion.
- Keine unabhängigen Versionsnummern für denselben Auslastungskern.
- Der integrierte Modulstand muss eindeutig zur Standalone-Version passen.
- Die Versionsanzeige muss erkennen lassen, welche gemeinsame Auslastungsversion verwendet wird.
- Bei jedem Release müssen beide Bereitstellungsformen aus demselben freigegebenen Quellstand gebaut werden.

### 7.2 Ein gemeinsamer Release-Prozess

Ziel:
1. Änderung am gemeinsamen Auslastungskern entwickeln.
2. Tests für den Kern ausführen.
3. Integrationstest in der Rohrlaser-Kalkulation ausführen.
4. Standalone-Start und Standalone-Funktionen testen.
5. Beide Artefakte aus demselben Commit/Tag bauen.
6. Beide Varianten mit derselben Auslastungsmodul-Version kennzeichnen.
7. Release-Paket und Dokumentation gemeinsam erstellen.
8. Freigabe durch Patrick.

Es darf nicht vorkommen, dass eine neue Funktion nur in der integrierten Variante oder nur in der Standalone-Version verfügbar ist.

### 7.3 CI-/Build-Prüfungen

Automatisierte Prüfungen vorsehen:
- gemeinsamer Kern wird nur einmal gebaut bzw. eindeutig paketiert,
- Standalone-Build verwendet den gemeinsamen Kern,
- Rohrlaser-Kalkulation bindet dieselbe Kernversion ein,
- Versions-/Commit-Metadaten stimmen überein,
- keine veraltete Kopie des gemeinsamen Codes ist eingebunden,
- beide Startvarianten bestehen ihre Smoke-Tests,
- zentrale Kern- und Regressionstests bestehen.

Wenn die aktuelle Repository-Aufteilung keinen gemeinsamen Build zulässt, zuerst ein Konzept für Repository-/Package-Struktur vorlegen. Keine komplexe Repository-Migration ohne Freigabe durchführen.

### 7.4 Versionsmanifest

Ein nachvollziehbares Manifest vorsehen, beispielsweise mit:
- Produktversion Rohrlaser-Kalkulation,
- Auslastungsmodul-Version,
- Git-Commit bzw. Quellrevision,
- Build-ID,
- Datenbankschema-Version,
- Kompatibilitätsbereich.

Die Werte müssen beim Build automatisch aus dem tatsächlichen Quellstand erzeugt werden. Keine manuell gepflegten, auseinanderlaufenden Versionsangaben.

---

## 8. Updates und Offline-Betrieb

Die bekannte Updatevorgabe des Gesamtprojekts ist einzuhalten.

- Updates ausschließlich über signierte `.rlupdate`-Dateien.
- Keine automatischen GitHub-Downloads.
- Keine externe Update- oder Lizenzprüfung.
- Keine Cloud-Abhängigkeit.
- Keine neue ausgehende Internetkommunikation.
- Updateprüfung und Signaturvalidierung müssen offline bzw. über den vorgesehenen internen Prozess funktionieren.
- SHA-256-Prüfung und Signaturvalidierung gemäß bestehender Projektarchitektur.
- Backup und Rollback für Programm- und Datenbankänderungen berücksichtigen.
- Server und Clients dürfen keine Berechnungen oder Updateentscheidungen an externe Dienste auslagern.

### 8.1 Gemeinsames Updatepaket

Prüfen, wie Standalone-Auslastung und integrierte Rohrlaser-Kalkulation gemeinsam ausgeliefert werden:
- gemeinsamer Auslastungskern in beiden Varianten,
- kompatible Programm- und Modulversionen,
- definierte Mindestversionen,
- sichere Aktualisierung ohne gemischte Modulstände,
- klare Fehlermeldung bei inkompatiblen Versionen,
- Rollback auf den vorherigen freigegebenen Stand.

Ein Update darf nicht die integrierte Variante aktualisieren und die Standalone-Variante unbemerkt auf einem inkompatiblen Stand zurücklassen – oder umgekehrt.

Wenn die Standalone-Version separat installiert ist, muss der Updateprozess beide Installationsformen kontrolliert berücksichtigen. Keine Installation oder Datenbank darf ohne vorherige Prüfung überschrieben werden.

---

## 9. Benutzeroberfläche und Bedienung

Die integrierte Auslastung muss sich optisch in die Rohrlaser-Kalkulation einfügen, ohne die bestehende eigenständige Bedienbarkeit zu verlieren.

### Anforderungen
- konsistentes Designsystem,
- einheitliche Navigation,
- gleiche Bezeichnungen und Statusdarstellungen,
- gleiche Filter- und Sortierlogik,
- gleiche fachliche Funktionen,
- klare Kennzeichnung von Maschine, Zeitraum, Belegung und Konflikt,
- verständliche leere und fehlerhafte Zustände,
- keine doppelten Navigationsleisten,
- keine unnötigen Fensterwechsel,
- bei Standalone und Integration möglichst gleiche Bedienabläufe.

Unterschiede dürfen nur dort bestehen, wo sie technisch erforderlich sind (z. B. Einbettung in die Hauptnavigation). Fachliche Unterschiede sind nicht zulässig.

Vor dem Umbau mindestens diese Ansichten als Vorher-/Nachher-Konzept zeigen:
1. Hauptübersicht der Auslastung,
2. Maschinenansicht,
3. Planungs-/Belegungsansicht,
4. Detailansicht eines Planungseintrags,
5. Konflikt-/Überlastungsanzeige.

Designfreigabe durch Patrick vor der umfassenden UI-Integration.

---

## 10. Maschinen- und Kapazitätslogik

Die vorhandene Logik muss vollständig erhalten und auf gemeinsame Nutzung umgestellt werden.

### Prüfpunkte
- Maschinenstammdaten,
- Maschinenverfügbarkeit,
- Schichten und Arbeitszeiten,
- Pausen und Feiertage, sofern vorhanden,
- Kapazitätswerte,
- geplante und tatsächliche Laufzeiten,
- Rüstzeiten, sofern vorhanden,
- Maschinenstillstand und Sperrzeiten,
- Prioritäten,
- Terminüberschneidungen,
- Überlastung,
- manuelle Eingriffe,
- Konfliktbehandlung.

Die Maschinen T03, T11 und LT7 sind im aktuellen Datenbestand zu verifizieren. Werte nicht aus dem Namen ableiten.

Keine Berechnungslogik vereinfachen oder verändern, nur um die Integration zu erleichtern. Bei erkannter fachlicher Schwäche zuerst separaten Befund mit Beispiel und Änderungsvorschlag vorlegen.

---

## 11. Performance und Stabilität

- Integration darf die Startzeit der Rohrlaser-Kalkulation nicht unverhältnismäßig erhöhen.
- Das Auslastungsmodul soll erst geladen werden, wenn es benötigt wird, sofern das technisch sinnvoll ist.
- Große Planungszeiträume effizient laden.
- Keine blockierenden Abfragen im UI-Hauptthread.
- Keine doppelten Hintergrundprozesse, wenn Standalone und Hauptprogramm parallel laufen.
- Gemeinsame Datenbankzugriffe müssen Verbindungspooling und Transaktionsregeln berücksichtigen, soweit die vorhandene Architektur dies vorsieht.
- Ressourcen beim Schließen des Moduls korrekt freigeben.
- Fehler im Auslastungsmodul dürfen die übrige Rohrlaser-Kalkulation nicht zum Absturz bringen.
- Ein Fehler beim Laden des Moduls darf nicht den Start des Hauptprogramms verhindern; stattdessen kontrollierte Fehlermeldung und Diagnosemöglichkeit.

Parallelbetrieb testen: Standalone-Auslastung und integrierte Auslastung dürfen nicht zu inkonsistenten Daten oder gegenseitiger Blockierung führen.

---

## 12. Sicherheits- und Netzwerkregeln

- Keine neue externe Kommunikation.
- Keine Cloud-Dienste oder externen APIs.
- Keine Telemetrie.
- Keine externen Schriftarten, Skripte oder CDNs.
- Bestehende Netzwerkschutzmechanismen bleiben aktiv.
- Datenzugriffe ausschließlich über die vorgesehenen internen Schnittstellen.
- Berechtigungen auf Server-/Serviceebene durchsetzen; UI-Ausblendung allein reicht nicht.
- Keine geheimen Schlüssel oder Passwörter in Quellcode, Konfigurationsdateien oder Logs.
- Fehlerprotokolle dürfen keine sensiblen Kunden- oder Auftragsdaten offenlegen.

---

## 13. Testplan

### 13.1 Kernlogik

Alle bestehenden Tests der Standalone-Auslastung müssen weiter bestehen. Gemeinsame Kernlogik mit eigenen Regressionstests absichern.

### 13.2 Funktionsgleichheit

Für identische Eingaben muss die Standalone-Variante dasselbe fachliche Ergebnis liefern wie das integrierte Modul.

Testfälle:
- dieselbe Maschine und derselbe Zeitraum,
- dieselben Aufträge und Planungsdaten,
- dieselben Filter und Sortierungen,
- dieselben Kapazitäts- und Schichtdaten,
- dieselben manuellen Änderungen,
- dieselben Konfliktfälle.

Ergebnisse automatisiert vergleichen, soweit sinnvoll. Keine nur optisch ähnliche, fachlich abweichende Implementierung akzeptieren.

### 13.3 Datenkonsistenz

1. Planung in Standalone ändern.
2. Änderung im integrierten Modul prüfen.
3. Planung im integrierten Modul ändern.
4. Änderung in Standalone prüfen.
5. Beide Varianten gleichzeitig öffnen.
6. Gleichzeitige Änderungen am selben Eintrag simulieren.
7. Netzwerkunterbrechung während eines Speichervorgangs simulieren.
8. Neustart beider Varianten durchführen.
9. Datenbestand und Historie vergleichen.

### 13.4 Build- und Release-Tests

- Standalone-Build erfolgreich,
- integrierter Build erfolgreich,
- beide Builds aus derselben freigegebenen Revision,
- identische Modulversion,
- Versionsmanifest korrekt,
- `.rlupdate`-Paket korrekt signiert und geprüft,
- Update beider Bereitstellungsformen erfolgreich,
- Rollback getestet,
- keine externe Kommunikation.

### 13.5 Regression der Rohrlaser-Kalkulation

- Hauptprogramm startet auch ohne aktiviertes Auslastungsmodul.
- Deaktiviertes Modul ist vollständig unsichtbar.
- Andere Module funktionieren unverändert.
- Aktiviertes Modul lässt sich öffnen und schließen.
- Absturz oder Fehler der Auslastung beschädigt keine anderen Programmteile.
- Bestehende Anfrage-, Kalkulations- und Produktionsabläufe bleiben unverändert.

---

## 14. Umsetzung in Arbeitspaketen

### Paket 1 – Bestandsaufnahme
Beide Programme, Repositorys, Versionen, Funktionen, Datenbanken, Build- und Updateprozesse untersuchen.

**Lieferung:** Audit-Bericht, Funktionsinventar, Abhängigkeits- und Datenflussdiagramm.

### Paket 2 – Zielarchitektur
Gemeinsamen Auslastungskern, Modulgrenzen, Datenzugriff, Startvarianten und Buildstrategie entwerfen.

**Lieferung:** Architekturkonzept mit Alternativen, Entscheidungsempfehlung, Risiken und Migrationsplan.

### Paket 3 – Versions- und Buildstrategie
Gemeinsame Modulversion, Manifest, Build- und Releaseprozess sowie `.rlupdate`-Einbindung definieren.

**Lieferung:** konkretes Versions-/Releasekonzept und CI-Prüfplan.

### Paket 4 – Gemeinsamen Kern herstellen
Nur nach Freigabe: gemeinsame Fachlogik und wiederverwendbare UI-/Servicekomponenten herauslösen bzw. konsolidieren. Keine zweite Implementierung zurücklassen.

### Paket 5 – Integration in Rohrlaser-Kalkulation
Eigenen Navigationseintrag, Modulaktivierung, Berechtigungsprüfung und integrierten Arbeitsbereich einbauen.

### Paket 6 – Standalone-Start erhalten
Standalone-Anwendung auf denselben Kern umstellen. Keine abgespeckte Parallelversion.

### Paket 7 – Daten- und Parallelbetrieb
Gemeinsame Datenhaltung, Mehrbenutzerverhalten, Konflikte, Neustart und Verbindungsabbrüche testen.

### Paket 8 – Updates und Releases
Beide Varianten aus demselben Stand bauen und gemeinsam über den freigegebenen Updateprozess bereitstellen.

### Paket 9 – Abnahme und Dokumentation
Vollständige Regression, Vorher-/Nachher-Screenshots, Performancewerte, Installations- und Administrationsdokumentation.

---

## 15. GitHub- und Freigabeprozess

- Aktuelle Branches und Commits beider Repositorys dokumentieren.
- Nicht direkt auf `main` entwickeln.
- Eigene, eindeutig benannte Branches nutzen.
- Keine fremden Branches überschreiben oder rebasen.
- Zuerst Konzept-/Architektur-PR vorlegen.
- Keine Repository-Zusammenführung, große Verzeichnisverschiebung oder Datenbankmigration ohne Freigabe.
- Implementierung in nachvollziehbaren PRs.
- Jeder PR enthält:
  - Umfang und Ziel,
  - geänderte Komponenten,
  - Auswirkungen auf Standalone und Integration,
  - Datenbank-/Migrationsauswirkungen,
  - Tests und tatsächliche Ergebnisse,
  - Versions-/Buildinformationen,
  - Risiken und Rollback,
  - Dokumentationsänderungen.
- Keine automatische Zusammenführung.
- Patrick entscheidet über Architektur, Migration, Release und Merge.

---

## 16. Nicht-Ziele ohne gesonderte Freigabe

Nicht Bestandteil dieses Auftrags:
- neue Maschinen oder Maschinenkapazitäten erfinden,
- vorhandene Auslastungsberechnungen fachlich verändern,
- Produktionsfreigaben automatisieren,
- Kalkulationspreise oder Angebotsdaten verändern,
- Maschinenprogramme oder STEP-Dateien verändern,
- Produktionssteuerung/PLC-Anbindung hinzufügen,
- externe Cloud- oder KI-Dienste integrieren,
- neue externe Netzwerkkommunikation,
- Datenbankmigration ohne Konzept und Freigabe,
- die Standalone-Anwendung ersatzlos entfernen.

Neue Funktionen zur intelligenten Produktionsplanung oder Optimierung können später separat geplant werden. Zuerst muss die bestehende Auslastung vollständig und stabil integriert werden.

---

## 17. Abnahmekriterien

Die Integration ist erst abnahmefähig, wenn alle folgenden Punkte erfüllt sind:

1. Die Auslastung ist als eigenes Modul in der Rohrlaser-Kalkulation verfügbar.
2. Die Standalone-Anwendung bleibt weiterhin start- und nutzbar.
3. Beide Varianten verwenden denselben fachlichen Kern.
4. Es gibt keine doppelte oder auseinanderlaufende Berechnungslogik.
5. Beide Varianten verwenden denselben verbindlichen Datenbestand bzw. denselben zentralen Datenservice.
6. Änderungen in der einen Variante erscheinen korrekt in der anderen.
7. Gleichzeitige Nutzung führt nicht zu stillen Datenüberschreibungen.
8. Beide Varianten werden aus demselben freigegebenen Quellstand gebaut.
9. Die gemeinsame Modulversion und Buildrevision sind sichtbar und nachvollziehbar.
10. Ein Release hält beide Varianten kompatibel und auf demselben Stand.
11. Updates erfolgen ausschließlich über das vorgesehene signierte `.rlupdate`-Verfahren.
12. Keine externe Kommunikation wurde hinzugefügt.
13. Deaktiviertes Auslastungsmodul ist in der Rohrlaser-Kalkulation vollständig unsichtbar.
14. Bestehende Funktionen der Rohrlaser-Kalkulation bleiben erhalten.
15. Tests, Dokumentation, Screenshots und Rollback-Nachweis liegen vor.
16. Patrick hat die Integration ausdrücklich freigegeben.

---

## 18. Erwartete Lieferung von Claude

Vor Implementierungsfreigabe:
- Audit beider Programme,
- vollständiges Funktionsinventar,
- Ist-Architektur und Zielarchitektur,
- Datenfluss und Datenmodell,
- Vorschlag für gemeinsame Codebasis,
- Vorschlag für gemeinsame Versionierung und Builds,
- Update- und Migrationskonzept,
- Risikoanalyse,
- Umsetzungsplan mit Arbeitspaketen,
- offene Fragen mit konkreten Auswirkungen.

Nach Freigabe:
- integriertes Modul,
- weiterhin lauffähige Standalone-Version,
- gemeinsamer Auslastungskern,
- gemeinsamer Release-/Versionsprozess,
- automatisierte Tests,
- Updatepaket und Rollback-Nachweis,
- technische Dokumentation,
- Installations-/Administrationsanleitung,
- Draft-PR(s) mit Testprotokoll.

---

## 19. Abschließende Arbeitsanweisung

Beginne ausschließlich mit **Paket 1 und Paket 2**: Untersuche die tatsächlichen Repositorys und den aktuellen Stand beider Programme. Erfinde keine Architekturdetails und beginne nicht mit einer vorschnellen Codeverschiebung.

Lege anschließend einen belastbaren Vorschlag vor, wie die Auslastung als eigenes Modul in die Rohrlaser-Kalkulation integriert wird und die eigenständige Anwendung trotzdem dauerhaft denselben Stand behält.

**Die entscheidende Architekturvorgabe lautet: eine Auslastungsanwendung, ein gemeinsamer fachlicher Kern, ein gemeinsamer Datenstand und ein gemeinsamer Release-Stand – zwei mögliche Start-/Bereitstellungsformen.**

Warte auf Patricks ausdrückliche Freigabe, bevor du Repository-Strukturen, Datenbanken, Installationen oder produktive Abläufe veränderst.
