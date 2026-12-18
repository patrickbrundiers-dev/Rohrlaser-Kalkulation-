"""STEP sofort beim Klick anzeigen (Plan Patrick 17.12.2026, Pakete V0, V1, V3): sofort3d.bild_holen / SofortBild.

Geprüft:
- V3: der Schlüssel, den das Programm ohne Prozess berechnet, ist derselbe wie im Vorschau-Prozess; Stand-Datei im
  Speicher-Ordner; Treffer wird direkt gelesen (kein Prozess, Weg „Speicher“, Netz gleich dem des Prozesses);
  andere .exe-Kennung, anderes Verfahren oder fehlender Stand → kein Direkt-Treffer (Prozess rechnet)
- V1: ohne Speicher grob, dann fein über den Prozess; nur grob im Speicher → Prozess rechnet nur fein
- V0: Messzeile „Messung STEP-Bild“ im tempo.log mit Stelle, Weg und Datei; messzeile ohne Werte zeigt „–“
- fehler-Signal ohne Vorschau (falsches Format, Prozess ohne Ergebnis)
- FEIN_HOECHSTENS im Programm gleich dem im Vorschau-Prozess

Aufruf: python tests/test_step_bild_sofort.py   (QT_QPA_PLATFORM=offscreen)
"""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

import step_vorschau3d  # noqa: E402
from rohrlaser import sofort3d, step, vorschau_netz  # noqa: E402

app = QApplication.instance() or QApplication([])
BEFEHL = step.messprogramm(HIER.parent / "programm")
assert BEFEHL, "STEP-Messung fehlt"
K07 = HIER / "step_konturen" / "K07_U80x40x4_Lage.step"
TMP = Path(tempfile.mkdtemp(prefix="test_step_bild_"))
CACHE = TMP / "cache"


def holen(pfad, cache, befehl=BEFEHL, warten=120):
    """SofortBild laufen lassen bis fertig: (SofortBild, [(stufe, netz, kopf)], [fehler])."""
    bilder, fehler = [], []
    sb = sofort3d.bild_holen(befehl, pfad, cache, stelle="Test", start=time.perf_counter())
    sb.bild.connect(lambda st, n, k: bilder.append((st, n, k)))
    sb.fehler.connect(fehler.append)
    ende = time.monotonic() + warten
    while time.monotonic() < ende:
        app.processEvents()
        time.sleep(0.01)
        if fehler or (sb.fertig_oder_fehler() and (bilder or sb.lauf is None)):
            for _ in range(20):         # Nachzügler (singleShot) abholen
                app.processEvents()
            break
    return sb, bilder, fehler


