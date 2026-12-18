"""Startfenster des STEP-Imports (Masterplan STEP-Import-Dialog, Paket S7, 18.12.2026).

- Moduswahl und Übersicht vor dem Messen in einem Fenster (vorher Moduswahl und danach eine eigene Meldung)
- ohne Moduswahl (Frage abgeschaltet) zeigt das Startfenster nur die Übersicht, mit Messen/Abbrechen
- kleine Importe (keine Übersicht nötig): nur die Moduswahl wie bisher; stumm: gar kein Fenster

Aufruf: python tests/test_step_startfenster.py
"""
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialog, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from rohrlaser import schnellimport as si, stil  # noqa: E402
from rohrlaser.angebot_fenster import AngebotSeite  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schnellimport_dialog import ModusDialog  # noqa: E402

stil.anwenden(app, "hell")


def ok(text):
    print("OK    ", text)


ZEILEN = ["2 Datei(en), Einheit mm", "1 Baugruppe(n), 30 verschiedene Bauteile, 48 Einbauten",
          "30 verschiedene Körperformen mit 900 Flächen"]

d = ModusDialog(None, 2, si.MODUS_VOLL, vorschau=ZEILEN)
d.show()
assert d.windowTitle() == ModusDialog.TITEL and d.vorschau is not None and "48 Einbauten" in d.vorschau.text()
assert set(d.knoepfe) == {si.MODUS_VOLL, si.MODUS_SCHNELL} and d.vorgabe_haken.isVisible()
d.close()
d = ModusDialog(None, 2, None, vorschau=ZEILEN, modus_waehlen=False)
d.show()
assert not d.knoepfe and not d.vorgabe_haken.isVisible() and d.vorschau.isVisible()
d.close()
d = ModusDialog(None, 1, si.MODUS_VOLL)
assert d.vorschau is None and d.windowTitle() == "STEP-Import: Importmodus"
ok("Startfenster: Moduswahl mit Übersicht, nur Übersicht, nur Moduswahl")

# Ablauf im Angebot: ein Fenster statt zwei
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
db.einstellung_setzen("funktion_schnellimport", "ja")
db.einstellung_setzen("step_importmodus_fragen", "ja")
gesehen = []
alt = ModusDialog.exec


def exec_(self):
    gesehen.append((bool(self.knoepfe), self.vorschau is not None))
    return QDialog.Accepted


ModusDialog.exec = exec_
try:
    seite = QWidget()                       # Ersatz für die Angebotsseite (Eltern der Fenster)
    seite.f, seite.db = SimpleNamespace(stumm=False, meldung=lambda *a, **k: None), db
    seite._vorschau_zeilen = lambda dateien: ZEILEN
    seite._step_vorschau = lambda dateien, zeilen=None: AngebotSeite._step_vorschau(seite, dateien, zeilen)
    assert AngebotSeite._importmodus_waehlen(seite, ["a.step", "b.step"], ZEILEN) == si.vorgabe(db)
    assert gesehen == [(True, True)] and seite._vorschau_gezeigt
    gesehen.clear()
    db.einstellung_setzen("step_importmodus_fragen", "nein")       # ohne Moduswahl: nur Übersicht
    assert AngebotSeite._importmodus_waehlen(seite, ["a.step"], ZEILEN) == si.vorgabe(db)
    assert not seite._vorschau_gezeigt and gesehen == []
    assert AngebotSeite._step_vorschau(seite, ["a.step"], ZEILEN) is True and gesehen == [(False, True)]
    gesehen.clear()
    assert AngebotSeite._step_vorschau(seite, ["a.step"], []) is True and gesehen == [], "nichts zu zeigen"
    ModusDialog.exec = lambda self: QDialog.Rejected
    assert AngebotSeite._step_vorschau(seite, ["a.step"], ZEILEN) is False
    seite.f.stumm = True
    db.einstellung_setzen("step_importmodus_fragen", "ja")
    assert AngebotSeite._importmodus_waehlen(seite, ["a.step"], ZEILEN) == si.vorgabe(db), "stumm: kein Fenster"
finally:
    ModusDialog.exec = alt
ok("Angebot: Moduswahl und Übersicht in einem Startfenster, ohne Moduswahl nur Übersicht, Abbrechen bricht ab")
