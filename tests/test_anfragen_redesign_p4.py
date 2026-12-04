"""A-2026-004 Paket 4: Arbeitsliste der Anfrageverwaltung (Freigabe Patrick 03.12.2026, Designkonzept Abschnitt 2).

  A1 Navigation links: Gruppen Arbeitsliste/Ablage, Neu/Meine/Erledigt nur einmal, Zähler = bisherige Zähler,
     Wahl schaltet Ordner bzw. Statusfilter, Markierung folgt dem Zustand (auch Startseiten-Filter)
  A2 Filter: Bearbeiter/Kunde/Priorität sichtbar, Weitere Filter aufklappbar, Sortierung = Wichtig zuerst,
     aktive Filter als Chips mit ✕, „Alle zurücksetzen“
  A3 Liste: Einträge (Spalten 1-7 ausgeblendet, Zeichnen ohne Fehler) oder Tabelle (kompakt); Leerzustand mit bzw.
     ohne „Filter zurücksetzen“; Kontextmenü mit Hauptaktion zuerst und Löschen abgesetzt am Ende
  A4 Schmal: Navigation als Klappliste; Tastatur Alt+1 … Alt+0, Strg+F, F5

Aufruf: python tests/test_anfragen_redesign_p4.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QPixmap, QShortcut  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import anfragen  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_ansicht as aan  # noqa: E402
from rohrlaser import anfragen_liste as ali  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
ALT = (datetime.datetime.now() - datetime.timedelta(minutes=30)).timestamp()


def ablegen(ordner, name, inhalt):
    o = ordner / Path(name).stem
    o.mkdir(parents=True, exist_ok=True)
    p = o / name
    p.write_bytes(inhalt)
    os.utime(p, (ALT, ALT))
    return p


db = Datenbank(tmp / "prog" / "rohrlaser.db")
db.einstellung_setzen("benutzer_kuerzel", "PB")
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
inbox = tmp / "Eingang"
inbox.mkdir()
db.einstellung_setzen(anfragen.EINSTELLUNG, str(inbox))
for n in ("rohr_a", "rohr_b", "rohr_c"):
    ablegen(inbox, f"{n}.step", b"ISO-10303-21; " + n.encode())
fenster = Hauptfenster(db, tmp / "prog", stumm=True)
seite = fenster.anfragen_seite
seite.resize(1500, 800)
seite.neu_laden()
nr = {a.betreff: a.nr for a in seite.akten}
seite.waehlen(nr["rohr_a"])
seite.uebernehmen()

# ---------------------------------------------------------------------------------------------- A1
nav = seite.ansicht
assert nav.schluessel() == [k for k, _t, _a in aan.ANSICHTEN] and len(nav.schluessel()) == 10
titel = [nav.eintraege[k].text(0) for k in nav.schluessel()]
assert titel.count("Neu") == 1 and titel.count("Meine") == 1 and titel.count("Erledigt") == 1, titel
assert [nav.topLevelItem(i).text(0) for i in range(2)] == ["Arbeitsliste", "Ablage"]
assert nav.eintraege["neu"].text(1) == "2" and nav.eintraege[ak.BEARBEITUNG].text(1) == "1"
assert seite.zaehler["neu"].text() == "Neu  2" and seite.zaehler[ak.BEARBEITUNG].text() == "In Bearbeitung  1"
assert nav.gewaehlt() == ak.BEARBEITUNG                 # Übernehmen wechselt in „In Bearbeitung“ (wie bisher)
nav.setCurrentItem(nav.eintraege["neu"])               # wie ein Klick
assert seite.ordner == "neu" and not seite.status_filter and sorted(seite.zeilen()) == sorted([nr["rohr_b"],
                                                                                                nr["rohr_c"]])
nav.setCurrentItem(nav.eintraege["kalkulation"])
assert seite.status_filter == "kalkulation" and seite.status_knoepfe["kalkulation"].isChecked()
assert not any(e.isChecked() for e in seite.zaehler.values())
seite.status_waehlen("kalkulation")                     # noch einmal: zurück zum Ordner
assert seite.status_filter == "" and nav.gewaehlt() == "neu" and seite.zaehler["neu"].isChecked()
seite.filter_setzen("ueberfaellig")
assert nav.gewaehlt() is None and "ampel" in seite.chips.chips
seite.chips.chips["ampel"].weg.click()
assert seite.ampel_filter == "" and nav.gewaehlt() == "neu"
seite.zaehler[ak.GELOESCHT].click()
assert seite.ordner == ak.GELOESCHT and nav.gewaehlt() == ak.GELOESCHT
seite.ordner_waehlen("neu")
ok("Navigation: zwei Gruppen, je Ansicht einmal, Zähler wie bisher, Wahl und Markierung folgen dem Zustand")

# ---------------------------------------------------------------------------------------------- A2
assert seite.weitere_filter.isHidden()
seite.k_weitere_filter.click()
assert not seite.weitere_filter.isHidden() and len(seite.schnell) == 11
seite.k_weitere_filter.click()
assert seite.chips.isHidden()
seite.suche.setText("rohr_b")
assert list(seite.chips.chips) == ["suche"] and seite.zeilen() == [nr["rohr_b"]]
seite.filter_prio.setCurrentIndex(1)
assert set(seite.chips.chips) == {"suche", "prio"} and not seite.k_filter_zurueck.isHidden()
seite.chips.chips["prio"].weg.click()
assert seite.filter_prio.currentIndex() == 0 and list(seite.chips.chips) == ["suche"]
seite.schnell["ohne"].setChecked(True)
assert "schnell_ohne" in seite.chips.chips
seite.k_filter_zurueck.click()
assert seite.chips.isHidden() and seite.suche.text() == "" and not seite.schnell["ohne"].isChecked()
seite.sortierung.setCurrentIndex(1)
seite.sortierung.activated.emit(1)
assert seite.wichtig_zuerst.isChecked()
seite.wichtig_zuerst.setChecked(False)
assert seite.sortierung.currentIndex() == 0
ok("Filter: drei sichtbar, Weitere aufklappbar, Chips mit ✕, Alle zurücksetzen, Sortierung Wichtig zuerst")

# ---------------------------------------------------------------------------------------------- A3
t = seite.tabelle
assert all(t.isColumnHidden(c) for c in range(1, t.columnCount())) and t.horizontalHeader().isHidden()
assert t.verticalHeader().defaultSectionSize() > 2 * t.fontMetrics().height()
seite.show()
app.processEvents()
pm = QPixmap(t.viewport().size())
t.viewport().render(pm)                                  # Einträge zeichnen ohne Fehler
idx = t.model().index(0, 0)
chips = t.itemDelegateForColumn(0).chips(idx)
assert chips and chips[0][0].startswith(ak.STATUS_TEXT[ak.NEU]), chips
seite.k_dichte.click()
assert not any(t.isColumnHidden(c) for c in range(t.columnCount())) and not t.horizontalHeader().isHidden()
seite.k_dichte.click()
assert t.isColumnHidden(1)
seite.suche.setText("gibt es nicht")
assert t.rowCount() == 0 and not seite.leer.isHidden() and not seite.leer.knopf.isHidden()
assert "Keine Treffer" in seite.leer.text.text()
seite.leer.knopf.click()
assert t.rowCount() == 2 and seite.leer.isHidden()
seite.ordner_waehlen(ak.GELOESCHT)
assert t.rowCount() == 0 and not seite.leer.isHidden() and seite.leer.knopf.isHidden()
assert seite.leer.text.text() == "Keine Anfragen in dieser Ansicht."
seite.ordner_waehlen("neu")
seite.waehlen(nr["rohr_b"])
m = ali.menue(seite)
texte = [a.text() for a in m.actions()]
assert texte[0] == "Übernehmen" and m.actions()[0].font().bold(), texte
assert texte[-1] == "Löschen …" and m.actions()[-2].isSeparator(), texte
assert "Priorität" in texte and "Kalkulieren" in texte and "Erledigt" not in " ".join(texte)
db.nur_lesen = True
seite._knoepfe(seite.akte())
m = ali.menue(seite)
q = next(a for a in m.actions() if a.text() == "Übernehmen")
assert not q.isEnabled() and q.toolTip().startswith("Lesemodus")
db.nur_lesen = False
seite._knoepfe(seite.akte())
assert ali.kontextmenue(seite, t.visualItemRect(t.item(0, 0)).center()) is not None
ok("Liste: Einträge und Tabelle, Leerzustand mit/ohne Filter-Knopf, Kontextmenü wie die Aktionsleiste")

# ---------------------------------------------------------------------------------------------- A4
aan.breite_anpassen(seite, 1000)
assert seite.ansicht.isHidden() and not seite.ansicht_box.isHidden()
assert seite.ansicht_box.currentData() == "neu" and seite.ansicht_box.itemText(0) == "Neu (2)"
seite.ansicht_box.activated.emit(seite.ansicht_box.findData(ak.ERLEDIGT))
assert seite.ordner == ak.ERLEDIGT
aan.breite_anpassen(seite, 1500)
assert not seite.ansicht.isHidden() and seite.ansicht_box.isHidden()
tasten = {s.key().toString() for s in seite.findChildren(QShortcut)}
assert {f"Alt+{i}" for i in range(10)} <= tasten and "F5" in tasten, tasten
alt3 = next(s for s in seite.findChildren(QShortcut) if s.key().toString() == "Alt+3")
alt3.activated.emit()
assert seite.status_filter == "pruefen"
assert seite.findChildren(QShortcut) and Qt.WidgetWithChildrenShortcut == alt3.context()
ok("Schmal: Navigation als Klappliste; Alt+1 … Alt+0, Strg+F, F5")
seite.hide()
app.processEvents()
print("Alle Tests bestanden.")
