"""Fenster 'Blech-Editor': Blech- oder Kantteil beschreiben (Werkstoff, Dicke, Zuschnitt bzw. Schenkel mit
Biegungen, Innenkonturen), Abwicklung und Seitenansicht als Skizze, darunter das gefaltete Teil in 3D (blech3d),
Richtpreis je Stück als EK-Vorschlag des Zukaufteils (Rechnung in blech.py). Schreibt nichts in die
Rohrlaser-Daten."""
import json
import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMenu,
                               
                               QPushButton, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QToolButton,
                               QVBoxLayout, QWidget)

from . import design
from . import einblendung, hilfe, stil
from . import blech, blech3d, blech_zeichnen as bz, dfm, dxf, gravur_text, schneidweg as sw, zukauf
from .muster_haken import MusterHaken
from .ansicht3d import Ansicht3DMitKnoepfen
from .leiste import UmbruchLeiste
from .teile_editor import EditorRahmen
from .stammdaten import zahl_als_text, zahl_aus_text
from .schneidfolge import FELDER as SCHNEID_FELDER
from .eingabe import RechenSpin, RechenSpinGanz
from . import bausteine

FARBE_BLECH, FARBE_LINIE, FARBE_KONTUR, FARBE_BIEGUNG = design.AKZENT_FLAECHE, design.AKZENT, design.ROT, design.GRUEN
FARBE_MARKIERT = "#2E75B6"      # gewähltes Merkmal (Teile-Editor), wie in der 3D-Ansicht
KONTUR_SPALTEN = ("Art", "Anzahl", "Maß 1", "Maß 2", "Maß 3", "Mitte x [mm]", "Mitte y [mm]")
SCHENKEL_SPALTEN = ("Schenkel außen [mm]", "Biegewinkel danach [°]", "Innenradius [mm]")
# Vorlagen für Kantteile: [(Schenkel außen, Biegewinkel danach)]; Radius leer = Blechdicke
VORLAGEN = {"Winkel": [(50, 90), (50, 0)], "U-Profil": [(30, 90), (60, 90), (30, 0)],
            "Z-Profil": [(30, 90), (60, -90), (30, 0)], "Hutprofil": [(20, -90), (30, 90), (50, 90), (30, -90),
                                                                     (20, 0)]}


# Maße je Kontur-Art in der Tabelle; Text-Gravur: Text in Maß 1 (der Rohr-Rechner hat dafür die Spalte Bemerkung)
MASSE = dict(sw.MASSE, **{sw.TEXT_GRAVUR: (("text", "Text"),) + sw.MASSE[sw.TEXT_GRAVUR]})
TEXT_MASSE = ("punkte", "text")         # bleiben Text, keine Zahl


def _euro(w):
    return f"{zahl_als_text(round(w or 0, 2), 2)} €"


def _zahl_text(text):
    t = (text or "").strip()
    try:
        return zahl_aus_text(t) if t else None
    except ValueError:
        return None


def _feld(v):
    """Zahl für eine Tabellenzelle (ohne Tausenderpunkt, ohne unnötige Nullen)."""
    return "" if v in (None, "") else (v if isinstance(v, str) else zahl_als_text(float(v), None, tausender=False))


def _z_pos(alt, delta):
    neu = sw._z(alt) + delta
    if neu <= 0:
        raise ValueError("Maß würde 0")
    return neu


def _abstand_strecke(p, a, b):
    """Abstand des Bildpunkts p zur Strecke a–b [Bildpunkte]."""
    rx, ry = b.x() - a.x(), b.y() - a.y()
    lg2 = rx * rx + ry * ry
    t = 0.0 if lg2 < 1e-9 else max(0.0, min(1.0, ((p.x() - a.x()) * rx + (p.y() - a.y()) * ry) / lg2))
    return math.hypot(p.x() - a.x() - t * rx, p.y() - a.y() - t * ry)


