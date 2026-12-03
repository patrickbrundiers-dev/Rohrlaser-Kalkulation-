"""Kantenkatalog je Körper (NexTube-Recherche „STEP-Import und Konturerkennung“, Patrick 30.11.2026, Paket K1).

Die Recherche verlangt: jede vom STEP-Leser gelieferte B-Rep-Kante bekommt einen Datensatz, keine geht unbemerkt
verloren, und Kurvenart, Flächen und Toleranz sind je Kante nachvollziehbar. Bis hierhin gab es das nur für die
Schnittkanten (Schneidweg-Bilanz, #663); die übrigen Kanten sah man im 3D nur über das Dreiecksnetz.

Dieses Modul misst nichts neu und ändert keinen Messwert. Es liest die Kanten des fertig gemessenen Körpers und
schreibt je Kante:

  nr        laufende Nummer (Reihenfolge von TopExp, wie kanten_info in step_geometrie)
  kurve     Gerade, Kreis, Ellipse, Hyperbel, Parabel, Bézier, B-Spline, Offset, andere (Kurvenart laut OpenCascade)
  laenge    Länge der exakten Kurve [mm]
  rolle     Kontur (gehört zur Kontur Nr. kontur), Schnittkante ohne Kontur (Außenmantel an Schnittfläche, keiner
            Kontur zugeordnet: darf es nicht geben), Schnittkante innen (Innenmantel an Schnittfläche: Austritt des
            Strahls), Schnittflächenkante (zwischen zwei Schnittflächen, z. B. Ecke eines Fensters), Naht (Nahtkante
            einer geschlossenen Fläche, wird nie geschnitten), Modellkante (alles andere: Teilung, Fase, Rundung,
            Tangentialkante), entartet (Kante ohne Länge, z. B. Pol einer Kugel)
  flaechen  Art der Flächen links und rechts (A Außenmantel, I Innenmantel, S Schnittfläche, wie in der Messung)
  tol       Toleranz der Kante [mm]
  abw_2d3d  größte Abweichung zwischen 3D-Kurve und Flächenkurve (P-Curve) [mm], None = keine Flächenkurve oder nicht
            geprüft; nicht geprüft (über MAX_KANTEN_2D3D Kanten) steht als pruefung_2d3d = False an der Kante
            (C-2026-002 Paket 1)
  abw_linie Konturkanten: größte Abweichung des Linienzugs im 3D-Netz von der exakten Kurve [mm]
  sig       geometrische Kennung (Kurvenart, Länge, Mitte), bleibt beim Neu-Einlesen gleich

Zusammenfassung je Körper (zusammenfassung, im Prüfprotokoll unter "kantenkatalog"): Zahl der Kanten, davon mit
Datensatz (Abdeckung), je Kurvenart und Rolle, Nähte, entartete, ohne Flächenkurve, größte Toleranz und Abweichungen.

Je Datei (datei_zaehlen): Kanten laut STEP-Text (EDGE_CURVE) gegen die gelesenen Kanten (je Geometrie einmal, wie die
Datei sie speichert). Weicht das ab, hat die Heilung beim Einlesen Kanten geteilt oder zusammengelegt – nur gemeldet.

Ohne Qt, ohne Programmteile: nur OpenCascade (OCP).
"""
import hashlib
import math
import re

from OCP.BRep import BRep_Tool
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.GCPnts import GCPnts_AbscissaPoint, GCPnts_TangentialDeflection
from OCP.GeomAbs import (GeomAbs_BezierCurve, GeomAbs_BSplineCurve, GeomAbs_Circle, GeomAbs_Ellipse,
                         GeomAbs_Hyperbola, GeomAbs_Line, GeomAbs_OffsetCurve, GeomAbs_Parabola)
from OCP.ShapeAnalysis import ShapeAnalysis_Edge
from OCP.TopoDS import TopoDS

KURVEN = {GeomAbs_Line: "Gerade", GeomAbs_Circle: "Kreis", GeomAbs_Ellipse: "Ellipse", GeomAbs_Hyperbola: "Hyperbel",
          GeomAbs_Parabola: "Parabel", GeomAbs_BezierCurve: "Bézier", GeomAbs_BSplineCurve: "B-Spline",
          GeomAbs_OffsetCurve: "Offset"}
ANDERE = "andere"
FREIFORM = ("Bézier", "B-Spline", "Offset", ANDERE)

KONTUR, SCHNITT_FEHLT, SCHNITT_INNEN, SCHNITTFLAECHE = "Kontur", "Schnittkante ohne Kontur", "Schnittkante innen", \
    "Schnittflächenkante"
