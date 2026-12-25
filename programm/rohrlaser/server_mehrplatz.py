"""Mehrbenutzerbetrieb am zentralen Server (Serverversion S2, Patrick 26.11.2026). Ohne Qt.

- Anwesenheit (Tabelle server_anwesenheit): jeder Arbeitsplatz meldet alle PULS_S Sekunden, wer dort angemeldet ist,
  welche Angebote er bearbeitet und welche Stammdatenzeilen er gerade geändert hat. Wer länger als ONLINE_S nichts
  gemeldet hat, gilt als weg. Dieselben Angaben wie die Lebenszeichen im gemeinsamen Ordner (teilen.lebenszeichen),
  damit „Kollegen“, „● geöffnet“ und die weiche Sperre für Stammdaten unverändert weiterlaufen.
- Bearbeitungsreservierung (Tabelle server_sperren): ein Angebot bearbeitet immer nur ein Arbeitsplatz. Wer es
  öffnet, reserviert es; die anderen sehen es nur an (wie ein Angebot eines Kollegen im Ordnerbetrieb). Die
  Reservierung lebt vom Puls: stürzt ein Arbeitsplatz ab oder ist das Netz weg, wird sie nach FRISCH_S Sekunden frei.
  Übernehmen geht mit Rückfrage; der bisherige Platz merkt es beim nächsten Puls und schaltet auf Ansehen.
- Live-Aktualisierung: Trigger melden jede Änderung an einem Angebot und jede Reservierung über LISTEN/NOTIFY (Kanal
  KANAL); der Zuhoerer (eigener Thread, eigene Verbindung) sammelt die Meldungen, die Oberfläche holt sie ab.
- Benutzerverwaltung: die Programm-Benutzer (rollen.py) sind im Serverbetrieb die Logins am Server. Angelegt,
  geändert und gesperrt wird über die Serverfunktion rl_benutzer_pflegen (SECURITY DEFINER, nur Verwalter), damit
  kein Login selbst Rollen anlegen darf.
- Protokoll (Tabelle server_protokoll): Anmelden, Abmelden, Übernahmen und Benutzeränderungen mit Kürzel und Platz.
"""
import contextlib
import json
import queue
import threading

from . import db_verbindung
from . import server_betrieb as sb

ANWESEND = "server_anwesenheit"
SPERREN = "server_sperren"
PROTOKOLL = "server_protokoll"
KANAL = "rl_aenderung"
FUNKTION_LIVE = "rl_live_melden"
FUNKTION_BENUTZER = "rl_benutzer_pflegen"
PULS_S = 15             # so oft meldet sich ein Arbeitsplatz (Anwesenheit, Reservierungen verlängern)
ONLINE_S = 60           # so lange gilt ein Arbeitsplatz nach seinem letzten Puls als da
FRISCH_S = 90           # so lange hält eine Reservierung ohne Puls (Absturz, Netz weg)
ANGEBOT = "angebot:"    # Objekt einer Reservierung: angebot:<id>

# Arten im Protokoll
P_ANMELDEN, P_ABMELDEN, P_UEBERNOMMEN, P_BENUTZER = "anmelden", "abmelden", "uebernommen", "benutzer"


def aktiv(db):
    return getattr(db, "server", None) is not None


def _s(db):
    return db.server


# ------------------------------------------------------------------------------------------------ Einrichten
_LIVE_SQL = f"""
CREATE OR REPLACE FUNCTION {FUNKTION_LIVE}() RETURNS trigger LANGUAGE plpgsql AS $f$
BEGIN
  IF TG_TABLE_NAME = 'angebot_aenderungen' THEN
    IF NEW.angebot_id > 0 THEN
      PERFORM pg_notify('{KANAL}', 'a|' || NEW.angebot_id || '|' || pg_backend_pid());
    END IF;
  ELSIF TG_OP = 'DELETE' THEN
    PERFORM pg_notify('{KANAL}', 'r|' || OLD.objekt || '|' || pg_backend_pid());
  ELSE
    PERFORM pg_notify('{KANAL}', 'r|' || NEW.objekt || '|' || pg_backend_pid());
  END IF;
  RETURN NULL;
END $f$"""

