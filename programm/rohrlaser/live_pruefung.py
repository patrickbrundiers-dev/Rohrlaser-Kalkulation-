"""S3 Live-Prüfung beim Ziehen (Plan „Jede Kontur bearbeitbar“ Stufe 2, Patrick 16.12.2026, Entscheidung E4).

Während eine Kontur im Editor gezogen wird (verschoben oder ein Maß geändert), laufen die Fertigungsregeln aus dfm.py
mit, die von ihrer Lage abhängen: Steg zu schmal, Kontur zu nah am Ende bzw. an der freien Profilkante (Rohr) oder an
der Blechkante (Blech), Konturen überlappen. Verletzt: die Kontur wird rot umrandet und der kritische Abstand steht
als Maß im Bild („Steg 2,1 mm < 4,5 mm“). Beim Verschieben fängt die Kontur am Mindestabstand (E4: warnen und
fangen); mit Alt geht es trotzdem darunter, die Warnung bleibt stehen.

Geometrie und Grenzen genau wie dfm.py (gleiche Linienzüge skizze.umriss_kontur bzw. blech3d.konturzuege, gleiche
Grenzwerte Regel × Wand bzw. Blechdicke aus der Tabelle Prüfregeln): was hier rot wird, meldet die Prüfung nach dem
Loslassen auch. Nur Anzeige und Fangen, gerechnet wird nichts anderes.

Tempo: die übrigen Konturen werden beim Druck einmal vorbereitet (Linienzug, Hüllrechteck); je Mausbewegung zählt
nur die gezogene gegen die Nachbarn, deren Hüllrechteck näher als die Grenze liegt.
"""
import math
import sys

from . import dfm

FANG_ZUGABE = 0.05      # mm: beim Fangen so weit über die Grenze, dass die auf 0,1 mm gerundete Lage nicht darunter fällt


def regeln_aktuell():
    """Aktive Prüfregeln {Regel: (Grenzwert, Stufe)} aus der Datenbank des Benutzers (wie die Messung im 3D), sonst
    die Vorgaben."""
    try:
        # ohne Import: live_pruefung bleibt Qt-frei; die 3D-Ansicht hält die Datenbank, wenn sie geladen ist
        db = getattr(sys.modules.get(f"{__package__}.ansicht3d"), "_speicher", None)
        return dfm.regeln(db.zeilen("pruefregeln")) if db is not None else dfm.regeln()
    except Exception:       # noqa: BLE001 – Prüfregeln sind Zusatz: Vorgaben
        return dfm.regeln()


def _zahl(x):
    return f"{x:.1f}".replace(".", ",")


def _huelle(pts):
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _naechster(p, a, b):
    ax, ay = b[0] - a[0], b[1] - a[1]
    lg = ax * ax + ay * ay
    t = 0.0 if lg < 1e-18 else max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / lg))
    return (a[0] + t * ax, a[1] + t * ay)


def paar(a, b):
    """(Abstand, Punkt auf a, Punkt auf b) zweier geschlossener Linienzüge; Abstand 0 (wie dfm.abstand), wenn sie
    sich schneiden oder einer im anderen liegt – dann sind die Punkte die Mitten."""
    if dfm.abstand(a, b) <= 0.0:
        ma = (sum(p[0] for p in a) / len(a), sum(p[1] for p in a) / len(a))
        mb = (sum(p[0] for p in b) / len(b), sum(p[1] for p in b) / len(b))
        return 0.0, ma, mb
    return naechste(a, b)


def naechste(a, b):
    """(Abstand, Punkt auf a, Punkt auf b): kleinster Abstand der Ränder zweier Linienzüge (geschlossen), ohne die
    Frage, ob einer im anderen liegt (Kontur gegen die Außenkontur des Blechs)."""
    best = (math.inf, None, None)
    for pts, andere, umgekehrt in ((a, b, False), (b, a, True)):
        for p in pts:
            for i in range(len(andere)):
                q = _naechster(p, andere[i - 1], andere[i])
                d = math.dist(p, q)
                if d < best[0]:
                    best = (d, q, p) if umgekehrt else (d, p, q)
    return best


