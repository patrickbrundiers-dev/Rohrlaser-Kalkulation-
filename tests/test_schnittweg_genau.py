"""Schneidweg genau (Algorithmus 2.0 Paket 3, Befunde AA-01 und AA-02 aus docs/system-audit/ALGORITHMUS_AUDIT_2026.md).

Geprüft gegen geschlossene Formeln bzw. feine Integration (nicht gegen das Programm selbst):
- AA-01 step_kantenkatalog.kurvenlaenge: Ellipsen-Kanten (steile Rundrohr-Gehrung 80°, Ovalrohr) genau, Kreis und
  Gerade unverändert (bitgleich zum bisherigen GCPnts-Aufruf ohne Toleranz).
- AA-02 endkontur.schnittlaenge: V-Kerbe am Quadrat-/Rechteckrohr mit Eckradius = gerade Schnittlänge + Mehrlänge der
  Flanken; Rundrohr und scharfkantige Profile unverändert (Verhältnisregel wie bisher).
- AA-02 schneidweg.ende_3d: ebener Schnitt (Gehrung) am Kastenrohr mit Eckradius = Integral über die gerundete Kontur.

Aufruf: python tests/test_schnittweg_genau.py
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))

from rohrlaser import endkontur as ek, optimierung as opt, schneidweg as sw, skizze as sk  # noqa: E402

fehler = []


def pruef(bed, text):
    if not bed:
        fehler.append(text)
        print("FEHLER", text)


def ellipse_genau(a, b, n=200000):
    """Umfang einer Ellipse mit Halbachsen a, b durch Mittelpunktregel (n Schritte, Fehler ≪ 1e-6 mm)."""
    h = 2 * math.pi / n
    return sum(math.hypot(a * math.sin((i + .5) * h), b * math.cos((i + .5) * h)) * h for i in range(n))


def test_kurvenlaenge():
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.GCPnts import GCPnts_AbscissaPoint
    from OCP.gp import gp_Ax2, gp_Circ, gp_Dir, gp_Elips, gp_Pnt
    import step_kantenkatalog as kk

    r = 60.3 / 2
    for winkel in (45, 60, 80):     # Gehrung am Rundrohr: Ellipse mit a = r / cos(w), b = r
        a = r / math.cos(math.radians(winkel))
        e = BRepBuilderAPI_MakeEdge(gp_Elips(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), a, r)).Edge()
        lg = kk.kurvenlaenge(BRepAdaptor_Curve(e))
        soll = ellipse_genau(a, r)
        pruef(abs(lg - soll) < 1e-6, f"Ellipse Gehrung {winkel}°: {lg:.6f} statt {soll:.6f}")
    # Ovalrohr EO 60×30
    e = BRepBuilderAPI_MakeEdge(gp_Elips(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 30, 15)).Edge()
    lg, soll = kk.kurvenlaenge(BRepAdaptor_Curve(e)), ellipse_genau(30, 15)
    pruef(abs(lg - soll) < 1e-6, f"Ellipse 60×30: {lg:.6f} statt {soll:.6f}")
    # Kreis und Gerade: bitgleich zum bisherigen Aufruf
    k = BRepBuilderAPI_MakeEdge(gp_Circ(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), r)).Edge()
    g = BRepBuilderAPI_MakeEdge(gp_Pnt(0, 0, 0), gp_Pnt(3, 4, 12)).Edge()
    for kante, name in ((k, "Kreis"), (g, "Gerade")):
        c = BRepAdaptor_Curve(kante)
        pruef(kk.kurvenlaenge(c) == GCPnts_AbscissaPoint.Length_s(c), f"{name} nicht bitgleich")
    print("OK     AA-01 Kantenlänge: Ellipsen genau (Gehrung 45/60/80°, Oval), Kreis/Gerade bitgleich")


def test_endkontur():
    v_k = dict(typ="V-Kerbe", breite=20, tiefe=15, versatz=0, richtung=0)
    for form, a, b in (("Quadratrohr", 40, 40), ("Rechteckrohr", 60, 40)):
        prof = dict(form=form, a=a, b=b, wand=3)
        qs = sk.Querschnitt(prof)
        gerade = opt.schnittlaenge(form, a, b, 3)
        # V-Kerbe oben und unten (beide Wände in Richtung 0°), Flanken eben: + 2 × (2 · √(10² + 15²) − 20)
        soll = gerade + 2 * (2 * math.hypot(10, 15) - 20)
        ist = ek.schnittlaenge(qs, v_k, gerade)
        pruef(abs(ist - soll) < 0.005, f"V-Kerbe {form} {a}×{b} r{qs.radius:g}: {ist:.4f} statt {soll:.4f}")
    # Rundrohr: Verhältnisregel wie bisher (Mantel ist abwickelbar, Umfang = gerade Schnittlänge)
    prof = dict(form="Rundrohr", a=42.4, b=42.4, wand=2)
    qs = sk.Querschnitt(prof)
    pk = ek.umriss(qs, v_k)
    ring = pk + [[pk[0][0] + qs.umfang, pk[0][1]]]
    lg = sum(math.hypot(s1 - s0, d1 - d0) for (s0, d0), (s1, d1) in zip(ring, ring[1:]))
    gerade = opt.schnittlaenge("Rundrohr", 42.4, 42.4, 2)
    pruef(ek.schnittlaenge(qs, v_k, gerade) == gerade * lg / qs.umfang, "Rundrohr nicht wie bisher")
    pruef(not ek._mit_eckradius(qs), "Rundrohr mit Eckradius?")
    print("OK     AA-02 Endkontur: V-Kerbe am Kastenrohr mit Radius genau, Rundrohr wie bisher")


def bogen_integral(B, H, r, w, n=200000):
    t, c = math.tan(math.radians(w)), 1 / math.cos(math.radians(w))
    arc = sum(r * math.sqrt(1 + t * t * math.sin((i + .5) * math.pi / 2 / n) ** 2) * math.pi / 2 / n
              for i in range(n))
    return 2 * (B - 2 * r) * c + 2 * (H - 2 * r) + 4 * arc


def test_ende_3d():
    for form, a, b in (("Quadratrohr", 40, 40), ("Rechteckrohr", 60, 40)):
        prof = dict(form=form, a=a, b=b, wand=3)
        r = sk.Querschnitt(prof).radius
        for w in (30, 45, 60):
            t = math.tan(math.radians(w))
            ist_x = sw.ende_3d(prof, [["E", t, 0.0, 0.0]], "max")
            ist_y = sw.ende_3d(prof, [["E", 0.0, t, 0.0]], "max")
            pruef(abs(ist_x - bogen_integral(a, b, r, w)) < 0.01, f"ende_3d {form} {w}° x: {ist_x:.4f}")
            pruef(abs(ist_y - bogen_integral(b, a, r, w)) < 0.01, f"ende_3d {form} {w}° y: {ist_y:.4f}")
    print("OK     AA-02 ende_3d: ebener Schnitt am Kastenrohr mit Radius = Integral über die gerundete Kontur")


BILANZ = ["step_enden_grenzfaelle/E08_RR60-3x3_Gehrung80", "step_enden_grenzfaelle/E04_RR42-4x2_kurz_Gehrung45",
          "step_enden_grenzfaelle/E02_QR40x3_Gehrung30_30-05", "step_referenz_konturen/R02_RR48-3x3_Gehrung45",
          "step_referenz/REF09_RE60x40x2_Gehrung45", "step/T04_RE60x40x3_Gehrung", "step/T03_QR40x3_L2150_Bohrung"]


def test_laengenbilanz():
    import json
    import subprocess
    import tempfile
    sys.path.insert(0, str(HIER.parent / "werkzeuge"))
    import laengenbilanz as lb
    messen = HIER.parent / "programm" / "step_messung" / "step_messen.py"
    pfade = [HIER / f"{n}.step" for n in BILANZ]
    with tempfile.TemporaryDirectory() as tmp:
        erg = Path(tmp) / "messung.json"
        r = subprocess.run([sys.executable, str(messen), "--abwicklungskern", "an", "--enden", "geometrie", "--ausgabe",
                            str(erg.with_suffix(".txt")), "--json", str(erg), *map(str, pfade)],
                           capture_output=True, text=True, timeout=3000)
        pruef(r.returncode in (0, 1), f"Messung: {r.stderr[-500:]}")
        n_dateien = len(json.loads(erg.read_text(encoding="utf-8"))["dateien"]) if erg.exists() else 0
        liste = lb.enden(tmp)
    pruef(n_dateien == len(pfade), f"{n_dateien} von {len(pfade)} Dateien gemessen")
    pruef(len(liste) >= 2 * len(pfade), f"nur {len(liste)} Enden verglichen")
    pruef(any(z[4] == 80 for z in liste), "steile Gehrung 80° fehlt in der Bilanz")
    for z in liste:
        pruef(abs(z[5] - z[6]) <= 0.02, f"Längenbilanz {z[0]} {z[2]} {z[3]} {z[4]:g}°: STEP {z[5]} ≠ Rechner {z[6]}")
    print(f"OK     Längenbilanz STEP ↔ Rechner: {len(liste)} Enden aus {len(pfade)} Prüf-STEPs ± 0,02 mm")


if __name__ == "__main__":
    test_kurvenlaenge()
    test_endkontur()
    test_ende_3d()
    test_laengenbilanz()
    if fehler:
        print(f"{len(fehler)} Fehler")
        sys.exit(1)
    print("Alle Prüfungen bestanden.")
