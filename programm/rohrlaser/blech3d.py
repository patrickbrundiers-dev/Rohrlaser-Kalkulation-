"""3D-Ansicht des Blech-Editors: das Teil aus den Eingaben des Editors gefaltet (Patrick 23.10.2026).

Kein CAD, nur zur Anschauung: Die Abwicklung (Außenkontur des Zuschnitts) wird in Dreiecke zerlegt und an jeder
Biegung um ihre Biegelinie geklappt, im Bereich der Biegung als Bogen (Bogenlänge ba, Radius ba / φ). Oben und
unten je eine Haut im Abstand der Blechdicke, dazu die Seitenflächen am Rand. Geschlossene Innenkonturen (Bohrung,
Senkung, Langloch, Rechteck, Polygon) sind aus dem Material geschnitten, mit Lochwand durch die Dicke (Patrick
26.10.2026: „Konturen nicht in 3D im Material sichtbar, nur 2D-Linien“); Gravuren, offene Linien und Konturen, die
nicht ganz im Blech liegen oder sich überschneiden, bleiben Linien. Konturen und Biegelinien sind dazu Linien auf der
Haut (Farben wie im Editor und in der 3D-Ansicht des STEP-Imports).

Biegungen: Kantteil aus den Schenkeln (blech.biegungen, parallel zur Kantlänge), mehrachsig gekantete Zuschnitte
aus den Biegelinien der STEP-Messung (eingaben['biegelinien']). Die Grundfläche ist die Seite mit dem Schwerpunkt
der Abwicklung (Kantteil: Schenkel 1). + Biegewinkel = nach oben (zum Betrachter der Abwicklung).

Ergebnis: Netz wie ansicht3d ({p, t, l, ln}); ln = Normale je Linienzug, damit Linien auf der Rückseite verdeckt
sind."""
import bisect
import math

from . import blech, schneidweg as sw

_z = sw._z
BOGEN_SCHRITT = 15.0        # Grad je Teilstück eines Biegebogens
FREI_FAKTOR = 2.0           # Freischnitt am Ende einer Biegelinie (mehrachsig): bis 2 × Bogenlänge + Dicke weiter
SPALTEN = 8                 # gelochte Haut: so viele senkrechte Teilungen über die Länge (höchstens alle 30 mm)


def _flaeche2(pk):
    return sum(pk[i][0] * pk[(i + 1) % len(pk)][1] - pk[(i + 1) % len(pk)][0] * pk[i][1] for i in range(len(pk)))


def _ohrschnitt(pk):
    """Einfaches Polygon (gegen den Uhrzeigersinn) in Dreiecke [(a, b, c)] zerlegen (Ohrenschneiden)."""
    idx = list(range(len(pk)))
    out, schutz = [], 0
    while len(idx) > 3 and schutz < 10 * len(pk) ** 2:
        schutz += 1
        n = len(idx)
        for k in range(n):
            i, j, m = idx[k - 1], idx[k], idx[(k + 1) % n]
            a, b, c = pk[i], pk[j], pk[m]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= 1e-9:
                continue                        # nicht konvex
            if any(_im_dreieck(pk[q], a, b, c) for q in idx if q not in (i, j, m)):
                continue
            out.append((a, b, c))
            del idx[k]
            break
        else:
            break                               # kein Ohr gefunden (Polygon schneidet sich): Rest als Fächer
    out += [(pk[idx[0]], pk[idx[q]], pk[idx[q + 1]]) for q in range(1, len(idx) - 1)]
    return out


def _im_polygon(p, pk):
    """Punkt p strikt im Polygon pk (gerade/ungerade)."""
    x, y, drin = p[0], p[1], False
    for i in range(len(pk)):
        (x1, y1), (x2, y2) = pk[i - 1], pk[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            drin = not drin
    return drin


def _strecken_schneiden(a, b, c, d):
    def s(u, v, w):
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])
    return s(a, b, c) * s(a, b, d) < 0 and s(c, d, a) * s(c, d, b) < 0


def loecher(kontur, zuege):
    """Innenkonturen, die aus dem Material geschnitten werden: geschlossene Züge [(x, y)] ganz im Blech, ohne
    Überschneidung mit dem Rand oder einem früheren Loch; gegen den Uhrzeigersinn, ohne doppelten Endpunkt."""
    out, huellen = [], []
    for zug in zuege:
        pk = [tuple(q) for q in zug]
        if len(pk) > 1 and math.dist(pk[0], pk[-1]) < 1e-9:
            pk = pk[:-1]
        if len(pk) < 3 or abs(_flaeche2(pk)) < 1e-6:
            continue
        if _flaeche2(pk) < 0:
            pk.reverse()
        h = (min(x for x, _ in pk), min(y for _, y in pk), max(x for x, _ in pk), max(y for _, y in pk))
        if not all(_im_polygon(q, kontur) for q in pk) or any(_im_polygon(q, pk) for q in kontur) or \
                any(_strecken_schneiden(pk[i - 1], pk[i], kontur[j - 1], kontur[j])
                    for i in range(len(pk)) for j in range(len(kontur))
                    if min(kontur[j - 1][0], kontur[j][0]) <= h[2] and max(kontur[j - 1][0], kontur[j][0]) >= h[0]):
            continue
        frei = True
        for hg, ag in zip(huellen, out):
            if hg[0] > h[2] or hg[2] < h[0] or hg[1] > h[3] or hg[3] < h[1]:
                continue
            if _im_polygon(pk[0], ag) or _im_polygon(ag[0], pk) or any(
                    _strecken_schneiden(pk[i - 1], pk[i], ag[j - 1], ag[j]) for i in range(len(pk))
                    for j in range(len(ag))):
                frei = False
                break
        if frei:
            out.append(pk)
            huellen.append(h)
    return out


