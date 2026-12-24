"""Bezugsmaße und Fangpunkte der gewählten Kontur (Stufe 2, Paket S4 des Plans „Jede Kontur bearbeitbar“,
Patrick 16.12.2026) – ohne Oberfläche, gemeinsam für Abwicklung (Rohr, Blech) und 3D.

Rohr: Maßkette längs ab Ende A, bis Ende B, zur Teilmitte und zur nächsten Kontur derselben Seite; quer (eckige und
offene Profile) ab den beiden Kanten der Fläche bis zur Mitte der Kontur (scharfkantig wie die Spalte „quer“).
Blech: Abstand der Mitte zum linken, rechten, unteren und oberen Rand des Zuschnitts, zur Mitte und zum Nachbarn.
Jedes Maß lässt sich setzen (setzen_rohr / setzen_blech): die Kontur rückt so, dass das Maß den neuen Wert hat.

Fangpunkte beim Verschieben: Teilmitte, Lage (x bzw. y) der übrigen Konturen und die Mitte der Fläche (q = 0);
fangen() gibt den gefangenen Wert und das Ziel (für die Hilfslinie) zurück. Rechnung und Preise sieht das nicht.
"""
from . import skizze as sk
from .schneidweg import _z

FANG_MM = 1.5           # so nah [mm] fängt ein Fangpunkt (die Oberfläche rechnet aus Bildpunkten in mm um)


def _flaeche_s(qs, seite):
    """(s0, breite, Fläche) der Fläche seite in der scharfkantigen Abwicklung oder None."""
    f = qs.flaeche(seite)
    s0 = 0.0
    for g in qs.flaechen:
        if g is f:
            return s0, g.breite, g
        s0 += g.breite
    return None


def kette_rohr(qs, lagen, zeile, L):
    """Maße der ersten Kontur der Zeile zeile: [dict(art, achse, von, bis, wert, bezug, s|x)].
    achse 'x': Strecke längs von..bis auf Höhe s; achse 's': Strecke am Umfang von..bis bei x."""
    d0 = next((d for d in lagen if d["zeile"] == zeile), None)
    if d0 is None:
        return []
    e0 = d0["eingabe"]
    x, s = d0["x"], sk.s_lage(qs, e0)
    out = [dict(art="a", achse="x", von=0.0, bis=x, wert=x, s=s, bezug=0.0),
           dict(art="b", achse="x", von=x, bis=L, wert=L - x, s=s, bezug=L)]
    nachbar = None
    for o in lagen:
        if o["zeile"] == zeile or o["eingabe"].get("seite") != e0.get("seite") or abs(o["x"] - x) < 1e-6:
            continue
        if nachbar is None or abs(o["x"] - x) < abs(nachbar["x"] - x):
            nachbar = o
    if nachbar is not None:
        out.append(dict(art="nachbar", achse="x", von=min(x, nachbar["x"]), bis=max(x, nachbar["x"]),
                        wert=abs(nachbar["x"] - x), s=s, bezug=nachbar["x"], zeile_bezug=nachbar["zeile"]))
    if abs(x - L / 2) > 0.05 and not (nachbar is not None and abs(nachbar["x"] - L / 2) <= 0.05):
        out.append(dict(art="mitte", achse="x", von=min(x, L / 2), bis=max(x, L / 2), wert=abs(x - L / 2), s=s,
                        bezug=L / 2))
    if not qs.r:
        fs = _flaeche_s(qs, e0.get("seite"))
        if fs is not None:
            s0, br, _ = fs
            out.append(dict(art="kante_1", achse="s", von=s0, bis=s, wert=s - s0, x=x, bezug=s0))
            out.append(dict(art="kante_2", achse="s", von=s, bis=s0 + br, wert=s0 + br - s, x=x, bezug=s0 + br))
    return out


def setzen_rohr(qs, e, lage, mass, wert, L):
    """Änderung der Eingabezeile e, damit das Maß mass (aus kette_rohr) den Wert wert hat, oder None."""
    from .griff_kern import x_neu
    if wert is None:
        return None
    wert = float(wert)
    if mass["achse"] == "x":
        x = lage["x"]
        if mass["art"] == "a":
            neu = wert
        elif mass["art"] == "b":
            neu = L - wert
        else:
            b = mass["bezug"]
            neu = b + wert if x >= b else b - wert
        return x_neu(e, lage, neu, L)
    fs = _flaeche_s(qs, e.get("seite"))
    if fs is None:
        return None
    _, br, f = fs
    wert = min(max(wert, 0.0), br)
    q = round(wert - br / 2 if mass["art"] == "kante_1" else br / 2 - wert, 3)
    erste = qs.seiten()[0] if qs.seiten() else None
    return dict(seite=None if f.name == erste else f.name, q=q or None)


