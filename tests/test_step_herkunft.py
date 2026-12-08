"""Heilungsprotokoll des STEP-Imports (Entwicklungsauftrag C-2026-002, Pakete 2 und 2b, Patrick 03.12.2026).

Prüft (Testplan T-2026-002, TP-2.x):
- Herkunft je Körper: Genauigkeit laut Datei, Leser, Heilung, Toleranz danach, gemessen mit (TP-2.1, TP-2.3).
- Meldungen der Heilung beim Einlesen (je Datei, bei einem Körper je Körper) (TP-2.2, TP-2.5).
- Reparatur-Probe mit Schritten (ShapeFix-Status) und ersetzten Teilen, Klasse 1 wie bisher (TP-2.2).
- Nähprotokoll: Toleranz 0,01 mm, Flächen, Schalen, Körper (TP-2.4).
- Lesevorgaben: Höchstgenauigkeit 1 mm im Modus Preferred wird angezeigt (TP-2.6).
- Lokale Reparaturprüfung (P2b): eine verschobene Bohrung wird gefunden; Klasse 1 nur bei Verschiebung bis
  SICHER_LOKAL und nur, wenn sie bestimmt wurde (TP-2.7).
- Importanalyse zeigt die Herkunft.

Aufruf: python tests/test_step_herkunft.py
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["STEP_MESSEN_EINZELN"] = "1"
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
import step_geometrie as g  # noqa: E402
import step_qualitaet as sq  # noqa: E402

PRUEF = HIER / "step_pruefung"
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


def erster(datei):
    t = g.analysiere_datei(str(PRUEF / datei))[0]
    return t, t.qualitaet


def _flaechen(form):
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    out, ex = [], TopExp_Explorer(form, TopAbs_FACE)
    while ex.More():
        out.append(ex.Current())
        ex.Next()
    return out


def _schale(fl):
    from OCP.BRep import BRep_Builder
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid
    from OCP.TopoDS import TopoDS, TopoDS_Shell
    b, sh = BRep_Builder(), TopoDS_Shell()
    b.MakeShell(sh)
    for f in fl:
        b.Add(sh, f)
    return BRepBuilderAPI_MakeSolid(TopoDS.Shell(sh)).Solid()


def _platte(dx=0.0):
    """Platte 40 x 20 x 3 mit Bohrung Ø 2 bei x = 20 + dx."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    zyl = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(20 + dx, 10, -1), gp_Dir(0, 0, 1)), 1.0, 5).Shape()
    return BRepAlgoAPI_Cut(BRepPrimAPI_MakeBox(40, 20, 3).Shape(), zyl).Shape()


@fall("TP-2.1 Genauigkeit laut Datei 0,05 mm in der Herkunft, Status unsicher wie bisher")
def _():
    t, q = erster("P04_RE60x40x2_Genauigkeit_005.step")
    h = q["herkunft"]
    assert abs(h["datei_genauigkeit_mm"] - 0.05) < 1e-9, h
    assert q["status"] == "unsicher", q["status"]
    assert h["leser"] == "STEPCAFControl" and h["shapefix"] == "vollständig", h
    assert h["gemessen_mit"] == "gelesener Körper", h
    assert h["toleranz_gelesen_mm"] is not None, h


@fall("TP-2.2/2.5 verdrehte Fläche: Meldung der Heilung beim Einlesen, je Körper (Datei mit einem Körper)")
def _():
    t, q = erster("P06_Quader_Flaeche_verdreht.step")
    hl = q["herkunft"]["heilung_lesen"]
    assert hl["warnungen"] >= 1 and hl["bezug"] == "Körper", hl
    assert any("oriented" in x for x in hl["texte"]), hl
    assert q["herkunft"]["protokoll_umfang"] == "je Körper", q["herkunft"]


@fall("TP-2.5 Datei mit mehreren Körpern: Meldungen gelten für die Datei")
def _():
    t = g.analysiere_datei(str(PRUEF / "P05_RE60x40x2_doppelt.step"))
    assert len(t) == 2
    h = t[1].qualitaet["herkunft"]
    assert h["protokoll_umfang"].startswith("je Datei"), h
    assert h["heilung_lesen"] is None or h["heilung_lesen"]["bezug"] == "Datei", h


@fall("TP-2.2 Reparatur-Probe: Schritte aus dem ShapeFix-Status, ersetzte Schale, Klasse 1 wie bisher")
def _():
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    fl = _flaechen(BRepPrimAPI_MakeBox(100, 40, 6).Shape())
    k = _schale([fl[0].Reversed()] + fl[1:])
    q, rep = sq.koerper_pruefen(k, "Volumenkörper", sq._gueltig(k))
    r = q["reparatur"]
    assert r["klasse"] == 1 and rep is not None, r
    assert "Schalen repariert" in r["schritte"], r["schritte"]
    assert r["ersetzt"].get("schalen", 0) >= 1, r["ersetzt"]
    assert r["lokal"]["bestimmt"] and r["lokal"]["max_mm"] <= sq.SICHER_LOKAL, r["lokal"]
    h = sq.herkunft(q)
    assert h["reparatur"]["schritte"] == r["schritte"] and h["reparatur"]["klasse"] == 1, h


@fall("TP-2.3 offener Quader: genäht, offen, gemessen mit gelesenem Körper, nicht Klasse 1")
def _():
    t, q = erster("P08_Quader_offen.step")
    h = q["herkunft"]
    assert h["gemessen_mit"] == "gelesener Körper", h
    assert h["naehen"] and h["naehen"]["offen"] >= 1 and h["naehen"]["koerper"] == 0, h["naehen"]
    assert (q.get("reparatur") or {}).get("klasse") != 1, q.get("reparatur")


