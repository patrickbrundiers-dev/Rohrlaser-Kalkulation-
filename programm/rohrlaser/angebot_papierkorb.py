"""Papierkorb für Angebote (Lückenplan L04, Patrick 17.12.2026: „Papierkorb 30 Tage, endgültig nur Admin“).

„Angebot löschen“ in der Angebotsliste legt das Angebot mit Positionen, Netzen, Staffeln, Staffelstufen und
STEP-Protokoll gepackt in die Tabelle angebote_papierkorb und löscht es danach wie bisher (Lager, Statusjournal,
Rückmeldungen und Reklamationen des Angebots gehen dabei wie bisher weg; ein beauftragtes Angebot ist ohnehin gegen
Löschen geschützt). Wiederherstellen legt alles mit den alten IDs zurück (PostgreSQL vergibt IDs nie zweimal); ist eine
ID oder die Nummer inzwischen belegt, bekommt das Angebot neue IDs bzw. eine neue Nummer. Nach TAGE Tagen löscht die
tägliche Aufbewahrung den Eintrag endgültig; vorher endgültig nur mit Admin-Rechten (Oberfläche).

Der Papierkorb gehört zur Datenbank, an der das Angebot gelöscht wurde: im Serverbetrieb also allen Plätzen, beim
Abgleich über den gemeinsamen Ordner nur dem Platz, an dem gelöscht wurde. Ein wiederhergestelltes Angebot gleicht der
Abgleich wie ein neues an die anderen Plätze ab.

Nicht in den Papierkorb gehen: eben angelegte und wieder verworfene Angebote (step_neu, Einfach-Modus) und das
Verschieben ins Jahresarchiv (archiv.py); sie nutzen weiter Datenbank.angebot_loeschen."""
import base64
import datetime
import json
import zlib

from . import db_verbindung

TABELLE = "angebote_papierkorb"
TABELLEN = (TABELLE,)
TAGE = 30
# Kindtabellen eines Angebots (ON DELETE CASCADE an angebote); netze hängen an positionen
KINDER = ("positionen", "staffeln", "staffel_stufen", "step_protokoll")
FORMAT = 1


class PapierkorbFehler(ValueError):
    """Papierkorb-Vorgang nicht möglich (Text für den Benutzer)."""


def einrichten(con):
    con.execute(f"CREATE TABLE IF NOT EXISTS {TABELLE} (id INTEGER PRIMARY KEY, angebot_id INTEGER, nummer TEXT, "
                "kunde TEXT, bearbeiter TEXT, geloescht_am TEXT, geloescht_von TEXT, grund TEXT, daten BLOB)")
    con.execute(f"CREATE INDEX IF NOT EXISTS {TABELLE}_zeit ON {TABELLE} (geloescht_am)")


# --- Packen -------------------------------------------------------------------------------------------------------

def _wert_hin(v):
    if isinstance(v, memoryview):
        v = v.tobytes()
    if isinstance(v, (bytes, bytearray)):
        return {"b64": base64.b64encode(bytes(v)).decode("ascii")}
    return v


def _wert_her(v):
    if isinstance(v, dict) and set(v) == {"b64"}:
        return base64.b64decode(v["b64"])
    return v


def _zeilen(con, tabelle, wo, werte):
    sp = db_verbindung.spalten(con, tabelle)
    if not sp:
        return []
    liste = ", ".join(f'"{s}"' for s in sp)
    return [{s: _wert_hin(w) for s, w in zip(sp, r)}
            for r in con.execute(f"SELECT {liste} FROM {tabelle} WHERE {wo} ORDER BY id" if "id" in sp
                                 else f"SELECT {liste} FROM {tabelle} WHERE {wo}", werte)]


def abbild(con, angebot_id):
    """Alles, was zum Angebot gehört, als dict (JSON-fähig)."""
    kopf = _zeilen(con, "angebote", "id=?", (angebot_id,))
    if not kopf:
        raise PapierkorbFehler("Das Angebot gibt es nicht (mehr).")
    d = {"format": FORMAT, "angebote": kopf}
    for t in KINDER:
        d[t] = _zeilen(con, t, "angebot_id=?", (angebot_id,))
    d["netze"] = _zeilen(con, "netze", "position_id IN (SELECT id FROM positionen WHERE angebot_id=?)",
                         (angebot_id,))
    return d


def packen(d):
    return zlib.compress(json.dumps(d, ensure_ascii=False).encode("utf-8"), 6)


def entpacken(wert):
    if isinstance(wert, memoryview):
        wert = wert.tobytes()
    return json.loads(zlib.decompress(wert).decode("utf-8"))


def ablegen(db, angebot_id, wer, grund=""):
    """Abbild des Angebots in den Papierkorb (vor dem Löschen, in derselben Transaktion). Ergebnis: Eintrags-ID."""
    d = abbild(db.con, angebot_id)
    k = d["angebote"][0]
    daten = packen(d)
    werte = (angebot_id, k.get("nummer"), k.get("kunde"), k.get("bearbeiter"),
             datetime.datetime.now().isoformat(timespec="seconds"), wer or "", grund or "", daten)
    cur = db.con.execute(f"INSERT INTO {TABELLE} (angebot_id, nummer, kunde, bearbeiter, geloescht_am, "
                         "geloescht_von, grund, daten) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", werte)
    return cur.lastrowid


# --- Liste --------------------------------------------------------------------------------------------------------

