"""Rahmen- und Gestellgenerator 2.0, Phase 1 (Patrick 11.12.2026 „Freigeben wie empfohlen“): Konstruktionskern ohne Qt.
- Adapter: jeder Rahmen des Rahmen-Assistenten und jeder Rohrzug wird als Konstruktion gleich gerechnet (Rahmen
  bitgleich; Rohrzug je Rohr gleiche Länge und gleiches 3D-Netz, gleiche nur gedrehte Rohre darf der Kern zusammenfassen)
- Fugenprüfung an den echten 3D-Netzen (rohr3d): Gehrungen und Stöße schließen ohne Spalt und ohne Eindringen
- Demofälle Rechteckrahmen, Trapezrahmen, Untergestell mit T-Stößen; Rundrohr-Riegel zwischen gekreuzten Rohren
- Prüfung: rote Befunde statt stiller Vereinfachung (Länge 0, doppelt, Überlappung, Knoten/Profil fehlt, schräger
  Stoß, ungleich breite Gehrung, Parameterfehler), verwaiste Knoten gelb
- Überstand, Lage unabhängig von der Laufrichtung, drehung 90 = hochkant, JSON hin und zurück, kein Qt im Kern

Aufruf: python tests/test_konstruktion_kern.py
"""
import copy
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import konstruktion as ko, konstruktion_pruefung as kp  # noqa: E402
from rohrlaser import konstruktion_vorlagen as kv, rahmen, rohrzug  # noqa: E402

assert "PySide6" not in sys.modules, "Konstruktionskern darf Qt nicht laden"


def ok(t):
    print("OK    ", t)


QR = dict(form="Quadratrohr", a=40.0, b=40.0, wand=2.0)
RE = dict(form="Rechteckrohr", a=60.0, b=40.0, wand=2.0)
RD = dict(form="Rundrohr", a=48.3, wand=2.0)
RK = dict(form="Rundrohr", a=33.7, wand=2.0)
PROFILE = {"QR": QR, "RE": RE, "RD": RD, "RK": RK}


def teile_form(erg):
    return [(t["name"], t["laenge"], t["eingaben"], t["lagen"], t["koerper"]) for t in erg["teile"]]


def je_koerper(erg, profil_von):
    """{Körper: (Länge, sortierte Punkte des 3D-Netzes in Einbaulage)}."""
    out = {}
    for t in erg["teile"]:
        prof = profil_von(t)
        for lage, nr in zip(t["lagen"], t["koerper"]):
            pts = ko._netz_punkte(dict(eingaben=t["eingaben"], laenge=t["laenge"], lage=lage), prof)
            out[nr] = (t["laenge"], sorted(tuple(round(c, 2) for c in q) for q in pts))
    return out


# 1. Rahmen-Assistent als Konstruktion: bitgleich, und alle Fugen schließen
n = 0
for pid in ("QR", "RE", "RD"):
    p = PROFILE[pid]
    for form in rahmen.FORMEN:
        for ecken in rahmen.ECKEN:
            for hk in (False, True):
                for b, h, t in ((1000, 600, 400), (785, 760, 300)):
                    try:
                        alt = rahmen.bauen(p, form, b, h, t, ecken, hk)
                    except ValueError:
                        continue
                    k = kv.aus_rahmen(pid, p, form, b, h, t, ecken, hk)
                    r = ko.berechnen(k, PROFILE)
                    assert r["status"] == kp.GRUEN, (pid, form, ecken, hk, r["befunde"])
                    assert teile_form(r["erg"]) == teile_form(alt), (pid, form, ecken, hk)
                    assert r["erg"]["stoesse"] == alt["stoesse"], (pid, form, ecken, hk)
                    assert (r["erg"]["stecken"], r["erg"]["knick"]) == (alt["stecken"], alt["knick"])
                    if (b, h) == (1000, 600):
                        assert ko.fugen(k, PROFILE, r) == [], (pid, form, ecken, hk, ko.fugen(k, PROFILE, r))
                    n += 1
