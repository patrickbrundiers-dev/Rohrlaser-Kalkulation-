"""Lokale Daten per Knopfdruck auf den Server übertragen (Patrick 29.11.2026). Ohne Qt.

Bisher führte der Weg der lokalen Daten in den Server über IT-Handbuch 6.2: am PC exportieren, die Datei zum Server
tragen, dort in der Eingabeaufforderung „uebernehmen“ bzw. „dazunehmen“. Jetzt reicht am Arbeitsplatz (im
Serverbetrieb, als Verwalter) ein Knopf unter Datei → Datenbank:

1. Arbeitsplatz (uebertragen): die lokalen Daten dieses PCs (PostgreSQL im Ordner Daten/pg, unverändert seit dem
   Umstellen) werden auf den Stand dieser Programmversion gebracht und in eine SQLite-Datei geschrieben. Einstellungen
   je Arbeitsplatz und je Benutzer (Ordner, Ansicht, Signatur …) bekommen dabei ihre Namen im Serverbetrieb
   (@platz:<Platz>:…, @benutzer:<Kürzel>:…), damit sie nicht zu Firmenwerten werden. Die Datei kommt mit Prüfsumme in
   die Ablage am Server (<Ablage>/_Uebernahme) und als Auftrag „uebernahme“ in die Auftragstabelle.
2. Server (Rechner-Dienst, ausfuehren): prüft Prüfsumme und Recht (Verwalter), sichert den Stand des Servers und
   übernimmt: ist der Server leer, ALLES (server_uebernahme.uebernehmen: alle Tabellen in einer Transaktion, danach
   Zeile für Zeile verglichen, bei Abweichung zurückgerollt); sonst die eigenen Angebote dieses PCs
   (server_uebernahme.dazunehmen mit dem Kürzel: vorhandene ersetzt, neue angelegt, jedes verglichen; gleiche Nummer
   bei einem anderen Angebot wird nie überschrieben, sondern gemeldet) samt den Einstellungen dieses Platzes.
   Fortschritt und Lebenszeichen laufen dabei weiter, der Arbeitsplatz zeigt beides an.
3. Ergebnis: Bericht (Tabellen, Zeilen, Angebote, neu/ersetzt/gleich/Konflikt, Sicherung für den Rückweg).

Die lokalen Daten bleiben unverändert; zurück geht es mit „--server zurueckholen“ aus der Sicherung vor der
Übernahme.
"""
import contextlib
import datetime
import hashlib
import json
import shutil
import sqlite3
import tempfile
import threading
import time
from pathlib import Path

from . import server_betrieb as sb
from . import server_rechnen as sr

ART = "uebernahme"
EINGANG = "_Uebernahme"         # Unterordner der Ablage am Server
WARTEN_START_S = 120            # so lange darf der Auftrag auf den Rechner-Dienst warten


class UebertragenFehler(sb.ServerFehler):
    pass


# ------------------------------------------------------------------------------------------------ Arbeitsplatz
def lokal_vorhanden(merk_pfad):
    """Merkdatei des lokalen PostgreSQL dieses PCs (aus der Zeit vor dem Umstellen) oder None."""
    from . import datenspeicher
    m = datenspeicher.merkdatei_lesen(merk_pfad) or {}
    if m.get("art") != sb.ART:
        return None
    vorher = json.loads(m.get("vorher") or "{}")
    if vorher.get("art") != datenspeicher.POSTGRES or not (Path(merk_pfad).resolve().parent / "pg").exists():
        return None
    return vorher


def einstellungen_umbenennen(con, platz, kuerzel):
    """In der Exportdatei (sqlite3): Einstellungen je Arbeitsplatz/Benutzer auf ihre Namen im Serverbetrieb. Ergebnis:
    Anzahl umbenannt."""
    n = 0
    for name, wert in list(con.execute("SELECT name, wert FROM einstellungen WHERE name NOT LIKE '@%'")):
        b = sb.bereich(name)
        if b == "firma":
            continue
        neu = f"{sb.PLATZ_PRAEFIX}{platz}:{name}" if b == "platz" else f"{sb.BENUTZER_PRAEFIX}{kuerzel}:{name}"
        con.execute("DELETE FROM einstellungen WHERE name = ?", (neu,))
        con.execute("UPDATE einstellungen SET name = ? WHERE name = ?", (neu, name))
        n += 1
    con.commit()
    return n


