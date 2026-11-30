"""Kantenkatalog und Kurven-Prüfsatz (NexTube-Recherche „STEP-Import und Konturerkennung“, Patrick 30.11.2026,
Pakete K1 und K2).

Prüft:
- Abdeckung: jede Kante des Rohrs hat einen Datensatz (abdeckung 1,0, keine Ausnahme), keine Schnittkante ohne Kontur,
  Kanten laut Datei = gelesene Kanten.
- Kurventreue: Schnittlänge = Länge der exakten Konturkanten aus der STEP (0,01 mm) und = Sollwert der
  Konstruktionskurve (0,1 mm bzw. 0,2 %); Linienzug im 3D-Netz höchstens 0,05 mm neben der Kurve.
- Naht (C11): die Nahtkante des Mantels läuft durch die Bohrung, zählt als Naht und nie als Kontur.
- Fehlerfälle: offene Schale (C08) nicht messbar mit Grund; veränderlicher Querschnitt (T13) nie „plausibel“;
  Fase am Ende (T09) ohne fehlende Kante.
- Geometrieart (K3): facettiert = „Maße netzbegrenzt“ und nie „korrekt“, reines Netz nicht messbar ohne Absturz.
- Netz: Linienzüge der Konturen unverändert (gleiche Punkte wie vor dem Umbau), Ebene „Alle Kanten“ nur mit
  netz_kanten.

Aufruf: python tests/test_kantenkatalog.py
"""
import json
import math
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
import step_geometrie as g  # noqa: E402
import step_kantenkatalog as kk  # noqa: E402

ORDNER = HIER / "step_kurven"
SOLL = json.loads((HIER / "daten" / "kurven_pruefsatz_soll.json").read_text(encoding="utf-8"))
TOL = SOLL["toleranz"]
fehler = 0
_gemessen = {}


def fall(name):
    def deko(fn):
        global fehler
        try:
            fn()
            print(f"OK     {name}")
        except AssertionError as e:
            fehler += 1
            print(f"FEHLER {name}: {e}")
        return fn
    return deko


def messen(name, kanten=False):
    schluessel = (name, kanten)
    if schluessel not in _gemessen:
        g.einstellen({"netz_kanten": kanten})
        try:
            _gemessen[schluessel] = g.analysiere_datei(str(ORDNER / f"{name}.step"), True)
        finally:
            g.einstellen({})
    return _gemessen[schluessel]


def innen(t):
    return [d for d in t.konturen_liste if d["art"] not in ("Ende A", "Ende B")]


@fall("K2 Kurven-Prüfsatz: Schnittlänge = Konstruktion, Abdeckung 100 %, Bilanz ohne Befund")
def _():
    for name, s in SOLL["teile"].items():
        if s.get("schnittlaenge") is None:
            continue
        t = messen(name)[0]
        assert t.pruefstatus == "plausibel", f"{name}: {t.pruefstatus} {t.hinweise}"
        k = innen(t)
        assert len(k) == 1, f"{name}: {len(k)} Innenkonturen"
        soll, ist = s["schnittlaenge"], k[0]["schnittlaenge"]
        assert abs(ist - soll) <= max(TOL["laenge_mm"], TOL["laenge_rel"] * soll), f"{name}: {ist} statt {soll}"
        kat = t.kanten
        assert kat["abdeckung"] == 1.0 and not kat["ausnahmen"], f"{name}: {kat}"
        assert kat["schnitt_ohne_kontur"] == 0, f"{name}: Schnittkante ohne Kontur"
        assert (t.bilanz or {}).get("ok"), f"{name}: Bilanz {t.bilanz}"
        assert kat["max_abw_linie_mm"] is not None and kat["max_abw_linie_mm"] <= 0.05, f"{name}: {kat}"
        kz = (t.pruefung_datei or {}).get("kantenzahl") or {}
        assert kz.get("datei") == kz.get("gelesen") and kz.get("datei"), f"{name}: {kz}"


