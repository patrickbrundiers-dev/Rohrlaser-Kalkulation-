"""Serverbericht (Plan „Serverbetrieb robuster und besser“, Paket S0, Patrick 25.12.2026): nur lesende Messung.

Sammelt in einem Lauf, was für die weiteren Pakete gemessen werden muss, statt es zu schätzen:

- Kopf: Server, Programmversion, Schema, PostgreSQL-Version, Laufzeit, Größe der Datenbank;
- Einstellungen der Datenbank, die für Robustheit zählen (Zeitlimits, Archiv, Autovacuum …);
- Verbindungen je Login, Programm und Adresse (Anteil an max_connections);
- was gerade lange läuft (Abfragen, offene Transaktionen) und wer auf wen wartet (Sperren);
- Tabellen und Indizes: Größe, Zeilen, tote Zeilen, letzte Pflege, ungenutzte Indizes;
- Kennzahlen der Datenbank (Commits, Rollbacks, Deadlocks, Temp-Dateien, Trefferquote des Puffers);
- Lebenszeichen des Server-Dienstes (Platte, Arbeitsspeicher, Zertifikate) und Stand der Sicherung;
- am Server-Rechner zusätzlich: Spiegel-Abrufe der Arbeitsplätze je Tag aus dem Server-Protokoll und die Größe des
  WAL-Ordners;
- am Arbeitsplatz zusätzlich: langsame Abfragen dieses Platzes (db_verbindung) und die Zeitwächter-Abschnitte
  „Server: Puls“ und „Angebotsliste“ aus tempo.log.

Nichts wird geändert. Jeder Abschnitt steht für sich: fehlt ein Recht (Mitarbeiter-Login statt Verwalter), steht im
Abschnitt „nicht lesbar“ und der Rest kommt trotzdem. Mit anonym=True werden Kürzel, Logins, Adressen und Rechnernamen
durch kurze Prüfwerte ersetzt (Bericht kann ohne Personenbezug weitergegeben werden); Kundendaten liest der Bericht
ohnehin nicht (nur Tabellen- und Indexnamen, Zahlen).

Aufruf: ``--server bericht --ordner SERVERORDNER [--pfad ZIELORDNER] [--anonym]`` am Server-Rechner (Verwalter-Login,
sieht alles) oder Knopf „Serverbericht erstellen …“ in der Serververwaltung (Login des Verwalters).
Ergebnis: ``Serverbericht <Zeit>.zip`` mit ``serverbericht.txt`` (lesbar) und ``serverbericht.json`` (Zahlen).
"""
import contextlib
import datetime
import hashlib
import json
import re
import zipfile
from pathlib import Path

SPERRE_WARTEN = "2s"          # der Bericht wartet nie länger auf eine Sperre (lock_timeout seiner Sitzung)
LANG_S = 5                   # Abfragen/Transaktionen, die länger laufen, stehen im Abschnitt „läuft gerade lange“
TABELLEN_MAX = 30            # so viele größte Tabellen
INDIZES_MAX = 30
EINSTELLUNGEN = ("server_version", "max_connections", "shared_buffers", "work_mem", "maintenance_work_mem",
                 "statement_timeout", "lock_timeout", "idle_in_transaction_session_timeout", "tcp_keepalives_idle",
                 "wal_level", "archive_mode", "archive_timeout", "max_wal_size", "autovacuum",
                 "autovacuum_vacuum_scale_factor", "log_min_duration_statement", "shared_preload_libraries",
                 "ssl", "ssl_min_protocol_version", "password_encryption", "synchronous_commit", "fsync")
TEMPO_ABSCHNITTE = ("Server: Puls", "Server: Live-Meldungen", "Angebotsliste", "Reiterwechsel: Stand prüfen")
_TAG = re.compile(r"^\d{4}-\d{2}-\d{2} ")
# „connection authorized: user=rl_ab database=rohrlaser application_name=Rohrlaser-Kalkulation (Sicherung) SSL …“
_ANMELDUNG = re.compile(r"connection authorized: user=(\S+)(?: database=\S+)?(?: application_name=(.*?))?"
                        r"(?: SSL enabled.*| GSS.*)?$")


