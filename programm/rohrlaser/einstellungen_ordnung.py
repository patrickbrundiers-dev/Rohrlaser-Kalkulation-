"""Ordnung der Einstellungen (Plan „Einstellungen aufräumen“, Patrick 29.10.2026, Freigabe „Alle a“).

Bis 0.9.196 standen alle Einstellungen auf einer Seite „Vorgaben“. Jetzt hat jedes Thema eine eigene Seite neben den
passenden Stammdaten; jede Seite besteht aus Abschnitten (Karten). Interne Namen, Werte und Rechnung bleiben gleich,
Einstellung.gruppe bleibt als Suchwort erhalten. Ohne Qt, damit Tests und Anleitung die Ordnung lesen können.

Abschnitte mit experte=True sind eingeklappt (selten geänderte Toleranzen und Faktoren). Eine Einstellung darf auf
zwei Seiten stehen: die Schalter der Bereiche (funktionen.VORHANDEN) auf der Seite Funktionen und beim Thema."""
import re
from collections import namedtuple

from . import funktionen

Abschnitt = namedtuple("Abschnitt", "titel namen experte", defaults=(False,))
Seite = namedtuple("Seite", "schluessel titel hinweis abschnitte")

ALLE_PLAETZE = "Gilt für alle Arbeitsplätze (wird über den gemeinsamen Ordner abgeglichen)."


def _a(titel, namen, experte=False):
    return Abschnitt(titel, tuple(namen.split()), experte)


