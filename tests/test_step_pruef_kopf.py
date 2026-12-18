"""Kopf des STEP-Prüfdialogs (Masterplan STEP-Import-Dialog, Paket S2, 16.12.2026): step_pruef_kopf.

- Statuschips oben (Alle · Zu prüfen · Nicht übernehmbar · Sicher mit Zahl), Klick filtert, Häkchen nur_pruefen zieht mit
- Chips ohne Teile ausgeblendet, bei lauter sicheren Teilen die ganze Zeile; nichts mehr zu prüfen = Filter zurück auf „Alle“
- Aufgabenband „Offene Punkte (n)“: zählt die sichtbaren Hinweiszeilen, ohne offene Punkte ausgeblendet
- Statuschips, Nächstes prüfen und Passt stehen über der Liste (nicht mehr in der Werteleiste unten)
- S5: Werte setzen als Auswahlleiste (ab zwei markierten Teilen oder Knopf „Werte setzen …“)
- S6: Fuß mit Zusammenfassung, „Übernehmen ▾“

Aufruf: python tests/test_step_pruef_kopf.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import step_messen  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

app = QApplication.instance() or QApplication([])

from rohrlaser import step_pruef_kopf as kopf, stil  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

stil.anwenden(app, "hell")


def ok(text):
    print("OK    ", text)


# 1) Regeln des Filters
assert kopf.sichtbar("gruen", "alle") and kopf.sichtbar(None, "gruen")
assert kopf.sichtbar("gelb", "pruefen") and kopf.sichtbar("rot", "pruefen") and not kopf.sichtbar("gruen", "pruefen")
assert kopf.sichtbar("rot", "rot") and not kopf.sichtbar("gelb", "rot") and not kopf.sichtbar("gelb", "gruen")
ok("Filter: Alle, Zu prüfen (gelb+rot), Nicht übernehmbar (rot), Sicher (grün)")

# 2) Aufgabenband
a, b = QLabel("eins"), QLabel("zwei")
b.hide()
band = kopf.Aufgabenband([a, b])
assert not band.isHidden() and "Offene Punkte (1)" in band.titel.text()
b.show()
assert "Offene Punkte (2)" in band.titel.text()
a.hide()
b.hide()
assert band.isHidden() and "(0)" in band.titel.text()
a.setVisible(True)
assert not band.isHidden()
ok("Aufgabenband zählt sichtbare Hinweiszeilen, ohne offene Punkte ausgeblendet")

# 3) im Prüfdialog
from rohrlaser.step_dialog import StepPruefDialog  # noqa: E402

tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
k = db.kontext()
netze = Path(tempfile.mkdtemp(dir=tmp))
mw = [dict(zip(step_messen.SPALTEN, z)) for z in step_messen.zeilen(HIER / "step_anbau" / "A01_RE60x40x3_ohne_Anbau.step",
                                                                     netze)]
gut = dict(mw[0], datei="gut.step", artikel="GUT", sicherheit="", pruefstatus="plausibel", anbauteile="")
unsicher = dict(gut, datei="unsicher.step", artikel="UNSICHER", sicherheit="wandstaerke=unsicher")
kaputt = dict(gut, datei="kaputt.step", artikel="KAPUTT", fehler="kein Rohrteil erkannt", profilform="")
d = StepPruefDialog(None, [gut, unsicher, kaputt], k, "S235-10219", 1)
d.resize(1350, 720)
d.show()
app.processEvents()
ch = d.status_chips.knoepfe
assert [ch[x].text() for x in ("alle", "pruefen", "rot", "gruen")] == \
    ["Alle  3", "! Zu prüfen  2", "✕ Nicht übernehmbar  1", "✓ Sicher  1"], [c.text() for c in ch.values()]
assert all(c.isVisible() for c in ch.values()) and ch["alle"].isChecked()
# über der Liste: Chips, Nächstes prüfen, Passt liegen im Kopf, nicht in der Werteleiste
for w in (d.status_chips, d.naechst_knopf, d.passt_knopf):
    assert d.kopf.isAncestorOf(w) and not d.leiste.isAncestorOf(w), w
assert d.kopf.isAncestorOf(d.befund_filter)
assert d.ampel_info.isHidden() and "1 sicher erkannt" in d.status_chips.toolTip()
ch["rot"].click()
assert d.ampel_filter == "rot" and not d.nur_pruefen.isChecked()
fehler = list(d.fehler_gruppen.values())          # nicht übernehmbare Teile stehen in eigenen Gruppen
assert fehler and all(zz.it.isHidden() for zz in d.zeilen) and not any(g.isHidden() for g in fehler)
ch["gruen"].click()
assert sorted(zz.ampel for zz in d.zeilen if not zz.it.isHidden()) == ["gruen"] and all(g.isHidden() for g in fehler)
d.nur_pruefen.setChecked(True)          # alter Schalter wirkt wie der Chip
assert ch["pruefen"].isChecked() and sorted(zz.ampel for zz in d.zeilen if not zz.it.isHidden()) == ["gelb"]
assert not any(g.isHidden() for g in fehler)
ch["alle"].click()
assert not d.nur_pruefen.isChecked() and all(not zz.it.isHidden() for zz in d.zeilen)
assert d.aufgaben.isHidden() == (not d.aufgaben.offen())
ok("Prüfdialog: Statuschips mit Zahlen über der Liste, Klick filtert, „Nur zu prüfende“ zieht mit")

# S5: Auswahlleiste erst ab zwei markierten Teilen oder über „Werte setzen …“
assert not d.auswahl.isVisible() and d.auswahl.isAncestorOf(d.alle_ws) and d.auswahl.isAncestorOf(d.alle_profil)
d.zeilen[0].it.setSelected(True)
assert not d.auswahl.isVisible()
d.zeilen[1].it.setSelected(True)
assert d.auswahl.isVisible() and d.auswahl.text.text() == "2 Teile ausgewählt", d.auswahl.text.text()
d.baum.clearSelection()
assert not d.auswahl.isVisible()
d.werte_knopf.setChecked(True)
assert d.auswahl.isVisible() and d.auswahl.text.text() == "Werte setzen:"
ws = d.alle_ws.itemText(1)
d.alle_ws.setCurrentIndex(1)
next(b for t, b in ((b.text(), b) for b in d.auswahl.findChildren(type(d.werte_knopf))) if t == "Für alle").click()
assert all(zz.ws.currentText() == ws for zz in d.zeilen if getattr(zz, "ws", None) is not None), ws
# S6: Fuß mit Zusammenfassung, „Übernehmen“ als Standardknopf, PDF/fertigstellen im Menü ▾
d.vorpruefung_zeigen()
n = sum(1 for m in d.messwerte if m.get("_uebernehmen"))
assert n >= 1 and d.fuss_text.text() == f"{n} von 3 Teilen werden übernommen", d.fuss_text.text()
next(zz for zz in d.zeilen if zz.it.checkState(0) == Qt.Checked).it.setCheckState(0, Qt.Unchecked)
d.vorpruefung_zeigen()
assert d.fuss_text.text() == f"{n - 1} von 3 Teilen werden übernommen", d.fuss_text.text()
assert d.uebernehmen_knopf.isDefault() and d.uebernehmen_knopf.text() == "Übernehmen"
assert [a.text() for a in d.mehr_knopf.menu().actions()] == ["Übernehmen und Angebot (PDF)",
                                                            "Übernehmen und fertigstellen"]
d._auswahl_aufheben()
assert not d.werte_knopf.isChecked() and not d.auswahl.isVisible()
d.close()
ok("S5: Werte setzen als Auswahlleiste ab zwei markierten Teilen oder über „Werte setzen …“, „Für alle“ wirkt")

d2 = StepPruefDialog(None, [gut], k, "S235-10219", 1)
d2.show()
app.processEvents()
assert not d2.status_chips.isVisible() and d2.status_chips.knoepfe["alle"].text() == "Alle  1"
assert not d2.naechst_knopf.isVisible()
d2.close()
ok("nur sichere Teile: keine Statuschips, kein „Nächstes prüfen“ (nichts zu filtern)")