try:
    assert sofort3d.FEIN_HOECHSTENS == step_vorschau3d.FEIN_HOECHSTENS
    assert vorschau_netz.VORSILBE == step_vorschau3d.VORSILBE

    # ------------------------------------------------ V1: leerer Speicher → Prozess grob, dann fein
    assert vorschau_netz.speicher_direkt(CACHE, K07, "grob", BEFEHL[0]) is None, "leerer Ordner"
    sb, bilder, fehler = holen(K07, CACHE)
    assert not fehler, fehler
    assert [b[0] for b in bilder] == ["grob", "fein"], [b[0] for b in bilder]
    assert sb.weg == "Vorschau-Dienst", sb.weg     # ohne Datenbank: Vorschau-Dienst an (V6)
    assert all("vorschau" in b[1] for b in bilder), "Netz ist nur Bild"
    sb.beenden()
    print("OK: V1 ohne Speicher grob + fein über den Prozess")

    # ------------------------------------------------ V3: Stand + gleicher Schlüssel
    stand = vorschau_netz.stand_lesen(CACHE)
    assert stand is not None and stand["verfahren"] == vorschau_netz.VERFAHREN, stand
    assert stand["exe"] == vorschau_netz.exe_kennung(BEFEHL[0]), (stand["exe"], BEFEHL[0])
    for stufe in ("grob", "fein"):
        prozess = step_vorschau3d.schluessel(K07, stufe, CACHE)
        programm = vorschau_netz.schluessel(K07, stufe, stand)
        assert prozess == programm, stufe
        assert (CACHE / (vorschau_netz.VORSILBE + programm) / "netz.bin").exists(), stufe
    print("OK: V3 Schlüssel im Programm = Schlüssel im Vorschau-Prozess, Stand-Datei geschrieben")

    # ------------------------------------------------ V3: Treffer direkt (ohne Prozess)
    fein_prozess = bilder[1][1]
    sb, bilder, fehler = holen(K07, CACHE)
    assert not fehler and sb.lauf is None, "kein Prozess bei feinem Treffer"
    assert sb.weg == "Speicher" and [b[0] for b in bilder] == ["fein"], (sb.weg, [b[0] for b in bilder])
    assert bilder[0][1] == fein_prozess, "gleiches Netz wie vom Prozess"
    assert bilder[0][2].get("speicher") is True
    assert sb.teile["speicher_s"] < 1.0, sb.teile
    # Messzeile (V0)
    sb.gezeigt("fein")
    for _ in range(5):
        app.processEvents()
    assert "Test, Weg Speicher, fein, Speicher " in sb.zeile and K07.name in sb.zeile, sb.zeile
    sb.beenden()
    print("OK: V3 Treffer ohne Prozess, Weg Speicher, Messzeile:", sb.zeile)

    # gleicher Inhalt unter anderem Namen = Treffer
    kopie = TMP / "anderer_name.step"
    shutil.copy(K07, kopie)
    assert vorschau_netz.speicher_direkt(CACHE, kopie, "fein", BEFEHL[0]) is not None

    # ------------------------------------------------ V3: nur grob im Speicher → Prozess rechnet nur fein
    schl_fein = vorschau_netz.schluessel(K07, "fein", stand)
    shutil.rmtree(CACHE / (vorschau_netz.VORSILBE + schl_fein))
    sb, bilder, fehler = holen(K07, CACHE)
    assert not fehler, fehler
    assert [b[0] for b in bilder] == ["grob", "fein"], [b[0] for b in bilder]
    assert sb.weg == "Speicher", sb.weg
    assert bilder[1][1] == fein_prozess
    sb.beenden()
    print("OK: V3 nur grob im Speicher → grob sofort, fein aus dem Prozess")

    # ------------------------------------------------ V3: Stand passt nicht → kein Direkt-Treffer
    fremd = TMP / "fremd.exe"
    fremd.write_bytes(b"x")
    assert vorschau_netz.speicher_direkt(CACHE, K07, "fein", fremd) is None, "andere .exe"
    assert vorschau_netz.speicher_direkt(CACHE, K07, "fein") is not None, "ohne exe-Prüfung"
    alt = dict(stand, verfahren=stand["verfahren"] - 1)
    (CACHE / vorschau_netz.STAND_DATEI).write_text(json.dumps(alt), encoding="utf-8")
    assert vorschau_netz.speicher_direkt(CACHE, K07, "fein", BEFEHL[0]) is None, "anderes Verfahren"
    (CACHE / vorschau_netz.STAND_DATEI).write_text("kaputt", encoding="utf-8")
    assert vorschau_netz.speicher_direkt(CACHE, K07, "fein", BEFEHL[0]) is None, "Stand unlesbar"
    (CACHE / vorschau_netz.STAND_DATEI).unlink()
    assert vorschau_netz.speicher_direkt(CACHE, K07, "fein", BEFEHL[0]) is None, "kein Stand"
    sb, bilder, fehler = holen(K07, CACHE)
    assert not fehler and sb.weg == "Speicher über Dienst", sb.weg
    assert vorschau_netz.stand_lesen(CACHE) == stand, "Prozess schreibt den Stand wieder"
    sb.beenden()
    print("OK: V3 falscher/fehlender Stand → Prozess (Treffer über Prozess), Stand neu geschrieben")

    # ------------------------------------------------ fehler-Signal
    txt = TMP / "text.txt"
    txt.write_text("kein STEP", encoding="utf-8")
    sb, bilder, fehler = holen(txt, CACHE)
    assert fehler and not bilder, (fehler, bilder)
    sb, bilder, fehler = holen(K07, None, befehl=[sys.executable, "-c", "pass"])
    assert fehler == ["Vorschau-Prozess ohne Ergebnis"] and not bilder, (fehler, bilder)
    print("OK: fehler-Signal (Format, Prozess ohne Ergebnis)")

    z = sofort3d.messzeile("Anfrage › Anhang", None, "", {}, K07)
    assert z.startswith("Anfrage › Anhang, Weg –, –, Speicher –") and "0 Dreiecke" in z, z
    print("OK: messzeile ohne Werte")
finally:
    sofort3d.dienst_stoppen()
    shutil.rmtree(TMP, ignore_errors=True)
print("ALLE TESTS BESTANDEN")
