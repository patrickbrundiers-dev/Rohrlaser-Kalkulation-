"""Server-Kern im Dauerbetrieb (Serverversion professionell ausbauen, Paket A, Patrick 29.11.2026). Ohne Qt.

Was hier liegt, läuft auf dem Server-Rechner, meist im Server-Dienst (Befehl „--server dienst-laufen“, eine Runde alle
paar Sekunden) und beim Start des Servers:

1. Datenbank als Windows-Dienst (``--server dienst``): PostgreSQL wird mit ``pg_ctl register`` als Dienst
   DIENST_NAME eingetragen (Starttyp automatisch, Konto NetworkService) und Windows startet ihn nach einem Absturz
   neu (``sc failure``: nach 5 s, 30 s, 60 s). Starten und Stoppen des Servers gehen dann über den Dienst.
2. Lebenszeichen mit Systemwerten (Tabelle ZUSTAND): CPU, Arbeitsspeicher, Platz im Server-Ordner, Laufzeit des
   Rechners und des Dienstes. Die Serververwaltung liest sie an jedem Arbeitsplatz; dafür braucht es keinen
   zweiten offenen Port.
3. Zugang nur aus dem Firmennetz: der Abschnitt HBA_ANFANG…HBA_ENDE in pg_hba.conf wird aus der Einstellung
   NETZ_DATEI (Vorgabe „samenet“ = die Netze der Netzwerkkarten des Server-Rechners) und den aktiven Sperren
   geschrieben. Der Verwalter (Superuser) darf sich nur am Server-Rechner selbst anmelden.
4. Anmeldeschutz am Server: fehlgeschlagene Anmeldungen stehen im Protokoll von PostgreSQL. Der Dienst liest sie
   mit und sperrt nach FEHL_GRENZE Fehlversuchen in FENSTER_S Sekunden das Kürzel, nach ADRESSE_GRENZE die
   Absenderadresse (60 s, bei Wiederholung doppelt so lange, höchstens 60 min). Gesperrt wird in pg_hba.conf
   (reject): so prüft der Server das Passwort gar nicht erst und verrät auch kein richtiges. Die Anmeldung am
   Server-Rechner selbst (127.0.0.1) wird nie gesperrt. Zusätzlich verzögert auth_delay jede fehlgeschlagene
   Anmeldung (wenn die Programmbibliothek im Paket ist).
5. Sitzungen am Server: Verwalter sehen alle Verbindungen der Mitarbeiter (rl_sitzungen) und können einen
   Mitarbeiter gezielt abmelden (rl_sitzung_beenden): seine Verbindungen werden getrennt, sein Programm meldet die
   Abmeldung beim nächsten Puls und schließt sich.
"""
import contextlib
import ipaddress
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path

ZUSTAND = "server_zustand"          # rechner, zeit, werte (JSON): Lebenszeichen mit Systemwerten
SCHUTZ = "server_anmeldeschutz"     # art (kuerzel/adresse), wert, fehl, erster, gesperrt_bis, sperren, zuletzt
ABMELDEN = "server_abmelden"        # kuerzel, zeit, von, grund: vom Verwalter abgemeldet
# Eigentümer von rl_sitzung_beenden (Systemaudit 29.11., SA-02): darf Verbindungen trennen und in ABMELDEN schreiben,
# ist aber kein Superuser. So läuft ein Trigger auf ABMELDEN nie mit Superuser-Rechten.
ROLLE_DIENST = "rohrlaser_dienst"
AUFTRAEGE = "server_dienst_auftraege"   # Aufträge der Serververwaltung an den Dienst (z. B. jetzt sichern)
SICHERUNGEN_INFO = "sicherungen_liste"  # Schlüssel in server_info: Liste der Sicherungen (JSON) für die Verwaltung
A_SICHERN = "sichern"
AUFTRAG_ARTEN = (A_SICHERN,)
NETZ_DATEI = "server_netz.json"     # im Server-Ordner: {"netze": ["samenet"]}
NETZ_VORGABE = ("samenet",)
NETZ_WORTE = {"samenet", "samehost"}
HBA_ANFANG = "# >>> Rohrlaser-Kalkulation: Zugang aus dem Netz (schreibt das Programm, bitte nicht von Hand ändern)"
HBA_ENDE = "# <<< Rohrlaser-Kalkulation"
HBA_ALT = ("# Rohrlaser-Kalkulation: Arbeitsplätze im Netz nur mit TLS und Passwort",
           "hostssl all all 0.0.0.0/0 scram-sha-256", "hostssl all all ::/0 scram-sha-256")
LOG_ORDNER = "log"                  # im Datenordner pg/ (logging_collector)
FEHL_GRENZE = 5
ADRESSE_GRENZE = 20
FENSTER_S = 15 * 60
SPERRE_S = 60
SPERRE_MAX_S = 60 * 60
WIEDERHOLUNG_S = 24 * 3600          # innerhalb dieser Zeit verdoppelt sich die Sperre
AUTH_DELAY_MS = 500
LEBENSZEICHEN_S = 30
DIENST_NAME = "Rohrlaser-Datenbank"
DIENST_KONTO = r"NT AUTHORITY\NetworkService"
DIENST_SID = "*S-1-5-20"            # NetworkService (icacls)
LOKAL = ("127.0.0.1", "::1")

# Protokoll von PostgreSQL: Prefix '%m [%p] %u@%d %a %h ' (pg_lokal.PROTOKOLL); %a kann Leerzeichen enthalten,
# daher steht die Adresse als letztes Wort vor FATAL.
_FEHL = re.compile(r'password authentication failed for user "([^"]+)"'
                   r'|Passwort-Authentifizierung f\S+r Benutzer »([^«]+)« fehlgeschlagen')
_VOR_FATAL = re.compile(r"(\S+)\s+(?:FATAL|SCHWER):")


class DienstFehler(RuntimeError):
    pass


def _jetzt():
    return time.time()


# ------------------------------------------------------------------------------------------------ Tabellen
EINRICHTEN_SPERRE = 73110             # pg_advisory_xact_lock: Tabellen des Dienstes nur von einem anlegen (auch Protokoll)


def einrichten_sperren(con):
    """Sperre EINRICHTEN_SPERRE bis zum Ende der Transaktion. Die Programmverbindung (KompatVerbindung) führt ein
    SELECT außerhalb einer Transaktion sofort aus (autocommit), die Sperre wäre dann gleich wieder frei; daher die
    Transaktion vorher ausdrücklich öffnen (der Aufrufer bestätigt sie mit with … / commit). Eine psycopg-Verbindung
    öffnet sie der Aufrufer (con.transaction())."""
    beginnen = getattr(con, "beginnen", None)
    if beginnen is not None:
        beginnen()
    con.execute(f"SELECT pg_advisory_xact_lock({EINRICHTEN_SPERRE})")