class BlechSkizze(QWidget):
    """Abwicklung (Zuschnitt mit Biegelinien und Innenkonturen) und beim Kantteil die Seitenansicht. mini=True:
    nur der Zuschnitt ohne Beschriftung und Rand (Vorschaubild der Positionsliste, siehe vorschau.py)."""

    gewaehlt = Signal(str)          # Merkmal unter der Maus ('kontur:3', 'biegung:0', 'teil')
    geaendert = Signal(dict)        # neue Eingaben nach Ziehen oder Zeichnen (Plan 3D-Editor C5)

    def __init__(self, mini=False):
        super().__init__()
        self.eingaben, self.zuschnitt, self.mini = {}, None, mini
        self.markiert = None            # Teile-Editor: gewähltes Merkmal ('kontur:3', 'biegung:0') blau
        self.raster = 1.0               # mm: Fangraster beim Ziehen und Zeichnen
        self._rahmen = self._fest = None    # (x0, y0, m, br, minx, miny) der letzten Zeichnung; fest beim Ziehen
        self._ziehen = None
        self._neu = None                # beim Zeichnen der Außenkontur: Punkte [(x, y)]
        self._maus = None
        self._k_griffe = []             # P5: [(QPointF, Zeile, Griff)] der gewählten Innenkontur
        self.live = ""                  # P5: Maß am Mauszeiger beim Ziehen eines Griffs
        self.folge, self.folge_akt = [], None   # S5 Teil 3: Schneidfolge in der Abwicklung (blech3d.folge_2d)
        self.mehrfach = []              # S4 Teil 2: Zeilen der Mehrfachauswahl (Umschalt+Klick), erste = Bezug
        self._bezug_felder = []         # S4: [(QRectF, Maß aus bezug_kern, Zeile)] der Maßkette der Auswahl
        self.verletzt = []              # S3: verletzte Regeln der gezogenen Kontur (live_pruefung)
        self._live_pr = None
        self.setMinimumHeight(0 if mini else 260)
        if not mini:
            self.setMouseTracking(True)
            self.setFocusPolicy(Qt.ClickFocus)

    def markieren(self, merkmal):
        self.markiert = merkmal
        self.update()

    def setzen(self, eingaben, zuschnitt):
        self.eingaben, self.zuschnitt = eingaben, zuschnitt
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.mini:
            p.fillRect(self.rect(), stil.farbe(design.WEISS))
        zs = self.zuschnitt
        if not zs:
            p.setPen(stil.farbe(design.TEXT_GRAU))
            p.drawText(self.rect(), Qt.AlignCenter, "Maße eingeben, dann erscheint hier die Abwicklung.")
            return
        kant = self.eingaben.get("art") == blech.KANTTEIL and not self.mini
        # Kantteil: Seitenansicht rechts daneben, in einer hohen Skizze (Editor zweispaltig) darunter
        untereinander = kant and self.height() >= self.width() * 0.75
        breite_abw = self.width() * (0.62 if kant and not untereinander else 1.0)
        hoehe_abw = self.height() * (0.58 if untereinander else 1.0)
        rand = 1.5 if self.mini else 46
        lg, br = max(zs["laenge"], 1), max(zs["breite"], 1)
        m = min((breite_abw - 2 * rand) / lg, (hoehe_abw - 2 * rand) / br)
        x0 = rand + ((breite_abw - 2 * rand - lg * m) / 2 if self.mini else 0)      # Vorschau mittig
        y0 = rand + (hoehe_abw - 2 * rand - br * m) / 2
        minx = miny = 0.0
        if zs.get("punkte"):
            minx, miny = min(x for x, _ in zs["punkte"]), min(y for _, y in zs["punkte"])
        if self._fest:          # beim Ziehen bleibt der Maßstab stehen
            x0, y0, m, br0, fx, fy = self._fest
            y0 += (br0 - br) * m
            x0, y0 = x0 + (minx - fx) * m, y0 - (miny - fy) * m
        self.m = m              # Pixel je mm der Abwicklung (Maßstab der Zeichnung als PDF)
        self._rahmen = (x0, y0, m, br, minx, miny)

        def pkt(x, y):          # mm (y nach oben) -> Pixel
            return QPointF(x0 + x * m, y0 + (br - y) * m)

        p.setFont(QFont(self.font().family(), 8))
        p.setPen(QPen(stil.farbe(FARBE_LINIE), 1.0 if self.mini else 1.6))
        p.setBrush(stil.farbe(FARBE_BLECH))
        if zs.get("punkte"):
            pfad = QPainterPath(pkt(zs["punkte"][0][0] - minx, zs["punkte"][0][1] - miny))
            for x, y in zs["punkte"][1:]:
                pfad.lineTo(pkt(x - minx, y - miny))
            pfad.closeSubpath()
            p.drawPath(pfad)
        else:
            r = sw._z(self.eingaben.get("eckradius")) * m if self.eingaben.get("art") != blech.KANTTEIL else 0
            p.drawRoundedRect(QRectF(pkt(0, br), pkt(lg, 0)), r, r)
        # Biegelinien quer zur Abwicklungsbreite (parallel zur Kantlänge)
        for i, (lage, winkel, radius, _) in enumerate(zs.get("biegungen") or [], 1):
            p.setPen(QPen(stil.farbe(FARBE_MARKIERT), 3.0) if self.markiert == f"biegung:{i - 1}" else
                     QPen(stil.farbe(FARBE_BIEGUNG), 1.2, Qt.DashLine))
            a, b = pkt(0, lage), pkt(lg, lage)
            p.drawLine(a, b)
            if self.mini:
                continue
            p.setPen(stil.farbe(FARBE_BIEGUNG))
            p.drawText(QPointF(b.x() + 4, b.y() + 4),
                       f"B{i} {zahl_als_text(abs(winkel), 0)}° {'↑' if winkel > 0 else '↓'} r{zahl_als_text(radius, 1)}")
        # mehrachsig gekantet (STEP-Import): Biegelinien in beliebiger Richtung
        if self.eingaben.get("art") != blech.KANTTEIL:
            for i, x in enumerate(self.eingaben.get("biegelinien") or (), 1):
                try:
                    (x1, y1), (x2, y2) = x["punkte"]
                except (TypeError, ValueError, KeyError):
                    continue
                p.setPen(QPen(stil.farbe(FARBE_MARKIERT), 3.0) if self.markiert == f"biegung:{i - 1}" else
                         QPen(stil.farbe(FARBE_BIEGUNG), 1.2, Qt.DashLine))
                a, b = pkt(x1 - minx, y1 - miny), pkt(x2 - minx, y2 - miny)
                p.drawLine(a, b)
                if not self.mini:
                    p.setPen(stil.farbe(FARBE_BIEGUNG))
                    w = sw._z(x.get("winkel"))
                    p.drawText(QPointF((a.x() + b.x()) / 2 + 4, (a.y() + b.y()) / 2 - 4),
                               f"B{i} {zahl_als_text(abs(w), 0)}° {'↑' if w > 0 else '↓'}")
        # Innenkonturen: Mitte x/y, ohne Angabe gleichmäßig auf der Mittellinie
        alle = self.eingaben.get("konturen") or []
        konturen = [z for z in alle if z.get("art")]
        frei = [z for z in konturen if z.get("x") is None or z.get("y") is None]
        zeile = {id(z): i for i, z in enumerate(alle)}
        p.setBrush(Qt.NoBrush)
        for z in konturen:
            if z in frei:
                k = frei.index(z)
                cx, cy = lg * (k + 1) / (len(frei) + 1), br / 2
            else:               # im System der Außenkontur (Polygon ab 0, 0 gezeichnet)
                cx, cy = z["x"] - minx, z["y"] - miny
            p.setPen(QPen(stil.farbe(FARBE_MARKIERT), 3.0) if self.markiert == f"kontur:{zeile[id(z)]}" else
                     QPen(stil.farbe(FARBE_KONTUR), 1.2))
            # ausgeschnitten wie in der Abwicklung des Rohrs (Patrick 25.10.2026): Grund scheint durch, Gravur nicht
            p.setBrush(Qt.NoBrush if z.get("art") in sw.GRAVUREN or z.get("linien") else stil.farbe(design.WEISS))
            self._kontur(p, z, pkt(cx, cy), m)
        if self.mini:
            return
        if self.folge:
            self._folge_zeichnen(p, pkt)
        self._griffe_zeichnen(p)
        # Maße
        p.setPen(stil.farbe("#333333"))
        p.drawText(QRectF(x0, y0 + br * m + 4, lg * m, 16), Qt.AlignCenter, f"{zahl_als_text(lg, 1)} mm")
        p.save()
        p.translate(x0 - 6, y0 + br * m / 2)
        p.rotate(-90)
        p.drawText(QRectF(-80, -16, 160, 14), Qt.AlignCenter,
                   f"{zahl_als_text(br, 1)} mm" + (" (Abwicklung)" if kant else ""))
        p.restore()
        mehr = not kant and blech.kantungen(self.eingaben)
        p.drawText(QPointF(x0, 16), "Abwicklung (Zuschnitt)" if kant else
                   f"Abwicklung, mehrachsig gekantet ({mehr} Kantungen)" if mehr else "Zuschnitt")
        if kant and untereinander:
            self._seitenansicht(p, QRectF(10, hoehe_abw + 16, self.width() - 20, self.height() - hoehe_abw - 24), m)
        elif kant:
            self._seitenansicht(p, QRectF(breite_abw + 10, 24, self.width() - breite_abw - 20, self.height() - 40), m)

    def folge_setzen(self, schritte=None, aktuell=None):
        """S5 Teil 3 (Plan „Jede Kontur bearbeitbar“ Stufe 2): Schneidfolge in der Abwicklung zeigen (schritte =
        blech3d.folge_2d, aktuell = Index des Schritts, None = alle mit Nummern); ohne Argumente aus. Nur Anzeige."""
        schritte = list(schritte or ())
        if schritte != self.folge or aktuell != self.folge_akt:
            self.folge, self.folge_akt = schritte, aktuell
            self.update()

    def _folge_zeichnen(self, p, pkt):
        """Schneidfolge über der Abwicklung wie im 3D und in der Abwicklung des Rohrs (skizze_widget): geschnittene
        Schritte grau, der aktuelle dick orange, die übrigen blau; Einstich grüner Punkt mit Anfahrweg, Mikrostege
        gelb, Abfallschnitte rot gestrichelt, Leerweg von Einstich zu Einstich gestrichelt, Nummer im Kreis."""
        from PySide6.QtGui import QBrush, QColor, QPolygonF
        from .ansicht3d import (FOLGE_AKTUELL, FOLGE_FERTIG, FOLGE_HUB, FOLGE_LEER, FOLGE_OFFEN, FOLGE_START,
                                FOLGE_STEG, FOLGE_ZERTEILT)    # dieselben Farben wie die Schneidvorschau im 3D
        akt = self.folge_akt
        p.save()
        p.setBrush(Qt.NoBrush)

        def linie(z):
            return QPolygonF([pkt(x, y) for x, y in z])
        for i, x in enumerate(self.folge):
            if akt is None:
                f, w = FOLGE_OFFEN, 2.5
            elif i < akt:
                f, w = FOLGE_FERTIG, 2.5
            elif i == akt:
                f, w = FOLGE_AKTUELL, 4.5
            else:
                f, w = FOLGE_OFFEN, 1.5
            p.setPen(QPen(f, w, Qt.SolidLine, Qt.RoundCap))
            for z in x["zuege"]:
                p.drawPolyline(linie(z))
        bis = len(self.folge) if akt is None else akt + 1
        for v, n in zip(self.folge[:bis], self.folge[1:bis]):    # Leerweg: das Blech liegt flach, gerade Linie
            a, b = v.get("weiter") or v["start"], n["start"]
            if a is None or b is None:
                continue
            hub = n.get("hub") in ("sprung", "drehen")
            p.setPen(QPen(FOLGE_HUB if hub else FOLGE_LEER, 2.0 if hub else 1.3, Qt.DashLine))
            p.drawLine(pkt(*a), pkt(*b))
        fm = p.fontMetrics()
        for i, x in enumerate(self.folge):
            if akt is not None and i > akt:
                continue
            for st in x["stege"]:
                q = linie(st)
                p.setPen(QPen(FOLGE_STEG, 6.0, Qt.SolidLine, Qt.FlatCap))
                p.drawPolyline(q)
                m = q[len(q) // 2]
                p.setPen(QPen(FOLGE_STEG.darker(170), 1.0))
                p.setBrush(QBrush(FOLGE_STEG))
                p.drawPolygon(QPolygonF([QPointF(m.x(), m.y() - 5), QPointF(m.x() + 5, m.y()),
                                         QPointF(m.x(), m.y() + 5), QPointF(m.x() - 5, m.y())]))
                p.setBrush(Qt.NoBrush)
            for z in x["schnitte"] if not x["trenn"] else ():
                p.setPen(QPen(FOLGE_ZERTEILT, 2.5, Qt.DashLine))
                p.drawPolyline(linie(z))
            if x["start"] is None:
                continue
            s0 = pkt(*x["start"])
            if x["anfahrt"]:
                pa = pkt(*x["anfahrt"][0])
                p.setPen(QPen(FOLGE_START, 2.0))
                p.drawLine(pa, s0)
                p.drawEllipse(pa, 3.5, 3.5)
            p.setPen(QPen(QColor(Qt.white), 1.5))
            p.setBrush(QBrush(FOLGE_ZERTEILT if x["trenn"] else FOLGE_START))
            p.drawEllipse(s0, 4.5, 4.5)
            if akt is None or i == akt or len(self.folge) <= 30:
                t = str(x["nr"])
                r = max(8.0, fm.horizontalAdvance(t) / 2 + 4)
                m = QPointF(s0.x() + 8 + r, s0.y() - 8 - r)
                p.setPen(QPen(FOLGE_AKTUELL if i == akt else FOLGE_OFFEN, 1.2))
                p.setBrush(QBrush(QColor(Qt.white)))
                p.drawEllipse(m, r, r)
                p.drawText(QRectF(m.x() - r, m.y() - r, 2 * r, 2 * r), Qt.AlignCenter, t)
            p.setBrush(Qt.NoBrush)
        p.restore()

    # ------------------------------------------------------------------ Zeichnen und Ziehen (Plan 3D-Editor C5)
    def px(self, x, y):
        """mm im System der Eingaben -> Pixel (nach dem letzten Zeichnen)."""
        x0, y0, m, br, minx, miny = self._rahmen
        return QPointF(x0 + (x - minx) * m, y0 + (br - (y - miny)) * m)

    def mm(self, pos):
        """Pixel -> mm im System der Eingaben."""
        x0, y0, m, br, minx, miny = self._rahmen
        return (pos.x() - x0) / m + minx, br - (pos.y() - y0) / m + miny

    def _tol(self):
        return bz.FANG_PX / (self._rahmen[2] or 1)

    def _kontur_griffe(self):
        """P5 (Plan „Jede Kontur bearbeitbar“): Griffe der gewählten Innenkontur wie am Rohr: [(QPointF, Zeile,
        Griff)]; Griff = griff_kern (Maß, Drehung) bzw. {feld: 'ecke', i, punkt} für Eckpunkte eines Polygons."""
        art, _, nr = (self.markiert or "").partition(":")
        konturen = self.eingaben.get("konturen") or []
        if art != "kontur" or not nr.isdigit() or int(nr) >= len(konturen) or self._rahmen is None:
            return []
        r = int(nr)
        z = konturen[r]
        mitte = next(((x, y) for k, x, y in bz.kontur_mitten(self.eingaben, self.zuschnitt) if k == r), None)
        if mitte is None:
            return []
        out = [(self.px(mitte[0] + g["punkt"][0], mitte[1] + g["punkt"][1]), r, g) for g in bz.kontur_griffe(z)]
        out += [(self.px(mitte[0] + x, mitte[1] + y), r, dict(feld="ecke", i=i, punkt=(x, y), name=f"Punkt {i + 1}"))
                for i, (x, y) in enumerate(bz.polygon_ecken(z))]
        return out

    def _griffe_zeichnen(self, p):
        zs = self.zuschnitt
        p.setBrush(stil.farbe(design.WEISS))
        self._k_griffe = [] if self._neu is not None else self._kontur_griffe()
        for q, _, g in self._k_griffe:
            p.setPen(QPen(stil.farbe(design.KARTE), 1.5) if g["feld"] != "ecke"
                     else QPen(stil.farbe(FARBE_MARKIERT), 1.5))
            p.setBrush(stil.farbe(FARBE_MARKIERT) if g["feld"] != "ecke" else stil.farbe(design.KARTE))
            if g["feld"] in ("drehung", "ecke"):
                p.drawEllipse(q, 5.0 if g["feld"] == "drehung" else 4.0, 5.0 if g["feld"] == "drehung" else 4.0)
            else:
                p.drawRect(QRectF(q.x() - 4.5, q.y() - 4.5, 9, 9))
        p.setBrush(stil.farbe(design.KARTE))
        self._bezug_zeichnen(p)
        if len(self.mehrfach) >= 2 and not self.mini:
            self._mehrfach_zeichnen(p)
        if self.verletzt and self._ziehen:
            self._live_zeichnen(p)
        if self.live and self._ziehen and self._ziehen.get("jetzt") is not None \
                and not (self.verletzt and self._ziehen["t"][0] == "kontur"):   # S3: Maß steht an der Kontur
            j = self._ziehen["jetzt"]
            r_ = QRectF(j.x() + 14, j.y() + 10, p.fontMetrics().horizontalAdvance(self.live) + 10, 18)
            p.setPen(stil.farbe_fest(design.ROT) if self.verletzt else stil.farbe(design.TEXT))
            p.drawRect(r_)
            p.drawText(r_, Qt.AlignCenter, self.live)
        if self._neu is None and zs.get("punkte") and self.markiert == "teil" and not self.boegen():
            p.setPen(QPen(stil.farbe(FARBE_MARKIERT), 1.4))
            for x, y in zs["punkte"]:
                q = self.px(x, y)
                p.drawRect(QRectF(q.x() - 3.5, q.y() - 3.5, 7, 7))
        if self._neu is not None:
            pk = list(self._neu) + ([self._maus] if self._maus else [])
            p.setPen(QPen(stil.farbe(FARBE_MARKIERT), 1.8, Qt.DashLine if self._maus else Qt.SolidLine))
            if len(pk) > 1:
                p.drawPolyline([self.px(*q) for q in pk])
            p.setPen(QPen(stil.farbe(FARBE_MARKIERT), 1.4))
            for i, q in enumerate(self._neu):
                c = self.px(*q)
                p.drawRect(QRectF(c.x() - 3.5, c.y() - 3.5, 7, 7))
                if i == 0 and len(self._neu) >= 3:
                    p.drawEllipse(c, 7, 7)
            p.setPen(stil.farbe("#333333"))
            text = ("Außenkontur zeichnen: Punkte anklicken (Umschalt = waagerecht/senkrecht), auf den ersten Punkt, "
                    "Doppelklick oder Eingabe schließt; Rücktaste nimmt den letzten zurück, Esc bricht ab")
            if self._maus:
                text += f"  ·  x {zahl_als_text(self._maus[0], 1)}  y {zahl_als_text(self._maus[1], 1)}"
            p.drawText(QRectF(8, self.height() - 22, self.width() - 16, 18), Qt.AlignLeft | Qt.AlignVCenter, text)

    def boegen(self):
        """Außenkontur mit Bögen (DXF-Import)? Dann keine Eckgriffe, erst 'Bögen in Eckpunkte umwandeln'."""
        try:
            return self.eingaben.get("form") == blech.POLYGON and \
                any(b for *_, b in sw.punkte_roh(self.eingaben.get("punkte")))
        except ValueError:
            return False

    def boegen_aufloesen(self):
        """Bögen der Außenkontur in Eckpunkte (wie gerechnet, höchstens 0,02 mm Abweichung) zum Bearbeiten."""
        self._melden(dict(self.eingaben, punkte=bz.text(sw.punkte(self.eingaben.get("punkte")))))

    def zeichnen_starten(self):
        """Außenkontur neu mit Klicks zeichnen (ersetzt Rechteck bzw. Polygon beim Schließen)."""
        if self._rahmen is None:
            return
        self._neu, self._maus = [], None
        self.setCursor(Qt.CrossCursor)
        self.setFocus()
        self.update()

    def zeichnen_abbrechen(self):
        self._neu, self._maus = None, None
        self.unsetCursor()
        self.update()

    def zeichnen_schliessen(self):
        pk = self._neu or []
        if len(pk) >= 2 and math.dist(pk[0], pk[-1]) < 1e-6:
            pk = pk[:-1]
        self.zeichnen_abbrechen()
        if len(pk) >= 3:
            self._melden(dict(self.eingaben, form=blech.POLYGON, punkte=bz.text(pk)))

    def als_polygon(self):
        """Rechteck (bzw. Abwicklung des Kantteils) als Polygon mit vier Ecken übernehmen, z. B. zum Abrunden."""
        if self.zuschnitt and not self.zuschnitt.get("punkte"):
            self._melden(dict(self.eingaben, form=blech.POLYGON,
                              punkte=bz.text(bz.polygon_aus(self.eingaben, self.zuschnitt))))

    def _kontur_aendern(self, r, aenderung):
        """P5: Eckpunkte der Innenkontur r ändern: aenderung(z) -> {punkte, x, y} oder None, an der Kontur mit
        festgehaltener Lage (bz.festgehalten); ein Schritt für Rückgängig."""
        e = bz.festgehalten(self.eingaben, self.zuschnitt)
        neu = aenderung(e["konturen"][r])
        if not neu:
            return
        e["konturen"][r].update(neu)
        self._melden(e)

    def _melden(self, e):
        self.eingaben = e
        try:
            self.zuschnitt = blech.zuschnitt(e)
        except ValueError:
            pass
        self.update()
        self.geaendert.emit(e)

    def _punkt(self, pos, tasten=Qt.NoModifier):
        x, y = self.mm(pos)
        q = (bz.fangen(x, self.raster), bz.fangen(y, self.raster))
        if tasten & Qt.ShiftModifier and self._neu:
            q = bz.rechtwinklig(self._neu[-1], q)
        return q

    def treffer(self, pos):
        """Was liegt unter der Maus: ('ecke', i), ('kontur', Zeile), ('biegung', i), ('kante', Name) oder None."""
        zs = self.zuschnitt
        if not zs or self._rahmen is None:
            return None
        q, tol = self.mm(pos), self._tol()
        e = self.eingaben
        nah = [(math.hypot(pos.x() - p_.x(), pos.y() - p_.y()), i, r, g) for i, (p_, r, g) in enumerate(self._k_griffe)]
        nah = [x for x in nah if x[0] <= bz.FANG_PX]
        if nah:                         # P5: Griff der gewählten Innenkontur (Maß, Drehung, Eckpunkt)
            _, _, r, g = min(nah, key=lambda x: (x[0], x[1]))
            return ("pecke", (r, g["i"])) if g["feld"] == "ecke" else ("griff", (r, g))
        if zs.get("punkte") and not self.boegen():
            i = bz.naechste_ecke(zs["punkte"], q, tol)
            if i is not None:
                return ("ecke", i)
        kand = [(math.dist(q, (x, y)), r) for r, x, y in bz.kontur_mitten(e, zs)
                if math.dist(q, (x, y)) <= bz.kontur_radius(e["konturen"][r]) + tol]
        if kand:
            return ("kontur", min(kand)[1])
        minx = min((x for x, _ in zs.get("punkte") or ()), default=0.0)
        miny = min((y for _, y in zs.get("punkte") or ()), default=0.0)
        for i, (lage, *_rest) in enumerate(zs.get("biegungen") or ()):
            if abs(q[1] - miny - lage) <= tol and minx - tol <= q[0] <= minx + zs["laenge"] + tol:
                return ("biegung", i)
        if not zs.get("punkte"):
            lg, br = zs["laenge"], zs["breite"]
            if abs(q[0] - lg) <= tol and -tol <= q[1] <= br + tol:
                return ("kante", "rechts")
            if abs(q[1] - br) <= tol and -tol <= q[0] <= lg + tol:
                return ("kante", "oben")
            if abs(q[1]) <= tol and -tol <= q[0] <= lg + tol and e.get("art") == blech.KANTTEIL:
                return ("kante", "unten")
        return None

    def mousePressEvent(self, ereignis):
        if self.mini or self._rahmen is None:
            return
        pos = ereignis.position()
        if self._neu is not None:
            if ereignis.button() == Qt.LeftButton:
                q = self._punkt(pos, ereignis.modifiers())
                if len(self._neu) >= 3 and (self.px(*self._neu[0]) - pos).manhattanLength() <= 2 * bz.FANG_PX:
                    self.zeichnen_schliessen()
                    return
                if not self._neu or q != self._neu[-1]:
                    self._neu.append(q)
                self.update()
            return
        if ereignis.button() != Qt.LeftButton:
            return
        t = self.treffer(pos)
        art = t[0] if t else None
        if art in ("griff", "pecke"):   # P5: Griff ziehen, die Kontur bleibt gewählt
            self._ziehen = dict(t=t, start=self.mm(pos), e=json.loads(json.dumps(self.eingaben)), neu=None, jetzt=pos)
            self._fest = self._rahmen
            self._live_start(t[1][0])
            return
        if art == "kontur" and ereignis.modifiers() & Qt.ShiftModifier and not self.mini:
            self.mehrfach_umschalten(t[1])      # S4: Umschalt+Klick nimmt in die Auswahl auf bzw. heraus
            return
        if art != "kontur" or t[1] not in self.mehrfach:
            self.mehrfach = []
        mid = {"kontur": f"kontur:{t[1]}" if t else None, "biegung": f"biegung:{t[1]}" if t else None}.get(art, "teil")
        self.markieren(mid)
        self.gewaehlt.emit(mid)
        if t:
            self._ziehen = dict(t=t, start=self.mm(pos), e=json.loads(json.dumps(self.eingaben)), neu=None)
            self._fest = self._rahmen
            if art == "kontur":
                self._live_start(t[1])

    def mouseMoveEvent(self, ereignis):
        if self.mini or self._rahmen is None:
            return
        pos = ereignis.position()
        if self._neu is not None:
            self._maus = self._punkt(pos, ereignis.modifiers())
            self.update()
            return
        z = self._ziehen
        if z is None:
            t = self.treffer(pos)
            self.setCursor(Qt.SizeAllCursor if t and t[0] in ("ecke", "kontur", "griff", "pecke") else
                           Qt.SizeVerCursor if t and (t[0] == "biegung" or t[1] in ("oben", "unten")) else
                           Qt.SizeHorCursor if t else Qt.ArrowCursor)
            return
        x, y = self.mm(pos)
        z["jetzt"] = pos
        if z["t"][0] in ("griff", "pecke"):     # P5: Maße fangen selbst (0,5 mm / 1°), Alt = frei
            an = not (ereignis.modifiers() & Qt.AltModifier)
            dx, dy = x - z["start"][0], y - z["start"][1]
            try:
                neu = self.griff_gezogen(z["e"], z["t"], dx, dy, an)
                zs = blech.zuschnitt(neu) if neu else None
            except (ValueError, TypeError, IndexError):
                return
            if neu and zs:
                z["neu"] = neu
                self.eingaben, self.zuschnitt = neu, zs
                self._live_pruefen(z, False)
            self.update()
            return
        dx = bz.fangen(x - z["start"][0], self.raster)
        dy = bz.fangen(y - z["start"][1], self.raster)
        try:
            neu = self.gezogen(z["e"], z["t"], dx, dy)
            zs = blech.zuschnitt(neu)
        except (ValueError, TypeError, IndexError):
            return
        z["neu"] = neu
        self.eingaben, self.zuschnitt = neu, zs
        if z["t"][0] == "kontur":
            self._live_pruefen(z, not (ereignis.modifiers() & Qt.AltModifier))
            if len(self.mehrfach) >= 2 and z["t"][1] in self.mehrfach:
                self._gruppe_mitziehen(z)
        self.update()

    # ------------------------------------------------------------------ S3 Live-Prüfung beim Ziehen
    def _live_start(self, zeile):
        """Live-Prüfung für die gezogene Kontur vorbereiten (übrige Konturen einmal, live_pruefung.Blech)."""
        from . import live_pruefung as lp
        self.verletzt = []
        try:
            self._live_pr = lp.Blech(self.eingaben, self.zuschnitt, zeile)
            self._live_pr_zeile = zeile
        except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError, AttributeError):
            self._live_pr = None

    def _live_pruefen(self, z, fangen):
        """Regeln der gezogenen Kontur prüfen; beim Verschieben am Mindestabstand fangen (E4, Alt = frei)."""
        from . import live_pruefung as lp
        pr = self._live_pr
        ks = (self.eingaben or {}).get("konturen") or []
        if pr is None or self._live_pr_zeile >= len(ks):
            self.verletzt = []
            return
        k = ks[self._live_pr_zeile]
        try:
            if fangen:
                f = pr.fangen(k, ("x", "s"))
                if (f.get("x"), f.get("y")) != (k.get("x"), k.get("y")):
                    k["x"], k["y"] = f.get("x"), f.get("y")
                    self.zuschnitt = blech.zuschnitt(self.eingaben)
            self.verletzt = pr.pruefen(k)
        except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError):
            self.verletzt = []
        t = lp.kurztext(self.verletzt)
        if z["t"][0] == "kontur":
            self.live = t
        elif t:
            self.live = (self.live + " · " if self.live else "") + t

    def _live_zeichnen(self, p):
        """S3: gezogene Kontur rot umrandet, kritischer Abstand als Maß."""
        pr = self._live_pr
        if pr is None:
            return
        rot = stil.farbe_fest(design.ROT)
        def _px(q):
            return self.px(q[0] + pr.minx, q[1] + pr.miny)
        p.save()
        p.setBrush(Qt.NoBrush)
        gesehen = set()
        for v in self.verletzt:
            lin = v.get("linie")
            if lin and id(lin) not in gesehen:
                gesehen.add(id(lin))
                p.setPen(QPen(rot, 3.0))
                p.drawPolygon(QPolygonF([_px(q) for q in lin]))
        fm = p.fontMetrics()
        for v in self.verletzt[:3]:
            pa, pb = _px(v["a"]), _px(v["b"])
            p.setPen(QPen(rot, 1.6, Qt.DashLine))
            p.drawLine(pa, pb)
            r_ = QRectF((pa.x() + pb.x()) / 2 + 8, (pa.y() + pb.y()) / 2 - 26, fm.horizontalAdvance(v["text"]) + 10, 18)
            p.setPen(QPen(rot, 1.2))
            p.setBrush(stil.farbe(design.KARTE))
            p.drawRect(r_)
            p.drawText(r_, Qt.AlignCenter, v["text"])
            p.setBrush(Qt.NoBrush)
        p.restore()

    def gezogen(self, e, t, dx, dy):
        """Eingaben e, nachdem das Merkmal t um (dx, dy) mm gezogen wurde (ValueError, wenn es so nicht geht)."""
        e = json.loads(json.dumps(e))
        art, i = t
        if art == "ecke":
            pk = sw.punkte(e.get("punkte"))
            pk[i] = (round(pk[i][0] + dx, 3), round(pk[i][1] + dy, 3))
            e["punkte"] = bz.text(pk)
        elif art == "kontur":
            zs = blech.zuschnitt(e)
            _, cx, cy = next(m for m in bz.kontur_mitten(e, zs) if m[0] == i)
            e["konturen"][i].update(x=round(cx + dx, 3), y=round(cy + dy, 3))
        elif art == "biegung":
            e["schenkel"] = bz.schenkel_ziehen(e.get("schenkel") or [], i, dy)
        elif i == "unten":
            e["schenkel"] = bz.schenkel_ziehen(e.get("schenkel") or [], -1, -dy)
        elif i == "oben" and e.get("art") == blech.KANTTEIL:
            e["schenkel"] = bz.schenkel_ziehen(e.get("schenkel") or [], len(e.get("schenkel") or []), dy)
        elif i == "oben":
            e["breite"] = round(_z_pos(e.get("breite"), dy), 3)
        else:
            schl = "kantlaenge" if e.get("art") == blech.KANTTEIL else "laenge"
            e[schl] = round(_z_pos(e.get(schl), dx), 3)
        return e

    def griff_gezogen(self, e, t, dx, dy, an=True):
        """P5: Eingaben e, nachdem der Griff t ('griff', (Zeile, Griff)) bzw. Eckpunkt ('pecke', (Zeile, i)) um
        (dx, dy) mm gezogen wurde, oder None (ungültig, z. B. zwei Punkte aufeinander)."""
        art, (r, x) = t
        e = bz.festgehalten(e, blech.zuschnitt(e)) if art == "pecke" else json.loads(json.dumps(e))
        z = e["konturen"][r]
        if art == "griff":
            neu, self.live = bz.griff_gezogen(z, x, dx, dy, an)
        else:
            px, py = bz.polygon_ecken(z)[x]
            neu = bz.polygon_ecke_neu(z, x, (px + dx, py + dy), 0.5 if an else 0.0)
            self.live = f"Punkt {x + 1}" if neu else "Punkte lägen aufeinander"
            if neu is None:
                return None
        for k_, v in neu.items():
            if v is None:
                z.pop(k_, None)
            else:
                z[k_] = v
        return e

    def mouseReleaseEvent(self, ereignis):
        z, self._ziehen = self._ziehen, None
        self.live = ""
        self._fest = None
        self.verletzt, self._live_pr = [], None
        if z and not z.get("neu") and z["t"][0] == "kontur" and self.mehrfach:
            self.mehrfach = []          # S4: Klick ohne Ziehen auf ein Glied der Auswahl: nur noch diese Kontur
        if z and z.get("neu"):
            self._melden(z["neu"])
        self.update()

    def mouseDoubleClickEvent(self, ereignis):
        if self._neu is not None:
            self.zeichnen_schliessen()
            return
        bf = next((b for b in self._bezug_felder if b[0].adjusted(-3, -3, 3, 3).contains(ereignis.position())), None)
        if bf is not None:                      # S4: Maß der Maßkette eingeben
            self.bezug_bearbeiten(bf)

    # ------------------------------------------------------------------ S4 Teil 2: Mehrfachauswahl
    def mehrfach_umschalten(self, zeile):
        """Kontur zeile in die Mehrfachauswahl aufnehmen bzw. herausnehmen (die gewählte Kontur ist der Bezug)."""
        akt = int(self.markiert.split(":")[1]) if (self.markiert or "").startswith("kontur:") else None
        if not self.mehrfach and akt is not None and akt != zeile:
            self.mehrfach = [akt]
        if zeile in self.mehrfach:
            self.mehrfach.remove(zeile)
        else:
            self.mehrfach.append(zeile)
        if self.mehrfach and akt not in self.mehrfach:
            self.markieren(f"kontur:{self.mehrfach[0]}")
            self.gewaehlt.emit(f"kontur:{self.mehrfach[0]}")
        self.update()

    def _gruppe_mitziehen(self, z):
        """Die übrigen Konturen der Auswahl wandern um denselben Weg wie die gezogene."""
        from . import bezug_kern as bk
        r0 = z["t"][1]
        try:
            alt_m = {i: (cx, cy) for i, cx, cy in bz.kontur_mitten(z["e"], blech.zuschnitt(z["e"]))}
            neu_m = {i: (cx, cy) for i, cx, cy in bz.kontur_mitten(self.eingaben, self.zuschnitt)}
        except (ValueError, TypeError, KeyError):
            return
        if r0 not in alt_m or r0 not in neu_m:
            return
        dx, dy = neu_m[r0][0] - alt_m[r0][0], neu_m[r0][1] - alt_m[r0][1]
        neu = bk.gruppe_blech(z["e"], blech.zuschnitt(z["e"]), [r for r in self.mehrfach if r != r0], dx, dy)
        e = json.loads(json.dumps(self.eingaben))
        for r, n in neu.items():
            e["konturen"][r].update(n)
        self.eingaben = e
        z["neu"] = e

    def _gruppe_setzen(self, neu):
        if not neu:
            return neu
        e = bz.festgehalten(self.eingaben, self.zuschnitt)
        for r, n in neu.items():
            e["konturen"][r].update(n)
        self._melden(e)
        return neu

    def gruppe_ausrichten(self, achse):
        from . import bezug_kern as bk
        return self._gruppe_setzen(bk.ausrichten_blech(self.eingaben, self.zuschnitt, self.mehrfach,
                                                        self.mehrfach[0], achse))

    def gruppe_verteilen(self, achse):
        from . import bezug_kern as bk
        return self._gruppe_setzen(bk.verteilen_blech(self.eingaben, self.zuschnitt, self.mehrfach, achse))

    def mehrfach_aufheben(self):
        self.mehrfach = []
        self.update()

    def _mehrfach_zeichnen(self, p):
        from . import skizze as sk
        p.save()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(stil.farbe_fest(design.AKZENT), 2.0, Qt.DashLine))
        for i, cx, cy in bz.kontur_mitten(self.eingaben, self.zuschnitt):
            if i in self.mehrfach:
                pts = sk.umriss_kontur(self.eingaben["konturen"][i]) or []
                if len(pts) >= 2:
                    p.drawPolygon(QPolygonF([self.px(cx + dx, cy + dy) for dx, dy in pts]))
        p.restore()

    # ------------------------------------------------------------------ S4 Bezugsmaße
    def _bezug_zeichnen(self, p):
        """Maßkette der gewählten Kontur: Abstand der Mitte zu den Rändern des Zuschnitts und zum Nachbarn."""
        from . import bezug_kern as bk, rechnen
        self._bezug_felder = []
        if self.mini or self._neu is not None or not (self.markiert or "").startswith("kontur:") or \
                (self._ziehen and self._ziehen["t"][0] in ("griff", "pecke")):
            return
        try:
            r = int(self.markiert.split(":")[1])
            kette = bk.kette_blech(self.eingaben, self.zuschnitt, r)
        except (ValueError, TypeError, IndexError, KeyError):
            return
        blau = stil.farbe_fest(design.AKZENT)
        p.save()
        fm = p.fontMetrics()
        for mass in kette:
            if mass["achse"] == "x":
                ab = -14 if mass["art"] == "nachbar" else 0
                pa, pb = self.px(mass["von"], mass["y"]), self.px(mass["bis"], mass["y"])
                pa.setY(pa.y() - 16 + ab)
                pb.setY(pb.y() - 16 + ab)
            else:
                ab = 14 if mass["art"] == "nachbar" else 0
                pa, pb = self.px(mass["x"], mass["von"]), self.px(mass["x"], mass["bis"])
                pa.setX(pa.x() + 16 + ab)
                pb.setX(pb.x() + 16 + ab)
            if abs(pb.x() - pa.x()) + abs(pb.y() - pa.y()) < 2:
                continue
            p.setPen(QPen(blau, 1.0))
            p.drawLine(pa, pb)
            for sp, ge in ((pa, pb), (pb, pa)):
                dx, dy = ge.x() - sp.x(), ge.y() - sp.y()
                lg = (dx * dx + dy * dy) ** 0.5 or 1.0
                ux, uy = dx / lg, dy / lg
                p.drawLine(sp, QPointF(sp.x() + ux * 6 - uy * 2.5, sp.y() + uy * 6 + ux * 2.5))
                p.drawLine(sp, QPointF(sp.x() + ux * 6 + uy * 2.5, sp.y() + uy * 6 - ux * 2.5))
            t = rechnen.zahl(mass["wert"], 1)
            br = fm.horizontalAdvance(t) + 6
            c = (pa + pb) / 2
            rr = QRectF(c.x() - br / 2, c.y() - 14, br, 13) if mass["achse"] == "x" else QRectF(c.x() + 3, c.y() - 6, br, 13)
            p.fillRect(rr, stil.farbe(design.KARTE))
            p.setPen(blau)
            p.drawText(rr, Qt.AlignCenter, t)
            self._bezug_felder.append((rr, mass, r))
        p.restore()

    def bezug_bearbeiten(self, bf):
        """Doppelklick auf ein Maß der Kette: Eingabefeld (Enter übernimmt, Esc bricht ab)."""
        from . import bezug_kern as bk
        from .rechenfeld import RechenFeld
        rr, mass, r = bf
        f = RechenFeld(mass["wert"], {}, einheit="mm", parent=self)
        f.setFixedWidth(90)
        f.setToolTip(f"Maß {bk.text(mass)} (Kontur {r + 1}); Enter übernimmt, Esc bricht ab")
        f.move(int(rr.center().x() - 45), int(rr.top() - 4))
        f.selectAll()
        f.show()
        f.setFocus()
        self._feld = f

        def fertig(wert):
            self.bezug_setzen(r, mass, wert)
            f.deleteLater()
            self._feld = None
        f.wert_geaendert.connect(fertig)
        return f

    def bezug_setzen(self, r, mass, wert):
        """Maß der Kette auf wert setzen: Kontur r rückt (ein Rückgängig-Schritt)."""
        from . import bezug_kern as bk
        neu = bk.setzen_blech(self.eingaben, self.zuschnitt, r, mass, wert)
        if not neu:
            return False
        self._kontur_aendern(r, lambda z: neu)
        return True

    def keyPressEvent(self, ereignis):
        if self._neu is None:
            return super().keyPressEvent(ereignis)
        k = ereignis.key()
        if k == Qt.Key_Escape:
            self.zeichnen_abbrechen()
        elif k in (Qt.Key_Return, Qt.Key_Enter):
            self.zeichnen_schliessen()
        elif k == Qt.Key_Backspace and self._neu:
            self._neu.pop()
            self.update()

    def contextMenuEvent(self, ereignis):
        if self.mini or self._rahmen is None or self._neu is not None:
            return
        menue = self.menue(ereignis.pos())
        if menue is not None and not menue.isEmpty():
            menue.exec(ereignis.globalPos())

    def menue(self, pos):
        """Kontextmenü an der Stelle pos: Ecke abrunden/fasen, Punkt löschen/einfügen, Außenkontur zeichnen."""
        zs = self.zuschnitt
        if not zs:
            return None
        m = QMenu(self)
        q, tol = self.mm(QPointF(pos)), self._tol()
        t = self.treffer(QPointF(pos))
        if t and t[0] == "kontur" and len(self.mehrfach) >= 2 and t[1] in self.mehrfach:   # S4: Mehrfachauswahl
            b = self.mehrfach[0]
            m.addAction(f"Waagerecht ausrichten (Höhe wie Kontur {b + 1})", lambda: self.gruppe_ausrichten("y"))
            m.addAction(f"Senkrecht ausrichten (Lage wie Kontur {b + 1})", lambda: self.gruppe_ausrichten("x"))
            a = m.addAction("Waagerecht gleichmäßig verteilen", lambda: self.gruppe_verteilen("x"))
            a.setEnabled(len(self.mehrfach) >= 3)
            a = m.addAction("Senkrecht gleichmäßig verteilen", lambda: self.gruppe_verteilen("y"))
            a.setEnabled(len(self.mehrfach) >= 3)
            m.addSeparator()
            m.addAction("Auswahl aufheben", self.mehrfach_aufheben)
            return m
        if t and t[0] == "pecke":       # P5: Eckpunkt eines Polygons (Innenkontur) löschen
            r, i = t[1]
            z = self.eingaben["konturen"][r]
            a = m.addAction(f"Punkt {i + 1} löschen",
                            lambda: self._kontur_aendern(r, lambda z_: bz.polygon_ecke_weg(z_, i)))
            a.setEnabled(bz.polygon_ecke_weg(z, i) is not None)
            return m
        art, _, nr = (self.markiert or "").partition(":")
        if art == "kontur" and nr.isdigit() and int(nr) < len(self.eingaben.get("konturen") or ()):
            r = int(nr)                 # P5: Punkt auf einer Kante des gewählten Polygons einfügen
            z = self.eingaben["konturen"][r]
            ecken = [p_ for p_, rr, g in self._k_griffe if rr == r and g["feld"] == "ecke"]
            for i in range(len(ecken)):
                a_, b_ = ecken[i], ecken[(i + 1) % len(ecken)]
                if _abstand_strecke(QPointF(pos), a_, b_) <= bz.FANG_PX:
                    m.addAction("Punkt einfügen",
                                lambda i=i: self._kontur_aendern(r, lambda z_: bz.polygon_ecke_dazu(z_, i)))
                    return m
        pk = list(zs.get("punkte") or ()) if not self.boegen() else []
        if self.boegen():
            m.addAction("Bögen in Eckpunkte umwandeln", self.boegen_aufloesen)
        i = bz.naechste_ecke(pk, q, tol) if pk else None
        if i is not None:
            m.addAction("Ecke abrunden …", lambda: self._ecke_fragen(i, "runden"))
            m.addAction("Ecke fasen …", lambda: self._ecke_fragen(i, "fasen"))
            a = m.addAction("Punkt löschen", lambda: self.ecke_aendern(bz.punkt_weg, i))
            a.setEnabled(len(pk) > 3)
        elif pk and (k := bz.naechste_kante(pk, q, tol)) is not None:
            f = (round(bz.fangen(k[1][0], self.raster), 3), round(bz.fangen(k[1][1], self.raster), 3))
            m.addAction("Punkt einfügen", lambda: self.ecke_aendern(bz.punkt_einfuegen, k[0], f))
        if not zs.get("punkte"):
            m.addAction("Als Polygon bearbeiten", self.als_polygon)
        m.addAction("Außenkontur neu zeichnen", self.zeichnen_starten)
        return m

    def _ecke_fragen(self, i, art):
        w, ok = QInputDialog.getDouble(self, "Ecke abrunden" if art == "runden" else "Ecke fasen",
                                       "Radius [mm]" if art == "runden" else "Fase je Kante [mm]", 5.0, 0.1, 10000, 1)
        if ok:
            self.ecke_aendern(bz.ecke_runden if art == "runden" else bz.ecke_fasen, i, w)

    def ecke_aendern(self, fn, *args):
        """Außenkontur mit fn(Punkte, *args) ändern; Fehler als Meldung."""
        try:
            pk = fn(sw.punkte(self.eingaben.get("punkte")), *args)
        except ValueError as x:
            einblendung.melden(self, str(x))
            return False
        self._melden(dict(self.eingaben, form=blech.POLYGON, punkte=bz.text(pk)))
        return True

    def _kontur(self, p, z, c, m):
        art = z.get("art")
        if z.get("linien"):                     # DXF-Import: Gravur bzw. offene Schnittlinie wie gezeichnet
            for zug in z["linien"]:
                p.drawPolyline([QPointF(c.x() + float(x) * m, c.y() - float(y) * m) for x, y in zug])
        elif blech.drehung(z):                    # gedreht (3E-4b): Umriss als Linienzug
            zug = blech.kontur_umriss(z, 10)
            if zug:
                p.drawPolyline([QPointF(c.x() + x * m, c.y() - y * m) for x, y in zug])
        elif art in (sw.BOHRUNG, sw.SENKUNG):
            r = sw._z(z.get("d")) / 2 * m
            p.drawEllipse(c, r, r)
        elif art == sw.LANGLOCH:
            lg, b = sw._z(z.get("l")) * m, sw._z(z.get("b")) * m
            if z.get("quer"):           # Längsrichtung quer zum Zuschnitt (aus dem STEP-Import)
                lg, b = b, lg
            p.drawRoundedRect(QRectF(c.x() - lg / 2, c.y() - b / 2, lg, b), min(lg, b) / 2, min(lg, b) / 2)
        elif art == sw.RECHTECK:
            b, h, r = sw._z(z.get("b")) * m, sw._z(z.get("h")) * m, sw._z(z.get("r")) * m
            p.drawRoundedRect(QRectF(c.x() - b / 2, c.y() - h / 2, b, h), r, r)
        elif art == sw.POLYGON:
            try:
                pk = sw.punkte(z.get("punkte"))
            except ValueError:
                return
            if len(pk) >= 3:
                mx, my = sum(x for x, _ in pk) / len(pk), sum(y for _, y in pk) / len(pk)
                pfad = QPainterPath(QPointF(c.x() + (pk[0][0] - mx) * m, c.y() - (pk[0][1] - my) * m))
                for x, y in pk[1:]:
                    pfad.lineTo(QPointF(c.x() + (x - mx) * m, c.y() - (y - my) * m))
                pfad.closeSubpath()
                p.drawPath(pfad)
        elif art == sw.TEXT_GRAVUR:      # Einstrich-Schrift wie graviert (y nach oben)
            for zug in gravur_text.gedreht(gravur_text.linien(z.get("text"), sw._z(z.get("hoehe"))), z.get("winkel")):
                p.drawPolyline([QPointF(c.x() + x * m, c.y() - y * m) for x, y in zug])
        else:
            p.drawRect(QRectF(c.x() - 4, c.y() - 4, 8, 8))
        n = int(sw._z(z.get("anzahl")) or 1)
        if n > 1 and not self.mini:
            p.drawText(QPointF(c.x() + 6, c.y() - 6), f"{n} ×")

    def _seitenansicht(self, p, feld, m_abw=None):
        """Seitenansicht im Maßstab der Abwicklung (kleiner, wenn sie sonst nicht passt); Maße außen an den
        Schenkeln."""
        pk = blech.querschnitt(self.eingaben)
        if len(pk) < 2:
            return
        xs, ys = [x for x, _ in pk], [y for _, y in pk]
        w, h = max(max(xs) - min(xs), 1), max(max(ys) - min(ys), 1)
        m = min((feld.width() - 80) / w, (feld.height() - 70) / h, m_abw or 1e9)
        ox = feld.x() + 20 + (feld.width() - 40 - w * m) / 2 - min(xs) * m
        oy = feld.y() + 30 + (feld.height() - 50 + h * m) / 2 + min(ys) * m
        p.setPen(stil.farbe("#333333"))
        p.drawText(QPointF(feld.x(), feld.y() - 8), "Seitenansicht (Außenmaße)")
        p.setPen(QPen(stil.farbe(FARBE_LINIE), min(max(2.0, sw._z(self.eingaben.get("dicke")) * m), 8.0)))
        for (x1, y1), (x2, y2) in zip(pk, pk[1:]):
            p.drawLine(QPointF(ox + x1 * m, oy - y1 * m), QPointF(ox + x2 * m, oy - y2 * m))
        p.setPen(stil.farbe("#333333"))
        schenkel = [z for z in self.eingaben.get("schenkel") or [] if sw._z(z.get("laenge")) > 0]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)          # Maße von der Mitte weg nach außen schieben
        for (x1, y1), (x2, y2), z in zip(pk, pk[1:], schenkel):
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
            dx, dy = cx - mx, cy - my
            n = (dx * dx + dy * dy) ** 0.5 or 1
            px, py = ox + cx * m + dx / n * 16, oy - cy * m - dy / n * 16
            p.drawText(QRectF(px - 30, py - 8, 60, 16), Qt.AlignCenter, zahl_als_text(z["laenge"], 1))


