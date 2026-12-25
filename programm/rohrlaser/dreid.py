"""3D-Schnittbearbeitung mit geschwenktem Laserkopf (Patrick 22.10.2026).

3D gibt es nur, wenn es ausdrücklich gewählt ist: Häkchen „3D-Schnittbearbeitung“ am Bauteil (positionen.technik
{d3: true}) und je Bearbeitung „3D“. Bearbeitungen in 3D sind
- Gehrung in 3D an Ende A oder B (technik a/b {d3: true}): der Kopf wird auf den Gehrungswinkel geschwenkt, die
  Schnittfläche ist eben durch die ganze Wand. Eine Gehrung ohne 3D bleibt der heutige 2D-Schnitt.
- schräge Bohrung (Kontur Bohrung {d3: true, neigung_l, neigung_q}).
Fasen an den Enden: nur eine Fase durch die ganze Wand wird mit 3D-Schnittbearbeitung als 3D-Schnitt gerechnet
(Kopf um die Neigung der Fase geschwenkt, Patrick 25.11.2026); jede andere Fase wird nicht gelasert (22.10.2026:
in der Praxis nicht zuverlässig).

Zwei Winkel nie verwechseln:
- Umfangswinkel = Lage am Rohr (Kontur 'seite'): Blick von Ende A, 0° oben, 90° rechts, 180° unten, 270° links.
- Neigung = Schwenk des Kopfes bzw. der Bohrungsachse gegen die Wandnormale, 0° = senkrecht zur Wand.
  Längsneigung neigung_l: + = beim Eintritt Richtung Ende B, − = Richtung Ende A.
  Querneigung neigung_q: + = im Uhrzeigersinn (von Ende A gesehen, Richtung 90°), − = gegen den Uhrzeigersinn.
  Gesamtwinkel γ: tan²γ = tan²(längs) + tan²(quer).

Grenzen: Maschine (maschinen.schwenk_min/schwenk_max, Vorgabe −45/+45). Ein Winkel außerhalb wird auf die Grenze
begrenzt (begrenzen, neigung_begrenzen, gehrung_begrenzen); jede Rechnung nimmt nur den begrenzten Winkel. Die
Position bekommt dann eine WARNUNG (Kontur nicht maßhaltig). Eine Gehrung in 3D braucht beim Drehen des Rohrs
beide Schwenkrichtungen, sie ist deshalb durch die kleinere der beiden Grenzen begrenzt.

Geometrie: Kopf um β geschwenkt = wirksame Schnittdicke Wand / cos β. Schräge Bohrung Ø d: Kontur auf der Wand ist
eine Ellipse mit den Halbachsen d/2 und d / (2 cos γ); innen tritt sie um Wand × tan versetzt aus.

Greifmaß (maschinen.greif_3d, Vorgabe 300 mm): nur für das letzte Teil einer Stange. Hinter ihm muss so viel Rest
bleiben, dass jede 3D-Bearbeitung mindestens das Greifmaß vom Stangenende entfernt ist: Rest ≥ Greifmaß − Abstand
der Bearbeitung vom Ende B des Teils (Gehrung in 3D an Ende B: Abstand 0, also das volle Greifmaß; an Ende A:
Teillänge; Bohrung: Teillänge − Lage x; Lage unbekannt: 0). Mit dem Greiferrest zählt das Größere, nie die Summe
(optimierung)."""
import json
import math

from . import json_lesen
from .zahlen import float_oder_0 as _z  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion

