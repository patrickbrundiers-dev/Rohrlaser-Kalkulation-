"""Funktionen ein- und ausschalten (Plan „Funktionen ein/aus“, Patrick 29.10.2026, Freigabe „Alle a“).

Jede Funktion ist eine ja/nein-Einstellung (Gruppe „Funktionen“, Vorgabe ja, gilt für alle Arbeitsplätze). Ausschalten
blendet nur aus: Reiter, Menüpunkte, Knöpfe und die zugehörigen Seiten der Einstellungen. Gespeicherte Daten bleiben,
Angebote, die die Funktion schon nutzen, zeigen und rechnen sie weiter; nur die Neuanlage fehlt.

Ohne Qt, damit Rechnung, Tests und Stammdaten das Verzeichnis lesen können."""
from collections import namedtuple

# name = Einstellung, seiten = Seiten der Einstellungen (einstellungen_nav.GRUPPEN), die mit ausgeblendet werden,
# datei = Einträge im Menü Datei, reiter = Hauptreiter (Attribut des Hauptfensters)
# vorgabe = Wert für neue Dateien (fast alle „ja“; neue Zusatzfunktionen wie die CO₂-Bilanz „nein“)
Funktion = namedtuple("Funktion", "name titel text seiten datei reiter vorgabe", defaults=((), (), None, "ja"))

ZUKAUF_STAMM = "funktion_zukauf_stamm"
SCHNELLIMPORT = "funktion_schnellimport"

