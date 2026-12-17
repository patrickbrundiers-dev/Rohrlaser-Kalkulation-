"""UI 3.0, Paket U6 Editoren (16.12.2026): gemeinsamer Rahmen, gleiche Kürzel, Menüband ohne gekürzte Texte.

E1 editor_kuerzel: eine Tabelle für alle Editoren; die Kürzel-Übersicht (Strg+F1) zeigt sie, die alte Einzelzeile
   „nur Schneidweg-Rechner, Blech-Editor“ ist weg; bausteine hat keinen zweiten Editorrahmen
E2 Menüband: passt eine Seite mit Text nicht in die Breite, zeigen zuerst Rückgängig/Wiederholen, dann die Knöpfe
   mit dem längsten Text nur ihr Symbol (Text im Tooltip); kein großer Knopf ist schmaler als er sein will (vorher
   „Rüc…gig“, Fund Funktionsprüfung 13.12.); breit wieder alle mit Text; zu schmal rollt die Seite statt zu kürzen
E3 Blech- und Rohr-Editor (Schneidweg-Rechner) im Angebot bei 1366 px: Kürzel laut editor_kuerzel.pflicht("teil"),
   kein großer Bandknopf gekürzt
E4 Schweißbaugruppe und Satz in 3D (aus STEP, mit 3D): Strg+Z, Strg+Y, Strg+1, Strg+2; Strg+1 blendet die
   Struktur aus und wieder ein (vorher nur Strg+Z bzw. keine Seitenkürzel)

Aufruf: python tests/test_editoren_u6.py
"""
import os
import sys
import tempfile
from importlib.util import find_spec
from pathlib import Path

HIER = Path(__file__).parent
PROGRAMM = HIER.parent / "programm"
sys.path[:0] = [str(PROGRAMM), str(PROGRAMM / "step_messung"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QLocale, Qt  # noqa: E402
from PySide6.QtGui import QAction, QShortcut  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QToolButton, QVBoxLayout, QWidget  # noqa: E402

QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
app = QApplication.instance() or QApplication([])
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, lambda *a, **k: QMessageBox.No)

from rohrlaser import bausteine, editor_kuerzel, stil, tastatur  # noqa: E402
from rohrlaser.menueband import Menueband  # noqa: E402

stil.anwenden(app, "Hell")


def kuerzel(d):
    ks = {sc.key().toString() for sc in d.findChildren(QShortcut) if sc.isEnabled() and not sc.key().isEmpty()}
    for ac in d.findChildren(QAction):
        ks.update(q.toString() for q in ac.shortcuts() if not q.isEmpty())
    return ks


def gekuerzt(w):
    return [(b.text(), b.width(), b.sizeHint().width()) for b in w.findChildren(QToolButton)
            if b.objectName() == "bandknopf_gross" and b.isVisible() and b.width() < b.sizeHint().width()]


# ------------------------------------------------------------------ E1
zeilen = editor_kuerzel.uebersicht()
assert all(z in tastatur.UEBERSICHT for z in zeilen), "Kürzel-Übersicht zeigt die Editor-Kürzel"
assert not any(w == "Schneidweg-Rechner, Blech-Editor" for _, _, w in tastatur.UEBERSICHT)
assert {"Ctrl+Z", "Ctrl+Y", "Ctrl+1", "Ctrl+2"} <= set(editor_kuerzel.pflicht("teil"))
assert "Ctrl+Y" not in editor_kuerzel.pflicht("gruppe") and "Del" not in editor_kuerzel.pflicht("gruppe")
assert not hasattr(bausteine, "EditorRahmen")
print("OK     E1 eine Kürzeltabelle für alle Editoren, in der Übersicht, kein zweiter Editorrahmen")

# ------------------------------------------------------------------ E2
fenster = QWidget()
lay = QVBoxLayout(fenster)
band = Menueband()
lay.addWidget(band)
lay.addStretch(1)
seite = band.reiter("Konstruktion")
for gi in range(3):
    g = seite.gruppe(f"Gruppe {gi}")
    for t in ("Rückgängig", "Wiederholen", "Ausschnitt mit Tiefe", "Bohrung", "Langloch"):
        g.knopf(t, "rechteck", tipp=t)
fenster.resize(1600, 200)
fenster.show()
QTest.qWait(50)
voll = seite.width()
assert not [b for b in seite.grosse_knoepfe() if b.property("kompakt")], "breit: alle mit Text"
assert not gekuerzt(fenster), gekuerzt(fenster)
fenster.resize(1000, 200)
QTest.qWait(50)
kompakt = [b.text() for b in seite.grosse_knoepfe() if b.property("kompakt")]
assert kompakt[0] in ("Rückgängig", "Wiederholen"), kompakt
assert len(kompakt) < len(seite.grosse_knoepfe()), "nur so viele wie nötig"
assert not gekuerzt(fenster), gekuerzt(fenster)
assert all(b.toolTip() for b in seite.grosse_knoepfe()), "Text bleibt im Tooltip"
rolle = seite.parentWidget().parentWidget()
assert seite.width() <= rolle.viewport().width(), (seite.width(), rolle.viewport().width())
fenster.resize(400, 200)
QTest.qWait(50)
assert all(b.property("kompakt") for b in seite.grosse_knoepfe())
assert not gekuerzt(fenster) and rolle.horizontalScrollBar().maximum() > 0, "zu schmal: rollt statt zu kürzen"
fenster.resize(1600, 200)
QTest.qWait(50)
assert not [b for b in seite.grosse_knoepfe() if b.property("kompakt")] and seite.width() >= voll - 2
fenster.close()
print(f"OK     E2 Menüband: {len(kompakt)} von 15 Knöpfen bei 1000 px nur Symbol, kein Text gekürzt, schmal rollt")

# ------------------------------------------------------------------ E3 Blech- und Rohr-Editor im Angebot
from abnahme_angebote import ANGEBOTE  # noqa: E402
from rohrlaser import angebot_fenster, fenster_wache  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

angebot_fenster.AngebotSeite.CHECK_SOFORT = False
po = Path(tempfile.mkdtemp(prefix="editoren_u6_")) / "Rohrlaser-Angebotskalkulation"
(po / "Daten").mkdir(parents=True)
db = Datenbank(po / "Daten" / "rohrlaser.db")
f = Hauptfenster(db, po, stumm=True)
f.resize(1366, 728)
f.show()
v = ANGEBOTE[0]
a = db.angebot_neu(dict(nummer="A-2026-0100", kunde="Metallbau Beispiel (erfunden)", kundennr="10417",
                        maschine=v["maschine"], stange=v["stange"]))
for p in v["positionen"]:
    db.position_neu(a, dict(pos=p["pos"], artikel=p["artikel"], bezeichnung=p["bezeichnung"], profil_id=p["profil"],
                            werkstoff_id=p["werkstoff"], laenge=p["laenge"], stueck=p["stueck"]))
f.alles_neu_laden()
f.angebot_oeffnen(a)
QTest.qWait(1000)
s = f.reiter.currentWidget()
s.stumm = False
fenster_wache.einrichten()
ERG = {}


def _ansehen(d, *a, **k):
    d.resize(1366, 728)
    d.show()
    QTest.qWait(100)
    ERG[type(d).__name__] = (kuerzel(d), gekuerzt(d))
    d.hide()
    return QDialog.Rejected


fenster_wache._alt_exec = _ansehen
s.reiter.setCurrentIndex(0)
s.blech_neu()
s.schneidweg_berechnen(zeile=0)
for klasse in ("BlechDialog", "SchneidwegDialog"):
    ks, zu_eng = ERG[klasse]
    fehlt = [t for t in editor_kuerzel.pflicht("teil") if t not in ks]
    assert not fehlt, (klasse, fehlt)
    assert not zu_eng, (klasse, zu_eng)
f.close()
print("OK     E3 Blech- und Rohr-Editor: gemeinsame Kürzel, keine gekürzten Bandknöpfe bei 1366 px")

# ------------------------------------------------------------------ E4 Schweißbaugruppe und Satz in 3D
if find_spec("OCP") is None:
    print("OCP fehlt: E4 übersprungen")
    sys.exit(0)
import step_messen  # noqa: E402
from rohrlaser import baugruppe, step  # noqa: E402
from rohrlaser.angebot import BAUGRUPPE  # noqa: E402
from rohrlaser.baugruppe_dialog import BaugruppeDialog  # noqa: E402
from rohrlaser.satz3d import Satz3dDialog  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="editoren_u6_step_"))
step_messen.main(["--ausgabe", str(tmp / "m.txt"), "--json", str(tmp / "m.json"), "--netze", str(tmp / "netze"),
                  str(HIER / "step_struktur" / "S03_Rahmen_geschweisst.step")])
