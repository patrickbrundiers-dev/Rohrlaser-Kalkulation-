"""Verbindung zur Datenbank überwachen, neu aufbauen, Eingaben nicht verlieren (Datenbank-Auftrag 19.11.2026, Schritt 5).

PostgreSQL läuft auf jedem PC als eigener Server (pg_lokal). Bricht die Verbindung ab (Server beendet, PC aus dem
Ruhezustand, Virenscanner hält den Port), gilt:
- Lesen baut die Verbindung von selbst neu auf (db_verbindung), auch mit Neustart des Servers dieses PCs
  (PostgresVerbindung.wiederbeleben, gesetzt in datenspeicher);
- eine Eingabe, die gerade nicht gespeichert werden kann, geht nicht verloren: speichern() versucht einmal neu zu
  verbinden; klappt das nicht, merkt es die Eingabe (mit gelesener Version und angezeigtem Wert, Schritt 3) und
  meldet SpaeterGespeichert. Der Wächter im Hauptfenster prüft alle PRUEF_MS die Verbindung und trägt gemerkte
  Eingaben in ihrer Reihenfolge nach, sobald die Datenbank wieder da ist. Hat jemand dasselbe Feld inzwischen
  geändert, kommt die Rückfrage aus Schritt 3 (konflikt_dialog).
Ohne Qt bis auf Waechter (QTimer).

Plan „Serverbetrieb robuster“, Paket S2 (Patrick 25.12.2026): gemerkte Eingaben stehen zusätzlich als Datei neben der
Merkdatei (AUSSTEHEND_DATEI, atomar geschrieben), damit sie einen Absturz oder ein Beenden überleben. Jede Eingabe ist
ein Vorgang mit eigener Kennung (UUID) und Zeitpunkt (UTC), Kürzel und Arbeitsplatz, Art (feld/position/angebot),
Tabelle, Zeile, Feld, neuem Wert, gelesener Version und angezeigtem Wert. Nach dem Neustart trägt der Wächter sie in
ihrer Reihenfolge nach (nur die des angemeldeten Kürzels). Steht der neue Wert schon in der Datenbank (Absturz
zwischen Speichern und Austragen), zählt der Vorgang als erledigt: genau einmal. Verworfene Vorgänge (inzwischen
woanders geändert) kommen mit Grund in VERWORFEN_DATEI, nie still weg. Format: siehe vorgang().

Nach NOTBETRIEB_NACH_S ohne Server bietet der Wächter im Serverbetrieb den Wechsel in den Notbetrieb an (Knopf in der
Meldung, nie automatisch, Entscheidung E4); der Wechsel selbst: Hauptfenster.notbetrieb_wechseln
(server_dialog; über das Fenster, damit dieses Qt-freie Modul keine Oberfläche importiert).
"""
import contextlib
import datetime
import json
import os
import time
import uuid
from pathlib import Path

from . import db_verbindung

PRUEF_MS = 15_000
AUSSTEHEND_DATEI = "ausstehende_eingaben.json"
VERWORFEN_DATEI = "verworfene_eingaben.jsonl"
FORMAT = 1
NOTBETRIEB_NACH_S = 120         # E4: nach 2 Minuten ohne Server den Notbetrieb anbieten
ARTEN = ("feld", "position", "angebot")


class SpaeterGespeichert(Exception):
    """Keine Verbindung: die Eingabe ist gemerkt und wird nachgetragen."""


def _v(db):
    return getattr(db.con, "v", None)


def neu_verbinden(db):
    """Verbindung neu aufbauen (mit Neustart des Servers dieses PCs). VerbindungWeg, wenn es nicht geht."""
    v = _v(db)
    if v is None or not hasattr(v, "neu_verbinden"):
        return
    v.neu_verbinden()
    db.con._offen = False           # eine offene Transaktion der Hülle ging mit der alten Verbindung verloren


def erreichbar(db):
    """True, wenn die Datenbank antwortet (baut eine abgebrochene Verbindung dabei neu auf)."""
    try:
        db.con.execute("SELECT 1").fetchone()
        return True
    except db_verbindung.VerbindungWeg:
        try:
            neu_verbinden(db)
            db.con.execute("SELECT 1").fetchone()
            return True
        except db_verbindung.DbFehler:
            return False


def _wer(db):
    """(Kürzel, Platz) ohne Netz: Serverbetrieb aus der Anmeldung, sonst einmal gelesen und gemerkt (bei Abbruch
    leer; ein Vorgang ohne Kürzel gilt für jeden)."""
    s = getattr(db, "server", None)
    if s is not None:
        return str(s.kuerzel or "").upper(), str(s.platz or "")
    wer = getattr(db, "_vorgang_wer", None)
    if wer is None:
        from . import server_betrieb
        try:
            k = str(db.einstellung("benutzer_kuerzel") or "").upper()
        except db_verbindung.DbFehler:
            return "", server_betrieb.platz()
        wer = db._vorgang_wer = (k, server_betrieb.platz())
    return wer


