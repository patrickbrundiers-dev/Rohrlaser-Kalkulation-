"""WAL-Archiv und Rücksicherung auf einen Zeitpunkt (Plan „Serverbetrieb robuster“, Paket S1, Patrick 25.12.2026).

Bis 0.9.829 sicherte der Server zweimal am Tag (pg_dump 12:30 und 22:30); ein Plattendefekt um 12:00 kostete die Arbeit
seit dem Vorabend. Jetzt (Entscheidung E1):

1. PostgreSQL legt jede fertige WAL-Datei (Änderungsprotokoll, 16 MB, spätestens alle ARCHIV_TIMEOUT) über
   ``archive_command`` in ``<Server-Ordner>/WAL-Archiv`` ab (erst als .neu, dann umbenannt; liegt sie schon da, zählt
   sie nur, wenn sie Byte für Byte gleich ist).
2. Der Server-Dienst gibt die WAL-Dateien in jeder Runde an das zweite Ziel weiter (``<Ziel2>/WAL``, per SHA-256
   nachgeprüft) und löscht sie erst danach am Server: das Archiv liegt so nicht doppelt auf derselben Platte. Ohne
   zweites Ziel bleibt das Archiv am Server (schützt dann nur vor Bedienfehlern, nicht vor einem Plattendefekt;
   die Verwaltung warnt).
3. Einmal je BASIS_TAGE Tage (mit der abendlichen Sicherung) eine Basissicherung mit pg_basebackup (tar, gzip), mit
   Probe: Basissicherung + WAL in einen Probe-Ordner einspielen, starten, Tabellen zählen. Es bleiben BASIS_BEHALTEN
   Basissicherungen; WAL-Dateien vor der ältesten werden aufgeräumt.
4. Zeitpunkt: ``--server zurueckholen --zeitpunkt "2026-12-30 11:55"``: passende Basissicherung in einen Probe-Ordner,
   WAL bis zum Zeitpunkt nachspielen (zweiter PostgreSQL auf freiem Port, nur 127.0.0.1), daraus ein geprüftes Abbild
   wie bei jeder Sicherung, dann der bewährte Weg server_sicherung.zurueckholen (erst den jetzigen Stand sichern,
   neue Datenbank einspielen und prüfen, dann tauschen).
5. Die tägliche logische Sicherung bleibt nur noch um 22:30 (UHRZEITEN), damit nichts doppelt gesichert wird.
Ohne Qt.
"""
import datetime
import hashlib
import json
import os
import shutil
import socket
import subprocess
import tarfile
import time
from pathlib import Path

from . import pg_lokal
from . import server_betrieb as sb

ORDNER = "WAL-Archiv"           # im Server-Ordner (Annahmestelle von archive_command)
BASIS = "Basis"                 # im Sicherungsordner bzw. im zweiten Ziel
ZIEL2_WAL = "WAL"
ARCHIV_TIMEOUT = "5min"         # höchstens so viel Arbeit fehlt bei einem Plattendefekt
BASIS_TAGE = 7
BASIS_BEHALTEN = 2
RUECKSTAU_WARNEN = 2 * 1024 ** 3        # WAL-Rückstau am Server ab 2 GB: Warnung (Ampel S5, Ereignisprotokoll)
PROBE = "Zeitpunkt-Probe"       # Arbeitsordner für Rücksicherung und Probe im Server-Ordner
WAL_NAME = 24                   # Länge eines WAL-Dateinamens (Zeitleiste + Segment, hex)


class WalFehler(sb.ServerFehler):
    pass


def ordner(server):
    return Path(server.daten) / ORDNER


def _ist_wal(name):
    return len(name) == WAL_NAME and all(c in "0123456789ABCDEF" for c in name)


def _q(pfad):
    return str(pfad).replace("'", "''")


