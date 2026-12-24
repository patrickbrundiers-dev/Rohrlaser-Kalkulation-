"""Drehzeit, Verfahrwege und Eckzeit aus der Maschinendynamik statt fester Zeiten (Patrick 12.11.2026 „Ja,
berechnen“, Plan ArTube-Unterlagen).

Maschinenfelder (leer = feste Zeiten wie bisher):
- 'Eilgang X [m/min]' und 'Beschleunigung X [m/s²]': Leerweg längs des Rohrs zwischen zwei Konturen;
- 'Drehzahl Spannfutter [U/min]' und 'Drehbeschleunigung [°/s²]': Drehen zur Seite der nächsten Kontur;
- 'Schneidbeschleunigung [m/s²]': an jeder Ecke bremst der Kopf auf 0 und beschleunigt wieder; Zeitverlust gegen
  gleichmäßige Fahrt = Vorschub ÷ Beschleunigung. Mit N₂ ab 6 mm gilt höchstens die Grenze aus LT8.20 Tabelle 6-1.

Bewegung mit Trapezprofil: kurzer Weg s ≤ v²/a nur Beschleunigen und Bremsen (2 × √(s/a)), sonst s/v + v/a.
Längs- und Drehbewegung laufen gleichzeitig, es zählt die längere. Die Konturen werden in der Reihenfolge ihrer
Lage längs des Rohrs angefahren (wie die Maschine von Ende A nach Ende B). Konturen ohne Lage: feste Zeiten.
Ohne Qt."""
import json
import math
from .zahlen import float_oder_0 as _n  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion
from .zahlen import ist_zahl as _zahl  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion

EPS = 1e-9
# Beschleunigungsgrenze der Schneidwerkzeuge mit N₂ [m/s²] ab Wand [mm] (LT8.20 Tabelle 6-1)
SCHNEID_BESCHL = ((6.0, 3.0), (8.0, 1.0), (10.0, 0.75), (12.0, 0.2))
KASTEN_WINKEL = {"oben": 0.0, "vorne": 90.0, "unten": 180.0, "hinten": 270.0}


def bewegung(s, v, a):
    """Zeit [s] für den Weg s mit Höchstgeschwindigkeit v und Beschleunigung a (gleiche Einheit, z. B. m, m/s,
    m/s²); 0 ohne Weg."""
    s, v, a = abs(_n(s)), _n(v), _n(a)
    if s <= EPS or v <= 0 or a <= 0:
        return 0.0
    if s <= v * v / a:
        return 2 * math.sqrt(s / a)
    return s / v + v / a


def aktiv_verfahren(m):
    m = m or {}
    return _n(m.get("eilgang_x")) > 0 and _n(m.get("beschl_x")) > 0


def aktiv_drehen(m):
    m = m or {}
    return _n(m.get("drehzahl")) > 0 and _n(m.get("beschl_dreh")) > 0


def winkel_der_seite(seite):
    """Drehwinkel [°] einer Seitenangabe (Kasten: oben/vorne/unten/hinten, Rundrohr: Winkeltext); None unbekannt."""
    from . import skizze as sk
    t = str(seite or "")
    for name, w in KASTEN_WINKEL.items():
        if t == name or t.endswith(name):
            return w
    return sk.winkel_aus_text(t) if t else None


