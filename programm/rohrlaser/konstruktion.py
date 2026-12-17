"""Konstruktionskern des Rahmen- und Gestellgenerators 2.0 (Phase 1, Patrick 11.12.2026 „Freigeben wie empfohlen“),
ohne Qt. Eine Konstruktion ist ein räumliches Liniengerüst: Knoten (Punkte), Elemente (Rohr von Knoten zu Knoten mit
eigenem Profil, Werkstoff und Drehung) und Verbindungen an den Knoten. Daraus rechnet berechnen() Länge, Enden und
Einbaulage jedes Rohrs und die Stöße – im selben Format wie rahmen.bauen, damit das Angebot, Satz in 3D,
Steckverbindungen, Knickrahmen und Montagefolge unverändert damit arbeiten.

Datenmodell (JSON, gespeichert später in angebote.satz_daten[Satz]["konstruktion"]):
  version 1, einheit mm, nachkomma (Rundung der Rohrlänge, Vorgabe 2), profil_id / werkstoff_id (Vorgaben),
  hoch (Achse nach oben: y im Editor wie die 3D-Ansicht, z bei den Adaptern; fehlt = z),
  parameter {Name: Zahl oder Rechnung}, knoten [{id, x, y, z}] (Zahl oder Rechnung mit Parametern, rechenformel),
  elemente [{id, von, bis, name, gruppe, profil_id, werkstoff_id, drehung, oben, ueberstand_von, ueberstand_bis,
  konturen, bohrungen}], verbindungen [{knoten, art, …}], stecken, knick, hochkant (alle Profile um 90° gedreht).
  bohrungen (Phase 5) [{d, x, ab: "von"/"bis", anzahl, abstand, richtung: [x, y, z] Welt, durch}]: x ab dem
  Rohrende (mit Überstand) an der Seite ab, Bohrachse in Weltrichtung; der Kern macht daraus Konturen des
  Schneidweg-Rechners (Seite aus der Einbaulage), damit bleibt eine Bohrung beim Spiegeln richtig (spiegeln()).

Verbindungen in Phase 1 (fest angegeben; die automatische Wahl kommt in Phase 3):
  gehrung  {knoten, art: "gehrung", elemente: [E1, E2]}: beide Enden mit halbem Knickwinkel, lange Seite außen,
           Länge Spitze zu Spitze (wie rohrzug); gleiches Maß in der Knickebene, Knick in einer Profilebene.
  stumpf   {knoten, art: "stumpf", durchlauf: E1, anschluss: [E2, …]}: E1 läuft durch (endet E1 am Knoten, reicht
           es bündig bis zur Außenseite der anderen), die anderen stoßen gerade an seine Seitenfläche (Rundrohr an
           Rundrohr: Sattel). Der Knoten darf mitten auf E1 liegen (T-Stoß). Nur rechtwinklig auf eine Seitenfläche;
           schräge Stöße und Gegenrohr-Enden kommen mit der Verbindungslogik (Phase 3) und sind bis dahin rot.
Ein Ende ohne Verbindung ist gerade und endet am Knoten; ueberstand_von/bis (Zahl oder Rechnung) verlängert ein Ende
über den Knoten.

Lage des Profils um die Achse: oben (Richtung für Y) und drehung (Grad) am Element; sonst bei ebener Konstruktion
Breite B quer zur Ebene (wie Rahmen-Assistent, nicht hochkant), räumlich Y nach der Hochachse hoch. Ein Rundrohr ohne Vorgabe legt
sich so, dass sein erstes Sattel-Ende ein einfacher Sattel ist (zweites Ende ggf. Gegenrohr mit Drehung).
Gleiche Rohre (auch andersherum oder um die Achse gedreht eingebaut, wenn der Querschnitt das erlaubt und keine
Konturen da sind) sind ein Teil mit mehreren Lagen. fugen() prüft das Ergebnis an den echten 3D-Netzen nach.

Nichts wird vereinfacht: was der Kern nicht exakt rechnen kann, ist ein roter Befund, und es gibt kein Ergebnis."""
import copy
import json

from . import konstruktion_geometrie as kg
from . import konstruktion_pruefung as kp
from . import rahmen, rechenformel
from . import skizze as sk

VERSION = 1
NACHKOMMA = 2
MAX_KNICK = 150.0       # Grad, wie rohrzug: größer = Gehrung über 75°
TOL_RECHT = 1e-6        # Kosinus: rechtwinklig


def neu(profil_id=None, werkstoff_id=None, hoch="y"):
    """Leere Konstruktion; hoch = Achse nach oben (y wie die 3D-Ansicht und Satz in 3D, z für die Adapter)."""
    return dict(version=VERSION, einheit="mm", nachkomma=NACHKOMMA, profil_id=profil_id, werkstoff_id=werkstoff_id,
                hoch=hoch, parameter={}, knoten=[], elemente=[], verbindungen=[], stecken=False, knick=False)


def text(k):
    """Kompakte JSON-Form zum Speichern (Schlüssel sortiert)."""
    return json.dumps(k, sort_keys=True, ensure_ascii=False)


def lesen(daten):
    """Konstruktion aus JSON-Text oder dict; ValueError bei fremder Version."""
    k = json.loads(daten) if isinstance(daten, str) else copy.deepcopy(daten)
    if not isinstance(k, dict) or k.get("version") != VERSION:
        raise ValueError(f"Konstruktion: Version {k.get('version') if isinstance(k, dict) else '?'} unbekannt.")
    for schluessel, leer in (("parameter", {}), ("knoten", []), ("elemente", []), ("verbindungen", [])):
        k.setdefault(schluessel, copy.deepcopy(leer))
    return k


def parameter_werte(k):
    """{Name: Zahl}; Parameter dürfen frühere Parameter nutzen. ValueError mit Namen bei Fehlern."""
    werte = {}
    for name, w in (k.get("parameter") or {}).items():
        try:
            werte[name] = _zahl(w, werte)
        except ValueError as f:
            raise ValueError(f"Parameter {name}: {f}") from None
    return werte


def _zahl(w, werte):
    if isinstance(w, (int, float)) and not isinstance(w, bool):
        return float(w)
    z = rechenformel.auswerten(str(w), werte)
    if z is None:
        raise ValueError("leer")
    return float(z)


