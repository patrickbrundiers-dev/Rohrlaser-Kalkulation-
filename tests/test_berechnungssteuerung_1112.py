"""C-2026-009 Intelligente Berechnungssteuerung (Patrick 11.12.2026): unnötige Rechnungen vermeiden, nur bitgleich.

Geprüft wird ohne Bildschirm:
1. rechenmerker.Merker „nur einmal gleichzeitig“: zwei Fäden mit denselben Eingaben rechnen einmal, der zweite bekommt
   dasselbe Ergebnis; scheitert die erste Rechnung, rechnet der Wartende selbst; ein Faden, der selbst gerade rechnet,
   wartet nie (dieselben Eingaben im Inneren rechnen ohne Verklemmen); verschiedene Eingaben laufen parallel.
2. rechnen.eingabe_kennung über den Merker: für die Testangebote S/M/L dieselbe Kennung wie ohne Merker, nach einer
   Änderung an Position, Kopf oder Einstellungen eine neue (kein veralteter Treffer).
3. bearbeitung.fuer_position (Kalkulations-PDF, Angebotsakte) über den Merker: jede Bearbeitungsliste Zahl für Zahl
   gleich wie ohne Merker.
Aufruf: python tests/test_berechnungssteuerung_1112.py
"""
import contextlib
import sys
import tempfile
import threading
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
import testangebote_gross  # noqa: E402
from rohrlaser import bearbeitung, rechenmerker, rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------------------- 1. nur einmal gleichzeitig
m = rechenmerker.Merker("Test: nur einmal", 8)
gerechnet = []
start = threading.Event()


def langsam(x):
    def rechne():
        gerechnet.append(x)
        start.set()
        time.sleep(0.3)
        return {"x": x}
    return rechne


erg = {}
a = threading.Thread(target=lambda: erg.__setitem__("a", m.holen(("k", 1), langsam(1))))
a.start()
start.wait(5)
b = threading.Thread(target=lambda: erg.__setitem__("b", m.holen(("k", 1), langsam(1))))
c = threading.Thread(target=lambda: erg.__setitem__("c", m.holen(("k", 2), langsam(2))))
b.start(), c.start()
for t in (a, b, c):
    t.join(10)
assert sorted(gerechnet) == [1, 2], gerechnet
assert erg["a"] is erg["b"] and erg["a"] == {"x": 1} and erg["c"] == {"x": 2}
assert m.gewartet == 1 and m.neu == 2, (m.gewartet, m.neu)
assert not m._laufend
ok("zwei Fäden, dieselben Eingaben: einmal gerechnet, derselbe Wert; andere Eingaben parallel")

# erste Rechnung scheitert: der Wartende rechnet selbst
m2 = rechenmerker.Merker("Test: scheitert", 8)
start.clear()
gerechnet.clear()


def kaputt():
    gerechnet.append("kaputt")
    start.set()
    time.sleep(0.2)
    raise ValueError("absichtlich")


fehler = []


def erster():
    try:
        m2.holen("s", kaputt)
    except ValueError as e:
        fehler.append(e)


a = threading.Thread(target=erster)
a.start()
start.wait(5)
b = threading.Thread(target=lambda: erg.__setitem__("b2", m2.holen("s", langsam("gut"))))
b.start()
a.join(10), b.join(10)
assert fehler and erg["b2"] == {"x": "gut"} and gerechnet == ["kaputt", "gut"], (fehler, erg, gerechnet)
assert m2.nur_holen("s") == {"x": "gut"} and not m2._laufend
ok("erste Rechnung scheitert: Fehler beim ersten Aufrufer, der Wartende rechnet selbst")

# dieselben Eingaben im Inneren der eigenen Rechnung: kein Warten auf sich selbst
m3 = rechenmerker.Merker("Test: innen", 8)
tiefe = []


def aussen():
    tiefe.append(1)
    if len(tiefe) < 3:
        return m3.holen("gleich", aussen) + 1
    return 0


fertig = []
t = threading.Thread(target=lambda: fertig.append(m3.holen("gleich", aussen)))
t.start()
t.join(5)
assert fertig == [2], fertig
ok("dieselben Eingaben in der eigenen Rechnung: ohne Verklemmen")

# ein Faden, der für einen anderen Merker rechnet, wartet nicht (kein gegenseitiges Warten)
m4, m5 = rechenmerker.Merker("Test: A", 8), rechenmerker.Merker("Test: B", 8)
start.clear()
schritt = threading.Event()


