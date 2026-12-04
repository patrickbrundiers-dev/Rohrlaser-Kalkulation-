"""Grenzfälle der Endenerkennung (Entwicklungsauftrag C-2026-002, Paket 5, Patrick 03.12.2026).

Prüfteile tests/step_enden_grenzfaelle (Generator tests/erzeuge_enden_grenzfaelle.py, Sollwerte dort in SOLL aus der
Konstruktion) und die zusammengesetzten Sonderkonturen S03/S07/S08 mit T09, gemessen wie das Programm
(--enden geometrie) im Original und in festen Lagen (90° um X, 90° um Y, 120° um die Raumdiagonale), zwei
Zufallslagen (Seed 2026002) und mit großen Verschiebungen 10⁵ und 10⁶ mm (Rundung der Ebenen-Kennung, B5-1).

G1 Jede Lage misst wie das Original: Profil, Länge, Schneidweg, Endform/Schnittlänge/Gehrung je Ende, Konturen,
   Prüfstatus (TP-5.1, 5.2, 5.8, 5.9, 5.11; große Verschiebungen).
G2 Sollwerte aus der Konstruktion: Länge, Gehrungswinkel ± 0,05° (auch 0,5°, 1° und steil 80°), Endform; die
   aufwändigere bzw. größere Endfläche ist Ende A (TP-5.3 bis 5.7).
G3 Querschnittswechsel und Kegelrohr werden nie als plausibles Rohrprofil gemessen (TP-5.10).

Die Regel „aufwändigeres Ende = Ende A“ wird hier nur geprüft, nicht geändert (Konzept K-2026-002 Abschnitt 8).

Aufruf: python tests/test_step_enden_grenzfaelle.py
"""
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER), str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]
MESSEN = HIER.parent / "programm" / "step_messung" / "step_messen.py"

from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform  # noqa: E402
from OCP.IFSelect import IFSelect_RetDone  # noqa: E402
from OCP.Interface import Interface_Static  # noqa: E402
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer  # noqa: E402
from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec  # noqa: E402

import erzeuge_enden_grenzfaelle as eg  # noqa: E402

GRENZ = sorted((HIER / "step_enden_grenzfaelle").glob("E*.step"))
ZUSAMMEN = [HIER / "step_sonderkonturen" / f"{n}.step" for n in ("S03_RR48-3x3_Sattel_Gehrung30",
                                                                  "S07_QR40x3_schraeg_Bohrung",
                                                                  "S08_RR42-4x2_Fischmaul_Langloch")] + \
    [HIER / "step_kurven" / "T09_QR50x3_Fase_Ende.step"]
FEST = [((1, 0, 0), 90.0, (0, 0, 0)), ((0, 1, 0), 90.0, (0, 0, 0)), ((1, 1, 1), 120.0, (0, 0, 0)),
        ((0, 0, 1), 30.0, (1e5, -1e5, 1e5)), ((1, 0, 1), 60.0, (1e6, 1e6, -1e6))]
ZUFALL = 2
fehler = []


def ok(text):
    print("OK:", text)


def pruefe(bedingung, text):
    if not bedingung:
        fehler.append(text)
        print("FEHLER:", text)


def lagen_schreiben(quelle, ziel, rnd):
    r = STEPControl_Reader()
    assert r.ReadFile(str(quelle)) == IFSelect_RetDone, quelle
    r.TransferRoots()
    form = r.OneShape()
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    lagen = list(FEST) + [((rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(-1, 1)),
                           math.degrees(rnd.uniform(0.2, 2 * math.pi - 0.2)),
                           tuple(rnd.uniform(-2000, 2000) for _ in range(3))) for _ in range(ZUFALL)]
    out = []
    for i, (achse, grad, schub_v) in enumerate(lagen):
        drehung = gp_Trsf()
        drehung.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(*achse)), math.radians(grad))
        schub = gp_Trsf()
        schub.SetTranslation(gp_Vec(*schub_v))
        w = STEPControl_Writer()
        w.Transfer(BRepBuilderAPI_Transform(form, schub.Multiplied(drehung), True).Shape(), STEPControl_AsIs)
        p = ziel / f"{quelle.stem}__lage{i + 1}.step"
        w.Write(str(p))
        out.append(p)
    return out


def messen(pfade, ziel):
    erg = ziel / f"m{len(list(ziel.glob('m*.json')))}.json"
    r = subprocess.run([sys.executable, str(MESSEN), "--abwicklungskern", "an", "--enden", "geometrie", "--ausgabe",
                        str(erg.with_suffix(".txt")), "--json", str(erg), *map(str, pfade)],
                       capture_output=True, text=True, timeout=3000)
    assert r.returncode in (0, 1), r.stderr[-2000:]
    return {Path(f["datei"]).stem: f for f in json.loads(erg.read_text(encoding="utf-8"))["dateien"]}


def _r(x, schritt):
    return None if x is None else round(round(x / schritt) * schritt, 3)


def kennung(f):
    ks = f.get("koerper") or []
    if len(ks) != 1:
        return ("Körper", len(ks))
    k = ks[0]
    sw = k.get("schneidweg") or {}
    enden = [(e.get("art"), e.get("form"), _r(e.get("schnittlaenge"), 0.1), _r(e.get("gehrung"), 0.1))
             for e in k.get("enden") or () if e.get("art") in ("Ende A", "Ende B")]
    konturen = sorted((c.get("art") or "", _r(c.get("z"), 0.1)) for c in k.get("konturen") or ())
    return (k.get("bauteiltyp"), k.get("profil_id_vorschlag"), _r(k.get("laenge"), 0.05), _r(sw.get("gesamt"), 0.1),
            _r(sw.get("ende_a"), 0.1), _r(sw.get("ende_b"), 0.1), _r(sw.get("innen"), 0.1), tuple(enden),
            tuple(konturen), k.get("pruefstatus"))


