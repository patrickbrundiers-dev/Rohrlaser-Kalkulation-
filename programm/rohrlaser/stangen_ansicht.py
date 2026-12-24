"""Stangenbild-Reiter: Stangenmuster, Übersicht und Detail (Ideen aus Lantek Flex3d, Patrick 24.10.2026 „Alle a“;
Einheitliches UI Nesting, Freigabe Patrick 30.11.2026):

- Übersicht: je Stange eine Tabellenzeile (stangen_ui.StangenTabelle, sortier- und filterbar), daneben der
  Detailbereich der gewählten Stange; gleiche Stangen werden nicht zusammengefasst (F3a).
- Detail: derselbe Detailbereich groß mit Teile-Tabelle und der Abwicklung der ganzen Stange (AbwicklungBild).
- StangenSeite: Umschalter Stangenmuster / Übersicht / Detail (F2a) für den Reiter Stangenbild und das
  Abmessungs-Fenster. Doppelklick auf eine Zeile zeigt die Stange im Detail.

Farben je Position wie im Stangenbild (stil.TEIL_FARBEN), Rest grau, Greiferrest rot, hervorgehobenes Teil orange.
Die Abwicklung rechnet stangen_abwicklung.py; stange_zeichnen ist die gemeinsame Zeichnung einer Stange.
"""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import design
from . import abmessung, rechnen, stil, stangen_abwicklung as sa
from .stammdaten import zahl_als_text
# Abschnitte einer Stange ohne Qt (Audit 26.11.2026, A-01): hier weitergeführt
from .stangen_bereiche import bereiche, letzter_schnitt  # noqa: F401

MUSTER, UEBERSICHT, DETAIL = "Stangenmuster", "Übersicht", "Detail"
ANSICHTEN = (MUSTER, UEBERSICHT, DETAIL)
TIPPS = {MUSTER: "Gleich belegte Stangen zusammengefasst, mit Naht, Drehung und Gehrungen",
         UEBERSICHT: "Jede Stange eine dünne Zeile, nach Abmessung gruppiert – Klick: Stange im Detail",
         DETAIL: "Eine Stange groß mit Kennzahlen, Teilen als Kacheln und der Abwicklung der ganzen Stange"}


def _z(w, stellen=2):
    return "" if w is None else zahl_als_text(w, stellen)


def teil_farben(stangen):
    """{ref: Farbe} je Position in der Reihenfolge des ersten Auftretens (wie das Stangenbild)."""
    out = {}
    for s in stangen:
        for t in s["teile"]:
            if t["ref"] not in out:
                out[t["ref"]] = stil.TEIL_FARBEN[len(out) % len(stil.TEIL_FARBEN)]
    return out


def pos_text(t):
    return str(t["pos"]) if t.get("pos") is not None else (t.get("artikel") or "")


def kennwerte(s, w=None):
    """Kennzahlen einer Stange: teile, summe, rest (= Verschnitt), nutzung, gewicht, kosten, gemeinsam."""
    summe = sum(t["laenge"] for t in s["teile"])
    rest = s["stange"] - s["end"] - summe - s["verlust"]
    w = w or {}
    return dict(teile=len(s["teile"]), summe=summe, rest=w.get("rest", rest),
                nutzung=summe / s["stange"] if s["stange"] else 0, gewicht=w.get("gewicht"), kosten=w.get("kosten"),
                gemeinsam=sum(1 for t in s["teile"] if t.get("trennung") == "gemeinsamer Schnitt"))


def gruppen(stangen):
    """Stangen nach Abmessung, Reihenfolge wie im Schnittplan: [(Kopftext, [Stange])]."""
    out = {}
    for s in stangen:
        out.setdefault(abmessung.gruppe_der_stange(s), []).append(s)
    liste = []
    for st in out.values():
        s = st[0]
        laengen = sorted({x["stange"] for x in st})
        summe = sum(t["laenge"] for x in st for t in x["teile"])
        gesamt = sum(x["stange"] for x in st)
        kopf = (f"{s['profil']} · {rechnen.material_text(s['werkstoff'], s.get('oberflaeche'))} · "
                f"{' / '.join(_z(x, 0) for x in laengen)} mm · {len(st)} {'Stange' if len(st) == 1 else 'Stangen'}"
                f" · Ausnutzung {_z(100 * summe / gesamt, 1) if gesamt else '–'} %"
                + (" · Kundenmaterial" if s.get("beistellung") else "") + (" · MUSTER (eigener Lauf)" if s.get("muster") else ""))
        liste.append((kopf, st))
    return liste