def einrichten(con):
    """Tabellen des Dienstes (als rohrlaser_app, mehrfach aufrufbar). Leser dürfen den Zustand sehen und die
    eigene Abmeldung lesen.

    Der Dienst und ein Verwalter (Update: vor_heben_sichern) können das gleichzeitig tun; zwei parallele CREATE TABLE
    IF NOT EXISTS derselben Tabelle scheitern in PostgreSQL mit UniqueViolation (pg_type_typname_nsp_index). Daher
    vorher die Sperre EINRICHTEN_SPERRE für die laufende Transaktion (Audit A-2026-010; CI-Fund 05.12.2026)."""
    from . import server_betrieb as sb
    einrichten_sperren(con)
    con.execute(f"CREATE TABLE IF NOT EXISTS {ZUSTAND} (rechner TEXT PRIMARY KEY, zeit TIMESTAMPTZ, werte TEXT)")
    con.execute(f"CREATE TABLE IF NOT EXISTS {SCHUTZ} (art TEXT NOT NULL, wert TEXT NOT NULL, fehl INTEGER "
                "NOT NULL DEFAULT 0, erster TIMESTAMPTZ, gesperrt_bis TIMESTAMPTZ, sperren INTEGER NOT NULL DEFAULT 0, "
                "zuletzt TIMESTAMPTZ, PRIMARY KEY (art, wert))")
    con.execute(f"CREATE TABLE IF NOT EXISTS {ABMELDEN} (id BIGSERIAL PRIMARY KEY, kuerzel TEXT NOT NULL, "
                "zeit TIMESTAMPTZ DEFAULT now(), von TEXT, grund TEXT)")
    con.execute(f"CREATE TABLE IF NOT EXISTS {AUFTRAEGE} (id BIGSERIAL PRIMARY KEY, art TEXT NOT NULL, "
                "args TEXT, zustand TEXT NOT NULL DEFAULT 'neu', ergebnis TEXT, wer TEXT, erstellt TIMESTAMPTZ "
                "DEFAULT now(), begonnen TIMESTAMPTZ, fertig TIMESTAMPTZ)")
    con.execute(f'GRANT SELECT ON {ZUSTAND}, {ABMELDEN} TO "{sb.ROLLE_LESEN}"')
    from . import server_mehrplatz
    server_mehrplatz.protokoll_tabelle(con)


# Sitzungen (Superuser legt an; rl_sitzungen liest nur den Katalog, rl_sitzung_beenden gehört rohrlaser_dienst); nur
# Verwalter (Mitglied rohrlaser_verwalter) dürfen sie benutzen. search_path fest: SECURITY DEFINER.
_SITZUNGEN_SQL = """
CREATE OR REPLACE FUNCTION public.rl_sitzungen()
RETURNS TABLE(prozess integer, login text, adresse text, programm text, seit timestamptz, zustand text,
              aktiv timestamptz)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $f$
BEGIN
  IF NOT pg_has_role(session_user, '{verwalter}', 'MEMBER') THEN
    RAISE EXCEPTION 'Nur Verwalter dürfen die Sitzungen sehen.' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY SELECT a.pid, a.usename::text, host(a.client_addr), a.application_name::text, a.backend_start,
                      a.state::text, a.state_change
               FROM pg_stat_activity a
               WHERE a.datname = current_database() AND a.usename LIKE 'rl\\_%'
               ORDER BY a.usename, a.backend_start;
END $f$;
REVOKE ALL ON FUNCTION public.rl_sitzungen() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.rl_sitzungen() TO "{app}", "{lesen}";

CREATE OR REPLACE FUNCTION public.rl_sitzung_beenden(p_login text, p_grund text)
RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $f$
DECLARE n integer := 0; r record;
BEGIN
  IF NOT pg_has_role(session_user, '{verwalter}', 'MEMBER') THEN
    RAISE EXCEPTION 'Nur Verwalter dürfen Mitarbeiter abmelden.' USING ERRCODE = '42501';
  END IF;
  IF p_login IS NULL OR p_login NOT LIKE 'rl\\_%' THEN
    RAISE EXCEPTION 'Nur Mitarbeiter-Zugänge (rl_…) lassen sich abmelden.' USING ERRCODE = '22023';
  END IF;
  INSERT INTO public.{abmelden} (kuerzel, von, grund) VALUES (substr(p_login, 4), session_user::text,
                                                             coalesce(p_grund, ''));
  FOR r IN SELECT pid FROM pg_stat_activity WHERE usename = p_login AND pid <> pg_backend_pid() LOOP
    IF pg_terminate_backend(r.pid) THEN n := n + 1; END IF;
  END LOOP;
  RETURN n;
END $f$;
ALTER FUNCTION public.rl_sitzung_beenden(text, text) OWNER TO "{dienst}";
REVOKE ALL ON FUNCTION public.rl_sitzung_beenden(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.rl_sitzung_beenden(text, text) TO "{app}", "{lesen}";
"""


def verwalter_einrichten(con):
    """Serverfunktionen für Sitzungen (als Superuser, Datenbank rohrlaser; nach einrichten() der Tabellen)."""
    from . import server_betrieb as sb
    con.execute(f'SET ROLE "{sb.ROLLE_APP}"')
    einrichten(con)
    con.execute("RESET ROLE")
    dienst_rolle_einrichten(con)
    con.execute(_SITZUNGEN_SQL.replace("{verwalter}", sb.ROLLE_VERWALTER).replace("{app}", sb.ROLLE_APP)
                .replace("{lesen}", sb.ROLLE_LESEN).replace("{abmelden}", ABMELDEN)
                .replace("{dienst}", ROLLE_DIENST))


def dienst_rolle_einrichten(con):
    """Rolle rohrlaser_dienst (NOLOGIN, kein Superuser) mit genau den Rechten für rl_sitzung_beenden: Verbindungen
    trennen (pg_signal_backend, nie die eines Superusers) und Abmeldungen eintragen. Als Superuser, mehrfach
    aufrufbar."""
    con.execute(f"""DO $d$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROLLE_DIENST}') THEN
    CREATE ROLE "{ROLLE_DIENST}" NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT;
  END IF;
END $d$""")
    con.execute(f'ALTER ROLE "{ROLLE_DIENST}" NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT NOBYPASSRLS')
    con.execute(f'GRANT pg_signal_backend TO "{ROLLE_DIENST}"')
    con.execute(f'GRANT USAGE ON SCHEMA public TO "{ROLLE_DIENST}"')
    con.execute(f'GRANT INSERT ON public.{ABMELDEN} TO "{ROLLE_DIENST}"')
    con.execute(f'GRANT USAGE ON SEQUENCE public.{ABMELDEN}_id_seq TO "{ROLLE_DIENST}"')


def _sql(db_oder_con):
    """(ausführen, platzhalter): Verbindung dieser Schicht (db.con, ?) oder psycopg (%s)."""
    con = getattr(db_oder_con, "con", db_oder_con)
    if hasattr(con, "cursor") and type(con).__module__.startswith("psycopg"):
        return con.execute, "%s"
    return con.execute, "?"


def sitzungen(db_oder_con):
    """Verbindungen der Mitarbeiter am Server (nur Verwalter): [dict(prozess, kuerzel, login, adresse, programm,
    seit, zustand, aktiv)]."""
    tun, _ = _sql(db_oder_con)
    zeilen = tun("SELECT prozess, login, adresse, programm, "
                 "to_char(seit AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI:SS'), zustand, "
                 "to_char(aktiv AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI:SS') "
                 "FROM public.rl_sitzungen()").fetchall()
    return [dict(prozess=z[0], login=z[1], kuerzel=(z[1] or "")[3:].upper(), adresse=z[2] or "lokal",
                 programm=z[3] or "", seit=z[4] or "", zustand=z[5] or "", aktiv=z[6] or "") for z in zeilen]


