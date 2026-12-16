"""Dreh- und Frästeile im STEP erkennen (Patrick 03.11.2026, Plan „Dreh- und Frästeile als Zukauf“, Freigabe alle a).

Die Profilmessung sucht immer einen gleichbleibenden Querschnitt; ein Dreh- oder Frästeil hat oft zufällig einen und
würde dann als Rohr oder Profil gelasert (Buchse Ø40/Ø25 -> Rundrohr 40 × 7,5, Fräsblock mit Tasche -> U-Profil,
Stufenwelle -> Rundstahl Ø20). Diese Prüfung kommt nach der Messung dazu: sie nimmt ein Teil nur aus „Rohr/Profil“
heraus (bauteiltyp und profilform „Drehteil“ bzw. „Frästeil“, Zukaufteil), die bisherige Messung bleibt als
alternative wählbar (Spalte Art im Prüfdialog). Die Messung eines Rohrs selbst ändert sie nie.

Drehteil: fast alle Flächen (DREH_ANTEIL der Oberfläche) liegen drehsymmetrisch um eine gemeinsame Achse (Zylinder,
Kegel, Radien, Stirnflächen senkrecht dazu); Querbohrungen, Schlüsselflächen und Gewinde sind als Zusatzbearbeitung
erlaubt. Drehteil wird es, sobald eins zutrifft: mehrere Außendurchmesser (Absatz, Einstich), mehrere Innendurchmesser
bzw. Sackbohrung, Fase/Kegel/Radius (Plan Frage 2 a). Glatter Rundstahl mit geraden Enden bleibt Vollmaterial, ein
glattes Rohr bleibt Rohr; nur kurze dickwandige Rohre (Buchse) werden Drehteil mit Prüfstatus „prüfen“ und Merkmal
„nur_abmessung“: das Programm stellt sie zurück auf Rohr, wenn das Profil in den Stammdaten steht (Frage 3 a).

Frästeil: gedrungener Körper (Länge höchstens GEDRUNGEN × zweitgrößtes Hüllmaß) überwiegend aus Ebenen (plus
Bohrungen, Radien, Fasen), der kein Blech, Rohr oder Rundstahl ist, und eins davon: Vollmaterial (Vierkant, Flachstahl,
offenes Sonderprofil, nicht messbar) mit Absatz, Tasche oder Fase (mehr als 6 Ebenen), oder ein offenes Profil
(U/L/C/T/I) ohne Normprofil mit dicker Wand (Wand ≥ WAND_DICK × kleineres Außenmaß) – dann mit „nur_abmessung“ und
„prüfen“ (das Programm prüft die Stammdaten).
"""
import math

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import (GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Plane, GeomAbs_Sphere, GeomAbs_SurfaceOfRevolution,
                         GeomAbs_Torus)
from OCP.BRep import BRep_Tool
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_VERTEX, TopAbs_WIRE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

import step_geometrie as g

DREH_ANTEIL = 0.85      # so viel der Oberfläche muss drehsymmetrisch um die Achse liegen (Rest: Querbohrung o. ä.)
FRAES_EBEN = 0.5        # so viel der Oberfläche eines Frästeils sind Ebenen
FREI_MAX = 0.05         # Freiformflächen (BSpline) höchstens so viel der Oberfläche
GEDRUNGEN = 3.0         # Frästeil/Buchse: Länge höchstens so viel × Breite bzw. Durchmesser
WAND_DICK = 0.2         # offenes Profil: Wand ab so viel × kleineres Außenmaß gilt als dick (Fräs- statt Walzprofil)
BUCHSE_WAND = 0.12      # Rohr: Wand ab so viel × Durchmesser (und kurz) gilt als Buchse (Drehteil-Verdacht)
WINKEL_TOL = 0.5        # Grad: Achsen gelten als gleich
ACHS_TOL = 0.05         # mm: Achse liegt auf der Hauptachse
DREHFRAES_ANTEIL = 0.6  # mit Lasche/Anbau außerhalb des Drehdurchmessers (Dreh-Fräs-Teil) genügt so viel
ANBAU_LAENGE = 1.5      # Dreh-Fräs-Teil mit Anbau: Rohr höchstens so viel × Ø lang (Ring, Flansch) oder dickwandig
ANBAU_MIN = 1.0         # mm: so weit muss ein Anbau über den größten Außendurchmesser hinausragen
BOHR_VOLL = 0.6         # Innenzylinder ab so viel des vollen Umfangs ist eine Bohrung (auch angeschnitten durch eine
                        # Querbohrung); weniger: Hohlkehle/Taschenecke
GRAVURRING_BREITE = 5.0  # mm: so breit darf ein umlaufender Gravurring am Rohr sein (sonst Einstich/Absatz)
ENDE_SCHLANK = 10.0     # Rohr länger als so viel × Ø mit nur an den Enden aufgebohrter Bohrung bleibt Rohr
ENDE_AUFBOHRUNG = 2.0   # so lang (× Ø) darf eine Aufbohrung am Rohrende höchstens sein
SACK = 0.8              # Bohrung auf der Achse kürzer als so viel × Länge: Sackbohrung
BODEN_TOL = 0.05        # Boden einer Sackbohrung: Kreisscheibe mit dieser Flächentoleranz
BLOCK_DICKE = 20.0      # mm: „Blech“ ab dieser Dicke mit Bohrungen aus mehreren Richtungen (auch in den Seitenflächen)
                        # ist ein Frästeil (Block 150 × 140 × 50 mit Querbohrungen, Supportpaket 20.11.2026)
FORMEN_DREH = ("Rundstahl", "Rundrohr", "Sonderprofil", "offenes Sonderprofil", "")
FORMEN_FRAES_VOLL = ("Vierkantstahl", "Flachstahl", "offenes Sonderprofil", "Sonderprofil", "")
FORMEN_FRAES_OFFEN = ("U-Profil", "C-Profil", "L-Profil", "T-Profil", "I-/H-Träger")
DREHTEIL, FRAESTEIL = "Drehteil", "Frästeil"
# Modelliertes Gewinde (Patrick 06.11.2026, 0003-400-001: Muttern und Gewindestangen mit Gewindeflanken als
# Freiformflächen; die Profilmessung schnitt sie 10–26 Minuten je Körper und fand doch kein Profil)
GEWINDE_FLAECHEN_MAX = 80   # Vorprüfung nur für Körper mit so wenigen Flächen (Gewindeteil: Flanken + wenige Flächen)
GEWINDE_FREI_MIN = 2        # mindestens so viele Freiformflächen (Flanken)
GEWINDE_TIEFE = 0.25        # Flanken liegen radial in einem Band von höchstens so viel × Außenradius
GEWINDE_SEKTOREN = 12       # die Flanken laufen rundum: jeder 30°-Sektor hat Punkte
GEWINDE_RASTER = 9          # Punkte je Parameterrichtung je Fläche
GEWINDE_BAND_TOL = 0.05    # mm: Zylinder so nah am Gewindeband gehören zum Gewinde
GEWINDE_AUSSEN_TOL = 0.5    # mm: Außengewinde, wenn die Flanken bis an den größten Radius des Körpers reichen


def _v(d):
    return (d.X(), d.Y(), d.Z())


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _abstand_achse(p, o, d):
    """Abstand des Punkts p von der Achse (Punkt o, Richtung d, Einheitsvektor)."""
    w = _sub(p, o)
    t = _dot(w, d)
    q = (w[0] - t * d[0], w[1] - t * d[1], w[2] - t * d[2])
    return math.sqrt(_dot(q, q))


