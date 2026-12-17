"""Rohrenden aus Paket G2 (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“): aufgebohrte Enden (Katalog
B09) und Enden an zwei Rohren (Y-/K-Knoten, Katalog B07); dazu aus Paket G4 die Schweißfase an einer Bohrung (C11)
das Rundrohr mit Sicke (D02) und aus G5 eingezogene/abgeflachte Enden.

Ein Rundrohr, das an den Enden innen aufgebohrt ist (Supportpaket 14.12.2026: Ø25 × 4, Enden innen Ø18,63 × 25,4 mm),
hat einen geraden Endschnitt: die Bohrungswand läuft längs der Achse und wird nicht gelasert. Vorher hieß die
Endform „komplex“. Kurze Radiusstücke am Ende eines U-Profils sind keine Aufbohrung (Gegenprobe).
"""
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
sys.path[:0] = [str(WURZEL / "programm"), str(WURZEL / "programm" / "step_messung")]

import step_geometrie as sg  # noqa: E402

fehler = 0


def fall(name):
    def deko(f):
        global fehler
        try:
            f()
            print(f"OK     {name}")
        except Exception as ex:   # noqa: BLE001 – Testlauf: Fehler zählen und weiter
            fehler += 1
            print(f"FEHLER {name}: {type(ex).__name__}: {ex}")
        return f
    return deko


def _enden(t):
    return [k for k in t.konturen_liste if k["art"] in ("Ende A", "Ende B")]


@fall("Rundrohr mit aufgebohrten Enden: gerade, Hinweis, Schnittlänge π·25")
def _():
    t, = sg.analysiere_datei(str(HIER / "step_katalog" / "GK08_RR25x4_Enden_aufgebohrt.step"))
    assert t.profilform == "Rundrohr" and t.bauteiltyp == "Profil", (t.profilform, t.bauteiltyp)
    for e in _enden(t):
        assert e["form"] == "gerade" and e.get("aufgebohrt"), e
        assert abs(e["schnittlaenge"] - 78.54) < 0.01, e["schnittlaenge"]
        assert e["pruefung"]["vertrauen"] == "sicher", e["pruefung"]
    assert sum(sg.AUFGEBOHRT_HINWEIS in h for h in t.hinweise) == 2, t.hinweise


@fall("U-Profil: kurze Radiusstücke am Ende sind keine Aufbohrung")
def _():
    t, = sg.analysiere_datei(str(HIER / "step_profile" / "P01_U50x30x3_L800.step"))
    assert not any(e.get("aufgebohrt") for e in _enden(t)), _enden(t)
    assert not any(sg.AUFGEBOHRT_HINWEIS in h for h in t.hinweise), t.hinweise


@fall("Rundrohr ohne Aufbohrung bleibt unverändert gerade")
def _():
    t, = sg.analysiere_datei(str(HIER / "step" / "T01_RR42-4x2_L1250.step"))
    assert all(e["form"] == "gerade" and not e.get("aufgebohrt") for e in _enden(t)), _enden(t)


@fall("Absatz außen (abgedrehtes Ende) ist keine Aufbohrung, die Bohrung innen schon (Codex-Befund)")
def _():
    sys.path.insert(0, str(HIER))
    import erzeuge_testteile as et
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer

    def zylinder_mit_radius(form, r):
        ex = TopExp_Explorer(form, TopAbs_FACE)
        while ex.More():
            z = sg._zylinder(ex.Current())
            if z is not None and abs(z.Radius() - r) < 1e-6:
                return ex.Current()
            ex.Next()
        raise AssertionError(f"kein Zylinder r={r}")
    rr = et.rundrohr(25.0, 4.0, 300.0)
    ring = et.cut(et.zylinder((0, 0, -1), (0, 0, 1), 30.0, 11.0), et.zylinder((0, 0, -2), (0, 0, 1), 22.0, 13.0))
    abgedreht = et.cut(rr, ring)
    assert not sg._laengs_zylinder(zylinder_mit_radius(abgedreht, 11.0), 12.5)
    gebohrt = et.cut(rr, et.zylinder((0, 0, -1), (0, 0, 1), 18.63, 26.4))
    assert sg._laengs_zylinder(zylinder_mit_radius(gebohrt, 9.315), 12.5)
    assert not sg._laengs_zylinder(zylinder_mit_radius(gebohrt, 9.315), None)     # ohne Außenradius nie


