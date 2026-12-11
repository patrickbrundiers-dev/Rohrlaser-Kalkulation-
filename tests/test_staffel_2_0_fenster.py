"""C-2026-010 Paket C: Fenster einer Stufe.

1. U-07: Kalkulationswerte an einem Ort – die Gruppe Kalkulation der Angebotsdaten steht im Reiter Einstellungen und
   wird weiter mit den Angebotsdaten gespeichert (eine Transaktion, C-2026-008).
2. U-08: Knöpfe „Speichern und schließen“, „Speichern und rechnen“, „Abbrechen“.
3. U-09: Mengenfehler sofort an der Zelle (Menge fehlt, bis < ab, Menge doppelt / Überschneidung mit einer anderen
   Stufe, Grund für Preis von Hand) – dieselben Texte wie beim Speichern bzw. in der Prüfspalte.

Aufruf: python tests/test_staffel_2_0_fenster.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import beispiel_angebot  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialogButtonBox  # noqa: E402
from rohrlaser import staffeln  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.staffel_seite import StufeDialog  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
aid = beispiel_angebot.anlegen(db)
for st in db.staffel_stufen(aid):
    db.staffel_stufen_loeschen([st["id"]])
s1 = db.staffel_stufe_neu(aid, dict(bezeichnung="klein"))
db.staffel_neu(aid, dict(schluessel="10", menge=10, stufe_id=s1))
s2 = db.staffel_stufe_neu(aid, dict(bezeichnung="groß"))
db.staffel_neu(aid, dict(schluessel="10", menge=50, stufe_id=s2))
s = fenster.angebot_oeffnen(aid)
assert s.optimieren()
s.neu_laden()
s.staffelpreise_rechnen()
seite = s.st_seite


def stufe(sid):
    return next(x for x in seite.modell.daten if x["id"] == sid)


d = StufeDialog(seite, stufe(s2))

# ------------------------------------------------------------------ 1 Kalkulation an einem Ort
box = d.daten_seite.boxen["Kalkulation"]
einst = d.gruppen["Einstellungen"].widget(0)
assert einst.isAncestorOf(box) and not d.daten_seite.isAncestorOf(box)
assert all(box.isAncestorOf(d.daten_seite.felder[n]) for n in ("maschine", "stange", "gewinn_material"))
assert all(not d.daten_seite.boxen[t].isAncestorOf(d.daten_seite.felder["stange"]) for t in d.daten_seite.boxen
           if t != "Kalkulation")
d.daten_seite.felder["stange"].setText("6500")
assert d.uebernehmen()
assert staffeln.kopf_werte(stufe(s2)).get("stange") == 6500
d.daten_seite.felder["stange"].setText("")
assert d.uebernehmen() and "stange" not in staffeln.kopf_werte(stufe(s2))
ok("Gruppe Kalkulation im Reiter Einstellungen, gespeichert mit den Angebotsdaten")

# ------------------------------------------------------------------ 2 Knöpfe
texte = [b.text() for b in d.knoepfe.buttons()]
assert {"Speichern und schließen", "Speichern und rechnen", "Abbrechen"} == set(texte), texte
assert d.knoepfe.button(QDialogButtonBox.Ok).text() == "Speichern und schließen"
ok(f"Knöpfe: {texte}")

# ------------------------------------------------------------------ 3 Fehler sofort
r = next(i for i, (schl, _, _) in enumerate(d.auswahl) if schl == "10")
assert d.mengen_fehler.text() == "" and d.zeile_fehler(r) is None
d.mengen.item(r, 2).setText("10")                    # wie Stufe 1
col, text = d.zeile_fehler(r)
assert col == 2 and "Menge doppelt" in text and "Menge doppelt" in d.mengen_fehler.text()
assert d.mengen.item(r, 2).toolTip() == text
d.mengen.item(r, 2).setText("5")                     # 5 … offen bis 9 (nächste Stufe 10) – kein Fehler
assert d.zeile_fehler(r) is None
d.mengen.item(r, 3).setText("20")                    # 5–20 überschneidet Stufe 1 (10)
col, text = d.zeile_fehler(r)
assert col == 3 and "überschneidet" in text, text
d.mengen.item(r, 3).setText("3")
assert d.zeile_fehler(r) == (3, d.zeile_fehler(r)[1]) and "kleiner" in d.zeile_fehler(r)[1]
d.mengen.item(r, 3).setText("")
d.mengen.item(r, 2).setText("")
assert d.zeile_fehler(r)[0] == 2 and "Menge ab eintragen" in d.mengen_fehler.text()
d.mengen.item(r, 2).setText("50")
d.mengen.item(r, 5).setText("9,99")
assert d.zeile_fehler(r)[0] == 6
d.mengen.item(r, 5).setText("")
assert d.zeile_fehler(r) is None and d.mengen_fehler.text() == ""
assert d.mengen.item(r, 2).toolTip() == ""
ok("Mengenfehler sofort an der Zelle: fehlt, bis < ab, doppelt, Überschneidung, Grund")

# Prüfung vor dem Speichern deckt sich mit der Prüfspalte nach dem Speichern
d.mengen.item(r, 2).setText("10")
_, vorher = d.zeile_fehler(r)
assert d.uebernehmen()
seite.stand()
pruef = seite.modell.pruefung(stufe(s2))
assert pruef.startswith("FEHLER") and "Menge doppelt" in pruef and "Menge doppelt" in vorher
ok("gleiche Aussage wie die Prüfspalte nach dem Speichern")

d.reject()
fenster.close()
print("OK: Fenster der Stufe (C-2026-010 Paket C)")
