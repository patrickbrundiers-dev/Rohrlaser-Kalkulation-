"""Fertigungsprüfung (DFM) für Rohr und Blech (Plan S5, Abschnitt 5.6): eine Regeltabelle (Stammdaten
'pruefregeln'), jede Regel einzeln an- oder abschaltbar, mit Grenzwert und Stufe HINWEIS, WARNUNG oder FEHLER.
Die Befunde nennen die Lage am Teil (x ab Ende A und Seite bzw. x/y im Zuschnitt).

Regeln (Vorgaben sind Startwerte, bitte an die eigene Fertigung anpassen):
  Bohrung zu klein        Bohrung bzw. Senkung Ø kleiner als Faktor × Wandstärke bzw. Blechdicke (1,0, WARNUNG)
  Steg zu schmal          Abstand zwischen zwei Konturen kleiner als Faktor × Wand (1,5, WARNUNG)
  Kontur zu nah am Rand   Kontur näher am Ende, an der freien Profilkante (U-, C-, L-Profil, Flachstahl) bzw. an
                          der Blechkante als Faktor × Wand (1,0, WARNUNG); Schlitze und Ausklinkungen sind zum Ende
                          offen und zählen nicht. Am Rohr wie Steg mit Maschinengrenze (Algorithmus 4.0 R5): unter
                          fb_steg_faktor × Wand die Stufe der Regel, darüber bis zum Grenzwert nur HINWEIS
  Teil zu kurz            Teil kürzer als 'Kürzestes Teil' der Maschine (FEHLER, leer = keine Grenze)
  Gravur über Kante       Gravur über mehrere Flächen des Profils (WARNUNG)
  Kantbarkeit             Hinweise der Kantbarkeit (blech.kantbarkeit, Faktoren in den Einstellungen) (HINWEIS)
  Kontur in der Biegezone Biegerohr: Kontur in einem Bogen oder näher als Grenzwert × Wand daran (0, WARNUNG)
  Gerade zwischen Biegungen zu kurz
                          Biegerohr: Gerade zwischen zwei Biegungen kürzer als Grenzwert × Außen-Ø (1,5, WARNUNG)
  Schenkel zu kurz        Knickrahmen: Schenkel kürzer als Grenzwert × Rohrmaß h in der Rahmenebene (2,0, WARNUNG)
  Kontur im Knickbereich  Knickrahmen: Kontur näher am V-Ausschnitt als Grenzwert × Wand (2,0, WARNUNG)
  Wand zu dick zum Knicken
                          Knickrahmen: Wandstärke über Grenzwert in mm (4, HINWEIS)
  Virtuelles Bauteil prüfen
                          Teil mit Stegen bzw. Ringen 2 mm: Mehrvolumen mehr als Grenzwert × erwartet, weniger
                          als erwartet / Grenzwert oder keins (3, WARNUNG)

  Doppelte Kontur, Konturen überlappen, Kontur außerhalb des Teils, Wandstärke fehlt, Unplausible Abmessung
                          Bauteilprüfung (19.11.2026): Konturkonflikte und Maße, alle WARNUNG

Geometrie: jede Kontur mit Lage als Linienzug (skizze.umriss_kontur) auf der Abwicklung des Rohrs (x längs,
s am Umfang, skizze.s_lage) bzw. im Zuschnitt (x, y); Steg = kleinster Abstand zweier Linienzüge, Rand = Abstand
zu x = 0 und x = Länge bzw. zur Außenkontur des Zuschnitts. Konturen ohne Lage zählen nur bei 'Bohrung zu klein'.
Kontur zu nah am Rand: Abstand zur Schnittlinie der Enden an der Stelle der Kontur (Gehrung, Sattel, Endkontur;
Algorithmus 2.0 Paket 2b), gerade Enden bei x = 0 bzw. x = Länge."""
import functools
import math

from . import fertigungsregeln as fr

HINWEIS, WARNUNG, FEHLER = "HINWEIS", "WARNUNG", "FEHLER"
STUFEN = (HINWEIS, WARNUNG, FEHLER)
BOHRUNG_KLEIN, STEG, RAND, KURZ, GRAVUR_KANTE, KANTBARKEIT = (
    "Bohrung zu klein", "Steg zu schmal", "Kontur zu nah am Rand", "Teil zu kurz für die Maschine",
    "Gravur über Kante", "Kantbarkeit")
BIEGEZONE, GERADE_KURZ = "Kontur in der Biegezone", "Gerade zwischen Biegungen zu kurz"
SCHENKEL_KURZ, KNICKBEREICH, KNICK_WAND = "Schenkel zu kurz", "Kontur im Knickbereich", "Wand zu dick zum Knicken"
KNICK_REGELN = (SCHENKEL_KURZ, KNICKBEREICH, KNICK_WAND)
NASE_SCHMAL = "Nase zu schmal"
STECK_REGELN = (NASE_SCHMAL,)
VIRTUELL_PRUEFEN = "Virtuelles Bauteil prüfen"
VIRTUELL_REGELN = (VIRTUELL_PRUEFEN,)
# Plan ArTube-Unterlagen C1/C5 (Patrick 12.11.2026): Abfall, geschwächte Teile, Kantenradius, Spannbereich
GROSSER_AUSSCHNITT, RUNDLOCH, KANTENRADIUS, GESCHWAECHT, SPANNBEREICH = (
    "Großer Ausschnitt", "Rundloch im Rundrohr", "Kontur auf dem Kantenradius", "Teil stark geschwächt",
    "Kontur im Spannbereich")
