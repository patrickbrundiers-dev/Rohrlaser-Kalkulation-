"""Schneidfolge, Anschnitt und Mikrostege (Patrick 16.11.2026, Recherche 3D-Editor V1 + V2, „Alle Empfehlungen“).

V1 Schneidvorschau: in welcher Reihenfolge der Laser ein Teil schneidet, wo er an jeder Kontur ansticht, welchen
Leerweg der Kopf dazwischen fährt und wie lange jeder Schritt dauert. Gezeigt im 3D des Teile-Editors (Rohr und
Blech, damit auch aus Baugruppe, Schweißbaugruppe und Satz in 3D) Schritt für Schritt oder als Ablauf.

V2 Anschnitt und Mikrostege je Kontur (Eigenschaften der Konturzeile, gespeichert mit den Eingaben):
- folge: Platz in der Schneidfolge (1 = zuerst); leer = automatisch
- anschnitt: Stelle des Einstichs am Umriss in % des Umfangs ab dem Anfang des Umrisses; leer = automatisch (Rohr:
  mittig auf der Kontur, an der Seite zum nächsten Rohrende, Patrick 16.11.2026; Blech: die Stelle, die dem vorigen
  Einstich am nächsten liegt)
- mikrostege: Anzahl Stege, die das Abfallstück bzw. das Blechteil halten (gleichmäßig verteilt, der erste eine
  halbe Teilung hinter dem Anschnitt: mit dem mittigen Einstich liegen sie symmetrisch zur Kontur, z. B. beim
  Langloch gegenüber); steg_breite: Breite je Steg [mm], leer = Staffel nach Dicke
Kritische Enden (Rohr, Patrick 16.11.2026): ist ein Ende tiefer als 'ende_abfall_ab' (Sonderanschnitt), bekommt sein
Abfall Abfallschnitte längs, damit er in Stücken abfällt; auf Wunsch (Einstellung ende_sichern) hält je Stück ein
Mikrosteg am Ende den Abfall gegen Kollision mit dem Kopf.
Blech: dieselben Werte für die Außenkontur in eingaben['aussen_schneiden'].

Automatische Reihenfolge wie an der Maschine üblich: Rohr erst der Anfangsschnitt (Ende A), dann Gravuren, dann die
Innenkonturen von Ende A nach Ende B (gleiche Lage: um den Umfang), zuletzt der Endschnitt (Ende B, trennt das Teil
ab). Blech: Gravuren, dann Innenkonturen (zeilenweise von unten nach oben), zuletzt die Außenkontur. Eine Kontur
mit Platz (folge) steht an diesem Platz unter den Konturen; die Enden bzw. die Außenkontur bleiben außen vor.

Zeit eines Schritts = Zeit des Merkmals aus der Bearbeitungsliste (bearbeitung.py, wie die Laserzeit), bei mehreren
Konturen einer Zeile (Anzahl, Muster, Kopien) zu gleichen Teilen. Mikrostege ändern Zeit und Preis nicht (der Weg
wird um die Stegbreiten kürzer, dafür kommt Nacharbeit; beides klein). Ohne Qt."""
import math

from . import schneidweg as sw
from .zahlen import float_oder_0 as _z  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion

STEG_BREITE = 0.5           # mm je Mikrosteg ohne Angabe und ohne Dicke
# Stegbreite nach Wand-/Blechdicke (Patrick 16.11.2026): bis 1,5 mm 0,3; ab 2 mm 0,5; ab 4 mm 0,7; ab 6 mm 0,8;
# ab 10 mm 1,2 mm; Einstellung steg_staffel ("ab Dicke: Breite; …")
STEG_STAFFEL = ((0.0, 0.3), (2.0, 0.5), (4.0, 0.7), (6.0, 0.8), (10.0, 1.2))
STEG_STAFFEL_TEXT = "0: 0,3; 2: 0,5; 4: 0,7; 6: 0,8; 10: 1,2"
ENDE_ABFALL_AB = 20.0
UEBERFAHREN = 100.0      # höchstens so weit hinter dem Kopf unbearbeitete Konturen [mm] (Patrick 17.11.2026)       # mm: Ende tiefer -> Abfallschnitte (Einstellung ende_abfall_ab, 0 = nie)
FELDER = ("folge", "anschnitt", "mikrostege", "steg_breite", "abfall")
# Patrick 16.11.2026 19:39/19:40: große Ausschnitte (z. B. Schlitz 200 × 30) zu gleichen Teilen mit Mikrostegen
# festsetzen oder klein schneiden, so wenig Schneidweg wie nötig; Anfahrweg immer Wandstärke + 1 mm, wenn er in die
# Kontur passt, sonst Punktanfahrt. Vorbelegt, in den Einstellungen änderbar.
MIKROSTEGE, ZERSCHNEIDEN, FREI = "Mikrostege", "Zerschneiden", "frei fallen"
ABFALL_ARTEN = (MIKROSTEGE, ZERSCHNEIDEN)
ABFALL_AB = 80.0            # mm: Abfall ab dieser Länge sichern (Einstellung abfall_ab; Maschinenfeld abfall_max geht vor)
ANFAHR_ZUSCHLAG = 1.0       # mm: Anfahrweg = Wandstärke + Zugabe ohne Maschine (Maschinenfeld anfahrweg_zugabe)
MIKROSTEG_EINSTICH = 100.0  # %: jeder Mikrosteg = neuer Einstich (Einstellung mikrosteg_einstich)
OHNE_ABFALL = ("Gravur", "Text-Gravur", "Schlitz", "Ausklinkung", "Senkung", "Flowdrill", "V-Ausschnitt")
ENDE_A, ENDE_B, AUSSEN = "ende:a", "ende:b", "teil"


def staffel(text):
    """Stegstaffel aus dem Text der Einstellung ("ab Dicke: Breite; …", Komma oder Punkt; eine Zahl allein = für
    alle Dicken); unlesbar oder leer -> STEG_STAFFEL."""
    if not isinstance(text, str) or not text.strip():
        return STEG_STAFFEL
    out = []
    try:
        for teil in text.replace("|", ";").split(";"):
            teil = teil.strip()
            if not teil:
                continue
            ab, _, b = teil.rpartition(":")
            ab = float(ab.lower().replace("ab", "").replace("mm", "").replace(",", ".").strip() or 0)
            b = float(b.lower().replace("mm", "").replace(",", ".").strip())
            if b > 0:
                out.append((ab, b))
    except ValueError:
        return STEG_STAFFEL
    return tuple(sorted(out)) or STEG_STAFFEL


def steg_breite(rg, wand, z=None):
    """Breite je Mikrosteg [mm]: Eingabe der Kontur, sonst nach Wand-/Blechdicke aus der Staffel."""
    b = _z((z or {}).get("steg_breite"))
    if b > 0:
        return b
    st = (rg or {}).get("steg_staffel") or STEG_STAFFEL
    b = st[0][1]
    for ab, wert in st:
        if _z(wand) >= ab - 1e-9:
            b = wert
    return b


def werte(z):
    """(folge oder None, anschnitt in % oder None, Anzahl Mikrostege, Stegbreite mm) einer Konturzeile bzw. der
    Außenkontur (dict mit den FELDERN)."""
    z = z or {}
    folge = int(_z(z.get("folge"))) if _z(z.get("folge")) >= 1 else None
    an = z.get("anschnitt")
    an = (_z(an) % 100.0) if isinstance(an, (int, float)) and not isinstance(an, bool) else None
    n = max(0, int(_z(z.get("mikrostege"))))
    b = _z(z.get("steg_breite")) or STEG_BREITE
    return folge, an, n, b