NAHT, MODELL, ENTARTET = "Naht", "Modellkante", "entartet"
ROLLEN = (KONTUR, SCHNITT_FEHLT, SCHNITT_INNEN, SCHNITTFLAECHE, NAHT, MODELL, ENTARTET)

PROBEN_2D3D = 23            # wie BRepCheck / ShapeAnalysis_Edge.CheckSameParameter
MAX_KANTEN_2D3D = 5000      # darüber keine Prüfung 3D/2D (Zeit): pruefung_2d3d = False (Zusammenfassung und je Kante)
MAX_PUNKTE_ANZEIGE = 400    # Linienzug je Kante in der Ebene „Alle Kanten“ höchstens so viele Punkte


def kurvenart(c):
    """Kurvenart eines BRepAdaptor_Curve als Text."""
    return KURVEN.get(c.GetType(), ANDERE)


def linien_parameter(e, abw):
    """Parameter der Stützpunkte des Linienzugs einer Konturkante im 3D-Netz (step_geometrie.dreiecksnetz): gleich
    verteilt im Parameter, 2 bis 120 Abschnitte je nach Länge. Hier zentral, damit Netz und Prüfung dieselben Punkte
    haben."""
    c = BRepAdaptor_Curve(TopoDS.Edge(e))
    u0, u1 = c.FirstParameter(), c.LastParameter()
    n = max(2, min(120, int(GCPnts_AbscissaPoint.Length_s(c) / max(abw * 4, 0.5)) + 1))
    return c, [u0 + (u1 - u0) * k / n for k in range(n + 1)]


def _abstand_strecke(p, a, b):
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ap = (p[0] - a[0], p[1] - a[1], p[2] - a[2])
    q = ab[0] * ab[0] + ab[1] * ab[1] + ab[2] * ab[2]
    s = 0.0 if q <= 0 else max(0.0, min(1.0, (ap[0] * ab[0] + ap[1] * ab[1] + ap[2] * ab[2]) / q))
    d = (ap[0] - s * ab[0], ap[1] - s * ab[1], ap[2] - s * ab[2])
    return math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])


def _xyz(p):
    return (p.X(), p.Y(), p.Z())


def linien_abweichung(e, abw):
    """Größte Abweichung [mm] des Linienzugs (linien_parameter) von der exakten Kurve: je Abschnitt an drei Stellen
    dazwischen der Abstand der Kurve zur Sehne, dazu die Rundung der Netzpunkte auf 0,01 mm (höchstens 0,0087 mm)."""
    c, us = linien_parameter(e, abw)
    pk = [_xyz(c.Value(u)) for u in us]
    m = 0.0
    for i in range(len(us) - 1):
        for f in (0.25, 0.5, 0.75):
            q = _xyz(c.Value(us[i] + (us[i + 1] - us[i]) * f))
            m = max(m, _abstand_strecke(q, pk[i], pk[i + 1]))
    return m + 0.005 * math.sqrt(3)


def _abw_2d3d(e, flaechen):
    """Größte Abweichung zwischen 3D-Kurve und den Flächenkurven der Kante (PROBEN_2D3D Stellen je Fläche) oder None,
    wenn keine Flächenkurve da ist; dazu die Zahl der Flächen ohne Flächenkurve."""
    sa = ShapeAnalysis_Edge()
    c3 = BRepAdaptor_Curve(e)
    u0, u1 = c3.FirstParameter(), c3.LastParameter()
    m, ohne = None, 0
    for f in flaechen:
        if not sa.HasPCurve(e, f):
            ohne += 1
            continue
        c2 = BRepAdaptor_Curve(e, f)
        for k in range(PROBEN_2D3D):
            u = u0 + (u1 - u0) * k / (PROBEN_2D3D - 1)
            d = c3.Value(u).Distance(c2.Value(u))
            m = d if m is None else max(m, d)
    return m, ohne


