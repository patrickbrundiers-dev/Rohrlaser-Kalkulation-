"""Systemaudit A-2026-008 SYS-020: die STEP-Messung im Angebot (AngebotSeite._messen) endet auch ohne Benutzer.

Geprüft:
- messung_ruhe_s: Vorgabe MESSUNG_RUHE_S, mindestens das Dreifache von --zeitlimit, kaputte Angabe = Vorgabe
- ein Messprozess, der nichts mehr meldet, wird nach der Grenze beendet; _messen kehrt zurück (False, weil noch
  nichts gemessen ist), merkt sich die Meldung „nicht messbar (Zeitlimit)“ und schreibt sie ins Protokoll
- nach dem Zwischenstand gilt die Grenze in der Nachmessung weiter (Codex-Befund #807)
- ein Prozess, der regelmäßig meldet, wird nicht beendet, auch wenn er länger als die Grenze läuft

Aufruf: python tests/test_messung_zeitlimit.py   (QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from rohrlaser import angebot_fenster as af  # noqa: E402
from rohrlaser.angebot_fenster import AngebotSeite  # noqa: E402

app = QApplication.instance() or QApplication([])

assert af.messung_ruhe_s(["x"]) == af.MESSUNG_RUHE_S
assert af.messung_ruhe_s(["x", "--zeitlimit", "60"]) == af.MESSUNG_RUHE_S
assert af.messung_ruhe_s(["x", "--zeitlimit", "1000"]) == 3000
assert af.messung_ruhe_s(["x", "--zeitlimit", "abc"]) == af.MESSUNG_RUHE_S
assert af.messung_ruhe_s(["x", "--zeitlimit"]) == af.MESSUNG_RUHE_S
print("OK: Grenze aus Vorgabe und --zeitlimit")


class _F:
    stumm = True
    step_drop_laeuft = False


class _Stub(QWidget):
    def __init__(self):
        super().__init__()
        self.f, self.db = _F(), None

    _teilergebnis = AngebotSeite._teilergebnis


meldungen = []
from rohrlaser import protokoll  # noqa: E402

alt_warnung, alt_ruhe = protokoll.warnung, af.MESSUNG_RUHE_S
protokoll.warnung = meldungen.append
try:
    af.MESSUNG_RUHE_S = 1.0
    with tempfile.TemporaryDirectory() as t:
        stub = _Stub()
        befehl = [sys.executable, "-c", "import time; time.sleep(60)"]
        start = time.monotonic()
        assert AngebotSeite._messen(stub, befehl, 1, Path(t) / "m.txt") is False
        dauer = time.monotonic() - start
        assert dauer < 20, dauer
        assert "Zeitlimit" in stub.messung_zeitlimit, stub.messung_zeitlimit
        assert any("nicht messbar (Zeitlimit)" in m for m in meldungen), meldungen
    print(f"OK: stummer Messprozess nach {dauer:.1f} s beendet, Meldung im Protokoll")

    meldungen.clear()
    with tempfile.TemporaryDirectory() as t:
        stub = _Stub()
        skript = "import time\nfor i in range(5):\n    print('[0/1] läuft', flush=True); time.sleep(0.5)\n"
        start = time.monotonic()
        AngebotSeite._messen(stub, [sys.executable, "-c", skript], 1, Path(t) / "m.txt")
        dauer = time.monotonic() - start
        assert dauer >= 2.0, dauer
        assert not getattr(stub, "messung_zeitlimit", None), stub.messung_zeitlimit
        assert not any("Zeitlimit" in m for m in meldungen), meldungen
    print(f"OK: meldender Prozess ({dauer:.1f} s > Grenze 1 s) läuft bis zum Ende")

    # Zwischenstand: der Prozess läuft im Hintergrund weiter (Nachmessung), das Zeitlimit gilt dort weiter
    meldungen.clear()
    from PySide6.QtCore import QEventLoop, QTimer
    from rohrlaser import nachmessung
    with tempfile.TemporaryDirectory() as t:
        stub = _Stub()
        skript = "import time\nprint('ZWISCHENSTAND', flush=True)\ntime.sleep(60)\n"
        zwischen = {}
        assert AngebotSeite._messen(stub, [sys.executable, "-c", skript], 1, Path(t) / "m.txt", zwischen=zwischen)
        assert zwischen.get("proz") is not None and zwischen.get("ruhe_s") == 1.0, zwischen
        nm = nachmessung.Nachmessung(zwischen["proz"], Path(t) / "arbeit", Path(t) / "m.txt", Path(t) / "n",
                                     Path(t) / "e.json", ruhe_s=zwischen["ruhe_s"])
        start = time.monotonic()
        schleife = QEventLoop()
        QTimer.singleShot(20000, schleife.quit)
        zwischen["proz"].finished.connect(schleife.quit)
        if nm.laeuft():
            schleife.exec()
        dauer = time.monotonic() - start
        assert not nm.laeuft() and nm.zeitlimit and nm.messwerte() is None, (nm.laeuft(), nm.zeitlimit)
        assert dauer < 15, dauer
        assert any("Hintergrund" in m and "Zeitlimit" in m for m in meldungen), meldungen
        nm.beenden()
    print(f"OK: Messung im Hintergrund nach {dauer:.1f} s ohne Rückmeldung beendet")
finally:
    protokoll.warnung, af.MESSUNG_RUHE_S = alt_warnung, alt_ruhe
print("ALLE TESTS OK")
