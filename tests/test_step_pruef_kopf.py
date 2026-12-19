"""Kopf des STEP-Prüfdialogs (Masterplan STEP-Import-Dialog, Paket S2, 16.12.2026): step_pruef_kopf.

- Statuschips oben (Alle · Zu prüfen · Nicht übernehmbar · Sicher mit Zahl), Klick filtert, Häkchen nur_pruefen zieht mit
- Chips ohne Teile ausgeblendet, bei lauter sicheren Teilen die ganze Zeile; nichts mehr zu prüfen = Filter zurück auf „Alle“
- Aufgabenband „Offene Punkte (n)“: zählt die sichtbaren Hinweiszeilen, ohne offene Punkte ausgeblendet
- Statuschips, Nächstes prüfen und Passt stehen über der Liste (nicht mehr in der Werteleiste unten)
- S5: Werte setzen als Auswahlleiste (ab zwei markierten Teilen oder Knopf „Werte setzen …“)
- S6: Fuß mit Zusammenfassung, „Übernehmen ▾“
- S3: Liste ohne eingebettete Auswahlfelder (Wert als Text, Auswahlfeld erst beim Klick), Gruppenkopf Baugruppe wählt
  Einzelteile/Satz/Schweißbaugruppe, Datei-Sprung mit Status, „Spalten ▾“ je Arbeitsplatz gemerkt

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

# S3: ruhige Liste – keine eingebetteten Auswahlfelder, Wert steht als Text in der Zelle
from PySide6.QtWidgets import QComboBox, QSpinBox  # noqa: E402
from rohrlaser import spaltenbreite  # noqa: E402
from rohrlaser.step_pruef_zellen import ZellAuswahl, ZellZahl, zelle  # noqa: E402

spaltenbreite.speicher_setzen(db)
d3 = StepPruefDialog(None, [gut, unsicher, kaputt], k, "S235-10219", 1)
d3.resize(1350, 720)
d3.show()
app.processEvents()
z0 = d3.zeilen[0]
assert isinstance(z0.pr, ZellAuswahl) and isinstance(z0.ws, ZellAuswahl) and isinstance(z0.sp, ZellZahl)
for zz in d3.zeilen:
    for c in (d3.SP_ART, d3.SP_PROFIL, d3.SP_WERKSTOFF, d3.SP_STUECK):
        assert d3.baum.indexWidget(d3.baum.indexFromItem(zz.it, c)) is None, c    # kein Fenster in der Zelle
        assert zelle(zz.it, c) is d3.baum.itemWidget(zz.it, c)
assert z0.it.text(d3.SP_PROFIL) == z0.pr.currentText() and z0.it.text(d3.SP_STUECK) == str(z0.sp.value())
assert z0.it.text(d3.SP_WERKSTOFF) == z0.ws.currentText()
# Klick bzw. F2 öffnet das Auswahlfeld (gleiche Einträge), die Wahl landet in der Zelle
d3.baum.setCurrentItem(z0.it, d3.SP_WERKSTOFF)
assert d3.baum.zelle_bearbeiten()
ed = d3.baum.indexWidget(d3.baum.indexFromItem(z0.it, d3.SP_WERKSTOFF))
assert isinstance(ed, QComboBox) and ed.count() == z0.ws.count() and ed.currentText() == z0.ws.currentText()
neu = next(i for i in range(ed.count()) if ed.itemText(i) and ed.itemText(i) != z0.ws.currentText()
           and ed.model().item(i).isEnabled())
ed.activated.emit(neu)
app.processEvents()
assert z0.ws.currentText() == ed.itemText(neu) == z0.it.text(d3.SP_WERKSTOFF), z0.ws.currentText()
assert d3.baum.indexWidget(d3.baum.indexFromItem(z0.it, d3.SP_WERKSTOFF)) is None, "Feld wieder zu"
d3.baum.zelle_bearbeiten(z0.it, d3.SP_STUECK)
sp = d3.baum.indexWidget(d3.baum.indexFromItem(z0.it, d3.SP_STUECK))
assert isinstance(sp, QSpinBox)
sp.setValue(7)
from PySide6.QtTest import QTest  # noqa: E402
QTest.keyClick(sp, Qt.Key_Return)       # Eingabetaste übernimmt (Qt schließt das Feld verzögert)
for _ in range(3):
    app.processEvents()
assert z0.sp.value() == 7 and z0.it.text(d3.SP_STUECK) == "7", z0.sp.value()
assert not d3.baum.zelle_bearbeiten(z0.it, d3.SP_HINWEIS)
ok("S3: Liste ohne eingebettete Auswahlfelder, Auswahlfeld erst beim Klick/F2, Wahl steht als Text in der Zelle")

# Spalten ▾ je Arbeitsplatz gemerkt; Datei-Sprung mit Status je Datei
assert d3.baum.isColumnHidden(d3.SP_LAENGE)
d3.spalten_knopf.menu().aboutToShow.emit()
a = next(a for a in d3.spalten_knopf.menu().actions() if a.text() == d3.SPALTEN[d3.SP_LAENGE])
a.setChecked(True)
assert not d3.baum.isColumnHidden(d3.SP_LAENGE)
assert spaltenbreite.gemerkte_wahl(d3.SPALTEN_MERKEN)["an"] == [d3.SPALTEN[d3.SP_LAENGE]]
d3.datei_sprung.menu().aboutToShow.emit()
texte = [a.text() for a in d3.datei_sprung.menu().actions()]
assert texte == ["1 · gut.step – 1 Teil · ✓", "2 · unsicher.step – 1 Teil · 1 prüfen",
                 "3 · kaputt.step – 0 Teile · 1 nicht übernehmbar"], texte
d3.datei_sprung.menu().actions()[2].trigger()
assert d3.datei == "kaputt.step"
d3.close()
d4 = StepPruefDialog(None, [gut], k, "S235-10219", 1)
assert not d4.baum.isColumnHidden(d4.SP_LAENGE), "Spaltenwahl gemerkt"
d4.spalte_zeigen(d4.SP_LAENGE, False)
assert not spaltenbreite.gemerkte_wahl(d4.SPALTEN_MERKEN).get("an")
d4.close()
ok("S3: „Spalten ▾“ je Arbeitsplatz gemerkt, Datei-Sprung ▾ mit Teilen und offenen Punkten je Datei")

# Gruppenkopf einer Datei mit mehreren Teilen: Einzelteile (Vorgabe) / Satz / Schweißbaugruppe
bg = [dict(zip(step_messen.SPALTEN, z)) for z in step_messen.zeilen(HIER / "step_satz" / "T08_Gestell_Baugruppe.step",
                                                                     netze)]
d5 = StepPruefDialog(None, bg, k, "S235-10219", 1)
datei = next(iter(d5.mehrteilig))
kopfz = d5.baugruppen[datei]
from rohrlaser.step_pruef_zellen import ROLLE_KOPF  # noqa: E402
assert d5.bauart(datei) == "einzeln" and kopfz.text(0).endswith("als Einzelteile"), kopfz.text(0)
assert kopfz.data(0, ROLLE_KOPF), "▾ hinter dem Gruppenkopf"
assert [a.text() for a in d5.bauart_menue(datei).actions()] == [t for _, t in d5.BAUARTEN]
d5.bauart_setzen(datei, "satz")
assert d5.saetze.get(datei) and not d5.baugruppe.get(datei) and d5.satz_knopf.isChecked()
assert "1 Satz" in kopfz.text(0), kopfz.text(0)
d5.bauart_setzen(datei, "schweiss")
assert d5.bauart(datei) == "schweiss" and "als Schweißbaugruppe" in kopfz.text(0) and d5.bg_haken.isChecked()
assert next(a for a in d5.bauart_menue(datei).actions() if a.isChecked()).text() == "Als Satz und Schweißbaugruppe"
d5.bauart_setzen(datei, "einzeln")
assert d5.bauart(datei) == "einzeln" and not d5.bg_haken.isChecked() and kopfz.text(0).endswith("als Einzelteile")
d5.close()
ok("S3: Gruppenkopf der Baugruppe wählt Einzelteile (Vorgabe), Satz oder Schweißbaugruppe")