def signatur(kurve, laenge, mitte):
    """Kennung einer Kante aus Kurvenart, Länge (0,01 mm) und Mitte (0,1 mm): bleibt gleich, wenn dieselbe Datei neu
    gelesen wird, und unterscheidet Kanten, die nur die Reihenfolge tauschen."""
    text = f"{kurve}|{laenge:.2f}|{mitte[0]:.1f}|{mitte[1]:.1f}|{mitte[2]:.1f}".replace("-0.0", "0.0")
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def anzeige_linie(e, abw, winkel, zmin=0.0):
    """Linienzug einer Kante für die Ebene „Alle Kanten“: Stützpunkte nach Sehnenabweichung abw und Winkel (wie das
    Dreiecksnetz), höchstens MAX_PUNKTE_ANZEIGE, Koordinaten auf 0,01 mm wie im Netz."""
    c = BRepAdaptor_Curve(TopoDS.Edge(e))
    pts = []
    try:
        td = GCPnts_TangentialDeflection(c, winkel, abw, 2)
        n = td.NbPoints()
        schritt = max(1, math.ceil(n / MAX_PUNKTE_ANZEIGE))
        idx = list(range(1, n + 1, schritt))
        if idx[-1] != n:
            idx.append(n)
        pts = [td.Value(i) for i in idx]
    except Exception:  # noqa: BLE001 – Anzeige: dann gerade zwischen den Enden
        pts = [c.Value(c.FirstParameter()), c.Value(c.LastParameter())]
    out = []
    for q in pts:
        out += [round(q.X(), 2), round(q.Y(), 2), round(q.Z() - zmin, 2)]
    return out


def katalog(kanten_info, faces, art, kennung=None, abw=0.1, winkel=0.35, detail=False, zmin=0.0):
    """Kantenkatalog eines gemessenen Rohrs. kanten_info: [(Kante, {Flächenindex})] (step_geometrie), faces:
    TopTools_IndexedMapOfShape der Flächen, art: {Flächenindex: 'A' | 'I' | 'S' | …}, kennung(Kante) -> Nummer der
    Kontur in konturen_liste oder None (step_geometrie.linien_kennung), abw/winkel wie das 3D-Netz.
    Ergebnis: (zusammenfassung, kanten) – kanten nur mit detail (sonst None), je Kante ein dict wie oben, mit detail
    zusätzlich "z" = Linienzug für die Anzeige."""
    kanten, fehler = [], []
    pruefen_2d3d = len(kanten_info) <= MAX_KANTEN_2D3D
    for nr, (e, fi) in enumerate(kanten_info):
        try:
            kanten.append(_kante(nr, TopoDS.Edge(e), fi, faces, art, kennung, abw, pruefen_2d3d, detail, winkel,
                                 zmin))
        except Exception as x:  # noqa: BLE001 – eine Kante ohne Datensatz wird gezählt, nie still übergangen
            fehler.append(f"Kante {nr}: {type(x).__name__}")
    zus = zusammenfassung(kanten, len(kanten_info), fehler, pruefen_2d3d)
    return zus, (kanten if detail else None)


def _kante(nr, e, fi, faces, art, kennung, abw, pruefen_2d3d, detail, winkel, zmin):
    flaechen = [TopoDS.Face(faces.FindKey(f)) for f in sorted(fi)]
    arten = sorted({art.get(f, "?") for f in fi})
    entartet = BRep_Tool.Degenerated_s(e)
    c = BRepAdaptor_Curve(e)
    kurve = kurvenart(c)
    laenge = 0.0 if entartet else GCPnts_AbscissaPoint.Length_s(c)
    naht = any(BRep_Tool.IsClosed_s(e, f) for f in flaechen)
    k_nr = None if kennung is None or entartet else kennung(e)
    if entartet:
        rolle = ENTARTET
    elif k_nr is not None:
        rolle = KONTUR
    elif naht:
        rolle = NAHT
    elif "A" in arten and "S" in arten:
        rolle = SCHNITT_FEHLT
    elif "I" in arten and "S" in arten:
        rolle = SCHNITT_INNEN
    elif arten == ["S"]:
        rolle = SCHNITTFLAECHE
    else:
        rolle = MODELL
    u0, u1 = c.FirstParameter(), c.LastParameter()
    mitte = _xyz(c.Value((u0 + u1) / 2)) if not entartet else _xyz(BRep_Tool.Pnt_s(_ecke(e)))
    d = dict(nr=nr, kurve=kurve, laenge=round(laenge, 4), rolle=rolle, kontur=k_nr, flaechen="".join(arten),
             naht=naht, tol=BRep_Tool.Tolerance_s(e), abw_2d3d=None, ohne_flaechenkurve=0, abw_linie=None,
             sig=signatur(kurve, laenge, (mitte[0], mitte[1], mitte[2] - zmin)))
    if pruefen_2d3d and not entartet:
        m, ohne = _abw_2d3d(e, flaechen)
        d["abw_2d3d"] = None if m is None else round(m, 6)
        d["ohne_flaechenkurve"] = ohne
    elif not pruefen_2d3d and not entartet:
        d["pruefung_2d3d"] = False      # nicht geprüft, nicht „ohne Abweichung“ (C-2026-002 Paket 1)
    if rolle == KONTUR:
        d["abw_linie"] = round(linien_abweichung(e, abw), 4)
    if detail and not entartet:
        d["z"] = anzeige_linie(e, abw, winkel, zmin)
    return d


