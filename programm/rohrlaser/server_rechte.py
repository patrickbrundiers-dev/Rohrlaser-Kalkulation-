"""Zugangssystem Paket E Teil 2: Rechtegruppen am zentralen Server (Serverbetrieb). Ohne Qt.

Am Server entscheidet der Server: Jedes Einzelrecht, das Stammdaten, Rechte-Einstellungen oder das Löschen von
Angeboten erlaubt, ist dort eine Gruppenrolle rohrlaser_r_<recht> (z. B. rohrlaser_r_stamm_material). Trigger an den
Tabellen prüfen bei jedem Einfügen, Ändern und Löschen, ob der angemeldete Login (session_user, bleibt auch nach
SET ROLE rohrlaser_app gleich) Mitglied der Gruppe ist; sonst lehnt der Server ab (Fehler 42501). So hilft weder eine
veränderte Programmdatei noch eine eigene Verbindung mit dem Login des Mitarbeiters.

- Geprüft werden nur Logins der Mitarbeiter (rl_…). Der Server-Dienst und die Einrichtung (Verwalter-Login des
  Server-Rechners) schreiben im Namen des Systems.
- Gruppen vergibt nur die Serverfunktion rl_rechte_pflegen (SECURITY DEFINER, nur Verwalter): Sie nimmt nur bekannte
  Gruppen, ändert nie die eigenen Gruppen und gibt nur Gruppen weiter, die der Verwalter selbst hat (keine
  Rechte-Ausweitung).
- Übergang: Wird eine Gruppe neu angelegt, bekommen sie alle Logins, die heute bearbeiten dürfen (gleiches Verhalten
  wie vorher). Danach gleicht das Programm die Gruppen beim Speichern eines Benutzers aus seinen Einzelrechten ab
  (gruppen_setzen, aufgerufen von server_mehrplatz.benutzer_server).
- Fehlt eine Gruppe am Server (älterer Server), lassen die Trigger alles durch wie bisher.
"""
from . import server_betrieb as sb
from . import zugang_rechte as ZR

PRAEFIX = "rohrlaser_r_"            # nicht rl_: das sind die Logins der Mitarbeiter (server_betrieb.LOGIN_PRAEFIX)
FUNKTION_PRUEFEN = "rl_recht_pruefen"
FUNKTION_EINSTELLUNG = "rl_recht_einstellung"
FUNKTION_PFLEGEN = "rl_rechte_pflegen"
FUNKTION_DDL = "rl_ddl_schutz"         # Ereignis-Trigger: Struktur ändern nur Verwalter (Systemaudit 29.11., SA-01)
FUNKTION_SYSTEM = "rl_system_schutz"   # Systemtabellen und Protokolle (Systemaudit 03.12.2026, SYS-001)
FUNKTION_POSITIONEN = "rl_positionen_schutz"   # Positionen mehrerer Angebote löschen (C-2026-008 C8-17)
FUNKTION_LOESCHPROTOKOLL = "rl_loeschprotokoll"   # jedes gelöschte Angebot ins Serverprotokoll (Lückenplan L05)
LOESCHGRUND = "rohrlaser.loeschgrund"   # setzt das Programm vor dem Löschen (loeschgrund_setzen); fehlt = am Programm vorbei
P_GELOESCHT = "geloescht"               # Art im Serverprotokoll
OHNE_PROGRAMM = "ohne Programm, direkt in der Datenbank"
# Systemaudit A-2026-008 (SYS-001): Diese Tabellen schreibt ein Mitarbeiter-Login (rl_…, kein Verwalter) nie direkt
# um. „gesperrt“: kein Schreiben (Pflichtversion, Schema, Ablage stehen hier; nur Verwalter und der Server selbst);
# „anfuegen“: nur neue Zeilen, kein Ändern oder Löschen (Nummernregister, Protokolle). Ein dritter Wert erlaubt das
# Löschen der ältesten Zeilen über so vielen neueren (Aufräumen beim Start, zugang_daten.aufraeumen).
SYSTEM_TABELLEN = (("server_info", "gesperrt", 0), ("server_nummern", "anfuegen", 0),
                   ("server_protokoll", "anfuegen", 0), ("zg_protokoll", "anfuegen", 200_000))
