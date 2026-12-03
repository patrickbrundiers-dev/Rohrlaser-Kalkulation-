"""Test: Packplan statt Rezept (Auftrag A-2026-003, Konzept K-2026-003, Freigabe Patrick 03.12.2026).

Testplan T-2026-003 Teil A:
A2 Invarianten: Summe gepackt + offen = Stückzahl je Position nach jeder Aktion, ungültige Aktionen ändern nichts.
A3 Speichern/Wiederherstellen: JSON hin und zurück identisch, Mengenänderung -> veraltet mit sichtbarem Grund.
P0a (D-1, Patrick 03.12.): 6-m-Teile bleiben mit Überstand auf der Europalette, aber mit Hinweis „Überlänge“.
"""
import copy
import json
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import fracht_angebot, packplan, paletten  # noqa: E402
from rohrlaser.packplan import PlanFehler  # noqa: E402


def ok(text):
    print("OK    ", text)


EUR = dict(lht_id="EUR", bezeichnung="Europalette", art="Palette", laenge=1200, breite=800, hoehe=144,
           eigengewicht=25, nutzlast=1000, max_laenge=1160, aktiv="ja")
LG = dict(lht_id="LG", bezeichnung="Langgut", art="Langgut", laenge=6000, breite=800, hoehe=100, eigengewicht=40,
          nutzlast=2000, max_laenge=7000, aktiv="ja")
GB = dict(lht_id="GB", bezeichnung="Gitterbox", art="Gitterbox", laenge=1200, breite=800, hoehe=800, eigengewicht=70,
          nutzlast=1500, aktiv="ja")
LHT = [EUR, LG, GB]
K3 = {"palette_packkern": "ja"}


def pos(nr, form, a, b, w, laenge, n, kg, ws="Stahl"):
    return (dict(id=nr, pos=nr * 10, artikel=f"A{nr}", stueck=n, laenge=laenge),
            dict(gewicht=kg, profil_abm=(form, a, b, w), grundwerkstoff=ws))


def ware(teile):
    return [t[0] for t in teile], [t[1] for t in teile]


def vorschlag(teile, std="EUR", lg=None):
    p, w = ware(teile)
    return packplan.aus_packliste(paletten.packen(p, w, LHT, std, lg, K3), p, w, K3, LHT)


def bilanz_ok(plan, teile):
    p, w = ware(teile)
    s = packplan.soll(p, w)
    g = packplan.gepackt(plan)
    o = packplan.offen(plan, s)
    return all(g.get(k, 0) + o.get(k, 0) == n for k, n in s.items()) and not packplan.pruefen(plan, s, LHT)


def tu(plan, teile, aktion, **args):
    return packplan.ausfuehren(plan, aktion, ware(teile), LHT, K3, wer="test", **args)


# ------------------------------------------------------------------ P0a Überlänge
t = [pos(1, "Rechteckrohr", 60, 40, 3, 6000, 30, 27.0)]
r = paletten.packen(*ware(t), LHT, "EUR", "LG", K3)
assert r["paletten"][0]["lht_id"] == "EUR", r["je_lht"]
assert any(paletten.UEBERLAENGE in h and "Langgut prüfen" in h for h in r["hinweise"]), r["hinweise"]
assert any(paletten.UEBERLAENGE in a for a in r["paletten"][0]["aufbau"]), r["paletten"][0]["aufbau"]
assert paletten.lht_liste(r)[0]["ueberlaenge"] == 6000
r = paletten.packen(*ware([pos(1, "Rechteckrohr", 60, 40, 3, 1000, 30, 4.5)]), LHT, "EUR", "LG", K3)
assert not any(paletten.UEBERLAENGE in h for h in r["hinweise"]), r["hinweise"]
r = paletten.packen(*ware(t), LHT, "EUR", "LG", {})
assert r["paletten"][0]["lht_id"] == "LG" and not any(paletten.UEBERLAENGE in h for h in r["hinweise"])
ok("6.000-mm-Rohre bleiben auf der Europalette (D-1), Hinweis „Überlänge … Langgut prüfen“ in Packliste und lht")
fd = dict(lht=LHT)
kopf = dict(datum="2026-12-03", fracht_plz="20095")
d = fracht_angebot.auto_rechnen(fd, kopf, *ware(t), None, dict(absender_plz="40210", fracht_lht_standard="EUR",
                                                               fracht_lht_langgut="LG", palette_packkern="ja"))
assert any(paletten.UEBERLAENGE in h for h in d.get("hinweise", [])), d
ok("Automatische Fracht nennt die Überlänge in ihren Hinweisen")

