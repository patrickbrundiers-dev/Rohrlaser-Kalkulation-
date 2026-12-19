"""STEP in falscher Einheit: Maße, die es in der Fertigung nicht gibt, werden vor der Messung gemeldet (Systemaudit
29.11.2026, Befund ST-01; Plan goCAD-Abgleich 30.11.2026, Paket 1, Freigabe Patrick 30.11.2026).

Vorher: ein Rechteckrohr 60 × 40 × 3, in der Datei als Meter gekennzeichnet, wurde als Rohr 60.000 × 40.000 × 3.000 mm
rund eine Minute (im Audit 189 s) gemessen und galt als „plausibel“.

- E1 Meter-Datei: nicht gemessen, „nicht messbar“ mit Hinweis „Maße unplausibel … Einheit laut Datei: m“, in Sekunden
- E2 dieselbe Datei in mm: unverändert als Rechteckrohr gemessen, ohne den Hinweis
- E3 Grenzen: echte große Teile (12-m-Träger, Blechtafel, 15-m-Stange schräg im Raum) lösen nicht aus
- E4 Ampel im Programm: rot mit dem Grund statt nur „nicht messbar“

Aufruf: python tests/test_step_einheit.py
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]
MESSEN = HIER.parent / "programm" / "step_messung" / "step_messen.py"
QUELLE = HIER / "step" / "T04_RE60x40x3_Gehrung.step"
MM, METER = "SI_UNIT(.MILLI.,.METRE.)", "SI_UNIT($,.METRE.)"
ZEIT_MAX = 20.0         # s; vorher rund 60 s (Audit: 189 s), jetzt etwa 1,5 s

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox  # noqa: E402
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf  # noqa: E402

import step_geometrie as g  # noqa: E402
from rohrlaser import step  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)

tmp = Path(tempfile.mkdtemp())


def ok(text):
    print("OK:", text)


def messen(datei):
    js = tmp / (datei.stem + ".json")
    uhr = time.monotonic()
    r = subprocess.run([sys.executable, str(MESSEN), "--ausgabe", str(tmp / (datei.stem + ".txt")), "--json", str(js),
                        str(datei)], capture_output=True, text=True, timeout=600)
    assert r.returncode in (0, 1), r.stderr
    d = json.loads(js.read_text(encoding="utf-8"))["dateien"][0]
    kopf, zeile = (tmp / (datei.stem + ".txt")).read_text(encoding="utf-8").splitlines()[:2]
    return d, dict(zip(kopf.split("\t"), zeile.split("\t"))), time.monotonic() - uhr


# E1 Meter-Datei
text = QUELLE.read_text(encoding="utf-8")
assert text.count(MM) == 1, "Referenzdatei hat die erwartete Einheitenzeile nicht mehr"
meter = tmp / "RE60x40x3_in_Metern.step"
meter.write_text(text.replace(MM, METER), encoding="utf-8")
d, z, dauer = messen(meter)
k = d["koerper"][0]
assert d["einheit_datei"] == "m" and d["importstatus"] == "gelesen", d["einheit_datei"]
assert k["profiltyp"] is None and z["pruefstatus"] == "nicht messbar", (k["profiltyp"], z["pruefstatus"])
assert z["hinweise"].startswith(g.UNPLAUSIBEL_HINWEIS + ": Hülle 40.000 × 60.000 × 1.825.500 mm"), z["hinweise"]
assert "Einheit laut Datei: m" in z["hinweise"] and "Einheit der Datei prüfen" in z["hinweise"], z["hinweise"]
assert max(k["huellquader_datei"]) > 1e6, "Hüllmaß der Datei bleibt zur Kontrolle im Ergebnis"
assert unter(dauer, ZEIT_MAX), f"Meter-Datei brauchte {dauer:.1f} s"
z_meter = z
ok(f"E1 Meter-Datei nicht gemessen, Hinweis mit Hülle und Einheit, {dauer:.1f} s")

# E2 dieselbe Datei in mm: wie bisher
d, z, _ = messen(QUELLE)
k = d["koerper"][0]
assert k["profiltyp"] == "Rechteckrohr" and (k["aussenmasse"]["a"], k["aussenmasse"]["b"]) == (60.0, 40.0), k
assert g.UNPLAUSIBEL_HINWEIS not in z["hinweise"] and z["pruefstatus"] != "nicht messbar", z["hinweise"]
ok("E2 Datei in mm unverändert als Rechteckrohr 60 × 40 gemessen")


# E3 Grenzen
def kasten(a, b, c, drehen=False):
    s = BRepPrimAPI_MakeBox(a, b, c).Shape()
    if drehen:      # Längsachse auf die Raumdiagonale: die achsparallele Hülle wird in allen Richtungen groß
        t = gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(1, 1, 0)), math.acos(1 / math.sqrt(3)))
        s = BRepBuilderAPI_Transform(s, t, True).Shape()
    return s


for name, form in (("Träger 300 × 300 × 12.000 (voll)", kasten(300, 300, 12000)),
                   ("Blechtafel 3.000 × 1.500 × 20", kasten(3000, 1500, 20)),
                   ("Stange 100 × 100 × 15.000 schräg im Raum", kasten(100, 100, 15000, drehen=True)),
                   ("Block 1.000 × 1.000 × 1.000", kasten(1000, 1000, 1000))):
    assert g.masse_unplausibel(form) == "", name
for name, form in (("Rohr in Metern 60.000 × 40.000 × 100.000", kasten(60000, 40000, 100000)),
                   ("kleines Teil in Metern 20.000 × 20.000 × 50.000", kasten(20000, 20000, 50000)),
                   ("Stange 150 m", kasten(50, 50, 150000)),
                   ("Block 3 × 3 × 3 m", kasten(3000, 3000, 3000))):
    assert g.masse_unplausibel(form).startswith(g.UNPLAUSIBEL_HINWEIS), name
assert "Einheit laut Datei: inch" in g.masse_unplausibel(kasten(60000, 40000, 100000), einheit="inch")
assert "Einheit laut Datei" not in g.masse_unplausibel(kasten(60000, 40000, 100000))
assert g.UNPLAUSIBEL_HINWEIS == step.UNPLAUSIBEL_HINWEIS, "gleicher Text in Messung und Programm"
ok("E3 echte große Teile lösen nicht aus, Teile in Metern und über 100 m lösen aus")

# E4 Ampel im Programm
m = dict(z_meter, fehler="")
farbe, gruende = step.ampel(m)
assert farbe == "rot" and gruende[0].startswith(step.UNPLAUSIBEL_HINWEIS), (farbe, gruende)
assert step.ampel(dict(pruefstatus="nicht messbar", hinweise="Flächenmodell nicht geschlossen")) == \
    ("rot", ["nicht messbar"])
assert step.unplausible_masse(dict(hinweise="STEP-Leser meldet: x; " + m["hinweise"])) == m["hinweise"]
ok("E4 Ampel rot mit dem Grund „Maße unplausibel …“")

print("alle Prüfungen bestanden")
