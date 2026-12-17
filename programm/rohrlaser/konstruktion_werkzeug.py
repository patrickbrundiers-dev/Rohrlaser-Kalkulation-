"""Werkzeug der 3D-Ansicht im Rahmen- und Gestellgenerator 2.0 (Phase 2): Gerüst (Achsen und Knoten) über den Rohren
zeichnen, Knoten und Elemente per Klick wählen (Strg = mehrere), Knoten ziehen.

Ziehen: der Knoten wandert entlang der Weltachse (X, Y oder Z), die der Mausbewegung im Bild am besten folgt; die
Achse steht nach den ersten Bildpunkten fest. Fang auf das Raster des Editors, Alt = ohne Fangen. Während des Ziehens
zeigt die Ansicht nur das Gerüst (Achsen, Länge am Mauszeiger); gerechnet wird beim Loslassen, das ist genau ein
Rückgängig-Schritt. Stand in der gezogenen Koordinate eine Rechnung (Parameter), wird sie zur Zahl; die Statuszeile
sagt das, Rückgängig holt die Rechnung zurück.
Doppelklick auf einen Knoten oder ein Element springt in die Tabelle zur Eingabe; Entf löscht die Auswahl."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPen
from PySide6.QtWidgets import QApplication, QMenu

from . import design
from . import stil

KNOTEN_PX, FANG_PX, ACHSE_PX = 6, 9, 6      # Knotenradius, Fangabstand, Weg bis die Zugachse feststeht
ACHSEN = ("X", "Y", "Z")
FARBE_ACHSE = {"X": design.ROT, "Y": design.GRUEN, "Z": "#1565C0"}


def _abstand_strecke(p, a, b):
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    lg2 = dx * dx + dy * dy
    t = 0.0 if lg2 < 1e-9 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / lg2))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def fangen(wert, raster, an=True):
    if not an or not raster or raster <= 0:
        return round(wert, 1)
    return round(round(wert / raster) * raster, 3)


class Werkzeug:
    """editor: KonstruktionDialog (k, punkte, auswahl, raster, Methoden waehlen/knoten_setzen/loeschen/…)."""

    def __init__(self, editor):
        self.ed = editor
        self.a = editor.ansicht.ansicht
        self._zug = None
        self._ueber = None
        self._bild = {}             # Knoten: Bildpunkt (letztes Zeichnen)
        self.live = ""

    # ------------------------------------------------------------------ Geometrie
    def _punkt(self, kid):
        z = self._zug
        p = self.ed.pkt.get(kid)
        if p is None:
            return None
        if z and z["knoten"] == kid and z.get("achse") is not None:
            q = list(p)
            q[z["achse"]] = z["wert"]
            return tuple(q)
        return p

    def treffer(self, pos):
        """("k", Knoten) oder ("e", Element) unter dem Mauszeiger oder None."""
        x, y = pos.x(), pos.y()
        beste, ab = None, KNOTEN_PX + 4
        for kid, q in self._bild.items():
            d = math.hypot(x - q[0], y - q[1])
            if d <= ab:
                beste, ab = ("k", kid), d
        if beste:
            return beste
        ab = FANG_PX
        for e in self.ed.k.get("elemente") or ():
            a, b = self._bild.get(e.get("von")), self._bild.get(e.get("bis"))
            if a and b:
                d = _abstand_strecke((x, y), a, b)
                if d <= ab:
                    beste, ab = ("e", e["id"]), d
        return beste

    # ------------------------------------------------------------------ Zeichnen
    def hinweis(self):
        if self._zug and self._zug.get("achse") is not None:
            return f"Knoten {self._zug['knoten']} entlang {ACHSEN[self._zug['achse']]} · Alt = ohne Fangen"
        return ("Klick wählt Knoten oder Rohr (Strg = mehrere) · Knoten ziehen verschiebt entlang X/Y/Z (Raster "
                f"{self.ed.raster:g} mm, Alt frei) · Doppelklick = Werte eingeben · Entf löscht · Rechtsklick Menü")

    def zeichnen(self, p, bild):
        if self.a.modell is None:
            self._bild = {}
            return
        p.setRenderHint(p.RenderHint.Antialiasing, True)
        self._bild = {}
        for kid in self.ed.pkt:
            q = self._punkt(kid)
            if q is not None:
                b = bild(q)
                self._bild[kid] = (b[0], b[1])
        gewaehlt = self.ed.auswahl
        for e in self.ed.k.get("elemente") or ():
            a, b = self._bild.get(e.get("von")), self._bild.get(e.get("bis"))
            if not a or not b:
                continue
            an = ("e", e["id"]) in gewaehlt
            zieht = self._zug and self._zug["knoten"] in (e["von"], e["bis"])
            farbe = stil.farbe_fest("#E65100" if zieht else "#1565C0") if zieht or an else stil.farbe(design.TEXT)
            stift = QPen(farbe, 3 if an or zieht else 1.2)     # Rohr ungewählt: Schriftfarbe (hell im Dunkelmodus)
            if ("e", e["id"]) == self._ueber:
                stift.setWidthF(2.5)
            p.setPen(stift)
            p.drawLine(QPointF(*a), QPointF(*b))
        f = QFont(p.font())
        f.setPointSizeF(max(7.0, f.pointSizeF() - 1))
        p.setFont(f)
        for kid, q in self._bild.items():
            an = ("k", kid) in gewaehlt or (self._zug and self._zug["knoten"] == kid)
            p.setPen(QPen(stil.farbe(design.TEXT), 1.2))
            p.setBrush(QBrush(stil.farbe_fest("#FB8C00" if an else design.WEISS)))
            r = KNOTEN_PX + (2 if ("k", kid) == self._ueber else 0)
            p.drawEllipse(QPointF(*q), r, r)
            if self.ed.namen_zeigen:
                p.setPen(stil.farbe(design.TEXT))
                p.drawText(QPointF(q[0] + r + 2, q[1] - r), kid)
        z = self._zug
        if z and z.get("achse") is not None:
            q = self._bild.get(z["knoten"])
            if q:
                p.setPen(QPen(QColor(FARBE_ACHSE[ACHSEN[z["achse"]]]), 1, Qt.DashLine))
                s = z["schirm"]
                p.drawLine(QPointF(q[0] - s[0] * 4000, q[1] - s[1] * 4000), QPointF(q[0] + s[0] * 4000,
                                                                                      q[1] + s[1] * 4000))
                self.live = f"{ACHSEN[z['achse']]} = {z['wert']:g} mm"
                rect = QRectF(q[0] + 14, q[1] + 10, 220, 20)
                p.fillRect(QRectF(rect.x() - 3, rect.y(), p.fontMetrics().horizontalAdvance(self.live) + 8, 20),
                           stil.farbe(design.WEISS, 220))
                p.setPen(stil.farbe_fest(design.TEXT))
                p.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, self.live)

    # ------------------------------------------------------------------ Maus
    def schweben(self, pos):
        t = self.treffer(pos)
        if t != self._ueber:
            self._ueber = t
            self.a.update()
        self.a.setCursor(Qt.OpenHandCursor if t and t[0] == "k" else Qt.PointingHandCursor if t else Qt.ArrowCursor)

    def druck(self, pos, knopf):
        if knopf != Qt.LeftButton:
            return False
        t = self.treffer(pos)
        if t is None:
            return False
        mehr = bool(QApplication.keyboardModifiers() & Qt.ControlModifier)
        self.ed.waehlen([t], dazu=mehr)
        if t[0] == "k":
            self._zug = dict(knoten=t[1], start=pos, achse=None, wert=None)
            self.a.setCursor(Qt.ClosedHandCursor)
        return True

    def ziehen(self, pos, tasten=Qt.NoModifier):
        z = self._zug
        if z is None:
            return
        d = (pos.x() - z["start"].x(), pos.y() - z["start"].y())
        p0 = self.ed.pkt.get(z["knoten"])
        if p0 is None:
            return
        if z["achse"] is None:
            if math.hypot(*d) < ACHSE_PX:
                return
            bild = self.a.bildpunkt()
            q0 = bild(p0)
            beste = None
            for i in range(3):
                v = list(p0)
                v[i] += 1.0
                q = bild(tuple(v))
                s = (q[0] - q0[0], q[1] - q0[1])
                lg = math.hypot(*s)
                if lg < 1e-6:
                    continue
                guete = abs(d[0] * s[0] + d[1] * s[1]) / lg
                if beste is None or guete > beste[0]:
                    beste = (guete, i, s)
            if beste is None:
                return
            _, i, s = beste
            lg = math.hypot(*s)
            z.update(achse=i, schirm=(s[0] / lg, s[1] / lg), je_mm=s, p0=p0[i])
        s = z["je_mm"]
        mm = (d[0] * s[0] + d[1] * s[1]) / (s[0] * s[0] + s[1] * s[1])
        z["wert"] = fangen(z["p0"] + mm, self.ed.raster, not (tasten & Qt.AltModifier))
        self.a.update()

    def loslassen(self, pos=None):
        z, self._zug = self._zug, None
        self.live = ""
        self.a.setCursor(Qt.ArrowCursor)
        if z and z.get("achse") is not None and z["wert"] is not None and abs(z["wert"] - z["p0"]) > 1e-9:
            self.ed.knoten_gezogen(z["knoten"], ACHSEN[z["achse"]].lower(), z["wert"])
        else:
            self.a.update()

    def doppelklick(self, pos):
        t = self.treffer(pos)
        if t is None:
            return False
        self.ed.in_tabelle(t)
        return True

    def kontext(self, pos, global_pos):
        t = self.treffer(pos)
        if t is not None and t not in self.ed.auswahl:
            self.ed.waehlen([t])
        m = QMenu(self.a)
        for text, slot, an in self.ed.menue_eintraege():
            act = m.addAction(text)
            act.setEnabled(an)
            act.triggered.connect(slot)
        m.exec(global_pos)

    def taste(self, e):
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.ed.auswahl:
            self.ed.loeschen()
            return True
        if e.key() == Qt.Key_Escape and self.ed.auswahl:
            self.ed.waehlen([])
            return True
        return False
