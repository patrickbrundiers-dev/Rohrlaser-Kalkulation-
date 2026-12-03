> Ablage des Auftrags wie von Patrick am 03.12.2026 im Projekt-Thread übergeben (inkl. Ergänzung A).
> Freigabestatus: **freigegeben von Patrick am 03.12.2026** („Auftrag freigegeben alle Empfehlungen umsetzen“): Designkonzept, F1–F6 nach Empfehlung, Paket M. Pakete 3–7 starten nach Merge der Kette #774–#784 und Abgleich mit C-2026-003.
> Ergebnisse Phase 0: [Audit](../../KI_BERICHTE/ANALYSEN/A-2026-004_Phase0_Audit_Anfrageverwaltung.md), [Designkonzept](../../KI_BERICHTE/ANALYSEN/A-2026-004_Designkonzept_Anfrageverwaltung.md).

# A-2026-004 – Vollständiges UI-Redesign der Anfrageverwaltung
**Projekt:** Rohrlaser Kalkulation  
**Auftragnehmer:** Claude (Implementierung)  
**Auftraggeber / Freigabe:** Patrick Brundiers  
**Priorität:** Hoch  
**Status:** Konzept- und Entwicklungsauftrag – vor Umsetzung Bestandsaufnahme und Designkonzept vorlegen  
**Ziel:** Die Anfrageverwaltung fachlich unverändert erhalten und ihre gesamte Bedienoberfläche auf ein modernes, konsistentes, effizientes Desktop-UI-Niveau bringen.

---

## 1. Ausgangslage und Zielsetzung

Als visuelle Referenz dient der von Patrick bereitgestellte Screenshot mit den Ansichten „Vorher (0.9.624)“ und „Nachher (0.9.625)“.

Der Screenshot zeigt eine bereits umfangreiche Anfrageverwaltung mit unter anderem:
- Status-/Ordnerbereichen und Zählern,
- Such- und Filtermöglichkeiten,
- einer Liste eingegangener Anfragen,
- einer zentralen Detailansicht mit Kunden-, Anfrage-, Bearbeitungs- und technischen Informationen,
- Dokumenten- und E-Mail-Bereichen,
- Aktionen wie Bearbeiten, Kalkulieren, Rückfrage, Warten, Zurückgeben, als erledigt markieren und Löschen,
- weiteren Werkzeugen und Navigationsbereichen.

Die Version 0.9.625 zeigt gegenüber 0.9.624 einzelne Änderungen, aber noch keine grundlegende Neugestaltung. Die Oberfläche wirkt weiterhin sehr dicht: viele kleine Schaltflächen und Filter, wenig visuelle Hierarchie, zahlreiche Informationen in einer langen Text-/Detailfläche und eine hohe Bedienkomplexität.

**Das Ziel ist ausdrücklich kein kosmetischer Button-Austausch.** Die komplette Anfrageverwaltung soll als zusammenhängender Arbeitsbereich neu konzipiert werden. Mitarbeiter müssen schnell erkennen:
1. Welche Anfrage ist neu bzw. dringend?
2. Wer bearbeitet sie?
3. Was ist der aktuelle Bearbeitungsstand?
4. Welche Informationen oder Dokumente fehlen?
5. Was ist der nächste sinnvolle Arbeitsschritt?
6. Wo befinden sich E-Mails, STEP-Dateien, Anhänge und Kalkulationsergebnisse?

Die Oberfläche soll modern, ruhig, professionell, schnell erfassbar und für den täglichen Einsatz mit vielen Anfragen geeignet sein.

---

## 2. Verbindliche Leitplanken

### 2.1 Fachlogik schützen

- Keine fachliche Änderung an der Anfrageverarbeitung im Rahmen des reinen UI-Redesigns.
- Bestehende Statusübergänge, Regeln, Berechtigungen, Fristen, Zuordnungen und Aktionen müssen erhalten bleiben.
- Keine Statuswerte, Ordner, Aufgaben oder Bearbeitungszustände nur aus optischen Gründen zusammenlegen oder entfernen.
- Keine Änderung an der Datenbankstruktur, sofern sie nicht nach separater Analyse zwingend erforderlich ist.
- Keine Änderung an Server-/Client-Aufgabenteilung oder Synchronisationslogik.
- Keine Änderung an E-Mail-Import, Outlook-Anbindung, Dateiverarbeitung, STEP-Import, Kalkulation oder Angebotsübergabe.
- UI darf keine fachlichen Entscheidungen stillschweigend treffen.
- Bestehende Aktionen müssen weiterhin dieselben fachlichen Funktionen und Sicherheitsprüfungen aufrufen.

### 2.2 Technische Leitplanken

- Zuerst die tatsächlich verwendete UI-Technologie, Architektur, Komponenten und Einstiegspunkte im aktuellen Repository feststellen.
- Keine neue UI-Bibliothek oder umfangreiche Abhängigkeit ohne begründete Bewertung einführen.
- Bestehende Plattform- und Windows-Kompatibilität erhalten.
- Keine Web-/Cloud-Abhängigkeit und keine externe Kommunikation für das UI einführen.
- Keine Telemetrie, Tracking- oder externe Schrift-/Icon-CDNs.
- Keine Zugangsdaten, Kundendaten oder Anfrageinhalte in Logs oder Screenshots ausgeben.
- Bestehende Sicherheits- und Netzwerkschutzmechanismen bleiben unangetastet.
- Keine großen monolithischen UI-Dateien weiter aufblähen. Wiederverwendbare Komponenten sauber strukturieren.
- UI-Zustand, Auswahl, Filter und Navigation dürfen nicht zu inkonsistenten oder verlorenen Bearbeitungsständen führen.

