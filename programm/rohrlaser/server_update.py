"""Update des Servers mit Pflichtsicherung und Rückweg (Serverversion professionell ausbauen, Paket D, 29.11.2026).

Wenn ein Verwalter mit einer neueren Programmversion startet und „Server umstellen“ wählt, hebt das Programm die
zentrale Datenbank auf die neue Version (Datenpflege). Vorher gilt jetzt:

  1. Pflichtsicherung: Es muss eine gute Sicherung mit Rücksicherungsprobe da sein, die höchstens FRISCH_MIN Minuten
     alt ist. Sonst beauftragt das Programm den Server-Dienst (Anlass „vor-update“) und wartet, bis sie fertig ist.
     Ohne gute Sicherung wird nicht gehoben (Fehlermeldung mit dem Befehl für die Sicherung von Hand).
  2. Protokoll: Sicherung, Beginn und Ende des Hebens (oder Abbruch) stehen im Serverprotokoll (Art „update“) mit
     Version vorher/nachher, Schema und Dauer.
  3. Rückweg: „--server rollback“ spielt die letzte Sicherung „vor-update“ zurück (Datenbank, Ablage), danach sind
     Version und Schema wie vorher; die Arbeitsplätze gehen über das Update-Center auf die vorige Version zurück.

Die Arbeitsplätze selbst: ältere Versionen öffnen nach dem Heben nur zum Ansehen oder gar nicht (anderes Schema)
und werden zum Update aufgefordert; das regelt server_betrieb.zustand_bestimmen.
"""
import datetime
import time
from pathlib import Path

from . import server_betrieb as sb
from . import server_dienst as sd

ANLASS = "vor-update"
FRISCH_MIN = 15
WARTEN_S = 600
START_S = 120           # nimmt der Server-Dienst die Sicherung so lange nicht an: Notsicherung am Arbeitsplatz


class UpdateFehler(sb.ServerFehler):
    pass


def _zeit(text):
    try:
        return datetime.datetime.fromisoformat(str(text)[:19])
    except (TypeError, ValueError):
        return None


def frische_sicherung(info, minuten=FRISCH_MIN, jetzt=None):
    """Zeitpunkt der letzten guten Sicherung (Serverinfo), wenn sie höchstens minuten alt ist, sonst None."""
    gut = _zeit(info.get("sicherung_gut"))
    jetzt = jetzt or datetime.datetime.now()
    if gut is None or (jetzt - gut).total_seconds() > minuten * 60 or info.get("sicherung_probe") not in (None, "ok"):
        return None
    return gut


def _protokoll(db, text, objekt=""):
    from . import server_mehrplatz as sm
    sm.protokollieren(db, "update", text, objekt)


def vor_heben_sichern(db, version, warten_s=None, melden=None, schlafen=time.sleep):
    """Pflichtsicherung vor dem Heben (Verwalter). Ergebnis: Text (welche Sicherung). UpdateFehler ohne Sicherung."""
    s = getattr(db, "server", None)
    if s is None or not s.verwalter:
        raise UpdateFehler("Den Server darf nur ein Verwalter umstellen.")
    melden = melden or (lambda _t: None)
    warten_s = WARTEN_S if warten_s is None else warten_s
    info = sb.info_lesen(db.con)
    gut = frische_sicherung(info)
    if gut is not None:
        text = f"Sicherung von {gut:%H:%M} Uhr (Probe gut) genügt"
        _protokoll(db, f"Update {info.get('programm')} → {version}: {text}")
        return text
    with db.con:                        # Tabellen des Dienstes auch auf einem Server älterer Version
        sd.einrichten(db.con)
    nr = sd.auftrag_anlegen(db, sd.A_SICHERN, dict(anlass=ANLASS))
    melden(f"Sicherung vor dem Update beim Server-Dienst angefordert (Auftrag {nr}) …")
    _protokoll(db, f"Update {info.get('programm')} → {version}: Sicherung angefordert (Auftrag {nr})", str(nr))
    ende = time.monotonic() + warten_s
    start_bis = time.monotonic() + START_S if START_S < warten_s else None
    while True:
        a = next((x for x in sd.auftraege(db, 50) if int(x["id"]) == nr), None)
        if a and a["zustand"] == "neu" and start_bis is not None and time.monotonic() >= start_bis:
            # Echttest 29.11.2026 (0.9.570 → 0.9.571): der Dienst nahm den Auftrag nicht an, erst ein Neustart half.
            # Jetzt nach START_S die Sicherung selbst machen statt 10 min zu warten und in den Lesemodus zu fallen.
            return notsicherung(db, info, version, nr, melden)
        if a and a["zustand"] == "fertig":
            _protokoll(db, f"Update {info.get('programm')} → {version}: {a['ergebnis']}", str(nr))
            return a["ergebnis"]
        if a and a["zustand"] == "fehler":
            raise UpdateFehler(f"Die Sicherung vor dem Update ist misslungen ({a['ergebnis']}). Der Server bleibt auf "
                               f"Version {info.get('programm')}.")
        if time.monotonic() >= ende:
            raise UpdateFehler(
                f"Der Server-Dienst hat die Sicherung vor dem Update nicht innerhalb von {max(1, round(warten_s / 60))} min "
                "gemacht. Läuft am Server die Aufgabe „Rohrlaser-Server Rechner“ mit der neuen Version? Sonst am "
                f"Server sichern: Server sichern --ordner <Server-Ordner> --anlass {ANLASS}, dann innerhalb von "
                f"{FRISCH_MIN} min erneut starten. Der Server bleibt bis dahin auf Version {info.get('programm')}.")
        schlafen(2.0)