def _verletzung(regel, ist, soll, a, b, name, schieben=None, linie=None):
    """dict(regel, ist, soll, a (Punkt der gezogenen Kontur), b (Gegenpunkt), text, schieben (Richtung zum Fangen),
    linie (Linienzug der gezogenen Kontur, rot umrandet))."""
    text = f"{name} überlappt" if ist <= 0 and regel == dfm.UEBERLAPP else f"{name} {_zahl(max(ist, 0.0))} mm < " \
        f"{_zahl(soll)} mm"
    return dict(regel=regel, ist=ist, soll=soll, a=a, b=b, text=text, schieben=schieben, linie=linie)


class _Kern:
    """Gemeinsamer Teil Rohr/Blech: Stege und Überlappung gegen die vorbereiteten übrigen Konturen."""

    def __init__(self, andere, g_steg, ueberlapp):
        self.andere = [(pts, _huelle(pts), offen) for pts, offen in andere if len(pts) >= 2]
        self.g_steg, self.ueberlapp = g_steg, ueberlapp

    def _stege(self, eigene, offen_eigen):
        out = []
        g = self.g_steg or 0.0
        for pts in eigene:
            h = _huelle(pts)
            for q, hq, offen in self.andere:
                if max(h[0] - hq[2], hq[0] - h[2], h[1] - hq[3], hq[1] - h[3]) >= max(g, 1e-6):
                    continue
                d, a, b = paar(pts, q)
                if d <= 0.0:
                    if self.ueberlapp and not offen and not offen_eigen:
                        out.append(_verletzung(dfm.UEBERLAPP, 0.0, g, a, b, "Kontur",
                                               (a[0] - b[0], a[1] - b[1]), pts))
                    elif g:
                        out.append(_verletzung(dfm.STEG, 0.0, g, a, b, "Steg", (a[0] - b[0], a[1] - b[1]), pts))
                elif g and d < g - 1e-9:
                    out.append(_verletzung(dfm.STEG, d, g, a, b, "Steg", (a[0] - b[0], a[1] - b[1]), pts))
        return out

    def pruefen(self, kontur):
        """Verletzungen der gezogenen Kontur (Eingabezeile kontur), kleinster Abstand je Regel zuerst."""
        return sorted(self._alle(kontur), key=lambda v: (v["ist"] - v["soll"]))

    def _alle(self, kontur):
        raise NotImplementedError

    def fangen(self, kontur, achsen=("x", "s")):
        """Kontur so weit verschoben (nur in den Achsen achsen), dass Steg und Rand die Grenze halten; höchstens vier
        Schritte, danach bleibt die Warnung. Ergebnis: neue Eingabezeile (Kopie) oder die alte, wenn nichts zu tun
        ist bzw. nichts hilft."""
        k = dict(kontur)
        for _ in range(4):
            v = [x for x in self._alle(k) if x.get("schieben") is not None]
            if not v:
                return k
            x = min(v, key=lambda w: w["ist"] - w["soll"])
            rx, ry = x["schieben"]
            lg = math.hypot(rx, ry)
            if lg < 1e-12:
                return k
            weg = x["soll"] - x["ist"] + FANG_ZUGABE
            dx, ds = rx / lg * weg, ry / lg * weg
            neu = self._schieben(k, dx if "x" in achsen else 0.0, ds if "s" in achsen else 0.0)
            if neu is None or neu == k:
                return k
            k = neu
        return k


