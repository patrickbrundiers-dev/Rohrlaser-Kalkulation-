"""Anfrage-Akten in PostgreSQL im Serverbetrieb (Entwicklungsplan Anfrageverwaltung Next Level, P0; Patrick
02.12.2026: „Nur Serverbetrieb: PostgreSQL“). Ohne Qt.

Bisher liegt jede Akte als Ordner (anfragen_akten.OrdnerAblage): kopf.json, je Mitarbeiter eine Verlaufsdatei,
Sperrdateien. Das ist mehrplatzfest, aber im Serverbetrieb langsam: jeder Arbeitsplatz prüft alle 30 s jeden
Aktenordner über das Netz. Hier liegen Kopf, Verlauf, Doppel-Schlüssel und Übernahme-Sperren in der zentralen
Datenbank; die Dateien (Mails, STEP, PDF …) bleiben im Aktenordner in der Ablage am Server (keine großen Dateien als
Binärdaten in Tabellen). Die Akte (anfragen_akten.Akte) und alle Aktionen bleiben dieselben: DbAblage erbt von
OrdnerAblage und ersetzt nur Lesen, Anlegen, Verlauf und Übernehmen.

- Nur im Serverbetrieb mit eingetragener Ablage am Server (anfragen_akten.ablage). Die Betriebsart „PostgreSQL je PC
  + gemeinsamer Ordner“ bleibt bei den Ordnern: dort hat jeder PC eine eigene Datenbank.
- Tabellen: anfrage_akten (Kopf, Stand-Zähler, Status, Bearbeiter, Kunde, Eingang für Indizes), anfrage_ereignisse
  (nur INSERT, nie UPDATE/DELETE; Kennung = Prüfsumme des Ereignisses, so zählt dasselbe Ereignis nie doppelt),
  anfrage_schluessel (eine Mail bzw. Leitdatei = eine Akte), anfrage_sperren (Übernahme: genau einer gewinnt, per
  Primärschlüssel in derselben Transaktion wie das Ereignis; Nummern), anfrage_info (Stand der Übernahme).
- Liste: eine Abfrage (Nummer, Stand-Zähler) statt einem Netzzugriff je Akte; nur geänderte Akten werden gelesen.
- Übernahme aus den Ordnern (uebernehmen_aus_ordner): einmal, beim ersten Start eines Arbeitsplatzes mit dieser
  Version (Sperre in der Datenbank, nur ein Platz); wiederholbar ohne Doppel; prüft danach jede Akte (Stand aus der
  Datenbank = Stand aus den Dateien). Die Ordnerdaten bleiben unverändert liegen.
- Rückweg (zurueck_in_ordner): schreibt Kopf und alle Ereignisse aus der Datenbank in die Ordner zurück (nur
  fehlende), danach arbeiten alle wieder mit den Ordnern (anfrage_info ablage=ordner).
- Kein stiller Rückfall: Ist die Datenbank nicht erreichbar, meldet der Aufruf den Fehler, es wird nie heimlich in
  die Ordner geschrieben.
"""
import datetime
import hashlib
import json
import shutil
import threading
from pathlib import Path

from . import anfragen_akten as ak

AKTEN, EREIGNISSE, SCHLUESSEL, SPERREN, INFO = ("anfrage_akten", "anfrage_ereignisse", "anfrage_schluessel",
                                              "anfrage_sperren", "anfrage_info")
UEBERNAHME_SPERRE = 73103           # pg_advisory_lock: nur ein Platz übernimmt die Ordnerakten
DATENBANK, ORDNER = "datenbank", "ordner"       # anfrage_info 'ablage'
STUECK = 400                        # so viele Akten je Abfrage (IN-Liste)