FUNKTIONEN = (
    Funktion("funktion_alternativen", "Alternativpositionen",
             "Alternativen zu einer Position (10A, 10B …) mit eigener Kalkulation, Vergleich und Übernahme; "
             "Rechtsklick → Alternativen"),
    Funktion("funktion_blech", "Bleche und Kantteile",
             "Neue Position „Blech / Kantteil“, Blech-Richtpreis, Blech-Werkstoffe, Blechlaser und K-Faktoren",
             seiten=("e_blech", "blech_werkstoffe", "blechlaser", "blech_kfaktoren")),
    Funktion("funktion_zukauf", "Zukaufteile",
             "Reiter Zukaufartikel, Knopf „Zukaufteile …“, neue Position „Zukaufteil“ und der Richtpreis für Dreh- und "
             "Frästeile mit seinen Einstellungen", reiter="zukauf",
             seiten=("e_drehfraes", "e_drehfraes_grenzen", "drehfraes_werkstoffe")),
    # Master-Auftrag Patrick 23.11.2026: zentrale Zukaufartikel-Datenbank nur auf Wunsch (Vorgabe aus). Aus = Zukaufartikel
    # gehören nur zum Angebot (eigener Preisstand je Position); kein Lesen oder Schreiben im Artikelstamm beim Öffnen,
    # Rechnen, Prüfen, STEP-Import, Blech-Editor und EK eintragen. Vorhandene Angebote und Stammartikel bleiben unverändert.
    Funktion(ZUKAUF_STAMM, "Zentrale Zukaufartikelverwaltung",
             "Ein: Zukaufartikel zusätzlich zentral speichern und im Angebot aus dem Artikelstamm wählen. Aus: "
             "Zukaufartikel nur im jeweiligen Angebot (Kategorien, Lieferanten und Materialgruppen bleiben)",
             vorgabe="nein"),
    Funktion("funktion_fracht", "Frachtkosten",
             "Reiter Frachtkosten und Knopf „Fracht berechnen …“ (der Frachtbetrag von Hand bleibt)",
             reiter="fracht"),
    Funktion("funktion_schweissen", "Schweißbaugruppen",
             "Neue Position „Schweißbaugruppe“, „Schweißnaht …“ und die Seiten zum Schweißen",
             seiten=("e_schweissen", "schweissverfahren", "schweiss_kennwerte", "schweiss_faktoren", "schweiss_regeln")),
    Funktion("funktion_knick_steck", "Knickrahmen und Steckverbindung",
             "Knöpfe „Knickrahmen“ in den Editoren und die Seite mit ihren Vorgaben", seiten=("e_knick_steck",)),
    Funktion("funktion_materialanfrage", "Materialanfrage per E-Mail",
             "„Materialanfrage (E-Mail)“ unter Ausgaben, die Seiten mit Betreff, Text und E-Mail-Vorlagen und der "
             "Reiter Materialanfragen", seiten=("e_materialanfrage", "e_mail_vorlagen"), reiter="materialanfragen"),
    Funktion("funktion_angebot_mail", "Angebot per E-Mail",
             "„Angebot per E-Mail …“ unter Ausgaben und die Seite mit Betreff und Text", seiten=("e_angebot_mail",)),
    Funktion("funktion_nachfassen", "Nachfassen und Wiedervorlage",
             "„Nachfassen vermerken …“, „Wiedervorlage …“ und die Wiedervorlage auf der Startseite"),
    # Patrick 19.11.2026: „Wiedervorlage in den Einstellungen ausschaltbar machen“. Aus = keine Hinweise, keine
    # Erinnerungen, keine Anzeige; „Nachfassen vermerken …“ bleibt. Gesetzte Daten bleiben gespeichert.
    Funktion("funktion_wiedervorlage", "Wiedervorlage",
             "Liste und Kachel „Wiedervorlage fällig“ auf der Startseite, Filter „Wiedervorlage fällig“ in der "
             "Angebotsliste, „Wiedervorlage …“ im Menü, die automatische Wiedervorlage beim Fertigstellen und nach "
             "einer Rückfrage und die Erinnerung an fällige Notizen der Kollegen"),
    Funktion("funktion_nachkalkulation", "Nachkalkulation",
             "Reiter Nachkalkulation im Angebot und „Kennwerte aus Nachkalkulation …“"),
    Funktion("funktion_auslastung", "Maschinenauslastung",
             "Analyse → Maschinenauslastung und die Seite mit Schichten und Betriebsruhe",
             seiten=("e_auslastung",), datei=("Maschinenauslastung …",)),
    Funktion("funktion_reklamation", "Reklamationen",
             "„Reklamation erfassen …“ und Analyse → Reklamationen", datei=("Reklamationen …",)),
    Funktion("funktion_etiketten", "Etiketten mit QR-Code", "„Etiketten mit QR-Code (PDF) …“ unter Ausgaben"),
    Funktion("funktion_ab", "Auftragsbestätigung", "„Auftragsbestätigung (PDF)“ unter Ausgaben"),
    Funktion("funktion_schnellpreis", "Schnellpreis", "Analyse → Schnellpreis (Richtpreis für Telefonanfragen)",
             datei=("Schnellpreis …",)),
    Funktion("funktion_simulator", "Preis-Simulator und Varianten",
             "Analyse → Preis-Simulator und „Varianten vergleichen …“", datei=("Preis-Simulator …",)),
    Funktion("funktion_vergleich", "Angebotsvergleich",
             "Analyse → Angebote vergleichen … und „Vergleichen …“ in der Angebotsliste (zwei Angebote, auch aus CSV)",
             datei=("Angebote vergleichen …",)),
    Funktion("funktion_onlinepreise", "Online-Preise der Lieferanten",
             "Analyse → Online-Preise (Preisvergleich, Preislisten, OCI-Punchout, Shop-Suche), „Online-Preise …“ in den "
             "Stammdaten Preise und im Material-Fenster, automatischer Abruf nach Einstellung je Lieferant",
             datei=("Online-Preise …",)),
    Funktion("funktion_teuerung", "Teuerungszuschlag",
             "Spalten Teuerungszuschlag bei den Werkstoffen (eingetragene Zuschläge bleiben sichtbar und gelten)"),
    Funktion("funktion_muster", "Musterteile",
             "Häkchen „Muster“ in den Editoren und „Muster an/aus“ (vorhandene Muster bleiben)"),
    Funktion("funktion_abruf", "Abruf-/Rahmenangebote",
             "Haken „Abruf-/Rahmenangebot“ im Angebotskopf (vorhandene Abruf-Angebote bleiben)"),
    # Plan Materialpreise aus ERP-CSV (Patrick 30.10.2026, 11a): optional, Vorgabe aus
    Funktion("funktion_erp_preise", "Materialpreise aus ERP-CSV",
             "Knopf „Preise aus ERP-CSV …“ bei den Preisen, ERP-Preis je Abmessung nach dem Optimieren und die "
             "Seite ERP-Preisimport (gespeicherte Käufe und gewählte Preise in Angeboten bleiben)",
             seiten=("e_erp_preise",), vorgabe="nein"),
    # Patrick 19.11.2026: „Muss der Maschinenvergleich immer laufen? … über die Option ausschaltbar machen“. Aus =
    # kein Vergleich von selbst (Angebots-Check, Automatik nach dem Import, Reiter Optimierung); der Knopf
    # „Maschinen vergleichen …“ rechnet weiter, wenn man ihn drückt. Patrick 11.12.2026: standardmäßig aus (Vorgabe
    # nein; wer ihn eingeschaltet gespeichert hat, behält ihn)
    Funktion("funktion_maschinenvergleich", "Maschinenvergleich automatisch",
             "Das Angebot wird von selbst auf jeder Maschine gerechnet: Hinweis im Angebots-Check, wenn eine andere "
             "Maschine günstiger ist, Wechsel auf die günstigste Maschine nach dem STEP-Import und der Vorschlag im "
             "Reiter Optimierung. Aus spart bei großen Angeboten viel Rechenzeit; der Knopf „Maschinen vergleichen …“ "
             "bleibt", vorgabe="nein"),
    # Patrick 24.11.2026 „den Schnellimport in den Einstellungen optional machen, wenn es nicht so viel Zeit bringt“:
    # Vorgabe aus. Aus = jeder STEP-Import vollständig ohne Frage nach dem Importmodus, Seite „STEP-Import:
    # Schnellimport“ und Rechtsklick „3D aus STEP nachladen …“ ausgeblendet; Positionen aus dem Schnellimport bleiben.
    Funktion(SCHNELLIMPORT, "Schnellimport STEP (ohne 3D)",
             "Beim STEP-Import die Wahl „Schneidweg & Zusatzarbeiten (Schnellkalkulation)“: gleiche Werte und gleiche "
             "Kalkulation, kompakte Übersicht statt Prüfdialog, ohne 3D-Körper (weniger Arbeitsspeicher, nur wenig "
             "schneller). Dazu die Seite „STEP-Import: Schnellimport“ und „3D aus STEP nachladen …“",
             seiten=("e_step_ablauf",), vorgabe="nein"),
    # Vorschlag K3 (Patrick 02.11.2026 „K3b“): nur intern, Vorgabe aus
    Funktion("funktion_co2", "CO₂-Bilanz (intern)",
             "CO₂ je Teil im Preisaufbau und im Kalkulations-PDF, Spalte CO₂ bei den Werkstoffen", vorgabe="nein"),
    # Intelligenz einzeln schaltbar (Patrick 09./10.11.2026, Plan F5 „Alle Empfehlungen“: vier Schalter, Vorgabe an).
    # Aus = keine Hinweise und kein Dazulernen; Gelerntes bleibt gespeichert und gilt wieder nach dem Einschalten.
    Funktion("funktion_lernen", "Lernen und selbst anwenden",
             "Das Programm lernt aus ✓/✗ bei Zusatzarbeit-Vorschlägen je Kunde und wendet Gelerntes beim Import "
             "selbst an (auch Werte aus Wiederholteilen); Hinweis auf Kennwert-Vorschläge auf der Startseite"),
    Funktion("funktion_regelvorschlaege", "Vorschläge aus Handeinträgen",
             "Erkennungswörter und Arbeitsgang-Regeln aus immer wieder von Hand eingetragenen Zusatzarbeiten, "
             "Kundenvorgaben aus gleichen Kopfwerten, Programmierzeit-Vorgabe (Lernzentrale, Startseite)"),
    Funktion("funktion_preis_hinweise", "Preis- und Termin-Hinweise",
             "Trefferquote und Wettbewerbsabstand unter den Preisen, Preis je kg gegen Teile ähnlicher Länge und "
             "Lieferzeit gegen die echte Durchlaufzeit im Angebots-Check (die grobe €/kg-Prüfung bleibt); "
             "Reklamationen bei Wiederholteilen, Nachkalkulation ähnlicher Aufträge, Verlustmuster"),
    Funktion("funktion_chance", "Auftragschance",
             "Geschätzte Auftragschance in der Wiedervorlage (die lohnendsten Angebote zuerst) und als Ampel-Spalte "
             "in der Angebotsliste"),
)
MASCHINENVERGLEICH = "funktion_maschinenvergleich"
NACHFASSEN, WIEDERVORLAGE = "funktion_nachfassen", "funktion_wiedervorlage"
LERNEN, REGELVORSCHLAEGE, PREIS_HINWEISE, CHANCE = ("funktion_lernen", "funktion_regelvorschlaege",
                                                    "funktion_preis_hinweise", "funktion_chance")
