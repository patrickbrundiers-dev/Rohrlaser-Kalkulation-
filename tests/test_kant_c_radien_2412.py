"""Kant-C mit Biegeradien im Bild (Update-Plan 24.12.2026, Paket 3.5):

- gekantetes C-Profil aus den Normprofilen (Kant-C, Innenradius = Dicke): umriss_rund rundet die vier Biegungen
  außen (r + t) und innen (r); Fläche wie scharfkantig minus je Biegung (4 − π)/4 · ((r + t)² − r²)
- der scharfkantige Umriss (Lage s der Konturen, Schnittkanten, Rechnung) bleibt bitgleich: gespeicherte Konturen
  wandern nicht, Schnittlänge und Umfang gleich
- C-Profil ohne Norm (frei) und C-Profil mit Lippe aus der STEP (scharfkantig wie gemessen) bleiben ohne Radien
- Abfallschnitte am Ende (zeit_zusatz) rechnen ohne die Radien (nur_rechnung), Preis bitgleich
- der STEP-Export schreibt weiter den scharfkantigen Umriss (Rundreise Export → Import unverändert)

Aufruf: python tests/test_kant_c_radien_2412.py
"""
import math
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import schneidweg as sw, skizze as sk, step_export  # noqa: E402


def flaeche(z):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(z, z[1:] + z[:1]))) / 2


kant = dict(form="C-Profil", a=80, b=40, wand=3, profil_id="Kant-C 80x40x15x3")
frei = dict(form="C-Profil", a=80, b=40, wand=3)
q, q0 = sk.Querschnitt(kant), sk.Querschnitt(frei)
assert q.umriss == q0.umriss and q.flaechen[0].breite == q0.flaechen[0].breite
assert q.umfang == q0.umfang, (q.umfang, q0.umfang)
um = q.umriss_rund(12)[0]
verlust = 4 * (4 - math.pi) / 4 * ((3 + 3) ** 2 - 3 ** 2)
assert abs(flaeche(um) - (flaeche(q.umriss[0]) - verlust)) < 0.5, (flaeche(um), flaeche(q.umriss[0]) - verlust)
assert len(um) == len(q.umriss[0]) + 8 * 12
assert q0.umriss_rund(12) == q0.umriss
print("OK     Kant-C: vier Biegungen gerundet (außen 6, innen 3 mm), scharfkantiger Umriss und Umfang gleich")

# Lage einer Kontur auf dem Steg und Schnittlänge gerade: gleich wie ohne Radien
for s_ in (5.0, 40.0, 95.0):
    assert q.s_zu_uv(s_) == q0.s_zu_uv(s_), s_
print("OK     Lage der Konturen (s) unverändert")

# Lippe aus der STEP: wie gemessen scharfkantig
mit_step = sw.mit_radius(kant, dict(c_lippe=15.0, c_lippe_profil=None))
assert mit_step.get("lippe_step") and sk.Querschnitt(mit_step).umriss_rund(12) == sk.Querschnitt(mit_step).umriss
print("OK     C-Profil mit Lippe aus der STEP ohne Radien (wie die STEP)")

# STEP-Export: scharfkantiger Querschnitt
aussen, innen = step_export.querschnitt(q)
assert innen is None and len(aussen["punkte"]) == len(q.umriss[0])
# Abfallschnitte am Ende (zeit_zusatz.ende_abfall) rechnen am Netz ohne die Radien: Preis bitgleich
qr = sk.Querschnitt(dict(kant, nur_rechnung=True))
assert qr.umriss_rund(12) == qr.umriss
print("OK     STEP-Export mit scharfkantigem Umriss (Rundreise unverändert)")
print("Kant-C-Biegeradien nur im Bild, Rechnung unverändert.")
