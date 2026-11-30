"""Server vom Arbeitsplatz aus aktualisieren (Patrick 29.11.2026). Ohne Qt.

Bisher kam eine neue Programmversion nur mit dem Server-Setup am Server-Rechner auf den Server. Jetzt reicht am
Arbeitsplatz Datei → Serververwaltung → „Server aktualisieren …“ (Verwalter oder Entwickler-Ausweis):

* Quelle: normal NUR das Online-Update (dieselbe signierte Dateiliste wie das Update-Center der Arbeitsplätze). Im
  Entwicklermodus zusätzlich eine Update-Datei (.rlupdate) aus dem GitHub-Release, die der Arbeitsplatz mit Prüfsumme
  in die Ablage am Server legt (<Ablage>/_Update).
* Auftrag „server_update“ an den Rechner-Dienst des Servers (Tabelle server_rechenauftraege). Wer ihn eingereicht
  hat, setzt die Datenbank selbst (Spalte login = session_user per Trigger in server_rechnen.einrichten, vom
  Arbeitsplatz nicht änderbar); nur Mitglieder von rohrlaser_verwalter werden angenommen.
* Am Server: Dateiliste laden und prüfen (Signatur, Prüfsummen, nie älter als installiert: update.neuer), dann
  Pflichtsicherung (server_sicherung.sichern, Anlass „vor-update“, mit Rücksicherungsprobe), Pakete laden, Dateien
  austauschen (update.einspielen: alte Dateien nach _update/alt, Journal, bei Fehler alles zurück). Egal wie viele
  Versionen dazwischen liegen: getauscht wird jede Datei, die von der neuen Dateiliste abweicht.
* Neustart: ein eigener Windows-Prozess (Neustart.cmd) startet nach ein paar Sekunden den Dienst
  „Rohrlaser-Datenbank“ neu (nur wenn PostgreSQL-Dateien getauscht wurden) und die Aufgabe „Rohrlaser-Server
  Rechner“; der alte Rechner-Dienst beendet sich. Der Arbeitsplatz wartet, bis sich der Server mit der neuen Version
  meldet. Das Heben der Datenbank macht danach wie bisher der Verwalter beim Start der neuen Version
  (server_update.vor_heben_sichern).
* Rückweg: „Server rollback“ (Sicherung vor-update) und die alten Dateien in _update/alt bis zum nächsten Update.
"""
import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import server_betrieb as sb
from . import server_rechnen as sr

ART = "server_update"
EINGANG = "_Update"
DIENST = "Rohrlaser-Datenbank"
RECHNER_AUFGABE = "Rohrlaser-Server Rechner"
DOWNLOAD = "https://github.com/patrickbrundiers-dev/Rohrlaser-Updates/releases/download/download/Rohrlaser-Update.rlupdate"
WARTEN_NEU_S = 600              # so lange wartet der Arbeitsplatz auf den Server mit der neuen Version


class FernupdateFehler(sb.ServerFehler):
    pass


# ------------------------------------------------------------------------------------------------ Datenbank
def login_verwalter(con, auftrag):
    """Login des Auftrags, wenn er Verwalter (oder Entwickler mit Verwalterrechten) ist, sonst None."""
    r = con.execute(f"SELECT a.login, pg_has_role(a.login, '{sb.ROLLE_VERWALTER}', 'MEMBER') FROM {sr.AUFTRAEGE} a "
                    "JOIN pg_roles r ON r.rolname = a.login WHERE a.id = %s AND r.rolcanlogin", (auftrag,)).fetchone()
    return r[0] if r and r[1] else None


def server_version(con):
    """Version des Rechner-Dienstes am Server (letztes Lebenszeichen innerhalb DA_S) oder None."""
    r = con.execute(f"SELECT version FROM {sr.RECHNER} WHERE zeit > now() - interval '{sr.DA_S} seconds' "
                    "ORDER BY zeit DESC LIMIT 1").fetchone()
    return r[0] if r else None


def _versionstupel(v):
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return ()


