"""Prüfteile ohne exakte Kurven (NexTube-Recherche „STEP-Import und Konturerkennung“, Patrick 30.11.2026, Paket K3).

Zwei Rundrohre RR 60×3, L 300, als STEP ohne exakte Geometrie, von Hand im STEP-Text geschrieben (OpenCascade schreibt
weder FACETED_BREP noch Netze ohne B-Rep):
- G01_RR60x3_facettiert.step: FACETED_BREP (AP214), Mantel als 48-Eck aus ebenen Facetten mit POLY_LOOP
- G02_RR60x3_Netz.step: TESSELLATED_SOLID mit TRIANGULATED_FACE (AP242), nur Dreiecke
Beide müssen in der Geometrieprüfung als „Maße netzbegrenzt“ kommen und dürfen nie „korrekt erkannt“ sein.

Aufruf: python tests/erzeuge_netz_pruefsatz.py [ZIEL]
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).parent
ZIEL = Path(sys.argv[1]) if len(sys.argv) > 1 else HIER / "step_kurven"
N, RA, RI, L = 48, 30.0, 27.0, 300.0

KOPF = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('Pruefteil ohne exakte Kurven'),'2;1');
FILE_NAME('{name}','2026-11-30T12:00:00',('Rohrlaser'),('Rohrlaser'),'Pruefsatz K3','tests/erzeuge_netz_pruefsatz.py',
  'Unknown');
FILE_SCHEMA(('{schema}'));
ENDSEC;
DATA;
#1 = APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#2);
#2 = APPLICATION_CONTEXT('core data for automotive mechanical design processes');
#3 = SHAPE_DEFINITION_REPRESENTATION(#4,#10);
#4 = PRODUCT_DEFINITION_SHAPE('','',#5);
#5 = PRODUCT_DEFINITION('design','',#6,#9);
#6 = PRODUCT_DEFINITION_FORMATION('','',#7);
#7 = PRODUCT('{name}','{name}','',(#8));
#8 = PRODUCT_CONTEXT('',#2,'mechanical');
#9 = PRODUCT_DEFINITION_CONTEXT('part definition',#2,'design');
#20 = ( GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#24))
GLOBAL_UNIT_ASSIGNED_CONTEXT((#21,#22,#23)) REPRESENTATION_CONTEXT('Context #1','3D Context with UNIT and UNCERTAINTY') );
#21 = ( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) );
#22 = ( NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.) );
#23 = ( NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT() );
#24 = UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),#21,'distance_accuracy_value','confusion accuracy');
"""
ENDE = "ENDSEC;\nEND-ISO-10303-21;\n"


def _z(x):
    t = f"{x:.6f}".rstrip("0")
    return t + "0" if t.endswith(".") else t


def _p(r, i, z):
    w = 2 * math.pi * (i % N) / N
    return (r * math.cos(w), r * math.sin(w), z)


class Text:
    def __init__(self, start=100):
        self.nr, self.zeilen = start, []

    def neu(self, text):
        self.nr += 1
        self.zeilen.append(f"#{self.nr} = {text};")
        return f"#{self.nr}"


