"""Entwurf 4 „Premium Kalkulation“ UI-M1 Dashboard (Patrick 27.12.2026): Karte „Angebotsvolumen“ der Startseite.

Prüft: cockpit.volumen summiert je Kalendermonat angeboten und beauftragt (ohne alte Fassungen, Stornierte, fremde
und vordatierte Angebote, Jahreswechsel richtig); die Karte steht in der Vorgabe der Startseite und im Dialog
„Dashboard anpassen“; die Startseite füllt das Diagramm aus der Angebotsliste.
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv[:1])

from rohrlaser import cockpit, werkzeugleiste  # noqa: E402

fehler = []


def pruefe(bed, text):
    print(("OK    " if bed else "FEHLER"), text)
    if not bed:
        fehler.append(text)


heute = datetime.date(2027, 2, 15)
zeilen = [dict(datum="2027-02-10", vk_netto=100.0, vorgang="Verschickt"),
          dict(datum="2027-02-01", vk_netto=50.0, vorgang="Beauftragt"),
          dict(datum="2027-01-20", vk_netto=30.0, vorgang="Entwurf"),
          dict(datum="2026-12-05", vk_netto=200.0, vorgang="Beauftragt"),
          dict(datum="2026-12-06", vk_netto=999.0, vorgang="Storniert"),
          dict(datum="2026-12-07", vk_netto=999.0, vorgang="Entwurf", ersetzt_durch=5),
          dict(datum="2026-12-08", vk_netto=999.0, vorgang="Entwurf", fremd=True),
          dict(datum="2027-03-01", vk_netto=999.0, vorgang="Entwurf"),
          dict(datum="2026-08-31", vk_netto=999.0, vorgang="Entwurf"),
          dict(datum="2026-09-01", vk_netto=7.0, vorgang="Entwurf", )]
v = cockpit.volumen(zeilen, heute)
pruefe([d for d, _a, _b in v] == [datetime.date(2026, m, 1) for m in (9, 10, 11, 12)]
       + [datetime.date(2027, m, 1) for m in (1, 2)], "V1 sechs Monate über den Jahreswechsel")
werte = {d.month: (a, b) for d, a, b in v}
pruefe(werte[2] == (150.0, 50.0) and werte[1] == (30.0, 0.0) and werte[12] == (200.0, 200.0) and werte[9] == (7.0, 0.0),
       "V2 Summen angeboten/beauftragt; Storniert, ersetzt, fremd, vordatiert und älter zählen nicht")
pruefe(cockpit.volumen([], heute)[-1] == (datetime.date(2027, 2, 1), 0.0, 0.0), "V3 ohne Angebote: Nullen")
pruefe("volumen" in werkzeugleiste.KARTE_TITEL and "volumen" in werkzeugleiste.START_VORGABE["links"],
       "V4 Karte in Vorgabe und Dialog Dashboard anpassen")

from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

po = Path(tempfile.mkdtemp(prefix="volumen_")) / "Rohrlaser-Angebotskalkulation"
(po / "Daten").mkdir(parents=True)
db = Datenbank(po / "Daten" / "rohrlaser.db")
f = Hauptfenster(db, po, stumm=True)
f.resize(1600, 900)
f.show()
QApplication.processEvents()
s = f.start
pruefe(len(s.volumen.daten) == 6 and s.volumen_karte.isVisibleTo(f) and s.huellen["volumen"].gewaehlt,
       "V5 Startseite: Karte Angebotsvolumen sichtbar, sechs Monate geladen")
pruefe(s.volumen_text.text() != "", "V5 Startseite: Summenzeile gesetzt")
f.close()
import qt_beenden  # noqa: E402
if fehler:
    print(f"\n{len(fehler)} Fehler")
    qt_beenden.beenden(1)
print("Alle Tests OK")
qt_beenden.beenden(0)
