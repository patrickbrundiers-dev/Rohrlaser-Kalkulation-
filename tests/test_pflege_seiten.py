"""Entwurf 4 „Premium Kalkulation“ UI-M1 (Patrick 27.12.2026): Bereiche „Bauteile“ und „Stammdaten“ in der Navigation.

Prüft: beide Einträge in der Gruppe Pflege mit Symbol; Bauteile zeigt die Bauteilbibliothek als Seite (ohne „Schließen“
und ohne „Als Position einsetzen“); Stammdaten zeigt je Stammdatenseite der Einstellungen eine Karte mit Anzahl, und
„Öffnen“ wechselt zu genau dieser Seite unter Einstellungen; der 3D-Editor hat keinen eigenen Eintrag.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv[:1])

from rohrlaser import navigation  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

fehler = []


def pruefe(bed, text):
    print(("OK    " if bed else "FEHLER"), text)
    if not bed:
        fehler.append(text)


po = Path(tempfile.mkdtemp(prefix="pflege_")) / "Rohrlaser-Angebotskalkulation"
(po / "Daten").mkdir(parents=True)
db = Datenbank(po / "Daten" / "rohrlaser.db")
f = Hauptfenster(db, po, stumm=True)
f.resize(1600, 900)
f.show()
QApplication.processEvents()

texte = [f.reiter.tabText(i) for i in range(f.reiter.count())]
pruefe("Bauteile" in texte and "Stammdaten" in texte, "P1 Einträge Bauteile und Stammdaten vorhanden")
pruefe(texte.index("Bauteile") < texte.index("Stammdaten") < texte.index("Einstellungen"),
       "P1 Reihenfolge: Bauteile, Stammdaten, dann Einstellungen")
pruefe(navigation.GRUPPE["Bauteile"] == navigation.GRUPPE["Stammdaten"] == "Pflege"
       and navigation.SYMBOL["Bauteile"] and navigation.SYMBOL["Stammdaten"], "P1 Gruppe Pflege mit Symbol")
pruefe(not any("3D" in t and "Editor" in t for t in texte), "P1 kein eigener Eintrag 3D-Editor (Patrick: Variante A)")

f.reiter.setCurrentWidget(f.bauteile)
QApplication.processEvents()
b = f.bauteile.bibliothek
pruefe(b is not None and b.isVisible() and "einsetzen" not in b.knoepfe and b.knoepfe["schliessen"].isHidden(),
       "P2 Bauteile: Bibliothek als Seite, ohne Einsetzen und Schließen")
pruefe(b.anzahl.text().endswith("Bauteilen"), "P2 Bauteile: Liste geladen")
pruefe(getattr(f.bauteile, "seitenkopf", None) is not None, "P2 Bauteile: einheitlicher Seitenkopf")

f.reiter.setCurrentWidget(f.stammdaten)
QApplication.processEvents()
s = f.stammdaten
titel = [t for t, _w, _n in s.eintraege]
pruefe("Profile" in " ".join(titel) and "Zeitvorgaben" in titel and len(titel) >= 8,
       f"P3 Stammdaten: Karten je Seite ({len(titel)})")
pruefe(all(z.text() for z, _t in s.anzahl.values()), "P3 Stammdaten: jede Karte mit Anzahl oder Beschreibung")
ziel = next(w for t, w, n in s.eintraege if n == "werkstoffe")
s.oeffnen(ziel)
QApplication.processEvents()
pruefe(f.reiter.currentWidget() is f.bereich and f.bereich.unter.currentWidget() is ziel,
       "P4 Öffnen führt zur selben Seite unter Einstellungen")

f.close()
import qt_beenden  # noqa: E402
if fehler:
    print(f"\n{len(fehler)} Fehler")
    qt_beenden.beenden(1)
print("Alle Tests OK")
qt_beenden.beenden(0)
