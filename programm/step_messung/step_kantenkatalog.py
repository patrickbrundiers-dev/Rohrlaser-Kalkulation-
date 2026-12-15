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
  nachweis  wie abw_2d3d bestimmt wurde (C-2026-002 Paket 3): exakt (BRepLib_ValidateEdge, globale Suche), stichprobe
            (23 Stellen: Modellkante nach der Rechenschrittgrenze), fehlgeschlagen (exakte Suche ging nicht, Wert aus den
            Stellen), keine (nicht geprüft oder keine Flächenkurve). Schnittkanten (alle Rollen außer Modellkante)
            immer exakt, auch über MAX_KANTEN_2D3D Kanten (Paket 3b)
  abw_linie Konturkanten: größte Abweichung des Linienzugs im 3D-Netz von der exakten Kurve [mm], mit Maximumsuche je
            Abschnitt
  abw_linie_genau  Konturkanten: dasselbe für die genaue Anzeige-Linie (netz["lg"], Geometrie-Katalog G1), Ziel
            höchstens LINIE_GENAU_MM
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
from OCP.BRepLib import BRepLib_ValidateEdge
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
LAENGE_TOL_ELLIPSE = 1e-9   # Toleranz der Längenintegration für Ellipsen (AA-01, Algorithmus-Audit 11.12.2026)


def kurvenlaenge(c):
    """Länge einer Kante (BRepAdaptor_Curve) für Schneidweg, Konturumfang und Bilanz – überall dieselbe Funktion.
    Ellipsen werden mit Toleranz integriert: ohne Toleranz rechnet OpenCascade mit fester Stützstellenzahl, das ist
    für Ellipsen mit großem Achsenverhältnis zu lang (RR 60,3 Gehrung 80°: +7,9 mm je Kante, AA-01). Alle anderen
    Kurvenarten bleiben unverändert (dort genau, Abweichung ≤ 0,001 mm über alle Prüf-STEPs)."""
    if c.GetType() == GeomAbs_Ellipse:
        return GCPnts_AbscissaPoint.Length_s(c, LAENGE_TOL_ELLIPSE)
    return GCPnts_AbscissaPoint.Length_s(c)

KONTUR, SCHNITT_FEHLT, SCHNITT_INNEN, SCHNITTFLAECHE = "Kontur", "Schnittkante ohne Kontur", "Schnittkante innen", \
    "Schnittflächenkante"
NAHT, MODELL, ENTARTET = "Naht", "Modellkante", "entartet"
ROLLEN = (KONTUR, SCHNITT_FEHLT, SCHNITT_INNEN, SCHNITTFLAECHE, NAHT, MODELL, ENTARTET)