_OHNE = object()


def vorgang(db, art, zeile_id, feld, wert, version=None, erwartet=_OHNE, tabelle=None, text=""):
    """Ein gemerkter Vorgang (Format 1, auch Grundlage einer späteren Offline-Warteschlange):
    id (UUID4), zeit (UTC, ISO 8601), kuerzel, platz, art (feld = Stammdaten-/Tabellenfeld über db.aendern,
    position = db.position_aendern, angebot = db.angebot_aendern), tabelle (nur feld), zeile (id), feld, wert,
    version (beim Lesen), erwartet (angezeigter Wert; fehlt der Schlüssel, wird er nicht geprüft), erzwingen (nach
    Rückfrage „meine Eingabe“), text (Anzeige)."""
    if art not in ARTEN:
        raise ValueError(f"unbekannte Art {art!r}")
    k, platz = _wer(db)
    v = dict(format=FORMAT, id=str(uuid.uuid4()),
             zeit=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
             kuerzel=k, platz=platz, art=art, tabelle=tabelle, zeile=zeile_id, feld=feld, wert=wert,
             version=version, erzwingen=False, text=text)
    if erwartet is not _OHNE:
        v["erwartet"] = erwartet
    return v


def ausfuehren(db, v, erzwingen=False):
    """Einen Vorgang in die Datenbank schreiben (ohne Oberfläche). Ergebnis: neue Version."""
    erzwingen = erzwingen or v.get("erzwingen")
    pruef = {}
    if not erzwingen:
        pruef["version"] = v.get("version")
        if "erwartet" in v:
            pruef["erwartet"] = v["erwartet"]
    if v["art"] == "feld":
        return db.aendern(v["tabelle"], v["zeile"], v["feld"], v["wert"], **pruef)
    if v["art"] == "position":
        return db.position_aendern(v["zeile"], v["feld"], v["wert"], **pruef)
    if v["art"] == "angebot":
        return db.angebot_aendern(v["zeile"], v["feld"], v["wert"], **pruef)
    raise ValueError(f"unbekannte Art {v.get('art')!r}")


def datei(db, name=AUSSTEHEND_DATEI):
    """Datei der gemerkten Eingaben neben der Merkdatei dieser Datenbank (None ohne Pfad, z. B. Tests im Speicher)."""
    p = getattr(db, "pfad", None)
    return None if p is None else Path(p).parent / name


