"""Normteil-Erkennung am Bauteilnamen: Halbzeug- und allgemeine Normen machen kein Normteil (A-2026-007 P1a,
Befunde B01/B02, Patrick 03.12.2026).

- B01 „RR 42,4x2 DIN EN 10219“, „DIN EN 10305-3“, „DIN EN 10058“: der innerste Nummernkreis zählt (EN 10219), das
  Rohr bleibt Fertigungsteil, auch mit dem Begriff „DIN“ der Vorgabeliste step_normteile.
- B02 allgemeine Normen (ISO 2768, DIN EN ISO 9013, ISO 13920) im Namen: kein Normteil, keine Normangabe.
- Gegenproben: Normen von Verbindungselementen bleiben sicher (DIN 933, ISO 4032, DIN EN ISO 4762), auch neben einer
  allgemeinen Norm; eine unbekannte Norm (DIN 99999) bleibt wie bisher ein wahrscheinliches Normteil.

Aufruf: python tests/test_normteil_namen.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "programm"))

from rohrlaser import importprofil, zukaufteile  # noqa: E402

VORGABE = dict(step_normteile="ISO; DIN; Schraube; Mutter; Scheibe; Stift; Niet; Normteil", step_zukauf_begriffe="ja")


def teil(name, form="Rundrohr", a="42.4", b="0", lg="500"):
    return dict(datei="T", koerper="1", bauteil=name, artikel=name, bauteiltyp="Profil", profilform=form, abm_a=a,
                abm_b=b, wandstaerke="2", laenge=lg)


def normteil(m):
    importprofil.anwenden([m], einstellungen=VORGABE)
    return m.get("_normteil")


# B01
for name in ("RR 42,4x2 DIN EN 10219", "Rohr 40x2 DIN EN 10305-3", "Flach 40x5 DIN EN 10058", "Rohr EN 10219",
             "QR 40x40x3 DIN-EN-10219"):
    m = teil(name)
    assert zukaufteile.halbzeug_norm(name), name
    assert normteil(m) is None and not m.get("_zukaufteil"), (name, m.get("_normteil"), m.get("_zukaufteil"))
print("OK: B01 Halbzeugnorm auch als „DIN EN 10219“: kein Normteil")

# B02
for name in ("Halter ISO 2768-mK", "Konsole DIN EN ISO 9013", "Rahmen ISO 13920-BF", "Lasche DIN ISO 2768-1 m"):
    m = teil(name, form="Blech", a="300", b="200", lg="300")
    assert zukaufteile.norm(name) == (None, None), (name, zukaufteile.norm(name))
    assert normteil(m) is None and not m.get("_zukaufteil"), (name, m.get("_normteil"), m.get("_zukaufteil"))
print("OK: B02 allgemeine Normen (ISO 2768, DIN EN ISO 9013, ISO 13920): kein Normteil")

# Gegenproben
for name, kat in (("DIN 933 M8x20", zukaufteile.SCHRAUBE), ("ISO 4032 M12", zukaufteile.MUTTER),
                  ("DIN EN ISO 4762 M8x20", zukaufteile.SCHRAUBE), ("Halter ISO 2768 mit ISO 4762 M6", zukaufteile.SCHRAUBE)):
    m = teil(name, form="Drehteil", a="13", lg="25")
    assert normteil(m), name
    info = m["_zukaufteil"]
    assert info["kategorie"] == kat and info["vertrauen"] == zukaufteile.SICHER, (name, info)
m = teil("Sonderteil DIN 99999", form="Drehteil", a="20", lg="20")
assert normteil(m) and m["_zukaufteil"]["vertrauen"] == zukaufteile.WAHRSCHEINLICH, m.get("_zukaufteil")
print("OK: Normen von Verbindungselementen bleiben sicher, unbekannte Norm bleibt wahrscheinlich")
