# UI-Inventar „Entwurf 4 – Premium Kalkulation“

Stand 27.12.2026, main 0.9.840. Grundlage: Patricks Designkonzept vom 27.12.2026
(„Rohrlaser-Kalkulation_UI-Designkonzept.md“): hell mit dauerhaft dunkler Navigation, bestehendes Dunkelblau als
Primärfarbe, design.py wird weiterentwickelt (kein zweites Designsystem), Umsetzung in UI-M1 bis UI-M5, Freigabe je
großem Meilenstein durch Patrick. Dieses Dokument ist Abschnitt 10 des Konzepts: das Inventar vor der ersten Umsetzung.

Die Meilensteine heißen hier **UI-M1 … UI-M5**, damit sie nicht mit den Meilensteinen M0–M9 von Desktop Next
Generation verwechselt werden.

## 1. Bestand in Zahlen

| Was | Anzahl | Quelle |
|---|---|---|
| Hauptbereiche in der Navigation | 17 | `navigation.py` (GRUPPEN, SYMBOL) |
| Fensterklassen (QDialog, QMainWindow, …) | 207 | `werkzeuge/fenster_inventar.py` |
| Direkt erzeugte Fenster | 74 | ebenda |
| Menüs (Kontext-, Knopf-, Untermenüs) | 73 | ebenda |
| Aufrufe von Standarddialogen (Meldung, Datei, Eingabe) | 349 | ebenda |
| Programmdateien der Oberfläche und des Kerns | 802 | `programm/rohrlaser/` |
| Eigene Stylesheets außerhalb von design.py/stil.py | 153 (Obergrenze) | `tests/test_ui_obergrenzen.py` |
| Feste Farbwerte außerhalb von design.py/stil.py | 587 (Obergrenze) | ebenda |
| Bildaufnahme Hauptfenster und Reiter | 93 Bilder | `werkzeuge/ui_fotos.py` |

Jedes Fenster steht im Fensterregister (`tests/ui_fensterregister.json`); ein neues Fenster ohne Eintrag macht die
Tests rot. Damit wird bei der Modernisierung kein Fenster vergessen.

## 2. Designsystem: Konzept gegen heutigen Stand

| Element (Konzept Abschnitt 3) | Heute (design.py / stil.py) | Änderung in UI-M1 |
|---|---|---|
| Hauptnavigation dunkelblau, links, dauerhaft | `NAVIGATION #1B2735`, Seitenleiste breit/schmal | bleibt; aktiver Bereich deutlicher (Fläche + Marke), Gruppentitel ruhiger |
| Arbeitsfläche hellgrau | `ARBEITSFLAECHE #F2F4F7` | bleibt |
| Karten weiß, dezente Konturen, zurückhaltende Schatten | `KARTE`, Rahmen `#E3E7EC`, Ecke 8 px, **kein Schatten** | Schatten neu, nur für Karten und Kennzahlen (Qt-Effekt, zentral in bausteine.py), Rahmen bleibt |
| Primärfarbe bestehendes Dunkelblau | `AKZENT #1F4E78` | bleibt |
| Eingabefelder klar abgegrenzt, einheitliche Höhen | Rahmen `#C5CCD6`, Höhe je Fenster unterschiedlich | eine Feldhöhe und ein Innenabstand für alle Eingaben (Stylesheet) |
| Verkaufspreis dezent grün | heute blau (`BLAU_FLAECHE`, `preiswert` blau) | neue Werte `VK_FLAECHE`/`VK_TEXT` (grün) für Verkaufspreis in Kopf, Kennzahlen, Summen |
| Gewinn und Marge grün, wenn positiv | Chip „Marge“ teils grün | eine Regel in bausteine.py: positiv grün, negativ rot |
| Warnungen gelb/orange, Fehler rot | `GELB_*`, `ORANGE`, `ROT` | bleibt |
| Moderne Sans-Serif | Systemschrift (Windows: Segoe UI) | bleibt Segoe UI (keine Schriftdatei nötig, keine Lizenzfrage); Schriftstufen `UI_*` einheitlich anwenden |
| Zentrales Spacing-System | `ABSTAENDE (4, 8, 12, 16, 24)` | bleibt; Layouts ohne eigene Pixelwerte (Prüfung erweitern) |

Ergebnis: Das Konzept passt zum vorhandenen Designsystem „Klar“. Neu sind Schatten, Grün für Verkaufspreis/Marge,
einheitliche Feldhöhen und der globale Kopfbereich. Der Dunkelmodus bleibt wählbar und zieht jede Änderung mit.

## 3. Navigation: Konzept gegen Programm

Das Konzept nennt zwölf Einträge. Das Programm hat 17. Nichts wird entfernt (Konzept Abschnitt 11).

| Konzept | Programm heute | Vorschlag |
|---|---|---|
| Startseite | Start | bleibt (Dashboard, UI-M1) |
| Anfragen | Anfragen | bleibt |
| Angebote | Angebote | bleibt |
| Aufträge | Aufträge, Rahmenaufträge | bleiben beide |
| Produktion | Produktion, Fertigung, Versand, Lager | bleiben alle |
| 3D-Editor | kein Eintrag: Rohr-/Blech-Editor, Satz in 3D, Baugruppe öffnen sich aus dem Angebot | **offen**: kein eigener Eintrag (Editor braucht ein Angebot und eine Position). Alternative: Eintrag öffnet den Editor des zuletzt bearbeiteten Teils |
| Bauteile | kein Eintrag: Bauteilbibliothek als Fenster im Angebot | **offen**: neuer Bereich „Bauteile“ (Bibliothek als Seite) in UI-M3 |
| Material | Material | bleibt |
| Zukaufartikel | Zukaufartikel | bleibt |
| Stammdaten | in Einstellungen (Themen und Stammdaten) | **offen**: eigener Eintrag, der Einstellungen direkt bei den Stammdaten öffnet (kein Umbau der Daten) |
| Auswertungen | Auswertung | bleibt |
| Einstellungen | Einstellungen (unten) | bleibt |
| – | Kunden, Austausch, Materialanfragen, Frachtkosten | bleiben (im Konzept nicht genannt, werden nicht entfernt) |

