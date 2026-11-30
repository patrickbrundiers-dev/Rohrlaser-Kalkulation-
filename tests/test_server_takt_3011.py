"""Server-Dienst meldet sich auch während langer Aufträge (Patrick 30.11.2026, Foto Serververwaltung).

Beim Server-Update von 0.9.577 auf 0.9.593 stand „Server aktualisieren“ bei „79 Pakete laden … 0 %“ und die
Serververwaltung meldete „Der Server-Dienst antwortet seit 5 min nicht“: Lebenszeichen und Anmeldeschutz
(Rechner.nebenbei) liefen nur zwischen zwei Aufträgen, und das Laden meldete keinen Fortschritt.

Aufruf: python tests/test_server_takt_3011.py
"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "programm"))

from rohrlaser import server_fernupdate as fu, server_rechnen as sr  # noqa: E402


def ok(text):
    print("OK     " + text)


# ---------------------------------------------------------------- nebenbei im eigenen Takt
class Langsam(sr.Rechner):
    """einmal() rechnet 1,2 s an einem Auftrag (wie Pakete laden), ohne Datenbank."""
    def __init__(self, **kw):
        super().__init__(lambda: None, Path("."), ["x"], "0.9.0", ausgabe=lambda *_: None, **kw)
        self.runden = 0

    def einmal(self):
        self.runden += 1
        time.sleep(1.2)
        return 0

    def abmelden(self):
        pass


alt_takt = sr.NEBENBEI_TAKT_S
sr.NEBENBEI_TAKT_S = 0.1
try:
    aufrufe = []
    r = Langsam(nebenbei=lambda: aufrufe.append(time.monotonic()))
    stop = threading.Event()
    t = threading.Thread(target=r.laufen, args=(stop,), daemon=True)
    t.start()
    time.sleep(1.0)                 # der erste Auftrag läuft noch
    assert r.runden == 1 and len(aufrufe) >= 5, (r.runden, len(aufrufe))
    assert r.takt_laeuft()
    stop.set()
    t.join(5)
    r._takt.join(2)
    assert not t.is_alive() and not r.takt_laeuft()
    ok(f"Dienst-Aufgaben laufen während eines Auftrags weiter ({len(aufrufe)} in 1 s), enden mit dem Dienst")

    # nach einem Server-Update (beenden) hört der Takt auch auf
    r2 = Langsam(nebenbei=lambda: None)
    stop2 = threading.Event()
    t2 = threading.Thread(target=r2.laufen, args=(stop2,), daemon=True)
    t2.start()
    time.sleep(0.3)
    r2.beenden = True
    t2.join(5)
    r2._takt.join(2)
    assert not t2.is_alive() and not r2.takt_laeuft()
    ok("Nach dem Server-Update (beenden) endet auch der Dienst-Takt")

    # einmal() allein (ohne laufen) ruft nebenbei wie bisher selbst
    assert "nebenbei" in sr.Rechner.einmal.__code__.co_names
    r3 = sr.Rechner(lambda: None, Path("."), ["x"], "0.9.0", ausgabe=lambda *_: None, nebenbei=lambda: None)
    assert not r3.takt_laeuft()
    ok("Ohne Dauerbetrieb ruft einmal() die Dienst-Aufgaben selbst")
finally:
    sr.NEBENBEI_TAKT_S = alt_takt

# ---------------------------------------------------------------- Fortschritt beim Laden der Pakete
meldungen = []
uhr = [0.0]
online = {"pakete": {"a.zip": {"groesse": 30_000_000}, "b.zip": {"groesse": 20_000_000}, "c.zip": {"groesse": 5}}}
plan = {"pakete": ["a.zip", "b.zip"]}
f = fu.lade_fortschritt(online, plan, lambda t, i=None, n=None: meldungen.append((t, i, n)), takt_s=2.0,
                        uhr=lambda: uhr[0])
assert meldungen == [("2 Pakete laden … 0 von 50 MB", 0, 50)], meldungen
f(10_000_000)                       # erste Meldung sofort
uhr[0] = 1.0
f(5_000_000)                        # innerhalb des Takts: nicht melden
uhr[0] = 2.5
f(5_000_000)
f(0)                                # Warten vor neuem Versuch (fortschritt(0)): nichts Neues
uhr[0] = 9.0
f(30_000_000)                       # fertig: immer melden
assert [m[1] for m in meldungen] == [0, 10, 20, 50], meldungen
assert meldungen[-1] == ("2 Pakete laden … 50 von 50 MB", 50, 50), meldungen
ok("Pakete laden meldet MB und Fortschritt höchstens alle 2 s, das Ende immer")

print("\nServer-Dienst-Takt und Lade-Fortschritt gut.")
