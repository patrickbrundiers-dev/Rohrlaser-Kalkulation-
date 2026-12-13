"""UI-Masterplan 11.12.2026, Paket P2: neue Bausteine für die Seitenmuster (Arbeitsplatz, Arbeitsliste, Vorgangsliste).

P2-1 jeder neue Objektname hat eine Stylesheet-Regel, jede Farbe darin eine Entsprechung im Dunkelmodus
P2-2 Aufklappbereich: zu = Körper verborgen, auf = sichtbar, Text ▸/▾
P2-3 Eingabegruppe: Felder mit Schlüssel erreichbar, Hilfetext unter dem Feld
P2-4 Ergebniskarte: Werte und Summe stehen da, setzen() ersetzt sie
P2-5 moderne Tabelle: keine Zeilennummern, kein Gitter, ganze Zeile
P2-6 Statusfilter: genau einer gewählt, Zähler im Text, Klick meldet den Schlüssel, ausblenden möglich
P2-7 Vorgangskette: Glieder mit Klick springen, letztes Glied fett ohne Klick
P2-8 Detailpanel: leer -> Leerzustand; Kopf/Karten -> Inhalt sichtbar; leeren() entfernt Karten
P2-9 Liste mit Detail: breit nebeneinander, schmal untereinander
P2-10 Hell und Dunkel: alles baut sich ohne Fehler auf (Galerie werkzeuge/bausteine_galerie.py)
Aufruf: python tests/test_bausteine_p2.py
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QTableWidget  # noqa: E402

from rohrlaser import bausteine as bs, stil  # noqa: E402

app = QApplication.instance() or QApplication([])
app.setStyle("Fusion")
fehler = []


def pruefe(bedingung, text):
    print(("OK    " if bedingung else "FEHLER") + "  " + text)
    if not bedingung:
        fehler.append(text)


namen = ["detailpanel", "detailkopf", "detailrolle", "aufklapp_knopf", "hilfetext", "fehlertext", "trennlinie",
         "statuschip"]
fehlt = [n for n in namen if "#" + n not in stil.STIL]
pruefe(not fehlt, f"P2-1 jeder neue Objektname hat eine Regel {fehlt or ''}")
neu = stil.STIL[stil.STIL.index("QFrame#detailpanel"):]
ohne = sorted({f for f in re.findall(r"#[0-9A-Fa-f]{6}\b", neu) if f.upper() not in stil.UMSETZUNG["Dunkel"]})
pruefe(not ohne, f"P2-1 jede Farbe der neuen Regeln hat eine Dunkel-Entsprechung {ohne or ''}")

a = bs.aufklappbereich("Rechenweg", inhalt=QLabel("Material 10,86 €"))
a.show()
pruefe(not a.koerper.isVisible() and a.knopf.text().startswith("▸"), "P2-2 zugeklappt: Körper verborgen, ▸")
a.knopf.click()
pruefe(a.koerper.isVisible() and a.knopf.text().startswith("▾") and a.offen(), "P2-2 aufgeklappt: sichtbar, ▾")

feld = QLineEdit()
g = bs.eingabegruppe("Versanddaten", [("plz", "Empfänger-PLZ", feld, "fünfstellig")])
pruefe(g.felder["plz"] is feld and any(x.text() == "fünfstellig" for x in g.findChildren(QLabel)),
       "P2-3 Eingabegruppe: Feld über Schlüssel, Hilfetext darunter")

e = bs.ergebniskarte("Preis je Teil", [("Material", "10,86 €"), ("Laser + Rüsten", "2,30 €")], ("Verkauf", "16,23 €"))
pruefe(e.werte["Material"].text() == "10,86 €" and e.summe.text() == "16,23 €", "P2-4 Werte und Summe")
e.setzen([("Material", "11,00 €")], None)
app.processEvents()
pruefe(e.werte["Material"].text() == "11,00 €" and e.summe is None and "Laser + Rüsten" not in e.werte,
       "P2-4 setzen() ersetzt Werte und Summe")

t = bs.moderne_tabelle(QTableWidget(3, 2))
pruefe(not t.verticalHeader().isVisible() and not t.showGrid() and t.property("modern"),
       "P2-5 moderne Tabelle: ohne Zeilennummern und Gitter")

gewaehlt = []
f = bs.statusfilter([("offen", "Offen"), ("av", "Arbeitsvorbereitung"), ("alle", "Alle")], gewaehlt.append)
f.zahl("offen", 3)
pruefe(f.gewaehlt() == "offen" and f.knoepfe["offen"].text() == "Offen  3", "P2-6 erster gewählt, Zähler im Text")
f.knoepfe["av"].click()
pruefe(gewaehlt == ["av"] and f.gewaehlt() == "av" and not f.knoepfe["offen"].isChecked(),
       "P2-6 Klick wählt genau einen und meldet den Schlüssel")
f.show()
f.zeigen("alle", False)
pruefe(not f.knoepfe["alle"].isVisible(), "P2-6 Eintrag ganz ausblendbar (ausgeschaltetes Modul)")

sprung = []
k = bs.vorgangskette([("Anfrage 2026-118", lambda: sprung.append("anfrage")), ("A-2026-02", None)])
knoepfe = [b for b in k.findChildren(bs.QPushButton)]
knoepfe[0].click()
pruefe(sprung == ["anfrage"] and any("<b>A-2026-02</b>" == x.text() for x in k.findChildren(QLabel)),
       "P2-7 Vorgangskette: Sprung per Klick, aktuelles Glied fett")

d = bs.DetailPanel("Links eine Position wählen.")
d.resize(400, 500)
d.show()
app.processEvents()
pruefe(d.leer.isVisible() and not d.rolle.isVisible(), "P2-8 ohne Auswahl Leerzustand")
d.kopf_setzen("Pos. 10 · MG-01 Stiel", [("prüfen 7 %", "warnung")], [bs.knopf("In 3D prüfen")])
d.karte("Material").inhalt.addWidget(QLabel("QR 40×40×3"))
app.processEvents()
pruefe(d.rolle.isVisible() and not d.leer.isVisible() and d.titel.text().startswith("Pos. 10"),
       "P2-8 mit Auswahl Kopf und Karten")
d.leeren()
app.processEvents()
pruefe(d.inhalt.count() == 1 and d.leer.isVisible(), "P2-8 leeren() entfernt Karten")

lm = bs.ListeMitDetail(QTableWidget(2, 2), bs.DetailPanel(), breite_ab=1000)
lm.resize(1400, 700)
lm.show()
app.processEvents()
quer = lm.quer()
lm.resize(900, 700)
app.processEvents()
pruefe(quer and not lm.quer() and lm.teiler.orientation() == Qt.Vertical, "P2-9 breit nebeneinander, schmal untereinander")

for thema in ("Hell", "Dunkel", "Hoher Kontrast"):
    stil.anwenden(app, thema)
    w = bs.DetailPanel()
    w.kopf_setzen("Test", [("ok", "ok")])
    w.abschnitt(bs.ergebniskarte("x", [("a", "1")], ("b", "2")))
    w.show()
    app.processEvents()
    pruefe(w.isVisible(), f"P2-10 {thema}: Bausteine bauen sich auf")
    w.close()

if fehler:
    print("FEHLGESCHLAGEN:", fehler)
    sys.exit(1)
print("Alle Bausteine-P2-Prüfungen bestanden.")
