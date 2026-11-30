"""STEP-Prüfsumme je Position und Bearbeitungszeit/Kosten je Kontur in der Mess-Tafel (goCAD-Abgleich 30.11.2026,
Paket 3, Freigabe Patrick 30.11.2026).

- S1 Prüfsumme: beim Übernehmen stehen SHA-256 und Größe der Datei in positionen.step_merkmale
- S2 Stand der Datei: unverändert / geändert (anderer Inhalt) / unbekannt (alte Position, Datei fehlt)
- S3 „STEP neu einlesen“: die Abfrage nennt den Stand der gemerkten Datei
- S4 Mess-Tafel: zur angeklickten Kontur Bearbeitungszeit und Kosten je Teil mit Anteil – dieselben Zahlen wie im
  Strukturbaum des Editors, nichts eigenes gerechnet

Aufruf: python tests/test_step_pruefsumme.py
"""
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import messen3d, rechnen, schneidweg as sw, step_pruefung as sp  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.messen3d import KREISMITTE  # noqa: E402


def ok(t):
    print("OK    ", t)


tmp = Path(tempfile.mkdtemp())
QUELLE = HIER / "step" / "T04_RE60x40x3_Gehrung.step"
datei = tmp / "teil.step"
datei.write_bytes(QUELLE.read_bytes())

# ------------------------------------------------------------------ S1 Prüfsumme beim Übernehmen
m = dict(datei="teil.step", koerper="1", profilform="Rechteckrohr", abm_a="60", abm_b="40", wandstaerke="3",
         laenge="500", _pfad=str(datei))
d = json.loads(sp.speicherwert(m))
assert d["pruefsumme"] == hashlib.sha256(QUELLE.read_bytes()).hexdigest() and d["groesse"] == QUELLE.stat().st_size
ohne = json.loads(sp.speicherwert(dict(m, _pfad="")))
assert "pruefsumme" not in ohne and "pruefsumme" not in json.loads(sp.speicherwert(dict(m, _pfad=str(tmp / "x.step"))))
assert sp.dateisumme(None) is None and sp.dateisumme(tmp / "fehlt.step") is None
ok("S1 SHA-256 und Größe der Datei stehen in step_merkmale; ohne Datei kein Eintrag")

# ------------------------------------------------------------------ S2 Stand der Datei
p = dict(step_merkmale=sp.speicherwert(m))
stand, text = sp.datei_stand(p, datei)
assert stand == sp.GLEICH and "unverändert" in text, (stand, text)
datei.write_bytes(QUELLE.read_bytes() + b"\n/* geaendert */\n")
stand, text = sp.datei_stand(p, datei)
assert stand == sp.GEAENDERT and text.startswith("Achtung: Die Datei wurde seit dem Einlesen am "), (stand, text)
assert sp.datei_stand(dict(step_merkmale=sp.speicherwert(dict(m, _pfad=""))), datei) == (sp.UNBEKANNT, "")
assert sp.datei_stand(p, tmp / "fehlt.step") == (sp.UNBEKANNT, "") and sp.datei_stand({}, datei)[0] == sp.UNBEKANNT
datei.write_bytes(QUELLE.read_bytes())
assert sp.datei_stand(p, datei)[0] == sp.GLEICH, "gleicher Inhalt = unverändert, auch mit neuem Dateidatum"
ok("S2 unverändert, geändert und unbekannt werden unterschieden (Inhalt zählt, nicht das Datum)")

# ------------------------------------------------------------------ S3 Abfrage „STEP neu einlesen“
from rohrlaser import angebot_fenster as af  # noqa: E402

texte = []


class Fenster:
    stumm = False


class Probe(QWidget):
    ANDERE = "andere"
    f = Fenster()

    def step_der_position(self, p):
        return datei


def exec_ersatz(box):
    texte.append(box.text())
    return 0


klasse = next(c for c in vars(af).values() if isinstance(c, type) and "step_datei_neu" in vars(c))
alt_exec = QMessageBox.exec
QMessageBox.exec = exec_ersatz
try:
    klasse.step_datei_neu(Probe(), p, eltern=None)
    datei.write_bytes(QUELLE.read_bytes() + b"\n/* geaendert */\n")
    klasse.step_datei_neu(Probe(), p, eltern=None)
    klasse.step_datei_neu(Probe(), {}, eltern=None)
finally:
    QMessageBox.exec = alt_exec
assert "unverändert" in texte[0] and "Achtung: Die Datei wurde seit dem Einlesen" in texte[1], texte
assert texte[2].rstrip().endswith("gemerkt."), texte[2]
ok("S3 „STEP neu einlesen“ nennt, ob die gemerkte Datei geändert wurde; alte Positionen ohne Zusatz")

# ------------------------------------------------------------------ S4 Mess-Tafel: Zeit und Kosten je Kontur
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

db = Datenbank(tmp / "rohrlaser.db")
k = db.kontext()
qr = k.profile["QR 40x40x3"]
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0),
               konturen=[dict(art=sw.BOHRUNG, anzahl=2, d=10, x=100, seite="oben")])
pos = dict(id=1, profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=500, stueck=10,
           technik=json.dumps(technik))
dlg = SchneidwegDialog(None, pos, qr, dict(maschine="T11", stange=6000), k, db.tabellen(), db)
bearb = dlg.editor._bearbeitungen()
assert bearb and "kontur:0" in bearb[0], bearb
a3 = dlg.editor.ansicht()
s, eur = bearb[0]["kontur:0"]
assert a3.bearbeitung["kontur:0"] == (s, eur) and a3.bearbeitung[""] == (bearb[2], bearb[3])
geo = a3.geometrie()
kreis = next(kr for kr in geo.kreise if kr.get("id") == "kontur:0")
zeilen = geo.kernwerte(dict(art=KREISMITTE, punkt=kreis["m"], element=dict(kreis, typ="kreis")))
z = next(z for z in zeilen if z.startswith("Bearbeitung"))
anteil = f"{100 * eur / bearb[3]:.0f}"
assert z == f"Bearbeitung {rechnen.zahl(s, 2)} s, {rechnen.zahl(eur, 3)} € je Teil ({anteil} %)", z
baum = [it for g in (dlg.editor.baum.topLevelItem(i) for i in range(dlg.editor.baum.topLevelItemCount()))
        for it in (g.child(j) for j in range(g.childCount())) if it.data(0, Qt.UserRole) == "kontur:0"]
assert baum and baum[0].text(2) in z and baum[0].text(3) in z, (baum[0].text(2), baum[0].text(3), z)
assert messen3d.bearbeitung_text({}, "kontur:0") == "" and messen3d.bearbeitung_text(a3.bearbeitung, None) == ""
assert messen3d.bearbeitung_text({"x": (1.5, 0.02)}, "x") == "Bearbeitung 1,50 s, 0,020 € je Teil"
ok(f"S4 Mess-Tafel: {z}")

print("Alle Prüfungen bestanden")