def enden(f):
    return {e["art"]: e for e in f["koerper"][0].get("enden") or () if e.get("art") in ("Ende A", "Ende B")}


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    rnd = random.Random(2026002)
    dateien = GRENZ + ZUSAMMEN
    assert len(GRENZ) == len(eg.SOLL), "Prüfteile fehlen: python tests/erzeuge_enden_grenzfaelle.py"
    gedreht = {d.stem: lagen_schreiben(d, tmp, rnd) for d in dateien}
    orig = messen(dateien, tmp)
    lagen = messen([p for ps in gedreht.values() for p in ps], tmp)

    # G1 Lagen
    n = 0
    for name, ps in gedreht.items():
        soll = kennung(orig[name])
        for p in ps:
            n += 1
            ist = kennung(lagen[p.stem])
            pruefe(ist == soll, f"G1 {p.stem}: anders als das Original\n  soll {soll}\n  ist  {ist}")
    ok(f"G1 {n} Lagen (fest, zufällig, verschoben bis 10⁶ mm) von {len(dateien)} Teilen geprüft")

    # G2 Sollwerte aus der Konstruktion
    for name, s in eg.SOLL.items():
        f = orig[name]
        if name.startswith("E10"):
            continue
        k = f["koerper"][0] if len(f.get("koerper") or ()) == 1 else None
        pruefe(k is not None, f"G2 {name}: nicht genau ein Körper")
        if k is None:
            continue
        e = enden(f)
        if s["laenge"] is not None:
            pruefe(abs(k["laenge"] - s["laenge"]) <= 0.05, f"G2 {name}: Länge {k['laenge']} statt {s['laenge']:.3f}")
        gehrungen = sorted(x for x in s["gehrung"] if x is not None)
        gemessen = sorted(x["gehrung"] for x in e.values() if x.get("form") == "Gehrung")
        pruefe(len(gemessen) == len(gehrungen) and all(abs(a - b) <= 0.05 for a, b in zip(gemessen, gehrungen)),
               f"G2 {name}: Gehrung {gemessen} statt {gehrungen}")
        if s["ende_a"] == "gehrung":
            pruefe(e["Ende A"]["form"] == "Gehrung" and e["Ende B"]["form"] == "gerade", f"G2 {name}: Enden {e}")
        if s["ende_a"] == "ausklinkung":
            pruefe(e["Ende A"]["form"] == "komplex" and e["Ende B"]["form"] == "gerade", f"G2 {name}: Enden {e}")
        pruefe(k.get("pruefstatus") != "nicht messbar", f"G2 {name}: nicht messbar")
    # gleiche Gehrungen: E02 30,05° ist die größere Endfläche (länger) und deshalb Ende A
    e = enden(orig["E02_QR40x3_Gehrung30_30-05"])
    pruefe(abs(e["Ende A"]["gehrung"] - 30.05) <= 0.01, f"G2 E02: Ende A {e['Ende A']}")
    # zwei komplexe Enden: Sattel R30 hat die größere Schnittfläche und ist Ende A
    e = enden(orig["E03_RR42-4x2_Sattel_R30_Fischmaul_R24"])
    pruefe(e["Ende A"]["schnittlaenge"] > e["Ende B"]["schnittlaenge"], f"G2 E03: {e}")
    # zwei Stufen 0,03/0,08 mm: das gestufte Ende ist Ende A (ENDE_A_TOL 0,05 mm trennt die beiden Stufen)
    e = enden(orig["E09_QR40x3_Stufen_0-03_0-08"])
    pruefe(e["Ende A"]["form"] == "komplex" and e["Ende B"]["form"] == "gerade", f"G2 E09: {e}")
    ok("G2 Sollwerte aus der Konstruktion: Länge, Gehrung ± 0,05°, Endform, Ende A")

    # G3 Querschnittswechsel / Kegel nie als plausibles Rohrprofil
    for name, f in (("E10_RR60-3_48-3_Absatz", orig["E10_RR60-3_48-3_Absatz"]),):
        pruefe(bool(f.get("koerper")), f"G3 {name}: kein Körper gemessen")
        k = (f.get("koerper") or [{}])[0]
        pruefe(k.get("bauteiltyp") != "Profil" or k.get("pruefstatus") != "plausibel",
               f"G3 {name}: als plausibles Profil gemessen ({k.get('profil_id_vorschlag')})")
    t13 = messen([HIER / "step_kurven" / "T13_Kegelrohr_60_40.step"], tmp)["T13_Kegelrohr_60_40"]
    pruefe(bool(t13.get("koerper")), "G3 Kegelrohr: kein Körper gemessen")
    k = (t13.get("koerper") or [{}])[0]
    pruefe(k.get("bauteiltyp") != "Profil" or k.get("pruefstatus") != "plausibel", "G3 Kegelrohr plausibel")
    ok("G3 Absatz und Kegelrohr nie als plausibles Rohrprofil")

if fehler:
    print(f"{len(fehler)} Fehler")
    sys.exit(1)
print("Alle Tests bestanden.")