ANGEBOT_LOESCHEN = "angebot.loeschen"


def gruppe(recht):
    return PRAEFIX + recht.replace(".", "_")


def tabellen_rechte():
    """{Tabelle: Recht} der am Server geschützten Stammdatentabellen (wie zugang_rechte.TABELLEN)."""
    return {t: r for t, r in ZR.TABELLEN.items() if r}


def rechte():
    """Alle Rechte mit eigener Gruppe am Server."""
    return tuple(sorted(set(tabellen_rechte().values()) | set(ZR.RECHTE_EINSTELLUNGEN.values()) | {ANGEBOT_LOESCHEN}))


def gruppen():
    return tuple(gruppe(r) for r in rechte())


def gruppen_fuer(einzelrechte):
    """Gruppen am Server zu einer Menge Einzelrechte."""
    return tuple(sorted(gruppe(r) for r in rechte() if r in set(einzelrechte or ())))


# ------------------------------------------------------------------------------------------------ SQL
def _pruefen_sql():
    return f"""
CREATE OR REPLACE FUNCTION public.{FUNKTION_PRUEFEN}() RETURNS trigger LANGUAGE plpgsql AS $f$
BEGIN
  IF left(session_user, {len(sb.LOGIN_PRAEFIX)}) <> '{sb.LOGIN_PRAEFIX}' THEN RETURN NULL; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = TG_ARGV[0]) THEN RETURN NULL; END IF;
  IF pg_has_role(session_user, TG_ARGV[0], 'MEMBER') THEN RETURN NULL; END IF;
  RAISE EXCEPTION 'Keine Berechtigung am Server: %', TG_ARGV[1] USING ERRCODE = '42501';
END $f$"""


def _einstellung_sql():
    from . import zugang_berechtigung as B
    faelle = "\n".join(f"    WHEN '{n}' THEN '{gruppe(r)}'" for n, r in sorted(ZR.RECHTE_EINSTELLUNGEN.items()))
    titel = "\n".join(f"    WHEN '{gruppe(r)}' THEN '{B.RECHT[r].titel}'" for r in sorted(set(
        ZR.RECHTE_EINSTELLUNGEN.values())))
    return f"""
CREATE OR REPLACE FUNCTION public.{FUNKTION_EINSTELLUNG}() RETURNS trigger LANGUAGE plpgsql AS $f$
DECLARE
  n text := CASE WHEN TG_OP = 'DELETE' THEN OLD.name ELSE NEW.name END;
  g text;
BEGIN
  IF left(session_user, {len(sb.LOGIN_PRAEFIX)}) = '{sb.LOGIN_PRAEFIX}' THEN
    g := CASE n
{faelle}
    ELSE NULL END;
    IF g IS NOT NULL AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname = g)
       AND NOT pg_has_role(session_user, g, 'MEMBER') THEN
      RAISE EXCEPTION 'Keine Berechtigung am Server: %', CASE g
{titel}
      ELSE g END USING ERRCODE = '42501';
    END IF;
  END IF;
  IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
  RETURN NEW;
END $f$"""