def notsicherung(db, info, version, nr, melden):
    """Sicherung vor dem Update am Arbeitsplatz (PostgreSQL-Abbild mit pg_dump über die Verwalter-Verbindung, geprüft
    auf Vollständigkeit), wenn der Server-Dienst den Auftrag nicht annimmt. Ergebnis: Text; UpdateFehler sonst."""
    from . import pg_abbild
    with db.con:                        # Auftrag zurücknehmen, damit der Dienst ihn später nicht doch noch macht
        db.con.execute(f"UPDATE {sd.AUFTRAEGE} SET zustand = 'fehler', ergebnis = ?, fertig = now() WHERE id = ? "
                       "AND zustand = 'neu'", ("nicht angenommen – Sicherung am Arbeitsplatz", nr))
    ordner = Path(db.pfad).resolve().parent / "Sicherung"
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / f"server_{datetime.datetime.now():%Y-%m-%d_%H%M%S}_{ANLASS}.db"
    melden(f"Server-Dienst nimmt die Sicherung nicht an: Sicherung an diesem Arbeitsplatz ({ziel.parent}) …")
    try:
        abbild = pg_abbild.erstellen(db.con, ziel)
    except OSError as e:                # pg_abbild.AbbildFehler gehört dazu
        raise UpdateFehler(
            f"Der Server-Dienst hat die Sicherung vor dem Update nicht angenommen, und die Sicherung an diesem "
            f"Arbeitsplatz ist misslungen ({e}). Bitte am Server die Aufgabe „Rohrlaser-Server Rechner“ neu starten. "
            f"Der Server bleibt bis dahin auf Version {info.get('programm')}.") from e
    text = (f"Server-Dienst nahm die Sicherung nicht an; Sicherung am Arbeitsplatz {abbild} (geprüft vollständig). "
            "Bitte am Server die Aufgabe „Rohrlaser-Server Rechner“ prüfen.")
    _protokoll(db, f"Update {info.get('programm')} → {version}: {text}", str(nr))
    return text


def heben_beginnen(db, version, schema):
    """Protokoll vor der Datenpflege. Ergebnis: Startzeit (für heben_ende)."""
    info = sb.info_lesen(db.con)
    _protokoll(db, f"Update {info.get('programm')} (Schema {info.get('schema')}) → {version} (Schema {schema}) "
                   "beginnt")
    return time.monotonic(), info.get("programm"), info.get("schema")


def heben_ende(db, start, version, schema, fehler=None):
    t0, vorher, schema_vorher = start
    dauer = time.monotonic() - t0
    if fehler is None:
        _protokoll(db, f"Update {vorher} → {version} (Schema {schema_vorher} → {schema}) fertig in {dauer:.0f} s")
    else:
        _protokoll(db, f"Update {vorher} → {version} ABGEBROCHEN nach {dauer:.0f} s: {fehler}. Rückweg: Server "
                       "rollback --ordner <Server-Ordner>")


# ------------------------------------------------------------------------------------------------ Rückweg
def letzte_vor_update(server):
    """Neueste gute Sicherung vor einem Update (oder None): Anlass vor-update (Programm), vor_Update (von Hand, wie
    im IT-Handbuch) oder Update (Assistent, Art Update)."""
    from . import server_sicherung as ss
    for x in ss.sicherungen(server):            # neueste zuerst
        if x["gut"] and ist_vor_update(x.get("anlass")):
            return x
    return None


def ist_vor_update(anlass):
    a = str(anlass or "").lower().replace("_", "-")
    return a.startswith(ANLASS) or a == "update"


def rollback(server, datei=None, melden=print, mit_ablage=True):
    """Server auf den Stand vor dem letzten Update zurück (am Server-Rechner, Verwalter-Login lokal). Vorher wird der
    jetzige Stand noch gesichert (Anlass vor-rollback), damit auch der Rückweg umkehrbar ist. Ergebnis: dict(datei,
    vorher, nachher)."""
    from . import server_sicherung as ss
    x = dict(datei=Path(datei)) if datei else letzte_vor_update(server)
    if x is None:
        raise UpdateFehler("Keine gute Sicherung „vor-update“ gefunden (Liste: Server sicherungen).")
    server.starten()
    with server.programm_verbinden(sb.DATENBANK) as c:      # Daten nie als Superuser lesen (Systemaudit SA-02)
        vorher = sb.info_lesen(c)
    melden(f"Jetziger Stand (Version {vorher.get('programm')}, Schema {vorher.get('schema')}) wird noch gesichert …")
    ss.sichern(server, anlass="vor-rollback", melden=lambda t: melden("  " + str(t)))
    melden(f"Rückweg auf {Path(x['datei']).name} …")
    ss.zurueckholen(server, x["datei"], melden=melden, mit_ablage=mit_ablage)
    with server.programm_verbinden(sb.DATENBANK) as c:
        nachher = sb.info_lesen(c)
        from . import server_mehrplatz as sm
        sm.protokoll_tabelle(c)
        c.execute(f"INSERT INTO {sm.PROTOKOLL} (kuerzel, platz, art, objekt, text) VALUES (%s, %s, %s, %s, %s)",
                  ("", sb.platz(), "rollback", Path(x["datei"]).name,
                   f"Rückweg von Version {vorher.get('programm')} auf {nachher.get('programm')} (Schema "
                   f"{nachher.get('schema')})"))
    melden(f"Fertig: Server wieder auf Version {nachher.get('programm')} (Schema {nachher.get('schema')}). Die "
           "Arbeitsplätze im Update-Center auf diese Version zurückstellen (Vorige Version …).")
    return dict(datei=str(x["datei"]), vorher=vorher.get("programm"), nachher=nachher.get("programm"))
