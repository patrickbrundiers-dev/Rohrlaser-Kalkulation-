"""Rohr als Vollkörper gezeichnet (Supportpaket 10.12.2026, „Laserteile Annahmestation“): Im Grundgerüst standen alle
Rahmenrohre QR 50 × 50 als volle Stäbe mit gerundeten Ecken (r 3 mm) und Gehrungen in der STEP. Die Messung meldete
„Vierkantstahl, wird nicht kalkuliert, Konturen nicht ausgewertet“; Patrick stellte alle sieben Teile von Hand auf
Quadratrohr um, die Gehrungen fehlten dann.

Erkennung (alle Bedingungen): gemessen als Vierkant- oder Flachstahl mit rechteckigem Querschnitt (Seiten höchstens
3 : 1, schmale Seite ab 15 mm), Länge mindestens 4 × Kante, der Mantel besteht nur aus ebenen Flächen längs der Achse
und mindestens vier gleichen Rundungen längs der Achse (r 1,5 mm bis 30 % der schmalen Seite: Rohrecke; gewalzter
Vierkantstahl ist im CAD scharfkantig), die übrigen Flächen sind ebene Enden (gerade, Gehrung, schräg). Bohrungen,
Ausschnitte oder Freiformflächen: keine Umrechnung (dann bliebe die Wand im Modell unbestimmt).

Umrechnung: Die Enden werden geöffnet und der Mantel um die angenommene Wand nach innen verdickt
(BRepOffsetAPI_MakeThickSolid, nur Ebenen und Zylinder) – Außenform und Enden bleiben genau wie in der STEP. Dieses
Hohlprofil misst die normale Profilmessung (Enden, Gehrungen, Schneidweg). Die Wand steht nicht im Modell: angenommen
wird die übliche Wand zur Eckrundung (EN 10219: Außenradius etwa 2 × Wand), Sicherheit „unsicher“, Prüfstatus „prüfen“,
das Programm wählt das Profil der Stammdaten mit dieser Außenabmessung (step.finde_profil). Die Messung als Vollmaterial
bleibt als Auswahl im Prüfdialog (Spalte Art).
"""
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeThickSolid
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Intersection, GeomAbs_Plane
from OCP.TopAbs import TopAbs_FACE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

try:
    from OCP.collections import List_TopoDS_Shape as _Liste
except ImportError:  # ältere OCP-Versionen
    from OCP.TopTools import TopTools_ListOfShape as _Liste

FORMEN = ("Vierkantstahl", "Flachstahl")
SEITEN_MAX = 3.0        # Rechteckrohre bis 3 : 1 (z. B. 60 × 20, 120 × 40)
KANTE_MIN = 15.0        # mm: schmale Seite
LAENGE_MIN = 4.0        # × größte Kante: kurze Blöcke bleiben Vollmaterial
RADIUS_MIN = 1.5        # mm: Rohrecke (scharfkantiger Vierkant-/Flachstahl darunter)
RADIUS_ANTEIL = 0.3     # höchstens 30 % der schmalen Seite
WAND_MIN = 2.0          # mm (dünnere Wände bei Rohren ab 15 mm Kante selten)
SICHERHEIT = "vollkoerper"      # Schlüssel in t.sicherheit: Wand angenommen (step.wand_angenommen im Programm)
HINWEIS = "Rohr als Vollkörper gezeichnet"
TOL_WINKEL = 1e-6


def _flaechen(solid, achse):
    """Mantel- und Endflächen des Körpers: (Radien der Rundungen längs der Achse, Endflächen) oder None, wenn eine
    Fläche weder Mantel (Ebene längs, Zylinder längs) noch ebenes Ende ist."""
    radien, enden = [], []
    ex = TopExp_Explorer(solid, TopAbs_FACE)
    while ex.More():
        f = TopoDS.Face(ex.Current()) if hasattr(TopoDS, "Face") else TopoDS.Face_s(ex.Current())
        s = BRepAdaptor_Surface(f)
        typ = s.GetType()
        if typ == GeomAbs_Plane:
            n = s.Plane().Axis().Direction()
            if abs(n.X() * achse[0] + n.Y() * achse[1] + n.Z() * achse[2]) > TOL_WINKEL:
                enden.append(f)
        elif typ == GeomAbs_Cylinder:
            z = s.Cylinder().Axis().Direction()
            if abs(abs(z.X() * achse[0] + z.Y() * achse[1] + z.Z() * achse[2]) - 1) > TOL_WINKEL:
                return None         # Bohrung oder Rundung quer zur Achse
            radien.append(s.Cylinder().Radius())
        else:
            return None
        ex.Next()
    return radien, enden


