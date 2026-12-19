"""Detailbereich rechts im STEP-Prüfdialog (Masterplan STEP-Import-Dialog, Paket S4, 18.12.2026): step_pruef_detail.

- Reiter 3D · Details · Merkmale · Herkunft; 3D bleibt die bisherige Ansicht (Vorgabe-Reiter)
- Teil gewählt: Kopf mit Artikelnummer, Chips Erkennung und Art, Aktionen „Passt“ (nur gelb) und „Teil ▾“
  (gleiche Einträge wie der Rechtsklick), Karten Maße und Hinweise (ganzer Hinweistext), Merkmale, Herkunft
- Gruppe oder Baugruppe gewählt: Details leer, Merkmale/Herkunft gesperrt

Aufruf: python tests/test_step_pruef_detail.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import step_messen  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QToolButton  # noqa: E402

app = QApplication.instance() or QApplication([])

from rohrlaser import stil  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.step_dialog import StepPruefDialog  # noqa: E402
from rohrlaser.step_pruef_detail import REITER  # noqa: E402

stil.anwenden(app, "hell")


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
k = db.kontext()
netze = Path(tempfile.mkdtemp(dir=tmp))
mw = [dict(zip(step_messen.SPALTEN, z)) for z in step_messen.zeilen(HIER / "step_anbau" / "A01_RE60x40x3_ohne_Anbau.step",
                                                                     netze)]
gut = dict(mw[0], datei="gut.step", artikel="GUT", sicherheit="", pruefstatus="plausibel", anbauteile="")
unsicher = dict(gut, datei="unsicher.step", artikel="UNSICHER", sicherheit="wandstaerke=unsicher")
d = StepPruefDialog(None, [gut, unsicher], k, "S235-10219", 1)
d.resize(1350, 720)
d.show()
app.processEvents()
det = d.detail
assert [det.tabText(i) for i in range(det.count())] == list(REITER)
assert det.currentWidget() is d.ansicht and d.ansicht.isVisible(), "3D ist der Vorgabe-Reiter"
assert d.detail.isAncestorOf(d.ansicht)

# gelbes Teil wählen
zg = next(z for z in d.zeilen if z.ampel == "gelb")
d.baum.setCurrentItem(zg.it)
app.processEvents()
p = det.panel
assert p.titel.text() == "UNSICHER", p.titel.text()
chips = [p._chips.itemAt(i).widget().text() for i in range(p._chips.count())]
assert any("prüfen" in c for c in chips) and len(chips) == 2, chips
def aktionen(p):
    return [p.aktionen.itemAt(i).widget() for i in range(p.aktionen.count())]


knoepfe = [w.text() for w in aktionen(p)]
assert "Passt" in knoepfe and "Teil ▾" in knoepfe, knoepfe
mehr = next(w for w in aktionen(p) if isinstance(w, QToolButton))
mehr.menu().aboutToShow.emit()
eintraege = [a.text() for a in mehr.menu().actions()]
assert any(e.startswith("Passt") for e in eintraege) and "Art" in eintraege, eintraege
assert "Länge" in det.masse.text() and "Schneidweg" in det.masse.text(), det.masse.text()
assert "Erkennung: prüfen" in det.hinweise.text(), det.hinweise.text()
assert det.isTabEnabled(2) and det.isTabEnabled(3)
assert "Datei:</b> unsicher.step" in det.herkunft.text() and "Artikelnummer:</b> UNSICHER" in det.herkunft.text()
det.reiter("Merkmale")
assert det.merkmale.text(), "Merkmale gefüllt"
ok("S4: Teil gewählt – Kopf mit Chips, Passt und Teil ▾ (wie Rechtsklick), Maße, Hinweise, Merkmale, Herkunft")

# Passt über den Detailbereich
next(w for w in aktionen(p) if isinstance(w, QPushButton) and w.text() == "Passt").click()
app.processEvents()
assert zg.ampel == "gruen", zg.ampel
ok("S4: „Passt“ im Detailbereich bestätigt die Erkennung")

# sicheres Teil: kein Passt; Gruppe: Details leer
zs = next(z for z in d.zeilen if z is not zg)
d.baum.setCurrentItem(zs.it)
app.processEvents()
assert [w.text() for w in aktionen(det.panel)] == ["Teil ▾"]
d.baum.setCurrentItem(zs.it.parent())
app.processEvents()
assert det.panel.kopf.isHidden() and not det.panel.leer.isHidden()
assert not det.isTabEnabled(2) and not det.isTabEnabled(3)
d.close()
ok("S4: sicheres Teil ohne Passt; Gruppe gewählt = Details leer, Merkmale/Herkunft gesperrt")
