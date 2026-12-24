"""Griffe im 3D des Blech-Editors (P5, Plan „Jede Kontur bearbeitbar“, Patrick 15.12.2026).

Dieselben Griffe wie in der Abwicklung des Blechs (blech_zeichnen.kontur_griffe / polygon_ecken): Quadrat je Maß, Kreis
für die Drehung, weiße Kreise für die Eckpunkte eines Polygons. Die Griffe sitzen auf der Oberseite des gefalteten
Blechs (blech3d.falten); gezogen wird über die Bildvektoren je mm der Abwicklung an der Stelle des Griffs, gerechnet
wird dieselbe Änderung wie in der Abwicklung (BlechSkizze.griff_gezogen). Rechnung und Konturen sind dieselben wie bei
der Eingabe in der Tabelle: die Griffe ändern nur die Eingaben.
"""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPen
from PySide6.QtWidgets import QMenu

from . import blech, blech3d, blech_zeichnen as bz, design, stil
from .editor_griffe import EBENE, FANG_PX, MASS, Werkzeug

UEBER = 0.3                         # Griffe so weit über der Oberseite [mm]


class BlechWerkzeug(Werkzeug):
    """Werkzeug der 3D-Ansicht im Teile-Editor Blech (rahmen.art == 'blech')."""

    def __init__(self, rahmen):
        super().__init__(rahmen)
        self.rohr = False

    def aktiv(self):
        d = self.d
        return (self.a is not None and self.a.modell is not None and hasattr(d, "skizze")
                and bool((getattr(d, "ergebnis", None) or {}).get("zuschnitt")))

    def hinweis(self):
        if not self.aktiv() or self.zeile() is None:
            return super().hinweis() if self.aktiv() else None
        return ("Griffe ziehen ändert Maße, Drehung und Eckpunkte (Alt = ohne Fangen) · Doppelklick auf eine Kante "
                "des Polygons fügt einen Punkt ein · Rechtsklick auf einen Punkt löscht ihn")

    # ------------------------------------------------------------------ Geometrie
    def _lage(self, r):
        """(Eingaben, Kontur, Mitte (cx, cy) in der Abwicklung des 3D, Abbildung mm -> 3D) oder None."""
        d = self.d
        e = d.eingaben()
        zs = (d.ergebnis or {}).get("zuschnitt")
        konturen = e.get("konturen") or []
        if not zs or not 0 <= r < len(konturen):
            return None
        z = konturen[r]
        mitte = next(((cx, cy) for k, cx, cy in blech3d.kontur_mitten(e, zs) if k is z), None)
        if mitte is None:
            return None
        try:
            bg = blech3d.biegungen(e, zs, blech3d.aussenkontur(e, zs))
        except (ValueError, TypeError, ZeroDivisionError):
            return None
        s = max(blech._z(e.get("dicke")), 0.1) / 2 + UEBER

        def ort(x, y):
            v, n = blech3d.falten((mitte[0] + x, mitte[1] + y), bg)
            return blech3d._ansicht(tuple(v[i] + n[i] * s for i in range(3)))
        return e, z, mitte, ort

    @staticmethod
    def _bp(bild, p):
        q = bild(p)
        return QPointF(q[0], q[1])

    # ------------------------------------------------------------------ Zeichnen
    def zeichnen(self, p, bild):
        self._griffe, self._mass_felder = [], []
        self._ecke_geo = None
        if not self.aktiv():
            return
        r = self.zeile()
        lg = self._lage(r) if r is not None else None
        if lg is None:
            return
        e, z, _, ort = lg
        p.setRenderHint(p.RenderHint.Antialiasing, True)
        pm = self._bp(bild, ort(0.0, 0.0))
        liste = [(g, g["punkt"]) for g in bz.kontur_griffe(z)]
        liste += [(dict(feld="ecke", i=i, punkt=c, name=f"Punkt {i + 1}"), c) for i, c in enumerate(bz.polygon_ecken(z))]
        ecken = []
        for g, (gx, gy) in liste:
            q = self._bp(bild, ort(gx, gy))
            ex = self._bp(bild, ort(gx + 1.0, gy)) - q          # Bildvektoren je mm der Abwicklung am Griff
            ey = self._bp(bild, ort(gx, gy + 1.0)) - q
            if g["feld"] == "drehung":
                p.setPen(QPen(stil.farbe(EBENE), 1.0, Qt.DashLine))
                p.drawLine(pm, q)
                p.setPen(QPen(QColor(Qt.white), 1.5))
                p.setBrush(QBrush(stil.farbe(EBENE)))
                p.drawEllipse(q, 5.5, 5.5)
            elif g["feld"] == "ecke":
                p.setPen(QPen(stil.farbe(EBENE), 1.5))
                p.setBrush(QBrush(QColor(Qt.white)))
                p.drawEllipse(q, 4.0, 4.0)
                ecken.append(q)
            else:
                p.setPen(QPen(QColor(Qt.white), 1.5))
                p.setBrush(QBrush(stil.farbe(EBENE)))
                p.drawRect(QRectF(q.x() - 4.5, q.y() - 4.5, 9, 9))
            p.setBrush(Qt.NoBrush)
            self._griffe.append(dict(art="blech", griff=g, punkt=q, a=q, b=q, zeile=r, mitte=pm, ex=ex, eq=ey))
        self._ecke_geo = (r, ecken)
        if self.live and self._zug is not None:
            pos = self._zug.get("jetzt") or self._zug["start"]
            f = QFont(p.font())
            f.setBold(True)
            p.setFont(f)
            rect = QRectF(pos.x() + 14, pos.y() + 10, p.fontMetrics().horizontalAdvance(self.live) + 8, 20)
            p.fillRect(rect, stil.farbe(design.KARTE, 220))
            p.setPen(stil.farbe_fest(design.ROT) if getattr(self, "verletzt", None) else MASS)
            p.drawText(rect, Qt.AlignCenter, self.live)

    # ------------------------------------------------------------------ Maus
    def treffer(self, pos):
        nah = [(math.hypot(pos.x() - g["punkt"].x(), pos.y() - g["punkt"].y()), i, g)
               for i, g in enumerate(self._griffe)]
        nah = [x for x in nah if x[0] <= FANG_PX]
        return min(nah, key=lambda x: (x[0], x[1]))[2] if nah else None

    def schweben(self, pos):
        g = self.treffer(pos) if self.aktiv() else None
        self.a.setCursor(Qt.ArrowCursor if g is None else Qt.OpenHandCursor)

    def druck(self, pos, knopf):
        if knopf != Qt.LeftButton or not self.aktiv():
            return False
        if not self._griffe:
            self.a.repaint()
        g = self.treffer(pos)
        if g is None:
            return False
        gr = g["griff"]
        t = ("pecke", (g["zeile"], gr["i"])) if gr["feld"] == "ecke" else ("griff", (g["zeile"], gr))
        self._zug = dict(g, start=pos, jetzt=pos, e=self.d.eingaben(), t=t, zuletzt=None)
        from . import live_pruefung as lp      # S3: Live-Prüfung der gezogenen Kontur
        try:
            self._zug["pr"] = lp.Blech(self._zug["e"], blech.zuschnitt(self._zug["e"]), g["zeile"])
        except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError, AttributeError):
            self._zug["pr"] = None
        self.r._still = True            # kein Rückgängig-Schritt je Mausbewegung
        self.a.setCursor(Qt.ClosedHandCursor)
        return True

    def ziehen(self, pos, tasten=Qt.NoModifier):
        z = self._zug
        if z is None:
            return
        z["jetzt"] = pos
        an = self.fangen_an and not (tasten & Qt.AltModifier)
        dx, dy = self._lokal(dict(ex=z["ex"], eq=z["eq"], mitte=z["start"]), pos)
        sk = self.d.skizze
        try:
            neu = sk.griff_gezogen(z["e"], z["t"], dx, dy, an)
            gueltig = bool(neu) and bool(blech.zuschnitt(neu))
        except (ValueError, TypeError, IndexError, ZeroDivisionError):
            neu, gueltig = None, False
        self.live = sk.live
        self.verletzt = []
        if gueltig and z.get("pr") is not None:
            from . import live_pruefung as lp
            try:
                self.verletzt = z["pr"].pruefen(neu["konturen"][z["zeile"]])
            except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError):
                self.verletzt = []
            t = lp.kurztext(self.verletzt)
            if t:
                self.live = (self.live + " · " if self.live else "") + t
        if gueltig and neu != z["zuletzt"]:
            z["zuletzt"] = neu
            self.d.skizze_geaendert(neu)
        self.a.update()

    def loslassen(self, pos=None):
        z, self._zug = self._zug, None
        self.live = ""
        self.verletzt = []
        self.r._still = False
        self.a.setCursor(Qt.ArrowCursor)
        if z is not None:
            self.r.aktualisieren()      # ein Rückgängig-Schritt für den ganzen Zug
            self.r.waehlen(f"kontur:{z['zeile']}")

    def _aendern(self, r, aenderung):
        """aenderung(z) -> Änderung der Zeile r oder None; an der Kontur mit festgehaltener Lage (bz.festgehalten)."""
        e = bz.festgehalten(self.d.eingaben(), (self.d.ergebnis or {}).get("zuschnitt") or {})
        neu = aenderung(e["konturen"][r])
        if not neu:
            return False
        e["konturen"][r].update(neu)
        self.d.skizze_geaendert(e)
        self.r.waehlen(f"kontur:{r}")
        return True

    def ecke_loeschen(self, g):
        r, i = g["zeile"], g["griff"]["i"]
        if not self._aendern(r, lambda z: bz.polygon_ecke_weg(z, i)):
            return "Mindestens 3 Eckpunkte bleiben."
        return ""

    def ecke_einfuegen(self, pos):
        geo = getattr(self, "_ecke_geo", None)
        if not geo or geo[0] != self.zeile() or len(geo[1]) < 3:
            return False
        r, ecken = geo
        from .blech_dialog import _abstand_strecke
        ab = [(_abstand_strecke(pos, ecken[i], ecken[(i + 1) % len(ecken)]), i) for i in range(len(ecken))]
        d_, i = min(ab)
        if d_ > FANG_PX:
            return False
        return self._aendern(r, lambda z: bz.polygon_ecke_dazu(z, i))

    def doppelklick(self, pos):
        if not self.aktiv():
            return False
        g = self.treffer(pos)
        if g is not None and g["griff"]["feld"] not in ("ecke", "drehung"):
            self.griff_bearbeiten(g)
            return True
        return g is None and self.ecke_einfuegen(pos)

    def griff_bearbeiten(self, g):
        """Doppelklick auf einen Maßgriff: Eingabefeld am Griff; Enter übernimmt."""
        from . import griff_kern as gk
        from .rechenfeld import RechenFeld
        gr = g["griff"]
        f = RechenFeld(gr["wert"], {}, einheit="mm", parent=self.a)
        f.setFixedWidth(90)
        f.move(int(g["punkt"].x() + 8), int(g["punkt"].y() - 10))
        f.selectAll()
        f.show()
        f.setFocus()
        self._feld = f

        def fertig(wert):
            if wert is not None:
                w = max(float(wert), gr.get("lo") or 0.0)
                if gr.get("hi") is not None:
                    w = min(w, gr["hi"])
                self._aendern(g["zeile"], lambda z: gk.aenderung(gr, round(w, 3)))
            f.deleteLater()
            self._feld = None
        f.wert_geaendert.connect(fertig)
        return f

    def kontext(self, pos, global_pos):
        g = self.treffer(pos) if self.aktiv() else None
        if g is not None and g["griff"]["feld"] == "ecke":
            m = QMenu(self.a)
            a = m.addAction(f"Punkt {g['griff']['i'] + 1} löschen", lambda: self.ecke_loeschen(g))
            z = self.d.eingaben()["konturen"][g["zeile"]]
            a.setEnabled(bz.polygon_ecke_weg(z, g["griff"]["i"]) is not None)
            m.exec(global_pos)
            return
        super().kontext(pos, global_pos)

    def taste(self, e):
        return False
