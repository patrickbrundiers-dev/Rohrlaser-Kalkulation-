"""C-2026-008 Paket 6a (C8-06): Profil der Nummernvergabe (nur Messung, keine Änderung).

Füllt eine Wegwerf-PostgreSQL mit N Angeboten (wie werkzeuge/last_messung.py) und misst einzeln, was ein neues
Angebot im lokalen Betrieb (ohne Server, ohne gemeinsamen Ordner) unter der Zeilensperre kostet: hoechster_lokal
(liest alle Nummern), neue_nummer, angebot_neu gesamt; dazu cProfile von 50 × angebot_neu. Unter der globalen Sperre
laufen alle Anlagen nacheinander: Wartezeit ≈ Anzahl Wartende × Dauer im gesperrten Abschnitt.

Aufruf (nicht als root, mit PostgreSQL): python werkzeuge/mit_pg.py python3 <diese Datei> [N=10000]
"""
import cProfile
import io
import pstats
import statistics
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
sys.path[:0] = [str(REPO / "programm"), str(REPO / "tests"), str(REPO / "werkzeuge")]
import beispiel_angebot  # noqa: E402
import programm_messung  # noqa: E402
from rohrlaser import datenspeicher, nummern  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
t = time.perf_counter()
programm_messung.fuellen(db, N)
db.con.commit()
print(f"{N} Angebote in {time.perf_counter() - t:.0f} s angelegt")


def ms(f, n=30):
    z = []
    for _ in range(n):
        t = time.perf_counter()
        f()
        z.append((time.perf_counter() - t) * 1000)
    return f"Median {statistics.median(z):7.2f} ms, max {max(z):7.2f} ms"


kopf = {k: v for k, v in beispiel_angebot.KOPF.items() if k != "nummer"}
print("hoechster_lokal:                       ", ms(lambda: nummern.hoechster_lokal(db)))
print("SELECT nummer FROM angebote (nur lesen):", ms(lambda: db.con.execute("SELECT nummer FROM angebote").fetchall()))
print("neue_nummer:                           ", ms(lambda: nummern.neue_nummer(db)))
print("angebot_neu gesamt:                    ", ms(lambda: (db.angebot_neu(dict(kopf)), db.con.commit())))
pr = cProfile.Profile()
pr.enable()
for _ in range(50):
    db.angebot_neu(dict(kopf))
    db.con.commit()
pr.disable()
s = io.StringIO()
pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(18)
print(s.getvalue())
db.schliessen()
datenspeicher.alle_stoppen()