### 2.3 Entwicklungsregeln

- Nicht direkt auf `main` entwickeln.
- Eigenen aussagekräftigen Branch anlegen.
- Vor der Implementierung eine Bestandsaufnahme und einen konkreten UI-Plan erstellen.
- Bei Änderungen an kritischen Anfrageabläufen zuerst Konzept und Auswirkungen dokumentieren.
- Keine anderen Agenten-Branches überschreiben oder umschreiben.
- Tests ausführen und Ergebnisse dokumentieren.
- Änderungen als Draft-PR mit Screenshots und vollständiger Beschreibung bereitstellen.
- Keine Zusammenführung und keine Veröffentlichung ohne ausdrückliche Freigabe von Patrick.

---

## 3. Phase 0 – Bestandsaufnahme vor jeder Änderung

Zuerst den aktuellen Stand des Repositorys und die tatsächlich ausgelieferte Version prüfen. Nicht von älteren Screenshots, Branches oder früheren Analysen ausgehen.

### 3.1 Zu untersuchende Bereiche

Die vollständige Anfrageverwaltung verfolgen:
- Hauptfenster und Einstiegspunkt,
- Navigation und Seiten-/Bereichswechsel,
- Anfrageordner und Statuszähler,
- Anfrageübersicht und Tabellen-/Listenkomponenten,
- Suche und Filter,
- Detailansicht,
- Kunden- und Ansprechpartnerdaten,
- Bearbeitungsstatus und nächste Aufgabe,
- E-Mail-Verlauf,
- Dokumente und Anhänge,
- STEP-/CAD-Dateien und technische Informationen,
- Aktionen und Aktionsmenüs,
- Rückfragen, Wiedervorlagen und Wartezustände,
- Zuordnung zu Bearbeitern,
- Löschen, Archivieren und Wiederherstellen,
- Fenstergrößen, Skalierung und Bildschirmauflösungen,
- Tastaturbedienung und Fokusführung.

### 3.2 Bestandsaufnahme dokumentieren

Erstelle eine Tabelle mit:
- UI-Bereich,
- aktueller Implementierungsdatei bzw. Komponente,
- vorhandenen Funktionen,
- fachlichen Abhängigkeiten,
- bekannten Problemen,
- vorgeschlagener Neugestaltung,
- Risiko der Änderung.

Jede Aussage zur vorhandenen Funktion muss durch konkrete Fundstellen im Repository belegt sein (Datei und möglichst Symbol/Funktion). Vermutungen als solche kennzeichnen.

### 3.3 Vorhandene Funktionen sichern

Vor dem Redesign eine vollständige Funktionsliste erstellen. Dazu die sichtbaren Bedienelemente und alle dahinterliegenden Aktionen erfassen. Nicht nur die im Screenshot erkennbaren Funktionen berücksichtigen.

Ergebnis von Phase 0:
1. Bestandsaufnahme,
2. Funktionsinventar,
3. Abhängigkeitsübersicht,
4. UI-Problemliste,
5. Vorschlag für Komponenten- und Layoutstruktur,
6. Liste der Risiken und offenen Fragen.

**Nach Phase 0 noch keine fachlich wirksamen Änderungen durchführen.** Das Designkonzept und die geplanten Screens müssen Patrick zur Freigabe vorgelegt werden.

---

## 4. Zielbild – moderner Arbeitsbereich

### 4.1 Grundlayout

Die Anfrageverwaltung soll eine klare, adaptive Arbeitsoberfläche erhalten. Bevorzugtes Grundprinzip:

```text
┌──────────────────────────────────────────────────────────────────────┐
│ Anfrageverwaltung     Suche ...                 Aktualisieren  ⋯    │
├──────────────────────────────────────────────────────────────────────┤
│ Neu  | In Bearbeitung | Wartet | Rückfrage | Erledigt | Archiv       │
├──────────────────────────────────────────────────────────────────────┤
│ Filter / Ansichten / Sortierung                                      │
├───────────────────────┬──────────────────────────────────────────────┤
│                       │ Anfragekopf                                  │
│ Anfrage-/Arbeitsliste │ Kunde · Anfrage-Nr. · Priorität · Status     │
│                       ├──────────────────────────────────────────────┤
│ Nr. / Kunde           │ Nächster Schritt / Bearbeiter / Frist        │
│ Kurzbeschreibung      ├──────────────────────────────────────────────┤
│ Status / Priorität    │ Übersicht | E-Mails | Dateien | Technik      │
│ Bearbeiter / Datum    ├──────────────────────────────────────────────┤
│                       │                                              │
│                       │ Strukturierte Inhalte und Verlauf            │
│                       │                                              │
│                       ├──────────────────────────────────────────────┤
│                       │ Kontextabhängige Hauptaktionen               │
└───────────────────────┴──────────────────────────────────────────────┘
```

Das ist ein konzeptionelles Zielbild, keine Vorgabe, die unabhängig von der bestehenden UI-Technologie exakt so umgesetzt werden muss.

### 4.2 Drei klar erkennbare Ebenen

1. **Orientierung:** Wo bin ich? Welcher Status/Ordner ist aktiv? Welche Filter gelten?
2. **Auswahl:** Welche Anfrage bearbeite ich gerade? Welche anderen Anfragen warten?
3. **Bearbeitung:** Welche Informationen, Dateien, Nachrichten und Aktionen gehören zu dieser Anfrage?

