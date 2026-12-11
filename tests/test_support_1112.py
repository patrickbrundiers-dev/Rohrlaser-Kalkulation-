"""Supportpaket 11.12.2026 14:02:
- G3 Creo-Gewinde mit Deckel: L-0906-839-07-7 (Rechteckrohr 140×60×4) hat 13 Gewinde M5/M6 als offene Zylinderfläche
  MIT ebenem Deckel (Gewindegrund). Bisher „Flächenmodell nicht geschlossen, nicht messbar“, jetzt „Gewindedarstellung
  … kein Teil“ wie die Gewinde ohne Deckel (Supportpaket 03.12.).
- G4 dieselbe Fläche in der Bohrung eines Rohrs zählt nicht als Verbundkern (bisher „Verbundkern (z. B. Kunststoff) in
  Körper 1“ an jedem Gewinde und „Verbundprofil … prüfen“ am Rohr).
- G5 ein Deckel schräg zur Achse ist kein Gewindegrund (keine Gewindedarstellung).
- L1 Meldung des STEP-Lesers „Parameter n0.1 (dimensions) not an Entity“ (Creo, Winkeleinheit DEGREE mit
  NAMED_UNIT(*)) ändert nichts an Einheit oder Form und steht nicht mehr an jedem Körper.
- A1 absturz.log bekommt je Programmlauf eine Zeile mit Startzeit, Prozess und Version.

Aufruf: python tests/test_support_1112.py
"""
import faulthandler
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
from formen_baukasten import ohne, quader, schreibe, zyl  # noqa: E402
from OCP.BRep import BRep_Builder  # noqa: E402
from OCP.BRepAdaptor import BRepAdaptor_Surface  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace  # noqa: E402
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane  # noqa: E402
from OCP.gp import gp_Ax3, gp_Dir, gp_Pln, gp_Pnt  # noqa: E402
from OCP.TopAbs import TopAbs_FACE  # noqa: E402
from OCP.TopExp import TopExp_Explorer  # noqa: E402
from OCP.TopoDS import TopoDS, TopoDS_Compound, TopoDS_Shell  # noqa: E402
from step_geometrie import analysiere_datei, gewindeflaeche, leser_harmlos  # noqa: E402

from rohrlaser import protokoll  # noqa: E402


def _flaechen(s):
    ex, out = TopExp_Explorer(s, TopAbs_FACE), []
    while ex.More():
        out.append(TopoDS.Face(ex.Current()))
        ex.Next()
    return out


def _schale(*flaechen):
    b, sh = BRep_Builder(), TopoDS_Shell()
    b.MakeShell(sh)
    for f in flaechen:
        b.Add(sh, f)
    return sh


def gewinde_mit_deckel(r, h, x=0.0, y=0.0, z=0.0, d=(0, 0, 1)):
    """Mantel und Boden eines Zylinders (oberer Deckel fehlt): wie Creo ein Sacklochgewinde darstellt."""
    c = zyl(r, h, z=z, x=x, y=y, d=d)
    fl = _flaechen(c)
    mantel = [f for f in fl if BRepAdaptor_Surface(f).GetType() == GeomAbs_Cylinder]
    deckel = [f for f in fl if BRepAdaptor_Surface(f).GetType() == GeomAbs_Plane]
    unten = min(deckel, key=lambda f: BRepAdaptor_Surface(f).Plane().Location().Coord(3 if d == (0, 0, 1) else 2))
    return _schale(*mantel, unten)


def main():
    tmp = Path(tempfile.mkdtemp())
    # G5: Mantel mit schrägem Deckel (keine Querfläche zur Achse)
    mantel = [f for f in _flaechen(zyl(2.5, 10)) if BRepAdaptor_Surface(f).GetType() == GeomAbs_Cylinder]
    schraeg = BRepBuilderAPI_MakeFace(gp_Pln(gp_Ax3(gp_Pnt(0, 0, 0), gp_Dir(0, 1, 1))), -3, 3, -3, 3).Face()
    # G4: Rechteckrohr 140 × 60 × 4, Länge 300, Bohrung Ø4,2 in der Wand, darin Gewinde M5 × 10 mit Deckel
    rohr = ohne(quader(140, 60, 300), quader(132, 52, 300, x=4, y=4), zyl(2.1, 10, x=70, y=-2, z=150, d=(0, 1, 0)))
    gew = gewinde_mit_deckel(2.5, 10, x=70, y=-2, z=150, d=(0, 1, 0))
    b, beide = BRep_Builder(), TopoDS_Compound()
    b.MakeCompound(beide)
    b.Add(beide, rohr)
    b.Add(beide, gew)
    schreibe({"gewinde_deckel": gewinde_mit_deckel(2.5, 10), "rohr_mit_gewinde": beide}, tmp)

    assert gewindeflaeche(gewinde_mit_deckel(3, 4)) is not None
    g = analysiere_datei(str(tmp / "gewinde_deckel.step"))[0]
    assert g.profilform == "Gewindedarstellung", (g.profilform, g.hinweise)
    assert abs(g.abm_a - 5) < 0.01 and abs(g.laenge - 10) < 0.01, (g.abm_a, g.laenge)
    assert not any("nicht messbar" in h for h in g.hinweise), g.hinweise
    print("OK     G3 Gewinde M5 × 10 mit Deckel (Creo): Gewindedarstellung, kein Teil")

    teile = analysiere_datei(str(tmp / "rohr_mit_gewinde.step"))
    rohr_t = next(t for t in teile if t.profilform not in ("Gewindedarstellung",))
    gew_t = next(t for t in teile if t is not rohr_t)
    assert gew_t.profilform == "Gewindedarstellung", (gew_t.profilform, gew_t.hinweise)
    assert not any("Verbundkern" in h for h in gew_t.hinweise), gew_t.hinweise
    assert not any("Verbundprofil" in h for h in rohr_t.hinweise), rohr_t.hinweise
    assert rohr_t.profilform == "Rechteckrohr" and abs(rohr_t.abm_a - 140) < 0.01, (rohr_t.profilform, rohr_t.abm_a)
    print("OK     G4 Gewinde in der Rohrbohrung ist kein Verbundkern, Rohr ohne Verbundprofil-Hinweis")

    assert gewindeflaeche(_schale(*mantel, schraeg)) is None
    assert gewindeflaeche(_schale(*mantel)) is not None
    print("OK     G5 Mantel mit schrägem Deckel ist keine Gewindedarstellung")

    assert leser_harmlos("Fehler: Parameter n0.1 (dimensions) not an Entity")
    assert not leser_harmlos("Fehler: Parameter n0.2 (items) not an Entity")
    print("OK     L1 Creo-Meldung zur Winkeleinheit ohne Folgen wird ausgeblendet, andere bleiben")

    ordner = tmp / "Protokoll"
    ordner.mkdir()
    assert protokoll.absturz_einrichten(ordner) is not None
    faulthandler.disable()
    text = (ordner / protokoll.ABSTURZ).read_text(encoding="utf-8")
    assert text.startswith("--- Lauf ab ") and f"Prozess {os.getpid()}" in text and "Version " in text, text
    print("OK     A1 absturz.log: Zeile je Lauf mit Startzeit, Prozess und Version")


if __name__ == "__main__":
    main()
    print("Alle Tests Supportpaket 11.12. bestanden.")