def einrichten(con):
    """Tabellen und Indizes (wiederholbar)."""
    for sql in (
            f"CREATE TABLE IF NOT EXISTS {AKTEN} (nr TEXT PRIMARY KEY, jahr INTEGER, kopf TEXT NOT NULL, "
            "stand INTEGER NOT NULL DEFAULT 0, angelegt TEXT, status TEXT, bearbeiter TEXT, kunde TEXT, eingang TEXT)",
            f"CREATE TABLE IF NOT EXISTS {EREIGNISSE} (id INTEGER PRIMARY KEY, nr TEXT NOT NULL, kuerzel TEXT, "
            "lfd INTEGER, zeit TEXT, aktion TEXT, daten TEXT NOT NULL, kennung TEXT NOT NULL, UNIQUE (nr, kennung))",
            f"CREATE TABLE IF NOT EXISTS {SCHLUESSEL} (schluessel TEXT PRIMARY KEY, nr TEXT)",
            f"CREATE TABLE IF NOT EXISTS {SPERREN} (nr TEXT NOT NULL, name TEXT NOT NULL, inhalt TEXT, zeit TEXT, "
            "PRIMARY KEY (nr, name))",
            f"CREATE TABLE IF NOT EXISTS {INFO} (schluessel TEXT PRIMARY KEY, wert TEXT)",
            f"CREATE INDEX IF NOT EXISTS {EREIGNISSE}_nr ON {EREIGNISSE} (nr)",
            f"CREATE INDEX IF NOT EXISTS {AKTEN}_status ON {AKTEN} (status)",
            f"CREATE INDEX IF NOT EXISTS {AKTEN}_bearbeiter ON {AKTEN} (bearbeiter)",
            f"CREATE INDEX IF NOT EXISTS {AKTEN}_kunde ON {AKTEN} (kunde)",
            f"CREATE INDEX IF NOT EXISTS {AKTEN}_eingang ON {AKTEN} (eingang)"):
        con.execute(sql)
    if con.in_transaction:
        con.commit()


def server_einrichten(con):
    """Am Server nach der Datenpflege (als rohrlaser_app, aus server_betrieb.pflege_fertig): Tabellen anlegen und
    der Lese-Rolle das Lesen erlauben. Mitarbeiter dürfen die Struktur nicht ändern (DDL-Schutz), deshalb legt das
    Programm die Tabellen beim Arbeiten nie selbst an."""
    from . import server_betrieb as sb
    einrichten(con)
    for t in (AKTEN, EREIGNISSE, SCHLUESSEL, SPERREN, INFO):
        con.execute(f'GRANT SELECT ON {t} TO "{sb.ROLLE_LESEN}"')


def vorhanden(con):
    """Gibt es die Tabellen schon (Datenpflege gelaufen)?"""
    r = con.execute(f"SELECT to_regclass('{INFO}') IS NOT NULL AND to_regclass('{EREIGNISSE}') IS NOT NULL")
    r = r.fetchone()
    if con.in_transaction:
        con.commit()
    return bool(r and r[0])


def info(con, schluessel, vorgabe=""):
    r = con.execute(f"SELECT wert FROM {INFO} WHERE schluessel=?", (schluessel,)).fetchone()
    return r[0] if r and r[0] is not None else vorgabe


def info_setzen(con, schluessel, wert):
    with con:
        con.execute(f"DELETE FROM {INFO} WHERE schluessel=?", (schluessel,))
        con.execute(f"INSERT INTO {INFO} (schluessel, wert) VALUES (?, ?)", (schluessel, str(wert)))


def _rein(e):
    """Ereignis ohne die Merker, die stand_aus_verlauf beim Lesen setzt."""
    return {k: v for k, v in e.items() if k != "ungueltig"}


def kennung(e):
    """Kennung eines Ereignisses: Prüfsumme seines Inhalts (gleiches Ereignis = gleiche Kennung)."""
    return hashlib.sha256(json.dumps(_rein(e), ensure_ascii=False, sort_keys=True, default=str)
                          .encode("utf-8")).hexdigest()[:32]


def _jahr(nr):
    m = ak.NUMMER.match(str(nr or ""))
    return int(m.group(1)) if m else None


def _spalten(akte):
    """Werte der Index-Spalten aus dem Stand der Akte."""
    e = akte.eingang
    return (akte.status, akte.bearbeiter or "", akte.kunde or "", e.isoformat() if e else "")


