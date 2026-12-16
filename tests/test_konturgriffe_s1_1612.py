"""Stufe 2, Paket S1 (Plan „Jede Kontur bearbeitbar“, Patrick 16.12.2026): die restlichen Konturarten haben Griffe.

- K1 griff_kern ohne Oberfläche: Lochfeld (Ø, Reihen, Teilung quer, erster Zug setzt Teilung quer mit), Senk-Ø D,
  Ausschnitt mit Tiefe (b, h, Tiefe senkrecht), Durchbruch (Ø, Tiefe längs, Winkel), V-Ausschnitt (β),
  Schrifthöhe der Text-Gravur; Grenzen (d < D, Reihen ganzzahlig ≥ 1); bekannte Arten unverändert.
- K2 Rohr-Editor in jeder Profilform (Quadrat-, Rechteck-, Rundrohr, U, C, L, RP): jede dieser Konturen hat ihre
  Griffe in der Abwicklung und im 3D, dazu Verschieben im 3D (auch Gravur und Text-Gravur); ein Zug am Griff ändert
  genau das Feld, und zwar in einem Rückgängig-Schritt.
- K3 Blech-Editor: Senk-Ø D und Schrifthöhe auch am Blech.

Aufruf: python tests/test_konturgriffe_s1_1612.py
"""
import collections
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import griff_kern as gk, schneidweg as sw  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402


def ok(t):
    print("OK    ", t)


def felder(e):
    return {g["feld"] for g in gk.griffe(e)}


# ------------------------------------------------------------------ K1 griff_kern
lf = dict(art=sw.LOCHFELD, anzahl=3, abstand=15, d=6, reihen=2, teilung_q=12, x=100)
assert felder(lf) >= {"d", "reihen", "teilung_q", "abstand", "drehung"}, felder(lf)
g = {x["feld"]: x for x in gk.griffe(lf)}
assert g["reihen"]["wert"] == 2 and gk.wert_neu(g["reihen"], 6.0) == 3 and isinstance(gk.wert_neu(g["reihen"], 6.0), int)
assert gk.wert_neu(g["reihen"], -40.0) == 1
assert gk.aenderung(g["reihen"], 3) == {"reihen": 3}
assert gk.wert_neu(g["teilung_q"], 2.0) == 16.0         # zwei Reihen: die obere Reihe liegt bei halber Teilung
eins = dict(lf, reihen=None, teilung_q=None)
r1 = {x["feld"]: x for x in gk.griffe(eins)}["reihen"]
assert r1["wert"] == 1 and gk.aenderung(r1, 2) == {"reihen": 2, "teilung_q": 15}, gk.aenderung(r1, 2)
assert "Reihen quer 3" == gk.text(g["reihen"], 3)
sk_ = dict(art=sw.SENKUNG, anzahl=1, d=9, D=18)
g = {x["feld"]: x for x in gk.griffe(sk_)}
assert set(g) == {"d", "D"} and g["d"]["hi"] == 17.5 and g["D"]["lo"] == 9.5
assert gk.wert_neu(g["D"], -10) == 9.5 and gk.wert_neu(g["d"], 10) == 17.5
au = dict(art=sw.AUSSCHNITT, anzahl=1, b=20, h=12, tiefe=10, umriss=[[-10, -6], [10, -6], [10, 6], [-10, 6]])
g = {x["feld"]: x for x in gk.griffe(au)}
assert set(g) >= {"b", "h", "tiefe"} and g["tiefe"].get("normal") and g["tiefe"]["faktor"] == 1.0
assert "umriss" not in gk.vorschau(au, g["b"], 30)
assert felder(dict(au, kontur_form="Rund")) >= {"b", "tiefe"} and "h" not in felder(dict(au, kontur_form="Rund"))
db_ = dict(art=sw.DURCHBRUCH, anzahl=1, d=30, winkel=0, umriss=[[-15, -15], [15, -15], [15, 15], [-15, 15]])
g = {x["feld"]: x for x in gk.griffe(db_)}
assert set(g) == {"d", "winkel"} and g["winkel"]["einheit"] == "°" and gk.text(g["winkel"], 30) == "Winkel zur Wand 30°"
assert gk.wert_neu(g["winkel"], 100) == 80.0 and gk.wert_neu(dict(g["winkel"], wert=-20), 5) == -15.0   # Codex #941
assert gk.wert_neu(dict(g["winkel"], wert=-20), -100) == -80.0
assert felder(dict(db_, t=20)) == {"d", "t", "winkel"}
assert felder(dict(art=sw.V_AUSSCHNITT, anzahl=1, beta=90, umriss=[[-20, 0], [20, 0], [0, 30]])) == {"beta"}
assert felder(dict(art=sw.TEXT_GRAVUR, anzahl=1, text="AB12", hoehe=5)) == {"hoehe"}
gh = gk.griffe(dict(art=sw.TEXT_GRAVUR, anzahl=1, text="AB12", hoehe=5, winkel=90))[0]    # dreht mit (Codex #941)
assert abs(gh["richtung"][0] - 1) < 1e-9 and abs(gh["richtung"][1]) < 1e-9 and gh["punkt"][0] > 0, gh
assert felder(dict(art=sw.GRAVUR, anzahl=1, laenge=30)) == set()
assert felder(dict(art=sw.SONDERKONTUR, anzahl=1, umriss=[[0, 0], [5, 0], [5, 5]])) == set()
assert felder(dict(art=sw.RECHTECK, anzahl=1, b=20, h=10, r=2)) == {"b", "h", "r", "drehung"}
assert felder(dict(art=sw.BOHRUNG, anzahl=1, d=10)) == {"d"}
ok("K1 griff_kern: Lochfeld, Senk-Ø D, Ausschnitt mit Tiefe, Durchbruch, V-Ausschnitt, Schrifthöhe; Grenzen, "
   "ganze Reihen, bekannte Arten unverändert")