mw = step.struktur_anhaengen(step.lade_netze(step.lies_messwerte(tmp / "m.txt"), tmp / "netze"), tmp / "m.json")
for x in mw:
    x.update(_saetze=1, _stueck=1, _baugruppe=True, _uebernehmen=True)
db2 = Datenbank(tmp / "b.db")
erg = step.uebernehmen(mw, [], db2.kontext(), db2.zeilen("gewinde"), None, "S235-10219", None, neue_profile=True,
                       zukauf_liste=[])
db2.profile_anlegen(erg["profile"])
a2 = db2.angebot_neu(dict(kunde="Test (erfunden)", maschine="T11"))
for p in erg["positionen"]:
    netz = p.pop("_netz", None)
    p.pop("_zukauf", None)
    pid = db2.position_neu(a2, p)
    if netz:
        db2.netz_speichern(pid, netz)
positionen, netze, profile = db2.positionen(a2), db2.netze(a2), db2.kontext().profile
bgp = next(p for p in positionen if p.get("art") == BAUGRUPPE)
bg = BaugruppeDialog(None, bgp, positionen, db2.tabellen(), {"Schweißen": 75.0}, db=db2, netze=netze, profile=profile)
satz = [dict(q, satz="S1") for q in positionen if q.get("art") != BAUGRUPPE and baugruppe.zuordnung(q)[0] is None]
satz = satz or [dict(q, satz="S1") for q in positionen if q.get("art") != BAUGRUPPE]
sd = Satz3dDialog(None, "S1", satz, profile=profile, netze=netze, daten={})
for d in (bg, sd):
    d.resize(1366, 728)
    d.show()
    QTest.qWait(100)
    ks = kuerzel(d)
    fehlt = [t for t in editor_kuerzel.pflicht("gruppe") + ["Ctrl+Y"] if t not in ks]
    assert not fehlt, (type(d).__name__, fehlt, sorted(ks))
    links = d.rahmen.links
    assert links.isVisible()
    QTest.keyClick(d, "1", modifier=Qt.ControlModifier)
    assert not links.isVisible(), type(d).__name__
    QTest.keyClick(d, "1", modifier=Qt.ControlModifier)
    assert links.isVisible(), type(d).__name__
    assert not gekuerzt(d), (type(d).__name__, gekuerzt(d))
    d.close()
print("OK     E4 Schweißbaugruppe und Satz in 3D: Strg+Z/Y, Strg+1/2 wie im Rohr-/Blech-Editor")
print("Alle Editor-Prüfungen bestanden.")
