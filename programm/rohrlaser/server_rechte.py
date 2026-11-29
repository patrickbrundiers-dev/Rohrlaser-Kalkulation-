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
