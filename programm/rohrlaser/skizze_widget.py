"""Zeichenfläche des Schneidweg-Rechners: maßstäbliche Draufsicht und Seitenansicht oder Abwicklung, dazu die
Ansicht von A als kleines Bild. Bemaßung (Länge, Lage der Konturen ab Anfang), Zoom mit dem Mausrad, Verschieben des
Bildes mit gedrückter Maus auf freier Fläche, Doppelklick = einpassen. Klick auf eine Kontur markiert ihre Zeile,
Ziehen verschiebt sie (Lage längs; quer in der Abwicklung und auf Flächen, die man in der Ansicht von vorn sieht).
Jede Kontur trägt ihr Maß (Ø, Länge × Breite), die Schweißnaht (SN) erscheint rot strichpunktiert. Biegerohre zeigen
die Biegezonen am gestreckten Rohr als schraffierte Bänder mit Nummer und Winkel. bild() zeichnet
die Skizze ohne Bedienhinweise für die Zeichnung als PDF. Die Geometrie steht in skizze.py."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from . import design
from . import abwicklung as abw, biegerohr, griff_kern as gk, rechnen, schnittflaeche as sf, skizze as sk, stil
from . import ende_kern as ec, punkt_kern as pkern
from . import schneidweg as sw
from .schneidweg import GRAVUREN, MASSE, POLYGON, _z

ANSICHTEN, ABWICKLUNG = "Draufsicht und Seitenansicht", "Abwicklung"
MODI = (ANSICHTEN, ABWICKLUNG)
LINKS, RECHTS, OBEN, UNTEN = 96, 24, 52, 44     # Ränder [px] für Beschriftung und Bemaßung
ABSTAND_ANSICHTEN = 46                          # zwischen Draufsicht und Seitenansicht [px]
EINSATZ = 180                                   # Ansicht von A [px]

# Farben im Theme (stil.farbe_fest: im Dunkelmodus umgefärbt, für die Zeichnung im PDF stil.druckfarben)
FARBE_TEIL, FARBE_FLAECHE, FARBE_SCHNITT = (stil.farbe_fest(f) for f in (design.Z_DUNKELBLAU, "#F4F7FB", "#DCE6F2"))
FARBE_KONTUR, FARBE_WAHL, FARBE_MASS = (stil.farbe_fest(f) for f in (design.ROT, "#E67E00", design.Z_GRAU_DUNKEL))
FARBE_NAHT = stil.farbe_fest("#C0392B")
FARBE_BEGRENZT = stil.farbe_fest(design.Z_GELB)     # 3D über der Schwenkgrenze (gelb wie im 3D)
FARBE_GRAVUR = stil.farbe_fest(design.Z_GRUEN)       # Gravur grün wie in der 3D-Ansicht
FARBE_BIEGUNG = stil.farbe_fest("#7F6000")      # Biegezone (Biegerohr)
FARBE_PRUEFEN = stil.farbe_fest(design.Z_GELB)      # P3.1: unsicheres Merkmal (gelb wie im 3D)
FARBE_ORIGINAL = stil.farbe_fest("#7A7A7A")     # P6.3: Konturen wie importiert (gestrichelt)
FARBE_HOVER = stil.farbe_fest("#0070C0")        # P5.2: Kontur unter der Maus (hier oder im 3D), blau wie im 3D
FANG_PX = 6                                     # S4: Fangpunkte beim Verschieben so nah [Bildpunkte]
NUR_MARKE = GRAVUREN + (sw.FLOWDRILL,)           # in der Abwicklung nicht ausgeschnitten (nur Laser-Marke)


def _abstand_strecke(p, a, b):
    """Abstand des Bildpunkts p zur Strecke a–b [Bildpunkte]."""
    rx, ry = b.x() - a.x(), b.y() - a.y()
    lg2 = rx * rx + ry * ry
    t = 0.0 if lg2 < 1e-9 else max(0.0, min(1.0, ((p.x() - a.x()) * rx + (p.y() - a.y()) * ry) / lg2))
    return math.hypot(p.x() - a.x() - t * rx, p.y() - a.y() - t * ry)

class Skizze(QWidget):
    """Skizze eines Teils. zeigen(eingaben, ergebnis) zeichnet neu; Signale: gewaehlt(Zeile der Konturtabelle),
    verschoben(Zeile, {x, abstand, seite, q}) nach dem Ziehen einer Kontur, ende_geaendert(Seite "a"/"b",
    {winkel, r_wert, r_start} bzw. {kontur}) nach dem Ziehen eines Endes (P3)."""
    gewaehlt = Signal(int)
    verschoben = Signal(int, dict)
    ende_geaendert = Signal(str, dict)
    ueber = Signal(object)          # P5.2: Zeile der Kontur unter der Maus oder None (bei Wechsel)

    def __init__(self, profil, laenge):
        super().__init__()
        self.profil, self.laenge = profil, laenge if isinstance(laenge, (int, float)) and laenge > 0 else None
        self.qs = sk.Querschnitt(profil)
        self.eingaben, self.ergebnis = {}, None
        self.grenze = 45.0          # Schwenkgrenze der Maschine für Enden in 3D [°] (schnittflaeche)
        self.modus, self.zoom, self.pan = ANSICHTEN, 1.0, QPointF(0, 0)
        self.markiert = None
        self.pruefen = []           # P3.1: unsichere Merkmale der Importanalyse (abwicklung.unsichere), gelb
        self.original = None        # P6.3: Eingaben wie importiert (STEP/DXF), in der Abwicklung gestrichelt darüber
        self.ursprung = None        # P2: Eingaben wie importiert (für Original und Abweichung beim Punkte-Ziehen)
        self.hover = None           # P5.2: Zeile, die hervorgehoben ist (Maus hier oder über derselben Kontur im 3D)
        self.naht = None            # Winkel der Schweißnaht (Bezug Breitseite oben) oder None
        self.folge, self.folge_akt = [], None   # P4: Schneidfolge in der Abwicklung (abwicklung.folge_2d), Schritt
        self.verschneidung = []     # P3.2: Verschneidungen mit Nachbarrohren des Satzes (verschneidung.kurven)
        self.druck = False          # True: ohne Bedienhinweise und Markierung (Zeichnung als PDF)
        self.treffer = []           # [(QPolygonF Bildschirm, Lage-dict, Ansicht)] der letzten Zeichnung
        self._ziehen = None         # dict beim Ziehen einer Kontur bzw. des Bildes
        self.mehrfach = []          # S4 Teil 2: Zeilen der Mehrfachauswahl (Umschalt+Klick), erste = Bezug
        self.messen = False         # S4 Teil 2: Messwerkzeug der Abwicklung an (zwei Klicks)
        self._mess = []             # Messpunkte [(x, t)] in mm (t = echte Außenhaut ab Rand oben)
        self._bezug_felder = []     # S4: [(QRectF, Maß aus bezug_kern, Lage-dict)] der Maßkette der Auswahl
        self._fang_linien = []      # S4: Hilfslinien der Fangpunkte beim Verschieben [(achse, Wert)]
        self._griffe = []           # P1: [(QPointF, Griff (griff_kern), Lage-dict, Mitte QPointF)] der Auswahl
        self._end_griffe = []       # P3: [(QPointF, Seite, Griff (ende_kern))] der Enden
        self.live = ""              # P1: Maß beim Ziehen eines Griffs (am Mauszeiger, Tests)
        self.verletzt = []          # S3: Live-Prüfung beim Ziehen (live_pruefung), verletzte Regeln der Kontur
        self._live_pr = None
        self._feld = None           # P1: Eingabefeld nach Doppelklick auf einen Griff
        self.setMinimumHeight(260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)

    # ------------------------------------------------------------------ Daten
    @property
    def L(self):
        return self.laenge or 1000.0

    def zeigen(self, eingaben, ergebnis=None):
        self.eingaben, self.ergebnis = eingaben, ergebnis
        # Querschnitt wie im 3D (rohr3d: sw.mit_radius): gemessener Eckradius der STEP (r_step) bzw. Radius je Teil
        # (r_aussen), Abkantung des C-Profils und Längsfasen des Flachstahls aus der STEP. Vorher nutzte die Skizze
        # (und damit die Abwicklung) beim Kastenrohr den Normradius: Enden und Konturlage am Umfang lagen neben der
        # STEP (Prüfung 2D-Schnittweg 15.12.2026, Befund B1).
        prof = sw.mit_radius(self.profil, eingaben) if self.profil else self.profil
        schluessel = (id(self.profil), (prof or {}).get("r_aussen"), (prof or {}).get("lippe"),
                      repr((prof or {}).get("umriss_step")))
        if prof and schluessel != getattr(self, "_qs_schluessel", None):
            if getattr(self, "_qs_schluessel", None) is not None or prof is not self.profil:
                self.qs = sk.Querschnitt(prof)
            self._qs_schluessel = schluessel
        if self._ziehen is None or self._ziehen.get("art") != "kontur":
            self.update()

    def lagen(self):
        return sk.lagen(self.eingaben.get("konturen"), self.L, self.qs)

    def formen(self):
        """[(x Mitte ab Anfang, Hüllmaß, Art)] je Kontur (Anzahl einzeln), x aus der Eingabe, als Muster oder
        verteilt."""
        return [(d["x"], d["huelle"], d["art"]) for d in self.lagen()]

    def modus_setzen(self, modus):
        self.modus = modus if modus in MODI else ANSICHTEN
        self.einpassen()

    def einpassen(self):
        self.zoom, self.pan = 1.0, QPointF(0, 0)
        self.update()

    def markieren(self, zeile):
        if zeile != self.markiert:
            self.markiert = zeile
            self.update()

    # ------------------------------------------------------------------ Maßstab und Lage
    @property
    def mantel(self):
        """Exakte Außenhaut der Abwicklung (abwicklung.Mantel, mit Eckradien) zum aktuellen Querschnitt."""
        m = getattr(self, "_mantel", None)
        if m is None or m.qs is not self.qs:
            m = self._mantel = abw.Mantel(self.qs)
        return m

    def _welt_hoehe(self):
        return self.mantel.umfang if self.modus == ABWICKLUNG else self.qs.B + self.qs.H

    def massstab(self):
        """Pixel je mm (gleich in Länge und Höhe)."""
        frei_b = max(60, self.width() - LINKS - RECHTS - (EINSATZ + 12 if self.modus == ANSICHTEN else 0))
        frei_h = max(40, self.height() - OBEN - UNTEN - (ABSTAND_ANSICHTEN if self.modus == ANSICHTEN else 0))
        return min(frei_b / self.L, frei_h / max(self._welt_hoehe(), 1e-6)) * self.zoom

    def _ansichten(self):
        """[(Name, Titel, y oben [px], Querrichtung lo, hi)] der gezeichneten Bänder."""
        s, y = self.massstab(), OBEN + self.pan.y()
        if self.modus == ABWICKLUNG:
            return [("abw", "Abwicklung", y, 0.0, self.qs.umfang)]
        qs = self.qs
        return [("oben", "Draufsicht", y, -qs.B / 2, qs.B / 2),
                ("vorne", "Seitenansicht", y + qs.B * s + ABSTAND_ANSICHTEN, -qs.H / 2, qs.H / 2)]

    def _bild(self, ansicht, x, w):
        """Weltpunkt (x, Querrichtung w) -> Bildschirm. Draufsicht: w = u (vorne unten), Seitenansicht: w = v
        (oben oben), Abwicklung: w = s (von oben nach unten)."""
        s = self.massstab()
        name, _, y0, lo, hi = ansicht
        px = LINKS + self.pan.x() + x * s
        if name == "vorne":
            return QPointF(px, y0 + (hi - w) * s)
        if name == "abw":               # scharfkantiges s -> echte Außenhaut t (Eckradien, abwicklung.Mantel)
            m = self.mantel
            return QPointF(px, y0 + (m.t(w) - m.t(lo)) * s)
        return QPointF(px, y0 + (w - lo) * s)

    # ------------------------------------------------------------------ Zeichnen
    def paintEvent(self, _):
        g = QPainter(self)
        g.setRenderHint(QPainter.Antialiasing)
        g.fillRect(self.rect(), stil.farbe("#FFFFFF"))
        self.treffer = []
        e_a, e_b = self.eingaben.get("a") or {}, self.eingaben.get("b") or {}
        lagen = self.lagen()
        ansichten = self._ansichten()
        klein = QFont(self.font())
        klein.setPointSizeF(max(7.0, self.font().pointSizeF() - 1))
        g.setFont(klein)
        for a in ansichten:
            if a[0] == "abw":
                self._abwicklung(g, a, e_a, e_b)
            else:
                self._ansicht(g, a, e_a, e_b)
            self._biegezonen(g, a)
            self._konturen(g, a, lagen)
            if a[0] == "abw" and self.original:
                self._original_zeichnen(g, a)
            if a[0] == "abw" and self.pruefen and not self.druck:
                self._pruefen_zeichnen(g, a)
            if a[0] == "abw" and self.folge and not self.druck:
                self._folge_zeichnen(g, a)
            if a[0] == "abw" and self.verschneidung and not self.druck:
                self._verschneidung_zeichnen(g, a)
            if a[0] == "abw" and not self.druck:
                self._enden_griffe_zeichnen(g, a)
                self._griffe_zeichnen(g, a)
            if a[0] == "abw" and self.verletzt and not self.druck:
                self._live_zeichnen(g, a)
            if a[0] == "abw" and not self.druck:
                self._bezug_zeichnen(g, a)
                self._mehrfach_zeichnen(g, a)
                self._mess_zeichnen(g, a)
            g.setPen(FARBE_MASS)
            g.drawText(QRectF(4, a[2] - 2, LINKS - 10, 18), Qt.AlignLeft, a[1])
        self._bemassung(g, ansichten, lagen)
        if self.modus == ANSICHTEN:
            self._ansicht_a(g, lagen)
        g.setPen(FARBE_MASS)
        if self.druck:
            g.end()
            return
        z = self._ziehen
        if z and z.get("art") == "kontur" and self.verletzt and z.get("jetzt") is not None \
                and not any(a[0] == "abw" for a in ansichten):     # in der Abwicklung steht das Maß an der Kontur
            self._live_text(g, z["jetzt"], self.live)
        txt = (f"Maßstab 1 : {self._massstab_text()}" + ("" if self.laenge else "  ·  Teilelänge fehlt: Skizze mit "
                                                         "1000 mm")
               + "  ·  Mausrad = Zoom, Doppelklick = einpassen, Kontur ziehen = verschieben")
        g.drawText(QRectF(4, 4, self.width() - 8, 18), Qt.AlignLeft, txt)
        g.end()

    def _massstab_text(self):
        px_mm = self.logicalDpiX() / 25.4 or 3.78
        v = px_mm / max(self.massstab(), 1e-9)
        return rechnen.zahl(v, 1 if v < 10 else 0)

    def _ansicht(self, g, a, e_a, e_b):
        name = a[0]
        sil = sk.silhouette(self.qs, e_a, e_b, self.L, name)
        aussen = [self._bild(a, z[1], z[0]) for z in sil] + [self._bild(a, z[4], z[0]) for z in reversed(sil)]
        g.setPen(Qt.NoPen)
        g.setBrush(QBrush(FARBE_FLAECHE))
        g.drawPolygon(QPolygonF(aussen))
        for i_aus, i_sicht, i_hin in ((1, 2, 3), (4, 5, 6)):
            if any(abs(z[i_sicht] - z[i_aus]) > 1e-6 for z in sil):     # Schnittfläche des Endes sichtbar
                band = [self._bild(a, z[i_aus], z[0]) for z in sil] + \
                       [self._bild(a, z[i_sicht], z[0]) for z in reversed(sil)]
                g.setPen(Qt.NoPen)
                g.setBrush(QBrush(FARBE_SCHNITT))
                g.drawPolygon(QPolygonF(band))
                g.setPen(QPen(FARBE_TEIL, 0.8))
                g.drawPolyline(QPolygonF([self._bild(a, z[i_sicht], z[0]) for z in sil]))
            if any(abs(z[i_hin] - max(z[i_sicht], z[i_aus], key=abs)) > 1e-6 and
                   abs(z[i_hin] - z[i_sicht]) > 1e-6 for z in sil):          # verdeckte Kante hinten
                g.setPen(QPen(FARBE_TEIL, 0.6, Qt.DashLine))
                g.setBrush(Qt.NoBrush)
                g.drawPolyline(QPolygonF([self._bild(a, z[i_hin], z[0]) for z in sil]))
        g.setBrush(Qt.NoBrush)
        g.setPen(QPen(FARBE_TEIL, 1.4))
        g.drawPolygon(QPolygonF(aussen))
        # Längskanten (Flansche, Schenkel; Innenwand von Rohren und verdeckte Kanten gestrichelt)
        for w, sichtbar in sk.kanten(self.qs, name):
            g.setPen(QPen(FARBE_TEIL, 0.7, Qt.SolidLine if sichtbar else Qt.DashLine))
            g.drawLine(self._bild(a, self._x_bei(sil, w, 2 if sichtbar else 3), w),
                       self._bild(a, self._x_bei(sil, w, 5 if sichtbar else 6), w))
        # Ausklinkung: Gegenrohr andeuten (Seitenansicht)
        for e, links in ((e_a, True), (e_b, False)):
            sat = _z(e.get("sattel"))
            if sat and self.qs.r and name == "vorne":
                R, s = max(sat / 2, self.qs.r), self.massstab()
                m = self._bild(a, -R if links else self.L + R, 0)
                g.setPen(QPen(FARBE_MASS, 0.8, Qt.DashDotLine))
                g.drawEllipse(m, R * s, R * s)
        pt = sk.naht_punkt(self.qs, self.naht)
        if pt is not None:                  # Schweißnaht längs; auf der abgewandten Seite gestrichelt
            w, sicht = (pt[0], pt[1]) if name == "oben" else (pt[1], pt[0])
            g.setPen(QPen(FARBE_NAHT, 1.6, Qt.DashDotLine if sicht > -1e-6 else Qt.DotLine))
            p0, p1 = self._bild(a, self._x_bei(sil, w, 1), w), self._bild(a, self._x_bei(sil, w, 4), w)
            g.drawLine(p0, p1)
            g.drawText(QRectF(p0.x() + 4, p0.y() - 15, 40, 14), Qt.AlignLeft | Qt.AlignVCenter, "SN")
        g.setPen(FARBE_MASS)
        g.drawText(QRectF(4, a[2] + 14, LINKS - 10, 16), Qt.AlignLeft,
                   f"{'B' if name == 'oben' else 'H'} {rechnen.zahl(a[4] - a[3], 1)} mm")

    @staticmethod
    def _x_bei(sil, w, i):
        return min(sil, key=lambda z: abs(z[0] - w))[i]

    def _abwicklung(self, g, a, e_a, e_b):
        qs = self.qs
        la, lb = sk.ende_abwicklung(qs, e_a), sk.ende_abwicklung(qs, e_b)
        umriss = [self._bild(a, d, s) for s, d in la] + [self._bild(a, self.L - d, s) for s, d in reversed(lb)]
        g.setPen(Qt.NoPen)
        g.setBrush(QBrush(FARBE_SCHNITT))       # Material kräftiger, damit die Ausschnitte (Grund) hervortreten
        g.drawPolygon(QPolygonF(umriss))
        g.setBrush(Qt.NoBrush)
        g.setPen(QPen(FARBE_TEIL, 1.4))
        # Umriss ohne die Mündungen der Ausflüge am Ende (Schlitz, der ins Ende läuft: dort ist das Teil offen)
        konturen = self.eingaben.get("konturen") or ()
        for linie_, ende_, hinten in ((la, "A", False), (lb, "B", True)):
            muend = [k["muendung"] for k in konturen if k.get("ende_teil") == ende_ and k.get("muendung")]
            for teil in sk.ohne_muendung(qs, linie_, muend):
                g.drawPolyline(QPolygonF([self._bild(a, self.L - d if hinten else d, s) for s, d in teil]))
        for s_ in (0.0, qs.umfang):             # Ränder der Abwicklung
            g.drawLine(self._bild(a, self._d_bei(la, s_), s_), self._bild(a, self.L - self._d_bei(lb, s_), s_))
        # Enden in 3D: Stücke über der Schwenkgrenze gelb (Plan 3E-10, wie im 3D)
        wand = getattr(qs, "wand", 0) or 0
        for e_, linie_, hinten in ((e_a, la, False), (e_b, lb, True)):
            if not (wand and self.eingaben.get("d3") is True and (e_ or {}).get("d3")):
                continue
            g.setPen(QPen(FARBE_BEGRENZT, 3.0))
            for (s0, d0), (s1, d1) in zip(linie_, linie_[1:]):
                (u, v), (nu, nv) = qs.s_zu_uv((s0 + s1) / 2)
                if sf.punkt(qs, e_, (u, v), (u - wand * nu, v - wand * nv), True, self.grenze)["begrenzt"]:
                    g.drawLine(self._bild(a, self.L - d0 if hinten else d0, s0),
                               self._bild(a, self.L - d1 if hinten else d1, s1))
        m = self.mantel
        if m.exakt:                     # Übergänge eben/Eckbogen der echten Außenhaut (Radiuslinien)
            g.setPen(QPen(FARBE_TEIL, 0.5, Qt.DotLine))
            for t_, art in m.radius_linien():
                if art == "radius":
                    s_ = m.s(t_)
                    g.drawLine(self._bild(a, self._d_bei(la, s_), s_),
                               self._bild(a, self.L - self._d_bei(lb, s_), s_))
        for i, (name, t0, t1) in enumerate(m.streifen()):
            s0, s1 = m.s(t0), m.s(t1)
            if i:
                g.setPen(QPen(FARBE_TEIL, 0.7, Qt.DashLine))     # Kante (Mitte des Eckbogens) bzw. Biegelinie
                g.drawLine(self._bild(a, self._d_bei(la, s0), s0), self._bild(a, self.L - self._d_bei(lb, s0), s0))
            p = self._bild(a, 0, (s0 + s1) / 2)
            g.setPen(FARBE_MASS)
            g.drawText(QRectF(4, p.y() - 8, LINKS - 12, 16), Qt.AlignRight | Qt.AlignVCenter, name)
            q = self._bild(a, self.L, s1)
            g.drawText(QRectF(q.x() + 6, (self._bild(a, 0, s0).y() + q.y()) / 2 - 8, RECHTS + 60, 16),
                       Qt.AlignLeft | Qt.AlignVCenter, rechnen.zahl(t1 - t0, 1))
        q = self._bild(a, self.L, qs.umfang)       # Umfang der Außenhaut (mit Eckradien) unter den Seitenbreiten
        g.setPen(FARBE_MASS)
        g.drawText(QRectF(q.x() + 6, q.y() + 2, RECHTS + 120, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   f"U {rechnen.zahl(m.umfang, 1)}")
        s_n = sk.naht_s(qs, self.naht)
        if s_n is not None:
            g.setPen(QPen(FARBE_NAHT, 1.6, Qt.DashDotLine))
            p0 = self._bild(a, self._d_bei(la, s_n), s_n)
            g.drawLine(p0, self._bild(a, self.L - self._d_bei(lb, s_n), s_n))
            g.drawText(QRectF(p0.x() + 4, p0.y() - 15, 40, 14), Qt.AlignLeft | Qt.AlignVCenter, "SN")

    def _biegezonen(self, g, a):
        """Biegerohr: je Biegung ein schraffiertes Band über die ganze Höhe der Ansicht, oben 'B1 90°'."""
        br = biegerohr.lesen(self.eingaben)
        if not br:
            return
        _, _, _, lo, hi = a
        for b in biegerohr.biegungen(br):
            p0, p1 = self._bild(a, b["x0"], lo), self._bild(a, b["x1"], hi)
            r = QRectF(p0, p1).normalized()
            g.setPen(QPen(FARBE_BIEGUNG, 0.8, Qt.DashLine))
            g.setBrush(QBrush(FARBE_BIEGUNG, Qt.BDiagPattern))
            g.drawRect(r)
            g.setBrush(Qt.NoBrush)
            g.setPen(FARBE_BIEGUNG)
            g.drawText(QRectF(r.left() - 30, r.top() - 15, r.width() + 60, 14), Qt.AlignCenter,
                       f"B{b['nr']} {rechnen.zahl(b['winkel'], 0)}°")

    @staticmethod
    def _d_bei(linie, s):
        return min(linie, key=lambda z: abs(z[0] - s))[1]

    def _text_zeichnen(self, g, a, d):
        """Text-Gravur als Schrift (Striche der Einstrich-Schrift, Patrick 25.10.2026) statt als Hüllrechteck; False,
        wenn es nichts zu zeichnen gibt (dann das Rechteck)."""
        from . import gravur_text
        e = d["eingabe"]
        zuege = gravur_text.linien(e.get("text"), _z(e.get("hoehe")))
        if not zuege:
            return False
        if _z(e.get("winkel")):
            zuege = gravur_text.gedreht(zuege, _z(e["winkel"]))
        zuege = [[(x, -y) for x, y in z] for z in zuege]       # Schrift aufrecht: y nach oben = quer nach oben
        qs = self.qs
        for z in zuege:
            if a[0] == "abw":
                s0 = sk.s_lage(qs, e)
                if s0 > qs.umfang:
                    s0 -= qs.umfang
                pts = [self._bild(a, d["x"] + dx, s0 + dq) for dx, dq in z]
            else:
                idx = 1 if a[0] == "oben" else 2
                pts = [self._bild(a, p[0], p[idx]) for p in sk.platzieren(qs, d, pts=z)[0]]
            g.drawPolyline(QPolygonF(pts))
        return True

    def _faktor_aussen(self, ein):
        """Abwicklung (Außenhaut) am Rundrohr: 2D-Konturen sind außen am Umfang um Außen-/Innenradius breiter als
        gezeichnet, weil die Innenkante maßhaltig ist (Patrick 26.10.2026); 3D eben und alles andere: 1,0."""
        qs = self.qs
        wand = getattr(qs, "wand", 0) or 0
        if not qs.r or not wand or wand >= qs.r or not sf.innen_2d(ein, self.eingaben):
            return 1.0
        return qs.r / (qs.r - wand)

    def _pruefen_orte(self, a):
        """[(QPointF oder None, Linie (QPointF, QPointF) oder None, Eintrag)] der unsicheren Merkmale."""
        out = []
        for m in self.pruefen:
            if m.get("s") is not None:
                out.append((self._bild(a, m["x"], m["s"]), None, m))
            else:
                out.append((None, (self._bild(a, m["x"], 0.0), self._bild(a, m["x"], self.qs.umfang)), m))
        return out

    def _pruefen_zeichnen(self, g, a):
        """P3.1: unsichere Merkmale aus dem STEP-Import gelb markieren (Konfidenz unter 90 %)."""
        g.save()
        for p, linie, _ in self._pruefen_orte(a):
            if p is not None:
                g.setPen(QPen(FARBE_PRUEFEN.darker(140), 1.2))
                g.setBrush(QBrush(FARBE_PRUEFEN))
                g.drawEllipse(p, 8, 8)
                g.setPen(QPen(stil.farbe_fest(design.Z_DUNKELBLAU), 1))
                g.drawText(QRectF(p.x() - 8, p.y() - 8, 16, 16), Qt.AlignCenter, "?")
            else:
                g.setPen(QPen(FARBE_PRUEFEN.darker(120), 2.0, Qt.DashLine))
                g.drawLine(*linie)
        g.restore()

    def pruefen_bei(self, pos):
        """Unsicheres Merkmal unter dem Mauszeiger (nur Abwicklung) oder None."""
        if self.modus != ABWICKLUNG or not self.pruefen:
            return None
        a = self._ansichten()[0]
        for p, linie, m in self._pruefen_orte(a):
            if p is not None and (p - pos).manhattanLength() <= 12:
                return m
            if linie is not None and abs(linie[0].x() - pos.x()) <= 4 and linie[0].y() <= pos.y() <= linie[1].y():
                return m
        return None

    # ------------------------------------------------------------------ P1 Griffe für Maße und Drehung
    def _griff_ort(self, a, d, g, wert=None, sichtbar=False):
        """Bildpunkt eines Griffs der Kontur d (erste der Zeile) in der Abwicklung und Mitte der Kontur.
        sichtbar=True: liegt der Griff über die Naht hinaus (außerhalb 0 … Umfang), beide Punkte um den Umfang auf
        die sichtbare Seite schieben, wie die Kontur dort gezeichnet wird."""
        e = d["eingabe"]
        qs = self.qs
        s0 = sk.s_lage(qs, e)
        if s0 > qs.umfang:
            s0 -= qs.umfang
        k = 1.0 if g.get("laengs") else self._faktor_aussen(e)
        dx, dq = g["punkt"]
        # quer der Kontur (dq) läuft in der Abwicklung mit s (skizze.s_lage, abwicklung.kontur_s)
        s = s0 + dq * k
        if sichtbar and qs.umfang and not 0.0 <= s <= qs.umfang:
            versatz = qs.umfang if s < 0.0 else -qs.umfang
            s, s0 = s + versatz, s0 + versatz
        return self._bild(a, d["x"] + dx, s), self._bild(a, d["x"], s0), k

    # ------------------------------------------------------------------ P3: Enden im Bild
    def _ende_ort(self, a, seite, s, d):
        """Bildpunkt der Stelle (s, d) auf der Schnittlinie des Endes seite (d ab der Spitze ins Teil; mit Nasen einer
        Steckverbindung liegt der Schnitt um ihre Länge weiter innen, wie skizze.ende_abwicklung)."""
        nasen = sk._nasen_abwicklung(self.qs, self.eingaben.get(seite) or {})
        d += nasen[0] if nasen else 0.0
        return self._bild(a, d if seite == "a" else self.L - d, s)

    def _enden_griffe_zeichnen(self, g, a):
        """P3: Griffe der Enden (ende_kern): Kreis = Gehrung bzw. Punkt der Freiform, Quadrat = Maß der Endkontur."""
        self._end_griffe = []
        z = self._ziehen
        if z and z.get("art") in ("kontur", "griff", "ecke"):
            return
        g.save()
        for seite in ("a", "b"):
            try:
                liste = ec.griffe(self.qs, self.eingaben.get(seite) or {})
            except (ValueError, TypeError, ZeroDivisionError, KeyError):
                continue
            for gr in liste:
                p = self._ende_ort(a, seite, gr["s"], gr["d"])
                self._end_griffe.append((p, seite, gr))
                g.setPen(QPen(FARBE_TEIL, 1.5) if gr["feld"] == "punkt" else QPen(QColor(Qt.white), 1.5))
                g.setBrush(QBrush(QColor(Qt.white) if gr["feld"] == "punkt" else FARBE_TEIL))
                if gr["feld"] == "winkel":
                    g.drawEllipse(p, 6.0, 6.0)
                elif gr["feld"] == "punkt":
                    g.drawEllipse(p, 4.0, 4.0)
                else:
                    g.drawRect(QRectF(p.x() - 4.5, p.y() - 4.5, 9, 9))
        if z and z.get("art") == "ende" and self.live:
            g.setPen(FARBE_MASS)
            g.setBrush(QBrush(QColor(Qt.white)))
            fm = g.fontMetrics()
            r = QRectF(z["jetzt"].x() + 14, z["jetzt"].y() + 10, fm.horizontalAdvance(self.live) + 10, 18)
            g.drawRect(r)
            g.drawText(r, Qt.AlignCenter, self.live)
        g.restore()

    def ende_griff_bei(self, pos):
        """Griff eines Endes unter dem Mauszeiger (P3) oder None: (Bildpunkt, Seite, Griff); der nächste."""
        kand = [((pos.x() - p.x()) ** 2 + (pos.y() - p.y()) ** 2, i, (p, s_, gr))
                for i, (p, s_, gr) in enumerate(self._end_griffe)
                if abs(p.x() - pos.x()) <= 7 and abs(p.y() - pos.y()) <= 7]
        return min(kand, key=lambda k_: (k_[0], k_[1]))[2] if kand else None

    def _ende_ziehen(self, z, pos, an=True):
        """Griff eines Endes gezogen: Mausweg in (s, d) umrechnen, das Ende sofort neu zeichnen."""
        sc = self.massstab()
        gr, seite, e0 = z["griff"], z["seite"], z["e0"]
        dx = (pos.x() - z["start"].x()) / sc
        d_neu = gr["d"] + (dx if seite == "a" else -dx)
        m = self.mantel
        s_neu = m.s(m.t(gr["s"]) + (pos.y() - z["start"].y()) / sc) % self.qs.umfang
        neu, self.live = ec.zug(self.qs, e0, gr, s_neu, d_neu, an)
        if "winkel" in neu and "winkel_h" not in neu:     # Gehrung (zweiachsig S2: Winkel über Höhe/Breite)
            self.eingaben[seite] = ec.gehrung_eingabe(self.qs, e0, neu["winkel"])
            neu = dict(neu, r_wert=e0.get("richtung"), r_start=sk._richtung(self.qs, e0))
        else:
            self.eingaben[seite] = dict(e0, **neu)
        z["neu"] = neu

    def ende_punkt_loeschen(self, x):
        """P3: Punkt der Freiform am Ende löschen (Rechtsklick). -> Fehlertext oder ""."""
        _, seite, gr = x
        k = ec.punkt_geloescht(self.eingaben.get(seite) or {}, gr["i"])
        if k is None:
            return "Mindestens 2 Punkte bleiben."
        self.ende_geaendert.emit(seite, dict(kontur=k))
        return ""

    def ende_punkt_einfuegen(self, pos):
        """P3: Doppelklick zwischen zwei Punkten einer Freiform am Ende: neuer Punkt in der Mitte (Form bleibt)."""
        for seite in ("a", "b"):
            pk = [(p, gr) for p, s_, gr in self._end_griffe if s_ == seite and gr["feld"] == "punkt"]
            pk.sort(key=lambda x: x[1]["s"])
            e_s = self.eingaben.get(seite) or {}
            strecken = [((p0, p1), (g0["s"] + g1["s"]) / 2) for (p0, g0), (p1, g1) in zip(pk, pk[1:])]
            naht = ec.naht_paar(self.qs, e_s, [(gr["s"], gr) for _, gr in pk]) if pk else None
            if naht:                    # über die Naht: letzter Punkt bis zum Rand s = Umfang, Rand s = 0 bis erster
                (_, gl), (_, gf), s_mitte = naht
                d_rand = gl["d"] + (gf["d"] - gl["d"]) * ((self.qs.umfang - gl["s"])
                                                         / max(gf["s"] + self.qs.umfang - gl["s"], 1e-9))
                a = self._ansichten()[0]
                strecken.append(((pk[-1][0], self._ende_ort(a, seite, self.qs.umfang, d_rand)), s_mitte))
                strecken.append(((self._ende_ort(a, seite, 0.0, d_rand), pk[0][0]), s_mitte))
            for (p0, p1), s_mitte in strecken:
                if _abstand_strecke(pos, p0, p1) <= 6:
                    k = ec.punkt_eingefuegt(self.qs, e_s, s_mitte)
                    if k:
                        self.ende_geaendert.emit(seite, dict(kontur=k))
                        return True
        return False

    def ende_bei(self, pos):
        """Ende, dessen Schnittlinie unter dem Mauszeiger liegt ("a"/"b") oder None (Abwicklung)."""
        if self.modus != ABWICKLUNG:
            return None
        a = self._ansichten()[0]
        m, sc = self.mantel, self.massstab()
        t = (pos.y() - a[2]) / sc + m.t(a[3])
        if not 0 <= t <= m.umfang:
            return None
        s = m.s(t)
        for seite in ("a", "b"):
            linie = sk.ende_abwicklung(self.qs, self.eingaben.get(seite) or {})
            p = self._bild(a, self._d_bei(linie, s) if seite == "a" else self.L - self._d_bei(linie, s), s)
            if abs(p.x() - pos.x()) <= 8:
                return seite
        return None

    def ende_menue(self, seite, pos_global):
        """Rechtsklick auf die Schnittlinie eines Endes: „In Freiform-Ende umwandeln“ (P3)."""
        from PySide6.QtWidgets import QMenu
        e = self.eingaben.get(seite) or {}
        if not ec.frei_moeglich(self.qs, e):
            return False
        m = QMenu(self)
        a_ = m.addAction(f"Ende {seite.upper()} in Freiform-Ende umwandeln")
        a_.setToolTip("Verlauf als Punkte (Freiform Abwicklung), danach jeden Punkt im Bild ziehen")
        if m.exec(pos_global) is a_:
            self.frei_umwandeln(seite)
        return True

    def frei_umwandeln(self, seite):
        """Ende seite als Freiform Abwicklung übernehmen. -> (Abweichung, "") bzw. (None, Fehlertext)."""
        neu, ab = ec.frei_aus(self.qs, self.eingaben.get(seite) or {})
        if neu is None:
            return None, ab
        self.ende_geaendert.emit(seite, neu)
        return ab, ""

    def _griffe_zeichnen(self, g, a):
        """P1: Griffe der gewählten Kontur (griff_kern): Quadrat je Maß, Kreis für die Drehung, Raute für die Teilung;
        beim Ziehen das Maß am Mauszeiger."""
        self._griffe = []
        if self.markiert is None or (self._ziehen and self._ziehen.get("art") == "kontur"):
            return
        lg = [d for d in self.lagen() if d["zeile"] == self.markiert]
        if not lg:
            return
        d = min(lg, key=lambda x: x["nr"])
        try:
            liste = gk.griffe(d["eingabe"])
            # P2: Eckpunkte von Polygon und Sonderkontur direkt im Bild
            liste += [dict(feld="ecke", i=i, punkt=c, name=f"Punkt {i + 1}")
                      for i, c in enumerate(pkern.ecken(d["eingabe"]))]
        except (ValueError, TypeError, ZeroDivisionError):
            return
        g.save()
        z = self._ziehen
        if z and z.get("art") == "ecke":
            self._ursprung_zeichnen(g, a, d["zeile"])
        for gr in liste:
            p, m, k = self._griff_ort(a, d, gr, sichtbar=True)
            self._griffe.append((p, gr, d, m, k))
            if gr["feld"] == "drehung":
                g.setPen(QPen(FARBE_WAHL, 1.0, Qt.DashLine))
                g.drawLine(m, p)
                g.setPen(QPen(QColor(Qt.white), 1.5))
                g.setBrush(QBrush(FARBE_WAHL))
                g.drawEllipse(p, 5.5, 5.5)
            elif gr["feld"] == "ecke":
                g.setPen(QPen(FARBE_WAHL, 1.5))
                g.setBrush(QBrush(QColor(Qt.white)))
                g.drawEllipse(p, 4.0, 4.0)
            elif gr["feld"] == "abstand":
                g.setPen(QPen(QColor(Qt.white), 1.5))
                g.setBrush(QBrush(FARBE_HOVER))
                g.drawPolygon(QPolygonF([QPointF(p.x(), p.y() - 6), QPointF(p.x() + 6, p.y()),
                                         QPointF(p.x(), p.y() + 6), QPointF(p.x() - 6, p.y())]))
            else:
                g.setPen(QPen(QColor(Qt.white), 1.5))
                g.setBrush(QBrush(FARBE_WAHL))
                g.drawRect(QRectF(p.x() - 4.5, p.y() - 4.5, 9, 9))
        if z and z.get("art") in ("griff", "ecke") and self.live:
            g.setPen(FARBE_MASS)
            g.setBrush(QBrush(QColor(Qt.white)))
            fm = g.fontMetrics()
            r = QRectF(z["jetzt"].x() + 14, z["jetzt"].y() + 10, fm.horizontalAdvance(self.live) + 10, 18)
            g.drawRect(r)
            g.drawText(r, Qt.AlignCenter, self.live)
        g.restore()

    def griff_bei(self, pos):
        """Griff unter dem Mauszeiger (P1) oder None: (Bildpunkt, Griff, Lage, Mitte, Faktor quer). Liegen mehrere
        nah beieinander (kleine Kontur, Eckpunkte), der nächste; näher an der Konturmitte gilt Verschieben."""
        kand = []
        for i, x in enumerate(self._griffe):
            p, m = x[0], x[3]
            if abs(p.x() - pos.x()) <= 7 and abs(p.y() - pos.y()) <= 7:
                ab = (pos.x() - p.x()) ** 2 + (pos.y() - p.y()) ** 2
                if (pos.x() - m.x()) ** 2 + (pos.y() - m.y()) ** 2 < ab:
                    continue            # kleine Kontur: an der Mitte gilt Verschieben, nicht der Griff
                kand.append((ab, i, x))
        return min(kand, key=lambda k_: (k_[0], k_[1]))[2] if kand else None

    def _griff_wert(self, z, pos, an=True):
        """Neuer Wert des gezogenen Griffs aus der Mausposition."""
        gr, d = z["griff"], z["lage"]
        if gr["feld"] == "drehung":
            s = self.massstab()
            dx = (pos.x() - z["mitte"].x()) / s
            dq = (pos.y() - z["mitte"].y()) / s / (z["k"] or 1.0)      # s (= quer der Kontur) nach unten
            return gk.drehung_neu(d["eingabe"], (dx, dq), an)
        a = self._ansichten()[0]
        ux, uq = gr["richtung"]
        p0, _, k = self._griff_ort(a, d, gr)
        e_ = dict(gr, punkt=(gr["punkt"][0] + ux, gr["punkt"][1] + uq))
        p1, _, _ = self._griff_ort(a, d, e_)
        rx, ry = p1.x() - p0.x(), p1.y() - p0.y()
        lg2 = rx * rx + ry * ry
        dm = pos - z["start"]
        mm = 0.0 if lg2 < 1e-9 else (dm.x() * rx + dm.y() * ry) / lg2
        return gk.wert_neu(gr, mm, an)

    def _griff_anwenden(self, z, wert):
        zeile = z["lage"]["zeile"]
        neu = gk.aenderung(z["griff"], wert)
        z["neu"] = neu
        e = self.eingaben["konturen"][zeile]
        for k_, v in neu.items():
            if v is None:
                e.pop(k_, None)
            else:
                e[k_] = v
        self.live = gk.text(z["griff"], wert)

    def _ursprung_zeichnen(self, g, a, zeile):
        """P2: Kontur der Zeile wie importiert grau gestrichelt unter der bearbeiteten (beim Ziehen eines Punkts)."""
        alt = self._ursprung_zeile(zeile)
        if alt is None:
            return
        g.save()
        g.setPen(QPen(FARBE_ORIGINAL, 1.1, Qt.DashLine))
        g.setBrush(Qt.NoBrush)
        for d in sk.lagen([alt], self.L, self.qs)[:1]:
            try:
                xs = self._abw_kontur(dict(d, zeile=zeile), dict(self.ursprung, konturen=[alt]))
            except (ValueError, TypeError, ZeroDivisionError, KeyError):
                continue
            if len(xs) >= 2:
                g.drawPolygon(QPolygonF([self._bild(a, x_, s_) for x_, s_ in xs]))
        g.restore()

    def _ursprung_zeile(self, zeile):
        """Konturzeile wie importiert, wenn sie als Vergleich passt (punkt_kern.ursprung_passt), sonst None."""
        ko = (self.ursprung or {}).get("konturen") or []
        jetzt = (self.eingaben.get("konturen") or [])
        if not 0 <= zeile < min(len(ko), len(jetzt)) or not pkern.ursprung_passt(jetzt[zeile], ko[zeile]):
            return None
        return ko[zeile]

    def _lokal(self, d, pos):
        """Bildpunkt pos -> Kontur-Koordinaten (dx längs, dq quer um die Mitte) der Kontur d in der Abwicklung."""
        a = self._ansichten()[0]
        m = self._griff_ort(a, d, dict(punkt=(0.0, 0.0)))[0]
        ex = self._griff_ort(a, d, dict(punkt=(1.0, 0.0)))[0] - m
        eq = self._griff_ort(a, d, dict(punkt=(0.0, 1.0)))[0] - m
        det = ex.x() * eq.y() - ex.y() * eq.x()
        if abs(det) < 1e-12:
            return 0.0, 0.0
        px, py = pos.x() - m.x(), pos.y() - m.y()
        return (px * eq.y() - py * eq.x()) / det, (ex.x() * py - ex.y() * px) / det

    def _ecke_setzen(self, zeile, e0, neu):
        """Änderung neu (punkt_kern) auf die Konturzeile ausgehend vom Stand e0 legen (live, ohne Rechnung)."""
        e = self.eingaben["konturen"][zeile]
        e.clear()
        e.update(e0)
        for k_, v in neu.items():
            if v is None:
                e.pop(k_, None)
            else:
                e[k_] = v

    def _ecke_ziehen(self, z, pos, an=True):
        """P2: Eckpunkt gezogen -> Eckpunkte, Lage, Text (mit Abweichung zum Original)."""
        gr, d = z["griff"], z["lage"]
        s = self.massstab()
        p0 = gr["punkt"]
        p = (p0[0] + (pos.x() - z["start"].x()) / s, p0[1] + (pos.y() - z["start"].y()) / s / (z["k"] or 1.0))
        neu, text_ = pkern.zug_neu(self.qs, z["e0"], gr["i"], p, self.L, an)
        if neu is None:
            self.live = text_
            return
        self._ecke_setzen(d["zeile"], z["e0"], neu)
        z["neu"] = neu
        alt = self._ursprung_zeile(d["zeile"])
        ab = pkern.abweichung_eingaben(self.qs, self.eingaben["konturen"][d["zeile"]], alt) if alt else None
        self.live = text_ + (f" · Abweichung zur STEP max {rechnen.zahl(ab, 2)} mm" if ab is not None else "")

    def ecke_loeschen(self, x):
        """P2: Eckpunkt (Griff x) löschen; mindestens 3 bleiben. -> Fehlertext oder ""."""
        gr, d = x[1], x[2]
        zeile = d["zeile"]
        e0 = dict(self.eingaben["konturen"][zeile])
        if len(pkern.punkte_von(e0)) <= 3:
            return "Mindestens 3 Eckpunkte bleiben."
        return self._ecke_uebernehmen(zeile, e0, pkern.geloescht(e0, gr["i"]))

    def ecke_einfuegen(self, d, pos):
        """P2: Doppelklick auf eine Kante der gewählten Kontur: Punkt in ihrer Mitte einfügen. -> True, wenn
        eingefügt."""
        e0 = dict(d["eingabe"])
        s = self.massstab()
        i = pkern.kante_bei(e0, self._lokal(d, pos), 6.0 / max(s, 1e-6))
        if i is None:
            return False
        pk, _ = pkern.eingefuegt(e0, i)
        return self._ecke_uebernehmen(d["zeile"], e0, pk) == ""

    def _ecke_uebernehmen(self, zeile, e0, pk):
        res, f = pkern.aenderung(e0, pk)
        if res is None:
            return f
        neu, dx, dq = res
        neu.update(pkern.lage(self.qs, e0, dx, dq, self.L))
        self._ecke_setzen(zeile, e0, neu)
        self.verschoben.emit(zeile, neu)
        self.update()
        return ""

    def griff_bearbeiten(self, x):
        """Doppelklick auf einen Griff: Eingabefeld an der Stelle (Enter übernimmt, Esc bricht ab, Rechnungen gehen)."""
        from .rechenfeld import RechenFeld
        p, gr, d = x[0], x[1], x[2]
        f = RechenFeld(gr["wert"], dict(L=self.L), einheit="°" if gr["feld"] == "drehung" else "mm", parent=self)
        f.setFixedWidth(90)
        f.setToolTip(f"{gr['name']} der Kontur (Zeile {d['zeile'] + 1}); Enter übernimmt, Esc bricht ab")
        f.move(int(p.x() + 8), int(p.y() - 10))
        f.selectAll()
        f.show()
        f.setFocus()
        self._feld = f

        def fertig(wert):
            if wert is not None:
                w = float(wert) % 360.0 if gr["feld"] == "drehung" else max(float(wert), gr.get("lo") or 0.0)
                if gr["feld"] != "drehung" and gr.get("hi") is not None:
                    w = min(w, gr["hi"])
                self.verschoben.emit(d["zeile"], gk.aenderung(gr, round(w, 3)))
            f.deleteLater()
            self._feld = None
        f.wert_geaendert.connect(fertig)
        return f

    def folge_setzen(self, schritte=None, aktuell=None):
        """P4: Schneidfolge in der Abwicklung zeigen (schritte = abwicklung.folge_2d, aktuell = Index des Schritts,
        None = alle mit Nummern); ohne Argumente aus. Nur Anzeige."""
        schritte = list(schritte or ())
        if schritte != self.folge or aktuell != self.folge_akt:
            self.folge, self.folge_akt = schritte, aktuell
            self.update()

    def verschneidung_setzen(self, liste=None):
        """P3.2: Verschneidungen mit den Nachbarrohren des Satzes zeigen (verschneidung.kurven); ohne Argument aus."""
        liste = list(liste or ())
        if liste != self.verschneidung:
            self.verschneidung = liste
            self.update()

    def _verschneidung_zeichnen(self, g, a):
        """P3.2: Verschneidungslinien gestrichelt violett, am Anfang jeder Linie der Name des Nachbarrohrs. Nur
        Anzeige (Konturen und Enden bleiben, wie sie sind)."""
        f = stil.farbe(design.Z_VERSCHNEIDUNG)
        oben_, unten_ = self._bild(a, 0, 0), self._bild(a, self.L, self.qs.umfang)
        g.save()
        g.setClipRect(QRectF(0, oben_.y() - 1, self.width(), unten_.y() - oben_.y() + 2))
        g.setBrush(Qt.NoBrush)
        fm = g.fontMetrics()
        for k in self.verschneidung:
            g.setPen(QPen(f, 2.0, Qt.DashLine, Qt.RoundCap))
            for z in k["zuege"]:
                if len(z) >= 2:
                    g.drawPolyline(QPolygonF([self._bild(a, x_, s_) for x_, s_ in z]))
            lang = max(k["zuege"], key=len, default=None)
            if lang:
                p = self._bild(a, *lang[len(lang) // 2])
                t = k["name"]
                g.setPen(QPen(f, 1.0))
                dx = -fm.horizontalAdvance(t) - 6 if k.get("ende") == "B" else 6
                g.drawText(QPointF(p.x() + dx, p.y() - 4), t)
        g.restore()

    def _folge_kontur(self, x, lagen):
        """Rand der Kontur eines Schritts genau wie in der Abwicklung gezeichnet ([(x, s)] oder None): die Lage mit
        derselben Zeile, deren Mitte der Mitte des Schritts am nächsten liegt (Anzahl > 1: jede Kontur einzeln)."""
        mid = x["mid"]
        if x["trenn"] or not mid.startswith("kontur:") or x["mitte"] is None:
            return None
        try:
            zeile = int(mid.split(":")[1])
        except ValueError:
            return None
        u, beste = self.qs.umfang or 1.0, None
        for d in lagen:
            if d["zeile"] != zeile:
                continue
            try:
                xs = self._abw_kontur(d)
            except (ValueError, TypeError, ZeroDivisionError, KeyError):
                continue
            if len(xs) < 2:
                continue
            mx, ms = sum(p[0] for p in xs) / len(xs), sum(p[1] for p in xs) / len(xs)
            ds = abs(ms - x["mitte"][1])
            ds = min(ds, abs(u - ds)) if not sk._offen(self.qs) else ds
            ab_ = math.hypot(mx - x["mitte"][0], ds)
            if beste is None or ab_ < beste[0]:
                beste = (ab_, xs)
        return beste[1] if beste else None

    def _folge_zeichnen(self, g, a):
        """P4: Schneidfolge über der Abwicklung wie im 3D: geschnittene Schritte grau, der aktuelle dick orange, die
        übrigen blau; Einstich grüner Punkt, Anfahrweg, Mikrostege gelb, Abfallschnitte rot gestrichelt, Leerweg
        gestrichelt (violett, wenn der Kopf hebt), Nummer im Kreis. Konturen und Enden genau wie gezeichnet."""
        from .ansicht3d import (FOLGE_AKTUELL, FOLGE_FERTIG, FOLGE_HUB, FOLGE_LEER, FOLGE_OFFEN, FOLGE_START,
                                FOLGE_STEG, FOLGE_ZERTEILT)    # dieselben Farben wie die Schneidvorschau im 3D
        qs, akt, lagen = self.qs, self.folge_akt, self.lagen()
        e_a, e_b = self.eingaben.get("a") or {}, self.eingaben.get("b") or {}
        enden = {"ende:a": [[(d, s) for s, d in sk.ende_abwicklung(qs, e_a)]],
                 "ende:b": [[(self.L - d, s) for s, d in sk.ende_abwicklung(qs, e_b)]]}
        oben_, unten_ = self._bild(a, 0, 0), self._bild(a, self.L, qs.umfang)
        g.save()
        g.setClipRect(QRectF(0, oben_.y() - 1, self.width(), unten_.y() - oben_.y() + 2))
        g.setBrush(Qt.NoBrush)
        for i, x in enumerate(self.folge):
            if akt is None:
                f, w = FOLGE_OFFEN, 2.5
            elif i < akt:
                f, w = FOLGE_FERTIG, 2.5
            elif i == akt:
                f, w = FOLGE_AKTUELL, 4.5
            else:
                f, w = FOLGE_OFFEN, 1.5
            g.setPen(QPen(f, w, Qt.SolidLine, Qt.RoundCap))
            rand = None if x["trenn"] else enden.get(x["mid"]) or None
            xs = self._folge_kontur(x, lagen)
            if xs:
                for k_ in ([-1, 0, 1] if not sk._offen(qs) else [0]):
                    g.drawPolygon(QPolygonF([self._bild(a, x_, s_ + k_ * qs.umfang) for x_, s_ in xs]))
            else:
                for z in rand or x["zuege"]:
                    g.drawPolyline(QPolygonF([self._bild(a, x_, s_) for x_, s_ in z]))
        bis = len(self.folge) if akt is None else akt + 1
        for v, n in zip(self.folge[:bis], self.folge[1:bis]):    # Leerweg von Einstich zu Einstich
            hub = n.get("hub") in ("sprung", "drehen")
            g.setPen(QPen(FOLGE_HUB if hub else FOLGE_LEER, 2.0 if hub else 1.3, Qt.DashLine))
            for z in abw.leerweg_2d(qs, v.get("weiter") or v["start"], n["start"]):
                g.drawLine(self._bild(a, *z[0]), self._bild(a, *z[1]))
        fm = g.fontMetrics()
        for i, x in enumerate(self.folge):
            if akt is not None and i > akt:
                continue
            for st in x["stege"]:           # Steg: gelber Balken, Raute in der Mitte (sichtbar, auch wenn schmal)
                q = [self._bild(a, x_, s_) for x_, s_ in st]
                g.setPen(QPen(FOLGE_STEG, 6.0, Qt.SolidLine, Qt.FlatCap))
                g.drawPolyline(QPolygonF(q))
                m = q[len(q) // 2]
                g.setPen(QPen(FOLGE_STEG.darker(170), 1.0))
                g.setBrush(QBrush(FOLGE_STEG))
                g.drawPolygon(QPolygonF([QPointF(m.x(), m.y() - 5), QPointF(m.x() + 5, m.y()),
                                         QPointF(m.x(), m.y() + 5), QPointF(m.x() - 5, m.y())]))
                g.setBrush(Qt.NoBrush)
            for z in x["schnitte"] if not x["trenn"] else ():
                g.setPen(QPen(FOLGE_ZERTEILT, 2.5, Qt.DashLine))
                g.drawPolyline(QPolygonF([self._bild(a, x_, s_) for x_, s_ in z]))
            if x["start"] is None:
                continue
            s0 = self._bild(a, *x["start"])
            if x["anfahrt"]:            # über die Naht geteilt wie der Leerweg
                pa = self._bild(a, *x["anfahrt"][0])
                g.setPen(QPen(FOLGE_START, 2.0))
                g.setBrush(Qt.NoBrush)
                for z in abw.leerweg_2d(qs, x["anfahrt"][0], x["anfahrt"][1]):
                    g.drawLine(self._bild(a, *z[0]), self._bild(a, *z[1]))
                g.drawEllipse(pa, 3.5, 3.5)
            g.setPen(QPen(QColor(Qt.white), 1.5))
            g.setBrush(QBrush(FOLGE_ZERTEILT if x["trenn"] else FOLGE_START))
            g.drawEllipse(s0, 4.5, 4.5)
            if akt is None or i == akt or len(self.folge) <= 30:
                t = str(x["nr"])
                r = max(8.0, fm.horizontalAdvance(t) / 2 + 4)
                m = QPointF(s0.x() + 8 + r, s0.y() - 8 - r)
                g.setPen(QPen(FOLGE_AKTUELL if i == akt else FOLGE_OFFEN, 1.2))
                g.setBrush(QBrush(QColor(Qt.white)))
                g.drawEllipse(m, r, r)
                g.drawText(QRectF(m.x() - r, m.y() - r, 2 * r, 2 * r), Qt.AlignCenter, t)
            g.setBrush(Qt.NoBrush)
        g.restore()

    def _original_zeichnen(self, g, a):
        """P6.3 Original gegen bearbeitet: Konturen wie importiert gestrichelt grau über der Abwicklung."""
        g.save()
        g.setPen(QPen(FARBE_ORIGINAL, 1.1, Qt.DashLine))
        g.setBrush(Qt.NoBrush)
        for d in sk.lagen(self.original.get("konturen"), self.L, self.qs):
            try:
                xs = self._abw_kontur(d, self.original)
            except (ValueError, TypeError, ZeroDivisionError, KeyError):
                continue
            if len(xs) >= 2:
                g.drawPolygon(QPolygonF([self._bild(a, x_, s_) for x_, s_ in xs]))
        g.restore()

    def _abw_kontur(self, d, eingaben=None):
        """Rand einer Kontur in der Abwicklung als [(x, s)], Mitte im Streifen 0 … Umfang: geschnittene Konturen
        genau wie im 3D und im Schnittkörper (abwicklung.kontur_s: 2D innen maßhaltig, 3D eben am Eckradius), sonst
        (Gravur, Mündung zum Ende, ohne Ring) wie gezeichnet."""
        qs, e = self.qs, d["eingabe"]
        s0 = sk.s_lage(qs, e)
        if s0 > qs.umfang:
            s0 -= qs.umfang
        if not e.get("muendung"):
            ring = getattr(self, "_ring", None)
            if ring is None or ring[0] is not qs:
                ring = self._ring = (qs, abw.ringe(qs))
            xs = abw.kontur_s(qs, d, self.eingaben if eingaben is None else eingaben, ring[1])
            if xs:
                versatz = qs.umfang * round((sk.s_lage(qs, e) - s0) / qs.umfang) if qs.umfang else 0.0
                return [(x_, s_ - versatz) for x_, s_ in xs]
        umr = sk.umriss_kontur(e) or [(0.0, 0.0)]
        k_aussen = self._faktor_aussen(e)
        if k_aussen != 1.0:             # 2D am Rundrohr: außen breiter als gezeichnet (Innenkante maßhaltig)
            umr = [(dx, dq * k_aussen) for dx, dq in umr]
        return [(d["x"] + dx, s0 + dq) for dx, dq in umr]

    def _konturen(self, g, a, lagen):
        qs = self.qs
        for d in lagen:
            begrenzt = False
            pts3, n = sk.platzieren(qs, d)
            if a[0] == "abw":
                xs = self._abw_kontur(d)
                poly = QPolygonF([self._bild(a, x_, s_) for x_, s_ in xs])
                sicht = 1.0
                ss = [s_ for _, s_ in xs]
                if min(ss) < -0.5 or max(ss) > qs.umfang + 0.5:
                    # über die Naht der Abwicklung: auf beiden Seiten zeichnen, auf den Streifen begrenzt
                    g.save()
                    oben_, unten_ = self._bild(a, 0, 0), self._bild(a, self.L, qs.umfang)
                    g.setClipRect(QRectF(0, oben_.y(), self.width(), unten_.y() - oben_.y()))
                    farbe = FARBE_GRAVUR if d["art"] in GRAVUREN else FARBE_KONTUR
                    g.setPen(QPen(farbe, 1.3))
                    g.setBrush(QBrush(stil.farbe("#FFFFFF")) if d["art"] not in NUR_MARKE else Qt.NoBrush)
                    for k_ in (-1, 1):
                        g.drawPolygon(QPolygonF([self._bild(a, x_, s_ + k_ * qs.umfang) for x_, s_ in xs]))
                    begrenzt = True             # die Kontur selbst auch nur im Streifen
            else:
                idx = 1 if a[0] == "oben" else 2
                poly = QPolygonF([self._bild(a, p[0], p[idx]) for p in pts3])
                if d["eingabe"].get("umriss") and not self.qs.r:    # über mehrere Flächen: nur sichtbare Teile
                    ns = sk.normalen(self.qs, d)
                    sicht = max(sk.sichtbar(x, a[0]) for x in ns)
                    if sicht < 0.12:
                        continue
                    wahl = d["zeile"] == self.markiert and not self.druck
                    farbe = FARBE_WAHL if wahl else FARBE_GRAVUR if d["art"] in GRAVUREN else FARBE_KONTUR
                    if not wahl and d["zeile"] == self.hover and self.hover is not None and not self.druck:
                        farbe = FARBE_HOVER
                    g.setPen(QPen(farbe, 2.2 if wahl else 1.3))
                    i_m = sk.muendung_ende(d["eingabe"], sk.umriss_kontur(d["eingabe"]))
                    for i in range(len(pts3)):
                        j = (i + 1) % len(pts3)
                        if i_m is not None and i >= i_m:
                            break               # Ausflug eines Endes: zur Mündung hin offen
                        if min(sk.sichtbar(ns[i], a[0]), sk.sichtbar(ns[j], a[0])) >= -0.01:
                            g.drawLine(poly[i], poly[j])
                    r = poly.boundingRect()
                    if d["nr"] == 0:
                        g.drawText(QRectF(r.right() + 3, r.top() - 14, 220, 14), Qt.AlignLeft | Qt.AlignVCenter,
                                   sk.kurz(d["eingabe"]))
                    self.treffer.append((poly, d, a))
                    continue
                sicht = sk.sichtbar(n, a[0])
                if abs(sicht) < 0.12:
                    continue                # Fläche von der Kante gesehen
            wahl = d["zeile"] == self.markiert and not self.druck
            farbe = FARBE_WAHL if wahl else FARBE_GRAVUR if d["art"] in GRAVUREN else FARBE_KONTUR
            if not wahl and d["zeile"] == self.hover and self.hover is not None and not self.druck:
                farbe = FARBE_HOVER
            if d.get("verteilt"):
                farbe = QColor(farbe).lighter(135)
            stift = QPen(farbe, 2.2 if wahl else 1.3, Qt.SolidLine if sicht > 0 else Qt.DashLine)
            g.setPen(stift)
            if a[0] == "abw" and d["art"] not in NUR_MARKE:
                g.setBrush(QBrush(stil.farbe("#FFFFFF")))     # Abwicklung: Kontur ausgeschnitten (Patrick 25.10.2026), Grund scheint durch
            else:
                g.setBrush(QBrush(QColor(farbe.red(), farbe.green(), farbe.blue(), 40)) if sicht > 0 and
                           d["art"] not in GRAVUREN else Qt.NoBrush)
            r = poly.boundingRect()
            if r.width() < 3 and r.height() < 3:
                g.drawEllipse(r.center(), 2.5, 2.5)
            elif d["eingabe"].get("muendung") and sk.muendung_ende(d["eingabe"], sk.umriss_kontur(d["eingabe"])):
                i_m = sk.muendung_ende(d["eingabe"], sk.umriss_kontur(d["eingabe"]))
                stift_ = g.pen()
                g.setPen(Qt.NoPen)
                g.drawPolygon(poly)             # Fläche ganz, Linie zur Mündung hin offen (wie in der STEP)
                g.setPen(stift_)
                g.drawPolyline(QPolygonF([poly[i] for i in range(min(i_m + 1, poly.size()))]))
            elif not (d["art"] == sw.TEXT_GRAVUR and self._text_zeichnen(g, a, d)):
                g.drawPolygon(poly)
            if begrenzt:
                g.restore()
            e = d["eingabe"]
            if e.get("art") == "Senkung" and _z(e.get("D")) > _z(e.get("d")) > 0:      # Senk-Ø dünn
                f, c = _z(e.get("D")) / _z(e.get("d")), r.center()
                g.setPen(QPen(farbe, 0.8, Qt.DotLine))
                g.setBrush(Qt.NoBrush)
                g.drawPolygon(QPolygonF([c + (pt - c) * f for pt in poly]))
            g.setBrush(Qt.NoBrush)
            if d["nr"] == 0 and sicht > 0:       # Maß an die erste Kontur der Zeile (Muster: Anzahl ×)
                n = int(_z(e.get("anzahl")) or 1)
                g.setPen(farbe)
                g.drawText(QRectF(r.right() + 3, r.top() - 14, 220, 14), Qt.AlignLeft | Qt.AlignVCenter,
                           (f"{n} × " if n > 1 else "") + sk.kurz(e))
            self.treffer.append((poly, d, a))

    def _bemassung(self, g, ansichten, lagen):
        oben, unten = ansichten[0], ansichten[-1]
        y_ende = max(self._bild(unten, 0, unten[3]).y(), self._bild(unten, 0, unten[4]).y())
        y = y_ende + 22
        x0, x1 = self._bild(unten, 0, 0).x(), self._bild(unten, self.L, 0).x()
        g.setPen(QPen(FARBE_MASS, 0.8))
        g.drawLine(QPointF(x0, y_ende + 4), QPointF(x0, y + 4))
        g.drawLine(QPointF(x1, y_ende + 4), QPointF(x1, y + 4))
        g.drawLine(QPointF(x0, y), QPointF(x1, y))
        for x, r in ((x0, 1), (x1, -1)):
            g.drawLine(QPointF(x, y), QPointF(x + 7 * r, y - 3))
            g.drawLine(QPointF(x, y), QPointF(x + 7 * r, y + 3))
        g.drawText(QRectF(x0, y + 1, max(x1 - x0, 80), 16), Qt.AlignHCenter, f"{rechnen.zahl(self.L, 1)} mm")
        # Lage der Konturen ab Anfang: Maßzahlen über der oberen Ansicht (nur angegebene Lagen, verteilt grau)
        y_top = min(self._bild(oben, 0, oben[3]).y(), self._bild(oben, 0, oben[4]).y())
        werte = sorted({round(d["x"], 1): d.get("verteilt", False) for d in lagen}.items())
        letzte = -1e9
        for x, verteilt in werte:
            px = self._bild(oben, x, 0).x()
            g.setPen(QPen(FARBE_MASS if not verteilt else stil.farbe("#A0A0A0"), 0.6, Qt.DotLine))
            g.drawLine(QPointF(px, y_top - 2), QPointF(px, y_top - 10))
            if px - letzte >= 14:
                g.save()
                g.translate(px + 4, y_top - 12)
                g.rotate(-90)
                g.setPen(FARBE_MASS if not verteilt else stil.farbe("#A0A0A0"))
                g.drawText(QRectF(0, -12, 40, 14), Qt.AlignLeft | Qt.AlignVCenter, rechnen.zahl(x, 1))
                g.restore()
                letzte = px

    def _ansicht_a(self, g, lagen):
        """Ansicht von A (Querschnitt) oben rechts mit Flächennamen und der Lage der Konturen."""
        qs = self.qs
        box = QRectF(self.width() - EINSATZ - 6, OBEN - 26, EINSATZ, EINSATZ)
        g.setPen(QPen(stil.farbe("#D0D7E2"), 1))
        g.setBrush(QBrush(stil.farbe("#FFFFFF")))
        g.drawRect(box)
        m = min((box.width() - 130) / max(qs.B, 1e-6), (box.height() - 80) / max(qs.H, 1e-6))
        c = box.center() - QPointF(0, 6)

        def p(u, v):
            return QPointF(c.x() + u * m, c.y() - v * m)
        pfad = QPainterPath()
        for poly in qs.umriss_rund():
            pfad.addPolygon(QPolygonF([p(u, v) for u, v in poly] + [p(*poly[0])]))
        pfad.setFillRule(Qt.OddEvenFill)
        g.setPen(QPen(FARBE_TEIL, 1.2))
        g.setBrush(QBrush(FARBE_SCHNITT))
        g.drawPath(pfad)
        g.setPen(FARBE_MASS)
        if qs.r:
            marken = [(f"{w:g}° " + t.split(" ")[0], (math.sin(math.radians(w)), math.cos(math.radians(w))), w)
                      for t, w in sk.RUND_SEITEN.items()]
            for name, (nu, nv), _ in marken:
                self._marke(g, p(nu * (qs.r + 5 / m), nv * (qs.r + 5 / m)), (nu, nv), name)
        else:
            for f in qs.flaechen:
                self._marke(g, p(f.mitte[0] + f.n[0] * 5 / m, f.mitte[1] + f.n[1] * 5 / m), f.n,
                            sk.seite_anzeige(qs, f.name).replace("Flansch ", "Fl. ").replace("Schenkel ", "Schenkel\u00a0"))
        g.setPen(QPen(FARBE_KONTUR, 1))
        g.setBrush(QBrush(FARBE_KONTUR))
        for d in lagen:
            pts3, _ = sk.platzieren(qs, d)
            u = sum(x[1] for x in pts3) / len(pts3)
            v = sum(x[2] for x in pts3) / len(pts3)
            g.drawEllipse(p(u, v), 2.5, 2.5)
        pt = sk.naht_punkt(qs, self.naht)
        if pt is not None:
            g.setPen(QPen(FARBE_NAHT, 1))
            g.setBrush(QBrush(FARBE_NAHT))
            q = p(*pt)
            g.drawEllipse(q, 4, 4)
            g.drawText(QRectF(q.x() - 30, q.y() - 8, 26, 16), Qt.AlignRight | Qt.AlignVCenter, "SN")
        g.setPen(FARBE_MASS)
        g.setBrush(Qt.NoBrush)
        g.drawText(QRectF(box.x() + 4, box.bottom() - 15, box.width() - 8, 14), Qt.AlignCenter,
                   f"Ansicht von A · {rechnen.zahl(qs.B, 1)} × {rechnen.zahl(qs.H, 1)}" if not qs.r else
                   f"Ansicht von A · Ø {rechnen.zahl(qs.B, 1)}")

    @staticmethod
    def _marke(g, q, n, text):
        """Beschriftung neben einem Punkt, von der Fläche weg (Normale n)."""
        if n[0] > 0.5:
            g.drawText(QRectF(q.x(), q.y() - 7, 70, 14), Qt.AlignLeft | Qt.AlignVCenter, text)
        elif n[0] < -0.5:
            g.drawText(QRectF(q.x() - 70, q.y() - 7, 70, 14), Qt.AlignRight | Qt.AlignVCenter, text)
        elif n[1] > 0:
            g.drawText(QRectF(q.x() - 40, q.y() - 15, 80, 14), Qt.AlignCenter, text)
        else:
            g.drawText(QRectF(q.x() - 40, q.y() + 1, 80, 14), Qt.AlignCenter, text)

    def hoehe_fuer(self, breite, modus=ANSICHTEN):
        """Höhe [px], bei der die Skizze in der Breite breite den Platz füllt (Maßstab durch die Länge begrenzt)."""
        m = modus if modus in MODI else ANSICHTEN
        frei_b = max(60, breite - LINKS - RECHTS - (EINSATZ + 12 if m == ANSICHTEN else 0))
        welt = self.mantel.umfang if m == ABWICKLUNG else self.qs.B + self.qs.H
        h = OBEN + UNTEN + (ABSTAND_ANSICHTEN if m == ANSICHTEN else 0) + welt * frei_b / self.L
        return max(h, EINSATZ + OBEN if m == ANSICHTEN else 0)

    def bild(self, breite, hoehe, modus=ANSICHTEN, faktor=2):
        """Skizze ohne Bedienhinweise als QImage (breite × hoehe Punkte, faktor-fach aufgelöst) für die Zeichnung.
        Ergebnis: (QImage, Pixel je mm in Punkten)."""
        from PySide6.QtGui import QImage
        alt = (self.size(), self.modus, self.zoom, self.pan, self.druck)
        self.resize(int(breite), int(hoehe))
        self.modus, self.zoom, self.pan, self.druck = modus if modus in MODI else ANSICHTEN, 1.0, QPointF(0, 0), True
        img = QImage(int(breite * faktor), int(hoehe * faktor), QImage.Format_ARGB32)
        img.setDevicePixelRatio(faktor)
        img.fill(QColor("#FFFFFF"))            # fest: Papier der Zeichnung
        with stil.druckfarben():                # Zeichnung (PDF) immer hell, auch im Dunkelmodus
            self.render(img)
        s = self.massstab()
        self.resize(alt[0])
        self.modus, self.zoom, self.pan, self.druck = alt[1:]
        return img, s

    # ------------------------------------------------------------------ Maus
    def treffer_bei(self, pos):
        """Kontur unter dem Mauszeiger: (Lage-dict, Ansicht) oder None (die kleinste, wenn mehrere)."""
        kand = []
        for poly, d, a in self.treffer:
            r = poly.boundingRect().adjusted(-4, -4, 4, 4)
            if r.contains(pos):
                kand.append((r.width() * r.height(), id(d), d, a))
        return min(kand, key=lambda k: (k[0], k[1]))[2:] if kand else None

    def mousePressEvent(self, ereignis):
        pos = ereignis.position()
        if self.messen and self.modus == ABWICKLUNG and ereignis.button() == Qt.LeftButton:
            p_ = self._mess_punkt(pos)                  # S4: Messwerkzeug, zwei Klicks
            if p_ is not None:
                self._mess = [p_] if len(self._mess) != 1 else self._mess + [p_]
                self.update()
            return
        if ereignis.button() == Qt.RightButton and self.modus == ABWICKLUNG and len(self.mehrfach) >= 2:
            t_ = self.treffer_bei(pos)
            if t_ and t_[0]["zeile"] in self.mehrfach:
                self.gruppe_menue(ereignis.globalPosition().toPoint())
                return
        if ereignis.button() == Qt.RightButton and self.modus == ABWICKLUNG:
            gr = self.griff_bei(pos)
            if gr and gr[1]["feld"] == "ecke":      # P2: Rechtsklick auf einen Eckpunkt löscht ihn
                f = self.ecke_loeschen(gr)
                if f:
                    QToolTip.showText(ereignis.globalPosition().toPoint(), f, self)
                return
            eg = None if gr else self.ende_griff_bei(pos)
            if eg and eg[2]["feld"] == "punkt":     # P3: Rechtsklick auf einen Punkt der Freiform am Ende
                f = self.ende_punkt_loeschen(eg)
                if f:
                    QToolTip.showText(ereignis.globalPosition().toPoint(), f, self)
                return
            seite = None if gr else self.ende_bei(pos)
            if seite and self.ende_menue(seite, ereignis.globalPosition().toPoint()):
                return
        gr = self.griff_bei(pos) if ereignis.button() == Qt.LeftButton and self.modus == ABWICKLUNG else None
        if gr and gr[1]["feld"] == "ecke":          # P2: Eckpunkt ziehen
            self._ziehen = dict(art="ecke", start=pos, jetzt=pos, griff=gr[1], lage=gr[2], mitte=gr[3], k=gr[4],
                                e0=dict(self.eingaben["konturen"][gr[2]["zeile"]]))
            self._live_start(gr[2]["zeile"])
            return
        if gr:                          # P1: Griff einer Maßes bzw. der Drehung
            self._ziehen = dict(art="griff", start=pos, jetzt=pos, griff=gr[1], lage=gr[2], mitte=gr[3], k=gr[4])
            self._live_start(gr[2]["zeile"])
            return
        eg = self.ende_griff_bei(pos) if ereignis.button() == Qt.LeftButton and self.modus == ABWICKLUNG else None
        if eg:                          # P3: Griff eines Endes (Gehrung, Maß der Endkontur, Punkt der Freiform)
            self._ziehen = dict(art="ende", start=pos, jetzt=pos, seite=eg[1], griff=eg[2],
                                e0=dict(self.eingaben.get(eg[1]) or {}))
            return
        t = self.treffer_bei(pos) if ereignis.button() == Qt.LeftButton else None
        if t and ereignis.modifiers() & Qt.ShiftModifier and self.modus == ABWICKLUNG:
            self.mehrfach_umschalten(t[0]["zeile"])     # S4: Umschalt+Klick nimmt in die Auswahl auf bzw. heraus
            return
        if t:
            d, a = t
            if d["zeile"] not in self.mehrfach:
                self.mehrfach = []
            self.markieren(d["zeile"])
            self.gewaehlt.emit(d["zeile"])
            gruppe = [r for r in self.mehrfach if r != d["zeile"]]
            ks = self.eingaben.get("konturen") or []
            self._ziehen = dict(art="kontur", start=pos, lage=d, ansicht=a, e=dict(d["eingabe"]), gruppe=gruppe,
                                g0={r: dict(ks[r]) for r in gruppe if r < len(ks)})
            self._live_start(d["zeile"])
        else:
            self._ziehen = dict(art="bild", start=pos, pan=QPointF(self.pan))

    def mouseMoveEvent(self, ereignis):
        pos = ereignis.position()
        z = self._ziehen
        if z is None and self.griff_bei(pos):
            gr = self.griff_bei(pos)[1]
            self.setCursor(Qt.SizeAllCursor)
            hilfe = ("Rechtsklick = löschen, Doppelklick auf eine Kante = Punkt einfügen" if gr["feld"] == "ecke"
                     else "Doppelklick = Wert eingeben")
            QToolTip.showText(ereignis.globalPosition().toPoint(), f"{gr['name']} ziehen (Alt = ohne Fangen), "
                              + hilfe, self)
            return
        if z is None and self.modus == ABWICKLUNG and self.ende_griff_bei(pos):
            gr = self.ende_griff_bei(pos)[2]
            self.setCursor(Qt.SizeAllCursor)
            hilfe = "Rechtsklick = löschen, Doppelklick zwischen zwei Punkten = einfügen" if gr["feld"] == "punkt" \
                else "Alt = ohne Fangen"
            QToolTip.showText(ereignis.globalPosition().toPoint(), f"{gr['name']} ziehen ({hilfe})", self)
            return
        if z is not None and z["art"] == "ende":
            z["jetzt"] = pos
            self._ende_ziehen(z, pos, not (ereignis.modifiers() & Qt.AltModifier))
            self.update()
            return
        if z is not None and z["art"] == "ecke":
            z["jetzt"] = pos
            self._ecke_ziehen(z, pos, not (ereignis.modifiers() & Qt.AltModifier))
            self._live_pruefen(z, fangen=False)
            self.update()
            return
        if z is not None and z["art"] == "griff":
            z["jetzt"] = pos
            self._griff_anwenden(z, self._griff_wert(z, pos, not (ereignis.modifiers() & Qt.AltModifier)))
            self._live_pruefen(z, fangen=False)
            self.update()
            return
        if z is None:
            t = self.treffer_bei(pos)
            zeile = t[0]["zeile"] if t else None
            if zeile != self.hover:
                self.hover_setzen(zeile)
                self.ueber.emit(zeile)
            self.setCursor(Qt.OpenHandCursor if t else Qt.ArrowCursor)
            if t:
                QToolTip.showText(ereignis.globalPosition().toPoint(), self.beschreibung(t[0]), self)
            else:
                m = self.pruefen_bei(pos)
                if m:
                    QToolTip.showText(ereignis.globalPosition().toPoint(), "Unsicher erkannt (STEP-Import): "
                                      + m["text"] + (f"\n{m['hinweis']}" if m.get("hinweis") else ""), self)
            return
        if z["art"] == "bild":
            self.pan = z["pan"] + (pos - z["start"])
            self.update()
            return
        neu = self.neue_lage(z, pos)
        z["jetzt"] = pos
        self._fang_linien = []
        if neu and not (ereignis.modifiers() & Qt.AltModifier):
            neu = self._fang_anwenden(z, neu)
        if neu:
            z["neu"] = neu
            e = self.eingaben["konturen"][z["lage"]["zeile"]]
            e.update(neu)
            for k_, v in neu.items():
                if v is None:
                    e.pop(k_, None)
            self._live_pruefen(z, fangen=not (ereignis.modifiers() & Qt.AltModifier))
            if z.get("gruppe"):
                self._gruppe_mitziehen(z)
            self.update()

    def mouseReleaseEvent(self, ereignis):
        z, self._ziehen = self._ziehen, None
        self.live = ""
        self.verletzt, self._live_pr = [], None
        self._fang_linien = []
        if z and z["art"] in ("kontur", "griff", "ecke") and z.get("neu"):
            self.verschoben.emit(z["lage"]["zeile"], z["neu"])     # ein Rückgängig-Schritt für den ganzen Zug
        if z and z["art"] == "kontur" and z.get("neu"):
            for r, neu in (z.get("gruppe_neu") or {}).items():   # S4: Gruppe (gleicher Rückgängig-Schritt)
                self.verschoben.emit(r, neu)
        elif z and z["art"] == "kontur" and z.get("gruppe"):
            self.mehrfach = []          # Klick ohne Ziehen auf ein Glied der Auswahl: nur noch diese Kontur
        if z and z["art"] == "ende":
            if z.get("neu"):
                self.ende_geaendert.emit(z["seite"], z["neu"])     # P3: ein Schritt für den ganzen Zug
            else:
                self.eingaben[z["seite"]] = z["e0"]
        self.update()

    # ------------------------------------------------------------------ S3 Live-Prüfung beim Ziehen
    def _live_start(self, zeile):
        """Live-Prüfung für die gezogene Kontur vorbereiten (übrige Konturen einmal, live_pruefung.Rohr)."""
        from . import live_pruefung as lp
        self.verletzt = []
        try:
            wand = _z((self.profil or {}).get("wand")) or _z(getattr(self.qs, "wand", 0))
            self._live_pr = lp.Rohr(self.qs, self.eingaben, self.L, wand, zeile)
        except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError, AttributeError):
            self._live_pr = None

    def _live_pruefen(self, z, fangen=True):
        """Regeln der gezogenen Kontur prüfen; beim Verschieben (fangen) am Mindestabstand fangen (E4, Alt = frei).
        Die gefangene Lage geht in die Eingaben und in z['neu'] (ein Rückgängig-Schritt beim Loslassen)."""
        from . import live_pruefung as lp
        pr, zeile = self._live_pr, z["lage"]["zeile"]
        if pr is None or zeile >= len(self.eingaben.get("konturen") or ()):
            self.verletzt = []
            return
        e = self.eingaben["konturen"][zeile]
        try:
            if fangen:
                f = pr.fangen(e, ("x", "s"))
                for k_ in ("x", "q"):
                    if f.get(k_) != e.get(k_):
                        e[k_] = f.get(k_)
                        z.setdefault("neu", {})[k_] = f.get(k_)
            self.verletzt = pr.pruefen(e)
        except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError):
            self.verletzt = []
        t = lp.kurztext(self.verletzt)
        if z["art"] == "kontur":
            self.live = t
        elif t:
            self.live = (self.live + " · " if self.live else "") + t

    def _live_zeichnen(self, g, a):
        """S3: verletzte Regel der gezogenen Kontur: Kontur rot umrandet, kritischer Abstand als Maß."""
        qs = self.qs
        kopien = [0] if sk._offen(qs) or not qs.umfang else [-1, 0, 1]
        g.save()
        g.setBrush(Qt.NoBrush)
        gesehen = set()
        for v in self.verletzt:
            lin = v.get("linie")
            if lin and id(lin) not in gesehen:
                gesehen.add(id(lin))
                g.setPen(QPen(FARBE_NAHT, 3.5))
                for k_ in kopien:
                    g.drawPolygon(QPolygonF([self._bild(a, x_, s_ + k_ * qs.umfang) for x_, s_ in lin]))
        for v in self.verletzt[:3]:
            pa, pb = self._bild(a, *v["a"]), self._bild(a, *v["b"])
            g.setPen(QPen(FARBE_NAHT, 1.6, Qt.DashLine))
            g.drawLine(pa, pb)
            g.setPen(QPen(FARBE_NAHT, 1.6))
            for p_ in (pa, pb):
                g.drawEllipse(p_, 2.5, 2.5)
            self._live_text(g, QPointF((pa.x() + pb.x()) / 2 - 20, (pa.y() + pb.y()) / 2 - 30), v["text"])
        g.restore()

    def _live_text(self, g, pos, text):
        if not text:
            return
        g.save()
        fm = g.fontMetrics()
        r = QRectF(pos.x() + 14, pos.y() + 10, fm.horizontalAdvance(text) + 10, 18)
        g.setPen(QPen(FARBE_NAHT, 1.2))
        g.setBrush(QBrush(QColor(Qt.white)))
        g.drawRect(r)
        g.drawText(r, Qt.AlignCenter, text)
        g.restore()

    # ------------------------------------------------------------------ S4 Bezugsmaße und Fangpunkte
    def _bezug_zeichnen(self, g, a):
        """Maßkette der gewählten Kontur: ab Ende A, bis Ende B, zur Teilmitte, zur Nachbarkontur (längs) und ab den
        Kanten der Fläche (quer). Doppelklick auf eine Zahl ändert das Maß (bezug_kern.setzen_rohr)."""
        from . import bezug_kern as bk
        self._bezug_felder = []
        z = self._ziehen
        if self.markiert is None or (z and z.get("art") in ("griff", "ecke")):
            for art, wert in self._fang_linien:
                self._fang_linie(g, a, art, wert)
            return
        lagen = self.lagen()
        lage = next((d for d in lagen if d["zeile"] == self.markiert), None)
        if lage is None:
            return
        kette = bk.kette_rohr(self.qs, lagen, self.markiert, self.L)
        ss = [s_ for _, s_ in self._abw_kontur(lage)] or [sk.s_lage(self.qs, lage["eingabe"])]
        s_oben = min(ss)
        xs = [x_ for x_, _ in self._abw_kontur(lage)] or [lage["x"]]
        g.save()
        f = QFont(self.font())
        f.setPointSizeF(max(7.0, f.pointSizeF() - 1))
        g.setFont(f)
        fm = g.fontMetrics()
        stufe = {"a": 1, "b": 1, "mitte": 2, "nachbar": 3}
        for mass in kette:
            if mass["achse"] == "x":
                y = self._bild(a, 0, s_oben).y() - (10 + 13 * stufe[mass["art"]])
                pa, pb = QPointF(self._bild(a, mass["von"], s_oben).x(), y), QPointF(self._bild(a, mass["bis"], s_oben).x(), y)
                for xx in (mass["von"], mass["bis"]):
                    px_ = self._bild(a, xx, s_oben).x()
                    g.setPen(QPen(FARBE_HOVER, 0.6, Qt.DotLine))
                    g.drawLine(QPointF(px_, y - 3), QPointF(px_, self._bild(a, xx, s_oben).y()))
            else:
                x_r = self._bild(a, max(xs), 0).x() + 10 + (14 if mass["art"] == "kante_2" else 0)
                pa = QPointF(x_r, self._bild(a, lage["x"], mass["von"]).y())
                pb = QPointF(x_r, self._bild(a, lage["x"], mass["bis"]).y())
            if abs(pb.x() - pa.x()) + abs(pb.y() - pa.y()) < 2:
                continue
            g.setPen(QPen(FARBE_HOVER, 1.0))
            g.drawLine(pa, pb)
            for sp, ge in ((pa, pb), (pb, pa)):
                dx_, dy_ = ge.x() - sp.x(), ge.y() - sp.y()
                lg = math.hypot(dx_, dy_) or 1.0
                ux, uy = dx_ / lg, dy_ / lg
                g.drawLine(sp, QPointF(sp.x() + ux * 6 - uy * 2.5, sp.y() + uy * 6 + ux * 2.5))
                g.drawLine(sp, QPointF(sp.x() + ux * 6 + uy * 2.5, sp.y() + uy * 6 - ux * 2.5))
            t = rechnen.zahl(mass["wert"], 1)
            br = fm.horizontalAdvance(t) + 6
            c = (pa + pb) / 2
            r = QRectF(c.x() - br / 2, c.y() - 13, br, 12) if mass["achse"] == "x" else \
                QRectF(c.x() + 2, c.y() - 6, br, 12)
            g.fillRect(r, stil.farbe(design.WEISS, 225))
            g.setPen(FARBE_HOVER)
            g.drawText(r, Qt.AlignCenter, t)
            self._bezug_felder.append((r, mass, lage))
        for art, wert in self._fang_linien:
            self._fang_linie(g, a, art, wert)
        g.restore()

    def _fang_linie(self, g, a, achse, wert):
        """Hilfslinie eines Fangpunkts beim Verschieben (x = senkrecht über die Abwicklung, s = waagerecht)."""
        g.save()
        g.setPen(QPen(FARBE_HOVER, 1.0, Qt.DashLine))
        if achse == "x":
            g.drawLine(self._bild(a, wert, a[3]), self._bild(a, wert, a[4]))
        else:
            g.drawLine(self._bild(a, 0, wert), self._bild(a, self.L, wert))
        g.restore()

    def _fang_anwenden(self, z, neu):
        """S4: beim Verschieben auf Teilmitte, Lage der übrigen Konturen und Mitte der Fläche fangen (FANG_PX)."""
        from . import bezug_kern as bk
        lage = z["lage"]
        e = dict(lage["eingabe"], **{k_: v for k_, v in neu.items()})
        lagen = [d for d in self.lagen() if d["zeile"] != lage["zeile"]]
        tol = FANG_PX / max(self.massstab(), 1e-9)
        neu = dict(neu)
        if neu.get("x") is not None and lage["eingabe"].get("x") is not None:
            x, ziel = bk.fangen(neu["x"], bk.ziele_rohr_x(lagen, lage["zeile"], self.L), tol)
            if ziel is not None:
                neu["x"] = round(x, 3)
                self._fang_linien.append(("x", ziel))
        if not self.qs.r and self.qs.flaechen:
            seite = e.get("seite") or self.qs.seiten()[0]
            q, ziel = bk.fangen(_z(e.get("q")), bk.ziele_rohr_q(lagen, lage["zeile"], e.get("seite")), tol)
            if ziel is not None:
                neu.update(self._seite_werte(seite, round(q, 3)))
                self._fang_linien.append(("s", sk.s_lage(self.qs, dict(e, q=q))))
        return neu

    # ------------------------------------------------------------------ S4 Teil 2: Mehrfachauswahl und Messen
    def mehrfach_umschalten(self, zeile):
        """Kontur zeile in die Mehrfachauswahl aufnehmen bzw. herausnehmen (die gewählte Kontur ist der Bezug)."""
        if not self.mehrfach and self.markiert is not None and self.markiert != zeile:
            self.mehrfach = [self.markiert]
        if zeile in self.mehrfach:
            self.mehrfach.remove(zeile)
        else:
            self.mehrfach.append(zeile)
        if self.mehrfach and self.markiert not in self.mehrfach:
            self.markieren(self.mehrfach[0])
            self.gewaehlt.emit(self.mehrfach[0])
        self.update()

    def _gruppe_mitziehen(self, z):
        """Die übrigen Konturen der Auswahl wandern um denselben Weg wie die gezogene (längs und am Umfang)."""
        from . import bezug_kern as bk
        e0, e = z["e"], self.eingaben["konturen"][z["lage"]["zeile"]]
        dx = (_z(e.get("x")) - _z(e0.get("x"))) if e.get("x") is not None and e0.get("x") is not None else 0.0
        ds = 0.0
        if z["ansicht"][0] == "abw":
            ds = sk.s_lage(self.qs, e) - sk.s_lage(self.qs, e0)
            u = self.qs.umfang
            if u and not sk._offen(self.qs):
                ds = (ds + u / 2) % u - u / 2
        tmp = dict(konturen=[z["g0"].get(r, {}) for r in range(len(self.eingaben["konturen"]))])
        neu = bk.gruppe_rohr(self.qs, tmp, z["gruppe"], dx, ds, self.L)
        for r in z["gruppe"]:
            k = dict(z["g0"][r])
            for k_, v in (neu.get(r) or {}).items():
                if v is None:
                    k.pop(k_, None)
                else:
                    k[k_] = v
            self.eingaben["konturen"][r] = k
        z["gruppe_neu"] = neu

    def gruppe_menue(self, wo):
        """Rechtsklick auf die Mehrfachauswahl: längs/quer ausrichten (auf die zuerst gewählte), längs verteilen."""
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        bezug = self.mehrfach[0]
        m.addAction(f"Längs ausrichten (Lage wie Zeile {bezug + 1})", lambda: self.gruppe_ausrichten("x"))
        m.addAction(f"Am Umfang ausrichten (Seite/quer wie Zeile {bezug + 1})", lambda: self.gruppe_ausrichten("s"))
        a = m.addAction("Längs gleichmäßig verteilen", self.gruppe_verteilen)
        a.setEnabled(len(self.mehrfach) >= 3)
        m.addSeparator()
        m.addAction("Auswahl aufheben", self.mehrfach_aufheben)
        m.popup(wo)
        return m

    def gruppe_ausrichten(self, achse):
        from . import bezug_kern as bk
        neu = bk.ausrichten_rohr(self.qs, self.lagen(), self.mehrfach, self.mehrfach[0], achse)
        for r, n in neu.items():
            self.verschoben.emit(r, n)
        self.update()
        return neu

    def gruppe_verteilen(self):
        from . import bezug_kern as bk
        neu = bk.verteilen_rohr(self.lagen(), self.mehrfach)
        for r, n in neu.items():
            self.verschoben.emit(r, n)
        self.update()
        return neu

    def mehrfach_aufheben(self):
        self.mehrfach = []
        self.update()

    def _mehrfach_zeichnen(self, g, a):
        if len(self.mehrfach) < 2:
            return
        g.save()
        g.setBrush(Qt.NoBrush)
        g.setPen(QPen(FARBE_WAHL, 2.2, Qt.DashLine))
        for d in self.lagen():
            if d["zeile"] in self.mehrfach:
                pts = self._abw_kontur(d)
                if len(pts) >= 2:
                    g.drawPolygon(QPolygonF([self._bild(a, x_, s_) for x_, s_ in pts]))
        g.restore()

    def _mess_ansicht(self):
        return next((a for a in self._ansichten() if a[0] == "abw"), None)

    def _mess_punkt(self, pos):
        """Bildpunkt -> (x, t) in mm der Abwicklung, gefangen auf Mitten und Ecken der Konturen und die Enden."""
        a = self._mess_ansicht()
        if a is None:
            return None
        m = self.massstab()
        o = self._bild(a, 0, a[3])
        x, t = (pos.x() - o.x()) / m, (pos.y() - o.y()) / m
        tm = self.mantel.t(a[3])
        kand = [(0.0, t), (self.L, t)]
        for d in self.lagen():
            pts = self._abw_kontur(d)
            if pts:
                kand += [(x_, self.mantel.t(s_) - tm) for x_, s_ in pts]
                xs, ss = [p_[0] for p_ in pts], [p_[1] for p_ in pts]
                kand.append(((min(xs) + max(xs)) / 2, self.mantel.t((min(ss) + max(ss)) / 2) - tm))
        tol = FANG_PX / max(m, 1e-9)
        best = min(kand, key=lambda k: (k[0] - x) ** 2 + (k[1] - t) ** 2)
        if (best[0] - x) ** 2 + (best[1] - t) ** 2 <= tol * tol:
            return best
        return (x, t)

    def mess_text(self):
        from . import bezug_kern as bk
        if len(self._mess) != 2:
            return ""
        (x0, t0), (x1, t1) = self._mess
        return bk.messen_text(x1 - x0, t1 - t0)

    def _mess_zeichnen(self, g, a):
        if not self.messen or not self._mess:
            return
        m = self.massstab()
        o = self._bild(a, 0, a[3])
        pk = [QPointF(o.x() + x_ * m, o.y() + t_ * m) for x_, t_ in self._mess]
        g.save()
        g.setPen(QPen(FARBE_HOVER, 1.6))
        for p_ in pk:
            g.drawLine(QPointF(p_.x() - 5, p_.y()), QPointF(p_.x() + 5, p_.y()))
            g.drawLine(QPointF(p_.x(), p_.y() - 5), QPointF(p_.x(), p_.y() + 5))
        if len(pk) == 2:
            g.setPen(QPen(FARBE_HOVER, 1.4, Qt.DashLine))
            g.drawLine(pk[0], pk[1])
            g.drawLine(pk[0], QPointF(pk[1].x(), pk[0].y()))
            g.drawLine(QPointF(pk[1].x(), pk[0].y()), pk[1])
            t = self.mess_text()
            fm = g.fontMetrics()
            r = QRectF((pk[0].x() + pk[1].x()) / 2 + 8, (pk[0].y() + pk[1].y()) / 2 - 22,
                       fm.horizontalAdvance(t) + 10, 18)
            g.setPen(QPen(FARBE_HOVER, 1.0))
            g.setBrush(QBrush(QColor(Qt.white)))
            g.drawRect(r)
            g.drawText(r, Qt.AlignCenter, t)
        g.restore()

    def messen_setzen(self, an):
        self.messen = bool(an)
        self._mess = []
        self.setCursor(Qt.CrossCursor if self.messen else Qt.ArrowCursor)
        self.update()

    def bezug_bei(self, pos):
        return next(((r, m_, d) for r, m_, d in self._bezug_felder if r.adjusted(-3, -3, 3, 3).contains(pos)), None)

    def bezug_bearbeiten(self, bf):
        """Doppelklick auf ein Maß der Kette: Eingabefeld (Enter übernimmt, Esc bricht ab, Rechnungen gehen)."""
        from . import bezug_kern as bk
        from .rechenfeld import RechenFeld
        r, mass, lage = bf
        f = RechenFeld(mass["wert"], dict(L=self.L), einheit="mm", parent=self)
        f.setFixedWidth(90)
        f.setToolTip(f"Maß {bk.text(mass)} (Zeile {lage['zeile'] + 1}); Enter übernimmt, Esc bricht ab")
        f.move(int(r.center().x() - 45), int(r.top() - 4))
        f.selectAll()
        f.show()
        f.setFocus()
        self._feld = f

        def fertig(wert):
            self.bezug_setzen(mass, lage, wert)
            f.deleteLater()
            self._feld = None
        f.wert_geaendert.connect(fertig)
        return f

    def bezug_setzen(self, mass, lage, wert):
        """Maß der Kette auf wert setzen: Kontur rückt (Signal verschoben, ein Rückgängig-Schritt im Editor)."""
        from . import bezug_kern as bk
        neu = bk.setzen_rohr(self.qs, self.eingaben["konturen"][lage["zeile"]], lage, mass, wert, self.L)
        if not neu:
            return False
        self.verschoben.emit(lage["zeile"], neu)
        self.update()
        return True

    def hover_setzen(self, zeile):
        """Kontur zeile hervorheben (Hover hier oder über derselben Kontur im 3D) oder None."""
        if zeile != self.hover:
            self.hover = zeile
            self.update()

    def leaveEvent(self, e):
        if self.hover is not None and self._ziehen is None:
            self.hover_setzen(None)
            self.ueber.emit(None)
        super().leaveEvent(e)

    def mouseDoubleClickEvent(self, ereignis):
        bf = self.bezug_bei(ereignis.position()) if self.modus == ABWICKLUNG else None
        if bf is not None:                      # S4: Maß der Maßkette eingeben
            self.bezug_bearbeiten(bf)
            return
        gr = self.griff_bei(ereignis.position()) if self.modus == ABWICKLUNG else None
        if gr:
            if gr[1]["feld"] != "ecke":
                self.griff_bearbeiten(gr)
            return
        if self.modus == ABWICKLUNG and self.ende_punkt_einfuegen(ereignis.position()):    # P3: Punkt am Ende
            return
        if self.modus == ABWICKLUNG and self.markiert is not None:     # P2: Punkt auf einer Kante einfügen
            lg = [d for d in self.lagen() if d["zeile"] == self.markiert]
            if lg and pkern.im_bild(lg[0]["eingabe"]) and \
                    self.ecke_einfuegen(min(lg, key=lambda x: x["nr"]), ereignis.position()):
                return
        self.einpassen()

    def wheelEvent(self, ereignis):
        stufen = ereignis.angleDelta().y() / 120
        if not stufen:
            return
        alt = self.massstab()
        self.zoom = min(max(self.zoom * 1.25 ** stufen, 0.5), 400.0)
        neu = self.massstab()
        pos = ereignis.position()
        # Punkt unter dem Mauszeiger bleibt stehen
        bx = (pos.x() - LINKS - self.pan.x()) / alt
        by = (pos.y() - OBEN - self.pan.y()) / alt
        self.pan = QPointF(pos.x() - LINKS - bx * neu, pos.y() - OBEN - by * neu)
        self.update()

    def neue_lage(self, z, pos):
        """Neue Eingaben einer gezogenen Kontur: {x, abstand, seite, q}."""
        s = self.massstab()
        d, a, e = z["lage"], z["ansicht"], z["e"]
        dx, dy = (pos.x() - z["start"].x()) / s, (pos.y() - z["start"].y()) / s
        n = int(_z(e.get("anzahl")) or 1)
        neu = {}
        if e.get("x") is not None:
            neu["x"] = round(max(0.0, e["x"] + dx), 1)
        elif n == 1 or _z(e.get("abstand")):
            neu["x"] = round(max(0.0, d["x"] - d["nr"] * _z(e.get("abstand")) + dx), 1)
        else:                       # verteilte Reihe wird zum Muster mit gleichem Abstand
            ab = self.L / (n + 1)
            neu["x"], neu["abstand"] = round(max(0.0, d["x"] - d["nr"] * ab + dx), 1), round(ab, 1)
        qs = self.qs
        if a[0] == "abw":               # dy auf der echten Außenhaut -> scharfkantiges s
            m = self.mantel
            seite, q = sk.s_zu_seite(qs, m.s(m.t(sk.s_lage(qs, e)) + dy) % qs.umfang)
            neu.update(self._seite_werte(seite, q))
        elif qs.r:
            phi = math.radians(sk.winkel_aus_text(e.get("seite")) or 0.0)
            u, v = qs.r * math.sin(phi), qs.r * math.cos(phi)
            if a[0] == "oben":
                u = max(-qs.r, min(qs.r, u + dy))
                w = math.degrees(math.asin(u / qs.r))
                w = w if v >= 0 else 180 - w
            else:
                v = max(-qs.r, min(qs.r, v - dy))
                w = math.degrees(math.acos(v / qs.r))
                w = w if u >= 0 else 360 - w
            neu.update(self._seite_werte(sk.winkel_text(round(w % 360, 1)), 0.0))
        else:
            f = qs.flaeche(e.get("seite"))
            anteil = f.dir[0] if a[0] == "oben" else -f.dir[1]
            if f is not None and abs(anteil) > 0.7:
                q = _z(e.get("q")) + dy * anteil
                q = max(-f.breite / 2, min(f.breite / 2, q))
                neu.update(self._seite_werte(f.name, round(q, 1)))
        return neu

    def _seite_werte(self, seite, q):
        erste = self.qs.seiten()[0] if self.qs.seiten() else None
        if self.qs.r:
            w = sk.winkel_aus_text(seite)
            return dict(seite=None if not w else w, q=None)
        return dict(seite=None if seite == erste else seite, q=q or None)

    def beschreibung(self, d):
        e = d["eingabe"]
        masse = (f"{len(sw.punkte_roh(e.get('punkte')))} Eckpunkte" if e.get("art") == POLYGON else
                 " × ".join(rechnen.zahl(_z(e.get(k_)), 2) for k_, _ in MASSE.get(e.get("art"), ()) if _z(e.get(k_))))
        if self.qs.r:
            seite = sk.winkel_text(sk.winkel_aus_text(e.get("seite")) or 0.0)
        else:
            f = self.qs.flaeche(e.get("seite"))
            seite = (f.name if f else "–") + (f", quer {rechnen.zahl(_z(e.get('q')), 1)} mm" if _z(e.get("q")) else "")
        if self.modus == ABWICKLUNG:   # Lage am Umfang auf der echten Außenhaut (ab Rand oben)
            ss = [s_ for _, s_ in self._abw_kontur(d)]
            seite += f"\nam Umfang {rechnen.zahl(self.mantel.t((min(ss) + max(ss)) / 2), 1)} mm ab Rand oben" if ss else ""
        return (f"{e.get('art')} {masse}\nLage ab Anfang {rechnen.zahl(d['x'], 1)} mm"
                + (" (nicht angegeben, verteilt)" if d.get("verteilt") else "") + f"\nSeite {seite}"
                + (f"\n{e['text']}" if e.get("text") else ""))
