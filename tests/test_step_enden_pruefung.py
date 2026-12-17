"""Prüfwerte je Ende (Auftrag STEP-Import und Abwicklung, Patrick 29.11.2026, PR B).

Je Ende Ende A/B steht in der Messung „pruefung“: Klasse (gerade / eben schräg / komplex), einfach (Abschnittsschnitt
ohne Sonderkontur), Tiefe längs der Achse, Abweichung der Schnittkanten von ihrer Ausgleichsebene, Vertrauen
(sicher / wahrscheinlich / unsicher) mit Gründen. Unsicher heißt: zwei unabhängige Wege widersprechen sich (Form der
Messung gegen die Flächen am Ende aus der Topologie, ebene Form gegen die Lage der Schnittkanten) oder die Endkontur ist
offen bzw. hat doppelte Segmente. Dann steht ein Hinweis beim Teil und der Prüfstatus ist „prüfen“.

E1 Prüf-STEPs: jedes Ende hat Prüfwerte, kein Fehlalarm, gerade Enden Tiefe 0, ebene Enden in ihrer Ebene,
   Gehrung 45° über 60 mm Tiefe 60 mm, komplexe Enden „sicher“, wenn die Strahlprüfung gegen die echte
   Schnittfläche sie bestätigt (seit H3, AA-11), sonst „wahrscheinlich“.
   Dazu die Sonderkonturen (Schlitz, Stufe, Sattel, V-Kerbe, Zapfen, Abzweig, Fischmaul, Halbkreis): kein Fehlalarm.
E2 Widersprüche werden gemeldet: Klasse der Flächen anders als die Form, Kanten neben der Ebene, offene Kontur,
   doppelte Segmente, Form nicht erkannt.
E3 Unsicheres Ende: Hinweis beim Teil, Erkennungssicherheit „enden“ unsicher, Prüfstatus prüfen.

Aufruf: python tests/test_step_enden_pruefung.py
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]

import step_geometrie as g  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon  # noqa: E402
from OCP.TopAbs import TopAbs_EDGE  # noqa: E402
from OCP.gp import gp_Pnt  # noqa: E402


def ok(text):
    print("OK:", text)


def zug(*punkte):
    """Geschlossener Linienzug mit gemeinsamen Eckpunkten (wie die Kanten eines Körpers): Kanten in Reihenfolge."""
    m = BRepBuilderAPI_MakePolygon()
    for q in punkte:
        m.Add(gp_Pnt(*q))
    m.Close()
    return g._liste(m.Wire(), TopAbs_EDGE)


g.einstellen({"abwicklungskern": "an", "ende_a": "geometrie"})
dateien = sorted(list((HIER / "step").glob("*.step")) + list((HIER / "step_referenz_konturen").glob("R0*.step"))
                 + list((HIER / "step_konturen").glob("*.step")) + list((HIER / "step_sonderkonturen").glob("S*.step")))
n = 0
komplex = []        # je komplexem Ende: True (gegen die Schnittfläche bestätigt) oder Dateiname
for p in dateien:
    for t in g.analysiere_datei(p):
        for e in (t.konturen_liste or [])[:2]:
            if e.get("art") not in ("Ende A", "Ende B"):
                continue
            pr = e.get("pruefung")
            assert pr and pr["vertrauen"] in ("sicher", "wahrscheinlich"), (p.name, e["art"], pr)
            n += 1
            if e["form"] == "gerade":
                assert pr["klasse"] == "gerade" and pr["einfach"] and pr["tiefe"] < 0.01, (p.name, pr)
            elif e["form"] in ("Gehrung", "Schrägschnitt zweiachsig"):
                assert pr["klasse"] == "eben schräg" and pr["einfach"] and pr["abweichung_ebene"] <= 0.05, (p.name, pr)
            elif e["form"] == "komplex":
                # seit H3 (AA-11): gegen die echte Schnittfläche bestätigt = sicher, sonst wahrscheinlich
                fl = pr.get("schnittflaeche") or {}
                assert pr["klasse"] == "komplex" and not pr["einfach"] and pr["vertrauen"] == (
                    "sicher" if fl.get("ok") else "wahrscheinlich"), (p.name, pr)
                komplex.append(bool(fl.get("ok")) or p.name)
        if p.stem == "T04_RE60x40x3_Gehrung":
            pr = t.konturen_liste[0]["pruefung"]
            assert abs(pr["tiefe"] - 60.0) < 0.05, pr      # Gehrung 45° über die 60er Seite
        assert t.sicherheit.get("enden") in ("sicher", "wahrscheinlich"), (p.name, t.sicherheit)
ok(f"E1 {n} Enden aus {len(dateien)} Prüf-STEPs mit Prüfwerten, kein Fehlalarm")
assert komplex and all(x is True for x in komplex), [x for x in komplex if x is not True]
ok(f"E1 alle {len(komplex)} komplexen Enden gegen die echte Schnittfläche bestätigt (sicher, H3)")

quadrat = zug((-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0))
gut = g.ende_pruefen({"form": "gerade"}, quadrat, 0)
assert gut["vertrauen"] == "sicher" and gut["tiefe"] == 0 and not gut["gruende"], gut
anders = g.ende_pruefen({"form": "gerade"}, quadrat, 2)
assert anders["vertrauen"] == "unsicher" and "Flächen am Ende: komplex" in anders["gruende"][0], anders
offen = g.ende_pruefen({"form": "gerade"}, quadrat[:3], 0)
assert offen["vertrauen"] == "unsicher" and "offen" in offen["gruende"][0], offen
doppelt = g.ende_pruefen({"form": "gerade"}, quadrat + quadrat[:1], 0)
assert doppelt["vertrauen"] == "unsicher" and any("doppelte" in x for x in doppelt["gruende"]), doppelt
krumm = zug((-20, -20, 0), (20, -20, 3), (20, 20, 0), (-20, 20, 3))
neben = g.ende_pruefen({"form": "Gehrung"}, krumm, 1)
assert neben["vertrauen"] == "unsicher" and any("neben der Schnittebene" in x for x in neben["gruende"]), neben
assert math.isclose(neben["tiefe"], 3.0, abs_tol=1e-6), neben
unbekannt = g.ende_pruefen({"form": "nicht erkannt"}, quadrat, None)
assert unbekannt["vertrauen"] == "unsicher" and unbekannt["klasse"] is None, unbekannt
fase = g.ende_pruefen({"form": "gerade", "fase": True}, quadrat, 2)
assert fase["vertrauen"] == "sicher", fase         # Fase: Flächen schräg, Schnitt gerade angenommen (Regel 22.10.)
ok("E2 Widersprüche gemeldet: Flächen/Form, Kanten neben der Ebene, offen, doppelt, nicht erkannt; Fase ausgenommen")

t = g.Teil(datei="x", koerper=1)
t.profilform, t.laenge = "Quadratrohr", 500.0
kopf = [dict(art="Ende A", pruefung=anders), dict(art="Ende B", pruefung=gut)]
g._enden_sicherheit(t, kopf)
assert t.sicherheit["enden"] == "unsicher" and any("Ende A: Endkontur unsicher" in h for h in t.hinweise), t.hinweise
assert t.pruefstatus == "prüfen", t.pruefstatus
ok("E3 unsicheres Ende: Hinweis, Erkennungssicherheit enden unsicher, Prüfstatus prüfen")
print("Alle Tests bestanden.")
