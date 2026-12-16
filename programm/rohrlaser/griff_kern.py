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
from .schneidweg import (AUSKLINKUNG, AUSSCHNITT, BOHRUNG, DURCHBRUCH, FLOWDRILL, GRAVUREN, LANGLOCH, LOCHFELD,
                         RECHTECK, SCHLITZ, SENKUNG, TEXT_GRAVUR, V_AUSSCHNITT, _z)

RASTER_MASS = 0.5           # Maße fangen auf 0,5 mm (Alt = frei, 0,1 mm)
RASTER_DREH = 1.0           # Drehwinkel 1°, Vielfache von 15° fangen auf ±2°
DREH_FANG = 15.0
DREH_ABSTAND = 8.0          # Drehgriff so weit außerhalb der Kontur [mm]
MIN_MASS = 0.5              # kleinstes Maß, das ein Griff setzt [mm]
WURZEL2_1 = math.sqrt(2.0) - 1.0

NAMEN = {"d": "Ø d", "l": "Länge l", "b": "Breite b", "h": "Höhe h", "r": "Eckradius r", "drehung": "Drehwinkel",
         "abstand": "Teilung längs",
         # Stufe 2, Paket S1 (Patrick 16.12.2026): die restlichen Konturarten
         "D": "Senk-Ø D", "reihen": "Reihen quer", "teilung_q": "Teilung quer", "tiefe": "Tiefe t",
         "t": "Tiefe längs", "winkel": "Winkel zur Wand", "beta": "Knickwinkel β", "freistich": "Freistich-Ø",
         "hoehe": "Schrifthöhe h"}
OHNE_DREHGRIFF = (DURCHBRUCH, V_AUSSCHNITT, TEXT_GRAVUR)   # Lage/Winkel kommen aus dem Profil bzw. Feld winkel
BERECHNET = (AUSSCHNITT, DURCHBRUCH, V_AUSSCHNITT)          # Umriss aus dem Profil (v_ergaenzen), Griffe aus den Feldern
MUSTER_RUND = ("Lochkreis", "Spirale")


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


def _griff(e, feld, punkt, richtung, faktor, lo=MIN_MASS, hi=None, **extra):
    """Ein Maßgriff. extra (S1): einheit ("mm", "°", ""), raster (Fangschritt), ganz (ganze Zahl), dazu (weitere
    Felder, die beim Ändern mitgesetzt werden), normal (3D: Zug senkrecht in die Wand, z. B. Tiefe)."""
    g = dict(feld=feld, punkt=_drehen(e, punkt), richtung=_drehen(e, richtung, True), faktor=faktor,
             wert=_z(e.get(feld)), lo=lo, hi=hi, name=NAMEN.get(feld, feld))
    g.update(extra)
    return g


def _ausdehnung(e, vorgabe):
    """Hüllrechteck (x0, x1, q0, q1) des Umrisses einer berechneten Kontur um ihre Lage; ohne Umriss ±vorgabe.
    Der Umriss eines Durchbruchs liegt bei schrägem Gegenrohr nicht mittig um die Lage."""
    try:
        pts = [(float(x), float(q)) for x, q in e.get("umriss") or ()]
    except (TypeError, ValueError):
        pts = []
    if len(pts) < 3:
        return -vorgabe[0], vorgabe[0], -vorgabe[1], vorgabe[1]
    return (min(x for x, _ in pts), max(x for x, _ in pts), min(q for _, q in pts), max(q for _, q in pts))


