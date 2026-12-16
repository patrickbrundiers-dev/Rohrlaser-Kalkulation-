"""Performance-Plan P1 (16.12.2026): Kontrolle der Endkonturen beim Optimieren schneller, bitgleich.

Rechenprobe 2026-00241 (78 Positionen, 2860 Teile, Supportpaket 16.12.2026): Optimieren kalt 49 s, davon 26,5 s
„Optimieren: Kontrolle“ = endkontur.kleinster_abstand (Gegenprobe über alle Zellpaare, n² Querabstände je Paar). Jetzt
je Geometrie einmal die Zellen nach Querabstand sortiert und die Zeile abgebrochen, sobald der Querabstand den bisher
kleinsten Abstand nicht mehr unterbieten kann: 342 von 342 Prüfungen der Probe bitgleich, 26,5 s -> 1,1 s.

Geprüft:
- kleinster_abstand == kleinster_abstand_voll (alte Schleife über alle Zellpaare) als repr, für V/U/Bogen-Konturen auf
  Quadrat-, Rechteck- und Rundrohr, alle zulässigen Drehungen, Längsabstände von tiefer Durchdringung bis weit
  auseinander (auch genau an der berechneten Trennung),
- quer_sortiert enthält je Zeile jede Zelle genau einmal, aufsteigend, mit den Werten von lateral,
- Optimieren + pruefe auf einer Konturgruppe: gleiche Folgen wie vorher (Kontrolle ändert nichts am Ergebnis).
- tempo.start_schritte zieht die Wartezeit auf Eingaben je Schritt ab (Messung 16.12.: Anmeldung 22,6 s mit Warten).

Aufruf: python tests/test_performance_p1_1612.py
"""
import random
import sys
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import endkontur as ek, optimierung as opt, schneidweg as sw, skizze as sk, tempo  # noqa: E402

QR60 = dict(form="Quadratrohr", a=60, b=60, wand=3)
RE80 = dict(form="Rechteckrohr", a=80, b=40, wand=3)
RR60 = dict(form="Rundrohr", a=60.3, wand=3)
V_K = dict(typ=ek.V_KERBE, tiefe=25, breite=40)
V_S = dict(typ=ek.V_SPITZE, tiefe=25)
U_K = dict(typ=ek.U_KERBE, tiefe=20, breite=30)
U_Z = dict(typ=ek.U_ZUNGE, tiefe=20, breite=30)
B_X = dict(typ=ek.BOGEN_VEX, tiefe=10)
B_K = dict(typ=ek.BOGEN_KAV, tiefe=10)


def ok(text):
    print("OK    ", text)


def verlauf(qs, gk, kontur):
    return ek.profil_schluessel(ek.ende_verlauf_zellen(qs, gk, {"kontur": kontur}))