PROBEN_2D3D = 23            # wie BRepCheck / ShapeAnalysis_Edge.CheckSameParameter
MAX_KANTEN_2D3D = 5000      # darüber nur Schnittkanten 3D/2D prüfen (C-2026-002 P3b), Modellkanten pruefung_2d3d = False
# Rechenschrittgrenze statt Zeitbudget (Algorithmus 2.0 Paket 6, AA-06: bisher 2 s je Körper, Ergebnis hing an der
# Rechnerlast): Modellkanten exakt, bis ARBEIT_2D3D Arbeitseinheiten verbraucht sind, danach Stichprobe (gemeldet).
# Gewicht je Kurvenart aus der Messung über alle Prüf-STEPs (11.12.2026, je Kante: Gerade/Kreis 0,026 ms, Ellipse
# 0,094 ms, B-Spline 1,17 ms im Mittel, bis 13 ms): 50.000 Einheiten ≈ 1,3 s auf dem Messrechner, größte Prüfdatei
# hat höchstens 333 Modellkanten je Körper (RP04, ≤ 16.650 Einheiten) – alle Prüf-STEPs bleiben voll exakt.
ARBEIT_2D3D = 50_000
GEWICHT_2D3D = {"Gerade": 1, "Kreis": 1, "Ellipse": 4}
GEWICHT_2D3D_SONST = 50     # B-Spline, Bézier, Offset, Hyperbel, Parabel, andere
EXAKT, STICHPROBE, KEINE, FEHLGESCHLAGEN = "exakt", "stichprobe", "keine", "fehlgeschlagen"
SUCHE_SCHRITTE = 24         # Goldener Schnitt je Abschnitt für abw_linie (Intervall danach < 1e-5 der Abschnittslänge)
MAX_PUNKTE_ANZEIGE = 400    # Linienzug je Kante in der Ebene „Alle Kanten“: bis hier unverändert (weiche Grenze)
MAX_PUNKTE_HART = 2000      # C-2026-002 Paket 4 (F4): darüber gleichmäßig reduziert, erreichte Abweichung gemessen
RUNDUNG_NETZ = 0.005 * math.sqrt(3)     # Koordinaten auf 0,01 mm: höchstens 0,0087 mm
# Genaue Konturlinie für die Anzeige (Geometrie-Katalog G1, 15.12.2026): höchstens 0,02 mm neben der exakten Kante,
# Koordinaten auf 0,001 mm; je Kante höchstens MAX_PUNKTE_GENAU Punkte, je Abschnitt höchstens GENAU_TIEFE Halbierungen.
# Rundung zweimal: beim Netz und noch einmal, wenn step_messen das Netz auf die 0°-Richtung dreht (nach_bezug_drehen)
LINIE_GENAU_MM = 0.02
RUNDUNG_GENAU = 2 * 0.0005 * math.sqrt(3)
MAX_PUNKTE_GENAU = 4000
GENAU_TIEFE = 20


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
    """Größte Abweichung [mm] des Linienzugs (linien_parameter) von der exakten Kurve, dazu die Rundung der Netzpunkte
    auf 0,01 mm (höchstens 0,0087 mm). Je Abschnitt Abstand Kurve–Sehne an 25/50/75 % und an den Kurvenknoten im
    Abschnitt, dann lokale Maximumsuche (Goldener Schnitt) um die größte Stelle (C-2026-002 Paket 3, B3-3: vorher nur
    die drei festen Stellen). Die Stützpunkte selbst (Netz, Schneidfolge) bleiben unverändert; der Wert ist größer oder
    gleich dem der drei Stellen."""
    c, us = linien_parameter(e, abw)
    pk = [_xyz(c.Value(u)) for u in us]
    knoten = _knoten(c)
    m = 0.0
    for i in range(len(us) - 1):
        m = max(m, _abschnitt_max(c, us[i], us[i + 1], pk[i], pk[i + 1], knoten))
    return m + RUNDUNG_NETZ


def _abschnitt_max(c, a, b, pa, pb, knoten):
    """Größter Abstand der Kurve c zwischen den Parametern a und b von der Strecke pa–pb (Punkte der Kurve bei a und b):
    Stellen 25/50/75 % und Kurvenknoten im Abschnitt, dann Goldener Schnitt um die größte Stelle."""
    def f(u):
        return _abstand_strecke(_xyz(c.Value(u)), pa, pb)
    stellen = [a + (b - a) * t for t in (0.25, 0.5, 0.75)] + [k for k in knoten if a < k < b]
    werte = [(f(u), u) for u in stellen]
    return max(max(w for w, _ in werte), _maximum(f, a, b, sorted(stellen), max(werte)[1]))


