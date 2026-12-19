"""Lückenplan Paket 5a (Design „Eine Auslastung“, Freigabe Patrick 17.12.2026 „So bauen“): Auslastung nach Design.

- P1 Farben: Terminrisiko blau (im Termin) / orange (knapp) / rot (zu spät), ohne Termin grau; Wochenbalken und
  Kennzahlen-Chips blau / orange / rot, die drei Farben sind auch verschieden hell
- P2 Konfliktband: Zahl nicht zu halten / knapp, ausgebuchte Maschinen bis KW, Knopf zu den Ausweichvorschlägen;
  ohne Konflikt unsichtbar
- P3 Seitenfeld: Klick auf einen Balken (oder eine Zeile rechts) zeigt das Detail rechts, kein Fenster; Ausweichen
  legt den Auftrag um; Schließen blendet es aus
- P4 Maschinenansicht: Klick auf den Maschinennamen wählt ihre erste Woche; Liste rechts in geplanter Reihenfolge mit
  Start, Ende und Kapazität im Titel

Aufruf: python tests/test_auslastung_design_p5.py   (QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QMouseEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from rl_auslastung import daten, rechnung  # noqa: E402
from rl_auslastung import fenster as F  # noqa: E402
from rohrlaser import auslastung_grafik, einlastung, stil  # noqa: E402

D = datetime.date
HEUTE = D(2026, 11, 9)                     # Montag, KW 46
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())

# ---------------------------------------------------------------- P1 Farben
assert F.T_RISIKO[einlastung.OK] == F.T_OK and F.T_RISIKO[einlastung.KNAPP] == F.T_KNAPP
assert F.T_RISIKO[einlastung.UEBER] == F.T_ROT and F.T_RISIKO[einlastung.OHNE] == F.T_GRAU
assert [t for _f, t in F.T_RISIKO_TEXT] == ["im Termin", "knapp", "zu spät", "ohne Termin"]
hell = [QColor(F.T_OK).lightness(), QColor(F.T_KNAPP).lightness(), QColor(F.T_ROT).lightness()]
assert len(set(hell)) == 3, hell                                       # nicht nur über den Farbton
b = auslastung_grafik.BALKEN
assert QColor(b["gruen"]).blue() > QColor(b["gruen"]).green() > QColor(b["gruen"]).red()   # frei = blau
assert QColor(b["gelb"]).red() > QColor(b["gelb"]).green() > QColor(b["gelb"]).blue()      # hoch = orange
assert F.RISIKO_FARBE[einlastung.KNAPP] == stil.ORANGE_FLAECHE
assert stil.umsetzen(stil.ORANGE_FLAECHE, "Dunkel") != stil.ORANGE_FLAECHE                 # Dunkelmodus kennt sie

# ---------------------------------------------------------------- Daten: LT7 überlastet, T03 frei
db = daten.Daten(tmp / "Daten" / "Auslastung.db")
(tmp / "auf.csv").write_text(
    "Auftragsnummer;Kunde;Maschine;Kalkulierte Laufzeit;Liefertermin\n"
    "A-1;Stahlbau Nord;LT7;30 h;12.11.2026\n"
    "A-2;Hoffmann;LT7;20 h;13.11.2026\n"
    "A-3;Schulte;LT7;10 h;30.11.2026\n"
    "B-1;Becker;T03;4 h;20.11.2026\n", encoding="utf-8")
f = F.Hauptfenster(db, heute=HEUTE, platz=tmp / "platz")
assert len(f.csv_einlesen(tmp / "auf.csv", fragen=False)["neu"]) == 4
f.reiter.setCurrentIndex(1)
f.resize(1400, 900)
f.show()
app.processEvents()
f.laden()
app.processEvents()

# ---------------------------------------------------------------- P2 Konfliktband
r = f.ein["risiko"]
assert r[einlastung.UEBER] + r[einlastung.KNAPP] >= 1, r
voll = F.ueberlast_bis(f.balken.zeilen)
assert "LT7" in voll and "T03" not in voll, voll
assert f.konflikt.isVisible() and "Terminrisiko" in f.info.text() and "nicht zu halten" in f.info.text()
assert f"LT7 bis {voll['LT7']}" in f.info.text(), f.info.text()
n = len(f.vorschlag)
assert (f"{n} Ausweich" in f.k_konflikt.text()) if n else f.k_konflikt.text() == "Liste ansehen"
f.liste_rechts(False, merken=False)
f.balken.gewaehlt.emit("LT7", HEUTE)
assert f.woche is not None
f.k_konflikt.click()                                                   # Liste rechts mit Terminrisiko
assert f.rechts.isVisible() and f.woche is None and "Terminrisiko" in f.details_titel.text()
w = [dict(art="ist", kap=10.0, auftrag=0.0, angebot=0.0, titel="KW 0"),
     dict(art="woche", kap=10.0, auftrag=10.0, angebot=0.0, titel="KW 1"),
     dict(art="woche", kap=10.0, auftrag=6.0, angebot=4.0, titel="KW 2"),
     dict(art="woche", kap=10.0, auftrag=3.0, angebot=0.0, titel="KW 3"),
     dict(art="woche", kap=10.0, auftrag=10.0, angebot=0.0, titel="KW 4")]
assert F.ueberlast_bis([]) == {} and F.ueberlast_bis([dict(maschine="X", spalten=w)]) == {"X": "KW 2"}
assert F.ueberlast_bis([dict(maschine="X", spalten=w[3:])]) == {}       # erste Woche frei: nicht ausgebucht

# ---------------------------------------------------------------- P3 Seitenfeld
a1 = db.auftrag(nummer="A-1")
assert not f.seitenfeld.isVisible()
f.tafel.gewaehlt.emit(a1["id"])                                       # Klick auf den Balken
assert f.seitenfeld.isVisible() and f.seitenfeld_id == a1["id"]
assert f.sf_titel.text() == "A-1 · Stahlbau Nord"
text = f.sf_text.text()
for wort in ("Maschine", "LT7", "Laserzeit", "Geplant", "Liefertermin", "Quelle", "in der Auslastung angelegt"):
    assert wort in text, (wort, text)
eintrag = next(a for a in f.ein["auftraege"] if a["id"] == a1["id"])
if eintrag["risiko"] == einlastung.UEBER:
    assert "zu spät" in text and F.T_ROT in text
assert f.k_sf_fertig.isEnabled() and f.k_sf_aendern.isEnabled()
assert f.k_sf_ausweichen.isVisible() == (a1["id"] in f.vorschlag)
if a1["id"] in f.vorschlag:                                            # Ausweichen aus dem Seitenfeld
    ziel = f.vorschlag[a1["id"]]["maschine"]
    assert f.k_sf_ausweichen.text() == f"Auf {ziel} verschieben"
    f.k_sf_ausweichen.click()
    assert db.auftrag(a1["id"])["maschine"] == ziel and f.seitenfeld.isVisible()
f.k_sf_zu.click()
assert not f.seitenfeld.isVisible() and f.seitenfeld_id is None
f.woche_waehlen(None, None)                                            # Zeile rechts wählen zeigt es auch
f.details.selectRow(0)
assert f.seitenfeld.isVisible() and f.seitenfeld_id == f.details.item(0, 0).data(Qt.UserRole)
assert f.seitenfeld_zeigen(999999) is False and not f.seitenfeld.isVisible()
lt7 = next(a for a in f.ein["auftraege"] if a["maschine"] == "LT7")
f.tafel.gewaehlt.emit(lt7["id"])
sf_vorher = f.seitenfeld_id

# ---------------------------------------------------------------- P4 Maschinenansicht
zeile = [z["maschine"] for z in f.balken.zeilen].index("LT7")
y = zeile * f.balken.ZEILE + f.balken.ZEILE / 2
gewaehlt = []
f.balken.gewaehlt.connect(lambda m, k: gewaehlt.append((m, k)))
klick = QMouseEvent(QMouseEvent.MouseButtonPress, QPointF(10, y), QPointF(10, y), Qt.LeftButton, Qt.LeftButton,
                    Qt.NoModifier)
f.balken.mousePressEvent(klick)                                        # Klick auf den Namen „LT7“
assert gewaehlt and gewaehlt[-1][0] == "LT7" and isinstance(gewaehlt[-1][1], D), gewaehlt
mo = gewaehlt[-1][1]
assert f.woche == ("LT7", mo)
assert f.seitenfeld_id == sf_vorher and f.seitenfeld.isVisible()        # Neuaufbau der Liste wechselt es nicht
titel = f.details_titel.text()
assert f"KW {mo.isocalendar()[1]}" in titel and "Kapazität" in titel and "geplant" in titel, titel
kopf = [f.details.horizontalHeaderItem(c).text() for c in range(f.details.columnCount())]
assert kopf[:5] == ["Auftragsnummer", "Kunde", f"Laserzeit KW {mo.isocalendar()[1]}", "Start", "Ende"], kopf
assert kopf[7] == "Terminrisiko" and f.details.verticalHeader().isVisible()
reihe = [f.details.item(i, 0).text() for i in range(f.details.rowCount())]
soll = [a["nummer"] for a in rechnung.arbeitsliste(f.ein, "LT7")
        if any(mo <= t <= mo + datetime.timedelta(days=6) for t, _v, _b in a["stuecke"])]
assert reihe == soll and reihe, (reihe, soll)
assert f.details.item(0, 3).text()[:2] in F.WOCHENTAG and ":" in f.details.item(0, 3).text()
f.woche_waehlen(None, None)                                            # zurück: Spalten wie bisher
assert f.details.horizontalHeaderItem(2).text() == "Maschine" and not f.details.verticalHeader().isVisible()

f.close()
db.schliessen()
print("test_auslastung_design_p5: alle Prüfungen bestanden")
