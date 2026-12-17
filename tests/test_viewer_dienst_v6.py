"""Warmhalten (Plan „STEP sofort beim Klick anzeigen“, Patrick 17.12.2026, Paket V6, Entscheidungen E3/E4).

Geprüft:
- Vorschau-Dienst (STEP-Import.exe --vorschau ORDNER --dienst): Aufträge über stdin, VORSCHAU-Zeilen, DIENST fertig,
  „ende“ beendet ihn; nicht lesbarer Auftrag wird gemeldet
- SofortBild nutzt den Dienst: zweiter Klick im selben Prozess (Weg „Vorschau-Dienst“), verworfener Auftrag rechnet
  zu Ende, ein neuer Klick währenddessen startet den Dienst neu, nach DIENST_MIN ohne Auftrag ist er zu
- Einstellung step_vorschau_dienst = nein: eigener Vorschau-Prozess je Klick wie bisher; Dienst ohne Ergebnis
  (abgestürzt): einmal eigener Vorschau-Prozess
- STEP-Viewer: ein Fenster für alle Klicks (neue Datei im offenen Fenster), zweites nur mit „In neuem Fenster
  öffnen“ (neu=True), geschlossenes Fenster wird nicht wiederverwendet, dieselbe Datei wird nicht neu gemessen

Aufruf: python tests/test_viewer_dienst_v6.py   (QT_QPA_PLATFORM=offscreen)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import sofort3d, step, step_viewer_fenster  # noqa: E402

app = QApplication.instance() or QApplication([])
ORDNER = HIER.parent / "programm"
BEFEHL = step.messprogramm(ORDNER)
assert BEFEHL, "STEP-Messung fehlt"
K07 = HIER / "step_konturen" / "K07_U80x40x4_Lage.step"
K01 = HIER / "step_konturen" / "K01_RE60x40x3_Konturen.step"
I05 = HIER / "step_importengine" / "I05_Baugruppe_48Teile.step"
TMP = Path(tempfile.mkdtemp(prefix="test_v6_"))


def warten(bedingung, s=120):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        app.processEvents()
        time.sleep(0.01)
    return bedingung()


def holen(pfad, parent=None):
    bilder, fehler = [], []
    sb = sofort3d.bild_holen(BEFEHL, pfad, None, parent, stelle="Test")
    sb.bild.connect(lambda st, n, k: bilder.append(st))
    sb.fehler.connect(fehler.append)
    assert warten(lambda: fehler or sb.fertig_oder_fehler()), "kein Ende"
    for _ in range(10):
        app.processEvents()
    return sb, bilder, fehler


class Eltern(QObject):
    def __init__(self, dienst):
        super().__init__()
        self.db = SimpleNamespace(einstellung=lambda k: dienst if k == sofort3d.DIENST_EINSTELLUNG else None)


try:
    # ------------------------------------------------ Dienst-Modus direkt
    auftraege = [json.dumps(dict(nr=1, datei=str(K07), stufen=["grob"], cache=None)), "kaputt",
                 json.dumps(dict(nr=2, datei=str(K01), stufen=["grob", "fein"], cache=str(TMP / "c"))), "ende"]
    p = subprocess.run(BEFEHL + ["--vorschau", str(TMP / "d"), "--dienst"], input="\n".join(auftraege) + "\n",
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr[-1500:]
    zeilen = p.stdout.splitlines()
    assert zeilen[0].startswith("DIENST ") and json.loads(zeilen[0][7:]) == {"bereit": True}, zeilen[:2]
    vs = [sofort3d.zeile_lesen(z) for z in zeilen if z.startswith("VORSCHAU ")]
    assert [(d["nr"], d["stufe"]) for d in vs] == [(1, "grob"), (2, "grob"), (2, "fein")], vs
    dienst = [json.loads(z[7:]) for z in zeilen[1:] if z.startswith("DIENST ")]
    assert dienst == [{"fertig": 1}, {"fehler": "Auftrag nicht lesbar"}, {"fertig": 2}], dienst
    assert (TMP / "c" / "vorschau_stand.json").exists()
    print("OK: Dienst-Modus (Aufträge von stdin, fertig, ende)")

    # ------------------------------------------------ SofortBild über den Dienst
    sb, bilder, fehler = holen(K07)
    assert not fehler and bilder == ["grob", "fein"] and sb.weg == "Vorschau-Dienst", (fehler, bilder, sb.weg)
    d = sofort3d._dienst["d"]
    pid = d.proz.processId()
    assert d.laeuft() and pid
    sb2, bilder, fehler = holen(K01)
    assert not fehler and bilder == ["grob", "fein"] and sb2.weg == "Vorschau-Dienst"
    assert sofort3d._dienst["d"] is d and d.proz.processId() == pid, "zweiter Klick im selben Prozess"
    assert sb2.teile["prozessstart_s"] < sb.teile["prozessstart_s"] + 0.5
    assert not list(d.ordner.glob("*.bin")), "gelesene Netze werden gelöscht"
    print(f"OK: zweiter Klick im warmen Dienst (bis Netz {sb.teile['netz_da_s']:.2f} s -> "
          f"{sb2.teile['netz_da_s']:.2f} s)")

    # verworfener Auftrag: rechnet zu Ende, der Dienst bleibt warm ...
    sb3 = sofort3d.bild_holen(BEFEHL, K01, None, None, stelle="Test")
    nr3 = sb3.lauf.nr
    sb3.beenden()
    assert nr3 in d.verworfen and not d.frei()
    assert warten(lambda: d.frei(), 60) and d.laeuft() and sofort3d._dienst["d"] is d, "Dienst bleibt warm"
    # ... kommt aber ein neuer Klick, solange er noch rechnet, startet der Dienst neu (kein Warten dahinter)
    sb3 = sofort3d.bild_holen(BEFEHL, I05, None, None, stelle="Test")
    sb3.beenden()
    sb4, bilder, fehler = holen(K07)
    assert not fehler and bilder and sofort3d._dienst["d"] is not d and not d.laeuft()
    print("OK: verworfener Auftrag rechnet zu Ende (Dienst warm); neuer Klick währenddessen startet neu")

    # nach DIENST_MIN ohne Auftrag zu
    alt = sofort3d.DIENST_MIN
    sofort3d.DIENST_MIN = 0.01          # 0,6 s
    try:
        sofort3d.dienst_stoppen()
        sb5, bilder, fehler = holen(K01)
        d5 = sofort3d._dienst["d"]
        assert d5.laeuft()
        assert warten(lambda: not d5.laeuft(), 10), "Dienst nach der Wartezeit nicht beendet"
    finally:
        sofort3d.DIENST_MIN = alt
    print("OK: Dienst endet nach der Wartezeit ohne Auftrag")

    # Dienst stirbt ohne Ergebnis: einmal als eigener Vorschau-Prozess, dann Fehler wie bisher
    sofort3d.dienst_stoppen()
    fehler = []
    sbx = sofort3d.bild_holen([sys.executable, "-c", "pass"], K07, None, None, stelle="Test")
    sbx.fehler.connect(fehler.append)
    assert warten(lambda: fehler, 30) and fehler == ["Vorschau-Prozess ohne Ergebnis"], fehler
    assert isinstance(sbx.lauf, sofort3d.VorschauLauf), "Rückfall auf eigenen Prozess"
    sofort3d.dienst_stoppen()
    print("OK: Dienst ohne Ergebnis -> eigener Vorschau-Prozess -> Fehler")

    # Einstellung aus: eigener Prozess
    sofort3d.dienst_stoppen()
    sb6, bilder, fehler = holen(K07, Eltern("nein"))
    assert not fehler and sb6.weg == "Vorschau-Prozess" and sofort3d._dienst["d"] is None
    assert sofort3d.dienst_an(None) and not sofort3d.dienst_an(Eltern("nein").db) and sofort3d.dienst_an(Eltern("ja").db)
    print("OK: Einstellung aus = Vorschau-Prozess je Klick")

    # ------------------------------------------------ ein STEP-Viewer-Fenster
    f = SimpleNamespace(stumm=True, db=None, programmordner=ORDNER)
    v1 = step_viewer_fenster.oeffnen(f, K07)
    assert f._step_viewer == [v1]
    v1.warten()
    v2 = step_viewer_fenster.oeffnen(f, K01, stelle="Test › zweiter Klick")
    assert v2 is v1 and v1.pfad == K01 and v1.stelle == "Test › zweiter Klick", "neue Datei im offenen Fenster"
    v1.warten()
    mes = v1.mes
    assert step_viewer_fenster.oeffnen(f, K01) is v1 and v1.mes is mes, "dieselbe Datei nicht neu messen"
    v3 = v1.in_neuem_fenster(str(K07))
    assert v3 is not v1 and f._step_viewer == [v1, v3]
    v3.warten()
    v3.close()
    v1.close()
    v4 = step_viewer_fenster.oeffnen(f, K07)
    assert v4 is not v1 and v4 is not v3 and f._step_viewer == [v4], "geschlossene Fenster nicht wiederverwenden"
    v4.warten()
    v4.close()
    print("OK: ein STEP-Viewer für alle Klicks, zweites nur über „In neuem Fenster öffnen“")
finally:
    sofort3d.dienst_stoppen()
    shutil.rmtree(TMP, ignore_errors=True)
print("ALLE TESTS BESTANDEN")
