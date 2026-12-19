"""Messreihe „Klick bis STEP-Bild“ (Plan „STEP sofort beim Klick anzeigen“, Patrick 17.12.2026, V0/V7).

Misst je Datei die Zeit vom Klick bis zum ersten gezeichneten Bild an den Klickstellen, so wie das Programm sie in
tempo.log schreibt („Messung STEP-Bild N s | Stelle, Weg, Teilzeiten, Datei“):

1. Anhang-Vorschau kalt (leerer Vorschau-Speicher)
2. Anhang-Vorschau mit Speicher (zweiter Klick auf dieselbe Datei: Weg „Speicher“ ohne Prozess, V3)
3. STEP-Viewer kalt (eigener leerer Speicher; die Messung läuft daneben wie im Programm)

Ohne Datenbank: Speicher-Ordner ist ein frischer Temp-Ordner. Ausgabe je Zeile die Messzeile, am Ende optional JSON.

Vergleich vorher/nachher auf zwei Arbeitsbäumen (ohne die Messzeile, geht auch auf älteren Ständen):
werkzeuge/step_klick_vergleich.py.

Aufruf (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen; OpenGL nur mit Bildschirm bzw. xvfb-run):
    python werkzeuge/step_klick_messen.py DATEI … [--json ERGEBNIS.json]
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

BAUM = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BAUM / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import anhang_vorschau, sofort3d, step, step_viewer_fenster  # noqa: E402

ZEILEN = []
_melden_alt = sofort3d.SofortBild._melden


def _melden(self, stufe, bis_netz):
    _melden_alt(self, stufe, bis_netz)
    ZEILEN.append(dict(stelle=self.stelle, weg=self.weg, stufe=stufe, teile=dict(self.teile), zeile=self.zeile))


sofort3d.SofortBild._melden = _melden


def warten_auf(anzahl, s=120.0):
    app = QApplication.instance()
    ende = time.monotonic() + s
    while len(ZEILEN) < anzahl and time.monotonic() < ende:
        app.processEvents()
        time.sleep(0.005)
    return len(ZEILEN) >= anzahl


def main():
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("dateien", nargs="+")
    a.add_argument("--json")
    a = a.parse_args()
    app = QApplication.instance() or QApplication([])
    befehl = step.messprogramm(BAUM / "programm")
    if not befehl:
        sys.exit("STEP-Messung fehlt")
    erg = {}
    for d in map(Path, a.dateien):
        cache = Path(tempfile.mkdtemp(prefix="klick_cache_"))
        args = ["--cache", str(cache)]
        r = erg[d.name] = {}
        try:
            for art in ("Anhang-Vorschau kalt", "Anhang-Vorschau Speicher"):
                n = len(ZEILEN)
                v = anhang_vorschau.fenster(None, [dict(name=d.name, pfad=d)], 0, None, befehl, args,
                                            viewer=lambda p: None, stelle=art)
                v.resize(1200, 800)
                v.show()                        # sonst zählt „Zeichnen“ nicht mit
                ok = warten_auf(n + 1)
                ende = time.monotonic() + 120   # feines Netz abwarten, damit der Speicher voll ist
                while v._sofort is not None and not v._sofort.fertig_oder_fehler() and time.monotonic() < ende:
                    app.processEvents()
                    time.sleep(0.05)
                v.close()
                r[art] = ZEILEN[-1] if ok else None
                print(ZEILEN[-1]["zeile"] if ok else f"{art}: kein Bild", flush=True)
            cache2 = Path(tempfile.mkdtemp(prefix="klick_cache_"))
            n = len(ZEILEN)
            sv = step_viewer_fenster.StepViewer(None, None, programmordner=BAUM / "programm", stelle="STEP-Viewer kalt",
                                                start=time.perf_counter())
            sv._mess_args = lambda: ["--cache", str(cache2)]
            sv.show()
            sv.oeffnen(d)
            ok = warten_auf(n + 1)
            r["STEP-Viewer kalt"] = ZEILEN[-1] if ok else None
            print(ZEILEN[-1]["zeile"] if ok else "STEP-Viewer: kein Bild", flush=True)
            sv.warten()
            sv.close()
            shutil.rmtree(cache2, ignore_errors=True)
        finally:
            shutil.rmtree(cache, ignore_errors=True)
    if a.json:
        Path(a.json).write_text(json.dumps(erg, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