assert n >= 60, n
ok(f"Rahmen-Assistent: {n} Rahmen als Konstruktion bitgleich (Teile, Lagen, Stöße), Fugen dicht")

# Rundrohr-Gehrung (Fehler im alten Assistenten, behoben in Phase 1): lange Seite außen, Hülle wie Quadratrohr
k = kv.aus_rahmen("RD", RD, rahmen.RAHMEN, 1000, 600, None, rahmen.GEHRUNG)
r = ko.berechnen(k, PROFILE)
pts = [q for e in r["elemente"].values() for q in ko._netz_punkte(e, RD)]
lo = [min(q[i] for q in pts) for i in range(3)]
hi = [max(q[i] for q in pts) for i in range(3)]
assert abs(lo[0]) < 0.05 and abs(hi[0] - 1000) < 0.05 and abs(lo[2]) < 0.05 and abs(hi[2] - 600) < 0.05, (lo, hi)
assert abs(hi[1] - lo[1] - 48.3) < 0.2, (lo, hi)
ok("Rundrohr-Gehrungsrahmen: Außenmaß 1000 × 600 im 3D, Rohre in der Rahmenebene (Fehler alter Assistent behoben)")

# 2. Rohrzug als Konstruktion: je Rohr gleiche Länge und gleiches 3D-Netz
faelle = [
    [(0, 0, 0), (1000, 0, 0), (1000, 0, 800), (0, 0, 800), (0, 0, 0)],
    [(0, 0, 0), (1000, 0, 0), (1300, 0, 600)],
    [(0, 0, 0), (0, 0, 900), (800, 0, 900), (800, 0, 0)],
    [(0, 0, 0), (500, 0, 0), (500, 400, 0), (500, 400, 700)],
    [(0, 0, 0), (1200, 0, 0), (1000, 0, 900), (200, 0, 900), (0, 0, 0)],
    [(0, 0, 0), (600, 0, 0)],
]
n = 0
for pid in ("QR", "RE", "RD"):
    p = PROFILE[pid]
    for pk in faelle:
        for hk in (False, True):
            try:
                alt = rohrzug.bauen(p, pk, hk)
            except ValueError:
                continue
            k = kv.aus_rohrzug(pid, p, pk, hk)
            r = ko.berechnen(k, PROFILE)
            assert r["status"] == kp.GRUEN, (pid, pk, r["befunde"])
            assert je_koerper(r["erg"], lambda t: p) == je_koerper(alt, lambda t: p), (pid, pk, hk)
            assert len(r["erg"]["teile"]) <= len(alt["teile"])
            assert ko.fugen(k, PROFILE, r) == [], (pid, pk, hk)
            n += 1
assert n >= 30, n
ok(f"Rohrzug: {n} Züge als Konstruktion je Rohr gleich lang und im 3D deckungsgleich, Fugen dicht")

# 3. Demofälle (Knoten für Profilhöhe 40 mm in der Rahmenebene)
DEMO = dict(PROFILE, RD=dict(form="Rundrohr", a=40.0, wand=3.0))
for pid in ("QR", "RE", "RD"):
    r = ko.berechnen(kv.demo_rechteck(pid), DEMO)
    assert r["status"] == kp.GRUEN, r["befunde"]
    assert [(t["laenge"], len(t["lagen"])) for t in r["erg"]["teile"]] == [(1200.0, 2), (800.0, 2)], pid
    assert ko.fugen(kv.demo_rechteck(pid), DEMO, r) == []
ok("Fall 1 Rechteckrahmen 1200 × 800 außen, Gehrung: 2 × 1200 und 2 × 800 (gedrehte gleiche Rohre ein Teil)")