NAHT_SUCHE, FLANSCH_GEGENUEBER = "Naht nicht suchbar", "Strahl trifft Gegenflansch"   # C3, G4
ENTLADEN = "Über der Entladegrenze"      # C4: Teil zu lang/schwer für die Entladung (zeit_zusatz.entnahme_grund)
KLEMMT = "Teil löst sich nicht"         # G6: komplexer Anschnitt an Ende B, Vorschlag Teil wenden (wenden.klemmt)
# Bauteilprüfung (Großes UI- und Funktionsupdate, Patrick 19.11.2026 Punkt 2.5/4.1): Konturkonflikte und Maße
DOPPELT, UEBERLAPP, AUSSERHALB = "Doppelte Kontur", "Konturen überlappen", "Kontur außerhalb des Teils"
WAND_FEHLT, MASS_UNPLAUSIBEL = "Wandstärke fehlt", "Unplausible Abmessung"
KONFLIKT_REGELN = (DOPPELT, UEBERLAPP, AUSSERHALB, WAND_FEHLT, MASS_UNPLAUSIBEL)
NACHARBEIT_AUSBRECHEN = "Vorschlag: Mikrostege setzen, Nacharbeit „Ausbrechen“ einplanen"
# Regel: (Grenzwert, Stufe, Beschreibung) – Vorgaben und Beispielzeilen der Tabelle
REGELN = {
    BOHRUNG_KLEIN: (1.0, WARNUNG, "Bohrung bzw. Senkung Ø kleiner als Grenzwert × Wandstärke bzw. Blechdicke"),
    STEG: (1.5, WARNUNG, "Abstand zwischen zwei Konturen kleiner als Grenzwert × Wandstärke bzw. Blechdicke"),
    RAND: (1.0, WARNUNG, "Kontur näher am Ende, an der freien Profilkante bzw. an der Blechkante als Grenzwert × "
                         "Wandstärke bzw. Blechdicke"),
    KURZ: (None, FEHLER, "Teil kürzer als 'Kürzestes Teil' der Maschine (Stammdaten Maschinen)"),
    GRAVUR_KANTE: (None, WARNUNG, "Gravur über mehrere Flächen des Profils"),
    KANTBARKEIT: (None, HINWEIS, "Kantteile: Hinweise der Kantbarkeit (Faktoren unter Einstellungen, "
                                 "Blech-Richtpreis)"),
    BIEGEZONE: (0.0, WARNUNG, "Biegerohr: Kontur in einem Bogen oder näher als Grenzwert × Wandstärke daran"),
    GERADE_KURZ: (1.5, WARNUNG, "Biegerohr: Gerade zwischen zwei Biegungen kürzer als Grenzwert × Außen-Ø "
                                "(Spannlänge der Biegemaschine)"),
    SCHENKEL_KURZ: (2.0, WARNUNG, "Knickrahmen: Schenkel kürzer als Grenzwert × Rohrmaß in der Rahmenebene"),
    KNICKBEREICH: (2.0, WARNUNG, "Knickrahmen: Kontur näher am V-Ausschnitt als Grenzwert × Wandstärke"),
    KNICK_WAND: (4.0, HINWEIS, "Knickrahmen: Wandstärke über Grenzwert in mm (Knicken von Hand schwer)"),
    NASE_SCHMAL: (3.0, WARNUNG, "Steckverbindung: Nasenbreite kleiner als Grenzwert × Wandstärke des Steckers"),
    VIRTUELL_PRUEFEN: (3.0, WARNUNG, "Virtuelles Bauteil (Stege bzw. Ringe 2 mm): gemessenes Mehrvolumen mehr als "
                                     "Grenzwert × erwartet, weniger als erwartet / Grenzwert oder keins"),
    GROSSER_AUSSCHNITT: (0.4, WARNUNG, "Innenkontur breiter als Grenzwert × Umfang (Abfall klemmt, Lünette)"),
    RUNDLOCH: (0.3, HINWEIS, "Rundrohr: Bohrung Ø größer als Grenzwert × Außen-Ø (Abfall fällt nicht ins Rohr, "
                             "taumelt)"),
    KANTENRADIUS: (1.0, HINWEIS, "Quadrat-/Rechteckrohr: Kontur reicht in den Kantenradius (Grenzwert × "
                                 "Außenradius)"),
    GESCHWAECHT: (0.25, WARNUNG, "Ausgeschnittene Fläche größer als Grenzwert × Mantelfläche (Teil verbiegt sich)"),
    SPANNBEREICH: (None, HINWEIS, "Kontur im Spannbereich: Teil darf nicht ans Stangenende (nur bei Maschinen mit "
                                  "„Teil am Stangenende“)"),
    NAHT_SUCHE: (None, HINWEIS, "Feste Nahtlage an einem Profil, an dem die Maschine die Naht nicht sucht "
                                "(Halbflachoval-, RP- und Sonderprofile): Stange von Hand ausrichten"),
    FLANSCH_GEGENUEBER: (None, HINWEIS, "U-/C-Profil: Kontur im Flansch, der Strahl trifft danach den "
                                        "gegenüberliegenden Flansch innen (Brandspur)"),
    ENTLADEN: (None, HINWEIS, "Teil länger bzw. schwerer als die Entladegrenze der Maschine: von Hand entnehmen, "
                              "Stütze vorsehen (Zeit je Teil in der Laserzeit)"),
    DOPPELT: (None, WARNUNG, "Zwei Konturen liegen deckungsgleich übereinander (doppelt geschnitten)"),
    UEBERLAPP: (None, WARNUNG, "Zwei Schnittkonturen schneiden sich oder eine liegt in der anderen (ohne Schlitze und "
                               "Ausklinkungen, die zum Ende offen sind)"),
    AUSSERHALB: (None, WARNUNG, "Kontur liegt ganz vor Ende A oder hinter Ende B (wird nicht geschnitten)"),
    WAND_FEHLT: (None, WARNUNG, "Profil ohne Wandstärke: Schneiddaten, Gewicht und Prüfungen rechnen ungenau"),
    MASS_UNPLAUSIBEL: (0.5, WARNUNG, "Wandstärke ab Grenzwert × kleinstes Außenmaß (Hohlprofil) oder Teilelänge 0"),
    KLEMMT: (None, HINWEIS, "Komplexer Anschnitt an Ende B (3D-Ende, Sattel, Rohranschluss) bei geradem Ende A: das "
                            "Teil kann beim Abtrennen klemmen, Vorschlag Teil wenden"),
}
RANG = {HINWEIS: 0, WARNUNG: 1, FEHLER: 2}


def beispiel_regeln():
    """Zeilen der Tabelle pruefregeln: (regel, aktiv, grenzwert, stufe, bemerkung)."""
    return [(n, "ja", g, s, b + " (Startwert, bitte anpassen)") for n, (g, s, b) in REGELN.items()]


def regeln(zeilen=None):
    """{Regel: (Grenzwert, Stufe)} der aktiven Regeln; fehlende Zeilen mit ihrer Vorgabe, 'aktiv' = nein schaltet
    eine Regel ab, leerer Grenzwert = Vorgabe."""
    out = {n: (g, s) for n, (g, s, _) in REGELN.items()}
    for z in zeilen or ():
        n = z.get("regel")
        if n not in REGELN:
            continue
        if z.get("aktiv") == "nein":
            out.pop(n, None)
            continue
        g = z.get("grenzwert")
        out[n] = (REGELN[n][0] if g is None or g == "" else float(g),
                  z.get("stufe") if z.get("stufe") in STUFEN else REGELN[n][1])
    return out


def _schluessel(r):
    return tuple(sorted(((n, g, s) for n, (g, s) in r.items()), key=lambda t: t[0]))


def _zahl(x, stellen=1):
    t = f"{round(float(x), stellen):.{stellen}f}".replace(".", ",")
    return t[:-2] if t.endswith(",0") else t


# ------------------------------------------------------------------ Geometrie
def _abstand_punkt_strecke(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    lg = dx * dx + dy * dy
    t = 0.0 if lg <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lg))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _innen(p, poly):
    drin = False
    for i, a in enumerate(poly):
        b = poly[i - 1]
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            drin = not drin
    return drin


def _kreuzen(p1, p2, q1, q2):
    def seite(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = seite(q1, q2, p1), seite(q1, q2, p2), seite(p1, p2, q1), seite(p1, p2, q2)
    return d1 * d2 < 0 and d3 * d4 < 0


def abstand(a, b):
    """Kleinster Abstand zweier geschlossener Linienzüge [mm]; 0, wenn sie sich schneiden (auch ohne Ecke im
    anderen, z. B. zwei gekreuzte schmale Rechtecke) oder einer im anderen liegt."""
    if len(a) >= 3 and _innen(b[0], a) or len(b) >= 3 and _innen(a[0], b):
        return 0.0
    # Supportpaket 09.12.2026 (Knickrahmen 4,7 m mit 92 Konturen, Editor öffnete erst nach 9 s): Strecken mit
    # Hüllrechteck; Paare, deren Rechtecke sich nicht berühren, können sich nicht kreuzen, und Strecken, deren
    # Rechteck weiter weg liegt als der bisher kleinste Abstand, können ihn nicht unterbieten. Ergebnis bitgleich.
    sa, sb = _strecken(a), _strecken(b)
    for p1, p2, ax0, ay0, ax1, ay1 in sa:
        for q1, q2, bx0, by0, bx1, by1 in sb:
            if ax1 < bx0 - _RAND or bx1 < ax0 - _RAND or ay1 < by0 - _RAND or by1 < ay0 - _RAND:
                continue
            if _kreuzen(p1, p2, q1, q2):
                return 0.0
    d = _min_abstand(a, sb, math.inf)
    return _min_abstand(b, sa, d)


_RAND = 1e-6        # mm: Sicherheitsrand der Hüllrechtecke (Rundungsfehler der Orientierungstests)


def _strecken(pts):
    """Strecken (pts[i − 1], pts[i]) wie in abstand mit ihrem Hüllrechteck, in derselben Reihenfolge."""
    out = []
    for i in range(len(pts)):
        p, q = pts[i - 1], pts[i]
        out.append((p, q, min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])))
    return out


