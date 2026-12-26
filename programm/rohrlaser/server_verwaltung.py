"""Serververwaltung (Serverversion professionell ausbauen, Paket B, Patrick 29.11.2026): Daten für das Fenster
server_verwaltung_fenster. Ohne Qt.

Alles kommt über die Programmverbindung des angemeldeten Verwalters aus der zentralen Datenbank: was der Server-Dienst
dort meldet (Lebenszeichen mit Systemwerten, Sicherungen, Aufträge), was die Arbeitsplätze melden (Anwesenheit,
Arbeitsplätze des Zugangssystems) und das Protokoll. Der Verwalter braucht dafür keinen Zugang zum Server-Rechner.

Benutzer, Rollen und Einzelrechte pflegt weiter das Zugangssystem (Einstellungen → Benutzer und Rollen); die
Verwaltung zeigt sie an und führt dorthin, statt eine zweite Benutzerverwaltung zu bauen.
"""
import contextlib
import datetime

from . import db_verbindung
from . import server_betrieb as sb
from . import server_dienst as sd
from . import server_mehrplatz as sm

# Protokoll-Bereiche (Fenster: Auswahl) -> Arten im Serverprotokoll
BEREICHE = {
    "alle": None,
    "fehler": None,                     # Einträge mit Fehler/misslungen + fehlgeschlagene Aufträge
    "server": ("dienst", "ablage", "anmeldeschutz", "netz"),
    "datenbank": ("sicherung", "zurueckholen", "uebernahme", "dazunehmen", "heben", "geloescht"),
    "benutzer": (sm.P_ANMELDEN, sm.P_ABMELDEN, sm.P_BENUTZER, sm.P_UEBERNOMMEN, "abgemeldet", "rechte",
                 "uebergabe", "anfrage", "notiz"),
    "installation": ("installation", "update", "heben", "rollback"),
}
BEREICH_TEXT = {"alle": "Alle Ereignisse", "fehler": "Fehler", "server": "Serverereignisse",
                "datenbank": "Datenbankereignisse", "benutzer": "Benutzeraktivitäten",
                "installation": "Installation und Updates"}
ANMELDE_ARTEN = (sm.P_ANMELDEN, sm.P_ABMELDEN, "anmeldeschutz", "abgemeldet")
VERALTET_TAGE = 14                      # so lange nicht gesehen: Hinweis bei den Arbeitsplätzen
PLATTE_WARNEN = 0.10                    # unter 10 % frei
RAM_WARNEN = 0.90


class KeinVerwalter(PermissionError):
    pass


def pruefen(db):
    s = getattr(db, "server", None)
    if s is None:
        raise KeinVerwalter("Die Serververwaltung gibt es nur im Serverbetrieb.")
    if not s.verwalter:
        raise KeinVerwalter("Die Serververwaltung ist nur für Verwalter am Server.")
    return s


def _alle(db, sql, werte=()):
    with contextlib.suppress(db_verbindung.DbFehler):
        return db.con.execute(sql, werte).fetchall()
    return []


# ------------------------------------------------------------------------------------------------ Status
def ueberblick(db):
    """Alles für den Reiter Status: dict(server, zustand, sicherung, sicherung_warnen, rechner, ablage, verbindung,
    netze, warnungen)."""
    from . import server_auftraege, server_sicherung, verbindung_waechter
    s = pruefen(db)
    info = sb.info_lesen(db.con)
    z = sd.zustand(db)
    sich_text, sich_warnen = server_sicherung.zustand(info)
    out = dict(server=dict(name=info.get("name") or s.name, adresse=f"{s.host}:{s.port}", programm=info.get("programm"),
                           schema=info.get("schema"), eingerichtet=info.get("eingerichtet"),
                           gehoben=info.get("gehoben"), gehoben_von=info.get("gehoben_von")),
               zustand=z, sicherung=sich_text, sicherung_warnen=sich_warnen,
               verbindung=verbindung_waechter.zustand_text(db))
    try:
        out["rechner"] = server_auftraege.status_text(db)
    except db_verbindung.DbFehler as e:
        out["rechner"] = f"Server-Dienst: nicht lesbar ({e})"
    from . import teilen
    try:
        pfad, ok, text = teilen.ablage_zustand(db)
    except Exception as e:      # noqa: BLE001 – nur Anzeige
        pfad, ok, text = None, False, f"Ablage am Server: nicht prüfbar ({e})"
    out["ablage"] = dict(pfad=str(pfad or ""), erreichbar=bool(ok), text=text)
    d = z.get("dienst") or {}
    out["netze"] = d.get("netze") or []
    from . import server_ampel          # S5: dieselbe Ampel wie in der Statusleiste
    out["ampel"] = server_ampel.stufe(z.get("dienst"), info)
    out["warnungen"] = warnungen(out)
    return out


