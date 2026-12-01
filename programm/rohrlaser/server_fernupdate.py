"""Server aktualisieren – nur aus einer Update-Datei (.rlupdate), nie aus dem Internet. Ohne Qt.

Patrick 29.11.2026 (Fernupdate) und 01.12.2026 („Updates nur noch über .rlupdate“, „Programm darf nicht mit dem
Internet kommunizieren“). Der Server lädt selbst nichts herunter, löst keine Update-Adressen auf und benutzt keinen
Proxy. Zwei Wege, ein Installationskern (installieren):

1. Vom Arbeitsplatz: Datei → Serververwaltung → „Server aktualisieren …“ (Verwalter). Der Arbeitsplatz prüft die
   gewählte .rlupdate vollständig (Aufbau, Signatur, Produkt/Komponente, Version), bestimmt ihre SHA-256, legt sie
   über die Ablage am Server ab (<Ablage>/_Update, erst .neu, dann umbenennen) und vergleicht die Prüfsumme dort
   erneut. Dann Auftrag „server_update“ an den Rechner-Dienst (Tabelle server_rechenauftraege) mit relativem
   Ablagepfad und Prüfsumme. Wer ihn eingereicht hat, setzt die Datenbank selbst (Spalte login = session_user per
   Trigger in server_rechnen.einrichten, vom Arbeitsplatz nicht änderbar); nur Mitglieder von rohrlaser_verwalter
   werden angenommen.
2. Direkt am Server (USB-Stick, lokale Datei): Rohrlaser-Angebotskalkulation.exe --server update --ordner ORDNER
   --datei X.rlupdate (server_betrieb.main → lokal_aktualisieren), derselbe Kern.

Am Server (installieren): Ablagepfad nur unter <Ablage>/_Update, keine Verknüpfung; SHA-256 wie angekündigt;
Update-Datei selbst neu prüfen (Signatur der Dateiliste, Produkt, Komponente, nie älter als installiert:
update.neuer) – die Prüfung am Arbeitsplatz ersetzt sie nie. Sperre gegen parallele Updates (Sperrdatei
_update/server_update.sperre im Programmordner, exklusiv angelegt). Dann Pflichtsicherung (server_sicherung.sichern,
Anlass „vor-update“, mit Rücksicherungsprobe), Pakete aus der Datei auspacken (Prüfsummen), Dateien austauschen
(update.einspielen: alte Dateien nach _update/alt, Journal, bei Fehler alles zurück; nach einem Absturz stellt
update.nach_absturz beim nächsten Start zurück). Bericht mit Update-ID, Datei, SHA-256, Signatur, Sicherung,
Start/Ende, Ergebnis, Rollback – ins Serverprotokoll und an den Arbeitsplatz (nur über die interne Datenbank).

Neustart: ein eigener Windows-Prozess (Neustart.cmd) startet nach ein paar Sekunden den Dienst
„Rohrlaser-Datenbank“ neu (nur wenn PostgreSQL-Dateien getauscht wurden) und die Aufgabe „Rohrlaser-Server
Rechner“; der alte Rechner-Dienst beendet sich. Das Heben der Datenbank macht danach wie bisher der Verwalter beim
Start der neuen Version (server_update.vor_heben_sichern).
Rückweg: „Server rollback“ (Sicherung vor-update) und die alten Dateien in _update/alt bis zum nächsten Update.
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
SPERRE = "server_update.sperre"     # in _update des Programmordners: läuft gerade ein Server-Update?
SPERRE_ALT_S = 6 * 3600             # ältere Sperre (Absturz) gilt als verwaist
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
    """Update-Datei vorab prüfen (Endung, Aufbau, Signatur der Dateiliste, Produkt, Komponente). Ergebnis:
    Dateiliste."""
    from . import update, update_quellen, update_verteilen
    if Path(str(datei)).suffix.lower() != update_verteilen.ENDUNG:
        raise FernupdateFehler(f"Bitte eine Update-Datei ({update_verteilen.ENDUNG}) wählen.")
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


def laeuft_schon(con):
    """Offener Server-Update-Auftrag (neu oder laufend) – dann wird kein zweiter eingereicht."""
    r = con.con.execute(f"SELECT id FROM {sr.AUFTRAEGE} WHERE art = %s AND zustand IN ('{sr.NEU}', '{sr.LAEUFT}') "
                        "ORDER BY id LIMIT 1", (ART,)).fetchone()
    return int(r[0]) if r else None


def ablegen(datei, ablage):
    """Update-Datei in die Ablage am Server (erst .neu, dann umbenennen). Vorher und danach SHA-256: weicht die
    Kopie ab (abgebrochene Übertragung), wird sie gelöscht. Ergebnis: (Pfad relativ, sha256)."""
    import re
    vorher = _sha256(datei)
    stamm = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(datei).stem)[:40] or "Update"
    rel = f"{EINGANG}/{stamm}_{time.strftime('%Y-%m-%d_%H%M%S')}.rlupdate"
    ziel = Path(ablage) / rel
    ziel.parent.mkdir(parents=True, exist_ok=True)
    neu = ziel.with_name(ziel.name + ".neu")
    shutil.copyfile(datei, neu)
    neu.replace(ziel)
    nachher = _sha256(ziel)
    if nachher != vorher:
        ziel.unlink(missing_ok=True)
        raise FernupdateFehler("Die Update-Datei kam unvollständig oder verändert in der Ablage am Server an "
                               "(Prüfsumme). Bitte erneut versuchen.")
    return rel, nachher


def starten(z, datei, melden=None, fortschritt=None, abbruch=None, warten_neu_s=WARTEN_NEU_S, pause_s=1.0):
    """Server aus der Update-Datei datei (.rlupdate) aktualisieren (z aus vorbereiten). Wartet, bis der Server mit
    der neuen Version läuft. Ergebnis: Bericht (dict); FernupdateFehler sonst."""
    melden = melden or (lambda _t: None)
    if not datei:
        raise FernupdateFehler("Den Server gibt es nur noch aus einer Update-Datei (.rlupdate) zu aktualisieren.")
    datei_pruefen(datei)
    con = sr._pg(z)
    try:
        offen = laeuft_schon(con)
        if offen is not None:
            raise FernupdateFehler(f"Am Server läuft schon ein Update (Auftrag {offen}). Bitte warten, bis es fertig "
                                   "ist.")
        melden("Update-Datei in die Ablage am Server legen …")
        rel, pruef = ablegen(datei, z["ablage"])
        args, dateien = ["--quelle", "datei", "--sha256", pruef], [rel]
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


def datei_in_ablage(ablage, rel):
    """Pfad der Update-Datei eines Auftrags: nur <Ablage>/_Update/<Name>.rlupdate, keine Verknüpfung, kein Ausbruch
    aus der Ablage (Path Traversal). Sonst FernupdateFehler."""
    from . import update
    if not isinstance(rel, str) or not rel.startswith(EINGANG + "/") or rel.count("/") != 1 \
            or not rel.lower().endswith(".rlupdate"):
        raise FernupdateFehler("Ungültiger Auftrag: Die Update-Datei muss in der Ablage unter _Update liegen.")
    try:
        datei = sr.sichere_dateien(ablage, [rel])[0]
    except sr.AuftragUngueltig as e:
        raise FernupdateFehler(f"Ungültiger Auftrag: {e}") from e
    if update._ist_link(datei) or update._ist_link(datei.parent):
        raise FernupdateFehler("Ungültiger Auftrag: Die Update-Datei ist eine Verknüpfung.")
    return datei


@contextlib.contextmanager
def sperre(ordner, wer="", uhr=time.time):
    """Nur ein Server-Update zugleich: Sperrdatei exklusiv anlegen (O_EXCL), am Ende löschen. Eine Sperre älter als
    SPERRE_ALT_S (Absturz) wird ersetzt."""
    p = Path(ordner) / "_update" / SPERRE
    p.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                alt = uhr() - p.stat().st_mtime > SPERRE_ALT_S
            except OSError:
                alt = True
            if not alt:
                text = ""
                with contextlib.suppress(OSError):
                    text = p.read_text(encoding="utf-8")[:200]
                raise FernupdateFehler(f"Am Server läuft schon ein Update ({text or 'Sperre gesetzt'}). Ein zweites "
                                       "wird nicht gestartet.") from None
            p.unlink(missing_ok=True)
    else:
        raise FernupdateFehler("Sperre für das Server-Update lässt sich nicht setzen.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(f"{wer} seit {time.strftime('%Y-%m-%d %H:%M:%S')} (PID {os.getpid()})")
        yield p
    finally:
        p.unlink(missing_ok=True)


def installieren(ordner, datei, server, melden, sha256=None, starten=None, wer="", protokoll=None, sichern=None):
    """Installationskern für beide Wege (Auftrag vom Arbeitsplatz, lokal am Server). Prüft die Update-Datei hier
    selbst (Signatur, Produkt, Komponente, Version), sichert mit Probe, spielt mit Journal ein, schreibt Neustart.cmd.
    Ergebnis: Bericht (dict, Schlüssel u. a. nichts, neu_version, dateien, weg, pg, sicherung, update_id, datei,
    sha256, signatur, beginn, ende, rollback). Fehler: Ausnahme (das Programm ist dann unverändert bzw.
    zurückgestellt; bericht['rollback'] steht im Fehlerbericht von ausfuehren)."""
    from . import VERSION, server_sicherung, update, update_quellen
    sichern = sichern or server_sicherung.sichern
    datei = Path(datei)
    bericht = dict(alt_version=VERSION, datei=datei.name, beginn=time.strftime("%Y-%m-%d %H:%M:%S"), wer=wer)
    installieren.letzter = bericht
    if not datei.is_file():
        raise FernupdateFehler(f"Update-Datei fehlt am Server: {datei}")
    melden("Update-Datei prüfen (Prüfsumme) …")
    bericht["sha256"] = _sha256(datei)
    if sha256 is not None and bericht["sha256"] != sha256:
        raise FernupdateFehler("Update-Datei unterwegs verändert (Prüfsumme), bitte erneut wählen.")
    with sperre(ordner, wer), tempfile.TemporaryDirectory() as tmp:
        quelle = update_quellen.DateiQuelle(datei, Path(tmp) / "datei")
        melden(f"Update prüfen ({quelle.text()}) …")
        online = quelle.liste()                     # Signatur, Aufbau, Produkt, Komponente – hier am Server geprüft
        m = update.manifest_text(online)
        bericht.update(neu_version=online.get("version"), update_id=m["update_id"], signatur=m["signatur"],
                       komponente=m["komponente"])
        lokal = update.lokale_liste(ordner)
        plan = None
        if lokal is None or update.neuer(online, lokal):
            plan = update.planen(ordner, online, lokal)
        if plan is None or (not plan["neu"] and not plan["weg"]):
            bericht.update(nichts=True, ende=time.strftime("%Y-%m-%d %H:%M:%S"))
            return bericht
        update.platz_pruefen(ordner, plan)
        melden("Sicherung vor dem Update (mit Rücksicherungsprobe) …")
        ergebnis = sichern(server, anlass="vor-update", melden=lambda t: melden(t))
        bericht["sicherung"] = str(ergebnis.get("datei") if isinstance(ergebnis, dict) else ergebnis)
        quelle.vorbereiten(online, plan)
        laden_fortschritt = lade_fortschritt(online, plan, melden)
        neu_ordner = update.laden(ordner, quelle.adresse(), online, plan, fortschritt=laden_fortschritt,
                                  melden=lambda t: melden(t))
        melden("Programmdateien austauschen …")
        bericht["rollback"] = "bereit"
        try:
            update.einspielen(ordner, online, plan, neu_ordner)
        except Exception:
            bericht["rollback"] = "alte Dateien zurückgestellt"
            raise
        bericht["rollback"] = "nicht nötig"
        pg = any("/pgsql/" in "/" + str(r).replace("\\", "/").lower() for r in plan["neu"] + plan["weg"])
        bericht.update(dateien=len(plan["neu"]), weg=len(plan["weg"]), pg=pg, ende=time.strftime("%Y-%m-%d %H:%M:%S"))
        if protokoll is not None:
            protokoll(f"Server-Update {VERSION} → {online.get('version')} ({m['update_id'] or 'ohne ID'}, "
                      f"{datei.name}, SHA-256 {bericht['sha256'][:16]}…, Signatur {m['signatur']}): "
                      f"{len(plan['neu'])} Dateien, Sicherung {bericht['sicherung']}, von {wer or '?'}")
        _neu_starten(ordner, pg, starten)
        return bericht


installieren.letzter = None


def ausfuehren(rechner, a, server, ordner=None, starten=None):
    """Auftrag „server_update“ am Server (vom Rechner-Dienst). Ergebnis: Endzustand; nach einem Tausch setzt der
    Rechner rechner.beenden = True (der neue startet über Neustart.cmd). Nur Update-Dateien (--quelle datei)."""
    from . import VERSION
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
    installieren.letzter = None
    try:
        ordner = Path(ordner) if ordner else programm_ordner()
        if ordner is None:
            raise FernupdateFehler("Der Rechner-Dienst läuft nicht aus einem installierten Programm.")
        if server is None:
            raise FernupdateFehler("Rechner-Dienst ohne Server-Ordner (nur mit „Server rechnen“ am Server).")
        login = login_verwalter(rechner._verbindung(), a["id"])
        if login is None:
            raise FernupdateFehler("Den Server aktualisieren dürfen nur Verwalter (Auftrag ohne Verwalterrecht).")
        if args.get("quelle") != "datei":
            raise FernupdateFehler("Server-Updates gibt es nur noch aus einer Update-Datei (.rlupdate); der Server lädt "
                                   "nichts aus dem Internet. Bitte am Arbeitsplatz eine Update-Datei wählen.")
        if not isinstance(a.get("dateien"), list) or len(a["dateien"]) != 1:
            raise FernupdateFehler("Ungültiger Auftrag: genau eine Update-Datei erwartet.")
        datei = datei_in_ablage(rechner.ablage, a["dateien"][0])
        bericht = installieren(ordner, datei, server, melden, sha256=args.get("sha256") or "-", starten=starten,
                               wer=login, protokoll=lambda t: _protokoll(rechner, t))
        if not bericht.get("nichts"):
            rechner.beenden = True
        ende = sr.FERTIG
    except Exception as e:      # noqa: BLE001 - jeder Fehler gehört in den Auftrag
        ende = sr.FEHLER
        bericht = dict(installieren.letzter or bericht)
        bericht["abbruch"] = str(e)[:500]
        bericht["ende"] = time.strftime("%Y-%m-%d %H:%M:%S")
        with contextlib.suppress(Exception):
            _protokoll(rechner, f"Server-Update {VERSION} abgebrochen: {e} (Rollback: "
                       f"{bericht.get('rollback') or 'nichts getauscht'})")
    rechner._setzen(a["id"], zustand=ende, fertig=sr._jetzt_sql(), meldung=json.dumps(bericht, ensure_ascii=False))
    rechner.ausgabe(f"Auftrag {a['id']} (Server-Update): {ende}")
    return ende


def lokal_aktualisieren(server, datei, ordner=None, melden=print, starten=None):
    """Am Server selbst (USB-Stick, lokale Datei): --server update --datei X.rlupdate. Derselbe Kern wie der
    Auftrag vom Arbeitsplatz. Ergebnis: Bericht."""
    from . import server_mehrplatz
    ordner = Path(ordner) if ordner else programm_ordner()
    if ordner is None:
        raise FernupdateFehler("--server update geht nur im installierten Programm (Programmordner unbekannt).")
    wer = f"lokal am Server ({os.environ.get('USERNAME') or os.environ.get('USER') or '?'})"

    def protokoll(text):
        with contextlib.suppress(Exception), server.verwalter_verbinden(sb.DATENBANK) as con:
            con.execute(f"INSERT INTO {server_mehrplatz.PROTOKOLL} (kuerzel, platz, art, objekt, text) "
                        "VALUES (%s, %s, %s, %s, %s)", ("", "Server", "update", "", text[:500]))
    try:
        return installieren(ordner, datei, server, lambda t, *_: melden(t), starten=starten, wer=wer,
                            protokoll=protokoll)
    except Exception as e:
        protokoll(f"Server-Update lokal abgebrochen: {e}")
        raise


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