def genaue_parameter(c, us, ziel=LINIE_GENAU_MM, rundung=RUNDUNG_GENAU):
    """Stützpunkte einer genauen Konturlinie für die Anzeige (Geometrie-Katalog G1, 15.12.2026): ausgehend von den
    Netz-Parametern us (linien_parameter, bleiben alle erhalten) wird jeder Abschnitt halbiert, bis die Sehne samt
    Rundung der Koordinaten (rundung) höchstens ziel neben der exakten Kurve liegt; höchstens MAX_PUNKTE_GENAU Punkte.
    Ergebnis: (Parameter, erreichte Abweichung samt Rundung [mm], Abweichung der Netz-Stützpunkte ohne Rundung [mm]).
    Ändert netz["l"] (Schneidfolge) nicht; die Netz-Stützpunkte sind Teil der genauen Linie."""
    knoten = _knoten(c)
    grenze = ziel - rundung
    out, erreicht, netz_max = [us[0]], 0.0, 0.0
    for i in range(len(us) - 1):
        offen = [(us[i], us[i + 1], 0)]
        while offen:
            a, b, tiefe = offen.pop()
            m = _abschnitt_max(c, a, b, _xyz(c.Value(a)), _xyz(c.Value(b)), knoten)
            if tiefe == 0:
                netz_max = max(netz_max, m)
            if m > grenze and tiefe < GENAU_TIEFE and len(out) + len(offen) < MAX_PUNKTE_GENAU:
                mitte = (a + b) / 2
                offen += [(mitte, b, tiefe + 1), (a, mitte, tiefe + 1)]     # vorne zuerst (Stapel)
                continue
            out.append(b)
            erreicht = max(erreicht, m)
    return out, erreicht + rundung, netz_max


def _knoten(c):
    """Knoten einer B-Spline-Kurve (Stellen mit möglichem Knick), sonst leer."""
    try:
        if c.GetType() == GeomAbs_BSplineCurve:
            bs = c.BSpline()
            return [bs.Knot(i) for i in range(1, bs.NbKnots() + 1)]
    except Exception:  # noqa: BLE001 – ohne Knoten bleibt es bei den Stellen 25/50/75 %
        pass
    return []


def _maximum(f, a, b, stellen, beste):
    """Größter Wert von f im Intervall um die beste Stelle (zwischen ihren Nachbarstellen), Goldener Schnitt."""
    punkte = [a] + stellen + [b]
    j = punkte.index(beste)
    lo, hi = punkte[max(0, j - 1)], punkte[min(len(punkte) - 1, j + 1)]
    g = (math.sqrt(5) - 1) / 2
    x1, x2 = hi - g * (hi - lo), lo + g * (hi - lo)
    f1, f2 = f(x1), f(x2)
    m = max(f1, f2)
    for _ in range(SUCHE_SCHRITTE):
        if f1 > f2:
            hi, x2, f2 = x2, x1, f1
            x1 = hi - g * (hi - lo)
            f1 = f(x1)
        else:
            lo, x1, f1 = x1, x2, f2
            x2 = lo + g * (hi - lo)
            f2 = f(x2)
        m = max(m, f1, f2)
    return m


def _gleiche_lage(t1, t2, tol=1e-9):
    """True, wenn zwei Lagen (gp_Trsf) gleich sind: dann liegen 3D-Kurve und Flächenkurve im selben lokalen System."""
    if abs(t1.ScaleFactor() - t2.ScaleFactor()) > tol:
        return False
    a, b = t1.TranslationPart(), t2.TranslationPart()
    if max(abs(a.X() - b.X()), abs(a.Y() - b.Y()), abs(a.Z() - b.Z())) > tol:
        return False
    m1, m2 = t1.HVectorialPart(), t2.HVectorialPart()
    return all(abs(m1.Value(i, j) - m2.Value(i, j)) <= tol for i in range(1, 4) for j in range(1, 4))


def _kurve_im_flaechensystem(c3, c2):
    """3D-Kurve der Kante (BRepAdaptor_Curve c3) als GeomAdaptor_Curve im lokalen System der Flächenkurve c2 (deren
    CurveOnSurface hat keine Lage). Gleiche Lage: die Kurve selbst; sonst um Lage(c2)^-1 * Lage(c3) bewegt (nur starre
    Lagen, Parameter bleiben gleich). None ohne 3D-Kurve oder bei Lage mit Maßstab."""
    from OCP.GeomAdaptor import GeomAdaptor_Curve
    try:
        if not c3.Is3DCurve():
            return None
        t3, t2 = c3.Trsf(), c2.Trsf()
        if _gleiche_lage(t3, t2):
            return c3.Curve()
        if abs(t3.ScaleFactor() - 1.0) > 1e-12 or abs(t2.ScaleFactor() - 1.0) > 1e-12:
            return None
        t = t2.Inverted().Multiplied(t3)
        kurve = c3.Curve().Curve().Transformed(t)
        return GeomAdaptor_Curve(kurve, c3.FirstParameter(), c3.LastParameter())
    except Exception:  # noqa: BLE001 – dann nur die Stellen
        return None


