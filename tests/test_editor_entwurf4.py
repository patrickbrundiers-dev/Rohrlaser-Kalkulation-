"""Entwurf 4, UI-M3 (Freigabe Patrick 28.12.2026): Editoren mit größerer 3D-Ansicht und grünem Stückpreis.

E1 Ergebnisleiste: Kachel Stückpreis dezent grün (kennzahl_vk), andere Kacheln normal, Wechsel in beide Richtungen
E2 Stylesheet: grüner Wert in der Kachel, Dunkel hat eine Entsprechung
E3 Rohr-Editor: Ansichten nehmen mehr als die Hälfte der Mitte ein, 3D größer als die Skizze
E4 Statuszeile ohne übereinanderliegende Texte (Fehler: Mindestbreite bei Größenregel Ignored)
E5 Satz in 3D und Schweißbaugruppe (gruppen_rahmen): 3D-Anteil wie im Rohr-Editor (design.EDITOR_ANSICHT_ANTEIL)

Aufruf: python tests/test_editor_entwurf4.py
"""
import os
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import design, editor_ansicht, editor_ergebnis, stil, teile_editor  # noqa: E402

fehler = []


def pruefe(bedingung, text):
    print(("OK      " if bedingung else "FEHLER  ") + text)
    if not bedingung:
        fehler.append(text)


stil.anwenden(app, "hell")
leiste = editor_ergebnis.Ergebnisleiste()
leiste.kacheln_setzen([("Stückpreis", "12,34 €", ""), ("Schneidweg", "400 mm", "")])
pruefe([k.objectName() for k in leiste.kacheln] == ["kennzahl_vk", "kennzahl"], "E1 Stückpreis grün, Schneidweg normal")
leiste.kacheln_setzen([("Schneidweg", "400 mm", ""), ("Stückpreis", "12,34 €", "")])
pruefe([k.objectName() for k in leiste.kacheln] == ["kennzahl", "kennzahl_vk"], "E1 Wechsel der Reihenfolge")
pruefe("Richtpreis je Stück" not in editor_ergebnis.VK_KACHELN, "E1 Richtpreis (Einkauf) bleibt normal")

regel = f"QFrame#kennzahl_vk QLabel#kennzahlwert {{ color: {design.VK_TEXT}; }}"
pruefe(regel in stil.STIL and design.VK_TEXT in stil.UMSETZUNG["Dunkel"], "E2 grüner Wert, Dunkel umgesetzt")

import json  # noqa: E402
import tempfile  # noqa: E402
from rohrlaser import schneidweg as sw  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
k = db.kontext()
p = dict(id=7, profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=500, stueck=10,
         technik=json.dumps(dict(a={}, b={}, konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100)], quelle=sw.QUELLE)))
d = SchneidwegDialog(None, p, k.profile["QR 40x40x3"], dict(maschine="T11", stange=6000), k, db.tabellen(), db)
d.resize(1600, 900)
d.show()
for _ in range(20):
    app.processEvents()
t3, ts = d.editor.ansichten.teiler.sizes()
pruefe(t3 >= ts, f"E3 3D-Ansicht {t3} px, Skizze {ts} px im offenen Rohr-Editor")
st = d.editor.arbeitsbereich.status
teile = [st.links, st.koordinaten, st.auswahl, st.modell, st.einheit]
pruefe(all(a.geometry().right() < b.geometry().left() for a, b in zip(teile, teile[1:])),
       "E4 Statuszeile: Maus, Auswahl, Modell und Einheit liegen nebeneinander, nicht übereinander")
d.resize(1000, 700)
for _ in range(10):
    app.processEvents()
pruefe(all(a.geometry().right() < b.geometry().left() for a, b in zip(teile, teile[1:])),
       "E4 auch im schmalen Fenster")
d.reject()
pruefe(0.55 < teile_editor.ANSICHT_ANTEIL < 0.8, f"E3 Ansichten {teile_editor.ANSICHT_ANTEIL:.0%} der Mitte")


# E5 Satz in 3D und Schweißbaugruppe (gruppen_rahmen): 3D-Anteil wie im Rohr-Editor
from PySide6.QtWidgets import QDialog, QTabWidget, QVBoxLayout, QWidget  # noqa: E402
from rohrlaser import gruppen_rahmen  # noqa: E402
gd = QDialog()
gd.resize(1600, 900)
alt = QWidget()
QVBoxLayout(gd).addWidget(alt)
gr = gruppen_rahmen.GruppenRahmen(gd, alt, QWidget(), QTabWidget(), [], ansicht3d=QWidget())
o, u = gr.mitte.sizes()
pruefe(teile_editor.ANSICHT_ANTEIL == design.EDITOR_ANSICHT_ANTEIL and abs(o / (o + u) - design.EDITOR_ANSICHT_ANTEIL) < 0.02,
       f"E5 Satz in 3D/Baugruppe: 3D {o} px von {o + u} px (wie Rohr-Editor)")
gd.deleteLater()

src = Path(editor_ansicht.__file__).read_text(encoding="utf-8")
# Der gemeinsame Teiler bleibt 3:2: der Blech-Editor arbeitet in der Abwicklung (Griffe, Rechtsklick an Kanten),
# eine kleinere Skizze dort würde das Bearbeiten erschweren. Der Rohr-Editor setzt seine Höhen selbst (E3).
pruefe("self.teiler.setStretchFactor(0, 3)" in src and "self.teiler.setStretchFactor(1, 2)" in src,
       "E3 gemeinsamer Teiler unverändert (Blech-Abwicklung behält ihre Größe)")

print(f"\n{len(fehler)} Fehler" if fehler else "\nAlles in Ordnung.")
import qt_beenden  # noqa: E402
qt_beenden.beenden(1 if fehler else 0)