def a_rechnet():
    start.set()
    schritt.wait(5)
    return m5.holen("y", lambda: "y von A")


def b_rechnet():
    schritt.set()
    time.sleep(0.1)
    return m4.holen("x", lambda: "x von B")


erg.clear()
a = threading.Thread(target=lambda: erg.__setitem__("a", m4.holen("x", a_rechnet)))
a.start()
start.wait(5)
b = threading.Thread(target=lambda: erg.__setitem__("b", m5.holen("y", b_rechnet)))
b.start()
a.join(10), b.join(10)
assert not a.is_alive() and not b.is_alive() and set(erg) == {"a", "b"}, erg
ok("über Kreuz (A rechnet x und braucht y, B rechnet y und braucht x): kein Verklemmen")

# ------------------------------------------------------------------- 2. Kennung der Optimierung über den Merker
tmp = Path(tempfile.mkdtemp(prefix="bs1112_"))
db = Datenbank(tmp / "bs.db")
kx, tab, einst = db.kontext(), db.tabellen(), db.einstellungen()
angebote = []
for g in ("S", "M", "L"):
    aid = testangebote_gross.anlegen(db, g)
    kopf, pos = db.angebot(aid), db.positionen(aid)
    db.ergebnis_speichern(aid, rechnen.optimieren(kopf, pos, kx, tab, einst))
    angebote.append((g, db.angebot(aid), db.positionen(aid)))

for g, kopf, pos in angebote:
    e = rechnen.einstellungen_angebot(kopf, einst)
    ohne = rechnen._eingabe_kennung(kopf, pos, kx, tab, e)
    assert rechnen.eingabe_kennung(kopf, pos, kx, tab, e) == ohne
    vorher = rechnen._KENNUNG_MERK.treffer
    assert rechnen.eingabe_kennung(kopf, pos, kx, tab, e) == ohne
    assert rechnen._KENNUNG_MERK.treffer == vorher + 1
    assert kopf["ergebnis"]["kennung"] == ohne, g        # gerade optimiert: aktuell
    # Änderung an einer Position (im selben Objekt): neue Kennung, wie ohne Merker
    p0 = pos[0]
    alt = p0["laenge"]
    p0["laenge"] = alt + 10
    neu = rechnen.eingabe_kennung(kopf, pos, kx, tab, e)
    assert neu != ohne and neu == rechnen._eingabe_kennung(kopf, pos, kx, tab, e), g
    p0["laenge"] = alt
    # Änderung am Kopf (Lieferlängen) und an den Einstellungen
    kopf2 = dict(kopf, laengenwahl={"x": 1})
    assert rechnen.eingabe_kennung(kopf2, pos, kx, tab, e) == rechnen._eingabe_kennung(kopf2, pos, kx, tab, e)
    e2 = dict(e, muster_mehrverschnitt=2.0)
    assert rechnen.eingabe_kennung(kopf, pos, kx, tab, e2) == rechnen._eingabe_kennung(kopf, pos, kx, tab, e2)
    assert rechnen.eingabe_kennung(kopf, pos, kx, tab, e) == ohne
ok("Kennung der Optimierung S/M/L: mit Merker gleich, nach Änderungen neu")

# --------------------------------------------------------------- 3. Bearbeitungslisten (Kalkulations-PDF) bitgleich
for g, kopf, pos in angebote:
    e = rechnen.einstellungen_angebot(kopf, einst)
    zeilen = rechnen.kalkulation(kopf, pos, kopf.get("ergebnis"), kx, tab, e)[0]
    mit = []
    with rechnen.merker():
        for p, z in zip(pos, zeilen):
            mit.append(bearbeitung.fuer_position(p, z, kopf, kx, tab))
    einzeln = [bearbeitung.fuer_position(p, z, kopf, kx, tab) for p, z in zip(pos, zeilen)]
    echt = rechnen.merker
    rechnen.merker = contextlib.nullcontext     # wie vorher: ohne Merker gerechnet
    try:
        ohne = [bearbeitung.fuer_position(p, z, kopf, kx, tab) for p, z in zip(pos, zeilen)]
    finally:
        rechnen.merker = echt
    assert repr(mit) == repr(ohne) == repr(einzeln), g
    assert sum(1 for b in ohne if b), g
ok("Bearbeitungslisten S/M/L mit Merker Zahl für Zahl wie ohne")
print("Alle Prüfungen bestanden.")
