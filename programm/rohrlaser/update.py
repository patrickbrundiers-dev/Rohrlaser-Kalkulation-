"""Online-Update: nur geänderte Programmdateien herunterladen und austauschen.

Der Build (programm/update_paket.py) schreibt eine Dateiliste Update.json mit Prüfsumme (SHA256) und Größe jeder
Programmdatei und packt die Dateien in Pakete: große Dateien (ab 1 MB) einzeln, kleine Dateien je Ordner
gebündelt. Jedes Paket ist ein ZIP, dessen Einträge nach der Prüfsumme ihres Inhalts heißen; der Paketname hängt
nur vom Inhalt ab. Unveränderte Pakete behalten so ihren Namen und werden beim Veröffentlichen nicht neu
hochgeladen, und das Programm lädt nur die Pakete, in denen eine geänderte Datei steckt.

Austausch im laufenden Programm: Windows erlaubt, eine laufende .exe und geladene DLLs umzubenennen, aber nicht zu
überschreiben. Die alten Dateien wandern deshalb nach _update/alt, die neuen an ihren Platz; beim nächsten Start
wird _update gelöscht. Geht unterwegs etwas schief, kommt jede alte Datei an ihren Platz zurück.
Seit 0.9.53 tauscht das Programm erst aus, nachdem es sich geordnet beendet hat (update_fenster.nach_beenden).
Vorher prüft gesperrte_dateien jede betroffene Datei (Umbenennen hin und zurück); hält ein anderes Programm eine
Datei fest (z. B. die Anleitung im PDF-Betrachter, der Virenscanner), wartet warten_bis_frei bis zu SPERR_WARTEN_S.
Nur Dateien aus der Dateiliste werden angefasst, Daten, Angebote und andere eigene Dateien nie.

Seit 01.12.2026 (Auftrag Patrick „Updates nur noch über .rlupdate“): Das installierte Programm liest Updates nur
noch aus Dateipfaden – einer Update-Datei (.rlupdate, update_verteilen) oder einem internen Update-Ordner (lokal,
USB-Stick, Netzwerkfreigabe im Firmennetz). Jede Adresse mit Schema (http://, https://, ftp://, file://) wird
abgelehnt (quelle_pruefen); im Updatepfad gibt es keinen Netzwerkcode mehr (keine HTTP-Bibliothek, kein Proxy, kein DNS).

Prüfungen gegen eine gefälschte oder kaputte Dateiliste (Audit 24.10.2026, H1): Pfade nach Windows-Regeln
(sicherer_pfad: Groß-/Kleinschreibung, Punkt/Leerzeichen am Ende, reservierte Namen), Prüfsummen nur als Hex,
Produkt und Komponente (ziel_pruefen), keine Verknüpfungen (Symlink/Junction) im Zielpfad, Größengrenzen für Dateiliste, Pakete und Dateien, freier
Speicherplatz vor dem Laden. Absturz mitten im Austausch (H2): vor dem ersten Verschieben steht ein Journal in
_update/journal.json; findet der nächste Start es noch, stellt nach_absturz() die alten Dateien zurück.

Ohne Qt, damit der Build dieselbe Paketbildung benutzt (programm/update_paket.py).
"""
import base64
import datetime
import hashlib
import json
import logging
import os
import re
import shutil
import time
import uuid
import zipfile
import zlib
from pathlib import Path

from . import NAME, PROGRAMM_ID, VERSION

DATEILISTE = "Update.json"
SPERRLISTE = "Sperrliste.json"      # Lizenz: signierte Sperrliste, neben Update.json in der Update-Datei
ARBEITSORDNER = "_update"           # im Programmordner: Download, Zwischenstand und alte Dateien
VORIGE = "_vorige"                  # im Programmordner: Dateien der vorigen Version (vorige_version, 19.11.2026)
# Dateiliste und Pakete liegen zusammen in der Update-Datei (.rlupdate); "adresse" bleibt leer.
# Manifest (Update.json, signiert): wofür die Update-Datei gilt (ziel_pruefen). Kalkulation = Desktop und Server
# (dasselbe Programm), Auslastung hat eine eigene Komponente und einen eigenen Signatur-Kontext.
PRODUKT = "rohrlaser"
KOMPONENTE = "kalkulation"
PAKETFORMAT = 2                     # 2 = Manifest mit produkt/komponente/update_id (01.12.2026); „format“ bleibt 1
HERAUSGEBER = "NexTube Build"
GROSS = 1 << 20                     # ab 1 MB eigenes Paket
PAKET_MAX = 8 << 20                 # kleine Dateien eines Ordners (3 Ebenen) bis etwa 8 MB je Paket
# nie in der Dateiliste, nie angefasst; Portabel.ini liegt nur im ZIP (installiert fehlt sie, siehe orte.py)
NIE = (DATEILISTE, DATEILISTE + ".sig", ARBEITSORDNER, VORIGE, "Daten", "Angebote", "Portabel.ini")
STUECK = 1 << 16
# Download der Pakete (Firmennetz 26.10.2026: Abbruch nach ein paar Prozent): Wartezeiten in s zwischen neuen
# Versuchen nach einem Verbindungsabbruch (fortgesetzt an der Abbruchstelle), Zeitlimit je Lesevorgang
SPERR_WARTEN_S = 30                 # so lange auf eine gesperrte Datei warten, bevor das Programm nachfragt
KURZ_WARTEN_S = 5                   # beim Austausch selbst: kurze Sperren (Virenscanner) abwarten
_ersetzen = os.replace              # Tests setzen hier eine Sperre ein
JOURNAL = "journal.json"            # in _update: laufender Austausch (einspielen), nach_absturz() stellt zurück
# Grenzen gegen kaputte oder gefälschte Dateilisten und Pakete
LISTE_MAX = 16 << 20                # Update.json
DATEI_MAX = 1 << 30                 # eine Programmdatei
PAKET_GROESSE_MAX = 1 << 30         # ein Paket
DATEIEN_MAX = 20000                 # Einträge in der Dateiliste
PLATZ_RESERVE = 100 << 20           # so viel soll nach Laden und Entpacken noch frei bleiben
SIGNATUR = DATEILISTE + ".sig"      # neben Update.json: Ed25519-Signatur der exakten Bytes (signatur_pruefen)
SIGNATUR_KONTEXT = b"Rohrlaser-Update.json/1\n"    # vor die Bytes gesetzt: die Signatur gilt nur für Dateilisten
SIGNATUR_MAX = 16 << 10
_SHA = re.compile(r"[0-9a-f]{64}")
_PAKET = re.compile(r"[dp]-[0-9a-f]{40}\.zip")
_RESERVIERT = {"con", "prn", "aux", "nul", "clock$", "conin$", "conout$",
               *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}
_VERBOTEN = set('\\:*?"<>|')


_log = logging.getLogger("rohrlaser")    # Protokoll (protokoll.py richtet es ein)


class UpdateFehler(Exception):
    pass


class Abbruch(UpdateFehler):
    pass


class DateiGesperrt(UpdateFehler):
    """Eine Programmdatei lässt sich nicht austauschen, weil ein anderes Programm sie festhält. dateien: rel. Pfade."""

    def __init__(self, dateien, text=""):
        self.dateien = list(dateien)
        super().__init__(text or sperr_text(self.dateien))


def ist_sperre(e):
    """OSError durch eine von einem anderen Prozess benutzte Datei (Windows: Fehler 5, 32, 33)."""
    return isinstance(e, PermissionError) or getattr(e, "winerror", None) in (5, 32, 33)


NACHHOLEN = "nachholen"              # in _update: Anleitungen, die beim Update gesperrt waren (nachholen())


def sperrer(pfad):
    """Prozesse, die die Datei gerade festhalten (Windows-Neustart-Manager): [(Prozessnummer, Name)], sonst [].
    Jeder Fehler ergibt []."""
    if os.name != "nt":
        return []
    try:
        import ctypes
        from ctypes import wintypes

        class _Prozess(ctypes.Structure):
            _fields_ = [("pid", wintypes.DWORD), ("start", wintypes.FILETIME)]

        class _Info(ctypes.Structure):
            _fields_ = [("prozess", _Prozess), ("name", wintypes.WCHAR * 256), ("dienst", wintypes.WCHAR * 64),
                        ("art", wintypes.DWORD), ("status", wintypes.ULONG), ("sitzung", wintypes.DWORD),
                        ("neustartbar", wintypes.BOOL)]

        rm = ctypes.WinDLL("rstrtmgr")
        sitzung, schluessel = wintypes.DWORD(), ctypes.create_unicode_buffer(64)
        if rm.RmStartSession(ctypes.byref(sitzung), 0, schluessel):
            return []
        try:
            dateien = (wintypes.LPCWSTR * 1)(str(pfad))
            if rm.RmRegisterResources(sitzung, 1, dateien, 0, None, 0, None):
                return []
            noetig, anzahl, grund = wintypes.UINT(0), wintypes.UINT(0), wintypes.DWORD()
            rm.RmGetList(sitzung, ctypes.byref(noetig), ctypes.byref(anzahl), None, ctypes.byref(grund))
            if not noetig.value:
                return []
            infos = (_Info * noetig.value)()
            anzahl = wintypes.UINT(noetig.value)
            if rm.RmGetList(sitzung, ctypes.byref(noetig), ctypes.byref(anzahl), infos, ctypes.byref(grund)):
                return []
            return sorted({(int(i.prozess.pid), i.name or f"Prozess {i.prozess.pid}") for i in infos[:anzahl.value]})
        finally:
            rm.RmEndSession(sitzung)
    except Exception:       # noqa: BLE001 – nur Zusatzinfo
        return []