def _min_abstand(punkte, strecken, d):
    """min(d, kleinster Abstand eines Punkts zu einer Strecke); übersprungen werden nur Strecken, deren Hüllrechteck
    weiter als d (+ Rand) vom Punkt liegt – deren Abstand kann das Minimum nicht ändern."""
    for p in punkte:
        x, y = p[0], p[1]
        for a, b, x0, y0, x1, y1 in strecken:
            dx = x0 - x if x < x0 else x - x1 if x > x1 else 0.0
            dy = y0 - y if y < y0 else y - y1 if y > y1 else 0.0
            if dx > d + _RAND or dy > d + _RAND:
                continue
            w = _abstand_punkt_strecke(p, a, b)
            if w < d:
                d = w
    return d


def _huelle(pts):
    return (min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts))


def stege(teile, grenze):
    """Paare von Konturen [(i, j, Abstand)] mit Abstand < grenze; teile = [(Linienzug, …)]. Vorauswahl über die
    Hüllrechtecke."""
    hl = [_huelle(t[0]) for t in teile]
    out = []
    for i in range(len(teile)):
        for j in range(i + 1, len(teile)):
            a, b = hl[i], hl[j]
            if max(a[0] - b[2], b[0] - a[2], a[1] - b[3], b[1] - a[3]) >= grenze:
                continue
            d = abstand(teile[i][0], teile[j][0])
            if d < grenze - 1e-9:
                out.append((i, j, d))
    return out


class Befund:
    """Ergebnis einer Regel; zeilen = betroffene Konturzeilen (ab 0) für den Teile-Editor, laenge = Teilelänge
    betroffen (Regel 'zu kurz'), biegung = Kantbarkeit."""
    __slots__ = ("regel", "stufe", "text", "zeilen")

    def __init__(self, regel, stufe, text, zeilen=()):
        self.regel, self.stufe, self.text, self.zeilen = regel, stufe, text, tuple(zeilen)

    def __repr__(self):
        return f"{self.stufe}: {self.regel}: {self.text}"

    def zeile(self):
        return f"{self.regel}: {self.text}"


def _befunde_sortiert(liste):
    return sorted(liste, key=lambda b: -RANG[b.stufe])


# ------------------------------------------------------------------ Rohr und Profil
def _schnittkonturen(konturen):
    from . import schneidweg as sw
    return [z for z in konturen or () if z.get("art") not in sw.GRAVUREN]


def _befunde_ablegen(befunde):
    return [[b.regel, b.stufe, b.text, list(b.zeilen)] for b in befunde]


def _befunde_lesen(w):
    """Befunde aus dem Angebots-Cache oder None, wenn der Wert nicht passt."""
    if type(w) is not list or not all(type(b) is list and len(b) == 4 and b[1] in RANG for b in w):
        return None
    return [Befund(r, s, t, z) for r, s, t, z in w]


def _dauer(name, eingaben, rechne):
    """Fertigungsprüfung über den Programmstart hinaus (Angebots-Cache 19.11.2026, allgemeine Datei: die Befunde
    hängen nur von den Eingaben ab). rechne() liefert eine Liste von Befunden."""
    from . import dauermerker
    s = dauermerker.schluessel(name, *eingaben)
    w = _befunde_lesen(dauermerker.holen("Fertigungsprüfung", s))
    if w is not None:
        return w
    import time
    t0 = time.perf_counter()
    out = rechne()
    dauermerker.ablegen("Fertigungsprüfung", s, _befunde_ablegen(out), dauer_s=time.perf_counter() - t0)
    return out


@functools.lru_cache(maxsize=4096)
def _rohr(technik, laenge, profil, wand, min_teil, r_key, m_key=(fr.LOCH_MIN, fr.STEG_MIN)):
    from . import dauermerker
    return tuple(_dauer("dfm.rohr", (dauermerker.pruefsumme(technik), laenge, profil, wand, min_teil, r_key, m_key),
                        lambda: _rohr_rechnen(technik, laenge, profil, wand, min_teil, r_key, m_key)))


def _baender(elemente, wert, wand, m, g, stufe):
    """Elemente unter dem Grenzwert g × Wand in die Bänder der Regeltabelle (fertigungsregeln): unter der
    Maschinengrenze m × Wand die Stufe der Regel, darüber HINWEIS. [(Stufe, Elemente, Zusatztext)], strengste
    zuerst; ohne Teilung (m ≥ g oder Regelstufe schon HINWEIS) ein Band ohne Zusatztext wie bisher."""
    if not elemente:
        return []
    if stufe == HINWEIS or (m and m >= g):
        return [(stufe, list(elemente), "")]
    grenze = f"Grenze der Maschine {_zahl(m)} × Wand ({_zahl(m * wand)} mm)" if m else "Maschine ohne Grenze"
    unter = [e for e in elemente if fr.stufe(wert(e), wand, m, stufe, HINWEIS) == stufe]
    knapp = [e for e in elemente if e not in unter]
    return ([(stufe, unter, f", unter der {grenze}")] if unter else []) + \
        ([(HINWEIS, knapp, f", knapp: über der {grenze}" if m else ", knapp")] if knapp else [])


RAND_SCHRITT = 0.5      # mm: Umriss einer Kontur für den Abstand zur Schnittlinie des Endes so fein unterteilt


def _endlinien(qs, e):
    """Schnittlinien der Enden in der Abwicklung (skizze.ende_abwicklung, [(s, Abstand von der Spitze)]) für A und
    B; None für ein gerades Ende (Abstand überall 0) oder wenn sie sich nicht rechnen lässt."""
    from . import skizze as sk
    out = []
    for k in ("a", "b"):
        try:
            linie = sk.ende_abwicklung(qs, (e or {}).get(k) or {})
        except (ValueError, TypeError, ZeroDivisionError, KeyError):
            linie = None
        out.append(linie if linie and max(d for _, d in linie) > 1e-9 else None)
    return out


def _linie_bei(linie, s):
    for (s0, d0), (s1, d1) in zip(linie, linie[1:]):
        if s0 <= s <= s1:
            return d0 + (d1 - d0) * ((s - s0) / (s1 - s0) if s1 > s0 else 0.0)
    return linie[-1][1]


def _rest_zum_ende(pts, laenge, qs, enden):
    """Kleinster Abstand einer Kontur [(x, s)] zur Schnittlinie der Enden (Algorithmus 2.0 Paket 2b, Restwand je
    Verschneidung): bei Gehrung, Sattel, Durchdringung und Endkontur der echte Verlauf an der Stelle s statt der
    Spitze bei x = 0 bzw. Länge (die Kontur kann neben der Spitze viel näher am Schnitt liegen). Gerade Enden wie
    bisher min(x0, Länge − x1)."""
    la, lb = enden
    x0, x1 = min(x for x, _ in pts), max(x for x, _ in pts)
    if la is None and lb is None:
        return min(x0, laenge - x1)
    from . import skizze as sk
    U = qs.umfang
    rest = min(x0, laenge - x1)
    offen = sk._offen(qs)       # offenes Profil: s = 0 und s = Umfang sind zwei Schenkelenden, keine Naht
    for x, s in sk._dicht(pts, RAND_SCHRITT) if len(pts) > 1 else pts:
        s_ = (min(max(s, 0.0), U) if offen else s % U) if U else s
        if la is not None:
            rest = min(rest, x - _linie_bei(la, s_))
        if lb is not None:
            rest = min(rest, laenge - _linie_bei(lb, s_) - x)
    return rest


