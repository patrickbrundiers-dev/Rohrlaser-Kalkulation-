"""Mehrere Arbeitsplätze: Angebote und Stammdaten über einen gemeinsamen Ordner teilen (Patrick 22.10.2026, 1a 2a 3a 4a 5b).

Jeder Arbeitsplatz behält seine eigene Datendatei. Im gemeinsamen Ordner (Netzlaufwerk, NAS oder ein OneDrive-/
SharePoint-Ordner) schreibt jeder Mitarbeiter nur seine eigene Datei Rohrlaser_<Kürzel>.sqlite. Weil jede Datei nur
einen Schreiber hat, gibt es keine Schreibkonflikte und keine halb geschriebene Datenbank, auch nicht über OneDrive:
die Datei entsteht erst lokal (Ordner Daten/Teilen) und wird dann in einem Schritt ausgetauscht.

Inhalt einer Datei: alle eigenen Angebote (Kopf, Positionen, Staffeln, STEP-Protokoll, 3D-Netze), die Stammdaten
(Tabellen von stammdaten, fracht_daten und zukauf) und die gemeinsamen Einstellungen (alle außer LOKAL).

Abgleich (Knopf, beim Start lesen, beim Beenden schreiben):
1. erfassen: Was hat sich seit dem letzten Abgleich hier geändert? Jede Stammdatenzeile hat eine feste Kennung
   (Spalte uid, beim Einfügen von einem Trigger vergeben); teilen_basis merkt je Zeile Prüfsumme und Zeitpunkt der
   letzten Änderung. Neue, geänderte und gelöschte Zeilen bekommen den Zeitpunkt jetzt.
2. lesen: die Dateien der anderen. Je Zeile gewinnt die neueste Änderung (Zeitpunkt, bei Gleichstand das Kürzel);
   gelöschte Zeilen bleiben als Grabstein (daten leer), damit das Löschen bei allen ankommt. Legen zwei Mitarbeiter
   dieselbe Zeile (gleicher Schlüssel, z. B. Profil-ID) getrennt an, gilt die kleinere Kennung für beide. Angebote der
   anderen kommen als fremde Angebote (angebote.fremd = Kürzel) in die eigene Datei: nur zum Ansehen und Kopieren,
   beim nächsten Abgleich wieder auf den Stand des Bearbeiters gesetzt.
3. schreiben: eigene Datei aktualisieren (nur geänderte Angebote neu) und in den gemeinsamen Ordner legen.

Viele Angebote (Prüfung „Datenbank bei vielen Angeboten“, Patrick 28.10.2026 Vorschlag 2b): Trigger merken in
teilen_geaendert, welche Angebote seit dem letzten Schreiben geändert wurden; nur diese werden neu gepackt. Seit
Format 2 liegt je Mitarbeiter ein Ordner Rohrlaser_<Kürzel> im gemeinsamen Ordner: haupt.sqlite (Info, Stammdaten,
Vorgänge, Liste der Monatsdateien mit Prüfsumme) und je Monat des Angebotsdatums eine Datei Angebote_<JJJJ-MM>.sqlite.
Über das Netz geht nur, was sich geändert hat; die Hauptdatei wird zuletzt geschrieben. Passt eine Monatsdatei beim
Lesen nicht zur Liste (wird gerade geschrieben), bleiben die Angebote dieses Kollegen bis zum nächsten Abgleich wie
sie sind. Dateien im alten Format 1 (Rohrlaser_<Kürzel>.sqlite, Programm vor 0.9.185) werden weiter gelesen; die
eigene alte Datei wird nach dem ersten Schreiben im neuen Format entfernt.

Zusammenarbeit (Patrick 28.10.2026, Freigabe „Alles 1-4“): das Programm gleicht alle paar Minuten selbst ab
(teilen_fenster.auto_abgleich). In der Info der eigenen Datei stehen die gerade geöffneten eigenen Angebote (wer
arbeitet woran). Vorgänge zwischen zwei Mitarbeitern stehen in der Tabelle vorgaenge der Datei des Absenders:
- Übergabe: der Bearbeiter gibt ein Angebot samt Inhalt an einen Kollegen ab; der übernimmt es beim nächsten Lesen
  als eigenes. Bis dahin ist es beim Absender schon ein fremdes Angebot (nur ansehen, Übergabe zurücknehmen).
- Anfrage: ein Kollege möchte ein Angebot übernehmen; der Bearbeiter wird beim Abgleich gefragt (übergeben/ablehnen).
- Abgelehnt: Antwort auf eine Anfrage.
- Notiz: kurzer Text an einen Kollegen, wahlweise zu einem Angebot und mit Wiedervorlage-Datum; er sieht sie auf der
  Startseite. Die Info jeder Datei nennt die erledigten Vorgänge der anderen (erledigt): so weiß der Absender, dass
  die Notiz angekommen ist.
Erledigte Vorgänge anderer merkt sich jeder Arbeitsplatz (teilen_erledigt), eigene verschwinden, sobald der Empfänger
sie umgesetzt hat. Konflikte (dieselbe Stammdatenzeile hier und bei einem Kollegen seit dem letzten Lesen geändert)
werden gemerkt (teilen_konflikte) und lassen sich ansehen und umkehren.

Gemeinsamen Ordner ausbauen (Patrick 31.10.2026, Paket A, Freigabe „Alle Empfehlungen“):
- Uhr: Bei jedem Schreiben ersetzt der Arbeitsplatz eine kleine Prüfdatei (Rohrlaser_<K>/uhr.pruef); ihren
  Zeitstempel setzt der Datei-Server. Die Abweichung zur PC-Uhr wird gemerkt (teilen_uhr). Stimmen die letzten beiden
  Messungen überein und sind es mindestens 5 s, verschiebt der Abgleich die Zeitpunkte der eigenen Änderungen um die
  Abweichung: so entscheidet eine falsch gehende PC-Uhr keinen Konflikt mehr falsch. Ab 2 min Hinweis.
- Konfliktkopien (OneDrive „haupt-PC01.sqlite“, „00042 (1).nummer“ …): eigene kommen beim Schreiben in den lokalen
  Ordner Daten/Teilen/Konfliktkopien, fremde und doppelt reservierte Nummern zeigt „Gemeinsamen Ordner prüfen“.
Paket B: Lebenszeichen Rohrlaser_<K>/online.json alle 30 s (wer ist da, welche Angebote sind offen; gilt 2 min),
Sofort-Schreiben nach einer Eingabe (teilen_fenster.puls), Übersicht der Kollegen (kollegen_dialog).
"""
import copy
import datetime
import hashlib
import json
import os
import shutil
import socket
import sqlite3
import time
import uuid
from pathlib import Path

from . import VERSION, aenderungsverlauf as verlauf, austausch, austausch_dateien, bg_zeitlernen, kunden_daten, lernen, lst_lernen, lst_vergleich, normteil_katalog, onlinepreise, zukauf
from .angebot import kuerzel_sauber
from .fracht_daten import FRACHT_TABELLEN
from .stammdaten import BAUGRUPPEN_VORLAGEN, EINSTELLUNGEN, KONTUR_VORLAGEN, POSITIONSVORLAGEN, TABELLEN, VERWEISE
from . import db_trigger, db_verbindung
from . import protokoll as fehlerprotokoll

FORMAT = 2                      # Aufbau der geteilten Daten: 1 = eine Datei, 2 = Ordner mit Hauptdatei und Monatsdateien
HAUPT = austausch.HAUPT
MONAT_PRAEFIX = austausch.MONAT_PRAEFIX
OHNE_DATUM = "ohne-Datum"
GEAENDERT = "teilen_geaendert"  # lokale Merker: seit dem letzten Schreiben geänderte Angebote (Trigger)
# Tabellen eines Angebots, deren Änderung es neu packen lässt (Spalte angebot_id); netze über die Position
JE_ANGEBOT = ("positionen", "staffeln", "staffel_stufen", "step_protokoll")
PRAEFIX = austausch.PRAEFIX
ENDUNG = austausch.ENDUNG
GETEILT = tuple(TABELLEN) + tuple(FRACHT_TABELLEN) + tuple(zukauf.TABELLEN) + (BAUGRUPPEN_VORLAGEN, KONTUR_VORLAGEN,
                                                                             POSITIONSVORLAGEN,
                                                                             lernen.GELERNT, bg_zeitlernen.BG_ZEITEN) + onlinepreise.TABELLEN + \
    (lst_vergleich.ZUORDNUNG, lst_lernen.ENTSCHEIDUNGEN) + kunden_daten.TABELLEN + austausch_dateien.TABELLEN + \
    normteil_katalog.TABELLEN  # Artikel vor Bezug
GETEILT_NAME = {t.name: t for t in GETEILT}
# Verweise über die Zeilen-ID: in der geteilten Datei steht statt der ID die Kennung (uid) der Zielzeile
ID_VERWEISE = {"zukauf_bezug": {"artikel_id": "zukauf_artikel"}, "zukauf_historie": {"artikel_id": "zukauf_artikel"}}
# Einstellungen nur für diesen Arbeitsplatz (Benutzer, Ordner, Ansicht, persönliche Signatur, Messprozesse, 3D-Darstellung)
LOKAL = {"benutzer_name", "material_favoriten", "benutzer_kuerzel", "benutzer_email", "benutzer_telefon", "teilen_ordner",
         "letzte_angebotsnummer", "auftrag_letzte_nummer", "step_ordner", "ablageordner", "sicherung_ordner2", "sicherungen_behalten", "ansicht_hilfe",
         "anfrage_signatur", "anfrage_outlook_signatur", "step_prozesse", "step_cache", "step_cache_mb", "ansicht_3d",
         "ansicht_thema", "ansicht_schrift", "ansicht_dichte", "eingabe_richtung", "csv_ordner",
         "anfrage_ordner", "teilen_takt", "nummern_vorrat", "angebote_zeitraum", "teilen_meldung",
         "anfragen_anzeige", "auftrag_schritte", "nav_drehart",
         "nav_dreh_tempo", "nav_umkehren_h", "nav_umkehren_v", "nav_zoom_tempo",
         "nav_schiebe_tempo", "nav_drehzentrum", "nav_traegheit", "fang_kreismitte", "fang_konturmitte",
         "fang_kantenmitte", "fang_ecke", "fang_punkt", "fang_flaeche", "ansicht3d_material", "ansicht3d_licht",
         "ansicht3d_hintergrund", "ansicht3d_schatten", "nav_maus", "nav_zoom_umkehren", "nav_nachlauf",
         "ansicht3d_kanten", "ansicht3d_verdeckt", "ansicht3d_innenkanten", "ansicht3d_kantenfarbe",
         "ansicht3d_kantenstaerke", "ansicht3d_kantenwinkel", "ansicht3d_deckkraft", "server_ablage_hier",
         "notbetrieb_spiegel_std"}
# dazu Gelerntes (Lernzentrale, Patrick 08.11.2026 F1a): beim Lesen je Eintrag gemischt (lernen.mischen)
EINSTELLUNGEN_GETEILT = tuple(e.name for e in EINSTELLUNGEN if e.name not in LOKAL) + lernen.EINSTELLUNGEN_GETEILT
EINST = "einstellungen"         # Tabellenname in teilen_basis für die gemeinsamen Einstellungen (uid = Name)
# Spalten eines Angebots, die nur die Anzeige merkt (Liste) oder die nur hier gelten
ANGEBOT_OHNE = ("id", "fremd", "fremd_stand", "vk_netto", "stand", "vk_am", "vk_gewinn", "geaendert")
UEBERNEHMEN, ZUSAMMENFUEHREN = "uebernehmen", "zusammenfuehren"
UEBERGABE, ANFRAGE, ABGELEHNT, NOTIZ = "uebergabe", "anfrage", "abgelehnt", "notiz"     # Vorgänge zwischen Mitarbeitern
VORGAENGE, ERLEDIGT, KONFLIKTE = "teilen_vorgaenge", "teilen_erledigt", "teilen_konflikte"   # lokale Merker
NOTIZEN = "teilen_notizen"      # erhaltene Notizen der Kollegen (lokal)
NOTIZEN_MAX = 200
FRISCH_MIN = 20                 # geöffnete Angebote eines Kollegen gelten so lange nach seinem letzten Schreiben
KONFLIKTE_MAX = 100
# Vorbereitung Server-Synchronisation (Plan 30.10.2026, Schritt 1): Änderungsprotokoll und feste Kennungen. Beides wird
# nur mitgeschrieben; der Abgleich über den gemeinsamen Ordner liest es (noch) nicht.
PROTOKOLL = "teilen_aenderungen"    # lfd. Nummer, Tabelle, Kennung, Art, Zeit (UTC), Herkunft, Arbeitsplatz
HERKUNFT = "teilen_herkunft"        # eine Zeile, solange ein Abgleich fremde Daten einträgt: Herkunft „abgleich“
PROTOKOLL_TAGE = 90
MIT_KENNUNG = ("angebote", "positionen")      # feste Kennung uid, bleibt bei Umnummerierung und über den Abgleich


class TeilenFehler(Exception):
    """Abgleich nicht möglich (Ordner fehlt, Datei gesperrt …); der Text steht für den Benutzer."""


class KuerzelBelegt(TeilenFehler):
    """Im gemeinsamen Ordner gibt es die Datei dieses Kürzels schon von einem anderen Arbeitsplatz."""
    def __init__(self, kuerzel, info):
        self.kuerzel, self.info = kuerzel, info
        wer = ", ".join(x for x in (info.get("name"), info.get("rechner"), info.get("benutzer")) if x)
        super().__init__(f"Das Kürzel {kuerzel} benutzt schon ein anderer Arbeitsplatz ({wer or 'unbekannt'}, "
                         f"Stand {info.get('stand') or '?'}).")


class ErstAbgleich(TeilenFehler):
    """Erster Abgleich eines Arbeitsplatzes, im Ordner gibt es schon Daten anderer: übernehmen oder zusammenführen?"""
    def __init__(self, andere):
        self.andere = andere
        super().__init__("Im gemeinsamen Ordner gibt es schon Stammdaten von " + ", ".join(andere) + ".")


# ------------------------------------------------------------------ Einrichten (aus Datenbank._anlegen)
def einrichten(con):
    """Kennung je Stammdatenzeile (Spalte uid, Trigger beim Einfügen), Merker teilen_basis, Spalten der fremden
    Angebote. Läuft bei jedem Öffnen; ändert vorhandene Daten nicht (nur fehlende Kennungen werden vergeben)."""
    for t in GETEILT:
        spalten = set(db_verbindung.spalten(con, t.name))
        if "uid" not in spalten:
            con.execute(f'ALTER TABLE "{t.name}" ADD COLUMN uid TEXT')
        db_trigger.kennung_trigger(con, f"{t.name}_uid", t.name)
        con.execute(f'UPDATE "{t.name}" SET uid = {db_trigger.neue_kennung(con)} WHERE uid IS NULL')
        con.execute(f'CREATE INDEX IF NOT EXISTS "{t.name}_uid_index" ON "{t.name}" (uid)')
    con.execute("CREATE TABLE IF NOT EXISTS teilen_basis (tabelle TEXT, uid TEXT, hash TEXT, zeit TEXT, "
                "PRIMARY KEY (tabelle, uid))")
    if "felder" not in set(db_verbindung.spalten(con, "teilen_basis")):     # feldweiser Abgleich (Phase 6)
        con.execute("ALTER TABLE teilen_basis ADD COLUMN felder TEXT")
    spalten = set(db_verbindung.spalten(con, "angebote"))
    for n in ("fremd", "fremd_stand"):
        if n not in spalten:
            con.execute(f"ALTER TABLE angebote ADD COLUMN {n} TEXT")
    _merker_einrichten(con)
    con.execute("INSERT OR IGNORE INTO einstellungen (name, wert) VALUES ('teilen_installation', ?)",
                (json.dumps(uuid.uuid4().hex),))        # Arbeitsplatz-Kennung gleich vergeben: steht im Protokoll
    _kennungen_einrichten(con)
    _protokoll_einrichten(con)
    verlauf.einrichten(con)         # Änderungsverlauf (Paket D, 01.11.2026)


def _kennungen_einrichten(con):
    """Feste Kennung uid für Angebote und Positionen. Eine Kopie (gleiche Kennung schon vergeben) bekommt eine neue."""
    tabellen = set(db_verbindung.tabellen(con))
    for t in MIT_KENNUNG:
        if t not in tabellen:
            continue
        if "uid" not in set(db_verbindung.spalten(con, t)):
            con.execute(f"ALTER TABLE {t} ADD COLUMN uid TEXT")
        db_trigger.kennung_trigger(con, f"{t}_uid", t, auch_kopie=True)
        con.execute(f"UPDATE {t} SET uid = {db_trigger.neue_kennung(con)} WHERE uid IS NULL")
        con.execute(f"CREATE INDEX IF NOT EXISTS {t}_uid_index ON {t} (uid)")