def pg_text(db, d):
    """S9: PostgreSQL-Version für den Reiter Status: aus dem Lebenszeichen (mit Version der Programme am Server),
    sonst direkt vom Server."""
    pg = (d or {}).get("pg") or {}
    if pg.get("text"):
        return pg["text"]
    try:
        from . import server_pg_version as spv
        return f"PostgreSQL {spv.laufend(db.con)}"
    except Exception as e:      # noqa: BLE001 - nur Anzeige
        return f"PostgreSQL: Version nicht lesbar ({e})"


def zertifikate_text(d):
    """Eine Zeile für den Reiter Status aus dem Lebenszeichen des Server-Dienstes (Auftrag 01.12.2026)."""
    z = (d or {}).get("zertifikate")
    if not z:
        return "Zertifikate: noch keine Meldung des Server-Dienstes"
    if not z.get("server_bis"):
        return "Zertifikate: " + "; ".join(z.get("fehler") or ["nicht prüfbar"])
    return (f"Zertifikate ({z.get('art') or 'eigene CA'}): Serverzertifikat gültig bis {z['server_bis'][:10]} "
            f"(noch {z.get('server_tage')} Tage), Zertifizierungsstelle bis {str(z.get('ca_bis') or '?')[:10]}; "
            f"Server-Code für neue Arbeitsplätze {z.get('server_code') or '?'}; Namen: "
            + (", ".join(z.get("namen") or []) or "–"))


def warnungen(u):
    """Liste kurzer Warntexte aus dem Überblick (für die Kopfzeile des Fensters)."""
    w = []
    d = (u.get("zustand") or {}).get("dienst")
    if d is None:
        w.append("Der Server-Dienst hat sich noch nie gemeldet (Aufgabe „Rohrlaser-Server Dienst“ am Server prüfen).")
    elif (d.get("alter_s") or 0) > 3 * sd.LEBENSZEICHEN_S:
        w.append(f"Der Server-Dienst antwortet seit {int(d['alter_s'] // 60)} min nicht.")
    else:
        if d.get("platte_gesamt") and d.get("platte_frei") is not None and \
                d["platte_frei"] < PLATTE_WARNEN * d["platte_gesamt"]:
            w.append("Weniger als 10 % freier Plattenplatz am Server.")
        if d.get("ram_gesamt") and d.get("ram_belegt") and d["ram_belegt"] > RAM_WARNEN * d["ram_gesamt"]:
            w.append("Arbeitsspeicher des Servers zu über 90 % belegt.")
    w_ = (d or {}).get("wal") or {}
    if w_.get("warnen") or w_.get("fehler_text"):
        w.append("WAL-Archiv: " + str(w_.get("text") or w_.get("fehler_text")))
    if sd.netz_warnung(d):
        w.append(sd.netz_warnung(d))
    z = (d or {}).get("zertifikate") or {}
    for t in (z.get("fehler") or []):
        w.append("Zertifikat: " + t)
    for t in (z.get("warnungen") or []):
        w.append("Zertifikat: " + t)
    if u.get("sicherung_warnen"):
        w.append("Sicherung prüfen: " + u.get("sicherung", ""))
    if u.get("ablage", {}).get("pfad") and not u["ablage"].get("erreichbar"):
        w.append("Die Ablage am Server ist von diesem Arbeitsplatz aus nicht erreichbar.")
    return w


