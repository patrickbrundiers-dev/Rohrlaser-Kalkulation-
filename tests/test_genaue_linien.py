"""Genaue Konturlinien in der 3D-Anzeige (Geometrie-Katalog Paket G1, Patrick 15.12.2026).

Ziel: jede angezeigte Konturlinie liegt höchstens 0,02 mm neben der exakten STEP-Kante. Vorher lagen 129 von 247
Körpern der Prüf-STEPs darüber (bis 0,161 mm), weil die Linie aus den Rechenpunkten des Netzes (netz["l"], höchstens
120 Abschnitte, Koordinaten auf 0,01 mm) gezeichnet wurde. netz["l"] speist Schneidfolge, Abwicklung und DXF und
bleibt unverändert; die genaue Fassung steht zusätzlich in netz["lg"].

Prüft:
- genaue_parameter: enthält alle Netz-Stützpunkte, liegt dicht abgetastet (unabhängig von der Maximumsuche) unter
  0,02 mm, die Abweichung der Netz-Stützpunkte ist dieselbe wie linien_abweichung (bitgleich).
- Messung mit Netz (S01 Stutzen am Rundrohr): netz["lg"] nur für zu grobe Linienzüge, gleiche Endpunkte wie netz["l"],
  netz["l"] gleich den Netz-Stützpunkten, Kantenkatalog genau ≤ 0,02 mm, Netz-Linie darüber.
- netz_daten.genaue_linien ersetzt die Linienzüge, lässt kaputte Einträge aus, 'lg' fällt weg.
- Inspektor/Warnung zeigen die angezeigte (genaue) Abweichung, die Netz-Linie getrennt.

Aufruf: python tests/test_genaue_linien.py
"""
import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
import step_geometrie as g  # noqa: E402
import step_kantenkatalog as kk  # noqa: E402

fehler = 0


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