# Benutzer pflegen als Serverfunktion (läuft mit den Rechten des Server-Verwalters, der sie beim Einrichten
# anlegt). Nur Mitglieder von rohrlaser_verwalter dürfen sie ausführen; sie fasst nur Logins rl_… an.
_BENUTZER_SQL = f"""
CREATE OR REPLACE FUNCTION public.{FUNKTION_BENUTZER}(p_kuerzel text, p_passwort text, p_recht text, p_name text,
                                                    p_aktiv boolean, p_entfernen boolean DEFAULT false)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $f$
DECLARE
  login text := '{sb.LOGIN_PRAEFIX}' || lower(p_kuerzel);
  verwalter_rest integer;
  d record;
  neu boolean := false;
BEGIN
  IF NOT pg_has_role(session_user, '{sb.ROLLE_VERWALTER}', 'MEMBER') THEN
    RAISE EXCEPTION 'Nur ein Verwalter darf Benutzer am Server anlegen oder ändern.' USING ERRCODE = '42501';
  END IF;
  IF p_kuerzel IS NULL OR p_kuerzel !~ '^[A-Za-z0-9]{{1,5}}$' THEN
    RAISE EXCEPTION 'Ungültiges Kürzel: %', p_kuerzel USING ERRCODE = '22023';
  END IF;
  IF p_recht NOT IN ('{sb.RECHT_BEARBEITEN}', '{sb.RECHT_LESEN}', '{sb.RECHT_VERWALTER}') THEN
    RAISE EXCEPTION 'Unbekanntes Recht: %', p_recht USING ERRCODE = '22023';
  END IF;
  IF login = session_user AND (p_entfernen OR NOT p_aktiv OR p_recht <> '{sb.RECHT_VERWALTER}') THEN
    RAISE EXCEPTION 'Den eigenen Zugang kann man nicht sperren, entfernen oder herabstufen.' USING ERRCODE = '22023';
  END IF;
  IF p_entfernen OR NOT p_aktiv OR p_recht <> '{sb.RECHT_VERWALTER}' THEN
    SELECT count(*) INTO verwalter_rest FROM pg_auth_members m JOIN pg_roles g ON g.oid = m.roleid
      JOIN pg_roles u ON u.oid = m.member
      WHERE g.rolname = '{sb.ROLLE_VERWALTER}' AND u.rolcanlogin AND u.rolname <> login;
    IF verwalter_rest = 0 AND pg_has_role(login, '{sb.ROLLE_VERWALTER}', 'MEMBER') THEN
      RAISE EXCEPTION 'Es muss mindestens ein aktiver Verwalter bleiben.' USING ERRCODE = '22023';
    END IF;
  END IF;
  -- Wird ein Zugang entfernt oder herabgestuft: Rollen, die er (als Verwalter aus Stufe 1) selbst an andere vergeben
  -- hat, vergibt jetzt der Server; sonst hingen sie an ihm und ließen sich nicht sauber entziehen.
  IF p_entfernen OR p_recht <> '{sb.RECHT_VERWALTER}' THEN
    FOR d IN SELECT r.rolname AS rolle, u.rolname AS mitglied, m.admin_option, m.inherit_option, m.set_option
        FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.roleid JOIN pg_roles u ON u.oid = m.member
        JOIN pg_roles g ON g.oid = m.grantor WHERE g.rolname = login LOOP
      EXECUTE format('GRANT %I TO %I WITH ADMIN %s, INHERIT %s, SET %s', d.rolle, d.mitglied, d.admin_option::text,
                     d.inherit_option::text, d.set_option::text);
      EXECUTE format('REVOKE %I FROM %I GRANTED BY %I', d.rolle, d.mitglied, login);
    END LOOP;
  END IF;
  IF p_entfernen THEN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = login) THEN
      EXECUTE format('DROP ROLE %I', login);
    END IF;
    RETURN login;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = login) THEN
    IF p_passwort IS NULL THEN
      RAISE EXCEPTION 'Für einen neuen Benutzer am Server bitte ein Passwort vergeben.' USING ERRCODE = '22023';
    END IF;
    EXECUTE format('CREATE ROLE %I NOLOGIN NOINHERIT', login);
    neu := true;
  END IF;
  IF p_passwort IS NOT NULL THEN
    IF length(p_passwort) < 8 THEN
      RAISE EXCEPTION 'Das Passwort braucht mindestens 8 Zeichen.' USING ERRCODE = '22023';
    END IF;
    EXECUTE format('ALTER ROLE %I PASSWORD %L', login, p_passwort);
  END IF;
  EXECUTE format('ALTER ROLE %I %s', login, CASE WHEN p_aktiv THEN 'LOGIN' ELSE 'NOLOGIN' END);
  -- Grenzen je Mitarbeiter-Login (Plan Serverbetrieb robuster, S3)
  EXECUTE format('ALTER ROLE %I CONNECTION LIMIT {sb.GRENZE_VERBINDUNGEN}', login);
  EXECUTE format('ALTER ROLE %I SET lock_timeout = %L', login, '{sb.GRENZE_SPERRE}');
  EXECUTE format('ALTER ROLE %I SET statement_timeout = %L', login, '{sb.GRENZE_ABFRAGE}');
  IF p_recht IN ('{sb.RECHT_BEARBEITEN}', '{sb.RECHT_VERWALTER}') THEN
    EXECUTE format('GRANT %I TO %I', '{sb.ROLLE_APP}', login);
  ELSE
    EXECUTE format('GRANT %I TO %I', '{sb.ROLLE_LESEN}', login);
  END IF;
  IF p_recht = '{sb.RECHT_VERWALTER}' THEN
    EXECUTE format('GRANT %I TO %I', '{sb.ROLLE_VERWALTER}', login);
  END IF;
  -- neuer Login mit Bearbeiten: alle Rechtegruppen (server_rechte); das Programm grenzt sie gleich danach über
  -- rl_rechte_pflegen auf seine Einzelrechte ein
  IF neu AND p_recht <> '{sb.RECHT_LESEN}' THEN
    FOR d IN SELECT rolname FROM pg_roles WHERE left(rolname, {len("rohrlaser_r_")}) = 'rohrlaser_r_' LOOP
      EXECUTE format('GRANT %I TO %I', d.rolname, login);
    END LOOP;
  END IF;
  -- Nicht mehr passende Rollen entziehen, gleich von wem vergeben; ohne Verwalterrecht auch kein Weitergeben
  -- (ADMIN OPTION) und kein CREATEROLE mehr (Stufe 1 hatte Verwaltern beides gegeben).
  FOR d IN SELECT r.rolname AS rolle, g.rolname AS geber, m.admin_option FROM pg_auth_members m
      JOIN pg_roles r ON r.oid = m.roleid JOIN pg_roles u ON u.oid = m.member JOIN pg_roles g ON g.oid = m.grantor
      WHERE u.rolname = login AND r.rolname IN ('{sb.ROLLE_APP}', '{sb.ROLLE_LESEN}', '{sb.ROLLE_VERWALTER}') LOOP
    IF (d.rolle = '{sb.ROLLE_APP}' AND p_recht = '{sb.RECHT_LESEN}')
       OR (d.rolle = '{sb.ROLLE_LESEN}' AND p_recht = '{sb.RECHT_BEARBEITEN}')
       OR (d.rolle = '{sb.ROLLE_VERWALTER}' AND p_recht <> '{sb.RECHT_VERWALTER}') THEN
      EXECUTE format('REVOKE %I FROM %I GRANTED BY %I', d.rolle, login, d.geber);
    ELSIF d.admin_option AND p_recht <> '{sb.RECHT_VERWALTER}' THEN
      EXECUTE format('REVOKE ADMIN OPTION FOR %I FROM %I GRANTED BY %I', d.rolle, login, d.geber);
    END IF;
  END LOOP;
  IF p_recht <> '{sb.RECHT_VERWALTER}' THEN
    EXECUTE format('ALTER ROLE %I NOCREATEROLE', login);
    -- Verwaltungsrecht über Zugänge, die er mit CREATEROLE selbst angelegt hat, gibt es danach auch nicht mehr
    FOR d IN SELECT r.rolname AS rolle, g.rolname AS geber FROM pg_auth_members m
        JOIN pg_roles r ON r.oid = m.roleid JOIN pg_roles u ON u.oid = m.member JOIN pg_roles g ON g.oid = m.grantor
        WHERE u.rolname = login AND left(r.rolname, {len(sb.LOGIN_PRAEFIX)}) = '{sb.LOGIN_PRAEFIX}' LOOP
      EXECUTE format('REVOKE %I FROM %I GRANTED BY %I', d.rolle, login, d.geber);
    END LOOP;
  END IF;
  IF p_name IS NOT NULL THEN
    EXECUTE format('COMMENT ON ROLE %I IS %L', login, p_name);
  END IF;
  RETURN login;
END $f$"""


