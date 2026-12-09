"""Supportpaket 09.12.2026 (0.9.638, ohne Text):
- S1 Türrahmen aus Inventor (Knickrahmen QR 45 × 45 × 2 als Blechmodell, 410 ebene Flächen) wurde „Blech gekantet“:
  die Nahtsuche übersprang Körper mit mehr als 400 ebenen Flächen. Test N2 in tests/test_erkennung_schlitz_naht.py,
  hier nur die Grenze.
- S2 Festplatte voll (0,4 GB frei): der Abgleich mit dem gemeinsamen Ordner scheiterte alle 30 s mit „database or disk
  is full“ als unerwarteter Fehler im Protokoll. Jetzt Klartext in der Statusleiste, eine Meldung je Programmlauf;
  bei jedem Start Hinweis, wenn weniger als 1 GB frei ist.
- S3 Schneidweg-Rechner eines 4,7-m-Knickrahmens mit 92 Konturen öffnete erst nach 9 s: 3D-Netz (Kanten je Loch einmal
  für alle Spalten) und Fertigungsprüfung (Abstand der Konturen mit Hüllrechtecken) schneller, Ergebnis bitgleich –
  geprüft gegen die bisherige Rechnung auf Zufallsformen.
- S4 Patrick 09.12.2026: „Sicherungen nur die letzten 3 behalten sollte doch reichen“ – Einstellung
  sicherungen_behalten (0 = gestaffelt wie bisher, sonst so viele laufende und je Art geschützte Sicherungen).

Aufruf: python tests/test_support_0912.py
"""
import math
import os
import random
import sqlite3
import sys
from pathlib import Path

