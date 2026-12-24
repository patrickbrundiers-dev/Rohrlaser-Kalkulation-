"""Am 3D-Modell bearbeiten (Plan 3D-Editor 3E-3, wie in ArTube/AlmaCAM): Werkzeug der 3D-Ansicht im Teile-Editor.

- C1 Griffe: die gewählte Kontur bekommt einen Pfeil längs (verschieben entlang des Rohrs) und einen quer (um den
  Umfang bzw. auf die Nachbarfläche); beim Ziehen steht das Maß am Mauszeiger, das Modell zieht live mit.
- C2 Fangen: Raster (Vorgabe 5 mm bzw. 15° am Rundrohr), Teilmitte und Flächenmitte; Alt beim Ziehen = frei.
- G1 Schnittebenen: an Ende A/B eine halb durchsichtige Ebene; der Griff an der Ebene stellt den Gehrungswinkel
  (fängt 1°-Schritte und die Vielfachen von 15°), der Winkel steht daneben.
- B4 Maße am Modell: Lage der gewählten Kontur ab Ende A, bis Ende B und zur Nachbarkontur auf derselben Seite;
  Doppelklick auf ein Maß öffnet ein Eingabefeld an Ort und Stelle (Rechnungen wie L/2 gehen).
- B6 Pfeiltasten: links/rechts verschieben längs, hoch/runter quer um einen Rasterschritt (Umschalt = ×10); bei
  einem gewählten Ende ändern hoch/runter den Gehrungswinkel um 1° (Umschalt 10°).
- C4 Kontextmenü (Rechtsklick ohne Ziehen in der 3D-Ansicht und im Merkmalsbaum): Duplizieren, Spiegeln zur
  Teilmitte, auf die Gegenseite, auf STEP-Wert zurück, Entfernen, Messen von hier, Enden gerade/45°, Darstellung.

Gerechnet wird nichts Neues: Lage und Seite gehen wie beim Ziehen in der Skizze an SchneidwegDialog._verschoben,
der Winkel an das Feld des Endes. Während des Ziehens schweigt der Rahmen (kein Rückgängig-Schritt je Mausbewegung);
beim Loslassen entsteht genau ein Schritt. Geometrie wie rohr3d (Rohrachse = Z ab Ende A, X = −u, Y = v).
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QAction, QActionGroup, QBrush, QColor, QFont, QPen, QPolygonF
from PySide6.QtWidgets import QMenu

from . import design
from . import durchdringung as dd, griff_kern as gk, rechnen, schneidweg as sw, skizze as sk, stil
from . import ende_kern as ec, punkt_kern as pkern
from .ansicht3d import DARSTELLUNGEN
from .rechenfeld import RechenFeld

RASTER, RASTER_WINKEL = 5.0, 15.0   # Vorgaben Fangen (Einstellungen editor_raster / editor_raster_winkel)
GRIFF_PX, FANG_PX = 44, 9           # Pfeillänge und Fangabstand der Griffe [Bildpunkte]
MASS_PX = 16                        # Maßlinie so weit über der Oberfläche [Bildpunkte]
LAENGS, QUER, EBENE = "#1565C0", "#00838F", design.ORANGE
EBENE_FARBE = {"a": QColor(242, 142, 43, 55), "b": QColor(176, 122, 161, 55)}     # wie Anfangs-/Endschnitt
MASS = stil.farbe_fest(design.TEXT)
ROT_LIVE = stil.farbe_fest(design.ROT)  # S3: verletzte Fertigungsregel beim Ziehen
# Gehrungswinkel beim Ziehen der Schnittebene: 1°-Schritte, Vielfache von 15° fangen auf ±2° (seit P3 in ende_kern)
winkel_fangen = ec.winkel_fangen
GEGENSEITE = {"oben": "unten", "unten": "oben", "vorne": "hinten", "hinten": "vorne"}


def _xyz(x, u, v):
    return (-u, v, x)


def fangen(wert, raster, marken=(), an=True):
    """Wert auf das Raster setzen; Marken (Teilmitte, Flächenmitte) gewinnen, wenn sie näher liegen als der
    Rasterpunkt und höchstens einen halben Rasterschritt entfernt sind."""
    if not an or not raster or raster <= 0:
        return round(wert, 1)
    beste = round(wert / raster) * raster
    for m in marken:
        if abs(wert - m) <= raster / 2 and abs(wert - m) < abs(wert - beste):
            beste = m
    return round(beste, 3)


def mitte_uv(qs, e):
    """Mitte einer Kontur im Querschnitt: Punkt (u, v), Normale (nu, nv) und Richtung quer (tu, tv), in die die
    Stelle s der Abwicklung wächst (Rundrohr: der Winkel)."""
    if qs.r:
        phi = math.radians(sk.winkel_aus_text(e.get("seite")) or 0.0)
        s, c = math.sin(phi), math.cos(phi)
        return (qs.r * s, qs.r * c), (s, c), (c, -s)
    if not qs.flaechen:
        return (0.0, qs.H / 2), (0.0, 1.0), (1.0, 0.0)
    s = sk.s_lage(qs, e) % qs.umfang
    pt, n = qs.s_zu_uv(s)
    f = qs.flaeche(e.get("seite")) if not e.get("umriss") else None
    if f is not None:
        return pt, f.n, f.dir
    t = (n[1], -n[0])
    nach = qs.s_zu_uv(min(s + 0.5, qs.umfang))[0]
    if (nach[0] - pt[0]) * t[0] + (nach[1] - pt[1]) * t[1] < 0:
        t = (-t[0], -t[1])
    return pt, n, t


def quer_neu(qs, e, delta, raster, an=True):
    """Neue Seite/Versatz einer Kontur nach delta [mm] quer (Rundrohr: am Umfang). Ergebnis wie
    Skizze.neue_lage: {seite, q} für SchneidwegDialog._verschoben."""
    if qs.r:
        w0 = sk.winkel_aus_text(e.get("seite")) or 0.0
        w = math.degrees(math.radians(w0) + delta / qs.r)
        w = fangen(w, raster, an=an) % 360
        return dict(seite=None if not w else round(w, 1), q=None)
    if not qs.flaechen:
        return {}
    s = sk.s_lage(qs, e) + delta
    seite, q = sk.s_zu_seite(qs, s % qs.umfang)
    f = qs.flaeche(seite)
    if f is not None:
        q = max(-f.breite / 2, min(f.breite / 2, fangen(q, raster, (0.0,), an)))
    erste = qs.seiten()[0] if qs.seiten() else None
    return dict(seite=None if seite == erste else seite, q=q or None)


x_neu = gk.x_neu                    # Lage der ersten Kontur einer Zeile (ohne Qt in griff_kern)


def gespiegelt(e, lagen_zeile, L):
    """Spiegeln zur Teilmitte: neue Lage der ersten Kontur (die letzte des Musters wandert nach vorn); eine
    gleichmäßig verteilte Reihe wird zum Muster mit ihrem Abstand."""
    xs = sorted(d["x"] for d in lagen_zeile or ())
    if not xs:
        return {}
    neu = dict(x=round(max(0.0, L - xs[-1]), 3))
    if len(xs) > 1 and not sw._z(e.get("abstand")):
        neu["abstand"] = round(xs[1] - xs[0], 3)
    return neu


def gegenseite(qs, e):
    """Auf die gegenüberliegende Seite (Rundrohr +180°; Kasten oben↔unten, vorne↔hinten, Versatz bleibt – die
    Gegenseite läuft andersherum, so liegt die Kontur genau gegenüber)."""
    if qs.r:
        w = ((sk.winkel_aus_text(e.get("seite")) or 0.0) + 180) % 360
        return dict(seite=None if not w else w, q=None)
    seite = e.get("seite") or (qs.seiten()[0] if qs.seiten() else None)
    neu = GEGENSEITE.get(seite)
    if neu is None and len(qs.flaechen) == 4:
        namen = [f.name for f in qs.flaechen]
        neu = namen[(namen.index(seite) + 2) % 4] if seite in namen else None
    if neu is None:
        return {}
    erste = qs.seiten()[0] if qs.seiten() else None
    return dict(seite=None if neu == erste else neu, q=e.get("q"))


def umkehrbar(d, s):
    """Gehrung an Ende s auf die Gegenseite kippen möglich (Rund-, Quadrat-, Rechteckrohr: „längste Seite“ wählbar)."""
    ri = getattr(d, "richtung", {}).get(s)
    return ri is not None and ri.isEnabled() and not sw._z(d.sattel[s].value()) and not d.gegen.get(s) and \
        d.achse[s].currentText() != sw.ACHSE_ZWEI


def richtung_jetzt(d, s):
    """Seite, an der das Teil an Ende s am längsten ist (0 = oben, 90 = rechts …), auch bei „automatisch“."""
    return sk._richtung(d.qs, d.eingaben().get(s) or {})


def richtung_setzen(d, s, grad):
    """Längste Seite eines Endes setzen (None = automatisch). Bei 0/90/180/270° passt „gekippt über“ dazu, damit
    Schnittlänge und Optimierung dieselbe Kippachse sehen wie das 3D (Rechteckrohr: Höhe = Maß a)."""
    d._richtung_setzen(s, grad)
    d._achse_zur_richtung(s)
    d.rechnen()


def gehrung_setzen(d, s, w, r_wert=None, r_start=None):
    """Gehrung mit Vorzeichen: w ≥ 0 = Winkel mit der längsten Seite r_wert (wie vorher, None = automatisch),
    w < 0 = auf die Gegenseite gekippt (längste Seite r_start + 180°). Patrick 16.11.2026: „Gehrungen gehen nur in
    1 Richtung“ – über 0° hinaus ziehen bzw. Pfeil runter kippt die Gehrung jetzt auf die andere Seite."""
    w = max(-79.9, min(79.9, w))
    if w < 0 and not umkehrbar(d, s):
        w = 0.0
    r_neu = r_wert if w >= 0 else (float(r_start) + 180.0) % 360
    if r_neu != d._richtung_wert(s):
        d.winkel[s].blockSignals(True)
        d.winkel[s].setValue(abs(w))
        d.winkel[s].blockSignals(False)
        richtung_setzen(d, s, r_neu)
    else:
        d.winkel[s].setValue(abs(w))


def gehrung_umdrehen(d, s):
    """Gehrung auf die Gegenseite kippen (gleicher Winkel, die andere Seite wird die längste)."""
    richtung_setzen(d, s, (richtung_jetzt(d, s) + 180.0) % 360)


EBENE_FORMEN = (None, "", "gerade", "Gehrung", "Schrägschnitt zweiachsig")


def ende_eben(e):
    """Schnittebene zeigen? Nur bei geradem Ende und Gehrung (auch zweiachsig). Ein Sonderanschnitt (komplexes Ende
    aus der STEP mit Umriss, Ausklinkung auf Rundrohr, Gegenrohr) ist keine Ebene: dort zeigt der Editor keine
    Schnittebene (Patrick 16.11.2026)."""
    e = e or {}
    if dd.gegen_lesen(e) or sw._z(e.get("sattel")):
        return False
    if e.get("form") not in EBENE_FORMEN:
        return False
    if e.get("kontur"):                 # Endkontur (V, U, S, Bogen, Stufen …): keine Ebene
        return False
    return not (e.get("umriss") and not sw._z(e.get("winkel")))


def ebene_griff(qs, e):
    """Schnittebene eines Endes: (Punkt (u, v) des Griffs, Abstand des Griffs zur Spitze quer [mm]) – der Griff sitzt
    gegenüber der längsten Seite, dort liegt die Schnittkante 2·ext·tan(w) hinter der Spitze. None: Sattel bzw.
    Schrägschnitt zweiachsig (Ebene ohne Griff)."""
    e = e or {}
    if dd.gegen_lesen(e) or e.get("achse") == sw.ACHSE_ZWEI:
        return None
    th = math.radians(sk._richtung(qs, e))
    ext = qs.ausdehnung(math.degrees(th))
    return (-math.sin(th) * ext, -math.cos(th) * ext), 2 * ext


def nasen_plus(e):
    """Nasen einer Steckverbindung am Ende e: um ihre Länge liegt der Schnitt weiter innen (wie rohr3d.netz)."""
    from . import steckverbindung as stv
    n = stv.nasen(e)
    return sw._z(n.get("laenge_plus")) if n else 0.0


def ebene_ecken(qs, e, L, seite, rand=8.0):
    """4 Ecken (x, u, v) der Schnittebene eines Endes, etwas größer als der Querschnitt; mit Nasen am Ende um ihre
    Länge nach innen (dort liegt der Schnitt, die Nasen ragen bis zum Teilende)."""
    us = [p[0] for p in qs.umriss[0]] if qs.umriss else [-qs.B / 2, qs.B / 2]
    vs = [p[1] for p in qs.umriss[0]] if qs.umriss else [-qs.H / 2, qs.H / 2]
    u0, u1, v0, v1 = min(us) - rand, max(us) + rand, min(vs) - rand, max(vs) + rand
    out = []
    for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1)):
        z = (sk.schnitt_x(qs, e, u, v) if not dd.gegen_lesen(e) else 0.0) + nasen_plus(e)
        out.append((z if seite == "a" else L - z, u, v))
    return out


def _pfeil(p, a, b, farbe, breite=2.4):
    """Doppelpfeil a–b (Bildpunkte)."""
    p.setPen(QPen(farbe, breite, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(a, b)
    d = b - a
    lg = math.hypot(d.x(), d.y()) or 1.0
    ux, uy = d.x() / lg, d.y() / lg
    p.setBrush(QBrush(farbe))
    for spitze, s in ((b, 1), (a, -1)):
        hinten = QPointF(spitze.x() - s * ux * 10, spitze.y() - s * uy * 10)
        p.drawPolygon(QPolygonF([spitze, QPointF(hinten.x() - uy * 5, hinten.y() + ux * 5),
                                 QPointF(hinten.x() + uy * 5, hinten.y() - ux * 5)]))
    p.setBrush(Qt.NoBrush)


def _naeher_mitte(pos, griff, mitte):
    """Mauszeiger liegt näher an der Mitte der Kontur als am Griff (Bildpunkte)."""
    return (math.hypot(pos.x() - mitte.x(), pos.y() - mitte.y())
            < math.hypot(pos.x() - griff.x(), pos.y() - griff.y()))


def _abstand_strecke(pos, a, b):
    dx, dy = b.x() - a.x(), b.y() - a.y()
    lg = dx * dx + dy * dy
    t = 0.0 if lg < 1e-9 else max(0.0, min(1.0, ((pos.x() - a.x()) * dx + (pos.y() - a.y()) * dy) / lg))
    return math.hypot(a.x() + t * dx - pos.x(), a.y() + t * dy - pos.y())


class Werkzeug:
    """Werkzeug der 3D-Ansicht für den Teile-Editor Rohr (rahmen: teile_editor.EditorRahmen). Griffe und Maße nur
    am Modell aus den Eingaben (beim STEP-Modell stimmen die Lagen nur ungefähr)."""

    def __init__(self, rahmen):
        self.r, self.d = rahmen, rahmen.d
        self.a = rahmen.ansicht()
        self.rohr = rahmen.art == "rohr"         # Blech: nur Kontextmenü und Darstellung (Griffe kommen mit 3E-4)
        self.fangen_an, self.raster, self.raster_winkel = True, RASTER, RASTER_WINKEL
        self.ebenen, self.masse = True, True
        self._zug, self._griffe, self._mass_felder, self._feld = None, [], [], None
        self.live = ""                      # Maß beim Ziehen (am Mauszeiger, Tests)
        self.verletzt = []                  # S3: verletzte Regeln der gezogenen Kontur (live_pruefung)

    # ------------------------------------------------------------------ Geometrie
    def aktiv(self):
        # Biegerohr (S6): das Modell aus den Eingaben ist gebogen, die Griffe folgen über _welt der Mittellinie
        return self.rohr and self.a is not None and self.a.modell is not None and self.r._modell_aus_eingaben()

    def _welt(self, x, u, v):
        """Punkt (x längs, u, v) des geraden Rohrs in der 3D-Ansicht; beim Biegerohr auf dem gebogenen Rohr."""
        q = _xyz(x, u, v)
        br = getattr(self.d, "biegerohr", None)
        if not br or not (getattr(self.a, "netz", None) or {}).get("biegerohr"):
            return q
        from . import biegerohr
        merk = getattr(self, "_biegung", None)
        if merk is None or merk[0] is not br:
            try:
                merk = self._biegung = (br, biegerohr.Biegung(br))
            except (ValueError, KeyError, TypeError, ZeroDivisionError):
                merk = self._biegung = (br, None)
        return merk[1].punkt(q) if merk[1] else q

    def laenge(self):
        return self.r.teil_laenge()

    def zeile(self):
        return self.r._gewaehlte_zeile()

    def ende(self):
        art, _, s = (self.r.gewaehlt or "").partition(":")
        return s if art == "ende" and s in ("a", "b") else None

    def lagen(self, r=None):
        e = self.d.eingaben()
        alle = sk.lagen(e.get("konturen") or [], self.laenge(), getattr(self.d, "qs", None))
        return [x for x in alle if x["zeile"] == r] if r is not None else alle

    def kontur_geometrie(self, r):
        """Erste Kontur der Zeile r: (Lage-dict, Mitte (x, u, v), Normale, Richtung quer) oder None."""
        lg = self.lagen(r)
        if not lg:
            return None
        d0 = min(lg, key=lambda x: x["nr"])
        try:
            (u, v), n, t = mitte_uv(self.d.qs, d0["eingabe"])
        except (ValueError, TypeError, ZeroDivisionError, AttributeError):
            return None
        return d0, (d0["x"], u, v), n, t

    @staticmethod
    def _massstab(bild, p):
        """Bildpunkte je mm (Parallelprojektion: gleicher Maßstab in alle Richtungen)."""
        q = bild(p)
        summe = 0.0
        for k in range(3):
            v = list(p)
            v[k] += 1.0
            w = bild(tuple(v))
            summe += (w[0] - q[0]) ** 2 + (w[1] - q[1]) ** 2
        return math.sqrt(summe / 2) or 1.0

    # ------------------------------------------------------------------ Zeichnen
    def hinweis(self):
        if not self.aktiv():
            return None
        if self.zeile() is not None:
            return ("Pfeile ziehen verschiebt (Alt = ohne Fangen) · Pfeiltasten um den Rasterschritt (Umschalt ×10) · "
                    "Doppelklick aufs Maß ändert es · Rechtsklick Menü")
        if self.ende() is not None:
            return ("Griff an der Schnittebene stellt die Gehrung, Griffe an der Endkontur ihre Maße · Pfeiltaste "
                    "hoch/runter ±1° · Rechtsklick Menü")
        from . import ansicht3d, navigation3d        # Hinweis nach der Mausbelegung (Patrick 25.11.2026)
        return navigation3d.hinweis(navigation3d.werte_lesen(ansicht3d._speicher)) + " · Rechtsklick Menü"

    def zeichnen(self, p, bild):
        self._griffe, self._mass_felder = [], []
        if not self.aktiv():
            return
        p.setRenderHint(p.RenderHint.Antialiasing, True)
        if self.ebenen:
            self._ebenen_zeichnen(p, bild)
            self._enden_kontur_zeichnen(p, bild)
        r = self.zeile()
        if r is not None:
            self._kontur_zeichnen(p, bild, r)
        if self.verletzt and self._zug is not None:
            self._live_zeichnen(p, bild)
        if self.live and self._zug is not None:
            pos = self._zug.get("jetzt") or self._zug["start"]
            f = QFont(p.font())
            f.setBold(True)
            p.setFont(f)
            rect = QRectF(pos.x() + 14, pos.y() + 10, max(320, p.fontMetrics().horizontalAdvance(self.live) + 8), 20)
            p.fillRect(QRectF(rect.x() - 3, rect.y(), p.fontMetrics().horizontalAdvance(self.live) + 8, 20),
                       stil.farbe(design.WEISS, 220))
            p.setPen(ROT_LIVE if self.verletzt else MASS)
            p.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, self.live)

    def _live_punkt(self, bild, x, s):
        """Punkt (x, s) der Abwicklung knapp über der Außenhaut im Bild (S3: Maß der verletzten Regel)."""
        (u, v), n = self.d.qs.s_zu_uv(s % self.d.qs.umfang if self.d.qs.umfang and not sk._offen(self.d.qs) else s)
        return self._punkt(bild, x, u + n[0] * 0.6, v + n[1] * 0.6)

    def _live_zeichnen(self, p, bild):
        """S3: gezogene Kontur rot umrandet, kritischer Abstand als Maß (wie in der Abwicklung)."""
        gesehen = set()
        for v in self.verletzt:
            lin = v.get("linie")
            if lin and id(lin) not in gesehen:
                gesehen.add(id(lin))
                p.setPen(QPen(ROT_LIVE, 3.0))
                p.drawPolygon(QPolygonF([self._live_punkt(bild, x, s_) for x, s_ in lin]))
        fm = p.fontMetrics()
        for v in self.verletzt[:3]:
            pa, pb = self._live_punkt(bild, *v["a"]), self._live_punkt(bild, *v["b"])
            p.setPen(QPen(ROT_LIVE, 1.6, Qt.DashLine))
            p.drawLine(pa, pb)
            m = QPointF((pa.x() + pb.x()) / 2 + 8, (pa.y() + pb.y()) / 2 - 26)
            r = QRectF(m.x(), m.y(), fm.horizontalAdvance(v["text"]) + 10, 18)
            p.setPen(QPen(ROT_LIVE, 1.2))
            p.setBrush(QBrush(QColor(Qt.white)))
            p.drawRect(r)
            p.drawText(r, Qt.AlignCenter, v["text"])
            p.setBrush(Qt.NoBrush)

    def _punkt(self, bild, x, u, v):
        q = bild(self._welt(x, u, v))
        return QPointF(q[0], q[1])

    def _ebenen_zeichnen(self, p, bild):
        e = self.d.eingaben()
        L = self.laenge()
        qs = self.d.qs
        for s in ("a", "b"):
            ee = e.get(s) or {}
            if not ende_eben(ee):
                continue                # Sonderanschnitt: keine Schnittebene
            ecken = [self._punkt(bild, *c) for c in ebene_ecken(qs, ee, L, s)]
            gewaehlt = self.ende() == s
            farbe = QColor(EBENE_FARBE[s])
            if gewaehlt:
                farbe.setAlpha(90)
            p.setPen(QPen(QColor(farbe.red(), farbe.green(), farbe.blue(), 200), 1.2 if not gewaehlt else 2.0))
            p.setBrush(QBrush(farbe))
            p.drawPolygon(QPolygonF(ecken))
            p.setBrush(Qt.NoBrush)
            griff = ebene_griff(qs, ee)
            if griff is None:
                continue
            (u, v), _ = griff
            z = sk.schnitt_x(qs, ee, u, v) + nasen_plus(ee)
            pg = self._punkt(bild, z if s == "a" else L - z, u, v)
            p.setPen(QPen(stil.farbe(EBENE), 2.0))
            p.setBrush(QBrush(stil.farbe(design.WEISS)))
            p.drawEllipse(pg, 6, 6)
            p.setBrush(Qt.NoBrush)
            w = sw._z(ee.get("winkel"))
            p.setPen(stil.farbe(EBENE))
            p.drawText(QRectF(pg.x() + 9, pg.y() - 20, 120, 18), Qt.AlignLeft | Qt.AlignVCenter,
                       f"{rechnen.zahl(w, 1)}°" if w else "gerade")
            richtung = self._achsrichtung(bild, (z if s == "a" else L - z, u, v))
            self._griffe.append(dict(art="ende", seite=s, punkt=pg, richtung=richtung, w0=w, abstand=griff[1],
                                     rad=8.0))

    def _enden_kontur_zeichnen(self, p, bild):
        """P3: Griffe der Endkonturen (ende_kern) auf der Schnittkante, wie in der Abwicklung: Quadrat = Maß,
        Kreis = Punkt der Freiform. Sie stehen vorn in der Trefferliste."""
        e = self.d.eingaben()
        qs, L = self.d.qs, self.laenge()
        vorne = []
        for seite in ("a", "b"):
            ee = e.get(seite) or {}
            if ec.art(ee) not in ("kontur", "gegen", "zwei"):     # S2: auch Gegenrohr und zweiachsig
                continue
            try:
                liste = ec.griffe(qs, ee)
            except (ValueError, TypeError, ZeroDivisionError, KeyError):
                continue
            nasen = sk._nasen_abwicklung(qs, ee)
            plus = nasen[0] if nasen else 0.0

            def ort(s_, d_, seite=seite, plus=plus):
                (u, v), n = qs.s_zu_uv(s_ % qs.umfang)
                x = d_ + plus
                return self._punkt(bild, x if seite == "a" else L - x, u + n[0] * 0.4, v + n[1] * 0.4)
            for gr in liste:
                q = ort(gr["s"], gr["d"])
                p.setPen(QPen(stil.farbe(EBENE), 1.5) if gr["feld"] == "punkt" else QPen(QColor(Qt.white), 1.5))
                p.setBrush(QBrush(QColor(Qt.white) if gr["feld"] == "punkt" else stil.farbe(EBENE)))
                if gr["feld"] == "punkt":
                    p.drawEllipse(q, 4.0, 4.0)
                else:
                    p.drawRect(QRectF(q.x() - 4.5, q.y() - 4.5, 9, 9))
                p.setBrush(Qt.NoBrush)
                ed = ort(gr["s"], gr["d"] + 1.0) - q
                vorne.append(dict(art="ende_k", seite=seite, griff=gr, punkt=q, a=q, b=q, mitte=QPointF(-1e9, -1e9),
                                  es=ort(gr["s"] + 1.0, gr["d"]) - q, ed=ed, richtung=ed))
        self._griffe[:0] = vorne

    def ende_punkt_einfuegen(self, pos):
        """P3: Doppelklick zwischen zwei Punkten einer Freiform am Ende: Punkt in der Mitte (Form bleibt). -> True."""
        for seite in ("a", "b"):
            pk = sorted((g for g in self._griffe if g["art"] == "ende_k" and g["seite"] == seite
                         and g["griff"]["feld"] == "punkt"), key=lambda g: g["griff"]["s"])
            e_s = self.d.eingaben().get(seite) or {}
            paare = [(g0, g1, (g0["griff"]["s"] + g1["griff"]["s"]) / 2) for g0, g1 in zip(pk, pk[1:])]
            naht = ec.naht_paar(self.d.qs, e_s, [(g["griff"]["s"], g) for g in pk])
            if naht:                    # im 3D liegen letzter und erster Punkt über die Naht nebeneinander
                paare.append((naht[0][1], naht[1][1], naht[2]))
            for g0, g1, s_mitte in paare:
                if _abstand_strecke(pos, g0["punkt"], g1["punkt"]) <= FANG_PX:
                    k = ec.punkt_eingefuegt(self.d.qs, e_s, s_mitte)
                    if k:
                        self.d._ende_geaendert(seite, dict(kontur=k))
                        self.r.waehlen(f"ende:{seite}")
                        return True
        return False

    def ende_punkt_loeschen(self, g):
        """P3: Punkt der Freiform am Ende löschen (Menü im 3D). -> Fehlertext oder ""."""
        k = ec.punkt_geloescht(self.d.eingaben().get(g["seite"]) or {}, g["griff"]["i"])
        if k is None:
            return "Mindestens 2 Punkte bleiben."
        self.d._ende_geaendert(g["seite"], dict(kontur=k))
        return ""

    def _achsrichtung(self, bild, xuv):
        """Bildpunkte je mm entlang der Rohrachse an der Stelle (x, u, v)."""
        x, u, v = xuv
        a, b = bild(self._welt(x, u, v)), bild(self._welt(x + 1.0, u, v))
        return QPointF(b[0] - a[0], b[1] - a[1])

    def _kontur_zeichnen(self, p, bild, r):
        g = self.kontur_geometrie(r)
        if g is None:
            return
        d0, (x, u, v), n, t = g
        L = self.laenge()
        ab = 0.4
        mitte = self._welt(x, u + n[0] * ab, v + n[1] * ab)
        s = self._massstab(bild, mitte)
        lg = GRIFF_PX / s
        pm = bild(mitte)
        pm = QPointF(pm[0], pm[1])
        la, lb = (self._punkt(bild, x - lg, u + n[0] * ab, v + n[1] * ab),
                  self._punkt(bild, x + lg, u + n[0] * ab, v + n[1] * ab))
        qa, qb = (self._punkt(bild, x, u + n[0] * ab - t[0] * lg, v + n[1] * ab - t[1] * lg),
                  self._punkt(bild, x, u + n[0] * ab + t[0] * lg, v + n[1] * ab + t[1] * lg))
        if self.masse:
            self._masse_zeichnen(p, bild, d0, (x, u, v), n, s, L)
        _pfeil(p, la, lb, stil.farbe(LAENGS))
        if math.hypot(qb.x() - qa.x(), qb.y() - qa.y()) > 12:        # quer nur, wenn nicht genau von der Seite
            _pfeil(p, qa, qb, stil.farbe(QUER))
            self._griffe.append(dict(art="quer", a=qa, b=qb, richtung=(qb - qa) / (2 * lg), zeile=r))
        self._griffe.append(dict(art="laengs", a=la, b=lb, richtung=(lb - la) / (2 * lg), zeile=r))
        p.setPen(QPen(QColor(Qt.white), 1.5))     # fest: weißer Rand um den farbigen Griff
        p.setBrush(QBrush(stil.farbe(LAENGS)))
        p.drawEllipse(pm, 4.5, 4.5)
        p.setBrush(Qt.NoBrush)
        self._mass_griffe_zeichnen(p, bild, d0, r, pm)

    def _ort_3d(self, d0, dx, dq, ab=0.4):
        """Punkt (x, u, v) der Kontur d0 in Kontur-Koordinaten (dx längs, dq am Umfang um die Mitte, wie die
        Abwicklung), ab über der Oberfläche."""
        qs = self.d.qs
        s = sk.s_lage(qs, d0["eingabe"], dq) % qs.umfang       # quer der Kontur läuft mit s (skizze.platzieren)
        (u, v), n = qs.s_zu_uv(s)
        return d0["x"] + dx, u + n[0] * ab, v + n[1] * ab

    def _mass_griffe_zeichnen(self, p, bild, d0, r, pm):
        """P1 (Plan „Jede Kontur bearbeitbar“): dieselben Griffe wie in der Abwicklung (griff_kern): Quadrat je Maß,
        Kreis für die Drehung, Raute für die Teilung. Sie stehen vorn in der Trefferliste (klein, auf der Kontur)."""
        try:
            liste = gk.griffe(d0["eingabe"])
        except (ValueError, TypeError, ZeroDivisionError):
            return
        vorne = []
        ex = self._punkt(bild, *self._ort_3d(d0, 1.0, 0.0)) - pm       # Bildvektoren je mm längs und quer
        eq = self._punkt(bild, *self._ort_3d(d0, 0.0, 1.0)) - pm
        for gr in liste:
            q = self._punkt(bild, *self._ort_3d(d0, *gr["punkt"]))
            if gr["richtung"] is not None:
                ux, uq = gr["richtung"]
                q1 = self._punkt(bild, *self._ort_3d(d0, gr["punkt"][0] + ux, gr["punkt"][1] + uq))
                richtung = q1 - q
                if gr.get("normal"):    # S1: Tiefe zieht senkrecht in die Wand (1 mm nach innen = 1 mm tiefer)
                    qn = self._punkt(bild, *self._ort_3d(d0, *gr["punkt"], ab=0.4 - 1.0)) - q
                    if math.hypot(qn.x(), qn.y()) > 0.3 * math.hypot(richtung.x(), richtung.y()):
                        richtung = qn
            else:
                richtung = QPointF(0, 0)
            p.setPen(QPen(QColor(Qt.white), 1.5))
            if gr["feld"] == "drehung":
                p.setPen(QPen(stil.farbe(EBENE), 1.0, Qt.DashLine))
                p.drawLine(pm, q)
                p.setPen(QPen(QColor(Qt.white), 1.5))
                p.setBrush(QBrush(stil.farbe(EBENE)))
                p.drawEllipse(q, 5.5, 5.5)
            elif gr["feld"] == "abstand":
                p.setBrush(QBrush(stil.farbe(LAENGS)))
                p.drawPolygon(QPolygonF([QPointF(q.x(), q.y() - 6), QPointF(q.x() + 6, q.y()),
                                         QPointF(q.x(), q.y() + 6), QPointF(q.x() - 6, q.y())]))
            else:
                p.setBrush(QBrush(stil.farbe(EBENE)))
                p.drawRect(QRectF(q.x() - 4.5, q.y() - 4.5, 9, 9))
            p.setBrush(Qt.NoBrush)
            vorne.append(dict(art="mass", griff=gr, a=q, b=q, punkt=q, richtung=richtung, zeile=r, mitte=pm,
                              ex=ex, eq=eq))
        # P2: Eckpunkte von Polygon und Sonderkontur direkt im 3D ziehen (Kreise)
        self._ecke_geo = (r, pm, ex, eq, d0)
        for i, c in enumerate(pkern.ecken(d0["eingabe"])):
            q = self._punkt(bild, *self._ort_3d(d0, *c))
            p.setPen(QPen(stil.farbe(EBENE), 1.5))
            p.setBrush(QBrush(QColor(Qt.white)))
            p.drawEllipse(q, 4.0, 4.0)
            p.setBrush(Qt.NoBrush)
            vorne.append(dict(art="ecke", griff=dict(feld="ecke", i=i, punkt=c, name=f"Punkt {i + 1}"), a=q, b=q,
                              punkt=q, richtung=QPointF(0, 0), zeile=r, mitte=pm, ex=ex, eq=eq))
        self._griffe[:0] = vorne

    def _masse_zeichnen(self, p, bild, d0, xuv, n, s, L):
        """Maße längs: ab Ende A, bis Ende B, zur nächsten Kontur auf derselben Seite (je Doppelklick änderbar)."""
        x, u, v = xuv
        hoch = MASS_PX / s
        e0 = d0["eingabe"]
        liste = [("a", 0.0, x, x), ("b", x, L, L - x)]
        nachbar = None
        for o in self.lagen():
            if o["zeile"] == d0["zeile"] or o["eingabe"].get("seite") != e0.get("seite"):
                continue
            if nachbar is None or abs(o["x"] - x) < abs(nachbar["x"] - x):
                nachbar = o
        if nachbar is not None and abs(nachbar["x"] - x) > 1e-6:
            liste.append(("nachbar", min(x, nachbar["x"]), max(x, nachbar["x"]), abs(nachbar["x"] - x)))
        if abs(x - L / 2) > 0.05 and (nachbar is None or abs(nachbar["x"] - L / 2) > 0.05):     # S4: Teilmitte
            liste.append(("mitte", min(x, L / 2), max(x, L / 2), abs(x - L / 2)))
        p.setPen(QPen(MASS, 1.0))
        f = QFont(p.font())
        f.setPointSizeF(max(7.0, f.pointSizeF() - 0.5))
        p.setFont(f)
        fm = p.fontMetrics()
        for art, x0, x1, wert in liste:
            h = 1.0 + {"nachbar": 1.8, "mitte": 3.6}.get(art, 0.0)
            ua, va = u + n[0] * hoch * h, v + n[1] * hoch * h
            a, b = self._punkt(bild, x0, ua, va), self._punkt(bild, x1, ua, va)
            p.setPen(QPen(MASS, 1.0))
            p.drawLine(a, b)
            for xx in (x0, x1):         # Hilfslinien von der Oberfläche
                p.setPen(QPen(stil.farbe(design.TEXT, 120), 0.8, Qt.DashLine))
                p.drawLine(self._punkt(bild, xx, u, v), self._punkt(bild, xx, ua + n[0] * hoch * 0.3,
                                                                    va + n[1] * hoch * 0.3))
            p.setPen(QPen(MASS, 1.0))
            for spitze, gegen in ((a, b), (b, a)):
                d = gegen - spitze
                lg = math.hypot(d.x(), d.y()) or 1.0
                ux, uy = d.x() / lg, d.y() / lg
                p.drawLine(spitze, QPointF(spitze.x() + ux * 7 - uy * 3, spitze.y() + uy * 7 + ux * 3))
                p.drawLine(spitze, QPointF(spitze.x() + ux * 7 + uy * 3, spitze.y() + uy * 7 - ux * 3))
            text = rechnen.zahl(wert, 1)
            breite = fm.horizontalAdvance(text) + 8
            m = (a + b) / 2
            rect = QRectF(m.x() - breite / 2, m.y() - 17, breite, 15)
            p.fillRect(rect, stil.farbe(design.WEISS, 215))
            p.drawText(rect, Qt.AlignCenter, text)
            self._mass_felder.append(dict(art=art, rect=rect, wert=wert,
                                          bezug=nachbar["x"] if art == "nachbar" else L / 2 if art == "mitte"
                                          else None))

    # ------------------------------------------------------------------ Maus
    def treffer(self, pos):
        """Griff unter dem Mauszeiger oder None. Maß- und Eckpunkt-Griffe (klein, dicht beieinander): der nächste."""
        nah = [(math.hypot(pos.x() - g["punkt"].x(), pos.y() - g["punkt"].y()), i, g)
               for i, g in enumerate(self._griffe) if g["art"] in ("mass", "ecke", "ende_k")]
        nah = [x for x in nah if x[0] <= FANG_PX and not _naeher_mitte(pos, x[2]["punkt"], x[2]["mitte"])]
        if nah:
            return min(nah, key=lambda x: (x[0], x[1]))[2]
        for g in self._griffe:
            if g["art"] in ("mass", "ecke", "ende_k"):
                continue
            if g["art"] == "ende":
                if math.hypot(pos.x() - g["punkt"].x(), pos.y() - g["punkt"].y()) <= g["rad"] + 3:
                    return g
            elif _abstand_strecke(pos, g["a"], g["b"]) <= FANG_PX:
                return g
        return None

    def schweben(self, pos):
        g = self.treffer(pos) if self.aktiv() else None
        if g is None:
            self.a.setCursor(Qt.ArrowCursor)
        else:
            self.a.setCursor(Qt.SizeAllCursor if g["art"] == "ende" else Qt.OpenHandCursor)

    def druck(self, pos, knopf):
        if knopf != Qt.LeftButton or not self.aktiv():
            return False
        if not self._griffe:
            self.a.repaint()            # Griffe der aktuellen Auswahl erst noch zeichnen
        g = self.treffer(pos)
        if g is None:
            return False
        e = self.d.eingaben()
        zug = dict(g, start=pos, jetzt=pos, e=e, zuletzt=None)
        if g["art"] == "ende_k":
            zug["e0"] = dict(e.get(g["seite"]) or {})
        elif g["art"] != "ende":
            zug["kontur"] = dict(e["konturen"][g["zeile"]])
            geo = self.kontur_geometrie(g["zeile"])
            zug["lage"], zug["x0"] = geo[0], geo[0]["x"]
        else:
            s = g["seite"]
            zug["r_wert"], zug["r_start"] = self.d._richtung_wert(s), richtung_jetzt(self.d, s)
        self._zug = zug
        self._live_pr = None
        if g["art"] not in ("ende", "ende_k"):     # S3: Live-Prüfung der gezogenen Kontur vorbereiten
            from . import live_pruefung as lp
            try:
                wand = sw._z((getattr(self.d, "profil", None) or {}).get("wand")) or sw._z(getattr(self.d.qs, "wand", 0))
                self._live_pr = lp.Rohr(self.d.qs, e, self.laenge(), wand, g["zeile"])
            except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError, AttributeError):
                self._live_pr = None
        self.r._still = True            # kein Rückgängig-Schritt je Mausbewegung
        self.a.setCursor(Qt.ClosedHandCursor)
        return True

    def _mm(self, zug, pos):
        """Mausweg seit dem Druck in mm entlang des Griffs."""
        d = pos - zug["start"]
        r = zug["richtung"]
        lg2 = r.x() * r.x() + r.y() * r.y()
        return 0.0 if lg2 < 1e-9 else (d.x() * r.x() + d.y() * r.y()) / lg2

    def ziehen(self, pos, tasten=Qt.NoModifier):
        z = self._zug
        if z is None:
            return
        z["jetzt"] = pos
        an = self.fangen_an and not (tasten & Qt.AltModifier)
        mm = self._mm(z, pos)
        L = self.laenge()
        d = self.d
        if z["art"] == "mass":         # P1: Maß, Drehung bzw. Teilung der Kontur (griff_kern)
            gr = z["griff"]
            if gr["feld"] == "drehung":
                wert = gk.drehung_neu(z["lage"]["eingabe"], self._lokal(z, pos), an)
            else:
                wert = gk.wert_neu(gr, mm, an)
            neu = gk.aenderung(gr, wert)
            self.live = gk.text(gr, wert)
        elif z["art"] == "ecke":       # P2: Eckpunkt von Polygon bzw. Sonderkontur
            neu, self.live = pkern.zug_neu(d.qs, z["kontur"], z["griff"]["i"], self._lokal(z, pos), L, an)
            if neu is None:
                self.a.update()
                return
            alt = self._ursprung_zeile(z["zeile"], z["kontur"])
            if alt is not None:
                e_neu = dict(z["kontur"])
                e_neu.update({k_: v for k_, v in neu.items() if v is not None})
                ab = pkern.abweichung_eingaben(d.qs, e_neu, alt)
                if ab is not None:
                    self.live += f" · Abweichung zur STEP max {rechnen.zahl(ab, 2)} mm"
        elif z["art"] == "ende_k":     # P3: Maß bzw. Punkt der Endkontur
            ds, d_ = self._lokal(dict(ex=z["es"], eq=z["ed"], mitte=z["start"]), pos)
            gr = z["griff"]
            neu, self.live = ec.zug(d.qs, z["e0"], gr, gr["s"] + ds, gr["d"] + d_, an)
        elif z["art"] == "laengs":
            x = fangen(z["x0"] + mm, self.raster, (L / 2,), an)
            neu = x_neu(z["kontur"], z["lage"], x, L)
            self.live = f"ab Ende A {rechnen.zahl(neu['x'], 1)} mm · bis Ende B {rechnen.zahl(L - neu['x'], 1)} mm"
        elif z["art"] == "quer":
            neu = quer_neu(d.qs, z["kontur"], mm, self.raster_winkel if d.qs.r else self.raster, an)
            if d.qs.r:
                self.live = f"Winkel {rechnen.zahl(neu.get('seite') or 0.0, 1)}°"
            else:
                self.live = (f"Seite {sk.seite_anzeige(d.qs, neu.get('seite') or d.qs.seiten()[0])}, quer "
                             f"{rechnen.zahl(neu.get('q') or 0.0, 1)} mm")
        else:
            s = z["seite"]
            # Griff längs ziehen: Abstand der Schnittkante zur Spitze ändert sich, tan(w) = Abstand / Hebel; über
            # die Spitze hinaus (negativ) kippt die Gehrung auf die Gegenseite (die Griffseite wird die längste)
            alt = math.tan(math.radians(z["w0"])) * z["abstand"]
            neu_abstand = alt + (mm if s == "a" else -mm)
            if not umkehrbar(d, s):
                neu_abstand = max(0.0, neu_abstand)
            w = math.degrees(math.atan2(neu_abstand, z["abstand"]))
            w = math.copysign(winkel_fangen(abs(w), an), w)
            neu = dict(winkel=w)
            self.live = (f"Gehrung Ende {s.upper()}: {rechnen.zahl(abs(w), 1)}°"
                         + (" (andersherum)" if w < 0 else "")) if w else f"Ende {s.upper()}: gerade"
        if z["art"] in ("mass", "ecke", "laengs", "quer"):
            neu = self._live(z, neu, an and z["art"] in ("laengs", "quer"))
        if neu != z["zuletzt"]:
            z["zuletzt"] = neu
            self._anwenden(z, neu)
        self.a.update()

    def _live(self, z, neu, fangen):
        """S3 Live-Prüfung: Regeln der Kontur mit der neuen Eingabe prüfen (Text am Mauszeiger), beim Verschieben
        am Mindestabstand fangen (E4, Alt = frei). Ergebnis: die (ggf. gefangene) Änderung."""
        pr = getattr(self, "_live_pr", None)
        self.verletzt = []
        if pr is None:
            return neu
        k = dict(z["kontur"])
        for k_, v in neu.items():
            if v is None:
                k.pop(k_, None)
            else:
                k[k_] = v
        try:
            if fangen:
                f = pr.fangen(k, ("x",) if z["art"] == "laengs" else ("s",))
                for k_ in ("x", "q"):
                    if f.get(k_) != k.get(k_):
                        neu = dict(neu, **{k_: f.get(k_)})
                        k[k_] = f.get(k_)
            self.verletzt = pr.pruefen(k)
        except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError):
            return neu
        return neu          # die verletzte Regel steht als rotes Maß an der Kontur (_live_zeichnen)

    def _ursprung_zeile(self, r, e):
        """Konturzeile r wie importiert (passt als Vergleich zu e, punkt_kern.ursprung_passt) oder None."""
        f = getattr(self.r, "ursprung_import", None)
        u = f() if f is not None else None
        ko = (u or {}).get("konturen") or []
        return ko[r] if 0 <= r < len(ko) and pkern.ursprung_passt(e, ko[r]) else None

    def ecke_loeschen(self, g):
        """P2: Eckpunkt des Griffs g löschen (Menü im 3D). -> Fehlertext oder ""."""
        r = g["zeile"]
        e0 = self.d.eingaben()["konturen"][r]
        if len(pkern.punkte_von(e0)) <= 3:
            return "Mindestens 3 Eckpunkte bleiben."
        return self._ecke_uebernehmen(r, e0, pkern.geloescht(e0, g["griff"]["i"]))

    def ecke_einfuegen(self, pos):
        """P2: Doppelklick auf eine Kante der gewählten Polygon-/Sonderkontur: Punkt in ihrer Mitte. -> True."""
        geo = getattr(self, "_ecke_geo", None)
        if geo is None or geo[0] != self.zeile():
            return False
        r, pm, ex, eq, d0 = geo
        e0 = self.d.eingaben()["konturen"][r]
        if not pkern.im_bild(e0):
            return False
        mm_px = max(math.hypot(ex.x(), ex.y()), math.hypot(eq.x(), eq.y()), 1e-6)
        i = pkern.kante_bei(e0, self._lokal(dict(ex=ex, eq=eq, mitte=pm), pos), FANG_PX / mm_px)
        if i is None:
            return False
        return self._ecke_uebernehmen(r, e0, pkern.eingefuegt(e0, i)[0]) == ""

    def _ecke_uebernehmen(self, r, e0, pk):
        res, f = pkern.aenderung(e0, pk)
        if res is None:
            return f
        neu, dx, dq = res
        neu.update(pkern.lage(self.d.qs, e0, dx, dq, self.laenge()))
        self.d._verschoben(r, neu)
        self.r.waehlen(f"kontur:{r}")
        return ""

    @staticmethod
    def _lokal(z, pos):
        """Mausposition in Kontur-Koordinaten (dx, dq) über die Bildvektoren je mm längs und quer."""
        ex, eq, m = z["ex"], z["eq"], z["mitte"]
        det = ex.x() * eq.y() - ex.y() * eq.x()
        if abs(det) < 1e-9:
            return (1.0, 0.0)
        px, py = pos.x() - m.x(), pos.y() - m.y()
        return ((px * eq.y() - py * eq.x()) / det, (ex.x() * py - ex.y() * px) / det)

    def _anwenden(self, z, neu):
        d = self.d
        if z["art"] == "ende":
            gehrung_setzen(d, z["seite"], neu["winkel"], z["r_wert"], z["r_start"])
        elif z["art"] == "ende_k":
            d._ende_geaendert(z["seite"], neu)
        else:
            d._verschoben(z["zeile"], neu)
        self.r._modell_zeigen(d.eingaben())

    def loslassen(self, pos=None):
        z, self._zug = self._zug, None
        self.live = ""
        self.verletzt, self._live_pr = [], None
        self.r._still = False
        self.a.setCursor(Qt.ArrowCursor)
        if z is not None:
            self.r.aktualisieren()      # ein Rückgängig-Schritt für den ganzen Zug
            if z["art"] in ("ende", "ende_k"):
                self.r.waehlen(f"ende:{z['seite']}")
            else:
                self.r.waehlen(f"kontur:{z['zeile']}")

    def doppelklick(self, pos):
        """Doppelklick auf ein Maß: Eingabefeld an der Stelle (Enter übernimmt, Esc bricht ab)."""
        if not self.aktiv():
            return False
        g = self.treffer(pos)
        if g is not None and g["art"] == "mass":        # P1: Maß des Griffs als Zahl eingeben
            self.griff_bearbeiten(g)
            return True
        if g is None and self.ecke_einfuegen(pos):      # P2: Punkt auf einer Kante einfügen
            return True
        if g is None and self.ende_punkt_einfuegen(pos):    # P3: Punkt einer Freiform am Ende
            return True
        feld = next((m for m in self._mass_felder if m["rect"].adjusted(-3, -3, 3, 3).contains(pos)), None)
        r = self.zeile()
        if feld is None or r is None:
            return False
        self.mass_bearbeiten(feld, r)
        return True

    def griff_bearbeiten(self, g):
        """Doppelklick auf einen Griff (P1): Eingabefeld am Griff; Enter übernimmt (ein Rückgängig-Schritt)."""
        gr = g["griff"]
        f = RechenFeld(gr["wert"], dict(L=self.laenge()), einheit="°" if gr["feld"] == "drehung" else "mm",
                       parent=self.a)
        f.setFixedWidth(90)
        f.move(int(g["punkt"].x() + 8), int(g["punkt"].y() - 10))
        f.selectAll()
        f.show()
        f.setFocus()
        self._feld = f

        def fertig(wert):
            if wert is not None:
                w = float(wert) % 360.0 if gr["feld"] == "drehung" else max(float(wert), gr.get("lo") or 0.0)
                if gr["feld"] != "drehung" and gr.get("hi") is not None:
                    w = min(w, gr["hi"])
                self.d._verschoben(g["zeile"], gk.aenderung(gr, round(w, 3)))
                self.r.waehlen(f"kontur:{g['zeile']}")
            f.deleteLater()
            self._feld = None
        f.wert_geaendert.connect(fertig)
        return f

    def mass_bearbeiten(self, feld, r):
        L = self.laenge()
        f = RechenFeld(feld["wert"], dict(L=L), parent=self.a)
        f.setFixedWidth(90)
        f.move(int(feld["rect"].center().x() - 45), int(feld["rect"].top() - 4))
        f.selectAll()
        f.show()
        f.setFocus()
        self._feld = f

        def fertig(wert):
            self.mass_setzen(feld, r, wert)
            f.deleteLater()
            self._feld = None
        f.wert_geaendert.connect(fertig)
        return f

    def mass_setzen(self, feld, r, wert):
        """Maß am Modell geändert: Lage der Kontur daraus (ab A, bis B, zur Nachbarkontur)."""
        if wert is None:
            return False
        L = self.laenge()
        geo = self.kontur_geometrie(r)
        if geo is None:
            return False
        x = geo[0]["x"]
        if feld["art"] == "a":
            neu = wert
        elif feld["art"] == "b":
            neu = L - wert
        else:
            b = feld["bezug"]
            neu = b + wert if x >= b else b - wert
        self.d._verschoben(r, x_neu(self.d.eingaben()["konturen"][r], geo[0], neu, L))
        self.r.waehlen(f"kontur:{r}")
        return True

    def kontext(self, pos, global_pos):
        a = self.a
        punkt = None
        if not a.messen:
            treffer = a.klicken(pos.x(), pos.y())      # wählt das Merkmal unter der Maus
            punkt = (pos.x(), pos.y()) if treffer else None
        m = self.r.kontextmenue(self.r.gewaehlt, punkt)
        m.exec(global_pos)

    def taste(self, e):
        """Pfeiltasten: gewählte Kontur um den Rasterschritt (Umschalt ×10), Ende: Gehrung ±1° (Umschalt 10°)."""
        if not self.aktiv():
            return False
        k = e.key()
        if k not in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
            return False
        faktor = 10 if e.modifiers() & Qt.ShiftModifier else 1
        return self.schritt(k, faktor)

    def schritt(self, k, faktor=1):
        d = self.d
        s = self.ende()
        if s is not None:
            if k not in (Qt.Key_Up, Qt.Key_Down):
                return False
            w = sw._z(d.winkel[s].value()) + (1 if k == Qt.Key_Up else -1) * faktor
            if w < 0 and umkehrbar(d, s):       # unter 0°: auf die Gegenseite kippen
                gehrung_setzen(d, s, w, d._richtung_wert(s), richtung_jetzt(d, s))
            else:
                d.winkel[s].setValue(max(0.0, min(79.9, w)))
            return True
        r = self.zeile()
        if r is None:
            return False
        geo = self.kontur_geometrie(r)
        if geo is None:
            return False
        e = d.eingaben()["konturen"][r]
        L = self.laenge()
        schritt = (self.raster if self.fangen_an and self.raster else 1.0) * faktor
        if k in (Qt.Key_Left, Qt.Key_Right):
            neu = x_neu(e, geo[0], geo[0]["x"] + (schritt if k == Qt.Key_Right else -schritt), L)
        else:
            vor = 1 if k == Qt.Key_Up else -1
            if d.qs.r:
                schritt = (self.raster_winkel if self.fangen_an and self.raster_winkel else 1.0) * faktor
                neu = quer_neu(d.qs, e, vor * math.radians(schritt) * d.qs.r, 0, an=False)
                if neu.get("seite"):
                    neu["seite"] = round(neu["seite"]) % 360 or None
            else:
                neu = quer_neu(d.qs, e, vor * schritt, 0, an=False)
        if not neu:
            return False
        d._verschoben(r, neu)
        self.r.waehlen(f"kontur:{r}")
        return True


def frei_umwandeln(rahmen, r):
    """P2: Formkontur der Zeile r in ein Polygon mit derselben Form umwandeln (ein Schritt für Rückgängig)."""
    d = rahmen.d
    try:
        e = d.eingaben()["konturen"][r]
    except (IndexError, KeyError, ValueError):
        return False
    neu = pkern.frei(e, d.qs)
    if not neu:
        return False
    d._verschoben(r, neu)
    rahmen.waehlen(f"kontur:{r}")
    return True


def ende_frei_umwandeln(rahmen, s):
    """P3: Ende s (gemessenes komplexes Ende bzw. Endkontur) als Freiform Abwicklung übernehmen. -> Abweichung
    [mm] oder None."""
    d = rahmen.d
    neu, ab = ec.frei_aus(d.qs, d.eingaben().get(s) or {})
    if neu is None:
        return None
    d._ende_geaendert(s, neu)
    rahmen.waehlen(f"ende:{s}")
    return ab


def menue_bauen(rahmen, mid, punkt=None, parent=None):
    """Kontextmenü zum Merkmal mid (C4); punkt = Bildpunkt des Rechtsklicks im 3D (für „Messen von hier“)."""
    m = QMenu(parent)
    d = rahmen.d
    rohr = rahmen.art == "rohr"
    art, _, nr = (mid or "").partition(":")
    r = int(nr) if art == "kontur" and nr.isdigit() and int(nr) < d.tabelle.rowCount() else None
    w = getattr(rahmen, "werkzeug", None)
    merkmal = next((x for x in rahmen.merkmale if x.id == mid), None)
    from .teile_editor import GEAENDERT, ZU_AUSSCHNITT
    zurueck = merkmal is not None and merkmal.herkunft == GEAENDERT

    def eintrag(text, slot, an=True, taste=None):
        a = m.addAction(text + (f"\t{taste}" if taste else ""))
        a.setEnabled(bool(an))
        a.triggered.connect(slot)
        return a
    if r is not None:
        eintrag("Duplizieren", lambda: rahmen.duplizieren(r), taste="Strg+D")
        if rohr:
            eintrag("Spiegeln zur Teilmitte", lambda: rahmen.spiegeln(r))
            eintrag("Auf die Gegenseite", lambda: rahmen.gegenseite(r))
        eintrag("Auf STEP-Wert zurücksetzen", lambda: rahmen.zuruecksetzen(mid), zurueck)
        if rohr:                    # V4 (Plan 3D-Viewer 18.11.2026): Polygon und Sonderkontur Punkt für Punkt
            from . import eckpunkte_dialog
            try:
                e_r = d.eingaben()["konturen"][r]
            except (IndexError, KeyError, ValueError):
                e_r = {}
            if eckpunkte_dialog.bearbeitbar(e_r):
                eintrag("Eckpunkte bearbeiten …", lambda: rahmen.eckpunkte(r))
            bp = QPointF(*punkt) if isinstance(punkt, (tuple, list)) else punkt
            g_ = w.treffer(bp) if w is not None and bp is not None and w.aktiv() else None
            if g_ is not None and g_["art"] == "ecke" and g_["zeile"] == r:      # P2: Punkt im Bild löschen
                eintrag(f"{g_['griff']['name']} löschen", lambda: w.ecke_loeschen(g_),
                        len(pkern.punkte_von(e_r)) > 3)
            if pkern.frei_moeglich(e_r, d.qs):     # P2: Formkontur als Polygon (gleiche Form, echte Bögen)
                eintrag("In freie Kontur umwandeln", lambda: frei_umwandeln(rahmen, r))
        if rohr and d.tabelle.cellWidget(r, 0).currentText() in sw.MIT_FASE:      # G6: Ecken runden/fasen
            em = m.addMenu("Ecken")
            em.addAction("Runden …", lambda: rahmen.ecken_fragen(r, "runden"))
            em.addAction("Fasen …", lambda: rahmen.ecken_fragen(r, "fasen"))
            em.addAction("Scharf", lambda: rahmen.ecken(r, "scharf"))
        if rohr and d.tabelle.cellWidget(r, 0).currentText() in ZU_AUSSCHNITT:
            from . import editor_ausschnitt
            eintrag("In Ausschnitt mit Tiefe umwandeln", lambda: editor_ausschnitt.umwandeln(rahmen, r))
        eintrag("Entfernen", lambda: rahmen.entfernen(r), taste="Entf")
        eintrag("Als Kontur-Vorlage speichern …", lambda: rahmen._vorlage_speichern_fragen(),
                getattr(d, "db", None) is not None)
    elif art == "ende" and rohr:
        eintrag("Gerade schneiden (0°)", lambda: d.winkel[nr].setValue(0))
        eintrag("Gehrung 45°", lambda: d.winkel[nr].setValue(45))
        if umkehrbar(d, nr):
            eintrag("Gehrung umdrehen (andere Seite länger)", lambda: gehrung_umdrehen(d, nr),
                    sw._z(d.winkel[nr].value()) > 0)
            sm = m.addMenu("Längste Seite (Gehrungsrichtung)")
            jetzt = d._richtung_wert(nr)
            for text, grad in sw.RICHTUNGEN.items():
                a_ = sm.addAction(text, lambda g_=grad: richtung_setzen(d, nr, g_))
                a_.setCheckable(True)
                a_.setChecked(jetzt == grad or jetzt is not None and grad is not None and abs(jetzt - grad) < 1e-6)
        elif d.achse[nr].isEnabled() and not d.qs.r:
            sm = m.addMenu("Gekippt über")
            for text in sw.ACHSEN:
                a_ = sm.addAction(text, lambda t=text: d.achse[nr].setCurrentText(t))
                a_.setCheckable(True)
                a_.setChecked(d.achse[nr].currentText() == text)
        eintrag("Gegenrohr …", lambda: d.gegenrohr(nr), d.gegen_knopf[nr].isEnabled())
        if d.gegen.get(nr):
            eintrag("Gegenrohr entfernen", lambda: d.gegenrohr(nr, None))
        if hasattr(d, "kontur_knopf"):      # universelle Endkontur (V, U, S, Bogen, Stufen, Freiform …)
            eintrag("Endkontur …", lambda: d.endkontur(nr), d.kontur_knopf[nr].isEnabled())
            if d.kontur.get(nr):
                eintrag("Endkontur entfernen", lambda: d.endkontur(nr, None))
            e_nr = d.eingaben().get(nr) or {}
            if ec.frei_moeglich(d.qs, e_nr):     # P3: Verlauf als Punkte, danach im Bild ziehen
                eintrag("In Freiform-Ende umwandeln", lambda: ende_frei_umwandeln(rahmen, nr))
            bp = QPointF(*punkt) if isinstance(punkt, (tuple, list)) else punkt
            g_ = w.treffer(bp) if w is not None and bp is not None and w.aktiv() else None
            if g_ is not None and g_["art"] == "ende_k" and g_["griff"]["feld"] == "punkt" and g_["seite"] == nr:
                eintrag(f"{g_['griff']['name']} löschen", lambda: w.ende_punkt_loeschen(g_),
                        ec.punkte_anzahl(e_nr) > 2)
        eintrag("Auf STEP-Wert zurücksetzen", lambda: rahmen.zuruecksetzen(mid), zurueck)
    if hasattr(rahmen, "zusatz_anlegen"):     # CAD-009: Zusatzarbeit am Merkmal (Bohrung, Kontur, Ende, Teil)
        from .zusatz_3d import MENUE
        m.addSeparator()
        eintrag(MENUE, lambda: rahmen.zusatz_anlegen(mid), not getattr(d, "nur_lesen", False))
    if hasattr(rahmen, "flaeche_markieren") and not getattr(d, "nur_lesen", False):   # CAD-008
        from . import flaechen_markieren as fm
        n = len(fm.flaechen(rahmen.ansicht()))
        fmenue = m.addMenu(fm.MENUE + (f" ({n} Fläche{'n' if n != 1 else ''})" if n else " (ganzes Teil)"))
        fmenue.setToolTip(fm.TIPP)
        m.setToolTipsVisible(True)
        for marke in fm.MARKEN:
            fmenue.addAction(marke, lambda mk=marke: fm.markieren(rahmen, lambda: rahmen.flaeche_markieren(mk), parent))
    if punkt is not None and rahmen.ansicht() is not None:
        m.addSeparator()
        eintrag("Messen von hier", lambda: rahmen.messen_ab(punkt))
    a3 = rahmen.ansicht()
    if a3 is not None:
        m.addSeparator()
        from .ansicht3d_leiste import blick_menue
        blick_menue(m.addMenu("Blick"), a3)            # wie in allen 3D-Fenstern (3E-11)
        from .ansicht3d_leiste import AUSWAHL, auswahl_menue
        auswahl_menue(m.addMenu(AUSWAHL), a3)          # Körper/Fläche/Kante/Punkt, Ausblenden, Isolieren (Paket 3)
        dm = m.addMenu("Darstellung")
        gruppe = QActionGroup(dm)
        for name in DARSTELLUNGEN:
            x = QAction(name, dm, checkable=True)
            x.setChecked(a3.darstellung == name)
            x.triggered.connect(lambda _=False, n=name: rahmen.darstellung_setzen(n))
            gruppe.addAction(x)
            dm.addAction(x)
        dm.addSeparator()
        x = dm.addAction("Nur Gewähltes hervorheben")
        x.setCheckable(True)
        x.setChecked(a3.nur_gewaehlt)
        x.triggered.connect(lambda an: rahmen.darstellung_setzen(nur_gewaehlt=an))
        x = dm.addAction("Schnittkörper")
        x.setCheckable(True)
        x.setChecked(a3.koerper_an)
        x.triggered.connect(lambda an: rahmen.koerper_setzen(an))
        if a3.vorher_netz is not None:      # V3 Vorher-Nachher: Stand beim Öffnen gestrichelt
            x = dm.addAction("Vorher-Nachher (Stand beim Öffnen)")
            x.setCheckable(True)
            x.setChecked(a3.vorher_an)
            x.triggered.connect(lambda an: a3.vorher_zeigen(an))
        if rohr and w is not None:
            for text, attr in (("Schnittebenen", "ebenen"), ("Maße am Modell", "masse")):
                x = dm.addAction(text)
                x.setCheckable(True)
                x.setChecked(getattr(w, attr))
                x.triggered.connect(lambda an, attr=attr: rahmen.anzeige_setzen(attr, an))
        eintrag("Ausgangsansicht", lambda: a3.zuruecksetzen())
    return m
