"""Nebenfenster des STEP-Imports wie der Prüfdialog (Masterplan STEP-Import-Dialog, Paket S8, 18.12.2026).

- Zukaufteile: Seitenkopf, Statuschips mit Zahl statt Auswahlliste, Leerzustand (keine Zukaufteile bzw. Filter ohne
  Treffer mit „Filter zurücksetzen“), Aktionen unten links, Schließen rechts
- 3D-Ansicht der Positionen: Kopf mit Stand (STEP / Eingaben / ohne 3D), Leerzustand ohne Positionen
- Klassifizierung: Kopf, Karten, Verlauf mit Leerzustand, Hauptknopf „Klasse übernehmen“
- Importanalyse: Kopf mit Stand, CSV links, Schließen rechts
- Schnellkalkulation: dieselben Statuschips wie im Prüfdialog, Filter blendet Zeilen aus
- Enter schließt keines der Fenster (kein Knopf ist Vorgabe)

Aufruf: python tests/test_step_nebenfenster.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])

from rohrlaser import step, stil  # noqa: E402
from rohrlaser.step_dialog import Positionen3DDialog, ZukaufteileDialog  # noqa: E402

stil.anwenden(app, "hell")


def ok(text):
    print("OK    ", text)


def enter_schliesst_nicht(d):
    d.show()
    app.processEvents()
    assert not any(b.autoDefault() or b.isDefault() for b in d.fuss.findChildren(QPushButton)), d
    QTest.keyClick(d, Qt.Key_Return)
    app.processEvents()
    assert d.isVisible(), "Enter hat das Fenster geschlossen"


# ---------------------------------------------------------------- Positionen in 3D
p = Positionen3DDialog(None, [], {})
assert p.stapel.ist_leer() and "keine Positionen" in p.stapel.leerzustand.text.text()
assert p.kopf.titel.text() == "3D-Ansicht der Positionen" and p.fuss.schliessen is not None
pos = [dict(id=1, pos=10, artikel="A-1", laenge=500.0), dict(id=2, pos=20, artikel="A-2", laenge=300.0)]
p = Positionen3DDialog(None, pos, {}, 0, bearbeiten=lambda r: None, erzeugen=lambda x: None)
assert not p.stapel.ist_leer() and p.liste.rowCount() == 2
assert "2 Positionen · 0 mit 3D aus der STEP · 2 ohne 3D · Doppelklick öffnet den Editor" == p.kopf.untertitel.text(), \
    p.kopf.untertitel.text()
assert any(b.text() == "Im Editor öffnen" for b in p.findChildren(QPushButton))
enter_schliesst_nicht(p)
p.close()
ok("3D-Ansicht der Positionen: Kopf mit Stand, Leerzustand ohne Positionen, Im Editor öffnen unten links")


# ---------------------------------------------------------------- Zukaufteile (Prüfdialog nachgestellt)
class Pruef(QWidget):
    def __init__(self, zeilen):
        super().__init__()
        self.zeilen_daten, self.messwerte, self.baugruppen, self.nachmessen = zeilen, [{}, {}, {}, {}], {}, None
        self.gesetzt = []

    def zukaufteil_zeilen(self):
        return [dict(z) for z in self.zeilen_daten]

    def zukauf_setzen(self, ind, an):
        self.gesetzt.append((tuple(ind), an))

    def zukauf_ablehnen(self, ind):
        return False


def zeile(status, kategorie, i):
    return dict(status=status, kategorie=kategorie, anzahl=2, bezeichnung=f"Teil {i}", norm="", groesse="M8",
                groesse_quelle="Name", vertrauen="sicher", grund="Name", datei="a.step", indizes=[i])


leer_pd = Pruef([])
z = ZukaufteileDialog(leer_pd)
assert z.stapel.ist_leer() and "keine Zukaufteile" in z.stapel.leerzustand.text.text()
assert not z.status.isVisibleTo(z) and not any(b.isEnabled() for b in z.sammel_knoepfe)
assert not z.zurueck_knopf.isEnabled() and not z.stapel.leerzustand.knopf.isVisibleTo(z)
z.close()
pd = Pruef([zeile("ins Angebot", "Schraube", 0), zeile("Vorschlag", "Scheibe", 1), zeile("Vorschlag", "Stift", 2),
            zeile("nicht übernommen", "Niet", 3)])
z = ZukaufteileDialog(pd)
z.show()
app.processEvents()
assert z.kopf.titel.text() == "Zukaufteile aus der STEP-Datei" and z.status.isVisibleTo(z)
texte = {k: b.text() for k, b in z.status.knoepfe.items()}
assert texte["Alle"].endswith("4") and texte["Vorschlag"].endswith("2") and texte["ins Angebot"].endswith("1"), texte
z.status_setzen("Vorschlag")
assert [x["kategorie"] for x in z.sichtbare()] == ["Scheibe", "Stift"] and not z.stapel.ist_leer()
assert z.info.text() == "2 Zeilen, 4 Teile", z.info.text()
z.kategorie.setCurrentText("Niet")          # Vorschlag + Niet: nichts
assert z.stapel.ist_leer() and z.stapel.leerzustand.knopf.isVisibleTo(z) and not any(
    b.isEnabled() for b in z.sammel_knoepfe)
z.stapel.leerzustand.knopf.click()          # Filter zurücksetzen
assert z.status.gewaehlt() == "Alle" and z.kategorie.currentText() == "Alle" and len(z.sichtbare()) == 4
assert not z.stapel.ist_leer() and all(b.isEnabled() for b in z.sammel_knoepfe)
next(b for b in z.sammel_knoepfe if b.text() == "Keine").click()
assert pd.gesetzt[-1] == ((0, 3), False), pd.gesetzt
enter_schliesst_nicht(z)
z.close()
ok("Zukaufteile: Statuschips mit Zahl, Kategorie, Leerzustand mit „Filter zurücksetzen“, Knöpfe nur bei Treffern")

# ---------------------------------------------------------------- gemessene Teile: Klassifizierung, Analyse, Schnell
import step_messen  # noqa: E402

TMP = Path(tempfile.mkdtemp())
mw = []
for f in ("step_rp/RP03_0142-34_Gehrung45_L600.step", "step_rp/RP04_0106-35_2xD8_L700.step"):
    netze = Path(tempfile.mkdtemp(dir=TMP))
    mw += step.lade_netze([dict(zip(step_messen.SPALTEN, x)) for x in step_messen.zeilen(HIER / f, netze)], netze)
assert len(mw) == 2, len(mw)

from rohrlaser.klassifizierung_dialog import KlassifizierungDialog  # noqa: E402

k = KlassifizierungDialog(None, dict(mw[0]), "RP03", setzen=lambda kl: False)
assert k.kopf.titel.text() == "Klassifizierung" and k.kopf.untertitel.text() == "RP03"
assert k.verlauf_stapel.ist_leer() and "Noch keine Änderungen" in k.verlauf_stapel.leerzustand.text.text()
assert k.fuss.haupt is k.k_uebernehmen and k.k_uebernehmen.objectName() == "primaer"
assert k.kandidaten.rowCount() >= 1
enter_schliesst_nicht(k)
k.close()
ok("Klassifizierung: Kopf, Karten, Verlauf mit Leerhinweis, Hauptknopf „Klasse übernehmen“")

from rohrlaser.importanalyse_dialog import ImportanalyseDialog  # noqa: E402

a = ImportanalyseDialog(None, [dict(m) for m in mw])
assert a.kopf.titel.text() == "Importanalyse" and "Körper in" in a.kopf.untertitel.text()
assert a.csv_knopf.isEnabled() and a.fuss.schliessen is not None and a.fuss.haupt is a.fuss.schliessen
enter_schliesst_nicht(a)
a.close()
ok("Importanalyse: Kopf mit Stand, CSV unten links, Schließen rechts")

from rohrlaser import schnellimport as si  # noqa: E402
from rohrlaser.schnellimport_dialog import UebersichtDialog  # noqa: E402

u = UebersichtDialog(None, [dict(m) for m in mw])
ampeln = [UebersichtDialog.AMPEL[si.genauigkeit(m)[0]] for m in u.messwerte]
assert u._ampeln == ampeln and u.seitenkopf.titel.text() == "Schnellkalkulation: 2 Teile"
assert u.fuss.haupt is u.ok_knopf and u.fuss.schliessen.text() == "Abbrechen"
assert u.chips.knoepfe["alle"].text().endswith("2")
gruen = ampeln.count("gruen")
u.chips.waehlen("gruen")
u.filtern()
assert sum(not u.tabelle.isRowHidden(r) for r in range(2)) == gruen
u.chips.waehlen("alle")
u.filtern()
assert not any(u.tabelle.isRowHidden(r) for r in range(2))
enter_schliesst_nicht(u)
assert u.ergebnis is None
u.close()
ok("Schnellkalkulation: Statuschips wie im Prüfdialog filtern die Liste; Enter übernimmt nicht versehentlich")
print("\nAlle Prüfungen bestanden.")
