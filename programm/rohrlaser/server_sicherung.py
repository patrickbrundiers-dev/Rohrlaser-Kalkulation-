"""Sicherung des zentralen Servers mit Rücksicherungsprobe (Serverversion S6, Patrick 26.11.2026). Ohne Qt.

Am Server-Rechner (per Aufgabenplanung täglich): ``--server sichern --ordner …``.
1. In einer Transaktion mit festem Stand (Snapshot) wird von jeder Tabelle Anzahl und Prüfsumme aller Zeilen
   ermittelt; pg_dump schreibt genau diesen Stand (``--snapshot``) mit Eigentümern und Rechten nach
   ``<Server-Ordner>/Sicherung/server_<Zeit>_<Anlass>.pgdump``. Dazu die Zugänge (``….rollen.sql``, pg_dumpall
   --roles-only, mit den Prüfwerten der Passwörter: Ordner schützen) und ``….json`` mit den Prüfwerten.
2. Rücksicherungsprobe: die Sicherung wird in eine Probe-Datenbank eingespielt, dort werden Anzahl und Prüfsumme
   jeder Tabelle erneut ermittelt und verglichen; dann wird die Probe gelöscht. Nur eine Sicherung, die so
   zurückgeholt werden konnte, gilt als gut.
3. Ergebnis (Zeit, Datei, Probe, Größe) steht in der Serverinfo: jeder Arbeitsplatz zeigt es unter Datei →
   Datenbank …, Verwalter werden gewarnt, wenn die letzte gute Sicherung älter als 36 Stunden ist.
Ältere tägliche Sicherungen über ``behalten`` hinaus werden gelöscht; von ihnen bleiben je Woche (WOCHEN Wochen) und
je Monat (MONATE Monate) die neueste gute (vor_… Sicherungen bleiben immer).

Lückenlos (Patrick 27.11.2026, „durch alle Eventualitäten abgesichert“):
4. Die Ablage am Server (PDF, STEP, Anfragen, Austausch …) wird mit jeder Sicherung gespiegelt
   (dokumente_sicherung, ohne die Zwischenspeicher des Rechners); die Liste der Dateien liegt als
   ``….dokumente.json`` neben dem Abbild, ältere Dateistände bleiben 60 Tage.
5. Server-Einstellungen (Zertifikate der eigenen Zertifizierungsstelle, Zugangsdatei) kommen als
   ``….konfiguration.zip`` dazu: ein neuer Server-Rechner übernimmt sie mit ``zurueckholen --mit-zertifikat``, die
   Arbeitsplätze verbinden sich dann ohne neue Zugangsdatei.
6. Zweites Ziel (``sicherungsziel --pfad \\NAS\…``): jede gute Sicherung wird dorthin kopiert und per SHA-256
   nachgeprüft, die Ablage dort ein zweites Mal gespiegelt; Aufbewahrung wie oben. Misslingt das, warnt das Programm
   die Verwalter wie bei einer fehlenden Sicherung.
7. Aufgabenplanung: Sicherung abends (Vorgabe 22:30; bis 0.9.829 auch 12:30, das übernimmt jetzt das WAL-Archiv,
   server_wal); eine verpasste Sicherung (Server aus)
   wird nachgeholt, sobald der Rechner wieder läuft; Ergebnis und Fehler stehen im Windows-Ereignisprotokoll
   (Anwendung, Quelle Rohrlaser-Server), damit die Überwachung der IT sie sieht.

Zurückholen: ``--server zurueckholen --ordner … --datei …pgdump``: erst wird der jetzige Stand gesichert, dann die
Sicherung in eine neue Datenbank eingespielt und geprüft; erst danach werden die Verbindungen getrennt und die
Datenbanken getauscht (die bisherige bleibt als ``rohrlaser_vor_<Zeit>``). Fehlen auf einem neuen Server-Rechner
Zugänge, kommen sie aus der Rollen-Datei (bestehende Zugänge und Passwörter bleiben unverändert).
"""
import contextlib
import datetime
import hashlib
import json
import os
import re
import secrets
import shutil
import time
import zipfile
from pathlib import Path

from . import dokumente_sicherung as ds
from . import pg_lokal
from . import server_betrieb as sb

ORDNER = "Sicherung"
ENDUNG = ".pgdump"
TAEGLICH = "taeglich"
BEHALTEN = 14
WOCHEN = 8                  # dazu je Woche die neueste gute Sicherung, so viele Wochen
MONATE = 12                 # und je Monat die neueste gute, so viele Monate
WARNEN_H = 36
UHRZEITEN = "22:30"         # Vorgabe der Aufgabenplanung (S1: 12:30 entfällt, WAL-Archiv sichert laufend)
KONFIG = ".konfiguration.zip"
ROLLEN_GEHEIM = ".rollen.geheim"    # Zugänge verschlüsselt mit dem Sicherungskennwort (Systemaudit SYS-016)
NEBEN = (".json", ".rollen.sql", ROLLEN_GEHEIM, KONFIG, ds.LISTE)     # Begleitdateien eines Abbilds
ZIEL2 = "sicherung_ziel2"   # Serverinfo: Pfad des zweiten Ziels
EREIGNIS_QUELLE = "Rohrlaser-Server"


class SicherungFehler(sb.ServerFehler):
    pass


# ------------------------------------------------------------------------------------------------ Hilfen
def ordner(server):
    return Path(server.daten) / ORDNER


def _schuetzen(pfad, ordner_=False):
    """Nur der Eigentümer darf lesen (Sicherungen enthalten Geschäftsdaten und Prüfwerte der Passwörter). Unter
    Windows erbt der Ordner die Rechte des Server-Ordners."""
    import os
    if os.name != "nt":
        os.chmod(pfad, 0o700 if ordner_ else 0o600)


def _programm(server, name):
    exe = Path(server.bin) / pg_lokal._exe(name)
    if not exe.exists():
        raise SicherungFehler(f"{name} fehlt ({exe}). Ohne pg_dump/pg_restore keine Serversicherung.")
    return str(exe)


def _umgebung(pw):
    import os
    umg = dict(os.environ, PGPASSWORD=pw or "", PGAPPNAME="Rohrlaser-Kalkulation (Serversicherung)",
               PGCONNECT_TIMEOUT="10")
    umg.pop("PGSERVICE", None)
    return umg


def _ziel(server, benutzer, datenbank):
    return ["-h", "127.0.0.1", "-p", str(server.port), "-U", benutzer, "-d", datenbank]


def _lauf(server, befehl, pw, timeout=3600):
    r = pg_lokal._lauf(befehl, env=_umgebung(pw), timeout=timeout)
    if r.returncode != 0:
        raise SicherungFehler(f"{Path(befehl[0]).stem}: {(r.stderr or r.stdout).strip()[:400]}")
    return r