Die Ebenen müssen visuell und funktional klar voneinander getrennt sein.

### 4.3 Adaptive Darstellung

- Die Oberfläche muss bei üblichen Desktop-Auflösungen sinnvoll funktionieren.
- Bei kleiner Fensterbreite darf die Detailansicht nicht unlesbar zusammengedrückt werden.
- Listen- und Detailbereich sollen in sinnvoller Weise größenveränderbar sein, sofern das UI-Framework dies unterstützt.
- Bei sehr schmaler Fensterbreite darf die Detailansicht in einen eigenen Bereich/Unterbildschirm wechseln.
- Keine abgeschnittenen Aktionsleisten, versteckten Pflichtinformationen oder horizontalen Scrollorgien.
- Mindestfenstergröße sinnvoll festlegen und testen.
- Windows-Anzeigeskalierung (z. B. 100 %, 125 %, 150 %) berücksichtigen.

---

## 5. Navigation und Statusbereiche

### 5.1 Statusnavigation

Die bisherigen Status-/Ordnerfunktionen bleiben vollständig erhalten. Sie sollen jedoch verständlich und platzsparend präsentiert werden.

Anforderungen:
- Statusbereiche als moderne Tabs, Segmente oder kompakte Navigationspunkte darstellen.
- Anzahl der offenen Elemente als Zähler zeigen.
- Aktive Auswahl klar hervorheben.
- Statusfarben einheitlich und sparsam verwenden.
- Lange Bezeichnungen dürfen nicht abgeschnitten werden, ohne dass der vollständige Begriff erreichbar ist.
- Leere Bereiche sinnvoll darstellen.
- Zähler müssen aus denselben fachlichen Daten stammen wie bisher; keine neu erfundene Zähllogik.

Die genaue Liste der Statusbereiche ist aus dem aktuellen Quellcode zu übernehmen. Keine Statusbezeichnung allein aufgrund des Screenshots fest verdrahten.

### 5.2 Filter

Die Filter sollen nicht länger als eine große Ansammlung kleiner Buttons erscheinen.

Stattdessen:
- häufig genutzte Filter kompakt und sichtbar,
- seltene Filter in einem ausklappbaren Bereich „Weitere Filter“,
- aktive Filter als erkennbare Filterchips,
- „Alle Filter zurücksetzen“,
- Filterzustand klar sichtbar,
- Filter kombinierbar, soweit bisher fachlich unterstützt,
- keine Filteränderung darf versehentlich den aktuellen Bearbeitungsstand verändern.

Mögliche Filterkategorien – nur soweit im Bestand vorhanden:
- Bearbeiter,
- Priorität,
- Status,
- Kunde,
- Zeitraum,
- Anfrageart,
- Wiedervorlage/Frist,
- offene Rückfrage,
- fehlende Unterlagen.

### 5.3 Gespeicherte Ansichten

Prüfen, ob vorhandene Ordner-/Ansichtslogik eine sinnvolle Trennung erlaubt:
- Meine Anfragen,
- Neu eingegangen,
- In Bearbeitung,
- Wartet auf Rückmeldung,
- Rückfragen offen,
- Erledigt,
- Alle Anfragen.

Keine neue fachliche Ordnerlogik ohne Freigabe. Falls es nur Filteransichten sind, müssen sie auch als solche behandelt werden.

---

## 6. Anfrage- und Arbeitsliste

Die Liste ist der zentrale Einstieg in die tägliche Arbeit.

### 6.1 Informationshierarchie je Eintrag

Jeder Eintrag soll auf einen Blick die wichtigsten Informationen zeigen:
- eindeutige Anfrage-ID,
- Kunde,
- kurze Betreff-/Bauteilbeschreibung,
- aktueller Status,
- Priorität, falls vorhanden,
- zuständiger Bearbeiter,
- Eingang bzw. letzte Aktivität,
- Frist/Wiedervorlage, falls vorhanden,
- Hinweise auf neue Nachrichten oder fehlende Informationen.

Nicht alle Felder müssen gleichzeitig in jeder Listenzeile stehen. Die Darstellung muss lesbar bleiben.

### 6.2 Darstellung

- klare Zeilenabstände,
- gut lesbare Schrift,
- dezente Trennlinien statt schwerer Tabellenoptik,
- Status als kompakte Kennzeichnung,
- Priorität nicht ausschließlich über Farbe kommunizieren,
- neue/unbearbeitete Anfragen deutlich, aber nicht grell hervorheben,
- ausgewählte Anfrage eindeutig markieren,
- lange Kunden- und Betrefftexte sinnvoll kürzen und vollständig per Tooltip/Detail zugänglich machen,
- Datum und Zahlen konsistent formatieren.

### 6.3 Sortierung

Bestehende Sortiermöglichkeiten erhalten. Zusätzlich prüfen:
- neueste Aktivität,
- ältester Eingang,
- höchste Priorität,
- nächste Frist,
- alphabetisch nach Kunde.

Nur tatsächlich unterstützte und fachlich eindeutige Sortierungen anbieten.

### 6.4 Bedienung