def spalten_fuer(kontur):
    """Senkrechte Teilungen für _gelocht: lange, dünne Streifen in Stücke (die Software-Darstellung sortiert nach
    Dreiecksmitten und zeigt lange Splitter falsch)."""
    x0, x1 = min(x for x, _ in kontur), max(x for x, _ in kontur)
    schritt = max(30.0, (x1 - x0) / SPALTEN)
    return [x0 + schritt * k for k in range(1, int((x1 - x0) / schritt) + 1) if x0 + schritt * k < x1 - 1e-6]


def _bei_x(poly, x):
    """Konvexes Polygon an der Senkrechten x teilen; Ecken auf der Linie gehören zu beiden Teilen."""
    links, rechts = [], []
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        if a[0] <= x + 1e-9:
            links.append(a)
        if a[0] >= x - 1e-9:
            rechts.append(a)
        if (a[0] < x - 1e-9 < x + 1e-9 < b[0]) or (b[0] < x - 1e-9 < x + 1e-9 < a[0]):
            q = (x, a[1] + (x - a[0]) * (b[1] - a[1]) / (b[0] - a[0]))
            links.append(q)
            rechts.append(q)
    return [q for q in (links, rechts) if len(q) >= 3 and abs(_flaeche2(q)) > 1e-9]


def _gelocht(kontur, loch, spalten=()):
    """Fläche der Außenkontur ohne die Löcher als konvexe Stücke [(x, y)]: waagerechte Streifen zwischen allen
    Eckhöhen, im Streifen die Trapeze zwischen den Kanten (gerade/ungerade), senkrecht an spalten geteilt. Jedes
    Stück bekommt die Schnittpunkte der Nachbarstreifen auf seiner Ober- und Unterkante (keine T-Stöße, sonst feine
    Risse im Bild)."""
    kanten = []
    for pk in [kontur] + loch:
        for i in range(len(pk)):
            a, b = pk[i - 1], pk[i]
            if abs(a[1] - b[1]) > 1e-12:
                kanten.append((a, b) if a[1] < b[1] else (b, a))
    hoehen = sorted({q[1] for pk in [kontur] + loch for q in pk})
    kanten.sort(key=lambda k: k[0][1])

    def x_bei(k, y):
        (x1, y1), (x2, y2) = k
        return x1 + (y - y1) * (x2 - x1) / (y2 - y1)
    streifen, naechst, aktiv = [], 0, []
    for ya, yb in zip(hoehen, hoehen[1:]):
        if yb - ya < 1e-9:
            continue
        ym = (ya + yb) / 2
        while naechst < len(kanten) and kanten[naechst][0][1] <= ym:
            aktiv.append(kanten[naechst])
            naechst += 1
        aktiv = [k for k in aktiv if k[1][1] > ym]
        reihe = sorted(aktiv, key=lambda k: x_bei(k, ym))
        streifen.append((ya, yb, [(reihe[i], reihe[i + 1]) for i in range(0, len(reihe) - 1, 2)]))
    punkte_auf = {}                 # Höhe -> alle Schnittpunkte der Streifen darüber und darunter
    for ya, yb, paare in streifen:
        for kl, kr in paare:
            for y in (ya, yb):
                xl, xr = x_bei(kl, y), x_bei(kr, y)
                punkte_auf.setdefault(y, set()).update([xl, xr] + [x for x in spalten if xl < x < xr])
    sortiert = {y: sorted(v) for y, v in punkte_auf.items()}
    out = []
    for ya, yb, paare in streifen:
        for kl, kr in paare:
            la, ra, lb, rb = x_bei(kl, ya), x_bei(kr, ya), x_bei(kl, yb), x_bei(kr, yb)
            unten = [x for x in sortiert[ya] if la + 1e-7 < x < ra - 1e-7]
            oben = [x for x in sortiert[yb] if lb + 1e-7 < x < rb - 1e-7][::-1]
            pk = [(la, ya)] + [(x, ya) for x in unten] + [(ra, ya), (rb, yb)] + [(x, yb) for x in oben] + [(lb, yb)]
            rein = [q for i, q in enumerate(pk) if math.dist(q, pk[i - 1]) > 1e-9]
            if len(rein) < 3 or abs(_flaeche2(rein)) <= 1e-9:
                continue
            stuecke = [rein]
            for x in spalten:
                if la + 1e-7 < x < ra - 1e-7 or lb + 1e-7 < x < rb - 1e-7:
                    stuecke = [q for st in stuecke for q in _bei_x(st, x)]
            for st in stuecke:
                n = len(st)
                if all((st[i][0] - st[i - 1][0]) * (st[(i + 1) % n][1] - st[i][1]) -
                       (st[i][1] - st[i - 1][1]) * (st[(i + 1) % n][0] - st[i][0]) > 1e-9 for i in range(n)):
                    out.append(st)          # echte Ecken: Fächer ab der ersten (wie die Teile ohne Löcher)
                    continue
                m = (sum(q[0] for q in st) / len(st), sum(q[1] for q in st) / len(st))
                out += [[m, q, st[(i + 1) % len(st)]] for i, q in enumerate(st)]     # Fächer ab der Mitte
    return out


def _im_dreieck(p, a, b, c):
    def s(u, v, w):
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])
    return s(a, b, p) > 1e-9 and s(b, c, p) > 1e-9 and s(c, a, p) > 1e-9