def kandidat(solid, t):
    """(Eckradius, Endflächen), wenn der als Vierkant-/Flachstahl gemessene Körper ein als Vollkörper gezeichnetes
    Quadrat- oder Rechteckrohr ist (Bedingungen siehe oben), sonst None."""
    if t is None or t.profilform not in FORMEN or not t.achse_global or t.laenge <= 0:
        return None
    a, b = max(t.abm_a, t.abm_b), min(t.abm_a, t.abm_b)
    if b < KANTE_MIN or a > SEITEN_MAX * b or t.laenge < LAENGE_MIN * a:
        return None
    fl = _flaechen(solid, t.achse_global)
    if fl is None:
        return None
    radien, enden = fl
    if len(radien) < 4 or len(enden) < 2 or max(radien) - min(radien) > 0.05:
        return None
    r = sum(radien) / len(radien)
    if not RADIUS_MIN <= r <= RADIUS_ANTEIL * b:
        return None
    return r, enden


def wand_annehmen(r, b):
    """Angenommene Wand zur Eckrundung r (Außenradius etwa 2 × Wand, EN 10219), auf 0,5 mm gerundet, mindestens
    WAND_MIN, höchstens ein Fünftel der schmalen Seite und kleiner als r (Innenradius bleibt)."""
    w = min(max(WAND_MIN, round(r / 2 * 2) / 2), b / 5)
    return min(w, round(r - 0.5, 1)) if w >= r else w


def hohl(solid, enden, wand):
    """Körper mit offenen Enden, Mantel um wand nach innen verdickt; None, wenn OpenCascade es nicht baut."""
    liste = _Liste()
    for f in enden:
        liste.Append(f)
    mk = BRepOffsetAPI_MakeThickSolid()
    mk.MakeThickSolidByJoin(solid, liste, -wand, 1e-3, Join=GeomAbs_Intersection)
    mk.Build()
    if not mk.IsDone():
        return None
    return mk.Shape()


def _dez(x):
    return f"{x:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def messen(solid, t, datei, koerper, netz, profil_messen):
    """Das als Vierkant-/Flachstahl gemessene Teil t als Quadrat-/Rechteckrohr messen, wenn es ein als Vollkörper
    gezeichnetes Rohr ist (kandidat). Ergebnis: das Rohr (t als Auswahl in .alternative) oder None (t bleibt)."""
    k = kandidat(solid, t)
    if k is None:
        return None
    r, enden = k
    wand = wand_annehmen(r, min(t.abm_a, t.abm_b))
    h = hohl(solid, enden, wand)
    if h is None:
        return None
    rohr = profil_messen(h, datei, koerper, netz)
    if rohr is not None:
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        p = GProp_GProps()
        BRepGProp.VolumeProperties_s(h, p)
        # Volumen des Rohrs statt des vollen Stabs (step_geometrie.koerper_messen): sonst gälte ein angeschraubtes
        # Verkleidungsblech, das größer ist als das Rohr, als dessen Anbauteil (step.anbau_von vergleicht Volumen)
        rohr._volumen_rohr = abs(p.Mass())
    if rohr is None or rohr.profilform not in ("Quadratrohr", "Rechteckrohr") or \
            abs(rohr.laenge - t.laenge) > 0.1 or abs(max(rohr.abm_a, rohr.abm_b) - max(t.abm_a, t.abm_b)) > 0.1 or \
            abs(min(rohr.abm_a, rohr.abm_b or rohr.abm_a) - min(t.abm_a, t.abm_b)) > 0.1:
        return None         # nicht sauber als Rohr messbar: Vollmaterial bleibt
    rohr.bauteiltyp = "Profil"
    rohr.sicherheit["wandstaerke"] = "unsicher"
    rohr.sicherheit[SICHERHEIT] = f"wand angenommen {wand:g}"
    rohr.hinweise.insert(0, f"{HINWEIS} (ohne Innenraum, Ecken r {_dez(r)} mm wie ein Rohr): als {rohr.profilform} "
                            f"gemessen, Wandstärke steht nicht im Modell – {_dez(wand)} mm angenommen, Profil prüfen")
    t.hinweise.append(f"{HINWEIS}? Als {rohr.profilform} wählbar")
    t.bauteiltyp = "Profil"
    rohr.alternative = t
    return rohr