for pid in ("QR", "RD"):
    k = kv.demo_trapez(pid)
    r = ko.berechnen(k, PROFILE)
    assert r["status"] == kp.GRUEN and ko.fugen(k, PROFILE, r) == [], r["befunde"]
    schenkel = [t for t in r["erg"]["teile"] if len(t["lagen"]) == 2]
    assert len(schenkel) == 1 and len(r["erg"]["teile"]) == 3, teile_form(r["erg"])
    w = schenkel[0]["eingaben"]["a"]["winkel"] + schenkel[0]["eingaben"]["b"]["winkel"]
    assert abs(w - 90.0) < 0.01, w        # Gehrung unten + oben am Schenkel = 90° (Innenwinkel ergänzen sich)
ok("Fall 2 Trapezrahmen: gleiche Schenkel ein Teil, Gehrungen ergänzen sich zu 90°, Fugen dicht")

for pid, riegel in (("QR", 1120.0), ("RE", 1100.0), ("RD", 1200.0 - 40.0)):
    prof = DEMO
    k = kv.demo_untergestell(pid)
    r = ko.berechnen(k, prof)
    assert r["status"] == kp.GRUEN, r["befunde"]
    assert ko.fugen(k, prof, r) == [], (pid, ko.fugen(k, prof, r))
    lg = sorted(t["laenge"] for t in r["erg"]["teile"])
    assert riegel in lg and 900.0 in lg and 1400.0 in lg, (pid, lg)
    assert sum(len(t["lagen"]) for t in r["erg"]["teile"]) == 10
ok("Fall 5 Untergestell (vorne 900, hinten 1400): Pfosten durchlaufend, Riegel T-Stoß, Rundrohr mit Sattel, Fugen dicht")

# Rundrohr-Riegel zwischen einem senkrechten und einem schrägen Rundrohr: zweites Ende als gedrehter Sattel
for dy, dz in ((200, 200), (200, -200), (-100, 300), (0, 300)):
    k = ko.neu("RD")
    k["knoten"] = [dict(id="A", x=0, y=0, z=-500), dict(id="B", x=0, y=0, z=500), dict(id="C", x=500, y=-dy, z=-dz),
                   dict(id="D", x=500, y=dy, z=dz), dict(id="M", x=0, y=0, z=0), dict(id="N", x=500, y=0, z=0)]
    k["elemente"] = [dict(id="S", von="A", bis="B"), dict(id="W", von="C", bis="D"),
                     dict(id="R", von="M", bis="N", profil_id="RK")]
    k["verbindungen"] = [dict(knoten="M", art="stumpf", durchlauf="S", anschluss=["R"]),
                         dict(knoten="N", art="stumpf", durchlauf="W", anschluss=["R"])]
    r = ko.berechnen(k, PROFILE)
    assert r["status"] == kp.GRUEN and ko.fugen(k, PROFILE, r) == [], (dy, dz, ko.fugen(k, PROFILE, r))
    assert r["elemente"]["R"]["eingaben"]["a"] == {"sattel": 48.3}
ok("Rundrohr zwischen gekreuzten Rundrohren: Sattel und gedrehtes Gegenrohr, Fugen dicht")

# Fugenprüfung erkennt Fehler (Gegentest): Rohr 1 mm zu kurz -> Spalt, 1 mm zu lang -> dringt ein
k = kv.demo_rechteck("QR")
r = ko.berechnen(k, PROFILE)
for delta, wort in ((-1.0, "Spalt"), (1.0, "dringt")):
    r2 = copy.deepcopy(r)
    r2["elemente"]["E3"]["laenge"] += delta
    f = ko.fugen(k, PROFILE, r2)
    assert f and all(x["stufe"] == kp.ROT for x in f) and any(wort in x["text"] for x in f), f
k = kv.demo_untergestell("QR")
r = ko.berechnen(k, PROFILE)
r["elemente"]["RV"]["laenge"] += 0.5
assert any("dringt" in x["text"] for x in ko.fugen(k, PROFILE, r))
ok("Fugenprüfung: 1 mm Spalt, 1 mm und 0,5 mm Eindringen werden rot gemeldet")


