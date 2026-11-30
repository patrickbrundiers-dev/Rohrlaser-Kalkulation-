"""Performance-Audit 29.11.2026 (P-08): 3D-Ansicht und Nesting-Arbeitsplatz höchstens einmal je Angebot offen, und
ein geschlossenes Fenster wird wirklich gelöscht (vorher blieb es mit seiner 3D-Szene als Kind des Angebotsfensters
bis zu dessen Schließen im Speicher: ~390 MB nach 6 Fenstern).

Aufruf: python tests/test_einzelfenster_p08.py
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent.parent / "programm"))

import shiboken6  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QWidget  # noqa: E402

from rohrlaser.angebot_fenster import AngebotSeite  # noqa: E402

app = QApplication.instance() or QApplication([])


class Stummel:
    _nur_einmal = AngebotSeite._nur_einmal


s = Stummel()
aufrufe = []


def oeffnen():
    aufrufe.append(1)
    innen = s._nur_einmal("3d", lambda: "zweites")     # zweiter Klick, während das erste noch offen ist
    assert innen is None, innen
    return "erstes"


assert s._nur_einmal("3d", oeffnen) == "erstes"
assert aufrufe == [1]
assert s._nur_einmal("3d", lambda: "wieder") == "wieder", "nach dem Schließen geht es wieder auf"
assert s._nur_einmal("nesting", lambda: s._nur_einmal("3d", lambda: "3d im nesting")) == "3d im nesting"
print("OK     3D-Ansicht und Nesting je Angebot nur einmal offen")

eltern = QWidget()
d = QDialog(eltern)
AngebotSeite._fenster_freigeben(d)
QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
assert not shiboken6.isValid(d), "Dialog nach dem Schließen gelöscht"
assert not [k for k in eltern.children() if isinstance(k, QDialog)]
AngebotSeite._fenster_freigeben(d)      # zweimal oder schon gelöscht: kein Fehler
print("OK     geschlossener Dialog wird gelöscht, nicht als Kind behalten")
