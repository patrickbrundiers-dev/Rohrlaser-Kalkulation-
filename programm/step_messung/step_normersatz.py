"""Gewindestangen ohne Heilung als Normteil-Zylinder lesen (Algorithmus 3.0, „Normteile vor der Heilung erkennen“,
Patrick 16.12.2026: Karte „Normteil ohne Heilung“).

Befund an der Baugruppe 0003-400-001 (29,5 MB, 870 Körper): Das erste Einlesen dauerte 630 s, davon rund 600 s für die
zwei Gewindestangen „Esparrago“. Ihr Gewinde ist als Freiformfläche mit über 20.000 Stützpunkten modelliert, die Datei
enthält keine Flächenkurven, und OpenCascade muss jede Kante auf diese Flächen projizieren (ShapeFix_Edge::FixAddPCurve).
Ohne die zwei Stangen liest dieselbe Datei in 20 s. Die Heilung lässt sich in OpenCascade nicht je Teil abschalten.

Deshalb wird die STEP-Datei vor dem Lesen angesehen: Ein Volumenkörper wird durch einen glatten Zylinder ersetzt, wenn

- das Bauteil laut Name eine Gewindestange ist (zukaufteile: Begriff oder Norm der Kategorie Gewindestange, z. B.
  „Gewindestange“, „threaded rod“, „Esparrago“, DIN 975/976),
- der Körper Freiformflächen mit mindestens ERSATZ_AB_PUNKTE Stützpunkten hat (nur dann ist das Heilen teuer),
- er eine Zylinderachse hat und alle seine Eckpunkte höchstens im Außenradius um diese Achse liegen,
- die Datei in Millimetern ist.

Der Zylinder hat den größten Radius des Körpers (Gewinde-Außendurchmesser) und reicht von seinem ersten bis zum letzten
Eckpunkt entlang der Achse. Er steht in der Datei an der Stelle des alten Körpers (gleicher Eintrag, gleicher Name), also
bleiben Baugruppe, Namen, Reihenfolge und Lage aller Körper wie bisher. Die Messung übernimmt ihn als Normteil
(step_geometrie.normteil_laut_name mit info["normersatz"]); das Gewinde selbst wird nicht gelesen, im 3D ist die Stange
glatt. Alle anderen Körper und Dateien bleiben unverändert. Nichts geht nach außen, die Kopie liegt im Temp-Ordner.
"""
import math
import os
import re
import tempfile
from pathlib import Path

ERSATZ_AB_PUNKTE = 5000        # Stützpunkte der Freiformflächen eines Körpers: erst dann ersetzen (Heilen teuer)
ERSATZ_TOL = 0.01              # mm: Eckpunkte dürfen so weit außerhalb des Radius liegen
_ENT = re.compile(r"^#(\d+)\s*=\s*(.*?);\s*$", re.M | re.S)
_REF = re.compile(r"#(\d+)")
_ZAHL = r"([-+0-9.Ee]+)"


def _ist_gewindestange(name):
    from rohrlaser import zukaufteile as z
    kat = z.begriff(name)[0] or z.norm(name)[1]
    return kat == z.GEWINDE


def _punkt(ent, k):
    m = re.search(r"CARTESIAN_POINT\s*\(\s*'[^']*'\s*,\s*\(\s*" + _ZAHL + r"\s*,\s*" + _ZAHL + r"\s*,\s*" + _ZAHL,
                  ent.get(k, ""))
    return tuple(float(x) for x in m.groups()) if m else None


def _richtung(ent, k):
    m = re.search(r"DIRECTION\s*\(\s*'[^']*'\s*,\s*\(\s*" + _ZAHL + r"\s*,\s*" + _ZAHL + r"\s*,\s*" + _ZAHL,
                  ent.get(k, ""))
    if not m:
        return None
    v = [float(x) for x in m.groups()]
    n = math.sqrt(sum(x * x for x in v))
    return tuple(x / n for x in v) if n > 0 else None