Die drei offenen Punkte entscheidet Patrick vor UI-M1 (Navigation gehört zu UI-M1).

## 4. Hauptbereiche

| Bereich | Datei (Klasse) | Funktion heute | Neues Layout (Konzept) | Bausteine | Risiken | Tests | Meilenstein |
|---|---|---|---|---|---|---|---|
| Hauptfenster, Navigation, Kopf | `fenster.py` (Hauptfenster), `navigation.py`, `kopfleiste.py`, `hauptreiter.py` | Seitenleiste, Befehlssuche, Angebotszeile, Statuszeile | 4: Navigation links, globaler Kopf (Titel, Kontext, Suche, Aktionen), Statusbereich | Seitenleiste, Suchknopf, Statuszeile | Tastenkürzel, Reiter geöffneter Angebote, Fenstergröße < 1366 px | test_navigation, test_navigation_360, test_kopfleiste, test_angebotszeile, test_fenster_stabilitaet | UI-M1 |
| Startseite | `fenster.py` (StartSeite), `startseite_karten.py` | Kennzahlen, zuletzt bearbeitet, Heute zu tun, Schnellzugriffe, Stammdaten, Sicherung | 5.1: Kennzahlenkarten, Schnellaktionen, Angebotsliste, Aufgaben, Diagramme Angebotsvolumen und Auslastung, Systemstatus | kennzahl, karte, chip, Diagramm (neu) | Rechte: ohne „Angebote sehen“ keine Preise; Dashboard anpassen bleibt | test_klar_phase4, test_klar_phase5, test_ui_messbasis | UI-M1 |
| Angebotsliste | `angebot_fenster.py` (AngeboteSeite) | Liste, Statusreiter, Filter, Suche | 6: Suche, Filter, Status, Kunde, Datum, Beträge | seitenkopf, statusreiter, moderne_tabelle | Spaltenansicht je Arbeitsplatz (C-2026-011) | test_angebotsspalten_arbeitsplatz, test_ui_vorgangslisten, test_vorgangslisten_u5 | UI-M2 |
| Angebot | `angebot_fenster.py` (AngebotSeite), `angebot_kopfband.py`, `angebot_oben.py`, `positions_detail.py` | Kopfband, Kalkulation, Fracht, Positionen, Reiter Kalkulation/Zukaufteile/Schnittplan/Staffeln/Nachkalkulation/STEP-Protokoll | 5.2: Kopf mit Status und Aktionen, Kennzahlenleiste (Herstell-, Gemein-, Gesamtkosten, VK, Gewinn, Marge), Positionsliste mit 3D-Vorschau rechts, Detail der Position, Kostenaufteilung aufklappbar | kennzahlleiste, detailpanel, Vorschau3D, Preisbalken | 13 000 Zeilen, viele Signale; Ergebnisse müssen bitgleich bleiben | test_angebot_ui, test_angebot_kopf, test_angebotszeile, test_staffel_oberflaeche, test_referenz_kalkulation, test_kalkulationsbasis | UI-M2 |
| 3D-Editor | `teile_editor.py`, `satz3d.py`, `baugruppe_dialog.py`, `editor_*.py` | Rohr-/Blech-Editor, Satz in 3D, Baugruppen | 5.3: links Struktur, Mitte 3D, rechts Eigenschaften, oben Werkzeuge, unten Bauteilkosten | editor_eigenschaften, ansicht3d_leiste | OpenGL/Software-3D, Konturtreue (Grundregel), alle Editoren gleich (Regel 24.10.) | test_3d_editor, test_3d_editor_modern, test_editor*, test_konturen*, test_baugruppe_ansicht | UI-M3 |
| Anfragen | `anfragen_seite.py` | Eingang, Zuweisen, Status, Dokumente | 6: Eingang, Bearbeiter, Status, Zuordnung | Vorgangsliste, detailpanel | Outlook-Anbindung | test_anfragen* (25 Dateien) | UI-M4 |
| Aufträge, Rahmenaufträge | `auftraege_seite.py`, `rahmen_seite.py` | Auftragsliste, Historie, Abrufe | 5.4: Liste mit Priorität, Details, Arbeitsgänge, Fortschritt | Vorgangsliste, chip | Auftragsworkflow | test_auftrag*, test_rahmen, test_rahmenauftrag | UI-M4 |
| Produktion, Fertigung, Versand, Lager | `produktion_seite.py`, `fertigung_seite.py`, `versand_seite.py`, `lager_seite.py` | Arbeitsgänge, Freigabe, Palettenschein, Bestand | 5.4: Zeitachse/Gantt, Maschinenauslastung, Materialverfügbarkeit | Gantt (neu oder aus rl_auslastung) | Auslastung ist eigenes Programm (rl_auslastung) | test_produktion, test_produktionsdaten, test_versandstatus_0212, test_lager* | UI-M4 |
| Material | `material_seite.py`, `material_bereiche.py` | Übersicht, Werkstoffe, Abmessungen, Einkaufspreise, Lieferanten, ERP | 6: Werkstoffverwaltung und Preise | detailpanel, filterchips | Recht Einkaufspreise (0.9.841) | test_material*, test_ek_sichtbar | UI-M4 |
| Zukaufartikel | `zukauf_seite.py` | Artikel, Kategorien, Lieferanten | 6: integriert, ohne separate Speicherschritte | Formular-Bausteine | Speichern sofort statt Knopf: Datenverlust vermeiden | test_zukauf* | UI-M4 |
| Kunden | `kunden_seite.py` | Kundenstamm, Adressen, Angebote des Kunden | 6: Stammdaten | detailpanel | Abgleich, Kundenschutz | test_kunden* | UI-M4 |
| Auswertung | `auftrag_auswertung_seite.py`, `absage_dialog.py` | Durchlaufzeit, Termintreue, Kosten | 6: Umsatz, Kosten, Marge, Auslastung | Diagramme | Rechte (Preise) | test_nachkalk_auswertung | UI-M5 |
| Einstellungen | `fenster.py` (EinstellungenBereich), `einstellungen*.py` | Navigation links, Seiten mit Karten | 6: gruppierte Optionen | einstnav, karte | Admin-Schutz, Rechte je Seite | test_einstellungen*, test_angebot_einstellungen | UI-M5 |
| Austausch, Materialanfragen, Frachtkosten | `austausch_seite.py`, `materialanfragen_seite.py`, `fracht_seite.py` | Ordner, Lieferantenanfragen, Fracht | einheitliche Liste + Detail | Vorgangsliste | – | test_austausch*, test_materialanfrage*, test_fracht* | UI-M4 |