def archive_command(server, posix=None):
    """Befehl für archive_command: nie eine vorhandene, abweichende Datei überschreiben (PostgreSQL versucht es dann
    weiter und meldet den Fehler), atomar über .neu."""
    posix = (os.name != "nt") if posix is None else posix
    o = ordner(server)
    if posix:
        z = f"{o}/%f"
        return f"if [ -f '{z}' ]; then cmp -s '%p' '{z}'; else cp '%p' '{z}.neu' && mv '{z}.neu' '{z}'; fi"
    z = f"{o}\\%f"
    return (f'if exist "{z}" (fc /b "%p" "{z}" >NUL) else (copy /Y "%p" "{z}.neu" >NUL && '
            f'move /Y "{z}.neu" "{z}" >NUL)')


def restore_command(quellen, posix=None):
    """Befehl für restore_command: WAL-Datei aus der ersten Quelle, die sie hat."""
    posix = (os.name != "nt") if posix is None else posix
    if posix:
        return " || ".join(f"cp '{q}/%f' '%p'" for q in quellen)
    return " || ".join(f'copy /Y "{q}\\%f" "%p" >NUL' for q in quellen)


def soll(server):
    return dict(archive_mode="on", archive_command=archive_command(server), archive_timeout=ARCHIV_TIMEOUT)


def konfiguration(server):
    """Zeilen für postgresql.conf eines neuen Servers (ohne Nebenwirkung; den Ordner legt einrichten an)."""
    return "".join(f"{k} = '{_q(v)}'\n" for k, v in soll(server).items())


def nachziehen(con, server):
    """Bestehende Server: WAL-Archiv per ALTER SYSTEM einschalten (Verwalter). archive_mode wirkt erst nach dem
    nächsten Neustart des Servers. Ergebnis: Liste der geänderten Einstellungen."""
    ordner(server).mkdir(parents=True, exist_ok=True)
    _dienst_rechte(server)
    geaendert = []
    for k, v in soll(server).items():
        r = con.execute("SELECT setting FROM pg_settings WHERE name = %s", (k,)).fetchone()
        ist = None if r is None else str(r[0])
        if k == "archive_timeout":
            ist = {"300": "5min"}.get(ist, ist)
        if ist != v:
            con.execute(f"ALTER SYSTEM SET {k} = '{_q(v)}'")
            geaendert.append(k)
    if geaendert:
        con.execute("SELECT pg_reload_conf()")
    return geaendert


def _dienst_rechte(server):
    """Windows: der Datenbank-Dienst (NetworkService) muss in den Archivordner schreiben."""
    if os.name != "nt":
        return
    from . import server_dienst
    if server_dienst.dienst_da():
        server_dienst._lauf(["icacls", str(ordner(server)), "/grant", f"{server_dienst.DIENST_SID}:(OI)(CI)M", "/Q"])


def zustand(con, server=None):
    """Zustand des Archivs für Status, Bericht und Warnungen (ohne Netz außer dieser Verbindung)."""
    werte = dict(con.execute("SELECT name, setting FROM pg_settings WHERE name IN "
                             "('archive_mode', 'archive_command', 'archive_timeout')").fetchall())
    r = con.execute("SELECT archived_count, last_archived_wal, last_archived_time, failed_count, last_failed_wal, "
                    "last_failed_time FROM pg_stat_archiver").fetchone()
    neustart = bool(con.execute("SELECT count(*) FROM pg_settings WHERE pending_restart AND name = "
                                "'archive_mode'").fetchone()[0])
    z = dict(an=werte.get("archive_mode") == "on", neustart_noetig=neustart,
             archiviert=int(r[0] or 0), zuletzt=str(r[1] or ""), zuletzt_zeit=None if r[2] is None else str(r[2]),
             fehler=int(r[3] or 0), fehler_wal=str(r[4] or ""), fehler_zeit=None if r[5] is None else str(r[5]))
    z["haengt"] = bool(z["fehler_zeit"] and (z["zuletzt_zeit"] is None or z["fehler_zeit"] > z["zuletzt_zeit"]))
    if server is not None:
        z["rueckstau"] = rueckstau(server)
        z["warnen"] = z["rueckstau"] >= RUECKSTAU_WARNEN or z["haengt"]
    return z