VORGABE_MIN, VORGABE_MAX = -45.0, 45.0
GREIFMASS = 300.0
SCHNELLWAHL = (-45, -30, 0, 30, 45)
GRENZE_ABS = 89.0          # mehr ist geometrisch kein Schwenk mehr
ENDE_A, ENDE_B, BOHRUNG = "Gehrung 3D Ende A", "Gehrung 3D Ende B", "Bohrung 3D"
V_INNEN = "Knick 3D Innenwand"
SONDER_A, SONDER_B = "Ende 3D A", "Ende 3D B"      # Ende mit schräger Schnittfläche ohne Gehrung (30.11.2026)
SCHWENK_AB = 0.5                        # Grad: ab diesem gemessenen Schwenk ist ein Ende eine 3D-Bearbeitung
OHNE_3D = ("Gravur", "Text-Gravur", "Flowdrill", "Senkung")    # nicht bzw. nicht schräg geschnitten
KONTUR_3D = "Kontur 3D"                 # Sonderkontur mit schräger Schnittfläche (STEP gemessen, Patrick 25.11.2026)          # Knickrahmen mit schräger Innenwand (knickrahmen.py, schraeg)


def _zahl(w, stellen=1):
    t = f"{w:.{stellen}f}"
    return (t.rstrip("0").rstrip(".") if "." in t else t).replace(".", ",").replace("-", "−")


def winkel_zahl(w):
    """Winkel aus Zahl oder Text ('+30°', '−45', '30,5') als float; leer = 0. ValueError bei Text ohne Zahl,
    NaN und ±∞."""
    if w is None or w == "":
        return 0.0
    if isinstance(w, bool):
        raise ValueError("Winkel ungültig")
    if isinstance(w, str):
        t = w.strip().replace("°", "").replace("−", "-").replace("–", "-").replace(",", ".").replace(" ", "")
        try:
            w = float(t)
        except ValueError:
            raise ValueError(f"Winkel '{w}' ist keine Zahl") from None
    try:
        w = float(w)
    except (TypeError, ValueError):
        raise ValueError("Winkel ungültig") from None
    if not math.isfinite(w):
        raise ValueError("Winkel ungültig (unendlich oder keine Zahl)")
    return w


def kann_3d(m):
    """Maschine mit 3D-Bearbeitung (maschinen.d3 = ja)."""
    return (m or {}).get("d3") == "ja"


def grenzen(m):
    """(kleinster, größter) Schwenkwinkel der Maschine [°]; leer = −45/+45, immer min ≤ 0 ≤ max."""
    lo, hi = (m or {}).get("schwenk_min"), (m or {}).get("schwenk_max")
    lo = float(lo) if isinstance(lo, (int, float)) and math.isfinite(lo) else VORGABE_MIN
    hi = float(hi) if isinstance(hi, (int, float)) and math.isfinite(hi) else VORGABE_MAX
    return max(-GRENZE_ABS, min(lo, 0.0)), min(GRENZE_ABS, max(hi, 0.0))


def greifmass(m):
    g = (m or {}).get("greif_3d")
    return float(g) if isinstance(g, (int, float)) and g >= 0 else GREIFMASS


def _hinweis(v):
    return f"Winkel wurde auf {'maximal' if v > 0 else 'minimal'} {_zahl(v)}° begrenzt."


def begrenzen(winkel, m=None):
    """Zentrale Winkelbegrenzung: (verwendeter Winkel, Hinweis oder None). Innerhalb der Grenzen der Maschine
    unverändert, darüber bzw. darunter die Grenze (+60° -> +45°, −55° -> −45°). ValueError bei ungültiger Eingabe."""
    w = winkel_zahl(winkel)
    lo, hi = grenzen(m)
    v = max(lo, min(hi, w))
    return v, (_hinweis(v) if v != w else None)


def gesamtwinkel(laengs, quer):
    """Gesamtneigung [°] aus Längs- und Querneigung: tan²γ = tan²(längs) + tan²(quer)."""
    return math.degrees(math.atan(math.hypot(math.tan(math.radians(laengs)), math.tan(math.radians(quer)))))