def punkte(k):
    """(Knoten {id: (x, y, z)}, Befunde) mit ausgewerteten Rechnungen."""
    befunde, out = [], {}
    try:
        werte = parameter_werte(k)
    except ValueError as f:
        return {}, [kp.befund(kp.ROT, str(f))]
    for kn in k.get("knoten") or ():
        try:
            out[kn.get("id")] = tuple(_zahl(kn.get(a, 0), werte) for a in ("x", "y", "z"))
        except ValueError as f:
            befunde.append(kp.befund(kp.ROT, f"Knoten {kn.get('id')}: {f}", knoten=kn.get("id")))
    return out, befunde


class _El:
    """Rechenstand eines Elements."""

    def __init__(self, nr, e, k, pkt, profile, normal=None):
        self.nr, self.e, self.id = nr, e, e.get("id")
        self.pid = e.get("profil_id") or k.get("profil_id")
        self.wst = e.get("werkstoff_id") or k.get("werkstoff_id")
        self.profil = profile[self.pid]
        self.qs = sk.Querschnitt(self.profil)
        self.a, self.b = pkt[e["von"]], pkt[e["bis"]]
        self.z = kg.norm(kg.sub(self.b, self.a))
        oben = e.get("oben")
        if oben is None and normal is not None and abs(kg.skalar(self.z, normal)) < 1e-6:
            oben = kg.kreuz(self.z, normal)  # ebene Konstruktion: Breite B quer zur Ebene wie rahmen (nicht hochkant)
        dreh = float(e.get("drehung") or 0.0)
        if k.get("hochkant") and not self.qs.r:
            dreh += 90.0                # Schalter „Hochkant“: alle Profile um 90° gedreht (wie Rahmen-Assistent)
        self.x, self.y = kg.achsen(self.z, oben, dreh, k.get("hoch") or "z")
        self.frei = self.qs.r and not e.get("oben") and not e.get("drehung")    # Rundrohr: Lage um die Achse frei
        self.enden = {"a": {}, "b": {}}
        self.zug = {"a": 0.0, "b": 0.0}         # Verlängerung über den Knoten hinaus (negativ = kürzer)
        self.gehrung = {"a": 0.0, "b": 0.0}     # Anteil der Gehrung an zug (innere Kante: Mitte − Zug ≥ 0)
        self.belegt = {"a": None, "b": None}

    def ende_an(self, kn_id):
        if self.e.get("von") == kn_id:
            return "a"
        if self.e.get("bis") == kn_id:
            return "b"
        return None

    def weg(self, ende):
        """Einheitsrichtung vom Knoten des Endes ins Element hinein."""
        return self.z if ende == "a" else kg.mal(self.z, -1.0)

    def punkt(self, ende):
        return self.a if ende == "a" else self.b

    def halb(self, w):
        return kg.ausdehnung(self.qs, self.x, self.y, w)


def berechnen(k, profile):
    """Rohre der Konstruktion: dict(erg = wie rahmen.bauen oder None bei rotem Befund, befunde, status, elemente =
    {id: dict(nr, laenge, lage, eingaben)}). profile = {profil_id: Stammdaten-Zeile}."""
    pkt, befunde = punkte(k)
    befunde += kp.struktur(k, pkt, profile)
    befunde += kp.verbindungen(k, pkt)
    befunde += kp.knoten_ohne_verbindung(k)
    if kp.status(befunde) == kp.ROT:
        return dict(erg=None, befunde=befunde, status=kp.ROT, elemente={})
    els = {}
    normal = kg.ebene_normal({pkt[n] for e in k.get("elemente") or () for n in (e["von"], e["bis"])})
    for nr, e in enumerate(k.get("elemente") or (), 1):
        try:
            els[e["id"]] = _El(nr, e, k, pkt, profile, normal)
        except ValueError as f:
            befunde.append(kp.befund(kp.ROT, f"Element {e.get('id')}: {f}", element=e.get("id")))
    if kp.status(befunde) == kp.ROT:
        return dict(erg=None, befunde=befunde, status=kp.ROT, elemente={})
    _rund_ausrichten(k, els)
    stoss_plan = []
    for v in k.get("verbindungen") or ():
        if v.get("art") == "gehrung":
            befunde += _gehrung(v, els)
        else:
            befunde += _stumpf(v, els, pkt, stoss_plan)
    elemente, koerper = {}, []
    werte = parameter_werte(k)
    angesetzt = set()               # (Element, Knoten): Ende ist Gehrung oder stößt an, kann nicht überstehen
    for v in k.get("verbindungen") or ():
        for eid in (v.get("elemente") if v.get("art") == "gehrung" else v.get("anschluss")) or ():
            angesetzt.add((eid, v.get("knoten")))
    for el in els.values():
        for ende, feld in (("a", "ueberstand_von"), ("b", "ueberstand_bis")):
            try:
                ue = _zahl(el.e.get(feld) or 0.0, werte)
            except ValueError as f:
                befunde.append(kp.befund(kp.ROT, f"Element {el.id}: Überstand {f}.", element=el.id))
                continue
            if ue < 0:
                befunde.append(kp.befund(kp.ROT, f"Element {el.id}: Überstand kleiner 0.", element=el.id))
            kn = el.e.get("von" if ende == "a" else "bis")
            if ue > 0 and (el.id, kn) in angesetzt:
                befunde.append(kp.befund(kp.ROT, f"Element {el.id}: Überstand an {kn} geht nur, wenn {el.id} dort "
                                                 "durchläuft (Verbindung auf Stoß stellen).", element=el.id,
                                         knoten=kn))
            el.zug[ende] += ue
        mitte = kg.laenge(kg.sub(el.b, el.a))
        lg = mitte + el.zug["a"] + el.zug["b"]
        if mitte - el.gehrung["a"] - el.gehrung["b"] < -1e-6:
            befunde.append(kp.befund(kp.ROT, f"Element {el.id} ist für seine Gehrungen zu kurz.", element=el.id))
        if lg <= kp.TOL_PUNKT:
            befunde.append(kp.befund(kp.ROT, f"Element {el.id}: nach den Stößen bleibt keine Länge.", element=el.id))
            continue
        o = kg.sub(el.a, kg.mal(el.z, el.zug["a"]))
        lage = kg.lage_zahlen(o, el.z, el.x)
        n = int(k.get("nachkomma", NACHKOMMA))
        eingaben = dict(a=dict(el.enden["a"]), b=dict(el.enden["b"]),
                        konturen=copy.deepcopy(el.e.get("konturen") or []) + _bohrungen(el, lg, befunde))
        el.o, el.lage, el.laenge = o, lage, round(lg, n)
        elemente[el.id] = dict(nr=el.nr, laenge=el.laenge, lage=lage, eingaben=eingaben)
        koerper.append((el, eingaben))
    if kp.status(befunde) == kp.ROT:
        return dict(erg=None, befunde=befunde, status=kp.ROT, elemente=elemente)
    befunde += kp.fertigung(k, elemente, profile) + kp.kollision(k, elemente, profile)
    if kp.status(befunde) == kp.ROT:
        return dict(erg=None, befunde=befunde, status=kp.ROT, elemente=elemente)
    # Reihenfolge der Stöße: je Stecker (Körpernummer), Ende A vor Ende B (wie rahmen.bauen)
    stoss_plan.sort(key=lambda s_: (els[s_[1]].nr, s_[2]))
    stoesse = [_stoss(els[d], els[s], ende, pkt[kn]) for d, s, ende, kn in stoss_plan]
    erg = dict(teile=_teile(koerper, k), stoesse=stoesse, stecken=bool(k.get("stecken")),
               knick=bool(k.get("knick")))
    return dict(erg=erg, befunde=befunde, status=kp.status(befunde), elemente=elemente)