# Algorithmus 4.0 R5 (Restwand): freie Längskanten offener Profile in der Abwicklung. U-, C- und L-Profil: die
# Schenkelspitzen bei s = 0 und s = Umfang (skizze: erste Fläche beginnt an der Spitze). Flachstahl: alle vier
# Längskanten, geprüft nur auf den breiten Seiten (auf den schmalen läge jede Kontur an der Kante). T-Profil und
# Träger nicht: die Abwicklung ist dort eine Kette ohne die zweite Flanschspitze, die Kanten wären nicht die echten.
KANTE_SPITZEN = ("U-Profil", "C-Profil", "L-Profil")
KANTE_ALLE = ("Flachstahl",)


def _profilkanten(qs, form):
    """[(s0, s1)] je Fläche, deren Ränder freie Kanten sind, mit den Rändern, die zählen (None = kein Rand); leer =
    Form ohne Prüfung."""
    if not qs.flaechen or form not in KANTE_SPITZEN + KANTE_ALLE:
        return []
    out, s0 = [], 0.0
    letzte = len(qs.flaechen) - 1
    for i, f in enumerate(qs.flaechen):
        s1 = s0 + f.breite
        if form in KANTE_ALLE:
            if f.breite > 2 * (qs.wand or 0) + 1e-9:
                out.append((s0, s1, s0, s1))
        else:
            out.append((s0, s1, s0 if i == 0 else None, s1 if i == letzte else None))
        s0 = s1
    return out


def _rest_zur_kante(pts, kanten):
    """Kleinster Abstand einer Kontur [(x, s)] zu einer freien Profilkante, oder None (Kontur auf keiner Fläche mit
    freier Kante). Die Fläche ist die mit der Mitte der Kontur; Punkte über die Kante hinaus geben 0."""
    if not kanten or not pts:
        return None
    s_mitte = (min(s for _, s in pts) + max(s for _, s in pts)) / 2
    for a, b, ka, kb in kanten:
        if a - 1e-9 <= s_mitte <= b + 1e-9:
            rest = None
            if ka is not None:
                rest = min(s for _, s in pts) - ka
            if kb is not None:
                r = kb - max(s for _, s in pts)
                rest = r if rest is None else min(rest, r)
            return None if rest is None else max(rest, 0.0)
    return None


def _rohr_rechnen(technik, laenge, profil, wand, min_teil, r_key, m_key=(fr.LOCH_MIN, fr.STEG_MIN)):
    """m_key = (Loch, Steg) Maschinengrenze × Wand (fertigungsregeln): darunter Regelstufe, darüber bis zum
    Grenzwert der Regel nur HINWEIS."""
    from . import schneidweg as sw, skizze as sk
    r = dict((n, (g, s)) for n, g, s in r_key)
    m_loch, m_steg = m_key
    out = []
    if KURZ in r and min_teil and laenge and laenge < min_teil - 1e-9:
        out.append(Befund(KURZ, r[KURZ][1], f"{_zahl(laenge, 0)} mm, die Maschine nimmt Teile ab "
                                             f"{_zahl(min_teil, 0)} mm"))
    e = sw.lesen(technik) if technik else None
    if e:
        e = sw.v_ergaenzen(e, dict(profil))
        out += _biegerohr(e, laenge, dict(profil), wand, r)
        out += _knickrahmen(e, laenge, dict(profil), wand, r)
        out += _nasen(e, wand, r)
        out += _virtuell(e, dict(profil), r)
    if not e or not e.get("konturen"):
        return tuple(out)
    konturen = e["konturen"]
    if BOHRUNG_KLEIN in r and wand:
        g, stufe = r[BOHRUNG_KLEIN]
        alle = [i for i, z in enumerate(konturen) if z.get("art") in (sw.BOHRUNG, sw.SENKUNG)
                and 0.5 < sw._z(z.get("d")) < g * wand - 1e-9]
        for st, nr, band in _baender(alle, lambda i: sw._z(konturen[i].get("d")), wand, m_loch, g, stufe):
            klein = [konturen[i] for i in nr]
            n = sum(max(int(sw._z(z.get("anzahl")) or 1), 1) for z in klein)
            d = min(sw._z(z["d"]) for z in klein)
            out.append(Befund(BOHRUNG_KLEIN, st, f"{n} Bohrung(en) ab Ø {_zahl(d)} mm unter {_zahl(g)} × Wand "
                                                 f"({_zahl(g * wand)} mm)" + band + _lage_rohr(klein[0]), nr))
    if GRAVUR_KANTE in r:
        nr = [i for i, z in enumerate(konturen) if z.get("art") == sw.GRAVUR and len(z.get("waende") or ()) > 1]
        if nr:
            out.append(Befund(GRAVUR_KANTE, r[GRAVUR_KANTE][1],
                              f"{len(nr)} Gravur(en) über mehrere Flächen" + _lage_rohr(konturen[nr[0]]), nr))
    if RUNDLOCH in r and dict(profil).get("form") == "Rundrohr" and sw._z(dict(profil).get("a")) > 0:
        g, stufe = r[RUNDLOCH]
        da = sw._z(dict(profil)["a"])
        nr = [i for i, z in enumerate(konturen) if z.get("art") == sw.BOHRUNG and sw._z(z.get("d")) > g * da + 1e-9]
        if nr:
            n = sum(max(int(sw._z(konturen[i].get("anzahl")) or 1), 1) for i in nr)
            d = max(sw._z(konturen[i]["d"]) for i in nr)
            out.append(Befund(RUNDLOCH, stufe, f"{n} Bohrung(en) bis Ø {_zahl(d)} mm über {_zahl(g)} × Außen-Ø "
                                               f"({_zahl(g * da)} mm): Abfall taumelt; Mikrosteg oder Schnitt XY"
                                               + _lage_rohr(konturen[nr[0]]), nr))
    flaechig = {GROSSER_AUSSCHNITT, KANTENRADIUS, GESCHWAECHT, DOPPELT, UEBERLAPP, AUSSERHALB} & set(r)
    if not laenge or not (flaechig or (wand and ({STEG, RAND} & set(r)))):
        return tuple(out)
    qs = sk.Querschnitt(dict(profil))
    teile = []
    schnitt = _schnittkonturen(konturen)
    zeile = [i for i, z in enumerate(konturen) if z.get("art") not in sw.GRAVUREN]    # Tabellenzeile je Schnittkontur
    for d in sk.lagen(schnitt, laenge):
        if d.get("verteilt"):
            continue
        d = dict(d, zeile=zeile[d["zeile"]])
        e_ = d["eingabe"]
        pts = sk.umriss_kontur(e_)
        if not pts:
            continue
        teile.append(([(d["x"] + dx, sk.s_lage(qs, e_, dq)) for dx, dq in pts], d))
    out += _abfall(teile, qs, laenge, dict(profil), wand, r)
    out += _konflikte(teile, laenge, r)
    if not wand:
        return tuple(out)
    if RAND in r:
        g, stufe = r[RAND]
        nah, kante_nah = [], []
        enden = _endlinien(qs, e)
        kanten = _profilkanten(qs, dict(profil).get("form"))
        for pts, d in teile:
            if d["art"] in (sw.SCHLITZ, sw.AUSKLINKUNG):
                continue
            rest = _rest_zum_ende(pts, laenge, qs, enden)
            if rest < g * wand - 1e-9:
                nah.append((rest, d))
            rk = _rest_zur_kante(pts, kanten)
            if rk is not None and rk < g * wand - 1e-9:
                kante_nah.append((rk, d))
        # Restwand je Maschine wie der Steg (R5): unter fb_steg_faktor × Wand die Stufe der Regel, darüber HINWEIS
        for wo, liste in (("am Ende", nah), ("an der freien Profilkante", kante_nah)):
            for st, band_liste, band in _baender(liste, lambda t: max(t[0], 0.0), wand, m_steg, g, stufe):
                rest, d = min(band_liste, key=lambda t: t[0])
                out.append(Befund(RAND, st, f"{len(band_liste)} Kontur(en) näher als {_zahl(g)} × Wand "
                                            f"({_zahl(g * wand)} mm) {wo}, kleinster Abstand {_zahl(max(rest, 0))} mm"
                                            + band + _lage_rohr(d["eingabe"], d["x"]),
                                  _zeilen(x[1] for x in band_liste)))
    if STEG in r:
        g, stufe = r[STEG]
        for st, paare, band in _baender(stege(teile, g * wand), lambda t: t[2], wand, m_steg, g, stufe):
            i, j, dmin = min(paare, key=lambda t: t[2])
            a, b = teile[i][1], teile[j][1]
            out.append(Befund(STEG, st, f"{len(paare)} Steg(e) unter {_zahl(g)} × Wand ({_zahl(g * wand)} mm), "
                                        f"schmalster {_zahl(dmin)} mm zwischen Kontur {_nr(a)} und {_nr(b)}" + band
                                        + _lage_rohr(a["eingabe"], a["x"]),
                              _zeilen(teile[k][1] for i_, j_, _ in paare for k in (i_, j_))))
    return tuple(out)


