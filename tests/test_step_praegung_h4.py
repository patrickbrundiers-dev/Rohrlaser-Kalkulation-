"""Prägung an Quadrat- und Rechteckrohren aus Phase 2 Paket H4 (Plan „Jede Rohrgeometrie korrekt erkennen und
darstellen“, Patrick 16.12.2026; Katalog D04): eine Längssicke (über die ganze Länge eingeprägte Rinne in einer
Seite) macht das Rohr nicht zum Sonderprofil. Es bleibt Quadrat-/Rechteckrohr, Schnitt und Schneidweg wie in der
STEP, dazu ein Hinweis „Umformen als Zusatzarbeit prüfen“ ohne Preis (F2). Die etwas dickere Wand an den schrägen
Flanken der Sicke ist kein Widerspruch der Wandstärke. Anbaubleche (Laschen, Längsblech) sind keine Sicke, auch nicht
in der Messung ohne Trennung. Gravurflächen stehen im 3D-Netz als eigene Art G (Katalog D01).
"""
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
sys.path[:0] = [str(WURZEL / "programm"), str(WURZEL / "programm" / "step_messung")]

import step_geometrie as sg  # noqa: E402

fehler = 0


def fall(name):
    def deko(f):
        global fehler
        try:
            f()
            print(f"OK     {name}")
        except Exception as ex:   # noqa: BLE001 – Testlauf: Fehler zählen und weiter
            fehler += 1
            print(f"FEHLER {name}: {type(ex).__name__}: {ex}")
        return f
    return deko


def _sicken(t):
    return [h for h in (t.hinweise if t else ()) if h.startswith("Längssicke")]


@fall("QR 40x2 mit Längssicke: Rohr, Hinweis mit Maßen, Wand wahrscheinlich, Schnitt wie STEP")
def _():
    t, = sg.analysiere_datei(str(HIER / "step_referenz" / "REF12_QR40x2_Sicke.step"))
    assert t.profilform == "Quadratrohr" and t.abm_a == 40 and t.wandstaerke == 2.0, (t.profilform, t.abm_a)
    h, = _sicken(t)
    assert "10,0 mm breit, 5,0 mm tief" in h and sg.SICKE_HINWEIS in h, h
    assert "über die ganze Länge" in h and t.laengssicken[0]["ganze_laenge"], h      # in allen Querschnitten
    assert t.laengssicken[0]["breite"] == 10.0 and t.laengssicken[0]["tiefe"] == 5.0, t.laengssicken
    assert t.sicherheit["wandstaerke"] == "wahrscheinlich", t.sicherheit
    assert not any(x.startswith("Wandstärke nicht einheitlich") for x in t.hinweise), t.hinweise
    assert t.pruefstatus == "prüfen", t.pruefstatus      # Umformen ist zu prüfen
    # Endschnitt um die Sicke herum wie in der STEP: 4 × 40 − 10 + 2 × √50
    for e in t.konturen_liste[:2]:
        assert abs(e["schnittlaenge"] - (150 + 2 * 50 ** 0.5)) < 0.01, e