def folge(lagen, m=None, laenge=None, profil=None, fenster=None):
    """Anfahrpunkte [(x [mm], Winkel [°] oder None)] in Schneidfolge; None, wenn eine Kontur keine Lage hat. Ohne
    Dynamik längs des Rohrs sortiert; mit Eilgang und Drehzahl der Maschine (m) die Folge mit der kürzesten Leerzeit
    (schneidfolge.tour, Patrick 16.11.2026 „so wenig unnötige Wege wie nötig“) vom Anfangsschnitt (x = 0) zum
    Endschnitt (x = laenge). Phase 6 G3: mit profil und Kopfweg (kopfweg_aktiv) sind die Kosten der echte Leerweg
    leerweg_s (Heben über die Kante, Froschsprung, Einschwingen), damit die Folge Kopfhübe spart. fenster [mm]:
    hinter dem Kopf bleiben höchstens so weit unbearbeitete Konturen (Einstellung ueberfahren_max, Patrick 17.11.2026
    „100 mm darf keine unbearbeitete Geometrie liegen“)."""
    pkt = []
    for d in lagen:
        if d.get("x") is None or d.get("verteilt"):
            return None
        ein = d.get("eingabe") or {}
        pkt.append((_n(d["x"]) + _n(ein.get("_dx")), winkel_der_seite(ein.get("seite"))))
    pkt.sort(key=lambda t: t[0])
    if not aktiv_verfahren(m) or len(pkt) < 3:
        return pkt
    # Folge je Eingabe merken (Supportpaket Patrick 18.11.2026: 26 Rohre mit vielen Konturen, jede Kalkulation,
    # der Maschinenvergleich und jedes Neuladen suchten dieselbe Folge neu, 0,2-0,3 s je Teil und Lauf); die Folge
    # hängt nur an den Punkten, der Maschine, Länge, Profil und Fenster: gleiche Eingaben, gleiche Folge
    try:
        schluessel = (tuple(pkt), json.dumps(m, sort_keys=True, default=str), laenge,
                      json.dumps(profil, sort_keys=True, default=str) if profil is not None else None, fenster)
        hash(schluessel)
    except (TypeError, ValueError):
        schluessel = None
    gemerkt = _FOLGE_MERK.get(schluessel) if schluessel is not None else None
    if gemerkt is not None:         # get statt in + []: der Maschinenvergleich rechnet auch im Hintergrund-Thread
        return list(gemerkt)
    reihe = _folge_dauer(schluessel, pkt, m, laenge, profil, fenster)
    if schluessel is not None:
        if len(_FOLGE_MERK) >= _FOLGE_MERK_MAX:
            _FOLGE_MERK.clear()
        _FOLGE_MERK[schluessel] = tuple(reihe)
    return reihe


_FOLGE_MERK = {}
_FOLGE_MERK_MAX = 5000


def _folge_dauer(schluessel, pkt, m, laenge, profil, fenster):
    """Folge über den Programmstart hinaus gemerkt (dauermerker, Großes System-Update 19.11.2026): abgelegt wird nur
    die Reihenfolge als Liste der Indizes in pkt; die Punkte selbst kommen immer aus den Eingaben. Ein gemerkter Wert,
    der keine Umordnung von pkt ist, gilt als nicht gemerkt."""
    from . import dauermerker
    if schluessel is None:
        return _folge_rechnen(pkt, m, laenge, profil, fenster)
    s = dauermerker.schluessel("folge2", pkt, schluessel[1], laenge, schluessel[3], fenster)   # 2: Drehvorrang
    idx = dauermerker.holen("dynamik.folge", s)
    if isinstance(idx, list) and all(type(i) is int for i in idx) and sorted(idx) == list(range(len(pkt))):
        return [pkt[i] for i in idx]
    reihe = _folge_rechnen(pkt, m, laenge, profil, fenster)
    idx = _indizes(pkt, reihe)
    if idx is not None:
        dauermerker.ablegen("dynamik.folge", s, idx)
    return reihe


def _indizes(pkt, reihe):
    """Indizes in pkt, die reihe ergeben (gleiche Punkte der Reihe nach), oder None."""
    frei = {}
    for i, p in enumerate(pkt):
        frei.setdefault(p, []).append(i)
    try:
        idx = [frei[p].pop(0) for p in reihe]
    except (KeyError, IndexError, TypeError):
        return None
    return idx if len(idx) == len(pkt) and [pkt[i] for i in idx] == list(reihe) else None


