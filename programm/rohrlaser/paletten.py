"""Palettenanzahl und Packliste (Plan Palettenbegleitschein, Patrick 24.10.2026, Freigabe „a a a a a a a a b a“;
Nachtrag Patrick 24.10.: „so genau wie möglich – nicht 3 rechnen, wenn es in Wirklichkeit 9 sind“).

Gerechnet wird lagenweise wie beim Packen, nicht über einen Raumanteil: jede Palette ist ein Stapel aus Lagen, jede
Lage gehört zu einer Position, ihre Teile liegen nebeneinander. So ist jede Zahl nachprüfbar (Text 'aufbau' je
Palette, z. B. „Pos. 10: 7 Lagen × 16 Stück (1 Reihe, 50 mm Überstand) = 112 Stück, Stapel 1.019 mm, 279 kg“).

Packstück je Position (was zusammen versandt wird):
  Rohr/Profil      Teilelänge × Außenmaß (Rundrohr Ø × Ø, Flachstahl Breite × Dicke, offene Profile A × B)
  Knickrahmen      Rahmen in der Ebene (Hüllrechteck der Schenkel) × größeres Rohrmaß
  Biegerohr        Hüllquader des Tangentenzugs + Rohr-Ø
  Blech (Editor)   Zuschnitt Länge × Breite × Dicke, Kantteil Kantlänge × Hüllmaß der Seitenansicht
  Schweißbaugruppe Abmessungen aus den Stammdaten der Baugruppe ('1200 x 800 x 600'), Gewicht je Baugruppe aus
                   'Gewicht je Teil', sonst Summe der Einzelteile; die Einzelteile reisen in der Baugruppe mit
  sonst            ohne Maße: nur nach Gewicht (Hinweis)

Ladungsträger (Tabelle Ladehilfsmittel der Frachtkosten): Teile bis zur 'max. Teillänge' des Standard-Ladungsträgers
kommen auf ihn, längere auf Langgut, noch längere sind Sonderladung (Hinweis).

Lage: die längste Seite liegt immer waagrecht; probiert werden die liegenden Ausrichtungen,
  Reihen längs = ⌊Palettenlänge / Maß längs⌋ (länger als die Palette bis 'max. Teillänge': 1 Reihe mit Überstand),
  Teile quer   = ⌊Palettenbreite / Maß quer⌋, Teile je Lage = Reihen × quer × Lagenausnutzung (abgerundet, ≥ 1;
                 Bündel, Umreifung, Kanten­schutz).
  Rundrohre liegen wahlweise versetzt (jede zweite Lage in den Mulden: Lagenabstand Ø·√3/2, je nach Breite ein
  Rohr weniger); es gilt, was mehr Stück ergibt.
  Stapelhöhe = erste Lage + je weitere Lage (Lagenabstand + Zwischenlage), höchstens 'max. Höhe inkl.
  Ladungsträger' − Höhe des Ladungsträgers (Gitterbox: ihre Innenhöhe).
Gewicht: je Palette höchstens 'max. Bruttogewicht' − Eigengewicht bzw. die Nutzlast (das kleinere).

Packen: je Ladungsträger-Art. 'Positionen mischen' (Patrick 24.10.: „Vorgabe einzeln packen, wenn Platz ist, auch
zusammen“):
  Reste zusammenpacken (Vorgabe)  jede Position zuerst auf eigene Paletten, je Palette so viele Lagen, wie Höhe und
                                  Gewicht zulassen; danach kommen angefangene Paletten als ganzer Stapel auf eine
                                  andere angefangene Palette, wenn Höhe und Gewicht reichen (lange unten)
  nie                             jede Position nur auf eigenen Paletten
  immer                           Positionen teilen sich Paletten lagenweise, lange unten
Eine angefangene Lage zählt immer mit ihrer vollen Höhe. 'Max. Stück je Palette' von Hand ersetzt die Lagenrechnung der
Position (sie liegt dann allein auf der Palette). Ergebnis ist reproduzierbar (keine Zufallswahl).
"""
import hashlib
import json
import math
import pickle
import re
import threading

from . import baugruppe, biegerohr, blech, knickrahmen
from .angebot import BAUGRUPPE, ist_baugruppe
from .stammdaten import zahl_als_text
from .zahlen import float_oder_0 as _n  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion
from .zahlen import ist_zahl as _zahl  # Audit 26.11.2026 R-01: gemeinsame Hilfsfunktion

EPS = 1e-9
HOEHE_GESAMT = 1200         # Vorgabe max. Höhe der beladenen Palette inkl. Ladungsträger [mm]
MAX_BRUTTO = 1500.0         # Vorgabe max. Bruttogewicht je Palette [kg] (Patrick 24.10.: 1,2 m und 1,5 t)
MISCHEN_RESTE, MISCHEN_NIE, MISCHEN_IMMER = "Reste zusammenpacken", "nie", "immer"
MISCHEN = (MISCHEN_RESTE, MISCHEN_NIE, MISCHEN_IMMER)
FUELLGRAD = 0.9             # Vorgabe Lagenausnutzung (Bündel, Umreifung, Kantenschutz)
GITTERBOX = "Gitterbox"
KARTON = "Karton"
SONDERBEHAELTER = "Sonderbehälter"
RAHMEN = "Palette mit Aufsetzrahmen"   # Fracht 2.0: so viele Rahmen, wie die Ladung hoch ist (rahmen_hoehe/_max)
INNEN = (GITTERBOX, KARTON, SONDERBEHAELTER)  # Maße sind Innenmaße: die Ladung steht im Ladungsträger
UEBERLAENGE = "Überlänge"   # Hinweis (Patrick 03.12.2026, D-1): lange Teile bleiben mit Überstand auf der Palette
WURZEL3_2 = math.sqrt(3) / 2


def vorgaben(einst):
    """Rechenwerte aus den Einstellungen (dict Name -> Wert; fehlende = Vorgabe)."""
    einst = einst or {}
    h = einst.get("palette_hoehe_gesamt")
    f = einst.get("palette_fuellgrad")
    b = einst.get("palette_max_brutto")
    z = einst.get("palette_zwischenlage")
    return dict(hoehe_gesamt=float(h) if _zahl(h) and h > 0 else HOEHE_GESAMT,
                fuellgrad=float(f) if _zahl(f) and 0 < f <= 1 else FUELLGRAD,
                max_brutto=float(b) if _zahl(b) and b > 0 else (None if "palette_max_brutto" in einst else MAX_BRUTTO),
                zwischenlage=float(z) if _zahl(z) and z > 0 else 0.0,
                mischen=einst.get("palette_mischen") if einst.get("palette_mischen") in MISCHEN else MISCHEN_RESTE,
                **_kern3(einst))


def _kern3(einst):
    """Packkern 3.0 (packkern.py, 25.11.2026): nur, wenn die Einstellung palette_packkern 'ja' mitkommt. Ältere
    gespeicherte Frachtberechnungen kennen den Schlüssel nicht und packen bitgleich wie bisher."""
    from . import packkern
    if einst.get("palette_packkern") != "ja":
        return {}

    def mm(n, vorgabe):
        x = einst.get(n)
        return float(x) if _zahl(x) and x >= 0 else vorgabe
    m = einst.get("palette_max_artikel")
    modus = einst.get("palette_modus")
    return dict(kern=3, ueberstand=mm("palette_ueberstand", packkern.UEBERSTAND),
                max_teil=mm("palette_max_teillaenge", packkern.MAX_TEIL), rand=mm("palette_rand", 0.0),
                abstand=mm("palette_abstand", 0.0),
                sorten=einst.get("palette_sortenrein") if einst.get("palette_sortenrein") in packkern.SORTEN
                else "normal", max_artikel=int(m) if _zahl(m) and m > 0 else 0,
                verschachteln=einst.get("palette_verschachteln") != "nein", drehen=einst.get("palette_drehen") != "nein",
                modus=modus if modus in packkern.MODI else packkern.AUTOMATISCH, hand=_hand(einst.get("palette_hand")))