SEITEN = (
    Seite("e_funktionen", "Funktionen",
          "Ausgeschaltete Funktionen verschwinden aus Reitern, Menüs und Einstellungen. Gespeicherte Daten bleiben, "
          "Angebote, die sie schon nutzen, zeigen und rechnen sie weiter. " + ALLE_PLAETZE,
          (Abschnitt("Bereiche", funktionen.VORHANDEN),
           Abschnitt("Funktionen", tuple(f.name for f in funktionen.FUNKTIONEN if f.name not in funktionen.INTELLIGENZ)),
           Abschnitt("Intelligenz", funktionen.INTELLIGENZ))),
    Seite("e_firma", "Firma", ALLE_PLAETZE,
          (_a("Briefkopf und Logo", "briefkopf_1 briefkopf_2 briefkopf_3 briefkopf_4 logo"),
           _a("E-Mail", "eigene_domains"),
           _a("Zugang", "passwort"))),
    Seite("e_arbeitsplatz", "Mein Arbeitsplatz",
          "Gilt nur für diesen Arbeitsplatz; der Abgleich mit den Kollegen ändert diese Werte nicht.",
          (_a("Benutzer", "benutzer_name benutzer_kuerzel benutzer_email benutzer_telefon"),
           _a("Ansicht", "ansicht_thema ansicht_schrift ansicht_dichte ansicht_hilfe ansicht_3d eingabe_richtung "
                         "angebote_zeitraum"),
           _a("Ordner", "ablageordner step_ordner anfrage_ordner sicherung_ordner2 sicherungen_behalten"),
           _a("Gemeinsamer Ordner", "teilen_ordner teilen_takt teilen_meldung anfragen_anzeige nummern_vorrat"),
           _a("E-Mail-Signatur", "anfrage_outlook_signatur anfrage_signatur"),
           _a("Leistung STEP-Messung", "step_prozesse step_cache step_cache_mb"))),
    # Serverversion S4 (26.11.2026): eigene Seite, „Mein Arbeitsplatz“ wäre sonst zu lang
    Seite("e_arbeitsplatz_server", "Mein Arbeitsplatz am Server",
          "Gilt nur für diesen Arbeitsplatz im Serverbetrieb: unter welchem Pfad er die Ablage am Server sieht. "
          "Gerechnet (STEP-Messung, Kalkulation) wird immer an diesem Arbeitsplatz, nie am Server.",
          (_a("Zentraler Server", "server_ablage_hier notbetrieb_spiegel_std"),)),
    Seite("e_navigation", "3D-Ansicht und Navigation",
          "Gilt nur für diesen Arbeitsplatz: wie die 3D-Ansichten aussehen (Material, Licht, Hintergrund, Schatten), "
          "wie sie sich mit Maus und Tasten drehen, zoomen und verschieben (freie 360°-Drehung) und was das Messen "
          "fängt.",
          (_a("Aussehen", "ansicht3d_material ansicht3d_licht ansicht3d_hintergrund ansicht3d_schatten"),
           _a("Maus", "nav_maus"),
           _a("Drehen", "nav_drehart nav_dreh_tempo nav_umkehren_h nav_umkehren_v nav_drehzentrum nav_traegheit "
                        "nav_nachlauf"),
           _a("Zoomen und Verschieben", "nav_zoom_tempo nav_zoom_umkehren nav_schiebe_tempo"),
           _a("Fangen beim Messen", "fang_kreismitte fang_konturmitte fang_kantenmitte fang_ecke fang_punkt "
              "fang_flaeche"))),
    # Auftrag Kantenvisualisierung (20.11.2026): eigene Seite, „3D-Ansicht und Navigation“ wäre sonst zu lang
    Seite("e_kanten3d", "3D-Kanten und Durchsicht",
          "Gilt nur für diesen Arbeitsplatz und sofort in allen 3D-Ansichten: welche Kanten zu sehen sind (Körperkanten, "
          "verdeckte gestrichelt, Innenkanten blau), wie sie aussehen und wie durchsichtig geschaltete Teile sind. Nur "
          "Anzeige, Geometrie und Export bleiben gleich.",
          (_a("Kanten", "ansicht3d_kanten ansicht3d_verdeckt ansicht3d_innenkanten ansicht3d_kantenfarbe "
                        "ansicht3d_kantenstaerke ansicht3d_kantenwinkel"),
           _a("Durchsicht", "ansicht3d_deckkraft"))),
    Seite("e_ablage", "Ablage und Teilen", ALLE_PLAETZE,
          (_a("Gemeinsamer Ordner", "teilen_anfragen teilen_ablage teilen_sicherung austausch_aktiv"),
           _a("Anfragen", "anfragen_verwaltung anfragen_ohne_step anfragen_nachfassen_tage"),
           _a("ERP-Ablage (Dokumente je ERP-Angebotsnummer)", "erp_name ppease_ordner ppease_jahresordner ppease_ordnername "
                                                                    "ppease_praefix ppease_nummer_muster ppease_kategorien"),
           _a("CSV-Export", "csv_format csv_satz_zeile"),
           _a("Datensicherung", "sicherung_dokumente"),
           _a("Archiv", "archiv_jahre"),
           _a("Datenschutz", "datenschutz_jahre"))),
    Seite("e_zuschlaege", "Zuschläge und Preise",
          "Vorgaben für neue Angebote; im Angebot lassen sie sich je Angebot ändern. " + ALLE_PLAETZE,
          (_a("Zuschläge und Gewinn", "zuschlag_material zuschlag_fertigung zuschlag_fremdleistung aufschlag_blech "
                                      "aufschlag_zukauf zukauf_aufschlag gewinn gewinn_material"),
           _a("Rüsten und Programmieren", "ruesten_abmessung ruesten_abmessung_eur ruesten_angebot_eur "
                                          "ruesten_abmessung_wand pauschale_abmessung programmierung_zeit "
                                          "programmierung_kontur programmierung_ende programmierung_wiederholteil "
                                          "programmierung_gleich pruefzeit_anbau faktor_laserzeit"),
           _a("Je Angebot", "angebotsaufschlag mindestpreis handling_beistellung mwst zusatz_stundensatz"))),
    # Plan Gewinde mit Zeiten (16.12.2026): Zeit je Gewinde für Zeiten, Auslastung und Arbeitsvorbereitung
    Seite("e_gewinde", "Gewinde (Zeiten)",
          "Zeit je Gewinde = (Grundzeit + Gewindelänge × 2 ÷ (Steigung × Drehzahl)) × Werkstofffaktor; Drehzahl je "
          "Größe in den Stammdaten Gewinde. Die Zeit zählt nur für Zeiten, Auslastung und Arbeitsvorbereitung, im "
          "Preis bleibt der Preis je Gewinde. Bohren, Senken, Flowdrill, Einnietmuttern und Reiben: Zeit je Stück = "
          "Grundzeit + Wand ÷ Vorschub, ebenfalls nur für die Zeiten. " + ALLE_PLAETZE,
          (_a("Gewindezeit", "gewinde_zeiten gewinde_verfahren gewinde_grund_schneiden gewinde_grund_formen "
                             "gewinde_kragen gewinde_ruest_min"),
           _a("Werkstoff", "gewinde_faktor_edelstahl gewinde_faktor_alu"),
           _a("Bohren, Senken, Flowdrill (Zeit je Stück)",
              "zeit_bohren_grund zeit_bohren_vorschub zeit_senken_grund zeit_flowdrill_grund zeit_flowdrill_vorschub "
              "zeit_einniet_grund zeit_reiben_grund zeit_reiben_vorschub"))),
    Seite("e_gewinn_gestaffelt", "Gewinn gestaffelt",
          "Gewinn in bis zu 5 Stufen nach dem Auftragswert statt des festen Gewinns; Grenze 1 leer = aus. "
          + ALLE_PLAETZE,
          (_a("Grenzen und Sätze", "gewinn_bis_1 gewinn_satz_1 gewinn_bis_2 gewinn_satz_2 gewinn_bis_3 "
                                   "gewinn_satz_3 gewinn_bis_4 gewinn_satz_4 gewinn_satz_5"),
           _a("Staffeln", "mindestmarge_staffel"),
           _a("Zielmarge (Preisleiter)", "zielmarge"))),
    Seite("e_kosten", "Kosten und Stundensatz",
          "Weitere Kosten in der Rechnung und die Grundwerte, mit denen sich ein Maschinenstundensatz ermitteln "
          "lässt. " + ALLE_PLAETZE,
          (_a("Ausschuss, Schrott und Preiseinheit", "ausschuss ausschuss_regeln schrott_anteil preiseinheit_ab"),
           _a("Schneidgas", "gas_rechnen gaspreis_n2 gaspreis_o2 druckluft gaspreis_luft gas_faktor"),
           _a("CO₂-Bilanz", "co2_strom co2_kw"),
           _a("Runden, Neuteile, Finanzierung", "runden_stueck runden_gesamt neuteil_zuschlag finanz_zins"),
           _a("Werkszeugnis", "zeugnis_preis"),          # MAT-016 (Seite Zuschläge und Preise ist voll)
           _a("Preisuntergrenze", "untergrenze_variabel", experte=True),
           _a("Stundensatz ermitteln", "strompreis raumkosten zinssatz bediener_satz helfer_satz gemeinkosten arbeitstage "
                                       "auslastung_jahr", experte=True))),
    Seite("e_neue_angebote", "Neue Angebote", ALLE_PLAETZE,
          (_a("Grundwerte", "standard_maschine standard_stange staffeln_standard lieferzeit_art lieferzeit_wert "
                            "lieferzeit_zusatz zusatz_darstellung"),
           _a("Zahlung und Gültigkeit", "skonto skonto_tage zahlungsziel gueltigkeit gueltigkeit_kategorie bedingungen"),
           _a("Nummern", "letzte_angebotsnummer ab_nummer auftrag_letzte_nummer"),
           _a("Abruf-/Rahmenangebot", "abruf_laufzeit abruf_lagerzins"),
           _a("Eilzuschlag", "eil_tage eil_zuschlag_1 eil_zuschlag_2 termin_staffel"),     # Platz für CALC-020 (Zuschläge voll)
           _a("Vergleich Sägen statt Lasern (Angebots-Check)", "saege_satz saege_s_schnitt saege_ruesten_min"))),
    Seite("e_pdf_texte", "Texte im PDF", ALLE_PLAETZE,
          (_a("Angebot", "pdf_vorschau akte_automatisch agb_hinweis beistellung_hinweis muster_hinweis muster_frist mindermenge_zeile pdf_alternativen vorbehalt_ungeprueft angebotstext_bearbeitung preis_aufteilung"),
           _a("Abruf-/Rahmenangebot", "abruf_text abruf_text_klausel abruf_klausel abruf_text_lager abruf_text_muster"),
           _a("Teilbestellung", "teilbestell_schwelle teilbestell_text"),      # OFFER-003
           _a("Auftragsbestätigung", "ab_text"),
           _a("Angebot auf Englisch", "bedingungen_en ab_text_en englisch_woerter"))),      # OFFER-015
    Seite("e_automatik", "Automatik und Prüfung", ALLE_PLAETZE,
          (_a("Automatik", "auto_optimieren_bis loeschschutz"),
           _a("Automationen im Arbeitsablauf", "anfrage_frist anfrage_vormessen preiswaechter_schwelle "
                                               "nachkalk_schwelle anfrage_zuweisen angebot_automatik "
                                               "anfragen_sortierung stille_kunden"),
           _a("Prüfung und Nachfassen", "mindestmarge preisluecke_schwelle preisalter_tage nachfassen_tage rueckfrage_schwelle "
                                         "step_gewicht_abweichung zukauf_preissprung endkappen_hinweis"),
           _a("Angebotsvergleich", "vergleich_schwelle_anteil vergleich_schwelle_eur"),
           _a("Vier-Augen-Freigabe", "freigabe_ab freigabe_marge"),
           _a("Schnittstelle beim Beauftragen", "auftrag_skript", experte=True),
           _a("Gewinn nach Auslastung", "auslastung_hoch auslastung_niedrig", experte=True))),
    Seite("e_angebot_mail", "Angebot per E-Mail",
          "Platzhalter: {anrede} {angebot} {referenz} {kunde} {gueltig} {lieferzeit} {netto} {datum} {absender}. "
          + ALLE_PLAETZE,
          (_a("E-Mail an den Kunden", "angebot_mail_betreff angebot_mail_text"),)),
    Seite("e_materialanfrage", "Materialanfrage", ALLE_PLAETZE,
          (_a("E-Mail an den Lieferanten", "anfrage_betreff anfrage_text"),
           _a("Bestellung beim Lieferanten", "bestellung_betreff bestellung_text"),
           _a("Interner Einkauf", "einkauf_email einkauf_blech_email einkauf_name einkauf_anrede"),
           _a("Online-Preise der Lieferanten", "online_veraltet_tage online_sprung"))),
    Seite("e_lieferlaengen", "Lieferlängen-Regeln", ALLE_PLAETZE,
          (_a("Lieferlängen vergleichen", "laenge_vergleich laenge_automatisch laenge_mindest_eur laenge_mindest_anteil "
                                          "laenge_handling_eur laenge_handling_ab laenge_auto_huellkreis laenge_auto"),
           _a("Schnittplan vereinfachen", "muster_mehrverschnitt stangenplan_stabil"),
           _a("Zuschnitt beim Lieferanten", "zuschnitt_verlust zuschnitt_puffer zuschnitt_kosten"),
           _a("Mehrlänge des Händlers", "haendler_mehr_kurz haendler_mehr_lang haendler_mehr_grenze"),
           _a("Mindestabnahme des Lieferanten", "mindestabnahme_kosten"))),
    # Nesting-Kern (Patrick 25.11.2026): eigene Seite, die Lieferlängen-Regeln wären sonst über 25 Einstellungen
    Seite("e_verschachtelung", "Verschachtelung", ALLE_PLAETZE,
          (_a("Verschachtelung (Nesting-Arbeitsplatz)", "nesting_strategie nesting_eur_belegung kontur_verschachtelung "
                                                        "kontur_sicherheit nesting_wenden nesting_wenden_strafe "
                                                        "nesting_wenden_komplex"),
           _a("Automatisch, gleiche Teile und Sätze", "nesting_eur_artikelwechsel nesting_eur_zwischenlager "
                                                      "nesting_zeit_bewerten nesting_saetze nesting_varianten_max"))),
    Seite("e_erp_preise", "ERP-Preisimport",
          "Einkäufe aus der ERP-CSV (Stammdaten → Preise → „Preise aus ERP-CSV …“): das Angebot nimmt nach dem "
          "Optimieren je Abmessung den passenden Kauf der letzten Monate, die Übersicht zeigt den Durchschnitt ohne "
          "Ausreißer. " + ALLE_PLAETZE,
          (_a("Auswertung", "erp_monate erp_ausreisser erp_direkt_tage erp_direkt_stangen erp_werkstoff_vorwahl "
                           "ek_preis_markierung"),)),
    Seite("e_listen", "Auswahllisten", ALLE_PLAETZE,
          (_a("Listen", "profilformen kategorien"),)),
    Seite("e_blech", "Blech-Richtpreis", ALLE_PLAETZE,
          (_a("Kosten", "blech_stundensatz blech_ruesten blech_aufschlag blech_material blech_verschnitt"),
           _a("Tafel", "blech_tafeln blech_tafel_rand blech_tafel_steg"),
           _a("Kanten", "blech_kantung blech_ruesten_kanten blech_abwicklung"),
           _a("Kantbarkeit", "blech_kant_v blech_kant_schenkel blech_kant_loch blech_kant_radius "
                            "blech_gesenke blech_presse_t blech_presse_laenge", True),
           _a("DXF-Ausgabe", "blech_dxf_layer blech_dxf_biegelinien"))),
    Seite("e_drehfraes", "Dreh-/Frästeil-Richtpreis", ALLE_PLAETZE,
          (_a("Stundensätze und Rüsten", "df_stundensatz_drehen df_stundensatz_fraesen df_ruesten_drehen "
                                          "df_ruesten_fraesen df_ruesten_aufspannung df_programm_drehen "
                                          "df_programm_fraesen df_programm_element"),
           _a("Rohling", "df_aufmass_d df_aufmass_l df_aufmass_fraes df_stange_bis df_abstich df_verschnitt"),
           _a("Schnittwerte und Aufschlag", "df_schnittwerte df_aufschlag"))),
    Seite("e_drehfraes_grenzen", "Dreh-/Frästeil-Zeiten und Machbarkeit", ALLE_PLAETZE,
          (_a("Zeiten", "df_nutzung df_werkzeugwechsel df_handhabung df_entgraten df_einstich df_fase "
                        "df_aufspannen_fraesen df_mindestzeit df_bohr_max df_fraeser df_angetrieben", True),
           _a("Machbarkeit", "df_max_d df_max_l df_fraes_x df_fraes_y df_fraes_z df_bohr_gelb df_bohr_rot "
                             "df_schlank_gelb df_schlank_rot df_tasche_gelb df_tasche_rot df_wand_min df_radius_min",
              True))),
    Seite("e_schweissen", "Schweißbaugruppen", ALLE_PLAETZE,
          (_a("Vorkalkulation", "schweiss_vk_step schweiss_vk_satz schweiss_vk_satz_nacharbeit"),
           _a("a-Maß und Spalt", "schweiss_a_regel schweiss_a_min schweiss_spalt_max"),
           _a("Gravur", "gravur_artikel gravur_schrifthoehe gravur_abstand"))),
    Seite("e_knick_steck", "Knickrahmen und Steckverbindung", ALLE_PLAETZE,
          (_a("Knickrahmen", "knick_z knick_freistich knick_k"),
           _a("Steckverbindung", "steck_anzahl steck_nase_min steck_nase_rand steck_spiel steck_ueberstand "
                                 "steck_marke"),
           # von „STEP-Import“ hierher (Abwicklungskern 24.11.2026): dort ist die Höchstzahl je Seite erreicht
           _a("Biegerohr", "biegerohr_faktor"))),
    Seite("e_step", "STEP-Import", ALLE_PLAETZE,
          (_a("Erkennung", "flach_als flachstahl_bis step_naht_spalt step_normteile step_zukauf_begriffe step_benennung step_werkstoff werkstoff_gleichnamen"),
           _a("Bohrungen", "bohren_laser fliessloch_laser bohr_gewinde_gaenge bohr_flowdrill_min bohr_flowdrill_faktor"),
           _a("Dateien", "step_kopieren step_vorschau step_3d_vorschau step_vorschau_dienst"),
           _a("TRUMPF-Programme (LST/TUBX)", "trumpf_zeit programmzeit_einstiche lst_ordner"))),
    # Messung und Toleranzen (25.11.2026, Schnitt auf 0): eigene Seite, „STEP-Import“ hatte die Höchstzahl erreicht
    Seite("e_step_messung", "STEP-Import: Messung und Toleranzen", ALLE_PLAETZE,
          (_a("Schnitt auf 0", "step_null_aufmass"),
           _a("Toleranzen", "step_tol_profil step_tol_gleich step_tol_kernloch step_tol_d1 step_flach_laenge "
                            "step_gekantet_anteil step_zeitlimit step_abwicklungskern step_enden", True))),
    # Schnellimport (24.11.2026): eigene Seite („STEP-Import“ hat schon 25 Einträge), nur mit Funktion Schnellimport
    Seite("e_step_ablauf", "STEP-Import: Schnellimport", ALLE_PLAETZE,
          (_a("Importmodus", "step_importmodus step_importmodus_fragen"),)),
    Seite("e_dxf", "DXF-Import", ALLE_PLAETZE,
          (_a("Layer und Splitter", "dxf_weg_layer dxf_splitter dxf_farbe_gewinde dxf_farbe_senkung dxf_farbe_bohren"),
           # von „STEP-Import“ hierher (0.9.468): dort ist mit den TRUMPF-Einstellungen die Höchstzahl je Seite erreicht
           _a("Testfunktion", "pdf_zeichnung"))),
    Seite("e_lager", "Lager", ALLE_PLAETZE,
          (_a("Lager und Reststücke", "lager_aktiv reste_aktiv rest_min_laenge rest_min_nutz restwert_anteil"),
           _a("Füllteile (nur Vorschlag)", "fuellteile"))),
    Seite("e_fertigung", "Fertigung", ALLE_PLAETZE,
          (_a("Aufträge", "auftraege_aktiv auftrag_nach_beauftragt produktionsschritte rahmen_aktiv"),
           _a("Status und Rückmeldung", "fertigung_aktiv fertigung_status rueckmeldung_schritte"),
           _a("Etiketten und Reklamationen", "etikett_format reklamation_fehlerarten"),
           _a("Prüfplan und Erstmuster", "pruef_toleranz erstmuster_preis"),
           _a("Arbeitsplan", "liegezeit_tage"),
           _a("Laser: Anfahrweg und Abfall", "abfall_art abfall_ab steg_staffel steg_abstand "
                                             "mikrosteg_einstich ende_abfall_ab ende_sichern ueberfahren_max"),
           _a("Laser: Entladen", "entnahme_max entnahme_hand"))),
    Seite("e_auslastung", "Auslastung", ALLE_PLAETZE,
          (_a("Schichten und Kalender", "schicht_stunden schicht_samstag schicht_verfuegbar betriebsruhe "
                                        "auslastung_vorlauf versand_bundesland"),
           _a("Programm Rohrlaser Auslastung", "auslastung_austausch auslastung_ordner"),
           _a("Liefertermin nach Auslastung", "termin_material_tage termin_aus_auslastung"))),
    Seite("e_versand", "Versand und Paletten", ALLE_PLAETZE,
          (_a("Versand", "versand_aktiv palettenschein_werkstatt versand_schritte"),
           _a("Paletten", "palette_hoehe_gesamt palette_max_brutto palette_mischen palette_fuellgrad "
                          "palette_zwischenlage fracht_paket_max"),
           _a("Packkern 3.0", "palette_packkern palette_ueberstand palette_max_teillaenge palette_rand palette_abstand palette_sortenrein "
                              "palette_max_artikel palette_verschachteln palette_drehen palette_modus"),
           _a("Liefertermine zur Wahl (im Angebot)", "express_tage flexibel_tage flexibel_abschlag"))),
)
SEITE = {s.schluessel: s for s in SEITEN}

