"""Vorschaunetz der sofortigen 3D-Vorschau (Entwicklungsauftrag Patrick 01.12.2026): Dateiformat und Prüfung, gemeinsam
für den Vorschau-Prozess (step_messung/step_vorschau3d.py) und das Programm (sofort3d.py). Ohne Qt und OpenCascade.

Datei = zlib-komprimiertes JSON {kopf: {verfahren, schluessel, stufe, abweichung_mm, dreiecke, koerper, …},
netz: {p, t, l, vorschau, global}}. Geschrieben wird erst unter <Name>.neu und dann umbenannt, damit nie eine halbe
Datei gelesen wird. Gelesen wird nur, was vollständig und gültig ist (Abschnitt 4.3: keine beschädigten Netze zeigen).
Das Netz ist reine Darstellung: der Schlüssel "vorschau" im Netz schaltet in der 3D-Ansicht die Messwerkzeuge ab.
"""
import json
import math
import os
import zlib
from pathlib import Path

VERFAHREN = 1       # bei jeder Änderung an Lesen/Netz der Vorschau hochzählen: alte Einträge im Speicher gelten nicht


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


