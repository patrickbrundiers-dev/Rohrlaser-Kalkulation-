"""PostgreSQL-Lebenszyklus am zentralen Server (Plan „Serverbetrieb robuster und besser“, Paket S9, Patrick 25.12.2026).

Kleine Versionen (16.x): kommen mit dem Server-Update (.rlupdate bringt pgsql\\bin mit); der Server läuft nach dem
nächsten Neustart mit der neuen Version, Daten bleiben unverändert. Welche Version läuft und welche die Programme
haben, zeigen Serververwaltung und Serverbericht (laufend kleiner als die Programme = Neustart ausstehend).

Hauptversion (16 → 17): vorbereitet, NICHT eingeschaltet. Der Weg ist geprüft (tests/test_server_pg_version.py,
mit PostgreSQL 17 in der automatischen Prüfung, sonst 16 → 16):

  1. Pflichtsicherung mit Rücksicherungsprobe (ohne gute Sicherung kein Wechsel);
  2. neuer Datenordner <Server-Ordner>/pg-neu mit den neuen Programmen (initdb wie beim Einrichten: Verwalter,
     scram-sha-256, UTF8, Locale C), Konfiguration, Zugangsregeln und Zertifikate vom alten Ordner;
  3. Server anhalten, pg_upgrade --check, dann pg_upgrade im Kopiermodus (der alte Ordner bleibt unberührt);
  4. Probe: der neue Ordner startet an einem freien Port nur auf 127.0.0.1, alle Tabellen mit Anzahl und
     Prüfsumme wie vor dem Wechsel; danach läuft wieder der alte Server (nur prüfen) …
  5. … oder (umstellen, erst wenn die Programme des Servers die neue Hauptversion haben, also nach dem Update, das
     sie mitbringt): pg → pg-<alt>-alt, pg-neu → pg, Server starten. Rückweg: „zurueck“ legt den alten Ordner
     wieder hin (Änderungen seit dem Wechsel stecken nur in Sicherung/WAL des neuen Ordners).

Ein-/Ausschalten macht nur Patrick (Update mit PostgreSQL 17 im Paket); bis dahin kann die IT nur prüfen.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import pg_lokal
from . import server_betrieb as sb

NEU = "pg-neu"
ALT_ENDUNG = "-alt"
PROBE_WARTEN_S = 120
MERKER = "hauptversion.json"        # im Server-Ordner: Stand des Wechsels (für zurueck)


class VersionFehler(sb.ServerFehler):
    pass


def programm_version(bin_ordner):
    """(Hauptversion, Text) der PostgreSQL-Programme in bin_ordner, z. B. (16, "16.13")."""
    r = pg_lokal._lauf([str(Path(bin_ordner) / pg_lokal._exe("pg_ctl")), "--version"], timeout=30)
    m = re.search(r"(\d+)(?:\.(\d+))?", r.stdout or "")
    if r.returncode != 0 or not m:
        raise VersionFehler(f"Version der Programme in {bin_ordner} nicht lesbar: {(r.stderr or r.stdout)[:200]}")
    return int(m.group(1)), m.group(0)


def daten_version(pg_ordner):
    """Hauptversion eines Datenordners (PG_VERSION) oder None."""
    try:
        return int((Path(pg_ordner) / "PG_VERSION").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def laufend(con):
    """Version des laufenden Servers (Text, z. B. "16.13") aus einer beliebigen Verbindung."""
    return str(con.execute("SHOW server_version").fetchone()[0]).split()[0]


def zustand(con, bin_ordner=None):
    """dict(laufend, programme, neustart, text) für Serververwaltung, Bericht und Lebenszeichen."""
    out = dict(laufend=laufend(con), programme=None, neustart=False)
    if bin_ordner is not None:
        try:
            out["programme"] = programm_version(bin_ordner)[1]
        except (VersionFehler, OSError):
            out["programme"] = None
    if out["programme"] and _num(out["programme"]) > _num(out["laufend"]):
        out["neustart"] = True
    out["text"] = (f"PostgreSQL {out['laufend']}" + (f" (Programme {out['programme']}: Neustart des Servers "
                                                      "ausstehend)" if out["neustart"] else ""))
    return out


def _num(t):
    return tuple(int(x) for x in re.findall(r"\d+", str(t))[:2]) or (0,)


def _initdb(server, neu_bin, ziel, alt_bin=None):
    benutzer, pw = server._verwalter()
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".pw", encoding="utf-8") as f:
        f.write(pw)
        pw_datei = f.name
    befehl = [str(Path(neu_bin) / pg_lokal._exe("initdb")), "-D", str(ziel), "-U", benutzer, "--pwfile", pw_datei,
              "-A", "scram-sha-256", "-E", "UTF8", "--locale=C", "--no-instructions"]
    if programm_version(neu_bin)[0] >= 18 and not _pruefsummen(server, alt_bin):
        befehl.append("--no-data-checksums")        # ab PostgreSQL 18 Vorgabe an; pg_upgrade braucht Gleichheit
    try:
        r = pg_lokal._lauf(befehl, timeout=600)
    finally:
        os.unlink(pw_datei)
    if r.returncode != 0:
        raise VersionFehler(f"initdb für die neue Version: {(r.stderr or r.stdout).strip()[:400]}")


def _pruefsummen(server, bin_ordner=None):
    r = pg_lokal._lauf([str(Path(bin_ordner or server.bin) / pg_lokal._exe("pg_controldata")), str(server.pg)],
                       timeout=60)
    m = re.search(r"checksum version:\s*(\d+)", r.stdout or "")
    return bool(m and int(m.group(1)))


def _konfiguration_uebernehmen(alt, neu):
    """postgresql.conf, postgresql.auto.conf, pg_hba.conf und Zertifikate (server.crt/key, root.crt) vom alten in
    den neuen Datenordner (pg_upgrade übernimmt nur die Daten)."""
    for n in ("postgresql.conf", "postgresql.auto.conf", "pg_hba.conf", "pg_ident.conf", "server.crt", "server.key",
              "root.crt", "ca.crt"):
        q = Path(alt) / n
        if q.is_file():
            shutil.copy2(q, Path(neu) / n)


def _pg_upgrade(server, alt_bin, neu_bin, neu, pruefen_nur, melden):
    benutzer, pw = server._verwalter()
    arbeit = Path(server.daten) / "pg_upgrade"
    arbeit.mkdir(exist_ok=True)
    befehl = [str(Path(neu_bin) / pg_lokal._exe("pg_upgrade")), "-b", str(alt_bin), "-B", str(neu_bin),
              "-d", str(server.pg), "-D", str(neu), "-U", benutzer, "-p", str(pg_lokal._freier_port()),
              "-P", str(pg_lokal._freier_port())]
    if pruefen_nur:
        befehl.append("--check")
    umgebung = dict(os.environ, PGPASSWORD=pw)
    r = pg_lokal._lauf(befehl, cwd=str(arbeit), env=umgebung, timeout=7200)
    for z in (r.stdout or "").splitlines()[-12:]:
        if z.strip():
            melden("  " + z.strip())
    if r.returncode != 0:
        raise VersionFehler("pg_upgrade" + (" --check" if pruefen_nur else "") + " meldet einen Fehler: "
                            + ((r.stdout or "")[-600:] + (r.stderr or "")[-300:]).strip())


def _probe(server, neu_bin, neu, soll, melden):
    """Neuen Datenordner an einem freien Port nur auf 127.0.0.1 starten, Prüfwerte vergleichen, anhalten."""
    import psycopg
    from . import server_sicherung as ss
    port = pg_lokal._freier_port()
    pg_ctl = str(Path(neu_bin) / pg_lokal._exe("pg_ctl"))
    log = Path(server.daten) / "pg_upgrade" / "probe.log"
    opt = f"-p {port} -c listen_addresses=127.0.0.1 -c archive_mode=off -c ssl=off -c unix_socket_directories=''"
    # Ohne Pipes: unter Windows erbt der Server sonst die Ausgabe-Handles von pg_ctl (Warten hört nie auf).
    r = pg_lokal._lauf([pg_ctl, "start", "-D", str(neu), "-w", "-t", str(PROBE_WARTEN_S), "-l", str(log), "-o", opt],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=PROBE_WARTEN_S + 30)
    if r.returncode != 0:
        raise VersionFehler("Die neue Version startet nicht: " + log.read_text(encoding="utf-8",
                                                                             errors="replace")[-600:])
    try:
        benutzer, pw = server._verwalter()
        with psycopg.connect(host="127.0.0.1", port=port, user=benutzer, password=pw, dbname=sb.DATENBANK,
                             autocommit=True, connect_timeout=15) as con:
            version = laufend(con)
            with con.transaction():
                con.execute("SET TRANSACTION READ ONLY")
                ist = ss.pruefwerte(con)
    finally:
        pg_lokal._lauf([pg_ctl, "stop", "-D", str(neu), "-m", "fast", "-w"], timeout=120)
    abw = ss._vergleich(soll, ist)
    if abw:
        raise VersionFehler("Probe der neuen Version: Daten weichen ab: " + "; ".join(abw[:5]))
    melden(f"Probe: PostgreSQL {version} startet, {len(ist)} Tabellen mit Anzahl und Prüfsumme gleich.")
    return version


def wechseln(server, neu_bin, umstellen=False, melden=print):
    """Hauptversion prüfen (umstellen=False, Vorgabe: danach läuft wieder der alte Server, pg-neu bleibt zum
    Ansehen bis zum nächsten Lauf) oder umstellen. Ergebnis: dict(alt, neu, sicherung, probe, umgestellt)."""
    melden = melden or (lambda _t: None)
    from . import server_sicherung as ss
    neu_bin = Path(neu_bin)
    alt_bin = Path(server.bin)
    alt_major = daten_version(server.pg)
    neu_major, neu_text = programm_version(neu_bin)
    if alt_major is None:
        raise VersionFehler(f"Unter {server.pg} liegt kein Datenordner.")
    if neu_major < alt_major:
        raise VersionFehler(f"PostgreSQL {neu_text} ist älter als der Datenordner ({alt_major}).")
    if umstellen and programm_version(alt_bin)[0] != neu_major:
        raise VersionFehler(f"Umstellen erst, wenn die Programme des Servers PostgreSQL {neu_major} haben (Update mit "
                            f"der neuen Version); jetzt: {programm_version(alt_bin)[1]}. Bis dahin nur prüfen.")
    if umstellen:           # die laufenden Programme sind schon neu: die alten für pg_upgrade aus dem Merker
        alt_bin = Path(_merker(server).get("alt_bin") or "")
        if not (alt_bin / pg_lokal._exe("pg_ctl")).exists():
            raise VersionFehler("Für das Umstellen fehlt der Ordner mit den bisherigen Programmen (alt_bin im Merker "
                                f"{MERKER}): zuerst mit den bisherigen Programmen prüfen.")
    programme_server = server.bin
    server.bin = alt_bin            # Pflichtsicherung und Rückfall laufen mit den Programmen des Datenordners
    if not server.laeuft():
        server.starten()
    melden(f"Hauptversion {alt_major} → {neu_text}: Pflichtsicherung mit Probe …")
    s = ss.sichern(server, anlass="vor_Hauptversion", melden=melden)
    if not s.get("gut", True):
        raise VersionFehler("Die Pflichtsicherung hat die Probe nicht bestanden: kein Wechsel.")
    with server.programm_verbinden() as con:        # Prüfwerte mit dem Programmkonto (SA-02)
        soll = ss.pruefwerte(con)
    neu = Path(server.daten) / NEU
    if neu.exists():
        shutil.rmtree(neu)
    _initdb(server, neu_bin, neu, alt_bin)
    server.stoppen()
    try:
        _pg_upgrade(server, alt_bin, neu_bin, neu, True, melden)
        _pg_upgrade(server, alt_bin, neu_bin, neu, False, melden)
        _konfiguration_uebernehmen(server.pg, neu)
        version = _probe(server, neu_bin, neu, soll, melden)
    except BaseException:
        server.starten()            # der alte Ordner ist unberührt: Server läuft weiter wie vorher
        raise
    out = dict(alt=alt_major, neu=version, sicherung=str(s.get("datei") or ""), probe=True, umgestellt=False)
    if not umstellen:
        _merker_schreiben(server, dict(geprueft=datetime.datetime.now().isoformat(timespec="seconds"),
                                       alt_bin=str(alt_bin), neu_bin=str(neu_bin), neu=version, alt=alt_major))
        server.starten()
        melden(f"Geprüft: Wechsel auf PostgreSQL {version} geht (Probe gut). Der Server läuft weiter mit "
               f"Version {alt_major}; eingeschaltet wird der Wechsel erst mit dem Update, das die neue Version "
               "mitbringt.")
        return out
    alt_ordner = server.pg.with_name(f"{server.pg.name}-{alt_major}{ALT_ENDUNG}")
    if alt_ordner.exists():
        raise VersionFehler(f"{alt_ordner} gibt es schon: bitte erst ansehen und wegräumen.")
    os.replace(server.pg, alt_ordner)
    os.replace(neu, server.pg)
    server.bin = programme_server
    _merker_schreiben(server, dict(_merker(server), umgestellt=datetime.datetime.now().isoformat(timespec="seconds"),
                                   alt_ordner=str(alt_ordner)))
    server.starten()
    out["umgestellt"] = True
    melden(f"Umgestellt auf PostgreSQL {version}. Alter Datenordner (Rückweg): {alt_ordner}.")
    return out


def zurueck(server, alt_bin=None, melden=print):
    """Rückweg nach dem Umstellen: neuer Ordner → pg-<neu>-zurueckgestellt, alter Ordner wieder pg. Die Programme
    müssen dann die alte Hauptversion haben (alt_bin: Ordner mit ihnen, wenn der Server sonst die neuen nimmt)."""
    melden = melden or (lambda _t: None)
    m = _merker(server)
    alt_ordner = Path(m.get("alt_ordner") or "")
    if not m.get("umgestellt") or not (alt_ordner / "PG_VERSION").exists():
        raise VersionFehler("Kein Wechsel zum Zurücknehmen gefunden (Merker oder alter Datenordner fehlt).")
    server.stoppen()
    weg = server.pg.with_name(f"{server.pg.name}-{daten_version(server.pg)}-zurueckgestellt-"
                              f"{datetime.datetime.now():%Y%m%d_%H%M%S}")
    os.replace(server.pg, weg)
    os.replace(alt_ordner, server.pg)
    if alt_bin:
        server.bin = Path(alt_bin)
    _merker_schreiben(server, dict(m, umgestellt=None, zurueck=datetime.datetime.now().isoformat(timespec="seconds"),
                                   zurueckgestellt=str(weg)))
    server.starten()
    melden(f"Zurückgestellt auf den alten Datenordner (Version {daten_version(server.pg)}); der neue liegt in {weg}.")
    return weg


def _merker(server):
    try:
        return json.loads((Path(server.daten) / MERKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _merker_schreiben(server, d):
    p = Path(server.daten) / MERKER
    tmp = p.with_name(p.name + ".neu")
    tmp.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)
