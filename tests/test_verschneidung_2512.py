"""Update-Plan 24.12.2026 Paket 5, P3.2 (Abwicklungsplan 20.11.2026): Verschneidungen mit den Nachbarrohren eines
Satzes in der Abwicklung zeigen.

  V1 Rundrohr stößt auf ein querliegendes Rundrohr (Sattel): Linie über den ganzen Umfang, x wie die geschlossene
     Formel x = M − √(R² − v²) auf 0,1 mm, am Ende B
  V2 Rundrohr auf ein Quadratrohr: Stoß auf die ebene Fläche, x überall M − B/2
  V3 Nachbar ohne Berührung: keine Linie; Durchdringung in der Mitte heißt „Mitte“
  V4 nachbarn_im_satz: Einbaulagen aus den Netzen des STEP-Imports, nur Rohre desselben Satzes mit Lage
  V5 Editor: Häkchen „Verschneidungen“ im Abwicklungs-Fenster (nur mit Nachbarn), Linien in der Abwicklung,
     Konturen und Rechnung unverändert

Aufruf: python tests/test_verschneidung_2512.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import skizze as sk  # noqa: E402
from rohrlaser import verschneidung as vs  # noqa: E402


def ok(t):
    print("OK    ", t)


RR42 = dict(form="Rundrohr", a=42.4, wand=2.0)
RR60 = dict(form="Rundrohr", a=60.3, wand=2.0)
QR60 = dict(form="Quadratrohr", a=60, b=60, wand=3)
R, R2 = 21.2, 30.15
M = 230.15                                  # Achse des Querrohrs über Ende A
L = M - math.sqrt(R2 * R2 - R * R)          # Länge bis zur Spitze des Sattels
LAGE_A = [0, 0, 0, 0, 0, 1, 1, 0, 0]        # Ende A im Ursprung, Achse z, X-Richtung x
LAGE_QUER = [-150, 0, M, 1, 0, 0, 0, 1, 0]  # Querrohr längs x, 300 mm

# ---------------------------------------------------------------------------------------------- V1
qs = sk.Querschnitt(RR42)
k = vs.kurven(qs, L, LAGE_A, [vs.Nachbar("Pos. 20 RR 60,3x2,0", LAGE_QUER, 300, sk.Querschnitt(RR60))])
assert len(k) == 1 and k[0]["ende"] == "B" and k[0]["name"] == "Pos. 20 RR 60,3x2,0", k
pkt = [p for z in k[0]["zuege"] for p in z]
stuetzen = {round(s, 6): (u, v) for u, v, s in vs._stuetzstellen(qs)}
assert len(pkt) >= vs.SCHRITT_S - 2, len(pkt)
fehler = 0.0
for x, s in pkt:
    u, v = stuetzen[round(s, 6)]
    soll = M - math.sqrt(R2 * R2 - v * v)
    fehler = max(fehler, abs(x - soll))
assert fehler < 0.1, fehler
assert all(abs(b[1] - a[1]) < qs.umfang / 2 for z in k[0]["zuege"] for a, b in zip(z, z[1:]))
ok(f"Sattel RR 42,4 an RR 60,3: {len(pkt)} Punkte über den Umfang, größte Abweichung {fehler:.3f} mm, Ende B")

# ---------------------------------------------------------------------------------------------- V2
k = vs.kurven(qs, M - 30, LAGE_A, [vs.Nachbar("QR", LAGE_QUER, 300, sk.Querschnitt(QR60))])
pkt = [p for z in k[0]["zuege"] for p in z]
assert k and all(abs(x - (M - 30)) < 0.1 for x, _ in pkt), sorted(x for x, _ in pkt)[:3]
ok("Rundrohr auf Quadratrohr: gerade Linie bei M − B/2")

# ---------------------------------------------------------------------------------------------- V3
weit = [-150, 500, M, 1, 0, 0, 0, 1, 0]
assert vs.kurven(qs, L, LAGE_A, [vs.Nachbar("weit", weit, 300, sk.Querschnitt(RR60))]) == []
mitte = [-150, 0, 100, 1, 0, 0, 0, 1, 0]
k = vs.kurven(qs, 400, LAGE_A, [vs.Nachbar("durch", mitte, 300, sk.Querschnitt(RR60))])
assert len(k) == 1 and k[0]["ende"] == "" and vs.text(k) == "Mitte: durch"
ok("Nachbar ohne Berührung: keine Linie; Durchdringung in der Mitte")

# ---------------------------------------------------------------------------------------------- V4
from rohrlaser.ansicht3d import packen  # noqa: E402

profile = {"RR 42,4x2,0": RR42, "RR 60,3x2,0": RR60}
pos = [dict(id=1, pos=10, satz="S1", profil_id="RR 42,4x2,0", laenge=round(L, 2), stueck=1),
       dict(id=2, pos=20, satz="S1", profil_id="RR 60,3x2,0", laenge=300, stueck=1),
       dict(id=3, pos=30, satz="S2", profil_id="RR 60,3x2,0", laenge=300, stueck=1),
       dict(id=4, pos=40, satz="S1", profil_id="RR 60,3x2,0", laenge=300, stueck=1)]
netze = {1: packen(dict(lage=LAGE_A, p=[], t=[])), 2: packen(dict(lage=LAGE_QUER, p=[], t=[])),
         3: packen(dict(lage=LAGE_QUER, p=[], t=[]))}           # Pos. 40 ohne Netz
lage, nb = vs.nachbarn_im_satz(pos[0], pos, profile, netze)
assert lage == LAGE_A and [n.name for n in nb] == ["Pos. 20 RR 60,3x2,0"], [n.name for n in nb]
assert vs.nachbarn_im_satz(dict(pos[0], satz=None), pos, profile, netze) == (None, [])
assert vs.nachbarn_im_satz(pos[3], pos, profile, netze) == (None, [])          # eigenes Rohr ohne Lage
ok("Nachbarn im Satz: Einbaulagen aus den STEP-Netzen, anderer Satz und Rohre ohne Lage bleiben draußen")

# ---------------------------------------------------------------------------------------------- V5
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from rohrlaser import schneidweg as sw  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
if "RR 60,3x2,0" not in {z["profil_id"] for z in db.zeilen("profile")}:
    db.neu("profile", dict(profil_id="RR 60,3x2,0", form="Rundrohr", a=60.3, wand=2.0))
k = db.kontext()
db.netze = lambda _aid: netze


class Seite(QWidget):
    id = 1


def warten():
    for _ in range(5):
        app.processEvents()


seite = Seite()
technik = dict(quelle=sw.QUELLE, a=dict(winkel=0), b=dict(winkel=0),
               konturen=[dict(art=sw.BOHRUNG, anzahl=1, d=10, x=100, seite="oben")])
p = dict(pos[0], werkstoff_id="S235-10219", technik=json.dumps(technik))
d = SchneidwegDialog(seite, p, k.profile["RR 42,4x2,0"], dict(maschine="T11", stange=6000), k, db.tabellen(), db,
                     [p] + pos[1:])
ed = d.editor
d.show()
warten()
ed.abwicklung_knopf.click()
warten()
f = ed.abwicklung_fenster
assert f.verschneidung.isEnabled() and not f.bild.verschneidung
assert "Ende B: Pos. 20 RR 60,3x2,0" in f.verschneidung.toolTip(), f.verschneidung.toolTip()
eing_vorher = json.dumps(f.bild.eingaben, sort_keys=True, default=str)
f.verschneidung.setChecked(True)
warten()
assert len(f.bild.verschneidung) == 1 and f.bild.verschneidung[0]["ende"] == "B"
f.bild.grab()
assert json.dumps(f.bild.eingaben, sort_keys=True, default=str) == eing_vorher
f.verschneidung.setChecked(False)
warten()
assert f.bild.verschneidung == []
d.close()
# ohne Satz: Häkchen aus
p2 = dict(p, satz=None)
d2 = SchneidwegDialog(seite, p2, k.profile["RR 42,4x2,0"], dict(maschine="T11", stange=6000), k, db.tabellen(), db,
                      [p2] + pos[1:])
d2.show()
warten()
d2.editor.abwicklung_knopf.click()
warten()
assert not d2.editor.abwicklung_fenster.verschneidung.isEnabled() and d2.verschneidungen() == []
d2.close()
ok("Editor: Häkchen „Verschneidungen“ nur mit Nachbarn, Linie in der Abwicklung, Eingaben unverändert")
print("Alle Prüfungen bestanden.")