- Doppelklick-Verhalten dokumentieren und erhalten, sofern es bereits genutzt wird.
- Einfachklick darf keine unbeabsichtigte Aktion auslösen.
- Kontextmenü nur mit passenden, berechtigten Aktionen.
- Tastatursteuerung für Auswahl und Navigation vorsehen.
- Bei Aktualisierung möglichst die aktuelle Auswahl und Scrollposition erhalten, sofern der Datensatz noch existiert und weiterhin im Filter liegt.

---

## 7. Anfrage-Detailansicht

Die Detailansicht muss grundlegend neu gegliedert werden. Lange, dicht gepackte Textblöcke sollen durch klare Informationsgruppen ersetzt werden.

### 7.1 Anfragekopf

Im Kopfbereich kompakt darstellen:
- Anfrage-ID,
- Kunde,
- Betreff bzw. Projekt,
- Status,
- Priorität,
- zuständiger Bearbeiter,
- Eingangsdatum,
- letzte Aktivität.

Der Kopfbereich soll beim Wechsel zwischen Unterbereichen als Orientierung erhalten bleiben, sofern das Framework dies sinnvoll unterstützt.

### 7.2 Nächster Arbeitsschritt

Ein eigener, gut sichtbarer Bereich:
- nächste Aufgabe,
- zuständige Person,
- Frist oder Wiedervorlage,
- Wartegrund, falls vorhanden,
- offene Punkte bzw. fehlende Informationen.

Wichtig:
- Keine künstliche Aufgabe oder Frist erzeugen.
- Vorhandene Wait-/Wiedervorlage-Logik unverändert verwenden.
- Fehlende Frist als „Keine Frist gesetzt“ darstellen, nicht als scheinbar fälliges Datum.
- Status und nächste Aufgabe nicht miteinander verwechseln.

### 7.3 Informationsbereiche

Die vorhandenen Informationen in logisch getrennte Bereiche gliedern, beispielsweise:

**Übersicht**
- Kunden- und Ansprechpartnerdaten,
- Anfragebeschreibung,
- interne Hinweise,
- Zusammenfassung des Bearbeitungsstands.

**E-Mail-Verlauf**
- eingegangene und gesendete Nachrichten,
- Absender/Empfänger,
- Datum,
- Betreff,
- Nachrichtentext,
- Anhänge,
- Zuordnung zur Anfrage.

**Dateien und Dokumente**
- STEP-Dateien,
- Zeichnungen,
- PDFs,
- Bilder,
- sonstige Anhänge,
- Dateiname, Typ, Größe und Import-/Prüfstatus, soweit vorhanden.

**Technische Daten**
- erkannte Bauteile,
- Material,
- Maße,
- Stückzahlen,
- technische Prüfhinweise,
- Importergebnisse,
- Verknüpfungen zur Kalkulation.

**Aktivitäten / Historie**
- Statusänderungen,
- Bearbeiterwechsel,
- Rückfragen,
- Wiedervorlagen,
- Angebotsübergaben,
- relevante Benutzeraktionen.

Die tatsächlichen Datenquellen und vorhandenen Funktionen müssen vorher geprüft werden. Keine Daten erfinden oder in der UI nur simulieren.

### 7.4 Informationsdichte

- Wichtiges zuerst.
- Detailinformationen bei Bedarf aufklappbar.
- Keine endlosen Absätze ohne Zwischenüberschriften.
- Technische Werte in übersichtlichen Feldern oder Tabellen.
- Lange Texte müssen vollständig lesbar und kopierbar bleiben.
- Keine wichtigen Informationen ausschließlich in Tooltips verstecken.

---

## 8. Aktionen und Werkzeugleiste

Die vielen kleinen Aktionsbuttons im bisherigen Fenster sollen sinnvoll gruppiert werden.

### 8.1 Hauptaktionen

Die wichtigsten Aktionen gut sichtbar und kontextabhängig anbieten, beispielsweise:
- Anfrage bearbeiten,
- Kalkulation öffnen/starten,
- Rückfrage erstellen,
- Wiedervorlage setzen,
- auf Rückmeldung warten,
- als erledigt markieren.

Die genaue Auswahl richtet sich nach dem aktuellen Status und den vorhandenen Berechtigungen.

### 8.2 Weitere Aktionen

Seltenere oder risikoreiche Aktionen in einem Menü „Weitere Aktionen“ bündeln, z. B.:
- zurückgeben,
- löschen,
- archivieren,
- erneut zuordnen,
- sonstige bestehende Sonderfunktionen.

Löschen und andere irreversible Aktionen müssen eindeutig gekennzeichnet und gegen versehentliche Ausführung geschützt sein.

### 8.3 Aktionsregeln

- Jede Aktion muss weiterhin die bestehende fachliche Service-/Command-Funktion aufrufen.
- Keine Geschäftslogik direkt in UI-Click-Handler verschieben.
- Deaktivierte Aktionen müssen einen nachvollziehbaren Grund anzeigen.
- Während laufender Aktionen Mehrfachausführung verhindern.
- Ladezustand und Ergebnis klar anzeigen.
- Fehler verständlich darstellen und Wiederholung ermöglichen, soweit sicher.
- Bei nicht rückgängig zu machenden Aktionen Bestätigung verlangen.
- Keine Erfolgsmeldung anzeigen, bevor die Aktion tatsächlich erfolgreich abgeschlossen wurde.

### 8.4 Primär- und Sekundäraktionen

Pro Ansicht nur eine klare Primäraktion optisch hervorheben. Weitere Aktionen neutral und zurückhaltend gestalten. Keine bunte Button-Sammlung.

---

## 9. Designsystem

