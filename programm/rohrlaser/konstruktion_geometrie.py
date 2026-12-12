"""Geometrie des Rahmen- und Gestellgenerators 2.0 (Phase 1, Patrick 11.12.2026), ohne Qt: Vektoren, lokales
Koordinatensystem je Element, Profilorientierung und Ausdehnung des Querschnitts in einer Richtung.

Lage eines Rohrs wie die STEP-Messung und rahmen.bauen: 9 Zahlen = Ursprung (Ende A), Rohrachse z, X-Richtung x des
Profils; die Y-Richtung ist y = z × x. Querschnitt (skizze.Querschnitt): Maß B liegt längs x, Maß H längs y (so baut
rohr3d das Netz; Rechteckrohr in rahmen.bauen: „Maß b in der Rahmenebene“ = H längs y = Außenseite).

Orientierung eines Elements: Bezugsrichtung „oben“ = Y des Profils, ohne Drehung. Vorgabe: Welt-Z senkrecht zur Achse
projiziert; liegt das Element senkrecht (Achse fast Welt-Z), dann Welt-Y. Dazu kommt die Drehung um die eigene Achse
(Grad, rechtsdrehend um z, 90 = hochkant). Ein Element kann „oben“ auch als Vektor vorgeben. Dieselbe Angabe ergibt
dasselbe Profil, egal in welcher Richtung das Element gezeichnet ist: gedreht wird um die Achse von → bis, die
Bezugsrichtung hängt nicht von der Richtung ab."""
import math