def _abw_2d3d(e, flaechen, exakt=True):
    """Größte Abweichung zwischen 3D-Kurve und den Flächenkurven der Kante. Ergebnis (Wert oder None ohne Flächenkurve,
    Zahl der Flächen ohne Flächenkurve, Nachweis). exakt: BRepLib_ValidateEdge mit exakter Methode (globale Suche des
    größten Abstands, zerlegt an Knoten; C-2026-002 Paket 3, B3-1: findet Beulen, die feste Stellen übersehen) –
    Nachweis "exakt"; klappt sie nicht, die PROBEN_2D3D gleich verteilten Stellen – Nachweis "fehlgeschlagen" (Wert aus
    der Stichprobe). exakt False: nur die Stellen – Nachweis "stichprobe". Kanten ohne SameParameter rechnet
    OpenCascade auch mit exakter Methode nur genähert: Wert aus ValidateEdge, Nachweis "stichprobe". ValidateEdge kennt
    keine Lage: die 3D-Kurve geht im lokalen System der Fläche hinein (_kurve_im_flaechensystem)."""
    sa = ShapeAnalysis_Edge()
    c3 = BRepAdaptor_Curve(e)
    u0, u1 = c3.FirstParameter(), c3.LastParameter()
    gleich = BRep_Tool.SameParameter_s(e)
    m, ohne, nachweis = None, 0, None
    for f in flaechen:
        if not sa.HasPCurve(e, f):
            ohne += 1
            continue
        c2 = BRepAdaptor_Curve(e, f)
        wert, art = None, STICHPROBE
        k3 = _kurve_im_flaechensystem(c3, c2) if exakt else None
        if exakt and k3 is None:
            art = STICHPROBE        # ohne 3D-Kurve oder Lage mit Maßstab: nur die Stellen (Welt-Koordinaten)
        elif exakt:
            art = FEHLGESCHLAGEN
            try:
                # ValidateEdge vergleicht ohne Lage: 3D-Kurve im lokalen System der Fläche übergeben, sonst misst es
                # bei Instanzen die Verschiebung der Kopie mit (CI #794: 300/600 mm)
                v = BRepLib_ValidateEdge(k3, c2.CurveOnSurface(), gleich)
                v.SetExactMethod(True)
                v.Process()
                if v.IsDone():
                    # ohne SameParameter nimmt OpenCascade trotz SetExactMethod die Näherung über feste Stellen
                    # (BRepLib_ValidateEdge::Process, Codex #794): dann nur Nachweis "stichprobe"
                    wert, art = v.GetMaxDistance(), (EXAKT if gleich else STICHPROBE)
            except Exception:  # noqa: BLE001 – Rückfall auf die Stellen, Nachweis sagt es
                wert = None
        if wert is None:
            for k in range(PROBEN_2D3D):
                u = u0 + (u1 - u0) * k / (PROBEN_2D3D - 1)
                d = c3.Value(u).Distance(c2.Value(u))
                wert = d if wert is None else max(wert, d)
        m = wert if m is None else max(m, wert)
        nachweis = art if nachweis in (None, EXAKT) else nachweis      # der schwächste Nachweis zählt
    return m, ohne, nachweis


