"""A-2026-004 Paket 3: Bausteine, Aktionsregister und Testschnittstelle der Anfrageverwaltung (Freigabe Patrick
03.12.2026, Designkonzept Abschnitt 3/4). Die alten Leisten stehen noch parallel; sichtbar ändert sich nichts.

  B1 bausteine.ansichtsliste: Gruppen nicht wählbar, Zähler mit Zeichen bei Warnung, waehlen() ohne Rückruf,
     Wahl durch den Benutzer mit Rückruf
  B2 filterchip/chipzeile: ✕ entfernt, ohne Filter ausgeblendet, „Alle zurücksetzen“ ab zwei Chips
  B3 leerzustand und aktionsmenue (Gefährliches abgesetzt am Ende, Knopf weg ohne sichtbare Einträge)
  R1 Aktionsregister vollständig: jede Aktion hat Knopf und Methode auf der Seite, jeder Ort zeigt auf eine Aktion,
     jede Aktion hat einen Ort
  S1 Testschnittstelle: zeilen(), zelle(nr, feld), kopf_text(), aktion(id) = Zustand der alten Knöpfe; Lesemodus
     sperrt mit Grund, gesperrte Aktion wird nie ausgeführt; Hauptaktion wie AnfragenSeite.hauptaktion

Aufruf: python tests/test_anfragen_redesign_p3.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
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

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import anfragen  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_aktionen as aakt  # noqa: E402
from rohrlaser import bausteine as bs  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])

# ---------------------------------------------------------------------------------------------- B1
gewaehlt = []
nav = bs.ansichtsliste([("Arbeitsliste", [("neu", "Neu"), ("meine", "Meine"), ("ueberfaellig", "Überfällig")]),
                        ("Ablage", [("erledigt", "Erledigt")])], bei_wahl=gewaehlt.append)
assert nav.objectName() == "ansichtsliste" and nav.schluessel() == ["neu", "meine", "ueberfaellig", "erledigt"]
assert nav.topLevelItemCount() == 2 and not (nav.topLevelItem(0).flags() & bs.Qt.ItemIsSelectable)
nav.zahl("neu", 4)
nav.zahl("ueberfaellig", 3, "warnung")
nav.zahl("erledigt", 0, "warnung")              # 0 = kein Warnzeichen
nav.zahl("gibtsnicht", 9)                       # unbekannt: still ignoriert
assert nav.eintraege["neu"].text(1) == "4" and nav.eintraege["ueberfaellig"].text(1) == "! 3"
assert nav.eintraege["erledigt"].text(1) == "0"
nav.waehlen("meine")
assert nav.gewaehlt() == "meine" and gewaehlt == []
nav.setCurrentItem(nav.eintraege["erledigt"])  # wie ein Klick
assert gewaehlt == ["erledigt"] and nav.gewaehlt() == "erledigt"
nav.setCurrentItem(nav.topLevelItem(0))         # Gruppentitel: kein Rückruf
assert gewaehlt == ["erledigt"]
nav.waehlen(None)
assert nav.gewaehlt() is None
ok("ansichtsliste: Gruppen, Zähler mit Zeichen, stilles Wählen, Rückruf nur bei Benutzerwahl")

# ---------------------------------------------------------------------------------------------- B2
weg = []
c = bs.filterchip("Bearbeiter PB", lambda: weg.append("pb"))
assert c.objectName() == "filterchip" and c.weg.text() == "✕" and "Bearbeiter PB" in c.weg.toolTip()
c.weg.click()
assert weg == ["pb"]
zurueck = []
zeile = bs.chipzeile(lambda: zurueck.append(1))
assert zeile.isHidden()
zeile.setzen([("bearbeiter", "Bearbeiter PB", lambda: weg.append("b"))])
assert not zeile.isHidden() and list(zeile.chips) == ["bearbeiter"] and zeile.zurueck.isHidden()
zeile.setzen([("bearbeiter", "Bearbeiter PB", lambda: weg.append("b")), ("kunde", "Kunde 10010", lambda: weg.append("k"))])
assert list(zeile.chips) == ["bearbeiter", "kunde"] and not zeile.zurueck.isHidden()
zeile.chips["kunde"].weg.click()
zeile.zurueck.click()
assert weg[-1] == "k" and zurueck == [1]
zeile.setzen([])
assert zeile.isHidden() and zeile.chips == {}
ok("filterchip/chipzeile: ✕ entfernt, leer ausgeblendet, „Alle zurücksetzen“ ab zwei Chips")

# ---------------------------------------------------------------------------------------------- B3
leer = bs.leerzustand("Keine Anfragen in dieser Ansicht.")
assert leer.objectName() == "leerzustand" and leer.knopf.isHidden()
leer.setzen("Keine Treffer für diese Suche", "Filter zurücksetzen")
assert leer.text.text() == "Keine Treffer für diese Suche" and not leer.knopf.isHidden()
klicks = []
m = bs.aktionsmenue([("loeschen", "Löschen …", lambda: klicks.append("l"), True),
                     ("notiz", "Notiz …", lambda: klicks.append("n")), ("stand", "Bearbeitungsstand …", None)])
texte = [a.text() for a in m.menue.actions()]
assert texte == ["Notiz …", "Bearbeitungsstand …", "", "Löschen …"], texte
assert m.menue.actions()[2].isSeparator() and m.aktionen["loeschen"].property("gefaehrlich") is True
assert m.text() == "Weitere Aktionen ▾" and m.objectName() == "weitere"
m.aktionen["notiz"].trigger()
assert klicks == ["n"]
for a in m.aktionen.values():
    a.setVisible(False)
m.aktualisieren()
assert m.isHidden()
m.aktionen["notiz"].setVisible(True)
m.aktualisieren()
assert not m.isHidden()
ok("leerzustand und aktionsmenue (Löschen abgesetzt am Ende, Knopf weg ohne Einträge)")

# ---------------------------------------------------------------------------------------------- R1 + S1
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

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
seite.neu_laden()

orte = set(aakt.BAND) | set(aakt.SEITE)
for haupt, sichtbar, menue in aakt.ORT.values():
    orte |= {haupt, *sichtbar, *menue}
assert orte <= set(aakt.AKTION), orte - set(aakt.AKTION)
assert set(aakt.AKTION) <= orte, set(aakt.AKTION) - orte
for a in aakt.AKTIONEN:
    assert hasattr(seite, a.knopf), a
    assert callable(getattr(seite, a.methode, None)), a
assert set(aakt.ORT) == {aakt.NEU, aakt.BEARBEITUNG, aakt.ERLEDIGT, aakt.GELOESCHT}
try:
    seite.aktion("gibtsnicht")
    raise AssertionError("unbekannte Aktion muss auffallen")
except KeyError:
    pass
ok(f"Aktionsregister: {len(aakt.AKTIONEN)} Aktionen, alle mit Knopf, Methode und Ort")

nr = {a.betreff: a.nr for a in seite.akten}
assert sorted(seite.zeilen()) == sorted(nr.values())
assert seite.zeilen() == [seite.tabelle.item(r, 0).text() for r in range(seite.tabelle.rowCount())]
seite.waehlen(nr["rohr_b"])
assert seite.zelle(nr["rohr_b"], "nr") == nr["rohr_b"] and seite.zelle(nr["rohr_b"], "betreff") == "rohr_b"
assert seite.zelle(nr["rohr_b"], "status").startswith(ak.STATUS_TEXT[ak.NEU])
assert seite.zelle("A-gibtsnicht", "status") is None
assert nr["rohr_b"] in seite.kopf_text() and "<" not in seite.kopf_text()
a = seite.akte()
assert aakt.zustand_von(a) == aakt.NEU and aakt.hauptaktion(a) == "uebernehmen"
alle = aakt.alle(seite)
for k, z in alle.items():                       # Zustand = alte Knöpfe (eine Quelle: _knoepfe)
    w = getattr(seite, aakt.AKTION[k].knopf)
    assert z.sichtbar == (not w.isHidden()) and z.frei == (z.sichtbar and w.isEnabled()), (k, z)
assert alle["uebernehmen"].sichtbar and alle["uebernehmen"].frei and alle["kalkulieren"].sichtbar
assert not alle["erledigen"].sichtbar and not alle["wiederherstellen"].sichtbar
assert seite.aktion("erledigen").ausfuehren() is None    # unsichtbar: nie ausgeführt
neu = seite.aktion("uebernehmen").ausfuehren()
assert neu is not None and neu.status == ak.BEARBEITUNG
seite.waehlen(nr["rohr_b"])
a = seite.akte()
assert aakt.zustand_von(a) == aakt.BEARBEITUNG and aakt.hauptaktion(a) == "kalkulieren"
assert seite.aktion("erledigen").sichtbar and seite.aktion("erledigen").frei
assert not seite.aktion("uebernehmen").sichtbar
assert seite.zelle(nr["rohr_b"], "bearbeiter") == "PB"
ok("Testschnittstelle: zeilen, zelle, kopf_text, aktion = alte Knöpfe; Übernehmen über das Register")

db.nur_lesen = True                             # Lesemodus: sichtbar, aber gesperrt mit Grund
seite.waehlen(nr["rohr_b"])
seite._knoepfe(seite.akte())
z = seite.aktion("erledigen")
assert z.sichtbar and not z.frei and z.grund.startswith("Lesemodus"), z
assert z.ausfuehren() is None and seite.akte().status == ak.BEARBEITUNG
db.nur_lesen = False
seite._knoepfe(seite.akte())
assert seite.aktion("erledigen").frei
erl = seite.aktion("erledigen").ausfuehren()
assert erl is not None and erl.status == ak.ERLEDIGT
assert aakt.zustand_von(erl) == aakt.ERLEDIGT and aakt.hauptaktion(erl) == "wieder"
assert aakt.zustand_von(None) is None and aakt.hauptaktion(None) is None
ok("Lesemodus sperrt mit Grund, gesperrte Aktion wird nicht ausgeführt; Erledigen über das Register")
print("Alle Tests bestanden.")
from testende import beenden  # noqa: E402
beenden()                       # Qt-Abbau beim Beenden stürzt im Container sonst manchmal ab (Segfault nach „Alle Tests bestanden“)