def _tipp_teil(s, t):
    zeilen = [f"Stange {s['nr']} · Pos. {pos_text(t)} · {_z(t['laenge'], 1)} mm"]
    _, text = rechnen.teil_zeichen(t)
    if text:
        zeilen.append(text)
    if t.get("trennung"):
        zeilen.append(f"Zum Vorgänger: {t['trennung']}")
    zeilen.append("Doppelklick: zur Position")
    return "\n".join(zeilen)


def _tipp_stange(s):
    k = kennwerte(s)
    return (f"Stange {s['nr']}: {k['teile']} Teile · Rest {_z(k['rest'], 1)} mm · Nutzung {_z(100 * k['nutzung'], 1)} %"
            "\nKlick: Stange im Detail")


def _punkt(ereignis):
    return ereignis.position() if hasattr(ereignis, "position") else QPointF(ereignis.pos())


# ---------------------------------------------------------------------------------------------- gemeinsame Zeichnung
# Nesting-Arbeitsplatz 2.0 (Patrick 24.11.2026: „wie in der Optimierung anzeigen, mit Gehrungen ineinander und allem,
# was dazu gehört“; „Stangenbild weiterentwickeln und detaillierter machen“): eine Zeichnung je Stange für den Reiter
# Stangenbild und den Nesting-Arbeitsplatz. Höhe: BALKEN_OBEN Beschriftung, Balken, MASS_HOEHE Maßkette, LINEAL_HOEHE.
GRUEN_INEINANDER = "#1E7B34"
MASS_HOEHE, LINEAL_HOEHE = 15, 12


def rest_regel(einst_holen):
    """Regel für die Restfarbe im Stangenbild: f(Stange) -> True (Rest verwertbar, grün) / False (Verschnitt, rot)
    wie nesting.verwertbar: mindestens rest_min_laenge und nach Endbeschnitt, Greiferrest und einem Schnitt noch
    rest_min_nutz. einst_holen() liefert die Einstellungen des Angebots."""
    from . import nesting

    def regel(s):
        einst = einst_holen() or {}
        min_rest = rechnen.einstellung_wert(einst, "rest_min_laenge") or 0.0
        min_nutz = rechnen.einstellung_wert(einst, "rest_min_nutz")
        if not s["teile"]:
            return None
        rest = s["stange"] - max(t["bis"] for t in s["teile"]) - letzter_schnitt(s)
        bedarf = max(min_rest, s["end"] + s["greif"] + letzter_schnitt(s) + max(min_nutz or nesting.REST_MIN_NUTZ, 1e-6))
        return rest + 1e-6 >= bedarf
    return regel


