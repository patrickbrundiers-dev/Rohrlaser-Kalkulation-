"""UI 3.0, Paket U1 Designsystem ausbauen (16.12.2026).

D1 Keine feste Farbe im Oberflächen-Code, die einer design-Farbe entspricht oder fast entspricht
   (werkzeuge/farben_vereinheitlichen.py findet nichts mehr; neue Stellen: design.ROT usw. benutzen)
D2 Keine einfache Schriftfarbe per setStyleSheet, die eine Textrolle ist (werkzeuge/stile_zu_rollen.py findet nichts;
   neue Stellen: stil.textrolle(w, "neben"|"fehler"|"warn"|"ok"|"akzent", fett=True))
D3 stil.textrolle färbt über das gemeinsame Stylesheet: Hell = design-Farbe, Dunkel = umgesetzte Farbe, fett wirkt,
   unbekannte Rolle wird abgelehnt
D4 Designwerte: Abstandsstufen aufsteigend, Fokusrahmen auf Weiß mindestens 3 : 1 (WCAG 1.4.11)

Aufruf: python tests/test_ui_designsystem.py
"""
import contextlib
import io
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
WURZEL = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(WURZEL / "programm"), str(WURZEL / "werkzeuge")]

from PySide6.QtGui import QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget  # noqa: E402

import farben_vereinheitlichen  # noqa: E402
import stile_zu_rollen  # noqa: E402
from rohrlaser import design, stil  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv[:1])

# D1
puffer = io.StringIO()
with contextlib.redirect_stdout(puffer):
    farben_vereinheitlichen.main([])
assert puffer.getvalue().strip().endswith("gesamt 0"), puffer.getvalue()[-2000:]
print("OK     D1 keine feste Farbe nahe einer design-Farbe im Oberflächen-Code")

# D2
puffer = io.StringIO()
alt = sys.argv
sys.argv = ["stile_zu_rollen.py"]
with contextlib.redirect_stdout(puffer):
    stile_zu_rollen.main()
sys.argv = alt
assert puffer.getvalue().strip().endswith("gesamt 0"), puffer.getvalue()[-2000:]
print("OK     D2 keine einfache Schriftfarbe per setStyleSheet, die eine Textrolle ist")


# D3
def farbe_von(thema, rolle, fett=None, mit_stil=True):
    """Farbe eines Beschriftungsfelds in einem Fenster mit dem Programm-Stylesheet (wie im Hauptfenster) bzw. ohne."""
    stil.anwenden(app, thema)
    fenster = QWidget()
    if mit_stil:
        stil.fenster_stil(fenster)
    w = QLabel("Prüftext")
    QVBoxLayout(fenster).addWidget(w)
    stil.textrolle(w, rolle, fett=fett)
    fenster.show()
    app.processEvents()
    return w.palette().color(QPalette.WindowText).name().upper(), w.font().bold(), fenster


for rolle, name in (("neben", "TEXT_GRAU"), ("fehler", "ROT"), ("warn", "GELB_TEXT"), ("ok", "GRUEN"),
                    ("akzent", "AKZENT")):
    hell, _f, w = farbe_von("Hell", rolle)
    assert hell == getattr(design, name), (rolle, hell)
    w.close()
    dunkel, _f, w = farbe_von("Dunkel", rolle)
    assert dunkel == stil.UMSETZUNG["Dunkel"].get(getattr(design, name), getattr(design, name)).upper(), (rolle, dunkel)
    w.close()
_c, fett, w = farbe_von("Hell", None, fett=True)
assert fett
w.close()
ohne, _f, w = farbe_von("Hell", "fehler", mit_stil=False)        # Fenster ohne Elternfenster: Rückfall Palette
assert ohne == design.ROT, ohne
# U10: textrolle(w, None) ersetzt setStyleSheet("") und nimmt auch die Rückfall-Palette zurück (sonst bliebe Rot)
lbl = w.findChild(QLabel)
stil.textrolle(lbl, None)
app.processEvents()
assert lbl.palette().color(QPalette.WindowText).name().upper() != design.ROT and lbl.property("textrolle") is None
w.close()
try:
    stil.textrolle(QLabel(), "lila")
    raise AssertionError("unbekannte Rolle angenommen")
except ValueError:
    pass
stil.anwenden(app, "Hell")
print("OK     D3 Textrollen: 5 Rollen in Hell und Dunkel richtig, fett wirkt, unbekannte Rolle abgelehnt")

# D4
assert list(design.ABSTAENDE) == sorted(design.ABSTAENDE) and design.ABSTAENDE[0] == 4
assert stil.kontrast(design.FOKUS, design.WEISS) >= 3, stil.kontrast(design.FOKUS, design.WEISS)
print(f"OK     D4 Abstandsstufen {design.ABSTAENDE}, Fokusrahmen {stil.kontrast(design.FOKUS, design.WEISS):.1f} : 1")
print("Alle Designsystem-Prüfungen bestanden.")
