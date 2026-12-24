"""P6 Abnahme (Plan „Jede Kontur bearbeitbar“, Patrick 15.12.2026): jede Kontur hat ihre Griffe in jedem Editor.

- A1 Rohr-Editor, Matrix je Profil (Kastenrohr, Rundrohr, U-Profil) × Konturart (Bohrung, Rechteck gedreht, Langloch,
  Polygon) × Ende (Gehrung, V-Kerbe, Stufen, Freiform): Griffe in der Abwicklung und im 3D, der Griff liegt an seiner
  Stelle (Treffer unter dem Griffpunkt).
- A2 Biegerohr ohne Tangentenzug (ältere Messung): Griffe in der Abwicklung, im 3D keine (mit Tangentenzug seit S6
  gebogen mit Griffen, tests/test_biegerohr_3d_s6_2412.py).
- A3 Blech-Editor, Zuschnitt und Kantteil × Konturart (Bohrung, Rechteck, Langloch, Polygon): Griffe in der
  Abwicklung und am gefalteten Blech.
- A4 Satz in 3D (Positionen3DDialog wie im Angebot): Knopf „Im Editor öffnen“, Doppelklick aufs Teil und auf die
  Zeile öffnen den Teile-Editor der gewählten Position (Rohr bzw. Blech) und damit dieselben Griffe.
- A5 (Stufe 2, S6 Teil 2) Biegerohr: Regel „Kontur in der Biegezone“ live beim Ziehen (live_pruefung): im Bogen
  gemeldet und aus der Zone gefangen, auf der Geraden nichts.
- A6 (Stufe 2, S9) Werkzeuge je Editor: Live-Prüfung (S3), Maßkette (S4), Mehrfachauswahl (S4), Schneidfolge in der
  Abwicklung (P4/S5) in Rohr- und Blech-Editor; 3D-Griffe am Biegerohr (S6); Konturen bearbeiten in Satz in 3D und
  Schweißbaugruppe (S8). Die Einzelheiten prüfen die Tests der Pakete (test_*_s1 … s8_*), hier nur, dass jedes
  Werkzeug in jedem Editor da ist.

Aufruf: python tests/test_abnahme_p6_1612.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import blech, endkontur as ek, schneidweg as sw  # noqa: E402
from rohrlaser.blech_dialog import BlechDialog  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.editor_griffe_blech import BlechWerkzeug  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402


def ok(t):
    print("OK    ", t)


def warten(d=None):
    for _ in range(5):
        app.processEvents()
    QTest.qWait(150)
    ed = getattr(d, "editor", None)
    for _ in range(60):
        if ed is None or not ed.zeitgeber.isActive():
            break
        QTest.qWait(50)
    app.processEvents()


db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
kx = db.kontext()


def profil_von(form, bevorzugt=None):
    if bevorzugt in kx.profile:
        return bevorzugt
    return next(pid for pid, p in kx.profile.items() if p.get("form") == form and (p.get("a") or 0) >= 40)


KONTUREN = [dict(art=sw.BOHRUNG, anzahl=1, d=10, x=120, seite="oben"),
            dict(art=sw.RECHTECK, anzahl=1, b=20, h=12, r=2, x=200, seite="oben", drehung=20),
            dict(art=sw.LANGLOCH, anzahl=1, l=24, b=8, x=280, seite="oben"),
            dict(art=sw.POLYGON, anzahl=1, punkte="0,0; 16,0; 16,10; 0,10", x=360, seite="oben")]
ENDEN = [(dict(winkel=30), dict(kontur=dict(typ=ek.V_KERBE, tiefe=8, breite=16))),
         (dict(kontur=dict(typ=ek.STUFEN, stufen=[[10, 0], [10, 6]])),
          dict(kontur=dict(typ=ek.FREI_S, punkte=[[0, 0], [40, 5], [80, 0]])))]
FELD_3D = {sw.BOHRUNG: "d", sw.RECHTECK: "b", sw.LANGLOCH: "l"}

# ------------------------------------------------------------------ A1 Rohr-Editor
zaehler = dict(konturen=0, enden=0)
for form, pid0 in (("Rechteckrohr", "QR 40x40x3"), ("Rundrohr", None), ("U-Profil", None)):
    try:
        pid = profil_von(form, pid0)
    except StopIteration:
        continue
    for a_, b_ in ENDEN:
        technik = dict(quelle=sw.QUELLE, a=dict(dict(winkel=0), **a_), b=dict(dict(winkel=0), **b_), konturen=KONTUREN)
        p = dict(profil_id=pid, werkstoff_id="S235-10219", laenge=500, stueck=1, technik=json.dumps(technik))
        d = SchneidwegDialog(None, p, kx.profile[pid], dict(maschine="T11", stange=6000), kx, db.tabellen(), db)
        ed = d.editor
        d.resize(1600, 1000)
        d.show()
        warten(d)
        ed.abwicklung_knopf.click()
        warten(d)
        f = ed.abwicklung_fenster
        f.resize(1400, 700)
        b = f.bild
        b.zeigen(d.eingaben())
        n = len(d.eingaben()["konturen"])
        for r in range(n):
            b.markieren(r)
            b.grab()
            assert b._griffe, (pid, r)
            zaehler["konturen"] += 1
        b.grab()
        for s in ("a", "b"):
            e_s = d.eingaben()[s]
            if e_s.get("kontur") or e_s.get("winkel"):
                assert [x for x in b._end_griffe if x[1] == s], (pid, s, e_s)
                zaehler["enden"] += 1
        f.close()
        ed.modus_setzen("3D")
        warten(d)
        a = d.ansicht3d.ansicht
        w = ed.werkzeug
        for r, z in enumerate(d.eingaben()["konturen"]):
            ed.waehlen(f"kontur:{r}")
            a.grab()
            masse = [x for x in w._griffe if x["art"] in ("mass", "ecke")]
            assert masse, (pid, r, [x["art"] for x in w._griffe])
            if z["art"] in FELD_3D:
                assert FELD_3D[z["art"]] in {x["griff"]["feld"] for x in masse if x["art"] == "mass"}, (pid, r)
            g = masse[0]
            assert w.treffer(g["punkt"]) is not None
        for s in ("a", "b"):
            e_s = d.eingaben()[s]
            if not e_s.get("kontur") and not e_s.get("winkel"):
                continue
            ed.waehlen(f"ende:{s}")
            a.grab()
            assert [x for x in w._griffe if x["art"] in ("ende", "ende_k")], (pid, s)
        d.reject()
assert zaehler["konturen"] >= 24 and zaehler["enden"] >= 12, zaehler
ok(f"A1 Rohr-Editor: {zaehler['konturen']} Konturen und {zaehler['enden']} Enden mit Griffen in Abwicklung und 3D "
   "(Kastenrohr, Rundrohr, U-Profil)")

# ------------------------------------------------------------------ A2 Biegerohr
pid = profil_von("Rundrohr")
br = dict(faktor=1.0, elemente=[dict(art="gerade", s0=0, s1=200), dict(art="bogen", s0=200, s1=262.83, radius=40,
                                                                         winkel=90),
                                  dict(art="gerade", s0=262.83, s1=462.83)])
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0), biegerohr=br,
               konturen=[dict(art=sw.RECHTECK, anzahl=1, b=20, h=10, x=100, seite="oben")])
p = dict(profil_id=pid, werkstoff_id="S235-10219", laenge=462.83, stueck=1, technik=json.dumps(technik))
d = SchneidwegDialog(None, p, kx.profile[pid], dict(maschine="T11", stange=6000), kx, db.tabellen(), db)
ed = d.editor
d.resize(1600, 1000)
d.show()
warten(d)
assert d.biegerohr
ed.abwicklung_knopf.click()
warten(d)
b = ed.abwicklung_fenster.bild
b.zeigen(d.eingaben())
b.markieren(0)
b.grab()
assert {x[1]["feld"] for x in b._griffe} >= {"b", "h"}, [x[1]["feld"] for x in b._griffe]
assert not ed.werkzeug.aktiv()
d.reject()
ok("A2 Biegerohr ohne Tangentenzug: Griffe in der Abwicklung, 3D ohne Griffe")

# ------------------------------------------------------------------ A5 Biegezone live (S6 Teil 2)
from rohrlaser import dfm, live_pruefung, skizze as sk  # noqa: E402
qs_b = sk.Querschnitt(kx.profile[pid])
k_bogen = dict(art=sw.RECHTECK, anzahl=1, b=20, h=10, x=230, seite="oben")         # Bogen von 200 bis 262,83
e_b = dict(technik, konturen=[k_bogen])
lp = live_pruefung.Rohr(qs_b, e_b, 462.83, kx.profile[pid]["wand"], 0, dfm.regeln())
v = lp.pruefen(k_bogen)
assert v and v[0]["regel"] == dfm.BIEGEZONE and "Biegung 1" in v[0]["text"], v
k_fang = lp.fangen(k_bogen, ("x",))
assert not [x for x in lp.pruefen(k_fang) if x["regel"] == dfm.BIEGEZONE], k_fang
assert k_fang["x"] + 10 <= 200 + 0.2 or k_fang["x"] - 10 >= 262.83 - 0.2, k_fang
assert not lp.pruefen(dict(k_bogen, x=100))
ok(f"A5 Biegerohr: Kontur im Bogen live gemeldet ({v[0]['text']}), beim Ziehen auf x = {k_fang['x']:g} gefangen")

# ------------------------------------------------------------------ A3 Blech-Editor
BKONT = [dict(art=sw.BOHRUNG, anzahl=1, d=10, x=40, y=60),
         dict(art=sw.RECHTECK, anzahl=1, b=24, h=12, r=2, x=100, y=60, drehung=10),
         dict(art=sw.LANGLOCH, anzahl=1, l=24, b=8, x=170, y=60),
         dict(art=sw.POLYGON, anzahl=1, punkte="0,0; 20,0; 20,12; 0,12", x=240, y=60)]
n_blech = 0
for e in (dict(dicke=2, laenge=300, breite=120, konturen=BKONT),
          dict(art=blech.KANTTEIL, dicke=2, kantlaenge=300, konturen=BKONT,
               schenkel=[dict(laenge=30, winkel=90), dict(laenge=60, winkel=90), dict(laenge=30)])):
    d = BlechDialog(None, db, e)
    ed = d.editor
    d.resize(1366, 728)
    d.show()
    warten(d)
    assert isinstance(ed.werkzeug, BlechWerkzeug)
    a = ed.ansicht()
    for r in range(len(BKONT)):
        d.skizze.markieren(f"kontur:{r}")
        d.skizze.grab()
        assert d.skizze._k_griffe, (e.get("art"), r)
        ed.waehlen(f"kontur:{r}")
        warten(d)
        a.grab()
        assert ed.werkzeug._griffe, (e.get("art"), r)
        g = ed.werkzeug._griffe[0]
        assert ed.werkzeug.treffer(g["punkt"]) is not None
        n_blech += 1
    d.reject()
ok(f"A3 Blech-Editor: {n_blech} Konturen (Zuschnitt und Kantteil) mit Griffen in Abwicklung und am gefalteten Blech")

# ------------------------------------------------------------------ A4 Baugruppe / Satz in 3D
from rohrlaser.angebot_fenster import AngebotSeite  # noqa: E402

aufrufe = []
f = SimpleNamespace(positionen=[dict(art="Rohr", profil_id="QR 40x40x3", technik="{}"),
                                dict(art="Zukaufteil", technik=blech.speichern(dict(dicke=2, laenge=100, breite=50)))],
                    k=SimpleNamespace(profile={"QR 40x40x3": {}}),
                    baugruppe_bearbeiten=lambda r: aufrufe.append(("bg", r)),
                    blech_bearbeiten=lambda r: aufrufe.append(("blech", r)),
                    drehfraes_bearbeiten=lambda r: aufrufe.append(("dreh", r)),
                    schneidweg_berechnen=lambda r: aufrufe.append(("rohr", r)),
                    f=SimpleNamespace(meldung=lambda *a, **k: aufrufe.append(("meldung",))))
from PySide6.QtWidgets import QPushButton  # noqa: E402
from rohrlaser.step_dialog import Positionen3DDialog  # noqa: E402

quelle = (HIER.parent / "programm" / "rohrlaser" / "angebot_fenster.py").read_text(encoding="utf-8")
assert "Positionen3DDialog(self, self.positionen, netze, zeile, bearbeiten=self.editor_oeffnen" in quelle


def satz_3d(zeile):
    """Satz in 3D wie im Angebot (bearbeiten = editor_oeffnen der Seite), Zeile gewählt."""
    p3 = Positionen3DDialog(None, f.positionen, {}, zeile, bearbeiten=lambda r: AngebotSeite.editor_oeffnen(f, r))
    p3.show()
    app.processEvents()
    return p3


p3 = satz_3d(1)                                           # Knopf „Im Editor öffnen“ auf der Blech-Zeile
knopf = next(b for b in p3.findChildren(QPushButton) if b.text() == "Im Editor öffnen")
knopf.click()
app.processEvents()
p3 = satz_3d(0)                                           # Doppelklick auf das Teil im 3D (Rohr-Zeile)
p3.ansicht.ansicht.doppelklick_ziel()
app.processEvents()
p3 = satz_3d(1)                                           # Doppelklick auf die Zeile
p3.liste.cellDoubleClicked.emit(1, 0)
app.processEvents()
assert aufrufe == [("blech", 1), ("rohr", 0), ("blech", 1)], aufrufe
ok("A4 Satz/Baugruppe in 3D: Bearbeiten öffnet Rohr- bzw. Blech-Editor der Position (dieselben Griffe)")

# ------------------------------------------------------------------ A6 Werkzeuge je Editor (Stufe 2)
from rohrlaser.baugruppe_dialog import BaugruppeDialog  # noqa: E402
from rohrlaser.satz3d import Satz3dDialog  # noqa: E402
from rohrlaser.verbund_kontur import VerbundKonturen  # noqa: E402

pid = profil_von("Quadratrohr")
p = dict(profil_id=pid, werkstoff_id="S235-10219", laenge=400, stueck=1,
         technik=json.dumps(dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0), konturen=KONTUREN)))
d = SchneidwegDialog(None, p, kx.profile[pid], dict(maschine="T11", stange=6000), kx, db.tabellen(), db)
d.resize(1600, 1000)
d.show()
warten(d)
d.editor.abwicklung_knopf.click()
warten(d)
skizze_rohr, werkzeug_rohr = d.editor.abwicklung_fenster.bild, d.editor.werkzeug
d_b = BlechDialog(None, db, dict(dicke=2, laenge=300, breite=120, konturen=BKONT))
d_b.show()
warten(d_b)
WERKZEUGE = (("Live-Prüfung (S3)", "verletzt"), ("Maßkette (S4)", "_bezug_felder"),
             ("Mehrfachauswahl (S4)", "mehrfach"), ("Schneidfolge 2D (P4/S5)", "folge"))
tabelle = []
for name, attr in WERKZEUGE:
    zeile = (name, hasattr(skizze_rohr, attr), hasattr(d_b.skizze, attr))
    tabelle.append(zeile)
    assert zeile[1] and zeile[2], zeile
assert hasattr(werkzeug_rohr, "verletzt") and hasattr(d_b.editor.werkzeug, "verletzt")      # live auch im 3D
assert hasattr(d.editor.werkzeug, "_welt")                                                  # S6: Biegerohr im 3D
assert issubclass(Satz3dDialog, VerbundKonturen) and issubclass(BaugruppeDialog, VerbundKonturen)   # S8
d.reject()
d_b.reject()
ok("A6 Werkzeuge je Editor: " + ", ".join(n for n, *_ in tabelle) + " in Rohr- und Blech-Editor (2D und 3D), "
   "Biegerohr-3D, Konturen bearbeiten in Satz in 3D und Schweißbaugruppe")
