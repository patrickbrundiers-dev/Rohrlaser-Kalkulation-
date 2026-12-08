"""C-2026-005 P6-E: Reiter Vergleich im Reiter Staffeln (Auftrag P6 Teil 10, Testfall 18).

Geprüft wird:
1. Beträge je Stufe = Summe der gespeicherten Mengenzeilen (staffeln.uebersicht), Marge = Gewinn ÷ (Selbstkosten +
   Gewinn); bei einer Zeile genau die Marge der Preisschicht.
2. Unterschied zur Bezugsstufe in € und % (Marge in Prozentpunkten), Bezugsstufe wählbar.
3. Ohne Preis: „–“ mit Grund, nie ein geschätzter oder Teilwert.
4. Nichts wird neu gerechnet (Mengenlauf, rechnen_alle und Kalkulation sind beim Füllen gesperrt).
5. Texte aus dem Kopf der Stufe (Lieferzeit, Lieferbedingungen, Zahlung), Nummer und Status des Einzelangebots;
   ohne Kennung keine Abfrage nach Einzelangeboten.

Aufruf: python tests/test_staffel_vergleich.py
"""
import copy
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
from rohrlaser import rechnen, staffeln  # noqa: E402
from rohrlaser import staffel_vergleich as sv  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.stammdaten import zahl_als_text  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db, dict(nummer="2026-00042"))
for st in db.staffel_stufen(aid):                     # nur die beiden Stufen dieses Tests
    db.staffel_stufen_loeschen([st["id"]])
s1 = db.staffel_stufe_neu(aid, dict(bezeichnung="Serie 72"))
db.staffel_stufe_kopf_setzen(s1, dict(zahlungsziel=14, lieferzeit_art="Wochen", lieferzeit_wert=6,
                                      lieferzeit_zusatz="Teillieferung möglich"))
db.staffel_neu(aid, dict(schluessel="Rahmen", menge=6, stufe_id=s1))
db.staffel_neu(aid, dict(schluessel="10", menge=72, stufe_id=s1))
s2 = db.staffel_stufe_neu(aid, dict(bezeichnung="Serie 150"))
db.staffel_neu(aid, dict(schluessel="10", menge=150, stufe_id=s2))
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(aid)
assert s.optimieren()
s.neu_laden()
s.staffelpreise_rechnen()
seite = s.st_seite
seite.stand()

aufrufe = []
_ea = db.staffel_einzelangebote
db.staffel_einzelangebote = lambda i: (aufrufe.append(i), _ea(i))[1]

# ------------------------------------------------------------------ 4 nichts neu rechnen
gesperrt = {}
for mod, name in ((staffeln, "rechnen_alle"), (staffeln, "stufe_lauf"), (rechnen, "kalkulation")):
    if hasattr(mod, name):
        gesperrt[(mod, name)] = getattr(mod, name)
        setattr(mod, name, lambda *a, **k: (_ for _ in ()).throw(AssertionError("Vergleich rechnet nicht neu")))
daten = seite.vergleich_daten()
seite.ergebnis_reiter.setCurrentWidget(seite.stufen_vergleich)
for (mod, name), f in gesperrt.items():
    setattr(mod, name, f)
assert not aufrufe, "ohne Kennung keine Abfrage nach Einzelangeboten"
ok("Vergleich füllt sich ohne Rechnung (Mengenlauf, rechnen_alle und Kalkulation gesperrt), ohne Einzelangebots-Abfrage")

# ------------------------------------------------------------------ 1 Summen und Marge
zeilen1 = [z for z in seite.zeilen if z.get("stufe") == s1]
zeilen2 = [z for z in seite.zeilen if z.get("stufe") == s2]
assert len(zeilen1) == 2 and len(zeilen2) == 1
zeile = {z["titel"]: z for z in daten["zeilen"]}
assert [sp["id"] for sp in daten["spalten"]] == [s1, s2]
netto1 = sum(staffeln.uebersicht(z)["netto"] for z in zeilen1)
assert abs(zeile["Gesamt netto [€]"]["werte"][0] - netto1) < 1e-9
assert abs(netto1 - sum(z["preis_gesamt"] for z in zeilen1)) < 1e-6
u1 = [staffeln.uebersicht(z) for z in zeilen1]
marge1 = sum(u["gewinn"] for u in u1) / sum(u["herstell"] + u["gewinn"] for u in u1)
assert abs(zeile["Marge"]["werte"][0] - marge1) < 1e-12
assert abs(zeile["Marge"]["werte"][1] - zeilen2[0]["preis"]["marge"]) < 1e-9, "eine Zeile = Marge der Preisschicht"
fert = sum(u["maschine"] + u["personal"] for u in u1)
assert abs(zeile["Fertigung [€]"]["werte"][0] - fert) < 1e-9
assert zeile["Preis je Stück · Pos. 10 [€]"]["werte"] == [zeilen1[[zz["schluessel"] for zz in zeilen1].index("10")]
                                                          ["preis_einheit"], zeilen2[0]["preis_einheit"]]