# 4. Prüfung: rot statt stiller Vereinfachung
def zwei(pid="QR"):
    k = ko.neu(pid)
    k["knoten"] = [dict(id="A", x=0, y=0, z=0), dict(id="B", x=1000, y=0, z=0), dict(id="C", x=1000, y=0, z=600)]
    k["elemente"] = [dict(id="E1", von="A", bis="B"), dict(id="E2", von="B", bis="C")]
    k["verbindungen"] = [dict(knoten="B", art="gehrung", elemente=["E1", "E2"])]
    return k


def rot(k, wort, profile=PROFILE):
    r = ko.berechnen(k, profile)
    assert r["status"] == kp.ROT and r["erg"] is None, (wort, r["befunde"])
    assert any(wort in b["text"] for b in r["befunde"] if b["stufe"] == kp.ROT), (wort, r["befunde"])


r = ko.berechnen(zwei(), PROFILE)
assert r["status"] == kp.GRUEN and [t["laenge"] for t in r["erg"]["teile"]] == [1020.0, 620.0], teile_form(r["erg"])
k = zwei()
k["knoten"][2]["z"] = 0
k["knoten"][2]["x"] = 1000
rot(k, "Länge")                                     # E2 hat Länge 0
k = zwei()
k["elemente"].append(dict(id="E1", von="A", bis="C"))
rot(k, "mehrmals")
k = zwei()
k["elemente"].append(dict(id="E3", von="B", bis="A"))
rot(k, "")                                          # gleiche Knoten zweimal
k = zwei()
k["knoten"].append(dict(id="D", x=500, y=0, z=0))
k["elemente"].append(dict(id="E3", von="A", bis="D"))
rot(k, "")                                          # überlappt E1
k = zwei()
k["elemente"][1]["bis"] = "X"
rot(k, "X")
k = zwei()
k["elemente"][1]["profil_id"] = "fehlt"
rot(k, "")
k = zwei()
k["parameter"] = dict(L="1000*")
k["knoten"][1]["x"] = "L"
rot(k, "Parameter L")
k = zwei()
k["knoten"][2]["x"] = 1000 + 600 / 0.17             # flacher als 10° auf E1 (E2 fast parallel)
k["verbindungen"] = [dict(knoten="B", art="stumpf", durchlauf="E1", anschluss=["E2"])]
rot(k, "parallel")
k = zwei()
k["knoten"][2]["x"] = 1200
k["elemente"][1]["drehung"] = 30                    # schräger Stoß, eckiges Rohr um die Achse verdreht
k["verbindungen"] = [dict(knoten="B", art="stumpf", durchlauf="E1", anschluss=["E2"])]
rot(k, "verdreht")
k = zwei("RE")
k["elemente"][1]["drehung"] = 90                    # E2 hochkant: in der Knickebene 60 statt 40 breit
rot(k, "verschieden breit")
k = zwei("QR")
k["elemente"][1]["profil_id"] = "RD"
rot(k, "")                                          # Gehrung Quadrat- an Rundrohr: verschieden
k = zwei()
k["knoten"].append(dict(id="Z", x=0, y=500, z=0))
r = ko.berechnen(k, PROFILE)
assert r["status"] == kp.GELB and r["erg"], r["befunde"]
k = zwei()
k["verbindungen"] = []
r = ko.berechnen(k, PROFILE)
assert r["status"] == kp.GELB and [t["laenge"] for t in r["erg"]["teile"]] == [1000.0, 600.0], r["befunde"]
ok("Prüfung: Länge 0, doppelte Id, doppelte Knotenpaare, Überlappung, fehlender Knoten/Profil, Parameterfehler, "
   "fast paralleler oder verdrehter Stoß, ungleich breite Gehrung rot; verwaister Knoten, Knoten ohne Verbindung gelb")

