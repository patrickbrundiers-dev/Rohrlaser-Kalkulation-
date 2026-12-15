"""Speicheranalyse der Rohrlaser-Kalkulation (Arbeitsauftrag Datenhaltung/Angebotsablage/Sicherung, Phase A,
14.12.2026). NUR LESEND.

Ermittelt auf einem Arbeitsplatz bzw. am Server, welche Daten den Platz belegen: Datenordner (Datenbank, WAL,
Sicherungen, Spiegel, Zwischenspeicher, Protokolle), Angebotsablage (je Angebot), Anfrage-Akten, gemeinsamer Ordner,
zweiter Sicherungsordner, ERP-Ablage und Programmordner (Update-Reste). Ergebnis: Bericht (Markdown), alle Zahlen als
JSON und auf Wunsch eine Dateiliste (CSV) in einem eigenen Ausgabeordner.

Phase C (M1, 14.12.2026): Dieselbe Auswertung zeigt das Programm unter Hauptadmin → „Speicher und Sicherungen …“
(speicher_fenster.py), damit ohne Python gemessen werden kann; werkzeuge/speicheranalyse.py ruft dieses Modul auf.

Garantien:
- Es wird nichts gelöscht, verschoben, umbenannt oder geändert. Dateien werden nur zum Lesen geöffnet; SQLite-Dateien
  (nur Sicherungskopien, nie die laufende Datenbank) mit mode=ro&immutable=1, dabei entstehen keine -wal/-shm-Dateien.
- Geschrieben wird ausschließlich in den Ausgabeordner (Vorgabe: neuer Ordner im aktuellen Verzeichnis); liegt er in
  einem untersuchten Ordner, wird er beim Zählen übersprungen.
- Kein Netz, keine Abhängigkeiten außer der Python-Standardbibliothek (ab Python 3.9). Der laufende PostgreSQL-Server
  wird nicht angesprochen: die Tabellengrößen kommen aus der neuesten Sicherungskopie (SQLite-Datei).
- --anonym ersetzt Kunden-, Datei- und Ordnernamen im Bericht durch Kurzzeichen (Struktur bleibt erkennbar).

Aufruf (Windows, Programm darf laufen; besser beendet, damit keine Datei gerade geschrieben wird):
    py werkzeuge\\speicheranalyse.py --auto
        findet Datenordner, Ablage, zweiten Sicherungsordner, gemeinsamen Ordner und ERP-Ablage selbst
        (zuletzt_benutzt.json im Benutzerprofil + Einstellungen aus der neuesten Sicherungskopie)
    py werkzeuge\\speicheranalyse.py --daten D:\\RLK\\Daten --ablage D:\\RLK\\Angebote [--gemeinsam …] [--sicherung2 …]
        [--ppease …] [--programm …] [--ordner NAME=PFAD …] [--ausgabe ORDNER] [--anonym] [--csv] [--ohne-hash]
    py werkzeuge\\speicheranalyse.py --vergleich ALT\\ergebnis.json NEU\\ergebnis.json
        Wachstum zwischen zwei Läufen je Bereich (z. B. vor/nach einem Arbeitstag, nach Speichern, nach Sicherungen)
"""
import argparse
import collections
import csv
import datetime
import hashlib
import json
import os
import re
import shutil
import sqlite3
import statistics
import sys
import time
from pathlib import Path

FORMAT = 1                      # Aufbau von ergebnis.json
ARTEN = ("daten", "ablage", "gemeinsam", "sicherung2", "ppease", "programm")
PROGRAMM_ORDNER = "Rohrlaser Angebotskalkulation"
ZULETZT = "zuletzt_benutzt.json"
DUP_MIN = 64 * 1024             # kleinere Dateien nicht auf Duplikate prüfen (Vorgabe, --dup-min)
TOP_DATEIEN, TOP_ANGEBOTE, TOP_DUP = 100, 30, 40

# Rolle einer Datei
ORIGINAL, ABGELEITET, SICHERUNG, CACHE, TEMP, PROTOKOLL, DATENBANK, PROGRAMM, SONST = (
    "Original", "abgeleitet", "Sicherung", "Zwischenspeicher", "temporär", "Protokoll", "Datenbank", "Programm",
    "Sonstiges")

ZWISCHEN_ENDUNGEN = (".neu", ".tmp", ".part", ".rlteil", ".rl-teil", ".partial")
CAD = {".stp", ".step", ".igs", ".iges", ".dxf", ".dwg", ".sat", ".x_t", ".ipt", ".iam", ".sldprt", ".artube", ".bpf",
       ".lst", ".geo", ".stl", ".3mf", ".zip"}
BILD = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
MAIL = {".msg", ".eml"}
# Ordner- und Dateinamen, die das Programm selbst vergibt: bleiben im anonymen Bericht lesbar
STRUKTUR = {
    "Daten", "Sicherung", "Dokumente", "aktuell", "alt", "Anfragen", "Archiv", "pg", "pg_wal", "base", "global", "log",
    "Rechenmerker", "Angebote", "STEP-Cache", "Austausch_Cache", "Vorschau", "Notbetrieb", "Spiegel", "Erledigt",
    "Protokoll", "Teilen", "Konfliktkopien", "Lizenz", "Anfragen_Akten", "Dateien", "Anhaenge", "_eingang",
    "_eingang_rest", "_schluessel", "STEP", "Anfrage", "Angebotsakte", "PDF", "Versionen", "Technische_Daten",
    "Schnittschemata", "Kalkulationsdaten", "_vor_Wiederherstellung", "_Versionen", "_Protokoll", "_Papierkorb",
    "_Archiv", "_Plattform", "_Persoenlich", "Austausch", "Sicherungen", "_update", "_vorige", "pgsql", "bin", "lib",
    "share", "STEP-Import", "rohrlaser.db", "pg_server.log", "pg_server.alt.log", "kopf.json", "akte.json", "ablage.json",
}


# ------------------------------------------------------------------------------------------------ Hilfen
def lang(p):
    """Windows: Pfad mit Präfix \\\\?\\ (über 260 Zeichen, wie dokumente_sicherung.lang); sonst unverändert."""
    if os.name != "nt":
        return str(p)
    t = os.path.abspath(str(p))
    if t.startswith("\\\\?\\"):
        return t
    if t.startswith("\\\\"):
        return "\\\\?\\UNC\\" + t[2:]
    return "\\\\?\\" + t


def mib(n):
    return n / 1024 / 1024


def groesse(n):
    """Bytes lesbar: '1,23 GiB' / '45,6 MiB' / '12 KiB'."""
    if n >= 1024 ** 3:
        t = f"{n / 1024 ** 3:.2f} GiB"
    elif n >= 1024 ** 2:
        t = f"{n / 1024 ** 2:.1f} MiB"
    else:
        t = f"{n / 1024:.0f} KiB"
    return t.replace(".", ",")