def _folge_rechnen(pkt, m, laenge, profil, fenster):
    """Folge der Anfahrpunkte (Teil von folge, ohne Merker)."""
    from .schneidfolge import DREH_VORRANG, gedreht, tour
    v, a = _n(m["eilgang_x"]) / 60, _n(m["beschl_x"])
    dreh = aktiv_drehen(m)
    vw, aw = _n(m.get("drehzahl")) * 6.0, _n(m.get("beschl_dreh"))
    kopf = kopfweg_aktiv(m)

    def t(p, q):
        if profil is not None and kopf:
            return leerweg_s(p, q, m, profil)
        tx = bewegung(abs(q[0] - p[0]) / 1000, v, a)
        tw = bewegung(abs((q[1] - p[1] + 180) % 360 - 180), vw, aw) \
            if dreh and p[1] is not None and q[1] is not None else 0.0
        return max(tx, tw)
    s = lambda j: t((0.0, None), pkt[j])                                  # noqa: E731
    e = (lambda i: t(pkt[i], (_n(laenge), None))) if laenge else None    # noqa: E731
    # Kosten je Paar nur einmal rechnen (2-opt fragt dieselben Paare in jeder Runde: STEP 553591 mit 60 Konturen,
    # 79.000 Leerwege je Öffnen des Editors, Patrick 17.11.2026); gleiche Werte, gleiche Folge
    merk = {}

    def kosten(i, j):
        w = merk.get((i, j))
        if w is None and (i, j) not in merk:
            # Patrick 30.11.2026 „so wenig Drehungen wie nötig bei den jetzigen Regeln“: jede Drehung des Rohrs
            # zwischen zwei Konturen kostet mehr als jeder Leerweg, darunter gilt die kürzeste Leerzeit
            w = merk[(i, j)] = t(pkt[i], pkt[j]) + (DREH_VORRANG if gedreht(pkt[i][1], pkt[j][1]) else 0.0)
        return w
    reihe = [pkt[i] for i in tour(len(pkt), kosten, s, e, lambda i: pkt[i][0], fenster, genau=True)]

    def gesamt(r):
        return sum(t(p, q) for p, q in zip([(0.0, None)] + r, r + ([(_n(laenge), None)] if laenge else [r[-1]]))) \
            + DREH_VORRANG * sum(1 for p, q in zip(r, r[1:]) if gedreht(p[1], q[1]))
    return reihe if gesamt(reihe) < gesamt(pkt) - 1e-9 else pkt


def kopfweg_aktiv(m):
    """Phase 5: Leerwege mit Kopfweg rechnen (Feld 'Kopf heben ab Weg' und Kopfhub Z mit Eilgang/Beschleunigung Z)."""
    m = m or {}
    return _zahl(m.get("hub_ab_weg")) and _n(m.get("hub_z")) > 0 and _n(m.get("eilgang_z")) > 0 \
        and _n(m.get("beschl_z")) > 0


def _hub_t(h_mm, m):
    """Kopf um h [mm] heben oder senken [s] mit Eilgang und Beschleunigung Z."""
    return bewegung(_n(h_mm) / 1000, _n(m.get("eilgang_z")) / 60, _n(m.get("beschl_z")))


def _flaeche_abstand(profil, w):
    """Abstand Achse – Fläche [mm] der Seite mit Winkel w, wie das Profil liegt (skizze.Querschnitt, wie im 3D):
    oben/unten halbe Höhe H, vorne/hinten halbe Breite B. Rechteckrohre liegen mit der Breitseite oben, die Fläche
    oben hat also den Abstand der halben kleineren Abmessung (Hinweis 3D-Editor-Thread 16.11.2026)."""
    oben = round(_n(w)) % 180 == 0
    try:
        from . import skizze as sk
        qs = sk.Querschnitt(profil)
        if _n(qs.B) > 0 and _n(qs.H) > 0:
            return (_n(qs.H) if oben else _n(qs.B)) / 2
    except Exception as ausnahme:       # unbekanntes Profil: wie bisher aus A und B
        from . import protokoll
        protokoll.warnung(f"Dynamik: Querschnitt unbekannt, Abstand aus A und B ({type(ausnahme).__name__}: {ausnahme})")
    a = _n(profil.get("a"))
    b = _n(profil.get("b")) or a
    return (a if oben else b) / 2


