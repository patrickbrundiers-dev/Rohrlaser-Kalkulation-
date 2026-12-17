"""UI 3.0 Paket U9 (Freigabe Patrick 16.12.2026): Strg+K findet Aufträge, Kürzelübersicht mit Suche (Strg+F1),
einheitliches Rechtsklickmenü in Tabellen ohne eigenes Menü. Nur erfundene Daten im Temp-Ordner.

B1 Befehlspalette: Auftrag als Ziel (Nummer, Kunde im Untertitel), Ausführen zeigt den Auftrag
B2 Kürzelübersicht: Tabelle mit allen Kürzeln, Suche filtert, Strg+F1 steht im Menü und in der Übersicht
B3 Rechtsklick: Tabelle ohne Menü bekommt Kopieren/Alles markieren; Tabellen mit eigenem Menü bleiben unberührt
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import auftraege as au, tastatur  # noqa: E402
from rohrlaser.befehlspalette import eintraege, treffer  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
f = Hauptfenster(db, tmp, stumm=True)

# B1
a = db.angebot_neu(dict(kunde="Testkunde U9 (erfunden)", kundennr="99901", stange=6000, maschine="T03"))
db.position_neu(a, dict(pos=1, artikel="U9-1", bezeichnung="Teil", profil_id="RR 42,4x2,0", werkstoff_id="S235-10219",
                        laenge=1000, stueck=10, schneidweg=300, einstiche=2))
s = f.angebot_oeffnen(a)
s.optimieren()
f.angebot_schliessen(a)
assert f.angebote.vorgang_setzen("Beauftragt", angebot_id=a, auftrag=("PO-U9", "2026-12-20"))
uid = au.uebernehmen(db, [a])
nummer = au.auftrag(db, uid)["nummer"]
ziele = [e for e in eintraege(f) if e.art == "Auftrag"]
assert any(e.titel == nummer and "Testkunde U9" in e.zusatz for e in ziele), [(e.titel, e.zusatz) for e in ziele]
gefunden = treffer(eintraege(f), nummer)
assert gefunden and gefunden[0].art == "Auftrag", [(e.art, e.titel) for e in gefunden]
assert any(e.art == "Auftrag" for e in treffer(eintraege(f), "testkunde u9"))
gefunden[0].aktion()
assert f.reiter.currentWidget() is f.auftraege
print("B1 ok")

# B2
d = f.kuerzel_zeigen()
assert d.tabelle.rowCount() == len(tastatur.UEBERSICHT)
assert any(t == "Strg+F1" for t, _, _ in tastatur.UEBERSICHT)
d.suche.setText("Strg+D")
sichtbar = [r for r in range(d.tabelle.rowCount()) if not d.tabelle.isRowHidden(r)]
assert sichtbar and all("strg+d" in " ".join(tastatur.UEBERSICHT[r]).lower() for r in sichtbar), sichtbar
d.suche.clear()
assert all(not d.tabelle.isRowHidden(r) for r in range(d.tabelle.rowCount()))
aktion = next(a for a in f.findChildren(type(f.menuBar().actions()[0])) if a.text() == "Tastenkürzel …")
assert aktion.shortcut().toString() == "Ctrl+F1"
print("B2 ok")

# B3
t = QTableWidget(2, 2)
for r in range(2):
    for c in range(2):
        t.setItem(r, c, QTableWidgetItem(f"{r}{c}"))
assert tastatur.tabelle_ohne_menue(t.viewport()) is t
m = tastatur.tabellen_menue(t)
assert [x.text() for x in m.actions()] == ["Kopieren", "Alles markieren"]
assert not m.actions()[0].isEnabled(), "ohne Auswahl nichts zu kopieren"
t.setCurrentCell(0, 1)
m = tastatur.tabellen_menue(t)
assert m.actions()[0].isEnabled()
m.actions()[0].trigger()
assert QApplication.clipboard().text() == "01"
eigen = QTableWidget(1, 1)
eigen.setContextMenuPolicy(Qt.CustomContextMenu)
assert tastatur.tabelle_ohne_menue(eigen.viewport()) is None


class MitMenue(QTableWidget):
    def contextMenuEvent(self, e):      # eigenes Menü
        pass


mit_menue = MitMenue(1, 1)
assert tastatur.tabelle_ohne_menue(mit_menue.viewport()) is None
assert tastatur.tabelle_ohne_menue(t) is None, "nur der Viewport löst aus"
print("B3 ok")
print("ALLE OK")
