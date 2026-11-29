"""Befunde aus dem Nesting-Test auf Patricks Laptop (29.11.2026, PB-2026-0003):

- N1 Stangenlänge länger als die Maschine (12000 mm bei T03, max. 6500): Eingabe meldet es deutlich; mit FEHLER-
  Positionen steht im Kopfband kein grünes „✓ Optimiert“ und keine grüne Marge, Angebot (PDF) ist rot mit ⚠
- N2 „Bewiesen optimal, Untergrenze 9“ bei 10 Stangen: der Text nennt die bewiesene Mindestzahl, die Längensumme nur
  als nicht erreichbare Rechengröße
- N3 Lademinimum-Hinweis nennt alle zu kurzen Stangen (vorher nur Stange 1 und 2)
- N4 Statusleiste „Meldungen (N)“ zählt nur neue Meldungen seit dem letzten Öffnen, nicht den ganzen Verlauf

Aufruf: python tests/test_nesting_befunde_2911.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import nesting_machbarkeit as nm, nesting_vergleich as nv  # noqa: E402
from rohrlaser.angebot_oben import KOPF_FELD  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.einblendung import Verlauf  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK:", t)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
f = Hauptfenster(db, stumm=True)
f.resize(1366, 728)
f.show()

# ---------------------------------------------------------------- N1 Stange länger als die Maschine
a = db.angebot_neu(dict(kunde="Kunde", skonto=0, stange=6000, maschine="T03", datum="2026-11-29"))
for i, laenge in enumerate((1000, 1200, 800)):
    db.position_neu(a, dict(pos=10 * (i + 1), artikel=f"T{i}", profil_id="RR 42,4x2,0", werkstoff_id="S235-10219",
                            laenge=laenge, stueck=40, schneidweg=300, einstiche=2))
s = f.angebot_oeffnen(a)
s.optimieren()
s.neu_laden()
QApplication.processEvents()
assert s.fehler_positionen() == 0 and s.stange_zu_lang() is None
assert "Optimiert" in s.kopfband.stand.text() and s.pdf_knopf.objectName() == "primaer", s.kopfband.stand.text()
assert "unvollständig" not in s.kopfband.marge.text()
ok("N1 6000 mm auf T03: Optimiert, PDF normal")

s._kopf_speichern(KOPF_FELD["stange"], 12000)
s.optimieren()
s.neu_laden()
QApplication.processEvents()
w = s.stange_zu_lang()
assert w and "12.000 mm" in w and "6.500 mm" in w, w
assert s.fehler_positionen() == 3, s.pos_modell.status
assert "3 Positionen mit FEHLER" in s.kopfband.stand.text() and "Optimiert" not in s.kopfband.stand.text()
assert "✓" not in s.kopfband.marge.text() or "unvollständig" in s.kopfband.marge.text(), s.kopfband.marge.text()
assert s.pdf_knopf.objectName() == "gefahr" and s.pdf_knopf.text().startswith("⚠"), s.pdf_knopf.text()
assert "FEHLER" in s.pdf_knopf.toolTip()
assert any("länger als die max. Stangenlänge" in e[1] and e[2] for e in f.verlauf.eintraege), f.verlauf.eintraege[:3]
ok("N1 12000 mm auf T03: Warnung, Kopfband rot (FEHLER statt Optimiert), Marge nicht grün, PDF-Knopf ⚠")
f.angebot_schliessen(a)

# ---------------------------------------------------------------- N2 Mindestzahl-Text
class _G:
    stange = 3000


t = nv.mindest_text(dict(gruppe=_G(), untergrenze=9, schranke=9, bewiesen=True, mindest=10))
assert t.startswith("bewiesen optimal: 10 Stangen") and "Längensumme allein ergäbe 9" in t \
    and "nicht erreichbar" in t, t
t = nv.mindest_text(dict(gruppe=_G(), untergrenze=10, schranke=0, bewiesen=True, mindest=10))
assert t.startswith("bewiesen optimal: 10 Stangen") and "Längensumme" not in t, t
t = nv.mindest_text(dict(gruppe=_G(), untergrenze=12, schranke=13, bewiesen=False))
assert "nicht bewiesen" in t and "mindestens 13" in t, t
ok("N2 bewiesen optimal mit Mindestzahl, Längensumme nur als nicht erreichbare Rechengröße")

# ---------------------------------------------------------------- N3 Lademinimum alle Stangen
bef = [nm.Befund(nm.HINWEIS, f"Stange {i}: 1500 mm kürzer als das Lademinimum 2000 mm, von Hand laden", i,
                 "lademinimum") for i in range(1, 14)]
t = nm.text(bef, 2)
assert "13 Stangen (1–13) kürzer als das Lademinimum 2000 mm" in t, t
assert nm.stangen_text([1, 2, 3, 5, 7, 8]) == "1–3, 5, 7–8"
assert nm.text(bef[:1]) == bef[0].text
ok("N3 Lademinimum: alle 13 Stangen genannt")

# ---------------------------------------------------------------- N4 Meldungszähler
v = Verlauf()
assert v.text() == "Meldungen"
for i in range(16):
    v.merken(f"Meldung {i}", fehler=i < 5)
assert v.text() == "Meldungen (16 neu)", v.text()
v.menue.aboutToShow.emit()
assert v.text() == "Meldungen" and len(v.eintraege) == 16
v.merken("noch eine")
assert v.text() == "Meldungen (1 neu)"
ok("N4 Meldungen zählt nur neue seit dem letzten Öffnen, Verlauf bleibt")
print("ALLE TESTS OK")
