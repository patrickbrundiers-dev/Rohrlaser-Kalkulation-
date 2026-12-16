"""Gemeinsamer Griff-Kern für Abwicklung (2D) und 3D-Ansicht (Plan „Jede Kontur bearbeitbar“, Paket P1,
Patrick 15.12.2026). Ohne Oberfläche, damit testbar.

Die gewählte Kontur bekommt außer dem Verschieben (Lage längs und am Umfang, wie bisher) Griffe für ihre Maße:
Ø d (Bohrung, Senkung, Flowdrill), Länge l und Breite b (Langloch), Breite b, Höhe h und Eckradius r (Rechteck),
Breite b und Eckradius r (Ausklinkung), Breite b (Schlitz), den Drehwinkel (alle drehbaren Arten) und die Teilung
längs (mehrere Konturen mit Abstand). Jeder Griff liegt in Kontur-Koordinaten (dx längs, dq quer um die Mitte, wie
skizze.umriss_kontur, mit quer und Drehung), Abwicklung und 3D legen ihn nur an ihre Stelle. Gerechnet wird nichts
Neues: ein Griff ändert genau ein Eingabefeld der Konturzeile; die Rechnung bleibt schneidweg.py.

Schlitz und Ausklinkung hängen am Ende: ihre Länge l bleibt ein Feld (Eigenschaften, Tabelle), damit ein Zug am Griff
nicht die Lage am Ende verschiebt.
"""
import math

from . import skizze as sk
from .schneidweg import AUSKLINKUNG, BOHRUNG, FLOWDRILL, GRAVUREN, LANGLOCH, RECHTECK, SCHLITZ, SENKUNG, _z

RASTER_MASS = 0.5           # Maße fangen auf 0,5 mm (Alt = frei, 0,1 mm)
RASTER_DREH = 1.0           # Drehwinkel 1°, Vielfache von 15° fangen auf ±2°
DREH_FANG = 15.0
DREH_ABSTAND = 8.0          # Drehgriff so weit außerhalb der Kontur [mm]
MIN_MASS = 0.5              # kleinstes Maß, das ein Griff setzt [mm]
WURZEL2_1 = math.sqrt(2.0) - 1.0

NAMEN = {"d": "Ø d", "l": "Länge l", "b": "Breite b", "h": "Höhe h", "r": "Eckradius r", "drehung": "Drehwinkel",
         "abstand": "Teilung längs"}


def _drehen(e, p, vektor=False):
    """Punkt bzw. Richtung (dx, dq) der Kontur wie skizze.umriss_kontur: quer dreht um 90°, dann der Drehwinkel."""
    x, q = p
    if e.get("quer"):
        x, q = -q, x
    w = _z(e.get("drehung"))
    if w and e.get("art") not in sk.DREH_OHNE:
        c, s_ = math.cos(math.radians(w)), math.sin(math.radians(w))
        x, q = x * c - q * s_, x * s_ + q * c
    return (x, q)


def _griff(e, feld, punkt, richtung, faktor, lo=MIN_MASS, hi=None):
    return dict(feld=feld, punkt=_drehen(e, punkt), richtung=_drehen(e, richtung, True), faktor=faktor,
                wert=_z(e.get(feld)), lo=lo, hi=hi, name=NAMEN.get(feld, feld))


def griffe(e):
    """Maß-Griffe der Kontur e (Eingabezeile): [dict(feld, punkt (dx, dq) um die Mitte, richtung (Einheit, nach außen
    = größer), faktor (mm Maß je mm Zug), wert, lo, hi, name)]. Drehung: feld 'drehung' (punkt außerhalb, ohne
    richtung); Teilung: feld 'abstand' (punkt bei der zweiten Kontur, längs, ohne quer/Drehung). Leer, wenn die Kontur
    keine Maße per Griff hat (Polygon, Sonderkontur, Gravur, Umriss aus dem STEP)."""
    art = e.get("art")
    if art in GRAVUREN or len(e.get("umriss") or ()) >= 3:
        out = []
    elif art in (BOHRUNG, SENKUNG, FLOWDRILL):
        r = _z(e.get("d")) / 2
        out = [_griff(e, "d", (r, 0.0), (1.0, 0.0), 2.0)] if r else []
    elif art == LANGLOCH:
        l_, b_ = _z(e.get("l")), _z(e.get("b"))
        out = [_griff(e, "l", (l_ / 2, 0.0), (1.0, 0.0), 2.0, lo=max(MIN_MASS, b_)),
               _griff(e, "b", (0.0, b_ / 2), (0.0, 1.0), 2.0, hi=l_ or None)] if l_ and b_ else []
    elif art == RECHTECK:
        b_, h_, r_ = _z(e.get("b")), _z(e.get("h")), _z(e.get("r"))
        out = [_griff(e, "b", (b_ / 2, 0.0), (1.0, 0.0), 2.0, lo=max(MIN_MASS, 2 * r_)),
               _griff(e, "h", (0.0, h_ / 2), (0.0, 1.0), 2.0, lo=max(MIN_MASS, 2 * r_))] if b_ and h_ else []
        if b_ and h_ and not _z(e.get("fase")):
            out.append(_eck_griff(e, b_, h_, r_))
    elif art in (SCHLITZ, AUSKLINKUNG):
        l_, b_ = _z(e.get("l")), _z(e.get("b"))
        out = [_griff(e, "b", (0.0, b_ / 2), (0.0, 1.0), 2.0)] if l_ and b_ else []
        if art == AUSKLINKUNG and l_ and b_ and not _z(e.get("fase")):
            out.append(_eck_griff(e, l_, b_, _z(e.get("r"))))
    else:
        out = []
    if out and art not in sk.DREH_OHNE:
        aussen = max(math.hypot(*g["punkt"]) for g in out) + DREH_ABSTAND
        w = math.radians(_z(e.get("drehung")) + (90.0 if e.get("quer") else 0.0))
        out.append(dict(feld="drehung", punkt=(aussen * math.cos(w), aussen * math.sin(w)), richtung=None,
                        faktor=1.0, wert=_z(e.get("drehung")), lo=None, hi=None, name=NAMEN["drehung"],
                        abstand=aussen))
    n = int(_z(e.get("anzahl")) or 1)
    ab = _z(e.get("abstand"))
    if n > 1 and ab and e.get("x") is not None:
        out.append(dict(feld="abstand", punkt=(ab, 0.0), richtung=(1.0, 0.0), faktor=1.0, wert=ab, lo=MIN_MASS,
                        hi=None, name=NAMEN["abstand"], laengs=True))
    return out