def leistung_text(db):
    """S6: Text des Reiters Leistung aus der Serverinfo (gesammelt vom Server-Dienst)."""
    from . import server_leistung
    pruefen(db)
    try:
        return server_leistung.text(server_leistung.lesen(sb.info_lesen(db.con)))
    except db_verbindung.DbFehler as e:
        return f"Nicht lesbar: {e}"


# ------------------------------------------------------------------------------------------------ Benutzer
def benutzer(db):
    """Logins am Server mit Recht, Sperre, Anwesenheit, Anmeldeschutz und letzter Anmeldung:
    [dict(kuerzel, name, recht, gesperrt, online, plaetze, schutz_bis, letzte_anmeldung)]."""
    pruefen(db)
    liste = sm.benutzer_liste(db)
    da = {}
    for k, platz in _alle(db, f"SELECT upper(kuerzel), platz FROM {sm.ANWESEND} WHERE NOT coalesce(ende, false) AND "
                          f"zeit > now() - interval '{int(sm.ONLINE_S)} seconds'"):
        da.setdefault(k, []).append(platz)
    schutz = {sb.kuerzel_aus_login(w).upper(): bis for art, w, bis in _gesperrt(db) if art == "kuerzel"}
    letzte = dict(_alle(db, f"SELECT upper(kuerzel), to_char(max(zeit) AT TIME ZONE current_setting('TimeZone'), "
                        f"'YYYY-MM-DD HH24:MI') FROM {sm.PROTOKOLL} WHERE art = ? GROUP BY upper(kuerzel)",
                        (sm.P_ANMELDEN,)))
    for b in liste:
        k = b["kuerzel"].upper()
        b.update(online=k in da, plaetze=sorted(da.get(k, [])), schutz_bis=schutz.get(k, ""),
                 letzte_anmeldung=letzte.get(k, ""))
    return liste


def _gesperrt(db):
    with contextlib.suppress(db_verbindung.DbFehler):
        return sd.gesperrt(db)
    return []


def sitzungen(db):
    """Verbindungen am Server je Mitarbeiter, mit Arbeitsplatz aus der Anwesenheit: [dict(kuerzel, adresse, seit,
    zustand, verbindungen, plaetze)]."""
    pruefen(db)
    roh = sd.sitzungen(db)
    plaetze = {}
    for k, platz in _alle(db, f"SELECT upper(kuerzel), platz FROM {sm.ANWESEND} WHERE NOT coalesce(ende, false) AND "
                          f"zeit > now() - interval '{int(sm.ONLINE_S)} seconds'"):
        plaetze.setdefault(k, []).append(platz)
    je = {}
    for x in roh:
        e = je.setdefault(x["kuerzel"], dict(kuerzel=x["kuerzel"], adressen=set(), seit=x["seit"], aktiv=x["aktiv"],
                                             verbindungen=0, plaetze=sorted(plaetze.get(x["kuerzel"], []))))
        e["verbindungen"] += 1
        e["adressen"].add(x["adresse"])
        e["seit"] = min(e["seit"], x["seit"]) if e["seit"] and x["seit"] else e["seit"] or x["seit"]
        e["aktiv"] = max(e["aktiv"] or "", x["aktiv"] or "")
    out = []
    for e in sorted(je.values(), key=lambda e: e["kuerzel"]):
        e["adressen"] = ", ".join(sorted(e["adressen"]))
        out.append(e)
    return out


def abmelden(db, kuerzel, grund=""):
    s = pruefen(db)
    if kuerzel.upper() == s.kuerzel.upper():
        raise ValueError("Sich selbst abmelden geht über Zusammenarbeit → Benutzer wechseln.")
    n = sd.abmelden_lassen(db, kuerzel, grund)
    sm.protokollieren(db, "abgemeldet", f"{kuerzel.upper()} vom Verwalter abgemeldet ({n} Verbindungen)"
                      + (f": {grund}" if grund else ""), kuerzel.upper())
    return n


