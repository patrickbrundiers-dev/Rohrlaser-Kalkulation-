"""Konturen-Matrix: jede Profilart × dieselben kritischen Konturen, Editor gegen STEP (Patrick 30.11.2026: „Kann man
solche Tests im Allgemeinen für jede Profilart einführen mit solch speziellen Konturen“).

Teile: tests/konturen_matrix_teile.py (Rund-, Quadrat-, Rechteck-, Flachovalrohr, L-, U-Profil, Flachstahl ×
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
from rohrlaser import ansicht3d, rohr3d, step, step_gegenprobe  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

TOL = 0.1           # mm: Netz gegen Netz (wie test_ovalrohr_editor, step_gegenprobe.GRENZE)
# Freistich R 0,5: beide Netze nähern den kleinen Bogen mit Sehnen an (FO60 0,106 mm bei Gegenprobe 0,04 mm)
TOL_FEIN = {"Nasen_Freistich": 0.15}
GESCHLOSSEN = ("Rundrohr", "Quadratrohr", "Rechteckrohr", "Flachoval")
AUSWAHL = ("Nasen_Freistich", "Schlitz_Ende", "Bohrung_Rundung", "Gehrung30")
FORM = {p.name: p.form for p in mt.profile()}


def _editor_abstand(d, m):
    """Größter Abstand Editor-Modell ↔ STEP-Linien in beiden Richtungen (Konturen um rohr3d.ABSTAND über der Wand;
    Teile eines Endes können im Modell eine Kontur am Ende sein: alle Linien zusammen)."""
    n = wie.netz_wie_konstruiert(d)
    sn = ansicht3d.entpacken(m["_netz"])
    st = [z for a in ("K", "EA", "EB") for z in sn["l"].get(a, [])]
    mod_k, mod_e = n["l"].get("K", []), n["l"].get("EA", []) + n["l"].get("EB", [])
    hin = max([wie._abstand([z], st) - rohr3d.ABSTAND for z in mod_k] + [wie._abstand([z], st) for z in mod_e] + [0])
    her = max([min(wie._abstand([z], mod_e) if mod_e else 1e9, wie._abstand([z], mod_k) - rohr3d.ABSTAND
                   if mod_k else 1e9) for z in st] + [0])
    return max(hin, her)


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
