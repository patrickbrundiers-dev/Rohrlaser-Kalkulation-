"""Zentrale Datenbank-Verbindungsschicht für SQLite und PostgreSQL (Plan Datenbank-Modernisierung, Patrick 12.11.2026
„Alle Empfehlungen“, Phase 3a).

Bisher sprechen datenbank.py und rund 37 weitere Module direkt mit sqlite3 (db.con). Diese Schicht ist der eine Ort,
an dem künftig eine Verbindung entsteht und SQL ausgeführt wird. Sie bedient SQLite (heute, Migration, Archiv,
Rückfall) und PostgreSQL (Einzelplatz eingebettet und Datenbank-PC im Netzwerk) mit denselben Aufrufen:

- execute / executemany / einfuegen (liefert die neue ID, SQLite über lastrowid, PostgreSQL über RETURNING id)
- transaktion(): alles oder nichts; verschachtelt über SAVEPOINT. Außerhalb einer Transaktion gilt jede Anweisung
  sofort (autocommit), damit nie eine Lese-Transaktion offen bleibt und andere Arbeitsplätze aufhält.
- spalten(), tabellen(), schema_version(): ersetzen PRAGMA table_info / sqlite_master / user_version
- nur_lesen(): Lesemodus der Lizenz, von der Datenbank selbst durchgesetzt (SQLite query_only, PostgreSQL
  default_transaction_read_only)
- einheitliche Fehler: Doppelt, Konflikt, VerbindungWeg, KeineBerechtigung, NurLesen, NichtUebersetzbar

SQL wird im SQLite-Dialekt geschrieben, wie im ganzen Programm; nach_postgres() übersetzt die wenigen Unterschiede
zentral (Platzhalter ?, INSERT OR IGNORE, IS ? / IS NOT ?). Was sich nicht sicher übersetzen lässt (PRAGMA,
INSERT OR REPLACE ohne Konfliktspalten), löst NichtUebersetzbar aus, statt still etwas anderes zu tun.

Zugangsdaten stehen nie im Code: Adresse, Port, Datenbank und Benutzer kommen aus den Einstellungen, das Passwort
über eine Funktion (später Windows-Anmeldeinformationsverwaltung, beim eingebetteten Server aus pg_lokal).
"""
import collections
import contextlib
import functools
import os
import queue
import re
import sqlite3
import threading
import time
from pathlib import Path

ANWENDUNG = "Rohrlaser-Kalkulation"
ABFRAGE_ZEITLIMIT_MS = 30_000      # PostgreSQL statement_timeout: keine Abfrage hält den Arbeitsplatz länger fest
# Plan B Server-/Netzausfall (Patrick 02.12.2026, Befund D4): statement_timeout wirkt nur am Server. Reißt das Netz
# mitten in einer Abfrage, erfährt der Server nichts und der Arbeitsplatz wartet auf das Betriebssystem (Windows:
# Minuten). TCP-Keepalives und tcp_user_timeout lassen libpq eine tote Verbindung nach rund 30 s selbst erkennen;
# danach greift der gewohnte Weg (VerbindungWeg, neu verbinden, gemerkte Eingaben).
NETZ_ZEITLIMITS = dict(keepalives=1, keepalives_idle=10, keepalives_interval=5, keepalives_count=3,
                       tcp_user_timeout=30_000)
zaehler = None      # Funktion(Dauer s) je Anweisung (Diagnose, datenbank setzt diagnose.db_zugriff), None = aus
SQLITE_WARTEN_S = 30               # SQLite busy_timeout: so lange auf eine Schreibsperre warten


# ------------------------------------------------------------------------------------------------ Fehler
LANGSAM_S = 1.0             # Abfragen ab so vielen Sekunden merkt die Statusanzeige (Schritt 5)
LANGSAM_MERKEN = 20


class DbFehler(sqlite3.DatabaseError):
    """Oberklasse aller Datenbankfehler dieser Schicht; Text ist für den Benutzer gedacht. Erbt für den Übergang von den
    sqlite3-Fehlern, damit bestehendes except sqlite3.… weiter greift, auch wenn später PostgreSQL dahinter steht."""


class Doppelt(DbFehler, sqlite3.IntegrityError):
    """Eindeutiger Schlüssel verletzt (z. B. Angebotsnummer gibt es schon)."""


class Integritaet(DbFehler, sqlite3.IntegrityError):
    """Andere Regel der Datenbank verletzt (Fremdschlüssel, NOT NULL, CHECK)."""


class Konflikt(DbFehler):
    """Die Zeile wurde inzwischen von jemand anderem geändert oder gelöscht (Spalte version passt nicht)."""


class VerbindungWeg(DbFehler, sqlite3.OperationalError):
    """Keine Verbindung zur Datenbank (Datenbank-PC aus, Netzwerk weg, Datei gesperrt)."""


class KeineBerechtigung(DbFehler):
    """Die Rolle des Benutzers erlaubt diese Änderung nicht."""


class NurLesen(DbFehler, sqlite3.OperationalError):
    """Lesemodus: Ändern ist gesperrt."""


class Betriebsfehler(DbFehler, sqlite3.OperationalError):
    """Fehler beim Ausführen (z. B. Tabelle oder Spalte fehlt, SQL fehlerhaft)."""


class Bedienfehler(DbFehler, sqlite3.ProgrammingError):
    """Falsche Benutzung, z. B. Verbindung schon geschlossen."""


class NichtUebersetzbar(DbFehler):
    """SQL lässt sich nicht sicher nach PostgreSQL übersetzen; die Stelle muss die Schicht anders nutzen."""


# ------------------------------------------------------------------------------------------------ Zeilen
class Zeile(tuple):
    """Ergebniszeile wie sqlite3.Row: Zugriff über Index und Spaltenname, dict(zeile) liefert alle Spalten."""
    __slots__ = ()
    _index = {}

    def __getitem__(self, schluessel):
        if isinstance(schluessel, str):
            try:
                return tuple.__getitem__(self, self._index[schluessel])
            except KeyError:
                raise IndexError(f"Spalte {schluessel!r} gibt es nicht") from None
        return tuple.__getitem__(self, schluessel)

    def keys(self):
        return list(self._index)


def _zeilen_klasse(namen):
    """Eigene Zeilenklasse je Spaltenliste (einmal je Abfrage, nicht je Zeile)."""
    return type("Zeile", (Zeile,), {"__slots__": (), "_index": {n: i for i, n in enumerate(namen)}})


