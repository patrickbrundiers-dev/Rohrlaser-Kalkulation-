"""Anfragenverwaltung: jede Anfrage als Akte mit Verlauf (Patrick 12.11.2026, Konzept „Outlook-Anbindung und
Anfragenverwaltung“, Paket 1, Freigabe 13.11.2026).

Eine Anfrage durchläuft Neu → In Bearbeitung → Erledigt. Ihr Stand liegt nicht in der Datendatei eines Arbeitsplatzes,
sondern als Akte in einem Ordner, den alle Arbeitsplätze sehen (Unterordner ORDNER im gemeinsamen Ordner, ohne
gemeinsamen Ordner neben der Datendatei). Damit sieht jeder Platz eine Übernahme beim nächsten Blick (30 s), ohne
Server und ohne Abgleich der Datendateien:

    Anfragen_Akten/2026/A-2026-00042/
        kopf.json             einmal beim Eingang geschrieben, nie geändert (Quelle, Absender, Betreff, Eingang,
                              Kurztext, Kunde, Dateien mit Größe und SHA-256)
        Dateien/              Kopie der Eingangsdateien (Mail, STEP, PDF …), nie gelöscht
        verlauf_PB.jsonl      Verlauf: jeder Mitarbeiter hängt nur an seine eigene Datei an (ein Schreiber je Datei)
        uebernahme_1.sperre   exklusiv angelegt: wer sie anlegt, hat die Anfrage (nach Zurückgeben: _2 …)
    Anfragen_Akten/_schluessel/<SHA>.akte   Doppel-Schutz: eine Mail bzw. Leitdatei ergibt nie zwei Akten

Der Stand einer Akte (Status, Bearbeiter, Priorität, Notizen, Angebote, Zeiten) ergibt sich aus allen Verlaufsdateien
(stand_aus_verlauf), sortiert nach Zeit. Das ist zugleich die vollständige Änderungshistorie. Löschen gibt es nicht.

Die Klasse OrdnerAblage ist die Zugriffsschicht (abgestimmt mit dem Plan PostgreSQL, 12.11.2026): alle(), lesen(nr),
anlegen(), ereignis(), uebernehmen(). Im Serverbetrieb liegen Kopf und Verlauf seit 02.12.2026 in PostgreSQL
(anfragen_db.DbAblage, gleiche Aufrufe, Patrick „Nur Serverbetrieb: PostgreSQL“); die Dateien bleiben im Ordner.

Ohne Qt; die Aktionen nehmen jetzt als Parameter, damit sie testbar sind."""
import datetime
import hashlib
import json
import os
import re
import shutil
import socket
import time
import uuid
from pathlib import Path

ORDNER = "Anfragen_Akten"
KOPF = "kopf.json"
DATEIEN = "Dateien"
SCHLUESSEL = "_schluessel"
# Paket 1a C-2026-001 (03.12.2026): neue Akten entstehen erst in _eingang/<Kennung> und gehen mit einem Schritt in den
# Aktenordner; eine Reservierung ohne Akte gilt nach VERWAIST_MIN als verwaist (Absturz), Reste nach AUFRAEUMEN_MIN
# bzw. ALT_STD werden fertiggestellt bzw. entfernt
EINGANG = "_eingang"
VERWAIST_MIN = 15
AUFRAEUMEN_MIN = 5
ALT_STD = 1
# C-2026-003 F-1 (03.12.2026): Zuordnung des Vorbereitungsordners zu seiner Akte (vor dem ersten Umbenennen
# geschrieben), Befund bei unklarem Zustand, Ablage nie zugeordneter Vorbereitungen (statt Löschen)
ZIEL = "ziel.json"
DIAGNOSE = "diagnose.txt"
UMBENANNT = "umbenannt.json"    # Vorbereitung: beim Zusammenführen vergebene freie Namen (vor dem Verschieben gesichert)
EINGANG_REST = "_eingang_rest"
# Paket 2a C-2026-001 (03.12.2026): Übergabe Anfrage → Angebot. Je Akte eine Reservierung UEBERGABE (Sperre im
# Aktenordner bzw. Zeile in anfrage_sperren) mit Kennung und Frist; das Angebot trägt die Kennung in zusatz.uebergabe_id
UEBERGABE = "uebergabe"
UEBERGABE_FRIST_MIN = 30
UEBERGABE_VOLLSTAENDIG = "uebergabe_vollstaendig"     # zusatz im Angebot: Import der Übergabe fertig (Codex #779)
LAEUFT, FERTIG, ABGEBROCHEN = "laeuft", "fertig", "abgebrochen"
_UEBERGABEN_HIER = set()        # Kennungen, die dieser Prozess gerade übergibt (eigener Absturz = sofort übernehmbar)
NUMMER = re.compile(r"^A-(\d{4})-(\d{5})$")
EINSTELLUNG = "anfragen_verwaltung"

NEU, BEARBEITUNG, ERLEDIGT = "neu", "in_bearbeitung", "erledigt"
STATUS = (NEU, BEARBEITUNG, ERLEDIGT)
STATUS_TEXT = {NEU: "Neu", BEARBEITUNG: "In Bearbeitung", ERLEDIGT: "Erledigt"}
PRIORITAETEN = ("niedrig", "normal", "hoch", "eilt")
PRIORITAET_TEXT = {"niedrig": "Niedrig", "normal": "Normal", "hoch": "Hoch", "eilt": "Eilt"}

# Aktionen im Verlauf
EINGEGANGEN, DATEI_DAZU, ZUGEWIESEN, UEBERNOMMEN = "eingegangen", "datei_dazu", "zugewiesen", "uebernommen"
BEARBEITER, PRIORITAET, NOTIZ, STAND = "bearbeiter", "prioritaet", "notiz", "stand"
ANGEBOT, ERLEDIGT_A, WIEDER, ZURUECK = "angebot_verknuepft", "erledigt", "wieder_geoeffnet", "zurueckgegeben"
VIREN = "virenpruefung"     # Paket 3: Ergebnis des Windows-Virenschutzes je Datei
# Paket 5 (Freigabe 13.11.2026 „Alle fünf“)
AUSSORTIERT = "aussortiert"         # keine Anfrage (Werbung, Rechnung …): nach Erledigt, mit Grund, nie gelöscht
VORMESSUNG = "vormessung"           # Ergebnis der Vormessung (Teile, Profile, Richtpreis), einmal für alle Plätze
VERSENDET = "angebot_versendet"     # Angebot per E-Mail an den Kunden (als Antwort auf die Anfrage-Mail)
# Versandstatus (Entwicklungsplan Anfrageverwaltung, P0, 02.12.2026): Mail nur vorbereitet (an Outlook übergeben bzw.
# als Datei gespeichert) ist noch kein Versand; VERSENDET erst nach der Bestätigung (angebot_mail.bestaetigen)
MAIL_VORBEREITET = "angebot_mail_vorbereitet"
MAIL_NICHT_GESENDET = "angebot_mail_nicht_gesendet"
# Paket 6 (Freigabe 14.11.2026 „Alle vier“)
RUECKFRAGE = "rueckfrage"           # Rückfrage an den Kunden (Outlook-Antwort): Ampel hält an, bis er antwortet
ANTWORT_DA = "antwort_erhalten"     # Antwort von Hand vermerkt (z. B. am Telefon)
# Kundenerkennung (Patrick 19.11.2026): automatische Zuordnung und jede Korrektur von Hand als Ereignis
ZUORDNUNG = "zuordnung"
# Anfragen sammeln und zusammenführen (Patrick 20.11.2026, anfragen_sammeln): nie löschen, alles umkehrbar
KATEGORIE = "kategorie"                 # Kategorie eines Dokuments geändert
DATEI_WEG = "datei_verschoben"          # Mail/Datei einer anderen Anfrage zugewiesen (bleibt hier ausgeblendet liegen)
ZUSAMMEN = "zusammengefuehrt"           # in der Hauptanfrage: Inhalte weiterer Anfragen übernommen
AUFGEGANGEN = "aufgegangen"             # in der weiteren Anfrage: in die Hauptanfrage zusammengeführt
TRENNEN = "getrennt"                    # in der Hauptanfrage: Zusammenführung rückgängig
GETRENNT = "wieder_eigenstaendig"       # in der weiteren Anfrage: wieder eigenständig
ART_GEAENDERT = "art_geaendert"         # 20.11.2026 (anfrage_art): Mail-Art bzw. Sachgebiet von Hand korrigiert
NACHTRAG_GESEHEN = "nachtrag_gesehen"   # 20.11.2026 (anhang_analyse): geänderte Angaben aus Nachträgen gesehen
PHASE = "phase"                         # 20.11.2026 (anfrage_phase): Phase von Hand oder aus einem Outlook-Ordner
# Anfrage löschen (Patrick 24.11.2026): in den Ordner „Gelöscht“ (Papierkorb), für alle Plätze ausgeblendet; die
# Dateien bleiben in der Akte, damit Outlook-Abgleich und Doppel-Erkennung sie nicht neu anlegen; wiederherstellbar
GELOESCHT = "geloescht"
WIEDERHERGESTELLT = "wiederhergestellt"
# Paket 3 C-2026-001 (03.12.2026): ausdrücklicher Wartezustand (wartet intern / auf Lieferant / auf Kunde) mit
# Wiedervorlage; neu = Art, leer = Warten beendet. Abwesenheit mit Vertretung je Mitarbeiter: Datei ABWESEND/<Kürzel>
WARTEN = "warten"
WARTEN_ARTEN = {"kunde": "wartet auf Kunde", "intern": "wartet intern", "lieferant": "wartet auf Lieferant"}
ABWESEND = "_abwesenheit"
# C-2026-003 F-2 (03.12.2026): eine Rückmeldung des Kunden (Antwort aus Outlook oder von Hand) nach dem Versand ist
# „zu bearbeiten“, bis jemand handelt (Wartezustand, Rückfrage, Angebot, Versand, Erledigt, Nachtrag gesehen)
ANTWORT_BEARBEITET = (WARTEN, RUECKFRAGE, ANGEBOT, MAIL_VORBEREITET, VERSENDET, ERLEDIGT_A, NACHTRAG_GESEHEN)
# PPEASE-Ablage verschiebt (Patrick 26.11.2026 „keine doppelten Daten“): Dateien der Akte liegen danach im PPEASE-
# Angebotsordner; die Akte merkt sich den neuen Ort, Kopf und Verlauf (JSON) bleiben hier
ABGELEGT = "abgelegt"
ZUORDNUNG_FELDER = {"automatisch": "Kunde automatisch", "kunde": "Kunde geändert", "bestaetigt": "Kunde bestätigt",
                    "ansprechpartner": "Ansprechpartner geändert", "absender": "Absender korrigiert",
                    "ohne_kunde": "Intern (ohne Kunde)", "zuruecksetzen": "Zuordnung zurückgesetzt"}
AKTION_TEXT = {EINGEGANGEN: "Eingegangen", DATEI_DAZU: "Datei dazu", ZUGEWIESEN: "Zugewiesen",
               UEBERNOMMEN: "Übernommen", BEARBEITER: "Bearbeiter geändert", PRIORITAET: "Priorität",
               NOTIZ: "Notiz", STAND: "Bearbeitungsstand", ANGEBOT: "Angebot verknüpft",
               ERLEDIGT_A: "Als erledigt markiert", WIEDER: "Wieder geöffnet", ZURUECK: "Zurückgegeben",
               VIREN: "Virenprüfung", AUSSORTIERT: "Keine Anfrage", VORMESSUNG: "Vormessung",
               VERSENDET: "Angebot per E-Mail", MAIL_VORBEREITET: "Angebots-Mail vorbereitet (nicht gesendet)",
               MAIL_NICHT_GESENDET: "Angebots-Mail nicht gesendet", RUECKFRAGE: "Rückfrage an den Kunden",
               ANTWORT_DA: "Antwort des Kunden erhalten", ZUORDNUNG: "Zuordnung", KATEGORIE: "Kategorie",
               DATEI_WEG: "Zu anderer Anfrage verschoben", ZUSAMMEN: "Anfragen zusammengeführt",
               AUFGEGANGEN: "Zusammengeführt in", TRENNEN: "Zusammenführung rückgängig",
               GETRENNT: "Wieder eigenständig", ART_GEAENDERT: "Mail-Art geändert",
               NACHTRAG_GESEHEN: "Änderungen aus Nachträgen gesehen", PHASE: "Phase",
               GELOESCHT: "Gelöscht", WIEDERHERGESTELLT: "Wiederhergestellt",
               ABGELEGT: "In den ERP-Angebotsordner verschoben", WARTEN: "Wartezustand"}
AUSSORTIER_GRUENDE = ("Werbung", "Rechnung", "Lieferant / Einkauf", "Bewerbung", "Sonstiges")
AUSSORTIER_VORSCHLAG = 2    # so oft vom selben Absender aussortiert: beim nächsten Mal „Keine Anfrage?“ vorschlagen
AUTO = "Automatik"          # Kürzel-Zusatz im Verlauf für automatische Zuweisungen

# Dateiarten (Anzeige als Kurzwort)
ARTEN = {"step": {".step", ".stp", ".igs", ".iges", ".tubx", ".artube", ".bpf"}, "pdf": {".pdf"}, "dxf": {".dxf", ".dwg"},
         "excel": {".xlsx", ".xls", ".xlsm", ".csv"}, "bild": {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"},
         "mail": {".msg", ".eml"}, "zip": {".zip"}}
ART_TEXT = {"step": "STEP", "pdf": "PDF", "dxf": "DXF/DWG", "excel": "Excel", "bild": "Bild", "mail": "Mail",
            "zip": "ZIP", "sonst": "Datei"}
# nie öffnen oder in die Kalkulation übernehmen (Konzept, Sicherheit der Anhänge)
GEFAEHRLICH = {".exe", ".bat", ".cmd", ".com", ".js", ".jse", ".vbs", ".vbe", ".ps1", ".scr", ".lnk", ".msi", ".hta",
               ".pif", ".reg", ".wsf", ".cpl", ".jar"}
MAKRO = {".xlsm", ".xlsb", ".docm", ".pptm"}

# Anfragen ohne STEP (Patrick 17.11.2026, F1 a): Kennzeichen in Liste und Kopf, Filter „Ohne STEP“
DATEN_TEXT = {"dxf": "DXF ohne STEP", "pdf": "📄 nur PDF", "datei": "ohne STEP", "leer": "✉ ohne Anhang"}

ERINNERN_STUNDEN = 24       # neue Anfrage so lange ohne Übernahme: Hinweis „wartet seit …“
KURZ_ZEICHEN = 240          # Kurzbeschreibung in der Liste


class AblageFehler(Exception):
    """Text ist für den Benutzer gedacht."""


class UebergabeLaeuft(AblageFehler):
    """Ein anderer Platz übergibt die Anfrage gerade in ein Angebot (Paket 2a C-2026-001)."""
    def __init__(self, inhalt):
        self.kuerzel, self.platz, self.seit = inhalt.get("kuerzel") or "", inhalt.get("platz") or "", inhalt.get("seit")
        z = _zeit_text(self.seit)
        wer = f"{self.kuerzel} ({self.platz})" if self.kuerzel and self.platz else (self.kuerzel or "jemand")
        super().__init__(f"Die Anfrage wird gerade von {wer} in ein Angebot übergeben" + (f" (seit {z})." if z else ".")
                         + " Bitte kurz warten; nach einem Absturz ist sie spätestens nach "
                         f"{UEBERGABE_FRIST_MIN} min wieder frei.")


class SchonUebernommen(AblageFehler):
    def __init__(self, kuerzel, zeit=""):
        self.kuerzel, self.zeit = kuerzel, zeit
        z = _zeit_text(zeit)
        super().__init__(f"Die Anfrage hat schon {kuerzel or 'jemand'} übernommen" + (f" ({z})." if z else "."))


def art(name):
    e = Path(str(name)).suffix.lower()
    return next((a for a, endungen in ARTEN.items() if e in endungen), "sonst")


def warnung(name):
    e = Path(str(name)).suffix.lower()
    if e in GEFAEHRLICH:
        return "Ausführbare Datei: wird nicht geöffnet"
    if e in MAKRO:
        return "Enthält Makros: nur öffnen, wenn der Absender bekannt ist"
    return ""


def pruefsumme_text(text):
    """Kurze Kennung eines Textes (Dateistand der Vormessung)."""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:16]


def pruefsumme(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _jetzt(jetzt=None):
    return (jetzt or datetime.datetime.now()).replace(microsecond=0).isoformat()


def _zeit_text(iso):
    try:
        return datetime.datetime.fromisoformat(str(iso)).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return ""


def _datum(iso):
    if isinstance(iso, datetime.datetime):
        return iso
    try:
        return datetime.datetime.fromisoformat(str(iso or ""))
    except ValueError:
        return None


def _json_schreiben(pfad, daten):
    tmp = pfad.with_name(pfad.name + ".neu")
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, pfad)