def _rund_ausrichten(k, els):
    """Rundrohr ohne Vorgabe zur Lage um die Achse: x quer zum ersten Rohr legen, an dem es anstößt; so bleibt das
    Ende ein einfacher Sattel bzw. ein Gegenrohr ohne Drehung (am zweiten Ende ggf. mit Drehung)."""
    for v in k.get("verbindungen") or ():
        if v.get("art") != "stumpf" or v.get("durchlauf") not in els:
            continue
        d = els[v["durchlauf"]]
        for n in v.get("anschluss") or ():
            el = els.get(n)
            if el is None or not el.frei:
                continue
            x = kg.senkrecht_teil(d.z, el.z)
            if kg.laenge(x) > 1e-6:
                el.x = kg.norm(x)
                el.y = kg.kreuz(el.z, el.x)
            el.frei = False


def _sattel(el, d):
    """Ende eines Rundrohrs rechtwinklig auf das Rundrohr d: Sattel, wenn die Achse von d in x liegt, sonst Gegenrohr
    mit Drehung um die eigene Achse."""
    dreh = -kg.math.degrees(kg.math.atan2(kg.skalar(d.z, el.y), kg.skalar(d.z, el.x))) % 180.0
    if dreh < 1e-3 or dreh > 180.0 - 1e-3:
        return {"sattel": round(2 * d.qs.r, 3)}
    return {"gegen": {"d": round(2 * d.qs.r, 3), "drehung": round(dreh, 3)}}


MIN_WINKEL = 10.0      # Grad zwischen den Achsen beim Gegenrohr-Ende (durchdringung: höchstens 80° schräg)


def _gegen_ende(el, s, d, kn):
    """Ende des Rohrs el (Ende s am Knoten kn) auf dem durchlaufenden Rohr d als Gegenrohr-Ende (durchdringung):
    (Eingabe des Endes, Zug [mm] = Lage der Spitze zum Knoten längs der Rohrachse, Kurve in Welt-Punkten).
    ValueError mit Text, wenn das nicht exakt geht."""
    from . import durchdringung as dd
    zt = kg.mal(el.weg(s), -1.0)                       # Rohrachse zum Gegenrohr hin (z der Durchdringung)
    quer = kg.kreuz(zt, d.z)
    if kg.laenge(quer) < kg.math.sin(kg.math.radians(MIN_WINKEL)):
        raise ValueError(f"{el.id} und {d.id} stehen fast parallel (unter {MIN_WINKEL:g}°).")
    yd = kg.norm(quer)                                  # quer zu beiden Achsen (y der Durchdringung)
    xd = kg.kreuz(yd, zt)                               # in der Ebene beider Achsen, senkrecht zur Rohrachse
    # Lage des Gegenrohrs im Profil des Rohrs: x der Durchdringung = u (= −X des Rohrs) bzw. v (= Y)
    ux, uy = -kg.skalar(xd, el.x), kg.skalar(xd, el.y)
    g = {}
    if el.qs.r:
        dreh = kg.math.degrees(kg.math.atan2(uy, ux)) % 360.0
        if dreh > 1e-3 and abs(dreh - 360.0) > 1e-3:
            g["drehung"] = round(dreh, 3)
        x_u = None
    elif abs(abs(ux) - 1) < 1e-6:
        x_u, vz = True, 1.0 if ux > 0 else -1.0
    elif abs(abs(uy) - 1) < 1e-6:
        x_u, vz = False, 1.0 if uy > 0 else -1.0
        g["lage"] = dd.SENKRECHT
    else:
        raise ValueError(f"{el.id} ist zu {d.id} um die eigene Achse verdreht (Profil schräg zum Gegenrohr).")
    if x_u is not None and vz < 0:                     # Gegenrohr-System spiegeln: x zeigt zur anderen Seite
        xd, yd = kg.mal(xd, -1.0), kg.mal(yd, -1.0)
    # Querschnitt des Gegenrohrs: Maß quer (in y) und tief (in der Achsenebene, senkrecht zur Gegenrohrachse)
    if d.qs.r:
        g["d"] = round(2 * d.qs.r, 3)
    else:
        if not kg.flaeche_normal(d.x, d.y, yd):
            raise ValueError(f"{el.id} trifft {d.id} auf einer Kante (Profil von {d.id} verdreht).")
        tief_r = kg.kreuz(d.z, yd)
        g["d"], g["t"] = round(2 * d.halb(yd), 3), round(2 * d.halb(tief_r), 3)
        if d.qs.radius:
            g["r"] = round(d.qs.radius, 3)
    # Winkel: Gegenrohrachse a mit a·x ≥ 0; alpha = Winkel zur Rohrachse; winkel = 90 − alpha
    a = d.z if kg.skalar(d.z, xd) >= 0 else kg.mal(d.z, -1.0)
    alpha = kg.math.degrees(kg.math.acos(max(-1.0, min(1.0, kg.skalar(a, zt)))))
    w = round(90.0 - alpha, 6)
    if abs(w) > 80.0 + 1e-9:
        raise ValueError(f"{el.id} steht {abs(w):.1f}° schräg auf {d.id} (höchstens 80°).")
    if abs(w) > 1e-6:
        g["winkel"] = round(w, 3)
    if el.qs.r:
        _rund_kanonisch(g)
    kurve = dd.ende_gegen(el.qs, g)["kurve"]
    zug = max(p[2] for p in kurve)
    welt = [kg.add(kg.add(kg.mal(xd, p[0]), kg.mal(yd, p[1])), kg.mal(zt, p[2])) for p in kurve]
    return {"gegen": g}, zug, welt