def _pflegen_sql():
    return f"""
CREATE OR REPLACE FUNCTION public.{FUNKTION_PFLEGEN}(p_kuerzel text, p_gruppen text[])
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $f$
DECLARE
  login text := '{sb.LOGIN_PRAEFIX}' || lower(p_kuerzel);
  g text;
  bekannt text[] := ARRAY[{", ".join(f"'{g}'" for g in gruppen())}];
  ist_super boolean := (SELECT rolsuper FROM pg_roles WHERE rolname = session_user);
BEGIN
  IF NOT pg_has_role(session_user, '{sb.ROLLE_VERWALTER}', 'MEMBER') THEN
    RAISE EXCEPTION 'Nur ein Verwalter darf Rechte am Server vergeben.' USING ERRCODE = '42501';
  END IF;
  IF p_kuerzel IS NULL OR p_kuerzel !~ '^[A-Za-z0-9]{{1,10}}$' THEN
    RAISE EXCEPTION 'Ungültiges Kürzel: %', p_kuerzel USING ERRCODE = '22023';
  END IF;
  IF login = session_user THEN
    RAISE EXCEPTION 'Die eigenen Rechte am Server ändert ein anderer Verwalter.' USING ERRCODE = '42501';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = login) THEN
    RAISE EXCEPTION 'Benutzer % gibt es am Server nicht.', p_kuerzel USING ERRCODE = '22023';
  END IF;
  FOREACH g IN ARRAY coalesce(p_gruppen, ARRAY[]::text[]) LOOP
    IF NOT g = ANY(bekannt) OR NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = g) THEN
      RAISE EXCEPTION 'Unbekannte Rechtegruppe: %', g USING ERRCODE = '22023';
    END IF;
    IF NOT ist_super AND NOT pg_has_role(session_user, g, 'MEMBER') THEN
      RAISE EXCEPTION 'Ein Recht, das man selbst nicht hat, kann man nicht weitergeben (%).', g
        USING ERRCODE = '42501';
    END IF;
  END LOOP;
  FOREACH g IN ARRAY bekannt LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = g) THEN CONTINUE; END IF;
    IF g = ANY(coalesce(p_gruppen, ARRAY[]::text[])) THEN
      IF NOT pg_has_role(login, g, 'MEMBER') THEN
        EXECUTE format('GRANT %I TO %I', g, login);
      END IF;
    ELSE
      PERFORM 1 FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.roleid JOIN pg_roles u ON u.oid = m.member
        WHERE r.rolname = g AND u.rolname = login;
      IF FOUND THEN
        EXECUTE format('REVOKE %I FROM %I', g, login);
      END IF;
    END IF;
  END LOOP;
  RETURN login;
END $f$"""


# ------------------------------------------------------------------------------------------------ Einrichten
def verwalter_einrichten(con):
    """Gruppen und Serverfunktion (als Server-Verwalter/Superuser; aus server_betrieb.rollen_einrichten). Neue
    Gruppen bekommen alle Logins, die heute bearbeiten dürfen (Übergang ohne Rechteverlust). Ergebnis: neue Gruppen."""
    neu = []
    for g in gruppen():
        if not con.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (g,)).fetchone():
            con.execute(f'CREATE ROLE "{g}" NOLOGIN')
            neu.append(g)
    if neu:
        logins = [z[0] for z in con.execute(
            "SELECT u.rolname FROM pg_roles u WHERE left(u.rolname, %s) = %s AND pg_has_role(u.rolname, %s, 'MEMBER')",
            (len(sb.LOGIN_PRAEFIX), sb.LOGIN_PRAEFIX, sb.ROLLE_APP)).fetchall()]
        for g in neu:
            for login in logins:
                con.execute(f'GRANT "{g}" TO "{login}"')
    con.execute(_pflegen_sql())
    con.execute(f"REVOKE ALL ON FUNCTION public.{FUNKTION_PFLEGEN}(text, text[]) FROM PUBLIC")
    con.execute(f'GRANT EXECUTE ON FUNCTION public.{FUNKTION_PFLEGEN}(text, text[]) TO "{sb.ROLLE_VERWALTER}"')
    ddl_schutz_einrichten(con)
    return neu


def _ddl_sql():
    return f"""
CREATE OR REPLACE FUNCTION public.{FUNKTION_DDL}() RETURNS event_trigger LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp AS $f$
BEGIN
  IF left(session_user, {len(sb.LOGIN_PRAEFIX)}) = '{sb.LOGIN_PRAEFIX}'
     AND NOT pg_has_role(session_user, '{sb.ROLLE_VERWALTER}', 'MEMBER') THEN
    RAISE EXCEPTION 'Keine Berechtigung am Server: Datenbankstruktur ändern (%) dürfen nur Verwalter.', tg_tag
      USING ERRCODE = '42501';
  END IF;
END $f$"""