# ------------------------------------------------------------------ Vorschlag -> Plan
T = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 400, 3.5), pos(2, "Rundrohr", 30, 30, 2, 800, 100, 1.2)]
plan = vorschlag(T)
assert plan["status"] == packplan.VORSCHLAG and bilanz_ok(plan, T)
assert [ps["id"] for ps in plan["packstuecke"]] == [f"P{i + 1}" for i in range(len(plan["packstuecke"]))]
erg = packplan.rechnen(plan, *ware(T), LHT, K3)
assert not erg["fehler"] and not erg["offen"] and not erg["konflikte"], (erg["fehler"], erg["konflikte"])
auto = paletten.packen(*ware(T), LHT, "EUR", None, K3)
assert len(plan["packstuecke"]) == auto["anzahl"]
lht = packplan.lht_liste(plan, erg, LHT)
assert sum(x["anzahl"] for x in lht) == auto["anzahl"]
assert abs(sum(x["gewicht"] * x["anzahl"] for x in lht) - sum(p["brutto"] for p in auto["paletten"])) < 0.01
ok(f"Vorschlag als Packplan: {len(plan['packstuecke'])} Packstücke, Bilanz und Bruttogewicht wie die Packliste")

# ------------------------------------------------------------------ A2.1 100 Stück auf 3 Packstücke
T1 = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 100, 3.5)]
p1 = vorschlag(T1)
assert len(p1["packstuecke"]) == 1
p2 = tu(p1, T1, "teilen", pid="P1", anzahl=3)
assert [packplan.menge(ps, "1") for ps in p2["packstuecke"]] == [34, 33, 33] and bilanz_ok(p2, T1)
assert p2["status"] == packplan.BEARBEITET and p2["protokoll"][-1]["aktion"] == "teilen"
assert p1["status"] == packplan.VORSCHLAG and len(p1["packstuecke"]) == 1      # Ausgangsplan unverändert
ok("A2.1 100 Stück auf 3 Packstücke: 34/33/33, Bilanz 100, Ausgangsplan unverändert")

# ------------------------------------------------------------------ A2.2/A2.3 zusammenführen
p3 = tu(p2, T1, "zusammenfuehren", pid="P1", mit="P2")
assert len(p3["packstuecke"]) == 2 and packplan.menge(packplan.packstueck(p3, "P1"), "1") == 67 and bilanz_ok(p3, T1)
ok("A2.2 Zusammenführen: 34 + 33 = 67 auf Packstück 1, Bilanz gleich")
T2 = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 400, 3.5)]
q = vorschlag(T2)
assert len(q["packstuecke"]) == 2
vorher = copy.deepcopy(q)
try:
    tu(q, T2, "zusammenfuehren", pid="P1", mit="P2")
    raise AssertionError("Zusammenführen über die Zuladung hätte abgelehnt werden müssen")
except PlanFehler as e:
    assert "nicht übernommen" in str(e), e
assert q == vorher
ok("A2.3 Zusammenführen über Zuladung/Höhe: abgelehnt mit Grund, Plan unverändert")

# ------------------------------------------------------------------ A2.4 Teilmenge lösen, A2.5 zusammen und trennen
p4 = tu(p1, T1, "verschieben", pos_id="1", stueck=1, von="P1", nach=None)
assert [packplan.menge(ps, "1") for ps in p4["packstuecke"]] == [99, 1] and bilanz_ok(p4, T1)
ok("A2.4 ein Teil separat: 99 + 1 auf neuem Packstück")
T3 = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 20, 3.5), pos(2, "Quadratrohr", 40, 40, 2, 1000, 20, 3.5)]
a = packplan.aus_packliste(paletten.packen(*ware(T3), LHT, "EUR", None, dict(K3, palette_max_artikel=1)),
                           *ware(T3), K3, LHT)
assert len(a["packstuecke"]) == 2
b = tu(a, T3, "zusammenfuehren", pid="P1", mit="P2")
c = tu(b, T3, "verschieben", pos_id="2", stueck=20, von="P1", nach=None)
assert len(c["packstuecke"]) == 2 and packplan.gepackt(c) == packplan.gepackt(a) and bilanz_ok(c, T3)
ok("A2.5 zwei Positionen zusammen und wieder getrennt: gleiche Mengen je Position")

# ------------------------------------------------------------------ A2.6 ungültige Aktionen
for args, grund in ((dict(pos_id="1", stueck=101, von="P1", nach=None), "nur 100"),
                    (dict(pos_id="1", stueck=0, von="P1", nach=None), "ungültig"),
                    (dict(pos_id="9", stueck=1, von="P1", nach=None), "gibt es"),
                    (dict(pos_id="1", stueck=5, von=None, nach="P1"), "offen")):
    try:
        tu(p1, T1, "verschieben", **args)
        raise AssertionError(args)
    except PlanFehler as e:
        assert grund in str(e), (args, e)