def _protokoll_einrichten(con):
    """Änderungsprotokoll per Trigger: jede Änderung an geteilten Stammdaten, gemeinsamen Einstellungen und Angeboten
    (samt Positionen, Staffeln, STEP-Protokoll) bekommt eine laufende Nummer. Ein Server kann damit später „alles seit
    Nummer X“ abholen. Die Trigger werden bei jedem Öffnen neu angelegt (neue Tabellen und Einstellungen kommen dazu);
    Einträge älter als PROTOKOLL_TAGE fallen weg."""
    con.execute(f"CREATE TABLE IF NOT EXISTS {PROTOKOLL} (nr INTEGER PRIMARY KEY AUTOINCREMENT, tabelle TEXT, "
                "uid TEXT, art TEXT, zeit TEXT, herkunft TEXT, platz TEXT)")
    con.execute(f"CREATE TABLE IF NOT EXISTS {HERKUNFT} (wert TEXT)")
    con.execute(f"DELETE FROM {HERKUNFT}")      # nach einem abgebrochenen Abgleich: wieder „hier geändert“
    tabellen = set(db_verbindung.tabellen(con))
    # Generalüberholung 24.11.2026: früher wurden zuerst alle rund 200 Protokoll-Trigger gelöscht und danach neu
    # angelegt (gut 400 Anweisungen bei jedem Öffnen, ~0,2 s). Jetzt bleiben unveränderte stehen (db_trigger prüft
    # Rumpf und Definition) und am Ende fallen nur die weg, die es nicht mehr geben soll – derselbe Endzustand.
    gewollt = set()
    platz = "(SELECT replace(wert, '\"', '') FROM einstellungen WHERE name='teilen_installation')"
    werte = (f"{db_trigger.jetzt_text(con)}, (SELECT wert FROM {HERKUNFT} LIMIT 1), {platz}")
    herkunft = f"(SELECT wert FROM {HERKUNFT} LIMIT 1)"

    def trigger(name, tabelle, art, tabelle_text, uid, wann="", als=None):
        """als: Art im Protokoll (Vorgabe nach art). Mehrere Änderungen derselben Zeile hintereinander ergeben einen
        Eintrag mit neuer Nummer (der vorige wird ersetzt): so bleibt das Protokoll klein und nichts geht verloren."""
        als = als or ART[art]
        rumpf = [f"DELETE FROM {PROTOKOLL} WHERE nr = (SELECT MAX(nr) FROM {PROTOKOLL}) AND tabelle = {tabelle_text} "
                 f"AND {db_trigger.gleich(con, 'uid', uid)} AND art = 'geaendert' "
                 f"AND {db_trigger.gleich(con, 'herkunft', herkunft)}"] if als == "geaendert" else []
        rumpf.append(f"INSERT INTO {PROTOKOLL} (tabelle, uid, art, zeit, herkunft, platz) "
                     f"SELECT {tabelle_text}, k, '{als}', {werte} FROM (SELECT {uid} AS k) AS z WHERE k IS NOT NULL")
        db_trigger.trigger(con, f"{name}_protokoll", tabelle, art, rumpf, wann=wann or None)
        gewollt.add((f"{name}_protokoll", tabelle))

    for t in GETEILT:
        if t.name not in tabellen:
            continue
        for art, zeile in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            trigger(f"{t.name}_{art.lower()}", t.name, art, f"'{t.name}'", f"{zeile}.uid")
    namen = ", ".join("'" + n.replace("'", "''") + "'" for n in EINSTELLUNGEN_GETEILT)
    # Ändern = Einfügen mit ON CONFLICT … DO UPDATE (früher INSERT OR REPLACE): im Protokoll wie bisher „neu“
    for art, zeile, als in (("INSERT", "NEW", None), ("UPDATE", "NEW", "neu"), ("DELETE", "OLD", None)):
        trigger(f"einstellungen_{art.lower()}", "einstellungen", art, f"'{EINST}'", f"{zeile}.name",
                f"{zeile}.name IN ({namen})", als=als)
    if "angebote" in tabellen:
        for art, zeile in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            trigger(f"angebote_{art.lower()}", "angebote", art, "'angebote'", f"{zeile}.uid")
    for t in JE_ANGEBOT:          # Positionen, Staffeln, STEP-Protokoll: das Angebot hat sich geändert
        if t not in tabellen:
            continue
        for art, zeile in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            trigger(f"{t}_{art.lower()}", t, art, "'angebote'",
                    f"(SELECT uid FROM angebote WHERE id = {zeile}.angebot_id)", als="geaendert")
    if "netze" in tabellen:
        for art, zeile in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            trigger(f"netze_{art.lower()}", "netze", art, "'angebote'",
                    f"(SELECT a.uid FROM angebote a JOIN positionen p ON p.angebot_id = a.id "
                    f"WHERE p.id = {zeile}.position_id)", als="geaendert")
    for name, tabelle in db_trigger.namen(con, "_protokoll"):
        if (name, tabelle) not in gewollt:
            db_trigger.loeschen(con, name, tabelle)
    con.execute(f"DELETE FROM {PROTOKOLL} WHERE zeit < {db_trigger.jetzt_text(con, PROTOKOLL_TAGE)}")


ART = {"INSERT": "neu", "UPDATE": "geaendert", "DELETE": "geloescht"}


def protokoll_stand(con):
    """Laufende Nummer der letzten erfassten Änderung (0 = keine)."""
    r = con.execute(f"SELECT MAX(nr) FROM {PROTOKOLL}").fetchone()
    return r[0] or 0


def protokoll(con, seit=0):
    """Änderungen nach der laufenden Nummer seit, älteste zuerst: [dict(nr, tabelle, uid, art, zeit, herkunft, platz)]."""
    cur = con.execute(f"SELECT nr, tabelle, uid, art, zeit, herkunft, platz FROM {PROTOKOLL} WHERE nr > ? ORDER BY nr",
                      (seit,))
    namen = [d[0] for d in cur.description]
    return [dict(zip(namen, r)) for r in cur]


def _herkunft(con, wert):
    """Herkunft der folgenden Änderungen im Protokoll: „abgleich“ (fremde Daten eingetragen) oder None (hier geändert).
    Läuft in der Transaktion des Abgleichs: bricht er ab, ist auch die Herkunft wieder weg."""
    con.execute(f"DELETE FROM {HERKUNFT}")
    if wert:
        con.execute(f"INSERT INTO {HERKUNFT} (wert) VALUES (?)", (wert,))


def _merker_einrichten(con):
    """Trigger, die geänderte Angebote in teilen_geaendert merken (2b): schreiben packt nur diese neu.

    Bei jedem Öffnen neu angelegt. „ON CONFLICT DO NOTHING“ statt „INSERT OR IGNORE“: ein äußeres
    INSERT … ON CONFLICT … DO UPDATE (z. B. Netz speichern) setzt in SQLite das OR IGNORE im Trigger außer Kraft."""
    con.execute(f"CREATE TABLE IF NOT EXISTS {GEAENDERT} (angebot_id INTEGER PRIMARY KEY)")

    def trigger(name, art, tabelle, auswahl):
        db_trigger.trigger(con, name, tabelle, art,
                           [f"INSERT INTO {GEAENDERT} (angebot_id) {auswahl} ON CONFLICT DO NOTHING"])

    for art in ("INSERT", "UPDATE"):
        trigger(f"angebote_{art.lower()}_teilen", art, "angebote", "VALUES (NEW.id)")
    tabellen = set(db_verbindung.tabellen(con))
    for t in JE_ANGEBOT:
        if t not in tabellen:
            continue
        for art, zeile in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            trigger(f"{t}_{art.lower()}_teilen", art, t, f"VALUES ({zeile}.angebot_id)")
    if "netze" in tabellen:
        for art, zeile in (("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")):
            trigger(f"netze_{art.lower()}_teilen", art, "netze",
                    f"SELECT angebot_id FROM positionen WHERE id={zeile}.position_id")


# ------------------------------------------------------------------ Benutzer
def kuerzel(db):
    return kuerzel_sauber(db.einstellung("benutzer_kuerzel"))


def bearbeiter_nachtragen(db):
    """Nach dem ersten Eintragen des Kürzels: eigene ältere Angebote ohne Bearbeiter bekommen das Kürzel (bis dahin
    gab es nur diesen Arbeitsplatz). Ergebnis: Anzahl."""
    k = kuerzel(db)
    if not k:
        return 0
    with db.con:
        return db.con.execute("UPDATE angebote SET bearbeiter=? WHERE (bearbeiter IS NULL OR bearbeiter='') "
                              "AND fremd IS NULL", (k,)).rowcount


def ordner(db):
    if getattr(db, "server", None) is not None:     # Serverbetrieb: alle arbeiten in einer Datenbank, kein Abgleich
        return None
    o = str(db.einstellung("teilen_ordner") or "").strip()
    return Path(o) if o else None


def weg(db):
    """Austauschweg (austausch.py) zum eingetragenen gemeinsamen Ordner oder None."""
    return austausch.weg(ordner(db))


def aktiv(db):
    """Teilen eingerichtet: Kürzel und gemeinsamer Ordner eingetragen."""
    return bool(kuerzel(db) and ordner(db))


def server(db):
    """Serverbetrieb (zentrale Datenbank): Anwesenheit und Reservierungen am Server statt im Ordner."""
    return getattr(db, "server", None) is not None


def mehrplatz(db):
    """Mehrere Arbeitsplätze arbeiten zusammen (gemeinsamer Ordner oder zentraler Server): wer ist da, wer
    bearbeitet was, weiche Sperre für Stammdaten."""
    return aktiv(db) or server(db)


# ------------------------------------------------------------------ Ordner umziehen (Paket F2, 01.11.2026)
def umzug(db):
    """Hinweis UMGEZOGEN.json im eingetragenen gemeinsamen Ordner (dict: neu, von, zeit, fertig) oder None."""
    w = weg(db)
    if w is None or not hasattr(w, "umgezogen"):
        return None
    try:
        return w.umgezogen()
    except OSError:
        return None


def umziehen(db, ziel, ich_admin=None, fortschritt=None):
    """Admin (Frage 6a): gemeinsamen Ordner nach ziel umziehen. Erst die eigenen Daten ablegen, dann alles kopieren
    (austausch.OrdnerWeg.umziehen), dann diesen Arbeitsplatz umstellen. Die Kollegen sehen den Hinweis im alten
    Ordner und stellen um (umstellen). Ergebnis: dict(dateien, bytes)."""
    from . import admin_schutz
    if not (admin_schutz.ist_admin(db) if ich_admin is None else ich_admin):
        raise TeilenFehler("Den gemeinsamen Ordner zieht nur der Admin um (Admin-Passwort, Datei → Als Admin "
                           "freischalten …).")
    w = _weg_pruefen(db)
    ziel = Path(str(ziel or "").strip())
    if not str(ziel) or str(ziel) == ".":
        raise TeilenFehler("Bitte den neuen Ordner wählen.")
    schreiben(db)                               # eigener Stand zuletzt noch in den alten Ordner
    try:
        erg = w.umziehen(ziel, von=kuerzel(db), fortschritt=fortschritt)
    except OSError as e:
        raise TeilenFehler(f"Umzug nicht möglich, der alte Ordner gilt weiter:\n{e}") from e
    db.einstellung_setzen("teilen_ordner", str(ziel))
    return erg


def umstellen(db, neu):
    """Diesen Arbeitsplatz auf den neuen gemeinsamen Ordner umstellen (nach dem Umzug durch den Admin)."""
    neu = Path(str(neu or "").strip())
    w = austausch.OrdnerWeg(neu)
    if not w.erreichbar():
        raise TeilenFehler(f"Der neue Ordner ist von diesem Rechner aus nicht erreichbar:\n{neu}\nBitte den Pfad "
                           "wählen, unter dem er hier zu finden ist (z. B. anderer Laufwerksbuchstabe).")
    if not w.mitarbeiter("", kuerzel_sauber) and w.haupt(kuerzel(db)) is None:
        raise TeilenFehler(f"Im Ordner {neu} liegen keine Daten der Mitarbeiter (Rohrlaser_…). Ist das der richtige "
                           "Ordner?")
    db.einstellung_setzen("teilen_ordner", str(neu))
    return True


ANFRAGEN, ANGEBOTE, SICHERUNGEN = "Anfragen", "Angebote", "Sicherungen"     # Unterordner im gemeinsamen Ordner


def unterordner(db, name, einstellung, anlegen=False):
    """Unterordner des gemeinsamen Ordners (Anfragen, Angebote, Sicherungen), wenn geteilt wird, die Einstellung „ja“
    ist und der Ordner erreichbar ist; sonst None. anlegen: fehlenden Unterordner anlegen.
    Serverbetrieb (S3): Unterordner der Ablage am Server; Anfragen und Angebote liegen dort immer (alle arbeiten mit
    denselben Dateien), Sicherungen nie (der Server sichert zentral)."""
    if server(db):
        if name == SICHERUNGEN:
            return None
        w = dateiweg(db)
        return w.unterordner(name, anlegen) if w is not None else None
    if not aktiv(db) or db.einstellung(einstellung) != "ja":
        return None
    return weg(db).unterordner(name, anlegen)


# ------------------------------------------------------------------ Dateien im Serverbetrieb (S3, 26.11.2026)
# Die Daten liegen in der zentralen Datenbank, die Dateien (Angebotsordner, Anfrage-Akten, Austausch, Updates,
# Admin-Vorgaben, Rechenmerker) in einer Freigabe am Server („Ablage am Server“). Den Pfad trägt der Verwalter am
# Server ein (server_betrieb.ablage_setzen, Befehl „ablage“); ein Arbeitsplatz, der die Freigabe unter einem anderen
# Pfad sieht (Laufwerksbuchstabe), trägt ihn in server_ablage_hier ein. Ohne Server gilt der gemeinsame Ordner.
def server_ablage(db):
    """Ablage am Server (Path) im Serverbetrieb oder None (keine eingetragen / kein Serverbetrieb)."""
    if not server(db):
        return None
    hier = str(db.einstellung("server_ablage_hier") or "").strip()
    if hier:
        return Path(hier)
    from . import server_betrieb
    o = server_betrieb.ablage(db)
    return Path(o) if o else None


def dateiordner(db):
    """Ordner der gemeinsamen Dateien: im Serverbetrieb die Ablage am Server, sonst der gemeinsame Ordner."""
    return server_ablage(db) if server(db) else ordner(db)


def dateiweg(db):
    """Austauschweg (austausch.OrdnerWeg) zum Ordner der gemeinsamen Dateien oder None."""
    return austausch.weg(dateiordner(db))


def ablage_zustand(db):
    """Serverbetrieb: (Pfad oder None, erreichbar, Text für die Anzeige). Ohne Server: (None, False, "")."""
    if not server(db):
        return None, False, ""
    p = server_ablage(db)
    if p is None:
        return None, False, ("Ablage am Server: keine eingetragen – Angebotsordner, Anfrage-Akten und Austausch "
                             "bleiben auf diesem Arbeitsplatz (der Verwalter trägt sie unter Daten und Sicherung → Datenbank ein)")
    w = austausch.weg(p)
    ok = w.erreichbar()
    return w.pfad, ok, (f"Ablage am Server: {w.pfad} – " + ("erreichbar" if ok else
                        "NICHT erreichbar (Netzwerk, Freigabe oder Rechte prüfen; bis dahin geht nichts verloren, "
                        "Ordner öffnen und Speichern melden einen Fehler)"))


def dateien_geteilt(db):
    """Dateien liegen für alle Mitarbeiter an einem Ort: Ablage am Server eingetragen oder Teilen eingerichtet."""
    return dateiordner(db) is not None if server(db) else aktiv(db)


def datei_name(k):
    return austausch.datei_name(k)


def installation(db):
    """Kennung dieses Arbeitsplatzes (zufällig, einmal vergeben): wem gehört die Datei eines Kürzels?"""
    i = db.einstellung("teilen_installation")
    if not i:
        i = uuid.uuid4().hex
        db.einstellung_setzen("teilen_installation", i)
    return i


def _sz():
    """Zusammenarbeit am zentralen Server (S4b): Übergaben, Anfragen, Notizen und Kollegen in der Datenbank."""
    from . import server_zusammenarbeit
    return server_zusammenarbeit


def zusammenarbeit(db):
    """Übergeben, Notizen und Zuweisen möglich: gemeinsamer Ordner oder zentraler Server."""
    return mehrplatz(db)


def mitarbeiter(db, k=None):
    """{Kürzel: {name, email, telefon, stand, version}} aller bekannten Mitarbeiter (eigener Eintrag aus den
    Einstellungen); mit k nur dieser Eintrag (oder {})."""
    alle = dict(db.einstellung("teilen_mitarbeiter") or {})
    if server(db):
        try:
            alle.update({kk: dict(alle.get(kk) or {}, name=n) for kk, n in _sz().kollegen(db).items()})
        except db_verbindung.DbFehler as e:
            fehlerprotokoll.warnung(f"Serverbetrieb: Kollegen nicht lesbar: {e}")
    ich = kuerzel(db)
    if ich:
        alle[ich] = dict(alle.get(ich) or {}, name=db.einstellung("benutzer_name") or "",
                         email=db.einstellung("benutzer_email") or "", telefon=db.einstellung("benutzer_telefon") or "")
    if k is not None:
        return alle.get(kuerzel_sauber(k)) or {}
    return alle


def jetzt(k, versatz=0):
    """Zeitpunkt einer Änderung als Text, der sich richtig sortiert; das Kürzel entscheidet bei Gleichstand.
    versatz: Sekunden, um die die PC-Uhr von der Uhr des gemeinsamen Ordners abweicht (uhr_versatz)."""
    t = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=versatz or 0)
    return t.strftime("%Y-%m-%dT%H:%M:%S.%f") + "|" + (k or "")


# ------------------------------------------------------------------ Uhr des gemeinsamen Ordners (Paket A, 31.10.2026)
UHR = "teilen_uhr"              # lokal: {"messungen": [Sekunden …], "zeit": ISO} – letzte Messungen gegen den Ordner
UHR_KORREKTUR_AB = 5            # ab so vielen Sekunden Abweichung rechnet der Abgleich sie heraus
UHR_HINWEIS_AB = 120            # ab so vielen Sekunden steht ein Hinweis in der Statuszeile
UHR_HOECHSTENS = 86400          # mehr als einen Tag: Messung unglaubwürdig, nur Hinweis, keine Korrektur
UHR_EINIG = 5                   # die letzten beiden Messungen müssen so genau übereinstimmen