# ------------------------------------------------------------------------------------------------ Arbeitsplatz
def _sha256(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def datei_pruefen(datei):
    """Update-Datei am Arbeitsplatz vorab prüfen (Aufbau, Signatur der Dateiliste). Ergebnis: Dateiliste."""
    from . import update, update_quellen
    with tempfile.TemporaryDirectory() as tmp:
        try:
            return update_quellen.DateiQuelle(datei, Path(tmp) / "x").liste()
        except update.UpdateFehler as e:
            raise FernupdateFehler(f"Die Update-Datei ist nicht in Ordnung: {e}") from e


def vorbereiten(db):
    """Prüfungen im Hauptfenster: Serverbetrieb, Verwalter, Ablage, Rechner-Dienst. Ergebnis: Zugang mit
    server_version."""
    if db.server is None:
        raise FernupdateFehler("Dieser Arbeitsplatz arbeitet nicht mit dem Server.")
    if not db.server.verwalter:
        raise FernupdateFehler("Den Server aktualisieren dürfen nur Verwalter oder der Entwickler.")
    z = sr.zugang(db)
    if z is None:
        raise FernupdateFehler("Die Ablage am Server ist von diesem PC aus nicht erreichbar (Datei → Datenbank → "
                               "Ablage am Server …).")
    v = server_version(db.con.v.con)
    if v is None:
        raise FernupdateFehler("Der Server-Dienst (Aufgabe „Rohrlaser-Server Rechner“) meldet sich nicht. Bitte am "
                               "Server starten oder den Einrichtungs-Assistenten ausführen.")
    if _versionstupel(v) < (0, 9, 576):
        raise FernupdateFehler(f"Der Server hat Version {v}; das Aktualisieren vom Arbeitsplatz aus kann er erst ab "
                               "0.9.576. Dieses eine Mal bitte das Server-Setup am Server ausführen.")
    return dict(z, server_version=v)


def online_stand():
    """Dateiliste des Online-Updates (geprüft) oder FernupdateFehler."""
    from . import update, update_quellen
    try:
        return update_quellen.InternetQuelle().liste()
    except update.UpdateFehler as e:
        raise FernupdateFehler(f"Online-Update nicht erreichbar: {e}") from e


def ablegen(datei, ablage):
    """Update-Datei in die Ablage am Server (erst .neu, dann umbenennen). Ergebnis: (Pfad relativ, sha256)."""
    rel = f"{EINGANG}/{Path(datei).stem[:40]}_{time.strftime('%Y-%m-%d_%H%M%S')}.rlupdate"
    ziel = Path(ablage) / rel
    ziel.parent.mkdir(parents=True, exist_ok=True)
    neu = ziel.with_name(ziel.name + ".neu")
    shutil.copyfile(datei, neu)
    neu.replace(ziel)
    return rel, _sha256(ziel)


def starten(z, datei=None, melden=None, fortschritt=None, abbruch=None, warten_neu_s=WARTEN_NEU_S, pause_s=1.0):
    """Server aktualisieren (z aus vorbereiten; datei: .rlupdate im Entwicklermodus, sonst online). Wartet, bis der
    Server mit der neuen Version läuft. Ergebnis: Bericht (dict); FernupdateFehler sonst."""
    melden = melden or (lambda _t: None)
    args = ["--quelle", "online"]
    dateien = []
    if datei is not None:
        datei_pruefen(datei)
        melden("Update-Datei in die Ablage am Server legen …")
        rel, pruef = ablegen(datei, z["ablage"])
        args, dateien = ["--quelle", "datei", "--sha256", pruef], [rel]
    con = sr._pg(z)
    try:
        auftrag = sr.einreichen(con, dateien, args + ["--zeit", str(time.time())], False, z["server_version"],
                                z["kuerzel"], z["platz"], art=ART, ablage=z["ablage"])
        melden("Auftrag an den Server übergeben …")
        while True:
            d = sr.zustand(con, auftrag)
            if d is None:
                raise FernupdateFehler("Auftrag am Server verschwunden.")
            if fortschritt is not None:
                fortschritt(int(d["fortschritt"] or 0), int(d["gesamt"] or 0), d.get("text") or "")
            if d["zustand"] == sr.FERTIG:
                bericht = _bericht(d.get("meldung"))
                break
            if d["zustand"] in (sr.FEHLER, sr.ABGEBROCHEN):
                b = _bericht(d.get("meldung"))
                raise FernupdateFehler(b.get("abbruch") or d.get("meldung") or d["zustand"])
            if d["zustand"] == sr.NEU and abbruch is not None and abbruch():
                sr.abbrechen(con, auftrag)
                raise FernupdateFehler("abgebrochen, am Server wurde nichts geändert")
            time.sleep(pause_s)
        if not bericht.get("neu_version") or bericht.get("nichts"):
            return bericht
        melden(f"Server startet mit Version {bericht['neu_version']} neu …")
        ende = time.monotonic() + warten_neu_s
        while time.monotonic() < ende:
            with contextlib.suppress(Exception):
                if sr.rechner_da(con.con, bericht["neu_version"]):
                    bericht["laeuft"] = True
                    return bericht
            time.sleep(pause_s * 3)
        bericht["laeuft"] = False
        return bericht
    finally:
        with contextlib.suppress(Exception):
            con.schliessen()


def _bericht(meldung):
    try:
        b = json.loads(meldung or "")
        return b if isinstance(b, dict) else {}
    except (TypeError, ValueError):
        return {}


def bericht_text(b):
    if b.get("nichts"):
        return f"Der Server ist schon auf dem neuesten Stand ({b.get('alt_version')})."
    z = [f"Server von {b.get('alt_version')} auf {b.get('neu_version')} aktualisiert: {b.get('dateien', 0)} Dateien "
         f"getauscht, {b.get('weg', 0)} entfernt" + (", Datenbank-Dienst neu gestartet" if b.get("pg") else "") + "."]
    if b.get("sicherung"):
        z.append(f"Sicherung vorher: {b['sicherung']} (Rückweg: Server rollback).")
    if b.get("laeuft") is False:
        z.append("Der Server-Dienst hat sich mit der neuen Version noch nicht gemeldet. Bitte am Server die Aufgabe "
                 "„Rohrlaser-Server Rechner“ prüfen.")
    elif b.get("laeuft"):
        z.append("Der Server-Dienst läuft mit der neuen Version. Beim nächsten Start der neuen Version hebt ein "
                 "Verwalter die Datenbank (mit Pflichtsicherung).")
    return "\n".join(z)


# ------------------------------------------------------------------------------------------------ Server
def programm_ordner():
    """Programmordner des laufenden Rechner-Dienstes (nur im installierten Programm)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    p = os.environ.get("RL_FERNUPDATE_ORDNER")      # Tests
    return Path(p) if p else None


def neustart_befehl(pg):
    """Zeilen von Neustart.cmd: kurz warten (der alte Dienst beendet sich), Dienst und Aufgabe neu starten."""
    z = ["@echo off", "timeout /t 5 /nobreak >nul"]
    if pg:
        z += [f'net stop "{DIENST}" /y', f'net start "{DIENST}"']
    z += [f'schtasks /end /tn "{RECHNER_AUFGABE}" >nul 2>&1', f'schtasks /run /tn "{RECHNER_AUFGABE}"']
    return z


def _neu_starten(ordner, pg, starten=None):
    """Neustart.cmd schreiben und losgelöst starten (Windows). starten(befehl) ersetzt Popen (Tests)."""
    datei = Path(ordner) / "_update" / "Neustart.cmd"
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text("\r\n".join(neustart_befehl(pg)) + "\r\n", encoding="cp1252")
    befehl = ["cmd.exe", "/c", str(datei)]
    if starten is not None:
        return starten(befehl)
    if os.name == "nt":
        subprocess.Popen(befehl, creationflags=getattr(subprocess, "DETACHED_PROCESS", 0x8)
                         | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
                         | getattr(subprocess, "CREATE_NO_WINDOW", 0), close_fds=True)
    return None


def _args(liste):
    out, it = {}, iter(liste or [])
    for k in it:
        if str(k).startswith("--"):
            out[k[2:]] = next(it, "")
    return out


def ausfuehren(rechner, a, server, ordner=None, starten=None):
    """Auftrag „server_update“ am Server (vom Rechner-Dienst). Ergebnis: Endzustand; nach einem Tausch setzt der
    Rechner rechner.beenden = True (der neue startet über Neustart.cmd)."""
    from . import VERSION, server_sicherung, update, update_quellen
    rechner.lebenszeichen(a["id"], sofort=True)
    args = _args(a.get("args"))
    bericht = dict(alt_version=VERSION)

    def melden(text, i=None, n=None):
        werte = dict(text=str(text)[:300])
        if i is not None:
            werte.update(fortschritt=i, gesamt=n)
        rechner._setzen(a["id"], **werte)
        rechner.lebenszeichen(a["id"])
    ende = sr.FEHLER
    try:
        ordner = Path(ordner) if ordner else programm_ordner()
        if ordner is None:
            raise FernupdateFehler("Der Rechner-Dienst läuft nicht aus einem installierten Programm.")
        if server is None:
            raise FernupdateFehler("Rechner-Dienst ohne Server-Ordner (nur mit „Server rechnen“ am Server).")
        if login_verwalter(rechner._verbindung(), a["id"]) is None:
            raise FernupdateFehler("Den Server aktualisieren dürfen nur Verwalter (Auftrag ohne Verwalterrecht).")
        with tempfile.TemporaryDirectory() as tmp:
            if args.get("quelle") == "datei":
                datei = rechner.ablage / a["dateien"][0]
                if not datei.is_file():
                    raise FernupdateFehler(f"Update-Datei fehlt am Server: {datei}")
                if _sha256(datei) != args.get("sha256"):
                    raise FernupdateFehler("Update-Datei unterwegs verändert (Prüfsumme), bitte erneut wählen.")
                quelle = update_quellen.DateiQuelle(datei, Path(tmp) / "datei")
            else:
                quelle = update_quellen.InternetQuelle()
            melden(f"Update prüfen ({quelle.text()}) …")
            online = quelle.liste()                     # Signatur und Aufbau geprüft
            lokal = update.lokale_liste(ordner)
            bericht["neu_version"] = online.get("version")
            if lokal is not None and not update.neuer(online, lokal):
                bericht["nichts"] = True
                ende = sr.FERTIG
                raise _Fertig
            plan = update.planen(ordner, online, lokal)
            if not plan["neu"] and not plan["weg"]:
                bericht["nichts"] = True
                ende = sr.FERTIG
                raise _Fertig
            update.platz_pruefen(ordner, plan)
            melden("Sicherung vor dem Update (mit Rücksicherungsprobe) …")
            ergebnis = server_sicherung.sichern(server, anlass="vor-update", melden=lambda t: melden(t))
            bericht["sicherung"] = str(ergebnis.get("datei") if isinstance(ergebnis, dict) else ergebnis)
            quelle.vorbereiten(online, plan)
            laden_fortschritt = lade_fortschritt(online, plan, melden)
            neu_ordner = update.laden(ordner, quelle.adresse(), online, plan, fortschritt=laden_fortschritt,
                                      melden=lambda t: melden(t))
            melden("Programmdateien austauschen …")
            update.einspielen(ordner, online, plan, neu_ordner)
            pg = any("/pgsql/" in "/" + str(r).replace("\\", "/").lower() for r in plan["neu"] + plan["weg"])
            bericht.update(dateien=len(plan["neu"]), weg=len(plan["weg"]), pg=pg)
            _protokoll(rechner, f"Server-Update {VERSION} → {online.get('version')}: {len(plan['neu'])} Dateien, "
                       f"Sicherung {bericht['sicherung']}")
            _neu_starten(ordner, pg, starten)
            rechner.beenden = True
            ende = sr.FERTIG
    except _Fertig:
        pass
    except Exception as e:      # noqa: BLE001 - jeder Fehler gehört in den Auftrag
        ende = sr.FEHLER
        bericht["abbruch"] = str(e)[:500]
        with contextlib.suppress(Exception):
            _protokoll(rechner, f"Server-Update {VERSION} abgebrochen: {e}")
    rechner._setzen(a["id"], zustand=ende, fertig=sr._jetzt_sql(), meldung=json.dumps(bericht, ensure_ascii=False))
    rechner.ausgabe(f"Auftrag {a['id']} (Server-Update): {ende}")
    return ende


class _Fertig(Exception):
    pass


def lade_fortschritt(online, plan, melden, takt_s=2.0, uhr=time.monotonic):
    """fortschritt(bytes) für update.laden: meldet „N Pakete laden … x von y MB“ höchstens alle takt_s Sekunden in
    den Auftrag (Fortschritt in MB). Vorher stand die Anzeige am Arbeitsplatz während des ganzen Downloads auf 0 %
    (Patrick 30.11.2026)."""
    pakete = online.get("pakete") or {}
    gesamt = sum(int((pakete.get(p) or {}).get("groesse") or 0) for p in plan["pakete"])
    gesamt_mb = max(1, round(gesamt / 1e6))
    stand = dict(n=0, zuletzt=None)
    text = f"{len(plan['pakete'])} Pakete laden …"

    def fortschritt(n):
        stand["n"] += int(n or 0)
        jetzt = uhr()
        if stand["zuletzt"] is not None and jetzt - stand["zuletzt"] < takt_s and stand["n"] < gesamt:
            return
        stand["zuletzt"] = jetzt
        mb = min(gesamt_mb, round(stand["n"] / 1e6))
        melden(f"{text} {mb} von {gesamt_mb} MB", mb, gesamt_mb)
    melden(f"{text} 0 von {gesamt_mb} MB", 0, gesamt_mb)
    return fortschritt


def _protokoll(rechner, text):
    from . import server_mehrplatz
    with contextlib.suppress(Exception):
        rechner._verbindung().execute(f"INSERT INTO {server_mehrplatz.PROTOKOLL} (kuerzel, platz, art, objekt, text) "
                                      "VALUES (%s, %s, %s, %s, %s)", ("", rechner.name, "update", "", text[:500]))