def neben(datei, endung):
    """Begleitdatei eines Abbilds (server_….pgdump → server_….json usw.)."""
    p = Path(datei)
    return p.with_name(p.stem + endung) if endung == ds.LISTE else p.with_suffix(endung)


def ablage_lokal(server, info=None):
    """Ablage am Server auf diesem Rechner: der eingetragene Pfad, wenn er hier erreichbar ist, sonst
    <Server-Ordner>/Ablage (wie der Server-Dienst)."""
    from . import netzschutz
    eingetragen = str((info or {}).get("ablage") or "").strip()
    if eingetragen and not netzschutz.pfad_intern(eingetragen):     # alter Eintrag außerhalb des Firmennetzes
        eingetragen = ""
    return Path(eingetragen) if eingetragen and Path(eingetragen).is_dir() else server.ablage_ordner()


def _ablage_auslassen():
    """Alte Ordner des früheren Rechnens am Server (STEP-Cache, _Rechnen; bis 0.9.612): nie mitsichern."""
    from . import server_auftraege
    return server_auftraege.ALT_ORDNER


def _konfig_quellen(server):
    """Öffentliche Dateien (Name im zip -> Pfad) und private Schlüssel (Name -> Pfad) des Server-Ordners."""
    from . import zertifikate as Z
    daten = Path(server.daten)
    p = Z.pfade(daten)
    if not p["ca"].is_file() and (daten / "ca.crt").is_file():      # noch nicht umgezogen
        p = dict(p, ca=daten / "ca.crt", ca_key=daten / "ca.key", server=daten / "server.crt",
                 server_key=daten / "server.key")
    oeffentlich = {"ca.crt": p["ca"], "server.crt": p["server"], sb.ZUGANG_DATEI: daten / sb.ZUGANG_DATEI}
    privat = {"ca.key": p["ca_key"], "server.key": p["server_key"]}
    return ({n: q for n, q in oeffentlich.items() if q.is_file()}, {n: q for n, q in privat.items() if q.is_file()})


def konfiguration_sichern(server, ziel, melden=None):
    """Zertifikate und Zugangsdatei des Server-Ordners als zip (ohne Passwörter: die Zugänge stehen in der
    Rollen-Datei). Die privaten Schlüssel (ca.key, server.key) kommen seit dem Auftrag 01.12.2026 nur noch
    verschlüsselt mit dem Sicherungskennwort hinein (Z.GEHEIM_DATEI); ohne Kennwort fehlen sie und melden() warnt:
    die Sicherung taugt dann nicht dazu, den Server mit derselben Identität auf einem neuen Rechner zurückzuholen.
    Ergebnis: Pfad oder None (nichts da)."""
    from . import zertifikate as Z
    oeffentlich, privat = _konfig_quellen(server)
    if not oeffentlich and not privat:
        return None
    kennwort = server.sicherungskennwort() if hasattr(server, "sicherungskennwort") else None
    tmp = Path(str(ziel) + ".neu")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for n, q in oeffentlich.items():
            z.write(q, n)
        if privat and kennwort:
            z.writestr(Z.GEHEIM_DATEI, Z.verschluesseln({n: q.read_bytes() for n, q in privat.items()}, kennwort))
    os.replace(tmp, ziel)
    _schuetzen(ziel)
    if privat and not kennwort and melden:
        melden("Hinweis: kein Sicherungskennwort gesetzt – die privaten Serverschlüssel sind nicht in der Sicherung "
               "(Server-Befehl „sicherungskennwort“). Ein neuer Server-Rechner bräuchte sonst neue Zertifikate und "
               "alle Arbeitsplätze eine neue Zugangsdatei.")
    return Path(ziel)


def konfiguration_lesen(datei, kennwort=None):
    """Inhalt der Server-Einstellungen einer Sicherung (Name -> bytes), private Schlüssel entschlüsselt. Prüft vor
    jedem Schreiben, dass die Serveridentität vollständig darin steht (sonst SicherungFehler)."""
    from . import zertifikate as Z
    p = neben(datei, KONFIG)
    if not p.exists():
        raise SicherungFehler(f"Zu {Path(datei).name} gibt es keine Server-Einstellungen ({p.name}).")
    with zipfile.ZipFile(p) as z:
        namen = set(z.namelist())
        inhalt = {n: z.read(n) for n in ("ca.crt", "server.crt", sb.ZUGANG_DATEI) if n in namen}
        if Z.GEHEIM_DATEI in namen:
            kw = kennwort() if callable(kennwort) else kennwort
            if not kw:
                raise SicherungFehler("Die Serverschlüssel in der Sicherung sind verschlüsselt: bitte das "
                                      "Sicherungskennwort angeben.")
            try:
                inhalt.update(Z.entschluesseln(z.read(Z.GEHEIM_DATEI), kw))
            except Z.ZertifikatsFehler as e:
                raise SicherungFehler(str(e)) from None
        else:
            inhalt.update({n: z.read(n) for n in ("ca.key", "server.key") if n in namen})     # ältere Sicherung
    if not {"ca.crt", "server.crt", "server.key"} <= set(inhalt):
        raise SicherungFehler("Die Sicherung enthält die privaten Serverschlüssel nicht (beim Sichern war kein "
                              "Sicherungskennwort gesetzt): die Serveridentität lässt sich daraus nicht zurückholen. "
                              "Ohne --mit-zertifikat zurückholen und danach die neue Zugangsdatei an alle "
                              "Arbeitsplätze geben.")
    return inhalt


def konfiguration_zurueckholen(server, datei, kennwort=None, inhalt=None):
    """Zertifikate und Zugangsdatei aus der Sicherung in den Server-Ordner (neuer Server-Rechner, ausdrückliche
    Admin-Aktion): danach gilt der Fingerabdruck der alten Zugangsdatei wieder. Die privaten Schlüssel liegen
    verschlüsselt in der Sicherung (kennwort: Text oder Funktion, die das Sicherungskennwort liefert); ältere
    Sicherungen enthalten sie noch unverschlüsselt. Ohne Schlüssel wird nichts geändert. Der Server muss danach neu
    starten. Ergebnis: Liste der Dateien."""
    from . import zertifikate as Z
    inhalt = inhalt if inhalt is not None else konfiguration_lesen(datei, kennwort)
    daten = Path(server.daten)
    ziele = Z.pfade(daten)
    with contextlib.suppress(OSError):
        Z.umziehen(daten)
    for n, ziel in (("ca.key", ziele["ca_key"]), ("server.key", ziele["server_key"]), ("server.crt", ziele["server"]),
                    ("ca.crt", ziele["ca"]), (sb.ZUGANG_DATEI, daten / sb.ZUGANG_DATEI)):
        if n in inhalt:
            Z._schreiben(ziel, inhalt[n], geheim=n.endswith(".key"))
            if n.endswith(".key"):
                _schuetzen(ziel)
        elif n == "ca.key" and ziel.is_file():
            ziel.unlink()                       # Firmen-PKI in der Sicherung: kein eigener CA-Schlüssel
    b = Z.pruefen(daten)
    Z.manifest_schreiben(daten, b)
    if b["fehler"]:
        raise SicherungFehler("Zertifikate aus der Sicherung sind nicht stimmig: " + "; ".join(b["fehler"]))
    if Path(server.pg).is_dir():                # PostgreSQL liest sie aus dem Datenordner
        Z.in_pg_kopieren(daten, server.pg)
    return sorted(inhalt)