def _warnung(text):
    from . import protokoll
    protokoll.warnung(text)


def _sql(con):
    """Ausführen-Funktion für psycopg oder eine Verbindung dieser Schicht (db.con)."""
    from . import server_dienst
    return server_dienst._sql(con)[0]


def _alle(con, sql):
    tun = _sql(con)
    return [tuple(z) for z in tun(sql).fetchall()]


class _Abschnitte:
    """Sammelt Abschnitte; ein Fehler (Recht fehlt, Tabelle fehlt) landet als Text im Abschnitt, nie als Absturz."""

    def __init__(self, con):
        self.con = con
        self.daten = {}
        self.fehler = {}

    def lesen(self, name, tun):
        try:
            self.daten[name] = tun()
        except Exception as e:      # noqa: BLE001 - nur lesen: jeder Fehler wird Teil des Berichts
            self.fehler[name] = " ".join(str(e).split())[:300] or type(e).__name__
            self._zuruecksetzen()

    def _zuruecksetzen(self):
        """Nach einem Fehler steht eine offene psycopg-Transaktion im Fehlerzustand: zurücknehmen (es wurde nichts
        geschrieben), damit die nächsten Abschnitte lesen können."""
        con = getattr(self.con, "con", self.con)
        for name in ("rollback", "zuruecknehmen"):
            f = getattr(con, name, None)
            if callable(f):
                try:
                    f()
                except Exception as e:      # noqa: BLE001 - Bericht liest nur; Abbruch hier nur protokollieren
                    _warnung(f"Serverbericht: Zurücknehmen misslungen: {e}")
                return


# ------------------------------------------------------------------------------------------------ einzelne Teile
def kopf(con):
    tun = _sql(con)
    r = tun("SELECT current_database(), current_user, version(), "
            "to_char(pg_postmaster_start_time(), 'YYYY-MM-DD HH24:MI:SS'), "
            "EXTRACT(EPOCH FROM now() - pg_postmaster_start_time()), pg_database_size(current_database()), "
            "to_char(now(), 'YYYY-MM-DD HH24:MI:SS')").fetchone()
    return dict(datenbank=r[0], login=r[1], version=r[2].split(",")[0], gestartet=r[3],
                laufzeit_s=float(r[4]), groesse=int(r[5]), serverzeit=r[6])


def info(con):
    from . import server_betrieb as sb
    i = sb.info_lesen(con)
    return {k: i.get(k) for k in ("name", "programm", "schema", "eingerichtet", "gehoben", "pflege") if k in i}


def einstellungen(con):
    tun = _sql(con)
    namen = ", ".join("'" + n + "'" for n in EINSTELLUNGEN)
    # reset_val: Wert beim Sitzungsbeginn (nicht der lock_timeout, den der Bericht für sich setzt); Quelle „client“
    # heißt: das Programm setzt den Wert selbst beim Verbinden, am Server ist er nicht eingestellt
    zeilen = tun("SELECT name, reset_val, coalesce(unit, ''), source FROM pg_settings "
                 f"WHERE name IN ({namen})").fetchall()
    return {n: (w + (" " + e if e else "") + (" (vom Programm gesetzt)" if q == "client" else ""))
            for n, w, e, q in zeilen}