## 5. Umsetzung UI-M1 (Vorschlag)

1. **Designsystem**: neue Werte in design.py (Schatten, VK grün, Marge-Regel, Feldhöhe), Stylesheet in stil.py,
   Bausteine `karte`/`kennzahl` mit Schatten, Prüfung in test_design_werte/test_ui_designsystem erweitern.
2. **Hauptfenster**: globaler Kopfbereich je Seite (Titel, Kontext, Suche, Aktionen) aus `seitenkopf`, Statusbereich
   vereinheitlicht.
3. **Navigation**: aktiver Bereich deutlicher, offene Punkte aus Abschnitt 3 nach Patricks Entscheidung.
4. **Dashboard**: Kennzahlenkarten (offene Angebote, aktive Aufträge, Monatsumsatz, Marge, Auslastung),
   Schnellaktionen, Angebotsliste, Aufgaben, zwei Diagramme, Systemstatus. Nur vorhandene Daten, keine Beispielwerte.
5. **Abnahme**: Vorher-Nachher-Bilder aller Hauptbereiche (ui_fotos + ui_bildvergleich), Fensterregister grün,
   Kalkulationsergebnisse unverändert (test_referenz_kalkulation, test_kalkulationsbasis), Hell und Dunkel geprüft.

Jeder Schritt ist ein eigener PR über die Merge-Reihe. Nach UI-M1 Freigabe durch Patrick, dann UI-M2.

## 6. Leitplanken

- Rechenlogik, Daten und Funktionen bleiben unverändert; jede Änderung nur an der Darstellung.
- Keine Stylesheets je Fenster, wenn ein Baustein reicht (Obergrenzen dürfen nur sinken).
- Jede sichtbare Änderung mit Vorher-Nachher-Bildern.
- Fensterregister bleibt vollständig; neue Fenster werden eingetragen.

## Anhang: alle Fenster und Menüs nach Meilenstein

Erzeugt mit `python werkzeuge/ui_premium_inventar.py --markdown DATEI` (Zuordnung nach Datei; neue Fenster ohne
Regel landen in UI-M5).

| Meilenstein | Umfang | Fenster | direkt erzeugt | Menüs |
|---|---|---|---|---|
| UI-M1 | Designsystem, Hauptfenster, Navigation, Dashboard | 9 | 12 | 12 |
| UI-M2 | Angebotsliste, Angebotsfenster, Premium-Kalkulation | 47 | 14 | 12 |
| UI-M3 | 3D-Editor und Bauteilverwaltung | 60 | 11 | 30 |
| UI-M4 | Anfragen, Aufträge, Produktion, Stammdaten (Material, Zukauf, Kunden) | 55 | 27 | 16 |
| UI-M5 | Auswertungen, Einstellungen, Dialoge, Feinschliff | 36 | 10 | 3 |
| Summe | | 207 | 74 | 73 |

### UI-M1: Designsystem, Hauptfenster, Navigation, Dashboard (33)

| Art | Name | Datei |
|---|---|---|
| Fenster | AnmeldeDialog | rohrlaser/anmelde_fenster.py |
| Fenster | Befehlspalette | rohrlaser/befehlspalette.py |
| Fenster | ErsteSchritte | rohrlaser/erste_schritte.py |
| Fenster | Hauptfenster | rohrlaser/fenster.py |
| Fenster | HeuteDialog | rohrlaser/heute_dialog.py |
| Fenster | KonfiguratorDialog | rohrlaser/werkzeugleiste_dialog.py |
| Fenster | PasswortAendernDialog | rohrlaser/anmelde_fenster.py |
| Fenster | SperrDialog | rohrlaser/zugang_fenster.py |
| Fenster | StartseiteDialog | rohrlaser/werkzeugleiste_dialog.py |
| Menü | __init__ | rohrlaser/einblendung.py |
| Menü | __init__ | rohrlaser/fenster.py |
| Menü | __init__ | rohrlaser/kopfleiste.py |
| Menü | _knopf | rohrlaser/werkzeugleiste_qt.py |
| Menü | _kopf_bauen | rohrlaser/fenster.py |
| Menü | _profil_zeile | rohrlaser/fenster.py |
| Menü | _spiegel | rohrlaser/kopfleiste.py |
| Menü | aktionsmenue | rohrlaser/bausteine.py |
| Menü | aufbauen | rohrlaser/kopfleiste.py |
| Menü | kontext_menue | rohrlaser/werkzeugleiste_qt.py |
| Menü | neu_laden | rohrlaser/startseite_karten.py |
| Menü | tabellen_menue | rohrlaser/tastatur.py |
| direkt erzeugt | grundwerte_pruefen | rohrlaser/fenster.py |
| direkt erzeugt | kostentreiber_zeigen | rohrlaser/fenster.py |
| direkt erzeugt | kuerzel_zeigen | rohrlaser/fenster.py |
| direkt erzeugt | lizenzbedingungen_zeigen | rohrlaser/fenster.py |
| direkt erzeugt | merkmal_regeln | rohrlaser/fenster.py |
| direkt erzeugt | neuerungen_zeigen | rohrlaser/fenster.py |
| direkt erzeugt | referenzen_pruefen | rohrlaser/fenster.py |
| direkt erzeugt | regelkatalog_zeigen | rohrlaser/fenster.py |
| direkt erzeugt | richtwerte_aktualisieren | rohrlaser/fenster.py |
| direkt erzeugt | stammdaten_pruefen | rohrlaser/fenster.py |
| direkt erzeugt | support_paket | rohrlaser/fenster.py |
| direkt erzeugt | systempruefung_zeigen | rohrlaser/fenster.py |