def entsperren(db, wert):
    pruefen(db)
    with db.con:
        n = sd.entsperren(db, wert)
    sm.protokollieren(db, "anmeldeschutz", f"Sperre {wert} vom Verwalter aufgehoben", str(wert))
    return n


def anmeldehistorie(db, grenze=300, kuerzel=None):
    """An-/Abmeldungen, Sperren und Abmeldungen durch Verwalter, neueste zuerst."""
    pruefen(db)
    platzhalter = ", ".join("?" for _ in ANMELDE_ARTEN)
    sql = (f"SELECT to_char(zeit AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI:SS'), kuerzel, platz, "
           f"art, text FROM {sm.PROTOKOLL} WHERE art IN ({platzhalter})")
    werte = list(ANMELDE_ARTEN)
    if kuerzel:
        sql += " AND (upper(kuerzel) = upper(?) OR upper(objekt) = upper(?))"
        werte += [kuerzel, kuerzel]
    sql += f" ORDER BY id DESC LIMIT {int(grenze)}"
    return [dict(zip(("zeit", "kuerzel", "platz", "art", "text"), z)) for z in _alle(db, sql, werte)]


# ------------------------------------------------------------------------------------------------ Arbeitsplätze
def arbeitsplaetze(db, jetzt=None):
    """Registrierte Arbeitsplätze mit letzter Verbindung, Version, angemeldetem Mitarbeiter und erkannten Problemen:
    [dict(platz, name, status, zuerst, zuletzt, version, kuerzel, online, probleme)]."""
    from . import zugang_daten
    pruefen(db)
    pflicht = sb.info_lesen(db.con).get("programm") or ""
    puls = {}
    for platz, k, version, vor, ende, zeit in _alle(
            db, f"SELECT upper(platz), upper(kuerzel), version, EXTRACT(EPOCH FROM now() - zeit), coalesce(ende, false), "
                f"to_char(zeit AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI:SS') "
                f"FROM {sm.ANWESEND} ORDER BY zeit"):
        puls[platz] = dict(kuerzel=k, version=version, vor_s=float(vor or 0), ende=bool(ende), zeit=zeit or "")
    plaetze = {}
    with contextlib.suppress(db_verbindung.DbFehler):
        for p in zugang_daten.arbeitsplaetze(db):
            plaetze[p["platz"].upper()] = dict(p)
    for name in puls:                   # Plätze, die nur über den Puls bekannt sind (ältere Stände)
        plaetze.setdefault(name, dict(platz=name, name=name, status="aktiv", zuerst="", zuletzt="", version=""))
    gesperrt = {}
    with contextlib.suppress(Exception):
        gesperrt = zugang_daten.plaetze_gesperrt(db)
    jetzt = jetzt or datetime.datetime.now()
    out = []
    for name, p in sorted(plaetze.items()):
        pu = puls.get(name)
        online = bool(pu and not pu["ende"] and pu["vor_s"] <= sm.ONLINE_S)
        version = (pu or {}).get("version") or p.get("version") or ""
        probleme = []
        if name in gesperrt or p.get("status") == "gesperrt":
            probleme.append("gesperrt")
        if version and pflicht and version != pflicht:
            probleme.append(f"Version {version} statt {pflicht} (nur ansehen)")
        if pu and not pu["ende"] and sm.ONLINE_S < pu["vor_s"] < 6 * 3600:
            probleme.append(f"Verbindung abgebrochen (letzter Puls vor {int(pu['vor_s'] // 60)} min)")
        zuletzt = max(str(p.get("zuletzt") or "").replace("T", " "), (pu or {}).get("zeit") or "")
        with contextlib.suppress(ValueError, TypeError):
            if zuletzt and (jetzt - datetime.datetime.fromisoformat(str(zuletzt)[:19])).days > VERALTET_TAGE:
                probleme.append(f"seit über {VERALTET_TAGE} Tagen nicht verbunden")
        out.append(dict(platz=name, name=p.get("name") or name, status="gesperrt" if name in gesperrt else
                        (p.get("status") or "aktiv"), zuerst=p.get("zuerst") or "", zuletzt=zuletzt, version=version,
                        kuerzel=(pu or {}).get("kuerzel") or "", online=online, probleme=probleme))
    return out


