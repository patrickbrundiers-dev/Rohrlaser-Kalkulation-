"""C-2026-010 Paket B: Hauptansicht des Reiters Staffeln.

1. Stufentabelle mit € je Einheit, Selbstkosten, Gewinn, Marge = staffel_vergleich.betraege (ein Gewinn-Begriff, U-05).
2. Kennzahlenkopf: Stufen, aktuell, veraltet, Fehler, Spannen (U-06).
3. Kostenmatrix: bis 8 Stufen alle, ab 9 nur Stufe 1 + markierte, Haken zeigt alle; Einsparung über alle (U-03).
4. Staffelkurve: Beschriftung bei engen Punkten ausgedünnt, Tooltip am Punkt (U-04).
5. Knopf „Staffelpreise rechnen“ rechnet nur Veraltetes, Menü „Alle Stufen neu rechnen“ alles (U-08).
6. Zustand je Stufe „wird gerechnet …“ / „VERALTET – Berechnung abgebrochen“ (U-10).
7. Anzeige rechnet nichts neu (Mengenlauf gesperrt beim Füllen).

Aufruf: python tests/test_staffel_2_0_ansicht.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import beispiel_angebot  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import staffeln  # noqa: E402
from rohrlaser import staffel_vergleich as sv  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.staffel_seite import (GEWINN, JE_EINHEIT, MARGE, MATRIX_MAX, PRUEFUNG, SELBST, Vergleich,  # noqa: E402
                                     _pct, _z)


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db, dict(nummer="2026-00042"))
for st in db.staffel_stufen(aid):
    db.staffel_stufen_loeschen([st["id"]])
ids = []
for i, m in enumerate((10, 20, 30, 40, 50, 60, 70, 80, 90, 100)):
    sid = db.staffel_stufe_neu(aid, dict(bezeichnung=f"S{m}"))
    db.staffel_neu(aid, dict(schluessel="10", menge=m, stufe_id=sid))
    if i == 1:                                       # Stufe 2 mit zwei Mengenzeilen
        db.staffel_neu(aid, dict(schluessel="Rahmen", menge=2, stufe_id=sid))
    ids.append(sid)
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(aid)
assert s.optimieren()
s.neu_laden()
s.staffelpreise_rechnen()
seite = s.st_seite

# ------------------------------------------------------------------ 7 Anzeige rechnet nichts
gesperrt = staffeln.stufe_lauf
staffeln.stufe_lauf = lambda *a, **k: (_ for _ in ()).throw(AssertionError("Anzeige rechnet nicht neu"))
seite.stand()
seite.ansicht.setCurrentIndex(seite.modell.index(4, 0))
seite.matrix_alle.setChecked(True)
seite.matrix_alle.setChecked(False)
staffeln.stufe_lauf = gesperrt
ok("Tabelle, Kennzahlen und Matrix füllen sich ohne Mengenlauf")

# ------------------------------------------------------------------ 1 Spalten = Vergleich
m = seite.modell
for r, st in enumerate(m.daten):
    b, _ = sv.betraege([z for z in seite.zeilen if z.get("stufe") == st["id"]])
    assert b is not None
    assert m.text(r, SELBST) == _z(b["herstell"]) and m.text(r, GEWINN) == _z(b["gewinn"])
    assert m.text(r, MARGE) == _pct(b["marge"])
    z = [x for x in seite.zeilen if x.get("stufe") == st["id"]]
    if len(z) == 1:
        assert m.text(r, JE_EINHEIT) == _z(z[0]["preis_einheit"], 3 if z[0]["preis_einheit"] < 1 else 2)
    else:
        assert m.text(r, JE_EINHEIT) == "mehrere" and "Satz Rahmen" in m.data(m.index(r, JE_EINHEIT), 3)
assert "Mindestpreis" in m.data(m.index(0, GEWINN), 3)
assert seite.baum.zeile("gewinn_gesamt") is not None
ok("Stufentabelle: € je Einheit, Selbstkosten, Gewinn und Marge wie im Reiter Vergleich")

# ------------------------------------------------------------------ 2 Kennzahlen
k = seite.kennzahlen.stand
assert k["Stufen"] == "10" and k["Aktuell"] == "10" and k["Veraltet"] == "0" and k["Fehler"] == "0", k
assert " – " in k["Gesamt netto"] and k["Marge"].endswith("%"), k
ok(f"Kennzahlenkopf: {k}")

# ------------------------------------------------------------------ 3 Matrix
assert len(seite.modell.daten) > MATRIX_MAX and seite.matrix_alle.isVisibleTo(seite)
assert seite.baum.columnCount() == 1 + 2 * 2, seite.baum.columnCount()     # Stufe 1 + markierte (1 Zeile)
assert "Stufe 5" in seite.baum.headerItem().text(3)
seite.matrix_alle.setChecked(True)
assert seite.baum.columnCount() == 1 + 2 * 11
einsparung_alle = {z["stufe"]: z.get("einsparung") for z in seite.zeilen}
seite.matrix_alle.setChecked(False)
assert {z["stufe"]: z.get("einsparung") for z in seite.zeilen} == einsparung_alle
ok("Kostenmatrix ab 9 Stufen: Stufe 1 + markierte, Haken zeigt alle; Einsparung gleich")

# ------------------------------------------------------------------ 4 Kurve
assert Vergleich.jeder(20, 50) == 3 and Vergleich.jeder(80, 50) == 1
v = seite.vergleich
v.resize(300, 200)
k0, _, pk = v.punkte(v.width(), v.height())[0]
px, py, menge, wert = pk[-1]
assert v.tipp(px, py).endswith(f"{_z(wert)} €") and _z(menge, 0) in v.tipp(px, py)
assert v.tipp(-50, -50) == v.toolTip()
v.grab()                                             # zeichnet ohne Fehler
ok("Staffelkurve: ausgedünnte Beschriftung, Tooltip am Punkt")

# ------------------------------------------------------------------ 5 Knopf
knopf = seite.knoepfe["Staffelpreise rechnen"]
assert [a.text() for a in knopf.menu().actions()] == ["Alle Stufen neu rechnen"]
aufrufe = []
alt_rechnen = seite.rechnen
seite.rechnen = lambda alle=True: aufrufe.append(alle)
knopf.click()
assert aufrufe == [], "alles aktuell: kein Lauf"
db.position_aendern(next(p for p in s.positionen if str(p["pos"]) == "10")["id"], "stueck", 7)
s.neu_laden()
assert seite.anzahl_veraltet()
seite._timer.stop()
knopf.click()
assert aufrufe == [False]
knopf.menu().actions()[0].trigger()
assert aufrufe == [False, True]
seite.rechnen = alt_rechnen
ok("Knopf rechnet nur Veraltetes, Menü alle Stufen")

# ------------------------------------------------------------------ 6 Zustand je Stufe
seite.stand()
r = next(r for r in range(m.rowCount()) if m.text(r, PRUEFUNG).startswith("VERALTET"))
seite._laeuft = True
assert m.text(r, PRUEFUNG) == "wird gerechnet …"
seite._laeuft = False
seite.abgebrochen = True
assert m.text(r, PRUEFUNG) == "VERALTET – Berechnung abgebrochen"
seite.abgebrochen = False
seite.rechnen(alle=False)
assert not seite.anzahl_veraltet() and not m.text(r, PRUEFUNG).startswith(("VERALTET", "wird"))
ok("Zustand je Stufe: wird gerechnet / abgebrochen / aktuell")

fenster.close()
print("OK: Hauptansicht Staffeln (C-2026-010 Paket B)")