def prozent(teil, ganz):
    return f"{100 * teil / ganz:.1f} %".replace(".", ",") if ganz else "–"


def zeit_text(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M") if ts else "–"


class Anonym:
    """Ersetzt Namen durch Kurzzeichen (gleicher Name -> gleiches Zeichen); Programmnamen und Endungen bleiben."""

    def __init__(self, an):
        self.an = an
        self.namen = {}

    def name(self, n):
        if not self.an or n in STRUKTUR or re.fullmatch(r"(Fassung \d+|\d{4}-\d{2}-\d{2}|\d{4})", n):
            return n
        stamm, endung = os.path.splitext(n)
        m = re.match(r"^(\d{4}-\d{5}|V-[A-Z]+-\d+|A-\d{4}-\d{5})", stamm)     # Angebots-/Anfragenummern bleiben
        kern = m.group(1) if m else ""
        k = self.namen.setdefault(stamm, f"n{len(self.namen) + 1:04d}")
        return (kern + "_" + k if kern else k) + endung

    def pfad(self, rel):
        return "/".join(self.name(t) for t in rel.split("/"))


# ------------------------------------------------------------------------------------------------ Einordnung
def einordnen(art, teile):
    """(Bereich, Rolle) einer Datei. art: Art der Wurzel (daten, ablage, gemeinsam, sicherung2, ppease, programm,
    frei); teile: Pfadteile relativ zur Wurzel."""
    name = teile[-1]
    low = name.lower()
    endung = os.path.splitext(low)[1]
    if low.endswith(ZWISCHEN_ENDUNGEN):
        return "Zwischendateien (Reste abgebrochener Vorgänge)", TEMP
    if name.startswith("~$"):
        return "Office-Sperrdateien", TEMP
    if "Anfragen_Akten" in teile:
        return _akten(teile[teile.index("Anfragen_Akten") + 1:], endung)
    if art == "daten":
        return _daten(teile, endung)
    if art == "sicherung2":
        return _sicherung(teile, endung, "Zweiter Sicherungsordner")
    if art == "ablage":
        return _angebot(teile, endung)
    if art == "ppease":
        return _ppease(teile)
    if art == "gemeinsam":
        return _gemeinsam(teile, endung)
    if art == "programm":
        return _programm(teile, endung)
    return f"Ordner {art}: {_dateiart(endung)}", SONST


def _dateiart(endung):
    if endung in CAD:
        return "CAD/STEP"
    if endung == ".pdf":
        return "PDF"
    if endung in BILD:
        return "Bilder"
    if endung in MAIL:
        return "Mails"
    return "sonstige Dateien"


def _daten(t, endung):
    k = t[0]
    if k == "Sicherung":
        return _sicherung(t[1:], endung, "Sicherung")
    if k == "pg":
        if len(t) > 1 and t[1] == "pg_wal":
            return "Datenbank: Transaktionsprotokoll (pg_wal)", DATENBANK
        if len(t) > 1 and t[1] == "log":
            return "Datenbank: Server-Protokolle (pg/log)", PROTOKOLL
        return "Datenbank: PostgreSQL-Daten (pg)", DATENBANK
    if k in ("pg_server.log", "pg_server.alt.log"):      # ab 0.9.722 beim Start auf 10 MB begrenzt (M5)
        return "Datenbank: Server-Protokoll (pg_server.log)", PROTOKOLL
    if k.startswith("rohrlaser.db"):
        return "Datenbank: SQLite-Datendatei (alt/Einzelplatz)", DATENBANK
    if k == "Rechenmerker":
        return "Zwischenspeicher: Angebots-Cache (Rechenmerker)", CACHE
    if k == "STEP-Cache":
        return "Zwischenspeicher: STEP-Messung (STEP-Cache)", CACHE
    if k == "Austausch_Cache":
        return "Zwischenspeicher: Austausch-Vorschau", CACHE
    if k == "Notbetrieb":
        u = t[1] if len(t) > 2 else ""
        if u == "Spiegel":
            return "Notbetrieb: Spiegel der Serverdatenbank", SICHERUNG
        if u == "Erledigt":
            return "Notbetrieb: erledigte Notbetriebs-Datenbanken (werden nie gelöscht)", SICHERUNG
        return "Notbetrieb: Arbeitsdatenbank", DATENBANK
    if k == "Protokoll":
        return "Protokolle (Daten/Protokoll)", PROTOKOLL
    if k == "Teilen":
        if len(t) > 1 and t[1] == "Konfliktkopien":
            return "Abgleich: Konfliktkopien", SICHERUNG
        return "Abgleich: lokaler Spiegel des gemeinsamen Ordners (Teilen)", CACHE
    if k == "Archiv":
        return "Archiv-Datenbanken (archivierte Angebote)", DATENBANK
    if k == "Lizenz":
        return "Lizenz", PROGRAMM
    return f"Datenordner: sonstige ({k if len(t) > 1 else 'Dateien direkt im Datenordner'})", SONST


def _sicherung(t, endung, wo):
    if not t:
        return f"{wo}: sonstige", SICHERUNG
    k = t[0]
    if k in ("Dokumente", "Anfragen") and len(t) > 2:
        was = "Angebotsdokumente" if k == "Dokumente" else "Anfrage-Akten"
        stand = "aktueller Stand" if t[1] == "aktuell" else "ältere Stände (60 Tage)"
        return f"{wo}: Spiegel {was}, {stand}", SICHERUNG
    if k == "Archiv":
        return f"{wo}: Archiv-Sicherungen", SICHERUNG
    if len(t) == 1:
        if endung == ".db":
            return f"{wo}: Datenbank-Kopien (SQLite)", SICHERUNG
        if endung == ".pgdump":
            return f"{wo}: PostgreSQL-Abbilder (.pgdump)", SICHERUNG
        if endung == ".json":
            return f"{wo}: Beschreibungen und Dokumentenlisten", SICHERUNG
        if endung == ".zip":
            return f"{wo}: Export-/ZIP-Dateien", SICHERUNG
    return f"{wo}: sonstige", SICHERUNG


def _akten(t, endung):
    if not t:
        return "Anfrage-Akten: sonstige", SONST
    if t[0] in ("_eingang", "_eingang_rest"):
        return "Anfrage-Akten: Eingang/Reste", TEMP
    if t[0] == "_schluessel":
        return "Anfrage-Akten: Doppel-Schutz", SONST
    if any(x.startswith("_arbeit_") for x in t[:-1]):
        return "Anfrage-Akten: Arbeitskopien beim Kalkulieren (_arbeit_*)", TEMP
    if "Dateien" in t[:-1]:
        if "Anhaenge" in t[:-1]:
            return "Anfrage-Akten: aus Mails ausgepackte Anhänge (Inhalt steckt auch in der Mail)", ABGELEITET
        if endung in MAIL:
            return "Anfrage-Akten: Mails mit Anhängen (Original)", ORIGINAL
        return "Anfrage-Akten: Eingangsdateien (Original)", ORIGINAL
    return "Anfrage-Akten: Kopf und Verlauf", SONST


def _angebot(t, endung):
    """Datei in der Angebotsablage: t[0] = Angebotsordner."""
    if len(t) == 1:
        return "Angebotsablage: lose Dateien ohne Angebotsordner", ORIGINAL if endung in CAD else ABGELEITET
    innen = t[1:]
    if innen and re.fullmatch(r"Fassung \d+", innen[0]):
        innen = innen[1:]
    if not innen or len(innen) == 1:
        if endung in CAD:
            return "Angebot: CAD/STEP lose im Angebotsordner", ORIGINAL
        if endung == ".pdf":
            return "Angebot: PDF-Ausgaben (Angebot, Kalkulation, Schnittschema …)", ABGELEITET
        if endung in MAIL:
            return "Angebot: Mails (Materialanfrage, Angebot)", ABGELEITET
        if endung == ".json":
            return "Angebot: Messungen/Programmdaten (JSON)", ABGELEITET
        return f"Angebot: {_dateiart(endung)} lose im Angebotsordner", ABGELEITET
    k = innen[0]
    if k == "STEP":
        return "Angebot: STEP-Ordner (Kopie der Kundendateien)", ORIGINAL
    if k == "Anfrage":
        return "Angebot: Anfrage-Unterlagen (Mail, Formular, PDF)", ORIGINAL
    if k == "_vor_Wiederherstellung":
        return "Angebot: beiseitegelegte Stände (_vor_Wiederherstellung)", SICHERUNG
    if k == "Angebotsakte":
        u = innen[1] if len(innen) > 2 else ""
        if u == "PDF" and len(innen) > 3 and innen[2] == "Versionen":
            return "Angebotsakte: ältere PDF-Fassungen (Versionen)", ABGELEITET
        if u == "PDF":
            return "Angebotsakte: PDF aktuell (Gesamt, Kunde, Intern, Technik)", ABGELEITET
        if u == "Technische_Daten":
            return "Angebotsakte: 3D-Bilder (PNG)", ABGELEITET
        if u == "Schnittschemata":
            return "Angebotsakte: Schnittschemata", ABGELEITET
        if u == "Kalkulationsdaten":
            return "Angebotsakte: Kalkulationsdaten (JSON je Version)", ABGELEITET
        return "Angebotsakte: sonstige", ABGELEITET
    return f"Angebot: Unterordner {_dateiart(endung)}", ORIGINAL if endung in CAD else ABGELEITET


def _ppease(t):
    if "_Versionen" in t[:-1]:
        return "ERP-Ablage: ersetzte Fassungen (_Versionen, nie gelöscht)", SICHERUNG
    if "_Protokoll" in t[:-1]:
        return "ERP-Ablage: Protokoll", PROTOKOLL
    return "ERP-Ablage: Dokumente (Kopie aus der Kalkulation)", ABGELEITET


def _gemeinsam(t, endung):
    k = t[0]
    if k.startswith("Rohrlaser_") or (len(t) == 1 and endung == ".sqlite"):
        return "Gemeinsamer Ordner: Abgleichsdaten je Platz (SQLite)", DATENBANK
    if k == "Sicherungen":
        return _sicherung(t[2:] if len(t) > 2 else t[1:], endung, "Gemeinsamer Ordner Sicherungen")
    if k == "Angebote":
        if len(t) > 1:
            return _angebot(t[1:], endung)
        return "Angebotsablage: lose Dateien ohne Angebotsordner", ABGELEITET
    if k == "Rechenmerker":
        return "Gemeinsamer Ordner: geteilter Angebots-Cache", CACHE
    if k == "Austausch":
        if "_Versionen" in t[:-1]:
            return "Austausch: ersetzte Fassungen (_Versionen)", SICHERUNG
        if "_Papierkorb" in t[:-1]:
            return "Austausch: Papierkorb", SICHERUNG
        if "_Archiv" in t[:-1]:
            return "Austausch: Archiv", ORIGINAL
        return "Austausch: Dateien", ORIGINAL
    return f"Gemeinsamer Ordner: sonstige ({k if len(t) > 1 else 'Dateien direkt im Ordner'})", SONST


def _programm(t, endung):
    k = t[0]
    if k == "_update":
        return "Update: Arbeitsordner/Reste (_update)", TEMP
    if k == "_vorige":
        return "Update: vorige Programmversion (_vorige)", PROGRAMM
    if endung == ".rlupdate":
        return "Update: .rlupdate-Dateien", PROGRAMM
    if k == "pgsql":
        return "Programm: PostgreSQL-Programme", PROGRAMM
    return "Programm: Dateien", PROGRAMM


# ------------------------------------------------------------------------------------------------ Bestand
def angebot_schluessel(art, teile):
    """(Wurzelart, Angebotsordner) einer Datei in einer Ablage, sonst None. Spiegel in Sicherungen zählen mit."""
    t = list(teile)
    if art == "gemeinsam" and t and t[0] == "Angebote":
        t = t[1:]
    elif art == "daten" and t[:2] in (["Sicherung", "Dokumente"],):
        t = t[4:] if len(t) > 3 and t[2] == "alt" else t[3:]
    elif art == "sicherung2" and t[:1] == ["Dokumente"]:
        t = t[3:] if len(t) > 2 and t[1] == "alt" else t[2:]
    elif art != "ablage":
        return None
    if len(t) < 2 or t[0].startswith(("_", ".")):
        return None
    return t[0]


def durchlaufen(wurzeln, ausgabe):
    """Alle Dateien aller Wurzeln (art, pfad). Verschachtelte Wurzeln zählen nur einmal (die tiefere gewinnt),
    der Ausgabeordner und Verweise (Symlinks/Junctions) werden nicht betreten."""
    norm = {os.path.normcase(os.path.abspath(p)): art for art, p in wurzeln}
    aus = os.path.normcase(os.path.abspath(ausgabe)) if ausgabe else None      # Programmfenster: ohne Ausgabeordner
    dateien, fehler = [], []
    for art, wurzel in wurzeln:
        basis = os.path.abspath(wurzel)
        stapel = [basis]
        while stapel:
            ordner = stapel.pop()
            try:
                with os.scandir(lang(ordner)) as it:
                    eintraege = list(it)
            except OSError as e:
                fehler.append(f"{ordner}: {e}")
                continue
            for e in eintraege:
                pfad = os.path.join(ordner, e.name)
                try:
                    if e.is_symlink():
                        continue
                    if e.is_dir(follow_symlinks=False):
                        n = os.path.normcase(pfad)
                        if n == aus or (n in norm and n != os.path.normcase(basis)):
                            continue
                        stapel.append(pfad)
                    elif e.is_file(follow_symlinks=False):
                        st = e.stat(follow_symlinks=False)
                        if not st.st_ino and st.st_size >= DUP_MIN:     # Windows: Kennung nur über os.stat
                            st = os.stat(lang(pfad), follow_symlinks=False)
                        rel = os.path.relpath(pfad, basis).replace(os.sep, "/")
                        dateien.append(dict(art=art, wurzel=basis, rel=rel, pfad=pfad, groesse=st.st_size,
                                            mtime=st.st_mtime, verweise=st.st_nlink,
                                            kennung=(st.st_dev, st.st_ino) if st.st_ino else None))
                except OSError as ex:
                    fehler.append(f"{pfad}: {ex}")
    return dateien, fehler


def sha256(pfad, block=1 << 20):
    h = hashlib.sha256()
    with open(lang(pfad), "rb") as f:
        while True:
            b = f.read(block)
            if not b:
                return h.hexdigest()
            h.update(b)


def duplikate(dateien, dup_min):
    """Exakte Duplikate (gleiche SHA-256). Gehasht werden nur Dateien, deren Größe mehrfach vorkommt."""
    nach_groesse = collections.defaultdict(list)
    for d in dateien:
        if d["groesse"] >= dup_min:
            nach_groesse[d["groesse"]].append(d)
    gruppen = collections.defaultdict(list)
    fehler = []
    for g, liste in nach_groesse.items():
        if len(liste) < 2:
            continue
        for d in liste:
            try:
                d["sha256"] = sha256(d["pfad"])
            except OSError as e:
                fehler.append(f"{d['pfad']}: {e}")
                continue
            gruppen[d["sha256"]].append(d)
    return [v for v in gruppen.values() if len(v) > 1], fehler


def namensvarianten(dateien):
    """Gleicher Name bis auf Kopie-/Versionszusätze, aber anderer Inhalt bzw. andere Größe: nur kennzeichnen."""
    muster = re.compile(r"(\s*\(\d+\)|\s*-\s*Kopie(\s*\(\d+\))?|_V\d+(_\d{4}-\d{2}-\d{2}_\d{4,6})?(_[A-Z]{1,4})?|"
                        r"_\d{4}-\d{2}-\d{2}(_\d{4,6})?)$", re.I)
    gruppen = collections.defaultdict(list)
    for d in dateien:
        stamm, endung = os.path.splitext(os.path.basename(d["rel"]))
        gruppen[(muster.sub("", stamm).lower(), endung.lower())].append(d)
    erg = []
    for (stamm, endung), liste in gruppen.items():
        namen = {os.path.basename(d["rel"]) for d in liste}
        inhalte = {d.get("sha256") or d["groesse"] for d in liste}
        if len(namen) > 1 and len(inhalte) > 1 and endung not in (".json", ".jsonl", ".log", ".db", ".pgdump"):
            erg.append(liste)
    return erg


# ------------------------------------------------------------------------------------------------ Datenbank
def sqlite_lesen(pfad):
    """Nur lesend, ohne Begleitdateien anzulegen."""
    uri = "file:" + Path(pfad).resolve().as_posix().replace("?", "%3F").replace("#", "%23") + "?mode=ro&immutable=1"
    return sqlite3.connect(uri, uri=True)


def tabellen_groessen(pfad):
    """[(Tabelle, Zeilen, Bytes)] einer SQLite-Datei (dbstat, sonst Summe der Feldlängen), größte zuerst."""
    con = sqlite_lesen(pfad)
    try:
        namen = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        bytes_je = {}
        try:
            for name, g in con.execute("SELECT name, SUM(pgsize) FROM dbstat GROUP BY name"):
                bytes_je[name] = g
        except sqlite3.Error:
            for n in namen:
                spalten = [r[1] for r in con.execute(f'PRAGMA table_info("{n}")')]
                if spalten:
                    summe = " + ".join(f'IFNULL(LENGTH("{s}"), 0)' for s in spalten)
                    bytes_je[n] = con.execute(f'SELECT SUM({summe}) FROM "{n}"').fetchone()[0] or 0
        erg = []
        for n in namen:
            zeilen = con.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0]
            erg.append((n, zeilen, int(bytes_je.get(n) or 0)))
        return sorted(erg, key=lambda x: -x[2])
    finally:
        con.close()