def _sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def ziel2_lesen(server):
    with server.programm_verbinden() as con:        # Programmdaten nie als Superuser (SA-02)
        return str(sb.info_lesen(con).get(ZIEL2) or "").strip()


def ziel2_hinweis(server, pfad):
    """Hinweis, wenn das zweite Ziel auf demselben Datenträger liegt wie der Server-Ordner (dann schützt es nicht vor
    einem Plattenschaden, Systemaudit SYS-016); sonst ''."""
    try:
        gleich = os.stat(pfad).st_dev == os.stat(server.daten).st_dev
    except OSError:
        return ""
    return ("Hinweis: Das zweite Ziel liegt auf demselben Datenträger wie der Server. Es schützt so nicht vor einem "
            "Plattenschaden; besser ein NAS oder ein anderer Rechner im Firmennetz.") if gleich else ""


def ziel2_setzen(server, pfad):
    """Zweites Ziel eintragen (leer = keins). Der Ordner muss erreichbar und beschreibbar sein."""
    pfad = str(pfad or "").strip()
    if pfad:
        from . import netzschutz        # nur im Firmennetz (Audit 02.12.2026)
        try:
            netzschutz.pfad_pruefen(pfad)
        except netzschutz.NachAussenGesperrt as e:
            raise SicherungFehler(str(e)) from e
        o = Path(pfad)
        try:
            o.mkdir(parents=True, exist_ok=True)
            probe_ = o / f".rl_probe_{secrets.token_hex(3)}"
            probe_.write_bytes(b"ok")
            probe_.unlink()
        except OSError as e:
            raise SicherungFehler(f"Zweites Ziel {pfad} ist nicht beschreibbar: {e}") from e
    with server.programm_verbinden() as con:
        sb.info_setzen(con, **{ZIEL2: pfad})
    return pfad


def zweitkopie(datei, ziel2, ablage, behalten=BEHALTEN):
    """Abbild mit Begleitdateien nach ziel2 kopieren, jede Datei per SHA-256 nachprüfen, die Ablage dort spiegeln,
    ältere Stände dort aufräumen. Ergebnis: dict(dateien, ablage, geloescht); SicherungFehler bei Abweichung.
    Vor jeder Kopie wird das Ziel erneut geprüft: ein (alter) Eintrag außerhalb des Firmennetzes wird abgewiesen
    (Audit 02.12.2026); das zählt wie ein Fehler des zweiten Ziels und warnt die Verwalter."""
    from . import netzschutz
    try:
        netzschutz.pfad_pruefen(ziel2)
    except netzschutz.NachAussenGesperrt as e:
        raise SicherungFehler(str(e)) from e
    ziel2 = Path(ziel2)
    ziel2.mkdir(parents=True, exist_ok=True)
    kopiert = []
    for endung in (ENDUNG, *NEBEN):
        q = neben(datei, endung)
        if not q.exists():
            continue
        z = ziel2 / q.name
        tmp = z.with_name(z.name + ".neu")
        shutil.copyfile(q, tmp)
        if _sha256(tmp) != _sha256(q):
            with contextlib.suppress(OSError):
                tmp.unlink()
            raise SicherungFehler(f"Zweites Ziel: {q.name} kam nicht unverändert an (SHA-256).")
        os.replace(tmp, z)
        kopiert.append(z)
    dok = ds.spiegeln(ablage, ziel2, liste_fuer=ziel2 / Path(datei).name, auslassen=_ablage_auslassen(), verweis=False) \
        if Path(ablage).is_dir() else None
    return dict(dateien=kopiert, ablage=dok, geloescht=aufraeumen_ordner(ziel2, behalten))


def ereignis(text, fehler=False, nummer=None, typ=None):
    """Eintrag im Windows-Ereignisprotokoll (Anwendung, Quelle Rohrlaser-Server) für die Überwachung der IT.
    nummer: eigene Ereignis-Nummer 1-1000 (Vorgabe 201 Fehler / 200 Info, Ampel S5 siehe server_ampel.EREIGNIS);
    typ: ERROR, WARNING oder INFORMATION (Vorgabe nach fehler). Andere Systeme oder ohne Recht: nichts."""
    if os.name != "nt":
        return False
    import subprocess
    typ = typ or ("ERROR" if fehler else "INFORMATION")
    nummer = int(nummer or (201 if fehler else 200))
    with contextlib.suppress(Exception):
        r = subprocess.run(["eventcreate", "/L", "APPLICATION", "/SO", EREIGNIS_QUELLE, "/T", typ,
                            "/ID", str(nummer), "/D", text[:30000]], capture_output=True, timeout=30)
        return r.returncode == 0
    return False


# Textform der Werte unabhängig von den Einstellungen des Servers (Zeitzone, Datumsform …): sonst unterschieden sich
# die Prüfsummen derselben Daten auf einem anders eingestellten neuen Server-Rechner
_GLEICHE_TEXTFORM = ("SET TIME ZONE 'UTC'", "SET DateStyle = 'ISO, YMD'", "SET IntervalStyle = 'postgres'",
                     "SET extra_float_digits = 1", "SET bytea_output = 'hex'")


def pruefwerte(con):
    """{Tabelle: [Anzahl, Prüfsumme]} aller Tabellen im Schema public (psycopg-Verbindung, im laufenden Stand)."""
    for befehl in _GLEICHE_TEXTFORM:
        con.execute(befehl)
    out = {}
    for (t,) in con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
                            "AND table_type = 'BASE TABLE' ORDER BY table_name").fetchall():
        n, h = con.execute(f'SELECT count(*), md5(coalesce(string_agg(md5(t::text), \'\' ORDER BY md5(t::text)), '
                           f'\'\')) FROM "{t}" t').fetchone()
        out[t] = [int(n), h]
    return out


def _probe_loeschen(con, name):
    with contextlib.suppress(Exception):
        con.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _neue_datenbank(con, name):
    con.execute(f'CREATE DATABASE "{name}" OWNER "{pg_lokal.BENUTZER}" ENCODING \'UTF8\' TEMPLATE template0')


