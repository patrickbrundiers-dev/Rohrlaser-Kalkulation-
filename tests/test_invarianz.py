"""Invarianz der STEP-Messung (Algorithmus 3.0, Paket Q1; Auftrag Algorithmus 2.0 Abschnitt 11.3).

Dieselbe Geometrie muss fachlich gleich gemessen werden, egal wie sie in der Datei liegt:
- I1 Drehung um eine schräge Achse (37° um (1, 1, 0)) und Verschiebung
- I2 Spiegelung an einer Ebene (Schneidweg, Länge und Maße gleich)
- I3 Einheit Zoll statt mm (der Leser rechnet zurück)
- I4 zwei Instanzen derselben Geometrie in einer Datei: beide Körper gleich
- I5 Verschiebung um 10 km
Verglichen werden Profilform, Außenmaße, Wand, Querschnittsfläche, Länge, Schneidweg, Ende A + Ende B (ohne
Reihenfolge), Innenkonturen und Zahl der Einstiche; Grenze 0,001 mm (Fläche 0,01 mm²). Die Prüfteile entstehen beim
Lauf aus den Prüf-STEPs im Repository in einem temporären Ordner.

Aufruf: python tests/test_invarianz.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER), str(HIER.parent / "programm" / "step_messung")]
import step_messen  # noqa: E402
from formen_baukasten import lage, verschiebe  # noqa: E402
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf  # noqa: E402
from OCP.IFSelect import IFSelect_RetDone  # noqa: E402
from OCP.Interface import Interface_Static  # noqa: E402
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer  # noqa: E402
from OCP.TopoDS import TopoDS_Compound  # noqa: E402
from OCP.BRep import BRep_Builder  # noqa: E402

TOL, TOL_F = 0.001, 0.01
GRUNDTEILE = ("step/T03_QR40x3_L2150_Bohrung.step", "step/T04_RE60x40x3_Gehrung.step",
              "step_enden_grenzfaelle/E03_RR42-4x2_Sattel_R30_Fischmaul_R24.step",
              "step_enden_grenzfaelle/E08_RR60-3x3_Gehrung80.step",
              "step_enden_grenzfaelle/E09_QR40x3_Stufen_0-03_0-08.step")
WERTE = ("abm_a", "abm_b", "wandstaerke", "laenge", "schneidweg", "innen")
fehler = 0


def pruefe(bed, text):
    global fehler
    print("OK    " if bed else "FEHLER", text)
    fehler += 0 if bed else 1


def _still(fn):
    fd, alt = sys.stdout.fileno(), os.dup(sys.stdout.fileno())
    sys.stdout.flush()
    os.dup2(os.open(os.devnull, os.O_WRONLY), fd)
    try:
        return fn()
    finally:
        os.dup2(alt, fd)


def lies(pfad):
    r = STEPControl_Reader()
    assert _still(lambda: r.ReadFile(str(pfad))) == IFSelect_RetDone, pfad
    _still(r.TransferRoots)
    return r.OneShape()


def schreib(form, pfad, einheit="MM"):
    def tun():
        Interface_Static.SetCVal_s("write.step.unit", einheit)
        try:
            w = STEPControl_Writer()
            w.Transfer(form, STEPControl_AsIs)
            return w.Write(str(pfad))
        finally:
            Interface_Static.SetCVal_s("write.step.unit", "MM")
    assert _still(tun) == IFSelect_RetDone, pfad
    return pfad


def spiegeln(form):
    t = gp_Trsf()
    t.SetMirror(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)))
    return BRepBuilderAPI_Transform(form, t, True).Shape()


def zwei(form):
    c, b = TopoDS_Compound(), BRep_Builder()
    b.MakeCompound(c)
    b.Add(c, form)
    b.Add(c, verschiebe(form, 0, 500, 0))
    return c


def messen(pfad):
    return [dict(zip(step_messen.SPALTEN, z)) for z in step_messen.zeilen(pfad)]


def zahl(m, k):
    try:
        return float(m.get(k) or 0)
    except (TypeError, ValueError):
        return 0.0


def gleich(a, b):
    """Liste der Abweichungen zwischen zwei Messzeilen (leer = gleich)."""
    ab = []
    if a.get("profilform") != b.get("profilform"):
        ab.append(f"Profil {a.get('profilform')} / {b.get('profilform')}")
    for k in WERTE:
        if abs(zahl(a, k) - zahl(b, k)) > TOL:
            ab.append(f"{k} {zahl(a, k):.4f} / {zahl(b, k):.4f}")
    if abs(zahl(a, "flaeche") - zahl(b, "flaeche")) > TOL_F:
        ab.append(f"flaeche {zahl(a, 'flaeche'):.3f} / {zahl(b, 'flaeche'):.3f}")
    ea = sorted((zahl(a, "ende_a"), zahl(a, "ende_b")))
    eb = sorted((zahl(b, "ende_a"), zahl(b, "ende_b")))
    if any(abs(x - y) > TOL for x, y in zip(ea, eb)):
        ab.append(f"Enden {ea} / {eb}")
    for k in ("konturen", "innen_konturen"):
        if str(a.get(k) or 0) != str(b.get(k) or 0):
            ab.append(f"{k} {a.get(k)} / {b.get(k)}")
    return ab


TMP = Path(tempfile.mkdtemp(prefix="invarianz_"))
for rel in GRUNDTEILE:
    name = Path(rel).stem
    basis = messen(HIER / rel)[0]
    pruefe(basis.get("profilform") and zahl(basis, "laenge") > 0, f"{name}: Basis gemessen "
           f"({basis.get('profilform')}, L {zahl(basis, 'laenge'):.2f}, Schneidweg {zahl(basis, 'schneidweg'):.2f})")
    form = lies(HIER / rel)
    faelle = {
        "I1 gedreht 37° und verschoben": schreib(lage(form), TMP / f"{name}_gedreht.step"),
        "I2 gespiegelt": schreib(spiegeln(form), TMP / f"{name}_gespiegelt.step"),
        "I3 Einheit Zoll": schreib(form, TMP / f"{name}_zoll.step", "INCH"),
        "I5 10 km verschoben": schreib(verschiebe(form, 1e7, -1e7, 5e6), TMP / f"{name}_10km.step"),
    }
    for fall, pfad in faelle.items():
        ab = gleich(basis, messen(pfad)[0])
        pruefe(not ab, f"{name} {fall}" + (": " + "; ".join(ab) if ab else ""))
    beide = messen(schreib(zwei(form), TMP / f"{name}_zwei.step"))
    ab = gleich(basis, beide[0]) + gleich(basis, beide[-1]) if len(beide) == 2 else [f"{len(beide)} Körper"]
    pruefe(not ab, f"{name} I4 zwei Instanzen in einer Datei" + (": " + "; ".join(ab) if ab else ""))

print(f"\n{fehler} Fehler")
sys.exit(1 if fehler else 0)