def verwalter_einrichten(con):
    """Serverfunktion zum Pflegen der Benutzer (als Server-Verwalter/Superuser; beim Einrichten und Starten)."""
    con.execute(_BENUTZER_SQL)
    con.execute(f"REVOKE ALL ON FUNCTION public.{FUNKTION_BENUTZER}(text, text, text, text, boolean, boolean) "
                "FROM PUBLIC")
    con.execute(f'GRANT EXECUTE ON FUNCTION public.{FUNKTION_BENUTZER}(text, text, text, text, boolean, boolean) '
                f'TO "{sb.ROLLE_VERWALTER}"')


def einrichten(con):
    """Tabellen, Live-Trigger und Rechte (als rohrlaser_app nach der Datenpflege; mehrfach aufrufbar)."""
    con.execute(f"CREATE TABLE IF NOT EXISTS {ANWESEND} (kuerzel TEXT NOT NULL, platz TEXT NOT NULL, name TEXT, "
                "version TEXT, seit TIMESTAMPTZ, zeit TIMESTAMPTZ, offen TEXT, zeilen TEXT, ende BOOLEAN, "
                "PRIMARY KEY (kuerzel, platz))")
    con.execute(f"CREATE TABLE IF NOT EXISTS {SPERREN} (objekt TEXT PRIMARY KEY, kuerzel TEXT NOT NULL, "
                "platz TEXT NOT NULL, titel TEXT, seit TIMESTAMPTZ, zeit TIMESTAMPTZ)")
    protokoll_tabelle(con)
    con.execute(_LIVE_SQL)
    for name, tabelle, art in (("rl_live_angebot", "angebot_aenderungen", "INSERT OR UPDATE"),
                               ("rl_live_sperre", SPERREN, "INSERT OR DELETE")):
        con.execute(f"DROP TRIGGER IF EXISTS {name} ON {tabelle}")
        con.execute(f"CREATE TRIGGER {name} AFTER {art} ON {tabelle} FOR EACH ROW EXECUTE FUNCTION {FUNKTION_LIVE}()")
    # Verlängern (nur zeit) meldet nichts, nur ein Wechsel des Inhabers
    con.execute(f"DROP TRIGGER IF EXISTS rl_live_sperre_wechsel ON {SPERREN}")
    con.execute(f"CREATE TRIGGER rl_live_sperre_wechsel AFTER UPDATE ON {SPERREN} FOR EACH ROW WHEN "
                "(OLD.kuerzel IS DISTINCT FROM NEW.kuerzel OR OLD.platz IS DISTINCT FROM NEW.platz) "
                f"EXECUTE FUNCTION {FUNKTION_LIVE}()")
    # Leser (nur Ansehen) melden sich trotzdem an (Anwesenheit, Protokoll)
    con.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON {ANWESEND} TO "{sb.ROLLE_LESEN}"')
    con.execute(f'GRANT INSERT ON {PROTOKOLL} TO "{sb.ROLLE_LESEN}"')
    con.execute(f'GRANT USAGE ON SEQUENCE {PROTOKOLL}_id_seq TO "{sb.ROLLE_LESEN}"')
    from . import server_rechte             # Trigger: Einzelrechte am Server prüfen (Zugangssystem Paket E)
    server_rechte.tabellen_einrichten(con)


