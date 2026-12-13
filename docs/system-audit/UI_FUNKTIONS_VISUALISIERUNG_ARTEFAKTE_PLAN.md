# UI-Funktionsprüfung, Visualisierung und Artefaktfreiheit – Paket A (Stand, Inventar, Prüfplan)

Auftrag: Patrick, 13.12.2026, „Entwicklungsauftrag: UI-Funktionsprüfung, Visualisierung und Artefaktfreiheit“ (Pakete
A–H). Das offene Paket P10 des UI-Masterplans (`docs/entwicklung/UI_MASTERPLAN.md`) geht in diesem Auftrag auf.
In Paket A wurde **kein Programmcode geändert**. Neu sind nur dieses Dokument und Hilfsdateien außerhalb des Repositorys.

## 1. Stand und Umgebung

| Punkt | Wert |
|---|---|
| HEAD | `94f519a` (Merge PR #874), `main` am 13.12.2026 11:10 UTC frisch geholt |
| Programmversion | 0.9.719 (online bei den Anwendern: 0.9.705; das Sammel-Update 0.9.719 wartet auf Freigabe) |
| Branch | `claude/project-thread-800k8u` (neu auf `main` gesetzt) |
| `git status` | sauber (keine Änderungen vor Beginn) |
| Umgebung | Linux-Container, Python 3.13.18, PySide6 6.12.0, Qt offscreen (kein echter Bildschirm), PostgreSQL über `werkzeuge/mit_pg.py` als Benutzer `nobody` |
| Gelesen | `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, `docs/entwicklung/UI_MASTERPLAN.md` |

Grenze dieser Umgebung: Echte Windows-Skalierung (DPI), echte Monitore und Grafiktreiber gibt es hier nicht.
Ausgleich: logische Fensterflächen offscreen (1920 × 1080 bei 150 % = 1280 × 720 logisch) und der vorhandene
Windows-Lauf `fenster-windows.yml` (`tests/windows_fenster.py`). Zwei Tests brauchen `libxcb-cursor` und laufen im
Container nicht (`test_ansicht_gl`, `test_schnittkoerper`). Auf GitHub laufen sie.

## 2. Inventar (aus dem aktuellen HEAD ermittelt)

Quelle Fenster: `python werkzeuge/fenster_inventar.py --markdown …` (statisch, ohne Qt) und Register
`tests/ui_fensterregister.json`.

| Art | Anzahl | Stand im Register |
|---|---:|---|
| Fensterklassen (QDialog/QWidget-Fenster) | 198 | |
| Direkt erzeugte Fenster (QDialog/QMessageBox ad hoc) | 74 | |
| Knopf-/Kontextmenü-Stellen | 66 | |
| Standarddialoge (Datei wählen, Eingabe …) | 13 | nicht im Register (Qt) |
| **Registereinträge gesamt** | **338** | 41 „geprüft“, 297 „offen“ |
| Hauptmenü-Einträge (Menü ☰) | 130 | Layout-Rundgang löst alle aus |
| Unterreiter | 74 | UI-Masterplan-Rundgang |
| Zentrale Befehle (`aktionen.AKTIONEN`, Befehlssuche Strg+K) | 79 | |

Interaktive Elemente (statisch aus dem Quelltext, 207 Dateien; Gerüst der Funktionsmatrix):

| Element | Anzahl |
|---|---:|
| Knöpfe | 929 |
| Auswahllisten | 358 |
| Eingabefelder | 316 |
| Menüpunkte mit festem Text (Knopf- und Kontextmenüs) | 197 |
| Häkchen | 185 |
| Tabellen | 182 |
| Reiter/Unterreiter (`addTab`) | 153 |
| Zahlfelder, Auswahlknöpfe, Bäume, Regler, Statusknopf-Gruppen | 92 |
| **Summe** | **2.412** |

Lebenszyklus-relevante Stellen: 2.521 Signalverbindungen, 71 `QTimer`, 70 `singleShot`, 47 Thread-/Worker-Stellen,
26 Eventfilter, 48 `deleteLater()`.

## 3. Funktionsmatrix

Gerüst: `funktionsmatrix_geruest.csv` (Projektdateien, Ordner `ui-pruefung-1312`). Eine Zeile je interaktives Element mit
Datei, Klasse.Methode, Zeile, Art, Text, Handler und Status „offen“. In den Paketen B–G kommen die Felder des
Auftrags dazu (Aktion, Voraussetzung, Erfolg, Fehler/Abbruch, Rückkehr, Test). Die Matrix wird je Paket gefüllt und
im Abschlussbericht ausgewertet.

Ehrliche Einordnung: 2.412 Elemente lassen sich nicht alle mit Erfolg, Fehler und Abbruch von Hand durchspielen. Der
Plan teilt deshalb in drei Prüftiefen:

| Tiefe | Was | Wie | Umfang |
|---|---|---|---|
| T1 Erreichbarkeit | Element hat einen Handler oder eine dokumentierte Ausnahme; Auslösen wirft keine Ausnahme; Fenster öffnet und schließt ohne Reste | automatisch: Layout-Rundgang (130 Menübefehle), Dialog-Rundgang (Knöpfe und Knopfmenüs je Bereich), neuer Aktions-Abdeckungstest | alle |
| T2 Funktion | Aktion bewirkt das Erwartete (Daten, abhängige Anzeige), Abbrechen ändert nichts, zweimal auslösen ohne doppelten Effekt | automatische GUI-Tests mit synthetischen Daten | rund 80 Kernaktionen (Liste in Paketen B–E) |
| T3 Grenzfälle | keine/gelöschte Auswahl, fehlende Rechte/Modul aus, leere DB, viele Datensätze, Doppelklick, Wechsel während des Ladens, lange Texte/Unicode/Pfade | automatisch, wo möglich; sonst manuelle Prüfliste für Patricks PC | Kernaktionen und kritische Fenster |

## 4. Ausgangslage der vorhandenen Prüfwerkzeuge (heute ausgeführt)

| Befehl | Ergebnis | Laufzeit |
|---|---|---:|
| `tests/test_ui_fensterregister.py` | bestanden | 19 s |
| `tests/test_ui_obergrenzen.py` | bestanden | 2 s |
| `tests/test_layout_rundgang.py` (Hell 1280×680, Hell 1366×728, Dunkel 1366×728, Hell 1920×1000; je 130 Menübefehle) | bestanden | 209 s |
| `tests/test_fenster_stabilitaet.py` (S1–S5) | bestanden | 80 s |
| `tests/test_themes.py`, `test_dunkelmodus.py`, `test_hell_dunkel.py` | bestanden | 16 s |
| `tests/test_layout_platz.py` | bestanden | 22 s |
| `tests/test_fensterverwaltung.py`, `test_fenster_maximiert.py` | bestanden | 112 s |
| `tests/test_spaltenbreite.py` | bestanden | 10 s |

Nicht ausgeführt in Paket A: vollständige Testsuite (45 min, folgt in Paket H), `werkzeuge/oberflaeche_bilder.py
--dialoge` (Bilder folgen in B–E), `werkzeuge/dialog_rundgang.py` (letzter Lauf 12.12.: 42 Fensterarten, 0 Funde).

Erster Befund schon jetzt (noch nicht bewertet):

- **A-01 (P3, zu klären):** Der Layout-Rundgang schreibt 128-mal die Qt-Warnung `QWidget::mapTo(): parent must be in
  parent hierarchy`. Die Tests bestehen trotzdem. Ursache ist offen (Prüfcode oder Programm). Klärung in Paket B.

## 5. Lücken zwischen Auftrag und vorhandenen Werkzeugen

| Auftrag | Heute vorhanden | Lücke, wird ergänzt in |
|---|---|---|
| Größen 1280×720, 1366×768, 1920×1080, 2560×1440, minimale Größe | 1280×680, 1366×728, 1920×1000 (Fenster ohne Taskleiste) | 2560×1440 und Mindestgröße fehlen; RUNDGANG_MATRIX erweitern (B) |
| DPI 100–200 % | nur über logische Fläche, Windows-Lauf für Fensterflags | 125/150/175/200 % als logische Flächen in die Matrix (B, H) |
| maximiert/nicht maximiert, Größenänderung mit offenem Dialog | `test_fenster_maximiert`, S2 | Größenänderung bei offenem Popup fehlt (F) |
| Themes Hell, Dunkel, System, hoher Kontrast | Hell, Dunkel; Bilder mit `--kontrast` | „System“ und hoher Kontrast als Thema prüfen bzw. als nicht unterstützt dokumentieren (B) |
| Aktionsabdeckung jedes Elements | nein | neuer Test T1 (B) |
| Signal-Duplikate bei erneutem Aufbau | nein | neuer Test (G) |
| Overlay-/Popup-/Tooltip-Aufräumen | teilweise (S1 „ohne Reste“) | gezielter Test (F) |
| asynchrone Antwort nach Fenster-Schließen | nein | neuer Test (G) |
| Wiederholungen 10× / 25–50× mit Widget-, Timer-, Thread-, Speicherzählung | S3 (Elemente), S6 100× nur mit Umgebungsvariable | Serie mit Messprotokoll und Toleranzen (G) |
| Qt-Warnungen „QObject…“, „wrapped C/C++ object…“ | nicht geprüft | Warnungen in Rundgängen mitschreiben, neue müssen 0 sein (B, G) |
| Dateisystem frei von Testresten | nein | Prüfung vor/nach Testlauf (G) |
| Screenshot-Regression | Bilder werden erzeugt, nicht verglichen | Vergleich mit Toleranz für dynamische Bereiche (H) |
| Stabilitätstest deckt Menübefehle ab | 18 Befehle öffnen ein Fenster (S1/S2) | auf alle fensteröffnenden Befehle und Knöpfe ausdehnen (F) |

Alle Ergänzungen kommen in die vorhandenen Werkzeuge (`test_layout_rundgang`, `test_fenster_stabilitaet`,
`dialog_rundgang`, `fenster_inventar`). Neue Tests werden in `tests/alle.py` eingetragen. Es entsteht keine zweite
Testarchitektur.

## 6. Prüfplan je Paket

| Paket | Bereiche | Prüfungen | Änderungen am Programm |
|---|---|---|---|
| B | Hauptfenster, Navigation, Startseite, Menü ☰, Befehlssuche, Kopfleiste | T1 für alle 130 Menübefehle und 79 Befehle; Matrix-Erweiterung (Größen, DPI, Themen); A-01 klären | nur Fehlerbehebungen mit Befund und Regressionstest |
| C | Angebote, Positionen, Kalkulation, Zeiten, Schnittplan, Staffeln, Alternativen, Tabellen | T2 für Kernaktionen (Position anlegen/ändern/löschen, Optimieren, Rückgängig, Spalten, Filter, Detailbereich); Bitgleichheit der Kalkulation vor/nach | wie B |
| D | STEP-Import, STEP-Viewer, 3D-Editoren, DXF, Messen | Modellwechsel ohne alte Auswahl/Highlights, Werkzeugabbruch, 25–50× Öffnen/Schließen | wie B; Geometrie und Messwerte bleiben bitgleich |
| E | Anfragen/Outlook, Kunden, Material, Materialanfragen, Aufträge, Produktion, Versand, Fracht, PDF-Vorschau, Einstellungen, Benutzer/Rechte/Lizenz, Datenspeicher, Sicherung, Update-Center, Auslastung | T1/T2, rollen- und lizenzabhängige Sichtbarkeit (ausgeschaltete Module unsichtbar) | wie B |
| F | alle 338 Registerfenster, Kontextmenüs, Tooltips, Meldungen | Modalität, Eltern, Enter/Escape/X, keine Kaskaden, Popup-/Tooltip-Aufräumen, Größenänderung bei offenem Dialog | wie B |
| G | Artefakte, Ressourcen, Dateisystem | 10× je Fenster, 25–50× kritische; Zählung Widgets/Timer/Threads/Speicher, Signal-Duplikate, asynchrone Antworten, Testreste | wie B |
| H | Regression und Abschluss | Einzeltests, Register, Obergrenzen, Layout, Bilder, Theme/DPI, Artefakte, Fachregression, volle Suite, Lint, zweiter Programmstart | Bericht `UI_FUNKTIONS_VISUALISIERUNG_ARTEFAKTE_ABSCHLUSS.md`, Entwurfs-PR |

Freigaben: Tests und Prüfwerkzeuge sowie kleine Fehlerbehebungen mit klarer Ursache setze ich direkt um. Sichtbare
Umbauten oder riskante Eingriffe (z. B. Lebenszyklus eines zentralen Fensters, 3D-Viewport) lege ich vorher mit
Befund und Vorher-/Nachher-Bild zur Freigabe vor. Kein Merge und kein Release ohne Patricks ausdrückliche Freigabe.

## 7. Befundformat

ID (B-01 …), Priorität P0–P3 nach Auftrag, Bereich/Datei/Klasse/Methode, Reproduktion, erwartet/tatsächlich,
Bild/Log, Ursache (Vermutung gekennzeichnet), Korrektur, Regressionstest. Liste im Abschlussbericht.
