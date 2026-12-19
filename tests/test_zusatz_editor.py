"""Fenster „Zusatzarbeiten“ in den Editoren (Plan „Zusatzarbeiten, Bohrungen prüfen und Vorschläge zusammenführen“,
Paket Z4, Patrick 16.12.2026, Freigabe „Alle Empfehlungen“; Regel 24.10.: in allen Editoren gleich).

Knopf „Zusatzarbeiten …“ im Rohr-, Blech-, Baugruppen-Editor und Satz in 3D: das Fenster wirkt auf den Zwischenstand
des Editors, geschrieben wird erst mit dessen OK; Abbrechen im Editor verwirft es. Bohrungen stellt man im Editor ein
(eine Quelle), darum stehen offene Bohrungen nicht im Reiter Offen.

Aufruf: python tests/test_zusatz_editor.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import arbeitsgaenge as ag, bohrbild as bb, rechnen, zusatz_fenster as zf  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK    ", t)


ENT = dict(name="Entgraten", menge=None, preis=None, text=None)
STR = dict(name="Strahlen", menge=None, preis=None, text=None)
SENK = dict(name="Senken", menge=2, preis=None, text=None, quelle=bb.QUELLE)


def namen(z):
    return [e["name"] for e in rechnen.zusatz_liste(dict(zusatz=z))]


# ------------------------------------------------------------------ editor_felder ohne Qt
orig = dict(gewinde=None, zusatz=json.dumps([ENT]), arbeitsgaenge=None)
entw = dict(orig, zusatz=json.dumps([ENT, STR]), arbeitsgaenge=ag.ablehnen(orig, "Feuerverzinken"))
f = zf.editor_felder(dict(orig), orig, entw)
assert namen(f["zusatz"]) == ["Entgraten", "Strahlen"] and "gewinde" not in f, f
assert ag.lesen(dict(arbeitsgaenge=f["arbeitsgaenge"]))["abgelehnt"] == ["Feuerverzinken"], f
# Editor hat inzwischen Senken (aus den Konturen) und einen anderen Gewinde-Text gespeichert: beides bleibt
frisch = dict(orig, gewinde="2xM8", zusatz=json.dumps([ENT, SENK]), arbeitsgaenge=ag.ablehnen(orig, "Strahlen"))
f = zf.editor_felder(frisch, orig, entw)
assert namen(f["zusatz"]) == ["Entgraten", "Senken", "Strahlen"], f
assert "gewinde" not in f, f                     # im Fenster nicht geändert: Stand des Editors bleibt
assert sorted(ag.lesen(dict(arbeitsgaenge=f["arbeitsgaenge"]))["abgelehnt"]) == ["Feuerverzinken", "Strahlen"], f
assert zf.editor_felder(frisch, orig, dict(orig)) == {}, "nichts im Fenster geändert: nichts schreiben"
ok("Z4 editor_felder: Änderungen des Fensters auf den Stand nach dem Editor, Senken und Gewinde des Editors bleiben")

# ------------------------------------------------------------------ im Programm
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
aid = beispiel_angebot.anlegen(db)
pos = [x for x in db.positionen(aid) if x.get("profil_id") and x.get("art") != "Zukaufteil"]
p0 = pos[0]
sk = dict(art="Senkung", d=6.6, D=12.4, anzahl=2, status="offen")
db.position_aendern(p0["id"], "bezeichnung", "Riegel tZn")          # Vorschlag Feuerverzinken
db.position_aendern(p0["id"], "zusatz", json.dumps([ENT]))
db.position_aendern(p0["id"], "bohrbild", bb.schreiben([sk]))
s = fenster.angebot_oeffnen(aid)


def zeile(pid):
    return next(i for i, q in enumerate(s.positionen) if q["id"] == pid)


def frisch(pid):
    return next(q for q in db.positionen(aid) if q["id"] == pid)


gesehen = {}


def fenster_bedienen(f):
    assert f.editor and f.reiter.currentIndex() == zf.OFFEN, f.reiter.currentIndex()
    gesehen["offen"] = [a for a, _t, _k in f.offene()]
    f.reiter.setCurrentIndex(zf.BOHRUNGEN)
    assert f.bohr is None, "Bohrungen im Editor einstellen (eine Quelle)"
    f.reiter.setCurrentIndex(zf.OFFEN)
    f.alle_uebernehmen()
    f._ok()


def wieder_oeffnen(f):
    gesehen["wieder"] = (f.offene(), namen(f.p.get("zusatz")))
    f.reject()


def rohr(d):
    k = d.zusatz_knopf
    assert k.text() == "Zusatzarbeiten …", k.text()
    assert d.zusatz_oeffnen(bedienen=fenster_bedienen)
    assert k.text().endswith("●"), k.text()
    assert namen(frisch(p0["id"])["zusatz"]) == ["Entgraten"], "vor OK des Editors nichts geschrieben"
    assert not d.zusatz_oeffnen(bedienen=wieder_oeffnen)
    d._ok() if hasattr(d, "_ok") else d.accept()
    return d.result()


assert s.schneidweg_berechnen(zeile(p0["id"]), dialog=rohr)
assert gesehen["offen"] == ["vorschlag"], gesehen          # die offene Senkung steht nicht im Reiter Offen
assert gesehen["wieder"][0] == [] and "Feuerverzinken" in gesehen["wieder"][1], gesehen["wieder"]
q = frisch(p0["id"])
assert "Feuerverzinken" in namen(q["zusatz"]) and "Entgraten" in namen(q["zusatz"]), q["zusatz"]
ok("Z4 Rohr-Editor: Knopf „Zusatzarbeiten …“ übernimmt den Vorschlag erst mit OK des Editors; "
   "Zwischenstand bleibt beim erneuten Öffnen; Senkung bleibt im Editor zu entscheiden")

# Abbrechen im Editor verwirft das Fenster
db.position_aendern(p0["id"], "zusatz", json.dumps([ENT]))
s.neu_laden()


def rohr_abbrechen(d):
    d.zusatz_oeffnen(bedienen=fenster_bedienen)
    d.reject()
    return d.result()


assert not s.schneidweg_berechnen(zeile(p0["id"]), dialog=rohr_abbrechen)
assert namen(frisch(p0["id"])["zusatz"]) == ["Entgraten"], frisch(p0["id"])["zusatz"]
ok("Z4 Rohr-Editor: Abbrechen verwirft die Änderungen aus dem Fenster")

# Satz in 3D: Geltungsbereich alle Teile oder ein Teil, „Strahlen“ für alle Teile des Satzes
satz = next(q["satz"] for q in s.positionen if q.get("satz"))
teile = [q["id"] for q in s.positionen if q.get("satz") == satz]


def satz_fenster(f):
    assert f.bereich.count() == len(teile) + 1 and f.bereich.itemText(0).startswith("Alle Teile"), \
        [f.bereich.itemText(i) for i in range(f.bereich.count())]
    assert f.mehrere
    f.reiter.setCurrentIndex(zf.ZUSATZ)
    f.zusatz.hinzufuegen("Strahlen")
    f._ok()


def satz3d(d):
    assert d.zusatz_oeffnen(bedienen=satz_fenster)
    d._ok() if hasattr(d, "_ok") else d.accept()
    return d.result()


assert s.satz_3d(zeile(teile[0]), dialog=satz3d)
for pid in teile:
    assert "Strahlen" in namen(frisch(pid)["zusatz"]), (pid, frisch(pid)["zusatz"])
ok("Z4 Satz in 3D: Knopf „Zusatzarbeiten …“ mit Geltungsbereich alle Teile, gespeichert mit OK des Editors")

# Ohne Schreibrecht kein Knopf
d = QDialog()
assert s._zusatz_knopf_einbauen(d, [zeile(p0["id"])]) is None      # ohne Knopfleiste
print("OK: Zusatzarbeiten-Fenster in den Editoren")