# ------------------------------------------------------------------------------------------------ Protokoll
def protokoll_tabelle(con):
    """Tabelle des Serverprotokolls (als rohrlaser_app; auch der Server-Dienst legt sie an, Paket A 29.11.).
    Dieselbe Sperre wie server_dienst.einrichten: Datenpflege und Dienst legen sie sonst gleichzeitig an."""
    from .server_dienst import einrichten_sperren
    einrichten_sperren(con)
    con.execute(f"CREATE TABLE IF NOT EXISTS {PROTOKOLL} (id BIGSERIAL PRIMARY KEY, zeit TIMESTAMPTZ DEFAULT now(), "
                "kuerzel TEXT, platz TEXT, art TEXT, objekt TEXT, text TEXT)")


def _leser_schreiben(db, befehle):
    """Nur-Lesen-Platz (Recht lesen): Anwesenheit und Protokoll trotzdem schreiben. Die Verbindung steht auf
    default_transaction_read_only; diese eine Transaktion wird ausdrücklich schreibend geöffnet. Was sie darf, legt
    der Server fest (Rolle rohrlaser_lesen: nur Anwesenheit und Protokoll). befehle: [(sql mit ?, werte)]."""
    roh = db.con.v.con
    try:
        with roh.transaction():
            roh.execute("SET TRANSACTION READ WRITE")
            out = None
            for sql, werte in befehle:
                out = roh.execute(sql.replace("?", "%s"), werte)
            return out.fetchall() if out is not None and out.description else []
    except Exception as e:      # noqa: BLE001 – wie DbFehler des Programms
        raise db_verbindung.DbFehler(str(e)) from e


def protokollieren(db, art, text="", objekt=""):
    s = _s(db)
    sql = f"INSERT INTO {PROTOKOLL} (kuerzel, platz, art, objekt, text) VALUES (?, ?, ?, ?, ?)"
    werte = (s.kuerzel, s.platz, art, objekt or "", text or "")
    if s.nur_lesen:
        with contextlib.suppress(db_verbindung.DbFehler, AttributeError):
            _leser_schreiben(db, [(sql, werte)])
        return
    with contextlib.suppress(db_verbindung.DbFehler), db.con:
        db.con.execute(sql, werte)


def protokoll(db, grenze=500):
    """Neueste Einträge zuerst: [dict(zeit, kuerzel, platz, art, objekt, text)]."""
    zeilen = db.con.execute(f"SELECT to_char(zeit AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI:SS'),"
                            f" kuerzel, platz, art, objekt, text FROM {PROTOKOLL} ORDER BY id DESC LIMIT ?",
                            (int(grenze),)).fetchall()
    return [dict(zip(("zeit", "kuerzel", "platz", "art", "objekt", "text"), z)) for z in zeilen]


def platz_name_eintragen(db):
    """Anzeigenamen aus dem Arbeitsplatz-Assistenten (Paket C) beim ersten Start eintragen, solange der Platz noch
    seine Kennung als Namen trägt (ein Name des Verwalters bleibt). Ergebnis: True, wenn eingetragen."""
    from . import zugang_daten
    s = _s(db)
    name = getattr(s, "platz_name", "")
    if not name or s.nur_lesen:
        return False
    try:
        with db.con:
            n = db.con.execute(f"UPDATE {zugang_daten.ARBEITSPLAETZE} SET name=? WHERE upper(platz)=upper(?) AND "
                               "(name IS NULL OR name = '' OR upper(name) = upper(platz))", (name, s.platz)).rowcount
    except db_verbindung.DbFehler:
        return False
    return bool(n)