def abmelden_lassen(db_oder_con, kuerzel, grund=""):
    """Mitarbeiter am Server abmelden (nur Verwalter): Abmeldung vermerken, seine Verbindungen trennen. Ergebnis:
    Anzahl getrennter Verbindungen."""
    from . import server_betrieb as sb
    tun, p = _sql(db_oder_con)
    n = tun(f"SELECT public.rl_sitzung_beenden({p}, {p})", (sb.login_name(kuerzel), grund or "")).fetchone()[0]
    return int(n or 0)


def abmeldung_pruefen(db, ab):
    """Am Arbeitsplatz (Puls): hat ein Verwalter diesen Mitarbeiter nach dem Zeitpunkt ab (Serverzeit, Text) abgemeldet?
    Ergebnis: dict(zeit, von, grund) oder None."""
    s = db.server
    r = db.con.execute(f"SELECT to_char(zeit AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI:SS'), "
                       f"von, grund FROM {ABMELDEN} WHERE upper(kuerzel) = upper(?) AND zeit > ?::timestamptz "
                       "ORDER BY id DESC LIMIT 1", (s.kuerzel, ab)).fetchone()
    if r is None:
        return None
    return dict(zeit=r[0], von=(r[1] or "")[3:].upper() if (r[1] or "").startswith("rl_") else (r[1] or ""),
                grund=r[2] or "")