def eck_radius(profil):
    """Größter Abstand Achse – Außenkante [mm], den die Ecken beim Drehen überstreichen: Kastenprofil halbe
    Diagonale mit Eckradius, offene und sonstige Profile halber Hüllkreis; Rundrohr None (dreht ohne Hub)."""
    if not profil or profil.get("form") == "Rundrohr":
        return None
    a = _n(profil.get("a"))
    b = _n(profil.get("b")) or a
    if a <= 0:
        return None
    if profil.get("form") in ("Quadratrohr", "Rechteckrohr"):
        from .stammdaten import _radius_wirksam
        r = min(_n(_radius_wirksam(profil)), a / 2, b / 2)
        return math.hypot(a / 2 - r, b / 2 - r) + r
    return math.hypot(a, b) / 2


def stange_mittel_kg(p, m, k):
    """Bewegtes Gewicht [kg] beim Schneiden des Teils: kg/m × Restlänge der Stange. Phase 6 G1: die Restlänge aus dem
    Schnittplan (p['_rest_mm'], Mittel über alle Teile der Position: das erste Teil einer Stange bewegt die ganze
    Stange, das letzte nur noch sich selbst); ohne Schnittplan (Stangenlänge + Teillänge) ÷ 2. None ohne Gewicht."""
    from .rechnen import kg_je_m
    kgm = kg_je_m(p.get("profil_id"), p.get("werkstoff_id"), k) if k else None
    if not kgm:
        return None
    if _n(p.get("_rest_mm")) > 0:
        return kgm * _n(p["_rest_mm"]) / 1000
    stange = _n((m or {}).get("max_stange")) or 6500.0
    return kgm * (stange + _n(p.get("laenge"))) / 2000


# Bezug für die Drehträgheit: Quadratrohr 60 × 60 (Trägheitsradius² dünnwandig (a + b)² ÷ 12 = 1.200 mm²)
TRAEGHEIT_BEZUG = 1200.0


def traegheit_quadrat(profil):
    """Trägheitsradius² [mm²] des Querschnitts um die Rohrachse (dünnwandig): Rundrohr (d/2)², Kasten- und andere
    Profile (a + b)² ÷ 12; None ohne Maße."""
    if not profil:
        return None
    a = _n(profil.get("a"))
    b = _n(profil.get("b")) or a
    if a <= 0:
        return None
    if profil.get("form") == "Rundrohr":
        return (a / 2) ** 2
    return (a + b) ** 2 / 12


def last_faktoren(m, kg, profil=None):
    """(Faktor Beschleunigung X, Faktor Drehbeschleunigung) bei bewegtem Gewicht kg (Phase 5, Patrick 16.11.2026 „je
    länger und schwerer, umso langsamer dreht und verfährt der Laser“): bis „volle Dynamik bis“ 1, darüber
    Beschleunigung X × √(Grenze ÷ Gewicht) (der Vorschubwagen trägt einen Teil selbst) und Drehbeschleunigung ×
    Grenze ÷ Trägheit. Phase 6 G1: die Trägheit wächst mit Gewicht × Trägheitsradius² des Querschnitts, bezogen auf
    ein Quadratrohr 60 × 60 (ein breites Rohr dreht bei gleichem Gewicht schwerer als ein schmales); nie unter dem
    Mindestanteil. Ohne Felder (1, 1)."""
    voll = _n((m or {}).get("dyn_voll_kg"))
    if voll <= 0 or not kg:
        return 1.0, 1.0
    mind = _n((m or {}).get("dyn_min")) / 100 or 0.0
    r2 = traegheit_quadrat(profil)
    j = kg * (r2 / TRAEGHEIT_BEZUG if r2 else 1.0)
    fx = 1.0 if kg <= voll else max(mind, math.sqrt(voll / kg))
    fd = 1.0 if j <= voll else max(mind, voll / j)
    return fx, fd