assert zeile["Preis je Satz · Satz Rahmen [€]"]["werte"][1] is None
assert zeile["Preis je Satz · Satz Rahmen [€]"]["gruende"][1] == "nicht in dieser Stufe"
ok("Beträge = Summe der gespeicherten Mengenzeilen, Marge = Gewinn ÷ Warenwert, Stückpreise je Satz/Position")

# ------------------------------------------------------------------ 2 Unterschiede in € und %
v = seite.stufen_vergleich
assert v.tabelle.columnCount() == 3 and "(Bezug)" in v.tabelle.horizontalHeaderItem(1).text()
n1, n2 = zeile["Gesamt netto [€]"]["werte"]
t = list(v.werte("Gesamt netto [€]").values())
d = n2 - n1
assert "\n" not in t[0], "Bezugsstufe ohne Unterschied"
erwartet = (f"{'+' if d >= 0 else '−'}{zahl_als_text(abs(d), 2)} € · "
            f"{'+' if d >= 0 else '−'}{zahl_als_text(abs(100 * d / n1), 1)} %")
assert t[1].split("\n")[1] == erwartet, (t[1], erwartet)
m = list(v.werte("Marge").values())
dm = zeile["Marge"]["werte"][1] - zeile["Marge"]["werte"][0]
assert m[1].split("\n")[1] == f"{'+' if dm >= 0 else '−'}{zahl_als_text(abs(100 * dm), 1)} Pp.", m[1]
v.bezug.setCurrentIndex(1)
assert "(Bezug)" in v.tabelle.horizontalHeaderItem(2).text() and v.tabelle.item(0, 2).font().bold()
t = list(v.werte("Gesamt netto [€]").values())
assert "\n" not in t[1] and t[0].split("\n")[1].startswith("+" if n1 >= n2 else "−")
assert sv.unterschied(110.0, 100.0, sv.EURO) == (10.0, 0.1) and sv.unterschied(65.0 - 1e-12, 65.0, sv.EURO) == (0.0, 0.0) and sv.unterschied(None, 100.0, sv.EURO) == (None, None)
ok("Unterschied zur Bezugsstufe in € und % (Marge in Prozentpunkten), Bezugsstufe wählbar")

# ------------------------------------------------------------------ 3 ohne Preis: „–“ mit Grund
kaputt = [copy.deepcopy(z) for z in seite.zeilen]
for z in kaputt:
    if z.get("stufe") == s1 and z.get("schluessel") == "Rahmen":
        z.update(preis=None, preis_einheit=None, preis_gesamt=None, hinweis="FEHLER: Profil fehlt im Stamm")
st = list(seite._daten())
d3 = sv.vergleich(st, kaputt, {}, {})
z3 = {z["titel"]: z for z in d3["zeilen"]}
for titel in ("Gesamt netto [€]", "Selbstkosten [€]", "Gewinn [€]", "Marge", "Material [€]", "Fracht [€]"):
    assert z3[titel]["werte"][0] is None and "Profil fehlt" in z3[titel]["gruende"][0], titel
    assert z3[titel]["werte"][1] is not None
assert z3["Preis je Stück · Pos. 10 [€]"]["werte"][0] is not None, "die bepreiste Zeile bleibt je Einheit sichtbar"
v.setzen(d3)
assert list(v.werte("Gesamt netto [€]").values())[0].startswith("–  Satz Rahmen: FEHLER")
assert list(v.werte("Gesamt netto [€]").values())[1].count("\n") == 0, "kein Unterschied zu einem fehlenden Wert"
ok("ohne Preis: „–“ mit Grund, kein Teilwert, kein Unterschied gegen einen fehlenden Wert")

# ------------------------------------------------------------------ 5 Texte, Einzelangebot
z = {x["titel"]: x for x in seite.vergleich_daten()["zeilen"]}
assert z["Lieferzeit"]["werte"][0] == "ca. 6 Wochen nach Auftragseingang", z["Lieferzeit"]["werte"]
assert z["Lieferbedingungen"]["werte"][0] == "Teillieferung möglich"
assert z["Zahlung"]["werte"][0].startswith("14 Tage netto")
assert z["Status"]["werte"] == ["im Hauptangebot", "im Hauptangebot"] and z["Einzelangebot"]["werte"] == ["–", "–"]
r = next(i for i, x in enumerate(seite.modell.daten) if x["id"] == s1)
seite.ansicht.setCurrentIndex(seite.modell.index(r, 0))
assert seite.einzelangebot_erstellen(oeffnen=False)
aufrufe.clear()
z = {x["titel"]: x for x in seite.vergleich_daten()["zeilen"]}
assert len(aufrufe) == 1, "eine Abfrage für alle Stufen"
assert z["Einzelangebot"]["werte"] == ["2026-00042-S1", "–"] and z["Status"]["werte"] == ["Entwurf", "im Hauptangebot"]
assert seite.stufen_vergleich.daten["spalten"][0]["titel"].startswith("Stufe 1 · -S1")
ok("Lieferzeit, Lieferbedingungen, Zahlung der Stufe; Nummer und Status des Einzelangebots mit einer Abfrage")
db.schliessen()
print("test_staffel_vergleich OK")