def regel(einst=None, m=None):
    """Vorgaben für Anfahrweg und Abfall: dict(anfahr_zuschlag (Maschinenfeld 'anfahrweg_zugabe': Wandstärke +
    Zugabe, wie die Laserzeit zeit_zusatz.anfahrweg_mm; ohne Maschine 1 mm; None = Maschine ohne berechneten Weg),
    anfahr_fest (Maschinenfeld 'anfahrweg', nur ohne Zugabe, oder None),
    abfall_art, abfall_ab, steg_staffel, mikrosteg_anteil (Anteil der Einstichzeit je Mikrosteg),
    steg_abstand (größter Abstand der Mikrostege [mm], 0 = 2 × abfall_ab), ende_abfall_ab, ende_sichern, ueberfahren
    (Einstellung ueberfahren_max: höchstens so weit hinter dem Kopf unbearbeitete Konturen [mm], 0 = ohne), maschine
    (für die Leerwege wie der Kopf fährt, kopf_art)) aus den Einstellungen und der Maschine."""
    einst, m = einst or {}, m or {}
    zugabe = m.get("anfahrweg_zugabe")
    zugabe = _z(zugabe) if isinstance(zugabe, (int, float)) and not isinstance(zugabe, bool) else None
    art = einst.get("abfall_art")
    fest = _z(m.get("anfahrweg")) if zugabe is None else 0.0
    ms = einst.get("mikrosteg_einstich")
    ea = einst.get("ende_abfall_ab")
    uf = einst.get("ueberfahren_max")
    return dict(anfahr_zuschlag=zugabe if zugabe is not None else None if m else ANFAHR_ZUSCHLAG,
                anfahr_fest=fest if fest > 0 else None,
                abfall_art=art if art in ABFALL_ARTEN else MIKROSTEGE,
                abfall_ab=_z(m.get("abfall_max")) or _z(einst.get("abfall_ab")) or ABFALL_AB,
                steg_staffel=staffel(einst.get("steg_staffel")),
                mikrosteg_anteil=(_z(ms) if isinstance(ms, (int, float)) else MIKROSTEG_EINSTICH) / 100,
                steg_abstand=_z(einst.get("steg_abstand")),
                ende_abfall_ab=_z(ea) if isinstance(ea, (int, float)) else ENDE_ABFALL_AB,
                ende_sichern=einst.get("ende_sichern") == "ja",
                ueberfahren=_z(uf) if isinstance(uf, (int, float)) else UEBERFAHREN,
                maschine=m or None)


TEIL = "teil_schneiden"      # Eingaben: Vorgaben je Teil (Patrick 16.11.2026: je Teil ein-/aus-/umstellen)
TEIL_FELDER = ("abfall", "ende_abfall", "ende_sichern")


def mit_teil(rg, e):
    """Regel mit den Vorgaben des Teils (e['teil_schneiden']): abfall = Mikrostege/Zerschneiden (Art für große
    Ausschnitte) oder frei fallen (kein Sichern); ende_abfall ja/nein (Abfallschnitte an kritischen Enden; ja bei
    Einstellung 0 = 20 mm); ende_sichern ja/nein. Leer = Einstellung. Eine Vorgabe der Kontur geht vor."""
    rg = dict(rg or regel())
    t = (e or {}).get(TEIL) if isinstance((e or {}).get(TEIL), dict) else {}
    if not t or rg.get("_teil"):
        return rg
    rg["_teil"] = True
    if t.get("abfall") in ABFALL_ARTEN:
        rg["abfall_art"], rg["teil_abfall"] = t["abfall"], t["abfall"]
    elif t.get("abfall") == FREI:
        rg["teil_abfall"] = FREI
    if t.get("ende_abfall") == "nein":
        rg["ende_abfall_ab"] = 0.0
    elif t.get("ende_abfall") == "ja" and not rg.get("ende_abfall_ab"):
        rg["ende_abfall_ab"] = ENDE_ABFALL_AB
    if t.get("ende_sichern") in ("ja", "nein"):
        rg["ende_sichern"] = t["ende_sichern"] == "ja"
    return rg


def masse(z):
    """(Länge, Breite) des Abfalls einer Konturzeile [mm]: Hüllrechteck des Umrisses (skizze.umriss_kontur), längere
    Seite zuerst; Lochfeld je Loch; None ohne Maße."""
    from . import skizze as sk
    z = z or {}
    if z.get("art") == "Lochfeld":
        d_, l_ = _z(z.get("d")), _z(z.get("lang"))
        return (max(d_, l_), d_) if d_ > 0 else None
    if z.get("art") in ("Bohrung",) and _z(z.get("d")) > 0:
        return _z(z.get("d")), _z(z.get("d"))
    try:
        pts = sk.umriss_kontur(z)
    except (ValueError, TypeError, KeyError, ZeroDivisionError):
        pts = None
    if not pts or len(pts) < 3:
        return None
    a = max(p[0] for p in pts) - min(p[0] for p in pts)
    b = max(p[1] for p in pts) - min(p[1] for p in pts)
    return (max(a, b), min(a, b)) if a > 0 and b > 0 else None


def anfahr_basis(rg, wand):
    """Anfahrweg ohne Prüfung der Größe [mm]: fest oder Wandstärke + Zugabe, 0 = keiner."""
    if rg.get("anfahr_fest"):
        return rg["anfahr_fest"]
    return _z(wand) + rg["anfahr_zuschlag"] if rg.get("anfahr_zuschlag") is not None else 0.0


def anfahrweg(z, wand, rg=None):
    """Anfahrweg einer Innenkontur [mm]: Maschinenfeld 'anfahrweg' (fest) oder Wandstärke + Zuschlag; 0 =
    Punktanfahrt, wenn er nicht in die Kontur passt (halbe Breite des Abfalls kleiner) oder ohne Abfall (Gravur,
    Schlitz, Ausklinkung)."""
    rg = rg or regel()
    if (z or {}).get("art") in OHNE_ABFALL:
        return 0.0
    weg = anfahr_basis(rg, wand)
    mm = masse(z)
    if weg <= 0 or mm is None or mm[1] / 2 < weg - 1e-9:
        return 0.0
    return weg


def abfall(z, rg=None, umfang=None):
    """Was mit dem Abfall einer Innenkontur geschieht: dict(art (Mikrostege, Zerschneiden oder None), stege (Anzahl),
    schnitte [(Anzahl, Länge je Schnitt [mm], längs)]). Eigenschaft 'abfall' der Kontur geht vor (frei fallen = nichts),
    sonst Einstellung ab Länge abfall_ab. Mikrostege gleichmäßig: einer je angefangene 2 × abfall_ab Umfang, mindestens
    2; eine eingetragene Anzahl Mikrostege gilt. Zerschneiden: so wenige Querschnitte wie nötig, damit kein Stück länger
    als abfall_ab ist (Schlitz 200 × 30 bei 80 mm: 2 Schnitte je 30 mm)."""
    rg = rg or regel()
    z = z or {}
    n_hand = max(0, int(_z(z.get("mikrostege"))))
    wahl = z.get("abfall") or ""
    leer = dict(art=None, stege=0, schnitte=[])
    if n_hand:
        return dict(leer, art=MIKROSTEGE, stege=n_hand)
    if wahl == FREI or z.get("art") in OHNE_ABFALL or (not wahl and rg.get("teil_abfall") == FREI):
        return leer
    mm = masse(z)
    g = rg["abfall_ab"]
    if mm is None or g <= 0 or (mm[0] <= g + 1e-9 and wahl not in ABFALL_ARTEN):
        return leer
    art = wahl if wahl in ABFALL_ARTEN else rg["abfall_art"]
    lang, quer = mm
    if art == MIKROSTEGE:
        u = umfang if umfang else 2 * (lang + quer)
        teilung = rg.get("steg_abstand") or 2 * g
        return dict(leer, art=MIKROSTEGE, stege=max(2, math.ceil(u / teilung - 1e-9)))
    schnitte = []
    n_l = max(0, math.ceil(lang / g - 1e-9) - 1)
    if n_l:
        schnitte.append((n_l, quer, False))
    n_q = max(0, math.ceil(quer / g - 1e-9) - 1)
    if n_q:
        schnitte.append((n_q, lang, True))
    return dict(leer, art=ZERSCHNEIDEN, schnitte=schnitte) if schnitte else leer


def zerschneiden_mm(z, rg=None):
    """(Anzahl Schnitte, Schnittlänge [mm]) zum Zerschneiden des Abfalls einer Konturzeile je Kontur."""
    a = abfall(z, rg)
    if a["art"] != ZERSCHNEIDEN:
        return 0, 0.0
    return sum(n for n, _, _ in a["schnitte"]), sum(n * lg for n, lg, _ in a["schnitte"])


def mikrostege_n(z, rg=None):
    """Mikrostege einer Konturzeile je Kontur (Patrick 16.11.2026: nach jedem Steg setzt der Laser im vollen Material
    neu an = neuer Einstich)."""
    a = abfall(z, rg)
    return a["stege"] if a["art"] == MIKROSTEGE else 0


def zulaessig(weg, pos, fenster):
    """True, wenn in der Folge weg (Knoten) hinter keinem Knoten unbearbeitete Knoten mehr als fenster [mm] zurück
    liegen (pos(i) = Lage längs [mm]; Patrick 17.11.2026 „100 mm darf keine unbearbeitete Geometrie liegen“)."""
    if not fenster or pos is None:
        return True
    rest = math.inf
    for i in reversed(weg):
        if rest < pos(i) - fenster - 1e-9:
            return False
        rest = min(rest, pos(i))
    return True


DREH_VORRANG = 1.0e4        # Kosten je Drehung des Rohrs zwischen zwei Konturen: mehr als jeder Leerweg (s bzw. mm)
GENAU_BIS = 7               # bis zu so vielen Konturen alle Folgen durchprobieren (5.040), darüber Näherung