# Einstellungen mit „0 = aus“ bzw. „leer = aus“, die einen eigenen Schalter vor dem Wert bekommen (Plan Funktionen
# Schritt 3): aus = 0 bzw. leer, der letzte Wert bleibt gemerkt (WERT_GEMERKT, nur dieser Arbeitsplatz) und kommt beim
# Einschalten zurück; ohne gemerkten Wert gilt der Wert hier.
WERT_SCHALTER = {"nachfassen_tage": 10, "auto_optimieren_bis": 100, "mindestmarge": 0.10, "zielmarge": 0.15, "staffeln_standard": "1; 2; 5",
                 "teilen_takt": 1.0,
                 # Vorschläge vom 02.11.2026 (Vorgabe aus)
                 "finanz_zins": 0.06, "runden_stueck": 0.05, "runden_gesamt": 5.0, "neuteil_zuschlag": 0.05,
                 "freigabe_ab": 25000.0, "freigabe_marge": 0.10,
                 # Plan Kalkulation 11.11.2026 A1 (Vorgabe an)
                 "preisluecke_schwelle": 10.0,
                 # Roadmap Kalkulation Phase 1, MAT-009 (Vorgabe an)
                 "preisalter_tage": 30}
WERT_GEMERKT = "einstellungen_gemerkt"