@fall("TP-2.4 Nähprotokoll: Toleranz 0,01 mm, 6 Flächen, 1 Schale, 1 Körper")
def _():
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    p = {}
    out = g._naehen(_flaechen(BRepPrimAPI_MakeBox(50, 30, 10).Shape()), protokoll=p)
    assert [a for a, _ in out] == ["aus Flächenmodell genäht"], out
    assert p == dict(toleranz=0.01, flaechen=6, schalen=1, koerper=1, offen=0, natuerliche_grenze_entfernt=False), p
    q, _ = sq.koerper_pruefen(out[0][1], out[0][0], True)
    assert sq.herkunft(q, naehen=p)["naehen"] == p


@fall("TP-2.6 Lesevorgaben: Höchstgenauigkeit 1 mm im Modus Preferred")
def _():
    v = sq.lese_vorgaben()
    assert v.get("read.maxprecision.mode") == "Preferred" and abs(v.get("read.maxprecision.val") - 1.0) < 1e-12, v
    from rohrlaser import importanalyse_dialog as iad
    z = iad.herkunft_texte(sq.herkunft({}, None, None))
    assert any("Preferred: darf zur Gültigkeit überschritten werden" in x for x in z), z


class _Kopie:
    def ModifiedShape(self, s):
        return s


class _Fix:
    """Reparatur, die jede Kante durch die gleichnamige Kante einer anderen Form ersetzt (künstlich)."""
    def __init__(self, alt, neu):
        from OCP.TopAbs import TopAbs_EDGE
        self.paare = list(zip(sq._teile(alt, TopAbs_EDGE), sq._teile(neu, TopAbs_EDGE)))

    def Context(self):
        return self

    def Value(self, s):
        return next((n for a, n in self.paare if a.IsSame(s)), s)


@fall("TP-2.7 P2b: Bohrung Ø 2 um 0,05 mm verschoben – lokal gefunden, Hülle gleich")
def _():
    alt, neu = _platte(), _platte(0.05)
    lok = sq.lokale_verschiebung(alt, _Kopie(), _Fix(alt, neu))
    assert lok["bestimmt"] and lok["max_mm"] >= 0.05 - 1e-6, lok
    k0, k1 = sq._kenndaten(alt), sq._kenndaten(neu)
    assert abs(k0["volumen"] - k1["volumen"]) / k0["volumen"] < sq.SICHER_VOLUMEN, (k0, k1)
    gleich = sq.lokale_verschiebung(alt, _Kopie(), _Fix(alt, alt))
    assert gleich["bestimmt"] and gleich["max_mm"] < 1e-9, gleich
    # Codex #793: eine entfernte (Null-)Kante mit Länge zählt in entfernt_lang
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS_Shape
    weg = _Fix(alt, alt)
    erste = sq._teile(alt, TopAbs_EDGE)[0]
    weg.paare = [(erste, TopoDS_Shape())] + weg.paare[1:]
    lok = sq.lokale_verschiebung(alt, _Kopie(), weg)
    assert lok["entfernt"] == 1 and lok["entfernt_lang"] == 1, lok


@fall("TP-2.7 P2b: Klasse 1 nur bei bestimmter Verschiebung bis SICHER_LOKAL, sonst Klasse 2 mit Grund")
def _():
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    fl = _flaechen(BRepPrimAPI_MakeBox(100, 40, 6).Shape())
    k = _schale([fl[0].Reversed()] + fl[1:])
    echt = sq.lokale_verschiebung
    try:
        sq.lokale_verschiebung = lambda *a: dict(max_mm=0.05, kanten=12, entfernt=0, bestimmt=True)
        r, rep = sq.reparatur_probe(k)
        assert r["klasse"] == 2 and rep is None and "Kante um bis 0.0500 mm verschoben" in r["text"], r
        sq.lokale_verschiebung = lambda *a: dict(max_mm=0.0, kanten=12, entfernt=1, entfernt_lang=1, bestimmt=True)
        r, rep = sq.reparatur_probe(k)                  # Codex #793: entfernte Kante ohne Nachfolger -> nie Klasse 1
        assert r["klasse"] == 2 and rep is None and "1 Kante(n) entfernt" in r["text"], r
        sq.lokale_verschiebung = lambda *a: dict(max_mm=0.0, kanten=9000, entfernt=0, bestimmt=False)
        r, rep = sq.reparatur_probe(k)
        assert r["klasse"] == 2 and "nicht bestimmbar" in r["text"], r
        q, _ = sq.koerper_pruefen(k, "Volumenkörper", False)
        umfang, liste = sq.pruefumfang(q)
        assert umfang == "eingeschränkt" and any(e["code"] == "lokal_nicht_bestimmt" for e in liste), liste
    finally:
        sq.lokale_verschiebung = echt
    r, rep = sq.reparatur_probe(k)
    assert r["klasse"] == 1 and rep is not None, r


@fall("Importanalyse: Prüfprotokoll zeigt die Herkunft")
def _():
    from rohrlaser import importanalyse_dialog as iad
    t, q = erster("P06_Quader_Flaeche_verdreht.step")
    z = iad.herkunft_zeilen(q)
    assert z[0] == "Herkunft:" and any("Heilung beim Einlesen (dieser Körper)" in x for x in z), z
    assert any("Gemessen mit: gelesener Körper" in x for x in z), z
    assert iad.herkunft_zeilen({}) == []
    assert any("Flächen in der Schale falsch orientiert, korrigiert" in x for x in z), z     # deutsch angezeigt
    assert iad._komma(1e-7) == "0,0000001" and iad._komma(0.05) == "0,05"


if __name__ == "__main__":
    print("Fehler:", fehler)
    sys.exit(1 if fehler else 0)
