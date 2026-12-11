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

# ------------------------------------------------------------------ Phase 5: Vorlagen, Bohrungen, Spiegeln
P5 = dict(PROFILE, D40=dict(form="Rundrohr", a=40.0, wand=3.0), Q40=dict(form="Quadratrohr", a=40.0, b=40.0, wand=3.0))
for f in (kv.demo_a_gestell, lambda p, d=40.0: kv.demo_a_gestell(p, d=d, mittelsteg=False), kv.demo_portal,
          kv.demo_untergestell_schraeg, kv.demo_raeumlich, kv.demo_frei, kv.demo_px5):
    for pid in ("Q40", "D40"):
        k = f(pid, d=40.0)
        r = ko.berechnen(k, P5)
        kurz = [b for b in r["befunde"] if "Spannen" not in b["text"]]          # PX5-Stutzen: kurz, nur Hinweis
        assert r["status"] != kp.ROT and not kurz and r["erg"], (pid, r["befunde"])
        assert not ko.fugen(k, P5, r), (pid, ko.fugen(k, P5, r))
        assert sum(len(t["lagen"]) for t in r["erg"]["teile"]) == len(k["elemente"])
k = kv.demo_raeumlich("Q40")
richtungen = set()
for e in k["elemente"]:
    pk, _ = ko.punkte(k)
    v = [round(pk[e["bis"]][i] - pk[e["von"]][i], 3) for i in range(3)]
    richtungen.add(tuple(1 if abs(c) > 1e-6 else 0 for c in v))
assert len(richtungen) >= 4 and (1, 1, 0) in richtungen and (1, 0, 1) in richtungen, richtungen
ys = {round(p[1], 1) for p in ko.punkte(k)[0].values()}
assert len(ys) >= 3
ok("Vorlagen Phase 5: A-Gestell (mit/ohne Mittelsteg), Portal mit Diagonalen, schräges Untergestell mit Diagonalen, "
   "räumliches Gestell (≥ 4 Achsrichtungen, 3 Ebenen), freies Fünfeck – je Quadrat- und Rundrohr grün, Fugen dicht")


def loecher(k, pid):
    """Bohrungen in Welt: (Element, Mitte auf der Außenwand, Achse) aus dem exakten 3D-Netz (rohr3d.geometrie)."""
    from rohrlaser import konstruktion_geometrie as kg, rohr3d

    def in_lage(q, lage):          # wie baugruppe_ansicht.in_lage (das Qt lädt)
        o, z, x = lage[0:3], lage[3:6], lage[6:9]
        y = kg.kreuz(z, x)
        return tuple(o[i] + q[0] * x[i] + q[1] * y[i] + q[2] * z[i] for i in range(3))
    r = ko.berechnen(k, P5)
    out = []
    for eid, d in sorted(r["elemente"].items()):
        n = rohr3d.netz(d["eingaben"], P5[pid], d["laenge"])
        o = in_lage((0, 0, 0), d["lage"])
        for kr in n["geo"]["kreise"]:
            m = in_lage(kr["m"], d["lage"])
            a = in_lage(kr["n"], d["lage"])
            out.append((eid, tuple(round(c, 3) for c in m), tuple(round(a[i] - o[i], 6) for i in range(3)), kr["d"]))
    return r, out


