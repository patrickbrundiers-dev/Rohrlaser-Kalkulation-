"""Wenden im Nesting (Auftrag STEP-Import und Abwicklung, Patrick 29.11.2026 „Freigeben wie empfohlen“).

Das Nesting darf wendbare Teile mit Ende B vorn auf die Stange legen (Einstellung nesting_wenden, Vorgabe ja; Position
„Wenden erlaubt: nein“ sperrt). Bewertung je Stange nach Auftrag 7.3: zulässig, komplexe Abschnittsschnitte vermeiden,
wenig Umlegen, Material, bei Gleichstand die Lage aus der STEP.

W1 Gerade Enden: schräg-gerade-Teile paarweise gewendet teilen sich den geraden Schnitt (weniger Verbrauch).
W2 Gehrungen: gewendet legen sie sich ineinander (weniger Verbrauch), Kontrolle pruefe bestanden.
W3 Komplexer Abschnittsschnitt (Ende B komplex): das Teil wird gewendet, sein komplexes Ende kommt nach vorn.
W4 Ohne Freigabe bzw. Gruppe ohne Wenden: kein Teil gewendet, Ergebnis wie bisher.
W5 Gewendetes Teil: zweimal gewendet = dasselbe Objekt, Merker liefert dieselbe Lage.
W6 Kein komplexes Ende als Abschnittsschnitt nur für Material (Gewicht komplex_strafe).
W7 Angebot: Schnittplan „gewendet (Ende B vorn)“, Bewertung mit Ersparnis, Schalter und Position „Wenden nein“.
W8 Über 40 Teile je Stange (Algorithmus 2.0 Paket 4): Teile mit komplexem Ende B bekommen weiter den Einzelvergleich;
   Kennzahlen gewendet / komplex_hinten.

Aufruf: python tests/test_nesting_wenden.py
"""
import json
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rohrlaser import optimierung as o  # noqa: E402


def ok(text):
    print("OK    ", text)


def gruppe(wenden=True, **kw):
    return o.Gruppe("QR40", "S235", 6000, 10, 100, 2, 5, wenden=wenden, **kw)


def summe(g, folgen):
    return round(sum(o.verbrauch(g, f) for f in folgen), 3)


def gewendet(folgen):
    return sum(1 for f in folgen for t, _ in f if t.gewendet)


# ------------------------------------------------------------------ W1
def schraeg_gerade(n, w=True, **kw):
    return o.Teil(1, 10, "SG", n, 700, False, True, 150, 150, wendbar=w, **kw)


g0 = gruppe(False)
g0.teile = [schraeg_gerade(i, False) for i in range(1, 9)]
ohne = o.optimiere(g0)
g1 = gruppe()
g1.teile = [schraeg_gerade(i) for i in range(1, 9)]
mit = o.optimiere(g1)
o.pruefe([g1], [mit])
assert gewendet(ohne) == 0 and gewendet(mit) == 4, (gewendet(ohne), gewendet(mit))
assert sum(o.gemeinsame_schnitte(f) for f in mit) > sum(o.gemeinsame_schnitte(f) for f in ohne)
assert summe(g1, mit) < summe(g0, ohne) - 1, (summe(g1, mit), summe(g0, ohne))
ok(f"W1 gerade Enden: 4 von 8 gewendet, Verbrauch {summe(g0, ohne)} → {summe(g1, mit)} mm (gemeinsame Schnitte)")

# ------------------------------------------------------------------ W2
def gehrung(n, w=True):
    return o.Teil(2, 20, "G", n, 700, False, True, 150, 150, a_gehrung=(30, 0), wendbar=w)


g0 = gruppe(False, querschnitt=("Kasten", 40, 40))
g0.teile = [gehrung(i, False) for i in range(1, 9)]
ohne = o.optimiere(g0)
g1 = gruppe(querschnitt=("Kasten", 40, 40))
g1.teile = [gehrung(i) for i in range(1, 9)]
mit = o.optimiere(g1)
o.pruefe([g1], [mit])
assert gewendet(mit) == 4 and summe(g1, mit) < summe(g0, ohne) - 50, (summe(g1, mit), summe(g0, ohne))
for t, _ in mit[0]:
    if t.gewendet:
        assert t.a_gerade and not t.b_gerade and t.b_gehrung == (30, 0.0), t
