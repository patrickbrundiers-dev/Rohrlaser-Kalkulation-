"""Konturen-Matrix: jede Profilart × dieselben kritischen Konturen, Editor gegen STEP (Patrick 30.11.2026: „Kann man
solche Tests im Allgemeinen für jede Profilart einführen mit solch speziellen Konturen“).

Teile: tests/konturen_matrix_teile.py (Rund-, Quadrat-, Rechteck-, Flachovalrohr, seit J3 16.12.2026 auch Quadratrohr
scharfkantig, mit Radius unter der Wand, mit großem Radius 3 × Wand und Rechteckrohr mit dünner Wand 1,5 mm, L-, U-Profil,
Flachstahl ×
Bohrung, versetzte Bohrung, Bohrung auf der Rundung, Langloch längs/quer, Rechteck, Stern, Schlitz bis zum Ende, Nasen
mit Freistich am Ende, Gehrung 30°, Ausklinkung).

Je Teil: Profil erkannt und angelegt, 3D-Gegenprobe des Imports höchstens step_gegenprobe.GRENZE; bei geschlossenen
Profilen zusätzlich alle Linien des Editor-Modells gegen die STEP in beiden Richtungen (wie test_ovalrohr_editor).

Gefunden und behoben mit der Matrix (30.11.2026): Nasen mit Freistich am Ende von L-, U-Profil und Flachstahl galten
als 8 bzw. 11 mm neben der STEP (Gegenprobe verglich bei offenen Profilen Konturen nur mit Konturen); Freistiche auf
der Unterseite eines Flachstahls lagen im Editor an der Kante der Oberseite.

Aufruf: python tests/test_konturen_matrix.py           Auswahl (jede Profilart, die kritischsten Konturen)
        python tests/test_konturen_matrix.py --alle    ganze Matrix (tests/test_konturen_matrix_alle.py, LANGSAM)
"""
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import konturen_matrix_teile as mt  # noqa: E402
import step_messen  # noqa: E402
import test_step_wie_modell as wie  # noqa: E402
from rohrlaser import ansicht3d, netz_daten, rohr3d, step, step_gegenprobe  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

TOL = 0.1           # mm: Netz gegen Netz (wie test_ovalrohr_editor, step_gegenprobe.GRENZE)
# Seit 0.9.760 alle Teile auf TOL: Vergleich mit den genauen Linien der STEP (vorher Freistich R 0,5 bis 0,16 mm)
# und Spitze der V-Kerbe am Ende wie gemessen (vorher bis 0,11 mm zu kurz); Konturen-Matrix J3, 16.12.2026
TOL_FEIN = {}
GESCHLOSSEN = ("Rundrohr", "Quadratrohr", "Rechteckrohr", "Flachoval")
AUSWAHL = ("Nasen_Freistich", "Schlitz_Ende", "Bohrung_Rundung", "Gehrung30", "T_Nase_Ende", "Bajonett_Stufen",
           "Zahnende_A", "Bohrung_versetzt")
FORM = {p.name: p.form for p in mt.profile()}


def _weitester(a, b_k, b_e):
    """Größter Abstand eines Punkts der Linien a (je 1 mm) zu den Linien b: je Punkt die nähere von Konturlinie
    (b_k, um rohr3d.ABSTAND über der Wand) und Linie eines Endes (b_e). Punktweise wie step_gegenprobe: eine Kante
    kann teils zum Endumriss, teils zu einer Sonderkontur „Teil von Ende“ gehören (T-Nase mit Hinterschnitt)."""
    sk, se, weit = wie._segs(b_k), wie._segs(b_e), 0.0
    for p, q in wie._segs(a):
        n = max(1, int(math.dist(p, q)))
        for k in range(n + 1):
            x = [p[i] + (q[i] - p[i]) * k / n for i in range(3)]
            d = min([max(wie._dseg(x, s0, s1) - rohr3d.ABSTAND, 0.0) for s0, s1 in sk]
                    + [wie._dseg(x, s0, s1) for s0, s1 in se] + [1e9])
            weit = max(weit, d)
    return weit


def _editor_abstand(d, m):
    """Größter Abstand Editor-Modell ↔ STEP-Linien in beiden Richtungen (Konturen um rohr3d.ABSTAND über der Wand;
    Teile eines Endes können im Modell eine Kontur am Ende sein: alle Linien zusammen)."""
    n = wie.netz_wie_konstruiert(d)
    sn = netz_daten.genaue_linien(ansicht3d.entpacken(m["_netz"]))     # genaue Linien wie die Gegenprobe
    st = [z for a in ("K", "EA", "EB") for z in sn["l"].get(a, [])]
    mod_k, mod_e = n["l"].get("K", []), n["l"].get("EA", []) + n["l"].get("EB", [])
    return max(_weitester(mod_k, st, []), _weitester(mod_e, [], st), _weitester(st, mod_k, mod_e))


def pruefen(nur=AUSWAHL):
    from PySide6.QtWidgets import QApplication
    from rohrlaser.schneidweg_dialog import SchneidwegDialog
    app = QApplication.instance() or QApplication([])  # noqa: F841
    fehler = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        pfade = mt.alle(tmp, nur)
        step_messen.main(["--ausgabe", str(tmp / "m.csv"), "--netze", str(tmp)] + [str(p) for p in pfade.values()])
        ms = step.lade_netze(step.lies_messwerte(tmp / "m.csv"), tmp)
        je = {m["artikel"]: m for m in ms}
        assert set(je) == set(pfade), sorted(set(pfade) - set(je))
        db = Datenbank(tmp / "rohrlaser.db")
        erg = step.uebernehmen(ms, [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 1, neue_profile=True)
        db.profile_anlegen(erg["profile"])
        k = db.kontext()
        for p in sorted(erg["positionen"], key=lambda x: x["artikel"]):
            name = p["artikel"]
            form = FORM[name.split("_")[0]]
            m = je[name]
            if m.get("profilform") != form or not k.profile.get(p.get("profil_id")):
                fehler.append(f"{name}: erkannt {m.get('profilform')!r}, Profil {p.get('profil_id')!r} (soll {form})")
                continue
            gp = p.get("_step_abweichung")
            if gp is None or gp > step_gegenprobe.GRENZE:
                fehler.append(f"{name}: Gegenprobe {gp} mm")
                continue
            zeile = f"{name}: Gegenprobe {gp:.2f} mm"
            if form in GESCHLOSSEN:
                d = SchneidwegDialog(None, p, k.profile[p["profil_id"]], dict(maschine="T11", stange=6000), k,
                                     db.tabellen(), db)
                ab = _editor_abstand(d, m)
                d.deleteLater()
                if ab > TOL_FEIN.get(name.split("_", 1)[1], TOL):
                    fehler.append(f"{name}: Editor {ab:.3f} mm neben der STEP")
                    continue
                zeile += f", Editor {ab:.3f} mm"
            print("OK     " + zeile)
    assert not fehler, "\n".join(fehler)
    return len(pfade)


if __name__ == "__main__":
    n = pruefen(None if "--alle" in sys.argv else AUSWAHL)
    print(f"Konturen-Matrix: alle {n} Teile wie in der STEP.")
