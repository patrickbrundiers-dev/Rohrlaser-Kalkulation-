"""Ende A/B je Teil im Editor (Auftrag STEP-Import und Abwicklung 7.4/8.3, Patrick 29.11.2026).

Im Rohr-Editor wählt „Ende A“: automatisch (aufwändigeres Ende), Enden getauscht oder wie in der STEP-Datei. Der
Wechsel misst die STEP neu (Vorschau: vergleichen, übernehmen oder ablehnen); die Wahl steht in der Technik der Position
und gilt bei jedem „STEP neu einlesen“, auch aus den anderen Editoren (Art ändern).

D1 Messung: Modus umgekehrt tauscht genau die Enden des Modus geometrie.
D2 Editor: Enden getauscht → Gehrung an Ende B, Vorschau meldet den Tausch, Wahl gespeichert, Neu-Einlesen behält sie.
D3 Ablehnen in der Vorschau: alles bleibt, die Auswahl springt zurück.
D4 Wie in der STEP-Datei und zurück auf automatisch (STEP-Lage wiederherstellen).
D5 Andere Editoren: Art ändern misst mit der gespeicherten Wahl.

Aufruf: python tests/test_step_enden_editor.py
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import schneidweg as sw  # noqa: E402
from rohrlaser import step, step_einstellungen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.schneidweg_dialog import SchneidwegDialog  # noqa: E402

app = QApplication.instance() or QApplication([])


def ok(text):
    print("OK    ", text)


assert step_einstellungen.mit_enden(["--a", "--enden", "geometrie"], "umgekehrt") == ["--a", "--enden", "umgekehrt"]
assert step_einstellungen.mit_enden(["--a", "--enden", "geometrie"], "datei") == ["--a"]
assert step_einstellungen.mit_enden(["--a"], "") == ["--a", "--enden", "geometrie"]
assert step_einstellungen.mit_enden(["--a"], None) == ["--a"]
if step.messprogramm(HIER.parent / "programm") is None:
    print("OK: ohne Messprogramm nur die Aufrufargumente")
    sys.exit(0)

ordner = Path(tempfile.mkdtemp())
quelle = ordner / "T04.step"
shutil.copy(HIER / "step" / "T04_RE60x40x3_Gehrung.step", quelle)
db = Datenbank(ordner / "rohrlaser.db")
f = Hauptfenster(db, stumm=True)
a = db.angebot_neu(dict(kundennr="K-1", kunde="Test"))
s = f.angebot_oeffnen(a)
s.step_importieren([str(quelle)], "S235-10219", 1)
p = next(x for x in s.positionen if x.get("profil_id"))
aufrufe = []
echt = s.step_messen


def messen(dateien=None, **kw):
    aufrufe.append(kw.get("enden"))
    return echt(dateien=dateien, **kw)


s.step_messen = messen


def winkel(e, seite):
    return sw._z((e.get(seite) or {}).get("winkel"))


m_geo = s.step_neu_lesen(p, enden="")
m_um = s.step_neu_lesen(p, enden="umgekehrt")
e_geo = next(m for m in m_geo if m.get("konturen_liste"))
e_um = next(m for m in m_um if m.get("konturen_liste"))
assert (e_geo.get("ende_a_gerade"), e_geo.get("ende_b_gerade")) == (e_um.get("ende_b_gerade"), e_um.get("ende_a_gerade"))
assert abs(float(e_geo["laenge"]) - float(e_um["laenge"])) < 1e-6
ok("D1 Messung: umgekehrt tauscht genau Ende A und B, Länge gleich")

d = SchneidwegDialog(s, p, s.k.profile[p["profil_id"]], s.kopf, s.k, s.tabellen, db, s.positionen,
                     step_lesen=lambda enden=None: s.step_neu_lesen(p, enden=enden))
assert winkel(d.eingaben(), "a") > 1 and winkel(d.eingaben(), "b") < 0.05 and d.ende_a() is None
gesehen = []
d.ende_a_wahl.setCurrentIndex(d.ende_a_wahl.findData("umgekehrt"))
assert d._ende_a_gewaehlt(vorschau=lambda zeilen, behalten: gesehen.append(zeilen) or True)
e = d.eingaben()
assert winkel(e, "a") < 0.05 and winkel(e, "b") > 1 and e.get("ende_a") == "umgekehrt", e
assert aufrufe[-1] == "umgekehrt" and any("getauscht" in t for _, t in gesehen[0]), gesehen
aufrufe.clear()
assert d.step_einlesen(vorschau=lambda zeilen, behalten: True)
assert aufrufe == ["umgekehrt"] and winkel(d.eingaben(), "b") > 1
ok("D2 Enden getauscht: Gehrung an Ende B, Vorschau meldet den Tausch, Neu-Einlesen behält die Wahl")

stand = d.eingaben()
d.ende_a_wahl.setCurrentIndex(d.ende_a_wahl.findData(""))
assert not d._ende_a_gewaehlt(vorschau=lambda zeilen, behalten: None)
assert d.eingaben() == stand and d.ende_a_wahl.currentData() == "umgekehrt"
ok("D3 Vorschau abgelehnt: Eingaben und Wahl unverändert")

d.ende_a_wahl.setCurrentIndex(d.ende_a_wahl.findData("datei"))
assert d._ende_a_gewaehlt(vorschau=lambda zeilen, behalten: True) and aufrufe[-1] == "datei"
assert winkel(d.eingaben(), "a") < 0.05 and d.eingaben()["ende_a"] == "datei"      # T04: Gehrung liegt bei zmax
d.ende_a_wahl.setCurrentIndex(d.ende_a_wahl.findData(""))
assert d._ende_a_gewaehlt(vorschau=lambda zeilen, behalten: True) and aufrufe[-1] == ""
assert winkel(d.eingaben(), "a") > 1 and d.eingaben()["ende_a"] == ""
knopf = d.editor.band.knopf("Ende A/B")
assert knopf is not None and knopf.isEnabled() and [x.text() for x in knopf.menu().actions()] == \
    [t for _, t in step_einstellungen.ENDE_A_WAHL]
ok("D4 wie in der STEP-Datei (Lage der Konstruktion) und zurück auf automatisch; Menü Ende A/B im Menüband")

import json  # noqa: E402

zeile = s.positionen.index(p)
db.position_aendern(p["id"], "technik", json.dumps(dict(sw.lesen(p.get("technik")), ende_a="umgekehrt")))
s.neu_laden()
zeile = next(i for i, q in enumerate(s.positionen) if q.get("id") == p["id"])
aufrufe.clear()
s.step_messen = lambda dateien=None, **kw: aufrufe.append(kw.get("enden"))      # nichts gemessen: Abbruch
s.art_aendern(zeile, pfad=quelle)
assert aufrufe == ["umgekehrt"], aufrufe
s.step_messen = messen
aufrufe.clear()
s.art_aendern(zeile, pfad=quelle)
neu_p = next(q for q in s.positionen if q.get("profil_id"))
assert aufrufe and aufrufe[0] == "umgekehrt" and sw.lesen(neu_p.get("technik")).get("ende_a") == "umgekehrt", aufrufe
assert neu_p.get("a_gerade") != "nein" and neu_p.get("b_gerade") == "nein", (neu_p.get("a_gerade"), neu_p.get("b_gerade"))
ok("D5 Art ändern / STEP neu einlesen aus den anderen Editoren misst mit der gespeicherten Wahl")
print("ALLE OK")
