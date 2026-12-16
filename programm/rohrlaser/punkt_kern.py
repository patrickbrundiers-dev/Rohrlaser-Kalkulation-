"""Eckpunkte einer Kontur direkt im Bild bearbeiten (Plan „Jede Kontur bearbeitbar“, Paket P2, Patrick 15.12.2026).
Ohne Oberfläche, damit testbar; Abwicklung (skizze_widget) und 3D (editor_griffe) legen die Punkte nur an ihre Stelle.

- Polygon (Maß 1 = Eckpunkte, auch mit Bögen) und Sonderkontur mit Umriss aus dem STEP-Import: jeder Eckpunkt ist
  ein Griff in Kontur-Koordinaten (dx längs, dq quer um die Mitte, wie skizze.umriss_kontur mit quer, Drehung und
  Spiegeln). Ziehen verschiebt einen Punkt, Doppelklick auf eine Kante setzt einen ein (auf einem Bogen genau in
  seiner Mitte, der Bogen bleibt), Löschen nimmt einen weg (mindestens 3 bleiben).
- Geprüft wird wie im Fenster „Eckpunkte bearbeiten“ (pruefen): ungültige Formen (Kanten kreuzen sich, keine
  Fläche, doppelte Punkte) werden nicht übernommen.
- Polygon: die Kontur liegt mit der Mitte ihres Hüllrechtecks an Lage/Seite; ändert sich die Mitte, werden Lage und
  Versatz nachgeführt, damit unveränderte Punkte am Rohr stehen bleiben (ergebnis). Sonderkontur: neuer Umriss,
  Schnittlänge = Umfang, Hüllmaß = größte Ausdehnung; die gemessene STEP-Länge gilt dann nicht mehr. Eine nicht
  bearbeitete Kontur bleibt unberührt (Messung bitgenau).
- frei(): jede Formkontur (Bohrung, Langloch, Rechteck auch mit Eckradius oder Fase, Schlitz) in ein Polygon mit
  denselben Ecken und echten Bögen umwandeln, ohne Formänderung.

Die Funktionen für Eckpunkte (bearbeitbar … ergebnis) standen bis 0.9.732 in eckpunkte_dialog und werden dort weiter
angeboten."""
import math

from . import rechnen, schneidweg as sw, skizze as sk
from .kanten_kontur import selbstschnitt

WURZEL2_1 = math.sqrt(2.0) - 1.0    # Bulge eines Viertelkreises
RASTER = 0.5                        # gezogener Punkt fängt auf 0,5 mm im Eckpunkt-System (Alt = frei, 0,001 mm)
# Schlitz nicht: er ist zum Ende offen (Schnitt 2·l + b), ein Polygon wäre geschlossen
FREI_ARTEN = (sw.BOHRUNG, sw.LANGLOCH, sw.RECHTECK)
_MASSE = ("d", "l", "b", "h", "r", "fase", "gewinde", "D", "senkwinkel")


# ---------------------------------------------------------------------- Eckpunkte (früher eckpunkte_dialog)
def bearbeitbar(e):
    """Hat die Kontur Eckpunkte, die man bearbeiten kann?"""
    try:
        return len(punkte_von(e)) >= 3
    except ValueError:
        return False


def punkte_von(e):
    """Eckpunkte [(x, y, bogen)] der Eingabe (Polygon: Maß 1; Sonderkontur: Umriss, ohne Bögen)."""
    art = e.get("art")
    if art == sw.POLYGON:
        return list(sw.punkte_roh(e.get("punkte")))
    if art == sw.SONDERKONTUR and len(e.get("umriss") or ()) >= 3:
        return [(float(x), float(y), 0.0) for x, y in e["umriss"]]
    return []


def zug(pk):
    """Linienzug mit Bögen als Punkte (wie schneidweg.punkte)."""
    out = []
    for i, (x, y, b) in enumerate(pk):
        out.append((x, y))
        if b:
            q = pk[(i + 1) % len(pk)]
            out += sw.bogen_punkte((x, y), (q[0], q[1]), b)[:-1]
    return out


def text(pk):
    """Eckpunkte als Text für Maß 1: '0,0; 40,0; 40,20,0.4142'."""
    def z(v):
        return rechnen.zahl(round(v, 3), 3).replace(",", ".")
    return "; ".join(f"{z(x)},{z(y)}" + (f",{round(b, 4)}" if b else "") for x, y, b in pk)