def _einspielen(server, datei, name):
    benutzer, pw = server._verwalter()
    _lauf(server, [_programm(server, "pg_restore"), *_ziel(server, benutzer, name), "--exit-on-error",
                   "--single-transaction", str(datei)], pw)


def _pruefwerte_in(server, name):
    with server.verwalter_verbinden(name) as con:
        return pruefwerte(con)


def _vergleich(soll, ist):
    """Liste der Abweichungen (leer = gleich)."""
    out = []
    for t in sorted(set(soll) | set(ist)):
        if t not in ist:
            out.append(f"{t} fehlt")
        elif t not in soll:
            out.append(f"{t} zu viel")
        elif list(soll[t]) != list(ist[t]):
            out.append(f"{t}: {soll[t][0]} → {ist[t][0]} Zeilen" + ("" if soll[t][0] != ist[t][0] else ", Inhalt"))
    return out


def probe(server, datei, soll):
    """Rücksicherungsprobe: Sicherung in eine Probe-Datenbank einspielen und mit den Prüfwerten soll vergleichen.
    Ergebnis: Liste der Abweichungen (leer = gut)."""
    name = f"rl_probe_{secrets.token_hex(4)}"
    with server.verwalter_verbinden() as con:
        _neue_datenbank(con, name)
    try:
        _einspielen(server, datei, name)
        return _vergleich(soll, _pruefwerte_in(server, name))
    finally:
        with server.verwalter_verbinden() as con:
            _probe_loeschen(con, name)


# ------------------------------------------------------------------------------------------------ Sichern
def sichern(server, anlass=TAEGLICH, behalten=BEHALTEN, melden=print):
    """Sicherung mit Rücksicherungsprobe (siehe oben). Ergebnis: Bericht (dict); SicherungFehler, wenn die Probe
    nicht gleich ist (die Datei bleibt dann liegen, gilt aber nicht als gut)."""
    melden = melden or (lambda _t: None)
    ziel = ordner(server)
    ziel.mkdir(parents=True, exist_ok=True)
    _schuetzen(ziel, ordner_=True)
    stamm = ziel / f"server_{datetime.datetime.now():%Y-%m-%d_%H%M%S}_{anlass}"
    datei, neu = stamm.with_suffix(ENDUNG), stamm.with_suffix(ENDUNG + ".neu")
    benutzer, pw = server._verwalter()
    t0 = time.monotonic()
    with server.verwalter_verbinden(sb.DATENBANK) as con, con.transaction():
        con.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        snapshot = con.execute("SELECT pg_export_snapshot()").fetchone()[0]
        soll = pruefwerte(con)
        _lauf(server, [_programm(server, "pg_dump"), *_ziel(server, benutzer, sb.DATENBANK), "-Fc", "-Z", "6",
                       f"--snapshot={snapshot}", "-f", str(neu)], pw)
    neu.replace(datei)
    _schuetzen(datei)
    rollen = stamm.with_suffix(".rollen.sql")
    _lauf(server, [_programm(server, "pg_dumpall"), "-h", "127.0.0.1", "-p", str(server.port), "-U", benutzer,
                   "--roles-only", "-f", str(rollen)], pw)
    _schuetzen(rollen)
    rollen_verschluesseln(server, rollen)
    konfiguration_sichern(server, neben(datei, KONFIG), melden)
    abweichung = probe(server, datei, soll)
    gut = not abweichung
    with server.programm_verbinden() as con:
        info = sb.info_lesen(con)
    ablage = ablage_lokal(server, info)
    dok = None
    if gut:                                 # 4. Ablage mitsichern
        dok = ds.spiegeln(ablage, ziel, liste_fuer=datei, auslassen=_ablage_auslassen(), verweis=False) \
            if ablage.is_dir() \
            else dict(dateien=0, neu=0, geaendert=0, weg=0, bytes=0, fehler=[f"Ablage {ablage} nicht erreichbar"])
        for p_ in (neben(datei, ds.LISTE),):
            if p_.exists():
                _schuetzen(p_)
    dauer = time.monotonic() - t0
    mb = datei.stat().st_size / 1e6
    zeilen = sum(n for n, _h in soll.values())
    neben(datei, ".json").write_text(json.dumps(dict(
        zeit=datetime.datetime.now().isoformat(timespec="seconds"), anlass=anlass, datei=datei.name, gut=gut,
        abweichung=abweichung, tabellen=soll, ablage=None if dok is None else dict(
            ordner=str(ablage), dateien=dok["dateien"], mb=round(dok["bytes"] / 1e6, 1), fehler=dok["fehler"][:20])),
        indent=1, ensure_ascii=False), encoding="utf-8")
    _schuetzen(neben(datei, ".json"))
    weg = aufraeumen(server, behalten) if gut and anlass == TAEGLICH else []
    # 6. zweites Ziel
    z2, z2_text = (info.get(ZIEL2) or "").strip(), ""
    if gut and z2:
        try:
            k = zweitkopie(datei, z2, ablage, behalten)
            z2_text = "ok"
            melden(f"Zweites Ziel {z2}: {len(k['dateien'])} Dateien kopiert und per SHA-256 geprüft"
                   + (f", Ablage gespiegelt ({k['ablage']['dateien']} Dateien)" if k["ablage"] else "") + ".")
        except (OSError, SicherungFehler) as e:
            z2_text = f"FEHLER: {e}"[:300]
            melden(f"Zweites Ziel {z2}: {e}")
    with server.programm_verbinden() as con:
        werte = dict(sicherung_zeit=datetime.datetime.now().isoformat(timespec="seconds"), sicherung_datei=str(datei),
                     sicherung_probe="ok" if gut else "FEHLER: " + "; ".join(abweichung[:5]),
                     sicherung_mb=f"{mb:.1f}", sicherung_zeilen=str(zeilen))
        if gut:
            werte["sicherung_gut"] = werte["sicherung_zeit"]
        if dok is not None:
            werte["sicherung_ablage"] = (f"{dok['dateien']} Dateien" + (f", {len(dok['fehler'])} nicht lesbar"
                                                                          if dok["fehler"] else ""))
        if z2_text:
            werte["sicherung_ziel2_probe"] = z2_text
            if z2_text == "ok":
                werte["sicherung_ziel2_gut"] = werte["sicherung_zeit"]
        sb.info_setzen(con, **werte)
    melden(f"Sicherung {datei.name}: {len(soll)} Tabellen, {zeilen} Zeilen, {mb:.1f} MB, {dauer:.0f} s. "
           + ("Rücksicherungsprobe: eingespielt und Zeile für Zeile gleich." if gut else
              "Rücksicherungsprobe: ABWEICHUNG – " + "; ".join(abweichung[:5])))
    if dok is not None:
        melden(f"Ablage gesichert: {dok['dateien']} Dateien ({dok['neu']} neu, {dok['geaendert']} geändert, "
               f"{dok['weg']} gelöscht)" + (f"; nicht lesbar: {'; '.join(dok['fehler'][:3])}" if dok["fehler"] else "")
               + ".")
    if weg:
        melden(f"{len(weg)} ältere tägliche Sicherungen gelöscht (behalten: {behalten} Tage, dazu je Woche und "
               "Monat eine).")
    basis = None
    if gut and anlass == TAEGLICH:          # S1: einmal je Woche Basissicherung für das WAL-Archiv (mit Probe)
        basis = _basis_wenn_faellig(server, melden)
    if not gut:
        raise SicherungFehler("Rücksicherungsprobe nicht bestanden: " + "; ".join(abweichung[:5]))
    if basis and not basis.get("gut"):
        raise SicherungFehler(f"Sicherung gut, aber Basissicherung für das WAL-Archiv fehlgeschlagen: "
                              f"{basis.get('probe') or basis.get('fehler')}")
    if z2_text.startswith("FEHLER"):
        raise SicherungFehler(f"Sicherung gut, aber zweites Ziel fehlgeschlagen: {z2_text[8:]}")
    return dict(datei=datei, rollen=rollen, gut=gut, tabellen=len(soll), zeilen=zeilen, mb=mb, dauer_s=dauer,
                geloescht=weg, ablage=dok, ziel2=z2_text or None)