INTELLIGENZ = (LERNEN, REGELVORSCHLAEGE, PREIS_HINWEISE, CHANCE)     # eigener Abschnitt auf der Seite Funktionen
# Menü-Einträge, die sichtbar bleiben, solange EINE der Funktionen an ist
DATEI_ODER = {"Lernzentrale …": (LERNEN, REGELVORSCHLAEGE), "Produktionsdaten-Intelligenz …": (LERNEN,)}
FUNKTION = {f.name: f for f in FUNKTIONEN}

# Bereiche mit eigenem Schalter (A-2026-004 Ergänzung A, Patrick 03.12.2026: ausgeschaltete Module sind nirgends zu
# sehen, eine zentrale Quelle). Gleiche Einstellungsnamen und Vorgaben wie bisher, keine Datenänderung.
# reiter = Seiten des Hauptfensters (Attribute), einstellungen = Einstellungen, die nur zu diesem Bereich gehören und mit
# ihm aus Einstellungsseiten und Befehlssuche verschwinden (der Schalter selbst bleibt auf der Seite Funktionen),
# voraus = Bereiche, ohne die dieser nichts zeigt (Reststücke gibt es nur mit Lager, wie rechnen.reste_an).
Bereich = namedtuple("Bereich", "name titel text vorgabe reiter einstellungen voraus", defaults=((), (), ()))
AUFTRAEGE, VERSAND, FERTIGUNG, LAGER, RESTE = ("auftraege_aktiv", "versand_aktiv", "fertigung_aktiv", "lager_aktiv",
                                              "reste_aktiv")