def lokal_exportieren(merk_pfad, ziel, platz, kuerzel, melden=print):
    """Die lokalen Daten dieses PCs nach ziel (SQLite). Ergebnis: dict(angebote, tabellen, umbenannt)."""
    from . import datenspeicher, db_kopie, db_verbindung
    from .datenbank import Datenbank
    if lokal_vorhanden(merk_pfad) is None:
        raise UebertragenFehler("Auf diesem PC gibt es keine lokalen Daten aus der Zeit vor dem Serverbetrieb.")
    ordner = Path(merk_pfad).resolve().parent
    melden("Lokale Datenbank dieses PCs starten …")
    s = datenspeicher.server(merk_pfad)         # wie beim Einzelplatz: Rechte, Selbstheilung
    try:
        melden("Lokale Daten auf den Stand dieser Programmversion bringen …")
        with tempfile.TemporaryDirectory() as tmp:     # eigener Pfad: nichts neben die Merkdatei schreiben
            d = Datenbank(Path(tmp) / "lokal.db", verbindung=db_verbindung.PostgresVerbindung(s.zugang(),
                                                                                             s.passwort()))
            d.schliessen()
        melden("Lokale Daten in eine Übertragungsdatei schreiben …")
        v = db_verbindung.PostgresVerbindung(s.zugang(), s.passwort(), zeitlimit_ms=0)
        try:
            con = db_verbindung.KompatVerbindung(v)
            z = sqlite3.connect(ziel)
            try:
                db_kopie.pg_nach_sqlite(con, z)
                umbenannt = einstellungen_umbenennen(z, platz, kuerzel)
                angebote = int(z.execute("SELECT count(*) FROM angebote").fetchone()[0])
                tabellen = int(z.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0])
            finally:
                z.close()
        finally:
            with contextlib.suppress(Exception):
                v.schliessen()
    finally:
        with contextlib.suppress(Exception):
            datenspeicher._server.pop(ordner, None)
            s.stoppen()
    return dict(angebote=angebote, tabellen=tabellen, umbenannt=umbenannt)


def _sha256(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ablegen(datei, ablage, platz):
    """Übertragungsdatei in die Ablage am Server kopieren (erst .neu, dann umbenennen). Ergebnis: Pfad relativ."""
    stempel = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    sauber = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(platz or "PC"))[:40]
    rel = f"{EINGANG}/{sauber}_{stempel}.db"
    ziel = Path(ablage) / rel
    ziel.parent.mkdir(parents=True, exist_ok=True)
    neu = ziel.with_name(ziel.name + ".neu")
    shutil.copyfile(datei, neu)
    neu.replace(ziel)
    return rel


def vorbereiten(db):
    """Prüfungen im Hauptfenster (mit dessen Verbindung): Serverbetrieb, Verwalter, Ablage, Rechner-Dienst, lokale
    Daten. Ergebnis: Zugang für uebertragen() (ohne Datenbank-Objekt, für einen eigenen Thread)."""
    from . import VERSION
    if db.server is None:
        raise UebertragenFehler("Dieser Arbeitsplatz arbeitet nicht mit dem Server.")
    if not db.server.verwalter:
        raise UebertragenFehler("Übertragen dürfen nur Verwalter (Recht verwalter am Server).")
    if lokal_vorhanden(db.pfad) is None:
        raise UebertragenFehler("Auf diesem PC gibt es keine lokalen Daten aus der Zeit vor dem Serverbetrieb.")
    z = sr.zugang(db)
    if z is None:
        raise UebertragenFehler("Die Ablage am Server ist von diesem PC aus nicht erreichbar (Datei → Datenbank → "
                                "Ablage am Server …).")
    if not sr.rechner_da(db.con.v.con, VERSION):
        raise UebertragenFehler(f"Der Server-Dienst (Aufgabe „Rohrlaser-Server Rechner“) mit Version {VERSION} läuft "
                                "nicht. Bitte am Server starten oder den Einrichtungs-Assistenten ausführen.")
    return dict(z, merk_pfad=str(db.pfad))