def _teilen(poly, o, n, w, gueltig=False):
    """Konvexes Polygon an der Geraden dot(p − o, n) = w teilen: [Teile]. gueltig: poly hat schon ≥ 3 Ecken und
    Fläche > 0 (Ergebnis eines früheren _teilen) – liegt es ganz auf einer Seite, kommt es unverändert zurück
    (Schnellimport 24.11.2026: gleiche Rechnung, gleiche Zahlen, nur ohne die Fläche jedes Mal neu zu rechnen)."""
    if gueltig:
        d = [(a[0] - o[0]) * n[0] + (a[1] - o[1]) * n[1] - w for a in poly]
        if all(x < -1e-9 for x in d) or all(x > 1e-9 for x in d):
            return [list(poly)]
    vor, nach = [], []
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        da = (a[0] - o[0]) * n[0] + (a[1] - o[1]) * n[1] - w
        db = (b[0] - o[0]) * n[0] + (b[1] - o[1]) * n[1] - w
        if abs(da) <= 1e-9:     # Ecke genau auf der Geraden (Freischnitt endet an der Biegelinie): gehört zu beiden
            vor.append(a)       # Teilen (12.11.2026: sonst fehlte dem Teil dahinter die Ecke, Fläche ging verloren)
            nach.append(a)
            continue
        (vor if da < 0 else nach).append(a)
        if (da < 0 < db) or (db < 0 < da):
            t = da / (da - db)
            q = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            vor.append(q)
            nach.append(q)
    return [x for x in (vor, nach) if len(x) >= 3 and abs(_flaeche2(x)) > 1e-6]


REICHWEITE_MAX = 400.0      # mm: so weit wird eine Lasche hinter dem Ende der Biegelinie höchstens verfolgt


def _reichweite(b, kontur, s, seite, allein=True):
    """Wie weit [mm] die Biegung über das Ende ihrer Biegelinie hinaus gilt (seite −1: Anfang, +1: Ende von t).
    Liegt gleich hinter dem Linienende Material in der Biegezone, läuft das Blech dort ungebogen weiter: 0.
    Sonst (Schlitz, Kerbe, Rand): so weit, wie hinter der Zone Material liegt und die Zone selbst frei ist,
    mindestens der Freischnitt b['frei']."""
    ende = b["t"][1] - 1 if seite > 0 else b["t"][0] + 1          # t enthält 1 mm Zugabe
    m = b["o"][0] * b["n"][0] + b["o"][1] * b["n"][1]             # Lage der Zone quer zur Linie

    def punkt(t, w):
        return (b["d"][0] * t + b["n"][0] * (m + w), b["d"][1] * t + b["n"][1] * (m + w))
    if _im_polygon(punkt(ende + seite * 1.5, b["ba"] / 2), kontur):
        return 0.0 if allein else b["frei"]
    weit, schritt = 0.0, 1.0
    while weit < REICHWEITE_MAX:
        t = ende + seite * (weit + schritt)
        if not _im_polygon(punkt(t, b["ba"] + s), kontur) or _im_polygon(punkt(t, b["ba"] / 2), kontur):
            break
        weit += schritt
    return max(weit, b["frei"])


def aussenkontur(e, zs):
    """Außenkontur der Abwicklung [(x, y)] gegen den Uhrzeigersinn, ab (0, 0) wie in der Skizze."""
    if zs.get("punkte"):
        pk = [tuple(map(float, q)) for q in zs["punkte"]]
        minx, miny = min(x for x, _ in pk), min(y for _, y in pk)
        pk = [(x - minx, y - miny) for x, y in pk]
    else:
        lg, br = zs["laenge"], zs["breite"]
        r = min(_z(e.get("eckradius")), lg / 2, br / 2) if e.get("art") != blech.KANTTEIL else 0
        if r > 0.1:
            pk = []
            for cx, cy, w0 in ((lg - r, r, -90), (lg - r, br - r, 0), (r, br - r, 90), (r, r, 180)):
                pk += [(cx + r * math.cos(math.radians(w0 + 15 * i)), cy + r * math.sin(math.radians(w0 + 15 * i)))
                       for i in range(7)]
        else:
            pk = [(0.0, 0.0), (lg, 0.0), (lg, br), (0.0, br)]
    if _flaeche2(pk) < 0:
        pk.reverse()
    return pk