def gedreht(w0, w1):
    """True, wenn das Rohr zwischen den Drehwinkeln w0 und w1 [°] dreht (mehr als 1°; None = Lage unbekannt)."""
    return w0 is not None and w1 is not None and abs((w1 - w0 + 180.0) % 360.0 - 180.0) > 1.0


def tour(n, kosten, start=None, ende=None, pos=None, fenster=None, bereit=None, genau=False):
    """Reihenfolge der Knoten 0 … n−1 mit kleinen Gesamtkosten (nächster Nachbar, dann 2-opt): kosten(i, j) zwischen
    Knoten, start(j) vom Anfang zum Knoten, ende(i) vom Knoten zum Ende (None = 0). Mit pos(i) (Lage längs [mm]) und
    fenster [mm]: nie mehr als fenster hinter dem Kopf unbearbeitete Knoten lassen (zulaessig). bereit(j, frei):
    Knoten j darf erst, wenn das für die noch freien Knoten gilt (z. B. langer Ausschnitt nach den Konturen daneben).
    genau: bis GENAU_BIS Knoten alle zulässigen Folgen durchprobieren (sicher die beste statt Näherung)."""
    if n <= 1:
        return list(range(n))
    s = start or (lambda j: 0.0)
    e = ende or (lambda i: 0.0)
    eng = bool(fenster) and pos is not None

    def erlaubt(j, frei):       # nach j darf kein freier Knoten mehr als fenster zurückliegen
        if bereit is not None and not bereit(j, frei):
            return False
        return not eng or all(pos(u) >= pos(j) - fenster - 1e-9 for u in frei if u != j)

    def geht(w):
        if eng and not zulaessig(w, pos, fenster):
            return False
        return bereit is None or all(bereit(w[k], set(w[k:])) for k in range(len(w)))
    if bereit is not None and not any(erlaubt(j, set(range(n))) for j in range(n)):
        bereit = None           # Vorgaben widersprechen sich: ohne Vorrang
    frei, weg = set(range(n)), []
    def wahl(key):
        ok_ = [j for j in frei if erlaubt(j, frei)]
        return min(ok_ or frei, key=key)
    akt = wahl(lambda j: (s(j), j))
    while True:
        weg.append(akt)
        frei.discard(akt)
        if not frei:
            break
        akt = wahl(lambda j, a=akt: (kosten(a, j), j))
    if n > 300:
        return weg
    if genau and n <= GENAU_BIS:    # wenige Konturen: die beste Folge sicher finden (Patrick 30.11.2026, Drehungen)
        import itertools
        best = None
        for w in itertools.permutations(range(n)):
            if (eng or bereit is not None) and not geht(list(w)):
                continue
            t = s(w[0]) + sum(kosten(a_, b_) for a_, b_ in zip(w, w[1:])) + e(w[-1])
            if best is None or t < best[0] - 1e-9:
                best = (t, list(w))
        if best is not None:
            return best[1]

    def c(i, j):        # Kante zwischen Position i und j; −1 = Anfang, n = Ende (Kosten symmetrisch)
        if i < 0:
            return s(weg[j])
        if j >= n:
            return e(weg[i])
        return kosten(weg[i], weg[j])
    besser, runden = True, 0
    while besser and runden < 50:
        besser, runden = False, runden + 1
        for i in range(0, n - 1):
            for k in range(i + 1, n):
                alt = c(i - 1, i) + c(k, k + 1)
                neu = (s(weg[k]) if i == 0 else kosten(weg[i - 1], weg[k])) + \
                    (e(weg[i]) if k == n - 1 else kosten(weg[i], weg[k + 1]))
                if neu + 1e-9 < alt:
                    probe = weg[:i] + weg[i:k + 1][::-1] + weg[k + 1:]
                    if (eng or bereit is not None) and not geht(probe):
                        continue
                    weg[:] = probe
                    besser = True
    return weg


def zuege(netz, blech=False):
    """Linienzüge je Merkmal aus dem Netz der 3D-Ansicht: {Merkmal-ID: [[(x, y, z), …], …]} (Konturen, Gravuren,
    Enden; Blech: je Kontur nur die obere Seite, Außenkontur aus geo['aussen'])."""
    out = {}
    kennung = (netz or {}).get("li") or {}
    for art, liste in ((netz or {}).get("l") or {}).items():
        if art not in ("K", "G", "EA", "EB"):
            continue
        ids = kennung.get(art) or []
        for nr, zug in enumerate(liste):
            kn = ids[nr] if nr < len(ids) else None
            if not kn:
                continue
            pk = [tuple(zug[i:i + 3]) for i in range(0, len(zug) - 2, 3)]
            if len(pk) >= 2:
                out.setdefault(kn, []).append(pk)
    geo = (netz or {}).get("geo") or {}
    if blech and geo.get("zuege"):      # blech3d: je Kontur die Züge der oberen Seite
        out = {kn: [list(pk) for pk in zz] for kn, zz in geo["zuege"].items()}
    elif blech:     # ohne: jede Kontur oben und unten (Text-Gravur nur oben) -> die obere
        for kn, zz in out.items():
            if len(zz) % 2 == 0 and len(zz) >= 2 and all(len(zz[i]) == len(zz[i + 1]) for i in range(0, len(zz), 2)):
                out[kn] = zz[0::2]
    if blech:
        a = geo.get("aussen")
        if a and len(a) >= 2:
            out[AUSSEN] = [[tuple(p) for p in a]]
    return out


def _laenge(pk):
    return sum(math.dist(a, b) for a, b in zip(pk, pk[1:]))


def punkt_bei(pk, s):
    """Punkt auf dem Linienzug pk nach der Bogenlänge s (über das Ende hinaus: weiter von vorn, geschlossen)."""
    lg = _laenge(pk)
    if lg <= 0:
        return pk[0]
    s %= lg
    for a, b in zip(pk, pk[1:]):
        d = math.dist(a, b)
        if s <= d and d > 0:
            t = s / d
            return tuple(a[i] + t * (b[i] - a[i]) for i in range(3))
        s -= d
    return pk[-1]


def _stueck(pk, s0, s1, n=6):
    return [punkt_bei(pk, s0 + (s1 - s0) * k / n) for k in range(n + 1)]


def _naechste(pk, q):
    """Bogenlänge des Punkts auf pk, der q am nächsten liegt."""
    beste, s, ab = (None, 0.0), 0.0, None
    for a, b in zip(pk, pk[1:]):
        d = math.dist(a, b)
        if d > 0:
            t = max(0.0, min(1.0, sum((q[i] - a[i]) * (b[i] - a[i]) for i in range(3)) / (d * d)))
            p = tuple(a[i] + t * (b[i] - a[i]) for i in range(3))
            w = math.dist(p, q)
            if ab is None or w < ab:
                ab, beste = w, (p, s + t * d)
        s += d
    return beste[1]


def _naechste_seite(pk, q, profil=None):
    """Bogenlänge des Punkts auf pk, der q am nächsten liegt, ohne dass das Rohr zwischen q und ihm dreht (Patrick
    30.11.2026 „so wenig Drehungen wie nötig“): Kasten- und offene Profile auf derselben Fläche wie q, Rundrohr beim
    selben Winkel. Gibt es keinen solchen Punkt, der mit der kleinsten Drehung, dann der nächste."""
    wq = lage(q, profil)[1]
    beste, s = None, 0.0
    for a, b in zip(pk, pk[1:]):
        d = math.dist(a, b)
        if d > 0:
            n = max(1, int(math.ceil(d / 0.5)))
            for k in range(n + 1):
                p = tuple(a[i] + (b[i] - a[i]) * k / n for i in range(3))
                dw = abs((lage(p, profil)[1] - wq + 180.0) % 360.0 - 180.0)
                key = (0 if dw <= 1.0 else math.ceil(dw), math.dist(p, q))
                if beste is None or key < beste[0]:
                    beste = (key, s + d * k / n)
        s += d
    return beste[1] if beste else 0.0


def einstich_mitte(pk, laenge):
    """Bogenlänge des Einstichs einer Rohrkontur (Patrick 16.11.2026): mittig auf der Kontur (wo der Umriss die Linie
    längs durch ihre Mitte kreuzt) und von diesen Stellen die mit dem kleinsten Abstand zum nächsten Rohrende."""
    lg = _laenge(pk)
    if lg <= 0 or len(pk) < 3:
        return 0.0
    c = _mitte([pk])
    wc = math.atan2(c[1], -c[0])

    def quer(p):        # Abstand von der Mittellinie am Umfang, mit Vorzeichen
        return math.hypot(p[0], p[1]) * ((math.atan2(p[1], -p[0]) - wc + math.pi) % (2 * math.pi) - math.pi)
    L = _z(laenge)

    def ende_ab(p):
        return min(p[2], L - p[2]) if L > 0 else p[2]
    kreuz, s = [], 0.0
    for a, b in zip(pk, pk[1:]):
        d = math.dist(a, b)
        qa, qb = quer(a), quer(b)
        if d > 0 and qa * qb <= 0 and qa != qb:
            t = qa / (qa - qb)
            p = tuple(a[i] + t * (b[i] - a[i]) for i in range(3))
            kreuz.append((ende_ab(p), s + t * d))
        s += d
    if kreuz:
        return min(kreuz)[1]
    proben = [(abs(quer(punkt_bei(pk, lg * k / 144))), lg * k / 144) for k in range(144)]
    return min(proben)[1]


