# A-2026-004 Phase 0 – Audit und Funktionsinventar der Anfrageverwaltung

| | |
|---|---|
| Auftrag | A-2026-004 „Vollständiges UI-Redesign der Anfrageverwaltung“, Paket 1 (Audit) |
| Entwickler | Claude |
| Stand des Codes | Zweig `claude/project-thread-bbgttu-5` (PR #784, Commit `17a153a`, Version 0.9.625), d. h. `main` (0.9.618) plus die noch offene Kette #774–#784 (C-2026-001 Pakete 0–5). Zeilennummern beziehen sich auf diesen Stand. |
| Ausgeliefert (online) | 0.9.613 (Lauf 3043); 0.9.618 gebaut, nicht freigegeben |
| Datum | 03.12.2026 |
| Änderungen am Programm | **keine** (nur diese Doku) |

Begleitdokument: [A-2026-004_Designkonzept_Anfrageverwaltung.md](A-2026-004_Designkonzept_Anfrageverwaltung.md)
(Paket 2: Zielbild, Ansichten, Komponentenplan, Umsetzungspakete).

Warum der Stand nach #784: #784 bringt die zentrale Arbeitsliste (`anfrage_status.FILTER`), einheitliche
Sicherheitszeichen (✓ ? !) und die Rückstauanzeige; #781 die nächste Aktion/Wartezustand je Anfrage und die
Vertretung. Das Redesign baut auf genau diesen Funktionen auf. Der Thread zu C-2026-003 (Abschlussprüfung) arbeitet
ebenfalls auf diesem Stand; sein Zweig ist noch nicht auf GitHub, Überschneidungen werden vor Paket 3 abgeglichen
(Abschnitt 7).

---

## 1. Technik und Einstiegspunkte

| Thema | Befund | Fundstelle |
|---|---|---|
| UI-Technologie | PySide6 (Qt Widgets), klassische Widgets, keine QML, kein Web | `anfragen_seite.py:25-31` |
| Einstieg | Hauptfenster legt die Seite als Reiter „Anfragen“ an, sichtbar nur bei Einstellung `anfragen_verwaltung` ≠ „nein“ | `fenster.py:3506-3510`, `anfragen_akten.aktiv` (`anfragen_akten.py:1855`) |
| Navigation zur Seite | Aktion `nav_anfragen` (Seitenleiste, Befehlssuche) | `aktionen.py:398, 445, 459` |
| Weitere Zugänge | Startseiten-Karte „Neue Anfragen“ (`anfragen_karte.py`, Filter aus den Kacheln über `filter_setzen`), Anzeige über der Taskleiste (`anfragen_anzeige.py:145`), Angebot per E-Mail (`angebot_ausgabe.py:266`), Abgleich (`austausch_seite.py:1657`), Anfrage ohne STEP (`anfrage_ohne_step_dialog.py:298`) | jeweils `getattr(f, "anfragen_seite")` |
| Hauptdatei | `AnfragenSeite` – **3.340 Zeilen**, eine Klasse mit Aufbau, Laden, Filtern, Anzeige (HTML), allen Aktionen, plus `AuswertungDialog` und `OutlookDialog` | `anfragen_seite.py:80-2877, 2878, 3042` |
| Teilkomponenten | `DokumentePanel` (Reiter „Dokumente & Mails“), `herkunft_html` (Kasten Herkunft und Kunde), `chronik_html`, Dialoge Zusammenführen/Kunde/Art | `anfragen_dokumente.py:33, 174, 186, 249, 342, 395` |
| Fachlogik (ohne Qt) | Akten, Status, Filter, Zählen, Ampel: `anfragen_akten.py`; Arbeitsliste/Sicherheit: `anfrage_status.py`; nächste Aktion/Warten/Vertretung: `anfrage_aufgabe.py`; Phase/Bearbeiter-Vorschlag: `anfrage_phase.py`; Reihenfolge „Wichtig zuerst“: `anfrage_reihenfolge.py`; Erkennung: `anfrage_erkennung.py`, `anfrage_art.py`; Nachfassen: `anfrage_nachfassen.py` | – |
| Designsystem | „Klar“ (UI/UX Next Level, Freigabe 26.11.2026): Werte in `design.py`, Stylesheet in `stil.py` (Themes Hell/Dunkel/Hoher Kontrast/Wie Windows, Dichte kompakt/normal/komfortabel), Bausteine `seitenkopf`, `karte`, `kennzahl`, `chip`, `hinweisband`, `knopf`, `wertzeilen`, `knopfzeile` | `design.py:34-58`, `stil.py:221-222`, `bausteine.py:27-219` |
| Nutzung des Designsystems auf dieser Seite | **kaum**: nur der Seitentitel „Anfragen (n)“ mit Untertitel kommt zentral vom Hauptfenster (`seitenkoepfe.py:14`); innerhalb der Seite keine Karten, keine Chips; eigene Farben im Code (`FARBE`, `PRIO_FARBE`, `AMPEL_FARBE`, `SCHNELL_STIL` mit festem `#2F6FB3`), Detail als HTML mit festen `color:`-Angaben (`#666`, `#A66A00`, `#B42318` …) | `anfragen_seite.py:59-66, 3304`, `_zeigen` 1274-1432 |

## 2. Bestandsaufnahme je UI-Bereich

Risiko = Risiko einer Neugestaltung dieses Bereichs (fachlich/technisch), nicht des heutigen Zustands.

| UI-Bereich | Implementierung | Vorhandene Funktionen | Fachliche Abhängigkeiten | Bekannte Probleme | Vorgeschlagene Neugestaltung | Risiko |
|---|---|---|---|---|---|---|
| Ordnerleiste (Zeile 1) | `__init__` 92-108, `ORDNER` 62, `_zaehler_setzen` 824, `ordner_waehlen` 1247 | 6 Ordner mit Zähler: Neu, In Bearbeitung, Erledigt, Meine, Keine Anfrage, Gelöscht; Reitertitel „Anfragen (n)“; Tooltip „n heute fällig“ | `ak.zaehlen` 1517, `ak.filtern` 1530, `ak.ist_meine` 1510 (mit Vertretung) | 40 px hohe Knöpfe, gleichrangig mit Werkzeugknöpfen; Neu, Meine und Erledigt stehen doppelt (Ordner und Arbeitsliste) und liefern laut Code dieselbe Menge (`ak.ist_meine` 1510 kennt nur Neu/In Bearbeitung, `ast.passt` 77 schließt Gelöschte/Aussortierte aus wie `ak.filtern`) | Eine Ansichtsnavigation mit zwei Gruppen (Arbeitsliste / Ablage), Zähler als Chip | mittel (Zählerquellen bleiben `ak.zaehlen` bzw. `ast.zaehlen`) |
| Arbeitsliste (Zeile 3, seit #784) | `__init__` 160-175, `status_waehlen` 1228, `ast.FILTER` | 7 Statusfilter mit Zähler: Neu, Meine, Prüfbedürftig, Kalkulation, Warten, Überfällig, Erledigt; zweiter Klick = zurück zum Ordner | `anfrage_status.passt` 77, `zaehlen` 100; `anfrage_aufgabe.naechste` 75 | Dritte Leiste mit kleinen Knöpfen; Zustand „Ordner oder Arbeitsliste“ nur am gedrückten Knopf erkennbar | In die Ansichtsnavigation (Gruppe „Arbeitsliste“), oben, Standardansicht | niedrig |
| Werkzeuge im Kopf | `__init__` 151-163 | Auswertung (Dialog), Aktualisieren (mit Eingang), Outlook … (Einstellungsdialog) | `neu_laden(eingang=True)`, `OutlookDialog` 3042, `AuswertungDialog` 2878 | Hängen rechts an der Ordnerleiste, gleiche Optik wie Ordner | Seitenkopf: Aktualisieren sichtbar, Rest im Menü „⋯“ (inkl. Abwesenheit) | niedrig |
| Suche | `__init__` 110-115, `ak.filtern` | Volltext in Nr., Absender, Betreff, Kurztext, Kunde, Dateinamen, Angebotsnummern; alle Worte; ohne Groß-/Kleinschreibung | `Akte.suchtext()` | Sofortiges Neuaufbauen bei jedem Tastendruck (`textChanged` → `liste_fuellen`) | Suche im Seitenkopf, Strg+F, 150 ms Verzögerung (nur UI) | niedrig |
| Auswahlfilter (Zeile 2) | `__init__` 116-150, `sichtbare` 867 | Bearbeiter, Priorität, Daten (mit/ohne STEP, Kunde prüfen), Mail-Art (inkl. unklar/keine Anfrage), Kunde, Zeitraum (nur Erledigt/Keine Anfrage) | `ak.filtern`, `a.daten_art()`, `a.kunde_pruefen()`, `_art_passt` 3286 | 6 Klappfelder in einer Zeile, keine sichtbare Beschriftung, Zeitraum wirkt immer aktiv, gilt aber nur in zwei Ordnern | Häufige (Bearbeiter, Kunde, Priorität) sichtbar, Rest unter „Weitere Filter“; aktive Filter als Chips | niedrig |
| Schnellfilter (Zeile 4) | `__init__` 176-202, `SCHNELL` 3306, `schnell_passt` 1054 | 11 kombinierbare Filter (UND): Nicht zugeordnet, Kunde prüfen, Dringend, Angaben fehlen, Unklar, Neue Anhänge, Doppelt, Überfällig, Nachfassen, Wartet, Eskaliert; „✕ Filter zurücksetzen“; „Wichtig zuerst“ | `ampeln`, `erkennung()` (liest Mailtexte!), `aufgabe()` | 11 Knöpfe in einer Reihe, bricht bei 1366 px nicht um, „Wartet“/„Überfällig“ doppelt zur Arbeitsliste (anders definiert: Schnellfilter „Überfällig“ = Ampel rot, Arbeitsliste = nächste Aktion Stufe ≥ 2) | Unter „Weitere Filter“ als Häkchenliste, aktive als Chips; „Wichtig zuerst“ in eine Sortierauswahl | mittel (Definitionen nicht vermischen) |
| Hinweise über der Liste | `hinweis` 203, `ol_status` 207, `filter_zeile` 212 | Lesefehler, Outlook-Status (letzter Abruf, wartende Mails, Rückstau seit #784, Link „erneut verarbeiten“), Filter aus Startseite mit „Filter aufheben“ | `ol_status_zeigen` 1740, `filter_setzen` 2704 | Drei lose Textzeilen ohne Stufe/Farbe | `hinweisband` (Stufe warnung/fehler/info) bzw. Filterchip | niedrig |
| Anfrageliste | `QTableWidget` 225-240, `liste_fuellen` 1117 | 8 Spalten (Nr., Kunde/Absender, Betreff, Eingang, Anhänge, Priorität, Bearbeiter, Status+Frist/Warten/Phase); fett = meine; Farbe Status/Ampel/Prio; Tooltips (nächste Aktion, Mail-Art, Vormessung, Kurztext); Auswahl bleibt nach Neuaufbau; Enter/Doppelklick = Hauptaktion; Dateien/Outlook-Mails auf Zeile ziehen | `ak.filtern` (Sortierung Prio + ältester Eingang, Erledigt neueste zuerst), `ar.sortieren` | Tabellenoptik, alle Infos gleich gewichtet; Status-Spalte mischt Status, Phase, Frist und Wartegrund; Spaltensortierung aus (`setSortingEnabled(False)`); kein Kontextmenü; keine Leerzustände; je Füllen 8 × n `QTableWidgetItem` neu | Zweizeilige Listeneinträge (Model/View + Delegate) mit Chips für Status, Frist, Priorität; Kontextmenü; Leerzustände | **hoch** (zentrale Komponente, 133 Testzugriffe auf `tabelle`) |
| Detail – Kopf | `kopf` QLabel (RichText) 245-248, `_zeigen` 1286-1341 | Betreff, Nr., Status, Priorität, Absender/intern/weitergeleitet, Eingang/übernommen/erledigt, Antwortfrist (Ampel), **nächste Aktion/Wartet** mit Links „Wartet …“/„Warten beenden“, Gelöscht/Keine Anfrage, ohne STEP, Rückfrage/Nachfassen mit Links, „geliefert“, Wichtig-Punkte | `aufg.naechste`, `ak.ampel`, `anf.stand`, `ar.punkte` | Bis zu 12 Zeilen Fließtext mit Punkten und Inline-Links; nächster Schritt optisch nicht abgesetzt | Kopfkarte (Kennung, Kunde, Chips) + eigenes Band „Nächster Schritt“ | mittel (87 Testzugriffe auf `kopf.text()`) |
| Detail – Übersicht | `inhalt` QTextBrowser 249-252, `_zeigen` 1342-1432, `_erkannt_html` 1987 | Aussortier-Vorschlag, Zusammengeführt in, Herkunft und Kunde (Stufe, Vorschläge, Korrektur-Links), „Gehört vielleicht zu“, Phase, Bearbeiter-Vorschlag, Nachträge, Mail-Art/Sachgebiet, lokale KI, technische Angaben, Erkannt/Fehlt (mit Rückfrage-Link), Wiederholteile, Vormessung, Versand/Versand bestätigen, Bearbeitungsstand, Angebote (Link), Anhänge mit Virenstatus/Rolle/Revision, Nachricht (erste Mail), Notizen, Verlauf | `herkunft_html` (`anfragen_dokumente.py:186`), `ae.*`, `an.analyse`, `sa.vorschlaege`, `vp` | Eine lange HTML-Seite (bis ~20 Abschnitte), Verlauf und Anhänge doppelt zu den anderen Reitern; ~30 Aktionen nur als Textlinks (`_link` 1500-1586) | Aufteilen in Reiter Übersicht / E-Mails / Dateien / Technik / Verlauf, Karten mit Wertzeilen, Links → Knöpfe bzw. Menüs | mittel |
| Detail – Dokumente & Mails | `DokumentePanel` (`anfragen_dokumente.py:33-165`) | Baum nach Kategorie (Dokument, Rolle, Von/Herkunft, Datum, Größe), Mehrfachauswahl, Ablagefläche (Explorer + Outlook), Hinzufügen …, Outlook-Auswahl, Zu anderer Anfrage …, Zusammenführen …, Zusammenführung rückgängig, Kategorie; Doppelklick = Vorschau | `seite.dokumente_*`, `sa`, `mz` | Funktional gut; Ablagefläche mit fester Farbe; Mails und Dateien gemischt | Bleibt als Reiter „Dateien“; Mails zusätzlich im Reiter „E-Mails“ lesbar | niedrig |
| Detail – Chronik | `chronik` QTextBrowser 255-256, `adok.chronik_html` 174 | Zeitstrahl der Akte | Verlauf der Akte | Dazu ein zweiter Verlauf in der Übersicht | Ein Reiter „Verlauf“ | niedrig |
| Aktionsleiste 1 | `__init__` 259-287 | Bearbeiter-Auswahl, Übernehmen (primär), Zuweisen, Bearbeiter ändern, Kalkulieren (primär), Aus letztem Angebot | `_knoepfe` 1456 (Sichtbarkeit je Status, Rechte, Virus-Sperre) | **Zwei Primärknöpfe** gleichzeitig (Übernehmen + Kalkulieren bei Neu) | Eine Primäraktion je Status | mittel |
| Aktionsleiste 2 | `__init__` 288-338 | Priorität, Notiz …, Bearbeitungsstand …, Rückfrage …, Wartet …, Keine Anfrage …, Zurückgeben, Als erledigt markieren, Wieder öffnen, Löschen …, Wiederherstellen, Abwesenheit … | `_knoepfe`, Methoden 1757-1841, 2528-2618 | 11 gleich aussehende Knöpfe, Löschen neben Erledigt, „Abwesenheit“ ist keine Aktion der Anfrage; bei 1366 px abgeschnitten (Vermutung, wird in Paket 7 gemessen) | Sichtbar 2–4 Aktionen je Status, Rest „Weitere Aktionen ▾“, Löschen abgesetzt; Abwesenheit in den Seitenkopf | mittel |
| Vorschau Anhänge | `vorschau` 1588, `anhang_vorschau` | Vorschau im Programm, ◀ ▶, extern öffnen mit Rückfrage, 3D-Vorschau mit Vormessung | Virenstatus, `GEFAEHRLICH` | – | unverändert, nur Einstieg aus Reiter Dateien | niedrig |
| Dialoge | `warten_dialog` 946, `abwesenheit_dialog` 993, `QInputDialog` für Notiz/Stand/Keine Anfrage/Löschen/Phase, `OutlookDialog`, `AuswertungDialog`, Kunden-/Zusammenführ-/Art-Dialoge | – | – | Optik uneinheitlich (QInputDialog vs. eigene) | In Paket 6 einheitliche Dialoge (Bausteine), Inhalte gleich | niedrig |
| Takt und Meldungen | `timer` 341 (30 s), `outlook_timer` (ol.TAKT_S), `_neue_melden` 759, `_erinnern` 790, `_kacheln_melden` 2723 | Neuaufbau nur bei Änderung, Windows-Meldung neuer Anfragen, tägliche Erinnerung, Startseiten-Kacheln | `_takt_stand` | – | unverändert | niedrig |

## 3. Funktionsinventar (vollständig)

Jede Zeile ist eine Funktion, die nach dem Redesign erreichbar bleiben muss. „Weg heute“ = wie man sie heute erreicht.
Spalte „Methode“ = die fachliche Funktion, die auch künftig aufgerufen wird (das Redesign ändert nur den Weg dorthin).

### 3.1 Navigation, Suche, Filter, Sortierung

| # | Funktion | Weg heute | Methode / Logik |
|---|---|---|---|
| N1 | Ordner Neu / In Bearbeitung / Erledigt / Meine / Keine Anfrage / Gelöscht mit Zähler | Zählerleiste | `ordner_waehlen`, `ak.zaehlen`, `ak.filtern` |
| N2 | Arbeitsliste Neu / Meine / Prüfbedürftig / Kalkulation / Warten / Überfällig / Erledigt mit Zähler | Leiste „Arbeitsliste:“ | `status_waehlen`, `ast.zaehlen`, `ast.passt` |
| N3 | Zähler im Reitertitel „Anfragen (n)“ | automatisch | `_zaehler_setzen` |
| N4 | Suche (alle Worte, ohne Groß-/Kleinschreibung) | Suchfeld | `ak.filtern(text=…)` |
| N5 | Filter Bearbeiter, Priorität, Daten (mit/ohne STEP, Kunde prüfen), Mail-Art, Kunde | Klappfelder | `sichtbare` |
| N6 | Zeitraum (90 Tage / 1 Jahr / alle) für Erledigt und Keine Anfrage | Klappfeld | `sichtbare` |
| N7 | 11 Schnellfilter, kombinierbar (UND) | Schnellfilter-Knöpfe | `schnell_passt` |
| N8 | Alle Filter zurücksetzen (Ordner/Zeitraum bleiben) | „✕ Filter zurücksetzen“ | `filter_zuruecksetzen` |
| N9 | Filter aus Startseiten-Kachel (überfällig, heute, meine) + „Filter aufheben“ | Startseite | `filter_setzen`, `passt_filter` |
| N10 | Sortierung Standard (Priorität, ältester Eingang; Erledigt neueste zuerst) | fest | `ak.filtern` |
| N11 | Sortierung „Wichtig zuerst“ mit Gründen im Kopf | Umschalter | `ar.sortieren`, `reihenfolge` |
| N12 | Aktualisieren (inkl. Eingangsordner der Startseiten-Karte) | Knopf | `neu_laden(eingang=True)` |
| N13 | Auswahl bleibt nach Neuaufbau/Takt erhalten | automatisch | `liste_fuellen` (alt = `_gewaehlt`) |
| N14 | Anfrage per Link/Programm wählen, Ordner wechselt passend | Links `anfrage:`, andere Seiten | `waehlen` |

### 3.2 Anzeige je Anfrage

| # | Funktion | Weg heute | Methode / Logik |
|---|---|---|---|
| A1 | Kopf: Betreff, Nr., Status, Priorität, Absender/intern/weitergeleitet, Eingang, übernommen, erledigt | Kopf | `_zeigen` |
| A2 | Antwortfrist mit Ampel (Arbeitstage, Feiertage je Bundesland) | Kopf, Liste | `_ampeln_setzen`, `ak.ampel` |
| A3 | Nächste Aktion bzw. Wartezustand mit Stufe (heute/überfällig/eskaliert) | Kopf, Tooltip Status | `aufgabe`, `aufg.naechste/text` |
| A4 | Rückfrage-Stand, Nachfassen fällig | Kopf | `nachfassen_stand` |
| A5 | „geliefert“ (fehlende Angaben inzwischen geliefert) | Kopf | `anf.geliefert` |
| A6 | Wichtig-Punkte mit Gründen | Kopf | `reihenfolge(voll=True)` |
| A7 | Herkunft und Kunde (Stufe, Vorschläge mit Punkten, Original-Absender, Ansprechpartner, Weiterleiter, Postfach, Zuständig, Kriterien) | Übersicht | `adok.herkunft_html` |
| A8 | Aussortier-Vorschlag (selber Absender schon n-mal) | Übersicht | `ak.aussortier_vorschlag` |
| A9 | „Gehört vielleicht zu“ (Zusammenführ-Vorschläge) | Übersicht | `sa.vorschlaege` |
| A10 | Phase (automatisch/von Hand) | Übersicht | `phase`, `ph.text` |
| A11 | Bearbeiter-Vorschlag mit Gründen | Übersicht | `vorschlag` |
| A12 | Geänderte Angaben aus Nachträgen (nie automatisch übernommen) | Übersicht | `erkennung()["nachtraege"]` |
| A13 | Mail-Art, Sachgebiet, Sicherheit, Gründe; Werbe-Hinweis | Übersicht | `erkennung()["einordnung"]` |
| A14 | Lokale KI-Vorschläge (nur bei Einstellung) | Übersicht | `ki_fragen` |
| A15 | Technische Angaben mit Fundstelle | Übersicht | `aa.technik` |
| A16 | Erkannt (Werte mit Sicherheit und Fundstelle) und Fehlt | Übersicht | `ae.erkannt`, `ae.fehlt` |
| A17 | Wiederholteile (gleiche STEP/Artikel, Preis, Angebot) | Übersicht | `ae.wiederholt` |
| A18 | Vormessung (Teile, Profile, Richtpreis) | Übersicht, Tooltip Betreff | `vormessen`, Stand `vormessung` |
| A19 | Angebotsversand (gesendet/vorbereitet, Versand bestätigen) | Übersicht | Stand `versendet`, `mail_offen` |
| A20 | Bearbeitungsstand, verknüpfte Angebote mit Summe/Stand | Übersicht | `_angebot_text` |
| A21 | Anhänge mit Größe, Rolle, Revision, neuer Stand, Virenstatus, Sperre | Übersicht | `anhaenge`, `vp` |
| A22 | Nachricht (Text der ersten Mail) | Übersicht | `_mailtext` |
| A23 | Interne Notizen | Übersicht | Stand `notizen` |
| A24 | Verlauf (alle Ereignisse) | Übersicht | `ak.verlauf_text` |
| A25 | Dokumente & Mails nach Kategorie | Reiter 2 | `DokumentePanel.fuellen` |
| A26 | Chronik | Reiter 3 | `adok.chronik_html` |
| A27 | Liste: Kennzeichen „ohne STEP“, „⚠ Kunde prüfen“, [Art?] vor dem Betreff, fett = meine | Liste | `liste_fuellen` |

### 3.3 Aktionen

Sichtbarkeit/Freigabe heute aus `_knoepfe` (`anfragen_seite.py:1456-1498`); Lesemodus (`db.nur_lesen`) sperrt alle
Änderungen; „eigen“ = Bearbeiter bin ich, Admin, oder aussortiert ohne Bearbeiter.

| # | Aktion | Sichtbar bei | Freigabe / Schutz | Weg heute | Methode |
|---|---|---|---|---|---|
| B1 | Übernehmen (für gewählten Bearbeiter) | Neu | nicht Lesemodus; `SchonUebernommen` → Hinweis | Knopf (primär), Enter/Doppelklick | `uebernehmen` |
| B2 | Zuweisen (Vorschlag an Kollegen) | Neu | nicht Lesemodus | Knopf, Link `vorschlag:` | `zuweisen` |
| B3 | Bearbeiter ändern | In Bearbeitung | eigen | Knopf | `bearbeiter_aendern` |
| B4 | Kalkulieren (Angebot aus Dateien, verknüpft, idempotent seit #779) | Neu, In Bearbeitung | gesperrt bei Virus (Tooltip nennt Grund) | Knopf (primär), Enter bei In Bearbeitung | `kalkulieren`, `angebot_uebergeben` |
| B5 | Aus letztem Angebot | Neu/In Bearbeitung mit Wiederholteilen | gesperrt bei Virus | Knopf, Link `letztes:` | `aus_letztem_angebot` |
| B6 | Priorität | immer | nicht Lesemodus | Klappfeld | `prioritaet` |
| B7 | Notiz … | immer | nicht Lesemodus | Knopf | `notiz` |
| B8 | Bearbeitungsstand … | immer | nicht Lesemodus | Knopf | `bearbeitungsstand` |
| B9 | Rückfrage … (Outlook-Antwort, nie automatisch gesendet) | Neu, In Bearbeitung | nicht Lesemodus | Knopf, Link `rueckfrage:` | `rueckfrage` |
| B10 | Erinnerung (Nachfassen) … | Rückfrage fällig | – | Link `nachfassen:` | `nachfassen` |
| B11 | Antwort erhalten | Rückfrage offen | – | Link `antwort:` | `antwort_erhalten` |
| B12 | Wartet … (Kunde/intern/Lieferant, Wiedervorlage in Arbeitstagen, Grund) | Neu, In Bearbeitung | nicht Lesemodus | Knopf, Link `warten:` | `warten_dialog`, `warten_setzen` |
| B13 | Warten beenden | Wartezustand | – | Link `weiter:` | `warten_setzen("")` |
| B14 | Keine Anfrage … (Grund, nie gelöscht) | Neu; Vorschlag/Werbung als Link | nicht Lesemodus | Knopf, Links `aussortieren:` | `aussortieren` |
| B15 | Zurückgeben (nach Neu) | In Bearbeitung | eigen | Knopf | `zurueckgeben` |
| B16 | Als erledigt markieren | In Bearbeitung | eigen; **keine Rückfrage** | Knopf | `erledigen` |
| B17 | Wieder öffnen | Erledigt | eigen | Knopf | `wieder_oeffnen` |
| B18 | Löschen … (Ordner „Gelöscht“, Grund freiwillig, Rückfrage mit Hinweis auf Angebote) | nicht gelöscht | Neu: jeder; sonst eigen oder ohne Bearbeiter | Knopf | `loeschen` |
| B19 | Wiederherstellen | Gelöscht | nicht Lesemodus | Knopf | `wiederherstellen` |
| B20 | Abwesenheit … (Mitarbeiter, Zeitraum, Vertretung; gilt an allen Plätzen) | immer | nicht Lesemodus | Knopf (in der Anfrage-Leiste) | `abwesenheit_dialog` |
| B21 | Phase ändern … | nicht erledigt | – | Link `phase:` | `phase_setzen` |
| B22 | Mail-Art/Sachgebiet ändern … | – | – | Link `art:` | `art_aendern` |
| B23 | Nachträge gesehen | neue Nachträge | – | Link `nachtrag-gesehen:` | `nachtrag_gesehen` |
| B24 | Lokale KI fragen | Einstellung an | – | Link `ki:` | `ki_fragen` |
| B25 | Kunde übernehmen (Vorschlag) / Kunde ändern … / Neuen Kunden anlegen … / Ansprechpartner … / Absender korrigieren … / Intern (ohne Kunde) / Angebot verknüpfen … / Zuordnung zurücksetzen / Kundenprofil | – | – | Links im Kasten Herkunft und Kunde | `kunde_zuordnen`, `kunde_neu_anlegen`, `ansprechpartner_setzen`, `absender_korrigieren`, `angebot_hand`, `zuordnung_aendern` |
| B26 | Zusammenführen … / Zusammenführung rückgängig / Zu anderer Anfrage … | – | Übersicht vorher, rückgängig machbar | Reiter Dokumente, Links `zusammen:` | `zusammenfuehren`, `trennen`, `dokumente_verschieben` |
| B27 | Dokumente hinzufügen … / Outlook-Auswahl / Ziehen auf Liste oder Ablagefläche / Kategorie | – | – | Reiter Dokumente, Liste | `dokumente_hinzufuegen`, `outlook_auswahl_hinzufuegen`, `kategorie_setzen`, `eventFilter` |
| B28 | Datei ansehen (Vorschau, vorher Virenprüfung, gesperrte/ausführbare nie), extern öffnen (Rückfrage), Ordner öffnen | – | Virenstatus | Links `datei:`, `ordner:`, Doppelklick | `_link`, `vorschau`, `_extern` |
| B29 | Virensperre aufheben … | Fund | Rückfrage | Link `freigeben:` | `sperre_aufheben` |
| B30 | Angebot öffnen / Versand bestätigen … | verknüpft | – | Links `angebot:`, `versand:` | `angebot_oeffnen` |
| B31 | Outlook: erneut verarbeiten | Rückstau/Fehler | – | Link im Outlook-Status | `erneut_verarbeiten` |
| B32 | Outlook-Einstellungen (Abruf an, Ordner, Phasen-Ordner, Kategorien → Mitarbeiter, Regeln, Virenprüfung) | – | – | „Outlook …“ | `OutlookDialog` |
| B33 | Auswertung (je Woche, Zeit bis Angebot, je Mitarbeiter, Trefferquote, Erkennung, Modell prüfen/freigeben/zurücknehmen) | – | – | „Auswertung“ | `AuswertungDialog` |

### 3.4 Hintergrundfunktionen (ohne Bedienelement, müssen unverändert bleiben)

Takt 30 s mit Neuaufbau nur bei Änderung (`neu_laden(takt=True)`), Outlook-Abruf im Hintergrund (`outlook_abrufen`,
ThreadPool), Gesendet-Abgleich (`_gesendet_uebernehmen`), Zuständige je Kunde (`_zustaendige`), sichere Vorschläge
automatisch (`ph.AUTO`, Vorgabe aus), Vormessung (`vormessen`), Virenprüfung (`viren_starten`), Windows-Meldung neuer
Anfragen (`_neue_melden`), tägliche Erinnerung (`_erinnern`), Kacheln der Startseite (`_kacheln_melden`),
Wiederherstellung abgebrochener Zusammenführungen (`sa.wiederherstellen`).

## 4. Abhängigkeitsübersicht

```text
                 Startseite (anfragen_karte) ─┐   Taskleisten-Anzeige ─┐   Angebot (angebot_ausgabe) ─┐
                                              ▼                        ▼                              ▼
  aktionen.nav_anfragen ──► AnfragenSeite (anfragen_seite.py) ◄── fenster.py (Reiter, Lesemodus, meldung)
                              │  UI: Leisten, Tabelle, Kopf/HTML, Knöpfe      ← wird neu gestaltet
                              │  Steuerung: neu_laden, sichtbare, _knoepfe, _ausfuehren, Aktionen ← bleibt, wird angebunden
                              ▼
   Fachlogik (bleibt unverändert):
   anfragen_akten (Ablage Ordner/PG, Status, filtern, zaehlen, ampel, Verlauf, Rechte-Prüfungen)
   anfrage_status (Arbeitsliste, Sicherheitsstufen)  anfrage_aufgabe (nächste Aktion, Warten, Vertretung)
   anfrage_phase · anfrage_reihenfolge · anfrage_erkennung · anfrage_art · anfrage_lernen · anfrage_nachfassen
   anfragen_sammeln · mail_zuordnung · anhang_analyse · virenpruefung · outlook_anfragen · anfrage_vorab
                              ▼
   Angebot: fenster.angebot_oeffnen, angebot_uebergeben (idempotent #779), Kalkulation (unberührt)
```

Wichtig für das Redesign:

1. Alle Aktionen gehen über `AnfragenSeite._ausfuehren(tun, text)` bzw. die benannten Methoden; die Prüfungen
   (Übernahme-Konflikt `SchonUebernommen`, `AblageFehler`, Lesemodus, Virus) sitzen dort bzw. in `anfragen_akten`.
   Die neue UI ruft ausschließlich diese Methoden auf. Keine Logik wandert in Klick-Handler.
2. Andere Module greifen auf die Seite zu über `neu_laden`, `waehlen`, `filter_setzen`, `ordner_waehlen`,
   `kachel_zahlen`, `akten`, `ampeln` (Startseite, Taskleiste, Angebot). Diese Schnittstelle bleibt stabil.
3. Tests greifen direkt auf Widgets zu (gezählt in `tests/test_anfrag*.py`): `tabelle` 133×, `kopf` 87×,
   `inhalt` 32×, `zaehler` 30×, `schnell` 30×, `filter_daten` 16×, `dokumente` 16×, `reiter` 11×, dazu `k_*`,
   `status_knoepfe`, `suche`, `filter_*`. Das ist das größte technische Risiko (Abschnitt 6).

## 5. UI-Problemliste (Code + Referenz-Screenshot 0.9.624/0.9.625)

| # | Problem | Beleg | Gewicht |
|---|---|---|---|
| P1 | Vier Filter-/Navigationsleisten übereinander (Ordner, Auswahlfilter, Arbeitsliste, Schnellfilter) plus bis zu drei Hinweiszeilen, bevor die Liste beginnt: ~28 Bedienelemente | `__init__` 92-220 | hoch |
| P2 | Zwei Navigationskonzepte (Ordner und Arbeitsliste) gleichrangig, Neu/Meine/Erledigt doppelt (gleiche Menge, zwei Knöpfe) und gleiche Begriffe bei Schnellfiltern mit anderer Bedeutung (Wartet, Überfällig) | `ORDNER` 62, `ast.FILTER`, `SCHNELL` 3306 | hoch |
| P3 | Nächster Schritt nicht hervorgehoben: steht als eine von bis zu 12 Kopfzeilen | `_zeigen` 1302-1309 | hoch |
| P4 | Übersicht als eine lange HTML-Seite mit ~20 Abschnitten, Verlauf und Anhänge doppelt zu anderen Reitern | `_zeigen` 1342-1426 | hoch |
| P5 | ~30 Aktionen nur als Textlinks im Fließtext, nicht per Tastatur/Tab erreichbar, nicht als Aktion erkennbar | `_link` 1500-1586 | hoch |
| P6 | 17 Aktionsknöpfe in zwei Reihen, gleich gestaltet, zwei Primärknöpfe zugleich, Löschen direkt neben Erledigt, Abwesenheit (seitenweit) zwischen Anfrage-Aktionen | `__init__` 259-338, `_knoepfe` | hoch |
| P7 | Statusspalte mischt Status, Phase, Wartegrund, Frist; Farbe allein trägt die Ampel in der Liste | `liste_fuellen` 1157-1172, 1188 | mittel |
| P8 | Designsystem „Klar“ nicht angebunden: feste Farben im Code und im HTML; im Dunkelmodus nur teilweise umgefärbt (`_hex` nur an einigen Stellen) | `FARBE`, `SCHNELL_STIL`, `style='color:#666'` | mittel |
| P9 | Keine Leerzustände („Keine Anfragen in diesem Bereich“, „keine Treffer“), Detail zeigt nur „Keine Anfrage gewählt“ | `liste_fuellen` 1200-1204, `_zeigen` 1276 | mittel |
| P10 | Kein Kontextmenü, keine Tastenkürzel außer Enter; Spaltensortierung aus | `setSortingEnabled(False)` 1124 | mittel |
| P11 | „Als erledigt markieren“ ohne Rückfrage, Erfolgsmeldung nur in der Statuszeile | `erledigen` 1784 | mittel (fachliche Frage, siehe F4) |
| P12 | Suche baut bei jedem Tastendruck die ganze Liste neu (`textChanged`) | `__init__` 115 | niedrig |
| P13 | Feste Mindestbreiten (Suche 270 px, 40-px-Ordnerknöpfe) und lange Knopfreihen: bei 1366 × 768 und 150 % Skalierung vermutlich abgeschnitten (Vermutung, Messung in Paket 7; Vorher-Bilder im Konzept) | `__init__` 103, 114 | mittel |
| P14 | Monolith: 3.340 Zeilen in einer Datei, Aufbau und Aktionen vermischt | `anfragen_seite.py` | mittel (Wartbarkeit) |

## 6. Risiken

| # | Risiko | Gegenmaßnahme |
|---|---|---|
| R1 | Fachliche Regression durch Umbau der Aktionsleisten (falscher Status sichtbar, Rechte verloren) | Ein Aktionsregister mit denselben Regeln wie `_knoepfe` (Tabelle 3.3); Test, der für jeden Status × Rolle × Lesemodus Sichtbarkeit/Freigabe alt gegen neu vergleicht, bevor die alten Knöpfe entfallen |
| R2 | Tests greifen auf Widget-Namen und HTML-Text zu (`tabelle.item`, `kopf.text()`) | Paket 3 führt eine schmale Prüfschnittstelle ein (`zeilen()`, `kopf_text()`, `aktion("…")`), stellt die Tests in kleinen Schritten um; die Testaussagen bleiben gleich (Inhalte statt Widgets) |
| R3 | Zähler weichen nach dem Umbau ab (z. B. Zeitraum-Filter bei Erledigt, Vertretung bei Meine) | Zähler kommen weiter aus `ak.zaehlen` und `ast.zaehlen`; Test vergleicht Mengen und Zähler alt = neu für jede Ansicht |
| R4 | Model/View-Liste verliert Auswahl, Ziehen-auf-Zeile oder Takt-Optimierung | Auswahl über Anfrage-Nr. statt Zeile, `eventFilter`-Verhalten übernehmen, Takt unverändert |
| R5 | Parallelarbeit C-2026-003 (Abschlussprüfung) ändert dieselbe Datei | Paket 3 startet erst nach Merge von #774-#784 und C-2026-003 oder mit Abstimmung; Phase 0 ändert keinen Code |
| R6 | Dunkelmodus/Hoher Kontrast | Nur Objektnamen + Stylesheet (Bausteine), keine festen Farben; Bilder je Theme |
| R7 | Leistung: Delegate-Zeichnen bei 2.000+ Akten | Model/View ist schneller als heute (keine 8 × n Items); Messung mit `werkzeuge/anfragen_last.py --oberflaeche` vorher/nachher |
| R8 | `erkennung()` liest Mailtexte; mehr Chips in der Liste („Angaben fehlen“) würden das für alle Zeilen auslösen | Liste zeigt nur Daten ohne Mail-Lesen (wie heute); Erkennung bleibt im Detail bzw. nur bei aktivem Filter |

## 7. Offene Fragen an Patrick

Diese Punkte ändern Verhalten oder Begriffe und werden deshalb nicht still entschieden. Empfehlung jeweils angegeben.

| # | Frage | Empfehlung |
|---|---|---|
| F1 | Neu, Meine und Erledigt gibt es als Ordner und in der Arbeitsliste; laut Code dieselbe Menge. Darf jeder dieser drei nur noch einmal in der Navigation stehen? | Ja: Gruppe „Arbeitsliste“ (Neu, Meine, Prüfbedürftig, Kalkulation, Warten, Überfällig) und Gruppe „Ablage“ (In Bearbeitung, Erledigt, Keine Anfrage, Gelöscht). Kein Ordner entfällt, nur die Doppelung. Ein Test belegt vorher, dass die Mengen gleich sind |
| F2 | Schnellfilter „Wartet“ und „Überfällig“ heißen wie Arbeitslisten-Einträge, filtern aber anders (Ampel rot statt nächste Aktion überfällig). Umbenennen in „Antwortfrist überschritten“? | Ja, nur Beschriftung |
| F3 | Zusätzliche Sortierungen (Eingang neueste/älteste, Kunde A–Z, nächste Frist) – reine Anzeige, keine Fachlogik | Ja, als Auswahl „Sortierung“ |
| F4 | „Als erledigt markieren“ künftig mit kurzer Rückfrage (heute ohne)? | Nein-Rückfrage, stattdessen 10 s „Rückgängig“ im Hinweisband (ruft `wieder_oeffnen`) – würde ich in Paket 6 vorschlagen, nicht ohne Freigabe |
| F5 | Kleine Fensterbreite: Detail als eigene Ansicht mit „← Liste“ unter 1.280 px Fensterbreite | Ja |
| F6 | „Abwesenheit …“ aus der Aktionsleiste der Anfrage ins Menü „⋯“ im Seitenkopf | Ja |

## 8. Ergänzung A – optionale Module vollständig ausblenden (Bestand)

Ergänzung A des Auftrags (Patrick 03.12.2026) gilt für das ganze Programm. Phase 0 erfasst hier den Bestand; die
Umsetzung ist als eigenes Paket M im Designkonzept geplant (Abschnitt 9 dort).

### 8.1 Heutige Schalter: vier Quellen statt einer

| Quelle | Was sie schaltet | Fundstelle |
|---|---|---|
| Funktionen ein/aus (30 Schalter, Gruppe „Funktionen“) | z. B. Blech, Zukauf, Fracht, Schweißen, Materialanfrage, Angebot per E-Mail, Nachfassen, Auftragsbestätigung, Reklamation … mit Reiter, Einstellungsseiten, Datei-Menü | `funktionen.py:18-126`, Prüfung `funktionen.an` 141, `seite_an` 162, `datei_an` 167 |
| Lizenz-Module (7: Blech, Baugruppen, Auftrag, Vertrieb, Einkauf, Auslastung, KI) | nicht lizenziert = Funktion aus | `module.py:15-33`, über `funktionen.an` |
| Einzelschalter außerhalb von `funktionen` | `auftraege_aktiv` (Aufträge, Produktion, Auswertung), `versand_aktiv`, `fertigung_aktiv`, `lager_aktiv` (Vorgabe nein), `reste_aktiv`, `anfragen_verwaltung` | `fenster.py:5040, 5224, 5260, 5282`, `anfragen_akten.aktiv` 1855; Liste `funktionen.VORHANDEN` 130 |
| Rollen/Rechte (zusätzlich, bleiben) | Seite sehen je Bereich | `rollen.darf`, `fenster.rechte_anwenden` 5045 |

Die Reiter-Sichtbarkeit wird in `fenster.rechte_anwenden` (5054-5069) aus einer fest codierten Liste
zusammengesetzt, die für jeden Reiter eine andere Prüfung aufruft. Eine zentrale „Modul sichtbar?“-Stelle gibt es
nicht.

### 8.2 Belegte Lücken (Beispiele, keine vollständige Liste)

| # | Lücke | Beleg | Verstoß gegen |
|---|---|---|---|
| M-L1 | Befehlssuche/Werkzeugleiste: „Aufträge“, „Produktion“, „Auswertungen“, „Lager“ haben keine Funktionsbindung; `sichtbar()` zeigt sie immer, bei ausgeschaltetem Modul erscheinen sie nur mit Grund „Diese Seite ist ausgeschaltet …“ | `aktionen.py:400-405, 360`, `sichtbar` 467, `grund` 477-492 | A.1 (Meldung statt Verschwinden) |
| M-L2 | Aufträge/Lager/Versand/Fertigung hängen an Einzelschaltern statt an `funktionen` bzw. `module`; jede Stelle muss ihre eigene Prüfung kennen | `fenster.py:5224-5289` | A.2 (eine Quelle) |
| M-L3 | Anfrageverwaltung: „Phase ändern“ bietet „Auftrag erhalten“ und „Produktion“ an, ohne `auftraege_aktiv` zu prüfen | `anfrage_phase.VON_HAND` 29, `phase_setzen` | A.1/A.3 |
| M-L4 | Anfrageverwaltung prüft keinen Funktionsschalter (kein `funktionen.an` in `anfragen_seite.py`), z. B. Versand bestätigen (Angebot per E-Mail) – Vermutung, dass hier weitere Einstiege sichtbar bleiben; wird mit dem Prüftest M1 vollständig ermittelt | `grep funktionen anfragen_seite.py` = 0 Treffer | A.1 |

Wie viele Einstiege insgesamt betroffen sind, lässt sich nur mit einem Durchlauf je Schalter verlässlich sagen.
Dafür ist Paket M1 vorgesehen (automatischer Rundgang: jeden Schalter aus, alle Seitenleisten-, Menü-, Befehls-,
Startseiten- und Reitereinträge einsammeln, Treffer melden). Kein Programmcode wurde in Phase 0 geändert.

Nicht Teil des Redesigns (bewusst unverändert): Status, Phasen, Ordnerlogik, Zähllogik, Erkennung, Outlook-Abruf,
Dedupe/Zusammenführen, Angebotsübergabe, Datenbank/Ablage, Server, Rechte.