def verbindungen(con):
    """Verbindungen dieser Datenbank je Login, Programm und Adresse mit Zuständen; dazu max_connections."""
    zeilen = _alle(con, "SELECT coalesce(usename, ''), coalesce(application_name, ''), "
                        "coalesce(host(client_addr), 'lokal'), coalesce(state, ''), count(*) "
                        "FROM pg_stat_activity WHERE datname = current_database() GROUP BY 1, 2, 3, 4 ORDER BY 5 DESC")
    gruppen = {}
    for login, prog, adr, zust, n in zeilen:
        g = gruppen.setdefault((login, prog, adr), dict(login=login, programm=prog, adresse=adr, anzahl=0,
                                                        zustaende={}))
        g["anzahl"] += int(n)
        g["zustaende"][zust or "?"] = g["zustaende"].get(zust or "?", 0) + int(n)
    tun = _sql(con)
    gesamt = int(tun("SELECT count(*) FROM pg_stat_activity").fetchone()[0])
    hoechst = int(tun("SELECT setting::int FROM pg_settings WHERE name = 'max_connections'").fetchone()[0])
    liste = sorted(gruppen.values(), key=lambda g: -g["anzahl"])
    je_login = {}
    for g in liste:
        je_login[g["login"]] = je_login.get(g["login"], 0) + g["anzahl"]
    grenzen = []                    # S3: Grenzen je Mitarbeiter-Login (CONNECTION LIMIT, lock/statement_timeout)
    for login, limit, conf in _alle(con, "SELECT rolname, rolconnlimit, coalesce(rolconfig, '{}') FROM pg_roles "
                                         "WHERE rolcanlogin AND left(rolname, 3) = 'rl_' ORDER BY 1"):
        c = dict(x.split("=", 1) for x in (conf or []) if "=" in x)
        grenzen.append(dict(login=login, verbindungen=None if limit is None or int(limit) < 0 else int(limit),
                            lock_timeout=c.get("lock_timeout"), statement_timeout=c.get("statement_timeout")))
    return dict(gesamt=gesamt, max_connections=hoechst, gruppen=liste, je_login=je_login,
                hoechstens_je_login=max(je_login.values(), default=0), grenzen=grenzen)


def lange(con, grenze_s=LANG_S):
    """Was gerade länger als grenze_s läuft: aktive Abfragen und offene Transaktionen (ohne den Bericht selbst)."""
    zeilen = _alle(con, "SELECT coalesce(usename, ''), coalesce(application_name, ''), coalesce(state, ''), "
                        "EXTRACT(EPOCH FROM now() - query_start), EXTRACT(EPOCH FROM now() - xact_start), "
                        "coalesce(wait_event_type, ''), left(regexp_replace(coalesce(query, ''), '\\s+', ' ', 'g'), 160)"
                        " FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid() "
                        f"AND ((state = 'active' AND now() - query_start > interval '{int(grenze_s)} seconds') OR "
                        f"(xact_start IS NOT NULL AND now() - xact_start > interval '{int(grenze_s)} seconds')) "
                        "ORDER BY 5 DESC NULLS LAST")
    return [dict(login=a, programm=b, zustand=c, abfrage_s=round(float(d or 0), 1),
                 transaktion_s=round(float(e or 0), 1), wartet_auf=f, abfrage=g) for a, b, c, d, e, f, g in zeilen]


def sperren(con):
    """Wer wartet auf wen (pg_blocking_pids) und wie viele Sperren nicht gewährt sind."""
    zeilen = _alle(con, "SELECT a.pid, coalesce(a.usename, ''), coalesce(a.application_name, ''), "
                        "EXTRACT(EPOCH FROM now() - a.query_start), pg_blocking_pids(a.pid)::text "
                        "FROM pg_stat_activity a WHERE a.datname = current_database() "
                        "AND cardinality(pg_blocking_pids(a.pid)) > 0")
    nicht = int(_sql(con)("SELECT count(*) FROM pg_locks WHERE NOT granted").fetchone()[0])
    return dict(nicht_gewaehrt=nicht, wartende=[dict(pid=p, login=u, programm=a, wartet_s=round(float(s or 0), 1),
                                                     blockiert_von=b) for p, u, a, s, b in zeilen])