def ende_zug(linien):
    """Ganzer Schnitt eines Rohrendes als ein Linienzug: das Netz liefert ein Ende mit Nasen, Freistichen oder
    Schlitz in mehreren Stücken (dazwischen sitzen die Konturen „Teil von Ende“); die Stücke werden an ihren
    nächsten Enden aneinandergehängt, die Lücken gerade überbrückt (Patrick 30.11.2026: beim Flachoval mit Schlitz
    bis zum Ende wurde nur das erste Stück von 5 mm angesehen, der Abfall im Schlitz blieb ganz). Ein Stück oder
    ein schon geschlossenes erstes Stück: wie es ist."""
    stuecke = [list(pk) for pk in linien or () if pk and len(pk) >= 2]
    if not stuecke:
        return []
    if len(stuecke) == 1 or math.dist(stuecke[0][0], stuecke[0][-1]) < 1e-6:
        return stuecke[0]           # geschlossener Schnitt rundum (weitere Linien: Nasen der Steckverbindung)
    zug = stuecke.pop(0)
    while stuecke:
        ende = zug[-1]
        k, rueck = min(((i, r) for i in range(len(stuecke)) for r in (False, True)),
                       key=lambda x: math.dist(ende, stuecke[x[0]][-1 if x[1] else 0]))
        pk = stuecke.pop(k)
        zug += pk[::-1] if rueck else pk
    return zug


def ende_teile(e, zz):
    """Konturzeilen, die zum Schnitt eines Endes gehören: {ENDE_A/ENDE_B: [Zeile, …]} für Konturen mit 'ende_teil'
    (STEP-Import: Schnitt vom Ende ins Teil und zurück, z. B. Freistich an einer Nase), wenn das Ende im Netz in
    Stücken liegt (zz = zuege()). Sie werden mit dem Ende in einem Zug geschnitten: kein eigener Schritt, kein
    Leerweg, kein Kopfheben (Patrick 30.11.2026)."""
    out = {}
    for j, z in enumerate((e or {}).get("konturen") or ()):
        mid = {"A": ENDE_A, "B": ENDE_B}.get(z.get("ende_teil") if isinstance(z, dict) else None)
        linien = zz.get(mid) if mid else None
        if not linien or not zz.get(f"kontur:{j}"):
            continue
        if len(linien) > 1 and math.dist(linien[0][0], linien[0][-1]) >= 1e-6:
            out.setdefault(mid, []).append(j)
    return out


def ende_sonder(es):
    """Ende mit gemessenem Umriss (Sonderanschnitt aus der STEP): kann kritischen Abfall haben. Gerade Enden und
    Gehrungen nicht (Gehrungen liegen im Schnittplan ineinander, dazwischen nur der Teileabstand)."""
    if not isinstance(es, dict):
        return False
    return bool(es.get("umriss") and not _z(es.get("winkel"))) or bool(_z(es.get("sattel"))) or bool(es.get("gegen"))


def ende_abfall(pk, mid, rg, wand=0.0, n_proben=360):
    """Abfallschnitte eines kritischen Endes (Rohr, Achse z; Patrick 16.11.2026: quer am Umfang durch den Abfall):
    ist das Ende tiefer als rg['ende_abfall_ab'], laufen Schnitte quer zur Achse rund um das Rohr durch den Abfall
    zwischen Ende und der Ebene an seiner tiefsten Stelle, gleich verteilt über die Tiefe, so dass kein Stück
    länger als abfall_ab ist (mindestens einer). Jeder Querschnitt läuft von Endschnitt zu Endschnitt, nur wo Abfall
    ist; das Stück zwischen Querschnitt und Ende ist damit ganz frei. Mit ende_sichern hält je Querschnitt ein
    Mikrosteg in seiner Mitte den Abfall am Reststück: der Endschnitt bleibt ganz, das Teil fällt zu 100 % ab, nur
    der Abfall hängt und kippt nicht gegen den Kopf. Ergebnis dict(schnitte [[Punkte]] (Linienzüge), mm,
    stege [[Punkte]], tiefe) oder None."""
    if not pk or len(pk) < 3 or mid not in (ENDE_A, ENDE_B):
        return None
    zs = [p[2] for p in pk]
    tiefe = max(zs) - min(zs)
    grenze = rg.get("ende_abfall_ab") or 0.0
    if grenze <= 0 or tiefe < grenze - 1e-9:
        return None
    ebene = min(zs) if mid == ENDE_A else max(zs)
    richtung = 1.0 if mid == ENDE_A else -1.0          # von der Ebene zum Teil hin
    lg = _laenge(pk)
    g = rg.get("abfall_ab") or ABFALL_AB
    b = steg_breite(rg, wand)
    proben = [punkt_bei(pk, lg * k / n_proben) for k in range(n_proben)]
    n = max(1, math.ceil(tiefe / g - 1e-9) - 1)
    schnitte, mm, stege = [], 0.0, []
    for i in range(n):
        h = tiefe * (i + 1) / (n + 1)       # Abstand des Querschnitts von der Ebene
        zc = ebene + richtung * h
        drin = [abs(p[2] - ebene) > h + 1e-6 for p in proben]      # dort liegt Abfall auf Höhe zc
        if not any(drin):
            continue
        k0 = drin.index(False) if not all(drin) else 0
        zug, zuege_ = [], []
        for j in range(n_proben + (0 if all(drin) else 1)):
            k = (k0 + j) % n_proben
            if drin[k]:
                zug.append((proben[k][0], proben[k][1], zc))
            elif zug:
                zuege_.append(zug)
                zug = []
        if zug:
            if all(drin):
                zug.append(zug[0])          # rund um das Rohr: geschlossen
            zuege_.append(zug)
        for zg in zuege_:
            if len(zg) < 2:
                continue
            lz = _laenge(zg)
            schnitte.append(zg)
            mm += lz
            if rg.get("ende_sichern") and lz > b:
                stege.append(_stueck(zg, lz / 2 - b / 2, lz / 2 + b / 2, 2))
    for zg in _schlitz_muendung(proben, ebene, tiefe, grenze, tiefe / (n + 1), mid):
        # langer Schlitz bis zum Ende (Patrick 30.11.2026): zusätzlich ein Trennschnitt direkt an seiner Mündung,
        # sonst hängt das letzte Stück Abfall am Rest der Stange
        lz = _laenge(zg)
        schnitte.append(zg)
        mm += lz
        if rg.get("ende_sichern") and lz > b:
            stege.append(_stueck(zg, lz / 2 - b / 2, lz / 2 + b / 2, 2))
    if not schnitte:
        return None
    return dict(schnitte=schnitte, mm=mm, stege=stege, tiefe=tiefe)


FLANKE_STEIL = 3.0          # Flanke eines Schlitzes: mindestens 3 mm längs je mm quer (rund 72°); Sattel bleibt darunter
MUENDUNG_ABSTAND = 5.0      # mm: so weit muss die Mündung eines Schlitzes vor dem ersten Querschnitt liegen


