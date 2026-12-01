"""Supportpaket 01.12.2026 (0.9.600).

- Rundrohr 101,6 × 2,11 mit Sattelschnitt wurde Drehteil „Sackbohrung, Querbohrung“: die Innenbohrung bestand aus
  einer durchgehenden Fläche und einem kurzen Splitter, der allein als Sackbohrung galt. Jetzt zählt die Länge, die
  alle Innenflächen gleichen Radius zusammen abdecken; eine echte Sackbohrung bleibt Sackbohrung.
- „Material …“ brauchte einmal 51 s, bis das Fenster stand, ohne Abschnitt im Zeitwächter: die Schritte stehen jetzt
  als Abschnitte im Protokoll (Material: Abmessungen rechnen, Fenster aufbauen, ERP-Lieferzeiten, …).
- STEP-Dateien der Problemteile (Art von Hand geändert, nicht messbar, Fehler) legt das Programm in Prüfsammlung/STEP
  ab (neueste 30, zusammen höchstens 200 MB, gleicher Inhalt einmal); das Support-Paket nimmt sie nur mit Haken mit.
- Diagnose „Hintergrundaufgaben (fertig)“ zählte die Dauer bis zur nächsten Abfrage (Sicherung 21.245 s): jetzt bis
  zum echten Ende des Fadens.
(Die Messung des Rohrs mit Sattelschnitt im ganzen STEP-Ablauf prüft tests/test_drehfraes.py, N06.)

Aufruf: python tests/test_support_0112.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut  # noqa: E402
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder  # noqa: E402
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
import step_drehfraes as dfm  # noqa: E402
from rohrlaser import art_korrekturen, hintergrund, support, tempo  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


def zyl(r, h, x=0.0, y=0.0, z=0.0, d=(0, 0, 1)):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z), gp_Dir(*d)), r, h).Shape()


def ohne(a, *s):
    for b in s:
        a = BRepAlgoAPI_Cut(a, b).Shape()
    return a


# ---------------------------------------------------------------- 1. Sattelschnitt-Rohr ist kein Drehteil
SATTEL = zyl(397.89, 400, -346.9, -200, 316.0, (0, 1, 0))       # Anschluss an ein Rohr Ø795,78
rohr = ohne(zyl(50.8, 300), zyl(48.69, 35), zyl(48.69, 265, z=35), SATTEL)
fl = dfm.flaechen(rohr)
innen = [e for e in fl if e["typ"] == "zylinder" and not e["konvex"] and e["radius"] < 50]
assert len(innen) == 2 and min(abs(e["z"][1] - e["z"][0]) for e in innen) < 40, [(e["radius"], e["z"]) for e in innen]
assert dfm.drehteil(fl) is None, dfm.drehteil(fl)
assert dfm.drehteil(dfm.flaechen(ohne(zyl(50.8, 300), zyl(48.69, 300), SATTEL))) is None
sack = dfm.drehteil(dfm.flaechen(ohne(zyl(20, 100), zyl(8, 50))))
assert sack and "Sackbohrung" in sack["merkmale"], sack
# zwei Teilflächen, die zusammen nur bis zur Hälfte reichen: weiter Sackbohrung
sack2 = dfm.drehteil(dfm.flaechen(ohne(zyl(20, 100), zyl(8, 20), zyl(8, 30, z=20))))
assert sack2 and "Sackbohrung" in sack2["merkmale"], sack2
ok("Rohr mit Sattelschnitt und geteilter Bohrung bleibt Rohr; echte Sackbohrung (auch geteilt) bleibt Drehteil")

# ---------------------------------------------------------------- 2. Abschnitte im Fenster „Material …“
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(beispiel_angebot.anlegen(db))
alt_min, alt_haupt = tempo.ABSCHNITT_MIN_S, tempo._HAUPT[0]
tempo.ABSCHNITT_MIN_S, tempo._HAUPT[0] = 0.0, threading.get_ident()
tempo._abschnitte.clear()
try:
    assert s.material_einstellen(lambda d: False) == 0
    namen = {n for n, _ in tempo._abschnitte}
finally:
    tempo.ABSCHNITT_MIN_S, tempo._HAUPT[0] = alt_min, alt_haupt
    tempo._abschnitte.clear()
assert {"Material: Abmessungen rechnen", "Material: Fenster aufbauen", "Material: Lieferlängen"} <= namen, namen
from rohrlaser.meterpreis_dialog import MeterpreisDialog  # noqa: E402
assert all(hasattr(getattr(MeterpreisDialog, m), "__wrapped__") for m in ("_lieferzeiten", "_lieferant", "_erp_feld"))
ok(f"Material-Fenster meldet seine Schritte dem Zeitwächter ({len(namen)} Abschnitte)")

# ---------------------------------------------------------------- 3. Dauer der Hintergrundaufgaben bis zum Ende
halt = threading.Event()
f = threading.Thread(target=halt.wait, name="Test 0112", daemon=True)
f.start()
hintergrund.melden(f)       # wie die Aufrufer: melden nach start()
time.sleep(0.05)
halt.set()
f.join()
w = tempo.Waechter(None, schreiben=lambda text: None)
w.takt()                    # der Zeitwächter sieht jede Sekunde nach
time.sleep(0.6)             # Abfrage erst später (wie das Supportpaket)
e = hintergrund.beendet()["Test 0112"]
assert e["anzahl"] == 1 and e["max_s"] < 0.5, e
ok(f"Hintergrundaufgabe: Dauer bis zum Ende ({e['max_s']:.2f} s), nicht bis zur Abfrage")
# ---------------------------------------------------------------- 4. STEP-Dateien der Problemteile
quelle = tmp / "quelle"
quelle.mkdir()
for i in range(5):
    (quelle / f"teil{i}.step").write_text(f"ISO-10303-21; Teil {i}\n" + "x" * (1000 * (i + 1)), encoding="utf-8")
mw = [dict(datei="teil0.step", pruefstatus="nicht messbar", hinweise="Kein Profilquerschnitt"),
      dict(datei="teil1.step", fehler="Zeitlimit"), dict(datei="teil2.step", pruefstatus="plausibel"),
      dict(datei="teil3.step", pruefstatus="plausibel")]
korr = [dict(gemessen="Dreh-/Frästeil: Drehteil", gewaehlt="Rohr/Profil: Rundrohr", m=mw[3])]
gr = art_korrekturen.problem_dateien(mw, korr)
assert set(gr) == {"teil0.step", "teil1.step", "teil3.step"} and gr["teil3.step"].startswith("Art von Hand"), gr
ps = art_korrekturen.ordner(db.pfad)
quellen = {f"teil{i}.step": quelle / f"teil{i}.step" for i in range(5)}
assert art_korrekturen.step_merken(ps, quellen, gr) == 3
assert art_korrekturen.step_merken(ps, quellen, gr) == 0, "gleicher Inhalt nur einmal"
e = support.erstellen(db, angebot_id=None, system=[])
assert not any(d.startswith("pruefsammlung/step/") for d in e["dateien"]), "ohne Haken keine STEP-Dateien"
e = support.erstellen(db, angebot_id=None, system=[], mit_step=True, jetzt=__import__("datetime").datetime(2030, 1, 1))
steps = [d for d in e["dateien"] if d.startswith("pruefsammlung/step/") and d.endswith(".step")]
assert len(steps) == 3 and "pruefsammlung/step/step.jsonl" in e["dateien"], e["dateien"]
assert "3 STEP-Datei(en) der Problemteile" in support.text(e) and "außer den STEP-Dateien" in support.text(e)
alt_h = art_korrekturen.STEP_HOECHSTENS
art_korrekturen.STEP_HOECHSTENS = 2
try:
    assert art_korrekturen.step_merken(ps, quellen, {"teil4.step": "nicht messbar"}) == 1
finally:
    art_korrekturen.STEP_HOECHSTENS = alt_h
liste = art_korrekturen.step_eintraege(ps)
assert [x["original"] for x in liste] == ["teil1.step", "teil4.step"], liste
assert len(list(art_korrekturen.step_ordner(ps).glob("*.step"))) == 2, "ältere Kopien gelöscht"
d = fenster.support_paket.__doc__
assert "STEP-Dateien der Problemteile" in d
ok("STEP-Dateien der Problemteile: abgelegt (ohne doppelte, neueste behalten), im Paket nur mit Haken")
db.schliessen()