def facettiert():
    """FACETED_BREP: je Facette FACE_SURFACE mit POLY_LOOP auf einer PLANE (Normale nach außen)."""
    t = Text()
    punkte = {}

    def pkt(r, i, z):
        k = (r, i % N, z)
        if k not in punkte:
            x, y, zz = _p(r, i, z)
            punkte[k] = t.neu(f"CARTESIAN_POINT('',({_z(x)},{_z(y)},{_z(zz)}))")
        return punkte[k]

    def ebene(p0, n):
        a = t.neu(f"CARTESIAN_POINT('',({_z(p0[0])},{_z(p0[1])},{_z(p0[2])}))")
        d = t.neu(f"DIRECTION('',({_z(n[0])},{_z(n[1])},{_z(n[2])}))")
        return t.neu(f"PLANE('',{t.neu(f'AXIS2_PLACEMENT_3D({chr(39)}{chr(39)},{a},{d},$)')})")

    def flaeche(schleifen, p0, n):
        grenzen = [t.neu(f"{'FACE_OUTER_BOUND' if k == 0 else 'FACE_BOUND'}('',{t.neu('POLY_LOOP(' + chr(39) * 2 + ',(' + ','.join(s) + '))')},.T.)")
                   for k, s in enumerate(schleifen)]
        return t.neu(f"FACE_SURFACE('',({','.join(grenzen)}),{ebene(p0, n)},.T.)")

    flaechen = []
    for i in range(N):
        wm = 2 * math.pi * (i + 0.5) / N
        n = (math.cos(wm), math.sin(wm), 0.0)
        flaechen.append(flaeche([[pkt(RA, i, 0), pkt(RA, i + 1, 0), pkt(RA, i + 1, L), pkt(RA, i, L)]],
                                _p(RA, i, 0), n))
        flaechen.append(flaeche([[pkt(RI, i, 0), pkt(RI, i, L), pkt(RI, i + 1, L), pkt(RI, i + 1, 0)]],
                                _p(RI, i, 0), (-n[0], -n[1], 0.0)))
    flaechen.append(flaeche([[pkt(RA, i, 0) for i in range(N, 0, -1)], [pkt(RI, i, 0) for i in range(N)]],
                            (0, 0, 0), (0, 0, -1.0)))
    flaechen.append(flaeche([[pkt(RA, i, L) for i in range(N)], [pkt(RI, i, L) for i in range(N, 0, -1)]],
                            (0, 0, L), (0, 0, 1.0)))
    schale = t.neu(f"CLOSED_SHELL('',({','.join(flaechen)}))")
    brep = t.neu(f"FACETED_BREP('',{schale})")
    rep = f"#10 = FACETED_BREP_SHAPE_REPRESENTATION('',({brep}),#20);"
    return KOPF.format(name="G01_RR60x3_facettiert", schema="AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }") + \
        rep + "\n" + "\n".join(t.zeilen) + "\n" + ENDE


def netz():
    """TESSELLATED_SOLID mit einer TRIANGULATED_FACE über die ganze Oberfläche (Dreiecke nach außen)."""
    t = Text()
    pk = []
    for r in (RA, RI):
        for z in (0.0, L):
            for i in range(N):
                pk.append(_p(r, i, z))

    def idx(r, z, i):           # 1-basiert wie STEP
        return (0 if r == RA else 2 * N) + (0 if z == 0.0 else N) + i % N + 1

    dr = []
    for i in range(N):
        a0, a1, b0, b1 = idx(RA, 0.0, i), idx(RA, 0.0, i + 1), idx(RA, L, i), idx(RA, L, i + 1)
        dr += [(a0, a1, b1), (a0, b1, b0)]
        a0, a1, b0, b1 = idx(RI, 0.0, i), idx(RI, 0.0, i + 1), idx(RI, L, i), idx(RI, L, i + 1)
        dr += [(a0, b1, a1), (a0, b0, b1)]
        o0, o1, i0, i1 = idx(RA, 0.0, i), idx(RA, 0.0, i + 1), idx(RI, 0.0, i), idx(RI, 0.0, i + 1)
        dr += [(o0, i1, o1), (o0, i0, i1)]
        o0, o1, i0, i1 = idx(RA, L, i), idx(RA, L, i + 1), idx(RI, L, i), idx(RI, L, i + 1)
        dr += [(o0, o1, i1), (o0, i1, i0)]
    koord = t.neu("COORDINATES_LIST('',{},({}))".format(
        len(pk), ",".join(f"({_z(x)},{_z(y)},{_z(z)})" for x, y, z in pk)))
    flaeche = t.neu("TRIANGULATED_FACE('',{},{},(),$,(),({}))".format(
        koord, len(pk), ",".join(f"({a},{b},{c})" for a, b, c in dr)))
    solid = t.neu(f"TESSELLATED_SOLID('',({flaeche}),$)")
    rep = f"#10 = TESSELLATED_SHAPE_REPRESENTATION('',({solid}),#20);"
    return KOPF.format(name="G02_RR60x3_Netz", schema="AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }") + \
        rep + "\n" + "\n".join(t.zeilen) + "\n" + ENDE


def main():
    ZIEL.mkdir(parents=True, exist_ok=True)
    (ZIEL / "G01_RR60x3_facettiert.step").write_text(facettiert(), encoding="ascii", newline="\n")
    (ZIEL / "G02_RR60x3_Netz.step").write_text(netz(), encoding="ascii", newline="\n")
    print("geschrieben:", ZIEL)


if __name__ == "__main__":
    main()
