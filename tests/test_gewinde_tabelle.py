"""Gewinde-Tabelle im Zusatzarbeiten-Fenster (Plan Gewinde mit Zeiten 16.12.2026, P3):
- eine Position: Gewinde als Zeilen (Größe, Anzahl, Verfahren, Länge, Zeit, Preis, nach dem Schweißen)
- der Text „Gewinde geprüft“ folgt der Tabelle, die Gewindeliste wird mit OK gespeichert
- Zeit je Gewinde gerechnet (Platzhalter), Preis von Hand geht in die Summe, Hinweis Preis unter Zeit × Stundensatz
- mehrere Positionen: weiter das Textfeld (ergänzen), keine Tabelle
- GewindeTabelle ist eigenständig nutzbar (gemeinsames Fenster Zusatzarbeiten)

Aufruf: python tests/test_gewinde_tabelle.py
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import gewinde as gw, rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.gewinde_tabelle import (GROESSE, PREIS, SCHWEISSEN, TEIL, VERFAHREN, ZEIT,  # noqa: E402
                                       GewindeTabelle)
from rohrlaser.zusatz_dialog import ZusatzDialog  # noqa: E402


def ok(t):
    print("OK    ", t)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "a" / "rohrlaser.db")
a = db.angebot_neu(dict(kunde="Test", skonto=0))
db.position_neu(a, dict(pos=10, artikel="A", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=500,
                        stueck=10, schneidweg=200, einstiche=2, gewinde="4xM8; 2xM6"))
db.position_neu(a, dict(pos=20, artikel="B", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=500,
                        stueck=4, schneidweg=200, einstiche=2))
fenster = Hauptfenster(db, stumm=True)
seite = fenster.angebot_oeffnen(a)
p = seite.positionen[0]

# --- eine Position: Tabelle statt Textfeld ------------------------------------------------------------------------
dlg = ZusatzDialog(seite, p, 1, seite.k, seite.tabellen)
t = dlg.gewinde_tabelle
assert t is not None and t.tabelle.rowCount() == 2, t.tabelle.rowCount()
assert [z["groesse"] for z in t.liste()] == ["M8", "M6"] and all(z["verfahren"] == gw.SCHNEIDEN for z in t.liste())
assert t.text() == "4xM8; 2xM6"
w = t.tabelle.cellWidget
soll_m8 = gw.zeit_je_gewinde(dict(groesse="M8", verfahren=gw.SCHNEIDEN), 3.0, "Stahl", None, seite.tabellen["gewinde"],
                             seite.tabellen["einstellungen"])
assert w(0, ZEIT).placeholderText() == rechnen.zahl(soll_m8, 1), (w(0, ZEIT).placeholderText(), soll_m8)
assert w(0, TEIL).text() == f"{rechnen.zahl(4 * soll_m8, 1)} s"
ok("eine Position: Gewinde als Zeilen, Zeit je Gewinde gerechnet (Platzhalter) und je Teil")

# Verfahren, Anzahl, neue Zeile: Text folgt, Summe mit Preis von Hand
w(1, VERFAHREN).setCurrentText(gw.FORMEN)
r = t.zeile_neu(dict(groesse="M6", anzahl=1))
assert dlg.gewinde.text() == "4xM8; 3xM6", dlg.gewinde.text()
preis_m8 = next(g["preis"] for g in seite.tabellen["gewinde"] if g["gewinde"] == "M8")
preis_m6 = next(g["preis"] for g in seite.tabellen["gewinde"] if g["gewinde"] == "M6")
assert f"{rechnen.zahl(4 * preis_m8 + 3 * preis_m6)} €" in t.summe.text(), t.summe.text()
w(0, PREIS).setText("2,50")
assert f"{rechnen.zahl(4 * 2.5 + 3 * preis_m6)} €" in t.summe.text(), t.summe.text()
w(r, SCHWEISSEN).setChecked(True)
assert "an der Baugruppe" in t.summe.text()
dlg._ok()
assert dlg.result() and dlg.ergebnis[0] == "4xM8; 3xM6", dlg.ergebnis
li = gw.lesen(dlg.gewinde_liste)
assert [(z["groesse"], z["anzahl"], z["verfahren"], z["preis"], z["nach_schweissen"]) for z in li] == [
    ("M8", 4, gw.SCHNEIDEN, 2.5, False), ("M6", 2, gw.FORMEN, None, False), ("M6", 1, gw.SCHNEIDEN, None, True)], li
ok("Verfahren/Anzahl/Zeile ändern: Text folgt, Preis von Hand in der Summe, Gewindeliste mit OK")

# speichern wie angebot_fenster.zusatzarbeiten: Liste gilt, Zeit mit formen und ohne „nach dem Schweißen“
db.position_aendern(p["id"], "gewinde_liste", dlg.gewinde_liste)
db.position_aendern(p["id"], "gewinde", dlg.ergebnis[0])
seite.neu_laden()
p = seite.positionen[0]
zl = gw.zeilen_mit_zeit(p, seite.k, seite.tabellen)
assert [(z["groesse"], z["verfahren"], z["nach_schweissen"]) for z in zl] == [
    ("M8", gw.SCHNEIDEN, False), ("M6", gw.FORMEN, False), ("M6", gw.SCHNEIDEN, True)], zl
soll = sum(z["teil_s"] for z in zl if not z["nach_schweissen"])
assert abs(gw.zeit_teil(p, seite.k, seite.tabellen) - soll) < 1e-9
assert rechnen.gewinde_preise_position(p) == {"M8": 2.5}
ok("gespeicherte Liste: Zeit je Teil ohne Zeilen nach dem Schweißen, Preis von Hand gilt für die Position")

# erneut öffnen: Zeilen wie gespeichert
dlg = ZusatzDialog(seite, p, 1, seite.k, seite.tabellen)
assert [(z["groesse"], z["verfahren"], z["preis"]) for z in dlg.gewinde_tabelle.liste()] == [
    ("M8", gw.SCHNEIDEN, 2.5), ("M6", gw.FORMEN, None), ("M6", gw.SCHNEIDEN, None)]
# ungültige Eingabe wird abgewiesen
dlg.gewinde_tabelle.tabelle.cellWidget(0, ZEIT).setText("abc")
dlg._ok()
assert not dlg.result() and "Zeit" in dlg.fehler.text(), dlg.fehler.text()
dlg.gewinde_tabelle.tabelle.cellWidget(0, ZEIT).setText("")
dlg.gewinde_tabelle.tabelle.cellWidget(1, PREIS).setText("0,50")
dlg.gewinde_tabelle.tabelle.cellWidget(2, PREIS).setText("0,70")      # zwei M6-Zeilen, zwei Preise
dlg._ok()
assert not dlg.result() and "verschiedene Preise" in dlg.fehler.text(), dlg.fehler.text()
ok("erneut öffnen zeigt die gespeicherten Zeilen; ungültige Zeit abgewiesen")

# --- mehrere Positionen: Textfeld wie bisher ---------------------------------------------------------------------
dlg = ZusatzDialog(seite, seite.positionen[1], 2, seite.k, seite.tabellen)
assert dlg.gewinde_tabelle is None
ok("mehrere Positionen: keine Tabelle, Textfeld ergänzt wie bisher")

# --- eigenständig: Hinweis Preis unter Zeit × Stundensatz -------------------------------------------------------
tab = GewindeTabelle()
tab.setzen(dict(p, gewinde="2xM8", gewinde_liste=None), seite.k, seite.tabellen, seite.kopf)
assert tab.satz and tab.tabelle.rowCount() == 1
tab.tabelle.cellWidget(0, PREIS).setText("0,01")
assert tab.unter_zeit and tab.unter_zeit[0][0] == "M8" and "Preis unter Zeit" in tab.hinweis.text(), tab.hinweis.text()
tab.tabelle.cellWidget(0, PREIS).setText("99")
assert not tab.unter_zeit
tab.tabelle.cellWidget(0, GROESSE).setCurrentText("M6")
assert tab.text() == "2xM6"
tab.tabelle.selectRow(0)
tab.entfernen()
assert tab.text() is None and tab.json() is None
ok("eigenständige Tabelle: Hinweis Preis unter Zeit × Stundensatz, Größe ändern, Zeile entfernen")

# Gewindezeiten aus: Hinweis, keine Zeit in der Summe
tab.setzen(dict(p, gewinde="2xM8", gewinde_liste=None), seite.k,
           dict(seite.tabellen, einstellungen=dict(seite.tabellen["einstellungen"], gewinde_zeiten="nein")))
assert "Zeit" not in tab.summe.text() and "aus" in tab.hinweis.text()
ok("Gewindezeiten aus: nur Preis, Hinweis")

# --- Editoren (P4): Rechtsklick „Gewinde“ im 3D (alle Editoren über zusatz_3d) ---------------------------------
from rohrlaser import baugruppe, vorkalk, zusatz_3d  # noqa: E402
from rohrlaser.angebot import BAUGRUPPE  # noqa: E402
e = zusatz_3d.fragen(None, seite.tabellen["zusatzarbeiten"], "Bohrung Ø6,8", 2,
                     dict(name="Gewinde M8 formen", menge=2), seite.tabellen["gewinde"])
assert e == dict(name="Gewinde", gewinde="M8", verfahren=gw.FORMEN, menge=2, text="aus 3D: Bohrung Ø6,8",
                 quelle=zusatz_3d.QUELLE), e
js, fehlt = zusatz_3d.anwenden(None, [e], seite.tabellen["zusatzarbeiten"])
assert js is None and fehlt == []                   # Gewinde sind keine Zusatzarbeit
q = seite.positionen[1]
text, liste_js = zusatz_3d.gewinde_anwenden(dict(q, gewinde="1xM6"), [e], seite.tabellen["gewinde"])
assert text == "1xM6; 2xM8", text
assert [(z["groesse"], z["verfahren"], z["quelle"]) for z in gw.lesen(liste_js)] == [
    ("M6", gw.SCHNEIDEN, gw.HAND), ("M8", gw.FORMEN, zusatz_3d.QUELLE)]
assert zusatz_3d.gewinde_anwenden(q, [dict(name="Entgraten")], seite.tabellen["gewinde"]) is None
assert seite.zusatz_3d_anwenden(q["id"], [e]).strip() == "1 Gewinde aus dem 3D übernommen."
seite.neu_laden()
assert seite.positionen[1]["gewinde"] == "2xM8" and gw.lesen(seite.positionen[1]["gewinde_liste"])[0]["verfahren"] \
    == gw.FORMEN
ok("Rechtsklick im 3D: „Gewinde M8 formen“ geht in Gewinde geprüft + Gewindeliste, nicht in die Zusatzarbeiten")

# --- Baugruppe: Gewinde „nach dem Schweißen“ = Arbeitsgang Gewindeschneiden (nur Zeit, 0 €/h) -------------------
bg = baugruppe.leer()
teil = dict(seite.positionen[0], bg_knoten=bg["id"], je_knoten=2)
pos = [dict(pos=1, art=BAUGRUPPE, bezeichnung="Gestell", stueck=5, baugruppe=baugruppe.speichern(bg)), teil]
t_bg = gw.nach_schweissen_s(teil, seite.k, seite.tabellen)
assert t_bg > 0
erg = vorkalk.vorkalkulieren(pos[0], pos, seite.tabellen, seite.tabellen["einstellungen"], seite.k)
ag = next(a for a in erg["bg"]["arbeitsgaenge"] if (a.get("vk") or {}).get("art") == vorkalk.GEWINDE)
assert ag["name"] == "Gewindeschneiden" and abs(ag["zeit_min"] - round(2 * t_bg / 60, 4)) < 1e-9, ag
assert ag["satz"] == 0.0 and "satz_id" not in ag and vorkalk.ag_status(ag) == vorkalk.VORSCHLAG
assert baugruppe.arbeitsgang_rechnen(ag, {})["laufend"] == 0
ohne = [pos[0], dict(teil, gewinde_liste=None)]
assert not any((a.get("vk") or {}).get("art") == vorkalk.GEWINDE
               for a in vorkalk.vorkalkulieren(ohne[0], ohne, seite.tabellen, None, seite.k)["bg"]["arbeitsgaenge"])
ok("Baugruppe: Gewinde nach dem Schweißen als Arbeitsgang Gewindeschneiden (Zeit × Stück je BG, Kosten 0)")

# --- Positions-Detail: Zeile Gewinde (Personal) -------------------------------------------------------------
from rohrlaser.positions_detail import zeit_zeilen  # noqa: E402
zz = zeit_zeilen(dict(laser_netto=10.0, laser_brutto=10.0, gewindezeit=17.9))
assert ("Gewinde (Personal)", "17,9 s") == zz[-1][:2], zz
assert not any(t.startswith("Gewinde") for t, *_ in zeit_zeilen(dict(laser_netto=10.0, laser_brutto=10.0)))
ok("Positions-Detail: Gewindezeit je Teil als eigene Zeile")

# --- Rohr-/Blech-Editor: Gewindezeit in den Eigenschaften der Bohrung -------------------------------------------
from rohrlaser import bohrbild as bb, schneidweg as sw  # noqa: E402
from rohrlaser.blech_dialog import BlechDialog  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402
kx = db.kontext()
pr = dict(profil_id="RR 42,4x2,0", werkstoff_id="S235-10219", laenge=500, stueck=10,
          technik=sw.speichern(dict(a={}, b={}, konturen=[dict(art=sw.BOHRUNG, anzahl=4, d=6.8, x=100)])))
sd = SchneidwegDialog(None, pr, kx.profile["RR 42,4x2,0"], dict(maschine="T11", stange=6000), kx, db.tabellen(), db)
sd.editor.waehlen("kontur:0")
ei = sd.editor.eigenschaften
f = ei.felder["Ausführung"]
f.setCurrentIndex(f.findData(bb.GEWINDE_SCHNEIDEN))
f.activated.emit(f.currentIndex())
ei = sd.editor.eigenschaften
soll = gw.zeit_je_gewinde(dict(groesse="M8", verfahren=gw.SCHNEIDEN), 2.0, None, "S235-10219",
                          db.tabellen()["gewinde"], db.tabellen().get("einstellungen") or {})
assert "Gewindezeit" in ei.felder and ei.felder["Gewindezeit"].text().startswith(f"{rechnen.zahl(soll, 1)} s je Gewinde"), \
    ei.felder["Gewindezeit"].text()
f = ei.felder["Ausführung"]
f.setCurrentIndex(f.findData(bb.FLOWDRILL))
f.activated.emit(f.currentIndex())
assert "geformt" in sd.editor.eigenschaften.felder["Gewindezeit"].text()
f = sd.editor.eigenschaften.felder["Ausführung"]
f.setCurrentIndex(f.findData(bb.NUR_LASER))
f.activated.emit(f.currentIndex())
assert "Gewindezeit" not in sd.editor.eigenschaften.felder
bd = BlechDialog(None, db)
be = bd.editor
be.kontur_einfuegen(sw.BOHRUNG)
r = bd.tabelle.rowCount() - 1
be.eigenschaften.felder["Ø d"].setText("6,8")
be.eigenschaften.felder["Ø d"].uebernehmen()
be.waehlen(f"kontur:{r}")
f = be.eigenschaften.felder["Ausführung"]
f.setCurrentIndex(f.findData(bb.GEWINDE_SCHNEIDEN))
f.activated.emit(f.currentIndex())
assert "s je Gewinde (M8 geschnitten" in be.eigenschaften.felder["Gewindezeit"].text()
ok("Rohr- und Blech-Editor: Gewindezeit je Gewinde in den Eigenschaften (schneiden/formen), nur lasern ohne")

# --- Auslastung (P5): Gewindezeit je Größe nach der echten Zeit, nicht nach der Anzahl ---------------------------
from rohrlaser import auslastung_austausch as aa  # noqa: E402
seite.neu_laden()
seite.optimieren()
p0 = seite.positionen[0]
gesamt = gw.zeit_teil(p0, seite.k, seite.tabellen) * p0["stueck"] / 60
zeilen_a = {z["Arbeit"]: z for z in aa.inhalt(db, db.angebot(a)) if z.get("Art") == aa.ZUSATZ and z.get("Pos") == "10"}
je = {}
for zl in gw.zeilen_mit_zeit(p0, seite.k, seite.tabellen):
    if not zl["nach_schweissen"]:
        je[zl["groesse"]] = je.get(zl["groesse"], 0) + zl["teil_s"]
m8 = float(zeilen_a["Gewinde M8"]["Zeit [min]"].replace(",", "."))
m6 = float(zeilen_a["Gewinde M6"]["Zeit [min]"].replace(",", "."))
assert abs(m8 + m6 - gesamt) < 0.15 and abs(m8 / (m8 + m6) - je["M8"] / sum(je.values())) < 0.02, (m8, m6, je)
ok("Auslastung: Gewindezeit je Größe nach der berechneten Zeit verteilt")
fenster.close()
db.schliessen()
print("Alle Tests bestanden.")
