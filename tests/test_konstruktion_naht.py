"""Schweißnaht je Knoten im Rahmengenerator gegen OpenCascade (Algorithmus 4.0, Paket R6, nur Prüfung/Anzeige).

konstruktion.naehte rechnet je Verbindung die Länge der Außenkante des anliegenden Endes mit schneidweg.ende. Hier
baut OpenCascade unabhängig davon die Außenmäntel der Rohre an ihrer berechneten Lage (lage = Ursprung, Achse, X aus
konstruktion.berechnen; Eckradius schneidweg.radius) und schneidet sie: am Stoß den verlängerten Mantel des
anschließenden Rohrs mit dem durchlaufenden Rohr (nur die Kurve auf der Seite des anschließenden Rohrs), an der
Gehrung den Mantel mit der Gehrungsebene (Winkelhalbierende der Achsen am Knoten). Länge mit GCPnts_AbscissaPoint,
Toleranz 1e-9. So prüft der Test Lage, Enden und Länge zugleich, für T-, Y- (schräge Strebe, Gegenrohr),
X-/Doppelstöße (zwei Rohre an einem Knoten), Sattel und Gehrung, Quadrat-, Rechteck- und Rundrohr.

Stöße gegen OCCT nur mit schmalerem Anschluss (T, X, Y, Sattel): bei gleich breiten Kastenrohren liegen die
Seitenflächen beider Rohre in einer Ebene und gleich dicke Rundrohre berühren sich tangential; OCCT liefert dort
zusammenfallende Flächen statt einer eindeutigen Kurve. Ebenso ausgelassen: Ecken, an denen das durchlaufende Rohr
endet (Stirn bündig in der Außenfläche des Anschlusses). Für gleich breite Kastenrohre prüft der Test stattdessen den
Spalt an der Kante (gerade Stirn über dem Kantenradius) gegen die Formel.

Aufruf: python tests/test_konstruktion_naht.py
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from OCP.BRepAdaptor import BRepAdaptor_Curve  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Section  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_Transform  # noqa: E402
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.GCPnts import GCPnts_AbscissaPoint  # noqa: E402
from OCP.gp import gp_Ax2, gp_Ax3, gp_Dir, gp_Pln, gp_Pnt, gp_Trsf  # noqa: E402
from OCP.TopAbs import TopAbs_EDGE  # noqa: E402
from OCP.TopExp import TopExp_Explorer  # noqa: E402
from OCP.TopoDS import TopoDS  # noqa: E402

from rohrlaser import konstruktion as ko, konstruktion_geometrie as kg, konstruktion_vorlagen as kv  # noqa: E402
from rohrlaser import schneidweg as sw, skizze as sk  # noqa: E402

GRENZE = 0.02           # mm je Naht
fehler, geprueft = [], []


def mantel(prof, z0, z1):
    """Außenkörper im Rohrsystem: X = Breite B, Y = Höhe H (wie konstruktion._abstand_aussen), Z = Achse."""
    qs = sk.Querschnitt(prof)
    if qs.r:
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, z0), gp_Dir(0, 0, 1)), qs.r, z1 - z0).Shape()
    b, h, r = qs.B, qs.H, sw.radius(prof)
    box = BRepPrimAPI_MakeBox(gp_Pnt(-b / 2, -h / 2, z0), b, h, z1 - z0).Shape()
    if r <= 0:
        return box
    f = BRepFilletAPI_MakeFillet(box)
    ex = TopExp_Explorer(box, TopAbs_EDGE)
    while ex.More():
        e = TopoDS.Edge(ex.Current())
        c = BRepAdaptor_Curve(e)
        p0, p1 = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        if abs(p0.X() - p1.X()) < 1e-9 and abs(p0.Y() - p1.Y()) < 1e-9:
            f.Add(r, e)
        ex.Next()
    return f.Shape()


def in_welt(shape, lage):
    o, z, x = lage[0:3], lage[3:6], lage[6:9]
    t = gp_Trsf()
    t.SetTransformation(gp_Ax3(gp_Pnt(*o), gp_Dir(*z), gp_Dir(*x)), gp_Ax3())
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def kurven(a, b, behalten):
    s = BRepAlgoAPI_Section(a, b)
    s.Build()
    lg, ex = 0.0, TopExp_Explorer(s.Shape(), TopAbs_EDGE)
    while ex.More():
        c = BRepAdaptor_Curve(TopoDS.Edge(ex.Current()))
        f0, f1 = c.FirstParameter(), c.LastParameter()
        pts = [c.Value(f0 + (f1 - f0) * i / 8) for i in range(9)]
        if all(behalten((p.X(), p.Y(), p.Z())) for p in pts):
            lg += GCPnts_AbscissaPoint.Length_s(c, 1e-9)
        ex.Next()
    return lg


def pruefen(name, k, profile, nur_gehrung=False):
    r = ko.berechnen(k, profile)
    assert r["status"] != "rot", (name, r["befunde"])
    assert not ko.fugen(k, profile, r), (name, ko.fugen(k, profile, r))
    pkt, _ = ko.punkte(k)
    els = {e["id"]: e for e in k["elemente"]}
    daten = r["elemente"]

    def prof(eid):
        return profile[els[eid].get("profil_id") or k.get("profil_id")]

    def gross(eid):
        qs = sk.Querschnitt(prof(eid))
        return max(qs.B, qs.H)
    for n in ko.naehte(k, profile, r):
        kn, (e1, e2) = n["knoten"], n["elemente"]
        p0 = pkt[kn]
        lg1 = float(daten[e1]["laenge"])
        lage1 = daten[e1]["lage"]
        z1 = lage1[3:6]
        am_a = els[e1]["von"] == kn
        w = z1 if am_a else kg.mal(z1, -1.0)                 # vom Knoten ins Rohr e1
        weit = 6 * max(gross(e1), gross(e2))
        rohr1 = in_welt(mantel(prof(e1), -weit if am_a else lg1 - weit, weit if am_a else lg1 + weit), lage1)
        if nur_gehrung and n["art"] != "Gehrung":
            continue
        if n["art"] == "Gehrung":
            z2 = daten[e2]["lage"][3:6]
            w2 = z2 if els[e2]["von"] == kn else kg.mal(z2, -1.0)
            nrm = kg.norm(kg.sub(w, w2))
            ebene = BRepBuilderAPI_MakeFace(gp_Pln(gp_Pnt(*p0), gp_Dir(*nrm)), -3 * weit, 3 * weit, -3 * weit,
                                            3 * weit).Face()
            occt = kurven(rohr1, ebene, lambda q: kg.laenge(kg.sub(q, p0)) < 2 * weit)
        else:
            if kn in (els[e2]["von"], els[e2]["bis"]):
                continue                                      # Ecke: durchlaufendes Rohr endet hier (siehe oben)
            lg2 = float(daten[e2]["laenge"])
            rohr2 = in_welt(mantel(prof(e2), 0.0, lg2), daten[e2]["lage"])
            occt = kurven(rohr1, rohr2, lambda q: kg.skalar(kg.sub(q, p0), w) > 1e-6)
        d = n["laenge"] - occt
        ok_ = abs(d) <= GRENZE
        print(f"{'ok    ' if ok_ else 'FEHLER'} {d:+.4f} mm  {n['laenge']:9.3f} gegen {occt:9.3f}  "
              f"{name} {n['art']} {e1}/{e2} an {kn}")
        geprueft.append((name, n["art"]))
        if not ok_:
            fehler.append(f"{name} {kn} {e1}")


QR = {"QR 40x40x3": dict(form="Quadratrohr", a=40, b=40, wand=3, profil_id="QR 40x40x3")}
RE = {"RE 60x40x3": dict(form="Rechteckrohr", a=60, b=40, wand=3, profil_id="RE 60x40x3")}
RR = {"RR 42,4x2": dict(form="Rundrohr", a=42.4, wand=2, profil_id="RR 42,4x2")}
pruefen("Rechteckrahmen QR Gehrung", kv.demo_rechteck("QR 40x40x3"), QR)
pruefen("Trapez QR Gehrung", kv.demo_trapez("QR 40x40x3"), QR)
pruefen("Rechteckrahmen RE Gehrung", kv.demo_rechteck("RE 60x40x3"), RE)
pruefen("Frei QR", kv.demo_frei("QR 40x40x3"), QR, nur_gehrung=True)
pruefen("Portal QR", kv.demo_portal("QR 40x40x3"), QR, nur_gehrung=True)
PROF = {"QR 60x60x4": dict(form="Quadratrohr", a=60, b=60, wand=4, profil_id="QR 60x60x4"),
        "QR 30x30x2": dict(form="Quadratrohr", a=30, b=30, wand=2, profil_id="QR 30x30x2"),
        "RE 40x30x3": dict(form="Rechteckrohr", a=40, b=30, wand=3, profil_id="RE 40x30x3"),
        "RR 48,3x2": dict(form="Rundrohr", a=48.3, wand=2, profil_id="RR 48,3x2"),
        "RR 33,7x2": dict(form="Rundrohr", a=33.7, wand=2, profil_id="RR 33,7x2")}


def knoten_fall(durch, an, winkel_x=(90.0, -90.0, 45.0, -120.0)):
    """Durchlaufendes Rohr längs X (0 … 1200), an Knoten bei 200, 500, 800 die Anschlüsse: T (90°), X (90° und −90°
    am selben Knoten), Y (45°), Y stumpf (−120°)."""
    k = ko.neu(durch)
    kv._kn(k, "D0", 0, 0)
    kv._kn(k, "D1", 1200, 0)
    kv._el(k, "D", "D0", "D1", "Durchlauf")
    for i, (x, w) in enumerate(((200, winkel_x[0]), (500, winkel_x[0]), (500, winkel_x[1]), (800, winkel_x[2]),
                                (1000, winkel_x[3]))):
        kn = f"K{x}"
        if not any(q["id"] == kn for q in k["knoten"]):
            kv._kn(k, kn, x, 0)
        kv._kn(k, f"E{i}", round(x + 400 * math.cos(math.radians(w)), 6), round(400 * math.sin(math.radians(w)), 6))
        kv._el(k, f"A{i}", kn, f"E{i}", "Anschluss", profil_id=an)
    from rohrlaser import konstruktion_verbindung as kvb
    k["verbindungen"] = kvb.vorschlagen(k)
    return k


pruefen("QR 30 an QR 60 (T, X, Y)", knoten_fall("QR 60x60x4", "QR 30x30x2"), PROF)
pruefen("RE 40x30 an QR 60 (T, X, Y)", knoten_fall("QR 60x60x4", "RE 40x30x3"), PROF)
pruefen("RR 33,7 an RR 48,3 (Sattel, X, Y)", knoten_fall("RR 48,3x2", "RR 33,7x2"), PROF)
pruefen("QR 30 an RR 48,3 (T, X, Y)", knoten_fall("RR 48,3x2", "QR 30x30x2"), PROF)
# Spalt an der Kante bei gleich breiten Kastenrohren: gerade Stirn (Ecke außen mit Radius r) über dem Kantenradius r
# des durchlaufenden Rohrs. Größter Abstand dort, wo die Flanke der Stirn (x = B/2) über dem Radius liegt: r − 0 …
# geprüft gegen den Abstand Punkt (B/2 − r + r·cos φ, H/2) zum Radiusbogen, Maximum über φ.
k = kv.demo_untergestell_schraeg("QR 40x40x3")
r_ = ko.berechnen(k, QR)
sp = {n["knoten"] + n["elemente"][0]: n.get("spalt") for n in ko.naehte(k, QR, r_)}
rr = sw.radius(QR["QR 40x40x3"])
soll = max(math.hypot(rr * math.cos(math.radians(f)), rr) - rr for f in range(0, 91))   # Ecke über Bogenmitte
print(f"Spalt gleich breit {sp['VL1RV']} mm (Formel bis {soll:.2f} mm), Diagonale mit Gegenrohr {sp['DHLDH']} mm")
assert sp["DHLDH"] is not None and sp["DHLDH"] <= 0.01, sp                           # Gegenrohr-Ende liegt an
assert sp["VL1RV"] is not None and 0.5 < sp["VL1RV"] <= soll + 0.05, (sp, soll)
arten = {a for _, a in geprueft}
assert {"Gehrung", "Stoß"} <= arten and len(geprueft) >= 20, geprueft
# Anzeige: je Knoten eine Zeile (grün) und die Summe; nichts davon sperrt die Übernahme
k = kv.demo_rechteck("QR 40x40x3")
z = ko.naehte_befunde(ko.naehte(k, QR, ko.berechnen(k, QR)))
assert [b["stufe"] for b in z] == ["gruen"] * 5 and z[-1]["text"].startswith("Schweißnähte gesamt: 4 Nähte"), z
print(f"{len(geprueft)} Nähte geprüft")
print("ALLE OK" if not fehler else f"{len(fehler)} FEHLER: {fehler}")
sys.exit(1 if fehler else 0)
