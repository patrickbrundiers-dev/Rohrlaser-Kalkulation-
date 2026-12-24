"""S8 Im Satz und in der Baugruppe direkt bearbeiten (Plan „Jede Kontur im Editor bearbeitbar machen“, Stufe 2,
Patrick 16.12.2026, E6): Griffe am Teil im 3D von „Satz in 3D“ und im Editor der Schweißbaugruppe.

- S8.1 Konflikt-Regel ohne Fenster: geänderte Kontur bzw. geändertes Ende, das vorher an einem Nachbarrohr lag ->
  Nachbar gemeldet; Kontur fern vom Nachbarn bzw. unverändert -> nichts. Umkehr der Einbaulage.
- S8.2 Satz in 3D (STEP S03 Rahmen): Knopf „Konturen bearbeiten“, Klick auf die Strebe nahe Ende A wählt Teil und
  Ende, Griffe am Körper in Einbaulage; Gehrung am Ende ziehen ändert nur die Strebe (ein Schritt, Holm unverändert),
  der Holm, an dem das Ende stößt, wird rot (Art GK) mit Hinweis; Rückgängig nimmt es zurück; OK schreibt die
  Eingaben über den Schneidweg-Rechner in die Position (Schnittlänge neu), der Holm bleibt bitgleich.
- S8.3 Editor der Schweißbaugruppe: derselbe Knopf und dieselben Griffe.

Braucht PostgreSQL und OpenCascade wie die anderen STEP-Tests.
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import step_messen  # noqa: E402
from rohrlaser import schneidweg as sw, skizze as sk, step, verbund_kontur as vk  # noqa: E402
from rohrlaser.ansicht3d import entpacken  # noqa: E402
from rohrlaser.baugruppe_ansicht import in_lage  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.satz3d import TEIL  # noqa: E402

app = QApplication.instance() or QApplication([])


def ok(t):
    print("OK    ", t)


# ------------------------------------------------------------------ S8.1 Konflikt-Regel
qs = sk.Querschnitt(dict(form="Quadratrohr", a=40, b=40, wand=2))
LAGE = [0, 0, 0, 0, 0, 1, 1, 0, 0]                  # Rohr längs Z
e0 = dict(a=dict(winkel=0), b=dict(winkel=0), konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=20, x=100, seite="oben"),
                                                       dict(art=sw.BOHRUNG, anzahl=1, d=8, x=300, seite="oben")])
# Nachbar steht senkrecht auf der Oberseite bei x = 100 (Achse +Y ab der Wand)
nachbar = [(7, (0.0, 20.0, 100.0), (0.0, 420.0, 100.0), 10.0)]
e1 = json.loads(json.dumps(e0))
e1["konturen"][0]["x"] = 110
assert vk.konflikte(e0, e1, qs, 500, [LAGE], 0.0, nachbar) == {7: "Kontur 1"}
e2 = json.loads(json.dumps(e0))
e2["konturen"][1]["x"] = 320                         # Bohrung fern vom Nachbarn
assert vk.konflikte(e0, e2, qs, 500, [LAGE], 0.0, nachbar) == {}
e3 = json.loads(json.dumps(e0))
e3["b"]["winkel"] = 30                               # Ende B: dort steht kein Nachbar
assert vk.konflikte(e0, e3, qs, 500, [LAGE], 0.0, nachbar) == {}
am_ende = [(3, (0.0, -100.0, 520.0), (0.0, 100.0, 520.0), 20.0)]       # Querrohr direkt hinter Ende B
assert vk.konflikte(e0, e3, qs, 500, [LAGE], 0.0, am_ende) == {3: "Ende B"}
assert vk.konflikte(e0, e0, qs, 500, [LAGE], 0.0, nachbar + am_ende) == {}
lage = [10, 20, 30, 1, 0, 0, 0, 0, 1]
p = in_lage((3.0, -4.0, 50.0), lage)
assert max(abs(a - b) for a, b in zip(vk.aus_lage(p, lage), (3.0, -4.0, 50.0))) < 1e-9
ok("S8.1 Konflikt-Regel: geänderte Kontur/Ende am Nachbarn gemeldet, sonst nichts; Einbaulage umkehrbar")

# ------------------------------------------------------------------ Satz aus der STEP (wie tests/test_satz3d.py)
datei = HIER / "step_struktur" / "S03_Rahmen_geschweisst.step"
tmp = Path(tempfile.mkdtemp())
step_messen.main(["--ausgabe", str(tmp / "m.txt"), "--json", str(tmp / "m.json"), "--netze", str(tmp / "netze"),
                  str(datei)])
mw = step.struktur_anhaengen(step.lade_netze(step.lies_messwerte(tmp / "m.txt"), tmp / "netze"), tmp / "m.json")
for x in mw:
    x.update(_saetze=1, _stueck=1, _uebernehmen=True)
db = Datenbank(tmp / "satz.db")
k = db.kontext()
erg = step.uebernehmen(mw, [], k, db.zeilen("gewinde"), None, "S235-10219", None, neue_profile=True, zukauf_liste=[])
satz = step.satzname(datei)
db.profile_anlegen(erg["profile"])
a = db.angebot_neu(dict(kunde="Test", maschine="T11"))
for q in erg["positionen"]:
    netz = q.pop("_netz", None)
    q.pop("_zukauf", None)
    pid = db.position_neu(a, q)
    if netz:
        db.netz_speichern(pid, netz)
db.satz_daten_speichern(a, satz, erg["satz_daten"][satz])
netze = db.netze(a)
rolle = {kn: pid for pid in netze for kn in (entpacken(netze[pid]) or {}).get("koerper") or ()}
holm, strebe = rolle["1"], rolle["3"]
vorher = {q["id"]: q for q in db.positionen(a)}

f = Hauptfenster(db, stumm=True)
seite = f.angebot_oeffnen(a)
gesehen = {}


def warten():
    for _ in range(5):
        app.processEvents()
    QTest.qWait(30)


def strebe_bearbeiten(d, wo):
    """Konturen bearbeiten: Klick auf die Strebe nahe Ende A, Gehrung ziehen, Rückgängig, nochmal."""
    d.resize(1500, 900)
    d.show()
    warten()
    a3 = d.ansicht3d.ansicht
    assert d.kontur_knopf.isEnabled() and not d.kontur_knopf.isChecked()
    d.kontur_knopf.setChecked(True)
    koerper = d._koerper if wo == "satz" else d._koerper_lage
    nr = next(i for i, (pid, _, _) in enumerate(koerper) if pid == strebe)
    _, lage, _ = koerper[nr]
    klick = d.geklickt if wo == "satz" else d._3d_geklickt
    assert klick(dict(id=f"{TEIL}{nr}", punkt=in_lage((0.0, 10.0, 5.0), lage))) == strebe
    w = a3.werkzeug
    assert isinstance(w, vk.VerbundWerkzeug) and w.aktiv() and w.ende() == "a", (w, w.ende() if w else None)
    a3.grab()
    g = next((g for g in w._griffe if g["art"] == "ende" and g["seite"] == "a"), None)
    assert g is not None, [x["art"] for x in w._griffe]
    # der Griff sitzt am Körper in Einbaulage: Bildpunkt des Endes A der Strebe
    bild = a3.bildpunkt()
    pa = bild(in_lage((0.0, 0.0, 0.0), lage))
    assert math.hypot(g["punkt"].x() - pa[0], g["punkt"].y() - pa[1]) < 60, (g["punkt"], pa)
    holm_vorher = next(t for t in d.teile if t["_id"] == holm)["_q"]
    schritte = d.verlauf.count()
    assert w.druck(g["punkt"], Qt.LeftButton)
    w.ziehen(g["punkt"] + g["richtung"] * 15.0)
    w.loslassen()
    warten()
    e = sw.lesen(next(t for t in d.teile if t["_id"] == strebe)["_q"]["technik"])
    gesehen[wo + "_winkel"] = (e.get("a") or {}).get("winkel")
    assert gesehen[wo + "_winkel"], e.get("a")
    assert next(t for t in d.teile if t["_id"] == holm)["_q"] is holm_vorher         # Nachbar nie nachgezogen
    assert d.verlauf.count() == schritte + 1, (d.verlauf.count(), schritte)
    assert list(d.technik_geaendert()) == [strebe]
    netz = a3.netz
    assert netz["t"].get(vk.KONFLIKT), "kein Nachbar rot"
    assert "passt nicht mehr zu" in d.ansicht3d.info.text(), d.ansicht3d.info.text()
    gesehen[wo + "_info"] = d.ansicht3d.info.text()
    d.verlauf.undo()
    warten()
    assert not d.technik_geaendert() and not (a3.netz["t"].get(vk.KONFLIKT))
    d.verlauf.redo()
    warten()
    assert list(d.technik_geaendert()) == [strebe]
    d._ok()
    return d.result()


assert seite.satz_3d(satz=satz, dialog=lambda d: strebe_bearbeiten(d, "satz"))
nachher = {q["id"]: q for q in db.positionen(a)}
assert nachher[holm]["technik"] == vorher[holm]["technik"] and nachher[holm].get("a_schnitt") == vorher[holm].get(
    "a_schnitt")
e = sw.lesen(nachher[strebe]["technik"])
assert abs(abs((e.get("a") or {}).get("winkel") or 0) - abs(gesehen["satz_winkel"])) < 1e-6, e.get("a")
assert nachher[strebe].get("schneidweg") != vorher[strebe].get("schneidweg"), "Schnittlänge nicht neu gerechnet"
ok(f"S8.2 Satz in 3D: Strebe Ende A im 3D auf {abs(gesehen['satz_winkel']):g}° gezogen (ein Schritt, Rückgängig), "
   f"Holm rot, OK schreibt die Strebe neu, Holm bitgleich")

# ------------------------------------------------------------------ S8.3 Schweißbaugruppe
seite = f.angebot_oeffnen(a)
assert seite.satz_zu_bg(satz=satz, dialog=lambda bd: bd._ok() or bd.result())
seite.neu_laden()
zeile = next(r for r, q in enumerate(seite.positionen) if q["id"] == strebe)
vorher = {q["id"]: q for q in db.positionen(a)}
assert seite.baugruppe_bearbeiten([zeile], dialog=lambda d: strebe_bearbeiten(d, "bg"))
nachher = {q["id"]: q for q in db.positionen(a)}
assert nachher[holm]["technik"] == vorher[holm]["technik"]
assert nachher[strebe]["technik"] != vorher[strebe]["technik"]
ok("S8.3 Editor der Schweißbaugruppe: derselbe Knopf, Griffe am Teil, Holm rot, Rückgängig, OK schreibt die Strebe")
print("\nAlle S8-Prüfungen bestanden.")