Ein kleines, konsistentes Designsystem für die Anfrageverwaltung erstellen. Wenn im Gesamtprogramm bereits ein Designsystem existiert, dieses zuerst prüfen und wiederverwenden.

### 9.1 Gestaltungsprinzipien

- modern, professionell, sachlich,
- klare Typografie,
- ausreichend Weißraum,
- ruhige Flächen,
- dezente Rahmen und Trennlinien,
- konsistente Abstände,
- einheitliche Icons,
- zurückhaltende Statusfarben,
- klare Hover-, Fokus-, Aktiv- und Disabled-Zustände.

### 9.2 Farben

Statusfarben semantisch und einheitlich verwenden. Beispielhafte Zuordnung:
- Neu: dezenter Blau-/Akzentton,
- In Bearbeitung: neutraler/aktiver Akzent,
- Wartet: warmes Gelb/Orange,
- Rückfrage: eigener, klar unterscheidbarer Hinweis,
- Erledigt: dezentes Grün,
- Fehler/Problem: Rot nur bei tatsächlichem Fehler.

Die konkrete Palette muss zum restlichen Programm passen. Farben niemals als einziges Unterscheidungsmerkmal verwenden.

### 9.3 Typografie und Abstände

- wenige, klar definierte Schriftgrößen,
- gut lesbare Standardschrift,
- deutliche Hierarchie für Seitentitel, Abschnittstitel, Feldnamen und Werte,
- konsistente Innen- und Außenabstände,
- keine unnötig kleinen Beschriftungen,
- ausreichend große Klickflächen.

### 9.4 Icons

- einheitliche Icon-Familie,
- Icons nur verwenden, wenn ihre Bedeutung verständlich ist,
- wichtige Aktionen mit Text beschriften,
- keine uneinheitlichen Emoji- oder Symbolmischungen,
- Tooltips für reine Icon-Aktionen.

### 9.5 Hell-/Dunkelmodus

Zunächst den bestehenden Modus des Gesamtprogramms berücksichtigen. Falls bereits ein Theme-System existiert, Anfrageverwaltung vollständig daran anbinden. Einen zusätzlichen Modus nicht isoliert nur für diese Seite einführen.

---

## 10. Interaktion, Zustände und Fehlertoleranz

Für jeden Bereich müssen folgende Zustände sauber gestaltet sein:
- Laden,
- leerer Zustand,
- keine Suchtreffer,
- Fehler beim Laden,
- Netzwerk-/Serververbindung unterbrochen,
- Datensatz zwischenzeitlich geändert,
- Aktion läuft,
- Aktion erfolgreich,
- Aktion fehlgeschlagen,
- Berechtigung fehlt,
- Anhang nicht verfügbar.

### 10.1 Leere Zustände

Beispiele:
- „Keine Anfragen in diesem Bereich.“
- „Keine Ergebnisse für diese Suche.“
- „Für diese Anfrage sind keine Anhänge vorhanden.“

Jeweils eine hilfreiche nächste Handlung anbieten, falls fachlich sinnvoll.

### 10.2 Fehlerzustände

- Fehler nicht verschlucken.
- Keine rohen Stacktraces in der normalen Benutzeroberfläche.
- Technische Details nur in geeigneten Diagnose-/Logkanälen.
- Keine Kundendaten oder E-Mail-Inhalte in Fehlerlogs schreiben.
- Bei Verbindungsfehlern klar anzeigen, ob Daten aktuell, zwischengespeichert oder nicht verfügbar sind.
- Keine Aktion als abgeschlossen darstellen, wenn die Bestätigung fehlt.

### 10.3 Ungespeicherte Änderungen

- Ungespeicherte Änderungen erkennbar machen.
- Beim Verlassen einer Bearbeitungssituation nicht stillschweigend verwerfen.
- Bei Konflikten mit zwischenzeitlich geänderten Daten einen sicheren Konfliktpfad anbieten.
- Bestehende Konflikt- und Synchronisationsmechanismen wiederverwenden.

---

## 11. Performance

Das Redesign darf die Anfrageverwaltung nicht langsamer machen.

Prüfen und sicherstellen:
- keine unnötigen Datenbankabfragen bei jedem UI-Refresh,
- keine vollständige Neuladung aller Anfragen bei jeder Auswahl,
- Detaildaten erst bei Bedarf laden, sofern die Architektur das erlaubt,
- Anhänge und große Vorschauen nicht unnötig vorladen,
- lange Listen performant darstellen,
- keine blockierenden Datei-/Netzwerkoperationen im UI-Hauptthread,
- keine doppelten Event-Handler nach wiederholtem Öffnen/Schließen,
- sauberes Freigeben von Ressourcen und Bindings,
- keine unnötigen Render-/Refresh-Schleifen.

Vorher-/Nachher-Messung mit einem reproduzierbaren Datensatz durchführen. Mindestens Ladezeit der Übersicht, Zeit bis zur sichtbaren Detailansicht und Reaktionszeit bei Filter-/Suchänderungen erfassen. Messwerte und Testumgebung dokumentieren.

---

## 12. Barrierearme und effiziente Bedienung

- vollständige Tastaturbedienbarkeit der Kernabläufe,
- sichtbarer Fokus,
- sinnvolle Tab-Reihenfolge,
- verständliche Beschriftungen,
- ausreichender Kontrast,
- Status nicht ausschließlich farblich vermitteln,
- sinnvolle Tooltips,
- Textauswahl und Kopieren relevanter Anfrageinformationen ermöglichen,
- häufige Arbeitsabläufe mit möglichst wenigen Klicks erreichbar machen.