def mit_last(m, kg, profil=None):
    """Maschine mit den Beschleunigungen für das bewegte Gewicht (last_faktoren); unverändert ohne Last."""
    fx, fd = last_faktoren(m, kg, profil)
    if fx >= 1 and fd >= 1:
        return m
    m = dict(m)
    if _n(m.get("beschl_x")):
        m["beschl_x"] = _n(m["beschl_x"]) * fx
    if _n(m.get("beschl_dreh")):
        m["beschl_dreh"] = _n(m["beschl_dreh"]) * fd
    return m


def leerweg_art(p, q, m, profil=None):
    """Leerweg vom Punkt p zum Punkt q (je (x [mm], Winkel [°] oder None)) wie der Laserkopf fährt (Phase 5, Patrick
    16.11.2026 „Kopf um das Material heben bei einer Drehung, bei längeren Wegen Kopf heben“):
    - Drehung über eine Kante (Kasten- und offene Profile, Winkel ändert sich): Kopf heben, bis die Ecke mit dem
      Sicherheitsabstand darunter durchdreht (Eckradius − Abstand der Fläche + Sicherheit, mindestens Kopfhub),
      drehen und verfahren, senken auf die Zielfläche: t_hoch + max(tx, tw) + t_runter;
    - Weg ab „Kopf heben ab Weg“: Froschsprung (Heben während der Fahrt) max(tx, tw, Heben + Senken), ohne
      Froschsprung nacheinander;
    - kürzerer Weg: Kopf bleibt unten, max(tx, tw).
    Danach je Anfahrt das Einschwingen der Abstandsregelung. Ergebnis dict(hub='kein'|'sprung'|'drehen',
    hoehe_mm, weg_mm, t_s); ohne Dynamik X t_s = None."""
    m = m or {}
    (x0, w0), (x1, w1) = p, q
    v, a = _n(m.get("eilgang_x")) / 60, _n(m.get("beschl_x"))
    tx = bewegung((_n(x1) - _n(x0)) / 1000, v, a)
    dw = abs((_n(w1) - _n(w0) + 180) % 360 - 180) if w0 is not None and w1 is not None else 0.0
    tw = bewegung(dw, _n(m.get("drehzahl")) * 6.0, _n(m.get("beschl_dreh"))) if dw > EPS and aktiv_drehen(m) else 0.0
    r_quer = (_n((profil or {}).get("a")) / 2) if profil else 0.0
    weg = math.hypot(_n(x1) - _n(x0), r_quer * math.radians(dw))
    regel = _n(m.get("zeit_regelung"))
    t_s = max(tx, tw) + regel if aktiv_verfahren(m) else None
    if not kopfweg_aktiv(m):
        return dict(hub="kein", hoehe_mm=0.0, weg_mm=weg, t_s=t_s)
    hub = _n(m.get("hub_z"))
    eck = eck_radius(profil) if dw > EPS else None
    if eck is not None:
        s = _n(m.get("hub_sicherheit"))
        hoch = max(hub, eck - _flaeche_abstand(profil, w0) + s)
        runter = max(hub, eck - _flaeche_abstand(profil, w1) + s)
        t = _hub_t(hoch, m) + max(tx, tw) + _hub_t(runter, m) + regel
        return dict(hub="drehen", hoehe_mm=hoch, weg_mm=weg, t_s=t if t_s is not None else None)
    if weg >= _n(m.get("hub_ab_weg")) - EPS and weg > EPS:
        th = 2 * _hub_t(hub, m)
        t = (max(tx, tw, th) if m.get("froschsprung") != "nein" else th + max(tx, tw)) + regel
        return dict(hub="sprung", hoehe_mm=hub, weg_mm=weg, t_s=t if t_s is not None else None)
    return dict(hub="kein", hoehe_mm=0.0, weg_mm=weg, t_s=t_s)


def leerweg_s(p, q, m, profil=None):
    """Zeit des Leerwegs p → q [s] (leerweg_art), None ohne Dynamik X; Kostenfunktion für die Schneidfolge."""
    return leerweg_art(p, q, m, profil)["t_s"]