TOL = 1e-9


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mal(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def skalar(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def kreuz(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def laenge(a):
    return math.sqrt(skalar(a, a))


def norm(a):
    lg = laenge(a)
    if lg < TOL:
        raise ValueError("Richtung der Länge 0.")
    return (a[0] / lg, a[1] / lg, a[2] / lg)


def senkrecht_teil(v, z):
    """Anteil von v senkrecht zur Einheitsrichtung z."""
    return sub(v, mal(z, skalar(v, z)))


def winkel(a, b):
    """Winkel [°] zwischen zwei Einheitsrichtungen."""
    return math.degrees(math.acos(max(-1.0, min(1.0, skalar(a, b)))))


def drehen(v, z, grad):
    """v um die Einheitsachse z drehen (rechtsdrehend, Rodrigues)."""
    w = math.radians(grad)
    c, s = math.cos(w), math.sin(w)
    k = kreuz(z, v)
    d = skalar(z, v) * (1 - c)
    return (v[0] * c + k[0] * s + z[0] * d, v[1] * c + k[1] * s + z[1] * d, v[2] * c + k[2] * s + z[2] * d)


def lage_zahlen(o, z, x):
    """Lage als Liste wie rahmen._lage (6 Nachkommastellen)."""
    return [round(c, 6) for c in tuple(o) + tuple(z) + tuple(x)]


HOCH = {"z": ((0.0, 0.0, 1.0), (0.0, 1.0, 0.0)), "y": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0))}


def oben_vorgabe(z, hoch="z"):
    """Bezugsrichtung „oben“ (Y des Profils) ohne Drehung zur Einheitsachse z: die Hochachse der Konstruktion
    (Vorgabe Z; der Editor baut mit Y nach oben wie die 3D-Ansicht), bei senkrechten Rohren die andere Achse."""
    for ref in HOCH.get(hoch, HOCH["z"]):
        p = senkrecht_teil(ref, z)
        if laenge(p) > 0.1:         # Achse höchstens rund 84° gegen die Bezugsrichtung geneigt
            return norm(p)
    return norm(senkrecht_teil((1.0, 0.0, 0.0), z))


def achsen(z, oben=None, drehung=0.0, hoch="z"):
    """(x, y) des Profils zur Einheitsachse z; oben = Bezugsrichtung (Y ohne Drehung) oder None (Vorgabe zur
    Hochachse hoch)."""
    if oben is not None:
        p = senkrecht_teil(tuple(float(c) for c in oben), z)
        if laenge(p) < 1e-6:
            raise ValueError("„oben“ liegt in der Rohrachse.")
        y = norm(p)
    else:
        y = oben_vorgabe(z, hoch)
    if drehung:
        y = norm(senkrecht_teil(drehen(y, z, float(drehung)), z))
    x = kreuz(y, z)
    return x, y


def ausdehnung(qs, x, y, w):
    """Halbes Außenmaß des Querschnitts in Richtung w (senkrecht zur Achse, Einheitsvektor): Rundrohr r, Rechteck
    exakt als Stützfunktion des Rechtecks mit Eckradius (B längs x, H längs y)."""
    if qs.r:
        return qs.r
    a, b = abs(skalar(w, x)), abs(skalar(w, y))
    r = min(float(qs.radius or 0.0), qs.B / 2, qs.H / 2)
    return a * (qs.B / 2 - r) + b * (qs.H / 2 - r) + r * math.sqrt(a * a + b * b)


def flaeche_normal(x, y, w, tol=1e-6):
    """True, wenn w (senkrecht zur Achse) genau auf eine Seitenfläche zeigt (längs x oder y)."""
    a, b = abs(skalar(w, x)), abs(skalar(w, y))
    return a < tol or b < tol


def winkel_im_profil(x, y, richtung):
    """Winkel [°] der Richtung im System des Rohrs: 0 = oben (Y), 90 = vorne (−X), wie rahmen._winkel."""
    v, u = skalar(richtung, y), -skalar(richtung, x)
    return round(math.degrees(math.atan2(u, v)) % 360, 1)


def ebene_normal(punkte, tol=0.01):
    """Normale der Ebene, in der alle Punkte liegen (Einheitsvektor, Vorzeichen so, dass die größte Komponente
    positiv ist), oder None, wenn die Punkte nicht in einer Ebene liegen oder auf einer Geraden."""
    p = [tuple(float(c) for c in q) for q in punkte]
    if len(p) < 3:
        return None
    a = p[0]
    b = max(p, key=lambda q: laenge(sub(q, a)))
    ab = sub(b, a)
    if laenge(ab) < 1e-9:
        return None
    c = max(p, key=lambda q: laenge(kreuz(ab, sub(q, a))))
    n = kreuz(ab, sub(c, a))
    if laenge(n) < 1e-6 * laenge(ab) ** 2:
        return None
    n = norm(n)
    if any(abs(skalar(sub(q, a), n)) > tol for q in p):
        return None
    groesste = max(range(3), key=lambda i: abs(n[i]))
    return n if n[groesste] > 0 else mal(n, -1.0)


def abstand_strecken(p1, q1, p2, q2):
    """Kleinster Abstand zweier Strecken p1-q1 und p2-q2 im Raum."""
    d1, d2, r = sub(q1, p1), sub(q2, p2), sub(p1, p2)
    a, e, f = skalar(d1, d1), skalar(d2, d2), skalar(d2, r)
    if a <= 1e-12 and e <= 1e-12:
        return laenge(r)
    if a <= 1e-12:
        s, t = 0.0, min(1.0, max(0.0, f / e))
    else:
        c = skalar(d1, r)
        if e <= 1e-12:
            s, t = min(1.0, max(0.0, -c / a)), 0.0
        else:
            b = skalar(d1, d2)
            n = a * e - b * b
            s = min(1.0, max(0.0, (b * f - c * e) / n)) if n > 1e-12 else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                s, t = min(1.0, max(0.0, -c / a)), 0.0
            elif t > 1.0:
                s, t = min(1.0, max(0.0, (b - c) / a)), 1.0
    return laenge(sub(add(p1, mal(d1, s)), add(p2, mal(d2, t))))


def quader_ueberlappen(m1, achsen1, halb1, m2, achsen2, halb2):
    """Durchdringen sich zwei gedrehte Quader (Mitte, drei Einheitsachsen, halbe Maße)? Trennachsen-Test mit den
    15 Achsen; Berühren (Abstand 0) zählt nicht."""
    t = sub(m2, m1)
    kandidaten = list(achsen1) + list(achsen2)
    for a in achsen1:
        for b in achsen2:
            c = kreuz(a, b)
            if laenge(c) > 1e-9:
                kandidaten.append(norm(c))
    for n in kandidaten:
        r1 = sum(h * abs(skalar(a, n)) for a, h in zip(achsen1, halb1))
        r2 = sum(h * abs(skalar(a, n)) for a, h in zip(achsen2, halb2))
        if abs(skalar(t, n)) >= r1 + r2 - 1e-9:
            return False
    return True
