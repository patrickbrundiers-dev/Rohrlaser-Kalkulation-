"""Zugangssystem Paket D: Einzelrechte an jeder ändernden Funktion der Datenbank (Fachlogik, nicht nur Oberfläche).

Jede Methode der Datenbank, die Daten ändert, trägt den Zusatz @schreibt (datenbank.py). Dieser ruft pruefen() auf:
Ist ein Benutzer über das Zugangssystem angemeldet (zugang_pruefstelle.AKTUELL mit Sitzung), braucht der Aufruf das
Einzelrecht aus METHODEN; fehlt es, gibt es KeinRecht (eine Art Lesemodus, die Oberfläche zeigt den Grund). Das gilt
für jeden Weg zur Funktion: Knopf, Menü, Tastenkürzel, Hintergrundauftrag, Import.

- METHODEN: Name der Methode -> Recht, None (Systemvorgang, z. B. Rechenergebnis zwischenspeichern) oder eine Funktion
  (db, args, kwargs) -> Recht(e), z. B. je Stammdatentabelle. tests/test_zugang_rechte.py prüft, dass jede
  @schreibt-Methode hier steht: eine neue ändernde Funktion ohne Eintrag lässt den Test scheitern.
- TABELLEN: Stammdatentabelle -> Recht (neu, aendern, loeschen, zurück).
- Freigeschalteter Admin (Admin-Schutz) und Entwickler dürfen alles, wie bisher.
- Ohne Anmeldung über das Zugangssystem (keine Benutzer mit Passwort, Serverbetrieb mit eigenem Login) gilt wie bisher
  nur die alte Rechtetabelle (rollen.py).
- systemvorgang(): Abgleich und Admin-Vorgaben schreiben im Namen des Systems, nicht des Benutzers.
"""
import contextlib
import threading

from . import zugang_protokoll as P
from . import zugang_pruefstelle as PS

_LOKAL = threading.local()

TABELLEN = {
    **dict.fromkeys(("kunden", "kundenvorgaben", "kunden_ansprechpartner", "kunden_adressen", "kunden_historie",
                     "baugruppen_vorlagen", "kontur_vorlagen", "positionsvorlagen"), "angebot.bearbeiten"),
    **dict.fromkeys(("profile", "werkstoffe", "oberflaechen", "preise", "lieferlaengen", "materialstamm", "materialvorbereitung",
                     "material_index", "materialgruppen", "blech_werkstoffe", "drehfraes_werkstoffe"),
                    "stamm.material"),
    **dict.fromkeys(("material_lieferanten", "online_lieferanten", "online_zuordnung"), "stamm.lieferanten"),
    **dict.fromkeys(("maschinen", "schneiddaten", "gewinde", "blechlaser", "blech_kfaktoren"), "stamm.maschinen"),
    **dict.fromkeys(("zusatzarbeiten", "stundensaetze", "arbeitsschritte", "pruefregeln", "schweissverfahren",
                     "schweiss_kennwerte", "schweiss_faktoren", "schweiss_regeln", "importprofile",
                     "arbeitsgang_regeln", "angebotsregeln", "qualitaetsstufen", "verpackung"), "stamm.faktoren"),
    **dict.fromkeys(("fracht_laender", "fracht_zonen", "fracht_plz", "fracht_dienstleister", "fracht_tarife",
                     "fracht_preise", "fracht_lht", "fracht_zuschlaege", "fracht_dieselpreise", "fracht_dieselstaffel",
                     "fracht_waehrungen", "fracht_tauschregeln"), "stamm.faktoren"),
    **dict.fromkeys(("zukauf_artikel", "zukauf_kategorien", "zukauf_lieferanten", "zukauf_bezug", "zukauf_historie"),
                    "zukauf.verwenden"),
    # Normteilkatalog (A-2026-007 P2a): technische Stammdaten wie Werkstoffe und Profile
    **dict.fromkeys(("normteil_familie", "normteil_variante", "normteil_alias", "normteil_referenz",
                     "normteil_verlauf"), "stamm.material"),
    "mail_vorlagen": "system.einstellungen",
    # Gelerntes, Verläufe und Austausch schreibt das Programm selbst beim Arbeiten (kein eigenes Recht)
    **dict.fromkeys(("kennwerte_historie", "gelernt", "bg_zeiten", "online_preise", "lst_zuordnung",
                     "lst_entscheidungen", "austausch_dateien", "austausch_ereignisse"), None),
}
UNBEKANNT = "system.einstellungen"          # Tabelle ohne Eintrag: nur wer Systemeinstellungen ändern darf