def _system_sql():
    return f"""
CREATE OR REPLACE FUNCTION public.{FUNKTION_SYSTEM}() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp AS $f$
DECLARE
  behalten bigint := coalesce(nullif(TG_ARGV[1], '')::bigint, 0);
  hoechste bigint;
BEGIN
  IF left(session_user, {len(sb.LOGIN_PRAEFIX)}) <> '{sb.LOGIN_PRAEFIX}'
     OR pg_has_role(session_user, '{sb.ROLLE_VERWALTER}', 'MEMBER') THEN
    IF TG_LEVEL = 'STATEMENT' THEN RETURN NULL; END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
  END IF;
  IF TG_LEVEL = 'ROW' AND TG_ARGV[0] = 'anfuegen' THEN
    IF TG_OP = 'INSERT' THEN RETURN NEW; END IF;
    IF TG_OP = 'DELETE' AND behalten > 0 THEN
      EXECUTE format('SELECT max(id) FROM %I.%I', TG_TABLE_SCHEMA, TG_TABLE_NAME) INTO hoechste;
      IF OLD.id <= hoechste - behalten THEN RETURN OLD; END IF;
    END IF;
  END IF;
  RAISE EXCEPTION 'Keine Berechtigung am Server: % in % darf nur ein Verwalter.', TG_OP, TG_TABLE_NAME
    USING ERRCODE = '42501';
END $f$"""


def _positionen_sql():
    return f"""
CREATE OR REPLACE FUNCTION public.{FUNKTION_POSITIONEN}() RETURNS trigger LANGUAGE plpgsql
SET search_path = pg_catalog, public, pg_temp AS $f$
DECLARE
  g text := '{gruppe(ANGEBOT_LOESCHEN)}';
  n bigint;
BEGIN
  IF left(session_user, {len(sb.LOGIN_PRAEFIX)}) <> '{sb.LOGIN_PRAEFIX}' THEN RETURN NULL; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = g) OR pg_has_role(session_user, g, 'MEMBER') THEN
    RETURN NULL;
  END IF;
  SELECT count(DISTINCT angebot_id) INTO n FROM weg;
  IF n > 1 THEN
    RAISE EXCEPTION 'Keine Berechtigung am Server: Positionen mehrerer Angebote auf einmal löschen (% Angebote) '
      'darf nur, wer Angebote löschen darf.', n USING ERRCODE = '42501';
  END IF;
  RETURN NULL;
END $f$"""


def _loeschprotokoll_sql():
    return f"""
CREATE OR REPLACE FUNCTION public.{FUNKTION_LOESCHPROTOKOLL}() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp AS $f$
DECLARE
  n bigint;
  liste text;
  wer text := session_user;
  grund text := coalesce(nullif(current_setting('{LOESCHGRUND}', true), ''), '{OHNE_PROGRAMM}');
BEGIN
  IF TG_OP = 'TRUNCATE' THEN
    EXECUTE format('SELECT count(*) FROM %I.%I', TG_TABLE_SCHEMA, TG_TABLE_NAME) INTO n;
    liste := 'alle (TRUNCATE)';
  ELSE
    SELECT count(*) INTO n FROM weg;
    SELECT string_agg(coalesce(nullif(nummer, ''), 'ID ' || id::text), ', ') INTO liste
      FROM (SELECT id, nummer FROM weg ORDER BY id LIMIT 20) x;
    IF n > 20 THEN liste := liste || ' …'; END IF;
  END IF;
  IF n = 0 THEN RETURN NULL; END IF;
  IF left(wer, {len(sb.LOGIN_PRAEFIX)}) = '{sb.LOGIN_PRAEFIX}' THEN wer := upper(substr(wer, {len(sb.LOGIN_PRAEFIX) + 1})); END IF;
  EXECUTE format('INSERT INTO %I.server_protokoll (kuerzel, platz, art, objekt, text) VALUES ($1, $2, $3, $4, $5)',
                 TG_TABLE_SCHEMA)
    USING wer, coalesce(host(inet_client_addr()), 'Server'), '{P_GELOESCHT}', left(liste, 500),
          format('%s Angebot(e) gelöscht: %s (%s)', n, liste, grund);
  RETURN NULL;
END $f$"""