def neigung_begrenzen(laengs, quer, m=None):
    """Neigung einer Bohrung begrenzen: (längs, quer, gesamt, Hinweis oder None). Grenze = Grenze der Maschine in
    Richtung des größeren Anteils; ist der Gesamtwinkel größer, werden beide Anteile im gleichen Verhältnis (der
    Tangens) verkleinert, die Richtung der Bohrung bleibt."""
    l_, q_ = winkel_zahl(laengs), winkel_zahl(quer)
    if abs(l_) >= 90 or abs(q_) >= 90:
        raise ValueError("Neigung muss zwischen −90° und +90° liegen")
    g = gesamtwinkel(l_, q_)
    lo, hi = grenzen(m)
    groesser = l_ if abs(l_) >= abs(q_) else q_
    grenze = hi if groesser >= 0 else -lo
    if g <= grenze + 1e-9:
        return l_, q_, g, None
    f = math.tan(math.radians(grenze)) / math.tan(math.radians(g))
    l2 = math.degrees(math.atan(math.tan(math.radians(l_)) * f))
    q2 = math.degrees(math.atan(math.tan(math.radians(q_)) * f))
    return l2, q2, grenze, f"Neigung wurde auf {_zahl(grenze)}° begrenzt (Eingabe {_zahl(g)}°)."


def schwenk_grenze(m=None):
    """Kopfschwenk für Schnitte, die beim Drehen des Rohrs beide Richtungen brauchen (Gehrung, Enden in 3D): die
    kleinere der beiden Grenzen der Maschine [°]."""
    lo, hi = grenzen(m)
    return min(-lo, hi)


def gehrung_begrenzen(winkel, m=None):
    """Gehrung in 3D: Kopfschwenk = Gehrungswinkel (Betrag). Beim Drehen des Rohrs schwenkt der Kopf in beide
    Richtungen, es gilt die kleinere Grenze der Maschine. (verwendet, Hinweis oder None)."""
    w = abs(winkel_zahl(winkel))
    lo, hi = grenzen(m)
    grenze = min(-lo, hi)
    v = min(w, grenze)
    return v, (f"Gehrung in 3D wurde auf {_zahl(v)}° begrenzt (Eingabe {_zahl(w)}°)." if v != w else None)


def ende_schwenk(e):
    """Gemessener Schwenk [°] eines Endes ohne Gehrung, dessen Schnittfläche nicht senkrecht zur Oberfläche steht
    (komplexes Ende bzw. Endkontur aus der STEP, z. B. Schlitz mit parallelen Flanken in der Rundung; Patrick
    30.11.2026: 3D-Bearbeitung für alle Konturen). 0 = keiner: Gehrung (dort zählt der Gehrungswinkel), Sattel,
    Gegenrohr, Schwenk unter 0,5° oder nicht gemessen."""
    if not isinstance(e, dict) or _z(e.get("winkel")) or _z(e.get("winkel_b")) or _z(e.get("sattel")) \
            or e.get("gegen"):
        return 0.0
    w = e.get("schwenk")
    if isinstance(w, bool) or not isinstance(w, (int, float)) or not math.isfinite(w):
        return 0.0
    return abs(float(w)) if abs(w) >= SCHWENK_AB else 0.0


def kontur_neigung(e, m=None):
    """Schräg geschnittene Kontur (jede Art außer Bohrung, Gravur, Flowdrill, Senkung) mit Häkchen 3D und Neigung
    längs/quer: (längs, quer, Gesamtneigung, Hinweis) begrenzt wie die Bohrung in 3D, None ohne 3D bzw. ohne
    Neigung (0° = senkrecht zur Wand = 2D). ValueError bei ungültigem Winkel."""
    if not isinstance(e, dict) or not e.get("d3") or e.get("art") in OHNE_3D + ("Bohrung", "V-Ausschnitt"):
        return None
    if e.get("neigung_l") in (None, "", 0, 0.0) and e.get("neigung_q") in (None, "", 0, 0.0):
        return None
    l_, q_, g, h = neigung_begrenzen(e.get("neigung_l"), e.get("neigung_q"), m)
    return (l_, q_, g, h) if g else None


