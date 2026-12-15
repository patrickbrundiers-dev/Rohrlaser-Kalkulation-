"""Prüfung 2D-Schnittweg (Patrick 15.12.2026, Plan „Jede Kontur bearbeitbar“, Paket P0):

- B1 Skizze und Abwicklung nutzen den gemessenen Eckradius der STEP (r_step) bzw. den Radius je Teil wie das 3D
  (sw.mit_radius); vorher Normradius: Enden bis 6 % und Konturlage am Umfang bis 3 mm neben der STEP
- B2 Kastenrohr mit Außenradius ≤ Wand (auch scharfkantig): Konturen auf der ebenen Wand in 2D/3D so breit wie
  gezeichnet (vorher × (B − 2r)/(B − 2·Wand), Bohrung 10 → 11,1 mm); Rechnung unverändert
- B3 Offene Profile mit Endkontur und ungleicher Randtiefe: Schnittlänge ohne Rückstrecke am freien Schenkelrand,
  gleich der Linie in der Abwicklung; Rundrohr, Kastenrohr und Flachstahl unverändert
- B6 Ausklinkung mit zu kleinem Gegenrohr: Rechnung meldet und rechnet gerade, die Abwicklung zeichnet gerade

Aufruf: python tests/test_schnittweg_2d_1512.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import math
import os
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import abwicklung as ab, optimierung as opt, schneidweg as sw, skizze as sk  # noqa: E402
from rohrlaser import skizze_widget  # noqa: E402


def ok(t):
    print("OK    ", t)


def laenge(pk, zu=False):
    p = list(pk) + ([pk[0]] if zu else [])
    return sum(math.dist(a, b) for a, b in zip(p, p[1:]))


def linie(qs, ein, kennung, L=400):
    return next(x for x in ab.linien(qs, ein, L) if x["kennung"] == kennung)


app = QApplication.instance() or QApplication([])
RE = dict(form="Rechteckrohr", a=60, b=40, wand=3)

# ------------------------------------------------------------------ B1 Eckradius der STEP in Skizze/Abwicklung
ein = dict(a={}, b={}, konturen=[dict(art=sw.BOHRUNG, d=10, anzahl=1, x=100, seite="oben", q=24)],
           r_step=4.0, r_step_profil=None)
assert sk.Querschnitt(RE).radius == 6.0                                 # Normradius 2 × Wand
w = skizze_widget.Skizze(RE, 400)
w.zeigen(ein, sw.rechnen(ein, RE, (10, 50)))
assert abs(w.qs.radius - 4.0) < 1e-9, w.qs.radius                       # wie rohr3d (sw.mit_radius)
soll = sk.Querschnitt(sw.mit_radius(RE, ein))
assert abs(ab.Mantel(w.qs).umfang - ab.Mantel(soll).umfang) < 1e-9
assert abs(ab.Mantel(w.qs).umfang - (200 - 32 + 8 * math.pi)) < 1e-9    # 2 (B + H) − 8 r + 2 π r mit r 4
erg = sw.rechnen(ein, RE, (10, 50))
ende = laenge(linie(w.qs, ein, "ende:a")["punkte"])
assert abs(ende - erg["schritte"][0]["laenge_stueck"]) < 0.01, (ende, erg["schritte"][0]["laenge_stueck"])
w.zeigen(dict(ein, r_step=None), None)                                  # ohne gemessenen Radius: Norm
assert abs(w.qs.radius - 6.0) < 1e-9
w.zeigen(dict(a={}, b={}, konturen=[]), None)
assert w.qs.radius == 6.0
w2 = skizze_widget.Skizze(RE, 400)
q0 = w2.qs
w2.zeigen(dict(a={}, b={}, konturen=[]), None)
assert w2.qs is q0                                                      # nichts geändert: derselbe Querschnitt
ok("B1 Skizze/Abwicklung mit dem Eckradius der STEP wie das 3D, Ende = Rechnung")

# ------------------------------------------------------------------ B2 Kastenrohr, Radius ≤ Wand
for r in (0.0, 1.5, 3.0, 4.5, 6.0):
    p = dict(RE, r_aussen=r)
    qs = sk.Querschnitt(p)
    for q in (0, 15):
        e2 = dict(a={}, b={}, konturen=[dict(art=sw.BOHRUNG, d=10, anzahl=1, x=100, seite="oben", q=q)])
        pk = linie(qs, e2, "kontur:0:0")["punkte"]
        breite = max(t for _, t in pk) - min(t for _, t in pk)
        assert abs(breite - 10) < 0.01, (r, q, breite)
        assert abs(laenge(pk, True) - math.pi * 10) < 0.1, (r, q, laenge(pk, True))
        assert sw.rechnen(e2, p, (10, 50))["schritte"][2]["laenge_stueck"] == math.pi * 10
# Rundrohr bleibt innen maßhaltig (außen breiter, Patrick 20.11.2026)
RR = dict(form="Rundrohr", a=42.4, wand=2)
eb = dict(a={}, b={}, konturen=[dict(art=sw.BOHRUNG, d=30, anzahl=1, x=100, seite="oben")])
assert ab.gegenprobe(sk.Querschnitt(RR), eb, 300, sw.rechnen(eb, RR, (10, 50))) == []
ok("B2 Kastenrohr mit Radius ≤ Wand: Bohrung auf der ebenen Wand 10 mm breit, Rundrohr unverändert")

# ------------------------------------------------------------------ B3 offene Profile mit Endkontur
KONTUREN = (dict(typ="S-Kurve", tiefe=15), dict(typ="Stufen", stufen=[[20, 0], [20, 10]]),
            dict(typ="Schräg", tiefe=15), dict(typ="V-Spitze", tiefe=20))
for name in ("U 80x45x6", "L 60x40x5", "UPN 100"):
    p = opt.profil_aus_name(name)
    qs = sk.Querschnitt(p)
    for k in KONTUREN:
        e3 = dict(a=dict(kontur=k), b={}, konturen=[])
        rech = sw.rechnen(e3, p, (10, 50))["schritte"][0]["laenge_stueck"]
        gerade = sw.rechnen(dict(a={}, b={}, konturen=[]), p, (10, 50))["schritte"][0]["laenge_stueck"]
        zeichnung = laenge(linie(qs, e3, "ende:a")["punkte"]) * (gerade or qs.umfang) / qs.umfang
        assert abs(rech - zeichnung) < 0.05, (name, k["typ"], rech, zeichnung)
# U 80 × 45 × 6 S-Kurve t 15: vorher 186,2 mm (mit 15 mm Rückstrecke), jetzt wie die Linie 171,7 mm
U = dict(form="U-Profil", a=80, b=45, wand=6)
s_kurve = sw.rechnen(dict(a=dict(kontur=KONTUREN[0]), b={}, konturen=[]), U, (10, 50))["schritte"][0]["laenge_stueck"]
assert abs(s_kurve - 171.71) < 0.05, s_kurve
# geschlossene Profile und Flachstahl unverändert (Ring über den ganzen Umfang)
for prof, k, soll in ((RE, KONTUREN[0], 196.225), (RR, KONTUREN[0], 138.977), (RE, KONTUREN[1], 209.699),
                      (dict(form="Flachstahl", a=50, wand=8), KONTUREN[2], 133.95)):
    w_ = sw.rechnen(dict(a=dict(kontur=k), b={}, konturen=[]), prof, (10, 50))["schritte"][0]["laenge_stueck"]
    assert abs(w_ - soll) < 0.01, (prof["form"], k["typ"], w_)
ok("B3 offene Profile: Endkontur ohne Rückstrecke am freien Rand (U S-Kurve 171,7 statt 186,2 mm), Rohre unverändert")

# ------------------------------------------------------------------ B6 zu kleines Gegenrohr
R89 = dict(form="Rundrohr", a=88.9, wand=3)
e6 = dict(a=dict(sattel=60), b={}, konturen=[])
erg6 = sw.rechnen(e6, R89, (10, 50))
assert erg6["fehler"] and erg6["schritte"][0]["text"] == "Anfangsschnitt gerade", erg6["fehler"]
li6 = linie(sk.Querschnitt(R89), e6, "ende:a")["punkte"]
assert max(d for d, _ in li6) < 1e-9, max(d for d, _ in li6)
e6b = dict(a=dict(sattel=120), b={}, konturen=[])                      # gültig: Sattel bleibt
assert abs(laenge(linie(sk.Querschnitt(R89), e6b, "ende:a")["punkte"])
           - sw.rechnen(e6b, R89, (10, 50))["schritte"][0]["laenge_stueck"]) < 0.1
ok("B6 Ausklinkung mit zu kleinem Gegenrohr: Abwicklung gerade wie die Rechnung, gültiger Sattel unverändert")