Die UI soll nicht nur schön aussehen, sondern im Tagesgeschäft messbar effizienter sein.

---

## 13. Konkrete Arbeitspakete

### Paket 1 – Audit und Funktionsinventar
- aktuelle Implementierung lokalisieren,
- alle Funktionen und Aktionen erfassen,
- Abhängigkeiten und Risiken dokumentieren,
- UI-Probleme anhand des Screenshots und des aktuellen Codes bewerten.

**Ergebnis:** Audit-Bericht und vollständige Funktionsmatrix.

### Paket 2 – Designkonzept und Prototyp
- neues Grundlayout,
- Navigation/Statusdarstellung,
- Anfrage-/Arbeitsliste,
- Detailansicht,
- Aktionen,
- responsive Verhalten,
- Designsystem.

Mindestens drei Ansichten als realistische Mockups/Prototypen:
1. Anfrageübersicht,
2. ausgewählte Anfrage mit Übersicht,
3. ausgewählte Anfrage mit E-Mail-/Datei-/Technikbereich.

Die Mockups müssen sich am tatsächlichen Daten- und Funktionsbestand orientieren. Keine erfundenen Funktionen darstellen.

**Ergebnis:** Designkonzept mit Screenshots und Komponentenplan. Patrick gibt das Konzept frei, bevor Paket 3 beginnt.

### Paket 3 – UI-Grundstruktur
- Komponentenstruktur aufbauen,
- Layout und Navigation umsetzen,
- Designsystem integrieren,
- adaptive Fensterdarstellung,
- bestehende fachliche Logik unverändert anbinden.

### Paket 4 – Anfrage-/Arbeitsliste
- Liste neu gestalten,
- Suche und Filter integrieren,
- Status und Zähler darstellen,
- Sortierung und Auswahl erhalten,
- Tastaturbedienung umsetzen.

### Paket 5 – Detailansicht
- Anfragekopf,
- nächste Aufgabe,
- strukturierte Informationsbereiche,
- E-Mail-Verlauf,
- Dateien/Anhänge,
- technische Informationen,
- Aktivitäten/Historie.

Nur vorhandene Daten und Funktionen integrieren.

### Paket 6 – Aktionen und Rückmeldungen
- Hauptaktionen und weitere Aktionen gruppieren,
- Kontextabhängigkeit,
- Lade-/Erfolgs-/Fehlerzustände,
- Bestätigungen,
- Schutz vor Doppelausführung.

### Paket 7 – Qualität, Performance und Feinschliff
- Skalierung und Fenstergrößen,
- Tastaturbedienung,
- Performance,
- Regressionstests,
- visuelle Prüfung,
- Dokumentation.

Die Pakete dürfen in kleinere PRs zerlegt werden. Fachlich riskante Änderungen sind separat zu halten.

---

## 14. Test- und Abnahmekatalog

### 14.1 Funktionale Regression

Für jede bisher vorhandene Funktion einen Test bzw. reproduzierbaren Prüfschritt erstellen.

Mindestens prüfen:
- Anfrage öffnen und wechseln,
- Status-/Ordnerwechsel,
- Suche,
- Filter einzeln und kombiniert,
- Sortierung,
- Bearbeiterzuordnung,
- Rückfrage,
- Wiedervorlage,
- Warten auf Rückmeldung,
- Kalkulation öffnen/starten,
- Anhänge anzeigen/öffnen,
- E-Mail-Verlauf anzeigen,
- erledigt markieren,
- zurückgeben,
- löschen/archivieren, soweit vorhanden,
- Aktualisieren,
- Wiederherstellung der Auswahl,
- Berechtigungen und unzulässige Aktionen,
- Konfliktfall bei zwischenzeitlicher Änderung.

### 14.2 Visuelle Tests

Screenshots mindestens bei:
- 1920 × 1080,
- 1600 × 900,
- 1366 × 768,
- sinnvoller Mindestfenstergröße,
- 100 %, 125 % und 150 % Windows-Skalierung.

Prüfen:
- keine abgeschnittenen Inhalte,
- keine überlappenden Elemente,
- keine abgeschnittenen Buttons,
- keine unlesbaren Listen,
- keine unzugänglichen Aktionen,
- keine übermäßig leeren oder überladenen Flächen.

### 14.3 Performance-Tests

Mit kleinen, mittleren und großen Anfragemengen testen. Die Testdaten müssen reproduzierbar und möglichst anonymisiert sein. Keine echten Kundendaten in Screenshots oder Testlogs veröffentlichen.

### 14.4 Abnahmekriterien

Die Umsetzung ist erst abnahmefähig, wenn:
- alle Bestandsfunktionen erhalten sind,
- keine fachlichen Regressionen bekannt sind,
- alle Kernansichten bei den Zielauflösungen funktionieren,
- die Bedienung mit Maus und Tastatur möglich ist,
- Fehler- und Ladezustände verständlich sind,
- keine ungewollte externe Kommunikation hinzugekommen ist,
- Performance nicht schlechter ist und relevante Verbesserungen belegt sind,
- Tests erfolgreich durchgelaufen sind,
- Dokumentation und Screenshots vorhanden sind,
- Patrick die Umsetzung visuell und fachlich geprüft hat.

---

## 15. Versions- und GitHub-Vorgehen