def liste(db):
    """Einträge, neueste zuerst: dicts mit id, angebot_id, nummer, kunde, bearbeiter, geloescht_am, geloescht_von,
    grund, rest_tage (Tage bis zum endgültigen Löschen)."""
    heute = datetime.date.today()
    erg = []
    for r in db.con.execute(f"SELECT id, angebot_id, nummer, kunde, bearbeiter, geloescht_am, geloescht_von, grund "
                            f"FROM {TABELLE} ORDER BY geloescht_am DESC, id DESC"):
        e = dict(zip(("id", "angebot_id", "nummer", "kunde", "bearbeiter", "geloescht_am", "geloescht_von", "grund"),
                     r))
        try:
            tag = datetime.date.fromisoformat(str(e["geloescht_am"])[:10])
        except ValueError:
            tag = heute
        e["rest_tage"] = max(0, TAGE - (heute - tag).days)
        erg.append(e)
    return erg


def nummer_im_papierkorb(db, nr):
    """Liegt ein Angebot mit dieser Nummer im Papierkorb? (False, wenn die Datenbank noch keinen Papierkorb hat)"""
    da = getattr(db, "_papierkorb_da", None)
    if da is None:
        da = TABELLE in db_verbindung.tabellen(db.con)
        if da:
            db._papierkorb_da = True        # einmal angelegt, bleibt die Tabelle
    if not da:
        return False
    return db.con.execute(f"SELECT 1 FROM {TABELLE} WHERE nummer=?", (nr,)).fetchone() is not None


def anzahl(db):
    return db.con.execute(f"SELECT COUNT(*) FROM {TABELLE}").fetchone()[0]


# --- Wiederherstellen ---------------------------------------------------------------------------------------------

def _frei(con, tabelle, ids):
    ids = [i for i in ids if i is not None]
    if not ids:
        return True
    marken = ", ".join("?" * len(ids))
    return con.execute(f"SELECT COUNT(*) FROM {tabelle} WHERE id IN ({marken})", ids).fetchone()[0] == 0


def _einfuegen(con, tabelle, zeile, mit_id):
    sp = set(db_verbindung.spalten(con, tabelle))
    werte = {s: _wert_her(w) for s, w in zeile.items() if s in sp and (mit_id or s != "id")}
    namen = list(werte)
    sql = (f"INSERT INTO {tabelle} ({', '.join(f'{chr(34)}{n}{chr(34)}' for n in namen)}) VALUES "
           f"({', '.join('?' * len(namen))})")
    cur = con.execute(sql, [werte[n] for n in namen])
    return zeile.get("id") if mit_id or "id" not in sp else cur.lastrowid


def wiederherstellen(db, eintrag_id, neue_nummer):
    """Angebot aus dem Papierkorb zurück (in der laufenden Transaktion). neue_nummer(): freie Angebotsnummer, falls
    die alte inzwischen vergeben ist. Ergebnis: (angebot_id, nummer, hinweis)."""
    con = db.con
    r = con.execute(f"SELECT daten FROM {TABELLE} WHERE id=?", (eintrag_id,)).fetchone()
    if r is None:
        raise PapierkorbFehler("Der Eintrag ist nicht mehr im Papierkorb.")
    d = entpacken(r[0])
    kopf = dict(d["angebote"][0])
    hinweise = []
    alt_nr = kopf.get("nummer")
    if alt_nr and con.execute("SELECT 1 FROM angebote WHERE nummer=?", (alt_nr,)).fetchone():
        kopf["nummer"] = neue_nummer()
        hinweise.append(f"Die Nummer {alt_nr} ist inzwischen vergeben; das Angebot heißt jetzt {kopf['nummer']}.")
    mit_id = _frei(con, "angebote", [kopf.get("id")])
    neu_id = _einfuegen(con, "angebote", kopf, mit_id)
    pos_ids = [p.get("id") for p in d.get("positionen", [])]
    pos_mit_id = _frei(con, "positionen", pos_ids)
    pos_map = {}
    for p in d.get("positionen", []):
        p = dict(p, angebot_id=neu_id)
        pos_map[p.get("id")] = _einfuegen(con, "positionen", p, pos_mit_id)
    for t in ("staffeln", "staffel_stufen", "step_protokoll"):
        zeilen = d.get(t, [])
        t_mit_id = _frei(con, t, [z.get("id") for z in zeilen])
        for z in zeilen:
            _einfuegen(con, t, dict(z, angebot_id=neu_id), t_mit_id)
    for n in d.get("netze", []):
        _einfuegen(con, "netze", dict(n, position_id=pos_map.get(n.get("position_id"), n.get("position_id"))), True)
    con.execute(f"DELETE FROM {TABELLE} WHERE id=?", (eintrag_id,))
    return neu_id, kopf.get("nummer"), " ".join(hinweise)


# --- Endgültig ----------------------------------------------------------------------------------------------------

def endgueltig(db, eintrag_id):
    db.con.execute(f"DELETE FROM {TABELLE} WHERE id=?", (eintrag_id,))


def aufraeumen(db, tage=TAGE, heute=None):
    """Einträge älter als tage Tage endgültig löschen (tägliche Aufbewahrung). Ergebnis: Anzahl."""
    grenze = ((heute or datetime.date.today()) - datetime.timedelta(days=tage)).isoformat()
    cur = db.con.execute(f"DELETE FROM {TABELLE} WHERE geloescht_am < ?", (grenze,))
    return max(cur.rowcount or 0, 0)