### UI-M2: Angebotsliste, Angebotsfenster, Premium-Kalkulation (73)

| Art | Name | Datei |
|---|---|---|
| Fenster | AbmessungFenster | rohrlaser/abmessung_fenster.py |
| Fenster | AbrufDialog | rohrlaser/abruf_dialog.py |
| Fenster | AbsageDialog | rohrlaser/absage_dialog.py |
| Fenster | AehnlicheDialog | rohrlaser/aehnliche_dialog.py |
| Fenster | AkteDialog | rohrlaser/akte_dialog.py |
| Fenster | AlternativenFenster | rohrlaser/alternativen_dialog.py |
| Fenster | AngebotMailDialog | rohrlaser/angebot_mail_dialog.py |
| Fenster | AngebotsvergleichDialog | rohrlaser/angebotsvergleich_dialog.py |
| Fenster | AusgabeBereich | rohrlaser/angebot_ausgabebereich.py |
| Fenster | AuswertungDialog | rohrlaser/absage_dialog.py |
| Fenster | BearbeitenDialog | rohrlaser/alternativen_dialog.py |
| Fenster | BestellungDialog | rohrlaser/bestellung_dialog.py |
| Fenster | BlecheDialog | rohrlaser/blech_uebersicht.py |
| Fenster | CheckDialog | rohrlaser/angebot_check_dialog.py |
| Fenster | EkDialog | rohrlaser/zukauf_ek.py |
| Fenster | EkVerlaufDialog | rohrlaser/preisverlauf_dialog.py |
| Fenster | ErstellenDialog | rohrlaser/alternativen_dialog.py |
| Fenster | IstZeitenDialog | rohrlaser/nachkalk_seite.py |
| Fenster | LaengenDialog | rohrlaser/angebot_fenster.py |
| Fenster | LernsystemDialog | rohrlaser/lst_dashboard.py |
| Fenster | MeterpreisDialog | rohrlaser/meterpreis_dialog.py |
| Fenster | NachfassDialog | rohrlaser/nachfassen_dialog.py |
| Fenster | NestingDialog | rohrlaser/nesting_dialog.py |
| Fenster | PapierkorbDialog | rohrlaser/papierkorb_dialog.py |
| Fenster | PdfVorschau | rohrlaser/pdf_vorschau.py |
| Fenster | PreisAenderungDialog | rohrlaser/normteil_preise.py |
| Fenster | PreisFenster | rohrlaser/abmessung_fenster.py |
| Fenster | PreisSimulatorDialog | rohrlaser/preis_simulator_dialog.py |
| Fenster | PreisleiterDialog | rohrlaser/preisleiter_dialog.py |
| Fenster | PreisverlaufDialog | rohrlaser/preisverlauf_dialog.py |
| Fenster | ProfilFenster | rohrlaser/abmessung_fenster.py |
| Fenster | SatzDialog | rohrlaser/satz_dialog.py |
| Fenster | SchnellDialog | rohrlaser/zukauf_schnell.py |
| Fenster | SchnellpreisDialog | rohrlaser/schnellpreis_dialog.py |
| Fenster | SchnittschemaFenster | rohrlaser/staffel_seite.py |
| Fenster | SpaltenDialog | rohrlaser/angebotsvergleich_dialog.py |
| Fenster | StueckDialog | rohrlaser/mengen_dialog.py |
| Fenster | StufeDialog | rohrlaser/staffel_seite.py |
| Fenster | TypDialog | rohrlaser/neue_position.py |
| Fenster | UebernehmenDialog | rohrlaser/position_kopie_dialog.py |
| Fenster | VariantenDialog | rohrlaser/angebot_varianten_dialog.py |
| Fenster | VorgabeDialog | rohrlaser/stangen_vorgabe_dialog.py |
| Fenster | WasWaereWennFenster | rohrlaser/alternativen_dialog.py |
| Fenster | WerteUebernehmenDialog | rohrlaser/angebot_fenster.py |
| Fenster | WiedervorlageDialog | rohrlaser/nachfassen_dialog.py |
| Fenster | ZukaufDialog | rohrlaser/zukauf_dialog.py |
| Fenster | ZusatzMatrixDialog | rohrlaser/staffel_zusatz.py |
| Menü | __init__ | rohrlaser/alternativen_dialog.py |
| Menü | __init__ | rohrlaser/angebot_fenster.py |
| Menü | __init__ | rohrlaser/meterpreis_dialog.py |
| Menü | __init__ | rohrlaser/staffel_seite.py |
| Menü | _abw_seite | rohrlaser/nesting_dialog.py |
| Menü | _ausgaben_gruppieren | rohrlaser/angebot_fenster.py |
| Menü | _kalk_menue | rohrlaser/angebot_fenster.py |
| Menü | _spalten_menue | rohrlaser/abmessung_fenster.py |
| Menü | contextMenuEvent | rohrlaser/angebot_fenster.py |
| Menü | kontextmenue | rohrlaser/angebot_fenster.py |
| Menü | kontextmenue | rohrlaser/meterpreis_dialog.py |
| Menü | menue | rohrlaser/stangen_ui.py |
| direkt erzeugt | _antwort_erfassen | rohrlaser/vorschlaege_mixin.py |
| direkt erzeugt | _kunde_fuer_kopie | rohrlaser/angebot_fenster.py |
| direkt erzeugt | _lieferschein_dialog | rohrlaser/vorschlaege_mixin.py |
| direkt erzeugt | _messen | rohrlaser/angebot_fenster.py |
| direkt erzeugt | _nesting_arbeitsplatz | rohrlaser/angebot_fenster.py |
| direkt erzeugt | _optimierung_rechnen | rohrlaser/angebot_fenster.py |
| direkt erzeugt | fassung_vergleichen | rohrlaser/angebot_fenster.py |
| direkt erzeugt | fuer_markierte_setzen | rohrlaser/angebot_fenster.py |
| direkt erzeugt | mehrere | rohrlaser/zukauf_dialog.py |
| direkt erzeugt | mischung_zeigen | rohrlaser/angebot_fenster.py |
| direkt erzeugt | rechnen | rohrlaser/staffel_seite.py |
| direkt erzeugt | sinnvolle_stufen | rohrlaser/staffel_seite.py |
| direkt erzeugt | warum_teurer | rohrlaser/angebot_fenster.py |
| direkt erzeugt | wiederholpreis_erklaeren | rohrlaser/angebot_fenster.py |