- Aktuellen `main`-Stand und Versionsnummer vor Beginn dokumentieren.
- Eigenen Branch für das UI-Redesign verwenden.
- Keine Arbeit direkt auf `main`.
- Keine fremden Agenten-Branches verändern.
- Designkonzept als eigener erster PR bzw. klar abgegrenztes Arbeitsergebnis bereitstellen.
- Implementierung in nachvollziehbaren Paketen und PRs.
- PRs müssen enthalten:
  - Ziel und Umfang,
  - geänderte Komponenten/Dateien,
  - bewusst nicht geänderte Fachlogik,
  - Risikoanalyse,
  - Tests mit echten Ergebnissen,
  - Vorher-/Nachher-Screenshots,
  - bekannte Einschränkungen,
  - Rückfall-/Rollback-Hinweis.
- UI-Änderungen in der passenden Dokumentation und Bedienungsanleitung nachführen.
- Versionsnummer nach den Projektregeln aktualisieren, unmittelbar vor dem freigegebenen Merge.
- Keine Veröffentlichung oder Zusammenführung ohne Patricks ausdrückliche Freigabe.

---

## 16. Nicht-Ziele – ausdrücklich nicht Bestandteil dieses Auftrags

Ohne separaten Auftrag und Freigabe nicht durchführen:
- neue Anfrage-Workflows oder neue fachliche Status,
- Änderungen an E-Mail-Import oder Outlook-Verhalten,
- Änderungen an Anfrage-Deduplizierung,
- Änderungen an Datenbankmodell oder Synchronisationsprotokoll,
- Änderungen an Angebots-/Auftragsübergabe,
- Änderungen an Kalkulationslogik,
- Änderungen am STEP-Import oder Geometriekern,
- Änderungen an Serverarchitektur oder Server-EXE,
- Änderungen an Lizenzierung oder Updateverfahren,
- externe Webdienste, Cloud-Komponenten oder Telemetrie.

Wenn das Audit eine notwendige fachliche Änderung erkennt, diese separat beschreiben und Patrick zur Entscheidung vorlegen.

---

## 17. Erwartete Lieferung von Claude

Am Ende müssen vorliegen:

1. **Audit-Bericht** mit konkreten Fundstellen.
2. **Vollständiges Funktionsinventar** der bisherigen Anfrageverwaltung.
3. **Designkonzept** mit mindestens drei realistischen Ansichten.
4. **Komponenten- und Layoutplan** passend zur vorhandenen Technologie.
5. **Umsetzungsplan** mit Paketen, Risiken und Abhängigkeiten.
6. **Implementierung** nach Freigabe.
7. **Automatisierte und manuelle Testergebnisse**.
8. **Vorher-/Nachher-Screenshots** in mehreren Auflösungen.
9. **Performancevergleich**.
10. **Aktualisierte Dokumentation**.
11. **Draft-PR(s)** mit nachvollziehbarer Beschreibung.
12. **Offene Punkte und bekannte Einschränkungen**.


---

## Ergänzung A – Optionale Programmodule vollständig ausblenden

**Diese Anforderung ist verbindlich und gilt für das gesamte Programm, nicht nur für die Anfrageverwaltung.**

Wenn ein Programmmodul in den Optionen deaktiviert ist, darf dieses Modul für den Benutzer an keiner Stelle der Benutzeroberfläche sichtbar oder erreichbar sein.

Beispiele für optionale Module:
- Aufträge,
- Lager,
- sowie alle weiteren Module, die über die Programmeinstellungen aktiviert oder deaktiviert werden können.

### A.1 Verbindliches Verhalten

Ist ein Modul deaktiviert, müssen vollständig verschwinden:
- Einträge in der linken Seitenleiste bzw. Hauptnavigation,
- Untermenüs und Navigationsgruppen,
- Registerkarten und Reiter,
- Schaltflächen und Aktionsmenüs,
- Dashboard-Kacheln und Übersichten,
- Schnellzugriffe und Startseiten-Elemente,
- Kontextmenüeinträge,
- Such- und Filteroptionen, die ausschließlich zu diesem Modul gehören,
- Statuszähler und Hinweise,
- Verknüpfungen innerhalb anderer Ansichten,
- modulspezifische Dialoge und Fensteröffner.

Es reicht ausdrücklich **nicht**, einen Menüpunkt nur auszublenden, ihn ausgegraut darzustellen oder beim Anklicken eine Meldung wie „Modul deaktiviert“ anzuzeigen. Bei deaktiviertem Modul darf es im normalen Programmablauf keine sichtbare Spur geben.

### A.2 Eine zentrale Modulkonfiguration als einzige Quelle

- Die Aktivierung muss aus der bestehenden Option bzw. Konfiguration gelesen werden.
- Es darf keine zweite, abweichende UI-Konfiguration geben.
- Alle Navigations- und UI-Komponenten müssen denselben zentralen Modulstatus verwenden.
- Keine fest codierten Modulnamen oder Sonderprüfungen an beliebigen Stellen verteilen.
- Vorhandene Berechtigungsprüfungen bleiben zusätzlich bestehen. „Modul aktiviert“ bedeutet nicht automatisch „Benutzer darf alles“.
- Wenn ein Modul deaktiviert wird, müssen Navigation, Aktionen, Startseite, Suche und alle anderen Einstiegspunkte konsistent aktualisiert werden.
- Nach einem Neustart muss der konfigurierte Zustand korrekt wiederhergestellt werden.

### A.3 Abhängigkeiten und modulübergreifende Verknüpfungen

