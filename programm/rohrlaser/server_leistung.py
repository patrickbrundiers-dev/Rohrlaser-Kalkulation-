"""Reiter „Leistung“ der Serververwaltung (Plan „Serverbetrieb robuster und besser“, Paket S6, Patrick 25.12.2026).

Der Server-Dienst sammelt alle LEISTUNG_S Sekunden, was für Tempo und Pflege der Datenbank zählt, und legt es als
JSON in die Serverinfo (Schlüssel INFO_SCHLUESSEL). Die Serververwaltung zeigt es nur an; kein Arbeitsplatz braucht
dafür zusätzliche Rechte am Server (Grundregel „Server-Rechte nur messen“):

* langsamste Abfragen aus pg_stat_statements (normalisiert mit $1, $2 …: keine Werte aus den Daten). Die Erweiterung
  liegt in der Verwaltungsdatenbank „postgres“, nie in der Programmdatenbank; gelesen wird mit search_path
  pg_catalog (eine Superuser-Sitzung berührt nie Objekte, die das Programmkonto anlegen kann, Systemaudit SA-02);
* Tabellen mit Aufblähung (tote Zeilen), zuletzt gelaufener VACUUM/ANALYZE (von Hand und automatisch);
* ungenutzte Indizes (seit dem letzten Zurücksetzen der Statistik nie benutzt, außer Primär-/Eindeutigkeitsschlüssel)
  und Hinweise auf fehlende Indizes (große Tabelle, oft ganz gelesen);
* Verbindungen je Login und Platz.

Es wird nichts automatisch geändert: keine Indizes, keine Autovacuum-Werte. Die Zahlen sind die Messung, nach der
später (mit Patricks Serverbericht, S0) entschieden wird („keine Performanceoptimierung ohne Messung“).
"""
import datetime
import json

INFO_SCHLUESSEL = "leistung"
LEISTUNG_S = 600                    # so oft sammelt der Server-Dienst
ERWEITERUNG = "pg_stat_statements"
GRENZE = 15                         # Zeilen je Liste
AUFGEBLAEHT_ANTEIL = 0.20           # tote Zeilen über 20 % der lebenden …
AUFGEBLAEHT_MIN = 1000              # … und mindestens so viele
FEHLEND_ZEILEN = 10000              # Tabelle mit so vielen Zeilen …
FEHLEND_JE_LAUF = 5000              # … von der ein ganzes Lesen im Schnitt so viele Zeilen liest


def abfragen(con_postgres, datenbank):
    """Langsamste Abfragen (Superuser-Verbindung zur Datenbank „postgres“). Legt die Erweiterung dort an, wenn sie
    fehlt (wirkt erst, wenn die Bibliothek beim Serverstart geladen ist). Ergebnis: (Liste, Text bei Fehler)."""
    con_postgres.execute("SET search_path = pg_catalog")
    try:
        con_postgres.execute(f"CREATE EXTENSION IF NOT EXISTS {ERWEITERUNG} SCHEMA public")
        zeilen = con_postgres.execute(
            f"SELECT left(regexp_replace(s.query, '\\s+', ' ', 'g'), 300), s.calls, s.mean_exec_time, "
            f"s.total_exec_time, s.rows FROM public.{ERWEITERUNG} s JOIN pg_database d ON d.oid = s.dbid "
            "WHERE d.datname = %s AND s.calls >= 5 ORDER BY s.mean_exec_time DESC LIMIT %s",
            (datenbank, GRENZE)).fetchall()
    except Exception as e:      # noqa: BLE001 - Bibliothek nicht geladen (Neustart fehlt) oder nicht vorhanden
        return [], f"{type(e).__name__}: {str(e).splitlines()[0][:200]}"
    return [dict(abfrage=q, aufrufe=int(n), mittel_ms=round(float(m), 1), gesamt_s=round(float(t) / 1000, 1),
                 zeilen=int(r)) for q, n, m, t, r in zeilen], ""


def _zeit(w):
    return w.isoformat(timespec="minutes") if isinstance(w, datetime.datetime) else (str(w) if w else "")