class DbAblage(ak.OrdnerAblage):
    """Akten mit Kopf und Verlauf in der Datenbank, Dateien im Aktenordner unter wurzel. verbinden() liefert eine
    eigene Verbindung (db_verbindung.KompatVerbindung); die Ablage benutzt sie hinter einer Sperre, denn der Outlook-
    Abruf läuft in einem eigenen Faden."""

    art = DATENBANK

    def __init__(self, wurzel, kuerzel, platz="", verbinden=None, con=None):
        super().__init__(wurzel, kuerzel, platz=platz)
        self._verbinden = verbinden
        self._con = con
        self._sperre = threading.RLock()
        self._verwaist_seit = {}        # Schlüssel ohne Nummer (ältere Version) -> zuerst gesehen (Zeitstempel)

    # ---------------------------------------------- Verbindung
    def con(self):
        if self._con is None:
            self._con = self._verbinden()
        return self._con

    def ordner(self, nr):
        return self.wurzel / str(_jahr(nr)) / nr

    # ---------------------------------------------- lesen
    def _laden(self, nummern):
        """Kopf und Verlauf der Akten nummern aus der Datenbank: {nr: Akte}."""
        out = {}
        nummern = list(nummern)
        for i in range(0, len(nummern), STUECK):
            teil = nummern[i:i + STUECK]
            frage = ",".join("?" * len(teil))
            with self._sperre:
                koepfe = self.con().execute(f"SELECT nr, kopf, stand FROM {AKTEN} WHERE nr IN ({frage})",
                                            teil).fetchall()
                zeilen = self.con().execute(f"SELECT nr, daten FROM {EREIGNISSE} WHERE nr IN ({frage}) ORDER BY id",
                                            teil).fetchall()
            verlauf = {}
            for nr, daten in zeilen:
                try:
                    e = json.loads(daten)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("aktion"):
                    verlauf.setdefault(nr, []).append(e)
            for nr, kopf, stand in koepfe:
                try:
                    k = json.loads(kopf) if kopf else {}
                except ValueError:
                    k = {}
                a = ak.Akte(self.ordner(nr), k, verlauf.get(nr, []))
                self._cache[nr] = (stand, a)
                out[nr] = a
        return out

    def alle(self):
        """Alle Akten (älteste Nummer zuerst). Eine Abfrage für die Stand-Zähler, gelesen werden nur geänderte."""
        with self._sperre:
            staende = self.con().execute(f"SELECT nr, stand FROM {AKTEN} ORDER BY nr").fetchall()
        neu = [nr for nr, st in staende if (self._cache.get(nr) or (None,))[0] != st]
        if neu:
            self._laden(neu)
        return [self._cache[nr][1] for nr, _st in staende if nr in self._cache]

    def lesen(self, nr):
        if not ak.NUMMER.match(str(nr or "")):
            return None
        with self._sperre:
            r = self.con().execute(f"SELECT stand FROM {AKTEN} WHERE nr=?", (nr,)).fetchone()
        if r is None:
            return None
        alt = self._cache.get(nr)
        if alt and alt[0] == r[0]:
            return alt[1]
        return self._laden([nr]).get(nr)

    def neu_lesen(self, akte):
        self._cache.pop(akte.nr, None)
        return self.lesen(akte.nr) or akte

    # ---------------------------------------------- anlegen
    def schluessel_akte(self, schluessel):
        with self._sperre:
            r = self.con().execute(f"SELECT nr FROM {SCHLUESSEL} WHERE schluessel=?",
                                   (ak._sauber(schluessel)[:120],)).fetchone()
        return (r[0] or None) if r else None

    def schluessel_setzen(self, schluessel, nr):
        with self._sperre, self.con() as con:
            return con.execute(f"INSERT OR IGNORE INTO {SCHLUESSEL} (schluessel, nr) VALUES (?, ?)",
                               (ak._sauber(schluessel)[:120], nr)).rowcount == 1

    def _nummer_reservieren(self, con, jahr):
        """Nummer A-<jahr>-<n> in der offenen Transaktion reservieren (Primärschlüssel: genau ein Platz bekommt sie,
        ein gleichzeitiger zweiter wartet auf den ersten und nimmt die nächste). Nummern mit schon vorhandenem Ordner
        (z. B. aus der Zeit vor der Übernahme) werden übersprungen, nie mitbenutzt."""
        r = con.execute(f"SELECT MAX(nr) FROM {SPERREN} WHERE name='nummer' AND nr LIKE ?", (f"A-{jahr}-%",)).fetchone()
        m = ak.NUMMER.match(r[0] or "") if r else None
        hoch = int(m.group(2)) if m else 0
        for n in range(hoch + 1, hoch + 1000):
            nr = f"A-{jahr}-{n:05d}"
            if self.ordner(nr).exists():
                continue
            if con.execute(f"INSERT OR IGNORE INTO {SPERREN} (nr, name, inhalt, zeit) VALUES (?, 'nummer', ?, ?)",
                           (nr, f"{self.kuerzel}|{self.platz}", ak._jetzt())).rowcount == 1:
                return nr
        raise ak.AblageFehler("Keine freie Anfrage-Nummer gefunden.")

    def _ohne_kopf(self, nr):
        return False        # Akte gilt erst mit der bestätigten Zeile in anfrage_akten

    def _akte_zum_schluessel(self, schluessel):
        with self._sperre:
            zeilen = self.con().execute(f"SELECT nr, kopf FROM {AKTEN} WHERE kopf LIKE ?",
                                        (f"%{schluessel}%",)).fetchall()
        for nr, kopf in zeilen:
            try:
                if json.loads(kopf).get("schluessel") == schluessel:
                    return self.lesen(nr)
            except (ValueError, AttributeError):
                continue
        return None

    def _schluessel_nachtragen(self, akte):
        schl = akte.kopf.get("schluessel")
        if schl:
            with self._sperre, self.con() as con:
                if con.execute(f"UPDATE {SCHLUESSEL} SET nr=? WHERE schluessel=? AND nr=''",
                               (akte.nr, schl)).rowcount == 0:
                    con.execute(f"INSERT OR IGNORE INTO {SCHLUESSEL} (schluessel, nr) VALUES (?, ?)", (schl, akte.nr))

    def _belegt(self, schluessel, jetzt):
        """Schlüssel schon vergeben: vorhandene Akte; ein Eintrag ohne Nummer stammt aus einer älteren Version
        (die neue reserviert in derselben Transaktion wie die Akte): Akte über den Kopf heilen, sonst nach
        VERWAIST_MIN (ab dem ersten Sehen auf diesem Platz) löschen und neu anlegen."""
        nr = self.schluessel_akte(schluessel)
        if nr:
            a = self.lesen(nr)
            if a is not None:
                return a
        a = self._akte_zum_schluessel(schluessel)
        if a is not None:
            self._schluessel_nachtragen(a)
            return self._eingang_vermerken(a, jetzt=jetzt)
        jetzt_s = datetime.datetime.now().timestamp()
        erst = self._verwaist_seit.setdefault(schluessel, jetzt_s)
        if jetzt_s - erst < ak.VERWAIST_MIN * 60:
            raise ak.AblageFehler("Die Anfrage wird gerade angelegt (anderer Arbeitsplatz oder abgebrochener "
                                  "Versuch); nächster Versuch beim nächsten Abruf.")
        with self._sperre, self.con() as con:
            con.execute(f"DELETE FROM {SCHLUESSEL} WHERE schluessel=? AND nr=''", (schluessel,))
        self._verwaist_seit.pop(schluessel, None)
        return None

    def anlegen(self, kopf, dateien, schluessel, jetzt=None, _wieder=False):
        """Wie OrdnerAblage.anlegen, mit einem einzigen Bestätigungspunkt (Paket 1a C-2026-001, 03.12.2026): die
        Dateien liegen zuerst in _eingang/<Kennung>; dann reserviert EINE Transaktion Doppel-Schlüssel und Nummer,
        schreibt Kopf und „eingegangen“. Erst danach werden Kopf und Dateien in den Aktenordner umbenannt. Ein Abbruch
        vorher lässt nichts in der Datenbank zurück (der nächste Versuch legt neu an), ein Abbruch danach stellt
        eingang_aufraeumen fertig. Ergebnis: (Akte, neu angelegt?)."""
        jetzt = jetzt or datetime.datetime.now()
        schluessel = ak._sauber(schluessel)[:120]
        self.eingang_aufraeumen(jetzt=jetzt)
        nr = self.schluessel_akte(schluessel)
        if nr and self.lesen(nr) is not None:
            return self.lesen(nr), False
        st, k = self._vorbereiten(kopf, dateien, schluessel, jetzt)
        self._eingang_sperren(st)
        try:
            return self._anlegen_db(kopf, dateien, schluessel, jetzt, _wieder, st, k)
        finally:
            self._eingang_freigeben(st)

    def _anlegen_db(self, kopf, dateien, schluessel, jetzt, _wieder, st, k):
        im_block = True         # Fehler im Block: sicher zurückgerollt; beim Bestätigen selbst: offen, ob bestätigt
        try:
            with self._sperre, self.con() as con:
                gewonnen = con.execute(f"INSERT OR IGNORE INTO {SCHLUESSEL} (schluessel, nr) VALUES (?, '')",
                                       (schluessel,)).rowcount == 1
                if gewonnen:
                    nr = self._nummer_reservieren(con, jetzt.year)
                    k["nr"] = nr
                    # C-2026-003 F-1: Zuordnung vor dem Bestätigen in den Vorbereitungsordner
                    ak._json_schreiben(st / ak.ZIEL, dict(nr=nr, eingang_id=k["eingang_id"], schluessel=schluessel,
                                                          kuerzel=self.kuerzel, platz=self.platz, zeit=ak._jetzt()))
                    ak._json_schreiben(st / ak.KOPF, k)
                    a = ak.Akte(self.ordner(nr), k, [])
                    con.execute(f"INSERT INTO {AKTEN} (nr, jahr, kopf, stand, angelegt, status, bearbeiter, kunde, "
                                "eingang) VALUES (?, ?, ?, 0, ?, ?, ?, ?, ?)",
                                (nr, jetzt.year, json.dumps(k, ensure_ascii=False, default=str), k["angelegt"],
                                 *_spalten(a)))
                    con.execute(f"UPDATE {SCHLUESSEL} SET nr=? WHERE schluessel=?", (nr, schluessel))
                    self._einfuegen(con, a, self._ereignis_bauen(a, ak.EINGEGANGEN, None, k.get("quelle", ""), jetzt,
                                                                 {}))
                im_block = False
        except BaseException:
            self._cache.pop(k.get("nr"), None)
            if im_block:
                shutil.rmtree(st, ignore_errors=True)       # zurückgerollt: Kopie gehört zu keiner Akte
            # sonst: Abbruch beim Bestätigen, die Akte kann stehen; eingang_aufraeumen ordnet über ziel.json zu
            raise
        if not gewonnen:
            shutil.rmtree(st, ignore_errors=True)
            a = self._belegt(schluessel, jetzt)
            if a is not None:
                return a, False
            if _wieder:
                raise ak.AblageFehler("Anfrage konnte nicht angelegt werden (Reservierung belegt).")
            return self.anlegen(kopf, dateien, schluessel, jetzt=jetzt, _wieder=True)
        # OSError oder Prüfung fehlgeschlagen: Akte steht, Vorbereitung bleibt (Befund bzw. eingang_aufraeumen)
        self._fertigstellen(st, self.ordner(nr), k)
        return self.neu_lesen(a), True

    def _akte_zur_eingang_id(self, eid):
        with self._sperre:
            zeilen = self.con().execute(f"SELECT nr, kopf FROM {AKTEN} WHERE kopf LIKE ?", (f"%{eid}%",)).fetchall()
        for nr, kopf in zeilen:
            try:
                if json.loads(kopf).get("eingang_id") == eid:
                    return self.lesen(nr)
            except (ValueError, AttributeError):
                continue
        return None

    def _kopf_speichern(self, st, o, kopf):
        """Kopf nach dem Zusammenführen (freie Dateinamen) in der Datenbank und als Datei nachziehen."""
        with self._sperre, self.con() as con:
            con.execute(f"UPDATE {AKTEN} SET kopf=? WHERE nr=?",
                        (json.dumps(kopf, ensure_ascii=False, default=str), kopf.get("nr")))
        self._cache.pop(kopf.get("nr"), None)
        ak._json_schreiben(o / ak.KOPF if (o / ak.KOPF).exists() else st / ak.KOPF, kopf)

    # ---------------------------------------------- Verlauf
    def _ereignis_bauen(self, akte, aktion, alt, neu, jetzt, weitere):
        e = dict(zeit=ak._jetzt(jetzt), kuerzel=self.kuerzel, platz=self.platz, aktion=aktion, nr=0)
        if alt is not None:
            e["alt"] = alt
        if neu is not None:
            e["neu"] = neu
        e.update(weitere)
        return e

    def _einfuegen(self, con, akte, e):
        """Ereignis in der offenen Transaktion anhängen (laufende Nummer je Kürzel aus der Datenbank), Stand-Zähler
        und Index-Spalten nachziehen."""
        r = con.execute(f"SELECT COUNT(*) FROM {EREIGNISSE} WHERE nr=? AND kuerzel=?", (akte.nr, self.kuerzel)).fetchone()
        e["nr"] = int(r[0] or 0) + 1
        con.execute(f"INSERT OR IGNORE INTO {EREIGNISSE} (nr, kuerzel, lfd, zeit, aktion, daten, kennung) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (akte.nr, self.kuerzel, e["nr"], e["zeit"], e["aktion"],
                     json.dumps(e, ensure_ascii=False, default=str), kennung(e)))
        akte.verlauf.append(e)
        akte.stand = ak.stand_aus_verlauf(akte.verlauf)
        con.execute(f"UPDATE {AKTEN} SET stand=stand+1, status=?, bearbeiter=?, kunde=?, eingang=? WHERE nr=?",
                    (*_spalten(akte), akte.nr))
        self._cache.pop(akte.nr, None)

    def ereignis(self, akte, aktion, alt=None, neu=None, jetzt=None, **weitere):
        """Ein Ereignis an den Verlauf der Akte anhängen (nur INSERT). Ergebnis: das Ereignis."""
        e = self._ereignis_bauen(akte, aktion, alt, neu, jetzt, weitere)
        with self._sperre, self.con() as con:
            self._einfuegen(con, akte, e)
        return e

    # ---------------------------------------------- Übergabe Anfrage → Angebot (Paket 2a C-2026-001)
    # Reservierung als Zeile (nr, 'uebergabe') in anfrage_sperren: Anlegen und Vergleichen-und-Setzen sind je eine
    # eigene, sofort bestätigte Transaktion (kein „pending“ in der Transaktion des Angebots)
    def _uebergabe_lesen(self, akte):
        with self._sperre:
            r = self.con().execute(f"SELECT inhalt FROM {SPERREN} WHERE nr=? AND name=?",
                                   (akte.nr, ak.UEBERGABE)).fetchone()
        return None if r is None else (r[0] or "")

    def _uebergabe_anlegen(self, akte, inhalt):
        with self._sperre, self.con() as con:
            return con.execute(f"INSERT OR IGNORE INTO {SPERREN} (nr, name, inhalt, zeit) VALUES (?, ?, ?, ?)",
                               (akte.nr, ak.UEBERGABE, inhalt, ak._jetzt())).rowcount == 1

    def _uebergabe_tauschen(self, akte, alt, neu):
        with self._sperre, self.con() as con:
            return con.execute(f"UPDATE {SPERREN} SET inhalt=?, zeit=? WHERE nr=? AND name=? AND inhalt=?",
                               (neu, ak._jetzt(), akte.nr, ak.UEBERGABE, alt or "")).rowcount == 1

    # ---------------------------------------------- Aktionen
    def uebernehmen(self, akte, bearbeiter=None, jetzt=None):
        """Anfrage übernehmen: genau einer gewinnt. Sperre (Primärschlüssel je Akte und Generation) und Ereignis in
        EINER Transaktion; der Verlierer bekommt SchonUebernommen mit dem Gewinner."""
        akte = self.neu_lesen(akte)
        if akte.status != ak.NEU:
            raise ak.SchonUebernommen(akte.bearbeiter, akte.stand["uebernommen_am"])
        bearbeiter = (bearbeiter or self.kuerzel).strip()
        name = f"uebernahme_{akte.stand['generation']}"
        zeit = ak._jetzt(jetzt)
        e = self._ereignis_bauen(akte, ak.UEBERNOMMEN, None, bearbeiter, jetzt,
                                 dict(generation=akte.stand["generation"]))
        with self._sperre, self.con() as con:
            gewonnen = con.execute(f"INSERT OR IGNORE INTO {SPERREN} (nr, name, inhalt, zeit) VALUES (?, ?, ?, ?)",
                                   (akte.nr, name, f"{bearbeiter}|{self.kuerzel}|{zeit}", zeit)).rowcount == 1
            if gewonnen:
                self._einfuegen(con, akte, e)
        if not gewonnen:
            with self._sperre:
                r = self.con().execute(f"SELECT inhalt FROM {SPERREN} WHERE nr=? AND name=?",
                                       (akte.nr, name)).fetchone()
            k, _, z = ((r[0] if r else "") or "").partition("|")
            raise ak.SchonUebernommen(k, z.partition("|")[2])
        return self.neu_lesen(akte)