for pid, laengen in (("D40", {"UN": 705.0, "RE": 680.0, "OB": 785.0, "LI": 760.0, "SR": 61.0, "SU": 61.0}),
                     ("Q40", {"UN": 685.0, "RE": 660.0, "OB": 785.0, "LI": 760.0, "SR": 41.0, "SU": 41.0})):
    k = kv.demo_px5(pid)
    r, ls = loecher(k, pid)
    assert {e: d["laenge"] for e, d in r["elemente"].items()} == laengen, r["elemente"]
    assert ls == [("LI", (20.0, -40.0, 20.0), (0.0, 0.0, 1.0), 12.0), ("OB", (765.0, 680.0, 20.0), (0.0, 0.0, 1.0),
                                                                         12.0),
                  ("SR", (746.0, 210.0, 20.0), (0.0, 0.0, 1.0), 12.0),               # Stutzen: 41 über Außenkante,
                  ("SU", (540.0, -21.0, 20.0), (0.0, 0.0, 1.0), 12.0)], ls          # Bohrung 20 vom freien Ende
    k2, h = ko.spiegeln(k)
    r2, ls2 = loecher(k2, pid)
    assert not h and r2["status"] != kp.ROT and not ko.fugen(k2, P5, r2)
    assert {e: d["laenge"] for e, d in r2["elemente"].items()} == laengen
    assert ls2 == [("LI", (766.0, -40.0, 20.0), (0.0, 0.0, 1.0), 12.0), ("OB", (21.0, 680.0, 20.0),     # um 20 … 766
                                                                         (0.0, 0.0, 1.0), 12.0),
                   ("SR", (40.0, 210.0, 20.0), (0.0, 0.0, 1.0), 12.0), ("SU", (246.0, -21.0, 20.0), (0.0, 0.0, 1.0),
                                                                        12.0)], ls2
    assert ko.spiegeln(k2)[0]["knoten"] != k["knoten"]                  # Rechnung bleibt Rechnung
    assert ko.punkte(ko.spiegeln(k2)[0])[0] == ko.punkte(k)[0]          # zweimal gespiegelt = Original
ok("PX5 (Patrick): Rahmen 785 × 760 mit Überständen und Sattel bzw. Gehrung, 2 Stutzen 41 mm, 4 × Bohrung Ø12 einseitig "
   "20 mm vom Ende genau "
   "an der Stelle in 3D; gespiegelt: gleiche Längen, Bohrungen gespiegelt, zweimal gespiegelt = Original")

k = kv.demo_px5("Q40")
li = next(e for e in k["elemente"] if e["id"] == "LI")
li["bohrungen"] = [dict(d=12.0, x=20.0, ab="bis", richtung=[0.0, 1.0, 0.0])]          # längs zur Achse
assert ko.berechnen(k, P5)["status"] == kp.ROT
li["bohrungen"] = [dict(d=12.0, x=20.0, ab="bis", richtung=[0.0, 0.0, 1.0], durch=True, anzahl=3, abstand=50.0)]
r = ko.berechnen(k, P5)
kont = r["elemente"]["LI"]["eingaben"]["konturen"]
assert [(c["seite"], c["x"], c["anzahl"]) for c in kont] == [("hinten", 640.0, 3), ("vorne", 640.0, 3)], kont
li["bohrungen"] = [dict(d=12.0, x=757.0, ab="von", richtung=[0.0, 0.0, 1.0], anzahl=1)]
assert ko.berechnen(k, P5)["status"] == kp.ROT                                         # ragt über das Rohrende
li["bohrungen"] = [dict(d=12.0, x=20.0, richtung=[1.0, 0.0, 1.0])]                     # schräg zur Fläche
assert ko.berechnen(k, P5)["status"] == kp.ROT
ok("Bohrungen: längs zur Achse, über das Ende hinaus und schräg zur Fläche rot; durch beide Wände und Teilung ab Ende B")

# Rohre mit Konturen werden nie gewendet zusammengefasst (Lage der Bohrung ab Ende A)
k = ko.neu("Q40")
for i, (x, y) in enumerate(((0, 0), (1000, 0), (0, 300), (1000, 300)), 1):
    k["knoten"].append(dict(id=f"K{i}", x=x, y=y, z=0))
loch = dict(d=10.0, x=100.0, ab="von", richtung=[0.0, 0.0, 1.0])
k["elemente"] = [dict(id="A", von="K1", bis="K2", name="Rohr", bohrungen=[loch]),
                 dict(id="B", von="K4", bis="K3", name="Rohr", bohrungen=[dict(loch, ab="bis")])]
r = ko.berechnen(k, P5)
assert len(r["erg"]["teile"]) == 2, r["erg"]["teile"]
k["elemente"][1]["bohrungen"] = [loch]
k["elemente"][1].update(von="K3", bis="K4")
assert len(ko.berechnen(k, P5)["erg"]["teile"]) == 1
ok("Rohre mit Bohrungen: nur gleich eingebaute sind ein Teil (nie gewendet oder gedreht)")