def pruefen(pk):
    """Fehlertext oder "" (gültig)."""
    if len(pk) < 3:
        return "Mindestens 3 Eckpunkte."
    for i, (x, y, b) in enumerate(pk):
        if not all(math.isfinite(v) for v in (x, y, b)):
            return f"Punkt {i + 1}: keine gültige Zahl."
    for i in range(len(pk)):
        a, c = pk[i], pk[(i + 1) % len(pk)]
        if math.dist(a[:2], c[:2]) < 0.01:
            return f"Punkt {i + 1} und {(i + 1) % len(pk) + 1} liegen aufeinander."
    z = zug(pk)
    flaeche = abs(sum(z[i][0] * z[(i + 1) % len(z)][1] - z[(i + 1) % len(z)][0] * z[i][1]
                      for i in range(len(z)))) / 2
    if flaeche < 0.01:
        return "Die Kontur hat keine Fläche (alle Punkte auf einer Linie)."
    s = selbstschnitt(z)
    if s is not None:
        return f"Kanten schneiden sich bei x {rechnen.zahl(s[0], 2)}, y {rechnen.zahl(s[1], 2)} – so lässt sich " \
               "die Kontur nicht schneiden."
    return ""


def _mitte(z):
    return ((max(x for x, _ in z) + min(x for x, _ in z)) / 2, (max(y for _, y in z) + min(y for _, y in z)) / 2)


def wie_kontur(e, v):
    """Richtung v (dx, dy) im Eckpunkt-System so gedreht, wie skizze.umriss_kontur die Kontur aufs Rohr legt:
    (längs, quer) [mm]."""
    x, q = v
    if e.get("quer"):
        x, q = -q, x
    w = sw._z(e.get("drehung"))
    if w and e.get("art") not in sk.DREH_OHNE:
        c, s_ = math.cos(math.radians(w)), math.sin(math.radians(w))
        x, q = x * c - q * s_, x * s_ + q * c
    if e.get("spiegeln"):
        q = -q
    return x, q


def zurueck(e, v):
    """Umkehrung von wie_kontur: Richtung (längs, quer) am Rohr -> (dx, dy) im Eckpunkt-System."""
    x, q = v
    if e.get("spiegeln"):
        q = -q
    w = sw._z(e.get("drehung"))
    if w and e.get("art") not in sk.DREH_OHNE:
        c, s_ = math.cos(math.radians(w)), math.sin(math.radians(w))
        x, q = x * c + q * s_, -x * s_ + q * c
    if e.get("quer"):
        x, q = q, -x
    return x, q


def ergebnis(e, pk):
    """(Änderung der Eingabe, Verschiebung längs, Verschiebung quer) [mm] für neue Eckpunkte pk."""
    z = zug(pk)
    if e.get("art") == sw.POLYGON:
        alt = sw.punkte(e.get("punkte"))
        m0, m1 = _mitte(alt), _mitte(z)
        dx, dq = wie_kontur(e, (m1[0] - m0[0], m1[1] - m0[1]))
        return dict(punkte=text(pk)), dx, dq
    umfang = sum(math.dist(z[i], z[(i + 1) % len(z)]) for i in range(len(z)))
    huelle = max(max(x for x, _ in z) - min(x for x, _ in z), max(y for _, y in z) - min(y for _, y in z))
    return dict(umriss=[[round(x, 3), round(y, 3)] for x, y in z], laenge=round(umfang, 2),
                huelle=round(huelle, 2)), 0.0, 0.0


# ---------------------------------------------------------------------- Punkte im Bild (P2)
def im_bild(e):
    """Lassen sich die Eckpunkte dieser Kontur im Bild ziehen? (Polygon, Sonderkontur mit geschlossenem Umriss;
    nicht für eine Kontur, die offen in ein Ende läuft, und nicht für ein Loch eines Lochfelds)."""
    return bearbeitbar(e) and not e.get("muendung") and not (e.get("_dx") or e.get("_dq"))


def _basis(e):
    """Mitte des Hüllrechtecks im Eckpunkt-System (Polygon) bzw. (0, 0) (Sonderkontur: Umriss um die Mitte)."""
    if e.get("art") == sw.POLYGON:
        return _mitte(sw.punkte(e.get("punkte")))
    return 0.0, 0.0