def _tabelle(db, args, kwargs):
    t = kwargs.get("tabelle", args[0] if args else "")
    return TABELLEN.get(getattr(t, "name", t), UNBEKANNT)


def _tabellen_stand(db, args, kwargs):
    stand = kwargs.get("stand", args[0] if args else {}) or {}
    return tuple({TABELLEN.get(t, UNBEKANNT) for t in stand})


# Einstellungen, die Rechte tragen: immer nur mit dem passenden Verwaltungsrecht (auch ohne Admin-Schutz)
RECHTE_EINSTELLUNGEN = {"benutzer_rollen": "benutzer.verwalten", "rollen_rechte": "rollen.verwalten",
                        "anmeldung_pflicht": "benutzer.verwalten", "admin_liste": "benutzer.verwalten",
                        "admin_seiten": "rollen.verwalten", "austausch_rechte": "rollen.verwalten",
                        "arbeitsplaetze_gesperrt": "arbeitsplaetze.verwalten"}


def _einstellung(db, args, kwargs):
    """Rechte-Einstellungen nur mit Verwaltungsrecht; bei eingerichtetem Admin-Schutz die geschützten Einstellungen
    nur mit Systemeinstellungen; alles andere (Ansicht, Merker) frei."""
    name = kwargs.get("name", args[0] if args else "")
    if name in RECHTE_EINSTELLUNGEN:
        return RECHTE_EINSTELLUNGEN[name]
    from . import admin_schutz
    if admin_schutz.aktiv(db) and name in admin_schutz.einstellungen_geschuetzt(db):
        return "system.einstellungen"
    return None


A, E, L = "angebot.bearbeiten", "angebot.erstellen", "angebot.loeschen"
METHODEN = {
    # Stammdaten allgemein
    "neu": _tabelle, "aendern": _tabelle, "loeschen": _tabelle, "zeilen_zurueck": _tabelle,
    "tabellen_zurueck": _tabellen_stand, "rp_laden": "stamm.material", "profile_anlegen": "import.step",
    "schneiddaten_zuruecksetzen": "stamm.maschinen", "schneiddaten_standard_setzen": "stamm.maschinen",
    "zusatz_aus_angebot": "stamm.faktoren", "zusatz_speichern": "stamm.faktoren",
    "stammdaten_ersetzen": ("daten.import", "system.einstellungen"), "kunden_importieren": "daten.import",
    "einstellung_setzen": _einstellung,
    # Zukauf
    "zukauf_speichern": "zukauf.verwenden", "zukauf_ek_eintragen": "zukauf.verwenden",
    "zukauf_status": "zukauf.verwenden", "zukauf_importieren": ("zukauf.verwenden", "daten.import"),
    "zukauf_angebot_aktualisieren": A,
    # Fracht: Stammdaten laden/einlesen; Fracht im Angebot
    "fracht_beispiele_laden": "stamm.faktoren", "fracht_richtwerte_laden": "stamm.faktoren",
    "fracht_vorlagen_laden": "stamm.faktoren", "packmittel_vorlagen_laden": "stamm.faktoren",
    "fracht_preise_einlesen": "stamm.faktoren", "fracht_zonen_zuruecksetzen": "stamm.faktoren",
    "plz_importieren": "stamm.faktoren", "fracht_tarif_neue_version": "stamm.faktoren",
    "fracht_kalkulation_speichern": "fracht.verwenden",
    "fracht_auto_aktualisieren": None, "fracht_auto_nachfuehren": None,      # Nachrechnen nach einer Änderung
    # Angebot
    "angebot_neu": E, "angebot_kopieren": E, "angebot_fassung": E, "staffel_einzelangebot_anlegen": E, "angebot_loeschen": L,
    "angebot_in_papierkorb": L, "angebot_wiederherstellen": E, "papierkorb_endgueltig": L,
    "papierkorb_aufraeumen": None,
    "angebot_aendern": A, "kalkulation_zuruecksetzen": A, "kunde_uebernehmen": A, "kundenvorgaben_anwenden": A,
    "zeitbasis_speichern": A, "preisbasis_speichern": A, "laengenwahl_speichern": A,
    "stangen_vorgabe_speichern": A, "nesting_speichern": ("nesting.verwenden", A), "naht_stangen_speichern": A,
    "radien_speichern": A, "rohrarten_speichern": A, "versand_merken": A, "zusatz_setzen": A, "zusatz_aendern": A, "versand_setzen": A,
    "nachgefasst_merken": A, "absage_merken": A, "wiedervorlage_setzen": A, "vorgang_setzen": A, "staffel_beauftragt_merken": A,
    "auftrag_setzen": A, "satz_daten_speichern": A, "staffelpreise_speichern": A, "nachkalkulation_speichern": A,
    "staffel_stufe_neu": A, "staffel_kennung_vergeben": A, "staffel_stufe_aendern": A, "staffel_stufe_kopf_setzen": A, "staffel_stufe_speichern": A, "staffel_stufe_zuruecksetzen": A, "staffel_stufe_vorlage_setzen": A, "staffel_stufen_loeschen": A, "staffel_neu": A,
    "staffel_aendern": A, "staffeln_loeschen": A, "position_neu": A, "position_aendern": A,
    "positionen_ordnen": A, "positionen_loeschen": A, "position_felder": A, "alternative_anlegen": A,
    "alternative_tauschen": A, "zeichnungen_entfernen": A, "angebot_stand_setzen": A,
    "palettenschein_speichern": "versand.bearbeiten",
    # Systemvorgänge: Rechenergebnis, Kennzahlen, Netze und Protokoll zwischenspeichern
    "ergebnis_speichern": None, "kennzahlen_merken": None, "netz_speichern": None, "protokoll_anhaengen": None,
}


