"""Ovalrohre im Editor wie in der STEP (Supportpaket Patrick 30.11.2026: „Die STEP wurde als Ovalrohr erkannt, es wurde
aber keine Abmessung angelegt, die Konturen wurden nicht erkannt bzw. im 3D-Editor nicht angezeigt“).

Vorher: die Messung gab für Flachoval/Halbflachoval/Elliptisch keinen Profil-Vorschlag (keine Abmessung, „Profil fehlt
in Stammdaten“, Editor ohne Profil). Mit Profil lag das Editor-Modell auf dem Hüllrechteck: Konturen bis 21 mm, das
Ende B bis 56 mm neben der STEP.
Jetzt: Profil-ID FO/HFO/EL wie profil_neu; das Flachoval rechnet der Editor wie ein Rechteckrohr B × H mit Außenradius
H/2 (Konturen, Enden, 3D genau auf dem Oval); Halbflachoval und Elliptisch zeigen im Editor das 3D der STEP.

Teile (hier erzeugt, Maße wie das Teil aus dem Supportpaket): FO 40 × 20 × 1,5 L 111,5 mit Bohrungen Ø 6,1 durch beide
gerade Wände, Bohrung auf der Rundung und Schlitz 12 breit bis Ende B; FO 60 × 30 × 2 mit Gehrung 30°; HFO 80 × 30 × 2.

Aufruf: python tests/test_ovalrohr_editor.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf  # noqa: E402

import importengine_teile as it  # noqa: E402
import step_messen  # noqa: E402
import test_step_wie_modell as wie  # noqa: E402
from rohrlaser import ansicht3d, ovalprofile, rohr3d, skizze as sk, step, step_gegenprobe  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

TOL = 0.1           # mm: Netz gegen Netz, gekrümmte Kanten (wie test_step_kritisch.TOL_ENDE, step_gegenprobe.GRENZE)


def _zyl(form, p, achse, d, lg=200):
    o = [p[i] - lg / 2 * achse[i] for i in range(3)]
    z = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*o), gp_Dir(*achse)), d / 2, lg).Shape()
    return BRepAlgoAPI_Cut(form, z).Shape()


def _gehrung(form, lg, winkel):
    b = BRepPrimAPI_MakeBox(gp_Pnt(-200, -200, 0), 400, 400, 400).Shape()
    t = gp_Trsf()
    t.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 0)), math.radians(winkel))
    b = BRepBuilderAPI_Transform(b, t, True).Shape()
    t2 = gp_Trsf()
    t2.SetTranslation(gp_Pnt(0, 0, 0), gp_Pnt(0, 0, lg))
    return BRepAlgoAPI_Cut(form, BRepBuilderAPI_Transform(b, t2, True).Shape()).Shape()


def teile(ordner):
    """STEP-Dateien der Testteile: {Name: Pfad}."""
    out = {}

    def schreiben(f, name):
        from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
        w = STEPControl_Writer()
        w.Transfer(f, STEPControl_AsIs)
        out[name] = ordner / f"{name}.step"
        w.Write(str(out[name]))
    # wie das Teil aus dem Supportpaket: lange Achse x, gerade Wände oben/unten (±y)
    fo = it.rohr(it.flachoval(40, 20), it.flachoval(37, 17), 111.5)
    for z in (45, 75):
        fo = _zyl(fo, (-4, 0, z), (0, 1, 0), 6.1)            # durch beide gerade Wände
    fo = _zyl(fo, (-20, 0, 24), (1, 0, 0), 6.1, 30)          # auf der Rundung (nur eine Wand)
    fo = _zyl(fo, (20, 0, 50), (1, 0, 0), 12, 30)            # Schlitz 12 breit auf der anderen Rundung bis Ende B
    fo = BRepAlgoAPI_Cut(fo, BRepPrimAPI_MakeBox(gp_Pnt(10, -6, 50), 20, 12, 70).Shape()).Shape()
    schreiben(fo, "FO40x20_Support")
    schreiben(_gehrung(it.rohr(it.flachoval(60, 30), it.flachoval(56, 26), 400), 400, 30), "FO60x30_Gehrung30")
    schreiben(it.bohrung(it.rohr(it.halbflachoval(80, 30), it.halbflachoval(80, 30, 2), 400), 200, 8, 0),
              "HFO80x30_Bohrung")
    return out


def querschnitt():
    """Flachoval in der Skizze: Rechteckrohr B × H mit Außenradius H/2; jeder Punkt der Abwicklung liegt auf dem Oval."""
    qs = sk.Querschnitt(dict(form="Flachoval", a=40, b=20, wand=1.5))
    assert (qs.B, qs.H, qs.radius) == (40, 20, 10), (qs.B, qs.H, qs.radius)
    for i in range(240):
        (u, v), _ = qs.s_zu_uv(qs.umfang * i / 240)
        ur, vr, _ = sk.rund_ort(qs, u, v)
        mitte = (math.copysign(10, ur), 0.0) if abs(ur) > 10 else (ur, 0.0)
        assert abs(math.dist((ur, vr), mitte) - 10) < 1e-6, (u, v, ur, vr)
    hfo = sk.Querschnitt(dict(form="Halbflachoval", a=80, b=30, wand=2))
    assert hfo.radius == 0.0
    print("OK     Flachoval-Querschnitt: Abwicklung liegt auf dem Oval (Radius H/2)")


def pruefen():
    from PySide6.QtWidgets import QApplication
    from rohrlaser.schneidweg_dialog import SchneidwegDialog
    from rohrlaser.teile_editor import modell_nur_step
    app = QApplication.instance() or QApplication([])  # noqa: F841
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        pfade = teile(tmp)
        step_messen.main(["--ausgabe", str(tmp / "m.csv"), "--netze", str(tmp)] + [str(p) for p in pfade.values()])
        ms = step.lade_netze(step.lies_messwerte(tmp / "m.csv"), tmp)
        je = {m["artikel"]: m for m in ms}
        soll = {"FO40x20_Support": ("Flachoval", "FO 40x20x1,5"), "FO60x30_Gehrung30": ("Flachoval", "FO 60x30x2"),
                "HFO80x30_Bohrung": ("Halbflachoval", "HFO 80x30x2")}
        for n, (form, pid) in soll.items():
            assert (je[n]["profilform"], je[n]["profil_id_vorschlag"]) == (form, pid), \
                (n, je[n]["profilform"], je[n]["profil_id_vorschlag"])
        db = Datenbank(tmp / "rohrlaser.db")
        k = db.kontext()
        erg = step.uebernehmen(ms, [], k, db.zeilen("gewinde"), None, "S235-10219", 1, neue_profile=True)
        assert {p["profil_id"] for p in erg["profile"]} == {pid for _, pid in soll.values()}, erg["profile"]
        db.profile_anlegen(erg["profile"])
        k = db.kontext()
        for p in erg["positionen"]:
            name = p["artikel"]
            assert p.get("profil_id") == soll[name][1], (name, p.get("profil_id"))
            d = SchneidwegDialog(None, p, k.profile[p["profil_id"]], dict(maschine="T11", stange=6000), k,
                                 db.tabellen(), db)
            if soll[name][0] != "Flachoval":
                assert modell_nur_step(d) and soll[name][0] in ovalprofile.NUR_STEP_MODELL
                assert any(soll[name][0] + ": der Editor kennt nur das Hüllrechteck" in b for b in erg["bericht"]), \
                    erg["bericht"]
                print(f"OK     {name}: Profil {p['profil_id']} angelegt, 3D im Editor aus der STEP")
                continue
            assert not modell_nur_step(d)
            assert p.get("_step_abweichung") is not None and p["_step_abweichung"] <= step_gegenprobe.GRENZE, \
                (name, p.get("_step_abweichung"))
            e = d.eingaben()
            n = wie.netz_wie_konstruiert(d)
            sn = ansicht3d.entpacken(je[name]["_netz"])
            # Konturen liegen im Modell um rohr3d.ABSTAND über der Wand; Teile eines Endes können im Modell eine
            # Kontur am Ende sein: alle Linien zusammen, Konturen um ABSTAND gekürzt
            st = [z for a in ("K", "EA", "EB") for z in sn["l"].get(a, [])]
            mod_k, mod_e = n["l"].get("K", []), n["l"].get("EA", []) + n["l"].get("EB", [])
            hin = max([wie._abstand([z], st) - rohr3d.ABSTAND for z in mod_k] + [wie._abstand([z], st) for z in mod_e])
            her = max(min(wie._abstand([z], mod_e) if mod_e else 1e9,
                           wie._abstand([z], mod_k) - rohr3d.ABSTAND if mod_k else 1e9) for z in st)
            assert hin <= TOL and her <= TOL, (name, hin, her)
            if name == "FO40x20_Support":
                arten = sorted(c.get("art") for c in e["konturen"])
                assert arten.count("Bohrung") == 4 and "Sonderkontur" in arten, arten
            print(f"OK     {name}: {len(e['konturen'])} Konturen, im Editor {max(hin, her):.3f} mm neben der STEP")


if __name__ == "__main__":
    querschnitt()
    pruefen()
    print("Alle Ovalrohr-Editor-Tests bestanden.")