def _konflikte(teile, laenge, r):
    """Doppelte, sich überlappende und außerhalb liegende Konturen (Bauteilprüfung 19.11.2026). teile = [(Linienzug
    auf der Abwicklung, Lage)] wie für die Stege."""
    from . import schneidweg as sw
    out = []
    if not teile:
        return out
    form = [tuple((round(x, 1), round(y, 1)) for x, y in pts) for pts, _ in teile]
    doppelt = set()
    if DOPPELT in r:
        gesehen, paare = {}, []
        for i, f in enumerate(form):
            k = frozenset(f)
            if k in gesehen:
                paare.append((gesehen[k], i))
                doppelt.add(i)          # die Kopie; das Original prüft „überlappen“ weiter gegen die anderen
            else:
                gesehen[k] = i
        if paare:
            a, b = teile[paare[0][0]][1], teile[paare[0][1]][1]
            out.append(Befund(DOPPELT, r[DOPPELT][1], f"{len(paare)} Kontur(en) doppelt, z. B. Kontur {_nr(a)} und "
                                                      f"{_nr(b)} deckungsgleich" + _lage_rohr(a["eingabe"], a["x"]),
                              _zeilen(teile[k][1] for pa in paare for k in pa)))
    if UEBERLAPP in r:
        offen = (sw.SCHLITZ, sw.AUSKLINKUNG)
        nutz = [(t, i) for i, t in enumerate(teile) if t[1]["art"] not in offen and i not in doppelt]
        paare = [(nutz[i][1], nutz[j][1]) for i, j, _ in stege([t for t, _ in nutz], 1e-6)]
        if paare:
            a, b = teile[paare[0][0]][1], teile[paare[0][1]][1]
            out.append(Befund(UEBERLAPP, r[UEBERLAPP][1], f"{len(paare)} Überschneidung(en), z. B. Kontur {_nr(a)} "
                                                          f"und {_nr(b)}" + _lage_rohr(a["eingabe"], a["x"]),
                              _zeilen(teile[k][1] for pa in paare for k in pa)))
    if AUSSERHALB in r and laenge:
        weg = [d for pts, d in teile if max(x for x, _ in pts) < -0.05 or min(x for x, _ in pts) > laenge + 0.05]
        if weg:
            out.append(Befund(AUSSERHALB, r[AUSSERHALB][1], f"{len(weg)} Kontur(en) außerhalb der Teilelänge "
                                                            f"{_zahl(laenge, 0)} mm" + _lage_rohr(weg[0]["eingabe"],
                                                                                                weg[0]["x"]),
                              _zeilen(weg)))
    return out


def _masse(p, profil, w, r):
    """Fehlende Wandstärke und unplausible Maße des Profils bzw. der Länge (Bauteilprüfung 19.11.2026)."""
    from .schneidweg import _z
    out = []
    pr = profil or {}
    form = str(pr.get("form") or "")
    hohl = bool(pr) and not any(t in form for t in ("Vollmaterial", "Rundstab", "Flachstahl", "Vierkant"))
    if WAND_FEHLT in r and hohl and not w:
        out.append(Befund(WAND_FEHLT, r[WAND_FEHLT][1], f"Profil {pr.get('profil_id') or form or '?'} ohne Wandstärke"))
    if MASS_UNPLAUSIBEL in r:
        g, stufe = r[MASS_UNPLAUSIBEL]
        # Vieleckrohr: B ist die Seitenzahl, kein Maß in mm (Q2) -> nur die Schlüsselweite zählt
        masse = [m for m in (_z(pr.get("a")), 0 if form == "Vieleckrohr" else _z(pr.get("b"))) if m > 0]
        if hohl and w and masse and g and w >= g * min(masse) - 1e-9:
            out.append(Befund(MASS_UNPLAUSIBEL, stufe, f"Wand {_zahl(w)} mm bei Außenmaß {_zahl(min(masse))} mm "
                                                       f"(ab {_zahl(g)} × Außenmaß ist das Rohr fast voll)"))
        if p.get("laenge") not in (None, "") and _z(p.get("laenge")) <= 0:
            out.append(Befund(MASS_UNPLAUSIBEL, stufe, "Teilelänge 0 mm"))
    return tuple(out)


def _flaeche(pts):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2