def _hand(x):
    """Packliste von Hand (Frachtrechner): dict(variante, artikel {Positions-ID: {allein, achse}}, verschieben)."""
    if isinstance(x, str) and x.strip():
        try:
            x = json.loads(x)
        except ValueError:
            return {}
    return x if isinstance(x, dict) else {}


def _mm(x):
    return zahl_als_text(x, 0)


# ------------------------------------------------------------------ Packmaß
def _technik(p):
    t = (p or {}).get("technik")
    if isinstance(t, dict):
        return t
    try:
        d = json.loads(t) if t else None
    except (TypeError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def abmessungen_text(text):
    """'1200 x 800 x 600', '1200×800×600 mm' -> (1200, 800, 600); sonst None."""
    zahlen = [float(z.replace(",", ".")) for z in re.findall(r"\d+(?:[.,]\d+)?", str(text or ""))]
    zahlen = [z for z in zahlen if z > 0]
    return tuple(zahlen[:3]) if len(zahlen) >= 3 else None


def _profil_quer(abm):
    """Querschnitt (b, h) aus (form, a, b, wand) der Position (rechnen.position_werte 'profil_abm')."""
    if not abm:
        return None
    form, a, b, wand = abm
    if not _zahl(a) or a <= 0:
        return None
    if form == "Flachstahl":
        return (a, wand) if _zahl(wand) and wand > 0 else None
    if form in ("Rundrohr", "Quadratrohr"):
        return (a, a)
    return (a, b) if _zahl(b) and b > 0 else (a, a)


def packmass(p, w):
    """Packstück-Maße (l, b, h) in mm (längste zuerst) oder None, wenn sie sich nicht bestimmen lassen."""
    p, w = p or {}, w or {}
    if ist_baugruppe(p):
        bg = baugruppe.lesen(p.get("baugruppe"))
        m = abmessungen_text(((bg or {}).get("stamm") or {}).get("abmessungen"))
        return tuple(sorted(m, reverse=True)) if m else None
    t = _technik(p)
    if t and blech.lesen(p.get("technik")):
        try:
            zs = blech.zuschnitt(t)
        except (ValueError, TypeError, KeyError, ZeroDivisionError):
            return None
        s = _n(t.get("dicke"))
        if t.get("art") == blech.KANTTEIL:
            pk = blech.querschnitt(t)
            xs, ys = [x for x, _ in pk], [y for _, y in pk]
            masse = (_n(t.get("kantlaenge")), max(xs) - min(xs) + s, max(ys) - min(ys) + s)
        else:
            masse = (zs["laenge"], zs["breite"], s)
        return tuple(sorted(masse, reverse=True)) if min(masse) > 0 else None
    quer = _profil_quer(w.get("profil_abm"))
    if quer is None:
        return None
    if t and knickrahmen.lesen(t):
        k = knickrahmen.lesen(t)
        x = y = 0.0
        punkte, richtung = [(0.0, 0.0)], 0.0
        winkel = k.get("beta")
        schenkel = [_n(s) for s in k.get("schenkel") or ()]
        betas = winkel if isinstance(winkel, list) else [winkel if _zahl(winkel) else 90.0] * (len(schenkel) - 1)
        for i, s in enumerate(schenkel):
            x += s * math.cos(math.radians(richtung))
            y += s * math.sin(math.radians(richtung))
            punkte.append((x, y))
            if i < len(betas):
                richtung += _n(betas[i]) or 90.0
        xs, ys = [q[0] for q in punkte], [q[1] for q in punkte]
        masse = (max(xs) - min(xs) + min(quer), max(ys) - min(ys) + min(quer), max(quer))
        return tuple(sorted(masse, reverse=True))
    br = biegerohr.lesen(t) if t else None
    if br and br.get("xyz"):
        d = max(quer)
        pk = [q for q in br["xyz"] if isinstance(q, (list, tuple)) and len(q) == 3]
        if len(pk) >= 2:
            masse = tuple(max(q[i] for q in pk) - min(q[i] for q in pk) + d for i in range(3))
            return tuple(sorted(masse, reverse=True))
    laenge = p.get("laenge")
    if not _zahl(laenge) or laenge <= 0:
        return None
    return tuple(sorted((float(laenge),) + tuple(float(q) for q in quer), reverse=True))


def _rund(p, w):
    """Gerades Rundrohr (darf versetzt gestapelt werden)."""
    abm = (w or {}).get("profil_abm")
    t = _technik(p)
    return bool(abm and abm[0] == "Rundrohr" and not (t and (knickrahmen.lesen(t) or biegerohr.lesen(t))))


def packstuecke(positionen, werte):
    """Packstücke der Ware: [{i (Index), pos, artikel, bezeichnung, stueck, gewicht (kg je Stück oder None),
    masse (l, b, h) oder None}]. Einzelteile einer Schweißbaugruppe reisen in ihr (ohne eigene Zeile); fehlt der
    Baugruppe das Gewicht, zählt die Summe ihrer Teile."""
    bgs = baugruppe.baugruppen(positionen)
    in_bg = {j for bg_id in bgs for j in baugruppe.teile(positionen, bg_id)}
    soll = baugruppe.soll_werte(positionen) if bgs else {}
    out = []
    for i, (p, w) in enumerate(zip(positionen, werte)):
        if w is None or i in in_bg:
            continue
        n = p.get("stueck")
        if not _zahl(n) or n <= 0:
            continue
        g = w.get("gewicht")
        if p.get("art") == BAUGRUPPE and not (_zahl(g) and g > 0):
            bg = baugruppe.lesen(p.get("baugruppe"))
            teile = baugruppe.teile(positionen, bg["id"]) if bg else []
            summe, fehlt = 0.0, not teile
            for j in teile:
                gj = (werte[j] or {}).get("gewicht") if j < len(werte) else None
                je = (soll.get(j) or {}).get("je_satz") or positionen[j].get("je_satz") or 1
                if _zahl(gj) and gj > 0:
                    summe += gj * je
                else:
                    fehlt = True
            g = summe if not fehlt else None
        masse = packmass(p, w)
        out.append(dict(i=i, pos=p.get("pos"), artikel=p.get("artikel") or "", bezeichnung=p.get("bezeichnung") or "",
                        stueck=int(n), gewicht=g if _zahl(g) and g > 0 else None, masse=masse,
                        laenge_min=None if masse else _laenge_min(positionen, i),
                        id=p.get("id"), rund=_rund(p, w), profil=_profil(p, w), gerade=_gerade(p, w),
                        werkstoff=w.get("grundwerkstoff")))
    return out


def _laenge_min(positionen, i):
    """Bekannte Mindestlänge eines Packstücks ohne Packmaße [mm] oder None (Patrick 04.12.2026: Sätze landeten in
    Gitterboxen, in die ihre Teile nicht passen): die Länge der Position, bei einer Schweißbaugruppe ohne Abmessungen
    das längste Einzelteil. Nur für die Wahl des Ladungsträgers, die Packung bleibt „nur nach Gewicht“."""
    p = positionen[i]
    if ist_baugruppe(p):
        bg = baugruppe.lesen(p.get("baugruppe"))
        ls = [_n(positionen[j].get("laenge")) for j in (baugruppe.teile(positionen, bg["id"]) if bg else [])]
        ls = [x for x in ls if x]
        return max(ls) if ls else None
    return _n(p.get("laenge")) or None


def _gerade(p, w):
    """Gerades Profilteil (Rohr, Profil): nur solche lassen sich ineinander schieben (Packkern 3.0)."""
    t = _technik(p)
    return bool((w or {}).get("profil_abm") and not ist_baugruppe(p) and not (
        t and (knickrahmen.lesen(t) or biegerohr.lesen(t) or blech.lesen(p.get("technik")))))


def _profil(p, w):
    abm = (w or {}).get("profil_abm")
    return tuple(abm) if abm and _gerade(p, w) else None


# ------------------------------------------------------------------ Ladungsträger
def _lht(lht_zeilen, lht_id):
    for z in lht_zeilen or ():
        if z.get("lht_id") == lht_id and (z.get("aktiv") or "ja") != "nein":
            return z
    return None


def _max_laenge(z):
    return _n(z.get("max_laenge")) or _n(z.get("laenge"))


def traeger_waehlen(masse, std, lg):
    """Ladungsträger für ein Packstück: (Zeile, Hinweis oder None)."""
    l = masse[0] if masse else 0.0
    if not std:
        return lg, None
    if not l or l <= _max_laenge(std) + EPS:
        return std, None
    if lg and l <= _max_laenge(lg) + EPS:
        return lg, None
    if lg:
        return lg, "länger als der Langgut-Ladungsträger: Sonderladung prüfen"
    if std.get("art") in INNEN + (RAHMEN,):   # C-2026-012 F1: deutlich sagen, dass es nicht hineinpasst
        return std, (f"länger als der Ladungsträger erlaubt: passt nicht in {std.get('bezeichnung') or std['lht_id']} "
                     "(kein Langgut eingestellt), Sonderladung prüfen")
    return std, "länger als der Ladungsträger erlaubt (kein Langgut eingestellt): Sonderladung prüfen"


def gesamthoehe(z, v):
    """Max. Höhe des fertigen Packstücks inkl. Ladungsträger [mm]: Wert des Packmittels, sonst Einstellung."""
    return _n(z.get("max_hoehe")) or v["hoehe_gesamt"]


def stapelhoehe(z, v):
    """Für die Ladung nutzbare Höhe [mm]: max. Höhe inkl. Ladungsträger − dessen Höhe (Gitterbox, Karton:
    Innenhöhe; Palette mit Aufsetzrahmen: höchstens max. Anzahl × Rahmenhöhe)."""
    hg = gesamthoehe(z, v)
    if z.get("art") in INNEN and _n(z.get("hoehe")):
        return min(_n(z["hoehe"]), hg)
    if z.get("art") == RAHMEN and _n(z.get("rahmen_hoehe")) and _n(z.get("rahmen_max")):
        return min(_n(z["rahmen_hoehe"]) * _n(z["rahmen_max"]), hg - _n(z.get("hoehe")))
    return hg - _n(z.get("hoehe"))


def rahmen_anzahl(z, stapel):
    """Aufsetzrahmen für eine Ladung der Höhe stapel [mm] (mindestens 1, höchstens rahmen_max); 0 ohne Rahmen-Art."""
    rh = _n(z.get("rahmen_hoehe"))
    if z.get("art") != RAHMEN or rh <= 0:
        return 0
    n = max(1, math.ceil(stapel / rh - 1e-6))
    return int(min(n, _n(z.get("rahmen_max")) or n))


def untergrenze(stuecke, z, v):
    """Untergrenze der Ladungsträger z für die Packstücke (C-2026-012 F4, Patrick 16.12.2026): je Grundwerkstoff
    (nie gemischt) das Größere aus Gewicht ÷ Zuladung und Volumen ÷ Laderaum (Grundfläche mit Überstand an der
    langen Seite bzw. längstem Teil × nutzbare Höhe), mindestens 1. Weniger geht nie; None ohne Ladungsträger."""
    if not z or not stuecke:
        return None
    last, hoehe = nutzlast(z, v), stapelhoehe(z, v)
    laenge, breite = _n(z.get("laenge")), _n(z.get("breite"))
    ueber = 0.0 if z.get("art") in INNEN else v.get("ueberstand", 0.0)
    gruppen = {}
    for s in stuecke:
        g = gruppen.setdefault(s.get("werkstoff") or "", [0.0, 0.0, 0.0])
        g[0] += (s["gewicht"] or 0.0) * s["stueck"]
        if s["masse"]:
            g[1] += s["masse"][0] * s["masse"][1] * s["masse"][2] * s["stueck"]
            g[2] = max(g[2], s["masse"][0])
    n = 0
    for kg, vol, l_max in gruppen.values():
        raum = breite * max(laenge + 2 * ueber, l_max) * hoehe
        n += max(1, math.ceil(kg / last - 1e-9) if last else 1, math.ceil(vol / raum - 1e-9) if raum > EPS else 1)
    return n


def nutzlast(z, v):
    """Zuladung je Ladungsträger [kg] (None = ohne Grenze)."""
    werte = []
    if _n(z.get("nutzlast")):
        werte.append(_n(z["nutzlast"]))
    if v["max_brutto"]:
        werte.append(v["max_brutto"] - _n(z.get("eigengewicht")))
    return max(0.0, min(werte)) if werte else None


# ------------------------------------------------------------------ Lagen
class Plan:
    """Lagenaufbau einer Position auf einem Ladungsträger: Stück je Lage (abwechselnd bei versetzten Rundrohren),
    Höhe der ersten Lage, Abstand jeder weiteren Lage (inkl. Zwischenlage), höchstens lagen_max Lagen."""

    def __init__(self, je_lage, erste, abstand, lagen_max, text, hand=False):
        self.je_lage, self.erste, self.abstand, self.lagen_max = je_lage, erste, abstand, lagen_max
        self.text, self.hand = text, hand
        self.geo = None         # für die Skizze: dict(teil (längs, quer, hoch) mm, reihen, quer_je, ueber, versetzt)

    def geometrie(self):
        """Lagenaufbau für die Skizze (palette_skizze.py) oder None (von Hand, größer als der Ladungsträger)."""
        return dict(self.geo, erste=self.erste, abstand=self.abstand, je_lage=list(self.je_lage)) if self.geo else None

    def stueck(self, lagen):
        """Stück in so vielen vollen Lagen."""
        n = len(self.je_lage)
        return sum(self.je_lage[i % n] for i in range(lagen))

    def lagen_fuer(self, stueck):
        """Lagen, die stueck Teile brauchen (die letzte ggf. angefangen)."""
        lagen, summe = 0, 0
        while summe < stueck:
            summe += self.je_lage[lagen % len(self.je_lage)]
            lagen += 1
        return lagen

    def hoehe(self, lagen):
        return self.erste + (lagen - 1) * self.abstand if lagen else 0.0

    def lagen_in(self, hoehe):
        """Wie viele Lagen passen in diese Höhe?"""
        if hoehe + EPS < self.erste:
            return 0
        return 1 + int((hoehe - self.erste) // self.abstand + EPS) if self.abstand > EPS else self.lagen_max

    @property
    def voll(self):
        return self.stueck(self.lagen_max)


def lagenplan(masse, rund, z, v):
    """Bester Lagenaufbau eines Packstücks auf dem Ladungsträger z: (Plan oder None, Hinweis oder None)."""
    pl, pb = _n(z.get("laenge")), _n(z.get("breite"))
    if pb > pl:
        pl, pb = pb, pl
    hoehe = stapelhoehe(z, v)
    if not (pl and pb) or hoehe <= 0:
        return None, "Maße des Ladungsträgers fehlen: nur nach Gewicht"
    ml = max(_max_laenge(z), pl)
    f, zl = v["fuellgrad"], v["zwischenlage"]
    best = None
    lagen = {(masse[a], masse[b], masse[c]) for a, b, c in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (2, 0, 1))}
    for x, y, h in sorted(lagen, reverse=True):
        reihen = math.floor(pl / x + EPS) if x <= pl + EPS else (1 if x <= ml + EPS else 0)
        quer = math.floor(pb / y + EPS)
        if not reihen or not quer or h > hoehe + EPS:
            continue
        ueber = x - pl if x > pl + EPS else 0.0
        arten = [([quer], h, "")]
        if rund and abs(y - h) < EPS and quer >= 1:
            quer2 = math.floor((pb - y / 2) / y + EPS)
            arten.append(([quer, quer2] if quer2 < quer else [quer], h * WURZEL3_2, ", versetzt gestapelt"))
        for quer_je, abstand, art in arten:
            je = [max(1, math.floor(reihen * q * f + EPS)) for q in quer_je if q > 0]
            if not je:
                continue
            p = Plan(je, h, abstand + zl, 0, "")
            p.lagen_max = p.lagen_in(hoehe)
            reihe = f"{reihen} Reihe{'n' if reihen != 1 else ''}" + (f", {_mm(ueber)} mm Überstand" if ueber else "")
            stk = "/".join(str(x) for x in je)
            p.text = f"{stk} Stück je Lage ({reihe}{art}; Teil {_mm(x)} × {_mm(y)} × {_mm(h)} mm)"
            p.geo = dict(teil=(x, y, h), reihen=reihen, quer_je=list(quer_je), ueber=ueber, versetzt=bool(art))
            if best is None or p.voll > best.voll:
                best = p
    if best is None:
        p = Plan([1], masse[2], masse[2] + zl, 1, f"größer als der Ladungsträger: 1 Stück, Teil {_mm(masse[0])} × "
                 f"{_mm(masse[1])} × {_mm(masse[2])} mm")
        return p, "größer als der Ladungsträger: 1 Stück je Ladungsträger, Sonderladung prüfen"
    return best, None


# ------------------------------------------------------------------ Packen
def _neue(paletten, z):
    pal = dict(lht=z, hoehe=0.0, gewicht=0.0, inhalt=[], aufbau=[], unbekannt=False)
    paletten.append(pal)
    return pal


def _passen(pal, it, frei, last):
    """(Stück, Lagen), die von it noch auf die Palette passen (Höhe, Gewicht, Rest der Position)."""
    plan, g = it["plan"], it["g"]
    n_g = math.inf if last is None or g <= EPS else math.floor((last - pal["gewicht"]) / g + 1e-7)
    if plan is None:
        return max(0, min(n_g, it["rest"])), 0
    hoehe = frei - pal["hoehe"] - (it["zl"] if pal["hoehe"] > EPS else 0.0)
    lagen = min(plan.lagen_in(hoehe), plan.lagen_max)
    n = min(plan.stueck(lagen), n_g, it["rest"])
    return (n, plan.lagen_fuer(n)) if n > 0 else (0, 0)


def _reste_zusammen(liste, frei, last, zl):
    """Angefangene Paletten (je eine Position) als ganzen Stapel auf eine frühere Palette setzen, wenn Höhe und
    Gewicht reichen; Paletten mit Teilen ohne Maße bleiben allein. Ergebnis: verbleibende Paletten."""
    for b in reversed(liste[1:]):
        if b["unbekannt"] or not b["hoehe"]:
            continue
        for a in liste:
            if a is b:
                break
            if a["unbekannt"] or not a["hoehe"] or a.get("weg"):
                continue
            if a["hoehe"] + zl + b["hoehe"] <= frei + EPS and (last is None or a["gewicht"] + b["gewicht"] <=
                                                                 last + 1e-6):
                a["hoehe"] += zl + b["hoehe"]
                a["gewicht"] += b["gewicht"]
                a["inhalt"] += b["inhalt"]
                a["aufbau"] += b["aufbau"]
                b["weg"] = True
                break
    return [p for p in liste if not p.get("weg")]


MERKER_AB_STUECK = 1000         # Packkern 3.0: ab so vielen Teilen gleiche Rechnungen merken
MERKER_MAX = 24
_merker = {}                    # Schlüssel -> gepickeltes Ergebnis (jede Rückgabe eine eigene Kopie)
_merker_sperre = threading.Lock()


def _merker_schluessel(positionen, einst, args):
    if vorgaben(einst).get("kern") != 3:
        return None
    try:
        if sum(int(p.get("stueck") or 0) for p in positionen) < MERKER_AB_STUECK:
            return None
        return hashlib.sha256(pickle.dumps(args, protocol=4)).digest()
    except Exception:           # noqa: BLE001  (nicht abbildbare Eingaben: einfach rechnen)
        return None


def packen(positionen, werte, lht_zeilen, std_id, lg_id, einst=None, max_je=None):
    """Packliste wie _packen, große Sendungen gemerkt (Supportpaket 26.11.2026: Angebot mit 40.000 Teilen, „Fracht
    berechnen …“ und danach „Packvorschlag“ rechneten je 23 s dasselbe): gleiche Eingaben liefern eine Kopie des
    gemerkten Ergebnisses, bitgleich (pickle), jede Änderung (Teile, Ladungsträger, Einstellungen, von Hand) rechnet
    neu."""
    schl = _merker_schluessel(positionen, einst, (positionen, werte, lht_zeilen, std_id, lg_id, einst, max_je))
    if schl is not None:
        with _merker_sperre:
            daten = _merker.pop(schl, None)
            if daten is not None:
                _merker[schl] = daten           # zuletzt benutzt ans Ende
        if daten is not None:
            return pickle.loads(daten)
    erg = _packen(positionen, werte, lht_zeilen, std_id, lg_id, einst, max_je)
    if schl is not None:
        try:
            daten = pickle.dumps(erg, protocol=4)
        except Exception:       # noqa: BLE001
            return erg
        with _merker_sperre:
            _merker[schl] = daten
            while len(_merker) > MERKER_MAX:
                _merker.pop(next(iter(_merker)))
    return erg


def _packen(positionen, werte, lht_zeilen, std_id, lg_id, einst=None, max_je=None):
    """Packliste des Angebots. max_je = {Positions-ID: max. Stück je Palette von Hand}.
    Ergebnis: dict(paletten=[{nr, lht_id, bezeichnung, inhalt=[(Packstück-Index, Stück)], netto, brutto, hoehe
    (inkl. Ladungsträger), aufbau [Text je Position]}], anzahl, je_lht {lht_id: Anzahl}, stuecke (Packstücke mit
    plan_text, je_palette), hinweise, gesamt_stueck, netto, vorgaben)."""
    v = vorgaben(einst)
    std, lg = _lht(lht_zeilen, std_id), _lht(lht_zeilen, lg_id)
    stuecke = packstuecke(positionen, werte)
    hinweise = []
    leer = dict(paletten=[], anzahl=0, je_lht={}, stuecke=stuecke, hinweise=hinweise, vorgaben=v,
                gesamt_stueck=sum(s["stueck"] for s in stuecke), netto=None,
                untergrenze=untergrenze(stuecke, std, v))
    if not std and not lg:
        hinweise.append(f"Ladungsträger '{std_id or ''}' fehlt (Frachtkosten › Ladehilfsmittel bzw. Einstellungen): "
                        "Paletten bitte von Hand eintragen")
        return leer
    gruppen = {}
    for k, s in enumerate(stuecke):
        z, h = traeger_waehlen(s["masse"] or ((s["laenge_min"],) if s.get("laenge_min") else None), std, lg)
        name = f"Pos. {s['pos'] or '?'}"
        laenge = s["masse"][0] if s["masse"] else s.get("laenge_min")     # ohne Maße: bekannte Länge (Codex #821)
        if (v.get("kern") == 3 and std and std.get("art") not in INNEN and laenge
                and laenge <= v["max_teil"] + EPS):     # Patrick 25.11.: Überstand bis max. Teillänge
            z, h = std, None
            # Patrick 03.12.2026 (A-2026-003, D-1): bleibt auf der Palette, aber deutlich als Überlänge melden
            if _max_laenge(std) and laenge > _max_laenge(std) + EPS:
                s["ueberlaenge"] = laenge
                hinweise.append(f"{name}: {UEBERLAENGE} {_mm(laenge)} mm auf "
                                f"{std.get('bezeichnung') or std['lht_id']} (max. Teillänge {_mm(_max_laenge(std))} mm), "
                                "mit Überstand gepackt: Langgut prüfen")
        if h:
            hinweise.append(f"{name}: {h}")
        hand = (max_je or {}).get(str(s.get("id")))
        plan = None
        if _zahl(hand) and hand >= 1:
            plan = Plan([int(hand)], stapelhoehe(z, v), 0.0, 1, f"{int(hand)} Stück je Palette (von Hand)", hand=True)
        elif s["masse"]:
            plan, h = lagenplan(s["masse"], s.get("rund"), z, v)
            if h and v.get("kern") == 3 and plan is not None:     # Packkern 3.0 rechnet selbst (Überstand)
                h = None
            if h:
                hinweise.append(f"{name}: {h}")
        else:
            hinweise.append(f"{name}: Maße unbekannt, nur nach Gewicht gepackt"
                            + (f" (Länge {_mm(s['laenge_min'])} mm beim Ladungsträger berücksichtigt)"
                               if s.get("laenge_min") else ""))
        if s["gewicht"] is None:
            hinweise.append(f"{name}: Gewicht fehlt, Paletten nur nach Lagen")
        last = nutzlast(z, v)
        s["lht_id"] = z["lht_id"]
        s["plan_text"] = plan.text if plan else ""
        s["plan_geo"] = plan.geometrie() if plan else None
        voll = plan.voll if plan else math.inf
        if last is not None and s["gewicht"]:
            voll = min(voll, math.floor(last / s["gewicht"] + 1e-7))
        s["je_palette"] = int(voll) if voll != math.inf else None
        if s["je_palette"] == 0:
            hinweise.append(f"{name}: ein Teil ist schwerer als die Zuladung der Palette")
        gruppen.setdefault(z["lht_id"], (z, []))[1].append(
            dict(k=k, n=s["stueck"], rest=s["stueck"], g=s["gewicht"] or 0.0, plan=plan,
                 l=(s["masse"] or (0.0,))[0], zl=v["zwischenlage"]))
    if v.get("kern") == 3:
        from . import packkern
        return packkern.packen(leer, stuecke, gruppen, std, v, hinweise, _fertig, max_je)
    paletten, je_lht = [], {}
    for lht_id, (z, items) in sorted(gruppen.items(), key=lambda x: (x[0] != (std or {}).get("lht_id"), x[0])):
        items.sort(key=lambda it: (-it["l"], it["k"]))
        last, frei = nutzlast(z, v), stapelhoehe(z, v)
        liste = []
        for it in items:
            while it["rest"] > 0:
                # nie mischen / Reste: nur die zuletzt angefangene Palette dieser Position kann noch Platz haben
                # (frühere sind voll); nicht jedes Mal alle durchsuchen, sonst wird es bei vielen Kartons quadratisch
                kandidaten = liste if v["mischen"] == MISCHEN_IMMER else (
                    liste[-1:] if liste and liste[-1]["inhalt"] and liste[-1]["inhalt"][0][0] == it["k"] else [])
                ziel = None
                for pal in kandidaten:
                    n, lagen = _passen(pal, it, frei, last)
                    if n > 0:
                        ziel = (pal, n, lagen)
                        break
                if ziel is None:
                    pal = _neue(liste, z)
                    n, lagen = _passen(pal, it, frei, last)
                    n = max(1, n)                 # zu schwer/zu groß: trotzdem 1 Stück je Palette
                    lagen = lagen or (1 if it["plan"] else 0)
                    ziel = (pal, n, lagen)
                pal, n, lagen = ziel
                if it["plan"] is not None and lagen:
                    davor = pal["hoehe"] + (it["zl"] if pal["hoehe"] > EPS else 0.0)
                    pal["hoehe"] = davor + it["plan"].hoehe(lagen)
                pal["gewicht"] += n * it["g"]
                pal["unbekannt"] = pal["unbekannt"] or it["plan"] is None
                pal["inhalt"].append([it["k"], n])
                pal["aufbau"].append((it["k"], n, lagen))
                it["rest"] -= n
        if v["mischen"] == MISCHEN_RESTE:
            liste = _reste_zusammen(liste, frei, last, v["zwischenlage"])
        je_lht[lht_id] = len(liste)
        paletten += _fertig(liste, lht_id, z, stuecke, v)
    for nr, pal in enumerate(paletten, start=1):
        pal["nr"] = nr
    gewichte = [s["gewicht"] for s in stuecke]
    return dict(leer, paletten=paletten, anzahl=len(paletten), je_lht=je_lht,
                netto=sum(g * s["stueck"] for g, s in zip(gewichte, stuecke) if g is not None))


def _fertig(liste, lht_id, z, stuecke, v):
    """Paletten der Packliste aus dem Aufbau (inhalt [(k, n)], aufbau [(k, n, lagen)], hoehe der Ladung)."""
    paletten = []
    for pal in liste:
        netto = sum(stuecke[k]["gewicht"] * n for k, n in pal["inhalt"] if stuecke[k]["gewicht"] is not None)
        aufbau = []
        for k, n, lagen in pal["aufbau"]:
            s = stuecke[k]
            t = f"Pos. {s['pos'] or '?'}: {_mm(n)} Stück"
            if lagen and s["plan_text"].startswith("verschachtelt"):      # Packkern 3.0: U in U
                t += f", {s['plan_text']}"
            elif lagen:
                t += f" in {lagen} Lage{'n' if lagen != 1 else ''} à {s['plan_text']}"
            if s["gewicht"]:
                t += f", {zahl_als_text(s['gewicht'] * n, 0)} kg"
            aufbau.append(t)
        lang = max((stuecke[k].get("ueberlaenge") or 0.0 for k, _ in pal["inhalt"]), default=0.0)
        if lang:                  # Patrick 03.12.2026 (D-1): Überlänge auf der Packliste sichtbar
            aufbau.append(f"{UEBERLAENGE} {_mm(lang)} mm: Langgut prüfen")
        hoehe = pal["hoehe"] + (_n(z.get("hoehe")) if z.get("art") not in INNEN else 0.0) if pal["hoehe"] else None
        rahmen = rahmen_anzahl(z, pal["hoehe"])
        if rahmen:                # Fracht 2.0: Palette + Rahmen; die Ladung steht in den Rahmen
            hoehe = _n(z.get("hoehe")) + rahmen * _n(z["rahmen_hoehe"])
            aufbau.append(f"{rahmen} Aufsetzrahmen à {_mm(z['rahmen_hoehe'])} mm (Ladung {_mm(pal['hoehe'])} mm)")
        paletten.append(dict(lht_id=lht_id, bezeichnung=z.get("bezeichnung") or lht_id,
                             inhalt=[(k, n) for k, n in pal["inhalt"]], netto=netto,
                             brutto=netto + _n(z.get("eigengewicht")) + rahmen * _n(z.get("rahmen_gewicht")),
                             hoehe=hoehe, aufbau=aufbau, rahmen=rahmen, ueberlaenge=lang or None,
                             aussen=aussenmass(z, hoehe, [stuecke[k] for k, _ in pal["inhalt"]]),
                             schichten=[dict(k=k, stueck=n, lagen=lagen) for k, n, lagen in pal["aufbau"]],
                             masse=(_n(z.get("laenge")), _n(z.get("breite")), _n(z.get("hoehe"))),
                             art=z.get("art"), zwischenlage=v["zwischenlage"],
                             hoehe_max=stapelhoehe(z, v) if z.get("art") == KARTON else gesamthoehe(z, v)))
        if pal.get("kern3"):
            paletten[-1].update(pal["kern3"])
            if pal["kern3"].get("teile") and z.get("art") not in INNEN:     # Überstand: Außenmaß aus den Teilen
                t = pal["kern3"]["teile"]
                pl, pb = _n(z.get("laenge")), _n(z.get("breite"))
                el = max(pl, max(x["x1"] for x in t)) - min(0.0, min(x["x0"] for x in t))
                eb = max(pb, max(x["y1"] for x in t)) - min(0.0, min(x["y0"] for x in t))
                a = paletten[-1]["aussen"]
                el, eb = max(el, a[0]), max(eb, a[1])
                paletten[-1]["aussen"] = (max(el, eb), min(el, eb), a[2])
    return paletten


def aussenmass(z, hoehe, stuecke=()):
    """Außenmaß (l, b, h) [mm] des fertigen Packstücks: Gitterbox, Karton, Sonderbehälter ihr Außenmaß (sonst
    Innenmaß), Paletten ihre Grundfläche, länger um überstehende Teile; Höhe = Gesamthöhe (bzw. Außenhöhe)."""
    l, b = _n(z.get("laenge")), _n(z.get("breite"))
    if z.get("art") in INNEN:
        al, ab, ah = _n(z.get("aussen_laenge")) or l, _n(z.get("aussen_breite")) or b, _n(z.get("aussen_hoehe"))
        return (max(al, ab), min(al, ab), ah or _n(z.get("hoehe")))
    if z.get("art") == RAHMEN:
        l, b = _n(z.get("aussen_laenge")) or l, _n(z.get("aussen_breite")) or b
    else:
        for s in stuecke:
            if s.get("masse") and s["masse"][0] > max(l, b) + EPS and (s.get("plan_geo") or {}).get("ueber"):
                l = max(l, s["masse"][0])
    return (max(l, b), min(l, b), _n(hoehe))


def lht_liste(e):
    """Ladungsträger einer Packliste für die Fracht: [{lht_id, anzahl}] wie bisher; Kartons zusätzlich mit brutto_je
    (Bruttogewicht je Paket, für Preise je Paket) und masse (Außenmaß), Paletten mit Aufsetzrahmen mit rahmen (Summe
    der Rahmen) – Fracht 2.0."""
    out = []
    for k, n in e["je_lht"].items():
        if not n:
            continue
        x = dict(lht_id=k, anzahl=n)
        pals = [p for p in e["paletten"] if p["lht_id"] == k]
        if pals and pals[0].get("art") == KARTON:
            x["brutto_je"] = [round(p["brutto"], 3) for p in pals]
            x["masse"] = list(pals[0].get("aussen") or ())
        elif pals and any(p.get("kern") == 3 for p in pals):    # Packkern 3.0: Überstand zählt für Maß und ldm
            a = [p.get("aussen") for p in pals]
            if all(m and m[0] and m[1] for m in a):
                x["masse"] = [max(m[i] for m in a) for i in range(3)]
                x["ldm"] = round(sum(m[0] * m[1] for m in a) / 1e6 / 2.4, 4)
        if any(p.get("rahmen") for p in pals):
            x["rahmen"] = sum(p.get("rahmen") or 0 for p in pals)
        if pals:                 # Transportbedingungen (26.11.2026): größtes beladenes Packstück, schwerstes Packstück
            a = [p.get("aussen") for p in pals]
            if all(m and len(m) == 3 for m in a):
                x["ladung"] = [max(_n(m[i]) for m in a) for i in range(3)]
            x["kg_max"] = round(max(_n(p.get("brutto")) for p in pals), 3)
            lang = max((_n(p.get("ueberlaenge")) for p in pals), default=0.0)
            if lang:              # Patrick 03.12.2026 (D-1): Überlänge für Fracht und Anzeige
                x["ueberlaenge"] = lang
        out.append(x)
    return out


def ladung(positionen, werte, lht_zeilen, std_id, lg_id, einst=None):
    """Ladungsträger für die Fracht wie fracht.packvorschlag: ([{lht_id, anzahl, …}], hinweise) (lht_liste)."""
    e = packen(positionen, werte, lht_zeilen, std_id, lg_id, einst)
    return lht_liste(e), e["hinweise"]


def packmittel_kosten(eintraege, lht_zeilen, satz_verpackung=0.0, tausch=None, dienstleister=None, kundennr=None,
                      datum=None):
    """Kosten der Packmittel einer Sendung (Fracht 2.0): je Ladungsträger Preis (Kauf bzw. Miete; Tausch 0 € mit
    Hinweis auf den Pfand) + Sicherungsmaterial + Packzeit × Stundensatz Verpackung, dazu die Aufsetzrahmen.
    eintraege = [{lht_id, anzahl, rahmen?}]. Ergebnis: dict(gesamt, zeilen [(Text, €)], hinweise, mit_preis
    (mindestens ein Packmittel hat einen Preis)).
    tausch = Tauschregeln (Packmittelmanagement 26.11.2026, packmittel_tausch.py; None = wie bisher): Tauschpackmittel
    kosten dann je nach Regel des Dienstleisters Tauschzuschlag, Pfand, Rückführung oder Wiederbeschaffung; dazu
    kategorien (Kostenart je Zeile), posten {Kostenart: €}, tausch_stuecke und neu=True."""
    if tausch is not None:
        return _packmittel_kosten_2(eintraege, lht_zeilen, satz_verpackung, tausch, dienstleister, kundennr, datum)
    lht = {z["lht_id"]: z for z in lht_zeilen or () if z.get("lht_id")}
    zeilen, hinweise, mit_preis = [], [], False
    for e in eintraege or ():
        z, n = lht.get(e.get("lht_id")), int(_n(e.get("anzahl")))
        if not z or n <= 0:
            continue
        name = z.get("bezeichnung") or z["lht_id"]
        tausch = z.get("abrechnung") == "Tausch"
        teile = []
        if _zahl(z.get("preis")) and not tausch:
            teile.append((f"{n} × {name} ({z.get('abrechnung') or 'Kauf'})", n * _n(z["preis"])))
            mit_preis = True
        elif tausch:
            hinweise.append(f"{name}: Tausch" + (f", Pfand {zahl_als_text(_n(z.get('pfand')), 2)} € je Stück"
                                                  if _n(z.get("pfand")) else "") + " (keine Kosten berechnet)")
            mit_preis = True
        else:
            hinweise.append(f"{name}: Preis fehlt (Packmittel → Preis je Stück)")
        if _n(z.get("sicherung")):
            teile.append((f"Sicherungsmaterial {n} × {zahl_als_text(_n(z['sicherung']), 2)} €", n * _n(z["sicherung"])))
            mit_preis = True
        if _n(z.get("packzeit")) and _n(satz_verpackung):
            teile.append((f"Packzeit {n} × {zahl_als_text(_n(z['packzeit']), 1)} min × "
                          f"{zahl_als_text(_n(satz_verpackung), 2)} €/h", n * _n(z["packzeit"]) / 60 * _n(satz_verpackung)))
            mit_preis = True
        r = int(_n(e.get("rahmen")))
        if r and _n(z.get("rahmen_preis")):
            teile.append((f"{r} Aufsetzrahmen × {zahl_als_text(_n(z['rahmen_preis']), 2)} €", r * _n(z["rahmen_preis"])))
            mit_preis = True
        elif r:
            hinweise.append(f"{name}: Preis der Aufsetzrahmen fehlt")
        zeilen += teile
    from .ausgabe import kaufm_runden
    zeilen = [(t, kaufm_runden(b, 2)) for t, b in zeilen]
    return dict(gesamt=kaufm_runden(sum(b for _, b in zeilen), 2), zeilen=zeilen, hinweise=hinweise,
                mit_preis=mit_preis)


def _packmittel_kosten_2(eintraege, lht_zeilen, satz_verpackung, regeln, dienstleister, kundennr, datum):
    """Packmittelkosten mit Tauschregeln: Kostenart je Zeile (packmittel_tausch.KATEGORIEN), nie doppelt."""
    from . import packmittel_tausch as pt
    from .ausgabe import kaufm_runden
    lht = {z["lht_id"]: z for z in lht_zeilen or () if z.get("lht_id")}
    zeilen, hinweise, mit_preis = [], [], False
    for e in eintraege or ():
        z, n = lht.get(e.get("lht_id")), int(_n(e.get("anzahl")))
        if not z or n <= 0:
            continue
        name = z.get("bezeichnung") or z["lht_id"]
        if not pt.tauschbar(z):
            if _zahl(z.get("preis")):
                zeilen.append((f"{n} × {name} ({z.get('abrechnung') or 'Kauf'})", n * _n(z["preis"]), pt.PACKMITTEL))
            else:
                hinweise.append(f"{name}: Preis fehlt (Packmittel → Preis je Stück)")
        if _n(z.get("sicherung")):
            zeilen.append((f"Verpackung/Sicherung {n} × {zahl_als_text(_n(z['sicherung']), 2)} €",
                           n * _n(z["sicherung"]), pt.VERPACKUNG))
        if _n(z.get("packzeit")) and _n(satz_verpackung):
            zeilen.append((f"Packzeit {n} × {zahl_als_text(_n(z['packzeit']), 1)} min × "
                           f"{zahl_als_text(_n(satz_verpackung), 2)} €/h", n * _n(z["packzeit"]) / 60
                           * _n(satz_verpackung), pt.VERPACKUNG))
        r = int(_n(e.get("rahmen")))
        if r and _n(z.get("rahmen_preis")):
            zeilen.append((f"{r} Aufsetzrahmen × {zahl_als_text(_n(z['rahmen_preis']), 2)} €",
                           r * _n(z["rahmen_preis"]), pt.PACKMITTEL))
        elif r:
            hinweise.append(f"{name}: Preis der Aufsetzrahmen fehlt")
        if _zahl(z.get("bestand")) and n > z["bestand"]:
            hinweise.append(f"{name}: {n} Stück nötig, nur {int(z['bestand'])} verfügbar")
    t = pt.kosten(eintraege, lht_zeilen, regeln, dienstleister, kundennr, datum)
    zeilen += t["zeilen"]
    hinweise += t["hinweise"]
    mit_preis = bool(zeilen) or any(x["getauscht"] for x in t["stuecke"])
    zeilen = [(text, kaufm_runden(b, 2), k) for text, b, k in zeilen]
    posten = {}
    for _, b, k in zeilen:
        posten[k] = round(posten.get(k, 0.0) + b, 2)
    return dict(gesamt=kaufm_runden(sum(b for _, b, _ in zeilen), 2), zeilen=[(x, b) for x, b, _ in zeilen],
                kategorien=[k for _, _, k in zeilen], posten=posten, hinweise=hinweise, mit_preis=mit_preis,
                tausch_stuecke=t["stuecke"], fehlt=t["fehlt"], neu=True, dienstleister=dienstleister)


# ------------------------------------------------------------------ günstigste Ladungsträger (Patrick 29.10.2026, 3a)
OHNE_WAHL = ("Langgut", "Sonderladung", KARTON)   # (Palette mit Aufsetzrahmen, Sonderbehälter: wählbar)   # nie Standard-Palette: Langgut nur für lange Teile, Kartons
PAKET_NICHT = ("größer als", "länger als", "Gewicht fehlt", "Maße unbekannt", "schwerer als")  # dann kein Paket


def kandidaten(lht_zeilen, lg_id):
    """Ladungsträger, die als Standard in Frage kommen: aktiv, mit Länge und Breite, kein Langgut und keine
    Sonderladung, nicht der Langgut-Träger selbst."""
    return [z for z in lht_zeilen or () if z.get("lht_id") and (z.get("aktiv") or "ja") != "nein"
            and z.get("art") not in OHNE_WAHL and z["lht_id"] != lg_id and _n(z.get("laenge")) and _n(z.get("breite"))]


def kartons(lht_zeilen):
    """Aktive Kartons mit Länge und Breite (Paketversand)."""
    return [z for z in lht_zeilen or () if z.get("lht_id") and (z.get("aktiv") or "ja") != "nein"
            and z.get("art") == KARTON and _n(z.get("laenge")) and _n(z.get("breite"))]


GESCHLOSSEN = INNEN + (RAHMEN,)   # Ladung steht im Ladungsträger: kein Überstand möglich


def passt_nicht(stuecke, z, v=None):
    """Packstücke, die nicht in den geschlossenen Ladungsträger z passen (C-2026-012 F1, Patrick 16.12.2026, E4:
    eine Gitterbox, ein Karton oder ein Aufsetzrahmen wird nie mit Teilen angeboten, die nicht hineinpassen):
    Länge über der max. Länge, Querschnitt größer als Breite bzw. nutzbare Höhe, oder schwerer als die Zuladung.
    Offene Paletten: [] (Überstand an der langen Seite regelt der Packkern). Ergebnis: [Packstück-dict]."""
    if (z or {}).get("art") not in GESCHLOSSEN:
        return []
    v = v or vorgaben({})
    innen = sorted((x for x in (_n(z.get("laenge")), _n(z.get("breite"))) if x), reverse=True)
    # kein Überstand: höchstens die Innenlänge, auch wenn max. Länge größer eingetragen ist (Codex-Befund PR 939)
    lmax = min((x for x in (_n(z.get("max_laenge")), innen[0] if innen else 0.0) if x), default=0.0)
    hoehe = stapelhoehe(z, v)
    last = nutzlast(z, v)
    out = []
    for s in stuecke:
        m = s.get("masse")
        laenge = m[0] if m else s.get("laenge_min")
        zu_lang = bool(laenge and lmax and laenge > lmax + EPS)
        zu_gross = False
        if m and len(innen) == 2:
            b, h = sorted(m[1:], reverse=True)
            zu_gross = not ((b <= innen[1] + EPS and h <= hoehe + EPS) or (h <= innen[1] + EPS and b <= hoehe + EPS))
        zu_schwer = bool(last is not None and s.get("gewicht") and s["gewicht"] > last + 1e-6)
        if zu_lang or zu_gross or zu_schwer:
            out.append(s)
    return out


def guenstigste(positionen, werte, lht_zeilen, std_id, lg_id, einst, preis, paket=None):
    """Jeden möglichen Standard-Ladungsträger durchrechnen (lange Teile weiter auf Langgut lg_id) und nach Fracht
    sortieren. preis([{lht_id, anzahl}]) -> € oder None (kein Tarif, Fehler). Mit paket (wie preis, für den
    Paketversand) zusätzlich jede Kartongröße allein (Patrick 29.10.2026): nur wenn alle Teile mit Maßen und Gewicht
    hineinpassen, ohne Langgut. Ergebnis: Liste dict(std_id, bezeichnung, lht, packliste, gesamt, hinweise, paket),
    günstigste zuerst; ohne Preis am Ende; bei gleichem Preis der eingestellte Standard, dann weniger Ladungsträger.
    Geschlossene Ladungsträger (Gitterbox, Karton, Aufsetzrahmen) nur, wenn alle Teile hineinpassen (passt_nicht);
    fällt dabei der Betriebsstandard weg, steht der Grund vorn in den Hinweisen jeder Variante."""
    out = []
    stuecke, v, std_weg = None, vorgaben(einst), None
    for z in kandidaten(lht_zeilen, lg_id):
        if z.get("art") in GESCHLOSSEN:       # C-2026-012 F1: nur, wenn jedes Teil hineinpasst (auch nicht mit Langgut)
            stuecke = stuecke if stuecke is not None else packstuecke(positionen, werte)
            zu = passt_nicht(stuecke, z, v)
            if zu:
                if z["lht_id"] == std_id:     # Betriebsstandard fällt weg: sagen, warum (Codex-Befund PR 939)
                    namen = ", ".join(f"Pos. {s['pos'] or '?'}" for s in zu[:3]) + (" …" if len(zu) > 3 else "")
                    std_weg = (f"Betriebsstandard {z.get('bezeichnung') or z['lht_id']}: {namen} passt nicht hinein "
                               "(Länge, Querschnitt oder Gewicht), andere Ladung gewählt")
                continue
        e = packen(positionen, werte, lht_zeilen, z["lht_id"], lg_id, einst)
        lht = lht_liste(e)
        out.append(dict(std_id=z["lht_id"], bezeichnung=z.get("bezeichnung") or z["lht_id"], lht=lht, packliste=e,
                        gesamt=preis(lht) if lht else None, hinweise=e["hinweise"], paket=False))
    if std_weg:
        for x in out:
            x["hinweise"] = [std_weg] + list(x["hinweise"])
    if paket:
        out += karton_varianten(positionen, werte, lht_zeilen, einst, paket)
    out.sort(key=lambda x: (x["gesamt"] is None, round(x["gesamt"] or 0, 2), x["std_id"] != std_id,
                            sum(t["anzahl"] for t in x["lht"]), x["std_id"]))
    return out


def standard_zuerst(liste, std_id):
    """Betriebsstandard vor der günstigsten Ladung (D-3, Patrick 05.12.2026, C-2026-004 P1). liste: Varianten wie
    guenstigste bzw. fracht_angebot._varianten (günstigste zuerst; dict mit std_id, gesamt, paket, optional haupt und
    zu_viele). Gibt es eine Palettenvariante mit dem eingestellten Standard-Ladungsträger (lange Teile auf Langgut),
    kommt sie nach vorn; Paket oder Palette entscheidet weiter der Preis (F1, Patrick 17.11.2026). Ohne Standard,
    ohne Preis oder wenn der Standard nicht tragen kann: Reihenfolge unverändert.
    Ergebnis: (Liste mit der gewählten Variante zuerst, günstigere Variante oder None)."""
    mit = [x for x in liste if x.get("gesamt") is not None and not x.get("zu_viele")]
    std = [x for x in mit if not x.get("paket") and std_id and x.get("std_id") == std_id]
    if not std:
        return list(liste), None
    wahl = next((x for x in std if x.get("haupt", True)), std[0])
    paket = next((x for x in mit if x.get("paket")), None)
    if paket is not None and round(paket["gesamt"], 2) < round(wahl["gesamt"], 2):
        wahl = paket
    billiger = mit[0] if mit[0] is not wahl and round(mit[0]["gesamt"], 2) < round(wahl["gesamt"], 2) else None
    return [wahl] + [x for x in liste if x is not wahl], billiger


def guenstiger_text(billiger, euro):
    """Hinweis zur günstigeren, nicht gewählten Variante (D-3): z. B. 'Betriebsstandard gewählt; 1 × EUR wäre
    155,00 € (günstiger)'. euro: Formatierer (fracht.euro)."""
    if not billiger:
        return ""
    lht = ", ".join(f"{t['anzahl']} × {t['lht_id']}" for t in billiger.get("lht") or ())
    return (f"Betriebsstandard gewählt; {'Paket ' if billiger.get('paket') else ''}{lht or billiger.get('std_id')} "
            f"wäre {euro(billiger['gesamt'])} (günstiger)")


def karton_varianten(positionen, werte, lht_zeilen, einst, preis):
    """Paketversand: jede Kartongröße allein, nur wenn alle Teile mit Maßen und Gewicht hineinpassen (ohne Langgut).
    preis([{lht_id, anzahl}]) -> € oder None. Ergebnis: Liste wie guenstigste (paket=True), unsortiert."""
    out = []
    for z in kartons(lht_zeilen):
        e = packen(positionen, werte, lht_zeilen, z["lht_id"], None, einst)
        lht = lht_liste(e)
        if not lht or any(t in h for h in e["hinweise"] for t in PAKET_NICHT):
            continue
        out.append(dict(std_id=z["lht_id"], bezeichnung=z.get("bezeichnung") or z["lht_id"], lht=lht, packliste=e,
                        gesamt=preis(lht), hinweise=e["hinweise"], paket=True))
    return out


def guenstigster_karton(positionen, werte, lht_zeilen, einst, preis):
    """Günstigste Kartongröße für den Paketversand (Fracht im Angebot und je Staffelmenge, Patrick 17.11.2026):
    dict wie karton_varianten oder None (kein Karton passt oder keiner hat einen Preis). Bei gleichem Preis weniger
    Kartons, dann die Kennung."""
    mit = [x for x in karton_varianten(positionen, werte, lht_zeilen, einst, preis) if x["gesamt"] is not None]
    mit.sort(key=lambda x: (round(x["gesamt"], 2), sum(t["anzahl"] for t in x["lht"]), x["std_id"]))
    return mit[0] if mit else None


def kurz(e):
    """z. B. '3 Paletten (2 × EUR, 1 × LG)', '2 Kartons (2 × K-M)'."""
    n = e["anzahl"]
    if not n:
        return "keine Paletten berechnet"
    teile = ", ".join(f"{x} × {k}" for k, x in e["je_lht"].items())
    if e["paletten"] and all(p.get("art") == KARTON for p in e["paletten"]):
        return f"{n} Karton{'s' if n != 1 else ''} ({teile})"
    return f"{n} Palette{'n' if n != 1 else ''} ({teile})"
