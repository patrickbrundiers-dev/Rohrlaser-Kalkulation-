"""Gemeinsamer Testlauf (Plan „Intelligenteres Programm“ C4): alle Testskripte parallel in eigenen Prozessen, mit
Laufzeit je Test und Zusammenfassung. Ersetzt im Workflow die lange Einzelliste.

Die Liste TESTS legt Reihenfolge und Umgebung fest (reproduzierbar: gestartet wird immer in dieser Reihenfolge,
ausgegeben wird in dieser Reihenfolge, egal welcher Test zuerst fertig ist). Jede Datei tests/test_*.py muss in
TESTS, LANGSAM oder EIGEN stehen – eine neue Testdatei ohne Eintrag macht den Lauf rot, damit sie nicht vergessen wird.

Schneller Lauf (Optimierungsplan 04.11.2026, E2): mit --teil K/N läuft nur ein Teil der Tests; die Teile werden nach
den Laufzeiten aus tests/laufzeiten.json gleich lang verteilt (der Workflow startet drei Teile auf drei Rechnern
gleichzeitig). Innerhalb eines Laufs starten die langsamsten Tests zuerst. Ein roter Test wird am Ende einmal allein
wiederholt: grün beim zweiten Mal heißt „instabil“ (steht in der Zusammenfassung, der Lauf bleibt grün), rot bleibt rot.

Aufruf: python tests/alle.py [-j N] [--teil K/N] [--langsam] [--nur MUSTER …] [--markdown DATEI] [--coverage]
  -j N        so viele Tests gleichzeitig (Vorgabe: Anzahl Prozessorkerne)
  --teil K/N  nur Teil K von N (nach Laufzeit gleich verteilt)
  --laufzeiten DATEI  gemessene Laufzeiten als JSON schreiben (für tests/laufzeiten.json)
  --langsam   auch die langsamen Tests (LANGSAM; im Workflow nur beim Sammel-Release von Hand)
  --nur       nur Tests, deren Name eines der Muster enthält
  --markdown  Zusammenfassung als Markdown-Tabelle anhängen (z. B. "$GITHUB_STEP_SUMMARY")
  --coverage  jeden Test mit coverage (nur Entwicklung, requirements-dev.txt) laufen lassen; danach
              python -m coverage combine && python -m coverage report
"""
import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
QT = {"QT_QPA_PLATFORM": "offscreen"}