from rohrlaser import blech_zeichnen as bz  # noqa: E402
assert {g["feld"] for g in bz.kontur_griffe(dict(art=sw.SENKUNG, anzahl=1, d=9, D=18, x=40, y=40))} == {"d", "D"}
assert {g["feld"] for g in bz.kontur_griffe(dict(art=sw.TEXT_GRAVUR, anzahl=1, text="A1", hoehe=6, x=40, y=40))} \
    == {"hoehe"}
ok("K3 Blech-Editor: Senk-Ø D und Schrifthöhe auch am Blech")


# ------------------------------------------------------------------ K2 Rohr-Editor je Profilform
def warten(d=None):
    for _ in range(5):
        app.processEvents()
    QTest.qWait(120)
    ed = getattr(d, "editor", None)
    for _ in range(60):
        if ed is None or not ed.zeitgeber.isActive():
            break
        QTest.qWait(50)
    app.processEvents()


db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
kx = db.kontext()
formen = collections.OrderedDict()
for pid, p in kx.profile.items():
    if p.get("form") and p["form"] not in formen and (p.get("a") or 0) >= 40 and (p.get("wand") or 0) >= 2:
        formen[p["form"]] = pid
assert len(formen) >= 6, list(formen)
NEU = [(dict(art=sw.LOCHFELD, anzahl=3, abstand=15, d=6, reihen=2, teilung_q=12), {"d", "reihen", "teilung_q"}),
       (dict(art=sw.SENKUNG, anzahl=1, d=9, D=18), {"d", "D"}),
       (dict(art=sw.AUSSCHNITT, anzahl=1, b=20, h=12, tiefe=6), {"b", "h", "tiefe"}),
       (dict(art=sw.DURCHBRUCH, anzahl=1, d=20, winkel=0), {"d", "winkel"}),
       (dict(art=sw.V_AUSSCHNITT, anzahl=1, beta=90), {"beta"}),
       (dict(art=sw.TEXT_GRAVUR, anzahl=1, text="AB12", hoehe=5), {"hoehe"}),
       (dict(art=sw.GRAVUR, anzahl=1, laenge=30), set())]
gesehen = collections.Counter()
for form, pid in formen.items():
    konts, x = [], 80
    for e, _ in NEU:
        konts.append(dict(e, x=x, seite="oben"))
        x += 90
    technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0), konturen=konts)
    p = dict(profil_id=pid, werkstoff_id="S235-10219", laenge=x + 80, stueck=1, technik=json.dumps(technik))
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
    ein = d.eingaben()
    gueltig = []
    for r, (e, soll) in enumerate(NEU):
        z = ein["konturen"][r]
        if z.get("art") in (sw.DURCHBRUCH, sw.V_AUSSCHNITT) and len(z.get("umriss") or ()) < 3:
            continue                    # passt nicht zum Profil (Rechner meldet es), dann auch keine Griffe
        gueltig.append(r)
        b.markieren(r)
        b.grab()
        ist = {x[1]["feld"] for x in b._griffe}
        assert ist >= soll, (form, e["art"], "2D", ist)
    f.close()
    ed.modus_setzen("3D")
    warten(d)
    a = d.ansicht3d.ansicht
    w = ed.werkzeug
    for r in gueltig:
        e, soll = NEU[r]
        ed.waehlen(f"kontur:{r}")
        a.grab()
        arten = {x["art"] for x in w._griffe if x.get("zeile") == r}
        ist = {x["griff"]["feld"] for x in w._griffe if x["art"] == "mass" and x.get("zeile") == r}
        assert ist >= soll, (form, e["art"], "3D", ist)
        assert "laengs" in arten, (form, e["art"], "3D verschieben", arten)
        for x in w._griffe:
            if x["art"] == "mass" and x.get("zeile") == r:
                assert w.treffer(x["punkt"]) is not None, (form, e["art"], x["griff"]["feld"])
        gesehen[e["art"]] += 1
    # ein Zug in 3D: Reihen des Lochfelds 2 -> 3 in einem Schritt
    ed.waehlen("kontur:0")
    a.grab()
    gr = next(x for x in w._griffe if x["art"] == "mass" and x["griff"]["feld"] == "reihen")
    schritte = ed.verlauf.count()
    assert w.druck(gr["punkt"], Qt.LeftButton)
    w.ziehen(gr["punkt"] + gr["richtung"] * 6.5)
    w.loslassen()
    warten(d)
    assert d.eingaben()["konturen"][0]["reihen"] == 3, (form, d.eingaben()["konturen"][0])
    assert ed.verlauf.count() == schritte + 1, (form, ed.verlauf.count(), schritte)
    d.reject()
assert gesehen[sw.LOCHFELD] == len(formen) and gesehen[sw.TEXT_GRAVUR] == len(formen), gesehen
assert gesehen[sw.DURCHBRUCH] >= 2 and gesehen[sw.V_AUSSCHNITT] >= 1, gesehen
ok(f"K2 Rohr-Editor, {len(formen)} Profilformen: neue Griffe in Abwicklung und 3D, Gravur im 3D verschiebbar, "
   f"Zug Reihen 2 -> 3 in einem Schritt ({dict(gesehen)})")
print("Alle Prüfungen bestanden.")
from testende import beenden  # noqa: E402
beenden()                       # Qt-Abbau beim Beenden stürzt im Container sonst manchmal ab
