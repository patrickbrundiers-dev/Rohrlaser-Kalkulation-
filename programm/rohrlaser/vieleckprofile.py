"""Vieleckrohr als eigene Profilform (Algorithmus 3.0, Paket Q2, Entscheidung E-4, Patrick 16.12.2026 „Alle
Empfehlungen umsetzen“): regelmäßiges Vieleck mit n geraden, gleich langen Seiten (Sechskant-, Achtkantrohr …).

Maße in den Stammdaten: A = Schlüsselweite SW (Abstand zweier gegenüberliegender Seiten, bei ungeradem n doppelter
Abstand Mitte–Seite), B = Seitenzahl n (3 bis 12), Wandstärke s (Innenkontur um s parallel nach innen).
Profil-ID 'PG6 40x2' = 6 Seiten, SW 40, Wand 2.

Formeln (scharfkantig, exakt): Seite = SW · tan(π/n), Umfang = n · Seite, Fläche = n · tan(π/n) · (a² − (a − s)²)
mit a = SW/2, Hüllkreis = SW / cos(π/n). Hüllrechteck mit einer Seite unten (Skizze, Hüllmaße). Ohne Qt."""
import math
import re
from .zahlen import float_oder_0 as _n

FORM = "Vieleckrohr"
KURZ = "PG"
N_MIN, N_MAX = 3, 12


def seitenzahl(b):
    """Seitenzahl aus Maß B (ganzzahlig 3 bis 12) oder 0."""
    n = _n(b)
    return int(round(n)) if abs(n - round(n)) < 1e-6 and N_MIN <= round(n) <= N_MAX else 0


def gueltig(sw, n):
    return _n(sw) > 0 and seitenzahl(n) > 0


def seite(sw, n):
    """Seitenlänge [mm] außen."""
    n = seitenzahl(n)
    return _n(sw) * math.tan(math.pi / n) if n and _n(sw) > 0 else 0.0


def umfang(sw, n):
    """Außenumfang [mm] (gerader Trennschnitt) oder 0 bei ungültigen Maßen."""
    k = seitenzahl(n)
    return k * seite(sw, k) if k else 0.0


def flaeche(sw, n, wand):
    """Querschnitt [mm²] (außen − innen, Innenkontur um die Wand parallel) oder None bei ungültigen Maßen."""
    sw, s, k = _n(sw), _n(wand), seitenzahl(n)
    if not k or sw <= 0 or s <= 0 or 2 * s >= sw:
        return None
    a = sw / 2
    return k * math.tan(math.pi / k) * (a * a - (a - s) ** 2)


def huellkreis(sw, n):
    """Eckmaß (Durchmesser des Umkreises) [mm] oder None."""
    k = seitenzahl(n)
    return _n(sw) / math.cos(math.pi / k) if k and _n(sw) > 0 else None


def _ecken(sw, n, v0=0.0):
    """Ecken (u, v) außen, eine Seite unten waagrecht, Mitte des Umkreises bei (0, v0) – für gerades n liegt die
    Mitte des Hüllrechtecks dort."""
    k = seitenzahl(n)
    r = huellkreis(sw, k) / 2
    w0 = -math.pi / 2 - math.pi / k          # erste Ecke links unten
    return [(r * math.cos(w0 + 2 * math.pi * i / k), v0 + r * math.sin(w0 + 2 * math.pi * i / k)) for i in range(k)]


def huelle(sw, n):
    """(Breite, Höhe) des Hüllrechtecks [mm] mit einer Seite unten waagrecht, oder (0, 0)."""
    if not gueltig(sw, n):
        return 0.0, 0.0
    p = _ecken(sw, n)
    us, vs = [x for x, _ in p], [y for _, y in p]
    return max(us) - min(us), max(vs) - min(vs)


def umriss(sw, n, wand):
    """[außen, innen] als Polygone für Bilder, Mitte des Hüllrechtecks bei (0, 0); [] bei ungültigen Maßen."""
    if not gueltig(sw, n):
        return []
    p = _ecken(sw, n)
    vs = [y for _, y in p]
    v0 = -(max(vs) + min(vs)) / 2
    out = [[(u, v + v0) for u, v in p]]
    s = _n(wand)
    if 0 < 2 * s < _n(sw):
        out.append([(u, v + v0) for u, v in _ecken(_n(sw) - 2 * s, n)])
    return out


def profil_id(sw, n, wand):
    f = lambda x: (f"{x:.2f}".rstrip("0").rstrip(".")).replace(".", ",")
    return f"{KURZ}{seitenzahl(n)} {f(_n(sw))}x{f(_n(wand))}"


_NAME = re.compile(r"^\s*PG\s*(\d{1,2})\s+([0-9]+(?:[.,][0-9]+)?)\s*[xX]\s*([0-9]+(?:[.,][0-9]+)?)\s*$", re.I)


def aus_name(pid):
    """'PG6 40x2' -> dict(form, a=SW, b=n, wand) oder None."""
    m = _NAME.match(str(pid or ""))
    if not m:
        return None
    n, sw, s = int(m.group(1)), float(m.group(2).replace(",", ".")), float(m.group(3).replace(",", "."))
    if not gueltig(sw, n) or s <= 0 or 2 * s >= sw:
        return None
    return dict(form=FORM, a=sw, b=n, wand=s)


def aus_messung(m):
    """(SW, n) einer STEP-Messung mit Profilform Vieleckrohr (aus dem Profil-Vorschlag 'PG6 40x2') oder None.
    Die Messung führt in abm_a/abm_b weiter das Hüllrechteck wie gemessen (Konturlage wie bisher)."""
    if (m or {}).get("profilform") != FORM:
        return None
    p = aus_name(m.get("profil_id_vorschlag"))
    return (p["a"], p["b"]) if p else None