def biegungen(e, zs, kontur):
    """Biegungen für die Faltung: [dict(o (Anfang der Biegezone), d (Richtung der Biegelinie), n (weg von der
    Grundfläche), ba, phi [rad, mit Vorzeichen], t (Bereich längs d), abstand (von der Grundfläche))]."""
    s = _z(e.get("dicke"))
    k = blech.K_FAKTOR
    out = []
    if e.get("art") == blech.KANTTEIL:
        for lage, winkel, r, _ in zs.get("biegungen") or ():
            ba = math.pi * abs(winkel) / 180 * (r + k * s)
            out.append(dict(o=(0.0, lage - ba / 2), d=(1.0, 0.0), n=(0.0, 1.0), ba=ba, phi=math.radians(winkel),
                            t=(-1e9, 1e9), abstand=lage))
        return out
    if not kontur:
        return out
    ax = _flaeche2(kontur) / 2 or 1
    gx = sum((a[0] + b[0]) * (a[0] * b[1] - b[0] * a[1]) for a, b in zip(kontur, kontur[1:] + kontur[:1])) / (6 * ax)
    gy = sum((a[1] + b[1]) * (a[0] * b[1] - b[0] * a[1]) for a, b in zip(kontur, kontur[1:] + kontur[:1])) / (6 * ax)
    verschub = (0.0, 0.0)
    if zs.get("punkte"):
        pk = [tuple(map(float, q)) for q in zs["punkte"]]
        verschub = (min(x for x, _ in pk), min(y for _, y in pk))
    for x in e.get("biegelinien") or ():
        try:
            (x1, y1), (x2, y2) = [(float(a) - verschub[0], float(b) - verschub[1]) for a, b in x["punkte"]]
        except (TypeError, ValueError, KeyError):
            continue
        lg = math.hypot(x2 - x1, y2 - y1)
        winkel = _z(x.get("winkel"))
        if lg < 1e-6 or not winkel:
            continue
        d = ((x2 - x1) / lg, (y2 - y1) / lg)
        n = (-d[1], d[0])
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        if (gx - cx) * n[0] + (gy - cy) * n[1] > 0:
            n = (-n[0], -n[1])
        ba = _z(x.get("ba")) or math.pi * abs(winkel) / 180 * (s + k * s)
        t1, t2 = x1 * d[0] + y1 * d[1], x2 * d[0] + y2 * d[1]
        out.append(dict(o=(cx - n[0] * ba / 2, cy - n[1] * ba / 2), d=d, n=n, ba=ba, phi=math.radians(winkel),
                        t=(min(t1, t2) - 1, max(t1, t2) + 1), abstand=(cx - gx) * n[0] + (cy - gy) * n[1]))
    for b in out:       # Freischnitt (Kerbe/Loch am Ende der Biegelinie): Rand dahinter gehört noch zur Lasche
        b["frei"] = FREI_FAKTOR * b["ba"] + s
        # wie weit die Lasche über das Ende der Biegelinie hinausreicht (12.11.2026, Wanne mit Ecklaschen): hinter
        # einem Schlitz neben der Biegezone geht das Material mit der Biegung mit, so weit es reicht; läuft das
        # Material dagegen ungebogen durch die Zone weiter, endet die Biegung an der Linie
        # Biegelinien auf einer Geraden (durch Schlitze unterbrochen) falten einen Punkt nur einmal
        b["linie"] = (round(b["n"][0], 4), round(b["n"][1], 4),
                      round(b["o"][0] * b["n"][0] + b["o"][1] * b["n"][1], 2))
    for b in out:
        # geht auf derselben Geraden eine weitere Biegelinie weiter (Schlitz oder Loch dazwischen), bleibt es beim
        # Freischnitt: das Stück dazwischen wird mitgebogen
        allein = not any(v is not b and v["linie"] == b["linie"] for v in out)
        r0, r1 = _reichweite(b, kontur, s, -1, allein), _reichweite(b, kontur, s, 1, allein)
        b["t"] = (b["t"][0] - (r0 - b["frei"]), b["t"][1] + (r1 - b["frei"]))
    for b in out:       # Vorgänger: Biegungen, hinter denen die Mitte dieser Biegelinie liegt (wie ein Punkt in falten)
        mx, my = b["o"][0] + b["n"][0] * b["ba"] / 2, b["o"][1] + b["n"][1] * b["ba"] / 2
        b["vor"] = []
        for v in out:
            if v is b:
                continue
            wm = (mx - v["o"][0]) * v["n"][0] + (my - v["o"][1]) * v["n"][1]
            tm = mx * v["d"][0] + my * v["d"][1]
            if wm > v["ba"] / 2 and v["t"][0] - v["frei"] <= tm <= v["t"][1] + v["frei"]:
                b["vor"].append((_neben(v, tm), v))
        b["vor"] = _je_linie(b["vor"])
    for b in out:       # Tiefe = Zahl der Vorgänger in der Kette (äußerste Biegung zuerst falten)
        b["tiefe"], kette, offen = 0, set(), list(b["vor"])
        while offen:
            v = offen.pop()
            if id(v) not in kette:
                kette.add(id(v))
                offen += v["vor"]
        b["tiefe"] = len(kette)
    return out


def _neben(b, t):
    """Abstand von t zum Bereich der Biegelinie b längs der Linie (0 = daneben, sonst im Freischnitt)."""
    return max(b["t"][0] - t, t - b["t"][1], 0.0)


def _je_linie(kandidaten):
    """[(Abstand längs der Linie, Biegung)] -> je Gerade nur die nächste Biegung (Reihenfolge bleibt)."""
    beste = {}
    for d, b in kandidaten:
        if b["linie"] not in beste or d < beste[b["linie"]][0]:
            beste[b["linie"]] = (d, b)
    return [b for d, b in kandidaten if beste[b["linie"]][1] is b]


def _drehen(v, achse, w):
    """v um die Einheitsachse (Richtung) um w [rad] drehen (Rodrigues)."""
    c, s = math.cos(w), math.sin(w)
    kx, ky, kz = achse
    dot = kx * v[0] + ky * v[1] + kz * v[2]
    kreuz = (ky * v[2] - kz * v[1], kz * v[0] - kx * v[2], kx * v[1] - ky * v[0])
    return tuple(v[i] * c + kreuz[i] * s + achse[i] * dot * (1 - c) for i in range(3))


def falten(p, bg):
    """Punkt (x, y) der Abwicklung -> (Punkt 3D, Normale) der gefalteten Mittelfläche."""
    x, y = p
    v, nrm = (x, y, 0.0), (0.0, 0.0, 1.0)
    wirksam, direkt = [], []
    for b in bg:
        w = (x - b["o"][0]) * b["n"][0] + (y - b["o"][1]) * b["n"][1]
        if w <= 1e-9:
            continue
        if "tiefe" not in b:        # Kantteil: Biegelinien über die ganze Kantlänge
            t = x * b["d"][0] + y * b["d"][1]
            if b["t"][0] <= t <= b["t"][1]:
                wirksam.append((b["abstand"], b, min(w, b["ba"])))
            continue
        t = x * b["d"][0] + y * b["d"][1]
        if b["t"][0] - b["frei"] <= t <= b["t"][1] + b["frei"]:     # frei: Freischnitt am Ende der Biegelinie
            direkt.append((_neben(b, t), b))
    direkt = _je_linie(direkt)
    # mehrachsig gekantet: eine Lasche an einer kurzen Biegelinie hängt an der Fläche hinter einer anderen Biegung
    # (Vorgänger, siehe biegungen) – die Biegungen der Vorgänger wirken ganz mit, die äußerste zuerst (Patrick
    # 12.11.2026 „Konturen und Darstellung oft falsch bei komplizierten Teilen“: Lasche hing in der Luft)
    alle = {id(b): (b, min((x - b["o"][0]) * b["n"][0] + (y - b["o"][1]) * b["n"][1], b["ba"])) for b in direkt}
    offen = list(direkt)
    linien = {b["linie"] for b in direkt}
    while offen:
        for vg in offen.pop().get("vor", ()):
            if id(vg) not in alle and vg["linie"] not in linien:
                linien.add(vg["linie"])
                alle[id(vg)] = (vg, vg["ba"])
                offen.append(vg)
    for b, s in alle.values():
        wirksam.append((b["tiefe"], b, s))
    for _, b, s in sorted(wirksam, key=lambda z: -z[0]):        # die äußerste Biegung zuerst
        phi = abs(b["phi"])
        if phi < 1e-9:
            continue
        rho = b["ba"] / phi
        oben = 1.0 if b["phi"] > 0 else -1.0
        a = (b["o"][0], b["o"][1], oben * rho)                  # Biegeachse
        k = (b["n"][1] * oben, -b["n"][0] * oben, 0.0)           # n × oben: n dreht zur Seite 'oben'
        winkel = phi * s / b["ba"]
        q = (v[0] - b["n"][0] * s - a[0], v[1] - b["n"][1] * s - a[1], v[2] - a[2])
        q = _drehen(q, k, winkel)
        v = (q[0] + a[0], q[1] + a[1], q[2] + a[2])
        nrm = _drehen(nrm, k, winkel)
    return v, nrm