def ecken(e):
    """Eckpunkte in Kontur-Koordinaten [(dx, dq)] (wie skizze.umriss_kontur sie aufs Rohr legt) oder []."""
    if not im_bild(e):
        return []
    pk = punkte_von(e)
    if e.get("art") != sw.POLYGON:
        return [(x, y) for x, y, _ in pk]
    cx, cy = _basis(e)
    return [wie_kontur(e, (x - cx, y - cy)) for x, y, _ in pk]


def _ins_system(e, p):
    """Punkt p (dx, dq) in Kontur-Koordinaten -> (x, y) im Eckpunkt-System der Eingabe e."""
    if e.get("art") != sw.POLYGON:
        return p
    cx, cy = _basis(e)
    x, y = zurueck(e, p)
    return cx + x, cy + y


def bogen_mitte(p, q, bulge):
    """Punkt in der Mitte des Bogens von p nach q (Bulge = Stich / halbe Sehne, Vorzeichen wie bogen_punkte)."""
    c = math.dist(p, q)
    if c < 1e-12:
        return p
    nx, ny = -(q[1] - p[1]) / c, (q[0] - p[0]) / c      # links von p->q
    h = bulge * c / 2
    return (p[0] + q[0]) / 2 - nx * h, (p[1] + q[1]) / 2 - ny * h


def verschoben(e, i, p, an=False):
    """Neue Eckpunkte, wenn Punkt i an die Stelle p (dx, dq) gezogen wird (Bögen an ihm bleiben); an = auf RASTER
    fangen (im Eckpunkt-System, also auf runde Werte der Eingabe)."""
    pk = punkte_von(e)
    x, y = _ins_system(e, p)
    if an:
        x, y = round(x / RASTER) * RASTER, round(y / RASTER) * RASTER
    pk[i] = (round(x, 3), round(y, 3), pk[i][2])
    return pk


def zug_neu(qs, e0, i, p, L, an=False):
    """Punkt i der Kontur e0 (Stand beim Drücken) an die Stelle p (dx, dq um die alte Mitte) gezogen:
    (Änderung samt Lage für _verschoben, Text am Mauszeiger) oder (None, Fehlertext)."""
    pk = verschoben(e0, i, p, an)
    res, f = aenderung(e0, pk)
    if res is None:
        return None, f
    neu, dx, dq = res
    neu.update(lage(qs, e0, dx, dq, L))
    x, y, _ = pk[i]
    return neu, f"Punkt {i + 1}: x {rechnen.zahl(x, 2)} · y {rechnen.zahl(y, 2)} mm"


def eingefuegt(e, i):
    """Neue Eckpunkte mit einem Punkt mitten auf der Kante i (von Punkt i zum nächsten); auf einem Bogen genau in
    seiner Mitte, beide Hälften bleiben Bögen (Bulge tan(atan(b) / 2)). -> (Eckpunkte, Index des neuen Punkts)."""
    pk = punkte_von(e)
    a, c = pk[i], pk[(i + 1) % len(pk)]
    if a[2]:
        m = bogen_mitte(a[:2], c[:2], a[2])
        b = math.tan(math.atan(a[2]) / 2)
        pk[i] = (a[0], a[1], round(b, 6))
        pk.insert(i + 1, (round(m[0], 3), round(m[1], 3), round(b, 6)))
    else:
        pk.insert(i + 1, (round((a[0] + c[0]) / 2, 3), round((a[1] + c[1]) / 2, 3), 0.0))
    return pk, i + 1


def geloescht(e, i):
    """Neue Eckpunkte ohne Punkt i (der Bogen zum nächsten Punkt entfällt mit ihm)."""
    pk = punkte_von(e)
    del pk[i]
    return pk


def kante_bei(e, p, toleranz):
    """Index der Kante (Punkt i zum nächsten) nahe p (dx, dq) in Kontur-Koordinaten, oder None."""
    if not im_bild(e):
        return None
    pk = punkte_von(e)
    q = _ins_system(e, p)
    beste = None
    for i, (x, y, b) in enumerate(pk):
        n = pk[(i + 1) % len(pk)]
        zug_i = [(x, y)] + sw.bogen_punkte((x, y), n[:2], b)
        for a, c in zip(zug_i, zug_i[1:]):
            d = _strecke(q, a, c)
            if d <= toleranz and (beste is None or d < beste[0]):
                beste = (d, i)
    return beste[1] if beste else None


def _strecke(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    lg = dx * dx + dy * dy
    f = 0.0 if lg < 1e-12 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lg))
    return math.hypot(a[0] + f * dx - p[0], a[1] + f * dy - p[1])