def _abfall(teile, qs, laenge, profil, wand, r):
    """C1 (ArTube „Der Abfall“): großer Ausschnitt, Kontur auf dem Kantenradius, stark geschwächtes Teil.
    teile = [(Linienzug [(x, s)], Lage)] der Schnittkonturen mit Lage auf der Abwicklung."""
    from . import optimierung as opt, schneidweg as sw
    out = []
    # Schlitz, Ausklinkung und der V-Ausschnitt des Knickrahmens sind gewollt offen bzw. geknickt: kein Abfall
    innen = [(pts, d) for pts, d in teile if d["art"] not in (sw.SCHLITZ, sw.AUSKLINKUNG, sw.V_AUSSCHNITT)
             and len(pts) >= 3]
    if GROSSER_AUSSCHNITT in r and qs.umfang > 0:
        g, stufe = r[GROSSER_AUSSCHNITT]
        gross = [(max(s for _, s in pts) - min(s for _, s in pts), d) for pts, d in innen]
        gross = [(b, d) for b, d in gross if b > g * qs.umfang + 1e-9]
        if gross:
            b, d = max(gross, key=lambda t: t[0])
            out.append(Befund(GROSSER_AUSSCHNITT, stufe,
                              f"{len(gross)} Innenkontur(en) über {_zahl(g * 100, 0)} % des Umfangs, breiteste "
                              f"{_zahl(b, 0)} mm: Abfall kann klemmen. {NACHARBEIT_AUSBRECHEN}"
                              + _lage_rohr(d["eingabe"], d["x"]), _zeilen(x[1] for x in gross)))
    if KANTENRADIUS in r and qs.form in opt.RADIUS_FORMEN and qs.flaechen:
        g, stufe = r[KANTENRADIUS]
        rad = qs.radius or opt.aussenradius(qs.form, profil.get("a"), profil.get("b"), wand, profil.get("r_aussen"))
        zone = g * (rad or 0)
        grenzen, s0 = [0.0], 0.0
        for f in qs.flaechen:
            s0 += f.breite
            grenzen.append(s0)
        treffer = []
        for pts, d in teile:
            if d["art"] in (sw.SCHLITZ, sw.AUSKLINKUNG) or len(d["eingabe"].get("waende") or ()) > 1:
                continue            # über die Kante gewollt (Ausklinkung, Kontur über mehrere Flächen)
            lo, hi = min(s for _, s in pts), max(s for _, s in pts)
            if hi - lo > qs.umfang / 2:
                continue
            if any(lo < k + zone - 1e-9 and hi > k - zone + 1e-9 for k in grenzen):
                treffer.append(d)
        if zone > 0 and treffer:
            out.append(Befund(KANTENRADIUS, stufe, f"{len(treffer)} Kontur(en) im Kantenradius (bis {_zahl(zone)} mm "
                                                   "neben der Kante): Kopf dreht über die Kante, Maß ungenau"
                                                   + _lage_rohr(treffer[0]["eingabe"], treffer[0]["x"]),
                              _zeilen(treffer)))
    if GESCHWAECHT in r and qs.umfang > 0 and laenge > 0:
        g, stufe = r[GESCHWAECHT]
        weg = sum(_flaeche(pts) for pts, _ in innen)
        anteil = weg / (laenge * qs.umfang)
        if anteil > g + 1e-9:
            out.append(Befund(GESCHWAECHT, stufe, f"{_zahl(anteil * 100, 0)} % der Mantelfläche ausgeschnitten (über "
                                                  f"{_zahl(g * 100, 0)} %): Teil kann sich verbiegen. "
                                                  f"{NACHARBEIT_AUSBRECHEN}", _zeilen(d for _, d in innen)))
    return out


def _biegerohr(e, laenge, profil, wand, r):
    """Befunde eines Biegerohrs (technik mit Block 'biegerohr'): Konturen in der Biegezone, kurze Geraden."""
    from . import biegerohr as bg, schneidweg as sw, skizze as sk
    br = bg.lesen(e)
    if not br:
        return []
    out = []
    if GERADE_KURZ in r:
        g, stufe = r[GERADE_KURZ]
        d = sw._z(br.get("aussen_d")) or sw._z(profil.get("a"))
        kurz = [(n, lg) for n, lg in bg.geraden_zwischen(br) if g and d and lg < g * d - 1e-9]
        if kurz:
            n, lg = min(kurz, key=lambda t: t[1])
            out.append(Befund(GERADE_KURZ, stufe, f"{len(kurz)} Gerade(n) unter {_zahl(g)} × Außen-Ø "
                                                  f"({_zahl(g * d)} mm), kürzeste {_zahl(lg)} mm nach Biegung {n}"))
    if BIEGEZONE in r:
        g, stufe = r[BIEGEZONE]
        abstand = (g or 0.0) * (wand or 0.0)
        treffer, zonen = [], set()
        for d in sk.lagen(_schnittkonturen(e.get("konturen")), laenge):
            if d.get("verteilt"):
                continue
            pts = sk.umriss_kontur(d["eingabe"]) or [(0.0, 0.0)]
            x0, x1 = d["x"] + min(p[0] for p in pts), d["x"] + max(p[0] for p in pts)
            nr = bg.in_zone(x0, x1, br, None, abstand)
            if nr:
                treffer.append(d)
                zonen.update(nr)
        if treffer:
            zeilen_e = [i for i, z in enumerate(e.get("konturen") or ()) if z.get("art") not in sw.GRAVUREN]
            out.append(Befund(BIEGEZONE, stufe, f"{len(treffer)} Kontur(en) in der Biegezone (Biegung "
                                                f"{', '.join(map(str, sorted(zonen)))})"
                              + (f", Abstand unter {_zahl(abstand)} mm" if abstand else "")
                              + _lage_rohr(treffer[0]["eingabe"], treffer[0]["x"]),
                              sorted({zeilen_e[d["zeile"]] for d in treffer})))
    return out


def _knickrahmen(e, laenge, profil, wand, r):
    """Befunde eines Knickrahmens (V-Ausschnitte, Block 'knickrahmen'): kurze Schenkel, Konturen im Knickbereich,
    dicke Wand."""
    from . import knickrahmen as kn, schneidweg as sw, skizze as sk
    konturen = e.get("konturen") or ()
    v_zeilen = [i for i, z in enumerate(konturen) if z.get("art") == sw.V_AUSSCHNITT]
    k = kn.lesen(e)
    if not v_zeilen and not k:
        return []
    out = []
    if KNICK_WAND in r and r[KNICK_WAND][0] and wand and wand > r[KNICK_WAND][0] + 1e-9:
        out.append(Befund(KNICK_WAND, r[KNICK_WAND][1], f"Wand {_zahl(wand)} mm über {_zahl(r[KNICK_WAND][0])} mm: "
                                                        "Knicken an der Abkantbank prüfen", v_zeilen))
    if k and SCHENKEL_KURZ in r:
        g, stufe = r[SCHENKEL_KURZ]
        try:
            rm = kn.rahmen(k, profil)
        except ValueError:
            rm = None
        if rm and g:
            kurz = [(i, a) for i, a in enumerate(rm["schenkel"], start=1) if a < g * rm["h"] - 1e-9]
            if kurz:
                i, a = min(kurz, key=lambda t: t[1])
                out.append(Befund(SCHENKEL_KURZ, stufe, f"{len(kurz)} Schenkel unter {_zahl(g)} × {_zahl(rm['h'])} mm "
                                                        f"({_zahl(g * rm['h'])} mm), kürzester Schenkel {i} mit "
                                                        f"{_zahl(a)} mm", v_zeilen))
    if KNICKBEREICH in r and v_zeilen:
        g, stufe = r[KNICKBEREICH]
        abstand = (g or 0.0) * (wand or 0.0)
        lagen = [d for d in sk.lagen(_schnittkonturen(konturen), laenge) if not d.get("verteilt")]
        schnitt = _schnittkonturen(konturen)
        zeilen_e = [i for i, z in enumerate(konturen) if z.get("art") not in sw.GRAVUREN]
        zonen = []
        for d in lagen:
            if d["art"] == sw.V_AUSSCHNITT:
                pts = sk.umriss_kontur(d["eingabe"]) or [(0.0, 0.0)]
                zonen.append((d["x"] + min(p[0] for p in pts) - abstand, d["x"] + max(p[0] for p in pts) + abstand))
        treffer = []
        for d in lagen:
            if d["art"] == sw.V_AUSSCHNITT:
                continue
            pts = sk.umriss_kontur(d["eingabe"]) or [(0.0, 0.0)]
            x0, x1 = d["x"] + min(p[0] for p in pts), d["x"] + max(p[0] for p in pts)
            if any(x1 > a + 1e-6 and x0 < b - 1e-6 for a, b in zonen):
                treffer.append(d)
        if treffer and schnitt:
            out.append(Befund(KNICKBEREICH, stufe, f"{len(treffer)} Kontur(en) näher als {_zahl(abstand)} mm am "
                                                   "V-Ausschnitt" + _lage_rohr(treffer[0]["eingabe"], treffer[0]["x"]),
                              sorted({zeilen_e[d["zeile"]] for d in treffer})))
    return out


