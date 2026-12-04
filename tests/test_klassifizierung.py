"""Klassifizierung sichtbar machen (A-2026-007 P1d, Befund B13; Patrick 03.12.2026).

- step.klassifizierung: Klasse, Unterart, Zustand (automatisch, von Hand, wie gelernt, Normteil laut Name, Näherung,
  prüfen), Kandidaten je Klasse mit Grund, Verlauf; liest nur (Messwerte unverändert).
- Fenster „Klassifizierung …“: Klasse übernehmen, letzte Änderung zurücknehmen, automatische Erkennung; nicht gemessene
  Klassen sind nicht übernehmbar.
- 3D „Farben nach Art“: Farbe je Klasse, von Hand und Näherung vorrangig, alle Farben mit Legende.
- B13: Erkennung als Wort (sicher/prüfen/unsicher), keine Prozentzahl in Kurztext und 3D-Hinweis.

Aufruf: python tests/test_klassifizierung.py
"""
import copy
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])
from rohrlaser import ansicht3d, bauteil_analyse as ba, step, step_viewer, zukaufteile  # noqa: E402
from rohrlaser.klassifizierung_dialog import KlassifizierungDialog  # noqa: E402


def teil():
    blech = dict(bauteiltyp="Blech gekantet", profilform="Blech gekantet", abm_a="300", abm_b="40", wandstaerke="5",
                 laenge="300")
    return dict(datei="T", koerper="1", bauteil="Lasche", bauteiltyp="Profil", profilform="Flachstahl", abm_a="40",
                abm_b="5", wandstaerke="5", laenge="300", huelle="300|40|5", volumen="60000", n_flaechen="6",
                n_kanten="12", arten=json.dumps({"Blech": blech, "Dreh-/Frästeil": {"grund": "nicht messbar"}}),
                _werkstoff="1.4301", _uebernehmen=True)


# ------------------------------------------------------------------ Modell
m = teil()
vorher = copy.deepcopy(m)
k = step.klassifizierung(m)
assert m == vorher, "nur lesen"
assert (k["klasse"], k["unterart"], k["zustand"], k["quelle"]) == (step.ART_PROFIL, "Flachstahl", step.KL_AUTOMATISCH,
                                                                    "Messung"), k
kand = {x["klasse"]: x for x in k["kandidaten"]}
assert [x["klasse"] for x in k["kandidaten"]] == list(step.ART_GRUPPEN), k["kandidaten"]
assert kand[step.ART_BLECH]["messbar"] and kand[step.ART_BLECH]["unterart"] == "Kantteil"
assert not kand[step.ART_DREHFRAES]["messbar"] and kand[step.ART_DREHFRAES]["grund"] == "nicht messbar"
assert kand[step.ART_PROFIL]["aktuell"] and step.klasse_text(m) == "Rohr/Profil – Flachstahl"
assert step.art_setzen(m, step.ART_BLECH)
k = step.klassifizierung(m)
assert (k["klasse"], k["zustand"], k["quelle"], k["gemessen"]) == (step.ART_BLECH, step.KL_HAND, "Hand",
                                                                    step.ART_PROFIL), k
assert len(k["verlauf"]) == 1 and step.klasse_text(m) == "Blech – Kantteil (von Hand)", step.klasse_text(m)
m["_art_gelernt"] = True
assert step.klassifizierung(m)["zustand"] == step.KL_GELERNT
n = dict(teil(), arten="", bauteiltyp="Drehteil", profilform="Drehteil", bauteil="DIN 933 M8x20",
         art_grund="Norm DIN 933 im Bauteilnamen")
zukaufteile.anwenden(n)
assert step.klassifizierung(n)["zustand"] == step.KL_NORMNAME
f = dict(teil(), bauteiltyp="Frästeil", profilform="Frästeil",
         drehfraes=json.dumps(dict(art="Frästeil", merkmale=["nicht erkannt, Maße aus dem Hüllquader"])))
