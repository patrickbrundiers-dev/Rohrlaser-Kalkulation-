"""Unterarten von Dreh-, Fräs- und Kantteilen (A-2026-007 P3, Konzept 2.2/2.3; Patrick 03.12.2026, Freigabe E1-E7).

- U1 gemessene Testkörper: Stufenwelle, Drehbund (mittig, am Ende), Bundbuchse, Buchse/Hülse, Fräsblock, Platte mit
  Taschen; runde Scheibe mit Bohrung = Ring, mit Mittelbohrung und Lochkreis = Flansch (Blech, mehrdeutig).
- U2 Regeln aus den Kennwerten: Welle, Flansch als Drehteil, Querbohrung ändert nichts, Winkelblock, Näherung,
  Sonderkantteil, unbekannt bleibt die Profilform.
- U3 Klassifizierung: Zustand „mehrdeutig“ mit Grund im Fenster, Art bleibt wie gemessen.
Die Art (Messart) ändert sich nie; nur die Anzeige „Klasse – Unterart“.

Aufruf: python tests/test_unterarten.py
"""
import json
import math
import os
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER), str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
import step_geometrie as g  # noqa: E402
import step_messen  # noqa: E402
from formen_baukasten import ohne, plus, quader, zyl  # noqa: E402
from rohrlaser import step, unterarten as ua  # noqa: E402
from rohrlaser.klassifizierung_dialog import KlassifizierungDialog  # noqa: E402


def ok(text):
    print("OK    ", text)


def messen(solid, name="Teil"):
    info = dict(einheit="mm", meldungen=[], bauteile={1: (name, "", "")}, struktur=None)
    t = g.koerper_messen(g.Gelesen("T", [("Volumenkörper", solid)], info, {}), 1, netz=False)
    return dict(zip(step_messen.SPALTEN, step_messen._zeile(t, "T", name, "")))


def lochkreis(r, n, rb, h):
    return [zyl(rb, h + 2, x=r * math.cos(2 * math.pi * i / n), y=r * math.sin(2 * math.pi * i / n), z=-1)
            for i in range(n)]


# ------------------------------------------------------------------ U1
ERWARTET = [
    (plus(zyl(15, 40), zyl(10, 60, z=40), zyl(6, 30, z=100)), "Stufenwelle", step.ART_DREHFRAES),
    (plus(zyl(10, 40), zyl(20, 8, z=40), zyl(10, 40, z=48)), "Drehbund", step.ART_DREHFRAES),
    (plus(zyl(20, 6), zyl(10, 60, z=6)), "Drehbund", step.ART_DREHFRAES),
    (ohne(plus(zyl(20, 6), zyl(12, 40, z=6)), zyl(7, 50, z=-1)), "Bundbuchse", step.ART_DREHFRAES),
    (ohne(zyl(20, 40), zyl(10, 42, z=-1)), "Buchse/Hülse", step.ART_DREHFRAES),
    (ohne(quader(80, 60, 40), quader(30, 30, 20, x=10, y=10, z=25)), "Fräsblock", step.ART_DREHFRAES),
    (ohne(quader(200, 100, 20), quader(50, 40, 10, x=20, y=20, z=12)), "Platte mit Taschen", step.ART_DREHFRAES),
    (ohne(zyl(60, 15), zyl(20, 17, z=-1), *lochkreis(45, 6, 5, 15)), ua.FLANSCH, step.ART_BLECH),
    (ohne(zyl(60, 15), zyl(30, 17, z=-1)), ua.RING, step.ART_BLECH),
    (ohne(quader(200, 100, 5), zyl(5, 20, x=30, y=30, z=-5)), "Blech eben", step.ART_BLECH),
]
gemessen = []
for form, unterart, klasse in ERWARTET:
    m = messen(form)
    assert (step.unterart(m), step.art_gruppe(m)) == (unterart, klasse), (unterart, step.unterart(m), step.art_gruppe(m))
    gemessen.append(m)
ok("U1 gemessen: Stufenwelle, Drehbund, Bundbuchse, Buchse, Fräsblock, Platte mit Taschen, Flansch/Ring, Blech eben")

# ------------------------------------------------------------------ U2
dreh = dict(art="Drehteil", durchmesser=20, laenge=100, innen=0, durchmesser_liste=[20],
            kennwerte=dict(aussen=[dict(d=20, l=100, z=50)], innen=[], querbohrungen=[dict(d=6, l=20, z=30)]))
assert ua.drehteil(dreh) == "Welle", "Querbohrung ändert die Unterart nicht"
fl = dict(art="Drehteil", durchmesser=120, laenge=20, innen=40, durchmesser_liste=[120],
          kennwerte=dict(aussen=[dict(d=120, l=20, z=10)], innen=[dict(d=40, l=20, z=10)],
                         querbohrungen=[dict(d=10, l=20, z=10, axial=True)] * 4))
assert ua.drehteil(fl) == ua.FLANSCH and ua.drehteil(dict(fl, kennwerte=dict(fl["kennwerte"], querbohrungen=[]))) == ua.RING
assert ua.drehteil(dict(art="Drehteil")) == "Drehteil allgemein"
assert ua.fraesteil(dict(merkmale=["L-Profil ohne Normmaß mit dicker Wand 12 mm (aus dem Vollen?)"])) == "Winkelblock"
assert ua.fraesteil(dict(merkmale=["nicht erkannt, Maße aus dem Hüllquader"])) == "Frästeil (Näherung)"
assert ua.fraesteil(dict(merkmale=["Bohrungen aus mehreren Richtungen"])) == "Fräsblock"
assert ua.fraesteil(dict(merkmale=["Kontur gefräst"])) == "Frästeil allgemein"
assert ua.kantteil(json.dumps(dict(abwicklung=dict(mehrachsig=True)))) == "Sonderkantteil"
assert ua.kantteil(json.dumps(dict(abwicklung=dict(mehrachsig=False)))) == "Kantteil" == ua.kantteil("")
assert step.unterart(dict(profilform="Quadratrohr")) == "Quadratrohr"
assert step.unterart(dict(profilform="Drehteil")) == "Drehteil", "ohne Messdaten: Profilform"
ok("U2 Regeln: Welle (Querbohrung egal), Flansch/Ring als Drehteil, Winkelblock, Näherung, Sonderkantteil")

# ------------------------------------------------------------------ U3
flansch = gemessen[7]
k = step.klassifizierung(flansch)
assert (k["klasse"], k["unterart"], k["zustand"]) == (step.ART_BLECH, ua.FLANSCH, step.KL_MEHRDEUTIG), k
assert step.klasse_text(flansch) == "Blech – Flansch (mehrdeutig)"
d = KlassifizierungDialog(None, flansch, "Flansch")
assert "mehrdeutig" in d.l_zustand.text() and "Drehteil" in d.l_zustand.text(), d.l_zustand.text()
d.close()
assert step.klassifizierung(gemessen[0])["zustand"] == step.KL_AUTOMATISCH
ok("U3 Zustand mehrdeutig (Flansch/Ring) mit Grund, Art bleibt wie gemessen")
print("Alles in Ordnung.")
