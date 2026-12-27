# Lückenregister (offene Punkte des ganzen Programms)

Ein Ort für alles, was im Programm noch fehlt, halb fertig ist oder auf Patrick wartet. Grundlage ist der Lückenplan vom
17.12.2026 (Stand `main` 0.9.758, freigegeben von Patrick am 17.12.2026: „Alle Empfehlungen“). Ältere Listen
([OPEN_ISSUES.md](OPEN_ISSUES.md), Befundregister in `docs/entwicklung/KI_BERICHTE/ANALYSEN/`) bleiben als Verlauf.

**Pflege:** Wer eine Lücke schließt oder findet, trägt das hier im selben PR ein (Spalte Stand, Datum, PR). Erledigte
Zeilen bleiben stehen, bis das nächste Sammel-Update online ist, dann wandern sie nach unten in „Erledigt“.

Prio: P1 zuerst (gefährdet Ergebnis oder Betrieb) · P2 bald (spürbar im Alltag) · P3 später (Komfort, Ausbau).

## Offen

| Nr. | Prio | Bereich | Lücke | Paket | Stand |
| --- | --- | --- | --- | --- | --- |
| L01 | P1 | Tests | Wöchentlicher Lauf `Pruefung/abdeckung` rot seit 14.12.2026 (Issue #911) | 1 | behoben im PR zu Paket 1, siehe unten; Wochenlauf 21.12. danach im Zeitlimit 120 min abgebrochen (ganze Suite unter coverage auf einem Rechner) -> abdeckung in drei Teilen + abdeckung_bericht, Fortschritt je Test (#1013, #1022); erledigt: Prüfung auf main 24.12.2026 komplett grün (Lauf 51597209984, Teile 25–33 min), Issues #911/#836 geschlossen |
| L02 | P2 | Tests | Abdeckungsmessung 17.12. (statt Namensbezug): AV 79 %, Produktion 74 %, Auswertung 97 % werden über die Oberfläche in `test_auftraege.py` bedient. Ohne Klickweg waren Qualität/Auslieferung (57 %), Versand (52 %) und Teile des Rahmenfensters (69 %). Offen bleiben Anfragen-Karte (68 %, Klickwege mit Outlook-Akten) und Import-Assistent | 2 | teilweise: `test_klickweg_auftragskette.py`, `test_klickweg_rahmen.py` (Paket 2, Fund: stornierte Lieferung ließ sich nicht neu erfassen, behoben in `auftrag_qs.lieferung_stornieren`) |
| L03 | P3 | Tests | Preisgegenprobe Staffel = Angebot ohne Blech-/Zukaufaufschlag | 1 | behoben im PR zu Paket 1 |
| L04 | P2 | Daten | Gelöschtes Angebot ohne Rückweg (nur ganze Datensicherung); Anfragen haben einen Papierkorb | 3 | behoben (0.9.800): Papierkorb 30 Tage (`angebot_papierkorb.py`, Fenster Vorgang → Papierkorb, Rückgängig in der Meldung, endgültig nur Admin, Schema 116), Prüfung `test_angebot_papierkorb.py` |
| L05 | P3 | Rechte | Serverbetrieb: Login „Bearbeiten“ kann am Programm vorbei fremde Angebote ändern und einzeln löschen (Rest C8-17); Recht „Einkaufspreise anzeigen“ nur im Programm | 6 | teilweise: Löschprotokoll am Server (`server_rechte.loeschprotokoll_einrichten`, 0.9.798); Umbau als Konzept in [KONZEPT_SCHREIBEN_UEBER_SERVERFUNKTIONEN.md](KONZEPT_SCHREIBEN_UEBER_SERVERFUNKTIONEN.md); Stufe A gemessen (92 Schreibstellen, 63 in `datenbank.py`, [SCHREIBSTELLEN_ANGEBOTE_2512.md](SCHREIBSTELLEN_ANGEBOTE_2512.md), 25.12.); Umbau nur mit eigener Freigabe (E4 24.12.: nur messen); **26.12. Desktop NG M2.1/M2.4**: Rechte-Trigger an angebote, positionen, staffeln, staffel_stufen (0.9.839/0.9.840) und Protokoll `ohne_programm` statt Umbau ([M2_PLAN.md](../project/M2_PLAN.md)); Einkaufspreise: am Server nicht machbar, **im Programm ausgeblendet ab 0.9.841** (Patrick 27.12.), Grenze psql/Excel dokumentiert |
| L06 | P2 | Anfragen | Vertriebskarte (P1) und „Heute zu erledigen“ (P2) aus dem Plan 02.12.2026 nicht gebaut | 4 | behoben (0.9.802): Karte „Vertrieb / Angebotsentscheidung“ (anfrage_vertrieb.py) und Fenster „Heute zu erledigen“ (heute_korb.py, heute_dialog.py), Test test_anfrage_vertrieb_heute. Nicht Teil davon: Board-Ansicht (P2 A), Abweichungen Bestellung/Angebot markieren, Wahrscheinlichkeit |
| L07 | P3 | Auslastung | Zwei Auslastungen (Programm eigene `auslastung*.py`, NexTube Auslastung `rl_auslastung`); Paket 5 aus A-2026-005 | 5 | erledigt (0.9.805, Auslastung 3.19.0): Design freigegeben 17.12., Teil 1 gebaut (blau/orange/rot, Konfliktband, Seitenfeld, Maschinenwoche); Teil 2 (0.9.807): Seite Fertigung → Auslastung zeigt verbunden die Rohrlaser Auslastung selbst (auslastung_modul, Lazy Load); Teil 3 (0.9.808): verbunden rechnet die Kalkulation mit dem Schichtplan der Auslastung (D-6 a), Stundensatz unverändert |
| L08 | P3 | Material | Ausbauplan Materialdatenbank Pakete B–D | 7 | erledigt (0.9.823, Update-Plan 24.12. Paket 5): 2.1 Stichtag im Heute-Korb, 3.2 Materialanfrage aus dem Lieferantenvergleich, 5.1 Dubletten zusammenführen (Vorschau, Rückgängig über Importhistorie); 1.4/1.5/5.3 gestrichen (niedriger Nutzen) |
| L09 | P3 | Abwicklung | P3.2 Verschneidungen in der Abwicklung, P2.1 gleiche Teile als Instanzen, P7 Referenzteile (Plan 20.11.2026) | 7 | P3.2 erledigt (0.9.823: Häkchen „Verschneidungen“ im Abwicklungs-Fenster, Sätze mit STEP-Einbaulage, nur Anzeige); P7 durch Rohrgeometrie Phase 3 erledigt; offen P2.1 -> Paket 1f (nur mit Messung) |
| L10 | P3 | Fertigung | N3 Fristen Schweißer/Prüfmittel (EN 1090) mit AV-Prüfliste, N5 Normteil-Lager und Materialbündelung | 7 | gestrichen (Patrick 24.12.2026, Update-Plan E1/E2: N3 gehört ins ERP/QM, N5 widerspricht „kein Restelager“); Lizenzdienst L2-3 zurückgestellt (E3), Server-Rechte nur messen (E4) |
| L12 | P2 | Tempo | Wartezeiten am PC laut Supportpaketen 16./17.12.: Start 80 s, Schneidweg-Fenster 12,2 s, Positionstabelle 13,9 s, Übernehmen 17,5 s, Staffeln 320 Teile 14 s, Prüfdialog 25,9 s | Plan 24.12., 1 | offen: wartet auf Supportpaket nach Update 0.9.819 |
| L13 | P3 | Oberfläche | UI 3.0 U11: 182 eigene Stylesheets, 702 feste Farben, 74 direkt erzeugte Fenster + 68 Menüstellen ohne automatischen Prüfweg | Plan 24.12., 2 | 0.9.821: Baustein `stil.flaeche` + Textrollen (Stylesheets 182 → 153), Zeichenfarben `design.Z_*` (Farben 702 → 587, gleiche Werte), Dialog-Rundgang erfasst direkt erzeugte Fenster/Menüs (`--tief`, Register +45 geprüft: 11 Fenster, 36 Menüs). Rest: 57 Fenster/35 Menüs nur tief in Dialogen oder in der Auslastung erreichbar; 3D-Statuszeile kürzt bei schmalem Schneidweg-Fenster Auswahl und Modellmaß (keine Überlappung mehr); Zellen im Prüfdialog (`step_pruef_zellen`) malen ihre Fläche selbst, bleiben bei setStyleSheet |
| L14 | P2 | Geometrie | U-Profil mit Steg und Flansch verschieden dick (P03) mit einer Wand gerechnet; Längsfasen (REF08); sich genau berührende Bohrungen; Varianten-Matrix ohne Ausklinkung/Schlitz am Ende; Kant-C-Biegeradien fehlen in der Skizze | Plan 24.12., 3 | weitgehend erledigt 0.9.822 (Paket 3: E5 getrennt gerechnet, Fasen/Kant-C nur im Bild, Matrix-Gruppe „rand“ mit 3 Anzeige-Fixes). Berührende Bohrungen seit 0.9.824 als zwei Bohrungen (Patrick 25.12. „Zwei Bohrungen“, etwa +2 % je Teil). Offen: Kant-C ohne STEP schätzt die Lippe (Norm-Abkantung c ungenutzt, ändert Schnittkanten = Preis) |
| L15 | P3 | Tests | Wackler `test_satz3d` (Absturz -11 bei setSelected), `test_lesemodus`; 57 × `except Exception: pass`, 54 × `suppress` | Plan 24.12., 4 | teilweise (0.9.820): 14 Stellen protokollieren jetzt (Grenze 43); `test_satz3d` in 24 Läufen (12 einzeln, 12 zu viert parallel) nach dem Absturz-Fix #1025 nicht mehr nachgestellt, `test_lesemodus` in 8 Läufen nicht; Klickweg Wiederholanfrage in `test_automationen.py`. Offen: Abdeckungsbericht auswerten (Bericht nur in der CI lesbar), `suppress(Exception)` |
| L16 | P3 | Speicher | M7 Mail-Anhänge doppelt (Akte + Angebotsordner); doppelte Programm-Bibliotheken 505 MiB nur als Befund | Plan 24.12., 6 | offen: wartet auf Nachmessung |
| L17 | P1 | Server | Plan „Serverbetrieb robuster“ 25.12.2026, Befunde B1–B12: Verlust bis ~14 h (nur pg_dump), Eingaben bei Ausfall nur im RAM, Notbetrieb nur nach Neustart, Puls im GUI-Faden, keine Grenzen je Login, Volldump-Spiegel alle 2 h, Warnungen nur passiv, keine Abfragestatistik, kein Wiederherstellen-Ablauf, kein PG-Hauptversionsweg, Ablage ohne Prüflauf | Plan 25.12., S0–S10 | gebaut 0.9.826–0.9.837 (S0 #1033, S3 #1035, weitere über die Merge-Reihe): Bericht, WAL-Archiv (höchstens 5 min), Eingaben als Datei, Notbetrieb per Knopf ohne Neustart, Puls im Hintergrund, Grenzen je Login, Teilspiegel, Ampel + Ereignisprotokoll, Reiter Leistung, Ablage prüfen, Rückkehr-Liste, Server wiederherstellen, PG-Versionen. Offen: Windows-Abnahme W8–W12, Serverbericht vom echten Server (danach Autovacuum je Tabelle), Hauptversion 17 erst mit eigenem Update |
| L11 | P2 | Steuerung | Kein aktuelles Register offener Punkte im Repo | 1 | erledigt mit dieser Datei |

## L01 im Einzelnen (Paket 1)

Lauf [49372863355](https://github.com/patrickbrundiers-dev/Rohrlaser-Kalkulation-/actions/runs/49372863355) vom
14.12.2026: 809 Tests, 2 rot, 10 nur im Parallellauf rot.

| Befund | Ursache | Maßnahme |
| --- | --- | --- |
| `test_performance_1011` rot (Angebots-PDF 7,2 s, Grenze 6 s) | Zeitgrenze ohne `zeitgrenzen.unter`: unter coverage zwei- bis dreimal langsamer. Ohne coverage auf `main` 3,1 s (Zelle ändern + Check 0,87 s, Grenze 1,5 s): kein Rückschritt | Grenze über `unter`, wie es SYS-011 vorsieht |
| 25 weitere Zeitgrenzen in 23 Testdateien ohne `unter` (u. a. `test_nesting_unabhaengig`, `test_staffel_2_0_rechnen`, `test_packkern_tempo`) | wie oben | alle über `unter`; neuer Wächter `tests/test_zeitgrenzen_regel.py` findet künftige nackte Grenzen |
| `test_update_sperre` Absturz -11 beim Beenden | PySide6 6.12 räumt Qt-Objekte am Prozessende in falscher Reihenfolge ab (Speicherbereinigung) | sicheres Ende `tests/qt_beenden.py`, das vorher die coverage-Daten speichert; ebenso in den 12 Tests, die schon mit `os._exit` endeten (deren Abdeckung fehlte bisher im Bericht) |
| `test_layout_rundgang` (Schrittanzeige 585 statt 607 px) | feste Wartezeit 1,5 s auf das automatische Optimieren; unter Last kam der Stufenwechsel danach | wartet auf das Ergebnis (bis 60 s) |
| `test_werkzeugleiste`, `test_bedienung_0611` | automatisches Optimieren lief unter Last vor der Prüfung „noch nicht optimiert“ | automatisches Optimieren im Test aus, der Test steuert es selbst |
| `test_auftrag_mehrplatz` | echter kleiner Programmfehler: `auftraege.zusammenfassung` meldete „schon im Auftrag …“ ohne den Auftrag, das Fenster zeigte nur eine Meldung statt in den Auftrag zu springen; nur sichtbar, wenn zwei Plätze gleichzeitig übernehmen | behoben (0.9.790), Prüfung in `test_auftraege.py` |
| `test_rl_auslastung`, `test_lesemodus`, `test_kontur_erkennung` | lokal unter coverage mit 4 parallelen Tests nicht nachgestellt | im nächsten Wochenlauf beobachten |
| Abdeckungsbericht fehlte | der Schritt brach beim ersten roten Test ab | Bericht wird jetzt immer geschrieben; Ergebnis der Tests entscheidet weiter über rot/grün; der nächste grüne Wochenlauf schließt das Issue |

## Paket 7: alte Pläne gegen heute (17.12.2026)

Von 34 Punkten aus Materialdatenbank-Ausbauplan (23.11.), Abwicklungsplan (20.11.), „Nächste Verbesserung“ (15.11.)
und Lizenz 2.0 sind 12 gebaut und gestrichen (Materialdatenbank Paket A, 2.3 Preisverlauf-Grafik, 4.2 Material aus
dem Angebot anlegen, 4.3 Alternativen, 5.2 Sammelbearbeitung, 5.5 Änderungsverlauf, 5.6 durch PostgreSQL-Server,
Abwicklung P7 durch Rohrgeometrie Phase 3). Klein und ohne Patricks Daten machbar: 2.1 Meldung am Stichtag,
3.2 Materialanfrage aus dem Lieferantenvergleich, 1.4 Importregeln, 1.5 Teil-Rückgängig, 5.1 Dubletten,
5.3 gespeicherte Ansichten, Abwicklung P3.2 Verschneidungen. P2.1 Instanzen gehört zum Performance-Plan (nur mit
Messung). Bei Patrick: N3 Fristen EN 1090, N5 Normteil-Lager (Regel „kein Restelager“), Lizenzdienst L2-3
(nur bei Pool-Lizenzen); Daten für 1.1 Importordner, 1.2 Staffeln im Import, 2.4 Preisindex, 4.5 Material je Auftrag.

## Braucht Patrick

| Was | Wofür | offen seit |
| --- | --- | --- |
| Heilungslauf mit Kunden-STEPs (`werkzeuge/pruefsammlung.py heilung`) | Heilungsgrenze E-2, Katalog F05 | 12.12.2026 |
| Echte STEPs: Radius und Knick gemischt; Rundrohr eingeschnitten und gebogen | Katalog E03/E04 | 15.12.2026 |
| Speichermessung am PC (`speicheranalyse --auto --csv`) | M7 Mail-Anhänge | 15.12.2026 |
| Windows-Abnahme A1–A6, W1–W12, L1–L5 ([Checkliste](WINDOWS_ABNAHME_CHECKLISTE.md)) | Notbetrieb, Server, Update, Ampel, Wiederherstellen unter Windows | 05.12.2026 (W8–W12 seit 25.12.) |
| Serverbericht vom echten Server (`--server bericht --anonym`) | Autovacuum je Tabelle, Grenzen je Login nachmessen (L17) | 25.12.2026 |
| Echttests Outlook am PC (Abruf, Virenprüfung, Materialanfragen, Normteil-Preisanfrage, englisches Angebot) | Outlook läuft im Test nur nachgebildet | 13.11.2026 |
| 10–20 typische STEPs + 5 bestätigte Angebote | Kalkulation gegen echte Preise (QA-002) | 13.11.2026 |
| Fracht-Daten C-2026-004 P3/P4 | Fracht gegen echte Rechnungen | 05.12.2026 |
| OCI-Zugänge oder Preislisten thyssenkrupp, ArcelorMittal, Klöckner | Lieferantenpreise (#560) | 18.11.2026 |
| Freischaltung Test-Mitarbeiter für Lasttest mit echten Plätzen | Mehrplatz unter echter Last | 30.11.2026 |
| ERP-Export mit echtem Wareneingangsdatum | Lieferzeit je Material | 23.11.2026 |
| Repo privat stellen, Runner-Klicks | ruht (Patrick 06.12.2026) | ruht |

## Laufende Aufträge (nur Verweis, keine Lücke)

Update-Plan 24.12.2026 (Pakete 0–6, freigegeben von Patrick am 24.12.2026 „Ganzen Plan nach Empfehlung“): Abschluss nach
Update 0.9.819, Tempo am PC, Oberfläche U11, Geometrie-Reste, Prüfstand, Material/Abwicklung, Speicher. Alle Dezember-Pläne
(UI 3.0 U0–U10, STEP-Import-Dialog, Zusatz-Fenster, Zusatzarbeiten je Staffel, Gewinde, Rohrgeometrie Phase 3,
Algorithmus 4.0, Performance P0–P4, STEP sofort beim Klick, Kontur-Editor Stufe 1+2, Lückenplan 1–7) sind gemergt (bis 0.9.819).

## Erledigt

(noch nichts online)