# Stehen auf keiner Seite: Frachtkosten im eigenen Reiter, csv_ordner merkt sich das Programm selbst
EIGENER_REITER = "Frachtkosten"
INTERN = {"csv_ordner", "auftrag_schritte"}

# Vorsilben, die der Abschnitt schon sagt („Lieferlängen: Mindestersparnis …“ → „Mindestersparnis …“)
_VORSILBE = re.compile(
    r"^(Lieferlängen|Materialpreis|STEP-Import|Schweißbaugruppen|Knickrahmen|Steckverbindung|Materialanfrage|"
    r"Angebots-PDF|Paletten|Palettenschein|Auslastung|Reststücke|Etiketten|Reklamationen|Rückmeldung per Scan|"
    r"Messung|Kantbarkeit|Kanten|Tafel|Abwicklung|DXF-Import|DXF|Gravur|Biegerohr|Nachfassen|Experte|"
    r"Angebotsliste|Auftragsbestätigung|Lieferzeit neuer Angebote|Löschschutz|Automatisch optimieren|"
    r"Angebots-Check|Angebotsvergleich|Standard-Staffeln|Normteile|Stundensatz-Ermittlung|TRUMPF-Programm): ")
EIGENE_TITEL = {
    "pdf_zeichnung": "Neue Position „Aus PDF-Zeichnung“ (Test)",
    "versand_aktiv": "Versand und Palettenschein (Reiter Versand)",
    "fertigung_aktiv": "Fertigung (Reiter Fertigung, Status beauftragter Angebote)",
    "lager_aktiv": "Lager (Reiter Lager, Materialbestand)",
    "reste_aktiv": "Reststücke lagern und wieder einplanen",
    "auftraege_aktiv": "Aufträge (Seiten Aufträge, Produktion, Auswertungen)",
    "rahmen_aktiv": "Rahmenaufträge (Seite Rahmenaufträge)",
    "austausch_aktiv": "Austausch (Seite Austausch)",
    "anfragen_verwaltung": "Anfrageverwaltung (Seite Anfragen)",
    "auto_optimieren_bis": "Automatisch optimieren: Entwürfe bis Positionen (0 = aus)",
    "ab_nummer": "Nummer der Auftragsbestätigung",
    "ab_text": "Text über den Positionen",
    "lieferzeit_art": "Lieferzeit: Angabe als",
    "lieferzeit_wert": "Lieferzeit: Wert (Arbeitstage, Wochen, KW/Jahr oder Datum)",
    "lieferzeit_zusatz": "Lieferzeit: Freitext",
    "etikett_format": "Etiketten: Format",
    "angebote_zeitraum": "Angebotsliste: Zeitraum (Angebote mit Datum oder Änderung in den letzten Tagen)",
    "loeschschutz": "Löschschutz: optimierte Angebote nicht löschbar (immer = auch automatisch optimierte)",
    "mindestmarge": "Angebots-Check: Mindestmarge (Gewinn am Warenwert ohne Fracht und Skonto, 0 = aus)",
    "zielmarge": "Angebots-Check: Zielmarge (Marge vom Warenwert, die ein Angebot erreichen soll, 0 = aus)",
    "nachfassen_tage": "Nachfassen: Wiedervorlage nach Tagen ohne Entscheidung (0 = aus)",
    "staffeln_standard": "Standard-Staffeln: Faktoren auf die Bestellmenge, z. B. 1; 2; 5 (leer = aus)",
    "reklamation_fehlerarten": "Reklamationen: Fehlerarten (eine Zeile je Fehlerart)",
    "rueckmeldung_schritte": "Rückmeldung per Scan: Arbeitsschritte (eine Zeile je Schritt, der letzte = fertig)",
    "step_normteile": "Normteile: Begriffe im Bauteilnamen (mit ; getrennt)",
}