def flaechen(solid):
    """Flächen des Körpers: je Fläche dict(typ, flaeche, achse=(Punkt, Richtung) bei Dreh-Flächen, normale/punkt bei
    Ebenen, radius, konvex (Zylinder: außen), face)."""
    out = []
    ex = TopExp_Explorer(solid, TopAbs_FACE)
    while ex.More():
        f = TopoDS.Face(ex.Current())
        ex.Next()
        a = g._flaeche(f)
        if a <= 1e-6:
            continue
        s = BRepAdaptor_Surface(f)
        typ = s.GetType()
        e = dict(flaeche=a, face=f)
        if typ == GeomAbs_Plane:
            pl = s.Plane()
            n = _v(pl.Axis().Direction())
            e.update(typ="eben", normale=n, punkt=_v(pl.Location()))
        elif typ in (GeomAbs_Cylinder, GeomAbs_Cone, GeomAbs_Torus, GeomAbs_Sphere):
            geo = {GeomAbs_Cylinder: s.Cylinder, GeomAbs_Cone: s.Cone, GeomAbs_Torus: s.Torus,
                   GeomAbs_Sphere: s.Sphere}[typ]()
            ax = geo.Position().Axis() if typ != GeomAbs_Sphere else None
            e.update(typ={GeomAbs_Cylinder: "zylinder", GeomAbs_Cone: "kegel", GeomAbs_Torus: "torus",
                          GeomAbs_Sphere: "kugel"}[typ],
                     achse=(_v(ax.Location()), _v(ax.Direction())) if ax is not None else None,
                     mitte=_v(geo.Location()) if typ == GeomAbs_Sphere else None)
            if typ == GeomAbs_Cylinder:
                e["radius"] = geo.Radius()
                # außen (Welle) oder innen (Bohrung): Normale am Mittelpunkt der Parameterfläche gegen die Achse
                u = (s.FirstUParameter() + s.LastUParameter()) / 2
                v = (s.FirstVParameter() + s.LastVParameter()) / 2
                p = s.Value(u, v)
                o, d = e["achse"]
                w = _sub(_v(p), o)
                t = _dot(w, d)
                radial = (w[0] - t * d[0], w[1] - t * d[1], w[2] - t * d[2])
                n = (radial[0], radial[1], radial[2])
                konvex = True
                if f.Orientation() == TopAbs_REVERSED:
                    konvex = False
                e["konvex"] = konvex if _dot(n, n) > 1e-12 else True
                vs = [s.FirstVParameter(), s.LastVParameter()]
                e["z"] = (_dot(_sub(_v(s.Value(u, vs[0])), (0, 0, 0)), d), _dot(_sub(_v(s.Value(u, vs[1])), (0, 0, 0)), d))
        elif typ == GeomAbs_SurfaceOfRevolution:
            ax = s.AxeOfRevolution()
            e.update(typ="rotation", achse=(_v(ax.Location()), _v(ax.Direction())))
        else:
            e["typ"] = "frei"
        out.append(e)
    return out


_COS_TOL = math.cos(math.radians(WINKEL_TOL))


def _parallel(a, b, tol=WINKEL_TOL):
    return abs(_dot(a, b)) >= (_COS_TOL if tol == WINKEL_TOL else math.cos(math.radians(tol)))


class _Richtungen:
    """Richtungen (Einheitsvektoren) in Reihenfolge des Hinzufügens; erste(n) = die zuerst hinzugefügte Richtung, die
    zu n parallel ist (_parallel), sonst None – dasselbe wie next(r for r in liste if _parallel(n, r)), aber über ein
    Raster statt über alle Richtungen (Importengine 2.0: aus Maschinenprogrammen gebaute Körper haben tausende
    Dreiecksflächen mit je eigener Richtung; LST 10186133 P10: 30 Mio. Vergleiche, 36 s). Parallel heißt
    |a·b| >= cos(0,5°), damit weicht jede Komponente von b oder −b um höchstens √(2 − 2·cos) ≈ 0,009 ab; das Raster
    (RASTER = 0,05) sucht in den Nachbarzellen von n und −n, geprüft wird jede Kandidatin wie bisher mit _parallel."""
    RASTER = 0.05

    def __init__(self):
        self.liste = []
        self._zellen = {}

    def _zelle(self, n):
        return (math.floor(n[0] / self.RASTER), math.floor(n[1] / self.RASTER), math.floor(n[2] / self.RASTER))

    def erste(self, n):
        kand = set()
        for v in (n, (-n[0], -n[1], -n[2])):
            x, y, z = self._zelle(v)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        kand.update(self._zellen.get((x + dx, y + dy, z + dz), ()))
        for i in sorted(kand):
            if _parallel(n, self.liste[i]):
                return self.liste[i]
        return None

    def dazu(self, r):
        self._zellen.setdefault(self._zelle(r), []).append(len(self.liste))
        self.liste.append(r)


def _richtungen(normalen):
    """Verschiedene Richtungen (je die erste einer parallelen Gruppe), in Reihenfolge – wie die Schleife
    „if not any(_parallel(n, r) for r in richtungen): richtungen.append(n)“."""
    ri = _Richtungen()
    for n in normalen:
        if ri.erste(n) is None:
            ri.dazu(n)
    return ri.liste


def _senkrecht(a, b, tol=WINKEL_TOL):
    return abs(_dot(a, b)) <= math.sin(math.radians(tol))


def _koaxial(e, o, d):
    """Dreh-Fläche e liegt auf der Achse (o, d)."""
    if e["typ"] == "kugel":
        return e.get("mitte") is not None and _abstand_achse(e["mitte"], o, d) <= ACHS_TOL
    ax = e.get("achse")
    return ax is not None and _parallel(ax[1], d) and _abstand_achse(ax[0], o, d) <= ACHS_TOL


def _radius_max(flaechen_, o, d):
    """Größter Abstand der Eckpunkte der Flächen von der Achse (Lasche/Anbau außerhalb des Drehdurchmessers)."""
    r = 0.0
    for e in flaechen_:
        ex = TopExp_Explorer(e["face"], TopAbs_VERTEX)
        while ex.More():
            p = BRep_Tool.Pnt_s(TopoDS.Vertex(ex.Current()))
            ex.Next()
            r = max(r, _abstand_achse((p.X(), p.Y(), p.Z()), o, d))
    return r