def verfahrzeit(m, lagen, laenge=None, profil=None, fenster=None):
    """Leerwege zwischen den Konturen eines Teils [s] (Verfahren längs und Drehen, gleichzeitig) oder None, wenn
    die Dynamik nicht eingetragen ist oder Lagen fehlen. Mit laenge: vom Anfangsschnitt (x = 0) zur ersten und von
    der letzten Kontur zum Endschnitt (x = Länge). Mit profil und Kopfweg (kopfweg_aktiv, Phase 5): je Leerweg
    leerweg_s mit Heben, Drehen über die Kante und Einschwingen. fenster: wie folge. Ohne Konturen (nur Abschnitte,
    Patrick 17.11.2026 „bei Rohren mit nur Abschnitten … wird ja auch verfahren“) mit laenge der Weg vom Anfangs- zum
    Endschnitt."""
    if not aktiv_verfahren(m) or (not lagen and not laenge):
        return None
    m = m or {}
    mit_kopf = profil is not None and kopfweg_aktiv(m)
    pkt = folge(lagen, m, laenge, profil if mit_kopf else None, fenster)
    if pkt is None:
        return None
    if laenge:
        pkt = [(0.0, None)] + pkt + [(_n(laenge), None)]
    if mit_kopf:
        return sum(leerweg_s(p0, p1, m, profil) for p0, p1 in zip(pkt, pkt[1:]))
    v, a = _n(m["eilgang_x"]) / 60, _n(m["beschl_x"])
    dreh = aktiv_drehen(m)
    vw, aw = _n(m.get("drehzahl")) * 6.0, _n(m.get("beschl_dreh"))     # U/min -> °/s
    t = 0.0
    for (x0, w0), (x1, w1) in zip(pkt, pkt[1:]):
        tx = bewegung((x1 - x0) / 1000, v, a)
        tw = 0.0
        if dreh and w0 is not None and w1 is not None:
            tw = bewegung(abs((w1 - w0 + 180) % 360 - 180), vw, aw)
        t += max(tx, tw)
    return t


def schneid_beschleunigung(m, wand, gas):
    """Beschleunigung an Ecken [m/s²]: Maschinenfeld, mit N₂ ab 6 mm höchstens Tabelle 6-1; None = nicht
    eingetragen."""
    a = _n((m or {}).get("beschl_schnitt"))
    if a <= 0:
        return None
    if gas == "N₂":
        for ab, grenze in SCHNEID_BESCHL:
            if _n(wand) >= ab - EPS:
                a = min(a, grenze) if grenze > 0 else a
    return a


def ecke_s(vorschub_mm_min, a):
    """Zeitverlust je Ecke [s]: Bremsen auf 0 und wieder Beschleunigen gegen gleichmäßige Fahrt = v / a."""
    v = _n(vorschub_mm_min) / 60000
    return v / a if a and v > 0 else 0.0


# --- Plan „Laserzeit vollständig berechnen“ Phase 2 (Patrick 16.11.2026): Radien, Ecken und kleine Konturen -------

def radius_s(vorschub_mm_min, r_mm, a_schnitt, m, winkel=90.0):
    """Mehrzeit [s] eines Radius bzw. einer Ecke (E2) gegenüber dem Bogen mit Vorschub: die Zeit am Radius ist der
    größte Wert aus Bogen ÷ Vorschub, Bogen ÷ √(Schneidbeschleunigung × Radius) (Querbeschleunigung) und dem
    Drehen um den Winkel mit Drehzahl und Drehbeschleunigung des Spannfutters (Kastenprofil: die Wand dreht an der
    Ecke um 90°). Scharfe Ecke (r = 0): Bremsen und Beschleunigen = Vorschub ÷ Schneidbeschleunigung. Ohne
    Schneidbeschleunigung und ohne Drehdynamik 0."""
    v = _n(vorschub_mm_min) / 60.0                       # [mm/s]
    if v <= 0:
        return 0.0
    r, a = max(0.0, _n(r_mm)), _n(a_schnitt) * 1000.0    # [mm], [mm/s²]
    bogen = math.pi / 2 * r * _n(winkel) / 90.0
    t_bahn = bogen / v
    t = t_bahn
    if a > 0:
        t = max(t, bogen / math.sqrt(a * r)) if r > EPS else t + v / a
    if aktiv_drehen(m):
        m = m or {}
        t = max(t, bewegung(_n(winkel), _n(m["drehzahl"]) * 6.0, _n(m["beschl_dreh"])))
    return max(0.0, t - t_bahn)