class Rohr(_Kern):
    """Live-Prüfung am Rohr bzw. Profil in der Abwicklung (x längs, s am Umfang wie dfm). qs = skizze.Querschnitt,
    eingaben = Eingaben des Schneidweg-Rechners, zeile = gezogene Konturzeile."""

    def __init__(self, qs, eingaben, laenge, wand, zeile, regeln=None):
        from . import schneidweg as sw, skizze as sk
        r = regeln if regeln is not None else regeln_aktuell()
        self.qs, self.eingaben, self.L, self.zeile = qs, eingaben, float(laenge or 0), zeile
        w = float(wand or 0)
        self.g_rand = r[dfm.RAND][0] * w if dfm.RAND in r and w else None
        konturen = list((eingaben or {}).get("konturen") or ())
        andere = []
        for i, z in enumerate(konturen):
            if i == zeile or z.get("art") in sw.GRAVUREN:
                continue
            for pts in self._linien(z):
                andere.append((pts, z.get("art") in (sw.SCHLITZ, sw.AUSKLINKUNG)))
        super().__init__(andere, r[dfm.STEG][0] * w if dfm.STEG in r and w else None, dfm.UEBERLAPP in r)
        self.enden = dfm._endlinien(qs, eingaben)
        self.kanten = dfm._profilkanten(qs, qs.form)
        self._sk, self._sw = sk, sw
        # S6 Teil 2: Biegerohr – Regel „Kontur in der Biegezone“ (wie dfm._biegerohr, Grenzwert × Wand Abstand)
        from . import biegerohr as bg
        br = bg.lesen(eingaben or {})
        self.biegungen = bg.biegungen(br) if br and dfm.BIEGEZONE in r else []
        self.g_biege = (r[dfm.BIEGEZONE][0] or 0.0) * w if self.biegungen else None

    def _linien(self, z):
        from . import skizze as sk
        out = []
        for d in sk.lagen([z], self.L):
            if d.get("verteilt"):
                continue
            pts = sk.umriss_kontur(d["eingabe"])
            if pts:
                out.append([(d["x"] + dx, sk.s_lage(self.qs, d["eingabe"], dq)) for dx, dq in pts])
        return out

    def _alle(self, kontur):
        sw = self._sw
        if kontur.get("art") in sw.GRAVUREN:
            return []
        eigene = self._linien(kontur)
        offen = kontur.get("art") in (sw.SCHLITZ, sw.AUSKLINKUNG)
        out = self._stege(eigene, offen)
        if self.g_rand and not offen:
            for pts in eigene:
                out += self._rand(pts)
        if self.biegungen:
            for pts in eigene:
                out += self._biegezone(pts)
        return out

    def _biegezone(self, pts):
        """S6 Teil 2: Kontur in einer Biegezone bzw. näher als der Grenzwert daran (dfm.BIEGEZONE); geschoben wird
        längs zur näheren Seite der Zone."""
        g = self.g_biege or 0.0
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        s_m = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
        out = []
        for b in self.biegungen:
            za, zb = b["x0"] - g, b["x1"] + g
            if not (x1 > za + 1e-6 and x0 < zb - 1e-6):
                continue
            links, rechts = x1 - za, zb - x0
            if links <= rechts:
                weg, richtung, a, gegen = links, (-1.0, 0.0), (x1, s_m), (b["x0"], s_m)
            else:
                weg, richtung, a, gegen = rechts, (1.0, 0.0), (x0, s_m), (b["x1"], s_m)
            v = _verletzung(dfm.BIEGEZONE, g - weg, g, a, gegen, "Abstand zur Biegezone", richtung, pts)
            if x1 > b["x0"] + 1e-6 and x0 < b["x1"] - 1e-6:
                v["text"] = f"Kontur in der Biegezone (Biegung {b['nr']})"
            out.append(v)
        return out

    def _rand(self, pts):
        """Abstand zur Schnittlinie der Enden (wie dfm._rest_zum_ende, mit den Punkten) und zur freien Profilkante."""
        sk, g, qs, L = self._sk, self.g_rand, self.qs, self.L
        U = qs.umfang
        la, lb = self.enden
        offen = sk._offen(qs)
        best_a = best_b = None
        for x, s in (sk._dicht(pts, dfm.RAND_SCHRITT) if len(pts) > 1 else pts):
            s_ = (min(max(s, 0.0), U) if offen else s % U) if U else s
            ea = dfm._linie_bei(la, s_) if la is not None else 0.0
            eb = L - (dfm._linie_bei(lb, s_) if lb is not None else 0.0)
            if best_a is None or x - ea < best_a[0]:
                best_a = (x - ea, (x, s), (ea, s))
            if best_b is None or eb - x < best_b[0]:
                best_b = (eb - x, (x, s), (eb, s))
        out = []
        for best, name, richtung in ((best_a, "Abstand zu Ende A", (1.0, 0.0)), (best_b, "Abstand zu Ende B",
                                                                                 (-1.0, 0.0))):
            if best is not None and best[0] < g - 1e-9:
                out.append(_verletzung(dfm.RAND, best[0], g, best[1], best[2], name, richtung, pts))
        if self.kanten:
            s_mitte = (min(s for _, s in pts) + max(s for _, s in pts)) / 2
            for a, b, ka, kb in self.kanten:
                if not a - 1e-9 <= s_mitte <= b + 1e-9:
                    continue
                if ka is not None:
                    p = min(pts, key=lambda q: q[1])
                    if p[1] - ka < g - 1e-9:
                        out.append(_verletzung(dfm.RAND, p[1] - ka, g, p, (p[0], ka), "Abstand zur Profilkante",
                                               (0.0, 1.0), pts))
                if kb is not None:
                    p = max(pts, key=lambda q: q[1])
                    if kb - p[1] < g - 1e-9:
                        out.append(_verletzung(dfm.RAND, kb - p[1], g, p, (p[0], kb), "Abstand zur Profilkante",
                                               (0.0, -1.0), pts))
                break
        return out

    def _schieben(self, k, dx, ds):
        """Kontur um dx längs und ds am Umfang (nur Flächenprofile: q auf derselben Fläche) verschoben, None ohne
        Wirkung."""
        neu = dict(k)
        if dx and k.get("x") is not None:
            neu["x"] = round(max(0.0, float(k["x"]) + dx + math.copysign(0.049, dx)), 1)
        if ds and not self.qs.r and self.qs.flaechen:
            f = self.qs.flaeche(k.get("seite"))
            if f is not None:
                q = float(k.get("q") or 0.0) + ds + math.copysign(0.049, ds)
                neu["q"] = round(max(-f.breite / 2, min(f.breite / 2, q)), 1) or None
        return neu