def uebertragen(z, melden=None, fortschritt=None, abbruch=None, warten_start_s=WARTEN_START_S, pause_s=0.5):
    """Knopf „Lokale Daten auf den Server übertragen …“ (z aus vorbereiten): exportieren, ablegen, Auftrag, warten.
    melden(text); fortschritt(fertig, gesamt, text); abbruch() -> True bricht ab, solange der Server noch nicht
    angefangen hat. Ergebnis: Bericht (dict) vom Server; UebertragenFehler sonst."""
    from . import VERSION
    melden = melden or (lambda _t: None)
    with tempfile.TemporaryDirectory() as tmp:
        datei = Path(tmp) / "uebertragen.db"
        if abbruch is not None and abbruch():
            raise UebertragenFehler("abgebrochen, am Server wurde nichts geändert")
        info = lokal_exportieren(z["merk_pfad"], datei, z["platz"], z["kuerzel"], melden)
        melden(f"{info['angebote']} Angebote, {info['tabellen']} Tabellen exportiert; Datei in die Ablage am Server …")
        pruef = _sha256(datei)
        if abbruch is not None and abbruch():
            raise UebertragenFehler("abgebrochen, am Server wurde nichts geändert")
        rel = ablegen(datei, z["ablage"], z["platz"])
    con = sr._pg(z)
    try:
        auftrag = sr.einreichen(con, [rel], ["--sha256", pruef, "--kuerzel", z["kuerzel"], "--platz", z["platz"]],
                                False, VERSION, z["kuerzel"], z["platz"], art=ART, ablage=z["ablage"])
        melden("Übertragung an den Server übergeben; der Server sichert zuerst seinen Stand …")
        start = time.monotonic()
        while True:
            d = sr.zustand(con, auftrag)
            if d is None:
                raise UebertragenFehler("Auftrag am Server verschwunden.")
            if fortschritt is not None:
                fortschritt(int(d["fortschritt"] or 0), int(d["gesamt"] or 0),
                            d.get("text") or ("wartet auf den Server-Dienst …" if d["zustand"] == sr.NEU else ""))
            if d["zustand"] == sr.FERTIG:
                return bericht_lesen(d.get("meldung"))
            if d["zustand"] in (sr.FEHLER, sr.ABGEBROCHEN):
                b = bericht_lesen(d.get("meldung"))
                raise UebertragenFehler(b.get("abbruch") or d.get("meldung") or d["zustand"])
            if d.get("verwaist"):
                raise UebertragenFehler("Der Server-Dienst antwortet nicht mehr. Ergebnis später unter Datei → Datenbank "
                                        "prüfen (Protokoll am Server); die Sicherung vor der Übernahme liegt am Server.")
            if d["zustand"] == sr.NEU:
                if abbruch is not None and abbruch():
                    sr.abbrechen(con, auftrag)
                    raise UebertragenFehler("abgebrochen, am Server wurde nichts geändert")
                if time.monotonic() - start > warten_start_s:
                    sr.abbrechen(con, auftrag)
                    raise UebertragenFehler("Der Server-Dienst hat den Auftrag nicht angenommen.")
            time.sleep(pause_s)
    finally:
        with contextlib.suppress(Exception):
            con.schliessen()


def bericht_lesen(meldung):
    try:
        b = json.loads(meldung or "")
        return b if isinstance(b, dict) else {}
    except (TypeError, ValueError):
        return {}