def _belegen(el, ende, kn, befunde):
    if el.belegt[ende] is not None:
        befunde.append(kp.befund(kp.ROT, f"Element {el.id}: zwei Verbindungen am selben Ende ({kn}); mehrere "
                                         "Verbindungen an einem Ende kommen mit Phase 3.", element=el.id, knoten=kn))
        return False
    el.belegt[ende] = kn
    return True


def _gehrung(v, els):
    """Gehrung zweier Elemente am Knoten (Formel wie rohrzug: Zug = halbes Maß in der Knickebene × tan(Knick/2))."""
    kn = v["knoten"]
    e1, e2 = (els[n] for n in v["elemente"])
    out = []
    s1, s2 = e1.ende_an(kn), e2.ende_an(kn)
    if not (_belegen(e1, s1, kn, out) and _belegen(e2, s2, kn, out)):
        return out
    u1, u2 = e1.weg(s1), e2.weg(s2)
    knick = 180.0 - kg.winkel(u1, u2)
    if knick < 0.05:
        return [kp.befund(kp.ROT, f"Gehrung an {kn}: {e1.id} und {e2.id} liegen auf einer Geraden (kein Knick).",
                          knoten=kn)]
    if knick > MAX_KNICK:
        return [kp.befund(kp.ROT, f"Gehrung an {kn}: Knick {knick:.0f}° (höchstens {MAX_KNICK:.0f}°, sonst wäre "
                                  "die Gehrung über 75°).", knoten=kn)]
    g = knick / 2
    zuege = []
    for el, s, u_andere in ((e1, s1, u2), (e2, s2, u1)):
        aus = kg.norm(kg.senkrecht_teil(u_andere, el.weg(s)))       # Außenseite: Richtung, aus der das andere kommt
        aus = kg.mal(aus, -1.0)
        if not el.qs.r and not kg.flaeche_normal(el.x, el.y, aus):
            out.append(kp.befund(kp.ROT, f"Gehrung an {kn}: {el.id} knickt nicht in einer Ebene seines Profils "
                                         "(Profil verdreht); geht erst mit Phase 3.", knoten=kn, element=el.id))
            continue
        zuege.append(el.halb(aus))
        zug = el.halb(aus) * kg.math.tan(kg.math.radians(g))
        el.zug[s] += zug
        el.gehrung[s] = zug
        el.enden[s] = rahmen.gehrung_ende(el.profil, round(g, 3), kg.winkel_im_profil(el.x, el.y, aus))
    if len(zuege) == 2 and abs(zuege[0] - zuege[1]) > 0.01:
        out.append(kp.befund(kp.ROT, f"Gehrung an {kn}: {e1.id} und {e2.id} sind in der Knickebene verschieden "
                                     f"breit ({2 * zuege[0]:g} / {2 * zuege[1]:g} mm).", knoten=kn))
    return out


def _stumpf(v, els, pkt, stoss_plan):
    kn = v["knoten"]
    d = els[v["durchlauf"]]
    out = []
    sd = d.ende_an(kn)
    if sd and not _belegen(d, sd, kn, out):
        return out
    buendig = 0.0
    for n in v.get("anschluss") or ():
        el = els[n]
        s = el.ende_an(kn)
        if not _belegen(el, s, kn, out):
            continue
        w = el.weg(s)                   # vom Knoten ins anschließende Rohr
        recht = abs(kg.skalar(w, d.z)) <= TOL_RECHT
        einfach = recht and (el.qs.r if d.qs.r else kg.flaeche_normal(d.x, d.y, w))
        if einfach and d.qs.r:
            if el.qs.r > d.qs.r + 1e-9:
                out.append(kp.befund(kp.ROT, f"Stoß an {kn}: Rundrohr {el.id} ist dicker als {d.id}.", knoten=kn,
                                     element=el.id))
                continue
            el.zug[s] -= kg.math.sqrt(max(0.0, d.qs.r ** 2 - el.qs.r ** 2))
            el.enden[s] = _sattel(el, d)
            weit = el.halb(kg.mal(d.weg(sd), -1.0)) if sd else 0.0
        elif einfach:
            el.zug[s] -= d.halb(w)
            weit = el.halb(kg.mal(d.weg(sd), -1.0)) if sd else 0.0
        else:
            try:
                el.enden[s], zug, welt = _gegen_ende(el, s, d, kn)
            except ValueError as f:
                out.append(kp.befund(kp.ROT, f"Stoß an {kn}: {f}", knoten=kn, element=el.id))
                continue
            el.zug[s] += zug
            weit = max(kg.skalar(q, kg.mal(d.weg(sd), -1.0)) for q in welt) if sd else 0.0
        if sd:
            buendig = max(buendig, weit)
        stoss_plan.append((d.id, el.id, s, kn))
    if sd:
        d.zug[sd] += buendig
    return out


def _stoss(d, el, ende, punkt):
    """Stoß wie die STEP-Messung bzw. rahmen.bauen: Rohrende des Steckers an der Wand der Aufnahme."""
    z_auf = kg.skalar(kg.sub(punkt, d.o), d.z)
    hin = el.weg(ende)
    w = kg.winkel_im_profil(d.x, d.y, hin)
    achs = kg.winkel(d.z, el.z)
    achs = round(min(achs, 180.0 - achs), 1)
    return dict(aufnahme=d.nr, stecker=el.nr, ende=ende, z=round(z_auf, 3), winkel=w,
                seite=f"{int(round(w / 90.0) * 90) % 360}°", achswinkel=achs)