# (Datei, Umgebung) – erst STEP-Messung und Optimierung, dann die Programm-Tests (Reihenfolge wie bisher im Workflow)
TESTS = [
    ("test_step_import.py", {}),
    ("test_step_drop.py", QT),
    ("test_step_regression.py", {}),
    ("test_step_sammlung.py", {}),
    ("test_vollkoerper_rohr.py", {}),
    ("test_step_wie_modell.py", {}),
    ("test_step_einlesen.py", {}),
    ("test_step_profile.py", QT),
    ("test_step_wand_ecken.py", {}),
    ("test_step_konturen.py", {}),
    ("test_step_anbau.py", {}),
    ("test_anbau_pruefen.py", {}),
    ("test_step_rahmengestell.py", QT),
    ("test_speicheranalyse.py", {}),
    ("test_speicher_fenster.py", QT),
    ("test_aufbewahrung.py", {}),
    ("test_step_ergebnis.py", QT),
    ("test_3d_step.py", QT),
    ("test_rundreise.py", QT),
    ("test_rundreise_s7_2412.py", QT),
    ("test_step_viewer.py", QT),
    ("test_sofort3d_0112.py", QT),
    ("test_step_bild_sofort.py", QT),
    ("test_vorab_netz.py", QT),
    ("test_erstes_bild_v5.py", QT),
    ("test_viewer_dienst_v6.py", QT),
    ("test_messung_zeitlimit.py", QT),
    ("test_konturen_viewer_2511.py", QT),
    ("test_step_fase.py", {}),
    ("test_fase_3d.py", QT),
    ("test_step_export.py", QT),
    ("test_baugruppe_step.py", QT),
    ("test_step_mutter.py", QT),
    ("test_anbau_gravur.py", QT),
    ("test_naht_spalt.py", QT),
    ("test_zeichnung_baugruppe.py", QT),
    ("test_step_kantteile.py", {}),
    ("test_step_gravur_tempo.py", {}),
    ("test_tempo_1811.py", {}),
    ("test_support_1911.py", QT),
    ("test_support_2411.py", QT),
    ("test_support_0112.py", QT),
    ("test_support_0212.py", QT),
    ("test_support_1712.py", QT),
    ("test_support_0912.py", QT),
    ("test_erkennung_schlitz_naht.py", {}),
    ("test_kerbbiegen.py", {}),
    ("test_abwicklungskern.py", {}),
    ("test_abwicklungskern_2.py", {}),
    ("test_abwicklung_analytisch.py", {}),
    ("test_referenz_konturen.py", {}),
    ("test_merkmal_quote.py", {}),
    ("test_offenes_rohr.py", QT),
    ("test_rohr_ausschnitt.py", {}),
    ("test_winkel_virtuell.py", QT),
    ("test_virtuell_nutzen.py", QT),
    ("test_nasen_geometrie.py", QT),
    ("test_step_importfehler.py", QT),
    ("test_step_pruefung.py", QT),
    ("test_step_editor_wie_step.py", QT),
    ("test_step_rohranschluss.py", QT),
    ("test_step_durchbruch.py", QT),
    ("test_gravur_erkennung.py", QT),
    ("test_rohr_aufgeschnitten.py", QT),
    ("test_flachstahl_enden.py", QT),
    ("test_fasen_ecken.py", QT),
    ("test_gewinde_modelliert.py", {}),
    ("test_a4_pruefsammlung.py", {}),
    ("test_editoren_gleich.py", {}),
    ("test_normteile_preis.py", {}),
    ("test_normteile_ohne_preis.py", {}),
    ("test_aufteilen.py", {}),
    ("test_aufteilen_bolzen.py", {}),
    ("test_paket5_import.py", {}),
    ("test_paket6_kanten.py", {}),
    ("test_paket_k.py", {}),
    ("test_paket7.py", {}),
    ("test_pruefdialog_m1_m3.py", {}),
    ("test_step_pruef_modell.py", {}),
    ("test_step_pruef_kopf.py", {}),
    ("test_step_pruef_detail.py", {}),
    ("test_step_startfenster.py", {}),
    ("test_step_nebenfenster.py", {}),
    ("test_step_importbericht.py", {}),
    ("test_step_import_fingerabdruck.py", {}),
    ("test_paket9.py", {}),
    ("test_paket10.py", {}),
    ("test_paket11.py", {}),
    ("test_zeitlimit_vereinfacht.py", {}),
    ("test_langsam_hintergrund.py", {}),
    ("test_pruefsammlung_waechst.py", {}),
    ("test_rueckfragen_0711.py", {}),
    ("test_lage_tempo.py", {}),
    ("test_step_gegenprobe_vorab.py", QT),
    ("test_zukaufteile_step.py", QT),
    ("test_normteil_namen.py", {}),
    ("test_art_verlauf.py", {}),
    ("test_klassifizierung.py", {}),
    ("test_normteil_katalog.py", {}),
    ("test_normteil_abgleich.py", {}),
    ("test_step_lernen_v2.py", {}),
    ("test_unterarten.py", {}),
    ("test_nachmessung_klasse.py", {}),
    ("test_normteil_baugruppe.py", {}),
    ("test_rohrimport_plan.py", QT),
    ("test_auswahl_3d.py", QT),
    ("test_ausschnitt_tiefe.py", QT),
    ("test_import_erkennung.py", {}),
    ("test_revision_chance.py", {}),
    ("test_neu_einlesen.py", {}),
    ("test_step_gedreht.py", {}),
    ("test_step_enden_lage.py", {}),
    ("test_step_enden_grenzfaelle.py", {}),
    ("test_step_enden_pruefung.py", {}),
    ("test_step_schritte.py", QT),
    ("test_step_senden.py", {}),
    ("test_step_kritisch.py", QT),
    ("test_step_jede_kontur.py", QT),
    ("test_gehrung_2d.py", QT),
    ("test_gehrung_2d_umstellen.py", QT),
    ("test_step_robust.py", QT),
    ("test_step_laserteile.py", QT),
    ("test_step_messung_robust.py", QT),
    ("test_step_ohne_koerper.py", {}),
    ("test_step_gravur.py", QT),
    ("test_step_struktur.py", {}),
    ("test_step_leistung.py", {}),
    ("test_ansicht_gl.py", {}),
    ("test_schnittkoerper.py", {}),
    ("test_optimierung.py", {}),
    ("test_nesting_unabhaengig.py", {}),
    ("test_gesamtpruefung_2511.py", {}),
    ("test_architektur_2611.py", {}),
    ("test_toleranzregister.py", {}),
    ("test_referenz_stempel.py", {}),
    ("test_architektur_nextube.py", {}),
    ("test_versionen_m2.py", {}),
    ("test_server_rechte_m2.py", {}),
    ("test_ausnahmen_zaehler.py", {}),
    ("test_stangenende.py", QT),
    ("test_fertigungslos.py", QT),
    ("test_pruefung_artube.py", {}),
    ("test_laserzeit_artube.py", {}),
    ("test_werkstatt_artube.py", {}),
    ("test_wenden_artube.py", {}),
    ("test_nesting_wenden.py", {}),
    ("test_step_enden_editor.py", {}),
    ("test_ovalprofile.py", {}),
    ("test_ovalrohr_editor.py", QT),
    ("test_3d_alle_konturen.py", QT),
    ("test_konturen_matrix.py", QT),
    ("test_laengsfasen_2412.py", QT),
    ("test_kant_c_radien_2412.py", {}),
    ("test_material_dubletten_2512.py", QT),
    ("test_verschneidung_2512.py", QT),
    ("test_beruehrende_bohrungen_2412.py", QT),
    ("test_supportpaket_3011.py", QT),
    ("test_fehler_0111.py", QT),
    ("test_fehler_0511.py", QT),
    ("test_bedienung_0611.py", QT),
    ("test_navigation.py", QT),
    ("test_drei_spalten.py", QT),
    ("test_pruefrundgang_1311.py", QT),
    ("test_links_einklappen.py", QT),
    ("test_offene_punkte.py", QT),
    ("test_kacheln.py", QT),
    ("test_einstellungen_teilen.py", QT),
    ("test_design_werte.py", {}),
    ("test_positions_detail.py", QT),
    ("test_langsam_0411.py", QT),
    ("test_parallel.py", {}),
    ("test_lieferlaengen.py", {}),
    ("test_teil_laenger_stange.py", {}),
    ("test_lieferlaengen_mischen.py", {}),
    ("test_profirst_plan.py", QT),
    ("test_auftraege.py", QT),
    ("test_klickweg_auftragskette.py", QT),
    ("test_laptop_test_2911.py", QT),
    ("test_nesting_befunde_2911.py", QT),
    ("test_funktionstest_2911.py", QT),
    ("test_sonderfunktionen_2911.py", QT),
    ("test_fracht_test_2911.py", QT),
    ("test_rahmenauftrag.py", QT),
    ("test_klickweg_rahmen.py", QT),
    ("test_nachkalk_rueckmeldung.py", QT),
    ("test_nachkalk_ui_2_0.py", QT),
    ("test_zeit_vorschlaege.py", QT),
    ("test_bestellpreis.py", QT),
    ("test_onlinepreise.py", QT),
    ("test_ki_plattform.py", QT),
    ("test_ki_register.py", QT),
    ("test_ki_step_art.py", {}),
    ("test_ki_auslesen.py", QT),
    ("test_ki_bedienung.py", QT),
    ("test_pruefangebote.py", QT),
    ("test_ein_rechenweg.py", QT),
    ("test_rechenbeleg_kanaele.py", QT),
    ("test_ablauf_szenarien.py", QT),
    ("test_rollen.py", QT),
    ("test_pruefdurchgang_1511.py", QT),
    ("test_vorrichtung_familie_1611.py", QT),
] + [(name, QT) for name in (
    "test_programm.py", "test_csv_export.py", "test_kanal_pdf_csv.py", "test_satz_ungleich.py", "test_trumpf_programm.py", "test_tubx_import.py", "test_blm_import.py", "test_lst_schneidweg.py", "test_produktion_lst.py", "test_lst_lernsystem.py", "test_produktionsdaten_intelligenz.py", "test_konturklassen.py", "test_zusatzarbeiten.py",
    "test_zusatz_verwaltung.py", "test_zusatz_global.py", "test_zukauf.py", "test_zukauf_verwaltung.py", "test_zukauf_angebot.py",
    "test_zukauf_preise.py", "test_aufschlag_angebot.py", "test_kunden_csv.py", "test_kunden_csv_robust.py", "test_kunden_import.py", "test_ek_import.py", "test_zukauf_schnell.py", "test_zukauf_ek.py", "test_zukauf_blech.py", "test_zukauf_frei.py", "test_zukauf_optional.py",
    "test_vollmaterial.py", "test_erp_preise.py", "test_drehfraes.py", "test_drehfraes_preis.py", "test_erkennung_vielfalt.py", "test_satz_kosten.py", "test_kantteile_vielfalt.py", "test_halfenschiene.py", "test_support_0312.py", "test_support_0412.py", "test_support_1112.py", "test_simplex_tempo_0512.py", "test_wanddicke.py", "test_kantteil_bilder.py", "test_iges_import.py", "test_art_auswahl.py", "test_importengine.py", "test_importengine_ablauf.py", "test_fertigbarkeit.py", "test_step_plausibel.py", "test_step_einheit.py", "test_cad_importkern_2411.py", "test_importengine_2611.py", "test_importanalyse_3d.py", "test_pruefregeln_247.py",
    "test_blech_position.py", "test_step_satz.py", "test_step_ablage.py", "test_importprofil.py", "test_artikel_step.py", "test_bohrbild.py",
    "test_bohrungsart.py",
    "test_gewinde_zeit.py",
    "test_gewinde_tabelle.py",
    "test_gewinde_erkennung.py",
    "test_gewinde_step.py",
    "test_gewinde_zeichnung.py",
    "test_gewinde_lernen.py",
    "test_rp_profile.py", "test_step_rp.py", "test_profilwechsel.py", "test_doppelklick.py", "test_mausrad.py",
    "test_step_bleche.py", "test_werkstoffe.py", "test_werkstoffe_rohrlaser.py", "test_meterpreis.py", "test_teuerung.py", "test_kalkulation_verbessern.py", "test_referenz_kalkulation.py", "test_zeitbild.py", "test_bearbeitung.py", "test_ruesten_los.py", "test_qualitaet.py", "test_schachtelvergleich.py", "test_optimierung_seite.py", "test_formeln_doku.py", "test_stammdaten_pruefung.py", "test_sd_herkunft.py", "test_herkunft.py", "test_rueckfrage_wirkung.py", "test_regelkatalog.py", "test_empfindlichkeit.py", "test_wettbewerb_median.py", "test_kostentreiber.py", "test_mail_fundstellen.py", "test_mail_haken.py", "test_kostenfarben.py", "test_zusatz_3d.py", "test_sicherheit_spalte.py", "test_aehnliche_teile.py", "test_spiegel.py", "test_fase_passung_flaechen.py", "test_kalibrierung.py", "test_paket_d.py", "test_maschine_position.py", "test_maschine_position_p2.py", "test_maschine_position_p3.py", "test_maschine_position_ui.py", "test_maschine_position_matrix.py", "test_paket_c.py", "test_erklaerung.py", "test_stundensatz.py", "test_gewinn_gestaffelt.py", "test_anfragenr_gewinn.py", "test_preis_simulator.py", "test_angebotsvergleich.py", "test_absage.py", "test_ppease_kontext.py", "test_auftragsbestaetigung.py", "test_etiketten.py", "test_paket_module.py", "test_auslastung.py", "test_einlastung.py", "test_rl_auslastung.py", "test_auslastung_mannlos.py", "test_auslastung_kern.py", "test_auslastung_design_p5.py", "test_auslastung_modul_p5b.py", "test_schichtplan_p5c.py", "test_terminplan.py", "test_frachtzeit.py", "test_schnellpreis.py", "test_reklamation.py", "test_material_fenster.py", "test_materialplattform.py", "test_material_seite.py", "test_erp_anlegen.py", "test_masstext.py", "test_materialdatenbank.py", "test_stangen_vorgabe.py", "test_abmessung_fenster.py", "test_stangen_ansicht.py", "test_stangen_ui.py", "test_angebot_ui.py",
    "test_maschinen.py", "test_schneiddaten_standard.py", "test_lager.py", "test_nachkalk_auswertung.py", "test_laufzeit_teil.py", "test_arbeitsgaenge.py", "test_zusatz_erkennung.py", "test_zusatz_fenster.py", "test_zusatz_editor.py", "test_zusatz_bausteine.py", "test_satz_flaeche.py", "test_satz_zusatz.py", "test_einzelteile_vorschlaege.py", "test_rohrlaser_zusatz.py", "test_abrechnungsregeln.py", "test_varianten.py", "test_fertigung.py",
    "test_offene_profile.py", "test_wand_einstiche.py", "test_ansicht.py", "test_unterzeilen.py", "test_satz_optik.py", "test_gruppen_uebersicht.py", "test_naht_laenge.py", "test_satz_menge.py", "test_umwandeln.py", "test_kopf_kompakt.py", "test_layout_platz.py", "test_layout_rundgang.py", "test_ui_fensterregister.py", "test_ui_obergrenzen.py", "test_ui_funktionspruefung.py", "test_dialog_direkt.py", "test_editoren_wiederholung.py", "test_ui_messbasis.py", "test_ui_designsystem.py", "test_bausteine_u2.py", "test_meldungen_u3.py", "test_angebot_u4.py", "test_vorgangslisten_u5.py", "test_stammdaten_formular_u7.py", "test_bausteine_p2.py", "test_ui_vorgangslisten.py", "test_paket3.py", "test_paket4.py", "test_spaltenbreite.py",
    "test_angebot_leistung.py", "test_tempo.py", "test_performance_p0_1512.py", "test_performance_p1_1612.py", "test_performance_p4_1712.py", "test_performance_p2_1712.py", "test_performance_1011.py", "test_tempo_step_1011.py", "test_step_bool_einmal.py", "test_step_null_schnitt.py", "test_step_doppelflaeche.py", "test_nahtkoerper_tempo.py", "test_step_benchmark.py", "test_schnellimport.py", "test_normteil_vorab.py", "test_normteil_ansicht.py", "test_normteil_lernen.py", "test_zeiten.py", "test_personal_besetzung.py", "test_mannlos_betrieb.py", "test_materialvorbereitung.py", "test_dialoge_u8.py", "test_bedienung_u9.py", "test_editoren_u6.py",
    "test_doppelrechnung_1811.py", "test_beschaedigte_werte_1811.py", "test_diagnose_1811.py", "test_kalk_merker_1811.py",
    "test_system_update_1911.py", "test_regression_ergebnisse.py", "test_kalk_alternative_wache.py", "test_cad_kern_3_2411.py", "test_angebots_cache.py", "test_generalueberholung_2411.py", "test_freigeben.py", "test_rechenkerne_2111.py", "test_nesting_2311.py", "test_nesting_arbeitsplatz.py", "test_einzelfenster_p08.py", "test_nesting_arbeitsplatz2.py", "test_nesting_abwicklung.py", "test_nesting_kern_2511.py", "test_endkontur.py", "test_schnittweg_genau.py", "test_schnitt_occt.py", "test_normersatz.py", "test_vorschau_normersatz.py", "test_vieleckrohr.py", "test_konstruktion_naht.py", "test_genauigkeit.py", "test_invarianz.py", "test_step_pruefteile_algorithmus.py", "test_innenkante_3d_enden.py", "test_kontur_erkennung.py", "test_kantenkatalog.py", "test_geometrie_katalog.py", "test_step_pruefprofil.py", "test_step_herkunft.py", "test_step_kurvenpruefung.py", "test_step_anzeige_linie.py", "test_genaue_linien.py", "test_zuschnitt_12m_2411.py", "test_rechenkern_2411.py", "test_berechnungssteuerung_1112.py", "test_berechnungslandkarte_1112.py", "test_step_enden_g2.py",
    "test_staffelpreise.py", "test_staffel_mindestmarge.py", "test_staffel_stufe_sperre.py", "test_staffel_wie_angebot.py", "test_staffel_einzelangebot_rechnung.py", "test_staffel_fracht_je_stufe.py", "test_alternativen.py", "test_alternativen_leser.py", "test_alternativen_technik.py", "test_alternativen_waswaerewenn.py", "test_alternativen_pdf.py", "test_alternativen_kaufmaennisch.py", "test_alternativen_fenster.py", "test_staffel_kontext.py", "test_staffel_herkunft.py", "test_staffel_nummer.py", "test_staffel_einzelangebot.py", "test_staffel_einzelangebot_pdf.py", "test_staffel_beauftragen.py", "test_staffel_vergleich.py", "test_staffel_oberflaeche.py", "test_staffel_p6_abnahme.py", "test_staffel_angebotsdaten.py", "test_staffel_pruefsumme.py", "test_staffel_gegenprobe.py", "test_staffel_2_0_ansicht.py", "test_staffel_2_0_fenster.py", "test_staffel_2_0_preisschicht.py", "test_staffel_2_0_last.py", "test_staffel_2_0_rechnen.py", "test_zusatz_staffel.py", "test_zusatz_staffel_ui.py", "test_gewinde_staffel.py", "test_kundenangebot_p3.py", "test_angebot_varianten.py", "test_preisleiter.py", "test_verkaufsanalyse.py", "test_gewinn_basis.py", "test_preisregeln.py", "test_quellcode_schutz.py", "test_update.py", "test_update_sperre.py", "test_update_haertung.py", "test_update_signatur.py", "test_update_offline.py", "test_rlupdate_offline.py", "test_update_center.py", "test_echtheit.py", "test_update_testplan.py", "test_update_download.py", "test_update_klein.py", "test_daten_finden.py", "test_release_pruefen.py", "test_fracht.py", "test_fracht_angebot.py", "test_fracht_auto.py", "test_step_enden_h3.py", "test_step_praegung_h4.py",
    "test_fracht_richtwerte.py", "test_fracht_km.py", "test_pack_rechner.py", "test_fracht_paket_staffel.py", "test_fracht_verpackung_2.py", "test_packkern.py", "test_packplan.py", "test_packplan_editor.py", "test_gitterbox_laenge.py", "test_frachtweg_p1.py", "test_packplan_matrix.py", "test_packmittel_tausch.py", "test_support_2611.py", "test_sicherung.py", "test_preisbasis.py", "test_rundung.py", "test_fracht_vertrauen.py", "test_packkern_tempo.py", "test_fracht_optimierung.py",
    "test_schnittweg_2d_step.py",
    "test_angebot_vorgaben.py", "test_musterteile.py", "test_abruf_angebot.py", "test_vorschlaege_0211.py", "test_vorschlaege_0211b.py", "test_kalkulationsbasis.py", "test_laserzeit_1611.py", "test_laserzeit_bausteine.py", "test_maschinen_editor.py", "test_kopfweg.py", "test_aluminium_laserzeit.py", "test_richtwerte_aktualisieren.py", "test_kalkulation_1111.py", "test_phase1_1211.py", "test_phase1_rest_1311.py", "test_phase2a_1311.py", "test_phase2b_1311.py", "test_phase2c_1311.py", "test_phase2d_1311.py", "test_phase2e_1311.py", "test_step_schrottbehaelter_1211.py", "test_vorschlaege_1111.py", "test_schnittstelle_auslastung.py", "test_angebot_einstellungen.py", "test_kundenmaterial.py", "test_schneidweg.py",
    "test_blech_editor.py", "test_blech_richtwerte.py", "test_blech_dxf.py", "test_blech_kfaktor.py", "test_blech_kantbarkeit.py", "test_blech_tafel.py",
    "test_dfm.py", "test_teile_editor.py", "test_editor_ursprung.py", "test_editor_ursprung_bg.py", "test_editor_ausbau.py", "test_editor_messen.py", "test_editor_abwicklung.py", "test_3d_ansicht.py", "test_drehpunkt.py", "test_3d_viewer_ausbau.py",
    "test_3d_viewer_messen.py", "test_step_pruefsumme.py", "test_3d_viewer_bearbeiten.py", "test_3d_editor_modern.py", "test_ui_update_1911.py", "test_konturwerkzeuge_1911.py", "test_navigation_360.py", "test_maus_3d.py", "test_messkern_m1.py", "test_masse_m2.py", "test_teilmessung_m3.py", "test_visualisierung_v2.py", "test_kanten_3d.py", "test_explosion.py", "test_abwicklung_exakt.py", "test_schnittweg_2d_1512.py", "test_folge_abwicklung_1512.py", "test_folge_2d_s5c_2412.py", "test_griffe_p1_1512.py", "test_punkte_p2_1612.py", "test_enden_p3_1612.py", "test_blech_griffe_p5_1612.py", "test_abnahme_p6_1612.py", "test_konturgriffe_s1_1612.py", "test_rohr_teilen.py", "test_blech_zeichnen.py",
    "test_offen_gegen_s2d_2412.py",
    "test_live_pruefung_s3_2412.py",
    "test_bezug_s4_2412.py",
    "test_mehrfach_s4b_2412.py",
    "test_konturvorlagen.py", "test_dxf_import.py", "test_dxf_ansichten.py", "test_dxf_rohr.py", "test_dxf_varianten.py", "test_dxf_robust.py", "test_schnittflaeche.py", "test_innenkante.py", "test_bohrung_scharfkantig.py", "test_varianten_matrix.py", "test_gegenrohr.py", "test_editor_griffe.py", "test_gehrung_beide_richtungen.py", "test_modell_schnitte.py", "test_schneidfolge.py", "test_biegerohr.py", "test_knickrahmen.py",
    "test_biegerohr_3d_s6_2412.py",
    "test_satz_direkt_s8_2412.py",
    "test_enden_s2_1612.py",
    "test_yk_knoten_s2_1612.py",
    "test_flachoval_gegen_s2_1612.py",
    "test_knickverbindung.py", "test_knickrahmen_koerper.py", "test_steckverbindung.py", "test_naht.py",
    "test_naht_mehrfach.py", "test_stangenwechsel_sn.py", "test_3d.py", "test_3d_greifmass.py", "test_3d_editor.py", "test_programmierung.py",
    "test_schweissen.py", "test_baugruppe.py", "test_bg_absturz_1611.py", "test_baugruppe_abnahme.py", "test_vorkalk.py", "test_bg_unterbaugruppe_naehte.py", "test_bg_mengen.py", "test_bg_werkstoff.py", "test_bg_serie.py", "test_bg_varianten.py", "test_bg_prozesskette.py", "test_bg_auto.py", "test_bg_zeitvorgabe.py", "test_bg_erreichbar.py", "test_bg_naht_rechnung.py", "test_bg_genauer.py", "test_bg_automatik.py", "test_bg_teil2.py", "test_bg_editor2.py", "test_baugruppe_baum.py", "test_baugruppe_ansicht.py", "test_satz3d.py", "test_satz_knick.py", "test_baugruppe_vorschlaege.py", "test_steck_montage.py", "test_montagefolge.py", "test_rahmen_assistent.py", "test_konstruktion_kern.py", "test_konstruktion_editor.py", "test_konstruktion_angebot.py", "test_bauteil_generator.py", "test_gravur.py", "test_tastatur.py", "test_enter_dialoge.py", "test_reihenfolge.py", "test_position_kopie.py", "test_materialanfrage.py", "test_materialanfragen_outlook.py", "test_materialanfrage_1811.py", "test_materialanfrage_3011.py", "test_angebot_mail.py", "test_versandstatus_0212.py", "test_plausibel.py",
    "test_protokoll.py", "test_protokoll_kontext.py", "test_db_verweise.py", "test_festschreiben.py", "test_hintergrund.py", "test_vorgang.py", "test_zeitraum_liste.py", "test_teilen.py",
    "test_teilen_fenster.py", "test_teilen_zusammenarbeit.py", "test_teilen_zusammenarbeit_fenster.py", "test_teilen_ordner.py", "test_nummern.py", "test_nummern_hoechste.py", "test_angebotsordner.py", "test_lizenz.py", "test_lizenz_werkzeug.py", "test_aktivierung.py", "test_lizenz2_fenster.py", "test_marke.py", "test_lizenz_sicherheit.py", "test_zugang_kern.py", "test_zugang_daten.py", "test_zugang_anmeldung.py", "test_zugang_rechte.py", "test_ek_sichtbar.py", "test_zugang_lizenz.py", "test_zugang_server.py", "test_zugang_uebersicht.py", "test_zugang_gesamt.py", "test_lizenz_module.py", "test_hauptadmin.py", "test_lesemodus.py", "test_passwort.py", "test_themes.py", "test_bausteine.py", "test_pflege_seiten.py", "test_dashboard_volumen.py", "test_editor_entwurf4.py", "test_auftraege_entwurf4.py", "test_kopfleiste.py", "test_angebot_kopf.py", "test_fensterverwaltung.py", "test_fenster_stabilitaet.py", "test_dialog_rahmen.py", "test_klar_phase4.py", "test_klar_phase5.py", "test_dunkelmodus.py", "test_hell_dunkel.py", "test_angebotszeile.py", "test_tooltip_windows.py",
    "test_arbeitsablaeufe.py", "test_auto_optimieren.py", "test_loeschschutz.py", "test_angebot_papierkorb.py", "test_kundenvorgaben.py", "test_step_neu.py", "test_neue_fassung.py", "test_auftrag.py", "test_palettenschein.py", "test_tabellen_eingabe.py", "test_klick_bearbeiten.py", "test_kundenverwaltung.py", "test_kundenverwaltung_ui.py", "test_austausch_plattform.py", "test_austausch_ui.py", "test_austausch_paket_c.py", "test_werkzeugleiste.py", "test_bedienmodus.py", "test_fenster_maximiert.py", "test_suche_gross_klein.py", "test_befehlspalette.py", "test_cockpit.py", "test_wasserfall.py", "test_spaltenbreite_merken.py", "test_angebotsspalten_arbeitsplatz.py", "test_symbole.py", "test_symbol_katalog.py", "test_wiederholteile.py", "test_zwischenspeicher.py", "test_angebot_check.py", "test_design_pruefung.py", "test_pdf_layout.py", "test_pdf_design.py", "test_kalkulation_pdf.py", "test_pdf_pruefung_1112.py", "test_angebotsakte.py", "test_ppease_ablage.py", "test_ppease_verschieben.py", "test_positionsmenue.py", "test_einstellungen_ebenen.py", "test_anfragen.py", "test_anfragen_akten.py", "test_outlook_anfragen.py", "test_outlook_ordner_kategorien.py", "test_outlook_kein_verlust.py", "test_anhang_vorschau.py", "test_vormessung_alle_plaetze.py", "test_anfragen_paket3.py", "test_anfragen_meldung_einmal.py", "test_windows_meldung_0412.py", "test_virus_fehlalarm.py", "test_anfragen_paket5.py", "test_anfragen_paket6.py", "test_anfragen_ohne_step.py", "test_formular.py", "test_mail.py", "test_pdf_art.py", "test_zeichnung_hinweise.py", "test_mehrere_mails.py", "test_weiterleitung.py", "test_kundenerkennung.py", "test_anfrage_art.py", "test_anhang_analyse.py", "test_anfrage_phase.py", "test_anfrage_lernen.py", "test_anfrage_stufe2.py", "test_anfrage_loeschen.py", "test_anfragen_redesign_p3.py", "test_anfragen_redesign_p4.py", "test_anfragen_redesign_p5.py", "test_anfragen_redesign_p6.py", "test_anfragen_redesign_p7.py", "test_anfrage_vertrieb_heute.py", "test_anfrage_import_master.py", "test_anfragen_sammeln.py", "test_anfragen_dedupe_trennung.py", "test_anfragen_oberflaeche_sammeln.py", "test_anfrage_kunde.py", "test_anfrage_kunde_ui.py", "test_formular_tabelle.py", "test_anfrage_spalte_material.py", "test_anfrage_p0.py", "test_anfrage_befund.py", "test_anfrage_p2.py", "test_anfrage_p3.py", "test_anfrage_p4.py", "test_anfrage_p5.py", "test_zeichnung_formular_auslesen.py", "test_pdf_zeichnung.py", "test_pdf_vektor.py", "test_nachfassen.py", "test_bedienung.py", "test_abmessung_neu.py", "test_u_profile_wand_rohrart.py", "test_u_flansch_2412.py", "test_eingabefelder.py", "test_angebotsablauf.py", "test_automationen.py", "test_angebot_automatik.py", "test_lernen.py", "test_intelligenz.py", "test_einsichten.py", "test_anleitung.py", "test_it_handbuch.py",
    "test_performance_update.py", "test_datenbank_indizes.py", "test_db_verbindung.py", "test_angebot_nummer_gleichzeitig.py", "test_datenspeicher.py", "test_pg_rollen.py", "test_anfragen_db_0212.py", "test_anfragen_wiederanlauf.py", "test_anfragen_wiederanlauf_f1.py", "test_anfragen_versand_f2.py", "test_anfragen_ende_zu_ende.py", "test_anfragen_pruefung_c003.py", "test_anfragen_uebergabe.py", "test_anfragen_aufgaben.py", "test_anfragen_last.py", "test_anfragen_status.py", "test_auftrag_mehrplatz.py", "test_server_betrieb.py", "test_server_mehrplatz.py", "test_server_ablage.py", "test_server_ohne_rechnen.py", "test_server_zusammenarbeit.py", "test_server_uebernahme.py", "test_server_last.py", "test_server_sicherung.py", "test_zertifikate.py", "test_server_assistent.py", "test_server_dienst.py", "test_server_netz_aussen.py", "test_netzschutz_dns.py", "test_server_verwaltung.py", "test_server_bericht.py", "test_server_puls.py", "test_server_wal.py", "test_server_ampel.py", "test_teilspiegel.py", "test_server_leistung.py", "test_server_wiederherstellen.py", "test_server_pg_version.py", "test_server_installation.py", "test_server_audit_2911.py",
    "test_server_update.py", "test_server_stabilitaet.py", "test_server_ssl_build.py", "test_server_aufgaben_konto.py", "test_server_uebertragen.py", "test_server_fernupdate.py", "test_server_befunde_2911.py", "test_performance_2911.py", "test_server_takt_3011.py", "test_notbetrieb.py", "test_notbetrieb_fehler.py", "test_update_eigene_griffe.py", "test_update_reste.py", "test_windows_robust.py", "test_zeilen_version.py", "test_sicherung_abbild.py", "test_verbindung_waechter.py", "test_eingaben_datei.py", "test_auslastung_datenspeicher.py", "test_pruef_wiederherstellung.py", "test_db_neutral.py", "test_pruefung_optik.py", "test_archiv.py", "test_teilen_monate.py", "test_abgleich_feldweise.py", "test_austausch.py", "test_ordner_pruefung.py", "test_kollegen_puls.py", "test_merker_namen.py", "test_ausgeschieden.py", "test_aenderungsverlauf.py", "test_sperre_meldung.py", "test_ordner_ausfall_umzug.py", "test_einstellungen_ordnung.py", "test_module_ausblenden.py", "test_admin_schutz.py", "test_admin_signatur.py", "test_ki_regeln.py", "test_keine_geheimnisse.py", "test_zeitgrenzen_regel.py",
)]
# langsam: nur mit --langsam (im Workflow nicht bei jedem Pull Request)
LANGSAM = [("test_gehrung.py", QT), ("test_belastung.py", QT), ("test_konturen_matrix_alle.py", QT),
           ("test_katalog_wache.py", QT)]