def loeschprotokoll_einrichten(con):
    """Lückenplan 17.12.2026, L05 (Paket 6): jedes Löschen von Angeboten am Server landet im Serverprotokoll (wer,
    von welcher Adresse, welche Nummern, Grund). Das Programm nennt vor dem Löschen den Grund (loeschgrund_setzen);
    fehlt er, steht „ohne Programm, direkt in der Datenbank“ im Protokoll. Statement-Trigger mit den gelöschten Zeilen,
    ALWAYS (auch bei session_replication_role = replica); TRUNCATE wird vorher gezählt. SECURITY DEFINER: der
    Eintrag gelingt auch ohne eigenes Schreibrecht am Protokoll. Als rohrlaser_app, mehrfach aufrufbar; ohne Tabellen
    angebote oder server_protokoll nichts. Ergebnis: True, wenn eingerichtet."""
    da = {z[0] for z in con.execute("SELECT table_name FROM information_schema.tables "
                                    "WHERE table_schema = current_schema()").fetchall()}
    if not {"angebote", "server_protokoll"} <= da:
        return False
    con.execute(_loeschprotokoll_sql())
    for name, sql in (
            ("rl_loeschprotokoll", f"AFTER DELETE ON angebote REFERENCING OLD TABLE AS weg FOR EACH STATEMENT "
                                   f"EXECUTE FUNCTION public.{FUNKTION_LOESCHPROTOKOLL}()"),
            ("rl_loeschprotokoll_leeren", f"BEFORE TRUNCATE ON angebote FOR EACH STATEMENT "
                                          f"EXECUTE FUNCTION public.{FUNKTION_LOESCHPROTOKOLL}()")):
        con.execute(f"DROP TRIGGER IF EXISTS {name} ON angebote")
        con.execute(f"CREATE TRIGGER {name} {sql}")
        con.execute(f"ALTER TABLE angebote ENABLE ALWAYS TRIGGER {name}")
    return True


def loeschgrund_setzen(con, grund):
    """Grund für das folgende Löschen in dieser Transaktion (nur PostgreSQL; das Löschprotokoll liest ihn)."""
    if getattr(con, "art", "") == "postgres":
        con.execute("SELECT set_config(?, ?, true)", (LOESCHGRUND, grund))


def positionen_schutz_einrichten(con):
    """C-2026-008 C8-17 (Rest von SYS-001, Korrekturpunkt 3): Ein Mitarbeiter mit Recht „Bearbeiten“ ohne Recht
    „Angebote löschen“ konnte mit eigener Verbindung am Programm vorbei alle Positionen löschen (DELETE FROM
    positionen, TRUNCATE positionen). Das Programm löscht Positionen immer nur eines Angebots je Befehl (Fenster) oder
    mit dem Angebot (dafür braucht es das Recht ohnehin). Daher: TRUNCATE nur mit dem Recht; ein DELETE, das
    Positionen mehrerer Angebote trifft, ebenso (Statement-Trigger mit den gelöschten Zeilen). Als rohrlaser_app
    (Eigentümer), mehrfach aufrufbar; ohne Tabelle positionen nichts. Ergebnis: True, wenn eingerichtet.
    Ändern fremder Angebote und Löschen Angebot für Angebot bleiben möglich (normales Bearbeiten braucht das
    Schreibrecht): eine vollständige Lösung ist Architektur (Schreiben nur über Serverfunktionen, Konzept)."""
    from . import zugang_berechtigung as B
    if not con.execute("SELECT 1 FROM information_schema.tables WHERE table_schema = current_schema() "
                       "AND table_name = 'positionen'").fetchone():
        return False
    con.execute(_pruefen_sql())
    con.execute(_positionen_sql())
    titel = B.RECHT[ANGEBOT_LOESCHEN].titel.replace("'", "")
    for name, sql in (
            ("rl_recht", f"BEFORE TRUNCATE ON positionen FOR EACH STATEMENT EXECUTE FUNCTION "
                         f"public.{FUNKTION_PRUEFEN}('{gruppe(ANGEBOT_LOESCHEN)}', '{titel}')"),
            ("rl_positionen_loeschen", f"AFTER DELETE ON positionen REFERENCING OLD TABLE AS weg FOR EACH STATEMENT "
                                       f"EXECUTE FUNCTION public.{FUNKTION_POSITIONEN}()")):
        con.execute(f"DROP TRIGGER IF EXISTS {name} ON positionen")
        con.execute(f"CREATE TRIGGER {name} {sql}")
        con.execute(f"ALTER TABLE positionen ENABLE ALWAYS TRIGGER {name}")
    return True


