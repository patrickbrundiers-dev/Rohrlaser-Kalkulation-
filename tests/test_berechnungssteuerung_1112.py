"""C-2026-009 Intelligente Berechnungssteuerung (Patrick 11.12.2026): unnötige Rechnungen vermeiden, nur bitgleich.

Geprüft wird ohne Bildschirm:
1. rechenmerker.Merker „nur einmal gleichzeitig“: zwei Fäden mit denselben Eingaben rechnen einmal, der zweite bekommt
   dasselbe Ergebnis; scheitert die erste Rechnung, rechnet der Wartende selbst; ein Faden, der selbst gerade rechnet,
   wartet nie (dieselben Eingaben im Inneren rechnen ohne Verklemmen); verschiedene Eingaben laufen parallel.
2. rechnen.eingabe_kennung über den Merker: für die Testangebote S/M/L dieselbe Kennung wie ohne Merker, nach einer
   Änderung an Position, Kopf oder Einstellungen eine neue (kein veralteter Treffer).
3. bearbeitung.fuer_position (Kalkulations-PDF, Angebotsakte) über den Merker: jede Bearbeitungsliste Zahl für Zahl
   gleich wie ohne Merker.
4. Phase 2: Maschinenvergleich mit anderen Werten der Felder maschinen_vergleich.OHNE_SCHLUESSEL (Staffelpreise,
   Versandeintrag, Vorgang, Optimierungszeitpunkte) Zahl für Zahl gleich, derselbe Schlüssel; Schnittzeiten mit
   anderen Werten der neu ausgenommenen Kopffelder (KOPF_OHNE_SCHNITTZEIT) gleich.
5. Phase 3: Kalkulation ohne Merker mit anderen Werten der Felder rechnen.KOPF_OHNE_KALKULATION (Preisbasis-Snapshot,
   Versand, Staffelpreise, Vorgang, Zeitpunkte) Zahl für Zahl gleich; mit Merker ein Treffer.
6. Phase 5: Positionswerte über die Rechenläufe nach Inhalt gemerkt – Zugriffs-Spur über Kalkulation und Staffeln
   S/M/L und die Kontur-Angebote des Regressionstests: nie eines der Kopffelder KOPF_OHNE_POSITIONSWERTE, nie Position
   oder Kopf als Ganzes; Staffeln mit und ohne diesen Merker Zahl für Zahl gleich und mit Merker weniger gerechnet.
7. Phase 7: diagnose.bedienschritt ordnet jede Rechnung (auch aus dem Hintergrund, bis zum nächsten Schritt) und jede
   Doppelrechnung dem Bedienschritt zu; verschachtelt gilt der äußere; Bericht mit Abschnitt je Bedienschritt.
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
from rohrlaser import bearbeitung, diagnose, rechenmerker, rechnen  # noqa: E402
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

# ------------------------------------------------------------- 4. Phase 2: Schlüssel nur aus gelesenen Feldern
from rohrlaser import maschinen_vergleich  # noqa: E402

anders = {"staffelpreise": {"zeilen": [[1, 2.5]], "stand": "x"}, "versand": "2026-12-11 per Mail", "vorgang": "Auftrag",
          "optimiert_am": "2026-12-11 12:00", "optimiert_erstmals": "2026-01-01 08:00"}
assert set(anders) <= set(maschinen_vergleich.OHNE_SCHLUESSEL)
for g, kopf, pos in angebote[:2]:                    # S, M (L: über 80 Positionen kein Vergleich im Angebot)
    k2 = dict(kopf, **anders)
    s1 = maschinen_vergleich.schluessel(kopf, pos, kx, tab, einst)
    assert s1 is not None and s1 == maschinen_vergleich.schluessel(k2, pos, kx, tab, einst)
    a = maschinen_vergleich._vergleich(kopf, pos, kx, tab, einst)
    rechenmerker.alle_leeren()
    rechnen._KALK_MERK.leeren()
    b = maschinen_vergleich._vergleich(k2, pos, kx, tab, einst)
    assert repr(a) == repr(b), g
ok("Maschinenvergleich S/M: Staffelpreise, Versand, Vorgang, Optimierungszeit anders – gleiches Ergebnis, gleicher Schlüssel")

neu_ohne = {"staffelpreise": {"zeilen": [[5, 1.0]]}, "versand": "x", "preisbasis": "2026-12-01", "angebotsaufschlag": 99.0,
            "rabatt": 3.0, "skonto": 2.0, "skonto_tage": 10, "zahlungsziel": 30, "eilzuschlag": 15.0, "mindestwert": 500.0,
            "mindestpreis_anwenden": 1, "gewinn": 1.4, "gewinn_material": 1.1, "bemerkung": "b", "projekt": "p",
            "kundenreferenz": "r", "lieferzeit_art": "KW", "lieferzeit_wert": 3, "lieferzeit_zusatz": "z"}
assert set(neu_ohne) <= set(rechnen.KOPF_OHNE_SCHNITTZEIT)
for g, kopf, pos in angebote:
    k2 = dict(kopf, **neu_ohne)
    for p in pos:
        if not p.get("profil_id"):
            continue
        pr = kx.profile.get(p.get("profil_id"))
        w = rechnen.wand_schneiden(pr) if pr else rechnen.wand_position(p, kx)
        assert repr(rechnen._schneidzeit_teile_rechnen(p, kopf, w, tab, kx)) == \
            repr(rechnen._schneidzeit_teile_rechnen(p, k2, w, tab, kx)), (g, p.get("pos"))
ok("Schnittzeiten S/M/L: kaufmännische Kopffelder anders – Zahl für Zahl gleich")

# ------------------------------------------------- 5. Phase 3: Kalkulation liest Preisbasis-Snapshot & Co. nicht
for g, kopf, pos in angebote:
    e = rechnen.einstellungen_angebot(kopf, einst)
    pb = rechnen.preisbasis_aus(kopf, pos, kx, tab)
    k2 = dict(kopf, preisbasis=pb, versand="2026-12-11", staffelpreise={"zeilen": [[3, 9.9]]}, vorgang="Verschickt",
              geaendert="2026-12-11 13:00", vk_am="x", vk_netto=1.0, vk_gewinn=2.0, optimiert_am="y",
              optimiert_erstmals="z")
    assert set(k2) - set(kopf) <= set(rechnen.KOPF_OHNE_KALKULATION) | set(kopf)
    a = rechnen._kalkulation_messen(kopf, pos, kopf.get("ergebnis"), kx, tab, e, None)
    b = rechnen._kalkulation_messen(k2, pos, kopf.get("ergebnis"), kx, tab, e, None)
    assert repr(a) == repr(b), g
    rechnen._KALK_MERK.leeren()
    rechnen.kalkulation(kopf, pos, kopf.get("ergebnis"), kx, tab, e)
    vorher = rechnen._KALK_MERK.treffer
    assert repr(rechnen.kalkulation(k2, pos, kopf.get("ergebnis"), kx, tab, e)) == repr(a)
    assert rechnen._KALK_MERK.treffer == vorher + 1, g
ok("Kalkulation S/M/L: Preisbasis-Snapshot, Versand, Staffelpreise, Vorgang, Zeiten anders – gleich, Merker-Treffer")

# ------------------------------------------------------- 6. Phase 5: Positionswerte nach Inhalt über die Läufe
from rohrlaser import staffeln  # noqa: E402

gelesen_p, gelesen_k, ganz = set(), set(), []


class Spur(dict):
    """Position bzw. Kopf, die jeden Feldzugriff aufschreibt (wie tests/test_rechenkern_2411.py)."""
    def __init__(self, d, ziel):
        super().__init__(d)
        self._ziel = ziel

    def __getitem__(self, k):
        self._ziel.add(k)
        return dict.__getitem__(self, k)

    def get(self, k, d=None):
        self._ziel.add(k)
        return dict.get(self, k, d)

    def __contains__(self, k):
        self._ziel.add(k)
        return dict.__contains__(self, k)

    def items(self):
        ganz.append("items")
        return dict.items(self)

    def keys(self):
        ganz.append("keys")
        return dict.keys(self)

    def values(self):
        ganz.append("values")
        return dict.values(self)

    def __iter__(self):
        ganz.append("iter")
        return dict.__iter__(self)

    def __repr__(self):
        ganz.append("repr")
        return dict.__repr__(self)

    def copy(self):
        ganz.append("copy")
        return dict.copy(self)


pw_orig = rechnen._position_werte
pw_anzahl = [0]


def pw_verfolgt(p, kopf, *a):
    pw_anzahl[0] += 1
    return pw_orig(Spur(p, gelesen_p) if type(p) is dict else p, Spur(kopf, gelesen_k) if type(kopf) is dict else kopf,
                   *a)


def alles_leeren():
    rechenmerker.alle_leeren()
    rechnen._KALK_MERK.leeren()


rechnen._position_werte = pw_verfolgt
try:
    for g, kopf, pos in angebote:
        e = rechnen.einstellungen_angebot(kopf, einst)
        alles_leeren()
        staffeln.rechnen_alle(kopf, pos, db.staffeln(kopf["id"]), kx, tab, e)
    import test_regression_ergebnisse as reg
    for ang in reg.KONTUR_ANGEBOTE:
        for menge in (None, 7):
            alles_leeren()
            reg.kontur_rechnen(ang, db, staffel=menge)
finally:
    rechnen._position_werte = pw_orig
assert pw_anzahl[0] > 100, pw_anzahl
verboten = gelesen_k & set(rechnen.KOPF_OHNE_POSITIONSWERTE)
assert not verboten, f"Positionswerte lesen ausgenommene Kopffelder: {verboten}"
assert not ganz, f"Positionswerte lesen Position/Kopf als Ganzes: {sorted(set(ganz))}"
assert {"profil_id", "laenge"} <= gelesen_p and "maschine" in gelesen_k
ok(f"Positionswerte: {pw_anzahl[0]} Rechnungen verfolgt, Kopffelder {sorted(gelesen_k)}, nie ausgenommene")

for g, kopf, pos in angebote:
    e = rechnen.einstellungen_angebot(kopf, einst)
    aid = kopf["id"]
    stufen = db.staffeln(aid)
    erg = {}
    for an in (False, True):
        pw_anzahl[0] = 0
        rechnen._position_werte = lambda *a: (pw_anzahl.__setitem__(0, pw_anzahl[0] + 1), pw_orig(*a))[1]
        echt_holen = rechnen._PW_MERK.holen
        if not an:
            rechnen._PW_MERK.holen = lambda schl, rechne: rechne()
        try:
            alles_leeren()
            erg[an] = (repr(staffeln.rechnen_alle(kopf, pos, stufen, kx, tab, e)),
                       repr(staffeln.rechnen_alle(kopf, pos, stufen, kx, tab, e)), pw_anzahl[0])
        finally:
            rechnen._position_werte = pw_orig
            rechnen._PW_MERK.holen = echt_holen
    assert erg[True][0] == erg[False][0] and erg[True][1] == erg[False][1], g
    assert erg[True][2] < erg[False][2] or len(stufen) < 2, (g, erg[False][2], erg[True][2])
    ok(f"Staffeln {g} zweimal ({len(stufen)} Stufen): bitgleich, Positionswerte {erg[False][2]} → {erg[True][2]} gerechnet")

# ---------------------------------------------------------------- 7. Phase 7: Rechnungen je Bedienschritt
diagnose.zuruecksetzen()


@diagnose.bedienschritt("Test: innen")
def innen():
    with diagnose.messen("Test-Rechnung", ("gleich",)):
        pass


@diagnose.bedienschritt("Test: PDF")
def pdf():
    innen()                                  # verschachtelt: zählt zum PDF
    with diagnose.messen("Test-Rechnung", ("gleich",)):     # dieselben Eingaben: doppelt
        pass


pdf()
t = threading.Thread(target=lambda: diagnose.zaehlen("Test-Hintergrund", 0.25))    # Hintergrund danach
t.start()
t.join(5)
st = diagnose.stand()["schritte"]
assert [e["name"] for e in st] == ["Test: PDF"], st
r = st[0]["rechnungen"]
assert r["Test-Rechnung"]["anzahl"] == 2 and r["Test-Rechnung"]["doppelt"] == 1, r
assert r["Test-Hintergrund"]["anzahl"] == 1 and abs(r["Test-Hintergrund"]["summe_s"] - 0.25) < 1e-9, r
innen()
st = diagnose.stand()["schritte"]
assert [e["name"] for e in st] == ["Test: PDF", "Test: innen"] and st[1]["rechnungen"]["Test-Rechnung"]["doppelt"] == 1
text = diagnose.bericht()
assert "Rechnungen je Bedienschritt" in text and "Test: PDF" in text and "1 doppelt" in text, text
for _ in range(diagnose.SCHRITTE + 5):
    innen()
assert len(diagnose.stand()["schritte"]) == diagnose.SCHRITTE
diagnose.zuruecksetzen()
assert diagnose.stand()["schritte"] == []
ok("Rechnungen je Bedienschritt: verschachtelt der äußere, Hintergrund danach, doppelt, begrenzt, im Bericht")
print("Alle Prüfungen bestanden.")