# ------------------------------------------------------------------------------------------------ Anwesenheit
def puls(db, offen=None, zeilen=None, ende=False):
    """Eigene Anwesenheit melden und die eigenen Reservierungen verlängern. offen: {Nummer: seit} der hier
    bearbeiteten Angebote; zeilen: {"Tabelle|Kennung": Zeit} gerade geänderter Stammdatenzeilen; ende: Programm
    wird beendet (gleich „nicht mehr da“, alle Reservierungen frei). Ergebnis: Objekte der Reservierungen, die
    dieser Platz noch hält (eine fehlende hat ein Kollege übernommen)."""
    from . import VERSION
    s = _s(db)
    if db.con.in_transaction:           # nie mitten in eine laufende Änderung schreiben
        return None
    sql = (f"INSERT INTO {ANWESEND} (kuerzel, platz, name, version, seit, zeit, offen, zeilen, ende) "
           "VALUES (?, ?, ?, ?, now(), now(), ?, ?, ?) ON CONFLICT (kuerzel, platz) DO UPDATE SET "
           f"name = excluded.name, version = excluded.version, zeit = now(), offen = excluded.offen, "
           f"zeilen = excluded.zeilen, ende = excluded.ende, "
           f"seit = CASE WHEN {ANWESEND}.ende THEN now() ELSE {ANWESEND}.seit END")
    werte = (s.kuerzel, s.platz, db.einstellung("benutzer_name") or "", VERSION,
             json.dumps(dict(offen or {}), ensure_ascii=False), json.dumps(dict(zeilen or {}), ensure_ascii=False),
             bool(ende))
    if s.nur_lesen:                     # Leser: nur Anwesenheit, keine Reservierungen (Paket B 29.11.)
        _leser_schreiben(db, [(sql, werte)])
        return set()
    with db.con:
        db.con.execute(sql, werte)
        if ende:
            db.con.execute(f"DELETE FROM {SPERREN} WHERE kuerzel=? AND platz=?", (s.kuerzel, s.platz))
            return set()
        db.con.execute(f"UPDATE {SPERREN} SET zeit = now() WHERE kuerzel=? AND platz=?", (s.kuerzel, s.platz))
        return {r[0] for r in db.con.execute(f"SELECT objekt FROM {SPERREN} WHERE kuerzel=? AND platz=?",
                                             (s.kuerzel, s.platz))}


def anwesende(db):
    """{Kürzel: dict(name, rechner, version, zeit, offen, zeilen, ende, vor_s, online, plaetze)} wie
    teilen.lebenszeichen. Ist ein Kürzel an mehreren Plätzen angemeldet, zählt der frischeste Platz (offen und
    zeilen aller Plätze zusammen)."""
    zeilen = db.con.execute(
        f"SELECT kuerzel, platz, name, version, to_char(zeit AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS+00:00'), "
        f"offen, zeilen, ende, EXTRACT(EPOCH FROM now() - zeit) FROM {ANWESEND} ORDER BY zeit").fetchall()
    out = {}
    for k, platz, name, version, zeit, offen, zl, ende, vor in zeilen:
        vor = float(vor or 0)
        online = not ende and vor <= ONLINE_S
        d = out.get(k)
        e = dict(name=name or "", rechner=platz, version=version or "", zeit=zeit, ende=bool(ende), vor_s=vor,
                 online=online, offen=_json(offen), zeilen=_json(zl), plaetze=[platz] if online else [])
        if d is not None:           # früherer (älterer) Platz desselben Kürzels: Angaben zusammenlegen
            if d["online"]:
                e["offen"] = {**d["offen"], **e["offen"]} if online else d["offen"]
                e["zeilen"] = {**d["zeilen"], **e["zeilen"]} if online else d["zeilen"]
                e["plaetze"] = d["plaetze"] + e["plaetze"]
                if not online:
                    e.update(online=True, vor_s=d["vor_s"], rechner=d["rechner"], ende=False)
        out[k] = e
    return out


def _json(text):
    try:
        w = json.loads(text or "{}")
    except ValueError:
        return {}
    return w if isinstance(w, dict) else {}


def server_zeit_versatz(db):
    """Sekunden, um die die Serveruhr der eigenen Uhr voraus ist (für Zeiten in der Anwesenheit)."""
    import time
    r = db.con.execute("SELECT EXTRACT(EPOCH FROM now())").fetchone()
    return float(r[0]) - time.time()


# ------------------------------------------------------------------------------------------------ Reservierung
def objekt_angebot(angebot_id):
    return f"{ANGEBOT}{int(angebot_id)}"