ok(f"W2 Gehrungen ineinander: Verbrauch {summe(g0, ohne)} → {summe(g1, mit)} mm, Prüfung bestanden")

# ------------------------------------------------------------------ W3
komplex = o.Teil(3, 30, "K", 1, 900, True, False, 150, 260, wendbar=True, b_komplex=True)
g = gruppe()
g.teile = [komplex, o.Teil(3, 31, "N", 1, 900, True, True, 150, 150)]
f = o.optimiere(g)
t_k = next(t for s in f for t, _ in s if t.artikel == "K")
assert t_k.gewendet and t_k.a_komplex and not t_k.b_komplex and not t_k.a_gerade, t_k
g_aus = gruppe(False)
g_aus.teile = [replace(komplex, wendbar=False), g.teile[1]]
assert gewendet(o.optimiere(g_aus)) == 0
ok("W3 komplexes Ende B wird gewendet: der komplexe Schnitt ist der Anschnitt, Ende B gerade")

# ------------------------------------------------------------------ W4
g_a = gruppe(False)
g_a.teile = [schraeg_gerade(i, False) for i in range(1, 9)]
g_b = gruppe(True)
g_b.teile = [schraeg_gerade(i, False) for i in range(1, 9)]
g_c = o.Gruppe("QR40", "S235", 6000, 10, 100, 2, 5)
g_c.teile = [schraeg_gerade(i, True) for i in range(1, 9)]
fa, fb, fc = o.optimiere(g_a), o.optimiere(g_b), o.optimiere(g_c)
assert gewendet(fa) == gewendet(fb) == gewendet(fc) == 0
assert [[(t.nr, r) for t, r in f] for f in fa] == [[(t.nr, r) for t, r in f] for f in fb] == \
    [[(t.nr, r) for t, r in f] for f in fc]
assert o.schluessel(g_c) == o.schluessel(replace(g_c, teile=[replace(t, wendbar=False) for t in g_c.teile]))
ok("W4 ohne Freigabe oder ohne Wenden in der Gruppe: nichts gewendet, Ergebnis und Schlüssel wie bisher")

# ------------------------------------------------------------------ W5
t = schraeg_gerade(1)
w = o.gewendet_teil(t)
assert o.gewendet_teil(w) is t and o.urbild(w) is t and w.gewendet and not t.gewendet
g1 = gruppe()
g1.teile = [schraeg_gerade(i) for i in range(1, 9)]
erst = o.optimiere(g1)
nochmal = o.optimiere(g1)        # aus dem Merker (Teilnummern + Lage)
assert [[(t.nr, t.gewendet, r) for t, r in f] for f in erst] == [[(t.nr, t.gewendet, r) for t, r in f] for f in nochmal]
assert all(o.urbild(t) in g1.teile for f in nochmal for t, _ in f)
nummern = o.folgen_nummern(g1, erst)
assert sum(len(x) == 3 for f in nummern for x in f) == gewendet(erst)
ok("W5 gewendet zweimal = Original, Merker und Hilfsprozesse geben die Lage mit (Teilnummer, Drehung, gewendet)")

# ------------------------------------------------------------------ W6
def komplex_vorn(n):       # komplexes Ende schon an Ende A: Wenden würde es zum Abschnittsschnitt machen
    return o.Teil(6, 60, "KV", n, 700, False, True, 150, 150, wendbar=True, a_komplex=True)


g = gruppe()
g.teile = [komplex_vorn(i) for i in range(1, 9)]
assert gewendet(o.optimiere(g)) == 0
g = gruppe(komplex_strafe=0.0)
g.teile = [komplex_vorn(i) for i in range(1, 9)]
assert gewendet(o.optimiere(g)) > 0
ok("W6 komplexes Ende wird nie Abschnittsschnitt nur für Material (Gewicht 500 mm; mit Gewicht 0 schon)")