def tabellen(con, grenze=TABELLEN_MAX):
    # Größe aus pg_class (relpages, ohne Sperre): pg_total_relation_size wartet auf eine exklusive Sperre und hielte
    # den Bericht genau dann auf, wenn er gebraucht wird
    zeilen = _alle(con, "SELECT s.relname, (c.relpages + coalesce(t.relpages, 0) + coalesce((SELECT sum(ic.relpages) "
                        "FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid WHERE i.indrelid = s.relid), 0))"
                        "::bigint * current_setting('block_size')::bigint, s.n_live_tup, s.n_dead_tup, s.seq_scan, "
                        "coalesce(s.idx_scan, 0), s.n_tup_ins, s.n_tup_upd, s.n_tup_del, "
                        "to_char(greatest(s.last_vacuum, s.last_autovacuum), 'YYYY-MM-DD HH24:MI'), "
                        "to_char(greatest(s.last_analyze, s.last_autoanalyze), 'YYYY-MM-DD HH24:MI'), "
                        "s.autovacuum_count + s.vacuum_count FROM pg_stat_user_tables s "
                        "JOIN pg_class c ON c.oid = s.relid LEFT JOIN pg_class t ON t.oid = c.reltoastrelid "
                        f"ORDER BY 2 DESC, s.n_live_tup DESC LIMIT {int(grenze)}")
    out = []
    for name, groesse, live, tot, seq, idx, ins, upd, dele, vac, ana, nvac in zeilen:
        live, tot = int(live or 0), int(tot or 0)
        out.append(dict(tabelle=name, groesse=int(groesse or 0), zeilen=live, tote_zeilen=tot,
                        tot_anteil=round(tot / (live + tot), 3) if live + tot else 0.0, seq_scan=int(seq or 0),
                        idx_scan=int(idx or 0), eingefuegt=int(ins or 0), geaendert=int(upd or 0),
                        geloescht=int(dele or 0), vacuum=vac, analyze=ana, vacuum_anzahl=int(nvac or 0)))
    return out


def indizes(con, grenze=INDIZES_MAX):
    """Indizes, die seit dem letzten Zurücksetzen der Statistik nie benutzt wurden (ohne Schlüssel/eindeutige)."""
    zeilen = _alle(con, "SELECT s.relname, s.indexrelname, c.relpages::bigint * current_setting('block_size')::bigint, "
                        "s.idx_scan FROM pg_stat_user_indexes s JOIN pg_index i ON i.indexrelid = s.indexrelid "
                        "JOIN pg_class c ON c.oid = s.indexrelid "
                        "WHERE s.idx_scan = 0 AND NOT i.indisunique AND NOT i.indisprimary "
                        f"ORDER BY 3 DESC LIMIT {int(grenze)}")
    return [dict(tabelle=t, index=i, groesse=int(g or 0)) for t, i, g, _ in zeilen]


def kennzahlen(con):
    r = _sql(con)("SELECT xact_commit, xact_rollback, deadlocks, temp_files, temp_bytes, conflicts, blks_hit, "
                  "blks_read, to_char(stats_reset, 'YYYY-MM-DD HH24:MI') FROM pg_stat_database "
                  "WHERE datname = current_database()").fetchone()
    hit, read = int(r[6] or 0), int(r[7] or 0)
    return dict(commits=int(r[0] or 0), rollbacks=int(r[1] or 0), deadlocks=int(r[2] or 0),
                temp_dateien=int(r[3] or 0), temp_bytes=int(r[4] or 0), konflikte=int(r[5] or 0),
                puffer_treffer=round(hit / (hit + read), 4) if hit + read else None, statistik_seit=r[8])


def statements_da(con):
    """Gibt es pg_stat_statements (Paket S6)? Dann die 15 Abfragen mit der meisten Gesamtzeit."""
    tun = _sql(con)
    if not tun("SELECT count(*) FROM pg_extension WHERE extname = 'pg_stat_statements'").fetchone()[0]:
        return None
    zeilen = tun("SELECT calls, round(total_exec_time::numeric, 1), round(mean_exec_time::numeric, 2), "
                 "left(regexp_replace(query, '\\s+', ' ', 'g'), 160) FROM pg_stat_statements "
                 "ORDER BY total_exec_time DESC LIMIT 15").fetchall()
    return [dict(aufrufe=int(a), gesamt_ms=float(b), mittel_ms=float(c), abfrage=d) for a, b, c, d in zeilen]