def griffe(e):
    """Maß-Griffe der Kontur e (Eingabezeile): [dict(feld, punkt (dx, dq) um die Mitte, richtung (Einheit, nach außen
    = größer), faktor (mm Maß je mm Zug), wert, lo, hi, name)]. Drehung: feld 'drehung' (punkt außerhalb, ohne
    richtung); Teilung: feld 'abstand' (punkt bei der zweiten Kontur, längs, ohne quer/Drehung). Leer, wenn die Kontur
    keine Maße per Griff hat (Polygon, Sonderkontur, Gravur, Umriss aus dem STEP). Seit S1 auch Lochfeld (Ø, Reihen,
    Teilung quer), Senk-Ø D, Ausschnitt mit Tiefe, Durchbruch, V-Ausschnitt und Schrifthöhe der Text-Gravur."""
    art = e.get("art")
    if (art in GRAVUREN and (art != TEXT_GRAVUR or e.get("umriss"))) \
            or (len(e.get("umriss") or ()) >= 3 and art not in BERECHNET):
        out = []
    elif art == TEXT_GRAVUR:            # S1: Schrifthöhe am oberen Rand des Hüllrechtecks
        from . import gravur_text
        _, h_ = gravur_text.masse(e.get("text"), _z(e.get("hoehe")))
        w = math.radians(_z(e.get("winkel")))      # mit der Schrift gedreht (wie _text_zeichnen, Codex-Befund PR 941)
        sw_, cw_ = math.sin(w), math.cos(w)
        out = [_griff(e, "hoehe", (h_ / 2 * sw_, h_ / 2 * cw_), (sw_, cw_), 2.0)] if h_ else []
    elif art in (BOHRUNG, SENKUNG, FLOWDRILL):
        r = _z(e.get("d")) / 2
        d_gross = _z(e.get("D")) if art == SENKUNG else 0.0
        out = [_griff(e, "d", (r, 0.0), (1.0, 0.0), 2.0, hi=(d_gross - MIN_MASS) if d_gross > 2 * r else None)] \
            if r else []
        if d_gross > 0:                 # S1: Senk-Ø D auf seinem Kreis unter 45°
            k = math.sqrt(0.5)
            out.append(_griff(e, "D", (d_gross / 2 * k, d_gross / 2 * k), (k, k), 2.0, lo=2 * r + MIN_MASS))
    elif art == LOCHFELD and e.get("muster") not in MUSTER_RUND:
        out = _lochfeld(e)
    elif art == AUSSCHNITT:
        out = _ausschnitt(e)
    elif art == DURCHBRUCH:
        out = _durchbruch(e)
    elif art == V_AUSSCHNITT:
        _, x1, q0, q1 = _ausdehnung(e, (10.0, 10.0))
        out = [_griff(e, "beta", (x1 + 6.0, (q0 + q1) / 2), (1.0, 0.0), 1.0, lo=1.0, hi=179.0, einheit="°", raster=1.0)] \
            if _z(e.get("beta")) else []
        if _z(e.get("freistich")):
            out.append(_griff(e, "freistich", (0.0, -_z(e.get("freistich")) / 2), (0.0, -1.0), 2.0))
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
    if out and art not in sk.DREH_OHNE and art not in OHNE_DREHGRIFF:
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


def _lochfeld(e):
    """S1: Lochfeld (Reihen quer um die Achse, skizze.lochfeld): Ø d am ersten Loch der oberen Reihe (Langloch-Feld:
    Breite am unteren Rand), Teilung quer über der oberen Reihe, Reihen unter der unteren (Zug um eine halbe
    Teilung = eine Reihe mehr). Ohne Teilung quer setzt der erste Zug sie mit (Teilung längs bzw. 2 × Ø)."""
    d_, lang = _z(e.get("d")), _z(e.get("lang"))
    reihen = max(1, int(_z(e.get("reihen")) or 1))
    tq = _z(e.get("teilung_q"))
    oben = (reihen - 1) / 2 * tq
    out = []
    if d_ and lang > d_:
        out.append(_griff(e, "d", (0.0, -oben - d_ / 2), (0.0, -1.0), 2.0, hi=lang))
    elif d_:
        out.append(_griff(e, "d", (-d_ / 2, oben), (-1.0, 0.0), 2.0))
    if reihen > 1 and tq:
        out.append(_griff(e, "teilung_q", (0.0, oben + d_ / 2 + 4.0), (0.0, 1.0), 2.0 / (reihen - 1),
                          lo=max(MIN_MASS, d_)))
    tq_ = tq or _z(e.get("abstand")) or 2 * d_
    if tq_:
        out.append(_griff(e, "reihen", (0.0, -oben - d_ / 2 - (8.0 if lang > d_ else 4.0)), (0.0, -1.0),
                          2.0 / tq_, lo=1, hi=99, einheit="", raster=1.0, ganz=True,
                          dazu=None if tq else {"teilung_q": round(tq_, 3)}))
        out[-1]["wert"] = reihen        # leer = 1 Reihe
    return out