def _json_lesen(pfad):
    """JSON-Datei lesen; fehlt sie oder ist sie beschädigt: None."""
    try:
        return json.loads(Path(pfad).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _exklusiv(pfad, inhalt):
    """Datei nur anlegen, wenn es sie noch nicht gibt (atomar, auch auf Netzlaufwerken). Ergebnis: True = angelegt."""
    try:
        fd = os.open(pfad, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(inhalt)
    return True


def _frei(ziel):
    ziel, i = Path(ziel), 1
    neu = ziel
    while neu.exists():
        i += 1
        neu = ziel.with_name(f"{ziel.stem} ({i}){ziel.suffix}")
    return neu


def _sauber(text):
    return re.sub(r"[^0-9A-Za-z_-]", "_", str(text))


def kurztext(text, n=KURZ_ZEICHEN):
    t = " ".join(str(text or "").split())
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


# ------------------------------------------------------------------ Stand aus dem Verlauf
def stand_aus_verlauf(ereignisse):
    """Stand einer Akte aus ihren Ereignissen (beliebige Reihenfolge, sortiert nach Zeit, Kürzel, Nummer). Ein
    Übergang, der nicht passt (z. B. zweites „übernommen“ ohne Zurückgeben), zählt nicht und bekommt 'ungueltig'."""
    s = dict(status=NEU, bearbeiter="", zugewiesen="", zugewiesen_von="", prioritaet="normal", notizen=[],
             stand="", angebote=[], eingang="", uebernommen_am="", erledigt_am="", erledigt_von="", generation=1,
             dazu=[], letzte="", viren={}, viren_alt=[], mids=[], antworten=0, aussortiert="", vormessung="",
             vormessung_stempel="", versendet=[], rueckfrage="", rueckfrage_text="", antwort_am="",
             kunde=None, kunde_name="", kunde_bestaetigt=False, ohne_kunde=False, ansprechpartner=None,
             absender_korr=None, internet_ids=[], zuordnung_von="", weg={}, kategorien={}, zusammen=[],
             zusammengefuehrt_in="", status_vor="", mids_weg=[], art_korr=None, nachtrag_gesehen=0, phase="",
             phase_von="", nachgefasst=0, rueckfrage_fehlt=[], geloescht="", geloescht_von="", geloescht_grund="",
             status_vor_loeschen="", erledigt_vor_loeschen="", abgelegt={}, mail_offen=[], warten={},
             nicht_gesendet=[], antwort_offen="")
    for e in sorted(ereignisse, key=lambda e: (e.get("zeit", ""), e.get("kuerzel", ""), e.get("nr", 0))):
        a, k, z = e.get("aktion"), e.get("kuerzel", ""), e.get("zeit", "")
        e["ungueltig"] = False
        if a in ANTWORT_BEARBEITET:       # C-2026-003 F-2: Rückmeldung des Kunden ist bearbeitet
            s["antwort_offen"] = ""
        if a == EINGEGANGEN:
            s["eingang"] = s["eingang"] or z
        elif a == DATEI_DAZU:
            namen = {d.get("name") for d in s["dazu"]}
            s["dazu"] += [d for d in e.get("dateien", []) if d.get("name") not in namen]
            if e.get("nachrichten_id") and e["nachrichten_id"] not in s["mids"]:
                s["mids"].append(e["nachrichten_id"])
            if e.get("internet_id") and e["internet_id"] not in s["internet_ids"]:
                s["internet_ids"].append(e["internet_id"])
            s["antworten"] += bool(e.get("antwort"))
            if e.get("antwort"):
                s.update(antwort_am=z, rueckfrage="")
                s["antwort_offen"] = z
                if (s.get("warten") or {}).get("art") == "kunde":     # C-2026-003 F-2: Antwort aus Outlook beendet
                    s["warten"] = {}                                    # das Warten auf den Kunden wie von Hand
        elif a == PHASE:
            s["phase"], s["phase_von"] = e.get("neu") or "", k
        elif a == NACHTRAG_GESEHEN:
            s["nachtrag_gesehen"] = max(s["nachtrag_gesehen"], int(e.get("anzahl") or 0))
        elif a == ART_GEAENDERT:
            s["art_korr"] = dict(art=e.get("neu") or "", sachgebiete=list(e.get("sachgebiete") or []), von=k, zeit=z)
        elif a == KATEGORIE:
            s["kategorien"][str(e.get("datei"))] = e.get("neu") or ""
        elif a == ABGELEGT:
            for datei, ziel in (e.get("dateien") or {}).items():
                s["abgelegt"][str(datei)] = str(ziel)
        elif a == DATEI_WEG:
            for d in e.get("dateien") or ():
                s["weg"][str(d)] = e.get("neu") or ""
            s["mids"] = [x for x in s["mids"] if x not in set(e.get("mids") or ())]
            s["mids_weg"] += [x for x in e.get("mids") or () if x not in s["mids_weg"]]
        elif a == ZUSAMMEN:
            namen = {d.get("name") for d in s["dazu"]}
            s["dazu"] += [d for d in e.get("dateien", []) if d.get("name") not in namen]
            s["mids"] += [x for x in e.get("mids") or () if x not in s["mids"]]
            s["internet_ids"] += [x for x in e.get("internet_ids") or () if x not in s["internet_ids"]]
            s["zusammen"].append(dict(id=e.get("id"), von=e.get("von") or [], zeit=z, kuerzel=k,
                                      dateien=[d.get("datei", d.get("name")) for d in e.get("dateien", [])],
                                      mids=e.get("mids") or [], aktiv=True))
        elif a == TRENNEN:
            for zz in s["zusammen"]:
                if zz["id"] == e.get("id") and zz["aktiv"]:
                    zz["aktiv"] = False
                    for d in zz["dateien"]:
                        s["weg"][str(d)] = "getrennt"
                    s["mids"] = [x for x in s["mids"] if x not in set(zz["mids"])]
        elif a == AUFGEGANGEN:
            if s["zusammengefuehrt_in"]:
                e["ungueltig"] = True
                continue
            s.update(status_vor=s["status"], zusammengefuehrt_in=e.get("neu") or "", status=ERLEDIGT,
                     erledigt_am=z, erledigt_von=k, zugewiesen="")
        elif a == GETRENNT:
            if not s["zusammengefuehrt_in"]:
                e["ungueltig"] = True
                continue
            s.update(status=s["status_vor"] or NEU, zusammengefuehrt_in="", status_vor="", erledigt_am="",
                     erledigt_von="")
        elif a == ZUORDNUNG:
            f = e.get("feld")
            if f == "kunde":
                s.update(kunde=str(e.get("neu") or ""), kunde_name=e.get("name", ""), kunde_bestaetigt=True,
                         ohne_kunde=False, zuordnung_von=k)
            elif f == "bestaetigt":
                s.update(kunde_bestaetigt=True, zuordnung_von=k)
                if e.get("neu"):
                    s.update(kunde=str(e["neu"]), kunde_name=e.get("name", ""))
            elif f == "ohne_kunde":
                s.update(kunde="", kunde_name="", kunde_bestaetigt=True, ohne_kunde=True, zuordnung_von=k)
            elif f == "ansprechpartner":
                s["ansprechpartner"] = str(e.get("neu") or "")
            elif f == "absender":
                s["absender_korr"] = dict(name=e.get("name", ""), adresse=str(e.get("neu") or ""))
            elif f == "zuruecksetzen":
                s.update(kunde=None, kunde_name="", kunde_bestaetigt=False, ohne_kunde=False, ansprechpartner=None,
                         absender_korr=None, zuordnung_von="")
        elif a == RUECKFRAGE:
            if e.get("nachfassen"):         # 23.11.2026: Erinnerung, die Fragen der ersten Rückfrage bleiben
                s["nachgefasst"] += 1
                s["rueckfrage"] = z
            else:
                s.update(rueckfrage=z, rueckfrage_text=e.get("neu", ""), nachgefasst=0,
                         rueckfrage_fehlt=list(e.get("fehlt") or []))
        elif a == ANTWORT_DA:
            s.update(antwort_am=z, rueckfrage="", antwort_offen=z)
            if (s.get("warten") or {}).get("art") == "kunde":     # Kunde hat geantwortet: Warten auf ihn vorbei
                s["warten"] = {}
        elif a == WARTEN:
            s["warten"] = (dict(art=e.get("neu"), bis=e.get("bis") or "", grund=e.get("grund") or "", seit=z, von=k)
                           if e.get("neu") else {})
        elif a == VIREN:
            werte = e.get("dateien") or {}
            s["viren"].update(werte)
            for name, r in werte.items():       # Fund der alten Prüfung (nur Rückgabewert, 0.9.348 und älter)?
                if r == "fund" and not e.get("sicher"):
                    s["viren_alt"].append(name)
                elif name in s["viren_alt"]:
                    s["viren_alt"].remove(name)
        elif a == VORMESSUNG:
            s["vormessung"], s["vormessung_stempel"] = e.get("neu", ""), e.get("stempel", "")
        elif a == VERSENDET:
            s["versendet"].append(dict(zeit=z, kuerzel=k, angebot=e.get("neu", ""), an=e.get("an", ""),
                                       kennung=e.get("kennung", ""), wie=e.get("wie", ""),
                                       gesendet_am=e.get("gesendet_am", "")))
            if e.get("kennung"):        # bestätigt: genau diese vorbereitete Mail ist erledigt
                s["mail_offen"] = [m for m in s["mail_offen"] if m["kennung"] != e["kennung"]]
            s["nicht_gesendet"] = [m for m in s["nicht_gesendet"] if m["angebot"] != e.get("neu", "")]
        elif a == MAIL_VORBEREITET:
            s["nicht_gesendet"] = [m for m in s["nicht_gesendet"] if m["angebot"] != e.get("neu", "")]
            s["mail_offen"].append(dict(zeit=z, kuerzel=k, angebot=e.get("neu", ""), an=e.get("an", ""),
                                        kennung=e.get("kennung", ""), status=e.get("status", "")))
        elif a == MAIL_NICHT_GESENDET:
            # C-2026-003 F-2: nicht gesendet bleibt sichtbar (je Angebot), bis es gesendet bzw. neu vorbereitet ist
            weg = [m for m in s["mail_offen"] if m["kennung"] == e.get("kennung")]
            s["mail_offen"] = [m for m in s["mail_offen"] if m["kennung"] != e.get("kennung")]
            s["nicht_gesendet"] += [dict(m, zeit_nicht=z, kuerzel_nicht=k) for m in weg]
        elif a == AUSSORTIERT:
            if s["status"] == ERLEDIGT:
                e["ungueltig"] = True
                continue
            s.update(status=ERLEDIGT, erledigt_am=z, erledigt_von=k, aussortiert=e.get("neu") or "Sonstiges",
                     zugewiesen="")
        elif a == GELOESCHT:
            if s["geloescht"]:
                e["ungueltig"] = True
                continue
            s.update(status_vor_loeschen=s["status"], erledigt_vor_loeschen=s["erledigt_am"], geloescht=z,
                     geloescht_von=k, geloescht_grund=" ".join(str(e.get("neu") or "").split()), status=ERLEDIGT,
                     erledigt_am=s["erledigt_am"] or z, erledigt_von=s["erledigt_von"] or k, zugewiesen="")
        elif a == WIEDERHERGESTELLT:
            if not s["geloescht"]:
                e["ungueltig"] = True
                continue
            s.update(status=s["status_vor_loeschen"] or NEU, erledigt_am=s["erledigt_vor_loeschen"], geloescht="",
                     geloescht_von="", geloescht_grund="", status_vor_loeschen="", erledigt_vor_loeschen="")
            if s["status"] != ERLEDIGT:
                s["erledigt_von"] = ""
        elif a == ZUGEWIESEN:
            if s["status"] != NEU:
                e["ungueltig"] = True
                continue
            s["zugewiesen"], s["zugewiesen_von"] = e.get("neu", ""), k
        elif a == UEBERNOMMEN:
            if s["status"] != NEU or e.get("generation", 1) != s["generation"]:
                e["ungueltig"] = True
                continue
            s.update(status=BEARBEITUNG, bearbeiter=e.get("neu") or k, uebernommen_am=z, zugewiesen="")
        elif a == BEARBEITER:
            if s["status"] == NEU:
                e["ungueltig"] = True
                continue
            s["bearbeiter"] = e.get("neu", "")
        elif a == PRIORITAET:
            s["prioritaet"] = e.get("neu") if e.get("neu") in PRIORITAETEN else "normal"
        elif a == NOTIZ:
            s["notizen"].append(dict(zeit=z, kuerzel=k, text=e.get("neu", "")))
        elif a == STAND:
            s["stand"] = e.get("neu", "")
        elif a == ANGEBOT:
            n = e.get("neu", "")
            if n and n not in s["angebote"]:
                s["angebote"].append(n)
        elif a == ERLEDIGT_A:
            if s["status"] != BEARBEITUNG:
                e["ungueltig"] = True
                continue
            s.update(status=ERLEDIGT, erledigt_am=z, erledigt_von=k)
            s["warten"] = {}            # erledigt: kein Wartezustand mehr (auch nicht nach „Wieder öffnen“)
        elif a == WIEDER:
            if s["status"] != ERLEDIGT or s["geloescht"]:
                e["ungueltig"] = True
                continue
            s.update(status=BEARBEITUNG if s["bearbeiter"] else NEU, erledigt_am="", erledigt_von="",
                     aussortiert="")
        elif a == ZURUECK:
            if s["status"] != BEARBEITUNG:
                e["ungueltig"] = True
                continue
            s.update(status=NEU, bearbeiter="", uebernommen_am="", generation=s["generation"] + 1)
        s["letzte"] = z
    return s


# ------------------------------------------------------------------ Akte
class Akte:
    """Eine Anfrage: pfad (Ordner der Akte), nr (A-2026-00042), kopf (dict), verlauf [dict], stand (dict)."""

    def __init__(self, pfad, kopf, verlauf):
        self.pfad, self.kopf, self.verlauf = Path(pfad), kopf, verlauf
        self.nr = self.pfad.name
        self.stand = stand_aus_verlauf(verlauf)

    @property
    def absender(self):
        k = self.stand.get("absender_korr")
        if k:
            return k.get("name") or k.get("adresse") or ""
        return self.kopf.get("absender_name") or self.kopf.get("absender") or ""

    @property
    def absender_adresse(self):
        """Adresse des Kunden (korrigiert von Hand, sonst aus der Mail; bei interner Anfrage leer)."""
        k = self.stand.get("absender_korr")
        return (k.get("adresse") if k else None) or self.kopf.get("absender") or ""

    @property
    def zuordnung(self):
        """Erkennung beim Eingang (Kopf) mit den Korrekturen aus dem Verlauf: dict wie mail_zuordnung.zuordnen."""
        z = dict(self.kopf.get("zuordnung") or {})
        s = self.stand
        if s.get("kunde") is not None:
            z.update(kundennr=s["kunde"], kunde_name=s.get("kunde_name", ""), automatisch=False)
        if s.get("kunde_bestaetigt"):
            z.update(stufe="eindeutig", bestaetigt_von=s.get("zuordnung_von", ""))
        if s.get("ohne_kunde"):
            z["ohne_kunde"] = True
        if s.get("ansprechpartner") is not None:
            z["ansprechpartner"] = s["ansprechpartner"]
        elif "ansprechpartner" not in z and self.kopf.get("ansprechpartner"):
            z["ansprechpartner"] = self.kopf["ansprechpartner"]
        return z

    @property
    def einordnung(self):
        """Mail-Art und Sachgebiet (anfrage_art): beim Eingang erkannt (Kopf), von Hand korrigiert gilt (Sicherheit
        „bestätigt“). Ältere Akten ohne Erkennung: None."""
        e = dict(self.kopf.get("einordnung") or {})
        korr = self.stand.get("art_korr")
        if korr and korr.get("art"):
            e.update(art=korr["art"], sachgebiete=korr.get("sachgebiete") or [], sicherheit="bestätigt",
                     von=korr.get("von", ""), automatisch=False)
        return e or None

    def internet_ids(self):
        """Message-IDs aller Mails der Akte (Eingang, Antworten, hinzugefügte und zusammengeführte Mails).

        Gemerkt je Stand (Befund P-2, C-2026-003): die Dublettenprüfung fragt beim Abruf jede Akte je neuer Mail; ohne
        Merker las sie jedes Mal alle Dateien der Akte (10.000er Rückstau: letzter Abruf 17 s). Der Merker hängt an
        kopf und stand selbst (nicht an ihrer id); neue Ereignisse ersetzen stand, damit gilt er nicht mehr."""
        m = getattr(self, "_iids", None)
        if m is not None and m[0] is self.kopf and m[1] is self.stand:
            return set(m[2])
        ids = {(self.kopf.get("zuordnung") or {}).get("internet_id")} | set(self.stand.get("internet_ids") or ())
        ids |= {(d.get("herkunft") or {}).get("internet_id") for d in self.dateien() if d.get("art") == "mail"}
        ids = frozenset(x for x in ids if x)
        self._iids = (self.kopf, self.stand, ids)
        return set(ids)

    def kunde_pruefen(self):
        """Kunde nicht sicher (Stufe nicht eindeutig, nicht bestätigt, kein Kunde von Hand): Hinweis in der Liste."""
        z = self.kopf.get("zuordnung")
        if not z or self.status == ERLEDIGT or self.stand.get("kunde_bestaetigt") or self.stand.get("kunde"):
            return False
        return z.get("stufe") != "eindeutig" and not self.kopf.get("kundennr")

    @property
    def betreff(self):
        return self.kopf.get("betreff") or self.kopf.get("name") or self.nr

    @property
    def kunde(self):
        if self.stand.get("kunde") is not None:     # von Hand zugeordnet bzw. bestätigt (Verlauf)
            return self.stand["kunde"]
        return str(self.kopf.get("kundennr") or "")

    @property
    def eingang(self):
        return _datum(self.kopf.get("eingang")) or _datum(self.stand["eingang"])

    def dateien(self, mit_weg=False):
        """[{name, pfad, art, groesse, sha256, warnung, id, kategorie, herkunft}] – Kopf und später dazugekommene, ohne
        Doppel. Einer anderen Anfrage zugewiesene bzw. nach dem Trennen ausgeblendete Dateien nur mit mit_weg (dann
        mit weg = Ziel)."""
        out, gesehen = [], set()
        weg = self.stand.get("weg") or {}
        kat = self.stand.get("kategorien") or {}
        for d in list(self.kopf.get("dateien", [])) + list(self.stand["dazu"]):
            name = d.get("name") if isinstance(d, dict) else str(d)
            if not name or (d.get("datei", name) if isinstance(d, dict) else name) in gesehen:
                continue
            gesehen.add(d.get("datei", name) if isinstance(d, dict) else name)
            e = dict(d) if isinstance(d, dict) else dict(name=name)
            e["pfad"] = self.pfad / DATEIEN / e.get("datei", name)
            ziel = (self.stand.get("abgelegt") or {}).get(e.get("datei", name))
            if ziel and not e["pfad"].exists():        # in den PPEASE-Angebotsordner verschoben (26.11.2026)
                e["pfad"], e["abgelegt"] = Path(ziel), True
            e.setdefault("art", art(name))
            e["warnung"] = warnung(name)
            e["viren"] = self.stand.get("viren", {}).get(e.get("datei", name))
            if e["viren"] == "fund":
                e.update(gesperrt=True, warnung="Virus gefunden: gesperrt")
            schl = e.get("datei", name)
            if schl in weg:
                if not mit_weg:
                    continue
                e["weg"] = weg[schl]
            e["id"] = dokument_id(e.get("sha256"), schl)
            e["kategorie"] = kat.get(schl) or e.get("kategorie") or ""
            out.append(e)
        return out

    def daten_art(self):
        """'step' (mit STEP), 'dxf' (DXF ohne STEP), 'pdf' (nur PDF), 'datei' (andere Dateien wie Excel oder Scan)
        oder 'leer' (Mail ohne Anhang; Bilder unter 30 KB gelten als Logo und fehlen schon in den Dateien)."""
        arten = {d["art"] for d in self.dateien() if not d.get("gesperrt")}
        for a in ("step", "dxf", "pdf"):
            if a in arten:
                return a
        return "datei" if arten - {"mail"} else "leer"

    def kennzeichen(self):
        """Kurztext für Anfragen ohne STEP ('' mit STEP)."""
        return DATEN_TEXT.get(self.daten_art(), "")

    def ungeprueft(self):
        """Dateien ohne Ergebnis des Virenschutzes (vorhanden, nicht gesperrt)."""
        return [d for d in self.dateien() if not d.get("gesperrt") and d["viren"] is None and d["pfad"].is_file()]

    def virus(self):
        return any(d["viren"] == "fund" for d in self.dateien())

    def fehlalarme(self):
        """Gesperrte Dateien, deren Fund nur aus dem Rückgabewert der alten Prüfung stammt (bis 0.9.348: MpCmdRun gibt 2
        auch bei einer gescheiterten Prüfung zurück, Patrick 16.11.2026 „alles wird als Virus erkannt“)."""
        alt = set(self.stand.get("viren_alt") or ())
        return [d.get("datei", d["name"]) for d in self.dateien() if d["viren"] == "fund" and d.get("datei", d["name"]) in alt]

    @property
    def status(self):
        return self.stand["status"]

    @property
    def bearbeiter(self):
        return self.stand["bearbeiter"]

    @property
    def prioritaet(self):
        return self.stand["prioritaet"]

    @property
    def aussortiert(self):
        return self.stand.get("aussortiert", "")

    @property
    def geloescht(self):
        """Zeit des Löschens (Ordner „Gelöscht“) oder ''."""
        return self.stand.get("geloescht", "")

    @property
    def adresse(self):
        return str(self.kopf.get("absender") or "").strip().lower()

    def wartet(self, jetzt=None):
        """Neu und älter als ERINNERN_STUNDEN (Erinnerung)."""
        e = self.eingang
        return bool(self.status == NEU and e and (jetzt or datetime.datetime.now()) - e
                    > datetime.timedelta(hours=ERINNERN_STUNDEN))

    def suchtext(self):
        return " ".join([self.nr, self.absender, self.kopf.get("absender", ""), self.betreff,
                         str(self.zuordnung.get("ansprechpartner") or ""), self.stand.get("kunde_name") or "",
                         self.kopf.get("kurz", ""), self.kopf.get("kunde_name", ""), self.kunde, self.bearbeiter,
                         " ".join(d["name"] for d in self.dateien()), " ".join(self.stand["angebote"]),
                         " ".join(" ".join(str((d.get("herkunft") or {}).get(f) or "") for f in ("betreff", "von"))
                                  for d in self.dateien() if d.get("art") == "mail")]).lower()

    def __repr__(self):
        return f"Akte({self.nr}, {self.status}, {self.bearbeiter!r})"


ANHAENGE = "Anhaenge"       # Unterordner von Dateien: aus den Mails ausgepackte Anhänge (zum Ansehen)


def mail_herkunft(pfad):
    """Von, An, CC, Datum, Betreff und Message-ID einer Mail-Datei (für die Herkunft eines Dokuments)."""
    from . import mail
    try:
        m = mail.lesen(pfad)
    except Exception:                   # noqa: BLE001 – kaputte Mail: als Datei übernehmen
        m = None
    if m is None:
        return dict(lesbar=False)
    return dict(von=m.absender, von_name=m.absender_name, an=[a for _, a in m.an], cc=[a for _, a in m.cc],
                datum=m.datum.isoformat() if m.datum else "", betreff=m.betreff, internet_id=m.nachrichten_id)


def dokument_id(sha, name=""):
    """Eindeutige Dokumenten-ID: gleicher Inhalt = gleiche ID (D- und die ersten 12 Zeichen der SHA-256)."""
    if sha:
        return f"D-{str(sha)[:12].upper()}"
    return "D-" + hashlib.sha256(str(name).encode("utf-8")).hexdigest()[:12].upper()


def anhaenge_auspacken(dateien_ordner, liste, vorhanden=()):
    """Anhänge der Mails in liste (Einträge wie im Kopf) nach Dateien/Anhaenge auspacken, damit man sie direkt sieht
    und öffnen kann. Die Mail bleibt das Original; Kalkulieren nimmt die Mail (sie wird dort ausgepackt). Kleine Bilder
    (Logo, Signatur) fehlen, ausführbare Dateien werden nur genannt, nicht gespeichert. Ergebnis: neue Einträge."""
    from . import anfragen, mail
    vorhanden = set(vorhanden)
    neu = []
    for e in list(liste):
        if e.get("art") != "mail":
            continue
        m = mail.lesen(Path(dateien_ordner) / e.get("datei", e["name"]))
        if m is None:
            continue
        for name, daten in m.anhaenge:
            name = Path(str(name)).name or "Anhang"
            endung = Path(name).suffix.lower()
            if endung in anfragen.BILD and len(daten) < anfragen.BILD_MIN:
                continue
            h = hashlib.sha256(daten).hexdigest()
            if h in vorhanden:
                continue
            vorhanden.add(h)
            eintrag = dict(name=name, art=art(name), groesse=len(daten), sha256=h, aus_mail=e["name"])
            if endung in GEFAEHRLICH:
                eintrag["gesperrt"] = True
            else:
                ziel = _frei(Path(dateien_ordner) / ANHAENGE / name)
                ziel.parent.mkdir(exist_ok=True)
                ziel.write_bytes(daten)
                eintrag["datei"] = f"{ANHAENGE}/{ziel.name}"
            neu.append(eintrag)
    return neu


# ------------------------------------------------------------------ Ablage im Ordner
class OrdnerAblage:
    """Akten in einem Ordner (gemeinsamer Ordner oder lokal). kuerzel: wer hier arbeitet (schreibt nur in
    verlauf_<kuerzel>.jsonl)."""

    def __init__(self, wurzel, kuerzel, platz=""):
        self.wurzel = Path(wurzel)
        self.kuerzel = (kuerzel or "").strip() or "?"
        self.platz = platz
        self._cache = {}        # Ordner -> (Prüfstempel, Akte)
        self._wurzel_gelesen = False
        self.ordner_lesefehler = None

    # ---------------------------------------------- lesen
    def _akten_ordner(self):
        self.ordner_lesefehler = None
        try:
            jahre = [j for j in self.wurzel.iterdir() if j.is_dir() and j.name.isdigit()]
            self._wurzel_gelesen = True
        except OSError as e:
            if not isinstance(e, FileNotFoundError) or self._wurzel_gelesen:
                self.ordner_lesefehler = e
            return []
        out = []
        for j in sorted(jahre):
            try:
                out += sorted(p for p in j.iterdir() if p.is_dir() and NUMMER.match(p.name))
            except OSError as e:
                self.ordner_lesefehler = e
                continue
        return out

    @staticmethod
    def _stempel(o):
        st = []
        try:
            for p in o.iterdir():
                if p.name == KOPF or p.name.startswith("verlauf_"):
                    s = p.stat()
                    st.append((p.name, s.st_size, s.st_mtime_ns))
        except OSError:
            return None
        return tuple(sorted(st))

    def _akte_lesen(self, o):
        st = self._stempel(o)
        if st is None:
            return None
        alt = self._cache.get(o)
        if alt and alt[0] == st:
            return alt[1]
        try:
            kopf = json.loads((o / KOPF).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None         # wird gerade angelegt
        verlauf = []
        for v in sorted(o.glob("verlauf_*.jsonl")):
            try:
                zeilen = v.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for z in zeilen:
                try:
                    e = json.loads(z)
                except ValueError:
                    continue        # halb geschriebene letzte Zeile
                if isinstance(e, dict) and e.get("aktion"):
                    verlauf.append(e)
        a = Akte(o, kopf, verlauf)
        self._cache[o] = (st, a)
        return a

    def alle(self):
        """Alle Akten (älteste Nummer zuerst)."""
        return [a for a in map(self._akte_lesen, self._akten_ordner()) if a is not None]

    def lesen(self, nr):
        m = NUMMER.match(str(nr or ""))
        if not m:
            return None
        o = self.wurzel / m.group(1) / nr
        return self._akte_lesen(o) if o.is_dir() else None

    def neu_lesen(self, akte):
        self._cache.pop(akte.pfad, None)
        return self._akte_lesen(akte.pfad) or akte

    # ---------------------------------------------- anlegen
    def _neue_nummer(self, jahr):
        """Ordner A-<jahr>-<n> exklusiv anlegen (mkdir ist atomar, auch auf Netzlaufwerken)."""
        o = self.wurzel / str(jahr)
        o.mkdir(parents=True, exist_ok=True)
        hoch = max((int(m.group(2)) for p in o.iterdir() if (m := NUMMER.match(p.name))), default=0)
        for n in range(hoch + 1, hoch + 1000):
            ziel = o / f"A-{jahr}-{n:05d}"
            try:
                ziel.mkdir()
            except FileExistsError:
                continue
            return ziel
        raise AblageFehler("Keine freie Anfrage-Nummer gefunden.")

    def schluessel_akte(self, schluessel):
        """Nummer der Akte zu einem Doppel-Schlüssel oder None (auch bei einer Reservierung ohne Nummer)."""
        try:
            nr = (self.wurzel / SCHLUESSEL / f"{_sauber(schluessel)[:120]}.akte").read_text(encoding="utf-8").strip()
        except OSError:
            return None
        return nr if NUMMER.match(nr) else None

    # ---------------------------------------------- anlegen mit Wiederanlauf (Paket 1a C-2026-001)
    def _vorbereiten(self, kopf, dateien, schluessel, jetzt):
        """Dateien in einen eigenen Vorbereitungsordner _eingang/<Kennung> kopieren (ohne Nummer, beliebig
        wiederholbar) und den Kopf bilden. Ergebnis: (Vorbereitungsordner, Kopf ohne Nummer)."""
        eid = uuid.uuid4().hex
        st = self.wurzel / EINGANG / eid
        (st / DATEIEN).mkdir(parents=True)
        try:
            liste = []
            for p in map(Path, dateien):
                z = _frei(st / DATEIEN / p.name)
                shutil.copy2(p, z)
                liste.append(dict(name=z.name, art=art(z.name), groesse=z.stat().st_size, sha256=pruefsumme(z)))
                if liste[-1]["art"] == "mail":
                    liste[-1]["herkunft"] = dict(quelle=kopf.get("quelle") or "eingang", **mail_herkunft(z))
            liste += anhaenge_auspacken(st / DATEIEN, liste, {d["sha256"] for d in liste})
        except BaseException:
            shutil.rmtree(st, ignore_errors=True)
            raise
        k = dict(kopf)
        k.update(angelegt=_jetzt(jetzt), angelegt_von=self.kuerzel, schluessel=schluessel, dateien=liste,
                 kurz=kurztext(k.get("kurz", "")), eingang_id=eid)
        if isinstance(k.get("eingang"), datetime.datetime):
            k["eingang"] = _jetzt(k["eingang"].replace(tzinfo=None))
        return st, k

    def _fertigstellen(self, st, o, kopf=None):
        """Vorbereitungsordner st in den Aktenordner o bringen; wiederholbar und von jedem Zwischenstand aus
        (C-2026-003 F-1, 03.12.2026). Reihenfolge: Dateien (ganzer Ordner per Umbenennen, liegt dort schon ein Ordner
        Dateien, dann Datei für Datei: gleicher Inhalt nur einmal, anderer Inhalt unter freiem Namen und im Kopf
        nachgetragen), dann prüfen, ob jede Datei des Kopfs in o liegt (nach dem Zusammenführen und im Wiederanlauf
        mit Prüfsumme), dann Verlauf und zuletzt der Kopf (in der Ordnerablage gilt die Akte erst mit ihm, also erst
        vollständig). st wird nur geleert, wenn alles geprüft ist, und nur Eintrag für Eintrag (nie rmtree).
        kopf: Kopf der Akte (Vorgabe: aus st bzw. o). Ergebnis: True = fertig, False = Prüfung fehlgeschlagen (st
        bleibt mit diagnose.txt stehen). OSError bei Netz-/Zugriffsfehlern (st bleibt, nächster Versuch)."""
        o.mkdir(parents=True, exist_ok=True)
        if kopf is None:
            kopf = _json_lesen(st / KOPF) or _json_lesen(o / KOPF) or {}
        q, z = st / DATEIEN, o / DATEIEN
        ganz = False
        if q.is_dir() and not z.exists():
            try:
                q.rename(z)
                ganz = True
            except FileNotFoundError:
                pass                    # ein anderer Platz war schneller
            except OSError:
                pass                    # z. B. Virenscanner hält den Ordner: Datei für Datei
        umbenannt = _json_lesen(st / UMBENANNT) or {}   # aus einem abgebrochenen Versuch (Codex #786)
        if q.is_dir():
            umbenannt = self._dateien_zusammenfuehren(q, z, st / UMBENANNT, umbenannt)
        if umbenannt:
            kopf = self._kopf_umbenennen(st, o, kopf, umbenannt)
        fehlt = self._dateien_pruefen(o, kopf, genau=not ganz)
        if fehlt:
            self._eingang_befund(st, f"Akte {kopf.get('nr', '?')}: Dateien fehlen oder weichen ab (Prüfsumme): "
                                     + ", ".join(fehlt))
            return False
        for v in sorted(st.glob("verlauf_*.jsonl")):
            if not (o / v.name).exists():
                os.replace(v, o / v.name)
        if (st / KOPF).exists() and not (o / KOPF).exists():
            os.replace(st / KOPF, o / KOPF)
        self._eingang_leeren(st)
        return True

    @staticmethod
    def _dateien_zusammenfuehren(q, z, merker, umbenannt=None):
        """Dateien aus q einzeln nach z bringen (z gibt es schon, z. B. Nachtrag während eines Abbruchs). Gleicher
        Inhalt: Quelle entfällt (geprüft); anderer Inhalt unter gleichem Namen: freier Name. Jeder freie Name steht
        in merker (umbenannt.json im Vorbereitungsordner), bevor die Datei wandert: bricht es danach ab, findet der
        nächste Versuch die Zuordnung für den Kopf. Ergebnis: {alter relativer Pfad: neuer} für umbenannte Dateien
        (mit denen aus umbenannt)."""
        umbenannt = dict(umbenannt or {})
        for f in sorted(p for p in q.rglob("*") if p.is_file()):
            rel = f.relative_to(q)
            ziel = z / rel
            ziel.parent.mkdir(parents=True, exist_ok=True)
            try:
                if ziel.exists():
                    if pruefsumme(ziel) == pruefsumme(f):
                        f.unlink()
                        continue
                    ziel = _frei(ziel)
                    umbenannt[rel.as_posix()] = ziel.relative_to(z).as_posix()
                    _json_schreiben(merker, umbenannt)
                os.replace(f, ziel)
            except FileNotFoundError:
                continue                # ein anderer Platz hat sie gerade gebracht
        return umbenannt

    def _kopf_umbenennen(self, st, o, kopf, umbenannt):
        """Kopf auf die beim Zusammenführen vergebenen freien Namen umstellen und speichern."""
        k = dict(kopf)
        neu = []
        for d in k.get("dateien") or []:
            d = dict(d)
            alt = d.get("datei", d.get("name"))
            if alt in umbenannt:
                d["datei"] = umbenannt[alt]
                if "/" not in umbenannt[alt]:
                    d["name"] = umbenannt[alt]
            neu.append(d)
        k["dateien"] = neu
        self._kopf_speichern(st, o, k)
        return k

    def _kopf_speichern(self, st, o, kopf):
        """Geänderten Kopf ablegen: dort, wo er gerade liegt (Vorbereitungs- oder Aktenordner)."""
        _json_schreiben(o / KOPF if (o / KOPF).exists() else st / KOPF, kopf)
        self._cache.pop(o, None)

    @staticmethod
    def _dateien_pruefen(o, kopf, genau=True):
        """Liegt jede Datei des Kopfs im Aktenordner? genau: mit Prüfsumme (sonst Größe; nach dem atomaren
        Umbenennen des ganzen Ordners genügt das). Ergebnis: Liste fehlender/abweichender Dateien."""
        fehlt = []
        for d in kopf.get("dateien") or []:
            if not isinstance(d, dict) or d.get("gesperrt") and not d.get("datei"):
                continue                # ausführbarer Anhang: nur genannt, nie gespeichert
            rel = d.get("datei", d.get("name"))
            p = o / DATEIEN / rel
            try:
                if genau and d.get("sha256"):
                    gut = pruefsumme(p) == d["sha256"]
                else:
                    gut = p.is_file() and (d.get("groesse") is None or p.stat().st_size == d["groesse"])
            except OSError:
                gut = False
            if not gut:
                fehlt.append(str(rel))
        return fehlt

    @staticmethod
    def _eingang_leeren(st):
        """Geleerten Vorbereitungsordner entfernen: nur Zuordnung/Befund und leere Ordner, Eintrag für Eintrag.
        Liegt noch eine unbekannte Datei darin, bleibt er stehen."""
        for n in (ZIEL, DIAGNOSE, UMBENANNT, KOPF + ".neu", ZIEL + ".neu", UMBENANNT + ".neu"):
            (st / n).unlink(missing_ok=True)
        for d in sorted((p for p in st.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
            try:
                d.rmdir()
            except OSError:
                pass
        try:
            st.rmdir()
        except FileNotFoundError:
            pass
        except OSError:
            pass                        # unbekannter Rest: bleibt, wird beim nächsten Aufräumen gemeldet

    def _eingang_befund(self, st, text):
        """Unklarer Zustand: nichts löschen, Befund in den Ordner schreiben (einmal) und ins Protokoll."""
        try:
            if not (st / DIAGNOSE).exists():
                (st / DIAGNOSE).write_text(f"{_jetzt()} {self.kuerzel} {self.platz}: {text}\n", encoding="utf-8")
        except OSError:
            pass
        from . import protokoll
        protokoll.warnung(f"Anfragen-Eingang {st.name}: {text}")

    def _eingang_sperren(self, st):
        """Genau ein Platz bearbeitet einen Vorbereitungsordner (Sperrdatei neben dem Ordner, damit dessen Alter
        stimmt). Eine Sperre älter als AUFRAEUMEN_MIN stammt von einem Absturz und wird übernommen."""
        sperre = st.with_name(st.name + ".sperre")
        if _exklusiv(sperre, f"{self.kuerzel}|{self.platz}|{_jetzt()}"):
            return True
        if self._reservierung_alter(sperre) < AUFRAEUMEN_MIN * 60:
            return False
        try:
            sperre.rename(sperre.with_name(f"{sperre.name}.alt-{uuid.uuid4().hex[:8]}"))
        except FileNotFoundError:
            pass
        for p in st.parent.glob(f"{st.name}.sperre.alt-*"):
            p.unlink(missing_ok=True)
        return _exklusiv(sperre, f"{self.kuerzel}|{self.platz}|{_jetzt()}")

    @staticmethod
    def _eingang_freigeben(st):
        st.with_name(st.name + ".sperre").unlink(missing_ok=True)

    def _akte_zur_eingang_id(self, eid):
        """Akte, deren Kopf diesen Vorbereitungsordner nennt (auch für Abbrüche älterer Versionen ohne ziel.json)."""
        return next((a for a in self.alle() if a.kopf.get("eingang_id") == eid), None)

    def _eingang_beiseite(self, st, grund, kopf=None):
        """Nie einer Akte zugeordnete Vorbereitung (Abbruch vor dem Kopf): nicht löschen, sondern nach _eingang_rest
        legen (mit Grund); die Reservierung dieses Versuchs wird frei, damit die Mail sofort neu angelegt werden kann.
        """
        rest = self.wurzel / EINGANG_REST
        rest.mkdir(parents=True, exist_ok=True)
        ziel = _frei(rest / st.name)
        try:
            st.rename(ziel)
        except FileNotFoundError:
            return
        try:
            (ziel / "grund.txt").write_text(f"{_jetzt()} {self.kuerzel} {self.platz}: {grund}\n", encoding="utf-8")
        except OSError:
            pass
        schl = (kopf or {}).get("schluessel")
        if schl:
            self._reservierung_frei(schl, st.name)

    def _reservierung_frei(self, schluessel, eid):
        """Reservierung genau dieses Versuchs beiseitelegen (Inhalt ?<Kennung>|…), nie die eines anderen."""
        sdatei = self.wurzel / SCHLUESSEL / f"{schluessel}.akte"
        try:
            if sdatei.read_text(encoding="utf-8").strip().startswith(f"?{eid}|"):
                sdatei.rename(sdatei.with_name(f"{sdatei.name}.verwaist-{uuid.uuid4().hex[:8]}"))
        except OSError:
            pass

    def _akte_zum_schluessel(self, schluessel):
        """Akte, deren Kopf diesen Doppel-Schlüssel trägt (Wiederanlauf: Akte da, Schlüssel noch ohne Nummer)."""
        return next((a for a in self.alle() if a.kopf.get("schluessel") == schluessel), None)

    def _eingang_vermerken(self, akte, jetzt=None):
        """Ereignis „eingegangen“ nachholen, falls es nach einem Abbruch fehlt."""
        if not any(e.get("aktion") == EINGEGANGEN for e in akte.verlauf):
            self.ereignis(akte, EINGEGANGEN, neu=akte.kopf.get("quelle", ""), jetzt=jetzt)
            return self.neu_lesen(akte)
        return akte

    def eingang_aufraeumen(self, jetzt=None):
        """Wiederanlauf (C-2026-003 F-1, 03.12.2026): jeden Vorbereitungsordner älter als AUFRAEUMEN_MIN (jüngere
        bearbeitet vielleicht noch ein anderer Platz) genau einer Akte zuordnen und fertigstellen. Zuordnung über
        ziel.json bzw. den Kopf im Ordner, sonst über die Akte, deren Kopf die Kennung (eingang_id) trägt.
        Nie einer Akte zugeordnet (Abbruch vor dem Kopf) und älter als ALT_STD: nach _eingang_rest (nicht löschen).
        Widersprüchliche oder beschädigte Angaben: Befund (diagnose.txt, Protokoll), Ordner bleibt. Je Ordner arbeitet
        genau ein Platz (Sperre). Ergebnis: Anzahl fertiggestellter Akten."""
        e = self.wurzel / EINGANG
        try:
            ordner = [p for p in e.iterdir() if p.is_dir()]
        except OSError:
            return 0
        jetzt_s, n = time.time(), 0
        for st in ordner:
            try:
                alter = jetzt_s - st.stat().st_mtime
            except OSError:
                continue
            if alter < AUFRAEUMEN_MIN * 60 or (st / DIAGNOSE).exists() or not self._eingang_sperren(st):
                continue
            try:
                n += self._eingang_heilen(st, alter, jetzt)
            except OSError:
                continue                # Netz/Zugriff: nächster Versuch
            finally:
                self._eingang_freigeben(st)
        return n

    def _eingang_heilen(self, st, alter, jetzt):
        """Einen Vorbereitungsordner (gesperrt) zuordnen und fertigstellen. Ergebnis: 1 = Akte fertiggestellt."""
        eid = st.name
        angaben, kaputt = [], []
        for n in (ZIEL, KOPF):
            if (st / n).exists():
                d = _json_lesen(st / n)
                if not isinstance(d, dict):
                    kaputt.append(f"{n} nicht lesbar")
                    continue
                if d.get("eingang_id") not in (None, eid):
                    kaputt.append(f"{n} nennt fremde Kennung {d.get('eingang_id')}")
                    continue
                angaben.append(d)
        nummern = {str(d.get("nr")) for d in angaben if d.get("nr")}
        if len(nummern) > 1:
            kaputt.append("ziel.json und kopf.json nennen verschiedene Akten: " + ", ".join(sorted(nummern)))
        nr = next(iter(nummern)) if len(nummern) == 1 else ""
        if nr and not NUMMER.match(nr):
            kaputt.append(f"ungültige Nummer {nr!r}")
            nr = ""
        kopf = next((d for d in angaben if d.get("dateien") is not None), None)
        akte = self.lesen(nr) if nr and not kaputt else None
        if akte is None:
            akte = self._akte_zur_eingang_id(eid)          # auch: Abbruch einer älteren Version ohne ziel.json
            if akte is not None and nr and akte.nr != nr:
                kaputt.append(f"Kennung gehört zu {akte.nr}, Angaben nennen {nr}")
        if akte is not None and akte.kopf.get("eingang_id") != eid:
            kaputt.append(f"Akte {akte.nr} gehört zu einer anderen Vorbereitung")
        if kaputt:
            self._eingang_befund(st, "; ".join(kaputt))
            return 0
        if akte is not None:
            if not self._fertigstellen(st, akte.pfad, akte.kopf):
                return 0
        elif nr and kopf is not None and (st / KOPF).exists() and self._ohne_kopf(nr):
            if not self._fertigstellen(st, self.ordner(nr), kopf):     # Ordnerablage: Kopf noch nicht umbenannt
                return 0
        else:
            if alter >= ALT_STD * 3600:
                self._eingang_beiseite(st, "Anlegen vor dem Kopf abgebrochen, keiner Akte zugeordnet",
                                       kopf or next(iter(angaben), None))
            return 0
        akte = self.lesen(akte.nr if akte is not None else nr)
        if akte is None:
            return 0
        self._schluessel_nachtragen(akte)
        self._eingang_vermerken(akte, jetzt=jetzt)
        return 1

    def ordner(self, nr):
        """Aktenordner zur Nummer."""
        return self.wurzel / NUMMER.match(nr).group(1) / nr

    def _ohne_kopf(self, nr):
        """Ordnerablage: Nummer schon vergeben (Ordner da), aber noch ohne Kopf, also abgebrochen kurz vor dem
        Fertigstellen; dann wird aus dem Vorbereitungsordner fertiggestellt."""
        o = self.ordner(nr)
        return o.is_dir() and not (o / KOPF).exists()

    def _schluessel_nachtragen(self, akte):
        """Doppel-Schlüssel der Akte auf ihre Nummer setzen, wenn er noch eine Reservierung ist."""
        schl = akte.kopf.get("schluessel")
        if not schl:
            return
        sdatei = self.wurzel / SCHLUESSEL / f"{schl}.akte"
        try:
            inhalt = sdatei.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            sdatei.parent.mkdir(parents=True, exist_ok=True)
            _exklusiv(sdatei, akte.nr)
            return
        # nur die eigene Reservierung (bzw. eine leere aus älteren Versionen) ersetzen, nie die eines neuen Versuchs
        if not inhalt or inhalt.startswith(f"?{akte.kopf.get('eingang_id') or '-'}|"):
            sdatei.write_text(akte.nr, encoding="utf-8")

    def _reservierung_alter(self, sdatei):
        try:
            return time.time() - sdatei.stat().st_mtime
        except OSError:
            return 0

    def _belegt(self, schluessel, jetzt):
        """Schlüssel schon vergeben: vorhandene Akte (auch über den Kopf geheilt), sonst eine Reservierung ohne Akte.
        Junge Reservierung: ein anderer Platz legt gerade an (AblageFehler, später erneut). Verwaiste (älter als
        VERWAIST_MIN, Absturz): genau ein Platz übernimmt sie (atomares Umbenennen). Ergebnis: Akte oder None (frei,
        bitte erneut anlegen)."""
        nr = self.schluessel_akte(schluessel)
        if nr:
            a = self.lesen(nr)
            if a is not None:
                return a
        sdatei = self.wurzel / SCHLUESSEL / f"{schluessel}.akte"
        a = self._akte_zum_schluessel(schluessel)
        if a is not None:
            self._schluessel_nachtragen(a)
            return self._eingang_vermerken(a, jetzt=jetzt)
        if self._reservierung_alter(sdatei) < VERWAIST_MIN * 60:
            raise AblageFehler("Die Anfrage wird gerade angelegt (anderer Arbeitsplatz oder letzter Versuch); "
                               "nächster Versuch beim nächsten Abruf.")
        try:
            sdatei.rename(sdatei.with_name(f"{sdatei.name}.verwaist-{uuid.uuid4().hex[:8]}"))
        except FileNotFoundError:
            pass                    # ein anderer Platz war schneller
        return None

    def anlegen(self, kopf, dateien, schluessel, jetzt=None, _wieder=False):
        """Neue Akte aus kopf (dict) und den Eingangsdateien (Pfade, werden kopiert). schluessel verhindert doppelte
        Akten (SHA-256 der Leitdatei, später die Nachrichten-ID aus Outlook); gibt es ihn schon, kommt die vorhandene
        Akte zurück. Ergebnis: (Akte, neu angelegt?). AblageFehler, wenn ein anderer Platz gerade dieselbe Anfrage
        anlegt.

        Wiederanlauf (Paket 1a C-2026-001, 03.12.2026): Dateien erst in _eingang/<Kennung>, dann Schlüssel
        reservieren, Nummer, Kopf (ab hier gilt die Akte), Dateien umbenennen, Schlüssel = Nummer, „eingegangen“.
        Bricht es dazwischen ab, heilt der nächste Versuch: Akte über den Kopf gefunden → Schlüssel nachtragen;
        Reservierung ohne Akte älter als VERWAIST_MIN → übernehmen; Vorbereitungsordner → eingang_aufraeumen."""
        jetzt = jetzt or datetime.datetime.now()
        schluessel = _sauber(schluessel)[:120]
        sd = self.wurzel / SCHLUESSEL
        sd.mkdir(parents=True, exist_ok=True)
        sdatei = sd / f"{schluessel}.akte"
        self.eingang_aufraeumen(jetzt=jetzt)
        nr = self.schluessel_akte(schluessel)
        if nr and self.lesen(nr) is not None:
            return self.lesen(nr), False
        st, k = self._vorbereiten(kopf, dateien, schluessel, jetzt)
        self._eingang_sperren(st)
        try:
            if not _exklusiv(sdatei, f"?{k['eingang_id']}|{self.kuerzel}|{self.platz}|{_jetzt()}"):
                shutil.rmtree(st, ignore_errors=True)       # eigene, nie zugeordnete Kopie
                a = self._belegt(schluessel, jetzt)
                if a is not None:
                    return a, False
                if _wieder:
                    raise AblageFehler("Anfrage konnte nicht angelegt werden (Reservierung belegt).")
                return self.anlegen(kopf, dateien, schluessel, jetzt=jetzt, _wieder=True)
            try:
                o = self._neue_nummer(jetzt.year)
                k["nr"] = o.name
                # C-2026-003 F-1: Zuordnung zuerst, dann „eingegangen“ und Kopf im Vorbereitungsordner; alles wandert
                # beim Fertigstellen mit, der Kopf zuletzt (genau ein Eingangsereignis, auch nach Abbrüchen)
                _json_schreiben(st / ZIEL, dict(nr=o.name, eingang_id=k["eingang_id"], schluessel=schluessel,
                                                kuerzel=self.kuerzel, platz=self.platz, zeit=_jetzt()))
                e = dict(zeit=_jetzt(jetzt), kuerzel=self.kuerzel, platz=self.platz, aktion=EINGEGANGEN, nr=1,
                         neu=k.get("quelle", ""))
                (st / f"verlauf_{_sauber(self.kuerzel)}.jsonl").write_text(
                    json.dumps(e, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
                _json_schreiben(st / KOPF, k)
            except BaseException:
                sdatei.unlink(missing_ok=True)
                shutil.rmtree(st, ignore_errors=True)       # Kopf nie im Aktenordner: nichts zugeordnet
                raise
            if not self._fertigstellen(st, o, k):
                raise AblageFehler(f"Anfrage {o.name}: Dateien nach dem Kopieren unvollständig (siehe Protokoll).")
            sdatei.write_text(o.name, encoding="utf-8")
        finally:
            self._eingang_freigeben(st)
        return self._akte_lesen(o), True

    def _eingang_vorher(self, akte):
        """Liegen die Eingangsdateien der Akte noch im Vorbereitungsordner (Abbruch), sie vor einem Nachtrag
        fertigstellen, damit beide nicht um denselben Namen streiten (C-2026-003 F-1)."""
        eid = akte.kopf.get("eingang_id")
        st = self.wurzel / EINGANG / str(eid or "")
        if not eid or not st.is_dir() or not self._eingang_sperren(st):
            return
        try:
            self._fertigstellen(st, akte.pfad, akte.kopf)
        except OSError:
            pass
        finally:
            self._eingang_freigeben(st)

    def dateien_dazu(self, akte, pfade, jetzt=None, **weitere):
        """Später gekommene Dateien (Nachtrag) in die Akte kopieren, gleiche Inhalte nur einmal. weitere: zusätzliche
        Felder im Ereignis (antwort=True bei einer Antwort des Kunden, nachrichten_id aus Outlook). Ergebnis: neue
        Namen."""
        neu = self.kopieren(akte, pfade, herkunft=weitere.pop("herkunft", None))
        if neu:
            self.ereignis(akte, DATEI_DAZU, dateien=neu, jetzt=jetzt, **weitere)
        elif (weitere.get("nachrichten_id") and weitere["nachrichten_id"] not in akte.stand["mids"]) or \
                (weitere.get("internet_id") and weitere["internet_id"] not in akte.stand["internet_ids"]):
            # 24.11.2026: gleicher Inhalt schon in der Akte (z. B. dieselbe Mail auf zweitem Weg), die Outlook-Mail
            # muss trotzdem zur Akte gehören, sonst wird sie nie verschoben und bei jedem Abruf neu geholt
            weitere.pop("antwort", None)
            self.ereignis(akte, DATEI_DAZU, dateien=[], jetzt=jetzt, **weitere)
        return [d["name"] for d in neu]

    def kopieren(self, akte, pfade, herkunft=None, vorhanden=None):
        """Dateien in den Ordner Dateien der Akte kopieren (ohne Ereignis): gleiche Inhalte nur einmal, erst unter
        vorläufigem Namen und erst nach geprüfter Prüfsumme unter dem richtigen (ein Netzabbruch hinterlässt nie eine
        halbe Datei; liegt von einem abgebrochenen Versuch schon dieselbe Datei da, wird sie genommen). Anhänge von
        Mails werden ausgepackt. herkunft: dict für jeden Eintrag (Quelle, alte Anfrage …); je Mail kommen Von, An,
        Datum und Betreff dazu. Ergebnis: neue Einträge (wie im Kopf). OSError bei Netzabbruch."""
        self._eingang_vorher(akte)
        if vorhanden is None:
            vorhanden = {d.get("sha256") for d in akte.dateien(mit_weg=True) if d.get("sha256")}
            vorhanden -= {d.get("sha256") for d in akte.dateien(mit_weg=True) if d.get("weg")}
        neu = []
        (akte.pfad / DATEIEN).mkdir(parents=True, exist_ok=True)
        for p in map(Path, pfade):
            try:
                h = pruefsumme(p)
            except OSError:
                continue
            if h in vorhanden:
                continue
            z = akte.pfad / DATEIEN / p.name
            if not (z.exists() and pruefsumme(z) == h):
                z = _frei(z)
                tmp = z.with_name(f".{z.name}.{os.getpid()}.teil")
                try:
                    shutil.copy2(p, tmp)
                    if pruefsumme(tmp) != h:
                        raise OSError(f"{p.name}: Kopie unvollständig")
                    tmp.replace(z)
                finally:
                    tmp.unlink(missing_ok=True)
            vorhanden.add(h)
            e = dict(name=z.name, art=art(z.name), groesse=z.stat().st_size, sha256=h)
            if herkunft:
                e["herkunft"] = dict(herkunft)
            if e["art"] == "mail":
                e.setdefault("herkunft", {}).update(mail_herkunft(z))
            neu.append(e)
        if neu:
            aus = anhaenge_auspacken(akte.pfad / DATEIEN, neu, vorhanden)
            for e in aus:
                if herkunft:
                    e["herkunft"] = dict(herkunft)
            neu += aus
        return neu

    def schluessel_setzen(self, schluessel, nr):
        """Doppel-Schlüssel auf eine vorhandene Akte zeigen lassen (Antwort des Kunden: dieselbe Mail nie zweimal)."""
        sd = self.wurzel / SCHLUESSEL
        sd.mkdir(parents=True, exist_ok=True)
        return _exklusiv(sd / f"{_sauber(schluessel)[:120]}.akte", nr)

    def viren_pruefen(self, akte, exe=None, ausfuehren=None, jetzt=None):
        """Ungeprüfte Dateien der Akte mit dem Windows-Virenschutz prüfen; ein Fund wird gesperrt (Datei bekommt die
        Endung .gesperrt, nichts wird gelöscht). Ohne Virenschutz: nichts (bleibt „nicht geprüft“). Ergebnis:
        {Name: Ergebnis} der geprüften Dateien."""
        from . import virenpruefung as vp
        akte = self.neu_lesen(akte)
        offen = akte.ungeprueft()
        if not offen or (exe is None and ausfuehren is None and vp.programm() is None):
            return {}
        erg = vp.pruefen([d["pfad"] for d in offen], exe=exe or vp.programm(), ausfuehren=ausfuehren)
        werte = {}
        for d in offen:
            r = erg.get(d["pfad"], vp.UNGEPRUEFT)
            if r == vp.UNGEPRUEFT:
                continue
            werte[d.get("datei", d["name"])] = r
            if r == vp.FUND:
                try:
                    d["pfad"].replace(d["pfad"].with_name(d["pfad"].name + ".gesperrt"))
                except OSError:
                    pass                # der Virenschutz hat sie schon weggenommen
        if werte:
            self.ereignis(akte, VIREN, dateien=werte, jetzt=jetzt, sicher=True)
        return werte

    def sperre_aufheben(self, akte, namen=None, grund="", jetzt=None):
        """Sperre nach einem Fund aufheben (Fehlalarm): die Datei verliert die Endung .gesperrt und ist wieder nutzbar,
        im Verlauf steht wer, wann und warum. namen: Dateien der Akte (Vorgabe alle gesperrten). Ergebnis: Namen."""
        from . import virenpruefung as vp
        akte = self.neu_lesen(akte)
        funde = [d for d in akte.dateien() if d["viren"] == vp.FUND
                 and (namen is None or d.get("datei", d["name"]) in namen)]
        werte = {}
        for d in funde:
            gesperrt = d["pfad"].with_name(d["pfad"].name + ".gesperrt")
            try:
                if gesperrt.exists() and not d["pfad"].exists():
                    gesperrt.replace(d["pfad"])
            except OSError:
                continue
            werte[d.get("datei", d["name"])] = vp.FREIGEGEBEN
        if werte:
            self.ereignis(akte, VIREN, dateien=werte, jetzt=jetzt, sicher=True, grund=grund)
        return list(werte)

    # ---------------------------------------------- Verlauf
    def ereignis(self, akte, aktion, alt=None, neu=None, jetzt=None, **weitere):
        """Ein Ereignis an die eigene Verlaufsdatei der Akte anhängen. Ergebnis: das Ereignis."""
        v = akte.pfad / f"verlauf_{_sauber(self.kuerzel)}.jsonl"
        nr = sum(1 for e in akte.verlauf if e.get("kuerzel") == self.kuerzel) + 1
        e = dict(zeit=_jetzt(jetzt), kuerzel=self.kuerzel, platz=self.platz, aktion=aktion, nr=nr)
        if alt is not None:
            e["alt"] = alt
        if neu is not None:
            e["neu"] = neu
        e.update(weitere)
        with open(v, "a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
        akte.verlauf.append(e)
        akte.stand = stand_aus_verlauf(akte.verlauf)
        self._cache.pop(akte.pfad, None)
        return e

    # ---------------------------------------------- Aktionen
    def uebernehmen(self, akte, bearbeiter=None, jetzt=None):
        """Anfrage übernehmen: genau einer gewinnt (Sperrdatei exklusiv). bearbeiter: Kürzel (Vorgabe: ich).
        SchonUebernommen: ein anderer war schneller. Ergebnis: die Akte (neu gelesen)."""
        akte = self.neu_lesen(akte)
        if akte.status != NEU:
            raise SchonUebernommen(akte.bearbeiter, akte.stand["uebernommen_am"])
        bearbeiter = (bearbeiter or self.kuerzel).strip()
        sperre = akte.pfad / f"uebernahme_{akte.stand['generation']}.sperre"
        if not _exklusiv(sperre, f"{bearbeiter}|{self.kuerzel}|{_jetzt(jetzt)}"):
            k, z = "", ""
            for _ in range(20):         # der Gewinner schreibt seinen Namen gleich nach dem Anlegen hinein
                try:
                    k, _, z = sperre.read_text(encoding="utf-8").split("|", 2)
                    break
                except (OSError, ValueError):
                    time.sleep(0.05)
            raise SchonUebernommen(k, z)
        self.ereignis(akte, UEBERNOMMEN, neu=bearbeiter, generation=akte.stand["generation"], jetzt=jetzt)
        return self.neu_lesen(akte)

    def zuweisen(self, akte, an, jetzt=None):
        """Vorschlag: neue Anfrage einem Mitarbeiter zuweisen (an leer = aufheben). Bei einer übernommenen Anfrage
        ist das ein Bearbeiterwechsel."""
        akte = self.neu_lesen(akte)
        if akte.status != NEU:
            return self.bearbeiter_aendern(akte, an, jetzt=jetzt)
        if (an or "") != akte.stand["zugewiesen"]:
            self.ereignis(akte, ZUGEWIESEN, alt=akte.stand["zugewiesen"], neu=an or "", jetzt=jetzt)
        return self.neu_lesen(akte)

    def bearbeiter_aendern(self, akte, an, jetzt=None):
        if not an:
            raise AblageFehler("Bitte einen Bearbeiter wählen.")
        if akte.status == NEU:
            raise AblageFehler("Die Anfrage ist noch nicht übernommen.")
        if an != akte.bearbeiter:
            self.ereignis(akte, BEARBEITER, alt=akte.bearbeiter, neu=an, jetzt=jetzt)
        return self.neu_lesen(akte)

    def prioritaet(self, akte, wert, jetzt=None):
        if wert not in PRIORITAETEN:
            raise AblageFehler(f"Unbekannte Priorität: {wert}")
        if wert != akte.prioritaet:
            self.ereignis(akte, PRIORITAET, alt=akte.prioritaet, neu=wert, jetzt=jetzt)
        return self.neu_lesen(akte)

    def notiz(self, akte, text, jetzt=None):
        text = str(text or "").strip()
        if text:
            self.ereignis(akte, NOTIZ, neu=text, jetzt=jetzt)
        return self.neu_lesen(akte)

    def bearbeitungsstand(self, akte, text, jetzt=None):
        text = " ".join(str(text or "").split())
        if text != akte.stand["stand"]:
            self.ereignis(akte, STAND, alt=akte.stand["stand"], neu=text, jetzt=jetzt)
        return self.neu_lesen(akte)

    def angebot_verknuepfen(self, akte, nummer, jetzt=None, **werte):
        if nummer and nummer not in akte.stand["angebote"]:
            self.ereignis(akte, ANGEBOT, neu=nummer, jetzt=jetzt, **werte)
        return self.neu_lesen(akte)

    # ---------------------------------------------- Übergabe Anfrage → Angebot (Paket 2a C-2026-001)
    def _uebergabe_pfad(self, akte):
        return akte.pfad / f"{UEBERGABE}.sperre"

    def _uebergabe_lesen(self, akte):
        """Inhalt der Reservierung (Text) oder None, wenn es keine gibt."""
        p = self._uebergabe_pfad(akte)
        for _ in range(20):         # der Gewinner schreibt gleich nach dem Anlegen hinein
            try:
                t = p.read_text(encoding="utf-8")
            except FileNotFoundError:
                return None
            except OSError:
                t = ""
            if t:
                return t
            time.sleep(0.05)
        return ""

    def _uebergabe_anlegen(self, akte, inhalt):
        return _exklusiv(self._uebergabe_pfad(akte), inhalt)

    def _uebergabe_tauschen(self, akte, alt, neu):
        """Vergleichen und setzen: nur wer als Erster vom Stand alt weitergeht, gewinnt (exklusive Tauschdatei je
        altem Stand, auch auf Netzlaufwerken). Ergebnis: True = gesetzt."""
        p = self._uebergabe_pfad(akte)
        marke = p.with_name(f"{UEBERGABE}_{hashlib.sha256((alt or '').encode()).hexdigest()[:16]}.tausch")
        if not _exklusiv(marke, self.kuerzel):
            return False
        if (self._uebergabe_lesen(akte) or "") != (alt or ""):
            return False
        tmp = p.with_name(f"{p.name}.{os.getpid()}.neu")
        tmp.write_text(neu, encoding="utf-8")
        os.replace(tmp, p)
        return True

    def uebergabe(self, akte):
        """Aktuelle Reservierung der Akte als dict (zustand, id, kuerzel, platz, seit, frist_bis …) oder None."""
        roh = self._uebergabe_lesen(akte)
        try:
            return json.loads(roh) if roh else None
        except ValueError:
            return None

    def uebergabe_beginnen(self, akte, jetzt=None):
        """Übergabe der Anfrage in ein Angebot reservieren. Genau ein Platz gewinnt; die Reservierung ist sofort
        dauerhaft (eigene Datei bzw. eigene Transaktion), nicht erst mit dem Angebot. Ergebnis: dict mit id (Kennung
        für zusatz.uebergabe_id) und wiederanlauf=True, wenn eine abgebrochene Übergabe mit derselben Kennung
        fortgesetzt wird (dann erst nach dem schon angelegten Angebot suchen). UebergabeLaeuft: ein anderer Platz ist
        dabei und seine Frist läuft noch. Die eigene, abgestürzte Übergabe (gleiches Kürzel und gleicher Platz, nicht
        in diesem Programm) ist sofort übernehmbar."""
        jetzt = jetzt or datetime.datetime.now()
        for _ in range(5):
            roh = self._uebergabe_lesen(akte)
            try:
                alt = json.loads(roh) if roh else None
            except ValueError:
                alt = None
            if alt and alt.get("zustand") == LAEUFT:
                try:
                    frist = datetime.datetime.fromisoformat(alt.get("frist_bis") or "")
                except ValueError:
                    frist = jetzt
                eigen = (alt.get("kuerzel") == self.kuerzel and alt.get("platz") == self.platz
                         and alt.get("id") not in _UEBERGABEN_HIER)
                if not eigen and frist > jetzt:
                    raise UebergabeLaeuft(alt)
                neu = dict(alt, wiederanlauf=True)
            else:
                neu = dict(id=uuid.uuid4().hex)
            neu.update(zustand=LAEUFT, kuerzel=self.kuerzel, platz=self.platz, seit=_jetzt(jetzt),
                       frist_bis=_jetzt(jetzt + datetime.timedelta(minutes=UEBERGABE_FRIST_MIN)))
            text = json.dumps(neu, ensure_ascii=False, sort_keys=True)
            gesetzt = (self._uebergabe_anlegen(akte, text) if roh is None
                       else self._uebergabe_tauschen(akte, roh, text))
            if gesetzt:
                _UEBERGABEN_HIER.add(neu["id"])
                return dict(neu, _roh=text)
        raise AblageFehler("Die Übergabe in ein Angebot ist gerade umkämpft. Bitte noch einmal versuchen.")

    def uebergabe_ende(self, akte, ueb, nummer="", abgebrochen=False, jetzt=None):
        """Übergabe abschließen (Angebot angelegt und verknüpft) oder abbrechen (kein Angebot). Nur der Halter der
        Reservierung setzt sie (Vergleichen und setzen); hat nach Ablauf der Frist ein anderer übernommen, bleibt
        dessen Stand. Ergebnis: True = abgeschlossen."""
        _UEBERGABEN_HIER.discard(ueb.get("id"))
        neu = {k: v for k, v in ueb.items() if not k.startswith("_")}
        neu.update(zustand=ABGEBROCHEN if abgebrochen else FERTIG, ende=_jetzt(jetzt), nummer=nummer or "")
        return self._uebergabe_tauschen(akte, ueb.get("_roh") or "", json.dumps(neu, ensure_ascii=False,
                                                                               sort_keys=True))

    def uebergabe_verlaengern(self, akte, ueb, jetzt=None):
        """Frist der eigenen laufenden Übergabe verlängern, solange der Platz noch daran arbeitet (langer Prüfdialog,
        Codex #779): ohne Verlängerung konnte nach UEBERGABE_FRIST_MIN ein anderer Platz dieselbe Anfrage übernehmen
        und ein zweites Angebot anlegen. Vergleichen und setzen; hat inzwischen ein anderer übernommen, bleibt dessen
        Stand. Ergebnis: True = verlängert (ueb trägt den neuen Stand)."""
        jetzt = jetzt or datetime.datetime.now()
        neu = {k: v for k, v in ueb.items() if not k.startswith("_")}
        neu["frist_bis"] = _jetzt(jetzt + datetime.timedelta(minutes=UEBERGABE_FRIST_MIN))
        neu["verlaengert"] = int(neu.get("verlaengert") or 0) + 1    # jeder Stand einmalig (Tauschmarke je Stand)
        text = json.dumps(neu, ensure_ascii=False, sort_keys=True)
        if not self._uebergabe_tauschen(akte, ueb.get("_roh") or "", text):
            return False
        ueb.update(frist_bis=neu["frist_bis"], verlaengert=neu["verlaengert"], _roh=text)
        return True

    @staticmethod
    def uebergabe_loslassen(ueb):
        """Nach einem Fehler mitten in der Übergabe: Reservierung stehen lassen (Frist läuft), aber für den
        Wiederanlauf an diesem Platz sofort freigeben (dieselbe Kennung findet das evtl. schon angelegte Angebot)."""
        _UEBERGABEN_HIER.discard((ueb or {}).get("id"))

    def erledigen(self, akte, jetzt=None):
        akte = self.neu_lesen(akte)
        if akte.status != BEARBEITUNG:
            raise AblageFehler("Nur eine Anfrage in Bearbeitung lässt sich als erledigt markieren.")
        self.ereignis(akte, ERLEDIGT_A, jetzt=jetzt)
        return self.neu_lesen(akte)

    def wieder_oeffnen(self, akte, jetzt=None):
        akte = self.neu_lesen(akte)
        if akte.status != ERLEDIGT:
            raise AblageFehler("Die Anfrage ist nicht erledigt.")
        self.ereignis(akte, WIEDER, jetzt=jetzt)
        return self.neu_lesen(akte)

    def zurueckgeben(self, akte, jetzt=None):
        """Übernommene Anfrage zurück nach Neu (danach kann sie wieder jemand übernehmen)."""
        akte = self.neu_lesen(akte)
        if akte.status != BEARBEITUNG:
            raise AblageFehler("Nur eine Anfrage in Bearbeitung lässt sich zurückgeben.")
        self.ereignis(akte, ZURUECK, alt=akte.bearbeiter, jetzt=jetzt)
        return self.neu_lesen(akte)

    # ---------------------------------------------- Paket 6
    def rueckfrage(self, akte, text, jetzt=None, fehlt=(), nachfassen=False):
        """Rückfrage an den Kunden vermerkt (die Mail öffnet die Seite in Outlook): Ampel ruht bis zur Antwort.
        fehlt: die erfragten Angaben (anfrage_erkennung.FEHLT); nachfassen: Erinnerung an eine offene Rückfrage."""
        akte = self.neu_lesen(akte)
        if nachfassen and not akte.stand.get("rueckfrage"):
            raise AblageFehler("Es ist keine Rückfrage offen.")
        extra = dict(nachfassen=True) if nachfassen else dict(fehlt=[str(k) for k in fehlt or ()])
        self.ereignis(akte, RUECKFRAGE, neu=str(text or "")[:2000], jetzt=jetzt, **extra)
        return self.neu_lesen(akte)

    def antwort_erhalten(self, akte, jetzt=None):
        """Antwort des Kunden von Hand vermerkt (z. B. am Telefon): auf eine Rückfrage oder (C-2026-003 F-2) auf ein
        versendetes Angebot bzw. während „wartet auf Kunde“."""
        akte = self.neu_lesen(akte)
        s = akte.stand
        if not (s.get("rueckfrage") or (s.get("warten") or {}).get("art") == "kunde"
                or (s.get("versendet") and akte.status != ERLEDIGT)):
            raise AblageFehler("Es ist keine Rückfrage offen.")
        self.ereignis(akte, ANTWORT_DA, jetzt=jetzt)
        return self.neu_lesen(akte)

    def warten(self, akte, art, bis=None, grund="", jetzt=None):
        """Ausdrücklicher Wartezustand (Paket 3 C-2026-001): art in WARTEN_ARTEN, bis = Wiedervorlage (Datum oder
        None), grund = Text. art leer = Warten beendet. Ergebnis: die Akte."""
        akte = self.neu_lesen(akte)
        if art and art not in WARTEN_ARTEN:
            raise AblageFehler(f"Unbekannter Wartezustand: {art}")
        if akte.status == ERLEDIGT:
            raise AblageFehler("Die Anfrage ist erledigt.")
        if not art and not akte.stand.get("warten"):
            return akte
        extra = dict(bis=bis.isoformat() if hasattr(bis, "isoformat") else str(bis or ""),
                     grund=" ".join(str(grund or "").split())[:300]) if art else {}
        self.ereignis(akte, WARTEN, neu=art or "", jetzt=jetzt, **extra)
        return self.neu_lesen(akte)

    def abwesenheit_setzen(self, kuerzel, von=None, bis=None, vertretung="", jetzt=None):
        """Abwesenheit eines Mitarbeiters mit Vertretung (Paket 3 C-2026-001), für alle Plätze sichtbar (Datei im
        Aktenordner, auch im Server- und Notbetrieb). von/bis: Datum; ohne von = aufheben."""
        kuerzel = str(kuerzel or "").strip()
        if not kuerzel:
            raise AblageFehler("Bitte ein Kürzel angeben.")
        if von and bis and bis < von:
            raise AblageFehler("„bis“ liegt vor „von“.")
        if vertretung and str(vertretung).strip() == kuerzel:
            raise AblageFehler("Die Vertretung muss ein anderer Mitarbeiter sein.")
        o = self.wurzel / ABWESEND
        o.mkdir(parents=True, exist_ok=True)
        p = o / f"{_sauber(kuerzel)}.json"
        if not von:
            p.unlink(missing_ok=True)
            return None
        d = dict(kuerzel=kuerzel, von=von.isoformat(), bis=(bis or von).isoformat(),
                 vertretung=str(vertretung or "").strip(), gesetzt_von=self.kuerzel, gesetzt_am=_jetzt(jetzt))
        _json_schreiben(p, d)
        return d

    def abwesenheiten(self):
        """{Kürzel: dict(von, bis (date), vertretung, …)} aller eingetragenen Abwesenheiten."""
        out = {}
        try:
            dateien = sorted((self.wurzel / ABWESEND).glob("*.json"))
        except OSError:
            return out
        for p in dateien:
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                d["von"], d["bis"] = (datetime.date.fromisoformat(d["von"]), datetime.date.fromisoformat(d["bis"]))
                out[d["kuerzel"]] = d
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return out

    # ---------------------------------------------- Paket 5
    def aussortieren(self, akte, grund, jetzt=None):
        """Keine Anfrage (Werbung, Rechnung …): die Akte kommt mit Grund nach Erledigt (Filter „Keine Anfrage“), in
        Outlook nach „Erledigt“. Nichts wird gelöscht; „Wieder öffnen“ holt sie zurück."""
        akte = self.neu_lesen(akte)
        if akte.status == ERLEDIGT:
            raise AblageFehler("Die Anfrage ist schon erledigt.")
        self.ereignis(akte, AUSSORTIERT, neu=" ".join(str(grund or "").split()) or "Sonstiges", jetzt=jetzt)
        return self.neu_lesen(akte)

    def loeschen(self, akte, grund="", jetzt=None):
        """Anfrage löschen (Patrick 24.11.2026): in den Ordner „Gelöscht“, aus allen anderen Listen und Zählern
        heraus, Status Erledigt (Outlook legt die Mail nach Erledigt). Die Akte mit ihren Dateien bleibt liegen, damit
        dieselbe Mail oder Datei nicht als neue Anfrage zurückkommt; „Wiederherstellen“ holt sie zurück."""
        akte = self.neu_lesen(akte)
        if akte.geloescht:
            raise AblageFehler("Die Anfrage ist schon gelöscht.")
        self.ereignis(akte, GELOESCHT, alt=akte.status, neu=grund, jetzt=jetzt)
        return self.neu_lesen(akte)

    def wiederherstellen(self, akte, jetzt=None):
        """Gelöschte Anfrage zurück in ihren alten Ordner (Neu, In Bearbeitung oder Erledigt)."""
        akte = self.neu_lesen(akte)
        if not akte.geloescht:
            raise AblageFehler("Die Anfrage ist nicht gelöscht.")
        self.ereignis(akte, WIEDERHERGESTELLT, neu=akte.stand.get("status_vor_loeschen") or NEU, jetzt=jetzt)
        return self.neu_lesen(akte)

    def vormessung_merken(self, akte, text, stempel, jetzt=None):
        """Ergebnis der Vormessung in den Verlauf (einmal je Dateistand, alle Plätze sehen es)."""
        akte = self.neu_lesen(akte)
        if (akte.stand["vormessung"], akte.stand["vormessung_stempel"]) != (text, stempel):
            self.ereignis(akte, VORMESSUNG, neu=text, stempel=stempel, jetzt=jetzt)
        return self.neu_lesen(akte)

    def vormessung_nehmen(self, akte, stempel, frei_nach_min=30):
        """Nur ein Platz misst eine Akte: Sperrdatei je Dateistand (nach frei_nach_min Minuten verfällt sie, falls der
        messende Platz abgestürzt ist). Ergebnis: True = dieser Platz misst."""
        sp = akte.pfad / f"vormessung_{_sauber(stempel)[:40]}.sperre"
        if _exklusiv(sp, f"{self.kuerzel}|{self.platz}"):
            return True
        try:
            alt = time.time() - sp.stat().st_mtime > frei_nach_min * 60
        except OSError:
            return False
        if alt:
            sp.unlink(missing_ok=True)
            return _exklusiv(sp, f"{self.kuerzel}|{self.platz}")
        return False

    def mail_vorbereitet(self, akte, nummer, an="", status="", kennung="", jetzt=None):
        """Angebots-Mail vorbereitet (an Outlook übergeben bzw. als Datei gespeichert), noch nicht gesendet: Angebot
        verknüpfen und im Verlauf vermerken; die Anfrage bleibt offen (Versandstatus, 02.12.2026)."""
        akte = self.neu_lesen(akte)
        if nummer and nummer not in akte.stand["angebote"]:
            akte = self.angebot_verknuepfen(akte, nummer, jetzt=jetzt)
        self.ereignis(akte, MAIL_VORBEREITET, neu=nummer or "", an=an or "", status=status, kennung=kennung,
                      jetzt=jetzt)
        return self.neu_lesen(akte)

    def mail_nicht_gesendet(self, akte, kennung, jetzt=None):
        """Vorbereitete Angebots-Mail wurde nicht gesendet (von Hand markiert)."""
        akte = self.neu_lesen(akte)
        if any(m["kennung"] == kennung for m in akte.stand.get("mail_offen") or ()):
            self.ereignis(akte, MAIL_NICHT_GESENDET, kennung=kennung, jetzt=jetzt)
        return self.neu_lesen(akte)

    def angebot_versendet(self, akte, nummer, an="", erledigen=True, jetzt=None, **weitere):
        """Angebot per E-Mail an den Kunden gesendet (bestätigt): im Verlauf vermerken und (erledigen) die Anfrage
        nach Erledigt legen; eine neue Anfrage wird dafür zuerst übernommen. weitere: kennung der vorbereiteten Mail,
        wie (von Hand / Gesendete Elemente), gesendet_am. Wartet noch eine Angebots-Mail eines anderen Angebots
        (Variante) auf den Versand, bleibt die Anfrage offen (C-2026-003 F-2)."""
        akte = self.neu_lesen(akte)
        if nummer and nummer not in akte.stand["angebote"]:
            akte = self.angebot_verknuepfen(akte, nummer, jetzt=jetzt)
        self.ereignis(akte, VERSENDET, neu=nummer or "", an=an or "", jetzt=jetzt,
                      **{k: v for k, v in weitere.items() if v})
        akte = self.neu_lesen(akte)
        if erledigen and any(m["angebot"] != (nummer or "") for m in akte.stand["mail_offen"]):
            # C-2026-003 F-2: eine weitere Angebots-Mail (Variante) dieser Anfrage wartet noch auf den Versand; die
            # Anfrage bleibt offen, bis auch sie gesendet oder als nicht gesendet markiert ist
            erledigen = False
        if erledigen and akte.status == NEU:
            try:
                akte = self.uebernehmen(akte, jetzt=jetzt)
            except SchonUebernommen:
                akte = self.neu_lesen(akte)
        if erledigen and akte.status == BEARBEITUNG:
            akte = self.erledigen(akte, jetzt=jetzt)
        return akte

    def zuordnung_aendern(self, akte, feld, neu="", name="", grund="", regel=None, jetzt=None):
        """Korrektur der Erkennung von Hand (feld aus ZUORDNUNG_FELDER): kunde (neu = Kundennummer, name),
        bestaetigt (Vorschlag übernehmen, neu = Kundennummer), ansprechpartner, absender (neu = Adresse, name),
        ohne_kunde, zuruecksetzen. regel: angelegte Lernregel (dict) zum Nachlesen im Verlauf. Ergebnis: Akte."""
        if feld not in ZUORDNUNG_FELDER or feld == "automatisch":
            raise AblageFehler(f"Unbekannte Korrektur: {feld}")
        akte = self.neu_lesen(akte)
        alt = {"kunde": akte.kunde, "bestaetigt": akte.kunde, "ansprechpartner": akte.zuordnung.get("ansprechpartner"),
               "absender": akte.absender_adresse}.get(feld, "")
        weitere = dict(feld=feld, name=name or "")
        if grund:
            weitere["grund"] = grund
        if regel:
            weitere["regel"] = regel
        self.ereignis(akte, ZUORDNUNG, alt=alt or "", neu=str(neu or ""), jetzt=jetzt, **weitere)
        return self.neu_lesen(akte)

    def art_aendern(self, akte, art, sachgebiete=(), jetzt=None):
        """Mail-Art (anfrage_art.ARTEN) und Sachgebiete von Hand korrigieren; steht im Verlauf. Ergebnis: Akte."""
        from . import anfrage_art as aa
        if art not in aa.ARTEN:
            raise AblageFehler(f"Unbekannte Mail-Art: {art}")
        sachgebiete = [x for x in sachgebiete or () if x in aa.SACHGEBIETE]
        akte = self.neu_lesen(akte)
        alt = (akte.einordnung or {}).get("art", "")
        self.ereignis(akte, ART_GEAENDERT, alt=alt, neu=art, sachgebiete=sachgebiete, jetzt=jetzt)
        return self.neu_lesen(akte)

    def phase_setzen(self, akte, phase, jetzt=None, outlook=""):
        """Phase (anfrage_phase.PHASEN) von Hand setzen, leer = wieder automatisch; outlook: Ordner, aus dem die
        Phase kommt (Mail dort hineingezogen). Steht im Verlauf. Ergebnis: Akte."""
        from . import anfrage_phase as ap
        if phase and phase not in ap.PHASE_TEXT:
            raise AblageFehler(f"Unbekannte Phase: {phase}")
        akte = self.neu_lesen(akte)
        if (phase or "") != akte.stand.get("phase", ""):
            w = dict(outlook=outlook) if outlook else {}
            self.ereignis(akte, PHASE, alt=akte.stand.get("phase", ""), neu=phase or "", jetzt=jetzt, **w)
        return self.neu_lesen(akte)

    def nachtrag_gesehen(self, akte, aenderungen, jetzt=None):
        """Geänderte Angaben aus Nachträgen (anhang_analyse.nachtraege) als gesehen vermerken; übernommen wird nichts,
        der Verlauf nennt die Werte. Ergebnis: Akte."""
        akte = self.neu_lesen(akte)
        self.ereignis(akte, NACHTRAG_GESEHEN, anzahl=len(aenderungen), jetzt=jetzt,
                      neu="; ".join(f"{x['titel']} {x['alt'] or '–'} → {x['neu']}" for x in aenderungen)[:300])
        return self.neu_lesen(akte)

    def zuordnung_protokollieren(self, akte, jetzt=None):
        """Automatische Zuordnung beim Eingang in den Verlauf (Adresse, Weiterleitung, Kunde, Stufe, Kriterien,
        Message-ID)."""
        z = akte.kopf.get("zuordnung")
        if not z:
            return None
        return self.ereignis(akte, ZUORDNUNG, neu=z.get("kundennr", ""), feld="automatisch", stufe=z.get("stufe"),
                             kriterien=z.get("kriterien", []), adresse=(z.get("original") or {}).get("adresse", ""),
                             weiterleiter=[w.get("adresse") or w.get("name") for w in z.get("weiterleiter") or ()],
                             nachrichten_id=z.get("nachrichten_id", ""), internet_id=z.get("internet_id", ""),
                             art=(akte.kopf.get("einordnung") or {}).get("art", ""),
                             art_sicherheit=(akte.kopf.get("einordnung") or {}).get("sicherheit", ""), jetzt=jetzt)

    def zustaendig_zuweisen(self, akten, kunden, jetzt=None):
        """Fester Bearbeiter je Kunde (Kundenstamm „Zuständig“): neue Anfragen dieses Kunden, die noch nie zugewiesen
        wurden, ihm zuweisen. Eine Sperrdatei je Akte sorgt dafür, dass nur ein Platz das tut; von Hand aufgehoben
        bleibt aufgehoben. Ergebnis: [(Nummer, Kürzel)]."""
        zust = {str(k.get("kundennr")): str(k.get("zustaendig") or "").strip().upper() for k in kunden or ()}
        out = []
        for a in akten:
            an = zust.get(a.kunde) if a.kunde else ""
            if not an or a.status != NEU or any(e.get("aktion") in (ZUGEWIESEN, UEBERNOMMEN) for e in a.verlauf):
                continue
            if not _exklusiv(a.pfad / "zuweisung_auto.sperre", an):
                continue
            self.ereignis(a, ZUGEWIESEN, alt="", neu=an, automatisch=True, jetzt=jetzt)
            out.append((a.nr, an))
        return out


# ------------------------------------------------------------------ Auswertung
def ist_meine(a, ich, vertreten=()):
    """Meine Anfrage: mir zugewiesen (neu) oder von mir bearbeitet; vertreten: Kürzel abwesender Kollegen, die ich
    gerade vertrete (Paket 3 C-2026-001), deren Anfragen zählen auch."""
    return any(bool(k) and ((a.status == BEARBEITUNG and a.bearbeiter == k)
                            or (a.status == NEU and a.stand["zugewiesen"] == k)) for k in (ich, *vertreten))


def zaehlen(akten, ich="", vertreten=()):
    """{neu, in_bearbeitung, erledigt, meine} für die Zählerleiste; meine = mir zugewiesen (neu) oder meine offenen
    (auch die abwesender Kollegen, die ich vertrete)."""
    z = {NEU: 0, BEARBEITUNG: 0, ERLEDIGT: 0, "meine": 0, AUSSORTIERT: 0, GELOESCHT: 0}
    for a in akten:
        if a.geloescht:
            z[GELOESCHT] += 1
            continue
        z[AUSSORTIERT if a.aussortiert else a.status] += 1
        z["meine"] += ist_meine(a, ich, vertreten)
    return z


def filtern(akten, ordner=None, ich="", text="", bearbeiter="", prioritaet="", seit=None, vertreten=()):
    """Akten für die Liste: ordner = neu / in_bearbeitung / erledigt / meine / None (alle); text sucht (alle Worte) in
    Nummer, Absender, Betreff, Kurztext, Kunde, Dateinamen, Angebotsnummern; seit (datetime): nur Eingang ab dann.
    Sortiert: Erledigt neueste zuerst, sonst nach Priorität und ältestem Eingang."""
    worte = [w for w in str(text or "").lower().split() if w]
    out = []
    for a in akten:
        if (ordner == GELOESCHT) != bool(a.geloescht):     # Gelöschte nur im Ordner „Gelöscht“
            continue
        if ordner == "meine":
            if not ist_meine(a, ich, vertreten):
                continue
        elif ordner == AUSSORTIERT:
            if not a.aussortiert:
                continue
        elif ordner == GELOESCHT:
            pass
        elif ordner and (a.status != ordner or a.aussortiert):
            continue
        if bearbeiter and bearbeiter not in (a.bearbeiter, a.stand["zugewiesen"]):
            continue
        if prioritaet and a.prioritaet != prioritaet:
            continue
        if seit and (a.eingang or datetime.datetime.min) < seit:
            continue
        if worte:
            t = a.suchtext()
            if not all(w in t for w in worte):
                continue
        out.append(a)
    if ordner == GELOESCHT:
        return sorted(out, key=lambda a: a.geloescht, reverse=True)
    if ordner in (ERLEDIGT, AUSSORTIERT):
        return sorted(out, key=lambda a: a.stand["erledigt_am"], reverse=True)
    rang = {p: i for i, p in enumerate(reversed(PRIORITAETEN))}
    return sorted(out, key=lambda a: (rang.get(a.prioritaet, 9), a.eingang or datetime.datetime.max))


def mitarbeiter(akten):
    """Übersicht je Mitarbeiter: {Kürzel: dict(offen, erledigt, zugewiesen, std_bis_uebernahme, std_bearbeitung)}
    (Mittelwerte in Stunden, None ohne Werte)."""
    m = {}

    def e(k):
        return m.setdefault(k, dict(offen=0, erledigt=0, zugewiesen=0, _ue=[], _be=[]))

    for a in akten:
        s = a.stand
        if a.status == NEU and s["zugewiesen"]:
            e(s["zugewiesen"])["zugewiesen"] += 1
        if not a.bearbeiter:
            continue
        x = e(a.bearbeiter)
        x["offen" if a.status == BEARBEITUNG else "erledigt"] += 1
        ue, ein, erl = _datum(s["uebernommen_am"]), a.eingang, _datum(s["erledigt_am"])
        if ue and ein:
            x["_ue"].append(max(0.0, (ue - ein).total_seconds() / 3600))
        if ue and erl:
            x["_be"].append(max(0.0, (erl - ue).total_seconds() / 3600))
    for x in m.values():
        ue, be = x.pop("_ue"), x.pop("_be")
        x["std_bis_uebernahme"] = sum(ue) / len(ue) if ue else None
        x["std_bearbeitung"] = sum(be) / len(be) if be else None
    return dict(sorted(m.items()))


def aussortier_vorschlag(akten, akte):
    """Wie oft Anfragen vom selben Absender (Adresse) schon als „Keine Anfrage“ aussortiert wurden, wenn das
    mindestens AUSSORTIER_VORSCHLAG Mal war und akte noch neu ist; sonst 0. Ergebnis: (Anzahl, häufigster Grund)."""
    adr = akte.adresse
    if not adr or akte.status != NEU:
        return 0, ""
    gruende = [a.aussortiert for a in akten if a.nr != akte.nr and a.aussortiert and a.adresse == adr]
    if len(gruende) < AUSSORTIER_VORSCHLAG:
        return 0, ""
    return len(gruende), max(set(gruende), key=gruende.count)


def ampel(akte, tage, jetzt=None, land=None):
    """Anfrage-Ampel wie auf der Startseite (anfrage_vorab.ampel): Frist in Arbeitstagen ab Eingang, für neue und
    übernommene Anfragen, bis ein Angebot verschickt ist. Ohne Frist (0): rot nach ERINNERN_STUNDEN wie bisher.
    Ergebnis: (Stufe 'grün'/'gelb'/'rot' oder None, fällig am, Text)."""
    from . import anfrage_vorab as av
    if akte.status == ERLEDIGT or akte.stand.get("versendet"):
        return None, None, ""
    if akte.stand.get("rueckfrage"):            # Paket 6: Rückfrage offen, die Frist ruht
        return None, None, "wartet auf Kunde"
    if not tage:
        return (av.ROT, None, f"wartet seit über {ERINNERN_STUNDEN} Std.") if akte.wartet(jetzt) else (None, None, "")
    start = akte.eingang
    antwort = _datum(akte.stand.get("antwort_am"))
    if antwort and any(e.get("aktion") == RUECKFRAGE for e in akte.verlauf) and (not start or antwort > start):
        start = antwort                          # nach der Antwort auf eine Rückfrage läuft die Frist neu
    return av.ampel(start, tage, jetzt=jetzt, land=land)


def gleiche_step(akten, akte):
    """Paket 6: frühere Anfragen mit derselben STEP-Datei (gleiche Prüfsumme). Ergebnis: [(Akte, Dateiname)],
    neueste zuerst."""
    eigene = {d.get("sha256"): d["name"] for d in akte.dateien() if d["art"] == "step" and d.get("sha256")}
    if not eigene:
        return []
    out = []
    for a in akten:
        if a.nr == akte.nr:
            continue
        for d in a.dateien():
            if d["art"] == "step" and d.get("sha256") in eigene:
                out.append((a, eigene[d["sha256"]]))
                break
    return sorted(out, key=lambda x: x[0].eingang or datetime.datetime.min, reverse=True)


def _woche(d):
    j, w, _ = d.isocalendar()
    return f"{j}-W{w:02d}"


def auswertung(akten, vorgaenge=None, jetzt=None, wochen=12):
    """Auswertung der Anfragen (Paket 5): wochen = [(Woche 'JJJJ-Www', Eingänge, davon Angebot, davon keine Anfrage)]
    der letzten wochen Wochen; std_bis_angebot = mittlere Zeit vom Eingang bis zum ersten Angebot (Stunden);
    mitarbeiter = {Kürzel: dict(…, std_bis_angebot, angebote, beauftragt)}; treffer = (Anfragen mit Angebot,
    davon beauftragt) über vorgaenge {Angebotsnummer: Vorgang} (Vorgang 'Beauftragt')."""
    akten = [a for a in akten if not a.geloescht]       # gelöschte zählen nicht mit
    jetzt = jetzt or datetime.datetime.now()
    vorgaenge = vorgaenge or {}
    start = (jetzt - datetime.timedelta(weeks=wochen - 1)).date()
    start -= datetime.timedelta(days=start.weekday())
    w = {}
    d = start
    while d <= jetzt.date():
        w[_woche(d)] = [0, 0, 0]
        d += datetime.timedelta(days=7)
    ma = mitarbeiter(akten)
    alle_std, mit_angebot, beauftragt = [], 0, 0
    je = {}
    for a in akten:
        ein = a.eingang
        erstes = min((_datum(e.get("zeit")) for e in a.verlauf if e.get("aktion") == ANGEBOT and _datum(e.get("zeit"))),
                     default=None)
        ang = bool(a.stand["angebote"])
        auftrag = any(vorgaenge.get(n) == "Beauftragt" for n in a.stand["angebote"])
        if ein and ein.date() >= start:
            x = w.setdefault(_woche(ein.date()), [0, 0, 0])
            x[0] += 1
            x[1] += ang
            x[2] += bool(a.aussortiert)
        if ang:
            mit_angebot += 1
            beauftragt += auftrag
        k = a.bearbeiter
        if k:
            y = je.setdefault(k, dict(_st=[], angebote=0, beauftragt=0))
            y["angebote"] += ang
            y["beauftragt"] += auftrag
        if ein and erstes:
            std = max(0.0, (erstes - ein).total_seconds() / 3600)
            alle_std.append(std)
            if k:
                je[k]["_st"].append(std)
    for k, y in je.items():
        st = y.pop("_st")
        x = ma.setdefault(k, dict(offen=0, erledigt=0, zugewiesen=0, std_bis_uebernahme=None, std_bearbeitung=None))
        x.update(y, std_bis_angebot=sum(st) / len(st) if st else None)
    for x in ma.values():
        x.setdefault("angebote", 0)
        x.setdefault("beauftragt", 0)
        x.setdefault("std_bis_angebot", None)
    return dict(wochen=sorted((k, *v) for k, v in w.items()), std_bis_angebot=sum(alle_std) / len(alle_std)
                if alle_std else None, mitarbeiter=dict(sorted(ma.items())), treffer=(mit_angebot, beauftragt),
                aussortiert=sum(1 for a in akten if a.aussortiert))


def quote_text(n, von):
    return f"{round(100 * n / von)} %" if von else "–"


def dauer_text(stunden):
    if stunden is None:
        return "–"
    if stunden < 1:
        return f"{round(stunden * 60)} min"
    if stunden < 48:
        return f"{stunden:.1f} h".replace(".", ",")
    return f"{stunden / 24:.1f} Tage".replace(".", ",")


def verlauf_text(e):
    """Eine Zeile des Verlaufs für die Anzeige."""
    a = e.get("aktion")
    t = AKTION_TEXT.get(a, a or "")
    alt, neu = e.get("alt"), e.get("neu")
    if a == PRIORITAET:
        t += f": {PRIORITAET_TEXT.get(alt, alt or '–')} → {PRIORITAET_TEXT.get(neu, neu)}"
    elif a == BEARBEITER:
        t += f": {alt or '–'} → {neu or '–'}"
    elif a == ZUGEWIESEN:
        t += (f" an {neu}" if neu else " (aufgehoben)") + (" (zuständig für den Kunden)" if e.get("automatisch") else "")
    elif a == UEBERNOMMEN:
        t += f" für {neu}" if neu and neu != e.get("kuerzel") else ""
    elif a == RUECKFRAGE:
        t = ("Erinnerung an die Rückfrage" if e.get("nachfassen") else t) + ": " + " ".join(str(neu or "").split())[:80]
    elif a == WARTEN:
        bis = _datum(e.get("bis") or "")
        w = WARTEN_ARTEN.get(neu, f"wartet ({neu})")
        t = (w[:1].upper() + w[1:] + (f" bis {bis:%d.%m.%Y}" if bis else "")
             + (f": {e['grund']}" if e.get("grund") else "")) if neu else "Warten beendet"
    elif a in (NOTIZ, STAND, ANGEBOT, AUSSORTIERT, VORMESSUNG, NACHTRAG_GESEHEN, GELOESCHT):
        t += f": {neu}" if neu else ""
    elif a == VERSENDET:
        t += f": {neu}" + (f" an {e['an']}" if e.get("an") else "") + (
            f" – gesendet ({e['wie']})" if e.get("wie") else " – Versand nicht bestätigt (älterer Eintrag)")
    elif a == MAIL_VORBEREITET:
        wie = "als E-Mail-Datei gespeichert" if e.get("status") == "entwurf" else "an Outlook übergeben"
        t += f": {neu}" + (f" an {e['an']}" if e.get("an") else "") + f" – {wie}"
    elif a == DATEI_DAZU and not e.get("dateien"):
        t = "Outlook-Mail zugeordnet (Inhalt schon in der Anfrage)"
    elif a == DATEI_DAZU:
        t = ("Antwort des Kunden" if e.get("antwort") else t) + ": " + ", ".join(
            d.get("name", "") for d in e.get("dateien", []))
    elif a == VIREN:
        fund = [n for n, r in (e.get("dateien") or {}).items() if r == "fund"]
        frei = [n for n, r in (e.get("dateien") or {}).items() if r == "freigegeben"]
        if frei:
            t += f": Sperre aufgehoben für {', '.join(frei)}" + (f" ({e['grund']})" if e.get("grund") else "")
        else:
            t += f": Virus in {', '.join(fund)}, gesperrt" if fund else f": {len(e.get('dateien') or {})} Datei(en) sauber"
    elif a == ZUSAMMEN:
        t += f": {', '.join(e.get('von') or [])} → hier ({len(e.get('dateien') or [])} Dateien)"
    elif a in (AUFGEGANGEN, DATEI_WEG):
        t += f" {neu}" if a == AUFGEGANGEN else f" {neu}: " + ", ".join(map(str, e.get("dateien") or []))
    elif a == TRENNEN:
        t += f": {neu} wieder eigenständig" if neu else ""
    elif a == GETRENNT:
        t += f" (von {alt} getrennt)" if alt else ""
    elif a == PHASE:
        from . import anfrage_phase as ap
        t += f": {ap.text(alt) or 'automatisch'} → {ap.text(neu) or 'automatisch'}"
        t += f" (in Outlook nach „{e['outlook']}“ gezogen)" if e.get("outlook") else ""
    elif a == ART_GEAENDERT:
        from . import anfrage_art as aa
        t += f": {aa.ARTEN.get(alt, alt or '–')} → {aa.ARTEN.get(neu, neu)}"
        if e.get("sachgebiete"):
            t += " (" + ", ".join(aa.SACHGEBIETE.get(x, x) for x in e["sachgebiete"]) + ")"
    elif a == KATEGORIE:
        t += f" {e.get('datei')}: {alt or '–'} → {neu}"
    elif a == ZUORDNUNG:
        f = e.get("feld")
        t = ZUORDNUNG_FELDER.get(f, t)
        if f == "automatisch":
            t += f" ({e.get('stufe') or '?'})" + (f": {neu}" if neu else ": kein Kunde gesetzt")
            if e.get("kriterien"):
                t += " – " + "; ".join(e["kriterien"][:3])
            if e.get("art"):
                from . import anfrage_art as aa
                t += f" · Mail-Art: {aa.ARTEN.get(e['art'], e['art'])} ({e.get('art_sicherheit') or '?'})"
        elif f in ("kunde", "bestaetigt"):
            t += f": {alt or '–'} → {neu or '–'} {e.get('name') or ''}".rstrip()
        elif f in ("ansprechpartner", "absender"):
            t += f": {alt or '–'} → {' '.join(x for x in (e.get('name'), neu) if x) or '–'}"
        if e.get("grund"):
            t += f" ({e['grund']})"
        if e.get("regel"):
            t += " · als Regel gemerkt"
    elif a == EINGEGANGEN and neu:
        t += f" ({'Outlook' if neu == 'outlook' else 'Anfrage-Ordner' if neu == 'ordner' else neu})"
    if e.get("ungueltig"):
        t += " (zu spät, zählt nicht)"
    return f"{_zeit_text(e.get('zeit'))}  {e.get('kuerzel', '')}  {t}"


# ------------------------------------------------------------------ Programm: wo liegen die Akten?
def wurzel(db):
    """Ordner der Akten: im gemeinsamen Ordner (Serverbetrieb: in der Ablage am Server), sonst neben der Datendatei."""
    from . import teilen
    o = teilen.dateiordner(db) if teilen.dateien_geteilt(db) else None
    if o is not None:
        return Path(o) / ORDNER
    return Path(db.pfad).parent / ORDNER


def kuerzel(db):
    from . import teilen
    return teilen.kuerzel(db) or (db.einstellung("benutzer_kuerzel") or "").strip() or "ICH"


def ablage(db):
    """Ablage der Akten. Großes System-Update 19.11.2026: dieselbe Ablage (samt Merker der gelesenen Akten) für
    denselben Ordner, dasselbe Kürzel und denselben Platz, statt je Aufruf einer neuen. Vorher las die Anfragen-Seite
    alle 30 s jede Akte (Kopf und Verlauf) neu, obwohl sich nichts geändert hatte; geändert wird weiter nach dem
    Prüfstempel jeder Akte (Name, Größe, Zeit von Kopf und Verlaufsdateien) neu gelesen."""
    schl = (str(wurzel(db)), kuerzel(db), socket.gethostname())
    if _server_db(db):          # Serverbetrieb mit Ablage am Server: Kopf und Verlauf in PostgreSQL (02.12.2026)
        from . import anfragen_db
        try:
            a = anfragen_db.ablage(db, Path(schl[0]), schl[1], schl[2])
        except AblageFehler as e:   # Übernahme nicht sauber geprüft: Ordner bleiben führend (nichts umgestellt)
            from . import protokoll
            protokoll.warnung(f"Anfragen: {e}")
            UEBERNAHME_FEHLER[schl[0]] = str(e)
            a = None
        if a is not None:
            return a
    a = _ABLAGEN.get(schl)
    if a is None:
        if len(_ABLAGEN) > 20:
            _ABLAGEN.clear()
        a = _ABLAGEN[schl] = OrdnerAblage(*schl[:2], platz=schl[2])
    return a


_ABLAGEN = {}       # (Ordner, Kürzel, Platz) -> OrdnerAblage
UEBERNAHME_FEHLER = {}  # Ordner -> Text, wenn die Übernahme in die Datenbank nicht sauber geprüft war


def _server_db(db):
    """Akten in der Datenbank: nur im Serverbetrieb (PostgreSQL) mit eingetragener Ablage am Server. Die Betriebsart
    „PostgreSQL je PC + gemeinsamer Ordner“ bleibt bei den Ordnern (jeder PC hat dort eine eigene Datenbank)."""
    from . import teilen
    try:
        return teilen.server(db) and teilen.dateien_geteilt(db) and getattr(db.con, "art", "") == "postgres"
    except Exception:       # noqa: BLE001
        return False


def aktiv(db):
    """Anfragenverwaltung an (Einstellung EINSTELLUNG, Vorgabe ja; Quelle funktionen.an, A-2026-004 Ergänzung A)."""
    from . import funktionen
    return funktionen.an(EINSTELLUNG, db)


# ------------------------------------------------------------------ Angebot per E-Mail (Paket 5)
def akten_zum_angebot(db, angebot_id):
    """Nummern der Anfragen, aus denen das Angebot entstand (Zusatz anfrage_akte)."""
    try:
        w = db.zusatz(angebot_id, "anfrage_akte")
    except Exception:       # noqa: BLE001
        return []
    return [w] if isinstance(w, str) and w else [x for x in (w or []) if isinstance(x, str) and x]


def anfrage_akte_ergaenzen(db, angebot_id, nr):
    """Anfrage-Nummer in zusatz.anfrage_akte des Angebots aufnehmen (einmal; eine Nummer als Text, mehrere als
    Liste wie bisher), gesperrt gelesen und geschrieben (C-2026-001 F-4)."""
    def dazu(d):
        w = d.get("anfrage_akte")
        alt = [w] if isinstance(w, str) and w else [x for x in (w or []) if isinstance(x, str) and x]
        if nr and nr not in alt:
            alt.append(nr)
        if alt:
            d["anfrage_akte"] = alt[0] if len(alt) == 1 else alt
    db.zusatz_aendern(angebot_id, dazu)


def angebot_zur_uebergabe(db, uebergabe_id):
    """Angebot, das mit dieser Übergabe-Kennung angelegt wurde (zusatz.uebergabe_id), oder None: Wiederanlauf nach
    Abbruch zwischen Anlegen und Verknüpfen (Paket 2a C-2026-001)."""
    if not uebergabe_id:
        return None
    for i, z in db.con.execute("SELECT id, zusatz FROM angebote WHERE zusatz LIKE ? ORDER BY id",
                               (f"%{uebergabe_id}%",)).fetchall():
        try:
            if (json.loads(z) or {}).get("uebergabe_id") == uebergabe_id:
                return i
        except ValueError:
            continue
    return None


def angebot_mit_akte_verbinden(abl, db, akte, angebot_id, jetzt=None):
    """Anfrage und Angebot in beide Richtungen verknüpfen (Ereignis in der Akte, zusatz.anfrage_akte im Angebot).
    Wiederholbar: was schon steht, bleibt einmal. Fehler gehen an den Aufrufer (nicht still verschluckt).
    Ergebnis: Angebotsnummer."""
    nummer = (db.angebot(angebot_id) or {}).get("nummer") or ""
    if nummer:
        abl.angebot_verknuepfen(abl.neu_lesen(akte), nummer, jetzt=jetzt)
    anfrage_akte_ergaenzen(db, angebot_id, akte.nr)
    return nummer


def anfrage_mail(db, angebot_id):
    """Original-Mail der verknüpften Anfrage (.msg vor .eml) oder None – Ersatz, wenn im Angebotsordner keine liegt."""
    if not aktiv(db):
        return None
    abl = ablage(db)
    for nr in akten_zum_angebot(db, angebot_id):
        try:
            akte = abl.lesen(nr)
        except OSError:
            continue
        if akte is None:
            continue
        mails = [d["pfad"] for d in akte.dateien() if d["art"] == "mail" and not d.get("aus_mail")
                 and not d.get("gesperrt") and d["pfad"].is_file()]
        mails.sort(key=lambda p: p.suffix.lower() != ".msg")
        if mails:
            return mails[0]
    return None


def abgelegt_vermerken(db, angebot_id, paare, jetzt=None):
    """Nach dem Verschieben in den PPEASE-Angebotsordner (Patrick 26.11.2026): in jeder Akte des Angebots, deren
    Dateien dabei waren, den neuen Ort vermerken (Ereignis ABGELEGT), damit Liste, Vorschau und Kalkulieren sie
    weiter finden. paare = [(alter Pfad, neuer Pfad)]. Ergebnis: Anzahl vermerkter Dateien."""
    if not paare or not aktiv(db):
        return 0
    abl = ablage(db)
    neu_von = {str(Path(a)).lower(): str(b) for a, b in paare}
    n = 0
    for nr in akten_zum_angebot(db, angebot_id):
        akte = abl.lesen(nr)
        if akte is None:
            continue
        dateien = {}
        for d in akte.dateien(mit_weg=True):
            if d.get("abgelegt"):
                continue                    # schon vermerkt (Nachholen ist dadurch wiederholbar)
            schl = d.get("datei", d["name"])
            ziel = neu_von.get(str(akte.pfad / DATEIEN / schl).lower())
            if ziel:
                dateien[schl] = ziel
        if dateien:
            abl.ereignis(akte, ABGELEGT, jetzt=jetzt, dateien=dateien)
            n += len(dateien)
    return n


def _je_akte(db, angebot_id, tun):
    if getattr(db, "nur_lesen", False) or not aktiv(db):
        return []
    abl = ablage(db)
    out = []
    for nr in akten_zum_angebot(db, angebot_id):
        try:
            akte = abl.lesen(nr)
            if akte is None:
                continue
            tun(abl, akte)
            out.append(nr)
        except (OSError, AblageFehler):
            continue
    return out


def angebot_gemailt(db, angebot_id, nummer, an="", **weitere):
    """Nach dem BESTÄTIGTEN Versand des Angebots per E-Mail (angebot_mail.bestaetigen): verknüpfte Anfragen vermerken
    und nach Erledigt legen (in Outlook zieht die Mail beim nächsten Abruf mit). weitere: kennung, wie, gesendet_am.
    Ergebnis: [Nummer der Anfrage]."""
    return _je_akte(db, angebot_id, lambda abl, akte: abl.angebot_versendet(akte, nummer, an, **weitere))


def angebot_vorbereitet(db, angebot_id, nummer, an="", status="", kennung=""):
    """Angebots-Mail vorbereitet, noch nicht gesendet: in den verknüpften Anfragen vermerken, sie bleiben offen.
    Ergebnis: [Nummer der Anfrage]."""
    return _je_akte(db, angebot_id, lambda abl, akte: abl.mail_vorbereitet(akte, nummer, an, status, kennung))


def mail_nicht_gesendet(db, angebot_id, kennung):
    """Vorbereitete Angebots-Mail nicht gesendet: in den verknüpften Anfragen vermerken."""
    return _je_akte(db, angebot_id, lambda abl, akte: abl.mail_nicht_gesendet(akte, kennung))


# ------------------------------------------------------------------ Eingang aus dem Anfrage-Ordner
_SUMME = {}     # (Pfad, Größe, Änderungszeit) -> SHA-256


def _summe(p):
    try:
        st = Path(p).stat()
    except OSError:
        return None
    k = (str(p), st.st_size, st.st_mtime_ns)
    if k not in _SUMME:
        if len(_SUMME) > 2000:
            _SUMME.clear()
        try:
            _SUMME[k] = pruefsumme(p)
        except OSError:
            return None
    return _SUMME[k]


# ------------------------------------------------------------------ Antworten des Kunden (Paket 3)
ANTWORT = re.compile(r"^\s*(AW|RE|Antw|Antwort|R|SV)\s*(\[\d+\])?\s*:", re.I)
VORSILBEN = re.compile(r"^\s*((AW|RE|WG|FW|FWD|Antw|Antwort|R|SV|VS)\s*(\[\d+\])?\s*:\s*)+", re.I)
ANTWORT_TAGE = 120          # so lange nach dem Eingang zählt eine Antwort noch zur Anfrage


def betreff_kern(betreff):
    """Betreff ohne AW:/RE:/WG: …, klein, Leerraum vereinheitlicht."""
    return " ".join(VORSILBEN.sub("", str(betreff or "")).lower().split())


def _domain(adresse):
    a = str(adresse or "").strip().lower()
    return a.rpartition("@")[2] if "@" in a else ""


def mail_kopf(k, m, kunden=(), eigene=(), firma="", regeln=None, wurzel=None):
    """Absender, Betreff, Kurztext und Kunde einer Mail in den Kopf k (Patrick 17.11.2026: „Nie die weitergeleitete
    Mail-Domain nehmen“). Intern weitergeleitet (mail.weiterleitung): alles aus der Mail des Kunden darin, der Kollege
    steht nur unter „weitergeleitet“; ist der Kunde nicht erkennbar, bleibt der Absender leer. Eigene Domains zählen
    nie als Kunde. Ergebnis: k.
    Seit 19.11.2026 (Kundenerkennung, mail_zuordnung): Rollen, Stufe und Kriterien stehen unter k["zuordnung"]; die
    Kundennummer setzt nur eine eindeutige Zuordnung, sonst steht der Kunde dort als Vorschlag („Kunde prüfen“).
    regeln: gelernte Regeln (sonst aus wurzel/_outlook/regeln.json)."""
    from . import anfragen, mail
    from . import mail_zuordnung as mz
    eigene = set(eigene or ()) | set(anfragen.EIGENE)
    if regeln is None:
        regeln = mz.regeln_lesen(wurzel) if wurzel else []
    w = mail.weiterleitung(m, eigene, firma, mz.interne_adressen(regeln))
    o = m
    if w is not None:
        eigene |= {mail._domain(a) for _, a, _ in w.weiterleiter if a}
        k["weitergeleitet"] = w.text()
        if w.notiz:
            k["notiz_kollege"] = w.notiz[:300]
        o = w.original if w.original is not None and w.original.absender else None
    if o is not None and not mail.ist_intern(o.absender, eigene):
        k.update(absender=o.absender, absender_name=o.absender_name,
                 betreff=o.betreff or m.betreff or k.get("betreff") or "", kurz=mail.neuester_teil(o.text))
    else:                               # Kunde nicht erkennbar: nie den Kollegen bzw. die eigene Domain nehmen
        k.update(absender="", absender_name=(w.original.absender_name if w and w.original else "") or "",
                 betreff=mail.betreff_ohne(m.betreff) or k.get("betreff") or "", kurz=mail.neuester_teil(m.text))
    try:
        z = mz.zuordnen(m, kunden, eigene, firma, regeln, nachrichten_id=k.get("nachrichten_id", ""))
    except Exception as e:              # noqa: BLE001 – nie am Erkennen scheitern: dann zur Prüfung
        z = dict(stufe=mz.UNBEKANNT, kundennr="", vorschlaege=[], kriterien=[], automatisch=True,
                 hinweise=[f"Erkennung fehlgeschlagen ({type(e).__name__}), bitte Kunde selbst wählen"])
    if z.get("art") == mz.INTERN:       # interne Anfrage: der Kollege ist nie Absender des Kunden
        k.update(absender="", absender_name="")
    k["zuordnung"] = z
    try:                                # 20.11.2026: was für eine Mail ist das (nur Anzeige und Filter)
        from . import anfrage_art as aa
        namen = [n for n, _ in (m.anhaenge or ())]
        antwort = bool(m.in_reply_to) or bool(re.match(r"\s*(?:aw|re|antw)\s*:", m.betreff or "", re.I))
        k["einordnung"] = aa.kompakt(aa.einordnen(m.text, m.betreff, namen, ist_antwort=antwort))
    except Exception as fehler:         # noqa: BLE001 – Erkennung ist Hilfe: ohne sie bleibt die Akte, wie sie ist
        from . import protokoll
        protokoll.warnung(f"Mail-Art nicht erkannt ({type(fehler).__name__}: {fehler})")
    if z.get("ansprechpartner"):
        k["ansprechpartner"] = z["ansprechpartner"]
    if not k.get("kundennr") and z.get("kundennr"):
        k.update(kundennr=str(z["kundennr"]), kunde_name=anfragen.kunde_text(kunden, z["kundennr"]))
    return k


def antwort_zu(akten, betreff, absender, konversation="", jetzt=None, eigene=(), in_reply_to="", referenzen=()):
    """Akte, zu der eine Mail als Antwort des Kunden gehört, oder None: gleiche Outlook-Konversation, sonst ein
    Antwort-Betreff (AW:, RE: …) mit gleichem Kern-Betreff vom selben Absender bzw. derselben Firma (Domain), jüngstens
    ANTWORT_TAGE nach dem Eingang. Mehrere Treffer: die jüngste Anfrage. Zuerst (19.11.2026): die Kopfzeilen
    In-Reply-To/References nennen eine Mail der Akte (eindeutig, auch ohne AW: im Betreff)."""
    from . import mail_zuordnung as mz
    jetzt = jetzt or datetime.datetime.now()
    from . import anfragen_sammeln
    ueber_kopf = mz.antwort_ueber_kopf(akten, in_reply_to, referenzen)
    if ueber_kopf is not None:          # zusammengeführt: in die Hauptanfrage
        return anfragen_sammeln.ziel(akten, ueber_kopf)
    passt = []
    if konversation:
        passt = [a for a in akten if a.kopf.get("konversation") == konversation]
    if not passt and ANTWORT.match(str(betreff or "")):
        from . import anfragen
        kern, dom = betreff_kern(betreff), _domain(absender)
        if len(kern) >= 4 and dom and dom not in (set(eigene or ()) | set(anfragen.EIGENE)):   # nie über eigene Domain
            passt = [a for a in akten if betreff_kern(a.betreff) == kern and _domain(a.kopf.get("absender")) == dom
                     and (not a.eingang or jetzt - a.eingang < datetime.timedelta(days=ANTWORT_TAGE))]
    a = max(passt, key=lambda a: (a.eingang or datetime.datetime.min, a.nr), default=None)
    return anfragen_sammeln.ziel(akten, a) if a is not None else None


def leitdatei(anfrage):
    """Datei, die eine Anfrage aus dem Ordner wiedererkennt: älteste Mail, sonst erste STEP-Datei, sonst erste Datei."""
    from . import anfragen
    mails = sorted(anfrage.mails, key=anfragen.quell_zeit)
    if mails:
        return mails[0]
    return (anfrage.step or anfrage.dateien or [None])[0]


def kopf_aus_ordner(anfrage, kunden=(), wurzel=None):
    """Kopf einer Akte aus einer Anfrage im Anfrage-Ordner (anfragen.Anfrage)."""
    from . import anfrage_vorab, anfragen, mail
    m = None
    for d in sorted(anfrage.mails, key=anfragen.quell_zeit):
        m = mail.lesen(d)
        if m is not None:
            break
    kunde = str(anfrage.kunde or "")
    k = dict(quelle="ordner", name=anfrage.name, kundennr=kunde,
             kunde_name=anfragen.kunde_text(kunden, kunde) if kunde else "")
    if m is not None:
        k["betreff"] = anfrage.name
        mail_kopf(k, m, kunden, wurzel=wurzel)
        k["betreff"] = k.get("betreff") or anfrage.name
    else:
        k.update(betreff=anfrage.name, kurz="")
    try:
        k["eingang"] = anfrage_vorab.eingang(anfrage)
    except Exception:
        k["eingang"] = anfrage.zeit
    return k


def aus_ordner(abl, liste, kunden=(), jetzt=None, inbox=None):
    """Anfragen aus dem Anfrage-Ordner als Akten erfassen (einmal je Leitdatei); spätere Dateien einer schon erfassten,
    noch neuen Anfrage kommen dazu. Ergebnis: {Anfrage.schluessel: Akte}."""
    out = {}
    for a in liste:
        ld = leitdatei(a)
        h = _summe(ld) if ld else None
        if not h:
            continue
        nr = abl.schluessel_akte(h)
        akte = abl.lesen(nr) if nr else None
        # Ohne Mail (nur Dateien): dieselbe Datei nach Übernahme wieder im Ordner = neue Anfrage (z. B. Wiederholung
        # mit gleicher STEP), denn die Originale einer übernommenen Akte liegen nicht mehr im Eingang
        while akte is not None and akte.status != NEU and not a.mails and not _weg(akte, ld):
            h = f"{h[:40]}-{akte.nr}"
            nr = abl.schluessel_akte(h)
            akte = abl.lesen(nr) if nr else None
        if akte is not None and _weg(akte, ld):
            # zusammengeführt, gelöscht oder „Keine Anfrage“ (Patrick 24.11.2026): die Originale liegen noch im
            # Anfrage-Ordner; nie wieder als neue Anfrage anlegen, sondern weglegen
            if inbox:
                eingang_ablegen(a, inbox, akte.nr)
            out[a.schluessel] = akte
            continue
        try:
            if akte is None and a.mails:
                akte = _als_antwort(abl, a, h, kunden, jetzt, inbox)
            if akte is None:
                akte, _neu = abl.anlegen(kopf_aus_ordner(a, kunden, abl.wurzel), a.dateien, h, jetzt=jetzt)
                if _neu and akte is not None:
                    abl.zuordnung_protokollieren(akte, jetzt=jetzt)
                    akte = abl.neu_lesen(akte)
            elif akte.status == NEU:
                bekannt = {d.get("sha256") for d in akte.dateien()}
                dazu = [d for d in a.dateien if _summe(d) not in bekannt]
                if dazu:
                    abl.dateien_dazu(akte, dazu, jetzt=jetzt)
                    akte = abl.neu_lesen(akte)
        except (OSError, AblageFehler):     # AblageFehler: wird gerade angelegt (nächster Durchlauf)
            continue
        if akte is not None:
            out[a.schluessel] = akte
    return out


def _weg(akte, leitdatei=None):
    """Akte ist in eine andere zusammengeführt, gelöscht oder als „Keine Anfrage“ aussortiert und die Leitdatei im
    Anfrage-Ordner ist nicht neuer als das (dann ist es noch das Original; eine später wieder abgelegte gleiche Datei
    ist eine neue Anfrage)."""
    s = akte.stand
    if s.get("geloescht"):
        seit = s["geloescht"]
    elif s.get("zusammengefuehrt_in") or s.get("aussortiert"):
        seit = s.get("erledigt_am") or ""
    else:
        return False
    d = _datum(seit)
    if d is None or leitdatei is None:
        return True
    try:
        geaendert = datetime.datetime.fromtimestamp(Path(leitdatei).stat().st_mtime)
    except OSError:
        return True
    return geaendert <= d + datetime.timedelta(minutes=1)


def _als_antwort(abl, anfrage, h, kunden, jetzt, inbox):
    """Anfrage aus dem Ordner, die eine Antwort des Kunden auf eine vorhandene Anfrage ist: Dateien dazu, Schlüssel
    auf diese Akte; die Originale kommen gleich nach .uebernommen/<Nr> (die Karte zeigt die Antwort nicht als eigene
    Anfrage). Ergebnis: Akte oder None."""
    k = kopf_aus_ordner(anfrage, kunden, abl.wurzel)
    z = k.get("zuordnung") or {}
    ziel = antwort_zu(abl.alle(), k.get("betreff"), k.get("absender"), jetzt=jetzt,
                      in_reply_to=z.get("in_reply_to", ""), referenzen=z.get("referenzen", ()))
    if ziel is None:
        return None
    abl.dateien_dazu(ziel, anfrage.dateien, jetzt=jetzt, antwort=True)
    abl.schluessel_setzen(h, ziel.nr)
    ziel = abl.neu_lesen(ziel)
    if inbox:
        eingang_ablegen(anfrage, inbox, ziel.nr)
    return ziel


def akte_zu(abl, anfrage):
    """Akte zu einer Anfrage aus dem Ordner oder None."""
    ld = leitdatei(anfrage)
    h = _summe(ld) if ld else None
    nr = abl.schluessel_akte(h) if h else None
    return abl.lesen(nr) if nr else None


def arbeitskopie(akte, jetzt=None):
    """Dateien der Akte in einen neuen Arbeitsordner der Akte kopieren (für „Kalkulieren“: das Programm packt dort aus
    und verschiebt danach in den Angebotsordner, die Akte selbst bleibt vollständig). Gefährliche Dateien bleiben
    draußen. Gleiches Laufwerk: Verweis auf die Datei der Akte statt einer Kopie (doppelte_dateien, Patrick
    15.12.2026: keine doppelte Datenspeicherung); der Angebotsordner bekommt sie beim Verschieben als eigenen Namen.
    Ergebnis: anfragen.Anfrage über dem Arbeitsordner."""
    from . import anfragen, doppelte_dateien
    if akte.virus():
        raise AblageFehler("Der Virenschutz hat in dieser Anfrage einen Virus gefunden; bitte erst klären, dann die "
                           "Dateien von Hand prüfen.")
    jetzt = jetzt or datetime.datetime.now()
    o = _frei(akte.pfad / f"_arbeit_{jetzt.strftime('%Y%m%d_%H%M%S')}")
    o.mkdir(parents=True)
    neu = []
    for d in akte.dateien():
        if d.get("aus_mail") or d.get("gesperrt") or Path(d["name"]).suffix.lower() in GEFAEHRLICH \
                or not d["pfad"].exists():
            continue        # Anhänge packt das Programm aus der Mail selbst aus
        z = _frei(o / d["name"])
        doppelte_dateien.verknuepfen_oder_kopieren(d["pfad"], z)    # 15.12.2026: Verweis statt zweiter Kopie
        neu.append(z)
    anf = anfragen.Anfrage(akte.betreff, o, neu, akte.kunde or None)
    # von Hand bzw. bestätigt, seit 25.11.2026 auch automatisch eindeutig erkannt (kundenbindung): im Prüfdialog nicht
    # neu erkennen, Abweichungen der Mail/des Formulars nur als Hinweis
    from . import kundenbindung
    anf.kunde_fest = kundenbindung.gebunden(akte)
    return anf


def eingang_ablegen(anfrage, inbox, nr):
    """Nach dem Übernehmen auf der Seite Anfragen: die Originale im Anfrage-Ordner (Kopie liegt in der Akte) in den
    versteckten Unterordner .uebernommen/<nr> legen, damit die Karte „Neue Anfragen“ sie nicht mehr zeigt. Nichts wird
    gelöscht. Ergebnis: Anzahl verschobener Dateien."""
    ziel = Path(inbox) / ".uebernommen" / nr
    ziel.mkdir(parents=True, exist_ok=True)
    n = 0
    for d in anfrage.dateien:
        try:
            shutil.move(str(d), str(_frei(ziel / Path(d).name)))
            n += 1
        except OSError:
            continue
    o = anfrage.ordner
    if o and Path(o).is_dir() and Path(o) != Path(inbox):
        try:
            rest = [p for p in Path(o).rglob("*") if p.is_file() and not p.name.startswith(".")]
            if not rest:
                shutil.rmtree(o)
        except OSError:
            pass
    return n