def _ellipse_kante():
    """Schnittkante eines Rundrohrs Ø60,3 unter 30° (Ellipse, Achsen 30,15 und 60,3)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.gp import gp_Ax2, gp_Dir, gp_Elips, gp_Pnt
    el = gp_Elips(gp_Ax2(gp_Pnt(0, 0, 0), gp_Dir(0, -0.5, math.sqrt(3) / 2), gp_Dir(0, math.sqrt(3) / 2, 0.5)),
                  30.15 / math.sin(math.radians(30)), 30.15)
    return BRepBuilderAPI_MakeEdge(el).Edge()


def _abstand_dicht(c, us, je=400):
    """Größter Abstand der Kurve von der Sehne je Abschnitt, dicht abgetastet (je Abschnitt je Stellen)."""
    m = 0.0
    for a, b in zip(us, us[1:]):
        pa, pb = kk._xyz(c.Value(a)), kk._xyz(c.Value(b))
        for k in range(1, je):
            m = max(m, kk._abstand_strecke(kk._xyz(c.Value(a + (b - a) * k / je)), pa, pb))
    return m


@fall("genaue_parameter: Netz-Stützpunkte enthalten, dicht abgetastet ≤ 0,02 mm, Netz-Wert bitgleich")
def _():
    e = _ellipse_kante()
    abw = 0.5                                       # grobes Netz (große Teile): Netz-Linie deutlich zu grob
    c, us = kk.linien_parameter(e, abw)
    gu, erreicht, netz_max = kk.genaue_parameter(c, us)
    assert set(us) <= set(gu) and gu == sorted(gu), "Netz-Stützpunkte fehlen oder Reihenfolge falsch"
    assert len(gu) > len(us), (len(gu), len(us))
    assert erreicht <= kk.LINIE_GENAU_MM, erreicht
    dicht = _abstand_dicht(c, gu) + kk.RUNDUNG_GENAU
    assert dicht <= kk.LINIE_GENAU_MM, f"dicht abgetastet {dicht:.5f} mm"
    assert netz_max + kk.RUNDUNG_NETZ == kk.linien_abweichung(e, abw), "Netz-Abweichung nicht bitgleich"
    assert kk.linien_abweichung(e, abw) > 0.02


@fall("Messung S01: netz['lg'] genau, netz['l'] unverändert, Kantenkatalog ≤ 0,02 mm")
def _():
    t = next(x for x in g.analysiere_datei(str(HIER / "step_selbsttest" / "S01_RR88-9x3_L600_Stutzen.step"),
                                           netz=True) if x.netz)
    lg, linien = t.netz.get("lg") or {}, t.netz["l"]
    assert lg, "keine genauen Linienzüge"
    for art, zuege in lg.items():
        for nr, zug in zuege.items():
            alt = linien[art][int(nr)]
            assert len(zug) % 3 == 0 and len(zug) >= len(alt), (art, nr)
            assert math.dist(zug[:3], alt[:3]) <= 0.01 and math.dist(zug[-3:], alt[-3:]) <= 0.01, (art, nr)
    q = t.qualitaet["kantenkatalog"]
    assert q["max_abw_linie_genau_mm"] <= kk.LINIE_GENAU_MM, q["max_abw_linie_genau_mm"]
    # step_messen dreht das Netz auf die 0°-Richtung (nach_bezug_drehen): 'lg' muss mitgedreht werden (Befund
    # G1b 15.12.2026: sonst lagen die genauen Linien bei Rundrohren und gedrehten Kastenrohren daneben)
    assert abs(t.bezug or 0.0) > 1.0, "Prüfteil ohne Drehung: Fall nicht abgedeckt"
    g.nach_bezug_drehen(t)
    for art, zuege in t.netz["lg"].items():
        for nr, zug in zuege.items():
            alt = t.netz["l"][art][int(nr)]
            assert math.dist(zug[:3], alt[:3]) <= 0.02 and math.dist(zug[-3:], alt[-3:]) <= 0.02, \
                ("nach Drehung", art, nr, zug[:3], alt[:3])
    assert q["max_abw_linie_mm"] > kk.LINIE_GENAU_MM, "Prüfteil zeigt den Fall nicht mehr"
    # ohne genaue Linien (Schalter) ist das Netz bis auf 'lg' dasselbe
    netz_gedreht = t.netz
    alt_schalter = g.GENAUE_LINIEN
    try:
        g.GENAUE_LINIEN = False
        t2 = next(x for x in g.analysiere_datei(str(HIER / "step_selbsttest" / "S01_RR88-9x3_L600_Stutzen.step"),
                                                netz=True) if x.netz)
    finally:
        g.GENAUE_LINIEN = alt_schalter
    assert "lg" not in t2.netz
    g.nach_bezug_drehen(t2)
    assert {k: v for k, v in netz_gedreht.items() if k != "lg"} == t2.netz, "Netz außer 'lg' verändert"


@fall("netz_daten.genaue_linien: ersetzt Linienzüge, kaputte Einträge bleiben grob, 'lg' fällt weg")
def _():
    from rohrlaser.netz_daten import genaue_linien
    netz = {"p": [0, 0, 0], "l": {"K": [[0, 0, 0, 1, 0, 0], [0, 0, 0, 0, 1, 0]], "A": [[1, 1, 1, 2, 2, 2]]},
            "lg": {"K": {"0": [0, 0, 0, 0.5, 0.01, 0, 1, 0, 0], "1": [0, 0]}, "X": {"0": [1, 2, 3, 4, 5, 6]}}}
    out = genaue_linien(netz)
    assert "lg" not in out and "lg" in netz, "Original verändert oder lg nicht entfernt"
    assert out["l"]["K"][0] == [0, 0, 0, 0.5, 0.01, 0, 1, 0, 0]
    assert out["l"]["K"][1] == [0, 0, 0, 0, 1, 0], "kaputter Eintrag ersetzt"
    assert out["l"]["A"] == netz["l"]["A"] and "X" not in out["l"]
    ohne = {"p": [], "l": {}}
    assert genaue_linien(ohne) is ohne and genaue_linien(None) is None


@fall("Inspektor und Warnung: angezeigte Abweichung, Netz-Linie getrennt")
def _():
    from rohrlaser import step_viewer as sv
    d = dict(nr=3, kurve="Ellipse", laenge=200.0, rolle=kk.KONTUR, flaechen="AS", tol=1e-7, abw_linie=0.16,
             abw_linie_genau=0.019)
    assert sv.linie_angezeigt(d) == 0.019
    assert not any("3D-Linie" in w for w in sv.kante_warnungen(d)), sv.kante_warnungen(d)
    zeilen = dict(sv.kante_info(dict(ka=[d]), 3))
    assert zeilen["3D-Linie zur Kurve"].startswith("0,019"), zeilen
    assert "nicht angezeigt" in zeilen["Netz-Linie zur Kurve"], zeilen
    alt = dict(d)
    alt.pop("abw_linie_genau")                      # ältere Messung: Netz-Linie ist die angezeigte
    assert any("3D-Linie" in w for w in sv.kante_warnungen(alt))
    # Unterteilung an der Punkt-/Tiefengrenze: genaue Linie über 0,02 mm wird gemeldet (Codex-Befund)
    assert any("3D-Linie" in w for w in sv.kante_warnungen(dict(d, abw_linie_genau=0.03)))
    alt["abw_linie"] = 0.03                         # ältere Messung: Grenze der Netz-Linie (0,05 mm) wie bisher
    assert not any("3D-Linie" in w for w in sv.kante_warnungen(alt))


@fall("Modell (Vorschaubild, Vorher-Modell) zeigt die genaue Linie (Codex-Befund)")
def _():
    from rohrlaser import ansicht3d as a3
    grob = [0.0, 0.0, 0.0, 10.0, 0.0, 0.0]
    genau = [0.0, 0.0, 0.0, 5.0, 0.1, 0.0, 10.0, 0.0, 0.0]
    netz = {"p": [0.0, 0.0, 0.0, 10.0, 0.0, 0.0, 0.0, 5.0, 0.0], "t": {"Mantel": [0, 1, 2]},
            "l": {"Bohrung": [grob]}, "lg": {"Bohrung": {"0": genau}}}
    m_genau = a3.Modell(netz)
    m_grob = a3.Modell({k: v for k, v in netz.items() if k != "lg"})
    assert len(m_genau.linien) == len(m_grob.linien) + 1, (len(m_genau.linien), len(m_grob.linien))
    assert "lg" in netz and netz["l"]["Bohrung"][0] == grob     # Eingabe bleibt unverändert


if __name__ == "__main__":
    print("Fehler:", fehler)
    sys.exit(1 if fehler else 0)
