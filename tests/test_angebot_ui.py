"""Seiten im Angebot im einheitlichen UI (Freigabe Patrick 30.11.2026 „Alles umsetzen“): Kennzahlleisten in Zeiten,
Zusatzarbeiten, Auswertung und Nachkalkulation mit denselben Zahlen wie die bisherigen Summenzeilen, Hinweise als
Band, Tabellen ohne Zeilennummern mit linksbündigem Kopf (Positionen und Kalkulation behalten den Zeilenkopf).

Aufruf: python tests/test_angebot_ui.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QTableView, QVBoxLayout, QWidget  # noqa: E402

from abnahme_angebote import ANGEBOTE  # noqa: E402
from rohrlaser import angebot_fenster as af, angebot_ui  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.No))


def ok(t):
    print("OK    ", t)


app = QApplication.instance() or QApplication([])

# ------------------------------------------------------------------ Bausteine
w = QWidget()
lay = QVBoxLayout(w)
oben, hinweis, unten = QLabel("a"), QLabel("Hinweis"), QLabel("b")
lay.addWidget(oben)
lay.addWidget(hinweis)
lay.addWidget(unten, 1)
band = angebot_ui.als_hinweis(hinweis)
assert lay.indexOf(band) == 1 and lay.stretch(1) == 0 and lay.stretch(2) == 1 and band.text is hinweis
assert band.objectName() == "hinweis_info" and hinweis.parentWidget() is band
hinweis.setText("neu")
assert band.text.text() == "neu"
leiste = angebot_ui.leiste((("x", "Titel X"), ("y", "Titel Y")))
angebot_ui.leiste_setzen(leiste, dict(x="1,00 €", z="wird ignoriert"))
assert leiste.werte["x"].text() == "1,00 €" and leiste.werte["y"].text() == "–"
assert af.ausw_kennzahlen([])["stangen"] == "–"
k = af.ausw_kennzahlen([dict(stangen=18, manuell=23, bedarf=108.0, laenge=103.56, verschnitt=4.44, gemeinsam=79),
                        dict(stangen=4, manuell=4, bedarf=24.0, laenge=17.67, verschnitt=6.33, gemeinsam=6)])
assert k == dict(stangen="22", bedarf="132,00 m", laenge="121,23 m", verschnitt="10,77 m", ausnutzung="91,8 %",
                 ersparnis="5 Stangen", gemeinsam="85"), k
ok("Bausteine: Hinweisband an derselben Stelle, Kennzahlleiste, Summen der Auswertung")

# ------------------------------------------------------------------ echtes Angebot
tmp = Path(tempfile.mkdtemp())
(tmp / "Daten").mkdir()
db = Datenbank(tmp / "Daten" / "rohrlaser.db")
f = Hauptfenster(db, tmp, stumm=True)
f.resize(1920, 1040)
v = ANGEBOTE[1]
a = db.angebot_neu(dict(nummer="A-UI-1", kunde="Test (erfunden)", kundennr="1", maschine=v["maschine"],
                        stange=v["stange"]))
for p in v["positionen"]:
    db.position_neu(a, dict(pos=p["pos"], artikel=p["artikel"], bezeichnung=p["bezeichnung"], profil_id=p["profil"],
                            werkstoff_id=p["werkstoff"], laenge=p["laenge"], stueck=p["stueck"],
                            schneidweg=p.get("schneidweg"), einstiche=p.get("einstiche")))
f.alles_neu_laden()
s = f.angebot_oeffnen(a)
assert s.optimieren()
app.processEvents()

# Tabellen
for v_ in s.reiter.findChildren(QTableView):
    kopf_links = bool(v_.horizontalHeader().defaultAlignment() & Qt.AlignLeft)
    assert kopf_links or v_.property("einheitlich") is None, v_
for v_ in (s.pos_ansicht, s.kompakt_ansicht, s.kalk_ansicht):
    assert v_.property(angebot_ui.ZEILENKOPF)
assert not s.fehler_ansicht.verticalHeader().isVisibleTo(s.fehler_ansicht)
assert not s.fehler_ansicht.showGrid()
ok("Tabellen im Angebot: Kopf linksbündig, ohne Zeilennummern und Gitter; Positionen/Kalkulation mit Zeilenkopf")

# Auswertung: Leiste = Summen der Tabelle
ausw = s.ausw.zeilen
assert ausw
assert s.ausw_leiste.werte["stangen"].text() == str(sum(z["stangen"] for z in ausw))
assert s.ausw_leiste.werte["bedarf"].text() == f"{af._z(sum(z['bedarf'] for z in ausw))} m"
ok(f"Auswertung: Leiste {s.ausw_leiste.werte['stangen'].text()} Stangen, {s.ausw_leiste.werte['ausnutzung'].text()}")

# Zeiten: Leiste = Werte der Aufstellung
zs = s.zeiten_seite
assert zs.leiste.werte["herstell"].text() in zs.summen.text() and zs.leiste.werte["maschine"].text() in zs.summen.text()
assert zs.hinweis_band.text is zs.hinweis and zs.hinweis.text()
ok("Zeiten: Kennzahlleiste mit denselben Werten wie die Aufstellung, Hinweis als Band")

# Zusatzarbeiten: Leiste = Summenzeile
zg = s.zusatz_seite
assert "Angebot netto " + zg.leiste.werte["netto"].text() in zg.summen.text()
assert zg.leiste.werte["brutto"].text() in zg.summen.text() and not zg.summen.isVisibleTo(zg)
ok(f"Zusatzarbeiten: Leiste netto {zg.leiste.werte['netto'].text()}, Summenzeile nur mit internen Werten sichtbar")

# Nachkalkulation: Leiste = Ergebnis
nk = s._nachkalk
nk.neu_laden()
app.processEvents()
assert nk.leiste.werte["db_soll"].text() != "–"
assert "Deckungsbeitrag Soll " + nk.leiste.werte["db_soll"].text() in nk.ergebnis.text()
assert nk.stand_band.text is nk.stand and not nk.ergebnis.isVisibleTo(nk)
ok(f"Nachkalkulation: Leiste DB Soll {nk.leiste.werte['db_soll'].text()}, Hinweis als Band")

# Zukaufteile: Hinweis als Band, Text unverändert
assert s.zukauf_info.parentWidget().objectName() == "hinweis_info" and "Zukaufteile" in s.zukauf_info.text()
ok("Zukaufteile: Hinweis als Band")
print("Alle Tests OK", flush=True)
sys.stdout.flush()
from qt_beenden import beenden  # noqa: E402
beenden()