def kurztitel(e):
    """Titel einer Einstellung auf ihrer Seite: ohne Vorsilbe, die der Abschnitt schon sagt (voller Titel = Tooltip
    und Suchwort)."""
    if e.name in EIGENE_TITEL:
        return EIGENE_TITEL[e.name]
    t = _VORSILBE.sub("", e.titel)
    return t if t.startswith("a-") else t[:1].upper() + t[1:]


def lokal():
    """Einstellungen, die nur für diesen Arbeitsplatz gelten (teilen.LOKAL)."""
    from .teilen import LOKAL
    return LOKAL


# ------------------------------------------------------------------ Ebenen (Patrick 26.11.2026 „radikal vereinfachen“)
# Jede Seite der Einstellungen (auch Stammdaten-Tabellen) und jeder Abschnitt gehört zu einer Ebene. Die Navigation
# zeigt nur die Seiten bis zur gewählten Ebene (je Benutzer/Arbeitsplatz gemerkt, bedienmodus.einstellungen_ebene);
# die Suche findet immer alles. Verborgen heißt nur: nicht angezeigt. Werte, Rechnung, Import und Abgleich bleiben
# unverändert, jede verborgene Einstellung gilt weiter mit ihrem gespeicherten bzw. dem Standardwert.
GRUND, ERWEITERT, EXPERTE = "grund", "erweitert", "experte"
EBENEN = (GRUND, ERWEITERT, EXPERTE)
EBENE_TITEL = {GRUND: "Grundeinstellungen", ERWEITERT: "Erweiterte Einstellungen", EXPERTE: "Expertenbereich"}
EBENE_TEXT = {GRUND: "Die wichtigsten Einstellungen für den täglichen Betrieb",
              ERWEITERT: "Dazu selten benötigte, aber sinnvolle Optionen",
              EXPERTE: "Dazu technische Parameter, Sonderfunktionen und detaillierte Berechnungseinstellungen"}