def _basis_wenn_faellig(server, melden):
    """Basissicherung, wenn das WAL-Archiv an ist und die letzte gute älter als eine Woche. Ergebnis: Bericht, None
    (nicht fällig/aus) oder dict(gut=False, fehler) – das Ergebnis steht auch in der Serverinfo."""
    from . import server_wal
    try:
        with server.verwalter_verbinden() as con:
            an = con.execute("SELECT setting FROM pg_settings WHERE name = 'archive_mode'").fetchone()[0] == "on"
        if not an or not server_wal.basis_faellig(server):
            return None
        b = server_wal.basis_sichern(server, melden=melden)
    except (server_wal.WalFehler, OSError) as e:
        b = dict(gut=False, fehler=str(e)[:300])
        melden(f"Basissicherung für das WAL-Archiv: {e}")
    with server.programm_verbinden() as con:
        werte = dict(wal_basis_zeit=datetime.datetime.now().isoformat(timespec="seconds"),
                     wal_basis_probe="ok" if b.get("gut") else f"FEHLER: {b.get('probe') or b.get('fehler')}"[:300])
        if b.get("gut"):
            werte["wal_basis_gut"] = werte["wal_basis_zeit"]
        sb.info_setzen(con, **werte)
    return b


def sicherungen(server):
    """[{datei, zeit, anlass, gut, mb}] neueste zuerst."""
    return sicherungen_in(ordner(server))


def sicherungen_in(o):
    """Wie sicherungen, für einen Sicherungsordner (auch das zweite Ziel)."""
    out = []
    for j in sorted(Path(o).glob("server_*.json"), reverse=True):
        if j.name.endswith(ds.LISTE):
            continue
        with contextlib.suppress(OSError, ValueError):
            d = json.loads(j.read_text(encoding="utf-8"))
            p = j.with_suffix(ENDUNG)
            if p.exists():
                out.append(dict(datei=p, zeit=d.get("zeit"), anlass=d.get("anlass"), gut=bool(d.get("gut")),
                                mb=p.stat().st_size / 1e6))
    return out


def aufraeumen(server, behalten=BEHALTEN):
    """Tägliche Sicherungen über die neuesten behalten hinaus löschen; je Woche (WOCHEN) und je Monat (MONATE) bleibt
    die neueste gute. Ergebnis: gelöschte Dateien."""
    return aufraeumen_ordner(ordner(server), behalten)


def bleiben(taeglich, behalten=BEHALTEN, wochen=WOCHEN, monate=MONATE):
    """Welche täglichen Sicherungen bleiben (Liste neueste zuerst, Einträge wie sicherungen): die neuesten behalten
    und je Woche/Monat die neueste gute (Generationen). Ergebnis: Menge der Dateien."""
    bleibt = {x["datei"] for x in taeglich[:max(int(behalten), 1)]}
    w_gesehen, m_gesehen = set(), set()
    for x in taeglich:
        if not x["gut"]:
            continue
        try:
            tag = datetime.datetime.fromisoformat(str(x["zeit"])).date()
        except ValueError:
            continue
        w, m = tuple(tag.isocalendar())[:2], (tag.year, tag.month)
        if w not in w_gesehen and len(w_gesehen) < wochen:
            w_gesehen.add(w)
            bleibt.add(x["datei"])
        if m not in m_gesehen and len(m_gesehen) < monate:
            m_gesehen.add(m)
            bleibt.add(x["datei"])
    return bleibt


def aufraeumen_ordner(o, behalten=BEHALTEN):
    taeglich = [s for s in sicherungen_in(o) if s["anlass"] == TAEGLICH]
    bleibt = bleiben(taeglich, behalten)
    weg = []
    for x in taeglich:
        p = x["datei"]
        if p in bleibt:
            continue
        for endung in (ENDUNG, *NEBEN):
            with contextlib.suppress(OSError):
                neben(p, endung).unlink()
        weg.append(p)
    return weg


# ------------------------------------------------------------------------------------------------ Zurückholen
_CREATE = re.compile(r'^CREATE ROLE "?([^";\s]+)"?;', re.M)


def rollen_verschluesseln(server, rollen):
    """Ist ein Sicherungskennwort gesetzt, steht die Rollen-Datei (Prüfwerte der Passwörter aller Logins) nur
    verschlüsselt neben der Sicherung (….rollen.geheim, wie die privaten Schlüssel) und so auch auf dem zweiten Ziel
    (Systemaudit SYS-016). Ohne Kennwort bleibt sie wie bisher (nur für den Eigentümer lesbar). Ergebnis: Pfad."""
    from . import zertifikate as Z
    kw = server.sicherungskennwort() if hasattr(server, "sicherungskennwort") else None
    rollen = Path(rollen)
    if not kw or not rollen.exists():
        return rollen
    ziel = rollen.with_name(rollen.name[:-len(".rollen.sql")] + ROLLEN_GEHEIM)
    tmp = ziel.with_name(ziel.name + ".neu")
    tmp.write_bytes(Z.verschluesseln({"rollen.sql": rollen.read_bytes()}, kw))
    os.replace(tmp, ziel)
    _schuetzen(ziel)
    rollen.unlink()
    return ziel


