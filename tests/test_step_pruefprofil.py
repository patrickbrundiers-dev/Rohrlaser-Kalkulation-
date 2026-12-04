"""Prüftransparenz des STEP-Imports (Entwicklungsauftrag C-2026-002, Paket 1, Patrick 03.12.2026).

Prüft (Testplan T-2026-002, TP-1.x):
- Prüfprofil je Datei: Leser, Rückfall, Dateigröße, Heilung aus dem Leser ZURÜCKGELESEN (nicht aus der Absicht),
  Parameter (TP-1.1).
- Schnellmodus ab 20 MB (Paket 1b): wirkt jetzt (nach ReadFile, vollständige Tabelle), das Profil zeigt
  „beschleunigt“, auch im Rückfall-Leser; die Tabelle gleicht der Standardtabelle bis auf die zwei Schalter; die
  3D-Vorschau nutzt dieselbe Einstellung (TP-1.2, TP-1b.1 bis 1b.3).
- Rückfall auf den einfachen Leser wird ausgewiesen (TP-1.3).
- Über MAX_KANTEN_2D3D Kanten: Prüfumfang eingeschränkt, je Modellkante pruefung_2d3d = False (Schnittkanten exakt
  geprüft, Paket 3b), Viewer nennt die Kante
  ungeprüft, Importanalyse zeigt die Kantenzeile nicht grün (TP-1.4).
- Status bleibt: facettiert weiter „unsicher“, dazu Einschränkung netzbegrenzt (TP-1.5).
- Regeln von step_qualitaet.pruefumfang (Einschränkung gegen Hinweis).
- Importanalyse: Statusspalte mit Zusatz, Kopfzeile mit Einlesen, Protokoll mit Prüfumfang (TP-1.8).

Aufruf: python tests/test_step_pruefprofil.py
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
import step_geometrie as g  # noqa: E402
import step_kantenkatalog as kk  # noqa: E402
import step_heilung as sh  # noqa: E402
import step_qualitaet as sq  # noqa: E402

KURVEN = HIER / "step_kurven"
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


def messen(pfad, kanten=False):
    g.einstellen({"netz_kanten": kanten})
    try:
        return g.analysiere_datei(str(pfad), True)
    finally:
        g.einstellen({})


@fall("TP-1.1 Prüfprofil kleine Datei: Baugruppenleser, vollständige Heilung, Parameter, Status unverändert")
def _():
    t = messen(KURVEN / "C01_QR50x3_Gerade.step")[0]
    pp = t.pruefung_datei["pruefprofil"]
    assert pp["leser"] == "STEPCAFControl" and pp["rueckfall"] is False, pp
    assert pp["shapefix"] == "vollständig" and pp["ausgelassen"] == [] and not pp["grund"], pp
    assert pp["dateigroesse_mb"] is not None and pp["dateigroesse_mb"] < 1, pp
    assert "FixShape.MaxTolerance3d" in pp["parameter"], pp["parameter"]
    q = t.qualitaet
    assert q["status"] == "korrekt" and q["pruefumfang"] == "vollständig" and q["einschraenkungen"] == [], q
    assert t.pruefung_datei["pruefumfang"] == {"vollständig": 1, "eingeschränkt": 0}, t.pruefung_datei["pruefumfang"]
    assert t.pruefstatus == "plausibel", t.hinweise


@fall("TP-1.2/TP-1b.1 Schnellmodus wirkt: Profil „beschleunigt“, beide Schalter aus, übrige Tabelle vollständig")
def _():
    alt = sh.GROSS_AB_MB
    sh.GROSS_AB_MB = 0          # jede Datei gilt als groß
    try:
        koerper, info = g.lies_step_info(KURVEN / "C01_QR50x3_Gerade.step")
        rk, rinfo = None, None
        alt_caf = g._caf_uebertragen
        g._caf_uebertragen = lambda caf: None           # Rückfall-Leser bekommt dieselbe Einstellung (B1-4)
        try:
            rk, rinfo = g.lies_step_info(KURVEN / "C01_QR50x3_Gerade.step")
        finally:
            g._caf_uebertragen = alt_caf
    finally:
        sh.GROSS_AB_MB = alt
    pp = info["pruefprofil"]
    # Bestandsbericht A-2026-002 B1-1: früher gingen die vor ReadFile gesetzten Werte verloren. Paket 1b setzt sie nach
    # ReadFile mit der vollständigen Tabelle.
    assert pp["shapefix"] == "beschleunigt" and set(pp["ausgelassen"]) == set(sh.SCHNELL_OHNE) and pp["grund"], pp
    assert pp["parameter"].get("FixShape.MaxTolerance3d") == "1", pp["parameter"]       # übrige Werte wie Standard
    rp = rinfo["pruefprofil"]
    assert rp["rueckfall"] and rp["shapefix"] == "beschleunigt", rp
    umfang, liste = sq.pruefumfang({"kantenkatalog": {"kanten": 4, "mit_datensatz": 4, "pruefung_2d3d": True}}, pp)
    assert umfang == "eingeschränkt" and liste[0]["code"] == "lesen_beschleunigt", liste


@fall("TP-1b.2 Schnelltabelle = Standardtabelle des Lesers bis auf die zwei Schalter")
def _():
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TCollection import TCollection_AsciiString as A
    for datei in (KURVEN / "C01_QR50x3_Gerade.step", HIER / "step_pruefung" / "P04_RE60x40x2_Genauigkeit_005.step"):
        r = STEPControl_Reader()
        r.ReadFile(str(datei))
        r.TransferRoots()
        standard = r.GetShapeFixParameters()        # was der Leser ohne Vorgabe selbst anlegt
        s = STEPControl_Reader()
        s.ReadFile(str(datei))
        w = sh.schnell_tabelle(s)
        assert w is not None and w.Extent() == standard.Extent() >= 50, (w and w.Extent(), standard.Extent())
        for n in sh.SCHNELL_OHNE:
            assert w.Find(A(n)).ToCString() == "0" and standard.Find(A(n)).ToCString() != "0"
            standard.Bind(A(n), A("0"))
        assert [v.ToCString() for v in w] == [v.ToCString() for v in standard], datei.name


@fall("TP-1b.3 Kleine Datei unverändert; 3D-Vorschau liest mit derselben Einstellung")
def _():
    from OCP.STEPControl import STEPControl_Reader
    import step_vorschau3d as v
    r = STEPControl_Reader()
    r.ReadFile(str(KURVEN / "C01_QR50x3_Gerade.step"))
    assert sh.schnell_einstellen(r, KURVEN / "C01_QR50x3_Gerade.step") is False
    assert r.GetShapeFixParameters().Extent() == 0          # nichts gesetzt: Leser legt beim Übertragen selbst an
    assert v.schnell_einstellen is sh.schnell_einstellen and v.GROSS_AB_MB == sh.GROSS_AB_MB
    alt = sh.GROSS_AB_MB
    sh.GROSS_AB_MB = 0
    try:
        form = v.lesen(KURVEN / "C01_QR50x3_Gerade.step")
    finally:
        sh.GROSS_AB_MB = alt
    assert form is not None and not form.IsNull()


@fall("TP-1b.4 Schnell gelesen ungültig (sich kreuzende Kontur): voll neu gelesen, Messung wie bisher (Variante c)")
def _():
    datei = HIER / "step_pruefung" / "P07_Prisma_Kontur_kreuzt.step"
    normal = messen(datei)
    alt = sh.GROSS_AB_MB
    sh.GROSS_AB_MB = 0
    try:
        schnell = messen(datei)
    finally:
        sh.GROSS_AB_MB = alt
    pp = schnell[0].pruefung_datei["pruefprofil"]
    assert pp.get("nachgelesen") is True and pp["shapefix"] == "vollständig" and "neu gelesen" in pp["grund"], pp
    assert schnell[0].pruefung_datei["kantenzahl"] == normal[0].pruefung_datei["kantenzahl"]
    assert [(t.laenge, t.konturen_liste, t.qualitaet["status"]) for t in schnell] == \
        [(t.laenge, t.konturen_liste, t.qualitaet["status"]) for t in normal]


@fall("TP-1.3 Rückfall ohne Baugruppenstruktur wird ausgewiesen (Hinweis, keine Einschränkung)")
def _():
    alt = g._caf_uebertragen
    g._caf_uebertragen = lambda caf: None
    try:
        t = messen(KURVEN / "C02_QR50x3_Kreisbogen.step")[0]
    finally:
        g._caf_uebertragen = alt
    pp = t.pruefung_datei["pruefprofil"]
    assert pp["rueckfall"] is True and pp["leser"] == "STEPControl" and pp["shapefix"] == "vollständig", pp
    codes = [e["code"] for e in t.qualitaet["einschraenkungen"]]
    assert codes == ["lesen_rueckfall"] and t.qualitaet["pruefumfang"] == "vollständig", t.qualitaet
    normal = messen(KURVEN / "C02_QR50x3_Kreisbogen.step")[0]
    assert (t.laenge, t.konturen_liste == normal.konturen_liste) == (normal.laenge, True), "Messwerte anders"


@fall("TP-1.4 Über MAX_KANTEN_2D3D: eingeschränkt, Kante ungeprüft im Viewer, Kantenzeile nicht grün")
def _():
    from PySide6.QtWidgets import QApplication
    from rohrlaser import importanalyse_dialog as iad, step_viewer as sv
    app = QApplication.instance() or QApplication([])  # noqa: F841
    alt = kk.MAX_KANTEN_2D3D
    kk.MAX_KANTEN_2D3D = 3
    try:
        t = messen(KURVEN / "C01_QR50x3_Gerade.step", kanten=True)[0]
    finally:
        kk.MAX_KANTEN_2D3D = alt
    q = t.qualitaet
    assert q["status"] == "korrekt", q["status"]          # Status bleibt
    assert q["pruefumfang"] == "eingeschränkt", q
    e = next(x for x in q["einschraenkungen"] if x["code"] == "kurve_2d3d_ausgelassen")
    ka = [d for d in t.netz["ka"] if d["rolle"] == kk.MODELL]
    assert e["ebene"] == sq.EINSCHRAENKUNG and e["wert"] == t.kanten["ungeprueft_2d3d"] == len(ka), e
    assert ka and all(d.get("pruefung_2d3d") is False and d["abw_2d3d"] is None for d in ka), ka[:2]
    assert all("nicht geprüft" in sv.kante_ungeprueft(d) for d in ka)
    assert sv.kanten_zahl(t.netz, sv.KANTEN_UNGEPRUEFT) == len(ka)
    # Paket 3b: Schnittkanten auch über der Grenze exakt geprüft
    schnitt = [d for d in t.netz["ka"] if d["rolle"] not in (kk.MODELL, kk.ENTARTET)]
    assert schnitt and all(d.get("nachweis") == kk.EXAKT and d["abw_2d3d"] is not None for d in schnitt), schnitt[:2]
    info = dict(sv.kante_info(t.netz, ka[0]["nr"]))
    assert info["3D zu Flächenkurve"].startswith("nicht geprüft"), info
    zeilen = iad.kanten_zeilen(t.kanten)
    assert iad.stil.ORANGE in zeilen[0] and any("nicht geprüft" in z for z in zeilen), zeilen
    # mit Prüfung: alles wie bisher (grün, keine Markierung an der Kante)
    t2 = messen(KURVEN / "C01_QR50x3_Gerade.step", kanten=True)[0]
    assert t2.qualitaet["pruefumfang"] == "vollständig"
    assert not any("pruefung_2d3d" in d for d in t2.netz["ka"])
    assert iad.stil.GRUEN in iad.kanten_zeilen(t2.kanten)[0]
    assert t.laenge == t2.laenge and t.konturen_liste == t2.konturen_liste and t.pruefstatus == t2.pruefstatus


@fall("TP-1.5 Facettiert: Status bleibt unsicher, Einschränkung netzbegrenzt")
def _():
    t = messen(KURVEN / "G01_RR60x3_facettiert.step")[0]
    assert t.qualitaet["status"] == "unsicher", t.qualitaet["status"]
    codes = {e["code"] for e in t.qualitaet["einschraenkungen"]}
    assert "netzbegrenzt" in codes and t.qualitaet["pruefumfang"] == "eingeschränkt", codes


@fall("TP-1.5b Netzkörper in Mischdatei (Datei nicht netzbegrenzt): Körper trotzdem eingeschränkt (Codex-Befund #782)")
def _():
    alt = sq.geometrie_art
    sq.geometrie_art = lambda daten: dict(alt(daten), art="gemischt", netzbegrenzt=False)   # wie B-Rep + Netz
    try:
        t = messen(KURVEN / "G02_RR60x3_Netz.step")[0]
    finally:
        sq.geometrie_art = alt
    assert t.pruefung_datei["geometrie"]["netzbegrenzt"] is False, t.pruefung_datei["geometrie"]
    codes = {e["code"] for e in t.qualitaet["einschraenkungen"]}
    assert t.qualitaet["pruefumfang"] == "eingeschränkt" and "netzbegrenzt" in codes, (t.qualitaet["pruefumfang"], codes)


@fall("pruefumfang: Einschränkungen und Hinweise je Regel")
def _():
    u, li = sq.pruefumfang({"eingelesen": "Volumenkörper"})
    assert u == "vollständig" and [e["code"] for e in li] == ["kein_kantenkatalog"], li
    u, li = sq.pruefumfang({"eingelesen": "Flächenmodell offen"})
    assert u == "vollständig" and li == [], li
    q = dict(eingelesen="Volumenkörper", fehler={"ungueltige_flaechen": sq.FEHLER_FLAECHEN_MAX},
             flaechen=sq.REPARATUR_FLAECHEN_MAX + 1, reparatur=None,
             kantenkatalog=dict(kanten=10, mit_datensatz=9, ausnahmen=["Kante 3: X"], pruefung_2d3d=True))
    u, li = sq.pruefumfang(q, {"rueckfall": True}, netzbegrenzt=True)
    codes = [e["code"] for e in li]
    assert u == "eingeschränkt" and codes == ["lesen_rueckfall", "kanten_ohne_datensatz", "reparatur_ausgelassen",
                                               "fehlerarten_gekuerzt", "netzbegrenzt"], codes
    assert li[1]["wert"] == 1 and li[2]["wert"] == sq.REPARATUR_FLAECHEN_MAX + 1
    z = sq.datei_zusammenfassung({}, [dict(q, status="fehlerhaft", pruefumfang=u), dict(status="korrekt",
                                                                                         pruefumfang="vollständig")])
    assert z["pruefumfang"] == {"vollständig": 1, "eingeschränkt": 1}, z["pruefumfang"]


@fall("TP-1.8 Importanalyse: Statusspalte mit Zusatz, Kopfzeile mit Einlesen, Protokoll mit Prüfumfang")
def _():
    from PySide6.QtWidgets import QApplication
    from rohrlaser import importanalyse_dialog as iad
    app = QApplication.instance() or QApplication([])  # noqa: F841
    q_ein = dict(status="korrekt", pruefumfang="eingeschränkt", einschraenkungen=[
        dict(code="kurve_2d3d_ausgelassen", ebene=sq.EINSCHRAENKUNG, text="3D-Kurve gegen Flächenkurve nicht geprüft",
             wert=6000)])
    q_voll = dict(status="korrekt", pruefumfang="vollständig", einschraenkungen=[])
    datei = dict(pruefprofil=dict(leser="STEPCAFControl", shapefix="beschleunigt", rueckfall=True,
                                  ausgelassen=list(g.SCHNELL_OHNE)), pruefumfang={"vollständig": 1, "eingeschränkt": 1})
    mw = [dict(datei="a.step", koerper=1, pruefung=q_ein, pruefung_datei=datei),
          dict(datei="a.step", koerper=2, pruefung=q_voll, pruefung_datei=datei),
          dict(datei="a.step", koerper=3, pruefung=q_ein, pruefung_datei=datei, _normteil=True)]
    z = iad.geometrie_zeilen(mw)
    assert [x["status"] for x in z] == ["korrekt", "korrekt", "Zukauf"], [x["status"] for x in z]
    assert z[0]["werte"][3] == "korrekt erkannt" + iad.EINGESCHRAENKT_ZUSATZ and z[1]["werte"][3] == "korrekt erkannt"
    assert z[2]["werte"][3] == iad.STATUS_TEXT["Zukauf"]
    html = iad.pruefung_kopf_html(iad.geometrie_dateien(mw))
    assert "Einlesen beschleunigt (STEPCAFControl)" in html and "FixSelfIntersectionMode" in html, html
    assert "Rückfall" in html and "1 Körper eingeschränkt geprüft" in html, html
    p = iad.protokoll_html(z[0])
    assert "Prüfumfang" in p and "eingeschränkt" in p and "nicht geprüft" in p, p
    assert "vollständig" in iad.protokoll_html(z[1])
    voll = iad.pruefung_kopf_html({"b.step": dict(pruefprofil=dict(leser="STEPCAFControl", shapefix="vollständig"))})
    assert "Einlesen mit vollständiger Heilung (STEPCAFControl)" in voll, voll


if __name__ == "__main__":
    print("Fehler:", fehler)
    sys.exit(1 if fehler else 0)