def _schlitz_muendung(proben, ebene, tiefe, grenze, h1, mid):
    """Trennschnitte an der Mündung von Schlitzen eines Rohrendes: [[Punkte]]. Ein Schlitz ist ein Stück des
    Endschnitts, das tiefer als der erste Querschnitt (h1 ab der Ebene) ins Teil läuft, nicht rund um das Rohr geht
    und an beiden Seiten eine Flanke längs zum Rohr hat. Die Mündung liegt am oberen Ende der Flanken (der tieferen
    von beiden); der Schnitt läuft dort von Flanke zu Flanke über den Schlitz, genau auf seiner Außenkante. Kein
    Schnitt, wenn der Schlitz ab der Mündung flacher ist als die Grenze 'ende_abfall_ab' oder die Mündung näher als
    5 mm am ersten Querschnitt liegt (z. B. Sattel: keine Flanken längs) oder der Schlitz breiter als tief ist
    (breite Ausklinkung)."""
    n = len(proben)
    t = [abs(p[2] - ebene) for p in proben]
    drin = [x > h1 + 1e-6 for x in t]
    if n < 8 or all(drin) or not any(drin):
        return []
    richtung = 1.0 if mid == ENDE_A else -1.0

    def flanke(k, schritt):         # vom Rand des Schlitzes die Flanke hinauf, solange sie längs zum Rohr läuft
        for _ in range(n):
            j = (k + schritt) % n
            dz = t[k] - t[j]
            quer = math.hypot(proben[k][0] - proben[j][0], proben[k][1] - proben[j][1])
            if drin[j] or dz <= 0 or dz < FLANKE_STEIL * quer:
                break
            k = j
        return k
    out = []
    k0 = drin.index(False)
    k = 0
    while k < n:
        i = (k0 + k) % n
        if not drin[i]:
            k += 1
            continue
        lauf = 0
        while lauf < n and drin[(i + lauf) % n]:
            lauf += 1
        a, e = flanke((i - 1) % n, -1), flanke((i + lauf) % n, 1)
        hm = max(t[a], t[e])
        if h1 - hm >= MUENDUNG_ABSTAND and tiefe - hm >= grenze - 1e-9:
            zc = ebene + richtung * hm
            zug = [(proben[(a + j) % n][0], proben[(a + j) % n][1], zc) for j in range((e - a) % n + 1)
                   if t[(a + j) % n] >= hm - 1e-6]
            zug = [q for j, q in enumerate(zug) if not j or math.dist(q, zug[j - 1]) > 1e-6]
            # nur der lange Schlitz (tiefer als breit); eine breite Ausklinkung bleibt bei den Querschnitten
            if len(zug) >= 2 and max(t[(i + j) % n] for j in range(lauf)) - hm >= _laenge(zug):
                out.append(zug)
        k += lauf
    return out


def reihenfolge(e, art="rohr"):
    """Merkmal-IDs in Schneidfolge (siehe Modulkopf): [(Merkmal-ID, Konturzeile oder None)]."""
    from . import skizze as sk
    konturen = list((e or {}).get("konturen") or ())
    grav, rest = [], []
    if art == "rohr":
        lagen = {}
        for d in sk.lagen(konturen, _z((e or {}).get("laenge")) or 1000.0):
            lagen.setdefault(d["zeile"], d["x"] if d["x"] is not None else 0.0)
        for j, z in enumerate(konturen):
            if not z.get("art"):
                continue
            key = (_z(lagen.get(j)), sk.winkel_aus_text(z.get("seite")) or 0.0, j)
            (grav if z.get("art") in sw.GRAVUREN else rest).append((key, j))
    else:
        for j, z in enumerate(konturen):
            if not z.get("art"):
                continue
            key = (round(_z(z.get("y")), 1), _z(z.get("x")), j)
            (grav if z.get("art") in sw.GRAVUREN else rest).append((key, j))
    auto = [j for _, j in sorted(grav)] + [j for _, j in sorted(rest)]
    fest = sorted(((werte(konturen[j])[0], j) for j in auto if werte(konturen[j])[0]), key=lambda x: x)
    ohne = [j for j in auto if not werte(konturen[j])[0]]
    for platz, j in fest:
        ohne.insert(min(platz - 1, len(ohne)), j)
    mitte = [(f"kontur:{j}", j) for j in ohne]
    if art == "rohr":
        return [(ENDE_A, None)] + mitte + [(ENDE_B, None)]
    return mitte + [(AUSSEN, None)]


def _mitte(pks):
    q = [p for pk in pks for p in pk]
    return tuple(sum(p[i] for p in q) / len(q) for i in range(3))


def abstand(p, q, art="rohr"):
    """Leerweg zwischen zwei Punkten [mm]: Rohr längs (Achse z) plus Bogen um die Achse (der Kopf fährt längs, das
    Rohr dreht), Blech gerade."""
    if art != "rohr":
        return math.dist(p, q)
    wp, wq = math.atan2(p[1], -p[0]), math.atan2(q[1], -q[0])
    dw = abs((wq - wp + math.pi) % (2 * math.pi) - math.pi)
    r = (math.hypot(p[0], p[1]) + math.hypot(q[0], q[1])) / 2
    return abs(q[2] - p[2]) + r * dw


def _schnitt_linien(pk, n, quer=False):
    """n Schnitte quer durch den Abfall innerhalb des Linienzugs pk, gleichmäßig längs seiner langen (quer=True:
    kurzen) Achse: [[a, b]]."""
    if n <= 0 or len(pk) < 3:
        return []
    c = _mitte([pk])
    p0 = max(pk, key=lambda p: math.dist(p, c))
    p1 = max(pk, key=lambda p: math.dist(p, p0))
    u = [p1[i] - p0[i] for i in range(3)]
    lu = math.hypot(*u) or 1.0
    u = [x / lu for x in u]
    if quer:
        def senk(p):
            d = [p[i] - c[i] for i in range(3)]
            t = sum(d[i] * u[i] for i in range(3))
            return [d[i] - t * u[i] for i in range(3)]
        w = senk(max(pk, key=lambda p: math.hypot(*senk(p))))
        lw = math.hypot(*w) or 1.0
        u = [x / lw for x in w]
    ts = [sum((p[i] - c[i]) * u[i] for i in range(3)) for p in pk]
    t0, t1 = min(ts), max(ts)
    out = []
    for k in range(1, n + 1):
        t = t0 + (t1 - t0) * k / (n + 1)
        treff = []
        for a, b, ta, tb in zip(pk, pk[1:], ts, ts[1:]):
            if (ta - t) * (tb - t) <= 0 and ta != tb:
                f = (t - ta) / (tb - ta)
                treff.append(tuple(a[i] + f * (b[i] - a[i]) for i in range(3)))
        if len(treff) >= 2:
            a = treff[0]
            b = max(treff, key=lambda q: math.dist(q, a))
            out.append([a, b])
    return out


def lage(p, profil=None):
    """Netzpunkt (x, y, z) als Lage für dynamik.leerweg_art: (z [mm] längs, Drehwinkel [°], 0° oben, 90° vorne).
    Kasten- und offene Profile: Winkel der Fläche, auf der der Punkt liegt (auf einer Fläche dreht das Rohr nicht)."""
    w = math.degrees(math.atan2(-p[0], p[1])) % 360.0
    if profil and profil.get("form") != "Rundrohr" and _z(profil.get("a")) > 0:
        a = _z(profil.get("a"))
        b = _z(profil.get("b")) or a
        if abs(p[1]) / (b / 2) >= abs(p[0]) / (a / 2):      # Netz: A quer (X), B hoch (Y)
            w = 0.0 if p[1] >= 0 else 180.0
        else:
            w = 90.0 if p[0] < 0 else 270.0
    return p[2], w


def kopf_art(p, q, rg=None, profil=None):
    """Leerweg p → q wie der Laserkopf fährt (dynamik.leerweg_art, Laserzeit Phase 5: Kopf heben bei langen Wegen
    und beim Drehen über eine Kante) mit der Maschine aus rg (regel); None ohne Maschine bzw. Dynamik."""
    from . import dynamik
    m = (rg or {}).get("maschine")
    if not m or not dynamik.aktiv_verfahren(m):
        return None
    try:
        k = dynamik.leerweg_art(lage(p, profil), lage(q, profil), m, profil)
    except Exception:       # unvollständige Maschinendaten: Leerweg in mm
        return None
    return k if k.get("t_s") is not None else None


def _normale(p, profil=None):
    """Richtung, in die der Kopf an p abhebt (x, y), Länge 1: Kasten- und offene Profile Normale der Fläche (lage),
    Rundrohr bzw. ohne Profil radial."""
    if profil and profil.get("form") != "Rundrohr" and _z(profil.get("a")) > 0:
        w = math.radians(lage(p, profil)[1])
        return -math.sin(w), math.cos(w)
    r = math.hypot(p[0], p[1])
    return (p[0] / r, p[1] / r) if r > 1e-9 else (0.0, 1.0)