# Kastengestell und Triangel-Rahmen (Beispiele Patrick 11.12.2026); Fugen: zwei Anschlüsse am selben Knoten
k = kv.demo_kasten("Q40", l=1500, b=1000, h=800, a=300)
r = ko.berechnen(k, P5)
assert r["status"] == kp.GRUEN and not ko.fugen(k, P5, r), (r["befunde"], ko.fugen(k, P5, r))
lg = sorted(round(r["elemente"][e["id"]]["laenge"], 3) for e in k["elemente"])
assert lg == [800.0] * 4 + [920.0] * 6 + [1420.0] * 6, lg
pk = ko.punkte(k)[0]
assert abs(pk["VL1"][1] - pk["VL0"][1] - 300) < 1e-9
k = kv.demo_kasten("D40")
r = ko.berechnen(k, P5)
f = ko.fugen(k, P5, r, hinweise=True)
assert not ko.fugen(k, P5, r) and len(f) == 12, f               # Rundrohr: zwei Riegel je Ecke, nur Hinweis
assert all(b["stufe"] == kp.GELB and "durchdringen sich" in b["text"] for b in f), f
k = kv.demo_triangel("D40")
r = ko.berechnen(k, P5)
assert r["status"] == kp.GRUEN and not ko.fugen(k, P5, r), (r["befunde"], ko.fugen(k, P5, r))
assert round(r["elemente"]["OB"]["laenge"], 3) == 2000.0 and len(r["elemente"]) == 8
for kn in k["knoten"]:                                    # beide Beine eines Bocks auf denselben Knoten: rot
    if kn["id"] in ("LS2", "LF2", "LQ2"):
        kn["x"] = "D/2"
k["elemente"] = [dict(e, bis="LS1") if e["id"] == "LB2" else e for e in k["elemente"]]
k["verbindungen"] = kvb.vorschlagen(dict(k, verbindungen=[]))
r = ko.berechnen(k, P5)
f = ko.fugen(k, P5, r, hinweise=True)
assert any("LB1 und LB2 durchdringen sich" in b["text"] and b["stufe"] == kp.GELB for b in f), f
ok("Kastengestell (16 Rohre, Ebene in Höhe A) und Triangel-Rahmen grün und dicht; zwei Anschlüsse, die sich am "
   "selben Knoten durchdringen, meldet die Fugenprüfung als Hinweis")

# PX5 von Hand (Anleitung): Rechteckrahmen + Überstand an Gehrung = rot; Ecke auf Stoß -> das überstehende Rohr läuft
k = kv.demo_rechteck("D40", b=725.0, h=700.0)
k["elemente"][3]["ueberstand_bis"] = 60.0                  # E4 links, unten an K1
r = ko.berechnen(k, P5)
assert r["status"] == kp.ROT and any("Überstand an K1" in b["text"] for b in r["befunde"]), r["befunde"]
k["verbindungen"] = kvb.art_setzen(k, "K1", "stumpf")
v = next(v for v in k["verbindungen"] if v["knoten"] == "K1")
assert v["durchlauf"] == "E4" and v["anschluss"] == ["E1"], v            # E4 ist kürzer, steht aber über
r = ko.berechnen(k, P5)
assert r["status"] == kp.GRUEN and r["elemente"]["E4"]["laenge"] == 760.0 and not ko.fugen(k, P5, r)
ok("Überstand an einer Gehrung bzw. an einem anstoßenden Ende rot; Ecke auf Stoß: das überstehende Rohr läuft durch")

# vorhandene Sätze als Konstruktion (Konstruktion bearbeiten): jedes Rohr genau gleich, sonst abgelehnt
n_ok = 0
for pid in ("QR", "RE", "RD"):
    for form, ecken in ((rahmen.RAHMEN, rahmen.GEHRUNG), (rahmen.RAHMEN, rahmen.STUMPF), (rahmen.QUADER, rahmen.STUMPF)):
        erg = rahmen.bauen(PROFILE[pid], form, 1000, 600, 400, ecken)
        k, grund = kv.aus_koerpern([dict(t, profil_id=pid) for t in erg["teile"]], PROFILE, pid)
        assert k and not grund, (pid, form, ecken, grund)
        n_ok += 1