# 4b. Phase 3: schräge Stöße als Gegenrohr-Ende (durchdringung), Fugen dicht, gleiche Rohre ein Teil
QK = dict(form="Quadratrohr", a=30.0, b=30.0, wand=2.0)
PROFILE["QK"] = QK
n = 0
for dp, ap in (("QR", "QR"), ("QR", "QK"), ("RE", "QR"), ("RD", "RK"), ("RD", "QK"), ("QR", "RK"), ("RD", "RD")):
    for ziel in ((600, 300), (-600, 300), (300, 600)):
        for rev in (False, True):
            for dreh in (0, 90):
                k = ko.neu(dp)
                k["knoten"] = [dict(id="A", x=0, y=0, z=0), dict(id="B", x=1000, y=0, z=0),
                               dict(id="M", x=500, y=0, z=0), dict(id="Z", x=500 + ziel[0], y=ziel[1], z=0)]
                e = dict(id="S", von="Z", bis="M") if rev else dict(id="S", von="M", bis="Z")
                e.update(profil_id=ap, drehung=dreh)
                k["elemente"] = [dict(id="D", von="A", bis="B"), e]
                k["verbindungen"] = [dict(knoten="M", art="stumpf", durchlauf="D", anschluss=["S"])]
                r = ko.berechnen(k, PROFILE)
                assert r["status"] == kp.GRUEN, (dp, ap, ziel, rev, dreh, r["befunde"])
                assert "gegen" in r["elemente"]["S"]["eingaben"]["b" if rev else "a"]
                assert ko.fugen(k, PROFILE, r) == [], (dp, ap, ziel, rev, dreh, ko.fugen(k, PROFILE, r))
                n += 1
ok(f"Schräge Stöße: {n} Fälle (eckig/rund an eckig/rund, beide Laufrichtungen, gedreht) als Gegenrohr-Ende, Fugen dicht")

for dp, ap in (("QR", "QR"), ("RD", "QK"), ("RD", "RK"), ("RE", "QK")):
    for r1, r2 in ((False, False), (True, False), (False, True)):
        k = ko.neu(dp)
        k["knoten"] = [dict(id="A", x=0, y=0, z=0), dict(id="B", x=1000, y=0, z=0), dict(id="M", x=500, y=0, z=0),
                       dict(id="O", x=800, y=500, z=0), dict(id="U", x=200, y=-500, z=0)]
        k["elemente"] = [dict(id="D", von="A", bis="B"),
                         dict(id="S1", von="O" if r1 else "M", bis="M" if r1 else "O", profil_id=ap),
                         dict(id="S2", von="M" if r2 else "U", bis="U" if r2 else "M", profil_id=ap)]
        k["verbindungen"] = [dict(knoten="M", art="stumpf", durchlauf="D", anschluss=["S1", "S2"])]
        r = ko.berechnen(k, PROFILE)
        assert [len(t["lagen"]) for t in r["erg"]["teile"]] == [1, 2], (dp, ap, r1, r2, teile_form(r["erg"]))
        prof = {e["id"]: PROFILE[e.get("profil_id") or dp] for e in k["elemente"]}
        einzeln = {v["nr"]: (v["laenge"], sorted(tuple(round(c, 2) for c in q)
                                                  for q in ko._netz_punkte(v, prof[i])))
                   for i, v in r["elemente"].items()}
        assert je_koerper(r["erg"], lambda t: PROFILE[t.get("profil_id") or dp]) == einzeln, (dp, ap, r1, r2)
        assert ko.fugen(k, PROFILE, r) == []
        assert {s_["achswinkel"] for s_ in r["erg"]["stoesse"]} == {59.0}, r["erg"]["stoesse"]
ok("Kreuzstoß schräg: beide Streben ein Teil (gewendet bzw. gedreht, 3D-Netze deckungsgleich), Achswinkel 59°")

