"""Varianten-Matrix Editor-3D (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Phase 3, Paket J1).

Prüft mit werkzeuge/varianten_matrix.py einen festen Auszug der Matrix (jeder 4. Wandfall, alle Enden und offenen
Profile U, C, L, T, I/H): Netz dicht, Lochwand gerade, Lochwand-Fläche, Lage, Schnittlänge, Flächenbilanz, Stirnfläche bei
Gehrung in 3D. Die ganze Matrix (über 1.100 Fälle) läuft mit dem Werkzeug vor jedem Sammel-Update.

Außerdem: die Regeln selbst schlagen an (schräge Lochwand, verschobenes Loch, offenes Netz), damit ein grüner Lauf
nicht von einer stummen Prüfung kommt.

Aufruf: python tests/test_varianten_matrix.py
"""
import sys
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
import varianten_matrix as vm  # noqa: E402

fehler = 0
BEKANNT = {}      # Fall -> erwartete Regel (bekannte Lücke); seit 0.9.750 keine (offene Profile ausgeschnitten)


def pruefe(bed, text):
    global fehler
    if not bed:
        fehler += 1
        print("FEHLER:", text)


t0 = time.time()
alle = vm.faelle()
pruefe(len(alle) > 1000, f"Matrix hat nur {len(alle)} Fälle")
wand = [f for f in alle if f["gruppe"] in ("kasten", "rund")]
rand = [f for f in alle if f["gruppe"] == "rand"]          # Ausklinkung/Schlitz am Ende (Paket 3.4, 24.12.2026)
pruefe(len(rand) >= 100 and {f["kontur"] for f in rand} == {"Ausklinkung", "Ausklinkung R", "Schlitz Ende"},
       f"Konturen am Ende: {len(rand)}")
auszug = wand[::4] + rand[::2] + [f for f in alle if f["gruppe"] in ("ende", "offen")]
radien = {f["profil"].get("r_aussen") for f in auszug if f["gruppe"] == "kasten" and f["name"] == "QR 40x2"}
pruefe(radien == {0.0, 1.0, 2.0, 4.0, 6.0}, f"Eckradien im Auszug: {sorted(radien)}")
offen = [f for f in auszug if f["gruppe"] == "offen"]
pruefe(len(offen) >= 150 and {f["profil"]["form"] for f in offen} >= {"U-Profil", "L-Profil", "T-Profil"},
       f"offene Profile im Auszug: {len(offen)}")
for e in vm.lauf(auszug):
    regeln = {b.split(" ")[0] for b in e["befunde"]}
    erwartet = {BEKANNT[e["id"]]} if e["id"] in BEKANNT else set()
    pruefe(regeln == erwartet, f"{e['id']}: {'; '.join(e['befunde']) or 'kein Befund'}"
                               f"{' (erwartet ' + ', '.join(erwartet) + ')' if erwartet else ''}")
print(f"{len(auszug)} Fälle in {time.time() - t0:.1f} s")

# Die Regeln schlagen an: Netz eines Falls nachträglich verfälscht
fall = next(f for f in alle if f["id"] == "QR 40x2 r0 Bohrung oben q12.5")
roh = vm._netz(fall["profil"], [fall["eingabe"]])
echt = vm._netz


def verfaelscht(aendern):
    n = vm.rohr3d._kopie(roh)
    aendern(n)
    vm._netz = lambda *a, **k: n
    try:
        return {b.split(" ")[0] for b in vm.pruefen(fall)["befunde"]}
    finally:
        vm._netz = echt


def innen_schieben(n):
    """Lochrand innen 0,8 mm quer verschieben (wie die schräge Bohrung am Alurohr)."""
    p = n["p"]
    for i in range(0, len(p), 3):
        if abs(p[i + 1] - 18.0) < 1e-6 and 110 < p[i + 2] < 130 and abs(p[i] + 12.5) < 6:
            p[i] += 0.8


def loch_schieben(n):
    p = n["p"]
    for i in range(0, len(p), 3):
        if 110 < p[i + 2] < 130 and abs(p[i] + 12.5) < 6 and p[i + 1] > 17:
            p[i + 2] += 0.5


def dreieck_weg(n):
    n["t"]["A"] = n["t"]["A"][3:]


pruefe(not vm.pruefen(fall)["befunde"], f"Ausgangsfall hat Befunde: {vm.pruefen(fall)['befunde']}")
pruefe("I2" in verfaelscht(innen_schieben), "schräge Lochwand nicht erkannt")
pruefe("I4" in verfaelscht(loch_schieben), "verschobenes Loch nicht erkannt")
pruefe("I1" in verfaelscht(dreieck_weg), "offenes Netz nicht erkannt")


def dreieck_weg_achse(achse):
    """Erstes Dreieck der Außenhaut (Z: Stirnfläche Ende A) entfernen, dessen Normale längs achse (0 X, 1 Y, 2 Z) zeigt: die Lücke ist dann
    quer zu den beiden anderen Achsen (Codex-Befund 16.12.2026: eine feste Verschiebung sah das nicht immer)."""
    def weg(n):
        art = "EA" if achse == 2 else "A"         # Normale längs der Achse hat nur die Stirnfläche
        p, t = n["p"], n["t"][art]
        for i in range(0, len(t), 3):
            a, b, c = ([p[3 * t[i + k] + j] for j in range(3)] for k in range(3))
            u, v = [b[j] - a[j] for j in range(3)], [c[j] - a[j] for j in range(3)]
            nn = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            lg = sum(x * x for x in nn) ** 0.5
            if lg > 1e-9 and abs(nn[achse]) / lg > 0.99:
                n["t"][art] = t[:i] + t[i + 3:]
                return
        raise AssertionError(f"kein Dreieck mit Normale längs Achse {achse}")
    return weg


for achse in (0, 1, 2):
    pruefe("I1" in verfaelscht(dreieck_weg_achse(achse)), f"offenes Netz (Lücke quer zu Achse {achse}) nicht erkannt")

# Bericht
text = vm.bericht([dict(id="x", befunde=["I2 Lochwand schräg"]), dict(id="y", befunde=[])], 1.0)
pruefe("2 Fälle" in text and "| I2 | 1 | x |" in text, "Bericht unvollständig")

print("OK" if not fehler else f"{fehler} Fehler")
sys.exit(1 if fehler else 0)