### UI-M3: 3D-Editor und Bauteilverwaltung (101)

| Art | Name | Datei |
|---|---|---|
| Fenster | AbwicklungFenster | rohrlaser/editor_abwicklung.py |
| Fenster | AnbauDialog | rohrlaser/anbau_dialog.py |
| Fenster | ArbeitsgaengeDialog | rohrlaser/arbeitsgaenge_dialog.py |
| Fenster | ArbeitsgangDetail | rohrlaser/bg_ag_detail.py |
| Fenster | AuswahlMitBild | rohrlaser/konturvorlagen.py |
| Fenster | BaugruppeDialog | rohrlaser/baugruppe_dialog.py |
| Fenster | BauteilGeneratorDialog | rohrlaser/bauteil_generator_dialog.py |
| Fenster | BibliothekDialog | rohrlaser/bibliothek_dialog.py |
| Fenster | BlechAusklinkungDialog | rohrlaser/editor_ausschnitt.py |
| Fenster | BlechDialog | rohrlaser/blech_dialog.py |
| Fenster | BohrbildDialog | rohrlaser/bohrbild_dialog.py |
| Fenster | BohrbildSammelDialog | rohrlaser/bohrbild_dialog.py |
| Fenster | DrehfraesDialog | rohrlaser/drehfraes_dialog.py |
| Fenster | EndkonturDialog | rohrlaser/endkontur_dialog.py |
| Fenster | ExplosionsDialog | rohrlaser/explosion_dialog.py |
| Fenster | FraesenNachDialog | rohrlaser/fraesen_nach_dialog.py |
| Fenster | GegenrohrDialog | rohrlaser/gegenrohr_dialog.py |
| Fenster | ImportFenster | rohrlaser/sofort3d.py |
| Fenster | ImportanalyseDialog | rohrlaser/importanalyse_dialog.py |
| Fenster | ImportberichtFenster | rohrlaser/step_importbericht.py |
| Fenster | KennwerteDialog | rohrlaser/kennwerte_dialog.py |
| Fenster | KlassifizierungDialog | rohrlaser/klassifizierung_dialog.py |
| Fenster | KnickrahmenDialog | rohrlaser/knickrahmen_dialog.py |
| Fenster | KnickverbindungDialog | rohrlaser/knickrahmen_dialog.py |
| Fenster | KonstruktionDialog | rohrlaser/konstruktion_dialog.py |
| Fenster | MerkmaleDialog | rohrlaser/step_pruefung_dialog.py |
| Fenster | MessListe | rohrlaser/mess_liste.py |
| Fenster | ModusDialog | rohrlaser/schnellimport_dialog.py |
| Fenster | NachzeichnenDialog | rohrlaser/nachzeichnen_dialog.py |
| Fenster | NahtDialog | rohrlaser/naht_dialog.py |
| Fenster | NeuEinlesenVorschau | rohrlaser/schneidweg_dialog.py |
| Fenster | NormteilKatalogDialog | rohrlaser/normteil_katalog_dialog.py |
| Fenster | PackplanDialog | rohrlaser/packplan_editor.py |
| Fenster | Positionen3DDialog | rohrlaser/step_dialog.py |
| Fenster | ProfilNeuDialog | rohrlaser/profil_neu.py |
| Fenster | ProtokollDialog | rohrlaser/bg_zeit_dialoge.py |
| Fenster | RahmenDialog | rohrlaser/rahmen_dialog.py |
| Fenster | RohrzugDialog | rohrlaser/rohrzug_dialog.py |
| Fenster | Satz3dDialog | rohrlaser/satz3d.py |
| Fenster | SatzBildenDialog | rohrlaser/umwandeln_dialog.py |
| Fenster | SchneidwegDialog | rohrlaser/schneidweg_dialog.py |
| Fenster | SchnittDialog | rohrlaser/ansicht3d_leiste.py |
| Fenster | SchnittFenster | rohrlaser/editor_schnitt.py |
| Fenster | StepPruefDialog | rohrlaser/step_dialog.py |
| Fenster | StepViewer | rohrlaser/step_viewer_fenster.py |
| Fenster | StuecklisteDialog | rohrlaser/bg_stueckliste.py |
| Fenster | TeilMessung | rohrlaser/mess_teil_dialog.py |
| Fenster | TeilWahlDialog | rohrlaser/schneidweg_dialog.py |
| Fenster | TeilefamilieDialog | rohrlaser/teilefamilie_dialog.py |
| Fenster | UebersichtDialog | rohrlaser/schnellimport_dialog.py |
| Fenster | UebertragenDialog | rohrlaser/zusatz_global_seite.py |
| Fenster | VarianteDialog | rohrlaser/bg_varianten_seite.py |
| Fenster | VorschlaegeDialog | rohrlaser/baugruppe_dialog.py |
| Fenster | WandDialog | rohrlaser/wand_dialog.py |
| Fenster | ZukaufteileDialog | rohrlaser/step_dialog.py |
| Fenster | ZusatzDialog | rohrlaser/zusatz_3d.py |
| Fenster | ZusatzFenster | rohrlaser/zusatz_fenster.py |
| Fenster | ZusatzNeuDialog | rohrlaser/zusatz_neu_dialog.py |
| Fenster | ZusatzWahl | rohrlaser/zusatz_dialog.py |
| Fenster | _Mit3D | rohrlaser/step_dialog.py |
| Menü | __init__ | rohrlaser/ansicht3d_leiste.py |
| Menü | __init__ | rohrlaser/baugruppe_ansicht.py |
| Menü | __init__ | rohrlaser/schneidweg_dialog.py |
| Menü | __init__ | rohrlaser/step_dialog.py |
| Menü | __init__ | rohrlaser/zusatz_verwaltung.py |
| Menü | _band_bauen | rohrlaser/teile_editor.py |
| Menü | _bauen | rohrlaser/step_viewer_fenster.py |
| Menü | _baum_menue | rohrlaser/step_viewer_fenster.py |
| Menü | _detail_zeigen | rohrlaser/step_dialog.py |
| Menü | _ecken_menue | rohrlaser/teile_editor.py |
| Menü | _kontextmenue | rohrlaser/step_dialog.py |
| Menü | _kontextmenue | rohrlaser/zusatz_verwaltung.py |
| Menü | _kontur_menue | rohrlaser/step_viewer_fenster.py |
| Menü | _spalten_menue | rohrlaser/step_dialog.py |
| Menü | _vorlagen_knopf_bauen | rohrlaser/teile_editor.py |
| Menü | anbieten | rohrlaser/profil_neu.py |
| Menü | ansicht_knoepfe | rohrlaser/ansicht3d_leiste.py |
| Menü | auswahl_knopf | rohrlaser/ansicht3d_leiste.py |
| Menü | bauart_menue | rohrlaser/step_dialog.py |
| Menü | contextMenuEvent | rohrlaser/nesting_abwicklung_bild.py |
| Menü | ende_menue | rohrlaser/skizze_widget.py |
| Menü | gruppe_menue | rohrlaser/skizze_widget.py |
| Menü | kontext | rohrlaser/editor_griffe_blech.py |
| Menü | kontext | rohrlaser/konstruktion_werkzeug.py |
| Menü | kontext_menue | rohrlaser/baugruppe_dialog.py |
| Menü | menue | rohrlaser/blech_dialog.py |
| Menü | menue | rohrlaser/editor_konturwerkzeuge.py |
| Menü | menue_bauen | rohrlaser/editor_griffe.py |
| Menü | standard_menue | rohrlaser/ansicht3d.py |
| Menü | ursprung_knopf | rohrlaser/editor_ursprung.py |
| direkt erzeugt | _oeffnen | rohrlaser/zusatz_verwaltung.py |
| direkt erzeugt | _vorlage_speichern_fragen | rohrlaser/teile_editor.py |
| direkt erzeugt | anhaengen_dialog | rohrlaser/konstruktion_dialog.py |
| direkt erzeugt | bohrung_dialog | rohrlaser/konstruktion_dialog.py |
| direkt erzeugt | gross | rohrlaser/blech_dialog.py |
| direkt erzeugt | mit_anzeige | rohrlaser/step_export.py |
| direkt erzeugt | punkt_dialog | rohrlaser/konstruktion_dialog.py |
| direkt erzeugt | varianten_mengen | rohrlaser/bg_varianten_seite.py |
| direkt erzeugt | verschieben_dialog | rohrlaser/packplan_editor.py |
| direkt erzeugt | vorlagen_galerie | rohrlaser/konstruktion_dialog.py |
| direkt erzeugt | warten | rohrlaser/nachmessung.py |