class Blech(_Kern):
    """Live-Prüfung im Zuschnitt des Blechs (x, y wie die Skizze ab 0, 0; Linienzüge wie dfm.blech): Stege und
    Abstand zur Außenkontur (Blechkante), Grenze Regel × Blechdicke."""

    def __init__(self, eingaben, zuschnitt, zeile, regeln=None):
        from . import schneidweg as sw
        r = regeln if regeln is not None else regeln_aktuell()
        self.e, self.zs, self.zeile = eingaben, zuschnitt, zeile
        w = float((eingaben or {}).get("dicke") or 0)
        self.g_rand = r[dfm.RAND][0] * w if dfm.RAND in r and w else None
        punkte = (zuschnitt or {}).get("punkte")
        self.minx = min((float(x) for x, _ in punkte), default=0.0) if punkte else 0.0
        self.miny = min((float(y) for _, y in punkte), default=0.0) if punkte else 0.0
        if not zuschnitt:
            self.aussen = []
        elif punkte:
            self.aussen = [(float(x) - self.minx, float(y) - self.miny) for x, y in punkte]
        else:
            lg, br = zuschnitt["laenge"], zuschnitt["breite"]
            self.aussen = [(0.0, 0.0), (lg, 0.0), (lg, br), (0.0, br)]
        self._sw = sw
        andere = [(pts, False) for i, z in enumerate((eingaben or {}).get("konturen") or ()) if i != zeile
                  for pts in self._linien(z)]
        super().__init__(andere, r[dfm.STEG][0] * w if dfm.STEG in r and w else None, dfm.UEBERLAPP in r)

    def _linien(self, z):
        from . import skizze as sk
        if z.get("x") is None or z.get("y") is None or z.get("art") in self._sw.GRAVUREN:
            return []
        pts = sk.umriss_kontur(z)
        if not pts:
            return []
        cx, cy = self._sw._z(z["x"]) - self.minx, self._sw._z(z["y"]) - self.miny
        return [[(cx + dx, cy + dq) for dx, dq in pts]]

    def _alle(self, kontur):
        eigene = self._linien(kontur)
        out = self._stege(eigene, False)
        if self.g_rand and len(self.aussen) >= 3:
            for pts in eigene:
                drin = all(dfm._innen(p, self.aussen) for p in pts)
                d, a, b = naechste(pts, self.aussen)
                if not drin:
                    d = 0.0
                if d < self.g_rand - 1e-9:
                    out.append(_verletzung(dfm.RAND, d, self.g_rand, a, b, "Abstand zur Blechkante",
                                           (a[0] - b[0], a[1] - b[1]) if drin else None, pts))
        return out

    def _schieben(self, k, dx, ds):
        if k.get("x") is None or k.get("y") is None:
            return None
        neu = dict(k)
        neu["x"] = round(float(k["x"]) + dx + (math.copysign(0.049, dx) if dx else 0.0), 1)
        neu["y"] = round(float(k["y"]) + ds + (math.copysign(0.049, ds) if ds else 0.0), 1)
        return neu


def kurztext(verletzungen):
    """Eine Zeile für den Text am Mauszeiger: die engste Verletzung, weitere als Anzahl."""
    if not verletzungen:
        return ""
    t = verletzungen[0]["text"]
    return t + (f" (+{len(verletzungen) - 1})" if len(verletzungen) > 1 else "")