# laufen mit eigenen Argumenten als eigener Schritt im Workflow (Testbericht) bzw. von Hand
EIGEN = {"test_step_referenz.py", "test_abnahme.py"}


def fehlende():
    """Testdateien, die weder in TESTS, LANGSAM noch EIGEN stehen."""
    bekannt = {n for n, _ in TESTS + LANGSAM} | EIGEN
    return sorted(p.name for p in HIER.glob("test_*.py") if p.name not in bekannt)


LAUFZEITEN = HIER / "laufzeiten.json"
UNBEKANNT_S = 30        # Laufzeit eines Tests, der noch nicht in laufzeiten.json steht


def laufzeiten():
    try:
        return json.loads(LAUFZEITEN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def teil(liste, k, n, dauer=None):
    """Teil k (1 … n) der Tests: die längsten zuerst jeweils dem bisher kürzesten Teil zugeteilt (gleich lange Teile).
    Ergebnis in der Reihenfolge von liste."""
    dauer = laufzeiten() if dauer is None else dauer
    summe, zu = [0.0] * n, {}
    for name, _ in sorted(liste, key=lambda e: -dauer.get(e[0], UNBEKANNT_S)):
        i = min(range(n), key=lambda j: summe[j])
        summe[i] += dauer.get(name, UNBEKANNT_S)
        zu[name] = i
    return [(name, u) for name, u in liste if zu[name] == k - 1]


def ausfuehren(name, umgebung, coverage):
    env = dict(os.environ, **umgebung)
    env.setdefault("PYTHONFAULTHANDLER", "1")     # Absturz (Rückgabe -11): Stapel der Threads in der Ausgabe
    befehl = [sys.executable]
    if coverage:
        befehl += ["-m", "coverage", "run", "--parallel-mode", "--source", str(HIER.parent / "programm")]
        env["RL_COVERAGE"] = "1"        # Zeitgrenzen gelten unter coverage nicht (tests/zeitgrenzen.py, SYS-011)
    # eigener Temp-Ordner je Test, danach gelöscht: die Tests legen ihre Arbeitsordner mit tempfile an und räumen
    # sie oft nicht weg (UI-Funktionsprüfung 13.12.2026, Paket G: Tausende Ordner in /tmp je Lauf). Gelöscht wird nur
    # dieser frisch angelegte Ordner, nie etwas außerhalb.
    tmp = tempfile.mkdtemp(prefix=f"rl_{Path(name).stem}_")
    env.update(TMPDIR=tmp, TEMP=tmp, TMP=tmp)
    start = time.monotonic()
    try:
        p = subprocess.run(befehl + [str(HIER / name)], cwd=HIER.parent, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors="replace")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return name, p.returncode, time.monotonic() - start, p.stdout


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("-j", type=int, default=os.cpu_count() or 2)
    a.add_argument("--langsam", action="store_true")
    a.add_argument("--nur", nargs="+", default=None)
    a.add_argument("--markdown")
    a.add_argument("--coverage", action="store_true")
    a.add_argument("--teil", default=None)
    a.add_argument("--laufzeiten", default=None)
    args = a.parse_args(argv)

    liste = TESTS + (LANGSAM if args.langsam else [])
    if args.nur:
        liste = [(n, u) for n, u in liste if any(m in n for m in args.nur)]
    ohne = fehlende() if not args.nur else []
    if args.teil:
        k, n = (int(x) for x in args.teil.split("/"))
        liste = teil(liste, k, n)
        ohne = ohne if k == 1 else []        # fehlende Einträge meldet nur Teil 1
        print(f"Teil {k} von {n}: {len(liste)} Tests", flush=True)

    dauer_alt = laufzeiten()
    start = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, args.j)) as pool:
        # langsamste zuerst starten (sonst wartet am Ende alles auf einen spät gestarteten langen Test)
        reihe = sorted(liste, key=lambda e: -dauer_alt.get(e[0], UNBEKANNT_S))
        laeufe = [pool.submit(ausfuehren, n, u, args.coverage) for n, u in reihe]
        fertig = {}
        # Ausgabe, sobald ein Test fertig ist, mit Zähler (Lückenplan L01, Wochenlauf 21.12.2026): in fester
        # Reihenfolge stand der kurze erste Test der Liste erst am Ende an, und der Lauf mit coverage gab zwei Stunden
        # lang keine Zeile aus
        for i, lauf in enumerate(concurrent.futures.as_completed(laeufe), 1):
            name, code, dauer, ausgabe = lauf.result()
            fertig[name] = (name, code, dauer)
            print(f"{'OK    ' if code == 0 else 'FEHLER'}  {dauer:7.1f} s  {name}"
                  + (f"  (Rückgabe {code})" if code else "")
                  + f"  [{i}/{len(laeufe)}, {time.monotonic() - start:.0f} s]", flush=True)
            if code != 0:
                print("\n".join("        | " + z for z in ausgabe.rstrip().splitlines()[-60:]), flush=True)
        ergebnisse = [fertig[n] for n, _ in liste]     # Bericht in fester Reihenfolge
    # rote Tests einmal allein wiederholen (ohne Last der anderen): grün = instabil, nicht rot
    instabil = []
    umgebung = dict(liste)
    for i, (name, code, dauer) in enumerate(ergebnisse):
        if code == 0:
            continue
        _, code2, dauer2, ausgabe2 = ausfuehren(name, umgebung[name], args.coverage)
        print(f"{'OK    ' if code2 == 0 else 'FEHLER'}  {dauer2:7.1f} s  {name} (Wiederholung allein)"
              + (f"  (Rückgabe {code2})" if code2 else ""), flush=True)
        if code2 == 0:
            instabil.append(name)
            ergebnisse[i] = (name, 0, dauer)
        else:
            print("\n".join("        | " + z for z in ausgabe2.rstrip().splitlines()[-30:]), flush=True)
            if os.environ.get("GITHUB_ACTIONS"):    # als Annotation: im Pull Request ohne Protokoll lesbar
                ende = "%0A".join(z.replace("%", "%25").replace("\r", "")
                                  for z in ausgabe2.rstrip().splitlines()[-25:])
                print(f"::error title=Test rot: {name}::{ende}", flush=True)
    gesamt = time.monotonic() - start
    if args.laufzeiten:
        with open(args.laufzeiten, "w", encoding="utf-8") as f:
            json.dump({n: round(d) for n, _, d in ergebnisse}, f, indent=0, sort_keys=True)

    rot = [n for n, c, _ in ergebnisse if c != 0]
    print()
    print(f"{len(ergebnisse)} Tests in {gesamt:.0f} s (Summe der Laufzeiten {sum(d for _, _, d in ergebnisse):.0f} s, "
          f"{args.j} gleichzeitig)")
    if instabil:
        print("Instabil (erst rot, allein wiederholt grün): " + ", ".join(instabil))
    for n, _, d in sorted(ergebnisse, key=lambda e: -e[2])[:5]:
        print(f"  langsamste: {d:6.1f} s  {n}")
    if ohne:
        print("Testdateien ohne Eintrag in tests/alle.py (TESTS, LANGSAM oder EIGEN): " + ", ".join(ohne))
    print("Alles in Ordnung." if not rot and not ohne else f"{len(rot)} Test(s) rot: {', '.join(rot)}")

    if args.markdown:
        with open(args.markdown, "a", encoding="utf-8") as f:
            titel = f" (Teil {args.teil})" if args.teil else ""
            f.write(f"### Tests{titel}: {len(ergebnisse) - len(rot)} von {len(ergebnisse)} grün ({gesamt:.0f} s)\n\n"
                    "| Test | Ergebnis | Laufzeit |\n|---|---|---:|\n")
            for n, c, d in ergebnisse:
                f.write(f"| {n} | {'✅' if c == 0 else '❌'} | {d:.1f} s |\n")
            if instabil:
                f.write("\nInstabil (erst rot, allein wiederholt grün): " + ", ".join(instabil) + "\n")
            if ohne:
                f.write("\nOhne Eintrag in tests/alle.py: " + ", ".join(ohne) + "\n")
    return 1 if rot or ohne else 0


if __name__ == "__main__":
    sys.exit(main())