def tabellen(con):
    """Aufblähung, Pflege und Indizes der Programmdatenbank (Verbindung als Programmkonto, nur Statistik)."""
    out = dict(tabellen=[], ungenutzt=[], fehlend=[], verbindungen=[])
    for (t, lebend, tot, v, av, a, aa, n_av, seiten, seq, seq_zeilen) in con.execute(
            "SELECT s.relname, s.n_live_tup, s.n_dead_tup, s.last_vacuum, s.last_autovacuum, s.last_analyze, "
            "s.last_autoanalyze, s.autovacuum_count, c.relpages, s.seq_scan, s.seq_tup_read "
            "FROM pg_stat_user_tables s JOIN pg_class c ON c.oid = s.relid WHERE s.schemaname = 'public' "
            "ORDER BY s.n_dead_tup DESC").fetchall():
        lebend, tot = int(lebend or 0), int(tot or 0)
        out["tabellen"].append(dict(tabelle=t, lebend=lebend, tot=tot, mb=round(int(seiten or 0) * 8192 / 2 ** 20, 1),
                                    vacuum=_zeit(max((x for x in (v, av) if x), default=None)),
                                    analyze=_zeit(max((x for x in (a, aa) if x), default=None)),
                                    autovacuum=int(n_av or 0),
                                    aufgeblaeht=tot >= AUFGEBLAEHT_MIN and tot > AUFGEBLAEHT_ANTEIL * max(lebend, 1)))
        if lebend >= FEHLEND_ZEILEN and seq and int(seq_zeilen or 0) / int(seq) >= FEHLEND_JE_LAUF:
            out["fehlend"].append(dict(tabelle=t, lebend=lebend, ganz_gelesen=int(seq),
                                       je_lauf=int(int(seq_zeilen or 0) / int(seq))))
    for t, i, seiten in con.execute(
            "SELECT s.relname, s.indexrelname, c.relpages FROM pg_stat_user_indexes s JOIN pg_index x ON "
            "x.indexrelid = s.indexrelid JOIN pg_class c ON c.oid = s.indexrelid WHERE s.schemaname = 'public' AND "
            "s.idx_scan = 0 AND NOT x.indisprimary AND NOT x.indisunique ORDER BY c.relpages DESC").fetchall():
        out["ungenutzt"].append(dict(tabelle=t, index=i, mb=round(int(seiten or 0) * 8192 / 2 ** 20, 1)))
    for wer, platz, n in con.execute(
            "SELECT usename, coalesce(nullif(application_name, ''), '?'), count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() GROUP BY 1, 2 ORDER BY 3 DESC, 1").fetchall():
        out["verbindungen"].append(dict(login=str(wer or "?"), programm=platz, anzahl=int(n)))
    r = con.execute("SELECT stats_reset FROM pg_stat_database WHERE datname = current_database()").fetchone()
    out["statistik_seit"] = _zeit(r[0]) if r else ""
    out["fehlend"] = out["fehlend"][:GRENZE]
    out["ungenutzt"] = out["ungenutzt"][:GRENZE]
    out["tabellen"] = sorted(out["tabellen"], key=lambda x: (-x["tot"], -x["mb"]))[:GRENZE]
    return out


def erheben(con_app, con_postgres, datenbank, jetzt=None):
    """Alles für den Reiter: dict(zeit, abfragen, abfragen_fehler, tabellen, ungenutzt, fehlend, verbindungen,
    statistik_seit)."""
    d = tabellen(con_app)
    if con_postgres is not None:
        d["abfragen"], d["abfragen_fehler"] = abfragen(con_postgres, datenbank)
    else:
        d["abfragen"], d["abfragen_fehler"] = [], "keine Verwalter-Verbindung"
    d["zeit"] = (jetzt or datetime.datetime.now()).isoformat(timespec="seconds")
    return d


def lesen(info):
    """Gesammelte Werte aus der Serverinfo (dict) oder None."""
    try:
        return json.loads(info.get(INFO_SCHLUESSEL) or "")
    except ValueError:
        return None


def text(d):
    """Lesbarer Text für Reiter und Serverbericht."""
    if not d:
        return ("Noch keine Werte: der Server-Dienst sammelt sie alle 10 Minuten (Dienst ab Version 0.9.833 nötig).")
    z = [f"Stand {d['zeit'][:16].replace('T', ' ')} (Server-Dienst, alle {LEISTUNG_S // 60} min); Statistik seit "
         f"{(d.get('statistik_seit') or '?')[:16].replace('T', ' ')}.", "", "Langsamste Abfragen (mindestens 5 Aufrufe):"]
    if d.get("abfragen"):
        for a in d["abfragen"]:
            z.append(f"  {a['mittel_ms']:>9.1f} ms im Mittel, {a['aufrufe']} Aufrufe, {a['gesamt_s']} s gesamt: "
                     f"{a['abfrage'][:160]}")
    else:
        z.append("  keine Messung: " + (d.get("abfragen_fehler") or "noch keine Abfrage mit 5 Aufrufen")
                 + " (pg_stat_statements wirkt nach dem nächsten Neustart des Servers)")
    z += ["", "Tabellen (tote Zeilen, Größe, letzter VACUUM/ANALYZE):"]
    for t in d.get("tabellen") or []:
        z.append(f"  {'⚠ ' if t['aufgeblaeht'] else '  '}{t['tabelle']}: {t['lebend']} Zeilen, {t['tot']} tot, "
                 f"{t['mb']} MB, VACUUM {t['vacuum'][:16].replace('T', ' ') or 'nie'}, ANALYZE "
                 f"{t['analyze'][:16].replace('T', ' ') or 'nie'}, Autovacuum {t['autovacuum']}×")
    z += ["", "Ungenutzte Indizes (seit Statistikbeginn nie benutzt):"]
    z += [f"  {i['tabelle']}.{i['index']} ({i['mb']} MB)" for i in d.get("ungenutzt") or []] or ["  keine"]
    z += ["", "Hinweise auf fehlende Indizes (große Tabelle oft ganz gelesen):"]
    z += [f"  {f['tabelle']}: {f['lebend']} Zeilen, {f['ganz_gelesen']}× ganz gelesen, je Lauf {f['je_lauf']} Zeilen"
          for f in d.get("fehlend") or []] or ["  keine"]
    z += ["", "Verbindungen je Login und Programm:"]
    z += [f"  {v['login']} ({v['programm']}): {v['anzahl']}" for v in d.get("verbindungen") or []] or ["  keine"]
    z += ["", "Es wird nichts automatisch geändert. Indizes und Autovacuum-Werte nur nach Messung."]
    return "\n".join(z)