def reservieren(db, objekt, titel=""):
    """Objekt (z. B. angebot:17) für diesen Arbeitsplatz reservieren. Ergebnis: None = reserviert (auch schon vorher),
    sonst der Inhaber dict(kuerzel, platz, seit, vor_s, titel). Eine Reservierung ohne Puls seit FRISCH_S Sekunden
    gilt als frei. Gibt der Inhaber genau zwischen dem Versuch und der Rückfrage frei, wird erneut versucht (sonst
    hieße None „reserviert“, obwohl niemand das Objekt hält; Lastprobe S5)."""
    s = _s(db)
    if s.nur_lesen:
        return None
    for _versuch in range(5):
        wer = _reservieren_versuch(db, s, objekt, titel)
        if wer is not False:
            return wer
    return inhaber(db, objekt)


def _reservieren_versuch(db, s, objekt, titel):
    """None = reserviert, dict = Inhaber, False = inzwischen frei (noch einmal versuchen)."""
    with db.con:
        r = db.con.execute(
            f"INSERT INTO {SPERREN} (objekt, kuerzel, platz, titel, seit, zeit) VALUES (?, ?, ?, ?, now(), now()) "
            "ON CONFLICT (objekt) DO UPDATE SET kuerzel = excluded.kuerzel, platz = excluded.platz, "
            f"titel = excluded.titel, zeit = now(), seit = CASE WHEN {SPERREN}.kuerzel = excluded.kuerzel AND "
            f"{SPERREN}.platz = excluded.platz THEN {SPERREN}.seit ELSE now() END "
            f"WHERE ({SPERREN}.kuerzel = excluded.kuerzel AND {SPERREN}.platz = excluded.platz) "
            f"OR {SPERREN}.zeit < now() - make_interval(secs => ?) RETURNING kuerzel",
            (objekt, s.kuerzel, s.platz, str(titel or ""), FRISCH_S)).fetchone()
    if r is not None:
        return None
    wer = inhaber(db, objekt)
    return False if wer is None else wer


def inhaber(db, objekt):
    """Wer hält die Reservierung (frisch)? dict(kuerzel, platz, seit, vor_s, titel, ich) oder None."""
    r = db.con.execute(
        f"SELECT kuerzel, platz, to_char(seit, 'YYYY-MM-DD HH24:MI'), EXTRACT(EPOCH FROM now() - zeit), titel "
        f"FROM {SPERREN} WHERE objekt=? AND zeit >= now() - make_interval(secs => ?)", (objekt, FRISCH_S)).fetchone()
    if r is None:
        return None
    s = _s(db)
    return dict(kuerzel=r[0], platz=r[1], seit=r[2], vor_s=float(r[3] or 0), titel=r[4] or "",
                ich=r[0] == s.kuerzel and r[1] == s.platz)


def freigeben(db, objekt):
    """Eigene Reservierung aufheben (Angebot geschlossen)."""
    s = _s(db)
    if s.nur_lesen:
        return
    with contextlib.suppress(db_verbindung.DbFehler), db.con:
        db.con.execute(f"DELETE FROM {SPERREN} WHERE objekt=? AND kuerzel=? AND platz=?", (objekt, s.kuerzel, s.platz))


class SchonUebernommen(Exception):
    """Ein anderer Kollege hat die Reservierung inzwischen selbst übernommen (Inhaber in .inhaber)."""

    def __init__(self, inhaber_):
        super().__init__(f"{inhaber_['kuerzel']} ({inhaber_['platz']}) hat das Angebot inzwischen übernommen.")
        self.inhaber = inhaber_


def uebernehmen(db, objekt, titel="", erwartet=None):
    """Reservierung eines Kollegen übernehmen (nach Rückfrage in der Oberfläche). Ergebnis: bisheriger Inhaber oder
    None. erwartet: der Inhaber, den die Rückfrage gezeigt hat (dict mit kuerzel, platz); hat inzwischen ein anderer
    übernommen, gilt die Übernahme nicht (SchonUebernommen). Der bisherige Platz bekommt die Live-Meldung und zeigt
    das Angebot dann nur noch an."""
    s = _s(db)
    if s.nur_lesen:
        raise db_verbindung.NurLesen("Lesemodus – Übernehmen ist gesperrt.")
    vorher = inhaber(db, objekt)
    if erwartet is None:
        erwartet = vorher
    bedingung, werte = "", ()
    if erwartet:
        bedingung = f" WHERE {SPERREN}.kuerzel = ? AND {SPERREN}.platz = ?"
        werte = (erwartet["kuerzel"], erwartet["platz"])
    with db.con:
        r = db.con.execute(
            f"INSERT INTO {SPERREN} (objekt, kuerzel, platz, titel, seit, zeit) VALUES (?, ?, ?, ?, now(), now()) "
            "ON CONFLICT (objekt) DO UPDATE SET kuerzel = excluded.kuerzel, platz = excluded.platz, "
            "titel = excluded.titel, seit = now(), zeit = now()" + bedingung + " RETURNING objekt",
            (objekt, s.kuerzel, s.platz, str(titel or "")) + werte).fetchone()
    if r is None:               # inzwischen anders belegt: nur noch frei Gewordenes nehmen
        jetzt_ = reservieren(db, objekt, titel)
        if jetzt_:
            raise SchonUebernommen(jetzt_)
    if vorher and not vorher["ich"]:
        protokollieren(db, P_UEBERNOMMEN, f"{titel or objekt} von {vorher['kuerzel']} ({vorher['platz']}) übernommen",
                       objekt)
    return vorher if vorher and not vorher["ich"] else None