def signatur(kurve, laenge, mitte):
    """Kennung einer Kante aus Kurvenart, Länge (0,01 mm) und Mitte (0,1 mm): bleibt gleich, wenn dieselbe Datei neu
    gelesen wird, und unterscheidet Kanten, die nur die Reihenfolge tauschen."""
    text = f"{kurve}|{laenge:.2f}|{mitte[0]:.1f}|{mitte[1]:.1f}|{mitte[2]:.1f}".replace("-0.0", "0.0")
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def anzeige_linie(e, abw, winkel, zmin=0.0, info=None):
    """Linienzug einer Kante für die Ebene „Alle Kanten“: Stützpunkte nach Sehnenabweichung abw und Winkel (wie das
    Dreiecksnetz), Koordinaten auf 0,01 mm wie im Netz. Bis MAX_PUNKTE_ANZEIGE Punkte unverändert. Darüber
    (C-2026-002 Paket 4, Befund B3-4: vorher jeder n-te Punkt ohne Nachprüfung, Wendel 0,40 statt 0,02 mm):
    benachbarte Abschnitte nur zusammenfassen, wenn die neue Sehne höchstens abw neben der exakten Kurve liegt
    (Maximumsuche je Abschnitt), Knicke (Knoten eines B-Splines ohne stetige Tangente) bleiben immer; reicht das nicht,
    bis MAX_PUNKTE_HART Punkte zulassen, erst darüber gleichmäßig reduzieren. info (dict) bekommt dann punkte_original,
    abw_anzeige (erreichte Abweichung samt Rundung, gemessen), abw_ziel (abw) und reduziert (über der harten Grenze).
    Nur Anzeige: netz["l"] (Konturen, Schneidfolge) kommt nicht von hier."""
    c = BRepAdaptor_Curve(TopoDS.Edge(e))
    pts = []
    try:
        td = GCPnts_TangentialDeflection(c, winkel, abw, 2)
        n = td.NbPoints()
        if n <= MAX_PUNKTE_ANZEIGE:
            pts = [td.Value(i) for i in range(1, n + 1)]
        else:
            us, gemessen, reduziert = _vereinfachen(c, [td.Parameter(i) for i in range(1, n + 1)], abw)
            pts = [c.Value(u) for u in us]
            if info is not None:
                info.update(punkte_original=n, abw_anzeige=round(gemessen + RUNDUNG_NETZ, 4), abw_ziel=abw,
                            reduziert=reduziert)
    except Exception:  # noqa: BLE001 – Anzeige: dann gerade zwischen den Enden
        pts = [c.Value(c.FirstParameter()), c.Value(c.LastParameter())]
        if info is not None:
            info.update(abw_anzeige=None, abw_ziel=abw, reduziert=True)
    out = []
    for q in pts:
        out += [round(q.X(), 2), round(q.Y(), 2), round(q.Z() - zmin, 2)]
    return out


def _sehne_max(c, a, b, innen):
    """Größter Abstand der Kurve c zwischen den Parametern a und b von der Sehne c(a)–c(b): je Teilabschnitt
    zwischen den Stützpunkten innen (sortierte Parameter in (a, b)) Maximumsuche wie linien_abweichung."""
    pa, pb = _xyz(c.Value(a)), _xyz(c.Value(b))

    def f(u):
        return _abstand_strecke(_xyz(c.Value(u)), pa, pb)
    grenzen = [a] + list(innen) + [b]
    m = 0.0
    for lo, hi in zip(grenzen, grenzen[1:]):
        mitte = (lo + hi) / 2
        m = max(m, f(lo), _maximum(f, lo, hi, [mitte], mitte))
    return m


def _knicke(c, u0, u1):
    """Parameter der Knoten eines B-Splines, an denen die Tangente springen kann (Vielfachheit ≥ Grad)."""
    try:
        if c.GetType() != GeomAbs_BSplineCurve:
            return set()
        bs = c.BSpline()
        return {bs.Knot(i) for i in range(2, bs.NbKnots()) if bs.Multiplicity(i) >= bs.Degree()
                and u0 < bs.Knot(i) < u1}
    except Exception:  # noqa: BLE001 – ohne Knoten nur die Endpunkte als Pflicht
        return set()