def system_schutz_einrichten(con):
    """Systemaudit 03.12.2026 (SYS-001): Mitarbeiter-Logins arbeiten als rohrlaser_app (Eigentümer aller Tabellen)
    und konnten mit eigener Verbindung die Pflichtversion in server_info umstellen, das Nummernregister leeren und
    Server- und Sicherheitsprotokoll löschen. Trigger (ALWAYS, Struktur ändern dürfen sie nicht: rl_ddl_schutz)
    lassen für sie nur noch zu, was das Programm selbst tut (SYSTEM_TABELLEN). Als rohrlaser_app oder Verwalter,
    mehrfach aufrufbar; fehlende Tabellen werden übersprungen. Ergebnis: Anzahl geschützter Tabellen."""
    con.execute(_system_sql())
    da = {z[0] for z in con.execute("SELECT table_name FROM information_schema.tables "
                                    "WHERE table_schema = current_schema()").fetchall()}
    n = 0
    for t, art, behalten in SYSTEM_TABELLEN:
        if t not in da:
            continue
        for name, wann in (("rl_system", "INSERT OR UPDATE OR DELETE ON \"{t}\" FOR EACH ROW"),
                           ("rl_system_leeren", "TRUNCATE ON \"{t}\" FOR EACH STATEMENT")):
            con.execute(f'DROP TRIGGER IF EXISTS {name} ON "{t}"')
            con.execute(f"CREATE TRIGGER {name} BEFORE {wann.format(t=t)} EXECUTE FUNCTION "
                        f"public.{FUNKTION_SYSTEM}('{art}', '{behalten}')")
            con.execute(f'ALTER TABLE "{t}" ENABLE ALWAYS TRIGGER {name}')
        n += 1
    return n


def ddl_schutz_einrichten(con):
    """Systemaudit 29.11.2026 (SA-01): Mitarbeiter arbeiten als rohrlaser_app, dem Eigentümer der Tabellen. Als
    Eigentümer könnten sie mit eigener Verbindung die Rechte-Trigger abschalten oder löschen (ALTER TABLE … DISABLE
    TRIGGER), Tabellen löschen oder eigene Trigger und Funktionen anlegen. Ein Ereignis-Trigger (nur der Superuser
    kann ihn anlegen oder abschalten) lehnt deshalb jede Strukturänderung von Logins rl_… ab, die nicht Verwalter
    sind. Das Programm ändert die Struktur nur bei der Datenpflege, und die macht ein Verwalter. Als Superuser."""
    con.execute(_ddl_sql())
    con.execute(f"REVOKE ALL ON FUNCTION public.{FUNKTION_DDL}() FROM PUBLIC")
    if not con.execute("SELECT 1 FROM pg_event_trigger WHERE evtname = %s", (FUNKTION_DDL,)).fetchone():
        con.execute(f"CREATE EVENT TRIGGER {FUNKTION_DDL} ON ddl_command_start EXECUTE FUNCTION public.{FUNKTION_DDL}()")
    con.execute(f"ALTER EVENT TRIGGER {FUNKTION_DDL} ENABLE ALWAYS")


def alle_vergeben(con, login):
    """Alle vorhandenen Rechtegruppen an einen Login (neuer Bearbeiter/Verwalter, als Verwalter)."""
    for (g,) in con.execute("SELECT rolname FROM pg_roles WHERE left(rolname, %s) = %s",
                            (len(PRAEFIX), PRAEFIX)).fetchall():
        con.execute(f'GRANT "{g}" TO "{login}"')