# ------------------------------------------------------------------ Übernahme aus den Ordnern
def uebernehmen_aus_ordner(con, wurzel, kuerzel="", fortschritt=None):
    """Alle Ordnerakten unter wurzel in die Datenbank übernehmen: Kopf, jedes Ereignis (Kennung = Prüfsumme, nie
    doppelt), Doppel-Schlüssel, Übernahme-Sperren, Nummern. Die Ordner bleiben unverändert. Danach Prüfung: der Stand
    aus der Datenbank muss dem Stand aus den Dateien gleichen. Wiederholbar (nach einem Abbruch einfach neu starten).
    Ergebnis: dict(akten, ereignisse, schluessel, fehler=[Text], abweichend=[Nummer])."""
    if not vorhanden(con):
        einrichten(con)
    quelle = ak.OrdnerAblage(wurzel, kuerzel or "UEBERNAHME")
    ordner = quelle._akten_ordner()
    bericht = dict(akten=0, ereignisse=0, schluessel=0, fehler=[], abweichend=[])
    for i, o in enumerate(ordner):
        if fortschritt:
            fortschritt(i, len(ordner))
        a = quelle._akte_lesen(o)
        if a is None:
            try:
                leer = not any(o.iterdir())
            except OSError:
                leer = False
            if leer:        # leerer Ordner (abgebrochene Nummernvergabe): keine Akte, nichts zu übernehmen
                bericht["fehler"].append(f"{o.name}: leerer Ordner ohne kopf.json (übersprungen)")
            else:           # Akte mit Dateien, aber kopf.json fehlt/unlesbar (z. B. kurz gesperrt): nicht umschalten
                bericht["fehler"].append(f"{o.name}: kopf.json fehlt oder ist nicht lesbar")
                bericht["abweichend"].append(o.name)
            continue
        with con:
            con.execute(f"INSERT OR IGNORE INTO {AKTEN} (nr, jahr, kopf, stand, angelegt, status, bearbeiter, kunde, "
                        "eingang) VALUES (?, ?, ?, 0, ?, ?, ?, ?, ?)",
                        (a.nr, _jahr(a.nr), json.dumps(a.kopf, ensure_ascii=False, default=str),
                         str(a.kopf.get("angelegt") or ""), *_spalten(a)))
            for e in a.verlauf:
                e = _rein(e)
                bericht["ereignisse"] += con.execute(
                    f"INSERT OR IGNORE INTO {EREIGNISSE} (nr, kuerzel, lfd, zeit, aktion, daten, kennung) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (a.nr, e.get("kuerzel", ""), int(e.get("nr") or 0), e.get("zeit", ""), e.get("aktion", ""),
                     json.dumps(e, ensure_ascii=False, default=str), kennung(e))).rowcount
            con.execute(f"INSERT OR IGNORE INTO {SPERREN} (nr, name, inhalt, zeit) VALUES (?, 'nummer', ?, ?)",
                        (a.nr, "Übernahme aus dem Ordner", ak._jetzt()))
            try:
                sperren = sorted(o.glob("*.sperre"))
            except OSError:
                sperren = []
            for sp in sperren:
                try:
                    inhalt = sp.read_text(encoding="utf-8")
                except OSError:
                    continue
                con.execute(f"INSERT OR IGNORE INTO {SPERREN} (nr, name, inhalt, zeit) VALUES (?, ?, ?, ?)",
                            (a.nr, sp.stem, inhalt, ak._jetzt()))
            con.execute(f"UPDATE {AKTEN} SET stand=(SELECT COUNT(*) FROM {EREIGNISSE} WHERE nr=?) WHERE nr=?",
                        (a.nr, a.nr))
        bericht["akten"] += 1
    sd = Path(wurzel) / ak.SCHLUESSEL
    try:
        dateien = sorted(sd.glob("*.akte"))
    except OSError:
        dateien = []
    with con:
        for f in dateien:
            try:
                nr = f.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if not ak.NUMMER.match(nr):     # Reservierung ohne Akte (Abbruch): die Akte trägt ihren Schlüssel im Kopf
                continue
            bericht["schluessel"] += con.execute(f"INSERT OR IGNORE INTO {SCHLUESSEL} (schluessel, nr) VALUES (?, ?)",
                                                 (f.stem, nr)).rowcount
    bericht["abweichend"] += pruefen(con, wurzel, ordner, quelle)
    return bericht