@fall("Ende an zwei Rohren (Y-/K-Knoten): beide Gegenrohre, Hinweis, Schnittlänge unverändert")
def _():
    t, = sg.analysiere_datei(str(HIER / "step_katalog" / "GK01_RR42-4x2_Ende_an_zwei_Rohren.step"))
    a, b = _enden(t)
    assert not a.get("gegenrohre") and a["form"] == "gerade", a
    assert b["form"] == "komplex" and not b.get("gegenrohr"), b
    g = b.get("gegenrohre") or []
    assert len(g) == 2 and all(x["d"] == 60.3 and x["winkel"] == 0.0 for x in g), g
    assert sorted(round(x["richtung"]) for x in g) == [0, 90], g      # Gurte quer und längs
    assert abs(b["schnittlaenge"] - 137.9) < 0.05, b["schnittlaenge"]  # Integral, Katalog B07
    assert any(sg.ZWEI_ROHRE_HINWEIS in h for h in t.hinweise), t.hinweise


@fall("Sattel an einem Rohr bleibt ein Gegenrohr (kein Knoten)")
def _():
    t, = sg.analysiere_datei(str(HIER / "step_referenz_konturen" / "R07_RR42-4x2_Sattel60-3.step"))
    assert any(e.get("gegenrohr") for e in _enden(t)) and not any(e.get("gegenrohre") for e in _enden(t))
    assert not any(sg.ZWEI_ROHRE_HINWEIS in h for h in t.hinweise), t.hinweise


@fall("G4: Kegel durch die ganze Wand heißt Schweißfase, geschnitten wird Ø innen (wie jede Senkung)")
def _():
    t, = sg.analysiere_datei(str(HIER / "step_katalog" / "GK05_RE60x40x3_Bohrung_Schweissfase.step"))
    k, = [k for k in t.konturen_liste if k["art"] not in ("Ende A", "Ende B")]
    assert k["art"] == "Senkung" and k.get("schweissfase") and k["hinweis"] == sg.SCHWEISSFASE_HINWEIS, k
    assert k["durchmesser"] == 18.0 and abs(k["schnittlaenge"] - 56.55) < 0.01, k
    t, = sg.analysiere_datei(str(HIER / "step_konturen" / "K04_RE60x40x3_Senkung_Flowdrill.step"))
    assert not any(k.get("schweissfase") for k in t.konturen_liste), "Senkung mit Bohrung ist keine Schweißfase"


@fall("G4: Rundrohr mit Sicke bleibt Rohr in voller Länge, Sicke gemeldet und in 3D, kein Anbauteil")
def _():
    t, = sg.analysiere_datei(str(HIER / "step_katalog" / "GK07_RR42-4x2_Sicke.step"), netz=True)
    assert t.bauteiltyp == "Profil" and t.profilform == "Rundrohr", (t.bauteiltyp, t.profilform)
    assert abs(t.laenge - 300) < 0.01 and abs(t.abm_a - 42.4) < 0.01 and abs(t.wandstaerke - 2) < 0.01, t.laenge
    assert [k.get("form") for k in _enden(t)] == ["gerade", "gerade"], _enden(t)
    assert not t.anbauteile and not t.gravur, (t.anbauteile, t.gravur)
    h, = [h for h in t.hinweise if sg.SICKE_HINWEIS in h]
    assert "Wulst 2 mm, 10 mm breit" in h and "z = 150 mm" in h, h
    p = t.netz["p"]
    r = max((p[i] ** 2 + p[i + 1] ** 2) ** 0.5 for i in range(0, len(p), 3))
    assert abs(r - 23.2) < 0.05, f"3D ohne Wulst: r max {r}"
    t, = sg.analysiere_datei(str(HIER / "step_katalog" / "GK08_RR25x4_Enden_aufgebohrt.step"))
    assert not getattr(t, "sicken", None), "aufgebohrte Enden sind keine Sicke"


@fall("G4: außermittige Sicke, Rohr in der Datei umgedreht: z ab Ende A wie in der STEP (Codex-Befund)")
def _():
    import tempfile
    sys.path.insert(0, str(HIER))
    import erzeuge_katalog_teile as ek
    import erzeuge_testteile as et
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf
    form = ek._drehkoerper([(19.2, 0), (21.2, 0), (21.2, 75), (23.2, 78), (23.2, 82), (21.2, 85), (21.2, 300),
                            (19.2, 300), (19.2, 85), (21.2, 82), (21.2, 78), (19.2, 75)])
    tr = gp_Trsf()
    tr.SetRotation(gp_Ax1(gp_Pnt(0, 0, 0), gp_Dir(1, 0, 0)), 3.141592653589793)
    with tempfile.TemporaryDirectory() as ordner:
        for name, f in (("auf", form), ("ab", BRepBuilderAPI_Transform(form, tr, True).Shape())):
            et.schreibe(f, "SK_" + name, Path(ordner))
            t, = sg.analysiere_datei(str(Path(ordner) / f"SK_{name}.step"), netz=True)
            soll = abs(t.ende_a_global[2] - (80 if name == "auf" else -80))
            h, = [h for h in t.hinweise if sg.SICKE_HINWEIS in h]
            assert f"z = {soll:g} mm" in h, (name, soll, h)
            p = t.netz["p"]
            zw = [p[i + 2] for i in range(0, len(p), 3) if (p[i] ** 2 + p[i + 1] ** 2) ** 0.5 > 22.5]
            assert abs((min(zw) + max(zw)) / 2 - soll) < 0.1, (name, soll, min(zw), max(zw))