def wirksame_dicke(wand, winkel):
    """Schnittdicke bei geschwenktem Kopf: Wand / cos(Winkel)."""
    return _z(wand) / math.cos(math.radians(abs(winkel)))


def ellipse(a, b):
    """Umfang einer Ellipse mit den Halbachsen a, b (Ramanujan II, wie schneidweg.ellipse)."""
    h = ((a - b) / (a + b)) ** 2 if a + b else 0
    return math.pi * (a + b) * (1 + 3 * h / (10 + math.sqrt(4 - 3 * h)))


def bohrung_laenge(d, gesamt):
    """Schnittlänge einer schrägen Bohrung Ø d mit Gesamtneigung γ auf der Wand (Ellipse d/2 × d/(2 cos γ))."""
    return ellipse(d / 2, d / 2 / math.cos(math.radians(abs(gesamt))))


def bohrung_huelle(d, gesamt):
    """Hüllmaß (für die Konturklasse) der schrägen Bohrung: lange Achse d / cos γ."""
    return d / math.cos(math.radians(abs(gesamt)))


def bohrung_2d_rundrohr(d, aussen, wand, schritte=720):
    """Schnittlänge einer Bohrung Ø d in einem Rundrohr (Außen-Ø aussen, Wand) beim 2D-Schnitt (Patrick 23.10.2026):
    der Strahl steht immer senkrecht zur Oberfläche, also zur Rohrmitte. Innen hat das Loch den Ø der Konstruktion,
    außen ist es in Umfangsrichtung um Außen-/Innenradius breiter (elliptisch). Gerechnet wird die Kontur auf der
    Außenhaut: jeder Punkt der Innenkante radial nach außen geschoben, numerisch über den Umfang integriert.
    None, wenn die Maße nicht passen (Bohrung so breit wie der Innen-Ø oder breiter)."""
    r, R = _z(d) / 2, _z(aussen) / 2
    ri = R - _z(wand)
    if r <= 0 or ri <= 0 or r >= ri:
        return None
    lg = 0.0
    dt = 2 * math.pi / schritte
    for i in range(schritte):
        t = (i + 0.5) * dt
        x = r * math.cos(t)
        dphi = -r * math.sin(t) / math.sqrt(ri * ri - x * x)       # Umfangswinkel φ = asin(x / ri)
        dz = r * math.cos(t)
        lg += math.hypot(R * dphi, dz) * dt
    return lg


def umriss_2d_faktor(pts, aussen, wand):
    """Rundrohr, 2D-Schnitt einer Kontur (Patrick 26.10.2026): die Innenkante hat die gezeichneten Maße, außen ist
    jeder Abstand am Umfang um Außen-/Innenradius länger. Faktor Schnittlänge außen / gezeichnete Länge für den
    Umriss pts [(längs, am Umfang)]; 1,0 ohne passende Maße."""
    R = _z(aussen) / 2
    ri = R - _z(wand)
    pts = list(pts or ())
    if ri <= 0 or len(pts) < 2:
        return 1.0
    k = R / ri
    roh = sum(math.dist(a, b) for a, b in zip(pts, pts[1:] + pts[:1]))
    aus = sum(math.hypot(b[0] - a[0], k * (b[1] - a[1])) for a, b in zip(pts, pts[1:] + pts[:1]))
    return aus / roh if roh > 1e-9 else 1.0


def austritt(wand, laengs, quer):
    """Versatz des Austritts innen gegen den Eintritt außen [mm]: (längs Richtung Ende B, quer Richtung 90°)."""
    return _z(wand) * math.tan(math.radians(laengs)), _z(wand) * math.tan(math.radians(quer))


