"""Kette, Schäkel, Zylinder und Normteil-Baugruppen (A-2026-007 P5, Kettenegge; Patrick 05.12.2026: F1-F3 beheben).

- K1 Begriffe: Kette/Kettenglied/Schäkel (deutsch, englisch, polnisch), Hydraulikzylinder/Kolbenstange/siłownik,
  Splint „zawleczka“, Buchse „tuleja“; Kettenegge, Kettenrad, „chain guard“/„Kette Schutzblech“ (Codex #825) und Zinken „ząb“ sind keine Normteile.
- K2 Baugruppe als Normteil: Teile unter „DIN_82101_Shackle“ (Schäkel) sicher; unter einer Kette/einem Zylinder
  wahrscheinlich; ein Rohr in einer Baugruppe „Kette 10x35“ nur Vorschlag; die Wurzel (Datei) zählt nicht.
- K3 Messprogramm: Bolzen unter der Schäkel-Baugruppe und Kettenglied werden nicht voll gemessen (nur als Zukaufteil);
  ein Rohr unter einer Ketten-Baugruppe wird voll gemessen.
- K4 Splint/Buchse als kleines offenes Sonderprofil: wahrscheinlich; großes Sonderprofil nur Vorschlag.
  Zylinderrohr (als Rundrohr gemessen, 400 mm) mit „Hydraulikzylinder“ im Namen: wahrscheinlich Zukaufteil.

Aufruf: python tests/test_normteil_baugruppe.py
"""
import os
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER), str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import step_geometrie as g  # noqa: E402
import step_messen  # noqa: E402
from formen_baukasten import ohne, quader, zyl  # noqa: E402
from rohrlaser import zukaufteile as z  # noqa: E402


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ K1
for name, kat in (("01.05.02 - ogniwo łańcucha 10x35", z.KETTE), ("Kettenglied 10x35", z.KETTE),
                  ("Schäkel A 10", z.KETTE), ("chain link 8", z.KETTE), ("Kette DIN 766 8x24", z.KETTE), ("shackle bolt", z.SCHRAUBE),
                  ("Hydraulikzylinder 50/30-300", z.ZYLINDER), ("Cylinder^01.04.03 - siłownik", z.ZYLINDER),
                  ("Tłoczysko^01.04.03 - siłownik", z.ZYLINDER), ("Kolbenstange", z.ZYLINDER),
                  ("01.04.05 - zawleczka sworznia", z.STIFT), ("tuleja ślizgowa TUP1 16.10", z.HUELSE)):
    assert z.begriff(name)[0] == kat, (name, z.begriff(name))
for name in ("Kettenegge Rahmen", "Kettenrad Z18", "chain guard", "chain_tensioner 2", "Kette Schutzblech",
             "Hydraulic chain harrows", "01.01.06 - ząb", "Zylinderrohr Gestell", "pole brony"):
    assert z.begriff(name)[0] is None, (name, z.begriff(name))
assert z.sicher_laut_name("01.05.02 - ogniwo łańcucha 10x35")[1] == z.KETTE
assert z.sicher_laut_name("01.04.05 - zawleczka sworznia") == (None, None), "Splint nur wahrscheinlich"
ok("K1 Begriffe Kette/Schäkel/Zylinder (de, en, pl), Splint, Buchse; Kettenegge/Kettenrad/Zinken nicht")

# ------------------------------------------------------------------ K2
SCH = "Egge/01.05.01 - szekla 10mm/DIN_82101_Shackle_Typ_A_0,6.iam.stp/Bolt_G4_0,6.stp"
assert z.baugruppe_normteil(SCH)[0] == z.KETTE and "DIN 82101" in z.baugruppe_normteil(SCH)[2]
assert z.baugruppe_normteil("DIN 933 M8/Teil") is None, "Wurzel (Datei) zählt nicht"
assert z.baugruppe_normteil("Egge/Rahmen/Rohr 1") is None
assert z.sicher_laut_name("Hanger_Typ_A_0,6.stp", SCH)[1] == z.KETTE


