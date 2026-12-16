"""Wandstärke von Rechteck- und Quadratrohren mit innen enger gerundeten Ecken (Supportpaket 16.12.2026).

Angebot 2026-00247: RE 150x100x8 (Außenradius 20, Innenradius 8) wurde als RE 150x100x6,3 gemessen, weil der kleinste
Abstand Außen–Innenkontur in der Ecke liegt (Radien nicht gleichmittig). Die Teile werden hier erzeugt (kein
Kunden-STEP im Repository). Soll: Wand = gerade Seiten, „sicher“, Eckabstand als Hinweis; gleichmittige Radien,
wirklich ungleiche Wände (P10, Wand 2 und 3) und eine dünne Stelle an einer geraden Seite bleiben wie bisher.
Aufruf: python tests/test_step_wand_ecken.py
"""
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER), str(HIER.parent / "programm" / "step_messung")]
import erzeuge_testteile as et  # noqa: E402
from step_geometrie import analysiere_datei  # noqa: E402


def kasten(b, h, t, lg, r_aussen, r_innen):
    """Hohlprofil b × h × t, Länge lg, Außen- und Innenradius frei (auch nicht gleichmittig)."""
    def block(bb, hh, ll, r):
        ecken = [(-bb / 2, -hh / 2), (bb / 2, -hh / 2), (bb / 2, hh / 2), (-bb / 2, hh / 2)]
        return et.profil(ecken, ll, {p: r for p in ecken} if r > 0 else None)
    return et.cut(block(b, h, lg, r_aussen), et.verschiebe(block(b - 2 * t, h - 2 * t, lg + 2, r_innen), 0, 0, -1))


FAELLE = {  # Name: (Teil, Form, Wand, Sicherheit, Eckhinweis erwartet)
    "RE150x100x8_r20_r8": (lambda: kasten(150, 100, 8, 600, 20, 8), "Rechteckrohr", 8.0, "sicher", True),
    "QR80x80x5_r10_r3": (lambda: kasten(80, 80, 5, 500, 10, 3), "Quadratrohr", 5.0, "sicher", True),
    "RE150x100x8_r20_r12": (lambda: kasten(150, 100, 8, 600, 20, 12), "Rechteckrohr", 8.0, "sicher", False),
    # dünne Stelle (Nut 0,5 mm) an einer geraden Seite zwischen den Messstellen: kein Eckeffekt (Codex-Review #933)
    "RE150x100x8_r20_r8_Nut": (lambda: et.cut(kasten(150, 100, 8, 600, 20, 8), et.BRepPrimAPI_MakeBox(
        et.gp_Pnt(-16, 41, -1), 3, 1.5, 602).Shape()), "Rechteckrohr", 6.34, "unsicher", False),
    "RE60x40_Wand2und3": (lambda: et.cut(et.profil([(-30, -20), (30, -20), (30, 20), (-30, 20)], 600),
                                         et.profil([(-28, -17), (28, -17), (28, 18), (-28, 18)], 600)),
                          "Rechteckrohr", 2.0, "unsicher", False),
}

fehler = 0
with tempfile.TemporaryDirectory() as tmp:
    for name, (teil, form, wand, sicher, eck) in FAELLE.items():
        try:
            et.schreibe(teil(), name, Path(tmp))
            (t,) = analysiere_datei(str(Path(tmp) / f"{name}.step"))
            assert t.profilform == form, f"Profilform {t.profilform!r}"
            assert abs(t.wandstaerke - wand) <= 0.01, f"Wand {t.wandstaerke:.3f}, soll {wand}"
            assert t.sicherheit.get("wandstaerke") == sicher, f"Sicherheit {t.sicherheit.get('wandstaerke')!r}"
            hinweis = [h for h in t.hinweise if h.startswith("Ecken innen enger gerundet")]
            assert bool(hinweis) == eck, f"Eckhinweis {hinweis!r}"
            assert not eck or not any(h.startswith("Wandstärke nicht einheitlich") for h in t.hinweise), t.hinweise
            print(f"OK   {name}: {t.profilform} Wand {t.wandstaerke:.2f} {sicher}")
        except AssertionError as e:
            fehler += 1
            print(f"FEHLER {name}: {e}")

print("Alle Prüfungen bestanden." if not fehler else f"{fehler} Fehler.")
sys.exit(1 if fehler else 0)
