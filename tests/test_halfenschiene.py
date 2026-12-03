"""Halfenschiene erkennen (Supportpaket 03.12.2026, Patrick: „Falls die STEP der Halfenschiene dabei ist nicht als
Rechteckrohr erkennen sondern als Halfenschiene“). Prüfsammlung AE00-CC10_30_00_035/039/042: C 39,5 × 23 mit Schlitz 18
und dicken, schrägen Lippen (Wand 2,6 bis 5,1 mm) kam als C-Profil, von Hand wurde Rechteckrohr gewählt.
- H1 Halfenschiene 40/22 nach Zeichnung (40 × 22, Wand 2,5, Schlitz 18, Lippen 6 mm hoch, schräg): C-Profil mit
  Normprofil und Profilvorschlag „Halfenschiene 40/22“, Wandstärke sicher, kein Rohr als Auswahl.
- H2 Rechteckrohr 40 × 25 × 2 mit gelasertem Schlitz 18 (überall gleiche Wand) bleibt wie bisher (keine Halfenschiene),
  obwohl die Außenmaße zur Halfenschiene 40/25 passen.
- H3 Tabelle normprofile.halfenschiene: Maße ±1 mm, Lippen dicker als die Wand.
- H4 Programm: Grund in der Hinweisspalte (step.kant_grund).

Aufruf: python tests/test_halfenschiene.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
import erzeuge_testteile as et  # noqa: E402
from formen_baukasten import schreibe  # noqa: E402
from step_geometrie import analysiere_datei, rohr_grund  # noqa: E402

from rohrlaser import normprofile, step  # noqa: E402

HALFEN_40_22 = [(0, 0), (11, 0), (11, 6), (2.5, 2.5), (2.5, 19.5), (37.5, 19.5), (37.5, 2.5), (29, 6), (29, 0),
                (40, 0), (40, 22), (0, 22)]
RE_SCHLITZ = [(0, 0), (11, 0), (11, 2), (2, 2), (2, 23), (38, 23), (38, 2), (29, 2), (29, 0), (40, 0), (40, 25),
              (0, 25)]


def main():
    tmp = Path(tempfile.mkdtemp())
    schreibe({"H40_22": et.profil(HALFEN_40_22, 200), "RE_schlitz": et.profil(RE_SCHLITZ, 200)}, tmp)

    t = analysiere_datei(str(tmp / "H40_22.step"))[0]
    assert t.profilform == "C-Profil" and t.normprofil == "Halfenschiene 40/22", (t.profilform, t.normprofil)
    assert t.profil_id_vorschlag == "Halfenschiene 40/22", t.profil_id_vorschlag
    assert t.sicherheit["wandstaerke"] == "sicher" and abs(t.wandstaerke - 2.5) < 0.05, (t.wandstaerke, t.sicherheit)
    assert not any(h.startswith("Wandstärke nicht einheitlich") for h in t.hinweise), t.hinweise
    assert any("Halfenschiene 40/22 erkannt" in h for h in t.hinweise), t.hinweise
    assert t.geschlossen is None or rohr_grund(t), "Halfenschiene darf kein offen gezeichnetes Rohr sein"
    print("OK     H1 Halfenschiene 40/22")

    r = analysiere_datei(str(tmp / "RE_schlitz.step"))[0]
    assert not r.normprofil.startswith("Halfenschiene"), (r.profilform, r.normprofil)
    print(f"OK     H2 Rechteckrohr mit Schlitz bleibt {r.profilform}")

    h = normprofile.halfenschiene
    assert h(39.5, 23.0, 17.9, 2.6, 5.14) == "Halfenschiene 40/22"        # Prüfsammlung 03.12.2026
    assert h(40, 22, 18) == "Halfenschiene 40/22" and h(72, 48.5, 33) == "Halfenschiene 72/48"
    assert h(40, 25, 18, 2.0, 2.0) is None                                 # gleiche Wand: Rohr mit Schlitz
    assert h(60, 40, 20) is None and h(39.5, 23, 21) is None
    print("OK     H3 Tabelle")

    m = dict(profilform="C-Profil", normprofil="Halfenschiene 40/22")
    assert "Halfenschiene 40/22 (Ankerschiene)" in step.kant_grund(m), step.kant_grund(m)
    print("OK     H4 Hinweisspalte")


if __name__ == "__main__":
    main()
    print("Alle Halfenschienen-Tests bestanden.")
