"""Halfenschiene erkennen (Supportpaket 03.12.2026, Patrick: „Falls die STEP der Halfenschiene dabei ist nicht als
Rechteckrohr erkennen sondern als Halfenschiene“). Prüfsammlung AE00-CC10_30_00_035/039/042: C 39,5 × 23 mit Schlitz 18
und dicken, schrägen Lippen (Wand 2,6 bis 5,1 mm) kam als C-Profil, von Hand wurde Rechteckrohr gewählt.
- H1 Halfenschiene 40/22 nach Zeichnung (40 × 22, Wand 2,5, Schlitz 18, Lippen 6 mm hoch, schräg): C-Profil mit
  Normprofil und Profilvorschlag „Halfenschiene 40/22“, Wandstärke sicher, kein Rohr als Auswahl.
- H2 Rechteckrohr 40 × 25 × 2 mit gelasertem Schlitz 18 (überall gleiche Wand) bleibt wie bisher (keine Halfenschiene),
  obwohl die Außenmaße zur Halfenschiene 40/25 passen.
- H3 Tabelle normprofile.halfenschiene: Maße ±1 mm, Lippen dicker als die Wand.
- H4 Programm: Grund in der Hinweisspalte (step.kant_grund).
- H5 Ausschnitt Ø24 über den Schlitz (Patrick 03.12.2026: „Die 24-mm-Bohrungen auch als Schneidkontur in dem
  Schlitz?“): je Lippe ein Bogen, bisher als Wand gezählt und im Schneidweg vergessen; jetzt je Lippe ein Ausschnitt
  mit Schnittlänge, Kreismitte im Schlitz (kein Bohrungs-Ø an falscher Stelle).
- H6 Laserzeit (Patrick 03.12.2026: Lippen mit eigener Dicke rechnen): Schnitte durch die Lippen (je Ende Breite −
  Schlitz, Ausschnitte im Schlitz) mit Vorschub und Einstich der Lippendicke (wand_max), Rest mit der Wand (bisher lief
  die ganze Schiene mit der Lippendicke: stammdaten.wand_schneiden nimmt bei der Halfenschiene die Wand).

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
from formen_baukasten import ohne, schreibe, zyl  # noqa: E402
from step_geometrie import analysiere_datei, rohr_grund  # noqa: E402

from rohrlaser import normprofile, step  # noqa: E402

HALFEN_40_22 = [(0, 0), (11, 0), (11, 6), (2.5, 2.5), (2.5, 19.5), (37.5, 19.5), (37.5, 2.5), (29, 6), (29, 0),
                (40, 0), (40, 22), (0, 22)]
RE_SCHLITZ = [(0, 0), (11, 0), (11, 2), (2, 2), (2, 23), (38, 23), (38, 2), (29, 2), (29, 0), (40, 0), (40, 25),
              (0, 25)]


def main():
    tmp = Path(tempfile.mkdtemp())
    mit_ausschnitt = ohne(et.profil(HALFEN_40_22, 200), zyl(12, 9, 100, 20, -1, (0, 1, 0)))
    schreibe({"H40_22": et.profil(HALFEN_40_22, 200), "RE_schlitz": et.profil(RE_SCHLITZ, 200),
              "H40_22_d24": mit_ausschnitt}, tmp)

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

    a = analysiere_datei(str(tmp / "H40_22_d24.step"))[0]
    aus = [k for k in a.konturen_liste if k.get("art") == "Ausschnitt"]
    assert a.normprofil == "Halfenschiene 40/22" and len(aus) == 2, (a.normprofil, a.konturen_liste)
    assert all(abs(k["z"] - 100) < 0.1 and k["schnittlaenge"] > 15 for k in aus), aus
    assert not any(k.get("art") == "Bohrung" for k in a.konturen_liste), a.konturen_liste
    ohne_a = t.schneidweg
    assert a.schneidweg > ohne_a + 30, (a.schneidweg, ohne_a)
    print(f"OK     H5 Ausschnitt Ø24 im Schlitz: 2 Ausschnitte, Schneidweg {ohne_a:.1f} -> {a.schneidweg:.1f} mm")

    laserzeit(tmp)


def laserzeit(tmp):
    import step_messen
    from rohrlaser import rechnen
    from rohrlaser.datenbank import Datenbank
    step_messen.main(["--ausgabe", str(tmp / "m.txt"), "--json", str(tmp / "m.json"), "--netze", str(tmp / "n"),
                      str(tmp / "H40_22_d24.step")])
    mw = step.lade_netze(step.lies_messwerte(tmp / "m.txt"), tmp / "n")
    for x in mw:
        x.update(_saetze=1, _stueck=1, _uebernehmen=True)
    db = Datenbank(tmp / "b.db")
    erg = step.uebernehmen(mw, [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 10, neue_profile=True,
                           zukauf_liste=[])
    db.profile_anlegen(erg["profile"])
    (p,) = erg["positionen"]
    a = db.angebot_neu(dict(kunde="Test", maschine="T11"))
    db.position_neu(a, {n: v for n, v in p.items() if not n.startswith("_")})
    kopf, pos, k, tab = db.angebot(a), db.positionen(a), db.kontext(), db.tabellen()
    pr = dict(k.profile[pos[0]["profil_id"]], profil_id=pos[0]["profil_id"])
    je, mm_k, n_k, dicke = rechnen.halfen_lippen(pos[0], pr)
    assert abs(je - 22) < 0.01 and n_k == 2 and abs(mm_k - 46.9) < 0.5 and dicke > 4, (je, mm_k, n_k, dicke)
    w = rechnen.position_werte(pos[0], kopf, k, tab)
    sd, _, _ = rechnen.schneidzeit(pos[0], kopf, w["wand_schneiden"], tab, k)
    ez = rechnen.zeit_enden(pos[0], kopf, sd, tab, k, sd["vorschub_gross"])
    assert ez["fehlt"] is None and abs(ez["doppel_mm"] - (2 * je + mm_k)) < 1e-6 and ez["doppel"] > 0, ez
    from rohrlaser.stammdaten import wand_schneiden
    assert wand_schneiden(pr) == pr["wand"] and w["wand_schneiden"] == pr["wand"], "Grundzeit mit der Wand, nicht der Lippe"
    ohne = dict(pos[0], profil_id="C-Profil 40x22x2,5")       # ohne Halfenschiene: keine Lippen
    assert rechnen.halfen_lippen(ohne, dict(pr, profil_id="C-Profil 40x22x2,5")) is None
    print(f"OK     H6 Laserzeit Lippen: {2 * je + mm_k:.1f} mm mit {dicke:.2f} mm, Mehrzeit {ez['doppel']:.2f} s")


if __name__ == "__main__":
    main()
    print("Alle Halfenschienen-Tests bestanden.")