def _unten(ent, start):
    gesehen, stapel = set(), [start]
    while stapel:
        x = stapel.pop()
        if x in gesehen or x not in ent:
            continue
        gesehen.add(x)
        stapel += _REF.findall(ent[x])
    return gesehen


def _millimeter(text):
    return bool(re.search(r"SI_UNIT\s*\(\s*\.MILLI\.\s*,\s*\.METRE\.\s*\)", text)) and \
        not re.search(r"CONVERSION_BASED_UNIT\s*\(\s*'(?:INCH|FOOT)'", text, re.I)


def _zylinder(ent, solid):
    """(Ursprung, Achse, Radius, Länge) des Ersatzzylinders für den Körper solid, oder None."""
    teile = _unten(ent, solid)
    typ = {k: ent[k].split("(", 1)[0].strip() for k in teile}
    bspl = [k for k in teile if typ[k].startswith("B_SPLINE_SURFACE")]
    if not bspl:
        return None
    punkte = sum(1 for k in set().union(*(_unten(ent, b) for b in bspl)) if typ.get(k) == "CARTESIAN_POINT")
    if punkte < ERSATZ_AB_PUNKTE:
        return None
    zyl = [k for k in teile if typ[k] == "CYLINDRICAL_SURFACE"]
    if not zyl:
        return None
    radien = []
    for k in teile:
        if typ[k] in ("CIRCLE", "CYLINDRICAL_SURFACE"):
            m = re.search(_ZAHL + r"\s*\)\s*$", ent[k])
            if m:
                radien.append(float(m.group(1)))
    if not radien:
        return None
    r = max(radien)
    achse = _REF.findall(ent[zyl[0]])[0]           # AXIS2_PLACEMENT_3D(name, Ort, Achse, Referenz)
    refs = _REF.findall(ent.get(achse, ""))
    if len(refs) < 2:
        return None
    o, d = _punkt(ent, refs[0]), _richtung(ent, refs[1])
    if o is None or d is None:
        return None
    ecken = [_punkt(ent, _REF.findall(ent[k])[0]) for k in teile if typ[k] == "VERTEX_POINT"]
    ecken = [p for p in ecken if p is not None]
    if len(ecken) < 2:
        return None
    t = []
    for p in ecken:
        v = [p[i] - o[i] for i in range(3)]
        s = sum(v[i] * d[i] for i in range(3))
        quer = math.sqrt(max(0.0, sum(x * x for x in v) - s * s))
        if quer > r + ERSATZ_TOL:
            return None
        t.append(s)
    lo, hi = min(t), max(t)
    if hi - lo <= 0:
        return None
    return tuple(o[i] + lo * d[i] for i in range(3)), d, r, hi - lo


