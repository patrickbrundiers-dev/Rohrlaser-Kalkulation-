"""A-2026-004 Paket 7: Abschlussprüfung der Anfrageverwaltung (Freigabe Patrick 03.12.2026).

  A1 FlussLayout: Chips brechen bei wenig Breite in die nächste Zeile um, nichts wird abgeschnitten
  A2 Fenster mit gewählter Anfrage (Neu und In Bearbeitung) braucht höchstens 1.092 px Breite (1.366 px bei 125 %
     Skalierung); keine Knöpfe schmaler als ihr Text

Aufruf: python tests/test_anfragen_redesign_p7.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QComboBox, QPushButton, QWidget  # noqa: E402

from rohrlaser import anfragen  # noqa: E402
from rohrlaser import bausteine as bs  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])

# ---------------------------------------------------------------------------------------------- A1
w = QWidget()
lay = bs.FlussLayout(abstand=6)
w.setLayout(lay)
chips = [bs.chip(t, "neutral") for t in ("In Bearbeitung", "Hoch", "PB", "Anfrage zu Rohrlaserteilen",
                                         "Antwort bis 04.12. (1 Arbeitstag)")]
for c in chips:
    lay.addWidget(c)
breit = sum(c.sizeHint().width() for c in chips) + 6 * 4
assert lay.minimumSize().width() < breit / 2, (lay.minimumSize().width(), breit)
h_eine = lay.heightForWidth(breit + 10)
h_schmal = lay.heightForWidth(max(c.sizeHint().width() for c in chips) + 2)
assert h_schmal > h_eine * 2, (h_eine, h_schmal)
w.resize(breit // 2, h_schmal)
w.show()
app.processEvents()
for c in chips:
    assert c.geometry().right() <= w.width() and c.width() >= c.sizeHint().width(), (c.text(), c.geometry())
chips[1].hide()
assert lay.heightForWidth(breit + 10) == h_eine
ok("FlussLayout: Chips brechen um, keiner abgeschnitten, ausgeblendete zählen nicht")

# ---------------------------------------------------------------------------------------------- A2
tmp = Path(tempfile.mkdtemp())
ALT = (datetime.datetime.now() - datetime.timedelta(minutes=30)).timestamp()
db = Datenbank(tmp / "prog" / "rohrlaser.db")
db.einstellung_setzen("benutzer_kuerzel", "PB")
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
inbox = tmp / "Eingang"
inbox.mkdir()
db.einstellung_setzen(anfragen.EINSTELLUNG, str(inbox))
for n in ("Anfrage Geländerpfosten Edelstahl Rundrohr 42,4x2 sehr langer Betreff", "rohr_b"):
    o = inbox / n
    o.mkdir()
    p = o / "teil.step"
    p.write_bytes(b"ISO-10303-21; " + n.encode())
    os.utime(p, (ALT, ALT))
fenster = Hauptfenster(db, tmp / "prog", stumm=True)
seite = fenster.anfragen_seite
fenster.show()
fenster.reiter.setCurrentWidget(seite)
seite.neu_laden()
seite.waehlen(seite.akten[0].nr)
seite.prioritaet("hoch")
for status in ("neu", "bearbeitung"):
    if status == "bearbeitung":
        seite.aktion("uebernehmen").ausfuehren()
        seite.waehlen(seite.akten[0].nr)
    for _ in range(5):
        app.processEvents()
    fenster.resize(1000, 700)
    for _ in range(5):
        app.processEvents()
    rand = fenster.width() - seite.width()       # Seitenleiste und Fensterrand
    noetig = seite.minimumSizeHint().width() + rand
    assert noetig <= 1092, (status, noetig, seite.minimumSizeHint().width(), rand)   # 1.366 px bei 125 %
    for k in seite.findChildren(QPushButton) + seite.findChildren(QComboBox):
        if k.isVisibleTo(seite) and k.width() + 1 < k.minimumSizeHint().width():
            raise AssertionError((status, k.objectName(), getattr(k, "text", lambda: "")(), k.width()))
ok("Fenster mit gewählter Anfrage passt in 1.092 px (1.366 px bei 125 %), keine abgeschnittenen Knöpfe")
print("Alle Tests bestanden.")