def _nasen(e, wand, r):
    """Befund 'Nase zu schmal' für die Nasen einer Steckverbindung an den Enden."""
    from . import steckverbindung as sv
    if NASE_SCHMAL not in r or not r[NASE_SCHMAL][0] or not wand:
        return []
    g, stufe = r[NASE_SCHMAL]
    out = []
    for s, titel in (("a", "Anfang"), ("b", "Ende")):
        nb = sv.nasen(e.get(s))
        if nb and sv._z(nb.get("bN")) < g * wand - 1e-9:
            out.append(Befund(NASE_SCHMAL, stufe, f"{titel}: Nase {_zahl(sv._z(nb['bN']))} mm unter {_zahl(g)} × Wand "
                                                  f"({_zahl(g * wand)} mm), Nase kann beim Heften abbrechen"))
    return out


def profil_flaeche(profil):
    """Querschnittsfläche [mm²] eines Profils aus form, a, b, wand (ohne Radien) oder None."""
    from .schneidweg import _z
    form, a, w = profil.get("form"), _z(profil.get("a")), _z(profil.get("wand"))
    b = _z(profil.get("b")) or a
    if a <= 0 or w <= 0:
        return None
    if form == "Rundrohr":
        return math.pi / 4 * (a * a - max(a - 2 * w, 0) ** 2)
    if form in ("Quadratrohr", "Rechteckrohr"):
        return a * b - max(a - 2 * w, 0) * max(b - 2 * w, 0)
    if form == "L-Profil":
        return w * (a + b - w)
    if form == "U-Profil":
        return w * (a + 2 * b - 2 * w)
    return None


def _virtuell(e, profil, r):
    """Plausibilität des virtuellen Bauteils (Teil mit Stegen bzw. Ringen 2 mm, technik volumen_teil und
    volumen_gezeichnet): das gemessene Mehrvolumen gegen 2 × 2 mm × (Querschnitt des Profils − gezeichneter
    Querschnitt). Ein Vielfaches deutet auf Stege, die mehr füllen als das abgeschnittene Profil (z. B. eine
    Aussparung am Ende), kein Mehrvolumen auf eine Messung ohne Stege."""
    from . import virtuell
    from .schneidweg import _z
    if VIRTUELL_PRUEFEN not in r or not virtuell.ist_virtuell(e):
        return []
    g, stufe = r[VIRTUELL_PRUEFEN]
    vt, vg, l_step = _z(e.get("volumen_teil")), _z(e.get("volumen_gezeichnet")), _z(e.get("l_step"))
    if vt <= 0 or vg <= 0:
        return []
    was = "Ringe" if e.get("offen_virtuell") else "Stege"
    mehr = vt - vg
    if mehr <= 1.0:
        return [Befund(VIRTUELL_PRUEFEN, stufe, f"Virtuelles Bauteil ohne Mehrvolumen: {was} fehlen in der Messung, "
                                                "3D prüfen")]
    a_profil = profil_flaeche(profil)
    if not a_profil or l_step <= 0 or not g or g <= 1:
        return []
    erwartet = 2 * virtuell.STEG * max(a_profil - vg / l_step, 0.0)
    if erwartet <= 0 or erwartet / g <= mehr <= g * erwartet:
        return []
    return [Befund(VIRTUELL_PRUEFEN, stufe, f"Virtuelles Bauteil: {was} {_zahl(mehr / 1000, 1)} cm³ gemessen, "
                                            f"erwartet etwa {_zahl(erwartet / 1000, 1)} cm³ – Stege bzw. Ringe im 3D "
                                            "prüfen (Aussparung am Ende, anderes Profil?)")]


def _zeilen(lagen):
    """Konturzeilen (ab 0, sortiert, ohne Doppelte) aus Lagen dict(zeile=…)."""
    return sorted({d["zeile"] for d in lagen})


def _nr(d):
    """Konturzeile, bei Mustern mit laufender Nummer (2.3 = dritte Kontur der Zeile 2)."""
    from .schneidweg import _z
    n = int(_z(d["eingabe"].get("anzahl")) or 1)
    return f"{d['zeile'] + 1}.{d['nr'] + 1}" if n > 1 else f"{d['zeile'] + 1}"


def _lage_rohr(z, x=None):
    x = z.get("x") if x is None else x
    if x is None:
        return ""
    seite = z.get("seite")
    if isinstance(seite, (int, float)) and not isinstance(seite, bool):       # Rundrohr: Winkel
        seite = f"{_zahl(seite, 0)}°"
    return f" (bei x = {_zahl(x, 0)} mm{', ' + str(seite) if seite else ''})"


def rohr(p, profil, maschine=None, zeilen=None, wand=None):
    """Befunde einer Rohr- bzw. Profilposition p (technik aus Schneidweg-Rechner oder STEP-Import, laenge),
    profil = Zeile der Stammdaten (form, a, b, wand), maschine = Zeile Maschinen (min_teil), zeilen = Tabelle
    pruefregeln, wand = Wandstärke für die Grenzen (Vorgabe Wand des Profils). Sortiert FEHLER zuerst."""
    from .schneidweg import _z
    w = _z(wand if wand is not None else (profil or {}).get("wand"))
    pk = tuple(sorted((k, v) for k, v in (profil or {}).items() if k in ("form", "a", "b", "wand", "profil_id", "r_aussen")))
    r = regeln(zeilen)
    befunde = _rohr(p.get("technik") or "", _z(p.get("laenge")), pk, w, _z((maschine or {}).get("min_teil")),
                    _schluessel(r), fr.maschinengrenzen(maschine))
    return _befunde_sortiert(befunde + _masse(p, profil, w, r) + _spannbereich(p, maschine, r)
                             + _entladen(p, maschine, r)
                             + _klemmt(p, r)
                             + _naht_suche(p, profil, r) + _gegenflansch(p, profil, r))


def _spannbereich(p, maschine, r):
    """C5: Maschine kann „Teil am Stangenende“, das Teil darf aber wegen einer Kontur im Spannbereich nicht."""
    from . import stangenende
    if SPANNBEREICH not in r or not stangenende.kann(maschine):
        return ()
    from .schneidweg import _z
    greif = _z((maschine or {}).get("greiferrest"))
    grund = stangenende.frei(p, maschine, greif, p.get("b_gerade") != "nein")
    if not grund.startswith("Kontur "):
        return ()
    return (Befund(SPANNBEREICH, r[SPANNBEREICH][1], grund + ": das Teil darf nicht ans Stangenende"),)


NAHT_NICHT_SUCHBAR = ("Halbflachoval", "RP-Profil", "Sonderprofil", "Vieleckrohr")


def _naht_suche(p, profil, r):
    """C3: feste Nahtlage an einem Profil, an dem die Maschine keine Naht sucht."""
    from . import naht
    if NAHT_SUCHE not in r or (profil or {}).get("form") not in NAHT_NICHT_SUCHBAR or naht.vorgabe(p) != naht.FEST:
        return ()
    return (Befund(NAHT_SUCHE, r[NAHT_SUCHE][1], f"Naht am {profil['form']} nicht suchbar: Stange von Hand "
                                                   "ausrichten (Zeit je Stange: Stangenwechsel SN)"),)


def _gegenflansch(p, profil, r):
    """G4: Konturen in den Flanschen eines U- oder C-Profils (der Strahl tritt in den Innenraum aus)."""
    from . import schneidweg as sw, skizze as sk
    if FLANSCH_GEGENUEBER not in r or (profil or {}).get("form") not in ("U-Profil", "C-Profil"):
        return ()
    e = sw.lesen(p.get("technik")) if p.get("technik") else None
    konturen = (e or {}).get("konturen") or []
    nr = [d for d in sk.lagen(konturen, sw._z(p.get("laenge")))
          if str((d.get("eingabe") or {}).get("seite") or "").startswith("Flansch")
          and d.get("art") not in (sw.SCHLITZ, sw.AUSKLINKUNG, *sw.GRAVUREN)]
    if not nr:
        return ()
    return (Befund(FLANSCH_GEGENUEBER, r[FLANSCH_GEGENUEBER][1],
                   f"{len(nr)} Kontur(en) im Flansch: der Strahl trifft danach den gegenüberliegenden Flansch innen "
                   "(Brandspur) – Abstandsblech oder Sichtseite prüfen" + _lage_rohr(nr[0]["eingabe"], nr[0]["x"]),
                   _zeilen(nr)),)


