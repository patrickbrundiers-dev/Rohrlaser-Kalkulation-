# Funktionsinventar (M0, Schritt 2)

Stand `main` 0.9.825. Quelle: Module in `programm/`, Funktionsschalter `funktionen.py` (31 abschaltbare Funktionen,
12 Hauptbereiche), Fensterregister `tests/ui_fensterregister.json` (352 Fenster/Dialoge/Menüs), vorhandene Audits.
Jede Zeile sagt, wo die Funktion heute sitzt und was das Zielbild mit ihr macht.

Legende **Ziel**: *behalten* = fachlich und technisch tragfähig, nur in die Schichtordnung einsortieren;
*härten* = bleibt, braucht gezielte Nacharbeit; *umbauen* = Funktion bleibt, technische Grundlage wird ersetzt;
*neu* = fehlt heute. Nichts wird ohne Ersatz und Referenzvergleich entfernt (Grundregel 8).

## 1. Die vom Auftrag genannten Bereiche

| Bereich | Heute vorhanden | Haupt-Module | Tests (Auswahl) | Ziel |
|---|---|---|---|---|
| Rohrimport ohne STEP (Eingabe, Editor) | Rohr-Editor mit Endformen, Konturen, Gehrungen, Bohrungen, Gravur, Vorlagen; Rahmen-/Bauteilgenerator | `teile_editor*`, `editor_*`, `rahmen*`, `bauteil_generator`, `schneidweg`, `endkontur`, `durchdringung` | `test_referenz_konturen`, `test_schneidweg*` | behalten |
| STEP-Import | Mess-Prozess je Datei, Einheitenerkennung, Heilung ≤ 1 mm, Profil-/Normprofilerkennung, Enden, Konturen, Bohrbild/Gewinde, Baugruppen/Sätze, Schnellimport, Lese-Cache, Importbericht | `step_messung/*`, `step.py`, `step_dialog*`, `schnellimport*`, `step_importbericht` | `test_step_regression`, `test_step_referenz`, `test_katalog_wache` | behalten, Schnittstelle versionieren |
| weitere CAD-Formate | IGES, DXF (Rohr/Blech), TRUMPF LST, TubeX, BLM ArTube; Export STEP/STL/DXF | `dxf*`, `lst_*`, `step_lst`, `step_tubx`, `step_blm`, `bpf_xml`, `step_export`, `stl_export` | `test_dxf*`, `test_lst*` | behalten |
| 3D-Editor | 3D-Ansicht (OpenGL, Software-Rückfall), Drehen um Mauspunkt, Schnittbearbeitung, Kontur 2D/3D bearbeitbar, Abwicklung, Explosion, Kanten, Satz in 3D | `ansicht3d*`, `rohr3d`, `blech3d`, `step_viewer`, `satz3d*`, `abwicklung*`, `explosion*` | `test_ansicht*`, `test_satz3d` | härten (Speicher bei großen Baugruppen messen) |
| Konturauswahl | Konturen wählen/ändern im Editor und 3D, Bearbeitungsliste je Ende und Kontur | `kontur_*`, `bearbeitung`, `zeitbild` | `test_kontur*` | behalten |
| Normteilerkennung | Normteilkatalog (Schrauben, Muttern, Scheiben, Nieten …), Alias/Familie/Variante, Sicherheitsstufe, keine Messung sicherer Normteile | `normteil*`, `step_normersatz`, `step_arten`, `step_aufteilen` | `test_normteil*` | behalten |
| Rohrlaser-Berechnung | Schneidweg, Laserzeit (7 Zeitarten), Gas, Rüsten, Stangenoptimierung (exakt), Nesting/Lieferlängen, Kosten bis Preis, Staffeln | `rechnen`, `optimierung` (Cython), `nesting*`, `schneidfolge`, `dynamik`, `staffeln` | `test_referenz_kalkulation`, `test_regression_ergebnisse` | behalten (Kern, siehe `CALCULATION_INVENTORY.md`) |
| Materialverwaltung | Materialstamm, Materialgruppen, Profile, Werkstoffe, Preise mit Verlauf, Lieferlängen, Lieferanten, ERP-Preisimport, Online-Preise, Dubletten | `material*`, `stammdaten*`, `erp_preise*`, `onlinepreise*` | `test_material*` | behalten |
| Schweißbaugruppen | Baugruppen-Editor 2.0, Nähte, Zeiten, Unterbaugruppen, Varianten/Prozesskette, Knickrahmen/Steckverbindung | `bg_*`, `baugruppe*`, `steckverbindung`, `knickrahmen*` | `test_bg*` | behalten |
| Zukaufteile | direkt in der Position anlegen (ohne Extra-Speichern), zentraler Artikelstamm optional, Dreh-/Frästeil-Richtpreis | `zukauf*`, `drehfraes*` | `test_zukauf*` | behalten |
| PDF-Ausgabe | Angebot (Kunde/Intern/Technik), Angebotsakte, Kalkulations-PDF, Werkstattpapiere, Etiketten mit QR, Auftragsbestätigung, Rahmen-PDF | `pdf*`, `akte_*`, `rahmen_pdf`, `etiketten` | `test_pdf*`, `test_performance_1011` | behalten (Speicher: Akte-Versionen, DH-05) |
| Angebote | Angebotsliste, Kopf, Positionen, Alternativen (10A/10B), Staffeln als Einzelangebote, Abruf-/Rahmenangebote, Musterteile, Regeln, Rabatt, Festschreiben, Papierkorb, Änderungsverlauf, Vergleich, Mail-Versand | `angebot_*`, `alternativen`, `staffel*`, `abruf*`, `angebotsregeln`, `aenderungsverlauf` | viele | behalten, „Angebot unveränderlich nach Festschreiben“ nachweisen |
| Aufträge | Angebot → Auftrag ohne Neueingabe, AV, Produktionsunterlagen, Status, QS, Auslieferung, Rahmenaufträge | `auftrag*`, `rahmen*` | `test_auftraege`, `test_auftrag_mehrplatz` | behalten |
| Produktion | Fertigungsstatus, Rückmeldungen, Lager-Reservierung, Versand/Palettenschein, mannloser Betrieb, Materialvorbereitung | `produktion*`, `fertigung*`, `lager*`, `versand*`, `materialvorbereitung` | `test_produktion*` | behalten |
| Outlook | Anfragen aus klassischem Outlook (PowerShell/COM), Ordner Neu/In Bearbeitung/Erledigt, Kategorien = Bearbeiter, Materialanfragen, Angebot per Mail, Vorlagen | `outlook_anfragen`, `materialanfrage*`, `angebot_mail*`, `mail*` | nachgebildet | härten (Echttest am PC offen); Graph nur wenn Patrick M365-Admin bekommt |