def _ausschnitt(e):
    """S1: Ausschnitt mit Tiefe: Maße der Kontur auf der Fläche wie beim Rechteck (rund: Ø), Tiefe am unteren Rand;
    im 3D zieht die Tiefe senkrecht in die Wand (normal)."""
    from . import ausschnitt
    f = ausschnitt.form(e)
    b_, h_, t_ = _z(e.get("b")), _z(e.get("h")), _z(e.get("tiefe"))
    e0 = dict(e, quer=None)             # Ausschnitt: Kontur nur mit Drehwinkel (ausschnitt.kontur_punkte)
    if f == "Rund":
        e0 = dict(e0, drehung=None)
    out = []
    if f != "Polygon" and b_:
        out.append(_griff(e0, "b", (b_ / 2, 0.0), (1.0, 0.0), 2.0))
        if f != "Rund" and h_:
            out.append(_griff(e0, "h", (0.0, h_ / 2), (0.0, 1.0), 2.0))
    if t_:
        unten = (h_ if f not in ("Rund", "Polygon") else b_) / 2
        out.append(_griff(e0, "tiefe", (0.0, -unten - 6.0), (0.0, -1.0), 1.0, normal=True))
    return out


def _durchbruch(e):
    """S1: Durchbruch für ein Gegenrohr: Ø bzw. Breite quer und Tiefe längs am Rand des berechneten Umrisses (Faktor
    aus Maß und Umriss, der Umriss folgt nach dem Loslassen), Winkel zur Wand rechts daneben (1° je mm)."""
    d_, t_ = _z(e.get("d")), _z(e.get("t"))
    x0, x1, q0, q1 = _ausdehnung(e, ((t_ or d_) / 2, d_ / 2))
    xm, qm = (x0 + x1) / 2, (q0 + q1) / 2
    out = []
    if d_ and q1 > q0:
        out.append(_griff(e, "d", (xm, q1), (0.0, 1.0), 2 * d_ / (q1 - q0)))
    if t_ and x1 > x0:
        out.append(_griff(e, "t", (x1, qm), (1.0, 0.0), 2 * t_ / (x1 - x0)))
    if d_:
        # Winkel mit Vorzeichen wie Dialog Gegenrohr und durchdringung._alpha (−80 … 80°, Codex-Befund PR 941)
        out.append(_griff(e, "winkel", (x1 + 6.0, q0), (1.0, 0.0), 1.0, lo=-80.0, hi=80.0, einheit="°",
                          raster=1.0))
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
    w = fangen(g["wert"] + mm * g["faktor"], g.get("raster", RASTER_MASS), an)
    if g.get("lo") is not None:
        w = max(g["lo"], w)
    if g.get("hi") is not None:
        w = min(g["hi"], w)
    return int(round(w)) if g.get("ganz") else round(w, 3)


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
    neu = {g["feld"]: int(round(wert)) if g.get("ganz") else wert}
    neu.update(g.get("dazu") or {})
    return neu


def text(g, wert):
    """Maß am Mauszeiger beim Ziehen."""
    from .rechnen import zahl
    if g["feld"] == "drehung":
        return f"{g['name']} {zahl(wert, 1)}°"
    if g.get("ganz"):
        return f"{g['name']} {int(round(wert))}"
    einheit = g.get("einheit", "mm")
    return f"{g['name']} {zahl(wert, 1)}{' ' if einheit == 'mm' else ''}{einheit}"


def vorschau(e, g, wert):
    """Kontur e mit dem neuen Wert (zum Zeichnen während des Ziehens). Ein Ausschnitt mit Tiefe zeichnet seine Kontur
    dabei aus den Feldern (der Umriss aus dem Profil folgt nach dem Loslassen)."""
    neu = dict(e)
    if e.get("art") == AUSSCHNITT:
        neu.pop("umriss", None)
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