SEITEN_EBENE = {
    # Grundeinstellungen: täglicher Betrieb
    "e_favoriten": GRUND, "e_bedienmodus": GRUND, "e_firma": GRUND, "e_arbeitsplatz": GRUND, "e_arbeitsplatz_server": ERWEITERT, "e_ablage": GRUND,
    "e_zuschlaege": GRUND, "e_neue_angebote": GRUND, "e_pdf_texte": GRUND, "e_angebot_mail": GRUND,
    "e_materialanfrage": GRUND, "zeitvorgaben": GRUND, "zusatzarbeiten": GRUND, "profile": GRUND, "werkstoffe": GRUND,
    "oberflaechen": GRUND, "preise": GRUND, "maschinen": GRUND, "kundenvorgaben": GRUND,
    # Erweitert: selten, aber sinnvoll
    "e_funktionen": ERWEITERT, "e_admin": ERWEITERT, "e_plaetze": ERWEITERT, "e_navigation": ERWEITERT,
    "e_gewinn_gestaffelt": ERWEITERT, "e_kosten": ERWEITERT, "vorgaben": ERWEITERT, "e_automatik": ERWEITERT,
    "e_mail_vorlagen": ERWEITERT, "material_lieferanten": ERWEITERT, "materialstamm": ERWEITERT, "materialvorbereitung": ERWEITERT,
    "e_erp_preise": ERWEITERT, "lieferlaengen": ERWEITERT, "e_lieferlaengen": ERWEITERT, "e_listen": ERWEITERT,
    "e_blech": ERWEITERT, "blech_werkstoffe": ERWEITERT, "blechlaser": ERWEITERT, "e_drehfraes": ERWEITERT,
    "drehfraes_werkstoffe": ERWEITERT, "e_schweissen": ERWEITERT, "schweissverfahren": ERWEITERT,
    "e_step": ERWEITERT, "e_step_ablauf": ERWEITERT, "e_dxf": ERWEITERT, "e_lager": ERWEITERT,
    "e_fertigung": ERWEITERT, "e_auslastung": ERWEITERT, "e_versand": ERWEITERT, "fracht_zonen": ERWEITERT,
    "fracht_tarife": ERWEITERT, "fracht_dienstleister": ERWEITERT,
    # Expertenbereich: technische Parameter und detaillierte Rechnung
    "e_kanten3d": EXPERTE, "arbeitsgang_regeln": EXPERTE, "material_index": EXPERTE, "e_verschachtelung": EXPERTE,
    "schneiddaten": EXPERTE, "gewinde": EXPERTE, "pruefregeln": EXPERTE, "blech_kfaktoren": EXPERTE,
    "e_drehfraes_grenzen": EXPERTE, "schweiss_kennwerte": EXPERTE, "schweiss_faktoren": EXPERTE,
    "schweiss_regeln": EXPERTE, "e_knick_steck": EXPERTE, "e_step_messung": EXPERTE, "importprofile": EXPERTE,
    "fracht_lht": EXPERTE, "fracht_zuschlaege": EXPERTE, "fracht_historie": EXPERTE,
}
# Abschnitte, die über der Ebene ihrer Seite stehen (Abschnitte mit experte=True gehören immer zum Expertenbereich)
ABSCHNITT_EBENE = {
    ("e_arbeitsplatz", "Gemeinsamer Ordner"): ERWEITERT, ("e_arbeitsplatz", "E-Mail-Signatur"): ERWEITERT,
    ("e_arbeitsplatz", "Leistung STEP-Messung"): EXPERTE,
    ("e_ablage", "CSV-Export"): ERWEITERT, ("e_ablage", "Datensicherung"): ERWEITERT, ("e_ablage", "Archiv"): ERWEITERT,
    ("e_ablage", "Datenschutz"): ERWEITERT, ("e_ablage", "Gemeinsamer Ordner"): ERWEITERT,
    ("e_ablage", "ERP-Ablage (Dokumente je ERP-Angebotsnummer)"): GRUND,
    ("e_zuschlaege", "Rüsten und Programmieren"): ERWEITERT,
    ("e_neue_angebote", "Nummern"): ERWEITERT, ("e_neue_angebote", "Abruf-/Rahmenangebot"): ERWEITERT,
    ("e_neue_angebote", "Eilzuschlag"): ERWEITERT,
    ("e_neue_angebote", "Vergleich Sägen statt Lasern (Angebots-Check)"): EXPERTE,
    ("e_pdf_texte", "Abruf-/Rahmenangebot"): ERWEITERT, ("e_pdf_texte", "Teilbestellung"): ERWEITERT,
    ("e_pdf_texte", "Angebot auf Englisch"): ERWEITERT,
    ("e_materialanfrage", "Online-Preise der Lieferanten"): ERWEITERT,
    ("e_kosten", "Schneidgas"): EXPERTE, ("e_kosten", "CO₂-Bilanz"): EXPERTE,
    ("e_automatik", "Angebotsvergleich"): EXPERTE,
    ("e_step", "Bohrungen"): EXPERTE, ("e_step", "TRUMPF-Programme (LST/TUBX)"): EXPERTE,
    ("e_fertigung", "Laser: Anfahrweg und Abfall"): EXPERTE, ("e_fertigung", "Laser: Entladen"): EXPERTE,
    ("e_versand", "Packkern 3.0"): EXPERTE,
    ("e_lieferlaengen", "Mehrlänge des Händlers"): EXPERTE, ("e_lieferlaengen", "Schnittplan vereinfachen"): EXPERTE,
}


