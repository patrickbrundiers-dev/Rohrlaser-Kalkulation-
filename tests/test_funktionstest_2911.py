"""Befunde aus dem Funktionstest auf Patricks Laptop (29.11.2026, Angebot 2026-00010):

- F1 Rundung: Kopf/Preisaufbau, Angebots-PDF, AB und „In Auftrag übernehmen“ zeigen dieselben Positionspreise und
  dieselbe Summe (vorher Kopf 784,74 €, PDF 784,86 €, Auftrag andere Positionspreise)
- F2 Werkstattpapiere-PDF noch im Betrachter offen: unter „… (2).pdf“ speichern statt den Schritt abzubrechen
- F3 nach „Beauftragt“: Etiketten-Dialog nennt den Schritt und heißt „Überspringen“, die Übernahme sagt, dass sie der
  nächste Schritt ist

Aufruf: python tests/test_funktionstest_2911.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialogButtonBox  # noqa: E402
from rohrlaser import auftraege as au, ausgabe  # noqa: E402
from rohrlaser.angebot_ausgabe import ausweich_pfad  # noqa: E402
from rohrlaser.angebot_fenster import UEBERNAHME_HINWEIS  # noqa: E402
from rohrlaser.auftraege_seite import UebernahmeDialog  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.etiketten_dialog import EtikettenDialog  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK:", t)


def euro(t):
    return float(t.replace("€", "").replace(".", "").replace(",", ".").strip())


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
f = Hauptfenster(db, tmp, stumm=True)
f.resize(1366, 728)
f.show()

# ---------------------------------------------------------------- F1 eine Summe überall
a = db.angebot_neu(dict(kunde="Kunde", skonto=0, stange=6000, maschine="T03", datum="2026-11-29"))
for i, (profil, laenge, n) in enumerate((("QR 40x40x3,0", 1250, 20), ("RR 42,4x2,0", 800, 30),
                                         ("RE 60x40x3,0", 2100, 7))):
    db.position_neu(a, dict(pos=10 * (i + 1), artikel=f"T{i}", profil_id=profil, werkstoff_id="S235-10219",
                            laenge=laenge, stueck=n, schneidweg=300, einstiche=2))
s = f.angebot_oeffnen(a)
s.optimieren()
s.neu_laden()
QApplication.processEvents()
zeilen, summen = s._rechnung()
ang = ausgabe.angebot(s.kopf, s.positionen, zeilen, s.k, s.einst)
roh = sum(z["preis_teil"] * z["stueck"] for z in zeilen if z)
assert abs(ang["netto"] - roh) > 0.005, "Testfall braucht eine Rundungsdifferenz"
assert abs(ang["rundung_cent"] - (ang["netto"] - roh)) < 0.011, (ang["rundung_cent"], ang["netto"], roh)
assert "roh" not in ang["zeilen"][0]
assert abs(euro(s.kopfband.vk.text()) - ang["netto"]) < 0.005, (s.kopfband.vk.text(), ang["netto"])
pdf = s.angebot_daten(staffeln=False)
assert abs(pdf["netto"] - ang["netto"]) < 0.005
st = au.stand(db, a)
assert [(p["preis_teil"], p["preis"]) for p in st["positionen"]] == \
    [(z["preis"], z["gesamt"]) for z in ang["zeilen"] if z["art"] == "teil"], st["positionen"]
assert abs(sum(p["preis"] for p in st["positionen"]) - ang["netto"]) < 0.005
ok(f"F1 Kopf, PDF und Auftrag: {ang['netto']:.2f} € (Cent-Rundung {ang['rundung_cent']:+.2f} € im Preisaufbau)")

# ---------------------------------------------------------------- F2 PDF noch geöffnet
ziel = tmp / "2026-00010 Werkstattpapiere.pdf"
ziel.write_bytes(b"alt")
assert ausweich_pfad(ziel).name == "2026-00010 Werkstattpapiere (2).pdf"
geschrieben = []


def schreiben(p):
    if Path(p) == ziel:
        raise PermissionError(13, "gesperrt")
    Path(p).write_bytes(b"neu")
    geschrieben.append(Path(p))


pfad = s._schreiben("Werkstattpapiere", ziel, schreiben, oeffnen=False)
assert pfad is not None and Path(pfad).name == "2026-00010 Werkstattpapiere (2).pdf" and geschrieben, pfad
assert "noch in einem anderen Programm geöffnet" in f.verlauf.eintraege[0][1]
ok("F2 gesperrte Datei: unter „… (2).pdf“ gespeichert, Meldung nennt den Grund")

# ---------------------------------------------------------------- F3 Reihenfolge nach Beauftragt
d = EtikettenDialog(f, db, db.angebot(a), db.positionen(a), "Auftrag starten, Schritt 2 von 3")
assert d.windowTitle().startswith("Auftrag starten, Schritt 2 von 3")
knopf = d.findChild(QDialogButtonBox).button(QDialogButtonBox.Cancel)
assert knopf.text() == "Überspringen"
d2 = EtikettenDialog(f, db, db.angebot(a), db.positionen(a))
assert d2.findChild(QDialogButtonBox).button(QDialogButtonBox.Cancel).text() == "Abbrechen"
db.vorgang_setzen(a, "Beauftragt")
u = UebernahmeDialog(f, db, [a], None, UEBERNAHME_HINWEIS)
assert u.windowTitle().startswith("Nächster Schritt: Angebot in Auftrag übernehmen")
assert "Letzter Schritt" in UEBERNAHME_HINWEIS
ok("F3 Etiketten nennen den Schritt (Überspringen), Übernahme als nächster Schritt mit Hinweis")
print("ALLE TESTS OK")