def _zylinder_eintraege(ursprung, achse, r, laenge, ab):
    """STEP-Einträge eines Zylinder-Volumenkörpers (OpenCascade schreibt ihn), neu nummeriert ab ab+1:
    (Text der Einträge, Nummer der geschlossenen Hülle)."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from OCP.Interface import Interface_Static
    form = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*ursprung), gp_Dir(*achse)), r, laenge).Shape()
    with tempfile.TemporaryDirectory() as tmp:
        datei = Path(tmp) / "zyl.stp"
        Interface_Static.SetCVal_s("write.step.unit", "MM")
        w = STEPControl_Writer()
        w.Transfer(form, STEPControl_AsIs)
        w.Write(str(datei))
        text = datei.read_text(encoding="latin-1")
    ent = {m.group(1): m.group(2) for m in _ENT.finditer(text.split("DATA;", 1)[1])}
    schale = next(k for k, v in ent.items() if v.startswith("CLOSED_SHELL"))
    teile = sorted(_unten(ent, schale), key=int)
    neu = {k: str(ab + i + 1) for i, k in enumerate(teile)}
    zeilen = [f"#{neu[k]}=" + _REF.sub(lambda m: "#" + neu[m.group(1)], ent[k]) + ";" for k in teile]
    return "\n".join(zeilen), neu[schale]


def ersetzen(pfad):
    """(Pfad der Kopie mit Ersatzzylindern, [dict(bauteil, koerper, durchmesser, laenge)]) oder (None, []).
    Nie eine Ausnahme: im Zweifel wird die Datei wie bisher gelesen."""
    try:
        with open(pfad, "rb") as f:
            text = f.read().decode("latin-1")
    except OSError:
        return None, []
    try:
        stangen = {m.group(1): m.group(2) for m in re.finditer(r"^#(\d+)\s*=\s*PRODUCT\s*\(\s*'([^']*)'", text, re.M)
                   if _ist_gewindestange(m.group(2))}
        if not stangen or not _millimeter(text):
            return None, []
        ent = {m.group(1): m.group(2) for m in _ENT.finditer(text)}
        rueck = {}
        for k, v in ent.items():
            if v.startswith(("PRODUCT_DEFINITION_FORMATION", "PRODUCT_DEFINITION(", "PRODUCT_DEFINITION_SHAPE(",
                             "SHAPE_DEFINITION_REPRESENTATION(", "SHAPE_REPRESENTATION_RELATIONSHIP(")):
                for r in _REF.findall(v):
                    rueck.setdefault(r, []).append(k)

        def hoch(k, anfang):
            return [x for x in rueck.get(k, ()) if ent[x].startswith(anfang)]
        ersatz, liste = {}, []
        for pnr, pname in stangen.items():
            for f in hoch(pnr, "PRODUCT_DEFINITION_FORMATION"):
                for d in hoch(f, "PRODUCT_DEFINITION("):
                    for s in hoch(d, "PRODUCT_DEFINITION_SHAPE("):
                        for sdr in hoch(s, "SHAPE_DEFINITION_REPRESENTATION("):
                            sr = _REF.findall(ent[sdr])[1]
                            reps = [sr] + [x for rel in hoch(sr, "SHAPE_REPRESENTATION_RELATIONSHIP(")
                                           for x in _REF.findall(ent[rel]) if x != sr]
                            for rep in reps:
                                for item in _REF.findall(ent.get(rep, "").rsplit(",", 1)[0]):
                                    if not ent.get(item, "").startswith(("MANIFOLD_SOLID_BREP", "BREP_WITH_VOIDS")):
                                        continue
                                    if item in ersatz:
                                        continue
                                    z = _zylinder(ent, item)
                                    if z is not None:
                                        ersatz[item] = z
                                        liste.append(dict(bauteil=pname, koerper=item, durchmesser=2 * z[2],
                                                          laenge=z[3]))
        if not ersatz:
            return None, []
        ab = max(int(k) for k in ent) + 10
        neue, ersetzt = [], {}
        for item, (o, d, r, l) in ersatz.items():
            zeilen, schale = _zylinder_eintraege(o, d, r, l, ab)
            neue.append(zeilen)
            ab = max(int(x) for x in re.findall(r"^#(\d+)=", zeilen, re.M)) + 1
            name = re.match(r"\w+\s*\(\s*('[^']*')", ent[item])
            ersetzt[item] = f"MANIFOLD_SOLID_BREP({name.group(1) if name else chr(39) * 2},#{schale})"

        def zeile(m):
            k = m.group(1)
            return f"#{k}={ersetzt[k]};" if k in ersetzt else m.group(0)
        kopf, daten = text.split("DATA;", 1)
        daten = _ENT.sub(zeile, daten)
        daten = daten.replace("ENDSEC;", "\n".join(neue) + "\nENDSEC;", 1)
        fd, ziel = tempfile.mkstemp(prefix="rl_normersatz_", suffix=Path(pfad).suffix or ".step")
        with os.fdopen(fd, "wb") as f:
            f.write((kopf + "DATA;" + daten).encode("latin-1"))
        return ziel, liste
    except Exception:  # noqa: BLE001 – nur Beschleunigung: im Zweifel wie bisher lesen
        return None, []
