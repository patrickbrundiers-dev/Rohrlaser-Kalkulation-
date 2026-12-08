"""Systemaudit A-2026-008, Messbericht Befund E-1: gleichzeitiges „Neues Angebot“ auf derselben Datenbank.

25 Verbindungen (wie Fenster oder Prozesse an einer PostgreSQL-Datenbank) legen gleichzeitig je 4 Angebote mit
automatischer Nummer an. Vorher scheiterten bis 85 von 100 mit „Angebotsnummer … gibt es schon“. Erwartet: alle 100
angelegt, keine Nummer doppelt, Nummern lückenlos fortlaufend, letzte Nummer gemerkt; eine vorgegebene Nummer, die es
schon gibt, bleibt ein Fehler.

Aufruf: python tests/test_angebot_nummer_gleichzeitig.py   (PostgreSQL wie in CI über werkzeuge/mit_pg.py)
"""
import sys
import tempfile
import threading
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import nummern  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

tmp = Path(tempfile.mkdtemp())
db0 = Datenbank(tmp / "rohrlaser.db")
erste = db0.angebot_neu(dict(kunde="Start"))
start_n = nummern.zaehler(db0.angebot(erste)["nummer"])

PLAETZE, JE = 25, 4
fehler, ok, sperre = [], [], threading.Lock()
gemeinsam = threading.Barrier(PLAETZE)


def platz(nr):
    db = Datenbank(tmp / "rohrlaser.db")
    try:
        gemeinsam.wait(60)
        for _ in range(JE):
            try:
                i = db.angebot_neu(dict(kunde=f"Platz {nr}"))
                with sperre:
                    ok.append(i)
            except Exception as e:  # noqa: BLE001
                with sperre:
                    fehler.append(f"{type(e).__name__}: {e}")
    finally:
        db.schliessen()


faeden = [threading.Thread(target=platz, args=(n,)) for n in range(PLAETZE)]
for t in faeden:
    t.start()
for t in faeden:
    t.join(300)
assert not fehler, fehler[:5]
assert len(ok) == PLAETZE * JE, len(ok)
nr = [r[0] for r in db0.con.execute("SELECT nummer FROM angebote")]
assert len(nr) == len(set(nr)) == PLAETZE * JE + 1, len(nr)
zaehler = sorted(nummern.zaehler(n) for n in nr)
assert zaehler == list(range(start_n, start_n + PLAETZE * JE + 1)), zaehler[:5]
assert nummern.zaehler(db0.con.execute("SELECT wert FROM einstellungen WHERE name='letzte_angebotsnummer'")
                       .fetchone()[0].strip('"')) == zaehler[-1]
print(f"OK: {PLAETZE} Verbindungen × {JE} neue Angebote gleichzeitig: alle angelegt, Nummern eindeutig und lückenlos")

vorhanden = db0.angebot(erste)["nummer"]
try:
    db0.angebot_neu(dict(kunde="Doppelt", nummer=vorhanden))
    raise AssertionError("vorgegebene doppelte Nummer angenommen")
except ValueError as e:
    assert "gibt es schon" in str(e), e
print("OK: vorgegebene Nummer, die es schon gibt, bleibt ein Fehler")
db0.schliessen()
print("test_angebot_nummer_gleichzeitig OK")
