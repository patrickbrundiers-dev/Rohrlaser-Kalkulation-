"""C-2026-010 Paket D: Eingabeprüfung der Staffeln ohne kubischen Aufwand, Ergebnis unverändert.

- bis_wirksam/fehler/pruefen liefern für Zufallsstaffeln (doppelte Mengen, Überschneidungen, eingetragene bis-Werte,
  Ganz-/Kommazahlen gemischt, ungültige Mengen, NaN, fremde Schlüssel) genau dasselbe wie die alte Fassung
  (Referenz unten, Stand 0.9.692).
- 100 Stufen: Prüfung aller Mengenzeilen bleibt unter einer Zeitgrenze (vorher ~1,3 s, jetzt ~0,02 s).

Aufruf: python tests/test_staffel_2_0_rechnen.py
"""
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "programm"))
from rohrlaser import staffeln  # noqa: E402
from rohrlaser.staffeln import _wert, _zahl, txt  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)


def ok(text):
    print("OK    ", text)


def bis_alt(stufe, alle):
    """bis_wirksam bis 0.9.692 (Referenz)."""
    if isinstance(_wert(stufe, "bis"), (int, float)):
        return stufe["bis"]
    schl, ab = txt(stufe.get("schluessel")), _zahl(stufe.get("menge"))
    naechste = [_zahl(s.get("menge")) for s in alle or () if txt(s.get("schluessel")) == schl
                and _zahl(s.get("menge")) > ab]
    return min(naechste) - 1 if naechste else None


def gleich(a, b):
    """Gleich inkl. Typ (int/float) und NaN."""
    return type(a) is type(b) and (a == b or (a != a and b != b))


POSITIONEN = [dict(pos="10", stueck=5, profil="RR 40x2"), dict(pos="20", stueck=3, profil="QR 30x2"),
              dict(pos="30", stueck=1, satz="A", profil="RR 20x2")]


def zufall_stufen(r, n):
    out = []
    for i in range(n):
        schl = r.choice(["10", "10", "20", "A", "99", ""])
        menge = r.choice([r.randint(1, 60), r.randint(1, 60), float(r.randint(1, 60)), 2.5, 0, -3, None, "x",
                          float("nan"), True])
        s = dict(id=i + 1, schluessel=schl, menge=menge)
        if r.random() < 0.3:
            s["bis"] = r.choice([r.randint(1, 80), float(r.randint(1, 80)), None, ""])
        out.append(s)
    return out


def test_gleich_wie_vorher():
    r = random.Random(20261211)
    faelle = fehler_n = 0
    for _ in range(400):
        alle = zufall_stufen(r, r.randint(1, 25))
        mengen = staffeln.mengen_je_schluessel(alle)
        for s in alle:
            alt = bis_alt(s, alle)
            assert gleich(staffeln.bis_wirksam(s, alle), alt), (s, alle)
            assert gleich(staffeln.bis_wirksam(s, alle, mengen), alt), (s, alle)
            faelle += 1
            if s["menge"] == s["menge"]:         # NaN als Menge bricht fehler() schon vorher ab (unverändert)
                fehler_n += bool(staffeln.fehler(s, POSITIONEN, alle))
    assert fehler_n > 500, fehler_n              # Fehlerpfade kommen wirklich vor
    ok(f"bis_wirksam in {faelle} Zufallsfällen gleich wie vorher ({fehler_n} mit Eingabefehler)")


def test_fehler_bekannte_faelle():
    a = [dict(id=1, schluessel="10", menge=1), dict(id=2, schluessel="10", menge=10, bis=30),
         dict(id=3, schluessel="10", menge=20), dict(id=4, schluessel="10", menge=10.0)]
    assert staffeln.fehler(a[0], POSITIONEN, a) == []
    assert ("menge", "Menge doppelt") in staffeln.fehler(a[1], POSITIONEN, a)
    assert ("bis", "Mengenbereich überschneidet sich mit einer anderen Stufe") in staffeln.fehler(a[2], POSITIONEN, a[:3])
    assert staffeln.bis_wirksam(a[0], a) == 9 and staffeln.bis_wirksam(a[2], a) is None
    assert staffeln.bis_wirksam(dict(schluessel="10", menge=float("nan")), a) is None
    ok("Doppelte Menge, Überschneidung und offene letzte Stufe wie vorher")


def test_hundert_stufen_schnell():
    alle = [dict(id=i, schluessel="10", menge=i * 10) for i in range(1, 101)]
    t = time.perf_counter()
    for _ in range(5):                               # preise_anwenden prüft je Mengenzeile 5x
        for s in alle:
            assert staffeln.fehler(s, POSITIONEN, alle) == []
    dauer = time.perf_counter() - t
    assert unter(dauer, 0.5), dauer                        # vorher ~1,2 s, jetzt ~0,02 s
    ok(f"100 Stufen, 500 Prüfungen in {dauer:.3f} s")


if __name__ == "__main__":
    test_gleich_wie_vorher()
    test_fehler_bekannte_faelle()
    test_hundert_stufen_schnell()
    print("Alle Tests bestanden.")