@fall("K1 Kurventreue: Schnittlänge = Länge der exakten Konturkanten der STEP")
def _():
    for name, s in SOLL["teile"].items():
        if s.get("schnittlaenge") is None:
            continue
        t = messen(name, kanten=True)[0]
        ka = t.netz["ka"]
        nr = t.konturen_liste.index(innen(t)[0])
        summe = sum(d["laenge"] for d in ka if d["rolle"] == kk.KONTUR and d["kontur"] == nr)
        # Bohrung im Rundrohr: Schnittlänge als 2D-Schnitt (Strahl zur Rohrmitte, STEP-JSON 1.11), die Kante der STEP
        # ist die 3D-Schnittkurve (63,287 mm wie R04 schnittlaenge_3d)
        bezug = 63.2869 if name.startswith("C11") else innen(t)[0]["schnittlaenge"]
        assert abs(summe - bezug) <= 0.01, f"{name}: Kanten {summe}, Bezug {bezug}"


@fall("K1 Kurvenarten der Konturkanten stehen im Katalog")
def _():
    erwartet = {"C01_QR50x3_Gerade": {"Gerade"}, "C02_QR50x3_Kreisbogen": {"Gerade", "Kreis"},
                "C09_QR50x3_Beschnitten": {"Gerade", "Kreis"}, "C06_QR50x3_BSpline": {"B-Spline"}}
    for name, arten in erwartet.items():
        t = messen(name, kanten=True)[0]
        nr = t.konturen_liste.index(innen(t)[0])
        ist = {d["kurve"] for d in t.netz["ka"] if d["kontur"] == nr}
        assert ist == arten, f"{name}: {ist}"
    t = messen("C06_QR50x3_BSpline")[0]
    assert t.kanten["freiform"] >= 2 and t.kanten["kurven"].get("B-Spline", 0) >= 2, t.kanten


@fall("K2 Naht (C11): Nahtkante läuft durch die Bohrung, zählt nie als Kontur")
def _():
    t = messen("C11_RR60-3x3_Naht", kanten=True)[0]
    nahte = [d for d in t.netz["ka"] if d["naht"]]
    assert nahte and all(d["rolle"] == kk.NAHT and d["kontur"] is None for d in nahte), nahte
    assert t.kanten["naehte"] == len(nahte)
    assert abs(innen(t)[0]["schnittlaenge"] - SOLL["teile"]["C11_RR60-3x3_Naht"]["schnittlaenge"]) <= 0.1


@fall("K2 Fehlerfälle: offene Schale nicht messbar mit Grund, Kegelrohr nie plausibel, Fase ohne fehlende Kante")
def _():
    t = messen("C08_QR50x3_Offset")[0]
    assert t.pruefstatus == "nicht messbar" and t.hinweise, (t.pruefstatus, t.hinweise)
    t = messen("T13_Kegelrohr_60_40")[0]
    assert t.pruefstatus != "plausibel" and t.hinweise, (t.pruefstatus, t.hinweise)
    t = messen("T09_QR50x3_Fase_Ende")[0]
    assert t.kanten["abdeckung"] == 1.0 and t.kanten["schnitt_ohne_kontur"] == 0, t.kanten
    assert (t.bilanz or {}).get("ok"), t.bilanz
    assert any("Fase" in h for h in t.hinweise), t.hinweise


@fall("K1 Netz: Linienzüge der Konturen wie vor dem Umbau, „Alle Kanten“ nur mit netz_kanten")
def _():
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GCPnts import GCPnts_AbscissaPoint
    from OCP.TopoDS import TopoDS
    t = messen("C02_QR50x3_Kreisbogen")[0]
    assert "ka" not in t.netz
    t2 = messen("C02_QR50x3_Kreisbogen", kanten=True)[0]
    assert t.netz["l"] == t2.netz["l"] and t.netz["p"] == t2.netz["p"], "Netz hängt von netz_kanten ab"
    assert len(t2.netz["ka"]) == t2.kanten["kanten"]
    assert all(len(d["z"]) >= 6 for d in t2.netz["ka"] if d["rolle"] != kk.ENTARTET)
    # bisherige Abtastung (bis 0.9.587 in dreiecksnetz) gegen linien_parameter
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    s = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, 0, 1)), 30.15, 400).Shape()
    ex = TopExp_Explorer(s, TopAbs_EDGE)
    while ex.More():
        e = ex.Current()
        for abw in (0.02, 0.24, 0.5):
            c = BRepAdaptor_Curve(TopoDS.Edge(e))
            u0, u1 = c.FirstParameter(), c.LastParameter()
            n = max(2, min(120, int(GCPnts_AbscissaPoint.Length_s(BRepAdaptor_Curve(TopoDS.Edge(e))) /
                                    max(abw * 4, 0.5)) + 1))
            alt = [u0 + (u1 - u0) * k / n for k in range(n + 1)]
            assert kk.linien_parameter(e, abw)[1] == alt, "Abtastung geändert"
        ex.Next()