def rollen_text(server, datei, kennwort=None):
    """Inhalt der Rollen-Datei einer Sicherung (Klartext oder verschlüsselt) oder None, wenn es keine gibt.
    Verschlüsselt: erst das Sicherungskennwort dieses Servers, sonst kennwort (Text oder Aufruf ohne Argumente)."""
    from . import zertifikate as Z
    klar = Path(datei).with_suffix(".rollen.sql")
    if klar.exists():
        return klar.read_text(encoding="utf-8")
    geheim = neben(datei, ROLLEN_GEHEIM)
    if not geheim.exists():
        return None
    blob = geheim.read_bytes()
    eigenes = server.sicherungskennwort() if hasattr(server, "sicherungskennwort") else None
    if eigenes:
        with contextlib.suppress(Z.ZertifikatsFehler):
            return Z.entschluesseln(blob, eigenes)["rollen.sql"].decode("utf-8")
    kw = kennwort() if callable(kennwort) else kennwort
    if not kw:
        raise SicherungFehler(f"Die Zugänge in {Path(datei).name} sind mit dem Sicherungskennwort verschlüsselt. "
                              "Bitte das Sicherungskennwort angeben.")
    try:
        return Z.entschluesseln(blob, kw)["rollen.sql"].decode("utf-8")
    except Z.ZertifikatsFehler as e:
        raise SicherungFehler(f"Die Zugänge in {Path(datei).name} lassen sich nicht entschlüsseln: {e}") from e


def _rollen_entfernen(server, rollen):
    """Beim Zurückholen eben angelegte Rollen wieder entfernen, wenn das Zurückholen danach scheitert (SYS-017)."""
    if not rollen:
        return
    with server.verwalter_verbinden() as con:
        for r in rollen:
            with contextlib.suppress(Exception):
                con.execute(f'DROP ROLE IF EXISTS "{r}"')


def rollen_ergaenzen(server, datei, kennwort=None):
    """Zugänge aus der Rollen-Datei anlegen, die es hier noch nicht gibt (neuer Server-Rechner); bestehende bleiben
    unverändert. Ergebnis: angelegte Rollen."""
    text = rollen_text(server, datei, kennwort)
    if text is None:
        return []
    with server.verwalter_verbinden() as con:
        da = {r[0] for r in con.execute("SELECT rolname FROM pg_roles")}
        neu = [r for r in _CREATE.findall(text) if r not in da]
        for stmt in [s.strip() for s in text.split(";\n") if s.strip()]:
            if stmt.startswith("--") and "\n" not in stmt:
                continue
            zeilen = [z for z in stmt.splitlines() if not z.startswith("--")]
            s = "\n".join(zeilen).strip()
            if not s or s.upper().startswith(("SET ", "\\")):
                continue
            m = re.match(r'(CREATE|ALTER|COMMENT ON) ROLE "?([^"\s;]+)"?', s)
            if m and m.group(2) not in neu:
                continue
            if not m and not s.upper().startswith("GRANT "):
                continue
            with contextlib.suppress(Exception):
                con.execute(s)
    return neu


def zurueckholen(server, datei, melden=print, mit_ablage=True, mit_zertifikat=False, kennwort=None):
    """Server auf den Stand einer Sicherung setzen (siehe oben). mit_ablage: auch die Dateien der Ablage auf den Stand
    der Sicherung bringen (fehlende zurück, abweichende ersetzt, der abweichende Stand nach _vor_Wiederherstellung,
    später entstandene bleiben). mit_zertifikat: Zertifikate und Zugangsdatei aus der Sicherung (neuer
    Server-Rechner; danach Server neu starten). Ergebnis: Bericht (dict)."""
    melden = melden or (lambda _t: None)
    datei = Path(datei)
    if not datei.exists() or datei.suffix != ENDUNG:
        raise SicherungFehler(f"{datei} ist keine Serversicherung ({ENDUNG}).")
    try:
        merk = json.loads(datei.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SicherungFehler(f"Zu {datei.name} fehlen die Prüfwerte ({datei.with_suffix('.json').name}): ohne sie "
                              f"lässt sich der eingespielte Stand nicht prüfen ({e}).") from e
    soll = merk.get("tabellen") if isinstance(merk, dict) else None
    if not soll:
        raise SicherungFehler(f"{datei.with_suffix('.json').name} enthält keine Prüfwerte.")
    if callable(kennwort):              # höchstens einmal fragen (Schlüssel und Zugänge)
        frage, gemerkt = kennwort, []

        def kennwort():
            if not gemerkt:
                gemerkt.append(frage())
            return gemerkt[0]
    konfig = konfiguration_lesen(datei, kennwort) if mit_zertifikat else None     # vor jeder Änderung prüfen
    if not merk.get("gut"):
        raise SicherungFehler(f"{datei.name} hat die Rücksicherungsprobe nicht bestanden; bitte eine andere "
                              "Sicherung wählen (Liste: sicherungen).")
    # Vor der ersten Änderung am Server: Abbild lesbar (Inhaltsliste) und Zugänge lesbar (SYS-017)
    _lauf(server, [_programm(server, "pg_restore"), "--list", str(datei)], None)
    rollen_text(server, datei, kennwort)
    neu_rollen = rollen_ergaenzen(server, datei, kennwort)
    if neu_rollen:
        melden(f"Zugänge aus der Sicherung angelegt: {', '.join(neu_rollen)}")
    try:
        with server.verwalter_verbinden() as con:
            da = con.execute("SELECT 1 FROM pg_database WHERE datname = %s", (sb.DATENBANK,)).fetchone()
        vorher = None
        if da:
            vorher = sichern(server, anlass="vor_Zurueckholen", melden=melden)["datei"]
        name = f"rohrlaser_neu_{secrets.token_hex(3)}"
        with server.verwalter_verbinden() as con:
            _neue_datenbank(con, name)
        try:
            _einspielen(server, datei, name)
            abweichung = _vergleich(soll, _pruefwerte_in(server, name))
            if abweichung:
                raise SicherungFehler("Eingespielter Stand weicht von der Sicherung ab: " + "; ".join(abweichung[:5]))
        except BaseException:
            with server.verwalter_verbinden() as con:
                _probe_loeschen(con, name)
            raise
    except BaseException:
        # Zurückholen abgelehnt: eben angelegte Zugänge wieder weg, der Server bleibt wie vorher (Systemaudit SYS-017)
        _rollen_entfernen(server, neu_rollen)
        if neu_rollen:
            melden(f"Zurückholen abgebrochen: angelegte Zugänge wieder entfernt ({', '.join(neu_rollen)})")
        raise
    alt = f"{sb.DATENBANK}_vor_{datetime.datetime.now():%Y%m%d_%H%M%S}"
    with server.verwalter_verbinden() as con:
        alte = [r[0] for r in con.execute("SELECT datname FROM pg_database WHERE datname LIKE %s",
                                          (f"{sb.DATENBANK}\\_vor\\_%",))]
        if da:
            con.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s "
                        "AND pid <> pg_backend_pid()", (sb.DATENBANK,))
            con.execute(f'ALTER DATABASE "{sb.DATENBANK}" RENAME TO "{alt}"')
        con.execute(f'ALTER DATABASE "{name}" RENAME TO "{sb.DATENBANK}"')
        for d in alte:                  # Stand vor einem früheren Zurückholen: steckt in den Sicherungen
            _probe_loeschen(con, d)
    with server.verwalter_verbinden(sb.DATENBANK) as con:
        sb.rollen_einrichten(con)       # Verbindungsrecht auf die neue Datenbank, Serverfunktionen
    with server.programm_verbinden() as con:
        info = sb.info_lesen(con)
    melden(f"Server auf den Stand von {datei.name} gesetzt (geprüft: {len(soll)} Tabellen gleich). Die "
           "Arbeitsplätze verbinden sich neu."
           + (f" Bisheriger Stand: Datenbank {alt}, Sicherung {vorher.name}." if vorher else ""))
    dok = None
    if mit_ablage and ds.liste(datei) is not None:
        ablage = ablage_lokal(server, info)
        ablage.mkdir(parents=True, exist_ok=True)
        dok = ds.zurueckholen(datei, ablage)
        melden(f"Ablage {ablage} auf den Stand der Sicherung: {dok['zurueck']} zurückgelegt, {dok['ersetzt']} "
               f"ersetzt (alter Stand in {ds.VOR_WIEDERHERSTELLUNG}), {dok['unveraendert']} unverändert"
               + (f"; nicht mehr in der Sicherung: {len(dok['fehlt'])}" if dok["fehlt"] else "") + ".")
    zert = []
    if mit_zertifikat:
        zert = konfiguration_zurueckholen(server, datei, inhalt=konfig)
        melden(f"Server-Einstellungen aus der Sicherung: {', '.join(zert)}. Die bisherige Zugangsdatei gilt wieder; "
               "der Server startet neu.")
    return dict(vorher=vorher, alt=alt if da else None, rollen=neu_rollen, geprueft=True, ablage=dok,
                zertifikat=zert)