class KeinRecht(PermissionError):
    """Fehlendes Einzelrecht (Text für den Benutzer). datenbank.KeinRecht leitet von Lesemodus ab."""


@contextlib.contextmanager
def systemvorgang():
    """Abgleich, Admin-Vorgaben, Migration: Änderungen im Namen des Systems (ohne Benutzerrecht)."""
    alt = getattr(_LOKAL, "system", 0)
    _LOKAL.system = alt + 1
    try:
        yield
    finally:
        _LOKAL.system = alt


def rechte_fuer(db, methode, args=(), kwargs=None):
    """Benötigte Rechte (Tupel, leer = frei) einer Datenbank-Methode mit diesen Argumenten. KeyError: unbekannt."""
    r = METHODEN[methode]
    if callable(r):
        r = r(db, args, kwargs or {})
    if r is None:
        return ()
    return (r,) if isinstance(r, str) else tuple(x for x in r if x)


def _admin_frei(db):
    from . import admin_schutz
    s = admin_schutz.SITZUNG
    return bool(s is not None and s.freigeschaltet and admin_schutz.ist_admin(db))


EK_SEHEN = "preise.ek_sehen"
EK_GRUND = ("Einkaufspreise sind für dich ausgeblendet (Recht „Einkaufspreise anzeigen“ fehlt). Das Rechnen nutzt "
            "sie trotzdem; ein Administrator kann das Recht unter Benutzer und Rollen vergeben.")


def ek_sichtbar(db=None):
    """Recht „Einkaufspreise anzeigen“ (M2.1 E, Patrick 27.12.2026: im Programm ausblenden). Nur Anzeige: Rechnen,
    Kalkulation und Angebots-PDF nutzen die Einkaufspreise unverändert. Wie bei den ändernden Rechten (pruefen) gilt es
    nur mit Anmeldung über das Zugangssystem; Entwickler und freigeschaltete Admins sehen alles. Grenze: Mit einer
    eigenen Verbindung zum Server (psql, Excel) bleiben die Preise lesbar, weil jeder Platz selbst rechnet."""
    ps = PS.AKTUELL
    if ps is None:
        return True
    s = ps.sitzung
    if s is None or s.beendet or s.entwickler:
        return True
    from . import admin_schutz
    a = admin_schutz.SITZUNG
    if a is not None and a.freigeschaltet and (db is None or admin_schutz.ist_admin(db)):
        return True
    return ps.darf(EK_SEHEN)


def pruefen(db, methode, args=(), kwargs=None, fehler=KeinRecht):
    """Vor jeder ändernden Datenbank-Methode (datenbank.schreibt)."""
    ps = PS.AKTUELL
    if ps is None or getattr(_LOKAL, "system", 0):
        return
    s = ps.sitzung
    if s is None or s.beendet:
        return              # niemand über das Zugangssystem angemeldet: alte Rechtetabelle (rollen) gilt
    try:
        noetig = rechte_fuer(db, methode, args, kwargs)
    except KeyError:
        noetig = (UNBEKANNT,)
    if not noetig or s.entwickler or _admin_frei(db):
        if s.gesperrt and noetig:
            raise fehler("Die Sitzung ist gesperrt. Bitte Passwort eingeben.")
        return
    for r in noetig:
        g = ps.grund(r)
        if g:
            ps.protokoll.schreiben(P.ZUGRIFF_VERWEIGERT, s.kuerzel, methode, "abgelehnt", recht=r, grund=g)
            raise fehler(g)
