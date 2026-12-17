"""Bausteine des gemeinsamen Zusatzarbeiten-Fensters (Plan „Zusatzarbeiten, Bohrungen prüfen und Vorschläge
zusammenführen“, Paket Z2): Suchliste, Bohrungstafel, Prüfliste; die alten Fenster nutzen sie und sehen gleich aus
(Bildvergleich vor/nach dem Umbau bei der Entwicklung: alle 11 Bilder pixelgleich).

Aufruf: python tests/test_zusatz_bausteine.py
"""
import os
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from rohrlaser import zusatz_bausteine as zb  # noqa: E402
from rohrlaser.stil import GELB_FLAECHE  # noqa: E402

app = QApplication.instance() or QApplication([])


def ok(t):
    print("OK    ", t)


KAT = {"Entgraten": dict(kategorie="Nacharbeit", erkennung="entgr"),
       "Pulverbeschichten": dict(kategorie="Oberfläche", erkennung="RAL, pulver"),
       "Feuerverzinken": dict(kategorie="Oberfläche", erkennung="tZn"),
       "Richten": dict(), "Strahlen": dict(kategorie="Oberfläche"), "Senken": dict(kategorie="Bohren"),
       "Prüfen": dict(kategorie="Nacharbeit")}

# ------------------------------------------------------------------ gruppen ohne Qt
g = zb.gruppen(KAT, ["Feuerverzinken", "gibt es nicht"], {"Entgraten": 3, "Richten": 1}, {"Senken": 2},
               {"Eigene Arbeit": {}})
titel = [t for t, _ in g]
assert titel == [zb.VORSCHLAEGE, "Häufig verwendet", "Bei diesem Kunden", "Bohren", "Nacharbeit", "Oberfläche",
                 zb.OHNE_KATEGORIE, "Nur in diesem Angebot"], titel
assert g[0][1] == ["Feuerverzinken"] and g[1][1] == ["Entgraten", "Richten"] and g[2][1] == ["Senken"]
assert dict(g)["Oberfläche"] == ["Feuerverzinken", "Pulverbeschichten", "Strahlen"]
klein = {n: KAT[n] for n in ("Entgraten", "Richten")}
assert [t for t, _ in zb.gruppen(klein, (), {"Entgraten": 9})] == ["Nacharbeit", zb.OHNE_KATEGORIE], \
    "bis 5 Zusatzarbeiten keine Gruppe „Häufig verwendet“"
ok("gruppen: Vorschläge, häufig (nur bei mehr als 5), Kunde, Kategorien, ohne Kategorie, nur dieses Angebot")

# ------------------------------------------------------------------ Suchliste
sl = zb.Suchliste(katalog=KAT)
klicks = []
sl.umgeschaltet.connect(lambda n, an: klicks.append((n, an)))
sl.fuellen(g, gewaehlt=["Entgraten"], tipps={"Senken": "€/Stück"})
assert not klicks, "fuellen löst kein umgeschaltet aus"
assert sl.gewaehlt() == ["Entgraten"]
it = next(sl.liste.item(i) for i in range(sl.liste.count()) if sl.liste.item(i).data(Qt.UserRole) == "Feuerverzinken")
assert it.background().color() == QColor(GELB_FLAECHE), "Vorschläge gelb"
kopf = sl.liste.item(0)
assert kopf.data(Qt.UserRole) is None and kopf.font().bold() and kopf.flags() == Qt.NoItemFlags
assert next(sl.liste.item(i) for i in range(sl.liste.count())
            if sl.liste.item(i).data(Qt.UserRole) == "Senken").toolTip() == "€/Stück"
assert sl.anhaken("Strahlen") and klicks == [("Strahlen", True)]
assert sl.gewaehlt() == ["Entgraten", "Strahlen"]
assert not sl.anhaken("gibt es nicht")
sl.abgleichen(["Senken"])
assert sl.gewaehlt() == ["Senken"] and len(klicks) == 1, "abgleichen ohne umgeschaltet"
sl.suche.setText("ral")                     # Erkennungswort von Pulverbeschichten
sichtbar = [sl.liste.item(i).text().strip() for i in range(sl.liste.count()) if not sl.liste.item(i).isHidden()]
assert sichtbar == ["Oberfläche", "Pulverbeschichten"], sichtbar
sl.suche.setText("")
assert all(not sl.liste.item(i).isHidden() for i in range(sl.liste.count()))
ok("Suchliste: Häkchen, gelbe Vorschläge, Überschriften fett, Suche in Erkennungswörtern, Signal nur beim Klick")

# ------------------------------------------------------------------ alte Fenster nutzen die Suchliste gleich
from rohrlaser.zusatz_dialog import ZusatzWahl  # noqa: E402

w = ZusatzWahl(None, KAT, ["Feuerverzinken"])
assert isinstance(w.suchliste, zb.Suchliste) and w.liste is w.suchliste.liste and w.suche is w.suchliste.suche
texte = [w.liste.item(i).text() for i in range(w.liste.count())]
vergleich = zb.Suchliste(katalog=KAT)
vergleich.fuellen(zb.gruppen(KAT, ["Feuerverzinken"]))
assert texte == [vergleich.liste.item(i).text() for i in range(vergleich.liste.count())]
assert w.anhaken("Richten") and w.gewaehlt() == ["Richten"]
ok("ZusatzWahl (Baugruppen-Editor) nutzt die Suchliste: gleiche Einträge, anhaken/gewaehlt wie bisher")

# ------------------------------------------------------------------ Bohrungstafel
bt = zb.Bohrungstafel(("Art", "Ø", "Prüfung"), 2)
bt.text(0, 0, "Bohrung", gelb="aus der Zeichnung")
bt.text(0, 1, "6,8", rechts=True)
bt.elemente(0, {2: QLabel("✓")})
bt.kopf_setzen({0: 120})
assert bt.item(0, 0).background().color() == QColor(GELB_FLAECHE) and bt.item(0, 0).toolTip() == "aus der Zeichnung"
assert bt.item(0, 1).textAlignment() == int(Qt.AlignRight | Qt.AlignVCenter)
assert isinstance(bt.cellWidget(0, 2), QLabel) and bt.columnWidth(0) == 120
assert bt.verticalHeader().defaultSectionSize() == 46 and not bt.verticalHeader().isVisible()
assert bt.horizontalHeader().stretchLastSection()
ok("Bohrungstafel: Textzellen (rechts, gelb mit Tooltip), Bedienelemente je Zeile, Kopf nach Inhalt, Zeilen 46 px")

# ------------------------------------------------------------------ Prüfliste
pl = zb.Pruefliste(("Pos.", "Arbeitsgang", "Status"))
pl.fuellen([((10, "Entgraten", "Vorschlag"), QColor(GELB_FLAECHE)), ((20, None, "im Angebot"), None)])
assert pl.rowCount() == 2 and pl.item(1, 1).text() == "" and pl.item(0, 0).text() == "10"
assert pl.item(0, 2).background().color() == QColor(GELB_FLAECHE)
assert pl.selectionMode() == pl.SelectionMode.ExtendedSelection
ok("Prüfliste: Werte je Zeile, leere Werte, Statusfarbe, mehrere markierbar")

from rohrlaser import arbeitsgaenge_dialog, bohrbild_dialog  # noqa: E402

for modul in (arbeitsgaenge_dialog, bohrbild_dialog):
    assert "zusatz_bausteine." in Path(modul.__file__).read_text(encoding="utf-8"), modul.__name__
ok("Bohrungen prüfen (eine/mehrere Positionen) und Arbeitsgänge je Position nutzen die Bausteine")
print("Alles in Ordnung.")