def _entladen(p, maschine, r):
    """C4: Teil über der Entladegrenze (Länge; Gewicht nur mit Profil und Werkstoff in der Kalkulation)."""
    from . import zeit_zusatz
    if ENTLADEN not in r:
        return ()
    grund = zeit_zusatz.entnahme_grund(p, maschine, None)
    return (Befund(ENTLADEN, r[ENTLADEN][1], grund),) if grund else ()


def _klemmt(p, r):
    """G6: Teil löst sich nicht (komplexer Anschnitt an Ende B), Vorschlag Teil wenden."""
    from . import wenden
    if KLEMMT not in r:
        return ()
    t = wenden.klemmt(p)
    return (Befund(KLEMMT, r[KLEMMT][1], t),) if t else ()


# ------------------------------------------------------------------ Blech
def blech(e, zs, zeilen=None, kantbarkeit=True, einst=None):
    """Befunde eines Blechteils aus dem Blech-Editor: e = Eingaben, zs = blech.zuschnitt(e). Konturen mit x/y
    im Zuschnitt; Rand = Abstand zur Außenkontur (Polygon bzw. Rechteck laenge × breite). kantbarkeit=False lässt
    die Kantbarkeit weg (der Blech-Editor zeigt sie schon); einst = Einstellungen 'blech_kant_…' (fehlende:
    Vorgaben)."""
    from . import blech as bl, schneidweg as sw, skizze as sk
    r = regeln(zeilen)
    s = sw._z(e.get("dicke"))
    out = []
    if not zs or s <= 0:
        return out
    konturen = e.get("konturen") or []
    if BOHRUNG_KLEIN in r:
        g, stufe = r[BOHRUNG_KLEIN]
        nr = [i for i, z in enumerate(konturen) if z.get("art") in (sw.BOHRUNG, sw.SENKUNG)
              and 0.5 < sw._z(z.get("d")) < g * s - 1e-9]
        klein = [konturen[i] for i in nr]
        if klein:
            n = sum(max(int(sw._z(z.get("anzahl")) or 1), 1) for z in klein)
            d = min(sw._z(z["d"]) for z in klein)
            out.append(Befund(BOHRUNG_KLEIN, stufe, f"{n} Bohrung(en) ab Ø {_zahl(d)} mm unter {_zahl(g)} × Dicke "
                                                    f"({_zahl(g * s)} mm)" + _lage_blech(klein[0]), nr))
    punkte = zs.get("punkte")
    minx = min((x for x, _ in punkte), default=0.0) if punkte else 0.0
    miny = min((y for _, y in punkte), default=0.0) if punkte else 0.0
    aussen = ([(x - minx, y - miny) for x, y in punkte] if punkte else
              [(0.0, 0.0), (zs["laenge"], 0.0), (zs["laenge"], zs["breite"]), (0.0, zs["breite"])])
    teile = []
    for i, z in enumerate(konturen):
        if z.get("x") is None or z.get("y") is None or z.get("art") in sw.GRAVUREN:
            continue
        pts = sk.umriss_kontur(z)
        if not pts:
            continue
        cx, cy = sw._z(z["x"]) - minx, sw._z(z["y"]) - miny
        teile.append(([(cx + dx, cy + dq) for dx, dq in pts], dict(zeile=i, eingabe=z, x=z["x"], y=z["y"])))
    if RAND in r:
        g, stufe = r[RAND]
        nah = []
        for pts, d in teile:
            if not all(_innen(p, aussen) for p in pts):
                rest = 0.0
            else:
                rest = min(_abstand_punkt_strecke(p, aussen[k - 1], aussen[k]) for p in pts
                           for k in range(len(aussen)))
            if rest < g * s - 1e-9:
                nah.append((rest, d))
        if nah:
            rest, d = min(nah, key=lambda t: t[0])
            out.append(Befund(RAND, stufe, f"{len(nah)} Kontur(en) näher als {_zahl(g)} × Dicke ({_zahl(g * s)} mm) "
                                           f"an der Blechkante, kleinster Abstand {_zahl(rest)} mm"
                                           + _lage_blech(d["eingabe"]), _zeilen(x[1] for x in nah)))
    if STEG in r:
        g, stufe = r[STEG]
        paare = stege(teile, g * s)
        if paare:
            i, j, dmin = min(paare, key=lambda t: t[2])
            a, b = teile[i][1], teile[j][1]
            out.append(Befund(STEG, stufe, f"{len(paare)} Steg(e) unter {_zahl(g)} × Dicke ({_zahl(g * s)} mm), "
                                           f"schmalster {_zahl(dmin)} mm zwischen Kontur {a['zeile'] + 1} und "
                                           f"{b['zeile'] + 1}" + _lage_blech(a["eingabe"]),
                              _zeilen(teile[k][1] for i_, j_, _ in paare for k in (i_, j_))))
    if kantbarkeit and KANTBARKEIT in r:
        texte = [t for t in bl.kantbarkeit(e, zs, einst) if not t.endswith(bl.NICHT_GEPRUEFT)]
        if texte:
            out.append(Befund(KANTBARKEIT, r[KANTBARKEIT][1],
                              "; ".join(t.split(": ", 1)[-1] for t in texte)))
    return _befunde_sortiert(out)


def _lage_blech(z):
    if z.get("x") is None or z.get("y") is None:
        return ""
    return f" (bei x = {_zahl(z['x'], 0)}, y = {_zahl(z['y'], 0)} mm)"


def blech_position(p, zeilen=None, einst=None):
    """Befunde einer Blech-Position (Zukaufteil aus dem Blech-Editor, technik); einst = Einstellungen (die
    'blech_kant_…' gelten für die Kantbarkeit wie im Blech-Editor)."""
    if not p.get("technik"):
        return []
    kant = tuple(sorted((n, v) for n, v in (einst or {}).items() if n.startswith("blech_kant_") and v is not None))
    return list(_blech_position(p["technik"], _schluessel(regeln(zeilen)), kant))


@functools.lru_cache(maxsize=2048)
def _blech_position(technik, r_key, kant):
    from . import dauermerker
    return tuple(_dauer("dfm.blech_position", (dauermerker.pruefsumme(technik), r_key, kant),
                        lambda: list(_blech_position_rechnen(technik, r_key, kant))))


def _blech_position_rechnen(technik, r_key, kant):
    from . import blech as bl
    e = bl.lesen(technik)
    if not e:
        return ()
    try:
        zs = bl.zuschnitt(e)
    except ValueError:
        return ()
    zeilen = [dict(regel=n, aktiv="ja", grenzwert=g, stufe=s) for n, g, s in r_key]
    zeilen += [dict(regel=n, aktiv="nein") for n in REGELN if n not in {k for k, _, _ in r_key}]
    return tuple(blech(e, zs, zeilen, einst=dict(kant)))


def status(befunde):
    """Statustext aus den Befunden ('WARNUNG: Steg zu schmal: …', weitere als Anzahl) oder None."""
    if not befunde:
        return None
    b = befunde[0]
    mehr = len(befunde) - 1
    return f"{b.stufe}: {b.zeile()}" + (f" (+{mehr} weitere Prüfung{'en' if mehr > 1 else ''})" if mehr else "")