def bericht_text(b):
    """Mehrzeiliger Text zum Bericht."""
    z = []
    if b.get("art") == "alles":
        z.append(f"Alle Daten übernommen: {b.get('tabellen', 0)} Tabellen, {b.get('zeilen', 0)} Zeilen, "
                 f"{b.get('angebote', 0)} Angebote. Danach Tabelle für Tabelle verglichen: alles gleich.")
    else:
        z.append(f"Eigene Angebote ({b.get('kuerzel', '')}): {len(b.get('neu') or [])} neu, "
                 f"{len(b.get('ersetzt') or [])} ersetzt, {len(b.get('gleich') or [])} schon gleich; jedes danach "
                 "mit der Quelle verglichen.")
        if b.get("konflikt"):
            z.append("NICHT übernommen, die Nummer gehört am Server einem anderen Angebot: "
                     + ", ".join(b["konflikt"][:20]) + (" …" if len(b["konflikt"]) > 20 else "")
                     + ". Am PC eine neue Fassung/Nummer anlegen und erneut übertragen.")
        if b.get("fehler"):
            z.append("ABWEICHUNG nach dem Einlesen bei: " + ", ".join(b["fehler"][:20]))
        if b.get("einstellungen"):
            z.append(f"{b['einstellungen']} Einstellungen dieses Arbeitsplatzes übernommen.")
        z.append("Kunden, Stammdaten und Firmeneinstellungen am Server blieben unverändert (am Server standen schon "
                 "Angebote).")
    if b.get("sicherung"):
        z.append(f"Rückweg: Sicherung des Servers vor der Übernahme {b['sicherung']}.")
    return "\n".join(z)


# ------------------------------------------------------------------------------------------------ Server
def _args(liste):
    out, it = {}, iter(liste or [])
    for k in it:
        if str(k).startswith("--"):
            out[k[2:]] = next(it, "")
    return out


@contextlib.contextmanager
def _herzschlag(rechner, auftrag):
    """Lebenszeichen über eine eigene Verbindung, solange eine lange Übernahme läuft."""
    stop = threading.Event()

    def lauf():
        c = None
        try:
            c = rechner.verbinden()
            while not stop.wait(sr.LEBENSZEICHEN_S):
                c.execute(f"UPDATE {sr.RECHNER} SET zeit = now(), auftrag = %s WHERE name = %s",
                          (auftrag, rechner.name))
        except Exception as e:      # noqa: BLE001 - ohne Herzschlag läuft die Übernahme trotzdem
            from . import protokoll
            protokoll.warnung(f"Übernahme: Lebenszeichen nebenher ausgefallen ({e})")
        finally:
            if c is not None:
                with contextlib.suppress(Exception):
                    c.close()
    t = threading.Thread(target=lauf, daemon=True)
    t.start()
    try:
        yield
    finally:
        stop.set()
        t.join(5)