Vor der Umsetzung jedes optionalen Moduls seine Abhängigkeiten prüfen:
- Welche anderen Module verlinken darauf?
- Welche Dashboard-Elemente lesen Daten daraus?
- Welche Aktionen öffnen Fenster dieses Moduls?
- Welche Suchtreffer oder Filter beziehen sich darauf?
- Gibt es gemeinsame Funktionen, die trotz deaktiviertem Modul weiterhin benötigt werden?

Wenn ein deaktiviertes Modul in einem anderen aktiven Modul fachlich benötigte Daten bereitstellt, darf nicht ungeprüft die gemeinsame Funktion entfernt werden. Stattdessen die Abhängigkeit sauber trennen:
- gemeinsame technische Dienste bleiben verfügbar, sofern sie benötigt werden,
- die Bedienoberfläche und die fachlichen Einstiegspunkte des deaktivierten Moduls bleiben vollständig verborgen,
- aktive Module dürfen keine toten Links oder nicht erreichbaren Aktionen enthalten.

Keine Daten löschen, migrieren oder verändern, nur weil ein Modul deaktiviert wird. Die Einstellung steuert die Verfügbarkeit der Benutzeroberfläche/Funktion, nicht die Löschung vorhandener Daten.

### A.4 Direkte Aufrufe und Sicherheit

Das Ausblenden der Navigation allein ist nicht ausreichend:
- Direkte Aufrufe modulspezifischer Fenster und Aktionen müssen den Modulstatus prüfen.
- Deaktivierte Module dürfen nicht über Tastenkürzel, Deep Links, Kontextmenüs oder interne Navigationsaufrufe versehentlich geöffnet werden.
- Wo ein direkter Aufruf technisch unvermeidbar ist, muss er kontrolliert abgewiesen werden, ohne einen fehlerhaften oder halb geöffneten Fensterzustand zu hinterlassen.
- Bestehende Berechtigungs- und Sicherheitsprüfungen dürfen nicht durch UI-Prüfungen ersetzt werden.

### A.5 Testmatrix für jedes optionale Modul

Für jedes Modul mindestens diese Fälle testen:

| Konfiguration | Erwartetes Ergebnis |
|---|---|
| Modul aktiviert | Alle für den Benutzer berechtigten Navigationselemente und Funktionen sind sichtbar und nutzbar |
| Modul deaktiviert | Kein Menüpunkt, Untermenü, Reiter, Button, Dashboard-Element oder sonstiger Einstieg ist sichtbar |
| Modul deaktiviert, Programm neu gestartet | Modul bleibt vollständig ausgeblendet |
| Modul während laufender Sitzung deaktiviert | UI aktualisiert sich konsistent oder fordert einen kontrollierten Neustart an |
| Modul wieder aktiviert | Vorgesehene Elemente erscheinen wieder; vorhandene Daten bleiben erhalten |
| Direkter Aufruf bei deaktiviertem Modul | Kontrolliert blockiert; kein Absturz und kein halbfertiges Fenster |
| Benutzer ohne Berechtigung, Modul aktiviert | Bestehende Berechtigungsregeln greifen weiterhin |
| Andere Module bleiben aktiviert | Diese funktionieren unverändert und ohne tote Verknüpfungen |

Zusätzlich automatisierte Tests für die zentrale Modulkonfiguration und die Sichtbarkeit der Navigation erstellen. Wo UI-Tests technisch nicht möglich sind, reproduzierbare manuelle Prüfschritte dokumentieren.

### A.6 Abnahmekriterium

Patrick muss die Module einzeln deaktivieren können und anschließend das gesamte Programm durchgehen können, ohne an irgendeiner Stelle einen sichtbaren Hinweis, Menüpunkt, Button, Reiter, Schnellzugriff oder sonstigen Einstieg auf ein deaktiviertes Modul zu finden.

**Beispiel:** Sind „Aufträge“ und „Lager“ in den Optionen ausgeschaltet, dürfen „Aufträge“ und „Lager“ weder in der linken Seitenleiste noch auf der Startseite, in Menüs, Registerkarten, Aktionsleisten, Kontextmenüs oder anderen Programmabschnitten auftauchen.

Diese Anforderung ist bei der Neugestaltung der Anfrageverwaltung und bei der Prüfung der globalen Navigation ausdrücklich zu berücksichtigen.

---

## 18. Arbeitsanweisung an Claude

Beginne mit Phase 0. Prüfe den aktuellen Repository-Stand und die vollständige Anfrageverwaltung. Verwende den Screenshot als visuelle Ausgangsreferenz, aber nicht als vollständige Spezifikation der Funktionen.

**Wichtig: Nicht sofort mit dem Umbau beginnen.** Lege zuerst Audit, Funktionsinventar und ein konkretes Redesign-Konzept mit realistischen Ansichten vor. Warte auf Patricks Freigabe des Designs.

Nach Freigabe die Umsetzung schrittweise durchführen. Fachlogik, Datenbank, Server, E-Mail-Verarbeitung und Kalkulation bleiben unangetastet, solange keine separate Freigabe vorliegt.

Das Ergebnis soll sich wie eine moderne, professionelle Desktop-Anwendung anfühlen – nicht wie eine alte Verwaltungsmaske mit neuen Farben. Die Anfrageverwaltung muss schneller erfassbar, klarer strukturiert und im täglichen Betrieb einfacher bedienbar werden, ohne eine einzige bestehende Kernfunktion zu verlieren.
