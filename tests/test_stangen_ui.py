"""Einheitliche Stangen-Bausteine (Einheitliches UI Nesting, Freigabe Patrick 30.11.2026): Kennzahlen wie im
Schnittplan, Status-Stufen 85/60 %, Rest inkl. Greiferrest, Zahlen rechtsbündig, Stangentabelle (Sortieren, Suche,
Abmessung, nur auffällige, Kontextmenü), Detailbereich (Blättern, Teile-Tabelle, Hinweise), Tempo bei vielen Stangen.
Ohne Datenbank.

Aufruf: python tests/test_stangen_ui.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QTableWidgetItem  # noqa: E402

from rohrlaser import stangen_ui as su  # noqa: E402
from rohrlaser.stangen_ansicht import kennwerte, teil_farben  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)

app = QApplication.instance() or QApplication([])


def ok(t):
    print("OK    ", t)


def stange(nr, laengen, laenge=6000.0, end=10.0, fuge=0.2, greif=142.0, profil="QR 40x40x3", werkstoff="S235-10219",
           artikel="A"):
    teile, x = [], end
    for i, lg in enumerate(laengen):
        if i:
            x += fuge
        teile.append(dict(ref=f"{artikel}{lg}", pos=10 * (i + 1), artikel=f"{artikel}-{int(lg)}", laenge=lg, von=x,
                          bis=x + lg, trennung="Stangenanfang" if not i else "gemeinsamer Schnitt"))
        x += lg
    return dict(nr=nr, stange=laenge, end=end, greif=greif, verlust=fuge * max(len(laengen) - 1, 0) + fuge,
                teile=teile, profil=profil, werkstoff=werkstoff, oberflaeche="roh", rest="")


# ------------------------------------------------------------------ Kennzahlen
voll = stange(1, [1160] * 4 + [760, 445])
w = su.werte(voll)
k = kennwerte(voll)
assert abs(w["rest"] - k["rest"]) < 1e-9 and abs(w["nutzung"] - k["nutzung"]) < 1e-12 and w["teile"] == 6
assert abs(w["belegt"] + w["rest"] - 6000) < 1e-9 and w["gemeinsam"] == 5 and w["status"] == ("ok", "OK")
halb = stange(2, [2000])
assert su.werte(halb)["status"][0] == "warnung" and su.werte(halb, True)["status"][0] == "warnung"
mittel = stange(3, [4500])
assert su.werte(mittel, True)["status"] == ("info", "Rest verwertbar") and su.werte(mittel)["status"][0] == "ok"
assert su.werte(dict(voll, teile=[], verlust=0))["status"][0] == "neutral"
assert [su.ausnutzung_stufe(x) for x in (0.95, 0.85, 0.7, 0.6, 0.59)] == ["ok", "ok", "warnung", "warnung", "fehler"]
ok("Kennzahlen wie Schnittplan (Rest inkl. Greiferrest), Status ok / Rest verwertbar / geringe Ausnutzung, 85/60 %")

for text, zahl in (("1.160,0", True), ("97,4 %", True), ("18 × 6 m", True), ("569,34 €", True), ("-31,63", True),
                   ("bisher", False), ("E Ausgewogen", False), ("Pos. 10", False)):
    assert su.ist_zahl(text) == zahl, text
assert su.zahlen_rechts(QTableWidgetItem("1.173")).textAlignment() & Qt.AlignRight
ok("Zahlen (mit Einheit) erkannt und rechtsbündig, Text bleibt links")

# ------------------------------------------------------------------ Tabelle
stangen = [voll, halb, mittel, stange(4, [3000, 2800], profil="RE 60x40x3", artikel="B")]
farben = teil_farben(stangen)
t = su.StangenTabelle()
f = su.StangenFilter(t)
t.resize(1200, 500)
t.setzen(stangen, farben, lambda s: s["nr"] == 3)
f.setzen()
assert t.modell.rowCount() == 4 and f.zaehler.text() == "4 Stangen" and f.abm.isVisibleTo(f) is not None
assert not t.verticalHeader().isVisible() and t.verticalHeader().defaultSectionSize() == su.ZEILE
assert t.modell.w[2]["status"][0] == "info" and t.modell.w[1]["status"][0] == "warnung"
gewaehlt = []
t.gewaehlt.connect(gewaehlt.append)
t.waehlen(3)
assert gewaehlt == [3] and t.aktuelle() == 3
t.sortByColumn(list(t.modell.spalten).index(su.NUTZUNG), Qt.DescendingOrder)
reihe = [t.proxy.data(t.proxy.index(r, 0), su.ROLLE_STANGE)["nr"] for r in range(4)]
assert reihe[0] == 1 and reihe[-1] == 2, reihe
assert t.aktuelle() == 3                                    # Auswahl bleibt beim Sortieren
t.sortByColumn(0, Qt.AscendingOrder)
f.suche.setText("b-3000")
assert t.proxy.rowCount() == 1 and f.zaehler.text() == "1 von 4 Stangen"
f.suche.clear()
f.abm.setCurrentText(su.abm_text(stangen[3]))
assert t.proxy.rowCount() == 1
f.abm.setCurrentIndex(0)
f.auff.setChecked(True)
assert sorted(t.proxy.data(t.proxy.index(r, 0), su.ROLLE_STANGE)["nr"] for r in range(t.proxy.rowCount())) == [2, 3]
f.auff.setChecked(False)
aktionen = []
t.aktion.connect(lambda n, nr: aktionen.append((n, nr)))
m = t.menue(4)
assert [a.text() for a in m.actions()] == ["Stange 4 im Detail zeigen", "Stange 4 im Nesting-Arbeitsplatz bearbeiten …",
                                           "Zur ersten Position dieser Stange"]
m.actions()[1].trigger()
assert aktionen == [("nesting", 4)] and len(t.menue(4, nesting=False).actions()) == 2
assert not t.grab().isNull()
ok("Stangentabelle: feste Zeilenhöhe, ohne Zeilennummern, Auswahl, Sortieren, Suche, Abmessung, nur auffällige, "
   "Kontextmenü gleich überall")

# ------------------------------------------------------------------ Detailbereich
for kompakt in (False, True):
    d = su.StangenDetailBereich(kompakt=kompakt)
    d.resize(700 if not kompakt else 320, 600)
    blaettern = []
    d.blaettern.connect(blaettern.append)
    d.setzen(halb, farben, [1, 2, 3, 4], None, [("Gewicht", "8,0 kg")])
    assert "Stange 2" in d.titel.text() and d.von.text() == "von 4" and "geringe Ausnutzung" in d.status.text()
    assert "Ausnutzung 33,3 %" in d.text() and "Gewicht 8,0 kg" in d.unter.text()
    assert d.hinweis.isVisibleTo(d) and "Verschnitt" in d.hinweis.text.text()
    d.vor.click()
    d.zurueck.click()
    assert blaettern == [3, 1]
    d.setzen(voll, farben, [1, 2, 3, 4])
    assert not d.zurueck.isEnabled() and d.vor.isEnabled() and not d.hinweis.isVisibleTo(d)
    if not kompakt:
        assert d.teile.rowCount() == 6 and d.teile.item(0, 3).text() == "1.160,0"
        refs = []
        d.teil.connect(refs.append)
        d.teile.selectRow(4)
        assert refs[-1] == voll["teile"][4]["ref"] and d.bild.markiert == 4
        d.markieren(voll["teile"][0]["ref"])
        assert d.bild.markiert == 0 and d.teile.currentRow() == 0
    assert not d.grab().isNull()
    d.setzen(None, {}, [])
    assert "Keine Stange" in d.titel.text()
ok("Detailbereich groß und kompakt: Kopf, Status, Blättern, Kennzahlen, Hinweis, Teile-Tabelle, Markieren")

# ------------------------------------------------------------------ Tempo bei vielen Stangen
viele = [stange(i + 1, [1160, 980, 760, 445, 610] * 1, artikel=f"P{i % 40}") for i in range(5000)]
fv = teil_farben(viele)
t2 = su.StangenTabelle()
t2.resize(1200, 700)
t0 = time.perf_counter()
t2.setzen(viele, fv, lambda s: False)
t2.grab()
dauer = time.perf_counter() - t0
t0 = time.perf_counter()
t2.sortByColumn(list(t2.modell.spalten).index(su.REST), Qt.DescendingOrder)
t2.grab()
sortieren = time.perf_counter() - t0
assert t2.modell.rowCount() == 5000 and unter(dauer, 3.0) and unter(sortieren, 3.0), (dauer, sortieren)
ok(f"5.000 Stangen: füllen + zeichnen {dauer * 1000:.0f} ms, sortieren {sortieren * 1000:.0f} ms")
print("Alle Tests OK", flush=True)
# Viele Qt-Objekte (5.000 Stangen): ohne Aufräumen beim Interpreter-Ende stürzte Qt unter Last gelegentlich ab
sys.stdout.flush()
from qt_beenden import beenden  # noqa: E402
beenden()