def platz_umbenennen(db, platz, name):
    """Anzeigenamen eines Arbeitsplatzes ändern (die Kennung bleibt, damit Sperren und Lizenz weiter passen)."""
    from . import zugang_daten
    pruefen(db)
    name = " ".join(str(name or "").split())[:60]
    if not name:
        raise ValueError("Bitte einen Namen eingeben.")
    with db.con:
        db.con.execute(f"UPDATE {zugang_daten.ARBEITSPLAETZE} SET name=? WHERE upper(platz)=upper(?)", (name, platz))
    sm.protokollieren(db, "arbeitsplatz", f"Arbeitsplatz {platz} heißt jetzt „{name}“", platz)
    return name


def platz_sperren(db, platz, gesperrt=True, grund=""):
    """Arbeitsplatz deaktivieren bzw. wieder freigeben (Zugangssystem: dort meldet sich niemand mehr an)."""
    from . import zugang_daten
    s = pruefen(db)
    if gesperrt:
        if platz.upper() == s.platz.upper():
            raise ValueError("Den eigenen Arbeitsplatz kann man nicht sperren.")
        zugang_daten.platz_sperren(db, platz, grund, s.kuerzel)
    else:
        zugang_daten.platz_freigeben(db, platz)
    sm.protokollieren(db, "arbeitsplatz", f"Arbeitsplatz {platz} {'gesperrt' if gesperrt else 'freigegeben'}"
                      + (f": {grund}" if grund else ""), platz)


# ------------------------------------------------------------------------------------------------ Protokolle
def _fehler_text(t):
    t = (t or "").lower()
    return any(w in t for w in ("fehler", "misslung", "fehlgeschlagen", "error", "abgebrochen"))


def protokoll(db, bereich="alle", grenze=500, suche=""):
    """Einträge eines Bereichs, neueste zuerst: [dict(zeit, quelle, art, kuerzel, platz, text)]. Quellen:
    Serverprotokoll, Rechenaufträge mit Fehler, Aufträge an den Dienst, Datenbankwerte (pg_stat_database),
    Einrichtung und Updates aus der Serverinfo."""
    pruefen(db)
    if bereich not in BEREICHE:
        raise ValueError(f"unbekannter Bereich {bereich}")
    zeilen = []
    arten = BEREICHE[bereich]
    sql = (f"SELECT to_char(zeit AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI:SS'), kuerzel, platz, "
           f"art, text FROM {sm.PROTOKOLL}")
    werte = []
    if arten:
        sql += f" WHERE art IN ({', '.join('?' for _ in arten)})"
        werte = list(arten)
    sql += f" ORDER BY id DESC LIMIT {int(grenze)}"
    for zeit, k, platz, art, text in _alle(db, sql, werte):
        if bereich == "fehler" and not _fehler_text(text):
            continue
        zeilen.append(dict(zeit=zeit, quelle="Server", art=art or "", kuerzel=k or "", platz=platz or "",
                           text=text or ""))
    if bereich in ("alle", "fehler", "server"):
        from . import server_auftraege as sr
        for zeit, k, platz, art, text in _alle(
                db, f"SELECT to_char(zeit AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI:SS'), kuerzel, "
                    f"platz, art, meldung FROM {sr.AUFTRAEGE} WHERE zustand = '{sr.FEHLER}' ORDER BY id DESC "
                    f"LIMIT {int(grenze)}"):
            zeilen.append(dict(zeit=zeit, quelle="Dienst", art=art or "auftrag", kuerzel=k or "", platz=platz or "",
                               text=text or ""))
        for a in _alle_auftraege(db):
            if bereich == "fehler" and a["zustand"] != "fehler":
                continue
            zeilen.append(dict(zeit=(a["fertig"] or a["erstellt"] or "") + ":00", quelle="Dienst", art=a["art"],
                               kuerzel=a["wer"] or "", platz="", text=f"{a['zustand']}: {a['ergebnis'] or ''}"))
    if bereich in ("alle", "datenbank"):
        zeilen += datenbank_ereignisse(db)
    if bereich in ("alle", "installation"):
        info = sb.info_lesen(db.con)
        if info.get("eingerichtet"):
            zeilen.append(dict(zeit=str(info["eingerichtet"])[:19].replace("T", " "), quelle="Server",
                               art="installation", kuerzel="", platz="", text="Server eingerichtet"))
        if info.get("gehoben"):
            zeilen.append(dict(zeit=str(info["gehoben"])[:19].replace("T", " "), quelle="Server", art="update",
                               kuerzel=info.get("gehoben_von") or "", platz="",
                               text=f"Server auf Version {info.get('programm')} (Schema {info.get('schema')}) umgestellt"))
    if suche:
        s = suche.lower()
        zeilen = [z for z in zeilen if s in " ".join(str(v) for v in z.values()).lower()]
    zeilen.sort(key=lambda z: z["zeit"] or "", reverse=True)
    return zeilen[:grenze]


