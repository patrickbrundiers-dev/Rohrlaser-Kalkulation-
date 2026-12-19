"""Vorab-Netz: Vorschaunetze eingehender STEP-Dateien im Hintergrund rechnen (Plan „STEP sofort beim Klick
anzeigen“, Patrick 17.12.2026, Paket V4 / Entscheidung E2).

Ziel: der erste Klick auf eine neue STEP (Anfrage, Austauschordner, ERP-/Dokumentenablage, Angebotsablage) findet ihr
Vorschaunetz schon im Speicher (sofort3d.SofortBild liest es ohne Prozess, V3). Gerechnet wird mit demselben
Vorschau-Prozess (STEP-Import.exe --vorschau) in denselben Zwischenspeicher der Messung; Messwerte entstehen hier keine.

Regeln:
- ein einziger Hintergrund-Faden, je Durchgang ein Prozess mit höchstens STUECK Dateien, niedrige Priorität
- pause(): klickt jemand (Sofort-Bild, STEP-Viewer, Messung in der Anhang-Vorschau), startet für PAUSE_S Sekunden
  kein neuer Durchgang; ein laufender Durchgang darf zu Ende rechnen (höchstens ZEITLIMIT_S)
- nur STEP/IGES bis GROESSE_MB; Dateien mit Treffer im Speicher oder schon einmal gerechnet (Pfad, Größe, Zeit)
  werden übersprungen
- ohne Zwischenspeicher (Einstellung aus) gibt es nichts zu tun
Ohne Qt."""
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from pathlib import Path

from . import vorschau_netz

ENDUNGEN = (".step", ".stp", ".igs", ".iges")      # wie sofort3d.ENDUNGEN (Test prüft Gleichheit)
GROESSE_MB = 50         # größere Dateien erst beim Klick (Vorschau kann dort Minuten dauern)
STUECK = 8              # Dateien je Vorschau-Prozess (Prozessstart ~0,5 s je Durchgang)
PAUSE_S = 30            # nach einem Klick so lange keinen neuen Durchgang starten
ZEITLIMIT_S = 300       # ein Durchgang höchstens so lange
HOECHSTENS = 200        # Schlange höchstens so lang (ältere Wünsche fallen weg)

_sperre = threading.Lock()
_schlange = deque()     # (befehl, cache, pfad)
_bekannt = set()        # (Speicher, (Pfad, Größe, Zeit)) schon gerechnet bzw. im Speicher
_faden = None
_pause_bis = 0.0
stand = dict(durchgaenge=0, dateien=0, fehler=0, letzte_s=None)     # für Tests und Diagnose


def pause(s=PAUSE_S):
    """Ein Klick auf eine STEP: der Hintergrund startet für s Sekunden keinen neuen Durchgang."""
    global _pause_bis
    _pause_bis = max(_pause_bis, time.monotonic() + s)


def _kennung(p):
    try:
        st = Path(p).stat()
    except OSError:
        return None
    return (str(Path(p).resolve()), st.st_size, int(st.st_mtime))


def faellig(befehl, cache, dateien):
    """Dateien, für die es noch kein Vorschaunetz gibt (STEP/IGES bis GROESSE_MB, ohne Treffer im Speicher)."""
    out = []
    for d in dateien:
        p = Path(d)
        if p.suffix.lower() not in ENDUNGEN:
            continue
        k = _kennung(p)
        if k is None or k[1] > GROESSE_MB * 1e6 or (str(cache), k) in _bekannt:
            continue
        if vorschau_netz.speicher_direkt(cache, p, "grob", befehl[0]) is not None:
            _bekannt.add((str(cache), k))
            continue
        out.append(p)
    return out


def _prozess_optionen():
    if sys.platform == "win32":
        return dict(creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    return dict(preexec_fn=lambda: os.nice(10))


def rechnen(befehl, cache, dateien, zeitlimit=ZEITLIMIT_S):
    """Vorschaunetze für dateien sofort rechnen (im aufrufenden Faden; Anfrage-Vormessung, Hintergrund-Faden).
    Ergebnis: Zahl der übergebenen Dateien (0, wenn nichts zu tun war)."""
    if not befehl or not cache:
        return 0
    dateien = faellig(befehl, cache, dateien)
    if not dateien:
        return 0
    uhr = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="vorab_netz_") as tmp:
        liste = Path(tmp) / "liste.txt"
        liste.write_text("\n".join(map(str, dateien)), encoding="utf-8")
        aufruf = list(befehl) + ["--vorschau", str(Path(tmp) / "netze"), "--liste", str(liste), "--cache", str(cache)]
        try:
            Path(cache).mkdir(parents=True, exist_ok=True)
            subprocess.run(aufruf, capture_output=True, timeout=zeitlimit, **_prozess_optionen())
        except (OSError, subprocess.SubprocessError) as e:
            from . import protokoll
            protokoll.warnung(f"Vorab-Netz: Vorschau-Prozess fehlgeschlagen ({type(e).__name__})")
            stand["fehler"] += 1
    for d in dateien:
        k = _kennung(d)
        if k is not None:
            _bekannt.add((str(cache), k))
    stand["durchgaenge"] += 1
    stand["dateien"] += len(dateien)
    stand["letzte_s"] = time.perf_counter() - uhr
    return len(dateien)


def einreihen(befehl, cache, dateien):
    """Dateien zum Vorab-Netz einreihen (kehrt sofort zurück). Ergebnis: Zahl neu eingereihter Dateien."""
    global _faden
    if not befehl or not cache:
        return 0
    neu = 0
    with _sperre:
        drin = {str(p) for _, _, p in _schlange}
        for d in dateien:
            if Path(d).suffix.lower() in ENDUNGEN and str(d) not in drin and (str(cache), _kennung(d)) not in _bekannt:
                _schlange.append((list(befehl), str(cache), str(d)))
                drin.add(str(d))
                neu += 1
        while len(_schlange) > HOECHSTENS:
            _schlange.popleft()
        if neu and (_faden is None or not _faden.is_alive()):
            _faden = threading.Thread(target=_arbeit, name="Vorab-Netz", daemon=True)
            _faden.start()
            from . import hintergrund
            hintergrund.melden(_faden)
    return neu


def laeuft():
    """Tests: arbeitet der Hintergrund noch (Schlange nicht leer oder Durchgang läuft)?"""
    return _faden is not None and _faden.is_alive()


def _arbeit():
    while True:
        warten = _pause_bis - time.monotonic()
        if warten > 0:
            time.sleep(min(warten, 1.0))
            continue
        with _sperre:
            if not _schlange:
                return
            befehl, cache = _schlange[0][0], _schlange[0][1]
            stueck = []
            while _schlange and len(stueck) < STUECK and _schlange[0][:2] == (befehl, cache):
                stueck.append(_schlange.popleft()[2])
        try:
            rechnen(befehl, cache, stueck)
        except Exception:       # noqa: BLE001 – Hintergrund darf das Programm nie stören
            from . import protokoll
            protokoll.warnung("Vorab-Netz: Durchgang abgebrochen")
            stand["fehler"] += 1