class TafelBild(QWidget):
    """Tafelbelegung zum Ansehen (Patrick 03.11.2026): je unterschiedlicher Tafel die Tafel maßstäblich mit Rand, den
    Teilen (Außenkontur im Hüllrechteck, gedreht wo die Lage es verlangt) und bei der letzten Tafel der belegten
    Fläche (gestrichelt), die als Material gerechnet wird."""

    def __init__(self):
        super().__init__()
        self.belegung, self.formen, self.text = None, None, ""
        self.setMinimumHeight(150)
        self.setToolTip("Tafelbelegung wie im Richtpreis gerechnet: Teile als Hüllrechteck mit Steg auf dem günstigsten "
                        "Tafelformat; die letzte Tafel zählt nur mit der belegten Fläche (gestrichelt). Doppelklick: groß "
                        "anzeigen.")

    def setzen(self, belegung, formen=None, text=""):
        """formen: Umriss aus blech.form_bild (ein Teil) oder {Beschriftung: Umriss} (gemeinsame Tafel)."""
        self.belegung, self.text = belegung, text
        self.formen = formen if formen is None or "innen" not in formen else {None: formen}
        self.update()

    def mouseDoubleClickEvent(self, _):
        self.gross()

    def gross(self, zeigen=True):
        """Tafelbelegung groß in einem eigenen Fenster (Doppelklick)."""
        d = QDialog(self)
        d.setWindowTitle("Tafelbelegung")
        lay = QVBoxLayout(d)
        bild = TafelBild()
        bild.belegung, bild.formen, bild.text = self.belegung, self.formen, self.text
        lay.addWidget(bild, 1)
        k = QDialogButtonBox(QDialogButtonBox.Close)
        k.rejected.connect(d.reject)
        lay.addWidget(k)
        t = self.belegung
        n = len((t or {}).get("bilder") or ()) or 1
        verh = (t["format"][1] / t["format"][0]) if t else 0.5
        d.resize(1200, int(min(800, max(300, 1180 / n * verh + 110))))
        if zeigen:
            d.exec()
        return d

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), stil.farbe(design.WEISS))
        p.setPen(stil.farbe(design.TEXT))
        p.drawText(QRectF(6, 2, self.width() - 12, 18), Qt.AlignLeft | Qt.AlignVCenter, self.text)
        t = self.belegung
        if not t or not t.get("bilder"):
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, "Keine Tafelbelegung (Zuschnitt passt auf kein "
                       "Tafelformat oder pauschaler Verschnitt)")
            return
        l, b = t["format"]
        n = len(t["bilder"])
        feld_b = (self.width() - 12 - 10 * (n - 1)) / n
        m = min(feld_b / l, (self.height() - 44) / b)
        for i, bild in enumerate(t["bilder"]):
            ox, oy = 6 + i * (feld_b + 10), 24
            p.setPen(QPen(stil.farbe(design.TEXT_GRAU), 1))
            p.setBrush(stil.farbe(design.NEUTRAL_FLAECHE))
            p.drawRect(QRectF(ox, oy, l * m, b * m))
            for x, y, tl, tb, gedreht, *text in bild["teile"]:
                self._teil(p, ox + x * m, oy + (b - y - tb) * m, tl * m, tb * m, text[0] if text else None)
                if text and text[0] and min(tl, tb) * m >= 9:     # gemeinsame Tafel: Pos. im Teil
                    p.setPen(stil.farbe(design.TEXT))
                    p.drawText(QRectF(ox + x * m, oy + (b - y - tb) * m, tl * m, tb * m), Qt.AlignCenter,
                               str(text[0]))
            if bild.get("rest"):
                rl, rb = bild["rest"]
                p.setPen(QPen(stil.farbe(design.ROT), 1.2, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(QRectF(ox, oy + (b - rb) * m, rl * m, rb * m))
            p.setPen(stil.farbe(design.TEXT))
            beschr = (bild.get("titel") or f"{bild['anzahl']} × Tafel, {len(bild['teile'])} Teile"
                      if not bild.get("rest") else
                      f"letzte Tafel: {len(bild['teile'])} Teile, gerechnet {bild['rest'][0]:.0f} × "
                      f"{bild['rest'][1]:.0f} mm")
            p.drawText(QRectF(ox, oy + b * m + 2, l * m, 16), Qt.AlignLeft | Qt.AlignVCenter, beschr)

    def _teil(self, p, x, y, w, h, beschriftung=None):
        """Ein Teil in seiner Zelle: Außenkontur (sonst Hüllrechteck) und Innenkonturen rot; um 90° gedreht, wenn die
        Zelle anders liegt als der Zuschnitt."""
        f = (self.formen or {}).get(beschriftung) or (self.formen or {}).get(None)
        p.setPen(QPen(stil.farbe(FARBE_LINIE), 1))
        p.setBrush(stil.farbe(design.EINGABE_RAHMEN))
        if not f:
            p.drawRect(QRectF(x, y, w, h))
            return
        fl, fb = f["laenge"] or 1, f["breite"] or 1
        dreh = abs(fl - fb) > 1e-6 and (w > h) != (fl > fb)
        sl, sb = (fb, fl) if dreh else (fl, fb)

        def pt(a, c):
            if dreh:                    # 90° gegen den Uhrzeiger
                a, c = fb - c, a
            return QPointF(x + a / sl * w, y + h - c / sb * h)
        if f.get("punkte"):
            pfad = QPainterPath()
            for i, (a, c) in enumerate(f["punkte"]):
                pfad.moveTo(pt(a, c)) if i == 0 else pfad.lineTo(pt(a, c))
            pfad.closeSubpath()
            p.drawPath(pfad)
        else:
            p.drawRect(QRectF(x, y, w, h))
        if f.get("innen") and min(w, h) >= 6:
            p.setPen(QPen(stil.farbe(FARBE_KONTUR), 0.8))
            p.setBrush(stil.farbe(design.WEISS))
            for zug in f["innen"]:
                pfad = QPainterPath()
                for i, (a, c) in enumerate(zug):
                    pfad.moveTo(pt(a, c)) if i == 0 else pfad.lineTo(pt(a, c))
                pfad.closeSubpath()
                p.drawPath(pfad)


class RichtwerteTabelle(QTableWidget):
    """Richtwerte des Blechs (blech.RICHTWERTE) bzw. eines Dreh-/Frästeils mit Spalte „Eigener Wert“ je Zeile (Patrick 03.11.2026): leer = der
    berechnete Richtwert gilt, eingetragen = nur für dieses Teil (gelb, ↺ setzt zurück). Der Richtpreis wird immer
    aus den Werten berechnet. Werte aus der STEP-Messung stehen mit „aus STEP“."""
    geaendert = Signal()
    SPALTEN = ("Richtwert", "berechnet", "eigener Wert", "")

    def __init__(self, richtwerte=None, tipp=None):
        """richtwerte: (Schlüssel, Titel, Einheit, Nachkommastellen) je Zeile, Vorgabe blech.RICHTWERTE (auch für den
        Richtpreis Dreh-/Frästeil, drehfraes_preis.RICHTWERTE, Patrick 04.11.2026)."""
        rw = richtwerte or blech.RICHTWERTE
        super().__init__(len(rw), len(self.SPALTEN))
        self.rw = rw
        self.setHorizontalHeaderLabels(self.SPALTEN)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(22)
        self.setSelectionMode(QAbstractItemView.NoSelection)
        self.setEditTriggers(QAbstractItemView.AllEditTriggers)
        kopf = self.horizontalHeader()
        kopf.setSectionResizeMode(0, QHeaderView.Stretch)
        for c, b in ((1, 72), (2, 78), (3, 30)):
            kopf.setSectionResizeMode(c, QHeaderView.Fixed)
            self.setColumnWidth(c, b)
        self._still = True
        for r, (n, titel, einheit, _) in enumerate(self.rw):
            it = QTableWidgetItem(titel + (f" [{einheit}]" if einheit else ""))
            it.setFlags(Qt.ItemIsEnabled)
            self.setItem(r, 0, it)
            it = QTableWidgetItem("")
            it.setFlags(Qt.ItemIsEnabled)
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.setItem(r, 1, it)
            it = QTableWidgetItem("")
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it.setToolTip("Eigenen Wert eintragen (nur für dieses Teil); leer = Richtwert")
            self.setItem(r, 2, it)
            k = QToolButton()             # E1: ein flacher QPushButton war mit seinem Rand breiter als die Spalte
            k.setText("↺")
            k.setAutoRaise(True)
            k.setToolTip("Auf den berechneten Richtwert zurücksetzen")
            k.clicked.connect(lambda _=False, r=r: self.zuruecksetzen(r))
            self.setCellWidget(r, 3, k)
        self.setFixedHeight(24 + 22 * len(self.rw) + 4)
        self.setToolTip(tipp or "Richtwerte je Teil: berechnet aus Eingaben, STEP und Einstellungen; eigener Wert gilt "
                        "nur für dieses Teil. Der Richtpreis rechnet sofort neu.")
        self._still = False
        self.itemChanged.connect(self._geaendert)
        self._faerben()

    def _geaendert(self, it):
        if self._still or it.column() != 2:
            return
        self._faerben()
        self.geaendert.emit()

    def _faerben(self):
        for r in range(self.rowCount()):
            eigen = bool(self.item(r, 2).text().strip())
            self.item(r, 2).setBackground(stil.farbe("#FFF2CC") if eigen else stil.farbe(design.WEISS))  # farbe fest
            self.cellWidget(r, 3).setEnabled(eigen)

    def zuruecksetzen(self, r):
        self.item(r, 2).setText("")

    def eigene(self):
        """{Schlüssel: Wert} der eingetragenen eigenen Werte (Aufschlag in %)."""
        out = {}
        for r, (n, *_) in enumerate(self.rw):
            w = _zahl_text(self.item(r, 2).text())
            if w is not None and w >= 0:
                out[n] = w
        return out

    def eigene_setzen(self, werte):
        self._still = True
        try:
            for r, (n, _, _, stellen) in enumerate(self.rw):
                w = (werte or {}).get(n)
                self.item(r, 2).setText(zahl_als_text(float(w), stellen) if isinstance(w, (int, float)) else "")
        finally:
            self._still = False
        self._faerben()

    def setzen(self, erg):
        """Spalte „berechnet“ aus dem Ergebnis von blech.rechnen (Richtwerte ohne eigene Werte)."""
        rw, step_ = erg.get("richtwerte") or {}, set(erg.get("aus_step") or ())
        self._still = True
        try:
            for r, (n, _, _, stellen) in enumerate(self.rw):
                w = rw.get(n)
                t = zahl_als_text(float(w), stellen) if isinstance(w, (int, float)) else "–"
                self.item(r, 1).setText(t)
                self.item(r, 1).setForeground(stil.farbe(design.AKZENT if n in step_ else design.TEXT_GRAU))
                f = self.item(r, 1).font()
                f.setBold(n in step_)
                self.item(r, 1).setFont(f)
                self.item(r, 1).setToolTip("Aus der STEP gemessen (Form unverändert)" if n in step_ else
                                           "Berechnet aus den Eingaben und den Einstellungen (Richtpreis)")
        finally:
            self._still = False


class BlechDialog(QDialog):
    """Blech-Editor. eingaben: gespeicherte Eingaben (blech.lesen) oder None; kopf: Bezeichnung, Artikelnummer,
    Lieferant, Stückzahl vorbelegt; neu: Kopfzeile für ein neues Zukaufteil. Nach OK: eingaben(), ergebnis,
    kopf_werte()."""

    def __init__(self, parent, db, eingaben=None, kopf=None, neu=True):
        super().__init__(parent)
        self.db, self.neu = db, neu
        self.werkstoffe = {z["blech_werkstoff_id"]: z for z in db.zeilen("blech_werkstoffe")
                           if z.get("blech_werkstoff_id")}
        self.laserdaten = db.zeilen("blechlaser")
        self.einst = db.blech_einstellungen()
        self.ergebnis = {}
        self._bez_von_hand = bool((kopf or {}).get("bezeichnung"))
        e = dict(art=blech.ZUSCHNITT, form=blech.RECHTECK, dicke=3, laenge=200, breite=100, stueck=1, konturen=[],
                 schenkel=[dict(laenge=a, winkel=w) for a, w in VORLAGEN["Winkel"]], kantlaenge=200)
        e.update(eingaben or {})
        kopf = kopf or {}
        self.setWindowTitle("Blech-Editor (Richtpreis)")
        # links die Eingaben (Tabellen mit Platz für viele Zeilen), rechts Skizze und Richtpreis
        haupt = QVBoxLayout(self)
        self.teiler = QSplitter(Qt.Horizontal)
        self.teiler.setChildrenCollapsible(False)
        haupt.addWidget(self.teiler, 1)
        links = QWidget()
        self.eingabe_bereich = links    # Teile-Editor: Eingaben links neben den Ansichten
        lay = QVBoxLayout(links)
        lay.setContentsMargins(0, 0, 6, 0)
        self.teiler.addWidget(links)

        # Kopf: Bezeichnung, Artikelnummer, Lieferant, Stückzahl
        raster = QGridLayout()
        self.bezeichnung = QLineEdit(kopf.get("bezeichnung") or "")
        self.bezeichnung.setPlaceholderText("wird aus den Maßen vorgeschlagen")
        self.bezeichnung.textEdited.connect(lambda t: setattr(self, "_bez_von_hand", bool(t.strip())))
        self.artikelnr = QLineEdit(kopf.get("artikelnr") or "")
        self.artikelnr.setPlaceholderText("optional")
        self.lieferant = QComboBox()
        self.lieferant.setEditable(True)
        self.lieferant.addItems(sorted(z["name"] for z in db.zeilen("zukauf_lieferanten") if z.get("name")))
        self.lieferant.setCurrentText(kopf.get("lieferant") or zukauf.lieferant_vorgabe("Blechteile"))
        self.stueck = RechenSpinGanz()
        self.stueck.setRange(1, 10 ** 7)
        self.stueck.setValue(int(sw._z(kopf.get("stueck") or e.get("stueck")) or 1))
        self.stueck.setToolTip("Stückzahl der Position; Rüsten wird auf diese Menge umgelegt")
        self.werkstoff = QComboBox()
        for kat in ("Stahl", "Edelstahl", "Aluminium"):
            for n in sorted(x for x, z in self.werkstoffe.items() if z.get("kategorie") == kat):
                self.werkstoff.addItem(n)
        for n in sorted(x for x, z in self.werkstoffe.items() if self.werkstoff.findText(x) < 0):
            self.werkstoff.addItem(n)
        if e.get("werkstoff") in self.werkstoffe:
            self.werkstoff.setCurrentText(e["werkstoff"])
        self.dicke = self._spin(e.get("dicke"), 0.1, 100, 0.5, " mm", 2)
        self.art = QComboBox()
        self.art.addItems(list(blech.ARTEN))
        self.art.setCurrentText(e.get("art") or blech.ZUSCHNITT)
        # zwei Zeilen: Bezeichnung (breit), Artikelnummer, Stückzahl / Werkstoff, Dicke, Art, Lieferant
        felder = ((0, 0, 2, "Bezeichnung", self.bezeichnung), (0, 2, 1, "Artikelnummer", self.artikelnr),
                  (0, 3, 1, "Stückzahl", self.stueck), (2, 0, 1, "Blech-Werkstoff", self.werkstoff),
                  (2, 1, 1, "Dicke", self.dicke), (2, 2, 1, "Art", self.art), (2, 3, 1, "Lieferant", self.lieferant))
        for r, c, n, titel, w in felder:
            raster.addWidget(QLabel(f"<span style='color:#595959'>{titel}</span>"), r, c, 1, n)
            raster.addWidget(w, r + 1, c, 1, n)
        # Musterteil (Patrick 28.10.2026): in allen Editoren gleich (muster_haken.py)
        self.muster_haken = MusterHaken(kopf)
        raster.addWidget(self.muster_haken, 1, 4)
        for c in range(4):
            raster.setColumnStretch(c, 1)
        lay.addLayout(raster)

        # Geometrie: Zuschnitt oder Kantteil
        self.stapel = QStackedWidget()
        flach = QWidget()
        fl = QGridLayout(flach)
        fl.setContentsMargins(0, 0, 0, 0)
        self.laenge = self._spin(e.get("laenge"), 0, 100000, 10, " mm", 1)
        self.breite = self._spin(e.get("breite"), 0, 100000, 10, " mm", 1)
        self.eckradius = self._spin(e.get("eckradius"), 0, 10000, 1, " mm", 1)
        self.kantungen = RechenSpinGanz()
        self.kantungen.setRange(0, 99)
        self.kantungen.setValue(int(sw._z(e.get("kantungen"))))
        self.kantungen.setToolTip("Mehrachsig gekantetes Teil (z. B. Schale aus dem STEP-Import): Anzahl Kantungen "
                                  "für die Kosten Kanten; 0 = flaches Blech")
        self.biegelinien = list(e.get("biegelinien") or ())      # aus dem STEP-Import, nur Skizze und 3D
        for c, (titel, w) in enumerate((("Länge", self.laenge), ("Breite", self.breite),
                                        ("Eckradius", self.eckradius), ("Kantungen", self.kantungen))):
            fl.addWidget(QLabel(f"<span style='color:#595959'>{titel}</span>"), 0, c)
            fl.addWidget(w, 1, c)
        fl.setRowStretch(2, 1)
        self.stapel.addWidget(flach)
        kant = QWidget()
        kl = QVBoxLayout(kant)
        kl.setContentsMargins(0, 0, 0, 0)
        zeile = QHBoxLayout()
        self.kantlaenge = self._spin(e.get("kantlaenge"), 0, 100000, 10, " mm", 1)
        self.kantlaenge.setToolTip("Länge des Teils entlang der Biegekanten")
        zeile.addWidget(QLabel("Kantlänge"))
        zeile.addWidget(self.kantlaenge)
        self.vorlage = QComboBox()
        self.vorlage.addItems(["Vorlage …"] + list(VORLAGEN))
        self.vorlage.activated.connect(self._vorlage)
        zeile.addWidget(self.vorlage)
        self.schenkel_knoepfe = []
        for text, ziel in (("+ Schenkel", lambda: self.schenkel_neu()), ("Schenkel entfernen", self._schenkel_weg)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, ziel=ziel: ziel())
            zeile.addWidget(b)
            self.schenkel_knoepfe.append(b)
        zeile.addStretch(1)
        kl.addLayout(zeile)
        self.schenkel = QTableWidget(0, len(SCHENKEL_SPALTEN))
        self.schenkel.setHorizontalHeaderLabels(list(SCHENKEL_SPALTEN))
        self.schenkel.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.schenkel.verticalHeader().setDefaultSectionSize(26)
        self.schenkel.setMinimumHeight(self.schenkel.horizontalHeader().sizeHint().height() + 4 * 26 + 6)
        self.schenkel.setToolTip("Je Zeile ein Schenkel mit Außenmaß; Biegewinkel zum nächsten Schenkel (+ nach oben, "
                                 "− nach unten, 90 = rechter Winkel); Innenradius leer = Blechdicke")
        kl.addWidget(self.schenkel, 1)
        self.stapel.addWidget(kant)
        lay.addWidget(self.stapel, 2)
        # Außenkontur (Zuschnitt und Kantteil): Rechteck aus den Maßen oder freies Polygon der Abwicklung
        zeile = QHBoxLayout()
        self.form = QComboBox()
        self.form.addItems(list(blech.FORMEN))
        self.form.setCurrentText(e.get("form") or blech.RECHTECK)
        self.form.setToolTip("Rechteck: Länge × Breite (Kantteil: Kantlänge × Abwicklung); Polygon: freie "
                             "Außenkontur der Abwicklung mit Eckpunkten")
        self.punkte = QLineEdit(e.get("punkte") or "")
        self.punkte.setPlaceholderText("Eckpunkte x,y; x,y; … in mm, z. B. 0,0; 200,0; 200,80; 120,150; 0,150")
        zeile.addWidget(QLabel("<span style='color:#595959'>Außenkontur</span>"))
        zeile.addWidget(self.form)
        zeile.addWidget(self.punkte, 1)
        lay.addLayout(zeile)
        for x in e.get("schenkel") or []:
            self.schenkel_neu(x, rechnen_=False)

        # Innenkonturen
        box = QGroupBox("Innenkonturen")
        bl = QVBoxLayout(box)
        self.tabelle = QTableWidget(0, len(KONTUR_SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(list(KONTUR_SPALTEN))
        self.tabelle.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        # Spalte Art so breit wie die längste Art (E1: „Langloch“ war knapp abgeschnitten)
        self.tabelle.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.tabelle.setColumnWidth(0, 135)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabelle.verticalHeader().setDefaultSectionSize(26)
        self.tabelle.setMinimumHeight(self.tabelle.horizontalHeader().sizeHint().height() + 5 * 26 + 6)
        self.tabelle.setToolTip("Maße je Art: Bohrung Maß 1 = Ø; Langloch Länge, Breite; Rechteck Breite, Höhe, "
                                "Eckradius; Polygon Eckpunkte in Maß 1; sonstige Kontur Schnittlänge, Hüllmaß; "
                                "Text-Gravur Text, Schrifthöhe, Winkel (nur graviert). "
                                "Mitte x/y in der Abwicklung (leer = nur für die Skizze verteilt)")
        self.tabelle.currentCellChanged.connect(lambda r, *_: self._spalten_erklaeren(r))
        bl.addWidget(self.tabelle, 1)
        knoepfe = UmbruchLeiste()           # bei schmaler Spalte rückt 'Markierte entfernen' in eine zweite Zeile
        for art in (sw.BOHRUNG, sw.LANGLOCH, sw.RECHTECK, sw.POLYGON, sw.SONSTIGE, sw.TEXT_GRAVUR):
            b = QPushButton(f"+ {art}")
            b.clicked.connect(lambda _=False, art=art: self.kontur_neu(self._kontur_vorgabe(art)))
            knoepfe.links_layout.addWidget(b)
        weg = QPushButton("Markierte entfernen")
        weg.clicked.connect(self._kontur_weg)
        knoepfe.rechts_layout.addWidget(weg)
        bl.addWidget(knoepfe)
        self.kontur_leiste = knoepfe    # Teile-Editor: die Befehle stehen im Menüband
        lay.addWidget(box, 3)
        for z in e.get("konturen") or []:
            self.kontur_neu(z, rechnen_=False)

        rechts = QWidget()
        lay = QVBoxLayout(rechts)
        lay.setContentsMargins(6, 0, 0, 0)
        self.teiler.addWidget(rechts)
        self.skizze = BlechSkizze()
        self.skizze.setToolTip("Abwicklung: Innenkonturen, Biegelinien, Außenkanten und Eckpunkte mit der Maus ziehen; "
                               "Rechtsklick auf eine Ecke rundet oder fast sie")
        self.skizze.geaendert.connect(self.skizze_geaendert)
        self.ansicht3d = Ansicht3DMitKnoepfen()
        self.ansicht3d.setToolTip("Das gefaltete Teil aus den Eingaben (zur Anschauung): Innenkonturen rot, "
                                  "Biegelinien grün")
        bilder = QSplitter(Qt.Vertical)
        bilder.setChildrenCollapsible(False)
        bilder.addWidget(self.skizze)
        bilder.addWidget(self.ansicht3d)
        lay.addWidget(bilder, 1)
        self.bilder_teiler, self.ergebnis_bereich = bilder, rechts
        self.summe = QLabel()
        self.summe.setWordWrap(True)
        self.summe.setTextFormat(Qt.RichText)
        lay.addWidget(self.summe)
        self.richtwerte = RichtwerteTabelle()
        self.richtwerte.geaendert.connect(self.rechnen)
        lay.addWidget(self.richtwerte)
        self.tafel_bild = TafelBild()
        self.tafel_bild.setMinimumHeight(220)
        lay.addWidget(self.tafel_bild)
        hinweis = hilfe.Hinweis("Richtpreis zur Kostenschätzung vorab (EK-Vorschlag). Werkstoffe, Blechlaser-Richtwerte "
                                "und Sätze stehen unter Einstellungen; die Rohrlaser-Daten bleiben unverändert.",
                                schluessel="blech_editor")
        lay.addWidget(hinweis)
        lay = haupt
        self.knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok_knopf = self.knoepfe.button(QDialogButtonBox.Ok)
        self.ok_knopf.setText("Als Zukaufteil anlegen" if neu else "Richtpreis übernehmen")
        self.dxf_knopf = self.knoepfe.addButton("DXF speichern …", QDialogButtonBox.ActionRole)
        self.dxf_knopf.setToolTip("Abwicklung als DXF (R12) mit Layern für Außenkontur, Innenkonturen, Biegelinien "
                                  "und Beschriftung, z. B. für den Blechlaser oder den Lieferanten")
        self.dxf_knopf.clicked.connect(lambda: self.dxf_speichern())
        self.zeichnung_knopf = self.knoepfe.addButton("Zeichnung als PDF …", QDialogButtonBox.ActionRole)
        self.zeichnung_knopf.setToolTip("Maßstäbliche Zeichnung: Abwicklung bzw. Zuschnitt mit Bemaßung, Biegelinien "
                                        "und Seitenansicht, Liste der Biegungen und Innenkonturen mit Lage")
        self.zeichnung_knopf.clicked.connect(lambda: self.zeichnung_pdf())
        self.knoepfe.accepted.connect(self.accept)
        self.knoepfe.rejected.connect(self.reject)
        lay.addWidget(self.knoepfe)

        for w in (self.dicke, self.laenge, self.breite, self.eckradius, self.kantlaenge, self.kantungen):
            w.valueChanged.connect(self.rechnen)
        self.stueck.valueChanged.connect(self.rechnen)
        for w in (self.werkstoff, self.art, self.form):
            w.currentTextChanged.connect(self.rechnen)
        self.punkte.textChanged.connect(self.rechnen)
        self.schenkel.itemChanged.connect(self.rechnen)
        self.tabelle.itemChanged.connect(self.rechnen)
        frei = self.screen().availableGeometry() if self.screen() else None
        breite, hoehe = (frei.width() - 40, frei.height() - 70) if frei else (1400, 900)
        self.resize(min(1500, breite), min(950, hoehe))
        self.teiler.setSizes([int(self.width() * 0.52), self.width() - int(self.width() * 0.52)])
        # Werte wie im STEP-Import gemessen (Teile-Editor: Herkunft, zurücksetzen); beim ersten Öffnen aus den Eingaben
        self.messung = e.get("messung") if isinstance(e.get("messung"), dict) else None     # STEP-Messwerte
        self.richtwerte.eigene_setzen(e.get("eigene"))
        self.step_werte = e.get("step") if isinstance(e.get("step"), dict) else None
        if e.get("step") is True:
            self.step_werte = {k: v for k, v in self.eingaben().items()
                               if k not in ("stueck", "step", "messung", "eigene", "ursprung", "aussen_schneiden",
                                            "teil_schneiden")}
        # Stand aus dem DXF-Import (Teile-Editor: Zurücksetzen → wie aus STEP/DXF; STEP: step_werte)
        self.ursprung = e.get("ursprung") if isinstance(e.get("ursprung"), dict) else None
        self.aussen_schneiden = e.get("aussen_schneiden") if isinstance(e.get("aussen_schneiden"), dict) else None
        self.teil_schneiden = e.get("teil_schneiden") if isinstance(e.get("teil_schneiden"), dict) else None
        self.editor = None
        self.rechnen()
        EditorRahmen(self, "blech")

    @staticmethod
    def _spin(wert, von, bis, schritt, suffix, stellen):
        w = RechenSpin()
        w.setRange(von, bis)
        w.setSingleStep(schritt)
        w.setDecimals(stellen)
        w.setSuffix(suffix)
        w.setValue(sw._z(wert))
        return w

    # -------------------------------------------------------------- Tabellen
    def schenkel_neu(self, x=None, rechnen_=True):
        x = x or dict(laenge=30, winkel=90)
        r = self.schenkel.rowCount()
        self.schenkel.blockSignals(True)
        self.schenkel.insertRow(r)
        for c, n in enumerate(("laenge", "winkel", "radius")):
            v = x.get(n)
            self.schenkel.setItem(r, c, QTableWidgetItem(_feld(v)))
        self.schenkel.blockSignals(False)
        if rechnen_:
            self.rechnen()

    def _schenkel_weg(self):
        r = self.schenkel.currentRow()
        if r >= 0:
            self.schenkel.removeRow(r)
            self.rechnen()

    def _vorlage(self, i):
        if i <= 0:
            return
        self.schenkel.setRowCount(0)
        for a, w in VORLAGEN[self.vorlage.itemText(i)]:
            self.schenkel_neu(dict(laenge=a, winkel=w), rechnen_=False)
        self.vorlage.setCurrentIndex(0)
        self.art.setCurrentText(blech.KANTTEIL)
        self.rechnen()

    def kontur_neu(self, z, rechnen_=True):
        r = self.tabelle.rowCount()
        self.tabelle.blockSignals(True)
        self.tabelle.insertRow(r)
        art = QComboBox()
        art.addItems(list(blech.KONTUR_ARTEN))
        art.setCurrentText(z.get("art") or sw.BOHRUNG)
        art.quer = bool(z.get("quer"))      # Langloch quer (STEP-Import); bleibt beim Speichern erhalten
        art.artikel = bool(z.get("artikel"))    # Text-Gravur der Artikelnummer aus dem Baugruppen-Editor
        # Drehwinkel (Teile-Editor), Ausführung einer Bohrung und Gewindegröße (bohrbild.py, Eigenschaften-Feld)
        art.eig = {k: z[k] for k in ("drehung", "aus", "groesse", "genauigkeit") + SCHNEID_FELDER if z.get(k)}
        art.linien = z.get("linien")        # Linien einer Gravur bzw. offenen Schnittlinie aus dem DXF-Import
        art.currentTextChanged.connect(self.rechnen)
        self.tabelle.setCellWidget(r, 0, art)
        masse = [k for k, _ in MASSE.get(z.get("art"), ())]
        werte = [z.get("anzahl", 1)] + [z.get(k) for k in masse] + [None] * (3 - len(masse)) + [z.get("x"), z.get("y")]
        for c, v in enumerate(werte, 1):
            self.tabelle.setItem(r, c, QTableWidgetItem(_feld(v)))
        self.tabelle.blockSignals(False)
        if rechnen_:
            self.rechnen()

    def _kontur_vorgabe(self, art):
        """Neue Zeile; Text-Gravur mit Artikelnummer (Kopf) und Schrifthöhe aus der Einstellung, Lage frei gesucht."""
        z = dict(art=art, anzahl=1)
        if art == sw.TEXT_GRAVUR:
            z.update(text=self.artikelnr.text().strip() if hasattr(self, "artikelnr") else "",
                     hoehe=self.db.einstellung("gravur_schrifthoehe") or 10, winkel=0)
            lage = blech.gravur_lage(self.eingaben(), z) or {}
            z.update({n: lage[n] for n in ("x", "y", "winkel") if n in lage})
        return z

    def _spalten_erklaeren(self, zeile):
        """Überschriften Maß 1–3 nach der Art der markierten Zeile (z. B. Langloch: Länge l, Breite b)."""
        art = self.tabelle.cellWidget(zeile, 0).currentText() if 0 <= zeile < self.tabelle.rowCount() else None
        titel = [f"{t} [mm]" if k not in TEXT_MASSE and "[" not in t else t for k, t in MASSE.get(art, ())]
        for c in range(3):
            self.tabelle.horizontalHeaderItem(2 + c).setText(titel[c] if c < len(titel) else f"Maß {c + 1}")

    def _kontur_weg(self):
        for r in sorted({i.row() for i in self.tabelle.selectedIndexes()}, reverse=True):
            self.tabelle.removeRow(r)
        self.rechnen()

    def _text(self, tabelle, r, c):
        it = tabelle.item(r, c)
        return it.text() if it else ""

    # -------------------------------------------------------------- Eingaben und Ergebnis
    def eingaben(self):
        konturen = []
        for r in range(self.tabelle.rowCount()):
            art = self.tabelle.cellWidget(r, 0).currentText()
            z = dict(art=art, anzahl=_zahl_text(self._text(self.tabelle, r, 1)) or 0)
            for c, (k, _) in enumerate(MASSE.get(art, ()), 2):
                t = self._text(self.tabelle, r, c)
                z[k] = t.strip() if k in TEXT_MASSE else _zahl_text(t)
            z["x"], z["y"] = _zahl_text(self._text(self.tabelle, r, 5)), _zahl_text(self._text(self.tabelle, r, 6))
            if art == sw.LANGLOCH and getattr(self.tabelle.cellWidget(r, 0), "quer", False):
                z["quer"] = True
            if art == sw.TEXT_GRAVUR and getattr(self.tabelle.cellWidget(r, 0), "artikel", False):
                z["artikel"] = True
            eig = getattr(self.tabelle.cellWidget(r, 0), "eig", None) or {}
            if eig.get("drehung") and art in blech.DREH_ARTEN:
                z["drehung"] = eig["drehung"]
            if art in blech.BOHR_ARTEN:
                z.update({k: eig[k] for k in ("aus", "groesse") if eig.get(k)})
            if eig.get("genauigkeit"):          # Plan Paket 7: verlangte Genauigkeit (Prüfplan, CAM-Paket)
                z["genauigkeit"] = eig["genauigkeit"]
            z.update({k: eig[k] for k in SCHNEID_FELDER if eig.get(k)})     # Schneidfolge, Anschnitt, Mikrostege
            if getattr(self.tabelle.cellWidget(r, 0), "linien", None) and art in (sw.GRAVUR, sw.SONSTIGE):
                z["linien"] = self.tabelle.cellWidget(r, 0).linien
            konturen.append(z)
        schenkel = [dict(laenge=_zahl_text(self._text(self.schenkel, r, 0)),
                         winkel=_zahl_text(self._text(self.schenkel, r, 1)) or 0,
                         radius=_zahl_text(self._text(self.schenkel, r, 2)))
                    for r in range(self.schenkel.rowCount())]
        e = dict(werkstoff=self.werkstoff.currentText() or None, dicke=self.dicke.value(),
                 art=self.art.currentText(), form=self.form.currentText(), laenge=self.laenge.value(),
                 breite=self.breite.value(), eckradius=self.eckradius.value(),
                 punkte=self.punkte.text().strip() or None, kantlaenge=self.kantlaenge.value(),
                 schenkel=schenkel, konturen=konturen, stueck=self.stueck.value())
        if e["art"] != blech.KANTTEIL and self.kantungen.value():
            e.update(kantungen=self.kantungen.value(), biegelinien=self.biegelinien)
        if getattr(self, "step_werte", None):
            e["step"] = self.step_werte
        if getattr(self, "messung", None):
            e["messung"] = self.messung
        eigene = self.richtwerte.eigene() if hasattr(self, "richtwerte") else {}
        if eigene:
            e["eigene"] = eigene
        if getattr(self, "ursprung", None):
            e["ursprung"] = self.ursprung
        if getattr(self, "aussen_schneiden", None):     # Außenkontur: Anschnitt, Mikrostege (schneidfolge.py)
            e["aussen_schneiden"] = dict(self.aussen_schneiden)
        if getattr(self, "teil_schneiden", None):       # Schneiden je Teil (schneidfolge.TEIL)
            e["teil_schneiden"] = dict(self.teil_schneiden)
        return e

    def eingaben_setzen(self, e):
        """Alle Eingaben aus e (wie eingaben()) setzen, dann einmal rechnen (Teile-Editor: Rückgängig)."""
        felder = (self.dicke, self.laenge, self.breite, self.eckradius, self.kantlaenge, self.kantungen, self.stueck,
                  self.werkstoff, self.art, self.form, self.punkte, self.schenkel, self.tabelle)
        for w in felder:
            w.blockSignals(True)
        try:
            if e.get("werkstoff") in self.werkstoffe:
                self.werkstoff.setCurrentText(e["werkstoff"])
            self.art.setCurrentText(e.get("art") or blech.ZUSCHNITT)
            self.form.setCurrentText(e.get("form") or blech.RECHTECK)
            for w, n in ((self.dicke, "dicke"), (self.laenge, "laenge"), (self.breite, "breite"),
                         (self.eckradius, "eckradius"), (self.kantlaenge, "kantlaenge")):
                w.setValue(sw._z(e.get(n)))
            self.kantungen.setValue(int(sw._z(e.get("kantungen"))))
            self.stueck.setValue(int(sw._z(e.get("stueck")) or 1))
            self.punkte.setText(e.get("punkte") or "")
            self.biegelinien = list(e.get("biegelinien") or self.biegelinien)
            self.schenkel.setRowCount(0)
            self.tabelle.setRowCount(0)
        finally:
            for w in felder:
                w.blockSignals(False)
        for x in e.get("schenkel") or []:
            self.schenkel_neu(x, rechnen_=False)
        for z in e.get("konturen") or []:
            self.kontur_neu(z, rechnen_=False)
        self.richtwerte.eigene_setzen(e.get("eigene"))
        return self.rechnen()

    def skizze_geaendert(self, e):
        """In der Abwicklung gezogen oder gezeichnet: Eingaben übernehmen (Rückgängig wie jede Eingabe)."""
        e = dict(e)
        e["stueck"] = self.stueck.value()
        self.eingaben_setzen(e)
        if self.editor is not None:
            self.editor.aktualisieren()

    def kopf_werte(self):
        return dict(bezeichnung=self.bezeichnung.text().strip() or self.bezeichnung.placeholderText(),
                    artikelnr=self.artikelnr.text().strip() or None,
                    lieferant=self.lieferant.currentText().strip() or zukauf.lieferant_vorgabe("Blechteile"),
                    stueck=self.stueck.value(), muster=self.muster_haken.wert())

    def rechnen(self, *_):
        erg = self._rechnen()
        if getattr(self, "editor", None) is not None:
            self.editor.geaendert()
        return erg

    def _rechnen(self):
        kant = self.art.currentText() == blech.KANTTEIL
        self.stapel.setCurrentIndex(1 if kant else 0)
        poly = self.form.currentText() == blech.POLYGON
        for w in (self.laenge, self.breite, self.eckradius):
            w.setEnabled(not poly)
        self.punkte.setEnabled(poly)
        e = self.eingaben()
        erg = blech.rechnen(e, self.werkstoffe, self.laserdaten, self.einst)
        self.ergebnis = erg
        self.skizze.setzen(e, erg.get("zuschnitt"))
        try:
            netz = blech3d.netz(e, erg.get("zuschnitt"))
        except (ValueError, ZeroDivisionError):
            netz = None
        alt = self.ansicht3d.ansicht.netz is not None
        blick = (self.ansicht3d.ansicht.gier, self.ansicht3d.ansicht.nick, self.ansicht3d.ansicht.zoom)
        self.ansicht3d.setzen(netz, "3D-Ansicht (gefaltet aus den Eingaben)")
        if alt and netz:            # beim Tippen die Blickrichtung behalten
            a = self.ansicht3d.ansicht
            a.gier, a.nick, a.zoom = blick
            a.update()
        if erg.get("zuschnitt") and not self._bez_von_hand:
            vorschlag = blech.bezeichnung_vorschlag(e, erg["zuschnitt"])
            self.bezeichnung.setPlaceholderText(vorschlag)
            self.bezeichnung.setToolTip(f"Vorschlag: {vorschlag}")
            # Feld so breit wie der Vorschlag (11.11.2026: „… (2 Kantungen)“ war abgeschnitten), höchstens 420 px
            self.bezeichnung.setMinimumWidth(min(420, self.bezeichnung.fontMetrics().horizontalAdvance(vorschlag) + 16))
        self.ok_knopf.setEnabled(not erg["fehler"] and bool(erg.get("richtpreis")))
        self.richtwerte.setzen(erg)
        self._tafel_zeigen(erg)
        if erg["fehler"]:
            self.summe.setText(f"<span style='color:{design.ROT}'>" + "<br>".join(erg["fehler"]) + "</span>")
            return erg
        warn = "".join(f"<br><span style='color:{design.ORANGE}'>Hinweis: {h}</span>" for h in erg.get("hinweise") or ())
        farbe = {dfm.FEHLER: design.ROT, dfm.WARNUNG: design.ORANGE, dfm.HINWEIS: design.GELB_TEXT}
        warn += "".join(f"<br><span style='color:{farbe[b.stufe]}'>Prüfung {b.stufe}: {b.zeile()}</span>"
                        for b in self.pruefung(e, erg["zuschnitt"]))
        zs, k = erg["zuschnitt"], erg["kosten"]
        kanten = f", {erg['kantungen']} Kantung{'en' if erg['kantungen'] != 1 else ''}" if erg["kantungen"] else ""
        t = erg.get("tafel")
        tafel = (f"<br>Tafel {t['format'][0]:g}x{t['format'][1]:g}: "
                 f"{t['je_tafel']} Stück je Tafel, Bedarf {zahl_als_text(t['tafeln'], 2)} Tafeln für "
                 f"{self.stueck.value()} Stück, Ausnutzung {zahl_als_text(t['ausnutzung'] * 100, 0)} %") if t else ""
        self.summe.setText(
            f"<b>Richtpreis {_euro(erg['richtpreis'])} je Stück</b> (EK-Vorschlag) · Zuschnitt "
            f"{zahl_als_text(zs['laenge'], 1)}x{zahl_als_text(zs['breite'], 1)} mm{kanten}, "
            f"{zahl_als_text(erg['gewicht'], 2)} kg je Teil, Material mit Verschnitt "
            f"{zahl_als_text(erg['gewicht_tafel'], 2)} kg je Teil{tafel}<br>Schneidweg {zahl_als_text(erg['schneidweg'], 0)} mm, "
            f"{erg['einstiche']} Einstiche, Laserzeit {zahl_als_text(erg['zeit'], 1)} s ({erg['gas']})"
            + (f", K-Faktor {' / '.join(zahl_als_text(x, 2) for x in erg['k_faktoren'])}" if erg["k_faktoren"] else "")
            + " · "
            + " · ".join(f"{n} {_euro(w)}" for n, w in k.items())
            + f" · Summe {_euro(erg['summe'])} + Aufschlag {zahl_als_text(erg['werte']['aufschlag'], 1)} %"
            + (f"<br><span style='color:{design.AKZENT}'>{len(erg['eigene'])} eigene(r) Wert(e) statt Richtwert (gelb)</span>"
               if erg.get("eigene") else "")
            + (f"<br><span style='color:{design.AKZENT}'><b>Fett blau</b> = aus der STEP gemessen</span>"
               if erg.get("aus_step") else "")
            + warn)
        return erg

    def _tafel_zeigen(self, erg):
        zs, w = erg.get("zuschnitt"), dict(blech.EINSTELLUNGEN, **{n: v for n, v in self.einst.items() if v is not None})
        t = None
        if zs and erg.get("tafel") and w.get("blech_material") != blech.MATERIAL_AUS[1]:
            t = blech.tafel_belegung(zs["laenge"], zs["breite"], self.stueck.value(),
                                     blech.tafelformate(w.get("blech_tafeln")), sw._z(w.get("blech_tafel_rand")),
                                     sw._z(w.get("blech_tafel_steg")))
        text = (f"Tafelbelegung {t['format'][0]:g}x{t['format'][1]:g} mm: {t['je_tafel']} je Tafel, Bedarf "
                f"{zahl_als_text(t['tafeln'], 2)} Tafeln für {self.stueck.value()} Stück, Ausnutzung "
                f"{zahl_als_text(t['ausnutzung'] * 100, 0)} %") if t else "Tafelbelegung"
        self.tafel_bild.setzen(t, blech.form_bild(self.eingaben(), zs) if zs else None, text)
        self.tafel_belegung = t

    def pruefung(self, e=None, zs=None):
        """Befunde der Fertigungsprüfung (dfm.blech) ohne Kantbarkeit (steht schon bei den Hinweisen)."""
        e = e or self.eingaben()
        if zs is None:
            try:
                zs = blech.zuschnitt(e)
            except ValueError:
                return []
        return dfm.blech(e, zs, self.db.zeilen("pruefregeln") if self.db else None, kantbarkeit=False)

    def dxf_importieren(self, pfad=None, dialog=None):
        """Abwicklung aus einer DXF-Datei übernehmen (3E-9, dxf_import_dialog): ersetzt Außenkontur, Konturen, Art,
        Werkstoff und Dicke. dialog(d) bedient das Importfenster statt exec (Tests). Ergebnis: True = übernommen."""
        from .dxf_import_dialog import DxfImportDialog
        if pfad is None:
            pfad, _ = QFileDialog.getOpenFileName(self, "DXF importieren", str(self.db.einstellung("dxf_ordner") or ""),
                                                  "DXF-Dateien (*.dxf *.DXF)")
            if not pfad:
                return False
            if not self.db.nur_lesen:
                self.db.einstellung_setzen("dxf_ordner", str(Path(pfad).parent))
        d = DxfImportDialog(self, self.db, pfad, vorgabe=dict(werkstoff=self.werkstoff.currentText(),
                                                              dicke=self.dicke.value()), mehrere=False)
        if d.fehler:
            bausteine.warnen(self, "DXF importieren", d.fehler)
            return False
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.ergebnisse():
            return False
        e, kopf = d.ergebnisse()[0]
        alt = self.eingaben()
        neu = dict(alt, form=blech.RECHTECK, punkte=None, eckradius=0, kantungen=0, biegelinien=[])
        neu.update(e)
        neu["stueck"] = kopf["stueck"] or alt.get("stueck")
        self.eingaben_setzen(neu)
        self.ursprung = {k: v for k, v in self.eingaben().items()
                         if k not in ("stueck", "step", "ursprung", "aussen_schneiden", "teil_schneiden")}
        if kopf.get("bezeichnung") and not self.bezeichnung.text().strip():
            self.bezeichnung.setText(kopf["bezeichnung"])
            self._bez_von_hand = True
        if self.editor is not None:
            self.editor.aktualisieren()
        return True

    def dxf_speichern(self, pfad=None):
        """Abwicklung als DXF speichern (pfad None: Dateidialog). Rückgabe: Hinweise oder None (abgebrochen)."""
        erg = self.rechnen()
        # Fehler der Konturen sperren die Datei (sonst andere Geometrie als im Editor); fehlende Preisdaten nicht
        sperre = [f for f in erg["fehler"] if f.startswith("Kontur ")] if erg.get("zuschnitt") else erg["fehler"]
        if sperre:
            einblendung.melden(self, "Erst die Eingaben korrigieren: " + "; ".join(sperre), fehler=True)
            return None
        e = self.eingaben()
        kopf = self.kopf_werte()
        if pfad is None:
            name = "".join(c if c.isalnum() or c in " -_,." else "_" for c in kopf["artikelnr"] or kopf["bezeichnung"])
            pfad, _ = QFileDialog.getSaveFileName(self, "Abwicklung als DXF speichern",
                                                  f"{name.strip() or 'Blech'}.dxf", "DXF-Datei (*.dxf)")
            if not pfad:
                return None
        text = " ".join(x for x in (kopf["artikelnr"], kopf["bezeichnung"]) if x)
        elem, hinweise = dxf.elemente(e, erg["zuschnitt"], beschriftung=text,
                                      biegelinien=self.db.einstellung("blech_dxf_biegelinien") != "nein")
        try:
            dxf.speichern(pfad, elem, dxf.layer_namen(self.db.einstellung("blech_dxf_layer")))
        except OSError as x:
            bausteine.warnen(self, "DXF speichern", f"Datei nicht gespeichert: {x}")
            return None
        if hinweise and not getattr(self, "stumm", False):
            einblendung.melden(self, "Gespeichert. Bitte prüfen:\n– " + "\n– ".join(hinweise))
        return hinweise

    def step_speichern(self, pfad=None):
        """Blech als STEP mit echtem Volumenkörper (step_export, Plan 3D-Editor 3E-8, gekantet 3E-13): Außen- und
        Innenkonturen mit echten Bögen, Gravuren als Rille, Kantteile gefaltet. Ohne pfad: Dateidialog im Ordner des
        Angebots."""
        from . import step_export
        erg = self.rechnen()
        sperre = [f for f in erg["fehler"] if f.startswith("Kontur ")] if erg.get("zuschnitt") else erg["fehler"]
        if sperre:
            einblendung.melden(self, "Erst die Eingaben korrigieren: " + "; ".join(sperre), fehler=True)
            return None
        kopf = self.kopf_werte()
        name = kopf["artikelnr"] or kopf["bezeichnung"] or "Blech"
        try:
            plan = step_export.blech_teil(self.eingaben(), erg["zuschnitt"], name)
        except ValueError as x:
            self.step_ergebnis = dict(ok=False, fehler=str(x), teile=[])
            if not getattr(self, "stumm", False):
                einblendung.melden(self, str(x))
            return None
        netz = None
        db, pid = getattr(self, "db", None), (getattr(self, "p", None) or {}).get("id")
        if db is not None and pid and hasattr(db, "netz"):      # Prüfung gegen die Mutter-STEP
            from .ansicht3d import entpacken
            netz = entpacken(db.netz(pid)) or None
        return step_export.speichern_dialog(self, plan, name, pfad, netz=netz)

    def zeichnung_pdf(self, pfad=None):
        """Zeichnung als PDF (zeichnung.blech_pdf). Ohne pfad: in die Ablage des Angebots schreiben und öffnen (ohne
        Angebot: Dateidialog). Ergebnis: Pfad oder None."""
        from . import zeichnung
        erg = self.rechnen()
        if not erg.get("zuschnitt"):
            einblendung.melden(self, "Erst die Maße eingeben: " + "; ".join(erg["fehler"]), fehler=True)
            return None
        seite = self.parent()
        einst = dict(getattr(seite, "einst", None) or {})
        if not einst and self.db is not None:
            einst = {n: self.db.einstellung(n) for n in ("briefkopf_1", "logo")}

        def schreiben(ziel):
            zeichnung.blech_pdf(ziel, getattr(seite, "kopf", None) or {}, self.kopf_werte(), self.eingaben(), erg,
                                einst)
        if pfad is not None:
            schreiben(pfad)
            return pfad
        kopf = self.kopf_werte()
        name = f"Zeichnung {kopf['artikelnr'] or kopf['bezeichnung'] or 'Blech'}".strip()
        if hasattr(seite, "_ziel"):
            return seite._schreiben("Zeichnung", seite._ziel(name, ".pdf"), schreiben)
        pfad, _ = QFileDialog.getSaveFileName(self, "Zeichnung als PDF speichern", f"{name}.pdf", "PDF (*.pdf)")
        if not pfad:
            return None
        schreiben(pfad)
        return pfad

    def accept(self):
        if self.rechnen()["fehler"]:
            return
        super().accept()

