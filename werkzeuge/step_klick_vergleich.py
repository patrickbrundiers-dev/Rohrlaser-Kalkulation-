"""Vergleich „Klick bis gezeichnetes 3D-Bild“ zwischen zwei Programmständen (Plan „STEP sofort beim Klick anzeigen“,
Patrick 17.12.2026, V7). Läuft auch auf Ständen ohne Sofort-Bild (misst nur von außen: Zeit bis die 3D-Ansicht ein Netz
hat und gezeichnet ist).

Je Datei: Anhang-Vorschau 1. und 2. Klick (gemeinsamer frischer Zwischenspeicher), danach STEP-Viewer je Datei und in
umgekehrter Reihenfolge noch einmal (dieselbe Datei im offenen Viewer = 0 s). OpenGL: mit xvfb-run starten.

Aufruf:
    xvfb-run -a python werkzeuge/step_klick_vergleich.py BAUM ERGEBNIS.json DATEI …
    (BAUM = Wurzel eines Arbeitsbaums, z. B. git worktree add /tmp/vorher origin/main)
"""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

BAUM, AUS, DATEIEN = sys.argv[1], sys.argv[2], sys.argv[3:]
sys.path.insert(0, BAUM + "/programm")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import ansicht3d, step  # noqa: E402
from rohrlaser import anhang_vorschau as av  # noqa: E402
from rohrlaser import step_viewer_fenster as svf  # noqa: E402

ansicht3d._renderer = "OpenGL"
BEFEHL = step.messprogramm(Path(BAUM) / "programm")
CACHE = Path(tempfile.mkdtemp(prefix="vergleich_cache_"))
ARGS = ["--cache", str(CACHE)]
VIEWER = {}
F = type("F", (), dict(stumm=True, db=None, programmordner=Path(BAUM) / "programm"))()


def schleife(bedingung, s=180.0, takt=0.003):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        app.processEvents()
        time.sleep(takt)


def anhang_bild(v):
    w = v.flaeche.currentWidget()
    return w if type(w).__name__ == "Ansicht3D" and getattr(w, "netz", None) else None


def klick_anhang(d):
    t0 = time.perf_counter()
    kw = dict(viewer=lambda p: None) if "viewer" in av.fenster.__code__.co_varnames else {}
    v = av.fenster(None, [dict(name=Path(d).name, pfad=Path(d))], 0, None, BEFEHL, ARGS, **kw)
    v.resize(1200, 800)
    v.show()
    schleife(lambda: anhang_bild(v) is not None)
    w = anhang_bild(v)
    if w is not None:
        w.repaint()
        app.processEvents()
    t = time.perf_counter() - t0
    # Hintergrund zu Ende rechnen lassen (Speicher voll), dann schließen
    schleife(lambda: getattr(v, "_lauf", None) is None and (getattr(v, "_sofort", None) is None
                                                           or v._sofort.fertig_oder_fehler()), takt=0.02)
    v.close()
    app.processEvents()
    return round(t, 2) if w is not None else None


def klick_viewer(d):
    offen = [x for x in (getattr(F, "_step_viewer", None) or []) if not getattr(x, "geschlossen", True)]
    if offen and offen[-1].pfad == Path(d) and offen[-1].mes is not None:
        svf.oeffnen(F, d)
        return 0.0      # dieselbe Datei im offenen Viewer: das Bild ist schon da
    t0 = time.perf_counter()
    kw = dict(stelle="Vergleich") if "stelle" in svf.oeffnen.__code__.co_varnames else {}
    v = svf.oeffnen(F, d, **kw)
    if not v.isVisible():
        v.resize(1500, 900)
        v.show()
    a = v.ansicht.ansicht
    alt = VIEWER.get("netz_id")
    schleife(lambda: getattr(a, "netz", None) and id(a.netz) != alt)
    a.repaint()
    app.processEvents()
    t = time.perf_counter() - t0
    v.warten()
    app.processEvents()
    VIEWER["netz_id"] = id(getattr(a, "netz", None))
    return round(t, 2)


def main():
    erg = {}
    for d in DATEIEN:
        erg[Path(d).name] = dict(anhang_1=klick_anhang(d), anhang_2=klick_anhang(d))
    for d in DATEIEN:
        erg[Path(d).name]["viewer"] = klick_viewer(d)
    for d in reversed(DATEIEN):
        erg[Path(d).name]["viewer_2"] = klick_viewer(d)
    print(json.dumps(erg, indent=1))
    Path(AUS).write_text(json.dumps(erg, indent=1), encoding="utf-8")
    shutil.rmtree(CACHE, ignore_errors=True)


if __name__ == "__main__":
    main()