def _rund_kanonisch(g):
    """Gegenrohr am Rundrohr eindeutig: Drehung d + 180° mit Winkel w ist dieselbe Lage wie d mit −w (am 3D-Netz
    nachgeprüft); Drehung deshalb immer in [0°, 180°)."""
    d = float(g.get("drehung") or 0.0) % 360.0
    if d >= 180.0 - 1e-6:
        d -= 180.0
        if g.get("winkel"):
            g["winkel"] = -g["winkel"]
    d = round(d, 3)
    if d > 1e-3 and abs(d - 180.0) > 1e-3:
        g["drehung"] = d
    else:
        g.pop("drehung", None)
    return g


def _gegen_umgedreht(x, rund, art):
    """Gegenrohr-Ende desselben Rohrs, anders beschrieben (am 3D-Netz nachgeprüft): art "wenden" (Ende A <-> B, X
    kehrt um) oder "180" (um 180° um die Achse gedreht). Rundrohr: die Drehung wird 180° − d bzw. d + 180°, der
    Winkel bleibt; eckiges Rohr: der Winkel wechselt das Vorzeichen, beim Wenden nur, wenn das Gegenrohr waagerecht
    (in u) liegt."""
    if "gegen" not in x:
        return x
    from .durchdringung import SENKRECHT
    g = dict(x["gegen"])
    if rund:
        d = float(g.get("drehung") or 0.0)
        g["drehung"] = (180.0 - d) if art == "wenden" else (d + 180.0)
        _rund_kanonisch(g)
    elif g.get("winkel") and (art != "wenden" or g.get("lage") != SENKRECHT):
        g["winkel"] = -g["winkel"]
    return dict(x, gegen=g)


def _gewendet(e, lage, laenge, rund=False):
    """Dasselbe Rohr von Ende B aus: Enden getauscht, Ursprung am anderen Ende, Achse und X umgekehrt (wie rohrzug;
    Gegenrohr-Enden mit _gegen_umgedreht)."""
    from .rohrzug import _gewendet as gw
    e2, lage2 = gw(e, lage, laenge)
    return dict(e2, a=_gegen_umgedreht(e2["a"], rund, "wenden"), b=_gegen_umgedreht(e2["b"], rund, "wenden")), lage2


def _drehungen(el, e):
    """Drehungen um die eigene Achse [Grad], unter denen das Rohr dasselbe Teil bleibt: Querschnitt symmetrisch und
    Enden nur gerade, mit Gehrung oder (bei 180°) mit Sattel bzw. Gegenrohr; mit Konturen nie (Konturen werden nie gedreht)."""
    if e.get("konturen"):
        return ()
    erlaubt = [90, 180, 270] if (el.qs.r or abs(el.qs.B - el.qs.H) < 1e-9) else [180]     # Listen: Cython
    for s in ("a", "b"):
        rest = set(e[s]) - {"winkel", "richtung"}
        if rest in ({"sattel"}, {"gegen"}):
            erlaubt = tuple(w for w in erlaubt if w == 180)
        elif rest:
            return ()
    return erlaubt


def _gedreht(e, lage, grad, rund=False):
    """Dasselbe Rohr um grad um die eigene Achse gedreht beschrieben: Richtungen der Enden im Profil um grad kleiner,
    x und y der Lage mitgedreht (Körper und Lage im Raum bleiben gleich)."""
    def ende(x):
        x = dict(x)
        if "richtung" in x:
            x["richtung"] = round((x["richtung"] - grad) % 360, 1)
        if grad == 180:
            x = _gegen_umgedreht(x, rund, "180")
        return x
    o, z, x = lage[0:3], lage[3:6], lage[6:9]
    y = kg.kreuz(z, x)
    c, s = kg.math.cos(kg.math.radians(grad)), kg.math.sin(kg.math.radians(grad))
    x2 = tuple(c * x[i] + s * y[i] for i in range(3))
    return dict(e, a=ende(e["a"]), b=ende(e["b"])), kg.lage_zahlen(o, z, x2)


SEITE_RECHTECK = {(0, 1): "oben", (1, 0): "vorne", (0, -1): "unten", (-1, 0): "hinten"}


def bohr_seite(el_x, el_y, richtung, rund):
    """Seite des Schneidweg-Rechners für eine Bohrachse in Weltrichtung (zeigt von der Achse zur gebohrten Wand).
    Profil des 3D-Netzes (rohr3d): u = −X der Einbaulage, v = Y; Rundrohr: Winkel ab oben über vorne, eckig: die
    Fläche mit dieser Normalen. Ergebnis Text oder None (Richtung nicht quer zur Achse bzw. auf keine Fläche)."""
    r = kg.norm(richtung)
    u, v = -kg.skalar(el_x, r), kg.skalar(el_y, r)
    if (u * u + v * v) ** 0.5 < 1 - 1e-6:
        return None
    if rund:
        w = round(kg.math.degrees(kg.math.atan2(u, v)) % 360, 3)
        return sk.winkel_text(w) if w not in sk.RUND_SEITEN.values() else next(
            n for n, x in sk.RUND_SEITEN.items() if x == w)
    for (nu, nv), name in SEITE_RECHTECK.items():
        if abs(u - nu) < 1e-6 and abs(v - nv) < 1e-6:
            return name
    return None


GEGEN = {"oben": "unten", "unten": "oben", "vorne": "hinten", "hinten": "vorne"}


