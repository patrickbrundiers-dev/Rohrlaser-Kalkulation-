"""Rahmen- und Gestellgenerator 2.0, Phase 2 (Patrick 11.12.2026 „Freigeben wie empfohlen“): Editor-Fenster.
- Gestell ohne CAD aufbauen: Knoten und Rohre anlegen, Koordinaten in der Tabelle (Zahl oder Rechnung mit Parameter),
  Verbindungen vorschlagen, Ampel grün, OK liefert Konstruktion und Rohre
- Vorlage laden, Parameter ändern bewegt die Knoten mit
- 3D-Werkzeug: Klick wählt (Strg = dazu), Knoten ziehen entlang einer Achse mit Rasterfang, ein Rückgängig-Schritt;
  echte Mausereignisse auf der 3D-Ansicht; Rechnung in der gezogenen Koordinate wird Zahl (Meldung)
- Rückgängig/Wiederholen, Teilen, Löschen (mit Verbindungen), Befund anklicken wählt das Rohr, rot sperrt OK
- kleines Fenster und Software-3D (QPainter ohne OpenGL)

Aufruf: python tests/test_konstruktion_editor.py
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialogButtonBox  # noqa: E402

from rohrlaser import konstruktion as ko, konstruktion_pruefung as kp  # noqa: E402
from rohrlaser import konstruktion_vorlagen as kv  # noqa: E402
from rohrlaser.konstruktion_dialog import VORLAGEN, KonstruktionDialog  # noqa: E402

app = QApplication.instance() or QApplication([])


def ok(t):
    print("OK    ", t)


P = {"QR 40x40x2": dict(form="Quadratrohr", a=40.0, b=40.0, wand=2.0),
     "RE 60x40x2": dict(form="Rechteckrohr", a=60.0, b=40.0, wand=2.0),
     "RD 48,3x2": dict(form="Rundrohr", a=48.3, wand=2.0),
     "Flach 40x5": dict(form="Flachstahl", a=40.0, b=5.0)}

d = KonstruktionDialog(None, P, ["S235", "1.4301"], werkstoff="S235")
d.show()
app.processEvents()
OK = d.knoepfe.button(QDialogButtonBox.Ok)
assert d.profil.count() == 3, "nur Quadrat-, Rechteck- und Rundrohre"
assert d.rechnung["status"] == kp.ROT and not OK.isEnabled()
assert d.ansicht.ansicht._gl is None
ok("leer: rot, OK gesperrt; Profile nur Rohre; 3D ohne OpenGL (QPainter)")

# 1. Gestell ohne CAD: Rechteck 1000 × 600 (Mittellinie) aus Knoten und Rohren
k1 = d.knoten_neu()
d.waehlen([("k", k1)])
e1 = d.element_neu()                    # K1 -> K2 (500 daneben)
assert [e["von"] for e in d.k["elemente"]] == ["K1"] and len(d.k["knoten"]) == 2
d.t_kn.item(1, 1).setText("1000")      # K2.x = 1000 per Tabelle
assert d.pkt["K2"] == (1000.0, 0.0, 0.0), d.pkt
d.waehlen([("k", "K2")])
d.element_neu()                         # K2 -> K3
d.t_kn.item(2, 1).setText("1000")
d.t_kn.item(2, 2).setText("600")
d.waehlen([("k", "K3")])
d.element_neu()                         # K3 -> K4
d.t_kn.item(3, 1).setText("0")
d.t_kn.item(3, 2).setText("600")
d.waehlen([("k", "K4")])
d.waehlen([("k", "K1")], dazu=True)
d.element_neu()                         # K4 -> K1 (zwei gewählte Knoten)
assert len(d.k["elemente"]) == 4 and len(d.k["knoten"]) == 4, d.k
assert d.rechnung["status"] == kp.GELB, d.rechnung["befunde"]     # Ecken ohne Verbindung
d.verbindungen_vorschlagen()
assert {v["art"] for v in d.k["verbindungen"]} == {"gehrung"} and len(d.k["verbindungen"]) == 4
assert d.rechnung["status"] == kp.GRUEN and OK.isEnabled(), d.rechnung["befunde"]
lg = sorted(t["laenge"] for t in d.rechnung["erg"]["teile"])
assert lg == [640.0, 1040.0], lg
assert d.fugen_pruefen() == []
ok("Gestell ohne CAD: 4 Knoten, 4 Rohre per Knopf und Tabelle, Gehrungen vorgeschlagen, grün, Fugen dicht")

# Parameter: Breite B, Knoten mit Rechnung
d.parameter_neu()
d.t_par.item(0, 0).setText("B")
d.t_par.item(0, 1).setText("1200")
assert d.k["parameter"] == {"B": 1200.0}, d.k["parameter"]
d.t_kn.item(1, 1).setText("B")
d.t_kn.item(2, 1).setText("B")
assert d.pkt["K2"][0] == 1200.0 and d.rechnung["status"] == kp.GRUEN
d.t_par.item(0, 1).setText("2*400")
assert d.pkt["K3"][0] == 800.0 and sorted(t["laenge"] for t in d.rechnung["erg"]["teile"]) == [640.0, 840.0]
ok("Parameter B: Knoten mit Rechnung wandern mit (B = 1200, dann 800)")

# Rückgängig / Wiederholen
stand = ko.text(d.k)
d.rueckgaengig()
assert d.pkt["K3"][0] == 1200.0
d.wiederholen()
assert ko.text(d.k) == stand
ok("Rückgängig/Wiederholen: je Änderung ein Schritt")

# Rohr-Eigenschaften: Überstand, Profil je Rohr, Drehung als Zahl
d.t_el.item(0, 7).setText("25")
assert d.k["elemente"][0]["ueberstand_von"] == 25.0
assert d.rechnung["elemente"]["E1"]["laenge"] == 865.0, d.rechnung["elemente"]["E1"]
d.t_el.item(0, 7).setText("0")
assert "ueberstand_von" not in d.k["elemente"][0]
d.t_el.cellWidget(0, 5).setCurrentText("RE 60x40x2")
assert d.k["elemente"][0]["profil_id"] == "RE 60x40x2"
assert d.rechnung["status"] == kp.GRUEN          # RE flach: 40 in der Rahmenebene wie QR 40, 60 quer dazu
d.t_el.item(0, 6).setText("90")
assert d.rechnung["status"] == kp.ROT and not OK.isEnabled()          # hochkant: 60 an 40, verschieden breit
d.rueckgaengig()
d.rueckgaengig()
assert "profil_id" not in d.k["elemente"][0] and d.rechnung["status"] == kp.GRUEN
d.t_el.item(1, 6).setText("abc")
assert "drehung" not in d.k["elemente"][1] and "Zahl" in d.status.text()
ok("Rohr-Eigenschaften: Überstand verlängert, RE flach passt an QR, hochkant rot, Rückgängig; Drehung nur Zahl")

# Teilen und Löschen
d.waehlen([("e", "E3")])
neu_k = d.element_teilen()
assert len(d.k["elemente"]) == 5 and neu_k in d.pkt and d.pkt[neu_k] == (400.0, 600.0, 0.0), d.pkt
assert d.rechnung["status"] in (kp.GRUEN, kp.GELB), d.rechnung["befunde"]
assert d.rechnung["erg"] is not None and d.fugen_pruefen() == []
d.waehlen([("k", neu_k)])
d.loeschen()
assert len(d.k["elemente"]) == 3 and neu_k not in d.pkt
assert all(neu_k != v["knoten"] for v in d.k["verbindungen"])
d.rueckgaengig()
d.rueckgaengig()
assert len(d.k["elemente"]) == 4 and d.rechnung["status"] == kp.GRUEN
ok("Teilen: neuer Knoten in der Mitte, Verbindung am Ende geht aufs zweite Stück, Fugen dicht; Löschen mit Rohren")

# 2. Vorlage Untergestell, 3D-Werkzeug mit echten Mausereignissen
d.vorlage_laden(2)
assert d.rechnung["status"] == kp.GRUEN and len(d.k["elemente"]) == 10
a = d.ansicht.ansicht
a.repaint()
app.processEvents()
w = d.werkzeug
assert set(w._bild) == set(d.pkt), (len(w._bild), len(d.pkt))
q = w._bild["HL1"]
QTest.mouseClick(a, Qt.LeftButton, Qt.NoModifier, QPointF(*q).toPoint())
assert d.auswahl == {("k", "HL1")}, d.auswahl
q2 = w._bild["VL1"]
QTest.mouseClick(a, Qt.LeftButton, Qt.ControlModifier, QPointF(*q2).toPoint())
assert d.auswahl == {("k", "HL1"), ("k", "VL1")}, d.auswahl
ok("3D: Klick wählt Knoten, Strg+Klick dazu")

anzahl = len(d._verlauf)
q = w._bild["VR2"]
QTest.mousePress(a, Qt.LeftButton, Qt.NoModifier, QPointF(*q).toPoint())
for dy in (10, 30, 60, 81):
    QTest.mouseMove(a, QPointF(q[0], q[1] - dy).toPoint())
    app.processEvents()
assert w._zug and w._zug["achse"] == 1, w._zug                         # hoch = Y
QTest.mouseRelease(a, Qt.LeftButton, Qt.NoModifier, QPointF(q[0], q[1] - 81).toPoint())
vr2 = next(x for x in d.k["knoten"] if x["id"] == "VR2")
assert isinstance(vr2["y"], float) and vr2["y"] > 880.0 and vr2["y"] % 10 == 0, vr2
assert "war „HV-D/2“" in d.status.text(), d.status.text()
assert len(d._verlauf) == anzahl + 1
assert d.rechnung["status"] != kp.ROT, d.rechnung["befunde"]           # Kopfriegel jetzt schräg (Gegenrohr)
assert "gegen" in str(d.rechnung["elemente"]["KV"]["eingaben"]) and d.fugen_pruefen() == []
d.rueckgaengig()
assert next(x for x in d.k["knoten"] if x["id"] == "VR2")["y"] == "HV-D/2" and d.rechnung["status"] == kp.GRUEN
ok("3D: Knoten ziehen entlang Y mit 10-mm-Fang, ein Schritt, Rechnung wird Zahl (Meldung), Kopfriegel schräg, Fugen dicht")

# Befund anklicken wählt das Rohr
d.waehlen([])
k_ = ko.lesen(ko.text(d.k))
k_["knoten"].append(dict(id="X1", x=600, y=80, z=-100))
k_["knoten"].append(dict(id="X2", x=600, y=80, z=900))
k_["elemente"].append(dict(id="QUER", von="X1", bis="X2", name="Rohr"))
d._schritt(k_)
assert d.rechnung["status"] == kp.ROT and not OK.isEnabled()
zeile = next(i for i in range(d.befunde.count()) if "durchdringen" in d.befunde.item(i).text())
d.befunde.itemClicked.emit(d.befunde.item(zeile))
assert len(d.auswahl) == 1 and next(iter(d.auswahl))[0] == "e", d.auswahl
d.rueckgaengig()
ok("Kollision im Editor rot, Klick auf den Befund wählt das Rohr")

# Doppelklick springt in die Tabelle, Entf löscht, Kontextmenü-Einträge
w.doppelklick(QPointF(*w._bild["HR1"]))
assert d.reiter.currentIndex() == 1
d.waehlen([("e", "KH")])
eintraege = {t: an for t, _, an in d.menue_eintraege()}
assert eintraege["Rohr in der Mitte teilen"] and eintraege["Löschen"]
QTest.keyClick(a, Qt.Key_Delete)
assert "KH" not in {e["id"] for e in d.k["elemente"]}
assert all("KH" not in (v.get("anschluss") or []) for v in d.k["verbindungen"])
d.rueckgaengig()
ok("Doppelklick öffnet die Tabelle, Entf löscht Rohr samt Verbindungen, Kontextmenü passend zur Auswahl")

# 3. Kleines Fenster und Verbindung umstellen
d.resize(820, 560)
app.processEvents()
d.grab()
zeile = next(i for i, v in enumerate(d.k["verbindungen"]) if v["knoten"] == "VL1")
d.t_vb.cellWidget(zeile, 1).setCurrentText("(keine)")
assert all(v["knoten"] != "VL1" for v in d.k["verbindungen"]) and d.rechnung["status"] == kp.ROT
assert any("durchdringen" in b["text"] for b in d.rechnung["befunde"])    # Riegel steckt ohne Stoß im Pfosten
d.rueckgaengig()
ok("kleines Fenster 820 × 560 zeichnet; T-Stoß entfernen: Riegel steckt im Pfosten = rot, Rückgängig")

# Stöße stecken (Phase 3): Schalter ist ein Schritt, Ergebnis trägt stecken
d.stecken.setChecked(True)
assert d.k["stecken"] and d.rechnung["erg"]["stecken"] and d.rechnung["erg"]["stoesse"]
d.rueckgaengig()
assert not d.k.get("stecken") and not d.stecken.isChecked()
d.wiederholen()
assert d.stecken.isChecked()
ok("Stöße stecken: Schalter mit Rückgängig, Ergebnis mit Stößen für Satz in 3D")

d.knick.setChecked(True)
assert d.k["knick"] and not d.k["stecken"] and not d.stecken.isChecked() and d.rechnung["erg"]["knick"]
d.stecken.setChecked(True)
assert d.k["stecken"] and not d.k["knick"] and not d.knick.isChecked()
d.rueckgaengig()
assert d.knick.isChecked() and not d.stecken.isChecked()
d.rueckgaengig()
assert not d.knick.isChecked() and d.stecken.isChecked()
laengen = sorted(round(t["laenge"], 1) for t in d.rechnung["erg"]["teile"])
d.hochkant.setChecked(True)
assert d.k["hochkant"] and d.rechnung["status"] != kp.ROT
d.rueckgaengig()
assert not d.hochkant.isChecked() and sorted(round(t["laenge"], 1) for t in d.rechnung["erg"]["teile"]) == laengen
ok("Knickrahmen und Stöße stecken schließen sich aus, Hochkant ist ein Schritt; alle mit Rückgängig")

# OK liefert Konstruktion und Rohre
d.name.setText("Untergestell Test")
d.saetze.setValue(3)
d._ok()
e = d.ergebnis
assert e and e["name"] == "Untergestell Test" and e["saetze"] == 3 and e["werkstoff_id"] == "S235"
assert ko.lesen(e["konstruktion"])["elemente"] and len(e["erg"]["teile"]) >= 3 and e["erg"]["stecken"]
ok("OK: Ergebnis mit Konstruktion, Rohren, Werkstoff, Sätzen und Name")

# Wieder öffnen mit gespeicherter Konstruktion
d2 = KonstruktionDialog(None, P, ["S235"], konstruktion=ko.text(e["konstruktion"]))
assert d2.rechnung["erg"] == e["erg"]
ok("Wieder öffnen: gleiche Rohre aus der gespeicherten Konstruktion")

# ------------------------------------------------------------------ Phase 5

P5 = dict(P, **{"RD 40x3": dict(form="Rundrohr", a=40.0, wand=3.0)})
d5 = KonstruktionDialog(None, P5, ["S235"], profil_id="RD 40x3", werkstoff="S235")
for i in range(len(VORLAGEN)):
    d5.vorlage_laden(i)
    kurz = [b for b in d5.rechnung["befunde"] if "Spannen" not in b["text"]]       # PX5-Stutzen nur Hinweis
    assert d5.rechnung["status"] != kp.ROT and not kurz, (VORLAGEN[i], d5.rechnung["befunde"])
d5.vorlage_laden(next(i for i, t in enumerate(VORLAGEN) if "PX5" in t))
assert "Bohrungen 1 × Ø12" in d5.stueckliste.toPlainText(), d5.stueckliste.toPlainText()
ok(f"Vorlagen: alle {len(VORLAGEN)} laden ohne Befund (Rundrohr; PX5-Stutzen kurz), PX5 mit Bohrungen in der Stückliste")

lang = {e: x["laenge"] for e, x in d5.rechnung["elemente"].items()}
d5.spiegeln()
assert {e: x["laenge"] for e, x in d5.rechnung["elemente"].items()} == lang and d5.rechnung["status"] != kp.ROT
d5.rueckgaengig()
assert d5.k == kv.demo_px5("RD 40x3", d=40.0) | {"werkstoff_id": "S235"}
ok("Spiegeln: gleiche Längen, grün, ein Schritt Rückgängig")

d5.waehlen({("e", "UN")})
assert d5.bohrung_k.isEnabled()


def bohren(bd):
    bd.d.setValue(9.0)
    bd.x.setValue(100.0)
    bd.anzahl.setValue(3)
    bd.teilung.setValue(200.0)
    bd.richtung.setCurrentText("−Z")
    return 1


b = d5.bohrung_dialog(dialog=bohren)
assert b == dict(d=9.0, x=100.0, ab="von", anzahl=3, abstand=200.0, richtung=[0.0, 0.0, -1.0], durch=False), b
un = d5.rechnung["elemente"]["UN"]["eingaben"]["konturen"]
assert [(c["d"], c["x"], c["anzahl"], c["abstand"]) for c in un] == [(9.0, 100.0, 3, 200.0)], un
d5.waehlen({("e", "UN")})
assert d5.bohrung_dialog(dialog=lambda bd: (bd.anzahl.setValue(0), 1)[1]) is not None
assert not d5.rechnung["elemente"]["UN"]["eingaben"]["konturen"]
ok("Bohrung …: Ø, Lage, Anzahl, Teilung, Richtung im Raum; Anzahl 0 entfernt sie wieder")

d5.vorlage_laden(4)                         # Portal: Querträger in 4 Stücke
d5.waehlen({("e", "QT")})
vorher = len(d5.k["elemente"])
d5.element_teilen_n(4)
assert len(d5.k["elemente"]) == vorher + 3 and d5.rechnung["status"] != kp.ROT, d5.rechnung["befunde"]
ok("Rohr in gleiche Stücke teilen: 4 Stücke, Gehrungen und T-Stöße bleiben gültig")
d5.vorlage_laden(4)
d5.waehlen({("e", "QT")})
neu = d5.knoten_verteilen(3)
assert len(neu) == 2 and len(d5.k["elemente"]) == vorher
d5.waehlen({("k", neu[0])})
unten = d5.knoten_neu()
d5.knoten_setzen(unten, dict(x=d5.pkt[neu[0]][0], y=800.0, z=0.0))
d5.waehlen({("k", neu[0]), ("k", unten)})
d5.element_neu()                            # Rohr nach unten ab dem ersten Knoten: T-Stoß am Querträger
d5.verbindungen_vorschlagen()
assert d5.rechnung["erg"] is not None and d5.rechnung["status"] != kp.ROT, d5.rechnung["befunde"]
assert any(v["knoten"] == neu[0] and v.get("durchlauf") == "QT" for v in d5.k["verbindungen"])
ok("Knoten gleichmäßig verteilen: 2 Knoten auf dem Querträger, neues Rohr dort wird T-Stoß")

pfad = Path(tempfile.mkdtemp()) / "stueckliste.pdf"
d5.vorlage_laden(8)
assert d5.pdf_speichern(str(pfad)) == str(pfad) and pfad.read_bytes()[:4] == b"%PDF" and pfad.stat().st_size > 5000
d5.gespiegelt.setChecked(True)
d5._ok()
assert d5.ergebnis["gespiegelt"] is True
ok("Stückliste als PDF (mit 3D-Bild) und „gespiegelt dazu“ im Ergebnis")
# ------------------------------------------------------------------ einfache Bedienung (Patrick 11.12.2026)
from PySide6.QtWidgets import QDialog  # noqa: E402

d6 = KonstruktionDialog(None, P5, ["S235"], profil_id="RD 40x3", werkstoff="S235", name="PX5")
d6.resize(1200, 760)
d6.show()
app.processEvents()
assert "Vorlage wählen" in d6.hinweis.text() and d6.anh_k.isEnabled()


def anh(richtung, laenge, mass=0):
    def f(dlg):
        dlg.richtung[richtung].setChecked(True)
        dlg.laenge.setValue(laenge)
        dlg.mass.setCurrentIndex(mass)
        return QDialog.Accepted
    return d6.anhaengen_dialog(f)


for r, lg in (("rechts", 725), ("hoch", 700), ("links", 725), ("runter", 700)):
    anh(r, lg)
assert len(d6.k["knoten"]) == 4 and d6.rechnung["status"] == kp.GRUEN, d6.rechnung["befunde"]
assert sorted(x["laenge"] for x in d6.rechnung["elemente"].values()) == [700.0, 700.0, 725.0, 725.0]
assert d6._pos == 4                                                        # je Rohr ein Rückgängig-Schritt
d6.t_el.item(2, 7).setText("60")                                           # Überstand: Ecke wird Stoß
d6.t_el.item(3, 8).setText("60")
art = {v["knoten"]: (v["art"], v.get("durchlauf")) for v in d6.k["verbindungen"]}
assert art["K3"] == ("stumpf", "E3") and art["K1"] == ("stumpf", "E4"), art
d6.waehlen({("e", "E2")})


def punkt(abstand, ab):
    def f(dlg):
        dlg.abstand.setValue(abstand)
        dlg.ab.setCurrentIndex(ab)
        return QDialog.Accepted
    return d6.punkt_dialog(f)


assert punkt(490, 1) == "K5" and d6.auswahl == {("k", "K5")}
anh("rechts", 41, 2)
d6.waehlen({("e", "E1")})
punkt(540, 0)
anh("runter", 41, 2)
r6 = d6.rechnung
vorlage = ko.berechnen(kv.demo_px5("RD 40x3", d=40.0), P5)
assert sorted(x["laenge"] for x in r6["elemente"].values()) == sorted(x["laenge"] for x in vorlage["elemente"].values())
assert r6["status"] == kp.GELB and not d6.fugen_pruefen()
d6.waehlen(set())
assert not d6.anhaengen_dialog(lambda dlg: QDialog.Accepted) and "Ecke" in d6.status.text()   # nichts gewählt
ok("Einfach: Rahmen mit „Rohr anhängen …“ (725 rechts, 700 hoch …, Maß außen) schließt sich, Überstand stellt die "
   "Ecke auf Stoß, Punkt auf dem Rohr + Stutzen ab Rohrkante = gleiche Rohre wie die PX5-Vorlage")

gesehen = {}


def galerie(dlg):
    gesehen["n"] = dlg.liste.count()
    gesehen["text"] = dlg.liste.item(9).text()
    dlg.liste.setCurrentRow(9)
    return QDialog.Accepted


assert d6.vorlagen_galerie(galerie) == 9 and gesehen["n"] == len(VORLAGEN)
assert "Länge außen 1400" in gesehen["text"] and len(d6.k["elemente"]) == 16 and d6.reiter.currentIndex() == 2
bedeutung = {d6.t_par.item(i, 0).text(): d6.t_par.item(i, 2).text() for i in range(d6.t_par.rowCount())}
assert bedeutung["A"] == "Abstand mittlere Ebene über der unteren" and bedeutung["H"] == "Höhe außen", bedeutung
assert "Fertig gerechnet" in d6.hinweis.text() or "Gelb" in d6.hinweis.text(), d6.hinweis.text()
d6.waehlen({("k", "VL0")})
assert "Rohr anhängen" in d6.hinweis.text()
ok("Einfach: Vorlagen als Bildkacheln mit Maßen im Klartext, Parameter mit Bedeutung, Hinweiszeile „Nächster Schritt“")

print("Konstruktions-Editor: alle Tests bestanden.")