def pruefen(con, wurzel, ordner=None, quelle=None):
    """Stand jeder Ordnerakte mit dem Stand aus der Datenbank vergleichen. Ergebnis: [Nummer] der abweichenden."""
    quelle = quelle or ak.OrdnerAblage(wurzel, "PRUEFUNG")
    db = DbAblage(wurzel, "PRUEFUNG", con=con)
    aus_db = {a.nr: a for a in db.alle()}
    out = []
    for o in ordner if ordner is not None else quelle._akten_ordner():
        a = quelle._akte_lesen(o)
        if a is None:
            continue
        b = aus_db.get(a.nr)
        if b is None or b.kopf != json.loads(json.dumps(a.kopf, ensure_ascii=False, default=str)) or \
                _vergleich(b.stand) != _vergleich(a.stand):
            out.append(a.nr)
    return out


def _vergleich(stand):
    return json.dumps(stand, ensure_ascii=False, sort_keys=True, default=str)


# ------------------------------------------------------------------ Rückweg
def zurueck_in_ordner(con, wurzel):
    """Rückweg: Kopf und alle Ereignisse aus der Datenbank in die Aktenordner schreiben (nur fehlende; Ereignisse in
    die Verlaufsdatei ihres Kürzels), Doppel-Schlüssel und Übernahme-Sperren als Dateien; danach ablage=ordner, alle
    Arbeitsplätze arbeiten wieder mit den Ordnern. Ergebnis: dict(akten, ereignisse)."""
    if not vorhanden(con):
        einrichten(con)
    wurzel = Path(wurzel)
    bericht = dict(akten=0, ereignisse=0)
    db = DbAblage(wurzel, "RUECKWEG", con=con)
    for a in db.alle():
        o = db.ordner(a.nr)
        o.mkdir(parents=True, exist_ok=True)
        if not (o / ak.KOPF).exists():
            ak._json_schreiben(o / ak.KOPF, a.kopf)
        schon_da = set()
        for v in o.glob("verlauf_*.jsonl"):
            for z in v.read_text(encoding="utf-8").splitlines():
                try:
                    schon_da.add(kennung(json.loads(z)))
                except (ValueError, AttributeError):
                    continue
        for e in a.verlauf:
            e = _rein(e)
            if kennung(e) in schon_da:
                continue
            with open(o / f"verlauf_{ak._sauber(e.get('kuerzel') or '?')}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
            bericht["ereignisse"] += 1
        for name, inhalt in con.execute(f"SELECT name, inhalt FROM {SPERREN} WHERE nr=? AND name<>'nummer'",
                                        (a.nr,)).fetchall():
            ak._exklusiv(o / f"{name}.sperre", inhalt or "")
        bericht["akten"] += 1
    sd = wurzel / ak.SCHLUESSEL
    sd.mkdir(parents=True, exist_ok=True)
    for schl, nr in con.execute(f"SELECT schluessel, nr FROM {SCHLUESSEL}").fetchall():
        if nr:
            ak._exklusiv(sd / f"{schl}.akte", nr)
    info_setzen(con, "ablage", ORDNER)
    info_setzen(con, "zurueck_am", ak._jetzt())
    return bericht


# ------------------------------------------------------------------ Programm
_ABLAGEN = {}


def ablage(db, wurzel, kuerzel, platz):
    """Ablage im Serverbetrieb: DbAblage, nach der einmaligen Übernahme der Ordnerakten. Ein Lese-Arbeitsplatz
    übernimmt nichts (er liest weiter die Ordner, bis ein anderer übernommen hat). Nach dem Rückweg (ablage=ordner)
    OrdnerAblage. Ergebnis: Ablage."""
    schl = (id(db), str(wurzel), kuerzel, platz)
    a = _ABLAGEN.get(schl)
    if a is not None:
        return a
    con = db.con.zweite()
    if not vorhanden(con):          # Server noch ohne Datenpflege dieser Version: weiter mit den Ordnern
        con.close()
        return None
    stand = info(con, "ablage")
    if stand == ORDNER:
        con.close()
        return None
    if stand != DATENBANK:
        if getattr(db, "nur_lesen", False):
            con.close()
            return None
        con.execute(f"SELECT pg_advisory_lock({UEBERNAHME_SPERRE})")
        try:
            if info(con, "ablage") != DATENBANK:        # ein anderer Platz war schneller
                from . import protokoll
                t = datetime.datetime.now()
                bericht = uebernehmen_aus_ordner(con, wurzel, kuerzel)
                protokoll.info(f"Anfragen: {bericht['akten']} Akten mit {bericht['ereignisse']} Ereignissen in die "
                               f"Datenbank übernommen ({(datetime.datetime.now() - t).total_seconds():.1f} s), "
                               f"{len(bericht['fehler'])} Fehler, {len(bericht['abweichend'])} abweichend")
                info_setzen(con, "uebernahme_bericht", json.dumps(bericht, ensure_ascii=False))
                if bericht["abweichend"]:
                    raise ak.AblageFehler("Übernahme der Anfrage-Akten in die Datenbank: Prüfung abweichend bei "
                                          + ", ".join(bericht["abweichend"][:10]) + ". Es wird weiter mit den Ordnern "
                                          "gearbeitet; bitte das Supportpaket schicken.")
                info_setzen(con, "uebernommen_am", ak._jetzt())
                info_setzen(con, "uebernommen_von", f"{kuerzel}|{platz}")
                info_setzen(con, "ablage", DATENBANK)
        finally:
            con.execute(f"SELECT pg_advisory_unlock({UEBERNAHME_SPERRE})")
    if len(_ABLAGEN) > 20:
        _ABLAGEN.clear()
    a = _ABLAGEN[schl] = DbAblage(wurzel, kuerzel, platz=platz, con=con)
    return a