HIER = Path(__file__).parent
PROGRAMM = HIER.parent / "programm"
sys.path[:0] = [str(PROGRAMM), str(PROGRAMM / "step_messung")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def ok(t):
    print("OK    ", t)


# ------------------------------------------------------------------ S1 Grenze der Nahtsuche
def s1():
    import step_naht_zu as nz
    assert nz.EBENEN_MAX >= 1000, nz.EBENEN_MAX
    ok(f"S1 Nahtsuche bis {nz.EBENEN_MAX} ebene Flächen (Türrahmen aus Inventor: 410)")


# ------------------------------------------------------------------ S2 Festplatte voll
class _Fenster:
    """Hauptfenster-Ersatz für teilen_fenster.abgleichen (nur, was der Fehlerweg braucht)."""

    def __init__(self):
        self.db, self.stumm, self.meldungen, self.status, self.offen = object(), True, [], [], {}

    def meldung(self, text, fehler=False, **_):
        self.meldungen.append((text, fehler))


def s2():
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from rohrlaser import klartext, nummern, systempruefung, teilen, teilen_fenster
    voll = sqlite3.OperationalError("database or disk is full")
    assert klartext.platz_voll(voll) and not klartext.platz_voll(sqlite3.OperationalError("database is locked"))
    assert klartext.platz_voll(OSError(28, "No space left on device"))
    assert "kein Platz" in klartext.fehler_text(voll), klartext.fehler_text(voll)

    alt = (teilen.aktiv, teilen.schreiben, nummern.endgueltig, teilen_fenster.status_setzen)

    def schreiben(*_a, **_k):
        raise voll
    f = _Fenster()
    try:
        teilen.aktiv = lambda db: True
        teilen.schreiben = schreiben
        nummern.endgueltig = lambda db: []
        teilen_fenster.status_setzen = lambda fenster, text, tipp="", fehler=False: fenster.status.append((text, tipp))
        for _ in range(3):          # automatischer Abgleich im Takt: kein Absturz, eine Meldung
            assert teilen_fenster.abgleichen(f, lesen=False, schreiben=True, leise=True, auto=True) is None
        assert len(f.meldungen) == 1 and f.meldungen[0][1] and "kein Platz" in f.meldungen[0][0], f.meldungen
        assert len(f.status) == 3 and "kein Platz" in f.status[0][1], f.status
        assert teilen_fenster.abgleichen(f, lesen=False, schreiben=True, leise=True) is None   # von Hand: Meldung
        assert len(f.meldungen) == 2 and "kein Platz" in f.meldungen[1][0], f.meldungen
    finally:
        teilen.aktiv, teilen.schreiben, nummern.endgueltig, teilen_fenster.status_setzen = alt

    class Belegung:
        def __init__(self, gb):
            self.free = gb * 1024 ** 3
    assert systempruefung.platz_knapp(".", lambda _o: Belegung(0.4)) == 0.4
    assert systempruefung.platz_knapp(".", lambda _o: Belegung(3)) is None

    def kaputt(_o):
        raise OSError("weg")
    assert systempruefung.platz_knapp(".", kaputt) is None
    assert "0,4 GB frei" in systempruefung.platz_text(0.4)
    quelle = (PROGRAMM / "rohrlaser" / "fenster.py").read_text(encoding="utf-8")
    assert "systempruefung.platz_knapp(self.db.pfad.parent)" in quelle
    ok("S2 Festplatte voll: Klartext, eine Meldung je Lauf statt Fehler alle 30 s, Hinweis beim Start unter 1 GB")


# ------------------------------------------------------------------ S3 bitgleich schneller
def _abstand_alt(a, b):
    from rohrlaser.dfm import _abstand_punkt_strecke, _innen, _kreuzen
    if len(a) >= 3 and _innen(b[0], a) or len(b) >= 3 and _innen(a[0], b):
        return 0.0
    if any(_kreuzen(a[i - 1], a[i], b[j - 1], b[j]) for i in range(len(a)) for j in range(len(b))):
        return 0.0
    d = min(min(_abstand_punkt_strecke(p, q[i - 1], q[i]) for i in range(len(q)))
            for p, q in ((p, b) for p in a))
    d = min(d, min(min(_abstand_punkt_strecke(p, a[i - 1], a[i]) for i in range(len(a))) for p in b))
    return d


def _schnitte_alt(poly, x):
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        if (a[1] > x) != (b[1] > x):
            out.append((a[0] + (x - a[1]) * (b[0] - a[0]) / (b[1] - a[1]), (a, b)))
    return sorted(out, key=lambda q: q[0])


def _form(rnd, mx, my, r):
    n = rnd.choice([4, 6, 12, 37])
    raster = rnd.random() < 0.3          # Punkte auf einem Raster: gleiche Höhen, waagerechte Kanten, Berührungen
    out = []
    for i in range(n):
        w = 2 * math.pi * i / n
        rr = r * rnd.uniform(0.5, 1.0)
        x, y = mx + rr * math.cos(w), my + rr * math.sin(w)
        out.append((round(x), round(y)) if raster else (x, y))
    return out


def s3():
    from rohrlaser import dfm, rohr3d
    rnd = random.Random(9122026)
    for _ in range(3000):
        a = _form(rnd, rnd.uniform(0, 40), rnd.uniform(0, 40), rnd.uniform(1, 15))
        b = _form(rnd, rnd.uniform(0, 40), rnd.uniform(0, 40), rnd.uniform(1, 15))
        assert dfm.abstand(a, b) == _abstand_alt(a, b), (a, b)
    for _ in range(3000):
        p = _form(rnd, 0, 0, 20)
        x = rnd.choice([rnd.uniform(-25, 25), rnd.choice(p)[1]])
        assert rohr3d._schnitte_kanten(rohr3d._kanten(p), x) == _schnitte_alt(p, x), (p, x)
    # ganze Zellen: mit und ohne gemerkte Kanten dasselbe
    for _ in range(300):
        feld = [(0.0, 0.0), (50.0, 0.0), (50.0, 300.0), (0.0, 300.0)]
        loecher = [[(t + rnd.uniform(-3, 53), x + rnd.uniform(0, 300)) for t, x in _form(rnd, 0, 0, 8)]
                   for _ in range(rnd.randint(0, 12))]
        merk = {}
        assert rohr3d.zelle_frei(feld, loecher) == rohr3d.zelle_frei(feld, loecher, merk) == \
            rohr3d.zelle_frei(feld, loecher, merk)
    ok("S3 Abstand der Konturen und Schnitte der Löcher bitgleich wie bisher (3.000 Zufallsformen je Prüfung)")


def s4():
    import tempfile
    from rohrlaser import einstellungen_ordnung, teilen
    from rohrlaser.datenbank import Datenbank
    assert "sicherungen_behalten" in teilen.LOKAL
    assert "sicherungen_behalten" in (PROGRAMM / "rohrlaser" / "einstellungen_ordnung.py").read_text(encoding="utf-8")
    assert einstellungen_ordnung is not None
    tmp = Path(tempfile.mkdtemp())
    db = Datenbank(tmp / "rohrlaser.db")
    assert db.einstellung("sicherungen_behalten") == 0 and db._sicherungen_fest() is None
    ordner = tmp / "Sicherung"
    for _ in range(5):
        db.sicherung(ordner, dokumente=None)
    assert len([p for p in ordner.glob("rohrlaser_*.db") if "_vor_" not in p.name]) == 5     # gestaffelt: alle
    db.einstellung_setzen("sicherungen_behalten", 3)
    for _ in range(4):
        db.sicherung(ordner, zusatz="vor_test", dokumente=None)
    db.sicherung(ordner, dokumente=None)
    laufend = [p for p in ordner.glob("rohrlaser_*.db") if "_vor_" not in p.name]
    geschuetzt = list(ordner.glob("rohrlaser_*_vor_test*.db"))
    assert len(laufend) == 3 and len(geschuetzt) == 3, (laufend, geschuetzt)
    assert not [p for p in ordner.glob("*.json") if not p.with_suffix(".db").is_file()
                and not p.name.endswith(".dokumente.json")], "Beschreibungen mit gelöscht"
    db.schliessen()
    ok("S4 Einstellung „Sicherungen behalten“ = 3: je 3 laufende und geschützte Sicherungen, 0 = gestaffelt")


if __name__ == "__main__":
    s1()
    s2()
    s3()
    s4()
    print("Alle Tests bestanden.")
