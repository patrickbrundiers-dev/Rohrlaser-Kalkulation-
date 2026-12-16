"""Rohrenden aus Phase 2 Paket H3 (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Patrick 16.12.2026):
komplexe Enden werden gegen die echte Schnittfläche der STEP geprüft (AA-11, step_geometrie.ende_schnittflaeche).
Längs der Außenkontur läuft alle 0,5 mm ein Strahl parallel zur Rohrachse knapp unter der Außenhaut auf das Ende zu;
der erste Treffer mit dem Körper muss auf der gemessenen Endkontur liegen. Dann heißt das Ende „sicher“ statt
„wahrscheinlich“ (Katalog B06). Ein Ende an zwei Rohren (Y-/K-Knoten) hat die Endart „Knoten“ (Katalog B07, F5:
nur Anzeige). Maße, Schneidweg und Preis ändern sich nicht.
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


def _ende_b(pfad):
    t, = sg.analysiere_datei(str(HIER / pfad))
    e, = [k for k in t.konturen_liste if k["art"] == "Ende B"]
    return t, e


@fall("komplexe Enden gegen die Schnittfläche bestätigt: sicher statt wahrscheinlich")
def _():
    for pfad in ("step_referenz_konturen/R09_RE60x40x3_Ende_mehrfach.step",
                 "step_regression/R05_QR40x3_L1000_Merkmale_Freiform.step",
                 "step_katalog/GK01_RR42-4x2_Ende_an_zwei_Rohren.step",
                 "step_katalog/GK06_FO60x30x2_Sattel_an_RR88-9.step"):
        t, e = _ende_b(pfad)
        f = e["pruefung"].get("schnittflaeche") or {}
        assert e["form"] == "komplex", (pfad, e["form"])
        assert f.get("ok") and f["treffer"] == f["strahlen"] >= sg.ENDE_STRAHLEN_MIN, (pfad, f)
        assert f["max_abw"] <= sg.ENDE_STRAHL_TOL, (pfad, f)
        assert e["pruefung"]["vertrauen"] == "sicher", (pfad, e["pruefung"])
        assert t.sicherheit["enden"] == "sicher", (pfad, t.sicherheit)


@fall("Gegenprobe: falsche Endkontur (die von Ende A) besteht die Strahlprüfung nicht")
def _():
    gesehen = []
    echt = sg.ende_schnittflaeche

    def falsch(koerper, kanten, abw, zmin, zmax, ende, schnitt=None):
        r = echt(koerper, kanten, abw, zmin, zmax, "A" if ende == "B" else "B", schnitt)
        gesehen.append(r)
        return r
    sg.ende_schnittflaeche = falsch
    try:
        t, e = _ende_b("step_referenz_konturen/R09_RE60x40x3_Ende_mehrfach.step")
    finally:
        sg.ende_schnittflaeche = echt
    assert gesehen and not gesehen[0]["ok"] and gesehen[0]["max_abw"] > 100, gesehen
    assert e["pruefung"]["vertrauen"] == "wahrscheinlich", e["pruefung"]
    assert not any("unsicher" in h for h in t.hinweise), t.hinweise   # keine neue Warnung, nur nicht bestätigt


@fall("Sonderprofil mit einspringenden Stellen: keine Strahlprüfung, Ende bleibt wahrscheinlich")
def _():
    t, e = _ende_b("step_rp/RP03_0142-34_Gehrung45_L600.step")
    f = e["pruefung"].get("schnittflaeche") or {}
    assert e["form"] == "komplex" and f.get("grund") == "Profil nicht konvex" and not f.get("ok"), (e["form"], f)
    assert e["pruefung"]["vertrauen"] == "wahrscheinlich", e["pruefung"]


@fall("Y-/K-Knoten: Endart „Knoten“, Schnittlänge wie vorher (Preis unverändert)")
def _():
    t, e = _ende_b("step_katalog/GK01_RR42-4x2_Ende_an_zwei_Rohren.step")
    assert e.get("endart") == sg.ENDART_KNOTEN == "Knoten" and len(e.get("gegenrohre") or ()) == 2, e
    assert abs(e["schnittlaenge"] - 137.9) < 0.1, e["schnittlaenge"]
    _, e2 = _ende_b("step_referenz_konturen/R09_RE60x40x3_Ende_mehrfach.step")
    assert "endart" not in e2, e2


@fall("Anzeige: Schnellimport und Erkennung nennen den Knoten")
def _():
    from rohrlaser import bauteil_analyse, schnellimport
    t, e = _ende_b("step_katalog/GK01_RR42-4x2_Ende_an_zwei_Rohren.step")
    import json
    m = {"konturen_liste": json.dumps([e])}
    assert schnellimport.merkmale(m)["enden"]["Ende B"] == "Knoten", schnellimport.merkmale(m)
    x = bauteil_analyse._kontur_merkmal_ohne_lage(e, True)
    assert x["merkmal"] == bauteil_analyse.M_STIRN and x["abmessung"].startswith("Knoten, Hüllmaß"), x
    assert x["konfidenz"] == 95, x      # gegen die Schnittfläche bestätigt: keine Kappung auf 85


if __name__ == "__main__":
    print(f"\n{fehler} Fehler" if fehler else "\nAlle Prüfungen bestanden")
    sys.exit(1 if fehler else 0)