# ------------------------------------------------------------------ W8
def komplex_hinten(n):     # 80 kurze Teile, komplexes Ende B, Ende A gerade: zwei Stangen mit je über 40 Teilen
    return o.Teil(8, 80, "KH", n, 130, True, False, 50, 50, wendbar=True, b_komplex=True)


def strafe(g, folgen):
    return round(sum(o.wende_kosten(g, f)[1] for f in folgen), 3)


g8 = o.Gruppe("QR40", "S235", 6000, 10, 100, 2, 5, querschnitt=("Kasten", 40, 40), wenden=True)
g8.teile = [komplex_hinten(i) for i in range(80)]
mit = o.optimiere(g8)
o.pruefe([g8], [mit])
assert max(len(f) for f in mit) > o.WENDEN_MAX_TEILE, [len(f) for f in mit]
hinten = sum(1 for f in mit for t, _ in f if t.b_komplex)
try:        # Vergleich: wie vor Paket 4 (über 40 Teilen kein Einzelvergleich)
    o.WENDEN_KOMPLEX_IMMER = False
    o.merker_leeren()
    o._ANORDNUNG.clear()
    g8b = replace(g8, teile=[komplex_hinten(i) for i in range(80)])
    vorher = o.optimiere(g8b)
    hinten_vorher = sum(1 for f in vorher for t, _ in f if t.b_komplex)
finally:
    o.WENDEN_KOMPLEX_IMMER = True
    o.merker_leeren()
    o._ANORDNUNG.clear()
assert len(mit) == len(vorher) and hinten < hinten_vorher and strafe(g8, mit) < strafe(g8b, vorher), \
    (hinten, hinten_vorher, strafe(g8, mit), strafe(g8b, vorher))
from rohrlaser import nesting as ne  # noqa: E402
k = ne.kennzahlen(g8, [(6000, f, "") for f in mit], [], [ne.Laenge(6000, 50.0)])
assert k["gewendet"] == gewendet(mit) and k["komplex_hinten"] == hinten, (k["gewendet"], k["komplex_hinten"])
ok(f"W8 über 40 Teile je Stange: komplexes Ende hinten {hinten_vorher} → {hinten} Teile, gleiche Stangenzahl "
   f"{len(mit)}; Kennzahlen gewendet {k['gewendet']}, komplex hinten {k['komplex_hinten']}")

# ------------------------------------------------------------------ W7
from rohrlaser import rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "w.db")
a = db.angebot_neu(dict(kunde="Test", kundennr="4711", maschine="T11"))
GEHRUNG = json.dumps(dict(winkel=45, richtung=90))
db.position_neu(a, dict(pos=10, artikel="G1", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=730,
                        stueck=16, schneidweg=320, einstiche=2, a_gerade="nein", a_ende=GEHRUNG))
kopf, pos = db.angebot(a), db.positionen(a)
k, tab, ein = db.kontext(), db.tabellen(), db.einstellungen()


def rechnen_mit(positionen, einst):
    o.merker_leeren()
    erg = rechnen.optimieren(kopf, positionen, k, tab, einst)
    teile = [t for s in erg["stangen"] for t in s["teile"]]
    return erg, teile


erg, teile = rechnen_mit(pos, ein)
n_gew = sum(1 for t in teile if t.get("gewendet"))
assert n_gew > 0 and all(t["lage"].startswith("gewendet (Ende B vorn)") for t in teile if t.get("gewendet"))
aw = erg["auswertung"][0]
assert aw["gewendet"] == n_gew and "gewendet" in aw["bewertung"], aw["bewertung"]
_, aus = rechnen_mit(pos, dict(ein, nesting_wenden="nein"))
_, gesperrt = rechnen_mit([dict(pos[0], wenden="nein")], ein)
assert not any(t.get("gewendet") for t in aus + gesperrt)
ok(f"W7 Angebot: {n_gew} von 16 Teilen gewendet im Schnittplan, Bewertung „{aw['bewertung'].split('; ')[-1]}“; "
   "Schalter aus bzw. Position „Wenden nein“: keins")
print("ALLE OK")