# ------------------------------------------------------------------------------------------------ Übersetzung
_TEIL = re.compile(r"""('(?:[^']|'')*')|("(?:[^"]|"")*")|(--[^\n]*)|(\?)|(%)|([^'"?%-]+|-)""", re.S)
_OR_IGNORE = re.compile(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\b", re.I)
_OR_REPLACE = re.compile(r"^\s*(INSERT\s+OR\s+REPLACE|REPLACE)\s+INTO\b", re.I)
_RETURNING = re.compile(r"\bRETURNING\b", re.I)
_IS_NOT_PARAM = re.compile(r"\bIS\s+NOT\s+%s", re.I)
_IS_PARAM = re.compile(r"\bIS\s+%s", re.I)
_PRAGMA = re.compile(r"^\s*PRAGMA\b", re.I)
_SQLITE_MASTER = re.compile(r"\bsqlite_(master|schema|sequence)\b", re.I)

# Suche ohne Groß-/Kleinschreibung (Patrick 20.11.2026): Suchen schreiben „suchtext(spalte) LIKE suchtext(?)“.
# SQLite bekommt dafür eine Python-Funktion, PostgreSQL translate(lower(…)). lower() faltet in der Datenbank mit
# --locale=C (pg_lokal) nur A–Z; die Umlaute und übrigen Großbuchstaben unten ordnet translate() zu.
SUCH_GROSS = "ÄÖÜẞÀÁÂÃÅÆÇÈÉÊËÌÍÎÏÑÒÓÔÕØŒÙÚÛÝŸŠŽČŘĆŁŃŚŹŻĘĄĚŮŇŤĎ"
SUCH_KLEIN = "".join(c.lower() for c in SUCH_GROSS)
_SUCHTEXT = re.compile(r"\bsuchtext\(([^()]*)\)", re.I)
_SUCH_TABELLE = str.maketrans(SUCH_GROSS, SUCH_KLEIN)


def suchtext(wert):
    """Text für den Vergleich ohne Groß-/Kleinschreibung (SQLite-Funktion suchtext; gleiche Regel wie in
    PostgreSQL: A–Z klein, dazu die Zeichen aus SUCH_GROSS)."""
    if wert is None:
        return None
    t = str(wert)
    return "".join(c.lower() if "A" <= c <= "Z" else c for c in t).translate(_SUCH_TABELLE)


def suchtext_anmelden(con):
    """SQLite-Verbindung (sqlite3.Connection): Funktion suchtext() bereitstellen."""
    con.create_function("suchtext", 1, suchtext, deterministic=True)


@functools.lru_cache(maxsize=4096)
def nach_postgres(sql):
    """SQL im SQLite-Dialekt des Programms nach PostgreSQL. Texte in Anführungszeichen und Kommentare bleiben
    unverändert; ? wird %s, ein wörtliches % wird %%. Ergebnis wird je SQL-Text gemerkt."""
    if _PRAGMA.match(sql):
        raise NichtUebersetzbar(f"PRAGMA gibt es nur in SQLite – bitte spalten()/schema_version()/nur_lesen() nutzen: "
                                f"{sql.strip()[:80]}")
    if _OR_REPLACE.match(sql):
        raise NichtUebersetzbar("INSERT OR REPLACE braucht in PostgreSQL die Konfliktspalten – bitte "
                                f"ersetzen(tabelle, werte, schluessel) nutzen: {sql.strip()[:80]}")
    teile = []
    for text, name, kommentar, frage, prozent, rest in _TEIL.findall(sql):
        if frage:
            teile.append("%s")
        elif prozent:
            teile.append("%%")
        elif text:
            teile.append(text.replace("%", "%%"))      # auch in Texten: psycopg liest % als Platzhalter
        else:
            teile.append(name or kommentar or rest)
    neu = "".join(teile)
    if _SQLITE_MASTER.search(_ohne_texte(neu)):
        raise NichtUebersetzbar(f"sqlite_master gibt es nur in SQLite – bitte tabellen() nutzen: {sql.strip()[:80]}")
    if _DDL.match(neu):
        neu = _ddl_nach_postgres(neu)
    neu = _SUCHTEXT.sub(lambda m: f"translate(lower({m.group(1)}), '{SUCH_GROSS}', '{SUCH_KLEIN}')", neu)
    neu = _IS_NOT_PARAM.sub("IS DISTINCT FROM %s", neu)
    neu = _IS_PARAM.sub("IS NOT DISTINCT FROM %s", neu)
    if _OR_IGNORE.match(neu):
        neu = _OR_IGNORE.sub("INSERT INTO", neu, count=1)
        m = _RETURNING.search(_ohne_texte(neu))
        if m:
            neu = neu[:m.start()].rstrip() + " ON CONFLICT DO NOTHING " + neu[m.start():]
        else:
            neu = neu.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    return neu


_DDL_TABELLE = re.compile(r"^\s*(CREATE|ALTER|DROP)\s+(TEMP\s+|TEMPORARY\s+)?(TABLE|SCHEMA|VIEW)\b", re.I)
_DDL_WEG = re.compile(r"^\s*(DROP\s+(TABLE|SCHEMA)\b|ALTER\s+TABLE\b.*\bRENAME\b)", re.I | re.S)
_INSERT_IN = re.compile(r'^\s*INSERT\s+(?:OR\s+IGNORE\s+)?INTO\s+("[^"]+"|\w+)', re.I)
_DDL = re.compile(r"^\s*(CREATE\s+(TEMP\s+|TEMPORARY\s+)?TABLE|ALTER\s+TABLE)\b", re.I)
_NAME = r'(?:"[^"]+"|\w+)'
_ID_SPALTE = re.compile(rf"({_NAME})\s+INTEGER\s+PRIMARY\s+KEY(?:\s+AUTOINCREMENT)?(?!\s+(?:REFERENCES|GENERATED))", re.I)
_OHNE_ART = re.compile(rf"(\bADD\s+COLUMN\s+{_NAME})\s*;?\s*$", re.I)


def _ddl_nach_postgres(sql):
    """Tabellen anlegen/erweitern: Datentypen von SQLite nach PostgreSQL (Ganzzahl 64 Bit, Kommazahl doppelt genau,
    BLOB = BYTEA), eine Kennung „INTEGER PRIMARY KEY“ zählt selbst hoch wie die rowid, Spalte ohne Art = TEXT."""
    sql = _ID_SPALTE.sub(r"\1 BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY", sql)
    sql = re.sub(r"\bAUTOINCREMENT\b", "", sql, flags=re.I)
    sql = re.sub(r"\bINTEGER\b", "BIGINT", sql, flags=re.I)
    sql = re.sub(r"\bREAL\b", "DOUBLE PRECISION", sql, flags=re.I)
    sql = re.sub(r"\bBLOB\b", "BYTEA", sql, flags=re.I)
    return _OHNE_ART.sub(r"\1 TEXT", sql)


def _ohne_texte(sql):
    """Gleich langer Text, in dem Inhalte von '…' und "…" durch Leerzeichen ersetzt sind (für Suchen im SQL)."""
    return re.sub(r"""'(?:[^']|'')*'|"(?:[^"]|"")*\"""", lambda m: " " * len(m.group(0)), sql)


def _name(text):
    """Tabellen- oder Spaltenname sicher in Anführungszeichen (nur Buchstaben, Ziffern, _)."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", text or ""):
        raise ValueError(f"Ungültiger Name: {text!r}")
    return f'"{text}"'


# ------------------------------------------------------------------------------------------------ Ergebnis
class Ergebnis:
    """Ergebnis einer Anweisung: fetchone/fetchall/Iteration, rowcount; Zeilen wie sqlite3.Row."""

    def __init__(self, zeilen, rowcount, lastrowid=None, description=None):
        self._zeilen = zeilen
        self.rowcount = rowcount
        self.lastrowid = lastrowid
        self.description = description

    def __iter__(self):
        return iter(self._zeilen)

    def fetchone(self):
        return self._zeilen[0] if self._zeilen else None

    def fetchall(self):
        return list(self._zeilen)


# ------------------------------------------------------------------------------------------------ Basis
class Verbindung:
    """Gemeinsame Oberfläche beider Datenbanken. Nicht zwischen Threads teilen: je Thread eine eigene Verbindung
    (VerbindungsPool)."""
    art = ""

    def __init__(self):
        self._tiefe = 0
        self._lesen = False

    # -------- Anweisungen
    def execute(self, sql, werte=()):
        raise NotImplementedError

    def executemany(self, sql, liste):
        raise NotImplementedError

    def einfuegen(self, sql, werte=()):
        """INSERT ausführen und die neue ID zurückgeben (Spalte id)."""
        raise NotImplementedError

    def ersetzen(self, tabelle, werte, schluessel):
        """Zeile einfügen oder bei gleichem Schlüssel überschreiben (Ersatz für INSERT OR REPLACE).
        werte: dict Spalte -> Wert; schluessel: Spalten des eindeutigen Schlüssels."""
        spalten = list(werte)
        if not spalten or not set(schluessel) <= set(spalten):
            raise ValueError("ersetzen: Schlüsselspalten müssen in den Werten stehen")
        rest = [s for s in spalten if s not in schluessel]
        aktion = ("DO UPDATE SET " + ", ".join(f"{_name(s)}=excluded.{_name(s)}" for s in rest)) if rest else "DO NOTHING"
        sql = (f"INSERT INTO {_name(tabelle)} ({', '.join(_name(s) for s in spalten)}) "
               f"VALUES ({', '.join('?' * len(spalten))}) ON CONFLICT ({', '.join(_name(s) for s in schluessel)}) {aktion}")
        return self.execute(sql, [werte[s] for s in spalten])

    def aendern_mit_version(self, tabelle, zeilen_id, werte, version):
        """Optimistische Sperre: Felder nur ändern, wenn die Zeile noch die gelesene version hat; version + 1.
        Passt sie nicht, hat jemand anders inzwischen geändert -> Konflikt. Gibt die neue version zurück."""
        if not werte:
            return version
        setze = ", ".join(f"{_name(s)}=?" for s in werte)
        e = self.execute(f"UPDATE {_name(tabelle)} SET {setze}, version=version+1 WHERE id=? AND version=?",
                         [*werte.values(), zeilen_id, version])
        if e.rowcount != 1:
            raise Konflikt(f"{tabelle} {zeilen_id}: inzwischen von einem anderen Arbeitsplatz geändert oder gelöscht.")
        return version + 1

    # -------- Transaktionen
    @contextlib.contextmanager
    def transaktion(self):
        """Alles oder nichts. Verschachtelt: innere Blöcke als SAVEPOINT (Fehler innen verwirft nur den inneren)."""
        if self._lesen:
            raise NurLesen("Lesemodus – Ändern ist gesperrt.")
        tiefe = self._tiefe
        self._beginnen(tiefe)
        self._tiefe += 1
        try:
            yield self
        except BaseException:
            self._tiefe -= 1
            self._zurueck(tiefe)
            raise
        else:
            self._tiefe -= 1
            self._bestaetigen(tiefe)

    @property
    def in_transaktion(self):
        return self._tiefe > 0

    def _beginnen(self, tiefe):
        self._roh(f"SAVEPOINT sp{tiefe}" if tiefe else self._BEGIN)

    def _bestaetigen(self, tiefe):
        self._roh(f"RELEASE SAVEPOINT sp{tiefe}" if tiefe else "COMMIT")

    def _zurueck(self, tiefe):
        try:
            if tiefe:
                self._roh(f"ROLLBACK TO SAVEPOINT sp{tiefe}")
                self._roh(f"RELEASE SAVEPOINT sp{tiefe}")
            else:
                self._roh("ROLLBACK")
        except DbFehler:
            pass          # Verbindung weg: der Server verwirft die offene Transaktion selbst

    _BEGIN = "BEGIN"

    def _roh(self, sql):
        raise NotImplementedError

    def _roh_folge(self, *anweisungen):
        """Mehrere Steueranweisungen ohne Werte nacheinander (PostgreSQL: in einem Weg zum Server)."""
        for sql in anweisungen:
            self._roh(sql)

    # -------- Aufbau der Datenbank
    def tabellen(self):
        raise NotImplementedError

    def spalten(self, tabelle):
        raise NotImplementedError

    def schema_version(self):
        raise NotImplementedError

    def schema_version_setzen(self, nummer):
        raise NotImplementedError

    def nur_lesen(self, an):
        raise NotImplementedError

    def aenderungsstand(self):
        """Wert, der sich ändert, sobald eine andere Verbindung in die Datenbank geschrieben hat (eigene Änderungen
        dürfen ihn auch ändern; Aufrufer verwerfen dann nur einmal zu viel einen Zwischenspeicher)."""
        raise NotImplementedError

    def schliessen(self):
        raise NotImplementedError


# ------------------------------------------------------------------------------------------------ SQLite
class SqliteVerbindung(Verbindung):
    art = "sqlite"
    _BEGIN = "BEGIN IMMEDIATE"      # Schreibsperre gleich am Anfang: kein Abbruch mitten in der Transaktion

    def __init__(self, pfad, nur_lesen=False, warten=SQLITE_WARTEN_S, fremdschluessel=True):
        super().__init__()
        self.pfad = Path(pfad)
        try:
            if nur_lesen:
                self.con = sqlite3.connect(f"{self.pfad.resolve().as_uri()}?mode=ro", uri=True, timeout=warten,
                                           isolation_level=None, check_same_thread=False)
            else:
                self.con = sqlite3.connect(self.pfad, timeout=warten, isolation_level=None, check_same_thread=False)
        except sqlite3.Error as e:
            raise VerbindungWeg(f"Datendatei {self.pfad} lässt sich nicht öffnen: {e}") from e
        self.con.row_factory = sqlite3.Row
        suchtext_anmelden(self.con)
        self._roh(f"PRAGMA busy_timeout={int(warten * 1000)}")
        if fremdschluessel:
            self._roh("PRAGMA foreign_keys=ON")
        if nur_lesen:
            self.nur_lesen(True)

    def _ausfuehren(self, art, sql, werte):
        try:
            cur = getattr(self.con, art)(sql, werte)
            zeilen = cur.fetchall() if cur.description else []
            return Ergebnis(zeilen, cur.rowcount, cur.lastrowid, cur.description)
        except sqlite3.IntegrityError as e:
            if "UNIQUE" in str(e) or "PRIMARY KEY" in str(e):
                raise Doppelt(str(e)) from e
            raise Integritaet(str(e)) from e
        except sqlite3.OperationalError as e:
            text = str(e)
            if "readonly" in text or "read-only" in text or "query_only" in text:
                raise NurLesen("Lesemodus – Ändern ist gesperrt.") from e
            if "locked" in text or "unable to open" in text or "disk I/O" in text:
                raise VerbindungWeg(text) from e
            raise Betriebsfehler(text) from e
        except sqlite3.ProgrammingError as e:
            raise Bedienfehler(str(e)) from e
        except sqlite3.Error as e:
            raise DbFehler(str(e)) from e

    def execute(self, sql, werte=()):
        return self._ausfuehren("execute", sql, werte)

    def executemany(self, sql, liste):
        return self._ausfuehren("executemany", sql, liste)

    def einfuegen(self, sql, werte=()):
        return self.execute(sql, werte).lastrowid

    def _roh(self, sql):
        self._ausfuehren("execute", sql, ())

    def tabellen(self):
        return [r[0] for r in self.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                           "AND name NOT LIKE 'sqlite_%' ORDER BY name")]

    def spalten(self, tabelle):
        return [r[1] for r in self.execute(f"PRAGMA table_info({_name(tabelle)})")]

    def schema_version(self):
        return self.execute("PRAGMA user_version").fetchone()[0]

    def schema_version_setzen(self, nummer):
        self._roh(f"PRAGMA user_version={int(nummer)}")

    def nur_lesen(self, an):
        self._lesen = bool(an)
        self._roh(f"PRAGMA query_only={'ON' if an else 'OFF'}")

    def aenderungsstand(self):
        return self.execute("PRAGMA data_version").fetchone()[0]

    def schliessen(self):
        self.con.close()


# ------------------------------------------------------------------------------------------------ PostgreSQL
class PostgresVerbindung(Verbindung):
    """Verbindung zu PostgreSQL (psycopg 3). zugang: dict mit host, port, datenbank, benutzer, sslmode (Vorgabe
    prefer; im Netzwerk require) und optional sslrootcert; passwort: Funktion ohne Argumente oder Text."""
    art = "postgres"

    def __init__(self, zugang, passwort=None, nur_lesen=False, zeitlimit_ms=ABFRAGE_ZEITLIMIT_MS):
        super().__init__()
        try:
            import psycopg
        except ImportError as e:      # pragma: no cover - im Paket immer dabei
            raise VerbindungWeg("PostgreSQL-Treiber (psycopg) fehlt in dieser Installation.") from e
        self._psycopg = psycopg
        self.zugang = dict(zugang)
        self._passwort = passwort
        self._zeitlimit_ms = int(zeitlimit_ms)
        self._mit_id = {}           # Tabelle -> hat Spalte id (für lastrowid)
        self._spalten = {}          # Tabelle -> Spalten (Phase 4 Tempo; nach DDL über diese Verbindung neu gelesen)
        self._trigger_bestand = None    # db_trigger: vorhandene Trigger (nach DDL an Tabellen neu gelesen)
        self._lesen_start = bool(nur_lesen)
        self.con = None
        self._zu = False            # schliessen() aufgerufen: nicht wieder verbinden (wie sqlite3 nach close)
        # Schritt 5 (Datenbank-Auftrag 19.11.2026): Server dieses PCs nach einem Ausfall neu starten (setzt
        # datenspeicher; gibt den aktuellen Zugang zurück), Zustand für die Statusanzeige, langsame Abfragen
        self.wiederbeleben = None
        self.zustand = dict(verbunden=False, seit=None, abbrueche=0, neu_verbunden=0, letzter_fehler="")
        self.langsam = collections.deque(maxlen=LANGSAM_MERKEN)
        self._verbinden()

    def _verbinden(self):
        try:
            self._verbinden_einmal()
        except VerbindungWeg as e:
            self.zustand.update(verbunden=False, letzter_fehler=str(e))
            if self.wiederbeleben is None:
                raise
            try:                        # Server dieses PCs läuft nicht mehr: neu starten, einmal neu versuchen
                neu = self.wiederbeleben()
            except Exception as w:      # noqa: BLE001 - Grund steht in der Meldung
                raise VerbindungWeg(f"{e} Neustart der Datenbank auf diesem PC misslungen: {_kurz(w)}") from w
            if isinstance(neu, dict):
                self.zugang.update(neu)
            self._verbinden_einmal()
        if self.zustand["seit"] is not None:
            self.zustand["neu_verbunden"] += 1
        self.zustand.update(verbunden=True, seit=time.time(), letzter_fehler="")

    def _verbinden_einmal(self):
        z = self.zugang
        pw = self._passwort() if callable(self._passwort) else self._passwort
        werte = dict(host=z.get("host", "127.0.0.1"), port=int(z.get("port", 5432)), dbname=z.get("datenbank", "rohrlaser"),
                     user=z.get("benutzer"), password=pw, sslmode=z.get("sslmode", "prefer"),
                     application_name=z.get("anwendung", ANWENDUNG), connect_timeout=int(z.get("verbinden_s", 5)),
                     options=f"-c statement_timeout={self._zeitlimit_ms}", **NETZ_ZEITLIMITS)
        if z.get("sslrootcert"):
            werte["sslrootcert"] = z["sslrootcert"]
        from . import netzschutz        # libpq läuft nicht über Python-Sockets: Ziel vorher prüfen (Audit 02.12.2026)
        try:     # geprüfte Adresse mitgeben: libpq löst den Namen nicht ein zweites Mal auf (Audit SYS-005)
            werte["hostaddr"] = netzschutz.ziel_pruefen(werte["host"], werte["port"])
        except (netzschutz.NachAussenGesperrt, netzschutz.ZielUnbekannt) as e:
            raise VerbindungWeg(f"Keine Verbindung zur Datenbank auf {werte['host']}:{werte['port']} – {e}") from e
        try:
            self.con = self._psycopg.connect(autocommit=True, **{k: v for k, v in werte.items() if v is not None})
        except self._psycopg.OperationalError as e:
            raise VerbindungWeg(f"Keine Verbindung zur Datenbank auf {werte['host']}:{werte['port']} – "
                                f"läuft der Datenbank-PC? ({_kurz(e)})") from e
        self._tiefe = 0
        if z.get("rolle"):      # Serverbetrieb (server_betrieb): eigener Login, gearbeitet wird als Programmrolle
            try:
                self.con.execute(f'SET ROLE "{z["rolle"]}"')
            except self._psycopg.Error as e:
                self.con.close()
                raise KeineBerechtigung(f"Keine Rechte am Server ({_kurz(e)}).") from e
        if self._lesen_start or self._lesen:
            self.nur_lesen(True)

    def _fehler(self, e):
        pg = self._psycopg
        code = getattr(getattr(e, "diag", None), "sqlstate", None) or ""
        if isinstance(e, pg.errors.UniqueViolation):
            return Doppelt(_kurz(e))
        if isinstance(e, pg.errors.ReadOnlySqlTransaction):
            return NurLesen("Lesemodus – Ändern ist gesperrt.")
        if isinstance(e, pg.errors.InsufficientPrivilege):
            return KeineBerechtigung(f"Keine Berechtigung für diese Änderung ({_kurz(e)}).")
        if isinstance(e, (pg.errors.SerializationFailure, pg.errors.DeadlockDetected)):
            return Konflikt(f"Gleichzeitige Änderung, bitte erneut versuchen ({_kurz(e)}).")
        if isinstance(e, pg.OperationalError) or code.startswith("08") or (self.con is not None and self.con.closed):
            return VerbindungWeg(f"Verbindung zur Datenbank unterbrochen ({_kurz(e)}).")
        if code.startswith("23"):                       # Fremdschlüssel, NOT NULL, CHECK
            return Integritaet(_kurz(e))
        if code.startswith("42") or code.startswith("22"):     # fehlende Tabelle/Spalte, Syntax, falscher Wert
            return Betriebsfehler(_kurz(e))
        return DbFehler(_kurz(e))

    def _ausfuehren(self, sql, werte, viele=False, lesen_wiederholen=True):
        if self.con is None or self.con.closed:
            if self._zu:
                raise Bedienfehler("Die Datenbankverbindung ist geschlossen.")
            if self._tiefe:
                raise VerbindungWeg("Verbindung während einer Änderung unterbrochen – nichts davon wurde gespeichert.")
            self._verbinden()
        pg_sql = nach_postgres(sql)
        if _DDL_TABELLE.match(sql):
            self._mit_id.clear()
            self._spalten.clear()
            if _DDL_WEG.match(sql):         # Tabelle weg oder umbenannt: ihre Trigger auch
                self._trigger_bestand = None
        start = time.perf_counter()
        try:
            with self.con.cursor() as cur:
                if viele:
                    cur.executemany(pg_sql, list(werte))
                    self._dauer(start, sql)
                    return Ergebnis([], cur.rowcount)
                cur.execute(pg_sql, tuple(werte) if werte is not None else None)
                zeilen, beschreibung = [], None
                if cur.description:
                    namen = [d.name for d in cur.description]
                    klasse = _zeilen_klasse(namen)
                    zeilen = [klasse(r) for r in cur.fetchall()]
                    beschreibung = tuple((n, None, None, None, None, None, None) for n in namen)
                self._dauer(start, sql)
                return Ergebnis(zeilen, cur.rowcount, description=beschreibung)
        except self._psycopg.Error as e:
            fehler = self._fehler(e)
            if isinstance(fehler, VerbindungWeg):
                self.zustand.update(verbunden=False, letzter_fehler=str(fehler))
                self.zustand["abbrueche"] += 1
            # Nur reines Lesen außerhalb einer Transaktion wird nach Neuaufbau einmal wiederholt: Schreiben könnte
            # schon angekommen sein (Antwort verloren), das darf nicht doppelt passieren.
            if (isinstance(fehler, VerbindungWeg) and lesen_wiederholen and not self._tiefe and not viele
                    and _nur_lesen_sql(sql)):
                try:
                    self._verbinden()
                except VerbindungWeg:
                    raise fehler from e
                return self._ausfuehren(sql, werte, viele, lesen_wiederholen=False)
            raise fehler from e

    def _dauer(self, start, sql):
        d = time.perf_counter() - start
        if d >= LANGSAM_S:
            self.langsam.append((time.time(), round(d, 2), " ".join(str(sql).split())[:200]))

    def neu_verbinden(self):
        """Nach einem Abbruch von Hand neu verbinden (Statusanzeige, Rückfrage beim Speichern). Offene Transaktion
        gibt es danach keine mehr (sie war mit der Verbindung verloren)."""
        if self._zu:
            raise Bedienfehler("Die Datenbankverbindung ist geschlossen.")
        with contextlib.suppress(Exception):
            if self.con is not None:
                self.con.close()
        self.con = None
        self._tiefe = 0
        self._verbinden()

    def execute(self, sql, werte=()):
        m = _INSERT_IN.match(sql)
        if m and not _RETURNING.search(_ohne_texte(sql)) and self._hat_id(m.group(1).strip('"')):
            # wie cursor.lastrowid bei SQLite: Kennung der eingefügten Zeile über RETURNING (lastval() wäre falsch,
            # wenn ein Trigger zugleich ins Protokoll schreibt)
            e = self._ausfuehren(sql.rstrip().rstrip(";") + " RETURNING id", werte)
            return Ergebnis([], e.rowcount, e._zeilen[-1][0] if e._zeilen else None, None)
        return self._ausfuehren(sql, werte)

    def _hat_id(self, tabelle):
        if tabelle not in self._mit_id:
            self._mit_id[tabelle] = self._ausfuehren(
                "SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = ? "
                "AND column_name = 'id'", (tabelle,)).fetchone() is not None
        return self._mit_id[tabelle]

    def executemany(self, sql, liste):
        return self._ausfuehren(sql, liste, viele=True)

    def einfuegen(self, sql, werte=()):
        if _RETURNING.search(_ohne_texte(sql)):
            raise ValueError("einfuegen: RETURNING setzt die Schicht selbst")
        z = self.execute(sql.rstrip().rstrip(";") + " RETURNING id", werte).fetchone()
        return z[0] if z else None

    def _roh(self, sql):
        self._ausfuehren(sql, ())

    def _roh_folge(self, *anweisungen):
        # ohne Werte (None) schickt psycopg die Anweisungen als eine einfache Abfrage: ein Weg statt mehrerer
        self._ausfuehren("; ".join(anweisungen), None)

    def tabellen(self):
        return [r[0] for r in self.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema() "
            "AND table_type = 'BASE TABLE' ORDER BY table_name")]

    def spalten(self, tabelle):
        if tabelle not in self._spalten:
            self._spalten[tabelle] = [r[0] for r in self.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = current_schema() "
                "AND table_name = ? ORDER BY ordinal_position", (tabelle,))]
        return list(self._spalten[tabelle])

    def schema_version(self):
        if self.execute("SELECT to_regclass('schema_stand')").fetchone()[0] is None:      # auch im Lesemodus
            return 0
        r = self.execute("SELECT version FROM schema_stand WHERE id = 1").fetchone()
        return r[0] if r else 0

    def schema_version_setzen(self, nummer):
        self._roh("CREATE TABLE IF NOT EXISTS schema_stand (id INTEGER PRIMARY KEY CHECK (id = 1), version INTEGER NOT NULL)")
        self.ersetzen("schema_stand", {"id": 1, "version": int(nummer)}, ["id"])

    def nur_lesen(self, an):
        self._lesen = bool(an)
        self._roh(f"SET default_transaction_read_only = {'on' if an else 'off'}")

    def aenderungsstand(self):
        # nächste zu vergebende Transaktionsnummer: wächst nur, wenn irgendwo eine schreibende Transaktion begann
        return int(self.execute("SELECT pg_snapshot_xmax(pg_current_snapshot())::text").fetchone()[0])

    def schliessen(self):
        self._zu = True
        if self.con is not None and not self.con.closed:
            self.con.close()


def _nur_lesen_sql(sql):
    return bool(re.match(r"^\s*(SELECT|WITH)\b", sql, re.I)) and not re.search(
        r"\b(INSERT|UPDATE|DELETE)\b", _ohne_texte(sql), re.I)


def _kurz(e):
    return str(e).strip().splitlines()[0][:300] if str(e).strip() else type(e).__name__


# ------------------------------------------------------------------------------------------------ Aufbau
def oeffnen(einstellung, passwort=None, nur_lesen=False):
    """Verbindung nach Einstellung: {"art": "sqlite", "pfad": …} oder {"art": "postgres", "host": …, "port": …,
    "datenbank": …, "benutzer": …, "sslmode": …}."""
    art = (einstellung or {}).get("art", "sqlite")
    if art == "sqlite":
        return SqliteVerbindung(einstellung["pfad"], nur_lesen=nur_lesen)
    if art == "postgres":
        return PostgresVerbindung(einstellung, passwort=passwort, nur_lesen=nur_lesen)
    raise ValueError(f"Unbekannte Datenbankart: {art!r}")


class VerbindungsPool:
    """Wenige offene Verbindungen für Hintergrundarbeiten (Sicherung, Prüfung, Suche), statt je Aufgabe neu zu
    verbinden. holen() gibt eine Verbindung für die Dauer des with-Blocks; kaputte Verbindungen werden ersetzt."""

    def __init__(self, fabrik, groesse=4, warten_s=30):
        self._fabrik = fabrik
        self._frei = queue.LifoQueue()
        self._anzahl = 0
        self._groesse = int(groesse)
        self._warten = warten_s
        self._sperre = threading.Lock()
        self._zu = False

    @contextlib.contextmanager
    def holen(self):
        if self._zu:
            raise VerbindungWeg("Datenbank wird gerade geschlossen.")
        v = self._nehmen()
        kaputt = False
        try:
            yield v
        except VerbindungWeg:
            kaputt = True
            raise
        finally:
            if v.in_transaktion:
                kaputt = True       # nicht abgeschlossene Transaktion: lieber neu verbinden
            if kaputt or self._zu:
                with contextlib.suppress(Exception):
                    v.schliessen()
                with self._sperre:
                    self._anzahl -= 1
            else:
                self._frei.put(v)

    def _nehmen(self):
        try:
            return self._frei.get_nowait()
        except queue.Empty:
            pass
        with self._sperre:
            neu = self._anzahl < self._groesse
            if neu:
                self._anzahl += 1
        if neu:
            try:
                return self._fabrik()
            except BaseException:
                with self._sperre:
                    self._anzahl -= 1
                raise
        try:
            return self._frei.get(timeout=self._warten)
        except queue.Empty:
            raise VerbindungWeg("Alle Datenbankverbindungen sind belegt.") from None

    @property
    def offen(self):
        return self._anzahl

    def schliessen(self):
        self._zu = True
        while True:
            try:
                v = self._frei.get_nowait()
            except queue.Empty:
                break
            with contextlib.suppress(Exception):
                v.schliessen()
            with self._sperre:
                self._anzahl -= 1


# ------------------------------------------------------------------------------------------------ Übergang
_AENDERT = re.compile(r"^\s*(INSERT|UPDATE|DELETE|REPLACE)\b", re.I)
# Zieltabelle einer Änderung (Zähler je Tabelle, aenderungen_in)
_ZIEL = re.compile(r'^\s*(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|REPLACE\s+INTO|UPDATE(?:\s+OR\s+\w+)?|DELETE\s+FROM)\s+'
                   r'"?(?:\w+\.)?"?(\w+)"?', re.I)
_SPERRT = re.compile(r"\bFOR\s+UPDATE\s*;?\s*$", re.I)      # SELECT … FOR UPDATE sperrt nur in einer Transaktion
_STEUERUNG = re.compile(r"^\s*(BEGIN|COMMIT|END|ROLLBACK)(?:\s+(?:IMMEDIATE|DEFERRED|EXCLUSIVE|TRANSACTION))?\s*;?\s*$", re.I)


# Bestandsaufnahme für PostgreSQL (Phase 3b): mit ROHRLASER_PG_PRUEFEN=<Datei> merkt sich jede SQLite-Hülle die
# Anweisungen, die nach_postgres() nicht übersetzen kann, und hängt sie beim Beenden als JSON-Zeilen an die Datei an.
_PG_PRUEFEN = os.environ.get("ROHRLASER_PG_PRUEFEN", "")
_PG_OFFEN = {}


def _pg_pruefen(sql):
    try:
        nach_postgres(sql)
    except NichtUebersetzbar as e:
        if sql not in _PG_OFFEN:
            import traceback
            stelle = next((f"{Path(f.filename).name}:{f.lineno}" for f in reversed(traceback.extract_stack()[:-3])
                           if Path(f.filename).name not in ("db_verbindung.py",)), "?")
            _PG_OFFEN[sql] = (stelle, str(e).split(":")[0])


def _pg_offen_schreiben():
    if _PG_OFFEN:
        import json
        with open(_PG_PRUEFEN, "a", encoding="utf-8") as f:
            for sql, (stelle, grund) in _PG_OFFEN.items():
                f.write(json.dumps({"stelle": stelle, "grund": grund, "sql": " ".join(sql.split())[:300]},
                                   ensure_ascii=False) + "\n")


if _PG_PRUEFEN:
    import atexit
    atexit.register(_pg_offen_schreiben)


class KompatVerbindung:
    """Hülle mit der Oberfläche von sqlite3.Connection über einer Verbindung dieser Schicht (Phase 3a Teil 2).

    Das Programm ruft an rund 450 Stellen db.con.execute(…), commit(), with db.con: … usw. auf. Diese Hülle lässt
    alle diese Aufrufe unverändert, führt sie aber über die Schicht aus: gleiche Fehler, später PostgreSQL. Verhalten
    wie das sqlite3-Modul (Python 3.12, isolation_level ""): vor INSERT/UPDATE/DELETE/REPLACE beginnt ohne offene
    Transaktion eine neue, commit()/rollback() beenden sie, with … bestätigt am Ende oder verwirft bei einem Fehler.
    SELECT, DDL und PRAGMA außerhalb einer Transaktion gelten sofort. Ergebnisse sind schon vollständig gelesen, ein
    weiterer Aufruf während einer Schleife über ein Ergebnis ist also unschädlich.

    Für Dinge, die es nur bei einer SQLite-Datei gibt (backup, Verbindung für ATTACH), steht roh bereit; das wird
    beim Wechsel auf PostgreSQL eigens ersetzt (Sicherung Phase 7)."""

    def __init__(self, verbindung, sofort=False):
        self.v = verbindung
        self._offen = False
        self._sicherungspunkt = False   # SAVEPOINT anweisung steht noch (siehe _sicher)
        self._aenderungen = 0
        self._je_tabelle = {}           # geänderte Zeilen je Tabelle über diese Verbindung (aenderungen_in)
        # sofort=True wie sqlite3 mit isolation_level=None (Rohrlaser Auslastung): eine Änderung außerhalb einer mit
        # beginnen() geöffneten Transaktion gilt sofort; beginnen() … with … bestätigt am Ende.
        self._sofort = bool(sofort)
        self._halten = 0                # zusammen(): innere with-Blöcke und commit() bestätigen nicht einzeln
        self._verworfen = False

    @contextlib.contextmanager
    def zusammen(self):
        """Mehrere Schritte, die je für sich mit `with con:` bzw. commit() arbeiten, als EINE Transaktion: alles oder
        nichts (C-2026-005 P6-B, Einzelangebot einer Stufe). Innerhalb bestätigen innere Blöcke nicht; ein Fehler
        verwirft am Ende alles. Wurde innen zurückgerollt (rollback), wird am Ende nichts bestätigt (Fehler).
        Reine Programmseite: Server, Dienst und Datenbankeinrichtung bleiben unverändert."""
        self.beginnen()
        if not self._halten:
            self._verworfen = False
        self._halten += 1
        try:
            yield self
        except BaseException:
            self._halten -= 1
            if not self._halten:
                self.rollback()
            raise
        self._halten -= 1
        if not self._halten:
            if self._verworfen:
                self.rollback()
                raise Konflikt("Transaktion wurde innen zurückgerollt – nichts gespeichert.")
            self.commit()

    @property
    def art(self):
        return self.v.art

    @property
    def roh(self):
        """Die sqlite3.Connection darunter (nur SQLite), sonst None."""
        return self.v.con if self.v.art == "sqlite" else None

    def _vorher(self, sql):
        if _PG_PRUEFEN and self.v.art == "sqlite":
            _pg_pruefen(sql)
        aendert = bool(_AENDERT.match(sql))
        if (aendert or _SPERRT.search(sql)) and not self.in_transaction:
            self.v._roh("BEGIN")
            self._offen = True
            self._sicherungspunkt = False
        return aendert

    def _sicher(self, tun):
        """PostgreSQL bricht nach einem Fehler die ganze Transaktion ab, SQLite nur die eine Anweisung. Wie bei
        SQLite: in einer offenen Transaktion läuft jede Anweisung hinter einem Sicherungspunkt.

        Tempo (Generalüberholung 24.11.2026): bisher drei Wege zum Server je Anweisung (SAVEPOINT, Anweisung,
        RELEASE); ein Angebot mit 50 Positionen kopieren brauchte 215 Anweisungen, 38 % der Zeit gingen auf die
        Sicherungspunkte. Jetzt bleibt der Sicherungspunkt nach einer erfolgreichen Anweisung stehen und wird erst
        vor der nächsten Anweisung zusammen mit dem neuen Sicherungspunkt in EINEM Weg freigegeben
        ("RELEASE …; SAVEPOINT …"); COMMIT/ROLLBACK räumen ihn mit ab. Wirkung genau wie vorher: jede Anweisung
        läuft direkt hinter ihrem eigenen Sicherungspunkt, ein Fehler verwirft nur diese eine Anweisung."""
        if self.v.art == "sqlite" or not self._offen:
            return tun()
        if self._sicherungspunkt:
            self.v._roh_folge("RELEASE SAVEPOINT anweisung", "SAVEPOINT anweisung")
        else:
            self.v._roh("SAVEPOINT anweisung")
            self._sicherungspunkt = True
        try:
            return tun()
        except DbFehler:
            self.v._roh("ROLLBACK TO SAVEPOINT anweisung")      # der Sicherungspunkt bleibt dabei bestehen
            raise

    def execute(self, sql, werte=()):
        return self._gezaehlt(sql, lambda: self.v.execute(sql, werte))

    def executemany(self, sql, liste):
        return self._gezaehlt(sql, lambda: self.v.executemany(sql, liste))

    def _gezaehlt(self, sql, tun):
        z = zaehler
        if z is None:
            return self._ausfuehren(sql, tun)
        t = time.perf_counter()
        try:
            return self._ausfuehren(sql, tun)
        finally:
            z(time.perf_counter() - t)

    def _ausfuehren(self, sql, tun):
        m = _STEUERUNG.match(sql)
        if m:                           # BEGIN/COMMIT/ROLLBACK als Text: wie beginnen()/commit()/rollback()
            {"BEGIN": self.beginnen, "COMMIT": self.commit, "END": self.commit,
             "ROLLBACK": self.rollback}[m.group(1).upper()]()
            return Ergebnis([], -1)
        if self._sofort and not self.in_transaction:
            if _PG_PRUEFEN and self.v.art == "sqlite":
                _pg_pruefen(sql)
            e = tun()                   # SQLite und PostgreSQL ohne offene Transaktion: gilt sofort
        else:
            aendert = self._vorher(sql)
            e = self._sicher(tun)
            if not aendert:
                return e
        if e.rowcount and e.rowcount > 0 and _AENDERT.match(sql):
            self._aenderungen += e.rowcount
            m = _ZIEL.match(sql)
            if m:
                t = m.group(1).lower()
                self._je_tabelle[t] = self._je_tabelle.get(t, 0) + e.rowcount
        return e

    def aenderungen_in(self, tabellen):
        """Summe der über diese Verbindung geänderten Zeilen in den Tabellen (direkte INSERT/UPDATE/DELETE, ohne
        Trigger). Für den Abgleich: ändert sich nicht durch Schreiben in Merker- oder Zwischenspeichertabellen."""
        return sum(self._je_tabelle.get(str(t).lower(), 0) for t in tabellen)

    def beginnen(self):
        """Transaktion ausdrücklich beginnen (statt execute("BEGIN")); SQLite mit Schreibsperre gleich am Anfang."""
        if not self.in_transaction:
            self.v._roh(getattr(self.v, "_BEGIN", "BEGIN"))
            self._offen = True
            self._sicherungspunkt = False

    @property
    def in_transaction(self):
        if self.v.art == "sqlite":
            return self.v.con.in_transaction
        return self._offen

    @property
    def total_changes(self):
        if self.v.art == "sqlite":
            return self.v.con.total_changes
        return self._aenderungen

    # COMMIT/ROLLBACK schließen die Transaktion der Hülle auch, wenn sie scheitern (Verbindung weg): die Transaktion
    # am Server ist dann ohnehin verloren. Blieb _offen stehen, lief jede weitere Anweisung über die neu aufgebaute
    # Verbindung als SAVEPOINT ohne Transaktion und scheiterte bis zum Neustart (A-2026-010, A9-14, Fehlerinjektion
    # Notbetrieb: Server fällt mitten im Schreiben aus und ist gleich wieder da).
    def commit(self):
        if self._halten:                # zusammen(): erst am Ende bestätigen
            return
        self._sicherungspunkt = False   # COMMIT gibt einen stehenden Sicherungspunkt mit frei
        try:
            if self.in_transaction:
                self.v._roh("COMMIT")
        finally:
            self._offen = False

    def rollback(self):
        if self._halten:
            self._verworfen = True
        self._sicherungspunkt = False
        try:
            if self.in_transaction:
                self.rueckgaengig += 1  # Merker der Datenbank (Einstellungen) gelten danach nicht mehr (19.11.2026)
                self.v._roh("ROLLBACK")
        finally:
            self._offen = False

    rueckgaengig = 0                    # Anzahl verworfener Transaktionen dieser Verbindung

    def __enter__(self):
        return self

    def __exit__(self, art, wert, spur):
        if self._halten:                # zusammen(): Ende und Fehler regelt der äußere Block
            return False
        if art is None:
            self.commit()
        else:
            self.rollback()
        return False

    def backup(self, ziel, **kw):
        """Ganze Datenbank in die sqlite3.Connection ziel (Sicherung, Export). PostgreSQL: Inhalt wird als
        SQLite-Datei geschrieben (db_kopie.pg_nach_sqlite), so bleibt jede Sicherung eine normale Datendatei."""
        if self.roh is None:
            from . import db_kopie
            if self.in_transaction:
                self.commit()
            return db_kopie.pg_nach_sqlite(self, ziel)
        return self.roh.backup(ziel, **kw)

    def zweite(self):
        """Weitere Verbindung zur selben Datenbank (Sicherung im Hintergrund)."""
        if self.v.art == "sqlite":
            return KompatVerbindung(SqliteVerbindung(self.v.pfad, fremdschluessel=False))
        return KompatVerbindung(PostgresVerbindung(self.v.zugang, self.v._passwort))

    def close(self):
        self.v.schliessen()

    @property
    def row_factory(self):
        return sqlite3.Row

    @row_factory.setter
    def row_factory(self, wert):
        if wert is not sqlite3.Row:
            raise ValueError("Die Verbindungsschicht liefert immer Zeilen wie sqlite3.Row.")


# ------------------------------------------------------------------------------------------------ neutrale Helfer
# Statt INSERT OR REPLACE (nur SQLite): Einfügen oder bei gleichem Schlüssel ändern, gilt in SQLite und PostgreSQL.
EINSTELLUNG_SETZEN = ("INSERT INTO einstellungen (name, wert) VALUES (?, ?) "
                      "ON CONFLICT (name) DO UPDATE SET wert=excluded.wert")
NETZ_SETZEN = ("INSERT INTO netze (position_id, daten) VALUES (?, ?) "
               "ON CONFLICT (position_id) DO UPDATE SET daten=excluded.daten")

# Phase 3b: Fragen nach dem Aufbau der Datenbank, die das Programm bisher mit PRAGMA oder sqlite_master stellte.
# Sie nehmen eine KompatVerbindung (Hauptdatenbank, SQLite oder PostgreSQL) oder eine einfache sqlite3.Connection
# (Austauschdateien im gemeinsamen Ordner, Archiv, Sicherungen: die bleiben SQLite-Dateien).
def _schicht(con):
    return con.v if isinstance(con, KompatVerbindung) else None


def spalten(con, tabelle):
    """Spaltennamen einer Tabelle in Reihenfolge ([] wenn es sie nicht gibt)."""
    v = _schicht(con)
    if v is not None:
        return v.spalten(tabelle)
    return [r[1] for r in con.execute(f"PRAGMA table_info({_name(tabelle)})")]


def tabellen(con):
    """Namen aller Tabellen (ohne interne)."""
    v = _schicht(con)
    if v is not None:
        return v.tabellen()
    return [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                      "AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def schema_version(con):
    v = _schicht(con)
    if v is not None:
        return v.schema_version()
    return con.execute("PRAGMA user_version").fetchone()[0]


def schema_version_setzen(con, nummer):
    v = _schicht(con)
    if v is not None:
        return v.schema_version_setzen(nummer)
    con.execute(f"PRAGMA user_version={int(nummer)}")


def nur_lesen(con, an):
    """Lesemodus ein/aus: die Datenbank selbst nimmt dann keine Änderung mehr an."""
    v = _schicht(con)
    if v is not None:
        return v.nur_lesen(an)
    con.execute(f"PRAGMA query_only={'ON' if an else 'OFF'}")


def aenderungsstand(con):
    """Ändert sich, sobald eine andere Verbindung geschrieben hat (SQLite: PRAGMA data_version)."""
    v = _schicht(con)
    if v is not None:
        return v.aenderungsstand()
    return con.execute("PRAGMA data_version").fetchone()[0]


def ist_sqlite(con):
    v = _schicht(con)
    return v is None or v.art == "sqlite"


# ------------------------------------------------------------------------------------------------ Prüflauf PostgreSQL
# Phase 3b Teil 2: Mit ROHRLASER_PG_TEST=<Datei mit Zugang als JSON> öffnet Datenbank(pfad) statt der SQLite-Datei eine
# PostgreSQL-Datenbank, je Pfad eine eigene (Name aus dem Pfad). Nur für den Testlauf gegen PostgreSQL
# (werkzeuge/pg_testlauf.py); im Programm ist das nicht eingeschaltet.
PG_TEST = "ROHRLASER_PG_TEST"


def pg_test_an():
    return bool(os.environ.get(PG_TEST))


def pg_test_name(pfad):
    """Name der PostgreSQL-Datenbank zu einem Pfad im Prüflauf."""
    import hashlib
    return "t_" + hashlib.sha1(str(Path(pfad).resolve()).encode("utf-8")).hexdigest()[:20]


def pg_test_zugang():
    """(Zugang ohne Passwort, Passwort) des Prüfservers."""
    import json
    z = json.loads(Path(os.environ[PG_TEST]).read_text(encoding="utf-8"))
    return z, z.pop("passwort", None)


def pg_test_oeffnen(pfad):
    """(PostgresVerbindung, neu) für den Pfad einer Datendatei im Prüflauf."""
    import json
    z = json.loads(Path(os.environ[PG_TEST]).read_text(encoding="utf-8"))
    passwort = z.pop("passwort", None)
    name = pg_test_name(pfad)
    pfad = Path(pfad)
    verwaltung = PostgresVerbindung(z, passwort)
    try:
        # wie eine Datei: gibt es den Pfad nicht (gelöscht, neuer Ordner), beginnt die Datenbank leer
        neu = not pfad.exists() or verwaltung.execute("SELECT 1 FROM pg_database WHERE datname = ?",
                                                      (name,)).fetchone() is None
        if neu:
            verwaltung._roh(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
            verwaltung._roh(f'CREATE DATABASE "{name}"')
            pfad.parent.mkdir(parents=True, exist_ok=True)
            pfad.write_bytes(b"")           # Platzhalter: Pfad existiert wie bei SQLite
    finally:
        verwaltung.schliessen()
    return PostgresVerbindung(dict(z, datenbank=name), passwort), neu