def _datei_lesen(db):
    d = datei(db)
    if d is None or not d.exists():
        return []
    try:
        inhalt = json.loads(d.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        from . import protokoll
        protokoll.warnung(f"Gemerkte Eingaben nicht lesbar ({d}): {e}")
        with contextlib.suppress(OSError):          # nicht überschreiben: zur Prüfung beiseitelegen
            d.replace(d.with_name(d.name + f".defekt-{int(time.time())}"))
        return []
    return [v for v in inhalt.get("vorgaenge", []) if isinstance(v, dict) and v.get("art") in ARTEN]


def _datei_schreiben(db):
    """Alle Vorgänge dieser Datenbank (auch fremder Kürzel, die nicht geladen wurden) atomar schreiben."""
    d = datei(db)
    if d is None:
        return False
    eigene = [e["vorgang"] for e in ausstehend(db) if e.get("vorgang")]
    alle = list(getattr(db, "_ausstehend_fremd", [])) + eigene
    try:
        if not alle:
            with contextlib.suppress(FileNotFoundError):
                d.unlink()
            return True
        tmp = d.with_name(d.name + ".neu")
        tmp.write_text(json.dumps(dict(format=FORMAT, vorgaenge=alle), ensure_ascii=False, indent=1,
                                  default=str), encoding="utf-8")
        with open(tmp, "rb+") as f:
            os.fsync(f.fileno())
        os.replace(tmp, d)
        return True
    except OSError as e:
        from . import protokoll
        protokoll.warnung(f"Gemerkte Eingaben nicht als Datei geschrieben ({d}): {e}")
        return False


def _verworfen_melden(db, v, grund):
    d = datei(db, VERWORFEN_DATEI)
    if d is None or not v:
        return
    zeile = dict(v, verworfen=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                 grund=grund)
    try:
        with open(d, "a", encoding="utf-8") as f:
            f.write(json.dumps(zeile, ensure_ascii=False, default=str) + "\n")
    except OSError:
        pass


def _eintrag(db, text, tun, v):
    e = dict(text=text, tun=tun, zeit=time.time(), vorgang=v)
    if tun is None:
        e["tun"] = lambda erzwingen=False, db=db, v=v: ausfuehren(db, v, erzwingen)
    return e


def ausstehend(db):
    """Gemerkte, noch nicht gespeicherte Eingaben dieser Datenbank: [dict(text, tun, zeit, vorgang)]. Beim ersten
    Aufruf kommen die Vorgänge des angemeldeten Kürzels aus der Datei dazu (nach Absturz oder Beenden)."""
    liste = getattr(db, "_ausstehend", None)
    if liste is None:
        liste = db._ausstehend = []
        geladen = _datei_lesen(db)
        if geladen:
            k = _wer(db)[0]

            def eigen(v):
                return str(v.get("kuerzel") or "").upper() in ("", k)
            db._ausstehend_fremd = [v for v in geladen if not eigen(v)]
            liste.extend(_eintrag(db, v.get("text") or v["feld"], None, v) for v in geladen if eigen(v))
    return liste


def merken(db, text, tun, v=None):
    """Eingabe merken (im Speicher und, mit Vorgang, in der Datei)."""
    ausstehend(db).append(_eintrag(db, text, tun, v))
    if v is not None:
        _datei_schreiben(db)


def speichern(db, tun, text, vorgang_=None):
    """tun() ausführen (eine Eingabe speichern). Bricht die Verbindung ab: einmal neu verbinden und wiederholen;
    geht auch das nicht, Eingabe merken (vorgang_: auch als Datei, S2) und SpaeterGespeichert auslösen. Andere
    Fehler (Konflikt, ValueError) gehen unverändert an den Aufrufer."""
    if ausstehend(db):                  # Reihenfolge wahren: erst die älteren Eingaben
        nachtragen(db)
        if ausstehend(db):
            merken(db, text, tun, vorgang_)
            raise SpaeterGespeichert(text)
    try:
        return tun()
    except db_verbindung.VerbindungWeg:
        try:
            neu_verbinden(db)
            return tun()
        except db_verbindung.VerbindungWeg:
            merken(db, text, tun, vorgang_)
            raise SpaeterGespeichert(text) from None


def nachtragen(db, konflikt=None):
    """Gemerkte Eingaben der Reihe nach speichern, solange die Verbindung steht. konflikt(k) bei einem
    AenderungsKonflikt: True = trotzdem speichern (tun(erzwingen=True)), sonst verwerfen. Ergebnis: (gespeichert,
    verworfen, offen)."""
    from .datenbank import AenderungsKonflikt
    liste = ausstehend(db)
    gespeichert = verworfen = 0
    if liste and not erreichbar(db):
        return 0, 0, len(liste)
    geaendert = False

    def fertig(e, grund=None):
        nonlocal geaendert
        liste.pop(0)
        if e.get("vorgang"):
            geaendert = True
            if grund:
                _verworfen_melden(db, e["vorgang"], grund)
    try:
        while liste:
            e = liste[0]
            try:
                e["tun"]()
            except db_verbindung.VerbindungWeg:
                break
            except AenderungsKonflikt as k:
                v = e.get("vorgang") or {}
                if v and not k.geloescht and k.jetzt == v.get("wert"):
                    gespeichert += 1            # steht schon so in der Datenbank (genau einmal)
                    fertig(e)
                    continue
                if konflikt is not None and konflikt(k):
                    try:
                        e["tun"](erzwingen=True)
                        gespeichert += 1
                    except db_verbindung.VerbindungWeg:
                        break
                    fertig(e)
                else:
                    verworfen += 1
                    fertig(e, "inzwischen woanders geändert" if not k.geloescht else "Zeile gelöscht")
                continue
            except Exception as ausnahme:       # noqa: BLE001 - eine fehlerhafte Eingabe hält die übrigen nicht auf
                from . import protokoll
                protokoll.warnung(f"Eingabe nicht nachgetragen: {e['text']}: {ausnahme}")
                verworfen += 1
                fertig(e, f"Fehler: {ausnahme}")
                continue
            gespeichert += 1
            fertig(e)
    finally:
        if geaendert:
            _datei_schreiben(db)
    return gespeichert, verworfen, len(liste)


def zustand_text(db):
    """Kurzer Text: verbunden seit, Abbrüche, neu verbunden, ausstehende Eingaben."""
    v = _v(db)
    z = getattr(v, "zustand", None)
    if not z:
        return "Verbindung: Datei (SQLite)"
    seit = time.strftime("%H:%M", time.localtime(z["seit"])) if z.get("seit") else "–"
    t = (f"Verbindung: {'verbunden' if z['verbunden'] else 'UNTERBROCHEN'} (seit {seit}), Abbrüche "
         f"{z['abbrueche']}, neu verbunden {z['neu_verbunden']}")
    n = len(ausstehend(db))
    return t + (f", {n} Eingaben warten auf das Speichern" if n else "")


class Waechter:
    """Im Hauptfenster: alle PRUEF_MS prüfen, Statuszeile bei Abbruch und Wiederkehr, Eingaben nachtragen."""
    weg_seit = None
    angeboten = False

    def __init__(self, fenster):
        from PySide6.QtCore import QTimer
        self.f = fenster
        self.weg = False
        self.weg_seit = None            # monotonic: seit wann der Server nicht antwortet
        self.angeboten = False          # Notbetrieb in diesem Ausfall schon angeboten
        if fenster.db is not None and not db_verbindung.ist_sqlite(fenster.db.con):
            _wer(fenster.db)            # Kürzel für gemerkte Vorgänge jetzt lesen (später ist der Server vielleicht weg)
            ausstehend(fenster.db)      # Vorgänge aus der Datei (Absturz, Beenden ohne Server) laden
        self.uhr = QTimer(fenster)
        self.uhr.timeout.connect(self.pruefen)
        self.uhr.start(PRUEF_MS)

    def pruefen(self):
        db = self.f.db
        if db is None or db_verbindung.ist_sqlite(db.con):
            return
        if getattr(db.con, "_zu", False) or getattr(_v(db), "_zu", False):     # schon geschlossen (Beenden, Update): nichts mehr prüfen
            self.uhr.stop()
            return
        try:
            da = erreichbar(db)
        except db_verbindung.Bedienfehler:      # zwischen Prüfung und Abfrage geschlossen (29.11.2026, fehler.log)
            self.uhr.stop()
            return
        if not da:
            if not self.weg:
                self.weg = True
                self.weg_seit = time.monotonic()
                self.f.meldung("Datenbank nicht erreichbar – das Programm verbindet von selbst neu. Eingaben werden "
                               "gemerkt und danach gespeichert.", fehler=True)
                self._ampel(None)
            self.notbetrieb_anbieten()
            return
        if self.weg_seit is not None:
            self._ampel(True)
        self.weg_seit = None
        self.angeboten = False
        if self.weg or ausstehend(db):
            from . import konflikt_dialog
            g, v, offen = nachtragen(db, konflikt=lambda k: konflikt_dialog.fragen(k) == konflikt_dialog.MEINE)
            self.weg = bool(offen)
            if not offen:
                zusatz = f" {g} gemerkte Eingaben gespeichert." if g else ""
                zusatz += f" {v} verworfen (inzwischen woanders geändert)." if v else ""
                self.f.meldung("Datenbank wieder verbunden." + zusatz)

    def _ampel(self, da):
        """S5: Server-Ampel im Serverbetrieb auf rot (weg) bzw. zurück auf den zuletzt gelesenen Stand."""
        if getattr(self.f.db, "server", None) is None or not hasattr(self.f, "server_ampel_verbindung"):
            return
        self.f.server_ampel_verbindung(bool(da))     # über das Fenster: dieses Modul importiert keine Oberfläche

    def notbetrieb_anbieten(self, jetzt=None):
        """E4: Im Serverbetrieb nach NOTBETRIEB_NACH_S ohne Server einmal je Ausfall den Wechsel in den Notbetrieb
        anbieten (Knopf in der Meldung; gewechselt wird nur auf Klick). Ergebnis: True, wenn angeboten."""
        db = self.f.db
        if self.angeboten or self.weg_seit is None or getattr(db, "server", None) is None:
            return False
        if (time.monotonic() if jetzt is None else jetzt) - self.weg_seit < NOTBETRIEB_NACH_S:
            return False
        from . import notbetrieb
        daten = Path(db.pfad).parent
        if not notbetrieb.moeglich(daten):
            return False
        self.angeboten = True
        n = len(ausstehend(db))
        self.f.meldung(f"Der Server antwortet seit über {NOTBETRIEB_NACH_S // 60} Minuten nicht."
                       + (f" {n} Eingaben sind gemerkt (auch als Datei) und werden nachgetragen." if n else "")
                       + " Sie können im Notbetrieb mit dem Spiegel dieses PCs weiterarbeiten, ohne das Programm "
                       "neu zu starten.", fehler=True,
                       aktion=("Im Notbetrieb weiterarbeiten …", self.f.notbetrieb_wechseln))
        return True