def uhr_merken(db, wert):
    """Messung der Abweichung (Sekunden, Ordner minus PC) merken; None (nicht messbar) ändert nichts."""
    if wert is None:
        return
    alt = (db.einstellung(UHR) or {}).get("messungen") or []
    db._einstellung_schreiben(UHR, {"messungen": (list(alt) + [round(float(wert), 2)])[-3:],
                                    "zeit": datetime.datetime.now().isoformat(timespec="seconds")})


def uhr_abweichung(db):
    """Zuletzt gemessene Abweichung in Sekunden (positiv: die PC-Uhr geht nach) oder None (nie gemessen)."""
    m = (db.einstellung(UHR) or {}).get("messungen") or []
    return m[-1] if m else None


def uhr_versatz(db):
    """Sekunden, um die der Abgleich die Zeitpunkte der eigenen Änderungen verschiebt, damit eine falsch gehende
    PC-Uhr keinen Konflikt falsch entscheidet: Mittel der letzten beiden Messungen, wenn sie übereinstimmen und die
    Abweichung mindestens UHR_KORREKTUR_AB und höchstens UHR_HOECHSTENS ist; sonst 0.
    Serverbetrieb: Abstand zur Uhr des Servers (gemessen, höchstens einmal je Minute), damit Zeitstempel in den
    gemeinsamen Daten bei allen Plätzen mit derselben Uhr verglichen werden."""
    if server(db):
        return _server_versatz(db)
    m = (db.einstellung(UHR) or {}).get("messungen") or []
    if len(m) < 2 or abs(m[-1] - m[-2]) > UHR_EINIG:
        return 0
    v = (m[-1] + m[-2]) / 2
    return round(v, 1) if UHR_KORREKTUR_AB <= abs(v) <= UHR_HOECHSTENS else 0


def _server_versatz(db):
    import time
    merk = getattr(db, "_server_uhr", None)
    if merk and time.monotonic() - merk[0] < 60:
        return merk[1]
    try:
        vorher = time.time()
        server_s = float(db.con.execute("SELECT extract(epoch FROM clock_timestamp())").fetchone()[0])
        v = round(server_s - (vorher + time.time()) / 2, 1)
    except (db_verbindung.DbFehler, TypeError, ValueError):
        return merk[1] if merk else 0
    db._server_uhr = (time.monotonic(), v)
    return v


def uhr_text(sekunden):
    """„3 min 20 s vor“ / „45 s nach“: wie die PC-Uhr gegenüber dem gemeinsamen Ordner geht."""
    s = abs(int(round(sekunden)))
    if s >= 86400:
        t = f"{s // 86400} Tage" if s >= 2 * 86400 else "1 Tag"
    elif s >= 3600:
        t = f"{s // 3600} h {s % 3600 // 60} min"
    elif s >= 60:
        t = f"{s // 60} min {s % 60} s" if s % 60 else f"{s // 60} min"
    else:
        t = f"{s} s"
    return f"{t} {'nach' if sekunden > 0 else 'vor'}"


# ------------------------------------------------------------------ Konfliktkopien (Paket A, 31.10.2026)
KOPIEN = "Konfliktkopien"       # lokaler Ordner neben dem Zwischenspeicher: dorthin kommen eigene Konfliktkopien


def konfliktkopien(db):
    """Konfliktkopien im gemeinsamen Ordner (OneDrive/SharePoint, Dropbox, Nextcloud): [{pfad, original, bereich,
    kuerzel, eigene}]. eigene: liegt im eigenen Mitarbeiter-Ordner bzw. ist eine Kopie des eigenen Ordners."""
    w = weg(db)
    if w is None or not w.erreichbar():
        return []
    k = kuerzel(db)
    out = []
    for c in w.konfliktkopien(kuerzel_sauber):
        c["eigene"] = bool(k) and c["kuerzel"] == k and c["bereich"] in ("", ordner_name(k))
        out.append(c)
    return out


def kopien_aufraeumen(db):
    """Eigene Konfliktkopien und alte Zwischendateien aus dem gemeinsamen Ordner nehmen: Kopien in den lokalen Ordner
    Daten/Teilen/Konfliktkopien (nichts wird gelöscht), Zwischendateien (*.neu, älter als 1 h) löschen. Die eigenen
    Daten stehen in der eigenen Datendatei, die Kopien sind nur veraltete Stände. Ergebnis: Anzahl."""
    w = weg(db)
    k = kuerzel(db)
    if w is None or not k or not w.erreichbar():
        return 0
    n = 0
    ziel = _cache(db) / KOPIEN
    for c in konfliktkopien(db):
        if not c["eigene"]:
            continue
        ziel.mkdir(exist_ok=True)
        stempel = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            shutil.move(str(c["pfad"]), str(ziel / f"{stempel}_{c['pfad'].name}"))
            n += 1
        except OSError:
            pass
    for q in w.reste(k):
        try:
            q.unlink()
            n += 1
        except OSError:
            pass
    return n