def dienst(con):
    """Lebenszeichen des Server-Dienstes (Platte, RAM, Zertifikate, Netze) wie in der Verwaltung."""
    from . import server_dienst
    z = server_dienst.zustand(con)
    d = dict(z.get("dienst") or {})
    d.pop("cpu_ticks", None)
    return dict(dienst=d or None, plaetze=z.get("plaetze"), benutzer=z.get("benutzer"))


def sicherung(con):
    from . import server_betrieb as sb
    from . import server_sicherung
    text, warnen = server_sicherung.zustand(sb.info_lesen(con))
    return dict(text=text, warnen=bool(warnen))


# ------------------------------------------------------------------------------------------------ nur am Server
SPIEGEL_PROGRAMM = "Rohrlaser-Kalkulation (Sicherung)"     # PGAPPNAME von pg_abbild (Spiegel des Notbetriebs)


def spiegel_abrufe(log_dateien):
    """Anmeldungen je Tag aus dem Server-Protokoll (log_connections ist an): je Programmname und die Spiegel des
    Notbetriebs (pg_dump über pg_abbild) je Login. Ergebnis: dict(je_tag {tag: {login: n}}, summe_je_tag,
    anmeldungen_je_tag {tag: {programm: n}})."""
    tage, anmeldungen = {}, {}
    for p in log_dateien:
        with contextlib.suppress(OSError), open(p, encoding="utf-8", errors="replace") as f:
            for zeile in f:
                m = _ANMELDUNG.search(zeile)
                if not m or not _TAG.match(zeile):
                    continue
                tag, login, prog = zeile[:10], m.group(1), (m.group(2) or "").strip()
                a = anmeldungen.setdefault(tag, {})
                a[prog or "?"] = a.get(prog or "?", 0) + 1
                if prog == SPIEGEL_PROGRAMM:
                    t = tage.setdefault(tag, {})
                    t[login] = t.get(login, 0) + 1
    return dict(je_tag=tage, summe_je_tag={t: sum(v.values()) for t, v in tage.items()},
                anmeldungen_je_tag=anmeldungen)


def ordner_groesse(pfad):
    gesamt = n = 0
    with contextlib.suppress(OSError):
        for p in Path(pfad).rglob("*"):
            with contextlib.suppress(OSError):
                if p.is_file():
                    gesamt += p.stat().st_size
                    n += 1
    return dict(pfad=str(pfad), groesse=gesamt, dateien=n)


def sb_fehler():
    from . import server_betrieb as sb
    return sb.ServerFehler


def am_server(server):
    """Was nur am Server-Rechner lesbar ist (Protokoll, Datenordner)."""
    from . import server_dienst
    out = dict(spiegel=spiegel_abrufe(server_dienst.LogLeser(server).dateien()))
    out["wal"] = ordner_groesse(Path(server.pg) / "pg_wal")
    try:                    # S9: Version der Programme und des Datenordners (Neustart nach Update ausstehend?)
        from . import server_pg_version as spv
        out["postgresql"] = dict(programme=spv.programm_version(server.bin)[1], datenordner=spv.daten_version(server.pg))
    except (OSError, ValueError, AttributeError, sb_fehler()) as e:
        out["postgresql"] = dict(fehler=str(e)[:200])
    try:
        from . import server_sicherung
        out["sicherungen"] = ordner_groesse(server_sicherung.ordner(server))
    except (OSError, ValueError, AttributeError) as e:
        out["sicherungen"] = dict(fehler=str(e))
    return out


# ------------------------------------------------------------------------------------------------ nur am Arbeitsplatz
def am_platz(db, tempo_log=None):
    """Langsame Abfragen dieses Arbeitsplatzes und Zeitwächter-Abschnitte zum Server aus tempo.log."""
    out = {}
    v = getattr(getattr(db, "con", None), "v", None)
    langsam = list(getattr(v, "langsam", []) or [])
    out["langsame_abfragen"] = [dict(zeit=datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S"),
                                     dauer_s=d, abfrage=q) for t, d, q in langsam]
    if tempo_log is None:
        from . import tempo             # wie im Hauptfenster: Daten/Protokoll/tempo.log neben der Merkdatei
        pfad = getattr(db, "pfad", None)
        tempo_log = Path(pfad).parent / "Protokoll" / tempo.DATEI if pfad else None
    out["tempo"] = tempo_abschnitte(tempo_log) if tempo_log else {}
    return out