def _ansicht(v):
    """Abwicklung (x längs der Kante, y quer, z nach oben) -> Achsen der 3D-Ansicht (Z waagerecht, Y oben)."""
    return v[1], v[2], v[0]


def netz(e, zs):
    """Netz der 3D-Ansicht (ansicht3d) aus Eingaben e und Zuschnitt zs (blech.zuschnitt) oder None."""
    if not zs:
        return None
    s = max(_z(e.get("dicke")), 0.1)
    kontur = aussenkontur(e, zs)
    bg = biegungen(e, zs, kontur)
    arten = (sw.BOHRUNG, sw.SENKUNG) + tuple(blech.DREH_ARTEN)
    loch = loecher(kontur, [zug for z, zug in konturzuege(e, zs) if z.get("art") in arten and not z.get("linien")])
    spalten = spalten_fuer(kontur) if loch else []
    teile = _gelocht(kontur, loch, spalten) if loch else [list(t) for t in _ohrschnitt(kontur)]
    loch_hoehen = sorted({q[1] for pk in [kontur] + loch for q in pk})      # Streifengrenzen von _gelocht
    gueltig = False
    for b in bg:                            # an jeder Biegezone teilen, im Bogen in Schritten
        n_schritt = max(2, math.ceil(math.degrees(abs(b["phi"])) / BOGEN_SCHRITT))
        for i in range(n_schritt + 1):
            w = b["ba"] * i / n_schritt
            teile = [q for t in teile for q in _teilen(t, b["o"], b["n"], w, gueltig)]
            gueltig = True                  # alles, was _teilen liefert, hat ≥ 3 Ecken und Fläche
    punkte, dreiecke, linien, normalen = [], [], {}, {}
    cache = {}

    def gefaltet(q):
        key = (round(q[0], 6), round(q[1], 6))
        if key not in cache:
            cache[key] = falten(q, bg)
        return cache[key]

    def punkt(v):
        punkte.extend(round(c, 3) for c in _ansicht(v))
        return len(punkte) // 3 - 1

    def haut(q, seite):
        v, n = gefaltet(q)
        return tuple(v[i] + n[i] * s / 2 * seite for i in range(3)), n

    def dreieck(a, b, c, soll):
        u = [b[i] - a[i] for i in range(3)]
        w = [c[i] - a[i] for i in range(3)]
        nn = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
        if sum(nn[i] * soll[i] for i in range(3)) < 0:
            b, c = c, b
        dreiecke.extend((punkt(a), punkt(b), punkt(c)))

    for t in teile:
        for i in range(1, len(t) - 1):
            for seite in (1, -1):
                (a, na), (b, _), (c, _) = haut(t[0], seite), haut(t[i], seite), haut(t[i + 1], seite)
                dreieck(a, b, c, tuple(x * seite for x in na))
    # Seitenflächen: Rand und Lochwände an den Biegezonen geteilt (Vorderseite nach außen bzw. zur Lochmitte)
    rand = []
    for pk, aussen_rechts in [(kontur, True)] + [(q, False) for q in loch]:
        _rand_stuecke(_an_hoehen(pk, loch_hoehen, spalten) if loch else pk, bg, rand, aussen_rechts)
    for p1, p2, rechts in rand:
        o1, u1 = haut(p1, 1)[0], haut(p1, -1)[0]
        o2, u2 = haut(p2, 1)[0], haut(p2, -1)[0]
        m = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        lg = math.hypot(dx, dy) or 1
        f = 0.05 if rechts else -0.05       # rechts der Kante = außen (ccw), Loch: links = Lochinneres
        aussen = (m[0] + dy / lg * f, m[1] - dx / lg * f)
        va, vb = gefaltet(m)[0], gefaltet(aussen)[0]
        soll = tuple(vb[i] - va[i] for i in range(3))
        dreieck(o1, o2, u2, soll)
        dreieck(o1, u2, u1, soll)
    # Linien: Innenkonturen (K) oben und unten, Biegelinien (B) oben; je Linie das Merkmal des Teile-Editors (li)
    kennung, oben = {}, {}
    zeile = {id(z): i for i, z in enumerate(e.get("konturen") or [])}
    for z, zug in konturzuege(e, zs):
        for seite in ([1] if z.get("art") == sw.TEXT_GRAVUR else [1, -1]):    # Gravur nur oben
            pk = [haut(q, seite * 1.02) for q in zug]
            if seite == 1:      # Schneidvorschau (schneidfolge.zuege): je Kontur die Züge oben
                oben.setdefault(f"kontur:{zeile.get(id(z))}", []).append(
                    [tuple(round(c, 3) for c in _ansicht(v)) for v, _ in pk])
            linien.setdefault("K", []).append([c for v, _ in pk for c in _ansicht(v)])
            normalen.setdefault("K", []).append([round(c * seite, 3) for c in _ansicht(pk[len(pk) // 2][1])])
            kennung.setdefault("K", []).append(f"kontur:{zeile.get(id(z))}")
    for nr, b in enumerate(bg):
        lg = (b["t"][1] - b["t"][0]) if b["t"][1] < 1e8 else zs["laenge"]
        t0 = b["t"][0] if b["t"][0] > -1e8 else 0.0
        m = (b["o"][0] + b["n"][0] * b["ba"] / 2, b["o"][1] + b["n"][1] * b["ba"] / 2)
        tm = m[0] * b["d"][0] + m[1] * b["d"][1]
        zug = [(m[0] + b["d"][0] * (t0 + lg * i / 8 - tm), m[1] + b["d"][1] * (t0 + lg * i / 8 - tm)) for i in range(9)]
        pk = [haut(q, 1.02) for q in zug]
        linien.setdefault("B", []).append([c for v, _ in pk for c in _ansicht(v)])
        normalen.setdefault("B", []).append([round(c, 3) for c in _ansicht(pk[4][1])])
        kennung.setdefault("B", []).append(f"biegung:{nr}")
    # exakte Geometrie für das Messen (Plan 3D-Ansicht 3E-11, M4): Bohrungen mit Mitte, Achse und Ø auf beiden Häuten
    geo = dict(kreise=[], mitten=[], merkmale={}, rohr={}, zuege=oben,
               aussen=[tuple(round(c, 3) for c in _ansicht(haut(q, 1.02)[0])) for q in list(kontur) + list(kontur[:1])])
    for z, cx, cy in kontur_mitten(e, zs):
        kid = f"kontur:{zeile.get(id(z))}"
        for seite in (1, -1):
            v, n = haut((cx, cy), seite)
            m, achse = [round(c, 6) for c in _ansicht(v)], [round(c, 6) for c in _ansicht(n)]
            if z.get("art") in (sw.BOHRUNG, sw.SENKUNG) and _z(z.get("d")) > 0:
                geo["kreise"].append(dict(m=m, n=achse, d=_z(z.get("d")), id=kid))
            elif z.get("art") != sw.TEXT_GRAVUR:
                geo["mitten"].append(dict(p=m, n=achse, id=kid))
        geo["merkmale"][kid] = {k: z[k] for k in ("art", "d", "D", "l", "b", "h", "r", "winkel", "x", "y")
                                if z.get(k) not in (None, "")}
    from . import schnittkoerper
    out = dict(p=punkte, t={"BL": dreiecke}, ti={"BL": ["teil"] * (len(dreiecke) // 3)},
               l={a: [[round(c, 3) for c in zug] for zug in z] for a, z in linien.items()}, ln=normalen,
               li=kennung, flach=True, geo=geo)
    wk = schnittkoerper.blech(e, zs, haut, _ansicht, s)     # Schnittkörper durch die Dicke
    if wk:
        out["wk"] = wk
    return out


def _an_hoehen(pk, hoehen, spalten=()):
    """Geschlossenen Zug an den Streifenhöhen und Spalten von _gelocht teilen (Rand und Lochwand ohne T-Stöße zur
    Haut)."""
    out = []
    for i, a in enumerate(pk):
        b = pk[(i + 1) % len(pk)]
        out.append(a)
        ts = set()
        for k, grenzen in ((1, hoehen), (0, spalten)):
            if abs(b[k] - a[k]) < 1e-12:
                continue
            lo, hi = sorted((a[k], b[k]))
            for g in grenzen[bisect.bisect_right(grenzen, lo + 1e-9):bisect.bisect_left(grenzen, hi - 1e-9)]:
                ts.add((g - a[k]) / (b[k] - a[k]))
        out += [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in sorted(ts)]
    return out

def _rand_stuecke(pk, bg, rand, rechts):
    """Kanten des geschlossenen Zugs pk an den Biegezonen geteilt an rand anhängen: (p1, p2, rechts)."""
    for i, a in enumerate(pk):
        b = pk[(i + 1) % len(pk)]
        ts = {0.0, 1.0}
        for bb in bg:
            n_schritt = max(2, math.ceil(math.degrees(abs(bb["phi"])) / BOGEN_SCHRITT))
            da = (a[0] - bb["o"][0]) * bb["n"][0] + (a[1] - bb["o"][1]) * bb["n"][1]
            db = (b[0] - bb["o"][0]) * bb["n"][0] + (b[1] - bb["o"][1]) * bb["n"][1]
            for j in range(n_schritt + 1):
                w = bb["ba"] * j / n_schritt
                if abs(db - da) > 1e-9 and 0 < (w - da) / (db - da) < 1:
                    ts.add((w - da) / (db - da))
        ts = sorted(ts)
        stuecke = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in ts]
        rand.extend((p1, p2, rechts) for p1, p2 in zip(stuecke, stuecke[1:]))


def kontur_mitten(e, zs):
    """Mitte je Innenkontur in der Abwicklung [(Kontur, cx, cy)] (ohne Lage gleichmäßig verteilt wie die Skizze)."""
    lg, br = zs["laenge"], zs["breite"]
    konturen = [z for z in e.get("konturen") or [] if z.get("art")]
    frei = [z for z in konturen if z.get("x") is None or z.get("y") is None]
    # Lage x/y im System der Eingaben (Polygon: wie die Eckpunkte); die Abwicklung hier beginnt bei (0, 0) wie
    # aussenkontur (P5 16.12.2026: Polygon nicht ab 0 -> Konturen lagen im 3D und im STEP-Export versetzt)
    minx = min((float(x) for x, _ in zs.get("punkte") or ()), default=0.0)
    miny = min((float(y) for _, y in zs.get("punkte") or ()), default=0.0)
    out = []
    for z in konturen:
        i = next((k for k, f in enumerate(frei) if f is z), None)
        if i is not None:
            out.append((z, lg * (i + 1) / (len(frei) + 1), br / 2))
        else:
            out.append((z, _z(z["x"]) - minx, _z(z["y"]) - miny))
    return out


def konturzuege(e, zs):
    """Innenkonturen als Linienzüge [(Kontur, [(x, y)])] in der Abwicklung (Lage wie in der Skizze)."""
    out = []
    for z, cx, cy in kontur_mitten(e, zs):
        art = z.get("art")
        if art in (sw.BOHRUNG, sw.SENKUNG):
            r = _z(z.get("d")) / 2
            zug = [(cx + r * math.cos(i * math.pi / 12), cy + r * math.sin(i * math.pi / 12)) for i in range(25)]
        elif art in blech.DREH_ARTEN:
            zug = [(cx + x, cy + y) for x, y in blech.kontur_umriss(z)]
            if not zug:
                continue
        elif z.get("linien"):            # Gravur bzw. offene Schnittlinie aus dem DXF-Import
            out += [(z, [(cx + float(x), cy + float(y)) for x, y in zug]) for zug in z["linien"]]
            continue
        elif art == sw.TEXT_GRAVUR:      # je Strich ein Linienzug
            from . import gravur_text
            out += [(z, zug) for zug in gravur_text.gedreht(gravur_text.linien(z.get("text"), _z(z.get("hoehe"))),
                                                           z.get("winkel"), cx, cy)]
            continue
        else:
            zug = [(cx - 4, cy - 4), (cx + 4, cy - 4), (cx + 4, cy + 4), (cx - 4, cy + 4), (cx - 4, cy - 4)]
        out.append((z, zug))
    return out


# 3D-Gegenprobe Blech/Kantteil (Patrick 12.11.2026, „Konturen und Darstellung oft falsch bei komplizierten Teilen“):
# das aus den Eingaben gefaltete Modell gegen das Netz der STEP, ohne Ausrichtung: Fläche und Trägheitsradien der
# Oberfläche (Wurzel der Eigenwerte der flächengewichteten Kovarianz) sind für gedrehte und verschobene Teile gleich
# und werden exakt aus den Dreiecken gerechnet (kein Zufall). Ein falsch gefalteter Schenkel ändert sie deutlich.
GEGEN_GRENZE = 2.0          # mm: so weit dürfen die Trägheitsradien abweichen …
GEGEN_ANTEIL = 0.01         # … oder 1 % des größten, das Größere
GEGEN_FLAECHE = 0.12        # Oberfläche höchstens 12 % anders (fehlende Lippe: 13-17 %, Prägung/Löcher: bis 9 %)


def _eigenwerte(c):
    """Eigenwerte einer symmetrischen 3×3-Matrix (absteigend), geschlossen (trigonometrisch)."""
    a, b, cc, d, e, f = c[0][0], c[1][1], c[2][2], c[0][1], c[0][2], c[1][2]
    p1 = d * d + e * e + f * f
    q = (a + b + cc) / 3
    if p1 < 1e-18 * max(1.0, q * q):
        return sorted((a, b, cc), reverse=True)
    p2 = (a - q) ** 2 + (b - q) ** 2 + (cc - q) ** 2 + 2 * p1
    p = math.sqrt(p2 / 6)
    m = [[(c[i][j] - (q if i == j else 0)) / p for j in range(3)] for i in range(3)]
    det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
           + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    phi = math.acos(max(-1.0, min(1.0, det / 2))) / 3
    e1 = q + 2 * p * math.cos(phi)
    e3 = q + 2 * p * math.cos(phi + 2 * math.pi / 3)
    return [e1, 3 * q - e1 - e3, e3]


def kennwerte(netz):
    """(Fläche [mm²], Trägheitsradien [mm] absteigend) der Oberfläche eines Netzes oder None. Ohne Anbauteile 'AN'
    und ohne 'EO': das ist die ergänzte Wand über der offenen Seite eines offen gezeichneten Rohrs (nur Anzeige für
    die Auswahl „Rohr“), sie gehört nicht zum Körper (12.11.2026: 56 U-Kantteile waren deshalb zu Unrecht gelb)."""
    p = (netz or {}).get("p") or []
    dreiecke = [i for art, idx in ((netz or {}).get("t") or {}).items() if art not in ("AN", "EO") for i in idx]
    summe, s1, s2 = 0.0, [0.0] * 3, [[0.0] * 3 for _ in range(3)]
    for j in range(0, len(dreiecke) - 2, 3):
        v = [p[3 * dreiecke[j + k]:3 * dreiecke[j + k] + 3] for k in range(3)]
        u = [v[1][x] - v[0][x] for x in range(3)]
        w = [v[2][x] - v[0][x] for x in range(3)]
        fl = math.sqrt((u[1] * w[2] - u[2] * w[1]) ** 2 + (u[2] * w[0] - u[0] * w[2]) ** 2
                       + (u[0] * w[1] - u[1] * w[0]) ** 2) / 2
        if fl <= 0:
            continue
        sv = [v[0][x] + v[1][x] + v[2][x] for x in range(3)]
        summe += fl
        for x in range(3):
            s1[x] += fl * sv[x] / 3
            for y in range(x, 3):
                s2[x][y] += fl / 12 * (v[0][x] * v[0][y] + v[1][x] * v[1][y] + v[2][x] * v[2][y] + sv[x] * sv[y])
    if summe <= 0:
        return None
    mi = [s / summe for s in s1]
    c = [[0.0] * 3 for _ in range(3)]
    for x in range(3):
        for y in range(x, 3):
            c[x][y] = c[y][x] = s2[x][y] / summe - mi[x] * mi[y]
    return summe, [math.sqrt(max(0.0, ev)) for ev in _eigenwerte(c)]


def gegenprobe(netz_editor, netz_step):
    """Abweichung des gefalteten Modells von der STEP: (größte Abweichung der Trägheitsradien [mm], Grenze [mm],
    Flächenverhältnis Editor/STEP) oder None, wenn nicht vergleichbar. Über der Grenze ist das Teil anders gefaltet
    als in der STEP."""
    a, b = kennwerte(netz_editor), kennwerte(netz_step)
    if not a or not b:
        return None
    return (max(abs(x - y) for x, y in zip(a[1], b[1])), max(GEGEN_GRENZE, GEGEN_ANTEIL * b[1][0]), a[0] / b[0])


def gegenprobe_passt(g):
    """True, wenn das Ergebnis von gegenprobe innerhalb der Grenzen liegt (None: nicht vergleichbar -> False)."""
    return bool(g) and g[0] <= g[1] and abs(g[2] - 1) <= GEGEN_FLAECHE



def _oben(q, bg, s):
    """Punkt (x, y) der Abwicklung -> Punkt der Oberseite in Achsen der 3D-Ansicht, genau wie die Linien des Netzes
    (haut(q, 1.02) in netz)."""
    v, n = falten(q, bg)
    return _ansicht(tuple(v[i] + n[i] * s / 2 * 1.02 for i in range(3)))


def flach(e, zs):
    """S5 Teil 3 (Plan „Jede Kontur bearbeitbar“ Stufe 2): Rückweg vom gefalteten Netz in die Abwicklung. Liefert
    eine Funktion Punkt der 3D-Ansicht (x, y, z) -> (x, y) der Abwicklung (System der Skizze, ab (0, 0)) oder None
    ohne Zuschnitt. Punkte der Konturen und der Außenkontur (genau die Stützpunkte von netz) kommen exakt zurück,
    andere (Einstich, Anfahrweg, Stege, Abfallschnitte) über Gauß-Newton auf der Faltung (falten) von der nächsten
    bekannten Stelle aus. Nur Anzeige, die Schneidfolge selbst rechnet unverändert im 3D."""
    if not zs:
        return None
    s = max(_z(e.get("dicke")), 0.1)
    kontur = aussenkontur(e, zs)
    bg = biegungen(e, zs, kontur)
    bekannt, stuetzen = {}, []
    for q in list(kontur) + [q for _, zug in konturzuege(e, zs) for q in zug]:
        p = tuple(round(c, 3) for c in _oben(q, bg, s))
        bekannt[p] = q
        stuetzen.append((p, q))

    def zurueck(p):
        p = tuple(float(c) for c in p)
        q = bekannt.get(tuple(round(c, 3) for c in p))
        if q is not None:
            return q
        if not stuetzen:
            return (p[2], p[0])
        q = min(stuetzen, key=lambda sq: math.dist(sq[0], p))[1]
        h = 1e-4
        for _ in range(30):
            f0 = _oben(q, bg, s)
            r = [p[i] - f0[i] for i in range(3)]
            fx, fy = _oben((q[0] + h, q[1]), bg, s), _oben((q[0], q[1] + h), bg, s)
            jx = [(fx[i] - f0[i]) / h for i in range(3)]
            jy = [(fy[i] - f0[i]) / h for i in range(3)]
            a11, a12 = sum(c * c for c in jx), sum(jx[i] * jy[i] for i in range(3))
            a22 = sum(c * c for c in jy)
            b1, b2 = sum(jx[i] * r[i] for i in range(3)), sum(jy[i] * r[i] for i in range(3))
            det = a11 * a22 - a12 * a12
            if abs(det) < 1e-12:
                break
            dx, dy = (a22 * b1 - a12 * b2) / det, (a11 * b2 - a12 * b1) / det
            q = (q[0] + dx, q[1] + dy)
            if math.hypot(dx, dy) < 1e-6:
                break
        return q
    return zurueck


def folge_2d(e, zs, schritte):
    """S5 Teil 3: Schneidfolge des Blechs (schneidfolge.schritte mit dem gefalteten Netz, wie im 3D) in der
    Abwicklung. Gleicher Aufbau wie abwicklung.folge_2d (Punkte (x, y) der Skizze statt (x, s)): je Schritt
    dict(nr, mid, text, trenn, gravur, zuege, mitte, start, weiter, anfahrt, stege, schnitte, hub). Nur Anzeige."""
    zurueck = flach(e, zs) if schritte else None
    if zurueck is None:
        return []

    def zug(pk):
        return [zurueck(p) for p in pk]
    out = []
    for x in schritte:
        zuege = [zug(pk) for pk in x.get("punkte") or () if len(pk) >= 2]
        roh = [p for z in zuege for p in z]
        mitte = (sum(p[0] for p in roh) / len(roh), sum(p[1] for p in roh) / len(roh)) if roh else None
        start = zurueck(x["start"]) if x.get("start") is not None else None
        weiter = roh[-1] if x.get("trenn") and roh else start
        out.append(dict(
            nr=x.get("nr"), mid=x.get("mid") or "", text=x.get("text") or "", trenn=bool(x.get("trenn")),
            gravur=bool(x.get("gravur")), zuege=zuege, mitte=mitte, start=start, weiter=weiter,
            anfahrt=_anfahrt_2d(x, start, mitte),
            stege=[zug(st) for st in x.get("stege") or ()],
            schnitte=[zug(st) for st in x.get("schnitte") or ()], hub=x.get("hub")))
    return out


def _anfahrt_2d(x, start, mitte):
    """Anfahrweg in der Abwicklung wie schneidfolge.schritte ihn im 3D baut (gleiche Länge, vom Einstich zur Mitte
    der Kontur, bei der Außenkontur von ihr weg): der Punkt im 3D liegt bei der Außenkontur eines gekanteten Teils
    neben dem Blech und hat keinen Ort in der Abwicklung."""
    an = x.get("anfahrt")
    if not an or start is None or mitte is None:
        return None
    weg = math.dist(an[0], an[1])
    dx, dy = mitte[0] - start[0], mitte[1] - start[1]
    ld = math.hypot(dx, dy)
    if ld <= 1e-9 or weg <= 0:
        return None
    f = (-weg if x.get("mid") == "teil" else min(weg, ld)) / ld
    return [(start[0] + f * dx, start[1] + f * dy), start]