zug = rohrzug.bauen(QR, [(0, 0, 0), (800, 0, 0), (800, 600, 300), (0, 600, 300)])
k, grund = kv.aus_koerpern([dict(t, profil_id="QR") for t in zug["teile"]], PROFILE, "QR")
assert k and not grund, grund
erg = rahmen.bauen(QR, rahmen.RAHMEN, 1000, 600, None, rahmen.GEHRUNG)
falsch = [dict(t, profil_id="QR") for t in erg["teile"]]
falsch[0] = dict(falsch[0], laenge=falsch[0]["laenge"] + 5)
k, grund = kv.aus_koerpern(falsch, PROFILE, "QR")
assert k is None and "käme anders heraus" in grund, grund
ok(f"Vorhandene Sätze als Konstruktion: {n_ok} Rahmen/Quader und ein räumlicher Rohrzug genau übernommen, ein "
   "verändertes Rohr wird abgelehnt statt angepasst")

# einfache Bedienung ohne Qt: Rohr anhängen mit Richtung + Länge, Punkt auf Rohr, Hinweis
from rohrlaser import konstruktion_einfach as ke  # noqa: E402

k, kid = ke.anhaengen(ko.neu("D40"), P5, None, "rechts", 1000)
assert kid == "K2" and ko.punkte(k)[0]["K2"] == (980.0, 20.0, 0.0)           # außen: Achse = 1000 − D
k2, kid2 = ke.anhaengen(k, P5, "K2", "hoch", 500, ke.MASS[1])
assert ko.punkte(k2)[0][kid2] == (980.0, 520.0, 0.0)                         # Mitte zu Mitte
assert ke.anhaengen(k, P5, None, "hoch", 500)[0] is None                      # schon Knoten: Ecke wählen
assert ke.anhaengen(k, P5, "K2", "hoch", 30)[0] is None                       # außen kleiner Rohrmaß
k3, p3 = ke.punkt_auf_rohr(k, P5, "E1", 100, "bis")
assert ko.punkte(k3)[0][p3] == (900.0, 20.0, 0.0)                             # 100 ab Außenkante rechts
assert ke.punkt_auf_rohr(k, P5, "E1", 1500)[0] is None
assert "Vorlage wählen" in ke.naechster_schritt(ko.neu("D40"), None)
ok("Einfach (Kern): Rohr anhängen außen/Mitte, Fehler bei zu kurz oder ohne Ecke, Punkt ab Außenkante, Hinweis")

# ------------------------------------------------------------------ Ablösung Rahmen-Assistent: Quader und Hochkant
for pid, hk in (("QR", False), ("RD", False), ("RE", False), ("RE", True)):
    a_, b_ = PROFILE[pid]["a"], PROFILE[pid].get("b") or PROFILE[pid]["a"]
    k = kv.demo_quader(pid, 1200, 800, 600, d=a_ if hk else b_, t=b_ if hk else a_)
    k["hochkant"] = hk
    r = ko.berechnen(k, PROFILE)
    alt = rahmen.bauen(PROFILE[pid], rahmen.QUADER, 1200, 600, 800, rahmen.STUMPF, hk)
    assert r["status"] != kp.ROT, (pid, hk, r["befunde"])
    neu_l = sorted((round(t["laenge"], 1), len(t["lagen"])) for t in r["erg"]["teile"])
    alt_l = sorted((round(t["laenge"], 1), len(t["lagen"])) for t in alt["teile"])
    assert neu_l == alt_l, (pid, hk, neu_l, alt_l)
    assert not [b for b in ko.fugen(k, PROFILE, r) if b["stufe"] == kp.ROT], (pid, hk)
k = kv.demo_rechteck("RE")
k["parameter"]["D"] = 60.0
k["hochkant"] = True
r = ko.berechnen(k, PROFILE)
alt = rahmen.bauen(RE, rahmen.RAHMEN, 1200, 800, ecken=rahmen.GEHRUNG, hochkant=True)
assert sorted(round(t["laenge"], 1) for t in r["erg"]["teile"]) == sorted(round(t["laenge"], 1) for t in alt["teile"])
assert ko.fugen(k, PROFILE, r) == []
ok("Quader-Vorlage = Quader des Rahmen-Assistenten (Quadrat, Rund, Rechteck flach/hochkant gleiche Längen); "
   "Schalter Hochkant dreht Rechteckrohre wie der Assistent")

assert "PySide6" not in sys.modules
ok("Kern ohne Qt (PySide6 nicht geladen)")
print("Konstruktionskern: alle Tests bestanden.")