RAHMEN, AUSTAUSCH, ANFRAGEN = "rahmen_aktiv", "austausch_aktiv", "anfragen_verwaltung"
BEREICHE = (
    Bereich(AUFTRAEGE, "Aufträge und Produktion",
            "Seiten Aufträge, Produktion und Auswertungen, „Auftrag übergeben …“, Aufträge beim Kunden und die "
            "Kennzahlen der Aufträge auf der Startseite", "ja", ("auftraege", "produktion", "auswertung"),
            ("auftrag_nach_beauftragt", "produktionsschritte", "auftrag_letzte_nummer")),
    Bereich(RAHMEN, "Rahmenaufträge und Abrufe", "Seite Rahmenaufträge und „Rahmenauftrag aus Angebot …“", "ja",
            ("rahmen",)),
    Bereich(VERSAND, "Versand und Palettenschein", "Seite Versand und der Palettenschein", "ja", ("versand",),
            ("palettenschein_werkstatt", "versand_schritte")),
    Bereich(FERTIGUNG, "Fertigung", "Seite Fertigung (Status beauftragter Angebote, Rückmeldung per Scan)", "ja",
            ("fertigung",), ("fertigung_status", "rueckmeldung_schritte")),
    Bereich(LAGER, "Lager", "Seite Lager, „Lager“ in Menüs und Werkzeugleiste, Füllteile und die Reststücke", "nein",
            ("lager",), ("fuellteile", RESTE)),
    Bereich(RESTE, "Reststücke", "Reststücke lagern und wieder einplanen (nur mit Lager)", "nein", (),
            ("rest_min_laenge", "rest_min_nutz", "restwert_anteil"), (LAGER,)),
    Bereich(ANFRAGEN, "Anfrageverwaltung",
            "Seite Anfragen, Anfragen auf der Startseite (Karte und Kennzahlen), die Anzeige über der Taskleiste und "
            "die Einstellungen der Anfragen", "ja", ("anfragen_seite",),
            ("anfragen_sortierung", "anfrage_zuweisen", "anfragen_ohne_step", "anfragen_nachfassen_tage",
             "anfrage_vormessen", "anfragen_anzeige")),
    Bereich(AUSTAUSCH, "Austausch", "Seite Austausch und „Dateien im Austausch“", "ja", ("austausch",)),
)
BEREICH = {b.name: b for b in BEREICHE}

# Schon vorhandene Schalter, die die Seite Funktionen zusätzlich zeigt (Frage 5a: auch am alten Platz)
VORHANDEN = tuple(b.name for b in BEREICHE) + ("pdf_zeichnung",)
SCHALTER = {**FUNKTION, **BEREICH}      # alles, was die Seite Funktionen mit Erklärung zeigt
# Seiten des Hauptfensters, die ein Schalter mitnimmt (Reiter, Seitenleiste, Aktionen, direkte Aufrufe)
REITER = {**{f.reiter: f.name for f in FUNKTIONEN if f.reiter},
          **{r: b.name for b in BEREICHE for r in b.reiter}}