def technik(p):
    """Eingaben des Schneidweg-Rechners bzw. STEP-Imports der Position (positionen.technik) als dict."""
    t = p.get("technik") if isinstance(p, dict) else None
    try:
        d = json.loads(t) if isinstance(t, str) and t else (t if isinstance(t, dict) else {})
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def vorschlag(e, m):
    """3D-Vorgabe für die Eingaben eines Teils (Patrick 24.10.2026: „wenn ich 3D an der Maschine zulasse, gilt das
    für alle Konturen“): kann die Maschine 3D und ist am Teil noch nichts gewählt (kein Schlüssel d3), werden
    Gehrungen an den Enden und schräge Bohrungen 3D und das Teil bekommt das Häkchen. Schnitte, die senkrecht zur
    Oberfläche stehen, bleiben 2D; ein abgewähltes Häkchen (d3 False) bleibt aus. Ergebnis: neue Eingaben oder None."""
    if not kann_3d(m) or not isinstance(e, dict) or "d3" in e:
        return None
    neu = json.loads(json.dumps(e))
    n = 0
    for s in ("a", "b"):
        x = neu.get(s)
        if isinstance(x, dict) and "d3" not in x and _z(x.get("winkel")):
            x["d3"] = True
            n += 1
    for z in neu.get("konturen") or ():
        if isinstance(z, dict) and z.get("art") == "Bohrung" and "d3" not in z and \
                (_z(z.get("neigung_l")) or _z(z.get("neigung_q"))):
            z["d3"] = True
            n += 1
    if not n:
        return None
    neu["d3"] = True
    return neu


def _sf():
    from . import schnittflaeche
    return schnittflaeche


def _stuecke(profil, t, e, m):
    """Stücke der Schnittkante eines Endes in 3D (schnittflaeche.abschnitte) oder [] (offenes/volles Profil)."""
    from . import skizze as sk
    from .schneidweg import mit_radius
    if isinstance(t, dict) and t.get("fase_step"):     # Fasen statt Eckradien nur im Bild (Paket 3.2): Zeit wie bisher
        t = {k_: v for k_, v in t.items() if k_ != "fase_step"}
    try:
        return _sf().abschnitte(sk.Querschnitt(mit_radius(profil, t)), e, True, schwenk_grenze(m))
    except (ValueError, TypeError, ZeroDivisionError, KeyError):
        return []


def aktiv(p):
    """Bauteil mit eingeschalteter 3D-Schnittbearbeitung."""
    t = p.get("technik") if isinstance(p, dict) else None
    if isinstance(t, str) and t:             # nur lesen: gemerkt einlesen (Systemcheck 19.11., json_lesen)
        try:
            d = json_lesen.nur_lesen(t)
        except ValueError:
            return False
        return isinstance(d, dict) and d.get("d3") is True
    return technik(p).get("d3") is True


class _MitQuelle(list):
    """Liste der Bearbeitungen: jede Zeile bekommt die Materialdicke ihrer Eingabezeile mit (Ende: 'dicken' =
    Dickenprofil, Kontur: 'dicke', dazu 'messprofil'; Vorschub nach der echten Wanddicke, Patrick 03.12.2026)."""
    quelle = None

    def append(self, z):
        e = self.quelle or {}
        if isinstance(z, dict) and (e.get("dicken") or e.get("dicke")):
            z.setdefault("dicken", e.get("dicken"))
            z.setdefault("dicke", e.get("dicke"))
            z.setdefault("messprofil", e.get("messprofil"))
        super().append(z)