@fall("G4: Zylinderfläche in der Wandebene ist keine Bohrung (RP04), echte Bohrungen bleiben Bohrung")
def _():
    t, = sg.analysiere_datei(str(HIER / "step_rp" / "RP04_0106-35_2xD8_L700.step"))
    innen = [k for k in t.konturen_liste if k["art"] not in ("Ende A", "Ende B")]
    assert [k["art"] for k in innen] == ["Sonderkontur", "Sonderkontur"], innen
    assert all("keine Bohrung" in k["hinweis"] and abs(k["schnittlaenge"] - 87.91) < 0.01 for k in innen), innen
    assert 8.0 not in t.bohrungen, t.bohrungen      # nicht in der Bohrungssumme (Bohr-/Gewindevorschläge)
    t, = sg.analysiere_datei(str(HIER / "step" / "T02_RR42-4x2_L860_Bohrung.step"))
    assert any(k["art"] == "Bohrung" for k in t.konturen_liste), t.konturen_liste


@fall("G5: eingezogenes und abgeflachtes Ende: Rohr volle Länge, Hinweis, keine Kopfplatte, Umformung in 3D")
def _():
    for name, art_, pruefe in (("GK02_RR42-4x2_Ende_eingezogen", "eingezogen", lambda r: max(r) < 15.1),
                               ("GK03_RR42-4x2_Ende_abgeflacht", "abgeflacht", lambda r: max(r) > 31.9)):
        t, = sg.analysiere_datei(str(HIER / "step_katalog" / f"{name}.step"), netz=True)
        assert t.profilform == "Rundrohr" and abs(t.laenge - 300) < 0.01, (name, t.profilform, t.laenge)
        assert not t.anbauteile and [k.get("form") for k in _enden(t)] == ["gerade", "gerade"], name
        h, = [h for h in t.hinweise if sg.UMFORM_HINWEIS in h]
        assert f"Ende B {art_} (Umformung 40 mm lang)" in h, h
        p = t.netz["p"]
        r = [(p[i] ** 2 + p[i + 1] ** 2) ** 0.5 for i in range(0, len(p), 3) if p[i + 2] > 299.9]
        assert pruefe(r), (name, min(r), max(r))      # Ende Ø30 bzw. 64 breit wie in der STEP
        # keine gerade Verlängerung der Messform im Netz, die die Umformung verdeckt (Codex-Befund)
        # (eingezogen: max(r) < 15,1 oben; abgeflacht: kein Punkt des runden Querschnitts unter 45°)
        assert art_ != "abgeflacht" or all(min(abs(p[i]), abs(p[i + 1])) < 10 for i in range(0, len(p), 3)
                                           if p[i + 2] > 299.9), name
    t, = sg.analysiere_datei(str(HIER / "step_anbau" / "A11_RE60x40x3_Kopfplatte_Mutter_Ecke.step"))
    assert not any(sg.UMFORM_HINWEIS in h for h in t.hinweise), "Kopfplatte ist keine Umformung"


@fall("H2: Schneidweg-Bilanz auch bei offenen Profilen (I, T, U, L, Flachstahl), jede Schnittkante in einer Kontur")
def _():
    for name in ("step_traeger/TR09_IPE200_Stegbohrungen_L1000", "step_traeger/TR06_T50_L600",
                 "step_referenz/REF15_U50x30x3_Konturen", "step_referenz/REF16_L40x40x4_Bohrung",
                 "step_referenz/REF17_FL40x5_Bohrungen"):
        t, = [x for x in sg.analysiere_datei(str(HIER / f"{name}.step")) if x.laenge]
        b = t.bilanz
        assert b and b["ok"] and b["kanten"] > 0 and abs(b["laenge_kanten"] - b["laenge_konturen"]) <= 0.01, (name, b)
        assert t.sicherheit.get("schneidweg") == "geprüft", (name, t.sicherheit)


if __name__ == "__main__":
    print(f"\n{fehler} Fehler" if fehler else "\nAlle Prüfungen bestanden")
    sys.exit(1 if fehler else 0)