def aenderung(e, pk):
    """(Änderung der Eingabe mit Lage, Verschiebung längs, quer) oder (None, Fehlertext). Die Lage (x, Seite, q)
    rechnet der Aufrufer mit seiner Teillänge nach (lage)."""
    f = pruefen(pk)
    if f:
        return None, f
    neu, dx, dq = ergebnis(e, pk)
    if e.get("art") == sw.SONDERKONTUR:
        # die Ränder außen/innen der Messung (3D an/aus) passen nicht mehr zum geänderten Umriss
        neu.update(umriss_innen=None, umriss_step=None, gemessen_step=None)
    return (neu, dx, dq), ""


def lage(qs, e, dx, dq, L):
    """Lage nach einer Verschiebung der Mitte um (dx längs, dq quer) [mm]: {x, seite, q} für _verschoben. Genau
    (q auf 0,001 mm, Winkel auf 0,001°), damit unveränderte Eckpunkte am Rohr stehen bleiben (das Verschieben am
    Pfeil rundet auf 0,1)."""
    from .griff_kern import x_neu
    out = {}
    if abs(dx) > 1e-9 and e.get("x") is not None:
        out.update(x_neu(e, None, sw._z(e.get("x")) + dx, L))
    if abs(dq) <= 1e-9:
        return out
    if qs.r:
        w = (sk.winkel_aus_text(e.get("seite")) or 0.0) + math.degrees(dq / qs.r)
        w = round(w % 360.0, 3) % 360.0
        out.update(seite=w or None, q=None)
        return out
    if not qs.flaechen:
        return out
    s = (sk.s_lage(qs, e) + dq) % qs.umfang
    s0 = 0.0
    for f in qs.flaechen:
        if s < s0 + f.breite or f is qs.flaechen[-1]:
            q = round(min(max(s - s0, 0.0), f.breite) - f.breite / 2, 3)
            out.update(seite=None if f is qs.flaechen[0] else f.name, q=q or None)
            return out
        s0 += f.breite
    return out


def abweichung(neu, alt):
    """Größter Abstand [mm] zwischen zwei geschlossenen Linienzügen [(x, y)] (in beide Richtungen, Punkte gegen
    Kanten): wie weit eine bearbeitete Kontur von ihrem STEP-Original abweicht."""
    if len(neu) < 2 or len(alt) < 2:
        return None

    def weg(pts, zug_):
        kanten = list(zip(zug_, zug_[1:] + zug_[:1]))
        return max(min(_strecke(p, a, b) for a, b in kanten) for p in pts)
    return max(weg(neu, alt), weg(alt, neu))


def abweichung_eingaben(qs, e_neu, e_alt):
    """Größter Abstand [mm] einer bearbeiteten Kontur zu ihrem Original (STEP-Import), beide an ihrer Stelle in der
    Abwicklung (x längs, s am Umfang), oder None (ohne Lage oder Form)."""
    try:
        out, mitten = [], []
        for e in (e_neu, e_alt):
            if e is None or e.get("x") is None:
                return None
            um = sk.umriss_kontur(e) or []
            x0, s0 = sw._z(e.get("x")), sk.s_lage(qs, e)
            if mitten and qs.umfang:        # über die Naht 0/Umfang den kurzen Weg vergleichen (Rundrohr)
                s0 += round((mitten[0] - s0) / qs.umfang) * qs.umfang
            mitten.append(s0)
            out.append([(x0 + dx, s0 + dq) for dx, dq in um])
    except (ValueError, TypeError, ZeroDivisionError, KeyError):
        return None
    return abweichung(*out)


def ursprung_passt(jetzt, alt):
    """Passt die importierte Zeile alt als Vergleich zur Zeile jetzt? Gleiche Art, oder jetzt ein Polygon aus
    „In freie Kontur umwandeln“ einer Formkontur (der STEP-Vergleich bleibt nach der Umwandlung)."""
    if not jetzt or not alt:
        return False
    return alt.get("art") == jetzt.get("art") or (jetzt.get("art") == sw.POLYGON and alt.get("art") in FREI_ARTEN)