def seite_ebene(schluessel):
    """Ebene einer Seite (unbekannte Seiten: Erweitert)."""
    return SEITEN_EBENE.get(schluessel, ERWEITERT)


def abschnitt_ebene(schluessel, titel, experte=False):
    """Ebene eines Abschnitts: Expertenabschnitt immer Experte, sonst Eintrag in ABSCHNITT_EBENE, sonst die Seite."""
    if experte:
        return EXPERTE
    e = ABSCHNITT_EBENE.get((schluessel, titel))
    return e if e is not None else seite_ebene(schluessel)


def zeigen(ebene, gewaehlt):
    """Gehört etwas der Ebene ebene zur gewählten Anzeige?"""
    rang = {e: i for i, e in enumerate(EBENEN)}
    return rang.get(ebene, 1) <= rang.get(gewaehlt, len(EBENEN) - 1)


def ebene_von(name):
    """Niedrigste Ebene, auf der eine Einstellung zu sehen ist (für „Einstellung zeigen“), oder None."""
    rang = {e: i for i, e in enumerate(EBENEN)}
    ebenen = [abschnitt_ebene(s.schluessel, a.titel, a.experte) for s in SEITEN for a in s.abschnitte if name in a.namen]
    return min(ebenen, key=rang.get) if ebenen else None


def zaehlen(ebene):
    """Anzahl Einstellungen, die bis zur Ebene zu sehen sind (Einstellungsseiten ohne Stammdaten-Tabellen)."""
    namen = {n for s in SEITEN for a in s.abschnitte if zeigen(abschnitt_ebene(s.schluessel, a.titel, a.experte), ebene)
             and zeigen(seite_ebene(s.schluessel), ebene) for n in a.namen}
    return len(namen)


def seiten_von(name):
    """Schlüssel der Seiten, auf denen eine Einstellung steht."""
    return [s.schluessel for s in SEITEN for a in s.abschnitte if name in a.namen]