def tabellen_einrichten(con):
    """Trigger an den geschützten Tabellen (als rohrlaser_app, Eigentümer der Tabellen; aus
    server_mehrplatz.einrichten). Tabellen, die es am Server nicht gibt, werden übersprungen. Mehrfach aufrufbar."""
    from . import zugang_berechtigung as B
    con.execute(_pruefen_sql())
    con.execute(_einstellung_sql())
    da = {z[0] for z in con.execute("SELECT table_name FROM information_schema.tables "
                                    "WHERE table_schema = current_schema()").fetchall()}
    ziele = [(t, r, "INSERT OR UPDATE OR DELETE OR TRUNCATE") for t, r in sorted(tabellen_rechte().items())]
    ziele.append(("angebote", ANGEBOT_LOESCHEN, "DELETE OR TRUNCATE"))
    n = 0
    for t, r, art in ziele:
        if t not in da:
            continue
        titel = B.RECHT[r].titel.replace("'", "")
        con.execute(f'DROP TRIGGER IF EXISTS rl_recht ON "{t}"')
        con.execute(f'CREATE TRIGGER rl_recht BEFORE {art} ON "{t}" FOR EACH STATEMENT EXECUTE FUNCTION '
                    f"public.{FUNKTION_PRUEFEN}('{gruppe(r)}', '{titel}')")
        # ALWAYS: greift auch bei session_replication_role = replica (das darf rohrlaser_app für die Datenübernahme
        # setzen; sonst schaltete ein Mitarbeiter damit die Prüfung ab, Systemaudit 29.11. SA-01)
        con.execute(f'ALTER TABLE "{t}" ENABLE ALWAYS TRIGGER rl_recht')
        n += 1
    if "einstellungen" in da:
        con.execute('DROP TRIGGER IF EXISTS rl_recht ON "einstellungen"')
        con.execute('CREATE TRIGGER rl_recht BEFORE INSERT OR UPDATE OR DELETE ON "einstellungen" FOR EACH ROW '
                    f"EXECUTE FUNCTION public.{FUNKTION_EINSTELLUNG}()")
        con.execute('ALTER TABLE "einstellungen" ENABLE ALWAYS TRIGGER rl_recht')
        n += 1
    n += positionen_schutz_einrichten(con)
    system_schutz_einrichten(con)
    loeschprotokoll_einrichten(con)
    return n


# ------------------------------------------------------------------------------------------------ Programm
def einzelrechte(db, kuerzel):
    """Einzelrechte eines Benutzers wie im Programm (Konto aus benutzer_rollen). Solange niemand Rollen hat, darf
    jeder Bearbeiter alles wie bisher."""
    from . import rollen
    from . import zugang_berechtigung as B
    from . import zugang_daten as D
    if not rollen.aktiv(db):
        return frozenset(B.NAMEN)
    k = D.konten(db).get(str(kuerzel).upper())
    if not k:
        return frozenset()
    return B.wirksame_rechte(k["rollen"], k["plus"], k["minus"])


def gruppen_setzen(db, kuerzel, einzel=None):
    """Gruppen eines Logins am Server an seine Einzelrechte angleichen (Verwalter). Ergebnis: Fehlertext oder ''."""
    import psycopg

    from . import server_mehrplatz as SM
    g = list(gruppen_fuer(einzelrechte(db, kuerzel) if einzel is None else einzel))
    try:
        with SM._als_verwalter(db) as roh:
            roh.execute(f"SELECT public.{FUNKTION_PFLEGEN}(%s, %s)", (str(kuerzel), g))
    except sb.ServerFehler as e:
        return str(e)
    except psycopg.Error as e:
        return (getattr(getattr(e, "diag", None), "message_primary", None) or str(e)).splitlines()[0]
    return ""


def gruppen_lesen(con, kuerzel):
    """Gruppen eines Logins am Server (psycopg-Verbindung)."""
    login = sb.login_name(kuerzel)
    return sorted(z[0] for z in con.execute(
        "SELECT r.rolname FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.roleid JOIN pg_roles u "
        "ON u.oid = m.member WHERE u.rolname = %s AND left(r.rolname, %s) = %s",
        (login, len(PRAEFIX), PRAEFIX)).fetchall())