def stange_zeichnen(p, s, x0, yb, hb, m, farben, markiert=None, rest_verwertbar=None, mass=True, lineal=True,
                    gewaehlt=None, schrift=None, ruhig=False):
    """Eine Stange s (Format des Schnittplans) ab x0 [px], Balken oben yb, Höhe hb, Maßstab m [px/mm] zeichnen:
    Endbeschnitt grau, Teile in Positionsfarbe mit schrägen Schnittkanten (Gehrung), Gehrungen ineinander grün,
    gemeinsamer Schnitt als blaues Dreieck, getrennte Schnitte als dunkle Schnittfuge, Schweißnaht rot, Rest grün
    (verwertbar) bzw. rot schraffiert (Verschnitt) bzw. hellgrau (unbekannt), Greiferrest rot (3D-Greifmaß „3D“).
    Darunter die Maßkette (Endbeschnitt, Teillängen, Rest, Greiferrest in mm) und ein Lineal in Metern.
    gewaehlt = Platz des hervorgehobenen Teils. ruhig: Teilfarben aufgehellt, Ränder in dunkler Teilfarbe (Nesting-
    Arbeitsplatz, gleiche Palette wie die Abwicklung, Plan M7). Ergebnis: [(QRectF, Teil-Dict, Platz)] der Teile (Treffer)."""
    klein = QFont(schrift) if schrift is not None else QFont()
    klein.setPointSizeF(max(6.5, klein.pointSizeF() - 2))
    p.save()
    p.setFont(klein)
    flaechen = []

    def rechteck(von, bis, farbe, rand=None):
        r = QRectF(x0 + von * m, yb, max(1.0, (bis - von) * m), hb)
        p.fillRect(r, farbe)
        if rand is not None:
            p.setPen(QPen(rand, 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r)
        return r
    ganz = rechteck(0, s["stange"], stil.farbe(design.Z_GRAU_STANGE))
    letzte = max((t["bis"] for t in s["teile"]), default=s["end"])
    rest_von = letzte + letzter_schnitt(s) if s["teile"] else float(s["end"])
    rest_bis = s["stange"] - s["greif"]
    if rest_bis > rest_von:
        if rest_verwertbar is True:
            rechteck(rest_von, rest_bis, stil.farbe(design.Z_GRUEN_HELL))
        elif rest_verwertbar is False:
            r = QRectF(x0 + rest_von * m, yb, max(1.0, (rest_bis - rest_von) * m), hb)
            p.fillRect(r, stil.farbe(design.ROT_FLAECHE))
            p.fillRect(r, QBrush(stil.farbe(design.Z_ROT_HELL), Qt.BDiagPattern))
    rechteck(0, s["end"], stil.farbe(design.Z_GRAU_HELL))
    greif = rechteck(rest_bis, s["stange"], stil.farbe(design.Z_ROSA))
    if s.get("greif_3d") and greif.width() > 14:
        p.setPen(stil.farbe("#FFFFFF"))
        p.drawText(greif, Qt.AlignCenter, "3D")
    vorher = None
    for platz, t in enumerate(s["teile"]):
        farbe = farben.get(t["ref"], stil.farbe(design.Z_BLAU)) if isinstance(farben, dict) else stil.farbe(design.Z_BLAU)
        farbe = QColor(farbe)
        rand = QPen(stil.farbe(design.Z_SCHWARZ), 1.5)
        if ruhig:
            from .nesting_abwicklung_bild import ruhig as aufhellen
            rand = QPen(stil.farbe(farbe.darker(150).name()), 1.2)
            farbe = stil.farbe(aufhellen(farbe, 0.45).name())
        if vorher is not None and t["von"] - vorher["bis"] > 0 and (t["von"] - vorher["bis"]) * m >= 1.5:
            p.fillRect(QRectF(x0 + vorher["bis"] * m, yb, (t["von"] - vorher["bis"]) * m, hb), stil.farbe(design.Z_SCHIEFER))
        if t.get("kante_a") or t.get("kante_b"):
            ol, or_, ur, ul = rechnen.umriss(t)
            form = QPolygonF([QPointF(x0 + ol * m, yb), QPointF(x0 + or_ * m, yb), QPointF(x0 + ur * m, yb + hb),
                              QPointF(x0 + ul * m, yb + hb)])
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(rand)
            p.setBrush(farbe)
            p.drawPolygon(form)
            p.setBrush(Qt.NoBrush)
            p.setRenderHint(QPainter.Antialiasing, False)
            r = QRectF(x0 + max(ol, ul) * m, yb, max(1.0, (min(or_, ur) - max(ol, ul)) * m), hb)
        else:
            r = QRectF(x0 + t["von"] * m, yb, max(1.0, (t["bis"] - t["von"]) * m), hb)
            p.fillRect(r, farbe)
            p.setPen(rand)
            p.drawLine(r.topLeft(), r.bottomLeft())
            p.drawLine(r.topRight(), r.bottomRight())
        if t.get("material_gespart") and vorher is not None:     # Gehrungen ineinander: beide Kanten grün
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(QPen(QColor(GRUEN_INEINANDER), 3))
            for u, a, b in ((vorher, 1, 2), (t, 0, 3)):
                x = rechnen.umriss(u)
                p.drawLine(QPointF(x0 + x[a] * m, yb), QPointF(x0 + x[b] * m, yb + hb))
            p.setRenderHint(QPainter.Antialiasing, False)
        if t.get("trennung") == "gemeinsamer Schnitt":           # ein Schnitt für zwei gerade Enden
            xg = x0 + t["von"] * m
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(Qt.NoPen)
            p.setBrush(stil.farbe("#1F77B4"))
            p.drawPolygon(QPolygonF([QPointF(xg - 4, yb - 6), QPointF(xg + 4, yb - 6), QPointF(xg, yb - 1)]))
            p.setBrush(Qt.NoBrush)
            p.setRenderHint(QPainter.Antialiasing, False)
        strich = rechnen.naht_strich(t, 270 if t.get("ansicht") == "von oben" else 0)
        if strich and r.width() > 6:
            hy = yb + hb / 2 - strich[0] * (hb / 2 - 3)
            stift = QPen(stil.farbe(design.Z_ROT), 2.5)
            if not strich[1]:
                stift.setStyle(Qt.DashLine)
            p.setPen(stift)
            p.drawLine(QPointF(r.left() + 3, hy), QPointF(r.right() - 3, hy))
        if (markiert is not None and t["ref"] == markiert) or gewaehlt == platz:
            p.setPen(QPen(stil.farbe(stil.ORANGE), 3))
            p.setBrush(Qt.NoBrush)
            p.drawRect(r.adjusted(-1, -1, 1, 1))
        pos = t["pos"] if t.get("pos") is not None else t.get("artikel") or ""
        if r.width() > 46 and hb >= 24:
            p.setPen(stil.schrift_auf(farbe))
            p.drawText(r, Qt.AlignCenter, f"{pos}\n{_z(t['laenge'], 1)}")
        elif r.width() > 16:
            p.setPen(stil.schrift_auf(farbe))
            p.drawText(r, Qt.AlignCenter, str(pos))
        flaechen.append((QRectF(r), t, platz))
        vorher = t
    p.setPen(QPen(stil.farbe(design.TEXT_GRAU), 1))
    p.setBrush(Qt.NoBrush)
    p.drawRect(ganz)
    y = yb + hb + 2
    if mass:                                # Maßkette: Grenzen als Striche, Längen dazwischen
        p.setPen(QPen(stil.farbe(design.TEXT_GRAU), 1))
        grenzen = [0.0, float(s["end"])] + [x for t in s["teile"] for x in (t["von"], t["bis"])] + \
            [rest_bis, float(s["stange"])]
        grenzen = sorted({round(g, 2) for g in grenzen})
        p.drawLine(QPointF(x0, y + 5), QPointF(x0 + s["stange"] * m, y + 5))
        for g in grenzen:
            p.drawLine(QPointF(x0 + g * m, y + 1), QPointF(x0 + g * m, y + 9))
        p.setPen(stil.farbe(stil.TEXT_GRAU))
        fm = p.fontMetrics()
        stuecke = [(t["von"], t["bis"], _z(t["laenge"], 1)) for t in s["teile"]]
        if rest_bis - letzte > 0:
            stuecke.append((letzte, rest_bis, f"Rest {_z(rest_bis - letzte, 0)}"))
        stuecke.append((rest_bis, s["stange"], _z(s["greif"], 0)))
        for von, bis, txt in stuecke:
            w = (bis - von) * m
            if fm.horizontalAdvance(txt) + 4 <= w:
                p.drawText(QRectF(x0 + von * m, y + 4, w, MASS_HOEHE - 2), Qt.AlignHCenter | Qt.AlignTop, txt)
        y += MASS_HOEHE
    if lineal:                              # Lineal: alle 500 mm ein Strich, je Meter beschriftet
        p.setPen(QPen(stil.farbe("#9AA4AF"), 1))
        schritt = 500 if s["stange"] * m > 300 else 1000
        x = 0
        while x <= s["stange"] + 1e-6:
            lang = x % 1000 == 0
            p.drawLine(QPointF(x0 + x * m, y), QPointF(x0 + x * m, y + (6 if lang else 3)))
            if lang and x:
                p.drawText(QRectF(x0 + x * m - 20, y + 2, 40, LINEAL_HOEHE), Qt.AlignHCenter | Qt.AlignTop,
                           f"{x / 1000:g} m")
            x += schritt
    p.restore()
    return flaechen


# ---------------------------------------------------------------------------------------------- Übersicht (L1)
class AbwicklungBild(QWidget):
    """Abwicklung der ganzen Stange (stangen_abwicklung.stange): Mantel als Band (Umfang quer, gestreckt auf eine
    feste Höhe), jedes Teil mit seinen Schnittkanten in Positionsfarbe, Konturen rot, Gravur grün, Schweißnaht der
    Stange rot strichpunktiert (SN). Klick: Teil hervorheben, Doppelklick: zur Position."""
    LINKS, RECHTS, OBEN, BAND = 58, 14, 18, 120
    klick = Signal(str)
    doppelklick = Signal(str)

    def __init__(self):
        super().__init__()
        self.daten, self.farben, self.flaechen, self.markiert = None, {}, [], None
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(self.OBEN + self.BAND + 26)
        self.setToolTip("Abwicklung der Stange: oben = Fläche oben, dann vorne, unten, hinten (Blick von Ende A). "
                        "Klick: Teil hervorheben · Doppelklick: zur Position")

    def setzen(self, daten, farben):
        self.daten, self.farben = daten, {r: QColor(f) for r, f in farben.items()}
        self.update()

    def markieren(self, ref):
        self.markiert = ref
        self.update()

    def _bei(self, punkt):
        return next((t for poly, t in self.flaechen if poly.containsPoint(punkt, Qt.OddEvenFill)), None)

    def mousePressEvent(self, ereignis):
        t = self._bei(_punkt(ereignis))
        if t is not None:
            self.markieren(t["ref"])
            self.klick.emit(t["ref"])
        super().mousePressEvent(ereignis)

    def mouseDoubleClickEvent(self, ereignis):
        t = self._bei(_punkt(ereignis))
        if t is not None:
            self.doppelklick.emit(t["ref"])

    def paintEvent(self, _):
        p = QPainter(self)
        d = self.daten
        if not d:
            p.setPen(stil.farbe(stil.TEXT_GRAU))
            p.drawText(self.rect(), Qt.AlignCenter, "Abwicklung nicht möglich (Profil ohne Querschnitt).")
            return
        breite = max(100, self.width() - self.LINKS - self.RECHTS)
        mx, my = breite / (d["laenge"] or 1), self.BAND / (d["umfang"] or 1)
        x0, y0 = self.LINKS, self.OBEN

        def pkt(x, s):
            return QPointF(x0 + x * mx, y0 + s * my)
        band = QRectF(x0, y0, breite, self.BAND)
        klein = QFont(self.font())
        klein.setPointSizeF(max(7.0, klein.pointSizeF() - 1.5))
        p.setFont(klein)
        p.fillRect(band, stil.farbe(design.Z_GRAU_STANGE))
        p.fillRect(QRectF(x0, y0, d["end"] * mx, self.BAND), stil.farbe(design.Z_GRAU_HELL))
        p.fillRect(QRectF(x0 + (d["laenge"] - d["greif"]) * mx, y0, d["greif"] * mx, self.BAND), stil.farbe(design.Z_ROSA))
        p.setRenderHint(QPainter.Antialiasing, True)
        self.flaechen = []
        for t in d["teile"]:
            poly = QPolygonF([pkt(x, s) for x, s in t["umriss"]])
            farbe = QColor(self.farben.get(t["ref"], stil.farbe(design.Z_BLAU)))
            flaeche = QColor(farbe)
            flaeche.setAlpha(120)
            p.setBrush(flaeche)
            wahl = self.markiert is not None and t["ref"] == self.markiert
            p.setPen(QPen(stil.farbe(stil.ORANGE), 2.5) if wahl else QPen(stil.farbe(design.Z_SCHWARZ), 1.2))
            p.drawPolygon(poly)
            self.flaechen.append((poly, t))
        p.setBrush(Qt.NoBrush)
        p.save()
        p.setClipRect(band)
        for t in d["teile"]:
            for k in t["konturen"]:
                farbe = stil.farbe(design.Z_GRUEN) if k["gravur"] else stil.farbe(design.ROT)
                p.setPen(QPen(farbe, 1.2, Qt.DashLine if k["verteilt"] else Qt.SolidLine))
                for stueck in sa.kontur_teile(k["punkte"], d["umfang"]):
                    poly = QPolygonF([pkt(x, s) for x, s in stueck])
                    r = poly.boundingRect()
                    if r.width() < 3 and r.height() < 3:
                        p.drawEllipse(r.center(), 1.8, 1.8)
                    elif k["gravur"]:
                        p.drawPolyline(poly)
                    else:
                        p.drawPolygon(poly)
        p.restore()
        p.setRenderHint(QPainter.Antialiasing, False)
        for i, (name, s0, s1) in enumerate(d["streifen"]):
            if i:
                p.setPen(QPen(stil.farbe(design.Z_GRAU), 0.8, Qt.DashLine))
                p.drawLine(pkt(0, s0), pkt(d["laenge"], s0))
            p.setPen(stil.farbe(stil.TEXT_GRAU))
            p.drawText(QRectF(2, y0 + s0 * my, self.LINKS - 8, (s1 - s0) * my), Qt.AlignRight | Qt.AlignVCenter, name)
        if d["naht"] is not None:
            p.setPen(QPen(stil.farbe(design.Z_ROT), 1.6, Qt.DashDotLine))
            p.drawLine(pkt(0, d["naht"]), pkt(d["laenge"], d["naht"]))
            p.drawText(QRectF(x0 + 4, y0 + d["naht"] * my - 14, 40, 13), Qt.AlignLeft | Qt.AlignVCenter, "SN")
        p.setPen(QPen(stil.farbe(design.TEXT_GRAU), 1))
        p.drawRect(band)
        p.setPen(stil.farbe(stil.TEXT_GRAU))
        p.drawText(QRectF(x0, 0, breite, self.OBEN - 2), Qt.AlignLeft | Qt.AlignVCenter,
                   f"Ende A · Umfang {_z(d['umfang'], 1)} mm (quer gestreckt)")
        p.drawText(QRectF(x0, 0, breite, self.OBEN - 2), Qt.AlignRight | Qt.AlignVCenter, f"{_z(d['laenge'], 0)} mm")
        if d["fehlt"]:
            p.setPen(stil.farbe(stil.ROT))
            p.drawText(QRectF(x0, y0 + self.BAND + 2, breite, 20), Qt.AlignLeft | Qt.AlignVCenter,
                       "Ohne Daten (nicht gezeichnet): Pos. " + ", ".join(str(x) for x in d["fehlt"]))
        p.end()


# ---------------------------------------------------------------------------------------------- Detail (L2)

class StangenSeite(QWidget):
    """Reiter Stangenbild bzw. Bereich im Abmessungs-Fenster (Einheitliches UI Nesting, Freigabe Patrick 30.11.2026):
    Umschalter Stangenmuster / Übersicht / Detail.

    - Stangenmuster: das klassische Stangenbild (gleich belegte Stangen zusammengefasst)
    - Übersicht: Stangentabelle mit Filter (stangen_ui.StangenTabelle) links, Detailbereich der gewählten Stange rechts
    - Detail: derselbe Detailbereich groß mit Teile-Tabelle und der Abwicklung der Stange

    ansicht = Start-Ansicht, merken(Ansicht) wird bei jedem Umschalten gerufen. Signale: klick(ref), doppelklick(ref).
    bild = das klassische Stangenbild (Muster), rolle = sein Rollbereich. Das frühere Maus-Popup entfällt (F1): das
    Detail steht in der Übersicht dauerhaft neben der Tabelle."""
    klick = Signal(str)
    doppelklick = Signal(str)

    def __init__(self, ansicht=UEBERSICHT, merken=None):
        super().__init__()
        from PySide6.QtWidgets import QSplitter
        from .angebot_fenster import Stangenbild
        from . import nesting_ansicht_ui as ui, stangen_ui as su
        self.merken = merken
        self.stangen, self.werte, self.farben, self.abw, self.abw_cache = [], {}, {}, None, {}
        self.nr, self.markiert, self._abw_offen = None, None, True
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 0)
        leiste = QHBoxLayout()
        leiste.setSpacing(0)
        self.knoepfe = QButtonGroup(self)
        self.knoepfe.setExclusive(True)
        seg = []
        for name in ANSICHTEN:
            b = ui.knopf(name, {MUSTER: "muster", UEBERSICHT: "liste", DETAIL: "blick"}.get(name), TIPPS[name],
                         umschalten=True)
            b.clicked.connect(lambda _=False, n=name: self.ansicht_setzen(n))
            self.knoepfe.addButton(b)
            seg.append(b)
        leiste.addWidget(ui.segment(seg))
        self.setStyleSheet(ui.leisten_stil())
        leiste.addSpacing(12)
        self.info = QLabel()
        self.info.setObjectName("nebentext")
        leiste.addWidget(self.info, 1)
        lay.addLayout(leiste)
        # Stangenmuster
        self.bild = Stangenbild()
        self.bild.klick.connect(self._teil)
        self.bild.doppelklick.connect(self.doppelklick)
        self.rolle = QScrollArea()
        self.rolle.setWidgetResizable(True)
        self.rolle.setWidget(self.bild)
        # Übersicht: Tabelle + Detail
        self.tabelle = su.StangenTabelle()
        self.tabelle.setMinimumHeight(24)          # rollt bei wenig Höhe (1280 × 680; 1024 × 640 mit Filterzeile, U4)
        self.filter = su.StangenFilter(self.tabelle)
        self.tabelle.gewaehlt.connect(self.stange_zeigen)
        self.tabelle.doppelklick.connect(lambda nr: self.stange_zeigen(nr, ansicht=DETAIL))
        self.tabelle.aktion.connect(self._tabellen_aktion)
        self.seiten_detail = su.StangenDetailBereich()
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(6)
        ll.addWidget(self.filter)
        ll.addWidget(self.tabelle, 1)
        uebersicht = QSplitter(Qt.Horizontal)
        uebersicht.addWidget(links)
        detail_rechts = QScrollArea()              # rollt bei wenig Höhe, statt dem Fenster eine Mindesthöhe aufzuzwingen
        detail_rechts.setWidgetResizable(True)
        detail_rechts.setFrameShape(QFrame.NoFrame)
        detail_rechts.setWidget(self.seiten_detail)
        uebersicht.addWidget(detail_rechts)
        uebersicht.setStretchFactor(0, 3)
        uebersicht.setStretchFactor(1, 2)
        uebersicht.setSizes([900, 600])
        # Detail: derselbe Bereich groß + Abwicklung der Stange
        self.detail = su.StangenDetailBereich()
        t = QLabel("Abwicklung der Stange")
        t.setObjectName("abschnitt")
        self.abwicklung = AbwicklungBild()
        self.abwicklung.klick.connect(self._teil)
        self.abwicklung.doppelklick.connect(self.doppelklick)
        self.detail.layout().addWidget(t)
        self.detail.layout().addWidget(self.abwicklung)
        self.detail.teile.setMinimumHeight(180)
        for d in (self.seiten_detail, self.detail):
            d.blaettern.connect(self.stange_zeigen)
            d.teil.connect(self._teil)
            d.doppelklick.connect(self.doppelklick)
        detail_rolle = QScrollArea()
        detail_rolle.setWidgetResizable(True)
        detail_rolle.setFrameShape(QFrame.NoFrame)
        detail_rolle.setWidget(self.detail)
        self.rollen = {MUSTER: self.rolle, UEBERSICHT: uebersicht, DETAIL: detail_rolle}
        self.stapel = QStackedWidget()
        for w in self.rollen.values():
            self.stapel.addWidget(w)
        lay.addWidget(self.stapel, 1)
        self.ansicht = None
        self.ansicht_setzen(ansicht if ansicht in ANSICHTEN else UEBERSICHT, melden=False)

    # ------------------------------------------------------------------ Daten
    def setzen(self, paare, abwicklung=None):
        """paare = [(Stange, Werte oder None)] wie rechnen.anzeige_stangen(…, sw); abwicklung(s) = Daten der
        Abwicklung (stangen_abwicklung.stange) oder None."""
        self.stangen = [s for s, _ in paare]
        self.werte = {s["nr"]: w for s, w in paare}
        self.farben = teil_farben(self.stangen)
        self.abw, self.abw_cache = abwicklung, {}
        self.bild.setzen(dict(stangen=self.stangen) if self.stangen else None, self.farben)
        self.tabelle.nesting_an = bool(getattr(self.bild, "nesting_an", False))
        self.tabelle.setzen(self.stangen, self.farben, self.rest_regel())
        self.filter.setzen()
        self.info.setText(f"{len(self.stangen)} {'Stange' if len(self.stangen) == 1 else 'Stangen'}"
                          if self.stangen else "")
        nummern = [s["nr"] for s in self.stangen]
        self.stange_zeigen(self.nr if self.nr in nummern else (nummern[0] if nummern else None))
        self.markieren(self.markiert if any(t["ref"] == self.markiert for s in self.stangen for t in s["teile"])
                       else None, springen=False)

    def rest_regel(self):
        return getattr(self.bild, "rest_regel", None)

    def stange(self, nr):
        return next((s for s in self.stangen if s["nr"] == nr), None)

    def abwicklung_daten(self, s):
        if self.abw is None or s is None:
            return None
        if s["nr"] not in self.abw_cache:
            try:
                self.abw_cache[s["nr"]] = self.abw(s)
            except (ValueError, KeyError, TypeError, ZeroDivisionError):
                self.abw_cache[s["nr"]] = None
        return self.abw_cache[s["nr"]]

    def gleiche(self, s):
        """Nummern der Stangen, die genauso belegt sind wie s (Stangenmuster)."""
        return next((nr for x, nr in self.bild.muster if s["nr"] in nr), [s["nr"]])

    def _rest_ok(self, s):
        regel = self.rest_regel()
        if s is None or regel is None:
            return None
        try:
            return regel(s)
        except (KeyError, TypeError, ValueError):
            return None

    # ------------------------------------------------------------------ Bedienung
    def ansicht_setzen(self, name, melden=True):
        if name not in ANSICHTEN:
            return
        self.ansicht = name
        for b in self.knoepfe.buttons():
            b.setChecked(b.text() == name)
        self.stapel.setCurrentWidget(self.rollen[name])
        if name == DETAIL and self._abw_offen:
            self.stange_zeigen(self.nr)
        if name == UEBERSICHT and self.nr is not None:
            self.tabelle.waehlen(self.nr, melden=False)
        if melden and self.merken:
            self.merken(name)

    def stange_zeigen(self, nr, ansicht=None):
        """Stange nr in beiden Detailbereichen zeigen und in der Tabelle wählen; ansicht = dabei umschalten."""
        self.nr = nr
        s = self.stange(nr)
        if nr is not None:
            self.tabelle.waehlen(nr, melden=False)
        w = self.werte.get(nr) or {}
        zusatz = [(a, b) for a, b in (("Gewicht", f"{_z(w.get('gewicht'), 1)} kg" if w.get("gewicht") else ""),
                                      ("Material", f"{_z(w.get('kosten'))} €" if w.get("kosten") else "")) if b]
        if s is not None and len(self.gleiche(s)) > 1:
            zusatz.append(("gleich belegt wie", ", ".join(str(x) for x in self.gleiche(s) if x != nr)))
        nummern, ok = [x["nr"] for x in self.stangen], self._rest_ok(s)
        for d in (self.seiten_detail, self.detail):
            d.setzen(s, self.farben, nummern, ok, zusatz)
            d.markieren(self.markiert)
        # Abwicklung erst rechnen, wenn das Detail zu sehen ist (Performance-Plan P9: bei einem Rohr mit 1.000
        # Bohrungen kostete sie bei jedem Öffnen des Angebots 2,4 s, auch wenn niemand ins Detail schaute)
        self._abw_offen = ansicht != DETAIL and self.ansicht != DETAIL
        self.abwicklung.setzen(None if self._abw_offen else self.abwicklung_daten(s), self.farben)
        self.abwicklung.markieren(self.markiert)
        if ansicht:
            self.ansicht_setzen(ansicht)

    def markieren(self, ref, springen=True):
        """Teil ref überall hervorheben; springen: Detail auf die erste Stange mit dem Teil, Muster hinscrollen."""
        self.markiert = ref
        self.bild.markieren(ref)
        if springen and ref is not None and not (self.stange(self.nr) and any(
                t["ref"] == ref for t in self.stange(self.nr)["teile"])):
            nr = next((s["nr"] for s in self.stangen if any(t["ref"] == ref for t in s["teile"])), None)
            if nr is not None:
                self.stange_zeigen(nr)
        for d in (self.seiten_detail, self.detail, self.abwicklung):
            d.markieren(ref)
        if springen and ref is not None:
            i = next((i for i, (s, _) in enumerate(self.bild.muster) if any(t["ref"] == ref for t in s["teile"])), None)
            if i is not None:
                self.rolle.ensureVisible(0, self.bild.muster_y(i), 0, self.bild.ZEILE)

    def muster_zeigen(self, i):
        """i-tes Stangenmuster zeigen (Schnittmuster-Tabelle im Abmessungs-Fenster): Muster hinscrollen, im Detail und
        in der Übersicht seine erste Stange."""
        self.markieren(None)
        if 0 <= i < len(self.bild.muster):
            self.rolle.ensureVisible(0, self.bild.muster_y(i), 0, self.bild.ZEILE)
            self.stange_zeigen(self.bild.muster[i][1][0])

    def _tabellen_aktion(self, name, nr):
        if name == "detail":
            self.stange_zeigen(nr, ansicht=DETAIL)
        elif name == "nesting" and getattr(self.bild, "nesting_an", False):
            self.bild.nesting.emit(nr)
        elif name == "position":
            s = self.stange(nr)
            if s and s["teile"]:
                self.doppelklick.emit(s["teile"][0]["ref"])

    def _teil(self, ref):
        self.markieren(ref, springen=False)
        self.klick.emit(ref)
