"""Sich berührende Bohrungen (Update-Plan 24.12.2026, Paket 3.3; Grenzfall aus der Konturen-Matrix J3, 16.12.2026):

Zwei Bohrungen Ø 6 mit genau 6 mm Achsabstand berühren sich in einem Punkt. Die STEP-Messung fasste sie zu einer
Sonderkontur („8“, ein Einstich) zusammen; jetzt sind es zwei Bohrungen (zwei Kreise, zwei Einstiche) – auf dem
Quadratrohr (breite und schmale Fläche mit großem Eckradius) und dem Rundrohr. Überlappen sie auch nur 0,01 mm,
bleibt es eine Kontur wie bisher; mit Steg sind es wie bisher zwei Bohrungen. Gegenprobe gegen die STEP je Teil.

Aufruf: python tests/test_beruehrende_bohrungen_2412.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import konturen_matrix_teile as mt  # noqa: E402
import step_messen  # noqa: E402
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer  # noqa: E402
from rohrlaser import step, step_gegenprobe  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

FAELLE = (("QR50", 6.0, ["Bohrung", "Bohrung"]), ("QR50r9", 6.0, ["Bohrung", "Bohrung"]),
          ("RR60", 6.0, ["Bohrung", "Bohrung"]), ("QR50", 5.99, ["Sonderkontur"]),
          ("QR50", 6.5, ["Bohrung", "Bohrung"]))

with tempfile.TemporaryDirectory() as tmp:
    tmp, pfade, soll = Path(tmp), {}, {}
    profile = {p.name: p for p in mt.profile()}
    for name, abst, arten in FAELLE:
        pr = profile[name]
        f = pr.koerper
        for z in (120.0, 120.0 + abst):
            f = mt.bohrung(f, mt._p(pr.c, pr.n, pr.q, dz=z), pr.n, 6, pr.tiefe)
        art = f"{name}_zwei_{abst:g}".replace(".", "_")
        w = STEPControl_Writer()
        w.Transfer(f, STEPControl_AsIs)
        pfade[art] = tmp / f"{art}.step"
        w.Write(str(pfade[art]))
        soll[art] = (abst, arten)
    step_messen.main(["--ausgabe", str(tmp / "m.csv"), "--netze", str(tmp)] + [str(p) for p in pfade.values()])
    ms = step.lade_netze(step.lies_messwerte(tmp / "m.csv"), tmp)
    db = Datenbank(tmp / "rohrlaser.db")
    erg = step.uebernehmen(ms, [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 1, neue_profile=True)
    gesehen = set()
    for p in erg["positionen"]:
        art = p["artikel"]
        abst, arten = soll[art]
        ks = json.loads(p.get("technik") or "{}").get("konturen") or []
        ist = sorted(k["art"] for k in ks)
        assert ist == sorted(arten), (art, ist)
        if arten == ["Bohrung", "Bohrung"]:
            xs = sorted(round(k["x"], 2) for k in ks)
            assert xs == [120.0, round(120.0 + abst, 2)] and all(k["d"] == 6.0 for k in ks), (art, ks)
        gp = p.get("_step_abweichung")
        assert gp is not None and gp <= step_gegenprobe.GRENZE, (art, gp)
        print(f"OK     {art}: {', '.join(ist)}, Gegenprobe {gp:.2f} mm")
        gesehen.add(art)
    assert gesehen == set(pfade), sorted(set(pfade) - gesehen)
print("Sich berührende Bohrungen: zwei Bohrungen, überlappende bleiben eine Kontur.")