Tw = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 20, 3.5, "Stahl"), pos(2, "Quadratrohr", 40, 40, 2, 1000, 20, 3.5,
                                                                    "Edelstahl")]
w = vorschlag(Tw)
assert len(w["packstuecke"]) == 2
ziel = next(ps["id"] for ps in w["packstuecke"] if packplan.menge(ps, "1"))
quelle = next(ps["id"] for ps in w["packstuecke"] if packplan.menge(ps, "2"))
try:
    tu(w, Tw, "verschieben", pos_id="2", stueck=20, von=quelle, nach=ziel)
    raise AssertionError("Werkstoffe gemischt")
except PlanFehler as e:
    assert "Grundwerkstoffe" in str(e), e
ok("A2.6 zu viel, 0 Stück, unbekannte Position, nichts offen, Stahl auf Edelstahl: abgelehnt mit Grund")
s = tu(w, Tw, "sonderladung", pid=ziel, an=True, bemerkung="mit Zwischenholz getrennt")
s = tu(s, Tw, "verschieben", pos_id="2", stueck=20, von=quelle, nach=ziel)
assert len(s["packstuecke"]) == 1 and bilanz_ok(s, Tw)
try:
    tu(w, Tw, "sonderladung", pid=ziel, an=True)
    raise AssertionError("Sonderladung ohne Bemerkung")
except PlanFehler:
    pass
ok("Sonderladung nur mit Bemerkung; dann dürfen Grenzen bewusst überschritten werden")

# ------------------------------------------------------------------ Löschen, offen, einsortieren, bestätigen
o = tu(p2, T1, "loeschen", pid="P2")
erg = packplan.rechnen(o, *ware(T1), LHT, K3)
assert erg["offen"] == {"1": 33} and bilanz_ok(o, T1)
try:
    tu(o, T1, "bestaetigen")
    raise AssertionError("bestätigen mit offenen Teilen")
except PlanFehler as e:
    assert "offen" in str(e)
v = packplan.vorschlag_offen(o, *ware(T1), LHT, "EUR", None, K3)
o2 = tu(o, T1, "offen_einsortieren", vorschlag=v)
assert not packplan.offen(o2, packplan.soll(*ware(T1))) and bilanz_ok(o2, T1)
f = tu(o2, T1, "bestaetigen")
assert f["status"] == packplan.BESTAETIGT
try:
    tu(f, T1, "teilen", pid="P1", anzahl=2)
    raise AssertionError("gesperrt")
except PlanFehler as e:
    assert "gesperrt" in str(e)
assert tu(f, T1, "entsperren")["status"] == packplan.BEARBEITET
ok("Löschen macht Teile offen (nie verloren), Restmengen einsortieren, Bestätigen sperrt, Entsperren")

# ------------------------------------------------------------------ Ladungsträger, Werte von Hand, Bündel, Sicherung
g = tu(p1, T1, "ladungstraeger", pid="P1", lht_id="GB")
assert packplan.lht_liste(g, packplan.rechnen(g, *ware(T1), LHT, K3), LHT)[0]["lht_id"] == "GB"
h = tu(p1, T1, "hand_werte", pid="P1", aussen=[1250, 820, 600], brutto=412.5)
eh = packplan.rechnen(h, *ware(T1), LHT, K3)
x = packplan.lht_liste(h, eh, LHT)[0]
assert x["gewicht"] == 412.5 and x["masse"] == [1250.0, 820.0, 600.0], x
h2 = tu(h, T1, "hand_werte", pid="P1", brutto=packplan.WEG)
assert "brutto" not in packplan.packstueck(h2, "P1")["hand"] and packplan.packstueck(h2, "P1")["hand"]["aussen"]
bu = tu(p1, T1, "buendel", pid="P1", pos_id="1", stueck_je=30, umreifung=2)
assert len(packplan.packstueck(bu, "P1")["buendel"]) == 3
si = tu(bu, T1, "sicherung", pid="P1", liste=[dict(art="Kantenschutz", anzahl=4, preis_je=0.8, kg_je=0.1)])
es = packplan.rechnen(si, *ware(T1), LHT, K3)
assert abs(es["je"]["P1"]["brutto"] - packplan.rechnen(p1, *ware(T1), LHT, K3)["je"]["P1"]["brutto"] - 0.4) < 1e-6
assert packplan.sicherung_kosten(si) == [("Packstück 1: 4 × Kantenschutz à 0,80 €", 3.2)]
pl = packplan.als_packliste(si, es, *ware(T1), LHT, K3)
assert any("3 Bündel à 30 Stück" in t for t in pl["paletten"][0]["aufbau"]), pl["paletten"][0]["aufbau"]
b2 = tu(bu, T1, "verschieben", pos_id="1", stueck=50, von="P1", nach=None)
assert len(packplan.packstueck(b2, "P1")["buendel"]) == 1 and bilanz_ok(b2, T1)
ok("Ladungsträger je Packstück, Außenmaß/Brutto von Hand (und zurück), Bündel, Sicherung mit kg und €")