def gewinde(fl, o, d):
    """Modelliertes Gewinde um die Achse (o, d): dict(r_min, r_max, aussen, flaeche) oder None. Die Freiformflächen
    (Flanken) liegen rundum in einem schmalen radialen Band um die Achse, wie es ein Gewinde tut."""
    from OCP.BRepTools import BRepTools
    frei = [e for e in fl if e["typ"] == "frei"]
    if len(frei) < GEWINDE_FREI_MIN:
        return None
    rs, sektoren = [], set()
    # zwei Richtungen senkrecht zur Achse für den Winkel
    a = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
    t_ = _dot(a, d)
    x = (a[0] - t_ * d[0], a[1] - t_ * d[1], a[2] - t_ * d[2])
    n = math.sqrt(_dot(x, x))
    x = (x[0] / n, x[1] / n, x[2] / n)
    y = (d[1] * x[2] - d[2] * x[1], d[2] * x[0] - d[0] * x[2], d[0] * x[1] - d[1] * x[0])
    for e in frei:
        s = BRepAdaptor_Surface(e["face"])
        u0, u1, v0, v1 = BRepTools.UVBounds_s(e["face"])
        for i in range(GEWINDE_RASTER):
            for j in range(GEWINDE_RASTER):
                p = s.Value(u0 + (u1 - u0) * i / (GEWINDE_RASTER - 1), v0 + (v1 - v0) * j / (GEWINDE_RASTER - 1))
                w = _sub(_v(p), o)
                h = _dot(w, d)
                r = (w[0] - h * d[0], w[1] - h * d[1], w[2] - h * d[2])
                rs.append(math.sqrt(_dot(r, r)))
                sektoren.add(int((math.degrees(math.atan2(_dot(r, y), _dot(r, x))) % 360) // (360 / GEWINDE_SEKTOREN)))
    r_min, r_max = min(rs), max(rs)
    if r_max <= 0 or r_max - r_min > GEWINDE_TIEFE * r_max or len(sektoren) < GEWINDE_SEKTOREN:
        return None
    r_koerper = _radius_max(fl, o, d)
    return dict(r_min=r_min, r_max=r_max, aussen=r_max >= r_koerper - GEWINDE_AUSSEN_TOL,
                flaeche=sum(e["flaeche"] for e in frei))


def _ring_voll(dreh, stirn, aussen, innen, d):
    """Ring/Buchse: Außen- und Innenzylinder gehen über die ganze Länge (Käfigring mit Kalotten, als Flachstahl quer
    geschnitten gemessen, A4 Prüfsammlung 07.11.2026). Eine Senkung im Blech hat keinen Außenzylinder."""
    if not aussen or not innen or not stirn:
        return False
    hs = [_dot(e["punkt"], d) for e in stirn]
    laenge = max(hs) - min(hs)

    def spann(r, konvex):
        return max((abs(e["z"][1] - e["z"][0]) for e in dreh if e["typ"] == "zylinder" and e["konvex"] == konvex
                    and abs(e["radius"] - r) < 0.01), default=0.0)
    return laenge > 0 and spann(aussen[-1], True) >= 0.95 * laenge and spann(innen[0], False) >= 0.95 * laenge


def _aussenfase(dreh, aussen, o, d):
    """Fase am größten Außendurchmesser (Scheibe Ø50 × 20 mit Fasen, Supportpaket 03.12.2026, als Flachstahl
    gemessen): eine Senkung im Blech liegt innen, eine Fase am Außenrand einer runden Scheibe ist gedreht."""
    kegel = [e for e in dreh if e["typ"] == "kegel"]
    return bool(kegel and aussen) and _radius_max(kegel, o, d) >= aussen[-1] - ACHS_TOL


def _gravurringe(dreh, aussen, innen):
    """Außenradien, die nur umlaufende Gravuren sind (Patrick 16.11.2026: Rundrohr mit Markierungsring wurde als
    Drehteil erkannt, weil der Ring wie ein zweiter Außendurchmesser aussah): höchstens GRAVUR_TIEFE unter dem
    größten Außenradius, jeder Zylinder dieses Radius höchstens GRAVURRING_BREITE breit, an einem dünnwandigen Rohr
    (Wand unter BUCHSE_WAND × Ø; eine Buchse oder Welle mit Einstich bleibt Drehteil)."""
    if not innen or len(aussen) < 2 or aussen[-1] - innen[-1] >= BUCHSE_WAND * 2 * aussen[-1]:
        return set()
    out = set()
    for r in aussen[:-1]:
        zyl = [e for e in dreh if e["typ"] == "zylinder" and e["konvex"] and round(e["radius"], 2) == r]
        if aussen[-1] - r <= g.GRAVUR_TIEFE + 1e-6 and zyl and \
                all(abs(e["z"][1] - e["z"][0]) <= GRAVURRING_BREITE for e in zyl):
            out.add(r)
    return out


def _ein_rand(e):
    """Ebene ohne Loch (ein Rand): Boden einer Sackbohrung. Die Ring-Stirnfläche eines dickwandigen Rohrs hat zwei
    Ränder und ist bei Da ≈ 1,41 × Di genauso groß wie eine Scheibe mit dem Innendurchmesser (Prüfsammlung Patrick
    20.11.2026: Rohr Ø60,3 × 8,8 als Drehteil „Sackbohrung“)."""
    f = e.get("face")
    if f is None:
        return True
    n, ex = 0, TopExp_Explorer(f, TopAbs_WIRE)
    while ex.More():
        n += 1
        ex.Next()
    return n <= 1


def _bohrung_laenge(dreh, r, d):
    """Länge entlang der Achse d, die die Innenzylinder mit Radius r zusammen abdecken (überlappende Teilflächen
    einmal gezählt)."""
    stuecke = sorted(tuple(sorted(z if _dot(e["achse"][1], d) > 0 else -z for z in e["z"]))
                     for e in dreh if e["typ"] == "zylinder" and not e["konvex"] and abs(e["radius"] - r) < 0.01)
    summe, ende = 0.0, None
    for a, b in stuecke:
        if ende is None or a > ende:
            summe += b - a
            ende = b
        elif b > ende:
            summe += b - ende
            ende = b
    return summe


def _rohr_enden_aufgebohrt(dreh, aussen, innen, d, z0, z1):
    """Langes Rohr, dessen Bohrung durchgeht und das nur an den Enden kurz innen aufgebohrt ist (Supportpaket
    14.12.2026: Rundrohr Ø25 × 4, 1790 mm lang, Enden innen Ø18,63 × 25,4 mm, wurde Drehteil „2 Innendurchmesser“;
    Patrick wählte Rundrohr). Ein Außendurchmesser, Länge über ENDE_SCHLANK × Ø, kleinste Bohrung über SACK × Länge,
    jede größere Bohrung beginnt an einem Ende und ist höchstens ENDE_AUFBOHRUNG × Ø lang."""
    if len(aussen) != 1 or len(innen) < 2:
        return False
    da, laenge = 2 * aussen[0], z1 - z0
    if laenge <= ENDE_SCHLANK * da or _bohrung_laenge(dreh, innen[0], d) < SACK * laenge:
        return False
    tol = 0.1 * da
    for e in dreh:
        if e["typ"] != "zylinder" or e["konvex"] or abs(e["radius"] - innen[0]) < 0.01:
            continue
        a, b = sorted(z if _dot(e["achse"][1], d) > 0 else -z for z in e["z"])
        if b - a > ENDE_AUFBOHRUNG * da or not (a - z0 <= tol or z1 - b <= tol):
            return False
    return True


SICKE_WAND_TOL = 0.15   # mm: Wand im Wulst wie im Rohr (umgeformt, nicht gedreht)
SICKE_BREITE = 2.0      # so breit (× Ø) darf eine Sicke höchstens sein


def rohr_mit_sicke(dreh, aussen, innen, d, z0, z1):
    """Sicken (umlaufende Wülste bzw. Einzüge) an einem dünnwandigen Rohr, Geometrie-Katalog D04, Plan G4/E2: zu
    jedem weiteren Außen-Ø gehört ein Innen-Ø mit derselben Wand (umgeformt, nicht gedreht), das Band ist kurz
    (höchstens SICKE_BREITE × Ø) und liegt nicht am Ende, die Wand ist dünn (unter BUCHSE_WAND × Ø). Ergebnis
    [dict(z, breite, hoehe, _band, _r)] (z = Mitte ab z0, hoehe = Wulst außen + / Einzug −; _band = z von/bis längs
    der Achse, _r = Außen-/Innenradius des Rohrs, für step_geometrie._sicke_glaetten) oder None. Der Laser formt nicht:
    das Rohr bleibt Rohr, die Sicke wird gemeldet (Zusatzarbeit)."""
    if len(aussen) != 2 or len(innen) != 2:
        return None
    wand = [a - i for a, i in zip(aussen, innen)]
    if abs(wand[0] - wand[1]) > SICKE_WAND_TOL or wand[0] >= BUCHSE_WAND * 2 * max(aussen):
        return None
    laenge, da = z1 - z0, 2 * max(aussen)

    def band(r, konvex):
        zs = [sorted(z if _dot(e["achse"][1], d) > 0 else -z for z in e["z"])
              for e in dreh if e["typ"] == "zylinder" and e["konvex"] == konvex and abs(e["radius"] - r) < 0.01]
        return zs
    haupt = max(aussen, key=lambda r: sum(b - a for a, b in band(r, True)))
    neben = [r for r in aussen if r != haupt][0]
    stuecke = band(neben, True)
    if sum(b - a for a, b in band(haupt, True)) < 0.5 * laenge or not stuecke:
        return None
    luecken = []                    # Lücken zwischen den Stücken des Haupt-Ø: dort sitzt die Sicke mit Übergängen
    hb = sorted(band(haupt, True))
    for (_, b0), (a1, _) in zip(hb, hb[1:]):
        luecken.append((b0, a1))
    out = []
    for a, b in stuecke:
        a, b = next(((la, lb) for la, lb in luecken if la - 0.01 <= a and b <= lb + 0.01), (a, b))
        if b - a > SICKE_BREITE * da or a - z0 <= 0.01 * laenge or z1 - b <= 0.01 * laenge:
            return None
        out.append(dict(z=round((a + b) / 2 - z0, 1), breite=round(b - a, 1), hoehe=round(neben - haupt, 2),
                        _band=(a, b), _r=(haupt, haupt - wand[0])))
    return out


def drehteil(fl, t=None, streng=False):
    """Merkmale eines Drehteils (dict) oder None. fl = flaechen(solid), t = bisherige Messung (für das Glatt-Rohr).
    streng: gemessen als Blech, Flachstahl oder Profil (Drehteil nur mit Absatz oder Radius)."""
    gesamt = sum(e["flaeche"] for e in fl)
    if gesamt <= 0:
        return None
    zyl = [e for e in fl if e["typ"] == "zylinder"]
    if not zyl:
        return None
    haupt = max(zyl, key=lambda e: e["flaeche"])
    o, d = haupt["achse"]
    dreh = [e for e in fl if e["typ"] in ("zylinder", "kegel", "torus", "kugel", "rotation") and _koaxial(e, o, d)]
    stirn = [e for e in fl if e["typ"] == "eben" and _parallel(e["normale"], d)]
    anteil = (sum(e["flaeche"] for e in dreh) + sum(e["flaeche"] for e in stirn)) / gesamt
    frei = sum(e["flaeche"] for e in fl if e["typ"] == "frei") / gesamt
    aussen = sorted({round(e["radius"], 2) for e in dreh if e["typ"] == "zylinder" and e["konvex"]})
    innen = sorted({round(e["radius"], 2) for e in dreh if e["typ"] == "zylinder" and not e["konvex"]})
    gew = gewinde(fl, o, d) if frei > FREI_MAX else None
    if gew is not None:     # Gewindeflanken zählen als gedreht; das Gewinde-Ø gilt als Außen- bzw. Innendurchmesser
        anteil += gew["flaeche"] / gesamt
        frei -= gew["flaeche"] / gesamt
        # Zylinder im Gewindeband (Kern, Spitzen der Flanken) sind kein eigener Durchmesser
        if gew["aussen"]:
            aussen = sorted({r for r in aussen if r < gew["r_min"] - GEWINDE_BAND_TOL} | {round(gew["r_max"], 2)})
        else:
            innen = sorted({r for r in innen if r > gew["r_max"] + GEWINDE_BAND_TOL} | {round(gew["r_min"], 2)})
    if not aussen or frei > FREI_MAX:
        return None
    ringe = _gravurringe(dreh, aussen, innen)
    if ringe:       # umlaufende Gravur (Markierungsring) am dünnwandigen Rohr: kein Absatz/Einstich
        aussen = [r for r in aussen if r not in ringe]
    # Lasche/Anbau über den größten Außendurchmesser hinaus (Ring mit Lasche, Flansch mit Ohr): Dreh-Fräs-Teil
    # Eine flache Kontur (nur zwei Stirnebenen, alles andere parallel zur Achse) ist ein Blech (lasern), kein Anbau.
    hoehen = {round(_dot(e["punkt"], d), 1) for e in stirn}
    prisma = len(hoehen) <= 2 and all(
        (e["typ"] == "eben" and _senkrecht(e["normale"], d)) or (e["typ"] == "zylinder" and _parallel(e["achse"][1], d))
        for e in fl if e not in stirn)
    r_anbau = 0.0 if prisma else _radius_max([e for e in fl if e not in dreh], o, d)
    anbau = r_anbau > aussen[-1] + ANBAU_MIN
    if anteil < (DREHFRAES_ANTEIL if anbau else DREH_ANTEIL):
        return None
    absatz = len(aussen) >= 2 or len(innen) >= 2
    if streng and not absatz and not any(e["typ"] == "torus" and _abstand_achse(e["achse"][0], o, d) <= ACHS_TOL
                                         for e in dreh) and not _ring_voll(dreh, stirn, aussen, innen, d) \
            and not _aussenfase(dreh, aussen, o, d):
        return None     # Blech/Flachstahl/Profil: nur mit Absatz oder Radius (eine Fase allein kann eine Senkung sein)
    if sum(e["flaeche"] for e in dreh) + (gew["flaeche"] if gew else 0.0) < 0.4 * gesamt:       # z. B. Scheibe: Stirnflächen groß, aber kein Drehteil?
        # Flansch/Scheibe mit Absatz (zwei Außen- oder Innendurchmesser) oder Anbau ist gedreht, eine glatte Scheibe
        # mit Löchern bleibt Blech bzw. Laserteil
        if not any(e["typ"] in ("kegel", "torus") for e in dreh) and len(aussen) < 2 and len(innen) < 2 \
                and not anbau:
            return None
    # z der Zylinder entlang ihrer eigenen Achsrichtung; zeigt sie entgegen der Hauptachse, Vorzeichen drehen (sonst
    # Länge = doppelter Abstand vom Nullpunkt: Rolle 10 mm lang als 2534 mm, Patrick 07.11.2026, A4 Prüfsammlung)
    zs = [z if _dot(e["achse"][1], d) > 0 else -z for e in dreh if e["typ"] == "zylinder" for z in e["z"]]
    z0, z1 = min(zs), max(zs)
    for e in stirn:
        z = _dot(e["punkt"], d)
        z0, z1 = min(z0, z), max(z1, z)
    laenge = z1 - z0
    merkmale = []
    if anbau and innen and laenge > ANBAU_LAENGE * 2 * aussen[-1] and aussen[-1] - innen[-1] < BUCHSE_WAND * 2 * aussen[-1]:
        # langes dünnwandiges Rohr mit angeschweißtem Blech/Lasche: Rohr mit Anbauteil (step_anbau), kein Drehteil
        if anteil < DREH_ANTEIL:
            return None
        anbau = False
    if not anbau and gew is None and _rohr_enden_aufgebohrt(dreh, aussen, innen, d, z0, z1):
        return None
    if not anbau and gew is None:
        sicken = rohr_mit_sicke(dreh, aussen, innen, d, z0, z1)
        if sicken:
            if t is not None:
                t.sicken = sicken       # Rohr mit Sicke (G4): Rohr bleibt Rohr, step_geometrie meldet die Sicke
                t._sicke_achse = (o, d)
            return None
    if anbau:
        merkmale.append("Lasche/Anbau außerhalb Ø (gefräst)")
    if len(aussen) >= 2:
        merkmale.append(f"{len(aussen)} Außendurchmesser (Absatz/Einstich)")
    if len(innen) >= 2:
        merkmale.append(f"{len(innen)} Innendurchmesser (Innenabsatz)")
    # schräge Ebenen (Gehrung, Schrägschnitt) gibt es an Drehteilen nicht: ein Laserteil (Rohr mit Schrägschnitt)
    rest = [e for e in fl if e not in dreh and e not in stirn]
    if any(e["typ"] == "eben" and not _senkrecht(e["normale"], d) for e in rest):
        return None
    # Sackbohrung: die Bohrung (alle Innenzylinder gleichen Radius zusammen) deckt nicht die Länge ab. Einzelne
    # Teilflächen zählen nicht: ein Rohr mit Sattel-/Schrägschnitt hat oft neben der durchgehenden Bohrung einen kurzen
    # Splitter derselben Bohrung (Supportpaket 01.12.2026: Rundrohr 101,6 × 2,11 mit Sattelschnitt als Drehteil
    # „Sackbohrung“, Innenflächen 299,13 und 4,36 mm lang)
    # Nur am dünnwandigen Rohr (Wand unter BUCHSE_WAND × Ø): ein Bolzen mit Längsbohrung, die eine Querbohrung teilt,
    # bleibt Drehteil (Supportpaket 20.11.2026, Gelenkbolzen Ø30 mit Bohrung Ø5)
    duenn = bool(innen) and aussen[-1] - innen[0] < BUCHSE_WAND * 2 * aussen[-1]
    sack = [e for e in dreh if e["typ"] == "zylinder" and not e["konvex"]
            and (_bohrung_laenge(dreh, e["radius"], d) if duenn else abs(e["z"][1] - e["z"][0])) < SACK * laenge]
    if innen and not sack and any(abs(e["flaeche"] - math.pi * innen[0] ** 2) <= BODEN_TOL * math.pi * innen[0] ** 2
                                  and _ein_rand(e) for e in stirn):
        # Bohrung mit ebenem Boden (Kreisscheibe so groß wie die Bohrung): einseitig geschlossene Hülse, kein Rohr
        # (Dach roof.stp Ø19 × 97, A4 Prüfsammlung 07.11.2026)
        sack = [e for e in dreh if e["typ"] == "zylinder" and not e["konvex"]]
    if innen and len(innen) == 1 and sack:
        merkmale.append("Sackbohrung")
    if any(e["typ"] == "kegel" for e in dreh):
        merkmale.append("Fase/Kegel")
    if any(e["typ"] in ("torus", "kugel") for e in dreh):
        merkmale.append("Radius")
    if any(e["typ"] == "rotation" for e in dreh):
        merkmale.append("Drehkontur")
    if any(e["typ"] == "kugel" for e in rest):
        # Kugelflächen neben der Achse (Senkungen/Fließlöcher sind Kegel bzw. Tori und bleiben am Rohr): Kalotten (Käfigring mit Kugelsitzen, 0003-400-001, A4
        # Prüfsammlung 07.11.2026) – gefräst, kein Rohrabschnitt
        merkmale.append("Kalotten/Taschen (gefräst)")
    if gew is not None:
        merkmale.append(f"{'Außen' if gew['aussen'] else 'Innen'}gewinde Ø{_mm(2 * gew['r_max'])} modelliert")
        if gew["aussen"] and innen and abs(innen[-1] - gew["r_min"]) <= GEWINDE_AUSSEN_TOL:
            # nur die Gewindegänge als eigener Körper (Kern der Schraube/Stange ist ein anderer Körper)
            merkmale.append("nur Gewindegänge")
    zusatz = []
    bohr_rest = [e for e in rest if e["typ"] == "zylinder" and not e["konvex"]]
    if any(not _parallel(e["achse"][1], d) for e in bohr_rest):
        zusatz.append("Querbohrung")
    if any(_parallel(e["achse"][1], d) for e in bohr_rest):
        zusatz.append("Bohrungen axial/Lochkreis")
    if any(e["typ"] == "eben" and _senkrecht(e["normale"], d) for e in rest):
        zusatz.append("Schlüsselfläche/Abflachung")
    if gew is None and any(e["typ"] == "frei" for e in rest):
        zusatz.append("Gewinde/Freiform")
    nur_abmessung = False
    if innen and len(aussen) == 1 and len(innen) == 1 and set(merkmale) <= {"Fase/Kegel", "Radius"}:
        # Rohr mit Fase/Radius am Ende (z. B. entgratet, angefast) bleibt Rohrlaserteil, außer es ist eine Buchse
        da, di = 2 * aussen[-1], 2 * innen[0]
        if not ((da - di) / 2 >= BUCHSE_WAND * da and laenge <= GEDRUNGEN * da):
            return None
    if not merkmale:
        # glatt: Rundstahl bleibt Vollmaterial; glattes Rohr nur als Buchse (kurz und dickwandig) verdächtig
        if not innen:
            return None
        da, di = 2 * aussen[-1], 2 * innen[0]
        wand = (da - di) / 2
        if not (wand >= BUCHSE_WAND * da and laenge <= GEDRUNGEN * da):
            return None
        merkmale.append(f"kurzes dickwandiges Rohr Ø{_mm(da)} × {_mm(wand)} (Buchse?)")
        nur_abmessung = True
    return dict(art=DREHTEIL, durchmesser=round(2 * aussen[-1], 2), laenge=round(laenge, 2),
                innen=round(2 * innen[0], 2) if innen else 0.0,
                durchmesser_liste=[round(2 * r, 2) for r in aussen], merkmale=merkmale, zusatz=zusatz,
                nur_abmessung=nur_abmessung, achse=list(d), kennwerte=_kennwerte_dreh(fl, dreh, stirn, rest, d,
                                                                         2 * r_anbau if anbau else None))


def rundteil(fl):
    """Hüllmaße eines runden Körpers ohne die Regeln von drehteil (glatter Rundstahl, glatte Scheibe und dünnes Rohr
    sind dort kein Drehteil): für sicher erkannte Normteile, die nicht gemessen werden (Scheibe DIN 125, Lagerring;
    Patrick 01.12.2026). Maße aus den Zylinderflächen, also unabhängig von der Lage im Raum. None, wenn der Körper
    nicht rund ist."""
    gesamt = sum(e["flaeche"] for e in fl)
    zyl = [e for e in fl if e["typ"] == "zylinder"]
    if gesamt <= 0 or not zyl:
        return None
    o, d = max(zyl, key=lambda e: e["flaeche"])["achse"]
    dreh = [e for e in fl if e["typ"] in ("zylinder", "kegel", "torus", "kugel", "rotation") and _koaxial(e, o, d)]
    stirn = [e for e in fl if e["typ"] == "eben" and _parallel(e["normale"], d)]
    aussen = sorted({round(e["radius"], 2) for e in dreh if e["typ"] == "zylinder" and e["konvex"]})
    innen = sorted({round(e["radius"], 2) for e in dreh if e["typ"] == "zylinder" and not e["konvex"]})
    if not aussen or (sum(e["flaeche"] for e in dreh) + sum(e["flaeche"] for e in stirn)) / gesamt < DREH_ANTEIL:
        return None
    zs = [z if _dot(e["achse"][1], d) > 0 else -z for e in dreh if e["typ"] == "zylinder" for z in e["z"]]
    zs += [_dot(e["punkt"], d) for e in stirn]
    rest = [e for e in fl if e not in dreh and e not in stirn]
    return dict(art=DREHTEIL, durchmesser=round(2 * aussen[-1], 2), laenge=round(max(zs) - min(zs), 2),
                innen=round(2 * innen[0], 2) if innen else 0.0,
                durchmesser_liste=[round(2 * r, 2) for r in aussen], merkmale=["rund"], zusatz=[],
                nur_abmessung=True, achse=list(d), kennwerte=_kennwerte_dreh(fl, dreh, stirn, rest, d))


def _zylinder_gruppen(flaechen_):
    """Zylinderflächen gleicher Achse, gleichen Radius und gleicher Lage zusammen (eine Bohrung besteht im STEP oft
    aus zwei Halbschalen): je Gruppe dict(radius, z0, z1, flaeche)."""
    gruppen = {}
    for e in flaechen_:
        o, d = e["achse"]
        vz = 1
        if max(d, key=abs) < 0:         # Richtung eindeutig machen (z entlang der Achse dreht dann das Vorzeichen)
            d, vz = (-d[0], -d[1], -d[2]), -1
        t = _dot(o, d)
        p = (o[0] - t * d[0], o[1] - t * d[1], o[2] - t * d[2])
        z0, z1 = sorted(vz * z for z in e["z"])
        schl = (round(e["radius"], 1), tuple(round(x, 2) for x in d), tuple(round(x, 1) for x in p),
                round(z0, 1), round(z1, 1))
        x = gruppen.setdefault(schl, dict(radius=e["radius"], z0=z0, z1=z1, flaeche=0.0))
        x["flaeche"] += e["flaeche"]
    return list(gruppen.values())


def _abschnitte(gruppen):
    """Zylindergruppen als Abschnitte [{d, l, z}] (Durchmesser, Länge, Mitte entlang der eigenen Achse), z aufsteigend."""
    out = [dict(d=round(2 * x["radius"], 2), l=round(x["z1"] - x["z0"], 2), z=round((x["z0"] + x["z1"]) / 2, 2))
           for x in gruppen]
    return sorted(out, key=lambda x: x["z"])


def _cm2(x):
    return round(x / 100, 2)


def _kennwerte_dreh(fl, dreh, stirn, rest, d, anbau_d=None):
    """Kennwerte für den Richtpreis (drehfraes_preis): Abschnitte außen/innen, Einstiche, Fasen, Radien,
    Stirnflächen, Querbohrungen (axial = parallel zur Drehachse, z. B. Lochkreis), Schlüsselflächen, Durchmesser über
    eine Lasche/einen Anbau (anbau_d) und Flächen [cm²]."""
    aussen = _abschnitte(_zylinder_gruppen([e for e in dreh if e["typ"] == "zylinder" and e["konvex"]]))
    innen = _abschnitte(_zylinder_gruppen([e for e in dreh if e["typ"] == "zylinder" and not e["konvex"]]))
    einstiche = sum(1 for i in range(1, len(aussen) - 1)
                    if aussen[i]["d"] < aussen[i - 1]["d"] - 0.1 and aussen[i]["d"] < aussen[i + 1]["d"] - 0.1)
    bohr = [e for e in rest if e["typ"] == "zylinder" and not e["konvex"]]
    quer = [dict(a, axial=True) for a in _abschnitte(_zylinder_gruppen([e for e in bohr if _parallel(e["achse"][1], d)]))]
    quer += _abschnitte(_zylinder_gruppen([e for e in bohr if not _parallel(e["achse"][1], d)]))
    schluessel = [e for e in rest if e["typ"] == "eben" and _senkrecht(e["normale"], d)]
    wand = None                     # dünnste Wand zwischen Außen- und Innendurchmesser (Machbarkeit)
    for a in aussen:
        for b in innen:
            if abs(a["z"] - b["z"]) < (a["l"] + b["l"]) / 2 - 0.01:
                w = (a["d"] - b["d"]) / 2
                wand = w if wand is None else min(wand, w)
    return dict(aussen=aussen, innen=innen, einstiche=einstiche, wand_min=round(wand, 2) if wand is not None else None,
                fasen=sum(1 for e in dreh if e["typ"] == "kegel"),
                radien=sum(1 for e in dreh if e["typ"] in ("torus", "kugel")),
                konturen=sum(1 for e in dreh if e["typ"] == "rotation"),
                stirn=len(stirn), stirn_flaeche=_cm2(sum(e["flaeche"] for e in stirn)),
                dreh_flaeche=_cm2(sum(e["flaeche"] for e in dreh)),
                querbohrungen=quer, schluessel=len(schluessel), anbau_d=round(anbau_d, 2) if anbau_d else None,
                schluessel_flaeche=_cm2(sum(e["flaeche"] for e in schluessel)),
                frei_flaeche=_cm2(sum(e["flaeche"] for e in rest if e["typ"] == "frei")),
                flaeche=_cm2(sum(e["flaeche"] for e in fl)))


def _kennwerte_fraes(fl, richtungen, stufen):
    """Kennwerte eines Frästeils für den Richtpreis: Ebenen, Bohrungen (ganze Zylinder) mit Ø und Tiefe,
    Innenradien (Teilzylinder, z. B. Taschenecken), Außenradien, Fasen/Senkungen, Bearbeitungsrichtungen, Stufen
    und Flächen [cm²]."""
    eben = [e for e in fl if e["typ"] == "eben"]
    bohr, ecken = [], []
    for x in _zylinder_gruppen([e for e in fl if e["typ"] == "zylinder" and not e["konvex"]]):
        voll = 2 * math.pi * x["radius"] * (x["z1"] - x["z0"])
        (bohr if voll > 0 and x["flaeche"] >= BOHR_VOLL * voll else ecken).append(x)
    tiefe = 0.0                     # tiefste Tasche/Absatz bis zur Außenfläche auf der offenen Seite (Machbarkeit)
    for r in richtungen:
        ebenen = []                 # (Höhe entlang r, Seite: +1 = Fläche zeigt nach +r)
        for e in eben:
            if _parallel(e["normale"], r):
                sg = 1 if _dot(e["normale"], r) > 0 else -1
                if e["face"].Orientation() == TopAbs_REVERSED:
                    sg = -sg
                ebenen.append((_dot(e["punkt"], r), sg))
        if len(ebenen) < 3:
            continue
        h0, h1 = min(h for h, _ in ebenen), max(h for h, _ in ebenen)
        for h, sg in ebenen:
            if h0 + 0.01 < h < h1 - 0.01:
                # Boden einer Tasche: zur offenen Seite hin liegt keine Gegenfläche (sonst ist es eine Wand/Breite)
                gegen = any(sg2 == -sg and (h2 - h) * sg > 0.01 for h2, sg2 in ebenen if h0 + 0.01 < h2 < h1 - 0.01)
                if not gegen:
                    tiefe = max(tiefe, (h1 - h) if sg > 0 else (h - h0))
    return dict(ebenen=len(eben), eben_flaeche=_cm2(sum(e["flaeche"] for e in eben)),
                bohrungen=_abschnitte(bohr), innenradien=len(ecken),
                innenradius_min=round(min(x["radius"] for x in ecken), 2) if ecken else None,
                taschentiefe=round(tiefe, 2),
                radien=sum(1 for e in fl if e["typ"] in ("torus", "kugel") or (e["typ"] == "zylinder" and e["konvex"])),
                fasen=sum(1 for e in fl if e["typ"] == "kegel"),
                richtungen=len(richtungen), stufen=stufen,
                kontur_flaeche=_cm2(sum(e["flaeche"] for e in fl) - sum(x["flaeche"] for x in bohr)),
                flaeche=_cm2(sum(e["flaeche"] for e in fl)))


def _mm(x):
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _bohr_richtungen(fl):
    """Richtungen der Bohrungen (ganze Zylinder innen, keine Hohlkehlen/Taschenecken), je Richtung einmal."""
    innen = [e for e in fl if e["typ"] == "zylinder" and not e["konvex"]]
    out = []
    for e in innen:
        o, d = e["achse"]
        z = sorted(e["z"])
        gruppe = [x for x in innen if abs(x["radius"] - e["radius"]) < 0.05 and _koaxial(x, o, d)
                  and abs(sorted(x["z"])[0] - z[0]) < 0.1]
        voll = 2 * math.pi * e["radius"] * (z[1] - z[0])
        if voll > 0 and sum(x["flaeche"] for x in gruppe) >= BOHR_VOLL * voll and not any(_parallel(d, r) for r in out):
            out.append(d)
    return out


def _block_mit_bohrung(fl):
    """Als Quadrat-/Rechteckrohr gemessen, aber innen nur Bohrungen und keine Innenwände (höchstens 6 größere Ebenen;
    kleine Reste wie flache Bohrungsgründe zählen nicht): ein gebohrter Block (Verteilerblock), kein Rohr."""
    gesamt = sum(e["flaeche"] for e in fl)
    gross = sum(1 for e in fl if e["typ"] == "eben" and e["flaeche"] >= 0.03 * gesamt)
    return gross <= 6 and bool(_bohr_richtungen(fl))


def fraesteil(fl, t, huelle, form=None, achse=None):
    """Merkmale eines Frästeils (dict) oder None. huelle = drei Hüllmaße (beliebige Lage, sortiert groß -> klein);
    form = Profilform, als die das Teil gilt (sonst die der Messung t), achse = Profilachse der Messung (offenes Profil:
    Absatz/Tasche nur entlang der Achse)."""
    if t is not None and form is None and (t.kammern or t.profilform in ("Rundrohr", "Rundstahl", "Quadratrohr", "Rechteckrohr",
                                                         "Blech", "Blech gekantet")):
        return None
    if form is None:
        form = t.profilform if t is not None else ""
    gesamt = sum(e["flaeche"] for e in fl)
    if gesamt <= 0 or len(huelle) != 3:
        return None
    eben = [e for e in fl if e["typ"] == "eben"]
    if sum(e["flaeche"] for e in eben) < FRAES_EBEN * gesamt:
        return None
    if sum(e["flaeche"] for e in fl if e["typ"] in ("frei", "rotation")) > FREI_MAX * gesamt:
        return None
    la, lb, lc = huelle
    if lb <= 0 or la > GEDRUNGEN * lb + 1e-6 or lc < 3.0:
        return None
    merkmale, nur_abmessung = [], False
    richtungen, stufen = _richtungen(e["normale"] for e in eben), 0
    if form in FORMEN_FRAES_VOLL:
        mehrseitig = len(_bohr_richtungen(fl)) >= 2
        if len(eben) <= 6 and not mehrseitig:
            return None             # Quader (auch mit Bohrungen von einer Seite): Vollmaterial gesägt bzw. Blech
        if mehrseitig:
            merkmale.append("Bohrungen aus mehreren Richtungen")
        for r in richtungen:
            hoehen = {round(_dot(e["punkt"], r) * (1 if _dot(e["normale"], r) > 0 else -1), 1)
                      for e in eben if _parallel(e["normale"], r)}
            stufen += max(0, len({abs(h) for h in hoehen}) - 2)
        if stufen:
            merkmale.append("Absatz/Tasche")
        if len(richtungen) > 3:
            merkmale.append("Fase/Schräge")
        if not merkmale:
            merkmale.append("Kontur gefräst")
    elif form in FORMEN_FRAES_OFFEN:
        if t.normprofil:
            return None
        klein = min(t.abm_a, t.abm_b) if t.abm_b else t.abm_a
        wand = max(t.wandstaerke, t.flanschdicke or 0.0, t.stegdicke or 0.0)
        if klein <= 0 or wand < WAND_DICK * klein:
            return None
        stufe = False
        if achse and len(achse) == 3:
            # Ebenen quer zur Profilachse auf mehr als zwei Höhen: Querschnitt ändert sich (Tasche, Absatz)
            hoehen = {round(abs(_dot(e["punkt"], achse)), 1) for e in eben if _parallel(e["normale"], achse)}
            stufe = len(hoehen) > 2
        if stufe:
            merkmale.append("Absatz/Tasche")
        else:
            merkmale.append(f"{form} ohne Normmaß mit dicker Wand {_mm(wand)} mm (aus dem Vollen?)")
            nur_abmessung = True
    else:
        return None
    kw = _kennwerte_fraes(fl, richtungen, stufen)
    # nur echte Bohrungen (ganze Innenzylinder), keine Biegeradien oder Taschenecken (Patrick 04.11.2026)
    return dict(art=FRAESTEIL, laenge=round(la, 2), breite=round(lb, 2), hoehe=round(lc, 2), merkmale=merkmale,
                zusatz=["Bohrungen"] if kw["bohrungen"] else [], nur_abmessung=nur_abmessung, kennwerte=kw)


VON_HAND = "von Hand gewählt"
# Von einer Regel gewählter Hüllquader-Frästeil (A-2026-007 B11): das Kennzeichen bleibt, nur nicht „von Hand“
NAEHERUNG = "nicht erkannt, Maße aus dem Hüllquader"


def fraesteil_von_hand(fl, huelle):
    """Frästeil ohne Erkennung (Art von Hand umgestellt, Patrick 04.11.2026): Maße aus dem Hüllquader, Kennwerte für
    den Richtpreis wie beim erkannten Frästeil, Merkmal „von Hand gewählt“."""
    if len(huelle) != 3 or not fl:
        return None
    richtungen = _richtungen(e["normale"] for e in fl if e["typ"] == "eben")
    kw = _kennwerte_fraes(fl, richtungen, 0)
    la, lb, lc = huelle
    return dict(art=FRAESTEIL, laenge=round(la, 2), breite=round(lb, 2), hoehe=round(lc, 2), merkmale=[VON_HAND],
                zusatz=["Bohrungen"] if kw["bohrungen"] else [], nur_abmessung=True, kennwerte=kw)


def _huelle_ebenen(solid, fl):
    """Hüllmaße (groß -> klein) in den Richtungen der größten Ebenen (prismatische Frästeile in beliebiger Lage),
    None ohne zwei senkrechte Ebenenrichtungen."""
    flaeche, ri = {}, _Richtungen()
    for e in fl:
        if e["typ"] != "eben":
            continue
        r = ri.erste(e["normale"])
        if r is None:
            r = e["normale"]
            if r not in flaeche:
                ri.dazu(r)
        flaeche[r] = flaeche.get(r, 0.0) + e["flaeche"]
    richt = sorted(flaeche, key=flaeche.get, reverse=True)
    if not richt:
        return None
    a = richt[0]
    b = next((r for r in richt[1:] if _senkrecht(r, a)), None)
    if b is None:
        return None
    c = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    try:
        from OCP.BRep import BRep_Tool
        from OCP.TopAbs import TopAbs_VERTEX
        pkt = []
        ex = TopExp_Explorer(solid, TopAbs_VERTEX)
        while ex.More():
            pkt.append(_v(BRep_Tool.Pnt_s(TopoDS.Vertex(ex.Current()))))
            ex.Next()
        # Zylinder/Radien ohne Eckpunkte am Rand: Mantel-Punkte der Rundflächen mitnehmen
        for e in fl:
            if e["typ"] != "eben":
                s = BRepAdaptor_Surface(e["face"])
                for u in (0.0, 0.25, 0.5, 0.75, 1.0):
                    for v in (0.0, 0.5, 1.0):
                        uu = s.FirstUParameter() + u * (s.LastUParameter() - s.FirstUParameter())
                        vv = s.FirstVParameter() + v * (s.LastVParameter() - s.FirstVParameter())
                        pkt.append(_v(s.Value(uu, vv)))
    except Exception:
        return None
    if not pkt:
        return None
    m = [max(_dot(p, r) for p in pkt) - min(_dot(p, r) for p in pkt) for r in (a, b, c)]
    return sorted(m, reverse=True)


def _huelle(solid):
    """Hüllmaße (groß -> klein) im kleinsten umschreibenden Quader (Bnd_OBB), sonst achsparallel."""
    try:
        from OCP.BRepBndLib import BRepBndLib
        from OCP.Bnd import Bnd_OBB
        obb = Bnd_OBB()
        BRepBndLib.AddOBB_s(solid, obb, True, True, False)
        return sorted((2 * obb.XHSize(), 2 * obb.YHSize(), 2 * obb.ZHSize()), reverse=True)
    except Exception:  # Rückfall: Hüllquader in Dateilage
        x0, y0, z0, x1, y1, z1 = g._bbox(solid) if hasattr(g, "_bbox") else (0, 0, 0, 0, 0, 0)
        return sorted((x1 - x0, y1 - y0, z1 - z0), reverse=True)


def pruefen(solid, t, datei="", koerper=1, erzwingen=False):
    """Dreh- oder Frästeil? Dann ein neues Teil (bauteiltyp/profilform Drehteil bzw. Frästeil, drehfraes = Merkmale),
    sonst t unverändert. Biegerohre, Knickrahmen und Bleche prüft sie nicht. Die Messung t bleibt unverändert (auch
    ihre alternative): welche Art gilt, entscheidet step_arten.entscheiden (Patrick 04.11.2026).
    erzwingen: das Teil als Dreh- bzw. Frästeil messen, auch wenn es nicht so erkannt wird (Art von Hand wählbar):
    erst Drehteil, dann Frästeil, sonst Frästeil nach dem Hüllquader (Merkmal „von Hand gewählt“)."""
    if t is not None and (t.biegerohr or t.knick_schenkel) and not erzwingen:
        return t
    form = t.profilform if t is not None else ""
    blech = t is not None and (t.bauteiltyp == "Blech" or form == "Blech")
    block = None
    if erzwingen:
        fl = flaechen(solid)
    else:
        if t is not None and (t.bauteiltyp == "Blech gekantet" or form == "Blech gekantet"):
            return t
        if form in ("Quadratrohr", "Rechteckrohr") and t is not None:
            fl = flaechen(solid)
            if not _block_mit_bohrung(fl):
                return t
            block = "Vierkantstahl"     # gebohrter Block (Verteilerblock): als Vollmaterial prüfen
        elif not blech and form not in FORMEN_DREH + FORMEN_FRAES_VOLL + FORMEN_FRAES_OFFEN:
            return t
        else:
            fl = flaechen(solid)
    if blech and not erzwingen and t is not None and min(t.wandstaerke or 0.0, *(_huelle(solid) or [0.0])) >= BLOCK_DICKE \
            and len(_bohr_richtungen(fl)) >= 2:
        block = "Vierkantstahl"     # dicke Platte mit Querbohrungen: lasern geht nicht, Frästeil
    # Drehteil für jede Form (eine Rolle kann als Flachstahl/Blech, ein Flansch als T-Profil gemessen sein)
    info = drehteil(fl, t, streng=form not in FORMEN_DREH and not erzwingen) if block is None else None
    if info is None and (not blech or erzwingen or block):
        try:
            info = fraesteil(fl, t, _huelle_ebenen(solid, fl) or _huelle(solid), block,
                             achse=getattr(t, "achse_global", None))
        except Exception:  # erzwungen: dann nach dem Hüllquader
            if not erzwingen:
                raise
            info = None
    if info is None and erzwingen and t is not None and form in ("Rundrohr", "Rundstahl") and t.abm_a > 0:
        innen = max(0.0, t.abm_a - 2 * t.wandstaerke) if form == "Rundrohr" else 0.0
        info = dict(art=DREHTEIL, durchmesser=round(t.abm_a, 2), innen=round(innen, 2), laenge=round(t.laenge, 2),
                    durchmesser_liste=[round(t.abm_a, 2)], merkmale=[VON_HAND], zusatz=[], nur_abmessung=True,
                    kennwerte=None)
    if info is None and erzwingen:
        info = fraesteil_von_hand(fl, _huelle_ebenen(solid, fl) or _huelle(solid))
    if info is None:
        return t
    if info["art"] == DREHTEIL and info["nur_abmessung"] and form != "Rundrohr" and not erzwingen:
        return t                    # Buchsen-Verdacht nur bei gemessenen Rundrohren
    if erzwingen and VON_HAND not in info["merkmale"]:
        info["merkmale"] = list(info["merkmale"]) + [VON_HAND]
    v = g._volumen(solid)
    n = g.Teil(datei=datei, koerper=koerper)
    n.bauteiltyp = n.profilform = info["art"]
    if info["art"] == DREHTEIL:
        n.abm_a, n.abm_b, n.laenge = info["durchmesser"], info.get("innen") or 0.0, info["laenge"]
    else:
        n.abm_a, n.abm_b, n.laenge = info["breite"], info["hoehe"], info["laenge"]
    n.volumen = v
    info["volumen"] = round(v, 1)
    info["fingerabdruck"] = fingerabdruck(info, fl)
    n.drehfraes = info
    if t is not None:
        for name in ("einheit", "meldungen", "bauteil", "pfad", "knoten", "koerperart", "gueltig", "oberflaeche",
                     "n_flaechen", "n_kanten", "huelle", "achse_global", "ende_a_global", "x_global", "netz",
                     "struktur", "naehte", "ohne_naht"):
            if hasattr(t, name):
                setattr(n, name, getattr(t, name))
    unsicher = info["nur_abmessung"]
    n.sicherheit.update(profil="unsicher" if unsicher else "sicher", laenge="sicher", wandstaerke="sicher",
                        konturen="nicht ausgewertet")
    info["text"] = f"{info['art']} ({', '.join(info['merkmale'] + info['zusatz'])})"
    if unsicher and not erzwingen:  # nur dann „prüfen“ (Hinweis): das Programm stellt es zurück, wenn das Profil bekannt ist
        n.hinweise.append(f"{info['text']}: als Zukaufteil erkannt – prüfen, ob es gelasert wird")
    return n


def fingerabdruck(info, fl):
    """Geometrie-Kennung für Wiederholteile (gerundete Kennwerte): Art, Maße, Volumen, Flächenzahl je Typ."""
    zaehler = {}
    for e in fl:
        zaehler[e["typ"]] = zaehler.get(e["typ"], 0) + 1
    masse = ([info["durchmesser"], info.get("innen") or 0, info["laenge"]] if info["art"] == DREHTEIL else
             [info["laenge"], info["breite"], info["hoehe"]])
    return "|".join([info["art"][0]] + [f"{x:.0f}" for x in masse] + [f"{info['volumen'] / 1000:.0f}"]
                    + [f"{k}{zaehler[k]}" for k in sorted(zaehler)])


# ---------------------------------------------------------------- Normteile (A4 Prüfsammlung, Patrick 07.11.2026)
# Kugeln und Schrauben/Gewindestangen mit Sechskant (Kopf, Muttern) sind Normteile zum Zukaufen, keine Rundstähle
# oder Rundrohre. Ein Sechskant: sechs gleich große Ebenen parallel zur Achse im gleichen Abstand, je 60° gedreht.
NORMTEIL_FLAECHEN_MAX = 120     # mehr Flächen: keine Prüfung (Tempo)
SECHSKANT_TOL = 0.02            # Flächen und Abstände eines Sechskants gleich auf 2 %


def sechskante(fl, o, d):
    """Sechskante um die Achse (o, d): Liste je Sechskant dict(schluessel=Schlüsselweite, flaechen=[...]) und die
    übrigen Ebenen parallel zur Achse (die zu keinem Sechskant gehören)."""
    seit = [e for e in fl if e["typ"] == "eben" and _senkrecht(e["normale"], d)]
    frei, kante = list(seit), []
    while frei:
        a = frei[0]
        s = abs(_dot(_sub(a["punkt"], o), a["normale"]))     # Abstand der Ebene von der Achse
        gl = [e for e in frei if abs(e["flaeche"] - a["flaeche"]) <= SECHSKANT_TOL * a["flaeche"]
              and abs(abs(_dot(_sub(e["punkt"], o), e["normale"])) - s) <= SECHSKANT_TOL * max(s, 1e-6)]
        k = len(gl) // 6        # gleiche Sechskante (zwei gleiche Muttern) haben gleiche Flächen und Abstände
        if k and len(gl) == 6 * k and s > 0:
            def aussen(e):      # Normale nach außen (manche CAD-Dateien drehen Flächen um, Mutter ISO 4032 12.11.2026)
                return e["normale"] if _dot(_sub(e["punkt"], o), e["normale"]) >= 0 else \
                    tuple(-x for x in e["normale"])
            na = aussen(a)
            winkel = sorted(round(math.degrees(math.acos(max(-1.0, min(1.0, _dot(na, aussen(e)))))))
                            for e in gl)
            if winkel == sorted([0] * k + [60] * 2 * k + [120] * 2 * k + [180] * k):
                kante += [dict(schluessel=round(2 * s, 2), flaechen=gl)] * k
                frei = [e for e in frei if e not in gl]
                continue
        frei.remove(a)
    rest = [e for e in seit if not any(e in k["flaechen"] for k in kante)]
    return kante, rest


def normteil(fl):
    """Normteil (dict(art, text, durchmesser, laenge)) oder None: Kugel (nur Kugelflächen) bzw. Schraube/Gewindestange
    mit Sechskant (Hauptzylinder, ein oder mehrere Sechskante auf seiner Achse, keine weiteren seitlichen Ebenen)."""
    if not fl or len(fl) > NORMTEIL_FLAECHEN_MAX:
        return None
    if all(e["typ"] == "kugel" for e in fl):
        from OCP.BRepAdaptor import BRepAdaptor_Surface as _S
        r = max(_S(e["face"]).Sphere().Radius() for e in fl)
        return dict(art="Kugel", text=f"Normteil: Kugel Ø{_mm(2 * r)}", durchmesser=round(2 * r, 2),
                    laenge=round(2 * r, 2))
    zyl = [e for e in fl if e["typ"] == "zylinder" and e["konvex"]]
    m = _mutter(fl)         # auch mit kleinen Außenzylindern an den Fasen (Mutter ISO 4032, 12.11.2026)
    if m is not None or not zyl:
        return m
    haupt = max(zyl, key=lambda e: e["flaeche"])
    o, d = haupt["achse"]
    kante, rest = sechskante(fl, o, d)
    if not kante or rest:
        return None
    zs = [z if _dot(e["achse"][1], d) > 0 else -z for e in fl if e["typ"] == "zylinder" and _koaxial(e, o, d)
          for z in e["z"]]
    stirn = [_dot(e["punkt"], d) for e in fl if e["typ"] == "eben" and _parallel(e["normale"], d)]
    laenge = max(zs + stirn) - min(zs + stirn)
    sw = ", ".join(f"SW {_mm(k['schluessel'])}" for k in kante)
    art = "Schraube/Gewindestange mit Mutter" if len(kante) > 1 else "Schraube/Mutter mit Sechskant"
    return dict(art=art, text=f"Normteil: {art} Ø{_mm(2 * haupt['radius'])} ({sw})",
                durchmesser=round(2 * haupt["radius"], 2), laenge=round(laenge, 2))


MUTTER_HOEHE_MAX = 1.5      # Mutter: Höhe höchstens so viel × Schlüsselweite (länger: Sechskantrohr/-stange)


def _mutter(fl):
    """Mutter (N3, Patrick 07.11.2026: die abgetrennte Mutter wird Normteil): ein Sechskant um eine Bohrung, keine
    Außenzylinder und keine weiteren seitlichen Ebenen, Höhe höchstens MUTTER_HOEHE_MAX × SW. Sonst None."""
    innen = [e for e in fl if e["typ"] == "zylinder" and not e["konvex"]]
    if not innen:
        return None
    bohrung = max(innen, key=lambda e: e["flaeche"])
    o, d = bohrung["achse"]
    kante, rest = sechskante(fl, o, d)
    if len(kante) != 1 or rest:
        return None
    sw = kante[0]["schluessel"]
    stirn = [_dot(e["punkt"], d) for e in fl if e["typ"] == "eben" and _parallel(e["normale"], d)]
    if len(stirn) < 2:
        return None
    hoehe = max(stirn) - min(stirn)
    if not 0 < hoehe <= MUTTER_HOEHE_MAX * sw:
        return None
    return dict(art="Mutter", text=f"Normteil: Mutter SW {_mm(sw)} (Bohrung Ø{_mm(2 * bohrung['radius'])})",
                durchmesser=round(2 * sw / math.sqrt(3), 2), laenge=round(hoehe, 2))


def normteil_teil(solid, datei="", koerper=1):
    """Ein Normteil als Teil (Art Drehteil = Zukaufteil, Merkmal Normteil) oder None."""
    fl = flaechen(solid)
    info = normteil(fl)
    if info is None:
        return None
    n = g.Teil(datei=datei, koerper=koerper)
    n.bauteiltyp = n.profilform = DREHTEIL
    n.abm_a, n.abm_b, n.laenge = info["durchmesser"], 0.0, info["laenge"]
    n.volumen = g._volumen(solid)
    d = dict(art=DREHTEIL, durchmesser=info["durchmesser"], innen=0.0, laenge=info["laenge"],
             durchmesser_liste=[info["durchmesser"]], merkmale=[info["text"]], zusatz=[], nur_abmessung=False,
             kennwerte=None, normteil=info["art"], volumen=round(n.volumen, 1))
    d["fingerabdruck"] = fingerabdruck(d, fl)
    d["text"] = info["text"]
    n.drehfraes = d
    n.sicherheit.update(profil="sicher", laenge="sicher", wandstaerke="sicher", konturen="nicht ausgewertet")
    n.hinweise.append(f"{info['text']} – als Zukaufteil")
    return n