def _bohrungen(el, lg, befunde):
    """Konturen des Schneidweg-Rechners aus den Bohrungen des Elements (siehe Datenmodell)."""
    from . import schneidweg as sw
    out = []
    for i, b in enumerate(el.e.get("bohrungen") or (), 1):
        try:
            d, x = float(b["d"]), float(b.get("x") or 0.0)
            n, ab = max(1, int(b.get("anzahl") or 1)), float(b.get("abstand") or 0.0)
            richtung = tuple(float(c) for c in b["richtung"])
        except (KeyError, TypeError, ValueError):
            befunde.append(kp.befund(kp.ROT, f"Element {el.id}: Bohrung {i} unvollständig (Ø, Lage, Richtung).",
                                     element=el.id))
            continue
        seite = bohr_seite(el.x, el.y, richtung, bool(el.qs.r))
        if seite is None:
            befunde.append(kp.befund(kp.ROT, f"Element {el.id}: Bohrung {i} steht nicht senkrecht auf einer "
                                             "Rohrseite.", element=el.id))
            continue
        x0 = x if b.get("ab", "von") == "von" else lg - x - (n - 1) * ab
        if x0 - d / 2 < -1e-6 or x0 + (n - 1) * ab + d / 2 > lg + 1e-6:
            befunde.append(kp.befund(kp.ROT, f"Element {el.id}: Bohrung {i} liegt nicht ganz im Rohr.",
                                     element=el.id))
            continue
        seiten = [seite]
        if b.get("durch"):
            seiten.append(bohr_seite(el.x, el.y, kg.mal(richtung, -1.0), bool(el.qs.r)))
        for s_ in seiten:
            out.append(dict(art=sw.BOHRUNG, anzahl=n, d=d, x=round(x0, 3), abstand=ab if n > 1 else 0.0,
                            seite=s_, q=0.0))
    return out


def _spiegel_wert(w, summe):
    if isinstance(w, (int, float)) and not isinstance(w, bool):
        return round(summe - float(w), 6)
    return f"{summe:g}-({w})"


def spiegeln(k, achse="x"):
    """Gespiegelte Ausführung (links statt rechts): alle Knoten an der Mittelebene quer zur Achse gespiegelt (die
    Konstruktion bleibt im selben Bereich), Vorgaben „oben“ und Bohrrichtungen mitgespiegelt, Drehungen umgekehrt.
    Ergebnis (neue Konstruktion, Hinweise). Konturen ohne Weltrichtung (vom Rohr-Editor übernommen) lassen sich
    nicht sicher spiegeln: Hinweis."""
    i = "xyz".index(achse)
    pkt, _ = punkte(k)
    werte = [p[i] for p in pkt.values()]
    summe = round(min(werte) + max(werte), 6) if werte else 0.0
    neu, hinweise = copy.deepcopy(k), []

    def vek(v):
        v = list(v)
        v[i] = -v[i]
        return v
    for kn in neu.get("knoten") or ():
        kn[achse] = _spiegel_wert(kn.get(achse, 0), summe)
    for e in neu.get("elemente") or ():
        if e.get("oben") is not None:
            e["oben"] = vek(e["oben"])
        if e.get("drehung"):
            e["drehung"] = -float(e["drehung"])
        for b in e.get("bohrungen") or ():
            b["richtung"] = vek(b["richtung"])
        if e.get("konturen"):
            hinweise.append(f"Element {e.get('id')}: Konturen aus dem Rohr-Editor nicht gespiegelt, bitte prüfen.")
    return neu, hinweise


def _teile(koerper, k):
    """Gleiche Rohre (Name, Profil, Werkstoff, Länge, Enden; auch andersherum eingebaut) sind ein Teil mit mehreren
    Lagen, in der Reihenfolge des ersten Vorkommens."""
    teile, schluessel = [], {}
    for el, e in koerper:
        name = el.e.get("name") or el.e.get("gruppe") or "Rohr"
        basis = (name, el.pid, el.wst, el.laenge)
        key = basis + (json.dumps(e, sort_keys=True),)
        lage = el.lage
        if key not in schluessel and not e.get("konturen"):      # Konturen: nie gewendet (Lage ab Ende A)
            e2, lage2 = _gewendet(e, lage, el.laenge, bool(el.qs.r))
            key2 = basis + (json.dumps(e2, sort_keys=True),)
            if key2 in schluessel:
                key, lage = key2, lage2
        if key not in schluessel:
            for grad in _drehungen(el, e):
                rund = bool(el.qs.r)
                for e3, lage3 in (_gedreht(e, el.lage, grad, rund),
                                  _gedreht(*_gewendet(e, el.lage, el.laenge, rund), grad, rund)):
                    key3 = basis + (json.dumps(e3, sort_keys=True),)
                    if key3 in schluessel:
                        key, lage = key3, lage3
                        break
                if key in schluessel:
                    break
        if key not in schluessel:
            schluessel[key] = len(teile)
            t = dict(name=name, laenge=el.laenge, eingaben=e, lagen=[], koerper=[])
            if el.pid != k.get("profil_id"):
                t["profil_id"] = el.pid
            if el.wst != k.get("werkstoff_id"):
                t["werkstoff_id"] = el.wst
            teile.append(t)
        teile[schluessel[key]]["lagen"].append(lage)
        teile[schluessel[key]]["koerper"].append(el.nr)
    return teile


TOL_FUGE = 0.05         # mm: Fuge offen bzw. Rohre ineinander


def _netz_punkte(el_daten, profil):
    """Punkte der Außenfläche des Rohrnetzes (rohr3d, wie Satz in 3D) in Einbaulage. Die Innenwand zählt nicht: der
    Laser schneidet senkrecht zur Wand, an Sattel und Stoß liegt deshalb nur die Außenkante an (Kontakt außen)."""
    from . import rohr3d
    n = rohr3d.netz(el_daten["eingaben"], profil, el_daten["laenge"]) or {}
    p, lage = n.get("p") or (), el_daten["lage"]
    o, z, x = lage[0:3], lage[3:6], lage[6:9]
    y = kg.kreuz(z, x)
    qs = sk.Querschnitt(profil)
    halb = max(float(qs.wand or 0), 0.2) / 2

    def aussen(u, v):
        if qs.r:
            return u * u + v * v >= (qs.r - halb) ** 2
        return abs(u) >= qs.B / 2 - halb or abs(v) >= qs.H / 2 - halb
    return [tuple(o[j] + p[i] * x[j] + p[i + 1] * y[j] + p[i + 2] * z[j] for j in range(3))
            for i in range(0, len(p) - 2, 3) if aussen(p[i], p[i + 1])]