def _ecke(e):
    from OCP.TopExp import TopExp
    return TopExp.FirstVertex_s(e)


def zusammenfassung(kanten, anzahl, fehler=(), pruefen_2d3d=True):
    """Kennzahlen des Katalogs. abdeckung = Kanten mit Datensatz / alle Kanten des Körpers (Ziel 1,0)."""
    kurven, rollen = {}, {}
    for d in kanten:
        kurven[d["kurve"]] = kurven.get(d["kurve"], 0) + 1
        rollen[d["rolle"]] = rollen.get(d["rolle"], 0) + 1
    abw = [d["abw_2d3d"] for d in kanten if d["abw_2d3d"] is not None]
    lin = [d for d in kanten if d["abw_linie"] is not None]
    lin_max = max(lin, key=lambda d: d["abw_linie"]) if lin else None
    return dict(
        kanten=anzahl, mit_datensatz=len(kanten), abdeckung=round(len(kanten) / anzahl, 6) if anzahl else 1.0,
        ausnahmen=list(fehler), kurven=dict(sorted(kurven.items())), rollen=dict(sorted(rollen.items())),
        freiform=sum(n for k, n in kurven.items() if k in FREIFORM),
        naehte=rollen.get(NAHT, 0), entartet=rollen.get(ENTARTET, 0),
        schnitt_ohne_kontur=rollen.get(SCHNITT_FEHLT, 0),
        ohne_flaechenkurve=sum(1 for d in kanten if d["ohne_flaechenkurve"]),
        max_tol_mm=round(max((d["tol"] for d in kanten), default=0.0), 6),
        max_abw_2d3d_mm=round(max(abw), 6) if abw else None,
        max_abw_linie_mm=lin_max["abw_linie"] if lin_max else None,
        max_abw_linie_kante=lin_max["nr"] if lin_max else None,
        max_abw_linie_kurve=lin_max["kurve"] if lin_max else None,
        pruefung_2d3d=bool(pruefen_2d3d))


_EDGE_CURVE = re.compile(rb"=\s*EDGE_CURVE\s*\(")


def datei_zaehlen(daten):
    """Kanten (EDGE_CURVE) im STEP-Text; None, wenn es keine STEP-Datei ist."""
    if not daten or b"ISO-10303-21" not in daten[:4000]:
        return None
    return len(_EDGE_CURVE.findall(daten))


def gelesene_kanten(koerper):
    """Kanten der gelesenen Körper, je Geometrie einmal (Instanzen derselben Form teilen ihre Kanten, wie in der
    STEP-Datei, die eine Form auch nur einmal speichert). koerper: [(art, shape)] oder [shape]."""
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp
    from OCP.TopLoc import TopLoc_Location
    try:  # OCP >= 7.8 (wie step_geometrie)
        from OCP.collections import IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher as TopTools_IndexedMapOfShape
    except ImportError:  # ältere OCP-Versionen
        from OCP.TopTools import TopTools_IndexedMapOfShape
    alle = TopTools_IndexedMapOfShape()
    leer = TopLoc_Location()
    for k in koerper:
        s = k[1] if isinstance(k, tuple) else k
        if not hasattr(s, "ShapeType"):
            continue
        m = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(s, TopAbs_EDGE, m)
        for i in range(1, m.Extent() + 1):
            alle.Add(m.FindKey(i).Located(leer))
    return alle.Extent()


def datei_vergleich(datei, gelesen):
    """Kantenzahl je Datei für das Prüfprotokoll: {datei, gelesen, hinweis}."""
    if datei is None:
        return dict(datei=None, gelesen=gelesen, hinweis="")
    if datei == gelesen:
        hinweis = "alle Kanten der Datei gelesen"
    elif gelesen > datei:
        hinweis = (f"{gelesen - datei} Kanten mehr als in der Datei: Heilung beim Einlesen hat Kanten geteilt oder "
                   "ergänzt (z. B. Nähte geschlossener Flächen)")
    else:
        hinweis = (f"{datei - gelesen} Kanten weniger als in der Datei: zusammengelegt, nicht zu einem Körper gehörig "
                   "oder nicht gelesen – Geometrieprüfung ansehen")
    return dict(datei=datei, gelesen=gelesen, hinweis=hinweis)