for dp, ap, ziel in (("QR", "QK", (600, 300)), ("RD", "QK", (-600, 300)), ("QR", "QR", (300, 600))):
    k = ko.neu(dp)
    k["knoten"] = [dict(id="A", x=0, y=0, z=0), dict(id="M", x=500, y=0, z=0),
                   dict(id="Z", x=500 + ziel[0], y=ziel[1], z=0)]
    k["elemente"] = [dict(id="D", von="A", bis="M"), dict(id="S", von="M", bis="Z", profil_id=ap)]
    k["verbindungen"] = [dict(knoten="M", art="stumpf", durchlauf="D", anschluss=["S"])]
    r = ko.berechnen(k, PROFILE)
    assert r["status"] == kp.GRUEN and ko.fugen(k, PROFILE, r) == [] and r["elemente"]["D"]["laenge"] >= 500.0
ok("Schräger Stoß am Ende des durchlaufenden Rohrs: bündig verlängert, Fugen dicht")

import math  # noqa: E402
for grad, gut in ((11.0, True), (9.0, False)):      # Winkel zwischen den Achsen; durchdringung bis 80° schräg
    k = zwei()
    k["knoten"][2]["x"] = 1000 + 600 / math.tan(math.radians(grad))
    k["verbindungen"] = [dict(knoten="B", art="stumpf", durchlauf="E1", anschluss=["E2"])]
    r = ko.berechnen(k, PROFILE)
    assert (r["status"] != kp.ROT) == gut, (grad, r["befunde"])
    if gut:
        assert ko.fugen(k, PROFILE, r) == []
ok("Stoß 11° zwischen den Achsen geht (Fugen dicht), 9° rot (höchstens 80° schräg)")

# 4c. Fertigungsprüfung und Kollision
for hk in (False, True):
    r = ko.berechnen(kv.aus_rahmen("RE", RE, rahmen.RAHMEN, 1000, 600, None, rahmen.GEHRUNG, hk), PROFILE)
    assert r["status"] == kp.GRUEN, r["befunde"]
    assert all(t["eingaben"]["a"].get("achse") == ("über Breite" if not hk else None) for t in r["erg"]["teile"])
ok("Rechteckrohr-Gehrung flach: Gehrungsachse „über Breite“ (Fehler Rahmen-Assistent/Rohrzug behoben), Schneidweg rechnet")
k = zwei()
k["knoten"][1]["x"] = k["knoten"][2]["x"] = 6500
r = ko.berechnen(k, PROFILE)
assert r["status"] == kp.GELB and any("Stange" in b["text"] for b in r["befunde"]), r["befunde"]
k = zwei()
k["knoten"][2]["z"] = 50
r = ko.berechnen(k, PROFILE)
assert any("Spannen" in b["text"] for b in r["befunde"]), r["befunde"]
ok("Fertigung: Rohr über 6 m und sehr kurzes Rohr gelb")
k = zwei()
k["knoten"] += [dict(id="P", x=500, y=-300, z=0), dict(id="Q", x=500, y=300, z=0)]
k["elemente"].append(dict(id="E3", von="P", bis="Q"))
rot(k, "durchdringen sich")
k["knoten"][3]["z"] = k["knoten"][4]["z"] = 40.0                  # 40 mm daneben: QR 40 berührt nur
r = ko.berechnen(k, PROFILE)
assert not any("durchdringen" in b["text"] or "nah" in b["text"] for b in r["befunde"]), r["befunde"]
k["knoten"][3]["z"] = k["knoten"][4]["z"] = 39.0
rot(k, "durchdringen sich")
k = zwei("RD")
k["knoten"] += [dict(id="P", x=500, y=-300, z=50), dict(id="Q", x=500, y=300, z=50)]
k["elemente"].append(dict(id="E3", von="P", bis="Q", profil_id="RD"))
r = ko.berechnen(k, PROFILE)
assert not any("durchdringen" in b["text"] for b in r["befunde"]), r["befunde"]          # 50 > 48,3: frei
k["knoten"][3]["z"] = k["knoten"][4]["z"] = 40.0
rot(k, "durchdringen sich")
ok("Kollision: kreuzende Rohre ohne Verbindung rot, berührend erlaubt, Rundrohr mit Abstand frei")