def eigene(db):
    """Objekte, die dieser Platz laut Server gerade reserviert hält."""
    s = _s(db)
    return {r[0] for r in db.con.execute(f"SELECT objekt FROM {SPERREN} WHERE kuerzel = ? AND platz = ?",
                                         (s.kuerzel, s.platz))}


def reservierungen(db, ohne_eigene=True):
    """{Objekt: dict(kuerzel, platz, seit, titel)} aller frischen Reservierungen (ohne die dieses Platzes)."""
    s = _s(db)
    out = {}
    for objekt, k, platz, seit, titel in db.con.execute(
            f"SELECT objekt, kuerzel, platz, to_char(seit, 'YYYY-MM-DD HH24:MI'), titel FROM {SPERREN} "
            "WHERE zeit >= now() - make_interval(secs => ?)", (FRISCH_S,)):
        if ohne_eigene and k == s.kuerzel and platz == s.platz:
            continue
        out[objekt] = dict(kuerzel=k, platz=platz, seit=seit, titel=titel or "")
    return out


def angebote_in_bearbeitung(db):
    """{Angebots-ID: dict(kuerzel, platz, seit, titel)} der Angebote, die Kollegen gerade bearbeiten."""
    out = {}
    for objekt, d in reservierungen(db).items():
        if objekt.startswith(ANGEBOT):
            with contextlib.suppress(ValueError):
                out[int(objekt[len(ANGEBOT):])] = d
    return out


# ------------------------------------------------------------------------------------------------ Live (NOTIFY)
class Zuhoerer(threading.Thread):
    """Eigene Verbindung mit LISTEN auf KANAL; jede Meldung landet als (art, kennung) in meldungen. Meldungen der
    eigenen Hauptverbindung (gleiche Prozessnummer am Server) zählen nicht. Bricht die Verbindung ab, wird nach einer
    Pause neu verbunden (danach meldet er ('neu', '') – alles neu laden, was dazwischen kam, fehlt)."""

    def __init__(self, db):
        super().__init__(name="Server-Zuhoerer", daemon=True)
        v = db.con.v
        self._zugang, self._passwort = dict(v.zugang), v._passwort
        self._zugang.pop("rolle", None)         # LISTEN braucht keine Rechte an Tabellen
        self.meldungen = queue.SimpleQueue()
        self._stop = threading.Event()
        self.eigene_pid = None
        self.verbunden = threading.Event()
        self._db = db
        self.fehler = ""

    def eigene_pid_lesen(self):
        with contextlib.suppress(Exception):
            self.eigene_pid = str(self._db.con.execute("SELECT pg_backend_pid()").fetchone()[0])
        return self.eigene_pid

    def stoppen(self):
        self._stop.set()

    def run(self):
        pause = 1.0
        erstes = True
        while not self._stop.is_set():
            v = None
            try:
                v = db_verbindung.PostgresVerbindung(self._zugang, self._passwort, zeitlimit_ms=0)
                v.con.execute(f"LISTEN {KANAL}")
                self.verbunden.set()
                if not erstes:
                    self.meldungen.put(("neu", ""))
                erstes, pause = False, 1.0
                while not self._stop.is_set():
                    for n in v.con.notifies(timeout=1.0):
                        art, _, rest = n.payload.partition("|")
                        kennung, _, pid = rest.rpartition("|")
                        if pid != self.eigene_pid:
                            self.meldungen.put((art, kennung))
            except Exception as e:      # noqa: BLE001 - Netz weg, Server neu gestartet: gleich wieder versuchen
                self.fehler = str(e)
                self.verbunden.clear()
                self._stop.wait(pause)
                pause = min(pause * 2, 30.0)
            finally:
                if v is not None:
                    with contextlib.suppress(Exception):
                        v.schliessen()

    def abholen(self):
        """Alle bisher eingegangenen Meldungen: dict(angebote={ids}, sperren={objekte}, neu=bool)."""
        out = dict(angebote=set(), sperren=set(), neu=False)
        while True:
            try:
                art, kennung = self.meldungen.get_nowait()
            except queue.Empty:
                return out
            if art == "a":
                with contextlib.suppress(ValueError):
                    out["angebote"].add(int(kennung))
            elif art == "r":
                out["sperren"].add(kennung)
            elif art == "neu":
                out["neu"] = True