# ---------------------------------------------------------------------- In freie Kontur umwandeln (P2)
def frei_moeglich(e, qs=None):
    """Lässt sich die Formkontur ohne Formänderung in ein Polygon umwandeln? Nicht mit gemessenem Umriss, schräg
    (Neigung/3D), als Loch eines Lochfelds, und eine Bohrung nicht am Rundrohr (dort gilt für Bohrungen der Bogen
    innen nach Patrick 23.10./20.11.2026, für Polygone nicht)."""
    art = e.get("art")
    if art not in FREI_ARTEN or e.get("umriss") or e.get("muendung") or e.get("_dx") or e.get("_dq"):
        return False
    if sw._z(e.get("neigung_l")) or sw._z(e.get("neigung_q")) or e.get("d3"):
        return False
    if art == sw.BOHRUNG and qs is not None and qs.r:
        return False
    try:
        return len(_frei_punkte(e)) >= 3
    except (ValueError, TypeError):
        return False


def _frei_punkte(e):
    """Eckpunkte [(x, y, bulge)] gegen den Uhrzeiger um (0, 0) mit derselben Form wie die Formkontur (ohne quer
    und Drehung, die bleiben Eigenschaften der Zeile)."""
    art, z = e.get("art"), sw._z
    if art == sw.BOHRUNG:
        r = z(e.get("d")) / 2
        if r <= 0:
            raise ValueError
        return [(r, 0.0, WURZEL2_1), (0.0, r, WURZEL2_1), (-r, 0.0, WURZEL2_1), (0.0, -r, WURZEL2_1)]
    if art == sw.LANGLOCH:
        lg, b = z(e.get("l")), z(e.get("b"))
        if b <= 0 or lg < b:
            raise ValueError
        m, r = (lg - b) / 2, b / 2
        if m < 1e-6:
            return [(r, 0.0, WURZEL2_1), (0.0, r, WURZEL2_1), (-r, 0.0, WURZEL2_1), (0.0, -r, WURZEL2_1)]
        # Viertelbögen, damit die äußersten Punkte Eckpunkte sind (Hüllrechteck und Mitte genau wie das Langloch)
        return [(-m, -r, 0.0), (m, -r, WURZEL2_1), (m + r, 0.0, WURZEL2_1), (m, r, 0.0), (-m, r, WURZEL2_1),
                (-m - r, 0.0, WURZEL2_1)]
    b, h = (z(e.get("b")), z(e.get("h"))) if art == sw.RECHTECK else (z(e.get("l")), z(e.get("b")))
    if b <= 0 or h <= 0:
        raise ValueError
    r = min(z(e.get("r")), b / 2, h / 2) if art == sw.RECHTECK else 0.0
    f = z(e.get("fase")) if art == sw.RECHTECK else 0.0
    x, y = b / 2, h / 2
    if f > 0:
        f = min(f, x, y)
        return [(-x + f, -y, 0.0), (x - f, -y, 0.0), (x, -y + f, 0.0), (x, y - f, 0.0), (x - f, y, 0.0),
                (-x + f, y, 0.0), (-x, y - f, 0.0), (-x, -y + f, 0.0)]
    if r <= 1e-9:
        return [(-x, -y, 0.0), (x, -y, 0.0), (x, y, 0.0), (-x, y, 0.0)]
    pk = [(-x + r, -y, 0.0), (x - r, -y, WURZEL2_1), (x, -y + r, 0.0), (x, y - r, WURZEL2_1), (x - r, y, 0.0),
          (-x + r, y, WURZEL2_1), (-x, y - r, 0.0), (-x, -y + r, WURZEL2_1)]
    # Seiten der Länge 0 (Radius = halbe Seite): doppelte Punkte zusammenlegen, der Bogen bleibt
    out = []
    for p in pk:
        if out and math.dist(out[-1][:2], p[:2]) < 1e-9:
            out[-1] = (out[-1][0], out[-1][1], p[2])
        else:
            out.append(p)
    if len(out) > 1 and math.dist(out[0][:2], out[-1][:2]) < 1e-9:
        out[0] = (out[0][0], out[0][1], out[-1][2])
        out.pop()
    return out


def frei(e, qs=None):
    """Änderung der Eingabe: Formkontur als Polygon (Art Polygon, Maß 1 = Eckpunkte mit Bögen), Lage, Seite,
    quer, Drehung, Anzahl und Abstand bleiben. None, wenn nicht möglich."""
    if not frei_moeglich(e, qs):
        return None
    neu = {k_: None for k_ in _MASSE if k_ in e}
    neu.update(art=sw.POLYGON, punkte=text(_frei_punkte(e)))
    return neu