def _vereinfachen(c, us, abw):
    """Parameter des Linienzugs aus den Stützpunkten us (sortiert): (Parameter, erreichte Abweichung, reduziert)."""
    pflicht = _knicke(c, us[0], us[-1])
    us = sorted(set(us) | pflicht)
    out, i, n = [us[0]], 0, len(us)
    naechster = [n - 1] * n                 # Index des nächsten Knicks ab k (oder das Ende)
    for k in range(n - 2, -1, -1):
        naechster[k] = k if us[k] in pflicht else naechster[k + 1]
    while i < n - 1:
        # weitester Endpunkt j, dessen Sehne höchstens abw neben der Kurve liegt, nie über einen Knick hinaus;
        # Suche verdoppelnd, dann halbierend (Codex #795: vorher jede Verlängerung einzeln, quadratischer Aufwand)
        grenze = naechster[i + 1]

        def passt(j, i=i):
            return j == i + 1 or _sehne_max(c, us[i], us[j], us[i + 1:j]) <= abw
        gut, schritt = i + 1, 1
        while schritt < 8 and gut + 1 <= grenze and passt(gut + 1):     # kurze Abschnitte (häufig): einzeln
            gut += 1
            schritt += 1
        schritt = 1 if schritt < 8 else 2
        while schritt > 1 and gut + schritt <= grenze and passt(gut + schritt):
            gut += schritt
            schritt *= 2
        schlecht = min(gut + schritt, grenze + 1)
        while schlecht - gut > 1:
            mitte = (gut + schlecht) // 2
            if passt(mitte):
                gut = mitte
            else:
                schlecht = mitte
        out.append(us[gut])
        i = gut
    reduziert = len(out) > MAX_PUNKTE_HART
    if reduziert:       # gleichmäßig auf die harte Grenze; Knicke bleiben, solange sie selbst unter der Grenze liegen
        schritt = len(out) / (MAX_PUNKTE_HART - 1)
        gewaehlt = {out[min(len(out) - 1, round(k * schritt))] for k in range(MAX_PUNKTE_HART)} | {out[-1]}
        knicke = pflicht & set(out)
        if len(gewaehlt | knicke) <= MAX_PUNKTE_HART:
            gewaehlt |= knicke
        # sonst (mehr Knicke als die harte Grenze erlaubt, Codex #795): die Grenze gilt, die gemessene Abweichung
        # unten zeigt, was dabei verloren geht
        out = sorted(gewaehlt)
    # erreichte Abweichung gegen die exakte Kurve messen (je neuer Abschnitt mit den ursprünglichen Stützpunkten)
    gemessen, k = 0.0, 0
    for a, b in zip(out, out[1:]):
        innen = []
        while k < n and us[k] <= a:
            k += 1
        while k < n and us[k] < b:
            innen.append(us[k])
            k += 1
        gemessen = max(gemessen, _sehne_max(c, a, b, innen))
    return out, gemessen, reduziert


def katalog(kanten_info, faces, art, kennung=None, abw=0.1, winkel=0.35, detail=False, zmin=0.0):
    """Kantenkatalog eines gemessenen Rohrs. kanten_info: [(Kante, {Flächenindex})] (step_geometrie), faces:
    TopTools_IndexedMapOfShape der Flächen, art: {Flächenindex: 'A' | 'I' | 'S' | …}, kennung(Kante) -> Nummer der
    Kontur in konturen_liste oder None (step_geometrie.linien_kennung), abw/winkel wie das 3D-Netz.
    Ergebnis: (zusammenfassung, kanten) – kanten nur mit detail (sonst None), je Kante ein dict wie oben, mit detail
    zusätzlich "z" = Linienzug für die Anzeige."""
    kanten, fehler = [], []
    # C-2026-002 Paket 3/3b: Schnittkanten (Kontur, Schnitt, Naht) immer exakt, auch über MAX_KANTEN_2D3D Kanten;
    # Modellkanten exakt bis zur Rechenschrittgrenze ARBEIT_2D3D, danach Stichprobe; über MAX_KANTEN_2D3D nicht geprüft
    pruefen_2d3d = len(kanten_info) <= MAX_KANTEN_2D3D
    pruefung = dict(alle_modell=pruefen_2d3d, rest=ARBEIT_2D3D)
    for nr, (e, fi) in enumerate(kanten_info):
        try:
            kanten.append(_kante(nr, TopoDS.Edge(e), fi, faces, art, kennung, abw, pruefung, detail, winkel,
                                 zmin))
        except Exception as x:  # noqa: BLE001 – eine Kante ohne Datensatz wird gezählt, nie still übergangen
            fehler.append(f"Kante {nr}: {type(x).__name__}")
    zus = zusammenfassung(kanten, len(kanten_info), fehler, pruefen_2d3d)
    return zus, (kanten if detail else None)


