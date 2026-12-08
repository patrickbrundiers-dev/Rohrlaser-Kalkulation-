"""Artwechsel ohne Datenverlust, Verlauf und Rücknahme (A-2026-007 P1b, Befunde B05, B09, B11; Patrick 03.12.2026).

- B09 Rohr/Profil → Blech → zurück: Haken, Profil und Werkstoff der ersten Art kommen zurück; eine neue Art wird wie
  bisher neu vorbelegt (keine Eingaben mitgenommen).
- Verlauf je Teil; „letzte Änderung zurücknehmen“ und „automatische Erkennung wiederherstellen“.
- B05 3D-Ansicht: eine nicht gemessene Art bzw. ein Normteil laut Name ändert nichts und meldet False.
- B11 Nachregel Klotz → Frästeil: die Hüllquader-Näherung bleibt gekennzeichnet.

Aufruf: python tests/test_art_verlauf.py
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]

from rohrlaser import step, step_viewer, zukaufteile  # noqa: E402


def teil():
    blech = dict(bauteiltyp="Blech", profilform="Blech", abm_a="300", abm_b="40", wandstaerke="5", laenge="300")
    return dict(datei="T", koerper="1", bauteil="Lasche", bauteiltyp="Profil", profilform="Flachstahl", abm_a="40",
                abm_b="5", wandstaerke="5", laenge="300", huelle="300|40|5", volumen="60000", n_flaechen="6",
                n_kanten="12", arten=json.dumps({"Blech": blech, "Dreh-/Frästeil": {"grund": "nicht messbar"}}),
                _werkstoff="1.4301", _profil="FL 40x5", _uebernehmen=True, _stueck=12)


# B09
m = teil()
assert step.art_setzen(m, step.ART_BLECH)
assert not any(k in m for k in ("_werkstoff", "_profil", "_uebernehmen")), "neue Art: neu vorbelegen wie bisher"
m["_werkstoff"] = "S235"
assert step.art_setzen(m, step.ART_PROFIL)
assert (m["_werkstoff"], m["_profil"], m["_uebernehmen"], m["_stueck"]) == ("1.4301", "FL 40x5", True, 12), m
assert step.art_setzen(m, step.ART_BLECH) and m["_werkstoff"] == "S235", m.get("_werkstoff")
assert [e["weg"] for e in m["_art_verlauf"]] == ["gruppe"] * 3, m["_art_verlauf"]
print("OK: B09 hin und zurück: Eingaben je Art bleiben, Verlauf mit drei Wechseln")

# Rücknahme und automatische Erkennung
assert step.art_zuruecknehmen(m) and step.art_gruppe(m) == step.ART_PROFIL and m["_werkstoff"] == "1.4301"
assert len(m["_art_verlauf"]) == 2, m["_art_verlauf"]
assert step.art_setzen(m, step.ART_BLECH) and step.art_automatisch(m)
assert step.art_gruppe(m) == step.ART_PROFIL and "_art_gemessen" not in m
assert not step.art_automatisch(m) and not step.art_zuruecknehmen(dict(teil(), _art_verlauf=[]))
print("OK: letzte Änderung zurücknehmen, automatische Erkennung wiederherstellen")

# B05
m = teil()
assert step_viewer.art_setzen(m, step_viewer.DREHFRAES) is False
assert m["_werkstoff"] == "1.4301" and step.art_gruppe(m) == step.ART_PROFIL
n = dict(teil(), arten="", bauteiltyp="Drehteil", profilform="Drehteil", bauteil="DIN 933 M8x20",
         art_grund="Norm DIN 933 im Bauteilnamen")
zukaufteile.anwenden(n)
vorher = dict(n)
assert step_viewer.art_setzen(n, step_viewer.ROHR) is False and n == vorher, "nichts geändert"
assert step_viewer.art_setzen(n, step_viewer.DREHFRAES) is False and n == vorher
assert "Normteil laut Bauteilname" in step.arten(n)[step.ART_BLECH]["grund"], step.arten(n)[step.ART_BLECH]
print("OK: B05 3D-Ansicht ändert nicht gemessene Arten und Normteile laut Name nicht, Grund im Artmenü stimmt")

# B11
import step_arten as sa  # noqa: E402
import step_drehfraes as df  # noqa: E402
import step_geometrie as g  # noqa: E402
t = g.Teil(datei="T", koerper=1)
t.bauteiltyp, t.profilform, t.abm_a, t.abm_b, t.laenge = "Profil", "Quadratrohr", 60.0, 60.0, 40.0
t.sicherheit = dict(wandstaerke="unsicher", profil="sicher")
f = g.Teil(datei="T", koerper=1)
f.bauteiltyp = f.profilform = df.FRAESTEIL
f.drehfraes = dict(art=df.FRAESTEIL, merkmale=[df.VON_HAND], zusatz=[], text=f"Frästeil ({df.VON_HAND})")
t.arten = {sa.DREHFRAES: f}
r = sa._nachregeln(t)
assert r is f and r.drehfraes["merkmale"] == [df.NAEHERUNG], r.drehfraes
assert df.NAEHERUNG in r.drehfraes["text"], r.drehfraes["text"]
print("OK: B11 Klotz → Frästeil: Hüllquader-Näherung bleibt gekennzeichnet")