def fugen(k, profile, ergebnis, hinweise=False):
    """Gegenprüfung an den echten 3D-Netzen (rohr3d): an jeder Gehrung liegen beide Rohre ganz auf ihrer Seite der
    Gehrungsebene und berühren sie; an jedem Stoß reicht das anschließende Rohr genau bis an die Seitenfläche
    (Rundrohr: bis an den Mantel) des durchlaufenden, ohne einzudringen und ohne Spalt. Ergebnis: Befunde (rot).
    hinweise=True: dazu gelbe Hinweise, wo zwei am selben Knoten anstoßende Rohre einander durchdringen."""
    if not ergebnis.get("elemente"):
        return []
    pkt, _ = punkte(k)
    els = {e["id"]: e for e in k.get("elemente") or ()}
    daten = ergebnis["elemente"]
    profil_von = {eid: profile[e.get("profil_id") or k.get("profil_id")] for eid, e in els.items()}
    netz = {}

    def pts(eid):
        if eid not in netz:
            netz[eid] = _netz_punkte(daten[eid], profil_von[eid])
        return netz[eid]

    def achse(eid):
        lage = daten[eid]["lage"]
        return lage[0:3], lage[3:6], lage[6:9]
    out = []
    for v in k.get("verbindungen") or ():
        kn = v.get("knoten")
        p0 = pkt[kn]
        if v.get("art") == "gehrung":
            e1, e2 = v["elemente"]
            u = []
            for eid in (e1, e2):
                o, z, _ = achse(eid)
                u.append(z if els[eid]["von"] == kn else kg.mal(z, -1.0))
            n = kg.norm(kg.sub(u[0], u[1]))
            nah = 4 * max(_gross(profil_von[e1]), _gross(profil_von[e2]))     # einmal je Verbindung (Tempo)
            for eid, vz in ((e1, 1.0), (e2, -1.0)):
                werte = [vz * kg.skalar(kg.sub(q, p0), n) for q in pts(eid) if kg.laenge(kg.sub(q, p0)) < nah]
                out += _fuge_werte(werte, 0.0, kn, eid, "Gehrung")
            continue
        d = v["durchlauf"]
        od, zd, xd = achse(d)
        qs_d = sk.Querschnitt(profil_von[d])
        yd = kg.kreuz(zd, xd)
        for eid in v.get("anschluss") or ():
            nah = 4 * max(_gross(profil_von[d]), _gross(profil_von[eid]))
            nahe = [q for q in pts(eid) if kg.laenge(kg.sub(q, p0)) < nah]
            werte = [_abstand_aussen(qs_d, kg.skalar(kg.sub(q, od), xd), kg.skalar(kg.sub(q, od), yd)) for q in nahe]
            out += _fuge_werte(werte, 0.0, kn, eid, "Stoß")
        if hinweise:
            out += _anschluesse_frei(kn, p0, list(v.get("anschluss") or ()), pts, achse, daten, profil_von)
    return out


def naehte(k, profile, ergebnis):
    """Schweißnaht je Verbindung (Algorithmus 4.0 R6, nur Anzeige): Länge der Außenkante des Endes, das am Knoten
    anliegt, wie der Schneidweg-Rechner die Endschnittlänge rechnet (schneidweg.ende auf dem gerundeten Außenmantel;
    gegen OpenCascade geprüft in test_schnitt_occt und test_konstruktion_naht). Gehrung: eine Naht (Schnitt eines
    der beiden Rohre), Stoß: je anschließendes Rohr eine Naht. Ergebnis: [dict(knoten, art, elemente, laenge)];
    eine Naht, deren Länge sich nicht rechnen lässt, hat laenge None."""
    from . import schneidweg as sw
    if not ergebnis.get("elemente"):
        return []
    els = {e["id"]: e for e in k.get("elemente") or ()}
    daten = ergebnis["elemente"]

    def laenge(eid, kn):
        e = els.get(eid)
        if e is None or eid not in daten:
            return None
        seite = "a" if e["von"] == kn else "b" if e["bis"] == kn else None
        if seite is None:
            return None
        ende = (daten[eid].get("eingaben") or {}).get(seite) or {}
        prof = profile[e.get("profil_id") or k.get("profil_id")]
        try:
            return round(sw.ende(prof, ende.get("winkel"), ende.get("achse") or sw.ACHSEN[0], ende.get("sattel"),
                                 None, ende.get("gegen"))[0], 2)
        except (ValueError, TypeError, ZeroDivisionError):
            return None
    out = []
    for v in k.get("verbindungen") or ():
        kn = v.get("knoten")
        if v.get("art") == "gehrung":
            e1, e2 = v["elemente"]
            out.append(dict(knoten=kn, art="Gehrung", elemente=(e1, e2), laenge=laenge(e1, kn)))
            continue
        for eid in v.get("anschluss") or ():
            out.append(dict(knoten=kn, art="Stoß", elemente=(eid, v.get("durchlauf")), laenge=laenge(eid, kn),
                            spalt=_spalt(k, kn, eid, v.get("durchlauf"), els, daten, profile)))
    return out


SPALT_ZEIGEN = 0.1      # mm: größerer Spalt an der Außenkante wird in der Nahtzeile genannt


def _spalt(k, kn, eid, durch, els, daten, profile):
    """Größter Abstand der Außenkante des anliegenden Endes zur Außenfläche des durchlaufenden Rohrs [mm] (R6). fugen
    prüft nur den kleinsten Abstand (dicht = berührt); bei gleich breiten Kastenrohren liegt die gerade Stirn über dem
    Kantenradius des durchlaufenden Rohrs und lässt dort einen Spalt, den die Naht füllen muss. Punkte weiter als
    das Profilmaß weg (Ende ragt seitlich über das durchlaufende Rohr hinaus) zählen nicht."""
    if durch not in daten or eid not in daten:
        return None
    pa = profile[els[eid].get("profil_id") or k.get("profil_id")]
    pd = profile[els[durch].get("profil_id") or k.get("profil_id")]
    qa, qd = sk.Querschnitt(pa), sk.Querschnitt(pd)
    o, z, x = (daten[eid]["lage"][i:i + 3] for i in (0, 3, 6))
    y = kg.kreuz(z, x)
    od, zd, xd = (daten[durch]["lage"][i:i + 3] for i in (0, 3, 6))
    yd = kg.kreuz(zd, xd)
    lg = float(daten[eid]["laenge"])
    am_a = els[eid]["von"] == kn
    fenster = 3 * max(qa.B, qa.H, qd.B, qd.H)
    gross = max(qa.B, qa.H)
    best = None
    for q in _netz_punkte(daten[eid], pa):
        r = kg.sub(q, o)
        t = kg.skalar(r, z)
        if (t > fenster) if am_a else (t < lg - fenster):
            continue
        if _abstand_aussen(qa, kg.skalar(r, x), kg.skalar(r, y)) < -TOL_FUGE:
            continue                                        # Innenkante
        rd = kg.sub(q, od)
        a = _abstand_aussen(qd, kg.skalar(rd, xd), kg.skalar(rd, yd))
        if a < gross:
            best = a if best is None else max(best, a)
    return None if best is None else round(max(best, 0.0), 2)