def kopf_weg(p, q, ka=None, rg=None, profil=None, n=24):
    """Leerweg des Kopfs von Einstich p zu Einstich q als Linienzug im Netz (Patrick 17.11.2026 „visuell darstellen
    wie der Weg verläuft“, wie ArTube): Kopf heben senkrecht zur Fläche, mit Drehen über die Kante im Bogen um die
    Rohrachse (Höhe Eckradius + Sicherheit), längs geradeaus, senken auf q. Ohne Heben (ka None oder 'kein'):
    Rundrohr im Bogen am Umfang, sonst gerade. Ergebnis dict(punkte, oben (Punkte, an denen der Kopf oben ist))."""
    hub = (ka or {}).get("hub")
    m = (rg or {}).get("maschine") or {}

    def zyl(a, b, k):       # Bogen um die Achse von a nach b (Radius und z linear, kürzere Drehrichtung)
        ra, rb = math.hypot(a[0], a[1]), math.hypot(b[0], b[1])
        wa, wb = math.atan2(a[1], a[0]), math.atan2(b[1], b[0])
        dw = (wb - wa + math.pi) % (2 * math.pi) - math.pi
        out = []
        for i in range(k + 1):
            t = i / k
            r, w = ra + (rb - ra) * t, wa + dw * t
            out.append((r * math.cos(w), r * math.sin(w), a[2] + (b[2] - a[2]) * t))
        return out
    if hub not in ("sprung", "drehen"):
        rund = not profil or profil.get("form") == "Rundrohr"
        if rund and art_dreht(p, q):
            return dict(punkte=zyl(p, q, n), oben=[])
        return dict(punkte=[p, q], oben=[])
    h = _z(ka.get("hoehe_mm")) or _z(m.get("hub_z")) or 5.0
    if hub == "drehen":
        from . import dynamik
        eck = dynamik.eck_radius(profil)
        r_soll = (eck or 0.0) + _z(m.get("hub_sicherheit"))

        def hoch(x):
            nx, ny = _normale(x, profil)
            d = x[0] * nx + x[1] * ny          # Abstand der Fläche von der Achse
            hx = max(_z(m.get("hub_z")), r_soll - d) if eck is not None else h
            return (x[0] + nx * hx, x[1] + ny * hx, x[2])
        pa, qa = hoch(p), hoch(q)
        return dict(punkte=[p] + zyl(pa, qa, n) + [q], oben=[pa, qa])
    nx, ny = _normale(p, profil)
    mx, my = _normale(q, profil)
    pa = (p[0] + nx * h, p[1] + ny * h, p[2])
    qa = (q[0] + mx * h, q[1] + my * h, q[2])
    if art_dreht(p, q):     # Sprung mit Drehen (Rundrohr): oben im Bogen um das Rohr, nicht durch das Material
        return dict(punkte=[p] + zyl(pa, qa, n) + [q], oben=[pa, qa])
    return dict(punkte=[p, pa, qa, q], oben=[pa, qa])


def art_dreht(p, q):
    """True, wenn zwischen p und q das Rohr merklich dreht (mehr als 1°)."""
    wp, wq = math.atan2(p[1], p[0]), math.atan2(q[1], q[0])
    return abs((wq - wp + math.pi) % (2 * math.pi) - math.pi) > math.radians(1.0)


def _kosten(art, rg=None, profil=None):
    """Kosten des Leerwegs zwischen zwei Netzpunkten für tour: mit Maschine und Dynamik die Zeit wie der Kopf fährt
    (dynamik.leerweg_s), sonst der Weg [mm] (abstand)."""
    if art == "rohr" and kopf_art((0.0, 1.0, 0.0), (0.0, 1.0, 1.0), rg, profil) is not None:
        # bei gleicher Zeit (Weg läuft während des Drehens mit) der kürzere Weg: 0,1 ms je mm
        return lambda p, q: kopf_art(p, q, rg, profil)["t_s"] + 1e-4 * abstand(p, q, art)
    return lambda p, q: abstand(p, q, art)


def _dreht(profil=None):
    """dreht(p, q) für _optimiert: True, wenn das Rohr zwischen den Netzpunkten p und q dreht (Kasten- und offene
    Profile: andere Fläche; Rundrohr: anderer Winkel)."""
    return lambda p, q: gedreht(lage(p, profil)[1], lage(q, profil)[1])


def schritte(e, netz, art="rohr", zeiten=None, rg=None, wand=None, optimieren=True, profil=None):
    """Schritte der Schneidvorschau: [dict(nr, mid, text, punkte (Linienzüge), start (Einstich), anfahrt (Linie vom
    Einstich auf dem Abfall zur Kontur oder None = Punktanfahrt), anfahr_mm, stege [[Punkte]], schnitte [[a, b]]
    (Abfall zerschneiden), abfall (Art), s (Zeit [s] oder None), leer (Leerweg vom vorigen Einstich [mm]), gravur,
    trenn)]. trenn True: der Schritt ist ein Abfallschnitt (eigener Einstich, direkt vor seiner Kontur bzw. seinem
    Ende; punkte = der Schnitt); der Schritt der Kontur nennt die Schnitte weiter in schnitte.
    zeiten = {Merkmal-ID: Sekunden}, rg = regel(), wand = Wand- bzw. Blechdicke [mm]. optimieren: Reihenfolge mit
    kürzesten Leerwegen (Gravuren zuerst, Konturen dazwischen, Endschnitt bzw. Außenkontur zuletzt; Konturen mit Platz
    stehen an ihrem Platz), sonst Ende A nach B wie reihenfolge(). Mit Maschine in rg (Dynamik) und profil
    zählt die Zeit des Leerwegs wie der Kopf fährt (dynamik.leerweg_s) statt der Millimeter; je Schritt dann hub
    ('kein' | 'sprung' | 'drehen'), hub_mm (Höhe) und leer_s (Zeit [s]) des Leerwegs vom vorigen Einstich; Rohr: kopf
    = kopf_weg (Linienzug des Leerwegs)."""
    rg = mit_teil(rg, e)
    if wand is None:
        wand = _z((e or {}).get("dicke"))
    zz = zuege(netz, blech=art != "rohr")
    konturen = list((e or {}).get("konturen") or ())
    einheiten = []
    mit_ende = ende_teile(e, zz) if art == "rohr" else {}
    im_ende = {j for js in mit_ende.values() for j in js}
    for mid, j in reihenfolge(e, art):
        linien = zz.get(mid)
        if not linien or j in im_ende:
            continue
        if mid in mit_ende:         # Konturen „Teil von Ende“ gehören zum Schnitt des Endes (kein eigener Einstich)
            linien = list(linien) + [pk for k_ in mit_ende[mid] for pk in zz.get(f"kontur:{k_}") or ()]
        z = konturen[j] if j is not None else ((e or {}).get("aussen_schneiden") or {}) if mid == AUSSEN else {}
        gravur = j is not None and z.get("art") in sw.GRAVUREN
        if mid in (ENDE_A, ENDE_B):     # Ende in Stücken (Nasen, Schlitz bis zum Ende): ein Schnitt rundum
            linien = [ende_zug(linien)]
        if mid in (ENDE_A, ENDE_B, AUSSEN):
            linien = linien[:1]
            text = {ENDE_A: "Anfangsschnitt (Ende A)", ENDE_B: "Endschnitt (Ende B, trennt ab)",
                    AUSSEN: "Außenkontur (trennt ab)"}[mid]
        else:
            text = _text(z)
        teile = [linien] if gravur else [[pk] for pk in linien]
        for k, pks in enumerate(teile):
            einheiten.append(dict(mid=mid, j=j, z=z, pks=pks, gravur=gravur, k=k, n=len(teile), text=text,
                                  mitte=_mitte(pks)))
    if optimieren and einheiten:
        einheiten = _optimiert(einheiten, art, _kosten(art, rg, profil),
                               (rg or {}).get("ueberfahren") if art == "rohr" else None,
                               _dreht(profil) if art == "rohr" else None)
    out, vorher = [], None
    for x in einheiten:
        mid, z, pks, gravur = x["mid"], x["z"], x["pks"], x["gravur"]
        pk = pks[0]
        lg = _laenge(pk)
        _, an, _, b = werte(z)
        b = steg_breite(rg, wand, z)
        if an is not None:
            s0 = lg * an / 100.0
        elif art == "rohr" and x["j"] is not None and not gravur:
            s0 = einstich_mitte(pk, _z((e or {}).get("laenge")) or max(p[2] for p in pk))
        elif art == "rohr" and mid == ENDE_A and len(einheiten) > 1 and einheiten[0] is x:
            # Anfangsschnitt: Einstich auf der Seite der ersten Kontur, danach dreht das Rohr nicht
            s0 = _naechste_seite(pk, einheiten[1]["mitte"], profil)
        elif art == "rohr" and vorher is not None and mid == ENDE_B:
            s0 = _naechste_seite(pk, vorher, profil)     # Endschnitt: auf der Seite der letzten Kontur
        elif vorher is not None and not gravur and mid != ENDE_A:
            s0 = _naechste(pk, vorher)
        else:
            s0 = 0.0
        start = punkt_bei(pk, s0)
        innen = x["j"] is not None and not gravur
        af = abfall(z, rg) if innen or mid == AUSSEN else dict(art=None, stege=0, schnitte=[])
        if (mid == AUSSEN or art != "rohr") and not _z(z.get("mikrostege")) and not z.get("abfall") and \
                not (mid != AUSSEN and rg.get("teil_abfall") in ABFALL_ARTEN):
            af = dict(art=None, stege=0, schnitte=[])        # Blech: fällt durch den Rost, Stege nur von Hand
        n = af["stege"]
        stege = []
        if n and lg > 0:
            for i in range(n):
                sm = s0 + lg * (i + 0.5) / n
                stege.append(_stueck(pk, sm - b / 2, sm + b / 2, 2))
        schnitte = []
        for n_s, _, quer in af["schnitte"]:
            schnitte += _schnitt_linien(pk, n_s, quer)
        ea = ende_abfall(pk, mid, rg, wand) if art == "rohr" and mid in (ENDE_A, ENDE_B) and \
            ende_sonder((e or {}).get(mid[-1])) else None
        if ea:
            schnitte += ea["schnitte"]
            stege += ea["stege"]
        weg = anfahrweg(z, wand, rg) if innen else (
            anfahr_basis(rg, wand) if mid == AUSSEN else 0.0)
        anfahrt = None
        if weg > 0:
            c = x["mitte"]
            d = [c[i] - start[i] for i in range(3)]
            ld = math.hypot(*d)
            if ld > 1e-9:
                f = (min(weg, ld) if innen else -weg) / ld
                anfahrt = [tuple(start[i] + f * d[i] for i in range(3)), start]
        # Patrick 30.11.2026 21:49 UTC: jeder Abfallschnitt ist ein eigener Schritt der Schneidfolge (eigener
        # Einstich, eigener Leerweg), direkt vor seiner Kontur: der Abfall ist zerteilt, bevor die Kontur ihn
        # freischneidet. Mikrostege nicht: sie werden mit der Kontur geschnitten und zählen nur als Einstich.
        for k_t, zug in enumerate(schnitte):
            kt = kopf_art(vorher, zug[0], rg, profil) if vorher is not None and art == "rohr" else None
            out.append(dict(nr=len(out) + 1, mid=mid, trenn=True, punkte=[zug], start=zug[0], anfahrt=None,
                            text=f"Abfallschnitt {k_t + 1} von {len(schnitte)} ({x['text']})", anfahr_mm=0.0,
                            stege=[], schnitte=[], abfall=None, s=None, gravur=False, stege_n=0, steg_breite=b,
                            ende_n=0, leer=abstand(vorher, zug[0], art) if vorher is not None else 0.0,
                            hub=kt["hub"] if kt else None, hub_mm=kt["hoehe_mm"] if kt else 0.0,
                            kopf=kopf_weg(vorher, zug[0], kt, rg, profil) if vorher is not None and art == "rohr"
                            else None, leer_s=kt["t_s"] if kt else None, lang=False))
            vorher = zug[-1]        # offener Schnitt: der Kopf steht danach an seinem Ende
        if schnitte and art == "rohr" and mid == ENDE_B and an is None:
            s0 = _naechste_seite(pk, vorher, profil)     # Endschnitt: nach dem letzten Abfallschnitt ohne Drehen
            start = punkt_bei(pk, s0)
        ka = kopf_art(vorher, start, rg, profil) if vorher is not None and art == "rohr" else None
        t_mid = (zeiten or {}).get(mid)
        if mid in mit_ende and isinstance(t_mid, (int, float)):
            t_mid += sum(t for t in ((zeiten or {}).get(f"kontur:{k_}") for k_ in mit_ende[mid])
                         if isinstance(t, (int, float)))
        tx = x["text"] if x["n"] == 1 else f"{x['text']} ({x['k'] + 1} von {x['n']})"
        out.append(dict(nr=len(out) + 1, mid=mid, text=tx, punkte=pks, start=start, anfahrt=anfahrt,
                        anfahr_mm=weg if anfahrt else 0.0, stege=stege, schnitte=schnitte, abfall=af["art"],
                        s=(t_mid / x["n"]) if isinstance(t_mid, (int, float)) else None,
                        leer=abstand(vorher, start, art) if vorher is not None else 0.0, gravur=gravur,
                        stege_n=(n if stege else 0) + (len(ea["stege"]) if ea else 0), steg_breite=b,
                        ende_n=len(ea["schnitte"]) if ea else 0,
                        hub=ka["hub"] if ka else None, hub_mm=ka["hoehe_mm"] if ka else 0.0,
                        kopf=kopf_weg(vorher, start, ka, rg, profil) if vorher is not None and art == "rohr" else None,
                        leer_s=ka["t_s"] if ka else None,
                        lang=art == "rohr" and x["j"] is not None and lang(x, (rg or {}).get("ueberfahren")),
                        trenn=False))
        vorher = start
    return out