def _kante(nr, e, fi, faces, art, kennung, abw, pruefung, detail, winkel, zmin):
    flaechen = [TopoDS.Face(faces.FindKey(f)) for f in sorted(fi)]
    arten = sorted({art.get(f, "?") for f in fi})
    entartet = BRep_Tool.Degenerated_s(e)
    c = BRepAdaptor_Curve(e)
    kurve = kurvenart(c)
    laenge = 0.0 if entartet else kurvenlaenge(c)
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
    if isinstance(pruefung, bool):      # Aufruf wie vor Paket 3: alle oder keine
        pruefung = dict(alle_modell=pruefung, rest=math.inf)
    schnitt = rolle != MODELL
    if not entartet and (schnitt or pruefung["alle_modell"]):
        exakt = schnitt or pruefung["rest"] > 0
        if not schnitt and exakt:
            pruefung["rest"] -= GEWICHT_2D3D.get(kurve, GEWICHT_2D3D_SONST)
        m, ohne, nachweis = _abw_2d3d(e, flaechen, exakt)
        d["abw_2d3d"] = None if m is None else round(m, 6)
        d["ohne_flaechenkurve"] = ohne
        d["nachweis"] = nachweis or KEINE       # keine Flächenkurve: nichts zu vergleichen
    elif not entartet:
        d["pruefung_2d3d"] = False      # nicht geprüft, nicht „ohne Abweichung“ (C-2026-002 Paket 1)
        d["nachweis"] = KEINE
    if rolle == KONTUR:
        # Netz-Linie (Schneidfolge) wie linien_abweichung, dazu die genaue Anzeige-Linie (G1) aus denselben Stützpunkten
        c_l, us = linien_parameter(e, abw)
        _, genau, netz_max = genaue_parameter(c_l, us)
        d["abw_linie"] = round(netz_max + RUNDUNG_NETZ, 4)
        # angezeigt wird die Netz-Linie, solange sie samt zweiter Rundung (step_messen dreht das Netz auf die
        # 0°-Richtung) genau genug ist (step_geometrie._genaue_linie), sonst die genaue
        netz_zweimal = netz_max + 2 * RUNDUNG_NETZ
        d["abw_linie_genau"] = round(netz_zweimal, 4) if netz_zweimal <= LINIE_GENAU_MM else round(genau, 4)
    if detail and not entartet:
        d["z"] = anzeige_linie(e, abw, winkel, zmin, d)     # über MAX_PUNKTE_ANZEIGE: abw_anzeige usw. an d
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
    genau = [d["abw_linie_genau"] for d in kanten if d.get("abw_linie_genau") is not None]
    nachweise = {}
    for d in kanten:
        if d.get("nachweis"):
            nachweise[d["nachweis"]] = nachweise.get(d["nachweis"], 0) + 1
    stich_schnitt = sum(1 for d in kanten if d.get("nachweis") in (STICHPROBE, FEHLGESCHLAGEN) and d["rolle"] != MODELL)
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
        max_abw_linie_genau_mm=max(genau) if genau else None,
        pruefung_2d3d=bool(pruefen_2d3d),
        nachweis_2d3d=nachweise, stichprobe_schnitt=stich_schnitt,
        ungeprueft_2d3d=sum(1 for d in kanten if d.get("pruefung_2d3d") is False),
        stichprobe_modell=sum(1 for d in kanten if d.get("nachweis") in (STICHPROBE, FEHLGESCHLAGEN)
                              and d["rolle"] == MODELL))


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
