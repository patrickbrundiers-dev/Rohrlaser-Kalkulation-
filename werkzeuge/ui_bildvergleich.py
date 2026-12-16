"""Bildvergleich Vorher/Nachher (UI 3.0, Paket U0 Messbasis, 16.12.2026). Nur Entwicklung, lokal, ohne Netz.

Vergleicht zwei Fotoordner von werkzeuge/ui_fotos.py bzw. dialog_direkt.py --fotos Bild für Bild (gleicher
Dateiname) und schreibt in den Zielordner:
  vergleich.html   Übersicht, sortiert nach Abweichung: Vorher | Nachher | Unterschied (geänderte Pixel rot)
  vergleich.json   je Bild: Anteil geänderter Pixel in %, Größe vorher/nachher, neu/entfallen
Ein Pixel gilt als geändert, wenn ein Farbkanal um mehr als SCHWELLE abweicht (Kantenglättung zählt nicht).

Aufruf:
  python werkzeuge/ui_bildvergleich.py VORHER NACHHER ZIEL [--schwelle 24]
"""
import argparse
import html
import json
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QGuiApplication, QImage  # noqa: E402

SCHWELLE = 24


def vergleichen(a, b, schwelle=SCHWELLE):
    """(Anteil geänderter Pixel in %, Unterschiedsbild) für zwei QImage; verschiedene Größen = 100 %."""
    if a.size() != b.size():
        return 100.0, None
    a = a.convertToFormat(QImage.Format_RGB32)
    b = b.convertToFormat(QImage.Format_RGB32)
    w, h = a.width(), a.height()
    if not w or not h:
        return 0.0, None
    pa, pb = bytes(a.constBits()), bytes(b.constBits())
    zeile = a.bytesPerLine()
    diff = b.copy()
    rot = QColor(220, 30, 30).rgb()
    geaendert = 0
    for y in range(h):
        o = y * zeile
        ra, rb = pa[o:o + 4 * w], pb[o:o + 4 * w]
        if ra == rb:
            continue
        for x in range(w):
            i = 4 * x
            if (abs(ra[i] - rb[i]) > schwelle or abs(ra[i + 1] - rb[i + 1]) > schwelle
                    or abs(ra[i + 2] - rb[i + 2]) > schwelle):
                geaendert += 1
                diff.setPixel(x, y, rot)
    return round(100.0 * geaendert / (w * h), 3), diff


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("vorher")
    ap.add_argument("nachher")
    ap.add_argument("ziel")
    ap.add_argument("--schwelle", type=int, default=SCHWELLE)
    arg = ap.parse_args(argv)
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # noqa: F841 – QImage braucht keine, setPixel schon
    v, n, z = Path(arg.vorher), Path(arg.nachher), Path(arg.ziel)
    (z / "bilder").mkdir(parents=True, exist_ok=True)
    namen = sorted({p.name for p in v.glob("*.png")} | {p.name for p in n.glob("*.png")})
    erg = {}
    for name in namen:
        pv, pn = v / name, n / name
        e = {}
        if not pv.exists():
            e["neu"] = True
        elif not pn.exists():
            e["entfallen"] = True
        else:
            a, b = QImage(str(pv)), QImage(str(pn))
            e["vorher"], e["nachher"] = [a.width(), a.height()], [b.width(), b.height()]
            e["prozent"], diff = vergleichen(a, b, arg.schwelle)
            if e["prozent"]:
                shutil.copy(pv, z / "bilder" / f"v_{name}")
                shutil.copy(pn, z / "bilder" / f"n_{name}")
                if diff is not None:
                    diff.save(str(z / "bilder" / f"d_{name}"))
        erg[name] = e
    (z / "vergleich.json").write_text(json.dumps(erg, ensure_ascii=False, indent=1), encoding="utf-8")
    geaendert = sorted((e.get("prozent", 0), k) for k, e in erg.items() if e.get("prozent"))
    zeilen = []
    for p, k in reversed(geaendert):
        d = f"<img src='bilder/d_{html.escape(k)}'>" if (z / "bilder" / f"d_{k}").exists() else "Größe geändert"
        zeilen.append(f"<h3>{html.escape(k)} – {p:.2f} % geändert</h3><div class=r><img src='bilder/v_{html.escape(k)}'>"
                      f"<img src='bilder/n_{html.escape(k)}'>{d}</div>")
    neu = [k for k, e in erg.items() if e.get("neu")]
    weg = [k for k, e in erg.items() if e.get("entfallen")]
    (z / "vergleich.html").write_text(
        "<!DOCTYPE html><meta charset=utf-8><title>Bildvergleich</title><style>body{font-family:sans-serif}"
        ".r{display:flex;gap:8px}.r img{width:32%;border:1px solid #ccc}</style>"
        f"<h1>Bildvergleich</h1><p>{len(namen)} Bilder, {len(geaendert)} geändert, {len(neu)} neu, {len(weg)} entfallen"
        f" (Schwelle {arg.schwelle})</p>"
        + (f"<p>Neu: {html.escape(', '.join(neu))}</p>" if neu else "")
        + (f"<p>Entfallen: {html.escape(', '.join(weg))}</p>" if weg else "")
        + "".join(zeilen), encoding="utf-8")
    print(f"{len(namen)} Bilder, {len(geaendert)} geändert, {len(neu)} neu, {len(weg)} entfallen -> {z}")
    return erg


if __name__ == "__main__":
    main()