EINSTELLUNGEN_WICHTIG = ("ablageordner", "sicherung_ordner2", "sicherungen_behalten", "sicherung_dokumente",
                         "teilen_ordner", "teilen_ablage", "teilen_sicherung", "teilen_anfragen", "anfrage_ordner",
                         "ppease_ordner", "step_cache", "step_cache_mb", "step_kopieren", "archiv_jahre",
                         "notbetrieb_spiegel_std")
GEHEIM = re.compile(r"passw|kennw|token|schluessel|geheim|secret|key", re.I)


def einstellungen_lesen(pfad):
    """Für die Analyse wichtige Einstellungen aus einer Sicherungskopie (nie Passwörter o. Ä.)."""
    con = sqlite_lesen(pfad)
    try:
        erg = {}
        for name, wert in con.execute("SELECT name, wert FROM einstellungen"):
            if name in EINSTELLUNGEN_WICHTIG and not GEHEIM.search(name):
                try:
                    erg[name] = json.loads(wert)
                except (TypeError, ValueError):
                    erg[name] = wert
        return erg
    finally:
        con.close()


def sicherungen_auflisten(dateien):
    """Je Datenbank-Sicherung (*.db in einem Sicherungsordner): Art, Zeit, Größen, Programmversion, Schema."""
    neben = {}
    for d in dateien:
        neben[os.path.normcase(d["pfad"])] = d
    erg = []
    for d in dateien:
        bereich = d.get("bereich", "")
        if not bereich.endswith("Datenbank-Kopien (SQLite)"):
            continue
        p = Path(d["pfad"])
        stamm = p.stem
        art = "laufend"
        if "_vor_" in stamm:
            art = "vor_" + re.sub(r"(_\d+)+$", "", stamm.split("_vor_", 1)[1])
        elif re.search(r"_\d{4}-\d{2}-\d{2}_[a-z]+$", stamm):
            art = stamm.rsplit("_", 1)[1]
        pg = neben.get(os.path.normcase(str(p.with_suffix(".pgdump"))))
        info = {}
        try:
            info = json.loads(Path(lang(p.with_suffix(".json"))).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        erg.append(dict(ordner=str(p.parent), name=p.name, art=art, zeit=d["mtime"], db=d["groesse"],
                        pgdump=pg["groesse"] if pg else 0, version=info.get("version", ""),
                        schema=info.get("schema", ""), anzahl=info.get("anzahl", ""), pfad=str(p)))
    return sorted(erg, key=lambda e: -e["zeit"])


# ------------------------------------------------------------------------------------------------ Orte finden
def lokaler_ordner():
    basis = os.environ.get("LOCALAPPDATA")
    return Path(basis) if basis else Path.home() / "AppData" / "Local"


def automatisch(args):
    """Orte aus zuletzt_benutzt.json und den Einstellungen der neuesten Sicherungskopie ergänzen."""
    notizen = []
    zuletzt = lokaler_ordner() / PROGRAMM_ORDNER / ZULETZT
    try:
        liste = json.loads(zuletzt.read_text(encoding="utf-8"))
        e = liste[0] if liste else {}
        args.daten = args.daten or e.get("daten")
        args.programm = args.programm or e.get("programm")
        args.ablage = args.ablage or e.get("ablage")
        notizen.append(f"Orte aus {zuletzt} (zuletzt benutzt: {e.get('zeit', '?')}, Version {e.get('version', '?')})")
    except (OSError, ValueError, IndexError, AttributeError):
        notizen.append(f"{zuletzt} nicht gefunden: Orte bitte mit --daten/--ablage angeben")
    if not args.daten:
        kand = lokaler_ordner() / PROGRAMM_ORDNER / "Daten"
        if kand.is_dir():
            args.daten = str(kand)
    einst = {}
    if args.daten:
        neueste = sorted(Path(args.daten, "Sicherung").glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
        for p in neueste[:3]:
            try:
                einst = einstellungen_lesen(p)
                notizen.append(f"Einstellungen aus der Sicherungskopie {p.name}")
                break
            except sqlite3.Error:
                continue

    def text(n):
        v = einst.get(n)
        return v.strip() if isinstance(v, str) else ""

    if text("ablageordner") and not args.ablage_gesetzt:
        args.ablage = text("ablageordner")
    args.sicherung2 = args.sicherung2 or text("sicherung_ordner2") or None
    args.gemeinsam = args.gemeinsam or text("teilen_ordner") or None
    args.ppease = args.ppease or text("ppease_ordner") or None
    return einst, notizen


def laufwerk(pfad):
    """Kennung des Laufwerks (Windows: Laufwerksbuchstabe bzw. \\\\server\\freigabe, sonst Gerätenummer) oder None."""
    if not pfad:
        return None
    p = os.path.abspath(str(pfad))
    if os.name == "nt":
        return os.path.splitdrive(p)[0].lower() or None
    while not os.path.exists(p) and os.path.dirname(p) != p:
        p = os.path.dirname(p)
    try:
        return os.stat(p).st_dev
    except OSError:
        return None


def gleiches_laufwerk(a, b):
    """True, wenn beide Ordner auf demselben Laufwerk liegen (zweite Sicherung schützt dann nicht vor Plattenausfall
    oder voller Platte, Maßnahme M4)."""
    la, lb = laufwerk(a), laufwerk(b)
    return la is not None and la == lb


# ------------------------------------------------------------------------------------------------ Auswertung
def auswerten(args):
    t0 = time.monotonic()
    einst, notizen = automatisch(args) if args.auto else ({}, [])
    wurzeln = []
    for art, wert in (("daten", args.daten), ("ablage", args.ablage), ("gemeinsam", args.gemeinsam),
                      ("sicherung2", args.sicherung2), ("ppease", args.ppease), ("programm", args.programm)):
        if wert and Path(wert).is_dir():
            wurzeln.append((art, str(Path(wert).resolve())))
        elif wert:
            notizen.append(f"Ordner {art} nicht gefunden: {wert}")
    for zusatz in args.ordner or []:
        name, _, pfad = zusatz.partition("=")
        if pfad and Path(pfad).is_dir():
            art = name.strip() or "frei"
            if art.lower() in ARTEN:        # --ordner Ablage=… wie --ablage einordnen (Codex-Review #908)
                art = art.lower()
            wurzeln.append((art, str(Path(pfad).resolve())))
    if not wurzeln:
        raise SystemExit("Kein Ordner zum Untersuchen gefunden (--auto oder --daten/--ablage … angeben).")
    # eindeutig: dieselbe Wurzel nur einmal (die erste Art gewinnt)
    gesehen, eindeutig = set(), []
    for art, p in wurzeln:
        n = os.path.normcase(p)
        if n not in gesehen:
            gesehen.add(n)
            eindeutig.append((art, p))
    wurzeln = eindeutig
    if not einst and args.daten:
        for p in sorted(Path(args.daten, "Sicherung").glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)[:3]:
            try:
                einst = einstellungen_lesen(p)
                break
            except sqlite3.Error:
                continue

    dateien, fehler = durchlaufen(wurzeln, args.ausgabe)
    # feste Verweise (doppelte_dateien, 15.12.2026): eine Datei mit mehreren Namen belegt den Platz nur einmal
    verweise, gesehen = 0, set()
    for d in dateien:
        k = d.get("kennung") if d.get("verweise", 1) > 1 else None
        if k is None:
            continue
        if k in gesehen:
            d["groesse_name"], d["groesse"] = d["groesse"], 0
            verweise += 1
        gesehen.add(k)
    for d in dateien:
        d["bereich"], d["rolle"] = einordnen(d["art"], d["rel"].split("/"))
        d["endung"] = os.path.splitext(d["rel"])[1].lower() or "(ohne)"
        d["angebot"] = angebot_schluessel(d["art"], d["rel"].split("/"))
    gesamt = sum(d["groesse"] for d in dateien)

    def summe(schluessel):
        s = collections.defaultdict(lambda: [0, 0])
        for d in dateien:
            k = schluessel(d)
            s[k][0] += d["groesse"]
            s[k][1] += 1
        return sorted(([k, v[0], v[1]] for k, v in s.items()), key=lambda x: -x[1])

    erg = dict(format=FORMAT, erstellt=datetime.datetime.now().isoformat(timespec="seconds"), anonym=args.anonym,
               wurzeln=[dict(art=a, pfad=p) for a, p in wurzeln], notizen=notizen, gesamt=gesamt,
               dateien_anzahl=len(dateien), einstellungen=einst, verweise=verweise)
    erg["bereiche"] = summe(lambda d: d["bereich"])
    erg["rollen"] = summe(lambda d: d["rolle"])
    erg["je_wurzel"] = summe(lambda d: d["art"])
    erg["endungen"] = summe(lambda d: d["endung"])[:40]
    erg["laufwerke"] = []
    for art, p in wurzeln:
        try:
            du = shutil.disk_usage(p)
            erg["laufwerke"].append(dict(art=art, pfad=p, frei=du.free, gesamt=du.total))
        except OSError:
            pass

    # je Angebot
    ang = collections.defaultdict(lambda: collections.Counter())
    for d in dateien:
        if not d["angebot"]:
            continue
        a = ang[d["angebot"]]
        spiegel = d["art"] != "ablage" and not (d["art"] == "gemeinsam" and d["rel"].startswith("Angebote/"))
        if spiegel:
            a["spiegel"] += d["groesse"]
            continue
        a["gesamt"] += d["groesse"]
        a["dateien"] += 1
        a[d["rolle"]] += d["groesse"]
        a["n_" + d["rolle"]] += 1
        b = d["bereich"]
        if d["endung"] == ".pdf":
            a["pdf"] += 1
        if "Versionen" in b:
            a["pdf_versionen"] += 1
        if d["endung"] in (".stp", ".step", ".igs", ".iges"):
            a["step"] += 1
        if d["endung"] in MAIL:
            a["mails"] += 1
        if re.search(r"/Fassung \d+/", d["rel"]):
            a["fassungen_bytes"] += d["groesse"]
    groessen = sorted(v["gesamt"] for v in ang.values() if v["gesamt"])
    erg["angebote"] = dict(anzahl=len(groessen))
    if groessen:
        erg["angebote"].update(summe=sum(groessen), mittel=statistics.mean(groessen), median=statistics.median(groessen),
                               p90=groessen[min(len(groessen) - 1, int(0.9 * len(groessen)))], maximum=groessen[-1],
                               spiegel=sum(v["spiegel"] for v in ang.values()))
    erg["angebote"]["liste"] = sorted(([k, dict(v)] for k, v in ang.items()), key=lambda x: -x[1].get("gesamt", 0))

    # größte Dateien
    erg["top_dateien"] = [dict(pfad=d["pfad"], rel=d["rel"], art=d["art"], groesse=d["groesse"], bereich=d["bereich"],
                               zeit=d["mtime"]) for d in sorted(dateien, key=lambda d: -d["groesse"])[:TOP_DATEIEN]]

    # Sicherungen
    erg["sicherungen"] = sicherungen_auflisten(dateien)
    neueste = next((s for s in erg["sicherungen"] if s["db"] > 0), None)
    erg["tabellen"] = []
    if neueste:
        try:
            erg["tabellen"] = tabellen_groessen(neueste["pfad"])
            erg["tabellen_quelle"] = neueste["name"]
        except sqlite3.Error as e:
            notizen.append(f"Tabellengrößen nicht lesbar ({neueste['name']}): {e}")

    # Duplikate
    erg["duplikate"] = dict(gruppen=0, ueberzaehlig=0, eindeutig_gesamt=gesamt, muster=[], top=[])
    if not args.ohne_hash:
        gruppen, hfehler = duplikate(dateien, args.dup_min)
        fehler += hfehler
        ueber = sum(g[0]["groesse"] * (len(g) - 1) for g in gruppen)
        muster = collections.Counter()
        muster_n = collections.Counter()
        for g in gruppen:
            k = " + ".join(sorted({d["bereich"] for d in g}))
            muster[k] += g[0]["groesse"] * (len(g) - 1)
            muster_n[k] += 1
        top = sorted(gruppen, key=lambda g: -g[0]["groesse"] * (len(g) - 1))[:TOP_DUP]
        erg["duplikate"] = dict(
            gruppen=len(gruppen), ueberzaehlig=ueber, eindeutig_gesamt=gesamt - ueber,
            muster=[[k, v, muster_n[k]] for k, v in muster.most_common(25)],
            top=[dict(groesse=g[0]["groesse"], anzahl=len(g), sha256=g[0]["sha256"][:16],
                      orte=[dict(rel=d["rel"], art=d["art"], bereich=d["bereich"]) for d in g[:12]]) for g in top])
    erg["namensvarianten"] = [[dict(rel=d["rel"], art=d["art"], groesse=d["groesse"]) for d in g[:8]]
                              for g in sorted(namensvarianten(dateien), key=lambda g: -sum(d["groesse"] for d in g))[:20]]
    erg["fehler"] = fehler[:200]
    erg["fehler_anzahl"] = len(fehler)
    erg["dauer_s"] = round(time.monotonic() - t0, 1)
    return erg, dateien


# ------------------------------------------------------------------------------------------------ Bericht
def bericht(erg, an):
    A = Anonym(an)
    z = []
    w = z.append
    w(f"# Speicheranalyse Rohrlaser-Kalkulation ({erg['erstellt'][:16].replace('T', ' ')})\n")
    w("Nur lesend erstellt mit der Speicheranalyse (Programm bzw. `werkzeuge/speicheranalyse.py`). Es wurde nichts gelöscht oder geändert.\n")
    w(f"- Dateien: {erg['dateien_anzahl']:,}".replace(",", ".") + f", gesamt **{groesse(erg['gesamt'])}** "
      f"({erg['gesamt']:,} Bytes)".replace(",", "."))
    d = erg["duplikate"]
    if d["gruppen"]:
        w(f"- Exakte Duplikate (SHA-256): {d['gruppen']} Gruppen, überzählige Kopien **{groesse(d['ueberzaehlig'])}** "
          f"({prozent(d['ueberzaehlig'], erg['gesamt'])}); ohne Duplikate wären es {groesse(d['eindeutig_gesamt'])}")
    w(f"- Dauer {erg['dauer_s']} s" + (f", {erg['fehler_anzahl']} nicht lesbare Einträge" if erg["fehler_anzahl"] else ""))
    w("\n## Untersuchte Ordner\n")
    w("| Art | Ordner | Belegt | Laufwerk frei |\n|---|---|---:|---:|")
    belegt = {k: v for k, v, _ in erg["je_wurzel"]}
    frei = {lw["art"]: lw for lw in erg["laufwerke"]}
    for x in erg["wurzeln"]:
        lw = frei.get(x["art"])
        pfad = x["pfad"] if not an else f"({x['art']})"
        w(f"| {x['art']} | {pfad} | {groesse(belegt.get(x['art'], 0))} | "
          f"{groesse(lw['frei']) + ' von ' + groesse(lw['gesamt']) if lw else '–'} |")
    for n in erg["notizen"]:
        w(f"- {_ohne_pfade(n) if an else n}")
    if erg.get("einstellungen"):
        w("\nEinstellungen (aus der neuesten Sicherungskopie): " + ", ".join(
            f"`{k}` = {('(gesetzt)' if an and isinstance(v, str) and v else repr(v))}"
            for k, v in sorted(erg["einstellungen"].items())))
    w("\n## Speicherverteilung nach Rolle\n")
    w("| Rolle | Größe | Anteil | Dateien |\n|---|---:|---:|---:|")
    for k, g, n in erg["rollen"]:
        w(f"| {k} | {groesse(g)} | {prozent(g, erg['gesamt'])} | {n} |")
    w("\n## Speicherverteilung nach Bereich\n")
    w("| Bereich | Rolle | Größe | Anteil | Dateien |\n|---|---|---:|---:|---:|")
    rolle = erg.get("rolle_je_bereich", {})
    for k, g, n in erg["bereiche"]:
        w(f"| {k} | {rolle.get(k, '')} | {groesse(g)} | {prozent(g, erg['gesamt'])} | {n} |")
    w("\n## Dateitypen\n")
    w("| Endung | Größe | Anteil | Dateien |\n|---|---:|---:|---:|")
    for k, g, n in erg["endungen"]:
        w(f"| {k} | {groesse(g)} | {prozent(g, erg['gesamt'])} | {n} |")
    a = erg["angebote"]
    w("\n## Angebote (Angebotsordner in der Ablage)\n")
    if a.get("anzahl"):
        w(f"- Angebotsordner: {a['anzahl']}, zusammen {groesse(a['summe'])}; zusätzlich in Sicherungsspiegeln "
          f"{groesse(a['spiegel'])}")
        w(f"- je Angebot: Mittel {groesse(a['mittel'])}, Median {groesse(a['median'])}, 90. Perzentil "
          f"{groesse(a['p90'])}, Maximum {groesse(a['maximum'])}")
        w(f"\n### Die {TOP_ANGEBOTE} größten Angebotsordner\n")
        w("| Angebot | Gesamt | Original | abgeleitet | Sicherung | Dateien | PDF | davon Versionen | STEP | Mails | "
          "in Spiegeln |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for name, v in a["liste"][:TOP_ANGEBOTE]:
            w(f"| {A.name(name)} | {groesse(v.get('gesamt', 0))} | {groesse(v.get(ORIGINAL, 0))} | "
              f"{groesse(v.get(ABGELEITET, 0))} | {groesse(v.get(SICHERUNG, 0))} | {v.get('dateien', 0)} | "
              f"{v.get('pdf', 0)} | {v.get('pdf_versionen', 0)} | {v.get('step', 0)} | {v.get('mails', 0)} | "
              f"{groesse(v.get('spiegel', 0))} |")
    else:
        w("Keine Angebotsordner gefunden (Ablage nicht angegeben oder leer).")
    w(f"\n## Die {TOP_DATEIEN} größten Dateien\n")
    w("| Größe | Bereich | Datei | Stand |\n|---:|---|---|---|")
    for x in erg["top_dateien"]:
        w(f"| {groesse(x['groesse'])} | {x['bereich']} | {x['art']}: {A.pfad(x['rel'])} | {zeit_text(x['zeit'])} |")
    w("\n## Sicherungen\n")
    s = erg["sicherungen"]
    if s:
        arten = collections.defaultdict(lambda: [0, 0, 0])
        for e in s:
            k = (A.pfad(e["ordner"]) if not an else Path(e["ordner"]).name, e["art"])
            arten[k][0] += 1
            arten[k][1] += e["db"]
            arten[k][2] += e["pgdump"]
        w("| Ordner | Art | Anzahl | SQLite-Kopien | PostgreSQL-Abbilder |\n|---|---|---:|---:|---:|")
        for (o, art), (n, db, pg) in sorted(arten.items(), key=lambda x: -(x[1][1] + x[1][2])):
            w(f"| {o} | {art} | {n} | {groesse(db)} | {groesse(pg)} |")
        w("\n| Sicherung | Art | Stand | SQLite | .pgdump | Version | Schema |\n|---|---|---|---:|---:|---|---|")
        for e in s[:60]:
            w(f"| {e['name']} | {e['art']} | {zeit_text(e['zeit'])} | {groesse(e['db'])} | {groesse(e['pgdump'])} | "
              f"{e['version']} | {e['schema']} |")
    else:
        w("Keine Datenbank-Sicherungen gefunden.")
    if erg["tabellen"]:
        w(f"\n## Datenbank: Tabellen (aus der Sicherungskopie {erg.get('tabellen_quelle', '')})\n")
        w("| Tabelle | Zeilen | Größe |\n|---|---:|---:|")
        for n, zeilen, g in erg["tabellen"][:40]:
            w(f"| {n} | {zeilen} | {groesse(g)} |")
    if d["gruppen"]:
        w("\n## Duplikate: wo dieselbe Datei mehrfach liegt\n")
        w("Muster = Bereiche, in denen dieselbe Datei (gleiche SHA-256) gleichzeitig liegt; „überzählig“ = alles "
          "außer einer Kopie.\n")
        w("| Muster | überzählig | Gruppen |\n|---|---:|---:|")
        for k, g, n in d["muster"]:
            w(f"| {k} | {groesse(g)} | {n} |")
        w("\n### Größte Duplikatgruppen\n")
        for x in d["top"][:20]:
            w(f"- {groesse(x['groesse'])} × {x['anzahl']} (SHA {x['sha256']}…): " + "; ".join(
                f"{o['art']}: {A.pfad(o['rel'])}" for o in x["orte"]))
    if erg["namensvarianten"]:
        w("\n## Namensvarianten (nur Hinweis, Inhalt verschieden, nichts zusammenführen)\n")
        for g in erg["namensvarianten"][:15]:
            w("- " + "; ".join(f"{A.pfad(x['rel'])} ({groesse(x['groesse'])})" for x in g))
    if erg["fehler"]:
        w(f"\n## Nicht lesbar ({erg['fehler_anzahl']})\n")
        for f in erg["fehler"][:30]:
            w(f"- {f if not an else '(Pfad verborgen)'}")
    return "\n".join(z) + "\n"


def _ohne_pfade(text):
    return re.sub(r"[A-Za-z]:\\[^ ]*|\\\\[^ ]*|/[^ ]+", "(Pfad)", text)


def vergleich(alt_pfad, neu_pfad):
    alt = json.loads(Path(alt_pfad).read_text(encoding="utf-8"))
    neu = json.loads(Path(neu_pfad).read_text(encoding="utf-8"))
    a = {k: (g, n) for k, g, n in alt["bereiche"]}
    b = {k: (g, n) for k, g, n in neu["bereiche"]}
    z = [f"# Speicherwachstum {alt['erstellt'][:16]} → {neu['erstellt'][:16]}\n",
         f"Gesamt: {groesse(alt['gesamt'])} → {groesse(neu['gesamt'])} "
         f"(Änderung {'+' if neu['gesamt'] >= alt['gesamt'] else '-'}{groesse(abs(neu['gesamt'] - alt['gesamt']))})\n",
         f"Angebotsordner: {alt['angebote'].get('anzahl', 0)} → {neu['angebote'].get('anzahl', 0)}\n",
         "| Bereich | vorher | nachher | Änderung | Dateien vorher → nachher |", "|---|---:|---:|---:|---|"]
    for k in sorted(set(a) | set(b), key=lambda k: -abs(b.get(k, (0, 0))[0] - a.get(k, (0, 0))[0])):
        ga, na = a.get(k, (0, 0))
        gb, nb = b.get(k, (0, 0))
        if ga == gb and na == nb:
            continue
        z.append(f"| {k} | {groesse(ga)} | {groesse(gb)} | {'+' if gb >= ga else '-'}{groesse(abs(gb - ga))} | "
                 f"{na} → {nb} |")
    return "\n".join(z) + "\n"


def optionen(daten=None, ablage=None, gemeinsam=None, sicherung2=None, ppease=None, programm=None, ordner=None,
             ausgabe=None, anonym=False, ohne_hash=False, dup_min=DUP_MIN, auto=False):
    """Aufrufwerte wie von der Befehlszeile (für das Programmfenster „Speicher und Sicherungen“)."""
    return argparse.Namespace(auto=auto, daten=daten, ablage=ablage, gemeinsam=gemeinsam, sicherung2=sicherung2,
                              ppease=ppease, programm=programm, ordner=list(ordner or []), ausgabe=ausgabe or "",
                              anonym=anonym, csv=False, ohne_hash=ohne_hash, dup_min=dup_min,
                              ablage_gesetzt=bool(ablage), vergleich=None)


def schreiben(erg, dateien, ausgabe, anonym=False, mit_csv=False):
    """Ergebnis in den Ausgabeordner: ergebnis.json, bericht.md und auf Wunsch dateien.csv (anonym: ohne Pfade
    und Namen). Ändert erg (anonymisiert) und gibt den Ordner zurück."""
    erg["rolle_je_bereich"] = {d["bereich"]: d["rolle"] for d in dateien}
    aus = Path(ausgabe)
    aus.mkdir(parents=True, exist_ok=True)
    if anonym:     # JSON ohne Pfade und Namen
        A = Anonym(True)
        erg["wurzeln"] = [dict(art=x["art"], pfad="") for x in erg["wurzeln"]]
        erg["laufwerke"] = [dict(x, pfad="") for x in erg["laufwerke"]]
        erg["einstellungen"] = {k: ("(gesetzt)" if isinstance(v, str) and v else v)
                                for k, v in erg["einstellungen"].items()}
        erg["top_dateien"] = [dict(x, pfad="", rel=A.pfad(x["rel"])) for x in erg["top_dateien"]]
        erg["angebote"]["liste"] = [[A.name(k), v] for k, v in erg["angebote"]["liste"]]
        erg["sicherungen"] = [dict(x, ordner=A.name(Path(x["ordner"]).name), name=A.name(x["name"]), pfad="")
                              for x in erg["sicherungen"]]
        if erg.get("tabellen_quelle"):
            erg["tabellen_quelle"] = A.name(erg["tabellen_quelle"])
        for g in erg["duplikate"]["top"]:
            g["orte"] = [dict(o, rel=A.pfad(o["rel"])) for o in g["orte"]]
        erg["namensvarianten"] = [[dict(x, rel=A.pfad(x["rel"])) for x in g] for g in erg["namensvarianten"]]
        erg["fehler"] = []
        erg["notizen"] = [_ohne_pfade(n) for n in erg["notizen"]]
    (aus / "ergebnis.json").write_text(json.dumps(erg, ensure_ascii=False, indent=1), encoding="utf-8")
    (aus / "bericht.md").write_text(bericht(erg, anonym), encoding="utf-8")
    if mit_csv:
        A = Anonym(anonym)
        with open(aus / "dateien.csv", "w", newline="", encoding="utf-8-sig") as f:
            sch = csv.writer(f, delimiter=";")
            sch.writerow(["Art", "Pfad", "Bytes", "MiB", "Bereich", "Rolle", "Angebot", "Geändert", "SHA-256"])
            for d in sorted(dateien, key=lambda d: -d["groesse"]):
                sch.writerow([d["art"], A.pfad(d["rel"]), d["groesse"], f"{mib(d['groesse']):.3f}".replace(".", ","),
                              d["bereich"], d["rolle"], A.name(d["angebot"]) if d["angebot"] else "",
                              zeit_text(d["mtime"]), d.get("sha256", "")])
    return aus


def main(argv=None):
    ap = argparse.ArgumentParser(description="Speicheranalyse (nur lesend)")
    ap.add_argument("--auto", action="store_true", help="Orte selbst finden (zuletzt benutzt + Einstellungen)")
    ap.add_argument("--daten", help="Datenordner (mit pg/, Sicherung/ …)")
    ap.add_argument("--ablage", help="Angebotsablage (Ordner mit den Angebotsordnern)")
    ap.add_argument("--gemeinsam", help="gemeinsamer Ordner der Mitarbeiter")
    ap.add_argument("--sicherung2", help="zweiter Sicherungsordner")
    ap.add_argument("--ppease", help="Hauptordner der ERP-Ablage")
    ap.add_argument("--programm", help="Programmordner (Update-Reste)")
    ap.add_argument("--ordner", action="append", help="weiterer Ordner NAME=PFAD (z. B. Server-Ablage)")
    ap.add_argument("--ausgabe", help="Ausgabeordner (Vorgabe: speicheranalyse_<Zeit> im aktuellen Ordner)")
    ap.add_argument("--anonym", action="store_true", help="Namen im Bericht durch Kurzzeichen ersetzen")
    ap.add_argument("--csv", action="store_true", help="zusätzlich dateien.csv (jede Datei mit Bereich)")
    ap.add_argument("--ohne-hash", action="store_true", help="keine Duplikatsuche (schneller)")
    ap.add_argument("--dup-min", type=int, default=DUP_MIN, help="Duplikate ab dieser Größe in Bytes suchen")
    ap.add_argument("--vergleich", nargs=2, metavar=("ALT", "NEU"), help="zwei ergebnis.json vergleichen")
    args = ap.parse_args(argv)
    if args.vergleich:
        text = vergleich(*args.vergleich)
        print(text)
        return 0
    args.ablage_gesetzt = bool(args.ablage)
    args.ausgabe = args.ausgabe or f"speicheranalyse_{datetime.datetime.now():%Y-%m-%d_%H%M%S}"
    erg, dateien = auswerten(args)
    aus = schreiben(erg, dateien, args.ausgabe, args.anonym, args.csv)
    print(f"Fertig: {len(dateien)} Dateien, {groesse(erg['gesamt'])}, Bericht {aus / 'bericht.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
