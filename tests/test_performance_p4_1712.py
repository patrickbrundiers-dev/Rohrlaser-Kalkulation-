"""Performance-Plan P4 (17.12.2026): 3D-Gegenprobe vor dem STEP-Prüfdialog schneller, bitgleich.

Supportpaket 16.12.2026: „STEP: Gegenprobe Rohr (Prüfdialog)“ 8,3 s bei 11 Teilen, 9,0 s bei 294 Teilen. Nachgemessen
mit den Kunden-STEPs der Prüfsammlung (82 Teile): 11,3 s, davon je offenes C-Profil etwa 7 s (Ausrichten in 16 Lagen,
Suche der nächsten Strecke in 12 mm Umkreis über alle Kandidaten). Jetzt:
- step_gegenprobe._Raster.abstand/naechster gehen die Kandidaten einer Zelle nach einer unteren Schranke (Abstand des
  Zellwürfels zum Hüllquader der Strecke) durch und hören auf, sobald keine Strecke näher sein kann. Jede Strecke wird
  wie vorher gerechnet: derselbe Abstand, bei Gleichstand dieselbe Strecke (Stelle in der Kandidatenliste).
  Kunden-STEPs: alle 82 Ergebnisse und Hinweise bitgleich, 11,3 s -> 5,7 s.
- offene Profile zählen beim Verteilen auf Hilfsprozesse 4-fach (parallel.OFFEN_GEWICHT): 3 offene Profile werden
  schon verteilt, vorher erst ab 12 Teilen. Dieselbe Rechnung auf den Hilfsprozessen.

Geprüft: abstand == abstand_voll und naechster == naechster_voll (repr) für zufällige Strecken mit Gleichständen
(doppelte und aneinanderhängende Strecken, Punkte genau auf Ecken), letzte bleibt eine gültige obere Schranke
(schranke >= abstand), Gewichtung beim Verteilen.

Aufruf: python tests/test_performance_p4_1712.py
"""
import random
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import parallel, step, step_gegenprobe as sg  # noqa: E402


def ok(text):
    print("OK    ", text)


rnd = random.Random(1712)
faelle = 0
for runde in range(6):
    weite = (3.0, 12.0, 3.25)[runde % 3]
    pkt = [(rnd.uniform(-40, 40), rnd.uniform(-40, 40), rnd.uniform(0, 200)) for _ in range(60)]
    strecken = [(pkt[i], pkt[i + 1]) for i in range(len(pkt) - 1)]           # Zug: Ecken gehören zwei Strecken
    strecken += [strecken[i] for i in range(0, len(strecken), 7)]            # doppelte Strecken: Gleichstand
    strecken += [((0.0, 0.0, z), (0.0, 0.0, z + 300.0)) for z in (0.0, 5.0)]  # lange Strecken (Achse)
    raster_a, raster_b = sg._Raster(strecken, weite), sg._Raster(strecken, weite)
    proben = [(rnd.uniform(-45, 45), rnd.uniform(-45, 45), rnd.uniform(-5, 205)) for _ in range(1500)]
    proben += pkt                                                             # genau auf den Ecken
    proben += [tuple(a[j] + 0.5 * (b[j] - a[j]) for j in range(3)) for a, b in strecken[:20]]
    for p in proben:
        neu, alt = raster_a.abstand(p), raster_b.abstand_voll(p)
        assert repr(neu) == repr(alt), (p, neu, alt)
        s = raster_a.schranke(p)
        assert s is None or s >= neu - 1e-12, (p, s, neu)
        n_neu, n_alt = raster_a.naechster(p), raster_b.naechster_voll(p)
        assert repr(n_neu) == repr(n_alt), (p, n_neu, n_alt)
        assert raster_a.letzte == raster_b.letzte or n_neu is None, (p, raster_a.letzte, raster_b.letzte)
        faelle += 1
ok(f"_Raster.abstand/naechster bitgleich zur Suche über alle Kandidaten: {faelle} Punkte, Gleichstände, Ecken")

# _weitester und _mittel mit beiden Wegen: derselbe Wert und dieselbe Stelle
a = [((rnd.uniform(-30, 30), rnd.uniform(-30, 30), z), (rnd.uniform(-30, 30), rnd.uniform(-30, 30), z + 40))
     for z in range(0, 200, 40)]
b = [((p[0] + 0.7, p[1], p[2]), (q[0], q[1] - 0.4, q[2])) for p, q in a]
neu = sg._weitester(a, b, [], 3.0, 0.2), sg._mittel(a, sg._Raster(b, 12.0), 12.0)
alt_abstand = sg._Raster.abstand
sg._Raster.abstand = sg._Raster.abstand_voll
try:
    alt = sg._weitester(a, b, [], 3.0, 0.2), sg._mittel(a, sg._Raster(b, 12.0), 12.0)
finally:
    sg._Raster.abstand = alt_abstand
assert repr(neu) == repr(alt), (neu, alt)
ok(f"_weitester/_mittel gleich: {neu[0][0]:.4f} mm bei {neu[0][1]}, Mittel {neu[1]:.4f} mm")

# Gewichtung beim Verteilen: drei offene Profile werden verteilt, drei Rohre nicht
gesehen = []


def gegenproben(auftraege, gewicht=None):
    gesehen.append((len(auftraege), gewicht))
    return {}


alt_gp = parallel.gegenproben
parallel.gegenproben = gegenproben
try:
    def teil(form):
        return dict(profilform=form, _netz=[1], laenge=100, abm_a=40, abm_b=20, wand=2)
    step._gegenproben_verteilt([teil("C-Profil") for _ in range(3)], {}, False)
    step._gegenproben_verteilt([teil("Quadratrohr") for _ in range(3)], {}, False)
    step._gegenproben_verteilt([teil("Quadratrohr") for _ in range(12)], {}, False)
finally:
    parallel.gegenproben = alt_gp
assert gesehen == [(3, 3 * parallel.OFFEN_GEWICHT), (12, 12)], gesehen
assert parallel.gegenproben([(None, {}, False)], gewicht=100) == {}     # ein Auftrag: nie verteilen
ok("offene Profile zählen beim Verteilen 4-fach, drei Rohre rechnet der Dialog selbst")
print("Alle Prüfungen bestanden.")