# 5. Überstand, Laufrichtung, Drehung, JSON
k = zwei()
k["elemente"][0]["ueberstand_von"] = 25
r = ko.berechnen(k, PROFILE)
assert r["elemente"]["E1"]["laenge"] == 1045.0 and r["elemente"]["E1"]["lage"][0] == -25.0, r["elemente"]["E1"]
k["elemente"][0]["ueberstand_von"] = -5
rot(k, "Überstand")
ok("Überstand: Ende über den Knoten verlängert, Lage beginnt am verlängerten Ende; negativ rot")

k1, k2 = zwei("RE"), zwei("RE")
k2["elemente"][0].update(von="B", bis="A")
k2["verbindungen"][0]["elemente"] = ["E2", "E1"]
r1, r2 = ko.berechnen(k1, PROFILE), ko.berechnen(k2, PROFILE)
f1 = je_koerper(r1["erg"], lambda t: RE)
f2 = je_koerper(r2["erg"], lambda t: RE)
assert f1 == f2, "Laufrichtung eines Elements darf das Rohr im Raum nicht ändern"
ok("Laufrichtung: Element von B nach A gibt dasselbe Rohr im Raum")

k = zwei("RE")
k["elemente"][0]["drehung"] = 90
k["elemente"][1]["drehung"] = 90
r = ko.berechnen(k, PROFILE)
assert r["status"] == kp.GRUEN and [t["laenge"] for t in r["erg"]["teile"]] == [1030.0, 630.0], teile_form(r["erg"])
r0 = ko.berechnen(zwei("RE"), PROFILE)
assert [t["laenge"] for t in r0["erg"]["teile"]] == [1020.0, 620.0]
ok("Drehung 90°: Rechteckrohr hochkant (60 in der Rahmenebene), ohne Drehung flach (40) wie Rahmen-Assistent")

k = kv.demo_untergestell("QR")
assert ko.lesen(ko.text(k)) == k
assert ko.berechnen(ko.lesen(ko.text(k)), PROFILE)["erg"] == ko.berechnen(k, PROFILE)["erg"]
try:
    ko.lesen(dict(version=99))
    raise AssertionError("fremde Version gelesen")
except ValueError:
    pass
ok("JSON: Konstruktion hin und zurück gleich, fremde Version abgelehnt")

# 6. Verbindungen vorschlagen (Grundstock Phase 2): Demofälle ohne Verbindungen ergeben dieselben Rohre
from rohrlaser import konstruktion_verbindung as kvb  # noqa: E402
for f in (kv.demo_rechteck, kv.demo_trapez, kv.demo_untergestell):
    k = f("QR")
    soll = ko.berechnen(k, PROFILE)["erg"]
    k["verbindungen"] = []
    k["verbindungen"] = kvb.vorschlagen(k)
    assert ko.berechnen(k, PROFILE)["erg"] == soll, f.__name__
k = kv.demo_untergestell("QR")
arten = {v["knoten"]: v["art"] for v in k["verbindungen"]}
assert arten["VL1"] == "stumpf" and arten["VL2"] == "stumpf"          # Pfosten vor Riegel, T-Stoß innen
k["verbindungen"] = kvb.art_setzen(k, "VL2", "gehrung")
assert next(v for v in k["verbindungen"] if v["knoten"] == "VL2")["art"] == "gehrung"
assert ko.berechnen(k, PROFILE)["status"] == kp.GRUEN
ok("Verbindungen vorschlagen: Gehrung an Ecken gleicher Gruppe, Pfosten laufen durch, Art je Knoten umstellbar")

assert "PySide6" not in sys.modules
ok("Kern ohne Qt (PySide6 nicht geladen)")
print("Konstruktionskern: alle Tests bestanden.")