# Einstellungen auf allgemeinen Seiten, die nur zu einer Funktion gehören (die Seiten in Funktion.seiten fallen ganz weg)
FUNKTION_EINSTELLUNGEN = {
    "funktion_zukauf": ("aufschlag_zukauf", "zukauf_aufschlag", "zukauf_preissprung", "step_zukauf_begriffe"),
    "funktion_vergleich": ("vergleich_schwelle_anteil", "vergleich_schwelle_eur"),
    "funktion_onlinepreise": ("online_veraltet_tage", "online_sprung"),
    "funktion_materialanfrage": ("anfrage_outlook_signatur", "anfrage_signatur"),
    "funktion_co2": ("co2_strom", "co2_kw"),
    "funktion_muster": ("muster_hinweis", "muster_frist"),
    "funktion_abruf": ("abruf_lagerzins", "abruf_laufzeit", "abruf_klausel", "abruf_text", "abruf_text_klausel",
                       "abruf_text_lager", "abruf_text_muster"),
    "funktion_ab": ("ab_text", "ab_text_en", "ab_nummer"),
    "funktion_nachkalkulation": ("nachkalk_schwelle",),
    "funktion_etiketten": ("etikett_format",),
    "funktion_reklamation": ("reklamation_fehlerarten",),
}
# Einstellung -> Schalter, zu dem sie gehört (Einstellungsseiten, Befehlssuche)
EINSTELLUNG_ZU = {**{n: f for f, namen in FUNKTION_EINSTELLUNGEN.items() for n in namen},
                  **{n: b.name for b in BEREICHE for n in b.einstellungen}}

_db = None


def db_setzen(db):
    """Datenbank, aus der an() ohne db liest (das Hauptfenster beim Start)."""
    global _db
    _db = db


def an(name, db=None):
    """Funktion eingeschaltet? Ohne Datenbank (Tests, Dialoge allein) immer ja."""
    from . import module
    if not module.erlaubt(name):     # Lizenz-Modul nicht lizenziert (Lizenz 2.0, L2-4): aus wie „nein“
        return False
    d = db if db is not None else _db
    if d is None:
        return True
    try:
        if name == WIEDERVORLAGE and d.einstellung(NACHFASSEN) == "nein":
            return False        # „Nachfassen und Wiedervorlage“ aus nimmt die Wiedervorlage mit (wie bisher)
        b = BEREICH.get(name)
        if b is not None:       # Bereich: leer = Vorgabe (Lager und Reststücke wie bisher nur mit „ja“)
            return (d.einstellung(name) or b.vorgabe) != "nein" and all(an(v, d) for v in b.voraus)
        return d.einstellung(name) != "nein"
    except Exception:           # geschlossene Datenbank (Programmende): nichts ausblenden
        return True


def reiter_an(attr, db=None):
    """Seite des Hauptfensters (Attributname, z. B. „lager“) laut Schaltern sichtbar? Rechte prüft rollen zusätzlich."""
    name = REITER.get(attr)
    return name is None or an(name, db)


def einstellung_an(name, db=None):
    """Einstellung in Einstellungsseiten und Befehlssuche zeigen? Aus, wenn ihr Bereich ausgeschaltet ist."""
    zu = EINSTELLUNG_ZU.get(name)
    return zu is None or an(zu, db)


def zukauf_stamm(db=None):
    """Zentrale Zukaufartikelverwaltung an? (Zukaufteile an und Schalter an; ohne Datenbank: ja wie an())."""
    return an("funktion_zukauf", db) and an(ZUKAUF_STAMM, db)


def seite_an(schluessel, db=None):
    """Seite der Einstellungen sichtbar? Aus, wenn eine ausgeschaltete Funktion sie mitnimmt oder ausgeschaltete
    Bereiche alle ihre Einstellungen (Schalter der Bereiche stehen dann nur noch auf der Seite Funktionen)."""
    if not all(an(f.name, db) for f in FUNKTIONEN if schluessel in f.seiten):
        return False
    if schluessel == "e_funktionen":
        return True
    from . import einstellungen_ordnung
    s = einstellungen_ordnung.SEITE.get(schluessel)
    if s is None:
        return True
    namen = [n for a in s.abschnitte for n in a.namen]
    return not namen or any(einstellung_zeigen(n, schluessel, db) for n in namen)


def einstellung_zeigen(name, seite, db=None):
    """Einstellung auf dieser Seite der Einstellungen zeigen? Schalter eines ausgeschalteten Bereichs nur noch auf der
    Seite Funktionen (dort schaltet man ihn wieder ein); ein abhängiger Schalter (Reststücke) nur mit seinem Bereich."""
    if seite == "e_funktionen":
        return einstellung_an(name, db)
    return einstellung_an(name, db) and (name not in BEREICH or an(name, db))


def datei_an(text, db=None):
    """Eintrag im Menü Datei sichtbar?"""
    if text in DATEI_ODER:
        return any(an(n, db) for n in DATEI_ODER[text])
    return all(an(f.name, db) for f in FUNKTIONEN if text in f.datei)
