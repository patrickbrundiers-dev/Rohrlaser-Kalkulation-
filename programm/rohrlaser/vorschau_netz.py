"""Vorschaunetz der sofortigen 3D-Vorschau (Entwicklungsauftrag Patrick 01.12.2026): Dateiformat und Prüfung, gemeinsam
für den Vorschau-Prozess (step_messung/step_vorschau3d.py) und das Programm (sofort3d.py). Ohne Qt und OpenCascade.

Datei = zlib-komprimiertes JSON {kopf: {verfahren, schluessel, stufe, abweichung_mm, dreiecke, koerper, …},
netz: {p, t, l, vorschau, global}}. Geschrieben wird erst unter <Name>.neu und dann umbenannt, damit nie eine halbe
Datei gelesen wird. Gelesen wird nur, was vollständig und gültig ist (Abschnitt 4.3: keine beschädigten Netze zeigen).
Das Netz ist reine Darstellung: der Schlüssel "vorschau" im Netz schaltet in der 3D-Ansicht die Messwerkzeuge ab.
"""
import hashlib
import json
import math
import os
import zlib
from pathlib import Path

VERFAHREN = 3       # bei jeder Änderung an Lesen/Netz der Vorschau hochzählen (3: Gewindestangen als Zylinder wie die Messung; 2: Flächenkatalog fk/tf, V5)
VORSILBE = "vorschau_"              # Einträge im Zwischenspeicher-Ordner der Messung
STAND_DATEI = "vorschau_stand.json"  # Stand des Vorschau-Prozesses (V3): Schlüssel ohne Prozess berechenbar


def netz_gueltig(netz):
    """Netz vollständig und darstellbar: Punkte als Zahlen (Vielfaches von 3), Dreiecke mit gültigen Nummern.
    Ein unvollständiges Netz wird nie gezeigt (Abschnitt 4.3)."""
    if not isinstance(netz, dict):
        return False
    p, t = netz.get("p"), netz.get("t")
    if not isinstance(p, list) or not p or len(p) % 3 or not isinstance(t, dict) or not t:
        return False
    if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in p):
        return False
    n = len(p) // 3
    for idx in t.values():
        if not isinstance(idx, list) or len(idx) % 3:
            return False
        if idx and (min(idx) < 0 or max(idx) >= n):
            return False
    return True


def netz_schreiben(pfad, netz, kopf):
    """Netz mit Kopf als zlib-komprimiertes JSON schreiben, erst unter .neu, dann umbenennen (nie halb da)."""
    pfad = Path(pfad)
    daten = zlib.compress(json.dumps(dict(kopf=kopf, netz=netz), separators=(",", ":")).encode("utf-8"), 1)
    neu = pfad.with_name(pfad.name + ".neu")
    neu.write_bytes(daten)
    os.replace(neu, pfad)


def netz_lesen(pfad, kopf_soll=None):
    """(Kopf, Netz) aus einer Datei von netz_schreiben oder None, wenn sie fehlt, beschädigt ist, der Kopf nicht
    passt (kopf_soll: diese Schlüssel müssen gleich sein) oder das Netz nicht gültig ist."""
    try:
        d = json.loads(zlib.decompress(Path(pfad).read_bytes()).decode("utf-8"))
    except (OSError, ValueError, zlib.error):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("kopf"), dict):
        return None
    kopf, netz = d["kopf"], d.get("netz")
    if kopf.get("verfahren") != VERFAHREN:
        return None
    if kopf_soll and any(kopf.get(k) != v for k, v in kopf_soll.items()):
        return None
    if not netz_gueltig(netz) or kopf.get("dreiecke") != sum(len(v) for v in netz["t"].values()) // 3:
        return None
    return kopf, netz




# ------------------------------------------------------------------ Schlüssel und Speicher ohne Prozess (V3)
# Plan „STEP sofort beim Klick anzeigen“ (Patrick 17.12.2026), Paket V3: Ein Treffer im Vorschau-Speicher kostete bisher
# einen Prozessstart (STEP-Import.exe lud dafür sogar OpenCascade, nur um dessen Version zu lesen). Der Vorschau-Prozess
# schreibt deshalb seinen Stand (Verfahren, Stufen, OpenCascade-Version, Leser-Einstellung, Kennung der .exe) in den
# Speicher-Ordner; das Programm berechnet damit denselben Schlüssel und liest das Netz direkt. Beide Seiten benutzen
# dieselbe Funktion schluessel(), damit die Schlüssel nie auseinanderlaufen.
def exe_kennung(exe):
    """Kennung des Programms, das die Vorschau rechnet (Pfad, Größe, Änderungszeit): ändert sich mit jedem Update."""
    try:
        st = Path(exe).stat()
        return [str(Path(exe).resolve()), st.st_size, int(st.st_mtime)]
    except OSError:
        return None


def schluessel(pfad, stufe, stand):
    """Schlüssel eines Vorschaunetzes: SHA-256 des Dateiinhalts (nie nur der Name) + Verfahren, Stufe mit Parametern,
    OpenCascade-Version und Leser-Einstellung für große Dateien (aus stand)."""
    h = hashlib.sha256()
    with open(pfad, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    gross = Path(pfad).stat().st_size >= stand["gross_ab_mb"] * 1e6
    h.update(json.dumps([stand["verfahren"], stufe, stand["stufen"][stufe], stand["ocp"],
                         [gross, stand["schnell_stand"]] if gross else gross, Path(pfad).suffix.lower()],
                        sort_keys=True).encode("utf-8"))
    return h.hexdigest()


def stand_lesen(ordner):
    """Stand des Vorschau-Prozesses aus dem Speicher-Ordner oder None."""
    try:
        d = json.loads((Path(ordner) / STAND_DATEI).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("stufen"), dict) or not isinstance(d.get("ocp"), str):
        return None
    return d


def stand_schreiben(ordner, stand):
    """Stand schreiben (nur wenn er sich geändert hat; erst .neu, dann umbenennen)."""
    if not ordner or stand_lesen(ordner) == stand:
        return
    try:
        ziel = Path(ordner) / STAND_DATEI
        neu = ziel.with_name(ziel.name + ".neu")
        neu.write_text(json.dumps(stand, sort_keys=True), encoding="utf-8")
        os.replace(neu, ziel)
    except OSError:
        pass            # Speicher ist nur Beschleunigung


def speicher_direkt(ordner, pfad, stufe, exe=None):
    """Vorschaunetz direkt aus dem Speicher (ohne Prozess): (Kopf, Netz) oder None. Gilt nur, wenn der Stand zum
    Verfahren dieses Programms und (exe gegeben) zur Kennung der rechnenden .exe passt; der Eintrag wird wie im
    Prozess vollständig geprüft. Beschädigte Einträge lässt das Programm liegen (der Prozess räumt sie weg)."""
    if not ordner:
        return None
    stand = stand_lesen(ordner)
    if stand is None or stand.get("verfahren") != VERFAHREN or stufe not in stand["stufen"]:
        return None
    if exe is not None and stand.get("exe") != exe_kennung(exe):
        return None
    try:
        schl = schluessel(pfad, stufe, stand)
    except (OSError, KeyError, TypeError):
        return None
    erg = netz_lesen(Path(ordner) / (VORSILBE + schl) / "netz.bin", dict(schluessel=schl))
    if erg is None:
        return None
    try:
        os.utime(Path(ordner) / (VORSILBE + schl))      # zuletzt benutzt: räumt die Größengrenze zuletzt weg
    except OSError:
        pass
    return erg