## 2. Weitere vorhandene Bereiche (nicht im Auftrag genannt, müssen erhalten bleiben)

| Bereich | Haupt-Module | Ziel |
|---|---|---|
| Kunden/CRM (Adressen, Ansprechpartner, Historie, Kundenvorgaben, CSV) | `kunden*` | behalten |
| Anfrageverwaltung (Akten, Erkennung, Staffeln aus Anfrage, Vertriebskarte, Heute-Korb, Taskleisten-Feld) | `anfrage*`, `anfragen*`, `heute_korb` | behalten |
| Frachtkosten und Packplan (Zonen, PLZ, Diesel, Paletten, Gitterbox) | `fracht*`, `pack*` | behalten |
| Bleche/Kantteile, Blech-Richtpreis, Nesting Blech | `blech*` | behalten |
| Nachkalkulation, Kennwerte, LST-Lernen | `nachkalk*`, `lst_lernen`, `gelernt` | behalten |
| Maschinenverwaltung, Schneiddaten, Maschinenvergleich, Maschine je Position | `maschinen*`, `schneiddaten*` | behalten, Parameter versionieren (Regel 8) |
| Rohrlaser Auslastung (Modul + eigene EXE, ein Kern) | `programm/rl_auslastung` | behalten |
| Reklamationen, Wiedervorlage, Nachfassen, Auftragschance | `reklamation*`, `wiedervorlage*` | behalten |
| Austauschplattform (Dateien/Anfragen zwischen Mitarbeitern) | `austausch*` | umbauen auf zentralen Dateispeicher |
| Lokale KI (Zentrale, Assistent, Prognose) | `ki_*` | behalten (nur lokal) |
| Benutzer, Rollen, Einzelrechte, TOTP, Offline-Anmeldung | `zugang*`, `rollen_seite`, `passwort` | härten (Rechte serverseitig) |
| Serverbetrieb, Notbetrieb, Sicherung, Fernupdate, Zertifikate | `server_*`, `notbetrieb*`, `zertifikat*` | härten (laufender Plan S0–S10) |
| Lizenz, Update, Echtheit | `lizenz*`, `update*`, `echtheit` | behalten |
| Bedienungsanleitung/IT-Handbuch (aus Code erzeugt), Einfacher Modus, Befehlssuche | `anleitung/`, `einfach_seite`, `befehle` | behalten |

## 3. Lücken gegenüber dem Zielbild

| Nr. | Zielbild verlangt | Heute | Wo geplant |
|---|---|---|---|
| G-01 | Programmstart ohne Server, nahtlos lokal weiter | Notbetrieb nur nach Neustart | laufender Plan S2 (Notbetrieb ohne Neustart), M3 |
| G-02 | lokale Offline-Warteschlange mit Vorgangs-IDs | zustandsbasierte Rückübertragung je Angebot (Fingerabdrücke) | M3 auf Basis S2 |
| G-03 | Berechtigungen zentral erzwungen | teils nur im Programm (SYS-001/L05) | S0 Rechte Stufe A, M2 |
| G-04 | zentraler Dateispeicher ohne Mehrfachablage | Netzwerkfreigabe, Dateien bis 8-fach (DH-03/04) | M6 |
| G-05 | zentrale Protokollierung und Monitoring | Protokolle je Platz, Serverinfo, Warnung > 36 h | S5/S6, M7 |
| G-06 | Material-/Maschinenparameter versioniert, Angebote unveränderlich | Preisverlauf, Festschreiben (`preisbasis/freigabe`), Stammdaten-Stand; kein vollständiger Versionsstempel je Kalkulation | M4 |
| G-07 | 50 gleichzeitige Benutzer nachgewiesen | Lasttest 25 simuliert | M8 |
| G-08 | Codex prüft jeden Meilenstein | Copilot-Prüfabläufe vorhanden, Codex-Auftragsweg neu | dieser PR (Prüfauftrag) |