def wer_sperrt(pfad, ordner=None):
    """Namen der Programme, die die Datei gerade festhalten (sperrer), sonst []. Nur für die Meldung und das
    Protokoll; dieses Programm selbst heißt „dieses Update-Fenster“, weitere Prozesse dieses Programms bekommen
    ihre Prozessnummer dazu (Hilfsprozess oder hängendes zweites Fenster, im Task-Manager unter Details)."""
    eigen = os.getpid()
    out = set()
    for pid, name in sperrer(pfad):
        if pid == eigen:
            out.add("diesem Update-Fenster selbst")
        elif ordner is not None and _im_ordner(prozess_pfad(pid), ordner):
            out.add(f"{name} im Hintergrund (Prozess {pid})")
        else:
            out.add(name)
    return sorted(out)


def prozess_pfad(pid):
    """Pfad der .exe des Prozesses pid oder None (kein Zugriff, beendet, anderes Betriebssystem)."""
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            k.OpenProcess.restype = wintypes.HANDLE
            h = k.OpenProcess(0x1000, False, int(pid))         # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return None
            try:
                puffer, laenge = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
                if not k.QueryFullProcessImageNameW(h, 0, puffer, ctypes.byref(laenge)):
                    return None
                return Path(puffer.value)
            finally:
                k.CloseHandle(h)
        return Path(os.readlink(f"/proc/{int(pid)}/exe"))
    except (OSError, ValueError, AttributeError):
        return None


def _norm(pfad):
    return os.path.normcase(os.path.abspath(os.fspath(pfad)))


def _im_ordner(pfad, ordner):
    """True, wenn pfad im Programmordner (oder einem Unterordner) liegt."""
    if pfad is None:
        return False
    p, o = _norm(pfad), _norm(ordner)
    while True:
        if p == o:
            return True
        oben = os.path.dirname(p)
        if oben == p:
            return False
        p = oben


def programm_reste(ordner, dateien, finden=None, pfad=None):
    """Andere laufende Prozesse DIESES Programms (ihre .exe liegt im Programmordner, nicht dieser Prozess), die eine
    der Dateien (rel. Pfade) festhalten: {Prozessnummer: Name}. Typisch: Hilfsprozesse (parallel.py, --optimierer)
    oder ein hängendes, unsichtbares zweites Fenster. finden/pfad ersetzen sperrer/prozess_pfad (Tests)."""
    finden, pfad = finden or sperrer, pfad or prozess_pfad
    eigen, out = os.getpid(), {}
    for rel in dateien:
        for pid, name in finden(Path(ordner) / rel):
            if pid != eigen and pid not in out and _im_ordner(pfad(pid), ordner):
                out[pid] = name
    return out


def prozesse_beenden(pids, ordner, pfad=None, warten_s=5):
    """Prozesse beenden, aber nur solche, deren .exe im Programmordner liegt (nie fremde Programme). Ergebnis:
    Liste der beendeten Prozessnummern."""
    pfad = pfad or prozess_pfad
    beendet = []
    for pid in pids:
        if pid == os.getpid() or not _im_ordner(pfad(pid), ordner):
            continue
        try:
            if os.name == "nt":
                import ctypes
                from ctypes import wintypes
                k = ctypes.WinDLL("kernel32", use_last_error=True)
                k.OpenProcess.restype = wintypes.HANDLE
                h = k.OpenProcess(0x0001 | 0x00100000 | 0x1000, False, int(pid))   # TERMINATE|SYNCHRONIZE|QUERY
                if not h:
                    continue
                try:
                    if k.TerminateProcess(h, 1):
                        k.WaitForSingleObject(h, int(warten_s * 1000))
                        beendet.append(pid)
                finally:
                    k.CloseHandle(h)
            else:
                import signal
                os.kill(int(pid), signal.SIGTERM)
                ende = time.monotonic() + warten_s
                while time.monotonic() < ende and _laeuft(pid):
                    time.sleep(0.05)
                beendet.append(pid)
        except (OSError, ValueError, AttributeError):
            continue
    return beendet