@fall("Codex 951: ganze Länge nur, wenn in allen Querschnitten; Wand nur umdeuten, wenn sonst gleich")
def _():
    from types import SimpleNamespace as NS

    class Abw:
        def theta(self, x, y):
            return 0.0
    rinne = dict(seite=2, von=15.0, bis=25.0, breite=10.0, tiefe=5.0, mitte=(20.0, 35.0))
    alt_l, alt_s = sg._laengssicken, sg._strecken
    folge = []
    sg._laengssicken = lambda *a, **k: [dict(rinne)] if folge.pop(0) else []
    sg._strecken = lambda w: []
    try:
        def teil(werte):
            return NS(wandstaerke=2.0, laenge=1000.0, hinweise=["Wandstärke nicht einheitlich 2,00-2,30 mm"],
                      sicherheit={"wandstaerke": "unsicher"}, wand_messungen=werte)
        ws = [(0, None), (0, None)]
        # Sicke nur im ersten von zwei weiteren Querschnitten: nicht „über die ganze Länge“
        folge[:] = [True, True, False]
        t = teil([(0, 20.0, 38.5, 2.3, "y+"), (0, 0.0, 20.0, 2.0, "x-")])
        sg._laengssicken_melden(t, [], [], 0, 0, 40, 40, Abw(), [(100.0, ws), (900.0, ws)])
        h, = _sicken(t)
        assert "in 1 von 2 Querschnitten" in h and not t.laengssicken[0]["ganze_laenge"], h
        # in allen und über 800 mm: ganze Länge; Flanke 2,3, sonst gleich -> wahrscheinlich
        folge[:] = [True, True, True]
        t = teil([(0, 20.0, 38.5, 2.3, "y+"), (0, 0.0, 20.0, 2.0, "x-")])
        sg._laengssicken_melden(t, [], [], 0, 0, 40, 40, Abw(), [(100.0, ws), (900.0, ws)])
        assert "über die ganze Länge" in _sicken(t)[0] and t.sicherheit["wandstaerke"] == "wahrscheinlich", t.hinweise
        # Wand schwankt auch weit weg von der Sicke (Seite unten 2,25): bleibt unsicher, Hinweis bleibt
        folge[:] = [True, True, True]
        t = teil([(0, 20.0, 38.5, 2.3, "y+"), (0, 20.0, 0.0, 2.25, "y-")])
        sg._laengssicken_melden(t, [], [], 0, 0, 40, 40, Abw(), [(100.0, ws), (900.0, ws)])
        assert t.sicherheit["wandstaerke"] == "unsicher", t.sicherheit
        assert any(x.startswith("Wandstärke nicht einheitlich") for x in t.hinweise), t.hinweise
    finally:
        sg._laengssicken, sg._strecken = alt_l, alt_s


@fall("keine Sicke: glattes Quadratrohr, Laschen und Längsblech (auch in der Messung ohne Trennung)")
def _():
    for pfad in ("step/T07_QR40x3_L1000_Gewinde_Gravur.step", "step_anbau/A05_RE80x40x3_3Laschen.step",
                 "step_anbau/A10_RE60x40x3_Laengsblech.step"):
        for t in sg.analysiere_datei(str(HIER / pfad)):
            assert not _sicken(t) and not _sicken(t.alternative), (pfad, _sicken(t), _sicken(t.alternative))


@fall("Erkennung der Rinne: Breite an der Oberfläche, Tiefe, nicht in den Ecken")
def _():
    wand = 2.0
    # Quadrat 40 mit V-Rinne oben (10 breit, 5 tief) als Polygonzug-Strecken wie _strecken
    pts = [(-20, -20), (20, -20), (20, 20), (5, 20), (0, 15), (-5, 20), (-20, 20)]
    s_ = [(*a, *b) for a, b in zip(pts, pts[1:] + pts[:1])]
    fein = []
    for x1, y1, x2, y2 in s_:
        n = max(1, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5))
        fein += [(x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n, x1 + (x2 - x1) * (k + 1) / n,
                  y1 + (y2 - y1) * (k + 1) / n) for k in range(n)]
    g, = sg._laengssicken(fein, -20, -20, 20, 20, wand)
    assert g["seite"] == 2 and g["breite"] == 10.0 and g["tiefe"] == 5.0, g
    # abgerundete Ecke (Radius 2,5 × Wand) ist keine Sicke
    import math
    r, ecke = 5.0, []
    for k in range(10):
        w = math.pi / 2 * k / 9
        ecke.append((20 - r + r * math.cos(w), 20 - r + r * math.sin(w)))
    pts = [(-20, -20), (20, -20)] + ecke + [(-20, 20)]
    s_ = [(*a, *b) for a, b in zip(pts, pts[1:] + pts[:1])]
    assert sg._laengssicken(s_, -20, -20, 20, 20, wand) == [], "Eckradius"


@fall("Gravur: Flächen im 3D-Netz als eigene Art G (Katalog D01)")
def _():
    t, = sg.analysiere_datei(str(HIER / "step" / "T07_QR40x3_L1000_Gewinde_Gravur.step"), netz=True)
    assert any(k["art"] == "Gravur" for k in t.konturen_liste), t.konturen_liste
    assert len(t.netz["t"].get("G") or ()) >= 3, {k: len(v) for k, v in t.netz["t"].items()}


if __name__ == "__main__":
    print(f"\n{fehler} Fehler" if fehler else "\nAlle Prüfungen bestanden")
    sys.exit(1 if fehler else 0)