# ------------------------------------------------------------------ Zeilen als Werte
def _hash(daten):
    if daten is None:
        return None
    return hashlib.sha1(json.dumps(daten, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _ohne_leere(d):
    """Leere Werte zählen nicht: so vergleichen sich Dateien verschiedener Programmversionen (neue Spalten leer)."""
    return {k: v for k, v in d.items() if v is not None}


def _uid_karte(con, tabelle):
    return {r[0]: r[1] for r in con.execute(f'SELECT id, uid FROM "{tabelle}"')}


def lokale_zeilen(con):
    """{(Tabelle, uid): Werte} aller geteilten Stammdaten und Einstellungen dieses Arbeitsplatzes; ID-Verweise als
    Kennung der Zielzeile. Doppelte Kennungen (kopierte Zeilen) bekommen vorher eine neue."""
    out = {}
    karten = {}
    for t in GETEILT:
        for (u,) in con.execute(f'SELECT uid FROM "{t.name}" GROUP BY uid HAVING COUNT(*) > 1').fetchall():
            ids = [r[0] for r in con.execute(f'SELECT id FROM "{t.name}" WHERE uid=? ORDER BY id', (u,))]
            for i in ids[1:]:
                con.execute(f'UPDATE "{t.name}" SET uid = {db_trigger.neue_kennung(con)} WHERE id=?', (i,))
    for t in GETEILT:
        verweise = ID_VERWEISE.get(t.name, {})
        for ziel in verweise.values():
            if ziel not in karten:
                karten[ziel] = _uid_karte(con, ziel)
        cur = con.execute(f'SELECT * FROM "{t.name}"')
        namen = [d[0] for d in cur.description]
        for r in cur:
            z = dict(zip(namen, r))
            u = z.pop("uid")
            z.pop("id", None)
            for feld, ziel in verweise.items():
                z[feld] = karten[ziel].get(z.get(feld))
            out[(t.name, u)] = _ohne_leere(z)
    for name, wert in con.execute("SELECT name, wert FROM einstellungen"):
        if name in EINSTELLUNGEN_GETEILT:
            out[(EINST, name)] = {"wert": wert}
    return out


def basis(con):
    return {(r[0], r[1]): (r[2], r[3]) for r in con.execute("SELECT tabelle, uid, hash, zeit FROM teilen_basis")}


def _basis_setzen(con, tabelle, u, h, zeit):
    con.execute("INSERT INTO teilen_basis (tabelle, uid, hash, zeit) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (tabelle, uid) DO UPDATE SET hash=excluded.hash, zeit=excluded.zeit",
                (tabelle, u, h, zeit))


def felder(con):
    """Feldweiser Abgleich (Plan Datenbank-Modernisierung, Phase 6): {(Tabelle, uid): {Feld: [Prüfsumme, Zeitpunkt]}}
    – je Feld, wann es hier zuletzt geändert (oder von einem Kollegen übernommen) wurde."""
    out = {}
    for t, u, f in con.execute("SELECT tabelle, uid, felder FROM teilen_basis WHERE felder IS NOT NULL"):
        try:
            out[(t, u)] = json.loads(f)
        except ValueError:
            pass
    return out


def _felder_setzen(con, tabelle, u, f):
    con.execute("UPDATE teilen_basis SET felder=? WHERE tabelle=? AND uid=?",
                (json.dumps(f, ensure_ascii=False) if f is not None else None, tabelle, u))


def _felder_neu(alt, daten, zeit):
    """Feldzeiten nach einer Änderung hier: geänderte Felder bekommen zeit, die anderen behalten ihre."""
    if alt is None:
        return {f: [_hash(v), zeit] for f, v in daten.items()}
    neu = {f: list(v) for f, v in alt.items()}
    for f in set(alt) | set(daten):
        h = _hash(daten.get(f))
        if (alt.get(f) or [None])[0] != h:
            neu[f] = [h, zeit]
    return neu


def erfassen(con, zeit, lokal=None):
    """Schritt 1: Änderungen seit dem letzten Abgleich mit dem Zeitpunkt zeit merken (neu, geändert, gelöscht), dazu
    je Feld, welche Felder sich geändert haben. lokal: schon gelesene lokale_zeilen. Ergebnis: Anzahl Änderungen."""
    b = basis(con)
    n = 0
    lokal = lokale_zeilen(con) if lokal is None else lokal
    fz = None
    for schl, daten in lokal.items():
        h = _hash(daten)
        if b.get(schl, (None, None))[0] != h:
            _basis_setzen(con, schl[0], schl[1], h, zeit)
            if schl[0] != EINST:
                if fz is None:
                    fz = felder(con)
                _felder_setzen(con, schl[0], schl[1], _felder_neu(fz.get(schl) if schl in b else None, daten, zeit))
            n += 1
    for schl, (h, _z) in b.items():
        if h is not None and schl not in lokal and schl[0] != EINST:
            _basis_setzen(con, schl[0], schl[1], None, zeit)      # gelöscht: Grabstein
            n += 1
    return n


# ------------------------------------------------------------------ Angebote als Werte
def _zukauf_uid(liste_json, karte):
    """positionen.zukauf mit Kennung des Artikels (artikel_uid) statt nur der ID."""
    try:
        liste = json.loads(liste_json) if liste_json else None
    except (TypeError, ValueError):
        return liste_json
    if not isinstance(liste, list):
        return liste_json
    for e in liste:
        if isinstance(e, dict):
            e["artikel_uid"] = karte.get(e.get("artikel_id"))
            e.pop("artikel_id", None)
    return json.dumps(liste, ensure_ascii=False, sort_keys=True)


def _zukauf_id(liste_json, karte):
    """Umkehrung von _zukauf_uid mit der Karte uid -> ID dieses Arbeitsplatzes (unbekannter Artikel: ID leer)."""
    try:
        liste = json.loads(liste_json) if liste_json else None
    except (TypeError, ValueError):
        return liste_json
    if not isinstance(liste, list):
        return liste_json
    for e in liste:
        if isinstance(e, dict) and "artikel_uid" in e:
            e["artikel_id"] = karte.get(e.pop("artikel_uid"))
    return json.dumps(liste, ensure_ascii=False)


def _zeilen(con, sql, wert):
    cur = con.execute(sql, (wert,))
    namen = [d[0] for d in cur.description]
    return [dict(zip(namen, r)) for r in cur]


def angebot_inhalt(con, angebot_id, artikel_uid=None):
    """Alles zu einem Angebot ohne die IDs dieses Arbeitsplatzes: (Inhalt, {Index der Position: Netz-Bytes}).
    Staffeln verweisen über den Index ihrer Stufe, Zukaufteile über die Kennung des Artikels."""
    karte = artikel_uid if artikel_uid is not None else _uid_karte(con, "zukauf_artikel")
    from .datenbank import ergebnis_text
    kopf = _zeilen(con, "SELECT * FROM angebote WHERE id=?", angebot_id)[0]
    kopf["ergebnis"] = ergebnis_text(kopf.get("ergebnis"))     # in der geteilten Datei immer als JSON-Text
    kopf = _ohne_leere({k: v for k, v in kopf.items() if k not in ANGEBOT_OHNE})
    positionen, netze, pos_index = [], {}, {}
    for i, p in enumerate(_zeilen(con, "SELECT * FROM positionen WHERE angebot_id=? ORDER BY id", angebot_id)):
        pos_index[p["id"]] = i
        if p.get("zukauf"):
            p["zukauf"] = _zukauf_uid(p["zukauf"], karte)
        positionen.append(_ohne_leere({k: v for k, v in p.items() if k not in ("id", "angebot_id")}))
    for pid, daten in con.execute("SELECT n.position_id, n.daten FROM netze n JOIN positionen p ON p.id = n.position_id "
                                  "WHERE p.angebot_id=?", (angebot_id,)):
        if pid in pos_index and daten is not None:
            netze[pos_index[pid]] = bytes(daten)
    stufen, stufe_index = [], {}
    for i, s in enumerate(_zeilen(con, "SELECT * FROM staffel_stufen WHERE angebot_id=? ORDER BY id", angebot_id)):
        stufe_index[s["id"]] = i
        stufen.append(_ohne_leere({k: v for k, v in s.items() if k not in ("id", "angebot_id")}))
    staffeln = []
    for s in _zeilen(con, "SELECT * FROM staffeln WHERE angebot_id=? ORDER BY id", angebot_id):
        s = {k: v for k, v in s.items() if k not in ("id", "angebot_id")}
        s["stufe_id"] = stufe_index.get(s.get("stufe_id"))
        staffeln.append(_ohne_leere(s))
    protokoll = [r[0] for r in con.execute("SELECT zeile FROM step_protokoll WHERE angebot_id=? ORDER BY id",
                                           (angebot_id,))]
    inhalt = dict(kopf=kopf, positionen=positionen, stufen=stufen, staffeln=staffeln, protokoll=protokoll,
                  netze={str(i): hashlib.sha1(d).hexdigest() for i, d in sorted(netze.items())})
    return inhalt, netze


_inhalt_fuer_verlauf = angebot_inhalt      # Änderungsverlauf: eigener Verweis (zählt nicht als Packen)


def _einfuegen(con, tabelle, werte, spalten):
    namen = [n for n in werte if n in spalten]
    return con.execute(f'INSERT INTO "{tabelle}" ({", ".join(chr(34) + n + chr(34) for n in namen)}) '
                       f'VALUES ({", ".join("?" * len(namen))})', [werte[n] for n in namen]).lastrowid


def angebot_einsetzen(con, inhalt, netze, fremd, stand, angebot_id=None, artikel_id=None):
    """Angebot aus angebot_inhalt hier anlegen (angebot_id None) oder ersetzen (die ID bleibt, offene Fenster laden
    es neu). fremd: Kürzel des Bearbeiters (None = eigenes Angebot). Ergebnis: ID."""
    karte = artikel_id if artikel_id is not None else {u: i for i, u in _uid_karte(con, "zukauf_artikel").items()}
    spalten = {t: set(db_verbindung.spalten(con, t))
               for t in ("angebote", "positionen", "staffeln", "staffel_stufen")}
    kopf = {k: v for k, v in inhalt["kopf"].items() if k in spalten["angebote"] and k not in ANGEBOT_OHNE}
    kopf.update(fremd=fremd, fremd_stand=stand, geaendert=datetime.datetime.now().isoformat(timespec="seconds"))
    if isinstance(kopf.get("ergebnis"), str):
        from .datenbank import ergebnis_packen
        kopf["ergebnis"] = ergebnis_packen(kopf["ergebnis"])
    if angebot_id is None:
        angebot_id = _einfuegen(con, "angebote", kopf, spalten["angebote"])
    else:
        leer = {n: None for n in spalten["angebote"]
                if n not in kopf and n not in ("id", "uid", "vk_netto", "stand", "vk_am", "vk_gewinn")}
        werte = dict(leer, **kopf)
        con.execute(f'UPDATE angebote SET {", ".join(chr(34) + n + chr(34) + "=?" for n in werte)} WHERE id=?',
                    list(werte.values()) + [angebot_id])
        for t in ("positionen", "staffeln", "staffel_stufen", "step_protokoll"):     # Netze: ON DELETE CASCADE
            con.execute(f"DELETE FROM {t} WHERE angebot_id=?", (angebot_id,))
        con.execute("UPDATE angebote SET vk_netto=NULL, stand=NULL, vk_am=NULL, vk_gewinn=NULL WHERE id=?", (angebot_id,))
    pos_ids = []
    for p in inhalt["positionen"]:
        p = dict(p, angebot_id=angebot_id)
        if p.get("zukauf"):
            p["zukauf"] = _zukauf_id(p["zukauf"], karte)
        pos_ids.append(_einfuegen(con, "positionen", p, spalten["positionen"]))
    for i, daten in netze.items():
        if int(i) < len(pos_ids):
            con.execute(db_verbindung.NETZ_SETZEN, (pos_ids[int(i)], daten))
    stufen = [_einfuegen(con, "staffel_stufen", dict(s, angebot_id=angebot_id), spalten["staffel_stufen"])
              for s in inhalt["stufen"]]
    for s in inhalt["staffeln"]:
        i = s.get("stufe_id")
        s = dict(s, angebot_id=angebot_id, stufe_id=stufen[i] if isinstance(i, int) and i < len(stufen) else None)
        _einfuegen(con, "staffeln", s, spalten["staffeln"])
    con.executemany("INSERT INTO step_protokoll (angebot_id, zeile) VALUES (?, ?)",
                    [(angebot_id, z) for z in inhalt["protokoll"]])
    return angebot_id


# ------------------------------------------------------------------ Geteilte Datei
def _datei_anlegen(con):
    con.execute("CREATE TABLE IF NOT EXISTS info (name TEXT PRIMARY KEY, wert TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS stammdaten (tabelle TEXT, uid TEXT, zeit TEXT, daten TEXT, "
                "PRIMARY KEY (tabelle, uid))")
    if "felder" not in {r[1] for r in con.execute("PRAGMA table_info(stammdaten)")}:
        con.execute("ALTER TABLE stammdaten ADD COLUMN felder TEXT")     # {Feld: Zeitpunkt} (Phase 6)
    con.execute("CREATE TABLE IF NOT EXISTS angebote (nummer TEXT PRIMARY KEY, hash TEXT, inhalt TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS netze (nummer TEXT, idx INTEGER, daten BLOB, PRIMARY KEY (nummer, idx))")
    con.execute("CREATE TABLE IF NOT EXISTS vorgaenge (id TEXT PRIMARY KEY, art TEXT, nummer TEXT, an TEXT, zeit TEXT, "
                "notiz TEXT, bezug TEXT, inhalt TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS teile (name TEXT PRIMARY KEY, stand TEXT, anzahl INTEGER)")


def _monat_anlegen(con):
    con.execute("CREATE TABLE IF NOT EXISTS info (name TEXT PRIMARY KEY, wert TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS angebote (nummer TEXT PRIMARY KEY, hash TEXT, inhalt TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS netze (nummer TEXT, idx INTEGER, daten BLOB, PRIMARY KEY (nummer, idx))")


def ordner_name(k):
    return austausch.ordner_name(k)


def monat_datei(monat):
    return f"{MONAT_PRAEFIX}{monat}.sqlite"


def _monat(datum):
    d = str(datum or "")[:7]
    return d if len(d) == 7 and d[:4].isdigit() and d[4] == "-" and d[5:].isdigit() else OHNE_DATUM


def _teil_stand(con):
    """Prüfsumme einer Monatsdatei über Nummern und Prüfsummen ihrer Angebote."""
    zeilen = "\n".join(f"{n}:{h}" for n, h in con.execute("SELECT nummer, hash FROM angebote ORDER BY nummer"))
    return hashlib.sha1(zeilen.encode()).hexdigest()


def info_lesen(pfad):
    """info einer geteilten Datei (kuerzel, name, installation, schema, version, stand …) oder {}. pfad: Datei oder
    Ordner eines Mitarbeiters (Format 2, dann dessen Hauptdatei)."""
    pfad = Path(pfad)
    if pfad.is_dir():
        pfad = pfad / HAUPT
    # Großes System-Update 19.11.2026: das Lebenszeichen fragt alle 30 s die eigene Hauptdatei im gemeinsamen Ordner;
    # eine SQLite-Datei im Netzordner zu öffnen dauert dort spürbar. Gelesen wird nur noch, wenn sich die Datei
    # geändert hat (Zeitstempel und Größe); fehlt sie, wird sie nicht mehr als leere Datei angelegt.
    try:
        st = pfad.stat()
    except OSError:
        return {}
    marke = (st.st_mtime_ns, st.st_size, int(datetime.datetime.now().timestamp() // 300))  # spätestens alle 5 min
    schluessel = str(pfad)
    gemerkt = _INFO_MERK.get(schluessel)
    if gemerkt is not None and gemerkt[0] == marke:
        return copy.deepcopy(gemerkt[1])
    try:
        con = sqlite3.connect(pfad)
        try:
            info = {n: json.loads(w) for n, w in con.execute("SELECT name, wert FROM info")}
        finally:
            con.close()
    except (sqlite3.DatabaseError, OSError, ValueError):
        return {}
    if len(_INFO_MERK) > 200:
        _INFO_MERK.clear()
    _INFO_MERK[schluessel] = (marke, info)
    return copy.deepcopy(info)


_INFO_MERK = {}         # {Pfad: ((mtime_ns, Größe), info)} der zuletzt gelesenen Hauptdateien


def _cache(db):
    o = db.pfad.parent / "Teilen"
    o.mkdir(parents=True, exist_ok=True)
    return o


def _weg_pruefen(db):
    w = weg(db)
    if w is None:
        raise TeilenFehler("Kein gemeinsamer Ordner eingetragen (Zusammenarbeit → Benutzer und gemeinsamer Ordner …).")
    if not w.erreichbar():
        u = umzug(db)
        if u:
            raise TeilenFehler(f"Der gemeinsame Ordner ist umgezogen nach {u.get('neu')} ({u.get('von') or 'Admin'}, "
                               f"{str(u.get('zeit') or '')[:16].replace('T', ' ')})." +
                               (" Bitte umstellen (Leiste oben)." if u.get("fertig") else " Der Umzug läuft noch."))
        raise TeilenFehler(f"Der gemeinsame Ordner ist nicht erreichbar:\n{w}")
    return w


def andere_dateien(db):
    """{Kürzel: Hauptdatei} der anderen Mitarbeiter im gemeinsamen Ordner (Format 2 vor der alten Einzeldatei)."""
    return _weg_pruefen(db).mitarbeiter(kuerzel(db), kuerzel_sauber)


def _lokal_kopieren(db, quelle, ziel=None):
    """Fremde Datei über den Austauschweg in den Zwischenspeicher holen (nur wenn neu oder geändert)."""
    w = weg(db) or austausch.OrdnerWeg(quelle.parent)
    return w.holen(quelle, ziel or _cache(db) / ("fremd_" + quelle.name))


class Quelle:
    """Geteilte Daten eines Kollegen, lokal kopiert: Format 1 (eine Datei) oder 2 (Hauptdatei + Monatsdateien; nur
    geänderte Monate werden kopiert). angebote() ist None, wenn die Monatsdateien nicht zur Hauptdatei passen."""

    def __init__(self, db, k, haupt):
        self.k = k
        if haupt.name == HAUPT:
            ziel = _cache(db) / "fremd" / k
            ziel.mkdir(parents=True, exist_ok=True)
            self.haupt = _lokal_kopieren(db, haupt, ziel / HAUPT)
            self.haupt_quelle = haupt
            self.ordner, self.lokal = haupt.parent, ziel
            alt = _cache(db) / ("fremd_" + datei_name(k))     # Kopie der alten Einzeldatei (Format 1) aufräumen
            alt.unlink(missing_ok=True)
            alt.with_suffix(".stand").unlink(missing_ok=True)
        else:
            self.haupt = _lokal_kopieren(db, haupt)
            self.ordner = self.lokal = None
        self._db, self._angebote, self._wo = db, None, {}

    def verbinden(self, pfad=None):
        return sqlite3.connect(pfad or self.haupt)

    def info(self):
        con = self.verbinden()
        try:
            return {n: json.loads(w) for n, w in con.execute("SELECT name, wert FROM info")}
        finally:
            con.close()

    def _teile(self):
        """{Dateiname: Prüfsumme} der Monatsdateien (Format 2) oder None (Format 1)."""
        if self.ordner is None:
            return None
        con = self.verbinden()
        try:
            return dict(con.execute("SELECT name, stand FROM teile").fetchall())
        except sqlite3.DatabaseError:
            return {}
        finally:
            con.close()

    def angebote(self):
        """{Nummer: Prüfsumme} oder None (gerade unvollständig geschrieben)."""
        if self._angebote is not None:
            return self._angebote
        teile = self._teile()
        out, wo = {}, {}
        if teile is None:
            con = self.verbinden()
            try:
                for nummer, h in con.execute("SELECT nummer, hash FROM angebote"):
                    out[nummer], wo[nummer] = h, self.haupt
            finally:
                con.close()
        else:
            w = weg(self._db) or austausch.OrdnerWeg(self.ordner)
            for name, stand in teile.items():
                quelle = w.teil(self.haupt_quelle, name)
                try:
                    for versuch in (1, 2):          # 2: Zeitstempel grob (Netzlaufwerk), Datei sicher neu kopieren
                        lokal = _lokal_kopieren(self._db, quelle, self.lokal / name)
                        con = sqlite3.connect(lokal)
                        try:
                            zeilen = con.execute("SELECT nummer, hash FROM angebote").fetchall()
                            passt = _teil_stand(con) == stand
                        finally:
                            con.close()
                        if passt:
                            break
                        lokal.with_suffix(".stand").unlink(missing_ok=True)
                    else:
                        return None             # wird gerade geschrieben: beim nächsten Abgleich
                    for nummer, h in zeilen:
                        out[nummer], wo[nummer] = h, lokal
                except (OSError, sqlite3.DatabaseError):
                    return None
            for p in self.lokal.glob(f"{MONAT_PRAEFIX}*.sqlite"):   # Monate, die es dort nicht mehr gibt
                if p.name not in teile:
                    p.unlink(missing_ok=True)
                    p.with_suffix(".stand").unlink(missing_ok=True)
        self._angebote, self._wo = out, wo
        return out

    def inhalt(self, nummer):
        """(Inhalt, Netze) eines Angebots."""
        con = sqlite3.connect(self._wo[nummer])
        try:
            inhalt = json.loads(con.execute("SELECT inhalt FROM angebote WHERE nummer=?", (nummer,)).fetchone()[0])
            netze = {i: bytes(d) for i, d in con.execute("SELECT idx, daten FROM netze WHERE nummer=?", (nummer,))}
        finally:
            con.close()
        return inhalt, netze

    def vorgang_inhalt(self, vid, nummer):
        """(Inhalt-JSON, Netze) einer Übergabe aus der Hauptdatei."""
        con = self.verbinden()
        try:
            r = con.execute("SELECT inhalt FROM vorgaenge WHERE id=?", (vid,)).fetchone()
            netze = {i: bytes(d) for i, d in con.execute("SELECT idx, daten FROM netze WHERE nummer=?", (nummer,))}
        finally:
            con.close()
        return (r[0] if r else None), netze


def _spiegel_lesen(spiegel):
    """{Nummer: (Monatsdatei, Prüfsumme)} der eigenen Angebote im lokalen Spiegel."""
    alt = {}
    for p in spiegel.glob(f"{MONAT_PRAEFIX}*.sqlite"):
        con = sqlite3.connect(p)
        try:
            for nummer, h in con.execute("SELECT nummer, hash FROM angebote"):
                alt[nummer] = (p.name, h)
        except sqlite3.DatabaseError:
            pass
        finally:
            con.close()
    return alt


def schreiben(db, uebernehmen=False, offen=None, voll=False):
    """Schritt 3: eigene Daten im Zwischenspeicher aktualisieren und in den gemeinsamen Ordner legen (Format 2: nur
    geänderte Monatsdateien, Hauptdatei zuletzt). uebernehmen: die Daten des Kürzels gehören einem anderen
    Arbeitsplatz (z. B. neuer Rechner) und werden übernommen; ihre Angebote, die es hier nicht gibt, kommen vorher als
    eigene Angebote herein. offen: {Nummer: seit} der hier gerade geöffneten eigenen Angebote (für die Kollegen).
    voll: alle Angebote neu packen (sonst nur die seit dem letzten Schreiben geänderten). Ergebnis: Anzahl Angebote."""
    from . import nummern
    k, w = kuerzel(db), _weg_pruefen(db)
    if not k:
        raise TeilenFehler("Kein Kürzel eingetragen.")
    vorhanden = w.haupt(k)
    if vorhanden is None and w.archiviert(k):
        raise TeilenFehler(f"Das Kürzel {k} hat der Admin als ausgeschieden archiviert (Ordner Archiv im gemeinsamen "
                           "Ordner). Bitte ein neues Kürzel eintragen (Zusammenarbeit → Benutzer und gemeinsamer Ordner …) "
                           "oder den Admin fragen.")
    nummern.endgueltig(db)          # vorläufige Nummern (Ordner war nicht erreichbar) jetzt endgültig vergeben
    try:                            # Aufträge: eigene Ereignisse (auftraege.py), hält den Abgleich nie auf
        from . import auftraege
        auftraege.ordner_schreiben(db)
    except Exception:
        fehlerprotokoll.warnung("Abgleich: Auftragsereignisse nicht geschrieben")
    try:                            # Rahmenaufträge: eigene Ereignisse (rahmenauftrag.py)
        from . import rahmenauftrag
        rahmenauftrag.ordner_schreiben(db)
    except Exception:
        fehlerprotokoll.warnung("Abgleich: Rahmenauftragsereignisse nicht geschrieben")
    ich = installation(db)
    if vorhanden is not None:
        info = info_lesen(vorhanden)
        if info and info.get("installation") not in (None, ich):
            if not uebernehmen:
                raise KuerzelBelegt(k, info)
            _eigene_holen(db, Quelle(db, k, vorhanden))
    con = db.con
    if not con.execute("SELECT 1 FROM teilen_basis LIMIT 1").fetchone() and andere_dateien(db):
        raise ErstAbgleich(sorted(andere_dateien(db)))     # erst lesen: sonst gälten die eigenen Werte als neuer
    from . import admin_schutz
    try:                            # als Admin: geänderte Werte der geschützten Bereiche für alle Arbeitsplätze
        admin_schutz.paket_schreiben(db, wer=k)
    except OSError:
        pass                        # beim nächsten Schreiben wieder
    uhr_merken(db, w.uhr_messen(k))     # Uhr des gemeinsamen Ordners: falsch gehende PC-Uhr herausrechnen
    # Alle geteilten Stammdaten lesen und vergleichen kostet bei großen Stammdaten Sekunden (Supportpaket 10.12.2026).
    # Hat sich über diese Verbindung keine Zeile der geteilten Tabellen (samt teilen_basis) und keine geteilte
    # Einstellung geändert, gilt das Ergebnis des letzten Schreibens weiter.
    merk = getattr(db, "_teilen_lokal_merk", None)
    zeichen = _stamm_zeichen(db)
    if (merk and zeichen is not None and merk[0] == zeichen and merk[1] == k and not uebernehmen
            and time.monotonic() - merk[4] < STAMM_MERK_S):
        lokal, stand_basis = merk[2], merk[3]
    else:
        with con:
            lokal = lokale_zeilen(con)
            erfassen(con, jetzt(k, uhr_versatz(db)), lokal)
            _verlauf_erfassen(con, k, lokal, uhr_versatz(db))
            stand_basis = basis(con)
        zeichen = _stamm_zeichen(db)
        if zeichen is not None:
            db._teilen_lokal_merk = (zeichen, k, lokal, stand_basis, time.monotonic())
    spiegel = _cache(db) / ordner_name(k)
    spiegel.mkdir(parents=True, exist_ok=True)
    haupt = spiegel / HAUPT
    alte_info = info_lesen(haupt) if haupt.exists() else {}
    voll = voll or alte_info.get("version") != VERSION or alte_info.get("format") != FORMAT
    geaendert = {r[0] for r in con.execute(f"SELECT angebot_id FROM {GEAENDERT}")}
    karte = _uid_karte(con, "zukauf_artikel")
    alt = _spiegel_lesen(spiegel)
    eigene = con.execute("SELECT id, nummer, datum FROM angebote WHERE fremd IS NULL").fetchall()
    offen_db, neu_teile = {}, set()

    def monat_con(name):
        if name not in offen_db:
            c = sqlite3.connect(spiegel / name)
            _monat_anlegen(c)
            offen_db[name] = c
        return offen_db[name]

    try:
        for i, nummer, datum in eigene:
            name = monat_datei(_monat(datum))
            vorher = alt.get(nummer)
            if not voll and vorher is not None and vorher[0] == name and i not in geaendert:
                continue
            inhalt, netze = angebot_inhalt(con, i, karte)
            h = _hash(inhalt)
            if vorher == (name, h):
                continue
            if vorher is not None and vorher[0] != name:          # Angebotsdatum in einen anderen Monat geändert
                c = monat_con(vorher[0])
                c.execute("DELETE FROM angebote WHERE nummer=?", (nummer,))
                c.execute("DELETE FROM netze WHERE nummer=?", (nummer,))
                neu_teile.add(vorher[0])
            c = monat_con(name)
            c.execute("INSERT OR REPLACE INTO angebote (nummer, hash, inhalt) VALUES (?, ?, ?)",
                      (nummer, h, json.dumps(inhalt, ensure_ascii=False)))
            c.execute("DELETE FROM netze WHERE nummer=?", (nummer,))
            c.executemany("INSERT INTO netze (nummer, idx, daten) VALUES (?, ?, ?)",
                          [(nummer, idx, d) for idx, d in netze.items()])
            neu_teile.add(name)
        for nummer in set(alt) - {n for _, n, _ in eigene}:      # gelöscht, übergeben, archiviert
            c = monat_con(alt[nummer][0])
            c.execute("DELETE FROM angebote WHERE nummer=?", (nummer,))
            c.execute("DELETE FROM netze WHERE nummer=?", (nummer,))
            neu_teile.add(alt[nummer][0])
        for name, c in offen_db.items():
            stand = _teil_stand(c)
            c.execute("INSERT OR REPLACE INTO info (name, wert) VALUES ('stand', ?)", (json.dumps(stand),))
            c.commit()
    finally:
        for c in offen_db.values():
            c.close()
    teile = {}
    for p in sorted(spiegel.glob(f"{MONAT_PRAEFIX}*.sqlite")):
        c = sqlite3.connect(p)
        try:
            n = c.execute("SELECT COUNT(*) FROM angebote").fetchone()[0]
            stand = _teil_stand(c) if p.name in neu_teile or voll else None
            if stand is None:
                r = c.execute("SELECT wert FROM info WHERE name='stand'").fetchone()
                stand = json.loads(r[0]) if r else _teil_stand(c)
        finally:
            c.close()
        if n:
            teile[p.name] = (stand, n)
        else:
            p.unlink()
    # Schneller schreiben (Paket F3): hat sich seit dem letzten Ablegen nichts geändert, was die Kollegen lesen, bleibt
    # die Hauptdatei liegen (spätestens nach SPAETESTENS_S wird sie trotzdem neu abgelegt, für ältere Versionen)
    abdruck = _hash(dict(basis=sorted([f"{t}|{u}", h, z] for (t, u), (h, z) in stand_basis.items()), teile=teile,
                         vorgaenge=_vorgaenge(db), erledigt=sorted(db.einstellung(ERLEDIGT) or {}),
                         verlauf=list(con.execute(f"SELECT COUNT(*), MAX(zeit) FROM {verlauf.TABELLE} WHERE wer=?",
                                                  (k,)).fetchone()),
                         info=[db.einstellung(n) for n in ("benutzer_name", "benutzer_email", "benutzer_telefon",
                                                           "letzte_angebotsnummer", "lizenz_info")],
                         version=VERSION, format=FORMAT, angebote=len(eigene), ordner=str(w), ich=ich,
                         offen=dict(offen or {})))
    if (not voll and not uebernehmen and _unveraendert(spiegel / GESCHRIEBEN, abdruck) and vorhanden is not None
            and vorhanden.name == HAUPT and (not teile or (spiegel / "hingelegt.json").is_file())):
        with con:
            con.executemany(f"DELETE FROM {GEAENDERT} WHERE angebot_id=?", [(i,) for i in geaendert])
        return len(eigene)
    sc = sqlite3.connect(haupt)
    try:
        with sc:
            _datei_anlegen(sc)
            zeilen = []
            fz = felder(con)
            for (t, u), (h, zeit) in stand_basis.items():
                daten = lokal.get((t, u)) if h is not None else None
                if h is not None and daten is None:
                    continue
                f = fz.get((t, u)) if daten is not None else None
                zeilen.append((t, u, zeit, json.dumps(daten, ensure_ascii=False) if daten is not None else None,
                               json.dumps({n: v[1] for n, v in f.items()}, ensure_ascii=False) if f else None))
            # nur geänderte Zeilen (Paket F3): Zeitstempel je Zeile vergleichen, entfallene löschen
            vorher = {(t, u): z for t, u, z in sc.execute("SELECT tabelle, uid, zeit FROM stammdaten")}
            schluessel = {(z[0], z[1]) for z in zeilen}
            sc.executemany("DELETE FROM stammdaten WHERE tabelle=? AND uid=?", [x for x in vorher if x not in schluessel])
            sc.executemany("INSERT OR REPLACE INTO stammdaten (tabelle, uid, zeit, daten, felder) VALUES (?, ?, ?, ?, ?)",
                           [z for z in zeilen if vorher.get((z[0], z[1]), "\0") != z[2]])
            sc.execute("DELETE FROM angebote")
            sc.execute("DELETE FROM netze")
            _vorgaenge_schreiben(db, sc, karte)
            verlauf.in_datei(sc, verlauf.fuer_datei(con, k))      # eigener Änderungsverlauf für die Kollegen
            sc.execute("DELETE FROM teile")
            sc.executemany("INSERT INTO teile (name, stand, anzahl) VALUES (?, ?, ?)",
                           [(n, st, a) for n, (st, a) in teile.items()])
            info = dict(kuerzel=k, name=db.einstellung("benutzer_name") or "", email=db.einstellung("benutzer_email") or "",
                        telefon=db.einstellung("benutzer_telefon") or "", installation=ich, rechner=socket.gethostname(),
                        benutzer=os.environ.get("USERNAME") or os.environ.get("USER") or "",
                        schema=db_verbindung.schema_version(con), version=VERSION, format=FORMAT,
                        stand=datetime.datetime.now().isoformat(timespec="seconds"), angebote=len(eigene),
                        letzte=db.einstellung("letzte_angebotsnummer"), offen=dict(offen or {}),
                        erledigt=sorted(db.einstellung(ERLEDIGT) or {}), protokoll=protokoll_stand(con),
                        uhr=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                        uhr_abweichung=uhr_abweichung(db), uhr_versatz=uhr_versatz(db),
                        lizenz=db.einstellung("lizenz_info") or {})     # Übersicht Arbeitsplätze und Rechte
            sc.executemany("INSERT OR REPLACE INTO info (name, wert) VALUES (?, ?)",
                           [(n, json.dumps(w, ensure_ascii=False)) for n, w in info.items()])
    finally:
        sc.close()
    try:
        w.ablegen(k, spiegel, {name: stand for name, (stand, _) in teile.items()})
    except OSError as e:
        raise TeilenFehler(f"Die eigenen Daten ließen sich nicht in den gemeinsamen Ordner schreiben:\n{e}") from e
    (_cache(db) / datei_name(k)).unlink(missing_ok=True)
    try:
        (spiegel / GESCHRIEBEN).write_text(json.dumps(dict(abdruck=abdruck, zeit=datetime.datetime.now().timestamp())))
    except OSError:
        pass
    try:
        kopien_aufraeumen(db)       # eigene Konfliktkopien (OneDrive …) und liegengebliebene Zwischendateien
    except OSError:
        pass
    with con:
        con.executemany(f"DELETE FROM {GEAENDERT} WHERE angebot_id=?", [(i,) for i in geaendert])
    db.einstellung_setzen("teilen_geschrieben", info["stand"])
    return len(eigene)


STAMM_MERK_S = 30 * 60      # spätestens so oft alle geteilten Stammdaten neu lesen (Schreiben an der Hülle vorbei)


def _stamm_zeichen(db):
    """Änderungszähler der geteilten Stammdatentabellen und teilen_basis über diese Verbindung samt den geteilten
    Einstellungen (für schreiben: lokale_zeilen nur neu, wenn sich davon etwas geändert hat); None ohne Zähler."""
    con = db.con
    zaehlen = getattr(con, "aenderungen_in", None)
    if zaehlen is None:
        return None
    namen = tuple(EINSTELLUNGEN_GETEILT)
    einst = con.execute(f"SELECT name, wert FROM einstellungen WHERE name IN ({','.join('?' * len(namen))}) "
                        "ORDER BY name", namen).fetchall()
    return (zaehlen([t.name for t in GETEILT] + ["teilen_basis"]), hash(tuple((str(a_), str(b_)) for a_, b_ in einst)),
            id(con))


def lokal_stand(db):
    """Stand der Daten, die schreiben() in den gemeinsamen Ordner legt: geänderte Zeilen der geteilten Stammdaten und
    der Angebote (über diese Verbindung), geteilte Einstellungen samt Vorgängen, als geändert gemerkte Angebote. Anders
    als con.total_changes bleibt er bei Merkern, Zwischenspeichern, Fensterlagen und anderen nur lokalen Einstellungen
    gleich (Supportpaket 10.12.2026: jeder solche Schreibzugriff löste im Takt ein Ablegen aus, das Hauptfenster stand
    dabei 2 bis 4 s, über den Tag 114-mal)."""
    con = db.con
    zaehlen = getattr(con, "aenderungen_in", None)
    if zaehlen is None:
        return ("alle", con.total_changes)
    ohne = {"teilen_basis", PROTOKOLL, HERKUNFT, GEAENDERT}
    tabellen = [t.name for t in GETEILT] + [t for t in getattr(db, "ANGEBOTS_TABELLEN", ()) if t not in ohne]
    namen = tuple(EINSTELLUNGEN_GETEILT) + (VORGAENGE, ERLEDIGT, "benutzer_name", "benutzer_email",
                                            "benutzer_telefon", "letzte_angebotsnummer", "lizenz_info")
    einst = con.execute(f"SELECT name, wert FROM einstellungen WHERE name IN ({','.join('?' * len(namen))}) "
                        "ORDER BY name", namen).fetchall()
    n = con.execute(f"SELECT COUNT(*) FROM {GEAENDERT}").fetchone()[0]
    return (zaehlen(tabellen), hash(tuple((str(a_), str(b_)) for a_, b_ in einst)), n)


GESCHRIEBEN = "geschrieben.json"     # im lokalen Spiegel: Fingerabdruck und Zeit des letzten Ablegens (Paket F3)
SPAETESTENS_S = 10 * 60              # so lange darf die Hauptdatei ohne Änderung liegen bleiben


def _unveraendert(merk, abdruck):
    try:
        d = json.loads(merk.read_text())
    except (OSError, ValueError):
        return False
    return (isinstance(d, dict) and d.get("abdruck") == abdruck
            and 0 <= datetime.datetime.now().timestamp() - float(d.get("zeit") or 0) < SPAETESTENS_S)


def _eigene_holen(db, quelle):
    """Beim Übernehmen der Daten des eigenen Kürzels: deren Angebote, die es hier nicht gibt, als eigene anlegen."""
    from . import nummern
    vorhanden = {r[0] for r in db.con.execute("SELECT nummer FROM angebote")}
    letzte = quelle.info().get("letzte")
    fc = quelle.verbinden()
    try:
        entfernt = {(t, u): (zeit, json.loads(daten) if daten is not None else None)
                    for t, u, zeit, daten in fc.execute("SELECT tabelle, uid, zeit, daten FROM stammdaten")}
    finally:
        fc.close()
    angebote = quelle.angebote() or {}
    with db.con:
        _herkunft(db.con, "abgleich")
        if nummern.zaehler(letzte) > nummern.zaehler(db.einstellung("letzte_angebotsnummer")):
            db._einstellung_schreiben("letzte_angebotsnummer", letzte)    # Zähler geht dort weiter
        zusammenfuehren(db, entfernt)          # Stammdaten dieses Kürzels (z. B. allein mit dem Teilen begonnen)
        for nummer in angebote:
            if nummer in vorhanden:
                continue
            inhalt, netze = quelle.inhalt(nummer)
            angebot_einsetzen(db.con, inhalt, netze, None, None)
        _herkunft(db.con, None)


# ------------------------------------------------------------------ Lesen und zusammenführen
def _schluessel_treffer(con, t, daten, u):
    """Andere Zeile dieses Arbeitsplatzes mit demselben Schlüssel (z. B. Profil-ID) und anderer Kennung."""
    if not t.schluessel:
        return None
    bed, werte = [], []
    for s in t.schluessel:
        if db_verbindung.ist_sqlite(con):
            bed.append(f"""COALESCE("{s}", '') = COALESCE(?, '')""")
        else:                       # PostgreSQL: Zahlenspalten kennen kein '', leer = NULL
            bed.append(f'"{s}" IS NOT DISTINCT FROM ?')
        werte.append(daten.get(s))
    r = con.execute(f'SELECT id, uid FROM "{t.name}" WHERE {" AND ".join(bed)} AND uid IS NOT ?', werte + [u]).fetchone()
    return r


def _zeile_schreiben(db, t, zeilen_id, daten, u):
    """Werte in die Zeile zeilen_id (None = neu anlegen) schreiben; Umbenennungen von Schlüsseln wie beim Ändern
    von Hand in die Angebote mitziehen (die übrigen Stammdaten kommen selbst mit dem Abgleich)."""
    con = db.con
    spalten = [s for s in db_verbindung.spalten(con, t.name) if s not in ("id", "uid")]
    werte = {n: daten.get(n) for n in spalten}
    if zeilen_id is None:
        _einfuegen(con, t.name, dict(werte, uid=u), set(spalten) | {"uid"})
        return
    alt = dict(zip([d[0] for d in con.execute(f'SELECT * FROM "{t.name}" WHERE id=?', (zeilen_id,)).description],
                   con.execute(f'SELECT * FROM "{t.name}" WHERE id=?', (zeilen_id,)).fetchone()))
    for n in spalten:                 # Spalten, die die andere Version nicht kennt, bleiben
        if n not in daten:
            werte[n] = alt.get(n)
    con.execute(f'UPDATE "{t.name}" SET {", ".join(chr(34) + n + chr(34) + "=?" for n in werte)}, uid=? WHERE id=?',
                list(werte.values()) + [u, zeilen_id])
    for (quelle, feld), ziele in VERWEISE.items():
        if quelle != t.name or alt.get(feld) in (None, "") or werte.get(feld) in (None, "") or alt[feld] == werte[feld]:
            continue
        for ziel, zfeld in ziele:
            if ziel not in GETEILT_NAME:
                con.execute(f'UPDATE "{ziel}" SET "{zfeld}"=? WHERE "{zfeld}"=?', (werte[feld], alt[feld]))
        if (quelle, feld) == ("maschinen", "maschinen_id"):
            db._maschine_umbenannt(alt[feld], werte[feld])


def _feldweise(meine, lf, ff, b_zeit):
    """Zeile feldweise zusammenführen: je Feld gilt die jüngere Änderung (hier lf, bei den Kollegen ff = {Feld:
    (Zeitpunkt, Wert)}). Ohne Feldzeiten hier zählt für jedes Feld der Zeitpunkt der Zeile. Ergebnis: (Werte,
    Feldzeiten, Felder von den Kollegen)."""
    lf = lf or {f: [_hash(v), b_zeit] for f, v in meine.items()}
    werte = dict(meine)
    neu = {f: list(v) for f, v in lf.items()}
    geholt = []
    for f, (z, wert) in ff.items():
        lz = (lf.get(f) or [None, b_zeit if f in meine else ""])[1]
        if z > lz:
            geholt.append(f)
            neu[f] = [_hash(wert), z]
            if wert is None:
                werte.pop(f, None)
            else:
                werte[f] = wert
    return werte, neu, geholt


def zusammenfuehren(db, entfernt, seit=None, konflikte=None, felder_fremd=None, jetzt_=None):
    """Stammdaten und Einstellungen der anderen übernehmen, wo deren Änderung neuer ist. entfernt: {(Tabelle, uid):
    (zeit, daten)} – je Zeile die neueste Änderung aus allen fremden Dateien. felder_fremd: {(Tabelle, uid): {Feld:
    (Zeitpunkt, Wert)}} – je Feld die jüngste Änderung (Programme ab Phase 6); dann wird feldweise zusammengeführt:
    ändern zwei Mitarbeiter verschiedene Felder derselben Zeile, bleiben beide Änderungen. seit: Zeitpunkt des
    letzten Lesens; wurde dasselbe Feld (ohne Feldzeiten: dieselbe Zeile) seitdem hier und bei einem Kollegen
    verschieden geändert, kommt ein Eintrag in die Liste konflikte. jetzt_: Zeitpunkt für zusammengeführte Zeilen.
    Ergebnis: Anzahl übernommener Zeilen."""
    con = db.con
    b = basis(con)
    n = 0
    karten = {}
    felder_fremd = felder_fremd or {}
    fz = felder(con) if felder_fremd else {}
    lokal = lokale_zeilen(con) if felder_fremd else {}
    if seit and konflikte is not None:
        konflikte.extend(_konflikte_finden(con, entfernt, b, seit, felder_fremd, fz, lokal))
    erledigt = set()                # feldweise zusammengeführt
    if felder_fremd:
        jetzt_ = jetzt_ or jetzt(kuerzel(db), uhr_versatz(db))
        for (t, u), ff in felder_fremd.items():
            zeit, daten = entfernt.get((t, u)) or (None, None)
            meine = lokal.get((t, u))
            if daten is None or meine is None or t == EINST or t not in GETEILT_NAME or (t, u) not in b:
                continue
            if b[(t, u)][0] is None:
                continue                                    # hier gelöscht: zeilenweise wie bisher
            werte, neu, geholt = _feldweise(meine, fz.get((t, u)), ff, b[(t, u)][1])
            if not geholt:
                erledigt.add((t, u))                        # nichts Neueres bei den Kollegen
                continue
            if werte == meine:
                _felder_setzen(con, t, u, neu)
                erledigt.add((t, u))
                continue
            mapped = dict(werte)
            for feld, ziel in ID_VERWEISE.get(t, {}).items():
                if mapped.get(feld) is not None:
                    mapped[feld] = {uu: i for i, uu in _uid_karte(con, ziel).items()}.get(mapped[feld])
            if _schluessel_treffer(con, GETEILT_NAME[t], mapped, u) is not None:
                continue                                    # Schlüssel kollidiert: zeilenweise wie bisher
            try:
                _zeile_setzen(db, t, u, werte)
            except sqlite3.IntegrityError:
                continue
            # gleicht die Zeile jetzt der eines Kollegen, gilt dessen Zeitpunkt, sonst ist sie eine neue Fassung
            _basis_setzen(con, t, u, None, zeit if werte == daten else max(jetzt_, zeit, b[(t, u)][1]))
            _felder_setzen(con, t, u, neu)
            erledigt.add((t, u))
            karten.pop(t, None)
            n += 1

    def id_von(tabelle, u):
        if tabelle not in karten:
            karten[tabelle] = {uu: i for i, uu in _uid_karte(con, tabelle).items()}
        return karten[tabelle].get(u)

    # gemeinsame Einstellungen
    for (t, u), (zeit, daten) in entfernt.items():
        if t != EINST or u not in EINSTELLUNGEN_GETEILT or daten is None:
            continue
        if zeit > (b.get((t, u)) or (None, ""))[1]:
            wert = daten["wert"]
            if u in lernen.EINSTELLUNGEN_GETEILT:      # Gelerntes: je Eintrag mischen, eigenes bleibt
                r = con.execute("SELECT wert FROM einstellungen WHERE name=?", (u,)).fetchone()
                wert = lernen.mischen(u, r[0] if r else None, wert)
            con.execute(db_verbindung.EINSTELLUNG_SETZEN, (u, wert))
            _basis_setzen(con, t, u, _hash({"wert": daten["wert"]}), zeit)
            n += 1
    for t in GETEILT:
        eintraege = [(u, zeit, daten) for (tt, u), (zeit, daten) in entfernt.items() if tt == t.name
                     and zeit > (b.get((tt, u)) or (None, ""))[1] and (tt, u) not in erledigt]
        # erst Löschen, dann Ändern vorhandener Zeilen, dann neue: Umbenennungen machen Schlüssel frei
        eintraege.sort(key=lambda e: (e[2] is not None, id_von(t.name, e[0]) is None, e[0]))
        verweise = ID_VERWEISE.get(t.name, {})
        for u, zeit, daten in eintraege:
            hier = id_von(t.name, u)
            if daten is None:
                if hier is not None:
                    con.execute(f'DELETE FROM "{t.name}" WHERE id=?', (hier,))
                    karten.pop(t.name, None)
                _basis_setzen(con, t.name, u, None, zeit)
                n += 1
                continue
            werte = dict(daten)
            fehlt = False
            for feld, ziel in verweise.items():
                if werte.get(feld) is not None:
                    werte[feld] = id_von(ziel, werte[feld])
                    fehlt = fehlt or werte[feld] is None
            if fehlt:               # Zielzeile (Artikel) gelöscht: Zeile entfällt
                continue
            andere = _schluessel_treffer(con, t, werte, u)
            try:
                if andere is not None:
                    a_id, a_uid = andere
                    a_zeit = (b.get((t.name, a_uid)) or (None, ""))[1]
                    stein = max(zeit, a_zeit) + "~"
                    if a_uid < u:            # die vorhandene Zeile behält ihre Kennung, die fremde wird ein Grabstein
                        if hier is not None:
                            con.execute(f'DELETE FROM "{t.name}" WHERE id=?', (hier,))
                        if zeit > a_zeit:
                            _zeile_schreiben(db, t, a_id, werte, a_uid)
                            _basis_setzen(con, t.name, a_uid, None, zeit)
                        _basis_setzen(con, t.name, u, None, stein)
                    else:                    # die fremde Kennung gilt: vorhandene Zeile übernimmt sie
                        if hier is not None:
                            con.execute(f'DELETE FROM "{t.name}" WHERE id=?', (hier,))
                        if zeit >= a_zeit:
                            _zeile_schreiben(db, t, a_id, werte, u)
                            _basis_setzen(con, t.name, u, None, zeit)
                        else:
                            con.execute(f'UPDATE "{t.name}" SET uid=? WHERE id=?', (u, a_id))
                            _basis_setzen(con, t.name, u, None, a_zeit)
                        _basis_setzen(con, t.name, a_uid, None, stein)
                    karten.pop(t.name, None)
                else:
                    _zeile_schreiben(db, t, hier, werte, u)
                    if hier is None:
                        karten.pop(t.name, None)
                    _basis_setzen(con, t.name, u, None, zeit)
                n += 1
            except sqlite3.IntegrityError:
                continue            # Schlüssel doppelt (seltene Überschneidung): beim nächsten Abgleich wieder
    # Prüfsummen der übernommenen Zeilen nach dem Stand hier (eigene Spalten neuerer Versionen zählen mit); ganz
    # übernommene Zeilen bekommen die Feldzeiten der Kollegen (ohne die: jedes Feld den Zeitpunkt der Zeile)
    lokal = lokale_zeilen(con)
    for (t, u), (h, zeit) in basis(con).items():
        if h is None and (t, u) in lokal:
            _basis_setzen(con, t, u, _hash(lokal[(t, u)]), zeit)
            if t != EINST and (t, u) not in erledigt:
                ff = felder_fremd.get((t, u)) or {}
                # Feldzeit des Kollegen nur, wo hier auch sein Wert steht (bei gleichem Schlüssel kann die eigene
                # Zeile gewonnen haben: dann gilt für abweichende Felder der Zeitpunkt der Zeile)
                _felder_setzen(con, t, u, {f: [_hash(v), ff[f][0] if f in ff and _hash(ff[f][1]) == _hash(v)
                                               else zeit] for f, v in lokal[(t, u)].items()})
    return n


def lesen(db, modus=None):
    """Schritt 2: Dateien der anderen lesen, Stammdaten zusammenführen, fremde Angebote aktualisieren.
    modus: beim ersten Abgleich dieses Arbeitsplatzes UEBERNEHMEN (Stammdaten der anderen statt der eigenen) oder
    ZUSAMMENFUEHREN; ohne Angabe löst der erste Abgleich ErstAbgleich aus. Ergebnis: Bericht (dict)."""
    con, k = db.con, kuerzel(db)
    if not k:
        raise TeilenFehler("Kein Kürzel eingetragen.")
    dateien = andere_dateien(db)
    erstmals = not con.execute("SELECT 1 FROM teilen_basis LIMIT 1").fetchone()
    bericht = dict(mitarbeiter=[], stammdaten=0, angebote_neu=0, angebote_geaendert=0, angebote_weg=0, hinweise=[],
                   geaenderte_ids=[], entfernte_ids=[], uebernommen=[], anfragen=[], abgelehnt=[], konflikte=[],
                   notizen=[])
    gelesen = {}
    for k2, pfad in dateien.items():
        try:
            gelesen[k2] = Quelle(db, k2, pfad)
        except OSError as e:
            bericht["hinweise"].append(f"Datei von {k2} nicht lesbar: {e}")
    if erstmals and gelesen and modus is None:
        raise ErstAbgleich(sorted(gelesen))
    schema = db_verbindung.schema_version(con)
    with con:
        _herkunft(con, "abgleich")
        if erstmals and gelesen and modus == UEBERNEHMEN:
            for t in GETEILT:            # Zukaufartikel bleiben (Angebote verweisen über die ID), sie werden zusammengeführt
                if t.schluessel:
                    con.execute(f'DELETE FROM "{t.name}"')
        seit = None if erstmals else db.einstellung("teilen_lese_zeit")
        lese_zeit = jetzt(k, uhr_versatz(db))
        lokal0 = lokale_zeilen(con)
        erfassen(con, ("0000|" + k) if erstmals and gelesen else lese_zeit, lokal0)
        _verlauf_erfassen(con, k, lokal0, uhr_versatz(db))     # eigene Änderungen, bevor fremde dazukommen
        entfernt = {}
        felder_fremd = {}       # (Tabelle, uid) -> {Feld: (Zeitpunkt, Wert)} (feldweiser Abgleich, Phase 6)
        vorgaenge = {}          # Kürzel -> [Vorgang] aus den Dateien der anderen
        quittiert = {}          # Kürzel -> Kennungen der Vorgänge, die er erledigt hat
        bekannt = dict(db.einstellung("teilen_mitarbeiter") or {})
        angebote = {}
        for k2, quelle in gelesen.items():
            fc = quelle.verbinden()
            try:
                info = {n: json.loads(w) for n, w in fc.execute("SELECT name, wert FROM info")}
                bekannt[k2] = {n: info.get(n) for n in ("name", "email", "telefon", "stand", "version", "offen", "angebote",
                                                         "uhr_abweichung",
                                                         "rechner", "lizenz")}
                bericht["mitarbeiter"].append(k2)
                if int(info.get("format") or 0) > FORMAT or int(info.get("schema") or 0) > schema:
                    bericht["hinweise"].append(
                        f"{k2} arbeitet mit einer neueren Programmversion ({info.get('version')}): Stammdaten von "
                        f"{k2} werden erst nach dem Update dieses Programms übernommen.")
                else:
                    mit_feldern = "felder" in {r[1] for r in fc.execute("PRAGMA table_info(stammdaten)")}
                    for t, u, zeit, daten, fz in fc.execute(
                            f"SELECT tabelle, uid, zeit, daten, {'felder' if mit_feldern else 'NULL'} FROM stammdaten"):
                        daten = json.loads(daten) if daten is not None else None
                        if (t, u) not in entfernt or zeit > entfernt[(t, u)][0]:
                            entfernt[(t, u)] = (zeit, daten)
                        if fz and daten is not None:      # je Feld die jüngste Änderung aller Kollegen
                            ziel = felder_fremd.setdefault((t, u), {})
                            for f, z in json.loads(fz).items():
                                if f not in ziel or z > ziel[f][0]:
                                    ziel[f] = (z, daten.get(f))
                angebote[k2] = quelle.angebote()        # None: wird gerade geschrieben, beim nächsten Mal
                quittiert[k2] = set(info.get("erledigt") or ())
                bericht["verlauf"] = bericht.get("verlauf", 0) + verlauf.aus_datei(con, fc, k2)
                if fc.execute("SELECT 1 FROM sqlite_master WHERE name='vorgaenge'").fetchone():
                    cur = fc.execute("SELECT id, art, nummer, an, zeit, notiz, bezug, CASE WHEN art=? THEN inhalt END "
                                     "AS extra FROM vorgaenge", (NOTIZ,))
                    namen = [d[0] for d in cur.description]
                    vorgaenge[k2] = [dict(zip(namen, r), von=k2) for r in cur]
                else:
                    vorgaenge[k2] = []
            except (sqlite3.DatabaseError, ValueError) as e:
                bericht["hinweise"].append(f"Datei von {k2} nicht lesbar: {e}")
            finally:
                fc.close()
        from . import admin_schutz          # Admin-Vorgaben: geschützte Werte kommen nur aus dem Paket des Admins
        paket = admin_schutz.paket_lesen(db)
        if paket and paket.get("hinweis"):
            bericht["hinweise"].append(paket["hinweis"])
        entfernt = admin_schutz.ausfiltern(entfernt, paket, db)
        bericht["stammdaten"] = zusammenfuehren(db, entfernt, seit, bericht["konflikte"], felder_fremd, lese_zeit)
        _konflikte_merken(db, bericht["konflikte"])
        w_ = weg(db)
        for k3 in [k3 for k3 in bekannt if k3 not in dateien and k3 != k]:
            if w_.archiviert(k3):           # ausgeschieden (Paket C): nicht mehr unter den Kollegen
                bekannt.pop(k3)
        db._einstellung_schreiben("teilen_mitarbeiter", bekannt)
        karte = _uid_karte(con, "zukauf_artikel")
        karte_id = {u: i for i, u in karte.items()}
        unterwegs = _vorgaenge_lesen(db, gelesen, vorgaenge, angebote, bericht, karte_id, quittiert)
        for k2, liste in angebote.items():
            if liste is None:
                continue
            quelle = gelesen[k2]
            hier = {r[1]: (r[0], r[2]) for r in con.execute("SELECT id, nummer, fremd FROM angebote")}
            fremd_stand = dict(con.execute("SELECT id, fremd_stand FROM angebote WHERE fremd=?", (k2,)).fetchall())
            for nummer, h in liste.items():
                a = hier.get(nummer)
                if a is not None and a[1] not in (None, k2):
                    if a[1] in angebote and angebote[a[1]] is None:
                        continue            # Daten des bisherigen Bearbeiters gerade unvollständig: nächstes Mal
                    if nummer not in (angebote.get(a[1]) or {}):
                        a = (a[0], k2)      # beim bisherigen Bearbeiter nicht mehr: übergeben, jetzt von k2
                if a is not None and a[1] != k2:
                    bericht["hinweise"].append(f"Angebot {nummer} von {k2} nicht übernommen: doppelte "
                                               "Angebotsnummer, die Nummer gibt es hier schon. Bitte bei einem "
                                               "der beiden Angebote die Nummer ändern.")
                    continue
                if a is not None and fremd_stand.get(a[0]) == h:
                    continue            # unverändert (Stand des letzten Lesens), ohne den Inhalt zu vergleichen
                if a is not None and _hash(angebot_inhalt(con, a[0], karte)[0]) == h:
                    con.execute("UPDATE angebote SET fremd=?, fremd_stand=? WHERE id=?", (k2, h, a[0]))
                    continue
                inhalt, netze = quelle.inhalt(nummer)
                i = angebot_einsetzen(con, inhalt, netze, k2, h, a[0] if a else None, karte_id)
                bericht["angebote_geaendert" if a else "angebote_neu"] += 1
                bericht["geaenderte_ids"].append(i)
            for nummer, (i, fremd) in hier.items():
                if fremd == k2 and nummer not in liste and nummer not in unterwegs:
                    con.execute("DELETE FROM angebote WHERE id=?", (i,))
                    bericht["angebote_weg"] += 1
                    bericht["entfernte_ids"].append(i)
        db._einstellung_schreiben("teilen_gelesen", datetime.datetime.now().isoformat(timespec="seconds"))
        db._einstellung_schreiben("teilen_lese_zeit", lese_zeit)
        _herkunft(con, None)
    with con:
        _herkunft(con, "abgleich")          # Admin-Vorgaben kommen vom Admin, nicht von hier
        bericht["admin_vorgaben"] = admin_schutz.nach_lesen(db, paket)
        _herkunft(con, None)
    with con:                               # Änderungen der Kollegen still in den Stand des Verlaufs
        ids = list(bericht["geaenderte_ids"]) + [u["id"] for u in bericht["uebernommen"] if u.get("id")]
        verlauf.angleichen(con, lokale_zeilen(con) if bericht["stammdaten"] or bericht["admin_vorgaben"] else None,
                           ids)
    try:                                    # Aufträge der Kollegen (Ereignisse, auftraege.py)
        from . import auftraege
        bericht["auftraege"] = auftraege.ordner_lesen(db)
        ungemeldet = auftraege.konflikte_ungemeldet(db)     # auch nach Neuaufbau ohne neue Ereignisse (Codex #780)
        if bericht["auftraege"] or ungemeldet:      # C-2026-001 F-2: Konflikt sofort melden (beide Plätze sehen ihn)
            for x in (auftraege.konflikte(db) if bericht["auftraege"] else ungemeldet):
                bericht["hinweise"].append(f"Auftrag {x['nummer']}: Angebot {x['angebot_nummer']} ist schon im "
                                           f"Auftrag {x['gewinner_nummer'] or '?'} (Kollege), bitte klären.")
    except Exception as e:
        bericht["hinweise"].append(f"Aufträge der Kollegen nicht lesbar: {e}")
    try:                                    # Rahmenaufträge der Kollegen (rahmenauftrag.py)
        from . import rahmenauftrag
        bericht["rahmenauftraege"] = rahmenauftrag.ordner_lesen(db)
    except Exception as e:
        bericht["hinweise"].append(f"Rahmenaufträge der Kollegen nicht lesbar: {e}")
    return bericht


def _verlauf_erfassen(con, k, lokal, versatz=0):
    """Eigene Änderungen in den Änderungsverlauf (Paket D): Stammdaten und die seit dem letzten Schreiben geänderten
    eigenen Angebote."""
    ids = [r[0] for r in con.execute(f"SELECT g.angebot_id FROM {GEAENDERT} g JOIN angebote a ON a.id = g.angebot_id "
                                     "WHERE a.fremd IS NULL")]
    return verlauf.erfassen(con, k, lokal, ids, versatz)


def abgleichen(db, modus=None, uebernehmen=False):
    """Knopf Abgleichen: lesen, dann schreiben. Ergebnis: Bericht von lesen plus 'eigene' (Anzahl geteilter Angebote)."""
    bericht = lesen(db, modus)
    bericht["eigene"] = schreiben(db, uebernehmen)
    return bericht


def bericht_text(b):
    """Kurzer Text für die Statuszeile."""
    teile = []
    if b.get("mitarbeiter"):
        teile.append("Abgeglichen mit " + ", ".join(b["mitarbeiter"]))
    else:
        teile.append("Noch keine Dateien anderer Mitarbeiter im gemeinsamen Ordner")
    neu, geaendert, weg = b.get("angebote_neu", 0), b.get("angebote_geaendert", 0), b.get("angebote_weg", 0)
    if neu or geaendert or weg:
        teile.append(f"Angebote: {neu} neu, {geaendert} geändert, {weg} entfernt")
    if b.get("stammdaten"):
        teile.append(f"{b['stammdaten']} Stammdaten übernommen")
    if b.get("uebernommen"):
        teile.append("übernommen: " + ", ".join(f"{u['nummer']} von {u['von']}" for u in b["uebernommen"]))
    if b.get("admin_vorgaben"):
        teile.append("Admin-Vorgaben übernommen")
    if b.get("notizen"):
        teile.append(f"{len(b['notizen'])} Notiz(en) von Kollegen")
    if b.get("konflikte"):
        teile.append(f"{len(b['konflikte'])} Konflikte (Zusammenarbeit → Abgleich-Konflikte …)")
    if b.get("nummern"):
        teile.append("endgültige Nummer: " + ", ".join(f"{a} → {n}" for a, n in b["nummern"]))
    if "eigene" in b:
        teile.append(f"{b['eigene']} eigene Angebote geteilt")
    return "; ".join(teile) + "."


# ------------------------------------------------------------------ Konflikte (Schritt 4)
def _wer(zeit):
    return str(zeit or "").rpartition("|")[2]


def _bezeichnung(tabelle, daten):
    """Lesbarer Name einer Zeile: Reiter und Schlüssel (z. B. „Kunden 10042 Muster GmbH“)."""
    t = GETEILT_NAME.get(tabelle)
    if t is None:
        return tabelle
    d = daten or {}
    teile = [str(d.get(s)) for s in t.schluessel if d.get(s) not in (None, "")]
    for name in ("name", "bezeichnung", "kunde"):
        if d.get(name) not in (None, "") and str(d[name]) not in teile:
            teile.append(str(d[name]))
            break
    return f"{t.titel}: {' '.join(teile)}" if teile else t.titel


def _feld_konflikt(t, u, daten, meine, lf, ff, b_zeit, seit):
    """Konflikt im feldweisen Abgleich: dieselben Felder seit seit hier und bei einem Kollegen verschieden geändert.
    Es gilt je Feld die jüngere Änderung; verloren = Zeile mit den unterlegenen Werten dieser Felder. None: kein
    Konflikt (verschiedene Felder geändert: beides bleibt)."""
    lf = lf or {f: [_hash(v), b_zeit] for f, v in meine.items()}
    werte, _neu, _g = _feldweise(meine, lf, ff, b_zeit)
    streit, verloren, fremd_gewinnt = [], dict(werte), False
    for f, (z, wert) in ff.items():
        lz = (lf.get(f) or [None, ""])[1]
        if z <= seit or lz <= seit or z == lz or _hash(wert) == _hash(meine.get(f)):
            continue
        streit.append(f)
        fremd_gewinnt = fremd_gewinnt or z > lz
        alt = meine.get(f) if z > lz else wert
        if alt is None:
            verloren.pop(f, None)
        else:
            verloren[f] = alt
    if not streit:
        return None
    zeiten = [ff[f][0] for f in streit]
    hier = max((lf.get(f) or [None, ""])[1] for f in streit)
    return dict(id=uuid.uuid4().hex, zeit=datetime.datetime.now().isoformat(timespec="seconds"), tabelle=t, uid=u,
                text=_bezeichnung(t, daten or meine), felder=sorted(streit),
                gewinner=_wer(max(zeiten)) if fremd_gewinnt else _wer(hier),
                verlierer=_wer(hier) if fremd_gewinnt else _wer(max(zeiten)),
                verloren=verloren, gewonnen=werte, erledigt=False)


def _konflikte_finden(con, entfernt, b, seit, felder_fremd=None, fz=None, lokal_=None):
    """Zeilen, die seit dem letzten Lesen (seit) hier und bei einem Kollegen verschieden geändert wurden. Es gewinnt
    die jüngere Änderung wie bisher; der Eintrag hält die verlorene Fassung zum Wiederherstellen fest. Mit Feldzeiten
    (felder_fremd, fz) zählt nur dasselbe Feld."""
    from .stammdaten import EINSTELLUNG
    lokal = lokal_ or None
    out = []
    for (t, u), (zeit, daten) in entfernt.items():
        hier = b.get((t, u))
        if hier is None:
            continue
        ff = (felder_fremd or {}).get((t, u))
        if ff and daten is not None and t != EINST and hier[0] is not None:
            if lokal is None:
                lokal = lokale_zeilen(con)
            if (t, u) in lokal:
                k = _feld_konflikt(t, u, daten, lokal[(t, u)], (fz or {}).get((t, u)), ff, hier[1], seit)
                if k:
                    out.append(k)
                continue
        if zeit <= seit or hier[1] <= seit or zeit == hier[1]:
            continue
        if _hash(daten) == hier[0] or (t == EINST and (u not in EINSTELLUNGEN_GETEILT
                                                       or u in lernen.EINSTELLUNGEN_GETEILT)):   # gemischt
            continue
        if lokal is None:
            lokal = lokale_zeilen(con)
        meine = lokal.get((t, u))
        if meine == daten:
            continue
        fremd_gewinnt = zeit > hier[1]
        if t == EINST:
            e = EINSTELLUNG.get(u)
            text = "Einstellung: " + (e.titel if e else u)
        else:
            text = _bezeichnung(t, daten or meine)
        out.append(dict(id=uuid.uuid4().hex, zeit=datetime.datetime.now().isoformat(timespec="seconds"), tabelle=t,
                        uid=u, text=text, gewinner=_wer(zeit) if fremd_gewinnt else _wer(hier[1]),
                        verlierer=_wer(hier[1]) if fremd_gewinnt else _wer(zeit),
                        verloren=meine if fremd_gewinnt else daten, gewonnen=daten if fremd_gewinnt else meine,
                        erledigt=False))
    return out


def _konflikte_merken(db, neu):
    if neu:
        alle = list(neu) + list(db.einstellung(KONFLIKTE) or [])
        db._einstellung_schreiben(KONFLIKTE, alle[:KONFLIKTE_MAX])


def konflikte(db, offen_nur=False):
    """Gemerkte Konflikte, neueste zuerst (offen_nur: nur nicht erledigte)."""
    return [k for k in (db.einstellung(KONFLIKTE) or []) if not (offen_nur and k.get("erledigt"))]


def konflikt_erledigt(db, kid, wiederherstellen=False):
    """Konflikt als erledigt markieren; wiederherstellen: die verlorene Fassung hier eintragen (geht beim nächsten
    Abgleich als neueste Änderung an alle). Ergebnis: True, wenn gefunden."""
    alle = list(db.einstellung(KONFLIKTE) or [])
    k = next((x for x in alle if x.get("id") == kid), None)
    if k is None:
        return False
    with db.con:
        if wiederherstellen:
            _zeile_setzen(db, k["tabelle"], k["uid"], k.get("verloren"))
        k["erledigt"] = True
        k["wiederhergestellt"] = bool(wiederherstellen)
        db._einstellung_schreiben(KONFLIKTE, alle)
    return True


def _zeile_setzen(db, tabelle, u, daten):
    """Werte einer geteilten Zeile (Form wie in der Datei: Verweise als Kennung) hier eintragen; None = löschen."""
    con = db.con
    if tabelle == EINST:
        if daten is not None:
            con.execute(db_verbindung.EINSTELLUNG_SETZEN, (u, daten["wert"]))
        return
    t = GETEILT_NAME.get(tabelle)
    if t is None:
        return
    hier = {uu: i for i, uu in _uid_karte(con, tabelle).items()}.get(u)
    if daten is None:
        if hier is not None:
            con.execute(f'DELETE FROM "{tabelle}" WHERE id=?', (hier,))
        return
    werte = dict(daten)
    for feld, ziel in ID_VERWEISE.get(tabelle, {}).items():
        if werte.get(feld) is not None:
            werte[feld] = {uu: i for i, uu in _uid_karte(con, ziel).items()}.get(werte[feld])
    _zeile_schreiben(db, t, hier, werte, u)


# ------------------------------------------------------------------ Wer arbeitet woran, Übergabe, Anfrage (2, 3)
def offen_bei(db, nummer, jetzt_=None):
    """Hat ein Kollege das Angebot gerade geöffnet? (Kürzel, seit) oder None. Gilt nur, solange seine Datei frisch ist
    (FRISCH_MIN nach seinem letzten Schreiben; das Programm schreibt bei geöffneten Angeboten regelmäßig)."""
    return kollegen_offen(db, jetzt_).get(nummer) if nummer else None


def kollegen_offen(db, jetzt_=None):
    """{Nummer: (Kürzel, seit)} der Angebote, die Kollegen gerade geöffnet haben. Mit Lebenszeichen (ab 0.9.219)
    gilt nur dessen Stand (höchstens ONLINE_S alt), sonst die Hauptdatei (FRISCH_MIN nach dem letzten Schreiben)."""
    if server(db):          # Serverbetrieb: Reservierungen der Kollegen (wer bearbeitet welches Angebot)
        from . import server_mehrplatz
        out = {}
        for d in server_mehrplatz.angebote_in_bearbeitung(db).values():
            if d.get("titel"):
                out.setdefault(d["titel"], (d["kuerzel"], d["seit"]))
        return out
    jetzt_ = jetzt_ or datetime.datetime.now()
    ich = kuerzel(db)
    out = {}
    puls = lebenszeichen(db)
    for k, m in (db.einstellung("teilen_mitarbeiter") or {}).items():
        if k == ich:
            continue
        if k in puls:
            if puls[k]["online"]:
                for nummer, seit in (puls[k].get("offen") or {}).items():
                    out.setdefault(nummer, (k, seit))
            continue
        if not m.get("offen"):
            continue
        try:
            stand = datetime.datetime.fromisoformat(m.get("stand") or "")
        except ValueError:
            continue
        if jetzt_ - stand <= datetime.timedelta(minutes=FRISCH_MIN):
            for nummer, seit in m["offen"].items():
                out.setdefault(nummer, (k, seit))
    return out


# ------------------------------------------------------------------ Lebenszeichen (Paket B, 31.10.2026)
ONLINE_DATEI = "online.json"    # je Mitarbeiter-Ordner: wer ist da, welche Angebote sind gerade offen
ONLINE = "_teilen_online"       # nur im Speicher (an der Datenbank): {Kürzel: online.json der Kollegen, gelesen};
                                # nicht in der Datendatei, sonst gälte jedes gelesene Lebenszeichen als Änderung
PULS_S = 30                     # so oft schreibt das Programm sein Lebenszeichen
ONLINE_S = 120                  # so lange gilt ein Kollege nach seinem letzten Lebenszeichen als da


def _utc(versatz=0):
    return datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=versatz or 0)


def lebenszeichen_schreiben(db, offen=None, ende=False):
    """Eigenes Lebenszeichen in den gemeinsamen Ordner (klein, atomar): Zeit (Ordner-Uhr), geöffnete eigene
    Angebote, Version. ende: Programm wird beendet (dann gleich „nicht mehr da“). Nur, wenn der eigene Ordner schon
    diesem Arbeitsplatz gehört (nach dem ersten Abgleich). Ergebnis: True = geschrieben."""
    k, w = kuerzel(db), weg(db)
    if not k or w is None or not w.erreichbar():
        return False
    haupt = w.haupt(k)
    if haupt is None or haupt.name != HAUPT:
        return False
    if (info_lesen(haupt) or {}).get("installation") not in (None, installation(db)):
        return False
    if offen is not None:
        setattr(db, OFFEN_ZULETZT, dict(offen))      # für zeile_merken (ohne Fenster)
    jetzt_ = _utc(uhr_versatz(db))
    daten = dict(kuerzel=k, name=db.einstellung("benutzer_name") or "", installation=installation(db),
                 rechner=socket.gethostname(), version=VERSION, zeit=jetzt_.isoformat(timespec="seconds"),
                 offen=dict(offen or {}), ende=bool(ende), zeilen={} if ende else _zeilen_frisch(db, jetzt_))
    w.datei_schreiben(json.dumps(daten, ensure_ascii=False).encode("utf-8"), ordner_name(k), ONLINE_DATEI)
    return True


def lebenszeichen_lesen(db):
    """Lebenszeichen der Kollegen lesen und merken (teilen_online). Ergebnis: {Kürzel: dict} wie lebenszeichen."""
    k, w = kuerzel(db), weg(db)
    if w is None or not w.erreichbar():
        return {}
    alle = {}
    for k2, haupt in w.mitarbeiter(k, kuerzel_sauber).items():
        if haupt.name != HAUPT:
            continue
        roh = w.datei_lesen(ordner_name(k2), ONLINE_DATEI)
        if roh is None:
            continue
        try:
            d = json.loads(roh.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        if isinstance(d, dict):
            alle[k2] = {n: d.get(n) for n in ("name", "rechner", "version", "zeit", "offen", "ende", "zeilen")}
    setattr(db, ONLINE, alle)
    setattr(db, ONLINE_GELESEN, datetime.datetime.now().timestamp())
    return lebenszeichen(db)


# ------------------------------------------------------------------ Weiche Sperre für Stammdaten-Zeilen (Paket E1)
ZEILEN = "_teilen_zeilen"       # nur im Speicher: {"Tabelle|Kennung": Zeit (Ordner-Uhr)} selbst geänderte Zeilen
ZEILE_S = 120                   # so lange gilt eine Zeile nach der letzten Änderung als „wird gerade geändert“
OFFEN_ZULETZT = "_teilen_offen"     # zuletzt gemeldete geöffnete Angebote (für das Lebenszeichen ohne Fenster)
ONLINE_GELESEN = "_teilen_online_gelesen"
FRISCH_LESEN_S = 5              # Lebenszeichen vor einer Stammdaten-Änderung höchstens so alt, sonst neu lesen


def _zeit_utc(text):
    try:
        t = datetime.datetime.fromisoformat(str(text or ""))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


def _zeilen_frisch(db, jetzt_):
    out = {}
    for schl, zeit in (getattr(db, ZEILEN, None) or {}).items():
        t = _zeit_utc(zeit)
        if t is not None and (jetzt_ - t).total_seconds() <= ZEILE_S:
            out[schl] = zeit
    setattr(db, ZEILEN, out)
    return out


def zeile_merken(db, tabelle, uid):
    """Diese Stammdaten-Zeile wurde hier gerade geändert: gleich ins Lebenszeichen, damit ein Kollege, der dieselbe
    Zeile ändern will, gefragt wird (weiche Sperre, Frage 2a). Ergebnis: True = Lebenszeichen geschrieben."""
    if not uid or not mehrplatz(db) or not kuerzel(db):
        return False
    m = dict(getattr(db, ZEILEN, None) or {})
    m[f"{tabelle}|{uid}"] = _utc(uhr_versatz(db)).isoformat(timespec="seconds")
    setattr(db, ZEILEN, m)
    if server(db):
        from . import server_mehrplatz
        try:
            return server_mehrplatz.puls(db, getattr(db, OFFEN_ZULETZT, None),
                                         _zeilen_frisch(db, _utc(uhr_versatz(db)))) is not None
        except (db_verbindung.DbFehler, OSError):
            return False
    try:
        return lebenszeichen_schreiben(db, getattr(db, OFFEN_ZULETZT, None))
    except (TeilenFehler, OSError):
        return False


def zeile_bei_kollegen(db, tabelle, uid, jetzt_=None):
    """(Kürzel, Sekunden) wenn ein Kollege diese Stammdaten-Zeile in den letzten ZEILE_S Sekunden geändert hat und
    noch da ist, sonst None. Liest die Lebenszeichen neu, wenn sie älter als FRISCH_LESEN_S sind."""
    if not uid or not mehrplatz(db):
        return None
    if jetzt_ is None and datetime.datetime.now().timestamp() - (getattr(db, ONLINE_GELESEN, 0) or 0) > FRISCH_LESEN_S:
        try:
            lebenszeichen_lesen(db)
        except (TeilenFehler, OSError):
            pass
    jetzt_ = jetzt_ or _utc(uhr_versatz(db))
    treffer = None
    for k2, d in (lebenszeichen(db) if server(db) else lebenszeichen(db, jetzt_)).items():
        if not d.get("online"):
            continue
        t = _zeit_utc((d.get("zeilen") or {}).get(f"{tabelle}|{uid}"))
        if t is None:
            continue
        vor = max(0.0, (jetzt_ - t).total_seconds())
        if vor <= ZEILE_S and (treffer is None or vor < treffer[1]):
            treffer = (k2, vor)
    return treffer


def lebenszeichen(db, jetzt_=None):
    """{Kürzel: {name, rechner, version, zeit, offen, online, vor_s}} aus den zuletzt gelesenen Lebenszeichen.
    online: höchstens ONLINE_S alt (gegen die Ordner-Uhr) und nicht beendet; vor_s: Alter in Sekunden.
    Serverbetrieb: die Anwesenheit am Server (ohne den eigenen Platz), mit der Serveruhr gerechnet."""
    if server(db) and jetzt_ is None:
        from . import server_mehrplatz
        try:
            alle = server_mehrplatz.anwesende(db)
        except (db_verbindung.DbFehler, OSError):
            return {}
        setattr(db, ONLINE_GELESEN, datetime.datetime.now().timestamp())
        return {k: d for k, d in alle.items() if not (k == db.server.kuerzel and d["plaetze"] == [db.server.platz])}
    jetzt_ = jetzt_ or _utc(uhr_versatz(db))
    out = {}
    for k2, d in (getattr(db, ONLINE, None) or {}).items():
        try:
            zeit = datetime.datetime.fromisoformat(d.get("zeit") or "")
        except ValueError:
            continue
        if zeit.tzinfo is None:
            zeit = zeit.replace(tzinfo=datetime.timezone.utc)
        vor = (jetzt_ - zeit).total_seconds()
        out[k2] = dict(d, vor_s=vor, online=not d.get("ende") and vor <= ONLINE_S)
    return out


def zuletzt_text(sekunden):
    """„gerade eben“, „vor 5 min“, „vor 3 h“, „vor 2 Tagen“."""
    s = max(0, int(sekunden or 0))
    if s < 90:
        return "gerade eben"
    if s < 3600:
        return f"vor {s // 60} min"
    if s < 2 * 86400:
        return f"vor {s // 3600} h"
    return f"vor {s // 86400} Tagen"


def offene_vorgaenge(db):
    """{Kürzel: Anzahl} eigener Vorgänge (Übergabe, Anfrage, Notiz), die der Kollege noch nicht umgesetzt hat."""
    out = {}
    for v in _vorgaenge(db).values():
        if v.get("an"):
            out[v["an"]] = out.get(v["an"], 0) + 1
    return out


# ------------------------------------------------------------------ Ausgeschiedene Mitarbeiter (Paket C, 31.10.2026)
def angebote_von(db, k2):
    """Angebote des Kollegen k2 hier (fremde Kopien): [dict(id, nummer, kunde, datum)], neueste zuerst."""
    cur = db.con.execute("SELECT id, nummer, kunde, datum FROM angebote WHERE fremd=? ORDER BY datum DESC, nummer DESC",
                         (k2,))
    return [dict(id=r[0], nummer=r[1], kunde=r[2] or "", datum=r[3] or "") for r in cur]


def ausgeschieden(db, k2, zuordnung, ich_admin=None):
    """Mitarbeiter k2 ist ausgeschieden: seine Angebote übernehmen und seinen Ordner archivieren (nur Admin).
    zuordnung: {Angebots-ID: neuer Bearbeiter (Kürzel)}; das eigene Kürzel übernimmt hier gleich, ein Kollege
    bekommt das Angebot als Übergabe (beim nächsten Abgleich). Angebote ohne Eintrag übernimmt der Admin selbst.
    Reihenfolge: erst den Ordner archivieren (sonst gäbe es die Nummern zweimal), dann übernehmen, dann ablegen.
    Ergebnis: dict(uebernommen, uebergeben, archiv)."""
    from . import admin_schutz
    k, w = kuerzel(db), _weg_pruefen(db)
    k2 = kuerzel_sauber(k2)
    if not (admin_schutz.ist_admin(db) if ich_admin is None else ich_admin):
        raise TeilenFehler("Nur der Admin kann einen Mitarbeiter als ausgeschieden austragen.")
    if not k2 or k2 == k:
        raise TeilenFehler("Bitte einen Kollegen wählen.")
    if w.haupt(k2) is None:
        raise TeilenFehler(f"Im gemeinsamen Ordner gibt es keine Daten von {k2}.")
    ids = [a["id"] for a in angebote_von(db, k2)]
    stempel = datetime.datetime.now().strftime("%Y%m%d-%H%M")
    try:
        archiv = w.archivieren(k2, stempel)
    except OSError as e:
        raise TeilenFehler(f"Der Ordner von {k2} ließ sich nicht archivieren:\n{e}") from e
    uebernommen, uebergeben_ = 0, 0
    with db.con:
        for i in ids:
            db.con.execute("UPDATE angebote SET fremd=NULL, fremd_stand=NULL, bearbeiter=? WHERE id=? AND fremd=?",
                           (k, i, k2))
            uebernommen += 1
    for i in ids:
        neu = kuerzel_sauber(zuordnung.get(i) or k)
        if neu != k:
            try:
                uebergeben(db, i, neu, notiz=f"von {k2} (ausgeschieden)")
                uebergeben_ += 1
            except TeilenFehler:
                pass                    # z. B. vorläufige Nummer: bleibt beim Admin, er kann es später übergeben
    bekannt = dict(db.einstellung("teilen_mitarbeiter") or {})
    bekannt.pop(k2, None)
    db.einstellung_setzen("teilen_mitarbeiter", bekannt)
    schreiben(db)
    return dict(uebernommen=uebernommen - uebergeben_, uebergeben=uebergeben_, archiv=archiv)


# ------------------------------------------------------------------ Lizenzen der Plätze (Paket C, 31.10.2026)
AKTIV_TAGE = 30


def lizenz_hinweise(db, jetzt_=None):
    """Hinweise zu den Lizenzen der aktiven Plätze (letzter Abgleich in den letzten AKTIV_TAGE Tagen): ohne gültige
    Lizenz; dieselbe Lizenz an mehreren Kürzeln. Jede Lizenz gilt für einen Rechner. [Text …]"""
    from . import admin_schutz
    jetzt_ = jetzt_ or datetime.datetime.now()
    ich = kuerzel(db)
    out, je_lizenz = [], {}
    for k2, m in sorted(mitarbeiter(db).items()):
        info = (db.einstellung(admin_schutz.LIZENZ_INFO) or {}) if k2 == ich else dict(m.get("lizenz") or {})
        if k2 != ich:
            try:
                stand = datetime.datetime.fromisoformat(m.get("stand") or "")
            except ValueError:
                continue
            if (jetzt_ - stand).days >= AKTIV_TAGE:
                continue
        if not info:
            continue                    # Platz mit älterem Programm: meldet seine Lizenz nicht
        if not admin_schutz.lizenz_gueltig(info):
            text, _ = admin_schutz.lizenz_text(info)
            out.append(f"{k2} arbeitet ohne gültige Lizenz ({text})")
        if info.get("lizenz_id") and info.get("art") != "hauptadmin":   # Hauptadmin gilt auf allen eigenen Rechnern
            je_lizenz.setdefault(info["lizenz_id"], []).append(k2)
    for lid, wer in sorted(je_lizenz.items()):
        if len(wer) > 1:
            out.append(f"{' und '.join(wer)} nutzen dieselbe Lizenz ({lid})")
    return out


def _vorgaenge(db):
    return dict(db.einstellung(VORGAENGE) or {})


def _vorgang_neu(db, **werte):
    v = _vorgaenge(db)
    i = uuid.uuid4().hex
    v[i] = dict(werte, zeit=datetime.datetime.now().isoformat(timespec="seconds"))
    db._einstellung_schreiben(VORGAENGE, v)
    return i


def vorgang_offen(db, nummer, art):
    """Eigener noch nicht umgesetzter Vorgang (Übergabe oder Anfrage) zu einer Nummer: dict mit id oder None."""
    if server(db):
        return _sz().vorgang_offen(db, nummer, art)
    for i, v in _vorgaenge(db).items():
        if v.get("nummer") == nummer and v.get("art") == art:
            return dict(v, id=i)
    return None


def kollegen(db, bearbeiten=False):
    """{Kürzel: Name} der anderen Mitarbeiter (aus dem letzten Lesen; im Serverbetrieb: die Logins am Server,
    bearbeiten: nur wer Angebote ändern darf)."""
    if server(db):
        return _sz().kollegen(db, bearbeiten)
    ich = kuerzel(db)
    return {k: (m or {}).get("name") or "" for k, m in sorted((db.einstellung("teilen_mitarbeiter") or {}).items())
            if k != ich}


def uebergeben(db, angebot_id, an, notiz="", bezug=None):
    """Eigenes Angebot an den Kollegen an übergeben: hier gleich nur noch zum Ansehen (fremd = an), der Kollege
    übernimmt es beim nächsten Abgleich als eigenes. bezug: beantwortete Anfrage. Ergebnis: Kennung des Vorgangs.
    Serverbetrieb: der Kollege ist sofort der Bearbeiter (server_zusammenarbeit)."""
    if server(db):
        return _sz().uebergeben(db, angebot_id, an, notiz, bezug)
    from . import nummern
    a = db.angebot(angebot_id) or {}
    an = kuerzel_sauber(an)
    if not a:
        raise TeilenFehler("Das Angebot gibt es nicht mehr.")
    if a.get("fremd"):
        raise TeilenFehler(f"Angebot {a['nummer']} gehört {a['fremd']}: übergeben kann nur der Bearbeiter.")
    if not an or an == kuerzel(db):
        raise TeilenFehler("Bitte einen Kollegen wählen.")
    if nummern.vorlaeufig(a.get("nummer")):
        raise TeilenFehler(f"Angebot {a['nummer']} hat noch eine vorläufige Nummer. Erst abgleichen, wenn der "
                           "gemeinsame Ordner erreichbar ist, dann übergeben.")
    with db.con:
        db.con.execute("UPDATE angebote SET fremd=?, fremd_stand=NULL, bearbeiter=? WHERE id=?", (an, an, angebot_id))
        return _vorgang_neu(db, art=UEBERGABE, nummer=a["nummer"], an=an, notiz=notiz or "", bezug=bezug)


def zuruecknehmen(db, angebot_id):
    """Übergabe, die der Kollege noch nicht übernommen hat, zurücknehmen: das Angebot ist wieder eigenes.
    Ergebnis: True, wenn eine offene Übergabe zurückgenommen wurde."""
    if server(db):          # am Server gilt die Übergabe sofort: zurückgeben kann der Kollege
        return False
    a = db.angebot(angebot_id) or {}
    v = vorgang_offen(db, a.get("nummer"), UEBERGABE)
    if v is None or a.get("fremd") != v.get("an"):
        return False
    with db.con:
        db.con.execute("UPDATE angebote SET fremd=NULL, fremd_stand=NULL, bearbeiter=? WHERE id=?",
                       (kuerzel(db), angebot_id))
        alle = _vorgaenge(db)
        alle.pop(v["id"], None)
        db._einstellung_schreiben(VORGAENGE, alle)
    return True


def anfragen(db, angebot_id, notiz=""):
    """Angebot eines Kollegen übernehmen wollen: Anfrage an den Bearbeiter (der wird beim Abgleich gefragt).
    Ergebnis: Kennung der Anfrage (eine schon offene bleibt)."""
    if server(db):
        return _sz().anfragen(db, angebot_id, notiz)
    a = db.angebot(angebot_id) or {}
    if not a.get("fremd"):
        raise TeilenFehler("Das Angebot gehört schon Ihnen.")
    offen = vorgang_offen(db, a["nummer"], ANFRAGE)
    if offen:
        return offen["id"]
    with db.con:
        return _vorgang_neu(db, art=ANFRAGE, nummer=a["nummer"], an=a["fremd"], notiz=notiz or "")


def beantworten(db, anfrage, ja, notiz=""):
    """Anfrage eines Kollegen (aus bericht['anfragen']) beantworten: ja = Angebot übergeben, sonst ablehnen."""
    if server(db):
        return _sz().beantworten(db, anfrage, ja, notiz)
    if ja:
        i = uebergeben(db, anfrage["angebot_id"], anfrage["von"], notiz or "auf Ihre Anfrage", bezug=anfrage["id"])
    else:
        with db.con:
            i = _vorgang_neu(db, art=ABGELEHNT, nummer=anfrage["nummer"], an=anfrage["von"], notiz=notiz or "",
                             bezug=anfrage["id"])
    with db.con:
        _erledigt(db, anfrage["id"], anfrage["von"])
    return i


def _erledigt(db, vid, von):
    e = dict(db.einstellung(ERLEDIGT) or {})
    e[vid] = von
    db._einstellung_schreiben(ERLEDIGT, e)


def _vorgaenge_schreiben(db, sc, karte):
    """Eigene offene Vorgänge in die geteilte Datei (Übergaben mit Inhalt und Netzen). Ergebnis: Nummern der
    übergebenen Angebote (deren Netze bleiben in der Datei)."""
    sc.execute("DELETE FROM vorgaenge")
    nummern_ = set()
    ids = dict(db.con.execute("SELECT nummer, id FROM angebote").fetchall())
    for i, v in _vorgaenge(db).items():
        inhalt = json.dumps(dict(faellig=v.get("faellig")), ensure_ascii=False) if v.get("art") == NOTIZ else None
        if v.get("art") == UEBERGABE:
            aid = ids.get(v.get("nummer"))
            if aid is None:
                continue
            inh, netze = angebot_inhalt(db.con, aid, karte)
            inhalt = json.dumps(inh, ensure_ascii=False)
            sc.execute("DELETE FROM netze WHERE nummer=?", (v["nummer"],))
            sc.executemany("INSERT INTO netze (nummer, idx, daten) VALUES (?, ?, ?)",
                           [(v["nummer"], idx, d) for idx, d in netze.items()])
            nummern_.add(v["nummer"])
        sc.execute("INSERT INTO vorgaenge (id, art, nummer, an, zeit, notiz, bezug, inhalt) VALUES (?, ?, ?, ?, ?, ?, "
                   "?, ?)", (i, v.get("art"), v.get("nummer"), v.get("an"), v.get("zeit"), v.get("notiz"),
                             v.get("bezug"), inhalt))
    return nummern_


def _vorgaenge_lesen(db, gelesen, vorgaenge, angebote, bericht, karte_id, quittiert=None):
    """Vorgänge der anderen umsetzen und eigene aufräumen (in lesen). Ergebnis: Nummern eigener Übergaben, die der
    Empfänger noch nicht übernommen hat (diese Angebote bleiben hier, obwohl sie in seiner Datei noch fehlen)."""
    con, ich = db.con, kuerzel(db)
    eigene = _vorgaenge(db)
    erledigt = dict(db.einstellung(ERLEDIGT) or {})
    notizen_neu = []
    hier = {r[1]: (r[0], r[2]) for r in con.execute("SELECT id, nummer, fremd FROM angebote")}
    for k2, liste in vorgaenge.items():
        for v in liste:
            if v.get("an") != ich or v["id"] in erledigt:
                continue
            nummer, a = v.get("nummer"), hier.get(v.get("nummer"))
            if v["art"] == UEBERGABE:
                if a is None or a[1] is not None:       # noch nicht eigenes: übernehmen
                    r, netze = gelesen[k2].vorgang_inhalt(v["id"], nummer)
                    if not r:
                        continue
                    i = angebot_einsetzen(con, json.loads(r), netze, None, None, a[0] if a else None, karte_id)
                    con.execute("UPDATE angebote SET bearbeiter=? WHERE id=?", (ich, i))
                    hier[nummer] = (i, None)
                    bericht["uebernommen"].append(dict(nummer=nummer, von=k2, notiz=v.get("notiz") or "", id=i))
                    bericht["geaenderte_ids"].append(i)
                for vid, e in list(eigene.items()):     # eigene Anfrage dazu ist damit erledigt
                    if e.get("art") == ANFRAGE and e.get("nummer") == nummer:
                        eigene.pop(vid)
                erledigt[v["id"]] = k2
            elif v["art"] == ANFRAGE:
                if a is not None and a[1] is None:
                    if vorgang_offen(db, nummer, UEBERGABE) is None:
                        bericht["anfragen"].append(dict(v, angebot_id=a[0]))
                    continue                            # gefragt wird bis zur Antwort bei jedem Abgleich
                erledigt[v["id"]] = k2                  # gehört nicht (mehr) mir: nichts zu tun
            elif v["art"] == NOTIZ:
                try:
                    extra = json.loads(v.get("extra") or "{}")
                except ValueError:
                    extra = {}
                n = dict(id=v["id"], von=k2, nummer=nummer, notiz=v.get("notiz") or "", zeit=v.get("zeit"),
                         faellig=extra.get("faellig"), erledigt=False)
                notizen_neu.append(n)
                bericht["notizen"].append(n)
                erledigt[v["id"]] = k2
            elif v["art"] == ABGELEHNT:
                if v.get("bezug") in eigene:
                    eigene.pop(v["bezug"])
                    bericht["abgelehnt"].append(dict(nummer=nummer, von=k2, notiz=v.get("notiz") or ""))
                erledigt[v["id"]] = k2
    unterwegs = set()
    for vid, e in list(eigene.items()):
        an = e.get("an")
        if an not in gelesen or angebote.get(an) is None:      # nicht (vollständig) gelesen: nichts entscheiden
            if e.get("art") == UEBERGABE:
                unterwegs.add(e.get("nummer"))
            continue
        ids_dort = {v["id"] for v in vorgaenge.get(an, ())}
        if e.get("art") == UEBERGABE:
            if e.get("nummer") in angebote[an]:
                eigene.pop(vid)                         # übernommen
            else:
                unterwegs.add(e.get("nummer"))
        elif e.get("art") == ANFRAGE:
            if e.get("nummer") not in angebote[an]:
                eigene.pop(vid)                         # gehört dem Kollegen nicht mehr
        elif e.get("art") == ABGELEHNT and e.get("bezug") not in ids_dort:
            eigene.pop(vid)                             # Kollege hat die Antwort gesehen
        elif e.get("art") == NOTIZ and vid in (quittiert or {}).get(an, ()):
            eigene.pop(vid)                             # Notiz ist angekommen
    for vid, k2 in list(erledigt.items()):              # nur Vorgänge merken, die es dort noch gibt
        if k2 in vorgaenge and vid not in {v["id"] for v in vorgaenge[k2]}:
            erledigt.pop(vid)
    db._einstellung_schreiben(VORGAENGE, eigene)
    db._einstellung_schreiben(ERLEDIGT, erledigt)
    if notizen_neu:
        db._einstellung_schreiben(NOTIZEN, (notizen_neu + list(db.einstellung(NOTIZEN) or []))[:NOTIZEN_MAX])
    return unterwegs


def dateien_stand(db):
    """Größe und Zeit der Dateien der Kollegen: unverändert = nichts Neues zu lesen."""
    return _weg_pruefen(db).stand(andere_dateien(db))


# ------------------------------------------------------------------ Notizen an Kollegen
def notiz_senden(db, an, text, nummer=None, faellig=None):
    """Notiz an den Kollegen an (wahlweise zu einem Angebot, faellig = ISO-Datum der Wiedervorlage). Sie geht mit dem
    nächsten Abgleich hinaus (im Serverbetrieb sofort). Ergebnis: Kennung."""
    if server(db):
        return _sz().notiz_senden(db, an, text, nummer, faellig)
    an, text = kuerzel_sauber(an), " ".join(str(text or "").split())
    if not an or an == kuerzel(db):
        raise TeilenFehler("Bitte einen Kollegen wählen.")
    if not text:
        raise TeilenFehler("Bitte einen Text eingeben.")
    with db.con:
        return _vorgang_neu(db, art=NOTIZ, nummer=nummer or None, an=an, notiz=text, faellig=faellig or None)


def notizen(db, offen_nur=False, heute=None):
    """Erhaltene Notizen, neueste zuerst; offen_nur: nicht erledigte. Jede bekommt 'faellig_jetzt' (ohne Datum oder
    Datum erreicht)."""
    if server(db):
        return _sz().notizen(db, offen_nur, heute)
    heute = (heute or datetime.date.today()).isoformat()
    out = []
    for n in db.einstellung(NOTIZEN) or []:
        if offen_nur and n.get("erledigt"):
            continue
        out.append(dict(n, faellig_jetzt=not n.get("faellig") or n["faellig"] <= heute))
    return out


def notiz_erledigt(db, nid):
    if server(db):
        return _sz().notiz_erledigt(db, nid)
    alle = list(db.einstellung(NOTIZEN) or [])
    for n in alle:
        if n.get("id") == nid:
            n["erledigt"] = True
    db.einstellung_setzen(NOTIZEN, alle)