# ------------------------------------------------------------------------------------------------ Anzeige
def zustand(info, jetzt=None):
    """(Text, warnen) aus der Serverinfo für Daten und Sicherung → Datenbank und die Warnung an Verwalter."""
    jetzt = jetzt or datetime.datetime.now()
    gut = info.get("sicherung_gut")
    probe_ = info.get("sicherung_probe") or ""
    if not info.get("sicherung_zeit"):
        return ("Serversicherung: noch keine – am Server-Rechner „--server sichern“ täglich per Aufgabenplanung "
                "einrichten (--server aufgaben).", True)
    try:
        alter_h = (jetzt - datetime.datetime.fromisoformat(gut)).total_seconds() / 3600 if gut else None
    except ValueError:
        alter_h = None
    text = (f"Serversicherung: zuletzt {info['sicherung_zeit'][:16].replace('T', ' ')}, "
            f"{info.get('sicherung_mb', '?')} MB, Rücksicherungsprobe {probe_ or '?'}")
    warnen = alter_h is None or alter_h > WARNEN_H or probe_ != "ok"
    if alter_h is None:
        text += " – noch keine gute Sicherung!"
    elif alter_h > WARNEN_H:
        text += f" – letzte gute Sicherung vor {alter_h / 24:.1f} Tagen!"
    if info.get("sicherung_ablage"):
        text += f"; Ablage {info['sicherung_ablage']}"
    z2 = str(info.get(ZIEL2) or "").strip()
    if z2:
        z2_gut = info.get("sicherung_ziel2_gut")
        try:
            z2_h = (jetzt - datetime.datetime.fromisoformat(z2_gut)).total_seconds() / 3600 if z2_gut else None
        except ValueError:
            z2_h = None
        if z2_h is None or z2_h > WARNEN_H:
            warnen = True
            text += f"; zweites Ziel {z2}: " + (str(info.get("sicherung_ziel2_probe") or "noch keine Kopie") + "!")
        else:
            text += f"; zweites Ziel {z2}: Kopie ok"
    else:
        text += "; kein zweites Ziel eingetragen (sicherungsziel)"
    return text, warnen


def status_text(db):
    return zustand(sb.info_lesen(db.con))[0]


# ------------------------------------------------------------------------------------------------ Aufgaben
def konto_vorgabe():
    """Windows-Konto, unter dem die Aufgaben laufen: das Konto, das den Server eingerichtet hat (ihm gehört der
    Datenordner; SYSTEM dürfte ihn nicht lesen)."""
    import getpass
    import os
    dom = os.environ.get("USERDOMAIN", "")
    return f"{dom}\\{getpass.getuser()}" if dom else getpass.getuser()


def _uhrzeiten(uhrzeit):
    """'12:30,22:30' → ['12:30', '22:30'] (geprüft, sortiert, ohne doppelte)."""
    out = []
    for t in re.split(r"[,;\s]+", str(uhrzeit or "").strip()):
        if not t:
            continue
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            raise SicherungFehler(f"Uhrzeit {t!r}: bitte als HH:MM, mehrere mit Komma (z. B. 12:30,22:30).")
        out.append(f"{int(m.group(1)):02d}:{m.group(2)}")
    return sorted(set(out)) or ["22:30"]