def tempo_abschnitte(datei, namen=TEMPO_ABSCHNITTE):
    """Wie oft und wie lange die Server-Abschnitte im tempo.log stehen: {name: dict(anzahl, max_s, summe_s)}."""
    out = {n: dict(anzahl=0, max_s=0.0, summe_s=0.0) for n in namen}
    muster = re.compile(r"(" + "|".join(re.escape(n) for n in namen) + r")[^0-9|]*?(\d+(?:[.,]\d+)?) s")
    with contextlib.suppress(OSError), open(datei, encoding="utf-8", errors="replace") as f:
        for zeile in f:
            for m in muster.finditer(zeile):
                name = next(n for n in namen if m.group(1).startswith(n))
                s = float(m.group(2).replace(",", "."))
                e = out[name]
                e["anzahl"] += 1
                e["summe_s"] = round(e["summe_s"] + s, 2)
                e["max_s"] = max(e["max_s"], s)
    return out


# ------------------------------------------------------------------------------------------------ Bericht
def erheben(con, server=None, db=None, tempo_log=None):
    """Den ganzen Bericht lesen. con: Verbindung zur Programmdatenbank (psycopg oder db.con); server: ZentralerServer
    am Server-Rechner (Protokoll, Datenordner); db: Datenbank am Arbeitsplatz (langsame Abfragen, tempo.log).
    Ergebnis: dict(zeit, abschnitte {name: daten}, fehler {name: text})."""
    a = _Abschnitte(con)
    tun_ = _sql(con)
    try:                                        # nie auf Sperren anderer warten (nur diese Sitzung, danach zurück)
        tun_(f"SET lock_timeout = '{SPERRE_WARTEN}'")
    except Exception as e:      # noqa: BLE001 - ohne Grenze weiter (Abschnitte fangen Fehler selbst)
        _warnung(f"Serverbericht: lock_timeout nicht gesetzt: {e}")
    for name, tun in (("kopf", kopf), ("info", info), ("einstellungen", einstellungen),
                      ("verbindungen", verbindungen), ("lange", lange), ("sperren", sperren),
                      ("tabellen", tabellen), ("indizes", indizes), ("kennzahlen", kennzahlen),
                      ("statements", statements_da), ("dienst", dienst), ("sicherung", sicherung)):
        a.lesen(name, lambda tun=tun: tun(con))
    from . import server_wal                    # S1: WAL-Archiv (an, archiviert, hängt?)
    a.lesen("wal", lambda: server_wal.zustand(con, server))
    if server is not None:
        a.lesen("am_server", lambda: am_server(server))
    if db is not None:
        a.lesen("am_platz", lambda: am_platz(db, tempo_log))
    try:
        tun_("RESET lock_timeout")
    except Exception as e:      # noqa: BLE001
        _warnung(f"Serverbericht: lock_timeout nicht zurückgesetzt: {e}")
    return dict(zeit=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), abschnitte=a.daten, fehler=a.fehler)


def _kurz(wert):
    return "~" + hashlib.sha256(str(wert).encode()).hexdigest()[:6]


_PERSON_SCHLUESSEL = {"login", "adresse", "benutzer", "plaetze", "rechner", "kuerzel", "name", "oeffentlich"}


def anonymisieren(bericht):
    """Kürzel, Logins, Adressen und Rechnernamen durch Prüfwerte ersetzen (gleicher Wert = gleicher Prüfwert)."""
    def weg(x, schluessel=None):
        if isinstance(x, dict):
            return {(_kurz(k) if schluessel in ("je_login",) or (schluessel == "je_tag_innen") else k):
                    weg(w, "je_tag_innen" if schluessel == "je_tag" else k) for k, w in x.items()}
        if isinstance(x, list):
            return [weg(w, schluessel) for w in x]
        if schluessel in _PERSON_SCHLUESSEL and x not in (None, "", "lokal"):
            return [_kurz(w) for w in x] if isinstance(x, (list, tuple)) else _kurz(x)
        return x
    b = json.loads(json.dumps(bericht, default=str))
    b["abschnitte"] = weg(b["abschnitte"])
    b["anonym"] = True
    return b