def _eck_griff(e, b_, h_, r_):
    """Eckradius: Griff auf dem Bogen der Ecke oben rechts (bzw. an der scharfen Ecke); nach innen ziehen = größer.
    Der Bogenpunkt wandert je mm Radius um (√2 − 1) mm zur Mitte hin."""
    ex, eq = b_ / 2 - r_ * (1 - math.sqrt(0.5)), h_ / 2 - r_ * (1 - math.sqrt(0.5))
    k = math.sqrt(0.5)
    return _griff(e, "r", (ex, eq), (-k, -k), 1.0 / WURZEL2_1, lo=0.0, hi=min(b_, h_) / 2)


def fangen(wert, raster=RASTER_MASS, an=True):
    if not an or not raster:
        return round(wert, 1)
    return round(round(wert / raster) * raster, 3)


def wert_neu(g, mm, an=True):
    """Neuer Wert des Felds nach mm Zug entlang der Griffrichtung (nach außen positiv); gefangen und begrenzt."""
    w = fangen(g["wert"] + mm * g["faktor"], RASTER_MASS, an)
    if g.get("lo") is not None:
        w = max(g["lo"], w)
    if g.get("hi") is not None:
        w = min(g["hi"], w)
    return round(w, 3)


def drehung_neu(e, p, an=True):
    """Drehwinkel aus der Lage (dx, dq) des Mauszeigers um die Mitte (wie skizze.umriss_kontur: + = von x nach q);
    quer zählt 90° mit. 1°-Schritte, Vielfache von 15° fangen auf ±2°; 0 … 360°."""
    w = math.degrees(math.atan2(p[1], p[0])) - (90.0 if e.get("quer") else 0.0)
    w %= 360.0
    if an:
        m = round(w / DREH_FANG) * DREH_FANG
        w = m if abs(w - m) <= 2.0 else round(w / RASTER_DREH) * RASTER_DREH
    else:
        w = round(w, 1)
    return round(w % 360.0, 3)


def aenderung(g, wert):
    """dict für die Konturzeile (SchneidwegDialog._verschoben): {feld: wert}; Drehung 0 = ohne Drehung (None)."""
    if g["feld"] == "drehung":
        return {"drehung": wert if wert else None}
    return {g["feld"]: wert}


def text(g, wert):
    """Maß am Mauszeiger beim Ziehen."""
    from .rechnen import zahl
    if g["feld"] == "drehung":
        return f"{g['name']} {zahl(wert, 1)}°"
    return f"{g['name']} {zahl(wert, 1)} mm"


def vorschau(e, g, wert):
    """Kontur e mit dem neuen Wert (zum Zeichnen während des Ziehens)."""
    neu = dict(e)
    for k_, v in aenderung(g, wert).items():
        if v is None:
            neu.pop(k_, None)
        else:
            neu[k_] = v
    return neu


def x_neu(e, lage, x, L):
    """Neue Lage der ersten Kontur einer Zeile; eine gleichmäßig verteilte Reihe wird zum Muster mit gleichem Abstand
    (wie beim Ziehen in der Skizze)."""
    n = int(_z(e.get("anzahl")) or 1)
    x = round(max(0.0, min(L, x)), 3)
    if e.get("x") is not None or n == 1 or _z(e.get("abstand")):
        return dict(x=x)
    return dict(x=x, abstand=round(L / (n + 1), 1))
