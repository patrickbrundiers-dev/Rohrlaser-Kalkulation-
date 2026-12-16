"""Zusatzarbeiten je Staffel (Patrick 16.12.2026), Oberfläche:

1. Zusatz-Dialog der Position: Spalten „Preis nach Menge“ und „Fix je Auftrag“ (speichern, wieder laden, Fehler,
   gesperrt bei €/h, s/Stück, €/Angebot); € je Teil zeigt den Staffelpreis bei der Menge der Position.
2. Fenster der Stufe, Reiter Einstellungen → Zusatzarbeiten: Preis der Stufe speichern, Preis ändert sich nur in
   dieser Stufe, Speichern ohne Änderung lässt alles bitgleich (auch 0,1234567 €).
3. Fenster „Zusatzarbeiten je Stufe“: Einfügen aus der Zwischenablage, Speichern rechnet die geänderten Stufen.
4. Reiter Angebotsdaten der Stufe: Menge und Preis der allgemeinen Zusatzarbeiten je Stufe.

Aufruf: python tests/test_zusatz_staffel_ui.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import staffeln, zusatz_global  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.staffel_seite import StufeDialog  # noqa: E402
from rohrlaser.staffel_zusatz import ANGEBOT, PREIS, VORN, ZusatzMatrixDialog  # noqa: E402
from rohrlaser.zusatz_dialog import FIX, STAFFEL, ZusatzDialog, gemeinsam, staffel_pruefen, zusammenfuehren  # noqa: E402

ZP = staffeln.ZUSATZ_PREISE


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
aid = beispiel_angebot.anlegen(db)
for p in db.positionen(aid):
    db.position_felder(p["id"], {"zusatz": json.dumps([dict(name="Entgraten", menge=None, preis=0.8, text=None),
                                                       dict(name="Feuerverzinken", menge=None, preis=None, text=None)])})
s = fenster.angebot_oeffnen(aid)
assert s.optimieren()

# ------------------------------------------------------------------ 1 Zusatz-Dialog der Position
assert staffel_pruefen(" ", "x") is None
assert staffel_pruefen("ab 1 = 2,50; 100: 1.8\nab 500=1,2", "x") == "ab 1 = 2,5; ab 100 = 1,8; ab 500 = 1,2"
for falsch in ("ab 1.000 = 1,2", "ab zehn = 1"):
    try:
        staffel_pruefen(falsch, "x")
        raise AssertionError(falsch)
    except ValueError:
        pass
p0 = s.positionen[0]
dlg = ZusatzDialog(s, p0, 1, s.k, s.tabellen)
r = next(i for i in range(dlg.tabelle.rowCount()) if dlg.tabelle.cellWidget(i, 0).currentText() == "Entgraten")
assert dlg.tabelle.cellWidget(r, STAFFEL).isEnabled() and dlg.tabelle.cellWidget(r, FIX).isEnabled()
assert [set(x) for x in json.loads(dlg.werte()[1])] == [{"name", "menge", "preis", "text", "stand"}] * 2  # wie bisher
dlg.tabelle.cellWidget(r, STAFFEL).setText("ab 1 = 0,9; ab 2 = 0,5")
dlg.tabelle.cellWidget(r, FIX).setText("40")
e = json.loads(dlg.werte()[1])[0]
assert e["preis_staffel"] == "ab 1 = 0,9; ab 2 = 0,5" and e["fix"] == 40.0, e
erwartet = f"{0.5 + 40 / p0['stueck']:.2f}".replace(".", ",") + " €"      # Staffelpreis + Fix je Stück
assert dlg.tabelle.cellWidget(r, 4).text() == erwartet, dlg.tabelle.cellWidget(r, 4).text()
assert "0,5 € je Einheit" in dlg.tabelle.cellWidget(r, STAFFEL).toolTip()
dlg.tabelle.cellWidget(r, FIX).setText("-1")
try:
    dlg.werte()
    raise AssertionError("negativer Fixbetrag")
except ValueError:
    pass
dlg.tabelle.cellWidget(r, FIX).setText("")
dlg.tabelle.cellWidget(r, STAFFEL).setText("ab x")
try:
    dlg.werte()
    raise AssertionError("unlesbare Staffel")
except ValueError as f:
    assert "Preis nach Menge" in str(f)
e2 = dict(e, preis_staffel="ab 1 = 0,7")
dlg2 = ZusatzDialog(s, dict(p0, zusatz=json.dumps([e2])), 1, s.k, s.tabellen)
r2 = 0
assert dlg2.tabelle.cellWidget(r2, STAFFEL).text() == "ab 1 = 0,7" and dlg2.tabelle.cellWidget(r2, FIX).text() == "40"
r3 = dlg2.zeile_neu()
dlg2.tabelle.cellWidget(r3, 0).setCurrentText("Senken")
assert not dlg2.tabelle.cellWidget(r3, STAFFEL).isEnabled() or dlg2.tabelle.cellWidget(r3, 1).text() not in (
    "€/h", "s/Stück", "€/Angebot")
# Mehrfachauswahl: die neuen Felder zählen beim Vergleich mit und gehen nicht verloren
ea = dict(name="Entgraten", menge=None, preis=0.8, text=None, preis_staffel="ab 1 = 0,7", fix=40.0)
pa, pb = dict(zusatz=json.dumps([ea])), dict(zusatz=json.dumps([dict(ea, fix=None)]))
assert gemeinsam([pa, pb])[1] == [] and gemeinsam([pa, dict(pa)])[1] == [ea]
vor = gemeinsam([pa, dict(pa)])
assert json.loads(zusammenfuehren(pa, vor, (None, json.dumps([ea])))[1]) == [ea]
assert json.loads(zusammenfuehren(pa, vor, (None, json.dumps([dict(ea, fix=50.0)])))[1])[0]["fix"] == 50.0
assert json.loads(zusammenfuehren(pb, gemeinsam([pa, pb]), (None, None))[1]) == [dict(ea, fix=None)]
# Codex-Review #945: Fix je Auftrag in € je Teil der Vorschau; Unterzeile nennt Fix nicht „Mindestbetrag“
dlg3 = ZusatzDialog(s, dict(p0, zusatz=json.dumps([dict(name="Entgraten", menge=None, preis=0.8, text=None,
                                                         fix=float(p0["stueck"]))])), 1, s.k, s.tabellen)
assert dlg3.tabelle.cellWidget(0, 4).text() == "1,80 €", dlg3.tabelle.cellWidget(0, 4).text()   # 0,80 + Fix/Stück
from rohrlaser.unterzeilen import _zusatz_zeile  # noqa: E402
uz = _zusatz_zeile(dict(name="Entgraten", art="€/Stück", menge=1, preis=0.8, betrag=0.8, teil=1.8, fix_teil=1.0), 2)
assert "Mindestbetrag" not in uz and "Fix je Auftrag" in uz, uz
from rohrlaser.staffel_zusatz import arbeiten  # noqa: E402
pst = [dict(p, zusatz=json.dumps([dict(name="Entgraten", menge=None, preis=None, text=None,
                                       preis_staffel="ab 1 = 0,9; ab 2 = 0,5")])) for p in s.positionen]
a0 = arbeiten(s.kopf, pst, s.k, s.tabellen)[0]
assert a0["preis"] == 0.5 and all(x["preis"] == 0.5 for x in a0["pos"]) and a0["quelle"].startswith("Preisstaffel"), a0
ok("Zusatz-Dialog: Preis nach Menge und Fix je Auftrag speichern/laden, Fehler gemeldet, Staffelpreis in € je Teil")

# ------------------------------------------------------------------ 2 Fenster der Stufe
seite = s.st_seite
sid = seite.aus_angebot()
s.neu_laden()


def stufe(i=sid):
    return next(x for x in seite.modell.daten if x["id"] == i)


def preise(i=sid):
    return {z["schluessel"]: z.get("preis_einheit") for z in seite.zeilen if z.get("stufe") == i}


if seite.anzahl_veraltet():
    seite.rechnen(alle=False)
vorher = preise()
d = StufeDialog(seite, stufe())
zs = d.zusatz_seite
top = zs.zeilen[("Entgraten", None)]
assert top.text(ANGEBOT) == "0,80" and top.text(PREIS) == "" and ("Feuerverzinken", None) in zs.zeilen
assert not top.isExpanded()                       # alle Positionen gleich: zugeklappt
top.setText(PREIS, "0,1234567")
assert zs.werte() == {"Entgraten": {"preis": 0.1234567}}, zs.werte()
assert d.speichern()
assert staffeln.zusatz_preise(stufe())["Entgraten"]["preis"] == 0.1234567
if seite.anzahl_veraltet():
    seite.rechnen(alle=False)
nachher = preise()
assert all(nachher[k_] < vorher[k_] for k_ in vorher), (vorher, nachher)
kopf_alt = stufe()["kopf"]
d = StufeDialog(seite, stufe())
assert d.zusatz_seite.zeilen[("Entgraten", None)].text(PREIS) == "0,1234567"
assert d.speichern() and stufe()["kopf"] == kopf_alt                  # ohne Änderung bitgleich
ok("Fenster der Stufe: Preis 0,1234567 € gespeichert, Stufe billiger, erneutes Speichern bitgleich")

# ------------------------------------------------------------------ 3 Matrix
sid2 = seite.aus_angebot()
s.neu_laden()
m = ZusatzMatrixDialog(seite)
j = next(i for i, st in enumerate(m.stufen) if st["id"] == sid2)
r = next(i for i, (a, _) in enumerate(m.inhalt) if a["name"] == "Entgraten")
assert m.tabelle.item(r, VORN + [st["id"] for st in m.stufen].index(sid)).text() == "0,1234567"
m.tabelle.setCurrentCell(r, VORN + j)
m.tabelle.einfuegen("0,6\n")
assert m.tabelle.item(r, VORN + j).text() == "0,6"
assert m.neue_werte() == {sid2: {"Entgraten": {"preis": 0.6}}}, m.neue_werte()
assert m.speichern()
assert staffeln.zusatz_preise(stufe(sid2)) == {"Entgraten": {"preis": 0.6}}
assert staffeln.zusatz_preise(stufe())["Entgraten"]["preis"] == 0.1234567
assert seite.anzahl_veraltet() == 0
m = ZusatzMatrixDialog(seite)
assert m.neue_werte() == {}
m.tabelle.item(r, VORN + j).setText("zehn")
try:
    m.neue_werte()
    raise AssertionError("keine Zahl")
except ValueError:
    pass
ok("Fenster Zusatzarbeiten je Stufe: Einfügen, Speichern rechnet, ohne Änderung nichts, Fehler bei Text")

# ------------------------------------------------------------------ 4 allgemeine Zusatzarbeiten je Stufe
eg = zusatz_global.neu("Prüfprotokoll", 1, "Stück", 30.0)
db.zusatz_setzen(aid, zusatz_global.SCHLUESSEL, [eg])
s.neu_laden()
d = StufeDialog(seite, stufe())
felder = d.daten_seite.zusatz_werte[eg["id"]]
felder["preis"].setText("12,345")
felder["menge"].setText("2")
assert d.daten_seite.werte()[staffeln.ZUSATZ_GLOBAL] == {eg["id"]: {"menge": 2.0, "preis": 12.345}}
assert d.speichern()
assert staffeln.zusatz_global_stufe(stufe()) == {eg["id"]: {"menge": 2.0, "preis": 12.345}}
d = StufeDialog(seite, stufe())
assert d.daten_seite.zusatz_werte[eg["id"]]["preis"].text() == "12,345"
ok("Angebotsdaten der Stufe: Menge 2 und Preis 12,345 € der allgemeinen Zusatzarbeit gespeichert und geladen")

# ------------------------------------------------------------------ 5 Einzelangebot der Stufe
from rohrlaser import rechnen, staffel_einzelangebot  # noqa: E402
if seite.anzahl_veraltet():
    seite.rechnen(alle=False)
haupt = db.angebot(aid)
k_, tab_ = rechnen.preisbasis_anwenden(haupt, db.kontext(), db.tabellen())
neu = staffel_einzelangebot.erstellen(db, aid, sid, k_, tab_, rechnen.einstellungen_fest(tab_, db.einstellungen()))
ea = db.angebot(neu)
assert ea["zusatz"][ZP] == {"Entgraten": {"preis": 0.1234567}}, ea["zusatz"]
gl = {x["id"]: x for x in zusatz_global.liste(ea)}
assert gl[eg["id"]]["menge"] == 2.0 and gl[eg["id"]]["preis"] == 12.345
ok("Einzelangebot der Stufe: Preise der Stufe und allgemeine Zusatzarbeit (2 × 12,345 €) im neuen Angebot")
print("Alle Prüfungen Oberfläche Zusatzarbeiten je Staffel bestanden.")