rnd = random.Random(1612)
paare = 0
for profil, a, b in ((QR60, V_K, V_S), (QR60, U_K, U_Z), (RE80, V_K, V_S), (RR60, B_K, B_X), (RR60, V_K, V_S),
                     (QR60, V_S, V_S)):
    qs = sk.Querschnitt(sw.mit_radius(profil, {}))
    gk = ek.geo_schluessel(qs)
    g = ek.geo(gk)
    zeilen = g.quer_sortiert()
    for i in (0, 1, g.n // 3, g.n - 1):
        quer, zellen = zeilen[i]
        assert sorted(zellen) == list(range(g.n)), "jede Zelle genau einmal"
        assert list(quer) == sorted(quer) and all(q == g.lateral(i, j) for q, j in zip(quer, zellen))
    ka, kb = verlauf(qs, gk, a), verlauf(qs, gk, b)
    for r1 in g.verschiebung:
        for r2 in g.verschiebung:
            x0 = ek.trennung(gk, 3.0, kb, r1, ka, r2)
            xs = [x0, x0 - 0.5, x0 + 0.5, x0 - 3, x0 - 30, x0 + 40, -60.0, 0.0] + [x0 + rnd.uniform(-20, 20)
                                                                                   for _ in range(3)]
            for x in xs:
                ek._TRENN.pop(("abstand", gk, kb, r1 % 360, ka, r2 % 360, round(x, 6)), None)
                neu = ek.kleinster_abstand(gk, kb, r1, ka, r2, x)
                alt = ek.kleinster_abstand_voll(gk, kb, r1, ka, r2, x)
                assert repr(neu) == repr(alt), (profil["form"], a["typ"], r1, r2, x, neu, alt)
                paare += 1
ok(f"kleinster_abstand bitgleich zur vollen Schleife: {paare} Fälle (Durchdringung bis weit auseinander, alle "
   "Drehungen)")

# Speicher: sortierte Tabellen nur für die letzten QUER_SORTIERT_MAX Geometrien (Codex-Befund zu PR 934)
for a_ in (40, 50, 70, 90, 100, 110):
    g_ = ek.geo(ek.geo_schluessel(sk.Querschnitt(sw.mit_radius(dict(form="Quadratrohr", a=a_, b=a_, wand=3), {}))))
    g_.quer_sortiert()
assert len(ek._QUER_SORTIERT) <= ek.QUER_SORTIERT_MAX, len(ek._QUER_SORTIERT)
assert ek._QUER_SORTIERT[id(g_)][0] is g_
ok(f"sortierte Querabstände nur für die letzten {ek.QUER_SORTIERT_MAX} Geometrien gemerkt")

# Tempo: dieselbe Prüfung, volle Schleife gegen sortiert mit Abbruch (nur Hinweis, keine Zeitgrenze)
qs = sk.Querschnitt(sw.mit_radius(QR60, {}))
gk = ek.geo_schluessel(qs)
ka, kb = verlauf(qs, gk, V_K), verlauf(qs, gk, V_S)
x = ek.trennung(gk, 3.0, kb, 0, ka, 0)
t = time.perf_counter()
ek.kleinster_abstand_voll(gk, kb, 0, ka, 0, x)
t_alt = time.perf_counter() - t
ek._TRENN.clear()
ek.geo(gk).quer_sortiert()                  # Tabelle steht (einmal je Geometrie), gemessen wird die Prüfung
t = time.perf_counter()
ek.kleinster_abstand(gk, kb, 0, ka, 0, x)
t_neu = time.perf_counter() - t
ok(f"eine Prüfung QR 60: voll {t_alt * 1000:.0f} ms, sortiert {t_neu * 1000:.1f} ms")

# Optimieren mit Kontrolle: Konturgruppe wie in test_endkontur, Ergebnis wie vorher und pruefe ohne Befund
g = opt.Gruppe(profil="P", werkstoff="S235", stange=6000, endbeschnitt=10, greiferrest=142, kerf=0.2, abstand=2.5)
g.kontur_geo, g.kontur_zugabe = gk, 0.5
g.teile = [opt.Teil(zeile=13, pos=10, artikel="K", nr=i + 1, laenge=450, a_gerade=False, b_gerade=False,
                    a_schnitt=300, b_schnitt=300, a_kontur=ka, b_kontur=kb, drehung=opt.FREI) for i in range(26)]
folgen = opt.optimiere(g)
opt.pruefe([g], [folgen])
assert len(folgen) == 2, len(folgen)
ok("26 Teile V-Kerbe/V-Spitze: 2 Stangen, Kontrolle ohne Befund")

# Startschritte ohne Wartezeit auf Eingaben
warten = [False]
tempo.start_warten = tempo.Warten(aktiv=lambda: warten[0])
try:
    tempo.start_marke("Laden", neu=True)
    time.sleep(0.15)
    tempo.start_warten.takt()
    tempo.start_marke("Anmeldung")
    warten[0] = True
    time.sleep(0.4)
    tempo.start_warten.takt()
    warten[0] = False
    time.sleep(0.12)
    tempo.start_warten.takt()
    schritte = dict(tempo.start_schritte())
finally:
    tempo.start_warten = None
assert 0.1 <= schritte["Anmeldung"] < 0.3 and schritte["Laden"] >= 0.14, schritte
ok(f"Startschritte ohne Warten auf Eingaben: {schritte}")
print("Alle Prüfungen bestanden.")
