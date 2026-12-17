"""UI 3.0 Paket U7 (Freigabe Patrick 16.12.2026): Formular rechts neben den Stammdaten und Markierungen in den
Einstellungen. Nur synthetische Daten im Temp-Ordner.

F1 Einheit aus dem Spaltentitel, Prüfmeldung wie beim Speichern (wert_aus_text)
F2 Formular erst ab 1400 px sichtbar; schmaler nur die Tabelle wie bisher
F3 Wahl einer Zeile füllt das Formular; Eingabe im Formular speichert über das Tabellenmodell (gleicher Wert wie Zelle)
F4 ungültige Eingabe: Fehlertext beim Tippen, nichts gespeichert
F5 Admin-Sperre: Felder nur lesbar, nichts gespeichert
F6 Einstellungen: geänderter Wert markiert (Eigenschaft zustand), gesperrter Wert mit Schloss-Hinweis
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QItemSelectionModel, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox, QLineEdit  # noqa: E402

from rohrlaser import stammdaten as sd  # noqa: E402
from rohrlaser import stammdaten_formular as sf  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import StammdatenSeite  # noqa: E402

app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
meld = []

# F1
assert sf.titel_und_einheit("Wandstärke [mm]") == ("Wandstärke", "mm")
assert sf.titel_und_einheit("Werkstoff") == ("Werkstoff", "")
f_zahl = sd.Feld("x", "Länge [mm]", "zahl", 0, 100)
assert sf.pruefmeldung(f_zahl, "50") == ""
assert "zwischen" in sf.pruefmeldung(f_zahl, "500")
assert "keine Zahl" in sf.pruefmeldung(f_zahl, "abc")
print("F1 ok")

tabelle = next(t for t in sd.TABELLEN if t.name == "werkstoffe")
seite = StammdatenSeite(db, tabelle, lambda text, fehler=False: meld.append(text))
assert hasattr(seite, "formular"), "Werkstoffe haben ein Formular"
assert not hasattr(StammdatenSeite(db, next(t for t in sd.TABELLEN if t.name == "maschinen"), print), "formular")

# F2
seite.resize(1200, 700)
seite.show()
app.processEvents()
assert seite.formular.isHidden(), "unter 1400 px kein Formular"
seite.resize(1700, 800)
app.processEvents()
assert not seite.formular.isHidden(), "ab 1400 px Formular rechts"
assert seite.liste_detail.quer()
print("F2 ok")

# F3
assert seite.filter.rowCount() > 0, "Beispieldaten Werkstoffe vorhanden"
seite.ansicht.selectionModel().setCurrentIndex(seite.filter.index(0, 0),
                                               QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
app.processEvents()
assert seite.formular.zeilen, "Formular gefüllt"
zahl_feld = next(f for f in tabelle.felder if f.art == "zahl" and f.name in seite.formular.zeilen)
spalte = next(i for i, (a, f) in enumerate(seite.modell.spalten) if a == "feld" and f.name == zahl_feld.name)
zeile = seite.formular.zeilen[zahl_feld.name]
assert isinstance(zeile.feld, QLineEdit)
_, einheit = sf.titel_und_einheit(zahl_feld.titel)
assert zeile.einheit.text() == einheit
neu = zahl_feld.von if zahl_feld.von is not None else 1
neu = neu + 1 if zahl_feld.bis is None or neu + 1 <= zahl_feld.bis else neu
zeile.feld.setText(sd.zahl_als_text(neu))
zeile.feld.editingFinished.emit()
app.processEvents()
wert = seite.modell.daten[seite.filter.mapToSource(seite.filter.index(0, 0)).row()][zahl_feld.name]
assert abs(float(wert) - neu) < 1e-9, (wert, neu)
assert seite.filter.index(0, spalte).data(Qt.ItemDataRole.EditRole) == zeile.feld.text()
print("F3 ok")

# F4
vorher = seite.modell.daten[0].get(zahl_feld.name)
zeile.feld.setText("abc")
zeile.feld.textEdited.emit("abc")
assert not zeile.fehler.isHidden() and "keine Zahl" in zeile.fehler.text()
zeile.feld.editingFinished.emit()
app.processEvents()
assert seite.modell.daten[0].get(zahl_feld.name) == vorher, "ungültig: nichts gespeichert"
print("F4 ok")

# F5
assert seite.ansicht.currentIndex().isValid(), "nach dem Speichern bleibt die Zeile gewählt"
seite.modell.admin_gesperrt = True
seite.formular.zeigen(neu=True)
zeile = seite.formular.zeilen[zahl_feld.name]
assert zeile.feld.isReadOnly() and not zeile.feld.isEnabled()
assert all(not z.feld.isEnabled() for z in seite.formular.zeilen.values() if isinstance(z.feld, QComboBox))
assert seite.formular._speichern(spalte, "7") is False
seite.modell.admin_gesperrt = False
print("F5 ok")

# F6
from rohrlaser.fenster import EinstellungenSeite  # noqa: E402
from rohrlaser import einstellungen_ordnung as ordnung  # noqa: E402

def x_ganz(e):
    return e.art == "ganz" or float(e.vorgabe).is_integer()


from rohrlaser.stammdaten import EINSTELLUNG  # noqa: E402


from rohrlaser import einstellungen_extras as ex  # noqa: E402


def passend(x):
    return x.art == "zahl" and x.bis is not None and x.vorgabe is not None and x.vorgabe < x.bis \
        and bool(ex.erlaubte([x.name]))


seite_e = next(s for s in ordnung.SEITEN if s.schluessel != "e_favoriten"
               and any(passend(EINSTELLUNG[n]) for a in s.abschnitte for n in a.namen))
es = EinstellungenSeite(db, lambda *a, **k: None, seite=seite_e)
es.resize(1200, 800)
name = next(n for n, w in es.felder.items() if n in es.zurueck)
assert es.zustand(name) == ""
e = es.liste[[x.name for x in es.liste].index(name)]
es.schutz_setzen([name])
assert es.zustand(name) == "gesperrt"
lab = es.feld_titel(name)
assert "Admin" in lab.toolTip() and lab.property("zustand") == "gesperrt"
es.schutz_setzen([])
assert es.zustand(name) == ""
# geändert: Wert vom Standard weg -> markiert, „Nur geänderte Werte“ zeigt nur ihn; ↺ -> wieder Standard
zahl = next(x for x in es.liste if x.name in es.zurueck and passend(x))
es._speichern(zahl, zahl.vorgabe + (1 if x_ganz(zahl) else 0.5))
es.neu_laden()
assert es.zustand(zahl.name) == "geaendert", zahl.name
assert es.feld_titel(zahl.name).property("zustand") == "geaendert"
es.schutz_setzen([zahl.name])      # geändert UND gesperrt: fett bleibt, Tooltip nennt beides
assert es.zustand(zahl.name) == "geaendert" and "Admin" in es.feld_titel(zahl.name).toolTip()
es.schutz_setzen([])
assert "Standard" in es.feld_titel(zahl.name).toolTip()
if es.nur_geaenderte is not None:
    es.nur_geaenderte.setChecked(True)
    sichtbar = [e.name for e, form, zeile, box in es.zeilen if form.isRowVisible(zeile)]
    assert sichtbar == [zahl.name] or set(sichtbar) <= {zahl.name} | es._geaendert, sichtbar
    assert zahl.name in sichtbar
    es.nur_geaenderte.setChecked(False)
assert es.wert_zuruecksetzen(zahl.name)
assert es.zustand(zahl.name) == ""
print("F6 ok")
print("ALLE OK")