assert step.klassifizierung(f)["zustand"] == step.KL_NAEHERUNG
assert step.klassifizierung(dict(teil(), pruefstatus="prüfen"))["zustand"] == step.KL_PRUEFEN
print("OK: Klassifizierung je Teil: Klasse, Unterart, Zustand, Kandidaten mit Grund, Verlauf (nur lesen)")

# ------------------------------------------------------------------ Fenster
m = teil()
aufrufe = []


def setzen(gr):
    aufrufe.append(gr)
    return step.art_setzen(m, gr)


d = KlassifizierungDialog(None, m, "Lasche", setzen=setzen, zuruecknehmen=lambda: step.art_zuruecknehmen(m),
                          automatisch=lambda: step.art_automatisch(m))
assert "Flachstahl" in d.l_klasse.text() and d.l_zustand.text() == step.KL_AUTOMATISCH
assert d.kandidaten.rowCount() == 3 and d.verlauf.rowCount() == 0
assert not d.k_zurueck.isEnabled() and not d.k_auto.isEnabled()
# nicht gemessen: wählbar nur mit einem Weg dorthin (A-2026-007 P1c: Näherung aus dem Hüllquader bzw. Nachmessung)
assert d.waehlen(step.ART_DREHFRAES) and d.k_uebernehmen.isEnabled() == bool(step.art_weg(m, step.ART_DREHFRAES))
assert d.waehlen(step.ART_PROFIL) and not d.k_uebernehmen.isEnabled(), "jetzige Klasse"
assert d.waehlen(step.ART_BLECH) and d.k_uebernehmen.isEnabled() and d.uebernehmen()
assert step.art_gruppe(m) == step.ART_BLECH and aufrufe == [step.ART_BLECH]
assert "Kantteil" in d.l_klasse.text() and "von Hand" in d.l_zustand.text() and d.verlauf.rowCount() == 1
assert d.k_zurueck.isEnabled() and d.k_auto.isEnabled()
assert d.zuruecknehmen() and step.art_gruppe(m) == step.ART_PROFIL and m["_werkstoff"] == "1.4301"
assert d.verlauf.rowCount() == 0 and not d.k_auto.isEnabled()
assert d.waehlen(step.ART_BLECH) and d.uebernehmen() and d.automatisch() and step.art_gruppe(m) == step.ART_PROFIL
d.close()
print("OK: Fenster Klassifizierung: übernehmen, zurücknehmen, automatisch; nicht gemessene Klasse gesperrt")

# ------------------------------------------------------------------ 3D Farben nach Art
assert step_viewer.klasse_art(teil()) == "ZR"
m = teil()
step.art_setzen(m, step.ART_BLECH)
assert step_viewer.klasse_art(m) == "ZH"
assert step_viewer.klasse_art(dict(teil(), bauteiltyp="Blech", profilform="Blech")) == "ZB"
assert step_viewer.klasse_art(dict(teil(), bauteiltyp="Drehteil", profilform="Drehteil")) == "ZD"
assert step_viewer.klasse_art(f) == "ZN"
assert {"ZR", "ZB", "ZD", "ZH", "ZN"} <= set(ansicht3d.REIHE) and all(a in ansicht3d.FARBE for a in ansicht3d.REIHE)
print("OK: 3D „Farben nach Art“: je Klasse, von Hand und Näherung vorrangig, in der Legende")

# ------------------------------------------------------------------ B13
assert [ba.stufe_wort(x) for x in (100, 90, 89, 50, 49, None, "x")] == ["sicher", "sicher", "prüfen", "prüfen",
                                                                       "unsicher", "unsicher", "unsicher"]
kurz = ba.kurztext(dict(kategorie="Vierkantrohr", konfidenz=96, stufe="sicher"))
assert kurz == "Vierkantrohr · sicher" and "%" not in kurz, kurz
assert "%" not in ba.kurztext(dict(kategorie="Blechteil", konfidenz=70))
print("OK: B13 Erkennung als Wort, keine Prozentzahl")
print("Alles in Ordnung.")