def naehte_befunde(liste):
    """Anzeigezeilen (Stufe grün) je Knoten und gesamt für die Befundliste des Editors."""
    if not liste:
        return []
    je, offen = {}, []
    for n in liste:
        if n["laenge"] is None:
            offen.append(n)
        else:
            je.setdefault(n["knoten"], []).append(n)
    def teil(n):
        sp = n.get("spalt")
        return f"{n['art']} {n['elemente'][0]}/{n['elemente'][1]} {_mm(n['laenge'])} mm" + (
            f" (Spalt an der Kante bis {_mm(sp)} mm)" if sp is not None and sp > SPALT_ZEIGEN else "")
    out = [kp.befund(kp.GRUEN, f"Naht an {kn}: " + ", ".join(teil(n) for n in ns), knoten=kn)
           for kn, ns in je.items()]
    out += [kp.befund(kp.GELB, f"Naht an {n['knoten']}: Länge {n['elemente'][0]}/{n['elemente'][1]} nicht "
                               "rechenbar.", knoten=n["knoten"], element=n["elemente"][0]) for n in offen]
    summe = sum(n["laenge"] for ns in je.values() for n in ns)
    out.append(kp.befund(kp.GRUEN, f"Schweißnähte gesamt: {sum(len(ns) for ns in je.values())} Nähte, "
                                   f"{_mm(summe)} mm (Außenkante, nur Anzeige)"))
    return out


def _mm(w):
    return f"{w:,.1f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def _anschluesse_frei(kn, p0, anschluss, pts, achse, daten, profil_von):
    """Hinweis (gelb), wo mehrere Rohre, die an einem Knoten auf dasselbe durchlaufende Rohr stoßen, einander
    durchdringen (z. B. zwei steile Beine eines A-Bocks unter einem Querrohr oder zwei Rundrohr-Riegel an einem
    Eckpfosten): die Enden schneiden nur gegen das durchlaufende Rohr, beim Schweißen muss eines nachgearbeitet oder
    versetzt werden. Geprüft an den Netzpunkten des einen gegen den Körper des anderen (Querschnitt über die Länge)."""
    out = []
    for i, e1 in enumerate(anschluss):
        for e2 in anschluss[i + 1:]:
            o, z, x = achse(e2)
            y = kg.kreuz(z, x)
            qs = sk.Querschnitt(profil_von[e2])
            lg = float(daten[e2]["laenge"])
            nah = 4 * max(_gross(profil_von[e1]), _gross(profil_von[e2]))
            tief = 0.0
            for q in pts(e1):
                if kg.laenge(kg.sub(q, p0)) >= nah:
                    continue
                r = kg.sub(q, o)
                t = kg.skalar(r, z)
                if TOL_FUGE < t < lg - TOL_FUGE:
                    tief = max(tief, -_abstand_aussen(qs, kg.skalar(r, x), kg.skalar(r, y)))
            if tief > TOL_FUGE:
                out.append(kp.befund(kp.GELB, f"Stoß an {kn}: {e1} und {e2} durchdringen sich ({tief:.2f} mm), "
                                               "eines nacharbeiten oder versetzen.", knoten=kn, element=e1))
    return out


def _abstand_aussen(qs, u, v):
    """Abstand eines Punkts (u längs X, v längs Y des Profils) von der Außenfläche des Rohrs: positiv außen, negativ
    innen (gerundetes Rechteck bzw. Kreis)."""
    if qs.r:
        return kg.math.hypot(u, v) - qs.r
    rr = min(float(qs.radius or 0.0), qs.B / 2, qs.H / 2)
    qx, qy = abs(u) - (qs.B / 2 - rr), abs(v) - (qs.H / 2 - rr)
    return kg.math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - rr


def _gross(profil):
    qs = sk.Querschnitt(profil)
    return max(qs.B, qs.H)


def _fuge_werte(werte, grenze, kn, eid, art):
    if not werte:
        return [kp.befund(kp.ROT, f"{art} an {kn}: {eid} erreicht den Knoten nicht.", knoten=kn, element=eid)]
    lo = min(werte)
    if lo < grenze - TOL_FUGE:
        return [kp.befund(kp.ROT, f"{art} an {kn}: {eid} dringt {grenze - lo:.2f} mm in das Nachbarrohr ein.",
                          knoten=kn, element=eid)]
    if lo > grenze + TOL_FUGE:
        return [kp.befund(kp.ROT, f"{art} an {kn}: zwischen {eid} und dem Nachbarrohr bleibt {lo - grenze:.2f} mm "
                                  "Spalt.", knoten=kn, element=eid)]
    return []


def geruest(k, profile):
    """Gerade Rohre von Knoten zu Knoten ohne Verbindungen ({id: dict(nr, laenge, lage, eingaben)}), nur für die
    Vorschau, solange die Konstruktion rot ist (der Editor nennt es „Gerüst, nicht berechnet“); nie fürs Angebot."""
    pkt, _ = punkte(k)
    gute = [e for e in k.get("elemente") or () if e.get("von") in pkt and e.get("bis") in pkt
            and (e.get("profil_id") or k.get("profil_id")) in profile
            and kg.laenge(kg.sub(pkt[e["bis"]], pkt[e["von"]])) > kp.TOL_PUNKT]
    normal = kg.ebene_normal({pkt[n] for e in gute for n in (e["von"], e["bis"])})
    out = {}
    for nr, e in enumerate(k.get("elemente") or (), 1):
        if e not in gute:
            continue
        try:
            el = _El(nr, e, k, pkt, profile, normal)
        except (ValueError, KeyError):
            continue
        out[e["id"]] = dict(nr=nr, laenge=round(kg.laenge(kg.sub(el.b, el.a)), 2),
                            lage=kg.lage_zahlen(el.a, el.z, el.x), eingaben=dict(a={}, b={}, konturen=[]))
    return out