def _mb(n):
    n = n or 0
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} kB"
    return f"{n / 1024 / 1024:.1f} MB" if n < 1024 ** 3 else f"{n / 1024 ** 3:.2f} GB"


def text(bericht):
    """Lesbarer Bericht (für Patrick und die IT)."""
    ab, fe = bericht.get("abschnitte", {}), bericht.get("fehler", {})
    z = [f"Serverbericht vom {bericht.get('zeit')}" + (" (anonymisiert)" if bericht.get("anonym") else ""),
         "Nur gelesen, nichts geändert.", ""]

    def titel(t):
        z.extend(["", t, "-" * len(t)])

    k, i = ab.get("kopf") or {}, ab.get("info") or {}
    titel("Server")
    if k:
        z.append(f"{i.get('name') or '–'}: Programm {i.get('programm') or '–'}, Schema {i.get('schema') or '–'}, "
                 f"{k.get('version')}")
        z.append(f"Datenbank {k.get('datenbank')} {_mb(k.get('groesse'))}, läuft seit {k.get('gestartet')} "
                 f"({k.get('laufzeit_s', 0) / 3600:.1f} h), gelesen als {k.get('login')}")
    for name in ("einstellungen",):
        if ab.get(name):
            titel("Einstellungen")
            z += [f"  {n:<38} {w}" for n, w in sorted(ab[name].items())]
    v = ab.get("verbindungen")
    if v:
        titel("Verbindungen")
        z.append(f"{v['gesamt']} von {v['max_connections']} Verbindungen belegt; höchstens "
                 f"{v['hoechstens_je_login']} je Login")
        for g in v["gruppen"]:
            zs = ", ".join(f"{n} {a}" for a, n in sorted(g["zustaende"].items()))
            z.append(f"  {g['anzahl']:>3}  {g['login']:<14} {g['programm'][:28]:<28} {g['adresse']:<16} {zs}")
        ohne = [g["login"] for g in v.get("grenzen", []) if g["verbindungen"] is None or not g["lock_timeout"]]
        if v.get("grenzen"):
            z.append(f"  Grenzen je Login: {len(v['grenzen']) - len(ohne)} von {len(v['grenzen'])} gesetzt"
                     + (f"; ohne: {', '.join(ohne)}" if ohne else ""))
    if ab.get("wal"):
        from . import server_wal
        titel("WAL-Archiv")
        z.append("  " + server_wal.text(ab["wal"]))
    if "lange" in ab:
        titel(f"Läuft gerade länger als {LANG_S} s")
        z += [f"  {x['login']:<14} {x['zustand']:<20} Abfrage {x['abfrage_s']} s, Transaktion {x['transaktion_s']} s"
              f" {x['wartet_auf']}  {x['abfrage'][:90]}" for x in ab["lange"]] or ["  nichts"]
    s = ab.get("sperren")
    if s:
        titel("Sperren")
        z.append(f"{s['nicht_gewaehrt']} Sperren warten")
        z += [f"  {w['login']} ({w['programm']}) wartet {w['wartet_s']} s auf {w['blockiert_von']}"
              for w in s["wartende"]]
    if ab.get("tabellen"):
        titel("Größte Tabellen")
        z.append(f"  {'Tabelle':<32} {'Größe ca.':>10} {'Zeilen':>10} {'tot':>8}  {'Vacuum':<16} Analyze")
        z += [f"  {t['tabelle'][:32]:<32} {_mb(t['groesse']):>10} {t['zeilen']:>10} {t['tote_zeilen']:>8}  "
              f"{t['vacuum'] or '–':<16} {t['analyze'] or '–'}" for t in ab["tabellen"]]
    if "indizes" in ab:
        titel("Nie benutzte Indizes")
        z += [f"  {x['tabelle']}.{x['index']} {_mb(x['groesse'])}" for x in ab["indizes"]] or ["  keine"]
    kz = ab.get("kennzahlen")
    if kz:
        titel("Kennzahlen seit " + str(kz.get("statistik_seit") or "Start"))
        treffer = "–" if kz["puffer_treffer"] is None else f"{kz['puffer_treffer'] * 100:.1f} %"
        z.append(f"  Commits {kz['commits']}, Rollbacks {kz['rollbacks']}, Deadlocks {kz['deadlocks']}, "
                 f"Temp-Dateien {kz['temp_dateien']} ({_mb(kz['temp_bytes'])}), Puffer-Treffer {treffer}")
    if ab.get("statements"):
        titel("Abfragen mit der meisten Zeit (pg_stat_statements)")
        z += [f"  {x['aufrufe']:>8}× {x['mittel_ms']:>8} ms  {x['abfrage'][:100]}" for x in ab["statements"]]
    d = (ab.get("dienst") or {}).get("dienst")
    titel("Server-Dienst")
    if d:
        z.append(f"  Lebenszeichen vor {int(d.get('alter_s') or 0)} s, Platte frei {_mb(d.get('platte_frei'))} von "
                 f"{_mb(d.get('platte_gesamt'))}, RAM {_mb(d.get('ram_belegt'))} von {_mb(d.get('ram_gesamt'))}")
    else:
        z.append("  kein Lebenszeichen")
    if ab.get("sicherung"):
        z.append("  " + ab["sicherung"]["text"])
    srv = ab.get("am_server")
    if srv:
        titel("Am Server-Rechner")
        z.append(f"  WAL-Ordner {_mb(srv['wal']['groesse'])} ({srv['wal']['dateien']} Dateien)")
        pg = srv.get("postgresql") or {}
        if pg.get("programme"):
            z.append(f"  PostgreSQL-Programme {pg['programme']}, Datenordner Hauptversion {pg.get('datenordner')}")
        if srv.get("sicherungen"):
            z.append(f"  Sicherungen {_mb(srv['sicherungen']['groesse'])} ({srv['sicherungen']['dateien']} Dateien)")
        sp = srv.get("spiegel", {}).get("summe_je_tag", {})
        z.append("  Spiegel-Abrufe (pg_dump) je Tag: " + (", ".join(f"{t}: {n}" for t, n in sorted(sp.items())[-14:])
                                                         or "keine im Protokoll"))
        an = srv.get("spiegel", {}).get("anmeldungen_je_tag", {})
        z.append("  Anmeldungen an der Datenbank je Tag: " + (", ".join(
            f"{t}: {sum(v.values())}" for t, v in sorted(an.items())[-14:]) or "keine im Protokoll"))
    pl = ab.get("am_platz")
    if pl:
        titel("An diesem Arbeitsplatz")
        for name, e in (pl.get("tempo") or {}).items():
            if e["anzahl"]:
                z.append(f"  {name}: {e['anzahl']}× langsam, längstens {e['max_s']} s, zusammen {e['summe_s']} s")
        z += [f"  langsam {x['dauer_s']} s ({x['zeit']}): {x['abfrage'][:100]}" for x in pl.get("langsame_abfragen", [])]
    if fe:
        titel("Nicht lesbar")
        z += [f"  {n}: {t}" for n, t in fe.items()]
    return "\n".join(z) + "\n"


def schreiben(bericht, ziel_ordner):
    """Serverbericht <Zeit>.zip mit serverbericht.txt und serverbericht.json in ziel_ordner. Ergebnis: Pfad."""
    ziel = Path(ziel_ordner)
    ziel.mkdir(parents=True, exist_ok=True)
    stempel = str(bericht.get("zeit", "")).replace(":", "").replace(" ", " ")
    pfad = ziel / f"Serverbericht {stempel}.zip"
    with zipfile.ZipFile(pfad, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("serverbericht.txt", text(bericht))
        z.writestr("serverbericht.json", json.dumps(bericht, ensure_ascii=False, indent=1, default=str))
    return pfad