def _ausdehnung(x):
    """(z min, z max) [mm] einer Einheit (alle Punkte ihrer Linienzüge)."""
    zs = [p[2] for pk in x["pks"] for p in pk]
    return min(zs), max(zs)


def lang(x, fenster):
    """True, wenn die Einheit längs weiter reicht als fenster (langer Ausschnitt, Patrick 17.11.2026: „Wenn lange
    Ausschnitte dann diese nach den anderen Konturen, dort darf dann darüber gefahren werden … nur Hinweis“)."""
    if not fenster:
        return False
    a, b = _ausdehnung(x)
    return b - a > fenster + 1e-9


def _lage_laengs(x, fenster):
    """Lage längs für das Fenster: lange Ausschnitte an ihrem Ende zu Ende B (nach den Konturen daneben), sonst
    die Mitte."""
    return _ausdehnung(x)[1] if lang(x, fenster) else x["mitte"][2]


def _optimiert(einheiten, art, kosten=None, fenster=None, dreht=None):
    """Einheiten in Schneidfolge mit kurzen Leerwegen (tour, kosten(p, q) zwischen Netzpunkten, ohne: abstand): Anfang (Ende A) und Schluss (Ende B, Außenkontur)
    bleiben, Gravuren vor den Konturen, Konturzeilen mit Platz (folge) als Block an ihrem Platz. Mit fenster [mm] (Rohr,
    regel 'ueberfahren'): Gravuren und Konturen in einer Folge, hinter dem Kopf bleibt nichts weiter als fenster
    unbearbeitet. dreht(p, q) (Rohr, Patrick 30.11.2026 „so wenig Drehungen wie nötig bei den jetzigen Regeln“): jede
    Drehung des Rohrs zwischen zwei Konturen kostet mehr als jeder Leerweg (DREH_VORRANG); unter den Folgen mit den
    wenigsten Drehungen gilt die mit den kürzesten Leerwegen. Die Wege vom Anfangs- und zum Endschnitt zählen dabei
    nicht als Drehung (der Schnitt rundum dreht ohnehin)."""
    kopf = [x for x in einheiten if x["mid"] == ENDE_A]
    schluss = [x for x in einheiten if x["mid"] in (ENDE_B, AUSSEN)]
    mitte = [x for x in einheiten if x["mid"] not in (ENDE_A, ENDE_B, AUSSEN)]
    fest = [x for x in mitte if werte(x["z"])[0]]
    frei = [x for x in mitte if not werte(x["z"])[0]]

    mm = lambda p, q: abstand(p, q, art)  # noqa: E731
    k = kosten or mm

    def gruppe(liste, von, nach):
        if not liste:
            return []

        def bereit(j, frei):    # langer Ausschnitt erst, wenn die Konturen in seinem Bereich geschnitten sind
            if not lang(liste[j], fenster):
                return True
            a, b = _ausdehnung(liste[j])
            return not any(a - 1e-9 <= liste[u]["mitte"][2] <= b + 1e-9 for u in frei
                           if u != j and not lang(liste[u], fenster))
        n = len(liste)
        best = None
        for kk in ((k, mm) if kosten else (k,)):     # Zeit-Kosten: auch die mm-Folge prüfen, die schnellere gilt
            d = lambda i, j, kk=kk: kk(liste[i]["mitte"], liste[j]["mitte"]) + (  # noqa: E731
                DREH_VORRANG if dreht and dreht(liste[i]["mitte"], liste[j]["mitte"]) else 0.0)
            s = (lambda j, kk=kk: kk(von, liste[j]["mitte"])) if von is not None else None
            e = (lambda i, kk=kk: kk(liste[i]["mitte"], nach)) if nach is not None else None
            w = tour(n, d, s, e, (lambda i: _lage_laengs(liste[i], fenster)) if fenster else None, fenster,
                     bereit if fenster and any(lang(x, fenster) for x in liste) else None, genau=bool(dreht))
            pk = ([von] if von is not None else []) + [liste[i]["mitte"] for i in w] + \
                ([nach] if nach is not None else [])
            t = sum(k(a, b) for a, b in zip(pk, pk[1:])) + (DREH_VORRANG * sum(
                1 for i, j in zip(w, w[1:]) if dreht(liste[i]["mitte"], liste[j]["mitte"])) if dreht else 0.0)
            if best is None or t < best[0] - 1e-9:
                best = (t, w)
        return [liste[i] for i in best[1]]
    von = kopf[0]["mitte"] if kopf else None
    nach = schluss[0]["mitte"] if schluss else None
    if fenster:     # Fenster längs: Gravuren und Konturen gemeinsam, nichts bleibt weiter als fenster zurück
        folge = gruppe(frei, von, nach)
    else:
        grav = gruppe([x for x in frei if x["gravur"]], von, None)
        rest = [x for x in frei if not x["gravur"]]
        folge = grav + gruppe(rest, grav[-1]["mitte"] if grav else von, nach)
    platz_von = {x["j"]: werte(x["z"])[0] for x in fest}
    for j in sorted(platz_von, key=lambda j: (platz_von[j], j)):
        platz = platz_von[j]
        block = [y for y in fest if y["j"] == j]
        gesehen, pos = set(), len(folge)
        for i, y in enumerate(folge):
            if len(gesehen) >= platz - 1 and y["j"] not in gesehen:
                pos = i
                break
            gesehen.add(y["j"])
        folge[pos:pos] = block
    return kopf + folge + schluss


