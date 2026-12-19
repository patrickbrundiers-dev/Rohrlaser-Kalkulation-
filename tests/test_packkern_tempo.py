"""Test: Packkern schneller, Ergebnis bitgleich (C-2026-004 P5, Freigabe Patrick 05.12.2026).

1. Fingerabdruck: 120 feste synthetische Fälle (alle Ladungsträger, Mischen, Drehen, max. Artikel, Verschachteln) ergeben
   genau dieselben Packergebnisse wie vor der Beschleunigung (tests/daten/packkern_fingerabdruck.txt, erzeugt mit
   werkzeuge/packkern_fingerabdruck.py vor P5). Ändert sich eine Packregel mit Patricks Freigabe, wird die Datei mit
   dem Werkzeug neu erzeugt und die Änderung im PR genannt.
2. Tempo: eine Aktion im Packplan-Editor (40 Positionen, 1.000 Teile) bleibt im Mittel unter der Grenze.
Nur synthetische Daten.
"""
import io
import os
import statistics
import sys
import time
from contextlib import redirect_stdout
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))

import packkern_fingerabdruck  # noqa: E402
from rohrlaser import packplan, paletten  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ 1. bitgleich
soll = (HIER / "daten" / "packkern_fingerabdruck.txt").read_text(encoding="utf-8").splitlines()
puffer = io.StringIO()
t0 = time.perf_counter()
with redirect_stdout(puffer):
    packkern_fingerabdruck.main(len(soll))
ist = puffer.getvalue().splitlines()
abweichend = [i for i, (a, b) in enumerate(zip(soll, ist)) if a != b]
assert len(ist) == len(soll) and not abweichend, f"Packkern nicht bitgleich, Fälle {abweichend[:10]}"
ok(f"Fingerabdruck: {len(soll)} Fälle bitgleich zum Stand vor P5 ({time.perf_counter() - t0:.1f} s)")

# ------------------------------------------------------------------ 2. Tempo im Editor
EUR = packkern_fingerabdruck.EUR
LHT = [EUR, packkern_fingerabdruck.GB, packkern_fingerabdruck.LG]
K3 = {"palette_packkern": "ja"}
P = [dict(id=i + 1, pos=(i + 1) * 10, artikel=f"A{i + 1}", stueck=25, laenge=900) for i in range(40)]
W = [dict(gewicht=1.5, profil_abm=("Quadratrohr", 30, 30, 2), grundwerkstoff="Stahl") for _ in P]
plan = packplan.aus_packliste(paletten.packen(P, W, LHT, "EUR", None, K3), P, W, K3, LHT)
zeiten = []
for k in range(12):
    ps = plan["packstuecke"][k % len(plan["packstuecke"])]
    x = ps["inhalt"][0]
    t0 = time.perf_counter()
    try:
        plan = packplan.ausfuehren(plan, "verschieben", (P, W), LHT, K3, wer="test", pos_id=x["pos_id"], stueck=1,
                                   von=ps["id"], nach=None)
    except packplan.PlanFehler:
        pass
    zeiten.append(time.perf_counter() - t0)
mitte = statistics.median(zeiten) * 1000
# Ziel am Arbeitsplatz < 50 ms; die Grenze hier ist großzügig, weil Testrechner (CI) langsamer und unruhiger sind
assert unter(mitte, 250), f"Aktion im Packplan-Editor zu langsam: {mitte:.0f} ms"
ok(f"Packplan-Editor: Aktion bei 40 Positionen / 1.000 Teilen im Mittel {mitte:.0f} ms (max {max(zeiten) * 1000:.0f} ms)")
print("OK: Packkern schneller, bitgleich (C-2026-004 P5)")