def _alle_auftraege(db):
    with contextlib.suppress(db_verbindung.DbFehler):
        return sd.auftraege(db, 50)
    return []


def datenbank_ereignisse(db):
    """Kennzahlen der Datenbank als Einträge (Stand jetzt): Konflikte, Deadlocks, Abbrüche, Temporärdateien,
    lange Abfragen, wartende Sperren."""
    jetzt = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    out = []
    r = _alle(db, "SELECT xact_commit, xact_rollback, deadlocks, conflicts, temp_files, "
                  "to_char(stats_reset AT TIME ZONE current_setting('TimeZone'), 'YYYY-MM-DD HH24:MI') "
                  "FROM pg_stat_database WHERE datname = current_database()")
    if r:
        c, rb, dl, kf, tmp, seit = r[0]
        out.append(dict(zeit=jetzt, quelle="Datenbank", art="kennzahlen", kuerzel="", platz="",
                        text=f"{c} Transaktionen bestätigt, {rb} zurückgerollt, {dl} Deadlocks, {kf} Konflikte, "
                             f"{tmp} Temporärdateien (seit {seit or 'Start'})"))
    r = _alle(db, "SELECT count(*) FILTER (WHERE wait_event_type = 'Lock'), count(*) FILTER (WHERE state = 'active' "
                  "AND now() - query_start > interval '5 seconds') FROM pg_stat_activity WHERE datname = "
                  "current_database()")
    if r:
        warten, lang = r[0]
        out.append(dict(zeit=jetzt, quelle="Datenbank", art="jetzt", kuerzel="", platz="",
                        text=f"{warten} Verbindungen warten auf eine Sperre, {lang} Abfragen laufen länger als 5 s"))
    return out


# ------------------------------------------------------------------------------------------------ Sicherungen
def sicherungen(db):
    pruefen(db)
    return sd.sicherungen_lesen(db)


def sichern(db, anlass="Verwaltung"):
    """Sicherung beim Server-Dienst anfordern. Ergebnis: Auftragsnummer."""
    pruefen(db)
    nr = sd.auftrag_anlegen(db, sd.A_SICHERN, dict(anlass=anlass))
    sm.protokollieren(db, "sicherung", f"Sicherung angefordert (Auftrag {nr})", str(nr))
    return nr


def auftraege(db):
    pruefen(db)
    return _alle_auftraege(db)


# ------------------------------------------------------------------------------------------------ Texte
def groesse(n):
    return sd._groesse(n)


def dauer(s):
    return sd._dauer(s)