### UI-M4: Anfragen, Aufträge, Produktion, Stammdaten (Material, Zukauf, Kunden) (98)

| Art | Name | Datei |
|---|---|---|
| Fenster | AdresseDialog | rohrlaser/kunden_seite.py |
| Fenster | AnfrageDialog | rohrlaser/materialanfrage_dialog.py |
| Fenster | AnfrageWahlDialog | rohrlaser/anfragen_dokumente.py |
| Fenster | ArtDialog | rohrlaser/anfragen_dokumente.py |
| Fenster | AuftragDialog | rohrlaser/auftrag.py |
| Fenster | AusgeschiedenDialog | rohrlaser/kollegen_dialog.py |
| Fenster | BuendelDialog | rl_auslastung/fenster.py |
| Fenster | CsvImportDialog | rohrlaser/zukauf_preise.py |
| Fenster | DateienDialog | rohrlaser/anfrage_ohne_step_dialog.py |
| Fenster | DublettenDialog | rohrlaser/material_dubletten_dialog.py |
| Fenster | EkAssistent | rohrlaser/ek_import_assistent.py |
| Fenster | ErfassenDialog | rohrlaser/onlinepreise_dialog.py |
| Fenster | ErpPreiseDialog | rohrlaser/erp_preise_dialog.py |
| Fenster | EtikettenDialog | rohrlaser/etiketten_dialog.py |
| Fenster | FertigDialog | rl_auslastung/fenster.py |
| Fenster | FertigungslosDialog | rohrlaser/fertigungslos_dialog.py |
| Fenster | FrachtDialog | rohrlaser/fracht_seite.py |
| Fenster | KapazitaetDialog | rl_auslastung/fenster.py |
| Fenster | KollegenDialog | rohrlaser/kollegen_dialog.py |
| Fenster | KopfDialog | rohrlaser/auftraege_seite.py |
| Fenster | KopieDialog | rohrlaser/zukauf_kopie.py |
| Fenster | KundeAusMailDialog | rohrlaser/anfrage_kunde_dialog.py |
| Fenster | KundenAssistent | rohrlaser/kunden_import_assistent.py |
| Fenster | KundenFormular | rohrlaser/kunden_seite.py |
| Fenster | KundenImportDialog | rohrlaser/kunden_csv_dialog.py |
| Fenster | KundenSuche | rohrlaser/kunden_seite.py |
| Fenster | KundenwertDialog | rohrlaser/kundenwert_dialog.py |
| Fenster | LagerplanDialog | rohrlaser/lager_seite.py |
| Fenster | LieferDialog | rohrlaser/auftrag_qs_seite.py |
| Fenster | LieferantDialog | rohrlaser/material_seite.py |
| Fenster | MaterialbedarfDialog | rl_auslastung/fenster.py |
| Fenster | MehrfachDialog | rohrlaser/material_seite.py |
| Fenster | MengeDialog | rohrlaser/produktion_seite.py |
| Fenster | OhneStepDialog | rohrlaser/anfrage_ohne_step_dialog.py |
| Fenster | OnlinePreiseDialog | rohrlaser/onlinepreise_dialog.py |
| Fenster | OptimierenDialog | rl_auslastung/fenster.py |
| Fenster | OutlookDialog | rohrlaser/anfragen_seite.py |
| Fenster | PalettenscheinDialog | rohrlaser/palettenschein_dialog.py |
| Fenster | PersonDialog | rohrlaser/kunden_seite.py |
| Fenster | PositionDialog | rohrlaser/auftraege_seite.py |
| Fenster | PruefDialog | rohrlaser/auftrag_qs_seite.py |
| Fenster | RahmenFenster | rohrlaser/rahmen_seite.py |
| Fenster | ReklamationDialog | rohrlaser/reklamation_dialog.py |
| Fenster | ReklamationenDialog | rohrlaser/reklamation_dialog.py |
| Fenster | ScanDialog | rohrlaser/etiketten_dialog.py |
| Fenster | StoppDialog | rl_auslastung/fenster.py |
| Fenster | TerminauskunftDialog | rl_auslastung/fenster.py |
| Fenster | TrefferDialog | rohrlaser/fertigung_seite.py |
| Fenster | UebernahmeDialog | rohrlaser/auftraege_seite.py |
| Fenster | VergleichDialog | rohrlaser/auftraege_seite.py |
| Fenster | VorschauDialog | rohrlaser/material_bereiche.py |
| Fenster | WasWaereWennDialog | rl_auslastung/fenster.py |
| Fenster | ZugangDialog | rohrlaser/lager_seite.py |
| Fenster | ZuordnungDialog | rohrlaser/onlinepreise_dialog.py |
| Fenster | ZusammenDialog | rohrlaser/anfragen_dokumente.py |
| Menü | __init__ | rl_auslastung/fenster.py |
| Menü | __init__ | rohrlaser/kunden_seite.py |
| Menü | __init__ | rohrlaser/material_seite.py |
| Menü | __init__ | rohrlaser/rahmen_seite.py |
| Menü | _kontextmenue | rohrlaser/zukauf_seite.py |
| Menü | _menue | rohrlaser/austausch_seite.py |
| Menü | _menue_bauen | rohrlaser/anfragen_anzeige.py |
| Menü | _nav_menue | rohrlaser/austausch_seite.py |
| Menü | _seite_auftraege | rl_auslastung/fenster.py |
| Menü | _seite_auslastung | rl_auslastung/fenster.py |
| Menü | _vergleich_seite | rohrlaser/onlinepreise_dialog.py |
| Menü | aufbauen | rohrlaser/anfragen_ansicht.py |
| Menü | aufbauen | rohrlaser/anfragen_leiste.py |
| Menü | kontextmenue | rohrlaser/material_seite.py |
| Menü | menue | rohrlaser/anfragen_liste.py |
| Menü | spalten_menue | rohrlaser/material_seite.py |
| direkt erzeugt | _angebote_folgen | rohrlaser/anfragen_seite.py |
| direkt erzeugt | _mengen_dialog | rohrlaser/rahmen_seite.py |
| direkt erzeugt | _oeffnen | rohrlaser/zukauf_seite.py |
| direkt erzeugt | _zuordnung_fragen | rohrlaser/material_bereiche.py |
| direkt erzeugt | abwesenheit_dialog | rohrlaser/anfragen_seite.py |
| direkt erzeugt | anpassen_dialog | rohrlaser/austausch_seite.py |
| direkt erzeugt | anzeigen | rohrlaser/fracht_seite.py |
| direkt erzeugt | ausnahme_bearbeiten | rl_auslastung/fenster.py |
| direkt erzeugt | auswirkung_zeigen | rohrlaser/material_bereiche.py |
| direkt erzeugt | benutzer_bearbeiten | rl_auslastung/fenster.py |
| direkt erzeugt | einspielen | rl_auslastung/aktualisierung_fenster.py |
| direkt erzeugt | hochladen | rohrlaser/austausch_seite.py |
| direkt erzeugt | lieferantenvergleich | rohrlaser/material_bereiche.py |
| direkt erzeugt | lieferdatum | rohrlaser/versand_seite.py |
| direkt erzeugt | maschine_bearbeiten | rl_auslastung/fenster.py |
| direkt erzeugt | materialbedarf | rohrlaser/fertigung_seite.py |
| direkt erzeugt | meldungen_dialog | rohrlaser/austausch_seite.py |
| direkt erzeugt | nach_beenden | rl_auslastung/aktualisierung_fenster.py |
| direkt erzeugt | parameter_dialog | rohrlaser/rahmen_seite.py |
| direkt erzeugt | person_bearbeiten | rl_auslastung/fenster.py |
| direkt erzeugt | schicht_bearbeiten | rl_auslastung/fenster.py |
| direkt erzeugt | stueck_melden | rl_auslastung/fenster.py |
| direkt erzeugt | varianten_zeigen | rl_auslastung/fenster.py |
| direkt erzeugt | verlauf | rl_auslastung/fenster.py |
| direkt erzeugt | vorlage_bearbeiten | rl_auslastung/fenster.py |
| direkt erzeugt | warten_dialog | rohrlaser/anfragen_seite.py |
| direkt erzeugt | wartung_bearbeiten | rl_auslastung/fenster.py |

