"""Enden lageunabhängig (Auftrag STEP-Import und Abwicklung, Patrick 29.11.2026 „Freigeben wie empfohlen“, PR A).

Vorher (main 0.9.577): Ende A war das Ende mit der kleineren Koordinate in der Datei. Rotationstest mit 54 Prüf-STEPs
in je 4 zufälligen Raumlagen: Maße, Profil und Schneidweg überall gleich, aber bei Teilen mit verschiedenen Enden 23
von 52 Lagen mit vertauschtem Ende A/B; die 45°-Gehrung am Rundrohr R02 in 4 von 4 Lagen „Schrägschnitt zweiachsig“.

L1 Rotationstest (--enden geometrie): jede Prüf-STEP in 3 zufälligen Lagen (fester Zufallsstart) gemessen wie das
   Original: Profil, Länge, Schneidweg gesamt/je Ende/innen, Endform und Schnittlänge je Ende, Konturen (Art, z ab
   Ende A), Prüfstatus.
L2 Regel: das aufwändigere Ende ist Ende A (Gehrung, Schrägschnitt, Sattel, Ausklinkung vor gerade), Ende B ist der
   Abschnittsschnitt; bei gleichen Enden liegt die Seite mit mehr Merkmalen (Schwerpunkt) an Ende A.
   Sonderkonturen (tests/step_sonderkonturen, erzeuge_sonderkonturen.py): Schlitz, Stufe, Sattel + Gehrung, V-Kerbe,
   Zapfen, schräger Abzweig, zweiachsige Schräge mit Bohrung, Fischmaul, Halbkreis, zwei komplexe Enden.
L3 Rundrohr: eine ebene Schräge ist immer eine Gehrung mit Richtung.
L4 Modus datei (Vorgabe ohne Angabe): unverändert wie bisher.
L5 Einstellung step_enden: Vorgabe geometrie → --enden geometrie, datei → ohne Angabe (Aufruf wie bisher).

Aufruf: python tests/test_step_enden_lage.py
"""
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]
MESSEN = HIER.parent / "programm" / "step_messung" / "step_messen.py"

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.IFSelect import IFSelect_RetDone  # noqa: E402
from OCP.Interface import Interface_Static  # noqa: E402
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer  # noqa: E402
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec  # noqa: E402

LAGEN = 3
DATEIEN = sorted(
    [p for p in (HIER / "step_referenz_konturen").glob("R0*.step")]
    + list((HIER / "step").glob("*.step")) + list((HIER / "step_konturen").glob("*.step"))
    + [p for p in (HIER / "step_regression").glob("R0[1-6]*.step")]
    + list((HIER / "step_sonderkonturen").glob("S*.step"))
    + [HIER / "step_referenz" / n for n in ("REF01_RE60x40x2_L1000.step", "REF02_QR40x40x2_L1000.step",
                                            "REF03_RR42-4x2_L1000.step", "REF08_QR40x2_Fasen_L800.step",
                                            "REF09_RE60x40x2_Gehrung45.step", "REF15_U50x30x3_Konturen.step")])


def ok(text):
    print("OK:", text)


def gedreht_schreiben(quelle, ziel, rnd):
    r = STEPControl_Reader()
    assert r.ReadFile(str(quelle)) == IFSelect_RetDone, quelle
    r.TransferRoots()
    form = r.OneShape()
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    out = []
    for i in range(LAGEN):
        drehung = gp_Trsf()
        drehung.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(rnd.uniform(-1, 1), rnd.uniform(-1, 1),
                                                            rnd.uniform(-1, 1))), rnd.uniform(0.2, 2 * math.pi - 0.2))
        schub = gp_Trsf()
        schub.SetTranslation(gp_Vec(*(rnd.uniform(-2000, 2000) for _ in range(3))))
        w = STEPControl_Writer()
        w.Transfer(BRepBuilderAPI_Transform(form, schub.Multiplied(drehung), True).Shape(), STEPControl_AsIs)
        p = ziel / f"{quelle.stem}__lage{i + 1}.step"
        w.Write(str(p))
        out.append(p)
    return out


def messen(pfade, ziel, *args):
    erg = ziel / f"m{len(list(ziel.glob('m*.json')))}.json"
    r = subprocess.run([sys.executable, str(MESSEN), "--abwicklungskern", "an", *args, "--ausgabe",
                        str(erg.with_suffix(".txt")), "--json", str(erg), *map(str, pfade)],
                       capture_output=True, text=True, timeout=3000)
    assert r.returncode in (0, 1), r.stderr[-2000:]
    return {Path(f["datei"]).stem: f for f in json.loads(erg.read_text(encoding="utf-8"))["dateien"]}


def _r(x, schritt):
    return None if x is None else round(round(x / schritt) * schritt, 3)


def kennung(f):
    """Lageunabhängige Messwerte eines Einzelteils (None bei mehreren Körpern)."""
    ks = f.get("koerper") or []
    if len(ks) != 1:
        return None
    k = ks[0]
    sw = k.get("schneidweg") or {}
    enden = [(e.get("art"), e.get("form"), _r(e.get("schnittlaenge"), 0.1), _r(e.get("gehrung"), 0.1))
             for e in k.get("enden") or () if e.get("art") in ("Ende A", "Ende B")]
    konturen = sorted((c.get("art") or "", _r(c.get("z"), 0.1)) for c in k.get("konturen") or ())
    return (k.get("bauteiltyp"), k.get("profil_id_vorschlag"), _r(k.get("laenge"), 0.05), _r(sw.get("gesamt"), 0.1),
            _r(sw.get("ende_a"), 0.1), _r(sw.get("ende_b"), 0.1), _r(sw.get("innen"), 0.1), tuple(enden),
            tuple(konturen), k.get("pruefstatus"))