def rueckstau(server):
    """Bytes am Server, die noch nicht beim zweiten Ziel sind (Archivordner) bzw. noch nicht archiviert
    (pg_wal/archive_status/*.ready)."""
    n = 0
    for p in (ordner(server).iterdir() if ordner(server).is_dir() else ()):
        if _ist_wal(p.name):
            try:
                n += p.stat().st_size
            except OSError:
                pass
    status = Path(server.pg) / "pg_wal" / "archive_status"
    try:
        n += 16 * 1024 ** 2 * sum(1 for p in status.iterdir() if p.suffix == ".ready")
    except OSError:
        pass
    return n


def text(z):
    if not z.get("an"):
        return "WAL-Archiv: aus" + (" (wird nach dem nächsten Neustart des Servers eingeschaltet)"
                                    if z.get("neustart_noetig") else "")
    t = f"WAL-Archiv: an, {z['archiviert']} Dateien archiviert"
    if z.get("zuletzt_zeit"):
        t += f", zuletzt {z['zuletzt_zeit'][:16]}"
    if z.get("haengt"):
        t += f" – FEHLER seit {z['fehler_zeit'][:16]} ({z['fehler_wal']})"
    if z.get("rueckstau"):
        t += f", Rückstau {z['rueckstau'] / 1024 ** 2:.0f} MB"
    return t


# ------------------------------------------------------------------------------------------------ zweites Ziel
def _sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _ziel2(server, ziel2=None):
    if ziel2 is None:
        from . import server_sicherung as ss
        try:
            ziel2 = ss.ziel2_lesen(server)
        except Exception:       # noqa: BLE001 - Server gerade nicht lesbar: dann nicht weitergeben
            return None
    return Path(ziel2) if ziel2 else None


def weitergeben(server, ziel2=None):
    """Archivierte WAL-Dateien zum zweiten Ziel kopieren (SHA-256 nachgeprüft) und erst danach am Server löschen.
    Ergebnis: dict(kopiert, fehler, ziel)."""
    z2 = _ziel2(server, ziel2)
    out = dict(kopiert=0, fehler="", ziel=str(z2 or ""))
    if z2 is None or not ordner(server).is_dir():
        return out
    from . import netzschutz
    try:
        netzschutz.pfad_pruefen(str(z2))
    except netzschutz.NachAussenGesperrt as e:
        out["fehler"] = str(e)
        return out
    ziel = z2 / ZIEL2_WAL
    try:
        ziel.mkdir(parents=True, exist_ok=True)
        for p in sorted(ordner(server).iterdir()):
            if not _ist_wal(p.name):
                continue
            z = ziel / p.name
            if not (z.exists() and _sha256(z) == _sha256(p)):
                tmp = z.with_name(z.name + ".neu")
                shutil.copyfile(p, tmp)
                if _sha256(tmp) != _sha256(p):
                    tmp.unlink()
                    raise WalFehler(f"{p.name} kam nicht unverändert am zweiten Ziel an (SHA-256).")
                os.replace(tmp, z)
            p.unlink()
            out["kopiert"] += 1
    except (OSError, WalFehler) as e:
        out["fehler"] = str(e)[:300]
    return out


def quellen(server, ziel2=None):
    """Ordner, in denen WAL-Dateien liegen können (Server zuerst)."""
    q = [ordner(server)]
    z2 = _ziel2(server, ziel2)
    if z2 is not None:
        q.append(z2 / ZIEL2_WAL)
    return q


# ------------------------------------------------------------------------------------------------ Basissicherung
def basis_ordner(server, ziel2=None):
    """Wo Basissicherungen liegen: am zweiten Ziel, sonst im Sicherungsordner des Servers."""
    z2 = _ziel2(server, ziel2)
    if z2 is not None:
        return z2 / BASIS
    from . import server_sicherung as ss
    return ss.ordner(server) / BASIS