def _text(z):
    """Kurztext einer Konturzeile: Art und Maße (skizze.kurz), die Art nicht doppelt."""
    from . import skizze as sk
    k, art = sk.kurz(z) or "", z.get("art") or ""
    return k if not art or k.startswith(art) else f"{art} {k}".strip()


def summen(liste, bis=None):
    """(Zeit [s] bis einschließlich Schritt bis (Index; None = alle), Zeit gesamt, Leerweg gesamt [mm]); Zeit ohne
    die Leerwege (die stehen in leer_s)."""
    ges = sum(_z(x.get("s")) for x in liste)
    bis_s = ges if bis is None else sum(_z(x.get("s")) for x in liste[:bis + 1])
    return bis_s, ges, sum(_z(x.get("leer")) for x in liste)


def text_schritt(liste, i):
    """Zeile über dem 3D für Schritt i (Index) bzw. die Übersicht (i None)."""
    from .rechnen import zahl
    bis, ges, leer = summen(liste, i)
    zeit = any(x.get("s") is not None for x in liste)
    leer_s = sum(_z(x.get("leer_s")) for x in liste) if any(x.get("leer_s") is not None for x in liste) else None
    hube = sum(1 for x in liste if x.get("hub") in ("sprung", "drehen"))
    if i is None or not 0 <= i < len(liste):
        n_lang = sum(1 for x in liste if x.get("lang"))
        return (f"Schneidvorschau: {len(liste)} Schritte" + (f" · {zahl(ges, 1)} s" if zeit else "") +
                (f" · Hinweis: {n_lang} lange{'r' if n_lang == 1 else ''} Ausschnitt{'e' if n_lang != 1 else ''} "
                 "zuletzt in ihrem Bereich" if n_lang else "") +
                f" · Leerweg {zahl(leer, 0)} mm" + (f" ({zahl(leer_s, 1)} s" + (
                    f", {hube}× Kopf heben)" if hube else ")") if leer_s is not None else "") +
                " – ◀ ▶ Schritt, ▶▶ Ablauf")
    x = liste[i]
    t = f" · {zahl(x['s'], 1)} s" if x.get("s") is not None else ""
    st = f" · {x['stege_n']} Mikrosteg{'e' if x['stege_n'] != 1 else ''}" if x.get("stege_n") else ""
    if x.get("trenn"):
        st += " · eigener Einstich, zerteilt den Abfall vor der Kontur"
    elif x.get("ende_n"):
        st += (f" · {x['ende_n']} Abfallschnitt{'e' if x['ende_n'] != 1 else ''} am Ende (eigene Schritte davor, je "
               "ein eigener Einstich)")
    elif x.get("schnitte"):
        st += (f" · Abfall in {len(x['schnitte']) + 1} Stücke geschnitten (eigene Schritte davor, je Schnitt ein "
               "eigener Einstich)")
    if x.get("lang"):
        st += " · Hinweis: langer Ausschnitt, nach den Konturen daneben geschnitten, der Kopf fährt darüber"
    if x.get("anfahr_mm"):
        st += f" · Anfahrweg {zahl(x['anfahr_mm'], 1)} mm"
    elif x.get("mid", "").startswith("kontur:") and not x.get("gravur") and not x.get("trenn"):
        st += " · Punktanfahrt"
    lw = f" · Leerweg {zahl(x['leer'], 0)} mm"
    if x.get("leer_s") is not None and i > 0:
        lw += f" in {zahl(x['leer_s'], 2)} s"
        if x.get("hub") == "drehen":
            lw += f", Kopf {zahl(x['hub_mm'], 0)} mm hoch zum Drehen über die Kante"
        elif x.get("hub") == "sprung":
            lw += f", Kopf heben ({zahl(x['hub_mm'], 0)} mm)"
    return (f"Schritt {i + 1} von {len(liste)}: {x['text']}{t}{st}{lw}" +
            (f" · bisher {zahl(bis, 1)} s von {zahl(ges, 1)} s" if zeit else ""))


def tabelle(e, art="rohr", netz=None, rg=None, wand=None):
    """Schneidfolge für das CAM-Paket: [dict(nr, merkmal, art, text, anzahl, anschnitt, anfahrweg, abfall, mikrostege,
    steg_breite)] je Merkmal (Konturzeile, Enden bzw. Außenkontur). Mit Netz in der Folge der Schneidvorschau
    (kürzeste Leerwege), sonst Ende A nach B."""
    rg = mit_teil(rg, e)
    if wand is None:
        wand = _z((e or {}).get("dicke"))
    konturen = list((e or {}).get("konturen") or ())
    folge, enden = [], {}
    if netz:
        for x in schritte(e, netz, art, rg=rg, wand=wand):
            if x["mid"] not in folge:
                folge.append(x["mid"])
            if x.get("ende_n"):
                enden[x["mid"]] = x
    for mid, _ in reihenfolge(e, art):
        if mid not in folge:
            folge.append(mid)
    teil_von = {f"kontur:{j}": m_ for m_, js in (ende_teile(e, zuege(netz)) if netz and art == "rohr" else {}).items()
                for j in js}
    out = []
    for mid in folge:
        j = int(mid.split(":")[1]) if mid.startswith("kontur:") else None
        z = konturen[j] if j is not None else ((e or {}).get("aussen_schneiden") or {}) if mid == AUSSEN else {}
        _, an, _, b = werte(z)
        b = steg_breite(rg, wand, z)
        if j is None:
            text = {ENDE_A: "Anfangsschnitt", ENDE_B: "Endschnitt", AUSSEN: "Außenkontur"}[mid]
            kart, anz = "", 1
            af = dict(art=MIKROSTEGE, stege=int(_z(z.get("mikrostege"))), schnitte=[]) \
                if mid == AUSSEN and _z(z.get("mikrostege")) else dict(art=None, stege=0, schnitte=[])
            weg = anfahr_basis(rg, wand) if mid == AUSSEN else 0.0
        else:
            kart, text = z.get("art") or "", _text(z)
            if mid in teil_von:
                text += f" (mit Ende {teil_von[mid][-1].upper()} geschnitten)"
            anz = int(_z(z.get("anzahl")) or 1)
            af = abfall(z, rg) if art == "rohr" or z.get("abfall") or _z(z.get("mikrostege")) else \
                dict(art=None, stege=0, schnitte=[])
            weg = anfahrweg(z, wand, rg) if kart not in sw.GRAVUREN else 0.0
        if af["art"] == MIKROSTEGE:
            atext = f"{af['stege']} Mikrostege"
        elif af["art"] == ZERSCHNEIDEN:
            k = sum(n for n, _, _ in af["schnitte"])
            atext = f"zerschneiden: {k} Schnitt{'e' if k != 1 else ''}, {k + 1} Stücke"
        else:
            atext = ""
        if mid in enden:        # kritisches Ende: Abfallschnitte, ggf. mit Mikrostegen gesichert
            x = enden[mid]
            atext = f"{x['ende_n']} Abfallschnitt{'e' if x['ende_n'] != 1 else ''}"
            if x["stege_n"]:
                af = dict(af, stege=x["stege_n"])
                atext += f", gesichert mit {x['stege_n']} Mikrosteg{'en' if x['stege_n'] != 1 else ''} (Teil fällt ganz ab)"
        out.append(dict(nr=len(out) + 1, merkmal=mid, art=kart, text=text, anzahl=anz,
                        anschnitt="automatisch" if an is None else f"{an:g} %".replace(".", ","),
                        anfahrweg=("" if kart in sw.GRAVUREN or mid in (ENDE_A, ENDE_B) else
                                   f"{weg:g} mm".replace(".", ",") if weg > 0 else "Punkt"),
                        abfall=atext, mikrostege=af["stege"], steg_breite=b if af["stege"] else None))
    return out


def hat_vorgaben(e):
    """True, wenn eine Kontur oder die Außenkontur Platz, Anschnitt oder Mikrostege vorgibt."""
    zs = list((e or {}).get("konturen") or ()) + [(e or {}).get("aussen_schneiden") or {}]
    return any(z.get(k) not in (None, "", 0) for z in zs if isinstance(z, dict) for k in FELDER)