def _laeuft(pid):
    try:
        os.kill(int(pid), 0)
    except OSError:
        return False
    try:                        # Zombie (beendet, Eltern hat noch nicht abgeholt) zählt als beendet
        with open(f"/proc/{int(pid)}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return True


def nur_anleitungen(dateien):
    """True, wenn alle gesperrten Dateien Anleitungen (PDF) sind: die tauscht das Update später (nachholen)."""
    return bool(dateien) and all(str(r).lower().endswith(".pdf") for r in dateien)


def sperr_grund(rel, ordner=None):
    """Wahrscheinlicher Grund, warum die Datei rel festgehalten wird (für die Meldung); mit ordner auch das
    Programm, das sie festhält (wer_sperrt)."""
    wer = wer_sperrt(Path(ordner) / rel, ordner) if ordner is not None else []
    if wer:
        if any("im Hintergrund" in w or "selbst" in w for w in wer):
            return f"noch geöffnet von {', '.join(wer)}"
        return f"geöffnet in {', '.join(wer)} – bitte dort schließen"
    p = str(rel).replace("\\", "/").lower()
    if p.endswith(".pdf"):
        return "in einem PDF-Programm, der Explorer-Vorschau oder vom Virenscanner geöffnet"
    if p.startswith("step-import/"):
        return "der STEP-Import läuft noch – bitte im Task-Manager „STEP-Import“ beenden"
    return ("von einem anderen Programm benutzt (Virenscanner, Explorer-Vorschau oder ein zweites "
            f"{NAME}-Fenster) – bitte schließen")


def sperr_text(dateien, ordner=None):
    zeilen = [f"• {rel}: {sperr_grund(rel, ordner)}" for rel in list(dateien)[:8]]
    if len(dateien) > 8:
        zeilen.append(f"• … und {len(dateien) - 8} weitere")
    return "Diese Programmdateien sind noch geöffnet und lassen sich nicht austauschen:\n" + "\n".join(zeilen)


def pruefsumme(pfad):
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for teil in iter(lambda: f.read(1 << 20), b""):
            h.update(teil)
    return h.hexdigest()


# Kompression der Pakete (Update-Datei verkleinern, 29.11.2026): LZMA statt Deflate, im Bau 0.9.571 rund 22 % kleiner.
# Alle verteilten Stände lesen LZMA (zipfile mit lzma/_lzma in der .exe, geprüft); geprüft wird wie bisher die
# Prüfsumme jeder entpackten Datei.
KOMPRESSION = zipfile.ZIP_LZMA


def _zip_eintrag(name):
    """Eintrag mit festem Datum: gleicher Inhalt ergibt Byte für Byte dasselbe Paket."""
    z = zipfile.ZipInfo(name, date_time=(2000, 1, 1, 0, 0, 0))
    z.compress_type = KOMPRESSION
    z.external_attr = 0o644 << 16
    return z


# ------------------------------------------------------------------ Build: Dateiliste und Pakete erzeugen
def programmdateien(ordner):
    """{relativer Pfad mit '/': Path} aller Programmdateien (ohne Dateiliste, Daten, Ablage, Update-Ordner)."""
    ordner = Path(ordner)
    dateien = {}
    for p in sorted(ordner.rglob("*")):
        rel = p.relative_to(ordner).as_posix()
        if p.is_file() and rel.split("/")[0] not in NIE:
            dateien[rel] = p
    return dateien


def pakete_bilden(dateien):
    """dateien: {rel: (sha256, groesse)} -> {rel: Paketname}. Nur vom Inhalt abhängig, stabil von Build zu Build.
    Gleiche kleine Dateien an mehreren Stellen (Hauptprogramm und STEP-Import) liegen nur einmal in einem Paket; die
    anderen Pfade verweisen auf dieses Paket (laden() holt Einträge über die Prüfsumme, 29.11.2026)."""
    zuordnung, gruppen, erster, doppelt = {}, {}, {}, {}
    for rel in sorted(dateien):
        sha, groesse = dateien[rel]
        if groesse >= GROSS:
            zuordnung[rel] = f"d-{sha[:40]}.zip"
        elif sha in erster:
            doppelt[rel] = erster[sha]
        else:
            erster[sha] = rel
            gruppen.setdefault("/".join(rel.split("/")[:-1][:3]), []).append(rel)   # höchstens 3 Ordnerebenen
    for ordner, namen in gruppen.items():
        k = max(1, -(-sum(dateien[r][1] for r in namen) // PAKET_MAX))
        teile = {}
        for rel in namen:       # große Ordner nach Dateiname (CRC) aufteilen: eine geänderte Datei ändert nur ihr Teilpaket
            teile.setdefault(zlib.crc32(rel.rpartition("/")[2].encode()) % k, []).append(rel)
        for teil in teile.values():
            kennung = hashlib.sha256("\n".join(sorted({dateien[r][0] for r in teil})).encode()).hexdigest()
            for rel in teil:
                zuordnung[rel] = f"p-{kennung[:40]}.zip"
    for rel, vorbild in doppelt.items():
        zuordnung[rel] = zuordnung[vorbild]
    return zuordnung


def _paket_schreiben(datei, eintraege):
    """Ein Paket schreiben: eintraege {sha256: Pfad}. Ergebnis: dict(groesse, sha256)."""
    with zipfile.ZipFile(datei, "w") as z:
        for sha in sorted(eintraege):
            z.writestr(_zip_eintrag(sha), eintraege[sha].read_bytes())
    return dict(groesse=datei.stat().st_size, sha256=pruefsumme(datei))


def erstellen(programm, ziel, stand, commit="", aenderung="", adresse="", datum=None, schema=None,
              komponente=KOMPONENTE, mindestversion="", herausgeber=HERAUSGEBER):
    """Dateiliste und Pakete für den Programmordner `programm` nach `ziel` schreiben. Ergebnis: Dateiliste (dict).
    schema: Schemaversion der Datenbank dieses Programms (Prüfung der Verträglichkeit vor dem Update).
    Manifest (01.12.2026): produkt, komponente, paketformat, update_id, herausgeber, erstellt, optional
    mindestversion (ziel_pruefen). adresse wird nur noch zur Information mitgeschrieben, nie zum Laden benutzt."""
    ziel = Path(ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    pfade = programmdateien(programm)
    info = {rel: (pruefsumme(p), p.stat().st_size) for rel, p in pfade.items()}
    zuordnung = pakete_bilden(info)
    inhalt = {}
    for rel, paket in zuordnung.items():
        inhalt.setdefault(paket, {})[info[rel][0]] = pfade[rel]
    # LZMA ist langsam (etwa 3 MB/s je Kern) und gibt beim Packen die GIL frei: Pakete parallel, größte zuerst.
    # Jedes Paket hängt nur von seinem Inhalt ab, das Ergebnis ist unabhängig von der Reihenfolge Byte für Byte gleich.
    from concurrent.futures import ThreadPoolExecutor
    groesse = {p: sum(pfad.stat().st_size for pfad in eintraege.values()) for p, eintraege in inhalt.items()}
    reihe = sorted(inhalt, key=lambda p: (-groesse[p], p))
    with ThreadPoolExecutor(max_workers=max(1, min(8, os.cpu_count() or 1))) as pool:
        fertig = dict(zip(reihe, pool.map(lambda p: _paket_schreiben(ziel / p, inhalt[p]), reihe)))
    pakete = {p: fertig[p] for p in sorted(fertig)}
    dateien = {rel: dict(sha256=info[rel][0], groesse=info[rel][1], paket=zuordnung[rel]) for rel in sorted(info)}
    inhalt_sha = hashlib.sha256(json.dumps(dateien, sort_keys=True).encode("utf-8")).hexdigest()
    liste = dict(format=1, paketformat=PAKETFORMAT, produkt=PRODUKT, komponente=komponente, programm=PROGRAMM_ID,
                 version=VERSION, stand=int(stand), commit=commit,
                 datum=datum or datetime.date.today().isoformat(),
                 erstellt=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                 herausgeber=herausgeber, update_id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{komponente}/{stand}/"
                                                                                       f"{inhalt_sha}")),
                 aenderung=aenderung, adresse=adresse, dateien=dateien, pakete=pakete)
    if mindestversion:
        liste["mindestversion"] = str(mindestversion)
    if schema is not None:
        liste["schema"] = int(schema)
    if not commit:
        del liste["commit"]         # öffentlich: kein Commit des privaten Repositorys (Audit H4)
    (ziel / DATEILISTE).write_text(json.dumps(liste, indent=1, ensure_ascii=False), encoding="utf-8")
    return liste


# ------------------------------------------------------------------ Programm: prüfen, laden, austauschen
def lokale_liste(ordner):
    """Dateiliste des installierten Stands oder None (z. B. beim Entwickeln)."""
    try:
        return json.loads((Path(ordner) / DATEILISTE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def stand_text(liste):
    if not liste:
        return VERSION
    datum = liste.get("datum") or ""
    try:
        datum = datetime.date.fromisoformat(datum).strftime("%d.%m.%Y")
    except ValueError:
        pass
    return f"{liste.get('version') or VERSION} (Stand {liste.get('stand')}{' vom ' + datum if datum else ''})"


_SCHEMA = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:(//|[^\\/]{2,})")


def ist_adresse(quelle):
    """Ist quelle eine Adresse mit Schema (http://, https://, ftp://, file://, mailto: …) statt eines Pfads? Ein
    Laufwerk (C:\\…, C:/…) und ein UNC-Pfad (\\\\server\\freigabe) sind Pfade."""
    q = str(quelle or "").strip()
    return bool(_SCHEMA.match(q)) and not re.match(r"^[A-Za-z]:[\\/]", q)


def quelle_pruefen(quelle):
    """Nur Dateipfade sind Update-Quellen (lokal, USB-Stick, Netzwerkfreigabe im Firmennetz). Jede Adresse wird
    abgelehnt – das installierte Programm lädt nichts aus dem Internet (Patrick 01.12.2026). Ergebnis: Pfad (str)."""
    q = str(quelle or "").strip()
    if not q:
        raise UpdateFehler("Keine Update-Quelle angegeben.")
    if ist_adresse(q):
        raise UpdateFehler(f"{q[:120]}: Updates gibt es nur aus einer Update-Datei (.rlupdate) oder einem internen "
                           "Update-Ordner (lokal, USB-Stick, Netzwerkordner im Firmennetz). Internetadressen werden "
                           "nicht unterstützt.")
    return q


def _oeffnen(quelle, timeout=None, ab=0):
    """Pfad öffnen (nur Dateien, quelle_pruefen). timeout und ab gibt es nur noch aus Verträglichkeit."""
    return open(quelle_pruefen(quelle), "rb")


OFFLINE_HINWEIS = ("Updates kommen nur aus einer Update-Datei (.rlupdate) oder einem internen Update-Ordner: "
                   "Hilfe → Update-Center → „Update aus .rlupdate installieren …“.")


def holen(quelle, ziel=None, fortschritt=None, timeout=None, grenze=None, warten=(), melden=None, schlafen=None):
    """Datei aus einem Pfad lesen (lokal, USB-Stick, Firmennetz); mit ziel dorthin schreiben (erst ziel.teil, dann
    umbenennen), sonst Bytes zurück. Adressen (http/https …) lehnt quelle_pruefen ab. fortschritt(bytes) wird je
    Stück aufgerufen und kann mit Abbruch abbrechen. grenze: höchstens so viele Bytes, sonst UpdateFehler (gegen
    aufgeblähte Dateien). timeout, warten, melden, schlafen: ohne Wirkung (früher Wiederholen nach Netzabbruch)."""
    quelle = quelle_pruefen(quelle)
    try:
        if ziel is None:
            with open(quelle, "rb") as r:
                daten = r.read() if grenze is None else r.read(grenze + 1)
            if grenze is not None and len(daten) > grenze:
                raise UpdateFehler(f"{quelle} ist größer als erwartet ({grenze} Byte).")
            return daten
        ziel = Path(ziel)
        teil = ziel.with_name(ziel.name + ".teil")
        n = 0
        try:
            with open(quelle, "rb") as r, open(teil, "wb") as f:
                for stueck in iter(lambda: r.read(STUECK), b""):
                    n += len(stueck)
                    if grenze is not None and n > grenze:
                        raise UpdateFehler(f"{quelle} ist größer als erwartet ({grenze} Byte).")
                    f.write(stueck)
                    if fortschritt:
                        fortschritt(len(stueck))
            os.replace(teil, ziel)
        except BaseException:
            teil.unlink(missing_ok=True)
            raise
        return ziel
    except (Abbruch, UpdateFehler):
        raise
    except OSError as e:
        raise UpdateFehler(f"{quelle} lässt sich nicht lesen: {e}") from e


def update_schluessel():
    from .update_schluessel import SCHLUESSEL
    return SCHLUESSEL


def daneben(quelle, name):
    """Pfad einer Datei im selben Ordner wie die Dateiliste (Signatur, Sperrliste)."""
    return str(Path(quelle_pruefen(quelle)).parent / name)


def signatur_erstellen(daten, privat, schluessel_id):
    """Signatur (Inhalt von Update.json.sig) zu den exakten Bytes daten. privat: Ed25519PrivateKey (nur im Build bzw.
    Lizenz-Werkzeug)."""
    sig = privat.sign(SIGNATUR_KONTEXT + bytes(daten))
    return dict(format=1, algorithmus="ed25519", schluessel_id=schluessel_id,
                signatur=base64.b64encode(sig).decode("ascii"))


def signatur_pruefen(daten, signatur, schluessel):
    """Prüft die Signatur (Bytes oder dict aus Update.json.sig) zu den exakten Bytes daten mit einem der fest
    eingebauten öffentlichen Schlüssel. Nur Ed25519, nur bekannte Schlüssel-IDs; sonst UpdateFehler."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        s = json.loads(signatur) if isinstance(signatur, (bytes, str)) else signatur
        if not isinstance(s, dict) or s.get("format") != 1 or s.get("algorithmus") != "ed25519":
            raise ValueError("unbekanntes Format oder Verfahren")
        text = (schluessel or {}).get(s.get("schluessel_id"))
        if not text:
            raise ValueError(f"unbekannter Schlüssel {s.get('schluessel_id')!r}")
        Ed25519PublicKey.from_public_bytes(base64.b64decode(text)).verify(
            base64.b64decode(str(s.get("signatur")), validate=True), SIGNATUR_KONTEXT + bytes(daten))
    except (InvalidSignature, ValueError, TypeError) as e:
        raise UpdateFehler("Die Dateiliste des Updates ist nicht gültig signiert"
                           + (f" ({e})" if str(e) else "") + ". Das Update wird nicht eingespielt, das Programm "
                           "bleibt, wie es ist.") from e


def online_liste(quelle, timeout=15, schluessel=None, komponente=KOMPONENTE, programm=PROGRAMM_ID):
    """Dateiliste aus einem Pfad (ausgepackte Update-Datei oder Update-Ordner) lesen und prüfen. Der Name stammt
    aus der Zeit des Online-Updates; gelesen wird nur noch von der Platte bzw. aus dem Firmennetz.
    Stehen öffentliche Schlüssel in update_schluessel.py (bzw. schluessel), gilt sie nur mit gültiger Signatur
    Update.json.sig – geprüft vor jeder Verwendung ihres Inhalts. Passen Liste und Signatur nicht zusammen, wird
    einmal neu gelesen (der Admin schreibt im Update-Ordner gerade beide). Danach Aufbau (liste_pruefen) und Ziel
    (ziel_pruefen: Produkt, Komponente)."""
    schluessel = update_schluessel() if schluessel is None else schluessel
    signatur = None
    for versuch in range(2):
        daten = holen(quelle, timeout=timeout, grenze=LISTE_MAX)
        if not schluessel:
            break
        try:
            signatur = holen(daneben(quelle, SIGNATUR), timeout=timeout, grenze=SIGNATUR_MAX)
            signatur_pruefen(daten, signatur, schluessel)
            break
        except UpdateFehler:
            if versuch:
                raise
            time.sleep(0.5)
    try:
        liste = Dateiliste(json.loads(daten))
    except (ValueError, TypeError) as e:
        raise UpdateFehler(f"Die Dateiliste {quelle} ist beschädigt: {e}") from e
    liste_pruefen(liste, quelle)
    ziel_pruefen(liste, komponente, programm, quelle)
    liste.roh, liste.signatur = bytes(daten), signatur
    return liste


class Dateiliste(dict):
    """Geladene Dateiliste mit ihren exakten Bytes (roh) und der Signatur dazu (Bytes oder None): einspielen legt
    beide unverändert in den Programmordner, damit echtheit.py die eigenen Dateien beim Start gegen eine signierte
    Liste prüfen kann."""
    roh = None
    signatur = None


def _ganzzahl(wert, hoechstens):
    return isinstance(wert, int) and not isinstance(wert, bool) and 0 <= wert <= hoechstens


def liste_pruefen(liste, quelle=""):
    """Aufbau der Dateiliste prüfen, bevor irgendein Wert benutzt wird: Format, Pfade (sicherer_pfad, unter Windows
    ohne Groß-/Kleinschreibung eindeutig), Prüfsummen als Hex, Größen, Paketnamen, jedes Paket mit Größe."""
    if not isinstance(liste, dict) or liste.get("format") != 1 or not isinstance(liste.get("dateien"), dict) \
            or not liste["dateien"] or not isinstance(liste.get("pakete"), dict):
        raise UpdateFehler(f"Die Dateiliste {quelle} hat ein unbekanntes Format.")
    if len(liste["dateien"]) > DATEIEN_MAX or not _ganzzahl(liste.get("stand"), 10 ** 9):
        raise UpdateFehler(f"Die Dateiliste {quelle} ist unplausibel.")
    gesehen = set()
    for rel, d in liste["dateien"].items():
        if not sicherer_pfad(rel) or not isinstance(d, dict) or not _SHA.fullmatch(str(d.get("sha256"))) \
                or not _ganzzahl(d.get("groesse"), DATEI_MAX) or not _PAKET.fullmatch(str(d.get("paket"))) \
                or d["paket"] not in liste["pakete"] or rel.casefold() in gesehen:
            raise UpdateFehler(f"Die Dateiliste {quelle} enthält einen ungültigen Eintrag: {rel}")
        gesehen.add(rel.casefold())
    for name, p in liste["pakete"].items():
        if not _PAKET.fullmatch(str(name)) or not isinstance(p, dict) \
                or not _ganzzahl(p.get("groesse"), PAKET_GROESSE_MAX) \
                or ("sha256" in p and not _SHA.fullmatch(str(p["sha256"]))):
            raise UpdateFehler(f"Die Dateiliste {quelle} enthält ein ungültiges Paket: {name}")
    for feld in ("produkt", "komponente", "update_id", "herausgeber", "mindestversion", "erstellt", "programm"):
        if feld in liste and not (isinstance(liste[feld], str) and 0 < len(liste[feld]) <= 200):
            raise UpdateFehler(f"Die Dateiliste {quelle} enthält ein ungültiges Feld: {feld}")
    # „adresse“ (frühere Download-Adresse der Pakete) wird nicht mehr benutzt: Pakete liegen immer neben der Liste.


def ziel_pruefen(liste, komponente=KOMPONENTE, programm=PROGRAMM_ID, quelle=""):
    """Gilt die Update-Datei für dieses Programm? Produkt und Komponente müssen passen, wenn sie im Manifest stehen
    (ab 01.12.2026 immer). Ältere Listen ohne diese Felder gelten nur über ihren Signatur-Kontext: Kalkulation und
    Auslastung signieren mit verschiedenen Kontexten, eine fremde Liste scheitert schon an der Signatur. Eine
    Mindestversion (mindestversion) muss installiert sein."""
    if liste.get("produkt") not in (None, PRODUKT):
        raise UpdateFehler(f"Die Update-Datei {quelle} gehört zu einem anderen Produkt ({liste.get('produkt')}).")
    if liste.get("komponente") not in (None, komponente):
        raise UpdateFehler(f"Die Update-Datei {quelle} ist für „{liste.get('komponente')}“, nicht für "
                           f"„{komponente}“. Bitte die passende Update-Datei wählen.")
    if programm and liste.get("programm") not in (None, programm):
        raise UpdateFehler(f"Die Update-Datei {quelle} gehört zu einem anderen Programm ({liste.get('programm')}).")
    mind = liste.get("mindestversion")
    if mind and _versionstupel(VERSION) and _versionstupel(VERSION) < _versionstupel(mind):
        raise UpdateFehler(f"Die Update-Datei {quelle} setzt mindestens Version {mind} voraus, installiert ist "
                           f"{VERSION}. Bitte zuerst eine Zwischenversion einspielen.")


def _versionstupel(v):
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return ()


def sperrliste_lesen(quelle):
    """Signierte Sperrliste der Lizenz (Bytes) neben der Dateiliste einer Update-Datei bzw. eines Update-Ordners,
    sonst None. Ersetzt den früheren Abruf beim Online-Update-Check (kein Netz, kein Zeitabgleich mehr)."""
    try:
        return holen(daneben(quelle, SPERRLISTE), grenze=1 << 20)
    except UpdateFehler:
        return None


def manifest_text(liste):
    """Kurzbeschreibung für Prüfdialog und Protokoll: Komponente, Version, Herausgeber, Signatur, Update-ID."""
    sig = {}
    try:
        sig = json.loads(liste.signatur) if getattr(liste, "signatur", None) else {}
    except (TypeError, ValueError):
        sig = {}
    return dict(produkt=liste.get("produkt") or PRODUKT, komponente=liste.get("komponente") or "(ältere Datei)",
                version=liste.get("version") or "", stand=liste.get("stand"), datum=liste.get("datum") or "",
                erstellt=liste.get("erstellt") or "", herausgeber=liste.get("herausgeber") or "",
                update_id=liste.get("update_id") or "",
                signatur=(f"gültig (Schlüssel {sig.get('schluessel_id')})" if sig.get("schluessel_id")
                          else "ohne Signatur (nur Entwicklung)"),
                dateien=len(liste.get("dateien") or {}),
                groesse=sum(int((p or {}).get("groesse") or 0) for p in (liste.get("pakete") or {}).values()))


def sicherer_pfad(rel):
    """Nur Pfade innerhalb des Programmordners, nie Daten, Angebote oder der Update-Ordner – nach Windows-Regeln:
    ohne Groß-/Kleinschreibung (daten/ = Daten/), ohne Punkt oder Leerzeichen am Ende eines Teils (Windows schneidet
    sie ab: "Daten." = Daten), ohne reservierte Gerätenamen (CON, NUL, COM1 …), Steuer- und Sonderzeichen
    (\\ : * ? " < > |, auch keine Laufwerke, UNC-Pfade oder alternativen Datenströme)."""
    if not isinstance(rel, str) or not rel or len(rel) > 400 or rel.startswith("/"):
        return False
    if any(c in _VERBOTEN or ord(c) < 32 for c in rel):
        return False
    teile = rel.split("/")
    for t in teile:
        if t in ("", ".", "..") or t != t.rstrip(" .") or t.split(".")[0].rstrip(" ").casefold() in _RESERVIERT:
            return False
    return teile[0].casefold() not in {n.casefold() for n in NIE}


# Eigene Module, die es in früheren Ständen gab und die im Quelltext gelöscht sind (Supportpaket 02.12.2026: nach dem
# Entpacken von 0.9.608 über den alten Programmordner blieb update_netz.cp312-win_amd64.pyd liegen, die Echtheits-
# prüfung meldete sie als fremd -> Lesemodus). Nichts importiert sie mehr: ein liegengebliebener Rest ist harmlos,
# kein Befund, und wird beim Start bzw. beim Update weggeräumt. Beim Löschen eines Moduls hier eintragen
# (tests/test_echtheit.py vergleicht mit der Git-Historie).
FRUEHERE_MODULE = frozenset({
    "auftrag_fenster", "auftrag_spalten", "dokumente", "dokumente_dialog", "handy_export", "mappe_import",
    "nachfassen", "nesting_3d", "server_rechnen", "update_netz", "werkzeuge",
    # früheres Paket zugang/ (heute Module zugang_*.py): ein liegengebliebener Ordner überdeckt das heutige Modul
    # zugang beim Import – zählt nur als Rest, wenn er sich wegräumen ließ (echtheit.pruefen)
    "zugang/__init__", "zugang/ausweis", "zugang/authentifizierung", "zugang/berechtigung", "zugang/protokoll",
    "zugang/pruefstelle", "zugang/sitzungen"})
# eigene Ordner im Programm und im Messprogramm; nextube = neues Paket (Desktop Next Generation, E-15), dort heißen
# Reste mit Unterordner (z. B. "gemeinsam/zahlen")
RESTE_ORDNER = ("_internal/rohrlaser", "STEP-Import/_internal/rohrlaser", "_internal/nextube",
                "STEP-Import/_internal/nextube")
RESTE_ENDUNGEN = (".py", ".pyc", ".pyd", ".so")


def rest_name(rel):
    """Modulname eines Pfads in einem der eigenen Ordner ('zugang/ausweis' für …/zugang/ausweis.cp312-….pyd) oder
    None (anderer Ordner, keine Moduldatei)."""
    rel = str(rel).replace("\\", "/")
    for o in RESTE_ORDNER:
        if rel.casefold().startswith(o.casefold() + "/"):
            innen = rel[len(o) + 1:]
            if not innen.lower().endswith(RESTE_ENDUNGEN) or "__pycache__" in innen.split("/"):
                return None
            teile = innen.split("/")
            return "/".join(teile[:-1] + [teile[-1].split(".")[0]])
    return None


def ist_rest(rel):
    """True für eine Datei eines früheren, gelöschten eigenen Moduls (FRUEHERE_MODULE) in einem der eigenen Ordner."""
    return rest_name(rel) in FRUEHERE_MODULE


def reste(ordner):
    """Liegengebliebene Dateien früherer Module im Programmordner (rel. Pfade mit /, sortiert)."""
    ordner = Path(ordner)
    out = []
    for o in RESTE_ORDNER:
        d = ordner / o
        if not d.is_dir():
            continue
        for p in d.rglob("*"):
            rel = p.relative_to(ordner).as_posix()
            if p.is_file() and not _ist_link(p) and ist_rest(rel):
                out.append(rel)
    return sorted(out)


def reste_wegraeumen(ordner):
    """Reste früherer Module nach _update/reste-… verschieben (beim nächsten Start mit _update gelöscht).
    Ergebnis: (weggeräumt, nicht verschiebbar) als rel. Pfade; Fehler (z. B. ohne Schreibrecht) stören nicht."""
    ordner = Path(ordner)
    weg, bleibt = [], []
    ziel = ordner / ARBEITSORDNER / f"reste-{datetime.datetime.now():%Y%m%d-%H%M%S}"
    for rel in reste(ordner):
        try:
            (ziel / rel).parent.mkdir(parents=True, exist_ok=True)
            _ersetzen(ordner / rel, ziel / rel)
            weg.append(rel)
        except OSError:
            bleibt.append(rel)
    return weg, bleibt


def neuer(online, lokal):
    """Gibt es online einen neueren Stand als installiert?"""
    return int(online.get("stand") or 0) > int((lokal or {}).get("stand") or 0)


def paket_adresse(quelle, online, paket):
    """Pakete liegen immer im selben Ordner wie die Dateiliste (ausgepackte Update-Datei oder Update-Ordner)."""
    if not _PAKET.fullmatch(str(paket)):
        raise UpdateFehler(f"Ungültiger Paketname: {paket}")
    return str(Path(quelle_pruefen(quelle)).parent / paket)


def _ist_link(p):
    try:
        return p.is_symlink() or bool(getattr(p, "is_junction", lambda: False)())
    except OSError:
        return False


def links_pruefen(ordner, rels):
    """Kein Pfad des Updates darf durch eine Verknüpfung (Symlink, Junction) führen: sonst könnte das Update
    außerhalb des Programmordners schreiben. Geprüft wird jeder vorhandene Teil des Zielpfads."""
    ordner = Path(ordner)
    for rel in rels:
        p = ordner
        for teil in str(rel).split("/"):
            p = p / teil
            if _ist_link(p):
                raise UpdateFehler(f"{rel}: Der Zielpfad führt über eine Verknüpfung ({p.name}). Das Update wird "
                                   "aus Sicherheitsgründen nicht eingespielt.")
            if not p.exists():
                break


def planen(ordner, online, lokal=None, alle=False, fortschritt=None):
    """Welche Dateien fehlen oder sind anders (Prüfsumme der Datei auf der Platte), welche Pakete braucht es,
    welche Dateien des alten Stands fallen weg. alle=True tauscht jede Datei aus (Test)."""
    ordner = Path(ordner)
    dateien = online["dateien"]
    neu = []
    for i, (rel, d) in enumerate(dateien.items()):
        if fortschritt:
            fortschritt(i, len(dateien))
        p = ordner / rel
        if alle or not p.is_file() or p.stat().st_size != d["groesse"] or pruefsumme(p) != d["sha256"]:
            neu.append(rel)
    alt = set((lokal or {}).get("dateien") or ())
    weg = sorted(rel for rel in alt - set(dateien) if sicherer_pfad(rel) and (ordner / rel).is_file())
    # Reste früherer Module, die die alte Dateiliste nicht mehr kennt (Ordner von Hand überschrieben): mit weg
    weg += [rel for rel in reste(ordner) if rel not in dateien and rel not in weg]
    links_pruefen(ordner, neu + weg)
    pakete = sorted({dateien[rel]["paket"] for rel in neu})
    groesse = sum((online.get("pakete") or {}).get(p, {}).get("groesse", 0) for p in pakete)
    entpackt = sum(dateien[rel]["groesse"] for rel in neu)
    return dict(neu=neu, weg=weg, pakete=pakete, groesse=groesse, entpackt=entpackt)


def platz_pruefen(ordner, plan, frei=None):
    """Genug Platz für Pakete, entpackte Dateien und eine Reserve? Sonst UpdateFehler, bevor etwas geladen wird.
    frei: freie Bytes (Tests), sonst vom Laufwerk."""
    noetig = plan.get("groesse", 0) + plan.get("entpackt", 0) + PLATZ_RESERVE
    if frei is None:
        try:
            frei = shutil.disk_usage(ordner).free
        except OSError:
            return
    if frei < noetig:
        raise UpdateFehler(f"Zu wenig Speicherplatz für das Update: nötig etwa {noetig / 1e6:.0f} MB, frei "
                           f"{frei / 1e6:.0f} MB. Bitte Platz schaffen und noch einmal versuchen.")


def schreibrecht_pruefen(ordner):
    """Darf das Programm im Programmordner schreiben (Download nach _update, Austausch)? Sonst UpdateFehler mit
    Hinweis (portable Version in einem schreibgeschützten Ordner, z. B. C:\\Programme oder Netzlaufwerk)."""
    arbeit = Path(ordner) / ARBEITSORDNER
    probe = arbeit / "schreibprobe.tmp"
    try:
        (arbeit / "pakete").mkdir(parents=True, exist_ok=True)
        probe.write_bytes(b"x")
        probe.unlink()
    except OSError as e:
        raise UpdateFehler(f"Im Programmordner {ordner} darf das Programm nicht schreiben ({e}). Das Update braucht "
                           "dort Schreibrechte: die portable Version bitte in einen eigenen Ordner mit Schreibrechten "
                           "kopieren (nicht C:\\Programme, kein schreibgeschützter Netzordner).") from e


def _vorhanden(pfad, sha):
    """Liegt pfad schon fertig und geprüft da (aus einem abgebrochenen Versuch)?"""
    try:
        return pfad.is_file() and pruefsumme(pfad) == sha
    except OSError:
        return False


def laden(ordner, quelle, online, plan, fortschritt=None, melden=None, warten=(), schlafen=time.sleep):
    """Pakete aus dem Ordner der Dateiliste kopieren und die gebrauchten Dateien nach _update/neu/<sha256> auspacken
    (geprüft). Was ein früherer, abgebrochener Versuch schon kopiert oder entpackt hat (verwerfen(...,
    download_behalten=True)), wird nach Prüfung der Prüfsumme weiterverwendet. warten, schlafen: ohne Wirkung."""
    arbeit = Path(ordner) / ARBEITSORDNER
    neu_ordner = arbeit / "neu"
    schreibrecht_pruefen(ordner)
    neu_ordner.mkdir(parents=True, exist_ok=True)
    platz_pruefen(ordner, plan)
    gebraucht = {}
    for rel in plan["neu"]:
        d = online["dateien"][rel]
        if not _SHA.fullmatch(str(d["sha256"])):
            raise UpdateFehler(f"Ungültige Prüfsumme in der Dateiliste: {rel}")
        gebraucht.setdefault(d["paket"], {})[d["sha256"]] = d["groesse"]
    for paket in plan["pakete"]:
        info = (online.get("pakete") or {}).get(paket) or {}
        offen = {sha: g for sha, g in gebraucht[paket].items() if not _vorhanden(neu_ordner / sha, sha)}
        if not offen:           # schon beim letzten Versuch entpackt
            if fortschritt:
                fortschritt(info.get("groesse", 0))
            continue
        ziel = arbeit / "pakete" / paket
        for _versuch in range(1):
            if ziel.is_file() and ziel.stat().st_size >= info.get("groesse", PAKET_GROESSE_MAX):
                if info.get("sha256") and _vorhanden(ziel, info["sha256"]):     # schon ganz geladen
                    if fortschritt:
                        fortschritt(info["groesse"])
                    datei = ziel
                    break
                ziel.unlink()   # ganz da, aber falsch: neu laden
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ort = paket_adresse(quelle, online, paket)
            if not Path(ort).is_file():
                raise UpdateFehler(f"Paket {paket} lässt sich nicht laden: Es fehlt in der Update-Datei bzw. im "
                                   "Update-Ordner. Die Update-Datei ist unvollständig; bitte neu kopieren.")
            datei = holen(ort, ziel, fortschritt, grenze=info.get("groesse", PAKET_GROESSE_MAX))
            if not info.get("sha256") or pruefsumme(datei) == info["sha256"]:
                break
            datei.unlink()
            raise UpdateFehler(f"Prüfsumme des Pakets {paket} falsch: Die Update-Datei ist beschädigt oder "
                               "unvollständig kopiert. Bitte die Update-Datei erneut kopieren.")
        try:
            with zipfile.ZipFile(datei) as z:
                for sha, groesse in offen.items():
                    eintrag = z.getinfo(sha)
                    if eintrag.file_size != groesse or eintrag.is_dir():
                        raise UpdateFehler(f"Paket {paket}: Eintrag hat nicht die erwartete Größe")
                    ziel_datei = neu_ordner / sha
                    try:
                        with z.open(eintrag) as quelle_datei, open(ziel_datei, "wb") as f:
                            kopiert = 0      # nie mehr als angekündigt entpacken (ZIP-Bombe)
                            for teil in iter(lambda: quelle_datei.read(1 << 20), b""):
                                kopiert += len(teil)
                                if kopiert > groesse:
                                    raise UpdateFehler(f"Paket {paket}: Eintrag größer als angekündigt")
                                f.write(teil)
                        if pruefsumme(ziel_datei) != sha:
                            raise UpdateFehler(f"Prüfsumme falsch in {paket}")
                    except BaseException:
                        ziel_datei.unlink(missing_ok=True)
                        raise
        except (zipfile.BadZipFile, KeyError) as e:
            datei.unlink(missing_ok=True)
            raise UpdateFehler(f"Paket {paket} ist beschädigt: {e}") from e
        datei.unlink()
    return neu_ordner


def gesperrte_dateien(ordner, plan):
    """Vorabprüfung: rel. Pfade der betroffenen Dateien, die sich jetzt nicht wegschieben lassen (jede wird probehalber
    umbenannt und gleich zurück; dabei wird nichts ausgetauscht)."""
    ordner = Path(ordner)
    out = []
    for rel in list(plan["neu"]) + list(plan["weg"]):
        ziel = ordner / rel
        if not ziel.is_file():
            continue
        probe = ziel.with_name(ziel.name + ".probe")
        try:
            _ersetzen(ziel, probe)
        except OSError:
            out.append(rel)
            continue
        _zurueck(probe, ziel)
    return out


def _zurueck(von, nach, sekunden=None, schlafen=time.sleep):
    """Umbenennen, bei einer kurzen Sperre (Virenscanner prüft die Datei gerade) einige Sekunden wiederholen."""
    ende = time.monotonic() + (KURZ_WARTEN_S if sekunden is None else sekunden)
    while True:
        try:
            return _ersetzen(von, nach)
        except OSError as e:
            if not ist_sperre(e) or time.monotonic() >= ende:
                raise
            schlafen(0.25)


def eigene_griffe_freigeben(ordner=None, dateien=()):
    """Dateien freigeben, die das laufende Programm selbst offen hält. importlib.metadata merkt sich jeden Eintrag von
    sys.path als offene ZIP-Datei; seit PostgreSQL Pflicht ist (0.9.407) fragt psycopg beim Laden seine Version so ab,
    und _internal/base_library.zip blieb bis zum Programmende offen (Windows: „von einem anderen Prozess benutzt“,
    Update-Test 19.11.2026). invalidate_caches leert diesen Zwischenspeicher, die Datei wird geschlossen.
    Mit ordner und dateien (rel. Pfade, die das Update austauscht) zusätzlich jede noch offene ZIP-Datei und jede
    offene Datei dieses Prozesses auf genau diese Pfade schließen, egal wer sie noch hält (Update 0.9.439 am
    21.11.2026: base_library.zip blieb trotzdem „geöffnet in Rohrlaser Angebotskalkulation“). Das Programm ist zu
    diesem Zeitpunkt schon beendet; neu gelesen wird danach nur über frisch geöffnete Dateien."""
    import gc
    import importlib
    import io
    import zipfile
    importlib.invalidate_caches()
    gc.collect()
    if ordner is None or not dateien:
        return 0
    ziele = {_norm(Path(ordner) / rel) for rel in dateien}
    zu = 0
    for o in gc.get_objects():
        try:
            if isinstance(o, zipfile.ZipFile):
                name, offen = o.filename, o.fp is not None
            elif isinstance(o, io.IOBase):
                name, offen = getattr(o, "name", None), not o.closed
            else:
                continue
            if offen and isinstance(name, (str, os.PathLike)) and _norm(name) in ziele:
                o.close()
                zu += 1
        except (OSError, ValueError, TypeError, AttributeError):    # Versuch; sonst meldet die Prüfung die Datei
            continue
    if zu:
        gc.collect()
    return zu


def warten_bis_frei(ordner, plan, sekunden=None, melden=None, schlafen=time.sleep, uhr=time.monotonic):
    """Bis zu sekunden warten, bis keine betroffene Datei mehr gesperrt ist. melden(gesperrt, rest_s) nach jeder
    Runde (Anzeige). Ergebnis: rel. Pfade, die dann noch gesperrt sind ([] = alles frei)."""
    ende = uhr() + (SPERR_WARTEN_S if sekunden is None else sekunden)
    eigene_griffe_freigeben(ordner, list(plan["neu"]) + list(plan["weg"]))
    while True:
        gesperrt = gesperrte_dateien(ordner, plan)
        rest = ende - uhr()
        if not gesperrt or rest <= 0:
            return gesperrt
        if melden:
            melden(gesperrt, rest)
        schlafen(1)


def einspielen(ordner, online, plan, neu_ordner):
    """Alte Dateien nach _update/alt verschieben, neue an ihren Platz, zuletzt die Dateiliste.
    Bei einem Fehler alles zurück und UpdateFehler bzw. DateiGesperrt (der Programmordner ist dann wie vorher, der
    Download in _update/neu bleibt für einen neuen Versuch)."""
    ordner = Path(ordner)
    eigene_griffe_freigeben(ordner, list(plan["neu"]) + list(plan["weg"]))
    alt = ordner / ARBEITSORDNER / f"alt-{datetime.datetime.now():%Y%m%d-%H%M%S-%f}"
    getan = []          # [Ziel, gesicherte alte Datei oder None, neue Datei angelegt]

    def wegschieben(ziel):
        if not ziel.exists():
            return None
        b = alt / ziel.relative_to(ordner)
        b.parent.mkdir(parents=True, exist_ok=True)
        _zurueck(ziel, b)           # klappt auch bei laufender .exe und geladenen DLLs
        return b

    journal = ordner / ARBEITSORDNER / JOURNAL
    _journal_schreiben(journal, dict(alt=alt.name, neu=list(plan["neu"]), weg=list(plan["weg"]),
                                     vorher={rel: (ordner / rel).exists() for rel in plan["neu"]},
                                     liste_vorher={n: (ordner / n).is_file() for n in (DATEILISTE, SIGNATUR)}))
    liste_vorher = {n: (ordner / n).is_file() for n in (DATEILISTE, SIGNATUR)}
    try:
        for rel in plan["neu"]:
            ziel = ordner / rel
            getan.append([ziel, wegschieben(ziel), True])
            ziel.parent.mkdir(parents=True, exist_ok=True)
            _kopieren_fest(neu_ordner / online["dateien"][rel]["sha256"], ziel)
        for rel in plan["weg"]:
            ziel = ordner / rel
            getan.append([ziel, wegschieben(ziel), False])
        for name in (DATEILISTE, SIGNATUR):      # vorige Dateiliste für „Vorige Version wiederherstellen“
            if (ordner / name).is_file():
                alt.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ordner / name, alt / name)
        tmp = ordner / (DATEILISTE + ".neu")
        roh = getattr(online, "roh", None)
        with open(tmp, "wb") as f:
            f.write(roh if roh else json.dumps(online, indent=1, ensure_ascii=False).encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, ordner / DATEILISTE)
        _signatur_ablegen(ordner, getattr(online, "signatur", None) if roh else None)
    except BaseException as e:      # jeder Abbruch (auch Strg+C, Speicher, Programmfehler) stellt zurück (SYS-018)
        fehler = []
        for ziel, b, angelegt in reversed(getan):
            try:
                if angelegt and ziel.exists():
                    ziel.unlink()
                if b is not None:
                    _zurueck(b, ziel)
            except OSError as e2:
                fehler.append(f"{ziel}: {e2}")
        fehler += _liste_zurueck(ordner, alt, liste_vorher)     # Dateiliste + Signatur passend zu den alten Dateien
        if not fehler:
            journal.unlink(missing_ok=True)     # vollständig zurückgestellt; sonst versucht es der nächste Start
        if not isinstance(e, OSError):
            if fehler:
                raise UpdateFehler(f"Update abgebrochen ({type(e).__name__}: {e}). Nicht zurückgestellt (aus {alt} "
                                   "von Hand zurückkopieren):\n" + "\n".join(fehler)) from e
            raise
        datei = getattr(e, "filename", "") or ""
        text = f"Die Datei {datei} lässt sich nicht austauschen: {e}"
        if fehler:
            text += "\n\nNicht zurückgestellt (aus " + str(alt) + " von Hand zurückkopieren):\n" + "\n".join(fehler)
            raise UpdateFehler(text) from e
        if ist_sperre(e) and datei:
            try:
                rel = Path(datei).resolve().relative_to(ordner.resolve()).as_posix()
            except ValueError:
                rel = Path(datei).name
            raise DateiGesperrt([rel]) from e
        raise UpdateFehler(text) from e
    journal.unlink(missing_ok=True)             # Dateiliste steht: Austausch abgeschlossen
    shutil.rmtree(neu_ordner, ignore_errors=True)
    return alt


def _kopieren_fest(quelle, ziel):
    """Datei kopieren und auf den Datenträger schreiben lassen (fsync), bevor das Journal gelöscht wird: ein
    Stromausfall kurz nach dem Update hinterlässt so keine halben Programmdateien ohne Rückweg (Systemaudit SYS-018)."""
    shutil.copyfile(quelle, ziel)
    with open(ziel, "rb+") as f:
        os.fsync(f.fileno())


def _liste_zurueck(ordner, alt, vorher):
    """Beim Zurückstellen eines Austauschs: Dateiliste und Signatur wieder in den Stand vor dem Update (Codex-Befund
    #806: sonst alte Programmdateien mit neuer Dateiliste und alter Signatur, die Echtheitsprüfung schlägt an). Liegt
    eine Sicherung in alt, kommt sie zurück; gab es die Datei vorher nicht, wird die neue gelöscht; sonst ist die
    vorhandene noch die alte. Ergebnis: Fehlerliste."""
    fehler = []
    for name in (DATEILISTE, SIGNATUR):
        ziel, b = Path(ordner) / name, Path(alt) / name
        try:
            if b.is_file():
                tmp = ziel.with_name(name + ".zurueck")
                shutil.copyfile(b, tmp)
                os.replace(tmp, ziel)
            elif not vorher.get(name, True) and ziel.is_file():
                ziel.unlink()
        except OSError as e:
            fehler.append(f"{name}: {e}")
    return fehler


def _journal_schreiben(pfad, daten):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(pfad.name + ".neu")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, pfad)


def nach_absturz(ordner):
    """Beim Start vor allem anderen: Steht noch ein Journal in _update, wurde ein Austausch unterbrochen (Absturz,
    Stromausfall, Programm beendet). Dann jede schon verschobene alte Datei zurück an ihren Platz und neu angelegte
    Dateien weg, Dateiliste und Signatur wie vorher. Ergebnis: None (nichts zu tun) oder Liste der Fehler ([] = alles
    zurückgestellt). Bei Fehlern bleibt das Journal für den nächsten Start stehen."""
    ordner = Path(ordner)
    journal = ordner / ARBEITSORDNER / JOURNAL
    if not journal.is_file():
        return None
    try:
        j = json.loads(journal.read_text(encoding="utf-8"))
        alt = ordner / ARBEITSORDNER / Path(str(j["alt"])).name
        neu, weg, vorher = list(j["neu"]), list(j["weg"]), dict(j.get("vorher") or {})
    except (OSError, ValueError, KeyError, TypeError):
        journal.unlink(missing_ok=True)
        return ["Journal unlesbar"]
    fehler = []
    for rel in neu + weg:
        if not sicherer_pfad(rel):
            continue
        ziel, b = ordner / rel, alt / rel
        try:
            if b.is_file():
                _zurueck(b, ziel)                       # alte Datei zurück (ersetzt die neue)
            elif rel in neu and not vorher.get(rel, True) and ziel.is_file():
                ziel.unlink()                           # vorher gab es sie nicht: neue Datei wieder weg
        except OSError as e:
            fehler.append(f"{rel}: {e}")
    fehler += _liste_zurueck(ordner, alt, dict(j.get("liste_vorher") or {}))
    if not fehler:
        journal.unlink(missing_ok=True)
    return fehler


def verwerfen(ordner, download_behalten=False):
    """Nach Abbruch oder Fehler: Download und Zwischenstand löschen (alte Dateien unter _update/alt-* bleiben).
    download_behalten: Geladenes bleibt für den nächsten Versuch (laden() prüft es und setzt fort)."""
    for name in () if download_behalten else ("neu", "pakete"):
        shutil.rmtree(Path(ordner) / ARBEITSORDNER / name, ignore_errors=True)


def zurueckstellen(ordner, plan, neu_ordner, online, dateien):
    """Gesperrte Anleitungen aus dem Plan nehmen und ihre neue Fassung nach _update/nachholen legen (nachholen()
    tauscht sie beim nächsten Start). Ergebnis: Plan ohne diese Dateien."""
    ordner = Path(ordner)
    for rel in dateien:
        if rel in plan["neu"]:
            ziel = ordner / ARBEITSORDNER / NACHHOLEN / rel
            ziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(neu_ordner) / online["dateien"][rel]["sha256"], ziel)
    return dict(plan, neu=[r for r in plan["neu"] if r not in dateien],
                weg=[r for r in plan["weg"] if r not in dateien])


def nachholen(ordner):
    """Beim Start: zurückgestellte Anleitungen an ihren Platz. Ergebnis: rel. Pfade, die noch gesperrt sind (bleiben
    für den nächsten Start liegen)."""
    ordner = Path(ordner)
    quelle = ordner / ARBEITSORDNER / NACHHOLEN
    offen = []
    for datei in sorted(p for p in quelle.rglob("*") if p.is_file()) if quelle.is_dir() else []:
        rel = datei.relative_to(quelle).as_posix()
        if not sicherer_pfad(rel):
            datei.unlink(missing_ok=True)
            continue
        try:
            _ersetzen(datei, ordner / rel)
        except OSError:
            offen.append(rel)
    return offen


def aufraeumen(ordner):
    """Beim Start: Reste eines Updates löschen (alte Dateien sind jetzt frei); die Dateien des letzten Austauschs
    bleiben als vorige Version in _vorige (vorige_merken). Fehler stören nicht. Noch nicht
    nachgeholte Anleitungen (_update/nachholen) bleiben; steht noch ein Journal (nach_absturz() konnte nicht alles
    zurückstellen), bleibt alles liegen."""
    arbeit = Path(ordner) / ARBEITSORDNER
    if (arbeit / JOURNAL).is_file():
        return
    if (arbeit / NACHHOLEN).is_dir() and any(p.is_file() for p in (arbeit / NACHHOLEN).rglob("*")):
        vorige_merken(ordner)
        for p in arbeit.iterdir() if arbeit.is_dir() else []:
            if p.name != NACHHOLEN:
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)
    else:
        vorige_merken(ordner)
        shutil.rmtree(arbeit, ignore_errors=True)
    (Path(ordner) / (DATEILISTE + ".neu")).unlink(missing_ok=True)


def _signatur_ablegen(ordner, signatur):
    """Update.json.sig im Programmordner zur eben geschriebenen Update.json: die Signatur oder – ohne – keine (eine
    alte passt nicht mehr). Fehler hier brechen das Update nicht ab, die Prüfung beim Start fällt dann auf die
    unsignierte Liste zurück."""
    try:
        if signatur:
            (Path(ordner) / SIGNATUR).write_bytes(bytes(signatur))
        else:
            (Path(ordner) / SIGNATUR).unlink(missing_ok=True)
    except OSError:
        _log.warning("Update.json.sig im Programmordner nicht geschrieben", exc_info=True)


def neuere_liste(quelle, online):
    """Fehlt beim Laden ein Paket, hat meist ein neuerer Build die Dateiliste ersetzt und die alten Pakete gelöscht,
    nachdem das Programm die Liste geholt hatte. Dann die aktuelle Liste holen: Ergebnis die neue Dateiliste, wenn
    sie einen anderen Stand hat, sonst None (der Fehler ist dann ein anderer)."""
    try:
        frisch = online_liste(quelle)
    except UpdateFehler:
        return None
    return frisch if frisch.get("stand") != online.get("stand") else None


def aktualisieren(ordner, quelle, alle=False, fortschritt=None, online=None):
    """Prüfen, laden, einspielen in einem Zug (ohne Rückfragen). Ergebnis: (Dateiliste, Plan) bzw. Plan None,
    wenn nichts zu tun ist. Ist die Dateiliste inzwischen überholt (Paket fehlt), einmal mit der neuen."""
    online = online or online_liste(quelle)
    lokal = lokale_liste(ordner)
    for versuch in range(2):
        plan = planen(ordner, online, lokal, alle=alle)
        if not plan["neu"] and not plan["weg"]:
            return online, None
        try:
            neu_ordner = laden(ordner, quelle, online, plan, fortschritt)
            break
        except UpdateFehler:
            verwerfen(ordner)
            frisch = neuere_liste(quelle, online) if versuch == 0 else None
            if frisch is None:
                raise
            online = frisch
    einspielen(ordner, online, plan, neu_ordner)
    return online, plan


# ------------------------------------------------------------------ Vorige Version (Wiederherstellungspunkt, 19.11.2026)
def vorige_merken(ordner):
    """Beim Aufräumen nach einem Update: die alten Dateien des letzten Austauschs (_update/alt-*, mit der vorigen
    Dateiliste) nach _vorige verschieben statt sie zu löschen. So lässt sich die vorige Version ohne Internet
    wiederherstellen (vorige_version, zurueck_vorbereiten). Es bleibt immer nur ein Stand. Fehler stören nicht."""
    ordner = Path(ordner)
    arbeit = ordner / ARBEITSORDNER
    alte = sorted((p for p in arbeit.glob("alt-*") if (p / DATEILISTE).is_file()), key=lambda p: p.name)
    if not alte:
        return None
    ziel = ordner / VORIGE
    try:
        if ziel.exists():
            shutil.rmtree(ziel)
        os.replace(alte[-1], ziel)
        return ziel
    except OSError:
        _log.warning("Vorige Version nicht gemerkt", exc_info=True)
        return None


def vorige_version(ordner):
    """Dateiliste der gemerkten vorigen Version (dict mit roh/signatur) oder None."""
    ordner = Path(ordner)
    try:
        roh = (ordner / VORIGE / DATEILISTE).read_bytes()
        liste = Dateiliste(json.loads(roh))
        liste_pruefen(dict(liste, adresse=""), VORIGE)     # geladen wird nichts: Adresse egal
    except (OSError, ValueError, TypeError, UpdateFehler):
        return None
    liste.roh = roh
    sig = ordner / VORIGE / SIGNATUR
    liste.signatur = sig.read_bytes() if sig.is_file() else None
    return liste


def zurueck_vorbereiten(ordner):
    """Vorige Version wiederherstellen, Teil 1 (im laufenden Programm): prüfen, ob jede Datei der vorigen Version
    vorhanden ist (im Programmordner unverändert oder in _vorige mit passender Prüfsumme), und sie nach _update/neu
    legen. Ergebnis: dict(online, plan, neu_ordner) wie beim Update – eingespielt wird nach dem Beenden mit
    einspielen() (dieselbe Logik inklusive Zurückstellen bei einem Fehler). Fehlt etwas: UpdateFehler."""
    ordner = Path(ordner)
    alte = vorige_version(ordner)
    if alte is None:
        raise UpdateFehler("Es ist keine vorige Version gespeichert (erst nach einem Update vorhanden).")
    plan = planen(ordner, alte, lokale_liste(ordner))
    neu_ordner = ordner / ARBEITSORDNER / "neu"
    neu_ordner.mkdir(parents=True, exist_ok=True)
    for rel in plan["neu"]:
        d = alte["dateien"][rel]
        quelle = ordner / VORIGE / rel
        if not _vorhanden(quelle, d["sha256"]):
            shutil.rmtree(neu_ordner, ignore_errors=True)
            raise UpdateFehler(f"Die vorige Version ist nicht vollständig ({rel} fehlt). Bitte stattdessen das "
                               "Update-Paket der gewünschten Version einspielen.")
        shutil.copyfile(quelle, neu_ordner / d["sha256"])
    return dict(online=alte, plan=plan, neu_ordner=neu_ordner)


def schema_pruefen(online, schema_jetzt):
    """Verträglichkeit mit der Datenbank: Kennt die neue Version eine ältere Datenbank-Schemaversion als die hier
    benutzte, würde sie die Daten nicht öffnen (Rückschritt). Ergebnis: Fehlertext oder None. Ohne Angabe in der
    Dateiliste (ältere Builds) None."""
    neu = online.get("schema")
    if not isinstance(neu, int) or not isinstance(schema_jetzt, int) or neu >= schema_jetzt:
        return None
    return (f"Die Version {stand_text(online)} kennt nur das Datenbank-Schema {neu}, die Daten hier haben schon "
            f"{schema_jetzt}. Sie würde die Daten nicht öffnen; das Update wird deshalb nicht eingespielt.")