def _rahmen_blech(zs):
    pk = (zs or {}).get("punkte")
    if pk:
        xs, ys = [float(p[0]) for p in pk], [float(p[1]) for p in pk]
        return min(xs), min(ys), max(xs), max(ys)
    return 0.0, 0.0, float((zs or {}).get("laenge") or 0.0), float((zs or {}).get("breite") or 0.0)


def kette_blech(e, zs, zeile):
    """Maße der Kontur zeile im Zuschnitt: Ränder links/rechts (achse 'x') und unten/oben (achse 'y'), Mitte und
    Nachbar (gleiche Höhe bzw. Spalte). Punkte im System der Eingaben."""
    from . import blech_zeichnen as bz
    mitten = {i: (cx, cy) for i, cx, cy in bz.kontur_mitten(e, zs)}
    if zeile not in mitten:
        return []
    x, y = mitten[zeile]
    x0, y0, x1, y1 = _rahmen_blech(zs)
    out = [dict(art="links", achse="x", von=x0, bis=x, wert=x - x0, y=y, bezug=x0),
           dict(art="rechts", achse="x", von=x, bis=x1, wert=x1 - x, y=y, bezug=x1),
           dict(art="unten", achse="y", von=y0, bis=y, wert=y - y0, x=x, bezug=y0),
           dict(art="oben", achse="y", von=y, bis=y1, wert=y1 - y, x=x, bezug=y1)]
    nach = None
    for i, (cx, cy) in mitten.items():
        if i == zeile:
            continue
        d = abs(cx - x) + abs(cy - y)
        if nach is None or d < nach[0]:
            nach = (d, i, cx, cy)
    if nach is not None:
        _, i, cx, cy = nach
        if abs(cx - x) >= abs(cy - y) and abs(cx - x) > 1e-6:
            out.append(dict(art="nachbar", achse="x", von=min(x, cx), bis=max(x, cx), wert=abs(cx - x), y=y,
                            bezug=cx, zeile_bezug=i))
        elif abs(cy - y) > 1e-6:
            out.append(dict(art="nachbar", achse="y", von=min(y, cy), bis=max(y, cy), wert=abs(cy - y), x=x,
                            bezug=cy, zeile_bezug=i))
    return out


def setzen_blech(e, zs, zeile, mass, wert):
    """Änderung (x, y) der Kontur zeile, damit das Maß mass den Wert wert hat, oder None."""
    from . import blech_zeichnen as bz
    if wert is None:
        return None
    wert = float(wert)
    mitten = {i: (cx, cy) for i, cx, cy in bz.kontur_mitten(e, zs)}
    if zeile not in mitten:
        return None
    x, y = mitten[zeile]
    x0, y0, x1, y1 = _rahmen_blech(zs)
    if mass["art"] == "links":
        x = x0 + wert
    elif mass["art"] == "rechts":
        x = x1 - wert
    elif mass["art"] == "unten":
        y = y0 + wert
    elif mass["art"] == "oben":
        y = y1 - wert
    else:
        b = mass["bezug"]
        if mass["achse"] == "x":
            x = b + wert if x >= b else b - wert
        else:
            y = b + wert if y >= b else b - wert
    return dict(x=round(x, 3), y=round(y, 3))


def fangen(wert, ziele, tol=FANG_MM):
    """(Wert, Ziel): wert auf das nächste Ziel innerhalb tol gezogen, sonst (wert, None)."""
    best = None
    for z in ziele:
        d = abs(wert - z)
        if d <= tol and (best is None or d < best[0]):
            best = (d, z)
    return (best[1], best[1]) if best else (wert, None)


def ziele_rohr_x(lagen, zeile, L):
    """Fangziele längs: Teilmitte und Lage der übrigen Konturen."""
    return [L / 2] + sorted({round(d["x"], 3) for d in lagen if d["zeile"] != zeile})


def ziele_rohr_q(lagen, zeile, seite):
    """Fangziele quer auf der Fläche seite: Mitte (q = 0) und q der übrigen Konturen derselben Fläche."""
    return [0.0] + sorted({round(_z(d["eingabe"].get("q")), 3) for d in lagen
                           if d["zeile"] != zeile and d["eingabe"].get("seite") == seite})


def text(mass):
    """Kurzer Name des Maßes für Tooltip und Eingabefeld."""
    return {"a": "ab Ende A", "b": "bis Ende B", "mitte": "zur Teilmitte", "nachbar": "zur Nachbarkontur",
            "kante_1": "ab Kante (Anfang der Fläche)", "kante_2": "bis Kante (Ende der Fläche)",
            "links": "ab linkem Rand", "rechts": "bis rechtem Rand", "unten": "ab unterem Rand",
            "oben": "bis oberem Rand"}.get(mass["art"], mass["art"])