def bearbeitungen(p, m=None, einstiche_ende=1, profil=None):
    """3D-Bearbeitungen eines Teils (nur mit Häkchen am Bauteil), je eine Zeile:
    dict(art, winkel_eingabe, winkel (verwendet = Kopfschwenk bzw. Gesamtneigung), laengs, quer, laenge (je Stück),
    anzahl, einstiche (je Stück), huelle, abstand_b (Abstand der hintersten Stelle vom Ende B [mm]), hinweis, fehler).
    Lage einer Bohrung unbekannt: abstand_b 0 (zur sicheren Seite).
    Mit profil (Stammdaten-Zeile, Plan 3E-10): Gehrung je Stück der Schnittkante mit dem dort nötigen Kopfwinkel
    (schnittflaeche.abschnitte, Liste 'abschnitte'), winkel = größter verwendeter, hinweis nennt die Länge über der
    Grenze; ohne profil wie bisher ein Winkel für den ganzen Schnitt."""
    if not aktiv(p):
        return []
    t = technik(p)
    lg = _z(p.get("laenge"))
    erg = _MitQuelle()
    for s, art, schnitt, abst in (("a", ENDE_A, "a_schnitt", lg), ("b", ENDE_B, "b_schnitt", 0.0)):
        e = erg.quelle = t.get(s) or {}
        if not e.get("d3"):
            continue
        z = dict(art=art, winkel_eingabe=e.get("winkel"), laengs=None, quer=None, anzahl=1,
                 einstiche=einstiche_ende, huelle=None, abstand_b=abst, hinweis=None, fehler=None, ende=True)
        fase = e.get("fase") if isinstance(e.get("fase"), dict) else None
        if fase and fase.get("ganze_wand") and _z(fase.get("winkel")) > 0 and not _z(e.get("winkel")):
            # Fase durch die ganze Wand (Patrick 25.11.2026): Kopf um die Neigung der Fase geschwenkt, ganzer Umfang
            z["winkel_eingabe"] = _z(fase["winkel"])
            try:
                z["winkel"], z["hinweis"] = gehrung_begrenzen(z["winkel_eingabe"], m)
            except ValueError as f:
                z.update(winkel=None, fehler=str(f))
            z.update(laenge=_z(p.get(schnitt)), fase=True)
            erg.append(z)
            continue
        schwenk = ende_schwenk(e)
        if schwenk:
            # Ende ohne Gehrung mit schräger Schnittfläche wie in der STEP: Kopf um den gemessenen Schwenk
            z.update(art=SONDER_A if s == "a" else SONDER_B, winkel_eingabe=schwenk, schwenk=True)
            try:
                z["winkel"], z["hinweis"] = gehrung_begrenzen(schwenk, m)
                if z["hinweis"]:
                    z["hinweis"] = z["hinweis"].replace("Gehrung in 3D", "Ende in 3D")
            except ValueError as f:
                z.update(winkel=None, fehler=str(f))
            z["laenge"] = _z(p.get(schnitt))
            erg.append(z)
            continue
        try:
            z["winkel"], z["hinweis"] = gehrung_begrenzen(e.get("winkel"), m)
        except ValueError as f:
            z.update(winkel=None, fehler=str(f))
        if z["winkel"] == 0 and not z["fehler"]:
            z["fehler"] = "Gehrung in 3D ohne Gehrungswinkel"
        z["laenge"] = _z(p.get(schnitt))
        if profil and not z["fehler"]:
            stuecke = _stuecke(profil, t, e, m)
            if stuecke:
                z["abschnitte"] = stuecke
                z["winkel"] = max(x["winkel"] for x in stuecke)
                z["hinweis"] = _sf().hinweis(art, stuecke, schwenk_grenze(m))
        erg.append(z)
    for e in t.get("konturen") or ():
        erg.quelle = e
        if e.get("d3") and e.get("art") == "V-Ausschnitt":     # nur die Innenwand ist geschwenkt (β/2)
            qs = e.get("qs") or ()
            z = dict(art=V_INNEN, winkel_eingabe=_z(e.get("beta")) / 2, laengs=None, quer=None,
                     anzahl=int(_z(e.get("anzahl")) or 1), einstiche=0, huelle=None, hinweis=None, fehler=None,
                     ende=False, laenge=2 * _z(qs[0]) if len(qs) == 3 else 0.0)
            try:
                z["winkel"], z["hinweis"] = gehrung_begrenzen(z["winkel_eingabe"], m)
            except ValueError as f:
                z.update(winkel=None, fehler=str(f))
            z["abstand_b"] = max(0.0, lg - _z(e.get("x"))) if lg > 0 and e.get("x") is not None else 0.0
            erg.append(z)
            continue
        if e.get("d3") and e.get("art") == "Sonderkontur" and _z(e.get("schwenk")) > 0:
            # schräge Schnittfläche wie in der STEP (Kopf um den gemessenen Schwenk), Länge = Kontur außen
            z = dict(art=KONTUR_3D, winkel_eingabe=_z(e.get("schwenk")), laengs=None, quer=None,
                     anzahl=int(_z(e.get("anzahl")) or 1), einstiche=1, huelle=_z(e.get("huelle_gemessen")) or None,
                     hinweis=None, fehler=None, ende=False, laenge=_z(e.get("gemessen")) or _z(e.get("laenge")))
            try:
                z["winkel"], z["hinweis"] = gehrung_begrenzen(z["winkel_eingabe"], m)
                if z["hinweis"]:
                    z["hinweis"] = z["hinweis"].replace("Gehrung in 3D", "Schräge Kontur in 3D")
            except ValueError as f:
                z.update(winkel=None, fehler=str(f))
            x = e.get("x")
            z["abstand_b"] = max(0.0, lg - _z(x)) if lg > 0 and isinstance(x, (int, float)) else 0.0
            erg.append(z)
            continue
        if e.get("d3") and e.get("art") != "Bohrung":
            # jede andere geschnittene Kontur mit Neigung (Patrick 30.11.2026: 3D für alle Konturen): Kopf um die
            # Gesamtneigung geschwenkt, Länge und Hüllmaß der Kontur außen wie in 2D
            try:
                ng = kontur_neigung(e, m)
            except ValueError as f:
                erg.append(dict(art=KONTUR_3D, winkel_eingabe=(e.get("neigung_l"), e.get("neigung_q")), laengs=None,
                                quer=None, winkel=None, anzahl=int(_z(e.get("anzahl")) or 1), einstiche=1,
                                huelle=None, hinweis=None, fehler=str(f), ende=False, laenge=0.0, abstand_b=0.0))
                continue
            if ng:
                from . import schneidweg
                try:
                    lg_k, hk, n_k = schneidweg.kontur(e)
                except ValueError:
                    continue            # fehlende Maße meldet schneidweg.rechnen
                if _z(e.get("gemessen")) > 0:
                    lg_k = _z(e["gemessen"])
                n_k *= 1 + len(e.get("kopien") or ())
                z = dict(art=KONTUR_3D, winkel_eingabe=(e.get("neigung_l"), e.get("neigung_q")), laengs=ng[0],
                         quer=ng[1], winkel=ng[2], anzahl=max(int(n_k), 0), einstiche=1, huelle=hk,
                         hinweis=ng[3].replace("Neigung", f"{e.get('art')}: Neigung") if ng[3] else None,
                         fehler=None, ende=False, laenge=lg_k)
                x = e.get("x")
                z["abstand_b"] = max(0.0, lg - _z(x)) if lg > 0 and isinstance(x, (int, float)) \
                    and not isinstance(x, bool) else 0.0
                erg.append(z)
            continue
        if not e.get("d3") or e.get("art") != "Bohrung":
            continue
        n = int(_z(e.get("anzahl")) or 0)
        d = _z(e.get("d"))
        z = dict(art=BOHRUNG, winkel_eingabe=(e.get("neigung_l"), e.get("neigung_q")), anzahl=max(n, 0),
                 einstiche=1, hinweis=None, fehler=None, ende=False, d=d)
        try:
            z["laengs"], z["quer"], z["winkel"], z["hinweis"] = neigung_begrenzen(e.get("neigung_l"),
                                                                                  e.get("neigung_q"), m)
        except ValueError as f:
            z.update(laengs=None, quer=None, winkel=None, fehler=str(f))
        if d <= 0 and not z["fehler"]:
            z["fehler"] = "Bohrung 3D: Ø fehlt"
        if z["fehler"]:
            z.update(laenge=0.0, huelle=None)
        else:
            gem = _z(e.get("gemessen"))
            z["laenge"] = gem if gem > 0 and not z["hinweis"] else bohrung_laenge(d, z["winkel"])
            z["huelle"] = bohrung_huelle(d, z["winkel"])
        x = e.get("x")
        if isinstance(x, (int, float)) and not isinstance(x, bool) and lg > 0:
            letzte = _z(x) + max(n - 1, 0) * _z(e.get("abstand"))
            z["abstand_b"] = max(0.0, lg - letzte - d / 2)
        else:
            z["abstand_b"] = 0.0
        erg.append(z)
    return list(erg)


