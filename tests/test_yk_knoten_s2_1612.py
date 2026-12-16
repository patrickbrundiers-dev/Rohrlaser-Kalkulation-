"""Stufe 2 Paket S2 Teil 2 Plan „Jede Kontur bearbeitbar“ (Patrick 16.12.2026, Katalog B07): Ende an zwei Rohren
(Y-/K-Knoten) im Editor baubar.
- K1 Prüfteil GK01 (Rundrohr 42,4×2, Ende an zwei Gurten Ø60,3 längs X und längs Y): Schnittkante = innere Hülle
  beider Zylinder, an 720 Stellen gleich der unabhängig gerechneten Kante (1e-6 mm); Schnittlänge 137,9 mm wie
  Katalog-Soll (Integral) bis 0,1 % (E7: echte Länge).
- K2 Bitgleich: Ende mit einem Gegenrohr unverändert; zweites Gegenrohr weit hinter dem Ende = Länge wie ohne.
- K3 Griffe: Winkel, Ø, Abstand des zweiten Gegenrohrs; 1,5 mm tiefer ziehen legt die Kante dorthin.
- K4 Dialog Gegenrohr: Häkchen „Zweites Gegenrohr“ liefert 'zweites', Text nennt beide.
- E1 Rohr-Editor: Ende B mit zwei Gegenrohren, Rechnung 137,9 mm, Griffe in Abwicklung und 3D, beide Gegenrohre als
  Hilfskörper.

Aufruf: python tests/test_yk_knoten_s2_1612.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import durchdringung as dd, ende_kern as ec, schneidweg as sw, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


RR = sw.mit_radius(dict(form="Rundrohr", a=42.4, wand=2), {})
qs = sk.Querschnitt(RR)
GK01 = dict(d=60.3, zweites=dict(d=60.3, lage=dd.SENKRECHT))
katalog = json.loads((HIER / "daten" / "geometrie_katalog.json").read_text(encoding="utf-8"))
soll = next(e for e in (katalog.get("eintraege") or katalog) if "GK01" in json.dumps(e))["soll_schnitt"]["laenge"]

# ------------------------------------------------------------------ K1 GK01
R, RG = 21.2, 60.3 / 2


def z_exakt(phi):
    x, y = R * math.cos(phi), R * math.sin(phi)
    return -max(math.sqrt(RG * RG - y * y), math.sqrt(RG * RG - x * x))    # erste Fläche: Gurt längs X bzw. Y


sp = max(z_exakt(2 * math.pi * i / 72000) for i in range(72000))
ab = 0.0
for i in range(720):
    phi = 2 * math.pi * i / 720
    u, v = R * math.cos(phi), R * math.sin(phi)
    ab = max(ab, abs(dd.schnitt_x(qs, GK01, u, v) - (sp - z_exakt(phi))))
assert ab < 1e-6, ab
lg, sch = sw.ende(RR, 0, sw.ACHSEN[0], None, None, GK01)
assert not sch and abs(lg - soll) / soll < 0.001, (lg, soll)
ok(f"K1 GK01: Kante = innere Hülle beider Gurte (max {ab:.1e} mm), Länge {lg:.2f} mm (Soll {soll})")

# ------------------------------------------------------------------ K2 bitgleich
g1 = dict(d=60.3)
assert dd.ende_gegen(qs, g1) == dd.ende(dd.querschnitt_rohr(qs), dd.querschnitt_gegen(g1), 90.0, 0.0, innen=0.0)
weit = dict(d=60.3, zweites=dict(d=60.3, lage=dd.SENKRECHT, abstand=500))
assert abs(dd.ende_gegen(qs, weit)["laenge"] - dd.ende_gegen(qs, g1)["laenge"]) < 1e-6
assert dd.zweites(dict(d=60, zweites=dict(d=0))) is None
ok("K2 ein Gegenrohr unverändert, zweites hinter dem Ende = Länge wie ohne")

# ------------------------------------------------------------------ K3 Griffe
e = dict(gegen=dict(GK01))
gs = {g["feld"]: g for g in ec.griffe(qs, e)}
assert {"gegen2_winkel", "gegen2_d", "gegen2_abstand"} <= set(gs), set(gs)
for f in ("gegen2_winkel", "gegen2_d", "gegen2_abstand"):
    g = gs[f]
    neu, txt = ec.zug(qs, e, g, g["s"], g["d"] + 1.5, an=False)
    e2 = dict(e, **neu)
    assert abs(ec._d_an(qs, e2, g["s"]) - g["d"] - 1.5) < 0.05, (f, neu)
    assert e2["gegen"]["d"] == 60.3 and "2. Gegenrohr" in txt
ok("K3 Griffe des zweiten Gegenrohrs (Winkel, Ø, Abstand) legen die Kante unter die Maus")

# ------------------------------------------------------------------ Oberfläche
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.gegenrohr_dialog import GegenrohrDialog  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
dlg = GegenrohrDialog(RR, dict(d=60.3))
assert not dlg.mit_zweitem.isChecked() and "zweites" not in dlg.wert()
dlg.mit_zweitem.setChecked(True)
dlg.d2.setValue(60.3)
w = dlg.wert()
assert w["zweites"]["d"] == 60.3 and w["zweites"]["lage"] == dd.SENKRECHT, w
assert "137,9" in dlg.ergebnis.text(), dlg.ergebnis.text()
assert " und Ø 60,3" in sw.gegen_text(w), sw.gegen_text(w)
assert not dlg.r2.isEnabled() and "r" not in w["zweites"]
dlg.t2.setValue(40.0)              # rechteckiges zweites Gegenrohr mit Eckradius (Codex-Befund PR 948)
assert dlg.r2.isEnabled()
dlg.r2.setValue(4.0)
w = dlg.wert()
assert w["zweites"]["t"] == 40.0 and w["zweites"]["r"] == 4.0, w
assert dd.querschnitt_gegen(dd.zweites(w), False).r == 4.0
dlg.close()
ok("K4 Dialog: Häkchen zweites Gegenrohr, Schnittlänge 137,9 mm sofort, Text nennt beide")

db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
kx = db.kontext()


def warten():
    for _ in range(5):
        app.processEvents()
    QTest.qWait(250)


technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0, gegen=dict(GK01)), konturen=[])
pid = "RR 42,4x2,0"
p = dict(profil_id=pid, werkstoff_id="S235-10219", laenge=300, stueck=10, technik=json.dumps(technik))
d = SchneidwegDialog(None, p, kx.profile[pid], dict(maschine="T11", stange=6000), kx, db.tabellen(), db)
d.resize(1600, 1000)
d.show()
warten()
eb = d.eingaben()["b"]
assert eb["gegen"].get("zweites", {}).get("d") == 60.3, eb
prof = sw.mit_radius(kx.profile[pid], d.eingaben())
lg_b = sw.ende(prof, 0, sw.ACHSEN[0], None, None, eb["gegen"])[0]
assert abs(lg_b - soll) / soll < 0.001, lg_b
ed = d.editor
ed.abwicklung_knopf.click()
warten()
b = ed.abwicklung_fenster.bild
b.resize(1300, 560)
b.zeigen(d.eingaben())
b.grab()
assert {"gegen2_winkel", "gegen2_d", "gegen2_abstand"} <= {x[2]["feld"] for x in b._end_griffe if x[1] == "b"}
ed.abwicklung_fenster.close()
ed.modus_setzen("3D")
warten()
ed.waehlen("ende:b")
d.ansicht3d.ansicht.grab()
g3 = {x["griff"]["feld"] for x in ed.werkzeug._griffe if x["art"] == "ende_k" and x["seite"] == "b"}
assert "gegen2_abstand" in g3, g3
assert len(dd.gegen_koerper(qs, GK01, 300, "b")) == 2 * len(dd.gegen_koerper(qs, dict(d=60.3), 300, "b"))
ok(f"E1 Editor: Ende B an zwei Gegenrohren rechnet {lg_b:.2f} mm, Griffe in Abwicklung und 3D, zwei Hilfskörper")
d.reject()
print("Alles in Ordnung.")
from testende import beenden  # noqa: E402
beenden()