# ------------------------------------------------------------------------------------------------ Benutzer
@contextlib.contextmanager
def _als_verwalter(db):
    """Rohe Verbindung kurz als rohrlaser_verwalter (für die Serverfunktion), danach wieder als Programmrolle."""
    s = _s(db)
    if not s.verwalter:
        raise sb.ServerFehler("Benutzer am Server anlegen oder ändern darf nur ein Verwalter (Administrator).")
    if db.con.in_transaction:
        db.con.commit()
    roh = db.con.v.con
    roh.execute(f'SET ROLE "{sb.ROLLE_VERWALTER}"')
    try:
        yield roh
    finally:
        roh.execute(f'SET ROLE "{s.rolle}"')


def _pflegen(db, kuerzel, passwort=None, recht=sb.RECHT_BEARBEITEN, name=None, aktiv_=True, entfernen=False):
    import psycopg
    try:
        with _als_verwalter(db) as roh:
            roh.execute(f"SELECT public.{FUNKTION_BENUTZER}(%s, %s, %s, %s, %s, %s)",
                        (str(kuerzel), passwort, recht, name, bool(aktiv_), bool(entfernen)))
    except psycopg.Error as e:
        text = (getattr(getattr(e, "diag", None), "message_primary", None) or str(e)).splitlines()[0]
        raise sb.ServerFehler(text) from e


def recht_aus_rollen(db, kuerzel, rollen_=None):
    """Recht am Server aus den Programmrollen: Administrator → Verwalter; eine Rolle mit „bearbeiten“ irgendwo →
    bearbeiten; sonst nur lesen. Ohne Rollen: bearbeiten, solange niemand Rollen hat (wie im Programm)."""
    from . import rollen
    if rollen_ is None:
        rollen_ = (rollen.benutzer(db).get(kuerzel) or {}).get("rollen") or []
    if rollen.ADMIN in rollen_:
        return sb.RECHT_VERWALTER
    if not rollen_:
        return sb.RECHT_BEARBEITEN if not rollen.aktiv(db) else sb.RECHT_LESEN
    rechte = rollen.rechte(db)
    if any(rollen._RANG.get(st, 0) >= rollen._RANG[rollen.BEARBEITEN]
           for r in rollen_ for st in (rechte.get(r) or {}).values()):
        return sb.RECHT_BEARBEITEN
    return sb.RECHT_LESEN


def benutzer_server(db, kuerzel, name=None, rollen_=None, aktiv_=True, passwort=None):
    """Programm-Benutzer am Server anlegen/ändern (Login, Recht, Name, gesperrt, Passwort). Ergebnis: Fehlertext
    oder ''."""
    try:
        recht = recht_aus_rollen(db, kuerzel, rollen_)
        _pflegen(db, kuerzel, passwort, recht, name, aktiv_)
    except sb.ServerFehler as e:
        return str(e)
    if str(kuerzel).upper() != str(_s(db).kuerzel).upper():     # eigene Gruppen ändert ein anderer Verwalter
        from . import server_rechte
        f = server_rechte.gruppen_setzen(db, kuerzel)
        if f:
            return f"Rechtegruppen am Server: {f}"
    teile = [f"{kuerzel}: {recht}"]
    if not aktiv_:
        teile.append("gesperrt")
    if passwort:
        teile.append("Passwort neu")
    protokollieren(db, P_BENUTZER, ", ".join(teile), kuerzel)
    return ""


def benutzer_entfernen(db, kuerzel):
    try:
        _pflegen(db, kuerzel, None, sb.RECHT_LESEN, None, False, entfernen=True)
    except sb.ServerFehler as e:
        return str(e)
    protokollieren(db, P_BENUTZER, f"{kuerzel} entfernt", kuerzel)
    return ""


def benutzer_liste(db):
    """Logins am Server wie server_betrieb.benutzer_liste (über die Programmverbindung)."""
    return sb.benutzer_liste(db.con.v.con)


# ------------------------------------------------------------------------------------------------ Ablage (S3)
def ablage_speichern(db, pfad):
    """Verwalter: Pfad der Ablage am Server für alle Arbeitsplätze eintragen (leer = keine). Wird protokolliert.
    Ergebnis: (Pfad oder None, erreichbar von diesem Arbeitsplatz aus)."""
    from pathlib import Path

    from . import austausch
    s = _s(db)
    if s is None or not s.verwalter:
        raise sb.ServerFehler("Die Ablage am Server trägt nur ein Verwalter (Administrator) ein.")
    p = str(pfad or "").strip()
    with db.con:
        sb.ablage_setzen(db.con, p, db)
    protokollieren(db, "ablage", f"Ablage am Server: {p or '(keine)'}")
    if not p:
        return None, False
    w = austausch.weg(Path(p))
    return w.pfad, w.erreichbar()
