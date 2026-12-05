"""Test: Testmatrix Packplan (C-2026-004 P1, Testplan T-2026-003 A2.7/A2.8).

A2.8: 1.000 Zufallsfolgen (fester Seed) aus allen Aktionen; nach jedem Schritt gilt je Position
gepackt + offen = bestellt, eine abgelehnte Aktion ändert den Plan nicht.
A2.7: Eine Ausnahme mitten in einer Aktion (eingeschleust) lässt den Plan unverändert, keine Teile verloren oder doppelt.
Nur synthetische Daten.
"""
import copy
import os
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import packplan, paletten  # noqa: E402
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


def bilanz_ok(plan, teile):
    p, w = ware(teile)
    s = packplan.soll(p, w)
    g = packplan.gepackt(plan)
    o = packplan.offen(plan, s)
    return all(g.get(k, 0) + o.get(k, 0) == n for k, n in s.items()) and not packplan.pruefen(plan, s, LHT)


def tu(plan, teile, aktion, **args):
    return packplan.ausfuehren(plan, aktion, ware(teile), LHT, K3, wer="test", **args)


def zufall_aktion(pl, teile):
    """(Aktion, Argumente) oder None, wenn die gewürfelte Aktion hier nicht geht."""
    ids = [ps["id"] for ps in pl["packstuecke"]]
    akt = random.choice(["verschieben", "verschieben", "teilen", "zusammenfuehren", "loeschen", "ladungstraeger",
                         "offen_einsortieren"])
    if akt == "verschieben" and ids:
        q = random.choice(ids)
        ps = packplan.packstueck(pl, q)
        if not ps["inhalt"]:
            return None
        x = random.choice(ps["inhalt"])
        return akt, dict(pos_id=x["pos_id"], stueck=random.randint(1, x["stueck"]), von=q,
                         nach=random.choice(ids + [None, "offen"]))
    if akt in ("teilen", "loeschen", "ladungstraeger") and ids:
        args = dict(pid=random.choice(ids))
        if akt == "teilen":
            args["anzahl"] = random.randint(2, 3)
        if akt == "ladungstraeger":
            args["lht_id"] = random.choice(["EUR", "GB", "LG"])
        return akt, args
    if akt == "zusammenfuehren" and len(ids) > 1:
        return akt, dict(pid=ids[0], mit=random.choice(ids[1:]))
    if akt == "offen_einsortieren":
        if not packplan.offen(pl, packplan.soll(*ware(teile))):
            return None
        return akt, dict(vorschlag=packplan.vorschlag_offen(pl, *ware(teile), LHT, "EUR", None, K3))
    return None


# ------------------------------------------------------------------ A2.8 1.000 Zufallsfolgen
random.seed(2026004)
FOLGEN, SCHRITTE = 1000, 6
gemacht = abgelehnt = 0
t0 = time.perf_counter()
for fall in range(FOLGEN):
    TT = [pos(i + 1, random.choice(["Quadratrohr", "Rundrohr", "Rechteckrohr"]), random.choice([20, 30, 40, 60]),
              random.choice([20, 40]), 2, random.choice([400, 900, 1100, 2000]), random.randint(1, 80),
              random.uniform(0.5, 8), random.choice(["Stahl", "Stahl", "Edelstahl"]))
          for i in range(random.randint(1, 3))]
    pl = packplan.aus_packliste(paletten.packen(*ware(TT), LHT, "EUR", None, K3), *ware(TT), K3, LHT)
    assert bilanz_ok(pl, TT), fall
    for _ in range(SCHRITTE):
        z = zufall_aktion(pl, TT)
        if z is None:
            continue
        akt, args = z
        vor = copy.deepcopy(pl)
        try:
            pl = tu(pl, TT, akt, **args)
            gemacht += 1
        except PlanFehler:
            assert pl == vor, (fall, akt, args)
            abgelehnt += 1
        assert bilanz_ok(pl, TT), (fall, akt, args)
dauer = time.perf_counter() - t0
assert gemacht > 2000, gemacht
ok(f"A2.8 {FOLGEN} Zufallsfolgen: {gemacht} Aktionen übernommen, {abgelehnt} abgelehnt, Bilanz nach jedem Schritt "
   f"gleich ({dauer:.1f} s)")

# ------------------------------------------------------------------ A2.7 Ausnahme mitten in der Aktion
TT = [pos(1, "Quadratrohr", 40, 40, 2, 1000, 100, 3.5), pos(2, "Rundrohr", 30, 30, 2, 800, 40, 1.2)]
pl = packplan.aus_packliste(paletten.packen(*ware(TT), LHT, "EUR", None, K3), *ware(TT), K3, LHT)
vor = copy.deepcopy(pl)
echt = packplan._AKTIONEN["verschieben"]


def kaputt(plan, *a, **k):
    echt(plan, *a, **k)                        # Änderung an der Kopie ist schon passiert …
    raise RuntimeError("eingeschleuster Fehler")   # … dann bricht die Aktion ab


packplan._AKTIONEN["verschieben"] = kaputt
try:
    tu(pl, TT, "verschieben", pos_id="1", stueck=10, von=pl["packstuecke"][0]["id"], nach=None)
    raise AssertionError("Fehler hätte durchkommen müssen")
except RuntimeError:
    pass
finally:
    packplan._AKTIONEN["verschieben"] = echt
assert pl == vor and bilanz_ok(pl, TT)
ok("A2.7 Ausnahme mitten in der Aktion: Plan unverändert, keine Teile verloren oder doppelt")
print("OK: Testmatrix Packplan")