def mw(**k):
    return dict(dict(bauteiltyp="Drehteil", profilform="Drehteil", abm_a="18", abm_b="18", laenge="60",
                     huelle="60|18|18"), **k)


i = z.einordnen(mw(bauteil="Bolt_G4_0,6.stp", pfad=SCH))
assert i["kategorie"] == z.KETTE and i["vertrauen"] == z.SICHER, i
i = z.einordnen(mw(bauteil="Hülse 30", pfad="Egge/01.04.03 - siłownik/Hülse 30"))
assert i["kategorie"] == z.ZYLINDER and i["vertrauen"] == z.WAHRSCHEINLICH, i
r = mw(bauteiltyp="Profil", profilform="Quadratrohr", abm_a="100", abm_b="100", laenge="1200", huelle="1200|100|100")
i = z.einordnen(dict(r, bauteil="Rahmen", pfad="Egge/Kette 10x35/Rahmen"))
assert i["vertrauen"] == z.VORSCHLAG and "als Rohr" in i["grund"], i
ok("K2 Baugruppe als Normteil: Schäkel DIN 82101 sicher, Zylinder wahrscheinlich, Rohr in Ketten-Baugruppe Vorschlag")


# ------------------------------------------------------------------ K3
def messen(solid, name, pfad):
    info = dict(einheit="mm", meldungen=[], bauteile={1: (name, pfad, "")}, struktur=None)
    t = g.koerper_messen(g.Gelesen("T", [("Volumenkörper", solid)], info, {}), 1, netz=False)
    return dict(zip(step_messen.SPALTEN, step_messen._zeile(t, "T", name, "")), pfad=pfad, bauteil=name)


b = messen(zyl(9, 60), "Bolt_G4_0,6.stp", SCH)
assert z.nur_als_zukauf_gemessen(b) and b["bauteiltyp"] in ("Drehteil", "Frästeil"), (b["art_grund"], b["bauteiltyp"])
glied = ohne(quader(35, 29, 10), quader(15, 9, 12, x=10, y=10, z=-1))
k = messen(glied, "01.05.02 - ogniwo łańcucha 10x35", "Egge/01.05.03 - łańcuch 10x35/01.05.02 - ogniwo łańcucha 10x35")
assert z.nur_als_zukauf_gemessen(k), (k["art_grund"], k["bauteiltyp"])
rohr = ohne(quader(40, 40, 400), quader(36, 36, 402, x=2, y=2, z=-1))
q = messen(rohr, "Rahmen", "Egge/Kette 10x35/Rahmen")
assert q["profilform"] == "Quadratrohr" and not z.nur_als_zukauf_gemessen(q), q["art_grund"]
ok("K3 Messprogramm: Schäkelbolzen und Kettenglied nur als Zukaufteil, Rohr in Ketten-Baugruppe voll gemessen")

# ------------------------------------------------------------------ K4
zr = messen(ohne(zyl(36.5, 400), zyl(30, 402, z=-1)), "Hydraulikzylinder 60/30", "Egge/Hydraulikzylinder 60/30")
assert zr["profilform"] == "Rundrohr", zr["profilform"]
i = z.einordnen(zr)
assert i["kategorie"] == z.ZYLINDER and i["vertrauen"] == z.WAHRSCHEINLICH, i
assert z.anwenden(zr) and zr["_normteil"] == z.ZYLINDER
sp = dict(bauteiltyp="Profil", profilform="offenes Sonderprofil", abm_a="17", abm_b="8", laenge="60", huelle="60|17|8")
i = z.einordnen(dict(sp, bauteil="01.04.05 - zawleczka sworznia"))
assert i["kategorie"] == z.STIFT and i["vertrauen"] == z.WAHRSCHEINLICH, i
i = z.einordnen(dict(sp, bauteil="Hülse", abm_a="200", huelle="600|200|80", laenge="600"))
assert i["vertrauen"] == z.VORSCHLAG, i
ok("K4 Zylinderrohr mit „Hydraulikzylinder“ im Namen: wahrscheinlich Zukaufteil, obwohl als Rundrohr gemessen")
print("Alles in Ordnung.")