### UI-M5: Auswertungen, Einstellungen, Dialoge, Feinschliff (49)

| Art | Name | Datei |
|---|---|---|
| Fenster | AnhangVorschau | rohrlaser/anhang_vorschau.py |
| Fenster | ArbeitsplatzAssistent | rohrlaser/ordner_assistent.py |
| Fenster | ArchivDialog | rohrlaser/archiv_dialog.py |
| Fenster | Assistent | rohrlaser/import_assistent.py |
| Fenster | AuslastungDialog | rohrlaser/auslastung_dialog.py |
| Fenster | BenutzerDialog | rohrlaser/rollen_seite.py |
| Fenster | CacheFenster | rohrlaser/cache_fenster.py |
| Fenster | DiagnoseFenster | rohrlaser/hauptadmin_menue.py |
| Fenster | DxfImportDialog | rohrlaser/dxf_import_dialog.py |
| Fenster | DxfZuordnungDialog | rohrlaser/dxf_rohr_dialog.py |
| Fenster | EckpunkteDialog | rohrlaser/eckpunkte_dialog.py |
| Fenster | Frage | rohrlaser/update_fenster.py |
| Fenster | KalibrierDialog | rohrlaser/kalibrierung_dialog.py |
| Fenster | KiAssistent | rohrlaser/ki_assistent.py |
| Fenster | KiZentrale | rohrlaser/ki_zentrale.py |
| Fenster | KonfliktDialog | rohrlaser/notbetrieb_fenster.py |
| Fenster | KonflikteDialog | rohrlaser/teilen_fenster.py |
| Fenster | KontoAbfrage | rohrlaser/server_assistent_fenster.py |
| Fenster | LaeufeDialog | rohrlaser/import_assistent.py |
| Fenster | LizenzDialog | rohrlaser/lizenz_dialog.py |
| Fenster | MaschinenVergleich | rohrlaser/maschinen_vergleich_dialog.py |
| Fenster | NotizDialog | rohrlaser/teilen_fenster.py |
| Fenster | OrdnerPruefenDialog | rohrlaser/ordner_pruefung_dialog.py |
| Fenster | PpeaseDialog | rohrlaser/ppease_dialog.py |
| Fenster | RueckkehrDialog | rohrlaser/notbetrieb_fenster.py |
| Fenster | SpeicherFenster | rohrlaser/speicher_fenster.py |
| Fenster | StandardDialog | rohrlaser/schneiddaten_standard.py |
| Fenster | StundensatzDialog | rohrlaser/stundensatz_dialog.py |
| Fenster | TabellenDialog | rohrlaser/tabelle_dialog.py |
| Fenster | UebergebenDialog | rohrlaser/teilen_fenster.py |
| Fenster | UpdateCenter | rohrlaser/update_center.py |
| Fenster | VerbindenDialog | rohrlaser/server_dialog.py |
| Fenster | VerlaufDialog | rohrlaser/aenderungsverlauf_dialog.py |
| Fenster | VerwaltungDialog | rohrlaser/server_verwaltung_fenster.py |
| Fenster | WiederherstellenDialog | rohrlaser/sicherung_dialog.py |
| Fenster | ZeitpunktDialog | rohrlaser/server_verwaltung_fenster.py |
| Menü | __init__ | rohrlaser/spaltenbreite.py |
| Menü | liste_kontextmenue | rohrlaser/einfach_seite.py |
| Menü | weitere_knopf | rohrlaser/dialog_rahmen.py |
| direkt erzeugt | _importieren | rohrlaser/ki_zentrale.py |
| direkt erzeugt | _rollen_waehlen | rohrlaser/ki_zentrale.py |
| direkt erzeugt | _v_pruefen | rohrlaser/ki_zentrale.py |
| direkt erzeugt | bereitstellen | rohrlaser/update_center.py |
| direkt erzeugt | einspielen | rohrlaser/update_fenster.py |
| direkt erzeugt | im_hintergrund | rohrlaser/server_dialog.py |
| direkt erzeugt | nach_beenden | rohrlaser/update_fenster.py |
| direkt erzeugt | protokoll_zeigen | rohrlaser/lizenz_dialog.py |
| direkt erzeugt | querschnitt_zeigen | rohrlaser/rp_dialog.py |
| direkt erzeugt | umziehen | rohrlaser/ordner_assistent.py |