def basen(server, ziel2=None):
    """[dict(ordner, zeit, start_wal, ende_wal, gut)] neueste zuerst, am zweiten Ziel und am Server (Basissicherungen
    von vor dem Eintragen des zweiten Ziels oder bei nicht erreichbarem Ziel)."""
    from . import server_sicherung as ss
    orte = [basis_ordner(server, ziel2), ss.ordner(server) / BASIS]
    out = []
    for d in (d for o in dict.fromkeys(orte) if o.is_dir() for d in o.iterdir()):
        try:
            m = json.loads((d / "basis.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append(dict(m, ordner=d))
    return sorted(out, key=lambda m: m.get("zeit", ""), reverse=True)


def basis_faellig(server, jetzt=None, ziel2=None):
    b = [m for m in basen(server, ziel2) if m.get("gut")]
    if not b:
        return True
    jetzt = jetzt or datetime.datetime.now()
    return (jetzt - datetime.datetime.fromisoformat(b[0]["zeit"])).total_seconds() >= (BASIS_TAGE - 0.5) * 86400


def _programm(server, name):
    from . import server_sicherung as ss
    return ss._programm(server, name)


def _lauf(befehl, pw, timeout=7200):
    from . import server_sicherung as ss
    r = pg_lokal._lauf(befehl, env=ss._umgebung(pw), timeout=timeout)
    if r.returncode != 0:
        raise WalFehler(f"{Path(befehl[0]).stem}: {(r.stderr or r.stdout).strip()[:400]}")
    return r


def basis_sichern(server, melden=print, ziel2=None, probe_=True):
    """Basissicherung mit pg_basebackup (tar, gzip, mit den WAL-Dateien bis zum Ende der Sicherung) und Probe.
    Liegt sie fertig im Sicherungsordner, wird sie zum zweiten Ziel kopiert und am Server gelöscht (nicht doppelt).
    Danach Aufräumen. Ergebnis: dict(ordner, gut, probe, geloescht_wal)."""
    melden = melden or (lambda _t: None)
    from . import server_sicherung as ss
    benutzer, pw = server._verwalter()
    jetzt = datetime.datetime.now()
    lokal = ss.ordner(server) / BASIS / f"basis_{jetzt:%Y-%m-%d_%H%M%S}"
    lokal.parent.mkdir(parents=True, exist_ok=True)
    with server.verwalter_verbinden() as con:
        start_wal = con.execute("SELECT pg_walfile_name(pg_current_wal_lsn())").fetchone()[0]
    t0 = time.monotonic()
    _lauf([_programm(server, "pg_basebackup"), "-h", "127.0.0.1", "-p", str(server.port), "-U", benutzer,
           "-D", str(lokal), "-Ft", "-z", "-X", "fetch", "--checkpoint=fast", "--label", f"rohrlaser {jetzt:%F %T}"],
          pw)
    with server.verwalter_verbinden() as con:
        con.execute("SELECT pg_switch_wal()")       # Ende der Sicherung gleich ins Archiv
        ende_wal = con.execute("SELECT pg_walfile_name(pg_current_wal_lsn())").fetchone()[0]
    mb = sum(p.stat().st_size for p in lokal.iterdir()) / 1e6
    merk = dict(zeit=jetzt.isoformat(timespec="seconds"), start_wal=start_wal, ende_wal=ende_wal, mb=round(mb, 1),
                dauer_s=round(time.monotonic() - t0, 1), gut=False, probe="")
    if probe_:
        try:
            p = _wiederherstellen(server, lokal, ziel=None, melden=melden, ziel2=ziel2)
            merk.update(gut=True, probe=f"eingespielt, {p['tabellen']} Tabellen, {p['zeilen']} Zeilen")
        except (WalFehler, OSError) as e:
            merk["probe"] = f"FEHLER: {e}"[:300]
    else:
        merk["gut"] = True
    (lokal / "basis.json").write_text(json.dumps(merk, indent=1, ensure_ascii=False), encoding="utf-8")
    ziel = lokal
    z2 = _ziel2(server, ziel2)
    if z2 is not None and merk["gut"]:
        try:
            ziel = _kopieren(lokal, z2 / BASIS / lokal.name)
            shutil.rmtree(lokal)
        except (OSError, WalFehler) as e:
            melden(f"Basissicherung: zweites Ziel {z2} nicht erreichbar ({e}); sie bleibt am Server.")
            ziel = lokal
    weg = aufraeumen(server, ziel2)
    melden(f"Basissicherung {lokal.name}: {mb:.1f} MB, {merk['dauer_s']:.0f} s, Probe: {merk['probe'] or 'aus'}"
           + (f"; {weg} ältere WAL-Dateien aufgeräumt" if weg else "") + ".")
    return dict(ordner=ziel, gut=merk["gut"], probe=merk["probe"], geloescht_wal=weg)


def _kopieren(quelle, ziel):
    tmp = ziel.with_name(ziel.name + ".neu")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    for p in quelle.iterdir():
        shutil.copyfile(p, tmp / p.name)
        if _sha256(tmp / p.name) != _sha256(p):
            raise WalFehler(f"{p.name} kam nicht unverändert an (SHA-256).")
    if ziel.exists():
        shutil.rmtree(ziel)
    os.replace(tmp, ziel)
    return ziel


def aufraeumen(server, ziel2=None, behalten=BASIS_BEHALTEN):
    """Basissicherungen über behalten hinaus löschen (gute zählen), danach WAL-Dateien vor der ältesten behaltenen
    (in allen Quellen). Ergebnis: Anzahl gelöschter WAL-Dateien."""
    alle = basen(server, ziel2)
    gute = [m for m in alle if m.get("gut")]
    if len(gute) < 1:
        return 0
    bleiben = gute[:behalten]
    grenze = min(m["start_wal"] for m in bleiben)[8:]      # Segment ohne Zeitleiste
    for m in alle:
        if m not in bleiben and m.get("zeit", "") < bleiben[-1]["zeit"]:
            shutil.rmtree(m["ordner"], ignore_errors=True)
    n = 0
    for q in quellen(server, ziel2):
        for p in (q.iterdir() if q.is_dir() else ()):
            if _ist_wal(p.name) and p.name[8:] < grenze:
                try:
                    p.unlink()
                    n += 1
                except OSError:
                    pass
    return n


# ------------------------------------------------------------------------------------------------ Zeitpunkt
def _freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _entpacken(basis, ziel):
    with tarfile.open(basis / "base.tar.gz") as t:
        t.extractall(ziel, filter="data")
    wal = basis / "pg_wal.tar.gz"
    if wal.exists():
        with tarfile.open(wal) as t:
            t.extractall(ziel / "pg_wal", filter="data")


def _zeit_text(zeitpunkt):
    """'2026-12-30 11:55' (Ortszeit des Servers) → Text mit Zeitzone für recovery_target_time."""
    if isinstance(zeitpunkt, str):
        zeitpunkt = datetime.datetime.fromisoformat(zeitpunkt.strip())
    if zeitpunkt.tzinfo is None:
        zeitpunkt = zeitpunkt.astimezone()
    return zeitpunkt, zeitpunkt.isoformat(sep=" ", timespec="seconds")


def basis_fuer(server, zeitpunkt=None, ziel2=None):
    """Neueste gute Basissicherung vor dem Zeitpunkt (None = neueste)."""
    for m in basen(server, ziel2):
        if not m.get("gut"):
            continue
        if zeitpunkt is None or datetime.datetime.fromisoformat(m["zeit"]).astimezone() <= zeitpunkt:
            return m
    return None


def _wiederherstellen(server, basis, ziel, melden, zeitpunkt=None, ziel2=None, warten_s=900):
    """Basissicherung + WAL in einem Probe-Ordner nachspielen (bis zum Zeitpunkt oder zum Ende des Archivs),
    zweiten PostgreSQL starten, Prüfwerte lesen; ziel: Pfad für ein Abbild (.pgdump mit .json und Zugängen) oder
    None (nur Probe). Ergebnis: dict(tabellen, zeilen, datei, soll, bis)."""
    import psycopg
    from . import server_sicherung as ss
    arbeit = Path(server.daten) / PROBE / f"{datetime.datetime.now():%Y%m%d_%H%M%S}"
    pgdir = arbeit / "pg"
    pgdir.mkdir(parents=True)
    port = _freier_port()
    benutzer, pw = server._verwalter()
    pg_ctl = _programm(server, "pg_ctl")
    gestartet = False
    try:
        _entpacken(Path(basis), pgdir)
        if os.name != "nt":
            os.chmod(pgdir, 0o700)
        (pgdir / "recovery.signal").write_text("", encoding="utf-8")
        # S8: auf einem neuen Server-Rechner (Server wiederherstellen) hat der Verwalter der Basissicherung das
        # Passwort des alten Servers. Die Probe-Instanz lauscht nur auf 127.0.0.1 an einem freien Port, ohne
        # Unix-Socket, und wird danach gelöscht: dort darf genau dieser Verwalter ohne Passwort herein.
        (pgdir / "pg_hba.conf").write_text(f"host all {benutzer} 127.0.0.1/32 trust\n", encoding="utf-8")
        z = [f"restore_command = '{_q(restore_command(quellen(server, ziel2)))}'",
             "archive_mode = 'off'", f"port = {port}", "listen_addresses = '127.0.0.1'",
             "recovery_target_action = 'promote'", "logging_collector = 'off'", "ssl = 'off'",
             "unix_socket_directories = ''"]
        if zeitpunkt is not None:
            z.append(f"recovery_target_time = '{_zeit_text(zeitpunkt)[1]}'")
        with open(pgdir / "postgresql.auto.conf", "a", encoding="utf-8") as f:
            f.write("\n# Rohrlaser: Rücksicherung auf Zeitpunkt / Probe (S1)\n" + "\n".join(z) + "\n")
        # Ohne Pipes (wie pg_lokal.LokalerServer.starten): unter Windows erbt der Server sonst die Ausgabe-Handles
        # von pg_ctl, und das Warten auf das Ende der Ausgabe hört nie auf. Meldungen stehen in start.log.
        r = pg_lokal._lauf([pg_ctl, "start", "-D", str(pgdir), "-w", "-t", str(warten_s), "-l",
                            str(arbeit / "start.log")], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=warten_s + 30)
        gestartet = r.returncode == 0
        if not gestartet:
            log = (arbeit / "start.log").read_text(encoding="utf-8", errors="replace")[-800:]
            raise WalFehler(f"Rücksicherung startet nicht: {log.strip()}")
        ende = time.monotonic() + warten_s
        while True:
            with psycopg.connect(host="127.0.0.1", port=port, user=benutzer, password=pw, dbname="postgres",
                                 autocommit=True, connect_timeout=10) as con:
                if not con.execute("SELECT pg_is_in_recovery()").fetchone()[0]:
                    break
            if time.monotonic() > ende:
                raise WalFehler("Rücksicherung: Nachspielen der WAL-Dateien dauert zu lange.")
            time.sleep(0.5)
        with psycopg.connect(host="127.0.0.1", port=port, user=benutzer, password=pw, dbname=sb.DATENBANK,
                             autocommit=True, connect_timeout=10) as con:
            bis = str(con.execute("SELECT coalesce(pg_last_xact_replay_timestamp(), now())").fetchone()[0])
            with con.transaction():
                con.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
                snapshot = con.execute("SELECT pg_export_snapshot()").fetchone()[0]
                werte = ss.pruefwerte(con)
                if ziel is not None:
                    _lauf([_programm(server, "pg_dump"), "-h", "127.0.0.1", "-p", str(port), "-U", benutzer,
                           "-d", sb.DATENBANK, "-Fc", "-Z", "6", f"--snapshot={snapshot}", "-f", str(ziel)], pw)
        if ziel is not None:
            ziel = Path(ziel)
            rollen = ss.neben(ziel, ".rollen.sql")
            _lauf([_programm(server, "pg_dumpall"), "-h", "127.0.0.1", "-p", str(port), "-U", benutzer,
                   "--roles-only", "-f", str(rollen)], pw)
            ss._schuetzen(ziel)
            ss._schuetzen(rollen)
            ss.rollen_verschluesseln(server, rollen)
            ss.neben(ziel, ".json").write_text(json.dumps(dict(
                zeit=datetime.datetime.now().isoformat(timespec="seconds"), anlass="zeitpunkt", datei=ziel.name,
                gut=True, abweichung=[], tabellen=werte, zeitpunkt=bis), indent=1, ensure_ascii=False),
                encoding="utf-8")
        melden(f"Nachgespielt bis {bis[:19]}: {len(werte)} Tabellen.")
        return dict(tabellen=len(werte), zeilen=sum(n for n, _h in werte.values()), datei=ziel, soll=werte, bis=bis)
    finally:
        if gestartet:
            pg_lokal._lauf([pg_ctl, "stop", "-D", str(pgdir), "-m", "fast", "-w"], timeout=120)
        shutil.rmtree(arbeit, ignore_errors=True)


def _bis_jetzt_archivieren(server, warten_s=30):
    """WAL-Datei wechseln und warten, bis genau diese Datei archiviert ist (pg_stat_archiver). Ohne das fehlt der
    Rücksicherung unter Last der letzte Eintrag nach dem Zeitpunkt, und sie endet vor dem Ziel."""
    with server.verwalter_verbinden() as con:
        datei = con.execute("SELECT pg_walfile_name(pg_switch_wal())").fetchone()[0]
        ende = time.monotonic() + warten_s
        while time.monotonic() < ende:
            zuletzt = con.execute("SELECT last_archived_wal FROM pg_stat_archiver").fetchone()[0]
            if zuletzt and zuletzt[:24] >= datei:
                return True
            time.sleep(0.2)
    return False


def auf_zeitpunkt(server, zeitpunkt, melden=print, ziel2=None, zurueckholen=True, **kw):
    """Server auf den Stand zum Zeitpunkt setzen (siehe oben). zurueckholen=False: nur das geprüfte Abbild
    schreiben (für die Verwaltung: erst ansehen). Ergebnis: Bericht von server_sicherung.zurueckholen bzw.
    dict(datei, bis)."""
    melden = melden or (lambda _t: None)
    from . import server_sicherung as ss
    zp, zp_text = _zeit_text(zeitpunkt)
    if zp > datetime.datetime.now().astimezone():
        raise WalFehler(f"Der Zeitpunkt {zp_text} liegt in der Zukunft.")
    b = basis_fuer(server, zp, ziel2)
    if b is None:
        raise WalFehler(f"Für {zp_text} gibt es keine Basissicherung davor (WAL-Archiv erst seit "
                        f"{(basen(server, ziel2) or [{}])[-1].get('zeit', 'nie')}). Bitte eine Sicherung wählen.")
    _bis_jetzt_archivieren(server)                  # alles bis jetzt ins Archiv (falls der Zeitpunkt kurz zurück liegt)
    melden(f"Rücksicherung auf {zp_text}: Basissicherung vom {b['zeit']}, WAL aus {', '.join(map(str, quellen(server, ziel2)))}.")
    ziel_ordner = ss.ordner(server)
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    datei = ziel_ordner / f"server_{datetime.datetime.now():%Y-%m-%d_%H%M%S}_zeitpunkt{ss.ENDUNG}"
    erg = _wiederherstellen(server, b["ordner"], datei, melden, zeitpunkt=zp, ziel2=ziel2)
    if not zurueckholen:
        return dict(datei=datei, bis=erg["bis"])
    return ss.zurueckholen(server, datei, melden=melden, **kw)
