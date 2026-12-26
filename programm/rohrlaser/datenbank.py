"""Datenbank des Programms: Stammdaten, Einstellungen und Angebote in PostgreSQL.

Hauptdatenbank ist PostgreSQL (AGENTS.md, Patrick 19.11.2026): je Arbeitsplatz eingebettet (pg_lokal) oder zentral
auf dem Firmenserver (Serverbetrieb, db_verbindung); im Notbetrieb ein lokaler Spiegel (notbetrieb). SQLite gibt es
nur noch als Austausch-, Sicherungs- und Cache-Format (Liste: docs/datenbank/sqlite-verwendung.md) und als
Altbestand, der beim ersten Start übernommen wird; die Rohrlaser Auslastung hat ihren eigenen Datenspeicher. Der
Name „Datei“ (z. B. Datenbank(pfad)) bezeichnet heute den Datenordner eines Platzes bzw. die Testdatenbank auf dem
Prüfserver (werkzeuge/mit_pg.py). Docstring korrigiert mit A-2026-010 (Befund A9-12).

Das Schema entsteht aus stammdaten.TABELLEN und angebot.KOPF/POSITIONEN; die Schemaversion steht in
SCHEMA_VERSION (bei PostgreSQL in der Datenbank, früher PRAGMA user_version), damit spätere Versionen alte Bestände
erweitern können. Historische Stufen der SQLite-Zeit (1 = nur Stammdaten,
2 = mit Aufträgen, 3 = mit Staffeln und Staffelpreisen, 4 = Maschinengrenzen Hüllkreis/Metergewicht und
Frachtkosten im Kopf, 5 = Zusatzarbeiten, Preis je Gewinde, Schneidzeit manuell, 6 = Aufträge heißen Angebote,
7 = Kunden und Zahlungsbedingungen mit Skonto im Kopf,
8 = Nachkalkulation je Angebot, 9 = 3D-Netze der STEP-Teile je Position, 10 = Kalkulationswerte je Angebot,
11 = Werkstoff-Kategorien, Oberflächen, Schneiddaten je Kategorie und Schneidgas, 14 = Werte je Staffel:
Menge bis, Materialzuschlag, Gewinn, Nebenkosten usw., 15 = Zusatzarbeiten mit Arbeitszeit und Material,
16 = Frachtkosten: Tabellen fracht_* und Historie fracht_kalkulationen; ältere Dateien bekommen sie leer,
17 = Zukaufartikel mit Kategorien, Lieferanten, Einkaufspreisen und Preisänderungen, Zukaufteile je Position).
Vor dem Erweitern einer Datei älterer Version legt das Programm eine Sicherung an (Daten/Sicherung, Zusatz
'vor_Schema_<neu>'); mit ihr und der alten Programmversion lässt sich jede Umstellung rückgängig machen.
Fehlende Spalten älterer Dateien werden beim Öffnen ergänzt; Dateien vor Schema 5 bekommen die
Beispiel-Zusatzarbeiten, Dateien vor Schema 6 werden von Auftrag auf Angebot umbenannt, Dateien vor Schema 11
bekommen Kategorien, die neuen Beispiel-Werkstoffe und -Oberflächen und Schneiddaten je Kategorie.
"""
import contextlib
import datetime
import functools
import hashlib
import json
import math
import os
import re
import shutil
import sqlite3
import tempfile
import time
import zlib
import zipfile
from pathlib import Path

from . import aenderungsverlauf, angebot_papierkorb, auftraege, automatik, erp_preise, etiketten, fertigung, kennwerte, lager, nummern, passwort, rahmenauftrag, reklamation, step_pruefung
from . import austausch_dateien, kunden_daten, netzschutz, normteil_katalog, zugang_daten, zugang_rechte
from . import datenspeicher, db_trigger, db_verbindung, diagnose, lernen, bg_zeitlernen, ki_protokoll, material_import, lst_lernen, lst_vergleich, onlinepreise, produktion_lst, teilen, vollmaterial, zukauf
from .fracht_daten import FRACHT_TABELLEN, FRACHT_TABELLE, FRACHT_VERWEISE, KURZ, listen_aus
from .fracht_daten import beispieldaten as fracht_beispieldaten
from .fracht_angebot import UMLAGE_NEU
from .angebot import (BAUGRUPPE, KALK_PROZENT, KALKULATION, KOPF, KUNDENMATERIAL, POSITIONEN, ZAHLUNG, ZUKAUFTEIL, kuerzel_sauber,
                      lieferzeit_wert)
from .staffeln import EINSTELLUNG_FELDER, STUFE_FELDER, STUFE_VERWALTUNG, kopf_werte_text
from .stammdaten import LOESCHSCHUTZ_HAND, LOESCHSCHUTZ_JEDES
from .stammdaten import (ERP_BEISPIEL_WERKSTOFFE, BAUGRUPPEN_VORLAGEN, KONTUR_VORLAGEN, POSITIONSVORLAGEN, TABELLEN, TABELLE, EINSTELLUNGEN, EINSTELLUNG, VERWEISE, beispiel_zusatzarbeiten,
                         ALTE_MASCHINEN, ALTER_STANGENWECHSEL, MASCHINE_3D, MASCHINE_WERTE, alte_beispiel_schneiddaten,
                         alte_richtwerte, richtwerte_2110, ALTE_GRAVUR, GRAVUR, zeit_ecke,
                         beispiel_arbeitsschritte, beispiel_stundensaetze, beispiel_materialvorbereitung, bohr_zusatzarbeiten, SATZ_SCHWEISSEN,
                         schweiss_zusatzarbeiten, biege_zusatzarbeiten, knick_zusatzarbeiten, saege_zusatzarbeiten, stege_zusatzarbeiten,
                         strahl_zusatzarbeiten, strahl_regeln,
                         beispieldaten, kategorie_raten, kontext_aus, OFFENE_PROFILE, ALTE_BEISPIEL_WERKSTOFFE)
db_verbindung.zaehler = diagnose.db_zugriff        # Diagnose: Datenbank-Anweisungen zählen (Stabilität 18.11.2026)

SCHEMA_VERSION = 116    # 15: Zusatzarbeiten mit Kategorie, Status, Arbeitszeit, Material und Zuschlägen (neue Spalten leer)
                        # 16: Frachtkosten (Tabellen fracht_*, Historie)
                        # 17: Zukaufartikel (neue Tabellen zukauf_*, Spalte positionen.zukauf)
                        # 18: festgeschriebene Materialpreise und Schneiddaten je Angebot (Spalte angebote.preisbasis)
                        # 19: Profilformen I-/H-Träger und T-Profil in der Auswahlliste ergänzt (keine neuen Spalten)
                        # 20: Blechartikel: zukauf_artikel.artikeltyp, Maße, Werkstoff, Herkunft, STEP-Datei, Kennung
                        # 21: Positionsart (positionen.art: Rohrlaserteil/Zukaufteil) und positionen.gewicht_teil
                        # 22: profile.wand_max (größte Wandstärke für die Schneidzeit), Normprofile aus der Tabelle
                        # 23: Lieferlängen (Tabelle lieferlaengen, profile.laengenvergleich, angebote.laengenwahl)
                        # 24: Kundenreferenz, Lieferzeit und Mindestpreis im Angebot (seit 0.6.4 Mindestpreis nur aus den Einstellungen)
                        # 25: Kundenmaterial (positionen.material_herkunft, Kopf material_vorgabe, Handling je kg)
                        # 26: Schneidweg-Rechner (positionen.technik, Eingaben als JSON; ältere Positionen leer)
                        # 27: Zeichnungen je Position (positionen.dokumente; seit 0.6.28 entfernt, beim Start einmalig geleert)
                        # 28: maschinen.min_stange (kürzeste Stange der Stangenladung im Zuschnitt, Vorgabe 2.500 mm)
                        # 29: maschinen.kontur_klein_wand/kontur_mittel_wand (Konturklasse nach Hüllmaß ÷ Wand, 3 und 8)
                        # 30: Schweißnaht (positionen.naht_vorgabe/naht_winkel/naht_quelle/querschnitt_lage, profile.naht_stange; leer = keine Vorgabe)
                        # 31: Gehrung mit Richtung (positionen.a_ende/b_ende als JSON; ältere Positionen leer)
                        # 32: Angebotsliste mit Verkaufspreis und Stand (angebote.vk_netto/stand, beim Anzeigen gemerkt)
                        # 33: Anforderungen der Materialanfrage je Werkstoff (werkstoffe.anfrage_*; leer = keine)
                        # 34: Bohrbild je Position (positionen.bohrbild: Gewinde, Senkungen, Flowdrill bestätigt/abgelehnt)
                        # 35: Vorgang je Angebot (angebote.vorgang: leer = Entwurf, Verschickt, Beauftragt, Abgelehnt) und
                        #     Zeitpunkt des gemerkten Verkaufspreises (angebote.vk_am), Verlauf der verschickten
                        #     Angebots-PDFs (angebote.versand, JSON); ältere Angebote: Entwurf bzw.
                        #     Verschickt, wenn die Preise schon festgeschrieben sind
                        # 36: Staffel-Stufen (Tabelle staffel_stufen mit Einstellungen wie im Angebot, staffeln.stufe_id):
                        #     alte Mengenstufen je Satz/Position der Größe nach auf Stufe 1, 2 … verteilt
                        # 37: Blech-Editor (Tabellen blech_werkstoffe und blechlaser mit Richtwerten, nur für den
                        #     Richtpreis von Blech-/Kantteilen; getrennt von Werkstoffen und Schneiddaten des Rohrlasers)
                        # 38: maschinen.stangenwechsel_sn (Stangenwechsel für Stangen mit fester Schweißnaht-Lage);
                        #     T03/T11/LT7 mit dem alten Beispielwert: normal 24 s, SN 29 s, sonst SN = bisheriger Wert
                        # 39: 3D-Bearbeitung je Maschine (maschinen.d3, schwenk_min/max, greif_3d, zeit_3d, faktor_3d);
                        #     vorhandene Maschinen: nein, ±45°, 300 mm, 0 s, Faktor 1
                        # 40: Nahtlage der Lieferstange je Angebot und Stangengruppe (angebote.naht_stangen, JSON);
                        #     profile.naht_stange wird nicht mehr gelesen (Spalte bleibt, ältere Angebote: leer)
                        # 41: Programmierung als Zeit × Stundensatz (angebote/staffel_stufen.programmierung_zeit und
                        #     _kontur, positionen.prog_zeit); alle Angebote umgestellt, außer festgeschriebenen
                        # 42: Anbauteile je Position (positionen.anbauteile: aufgeschweißte Teile aus dem STEP-Import
                        #     mit Bearbeitung, Gravur und Prüfstatus als JSON; ältere Positionen leer)
                        # 43: RP-Kalkulation: schneiddaten.zeit_ecke (Zeit je Ecke), maschinen.sonder_spannbar,
                        #     ruest_sonder, duese_min (neue Spalten leer = 0 bzw. keine Prüfung)
                        # 44: Mehrere Arbeitsplätze (teilen.py): Kennung uid je Stammdatenzeile, Tabelle teilen_basis,
                        #     angebote.bearbeiter (Kürzel), angebote.fremd/fremd_stand (Angebote anderer Mitarbeiter)
                        # 45: Mindestauftragswert je Angebot ein/aus (angebote.mindestpreis_anwenden: leer = ja)
                        # 46: Schweißbaugruppen (positionen.baugruppe/bg_knoten/je_knoten, Positionsart
                        #     Schweißbaugruppe; Tabellen schweissverfahren, schweiss_kennwerte, schweiss_faktoren leer)
                        # 47: K-Faktoren der Abwicklung (Tabelle blech_kfaktoren mit Beispielwerten nach DIN 6935)
                        # 48: Fertigungsprüfung (Tabelle pruefregeln mit den Vorgaben, maschinen.min_teil leer)
                        # 49: Baugruppen-Vorlagen (Tabelle baugruppen_vorlagen, leer)
                        # 50: Schweißverfahren mit Verbrauch (dichte, draht_eur_kg, gas_l_min, gas_eur_l leer)
                        #     und Kennwerte-Historie (Tabelle kennwerte_historie, leer; Freigaben aus der Nachkalkulation)
                        # 51: Kundenvorgaben (Tabelle kundenvorgaben, leer; Plan Arbeitsabläufe W2)
                        # 52: Neue Fassung (angebote.fassung_basis = Nummer ohne Zusatz, angebote.ersetzt_durch =
                        #     Nummer der neueren Fassung; ältere Angebote leer; Plan Arbeitsabläufe W10)
                        # 53: Vorkalkulation Schweißbaugruppe (Tabelle schweiss_regeln leer, positionen.bg_hilfe leer =
                        #     Positionierhilfe nach Vorschlag)
                        # 54: Außenradius von Quadrat-/Rechteckrohr (profile.r_aussen, leer = Vorgabe nach EN 10219; angebote.radien
                        #     = Radius je Profil + Werkstoff im Angebot, JSON, leer)
                        # 55: Rohrlaser-Eigenschaften der Werkstoffe (werkstoffe.rohrart, gas_vorgabe, vorschub_faktor,
                        #     laser, laser_hinweis; leer = wie bisher)
                        # 56: Positionsgravur (blechlaser.vorschub_gravur, leer = Gravur ohne Zeit mit Hinweis;
                        #     positionen.bg_gravur = Schrifthöhe der Artikelnummer, leer = nicht gewählt)
                        # 57: Auftragsnummer und Liefertermin bei Beauftragt (angebote.auftragsnr, angebote.liefertermin;
                        #     ältere Angebote leer; Plan Arbeitsabläufe W8)
                        # 58: Kontur-Vorlagen des Teile-Editors (Tabelle kontur_vorlagen, leer; Plan 3D-Editor E1)
                        # 59: Palettenbegleitschein und Versand je beauftragtem Angebot (angebote.palettenschein, JSON,
                        #     leer; palettenschein.py)
                        # 60: Steckverbindungen und Stöße je Satz (angebote.satz_daten, JSON, leer; Fenster
                        #     „Satz in 3D“, satz3d.py)
                        # 61: Vollmaterial als Zukaufartikel (zukauf_artikel.abmessung, gewicht, preis_kg, leer;
                        #     vollmaterial.py)
                        # 62: Stangen von Hand vorgegeben je Abmessung (angebote.stangen_vorgabe, JSON, leer)
                        # 63: Aufschlag Bleche und Zukaufteile je Angebot (angebote.aufschlag_blech, aufschlag_zukauf;
                        #     leer = Aufschlagsregeln wie bisher)
                        # 64: Rüsten als fester Betrag je Angebot bzw. je Abmessung (angebote.ruesten_angebot_eur,
                        #     ruesten_abmessung_eur, leer = Minuten), Zusatzarbeiten im Importprofil (importprofile.zusatz)
                        # 65: Wettbewerbsvergleich: Materialbestand und Reststücke (Tabellen lager_*, leer; lager.py),
                        #     Fertigungsstatus (Tabelle auftrag_status, angebote.freigabe; fertigung.py), Prüfstatus der
                        #     STEP-Merkmale (positionen.step_merkmale), Arbeitsgangvorschläge (Tabelle
                        #     arbeitsgang_regeln mit Beispielregeln, positionen.arbeitsgaenge); ältere Daten leer
                        # 66: Musterteile (positionen.muster, angebote.muster_darstellung; leer = Serienteil bzw.
                        #     Musterkosten auf die Serie umlegen)
                        # 67: Schnittplan (angebote.ergebnis) zlib-gepackt statt JSON-Text (ergebnis_packen), Datei
                        #     etwa halb so groß; ältere Programme könnten ihn nicht lesen
                        # 68: Teuerungszuschlag je Werkstoff (werkstoffe.teuerung_art, teuerung_wert, teuerung_stand;
                        #     leer = kein Zuschlag; Plan 29.10.2026 1a)
                        # 69: Rückmeldungen per Scan der Etiketten (Tabelle rueckmeldungen, etiketten.py; Plan
                        #     29.10.2026 2a), Schichtstunden je Maschine (maschinen.schicht_stunden, 2b),
                        #     Reklamationen (Tabelle reklamationen, reklamation.py, 2c)
                        # 70: Abruf-/Rahmenangebot (angebote.abruf, abruf_jahr_von/bis, abruf_von/bis, abruf_laufzeit,
                        #     abruf_material, abruf_lagerzins; leer = normales Angebot)
                        # 71: Rohrart je Profil + Werkstoff im Angebot (angebote.rohrarten, JSON, leer = Rohrart des
                        #     Werkstoffs; Patrick 31.10.2026 Plan 6a)
                        # 72: Eilzuschlag je Angebot (angebote.eilzuschlag, Vorschlag K2), CO₂-Faktor je Werkstoff
                        #     (werkstoffe.co2_faktor, K3); leer = kein Zuschlag bzw. Richtwert der Kategorie
                        # 73: Vorschläge F/G/H/J (02.11.2026): angebote.zusatz (JSON: Lieferscheine, Freigabe,
                        #     Rückfragen, Lieferantenangebote), Kundenkonditionen und Verpackung im Kopf, Tabellen
                        #     verpackung und positionsvorlagen, Maschinen mannlos_ab/mannlos_satz; alles leer = wie bisher
                        # 74: Prüfung Kalkulationsbasis (02.11.2026): angebote.wiederholt (JSON, Wiederholteile mit
                        #     Programm), maschinen.last_anteil (mittlere Last für den Strom); leer = wie bisher
                        # 75: Zusatzarbeiten erkennen (03.11.2026): zusatzarbeiten.erkennung (Erkennungswörter; die
                        #     Beispiel-Zusatzarbeiten werden einmalig vorbelegt, ERKENNUNG_STAND), leer = keine Erkennung
                        # 76: Automationen (03.11.2026): Tabelle automatik (Protokoll mit Rückgängig, nur dieser
                        #     Arbeitsplatz), kundenvorgaben.antwort_frist (Anfrage-Ampel); leer = Einstellung
                        # 77: Angebotsliste mit Gewinn (08.11.2026): angebote.vk_gewinn (wirksamer Gewinn in %, beim
                        #     Anzeigen gemerkt wie vk_netto); leer, bis das Angebot geöffnet wird
                        # 78: Das Programm lernt (08.11.2026): Tabelle gelernt (Entscheidungen zu Zusatzarbeit-
                        #     Vorschlägen je Kunde, lernen.py; über den gemeinsamen Ordner geteilt); leer = nichts gelernt
                        # 79: Lieferdatum ab Werk und frei Haus (10.11.2026, frachtzeit.py): angebote.liefertermin_frei_haus,
                        #     fracht_tarife.laufzeit_tage; leer = aus ab Werk + Vorgabe-Laufzeit gerechnet
                        # 80: Entfernung nach PLZ (11.11.2026, entfernung.py): angebote.fracht_km (von Hand); leer =
                        #     km aus den PLZ-Mittelpunkten
                        # 81: Kalkulation genauer (11.11.2026): arbeitsgang_regeln.mindest (Mindestbetrag je Angebot der
                        #     Regel); leer = Mindestbetrag der Zusatzarbeit wie bisher
                        # 82: Vorschläge 11.11.2026 V4: Tabelle angebotsregeln (eigene Wenn-Dann-Regeln im Angebots-
                        #     Check, Beispiele aus); leer bzw. aus = keine Wirkung
                        # 83: Plan PROfirst-/LogiTRACE-Handbücher (12.11.2026): positionen.geometrie (nur kalkuliert)
                        #     und positionen.wenden, kunden.hinweis/hinweis_werkstatt, zusatzarbeiten.formel/
                        #     wertetabelle/tabelle_nach, Tabelle lager_meldebestand; leer = wie bisher
                        # 84: Plan X1–X8 (12.11.2026) X5: zusatzarbeiten.ruestzeit/ruest_bezug/zeitart (Rüstzeit je
                        #     Los, Personal/Maschine); X4: Tabelle qualitaetsstufen (leer ausgeliefert) und
                        #     positionen.qualitaet; leer = wie bisher
                        # 85: Roadmap Kalkulation Phase 1 Rest (13.11.2026): angebote.gewinn_material/einmal_zeile,
                        #     positionen.bg_haupt (Hauptbauteil), kundenvorgaben.gewinn_material/zeugnis_31/
                        #     gravur_artikel; leer = wie bisher
                        # 86: Roadmap Kalkulation Phase 2 (13.11.2026): angebote.teilbestell_vorbehalt/bg_lose,
                        #     arbeitsgang_regeln.bohr_von/bohr_bis/wand_von/wand_bis; leer = wie bisher
                        # 87: Materialanfragen über Outlook (13.11.2026): Tabellen materialgruppen (vorbelegt) und
                        #     mail_vorlagen (leer = Vorlage aus den Einstellungen), zukauf_lieferanten.materialgruppen/
                        #     anrede/vorlage; Verlauf der Anfragen je Angebot in angebote.zusatz; leer = wie bisher
                        # 88: Roadmap Phase 2 Paket 2b (13.11.2026): Tabellen material_index und preis_verlauf,
                        #     maschinen.schwer_ab_kg/zeit_schwer, preise/lieferlaengen.mindest_stangen,
                        #     oberflaechen.vormaterial/veredeln_tage; leer = wie bisher
                        # 89: Aufträge (13.11.2026, auftraege.py): auftrag_ereignisse, auftrag_kopf, auftrag_angebote,
                        #     auftrag_positionen; Sicht aus den Ereignissen
                        # 90: Roadmap Phase 2 Paket 2c (13.11.2026): maschinen.handling_laenge/handling_kg/zeit_handling,
                        #     zusatzarbeiten.werkzeug/lernkurve/staffel/fracht_fremd/tage_fremd/sperr_ab_m/sperr_ab_kg/
                        #     sperr_zuschlag/folge/hinweis_mit, verpackung.zeit_bund/material_bund; leer = wie bisher
                        # 91: Roadmap Phase 2 Paket 2d (13.11.2026): kundenvorgaben.rabatt_staffel; leer = wie bisher
                        # 92: Roadmap Phase 2 Paket 2e (13.11.2026): angebote.englisch, kundenvorgaben.englisch,
                        #     zukauf_artikel.norm/groesse/festigkeit/norm_oberflaeche; leer = wie bisher
                        # 93: Laserzeit genauer (16.11.2026): angebote.faktor_laserzeit; leer = Einstellung
                        # 94: Online-Preise (18.11.2026, onlinepreise.py): Tabellen online_lieferanten, online_preise,
                        #     online_zuordnung (geteilt) und online_abrufe (Protokoll dieses Platzes); leer = wie bisher
                        # 95: Bauteilbibliothek (19.11.2026): positionsvorlagen.kategorie und .favorit; leer = wie bisher
                        # 96: Schweißbaugruppen-Editor 2.0 (19.11.2026): Tabelle bg_zeiten (Zeiten von Hand je Angebot
                        #     und Baugruppe mit Merkmalen, bg_zeitlernen.py; über den gemeinsamen Ordner geteilt); leer = nichts
                        # 97: Fertigbarkeit beim Import (20.11.2026): maschinen.fb_loch_faktor, fb_steg_faktor, fb_eckradius,
                        #     fb_gravur_tiefe (fertigbarkeit.py); leer = Vorgabe
                        # 98: Prüfregeln aus dem 247TailorSteel-Vergleich (20.11.2026): maschinen.fb_gravur_abstand,
                        #     fb_umfang_offen, fb_nm_profil, fb_nm_wand, schneidtechnik, fb_xy_faktor; positionen.schneidtechnik
                        # 99: Staffeln mit Mindestmarge (20.11.2026): staffeln.rabatt_proz, zukauf_ek, preis_hand mit Grund,
                        #     Bearbeiter, Zeit und berechnetem Preis; staffel_stufen.rabatt_proz; leer = wie bisher;
                        #     angebote.projekt (Projekt / Bauvorhaben im Kundenangebot)
                        # 100: Rahmenaufträge und Abrufe (20.11.2026): Tabellen rahmen_ereignisse, rahmen_kopf
                        #     (rahmenauftrag.py); neue Tabellen leer, Angebote unverändert
                        # 101: Lokale KI-Plattform (20.11.2026): Tabellen ki_aktionen (Protokoll aller KI-Aktionen) und
                        #      ki_empfehlungen (offene KI-Empfehlungen), ki_protokoll.py; nur dieser PC, leer = nichts
                        # 102: Kundenverwaltung (23.11.2026, kunden_daten.py): neue Felder in kunden (Firmenzusatz,
                        #      Status, Gruppe, Ort, USt-ID, Kreditlimit, Notizen, Archiv …), Tabellen
                        #      kunden_ansprechpartner, kunden_adressen, kunden_historie (geteilt), angebote.kunde_ansprech,
                        #      kunde_ansprech_uid, liefer_uid, lieferadresse; Altdaten einmalig übernommen (migrieren)
                        # 103: Materialplattform (23.11.2026): Tabelle material_lieferanten (mehrere Lieferanten je
                        #      Material, Staffel/VE/bevorzugt), Spalte archiviert in profile und werkstoffe, Tabelle
                        #      materialstamm (Abmessung × Werkstoff mit Materialnummer, einmalig aus dem Bestand),
                        #      material_importe/material_import_posten (ERP-Import mit Rückgängig, nur dieser PC)
                        # 104: Verschachtelung je Abmessung (23.11.2026, nesting.py): angebote.nesting (JSON: Strategie
                        #      und Belegung von Hand je Abmessung); leer = wie bisher gerechnet
                        # 105: Austauschordner 2.0 (24.11.2026, austausch_dateien.py): Tabellen austausch_dateien
                        #      (Metadaten je Datei: Zuordnung, Bearbeiter, Status …) und austausch_ereignisse
                        #      (Kommentare, Verlauf), beide geteilt; neue Tabellen leer, bestehende Daten unverändert
                        # 106: Fracht + Verpackung 2.0 (25.11.2026, fracht_tarife.py): fracht_tarife.basis/quelle/stand
                        #      und Paket-/Sperrgutgrenzen, fracht_lht Außenmaße, Preis, Abrechnung, Pfand, Sicherung,
                        #      Packzeit und Aufsetzrahmen; neue Spalten leer = wie bisher gerechnet
                        # 107: Packkern 3.0 (25.11.2026, packkern.py): fracht_lht.pack_ueberstand/pack_rand/
                        #      pack_abstand/pack_max_artikel (Grenzen je Packmittel); leer = Einstellung
                        # 108: Packmittelmanagement (26.11.2026, packmittel_tausch.py): Tabelle fracht_tauschregeln
                        #      (Tausch je Dienstleister und Packmittel), fracht_lht.wiederbeschaffung/tauschwert/
                        #      tauschzuschlag/bestand, fracht_dienstleister Transportbedingungen; leer = wie bisher
                        # 109: Zugangssystem Paket B (28.11.2026, zugang_daten.py): Tabellen zg_installation,
                        #      zg_arbeitsplaetze, zg_konto_stand, zg_sitzungen, zg_anmeldeversuche, zg_protokoll,
                        #      zg_migration mit Bericht der Übernahme; Geschäftstabellen unverändert
                        # 110: Normteilkatalog (03.12.2026, normteil_katalog.py, A-2026-007 P2a): Tabellen
                        #      normteil_familie, normteil_variante, normteil_alias, normteil_referenz,
                        #      normteil_verlauf; nur neue Tabellen, leer (Zukaufartikel unverändert)
                        # 111: Staffel als Einzelangebot (04.12.2026, C-2026-005 P1): staffel_stufen.kopf (JSON der
                        #      übrigen Angebotswerte der Stufe), kopf_vorlage, kennung, status, versand, geaendert;
                        #      nur neue Spalten, leer = wie bisher (Stufen rechnen unverändert)
                        # 112: Alternativpositionen (05.12.2026, C-2026-007 P1): positionen.alt_gruppe, alt_kennung,
                        #      alt_status, alt_titel, alt_protokoll, alt_ergebnis; nur neue Spalten, leer = wie bisher.
                        #      Die Nummer verhindert, dass ältere Programme Alternativen als Positionen rechnen.
                        # 113: Staffel als eigenständiges Angebot (06.12.2026, C-2026-005 P6-A): angebote.staffel_bezug
                        #      (JSON: Hauptangebot {"kennung_hoch": n} bzw. Einzelangebot {"haupt_nummer", "kennung", …});
                        #      eindeutiger Index staffel_stufen(angebot_id, kennung); nur additiv, leer = wie bisher
                        # 114: Besetzung und Personal (11.12.2026, Paket B mannloser Betrieb/Personal):
                        #      arbeitsschritte.personen/helfer/satz_helfer, maschinen.bediener/helfer/satz_bediener,
                        #      Paket C maschinen.betriebsart/mannlos_max_h/mannlos_freigabe; Paket D Tabelle
                        #      materialvorbereitung (Schätzwerte), materialstamm.verpackung;
                        #      nur neue Spalten, leer = 1 Person bzw. 1 Bediener/0 Helfer = wie bisher
                        # 115: Gewinde mit Zeiten (16.12.2026): positionen.gewinde_liste, gewinde.drehzahl_schneiden/
                        #      drehzahl_formen (Richtwerte nachgetragen); Arbeitsschritt Gewinde vom unveränderten
                        #      Vorgabestand (Maschine, nicht parallel) auf Personal + parallel (hatte nie Zeit)
                        # 116: Papierkorb für Angebote (19.12.2026, Lückenplan L04): Tabelle angebote_papierkorb
                        #      (gepacktes Abbild, 30 Tage); nur neue Tabelle
# Schema 6: alte Namen (Schema 2–5) -> neue Namen
UMBENANNT_TABELLEN = (("auftraege", "angebote"),)
UMBENANNT_SPALTEN = (("positionen", "auftrag_id", "angebot_id"), ("step_protokoll", "auftrag_id", "angebot_id"),
                     ("staffeln", "auftrag_id", "angebot_id"))
UMBENANNT_EINSTELLUNGEN = (("letzte_auftragsnummer", "letzte_angebotsnummer"), ("auftragsaufschlag", "angebotsaufschlag"))
ALTE_INDIZES = ("auftraege_nummer", "positionen_auftrag")
SQL_ART = {"zahl": "REAL", "ganz": "INTEGER"}
SICHERUNGEN_BEHALTEN = None   # None = gestaffelt (STAFFEL), sonst so viele laufende Sicherungen
# Laufende Sicherungen gestaffelt behalten (Prüfung Datenbank bei vielen Angeboten, 4b): alle der letzten 7 Tage, dazu je
# Woche (4) und je Monat (12) die neueste. Früher 30 tägliche: bei 10.000 Angeboten (2 GB je Sicherung) 60 GB.
STAFFEL = dict(tage=7, wochen=4, monate=12)
SICHERUNGEN_GEMEINSAM = 7     # im gemeinsamen Ordner: die letzten Tage (eine Sicherung je Tag beim Beenden)
ALLE_TABELLEN = TABELLEN + FRACHT_TABELLEN + zukauf.TABELLEN + (BAUGRUPPEN_VORLAGEN, KONTUR_VORLAGEN, kennwerte.HISTORIE,
                                                                POSITIONSVORLAGEN, lernen.GELERNT,
                                                                bg_zeitlernen.BG_ZEITEN) + onlinepreise.TABELLEN + \
    (lst_vergleich.ZUORDNUNG, lst_lernen.ENTSCHEIDUNGEN) + kunden_daten.TABELLEN + austausch_dateien.TABELLEN + \
    normteil_katalog.TABELLEN
ALLE_TABELLE = {**TABELLE, **FRACHT_TABELLE, BAUGRUPPEN_VORLAGEN.name: BAUGRUPPEN_VORLAGEN,
                POSITIONSVORLAGEN.name: POSITIONSVORLAGEN,
                KONTUR_VORLAGEN.name: KONTUR_VORLAGEN,
                kennwerte.HISTORIE.name: kennwerte.HISTORIE, lernen.GELERNT.name: lernen.GELERNT,
                bg_zeitlernen.BG_ZEITEN.name: bg_zeitlernen.BG_ZEITEN,
                **{t.name: t for t in onlinepreise.TABELLEN}, lst_vergleich.ZUORDNUNG.name: lst_vergleich.ZUORDNUNG,
                lst_lernen.ENTSCHEIDUNGEN.name: lst_lernen.ENTSCHEIDUNGEN, **{t.name: t for t in kunden_daten.TABELLEN},
                **{t.name: t for t in austausch_dateien.TABELLEN}}
ALLE_VERWEISE = {**VERWEISE, **FRACHT_VERWEISE}
# Kundenverwaltung: Ansprechpartner, Adressen und Historie ziehen beim Umbenennen der Kundennummer mit
ALLE_VERWEISE[("kunden", "kundennr")] = ALLE_VERWEISE[("kunden", "kundennr")] + tuple(
    (t.name, "kundennr") for t in kunden_daten.TABELLEN)
MASCHINEN_STAND = "2026-10-20"     # Maschinen T03/T11/LT7 und Schneiddaten-Richtwerte (Datenbank._maschinen_anpassen)
GRAVUR_STAND = "2026-10-21"        # Vorschub Gravur der Richtwerte 3.000 mm/min (Datenbank._gravur_anpassen)
RP_STAND = "2026-10-22"            # RP-Bibliothek (rp_profile.json) in den Profilen (Datenbank._rp_anpassen)
NORMPROFILE_STAND = "2026-10-31"   # U-Profile DIN 1026-1 bis UPN 200 in den Profilen (Datenbank._normprofile_anpassen)
KANTPROFILE_STAND = "2026-11-03"   # Kantprofile U/C/L DIN EN 10162 in den Profilen (Datenbank._normprofile_anpassen)
RICHTWERTE_STAND = "2026-10-29"    # Rohr-Richtwerte Schneiddaten (Datenbank._richtwerte_anpassen); bis 0.9.196 2026-10-21
ZUSCHLAEGE_STAND = "2026-10-21"    # Zuschlag Material und Fertigung einmalig auf 0 (danach in den Einstellungen änderbar)
ECKE_STAND = "2026-10-29"         # Zeit je Ecke nach Wandstärke in leeren Richtwertzeilen (Datenbank._ecke_anpassen, S2)
ZEITLIMIT_STAND = "2026-11-07"    # Zeitlimit je Körper 120 -> 600 s, wo es noch auf der alten Vorgabe steht (M4)
PAUSCHALE_STAND = "2026-10-26"     # Pauschale je Abmessung einmalig auf 0, Rüsten je Abmessung deckt sie (Patrick 26.10.2026)
BOHR_ZUSATZ_STAND = "2026-10-23"   # Senken, Flowdrill, Bohren als € je Stück, Gewinde ohne Zeit (_bohr_zusatz_ergaenzen)
SCHWEISSEN_STAND = "2026-10-23"    # Zusatzarbeit Schweißen (€/h) und Stundensatz Schweißen 75 €/h (_schweissen_ergaenzen)
BIEGEROHR_STAND = "2026-10-23"     # Zusatzarbeit Biegen und Prüfregeln Biegerohr (_biegerohr_ergaenzen)
KNICK_STAND = "2026-10-24"         # Zusatzarbeit Knicken und Prüfregeln Knickrahmen (_knick_ergaenzen)
STECK_STAND = "2026-10-24"         # Prüfregel Steckverbindung (_steck_ergaenzen)
VOLL_STAND = "2026-10-25"          # Zusatzarbeit Sägen und Kategorie Vollmaterial (_voll_ergaenzen)
DREHFRAES_STAND = "2026-11-03b"    # Zukauf-Kategorien Drehteile/Frästeile, Dreh-/Fräs-Werkstoffe (_drehfraes_ergaenzen)
ANGEBOTSREGELN_STAND = "2026-11-11"  # Beispiel-Angebotsregeln (aus) einmalig (_angebotsregeln_ergaenzen)
STRAHLEN_STAND = "2026-10-28"      # Zusatzarbeit Strahlen €/kg und Beispielregeln (_strahlen_ergaenzen)
FRACHT_NAH_STAND = "2026-10-29b"   # Fracht-Richtwerte mit Nahbereich, eigener Anlieferung, Paket neu (_fracht_nahbereich)
PACKPREIS_STAND = "2026-11-29"     # Richtpreise der Packmittel in leere Preisfelder der Richtwert-Zeilen (_packpreis_ergaenzen)
STEGE_STAND = "2026-10-26b"        # Zusatzarbeit Stege abtrennen, Prüfregel virtuelles Bauteil (_stege_ergaenzen)
ERKENNUNG_STAND = "2026-11-03b"    # Erkennungswörter der Beispiel-Zusatzarbeiten, Einnietmuttern (_erkennung_ergaenzen)
ROHRLASER_ZUSATZ_STAND = "2026-11-14"  # 14.11. Beispielpreise Montage/Bolzen 1 €; weitere Zusatzarbeiten rund um den Rohrlaser, 12.11. Reiben, 13.11. Schweißfase je m, Montage/Bolzen (_rohrlaser_zusatz_ergaenzen)
WERKSTOFFE_STAND = "2026-10-24"    # Rohrlaser-Werkstoffe, Kategorie Buntmetall (_werkstoffe_rohrlaser)
ERP_WERKSTOFFE_STAND = "2026-11-20"  # S235 EN 10210 weg, Güten aus Patricks ERP-Export dazu (_werkstoffe_erp)
GIBT_ES_NICHT = {"S235-10210": "S235-10219"}  # Patrick 20.11.2026: „S235 en10210 entfernen das gibt es nicht“


VORGAENGE = ("Entwurf", "Verschickt", "Beauftragt", "Abgelehnt")     # Vorgang je Angebot (Spalte angebote.vorgang)
ZAHLFELDER = tuple(f.name for f in POSITIONEN.felder if f.art in ("zahl", "ganz"))


GANZ_GRENZEN = {f.name: f.bis for f in POSITIONEN.felder if f.art == "ganz" and f.bis is not None}


def zahlen_bereinigen(p):
    """Zahlenfelder einer gelesenen Position brauchbar machen (Stabilitäts-Auftrag 18.11.2026, S1): Text,
    Wahrheitswert, NaN und ±∞ werden leer, ebenso ganze Zahlen (Stück, Einstiche, Anzahlen …) über ihrer
    Feldgrenze – sie kommen nur aus einer beschädigten oder fremden Datei, einem Import oder dem Abgleich und
    sprengten sonst den Speicher (Stück 10¹²). Der Status der Position meldet dann den fehlenden Wert. Die Datei
    bleibt unverändert. Ändert p und gibt es zurück."""
    for f in ZAHLFELDER:
        w = p.get(f)
        if w is None:
            continue
        if isinstance(w, bool) or not isinstance(w, (int, float)) or \
                (isinstance(w, float) and not math.isfinite(w)) or (f in GANZ_GRENZEN and w > GANZ_GRENZEN[f]):
            p[f] = None
    return p


def _zahl_pruefen(feld, wert):
    """Zahlenfelder der Positionen nehmen nur Zahlen (oder leer) an; Text löst ValueError mit Meldung aus."""
    if feld in ZAHLFELDER and wert not in (None, "") and (isinstance(wert, bool) or not isinstance(wert, (int, float))):
        raise ValueError(f"{POSITIONEN.feld(feld).titel}: bitte eine Zahl eingeben (nicht '{wert}').")
    if feld in ZAHLFELDER and isinstance(wert, float) and math.isinf(wert):   # Fehler-Durchgang 01.11.2026
        raise ValueError(f"{POSITIONEN.feld(feld).titel}: bitte eine endliche Zahl eingeben (nicht '{wert}').")


VERSIONEN = "zeilen_version"     # Versionsnummer je Zeile (Datenbank-Auftrag 19.11.2026, Schritt 3)
_OHNE = object()                # Vorgabe „kein erwarteter Wert angegeben“ (None ist ein gültiger Wert)


def _gleich(a, b):
    """Gespeicherter und erwarteter Wert gleich? Leer und None gelten gleich, Zahlen bis auf Rundungsrauschen."""
    if a in (None, "") and b in (None, ""):
        return True
    zahl = (int, float)
    if isinstance(a, zahl) and isinstance(b, zahl) and not isinstance(a, bool) and not isinstance(b, bool):
        return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    return a == b



def _netz_gefiltert(wert, vorgabe):
    """Gespeicherter Einstellungswert, außer er enthält einen Netzwerkpfad außerhalb des Firmennetzes (alter Eintrag,
    Audit SYS-004): dann die Vorgabe, damit nie ein Zugriff nach außen entsteht."""
    if netzschutz.wert_intern(wert):
        return wert
    netzschutz._log.warning("Netzschutz: gespeicherter Pfad außerhalb des Firmennetzes wird nicht benutzt")
    return vorgabe

class AenderungsKonflikt(db_verbindung.Konflikt):
    """Optimistische Sperre: das Feld wurde seit dem Lesen woanders geändert (Abgleich mit Kollegen, zweites Fenster,
    zweiter Programmstart) oder die Zeile gelöscht. jetzt = gespeicherter Wert, eingabe = verworfene Eingabe."""

    def __init__(self, tabelle, zeilen_id, feld, jetzt, eingabe, geloescht=False):
        self.tabelle, self.zeilen_id, self.feld = tabelle, zeilen_id, feld
        self.jetzt, self.eingabe, self.geloescht = jetzt, eingabe, geloescht
        if geloescht:
            text = "Diese Zeile wurde inzwischen gelöscht (Abgleich oder anderes Fenster). Die Eingabe ist nicht gespeichert."
        else:
            text = (f"{feld} wurde inzwischen geändert (Abgleich oder anderes Fenster): gespeichert ist jetzt "
                    f"„{'' if jetzt is None else jetzt}“, Ihre Eingabe „{'' if eingabe is None else eingabe}“.")
        super().__init__(text)


class Lesemodus(PermissionError):
    """Ändern im Lesemodus (Lizenz fehlt, abgelaufen, gesperrt …). Text: Grund für den Benutzer."""


class KeinRecht(Lesemodus):
    """Fehlendes Einzelrecht des angemeldeten Benutzers (Zugangssystem Paket D, zugang_rechte). Wie Lesemodus
    behandelt: die Oberfläche zeigt den Grund, nichts wird geändert."""


class Loeschschutz(PermissionError):
    """Angebot löschen verweigert: einmal optimiert und Einstellung 'loeschschutz' an. Text: Grund für den Benutzer."""


def _zugriff(art):
    def markieren(methode):
        methode.zugriff = art
        return methode
    return markieren


liest = _zugriff("liest")              # ändert nichts, auch im Lesemodus erlaubt


def schreibt(methode):
    """Ändert Daten: im Lesemodus (Datenbank.nur_lesen) Ausnahme Lesemodus statt Ausführung."""
    @functools.wraps(methode)
    def pruefen(self, *args, **kwargs):
        if self.nur_lesen:
            raise Lesemodus(f"Lesemodus – {self.nur_lesen}. Ändern ist erst mit gültiger Lizenz möglich "
                            "(Hilfe → Lizenz …).")
        zugang_rechte.pruefen(self, methode.__name__, args, kwargs, fehler=KeinRecht)   # Einzelrechte (Paket D)
        return methode(self, *args, **kwargs)
    pruefen.zugriff = "schreibt"
    return pruefen


def erlaubt(methode):
    """Ändert die Datendatei, ist aber auch im Lesemodus erlaubt (Sicherung wiederherstellen: die Daten gehören dem
    Benutzer); hebt dafür den Schreibschutz von SQLite kurz auf."""
    @functools.wraps(methode)
    def frei(self, *args, **kwargs):
        if not self.nur_lesen:
            return methode(self, *args, **kwargs)
        if self.con.in_transaction:      # abgewiesener Schreibversuch: im Lesemodus gibt es nichts zu verlieren
            self.con.rollback()
        db_verbindung.nur_lesen(self.con, False)
        try:
            return methode(self, *args, **kwargs)
        finally:
            db_verbindung.nur_lesen(self.con, True)
    frei.zugriff = "erlaubt"
    return frei



def _ppease_nummer(zusatz):
    """PPEASE-Angebotsnummer aus den Zusatzdaten eines Angebots (JSON-Text, ppease_ablage.ZUSATZ), sonst "".
    Liest das JSON nur, wenn überhaupt eine PPEASE-Nummer darin steht (Angebotsliste bleibt schnell)."""
    if not zusatz or '"ppease"' not in zusatz:
        return ""
    try:
        w = json.loads(zusatz).get("ppease")
    except (ValueError, AttributeError):
        return ""
    return str(w.get("nummer") or "") if isinstance(w, dict) else ""


class Datenbank:
    nur_lesen = ""        # Grund des Lesemodus (Lizenz), leer = Ändern erlaubt; setzen mit lesemodus()
    notbetrieb = None     # Plan B (02.12.2026): Angaben, wenn dies die Notbetriebs-Datenbank ist (notbetrieb.py)

    def __init__(self, pfad, verbindung=None):
        self.pfad = Path(pfad)
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        neu = not self.pfad.exists()
        # Alle Zugriffe laufen über die Verbindungsschicht (Plan Datenbank-Modernisierung, Phase 3a Teil 2); die Hülle
        # verhält sich wie sqlite3.Connection. Fremdschlüssel schaltet _anlegen() wie bisher erst nach dem Umbau ein.
        if verbindung is not None:              # schon geöffnet (Umstellen, Probe-Wiederherstellung): leer = neu
            self.con = db_verbindung.KompatVerbindung(verbindung)
            neu = db_verbindung.schema_version(self.con) == 0
        elif db_verbindung.pg_test_an():        # Prüflauf gegen PostgreSQL (Phase 3b Teil 2), nie im Programm
            if datenspeicher.ist_sqlite_datei(self.pfad):      # alter Stand als SQLite-Datei: umstellen wie im Update
                datenspeicher.pg_test_umstellen(self.pfad)
            verbindung, neu = db_verbindung.pg_test_oeffnen(self.pfad)
            self.con = db_verbindung.KompatVerbindung(verbindung)
        else:
            # PostgreSQL ist die einzige Datenbank (SQLite entfernen, Patrick 19.11.2026): eine neue Installation legt
            # sie direkt an, eine alte SQLite-Datendatei wird beim ersten Öffnen geprüft umgestellt (danach liegt sie
            # nur noch als Archiv unter Sicherung/Migration). Misslingt das, kommt UmstellFehler, kein SQLite-Betrieb.
            self.con = db_verbindung.KompatVerbindung(datenspeicher.bereitstellen(self.pfad))
            neu = db_verbindung.schema_version(self.con) == 0
        if db_verbindung.ist_sqlite(self.con):
            self.con.execute("PRAGMA journal_mode=DELETE")      # eine Datei ohne -wal/-shm (Kopie, Sicherung)
        # Serverbetrieb (Serverversion S1): Anmeldung am zentralen Server; die Datenpflege läuft dort einmal je
        # Programmversion (durch einen Administrator), nicht bei jedem Start jedes Arbeitsplatzes
        self.server = getattr(getattr(self.con, "v", None), "server", None)
        if self.server is not None and not self.server.pflegen:
            self._ohne_pflege()
            if self.server.nur_lesen:       # Leserecht oder andere Programmversion: Oberfläche im Lesemodus
                self.nur_lesen = ("nur Lesen am Server – " + (self.server.meldung or "Benutzer mit Leserecht"))
            return
        # PostgreSQL: öffnen zwei Programme gleichzeitig (Kalkulation und Auslastung, zwei Fenster), richtet nur eines
        # die Tabellen und Trigger ein, das andere wartet (Lasttest Phase 8: sonst „deadlock detected“)
        sperre = not db_verbindung.ist_sqlite(self.con)
        heben = None
        if self.server is not None and self.server.zustand == "heben":    # Paket D 29.11.: Pflichtsicherung
            from . import VERSION, server_update
            server_update.vor_heben_sichern(self, VERSION)
            heben = server_update.heben_beginnen(self, VERSION, SCHEMA_VERSION)
        if sperre:
            self.con.commit()
            self.con.execute("SELECT pg_advisory_lock(73100)")
        try:
            self._anlegen()
            if neu:
                self.stammdaten_ersetzen(beispieldaten(), {}, "Beispieldaten")
                self.fracht_beispiele_laden()
                self.einstellung_setzen("maschinen_stand", MASCHINEN_STAND)
                self.einstellung_setzen("gravur_stand", GRAVUR_STAND)
                self.einstellung_setzen("richtwerte_stand", RICHTWERTE_STAND)
                self.einstellung_setzen("zuschlaege_stand", ZUSCHLAEGE_STAND)
                self.einstellung_setzen("pauschale_stand", PAUSCHALE_STAND)
                self.einstellung_setzen("zeitlimit_stand", ZEITLIMIT_STAND)
                self.einstellung_setzen("ecke_stand", ECKE_STAND)
                self.einstellung_setzen("bohr_zusatz_stand", BOHR_ZUSATZ_STAND)
                self.einstellung_setzen("schweissen_stand", SCHWEISSEN_STAND)
                self.einstellung_setzen("biegerohr_stand", BIEGEROHR_STAND)
                self.einstellung_setzen("knick_stand", KNICK_STAND)
                self.einstellung_setzen("steck_stand", STECK_STAND)
                self.einstellung_setzen("werkstoffe_stand", WERKSTOFFE_STAND)
                self.einstellung_setzen("erp_werkstoffe_stand", ERP_WERKSTOFFE_STAND)
                self.einstellung_setzen("voll_stand", VOLL_STAND)
                self.einstellung_setzen("drehfraes_stand", DREHFRAES_STAND)
                self.einstellung_setzen("dynamik_stand", 1)    # neue Datei: Dynamik bleibt leer (feste Zeiten)
                self.einstellung_setzen("drehbeschl_stand", 1)
                self.einstellung_setzen("einstich_stand", 1)   # neue Datei: Einstechzeit aus den Schneiddaten
                self.einstellung_setzen("zeiten_stand", 1)     # neue Datei: feste Neben- und Handzeiten
                self.einstellung_setzen("stege_stand", STEGE_STAND)
                self.einstellung_setzen("strahlen_stand", STRAHLEN_STAND)
                self.einstellung_setzen("angebotsregeln_stand", ANGEBOTSREGELN_STAND)
                self.einstellung_setzen("fracht_nah_stand", FRACHT_NAH_STAND)
                self.einstellung_setzen("packpreis_stand", PACKPREIS_STAND)
                self.einstellung_setzen("erkennung_stand", ERKENNUNG_STAND)
                self.einstellung_setzen("rohrlaser_zusatz_stand", ROHRLASER_ZUSATZ_STAND)
            self._rp_anpassen()
            from . import werkstoff_namen       # MAT-015: eigene Werkstoff-Gleichnamen für die Erkennung
            werkstoff_namen.eigene_setzen(self.einstellung("werkstoff_gleichnamen"))
            self._ovale_ergaenzen()
            self._vieleck_ergaenzen()
            self._dynamik_ergaenzen()
            self._einstich_ergaenzen()
            self._drehbeschl_anpassen()
            self._hub_ab_weg_anpassen()
            self._zeiten_ergaenzen()
            self._richtwerte_vorbelegen()
            self._normprofile_anpassen()
            self._passwort_umstellen()
            self._preise_merken()
            self._materialstamm_ergaenzen()
            self._erp_sondergueten_reparieren()
            if self.server is not None:
                from . import VERSION, server_betrieb
                with self.con:
                    server_betrieb.pflege_fertig(self.con, VERSION, SCHEMA_VERSION)
                self.server.zustand = server_betrieb.OK
                self.server.pflicht = VERSION
                if heben is not None:
                    from . import server_update
                    server_update.heben_ende(self, heben, VERSION, SCHEMA_VERSION)
        except BaseException as e:
            if heben is not None:
                from . import VERSION, server_update
                with contextlib.suppress(Exception):
                    self.con.rollback()
                    server_update.heben_ende(self, heben, VERSION, SCHEMA_VERSION, fehler=e)
            raise
        finally:
            if sperre:
                self.con.commit()
                self.con.execute("SELECT pg_advisory_unlock(73100)")
                self.con.commit()

    def _ohne_pflege(self):
        """Serverbetrieb, Server auf dem Stand dieser Programmversion: nur was diese Sitzung im Speicher braucht
        (Zwischenspeicher, Zähler der Stammdaten, eigene Werkstoff-Gleichnamen); nichts schreiben."""
        self._zwischen = {}
        self._einst_merk = None
        self._stand_schema = ""
        from . import werkstoff_namen
        werkstoff_namen.eigene_setzen(self.einstellung("werkstoff_gleichnamen"))

    _PREIS_TABELLEN = ("preise", "lieferlaengen", "werkstoffe")

    def _preise_merken(self, tabelle=None):
        """MAT-008: neue bzw. geänderte Materialpreise in den Preisverlauf (preisverlauf.abgleichen); nie ein Fehler
        nach außen (der Verlauf ist nur Anzeige)."""
        if tabelle is not None and tabelle not in self._PREIS_TABELLEN or self.nur_lesen:
            return 0
        from . import preisverlauf
        try:
            with self.con:
                return preisverlauf.abgleichen(self.con)
        except sqlite3.Error:
            return 0

    @liest
    def preisverlauf(self, profil_id=None, werkstoff_id=None, art=None, laenge=None):
        """Einträge des Preisverlaufs (preisverlauf.eintraege), vorher mit dem aktuellen Stand abgeglichen."""
        from . import preisverlauf
        self._preise_merken()
        return preisverlauf.eintraege(self.con, profil_id, werkstoff_id, art, laenge)

    def _passwort_umstellen(self):
        """Passwort noch im Klartext gespeichert (ältere Version): auf den Hash umstellen, es gilt weiter (passwort.py)."""
        r = self.con.execute("SELECT wert FROM einstellungen WHERE name='passwort'").fetchone()
        if r is None:
            return
        wert = json.loads(r[0])
        if wert and not passwort.ist_hash(wert):
            with self.con:
                self._einstellung_schreiben("passwort", wert)

    @liest
    def passwort_pruefen(self, text):
        """True, wenn text das Passwort der Einstellungen ist (auch Admin-Passwort beim Start); ohne Passwort: True."""
        return passwort.pruefen(text, self.einstellung("passwort"))

    @liest
    def schliessen(self):
        self.con.close()

    @liest
    def neu_oeffnen(self):
        """Nach dem Wiederherstellen oder Wiederverbinden dieselbe Datendatei neu öffnen; das
        Objekt bleibt dasselbe, damit alle Fenster weiterarbeiten. Ein Lesemodus bleibt erhalten."""
        grund = self.nur_lesen
        with contextlib.suppress(Exception):
            self.con.close()
        self.__init__(self.pfad)
        if grund:
            self.lesemodus(grund)

    @liest
    def lesemodus(self, grund):
        """Lesemodus ein (grund: Text, warum) oder aus (leer). Zwei Riegel: @schreibt-Methoden lösen Lesemodus aus,
        und SQLite selbst nimmt keine Änderung mehr an (PRAGMA query_only), auch nicht über db.con direkt."""
        if self.con.in_transaction:      # Offenes aus der Zeit mit Schreibrecht behalten, abgewiesenes verwerfen
            self.con.rollback() if self.nur_lesen else self.con.commit()
        if not grund and self.server is not None and self.server.nur_lesen:     # Serverbetrieb: Leserecht oder
            grund = ("nur Lesen am Server – "                                    # andere Version bleibt Lesemodus,
                     + (self.server.meldung or "Benutzer mit Leserecht"))       # auch nach der Lizenzprüfung
        if not grund and (self.notbetrieb or {}).get("recht") == "lesen":     # Notbetrieb mit Leserecht bleibt
            grund = "Notbetrieb mit Leserecht"
        self.nur_lesen = str(grund or "")
        db_verbindung.nur_lesen(self.con, bool(self.nur_lesen))

    # -------------------------------------------------------------- Schema
    def _anlegen(self):
        version = db_verbindung.schema_version(self.con)
        if version > SCHEMA_VERSION:
            raise RuntimeError(f"Die Datendatei {self.pfad} stammt von einer neueren Programmversion "
                               f"(Schema {version}). Bitte das Programm aktualisieren.")
        schema_sicherung = ""
        if 0 < version < SCHEMA_VERSION:    # Rückfall: Stand vor der Umstellung sichern
            schema_sicherung = self.sicherung(zusatz=f"vor_Schema_{SCHEMA_VERSION}")
        elif version > 0 and self.einstellung("maschinen_stand") != MASCHINEN_STAND:
            self.sicherung(zusatz="vor_Maschinen_T03_T11_LT7")
        elif version > 0 and self.einstellung("richtwerte_stand") != RICHTWERTE_STAND:
            self.sicherung(zusatz="vor_Richtwerte_Rohr")
        elif version > 0 and self.einstellung("fracht_nah_stand") != FRACHT_NAH_STAND and self._fracht_richtwerte_da():
            self.sicherung(zusatz="vor_Fracht_Nahbereich")
        with self.con:
            if 0 < version < 6:
                self._umbenennen()
            if 0 < version < 11:          # Schlüssel der Schneiddaten mit Kategorie und Schneidgas
                self.con.execute('DROP INDEX IF EXISTS "schneiddaten_schluessel"')
            for t in ALLE_TABELLEN:
                spalten = ", ".join(f'"{f.name}" {SQL_ART.get(f.art, "TEXT")}' for f in t.felder)
                self.con.execute(f'CREATE TABLE IF NOT EXISTS "{t.name}" (id INTEGER PRIMARY KEY, {spalten})')
            self.con.execute("CREATE TABLE IF NOT EXISTS einstellungen (name TEXT PRIMARY KEY, wert TEXT)")
            kopf = ", ".join(f'"{f.name}" {SQL_ART.get(f.art, "TEXT")}' for f in KOPF)
            gepackt = "TEXT" if db_verbindung.ist_sqlite(self.con) else "BYTEA"     # Schnittplan zlib-gepackt
            self.con.execute(f"CREATE TABLE IF NOT EXISTS angebote (id INTEGER PRIMARY KEY, {kopf}, angelegt TEXT, "
                             f"geaendert TEXT, ergebnis {gepackt}, optimiert_am TEXT)")
            self.con.execute("CREATE UNIQUE INDEX IF NOT EXISTS angebote_nummer ON angebote (nummer)")
            spalten = ", ".join(f'"{f.name}" {SQL_ART.get(f.art, "TEXT")}' for f in POSITIONEN.felder)
            self.con.execute("CREATE TABLE IF NOT EXISTS positionen (id INTEGER PRIMARY KEY, angebot_id INTEGER "
                             f"NOT NULL REFERENCES angebote(id) ON DELETE CASCADE, nr INTEGER, {spalten})")
            self.con.execute("CREATE INDEX IF NOT EXISTS positionen_angebot ON positionen (angebot_id, nr)")
            self.con.execute("CREATE TABLE IF NOT EXISTS step_protokoll (id INTEGER PRIMARY KEY, angebot_id INTEGER "
                             "NOT NULL REFERENCES angebote(id) ON DELETE CASCADE, zeile TEXT)")
            self.con.execute("CREATE TABLE IF NOT EXISTS netze (position_id INTEGER PRIMARY KEY REFERENCES "
                             "positionen(id) ON DELETE CASCADE, daten BLOB)")
            from . import preisverlauf      # MAT-008: Materialpreise als Zeitreihe (Schema 87)
            preisverlauf.einrichten(self.con)
            self.con.execute("CREATE TABLE IF NOT EXISTS fracht_kalkulationen (id INTEGER PRIMARY KEY, datum TEXT, "
                             "angebot_id INTEGER, bezeichnung TEXT, eingaben TEXT, ergebnis TEXT, gesamt REAL, "
                             "programm TEXT)")
            self.con.execute("CREATE TABLE IF NOT EXISTS staffeln (id INTEGER PRIMARY KEY, angebot_id INTEGER "
                             "NOT NULL REFERENCES angebote(id) ON DELETE CASCADE, nr INTEGER, schluessel TEXT, "
                             "menge INTEGER, bemerkung TEXT)")
            stufen_sp = ", ".join(f'"{f.name}" {SQL_ART.get(f.art, "TEXT")}' for f in EINSTELLUNG_FELDER + STUFE_VERWALTUNG)
            self.con.execute("CREATE TABLE IF NOT EXISTS staffel_stufen (id INTEGER PRIMARY KEY, angebot_id INTEGER "
                             f"NOT NULL REFERENCES angebote(id) ON DELETE CASCADE, nr INTEGER, {stufen_sp})")
            # Suche nach Angebot (Öffnen, Rückgängig, Abgleich, Löschen): ohne Index liest SQLite die ganze Tabelle,
            # bei 10.000 Angeboten je Angebot einige Millisekunden (Prüfung Datenbank bei vielen Angeboten 28.10.)
            for tabelle in ("staffeln", "staffel_stufen", "step_protokoll"):
                self.con.execute(f"CREATE INDEX IF NOT EXISTS {tabelle}_angebot ON {tabelle} (angebot_id)")
            # Wiederholteile (wiederholteile.laden): gleiche Abmessung und Länge, gleiche Artikelnummer
            self.con.execute("CREATE INDEX IF NOT EXISTS positionen_profil_laenge ON positionen (profil_id, laenge)")
            self.con.execute("CREATE INDEX IF NOT EXISTS positionen_artikel ON positionen (LOWER(TRIM(artikel)))")
            spalten_a = set(db_verbindung.spalten(self.con, "angebote"))
            if "staffelpreise" not in spalten_a:      # Datei aus Schema 2
                self.con.execute("ALTER TABLE angebote ADD COLUMN staffelpreise TEXT")
            if "nachkalkulation" not in spalten_a:    # Datei vor Schema 8
                self.con.execute("ALTER TABLE angebote ADD COLUMN nachkalkulation TEXT")
            if "zeitbasis" not in spalten_a:          # Datei vor Schema 13 (alte Angebote: ohne Snapshot)
                self.con.execute("ALTER TABLE angebote ADD COLUMN zeitbasis TEXT")
            if "preisbasis" not in spalten_a:         # Datei vor Schema 18 (alte Angebote: aktuelle Preise)
                self.con.execute("ALTER TABLE angebote ADD COLUMN preisbasis TEXT")
            if "laengenwahl" not in spalten_a:        # Datei vor Schema 23 (alle Gruppen mit der Angebotslänge)
                self.con.execute("ALTER TABLE angebote ADD COLUMN laengenwahl TEXT")
            if "vk_netto" not in spalten_a:           # Datei vor Schema 32 (leer, bis das Angebot geöffnet wird)
                self.con.execute("ALTER TABLE angebote ADD COLUMN vk_netto REAL")
                self.con.execute("ALTER TABLE angebote ADD COLUMN stand TEXT")
            if "vorgang" not in spalten_a:            # Datei vor Schema 35: mit Angebots-PDF = Verschickt
                self.con.execute("ALTER TABLE angebote ADD COLUMN vorgang TEXT")
                self.con.execute("ALTER TABLE angebote ADD COLUMN vk_am TEXT")
                self.con.execute("UPDATE angebote SET vorgang='Verschickt' WHERE preisbasis IS NOT NULL")
            if "versand" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN versand TEXT")
            if "staffel_bezug" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN staffel_bezug TEXT")   # vor Schema 113: leer
            if "naht_stangen" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN naht_stangen TEXT")    # vor Schema 40: leer
            if "radien" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN radien TEXT")          # vor Schema 54: leer
            if "rohrarten" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN rohrarten TEXT")       # vor Schema 71: leer
            if "zusatz" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN zusatz TEXT")          # vor Schema 73: leer
            if "ersetzt_durch" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN fassung_basis TEXT")   # vor Schema 52: leer
                self.con.execute("ALTER TABLE angebote ADD COLUMN ersetzt_durch TEXT")
            if "auftragsnr" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN auftragsnr TEXT")     # vor Schema 57: leer
                self.con.execute("ALTER TABLE angebote ADD COLUMN liefertermin TEXT")
            if "liefertermin_frei_haus" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN liefertermin_frei_haus TEXT")   # vor Schema 79: leer
            if "palettenschein" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN palettenschein TEXT")  # vor Schema 59: leer
            if "satz_daten" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN satz_daten TEXT")      # vor Schema 60: leer
            if "stangen_vorgabe" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN stangen_vorgabe TEXT")  # vor Schema 62: leer
            if "nesting" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN nesting TEXT")  # vor Schema 104: leer
            if "vk_gewinn" not in set(db_verbindung.spalten(self.con, "angebote")):
                self.con.execute("ALTER TABLE angebote ADD COLUMN vk_gewinn REAL")      # vor Schema 77: leer
            if "optimiert_erstmals" not in set(db_verbindung.spalten(self.con, "angebote")):
                # Löschschutz (Patrick 28.10.2026): erste Optimierung überhaupt bzw. von Hand; bleibt, auch wenn das
                # Ergebnis später verworfen wird. Bestand: aus 'optimiert_am' (automatisch oder von Hand ist
                # nicht bekannt, daher beides)
                self.con.execute("ALTER TABLE angebote ADD COLUMN optimiert_erstmals TEXT")
                self.con.execute("ALTER TABLE angebote ADD COLUMN optimiert_hand TEXT")
                self.con.execute("UPDATE angebote SET optimiert_erstmals=optimiert_am, optimiert_hand=optimiert_am "
                                 "WHERE optimiert_am IS NOT NULL")
            for tabelle, felder in [(t.name, t.felder) for t in ALLE_TABELLEN] + [("angebote", KOPF),
                                                                            ("positionen", POSITIONEN.felder),
                                                                            ("staffeln", STUFE_FELDER),
                                                                            ("staffel_stufen", EINSTELLUNG_FELDER + STUFE_VERWALTUNG)]:
                vorhanden = set(db_verbindung.spalten(self.con, tabelle))
                for f in felder:                       # neue Felder späterer Versionen
                    if f.name not in vorhanden:
                        self.con.execute(f'ALTER TABLE "{tabelle}" ADD COLUMN "{f.name}" {SQL_ART.get(f.art, "TEXT")}')
            # Kennung S1, S2 … der Stufe je Hauptangebot eindeutig (C-2026-005 P6-A, Schema 113); leer beliebig oft.
            # Ältere Dateien kennen keine vergebene Kennung; doppelte (nur von Hand möglich) bleiben bei der ersten Stufe.
            if 0 < version < 113:
                self.con.execute("UPDATE staffel_stufen SET kennung=NULL WHERE COALESCE(kennung, '') <> '' AND id NOT IN "
                                 "(SELECT MIN(id) FROM staffel_stufen WHERE COALESCE(kennung, '') <> '' "
                                 "GROUP BY angebot_id, kennung)")
            self.con.execute("CREATE UNIQUE INDEX IF NOT EXISTS staffel_stufen_kennung ON staffel_stufen "
                             "(angebot_id, kennung) WHERE kennung IS NOT NULL AND kennung <> ''")
            for t in ALLE_TABELLEN:                    # nach den neuen Spalten: Schlüssel können sie enthalten
                if not t.schluessel:
                    continue
                # leere Felder im Schlüssel (Schneiddaten: Werkstoff-ID oder Kategorie) zählen als gleich
                if db_verbindung.ist_sqlite(self.con):
                    schl = ", ".join(f'"{s}"' if t.feld(s).pflicht else f"""COALESCE("{s}", '')""" for s in t.schluessel)
                    self.con.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS "{t.name}_schluessel" ON "{t.name}" ({schl})')
                else:                                  # PostgreSQL: leere Felder gleich über NULLS NOT DISTINCT
                    schl = ", ".join(f'"{s}"' for s in t.schluessel)
                    self.con.execute(f'CREATE UNIQUE INDEX IF NOT EXISTS "{t.name}_schluessel" ON "{t.name}" ({schl}) '
                                     "NULLS NOT DISTINCT")
            if 0 < version < 5 and not self.anzahl("zusatzarbeiten"):
                namen = [f.name for f in TABELLE["zusatzarbeiten"].felder]
                self.con.executemany(f'INSERT INTO zusatzarbeiten ({", ".join(namen)}) VALUES ({", ".join("?" * len(namen))})',
                                     [[z[n] for n in namen] for z in beispiel_zusatzarbeiten()])
            if 0 < version < 11:
                self._werkstoffe_ergaenzen()
            if version < 87 and not self.con.execute("SELECT COUNT(*) FROM materialgruppen").fetchone()[0]:
                self.con.executemany("INSERT INTO materialgruppen (name) VALUES (?)",
                                     [(n,) for n in zukauf.MATERIALGRUPPEN_VORGABE])
            if 0 < version < 19:
                self._profilformen_ergaenzen()      # Schema 12: U, C, L, Flachstahl; Schema 19: I-/H-Träger, T-Profil
            if 0 < version < 22:
                self._wand_max_ergaenzen()
            if 0 < version < 28:
                self.con.execute("UPDATE maschinen SET min_stange=2500 WHERE min_stange IS NULL")
            if 0 < version < 29:
                self.con.execute("UPDATE maschinen SET kontur_klein_wand=3, kontur_mittel_wand=8 "
                                 "WHERE kontur_klein_wand IS NULL AND kontur_mittel_wand IS NULL")
            if 0 < version < 38:
                self._stangenwechsel_sn()
            if 0 < version < 39:
                self.con.execute("UPDATE maschinen SET d3=?, schwenk_min=?, schwenk_max=?, greif_3d=?, zeit_3d=?, "
                                 "faktor_3d=? WHERE d3 IS NULL", MASCHINE_3D)
            if 0 < version < 41:
                self._programmierung_zeit()
            if 0 < version < 115:
                self._gewinde_zeiten_ergaenzen()
            if 0 < version < 114 and not self.anzahl("materialvorbereitung"):
                # Paket D: Schätzwerte der Materialvorbereitung; wirken erst mit Verpackung im Materialstamm
                self._einfuegen("materialvorbereitung", beispiel_materialvorbereitung())
            if 0 < version < 13:
                if not self.anzahl("stundensaetze"):
                    self._einfuegen("stundensaetze", beispiel_stundensaetze())
                if not self.anzahl("arbeitsschritte"):
                    self._einfuegen("arbeitsschritte", beispiel_arbeitsschritte())
            self.con.execute("CREATE INDEX IF NOT EXISTS zukauf_bezug_artikel ON zukauf_bezug (artikel_id)")
            if version < 17 and not self.anzahl("zukauf_kategorien"):    # neue Datei oder vor Schema 17
                self.con.executemany("INSERT INTO zukauf_kategorien (name, aktiv) VALUES (?, 'ja')",
                                     [(n,) for n in zukauf.KATEGORIEN_START])
            if "stufe_id" not in set(db_verbindung.spalten(self.con, "staffeln")):
                self.con.execute("ALTER TABLE staffeln ADD COLUMN stufe_id INTEGER")
            if 0 < version < 36:
                self._stufen_bilden()
            if 0 < version < 37:
                for t in ("blech_werkstoffe", "blechlaser"):
                    if not self.anzahl(t):
                        self._einfuegen(t, beispieldaten()[t])
            if 0 < version < 47 and not self.anzahl("blech_kfaktoren"):
                self._einfuegen("blech_kfaktoren", beispieldaten()["blech_kfaktoren"])
            if 0 < version < 48 and not self.anzahl("pruefregeln"):
                self._einfuegen("pruefregeln", beispieldaten()["pruefregeln"])
            if 0 < version < 65 and not self.anzahl("arbeitsgang_regeln"):     # P1-4: Beispielregeln
                self._einfuegen("arbeitsgang_regeln", beispieldaten()["arbeitsgang_regeln"])
            if version > 0 and self.einstellung("maschinen_stand") != MASCHINEN_STAND:
                self._maschinen_anpassen()
            if version > 0 and self.einstellung("gravur_stand") != GRAVUR_STAND:
                self._gravur_anpassen()
            if version > 0 and self.einstellung("richtwerte_stand") != RICHTWERTE_STAND:
                self._richtwerte_anpassen()
            if version > 0 and self.einstellung("zuschlaege_stand") != ZUSCHLAEGE_STAND:
                for n in ("zuschlag_material", "zuschlag_fertigung"):
                    self._einstellung_schreiben(n, 0)
                self._einstellung_schreiben("zuschlaege_stand", ZUSCHLAEGE_STAND)
            if version > 0 and self.einstellung("ecke_stand") != ECKE_STAND:
                self._ecke_anpassen()
            if version > 0 and self.einstellung("zeitlimit_stand") != ZEITLIMIT_STAND:
                if self.einstellung("step_zeitlimit") == 120:       # alte Vorgabe, nicht von Hand geändert
                    self._einstellung_schreiben("step_zeitlimit", 600)
                self._einstellung_schreiben("zeitlimit_stand", ZEITLIMIT_STAND)
            if version > 0 and self.einstellung("pauschale_stand") != PAUSCHALE_STAND:
                self._einstellung_schreiben("pauschale_abmessung", 0)
                self._einstellung_schreiben("pauschale_stand", PAUSCHALE_STAND)
            if version > 0 and self.einstellung("bohr_zusatz_stand") != BOHR_ZUSATZ_STAND:
                self._bohr_zusatz_ergaenzen()
            if version > 0 and self.einstellung("schweissen_stand") != SCHWEISSEN_STAND:
                self._schweissen_ergaenzen()
            if version > 0 and self.einstellung("biegerohr_stand") != BIEGEROHR_STAND:
                self._biegerohr_ergaenzen()
            if version > 0 and self.einstellung("knick_stand") != KNICK_STAND:
                self._knick_ergaenzen()
            if version > 0 and self.einstellung("steck_stand") != STECK_STAND:
                self._steck_ergaenzen()
            if version > 0 and self.einstellung("werkstoffe_stand") != WERKSTOFFE_STAND:
                self._werkstoffe_rohrlaser()
            if version > 0 and self.einstellung("erp_werkstoffe_stand") != ERP_WERKSTOFFE_STAND:
                self._werkstoffe_erp()
            if version > 0 and self.einstellung("voll_stand") != VOLL_STAND:
                self._voll_ergaenzen()
            if version > 0 and self.einstellung("drehfraes_stand") != DREHFRAES_STAND:
                self._drehfraes_ergaenzen()
            if version > 0 and self.einstellung("stege_stand") != STEGE_STAND:
                self._stege_ergaenzen()
            if version > 0 and self.einstellung("strahlen_stand") != STRAHLEN_STAND:
                self._strahlen_ergaenzen()
            if version > 0 and self.einstellung("angebotsregeln_stand") != ANGEBOTSREGELN_STAND:
                self._angebotsregeln_ergaenzen()
            if version > 0 and self.einstellung("fracht_nah_stand") != FRACHT_NAH_STAND:
                self._fracht_nahbereich()
            if version > 0 and self.einstellung("packpreis_stand") != PACKPREIS_STAND:
                self._packpreis_ergaenzen()
            if version > 0 and self.einstellung("erkennung_stand") != ERKENNUNG_STAND:
                self._erkennung_ergaenzen()
            if version > 0 and self.einstellung("rohrlaser_zusatz_stand") != ROHRLASER_ZUSATZ_STAND:
                self._rohrlaser_zusatz_ergaenzen()
            if 0 < version < 67 and db_verbindung.ist_sqlite(self.con):   # Schnittpläne packen (danach VACUUM)
                self.con.executemany("UPDATE angebote SET ergebnis=? WHERE id=?",
                                     [(ergebnis_packen(t), i) for i, t in self.con.execute(
                                         "SELECT id, ergebnis FROM angebote WHERE typeof(ergebnis)='text'")])
            teilen.einrichten(self.con)
            lager.einrichten(self.con)
            erp_preise.einrichten(self.con)
            fertigung.einrichten(self.con)
            etiketten.einrichten(self.con)
            reklamation.einrichten(self.con)
            angebot_papierkorb.einrichten(self.con)
            automatik.einrichten(self.con)
            auftraege.einrichten(self.con)
            rahmenauftrag.einrichten(self.con)
            onlinepreise.einrichten(self.con)
            produktion_lst.einrichten(self.con)        # Lernsystem L1: Produktionsdaten aus TRUMPF-LST
            ki_protokoll.einrichten(self.con)
            material_import.einrichten(self.con)       # ERP-Materialimport: Läufe und Posten (Rückgängig)
            for t in kunden_daten.TABELLEN:          # Kundenverwaltung: Suche je Kunde
                self.con.execute(f'CREATE INDEX IF NOT EXISTS "{t.name}_kunde" ON "{t.name}" (kundennr)')
            kunden_daten.migrieren(self)            # einmalig: PLZ/Ort, Status, Ansprechpartner aus den Altdaten
            self.con.execute("CREATE INDEX IF NOT EXISTS austausch_ereignisse_datei ON austausch_ereignisse (datei)")
            zugang_daten.einrichten(self.con)          # Zugangssystem Paket B: Tabellen zg_*
            if version < zugang_daten.SCHEMA:          # einmalig: Bericht der Übernahme (Sicherung siehe oben)
                zugang_daten.migrieren(self, version, sicherung=schema_sicherung)
            db_verbindung.schema_version_setzen(self.con, SCHEMA_VERSION)
        if 0 < version < 67:                  # gepackte Schnittpläne: freien Platz an das System zurückgeben
            self.con.execute("VACUUM")
        if db_verbindung.ist_sqlite(self.con):     # PostgreSQL prüft Fremdschlüssel immer
            self.con.execute("PRAGMA foreign_keys=ON")
        self._stand_einrichten()

    def _materialstamm_ergaenzen(self):
        """Einmalig (Materialdatenbank 23.11.2026): vorhandene Kombinationen Profil × Werkstoff in den Materialstamm,
        damit nach dem Update nichts fehlt. Im Lesemodus nicht; ein Fehler bricht das Öffnen nie ab."""
        from . import material_stamm
        if getattr(self, "nur_lesen", False) or self.einstellung("materialstamm_stand") == material_stamm.STAND:
            return
        # die Übernahme ist keine Änderung von Hand: Herkunft/Stand der Stammdaten bleiben (Beispieldaten bleiben
        # Beispieldaten, sonst ersetzt das nächste Update z. B. die Beispiel-Schneiddaten nicht mehr)
        merker = {n: self.einstellung(n) for n in ("stammdaten_herkunft", "stammdaten_stand")}
        try:
            material_stamm.ergaenzen(self)
            self.einstellung_setzen("materialstamm_stand", material_stamm.STAND)
        except Exception:       # noqa: BLE001
            from . import protokoll
            protokoll.warnung("Materialstamm: Übernahme aus dem Bestand nicht möglich")
        finally:
            if any(self.einstellung(n) != w for n, w in merker.items()):
                with self.con:
                    for n, w in merker.items():
                        self._einstellung_schreiben(n, w)

    def _erp_sondergueten_reparieren(self):
        """Einmalig (24.11.2026): von 0.9.459 bis 0.9.462 falsch gemerkte EK-Zuordnungen „S355 EN 10219“ ->
        S355J2WH (Corten) vergessen, damit sie neu erkannt werden (erp_anlegen.sondergueten_reparieren). Im
        Lesemodus nicht; ein Fehler bricht das Öffnen nie ab."""
        from . import erp_anlegen
        if getattr(self, "nur_lesen", False) or \
                self.einstellung("erp_sonderguete_stand") == erp_anlegen.SONDERGUETE_STAND:
            return
        try:
            n = erp_anlegen.sondergueten_reparieren(self)
            self.einstellung_setzen("erp_sonderguete_stand", erp_anlegen.SONDERGUETE_STAND)
            if n:
                from . import protokoll
                protokoll.info(f"ERP-EK: {n} Zuordnungen auf eine Sondergüte (z. B. S355J2WH) vergessen, "
                               "sie werden neu erkannt")
        except Exception:       # noqa: BLE001
            from . import protokoll
            protokoll.warnung("ERP-EK: Reparatur der Sondergüte-Zuordnungen nicht möglich")

    # Tabellen eines Angebots; alle anderen sind Stammdaten (auch Einstellungen, Kunden, Fracht) und zählen für den
    # Zwischenspeicher von kontext() und tabellen() (Plan C2)
    ANGEBOTS_TABELLEN = ("angebote", "positionen", "step_protokoll", "netze", "fracht_kalkulationen", "staffeln",
                         "staffel_stufen", "teilen_basis", teilen.PROTOKOLL, teilen.HERKUNFT, teilen.GEAENDERT,
                         aenderungsverlauf.TABELLE, aenderungsverlauf.STAND) + lager.TABELLEN \
        + fertigung.TABELLEN + etiketten.TABELLEN + reklamation.TABELLEN + auftraege.TABELLEN \
        + rahmenauftrag.TABELLEN + angebot_papierkorb.TABELLEN

    # Versionsnummer je Zeile (zeilen_version) für diese Tabellen und alle Stammdaten-Tabellen (ALLE_TABELLE).
    # Desktop Next Generation M2.2 (26.12.2026): dazu die übrigen Fachtabellen, die Mitarbeiter ändern
    VERSION_TABELLEN = ("angebote", "positionen", "staffel_stufen", "staffeln", "reklamationen", "automatik",
                        "lager_bestand", "lager_meldebestand", "lager_reservierung", "normteil_familie",
                        "normteil_variante", "normteil_alias", "normteil_referenz")
    # Tabellen ohne Versionsnummer und warum (tests/test_versionen_m2.py: jede Tabelle steht in genau einer Liste;
    # eine neue Tabelle muss hier oder bei den versionierten eingeordnet werden)
    PROTOKOLL, ZAEHLER, SCHLUESSEL, EREIGNIS, ABLEITUNG = (
        "Protokoll: nur anfügen, nie ändern", "Zähler/Verwaltung des Programms", "ohne Spalte id (Schlüssel statt id)",
        "Ereignisse: Stand entsteht aus der Folge der Ereignisse", "abgeleitet/Zwischenspeicher, neu berechenbar")
    OHNE_VERSION = {
        "angebot_aenderungen": ZAEHLER, "stammdaten_stand": ZAEHLER, "zeilen_version": ZAEHLER,
        "schema_stand": ZAEHLER, "teilen_geaendert": ZAEHLER, "zg_konto_stand": ZAEHLER, "zg_installation": ZAEHLER,
        "zg_migration": ZAEHLER, "zg_arbeitsplaetze": ZAEHLER, "zg_sitzungen": ZAEHLER,
        "zg_anmeldeversuche": PROTOKOLL, "zg_protokoll": PROTOKOLL, "step_protokoll": PROTOKOLL,
        "preis_verlauf": PROTOKOLL, "normteil_verlauf": PROTOKOLL, "teilen_verlauf": PROTOKOLL,
        "teilen_aenderungen": PROTOKOLL, "lager_buchungen": PROTOKOLL, "online_abrufe": PROTOKOLL,
        "ki_aktionen": PROTOKOLL, "ki_empfehlungen": PROTOKOLL, "rueckmeldungen": PROTOKOLL,
        "angebote_papierkorb": PROTOKOLL, "erp_kaeufe": PROTOKOLL, "material_importe": PROTOKOLL,
        "material_import_posten": PROTOKOLL, "lst_dateien": PROTOKOLL, "lst_teile": PROTOKOLL,
        "auftrag_ereignisse": EREIGNIS, "auftrag_status": EREIGNIS, "rahmen_ereignisse": EREIGNIS,
        "auftrag_kopf": EREIGNIS, "auftrag_positionen": EREIGNIS, "auftrag_angebote": EREIGNIS,
        "rahmen_kopf": EREIGNIS, "einstellungen": SCHLUESSEL, "erp_zuordnung": SCHLUESSEL,
        "lager_auftraege": SCHLUESSEL, "netze": ABLEITUNG, "fracht_kalkulationen": ABLEITUNG,
        "teilen_basis": ABLEITUNG, "teilen_herkunft": ABLEITUNG, "teilen_schnappschuss": ABLEITUNG,
    }

    def _stand_einrichten(self):
        """Änderungszähler der Stammdaten: TEMP-Trigger (nur diese Verbindung, nicht in der Datei) zählen jedes
        Einfügen, Ändern und Löschen in einer Stammdaten-Tabelle, gleich über welchen Weg (auch db.con direkt,
        Abgleich, Import). Schreiben anderer Programme in die Datei zeigt PRAGMA data_version. Nach dem Anlegen oder
        Wiederherstellen neu eingerichtet und einmal erhöht."""
        self._zwischen = {}
        self._einst_merk = None
        # SQLite: TEMP (nur diese Verbindung); PostgreSQL kennt keine TEMP-Trigger, dort zählen feste Tabellen und
        # Trigger die Änderungen aller Verbindungen (Schreiben anderer zeigt zusätzlich aenderungsstand())
        sqlite = db_verbindung.ist_sqlite(self.con)
        tmp, temp = ("temp.", "TEMP ") if sqlite else ("", "")
        self._stand_schema = tmp
        self.con.execute(f"CREATE {temp}TABLE IF NOT EXISTS stammdaten_stand (n INTEGER)")
        if self.con.execute(f"SELECT COUNT(*) FROM {tmp}stammdaten_stand").fetchone()[0] == 0:
            self.con.execute(f"INSERT INTO {tmp}stammdaten_stand VALUES (0)")
        self.con.execute(f"CREATE {temp}TABLE IF NOT EXISTS angebot_aenderungen (angebot_id INTEGER PRIMARY KEY, "
                         "n INTEGER)")
        self.con.execute(f"CREATE {temp}TABLE IF NOT EXISTS {VERSIONEN} (tabelle TEXT NOT NULL, zeilen_id INTEGER "
                         "NOT NULL, version INTEGER NOT NULL, PRIMARY KEY (tabelle, zeilen_id))")
        eigene = {"stammdaten_stand", "angebot_aenderungen", VERSIONEN}
        # server_…: Anwesenheit, Reservierungen, Nummern, Protokoll des Serverbetriebs sind keine Stammdaten (sonst
        # zählte jeder Puls eines Arbeitsplatzes als Stammdaten-Änderung für alle)
        tabellen = [t for t in db_verbindung.tabellen(self.con) if t not in self.ANGEBOTS_TABELLEN and t not in eigene
                    and not t.startswith("server_")]
        for t in tabellen:
            for art in ("INSERT", "UPDATE", "DELETE"):
                db_trigger.trigger(self.con, f"stand_{t}_{art.lower()}", t, art,
                                   ["UPDATE stammdaten_stand SET n = n + 1"], temp=True, funktion="stand_zaehlen")
        if not sqlite and self._darf_struktur_aendern():
            # Performance-Audit 29.11.2026 (P-03): teilen_geaendert merkt je Angebot, was neu gepackt wird, und ist
            # keine Stammdatenänderung. Zählte es mit, verwarf jedes neue Angebot an einem Platz die Zwischenspeicher
            # aller Plätze (Kalkulationsbasis neu laden) und alle stritten um die eine Zeile stammdaten_stand.
            for t in self.ANGEBOTS_TABELLEN:
                for art in ("insert", "update", "delete"):
                    db_trigger.loeschen(self.con, f"stand_{t}_{art}", t)
        self.con.execute(f"UPDATE {tmp}stammdaten_stand SET n = n + 1")
        # Änderungszähler je Angebot (Prüfung „Programm langsam“ 04.11.2026): Angebote und Positionen, damit die
        # Wiederholteil-Suche nur neu rechnet, wenn sich ANDERE Angebote geändert haben (angebote_stand)
        for t, spalte in (("angebote", "id"), ("positionen", "angebot_id")):
            for art, zeile in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
                db_trigger.trigger(
                    self.con, f"stand_angebot_{t}_{art.lower()}", t, art,
                    [f"INSERT INTO angebot_aenderungen VALUES ({zeile}.{spalte}, 0) ON CONFLICT DO NOTHING",
                     f"UPDATE angebot_aenderungen SET n = n + 1 WHERE angebot_id = {zeile}.{spalte}"], temp=True)
        # Versionsnummer je Zeile (Schritt 3 „Versionsnummern gegen Überschreiben“): jede Änderung einer Zeile über
        # jeden Weg (Eingabe, Abgleich, Import, Neuberechnung) erhöht sie; gelöschte Zeilen verlieren ihren Eintrag
        vorhanden = set(db_verbindung.tabellen(self.con))
        # Serverbetrieb: ein Mitarbeiter-Login darf keine Trigger anlegen (rl_ddl_schutz). Vorhandene bleiben; fehlt
        # einer (neue Programmversion vor dem Verwalter gestartet), legt ihn der nächste Start des Verwalters an
        darf = sqlite or self._darf_struktur_aendern()
        for t in self.VERSION_TABELLEN + tuple(x for x in ALLE_TABELLE if x not in self.VERSION_TABELLEN):
            if t not in vorhanden or not (darf or db_trigger.vorhanden(self.con, f"zv_{t}_update", t)):
                continue
            db_trigger.trigger(
                self.con, f"zv_{t}_update", t, "UPDATE",
                [f"INSERT INTO {VERSIONEN} VALUES ('{t}', OLD.id, 0) ON CONFLICT DO NOTHING",
                 f"UPDATE {VERSIONEN} SET version = version + 1 WHERE tabelle = '{t}' AND zeilen_id = OLD.id"],
                temp=True)
            db_trigger.trigger(self.con, f"zv_{t}_delete", t, "DELETE",
                               [f"DELETE FROM {VERSIONEN} WHERE tabelle = '{t}' AND zeilen_id = OLD.id"], temp=True)
        self.con.execute(f"INSERT INTO {tmp}angebot_aenderungen VALUES (-1, 0) ON CONFLICT DO NOTHING")
        self.con.execute(f"UPDATE {tmp}angebot_aenderungen SET n = n + 1 WHERE angebot_id = -1")
        self.con.commit()

    def _darf_struktur_aendern(self):
        """PostgreSQL: darf diese Verbindung Trigger löschen? Am zentralen Server nur Verwalter (Ereignis-Trigger
        rl_ddl_schutz, Systemaudit SA-01); am eigenen PC das Programmkonto immer."""
        r = self.con.execute(
            "SELECT session_user NOT LIKE 'rl\\_%' OR EXISTS (SELECT 1 FROM pg_roles r WHERE r.rolname = "
            "'rohrlaser_verwalter' AND pg_has_role(session_user, r.oid, 'MEMBER'))").fetchone()
        return bool(r and r[0])

    @liest
    def version(self, tabelle, zeilen_id):
        """Versionsnummer einer Zeile (0 = seit dem Anlegen unverändert). Wer eine Zeile anzeigt, merkt sie sich und
        gibt sie beim Ändern mit (aendern/angebot_aendern/position_aendern version=…)."""
        r = self.con.execute(f"SELECT version FROM {self._stand_schema}{VERSIONEN} WHERE tabelle=? AND zeilen_id=?",
                             (tabelle, zeilen_id)).fetchone()
        return r[0] if r else 0

    @liest
    def versionen(self, tabelle, ids=None):
        """{Zeilen-ID: Versionsnummer} für eine ganze Liste (beim Laden einer Tabelle); fehlende IDs = 0."""
        sql, werte = f"SELECT zeilen_id, version FROM {self._stand_schema}{VERSIONEN} WHERE tabelle=?", [tabelle]
        if ids is not None:
            ids = list(ids)
            if not ids:
                return {}
            sql += f" AND zeilen_id IN ({', '.join('?' * len(ids))})"
            werte += ids
        alle = {r[0]: r[1] for r in self.con.execute(sql, werte).fetchall()}
        return alle if ids is None else {i: alle.get(i, 0) for i in ids}

    @liest
    def positions_versionen(self, angebot_id):
        """{Positions-ID: Versionsnummer} aller Positionen eines Angebots (vor den Positionen lesen)."""
        return {r[0]: r[1] for r in self.con.execute(
            f"SELECT v.zeilen_id, v.version FROM {self._stand_schema}{VERSIONEN} v JOIN positionen p ON p.id = "
            "v.zeilen_id WHERE v.tabelle = 'positionen' AND p.angebot_id = ?", (angebot_id,)).fetchall()}

    @liest
    def zeile_pruefen(self, tabelle, zeilen_id, version, was="Der Eintrag"):
        """Optimistische Sperre für eine ganze Zeile (M2.2, Tabellen mit eigener Speicherfunktion wie reklamationen):
        in der Transaktion des Speicherns aufrufen. version None = keine Prüfung. PostgreSQL sperrt die Zeile bis zum
        Ende der Transaktion. Gelöscht oder Version weiter: AenderungsKonflikt, nichts geschrieben."""
        if version is None:
            return
        sperre = "" if db_verbindung.ist_sqlite(self.con) else " FOR UPDATE"
        if self.con.execute(f'SELECT id FROM "{tabelle}" WHERE id=?{sperre}', (zeilen_id,)).fetchone() is None:
            raise AenderungsKonflikt(tabelle, zeilen_id, was, None, None, geloescht=True)
        if self.version(tabelle, zeilen_id) != version:
            raise AenderungsKonflikt(tabelle, zeilen_id, was, "neuer Stand eines Kollegen", "nicht gespeichert")

    def _konflikt_pruefen(self, tabelle, zeilen_id, feld, wert, version, erwartet):
        """Optimistische Sperre vor dem Ändern eines Felds, in der Transaktion des Änderns (PostgreSQL: Zeile bis
        zum Ende gesperrt). Ohne version und erwartet: keine Prüfung (wie bisher). Hat sich die Version nicht
        geändert, ist alles gut; sonst zählt nur DIESES Feld: steht noch der erwartete (angezeigte) Wert oder schon
        die Eingabe darin, haben andere nur andere Felder geändert. Sonst AenderungsKonflikt, nichts geschrieben."""
        if version is None and erwartet is _OHNE:
            return
        sperre = "" if db_verbindung.ist_sqlite(self.con) else " FOR UPDATE"
        r = self.con.execute(f'SELECT "{feld}" FROM "{tabelle}" WHERE id=?{sperre}', (zeilen_id,)).fetchone()
        if r is None:
            raise AenderungsKonflikt(tabelle, zeilen_id, feld, None, wert, geloescht=True)
        if version is not None and self.version(tabelle, zeilen_id) == version:
            return
        if _gleich(r[0], wert) or (erwartet is not _OHNE and _gleich(r[0], erwartet)):
            return
        raise AenderungsKonflikt(tabelle, zeilen_id, feld, r[0], wert)

    @liest
    def stammdaten_stand(self):
        """Ändert sich, sobald sich Stammdaten ändern (Zähler der Trigger, Schreiben anderer Verbindungen)."""
        n = self.con.execute(f"SELECT n FROM {self._stand_schema}stammdaten_stand").fetchone()[0]
        if not self._stand_schema:          # PostgreSQL: der Zähler erfasst schon alle Verbindungen
            return n, 0
        return n, db_verbindung.aenderungsstand(self.con)

    @liest
    def angebote_stand(self, ohne_id=None):
        """Ändert sich, sobald sich ein Angebot oder eine Position eines Angebots außer ohne_id ändert (über diese
        Verbindung, auch Abgleich und Import) oder eine andere Verbindung in die Datei schreibt."""
        n = self.con.execute(f"SELECT COALESCE(SUM(n), 0) FROM {self._stand_schema}angebot_aenderungen "
                             "WHERE angebot_id IS NOT ?",
                             (ohne_id,)).fetchone()[0]
        if not self._stand_schema:          # PostgreSQL: der Zähler erfasst schon alle Verbindungen
            return n, 0
        return n, db_verbindung.aenderungsstand(self.con)

    def _zwischengespeichert(self, name, bauen):
        """Ergebnis von bauen() je Stammdaten-Stand merken. Die Aufrufer ändern das Ergebnis nicht (geprüft mit
        ROHRLASER_ZWISCHEN_PRUEFEN=1: dann wird jeder Treffer mit einem frisch gebauten Ergebnis verglichen)."""
        stand = self.stammdaten_stand()
        treffer = self._zwischen.get(name)
        if treffer and treffer[0] == stand:
            if os.environ.get("ROHRLASER_ZWISCHEN_PRUEFEN") and treffer[1] != bauen():
                raise AssertionError(f"Zwischenspeicher {name}: Ergebnis wurde von einem Aufrufer verändert")
            return treffer[1]
        wert = bauen()
        self._zwischen[name] = (stand, wert)
        return wert

    def _bohr_zusatz_ergaenzen(self):
        """Einmalig: Zusatzarbeiten Senken, Flowdrill und Bohren anlegen, wenn es sie (dem Namen nach) noch nicht gibt
        ('Bohrungen prüfen' trägt sie nach dem Bestätigen ein). Stand 2026-10-22 hatte sie als Zeit × Stundensatz:
        unverändert übernommene werden Festpreis € je Stück (Patrick 22.10.2026: keine Zeiten). Gewinde ohne Preis
        bekommen Zeit × Stundensatz der ersten Maschine als Preis je Stück."""
        for z in bohr_zusatzarbeiten():
            self.con.execute("UPDATE zusatzarbeiten SET preis=?, zeit=NULL, zeit_einheit=NULL, satz_id=NULL, satz=NULL "
                             "WHERE name=? AND preis IS NULL AND zeit IS NOT NULL AND bemerkung=?",
                             (z["preis"], z["name"], z["bemerkung"]))
        self._einfuegen("zusatzarbeiten", bohr_zusatzarbeiten(), ergaenzen=True)
        satz = self.con.execute("SELECT stundensatz FROM maschinen WHERE stundensatz IS NOT NULL ORDER BY id").fetchone()
        if satz:
            self.con.execute("UPDATE gewinde SET preis=ROUND(CAST(zeit / 3600.0 * ? AS NUMERIC), 2) "
                             "WHERE preis IS NULL AND zeit > 0",
                             (satz[0],))
        self._einstellung_schreiben("bohr_zusatz_stand", BOHR_ZUSATZ_STAND)

    def _schweissen_ergaenzen(self):
        """Einmalig: Stundensatz 'Schweißen' (75 €/h) und Zusatzarbeit 'Schweißen' (Abrechnung €/h, Sekunden je Teil
        im Angebot) anlegen, wenn es sie (dem Namen nach) noch nicht gibt (Patrick 23.10.2026)."""
        self._einfuegen("stundensaetze", [z for z in beispiel_stundensaetze() if z["satz_id"] == SATZ_SCHWEISSEN],
                        ergaenzen=True)
        self._einfuegen("zusatzarbeiten", schweiss_zusatzarbeiten(), ergaenzen=True)
        self._einstellung_schreiben("schweissen_stand", SCHWEISSEN_STAND)

    def _biegerohr_ergaenzen(self):
        """Einmalig: Zusatzarbeit 'Biegen' (€ je Biegung) und die Prüfregeln für Biegerohre anlegen, wenn es sie (dem
        Namen nach) noch nicht gibt (Plan S9). Eine Datei ohne Prüfregeln (vor Schema 48) bekommt sie mit allen
        Vorgaben schon oben."""
        from . import dfm
        self._einfuegen("zusatzarbeiten", biege_zusatzarbeiten(), ergaenzen=True)
        if self.anzahl("pruefregeln"):
            neu = [z for z in beispieldaten()["pruefregeln"] if z.get("regel") in (dfm.BIEGEZONE, dfm.GERADE_KURZ)]
            self._einfuegen("pruefregeln", neu, ergaenzen=True)
        self._einstellung_schreiben("biegerohr_stand", BIEGEROHR_STAND)

    def _werkstoffe_rohrlaser(self):
        """Einmalig (Patrick 24.10.2026, „3a“): fehlende Beispielwerkstoffe ergänzen (vorhandene Werkstoff-IDs bleiben
        unverändert); die alten Beispielwerkstoffe bekommen ihre Lasereigenschaften nur, wo alle neuen Spalten leer
        sind. Kategorie Buntmetall: in eine gespeicherte Kategorienliste eintragen, ihre Richtwerte für die
        vorhandenen Faser-Maschinen ergänzen (vorhandene Schneiddaten-Zeilen bleiben)."""
        neu = beispieldaten()
        felder = ("rohrart", "gas_vorgabe", "vorschub_faktor", "laser", "laser_hinweis")
        vorlage = {z["werkstoff_id"]: z for z in neu["werkstoffe"]}
        for wid in ALTE_BEISPIEL_WERKSTOFFE:
            self.con.execute(f'UPDATE werkstoffe SET {", ".join(f + "=?" for f in felder)} WHERE werkstoff_id=? AND '
                             + " AND ".join(f"{f} IS NULL" for f in felder),
                             [vorlage[wid][f] for f in felder] + [wid])
        self._einfuegen("werkstoffe", neu["werkstoffe"], ergaenzen=True)
        gespeichert = self.con.execute("SELECT wert FROM einstellungen WHERE name='kategorien'").fetchone()
        if gespeichert:
            liste = [s.strip() for s in str(json.loads(gespeichert[0]) or "").splitlines() if s.strip()]
            if "Buntmetall" not in liste:
                self._einstellung_schreiben("kategorien", "\n".join(liste + ["Buntmetall"]))
        maschinen = {z["maschinen_id"] for z in self.zeilen("maschinen")}
        self._einfuegen("schneiddaten", [z for z in neu["schneiddaten"] if z["kategorie"] == "Buntmetall"
                                         and z["maschinen_id"] in maschinen], ergaenzen=True)
        self._einstellung_schreiben("werkstoffe_stand", WERKSTOFFE_STAND)

    def _werkstoffe_erp(self):
        """Einmalig (Patrick 20.11.2026): S235 EN 10210 gibt es nicht. Verweise darauf (Preise, Lieferlängen,
        Schneiddaten, Positionen, ERP-Zuordnungen …) gehen auf S235 EN 10219; gibt es dort schon dieselbe Zeile, fällt
        die alte weg. Danach fehlende Beispielwerkstoffe aus Patricks ERP-Export ergänzen (S275, S195T, P235TR2)."""
        for alt, neu in GIBT_ES_NICHT.items():
            if not self.con.execute("SELECT COUNT(*) FROM werkstoffe WHERE werkstoff_id=?", (alt,)).fetchone()[0]:
                continue
            tabellen = [(t.name, t.schluessel) for t in ALLE_TABELLEN if t.name != "werkstoffe"
                        and any(f.name == "werkstoff_id" for f in t.felder)] + [("positionen", ())]
            if "erp_zuordnung" in set(db_verbindung.tabellen(self.con)):
                tabellen.append(("erp_zuordnung", ()))
            for name, schl in tabellen:
                if "werkstoff_id" in (schl or ()):
                    andere = [k for k in schl if k != "werkstoff_id"]
                    gleich = " AND ".join(f'n."{k}" IS NOT DISTINCT FROM a."{k}"' for k in andere)
                    self.con.execute(f'DELETE FROM "{name}" WHERE id IN (SELECT a.id FROM "{name}" a JOIN "{name}" n '
                                     f'ON n.werkstoff_id=? {("AND " + gleich) if gleich else ""} '
                                     'WHERE a.werkstoff_id=?)', (neu, alt))
                self.con.execute(f'UPDATE "{name}" SET werkstoff_id=? WHERE werkstoff_id=?', (neu, alt))
            self.con.execute("DELETE FROM werkstoffe WHERE werkstoff_id=?", (alt,))
        self._einfuegen("werkstoffe", [z for z in beispieldaten()["werkstoffe"]
                                       if z["werkstoff_id"] in ERP_BEISPIEL_WERKSTOFFE], ergaenzen=True)
        self._einstellung_schreiben("erp_werkstoffe_stand", ERP_WERKSTOFFE_STAND)

    def _voll_ergaenzen(self):
        """Einmalig: Zusatzarbeit 'Sägen' (€ je Schnitt) und die Zukauf-Kategorie 'Vollmaterial' anlegen, wenn es sie
        (dem Namen nach) noch nicht gibt (Plan Vollmaterial, Patrick 25.10.2026)."""
        self._einfuegen("zusatzarbeiten", saege_zusatzarbeiten(), ergaenzen=True)
        self.con.execute("INSERT OR IGNORE INTO zukauf_kategorien (name, aktiv) VALUES (?, 'ja')",
                         (vollmaterial.KATEGORIE,))
        self._einstellung_schreiben("voll_stand", VOLL_STAND)

    def _drehfraes_ergaenzen(self):
        """Einmalig: Zukauf-Kategorien 'Drehteile' und 'Frästeile' anlegen, wenn es sie (dem Namen nach) noch nicht
        gibt (Dreh- und Frästeile aus dem STEP-Import, Patrick 03.11.2026)."""
        from . import drehfraes
        for name in drehfraes.KATEGORIE.values():
            self.con.execute("INSERT OR IGNORE INTO zukauf_kategorien (name, aktiv) VALUES (?, 'ja')", (name,))
        if not self.anzahl("drehfraes_werkstoffe"):       # Tabelle Dreh-/Fräs-Werkstoffe mit Beispielen (Patrick 03.11.)
            self._einfuegen("drehfraes_werkstoffe", beispieldaten()["drehfraes_werkstoffe"])
        self._einstellung_schreiben("drehfraes_stand", DREHFRAES_STAND)

    def _stege_ergaenzen(self):
        """Einmalig: Zusatzarbeit 'Stege abtrennen' (€ je Teil) und Prüfregel 'Virtuelles Bauteil prüfen' anlegen,
        wenn es sie (dem Namen nach) noch nicht gibt."""
        from . import dfm
        self._einfuegen("zusatzarbeiten", stege_zusatzarbeiten(), ergaenzen=True)
        if self.anzahl("pruefregeln"):
            neu = [z for z in beispieldaten()["pruefregeln"] if z.get("regel") in dfm.VIRTUELL_REGELN]
            self._einfuegen("pruefregeln", neu, ergaenzen=True)
        self._einstellung_schreiben("stege_stand", STEGE_STAND)

    def _strahlen_ergaenzen(self):
        """Einmalig: Zusatzarbeit 'Strahlen' (€/kg) und die Beispielregeln (aus) anlegen, wenn es sie (dem Namen
        nach) noch nicht gibt (Plan Abrechnungsregeln). Rechnet nichts anders: nur hinzugefügt, Regeln aus."""
        self._einfuegen("zusatzarbeiten", strahl_zusatzarbeiten(), ergaenzen=True)
        self._einfuegen("arbeitsgang_regeln", strahl_regeln(), ergaenzen=True)
        self._einstellung_schreiben("strahlen_stand", STRAHLEN_STAND)

    def _angebotsregeln_ergaenzen(self):
        """Einmalig (Schema 82): Beispiel-Angebotsregeln (aus) anlegen, wenn es sie (dem Namen nach) noch nicht gibt.
        Rechnet nichts anders: die Beispiele sind aus."""
        from .angebotsregeln import beispiele
        self._einfuegen("angebotsregeln", beispiele(), ergaenzen=True)
        self._einstellung_schreiben("angebotsregeln_stand", ANGEBOTSREGELN_STAND)

    def _erkennung_ergaenzen(self):
        """Einmalig (Schema 75): Erkennungswörter der Beispiel-Zusatzarbeiten (dem Namen nach) eintragen, wo das Feld
        leer ist, und die Zusatzarbeit Einnietmuttern setzen anlegen, wenn es sie (dem Namen nach) noch nicht gibt.
        Rechnet nichts anders: die Wörter und Sechskantlöcher erzeugen nur gelbe Vorschläge."""
        from .stammdaten import ERKENNUNG_VORGABE, niet_zusatzarbeiten
        self._einfuegen("zusatzarbeiten", niet_zusatzarbeiten(), ergaenzen=True)
        for name, worte in ERKENNUNG_VORGABE.items():
            self.con.execute("UPDATE zusatzarbeiten SET erkennung=? WHERE name=? AND (erkennung IS NULL OR "
                             "erkennung='')", (worte, name))
        self._einstellung_schreiben("erkennung_stand", ERKENNUNG_STAND)

    def _rohrlaser_zusatz_ergaenzen(self):
        """Einmalig: die weiteren Zusatzarbeiten rund um den Rohrlaser (stammdaten.ROHRLASER_ZUSATZ) anlegen, wenn es
        sie (dem Namen nach) noch nicht gibt; eigene gleichen Namens bleiben. Rechnet nichts anders."""
        from .stammdaten import rohrlaser_zusatzarbeiten
        self._einfuegen("zusatzarbeiten", rohrlaser_zusatzarbeiten(), ergaenzen=True)
        # 14.11.2026 (Patrick „Beides auf 1 Euro“): unveränderte Beispielpreise von 0.9.336 auf 1,00 €
        for name, alt in (("Montage Verbindungselemente", 0.5), ("Bolzenschweißen", 0.6)):
            self.con.execute("UPDATE zusatzarbeiten SET preis=1.0 WHERE name=? AND ABS(preis-?)<1e-9", (name, alt))
        self._einstellung_schreiben("rohrlaser_zusatz_stand", ROHRLASER_ZUSATZ_STAND)

    def _fracht_richtwerte_da(self):
        """Sind die Fracht-Richtwerte geladen (Tarif RW-PALETTE vorhanden)?"""
        from .fracht_richtwerte import TARIF
        try:
            return bool(self.con.execute("SELECT 1 FROM fracht_tarife WHERE tarif_id=?", (TARIF,)).fetchone())
        except sqlite3.OperationalError:
            return False

    def _fracht_nahbereich(self):
        """Einmalig (Patrick 29.10.2026, 3b): Sind die Fracht-Richtwerte geladen, werden sie neu geladen, mit den
        Nahbereichs-Ringen bis 50 und 50–100 km, dem Tarif 'Eigene Anlieferung', Europalette bis 3.000 mm und dem
        Paketversand mit drei Kartons (Stand 2026-10-29b; vorher Sicherung
        vor_Fracht_Nahbereich). Eigene Einträge bleiben, gespeicherte Frachtberechnungen behalten ihre Tarifkopie.
        Ohne Richtwerte oder ohne gültige Absender-PLZ ändert sich nichts."""
        from .fracht_richtwerte import richtwerte
        if self._fracht_richtwerte_da():
            try:
                self._richtwerte_schreiben(richtwerte(self.einstellung("absender_plz")))
            except ValueError:
                pass
        self._einstellung_schreiben("fracht_nah_stand", FRACHT_NAH_STAND)

    def _packpreis_ergaenzen(self):
        """Einmalig (Fracht-Test 29.11.2026, J): Richtpreise der Packmittel (fracht_richtwerte.PACKMITTEL_PREIS) in die
        Richtwert-Ladungsträger übernehmen, deren Preis leer ist; eingetragene Preise und eigene Zeilen bleiben."""
        from .fracht_richtwerte import PACKMITTEL_PREIS
        for lht_id, preis in PACKMITTEL_PREIS.items():
            self.con.execute("UPDATE fracht_lht SET preis=?, abrechnung=COALESCE(NULLIF(abrechnung, ''), 'Kauf') "
                             "WHERE lht_id=? AND preis IS NULL AND bemerkung LIKE 'RICHTWERT%'", (preis, lht_id))
        self._einstellung_schreiben("packpreis_stand", PACKPREIS_STAND)

    def _richtwerte_schreiben(self, daten):
        """Zeilen mit BEISPIEL oder RICHTWERT in der Bemerkung und die Preise der Richtwert-Tarife durch daten
        (fracht_richtwerte.richtwerte) ersetzen, ohne Transaktion. Ergebnis: (entfernt, eingefügt)."""
        from .fracht_richtwerte import TARIF, TARIF_EIGEN, TARIF_PAKET
        weg = neu = 0
        for tabelle in KURZ:
            if "bemerkung" in [f.name for f in ALLE_TABELLE[tabelle].felder]:
                weg += self.con.execute(f'DELETE FROM "{tabelle}" WHERE bemerkung LIKE \'BEISPIEL%\' '
                                        "OR bemerkung LIKE 'RICHTWERT%'").rowcount
        weg += self.con.execute("DELETE FROM fracht_preise WHERE tarif_id IN (?, ?, ?)",
                                (TARIF, TARIF_EIGEN, TARIF_PAKET)).rowcount
        for tabelle, zeilen in daten.items():
            namen = [f.name for f in ALLE_TABELLE[tabelle].felder]
            for z in zeilen:
                neu += self.con.execute(
                    f'INSERT OR IGNORE INTO "{tabelle}" ({", ".join(chr(34) + x + chr(34) for x in namen)}) '
                    f'VALUES ({", ".join("?" * len(namen))})', [z.get(x) for x in namen]).rowcount
        return weg, neu

    def _knick_ergaenzen(self):
        """Einmalig: Zusatzarbeit 'Knicken' (€ je Knick) und die Prüfregeln für Knickrahmen anlegen, wenn es sie (dem
        Namen nach) noch nicht gibt (Plan K1)."""
        from . import dfm
        self._einfuegen("zusatzarbeiten", knick_zusatzarbeiten(), ergaenzen=True)
        if self.anzahl("pruefregeln"):
            neu = [z for z in beispieldaten()["pruefregeln"] if z.get("regel") in dfm.KNICK_REGELN]
            self._einfuegen("pruefregeln", neu, ergaenzen=True)
        self._einstellung_schreiben("knick_stand", KNICK_STAND)

    def _steck_ergaenzen(self):
        """Einmalig: Prüfregel 'Nase zu schmal' für Steckverbindungen anlegen, wenn es sie noch nicht gibt (Plan K2)."""
        from . import dfm
        if self.anzahl("pruefregeln"):
            neu = [z for z in beispieldaten()["pruefregeln"] if z.get("regel") in dfm.STECK_REGELN]
            self._einfuegen("pruefregeln", neu, ergaenzen=True)
        self._einstellung_schreiben("steck_stand", STECK_STAND)

    def _programmierung_zeit(self):
        """Schema 39: Programmierung als Zeit × Stundensatz 'Programmierung' (Patrick 22.10.2026: 5 min je Position +
        Zeit je Innenkontur, alle Angebote umstellen). Bestehende Angebote rechnen ab jetzt mit der Zeit (Werte der
        Einstellungen); nur verschickte Angebote mit festgeschriebener Preisbasis behalten ihren Betrag je Position
        (rechnen.einstellungen_fest). Stundensatz und Arbeitsschritt 'Programmierung' werden ergänzt, falls sie fehlen."""
        self._einfuegen("stundensaetze", [z for z in beispiel_stundensaetze() if z["satz_id"] == "Programmierung"],
                        ergaenzen=True)
        self._einfuegen("arbeitsschritte", [z for z in beispiel_arbeitsschritte() if z["schritt"] == "Programmierung"],
                        ergaenzen=True)
        self.con.execute("DELETE FROM einstellungen WHERE name='programmierung_teil'")

    def _stangenwechsel_sn(self):
        """Schema 38: zweiter Stangenwechsel je Maschine für Stangen mit fester Schweißnaht-Lage (Patrick 22.10.2026:
        SN 29 s, sonst 24 s). T03/T11/LT7 mit dem alten Beispielwert bekommen 24/29 s; jede andere Maschine behält
        ihren Wert und nimmt ihn auch als SN-Zeit (Preise ohne Naht-Vorgabe bleiben dort gleich)."""
        neu = {z["maschinen_id"]: z for z in beispieldaten()["maschinen"]}
        for z in self.con.execute("SELECT id, maschinen_id, stangenwechsel, stangenwechsel_sn FROM maschinen").fetchall():
            if z["stangenwechsel_sn"] is not None:
                continue
            alt = ALTER_STANGENWECHSEL.get(z["maschinen_id"])
            if alt is not None and z["stangenwechsel"] == alt:
                m = neu[z["maschinen_id"]]
                self.con.execute("UPDATE maschinen SET stangenwechsel=?, stangenwechsel_sn=? WHERE id=?",
                                 (m["stangenwechsel"], m["stangenwechsel_sn"], z["id"]))
            else:
                self.con.execute("UPDATE maschinen SET stangenwechsel_sn=stangenwechsel WHERE id=?", (z["id"],))

    def _stufen_bilden(self):
        """Schema 36: Mengenstufen ohne Stufe je Angebot zu Stufen zusammenfassen. Je Satz bzw. Position zählt die
        Reihenfolge der Mengen (kleinste = Stufe 1). Werte der Zeilen (Gewinn, Zuschläge …) werden Werte der Stufe;
        widersprechen sie sich, bekommt die Zeile eine eigene Stufe (nichts geht verloren)."""
        felder = [f.name for f in EINSTELLUNG_FELDER if f.name in {g.name for g in STUFE_FELDER}]
        zeilen = [dict(r) for r in self.con.execute("SELECT * FROM staffeln WHERE stufe_id IS NULL ORDER BY "
                                                     "angebot_id, nr, id")]
        je_angebot = {}
        for z in zeilen:
            je_angebot.setdefault(z["angebot_id"], []).append(z)
        for aid, zs in je_angebot.items():
            rang, zaehler = {}, {}
            for z in sorted(zs, key=lambda z: (str(z.get("schluessel") or ""), z.get("menge") or 0, z["id"])):
                schl = str(z.get("schluessel") or "")
                zaehler[schl] = zaehler.get(schl, 0) + 1
                rang[z["id"]] = zaehler[schl]
            stufen = []           # [(Rang, Werte, Schlüssel)]
            for z in sorted(zs, key=lambda z: (rang[z["id"]], z.get("nr") or 0, z["id"])):
                werte = {n: z.get(n) for n in felder if z.get(n) not in (None, "") and n != "bemerkung"}
                schl = str(z.get("schluessel") or "")
                ziel = next((i for i, (r, w, s) in enumerate(stufen) if r == rang[z["id"]] and schl not in s
                             and all(w.get(n, v) == v for n, v in werte.items())
                             and all(werte.get(n, v) == v for n, v in w.items())), None)
                if ziel is None:
                    stufen.append((rang[z["id"]], dict(werte), {schl}))
                    ziel = len(stufen) - 1
                else:
                    stufen[ziel][1].update(werte)
                    stufen[ziel][2].add(schl)
                if z.get("bemerkung"):          # Bemerkungen der Zeilen zusammen
                    w = stufen[ziel][1]
                    w["bemerkung"] = "; ".join(x for x in (w.get("bemerkung"), z["bemerkung"]) if x)
                z["_stufe"] = ziel
            ids = []
            for nr, (_, werte, _) in enumerate(stufen, 1):
                namen = list(werte)
                ids.append(self.con.execute(
                    f'INSERT INTO staffel_stufen (angebot_id, nr{"".join(", " + chr(34) + n + chr(34) for n in namen)}) '
                    f'VALUES (?, ?{", ?" * len(namen)})', [aid, nr] + [werte[n] for n in namen]).lastrowid)
            self.con.executemany("UPDATE staffeln SET stufe_id=? WHERE id=?", [(ids[z["_stufe"]], z["id"]) for z in zs])

    def _einfuegen(self, tabelle, zeilen, ergaenzen=False):
        """Zeilen einfügen; ergaenzen=True überspringt Zeilen, deren Schlüssel es schon gibt."""
        namen = [f.name for f in ALLE_TABELLE[tabelle].felder]
        self.con.executemany(f'INSERT {"OR IGNORE " if ergaenzen else ""}INTO "{tabelle}" ({", ".join(chr(34) + n + chr(34) for n in namen)}) '
                             f'VALUES ({", ".join("?" * len(namen))})', [[z.get(n) for n in namen] for z in zeilen])

    def _maschinen_anpassen(self):
        """Dateien bis 0.5.8 (einmalig, ohne neues Schema): Beispielmaschinen RL-1/RL-2 werden T03/T11, LT7 kommt
        dazu. Unverändertes RL-1/RL-2 wird mit Schneiddaten, Angeboten und Standard-Maschine umbenannt; wurde es von
        Hand umbenannt, ziehen die Angebote nach. Neue Werte nur, wo noch die alten Beispielwerte stehen, eigene
        Maschinen bleiben. Schneiddaten: unveränderte alte Beispielzeilen gehen, die neuen Richtwerte kommen für
        T03, T11 und LT7 dazu, wo es die Zeile (Maschine, Kategorie, Gas, Wandstärke) noch nicht gibt."""
        neu = {z["maschinen_id"]: z for z in beispieldaten()["maschinen"]}
        da = {z["maschinen_id"]: z for z in self.zeilen("maschinen") if z.get("maschinen_id")}
        beispiel = lambda z, werte: all(z.get(n) == w for n, w in zip(MASCHINE_WERTE, werte))
        for alt, (ziel, werte) in ALTE_MASCHINEN.items():
            z = da.get(alt)
            if z is not None and ziel not in da and beispiel(z, werte):
                for tabelle, feld in (("maschinen", "maschinen_id"),) + VERWEISE[("maschinen", "maschinen_id")]:
                    self.con.execute(f'UPDATE "{tabelle}" SET "{feld}"=? WHERE "{feld}"=?', (ziel, alt))
                self._maschine_umbenannt(alt, ziel)
                da[ziel] = da.pop(alt)
            elif z is None and ziel in da:
                self.con.execute("UPDATE angebote SET maschine=? WHERE maschine=?", (ziel, alt))
                self._maschine_umbenannt(alt, ziel)
            z = da.get(ziel)
            if z is not None and beispiel(z, werte):
                felder = [n for n in neu[ziel] if n != "maschinen_id"]
                self.con.execute(f'UPDATE maschinen SET {", ".join(chr(34) + n + chr(34) + "=?" for n in felder)} '
                                 "WHERE id=?", [neu[ziel][n] for n in felder] + [z["id"]])
        self._einfuegen("maschinen", [z for m, z in neu.items() if m not in da])
        alte = alte_beispiel_schneiddaten()
        werte = lambda z: (z.get("kategorie"), z.get("gas")) + tuple(
            float(z[n]) if isinstance(z.get(n), (int, float)) else z.get(n)
            for n in ("wand_bis", "vorschub_gross", "vorschub_mittel", "vorschub_klein", "einstechzeit", "vorschub_gravur"))
        for z in self.zeilen("schneiddaten"):
            if not z.get("werkstoff_id") and z.get("bemerkung") == "Beispiel" and werte(z) in alte:
                self.con.execute("DELETE FROM schneiddaten WHERE id=?", (z["id"],))
        self._einfuegen("schneiddaten", beispieldaten()["schneiddaten"], ergaenzen=True)
        self._einstellung_schreiben("maschinen_stand", MASCHINEN_STAND)

    def _gravur_anpassen(self):
        """Einmalig: Vorschub Gravur der Richtwert-Zeilen (Bemerkung 'Beispiel: Richtwert …') mit dem alten Wert
        (Faser 15.000, CO₂ 10.000 mm/min) auf 3.000 mm/min; von Hand geänderte Werte bleiben."""
        self.con.execute(f"UPDATE schneiddaten SET vorschub_gravur=? WHERE bemerkung LIKE 'Beispiel: Richtwert%' "
                         f"AND vorschub_gravur IN ({', '.join('?' * len(ALTE_GRAVUR))})",
                         (GRAVUR["Faser"],) + ALTE_GRAVUR)
        self._einstellung_schreiben("gravur_stand", GRAVUR_STAND)

    def _ecke_anpassen(self):
        """Einmalig (29.10.2026, S2): Zeit je Ecke der Richtwert-Zeilen (Werkstoff-ID leer, Bemerkung 'Beispiel:
        Richtwert …'), in denen sie noch leer ist, nach Wandstärke (stammdaten.zeit_ecke); eingetragene Werte und
        eigene Zeilen bleiben."""
        for i, wand in self.con.execute(
                "SELECT id, wand_bis FROM schneiddaten WHERE zeit_ecke IS NULL AND wand_bis IS NOT NULL AND "
                "(werkstoff_id IS NULL OR werkstoff_id='') AND bemerkung LIKE 'Beispiel: Richtwert%'").fetchall():
            self.con.execute("UPDATE schneiddaten SET zeit_ecke=? WHERE id=?", (zeit_ecke(wand), i))
        self._einstellung_schreiben("ecke_stand", ECKE_STAND)

    def _richtwerte_anpassen(self):
        """Einmalig: Richtwert-Zeilen (Werkstoff-ID leer, Bemerkung 'Beispiel: Richtwert …') mit den Werten 0.5.13 bis
        0.6.18 oder 0.6.19 bis 0.9.196 bekommen die Rohr-Richtwerte vom 29.10.2026 (Vorschub groß, mittel, klein,
        Einstechzeit, Bemerkung mit Herkunft); unveränderte Zeilen über der Maschinengrenze (T11) entfallen. Von Hand
        geänderte Zeilen und eigene Maschinen bleiben."""
        alte, stand_2110 = alte_richtwerte(), richtwerte_2110()
        neu = {(z["maschinen_id"], z["kategorie"], z["gas"], float(z["wand_bis"])): z
               for z in beispieldaten()["schneiddaten"]}
        zahl = lambda w: float(w) if isinstance(w, (int, float)) else w
        for z in self.zeilen("schneiddaten"):
            k = (z.get("maschinen_id"), z.get("kategorie"), z.get("gas"), zahl(z.get("wand_bis")))
            werte = tuple(zahl(z.get(n)) for n in ("vorschub_gross", "vorschub_mittel", "vorschub_klein", "einstechzeit"))
            if (z.get("werkstoff_id") or not str(z.get("bemerkung") or "").startswith("Beispiel: Richtwert")
                    or werte not in (alte.get(k), stand_2110.get(k))):
                continue
            if k not in neu:
                if k in stand_2110:      # Zeile über der Maschinengrenze (Plan 29.10.2026, V4)
                    self.con.execute("DELETE FROM schneiddaten WHERE id=?", (z["id"],))
                continue
            n = neu[k]
            self.con.execute("UPDATE schneiddaten SET vorschub_gross=?, vorschub_mittel=?, vorschub_klein=?, "
                             "einstechzeit=?, bemerkung=? WHERE id=?",
                             (n["vorschub_gross"], n["vorschub_mittel"], n["vorschub_klein"], n["einstechzeit"],
                              n["bemerkung"], z["id"]))
        self._einstellung_schreiben("richtwerte_stand", RICHTWERTE_STAND)

    def _maschine_umbenannt(self, alt, neu):
        """Nach dem Umbenennen einer Maschine (Spalte angebote.maschine ist schon umbenannt): Maschinen-ID in den
        festgeschriebenen Zeitvorgaben und Schneiddaten der Angebote und in der Standard-Maschine mitziehen, damit
        alte Angebote unverändert weiterrechnen."""
        for r in self.con.execute("SELECT id, zeitbasis, preisbasis FROM angebote WHERE maschine=?", (neu,)).fetchall():
            zb = json.loads(r["zeitbasis"]) if r["zeitbasis"] else None
            pb = json.loads(r["preisbasis"]) if r["preisbasis"] else None
            if isinstance(zb, dict) and (zb.get("maschine") or {}).get("maschinen_id") == alt:
                zb["maschine"]["maschinen_id"] = neu
            if isinstance(pb, dict) and pb.get("maschine") == alt:
                pb["maschine"] = neu
                for z in pb.get("schneiddaten") or []:
                    if z.get("maschinen_id") == alt:
                        z["maschinen_id"] = neu
            self.con.execute("UPDATE angebote SET zeitbasis=?, preisbasis=? WHERE id=?",
                             (json.dumps(zb, ensure_ascii=False) if zb is not None else None,
                              json.dumps(pb, ensure_ascii=False) if pb is not None else None, r["id"]))
        r = self.con.execute("SELECT wert FROM einstellungen WHERE name='standard_maschine'").fetchone()
        if r is not None and json.loads(r[0]) == alt:
            self._einstellung_schreiben("standard_maschine", neu)

    def _profilformen_ergaenzen(self):
        """Dateien vor Schema 12: U-, C-, L-Profil und Flachstahl, seit 20.10.2026 auch I-/H-Träger und T-Profil, in
        die Auswahlliste Profilformen (vor 'Sonderprofil'), sofern sie dort fehlen; eigene Einträge bleiben."""
        formen = [s.strip() for s in (self.einstellung("profilformen") or "").splitlines() if s.strip()]
        neu = [f for f in OFFENE_PROFILE if f not in formen]
        if neu:
            i = formen.index("Sonderprofil") if "Sonderprofil" in formen else len(formen)
            self._einstellung_schreiben("profilformen", "\n".join(formen[:i] + neu + formen[i:]))

    def _dynamik_ergaenzen(self):
        """Dynamik-Richtwerte (stammdaten.DYNAMIK_RICHTWERTE, Patrick 12.11.2026) beim Update einer vorhandenen
        Datendatei einmal in T03, T11 und LT7, nur in leere Felder; eigene Werte bleiben, später geleerte Felder
        bleiben leer. Neue Datendateien (Beispieldaten) bleiben ohne Dynamik."""
        from .stammdaten import DYNAMIK_FELDER, DYNAMIK_RICHTWERTE
        if self.con.execute("SELECT 1 FROM einstellungen WHERE name = 'dynamik_stand'").fetchone():
            return
        spalten = set(db_verbindung.spalten(self.con, "maschinen"))
        if not set(DYNAMIK_FELDER) <= spalten:
            return
        with self.con:
            for mid, werte in DYNAMIK_RICHTWERTE.items():
                for feld, wert in zip(DYNAMIK_FELDER, werte):
                    self.con.execute(f'UPDATE maschinen SET "{feld}" = ? WHERE maschinen_id = ? AND '
                                     f'COALESCE(CAST("{feld}" AS TEXT), \'\') = \'\'', (wert, mid))
            self._einstellung_schreiben("dynamik_stand", 1)

    def _einstich_ergaenzen(self):
        """Einstechen berechnen (stammdaten.EINSTICH_RICHTWERTE, Plan „Laserzeit vollständig berechnen“ E1, Patrick
        16.11.2026) beim Update einer vorhandenen Datendatei einmal in T03, T11 und LT7, nur in leere Felder; eigene
        Werte bleiben, später geleerte Felder bleiben leer. Neue Datendateien rechnen mit den Schneiddaten."""
        from .stammdaten import EINSTICH_FELDER, EINSTICH_RICHTWERTE
        if self.con.execute("SELECT 1 FROM einstellungen WHERE name = 'einstich_stand'").fetchone():
            return
        spalten = set(db_verbindung.spalten(self.con, "maschinen"))
        if not set(EINSTICH_FELDER) <= spalten:
            return
        with self.con:
            for mid, werte in EINSTICH_RICHTWERTE.items():
                for feld, wert in zip(EINSTICH_FELDER, werte):
                    self.con.execute(f'UPDATE maschinen SET "{feld}" = ? WHERE maschinen_id = ? AND '
                                     f'COALESCE(CAST("{feld}" AS TEXT), \'\') = \'\'', (wert, mid))
            self._einstellung_schreiben("einstich_stand", 1)

    def _zeiten_ergaenzen(self):
        """Phase 3 (E4-E6, Patrick 16.11.2026) beim Update einer vorhandenen Datendatei einmal: Richtwerte
        (stammdaten.ZEITEN_RICHTWERTE) in leere Felder von T03, T11 und LT7, Stangenwechsel-, Nebenzeit-, Mess- und
        Handfelder nur, solange der feste Wert dort leer bzw. der Werkswert ist (eigene Messwerte bleiben)."""
        from .stammdaten import ZEITEN_FELDER, ZEITEN_NUR_WENN, ZEITEN_RICHTWERTE
        if self.con.execute("SELECT 1 FROM einstellungen WHERE name = 'zeiten_stand'").fetchone():
            return
        if not set(ZEITEN_FELDER) <= set(db_verbindung.spalten(self.con, "maschinen")):
            return
        with self.con:
            for z in self.zeilen("maschinen"):
                werte = ZEITEN_RICHTWERTE.get(z.get("maschinen_id"))
                if not werte:
                    continue
                for feld, wert in zip(ZEITEN_FELDER, werte):
                    if z.get(feld) not in (None, ""):
                        continue
                    bed = ZEITEN_NUR_WENN.get(feld)
                    if bed and z.get(bed[0]) not in ((None, "") if bed[1] is None else (bed[1], float(bed[1]))):
                        continue
                    self.con.execute(f'UPDATE maschinen SET "{feld}" = ? WHERE id = ?', (wert, z["id"]))
            self._einstellung_schreiben("zeiten_stand", 1)

    def _richtwerte_vorbelegen(self):
        """Alles berechnet mit vorbelegten Werten (Patrick 16.11.2026: „Alles soll automatisch mit vorbelegten Werten
        berechnet werden, die in den Einstellungen geändert werden können“): einmal für jede vorhandene Datendatei
        die Richtwerte (stammdaten.richtwerte_maschine) in leere Felder von T03, T11 und LT7; neue Datendateien
        haben sie schon aus den Beispieldaten. Eigene Werte bleiben; danach geleerte Felder bleiben leer."""
        from .stammdaten import (DYNAMIK_FELDER, EINSTICH_FELDER, KOPFWEG_FELDER, WEITERE_FELDER, WERKSTOFF_FELDER,
                                 ZEITEN_FELDER, richtwerte_maschine)
        from .richtwerte import MERKER, merken
        from .richtwerte import richtwerte as richtwerte_von
        # je Merker die Felder, die er vorbelegt (Phase 5: Kopfweg kam später dazu, eigener Merker)
        for merker, felder in (("richtwerte_vorbelegt", DYNAMIK_FELDER + EINSTICH_FELDER + ZEITEN_FELDER),
                               ("richtwerte_kopfweg", KOPFWEG_FELDER), ("richtwerte_werkstoff", WERKSTOFF_FELDER),
                               ("richtwerte_weitere", WEITERE_FELDER)):
            if self.con.execute("SELECT 1 FROM einstellungen WHERE name = ?", (merker,)).fetchone():
                continue
            if not set(felder) <= set(db_verbindung.spalten(self.con, "maschinen")):
                continue
            with self.con:
                # vom Programm eingetragene Werte merken: „Richtwerte aktualisieren“ ersetzt nur sie, nie eigene Werte
                r = self.con.execute("SELECT wert FROM einstellungen WHERE name = ?", (MERKER,)).fetchone()
                eingetragen = json.loads(r[0]) if r else {}
                for z in self.zeilen("maschinen"):
                    neu = richtwerte_maschine(z)
                    for feld in felder:
                        if neu.get(feld) != z.get(feld):
                            self.con.execute(f'UPDATE maschinen SET "{feld}" = ? WHERE id = ?', (neu[feld], z["id"]))
                        rw = richtwerte_von(z.get("maschinen_id")).get(feld)
                        if rw and neu.get(feld) == rw[0]:
                            # eingetragen oder schon gleich dem Richtwert (neue Datendatei): gilt als Programmwert
                            merken(eingetragen, z.get("maschinen_id"), feld, rw[0])
                self._einstellung_schreiben(MERKER, eingetragen)
                self._einstellung_schreiben(merker, 1)

    def _drehbeschl_anpassen(self):
        """Einmalig (Plan „Laserzeit vollständig berechnen“ F1a, 16.11.2026): Drehbeschleunigung T11 800 und LT7
        1000 °/s² (Richtwert bis 0.9.349, unverändert) wird 3.000 °/s²; eigene Werte bleiben."""
        from .stammdaten import ALTE_DREHBESCHL, DYNAMIK_FELDER, DYNAMIK_RICHTWERTE
        if self.con.execute("SELECT 1 FROM einstellungen WHERE name = 'drehbeschl_stand'").fetchone():
            return
        if "beschl_dreh" not in set(db_verbindung.spalten(self.con, "maschinen")):
            return
        i = DYNAMIK_FELDER.index("beschl_dreh")
        with self.con:
            for mid, alt in ALTE_DREHBESCHL.items():
                self.con.execute("UPDATE maschinen SET beschl_dreh = ? WHERE maschinen_id = ? AND beschl_dreh = ?",
                                 (DYNAMIK_RICHTWERTE[mid][i], mid, alt))
            self._einstellung_schreiben("drehbeschl_stand", 1)

    def _hub_ab_weg_anpassen(self):
        """Einmalig: 0.9.368 hatte „Kopf heben ab Weg“ vom Richtwert 20 mm auf 100 mm gestellt (Missverständnis,
        Patrick 17.11.2026 „Nein 100 mm darf keine unbearbeitete Geometrie liegen“). Wo noch die 100 mm vom Programm
        stehen (Merker Programmwert), wieder 20 mm; eigene Werte bleiben."""
        from .richtwerte import MERKER, merken
        from .stammdaten import FALSCHER_HUB_AB_WEG, KOPFWEG_FELDER, KOPFWEG_RICHTWERTE
        if self.con.execute("SELECT 1 FROM einstellungen WHERE name = 'hub_ab_weg_zurueck'").fetchone():
            return
        if "hub_ab_weg" not in set(db_verbindung.spalten(self.con, "maschinen")):
            return
        i = KOPFWEG_FELDER.index("hub_ab_weg")
        with self.con:
            if self.con.execute("SELECT 1 FROM einstellungen WHERE name = 'hub_ab_weg_stand'").fetchone():
                r = self.con.execute("SELECT wert FROM einstellungen WHERE name = ?", (MERKER,)).fetchone()
                eingetragen = json.loads(r[0]) if r else {}
                for mid, werte in KOPFWEG_RICHTWERTE.items():
                    if (eingetragen.get(mid) or {}).get("hub_ab_weg") != FALSCHER_HUB_AB_WEG:
                        continue
                    n = self.con.execute("UPDATE maschinen SET hub_ab_weg = ? WHERE maschinen_id = ? AND hub_ab_weg = ?",
                                         (werte[i], mid, FALSCHER_HUB_AB_WEG)).rowcount
                    if n:
                        merken(eingetragen, mid, "hub_ab_weg", werte[i])
                self._einstellung_schreiben(MERKER, eingetragen)
            self._einstellung_schreiben("hub_ab_weg_zurueck", 1)

    def _ovale_ergaenzen(self):
        """Profilformen Flachoval, Halbflachoval, Elliptisch (ovalprofile.py, Plan ArTube G1) einmal in die
        Auswahlliste Profilformen (vor 'Sonderprofil'); später gelöschte Einträge bleiben gelöscht."""
        from . import ovalprofile
        if self.con.execute("SELECT 1 FROM einstellungen WHERE name = 'ovale_stand'").fetchone():
            return
        with self.con:
            formen = [s.strip() for s in (self.einstellung("profilformen") or "").splitlines() if s.strip()]
            neu = [f for f in ovalprofile.FORMEN if f not in formen]
            if formen and neu:
                i = formen.index("Sonderprofil") if "Sonderprofil" in formen else len(formen)
                self._einstellung_schreiben("profilformen", "\n".join(formen[:i] + neu + formen[i:]))
            self._einstellung_schreiben("ovale_stand", 1)

    def _vieleck_ergaenzen(self):
        """Profilform Vieleckrohr (vieleckprofile.py, Algorithmus 3.0 Q2) einmal in die Auswahlliste Profilformen (vor
        'Sonderprofil'); ein später gelöschter Eintrag bleibt gelöscht."""
        from . import vieleckprofile
        if self.con.execute("SELECT 1 FROM einstellungen WHERE name = 'vieleck_stand'").fetchone():
            return
        with self.con:
            formen = [s.strip() for s in (self.einstellung("profilformen") or "").splitlines() if s.strip()]
            if formen and vieleckprofile.FORM not in formen:
                i = formen.index("Sonderprofil") if "Sonderprofil" in formen else len(formen)
                self._einstellung_schreiben("profilformen", "\n".join(formen[:i] + [vieleckprofile.FORM] + formen[i:]))
            self._einstellung_schreiben("vieleck_stand", 1)

    def _rp_anpassen(self):
        """RP-Profile (Patricks Bibliothek RP-ROHRE, rp_profile.json): selbst geladene Konturen (Einstellung
        'rp_eigene') bereitstellen; einmal je Stand der Bibliothek die Profilform 'RP-Profil' in die Auswahlliste und
        fehlende RP-Profile in die Stammdaten 'Profile' eintragen. Vorhandene Zeilen bleiben unverändert; die
        Stammdaten gelten dadurch nicht als von Hand geändert."""
        from . import rp_profile
        rp_profile.eigene_setzen(self.einstellung("rp_eigene") or {})
        if self.einstellung("rp_stand") == RP_STAND:
            return
        with self.con:
            formen = [s.strip() for s in (self.einstellung("profilformen") or "").splitlines() if s.strip()]
            if formen and rp_profile.FORM not in formen:
                i = formen.index("Sonderprofil") if "Sonderprofil" in formen else len(formen)
                self._einstellung_schreiben("profilformen", "\n".join(formen[:i] + [rp_profile.FORM] + formen[i:]))
            da = {r[0] for r in self.con.execute("SELECT profil_id FROM profile")}
            for e in rp_profile.bibliothek().values():
                if e["profil_id"] not in da:
                    z = rp_profile.stammdaten_zeile(e)
                    self.con.execute(f'INSERT INTO profile ({", ".join(z)}) VALUES ({", ".join("?" * len(z))})',
                                     list(z.values()))
            self._einstellung_schreiben("rp_stand", RP_STAND)

    def _normprofile_anpassen(self):
        """Normprofile als Standard in den Stammdaten „Profile“ (Patrick 31.10.2026: „U-Profile als Standard bis UNP
        200“): einmal je Stand die fehlenden Profile aus normprofile.STANDARD_STAMMDATEN eintragen, mit Fläche aus der
        Normtabelle (Gewicht), Steg als Wandstärke und Flansch als Wandstärke max.; ohne Materialpreis. Vorhandene
        Zeilen (auch in anderer Schreibweise wie 'UNP 100') bleiben unverändert, gelöschte kommen erst mit einem neuen
        Stand wieder; die Stammdaten gelten dadurch nicht als von Hand geändert."""
        from . import normprofile
        if self.nur_lesen:
            return
        # je Reihe ein eigener Stand: U-Profile (31.10.) und Kantprofile U/C/L (Patrick 03.11.2026)
        reihen = [(k, stand, namen, formen_neu) for k, stand, namen, formen_neu in (
            ("normprofile_stand", NORMPROFILE_STAND, normprofile.STANDARD_STAMMDATEN, ["U-Profil"]),
            ("kantprofile_stand", KANTPROFILE_STAND, normprofile.KANT_STAMMDATEN, ["U-Profil", "C-Profil", "L-Profil"]))
            if self.einstellung(k) != stand]
        if not reihen:
            return
        with self.con:
            for k, stand, namen, formen_neu in reihen:
                formen = [s.strip() for s in (self.einstellung("profilformen") or "").splitlines() if s.strip()]
                fehlt = [f for f in formen_neu if f not in formen]
                if formen and fehlt:
                    self._einstellung_schreiben("profilformen", "\n".join(formen + fehlt))
                da = {normprofile.normname(r[0]) for r in self.con.execute("SELECT profil_id FROM profile")}
                for name in namen:
                    if name in da:
                        continue
                    z = normprofile.stammdaten_zeile(name)
                    self.con.execute(f'INSERT INTO profile ({", ".join(z)}) VALUES ({", ".join("?" * len(z))})',
                                     list(z.values()))
                self._einstellung_schreiben(k, stand)

    @schreibt
    def rp_laden(self, eintraege):
        """Selbst geladene RP-Profile (rp_profile.laden) speichern: Kontur in der Einstellung 'rp_eigene', Zeile in den
        Profilen anlegen bzw. Form, Maße und Fläche einer vorhandenen Zeile mit derselben Profil-ID ersetzen.
        Ergebnis: (neu, geändert)."""
        from . import rp_profile
        eigene = dict(self.einstellung("rp_eigene") or {})
        neu = geaendert = 0
        with self.con:
            for e in eintraege:
                eigene[e["profil_id"]] = e
                z = rp_profile.stammdaten_zeile(e)
                r = self.con.execute("SELECT id FROM profile WHERE profil_id=?", (z["profil_id"],)).fetchone()
                if r is None:
                    self.con.execute(f'INSERT INTO profile ({", ".join(z)}) VALUES ({", ".join("?" * len(z))})',
                                     list(z.values()))
                    neu += 1
                else:
                    self.con.execute("UPDATE profile SET form=?, a=?, b=?, wand=?, flaeche_manuell=? WHERE id=?",
                                     (z["form"], z["a"], z["b"], z["wand"], z["flaeche_manuell"], r[0]))
                    geaendert += 1
            self._einstellung_schreiben("rp_eigene", eigene)
            self._stammdaten_geaendert("profile")
        rp_profile.eigene_setzen(eigene)
        return neu, geaendert

    def _gewinde_zeiten_ergaenzen(self):
        """Dateien vor Schema 115 (Gewinde mit Zeiten, 16.12.2026): Richtwerte der Drehzahl in die Stammdaten Gewinde,
        wo leer (eigene Werte bleiben); Arbeitsschritt Gewinde vom Vorgabestand Maschine/nicht parallel auf
        Personal/parallel – er hatte bis hierher nie eine Zeit, Kosten und Preise ändern sich dadurch nicht."""
        from .stammdaten import GEWINDE_DREHZAHL
        for g, (sch, form) in GEWINDE_DREHZAHL.items():
            self.con.execute("UPDATE gewinde SET drehzahl_schneiden=? WHERE UPPER(REPLACE(gewinde, ' ', ''))=? "
                             "AND drehzahl_schneiden IS NULL", (sch, g))
            self.con.execute("UPDATE gewinde SET drehzahl_formen=? WHERE UPPER(REPLACE(gewinde, ' ', ''))=? "
                             "AND drehzahl_formen IS NULL", (form, g))
        self.con.execute("UPDATE arbeitsschritte SET art='Personal', parallel='ja' WHERE schritt='Gewinde' "
                         "AND art='Maschine' AND COALESCE(parallel, 'nein')='nein'")

    def _wand_max_ergaenzen(self):
        """Dateien vor Schema 22: Wandstärke max. der Normprofile (Träger, T, UPN) aus der Flanschdicke der
        Normtabelle, wo sie dicker als die eingetragene Wandstärke ist; andere Profile bleiben leer."""
        from . import normprofile
        for pid, form, wand in self.con.execute("SELECT profil_id, form, wand FROM profile WHERE wand_max IS NULL")\
                .fetchall():
            n = normprofile.daten(pid)
            if n and n["form"] == form and n.get("tf") and (wand is None or n["tf"] > wand):
                self.con.execute("UPDATE profile SET wand_max=? WHERE profil_id=?", (n["tf"], pid))

    def _werkstoffe_ergaenzen(self):
        """Dateien vor Schema 11: Kategorie der vorhandenen Werkstoffe raten, fehlende Beispiel-Werkstoffe und
        Oberflächen ergänzen (vorhandene bleiben unverändert). Schneiddaten: unveränderte Beispieldaten werden
        ersetzt; eigene Werte bleiben und gehen vor, dazu kommen die Beispielwerte je Kategorie."""
        neu = beispieldaten()
        for z in self.zeilen("werkstoffe"):
            if not z.get("kategorie"):
                self.con.execute("UPDATE werkstoffe SET kategorie=? WHERE id=?", (kategorie_raten(z), z["id"]))
        da = {z["werkstoff_id"] for z in self.zeilen("werkstoffe")}
        self._einfuegen("werkstoffe", [z for z in neu["werkstoffe"] if z["werkstoff_id"] not in da])
        if not self.anzahl("oberflaechen"):
            self._einfuegen("oberflaechen", neu["oberflaechen"])
        if self.einstellung("stammdaten_herkunft") == "Beispieldaten":
            self.con.execute("DELETE FROM schneiddaten")
        self._einfuegen("schneiddaten", neu["schneiddaten"])

    def _umbenennen(self):
        """Dateien vor Schema 6: Tabellen, Spalten und Einstellungen von Auftrag auf Angebot umbenennen."""
        tabellen = set(db_verbindung.tabellen(self.con))
        for alt, neu in UMBENANNT_TABELLEN:
            if alt in tabellen and neu not in tabellen:
                self.con.execute(f'ALTER TABLE "{alt}" RENAME TO "{neu}"')
        for tabelle, alt, neu in UMBENANNT_SPALTEN:
            if tabelle in tabellen and alt in set(db_verbindung.spalten(self.con, tabelle)):
                self.con.execute(f'ALTER TABLE "{tabelle}" RENAME COLUMN "{alt}" TO "{neu}"')
        for name in ALTE_INDIZES:
            self.con.execute(f'DROP INDEX IF EXISTS "{name}"')
        for alt, neu in UMBENANNT_EINSTELLUNGEN:
            self.con.execute("UPDATE OR IGNORE einstellungen SET name=? WHERE name=?", (neu, alt))

    # -------------------------------------------------------------- Stammdaten
    @liest
    def zeilen(self, tabelle, mit_uid=False):
        """Alle Zeilen als dicts; die Kennung uid (Abgleich mehrerer Arbeitsplätze, teilen.py) nur mit mit_uid."""
        out = [dict(r) for r in self.con.execute(f'SELECT * FROM "{tabelle}" ORDER BY id')]
        if not mit_uid:
            for z in out:
                z.pop("uid", None)
        return out

    @liest
    def anzahl(self, tabelle):
        return self.con.execute(f'SELECT COUNT(*) FROM "{tabelle}"').fetchone()[0]

    def _stammdaten_geaendert(self, tabelle):
        """Nach einer Änderung von Hand gelten die Stammdaten nicht mehr als Beispielwerte (Startseite).
        Kunden zählen dabei nicht: sie ändern keine Rechenwerte."""
        if tabelle in TABELLE and tabelle != "kunden" and not tabelle.startswith("zukauf_"):
            self._einstellung_schreiben("stammdaten_herkunft", "eigene Werte")
            self._einstellung_schreiben("stammdaten_stand", self._jetzt())

    @schreibt
    def neu(self, tabelle, werte=None):
        werte = {k: v for k, v in (werte or {}).items() if k not in ("id", "uid")}    # neue Zeile: neue Kennung
        with self.con:
            self._stammdaten_geaendert(tabelle)
            if not werte:
                return self.con.execute(f'INSERT INTO "{tabelle}" DEFAULT VALUES').lastrowid
            namen = ", ".join(f'"{k}"' for k in werte)
            neu_id = self.con.execute(f'INSERT INTO "{tabelle}" ({namen}) VALUES ({", ".join("?" * len(werte))})',
                                      list(werte.values())).lastrowid
        self._preise_merken(tabelle)
        return neu_id

    @schreibt
    def aendern(self, tabelle, zeilen_id, feld, wert, version=None, erwartet=_OHNE):
        """Ein Feld ändern. Ist es ein Schlüssel, auf den andere Tabellen verweisen (Profil-ID,
        Werkstoff-ID, Maschinen-ID), werden die Verweise mit umbenannt. Doppelte Schlüssel lösen
        ValueError aus. version/erwartet: optimistische Sperre (_konflikt_pruefen, AenderungsKonflikt).
        Gibt die neue Versionsnummer der Zeile zurück."""
        ALLE_TABELLE[tabelle].feld(feld)   # unbekanntes Feld -> StopIteration
        try:
            with self.con:
                self._konflikt_pruefen(tabelle, zeilen_id, feld, wert, version, erwartet)
                alt = self.con.execute(f'SELECT "{feld}" FROM "{tabelle}" WHERE id=?', (zeilen_id,)).fetchone()
                self._stammdaten_geaendert(tabelle)
                self.con.execute(f'UPDATE "{tabelle}" SET "{feld}"=? WHERE id=?', (wert, zeilen_id))
                if alt is not None and alt[0] not in (None, "") and wert not in (None, ""):
                    for ziel, zfeld in ALLE_VERWEISE.get((tabelle, feld), ()):
                        self.con.execute(f'UPDATE "{ziel}" SET "{zfeld}"=? WHERE "{zfeld}"=?', (wert, alt[0]))
                    if (tabelle, feld) == ("maschinen", "maschinen_id"):
                        self._maschine_umbenannt(alt[0], wert)
                    if (tabelle, feld) == ("materialgruppen", "name"):     # Liste je Lieferant („Stahl; Edelstahl“)
                        self._materialgruppe_umbenannt(alt[0], wert)
        except sqlite3.IntegrityError:
            t = ALLE_TABELLE[tabelle]
            namen = " + ".join(t.feld(s).titel for s in t.schluessel)
            raise ValueError(f"Diese Kombination ({namen}) gibt es schon." if len(t.schluessel) > 1
                             else f"{namen} '{wert}' gibt es schon.")
        self._preise_merken(tabelle)
        return self.version(tabelle, zeilen_id)

    def _materialgruppe_umbenannt(self, alt, neu):
        from .materialanfragen import gruppen_liste, gruppen_text
        for zid, roh in self.con.execute("SELECT id, materialgruppen FROM zukauf_lieferanten WHERE materialgruppen "
                                         "LIKE ?", (f"%{alt}%",)).fetchall():
            g = gruppen_liste(roh)
            if alt in g:
                self.con.execute("UPDATE zukauf_lieferanten SET materialgruppen=? WHERE id=?",
                                 (gruppen_text([neu if x == alt else x for x in g]), zid))

    @liest
    def verweise(self, tabelle, zeilen_id):
        """Anzahl der Zeilen anderer Tabellen, die auf diese Zeile verweisen (Hinweis vor dem Löschen)."""
        n = 0
        for (quelle, feld), ziele in ALLE_VERWEISE.items():
            if quelle != tabelle:
                continue
            r = self.con.execute(f'SELECT "{feld}" FROM "{tabelle}" WHERE id=?', (zeilen_id,)).fetchone()
            if r and r[0] not in (None, ""):
                for ziel, zfeld in ziele:
                    n += self.con.execute(f'SELECT COUNT(*) FROM "{ziel}" WHERE "{zfeld}"=?', (r[0],)).fetchone()[0]
        return n

    @schreibt
    def zeilen_zurueck(self, tabelle, zeilen):
        """Gelöschte Zeilen (aus zeilen(tabelle, mit_uid=True)) unverändert wieder einfügen, mit derselben id und uid
        („Rückgängig“ nach dem Löschen, N2). Zeilen, deren id oder Schlüssel es inzwischen wieder gibt, bleiben weg.
        Ergebnis: Anzahl eingefügter Zeilen."""
        if not zeilen:
            return 0
        namen = [f'"{k}"' for k in zeilen[0]]
        vorher = self.anzahl(tabelle)
        with self.con:
            self._stammdaten_geaendert(tabelle)
            self.con.executemany(f'INSERT OR IGNORE INTO "{tabelle}" ({", ".join(namen)}) VALUES '
                                 f'({", ".join("?" * len(namen))})', [[z.get(k) for k in zeilen[0]] for z in zeilen])
        return self.anzahl(tabelle) - vorher

    @schreibt
    def tabellen_zurueck(self, stand):
        """Tabellen auf einen früheren Stand {tabelle: zeilen(tabelle, mit_uid=True)} zurücksetzen (alle Zeilen
        ersetzen; „Rückgängig“ nach Richtwerte laden, N2)."""
        with self.con:
            for tabelle, zeilen in stand.items():
                self._stammdaten_geaendert(tabelle)
                self.con.execute(f'DELETE FROM "{tabelle}"')
                if zeilen:
                    namen = list(zeilen[0])
                    self.con.executemany(f'INSERT INTO "{tabelle}" ({", ".join(chr(34) + n + chr(34) for n in namen)}) '
                                         f'VALUES ({", ".join("?" * len(namen))})',
                                         [[z.get(n) for n in namen] for z in zeilen])

    @schreibt
    def loeschen(self, tabelle, ids):
        with self.con:
            self._stammdaten_geaendert(tabelle)
            self.con.executemany(f'DELETE FROM "{tabelle}" WHERE id=?', [(i,) for i in ids])

    @schreibt
    def schneiddaten_zuruecksetzen(self, maschinen=None):
        """Schneiddaten der Maschinen (None = alle mit mitgelieferten Richtwerten, stammdaten.LASER) auf die
        Standardwerte zurücksetzen: alle Zeilen dieser Maschinen (auch eigene und werkstoffgenaue) löschen, die
        Richtwerte neu einfügen. Andere Maschinen und festgeschriebene Angebote bleiben unverändert.
        Ergebnis: (gelöscht, eingefügt)."""
        standard = [z for z in beispieldaten()["schneiddaten"]
                    if maschinen is None or z["maschinen_id"] in maschinen]
        ids = sorted({z["maschinen_id"] for z in standard})
        if not ids:
            return 0, 0
        with self.con:
            self._stammdaten_geaendert("schneiddaten")
            weg = self.con.execute(f'DELETE FROM schneiddaten WHERE maschinen_id IN ({", ".join("?" * len(ids))})',
                                   ids).rowcount
            self._einfuegen("schneiddaten", standard)
        return weg, len(standard)

    @schreibt
    def schneiddaten_standard_setzen(self, maschinen=None, ids=None, eigene_behalten=False, sichern=True):
        """Schneiddaten auf Standard zurücksetzen mit Umfang wie schneiddaten_standard.vergleich (Maschinen oder
        markierte Zeilen, eigene Zeilen behalten): Standardzeilen bekommen die Richtwerte (Zeile bleibt, nur die
        Werte ändern sich), eigene Zeilen werden entfernt (außer behalten bzw. markierte Zeilen), fehlende
        Standardzeilen ergänzt. Vorher geschützte Sicherung 'vor_Schneiddaten_Standard' (sichern=False: ohne).
        Ergebnis dict(geaendert, weg, neu, pfad)."""
        from .schneiddaten_werte import WERTE, vergleich
        v = vergleich(self.zeilen("schneiddaten"), maschinen, ids, eigene_behalten)
        if not (v["aendern"] or v["entfernen"] or v["ergaenzen"]):
            return dict(geaendert=0, weg=0, neu=0, pfad=None)
        pfad = self.sicherung(zusatz="vor_Schneiddaten_Standard") if sichern else None
        with self.con:
            self._stammdaten_geaendert("schneiddaten")
            for z, _, s in v["aendern"]:
                self.con.execute(f'UPDATE schneiddaten SET {", ".join(chr(34) + f + chr(34) + "=?" for f in WERTE)} '
                                 "WHERE id=?", [s.get(f) for f in WERTE] + [z["id"]])
            self.con.executemany("DELETE FROM schneiddaten WHERE id=?", [(z["id"],) for z in v["entfernen"]])
            if v["ergaenzen"]:
                self._einfuegen("schneiddaten", v["ergaenzen"])
        return dict(geaendert=len(v["aendern"]), weg=len(v["entfernen"]), neu=len(v["ergaenzen"]), pfad=pfad)

    # -------------------------------------------------------------- Zusatzarbeiten
    def _zusatz_positionen(self, name=None):
        """[(Positions-ID, Angebots-ID, Angebotsnummer, Liste)] aller Positionen mit Zusatzarbeiten (nur mit
        diesem Namen, falls angegeben)."""
        out = []
        for pid, aid, nummer, roh in self.con.execute(
                "SELECT p.id, p.angebot_id, a.nummer, p.zusatz FROM positionen p JOIN angebote a ON a.id = p.angebot_id "
                "WHERE p.zusatz IS NOT NULL AND p.zusatz <> ''"):
            try:
                liste = json.loads(roh)
            except ValueError:
                continue
            if not isinstance(liste, list):
                continue
            if name is None or any(isinstance(e, dict) and e.get("name") == name for e in liste):
                out.append((pid, aid, nummer, liste))
        return out

    @liest
    def zusatz_verwendung(self, name):
        """Wo eine Zusatzarbeit verwendet wird: {angebote: [Nummer], positionen: Anzahl, ohne_stand: Anzahl
        Positionen ohne gespeicherten Preisstand (rechnen nach dem Löschen nicht mehr)}."""
        treffer = self._zusatz_positionen(name)
        ohne = sum(1 for *_, liste in treffer if any(isinstance(e, dict) and e.get("name") == name
                                                     and not isinstance(e.get("stand"), dict) for e in liste))
        return dict(angebote=sorted({n or "" for _, _, n, _ in treffer}), positionen=len(treffer), ohne_stand=ohne)

    @liest
    def zusatz_haeufigkeit(self, kundennr=None):
        """{Name: Anzahl Positionen} über alle Angebote (häufig verwendete Zusatzarbeiten zuerst anbieten); mit
        kundennr nur die Angebote dieses Kunden („Bei diesem Kunden“ im Fenster Zusatzarbeiten)."""
        n = {}
        if kundennr:
            ids = {r[0] for r in self.con.execute("SELECT id FROM angebote WHERE kundennr=?", (kundennr,))}
            daten = [x for x in self._zusatz_positionen() if x[1] in ids]
        else:
            daten = self._zusatz_positionen()
        for *_, liste in daten:
            for name in {e.get("name") for e in liste if isinstance(e, dict) and e.get("name")}:
                n[name] = n.get(name, 0) + 1
        return n

    @liest
    def zusatz_eigene(self):
        """Zusatzarbeiten, die nur in Angeboten angelegt sind (Kurzformular, Plan Zusatzarbeiten erkennen 3c):
        {Name: (Preisstand, Anzahl Positionen)} ohne Namen, die es in den Stammdaten gibt."""
        namen = {str(z.get("name") or "").lower() for z in self.zeilen("zusatzarbeiten")}
        out = {}
        for *_, liste in self._zusatz_positionen():
            for e in liste:
                if isinstance(e, dict) and e.get("name") and str(e["name"]).lower() not in namen \
                        and e.get("quelle") == "nur in diesem Angebot" and isinstance(e.get("stand"), dict):
                    stand, n = out.get(e["name"], (e["stand"], 0))
                    out[e["name"]] = (stand, n + 1)
        return out

    @schreibt
    def zusatz_aus_angebot(self, name):
        """Zusatzarbeit name aus einem Angebot (zusatz_eigene) in die Stammdaten übernehmen; die Einträge in den
        Positionen behalten ihren Preisstand und zählen danach als Stammdaten-Zusatzarbeit. Ergebnis: ID."""
        stand, _ = self.zusatz_eigene()[name]
        v = dict(stand.get("vorlage") or {})
        werte = {f.name: None for f in TABELLE["zusatzarbeiten"].felder}
        werte.update(name=name, art=v.get("art") or stand.get("art"), fremd=v.get("fremd") or stand.get("fremd"),
                     mindest=v.get("mindest", stand.get("mindest")),
                     angebotstext=v.get("angebotstext") or stand.get("angebotstext"),
                     kategorie=v.get("kategorie"), erkennung=v.get("erkennung"), aktiv="ja",
                     bemerkung="aus einem Angebot übernommen (Kurzformular)")
        if werte["art"] == "€/h":
            werte.update(satz=v.get("satz") or stand.get("preis"), zeit_einheit="s")
        else:
            werte["preis"] = v.get("preis") if v.get("preis") is not None else stand.get("preis")
        i = self.zusatz_speichern(None, werte)
        with self.con:          # Herkunft „nur in diesem Angebot“ entfällt, der Name steht jetzt in den Stammdaten
            for pid, _, _, liste in self._zusatz_positionen(name):
                for e in liste:
                    if isinstance(e, dict) and e.get("name") == name and e.get("quelle") == "nur in diesem Angebot":
                        e.pop("quelle", None)
                self.con.execute("UPDATE positionen SET zusatz=? WHERE id=?", (json.dumps(liste, ensure_ascii=False),
                                                                               pid))
        return i

    @schreibt
    def zusatz_speichern(self, zeilen_id, werte):
        """Zusatzarbeit anlegen (zeilen_id None) oder alle Felder ersetzen. Wird der Name geändert, ändern sich die
        Namen in den Positionen mit (Preise bleiben). Ergebnis: ID. Doppelter Name -> ValueError."""
        felder = [f.name for f in TABELLE["zusatzarbeiten"].felder]
        werte = {n: werte.get(n) for n in felder}
        try:
            with self.con:
                self._stammdaten_geaendert("zusatzarbeiten")
                if zeilen_id is None:
                    return self.con.execute(
                        f'INSERT INTO zusatzarbeiten ({", ".join(chr(34) + n + chr(34) for n in felder)}) '
                        f'VALUES ({", ".join("?" * len(felder))})', [werte[n] for n in felder]).lastrowid
                alt = self.con.execute("SELECT name FROM zusatzarbeiten WHERE id=?", (zeilen_id,)).fetchone()
                self.con.execute(f'UPDATE zusatzarbeiten SET {", ".join(chr(34) + n + chr(34) + "=?" for n in felder)} '
                                 "WHERE id=?", [werte[n] for n in felder] + [zeilen_id])
                if alt and alt[0] and werte["name"] and alt[0] != werte["name"]:
                    for pid, _, _, liste in self._zusatz_positionen(alt[0]):
                        for e in liste:
                            if isinstance(e, dict) and e.get("name") == alt[0]:
                                e["name"] = werte["name"]
                        self.con.execute("UPDATE positionen SET zusatz=? WHERE id=?",
                                         (json.dumps(liste, ensure_ascii=False), pid))
                return zeilen_id
        except sqlite3.IntegrityError:
            raise ValueError(f"Eine Zusatzarbeit '{werte['name']}' gibt es schon.")

    # -------------------------------------------------------------- Zukaufartikel
    @liest
    def zukauf_kategorien(self):
        """{Name: Zeile} der Kategorien der Zukaufartikel."""
        return {z["name"]: z for z in self.zeilen("zukauf_kategorien") if z.get("name")}

    @liest
    def zukauf_artikel_liste(self):
        """Alle Zukaufartikel, je mit 'bezuege' (Einkauf je Lieferant, bevorzugter zuerst)."""
        bezuege = {}
        for b in self.zeilen("zukauf_bezug"):
            bezuege.setdefault(b["artikel_id"], []).append(b)
        out = []
        for a in self.zeilen("zukauf_artikel"):
            a["bezuege"] = sorted(bezuege.get(a["id"], []), key=lambda b: b.get("bevorzugt") != "ja")
            out.append(a)
        return out

    @liest
    def zukauf_artikel(self, artikel_id):
        """Zukaufartikel mit 'bezuege' oder None."""
        r = self.con.execute("SELECT * FROM zukauf_artikel WHERE id=?", (artikel_id,)).fetchone()
        if r is None:
            return None
        a = dict(r)
        a["bezuege"] = sorted((dict(b) for b in self.con.execute(
            "SELECT * FROM zukauf_bezug WHERE artikel_id=? ORDER BY id", (artikel_id,))),
            key=lambda b: b.get("bevorzugt") != "ja")
        return a

    @schreibt
    def zukauf_speichern(self, artikel_id, werte, bezuege, bemerkung=None):
        """Zukaufartikel anlegen (artikel_id None) oder ersetzen, mit allen Einkaufsbedingungen. Prüft Eingaben
        (zukauf.artikel_fehler) und eindeutige Artikelnummer (ValueError). Änderungen an Einkaufspreisen und
        Aufschlag kommen ins Protokoll der Preisänderungen. Ergebnis: ID."""
        felder = [f.name for f in zukauf.ARTIKEL.felder if f.name not in ("angelegt", "geaendert")]
        alt = self.zukauf_artikel(artikel_id) if artikel_id is not None else None
        # Blechdaten (Maße, STEP-Datei, Kennung) bleiben erhalten, wenn der Aufrufer sie nicht mitgibt
        werte = {n: alt.get(n) if alt is not None and n in zukauf.BLECH_FELDER and n not in werte else werte.get(n)
                 for n in felder}
        for n in ("artikelnr", "bezeichnung"):
            if isinstance(werte[n], str):
                werte[n] = werte[n].strip() or None
        bezuege = [dict(b) for b in bezuege or () if any(b.get(f.name) not in (None, "", [])
                                                         for f in zukauf.BEZUG.felder if f.name != "artikel_id")]
        for b in bezuege:
            if isinstance(b.get("lieferant"), str):
                b["lieferant"] = b["lieferant"].strip() or None
        if vollmaterial.ist_voll(werte):     # Gewicht, Preis je kg und EK je Stück (vollmaterial.py)
            werte, bezuege = vollmaterial.vorbereiten(werte, bezuege, {z["werkstoff_id"]: z for z in self.zeilen("werkstoffe")})
        fehler = zukauf.artikel_fehler(werte, bezuege)
        if fehler:
            raise ValueError("; ".join(fehler))
        if werte["artikelnr"]:
            r = self.con.execute("SELECT id FROM zukauf_artikel WHERE artikelnr=? AND id IS NOT ?",
                                 (werte["artikelnr"], artikel_id)).fetchone()
            if r:
                raise ValueError(f"Artikelnummer '{werte['artikelnr']}' gibt es schon.")
        if bezuege and not any(b.get("bevorzugt") == "ja" for b in bezuege):
            bezuege[0]["bevorzugt"] = "ja"
        for b in bezuege:
            if isinstance(b.get("preise"), list):
                b["preise"] = json.dumps(b["preise"], ensure_ascii=False)
        jetzt = self._jetzt()
        bekannt = {z["name"] for z in self.zeilen("zukauf_lieferanten")}
        neue_lieferanten = sorted({b["lieferant"].strip() for b in bezuege if (b.get("lieferant") or "").strip()} - bekannt)
        bfelder = [f.name for f in zukauf.BEZUG.felder if f.name != "artikel_id"]
        with self.con:
            if alt is None:
                namen = felder + ["angelegt", "geaendert"]
                artikel_id = self.con.execute(
                    f'INSERT INTO zukauf_artikel ({", ".join(chr(34) + n + chr(34) for n in namen)}) '
                    f'VALUES ({", ".join("?" * len(namen))})', [werte[n] for n in felder] + [jetzt, jetzt]).lastrowid
            else:
                self.con.execute(f'UPDATE zukauf_artikel SET {", ".join(chr(34) + n + chr(34) + "=?" for n in felder)}, '
                                 "geaendert=? WHERE id=?", [werte[n] for n in felder] + [jetzt, artikel_id])
                self.con.execute("DELETE FROM zukauf_bezug WHERE artikel_id=?", (artikel_id,))
            # Lieferanten, die es noch nicht gibt, werden mit Namen angelegt
            self.con.executemany("INSERT INTO zukauf_lieferanten (name) VALUES (?)", [(n,) for n in neue_lieferanten])
            for b in bezuege:
                self.con.execute(f'INSERT INTO zukauf_bezug (artikel_id, {", ".join(chr(34) + n + chr(34) for n in bfelder)}) '
                                 f'VALUES (?, {", ".join("?" * len(bfelder))})', [artikel_id] + [b.get(n) for n in bfelder])
            self._zukauf_protokoll(artikel_id, alt, dict(werte, bezuege=bezuege), jetzt, bemerkung)
        return artikel_id

    @schreibt
    def zukauf_ek_eintragen(self, artikel_id, preis, lieferant=None, ab=None, bemerkung=None):
        """Einkaufspreis je Einheit (ab Menge 1) beim Lieferanten eintragen (fehlt er, beim bevorzugten bzw. einem neuen
        Eintrag); weitere Staffelzeilen dieses Lieferanten werden ersetzt. Mit ab (Stückzahl, z. B. aus dem Angebot)
        wird der Preis als Staffelzeile 'ab Stückzahl' eingetragen und die übrigen Zeilen über 0 € bleiben (kleinere
        Mengen nehmen die erste Zeile). Preis muss über 0 € liegen (ValueError)."""
        p = zukauf.dez(preis)
        if p is None or p <= 0:
            raise ValueError("Bitte einen Einkaufspreis über 0 € eingeben.")
        a = self.zukauf_artikel(artikel_id)
        if a is None:
            raise ValueError("Artikel nicht gefunden.")
        bezuege = [dict(b) for b in a["bezuege"]]
        for b in bezuege:
            b.pop("id", None)
            b.pop("artikel_id", None)
        b = zukauf.bezug_waehlen(bezuege, lieferant)
        if b is None or (lieferant and b.get("lieferant") != lieferant and b.get("lieferant")):
            b = dict(lieferant=lieferant or None, bevorzugt="nein" if bezuege else "ja", preiseinheit=1)
            bezuege.append(b)
        elif lieferant:
            b["lieferant"] = lieferant
        if ab is None:
            b["preise"] = [dict(ab=1, preis=float(p))]
        else:
            ab = max(1, float(ab))
            ab = int(ab) if ab.is_integer() else ab
            bleiben = [e for e in zukauf.staffel_sortiert(b.get("preise")) if e["preis"] > 0 and float(e["ab"]) != ab]
            b["preise"] = sorted([dict(ab=float(e["ab"]), preis=float(e["preis"])) for e in bleiben]
                                 + [dict(ab=ab, preis=float(p))], key=lambda e: e["ab"])
        b["preiseinheit"] = b.get("preiseinheit") or 1
        a.pop("bezuege")
        return self.zukauf_speichern(artikel_id, a, bezuege, bemerkung=bemerkung or "EK eingetragen")

    PROTOKOLL_ARTIKEL = ("aufschlag_quelle", "aufschlag_methode", "aufschlag_wert", "aufschlag_staffel")
    PROTOKOLL_BEZUG = ("preise", "preiseinheit", "rabatt", "verpackung", "mindermenge", "mindermenge_bis", "fracht",
                       "fracht_einheit", "weitere", "mindestmenge", "vpe", "gueltig_von", "gueltig_bis")

    def _zukauf_protokoll(self, artikel_id, alt, neu, jetzt, bemerkung):
        """Preisänderungen protokollieren (alt None = neuer Artikel: Einkaufspreise als 'neu')."""
        name = " ".join(x for x in (neu.get("artikelnr"), neu.get("bezeichnung")) if x)
        zeilen = []
        leer = lambda w: None if w in (None, "", "[]") else w
        text = lambda w: "" if w in (None, "") else (zukauf.staffel_text(w) if isinstance(w, str) and w.startswith("[")
                                                    else zukauf.zahl_text(w) if isinstance(w, (int, float)) else str(w))
        if alt is not None:
            for f in self.PROTOKOLL_ARTIKEL:
                if leer(alt.get(f)) != leer(neu.get(f)):
                    zeilen.append(("", zukauf.ARTIKEL.feld(f).titel, text(alt.get(f)), text(neu.get(f))))
        alt_b = {b.get("lieferant") or "": b for b in (alt or {}).get("bezuege", ())}
        neu_b = {b.get("lieferant") or "": b for b in neu.get("bezuege", ())}
        for lief in list(alt_b) + [n for n in neu_b if n not in alt_b]:
            a, b = alt_b.get(lief), neu_b.get(lief)
            if a is None:
                zeilen.append((lief, "Lieferant neu", "", text(b.get("preise"))))
            elif b is None:
                zeilen.append((lief, "Lieferant entfernt", text(a.get("preise")), ""))
            else:
                for f in self.PROTOKOLL_BEZUG:
                    if leer(a.get(f)) != leer(b.get(f)):
                        zeilen.append((lief, zukauf.BEZUG.feld(f).titel, text(a.get(f)), text(b.get(f))))
        self.con.executemany("INSERT INTO zukauf_historie (datum, artikel_id, artikel, lieferant, feld, alt, neu, "
                             "bemerkung) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                             [(jetzt, artikel_id, name, l, f, a, n, bemerkung) for l, f, a, n in zeilen])

    @schreibt
    def zukauf_status(self, artikel_id, status):
        """Artikel archivieren oder wieder aktivieren (Positionen mit dem Artikel rechnen mit ihrem Preisstand weiter)."""
        with self.con:
            self.con.execute("UPDATE zukauf_artikel SET status=?, geaendert=? WHERE id=?",
                             (status, self._jetzt(), artikel_id))

    @liest
    def zukauf_historie(self, artikel_id=None):
        """Preisänderungen, neueste zuerst."""
        sql = "SELECT * FROM zukauf_historie" + (" WHERE artikel_id=?" if artikel_id is not None else "")
        return [dict(r) for r in self.con.execute(sql + " ORDER BY datum DESC, id DESC",
                                                  (artikel_id,) if artikel_id is not None else ())]

    @liest
    def zukauf_stand(self, artikel_id, lieferant=None):
        """Aktueller Preisstand eines Artikels für eine Position (zukauf.stand) oder None."""
        a = self.zukauf_artikel(artikel_id)
        if a is None:
            return None
        return zukauf.stand(a, zukauf.bezug_waehlen(a["bezuege"], lieferant), self.zukauf_kategorien(),
                            self.einstellung("zukauf_aufschlag"))

    @liest
    def zukauf_frei(self, werte, bezuege, menge=1, aufschlag=None):
        """Freier Eintrag (nur im Angebot) aus Artikelwerten und Einkauf, wie zukauf_speichern sie bekäme, ohne den
        Artikelstamm zu lesen oder zu schreiben (zentrale Verwaltung aus, 23.11.2026). Vollmaterial: EK = Gewicht ×
        €/kg wie beim Speichern; Kategorien und Standardaufschlag für die Aufschlagsregel."""
        werte, bezuege = dict(werte), [dict(b) for b in bezuege or ()]
        if vollmaterial.ist_voll(werte):
            werte, bezuege = vollmaterial.vorbereiten(werte, bezuege,
                                                      {z["werkstoff_id"]: z for z in self.zeilen("werkstoffe")})
        return zukauf.frei_aus_artikel(werte, bezuege, self.zukauf_kategorien(), self.einstellung("zukauf_aufschlag"),
                                       menge=menge, aufschlag=aufschlag)

    @liest
    def zukauf_positionen(self, artikel_id=None):
        """[(Positions-ID, Angebots-ID, Angebotsnummer, Liste)] aller Positionen mit Zukaufteilen (nur mit diesem
        Artikel, falls angegeben)."""
        out = []
        for pid, aid, nummer, roh in self.con.execute(
                "SELECT p.id, p.angebot_id, a.nummer, p.zukauf FROM positionen p JOIN angebote a ON a.id = p.angebot_id "
                "WHERE p.zukauf IS NOT NULL AND p.zukauf <> ''"):
            liste = zukauf.json_liste(roh)
            if artikel_id is None or any(e.get("artikel_id") == artikel_id for e in liste):
                out.append((pid, aid, nummer, liste))
        return out

    @liest
    def zukauf_verwendung(self, artikel_id):
        """Wo ein Artikel verwendet wird: {angebote: [Nummer], positionen: Anzahl, veraltet: [Nummer] (Angebote,
        deren gespeicherter Preisstand vom aktuellen abweicht)}."""
        aktuell = {}
        treffer = self.zukauf_positionen(artikel_id)
        veraltet = set()
        for _, _, nummer, liste in treffer:
            for e in liste:
                if e.get("artikel_id") != artikel_id:
                    continue
                lief = ((e.get("stand") or {}).get("bezug") or {}).get("lieferant")
                if lief not in aktuell:
                    aktuell[lief] = zukauf.stand_kennung(self.zukauf_stand(artikel_id, lief))
                if zukauf.stand_kennung(e.get("stand")) != aktuell[lief]:
                    veraltet.add(nummer or "")
        return dict(angebote=sorted({n or "" for _, _, n, _ in treffer}), positionen=len(treffer),
                    veraltet=sorted(veraltet))

    @liest
    def zukauf_betroffen(self, artikel_id):
        """Angebote mit dem Artikel in einem älteren Preisstand: [{angebot_id, nummer, kunde, positionen, stand
        (Datum), verbrauch, vk_alt, vk_neu}] (VK netto für den ganzen Verbrauch im Angebot, ohne Skonto)."""
        aktuell, out = {}, {}
        for pid, aid, nummer, liste in self.zukauf_positionen(artikel_id):
            stueck, je_satz = self.con.execute("SELECT stueck, je_satz FROM positionen WHERE id=?", (pid,)).fetchone()
            pos = dict(stueck=stueck or 0, je_satz=je_satz)
            for n, e in enumerate(liste):
                if e.get("artikel_id") != artikel_id:
                    continue
                lief = ((e.get("stand") or {}).get("bezug") or {}).get("lieferant")
                if lief not in aktuell:
                    aktuell[lief] = self.zukauf_stand(artikel_id, lief)
                if zukauf.stand_kennung(e.get("stand")) == zukauf.stand_kennung(aktuell[lief]):
                    continue
                x = out.setdefault(aid, dict(angebot_id=aid, nummer=nummer, positionen=set(), alt=[], neu=[],
                                             stand=set()))
                x["positionen"].add(pid)
                x["stand"].add((e.get("stand") or {}).get("datum") or "")
                x["alt"].append(((pid, n), e, zukauf.bezugsmenge(e, pos)))
                x["neu"].append(((pid, n), dict(e, stand=aktuell[lief]), zukauf.bezugsmenge(e, pos)))
        ergebnis = []
        for x in out.values():
            alt, _ = zukauf.rechnen(x["alt"])
            neu, _ = zukauf.rechnen(x["neu"])
            kopf = self.con.execute("SELECT kunde FROM angebote WHERE id=?", (x["angebot_id"],)).fetchone()
            fehlt = any(g["fehler"] for g in alt + neu)
            ergebnis.append(dict(angebot_id=x["angebot_id"], nummer=x["nummer"], kunde=kopf[0] if kopf else None,
                                 positionen=len(x["positionen"]), stand=", ".join(sorted(d[:10] for d in x["stand"])),
                                 verbrauch=float(sum((g["bestellung"]["verbrauch"] for g in alt), zukauf.NULL)),
                                 vk_alt=None if fehlt else float(sum((g["vk"] for g in alt), zukauf.NULL)),
                                 vk_neu=None if fehlt else float(sum((g["vk"] for g in neu), zukauf.NULL))))
        return sorted(ergebnis, key=lambda x: x["nummer"] or "")

    @schreibt
    def zukauf_angebot_aktualisieren(self, angebot_id, artikel_id):
        """Preisstand eines Artikels in allen Positionen eines Angebots auf den aktuellen Stand setzen (gleicher
        Lieferant). Ergebnis: Anzahl geänderter Einträge."""
        n = 0
        for pid, aid, _, liste in self.zukauf_positionen(artikel_id):
            if aid != angebot_id:
                continue
            geaendert = False
            for e in liste:
                if e.get("artikel_id") != artikel_id:
                    continue
                neu = self.zukauf_stand(artikel_id, ((e.get("stand") or {}).get("bezug") or {}).get("lieferant"))
                if neu is not None and zukauf.stand_kennung(neu) != zukauf.stand_kennung(e.get("stand")):
                    e["stand"] = neu
                    geaendert = True
                    n += 1
            if geaendert:
                self.position_aendern(pid, "zukauf", json.dumps(liste, ensure_ascii=False))
        return n

    @schreibt
    def zukauf_importieren(self, zeilen, bemerkung="CSV-Import"):
        """Geprüfte Zeilen aus zukauf_csv.vorschau übernehmen (nur 'neu' und 'ändern'). Unbekannte Kategorien werden
        angelegt. Ergebnis: (neu, geändert)."""
        from .zukauf_csv import AENDERN, NEU
        je = {}
        for z in zeilen:
            if z.get("aktion") in (NEU, AENDERN):
                je[z["artikelnr"]] = z            # mehrere Lieferanten: Zeilen tragen denselben zusammengeführten Artikel
        kategorien = set(self.zukauf_kategorien())
        neu = geaendert = 0
        for z in je.values():
            kat = z["artikel"].get("kategorie")
            if kat and kat not in kategorien:
                self.neu("zukauf_kategorien", dict(name=kat, aktiv="ja"))
                kategorien.add(kat)
            vorhanden = self.con.execute("SELECT id FROM zukauf_artikel WHERE artikelnr=?",
                                         (z["artikelnr"],)).fetchone()
            self.zukauf_speichern(vorhanden[0] if vorhanden else None, z["artikel"], z["bezuege"], bemerkung)
            if vorhanden:
                geaendert += 1
            else:
                neu += 1
        return neu, geaendert

    @schreibt
    def kunden_importieren(self, zeilen):
        """Geprüfte Zeilen aus kunden_csv.vorschau übernehmen (nur 'neu' und 'ändern'), vorher geschützte Sicherung
        '_vor_Kundenimport'. Ergebnis: (neu, geändert, Pfad der Sicherung)."""
        from .kunden_csv import AENDERN, NEU, SPALTEN
        uebernehmen = [z for z in zeilen if z.get("aktion") in (NEU, AENDERN)]
        if not uebernehmen:
            return 0, 0, None
        pfad = self.sicherung(zusatz="vor_Kundenimport")
        neu = geaendert = 0
        with self.con:
            for z in uebernehmen:
                k = z["kunde"]
                vorhanden = self.con.execute("SELECT id FROM kunden WHERE kundennr=?", (k["kundennr"],)).fetchone()
                if vorhanden:
                    self.con.execute(f'UPDATE kunden SET {", ".join(chr(34) + n + chr(34) + "=?" for n in SPALTEN)} '
                                     "WHERE id=?", [k.get(n) for n in SPALTEN] + [vorhanden[0]])
                    geaendert += 1
                else:
                    self.con.execute(f'INSERT INTO kunden ({", ".join(chr(34) + n + chr(34) for n in SPALTEN)}) '
                                     f'VALUES ({", ".join("?" * len(SPALTEN))})', [k.get(n) for n in SPALTEN])
                    neu += 1
        return neu, geaendert, pfad

    @schreibt
    def stammdaten_ersetzen(self, daten, einstellungen, herkunft):
        """Alle Stammdatentabellen in einem Schritt ersetzen (z. B. Beispieldaten einer neuen Datei).
        daten: {Tabelle: [Zeile, …]}; einstellungen: {Name: Wert}, nur die genannten werden gesetzt."""
        with self.con:
            for t in TABELLEN:
                if t.name not in daten:
                    continue
                self.con.execute(f'DELETE FROM "{t.name}"')
                namen = [f.name for f in t.felder]
                self.con.executemany(
                    f'INSERT INTO "{t.name}" ({", ".join(chr(34) + n + chr(34) for n in namen)}) '
                    f'VALUES ({", ".join("?" * len(namen))})',
                    [[z.get(n) for n in namen] for z in daten[t.name]])
            for name, wert in einstellungen.items():
                self._einstellung_schreiben(name, wert)
            self._einstellung_schreiben("stammdaten_herkunft", herkunft)
            self._einstellung_schreiben("stammdaten_stand", datetime.datetime.now().isoformat(timespec="seconds"))

    @liest
    def kontext(self):
        """Stammdaten-Kontext für die Rechnung; neu gebaut nur, wenn sich Stammdaten geändert haben (Plan C2)."""
        from .materialindex import monat
        return self._zwischengespeichert("kontext " + monat(), self._kontext_bauen)     # Materialindex je Monat

    def _kontext_bauen(self):
        formen = [s.strip() for s in self.einstellung("profilformen").splitlines() if s.strip()]
        kategorien = [s.strip() for s in (self.einstellung("kategorien") or "").splitlines() if s.strip()]
        k = kontext_aus({t: self.zeilen(t) for t in ("profile", "werkstoffe", "maschinen", "oberflaechen",
                                                     "stundensaetze", "schneiddaten", "zukauf_kategorien",
                                                     "zukauf_lieferanten", "schweissverfahren",
                                                     "materialgruppen", "mail_vorlagen",
                                                     "qualitaetsstufen")},
                        formen, kategorien)
        k.listen = listen_aus(self.fracht_daten(), self.zeilen("kunden"))
        # MAT-012 (Roadmap Phase 2): Tonnenpreis = Basis + Materialindex des laufenden Monats (leere Tabelle: wie bisher)
        from . import materialindex
        k.werkstoffe = materialindex.anwenden(k.werkstoffe, self.zeilen("material_index"))
        return k

    @liest
    def tabellen(self):
        """Stammdaten, die die Rechnung braucht (Preise, Lieferlängen, Schneiddaten, Gewinde, Zusatzarbeiten, Stundensätze,
        Arbeitsschritte); neu gelesen nur, wenn sich Stammdaten geändert haben (Plan C2)."""
        return self._zwischengespeichert("tabellen", self._tabellen_bauen)

    def _tabellen_bauen(self):
        tab = {t: self.zeilen(t) for t in ("preise", "lieferlaengen", "schneiddaten", "gewinde", "zusatzarbeiten",
                                           "stundensaetze", "arbeitsschritte", "schweissverfahren",
                                           "schweiss_kennwerte", "schweiss_faktoren", "schweiss_regeln", "pruefregeln",
                                           "arbeitsgang_regeln", "verpackung", "angebotsregeln",
                                           "qualitaetsstufen")}
        tab["materialvorbereitung"] = self.zeilen("materialvorbereitung")      # Paket D (11.12.2026)
        # nur Materialien mit Verpackung bzw. Verpackungseinheit (klein halten: Prüfsumme der Stammdaten)
        tab["material_verpackung"] = [z for z in self.zeilen("materialstamm") if z.get("verpackung")]
        tab["material_ve"] = [z for z in self.zeilen("material_lieferanten") if z.get("ve_stangen")]
        tab["einstellungen"] = self.einstellungen()     # Händler-Mehrlänge im Materialpreis (rechnen.lieferstange_preis)
        # Artikel vom Typ Blech: Aufschlag Bleche des Angebots (zukauf.mit_angebotsaufschlag)
        # (nur die IDs lesen statt aller Artikelzeilen: gleiche Liste, Zukauf optional 23.11.2026)
        tab["blech_artikel"] = [r[0] for r in self.con.execute(
            "SELECT id FROM zukauf_artikel WHERE artikeltyp=? ORDER BY id", (zukauf.BLECH,))]
        return tab

    @liest
    def drehfraes_einstellungen(self):
        """Einstellungen des Dreh-/Frästeil-Richtpreises ('df_…', drehfraes_preis.EINSTELLUNGEN) und die Tabelle
        Dreh-/Fräs-Werkstoffe als 'werkstoffe' {ID: Zeile}."""
        from . import drehfraes_preis
        w = {n: self.einstellung(n) for n in drehfraes_preis.EINSTELLUNGEN}
        w["werkstoffe"] = {z["drehfraes_werkstoff_id"]: z for z in self.zeilen("drehfraes_werkstoffe")
                           if z.get("drehfraes_werkstoff_id")}
        return w

    @liest
    def blech_daten(self):
        """Daten des Blech-Editors für den Richtpreis je Staffelstufe (staffeln.blech_stand): werkstoffe {ID: Zeile},
        laser [Zeilen], einst {Einstellung: Wert}."""
        return dict(werkstoffe={z["blech_werkstoff_id"]: z for z in self.zeilen("blech_werkstoffe")
                                if z.get("blech_werkstoff_id")},
                    laser=self.zeilen("blechlaser"), einst=self.blech_einstellungen())

    @liest
    def blech_einstellungen(self):
        """Sätze des Blech-Editors (Einstellungen 'blech_…') und die K-Faktor-Tabelle (Schlüssel 'kfaktoren')."""
        from . import blech
        # Ausführung der Bohrungen (bohrbild.py): Arbeiten € je Stück für den Richtpreis
        arbeiten = {z["name"]: z.get("preis") for z in self.zeilen("zusatzarbeiten")
                    if z.get("name") and z.get("art") == "€/Stück"}
        return dict({n: self.einstellung(n) for n in blech.EINSTELLUNGEN}, kfaktoren=self.zeilen("blech_kfaktoren"),
                    bohr_preise=arbeiten)

    @liest
    def zeitbasis_vorgabe(self, maschinen_id):
        """Snapshot der Stundensätze und Zeitvorgaben für ein Angebot (rechnen.zeitbasis_aus)."""
        from .rechnen import zeitbasis_aus
        return zeitbasis_aus(maschinen_id, self.kontext(), self.tabellen())

    @schreibt
    def zeitbasis_speichern(self, angebot_id, zeitbasis):
        """Stundensätze und Zeitvorgaben eines Angebots setzen (None = wieder die aktuellen Stammdaten)."""
        with self.con:
            self.con.execute("UPDATE angebote SET zeitbasis=?, geaendert=? WHERE id=?",
                             (json.dumps(zeitbasis, ensure_ascii=False) if zeitbasis is not None else None,
                              self._jetzt(), angebot_id))

    @schreibt
    def preisbasis_speichern(self, angebot_id, preisbasis):
        """Festgeschriebene Materialpreise und Schneiddaten eines Angebots setzen (rechnen.preisbasis_aus;
        None = wieder die aktuellen Stammdaten)."""
        with self.con:
            self.con.execute("UPDATE angebote SET preisbasis=?, geaendert=? WHERE id=?",
                             (json.dumps(preisbasis, ensure_ascii=False) if preisbasis is not None else None,
                              self._jetzt(), angebot_id))

    @schreibt
    def laengenwahl_speichern(self, angebot_id, wahl):
        """Übernommene Lieferlängen eines Angebots {Gruppenschlüssel: Länge} (rechnen.laengen_schluessel;
        leer = alle Gruppen mit der Stangenlänge des Angebots)."""
        with self.con:
            self.con.execute("UPDATE angebote SET laengenwahl=?, geaendert=? WHERE id=?",
                             (json.dumps(wahl, ensure_ascii=False) if wahl else None, self._jetzt(), angebot_id))

    @schreibt
    def stangen_vorgabe_speichern(self, angebot_id, vorgabe):
        """Von Hand vorgegebene Stangen eines Angebots {Gruppenschlüssel: [[Länge, Anzahl], …]}
        (rechnen.laengen_schluessel, rechnen.stangen_vorgabe; leer = alle Gruppen mit beliebig vielen Stangen)."""
        vorgabe = {s: v for s, v in (vorgabe or {}).items() if v}
        with self.con:
            self.con.execute("UPDATE angebote SET stangen_vorgabe=?, geaendert=? WHERE id=?",
                             (json.dumps(vorgabe, ensure_ascii=False) if vorgabe else None, self._jetzt(), angebot_id))

    @schreibt
    def nesting_speichern(self, angebot_id, strategie=None, hand=None):
        """Verschachtelung je Abmessung (Nesting-Arbeitsplatz, Patrick 23.11.2026): strategie {laengen_schluessel:
        'A' … 'E' | 'bisher'}, hand {laengen_schluessel: [{laenge, rest, teile: [[ref, Länge], …]}]}; leer = wie
        bisher (Einstellung nesting_strategie)."""
        strategie = {s: v for s, v in (strategie or {}).items() if v}
        hand = {s: v for s, v in (hand or {}).items() if v}
        wert = dict(strategie=strategie, hand=hand) if strategie or hand else None
        with self.con:
            self.con.execute("UPDATE angebote SET nesting=?, geaendert=? WHERE id=?",
                             (json.dumps(wert, ensure_ascii=False) if wert else None, self._jetzt(), angebot_id))

    @schreibt
    def naht_stangen_speichern(self, angebot_id, wahl):
        """Nahtlage der Lieferstange je Stangengruppe {naht.gruppe_schluessel: 'Breitseite'/'Schmalseite'}
        (leer = aus den Teilen mit fester Naht)."""
        wahl = {s: w for s, w in (wahl or {}).items() if w}
        with self.con:
            self.con.execute("UPDATE angebote SET naht_stangen=?, geaendert=? WHERE id=?",
                             (json.dumps(wahl, ensure_ascii=False) if wahl else None, self._jetzt(), angebot_id))

    @schreibt
    def radien_speichern(self, angebot_id, radien):
        """Außenradius je Profil + Werkstoff im Angebot {naht.gruppe_schluessel: mm} (fehlt = Stammdaten/Norm)."""
        radien = {g: float(r) for g, r in (radien or {}).items() if isinstance(r, (int, float)) and r >= 0}
        with self.con:
            self.con.execute("UPDATE angebote SET radien=?, geaendert=? WHERE id=?",
                             (json.dumps(radien, ensure_ascii=False) if radien else None, self._jetzt(), angebot_id))

    @schreibt
    def rohrarten_speichern(self, angebot_id, rohrarten):
        """Rohrart je Profil + Werkstoff im Angebot {naht.gruppe_schluessel: Rohrart} (fehlt = Rohrart des Werkstoffs)."""
        from .stammdaten import ROHRARTEN
        rohrarten = {g: r for g, r in (rohrarten or {}).items() if r in ROHRARTEN}
        with self.con:
            self.con.execute("UPDATE angebote SET rohrarten=?, geaendert=? WHERE id=?",
                             (json.dumps(rohrarten, ensure_ascii=False) if rohrarten else None, self._jetzt(),
                              angebot_id))

    # -------------------------------------------------------------- Frachtkosten
    @liest
    def fracht_daten(self):
        """Fracht-Stammdaten für den Rechenkern {Kurzname: [Zeilen]} (fracht_daten.KURZ)."""
        return {kurz: self.zeilen(t) for t, kurz in KURZ.items()}

    @schreibt
    def fracht_beispiele_laden(self):
        """Beispiel-Frachtdaten (BEISPIEL) einfügen; vorhandene Zeilen mit gleichem Schlüssel bleiben.
        Ergebnis: Anzahl eingefügter Zeilen."""
        n = 0
        with self.con:
            for tabelle, zeilen in fracht_beispieldaten().items():
                namen = [f.name for f in ALLE_TABELLE[tabelle].felder]
                for z in zeilen:
                    c = self.con.execute(f'INSERT OR IGNORE INTO "{tabelle}" ({", ".join(chr(34) + x + chr(34) for x in namen)}) '
                                         f'VALUES ({", ".join("?" * len(namen))})', [z.get(x) for x in namen])
                    n += c.rowcount
        return n

    @schreibt
    def fracht_richtwerte_laden(self, absender_plz=None):
        """Richtwerte Palettenversand (fracht_richtwerte.py) übernehmen: alle Zeilen mit BEISPIEL oder RICHTWERT in
        der Bemerkung werden ersetzt, eigene Einträge bleiben (gleicher Schlüssel: der eigene gilt). Absender-PLZ
        (leer = Einstellung) muss eine deutsche PLZ sein; leere Absender-PLZ und Versandart werden gesetzt.
        Ergebnis: (entfernt, eingefügt)."""
        from .fracht_richtwerte import VERSANDART, richtwerte
        absender_plz = (absender_plz or self.einstellung("absender_plz") or "").strip()
        daten = richtwerte(absender_plz)              # ValueError bei unbekannter PLZ, vor jeder Änderung
        with self.con:
            weg, neu = self._richtwerte_schreiben(daten)
        if not self.einstellung("absender_plz"):
            self.einstellung_setzen("absender_plz", absender_plz)
        if (self.einstellung("fracht_versandart") or "Stückgut") == "Stückgut":
            self.einstellung_setzen("fracht_versandart", VERSANDART)
        return weg, neu

    def _zeilen_einfuegen(self, tabelle, zeilen):
        namen = [f.name for f in ALLE_TABELLE[tabelle].felder]
        n = 0
        for z in zeilen:
            n += self.con.execute(
                f'INSERT OR IGNORE INTO "{tabelle}" ({", ".join(chr(34) + x + chr(34) for x in namen)}) '
                f'VALUES ({", ".join("?" * len(namen))})', [z.get(x) for x in namen]).rowcount
        return n

    @schreibt
    def fracht_vorlagen_laden(self):
        """Tarifvorlagen (fracht_tarife.vorlagen: Listenpreise DHL/GLS/Hermes, Tariflücken MBE, UPS, FedEx, DPD,
        Cargoboard, Speditionen) anlegen. Vorhandene Einträge mit gleicher Kennung bleiben (der eigene gilt); Preise
        nur für neu angelegte Tarife. Ergebnis: Anzahl eingefügter Zeilen."""
        from .fracht_tarife import vorlagen
        v = vorlagen()
        n = 0
        with self.con:
            for tab in ("fracht_dienstleister", "fracht_laender", "fracht_zonen"):
                n += self._zeilen_einfuegen(tab, v[tab])
            neu = set()
            for t in v["fracht_tarife"]:
                if self._zeilen_einfuegen("fracht_tarife", [t]):
                    neu.add(t["tarif_id"])
                    n += 1
            n += self._zeilen_einfuegen("fracht_preise", [p for p in v["fracht_preise"] if p["tarif_id"] in neu])
        return n

    @schreibt
    def packmittel_vorlagen_laden(self):
        """Standard-Packmittel (fracht_tarife.packmittel: Europalette mit Aufsetzrahmen, Gitterbox, Rohrkartons,
        Sonderbehälter) anlegen, ohne Preise; vorhandene Kennungen bleiben. Ergebnis: Anzahl eingefügter Zeilen."""
        from .fracht_tarife import packmittel
        with self.con:
            return self._zeilen_einfuegen("fracht_lht", packmittel())

    @schreibt
    def fracht_preise_einlesen(self, zeilen):
        """Preisstaffeln aus einer CSV (fracht_daten.preise_csv_lesen) übernehmen: die Preise der enthaltenen Tarife
        werden ersetzt (vorher Sicherung 'vor_Frachtpreise_CSV'); ein Tarif mit Tarifbasis 'Tariflücke' oder ohne
        Basis wird 'Geschäftskundenangebot' mit Stand heute, sonst wird nur der Stand gesetzt. Ergebnis:
        (entfernt, eingefügt, Pfad der Sicherung)."""
        from .fracht_daten import LUECKE
        ids = sorted({z["tarif_id"] for z in zeilen if z.get("tarif_id")})
        if not ids:
            return 0, 0, None
        pfad = self.sicherung(zusatz="vor_Frachtpreise_CSV")
        heute = datetime.date.today().isoformat()
        weg = 0
        with self.con:
            for i in ids:
                weg += self.con.execute("DELETE FROM fracht_preise WHERE tarif_id=?", (i,)).rowcount
                basis = (self.con.execute("SELECT basis FROM fracht_tarife WHERE tarif_id=?", (i,)).fetchone()
                         or [None])[0]
                if not basis or basis == LUECKE:
                    self.con.execute("UPDATE fracht_tarife SET basis=?, stand=? WHERE tarif_id=?",
                                     ("Geschäftskundenangebot", heute, i))
                else:
                    self.con.execute("UPDATE fracht_tarife SET stand=? WHERE tarif_id=?", (heute, i))
            neu = self._zeilen_einfuegen("fracht_preise", zeilen)
        return weg, neu, pfad

    @schreibt
    def fracht_zonen_zuruecksetzen(self, absender_plz=None):
        """Frachtzonen und PLZ-Zuordnungen auf Standard (Richtwert-Zonen RW0A–RW4 und Inseln ab der Absender-PLZ,
        fracht_richtwerte.py) zurücksetzen: vorher geschützte Sicherung 'vor_Frachtzonen_Standard', dann alle Zonen
        und PLZ-Zuordnungen löschen (auch eigene) und die Standardzeilen einfügen. Die Preise des Richtwert-Tarifs
        werden passend neu geschrieben (Land DE, Dienstleister und Tarif angelegt, falls sie fehlen); andere Tarife,
        Zuschläge, Ladehilfsmittel und Angebote mit gespeicherter Tarifkopie bleiben unverändert.
        Ergebnis: (entfernt, eingefügt, Pfad der Sicherung)."""
        from .fracht_richtwerte import TARIF, TARIF_EIGEN, TARIF_PAKET, richtwerte
        absender_plz = (absender_plz or self.einstellung("absender_plz") or "").strip()
        daten = richtwerte(absender_plz)              # ValueError bei unbekannter PLZ, vor jeder Änderung
        pfad = self.sicherung(zusatz="vor_Frachtzonen_Standard")
        weg = neu = 0

        def einfuegen(tabelle, zeilen):
            namen = [f.name for f in ALLE_TABELLE[tabelle].felder]
            return sum(self.con.execute(
                f'INSERT OR IGNORE INTO "{tabelle}" ({", ".join(chr(34) + x + chr(34) for x in namen)}) '
                f'VALUES ({", ".join("?" * len(namen))})', [z.get(x) for x in namen]).rowcount for z in zeilen)
        with self.con:
            for tabelle in ("fracht_plz", "fracht_zonen"):
                weg += self.con.execute(f'DELETE FROM "{tabelle}"').rowcount
            weg += self.con.execute("DELETE FROM fracht_preise WHERE tarif_id IN (?, ?, ?)",
                                    (TARIF, TARIF_EIGEN, TARIF_PAKET)).rowcount
            for tabelle in ("fracht_laender", "fracht_dienstleister", "fracht_tarife"):
                einfuegen(tabelle, daten[tabelle])
            for tabelle in ("fracht_zonen", "fracht_plz", "fracht_preise"):
                neu += einfuegen(tabelle, daten[tabelle])
        if not self.einstellung("absender_plz"):
            self.einstellung_setzen("absender_plz", absender_plz)
        return weg, neu, pfad

    @liest
    def fracht_zonen_fremd(self):
        """Preiszeilen anderer Tarife (nicht Richtwert), deren Zone es nach dem Zurücksetzen nicht mehr gäbe: Anzahl
        (für die Sicherheitsabfrage)."""
        from .fracht_richtwerte import RINGE, TARIF
        standard = [z for z, *_ in RINGE] + ["RW-INSEL"]
        return self.con.execute(
            f'SELECT COUNT(*) FROM fracht_preise WHERE tarif_id<>? AND COALESCE(zone_id,\'\')<>\'\' AND zone_id NOT IN '
            f'({", ".join("?" * len(standard))})', [TARIF] + standard).fetchone()[0]

    @schreibt
    def plz_importieren(self, zeilen):
        """PLZ-Zuordnungen übernehmen (fracht_daten.plz_csv_lesen); gleicher Schlüssel (Land, PLZ von, PLZ bis,
        Richtung, Dienstleister, Kunde) wird ersetzt. Ergebnis: (neu, ersetzt)."""
        namen = [f.name for f in ALLE_TABELLE["fracht_plz"].felder]
        neu = ersetzt = 0
        with self.con:
            for z in zeilen:
                alt = self.con.execute(
                    "SELECT id FROM fracht_plz WHERE land=? AND plz_von=? AND COALESCE(plz_bis,'')=? AND "
                    "COALESCE(richtung,'')=? AND COALESCE(dienstleister,'')=? AND COALESCE(kundennr,'')=?",
                    [z.get("land"), z.get("plz_von")] + [z.get(x) or "" for x in ("plz_bis", "richtung", "dienstleister",
                                                                                    "kundennr")]).fetchone()
                if alt:
                    self.con.execute(f'UPDATE fracht_plz SET {", ".join(chr(34) + x + chr(34) + "=?" for x in namen)} '
                                     "WHERE id=?", [z.get(x) for x in namen] + [alt[0]])
                    ersetzt += 1
                else:
                    self.con.execute(f'INSERT INTO fracht_plz ({", ".join(chr(34) + x + chr(34) for x in namen)}) '
                                     f'VALUES ({", ".join("?" * len(namen))})', [z.get(x) for x in namen])
                    neu += 1
        return neu, ersetzt

    @schreibt
    def fracht_tarif_neue_version(self, tarif_id, ab):
        """Tarif mit Preisstaffeln kopieren: neue Tarif-ID '<alt>/<ab>', gültig ab `ab` (ISO); der alte Tarif
        bekommt 'gültig bis' am Vortag. Ergebnis: neue Tarif-ID."""
        alt = self.con.execute("SELECT * FROM fracht_tarife WHERE tarif_id=?", (tarif_id,)).fetchone()
        if alt is None:
            raise ValueError(f"Tarif {tarif_id} unbekannt.")
        alt = dict(alt)
        if alt.get("gueltig_ab") and ab <= alt["gueltig_ab"]:
            raise ValueError("Die neue Version muss nach dem Beginn der alten gelten.")
        basis = tarif_id.split("/")[0]
        neu_id, i = f"{basis}/{ab}", 2
        while self.con.execute("SELECT 1 FROM fracht_tarife WHERE tarif_id=?", (neu_id,)).fetchone():
            neu_id, i = f"{basis}/{ab}-{i}", i + 1
        vortag = (datetime.date.fromisoformat(ab) - datetime.timedelta(days=1)).isoformat()
        with self.con:
            werte = {k: v for k, v in alt.items() if k != "id"}
            werte.update(tarif_id=neu_id, gueltig_ab=ab, gueltig_bis=alt.get("gueltig_bis") if (
                alt.get("gueltig_bis") or "") > ab else None, version=ab[:7])
            self.con.execute(f'INSERT INTO fracht_tarife ({", ".join(chr(34) + k + chr(34) for k in werte)}) '
                             f'VALUES ({", ".join("?" * len(werte))})', list(werte.values()))
            self.con.execute("UPDATE fracht_tarife SET gueltig_bis=? WHERE id=?", (vortag, alt["id"]))
            for p in self.con.execute("SELECT * FROM fracht_preise WHERE tarif_id=?", (tarif_id,)).fetchall():
                w = {k: v for k, v in dict(p).items() if k != "id"}
                w["tarif_id"] = neu_id
                self.con.execute(f'INSERT INTO fracht_preise ({", ".join(chr(34) + k + chr(34) for k in w)}) '
                                 f'VALUES ({", ".join("?" * len(w))})', list(w.values()))
        return neu_id

    def _fracht_auto(self, angebot_id):
        """Angebot, Positionen, Positionswerte und neue automatische Frachtberechnung (ohne zu speichern)."""
        from . import fracht_angebot
        from .angebot import aktiv
        from .rechnen import position_werte
        a = self.angebot(angebot_id)
        pos = self.positionen(angebot_id)
        k, tab = self.kontext(), self.tabellen()
        werte = [position_werte(p, a, k, tab) if aktiv(p) else None for p in pos]
        einst = self.fracht_einst()
        return a, pos, werte, lambda: fracht_angebot.auto_rechnen(self.fracht_daten(), a, pos, werte,
                                                                  self.kunde(a.get("kundennr")), einst)

    @liest
    def fracht_einst(self):
        """Einstellungen der automatischen Fracht (Absender, Versandart, Ladungsträger, Paletten) für
        fracht_angebot.auto_rechnen; auch für die Fracht einer Staffelstufe (C-2026-005 P5)."""
        from . import fracht_angebot
        return {n: self.einstellung(n) for n in ("absender_plz", "absender_land", "fracht_versandart",
                                                 "fracht_lht_standard", "fracht_lht_langgut", "fracht_umwegfaktor")
                + fracht_angebot.PALETTEN_EINST}

    def _fracht_auto_speichern(self, angebot_id, d):
        from . import fracht_angebot
        self.angebot_aendern(angebot_id, "fracht_sendung", json.dumps(d, ensure_ascii=False, default=str))
        self.angebot_aendern(angebot_id, "fracht_modus", fracht_angebot.BERECHNET)
        self.angebot_aendern(angebot_id, "fracht", d.get("gesamt"))

    @schreibt
    def fracht_auto_aktualisieren(self, angebot_id):
        """'Fracht automatisch berechnen': Zone, Tarif und Tarifkopie mit den aktuellen Frachtdaten neu festhalten
        (beim Setzen des Hakens, Ändern der Ziel-PLZ oder des Kunden). Ergebnis: Frachtberechnung (dict)."""
        d = self._fracht_auto(angebot_id)[3]()
        self._fracht_auto_speichern(angebot_id, d)
        return d

    @schreibt
    def fracht_auto_nachfuehren(self, angebot_id, angebot=None):
        """Nach jeder Änderung am Angebot (Haken gesetzt): Fracht mit der Tarifkopie neu rechnen und ins Feld
        Frachtkosten schreiben (leer, solange sie nicht berechnet werden kann). Ohne Tarifkopie (noch nicht
        berechnet, Fehler) wird ganz neu gerechnet, z. B. sobald Gewicht oder Versandart da sind.
        Gespeichert wird nur, was sich ändert. Ergebnis: True = geändert."""
        from . import fracht_angebot
        a = angebot if angebot is not None else self.angebot(angebot_id)
        if not a or not fracht_angebot.auto(a) or fracht_angebot.modus(a) != fracht_angebot.BERECHNET:
            return False
        a, pos, werte, neu = self._fracht_auto(angebot_id)
        d = fracht_angebot.daten(a)
        if not d or not d.get("snapshot"):
            d2 = json.loads(json.dumps(neu(), ensure_ascii=False, default=str))
            if d2 == d and d2.get("gesamt") == a.get("fracht"):
                return False
            self._fracht_auto_speichern(angebot_id, d2)
            return True
        x = fracht_angebot.stufe_details(a, pos, werte)
        b = round(x["betrag"], 2) if x["betrag"] is not None else None
        # Betrag, Text und Grund gehören zusammen (C-2026-004 P1, Befund R6): sonst nennt die gespeicherte
        # Frachtberechnung noch die alte Ladung, und der Grund „Packplan gilt nicht“ ginge verloren
        # ohne aktuellen Betrag (z. B. Gewicht fehlt) nie den alten Text stehen lassen, sondern den Grund nennen
        d2 = dict(d, gesamt=b, text=(x["text"] or d.get("text") or "") if b is not None
                  else (x.get("fehler") or "Fracht nicht berechnet"))
        grund = fracht_angebot.plan_nicht_genutzt(d, pos, werte, fracht_angebot.packplan_der(d, pos, werte)[2])
        d2["hinweise"] = [h for h in d.get("hinweise") or () if not str(h).startswith("automatische Packung:")]
        if grund:
            d2["hinweise"].insert(0, grund)
        geaendert = False
        if d2 != d:
            self.angebot_aendern(angebot_id, "fracht_sendung", json.dumps(d2, ensure_ascii=False, default=str))
            geaendert = True
        if b != a.get("fracht"):
            self.angebot_aendern(angebot_id, "fracht", b)
            geaendert = True
        return geaendert

    @schreibt
    def fracht_kalkulation_speichern(self, ergebnis, bezeichnung="", angebot_id=None):
        """Abgeschlossene Frachtkalkulation mit allen verwendeten Tarifwerten (Snapshot) in die Historie."""
        from . import VERSION
        with self.con:
            return self.con.execute(
                "INSERT INTO fracht_kalkulationen (datum, angebot_id, bezeichnung, eingaben, ergebnis, gesamt, programm) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (self._jetzt(), angebot_id, bezeichnung, json.dumps(ergebnis.get("eingaben"), ensure_ascii=False),
                 json.dumps(ergebnis, ensure_ascii=False, default=str), ergebnis.get("gesamt"), VERSION)).lastrowid

    @liest
    def fracht_kalkulationen(self):
        """Historie, neueste zuerst: id, datum, bezeichnung, angebot_id, gesamt und das gespeicherte Ergebnis."""
        out = []
        for r in self.con.execute("SELECT * FROM fracht_kalkulationen ORDER BY datum DESC, id DESC"):
            z = dict(r)
            z["ergebnis"] = json.loads(z["ergebnis"]) if z.get("ergebnis") else {}
            z["eingaben"] = json.loads(z["eingaben"]) if z.get("eingaben") else {}
            out.append(z)
        return out

    # -------------------------------------------------------------- Kunden
    @liest
    def kunde(self, kundennr):
        """Kundenzeile zur Kundennummer oder None."""
        if kundennr in (None, ""):
            return None
        r = self.con.execute("SELECT * FROM kunden WHERE kundennr=?", (kundennr,)).fetchone()
        return dict(r) if r else None

    @liest
    def zahlungsbedingungen(self, kundennr=None):
        """Skonto [%], Skontofrist und Zahlungsziel für ein neues Angebot: Werte des Kunden, fehlende aus den
        Einstellungen."""
        k = self.kunde(kundennr) or {}
        return {n: k[n] if k.get(n) is not None else self.einstellung(n) for n in ZAHLUNG}

    @liest
    def kalkulation_vorgaben(self):
        """Kalkulationswerte für ein Angebot aus den Einstellungen (Prozentwerte in %)."""
        out = {}
        for f in KALKULATION:
            w = self.einstellung(f.name)
            if isinstance(w, (int, float)):
                out[f.name] = round(w * 100, 4) if f.name in KALK_PROZENT else w
        from .rechnen import gewinn_stufen
        if gewinn_stufen(self.einstellungen()):
            out["gewinn"] = None        # gestaffelter Gewinn: neue Angebote ohne eigenen Gewinn, sonst gälte der feste
        return out

    @liest
    def lieferzeit_vorgabe(self, datum=None):
        """Lieferzeit für ein neues Angebot aus den Einstellungen; ein ungültiger Wert dort bleibt leer."""
        art = self.einstellung("lieferzeit_art") or None
        try:
            wert = lieferzeit_wert(art, self.einstellung("lieferzeit_wert"), datum)
        except ValueError:
            wert = None
        return dict(lieferzeit_art=art, lieferzeit_wert=wert,
                    lieferzeit_zusatz=(self.einstellung("lieferzeit_zusatz") or "").strip() or None)

    @schreibt
    def kalkulation_zuruecksetzen(self, angebot_id):
        """Kalkulationswerte, Stundensätze und Zeitvorgaben des Angebots wieder auf die Einstellungen setzen."""
        for n, w in self.kalkulation_vorgaben().items():
            self.angebot_aendern(angebot_id, n, w)
        self.zeitbasis_speichern(angebot_id, self.zeitbasis_vorgabe(self.angebot(angebot_id).get("maschine")))

    @schreibt
    def kunde_uebernehmen(self, angebot_id, kundennr):
        """Kundennummer ins Angebot; steht sie im Kundenstamm, auch Name und Zahlungsbedingungen.
        Ergebnis: Kundenzeile oder None."""
        k = self.kunde(kundennr)
        a = self.angebot(angebot_id) or {}
        self.angebot_aendern(angebot_id, "kundennr", kundennr)
        if k:
            self.angebot_aendern(angebot_id, "kunde", k["name"])
            for n, w in self.zahlungsbedingungen(kundennr).items():
                self.angebot_aendern(angebot_id, n, w)
        # Kundenverwaltung: Hauptansprechpartner und Standard-Lieferadresse des neuen Kunden (ohne Kunde leer)
        kunden_daten.angebot_kunde_setzen(self, angebot_id, kundennr if k else None)
        geaendert = self.kundenvorgaben_anwenden(angebot_id, a, kundennr)
        if k:
            k["vorgaben"] = geaendert
        return k

    @liest
    def kopf_vorgaben(self, datum=None):
        """Werte der Felder aus kundenvorgabe.FELDER, wie ein neues Angebot sie aus den Einstellungen bekommt."""
        kv = self.kalkulation_vorgaben()
        return dict(maschine=self.einstellung("standard_maschine"), stange=self.einstellung("standard_stange"),
                    gewinn=kv.get("gewinn"), gewinn_material=kv.get("gewinn_material"), zeugnis_31=None, englisch=None,
                    material_vorgabe=None,
                    **self.lieferzeit_vorgabe(datum))

    @schreibt
    def kundenvorgaben_anwenden(self, angebot_id, alt, kundennr):
        """Kundenvorgaben (W2) nach dem Wechsel auf kundennr: ein Feld wird nur ersetzt, solange es leer ist oder die
        Vorgabe der Einstellungen bzw. des Kunden aus alt (Kopf vor dem Wechsel) hat. Ohne Vorgabe des neuen Kunden
        gilt wieder die Einstellung. Ergebnis: Titel der geänderten Felder."""
        from .kundenvorgabe import ersetzen, kopfwerte
        einst = self.kopf_vorgaben(alt.get("datum"))
        frueher = kopfwerte(self, alt.get("kundennr"), alt.get("datum")) if alt.get("kundennr") != kundennr else {}
        neu = {**einst, **kopfwerte(self, kundennr, alt.get("datum"))}
        aenderung = ersetzen(alt, neu, einst, frueher)
        titel = {f.name: f.titel for f in KOPF}
        geaendert = []
        for n in ("maschine", "stange", "gewinn", "gewinn_material", "zeugnis_31", "englisch", "material_vorgabe", "lieferzeit_art",
                  "lieferzeit_wert", "lieferzeit_zusatz"):
            if n in aenderung:
                try:
                    self.angebot_aendern(angebot_id, n, aenderung[n])
                except ValueError:
                    continue
                t = "Lieferzeit" if n.startswith("lieferzeit") else titel[n].split(" [")[0]
                if t not in geaendert:
                    geaendert.append(t)
        return geaendert

    # -------------------------------------------------------------- Angebote
    @liest
    def angebote(self, suche="", seit=None, dazu=()):
        """Übersicht: Kopf, Anzahl Positionen und Teile, Zeitpunkt der Optimierung.
        seit (ISO-Datum, Zeitraum der Angebotsliste, Patrick 29.10.2026): nur Angebote mit Datum oder Änderung ab
        diesem Tag (_im_zeitraum) und dazu die, die trotzdem sichtbar bleiben können (Entwurf/Verschickt wegen der
        Wiedervorlage, Beauftragt wegen des Versands, mit _schein; dazu: IDs, z. B. geöffnete); die Auswahl trifft
        AngeboteSeite. Mit Suche: immer alle."""
        zeitraum = bool(seit) and not suche
        sql = ("SELECT a.id, a.nummer, a.kundennr, a.kunde, a.datum, a.maschine, a.geaendert, a.optimiert_am, "
               "a.nachkalkulation IS NOT NULL AS nachkalkuliert, a.nachkalkulation AS _nk, a.vk_netto, a.vk_gewinn, a.gewinn, a.kundenreferenz, a.stand, a.vorgang, a.vk_am, a.bearbeiter, a.fremd, a.ersetzt_durch, a.auftragsnr, a.liefertermin, a.liefertermin_frei_haus, a.versand AS _versand, a.zusatz AS _zusatz, a.staffel_bezug AS _sb, "
               + ("(a.datum >= ? OR a.geaendert >= ?) AS _im_zeitraum, a.palettenschein AS _schein, " if zeitraum else "")
               + "COUNT(p.id) AS positionen, COALESCE(SUM(p.stueck), 0) AS teile FROM angebote a "
               "LEFT JOIN positionen p ON p.angebot_id = a.id AND p.alt_kennung IS NULL")  # ohne Alternativen (C-2026-007)
        werte = [seit, seit] if zeitraum else []
        if suche:
            # ohne Groß-/Kleinschreibung (Patrick 20.11.2026; LIKE unterscheidet sie in PostgreSQL)
            sql += (" WHERE " + " OR ".join(f"suchtext(a.{s}) LIKE suchtext(?)" for s in (
                        "nummer", "kunde", "kundennr", "bemerkung", "auftragsnr", "kundenreferenz"))
                    + " OR a.id IN (SELECT angebot_id FROM positionen WHERE suchtext(artikel) LIKE suchtext(?) "
                    "OR suchtext(bezeichnung) LIKE suchtext(?))")
            werte = [f"%{suche}%"] * 8
            pp = self._ppease_treffer(suche)        # PPEASE-Nummer (Zusatzdaten, Patrick 30.11.2026)
            if pp:
                sql += f" OR a.id IN ({','.join('?' * len(pp))})"
                werte += pp
        elif zeitraum:
            sql += (" WHERE a.datum >= ? OR a.geaendert >= ? OR (COALESCE(a.ersetzt_durch, '') = '' AND "
                    "COALESCE(NULLIF(a.vorgang, ''), 'Entwurf') IN ('Entwurf', 'Verschickt', 'Beauftragt'))"
                    + (f" OR a.id IN ({','.join('?' * len(dazu))})" if dazu else ""))
            werte += [seit, seit, *dazu]
        sql += " GROUP BY a.id ORDER BY a.datum DESC, a.id DESC"
        from .nachkalkulation import erfasst
        zeilen = []
        for r in self.con.execute(sql, werte):
            z = dict(r)
            v = z.pop("_versand")   # Versandverlauf: Wiedervorlage und Nachfassen (cockpit.verlauf)
            try:
                z["versand"] = json.loads(v) if v else []
            except ValueError:
                z["versand"] = []
            z["ppease"] = _ppease_nummer(z.pop("_zusatz"))     # Spalte PPEASE-Nr. (Patrick 30.11.2026)
            sb = z.pop("_sb")       # Einzelangebot einer Stufe (C-2026-005 P6-F): Einrückung, Filter, Auswertungen
            if sb and "haupt_nummer" in sb:
                from .staffeln import bezug_lesen
                b = bezug_lesen(sb)
                if b.get("haupt_nummer"):
                    z["staffel"] = dict(haupt_nummer=b["haupt_nummer"], kennung=b.get("kennung"))
            nk = z.pop("_nk")      # ist_erfasst: echte Ist-Werte (nicht nur eine Bemerkung), Filter Nachkalkulation offen
            z["ist_erfasst"] = bool(nk) and erfasst(json.loads(nk))
            if zeitraum:
                z["_im_zeitraum"] = bool(z["_im_zeitraum"])
            zeilen.append(z)
        return zeilen

    def _ppease_treffer(self, suche):
        """IDs der Angebote, deren PPEASE-Nummer (Zusatzdaten 'ppease') den Suchtext enthält, ohne Groß-/Kleinschreibung.
        Nur die Nummer zählt, nicht der übrige Inhalt der Zusatzdaten."""
        s = str(suche or "").strip().casefold()
        if not s:
            return []
        return [r[0] for r in self.con.execute("SELECT id, zusatz FROM angebote WHERE zusatz LIKE ?", ('%"ppease"%',))
                if s in _ppease_nummer(r[1]).casefold()]

    @liest
    def angebote_anzahl(self):
        return self.con.execute("SELECT COUNT(*) FROM angebote").fetchone()[0]

    @liest
    def vorgang(self, angebot_id):
        """Nur der Vorgang eines Angebots (wie angebot(id)["vorgang"], ohne Schnittplan und Staffeln zu lesen)."""
        r = self.con.execute("SELECT vorgang FROM angebote WHERE id=?", (angebot_id,)).fetchone()
        return r[0] if r else None

    @liest
    def angebot(self, angebot_id):
        r = self.con.execute("SELECT * FROM angebote WHERE id=?", (angebot_id,)).fetchone()
        if r is None:
            return None
        a = dict(r)
        a.pop("uid", None)                  # Kennung für den Abgleich (teilen.py), nicht für die Anzeige
        a["ergebnis"] = json.loads(ergebnis_text(a["ergebnis"])) if a["ergebnis"] else None
        a["staffelpreise"] = json.loads(a["staffelpreise"]) if a.get("staffelpreise") else None
        a["nachkalkulation"] = json.loads(a["nachkalkulation"]) if a.get("nachkalkulation") else None
        a["zeitbasis"] = json.loads(a["zeitbasis"]) if a.get("zeitbasis") else None
        a["preisbasis"] = json.loads(a["preisbasis"]) if a.get("preisbasis") else None
        a["laengenwahl"] = json.loads(a["laengenwahl"]) if a.get("laengenwahl") else None
        a["stangen_vorgabe"] = json.loads(a["stangen_vorgabe"]) if a.get("stangen_vorgabe") else None
        # Verschachtelung (Schema 104): kopf['nesting'] {Abmessung: Strategie}, kopf['stangen_hand'] {Abmessung: Stangen}
        nst = json.loads(a.pop("nesting")) if a.get("nesting") else {}
        a["nesting"] = nst.get("strategie") or None
        a["stangen_hand"] = nst.get("hand") or None
        a["erp_preise"] = json.loads(a["erp_preise"]) if a.get("erp_preise") else None
        a["naht_stangen"] = json.loads(a["naht_stangen"]) if a.get("naht_stangen") else None
        a["radien"] = json.loads(a["radien"]) if a.get("radien") else None
        a["rohrarten"] = json.loads(a["rohrarten"]) if a.get("rohrarten") else None
        a["versand"] = json.loads(a["versand"]) if a.get("versand") else []
        if "staffel_bezug" in a:            # C-2026-005 P6-A (Schema 113)
            from .staffeln import bezug_lesen
            a["staffel_bezug"] = bezug_lesen(a["staffel_bezug"])
        try:
            a["zusatz"] = json.loads(a["zusatz"]) if a.get("zusatz") else {}
        except ValueError:
            a["zusatz"] = {}
        return a

    def _jetzt(self):
        return datetime.datetime.now().isoformat(timespec="seconds")

    @liest
    def neuer_kopf(self, kopf=None):
        """Angebotskopf mit den Vorgaben für ein neues Angebot (Bearbeiter, Datum, Kundenvorgaben, Maschine, Stange,
        Zahlung, Kalkulation, Lieferzeit), ohne zu speichern und ohne Nummer (auch für den Schnellpreis)."""
        kopf = dict(kopf or {})
        kuerzel = kuerzel_sauber(self.einstellung("benutzer_kuerzel"))
        if kuerzel:
            kopf.setdefault("bearbeiter", kuerzel)
        kopf.setdefault("datum", datetime.date.today().isoformat())
        from .kundenvorgabe import kopfwerte          # Vorgaben des Kunden (W2) vor den Einstellungen
        for n, w in kopfwerte(self, kopf.get("kundennr"), kopf["datum"]).items():
            kopf.setdefault(n, w)
        kopf.setdefault("maschine", self.einstellung("standard_maschine"))
        kopf.setdefault("stange", self.einstellung("standard_stange"))
        k = self.kunde(kopf.get("kundennr"))
        if k and not kopf.get("kunde"):
            kopf["kunde"] = k["name"]
        for n, w in self.zahlungsbedingungen(kopf.get("kundennr")).items():
            kopf.setdefault(n, w)
        for n, w in self.kalkulation_vorgaben().items():
            kopf.setdefault(n, w)
        for n, w in self.lieferzeit_vorgabe(kopf.get("datum")).items():
            kopf.setdefault(n, w)
        kopf.setdefault("fracht_umlage", UMLAGE_NEU)     # neue Angebote: nach Gewicht; Kopien behalten ihren Wert
        return kopf

    @schreibt
    def angebot_neu(self, kopf=None, zaehler=True):
        """Neues Angebot mit Vorgaben aus den Einstellungen; Nummer aus dem gemeinsamen Nummernkreis (nummern.py).
        zaehler=False: die Nummer steht fest (z. B. neue Fassung 2026-00042-2), die letzte Nummer bleibt."""
        kopf = dict(kopf or {})
        zusatz = kopf.pop("zusatz", None)       # Zusatzdaten gleich mit anlegen (C-2026-001 Paket 2a: uebergabe_id)
        automatisch = not kopf.get("nummer")
        # Systemaudit 03.12.2026 (Messbericht E-1): mehrere Fenster/Prozesse auf derselben PostgreSQL-Datenbank nahmen
        # gleichzeitig dieselbe nächste Nummer; bei 25 gleichzeitigen scheiterten bis 85 von 100 nach 50 Versuchen.
        # Lokale Nummernvergabe (kein Server, kein Notbetrieb, kein gemeinsamer Ordner) daher unter einer Zeilensperre:
        # Nummer suchen und Angebot anlegen in EINER Transaktion, die Sperre hält bis zum Bestätigen.
        sperre = automatisch and self.con.art == "postgres" and getattr(self, "server", None) is None \
            and getattr(self, "notbetrieb", None) is None and not teilen.aktiv(self)
        if automatisch:
            # mit Sperre sucht erst die Transaktion die Nummer (C-2026-008 C8-06: vorher zusätzlich hier, umsonst)
            kopf["nummer"] = "" if sperre else nummern.neue_nummer(self, kopf.get("datum"))
        kopf = self.neuer_kopf(kopf)
        namen = [f.name for f in KOPF if f.name in kopf]
        werte = [kopf[n] for n in namen]
        if zusatz:
            namen, werte = namen + ["zusatz"], werte + [json.dumps(zusatz, ensure_ascii=False)]
        zb = kopf.get("zeitbasis") or self.zeitbasis_vorgabe(kopf.get("maschine"))     # Snapshot beim Anlegen
        for versuch in range(50):
            try:
                with self.con:
                    if sperre:
                        self.con.execute("INSERT INTO einstellungen (name, wert) VALUES (?, ?) ON CONFLICT (name) "
                                         "DO NOTHING", ("letzte_angebotsnummer", json.dumps(EINSTELLUNG["letzte_angebotsnummer"].vorgabe)))
                        self.con.execute("SELECT wert FROM einstellungen WHERE name=? FOR UPDATE",
                                         ("letzte_angebotsnummer",))
                        kopf["nummer"] = werte[namen.index("nummer")] = nummern.neue_nummer(self, kopf.get("datum"))
                    i = self.con.execute(
                        f'INSERT INTO angebote ({", ".join(namen)}, zeitbasis, angelegt, geaendert) VALUES '
                        f'({", ".join("?" * len(namen))}, ?, ?, ?)',
                        werte + [json.dumps(zb, ensure_ascii=False)] + [self._jetzt()] * 2).lastrowid
                    if zaehler and not nummern.vorlaeufig(kopf["nummer"]):
                        self._einstellung_schreiben("letzte_angebotsnummer", kopf["nummer"])
                return i
            except sqlite3.IntegrityError as e:
                # selbst vergebene Nummer: hat ein zweites Fenster sie im selben Augenblick genommen, die nächste
                # (Lasttest Phase 8); eine vorgegebene Nummer bleibt ein Fehler. Erkannt an der Meldung der Datenbank
                # (Spalte nummer) oder an der vorhandenen Zeile: die Gegenprüfung allein sah unter 25 gleichzeitigen
                # Benutzern die Zeile des anderen nicht immer (Lasttest 19.11., 1 von 99).
                if not automatisch or ("nummer" not in str(e).lower() and self.con.execute(
                        "SELECT 1 FROM angebote WHERE nummer=?", (kopf["nummer"],)).fetchone() is None):
                    raise ValueError(f"Angebotsnummer '{kopf['nummer']}' gibt es schon.")
                kopf["nummer"] = nummern.neue_nummer(self, kopf.get("datum"))
                werte[namen.index("nummer")] = kopf["nummer"]
        raise ValueError(f"Angebotsnummer '{kopf['nummer']}' gibt es schon.")

    @schreibt
    def angebot_aendern(self, angebot_id, feld, wert, version=None, erwartet=_OHNE):
        """Ein Feld des Angebotskopfs ändern. version/erwartet: optimistische Sperre (_konflikt_pruefen). Gibt die
        neue Versionsnummer des Angebots zurück."""
        if feld not in {f.name for f in KOPF}:
            raise KeyError(feld)
        if feld == "nummer" and not wert:
            raise ValueError("Die Angebotsnummer darf nicht leer sein.")
        lieferzeit_neu = _OHNE
        if feld in ("lieferzeit_art", "lieferzeit_wert"):     # Wert passend zur Art prüfen (ValueError mit Meldung)
            a = self.con.execute("SELECT lieferzeit_art, lieferzeit_wert, datum FROM angebote WHERE id=?",
                                 (angebot_id,)).fetchone()
            if feld == "lieferzeit_wert":
                wert = lieferzeit_wert(a["lieferzeit_art"], wert, a["datum"])
            else:
                try:                                       # andere Art: alter Wert nur, wenn er weiter passt
                    lieferzeit_neu = lieferzeit_wert(wert, a["lieferzeit_wert"], a["datum"])
                except ValueError:
                    lieferzeit_neu = None
        try:
            with self.con:
                self._konflikt_pruefen("angebote", angebot_id, feld, wert, version, erwartet)
                if lieferzeit_neu is not _OHNE:
                    self.con.execute("UPDATE angebote SET lieferzeit_wert=? WHERE id=?", (lieferzeit_neu, angebot_id))
                self.con.execute(f'UPDATE angebote SET "{feld}"=?, geaendert=? WHERE id=?',
                                 (wert, self._jetzt(), angebot_id))
                if feld == "maschine":          # andere Maschine: deren Stundensatz, Rüstzeit, Stangenwechsel
                    zb = self.con.execute("SELECT zeitbasis FROM angebote WHERE id=?", (angebot_id,)).fetchone()[0]
                    if zb:
                        zb = json.loads(zb)
                        zb["maschine"] = self.zeitbasis_vorgabe(wert)["maschine"]
                        self.con.execute("UPDATE angebote SET zeitbasis=? WHERE id=?",
                                         (json.dumps(zb, ensure_ascii=False), angebot_id))
        except sqlite3.IntegrityError:
            raise ValueError(f"Angebotsnummer '{wert}' gibt es schon.")
        return self.version("angebote", angebot_id)

    @schreibt
    def angebot_kopieren(self, angebot_id, kundennr=None, nummer=None):
        """Kopie mit neuer Nummer und heutigem Datum. kundennr: anderer Kunde (Name und Zahlungsbedingungen
        aus dem Kundenstamm, sonst bleibt nur die Nummer); None = gleicher Kunde. nummer: feste Nummer (neue
        Fassung, angebot_fassung): Stundensätze nach den Einstellungen, Zähler der Angebotsnummern unberührt."""
        a = self.angebot(angebot_id)
        kopf = {f.name: a[f.name] for f in KOPF if f.name not in ("nummer", "bearbeiter")}     # Kopie: eigene Nummer
        kopf["datum"] = datetime.date.today().isoformat()
        if nummer:
            kopf["nummer"] = nummer
        else:
            kopf["zeitbasis"] = a.get("zeitbasis")  # gleiche Stundensätze; ältere Angebote: aktuelle Vorgaben
        if kundennr is not None and kundennr != a.get("kundennr"):
            k = self.kunde(kundennr)
            kopf["kundennr"] = kundennr or None
            kopf["kunde"] = k["name"] if k else None
            kopf.update(self.zahlungsbedingungen(kundennr))
            for n in ("kunde_ansprech_uid", "kunde_ansprech", "liefer_uid", "lieferadresse"):
                kopf.pop(n, None)
        neu = self.angebot_neu(kopf, zaehler=not nummer)
        if kundennr is not None and kundennr != a.get("kundennr") and kundennr:
            kunden_daten.angebot_kunde_setzen(self, neu, kundennr)
        if a.get("laengenwahl"):                    # übernommene Lieferlängen gelten auch für die Kopie
            self.laengenwahl_speichern(neu, a["laengenwahl"])
        if a.get("stangen_vorgabe"):                # von Hand vorgegebene Stangen ebenso
            self.stangen_vorgabe_speichern(neu, a["stangen_vorgabe"])
        if a.get("nesting") or a.get("stangen_hand"):   # Verschachtelung je Abmessung ebenso
            self.nesting_speichern(neu, a.get("nesting"), a.get("stangen_hand"))
        if a.get("naht_stangen"):                   # Nahtlage der Lieferstangen ebenso
            self.naht_stangen_speichern(neu, a["naht_stangen"])
        if a.get("radien"):                         # Außenradien je Profil + Werkstoff ebenso
            self.radien_speichern(neu, a["radien"])
        if a.get("rohrarten"):                      # Rohrart je Profil + Werkstoff ebenso
            self.rohrarten_speichern(neu, a["rohrarten"])
        for satz, d in self.satz_daten(angebot_id).items():     # Steckverbindungen je Satz (über die Kennung)
            self.satz_daten_speichern(neu, satz, d)
        from . import zusatz_global         # allgemeine Zusatzarbeiten und ihre Darstellung (23.11.2026)
        for schl in (zusatz_global.SCHLUESSEL, zusatz_global.SCHLUESSEL_DARSTELLUNG):
            if (a.get("zusatz") or {}).get(schl):
                self.zusatz_setzen(neu, schl, a["zusatz"][schl])
        netze = self.netze(angebot_id)
        ids = {}
        for p in self.positionen(angebot_id, mit_alternativen=True):    # Alternativen gehören zur Kopie/Fassung
            i = self.position_neu(neu, p)
            ids[p["id"]] = i
            if p["id"] in netze:
                self.netz_speichern(i, netze[p["id"]])
        self._packplan_umschluesseln(neu, a, ids)
        stufen = {st["id"]: self.staffel_stufe_neu(neu, st) for st in self.staffel_stufen(angebot_id)}
        for st in self.staffeln(angebot_id):
            self.staffel_neu(neu, dict(st, stufe_id=stufen.get(st.get("stufe_id"))))
        return neu

    def _packplan_umschluesseln(self, angebot_id, alt, ids):
        """Packplan der Kopie auf die neuen Positions-IDs umstellen (C-2026-004 P1, Befund R7): sonst wäre er in jeder
        Kopie sofort veraltet. ids = {alte ID: neue ID}."""
        from . import fracht_angebot, packplan
        d = fracht_angebot.daten(alt)
        if not d or not d.get("packplan"):
            return
        plan = packplan.umschluesseln(d["packplan"], ids)
        d = dict(d, packplan=plan) if plan else {k: v for k, v in d.items() if k != "packplan"}
        self.angebot_aendern(angebot_id, "fracht_sendung", json.dumps(d, ensure_ascii=False, default=str))

    @liest
    def fassung_nummer(self, angebot_id):
        """Nummer der nächsten Fassung (Plan Arbeitsabläufe W10): Nummer ohne Zusatz + '-2', '-3' … (höchste
        vorhandene Fassung + 1)."""
        a = self.angebot(angebot_id)
        basis = a.get("fassung_basis") or a["nummer"]
        hoch = 1
        for (nr,) in self.con.execute("SELECT nummer FROM angebote WHERE nummer LIKE ?", (basis + "-%",)):
            rest = str(nr)[len(basis) + 1:]
            if rest.isdigit():
                hoch = max(hoch, int(rest))
        return f"{basis}-{hoch + 1}"

    @schreibt
    def angebot_fassung(self, angebot_id):
        """Neue Fassung (W10): Kopie mit gleicher Nummer und Zusatz -2, -3 …, gleichem Kunden, heutigem Datum und den
        aktuellen Preisen und Stundensätzen (nichts festgeschrieben); Vorgang Entwurf. Die bisherige Fassung bekommt
        ersetzt_durch = neue Nummer. Ergebnis: ID der neuen Fassung."""
        a = self.angebot(angebot_id)
        nummer = self.fassung_nummer(angebot_id)
        neu = self.angebot_kopieren(angebot_id, nummer=nummer)
        with self.con:
            self.con.execute("UPDATE angebote SET fassung_basis=? WHERE id=?", (a.get("fassung_basis") or a["nummer"], neu))
            if (a.get("staffel_bezug") or {}).get("haupt_nummer"):     # Einzelangebot einer Stufe bleibt verknüpft
                self.con.execute("UPDATE angebote SET staffel_bezug=? WHERE id=?",
                                 (json.dumps(a["staffel_bezug"], ensure_ascii=False, default=str), neu))
            self.con.execute("UPDATE angebote SET ersetzt_durch=? WHERE id=?", (nummer, angebot_id))
        return neu

    @liest
    def loeschschutz(self, angebot_id):
        """Löschschutz (Einstellung 'loeschschutz', Patrick 28.10.2026): Text mit Grund, wenn das Angebot einmal
        (von Hand) optimiert wurde und deshalb nicht gelöscht werden darf; sonst None."""
        art = self.einstellung("loeschschutz")
        spalte = {LOESCHSCHUTZ_JEDES: "optimiert_erstmals", LOESCHSCHUTZ_HAND: "optimiert_hand"}.get(art)
        if spalte is None:
            return None
        r = self.con.execute(f"SELECT nummer, {spalte} FROM angebote WHERE id=?", (angebot_id,)).fetchone()
        if not r or not r[1]:
            return None
        am = r[1][:16].replace("T", " ")
        try:
            am = datetime.datetime.fromisoformat(r[1]).strftime("%d.%m.%Y %H:%M")
        except ValueError:
            pass
        return (f"Angebot {r[0]} wurde am {am} optimiert und ist gegen Löschen geschützt (Einstellungen → Angebot → "
                "Löschschutz). Stattdessen den Vorgang auf „Abgelehnt“ setzen oder „Kopieren“; löschen kann nur "
                "der Admin.")

    @schreibt
    def angebot_loeschen(self, angebot_id, trotz_schutz=False):
        """Angebot mit allem endgültig löschen (ohne Papierkorb: eben angelegte und verworfene Angebote; die
        Angebotsliste nutzt angebot_in_papierkorb). Löschschutz an und einmal optimiert: Ausnahme Loeschschutz, außer
        trotz_schutz (nur mit Admin-Rechten, Angebotsliste)."""
        if not trotz_schutz:
            grund = self.loeschschutz(angebot_id)
            if grund:
                raise Loeschschutz(grund)
        with self.con:
            self._angebot_entfernen(angebot_id, "im Programm gelöscht" + (" trotz Löschschutz" if trotz_schutz else ""))

    @schreibt
    def angebot_in_papierkorb(self, angebot_id, trotz_schutz=False):
        """„Angebot löschen“ der Angebotsliste (Lückenplan L04): Abbild in den Papierkorb (30 Tage), dann löschen wie
        angebot_loeschen. Ergebnis: Eintrags-ID im Papierkorb."""
        if not trotz_schutz:
            grund = self.loeschschutz(angebot_id)
            if grund:
                raise Loeschschutz(grund)
        text = "in den Papierkorb" + (" trotz Löschschutz" if trotz_schutz else "")
        with self.con:
            eintrag = angebot_papierkorb.ablegen(self, angebot_id, teilen.kuerzel(self), text)
            self._angebot_entfernen(angebot_id, text)
        return eintrag

    @schreibt
    def angebot_wiederherstellen(self, eintrag_id):
        """Angebot aus dem Papierkorb zurückholen. Ergebnis: (angebot_id, nummer, hinweis)."""
        with self.con:
            return angebot_papierkorb.wiederherstellen(self, eintrag_id,
                                                       lambda: nummern.neue_nummer(self, self._jetzt()[:10]))

    @schreibt
    def papierkorb_endgueltig(self, eintrag_id):
        """Eintrag aus dem Papierkorb endgültig löschen (Oberfläche: nur mit Admin-Rechten)."""
        with self.con:
            angebot_papierkorb.endgueltig(self, eintrag_id)

    @liest
    def papierkorb_liste(self):
        return angebot_papierkorb.liste(self)

    @schreibt
    def papierkorb_aufraeumen(self):
        """Einträge älter als 30 Tage endgültig löschen (einmal beim Start). Ergebnis: Anzahl."""
        with self.con:
            return angebot_papierkorb.aufraeumen(self)

    def _angebot_entfernen(self, angebot_id, loeschgrund):
        """Angebot mit allem löschen (in der laufenden Transaktion)."""
        # Lager (lager.py): Reservierungen des Angebots freigeben, gebuchter Verbrauch bleibt im Journal. Lagerauftrag
        # weg und Reservierungen vom Angebot lösen: SQLite kann die Angebots-ID wieder vergeben, ein neues Angebot
        # darf keinen alten Lagerauftrag erben
        self.con.execute("UPDATE lager_reservierung SET status='freigegeben', geaendert=? WHERE angebot_id=? AND "
                         "status='reserviert'", (self._jetzt(), angebot_id))
        self.con.execute("UPDATE lager_reservierung SET angebot_id=NULL WHERE angebot_id=?", (angebot_id,))
        self.con.execute("DELETE FROM lager_auftraege WHERE angebot_id=?", (angebot_id,))
        fertigung.angebot_geloescht(self, angebot_id)          # Statusjournal gehört zum Angebot
        etiketten.angebot_geloescht(self, angebot_id)          # Rückmeldungen per Scan ebenso
        reklamation.angebot_geloescht(self, angebot_id)
        from .server_rechte import loeschgrund_setzen     # Löschprotokoll am Server (Lückenplan L05)
        loeschgrund_setzen(self.con, loeschgrund)
        self.con.execute("DELETE FROM angebote WHERE id=?", (angebot_id,))

    @schreibt
    def ergebnis_speichern(self, angebot_id, ergebnis, von_hand=False):
        """Ergebnis der Optimierung speichern (None = verwerfen). von_hand: F9/Optimieren statt automatisch (W1);
        erste Optimierung bzw. erste von Hand bleibt für den Löschschutz gemerkt."""
        jetzt = self._jetzt() if ergebnis else None
        with self.con:
            self.con.execute("UPDATE angebote SET ergebnis=?, optimiert_am=?, optimiert_erstmals=COALESCE("
                             "optimiert_erstmals, ?), optimiert_hand=COALESCE(optimiert_hand, ?) WHERE id=?",
                             (ergebnis_packen(json.dumps(ergebnis, ensure_ascii=False)) if ergebnis else None, jetzt,
                              jetzt, jetzt if von_hand else None, angebot_id))

    @schreibt
    def kennzahlen_merken(self, angebot_id, vk_netto, stand, gewinn=None):
        """Verkaufspreis netto, Stand der Optimierung und wirksamer Gewinn [%] für die Angebotsliste (nur Anzeige;
        ändert 'geändert am' nicht). Wird beim Anzeigen eines Angebots geschrieben, nur wenn sich etwas geändert hat."""
        with self.con:
            self.con.execute("UPDATE angebote SET vk_am=CASE WHEN vk_netto IS NOT ? THEN ? ELSE vk_am END, vk_netto=?, "
                             "stand=?, vk_gewinn=? WHERE id=? AND (vk_netto IS NOT ? OR stand IS NOT ? OR "
                             "vk_gewinn IS NOT ?)",
                             (vk_netto, self._jetzt(), vk_netto, stand, gewinn, angebot_id, vk_netto, stand, gewinn))

    @liest
    def versand_verlaeufe(self, ausser_id=None, anzahl=300):
        """Versandverläufe der letzten eigenen Angebote (neueste zuerst, ohne ausser_id) für die Preis-Plausibilität
        (plausibel.vergleich_aus): [[Eintrag]]."""
        out = []
        for i, v in self.con.execute(
                "SELECT id, versand FROM angebote WHERE versand IS NOT NULL AND versand LIKE '%kennwerte%' AND "
                "COALESCE(fremd, '')='' ORDER BY datum DESC, id DESC LIMIT ?", (anzahl,)):
            if i == ausser_id:
                continue
            try:
                out.append(json.loads(v) or [])
            except (TypeError, ValueError):
                continue
        return out

    @liest
    def versand_mit_vorgang(self, ausser_id=None, anzahl=500):
        """OFFER-009: [(Vorgang, Versandverlauf)] der letzten eigenen Angebote mit Kennwerten (ohne ausser_id)."""
        out = []
        for i, vorgang, ersetzt, v in self.con.execute(
                "SELECT id, vorgang, ersetzt_durch, versand FROM angebote WHERE versand IS NOT NULL AND versand LIKE "
                "'%kennwerte%' AND COALESCE(fremd, '')='' ORDER BY datum DESC, id DESC LIMIT ?", (anzahl,)):
            if i == ausser_id or ersetzt:
                continue
            try:
                out.append((vorgang or "", json.loads(v) or []))
            except (TypeError, ValueError):
                continue
        return out

    @schreibt
    def versand_merken(self, angebot_id, eintrag):
        """Verschicktes Angebots-PDF merken ({datum, netto, datei}); Verlauf je Angebot, ändert 'geändert am' nicht."""
        alt = (self.angebot(angebot_id) or {}).get("versand") or []
        with self.con:
            self.con.execute("UPDATE angebote SET versand=? WHERE id=?",
                             (json.dumps(alt + [eintrag], ensure_ascii=False), angebot_id))

    @liest
    def zusatz(self, angebot_id, schluessel=None, vorgabe=None):
        """Zusatzdaten eines Angebots (Schema 73, JSON: Lieferscheine, Freigabe, Rückfragen, Lieferantenangebote …):
        ganz oder ein Eintrag."""
        r = self.con.execute("SELECT zusatz FROM angebote WHERE id=?", (angebot_id,)).fetchone()
        try:
            d = json.loads(r[0]) if r and r[0] else {}
        except ValueError:
            d = {}
        return d if schluessel is None else d.get(schluessel, vorgabe)

    @schreibt
    def zusatz_setzen(self, angebot_id, schluessel, wert):
        """Einen Eintrag der Zusatzdaten setzen (None = entfernen); ändert 'geändert am', damit der Abgleich ihn
        mitnimmt."""
        def setzen(d):
            if wert is None:
                d.pop(schluessel, None)
            else:
                d[schluessel] = wert
        self.zusatz_aendern(angebot_id, setzen)

    @schreibt
    def zusatz_aendern(self, angebot_id, aendern):
        """Zusatzdaten lesen, mit aendern(dict) im Speicher ändern und zurückschreiben, in EINER Transaktion mit
        gesperrter Zeile (PostgreSQL FOR UPDATE): zwei Plätze, die gleichzeitig verschiedene Einträge ändern, verlieren
        nichts mehr (C-2026-001 F-4). Ergebnis: die neuen Zusatzdaten."""
        sperre = "" if db_verbindung.ist_sqlite(self.con) else " FOR UPDATE"
        with self.con:
            r = self.con.execute(f"SELECT zusatz FROM angebote WHERE id=?{sperre}", (angebot_id,)).fetchone()
            try:
                d = json.loads(r[0]) if r and r[0] else {}
            except ValueError:
                d = {}
            aendern(d)
            self.con.execute("UPDATE angebote SET zusatz=?, geaendert=? WHERE id=?",
                             (json.dumps(d, ensure_ascii=False) if d else None, self._jetzt(), angebot_id))
        return d

    @schreibt
    def versand_setzen(self, angebot_id, liste):
        """Versandverlauf ganz ersetzen (Datenschutz: Mail-Adressen entfernen, datenschutz.py); ändert 'geändert am'
        nicht."""
        with self.con:
            self.con.execute("UPDATE angebote SET versand=? WHERE id=?",
                             (json.dumps(list(liste), ensure_ascii=False), angebot_id))

    @schreibt
    def nachgefasst_merken(self, angebot_id, wie="E-Mail"):
        """Nachfassen (Plan A9) im Versandverlauf vermerken; das automatische Nachfassen zählt ab heute neu."""
        self.versand_merken(angebot_id, dict(art="nachgefasst", datum=datetime.date.today().isoformat(), wie=wie))

    @schreibt
    def absage_merken(self, angebot_id, grund, bemerkung="", preis=None):
        """Absagegrund (Plan 29.10.2026 1b, absage.py) im Versandverlauf vermerken."""
        from .absage import eintrag
        self.versand_merken(angebot_id, eintrag(grund, bemerkung, preis))

    @liest
    def angebot_werkstoffe(self):
        """{Angebot-ID: {Werkstoff-ID}} der Positionen aller Angebote (Auswertung je Werkstoff-Kategorie)."""
        out = {}
        for r in self.con.execute("SELECT DISTINCT angebot_id, werkstoff_id FROM positionen "
                                  "WHERE werkstoff_id IS NOT NULL AND werkstoff_id != '' AND alt_kennung IS NULL"):
            out.setdefault(r[0], set()).add(r[1])
        return out

    @liest
    def anfrage_eingaenge(self):
        """{Angebot-ID: Eingang der Anfrage (ISO)} aus den Zusatzdaten (Reaktionszeit, vertrieb.py V1)."""
        out = {}
        for i, z in self.con.execute("SELECT id, zusatz FROM angebote WHERE zusatz LIKE '%anfrage_eingang%'"):
            try:
                w = (json.loads(z) or {}).get("anfrage_eingang")
            except (TypeError, ValueError, AttributeError):
                continue
            if w:
                out[i] = w
        return out

    @liest
    def positionen_merkmale(self):
        """{Angebot-ID: [Position mit art, profil_id, laenge, stueck, Konturzahlen]} aller Angebote (vertrieb.merkmale)."""
        out = {}
        for r in self.con.execute("SELECT angebot_id, art, profil_id, laenge, stueck, klein_n, mittel_n, gross_n "
                                  "FROM positionen WHERE alt_kennung IS NULL"):
            out.setdefault(r[0], []).append(dict(art=r[1], profil_id=r[2], laenge=r[3], stueck=r[4], klein_n=r[5],
                                                 mittel_n=r[6], gross_n=r[7]))
        return out

    @schreibt
    def wiedervorlage_setzen(self, angebot_id, am):
        """Wiedervorlage von Hand (Datum oder None = keine) im Versandverlauf; ersetzt bis dahin das automatische
        Nachfassen."""
        self.versand_merken(angebot_id, dict(art="wiedervorlage", datum=datetime.date.today().isoformat(),
                                             am=am.isoformat() if am else None))

    @schreibt
    def vorgang_setzen(self, angebot_id, vorgang):
        """Vorgang des Angebots (VORGAENGE; 'Entwurf' wird leer gespeichert). Ändert 'geändert am' nicht."""
        if vorgang not in VORGAENGE:
            raise ValueError(f"Vorgang {vorgang!r} unbekannt")
        with self.con:
            self.con.execute("UPDATE angebote SET vorgang=? WHERE id=?",
                             (None if vorgang == VORGAENGE[0] else vorgang, angebot_id))

    @schreibt
    def auftrag_setzen(self, angebot_id, auftragsnr, liefertermin, frei_haus=None):
        """Auftragsnummer des Kunden und Liefertermin ab Werk (ISO-Datum) eines beauftragten Angebots (W8; None =
        leer), dazu das Lieferdatum frei Haus (frachtzeit.py; None = aus ab Werk + Laufzeit gerechnet bzw. leer ohne
        Termin). Ändert 'geändert am' nicht."""
        alt = self.con.execute("SELECT liefertermin, liefertermin_frei_haus FROM angebote WHERE id=?",
                               (angebot_id,)).fetchone()
        if liefertermin and not frei_haus and alt and alt[0] == liefertermin and alt[1]:
            frei_haus = alt[1]                 # ab Werk unverändert (z. B. Palettenschein): frei Haus bleibt
        if liefertermin and not frei_haus:
            from . import frachtzeit
            try:
                lz = frachtzeit.fuer_angebot(self, self.angebot(angebot_id))
                frei_haus = frachtzeit.frei_haus(datetime.date.fromisoformat(liefertermin), lz.tage,
                                                 self.einstellung("versand_bundesland")).isoformat()
            except (ValueError, TypeError):
                frei_haus = None
        with self.con:
            self.con.execute("UPDATE angebote SET auftragsnr=?, liefertermin=?, liefertermin_frei_haus=? WHERE id=?",
                             ((auftragsnr or "").strip() or None, liefertermin or None,
                              (frei_haus or None) if liefertermin else None, angebot_id))

    @liest
    def palettenschein(self, angebot_id):
        """Versanddaten des Palettenscheins (palettenschein.lesen; ohne Eintrag die Vorgaben)."""
        from . import palettenschein
        r = self.con.execute("SELECT palettenschein FROM angebote WHERE id=?", (angebot_id,)).fetchone()
        return palettenschein.lesen(r[0] if r else None)

    @schreibt
    def palettenschein_speichern(self, angebot_id, d):
        """Versanddaten speichern (None = löschen). Ändert 'geändert am' nicht."""
        from . import palettenschein
        with self.con:
            self.con.execute("UPDATE angebote SET palettenschein=? WHERE id=?",
                             (palettenschein.speichern(d) if d is not None else None, angebot_id))

    @liest
    def satz_daten(self, angebot_id):
        """Daten je Satz des Angebots {Satz: {steckverbindungen: [...], stoesse: [...]}} (Fenster „Satz in 3D“)."""
        r = self.con.execute("SELECT satz_daten FROM angebote WHERE id=?", (angebot_id,)).fetchone()
        try:
            d = json.loads(r[0]) if r and r[0] else {}
        except ValueError:
            return {}
        return {str(k): v for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}

    @schreibt
    def satz_daten_speichern(self, angebot_id, satz, daten):
        """Daten eines Satzes ersetzen (leer = löschen). Ändert 'geändert am' nicht (die Teile ändern sich mit)."""
        alle = self.satz_daten(angebot_id)
        daten = {k: v for k, v in (daten or {}).items() if v}
        if daten:
            alle[str(satz)] = daten
        else:
            alle.pop(str(satz), None)
        with self.con:
            self.con.execute("UPDATE angebote SET satz_daten=? WHERE id=?",
                             (json.dumps(alle, ensure_ascii=False) if alle else None, angebot_id))

    @liest
    def versand_auftraege(self):
        """Eigene beauftragte Angebote für die Versandübersicht: [{id, nummer, kunde, kundennr, datum, auftragsnr,
        liefertermin, bearbeiter, schein (palettenschein.lesen)}]."""
        from . import palettenschein
        out = []
        for r in self.con.execute("SELECT id, nummer, kunde, kundennr, datum, auftragsnr, liefertermin, liefertermin_frei_haus, bearbeiter, "
                                  "palettenschein FROM angebote WHERE vorgang='Beauftragt' AND "
                                  "COALESCE(fremd, '')='' AND COALESCE(ersetzt_durch, '')='' ORDER BY nummer"):
            z = dict(r)
            z["schein"] = palettenschein.lesen(z.pop("palettenschein"))
            out.append(z)
        return out

    @schreibt
    def staffelpreise_speichern(self, angebot_id, staffelpreise):
        """staffelpreise: {'zeilen': [...], 'kennung': str, 'am': Zeitpunkt} oder None"""
        with self.con:
            self.con.execute("UPDATE angebote SET staffelpreise=? WHERE id=?",
                             (json.dumps(staffelpreise, ensure_ascii=False) if staffelpreise else None, angebot_id))

    @schreibt
    def nachkalkulation_speichern(self, angebot_id, ist):
        """Ist-Werte der Nachkalkulation (siehe nachkalkulation.py) oder None."""
        with self.con:
            self.con.execute("UPDATE angebote SET nachkalkulation=? WHERE id=?",
                             (json.dumps(ist, ensure_ascii=False) if ist else None, angebot_id))

    # -------------------------------------------------------------- Staffeln (Mengenstufen)
    @liest
    def staffeln(self, angebot_id):
        return [dict(r) for r in self.con.execute("SELECT * FROM staffeln WHERE angebot_id=? ORDER BY nr, id",
                                                  (angebot_id,))]

    @liest
    def staffel_stufen(self, angebot_id):
        """Stufen der Staffelpreise mit ihren Einstellungen (leer = Wert des Angebots), nach Nummer."""
        return [dict(r) for r in self.con.execute("SELECT * FROM staffel_stufen WHERE angebot_id=? ORDER BY nr, id",
                                                  (angebot_id,))]

    @schreibt
    def staffel_stufe_neu(self, angebot_id, werte=None):
        # C-2026-005: Angebotswerte der Stufe gehen mit (Kopie, Fassung); Kennung, Status und Versand nicht (neue
        # Nummer, neue Dokumente)
        werte = {f.name: (werte or {}).get(f.name) for f in EINSTELLUNG_FELDER + STUFE_VERWALTUNG[:2]}
        if isinstance(werte.get("kopf"), dict):
            werte["kopf"] = kopf_werte_text(werte["kopf"])
        if isinstance(werte.get("meterpreise"), dict):
            werte["meterpreise"] = json.dumps(werte["meterpreise"], ensure_ascii=False)
        with self.con:
            # Nummer der Stufe unter Sperre des Angebots (C-2026-005 P6-A): zwei Plätze, die gleichzeitig eine Stufe
            # anlegen, bekamen sonst dieselbe Nummer (MAX + 1 außerhalb der Transaktion)
            self._angebot_sperren(angebot_id)
            nr = self.con.execute("SELECT COALESCE(MAX(nr), 0) + 1 FROM staffel_stufen WHERE angebot_id=?",
                                  (angebot_id,)).fetchone()[0]
            return self.con.execute(f'INSERT INTO staffel_stufen (angebot_id, nr, {", ".join(chr(34) + n + chr(34) for n in werte)}) '
                                    f'VALUES (?, ?, {", ".join("?" * len(werte))})',
                                    [angebot_id, nr] + list(werte.values())).lastrowid

    def _angebot_sperren(self, angebot_id):
        """Zeile des Angebots bis zum Ende der laufenden Transaktion sperren (PostgreSQL FOR UPDATE; SQLite sperrt
        beim Schreiben die ganze Datei). Für Nummern, die aus MAX + 1 entstehen."""
        if not db_verbindung.ist_sqlite(self.con):
            self.con.execute("SELECT id FROM angebote WHERE id=? FOR UPDATE", (angebot_id,))

    @schreibt
    def staffel_kennung_vergeben(self, stufe_id):
        """Feste Kennung der Stufe 'S1', 'S2' … je Hauptangebot (C-2026-005 P6-A, Nummer 2026-00042-S2 des
        Einzelangebots). Hat die Stufe schon eine, bleibt sie. Sonst höchste je vergebene + 1, in einer Transaktion
        unter Sperre des Hauptangebots: auch nach Umsortieren oder Löschen von Stufen wird keine Kennung zweimal
        vergeben (Zähler angebote.staffel_bezug.kennung_hoch, dazu vorhandene Kennungen und Einzelangebote).
        Ergebnis: Kennung. Gelöschte Stufe: AenderungsKonflikt."""
        from . import staffeln
        for versuch in range(5):
            try:
                with self.con:
                    r = self.con.execute("SELECT angebot_id, kennung FROM staffel_stufen WHERE id=?",
                                         (stufe_id,)).fetchone()
                    if r is None:
                        raise AenderungsKonflikt("staffel_stufen", stufe_id, "kennung", None, None, geloescht=True)
                    if r[1]:
                        return r[1]
                    angebot_id = r[0]
                    self._angebot_sperren(angebot_id)
                    a = self.con.execute("SELECT nummer, staffel_bezug FROM angebote WHERE id=?",
                                         (angebot_id,)).fetchone()
                    bezug = staffeln.bezug_lesen(a[1])
                    hoch = int(bezug.get("kennung_hoch") or 0)
                    for (k,) in self.con.execute("SELECT kennung FROM staffel_stufen WHERE angebot_id=? AND "
                                                 "COALESCE(kennung, '') <> ''", (angebot_id,)):
                        hoch = max(hoch, staffeln.kennung_zahl(k))
                    if a[0]:            # Einzelangebote, deren Stufe es nicht mehr gibt
                        for (nr,) in self.con.execute("SELECT nummer FROM angebote WHERE nummer LIKE ?",
                                                      (staffeln.nummer_der_stufe(a[0], "S") + "%",)):
                            hoch = max(hoch, staffeln.kennung_zahl(str(nr)[len(a[0]) + 1:].split("-")[0]))
                    kennung = staffeln.kennung_text(hoch + 1)
                    self.con.execute("UPDATE staffel_stufen SET kennung=?, geaendert=? WHERE id=?",
                                     (kennung, self._jetzt(), stufe_id))
                    self.con.execute("UPDATE angebote SET staffel_bezug=? WHERE id=?",
                                     (json.dumps(dict(bezug, kennung_hoch=hoch + 1), ensure_ascii=False), angebot_id))
                return kennung
            except sqlite3.IntegrityError:
                # gleichzeitig vergeben (nur ohne Sperre denkbar, z. B. SQLite-Datei an zwei Fenstern): neu lesen
                if versuch == 4:
                    raise
        return None

    @liest
    def staffel_einzelangebote(self, haupt_id):
        """Einzelangebote der Stufen eines Hauptangebots (C-2026-005 P6-B), alle Fassungen, nach Nummer:
        [dict(id, nummer, vorgang, ersetzt_durch, kennung, stufe_id, erstellt_am)]. Zuordnung zur Stufe über die
        Kennung (IDs sind je PC verschieden); stufe_id None = Stufe gelöscht. Ohne Einzelangebote eine Abfrage."""
        from . import staffeln
        r = self.con.execute("SELECT nummer FROM angebote WHERE id=?", (haupt_id,)).fetchone()
        if not r or not r[0]:
            return []
        stufen = {s["kennung"]: s["id"] for s in self.staffel_stufen(haupt_id) if s.get("kennung")}
        out = []
        for z in self.con.execute("SELECT id, nummer, vorgang, ersetzt_durch, staffel_bezug FROM angebote WHERE "
                                  "nummer LIKE ? ORDER BY nummer", (staffeln.nummer_der_stufe(r[0], "S") + "%",)):
            b = staffeln.bezug_lesen(z[4])
            if b.get("haupt_nummer") != r[0]:
                continue
            out.append(dict(id=z[0], nummer=z[1], vorgang=z[2], ersetzt_durch=z[3], kennung=b.get("kennung"),
                            stufe_id=stufen.get(b.get("kennung")), erstellt_am=b.get("erstellt_am")))
        return out

    @schreibt
    def staffel_einzelangebot_anlegen(self, haupt_id, stufe_id, kopf, positionen, bezug, roh_mit=(),
                                      fassung_von=None):
        """Einzelangebot einer Stufe anlegen (C-2026-005 P6-B, Inhalt und Preisprüfung: staffel_einzelangebot.py):
        Nummer Hauptnummer-Sn (Kennung aus staffel_kennung_vergeben) bzw. die nächste Fassung von fassung_von
        (…-S2-2, die bisherige bekommt ersetzt_durch). kopf = Werte des Angebotskopfs (dazu zeitbasis, zusatz),
        positionen = [(Quell-Positions-ID im Hauptangebot, Werte)], 3D-Netze der Quellen gehen mit, roh_mit =
        Spalten des Hauptangebots, die unverändert mitgehen. Alles in EINER Transaktion; das Hauptangebot bekommt nur
        den Eintrag im Versandverlauf, die Stufe den Status. Ergebnis: ID des neuen Angebots."""
        from . import staffeln
        from .staffel_einzelangebot import STATUS, VERSAND_ART
        kennung = self.staffel_kennung_vergeben(stufe_id)      # eigene Transaktion: eine Kennung bleibt vergeben
        h = self.con.execute("SELECT * FROM angebote WHERE id=?", (haupt_id,)).fetchone()
        if h is None:
            raise AenderungsKonflikt("angebote", haupt_id, "nummer", None, None, geloescht=True)
        h = dict(h)
        nummer = self.fassung_nummer(fassung_von) if fassung_von else staffeln.nummer_der_stufe(h["nummer"], kennung)
        k = {n: (json.dumps(w, ensure_ascii=False, default=str) if isinstance(w, (dict, list)) else w)
             for n, w in kopf.items() if n not in ("zeitbasis", "zusatz")}
        k.update(nummer=nummer, zeitbasis=kopf.get("zeitbasis"), zusatz=kopf.get("zusatz") or None)
        netze = self.netze(haupt_id)
        satz = self.satz_daten(haupt_id)
        with self.con.zusammen():
            self._angebot_sperren(haupt_id)
            if self.con.execute("SELECT 1 FROM angebote WHERE nummer=?", (nummer,)).fetchone():
                raise ValueError(f"Angebotsnummer '{nummer}' gibt es schon.")
            neu = self.angebot_neu(k, zaehler=False)
            for n in roh_mit:
                if h.get(n) not in (None, ""):
                    self.con.execute(f'UPDATE angebote SET "{n}"=? WHERE id=?', (h[n], neu))
            try:            # Nesting-Strategie je Abmessung gilt, Belegung von Hand nur für die Menge des Hauptangebots
                strategie = (json.loads(h["nesting"]) or {}).get("strategie") if h.get("nesting") else None
            except (TypeError, ValueError, AttributeError):
                strategie = None
            if strategie:
                self.nesting_speichern(neu, strategie)
            for name, d in satz.items():
                self.satz_daten_speichern(neu, name, d)
            for quelle, w in positionen:
                i = self.position_neu(neu, w)
                if quelle in netze:
                    self.netz_speichern(i, netze[quelle])
            jetzt = self._jetzt()
            b = dict(bezug, kennung=kennung, erstellt_am=jetzt)
            self.con.execute("UPDATE angebote SET staffel_bezug=? WHERE id=?",
                             (json.dumps(b, ensure_ascii=False, default=str), neu))
            if fassung_von:
                alt = self.con.execute("SELECT nummer, fassung_basis FROM angebote WHERE id=?", (fassung_von,)).fetchone()
                self.con.execute("UPDATE angebote SET fassung_basis=? WHERE id=?", (alt[1] or alt[0], neu))
                self.con.execute("UPDATE angebote SET ersetzt_durch=? WHERE id=?", (nummer, fassung_von))
            self.con.execute("UPDATE staffel_stufen SET status=?, geaendert=? WHERE id=?", (STATUS, jetzt, stufe_id))
            versand = json.loads(h["versand"]) if h.get("versand") else []
            versand.append(dict(art=VERSAND_ART, datum=jetzt[:10], am=jetzt, nummer=nummer, kennung=kennung,
                                fassung=bool(fassung_von)))
            self.con.execute("UPDATE angebote SET versand=? WHERE id=?",
                             (json.dumps(versand, ensure_ascii=False), haupt_id))
        return neu

    @schreibt
    def staffel_beauftragt_merken(self, einzel_id):
        """Einzelangebot einer Stufe beauftragt (C-2026-005 P6-D): Eintrag im Versandverlauf des Hauptangebots
        („Staffel S2 beauftragt (Auftrag …)“) und des Einzelangebots (Herkunft), in einer Transaktion. Hauptangebot
        und andere Stufen bleiben sonst unverändert. Ergebnis: ID des Hauptangebots oder None."""
        from . import staffeln
        from .staffel_einzelangebot import BEAUFTRAGT_ART, HERKUNFT_ART
        sperre = "" if db_verbindung.ist_sqlite(self.con) else " FOR UPDATE"
        with self.con:
            e = self.con.execute(f"SELECT nummer, auftragsnr, staffel_bezug, versand FROM angebote WHERE id=?{sperre}",
                                 (einzel_id,)).fetchone()
            b = staffeln.bezug_lesen(e[2]) if e else {}
            if not b.get("haupt_nummer"):
                return None
            h = self.con.execute(f"SELECT id, versand FROM angebote WHERE nummer=?{sperre}",
                                 (b["haupt_nummer"],)).fetchone()
            jetzt = self._jetzt()
            gemeinsam = dict(datum=jetzt[:10], am=jetzt, kennung=b.get("kennung"), auftragsnr=e[1] or "")
            liste = json.loads(e[3]) if e[3] else []
            liste.append(dict(gemeinsam, art=HERKUNFT_ART, haupt_nummer=b["haupt_nummer"]))
            self.con.execute("UPDATE angebote SET versand=? WHERE id=?", (json.dumps(liste, ensure_ascii=False), einzel_id))
            if h is None:
                return None
            liste = json.loads(h[1]) if h[1] else []
            liste.append(dict(gemeinsam, art=BEAUFTRAGT_ART, nummer=e[0]))
            self.con.execute("UPDATE angebote SET versand=? WHERE id=?", (json.dumps(liste, ensure_ascii=False), h[0]))
        return h[0]

    @schreibt
    def staffel_stufe_aendern(self, stufe_id, feld, wert, version=None, erwartet=_OHNE):
        """Ein Feld der Stufe ändern. version/erwartet: optimistische Sperre wie beim Angebot (_konflikt_pruefen,
        C-2026-005); ohne beides wie bisher. Gibt die neue Versionsnummer der Stufe zurück."""
        if feld not in {f.name for f in EINSTELLUNG_FELDER}:
            raise KeyError(feld)
        if feld == "meterpreise" and isinstance(wert, dict):
            wert = json.dumps(wert, ensure_ascii=False) if wert else None
        with self.con:
            self._konflikt_pruefen("staffel_stufen", stufe_id, feld, wert, version, erwartet)
            self.con.execute(f'UPDATE staffel_stufen SET "{feld}"=?, geaendert=? WHERE id=?', (wert, self._jetzt(), stufe_id))
        return self.version("staffel_stufen", stufe_id)

    @schreibt
    def staffel_stufe_kopf_setzen(self, stufe_id, werte, version=None):
        """Angebotswerte der Stufe aus dem JSON staffel_stufen.kopf setzen (C-2026-005): werte = {Feld: Wert} nur aus
        staffeln.KOPF_JSON, None/leer = wieder wie Hauptangebot (gekoppelt); übrige Werte bleiben. version: Stand beim
        Anzeigen; hat ein anderer die Stufe inzwischen geändert, AenderungsKonflikt und nichts geschrieben.
        Gibt die neue Versionsnummer zurück."""
        from .staffeln import kopf_werte
        sperre = "" if db_verbindung.ist_sqlite(self.con) else " FOR UPDATE"
        with self.con:
            # Zeile bis zum Ende der Transaktion sperren: sonst könnten zwei Plätze gleichzeitig dieselbe Version
            # lesen und der spätere das JSON aus dem alten Stand zusammensetzen (Änderung des anderen ginge verloren)
            r = self.con.execute(f"SELECT kopf FROM staffel_stufen WHERE id=?{sperre}", (stufe_id,)).fetchone()
            if r is None:
                raise AenderungsKonflikt("staffel_stufen", stufe_id, "kopf", None, werte, geloescht=True)
            if version is not None and self.version("staffel_stufen", stufe_id) != version:
                raise AenderungsKonflikt("staffel_stufen", stufe_id, "kopf", r[0], werte)
            neu = dict(kopf_werte({"kopf": r[0]}), **(werte or {}))
            self.con.execute("UPDATE staffel_stufen SET kopf=?, geaendert=? WHERE id=?",
                             (kopf_werte_text(neu), self._jetzt(), stufe_id))
        return self.version("staffel_stufen", stufe_id)

    @schreibt
    def staffel_stufe_zuruecksetzen(self, stufe_id, felder, vorlage, version=None):
        """Felder der Stufe wieder an das Hauptangebot koppeln (C-2026-005 P2, „Werte übernehmen“ bzw.
        „Zurücksetzen“): felder = Namen (None = alle eigenen), vorlage = JSON der Werte des Hauptangebots, die die
        Stufe damit bestätigt (staffeln.vorlage_text). Eine Transaktion; version wie staffel_stufe_kopf_setzen.
        Gibt die neue Versionsnummer zurück."""
        from .staffeln import kopf_werte, zuruecksetzen_werte
        sperre = "" if db_verbindung.ist_sqlite(self.con) else " FOR UPDATE"
        with self.con:      # Zeile gesperrt bis zum Ende (wie staffel_stufe_kopf_setzen)
            r = self.con.execute(f"SELECT * FROM staffel_stufen WHERE id=?{sperre}", (stufe_id,)).fetchone()
            if r is None:
                raise AenderungsKonflikt("staffel_stufen", stufe_id, "kopf", None, felder, geloescht=True)
            if version is not None and self.version("staffel_stufen", stufe_id) != version:
                raise AenderungsKonflikt("staffel_stufen", stufe_id, "kopf", None, felder)
            st = dict(r)
            spalten, json_felder = zuruecksetzen_werte(st, felder)
            kopf = {n: w for n, w in kopf_werte(st).items() if n not in json_felder}
            namen = list(spalten)
            self.con.execute(f'UPDATE staffel_stufen SET {"".join(chr(34) + n + chr(34) + "=NULL, " for n in namen)}'
                             'kopf=?, kopf_vorlage=?, geaendert=? WHERE id=?',
                             (kopf_werte_text(kopf), vorlage, self._jetzt(), stufe_id))
        return self.version("staffel_stufen", stufe_id)

    @schreibt
    def staffel_stufe_speichern(self, stufe_id, kopf=None, werte=None, mengen=(), loeschen=(), version=None):
        """Fenster der Stufe speichern (C-2026-008 C8-08): alles in EINER Transaktion mit Versionsprüfung – vorher
        schrieb das Fenster jedes Feld einzeln, bei zwei Plätzen war ein Mischstand möglich.
        kopf = {Feld: Wert} für das JSON staffel_stufen.kopf (wie staffel_stufe_kopf_setzen), werte = {Feld: Wert} aus
        EINSTELLUNG_FELDER (meterpreise als dict erlaubt), mengen = [{Feld: Wert} aus STUFE_FELDER, mit "id" = Zeile
        ändern, ohne = neue Mengenzeile der Stufe], loeschen = IDs von Mengenzeilen dieser Stufe.
        version: Stand beim Öffnen; hat ein anderer die Stufe inzwischen geändert (oder gelöscht), AenderungsKonflikt
        und nichts geschrieben. Ergebnis: (neue Version, [IDs der Mengenzeilen in der Reihenfolge von mengen])."""
        from .staffeln import kopf_werte
        einst = {f.name for f in EINSTELLUNG_FELDER}
        menge_felder = {f.name for f in STUFE_FELDER}
        werte = dict(werte or {})
        for n in werte:
            if n not in einst:
                raise KeyError(n)
        if isinstance(werte.get("meterpreise"), dict):
            werte["meterpreise"] = json.dumps(werte["meterpreise"], ensure_ascii=False) if werte["meterpreise"] else None
        for z in mengen:
            for n in z:
                if n != "id" and n not in menge_felder:
                    raise KeyError(n)
        sperre = "" if db_verbindung.ist_sqlite(self.con) else " FOR UPDATE"
        ids = []
        with self.con:
            r = self.con.execute(f"SELECT angebot_id, kopf FROM staffel_stufen WHERE id=?{sperre}",
                                 (stufe_id,)).fetchone()
            if r is None:
                raise AenderungsKonflikt("staffel_stufen", stufe_id, "kopf", None, kopf, geloescht=True)
            if version is not None and self.version("staffel_stufen", stufe_id) != version:
                raise AenderungsKonflikt("staffel_stufen", stufe_id, "kopf", None, kopf)
            angebot_id = r[0]
            if kopf:
                werte["kopf"] = kopf_werte_text(dict(kopf_werte({"kopf": r[1]}), **kopf))
            if werte:
                self.con.execute(f'UPDATE staffel_stufen SET {"".join(chr(34) + n + chr(34) + "=?, " for n in werte)}'
                                 "geaendert=? WHERE id=?", list(werte.values()) + [self._jetzt(), stufe_id])
            if loeschen:
                self.con.executemany("DELETE FROM staffeln WHERE id=? AND stufe_id=?",
                                     [(i, stufe_id) for i in loeschen])
            neu = [z for z in mengen if not z.get("id")]
            nr = 0
            if neu:
                self._angebot_sperren(angebot_id)
                nr = self.con.execute("SELECT COALESCE(MAX(nr), 0) FROM staffeln WHERE angebot_id=?",
                                      (angebot_id,)).fetchone()[0]
            for z in mengen:
                felder = {n: w for n, w in z.items() if n != "id"}
                if z.get("id"):
                    if felder:
                        self.con.execute(f'UPDATE staffeln SET {", ".join(chr(34) + n + chr(34) + "=?" for n in felder)} '
                                         "WHERE id=? AND stufe_id=?", list(felder.values()) + [z["id"], stufe_id])
                    ids.append(z["id"])
                    continue
                nr += 1
                felder["stufe_id"] = stufe_id
                ids.append(self.con.execute(
                    f'INSERT INTO staffeln (angebot_id, nr, {", ".join(chr(34) + n + chr(34) for n in felder)}) '
                    f'VALUES (?, ?, {", ".join("?" * len(felder))})', [angebot_id, nr] + list(felder.values())).lastrowid)
        return self.version("staffel_stufen", stufe_id), ids

    @schreibt
    def staffel_stufe_vorlage_setzen(self, stufe_id, vorlage):
        """Stand des Hauptangebots, den die Stufe bestätigt (Hinweis „Hauptangebot geändert“ gelesen bzw. neue
        Stufe angelegt)."""
        with self.con:
            self.con.execute("UPDATE staffel_stufen SET kopf_vorlage=? WHERE id=?", (vorlage, stufe_id))

    @schreibt
    def staffel_stufen_loeschen(self, ids):
        """Stufen mit ihren Mengenzeilen löschen."""
        with self.con:
            self.con.executemany("DELETE FROM staffeln WHERE stufe_id=?", [(i,) for i in ids])
            self.con.executemany("DELETE FROM staffel_stufen WHERE id=?", [(i,) for i in ids])

    @schreibt
    def staffel_neu(self, angebot_id, werte=None):
        """Mengenzeile anlegen. Ohne stufe_id bekommt sie eine eigene neue Stufe mit den Werten aus werte."""
        werte = dict(werte or {})
        if not werte.get("stufe_id"):
            werte["stufe_id"] = self.staffel_stufe_neu(angebot_id, werte)
        nr = self.con.execute("SELECT COALESCE(MAX(nr), 0) + 1 FROM staffeln WHERE angebot_id=?",
                              (angebot_id,)).fetchone()[0]
        namen = [f.name for f in STUFE_FELDER] + ["stufe_id"]
        with self.con:
            return self.con.execute(f'INSERT INTO staffeln (angebot_id, nr, {", ".join(chr(34) + n + chr(34) for n in namen)}) '
                                    f'VALUES (?, ?, {", ".join("?" * len(namen))})',
                                    [angebot_id, nr] + [werte.get(n) for n in namen]).lastrowid

    @schreibt
    def staffel_aendern(self, staffel_id, feld, wert):
        if feld not in {f.name for f in STUFE_FELDER} | {"stufe_id"}:
            raise KeyError(feld)
        with self.con:
            self.con.execute(f'UPDATE staffeln SET "{feld}"=? WHERE id=?', (wert, staffel_id))

    @schreibt
    def staffeln_loeschen(self, ids):
        with self.con:
            self.con.executemany("DELETE FROM staffeln WHERE id=?", [(i,) for i in ids])

    @liest
    def positionen(self, angebot_id, mit_alternativen=False):
        """Positionen eines Angebots. Text in einem Zahlenfeld (aus einer geänderten oder fremden Datei) wird als
        leer gelesen, damit die Rechnung nicht abbricht; der Status meldet den fehlenden Wert.
        Alternativpositionen (C-2026-007) nur mit mit_alternativen=True (Angebotsfenster, Ausgabe, Kopie/Fassung,
        Supportpaket): alle anderen Leser (Auftrag, Fertigung, Material, Statistik …) sehen nur Hauptpositionen, und
        der Index der Liste passt zum gespeicherten Schnittplan."""
        sql = "SELECT * FROM positionen WHERE angebot_id=?" + ("" if mit_alternativen else
                                                               " AND alt_kennung IS NULL")
        out = [dict(r) for r in self.con.execute(sql + " ORDER BY nr, id", (angebot_id,))]
        for p in out:
            p.pop("uid", None)              # Kennung für den Abgleich (teilen.py), nicht für die Anzeige
            zahlen_bereinigen(p)
        return out

    @schreibt
    def position_neu(self, angebot_id, werte=None):
        werte = {f.name: (werte or {}).get(f.name) for f in POSITIONEN.felder if (werte or {}).get(f.name) is not None}
        for feld, wert in werte.items():
            _zahl_pruefen(feld, wert)
        # NaN (etwa aus einer Messung) wie bisher SQLite als leer speichern, auch unter PostgreSQL (behielt NaN)
        werte = {f: w for f, w in werte.items() if not (isinstance(w, float) and math.isnan(w))}
        if "material_herkunft" not in werte:      # Vorgabe des Angebots (Material neuer Positionen)
            r = self.con.execute("SELECT material_vorgabe FROM angebote WHERE id=?", (angebot_id,)).fetchone()
            if r and r[0] == KUNDENMATERIAL and werte.get("art") not in (ZUKAUFTEIL, BAUGRUPPE):
                werte["material_herkunft"] = KUNDENMATERIAL
        with self.con:
            # Audit 26.11.2026 (G-08): erst das Angebot sperren (UPDATE sperrt die Zeile), dann die Nummer in derselben
            # Transaktion vergeben; vorher lagen Lesen und Einfügen getrennt, zwei Schreiber konnten dieselbe Nr ziehen
            self.con.execute("UPDATE angebote SET geaendert=? WHERE id=?", (self._jetzt(), angebot_id))
            nr = self.con.execute("SELECT COALESCE(MAX(nr), 0) + 1 FROM positionen WHERE angebot_id=?",
                                  (angebot_id,)).fetchone()[0]
            namen = ["angebot_id", "nr"] + list(werte)
            i = self.con.execute(f'INSERT INTO positionen ({", ".join(chr(34) + n + chr(34) for n in namen)}) '
                                 f'VALUES ({", ".join("?" * len(namen))})', [angebot_id, nr] + list(werte.values())).lastrowid
        return i

    @schreibt
    def position_aendern(self, position_id, feld, wert, version=None, erwartet=_OHNE):
        """Ein Feld einer Position ändern. version/erwartet: optimistische Sperre (_konflikt_pruefen). Gibt die neue
        Versionsnummer der Position zurück."""
        POSITIONEN.feld(feld)
        _zahl_pruefen(feld, wert)
        if isinstance(wert, float) and math.isnan(wert):       # wie SQLite: leer (PostgreSQL behielt NaN)
            wert = None
        with self.con:
            self._konflikt_pruefen("positionen", position_id, feld, wert, version, erwartet)
            if feld in step_pruefung.GEMESSEN:      # gemessenes Feld von Hand geändert: Korrektur protokollieren
                r = self.con.execute(f'SELECT "{feld}", step_merkmale FROM positionen WHERE id=?',
                                     (position_id,)).fetchone()
                if r is not None and r[1]:
                    neu = step_pruefung.korrektur(r[1], feld, r[0], wert)
                    if neu != r[1]:
                        self.con.execute("UPDATE positionen SET step_merkmale=? WHERE id=?", (neu, position_id))
            self.con.execute(f'UPDATE positionen SET "{feld}"=? WHERE id=?', (wert, position_id))
            self.con.execute("UPDATE angebote SET geaendert=? WHERE id=(SELECT angebot_id FROM positionen WHERE id=?)",
                             (self._jetzt(), position_id))
        return self.version("positionen", position_id)

    @schreibt
    def positionen_ordnen(self, angebot_id, folge, staffel_schluessel=None, ergebnis=False):
        """Reihenfolge der Positionen ändern (reihenfolge.py), eine Transaktion: folge = [(Positions-ID, Pos.-Nummer)]
        in der neuen Reihenfolge (nr = 1, 2, 3 …); staffel_schluessel = {alt: neu} für die Staffeln je Position;
        ergebnis = umgestellter Schnittplan (False = gespeicherten Plan nicht anfassen, optimiert_am bleibt)."""
        with self.con:
            self.con.executemany("UPDATE positionen SET nr=?, pos=? WHERE id=? AND angebot_id=?",
                                 [(k + 1, pos, pid, angebot_id) for k, (pid, pos) in enumerate(folge)])
            if staffel_schluessel:
                zeilen = self.con.execute("SELECT id, schluessel FROM staffeln WHERE angebot_id=?",
                                          (angebot_id,)).fetchall()
                self.con.executemany("UPDATE staffeln SET schluessel=? WHERE id=?",
                                     [(staffel_schluessel[str(z[1])], z[0]) for z in zeilen
                                      if str(z[1]) in staffel_schluessel])
            if ergebnis is not False:
                self.con.execute("UPDATE angebote SET ergebnis=? WHERE id=?",
                                 (ergebnis_packen(json.dumps(ergebnis, ensure_ascii=False)) if ergebnis else None,
                                  angebot_id))
            self.con.execute("UPDATE angebote SET geaendert=? WHERE id=?", (self._jetzt(), angebot_id))

    @schreibt
    def position_felder(self, position_id, werte):
        """Mehrere Felder einer Position in einer Transaktion setzen (Alternativpositionen: Änderung + Protokoll).
        Gibt nichts zurück."""
        for feld, wert in werte.items():
            POSITIONEN.feld(feld)
            _zahl_pruefen(feld, wert)
        with self.con:
            for feld, wert in werte.items():
                if isinstance(wert, float) and math.isnan(wert):
                    wert = None
                self.con.execute(f'UPDATE positionen SET "{feld}"=? WHERE id=?',
                                 (wert, position_id))
            self.con.execute("UPDATE angebote SET geaendert=? WHERE id=(SELECT angebot_id FROM positionen WHERE id=?)",
                             (self._jetzt(), position_id))

    @schreibt
    def alternative_anlegen(self, quelle_id, werte):
        """Alternativposition (C-2026-007) als vollständige Kopie der Position quelle_id (Hauptposition oder eine
        Alternative zum Duplizieren) samt 3D-Netz anlegen, alles in einer Transaktion. werte: Felder, die die Kopie
        anders bekommt (mindestens alt_gruppe, alt_kennung). Trägt die Hauptposition noch keine Gruppe, bekommt sie
        werte['alt_gruppe']. Ergebnis: ID der neuen Position."""
        q = self.con.execute("SELECT * FROM positionen WHERE id=?", (quelle_id,)).fetchone()
        if q is None:
            raise KeyError(quelle_id)
        q = dict(q)
        neu = {f.name: q.get(f.name) for f in POSITIONEN.felder if q.get(f.name) is not None}
        neu.update(werte)
        neu = {f: w for f, w in neu.items() if w is not None and f not in ("angebot_id", "nr")
               and not (isinstance(w, float) and math.isnan(w))}
        for feld, wert in neu.items():
            _zahl_pruefen(feld, wert)
        # eine Transaktion ohne position_neu: dessen eigenes „with self.con“ würde schon vor dem Netz festschreiben
        with self.con:
            self.con.execute("UPDATE angebote SET geaendert=? WHERE id=?", (self._jetzt(), q["angebot_id"]))
            if not q.get("alt_kennung") and not q.get("alt_gruppe"):
                self.con.execute("UPDATE positionen SET alt_gruppe=? WHERE id=?",
                                 (werte["alt_gruppe"], quelle_id))
            nr = self.con.execute("SELECT COALESCE(MAX(nr), 0) + 1 FROM positionen WHERE angebot_id=?",
                                  (q["angebot_id"],)).fetchone()[0]
            namen = ["angebot_id", "nr"] + list(neu)
            i = self.con.execute(f'INSERT INTO positionen ({", ".join(chr(34) + n + chr(34) for n in namen)}) '
                                 f'VALUES ({", ".join("?" * len(namen))})',
                                 [q["angebot_id"], nr] + list(neu.values())).lastrowid
            self.con.execute("INSERT INTO netze (position_id, daten) SELECT ?, daten FROM netze WHERE position_id=?",
                             (i, quelle_id))
        return i

    @schreibt
    def alternative_tauschen(self, alt_id, haupt_id, kennung_alt):
        """Alternative alt_id wird Hauptposition (Positionsnummer und Platz der bisherigen), die bisherige Hauptposition
        haupt_id bleibt in der Gruppe als Alternative kennung_alt mit Status „ersetzt“ (C-2026-007, E5). Eine
        Transaktion."""
        with self.con:
            a = dict(self.con.execute("SELECT pos, nr FROM positionen WHERE id=?", (alt_id,)).fetchone())
            h = dict(self.con.execute("SELECT pos, nr FROM positionen WHERE id=?", (haupt_id,)).fetchone())
            self.con.execute("UPDATE positionen SET alt_kennung=NULL, alt_status=NULL, pos=?, nr=? "
                             "WHERE id=?", (h["pos"], h["nr"], alt_id))
            self.con.execute("UPDATE positionen SET alt_kennung=?, alt_status='ersetzt', nr=? "
                             "WHERE id=?", (kennung_alt, a["nr"], haupt_id))
            self.con.execute("UPDATE angebote SET geaendert=? WHERE id=(SELECT angebot_id FROM positionen WHERE id=?)",
                             (self._jetzt(), alt_id))

    @schreibt
    def positionen_loeschen(self, ids):
        with self.con:
            self.con.executemany("DELETE FROM positionen WHERE id=?", [(i,) for i in ids])

    # -------------------------------------------------------------- 3D-Netze (STEP-Import)
    @schreibt
    def netz_speichern(self, position_id, daten):
        """Dreiecksnetz einer Position (zlib-komprimiertes JSON, siehe ansicht3d.packen)."""
        with self.con:
            self.con.execute(db_verbindung.NETZ_SETZEN, (position_id, daten))

    @liest
    def netz(self, position_id):
        r = self.con.execute("SELECT daten FROM netze WHERE position_id=?", (position_id,)).fetchone()
        return bytes(r[0]) if r else None

    @liest
    def netz_ids(self, angebot_id):
        """Positions-IDs eines Angebots, für die es ein 3D-Netz gibt."""
        return {r[0] for r in self.con.execute("SELECT n.position_id FROM netze n JOIN positionen p ON "
                                                "p.id = n.position_id WHERE p.angebot_id=?", (angebot_id,))}

    @liest
    def netze(self, angebot_id):
        """{Positions-ID: Netz-Bytes} aller Positionen eines Angebots mit 3D-Daten."""
        return {r[0]: bytes(r[1]) for r in self.con.execute(
            "SELECT n.position_id, n.daten FROM netze n JOIN positionen p ON p.id = n.position_id "
            "WHERE p.angebot_id=?", (angebot_id,))}

    @liest
    def protokoll(self, angebot_id):
        return [json.loads(r[0]) for r in self.con.execute(
            "SELECT zeile FROM step_protokoll WHERE angebot_id=? ORDER BY id", (angebot_id,))]

    @schreibt
    def protokoll_anhaengen(self, angebot_id, zeilen):
        with self.con:
            self.con.executemany("INSERT INTO step_protokoll (angebot_id, zeile) VALUES (?, ?)",
                                 [(angebot_id, json.dumps(z, default=str, ensure_ascii=False)) for z in zeilen])

    # -------------------------------------------------------------- Zeichnungsablage (0.6.10 bis 0.6.23) entfernen
    @schreibt
    def zeichnungen_entfernen(self, ablage):
        """Einmalig (Marke 'zeichnungen_entfernt'): die mit der früheren Zeichnungsablage in den Ordner des Angebots
        (<Ablage>/<Angebotsnummer>) kopierten Dateien löschen und positionen.dokumente leeren. Gelöscht werden nur
        die dort eingetragenen Dateinamen, der Ordner nur, wenn er danach leer ist. Ergebnis: Anzahl gelöschter Dateien."""
        from .ausgabe import dateiname
        if self.einstellung("zeichnungen_entfernt"):
            return 0
        spalten = set(db_verbindung.spalten(self.con, "positionen"))
        geloescht = 0
        if "dokumente" in spalten:
            treffer = self.con.execute(
                "SELECT p.id, p.dokumente, a.nummer FROM positionen p JOIN angebote a ON a.id = p.angebot_id "
                "WHERE p.dokumente IS NOT NULL AND p.dokumente <> ''").fetchall()
            ordner = set()
            for _, text, nummer in treffer:
                try:
                    namen = json.loads(text)
                except (TypeError, ValueError):
                    namen = []
                o = Path(ablage) / dateiname(dict(nummer=nummer))
                for n in namen if isinstance(namen, list) else []:
                    if not n or Path(str(n)).name != str(n):        # nur einfache Dateinamen im Ordner des Angebots
                        continue
                    datei = o / str(n)
                    try:
                        if datei.is_file():
                            datei.unlink()
                            geloescht += 1
                    except OSError:
                        pass
                ordner.add(o)
            for o in ordner:
                with contextlib.suppress(OSError):
                    if o.is_dir() and not any(o.iterdir()):
                        o.rmdir()
            with self.con:
                self.con.execute("UPDATE positionen SET dokumente = NULL")
        self.einstellung_setzen("zeichnungen_entfernt", datetime.date.today().isoformat())
        return geloescht

    # -------------------------------------------------------------- Stand eines Angebots (Rückgängig/Wiederholen)
    @liest
    def angebot_stand(self, angebot_id):
        """Alles, was zu einem Angebot gehört, als Werte (Kopf, Positionen, Staffeln, STEP-Protokoll) plus
        {Positions-ID: Länge} der 3D-Netze. Die Netze selbst holt verlauf.Verlauf nur bei Bedarf. None = gelöscht."""
        a = self.con.execute("SELECT * FROM angebote WHERE id=?", (angebot_id,)).fetchone()
        if a is None:
            return None
        def zeilen(sql):
            return tuple(tuple(r) for r in self.con.execute(sql, (angebot_id,)))
        return dict(
            angebot=tuple((k, a[k]) for k in a.keys()     # Liste-Anzeige (vk_netto, vk_am, stand) ist kein Schritt
                          if k not in ("id", "geaendert", "vk_netto", "stand", "vk_gewinn", "vk_am")),
            positionen=zeilen("SELECT * FROM positionen WHERE angebot_id=? ORDER BY id"),
            staffeln=zeilen("SELECT * FROM staffeln WHERE angebot_id=? ORDER BY id"),
            stufen=zeilen("SELECT * FROM staffel_stufen WHERE angebot_id=? ORDER BY id"),
            protokoll=zeilen("SELECT * FROM step_protokoll WHERE angebot_id=? ORDER BY id"),
            netze=dict(zeilen("SELECT n.position_id, length(n.daten) FROM netze n JOIN positionen p ON "
                              "p.id = n.position_id WHERE p.angebot_id=?")))

    @schreibt
    def angebot_stand_setzen(self, angebot_id, stand, netze):
        """Angebot auf einen mit angebot_stand gelesenen Stand zurücksetzen (eine Transaktion). netze:
        {Positions-ID: Netz-Bytes} für alle Netze des Stands."""
        spalten = {t: db_verbindung.spalten(self.con, t)
                   for t in ("positionen", "staffeln", "staffel_stufen", "step_protokoll")}
        def einsetzen(tabelle, zeilen):
            namen = ", ".join(f'"{n}"' for n in spalten[tabelle])
            self.con.executemany(f'INSERT INTO {tabelle} ({namen}) VALUES ({", ".join("?" * len(spalten[tabelle]))})',
                                 zeilen)
        with self.con:
            werte = dict(stand["angebot"])
            self.con.execute(f'UPDATE angebote SET {", ".join(chr(34) + n + chr(34) + "=?" for n in werte)}, '
                             'geaendert=? WHERE id=?', list(werte.values()) + [self._jetzt(), angebot_id])
            ids = {z[0] for z in stand["positionen"]}
            weg = [r[0] for r in self.con.execute("SELECT id FROM positionen WHERE angebot_id=?", (angebot_id,))
                   if r[0] not in ids]
            self.con.executemany("DELETE FROM positionen WHERE id=?", [(i,) for i in weg])
            namen = spalten["positionen"]
            for z in stand["positionen"]:          # vorhandene ändern (ihre 3D-Netze bleiben), fehlende anlegen
                if self.con.execute("SELECT 1 FROM positionen WHERE id=?", (z[0],)).fetchone():
                    self.con.execute(f'UPDATE positionen SET {", ".join(chr(34) + n + chr(34) + "=?" for n in namen[1:])} '
                                     'WHERE id=?', list(z[1:]) + [z[0]])
                else:
                    einsetzen("positionen", [z])
            for pid in ids:
                if pid in netze:
                    alt = self.con.execute("SELECT length(daten) FROM netze WHERE position_id=?", (pid,)).fetchone()
                    if alt is None or alt[0] != len(netze[pid]):
                        self.con.execute(db_verbindung.NETZ_SETZEN,
                                         (pid, netze[pid]))
                else:
                    self.con.execute("DELETE FROM netze WHERE position_id=?", (pid,))
            for tabelle, schl in (("staffeln", "staffeln"), ("staffel_stufen", "stufen"), ("step_protokoll", "protokoll")):
                self.con.execute(f"DELETE FROM {tabelle} WHERE angebot_id=?", (angebot_id,))
                einsetzen(tabelle, stand.get(schl, ()))

    @schreibt
    def profile_anlegen(self, profile):
        """Profile aus Optimierung (Name) oder STEP-Import anlegen, vorhandene IDs bleiben unverändert."""
        for p in profile:
            if not self.con.execute("SELECT 1 FROM profile WHERE profil_id=?", (p["profil_id"],)).fetchone():
                self.neu("profile", {k: v for k, v in p.items() if k in {f.name for f in TABELLE["profile"].felder}})

    # -------------------------------------------------------------- Einstellungen
    # Großes System-Update 19.11.2026: Einstellungen werden je Aufruf einzeln gelesen (60–70 % aller Anweisungen, bei
    # PostgreSQL je eine Runde zum Server). Jetzt: alle gespeicherten Einstellungen als Text gemerkt, neu gelesen nach
    # jeder Änderung über diese Verbindung (Zähler der Änderungen, offene/verworfene Transaktion) und sobald ein
    # anderes Programm in die Datei schreibt (SQLite: data_version, genau). PostgreSQL: Änderungen anderer
    # Verbindungen zeigt der Stammdaten-Zähler, geprüft höchstens alle EINST_PRUEFEN_S. Jeder Aufruf bekommt wie
    # bisher ein frisch gelesenes Objekt (json.loads), Aufrufer dürfen es ändern.
    EINST_PRUEFEN_S = 0.25

    def _einst_texte(self):
        con = self.con
        if not hasattr(con, "rueckgaengig"):        # fremde Verbindung ohne Zähler verworfener Transaktionen
            return self._einst_sicht(dict(con.execute("SELECT name, wert FROM einstellungen").fetchall()))
        marke = (id(con), con.total_changes, con.in_transaction, con.rueckgaengig)
        c = self.__dict__.get("_einst_merk")
        sqlite = db_verbindung.ist_sqlite(con)
        if c is not None and c[0] == marke:
            if sqlite:
                if c[2] == db_verbindung.aenderungsstand(con):
                    return c[1]
            else:
                jetzt = time.monotonic()
                if jetzt - c[3] < self.EINST_PRUEFEN_S:
                    return c[1]
                if c[2] == self._stand_zaehler():
                    self._einst_merk = (c[0], c[1], c[2], jetzt)
                    return c[1]
        stand = db_verbindung.aenderungsstand(con) if sqlite else self._stand_zaehler()
        texte = self._einst_sicht(dict(con.execute("SELECT name, wert FROM einstellungen").fetchall()))
        self._einst_merk = (marke, texte, stand, time.monotonic())
        return texte

    server = None       # Sitzung am zentralen Server (server_betrieb.Sitzung) oder None (lokale Betriebsart)

    def _einst_sicht(self, texte):
        """Serverbetrieb: Firmenwerte, darüber die eigenen Werte dieses Arbeitsplatzes und Benutzers."""
        if self.server is None:
            return texte
        from . import server_betrieb
        return server_betrieb.sicht(self.server, texte)

    def _stand_zaehler(self):
        if "_stand_schema" not in self.__dict__:      # noch beim Öffnen (vor _stand_einrichten)
            return None
        try:
            return self.con.execute(f"SELECT n FROM {self._stand_schema}stammdaten_stand").fetchone()[0]
        except (AttributeError, sqlite3.Error):
            return None

    @liest
    def einstellung(self, name):
        roh = self._einst_texte().get(name)
        e = EINSTELLUNG.get(name)
        if roh is None:
            return e.vorgabe if e else None
        return _netz_gefiltert(json.loads(roh), e.vorgabe if e else None)

    @liest
    def zuletzt_benutzt(self, quelle, anzahl=8):
        """Zuletzt in Positionen benutzte Profile, Werkstoffe oder Oberflächen, neueste zuerst (Plan Bedienung B7)."""
        spalte = {"profil": "profil_id", "werkstoff": "werkstoff_id", "oberflaeche": "oberflaeche"}.get(quelle)
        if spalte is None:
            return []
        werte = []
        for (w,) in self.con.execute(f'SELECT "{spalte}" FROM positionen WHERE "{spalte}" IS NOT NULL AND '
                                     f'"{spalte}" <> \'\' ORDER BY id DESC LIMIT 300'):
            if w not in werte:
                werte.append(w)
                if len(werte) >= anzahl:
                    break
        return werte

    @schreibt
    def einstellung_setzen(self, name, wert):
        with self.con:
            self._einstellung_schreiben(name, wert)

    def _einstellung_schreiben(self, name, wert):
        netzschutz.wert_pruefen(wert)                # kein Netzwerkpfad außerhalb des Firmennetzes (Audit SYS-004)
        if name == "passwort":
            wert = passwort.speicherwert(wert)       # nie im Klartext in die Datendatei
        gespeichert = name
        if self.server is not None:                  # Serverbetrieb: je Arbeitsplatz/Benutzer eigene Zeile
            from . import server_betrieb
            gespeichert = server_betrieb.gespeicherter_name(self.server, name)
        self.con.execute(db_verbindung.EINSTELLUNG_SETZEN,
                         (gespeichert, json.dumps(wert, ensure_ascii=False)))
        if name == "werkstoff_gleichnamen":
            from . import werkstoff_namen
            werkstoff_namen.eigene_setzen(wert)

    @liest
    def einstellungen(self):
        # eine Abfrage für alle statt einer je Einstellung (Phase 4 Tempo: ~750 Abfragen je Aufruf)
        gespeichert = self._einst_texte()
        return {e.name: _netz_gefiltert(json.loads(gespeichert[e.name]), e.vorgabe) if e.name in gespeichert else e.vorgabe
                for e in EINSTELLUNGEN}

    # -------------------------------------------------------------- Sicherung
    dokumente_ablage = None     # Ablage der Angebotsdokumente (Pfad oder Aufruf ohne Argumente), setzt das Hauptfenster

    @liest
    def dokumente_fuer_sicherung(self):
        """Ablage, die mit jeder Sicherung gespiegelt wird (Schritt 4), oder None (keine Ablage, Einstellung aus).
        Im Hauptthread aufrufen (liest Einstellungen); die Sicherung im Hintergrund bekommt das Ergebnis."""
        a = self.dokumente_ablage
        if a is None or (self.einstellung("sicherung_dokumente") or "ja") == "nein":
            return None
        try:
            a = a() if callable(a) else a
        except OSError:
            return None
        return Path(a) if a else None

    @liest
    def sicherung(self, ordner=None, behalten=SICHERUNGEN_BEHALTEN, zusatz=None, con=None, dokumente=_OHNE):
        """Kopie der Datendatei nach Daten/Sicherung (sqlite-Backup, auch bei offener Datei sicher), danach geprüft
        (Integrität, gleiche Anzahl Angebote und Positionen wie das Original) und mit einer Beschreibung
        <name>.json daneben (Version, Schema, Zeit, Anzahlen, Prüfsumme). Scheitert die Prüfung, wird die Kopie
        gelöscht und SicherungFehler (ein OSError) ausgelöst.
        zusatz: 'beenden' u. ä. = eine Datei je Tag, die überschrieben wird; 'vor_…' (vor_update, vor_Schema_N,
        vor_Wiederherstellung) = geschützte Sicherung mit Uhrzeit, wird nie überschrieben.
        Aufräumen: von den laufenden Sicherungen bleiben `behalten` (None: gestaffelt, STAFFEL), von jeder Art
        geschützter Sicherungen GESCHUETZT_BEHALTEN (vor_update: 3); die Datendatei selbst wird nie gelöscht.
        con: eigene Verbindung zur Datendatei (Sicherung im Hintergrund, sicherung_heute): kopiert in kleinen
        Schritten, damit das Programm weiter speichern kann; ändert sich dabei die Anzahl Angebote, wird einmal neu
        kopiert. Ergebnis: Pfad der Sicherung.
        Wenn eine Ablage bekannt ist (dokumente: Pfad, None = keine; Vorgabe dokumente_fuer_sicherung()), kommt der
        Spiegel der Angebotsdokumente mit Liste <name>.dokumente.json dazu (dokumente_sicherung); das bricht die
        Sicherung nicht ab, Fehler stehen in der Beschreibung und im Protokoll.
        Nur EIN Format je Sicherung (Patrick 15.12.2026: „doppelte Absicherungen und Datenspeicherungen sind
        unzulässig“): seit 0.9.723 kein zusätzliches PostgreSQL-Abbild (.pgdump) mehr. Die geprüfte SQLite-Kopie
        lässt sich auch in PostgreSQL zurückholen (db_kopie.sqlite_nach_pg, wöchentliche Probe). Abbilder älterer
        Versionen neben einer geprüften Kopie (mit Beschreibung) werden beim Aufräumen entfernt
        (_abbilder_doppelt_weg)."""
        if dokumente is _OHNE:
            dokumente = self.dokumente_fuer_sicherung() if con is None else None
        ordner = Path(ordner) if ordner else self.pfad.parent / "Sicherung"
        ordner.mkdir(parents=True, exist_ok=True)
        jetzt = datetime.datetime.now()
        if zusatz and not zusatz.startswith("vor_"):
            ziel = ordner / f"{self.pfad.stem}_{jetzt:%Y-%m-%d}_{zusatz}.db"
            _sicherung_loeschen(ziel)
        else:
            name = f"{self.pfad.stem}_{jetzt:%Y-%m-%d_%H%M%S}" + (f"_{zusatz}" if zusatz else "")
            ziel, n = ordner / f"{name}.db", 1
            while ziel.exists():
                ziel = ordner / f"{name}_{n}.db"
                n += 1
        quelle = con or self.con
        for versuch in range(2 if con is not None else 1):
            kopie = sqlite3.connect(ziel)
            try:
                with kopie:
                    quelle.backup(kopie, pages=1024 if con is not None else -1, sleep=0.005)
            finally:
                kopie.close()
            soll = _anzahlen(quelle)
            if con is None or _anzahlen_datei(ziel) == soll:
                break
        try:
            info = datei_pruefen(ziel)
            if info["anzahl"] != soll:
                raise SicherungFehler(f"Die Sicherung {ziel} ist unvollständig: {info['anzahl']} statt {soll}")
        except SicherungFehler:
            _sicherung_loeschen(ziel)
            raise
        info.update(art=zusatz or "", erstellt=jetzt.isoformat(timespec="seconds"), quelle=str(self.pfad))
        info.update(self._sicherung_zusaetze(quelle, ziel, dokumente))
        ziel.with_suffix(".json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
        # im Hintergrund (con) liest SicherungLauf die Einstellung vorab und übergibt sie als behalten
        fest = behalten if con is not None else self._sicherungen_fest() if behalten is None else None
        if fest:                # Einstellung „Sicherungen behalten“ (Supportpaket 09.12.2026): feste Anzahl
            behalten = fest
        # nach Zeit (mehrere Sicherungen in einer Sekunde heißen _1, _2 … _10 und sortieren nach Namen falsch)
        alle = sorted(ordner.glob(f"{self.pfad.stem}_*.db"), key=lambda p: (p.stat().st_mtime_ns, p.name))
        laufend = [p for p in alle if _geschuetzt(p) is None]
        weg = laufend[:max(0, len(laufend) - behalten)] if behalten is not None else _gestaffelt_weg(laufend)
        for art in {_geschuetzt(p) for p in alle} - {None}:
            gleich = [p for p in alle if _geschuetzt(p) == art]
            je_art = GESCHUETZT_JE_ART.get(art, GESCHUETZT_BEHALTEN)
            weg += gleich[:max(0, len(gleich) - (min(je_art, fest) if fest else je_art))]
        for p in weg:
            if p != ziel:
                _sicherung_loeschen(p)
        _abbilder_doppelt_weg(ordner, self.pfad.stem)
        return ziel

    def _sicherungen_fest(self):
        """Einstellung sicherungen_behalten als Anzahl (> 0) oder None (gestaffelt bzw. nicht lesbar)."""
        try:
            n = int(float(self.einstellung("sicherungen_behalten") or 0))
        except (TypeError, ValueError, sqlite3.Error):
            return None
        return n if n > 0 else None

    def _sicherung_zusaetze(self, quelle, ziel, dokumente):
        """Angebotsdokumente und Anfrage-Akten zur Sicherung ziel; Ergebnis: Felder für die Beschreibung."""
        from . import dokumente_sicherung, protokoll
        info = {}
        if dokumente is not None:
            try:
                z = dokumente_sicherung.spiegeln(dokumente, ziel.parent, liste_fuer=ziel)
                info["dokumente"] = dokumente_sicherung.text(z)
                if z["fehler"]:
                    info["dokumente_fehler"] = z["fehler"][:20]
                    protokoll.warnung(f"Sicherung {ziel.name}: {len(z['fehler'])} Dokumente nicht lesbar, z. B. "
                                      f"{z['fehler'][0]}")
            except OSError as e:
                info["dokumente_fehler"] = [str(e)]
                protokoll.warnung(f"Sicherung {ziel.name}: Angebotsdokumente nicht gesichert ({e})")
        try:                            # Anfrage-Akten (Mails, Dokumente, Verlauf) mitsichern (20.11.2026)
            from . import anfragen_akten
            akten = anfragen_akten.wurzel(self)
            if akten.is_dir():
                z = dokumente_sicherung.spiegeln(akten, ziel.parent, ordner=dokumente_sicherung.ANFRAGEN)
                info["anfragen"] = dokumente_sicherung.text(z)
        except Exception as e:          # noqa: BLE001 – Sicherung der Datenbank darf daran nie scheitern
            protokoll.warnung(f"Sicherung {ziel.name}: Anfrage-Akten nicht gesichert ({e})")
        return info

    @liest
    def sicherung_heute(self, ordner=None, hintergrund=False):
        """Beim Start: eine Sicherung je Tag. hintergrund=True: in einem eigenen Thread mit eigener Verbindung (bei
        großen Datendateien dauert sie, Prüfung Datenbank bei vielen Angeboten 4b); Ergebnis dann SicherungLauf
        (oder None, wenn heute schon gesichert)."""
        if self.server is not None:      # Serverbetrieb: der Server sichert zentral, kein Arbeitsplatz kopiert alles
            return None
        ordner = Path(ordner) if ordner else self.pfad.parent / "Sicherung"
        # nur fertige Sicherungen zählen (die .json kommt als Letztes): eine durch einen Windows-Neustart halb
        # geschriebene Datei verhinderte sonst die Sicherung des ganzen Tages (Windows-Update-Sicherheit 26.11.2026)
        if any(p.with_suffix(".json").is_file()
               for p in ordner.glob(f"{self.pfad.stem}_{datetime.date.today():%Y-%m-%d}_*.db")):
            return None
        if not hintergrund:
            return self.sicherung(ordner)
        return SicherungLauf(self, ordner, self.dokumente_fuer_sicherung())

    @liest
    def sicherungen(self, zusatz=None):
        """Sicherung nach Daten/Sicherung und, falls eingestellt, in den zweiten Sicherungsordner.
        Ergebnis: (Pfade, Fehlertext oder None) – ein nicht erreichbarer zweiter Ordner (Netzlaufwerk,
        USB-Stick fehlt) verhindert die erste Sicherung nicht."""
        if self.server is not None and zusatz == "beenden":     # Serverbetrieb: der Server sichert zentral
            return [], None
        pfade = [self.sicherung(zusatz=zusatz)]
        fehler = None
        ordner2 = (self.einstellung("sicherung_ordner2") or "").strip()
        if ordner2 and not self.andere_platte(ordner2):
            ordner2 = ""                     # Patrick 15.12.2026: keine zweite Kopie auf derselben Platte
        if ordner2:
            try:
                pfade.append(self.sicherung(ordner2, zusatz=zusatz))
            except OSError as e:
                fehler = f"Zweiter Sicherungsordner nicht erreichbar ({ordner2}): {e}"
        gemeinsam = self.sicherung_gemeinsam() if zusatz == "beenden" else None
        if gemeinsam is not None and not self.andere_platte(gemeinsam):
            gemeinsam = None
        if gemeinsam is not None:            # Beenden: auch in den gemeinsamen Ordner (Patrick 28.10.2026)
            try:
                pfade.append(self.sicherung(gemeinsam, behalten=SICHERUNGEN_GEMEINSAM, zusatz=zusatz, dokumente=None))
            except OSError as e:
                fehler = fehler or f"Gemeinsamer Ordner nicht erreichbar ({gemeinsam}): {e}"
        return pfade, fehler

    @liest
    def andere_platte(self, ordner):
        """True, wenn `ordner` auf einem anderen Laufwerk liegt als die Datendatei. Nur dann wird dorthin eine
        weitere Sicherung geschrieben: eine zweite Kopie auf derselben Platte schützt weder vor einer vollen noch vor
        einer defekten Platte und ist nur doppelt belegter Platz (Patrick 15.12.2026: „Nur zweiter Ordner, wenn
        andere Platte“). Wird ein Ordner deshalb übergangen, steht das einmal je Lauf im Protokoll."""
        from . import protokoll
        if not gleiches_laufwerk(self.pfad.parent, ordner):
            return True
        if str(ordner) not in _GLEICHE_PLATTE_GEMELDET:
            _GLEICHE_PLATTE_GEMELDET.add(str(ordner))
            protokoll.warnung(f"Sicherung: {ordner} liegt auf derselben Platte wie die Daten und wird nicht "
                              f"beschrieben (eine Kopie genügt; Speicher und Sicherungen …, Hinweis M4)")
        return False

    @liest
    def sicherung_gemeinsam(self):
        """Ordner Sicherungen/<Kürzel> im gemeinsamen Ordner (Einstellung teilen_sicherung) oder None."""
        u = teilen.unterordner(self, teilen.SICHERUNGEN, "teilen_sicherung")
        return u / teilen.kuerzel(self) if u is not None else None

    @liest
    def sicherungsordner(self):
        """Ordner mit Sicherungen: Daten/Sicherung und, falls eingestellt und vorhanden, der zweite Ordner."""
        ordner = [self.pfad.parent / "Sicherung"]
        ordner2 = (self.einstellung("sicherung_ordner2") or "").strip()
        if ordner2 and Path(ordner2).is_dir():
            ordner.append(Path(ordner2))
        gemeinsam = self.sicherung_gemeinsam()
        if gemeinsam is not None and gemeinsam.is_dir():
            ordner.append(gemeinsam)
        return ordner

    @erlaubt
    def wiederherstellen(self, quelle, zusatz="vor_Wiederherstellung"):
        """Datendatei durch eine Sicherung, eine Datendatei oder eine Export-Datei (.zip) ersetzen. Vorher wird die
        Quelle geprüft (Integrität, nicht von einer neueren Programmversion) und der jetzige Stand gesichert
        (Sicherung mit `zusatz`, geschützt). Der Inhalt wird in die offene Datei kopiert, danach werden ältere
        Schemas wie beim Öffnen erweitert. Ergebnis: (Beschreibung der Quelle, Pfad der Sicherung des alten Stands).
        Ein PostgreSQL-Abbild (.pgdump, Schritt 4) wird erst in eine SQLite-Datei verwandelt und dann genauso
        eingelesen."""
        from . import pg_abbild
        if Path(quelle).suffix.lower() == pg_abbild.ENDUNG:
            if db_verbindung.ist_sqlite(self.con):
                raise SicherungFehler("Ein PostgreSQL-Abbild lässt sich nur mit PostgreSQL einlesen.")
            with tempfile.TemporaryDirectory() as tmp:
                datei = pg_abbild.nach_sqlite(self.con, quelle, Path(tmp) / f"{Path(quelle).stem}.db")
                return self.wiederherstellen(datei, zusatz=zusatz)
        with _quelle_entpacken(quelle) as datei:
            info = datei_pruefen(datei)
            if info["schema"] > SCHEMA_VERSION:
                raise SicherungFehler(f"{Path(quelle).name} stammt von einer neueren Programmversion (Schema "
                                      f"{info['schema']}, dieses Programm kennt {SCHEMA_VERSION}). Bitte zuerst das "
                                      "Programm aktualisieren.")
            vorher = self.sicherung(zusatz=zusatz)
            quelle_con = _nur_lesen(datei)
            try:
                if db_verbindung.ist_sqlite(self.con):
                    quelle_con.backup(self.con.roh)
                else:                       # PostgreSQL: Inhalt der Datei übernehmen (db_kopie)
                    from . import db_kopie
                    db_kopie.sqlite_nach_pg(quelle_con, self.con)
            finally:
                quelle_con.close()
        self._anlegen()
        return info, vorher

    @liest
    def exportieren(self, ziel):
        """Alle Daten in eine Export-Datei (ZIP mit rohrlaser.db und info.json: Version, Schema, Anzahlen, Prüfsumme)
        zum Umziehen zwischen portabler und installierter Version oder auf einen anderen Rechner. Ergebnis: info."""
        ziel = Path(ziel)
        ziel.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            kopie_pfad = Path(tmp) / "rohrlaser.db"
            kopie = sqlite3.connect(kopie_pfad)
            try:
                with kopie:
                    self.con.backup(kopie)
            finally:
                kopie.close()
            info = datei_pruefen(kopie_pfad)
            info.update(art="Export", erstellt=datetime.datetime.now().isoformat(timespec="seconds"),
                        quelle=str(self.pfad))
            neu = ziel.with_name(ziel.name + ".neu")
            with zipfile.ZipFile(neu, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(kopie_pfad, EXPORT_DATEI)
                z.writestr(EXPORT_INFO, json.dumps(info, indent=1, ensure_ascii=False))
            os.replace(neu, ziel)
        return info


GESCHUETZT_BEHALTEN = 10       # je Art geschützter Sicherungen (vor_update, vor_Schema, vor_Wiederherstellung …)
GESCHUETZT_JE_ART = {"update": 3}       # vor jedem Update eine volle Kopie: die letzten 3 reichen (4b)


def _gestaffelt_weg(laufend, heute=None):
    """Laufende Sicherungen (alt -> neu), die nach STAFFEL wegfallen: behalten werden alle der letzten STAFFEL['tage']
    Tage und je Kalenderwoche bzw. Monat die neueste, für die letzten STAFFEL['wochen'] Wochen und
    STAFFEL['monate'] Monate mit Sicherung. Datum = Änderungszeit der Datei."""
    heute = heute or datetime.date.today()
    datum = {p: datetime.date.fromtimestamp(p.stat().st_mtime) for p in laufend}
    behalten, wochen, monate = set(), [], []
    for p in reversed(laufend):                     # neueste zuerst
        d = datum[p]
        if (heute - d).days < STAFFEL["tage"]:
            behalten.add(p)
        w, m = d.isocalendar()[:2], (d.year, d.month)
        if w not in wochen and len(wochen) < STAFFEL["wochen"]:
            wochen.append(w)
            behalten.add(p)
        if m not in monate and len(monate) < STAFFEL["monate"]:
            monate.append(m)
            behalten.add(p)
    return [p for p in laufend if p not in behalten]
EXPORT_DATEI = "rohrlaser.db"
EXPORT_INFO = "info.json"


class SicherungFehler(OSError):
    pass


def _geschuetzt(pfad):
    """Art einer geschützten Sicherung ('update', 'Schema', 'Wiederherstellung', 'Import') oder None."""
    name = Path(pfad).stem
    if "_vor_" not in name:
        return None
    art = name.split("_vor_", 1)[1]
    return re.sub(r"(_\d+)+$", "", art)


def _nur_lesen(pfad):
    """Datei zum Lesen öffnen (nur SELECT/PRAGMA). Ohne URI-Modus, damit auch UNC-Pfade und Sonderzeichen gehen;
    eine fehlende Datei wird nicht angelegt."""
    if not Path(pfad).is_file():
        raise SicherungFehler(f"{pfad} gibt es nicht.")
    return sqlite3.connect(Path(pfad))


_GLEICHE_PLATTE_GEMELDET = set()


def gleiches_laufwerk(a, b):
    """True, wenn beide Ordner auf demselben Laufwerk liegen (eigener Name, damit Tests es ersetzen können)."""
    from . import speicheranalyse
    return speicheranalyse.gleiches_laufwerk(a, b)


def _abbilder_doppelt_weg(ordner, stamm):
    """PostgreSQL-Abbilder (.pgdump) älterer Versionen entfernen, wenn daneben die geprüfte SQLite-Kopie derselben
    Sicherung liegt (Datei nicht leer und Beschreibung .json vorhanden, die erst nach bestandener Prüfung entsteht).
    Ein Abbild ohne solche Kopie bleibt (es ist dann die einzige Sicherung). Ergebnis: Anzahl entfernter Abbilder."""
    from . import protokoll
    n = 0
    for abbild in Path(ordner).glob(f"{stamm}_*.pgdump"):
        kopie = abbild.with_suffix(".db")
        try:
            if kopie.stat().st_size > 0 and kopie.with_suffix(".json").is_file():
                abbild.unlink()
                n += 1
        except FileNotFoundError:
            continue
        except OSError as e:
            protokoll.warnung(f"Sicherung: doppeltes Abbild {abbild.name} nicht entfernt ({e})")
    return n


def _sicherung_loeschen(pfad):
    """Sicherung mit Beschreibung, PostgreSQL-Abbild und Dokumentenliste (Schritt 4) löschen."""
    p = Path(pfad)
    for weg in (p, p.with_suffix(".json"), p.with_suffix(".pgdump"), p.with_name(p.stem + ".dokumente.json")):
        weg.unlink(missing_ok=True)


class SicherungLauf:
    """Tägliche Sicherung im Hintergrund (Datenbank.sicherung_heute): fertig(), warten(), pfad oder fehler."""

    def __init__(self, db, ordner, dokumente=None):
        import threading
        self.pfad = self.fehler = self.pruefung = None
        self.info = {}
        self._behalten = db._sicherungen_fest()     # Einstellung hier lesen, nicht im Faden (eigene Verbindung)
        self._thread = threading.Thread(target=self._lauf, args=(db, ordner, dokumente), name="Sicherung",
                                        daemon=True)
        self._thread.start()
        from . import hintergrund
        hintergrund.melden(self._thread)

    def _lauf(self, db, ordner, dokumente):
        from . import pruef_wiederherstellung
        sqlite = db_verbindung.ist_sqlite(db.con)
        con = sqlite3.connect(db.pfad, timeout=30) if sqlite else db.con.zweite()
        try:
            self.pfad = db.sicherung(ordner, behalten=self._behalten, con=con, dokumente=dokumente)
            try:
                self.info = json.loads(self.pfad.with_suffix(".json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.info = {}
            # Phase 7: einmal je Woche die neue Sicherung probeweise wiederherstellen
            if pruef_wiederherstellung.faellig(db):
                self.pruefung = pruef_wiederherstellung.pruefen(db, self.pfad, pg=None if sqlite else con)
        except Exception as e:      # noqa: BLE001 – im Programm als Meldung
            self.fehler = e
        finally:
            con.close()

    def fertig(self):
        return not self._thread.is_alive()

    def warten(self, sekunden=None):
        """Vor dem Beenden: Sicherung zu Ende schreiben lassen. Ergebnis: fertig?"""
        self._thread.join(sekunden)
        return self.fertig()


def ergebnis_packen(text):
    """Schnittplan-JSON (angebote.ergebnis) für die Datendatei: zlib-gepackt (Schema 67, Prüfung Datenbank bei vielen
    Angeboten 4b), etwa ein Zehntel der Größe."""
    return zlib.compress(text.encode("utf-8"), 6) if text else None


def ergebnis_text(wert):
    """JSON-Text aus angebote.ergebnis, gepackt (Schema 67) oder noch als Text (ältere Datei, Kollegen-Angebot)."""
    if isinstance(wert, (bytes, memoryview)):
        return zlib.decompress(bytes(wert)).decode("utf-8")
    return wert


def _anzahlen_datei(pfad):
    con = sqlite3.connect(pfad)
    try:
        return _anzahlen(con)
    finally:
        con.close()


def _anzahlen(con):
    """Anzahl Zeilen der wichtigsten Tabellen (Angebote heißen in Dateien vor Schema 6 noch 'auftraege')."""
    tabellen = set(db_verbindung.tabellen(con))
    anzahl = {}
    for t in ("angebote", "auftraege", "positionen", "kunden", "preise"):
        if t in tabellen:
            anzahl["angebote" if t == "auftraege" else t] = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
    return anzahl


def datei_info(pfad):
    """Version und Inhalt einer Datendatei oder Sicherung, ohne sie zu verändern (für Listen; ohne Prüfung)."""
    con = _nur_lesen(pfad)
    try:
        info = verbindung_info(con)
    finally:
        con.close()
    return dict(info, groesse=Path(pfad).stat().st_size)


def verbindung_info(con):
    """Version und Inhalt der Datenbank hinter einer offenen Verbindung (SQLite oder PostgreSQL), wie datei_info."""
    schema = db_verbindung.schema_version(con)
    tabellen = set(db_verbindung.tabellen(con))
    anzahl = _anzahlen(con)
    letzte = None
    if "angebote" in tabellen:
        letzte = con.execute("SELECT MAX(geaendert) FROM angebote").fetchone()[0]
    return dict(schema=schema, anzahl=anzahl, letzte_aenderung=letzte)


def datei_pruefen(pfad):
    """Prüft eine Datendatei oder Sicherung (lesbar, Integrität, Tabellen des Programms). Ergebnis: info wie
    datei_info, dazu Programmversion und Prüfsumme; sonst SicherungFehler."""
    from . import VERSION
    pfad = Path(pfad)
    try:
        con = _nur_lesen(pfad)
        try:
            ergebnis = con.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            con.close()
        if ergebnis != "ok":
            raise SicherungFehler(f"{pfad.name} ist beschädigt: {ergebnis}")
        info = datei_info(pfad)
    except sqlite3.DatabaseError as e:
        raise SicherungFehler(f"{pfad.name} ist keine lesbare Datendatei: {e}") from e
    if "angebote" not in info["anzahl"] or "preise" not in info["anzahl"]:
        raise SicherungFehler(f"{pfad.name} ist keine Datendatei dieses Programms.")
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for teil in iter(lambda: f.read(1 << 20), b""):
            h.update(teil)
    info.update(version=VERSION, sha256=h.hexdigest())
    return info


@contextlib.contextmanager
def _quelle_entpacken(quelle):
    """Pfad einer .db direkt; aus einer Export-Datei (.zip) die Datendatei in einen temporären Ordner, mit
    Vergleich der Prüfsumme aus info.json."""
    quelle = Path(quelle)
    if not zipfile.is_zipfile(quelle):
        yield quelle
        return
    with tempfile.TemporaryDirectory() as tmp:
        try:
            with zipfile.ZipFile(quelle) as z:
                info = json.loads(z.read(EXPORT_INFO).decode("utf-8"))
                z.extract(EXPORT_DATEI, tmp)
        except (KeyError, ValueError, zipfile.BadZipFile) as e:
            raise SicherungFehler(f"{quelle.name} ist keine Export-Datei dieses Programms: {e}") from e
        datei = Path(tmp) / EXPORT_DATEI
        if datei_pruefen(datei)["sha256"] != info.get("sha256"):
            raise SicherungFehler(f"{quelle.name}: Prüfsumme stimmt nicht, die Datei ist beschädigt.")
        yield datei


def datei_uebernehmen(quelle, ziel):
    """Ohne offene Datenbank (erster Start, Datendatei lässt sich nicht öffnen): Quelle (.db oder Export .zip)
    prüfen und als `ziel` ablegen. Eine vorhandene Zieldatei wird nicht gelöscht, sondern nach Sicherung/
    <name>_<Zeit>_vor_Uebernahme.db verschoben. Ergebnis: info der Quelle."""
    ziel = Path(ziel)
    with _quelle_entpacken(quelle) as datei:
        info = datei_pruefen(datei)
        if info["schema"] > SCHEMA_VERSION:
            raise SicherungFehler(f"{Path(quelle).name} stammt von einer neueren Programmversion (Schema "
                                  f"{info['schema']}). Bitte zuerst das Programm aktualisieren.")
        ziel.parent.mkdir(parents=True, exist_ok=True)
        neu = ziel.with_name(ziel.name + ".neu")
        shutil.copyfile(datei, neu)
        if ziel.exists():
            alt = ziel.parent / "Sicherung" / f"{ziel.stem}_{datetime.datetime.now():%Y-%m-%d_%H%M%S}_vor_Uebernahme.db"
            alt.parent.mkdir(parents=True, exist_ok=True)
            os.replace(ziel, alt)
        os.replace(neu, ziel)
    return info
