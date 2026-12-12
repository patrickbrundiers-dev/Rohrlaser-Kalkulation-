"""Maschine je Position (MACH-006) über die echte Angebotsoberfläche (Fehleranalyse und Reparatur, Patrick 11.12.2026):

- U1 Spalte „Maschine“ über Weitere Spalten, Auswahl nur aus den Stammdaten (nicht frei tippbar), leer = Kopf
- U2 Auswahl über den Zell-Editor der Positionsliste: in der Datenbank, nach Schließen und Öffnen erhalten, leere
  Zelle zeigt die Maschine des Kopfs (nur Anzeige, gespeichert bleibt leer), abweichende fett
- U3 Liste rechnet je Maschine der Position: Schneidzeit, Nutzlänge (Greiferrest) und Status mit der Maschine der
  Position; Kopf LT7, UPN 200 auf T03: kein FEHLER „Metergewicht“ der LT7, Angebots-Check nicht blockiert
- U4 Reihenfolge, Kopie, Maschinenwechsel nach dem Optimieren (Ergebnis veraltet), zurück auf leer
- U5 unbekannte Maschine: FEHLER mit Namen in Liste und Check, nie still die Kopfmaschine

Aufruf: python tests/test_maschine_position_ui.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox, QStyleOptionViewItem  # noqa: E402

from rohrlaser import angebot_check, pdf, position_kopie, rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.No))


def ok(t):
    print("OK    ", t)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
(tmp / "Daten").mkdir()
db = Datenbank(tmp / "Daten" / "rohrlaser.db")
f = Hauptfenster(db, tmp, stumm=True)
f.resize(1920, 1040)
k = db.kontext()
assert {"T03", "T11", "LT7"} <= set(k.maschinen)
RR = dict(profil_id="RR 42,4x2,0", werkstoff_id="S235-10219", laenge=1000, stueck=10, schneidweg=200, einstiche=1)


def spalte(s):
    m = s.pos_modell
    return next(c for c in range(m.columnCount()) if m.name(c) == "maschine")


def zeile(s, artikel):
    return next(r for r, p in enumerate(s.pos_modell.daten) if p.get("artikel") == artikel)


def waehlen(s, artikel, text):
    """Wie der Benutzer: Zell-Editor der Positionsliste öffnen, Eintrag wählen, bestätigen."""
    v, c = s.pos_ansicht, spalte(s)
    idx = v.model().index(zeile(s, artikel), c)
    assert idx.flags() & Qt.ItemIsEditable
    d = v.itemDelegateForIndex(idx)
    ed = d.createEditor(v.viewport(), QStyleOptionViewItem(), idx)
    assert isinstance(ed, QComboBox)
    d.setEditorData(ed, idx)
    i = ed.findText(text)
    assert i >= 0, (text, [ed.itemText(j) for j in range(ed.count())])
    ed.setCurrentIndex(i)
    d.setModelData(ed, v.model(), idx)
    app.processEvents()
    return ed


def db_maschinen(a):
    return {p["artikel"]: p.get("maschine") for p in db.positionen(a)}


# ------------------------------------------------------------------ U1 + U2
a = db.angebot_neu(dict(nummer="A-MASCH-UI", kunde="Test (erfunden)", kundennr="1", maschine="T03", stange=6000))
for pos, art in ((10, "A"), (20, "B"), (30, "C")):
    db.position_neu(a, dict(RR, pos=pos, artikel=art))
f.alles_neu_laden()
s = f.angebot_oeffnen(a)
app.processEvents()
c = spalte(s)
assert s.pos_modell.headerData(c, Qt.Horizontal) == "Maschine"
assert s.pos_ansicht.isColumnHidden(c)          # ohne Wert ausgeblendet, über Weitere Spalten
s.spalte_waehlen("maschine", True)
app.processEvents()
assert not s.pos_ansicht.isColumnHidden(c)
ed = waehlen(s, "B", "LT7")
assert not ed.isEditable()
assert [ed.itemText(i) for i in range(ed.count())] == ["", "LT7", "T03", "T11"]
waehlen(s, "C", "T11")
assert db_maschinen(a) == {"A": None, "B": "LT7", "C": "T11"}
ok("U1 Spalte „Maschine“ über Weitere Spalten, Auswahl nur aus den Stammdaten (leer, LT7, T03, T11)")

f.angebot_schliessen(a)
app.processEvents()
s = f.angebot_oeffnen(a)
app.processEvents()
m, c = s.pos_modell, spalte(s)
assert not s.pos_ansicht.isColumnHidden(c)      # mit Werten wieder sichtbar
anzeige = {p["artikel"]: m.index(r, c).data() for r, p in enumerate(m.daten)}
assert anzeige == {"A": "T03", "B": "LT7", "C": "T11"}, anzeige
assert m.index(zeile(s, "A"), c).data(Qt.ItemDataRole.EditRole) in (None, "")       # gespeichert bleibt leer
assert db_maschinen(a) == {"A": None, "B": "LT7", "C": "T11"}
fett = m.index(zeile(s, "B"), c).data(Qt.ItemDataRole.FontRole)
assert isinstance(fett, QFont) and fett.bold() and m.index(zeile(s, "A"), c).data(Qt.ItemDataRole.FontRole) is None
assert "LT7 statt T03" in m.index(zeile(s, "B"), c).data(Qt.ItemDataRole.ToolTipRole)
ok("U2 Auswahl im Zell-Editor gespeichert, nach Schließen/Öffnen erhalten; leer zeigt T03 (nur Anzeige), "
   "abweichend fett")

# ------------------------------------------------------------------ U3 Liste je Maschine der Position
zt = {p["artikel"]: m.zeiten[r] for r, p in enumerate(m.daten)}
for art, mid in (("A", "T03"), ("B", "LT7")):
    kp = dict(s.kopf, maschine=mid)
    p = s.positionen[zeile(s, art)]
    w = rechnen.position_werte(dict(p, maschine=None), kp, s.k, s.tabellen)
    soll = rechnen.schneidzeit(dict(p, maschine=None), kp, w.get("wand_schneiden"), s.tabellen, s.k)[2]
    assert zt[art] == soll, (art, zt[art], soll)
    assert m.werte[zeile(s, art)]["nutz"] == w["nutz"]
assert zt["A"] != zt["B"]
assert m.werte[zeile(s, "A")]["nutz"] != m.werte[zeile(s, "B")]["nutz"]      # Greiferrest T03 142 / LT7 120 mm
ok(f"U3 Schneidzeit je Teil in der Liste mit der Maschine der Position (T03 {zt['A']:.2f} s, LT7 {zt['B']:.2f} s), "
   "Nutzlänge mit deren Greiferrest")

a2 = db.angebot_neu(dict(nummer="A-MASCH-UI-2", kunde="Test (erfunden)", kundennr="1", maschine="LT7", stange=6000))
db.position_neu(a2, dict(RR, pos=10, artikel="KLEIN"))
db.position_neu(a2, dict(RR, pos=20, artikel="GROSS", profil_id="UPN 200", schneidweg=600))
f.alles_neu_laden()
s2 = f.angebot_oeffnen(a2)
app.processEvents()
st = s2.pos_modell.status[zeile(s2, "GROSS")]
assert st.startswith("FEHLER") and "Metergewicht" in st, st         # auf der LT7 (max. 23 kg/m) nicht möglich
s2.spalte_waehlen("maschine", True)
waehlen(s2, "GROSS", "T03")
assert s2.optimieren()
app.processEvents()
m2 = s2.pos_modell
st = m2.status[zeile(s2, "GROSS")]
assert not st.startswith("FEHLER"), st
assert m2.werte[zeile(s2, "GROSS")]["eingeplant"] == 10
assert {x.get("maschine") for x in s2.ergebnis["stangen"]} == {None, "T03"}
punkte = s2.freigabe_punkte()
assert not any(p.art == angebot_check.FEHLER for p in punkte), [(p.art, p.text) for p in punkte]
ok(f"U3 Kopf LT7, UPN 200 auf T03: Status „{st[:30]}“ statt FEHLER Metergewicht der LT7, Angebots-Check "
   "nicht blockiert")

zeilen_k, summen_k = rechnen.kalkulation(s2.kopf, s2.positionen, s2.ergebnis, s2.k, s2.tabellen, s2.einst)
kalk_m = {z.get("artikel"): z.get("maschine") for z in s2.kalk.zeilen if z}
assert kalk_m == {"KLEIN": "LT7", "GROSS": "T03"}, kalk_m
assert "Maschinen: LT7: 1 Position" in s2.kalk_info.text() and "T03: 1 Position" in s2.kalk_info.text()
assert pdf._maschinen_text(s2.kopf, summen_k, s2.positionen) == "LT7 · T03: Pos. 20"
assert pdf._maschinen_text(s.kopf, dict(maschinen=["T03"]), s.positionen) == "T03"
ok(f"U3 Kalkulation zeigt die Maschine je Position und „{s2.kalk_info.text().splitlines()[-1]}“, "
   "Kalkulations-PDF: „LT7 · T03: Pos. 20“")

# ------------------------------------------------------------------ U4 Reihenfolge, Kopie, Wechsel, zurück
s = f.angebot_oeffnen(a)
app.processEvents()
ids = {p["artikel"]: p["id"] for p in db.positionen(a)}
db.position_aendern(ids["B"], "pos", 5)                 # Reihenfolge ändern: Maschine bleibt an der Position
s.neu_laden()
app.processEvents()
assert s.positionen[zeile(s, "B")]["pos"] == 5 and db_maschinen(a)["B"] == "LT7"
assert s.pos_modell.index(zeile(s, "B"), spalte(s)).data() == "LT7"
paare, _ = position_kopie.kopien(s.positionen, [(position_kopie.EINZEL, [zeile(s, "B")])], s.positionen, gleiches=True)
assert paare[0][1]["maschine"] == "LT7"
assert s.optimieren()
app.processEvents()
assert s.stand_optimierung() == "aktuell"
waehlen(s, "C", "LT7")
assert db_maschinen(a)["C"] == "LT7" and s.stand_optimierung().startswith("VERALTET")
assert s.optimieren()
app.processEvents()
assert {x.get("maschine") for x in s.ergebnis["stangen"]} == {None, "LT7"}
waehlen(s, "B", "")
waehlen(s, "C", "")
assert db_maschinen(a) == {"A": None, "B": None, "C": None}
assert s.optimieren()
app.processEvents()
assert {x.get("maschine") for x in s.ergebnis["stangen"]} == {None}
ok("U4 Reihenfolge und Kopie behalten die Maschine, Wechsel nach dem Optimieren macht das Ergebnis veraltet, "
   "zurück auf leer: keine eigene Maschinengruppe mehr")

# ------------------------------------------------------------------ U4b Konturklassen je Maschine der Position
KONT = "A:42,4x140; E:42,4x140; 4x12,6; 8x25,1; 12x37,7; 18x56,5; 25x78,5; 30x94,2"
lt7_zeile = next(z for z in db.zeilen("maschinen") if z["maschinen_id"] == "LT7")
db.aendern("maschinen", lt7_zeile["id"], "kontur_klein", 15.0)
db.aendern("maschinen", lt7_zeile["id"], "kontur_mittel", 60.0)
a3 = db.angebot_neu(dict(nummer="A-MASCH-UI-3", kunde="Test (erfunden)", kundennr="1", maschine="T03", stange=6000))
db.position_neu(a3, dict(RR, pos=10, artikel="K-T03", konturen=KONT, einstiche=8))
db.position_neu(a3, dict(RR, pos=20, artikel="K-LT7", konturen=KONT, einstiche=8, maschine="LT7"))
f.alles_neu_laden()
s3 = f.angebot_oeffnen(a3)
app.processEvents()
kg = {p["artikel"]: p["kontur_grenzen"] for p in db.positionen(a3)}
assert kg["K-T03"].startswith("10/50") and kg["K-LT7"].startswith("15/60"), kg
s3.neu_laden()                     # erneutes Laden teilt nicht wieder mit dem Kopf ein
app.processEvents()
assert {p["artikel"]: p["kontur_grenzen"] for p in db.positionen(a3)} == kg
db.aendern("maschinen", lt7_zeile["id"], "kontur_klein", 10.0)
db.aendern("maschinen", lt7_zeile["id"], "kontur_mittel", 50.0)
ok(f"U4b Konturklassen beim Öffnen je Maschine der Position: T03 {kg['K-T03']}, LT7 {kg['K-LT7']}")

# ------------------------------------------------------------------ U5 unbekannte Maschine
db.position_aendern(ids["C"], "maschine", "XY9")         # z. B. Maschine aus den Stammdaten entfernt
s.neu_laden()
app.processEvents()
m, r = s.pos_modell, zeile(s, "C")
assert m.status[r] == "FEHLER: Maschine XY9 unbekannt", m.status[r]
assert m.index(r, spalte(s)).data() == "XY9"
assert "nicht in den Stammdaten" in m.index(r, spalte(s)).data(Qt.ItemDataRole.ToolTipRole)
assert s.optimieren() is not None
app.processEvents()
assert any("XY9" in (x.get("grund") or "") for x in s.ergebnis.get("fehler") or ())
punkte = s.freigabe_punkte()
assert any(p.art == angebot_check.FEHLER and "XY9" in p.text for p in punkte)
ok("U5 unbekannte Maschine: FEHLER mit Namen in Liste, Optimierung und Angebots-Check, kein Rückfall auf T03")

print("Alle Prüfungen bestanden.")