# ------------------------------------------------------------------ A2.8 Zufallsfolgen
random.seed(26003)
abgelehnt = gemacht = 0
for fall in range(60):
    TT = [pos(i + 1, random.choice(["Quadratrohr", "Rundrohr", "Rechteckrohr"]), random.choice([20, 30, 40, 60]),
              random.choice([20, 40]), 2, random.choice([400, 900, 1100, 2000]), random.randint(1, 80),
              random.uniform(0.5, 8), random.choice(["Stahl", "Stahl", "Edelstahl"])) for i in range(random.randint(1, 3))]
    pl_ = vorschlag(TT)
    for _ in range(8):
        ids = [ps["id"] for ps in pl_["packstuecke"]]
        akt = random.choice(["verschieben", "teilen", "zusammenfuehren", "loeschen", "ladungstraeger"])
        try:
            if akt == "verschieben" and ids:
                q_ = random.choice(ids)
                ps_ = packplan.packstueck(pl_, q_)
                if not ps_["inhalt"]:
                    continue
                x_ = random.choice(ps_["inhalt"])
                args = dict(pos_id=x_["pos_id"], stueck=random.randint(1, x_["stueck"]), von=q_,
                            nach=random.choice(ids + [None, "offen"]))
            elif akt in ("teilen", "loeschen", "ladungstraeger") and ids:
                args = dict(pid=random.choice(ids))
                if akt == "teilen":
                    args["anzahl"] = random.randint(2, 3)
                if akt == "ladungstraeger":
                    args["lht_id"] = random.choice(["EUR", "GB"])
            elif akt == "zusammenfuehren" and len(ids) > 1:
                args = dict(pid=ids[0], mit=random.choice(ids[1:]))
            else:
                continue
            vor_ = copy.deepcopy(pl_)
            try:
                pl_ = tu(pl_, TT, akt, **args)
                gemacht += 1
            except PlanFehler:
                assert pl_ == vor_
                abgelehnt += 1
            assert bilanz_ok(pl_, TT), (fall, akt, args)
        except PlanFehler:
            pass
assert gemacht > 100, gemacht
ok(f"A2.8 Zufallsfolgen: {gemacht} Aktionen übernommen, {abgelehnt} abgelehnt, Bilanz nach jeder Aktion gleich")

# ------------------------------------------------------------------ A3 speichern, lesen, veraltet
text = json.dumps(si, ensure_ascii=False)
wieder = packplan.lesen(text)
assert wieder == si and packplan.lesen(json.loads(text)) == si
assert packplan.lesen("kaputt") is None and packplan.lesen({"x": 1}) is None
ok("A3.1 Packplan als JSON gespeichert und identisch wiederhergestellt")
plan_w, erg_w = packplan.wirksam(si, *ware(T1), LHT, K3)
assert plan_w is not None and not erg_w["offen"] and not erg_w["fehler"]
assert packplan.wirksam(p1, *ware(T1), LHT, K3) == (None, None)            # Vorschlag: Automatik wie bisher
T1b = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 80, 3.5)]
plan_w, grund = packplan.wirksam(si, *ware(T1b), LHT, K3)
assert plan_w is None and "veraltet" in grund and "geändert" in grund, grund
erg = packplan.rechnen(si, *ware(T1b), LHT, K3)
assert erg["veraltet"] and any("20 zu viel" in f for f in erg["fehler"]), erg["fehler"]
T1c = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 130, 3.5)]
erg = packplan.rechnen(si, *ware(T1c), LHT, K3)
assert erg["veraltet"] and erg["offen"] == {"1": 30}
ok("A3.4 Stückzahl geändert: Plan veraltet mit Grund (zu viel bzw. 30 offen), Fracht fällt sichtbar auf Automatik")
T1d = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 100, 60.0)]     # gleiche Stückzahl, viel schwerer: passt nicht mehr
erg = packplan.rechnen(si, *ware(T1d), LHT, K3)
ohne_sonder = {pid: k for pid, k in erg["konflikte"].items() if not packplan.packstueck(si, pid).get("sonderladung")}
assert ohne_sonder, erg["konflikte"]
plan_w, grund = packplan.wirksam(si, *ware(T1d), LHT, K3)
assert plan_w is None and "veraltet" in grund and "Packstück" in grund, grund
ok(f"A3.5 Gewicht geändert, Stückzahl gleich: Konflikt ohne Sonderladung -> Plan veraltet ({grund[:80]}…)")