def enden(f):
    return {e["art"]: e for e in f["koerper"][0]["enden"] if e.get("art") in ("Ende A", "Ende B")}


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    rnd = random.Random(20261129)
    gedreht = {}
    for d in DATEIEN:
        gedreht[d.stem] = gedreht_schreiben(d, tmp, rnd)
    orig = messen(DATEIEN, tmp, "--enden", "geometrie")
    lagen = messen([p for ps in gedreht.values() for p in ps], tmp, "--enden", "geometrie")
    einzel = abweichend = 0
    for name, ps in gedreht.items():
        soll = kennung(orig[name])
        for p in ps:
            ist = kennung(lagen[p.stem])
            if soll is None:
                assert ist is None, (p.stem, ist)
                continue
            einzel += 1
            if ist != soll:
                abweichend += 1
                print("ABWEICHUNG", p.stem, "\n  soll", soll, "\n  ist ", ist)
    assert abweichend == 0, f"{abweichend} von {einzel} Lagen anders als das Original"
    ok(f"L1 Rotationstest: {einzel} gedrehte Lagen von {len(DATEIEN)} Prüf-STEPs gleich wie das Original")

    # L2: das aufwändigere Ende ist Ende A
    for name, form_a in (("T04_RE60x40x3_Gehrung", "Gehrung"), ("REF09_RE60x40x2_Gehrung45", "Gehrung"),
                         ("R03_QR50x3_schraeg_20_10", "Schrägschnitt zweiachsig"),
                         ("R07_RR42-4x2_Sattel60-3", "komplex"), ("R09_RE60x40x3_Ende_mehrfach", "komplex"),
                         ("S01_QR40x3_Schlitz_Ende", "komplex"), ("S02_RE60x40x3_Stufe", "komplex"),
                         ("S04_QR50x3_V_Kerbe", "komplex"), ("S05_RE80x40x3_Zapfen", "komplex"),
                         ("S06_RR60-3x3_Abzweig45", "komplex"), ("S07_QR40x3_schraeg_Bohrung", "Schrägschnitt zweiachsig"),
                         ("S08_RR42-4x2_Fischmaul_Langloch", "komplex"), ("S09_RE60x40x3_Halbkreis", "komplex")):
        e = enden(orig[name])
        assert e["Ende A"]["form"] == form_a and e["Ende B"]["form"] == "gerade", (name, e)
    # Sattel an Ende A der Konstruktion, Gehrung an Ende B: Sattel bleibt Ende A, die Gehrung ist der Abschnittsschnitt
    e = enden(orig["S03_RR48-3x3_Sattel_Gehrung30"])
    assert e["Ende A"]["form"] == "komplex" and e["Ende B"]["form"] == "Gehrung", e
    # gleiche (gerade) Enden: die Bohrung 75 mm neben der Mitte liegt näher an Ende A
    k = orig["T03_QR40x3_L2150_Bohrung"]["koerper"][0]
    assert all(c["z"] < k["laenge"] / 2 for c in k["konturen"] if c.get("art") == "Bohrung"), k["konturen"]
    ok("L2 aufwändigeres Ende = Ende A, Ende B gerade (Abschnittsschnitt); gleiche Enden: Merkmale näher an Ende A")

    # L3: Rundrohr-Gehrung in jeder Lage
    for p in [HIER / "step_referenz_konturen" / "R02_RR48-3x3_Gehrung45.step"] + gedreht["R02_RR48-3x3_Gehrung45"]:
        f = orig.get(p.stem) or lagen[p.stem]
        e = enden(f)["Ende A"]
        assert e["form"] == "Gehrung" and abs(e["gehrung"] - 45) < 0.05, (p.stem, e)
    ok("L3 Rundrohr: ebene Schräge 45° in jeder Lage als Gehrung")

    # L4: Modus datei wie bisher (Ende A = kleinere Koordinate in der Datei)
    alt = messen([HIER / "step" / "T04_RE60x40x3_Gehrung.step"], tmp)
    e = enden(alt["T04_RE60x40x3_Gehrung"])
    assert e["Ende A"]["form"] == "gerade" and e["Ende B"]["form"] == "Gehrung", e
    ok("L4 Modus datei (ohne Angabe): Ende A wie bisher nach der Lage in der Datei")

from rohrlaser import step_einstellungen  # noqa: E402


class DB:
    def __init__(self, werte):
        self.werte, self.pfad = werte, str(HIER / "x.db")

    def einstellung(self, n):
        return self.werte.get(n)


args = step_einstellungen.mess_argumente(DB({}))
assert args[args.index("--enden") + 1] == "geometrie", args
assert "--enden" not in step_einstellungen.mess_argumente(DB({"step_enden": "datei"}))
ok("L5 Einstellung step_enden: Vorgabe geometrie → --enden geometrie, datei → Aufruf wie bisher")
print("Alle Tests bestanden.")