def kontur_dyn_s(lagen, vorschuebe, klasse, a_schnitt, bahn=False):
    """Mehrzeit [s] kleiner Konturen aus der Schneidbeschleunigung (E3): runde Teile (Bohrung, Senkung, Lochfeld,
    Langloch, Eckradien) laufen höchstens mit √(a × r), scharfe Ecken kosten Vorschub ÷ a. vorschuebe = (groß,
    mittel, klein) [mm/min], klasse(Hüllmaß) -> 0 klein, 1 mittel, 2 groß. Ohne Schneidbeschleunigung 0. bahn
    (Phase 6 G2): je Kontur dazu Anfahren aus dem Stand und Bremsen am Ende (start_stop_s)."""
    from .schneidweg import (AUSKLINKUNG, BOHRUNG, LANGLOCH, LOCHFELD, RECHTECK, SCHLITZ, SENKUNG, _z)
    a = _n(a_schnitt) * 1000.0
    if a <= 0:
        return 0.0
    h, i_, j = vorschuebe
    t = 0.0
    for d in lagen or ():
        e, art = d.get("eingabe") or {}, d.get("art")
        hk = _n(d.get("huelle"))
        v_mm_min = (j, i_, h)[klasse(hk)] if hk > 0 else h
        v = _n(v_mm_min) / 60.0
        if v <= 0:
            continue
        boegen, ecken = [], 0           # (Radius, Bogenlänge) und scharfe Ecken
        if art in (BOHRUNG, SENKUNG, LOCHFELD):
            r = _z(e.get("d")) / 2
            boegen.append((r, 2 * math.pi * r))
        elif art == LANGLOCH:
            r = _z(e.get("b")) / 2
            boegen.append((r, 2 * math.pi * r))
        elif art in (RECHTECK, AUSKLINKUNG):
            n_e = 4 if art == RECHTECK else 2
            r = _z(e.get("r"))
            if r > 0 and not _z(e.get("fase")):
                boegen += [(r, math.pi / 2 * r)] * n_e
            else:
                ecken += n_e * (2 if _z(e.get("fase")) else 1)
        elif art == SCHLITZ:
            ecken += 2
        v_rund = v
        for r, lg in boegen:
            if r <= EPS:
                continue
            v_max = math.sqrt(a * r)
            if v_max < v:
                t += lg / v_max - lg / v
                v_rund = min(v_rund, v_max)
        t += ecken * v / a
        if bahn:
            t += start_stop_s(_kontur_laenge(e), v_rund if art in (BOHRUNG, SENKUNG, LOCHFELD) else v, a)
    return t


def _kontur_laenge(e):
    """Schnittlänge einer Kontur [mm] (schneidweg.kontur, eine Kopie); 0 bei unvollständigen Maßen."""
    from .schneidweg import kontur
    try:
        return kontur(dict(e, anzahl=1, kopien=None))[0]
    except (ValueError, TypeError, KeyError):
        return 0.0


def start_stop_s(laenge_mm, v_mm_s, a_mm_s2):
    """Phase 6 G2 (Patrick 16.11.2026 „Vorschub nie 100 %“): Mehrzeit [s] einer Kontur, die nach dem Einstechen aus
    dem Stand auf Vorschub beschleunigt und am Ende bremst, gegenüber Fahrt mit vollem Vorschub; kurze Konturen
    erreichen den Vorschub nie (Trapez- bzw. Dreieckprofil wie bewegung)."""
    lg, v, a = _n(laenge_mm), _n(v_mm_s), _n(a_mm_s2)
    if lg <= EPS or v <= 0 or a <= 0:
        return 0.0
    return max(0.0, bewegung(lg, v, a) - lg / v)