def ausfuehren(rechner, a, server):
    """Auftrag „uebernahme“ am Server (vom Rechner-Dienst). Ergebnis: Endzustand."""
    from . import server_uebernahme as su
    rechner.lebenszeichen(a["id"], sofort=True)
    args = _args(a.get("args"))
    bericht = {}
    try:
        if server is None:
            raise UebertragenFehler("Rechner-Dienst ohne Server-Ordner (nur mit „--server rechnen“ am Server).")
        from . import server_rechnen
        try:                            # nur eine Datei in der Ablage (Systemaudit 29.11., SA-03)
            datei = server_rechnen.sichere_dateien(rechner.ablage, list(a.get("dateien") or [])[:1])[0]
        except server_rechnen.AuftragUngueltig as e:
            raise UebertragenFehler(f"Auftrag abgelehnt: {e}") from None
        if not datei.is_file():
            raise UebertragenFehler(f"Übertragungsdatei fehlt am Server: {datei}")
        if args.get("sha256") and _sha256(datei) != args["sha256"]:
            raise UebertragenFehler("Übertragungsdatei unterwegs verändert (Prüfsumme), bitte erneut übertragen.")
        # Wer den Auftrag gestellt hat, setzt die Datenbank selbst (Spalte login = session_user per Trigger), nicht
        # das Kürzel in den Angaben: das schreibt der Auftraggeber selbst hinein, auch jemand mit Leserecht im Namen
        # eines Verwalters (Systemaudit 29.11.2026, SA-04)
        from . import server_fernupdate
        login = server_fernupdate.login_verwalter(rechner._verbindung(), a["id"])
        kuerzel = str(args.get("kuerzel") or "").upper()
        if login is None or (kuerzel and sb.login_name(kuerzel) != login):
            raise UebertragenFehler(f"{kuerzel or '?'} ist am Server kein Verwalter (Auftrag von "
                                    f"{login or 'einem anderen Zugang'}).")
        kuerzel = sb.kuerzel_aus_login(login)

        def melden(text):
            rechner._setzen(a["id"], text=str(text)[:300])
        with _herzschlag(rechner, a["id"]):
            with su.verbinden(server) as con:
                leer = su._anzahl(con, "angebote") == 0
            if leer:
                melden("Server leer: alle Daten werden übernommen und danach verglichen …")
                r = su.uebernehmen(server, datei, melden=melden)
                bericht = dict(art="alles", tabellen=len(r["tabellen"]), zeilen=r["zeilen"], angebote=r["angebote"],
                               fremd=r["fremd"], sicherung=str(r["sicherung"]))
            else:
                def stand(i, n, nummer):
                    rechner._setzen(a["id"], fortschritt=i, gesamt=n, text=f"Angebot {nummer} ({i}/{n})")
                r = su.dazunehmen(server, datei, kuerzel, melden=melden, fortschritt=stand)
                bericht = dict(art="eigene", kuerzel=kuerzel, neu=r["neu"], ersetzt=r["ersetzt"], gleich=r["gleich"],
                               fehler=r["fehler"], konflikt=r["konflikt"], sicherung=str(r["sicherung"]),
                               einstellungen=platz_einstellungen(server, datei, args.get("platz"), kuerzel))
        ende = sr.FERTIG
        with contextlib.suppress(OSError):      # Daten stehen jetzt im Server, die Sicherung davor bleibt
            datei.unlink()
        if bericht.get("fehler"):
            ende, bericht["abbruch"] = sr.FEHLER, ("Abweichung nach dem Einlesen bei " + ", ".join(bericht["fehler"][:10])
                                                   + f"; Rückweg: Sicherung {bericht['sicherung']}")
    except Exception as e:      # noqa: BLE001 - jeder Fehler gehört in den Auftrag
        ende = sr.FEHLER
        bericht = dict(bericht, abbruch=str(e)[:500])
    rechner._setzen(a["id"], zustand=ende, fertig=sr._jetzt_sql(), meldung=json.dumps(bericht, ensure_ascii=False))
    rechner.lebenszeichen(None, sofort=True)
    rechner.ausgabe(f"Auftrag {a['id']} (Übernahme): {ende}")
    return ende


def platz_einstellungen(server, datei, platz, kuerzel):
    """Beim Dazunehmen: Einstellungen dieses Arbeitsplatzes und Benutzers (nur @platz:<platz>:…, @benutzer:<kürzel>:…)
    aus der Übertragungsdatei übernehmen; Firmenwerte am Server bleiben. Ergebnis: Anzahl."""
    from . import server_uebernahme as su
    if not platz and not kuerzel:
        return 0
    vor = [p for p in (f"{sb.PLATZ_PRAEFIX}{platz}:" if platz else "",
                       f"{sb.BENUTZER_PRAEFIX}{kuerzel}:" if kuerzel else "") if p]
    with su.quelle_oeffnen(datei) as (quelle, _info), su.verbinden(server) as con:
        zeilen = [(n, w) for n, w in quelle.execute("SELECT name, wert FROM einstellungen")
                  if any(str(n).startswith(p) for p in vor)]
        with con:
            for n, w in zeilen:
                con.execute("INSERT INTO einstellungen (name, wert) VALUES (?, ?) ON CONFLICT (name) DO UPDATE SET "
                            "wert = excluded.wert", (n, w))
    return len(zeilen)