# ------------------------------------------------------------------------------------------------ Systemwerte
def _cpu_ticks():
    """(leerlauf, gesamt) in beliebigen Einheiten oder None."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        leer, kern, nutzer = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(leer), ctypes.byref(kern), ctypes.byref(nutzer)):
            return None
        wert = (lambda f: (f.dwHighDateTime << 32) | f.dwLowDateTime)
        return wert(leer), wert(kern) + wert(nutzer)          # Kernzeit enthält die Leerlaufzeit
    try:
        teile = Path("/proc/stat").read_text().splitlines()[0].split()[1:]
        zahlen = [int(x) for x in teile]
        return zahlen[3] + (zahlen[4] if len(zahlen) > 4 else 0), sum(zahlen)
    except (OSError, ValueError, IndexError):
        return None


def _speicher():
    """(belegt, gesamt) in Bytes oder (None, None)."""
    if os.name == "nt":
        import ctypes

        class _Status(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        st = _Status()
        st.dwLength = ctypes.sizeof(st)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return None, None
        return st.ullTotalPhys - st.ullAvailPhys, st.ullTotalPhys
    try:
        werte = {}
        for z in Path("/proc/meminfo").read_text().splitlines():
            k, _, v = z.partition(":")
            werte[k] = int(v.split()[0]) * 1024
        return werte["MemTotal"] - werte.get("MemAvailable", werte.get("MemFree", 0)), werte["MemTotal"]
    except (OSError, ValueError, KeyError):
        return None, None


def _laufzeit_s():
    if os.name == "nt":
        import ctypes
        f = ctypes.windll.kernel32.GetTickCount64
        f.restype = ctypes.c_ulonglong
        return int(f() / 1000)
    try:
        return int(float(Path("/proc/uptime").read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        return None


def systemwerte(ordner, vorher=None):
    """Systemwerte des Server-Rechners (ohne Fremdbibliothek): dict mit cpu (Prozent seit vorher, sonst None),
    ram_belegt/ram_gesamt, platte_frei/platte_gesamt (Laufwerk des Server-Ordners), laufzeit_s, kerne, system,
    rechner, cpu_ticks (für die nächste Messung)."""
    w = dict(rechner=socket.gethostname(), system=platform.platform(terse=True), kerne=os.cpu_count(),
             laufzeit_s=_laufzeit_s(), cpu=None)
    ticks = _cpu_ticks()
    w["cpu_ticks"] = ticks
    if ticks and vorher and vorher.get("cpu_ticks"):
        leer = ticks[0] - vorher["cpu_ticks"][0]
        gesamt = ticks[1] - vorher["cpu_ticks"][1]
        if gesamt > 0:
            w["cpu"] = round(max(0.0, min(100.0, 100.0 * (1 - leer / gesamt))), 1)
    w["ram_belegt"], w["ram_gesamt"] = _speicher()
    try:
        du = shutil.disk_usage(ordner)
        w["platte_frei"], w["platte_gesamt"] = du.free, du.total
    except OSError:
        w["platte_frei"] = w["platte_gesamt"] = None
    return w


def lebenszeichen(con, werte, dienst_seit=None, version=""):
    """Systemwerte in ZUSTAND schreiben (psycopg als rohrlaser_app)."""
    w = {k: v for k, v in werte.items() if k != "cpu_ticks"}
    w.update(dienst_seit=dienst_seit, version=version, netze=werte.get("netze"))
    con.execute(f"INSERT INTO {ZUSTAND} (rechner, zeit, werte) VALUES (%s, now(), %s) ON CONFLICT (rechner) "
                "DO UPDATE SET zeit = now(), werte = excluded.werte", (w["rechner"], json.dumps(w)))


def zustand(db_oder_con):
    """Zustand des Servers für die Verwaltung und „--server status“: dict(dienst (neuestes Lebenszeichen mit alter_s,
    oder None), datenbank_seit, datenbank_groesse, verbindungen, benutzer (aktive Kürzel), plaetze)."""
    tun, _ = _sql(db_oder_con)
    out = dict(dienst=None)
    r = tun(f"SELECT werte, EXTRACT(EPOCH FROM now() - zeit) FROM {ZUSTAND} ORDER BY zeit DESC LIMIT 1").fetchone()
    if r is not None:
        with contextlib.suppress(ValueError, TypeError):
            out["dienst"] = dict(json.loads(r[0]), alter_s=float(r[1]))
    r = tun("SELECT to_char(pg_postmaster_start_time() AT TIME ZONE current_setting('TimeZone'), "
            "'YYYY-MM-DD HH24:MI:SS'), EXTRACT(EPOCH FROM now() - pg_postmaster_start_time()), "
            "pg_database_size(current_database()), (SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database())").fetchone()
    out.update(datenbank_seit=r[0], datenbank_laufzeit_s=float(r[1]), datenbank_groesse=int(r[2]),
               verbindungen=int(r[3]))
    from . import server_mehrplatz as sm
    with contextlib.suppress(Exception):
        zeilen = tun(f"SELECT kuerzel, platz FROM {sm.ANWESEND} WHERE NOT coalesce(ende, false) AND "
                     f"zeit > now() - interval '{int(sm.ONLINE_S)} seconds'").fetchall()
        out["benutzer"] = sorted({z[0] for z in zeilen})
        out["plaetze"] = sorted({z[1] for z in zeilen})
    out.setdefault("benutzer", [])
    out.setdefault("plaetze", [])
    return out


def _groesse(n):
    if n is None:
        return "–"
    for einheit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or einheit == "TB":
            return f"{n:.0f} {einheit}" if einheit == "B" else f"{n:.1f} {einheit}".replace(".", ",")
        n /= 1024


def _dauer(s):
    if s is None:
        return "–"
    s = int(s)
    tage, rest = divmod(s, 86400)
    return (f"{tage} T " if tage else "") + f"{rest // 3600} h {rest % 3600 // 60} min"


def zustand_text(z):
    """Mehrzeiliger Text zum Ergebnis von zustand()."""
    zeilen = [f"Datenbank läuft seit {z['datenbank_seit']} ({_dauer(z['datenbank_laufzeit_s'])}), Größe "
              f"{_groesse(z['datenbank_groesse'])}, {z['verbindungen']} Verbindungen",
              f"Angemeldet: {len(z['benutzer'])} Benutzer ({', '.join(z['benutzer']) or '–'}) an "
              f"{len(z['plaetze'])} Arbeitsplätzen"]
    d = z.get("dienst")
    if d is None:
        zeilen.append("Server-Dienst: noch kein Lebenszeichen (läuft „Rohrlaser-Server Dienst“?)")
    else:
        alt = d.get("alter_s") or 0
        if netz_warnung(d):
            zeilen.append("WARNUNG: " + netz_warnung(d))
        zeilen.append(f"Server-Dienst {'läuft' if alt < 3 * LEBENSZEICHEN_S else 'ANTWORTET NICHT'} auf "
                      f"{d.get('rechner')} (Lebenszeichen vor {alt:.0f} s, Version {d.get('version') or '–'})")
        zeilen.append(f"Rechner: CPU {'–' if d.get('cpu') is None else str(d['cpu']).replace('.', ',') + ' %'}, "
                      f"RAM {_groesse(d.get('ram_belegt'))} von {_groesse(d.get('ram_gesamt'))}, Platte frei "
                      f"{_groesse(d.get('platte_frei'))} von {_groesse(d.get('platte_gesamt'))}, läuft seit "
                      f"{_dauer(d.get('laufzeit_s'))}")
    return "\n".join(zeilen)


# ------------------------------------------------------------------------------------------------ Netz (pg_hba)
def oeffentliche_adressen():
    """Öffentliche Adressen dieses Rechners (nur lokale Auflösung, kein Netzverkehr nach außen). Hat der Server eine,
    deckt „samenet“ bzw. „LocalSubnet“ auch dieses öffentliche Netz ab: die Verwaltung warnt dann (Audit 02.12.2026)."""
    from . import netzschutz
    try:                                    # IPv4 und IPv6 (samenet gilt für beide)
        ips = {str(i[4][0]).split("%", 1)[0] for i in socket.getaddrinfo(socket.gethostname(), None)}
    except OSError:
        return []
    return sorted(ip for ip in ips if not netzschutz.intern(ip))


def netz_warnung(d):
    """Warntext aus einem Lebenszeichen d, wenn „samenet“ freigegeben ist und der Server eine öffentliche Adresse hat
    (sonst ''): dann gäbe samenet auch dieses öffentliche Netz frei."""
    oeff = (d or {}).get("oeffentlich") or []
    if not oeff or not any(str(n).lower() in NETZ_WORTE for n in (d.get("netze") or [])):
        return ""
    return (f"Der Server-Rechner hat eine öffentliche Adresse ({', '.join(oeff)}). „samenet“ gibt dann auch dieses Netz "
            "frei: bitte das Firmennetz ausdrücklich eintragen (--server netz --netz 192.168.1.0/24).")


def netze_lesen(server):
    try:
        d = json.loads((Path(server.daten) / NETZ_DATEI).read_text(encoding="utf-8"))
        netze = [str(n).strip() for n in d.get("netze") or [] if str(n).strip()]
        return netze or list(NETZ_VORGABE)
    except (OSError, ValueError, AttributeError):
        return list(NETZ_VORGABE)


def netz_pruefen(netz):
    """Ein Eintrag für pg_hba.conf: samenet, samehost oder ein Netz im Firmennetz wie 192.168.1.0/24.
    Ergebnis: Liste der Einträge. ValueError bei Unsinn und bei Netzen außerhalb des Firmennetzes: „alle“
    (0.0.0.0/0) und öffentliche Netze gibt es nicht mehr (Audit 02.12.2026, keine Verbindung nach außen); ein
    Firmennetz mit öffentlichen Adressen trägt die IT in Netz-intern.txt ein (netzschutz)."""
    from . import netzschutz
    n = str(netz).strip()
    if n.lower() in ("alle", "all", "*"):
        raise ValueError("„alle“ würde Anmeldungen aus dem Internet zulassen. Nur Netze im Firmennetz, z. B. samenet "
                         "oder 192.168.1.0/24.")
    if n.lower() in NETZ_WORTE:
        return [n.lower()]
    if n.lower() == "localsubnet":          # Begriff der Windows-Firewall
        return ["samenet"]
    try:
        netz_ = ipaddress.ip_network(n, strict=False)
    except ValueError:
        raise ValueError(f"„{n}“ ist kein Netz (Beispiele: samenet, 192.168.1.0/24).") from None
    if not netzschutz.netz_intern(netz_):
        raise ValueError(f"{netz_} liegt außerhalb des Firmennetzes. Nur private Netze (10.x, 172.16-31.x, 192.168.x) "
                         "oder Netze aus Netz-intern.txt.")
    return [str(netz_)]


def netze_setzen(server, netze):
    """Freigegebene Netze speichern (geprüft). Ergebnis: Liste."""
    neu = []
    for n in netze or NETZ_VORGABE:
        for e in netz_pruefen(n):
            if e not in neu:
                neu.append(e)
    ziel = Path(server.daten) / NETZ_DATEI
    tmp = ziel.with_suffix(".neu")
    tmp.write_text(json.dumps(dict(netze=neu), indent=1), encoding="utf-8")
    os.replace(tmp, ziel)
    return neu


def hba_abschnitt(netze, verwalter, gesperrt=()):
    """Text des Abschnitts in pg_hba.conf. gesperrt: [(art, wert, bis)]; art 'kuerzel' (Login) oder 'adresse'."""
    z = [HBA_ANFANG]
    for v in sorted({v for v in verwalter if v}):
        z.append(f'hostssl all "{v}" all reject   # Verwalter nur am Server-Rechner selbst')
    for art, wert, bis in gesperrt:
        if art == "adresse":
            try:
                ip = ipaddress.ip_address(wert)
            except ValueError:
                continue
            if str(ip) in LOKAL:
                continue
            z.append(f"hostssl all all {ip}/{ip.max_prefixlen} reject   # Fehlversuche, gesperrt bis {bis}")
        elif art == "kuerzel" and re.fullmatch(r"rl_[a-z0-9_]+", wert or ""):
            z.append(f'hostssl all "{wert}" all reject   # Fehlversuche, gesperrt bis {bis}')
    for n in netze:
        try:
            eintraege = netz_pruefen(n)
        except ValueError:                  # z. B. altes „alle“ in server_netz.json: nie freigeben
            z.append(f"# nicht freigegeben (außerhalb des Firmennetzes oder ungültig): {str(n)[:60]!r}")
            continue
        for e in eintraege:
            z.append(f"hostssl all all {e} scram-sha-256")
    z.append(HBA_ENDE)
    return "\n".join(z) + "\n"


def hba_einsetzen(text, abschnitt):
    """Abschnitt in den Inhalt von pg_hba.conf einsetzen (ersetzt den alten Abschnitt und die Zeilen von S1)."""
    zeilen, drin = [], False
    for z in text.splitlines():
        s = z.strip()
        if s == HBA_ANFANG:
            drin = True
            continue
        if drin:
            if s == HBA_ENDE:
                drin = False
            continue
        if s in HBA_ALT:
            continue
        zeilen.append(z)
    while zeilen and not zeilen[-1].strip():
        zeilen.pop()
    return "\n".join(zeilen) + "\n\n" + abschnitt


def hba_schreiben(server, gesperrt=()):
    """pg_hba.conf des zentralen Servers auf Stand bringen. Ergebnis: True, wenn sich etwas geändert hat (dann
    muss der laufende Server die Datei neu lesen: pg_reload_conf)."""
    hba = Path(server.pg) / "pg_hba.conf"
    try:
        alt = hba.read_text(encoding="utf-8")
    except OSError:
        return False
    verwalter = [server._verwalter()[0]] if hasattr(server, "_verwalter") else []
    neu = hba_einsetzen(alt, hba_abschnitt(netze_lesen(server), verwalter, gesperrt))
    if neu == alt:
        return False
    tmp = hba.with_name(hba.name + ".neu")
    tmp.write_text(neu, encoding="utf-8")
    os.replace(tmp, hba)
    return True


# ------------------------------------------------------------------------------------------------ Konfiguration
def auth_delay_da(server):
    """Liegt die Bibliothek auth_delay bei den PostgreSQL-Programmen (lib/ neben bin/ oder pkglibdir)?"""
    return bibliothek_da(server, "auth_delay")


def bibliotheken(server):
    """Bibliotheken für shared_preload_libraries, soweit vorhanden: auth_delay (Anmeldeschutz) und seit S6
    pg_stat_statements (Reiter Leistung, Statistik bleibt im Server)."""
    return [b for b in ("auth_delay", "pg_stat_statements") if bibliothek_da(server, b)]


def bibliothek_da(server, name):
    """Liegt die Bibliothek name bei den PostgreSQL-Programmen (lib/ neben bin/ oder pkglibdir)?"""
    if getattr(server, "bin", None) is None:
        return False
    b = Path(server.bin)
    kandidaten = [b.parent / "lib", b.parent / "lib" / "postgresql"]
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        r = subprocess.run([str(b / ("pg_config.exe" if os.name == "nt" else "pg_config")), "--pkglibdir"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode == 0 and r.stdout.strip():
            kandidaten.insert(0, Path(r.stdout.strip()))
    return any((k / f"{name}{e}").is_file() for k in kandidaten for e in (".dll", ".so", ".dylib"))


def konfiguration(auth_delay=False, bibliotheken_=None):
    """Zeilen für postgresql.conf des zentralen Servers (Protokoll in Tagesdateien, Anmeldeschutz, Statistik der
    Abfragen). bibliotheken_: Liste für shared_preload_libraries (Vorgabe nach auth_delay)."""
    z = ("logging_collector = on\nlog_directory = 'log'\nlog_filename = 'postgresql-%a.log'\n"
         "log_rotation_age = 1d\nlog_rotation_size = 0\nlog_truncate_on_rotation = on\n")
    libs = list(bibliotheken_ if bibliotheken_ is not None else (["auth_delay"] if auth_delay else []))
    if libs:
        z += f"shared_preload_libraries = '{','.join(libs)}'\n"
    if "auth_delay" in libs:
        z += f"auth_delay.milliseconds = {AUTH_DELAY_MS}\n"
    if "pg_stat_statements" in libs:
        z += "pg_stat_statements.track = top\npg_stat_statements.max = 2000\n"
    return z


def konfiguration_nachziehen(con, server):
    """Ältere Server (bis 0.9.563): dieselben Einstellungen per ALTER SYSTEM (als Superuser). Wirkt nach dem
    nächsten Neustart des Servers. Ergebnis: Liste der geänderten Einstellungen."""
    soll = dict(logging_collector="on", log_directory="log", log_filename="postgresql-%a.log", log_rotation_age="1d",
                log_rotation_size="0", log_truncate_on_rotation="on")
    libs = bibliotheken(server)
    if libs:
        soll.update(shared_preload_libraries=",".join(libs))
    geaendert = []
    for k, v in soll.items():
        ist = con.execute("SELECT setting, unit FROM pg_settings WHERE name = %s", (k,)).fetchone()
        if ist is None:
            continue
        istwert = ist[0]
        if k == "log_rotation_age":
            istwert = {"1440": "1d"}.get(istwert, istwert)
        if k == "shared_preload_libraries":
            istwert = ",".join(x.strip() for x in str(istwert).split(",") if x.strip())
        if str(istwert) != v:
            if k == "shared_preload_libraries":     # Liste: jede Bibliothek einzeln in Anführungszeichen (sonst
                wert = ", ".join(f"'{x}'" for x in v.split(","))     # sucht PostgreSQL eine Datei „a,b“ und
            else:                                                     # startet nicht mehr)
                wert = f"'{v}'"
            con.execute(f"ALTER SYSTEM SET {k} = {wert}")
            geaendert.append(k)
    if "shared_preload_libraries" in soll and "auth_delay" in libs:
        r = con.execute("SELECT 1 FROM pg_settings WHERE name = 'auth_delay.milliseconds'").fetchone()
        if r is not None:
            con.execute(f"ALTER SYSTEM SET auth_delay.milliseconds = {AUTH_DELAY_MS}")
    if geaendert:
        con.execute("SELECT pg_reload_conf()")
    return geaendert


# ------------------------------------------------------------------------------------------------ Anmeldeschutz
def fehlversuche(zeilen):
    """Fehlgeschlagene Anmeldungen aus Zeilen des Server-Protokolls: [(login, adresse)]."""
    out = []
    for z in zeilen:
        m = _FEHL.search(z)
        if not m:
            continue
        login = m.group(1) or m.group(2)
        adresse = ""
        v = _VOR_FATAL.search(z)
        if v:
            with contextlib.suppress(ValueError):
                adresse = str(ipaddress.ip_address(v.group(1).strip("[]")))
        out.append((login, adresse))
    return out


class LogLeser:
    """Liest neue Zeilen aus dem Server-Protokoll (Tagesdateien in pg/log und pg_server.log), ab dem Stand beim
    ersten Aufruf (alte Fehlversuche zählen nicht). Abgeschnittene Dateien (Tageswechsel) beginnen von vorn."""

    def __init__(self, server):
        self.server = server
        self.stand = None

    def dateien(self):
        d = [Path(self.server.daten) / "pg_server.log"]
        log = Path(self.server.pg) / LOG_ORDNER
        with contextlib.suppress(OSError):
            d += sorted(log.glob("*.log"))
        return [p for p in d if p.is_file()]

    def neue_zeilen(self):
        erste = self.stand is None
        if erste:
            self.stand = {}
        out = []
        for p in self.dateien():
            try:
                groesse = p.stat().st_size
            except OSError:
                continue
            pos = self.stand.get(str(p), 0 if not erste else groesse)
            if groesse < pos:
                pos = 0
            if groesse > pos:
                with contextlib.suppress(OSError), open(p, "rb") as f:
                    f.seek(pos)
                    roh = f.read(groesse - pos)
                    ende = roh.rfind(b"\n") + 1     # nur ganze Zeilen
                    out += roh[:ende].decode("utf-8", "replace").splitlines()
                    pos += ende
            self.stand[str(p)] = pos
        return out


def _sperr_dauer(sperren):
    return min(SPERRE_S * 2 ** max(0, sperren - 1), SPERRE_MAX_S)


def fehlversuch_zaehlen(con, art, wert, grenze, protokoll=None):
    """Einen Fehlversuch zählen (psycopg als rohrlaser_app, in einer Transaktion). Ergebnis: Sperrdauer in s, wenn
    jetzt gesperrt wurde, sonst None."""
    with con.transaction():
        r = con.execute(f"SELECT fehl, EXTRACT(EPOCH FROM now() - erster), gesperrt_bis > now(), sperren, "
                        f"EXTRACT(EPOCH FROM now() - zuletzt) FROM {SCHUTZ} WHERE art = %s AND wert = %s FOR UPDATE",
                        (art, wert)).fetchone()
        if r is None:
            con.execute(f"INSERT INTO {SCHUTZ} (art, wert, fehl, erster) VALUES (%s, %s, 0, now())", (art, wert))
            fehl, alt, gesperrt, sperren, seit = 0, 0.0, False, 0, None
        else:
            fehl, alt, gesperrt, sperren, seit = r[0], float(r[1] or 0), bool(r[2]), int(r[3] or 0), r[4]
        if gesperrt:
            return None
        if alt > FENSTER_S:
            fehl = 0
            con.execute(f"UPDATE {SCHUTZ} SET erster = now() WHERE art = %s AND wert = %s", (art, wert))
        fehl += 1
        if fehl < grenze:
            con.execute(f"UPDATE {SCHUTZ} SET fehl = %s WHERE art = %s AND wert = %s", (fehl, art, wert))
            return None
        if seit is None or float(seit) > WIEDERHOLUNG_S:
            sperren = 0
        sperren += 1
        dauer = _sperr_dauer(sperren)
        con.execute(f"UPDATE {SCHUTZ} SET fehl = 0, erster = NULL, sperren = %s, zuletzt = now(), "
                    f"gesperrt_bis = now() + make_interval(secs => %s) WHERE art = %s AND wert = %s",
                    (sperren, dauer, art, wert))
    if protokoll is not None:
        protokoll(con, "anmeldeschutz", f"{'Kürzel' if art == 'kuerzel' else 'Adresse'} {wert} nach {grenze} "
                  f"Fehlversuchen für {dauer // 60 or 1} min gesperrt", wert)
    return dauer


def gesperrt(con):
    """Aktive Sperren: [(art, wert, bis als Text)] (psycopg oder db.con)."""
    tun, _ = _sql(con)
    return [(z[0], z[1], z[2]) for z in tun(
        f"SELECT art, wert, to_char(gesperrt_bis AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI') "
        f"FROM {SCHUTZ} WHERE gesperrt_bis > now() ORDER BY art, wert").fetchall()]


def entsperren(con, wert):
    """Sperre eines Kürzels (rl_… oder Kürzel) oder einer Adresse aufheben (Verwalter). Ergebnis: Anzahl."""
    from . import server_betrieb as sb
    tun, p = _sql(con)
    w = str(wert).strip()
    kandidaten = [w, sb.login_name(w)] if not w.startswith("rl_") and not any(c in w for c in ".:") else [w]
    n = 0
    for k in kandidaten:
        r = tun(f"UPDATE {SCHUTZ} SET gesperrt_bis = NULL, fehl = 0, erster = NULL WHERE wert = {p} "
                "AND gesperrt_bis > now()", (k,))
        n += getattr(r, "rowcount", 0) or 0
    return n


def _protokoll(con, art, text, objekt=""):
    from . import server_mehrplatz as sm
    with contextlib.suppress(Exception):
        con.execute(f"INSERT INTO {sm.PROTOKOLL} (kuerzel, platz, art, objekt, text) VALUES (%s, %s, %s, %s, %s)",
                    ("", socket.gethostname(), art, objekt, text))


def auftrag_anlegen(db, art, args=None):
    """Auftrag der Serververwaltung an den Server-Dienst (nur Verwalter; die Oberfläche prüft das Recht). Ein gleicher
    offener Auftrag wird nicht doppelt angelegt. Ergebnis: Nummer."""
    if art not in AUFTRAG_ARTEN:
        raise ValueError(f"unbekannter Auftrag {art}")
    s = getattr(db, "server", None)
    if s is not None and not s.verwalter:
        raise PermissionError("Nur Verwalter dürfen dem Server Aufträge geben.")
    r = db.con.execute(f"SELECT id FROM {AUFTRAEGE} WHERE art = ? AND zustand IN ('neu', 'laeuft') ORDER BY id LIMIT 1",
                       (art,)).fetchone()
    if r is not None:
        return int(r[0])
    with db.con:
        r = db.con.execute(f"INSERT INTO {AUFTRAEGE} (art, args, wer) VALUES (?, ?, ?) RETURNING id",
                           (art, json.dumps(args or {}), getattr(s, "kuerzel", ""))).fetchone()
    return int(r[0])


def auftraege(db_oder_con, grenze=20):
    """Neueste Aufträge zuerst: [dict(id, art, zustand, ergebnis, wer, erstellt, fertig)]."""
    tun, _ = _sql(db_oder_con)
    zeilen = tun(f"SELECT id, art, zustand, ergebnis, wer, to_char(erstellt AT TIME ZONE current_setting('TimeZone'), "
                 "'YYYY-MM-DD HH24:MI'), to_char(fertig AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI') "
                 f"FROM {AUFTRAEGE} ORDER BY id DESC LIMIT {int(grenze)}").fetchall()
    return [dict(zip(("id", "art", "zustand", "ergebnis", "wer", "erstellt", "fertig"), z)) for z in zeilen]


def sicherungen_lesen(db_oder_con):
    """Sicherungen am Server, wie der Dienst sie zuletzt gemeldet hat: [dict(datei, zeit, anlass, gut, mb)]."""
    from . import server_betrieb as sb
    tun, p = _sql(db_oder_con)
    r = tun(f"SELECT wert FROM {sb.INFO} WHERE schluessel = {p}", (SICHERUNGEN_INFO,)).fetchone()
    try:
        return json.loads(r[0]) if r and r[0] else []
    except ValueError:
        return []


class Waechter:
    """Eine Runde des Server-Dienstes: Lebenszeichen mit Systemwerten, Anmeldeschutz, pg_hba.conf auf Stand.
    verbinden_app() -> psycopg als rohrlaser_app; verbinden_verwalter() -> psycopg als Superuser."""

    def __init__(self, server, verbinden_app, verbinden_verwalter, version="", ausgabe=print):
        self.server = server
        self.verbinden_app = verbinden_app
        self.verbinden_verwalter = verbinden_verwalter
        self.version = version
        self.ausgabe = ausgabe
        self.leser = LogLeser(server)
        self.vorher = None
        self.seit = time.strftime("%Y-%m-%d %H:%M:%S")
        self._zuletzt = -1e9
        self._hba = None
        self._tabellen = False          # einmal je Start: eigene Tabellen anlegen (Server älterer Version, Paket D)
        self._con = None                # eine Verbindung für alle Runden (Performance-Audit 29.11.2026, P-02)

    def _app(self):
        """Gehaltene Verbindung als Programmkonto; neu nur nach Abbruch (vorher je Runde zwei neue TLS-Anmeldungen,
        rund 1.400 je Stunde im Server-Protokoll)."""
        c = self._con
        if c is None or getattr(c, "closed", False) or getattr(c, "broken", False):
            self._con = c = self.verbinden_app()
        return c

    def _app_weg(self):
        """Nach einem Fehler: gehaltene Verbindung schließen, die nächste Runde verbindet neu."""
        c, self._con = self._con, None
        if c is not None:
            with contextlib.suppress(Exception):
                c.close()

    def schliessen(self):
        self._app_weg()

    def sicherungen_melden(self, con):
        """Liste der Sicherungen in die Serverinfo (nur wenn sie sich geändert hat)."""
        from . import server_betrieb as sb
        from . import server_sicherung as ss
        try:
            liste = [dict(datei=Path(x["datei"]).name, zeit=x["zeit"], anlass=x["anlass"], gut=x["gut"],
                          mb=round(x["mb"], 1)) for x in ss.sicherungen(self.server)]
        except OSError:
            return
        text = json.dumps(liste)
        r = con.execute(f"SELECT wert FROM {sb.INFO} WHERE schluessel = %s", (SICHERUNGEN_INFO,)).fetchone()
        if r is None or r[0] != text:
            con.execute(f"INSERT INTO {sb.INFO} (schluessel, wert) VALUES (%s, %s) ON CONFLICT (schluessel) DO "
                        "UPDATE SET wert = excluded.wert", (SICHERUNGEN_INFO, text))

    def auftraege_bearbeiten(self):
        """Offene Aufträge der Serververwaltung ausführen (einer je Runde)."""
        try:
            return self._auftrag(self._app())
        except Exception:
            self._app_weg()
            raise

    def _auftrag(self, con):
        from . import server_sicherung as ss
        with con.transaction():
            r = con.execute(f"UPDATE {AUFTRAEGE} SET zustand = 'laeuft', begonnen = now() WHERE id = (SELECT id "
                            f"FROM {AUFTRAEGE} WHERE zustand = 'neu' ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1) "
                            "RETURNING id, art, args, wer").fetchone()
        if r is None:
            return None
        nr, art, args, wer = r
        try:
            args = json.loads(args or "{}")
        except ValueError:
            args = {}
        zustand, ergebnis = "fertig", ""
        try:
            if art == A_SICHERN:
                anlass = re.sub(r"[^A-Za-z0-9_-]", "", str(args.get("anlass") or "Verwaltung"))[:30]
                e = ss.sichern(self.server, anlass=anlass or "Verwaltung", melden=lambda t: None)
                ergebnis = (f"Sicherung {Path(e['datei']).name}, {e.get('mb', 0):.1f} MB, Rücksicherungsprobe "
                            f"{'gut' if e.get('gut') else 'MISSLUNGEN'}")
                if not e.get("gut"):
                    zustand = "fehler"
                self.sicherungen_melden(con)
            else:
                zustand, ergebnis = "fehler", f"unbekannter Auftrag {art}"
        except Exception as e:      # noqa: BLE001 – Ergebnis gehört zum Auftrag
            zustand, ergebnis = "fehler", f"{type(e).__name__}: {e}"
        con.execute(f"UPDATE {AUFTRAEGE} SET zustand = %s, ergebnis = %s, fertig = now() WHERE id = %s",
                    (zustand, ergebnis[:1000], nr))
        _protokoll(con, "dienst", f"Auftrag {art} von {wer or '?'}: {zustand} – {ergebnis[:200]}", str(nr))
        self.ausgabe(f"Dienst-Auftrag {nr} {art}: {zustand} – {ergebnis}")
        return zustand

    def zertifikate_kurz(self):
        """Zustand der Zertifikate für die Verwaltung (Ablauf, Fehler, Server-Code), höchstens alle 10 min neu
        gelesen (Auftrag 01.12.2026). Ohne Geheimnisse."""
        from . import zertifikate as Z
        jetzt = time.monotonic()
        merk = getattr(self, "_zert", None)
        if merk is None or jetzt - merk[0] > 600:
            merk = (jetzt, Z.kurz(self.server.daten))
            self._zert = merk
        return merk[1]

    def wal(self, con):
        """S1: archivierte WAL-Dateien zum zweiten Ziel weitergeben, Zustand fürs Lebenszeichen (Ampel, Bericht)."""
        from . import server_wal
        try:
            w = server_wal.weitergeben(self.server)
            z = server_wal.zustand(con, self.server)
        except Exception as e:      # noqa: BLE001 - das Lebenszeichen geht trotzdem
            self.ausgabe(f"WAL-Archiv: {e}")
            return dict(fehler_text=str(e)[:200])
        if w["fehler"]:
            self.ausgabe(f"WAL-Archiv: zweites Ziel {w['ziel']}: {w['fehler']}")
        z.update(weitergegeben=w["kopiert"], ziel2_fehler=w["fehler"], text=server_wal.text(z))
        try:        # S8: ab wann ein Zeitpunkt zurückgeholt werden kann (Serververwaltung → Sicherungen)
            gute = [m["zeit"] for m in server_wal.basen(self.server) if m.get("gut")]
            z.update(basis_ab=min(gute) if gute else None, ordner=str(self.server.daten))
        except OSError as e:
            z["basis_fehler"] = str(e)[:200]
        return z            # Ereignisprotokoll: ampel_melden (S5, Nummer 440)

    def pg_version(self, con):
        """S9: laufende PostgreSQL-Version und die der Programme (nach einem Update: Neustart ausstehend)."""
        from . import server_pg_version as spv
        try:
            return spv.zustand(con, self.server.bin)
        except Exception as e:      # noqa: BLE001 - das Lebenszeichen geht trotzdem
            return dict(text=f"PostgreSQL: nicht lesbar ({e})"[:200])

    def belegt(self, werte):
        """S5: bei knapper Platte (unter 10 %) höchstens stündlich messen, was Platz belegt (nie löschen)."""
        from . import server_ampel as sa
        frei, gesamt = werte.get("platte_frei"), werte.get("platte_gesamt")
        if not gesamt or frei is None or frei >= sa.PLATTE_GELB * gesamt:
            self._belegt = None
            return None
        merk = getattr(self, "_belegt", None)
        if merk is None or time.monotonic() - merk[0] > sa.BELEGT_S:
            try:
                merk = (time.monotonic(), sa.belegt(self.server))
            except OSError as e:
                self.ausgabe(f"Platzbelegung nicht messbar: {e}")
                merk = (time.monotonic(), {})
            self._belegt = merk
        return merk[1]

    def leistung(self, con):
        """S6: alle LEISTUNG_S Sekunden Werte für den Reiter Leistung in die Serverinfo (nur lesen am Server)."""
        from . import server_betrieb as sb
        from . import server_leistung as sl
        if time.monotonic() - getattr(self, "_leistung_zeit", -1e9) < sl.LEISTUNG_S:
            return None
        self._leistung_zeit = time.monotonic()
        try:
            verb = getattr(self.server, "verwalter_verbinden", None)
            with (verb("postgres") if verb else self.verbinden_verwalter()) as cp:   # nie die Programmdatenbank
                d = sl.erheben(con, cp, sb.DATENBANK)
        except Exception as e:      # noqa: BLE001 - ohne Verwalter-Verbindung nur die Tabellenwerte
            self.ausgabe(f"Leistung: Abfragestatistik nicht lesbar: {e}")
            d = sl.erheben(con, None, sb.DATENBANK)
        con.execute(f"INSERT INTO {sb.INFO} (schluessel, wert) VALUES (%s, %s) ON CONFLICT (schluessel) DO "
                    "UPDATE SET wert = excluded.wert", (sl.INFO_SCHLUESSEL, json.dumps(d, default=str)))
        return d

    def ampel_melden(self, con, werte):
        """S5: Befunde der Ampel einmal ins Windows-Ereignisprotokoll (und „behoben“, wenn weg)."""
        from . import server_ampel as sa
        from . import server_betrieb as sb
        melder = getattr(self, "melder", None)
        if melder is None:
            melder = self.melder = sa.Melder()
        try:
            for nummer, text in melder.melden(sa.punkte(dict(werte, alter_s=0), sb.info_lesen(con))):
                self.ausgabe(f"Ereignis {nummer}: {text}")
        except Exception as e:      # noqa: BLE001 - die Runde geht trotzdem weiter
            self.ausgabe(f"Ereignisprotokoll: {e}")

    def runde(self, con=None):
        """Eine Runde. Aufträge der Verwaltung (Sicherung vor dem Update) laufen auch, wenn ein anderer Teil der
        Runde scheitert (Echttest 29.11.2026: Sicherung erst nach Neustart des Dienstes); der Fehler kommt danach."""
        fehler = None
        try:
            self._runde_teil(con)
        except Exception as e:      # noqa: BLE001 - erst die Aufträge, dann den Fehler melden
            fehler = e
        try:
            self.auftraege_bearbeiten()
        except Exception:           # noqa: BLE001 - bei zwei Fehlern zählt der erste (der kommt unten)
            if fehler is None:
                raise
        if fehler is not None:
            raise fehler

    def _runde_teil(self, con=None):
        eigene = con is None
        con = con or self._app()
        try:
            if not self._tabellen:
                with con.transaction():
                    einrichten(con)
                self._tabellen = True
            if time.monotonic() - self._zuletzt >= LEBENSZEICHEN_S:
                self.vorher = systemwerte(self.server.daten, self.vorher)
                werte = dict(self.vorher, netze=netze_lesen(self.server), zertifikate=self.zertifikate_kurz(),
                             oeffentlich=oeffentliche_adressen(), wal=self.wal(con), pg=self.pg_version(con))
                werte["belegt"] = self.belegt(werte)
                lebenszeichen(con, werte, self.seit, self.version)
                self.ampel_melden(con, werte)
                self._zuletzt = time.monotonic()
                self.sicherungen_melden(con)
                try:
                    self.leistung(con)
                except Exception as e:      # noqa: BLE001 - Lebenszeichen und Anmeldeschutz gehen vor
                    self.ausgabe(f"Leistung nicht gesammelt: {e}")
            for login, adresse in fehlversuche(self.leser.neue_zeilen()):
                if login.startswith("rl_"):
                    d = fehlversuch_zaehlen(con, "kuerzel", login, FEHL_GRENZE, _protokoll)
                    if d:
                        self.ausgabe(f"Anmeldeschutz: {login} für {d} s gesperrt")
                if adresse and adresse not in LOKAL:
                    d = fehlversuch_zaehlen(con, "adresse", adresse, ADRESSE_GRENZE, _protokoll)
                    if d:
                        self.ausgabe(f"Anmeldeschutz: Adresse {adresse} für {d} s gesperrt")
            sperren = gesperrt(con)
        except Exception:
            if eigene:
                self._app_weg()
            raise
        stand = repr(sperren) + repr(netze_lesen(self.server))
        if stand != self._hba:
            if hba_schreiben(self.server, sperren):
                with self.verbinden_verwalter() as v:
                    v.execute("SELECT pg_reload_conf()")
            self._hba = stand


# ------------------------------------------------------------------------------------------------ Windows-Dienst
def _lauf(befehl, timeout=120):
    return subprocess.run(befehl, capture_output=True, text=True, timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def dienst_befehle(server, konto=DIENST_KONTO, name=DIENST_NAME):
    """Befehle zum Eintragen des Datenbank-Dienstes (Windows, mit Administratorrechten). Ohne Passwort: das Konto
    NetworkService braucht keins."""
    pg_ctl = str(Path(server.bin) / "pg_ctl.exe")
    return [
        ["icacls", str(server.pg), "/grant", f"{DIENST_SID}:(OI)(CI)F", "/T", "/Q"],
        [pg_ctl, "register", "-N", name, "-U", konto, "-D", str(server.pg), "-S", "auto", "-w",
         "-o", f"-p {int(server.port)}"],
        ["sc", "description", name, "Rohrlaser-Kalkulation: zentrale Datenbank (PostgreSQL)"],
        ["sc", "failure", name, "reset=", "86400", "actions=", "restart/5000/restart/30000/restart/60000"],
        ["sc", "failureflag", name, "1"],
    ]


def dienst_da(name=DIENST_NAME):
    if os.name != "nt":
        return False
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        return _lauf(["sc", "query", name], 20).returncode == 0
    return False


def dienst_laeuft(name=DIENST_NAME):
    if os.name != "nt":
        return False
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        r = _lauf(["sc", "query", name], 20)
        return r.returncode == 0 and "RUNNING" in r.stdout
    return False


def dienst_einrichten(server, konto=DIENST_KONTO, name=DIENST_NAME, ausfuehren=None):
    """Datenbank als Windows-Dienst eintragen und starten (ein laufender Server wird vorher gestoppt). Ergebnis:
    Liste der ausgeführten Befehle als Text. ausfuehren(befehl) -> (code, text) für Tests."""
    if ausfuehren is None:
        if os.name != "nt":
            raise DienstFehler("Windows-Dienste gibt es nur unter Windows.")

        def ausfuehren(b):
            r = _lauf(b)
            return r.returncode, (r.stderr or r.stdout or "").strip()
    if dienst_da(name):
        return [f"Dienst {name} ist schon eingetragen."]
    if server.laeuft():
        server.stoppen()
    out = []
    for b in dienst_befehle(server, konto, name):
        code, text = ausfuehren(b)
        out.append(" ".join(b))
        if code != 0 and b[0] != "sc":
            raise DienstFehler(f"{' '.join(b[:2])}: {text[:300]}")
    code, text = ausfuehren(["sc", "start", name])
    out.append(f"sc start {name}")
    if code not in (0, 1056):               # 1056: läuft schon
        raise DienstFehler(f"Dienst {name} startet nicht: {text[:300]}")
    return out


def dienst_entfernen(server, name=DIENST_NAME):
    """Dienst stoppen und austragen (Daten bleiben). Danach startet der Server wieder über die Aufgabenplanung."""
    if not dienst_da(name):
        return False
    _lauf(["sc", "stop", name])
    _warten(lambda: not server.laeuft(), 60)
    r = _lauf([str(Path(server.bin) / "pg_ctl.exe"), "unregister", "-N", name])
    if r.returncode != 0:
        raise DienstFehler(f"Dienst {name} ließ sich nicht austragen: {(r.stderr or r.stdout).strip()[:300]}")
    return True


def _warten(bedingung, s):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        if bedingung():
            return True
        time.sleep(0.5)
    return False


def dienst_starten(server, warten_s=60, name=DIENST_NAME):
    r = _lauf(["sc", "start", name])
    if r.returncode not in (0, 1056) and "1056" not in (r.stdout or ""):
        raise DienstFehler(f"Dienst {name} startet nicht: {(r.stderr or r.stdout).strip()[:300]}")

    def bereit():
        with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", int(server.port)), timeout=1):
            return True
        return False
    if not _warten(bereit, warten_s):
        raise DienstFehler(f"Dienst {name} läuft, aber die Datenbank antwortet nicht auf Port {server.port}.")


def dienst_stoppen(server, warten_s=60, name=DIENST_NAME):
    _lauf(["sc", "stop", name])
    _warten(lambda: not server.laeuft(), warten_s)
