"""U-Profil mit Steg und Flansch verschieden dick (Update-Plan 24.12.2026, Paket 3.1, Entscheidung E5 = ja):

- gerade Schnittlänge und Umfang mit getrennter Flanschdicke (Wandstärke max. bzw. UPN-Tabelle): 2·A + 4·B − 2·Steg
  statt 2 × Fläche / Steg + 2 × Steg; U 60×30 Steg 4/Flansch 8 (Prüfteil P03): 168 → 116 mm je Schnitt
- U-Profile mit einer Dicke und alle anderen Formen rechnen bitgleich wie vorher
- Querschnitt (Skizze, 3D): Flansche mit eigener Dicke, Außenflächen und Umfang der Abwicklung unverändert
- Schneidweg-Rechner (zerlegung) und Profil aus dem STEP-Import (P03) nehmen die Flanschdicke mit

Aufruf: python tests/test_u_flansch_2412.py
"""
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import optimierung as opt, schneidweg, skizze as sk  # noqa: E402


def ok(t):
    print("OK    ", t)


def nah(a, b, t, tol=1e-9):
    assert abs(a - b) <= tol, (t, a, b)


# --- Schnittlänge und Umfang ----------------------------------------------------------------------------------------
nah(opt.schnittlaenge("U-Profil", 60, 30, 4, 656, wand_flansch=8), 116.0, "P03 gerader Schnitt")
nah(opt.umfang("U-Profil", 60, 30, 4, 656, wand_flansch=8), 232.0, "P03 Umfang")
nah(opt.schnittlaenge("U-Profil", 60, 30, 4, 656), 168.0, "ohne Flanschdicke wie bisher (Fläche / Wand)")
nah(opt.umfang("U-Profil", 100, 50, 6, 1350, "UPN 100"), 388.0, "UPN 100 aus der Normtabelle (Flansch 8,5)")
nah(opt.umfang("U-Profil", 100, 50, 6, 1350), 2 * 1350 / 6 + 12, "ohne Profil-ID wie bisher")
ok("U-Profil mit dickerem Flansch: 2·A + 4·B − 2·Steg (P03 116 statt 168 mm je Schnitt, UPN 100 388 statt 462 mm Umfang)")

# gleiche Dicke (auch Wandstärke max. = Wand) und andere Formen: unverändert
for args, kw in [(("U-Profil", 60, 30, 4, 448), {}), (("U-Profil", 60, 30, 4, 448), dict(wand_flansch=4)),
                 (("U-Profil", 60, 30, 4, 448), dict(wand_flansch=4.04)),
                 (("L-Profil", 40, 40, 4, 304), dict(wand_flansch=8)), (("C-Profil", 100, 50, 3, 600), dict(wand_flansch=6)),
                 (("Quadratrohr", 40, None, 3), dict(wand_flansch=8)), (("Rundrohr", 42.4, None, 2), {})]:
    alt = opt.umfang(*args)
    nah(opt.umfang(*args, **kw), alt, f"bitgleich {args} {kw}", 0.0)
assert opt.flansch_dicke("U-Profil", 4, 4.04) is None and opt.flansch_dicke("L-Profil", 4, 8) is None
assert opt.flansch_dicke("U-Profil", 4, 8) == 8 and opt.flansch_dicke("U-Profil", 6, None, "UPN 100") == 8.5
ok("eine Wanddicke, Wandstärke max. bis +0,05 mm und andere Formen rechnen bitgleich")

# --- Querschnitt ----------------------------------------------------------------------------------------------------
q = sk.Querschnitt(dict(form="U-Profil", a=60, b=30, wand=4, wand_max=8))
q1 = sk.Querschnitt(dict(form="U-Profil", a=60, b=30, wand=4))
assert q.umriss[0] == [(15, -30), (-15, -30), (-15, -22), (11, -22), (11, 22), (-15, 22), (-15, 30), (15, 30)], \
    q.umriss
assert q.umfang == q1.umfang == 120 and q.dicke == 8 and q1.dicke == 4
assert [f.breite for f in q.flaechen] == [f.breite for f in q1.flaechen]
assert q1.umriss[0][2] == (-15, -26), q1.umriss
ok("Querschnitt: Flansche 8 mm, Steg 4 mm; Außenflächen und Umfang der Abwicklung wie vorher")

# --- Schneidweg-Rechner ----------------------------------------------------------------------------------------------
z = schneidweg.zerlegung(dict(form="U-Profil", a=60, b=30, wand=4, wand_max=8, flaeche_manuell=656))
assert z == (60, 56), z
ok("Schneidweg-Rechner: gerader Schnitt 60 (Steg) + 56 (Flansche) = 116 mm")
print("Alle Prüfungen U-Profil Steg/Flansch bestanden.")
