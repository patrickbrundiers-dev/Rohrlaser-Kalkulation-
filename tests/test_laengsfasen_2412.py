"""Kastenrohr mit 45°-Fasen statt Eckradien (Längsfasen, Prüfteil REF08; Update-Plan 24.12.2026, Paket 3.2):

- step.kasten_fase erkennt die Fase aus Umfang und Querschnittsfläche der Messung (REF08: 3 mm), Rohre mit Eckradius
  (Norm-Innenradius oder Radius − Wand) und scharfkantige Rohre nicht
- Skizze/3D (Querschnitt.umriss_rund) zeigen die Fasen außen und innen (Wand parallel), ohne Fase wie bisher
- Import REF08: Gegenprobe gegen die STEP 0,43 → unter 0,05 mm, Schnittlänge der Enden unverändert 2 × 152,97 mm
  (gefaste Ecken werden nicht geschnitten, Preis bleibt)

Aufruf: python tests/test_laengsfasen_2412.py
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import schneidweg as sw, skizze as sk, step  # noqa: E402

W2 = math.sqrt(2)


def mess(a, b, t, f=None, r=None, ri=None):
    """Messwerte (kontur_umfang, flaeche) eines Kastenrohrs mit Fase f oder Radius r (innen ri, Vorgabe r − t)."""
    if f is not None:
        fi = max(0.0, f - (2 - W2) * t)
        return dict(kontur_umfang=2 * (a + b) - (8 - 4 * W2) * f,
                    flaeche=a * b - 2 * f * f - ((a - 2 * t) * (b - 2 * t) - 2 * fi * fi))
    ri = max(0.0, r - t) if ri is None else ri
    return dict(kontur_umfang=2 * (a + b) - (8 - 2 * math.pi) * r,
                flaeche=a * b - (4 - math.pi) * r * r - ((a - 2 * t) * (b - 2 * t) - (4 - math.pi) * ri * ri))


assert step.kasten_fase(mess(40, 40, 2, f=3), 40, 40, 2) == 3.0
assert step.kasten_fase(mess(60, 40, 3, f=5), 60, 40, 3) == 5.0
for a, b, t, r, ri in ((40, 40, 2, 4, None), (50, 50, 3, 6, None), (40, 40, 2, 4, 2.5), (100, 60, 5, 10, 5),
                       (60, 40, 3, 7.5, 4.5), (40, 40, 2, 0, None)):
    assert step.kasten_fase(mess(a, b, t, r=r, ri=ri), a, b, t) is None, (a, b, t, r, ri)
print("OK     Fase erkannt (REF08 3 mm), Rohre mit Radius und scharfkantig nicht")

# --- Bild: Achteck außen und innen ------------------------------------------------------------------------------
prof = dict(form="Quadratrohr", a=40, b=40, wand=2)
e = dict(r_step=4.09, r_step_profil="Quadratrohr|40.00|0.00|2.00", fase_step=3.0,
         fase_step_profil="Quadratrohr|40.00|0.00|2.00")
qs = sk.Querschnitt(sw.mit_radius(dict(prof, profil_id="QR 40x40x2"), e))
au, inn = qs.umriss_rund(12)
assert len(au) == len(inn) == 52
assert min(math.hypot(u, v) for u, v in au) > 19.99
assert abs(max(abs(u) + abs(v) for u, v in au) - (40 - 3)) < 1e-9, "Fase außen 3 mm"
assert abs(max(abs(u) + abs(v) for u, v in inn) - (36 - (3 - (2 - W2) * 2))) < 1e-9, "Fase innen parallel"
ohne = sk.Querschnitt(sw.mit_radius(dict(prof, profil_id="QR 40x40x2"), dict(e, fase_step=None)))
assert ohne.fase == 0.0 and abs(max(math.hypot(u, v) for u, v in ohne.umriss_rund(12)[0]) - 20 * W2) > 1
print("OK     Querschnitt mit Fasen (außen 3 mm, innen parallel), ohne Fase mit Radius wie bisher")

# --- Import REF08 -----------------------------------------------------------------------------------------------
import step_messen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    step_messen.main(["--ausgabe", str(tmp / "m.csv"), "--netze", str(tmp),
                      str(HIER / "step_referenz" / "REF08_QR40x2_Fasen_L800.step")])
    ms = step.lade_netze(step.lies_messwerte(tmp / "m.csv"), tmp)
    db = Datenbank(tmp / "rohrlaser.db")
    erg = step.uebernehmen(ms, [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 1, neue_profile=True)
    (p,) = erg["positionen"]
    tech = json.loads(p["technik"])
    assert tech.get("fase_step") == 3.0, tech.get("fase_step")
    assert p["_step_abweichung"] is not None and p["_step_abweichung"] <= 0.05, p["_step_abweichung"]
    assert abs(float(p["schneidweg"]) - 305.94) < 0.05, p["schneidweg"]
    print(f"OK     REF08: Fase {tech['fase_step']} mm, Gegenprobe {p['_step_abweichung']} mm, "
          f"Schneidweg {p['schneidweg']} mm")
print("Längsfasen: erkannt und gezeigt, Preis unverändert.")