def rest_letztes(p, m=None, bearb=None):
    """Rest, der hinter diesem Teil mindestens bleiben muss, wenn es das letzte der Stange ist [mm]
    (Greifmaß − Abstand der nächsten 3D-Bearbeitung vom Ende B; 0 = kein Sonderfall). Nur auf Maschinen mit 3D;
    der Greiferrest wird hier nicht addiert (Maximum in der Optimierung)."""
    if not kann_3d(m):
        return 0.0
    bearb = bearbeitungen(p, m) if bearb is None else bearb
    gueltig = [b for b in bearb if not b["fehler"]]
    if not gueltig:
        return 0.0
    if p.get("_gewendet"):          # gewendetes Duplikat: Lage zu Ende A nicht gerechnet, sicher das volle Greifmaß
        return greifmass(m)
    return max(0.0, greifmass(m) - min(b["abstand_b"] for b in gueltig))


SCHWENK_BEGRENZEN, SCHWENK_FEHLER = "begrenzen (WARNUNG)", "FEHLER"
SCHWENK_UEBER = (SCHWENK_BEGRENZEN, SCHWENK_FEHLER)


def pruefen(p, m=None, bearb=None, profil=None):
    """Status der 3D-Bearbeitung einer Position: 'FEHLER: …', 'WARNUNG: …', 'HINWEIS: …' oder None (kein 3D bzw.
    in Ordnung). Eine Maschine ohne 3D rechnet keine 3D-Bearbeitung, auch nicht stillschweigend als 2D."""
    if not aktiv(p):
        return None
    if not kann_3d(m):
        return f"FEHLER: Maschine {(m or {}).get('maschinen_id') or '?'} kann keine 3D-Bearbeitung"
    bearb = bearbeitungen(p, m, profil=profil) if bearb is None else bearb
    fehler = next((b for b in bearb if b["fehler"]), None)
    if fehler:
        return f"FEHLER: {fehler['art']}: {fehler['fehler']}"
    hinweise = [b["hinweis"] for b in bearb if b["hinweis"]]
    if hinweise:        # Plan 3E-10 G3: mit Ende und Länge
        if (m or {}).get("schwenk_ueber") == SCHWENK_FEHLER:     # Plan ArTube-Unterlagen G5: Fehler statt begrenzen
            return ("FEHLER: 3D-Winkel über dem Schwenkwinkel der Maschine – " + "; ".join(hinweise)
                    + " Vorschlag: Gehrung in zwei Schnitten, Fase kleiner oder Maschine mit größerem Schwenkwinkel")
        return "WARNUNG: 3D-Winkel begrenzt, Kontur nicht maßhaltig" + \
            ("" if not any(b.get("abschnitte") for b in bearb) else " – " + "; ".join(
                b["hinweis"] for b in bearb if b["hinweis"] and b.get("abschnitte")))
    if not bearb:
        return "HINWEIS: 3D aktiviert, aber keine Bearbeitung in 3D"
    return None