@fall("K1 Datei: Kanten zählen, Vergleich und Kennung")
def _():
    text = b"ISO-10303-21;\nHEADER;\n#1=EDGE_CURVE('',#2,#3,#4,.T.);\n#5 = EDGE_CURVE ( '',#2,#3,#4,.T.);\n" \
           b"#6=ORIENTED_EDGE('',*,*,#1,.T.);\n"
    assert kk.datei_zaehlen(text) == 2
    assert kk.datei_zaehlen(b"kein step") is None
    assert "alle Kanten" in kk.datei_vergleich(5, 5)["hinweis"]
    assert "mehr" in kk.datei_vergleich(5, 7)["hinweis"] and "weniger" in kk.datei_vergleich(7, 5)["hinweis"]
    a = kk.signatur("Kreis", 62.83185, (1.0, -0.04, 200.0))
    assert a == kk.signatur("Kreis", 62.83186, (1.02, 0.04, 200.01)) and len(a) == 12
    assert a != kk.signatur("B-Spline", 62.83185, (1.0, 0.0, 200.0))
    z = kk.zusammenfassung([], 0)
    assert z["abdeckung"] == 1.0 and z["kanten"] == 0
    assert math.isclose(kk._abstand_strecke((0, 1, 0), (-1, 0, 0), (1, 0, 0)), 1.0)


@fall("K3 Geometrieart: B-Rep, facettiert (netzbegrenzt, nie korrekt), Netz (nicht messbar, kein Absturz)")
def _():
    import step_qualitaet as sq
    t = messen("C01_QR50x3_Gerade")[0]
    geo = t.pruefung_datei["geometrie"]
    assert geo["art"] == "B-Rep" and not geo["netzbegrenzt"] and geo["kurven"].get("Gerade"), geo
    t = messen("G01_RR60x3_facettiert")[0]
    geo = t.pruefung_datei["geometrie"]
    assert geo["art"] == "facettiert" and geo["netzbegrenzt"], geo
    assert t.qualitaet["status"] == "unsicher" and t.pruefstatus == "prüfen", (t.qualitaet["status"], t.hinweise)
    assert any(h.startswith(sq.NETZBEGRENZT) for h in t.hinweise), t.hinweise
    t = messen("G02_RR60x3_Netz")[0]
    geo = t.pruefung_datei["geometrie"]
    assert geo["art"] == "Netz" and geo["netzbegrenzt"], geo
    assert t.pruefstatus == "nicht messbar" and t.koerperart == g.NUR_NETZ and t.qualitaet["status"] == "fehlerhaft"
    # Text ohne Geometrie, gemischt, Verweise
    assert sq.geometrie_art(b"ISO-10303-21;\nDATA;\nENDSEC;")["art"] == "keine Geometrie"
    gem = sq.geometrie_art(b"#1=MANIFOLD_SOLID_BREP('',#2);\n#3=TESSELLATED_SOLID('',(#4),$);\n"
                           b"#5=DOCUMENT_FILE('a.stp','',$,#6,'',$);")
    assert gem["art"] == "gemischt" and not gem["netzbegrenzt"] and gem["verweise"] == 1, gem


if __name__ == "__main__":
    print("Fehler:", fehler)
    sys.exit(1 if fehler else 0)