def _xml(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


KENNWORT_FALSCH = ("benutzername oder das kennwort", "user name or password", "username or password", "0x8007052e",
                   "1326", "anmeldung fehlgeschlagen", "logon failure")

KENNWORT_HINWEIS = (
    "Windows hat Konto oder Passwort abgelehnt. Bei einem Microsoft-Konto (Anmeldung mit E-Mail-Adresse): das "
    "Passwort des Microsoft-Kontos eingeben, nicht die PIN von Windows Hello. Ist „Für mehr Sicherheit nur die "
    "Windows Hello-Anmeldung zulassen“ eingeschaltet (Einstellungen → Konten → Anmeldeoptionen), ausschalten und "
    "sich einmal mit dem Passwort anmelden. Als Konto hilft sonst auch MicrosoftAccount\\<E-Mail-Adresse>. "
    "Für einen Test- oder Einzelplatz-Rechner geht auch „Aufgaben nur bei Anmeldung“ (ohne Passwort).")


def kennwort_falsch(text):
    """True, wenn schtasks Konto/Passwort abgelehnt hat (deutsch, englisch oder als Fehlercode)."""
    t = str(text or "").lower()
    return any(k in t for k in KENNWORT_FALSCH)


def aufgabe_xml(programm, argumente, beim_start=False, uhrzeiten=(), verzoegerung=None, zeitlimit="PT0S",
                nur_angemeldet=False, konto=None):
    """Aufgabe für die Windows-Aufgabenplanung als XML (schtasks /XML): mit „Verpasste Ausführung so bald wie möglich
    nachholen“ (StartWhenAvailable), Neustart bei Fehlschlag (3× alle 15 min), auch im Akkubetrieb, keine zweite
    Instanz; läuft mit höchsten Rechten auch ohne Anmeldung (Konto und Passwort gibt schtasks dazu).
    nur_angemeldet (Test- oder Einzelplatz, Echttest 29.11.2026): ohne gespeichertes Passwort, läuft nur, solange
    konto angemeldet ist; „beim Hochfahren“ wird dann „bei der Anmeldung von konto“."""
    ausloeser = []
    if beim_start and nur_angemeldet:
        ausloeser.append("<LogonTrigger><Enabled>true</Enabled>"
                         + (f"<UserId>{_xml(konto)}</UserId>" if konto else "")
                         + (f"<Delay>{verzoegerung}</Delay>" if verzoegerung else "") + "</LogonTrigger>")
    elif beim_start:
        ausloeser.append("<BootTrigger><Enabled>true</Enabled>"
                         + (f"<Delay>{verzoegerung}</Delay>" if verzoegerung else "") + "</BootTrigger>")
    for t in uhrzeiten:
        ausloeser.append(f"<CalendarTrigger><StartBoundary>2026-01-01T{t}:00</StartBoundary><Enabled>true</Enabled>"
                         "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>")
    return ('<?xml version="1.0" encoding="UTF-16"?>\n'
            '<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">'
            f"<RegistrationInfo><Author>{_xml(sb.ANWENDUNG)}</Author></RegistrationInfo>"
            f"<Triggers>{''.join(ausloeser)}</Triggers>"
            '<Principals><Principal id="Author">'
            + (f"<UserId>{_xml(konto)}</UserId>" if konto and nur_angemeldet else "")
            + f"<LogonType>{'InteractiveToken' if nur_angemeldet else 'Password'}</LogonType>"
            "<RunLevel>HighestAvailable</RunLevel></Principal></Principals>"
            "<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"
            "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
            "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>"
            "<StartWhenAvailable>true</StartWhenAvailable>"
            "<RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>"
            "<IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>"
            "<AllowStartOnDemand>true</AllowStartOnDemand><Enabled>true</Enabled><Hidden>false</Hidden>"
            "<RunOnlyIfIdle>false</RunOnlyIfIdle><WakeToRun>false</WakeToRun>"
            f"<ExecutionTimeLimit>{zeitlimit}</ExecutionTimeLimit><Priority>7</Priority>"
            "<RestartOnFailure><Interval>PT15M</Interval><Count>3</Count></RestartOnFailure></Settings>"
            f'<Actions Context="Author"><Exec><Command>{_xml(programm)}</Command>'
            f"<Arguments>{_xml(argumente)}</Arguments></Exec></Actions></Task>")


def aufgaben(server, programm, ordner_, uhrzeit=UHRZEITEN, anlegen=None, konto=None, passwort=None,
             nur_angemeldet=False):
    """Aufgaben für die Windows-Aufgabenplanung: Server beim Hochfahren starten, Server-Dienst starten, sichern zu den
    Uhrzeiten (Vorgabe mittags und abends; eine verpasste Sicherung wird nachgeholt); sie laufen unter konto
    (Vorgabe: dieses Konto, dem der Datenordner gehört), auch ohne Anmeldung (dafür das Windows-Passwort des
    Kontos). Ergebnis: Liste (Name, Beschreibung mit Befehlszeile ohne Passwort). anlegen (Vorgabe: unter Windows)
    trägt sie mit schtasks /XML ein. nur_angemeldet: ohne Passwort, laufen nur bei angemeldetem Konto (/IT)."""
    import subprocess
    import tempfile

    from . import server_auftraege as sa
    konto = konto or konto_vorgabe()
    zeiten = _uhrzeiten(uhrzeit)
    basis = f'--server {{}} --ordner "{ordner_}" --port {server.port}'
    na = dict(nur_angemeldet=nur_angemeldet, konto=konto)
    start = "bei der Anmeldung" if nur_angemeldet else "beim Hochfahren"
    liste = [("Rohrlaser-Server starten", start, basis.format("starten"),
              aufgabe_xml(programm, basis.format("starten"), beim_start=True, **na)),
             (sa.AUFGABE, f"{start} (1 min später)", basis.format(sa.BEFEHL),
              aufgabe_xml(programm, basis.format(sa.BEFEHL), beim_start=True, verzoegerung="PT1M", **na)),
             ("Rohrlaser-Server Sicherung", "täglich " + ", ".join(zeiten) + ", verpasste nachholen"
              + (", nur bei Anmeldung" if nur_angemeldet else ""),
              basis.format("sichern"), aufgabe_xml(programm, basis.format("sichern"), uhrzeiten=zeiten,
                                                   zeitlimit="PT6H", **na))]
    if anlegen is None:
        anlegen = os.name == "nt"
    out = []
    for name, wann, argumente, xml in liste:
        args = ["schtasks", "/Create", "/F", "/TN", name, "/XML", "<XML>", "/RU", konto] \
            + (["/IT"] if nur_angemeldet else [])
        if anlegen:
            with tempfile.TemporaryDirectory() as tmp:
                datei = Path(tmp) / "aufgabe.xml"
                datei.write_text(xml, encoding="utf-16")
                befehl = [str(datei) if a == "<XML>" else a for a in args] + (["/RP", passwort] if passwort and not nur_angemeldet else [])
                r = subprocess.run(befehl, capture_output=True, text=True)
            if r.returncode != 0:
                text = (r.stderr or r.stdout).strip()[:300]
                raise SicherungFehler(f"Aufgabe {name}: {text}" + (f" {KENNWORT_HINWEIS}" if kennwort_falsch(text)
                                                                   else ""))
        out.append((name, f"{wann}: \"{programm}\" {argumente} (Konto {konto})"))
    if anlegen:     # 02.12.2026: erst wenn die neuen Aufgaben stehen, die alte „Rohrlaser-Server Rechner“ austragen
        for befehl in (["schtasks", "/End", "/TN", sa.ALT_AUFGABE], ["schtasks", "/Delete", "/F", "/TN", sa.ALT_AUFGABE]):
            with contextlib.suppress(OSError):
                subprocess.run(befehl, capture_output=True, text=True)
    return out
