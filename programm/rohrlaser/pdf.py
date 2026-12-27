"""PDF-Ausgabe: Angebot, Werkstattpapiere (Schnittpläne mit Stangenbild) und Kalkulation.

Die Inhalte kommen aus ausgabe.py; hier wird nur gesetzt (reportlab, A4).
"""
import base64
import datetime
import io
import os
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, LongTable,
                                Image, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle)
from reportlab.pdfgen import canvas as rl_canvas

from . import NAME, ausgabe, design, leistung, masstext, querschnitt, rechnen, stangen_abwicklung
from .rechnen import kostenarten
from .stammdaten import zahl_als_text

SCHRIFT, FETT = "Helvetica", "Helvetica-Bold"
BLAU = colors.HexColor(design.AKZENT)
TINTE = colors.HexColor(design.TEXT)
FLAECHE = colors.HexColor(design.FLAECHE)
HELLBLAU = colors.HexColor(design.BLAU_FLAECHE)
STAFFEL_FLAECHE = colors.HexColor(design.FLAECHE)     # Kasten der Staffelpreise im Angebot
ROT = colors.HexColor("#C00000")
TEILFARBEN = ["#BDD7EE", "#C6E0B4", "#FFE699", "#D9D2E9", "#B4C6E7", "#F8CBAD", "#CCECFF", "#E2EFDA", "#EDEDBE"]

S = ParagraphStyle("normal", fontName=SCHRIFT, fontSize=9, leading=11, textColor=TINTE)
S_KLEIN = ParagraphStyle("klein", parent=S, fontSize=8, leading=9.5)
S_FETT = ParagraphStyle("fett", parent=S, fontName=FETT)
S_KOPF = ParagraphStyle("kopf", parent=S, fontName=FETT, textColor=BLAU, fontSize=8, leading=9.5)
S_RECHTS = ParagraphStyle("rechts", parent=S, alignment=TA_RIGHT)
S_TITEL = ParagraphStyle("titel", parent=S, fontName=FETT, fontSize=design.PDF_TITEL, leading=18, textColor=BLAU)
S_H2 = ParagraphStyle("h2", parent=S, fontName=FETT, fontSize=design.PDF_ABSCHNITT, leading=13, spaceBefore=6, spaceAfter=4,
                      textColor=BLAU)
S_ROT = ParagraphStyle("rot", parent=S_FETT, textColor=ROT)
S_ZELLE = ParagraphStyle("zelle", parent=S, fontSize=8.5, leading=10)
S_ZELLE_R = ParagraphStyle("zelle_r", parent=S_ZELLE, alignment=TA_RIGHT)
ZEBRA = colors.HexColor("#F3F7FB")
LINIE = colors.HexColor(design.RAHMEN)
GRAU = colors.HexColor(design.TEXT_GRAU)
GRUEN = colors.HexColor(design.Z_GRUEN)


def _z(w, stellen=2):
    if not isinstance(w, (int, float)) or isinstance(w, bool):
        return "" if w is None else str(w)
    if stellen is not None and round(w, stellen) == 0:      # kein "-0,00" aus Gleitkommaresten
        w = 0
    t = zahl_als_text(w, stellen)
    if _EN:         # OFFER-015 englisches Angebot: 1,234.56
        t = t.replace(".", "\x00").replace(",", ".").replace("\x00", ",")
    return t


_EN = False         # OFFER-015: True, solange angebot_pdf ein englisches Angebot schreibt


def _b(t):
    """Feste Bezeichnung im Angebots-PDF, englisch bei englischem Angebot (englisch.py)."""
    if not _EN:
        return t
    from . import englisch
    return englisch.bezeichnung(t)


def _p(text, stil=S):
    t = "" if text is None else masstext.text(str(text))     # Abmessungen kompakt ('QR 40x40x3', masstext)
    return Paragraph(t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>"), stil)


AUFDRUCK = ""        # quer über jede Seite, z. B. "TESTVERSION" bei einer Testlizenz (Hauptfenster.lizenz_anwenden)


def _kuerzen(text, schrift, groesse, breite):
    """text so weit kürzen (mit '…' am Ende), dass er in breite [pt] passt."""
    if stringWidth(text, schrift, groesse) <= breite:
        return text
    while text and stringWidth(text + "…", schrift, groesse) > breite:
        text = text[:-1]
    return text.rstrip() + "…"


def fuss_zeilen(text, platz, groesse=7.5, kleinste=6.5, max_zeilen=3):
    """Fußzeilentext so setzen, dass er links neben 'Seite x von y' Platz hat (platz in pt): erst die Schrift bis
    kleinste verkleinern, sonst an den Trennern (' | ' bzw. ' · ') in zwei, notfalls drei Zeilen teilen (möglichst
    gleich lang); passt auch das nicht, wird jede Zeile mit '…' gekürzt. Ergebnis (Größe, Zeilen)."""
    text = text or ""
    g = groesse
    while g > kleinste and stringWidth(text, SCHRIFT, g) > platz:
        g = round(g - 0.5, 1)
    if stringWidth(text, SCHRIFT, g) <= platz:
        return g, [text]
    teile = re.split(r"(   \|   | \| | · )", text)
    stuecke, trenner = teile[0::2], teile[1::2]
    if len(stuecke) < 2:
        return g, [_kuerzen(text, SCHRIFT, g, platz)]

    def zeile(a, b):
        return "".join(stuecke[i] + (trenner[i] if i < b - 1 else "") for i in range(a, b)).strip()

    def breite(z, gr):
        return max(stringWidth(x, SCHRIFT, gr) for x in z)
    n = len(stuecke)
    beste = None
    for anzahl in range(2, max_zeilen + 1):
        if anzahl > n:
            break
        grenzen = [(j,) for j in range(1, n)] if anzahl == 2 else \
            [(j, k) for j in range(1, n - 1) for k in range(j + 1, n)]
        zeilen = min(([zeile(a, b) for a, b in zip((0,) + t, t + (n,))] for t in grenzen),
                     key=lambda z: breite(z, groesse))
        # drei Zeilen stehen enger (2,3 mm): höchstens 6 pt, notfalls bis 5,5 pt
        g2, unten = (groesse, kleinste) if anzahl == 2 else (min(groesse, 6.0), min(kleinste, 5.5))
        while g2 > unten and breite(zeilen, g2) > platz:
            g2 = round(g2 - 0.5, 1)
        if breite(zeilen, g2) <= platz:
            return g2, zeilen
        beste = (g2, zeilen)
    g2, zeilen = beste
    return g2, [_kuerzen(z, SCHRIFT, g2, platz) for z in zeilen]


FUSS_HOEHEN = {1: (8,), 2: (9.3, 6.3), 3: (9.2, 6.9, 4.6)}     # Grundlinien der Fußzeilen [mm]


class _Seitenzahlen(rl_canvas.Canvas):
    """Canvas mit 'Seite x von y' und Fußzeilentext auf jeder Seite."""
    fuss = ""
    linie = None        # Farbe einer feinen Linie über der Fußzeile, None = keine
    spalten = ()        # Geschäftsbrief (Angebot, AB, Lieferschein): Firmenangaben in Spalten statt einer Fußzeile
    folge = ""          # Kopfzeile ab Seite 2 ('Angebot 2026-00001 · Fortsetzung'), leer = keine
    band = ""           # Kennzeichnung oben rechts auf jeder Seite ('INTERN · NICHT AN KUNDEN'), leer = keine

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._seiten = []

    def showPage(self):
        self._seiten.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        n = len(self._seiten)
        for i, zustand in enumerate(self._seiten, start=1):
            self.__dict__.update(zustand)
            breite = self._pagesize[0]
            seite = f"Page {i} of {n}" if _EN else f"Seite {i} von {n}"
            platz = breite - 24 * mm - stringWidth(seite, SCHRIFT, 7.5) - 5 * mm
            if self.spalten:
                if self.folge and i > 1:
                    self._folge_kopf(breite)
                self._brief_fuss(breite, seite)
                super().showPage()
                continue
            if self.band:
                self._band(breite)
            groesse, zeilen = fuss_zeilen(self.fuss, platz)
            if self.linie is not None:          # bei drei Fußzeilen etwas höher, damit die Linie frei bleibt
                hoehe = (12.3 if len(zeilen) == 3 else 11.5) * mm
                self.setStrokeColor(self.linie)
                self.setLineWidth(0.5)
                self.line(12 * mm, hoehe, breite - 12 * mm, hoehe)
            self.setFont(SCHRIFT, 7.5)
            self.setFillColor(colors.HexColor(design.Z_GRAU_DUNKEL))
            self.drawRightString(breite - 12 * mm, 8 * mm, seite)
            self.setFont(SCHRIFT, groesse)
            for zeile, hoehe in zip(zeilen, FUSS_HOEHEN[len(zeilen)]):
                self.drawString(12 * mm, hoehe * mm, zeile)
            self.setFont(SCHRIFT, 7.5)
            if AUFDRUCK:
                self.saveState()
                self.setFont(SCHRIFT, 64)
                self.setFillColor(colors.HexColor("#B42318"), alpha=0.18)
                self.translate(breite / 2, self._pagesize[1] / 2)
                self.rotate(35)
                self.drawCentredString(0, -20, AUFDRUCK)
                self.restoreState()
                self.setFont(SCHRIFT, 7.5)
                self.setFillColor(colors.HexColor("#B42318"))
                self.drawCentredString(breite / 2, 8 * mm, AUFDRUCK)
            super().showPage()
        super().save()


    def _band(self, breite):
        """Bernsteinfarbene Kennzeichnung oben rechts (interne Dokumente, PDF-Prüfung 11.12.2026 Paket 2)."""
        gr = design.PDF_KLEIN
        w = stringWidth(self.band, FETT, gr) + 6 * mm
        y = self._pagesize[1] - 9.5 * mm
        self.saveState()
        self.setFillColor(INTERN_FLAECHE)
        self.rect(breite - 12 * mm - w, y - 1.6 * mm, w, 5 * mm, stroke=0, fill=1)
        self.setFillColor(INTERN_TEXT)
        self.setFont(FETT, gr)
        self.drawRightString(breite - 15 * mm, y, self.band)
        self.restoreState()

    def _folge_kopf(self, breite):
        """Kopf der Folgeseiten eines Briefs: Dokument und Nummer mit 'Fortsetzung', feine Linie darunter."""
        y = self._pagesize[1] - 12 * mm
        self.setFillColor(GRAU)
        self.setFont(SCHRIFT, design.PDF_KLEIN)
        self.drawString(12 * mm, y, _kuerzen(self.folge, SCHRIFT, design.PDF_KLEIN, breite - 24 * mm))
        self.setStrokeColor(LINIE)
        self.setLineWidth(0.5)
        self.line(12 * mm, y - 2.5 * mm, breite - 12 * mm, y - 2.5 * mm)

    def _brief_fuss(self, breite, seite):
        """Fuß eines Geschäftsbriefs: feine Linie, darunter bis zu drei Spalten Firmenangaben, rechts 'Seite x von y'."""
        self.setStrokeColor(LINIE)
        self.setLineWidth(0.5)
        self.line(12 * mm, 19 * mm, breite - 12 * mm, 19 * mm)
        self.setFillColor(GRAU)
        self.setFont(SCHRIFT, design.PDF_KLEIN)
        self.drawRightString(breite - 12 * mm, 15.5 * mm, seite)
        platz = breite - 24 * mm - 22 * mm
        g = design.PDF_KLEIN
        bedarf = [max(stringWidth(z, FETT, g) for z in sp) + 4 * mm for sp in self.spalten]
        f_ = min(1.0, platz / sum(bedarf)) if bedarf else 1.0
        x = 12 * mm
        for i, (spalte, w) in enumerate(zip(self.spalten, bedarf)):
            w *= f_
            for j, zeile in enumerate(spalte[:3]):
                f = FETT if (i == 0 and j == 0) else SCHRIFT
                self.setFont(f, g)
                self.drawString(x, (15.5 - 3.4 * j) * mm, _kuerzen(zeile, f, g, w - 3 * mm))
            x += w + (platz - sum(bedarf) * f_) / max(1, len(self.spalten) - 1) if f_ == 1.0 else w
        if AUFDRUCK:
            self.saveState()
            self.setFont(SCHRIFT, 64)
            self.setFillColor(colors.HexColor("#B42318"), alpha=0.18)
            self.translate(breite / 2, self._pagesize[1] / 2)
            self.rotate(35)
            self.drawCentredString(0, -20, AUFDRUCK)
            self.restoreState()


def brief_spalten(einst):
    """Firmenangaben für den Fuß eines Geschäftsbriefs aus den Briefkopfzeilen 1-4 (an ' · ' geteilt): Spalte 1 Firma
    und Anschrift (bis einschließlich der Angabe mit Postleitzahl), Spalte 2 Kontakt (Telefon, E-Mail, Internet),
    Spalte 3 der Rest (Register, Steuer, Bank); höchstens drei Zeilen je Spalte."""
    teile = [t.strip() for i in range(1, 5) for t in (einst.get(f"briefkopf_{i}") or "").split(" · ") if t.strip()]
    if not teile:
        return ()
    plz = next((i for i, t in enumerate(teile) if re.search(r"\b\d{4,5}\s+\S", t)), None)
    ende = plz + 1 if plz is not None and plz < 4 else 1
    anschrift, rest = teile[:ende], teile[ende:]
    kontakt = [t for t in rest if re.search(r"(?i)\b(tel|fon|fax|mobil)\b|@|www\.|https?://", t)]
    sonst = [t for t in rest if t not in kontakt]

    def drei(z):
        return tuple(z[:2] + [" · ".join(z[2:])]) if len(z) > 3 else tuple(z)
    return tuple(drei(z) for z in (anschrift, kontakt, sonst) if z)


OHNE_RAND = dict(leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)


INTERN_BAND = "INTERN · NICHT AN KUNDEN"
INTERN_FLAECHE = colors.HexColor(design.GELB_FLAECHE)     # Hinweisfarbe wie die interne Angebotsakte
INTERN_TEXT = colors.HexColor(design.GELB_TEXT)


class AtomarDoc(BaseDocTemplate):
    """Wie BaseDocTemplate, schreibt aber erst <Datei>.neu und benennt erst nach dem fertigen Aufbau um (Plan
    Serverbetrieb robuster S7: nie eine halbe PDF in der Ablage, auch nicht bei Netzabbruch oder Absturz)."""

    def __init__(self, filename, **kw):
        self._ziel = str(filename) if isinstance(filename, (str, os.PathLike)) else None
        super().__init__(self._ziel + ".neu" if self._ziel is not None else filename, **kw)

    def build(self, *args, **kw):
        if self._ziel is None:
            return super().build(*args, **kw)
        try:
            super().build(*args, **kw)
            os.replace(self.filename, self._ziel)
        except BaseException:
            try:
                os.unlink(self.filename)
            except OSError:
                pass
            raise


def _dokument(pfad, titel, fuss, quer=False, auch_quer=False, spalten=(), folge="", autor=None, betreff="",
              band="", zweispaltig=False):
    """folge: Kopfzeile der Folgeseiten eines Geschäftsbriefs ('Angebot 2026-00001 · Fortsetzung', PDF-Prüfung
    11.12.2026 H2), die Folgeseiten beginnen dafür etwas tiefer. autor/betreff: Metadaten des PDFs (M4); ohne autor
    der Programmname. zweispaltig: zusätzliche Vorlage 'zwei' mit zwei Spalten (lange schmale Listen, H7)."""
    hoch = landscape(A4) if quer else A4
    unten = 22 * mm if spalten else 15 * mm
    doc = AtomarDoc(str(pfad), pagesize=hoch, title=titel, author=autor or NAME, subject=betreff or "",
                          creator=NAME, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=unten)
    oben = 12 * mm
    vorlagen = [PageTemplate(id="hoch", pagesize=hoch, autoNextPageTemplate="folge" if folge else None,
                             frames=[Frame(12 * mm, unten, hoch[0] - 24 * mm, hoch[1] - oben - unten, id="f1",
                                           **OHNE_RAND)])]
    if folge:
        oben = FOLGE_OBEN
        vorlagen.append(PageTemplate(id="folge", pagesize=hoch, autoNextPageTemplate="folge",
                                     frames=[Frame(12 * mm, unten, hoch[0] - 24 * mm, hoch[1] - oben - unten, id="f3",
                                                   **OHNE_RAND)]))
    if zweispaltig:
        b2 = (hoch[0] - 24 * mm - ZWEI_LUECKE) / 2
        vorlagen.append(PageTemplate(id="zwei", pagesize=hoch, autoNextPageTemplate="zwei", frames=[
            Frame(12 * mm + i * (b2 + ZWEI_LUECKE), unten, b2, hoch[1] - oben - unten, id=f"z{i}", **OHNE_RAND)
            for i in (0, 1)]))
    if auch_quer:
        q = landscape(A4)
        vorlagen.append(PageTemplate(id="quer", pagesize=q,
                                     frames=[Frame(12 * mm, 15 * mm, q[0] - 24 * mm, q[1] - 27 * mm, id="f2", **OHNE_RAND)]))
    doc.addPageTemplates(vorlagen)
    if band:
        doc.keywords = band
    leinwand = type("Leinwand", (_Seitenzahlen,), {"fuss": fuss, "linie": LINIE, "spalten": spalten, "folge": folge,
                                                   "band": band})
    return doc, leinwand


ZWEI_LUECKE = 8 * mm     # Abstand der Spalten der Vorlage 'zwei'
ZWEI_STANGEN_AB = 6      # Stangenbild im Kalkulations-PDF ab so vielen Stangenmustern ab Seite 2 zweispaltig
ZWEI_AB = 60             # Bearbeitungen im Kalkulations-PDF ab so vielen Zeilen (gut eine Seite) zweispaltig
FOLGE_OBEN = 20 * mm     # oberer Rand der Folgeseiten eines Briefs mit Folgekopf (Platz für die Kopfzeile)


def _tabelle(daten, breiten, kopfzeilen=1, rechts=(), fett_zeilen=(), wiederholen=True, zebra=False, groesse=8.5):
    """Liste im Stil des Angebots: ohne Gitter, Kopf dunkelblau mit Linie, feine Linien zwischen den Zeilen, jede
    zweite Zeile leicht hinterlegt; fett_zeilen (Summen) hellblau."""
    for zeile in daten[:kopfzeilen]:       # Kopf über Zahlenspalten rechtsbündig wie die Werte
        for c in rechts:
            if isinstance(zeile[c], Paragraph):
                zeile[c].style = ParagraphStyle(zeile[c].style.name + "_r", parent=zeile[c].style, alignment=TA_RIGHT)
    for r, zeile in enumerate(daten[kopfzeilen:], kopfzeilen):
        schrift = FETT if r in fett_zeilen else SCHRIFT
        for c, zelle in enumerate(zeile):     # Text breiter als die Spalte: umbrechen statt in die Nachbarspalte
            if isinstance(zelle, str) and c < len(breiten) and stringWidth(zelle, schrift, groesse) > breiten[c] - 6:
                zeile[c] = _p(zelle, S_ZELLE_R if c in rechts else S_ZELLE)
    t = LongTable(daten, colWidths=breiten, repeatRows=kopfzeilen if wiederholen else 0)
    stil = [("FONT", (0, 0), (-1, -1), SCHRIFT, groesse), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("LINEBELOW", (0, kopfzeilen), (-1, -1), 0.3, LINIE)]
    if kopfzeilen:
        stil += [("LINEBELOW", (0, kopfzeilen - 1), (-1, kopfzeilen - 1), 0.8, BLAU),
                 ("VALIGN", (0, 0), (-1, kopfzeilen - 1), "BOTTOM"), ("FONT", (0, 0), (-1, kopfzeilen - 1), FETT, 8)]
    if zebra:
        stil.append(("ROWBACKGROUNDS", (0, kopfzeilen), (-1, -1), [colors.white, ZEBRA]))
    for c in rechts:
        stil.append(("ALIGN", (c, kopfzeilen), (c, -1), "RIGHT"))
    for r in fett_zeilen:
        stil += [("FONT", (0, r), (-1, r), FETT, 8.5), ("BACKGROUND", (0, r), (-1, r), HELLBLAU)]
    n = len(daten) - kopfzeilen
    if n <= KLEINE_TABELLE:         # kurze Tabelle nicht auf zwei Seiten teilen
        stil.append(("NOSPLIT", (0, 0), (-1, -1)))
    else:           # längere: nie nur 1-2 Zeilen allein oben oder unten auf einer Seite (z. B. die Summenzeile)
        stil += [("NOSPLIT", (0, 0), (-1, kopfzeilen + 2)), ("NOSPLIT", (0, len(daten) - 3), (-1, -1))]
    t.setStyle(TableStyle(stil))
    return t


KLEINE_TABELLE = 5      # Zeilen ohne Kopf: so kurze Tabellen bleiben auf einer Seite (PDF-Design 12.11.2026)


def _dok_kopf(titel, kopf, einst, breite, angaben=None, warnung=None):
    """Kopf der internen PDFs: Firmenname klein, Titel groß, kleines Logo rechts, Linie; darunter die Angaben
    (Bezeichnung grau über dem Wert) und ggf. eine rote Warnung."""
    firma = (einst or {}).get("briefkopf_1") or ""
    links = ([_p(firma, ParagraphStyle("fk", parent=S, fontSize=8, textColor=GRAU))] if firma else []) + \
        [_p(titel, S_TITEL)]
    logo = logo_bild(einst, 32 * mm, 13 * mm)
    t = Table([[links, logo or ""]], colWidths=[breite - 40 * mm, 40 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LINEBELOW", (0, 0), (-1, 0), 0.8, BLAU)]))
    if angaben is None:
        angaben = [("Angebot", kopf.get("nummer")), ("Kunde", kopf.get("kunde")), ("Maschine", kopf.get("maschine")),
                   ("erstellt", _erstellt())]
    angaben = [(a, b) for a, b in angaben if b not in (None, "")]
    inhalt = [t, Spacer(1, 3 * mm)]
    if angaben:
        grau = ParagraphStyle("ag", parent=S, fontSize=design.PDF_KLEIN, leading=9, textColor=GRAU)
        a = Table([[_p(x, grau) for x, _ in angaben], [_p(y, S_FETT) for _, y in angaben]],
                  colWidths=angaben_breiten([str(y) for _, y in angaben], breite), hAlign="LEFT")
        a.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        inhalt.append(a)
    if warnung:
        inhalt += [Spacer(1, 2 * mm), _p(warnung, S_ROT)]
    return inhalt + [Spacer(1, 4 * mm)]


def angaben_breiten(werte, breite, ueblich=55 * mm):
    """Spaltenbreiten der Kopfangaben: je Angabe üblich höchstens 55 mm (gleich breit); braucht ein Wert mehr (langer
    Kundenname), bekommt er den Platz, den die kürzeren nicht brauchen."""
    n = len(werte)
    gleich = min(ueblich, breite / n)
    bedarf = [stringWidth(w, FETT, 9) + 6 for w in werte]
    if all(b <= gleich for b in bedarf):
        return [gleich] * n
    knapp = [max(min(b, gleich), 22 * mm) for b in bedarf]          # kurze Werte schmaler, mindestens 22 mm
    frei = breite - sum(knapp)
    mehr = [max(0.0, b - k) for b, k in zip(bedarf, knapp)]
    if frei <= 0 or not sum(mehr):
        return [breite / n] * n
    f = min(1.0, frei / sum(mehr))
    return [k + m * f for k, m in zip(knapp, mehr)]


def _kacheln(werte, breite, je_zeile=None):
    """Kennzahlen als Kacheln: [(Bezeichnung, Wert[, Farbe])] nebeneinander, hellblau hinterlegt."""
    n = je_zeile or len(werte)
    abstand = 3 * mm
    w = (breite - abstand * (n - 1)) / n
    grau = ParagraphStyle("kg", parent=S, fontSize=7.5, leading=9, textColor=GRAU)
    zellen, spalten = [], []
    for i, x in enumerate(werte):
        farbe = x[2] if len(x) > 2 and x[2] is not None else TINTE
        zellen.append([_p(x[0], grau), _p(x[1], ParagraphStyle("kw", parent=S_FETT, fontSize=11.5, leading=14,
                                                              textColor=farbe))])
        spalten.append(w)
        if i < len(werte) - 1:
            zellen.append("")
            spalten.append(abstand)
    stil = [("LEFTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    stil += [("BACKGROUND", (2 * i, 0), (2 * i, 0), FLAECHE) for i in range(len(werte))]
    stil += [("LINEBEFORE", (2 * i, 0), (2 * i, 0), 2, BLAU if i == 0 else LINIE) for i in range(len(werte))]
    t = Table([zellen], colWidths=spalten, hAlign="LEFT")
    t.setStyle(TableStyle(stil))
    return t


class Kaestchen(Flowable):
    """Leeres Kästchen zum Abhaken (Werkstattpapiere)."""

    def wrap(self, breite, hoehe):
        return 4.5 * mm, 4.5 * mm

    def draw(self):
        self.canv.setStrokeColor(colors.HexColor("#404040"))
        self.canv.setLineWidth(0.8)
        self.canv.rect(0, 0.3 * mm, 4.2 * mm, 4.2 * mm, fill=0, stroke=1)


def _kopfzeile(texte):
    return [_p(t, S_KOPF) for t in texte]


def _erstellt():
    return datetime.datetime.now().strftime("%d.%m.%Y %H:%M")


# ------------------------------------------------------------------ Angebot
S_A = ParagraphStyle("a", parent=S, fontSize=9, leading=11.5)
S_A_FETT = ParagraphStyle("a_fett", parent=S_A, fontName=FETT)
S_A_GRAU = ParagraphStyle("a_grau", parent=S_A, textColor=GRAU)
S_A_ARTIKEL = ParagraphStyle("a_artikel", parent=S_A, fontSize=8, leading=10)       # lange Art.-Nr. lesbar (V3)
S_A_ARTIKEL_GRAU = ParagraphStyle("a_artikel_grau", parent=S_A_ARTIKEL, textColor=GRAU)
S_A_RECHTS = ParagraphStyle("a_rechts", parent=S_A, alignment=TA_RIGHT)
S_A_STAFFEL = ParagraphStyle("a_staffel", parent=S_A_RECHTS, textColor=colors.HexColor("#404040"))
S_A_KOPF = ParagraphStyle("a_kopf", parent=S_A, fontName=FETT, textColor=BLAU, fontSize=8.5)
S_A_KOPF_R = ParagraphStyle("a_kopf_r", parent=S_A_KOPF, alignment=TA_RIGHT)
S_A_TITEL = ParagraphStyle("a_titel", parent=S, fontName=FETT, fontSize=design.PDF_TITEL, leading=18, textColor=BLAU)
S_A_FIRMA = ParagraphStyle("a_firma", parent=S, fontName=FETT, fontSize=12, leading=15, textColor=BLAU)
S_A_ABSENDER = ParagraphStyle("a_absender", parent=S, fontSize=6.5, leading=8, textColor=GRAU)
S_A_ANSCHRIFT = ParagraphStyle("a_anschrift", parent=S, fontSize=10, leading=13)


def logo_bild(einst, breite=55 * mm, hoehe=24 * mm):
    """Firmenlogo aus der Einstellung 'logo' (Bilddaten als Base64) in die Box breite x hoehe eingepasst;
    None ohne oder mit unlesbarem Logo."""
    daten = (einst or {}).get("logo") or ""
    if not daten:
        return None
    try:
        roh = io.BytesIO(base64.b64decode(daten.split(",", 1)[-1]))
        b, h = ImageReader(roh).getSize()
        f = min(breite / b, hoehe / h)
        roh.seek(0)
        bild = Image(roh, width=b * f, height=h * f, mask="auto")
    except Exception:       # beschädigte Einstellung: Angebot ohne Logo statt Abbruch
        return None
    bild.hAlign = "RIGHT"
    return bild


STAFFEL_HINWEIS = "Staffelpreise bei Einzelbestellung dieser Position"
STAFFEL_HINWEIS_SATZ = "Staffelpreise bei Einzelbestellung dieses Satzes"
STAFFEL_HINWEIS_STUFE = "Staffelpreise je Stufe bei gemeinsamer Bestellung aller Positionen dieser Stufe"


def _preis_pe(preis, pe):
    """Preis je Einheit, bei Kleinteilen mit Preiseinheit (Plan B3): '3,74 je 100'."""
    return _z(preis) + (f" je {_z(pe, 0)}" if pe and pe > 1 else "")


def _staffel_text(st, satz=False):
    n = _z(st["menge"], 0)
    stufe = f"Stufe {st['stufe']}: " if st.get("gemeinsam") and st.get("stufe") else ""
    einheit = ('Satz' if st['menge'] == 1 else 'Sätze') if satz and not st.get("baugruppe") else 'Stk.'
    zzgl = f" (zzgl. einmalig {_z(st['einmal'])} €)" if st.get("einmal") else ""
    if _EN:
        stufe = f"Level {st['stufe']}: " if stufe else ""
        einheit = ('set' if st['menge'] == 1 else 'sets') if einheit in ('Satz', 'Sätze') else 'pcs.'
        zzgl = f" (plus one-off {_z(st['einmal'])} €)" if zzgl else ""
        return f"{stufe}From {n} {einheit} each{zzgl}"
    return f"{stufe}Ab {n} {einheit} je{zzgl}"


def brief_kopf(einst, anschrift, daten, titel, ap=None):
    """Kopf eines Geschäftsbriefs (Angebot, Auftragsbestätigung, Lieferschein; Breite 186 mm): oben Logo bzw.
    Firmenname, Anschrift mit Absenderzeile im Fensterbereich (DIN 5008), rechts daneben die Briefdaten [(Bezeichnung,
    Wert)] und der Ansprechpartner ap {name, telefon, email}, darunter der Titel. Die Firmenangaben stehen im Fuß
    (brief_spalten)."""
    firma = [einst.get(f"briefkopf_{i}") or "" for i in range(1, 5)]
    logo = logo_bild(einst, 60 * mm, 20 * mm)
    links = "" if logo else _p(firma[0], S_A_FIRMA)
    t = Table([[links, logo or ""]], colWidths=[120 * mm, 66 * mm], rowHeights=[22 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0)]))
    inhalt = [t, Spacer(1, 9 * mm)]
    sp = brief_spalten(einst)       # Rücksendeangabe (DIN 5008): Firma und Anschrift, ohne Telefon und E-Mail
    absender = " · ".join(sp[0]) if sp else ""
    links = ([_p(absender, S_A_ABSENDER), Spacer(1, 2 * mm)] if absender else []) + \
        [_p("\n".join(str(x) for x in anschrift if x), S_A_ANSCHRIFT)]
    ap = ap or {}
    daten = list(daten) + [(_b("Ansprechpartner"), ap.get("name")), (_b("Telefon"), ap.get("telefon"))]
    zeilen = [[_p(a, S_A_GRAU), _p(b, S_A_RECHTS)] for a, b in daten if b not in (None, "")]
    stil = [("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ("TOPPADDING", (0, 0), (-1, -1), 0.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.5),
            ("VALIGN", (0, 0), (-1, -1), "TOP")]          # Bezeichnung oben neben mehrzeiligem Wert (Ihre Anfrage)
    if ap.get("email"):         # E-Mail über die ganze Breite (lange Adressen ohne Umbruch)
        stil.append(("SPAN", (0, len(zeilen)), (1, len(zeilen))))
        zeilen.append([_p(ap["email"], S_A_RECHTS), ""])
    rechts = Table(zeilen or [[""]], colWidths=[26 * mm, 48 * mm])
    rechts.setStyle(TableStyle(stil))
    t = Table([[links, rechts]], colWidths=[112 * mm, 74 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return inhalt + [t, Spacer(1, 12 * mm), _p(titel, S_A_TITEL), Spacer(1, 4 * mm)]


def _angebot_kopf(kopf, ang, einst, ab=None):
    """Briefkopf des Angebots (brief_kopf). ab: Daten der Auftragsbestätigung (auftragsbestaetigung_pdf), dann Titel
    und Datenblock der AB."""
    kunde = [kopf.get("kunde")] + list(ang.get("anschrift") or ())
    if ab is None:
        bis = ausgabe.gueltig_bis(kopf, dict(einst, gueltigkeit=ang["gueltig_tage"]) if ang.get("gueltig_tage")
                                  is not None else einst)
        daten = [("Angebots-Nr.", kopf.get("nummer")), ("Datum", ausgabe.datum_text(kopf.get("datum"))),
                 ("Gültig bis", bis.strftime("%d.%m.%Y") if bis else ""), ("Kunden-Nr.", kopf.get("kundennr"))]
        if ang.get("kundenreferenz"):
            daten.append(("Ihre Anfrage", ang["kundenreferenz"]))
        if ang.get("lieferadresse"):        # Kundenverwaltung: gewählte Lieferadresse des Kunden
            daten.append(("Lieferanschrift", ", ".join(ang["lieferadresse"])))
        titel = f"{_b('Angebot')} {kopf.get('nummer') or ''}".strip()
    else:
        daten = [("AB-Nr.", ab.get("nummer")), ("Datum", ausgabe.datum_text(ab.get("datum"))),
                 ("Unser Angebot", kopf.get("nummer")), ("vom", ausgabe.datum_text(kopf.get("datum"))),
                 ("Kunden-Nr.", kopf.get("kundennr")), ("Ihre Bestellung", ab.get("bestellung")),
                 ("Ihre Anfrage", ang.get("kundenreferenz")), ("Liefertermin", ab_termin_text(ab.get("liefertermin"), ab.get("lieferart"))),
                 ("Lieferanschrift", ", ".join(ang.get("lieferadresse") or ()))]
        titel = f"{_b('Auftragsbestätigung')} {ab.get('nummer') or ''}".strip()
    daten = [(_b(a), w) for a, w in daten]
    # Bearbeiter des Angebots (Benutzer und Kürzel, teilen.mitarbeiter)
    inhalt = brief_kopf(einst, kunde, daten, titel, ang.get("ansprechpartner"))
    from .staffel_einzelangebot import pdf_zeile        # Einzelangebot einer Stufe (C-2026-005 P6-C)
    zeile = pdf_zeile(kopf, englisch=_EN)
    if zeile:
        inhalt += [_p(zeile, S_A), Spacer(1, 3 * mm)]
    if ab is not None and ab.get("text"):
        inhalt += [_p(ab["text"], S_A), Spacer(1, 4 * mm)]
    return inhalt


def ab_termin_text(iso, lieferart=None):
    """Liefertermin der Auftragsbestätigung: '15.11.2026 (KW 46)', mit lieferart '15.11.2026 (KW 46) frei Haus'
    (frachtzeit.py); leer ohne Termin."""
    try:
        d = datetime.date.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return ""
    if _EN:
        art = {"frei Haus": "delivered free", "ab Werk": "ex works"}.get(lieferart, lieferart)
        return f"{d.strftime('%d.%m.%Y')} (CW {d.isocalendar()[1]})" + (f" {art}" if art else "")
    return f"{d.strftime('%d.%m.%Y')} (KW {d.isocalendar()[1]})" + (f" {lieferart}" if lieferart else "")


def _angebot_positionen(ang):
    """Positionstabelle ohne Raster: je Position Hauptzeile (Menge, Einheit, Preis, Gesamt), darunter eingerückt
    die Staffelpreise 'Ab 10 Stk. je', danach die übrigen Zeilen des Positionstexts; feine Linie zwischen Positionen."""
    kopf = [_b(t) for t in ("Pos.", "Art.-Nr.", "Bezeichnung", "Menge", "Einh.", "Preis/Einh. €", "Gesamt €")]
    daten = [[_p(t, S_A_KOPF_R if i in (3, 5, 6) else S_A_KOPF) for i, t in enumerate(kopf)]]
    stil = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 3),
            ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 1),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1), ("LINEBELOW", (0, 0), (-1, 0), 1, BLAU),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 4), ("ALIGN", (4, 1), (4, -1), "CENTER")]

    def zeile(werte):
        daten.append(werte)
        return len(daten) - 1

    def staffeln(liste, satz=False):
        # als eigener heller Kasten unter der Bezeichnung: nicht mit der Menge der Position zu verwechseln (C-9)
        von = len(daten)
        if liste:
            teile = [f"{_staffel_text(st, satz).removesuffix(' je')}: {_preis_pe(st['preis'], st.get('preiseinheit'))} €"
                     for st in liste]
            r = zeile(["", "", _p("   ·   ".join(teile), S_A), "", "", "", ""])
            stil.append(("SPAN", (2, r), (5, r)))
        if liste:           # jede Stufe ist eine eigene Bestellung (Rüsten, Pauschalen, Mindestpreis je Stufe)
            text = STAFFEL_HINWEIS_STUFE if all(st.get("gemeinsam") for st in liste) else \
                STAFFEL_HINWEIS_SATZ if satz else STAFFEL_HINWEIS
            if any(st.get("gemeinsam") for st in liste) and not all(st.get("gemeinsam") for st in liste):
                text += "; Zeilen mit Stufe: bei gemeinsamer Bestellung aller Positionen dieser Stufe"
            if _EN:
                from . import englisch
                text = englisch.text(text)
            r = zeile(["", "", _p(text, S_A_GRAU), "", "", "", ""])
            stil.append(("SPAN", (2, r), (5, r)))
            stil.extend([("BACKGROUND", (2, von), (5, r), STAFFEL_FLAECHE), ("LINEBEFORE", (2, von), (2, r), 1.5, BLAU)])

    def alternativen(liste, pos, art):
        """Alternativpositionen (C-2026-007 P5): Darstellung A (Vorgabe) als heller Kasten unter der Hauptposition
        mit Preis je Stück, B als eigene Zeilen „10A“ mit vollem Text; die Gesamtspalte bleibt leer bzw. in
        Klammern – Alternativen stehen nie in der Angebotssumme."""
        nicht = _b("Alternative – nicht in der Angebotssumme")
        if art == "eigene Zeilen":
            for a in liste:
                von = zeile([_p(a["nummer"]), _p(a.get("artikel"), S_A_ARTIKEL),
                             _p(f"{_b('Alternative zu Pos.')} {_z(pos, 0)}" + (f": {a['titel']}" if a.get("titel")
                                                                             else ""), S_A_FETT),
                             _p(_z(a["menge"], 0), S_A_RECHTS), _p(_b("Stk.")),
                             _p(_preis_pe(a["preis"], a.get("preiseinheit")), S_A_RECHTS),
                             _p(f"({_z(a['gesamt'])})" if a.get("gesamt") is not None else "", S_A_STAFFEL)])
                text_zeilen(a.get("text"))
                r = zeile(["", "", _p(nicht + (f" · {_b('vom Kunden ausgewählt')}" if a.get("ausgewaehlt") else ""),
                                      S_A_GRAU), "", "", "", ""])
                stil.append(("SPAN", (2, r), (5, r)))
                stil.extend([("BACKGROUND", (0, von), (-1, r), STAFFEL_FLAECHE),
                             ("LINEBEFORE", (0, von), (0, r), 1.5, GRAU)])
            return
        von = len(daten)
        for a in liste:
            titel = a.get("titel") if a.get("titel") and a.get("titel") != a.get("kurz") else ""
            text = f"{_b('Alternative')} {a['nummer']}" + (f" – {titel}" if titel else "") + \
                f": {a['kurz']}" + (f" ({_b('vom Kunden ausgewählt')})" if a.get("ausgewaehlt") else "")
            zeile(["", "", _p(text, S_A), _p(_z(a["menge"], 0), S_A_STAFFEL), _p(_b("Stk.")),
                   _p(_preis_pe(a["preis"], a.get("preiseinheit")), S_A_STAFFEL), _p("–", S_A_STAFFEL)])
        r = zeile(["", "", _p(nicht, S_A_GRAU), "", "", "", ""])
        stil.append(("SPAN", (2, r), (5, r)))
        stil.extend([("BACKGROUND", (2, von), (-1, r), STAFFEL_FLAECHE), ("LINEBEFORE", (2, von), (2, r), 1.5, GRAU)])

    def text_zeilen(text, stil_text=S_A_GRAU):
        if text:
            r = zeile(["", "", _p(text, stil_text), "", "", "", ""])
            stil.append(("SPAN", (2, r), (4, r)))

    gruppen, start = [], None
    for z in ang["zeilen"]:
        if z["art"] != "satzteil":
            if start is not None:
                gruppen.append((start, len(daten) - 1))
            start = len(daten)
        bez = bezeichnung_zeile(z)
        if z["art"] == "satzteil":
            text = _p(z["text"], S_A_GRAU) if not bez else \
                [_p(bez, S_A_FETT), _p(z["text"], S_A_GRAU)]
            r = zeile([_p(_z(z["pos"], 0), S_A_GRAU), _p(z["artikel"], S_A_ARTIKEL_GRAU), text, "", "", "", ""])
            stil.append(("SPAN", (2, r), (4, r)))
            continue
        erste, _, rest = (z["text"] or "").partition("\n")
        if bez:         # F1 (Patrick 12.11.2026): Bezeichnung des Kunden fett, Profiltext darunter
            erste, rest = bez, z["text"]
        zeile([_p(_z(z["pos"], 0)), _p(z["artikel"], S_A_ARTIKEL), _p(erste, S_A_FETT), _p(_z(z["menge"], 0), S_A_RECHTS),
               _p(z.get("einheit") or _b("Satz" if z["art"] == "satz" else "Stk.")),
               _p(_preis_pe(z["preis"], z.get("preiseinheit")), S_A_RECHTS),
               _p(_z(z["gesamt"]), S_A_RECHTS)])
        staffeln(z.get("staffeln") or (), z["art"] == "satz")
        text_zeilen(rest)
        if z.get("alternativen"):
            alternativen(z["alternativen"], z.get("pos"), ang.get("alternativen_darstellung"))
    ohne = [st for st in ang.get("staffeln") or () if not st.get("zugeordnet", True)]
    for st in ohne:            # Stufe ohne passende Angebotszeile: mit eigener Bezeichnung anhängen
        if start is not None:
            gruppen.append((start, len(daten) - 1))
        start = zeile([_p(st.get("pos")), "", _p(st.get("text"), S_A_FETT), "", "", "", ""])
        stil.append(("SPAN", (2, start), (4, start)))
        staffeln([st], st["art"] == "satz")
    if start is not None:
        gruppen.append((start, len(daten) - 1))
    for i, (von, bis) in enumerate(gruppen):
        stil += [("TOPPADDING", (0, von), (-1, von), 3), ("BOTTOMPADDING", (0, bis), (-1, bis), 2.5)]
        if i < len(gruppen) - 1:
            stil.append(("LINEBELOW", (0, bis), (-1, bis), 0.5, LINIE))
    stil.append(("LINEBELOW", (0, -1), (-1, -1), 1, BLAU))
    breiten = [11 * mm, 30 * mm, 66 * mm, 16 * mm, 15 * mm, 24 * mm, 24 * mm]     # Einh. 'pausch.' passt
    t = LongTable(daten, colWidths=breiten, repeatRows=1)
    t.setStyle(TableStyle(stil))
    # Eine Position (Satz mit seinen Teilen) bleibt auf einer Seite zusammen, solange sie auf eine Seite passt. Ein
    # größerer Satz darf umbrechen (sonst bricht reportlab mit LayoutError ab, Performance-Plan 25.10.2026 P8).
    hoehen = _zeilen_hoehen(daten, breiten, stil)
    t.setStyle(TableStyle([("NOSPLIT", (0, von), (-1, bis)) for von, bis in gruppen
                           if sum(hoehen[von:bis + 1]) <= GRUPPE_MAX_HOEHE]))
    return t


def bezeichnung_zeile(z):
    """Bezeichnung einer Angebotszeile für die erste Zeile (F1, Patrick 12.11.2026); leer, wenn keine da ist oder sie
    schon im Positionstext steht (Zukaufteile, Baugruppen)."""
    bez = " ".join(str(z.get("bezeichnung") or "").split())
    if not bez:
        return ""
    # als ganzes Wort im Positionstext, ohne die Vermerke 'Muster – …' (PDF-Prüfung 11.12.2026 N1: Bezeichnung
    # 'Muster' fehlte, 'Rohr' verschwand in 'Rundrohr')
    text = "\n".join(t for t in str(z.get("text") or "").split("\n") if not t.startswith(("Muster – ", "Sample – ")))
    return "" if re.search(r"(?<!\w)" + re.escape(bez) + r"(?!\w)", text, re.IGNORECASE) else bez


def _zeilen_hoehen(daten, breiten, stil, rand=3, oben_unten=7):
    """Höhe jeder Tabellenzeile [pt], geschätzt aus den Absätzen (verbundene Zellen über ihre ganze Breite), ohne die
    Tabelle selbst umzubrechen. Großzügig gerechnet (Abstände wie bei der ersten und letzten Zeile einer Gruppe)."""
    spannen = {}
    for befehl, (c0, r0), (c1, _), *_ in stil:
        if befehl == "SPAN":
            spannen[(r0, c0)] = c1
    out = []
    for r, zeile in enumerate(daten):
        h, ueber = 0.0, -1
        for c, zelle in enumerate(zeile):
            if c <= ueber:
                continue
            ende = spannen.get((r, c), c)
            ueber = ende
            if hasattr(zelle, "wrap"):
                h = max(h, zelle.wrap(sum(breiten[c:ende + 1]) - 2 * rand, 1e6)[1])
        out.append(h + oben_unten)
    return out


GRUPPE_MAX_HOEHE = 600      # pt: kleiner als der Textbereich einer A4-Seite (765 pt) abzüglich Tabellenkopf


@leistung.gemessen("PDF: Angebot")
def angebot_pdf(pfad, kopf, ang, einst, ab=None):
    """ang = ausgabe.angebot(...). ab: Auftragsbestätigung (auftragsbestaetigung_pdf). ang['englisch'] (OFFER-015,
    englisch.angebot): Bezeichnungen und Zahlen englisch."""
    global _EN
    _EN = bool(ang.get("englisch"))
    try:
        _angebot_pdf(pfad, kopf, ang, einst, ab)
    finally:
        _EN = False


def _angebot_pdf(pfad, kopf, ang, einst, ab=None):
    firma = " · ".join(t for t in (einst.get(f"briefkopf_{i}") or "" for i in range(1, 5)) if t)
    titel = f"{_b('Auftragsbestätigung')} {ab.get('nummer') or ''}" if ab else f"{_b('Angebot')} {kopf.get('nummer') or ''}"
    fuss = "   |   ".join(t for t in (firma, titel.strip()) if t)
    sp = brief_spalten(einst)
    folge = f"{titel.strip()} · {'continued' if _EN else 'Fortsetzung'}"
    autor = (sp[0][0] if sp else "") or (einst.get("briefkopf_1") or "").split(" · ")[0].strip() or None
    betreff = " – ".join(t for t in (titel.strip(), kopf.get("kunde") or "") if t)
    doc, leinwand = _dokument(pfad, titel, fuss, spalten=sp, folge=folge, autor=autor, betreff=betreff)
    inhalt = _angebot_kopf(kopf, ang, einst, ab)
    inhalt.append(_angebot_positionen(ang))

    satz = _z(100 * ang["mwst_satz"], 0 if float(100 * ang["mwst_satz"]).is_integer() else 1)
    summen = [[_p(_b("Summe netto"), S_A), _p(_z(ang["netto"]) + " €", S_A_RECHTS)],
              [_p(f"{_b('zzgl. MwSt.')} {satz} %", S_A), _p(_z(ang["mwst"]) + " €", S_A_RECHTS)],
              [_p(_b("Gesamtbetrag"), ParagraphStyle("g", parent=S_A_FETT, textColor=BLAU, fontSize=10)),
               _p(_z(ang["brutto"]) + " €", ParagraphStyle("gr", parent=S_A_FETT, alignment=TA_RIGHT, textColor=BLAU,
                                                            fontSize=10))]]
    t = Table(summen, colWidths=[52 * mm, 30 * mm], hAlign="RIGHT")
    t.setStyle(TableStyle([("LINEABOVE", (0, 2), (-1, 2), 0.8, BLAU), ("LINEBELOW", (0, 2), (-1, 2), 0.8, BLAU),
                           ("TOPPADDING", (0, 2), (-1, 2), 4), ("BOTTOMPADDING", (0, 2), (-1, 2), 4),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    schluss = [t]

    # Konditionen nach der Summe, jede Angabe eine Zeile; ältere Angebote ohne Lieferzeit: nur die Bedingungen.
    # Summe und Konditionen bleiben zusammen auf einer Seite (Patrick 28.10.2026, V2)
    bed = ang["bedingungen"] if "bedingungen" in ang else einst.get("bedingungen")
    liefer = ang.get("lieferzeit")
    if ab is not None and ab.get("liefertermin"):       # AB: der vereinbarte Termin statt der Lieferzeit
        liefer = f"{_b('Liefertermin')}: {ab_termin_text(ab['liefertermin'], ab.get('lieferart'))}."
    texte = [t for t in (liefer, ang.get("beistellung"), ang.get("muster"), ang.get("fracht"),
                         ang.get("zahlung"), ang.get("mindestpreis"), bed) if t]
    # PDF-Prüfung 11.12.2026 (H1): nur die Summe mit dem Anfang des folgenden Blocks (Überschrift und erste Zeile)
    # bleibt zusammen; der Rest der Konditionen darf auf die nächste Seite fließen. Vorher blieb der ganze Block
    # zusammen, Seite 1 blieb zu einem Drittel leer und die Summe stand allein auf Seite 2.
    rest = []
    if ang.get("rahmen"):       # Abruf-/Rahmenangebot (Patrick 30.10.2026, 6a): eigener Block vor den Konditionen
        schluss += [Spacer(1, 8 * mm), KeepTogether([_p(_b("Rahmenbedingungen"), S_A_KOPF), Spacer(1, 1.5 * mm),
                                                      _p(ang["rahmen"], S_A_GRAU)])]
        if texte:
            rest += [Spacer(1, 8 * mm), KeepTogether([_p(_b("Konditionen"), S_A_KOPF), Spacer(1, 1.5 * mm),
                                                      _p(texte[0], S_A)])] + [_p(t, S_A) for t in texte[1:]]
    elif texte:
        schluss += [Spacer(1, 8 * mm), _p(_b("Konditionen"), S_A_KOPF), Spacer(1, 1.5 * mm), _p(texte[0], S_A)]
        rest += [_p(t, S_A) for t in texte[1:]]
    inhalt += [Spacer(1, 3 * mm), KeepTogether(schluss)] + rest
    doc.build(inhalt, canvasmaker=leinwand)


def auftragsbestaetigung_pdf(pfad, kopf, ang, einst, ab):
    """Auftragsbestätigung im Layout des Angebots (Plan 29.10.2026 1c): ab = {nummer, datum, bestellung,
    liefertermin, text}. Bestätigt werden die bestellten Mengen, Staffelpreise entfallen."""
    ang = dict(ang, staffeln=[], zeilen=[dict(z, staffeln=[]) for z in ang["zeilen"]])
    angebot_pdf(pfad, kopf, ang, einst, ab)


# ------------------------------------------------------------------ Werkstattpapiere mit Stangenbild
class StangenBalken(Flowable):
    """Ein Stangenmuster maßstäblich: Endbeschnitt grau, Teile farbig (Pos., Länge), dicke Linie = Schnitt,
    Rest hellgrau, Greiferrest rot. Schweißnaht als roter Strich auf jedem Teil; in der Titelzeile je Stange
    Querschnitt von Ende A mit rotem Punkt an der Naht, gedrehte Teile und die Ersparnis der Gehrungen ineinander
    (grüne Schnittkanten)."""
    HOEHE = 26 * mm         # 3 Stangen mit Abwicklung je Seite (Patrick 28.10.2026, V1)
    GRUEN = colors.HexColor("#1E7B34")

    def __init__(self, m, farben):
        super().__init__()
        self.m, self.farben = m, farben

    def wrap(self, breite, hoehe):
        self.breite = breite
        return breite, self.HOEHE

    def _symbol(self, q, lage, x, y):
        """Querschnitt 2,6 mm ab (x, y) unten links, Naht als roter Punkt."""
        c, g = self.canv, 2.6 * mm
        b, h = rechnen.symbol_masse(q)
        mx, my = x + g / 2, y + g / 2
        c.setStrokeColor(colors.HexColor("#404040"))
        c.setLineWidth(0.5)
        if q and q[0] == "Kasten":
            c.rect(mx - b * g / 2, my - h * g / 2, b * g, h * g, fill=0, stroke=1)
        else:
            c.circle(mx, my, g / 2, fill=0, stroke=1)
        if lage is not None:
            nx, ny = rechnen.naht_punkt(q, lage)
            c.setFillColor(colors.HexColor(design.Z_ROT))
            c.circle(mx + nx * g, my + ny * g, 0.55 * mm, fill=1, stroke=0)

    def draw(self):
        c, m, s = self.canv, self.m, self.m["stange"]
        lang = s["stange"] or 1
        f = self.breite / lang
        y, h = (4 * mm, 10 * mm) if self.breite < 200 * mm else (5 * mm, 11 * mm)
        # schmal (zweispaltige Seiten im Kalkulations-PDF, H7): Stangendaten in einer zweiten Zeile unter dem Titel
        schmal = self.breite < 200 * mm
        c.setFont(FETT, 8 if schmal else 9)
        c.setFillColor(BLAU)
        titel = ausgabe.muster_titel(m)
        c.drawString(0, 21.5 * mm, titel)
        gespart = m.get("gespart") or 0
        zeile = (f"{s['profil']}  ·  {rechnen.material_text(s['werkstoff'], s.get('oberflaeche'))}  ·  "
                     f"{_z(lang, 0)} mm  ·  {len(m['teile'])} Teile  ·  Rest {_z(m['rest'], 1)} mm  ·  "
                     f"Ausnutzung {_z(100 * m['ausnutzung'], 1)} %"
                     + (f"  ·  Gehrungen ineinander {_z(gespart, 1)} mm gespart" if gespart > 0 else ""))
        lage, q, zeichen = rechnen.stange_zeichen(s)
        if schmal:
            x, yz = 0, 18 * mm
            platz = self.breite - (8 * mm + c.stringWidth(zeichen, SCHRIFT, 7) if zeichen else 0)
            gr = max(5.5, min(7.5, 7.5 * platz / max(c.stringWidth(zeile, SCHRIFT, 7.5), 1)))
        else:
            x, yz, gr = c.stringWidth(titel, FETT, 9) + 4 * mm, 21.5 * mm, 8.5
        c.setFont(SCHRIFT, gr)
        c.setFillColor(colors.black)
        c.drawString(x, yz, zeile)
        if zeichen:                         # Naht und Drehung einmal je Stange
            x += c.stringWidth(zeile, SCHRIFT, gr) + 4 * mm
            self._symbol(q, lage, x, yz - 0.5 * mm)
            c.setFont(SCHRIFT, gr)
            c.setFillColor(colors.black)
            c.drawString(x + 4.2 * mm, yz, zeichen)

        def rechteck(von, bis, farbe, rand=0.3):
            c.setFillColor(farbe)
            c.setStrokeColor(colors.HexColor(design.Z_GRAU))
            c.setLineWidth(rand)
            c.rect(von * f, y, max(0.5, (bis - von) * f), h, fill=1, stroke=1)
        rechteck(0, lang, colors.HexColor("#F2F2F2"))
        if s["end"]:
            rechteck(0, s["end"], colors.HexColor(design.Z_GRAU))
        if s["greif"]:
            rechteck(lang - s["greif"], lang, colors.HexColor("#FF9999"))
            if s.get("greif_3d"):       # 3D-Bearbeitung am letzten Teil: 3D-Greifmaß statt Greiferrest
                c.setFillColor(colors.HexColor(design.Z_SCHWARZ))
                c.setFont(FETT, 6)
                c.drawCentredString((lang - s["greif"] / 2) * f, y + h / 2 - 2, "3D")
        vorher = None
        oben = 270 if any(t.get("ansicht") == "von oben" for t in m["teile"]) else 0
        for t in m["teile"]:
            if t.get("kante_a") or t.get("kante_b"):        # schräge Enden: Umriss mit Schnittkanten
                ol, or_, ur, ul = rechnen.umriss(t)
                c.setFillColor(colors.HexColor(self.farben.get(t["pos"], TEILFARBEN[0])))
                c.setStrokeColor(colors.black)
                c.setLineWidth(1.2)
                pfad = c.beginPath()
                pfad.moveTo(ol * f, y + h)
                pfad.lineTo(or_ * f, y + h)
                pfad.lineTo(ur * f, y)
                pfad.lineTo(ul * f, y)
                pfad.close()
                c.drawPath(pfad, fill=1, stroke=1)
            else:
                rechteck(t["von"], t["bis"], colors.HexColor(self.farben.get(t["pos"], TEILFARBEN[0])))
                c.setStrokeColor(colors.black)
                c.setLineWidth(1.2)
                for x in (t["von"], t["bis"]):
                    c.line(x * f, y - 1, x * f, y + h + 1)
            if t.get("material_gespart") and vorher is not None:   # Gehrungen ineinander: Schnittkanten grün
                c.setStrokeColor(self.GRUEN)
                c.setLineWidth(2)
                for u, a, b in ((vorher, 1, 2), (t, 0, 3)):
                    x = rechnen.umriss(u)
                    c.line(x[a] * f, y + h, x[b] * f, y)
            strich = rechnen.naht_strich(t, oben)
            if strich:                      # Schweißnaht als roter Strich über die Länge des Teils
                ol, or_, ur, ul = rechnen.umriss(t)
                links, rechts = max(ol, ul) * f + 0.8 * mm, min(or_, ur) * f - 0.8 * mm
                if rechts > links:
                    hy = y + h / 2 + strich[0] * (h / 2 - 0.8 * mm)
                    c.setStrokeColor(colors.HexColor(design.Z_ROT))
                    c.setLineWidth(1.4)
                    c.setDash(*(() if strich[1] else ((3, 2),)))
                    c.line(links, hy, rechts, hy)
                    c.setDash()
            breite = (t["bis"] - t["von"]) * f
            c.setFillColor(colors.black)
            pos = "" if t["pos"] is None else _z(t["pos"], 0)
            gross = 6 if schmal else 7          # schmal: kleinere Schrift, damit Pos. und Länge weiter passen
            if breite > (11 if schmal else 16) * mm:
                c.setFont(SCHRIFT, gross)
                c.drawCentredString((t["von"] + t["bis"]) / 2 * f, y + h / 2 + 0.5, f"Pos {pos}")
                c.drawCentredString((t["von"] + t["bis"]) / 2 * f, y + h / 2 - gross, f"{_z(t['laenge'], 1)}")
            elif schmal and breite > 7 * mm:   # schmal: Nummer und Länge ohne „Pos“
                c.setFont(SCHRIFT, 5.5)
                c.drawCentredString((t["von"] + t["bis"]) / 2 * f, y + h / 2 + 0.5, pos)
                c.drawCentredString((t["von"] + t["bis"]) / 2 * f, y + h / 2 - 5.5, f"{_z(t['laenge'], 1)}")
            elif breite > (4 if schmal else 5) * mm and c.stringWidth(pos, SCHRIFT, 6.5) < breite - 0.6 * mm:
                c.setFont(SCHRIFT, 6.5)
                c.drawCentredString((t["von"] + t["bis"]) / 2 * f, y + h / 2 - 2, pos)
            vorher = t
        c.setFont(SCHRIFT, 6.5)
        c.setFillColor(colors.HexColor(design.Z_GRAU_DUNKEL))
        c.drawString(0, y - 3 * mm, "0")
        c.drawRightString(self.breite, y - 3 * mm, f"{_z(lang, 0)} mm")


class StangenAbwicklung(Flowable):
    """Abwicklung der ganzen Stange unter ihrem Balken (Lantek-Idee L4, F4a; Daten aus stangen_abwicklung.stange):
    Mantel als Band (Umfang quer, gestreckt), Teile in Positionsfarbe mit Schnittkanten, Konturen rot, Gravur grün,
    Schweißnaht der Stange rot strichpunktiert (SN), Flächennamen links neben dem Band."""
    BAND, LINKS = 20 * mm, 0      # bündig mit dem Balken darüber; Flächennamen links im Seitenrand

    def __init__(self, d, farben):
        super().__init__()
        self.d, self.farben = d, farben

    def wrap(self, breite, hoehe):
        self.breite = breite
        return breite, self.BAND + 9 * mm

    def draw(self):
        c, d = self.canv, self.d
        breite = self.breite - self.LINKS
        fx, fy = breite / (d["laenge"] or 1), self.BAND / (d["umfang"] or 1)
        y0 = 4 * mm + self.BAND          # oberer Rand des Bands (s = 0 oben)

        def pkt(x, s_):
            return self.LINKS + x * fx, y0 - s_ * fy

        def flaeche(punkte, fuellen, rand, breite_=0.4, dash=None):
            pfad = c.beginPath()
            pfad.moveTo(*pkt(*punkte[0]))
            for q in punkte[1:]:
                pfad.lineTo(*pkt(*q))
            pfad.close()
            c.setLineWidth(breite_)
            c.setStrokeColor(rand)
            c.setDash(*(dash or ()))
            if fuellen is not None:
                c.setFillColor(fuellen)
            c.drawPath(pfad, fill=1 if fuellen is not None else 0, stroke=1)
            c.setDash()
        c.setFont(SCHRIFT, 6.5)
        c.setFillColor(GRAU)
        c.drawString(self.LINKS, y0 + 1.5 * mm, f"Abwicklung Stange (Ende A links, Umfang {_z(d['umfang'], 1)} mm, quer "
                                                 "gestreckt)")
        c.setFillColor(colors.HexColor("#F2F2F2"))
        c.rect(self.LINKS, y0 - self.BAND, breite, self.BAND, fill=1, stroke=0)
        c.setFillColor(colors.HexColor(design.Z_GRAU))
        c.rect(self.LINKS, y0 - self.BAND, d["end"] * fx, self.BAND, fill=1, stroke=0)
        c.setFillColor(colors.HexColor("#FF9999"))
        c.rect(self.LINKS + (d["laenge"] - d["greif"]) * fx, y0 - self.BAND, d["greif"] * fx, self.BAND, fill=1, stroke=0)
        for t in d["teile"]:
            flaeche(t["umriss"], colors.HexColor(self.farben.get(t["pos"], TEILFARBEN[0])), colors.black, 0.8)
        c.saveState()
        weg = c.beginPath()
        weg.rect(self.LINKS, y0 - self.BAND, breite, self.BAND)
        c.clipPath(weg, stroke=0, fill=0)
        for t in d["teile"]:
            for k in t["konturen"]:
                farbe = GRUEN if k["gravur"] else colors.HexColor("#C00000")
                for stueck in stangen_abwicklung.kontur_teile(k["punkte"], d["umfang"]):
                    xs = [pkt(*q) for q in stueck]
                    if max(x for x, _ in xs) - min(x for x, _ in xs) < 0.8 and \
                            max(y for _, y in xs) - min(y for _, y in xs) < 0.8:
                        c.setFillColor(farbe)
                        c.circle(sum(x for x, _ in xs) / len(xs), sum(y for _, y in xs) / len(xs), 0.4, fill=1, stroke=0)
                    else:
                        flaeche(stueck, None, farbe, 0.5, (1, 1) if k["verteilt"] else None)
        c.restoreState()
        c.setLineWidth(0.3)
        c.setStrokeColor(colors.HexColor(design.Z_GRAU))
        c.setFont(SCHRIFT, 5.5)
        for i, (name, s0, s1) in enumerate(d["streifen"]):
            if i:
                c.setDash(2, 1.5)
                c.line(*pkt(0, s0), *pkt(d["laenge"], s0))
                c.setDash()
            c.setFillColor(GRAU)
            c.drawRightString(self.LINKS - 1 * mm, y0 - (s0 + s1) / 2 * fy - 2, name)
        if d["naht"] is not None:
            c.setStrokeColor(colors.HexColor(design.Z_ROT))
            c.setLineWidth(0.9)
            c.setDash([4, 1.5, 1, 1.5])
            c.line(*pkt(0, d["naht"]), *pkt(d["laenge"], d["naht"]))
            c.setDash()
            c.setFillColor(colors.HexColor(design.Z_ROT))
            c.drawString(self.LINKS + 1 * mm, y0 - d["naht"] * fy + 1, "SN")
        c.setStrokeColor(colors.HexColor(design.Z_GRAU))
        c.setLineWidth(0.4)
        c.rect(self.LINKS, y0 - self.BAND, breite, self.BAND, fill=0, stroke=1)
        if d["fehlt"]:
            c.setFillColor(ROT)
            c.setFont(SCHRIFT, 6.5)
            c.drawString(self.LINKS, 1 * mm, "Ohne Daten (nicht gezeichnet): Pos. " + ", ".join(str(x) for x in d["fehlt"]))


def _stangenbild(kopf, einst, muster, warnung=None, abwicklung=False, zweispaltig=False):
    """Seite(n) 'Stangenbild' (A4 quer, 273 mm breit) für Werkstattpapiere und Kalkulation: Kopf, Legende und je
    Stangenmuster ein maßstäblicher Balken (StangenBalken); Farbe je Position über alle Stangen gleich. abwicklung:
    unter jedem Balken die Abwicklung der Stange (Werkstattpapiere, F4a)."""
    farben, n = {}, 0
    for m in muster:
        for t in m["teile"]:
            if t["pos"] not in farben:
                farben[t["pos"]] = TEILFARBEN[n % len(TEILFARBEN)]
                n += 1
    inhalt = _dok_kopf("Stangenbild – Verschachtelung je Stange", kopf, einst, 273 * mm, warnung=warnung)
    inhalt += [_p("Grau = Endbeschnitt, farbig = Teil (Pos., Länge in mm; Farbe je Position), hellgrau = Rest / "
                  "Verschnitt, rot = Greiferrest. Dicke schwarze Linie = Schnitt. Maßstäblich je Stange. "
                  "Schräge Linie = Gehrung (Ansicht von der Seite, 0° oben; bei Gehrungen über die Seitenflächen "
                  "von oben). Roter Strich = Schweißnaht (gestrichelt: hinten liegend); hinter den Stangendaten der "
                  "Querschnitt von Ende A mit rotem Punkt an der Naht und die Zahl gedrehter Teile (Lage je Teil im "
                  "Schnittplan). Grüne Linien = Gehrungen ineinandergelegt; das gesparte Material steht einmal je "
                  "Stange in der Titelzeile und ist in Rest und Ausnutzung schon enthalten."
                  + (" Darunter die Abwicklung der Stange: Mantel abgewickelt (oben, vorne, unten, hinten von Ende A "
                     "gesehen), Teile mit Schnittkanten, Konturen rot, Gravur grün, rot strichpunktiert = Schweißnaht "
                     "(SN)." if abwicklung else ""),
                  ParagraphStyle("le", parent=S_KLEIN, textColor=GRAU)), Spacer(1, 3 * mm)]
    if not abwicklung:
        # Kalkulation (H7): ab der zweiten Seite zwei Stangen nebeneinander (Vorlage 'zwei'), wenn es mehr als eine
        # Seite wird; die erste Seite mit Kopf und Legende bleibt einspaltig
        mehr = [NextPageTemplate("zwei")] if zweispaltig and len(muster) > ZWEI_STANGEN_AB else []
        return inhalt + mehr + [StangenBalken(m, farben) for m in muster] + (
            [NextPageTemplate("hoch")] if mehr else [])
    for m in muster:
        teile = [StangenBalken(m, farben)]
        if m.get("abwicklung"):
            teile.append(StangenAbwicklung(m["abwicklung"], farben))
        inhalt.append(KeepTogether(teile + [Spacer(1, 2 * mm)]))
    return inhalt


def _fuss(einst, text):
    firma = (einst or {}).get("briefkopf_1") or ""
    return "   |   ".join(t for t in (firma, text) if t)


class MontageSkizze(Flowable):
    """Explosionsskizze einer Montagefolge (A7): je Körper die Achse von Ende A bis Ende E in Isometrie, mit dem
    Versatz der Explosion, gesteckte Teile blau mit der Nummer ihres Schritts, die übrigen grau."""

    def __init__(self, enden, versatz, nummer, breite=186 * mm, hoehe=85 * mm):
        super().__init__()
        self.enden, self.versatz, self.nummer, self.b, self.h = enden, versatz, nummer, breite, hoehe

    def wrap(self, breite, hoehe):
        return self.b, self.h

    @staticmethod
    def _iso(p):
        x, y, z = p
        return (x - y) * 0.8660254, (x + y) * 0.5 + z

    def draw(self):
        striche = []
        for k, (a, e) in self.enden.items():
            v = self.versatz.get(k) or (0.0, 0.0, 0.0)
            striche.append((k, self._iso([a[i] + v[i] for i in range(3)]), self._iso([e[i] + v[i] for i in range(3)])))
        if not striche:
            return
        xs = [p[0] for _, a, e in striche for p in (a, e)]
        ys = [p[1] for _, a, e in striche for p in (a, e)]
        rand = 6 * mm
        f = min((self.b - 2 * rand) / max(max(xs) - min(xs), 1e-6), (self.h - 2 * rand) / max(max(ys) - min(ys), 1e-6))
        dx = rand + (self.b - 2 * rand - f * (max(xs) - min(xs))) / 2 - f * min(xs)
        dy = rand + (self.h - 2 * rand - f * (max(ys) - min(ys))) / 2 - f * min(ys)
        c = self.canv
        c.setStrokeColor(colors.HexColor("#C0C0C0"))
        c.setLineWidth(0.4)
        c.rect(0, 0, self.b, self.h, fill=0, stroke=1)
        c.setLineCap(1)
        for k, a, e in sorted(striche, key=lambda x: self.nummer.get(x[0]) is not None):
            nr = self.nummer.get(k)
            c.setStrokeColor(BLAU if nr is not None else colors.HexColor("#A0A0A0"))
            c.setLineWidth(3.2 if nr is not None else 2.0)
            c.line(dx + f * a[0], dy + f * a[1], dx + f * e[0], dy + f * e[1])
        for k, a, e in striche:
            nr = self.nummer.get(k)
            if nr is None:
                continue
            mx, my = dx + f * (a[0] + e[0]) / 2, dy + f * (a[1] + e[1]) / 2
            c.setFillColor(colors.white)
            c.setStrokeColor(BLAU)
            c.setLineWidth(0.8)
            c.circle(mx, my, 3.2 * mm, fill=1, stroke=1)
            c.setFillColor(BLAU)
            c.setFont(FETT, 8)
            c.drawCentredString(mx, my - 1.0 * mm, str(nr))


def _montageblaetter(blaetter):
    """Montageblatt je Schweißbaugruppe bzw. Satz mit Steckverbindungen (Plan „Baugruppen automatisch“ A7, 5a): eine
    eigene Seite mit Explosionsskizze, Schritten zum Abhaken (Teil, Arbeitsschritt mit Montagemarke, Richtung)."""
    out = []
    for b in blaetter or ():
        out += [PageBreak(), _p(f"Montageblatt {b['titel']}", S_H2)]
        if not b["ok"]:
            out.append(_p("ACHTUNG: so nicht vollständig steckbar – " + ", ".join(b["offen"]) + " müsste in "
                          "verschiedene Richtungen geschoben werden.", ParagraphStyle("mw", parent=S_FETT,
                                                                                      textColor=colors.HexColor(design.Z_ROT_DUNKEL))))
        out += [Spacer(1, 2 * mm), MontageSkizze(b["enden"], b["versatz"], b["nummer"]), Spacer(1, 3 * mm)]
        daten = [_kopfzeile(["Schritt", "Teil", "Arbeitsschritt", "Richtung", "erl."])]
        for t in b["schritte"]:
            daten.append([_p(str(t["nr"]), S_FETT), _p(t["teil"], S_KLEIN), _p(t["text"], S_KLEIN),
                          _p(t["richtung"], S_KLEIN), Kaestchen()])
        tab = _tabelle(daten, [w * mm for w in (14, 58, 84, 18, 12)], wiederholen=True)
        tab.setStyle(TableStyle([("ALIGN", (0, 0), (0, -1), "CENTER"), ("ALIGN", (4, 0), (4, -1), "CENTER")]))
        out += [tab, Spacer(1, 2 * mm), _p("Richtung = Steckrichtung des Teils in Achsen der STEP-Datei. Teile mit "
                                           "gleicher Montagemarke gehören zusammen; graue Teile in der Skizze sind "
                                           "nicht gesteckt (heften bzw. schweißen nach Schweißplan).",
                                           ParagraphStyle("mh", parent=S_KLEIN, textColor=GRAU))]
    return out


def _schweissplan(plan):
    """Schweißplan je Baugruppe für die Werkstatt (Verbesserung P2): Struktur, Einzelteile, Nahtgruppen, Arbeitsgänge
    und Vorrichtungen zum Abhaken, Vorgabezeit; ohne Preise. Jede Baugruppe auf einer neuen Seite."""
    out = []
    klein_grau = ParagraphStyle("sg", parent=S_KLEIN, textColor=GRAU)
    for b in plan:
        stamm = b.get("stamm") or {}
        angaben = " · ".join(t for t in (
            f"Zeichnung {stamm['zeichnung']}" + (f" Rev. {stamm['revision']}" if stamm.get("revision") else "")
            if stamm.get("zeichnung") else "", stamm.get("werkstoff") or "", stamm.get("oberflaeche") or "") if t)
        out += [PageBreak(), _p(f"Schweißplan Pos. {_z(b['pos'], 0)} {b['name']} – {_z(b['anzahl'], 0)} Stück", S_H2)]
        if angaben:
            out.append(_p(angaben, klein_grau))
        out += [Spacer(1, 2 * mm), _kacheln([
            ("Vorgabezeit je Baugruppe", f"{_z(b['vorgabe_min'], 1)} min"),
            ("davon Schweißen", f"{_z(b['schweiss_min'], 1)} min"), ("Naht je Baugruppe", f"{_z(b['naht_m'], 2)} m"),
            ("Vorgabe gesamt", f"{_z((b['vorgabe_min'] or 0) * (b['anzahl'] or 0) / 60, 2)} h")], 186 * mm),
            Spacer(1, 3 * mm)]
        if b["struktur"]:
            daten = [_kopfzeile(["Unterbaugruppe", "Menge", "gehört zu", "Stück je Baugruppe"])]
            for k in b["struktur"]:
                daten.append([_p(k["name"], S_FETT), _z(k["menge"], 0), _p(k["unter"], S_KLEIN), _z(k["je_bg"], 0)])
            out += [_p("Struktur", S_FETT), _tabelle(daten, [70 * mm, 25 * mm, 61 * mm, 30 * mm], rechts=(1, 3)),
                    Spacer(1, 3 * mm)]
        daten = [_kopfzeile(["Pos.", "Artikelnummer", "Bezeichnung", "Unterbaugruppe", "je Unter-BG", "je BG",
                             "Stück", "bereit"])]
        for t in b["teile"]:
            daten.append([_p(_z(t["pos"], 0), S_FETT), _p(t["artikel"], S_KLEIN), _p(t["bezeichnung"], S_KLEIN),
                          _p(t["knoten"], S_KLEIN), _z(t["je_knoten"], 0), _z(t["je_bg"], 0), _z(t["stueck"], 0),
                          Kaestchen()])
        tab = _tabelle(daten, [w * mm for w in (12, 30, 50, 36, 16, 14, 14, 14)], rechts=(4, 5, 6))
        tab.setStyle(TableStyle([("ALIGN", (7, 0), (7, -1), "CENTER")]))
        out += [_p("Einzelteile", S_FETT), tab, Spacer(1, 3 * mm)]
        if b["naehte"]:
            daten = [_kopfzeile(["Nr.", "Unterbaugruppe", "Verfahren", "Nahtart", "a-Maß / Dicke [mm]",
                                 "Länge [mm]", "Anzahl", "Lage", "Heftp.", "Zeit je BG [min]", "erl."])]
            for n in b["naehte"]:
                daten.append([_p(str(n["nr"] or ""), S_FETT), _p(n["knoten"], S_KLEIN), _p(n["verfahren"] or "", S_KLEIN),
                              _p((n["nahtart"] or "") + (" beidseitig" if n["beidseitig"] else "")
                                 + (f" Stichnaht {_z(n['geschweisst'], 0)} %" if n.get("geschweisst") else ""), S_KLEIN),
                              _z(n["mass"], 1) if n["mass"] is not None else "fehlt", _z(n["laenge"], 0),
                              _z(n["anzahl"], 0), _p(n["lage"] or "", S_KLEIN), _z(n["heftpunkte"], 0)
                              if n["heftpunkte"] else "", _z(n["zeit_min"], 1), Kaestchen()])
            tab = _tabelle(daten, [w * mm for w in (10, 28, 18, 26, 17, 17, 13, 13, 12, 20, 12)],
                           rechts=(4, 5, 6, 8, 9))
            tab.setStyle(TableStyle([("ALIGN", (10, 0), (10, -1), "CENTER")]))
            out += [_p("Nahtgruppen", S_FETT), tab, Spacer(1, 3 * mm)]
        if b["arbeitsgaenge"]:
            daten = [_kopfzeile(["Nr.", "Arbeitsgang", "Unterbaugruppe", "Menge", "Rüsten [min]", "Zeit je BG [min]",
                                 "Art", "erl."])]
            for i, a in enumerate(b["arbeitsgaenge"], 1):
                art = "Fremdleistung" if a["fremd"] else "Vorrichtung" if a["vorrichtung"] else ""
                if a["vorrichtung"] and a.get("umlage"):
                    art += f" ({a['umlage']})"
                daten.append([_z(i, 0), _p(a["name"], S_FETT), _p(a["knoten"], S_KLEIN),
                              _z(a["menge"], 2) if a["menge"] else "", _z(a["ruest_min"], 0) if a["ruest_min"] else "",
                              _z(a["zeit_min"], 1) if a["zeit_min"] else "", _p(art, S_KLEIN), Kaestchen()])
            tab = _tabelle(daten, [w * mm for w in (10, 48, 32, 16, 18, 22, 28, 12)], rechts=(3, 4, 5))
            tab.setStyle(TableStyle([("ALIGN", (7, 0), (7, -1), "CENTER")]))
            out += [_p("Arbeitsgänge und Vorrichtungen (in dieser Reihenfolge)", S_FETT), tab]
        out += [Spacer(1, 2 * mm), _p("Zeiten je Baugruppe (Vorgabe aus der Kalkulation, Rüstzeiten auf die Stückzahl umgelegt); "
                                      "Vorgabe gesamt = Vorgabezeit × Stück.", klein_grau)]
    return out


def _freigabe_block(f):
    """Freigegebener Auftragsstand (fertigung.py): Version, Warnung bei Änderung danach und Positionen mit stabiler
    ID, damit Rückfragen aus der Werkstatt eindeutig einer Angebotsposition zugeordnet werden."""
    if not f or not f.get("text"):
        return []
    out = [Spacer(1, 1 * mm), _p(f["text"], S_KLEIN)]
    if f.get("warnung"):
        out.append(_p(f["warnung"], S_ROT))
    if f.get("positionen"):
        daten = [_kopfzeile(["Pos.", "ID", "Artikelnummer", "Bezeichnung", "Stück"])]
        for p in f["positionen"]:
            daten.append([_p(_z(p["pos"], 0), S_FETT), str(p["id"]), _p(p["artikel"], S_KLEIN),
                          _p(p["bezeichnung"], S_KLEIN), _z(p["stueck"], 0)])
        out += [_p("Positionen des Auftrags", S_H2), _tabelle(daten, [14 * mm, 16 * mm, 50 * mm, 86 * mm, 20 * mm],
                                                               rechts=(4,))]
    return out + [Spacer(1, 3 * mm)]


def _kundenhinweis_block(text):
    """Kundenhinweis (Plan PROfirst G1) als auffälliger Kasten oben auf den Werkstattpapieren."""
    if not text:
        return []
    from xml.sax.saxutils import escape
    t = Table([[_p(f"<b>Kundenhinweis:</b> {escape(str(text))}", ParagraphStyle("kh", parent=S_FETT, fontSize=11,
                                                                                leading=14))]], colWidths=[186 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF4CC")),
                           ("BOX", (0, 0), (-1, -1), 1.5, colors.HexColor("#E07B00")),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return [t, Spacer(1, 4 * mm)]


@leistung.gemessen("PDF: Werkstattpapiere")
def werkstatt_pdf(pfad, kopf, wp, aktuell=True, einst=None):
    """wp = ausgabe.werkstatt(...). Schnittpläne hochkant, danach das Stangenbild quer – eine Datei."""
    nr = kopf.get("nummer") or ""
    doc, leinwand = _dokument(pfad, f"Werkstattpapiere {nr}", _fuss(einst, f"Werkstattpapier {nr}"), auch_quer=True)
    achtung = "ACHTUNG: Schnittplan passt nicht zum aktuellen Angebot (Optimierung veraltet)."
    inhalt = _dok_kopf("Werkstattpapiere – Schnittpläne", kopf, einst, 186 * mm, warnung=None if aktuell else achtung)
    inhalt += _freigabe_block(wp.get("freigabe"))
    inhalt += _kundenhinweis_block(wp.get("kundenhinweis"))
    inhalt.append(_p("Materialliste", S_H2))
    daten = [_kopfzeile(["Profil", "Werkstoff", "Stange [mm]", "Stangen", "Gewicht [kg]"])]
    for m in wp["material"]:
        daten.append([_p(m["profil"], S_FETT), _p(m["werkstoff"]), _z(m["stange"], 0), _z(m["stangen"], 0),
                      _z(m["gewicht"], 1)])
    tab = _tabelle(daten, [55 * mm, 55 * mm, 25 * mm, 25 * mm, 26 * mm], rechts=(2, 3, 4))
    tab.setStyle(TableStyle([("FONT", (3, 1), (3, -1), FETT, 8.5)]))
    inhalt += [tab, Spacer(1, 4 * mm)] + _laser_hinweise(wp.get("hinweise")) + _stege_hinweise(wp.get("stege"))
    if wp.get("zukaufteile"):        # Bleche usw.: werden nicht gelasert, nur bereitgestellt
        daten = [_kopfzeile(["Pos.", "Artikelnummer", "Bezeichnung", "Zukaufteil", "Stück", "bereit"])]
        for z in wp["zukaufteile"]:
            daten.append([_p(_z(z["pos"], 0), S_FETT), _p(z["artikel"], S_KLEIN), _p(z["bezeichnung"], S_KLEIN),
                          _p(z["text"], S_KLEIN), _z(z["stueck"], 0), Kaestchen()])
        tab = _tabelle(daten, [12 * mm, 33 * mm, 45 * mm, 69 * mm, 14 * mm, 13 * mm], rechts=(4,))
        tab.setStyle(TableStyle([("ALIGN", (5, 0), (5, -1), "CENTER")]))
        inhalt += [_p("Zukaufteile (nicht lasern, zum Auftrag bereitstellen)", S_H2), tab, Spacer(1, 4 * mm)]
    breiten = [11 * mm, 12 * mm, 30 * mm, 32 * mm, 18 * mm, 17 * mm, 17 * mm, 16 * mm, 22 * mm, 11 * mm]
    for m in wp["muster"]:
        s = m["stange"]
        daten = [_kopfzeile(["Platz", "Pos.", "Artikelnummer", "Bezeichnung", "Länge [mm]", "Von [mm]", "Bis [mm]",
                             "Lage", "Trennung zum Vorgänger", "erl."])]
        daten[0][7] = _p("Lage", ParagraphStyle("kl", parent=S_KOPF, alignment=1))     # mittig wie die Werte
        for t in m["teile"]:
            daten.append([_z(t["platz"], 0), _p(_z(t["pos"], 0), ParagraphStyle("pz", parent=S_FETT, alignment=1)),
                          _p(t["artikel"], S_KLEIN), _p(t["bezeichnung"], S_KLEIN),
                          _p(_z(t["laenge"], 1), ParagraphStyle("lg", parent=S_FETT, alignment=TA_RIGHT)),
                          _z(t["von"], 1), _z(t["bis"], 1),
                          _p(t["lage"] + (f"<br/><b>{t['naht_text']}</b>" if t.get("naht_text") else ""),
                             ParagraphStyle("la", parent=S_KLEIN, alignment=1)),
                          _p(str(t["trennung"] or "").replace("gemeinsamer Schnitt", "gem. Schnitt"), S_KLEIN),
                          Kaestchen()])
        tab = _tabelle(daten, breiten, rechts=(4, 5, 6), wiederholen=True)
        tab.setStyle(TableStyle([
            ("ALIGN", (0, 0), (1, -1), "CENTER"), ("ALIGN", (7, 0), (7, -1), "CENTER"),
            ("ALIGN", (9, 0), (9, -1), "CENTER"), ("VALIGN", (0, 1), (-1, -1), "MIDDLE")]))
        gross = ParagraphStyle("mt", parent=S_FETT, fontSize=11, leading=13, textColor=BLAU)
        anzahl = "1 Stange" if m["anzahl"] == 1 else f"{m['anzahl']} Stangen gleich"
        titel = Table([[_p(ausgabe.muster_titel(m), gross),
                        _p(f"{s['profil']}  ·  {rechnen.material_text(s['werkstoff'], s.get('oberflaeche'))}  ·  "
                           f"{anzahl}" + (f"  ·  Maschine {m['maschine']}" if m.get("maschine") else ""),
                           ParagraphStyle("mp", parent=S_FETT, fontSize=10, leading=13,
                                                        alignment=TA_RIGHT))]],
                      colWidths=[80 * mm, sum(breiten) - 80 * mm])
        titel.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), FLAECHE), ("LINEBEFORE", (0, 0), (0, 0), 2, BLAU),
                                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                   ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        info = _p(f"Stange {_z(s['stange'], 0)} mm  ·  Endbeschnitt {_z(s['end'], 1)} mm  ·  Greiferrest "
                  f"{_z(s['greif'], 1)} mm  ·  Rest {_z(m['rest'], 1)} mm  ·  Ausnutzung "
                  f"{_z(100 * m['ausnutzung'], 1)} %"
                  + (f"  ·  Gehrungen ineinander {_z(m['gespart'], 1)} mm gespart" if m.get("gespart") else ""),
                  ParagraphStyle("mi", parent=S_KLEIN, textColor=GRAU))
        kopfteil = [titel, Spacer(1, 1 * mm), info, Spacer(1, 1 * mm)]
        if len(m["teile"]) <= 30:
            inhalt.append(KeepTogether(kopfteil + [tab, Spacer(1, 6 * mm)]))
        else:
            inhalt += [CondPageBreak(60 * mm)] + kopfteil + [tab, Spacer(1, 6 * mm)]
    inhalt += _schweissplan(wp.get("schweissplan") or ())
    inhalt += _montageblaetter(wp.get("montage"))
    if wp["muster"]:
        inhalt += [NextPageTemplate("quer"), PageBreak()]
        inhalt += _stangenbild(kopf, einst, wp["muster"], None if aktuell else achtung.replace("Schnittplan", "Stangenbild"),
                               abwicklung=True)
    else:
        inhalt.append(_p("Der Schnittplan ist leer. Bitte zuerst optimieren.", S_FETT))
    if wp.get("palettenscheine"):       # beauftragtes Angebot: Palettenbegleitscheine hinten (je Palette eine Seite)
        inhalt += [NextPageTemplate("quer"), PageBreak()] + palettenschein_inhalt(wp["palettenscheine"], einst)
    doc.build(inhalt, canvasmaker=leinwand)


# ------------------------------------------------------------------ Kalkulation
# Spalten der Tabellen: (Kopf, Schlüssel, Nachkommastellen (None = Text), Breite [mm], immer zeigen). Spalten, die in
# keiner Zeile einen Wert haben (alles 0 bzw. leer), blendet das PDF aus; die übrigen werden auf die volle Breite
# verteilt (Patrick 22.10.2026: Kalkulation übersichtlicher). Beträge und Zeiten je Teil, außer 'Position'.
KALK = [("Pos.", "pos", 0, 9, True), ("Artikelnummer", "artikel", None, 22, True),
        ("Bezeichnung", "bezeichnung", None, 24, False), ("Stück", "stueck", 0, 10, True),
        ("Material [€]", "material_teil", 3, 16, True), ("Schrott [€]", "schrott_teil", 3, 13, False),
        ("Lager- zins [€]", "lagerzins_teil", 3, 13, False), ("Laser netto [s]", "laser_netto", 1, 15, True),
        ("Gewinde [s]", "gewindezeit", 1, 14, False), ("Laser [€]", "laser_schneiden_teil", 3, 14, True),
        ("Schneid- gas [€]", "schneidgas_teil", 3, 13, False),
        ("Gewinde [€]", "gewinde_teil", 3, 14, False), ("Zusatz [€]", "zusatz_teil", 3, 14, False),
        ("Schwei- ßen BG [€]", "bg_eigen_teil", 3, 14, False), ("Fremd- leist. BG [€]", "bg_fremd_teil", 3, 14, False),
        ("Aus- schuss [€]", "ausschuss_teil", 3, 13, False),
        ("Arbeits- schritte [€]", "arbeit_teil", 3, 14, False), ("Handling [€]", "handling_teil", 3, 13, False),
        ("Rüsten Masch. [€]", "ruesten_maschine_teil", 3, 14, False),
        ("Rüsten Abm. [€]", "ruesten_abm_teil", 3, 14, False),
        ("Stangen- wechsel [€]", "stangenwechsel_teil", 3, 14, False),
        ("Zuschlag Mat. [€]", "zuschlag_material_teil", 3, 14, False),
        ("Zuschlag Fert. [€]", "zuschlag_fertigung_teil", 3, 14, False),
        ("Zuschlag Fremdl. [€]", "zuschlag_fremdleistung_teil", 3, 14, False),
        ("Herstellkosten [€]", "herstell_teil", 3, 17, True),
        ("Programm. [€]", "programmierung_anteil", 3, 14, False),
        ("Pauschale Abm. [€]", "pauschale_abm_teil", 3, 14, False),
        ("Aufschlag [€]", "angebotsaufschlag_teil", 3, 14, False),
        ("Zukauf Einstand [€]", "zukauf_einstand_teil", 3, 14, False),
        ("Zukauf Aufschlag [€]", "zukauf_aufschlag_teil", 3, 14, False),
        ("Gewinn [€]", "gewinn_teil", 3, 14, False), ("Fracht [€]", "fracht_teil", 3, 13, False),
        ("Skonto [€]", "skonto_teil", 3, 13, False), ("Mindest- preis [€]", "mindestpreis_teil", 3, 14, False),
        ("Preis je Teil [€]", "preis_teil", 3, 17, True), ("Preis Position [€]", "preis_position", 2, 18, True),
        ("Herstellkosten Position [€]", "herstell_position", 2, 19, True), ("Hinweis", "hinweis", None, 30, False)]
# Kalkulations-PDF 30.10.2026: die Positionstabelle in zwei Tabellen (passt sonst nicht mehr in die Breite):
# Kosten je Teil bis zu den Herstellkosten, danach der Preisaufbau bis zum Preis
_PREIS_AB = [s[1] for s in KALK].index("programmierung_anteil")
_KOPF = [s for s in KALK if s[1] in ("pos", "artikel", "bezeichnung", "stueck")]
KALK_KOSTEN = [s for s in KALK[:_PREIS_AB] if s[1] != "bezeichnung"]
KALK_PREIS = _KOPF + [("Herstellkosten [€]", "herstell_teil", 3, 17, True)] + KALK[_PREIS_AB:]
SCHNEID = [("Pos.", "pos", 0, 9, True), ("Artikelnummer", "artikel", None, 22, True),
           ("Schneiddaten", "schneiddaten", None, 30, False),
           ("groß + Rest [mm]", "mm_gross", 1, 15, True), ("Vorschub groß [mm/min]", "vorschub_gross", 0, 15, True),
           ("Zeit groß [s]", "zeit_gross", 1, 12, True),
           ("Kontur mittel [mm]", "mm_mittel", 1, 14, False), ("Vorschub mittel [mm/min]", "vorschub_mittel", 0, 15, False),
           ("Zeit mittel [s]", "zeit_mittel", 1, 12, False),
           ("Kontur klein [mm]", "mm_klein", 1, 14, False), ("Vorschub klein [mm/min]", "vorschub_klein", 0, 15, False),
           ("Zeit klein [s]", "zeit_klein", 1, 12, False),
           ("Gravur [mm]", "mm_gravur", 1, 12, False), ("Zeit Gravur [s]", "zeit_gravur", 1, 12, False),
           ("davon Anbauteile [s]", "zeit_gravur_anbau", 1, 12, False),
           ("Einstiche", "einstiche_teil", 0, 13, True), ("Zeit Einstiche [s]", "zeit_einstiche", 1, 13, True),
           ("Mehrzeit 3D [s]", "zeit_d3", 1, 13, False), ("Ecken [s]", "zeit_ecken", 1, 12, False), ("Anfahren [s]", "zeit_anfahren", 1, 13, False),
           ("Wanddicke [s]", "zeit_doppel", 1, 14, False), ("Nebenzeit [s]", "zeit_neben", 1, 13, False),
           ("Drehen [s]", "zeit_drehen", 1, 12, False), ("Messen [s]", "zeit_messen", 1, 12, False),
           ("Anfahrweg [s]", "zeit_anfahrweg", 1, 13, False), ("Abfall zerteilen [s]", "zeit_abfall", 1, 14, False),
           ("Entnahme [s]", "zeit_entnahme", 1, 12, False),
           ("Laser brutto [s]", "laser_brutto", 1, 14, True),
           ("Einsparung [s]", "einsparung", 1, 14, False), ("Laser netto [s]", "laser_netto", 1, 14, True)]
# Zeitbild in 7 Zeitarten (Plan X2): dieselbe Maschinenzeit neu gegliedert, je Teil
ZEITBILD = [("Pos.", "pos", 0, 9, True), ("Artikelnummer", "artikel", None, 22, True), ("Stück", "stueck", 0, 11, True),
            ("1 Laser- bearbeitung [s]", "zb_laser", 1, 17, True), ("2 Einstich [s]", "zb_einstich", 1, 14, True),
            ("3 Positio- nieren [s]", "zb_positionieren", 1, 15, True), ("4 Bewegung [s]", "zb_bewegung", 1, 15, False),
            ("5 Nebenzeit [s]", "zb_neben", 1, 15, True), ("6 Rüsten [s]", "zb_ruesten", 1, 14, True),
            ("7 Maschinen- belegung [s]", "zb_belegung", 1, 18, True),
            ("Belegung Position [min]", "zb_position_min", 1, 18, True)]
S_KOPF7 = ParagraphStyle("kopf7", parent=S_KOPF, fontSize=7, leading=8.5)


def spalten_waehlen(spalten, zeilen, breite, fett=(), groesse=None):
    """Spalten mit Wert in mindestens einer Zeile (bzw. 'immer zeigen'), Breiten auf breite [pt] verteilt; jede Spalte
    mindestens so breit wie das längste Wort ihres Kopfs, damit kein Wort getrennt wird. Mit groesse (Schrift der
    Werte) auch so breit wie die längste Zahl, damit keine Zahl umbricht (Kalkulations-PDF 30.10.2026).
    [(Spalte, Breite)]."""
    def hat_wert(s):
        for z in zeilen:
            w = z.get(s[1])
            if s[2] is None and w not in (None, ""):
                return True
            if s[2] is not None and isinstance(w, (int, float)) and round(w, s[2]) != 0:
                return True
        return False
    gewaehlt = [s for s in spalten if s[4] or hat_wert(s)]
    rl = rl_canvas.Canvas(io.BytesIO())
    minimum = [max(rl.stringWidth(w, FETT, 7) for w in s[0].split()) + 7 for s in gewaehlt]
    if groesse:
        minimum = [max(m, max((rl.stringWidth(_z(z.get(s[1]), s[2]), FETT if s[1] in fett else SCHRIFT, groesse) + 7
                               for z in zeilen), default=0)) if s[2] is not None else m
                   for s, m in zip(gewaehlt, minimum)]
    w = [max(s[3] * mm, m) for s, m in zip(gewaehlt, minimum)]
    f = breite / sum(w)
    if f < 1:           # zu breit: nur über das Minimum hinaus kürzen
        frei = sum(x - m for x, m in zip(w, minimum))
        zuviel = sum(w) - breite
        w = [x - (x - m) * min(1, zuviel / frei) if frei else x for x, m in zip(w, minimum)]
    else:
        w = [x * f for x in w]
    return list(zip(gewaehlt, w))


def _spalten_tabelle(spalten, zeilen, breite, fett=()):
    """Tabelle der belegten Spalten; viele Spalten: Werte kleiner (bis 6,5 pt), damit keine Zahl umbricht."""
    for groesse in (8.5, 7.5, 7, 6.5):
        sp = spalten_waehlen(spalten, zeilen, breite, fett, groesse)
        if sum(b for _, b in sp) <= breite + 0.5:
            break
    klein = ParagraphStyle(f"sk{groesse}", parent=S_KLEIN, fontSize=min(8, groesse), leading=min(8, groesse) + 1.5)
    daten = [[_p(s[0], S_KOPF7) for s, _ in sp]]
    for z in zeilen:
        daten.append([_p(z.get(s[1]), klein) if s[2] is None else _z(z.get(s[1]), s[2]) for s, _ in sp])
    tab = _tabelle(daten, [b for _, b in sp], rechts=[i for i, (s, _) in enumerate(sp) if s[2] is not None],
                   groesse=groesse)
    spalten_fett = [i for i, (s, _) in enumerate(sp) if s[1] in fett]
    tab.setStyle(TableStyle([("FONT", (c, 1), (c, -1), FETT, groesse) for c in spalten_fett]))
    return tab


class QuerschnittBild(Flowable):
    """Profilquerschnitt (querschnitt.kontur) in einer Box groesse × groesse, Wand hellblau gefüllt."""

    def __init__(self, profil, groesse=9 * mm):
        super().__init__()
        self.q, self.groesse = querschnitt.kontur(profil), groesse

    def wrap(self, breite, hoehe):
        return self.groesse, self.groesse

    def draw(self):
        if not self.q:
            return
        c, g = self.canv, self.groesse
        f, dx, dy = querschnitt.einpassen(self.q, g, g, rand=0.5 * mm)
        c.setStrokeColor(BLAU)
        c.setLineWidth(0.5)
        if self.q["flaechen"]:
            pfad = c.beginPath()
            for poly in self.q["flaechen"]:
                pfad.moveTo(dx + poly[0][0] * f, dy + poly[0][1] * f)
                for x, y in poly[1:]:
                    pfad.lineTo(dx + x * f, dy + y * f)
                pfad.close()
            c.setFillColor(colors.HexColor("#BDD7EE"))
            c.drawPath(pfad, fill=1, stroke=1, fillMode=0)       # 0 = Gerade-Ungerade (Rohrwand)
        for zug in self.q["linien"]:
            pfad = c.beginPath()
            pfad.moveTo(dx + zug[0][0] * f, dy + zug[0][1] * f)
            for x, y in zug[1:]:
                pfad.lineTo(dx + x * f, dy + y * f)
            c.drawPath(pfad, fill=0, stroke=1)


class AnteilBalken(Flowable):
    """Waagerechter Balken für den Anteil einer Kostenart am Verkaufspreis (0 … 1)."""

    def __init__(self, anteil, breite=28 * mm, farbe=BLAU):
        super().__init__()
        self.anteil, self.breite, self.farbe = max(0.0, min(1.0, anteil or 0)), breite, farbe

    def wrap(self, breite, hoehe):
        return self.breite, 3 * mm

    def draw(self):
        c = self.canv
        c.setFillColor(ZEBRA)
        c.rect(0, 0.4 * mm, self.breite, 2.4 * mm, fill=1, stroke=0)
        if self.anteil > 0:
            c.setFillColor(self.farbe)
            c.rect(0, 0.4 * mm, max(0.4, self.breite * self.anteil), 2.4 * mm, fill=1, stroke=0)


def _material_tabelle(material, profile, ek=True):
    """Materialeinsatz je Abmessung (rechnen.material_abmessungen) mit Querschnitt; Meterpreis von Hand fett."""
    kopf = ["", "Abmessung", "Werkstoff · Oberfläche", "Lieferlänge", "Pos.", "Stangen", "Meter", "Gewicht [kg]",
            "Ausnutzung", "Meterpreis [€/m]", "Material [€]"]
    daten, fett, erp = [_kopfzeile(kopf)], [], []
    rechts = (5, 6, 7, 8, 9, 10)
    for g in material:
        plan = g["stangen"] > 0
        if len(g["laengen"]) > 1:
            laenge = " + ".join(f"{n} × {_z(l, 0)}" for l, n in sorted(g["laengen"].items())) + " mm"
        else:
            laenge = f"{_z(next(iter(g['laengen']), g['stange']), 0)} mm"
        preis = "Kundenmaterial" if g["kunde"] else _z(g["wirksam"]) if g["wirksam"] is not None else "–"
        if not ek and not g["kunde"]:       # ohne Recht „Einkaufspreise anzeigen“ (M2.1 E)
            preis = "–"
        elif g["manuell"] is not None and not g["kunde"]:
            fett.append(len(daten))
            preis += " *"
        elif g.get("erp") and not g["kunde"]:
            preis += " ⓔ"
            erp.append(f"ⓔ {g['profil']}: {g['erp']['bemerkung']}")
        daten.append([QuerschnittBild(profile.get(g["profil"])), _p(g["profil"], S_FETT),
                      _p(rechnen.material_text(g["werkstoff"], g["oberflaeche"]), S_KLEIN), _p(laenge, S_KLEIN),
                      _p(", ".join(_z(p, 0) for p in g["positionen"] if p is not None), S_KLEIN),
                      _z(g["stangen"], 0) if plan else "–", _z(g["meter"], 1) if plan else "–",
                      _z(g["kg"], 1) if plan else "–",
                      f"{_z(100 * g['ausnutzung'], 1)} %" if g["ausnutzung"] is not None else "–", preis,
                      _z(g["kosten"]) if plan else "–"])
    summe = sum(g["kosten"] for g in material)
    daten.append(["", _p("Summe", S_FETT), "", "", "", _z(sum(g["stangen"] for g in material), 0),
                  _z(sum(g["meter"] for g in material), 1), _z(sum(g["kg"] for g in material), 1), "", "", _z(summe)])
    tab = _tabelle(daten, [w * mm for w in (12, 32, 42, 31, 30, 16, 18, 22, 20, 26, 22)], rechts=rechts,
                   fett_zeilen=[len(daten) - 1])
    tab.setStyle(TableStyle([("VALIGN", (0, 1), (-1, -1), "MIDDLE")]
                            + [("FONT", (9, r), (9, r), FETT, 8.5) for r in fett]))
    return tab, bool(fett), erp


def _baugruppen_abschnitt(zeilen, breite):
    """Je Schweißbaugruppe (Verbesserung P3): Nahtgruppen und Arbeitsgänge mit Stück je Baugruppe, Zeit, Kosten,
    Einmalbetrag und Herkunft der Zeit (Kennwert, Richtwert, von Hand; offene Vorschläge der Vorkalkulation
    mit '(Vorschlag)'). Leer ohne Baugruppe."""
    out = []
    for z in zeilen:
        if not z or not z.get("baugruppe"):
            continue
        daten = [_kopfzeile(["Art", "Name", "Unterbaugruppe", "Stück je BG", "Zeit je BG [min]", "Kosten je BG [€]",
                             "einmalig [€]", "Herkunft"])]
        for x in z.get("bg_zeilen") or ():
            w = x.get("werte") or {}
            herkunft = ("fehlt: " + w["fehlt"] if w.get("fehlt") else "von Hand" if w.get("hand")
                        else "Richtwert" if w.get("richtwert") else "Fremdleistung" if x.get("fremd")
                        else "Kennwert" if x["art"] == "Naht" else "")
            if x.get("vorschlag"):
                herkunft = (herkunft + " " if herkunft else "") + "(Vorschlag)"
            daten.append([_p(x["art"], S_KLEIN), _p(x["name"], S_KLEIN), _p(x.get("knoten") or "Baugruppe", S_KLEIN),
                          _z(x.get("faktor"), 0), _z(x.get("zeit_min"), 1), _z(x.get("kosten")),
                          _z(x.get("einmal")) if x.get("einmal") else "", _p(herkunft, S_KLEIN)])
        naht = ", ".join(f"{v} {_z(m, 2)} m" for v, m in sorted((z.get("bg_naht_m") or {}).items())) or "keine"
        titel = f"Schweißbaugruppe Pos. {_z(z.get('pos'), 0)} {z.get('artikel') or ''}".strip()
        tab = _tabelle(daten, [w * mm for w in (22, 62, 40, 20, 26, 26, 24, 53)], rechts=(3, 4, 5, 6))
        out += [Spacer(1, 5 * mm), CondPageBreak(40 * mm), _p(titel, S_H2), tab, Spacer(1, 1.5 * mm),
                _p(f"Je Baugruppe: Schweißzeit {_z(z.get('bg_schweiss_min'), 1)} min, Zeit gesamt "
                   f"{_z(z.get('bg_zeit_min'), 1)} min, Naht {naht}; Fertigung {_z(z.get('bg_eigen_teil'))} €, "
                   f"Fremdleistung {_z(z.get('bg_fremd_teil'))} €, davon Einmalkosten umgelegt "
                   f"{_z(z.get('bg_einmal_teil'))} €. Einmalig = Betrag je Auftrag vor der Umlage."
                   + _bg_zeit_satz(z.get("bg_zeiten")),
                   ParagraphStyle("bgh", parent=S_KLEIN, textColor=GRAU))]
    return out


def _bg_zeit_satz(zt):
    """Satz zu Rüst- und Stückzeit einer Schweißbaugruppe, mit Zeit von Hand und Komplexität (12.11.2026)."""
    if not zt:
        return ""
    t = (f" Stückzeit {_z(zt['stueck_min'], 1)} min je Baugruppe, Rüstzeit {_z(zt['ruest_min'], 1)} min je Auftrag, "
         f"gesamt {_z(zt['gesamt_min'], 1)} min bei {_z(zt['anzahl'], 0)} Stk.")
    if zt.get("hand"):
        t += (f" Zeit von Hand (automatisch: Stück {_z(zt['auto_komplex_min'], 1)} min, Rüsten "
              f"{_z(zt['auto_ruest_min'], 1)} min)" + (f", Notiz: {zt['grund']}" if zt.get("grund") else "") + ".")
    if abs((zt.get("komplex") or 1) - 1) > 1e-9:
        t += f" Komplexitätsfaktor {_z(zt['komplex'], 2)}" + (
            f" ({', '.join(zt['komplex_gruende'])})" if zt.get("komplex_gruende") else "") + "."
    return t


def _laser_hinweise(hinweise):
    """Abschnitt 'Hinweise zum Werkstoff' (rechnen.laser_hinweise), leer ohne Hinweise."""
    if not hinweise:
        return []
    daten = [_kopfzeile(["Werkstoff", "Hinweis für den Rohrlaser"])]
    daten += [[_p(h["werkstoff"], S_FETT), _p(h["text"], S_KLEIN)] for h in hinweise]
    return [_p("Hinweise zum Werkstoff", S_H2), _tabelle(daten, [45 * mm, 141 * mm], zebra=False), Spacer(1, 4 * mm)]


def _stege_hinweise(stege):
    """Abschnitt 'Virtuelle Bauteile' (ausgabe.stege_hinweise): Stege 2 mm an den Enden stehen lassen bzw. abtrennen,
    leer ohne solche Positionen."""
    if not stege:
        return []
    rot = ParagraphStyle("steg", parent=S_KLEIN, textColor=colors.HexColor("#E00000"))
    daten = [_kopfzeile(["Pos.", "Artikel", "Stück", "Stege", "Hinweis"])]
    daten += [[_p(str(s_.get("pos") or "")), _p(s_.get("artikel") or ""), _z(s_.get("stueck"), 0),
               _p("abtrennen" if s_.get("abtrennen") else "bleiben", S_FETT), _p(s_.get("text") or "", rot)]
              for s_ in stege]
    return [_p("Virtuelle Bauteile (Stege 2 mm)", S_H2),
            _tabelle(daten, [w * mm for w in (14, 40, 14, 22, 96)], rechts=(2,), zebra=False), Spacer(1, 4 * mm)]


# Kalkulations-PDF überarbeitet (Patrick 30.10.2026, „Alle Empfehlungen umsetzten“): Kennzahlen statt „Rüsten und
# Mengen“, Kopf mit Datum/Kunden-Nr./Stundensatz, Warnungen der Preis-Gegenprobe, Stundensatz-Rechenweg, Abruf,
# Zukaufteile, Staffeln, Schneiddaten je Teil. Die Rechnung bleibt unverändert, nur die Darstellung.
def _f(w):
    """Zahl (auch Decimal) als float, sonst 0."""
    try:
        return float(w)
    except (TypeError, ValueError):
        return 0.0


def _satz_text(kopf, summen):
    """'97,60 €/h ermittelt' bzw. '150,00 €/h von Hand' (+ ' + Gas je Teil')."""
    m = ((kopf.get("zeitbasis") or {}) if isinstance(kopf.get("zeitbasis"), dict) else {}).get("maschine") or {}
    satz = summen.get("satz_maschine")
    if satz is None:
        return ""
    art = "ermittelt" if m.get("satz_art") == "ermittelt" else "von Hand"
    gas = " + Gas je Teil" if m.get("satz_art") == "ermittelt" or m.get("gas_zusatz") == "ja" else ""
    return f"{_z(satz)} €/h {art}{gas}"


def gewinn_stufe_text(summen, einst):
    """' · Basis 1.300,46 €, Stufe bis 2.000 € = 20 %' (gestaffelter Gewinn), sonst leer."""
    if not summen.get("gewinn_gestaffelt"):
        return ""
    basis = summen.get("gewinn_stufen_basis") or 0
    stufen = rechnen.gewinn_stufen(einst)
    for i, (bis, satz) in enumerate(stufen):
        if bis is None or basis <= bis:
            von = f"über {_z(stufen[i - 1][0], 0)} €" if bis is None and i else f"bis {_z(bis, 0)} €"
            return f"; Stufe {von} = {_z(100 * satz, 1)} % nach Basis ohne Zukaufteile {_z(basis)} €"
    return ""


def fracht_text(kopf, summen):
    """Wie die Fracht entstand: Art, Text der Berechnung, Umlage, Hinweis (leer ohne Fracht)."""
    from . import fracht_angebot as fa
    m = summen.get("fracht_modus") or fa.MANUELL
    if summen.get("fracht_fehler"):
        return f"{summen['fracht_fehler']} (Kalkulation ohne Fracht)"
    if not summen.get("fracht") and m in (fa.MANUELL, fa.BERECHNET):
        return ""
    if m == fa.BERECHNET:
        d = fa.daten(kopf) or {}
        t = "berechnet" + (f": {summen.get('fracht_text') or d.get('text')}" if summen.get("fracht_text") or d.get("text")
                           else "")
    elif m == fa.MANUELL:
        t = "von Hand eingetragen"
    else:
        return m
    t += f", umgelegt {summen.get('fracht_umlage') or fa.JE_STUECK}"
    if summen.get("fracht_hinweis"):
        t += f"; {summen['fracht_hinweis']}"
    # Vertrauensstatus (C-2026-004 P2): vom Aufrufer mit Positionen gerechnet, sonst nach Tarif und Korrektur
    v = summen["fracht_status"] if "fracht_status" in summen else fa.vertrauen(kopf)
    if v:
        t += f"; Status {v['status']}" + (f" ({v['grund']})" if v.get("grund") else "")
    return t


def _kostenarten_pdf(summen, einst, kopf):
    """kostenarten mit den Zusätzen des PDFs: greifende Gewinnstufe, Gas in m³, Herkunft der Fracht."""
    out = []
    for (t, w, f), (_, n, _) in zip(kostenarten(summen, einst), rechnen.KOSTENARTEN):
        if n == "gewinn" and gewinn_stufe_text(summen, einst) and t.endswith(")"):
            t = t[:-1] + gewinn_stufe_text(summen, einst) + ")"
        elif n == "schneidgas" and w:
            t += (f" ({_z(summen.get('gas_m3') or 0, 1)} m³ aus Düse und Gasdruck × €/m³)" if summen.get("gas_rechnung")
                  else " (Zuschlag €/h der Maschine)")
        elif n == "fracht" and w:
            ft = fracht_text(kopf, summen)
            t += f" ({ft})" if ft else ""
        out.append((t, w, f))
    return out


def kennzahlen(kopf, summen, einst, material=None):
    """[(Bezeichnung, Wert)] für den Kasten Kennzahlen auf Seite 1 (ersetzt „Rüsten und Mengen“, Plan U1)."""
    from . import abruf
    k = rechnen.zeit_summen(summen["zeiten"], summen.get("teile"))
    verkauf = summen.get("verkauf") or 0
    skonto = (summen.get("skonto_satz") or 0) / 100
    out = []
    # PDF-Prüfung 11.12.2026 (M2): Stundensatz Maschine steht im Kopf, Gewinn in Kachel und Kostenart, Fracht in der
    # Kostenart, Stangen/Teile nur hier – keine Wiederholungen mehr
    if summen.get("satz_laser") and summen.get("satz_maschine") and \
            round(summen["satz_laser"], 2) != round(summen["satz_maschine"], 2):
        out.append(("Stundensatz Laser", f"{_z(summen['satz_laser'])} €/h"))
    out.append(("Zeitbasis", "im Angebot festgeschrieben" if summen.get("zeitbasis_gespeichert") else
                "aktuelle Stammdaten"))
    kg = sum(_f(g.get("kg")) for g in material or ())
    if kg > 0:
        out.append(("Materialgewicht Rohr", f"{_z(kg, 1)} kg"))
        out.append(("Verkaufspreis je kg Rohr", f"{_z(verkauf / kg)} €/kg"))
    std = (k.get("maschine_min") or 0) / 60
    ertrag = verkauf * (1 - skonto) - _f(summen.get("material")) - _f(summen.get("zukauf_einstand")) \
        - _f(summen.get("zukauf_aufschlag")) - _f(summen.get("fracht"))
    if std > 0:
        out.append(("Ertrag je Maschinenstunde (ohne Material, Zukauf, Fracht)", f"{_z(ertrag / std)} €/h"))
    out.append(("Positionen / Stangen / Teile", f"{_z(summen.get('positionen') or 0, 0)} / {_z(summen['stangen'], 0)} / "
                                                f"{_z(summen['teile'], 0)}"))
    if summen.get("laeufe", 1) > 1:
        out.append(("Läufe an der Maschine", f"{summen['laeufe']} (Muster getrennt)"))
    besetzung = _besetzung_text(kopf)
    if besetzung:
        out.append(("Besetzung der Maschine", besetzung))
    if rechnen.mannlos_text(summen):
        out.append(("Mannlose Laufzeit", rechnen.mannlos_text(summen)))
    if k.get("personen_min") and abs(k["personen_min"] - k["personal_min"]) >= 0.005:
        out.append(("Personenzeit (alle Personen)", rechnen.zeit_text(k["personen_min"])
                    + (f", davon Helfer {rechnen.zeit_text(k['helfer_min'])}" if k.get("helfer_min") else "")))
    if k.get("vorbereitung_min"):
        out.append(("Materialvorbereitung", rechnen.zeit_text(k["vorbereitung_min"])))
    if summen.get("fracht_fehler"):     # sonst steht die Fracht mit Herkunft unter den Kostenarten
        out.append(("Fracht", fracht_text(kopf, summen)))
    if abruf.aktiv(kopf):
        out.append(("Abruf-/Rahmenangebot", abruf.kurz(kopf)))
    return out


def _besetzung_text(kopf):
    """Paket E: Besetzung aus dem Snapshot der Maschine, nur wenn sie vom Standard (1 Bediener, 0 Helfer) abweicht
    oder eine Betriebsart gesetzt ist; sonst leer (bisherige PDFs bleiben gleich)."""
    from . import stundensatz
    m = ((kopf or {}).get("zeitbasis") or {}).get("maschine") if isinstance((kopf or {}).get("zeitbasis"), dict) else None
    if not isinstance(m, dict):
        return ""
    b, h = stundensatz.bediener(m), stundensatz.helfer(m)
    art = m.get("betriebsart") or ""
    if (b, h) == (stundensatz.BEDIENER_STANDARD, stundensatz.HELFER_STANDARD) and not art:
        return ""
    t = f"{b} Bediener" + (f" + {h} Helfer" if h else "")
    return t + (f" · {art}" if art else "")


def _stundensatz_abschnitt(kopf, summen, einst, maschine):
    """Rechenweg des ermittelten Stundensatzes (Plan M3), leer bei Stundensatz von Hand."""
    from . import stundensatz
    zb = kopf.get("zeitbasis") if isinstance(kopf.get("zeitbasis"), dict) else {}
    if (zb.get("maschine") or {}).get("satz_art") != "ermittelt" and (maschine or {}).get("satz_art") != "ermittelt":
        return []
    gespeichert = (zb.get("maschine") or {}).get("rechenweg")       # seit 0.9.713 im Snapshot (rechnen.zeitbasis_aus)
    if isinstance(gespeichert, dict) and gespeichert.get("posten"):
        zeilen, h, satz = [tuple(z) for z in gespeichert["posten"]], gespeichert.get("stunden"), \
            gespeichert.get("satz")
        titel = "Stundensatz Maschine: Rechenweg (Stand dieses Angebots)"
    else:
        zeilen, h, satz = stundensatz.posten(maschine or {}, einst or {})
        titel = "Stundensatz Maschine: Rechenweg"
        if zb.get("maschine"):          # älteres Angebot mit festem Satz, aber ohne gespeicherten Rechenweg
            titel += " – heutige Maschinendaten, Vergleich, nicht Grundlage dieses Angebots"
    if satz is None:
        return []
    daten, fett = [_kopfzeile(["Posten", "Eingabe", "€ je Jahr", "€ je Stunde"])], []
    for t, e, j, s in zeilen:
        if e is None:
            fett.append(len(daten))
        daten.append([_p(t, S_FETT if e is None else S), _p(e or "", S_KLEIN), _z(j) if j is not None else "", _z(s)])
    hinweis = f"Stunden je Jahr: {_z(h or 0, 0)} h (Arbeitstage × Schichtstunden × Auslastung)."
    if summen.get("satz_maschine") is not None and round(summen["satz_maschine"], 2) != round(satz, 2):
        hinweis += (f" Das Angebot rechnet mit dem festgeschriebenen Satz {_z(summen['satz_maschine'])} €/h; der "
                    "Rechenweg zeigt die heutigen Maschinendaten.")
    tab = _tabelle(daten, [w * mm for w in (60, 110, 30, 30)], rechts=(2, 3), fett_zeilen=fett, zebra=False)
    tab.hAlign = "LEFT"
    return [CondPageBreak(50 * mm), _p(titel, S_H2), tab,
            Spacer(1, 1.5 * mm), _p(hinweis, ParagraphStyle("sth", parent=S_KLEIN, textColor=GRAU)), Spacer(1, 5 * mm)]


def kalkulationsstand(kopf, summen, aktuell=True):
    """Stand der Kalkulation in einer Zeile: Optimierung, Preis- und Zeitbasis, Vorgang und Fassung (PDF-Prüfung
    11.12.2026 M6: 'erstellt' allein ist nur die Druckzeit)."""
    teile = ["Schnittplan aktuell" if aktuell else "Schnittplan veraltet (neu optimieren)"]
    pb = kopf.get("preisbasis") if isinstance(kopf.get("preisbasis"), dict) else None
    teile.append(f"Preise festgeschrieben am {_datum_text(pb.get('datum'))}" if pb and pb.get("datum") else
                 "Preise aus den aktuellen Stammdaten")
    teile.append("Stundensätze und Zeiten im Angebot festgeschrieben" if (summen or {}).get("zeitbasis_gespeichert")
                 or isinstance(kopf.get("zeitbasis"), dict) else "Stundensätze und Zeiten aus den aktuellen Stammdaten")
    if kopf.get("vorgang"):
        teile.append(f"Vorgang {kopf['vorgang']}")
    basis = str(kopf.get("fassung_basis") or "").strip()
    if basis and basis != str(kopf.get("nummer") or ""):
        teile.append(f"Fassung {kopf.get('nummer')} (Grundlage {basis})")
    return " · ".join(teile)


HINWEIS_REIHE = {"FEHLER": 0, "WARNUNG": 1, "HINWEIS": 2}
NAECHSTER_SCHRITT = {"optimieren": "neu optimieren", "staffeln_rechnen": "Staffelpreise neu rechnen",
                     "preise": "Preise auf aktuelle Stammdaten setzen"}


def hinweis_liste(plausi=None, punkte=None, zeilen=None):
    """[(Stufe, Pos., Text, nächster Schritt)] aus Preis-Gegenprobe (plausibel.punkte: (Art, Text, Zeile)) und
    Angebots-Check (Punkt mit art, text, aktion, details), ohne doppelte Texte, Fehler vor Warnung vor Hinweis."""
    out, gesehen = [], set()
    for art, text, i in plausi or ():
        pos = (zeilen[i] or {}).get("pos") if isinstance(i, int) and zeilen and 0 <= i < len(zeilen) else None
        if text not in gesehen:
            gesehen.add(text)
            out.append((art, pos, text, "Preis prüfen (Preis-Gegenprobe)"))
    for p in punkte or ():
        art, text = (p[0], p[1]) if isinstance(p, tuple) else (getattr(p, "art", ""), getattr(p, "text", ""))
        if text in gesehen:
            continue
        gesehen.add(text)
        m = re.search(r"\bPos\. ?([\w./-]+)", str(text))
        details = str(getattr(p, "details", "") or "").split("\n")[0]
        schritt = NAECHSTER_SCHRITT.get(getattr(p, "aktion", None)) or (details if 0 < len(details) <= 60 else "")
        out.append((art, m.group(1) if m else None, text, schritt or "im Angebots-Check prüfen"))
    return sorted(out, key=lambda x: HINWEIS_REIHE.get(x[0], 3))


HINWEIS_ZEICHEN = 115    # längere Texte gekürzt (der Angebots-Check im Programm zeigt sie ganz)


def _kurz(text, n=HINWEIS_ZEICHEN):
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + " …"


def _hinweise_tabelle(liste, breite):
    """Hinweise oben auf Seite 1, nach Dringlichkeit: Fehler und Warnungen als Tabelle (Stufe farbig, Pos., Text,
    nächster Schritt), reine Hinweise kurz in einer Zeile darunter – Seite 1 bleibt die Übersicht mit Kostenarten
    und Kennzahlen. Leer ohne Hinweise."""
    if not liste:
        return []
    wichtig = [x for x in liste if x[0] != "HINWEIS"]
    rest = [x for x in liste if x[0] == "HINWEIS"]
    out = []
    if wichtig:
        farbe = {"FEHLER": ROT, "WARNUNG": colors.HexColor(design.ORANGE)}
        daten = [_kopfzeile(["Stufe", "Pos.", "Hinweis", "Nächster Schritt"])]
        for art, pos, text, schritt in wichtig:
            daten.append([_p(art.capitalize(), ParagraphStyle("hs" + art, parent=S_FETT, fontSize=8,
                                                               textColor=farbe.get(art, GRAU))),
                          _p("" if pos is None else _z(pos, 0) if isinstance(pos, (int, float)) else str(pos),
                             S_KLEIN), _p(_kurz(text), S_KLEIN), _p(_kurz(schritt, 60), S_KLEIN)])
        schritt_b = min(55 * mm, breite * 0.25)
        t = _tabelle(daten, [16 * mm, 12 * mm, breite - 28 * mm - schritt_b, schritt_b], zebra=False, groesse=7.5)
        t.setStyle(TableStyle([("TOPPADDING", (0, 1), (-1, -1), 0.8), ("BOTTOMPADDING", (0, 1), (-1, -1), 0.8)]))
        t.hAlign = "LEFT"
        out += [t, Spacer(1, 2 * mm)]
    if rest:
        teile = [_kurz(x[2], 70) for x in rest[:3]]
        from xml.sax.saxutils import escape
        out.append(Paragraph(f"<b>Hinweise ({len(rest)})</b>: " + " · ".join(escape(t) for t in teile)
                             + (" · …" if len(rest) > 3 else "") + " – vollständig im Angebots-Check",
                             ParagraphStyle("hz", parent=S_KLEIN, textColor=GRAU)))
    return out + [Spacer(1, 3 * mm)]


def _abruf_abschnitt(kopf, summen):
    """Abruf-/Rahmenangebot (Plan M6), leer ohne Abruf."""
    from . import abruf
    ab = abruf.daten(kopf)
    if not ab:
        return []
    w, m = abruf.abrufe(ab)
    menge = lambda a, b: _z(a, 0) if round(a) == round(b) else f"{_z(a, 0)} bis {_z(b, 0)}"
    zeilen = [("Jahresmenge", f"{menge(ab['jahr_von'], ab['jahr_bis'])} Stück"),
              ("Abrufmenge", f"{menge(ab['von'], ab['bis'])} Stück"),
              ("Abrufe je Jahr", f"ca. {menge(w, m)} (Kalkulation mit {_z(summen.get('abruf_n') or ab['n'], 1)} Abrufen: "
                                 "kleinste Jahresmenge ÷ kleinster Abruf)"),
              ("Laufzeit", f"{_z(ab['laufzeit'], 0)} Monate"),
              ("Material", f"Jahresbedarf bevorratet, Lagerzins {_z(100 * ab['zins'], 1)} % p. a. = "
                           f"{_z(summen.get('lagerzins') or 0)} € in diesem Abruf" if ab["bevorraten"]
               else "je Abruf zum Tagespreis (Materialklausel)")]
    if summen.get("programmierung_voll"):
        zeilen.append(("Programmierung", f"{_z(summen['programmierung_voll'])} € einmalig, je Abruf "
                                         f"{_z(summen.get('programmierung') or 0)} €"))
    if summen.get("muster_positionen"):
        zeilen.append(("Musterteile", f"{_z(summen.get('muster_betrag') or 0)} € einmalig, je Abruf "
                                      f"{_z(summen.get('muster_umgelegt') or 0)} €"))
    tab = _tabelle([[_p(a), _p(b)] for a, b in zeilen], [55 * mm, 175 * mm], kopfzeilen=0, zebra=False)
    tab.hAlign = "LEFT"
    return [CondPageBreak(40 * mm), _p("Abruf-/Rahmenangebot", S_H2), tab, Spacer(1, 5 * mm)]


def _zukauf_abschnitt(summen, positionen=None, ek=True):
    """Zukaufteile einzeln (Plan M9): Artikel, Positionen, Menge, Einstand, Aufschlag, Verkauf; leer ohne
    Zukaufteile. Zukaufartikel ohne Artikelstamm (12.11.2026) mit „ohne Stamm“, Hersteller unter der Bezeichnung."""
    gruppen = [g for g in summen.get("zukauf") or () if g]
    if not gruppen:
        return []
    daten = [_kopfzeile(["Artikel", "Bezeichnung", "Pos.", "Menge", "Lieferant", "EK [€]", "Einstand [€]",
                         "Aufschlag", "Aufschlag [€]", "Betrag [€]", "Hinweis"])]
    for g in gruppen:
        st, b = g.get("stand") or {}, g.get("bestellung") or {}
        menge = _f(b.get("bestellt") or b.get("verbrauch"))
        nummern = []
        for schl in g.get("schluessel") or ():
            i = schl[0] if isinstance(schl, tuple) else None
            nr = (positionen[i].get("pos") if positionen and isinstance(i, int) and i < len(positionen) else None)
            t = _z(nr, 0) if isinstance(nr, (int, float)) else str(nr or "")
            if t and t not in nummern:
                nummern.append(t)
        bez = " · ".join(x for x in (st.get("bezeichnung"), f"Hersteller {st['hersteller']}" if st.get("hersteller")
                                     else None) if x)
        hinweis = "; ".join(x for x in (g.get("fehler") or g.get("warnung"),
                                        "ohne Stamm" if g.get("artikel_id") is None else None) if x)
        daten.append([_p(st.get("artikelnr") or "", S_FETT), _p(bez, S_KLEIN), _p(", ".join(nummern), S_KLEIN),
                      f"{_z(menge, 0 if menge == int(menge) else 2)} {st.get('einheit') or ''}".strip(),
                      _p(b.get("lieferant") or "", S_KLEIN), _z(_f(b.get("ek")), 3) if ek else "–",
                      _z(_f(g.get("einstand"))) if ek else "–",
                      _p(g.get("regel") or "", S_KLEIN), _z(_f(g.get("aufschlag"))) if ek else "–", _z(_f(g.get("vk"))),
                      _p(hinweis, S_KLEIN)])
    daten.append([_p("Summe", S_FETT), "", "", "", "", "", _z(_f(summen.get("zukauf_einstand"))) if ek else "–", "",
                  _z(_f(summen.get("zukauf_aufschlag"))) if ek else "–",
                  _z(_f(summen.get("zukauf_einstand")) + _f(summen.get("zukauf_aufschlag"))), ""])
    return [Spacer(1, 5 * mm), CondPageBreak(40 * mm), _p("Zukaufteile", S_H2),
            _tabelle(daten, [w * mm for w in (24, 40, 14, 20, 24, 17, 22, 38, 22, 20, 32)], rechts=(3, 5, 6, 8, 9),
                     fett_zeilen=[len(daten) - 1])]


def _staffel_abschnitt(staffel, ek=True):
    """Staffelpreise je Mengenstufe (Plan M7) aus den gespeicherten Mengenläufen; leer ohne Staffeln."""
    zeilen = [z for z in staffel or () if z and z.get("menge")]
    if not zeilen:
        return []
    daten = [_kopfzeile(["Stufe", "Menge", "Material [€]", "Fertigung [€]", "Rüsten [€]", "Herstell- kosten [€]",
                         "Selbst- kosten [€]", "Gewinn [€]", "Fracht [€]", "Preis je Einheit [€]",
                         "Preis gesamt [€]", "Hinweis"])]
    for z in zeilen:
        pr = z.get("preis") or {}
        daten.append([_p(z.get("schluessel") or z.get("bezeichnung") or "", S_FETT),
                      f"{_z(z['menge'], 0)} {z.get('einheit') or ''}".strip(), _z(z.get("material")),
                      _z(z.get("laser")), _z(z.get("ruesten")), _z(z.get("herstell")), _z(pr.get("selbst")),
                      _z(pr.get("gewinn")), _z(pr.get("fracht")), _z(z.get("preis_einheit")),
                      _z(z.get("preis_gesamt")), _p(z.get("hinweis") or "", S_KLEIN)])
    return [Spacer(1, 5 * mm), CondPageBreak(40 * mm), _p("Staffelpreise je Mengenstufe", S_H2),
            _tabelle(daten, [w * mm for w in (32, 18, 18, 19, 17, 19, 19, 18, 16, 20, 20, 57)],
                     rechts=tuple(range(1, 11))),
            Spacer(1, 1.5 * mm),
            _p("Je Stufe ein eigener Mengenlauf (eigener Schnittplan, Rüsten und Fracht der Stufe). Beträge der Stufe "
               "gesamt, Preis je Einheit wie im Angebot.", ParagraphStyle("sth2", parent=S_KLEIN, textColor=GRAU))] \
        + _schnittschema_stufen(zeilen, ek)


def _schnittschema_stufen(zeilen, ek=True):
    """Schnittschema je Mengenstufe (Plan Kalkulation 11.11.2026, B1; wie Reiter Staffeln → „Schnittschema …“): je
    Stufe und Abmessung Stangen, Teilelängen, Meter, €/m, Materialkosten und Ausnutzung, damit sich der Materialpreis
    jeder Stufe nachrechnen lässt. Leer, wenn keine Stufe ein gespeichertes Schnittschema hat."""
    daten = [_kopfzeile(["Stufe", "Menge", "Abmessung", "Stangen", "Stangenlänge [mm] × Anzahl", "Meter [m]",
                         "Nutzlänge [m]", "€/m", "Material [€]", "Ausnutzung"])]
    gesehen = set()
    for z in zeilen:
        st = z.get("stufe")
        sch = z.get("schnittschema") or next((x.get("schnittschema") for x in zeilen if st is not None
                                              and x.get("stufe") == st and x.get("schnittschema")), None)
        if not sch or (st if st is not None else id(z)) in gesehen:
            continue
        gesehen.add(st if st is not None else id(z))
        for n, a in enumerate(sch.get("abmessungen") or ()):
            abm = " ".join(str(x) for x in (a.get("profil"), a.get("werkstoff"), a.get("oberflaeche")) if x)
            laengen = ", ".join(f"{_z(ln, 0)} × {_z(m, 0)}" for ln, m in a.get("laengen") or ())
            daten.append([_p(z.get("schluessel") or z.get("bezeichnung") or "", S_FETT) if n == 0 else "",
                          f"{_z(z['menge'], 0)} {z.get('einheit') or ''}".strip() if n == 0 else "",
                          _p(abm + (" (Kundenmaterial)" if a.get("kunde") else ""), S_KLEIN),
                          _z(a.get("stangen"), 0), _p(laengen, S_KLEIN), _z(a.get("meter")), _z(a.get("nutz_m")),
                          _z(a.get("preis_m")) if ek else "–", _z(a.get("kosten")),
                          f"{_z(100 * a['ausnutzung'], 1)} %" if a.get("ausnutzung") is not None else ""])
    if len(daten) == 1:
        return []
    return [Spacer(1, 4 * mm), CondPageBreak(30 * mm), _p("Schnittschema je Mengenstufe", S_H2),
            _tabelle(daten, [w * mm for w in (32, 18, 65, 16, 46, 18, 20, 16, 22, 20)], rechts=(1, 3, 5, 6, 7, 8, 9)),
            Spacer(1, 1.5 * mm),
            _p("Material je Stufe = Meter × €/m (inkl. Verschnitt); Ausnutzung = Nutzlänge ÷ Meter. Je Stufe ein eigener "
               "Schnittplan wie im Reiter Staffeln → „Schnittschema …“.", ParagraphStyle("sth3", parent=S_KLEIN, textColor=GRAU))]


def _zeilen_kalk(zeilen, positionen, summen):
    """Kopien der Kalkulationszeilen mit Bezeichnung, Schneiddaten-Text und Muster-Hinweis für die Tabellen."""
    out = []
    for i, z in enumerate(zeilen):
        if z is None:
            continue
        p = positionen[i] if positionen and i < len(positionen) else {}
        z = dict(z, bezeichnung=p.get("bezeichnung"))
        if z.get("wand_stufe") is not None or z.get("gas"):
            z["schneiddaten"] = " · ".join(x for x in ((z.get("gas") or "ohne Gas").replace("₂", "2"),
                                                       f"bis {_z(z['wand_stufe'], 1)} mm" if z.get("wand_stufe") else "",
                                                       z.get("sd_herkunft") or z.get("sd_quelle") or "")
                                             if x)
        if p.get("muster") == "ja":
            wie = ("als Musterkosten einmalig" if summen.get("muster_zeile") else
                   "je Abruf umgelegt" if summen.get("abruf") else "auf die Serie umgelegt")
            z["hinweis"] = "; ".join(x for x in (f"Musterteil, {wie}", z.get("hinweis")) if x)
        out.append(z)
    return out


@leistung.gemessen("PDF: Kalkulation")
def _maschinen_text(kopf, summen, positionen):
    """Maschine im Kopf der Kalkulation; mit abweichenden Maschinen je Position (MACH-006) „T03 · LT7: Pos. 20, 40“."""
    m = kopf.get("maschine")
    if len((summen or {}).get("maschinen") or ()) < 2 or not positionen:
        return m
    je = {}
    for p in positionen:
        a = rechnen.maschine_abweichend(p, kopf)
        if a and rechnen.position_aktiv(p) and not rechnen.kein_laserteil(p):
            je.setdefault(a, []).append(str(p.get("pos") or p.get("artikel") or "?"))
    return " · ".join([str(m or "")] + [f"{a}: Pos. {', '.join(n)}" for a, n in je.items()])


def kalkulation_pdf(pfad, kopf, zeilen, summen, einst, aktuell=True, material=None, muster=None, profile=None,
                    hinweise=None, positionen=None, staffel=None, plausi=None, maschine=None, co2=None,
                    bearbeitungen=None, punkte=None, ek=True):
    """Kalkulation A4 quer. material = rechnen.material_abmessungen(...) (Materialeinsatz je Abmessung), muster =
    ausgabe.werkstatt(...)['muster'] (Stangenbild am Ende), profile = Stammdaten Profile {ID: Zeile} für die
    Querschnitte, hinweise = rechnen.laser_hinweise (Laser-Hinweise der Werkstoffe), positionen = Positionen des
    Angebots (Bezeichnung, Muster), staffel = gespeicherte Staffelzeilen, plausi = plausibel.punkte (Warnungen),
    maschine = Stammdaten der Maschine (Rechenweg des ermittelten Stundensatzes), co2 = co2.angebot(...) (CO₂-Bilanz,
    nur mit Funktion „CO₂-Bilanz“), punkte = offene Punkte des Angebots-Checks (angebot_check.Punkt), ek = False ohne
    Recht „Einkaufspreise anzeigen“: Meterpreise, EK und Einstand der Zukaufteile als „–“ (M2.1 E, 27.12.2026).
    PDF-Prüfung 11.12.2026 (Paket 2): jede Seite trägt „INTERN · NICHT AN KUNDEN“ (Kopf, Fuß, Metadaten), oben der
    Kalkulationsstand und die Hinweise nach Dringlichkeit, die Einzelnachweise folgen als Anhang."""
    einst = einst or {}
    nr = kopf.get("nummer") or ""
    firma = (einst.get("briefkopf_1") or "").split(" · ")[0].strip()
    doc, leinwand = _dokument(pfad, f"Kalkulation {nr} – INTERN", _fuss(einst, f"INTERN · Kalkulation {nr}"),
                              quer=True, autor=firma or None, zweispaltig=True,
                              betreff=f"Interne Kalkulation {nr} – nicht an Kunden weitergeben", band=INTERN_BAND)
    breite = 273 * mm
    achtung = "ACHTUNG: Kalkulation passt nicht zum aktuellen Angebot (Optimierung veraltet)."
    angaben = [("Angebot", nr), ("Datum", _datum_text(kopf.get("datum"))), ("Kunde", kopf.get("kunde")),
               ("Kunden-Nr.", kopf.get("kundennr")), ("Maschine", _maschinen_text(kopf, summen, positionen)),
               ("Stundensatz", _satz_text(kopf, summen)), ("erstellt", _erstellt())]
    inhalt = _dok_kopf("Kalkulation", kopf, einst, breite, angaben, warnung=None if aktuell else achtung)
    # Kalkulationsstand, Preis-Gegenprobe (Plan M10) und Angebots-Check nach Dringlichkeit, mit Position und nächstem
    # Schritt: oben rechts über den Kennzahlen (neben den langen Kostenarten kostet das keinen Platz), passt Seite 1
    # nicht, über der Kostentabelle
    hl = hinweis_liste(plausi, punkte, zeilen)

    def oben(w):
        from xml.sax.saxutils import escape
        return [Paragraph("<b>Kalkulationsstand</b>: " + escape(kalkulationsstand(kopf, summen, aktuell)),
                          ParagraphStyle("ks", parent=S_KLEIN, textColor=GRAU)), Spacer(1, 2 * mm)] + \
            _hinweise_tabelle(hl, w)
    k = rechnen.zeit_summen(summen["zeiten"], summen.get("teile"))
    verkauf, herstell = summen.get("verkauf") or 0, summen.get("herstell") or 0
    satz_g = summen["gewinn_satz"] if summen.get("gewinn_gestaffelt") else _f(einst.get("gewinn"))
    inhalt += [_kacheln([("Verkaufspreis netto", _z(verkauf) + " €"), ("Selbstkosten", _z(summen.get("selbst") or 0) + " €"),
                         ("Herstellkosten", _z(herstell) + " €"),
                         (f"Gewinn · {_z(100 * satz_g, 1)} %", _z(summen.get("gewinn") or 0) + " €"),
                         ("Material", _z(summen.get("material") or 0) + " €"),
                         ("Maschinenzeit", rechnen.zeit_text(k["maschine_min"]))], breite),
               Spacer(1, 5 * mm)]
    # Kostenarten ohne 0,00 € (Summenzeilen immer), Anteil am Verkaufspreis als Zahl und Balken, Summen hellblau
    daten, fett = [_kopfzeile(["Kostenart", "Betrag [€]", "Anteil", ""])], []
    for t, w, f in _kostenarten_pdf(summen, einst, kopf):
        if not f and not round(w or 0, 2):
            continue
        if f:
            fett.append(len(daten))
        anteil = (w or 0) / verkauf if verkauf else 0
        daten.append([_p(t, S_FETT if f else S), _z(w), f"{_z(100 * anteil, 1)} %" if verkauf else "",
                      AnteilBalken(anteil, 30 * mm, BLAU if f else colors.HexColor("#5B9BD5")) if verkauf else ""])
    kz = [_kopfzeile(["Kennzahlen", ""])] + [[_p(a, S_KLEIN), _p(b, S_KLEIN)]
                                            for a, b in kennzahlen(kopf, summen, einst, material)]

    def seite1(kompakt):
        kosten = _tabelle([list(z) for z in daten], [100 * mm, 22 * mm, 15 * mm, 30 * mm], rechts=(1, 2),
                          fett_zeilen=fett, zebra=False)
        kosten.setStyle(TableStyle([("VALIGN", (0, 1), (-1, -1), "MIDDLE")] + (
            [("TOPPADDING", (0, 1), (-1, -1), 1.2), ("BOTTOMPADDING", (0, 1), (-1, -1), 1.2)] if kompakt else [])))
        kasten = _tabelle([list(z) for z in kz], [42 * mm, 58 * mm], zebra=False)
        kosten.hAlign = kasten.hAlign = "LEFT"
        t = Table([[kosten, "", oben(100 * mm) + [kasten]]], colWidths=[167 * mm, 6 * mm, 100 * mm], hAlign="LEFT")
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        return kosten, kasten, t
    # Plan F1: Kostenarten und Kennzahlen nebeneinander auf Seite 1, notfalls mit engeren Zeilen; passt auch das
    # nicht, laufen die Kostenarten über die Seite (die Tabelle darf umbrechen) und die Kennzahlen folgen darunter,
    # statt dass Seite 1 leer bleibt
    vorher = sum(x.wrap(breite, doc.height)[1] for x in inhalt)
    for kompakt in (False, True):
        kosten, kasten, t = seite1(kompakt)
        if vorher + t.wrap(breite, doc.height)[1] <= doc.height - 2 * mm:
            inhalt += [t, Spacer(1, 5 * mm)]
            break
    else:
        inhalt += oben(breite) + [kosten, Spacer(1, 4 * mm), CondPageBreak(30 * mm), kasten, Spacer(1, 5 * mm)]
    inhalt += _stundensatz_abschnitt(kopf, summen, einst, maschine)
    inhalt += _abruf_abschnitt(kopf, summen)
    # Anhang mit den Einzelnachweisen auf eigener Seite (PDF-Prüfung 11.12.2026 H7): Seite 1 bis hier ist die
    # Übersicht, dahinter Nachweise je Arbeitsschritt und Position zum Nachschlagen
    inhalt += [PageBreak(), _p("Anhang: Einzelnachweise", S_TITEL),
               _p("Nachschlageteil zur Übersicht vorn: CO₂-Bilanz, Materialeinsatz je Abmessung, Laser-Hinweise, "
                  "Zeiten je Arbeitsschritt, Kosten und Preisaufbau je Position, Zukaufteile, Baugruppen, Staffeln, "
                  "Schneidzeit, Zeitbild, Bearbeitungen und Stangenbild – soweit vorhanden.",
                  ParagraphStyle("anh", parent=S_KLEIN, textColor=GRAU)), Spacer(1, 4 * mm)]
    if co2 and co2.get("positionen"):        # CO₂-Bilanz (Vorschlag K3, intern)
        daten_c = [_kopfzeile(["Pos.", "Bezeichnung", "Werkstoff", "Stück", "Gewicht je Teil [kg]",
                               "CO₂ je Teil [kg]", "CO₂ Position [kg]"])]
        for z in co2["positionen"]:
            daten_c.append([_p(str(z["pos"] if z["pos"] is not None else ""), S_KLEIN), _p(z["bezeichnung"], S_KLEIN),
                            _p(str(z["werkstoff"] or ""), S_KLEIN), _z(z["stueck"], 0), _z(z["je_teil"]["gewicht"], 3),
                            _z(z["je_teil"]["gesamt"], 3), _z(z["position"], 1)])
        daten_c.append([_p("<b>Summe</b>", S_KLEIN), "", "", "", "", "", _z(co2["gesamt"], 1)])
        inhalt += [CondPageBreak(40 * mm), _p("CO₂-Bilanz (Richtwert)", S_H2),
                   _tabelle(daten_c, [w * mm for w in (14, 80, 40, 20, 38, 35, 38)], rechts=(3, 4, 5, 6),
                            fett_zeilen=[len(daten_c) - 1]),
                   Spacer(1, 1.5 * mm),
                   _p(f"Material {_z(co2['material'], 1)} kg + Strom Laser {_z(co2['strom'], 1)} kg. Teilgewicht × "
                      "Faktor des Werkstoffs (Stammdaten Werkstoffe, Spalte CO₂, leer = Richtwert der Kategorie) + "
                      "Laserzeit × Leistung × Strommix (Einstellungen). Richtwert, keine zertifizierte Bilanz.",
                      ParagraphStyle("co", parent=S_KLEIN, textColor=GRAU)), Spacer(1, 5 * mm)]
    if material:            # Materialeinsatz je Abmessung (Patrick 22.10.2026), eingestellt im Fenster 'Material …'
        tab, hand, erp = _material_tabelle(material, profile or {}, ek)
        inhalt += [CondPageBreak(40 * mm), _p("Materialeinsatz je Abmessung", S_H2), tab]
        hinweis = ("Meterpreis = womit das Angebot rechnet (Lieferlängen, Preise bzw. Tonnenpreis mit Aufpreis der "
                   "Oberfläche); Material € je Stange mit Händler-Mehrlänge. Ausnutzung = Teilelängen / Stangenlänge.")
        if hand and ek:
            hinweis += " * = Meterpreis von Hand (Fenster 'Material …' bzw. Spalte Materialpreis [€/m])."
        if erp and ek:      # ERP-Preis je Abmessung (Patrick 30.10.2026), nur intern
            hinweis += " " + "; ".join(erp) + "."
        inhalt += [Spacer(1, 1.5 * mm), _p(hinweis, ParagraphStyle("mh", parent=S_KLEIN, textColor=GRAU)),
                   Spacer(1, 5 * mm)]
    if hinweise:
        inhalt += [CondPageBreak(30 * mm)] + _laser_hinweise(hinweise)
    # Zeiten und Kosten je Arbeitsschritt, nach Maschine und Personal geordnet (Schritte ohne Zeit und Kosten
    # ausgeblendet); parallele Personalzeit gekennzeichnet. Schritte ohne Zeit (Festpreis, Fremdleistung, Gas) grau
    # unter einem eigenen Strich (Plan U2)
    daten = [[_p(t, S_KOPF7) for t in ("Arbeitsschritt", "Art", "Menge", "Rüstzeit", "Zeit je Einheit", "Gesamtzeit",
                                       "Stundensatz [€/h]", "Kosten [€]", "Quelle", "Berechnung")]]
    reihe = {"Maschine": 0, "Personal": 1}
    mit, ohne = [], []
    for z in sorted(summen["zeiten"], key=lambda z: reihe.get(z["art"], 2)):
        if rechnen.schritt_sichtbar(z):
            (mit if z["gesamt_min"] is not None else ohne).append(z)
    grau = ParagraphStyle("zg", parent=S_KLEIN, textColor=GRAU)
    stil, trenn, ohne_ids = [], None, {id(z) for z in ohne}
    for z in mit + ohne:
        if z is (ohne[0] if ohne else None):
            trenn = len(daten)
            daten.append([_p("ohne Zeit (Festpreis, Fremdleistung, Gas)", ParagraphStyle(
                "zt", parent=S_KOPF7, textColor=GRAU))] + [""] * 9)
        s_ = grau if id(z) in ohne_ids else S_KLEIN
        art = z["art"] + (" (parallel)" if z["art"] != "Maschine" and z["parallel"] and z["gesamt_min"] else "")
        texte = rechnen.schritt_texte(z)
        if id(z) in ohne_ids:
            texte = ["", "", "", "", ""]
            stil.append(("TEXTCOLOR", (0, len(daten)), (-1, len(daten)), GRAU))
        daten.append([_p(z["schritt"], s_), _p(art, s_), *texte, _z(z["kosten"]), _p(z["quelle"], s_),
                      _p(z["formel"], s_)])
    zt = _tabelle(daten, [w * mm for w in (38, 20, 24, 17, 19, 20, 31, 19, 38, 47)], rechts=(2, 3, 4, 5, 6, 7))
    if trenn is not None:
        stil += [("SPAN", (0, trenn), (-1, trenn)), ("LINEABOVE", (0, trenn), (-1, trenn), 0.8, GRAU),
                 ("BACKGROUND", (0, trenn), (-1, trenn), colors.white)]
    zt.setStyle(TableStyle(stil))
    inhalt += [CondPageBreak(40 * mm), _p("Zeiten und Arbeitskosten je Arbeitsschritt", S_H2), zt,
               Spacer(1, 1.5 * mm),
               _p(rechnen.zeiten_text(k, summen), ParagraphStyle("zs", parent=S_KLEIN, textColor=GRAU)),
               Spacer(1, 5 * mm)]
    liste = _zeilen_kalk(zeilen, positionen, summen)
    if not ek:              # Einstand und Aufschlag der Zukaufteile verraten den EK (M2.1 E)
        liste = [dict(z, zukauf_einstand_teil=None, zukauf_aufschlag_teil=None) for z in liste]
    inhalt += [CondPageBreak(40 * mm), _p("Kalkulation je Position: Kosten je Teil", S_H2),
               _spalten_tabelle(KALK_KOSTEN, liste, breite, fett=("pos", "herstell_teil")),
               Spacer(1, 1.5 * mm),
               _p("Beträge und Zeiten je Teil. Schrott = Gutschrift für den Verschnitt (negativ). Spalten ohne Wert "
                  "sind ausgeblendet.", ParagraphStyle("kh", parent=S_KLEIN, textColor=GRAU)),
               Spacer(1, 5 * mm), CondPageBreak(40 * mm), _p("Kalkulation je Position: Preisaufbau", S_H2),
               _spalten_tabelle(KALK_PREIS, liste, breite, fett=("pos", "preis_teil", "preis_position")),
               Spacer(1, 1.5 * mm),
               _p("Beträge je Teil, außer den Spalten 'Position'. Spalten ohne Wert sind ausgeblendet.",
                  ParagraphStyle("kh2", parent=S_KLEIN, textColor=GRAU))]
    inhalt += _zukauf_abschnitt(summen, positionen, ek)
    inhalt += _baugruppen_abschnitt(zeilen, breite)
    inhalt += _staffel_abschnitt(staffel, ek)
    # Schneidzeit je Teil nach Konturklassen: Schneidweg je Klasse / Vorschub der Klasse (ohne Zukaufteile und
    # Schweißbaugruppen, die nicht geschnitten werden, Plan F3)
    liste = [z for z in liste if not z.get("zukaufteil") and not z.get("baugruppe")]
    if liste:
        inhalt += [Spacer(1, 5 * mm), CondPageBreak(40 * mm), _p("Schneidzeit je Teil nach Konturklassen", S_H2),
                   _spalten_tabelle(SCHNEID, liste, breite), Spacer(1, 1.5 * mm),
                   _p("Schneiddaten = Schneidgas · Wandstärke-Stufe · Zeile des Werkstoffs bzw. seiner Kategorie. Zeit "
                      "je Klasse = Schneidweg der Klasse / Vorschub der Klasse × 60. Anfangs- und Endschnitt sind "
                      "wie die Innenkonturen nach Hüllmaß eingeteilt. groß + Rest = Schneidweg − Konturen klein und "
                      "mittel. Netto = brutto − Einsparung gemeinsamer Schnitte (mit dem Vorschub der Klasse des "
                      "Endes) + Zusatzzeit; bei angepasster Schneidzeit gilt die eingetragene Zeit. Spalten ohne Wert "
                      "sind ausgeblendet.", ParagraphStyle("sh", parent=S_KLEIN, textColor=GRAU))]
    liste_zb = [dict(z, zb_position_min=z["zb_belegung"] * (z.get("stueck") or 0) / 60) for z in liste
                if z.get("zb_belegung") is not None]
    if liste_zb:
        fehlt = (summen or {}).get("zeitbild_fehlt") or ()
        inhalt += [Spacer(1, 5 * mm), CondPageBreak(40 * mm), _p("Zeitbild je Teil in 7 Zeitarten", S_H2),
                   _spalten_tabelle(ZEITBILD, liste_zb, breite, fett=("pos", "zb_belegung")), Spacer(1, 1.5 * mm),
                   _p("1 Laserbearbeitung = Schneiden je Konturklasse, Gravur, 3D-Mehrzeit, Ecken, Anfahrweg, Abfall "
                      "zerteilen, abzüglich gemeinsamer Schnitte (bzw. Schneidzeit von Hand). 2 Einstich = Einstiche × "
                      "Einstechzeit. 3 Positionieren = Anfahren je Kontur und Drehen je Seitenwechsel. 4 Bewegung = "
                      "Leerwege aus der Maschinendynamik. 5 Nebenzeit = Nebenzeit je Teil, Messen, Entnahme, "
                      "Zusatz- und Prüfzeit. 1 bis 5 = Laserzeit netto. 6 Rüsten = Rüsten Maschine, je Abmessung und "
                      "Stangenwechsel, auf die Teile umgelegt. 7 = Summe 1 bis 6."
                      + (" Nicht berücksichtigt, weil das Feld leer ist: "
                         + ", ".join(f"{n} ({f})" for n, f in fehlt) + "." if fehlt else ""),
                      ParagraphStyle("zbh", parent=S_KLEIN, textColor=GRAU))]
    inhalt += _bearbeitungen_abschnitt(bearbeitungen, breite, zweispaltig=True)
    if muster:              # Stangenbild wie in den Werkstattpapieren, auf neuer Seite
        inhalt += [PageBreak()] + _stangenbild(kopf, einst, muster, None if aktuell else
                                               achtung.replace("Kalkulation", "Stangenbild"), zweispaltig=True)
    doc.build(inhalt, canvasmaker=leinwand)


def _bearbeitungen_abschnitt(bearbeitungen, breite, zweispaltig=False):
    """Bearbeitungsliste je Position (Plan X1): jede Kontur mit Klasse, Schnittlänge, Einstichen, Zeit und Kosten
    je Teil, Zeiten ohne eigene Kontur einzeln; Summe = Laserzeit netto bzw. Laser schneiden + Gas je Teil."""
    if not any(liste for _, liste in bearbeitungen or ()):
        return []
    kopf = ["Pos.", "Bearbeitung", "Klasse", "Schnittlänge [mm]", "Einstiche", "Zeit je Teil [s]", "Kosten je Teil [€]"]
    daten = [[Paragraph(f"<b>{t}</b>", S_KOPF7) for t in kopf]]
    summen = []
    for pos, liste in bearbeitungen:
        if not liste:
            continue
        for n, x in enumerate(liste):
            daten.append([_z(pos, 0) if n == 0 else "", _p(x["text"] or x["art"], S_KLEIN), x["klasse"],
                          _z(x["laenge"], 1) if x["laenge"] else "", _z(x["einstiche"], 0) if x["einstiche"] else "",
                          _z(x["s"], 2), _z(x["eur"], 4)])
        summen.append(len(daten))
        if liste:
            daten.append(["", Paragraph(f"<b>Summe Pos. {_z(pos, 0)}</b>", S_KLEIN), "", "", "",
                          Paragraph(f"<b>{_z(sum(x['s'] for x in liste), 2)}</b>", S_KLEIN),
                          Paragraph(f"<b>{_z(sum(x['eur'] for x in liste), 4)}</b>", S_KLEIN)])
    # quer (Kalkulation): auf Seiten mit zwei Spalten, die Liste fließt erst links, dann rechts (PDF-Prüfung
    # 11.12.2026 H7: bei 200 Positionen rund 25 Seiten weniger, Inhalt unverändert)
    zwei = zweispaltig and len(daten) > ZWEI_AB      # kurze Listen bleiben wie bisher unter dem Vorigen
    spalte = (breite - ZWEI_LUECKE) / 2 if zwei else breite
    w = [10 * mm, None, 13 * mm, 15 * mm, 11 * mm, 13 * mm, 15 * mm] if zwei else \
        [12 * mm, None, 16 * mm, 24 * mm, 16 * mm, 22 * mm, 24 * mm]
    w[1] = spalte - sum(x for x in w if x)
    if zwei:                # Zeit und Kosten je Teil steht in der Überschrift
        daten[0] = [Paragraph(f"<b>{t}</b>", ParagraphStyle("kopf7z", parent=S_KOPF7, fontSize=6.5)) for t in
                    ("Pos.", "Bearbeitung", "Klasse", "Schnitt [mm]", "Einst.", "Zeit [s]", "Kosten [€]")]
    t = Table(daten, colWidths=w, repeatRows=1)
    t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 7), ("FONTNAME", (0, 0), (-1, -1), SCHRIFT),
                           ("ALIGN", (3, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LINEBELOW", (0, 0), (-1, 0), 0.5, GRAU), ("TOPPADDING", (0, 0), (-1, -1), 1),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]
                          + [("LINEABOVE", (1, r), (-1, r), 0.3, GRAU) for r in summen]))
    titel = _p("Bearbeitungen je Teil" + (" (Zeit und Kosten je Teil)" if zwei else ""), S_H2)
    vor = [NextPageTemplate("zwei"), PageBreak(), titel] if zwei else [Spacer(1, 5 * mm), CondPageBreak(40 * mm),
                                                                       titel]
    return vor + [t, Spacer(1, 1.5 * mm),
            _p("Zeit einer Kontur = 60 × Schnittlänge / Vorschub ihrer Klasse + Einstiche × (Einstechzeit + Zeit je "
               "Kontur). Zeiten ohne eigene Kontur (Gravur, Ecken, Nebenzeit …) stehen einzeln; „Abgleich“ ist der "
               "Rest gegenüber der Laserzeit (Active Tilt, Rand ohne Einstich, Schneidweg von Hand), nie verteilt. "
               "Summe je Position = Laserzeit netto je Teil. Gewinde, Senken, Flowdrill und Bohren sind "
               "Zusatzarbeiten (€/Stück) und stehen hier nicht.", ParagraphStyle("bh", parent=S_KLEIN, textColor=GRAU))] + \
        ([NextPageTemplate("hoch")] if zwei else [])


# ------------------------------------------------------------------ Nachkalkulation
def _abw_farbe(abweichung, erloes=False):
    """Kosten: mehr als kalkuliert = rot, weniger = grün; Erlös und Deckungsbeitrag umgekehrt."""
    w = round(abweichung or 0, 2)
    if not w:
        return None
    return (GRUEN if w > 0 else ROT) if erloes else (ROT if w > 0 else GRUEN)


def nachkalkulation_pdf(pfad, kopf, v, ist, aktuell=True, einst=None):
    """v = nachkalkulation.vergleich(...), ist = gespeicherte Ist-Werte."""
    nr = kopf.get("nummer") or ""
    doc, leinwand = _dokument(pfad, f"Nachkalkulation {nr}", _fuss(einst, f"Nachkalkulation {nr}"))
    breite = 186 * mm
    angaben = [("Angebot", nr), ("Kunde", kopf.get("kunde")),
               ("Maschine", f"{kopf.get('maschine') or ''} ({_z(v['satz'])} €/h)"), ("erstellt", _erstellt())]
    inhalt = _dok_kopf("Nachkalkulation", kopf, einst, breite, angaben, None if aktuell else
                       "ACHTUNG: Die Optimierung ist veraltet, das Soll passt nicht zum aktuellen Angebot.")
    if ist and ist.get("bemerkung"):
        inhalt += [_p(f"Bemerkung: {ist['bemerkung']}"), Spacer(1, 3 * mm)]
    summe, db = v["summe"], v["db"]
    inhalt += [_kacheln([("Erlös", _z(v["erloes"]["ist"]) + " €"),
                         ("Einzelkosten Ist", _z(summe["ist"]) + " €", _abw_farbe(summe["abweichung"])),
                         ("Abweichung Kosten", _z(summe["abweichung"]) + " €", _abw_farbe(summe["abweichung"])),
                         ("Deckungsbeitrag Ist", _z(db["ist"]) + " €", _abw_farbe(db["abweichung"], True)),
                         ("Deckungsbeitrag Soll", _z(db["soll"]) + " €")], breite),
               Spacer(1, 1.5 * mm),
               _p("Rot = teurer bzw. schlechter als kalkuliert, grün = günstiger bzw. besser.",
                  ParagraphStyle("nl", parent=S_KLEIN, textColor=GRAU)),
               Spacer(1, 3 * mm), _p("Stangen je Gruppe", S_H2)]
    daten = [_kopfzeile(["Profil", "Werkstoff", "Stange [mm]", "Stangen Soll", "Stangen Ist",
                         "€/m Soll", "€/m Ist", "Material Soll [€]", "Material Ist [€]"])]
    stil = []
    for g in v["gruppen"]:
        r = len(daten)
        daten.append([_p(g["profil"], S_FETT), _p(g["werkstoff"]), _z(g["stange"], 0), _z(g["soll"], 0),
                      _z(g["ist"], 0) if g["ist"] is not None else "–", _z(g["meterpreis"]),
                      _z(g["meterpreis_ist"]) if g["meterpreis_ist"] is not None else "–", _z(g["soll_kosten"]),
                      _z(g["ist_kosten"])])
        farbe = _abw_farbe((g["ist_kosten"] or 0) - (g["soll_kosten"] or 0))
        if farbe is not None:
            stil.append(("TEXTCOLOR", (8, r), (8, r), farbe))
    tab = _tabelle(daten, [28 * mm, 26 * mm, 20 * mm, 16 * mm, 16 * mm, 17 * mm, 17 * mm, 23 * mm, 23 * mm],
                   rechts=(2, 3, 4, 5, 6, 7, 8))
    tab.setStyle(TableStyle(stil))
    inhalt += [tab, Spacer(1, 5 * mm), _p("Soll gegen Ist (Einzelkosten ohne Zuschläge und Gewinn)", S_H2)]
    daten = [_kopfzeile(["Kostenart", "Einheit", "Menge Soll", "Menge Ist", "Soll [€]", "Ist [€]", "Abweichung [€]",
                         "Abw. [%]", "erfasst"])]
    # Kostenarten ohne Soll und Ist (z. B. keine Zukaufteile im Angebot) nicht zeigen (Patrick 12.11.2026)
    belegt = [z for z in v["zeilen"] if z["erfasst"] != "nein" or round(z["soll"] or 0, 2) or round(z["ist"] or 0, 2)]
    zeilen = belegt + [v["summe"], v["erloes"], v["db"]]
    n = len(belegt) + 1
    stil = []
    for i, z in enumerate(zeilen):
        r = len(daten)
        daten.append([_p(z["text"]), z["einheit"], _z(z["soll_menge"]) if z["soll_menge"] is not None else "",
                      _z(z["ist_menge"]) if z["ist_menge"] is not None else "", _z(z["soll"]), _z(z["ist"]),
                      _z(z["abweichung"]), _z(z["prozent"], 1) if z["prozent"] is not None else "", z["erfasst"]])
        farbe = _abw_farbe(z["abweichung"], erloes=r > n)
        if farbe is not None:
            stil += [("TEXTCOLOR", (6, r), (7, r), farbe), ("FONT", (6, r), (7, r), FETT, 8.5)]
    tab = _tabelle(daten, [44 * mm, 19 * mm, 18 * mm, 18 * mm, 19 * mm, 19 * mm, 21 * mm, 15 * mm, 13 * mm],
                   rechts=(2, 3, 4, 5, 6, 7), fett_zeilen=(n, n + 2))
    tab.setStyle(TableStyle([("ALIGN", (8, 0), (8, -1), "CENTER")] + stil))
    inhalt += [tab, Spacer(1, 3 * mm),
               _p("Leere Ist-Werte zählen wie kalkuliert (Spalte erfasst = nein). Zeiten werden mit dem Stundensatz der "
                  "Maschine bewertet, Material mit dem EK-Meterpreis × Stangenlänge (leer = Meterpreis laut "
                  "Schnittplan)." + (" Kostenarten ohne Soll und Ist sind ausgeblendet." if len(belegt) < len(v["zeilen"])
                                     else ""), ParagraphStyle("nh", parent=S_KLEIN, textColor=GRAU))]
    if v.get("baugruppen"):      # Schweißbaugruppen: Kennwert-Hinweis und Abweichungsgrund
        daten = [_kopfzeile(["Schweißbaugruppe", "Naht [m]", "Soll [min/m]", "Ist [min/m]", "Abweichungsgrund"])]
        for b in v["baugruppen"]:
            daten.append([_p(b["name"], S_FETT), _z(b["naht_m"]), _z(b["soll_min_m"]) if b["soll_min_m"] else "",
                          _z(b["ist_min_m"]) if b["ist_min_m"] is not None else "–", _p(b["grund"])])
        inhalt += [Spacer(1, 5 * mm), _p("Schweißbaugruppen: Schweißzeit je Meter Naht", S_H2),
                   _tabelle(daten, [50 * mm, 20 * mm, 22 * mm, 22 * mm, 72 * mm], rechts=(1, 2, 3)), Spacer(1, 2 * mm),
                   _p("Hinweis zum Prüfen der Schweiß-Kennwerte; die Stammdaten ändern sich dadurch nicht.",
                      ParagraphStyle("nb", parent=S_KLEIN, textColor=GRAU))]
    doc.build(inhalt, canvasmaker=leinwand)



def angebotsvergleich_pdf(pfad, titel_a, titel_b, zeilen, s, einst=None, schwellen=(0.05, 50.0)):
    """Angebotsvergleich (angebotsvergleich.vergleichen) auf A4 quer: Kennzahlen, größte Abweichungen, Tabelle je
    Position (Differenz B − A, markierte Positionen gelb, nur in einem Angebot grau)."""
    from . import angebotsvergleich as av
    titel = "Angebotsvergleich"
    doc, leinwand = _dokument(pfad, titel, _fuss(einst, f"{titel}: {titel_a} gegen {titel_b}"), quer=True)
    breite = 273 * mm
    inhalt = _dok_kopf(titel, {}, einst, breite, angaben=[("A", titel_a), ("B", titel_b), ("erstellt", _erstellt())])

    def farbe(x):
        return None if not x or abs(x) < 0.005 else (ROT if x > 0 else GRUEN)
    inhalt += [_kacheln([("Summe A (zugeordnet)", av.euro(s["paar_a"]) + " €"),
                         ("Summe B auf Mengen von A", av.euro(s["paar_b"]) + " €"),
                         ("Differenz B − A", f"{av.euro(s['diff'], True)} € ({av.prozent(s['anteil'])})",
                          farbe(s["diff"])),
                         ("B teurer / günstiger / gleich", f"{s['teurer']} / {s['guenstiger']} / {s['gleich']}"),
                         ("nur in A / nur in B", f"{s['nur_a']} / {s['nur_b']}")], breite),
               Spacer(1, 2 * mm), _p(av.ergebnis_text(s), S_FETT)]
    anteil, eur = schwellen
    teile = [t for t in (f"ab {av.prozent(anteil, False)} im Stückpreis" if anteil else "",
                         f"ab {av.euro(eur)} € je Position" if eur else "") if t]
    inhalt.append(_p(f"Summe laut Datei: A {av.euro(s['summe_a'])} €, B {av.euro(s['summe_b_datei'])} €. "
                     "Mengen verschieden: verglichen wird der Stückpreis, B wird auf die Mengen von A hochgerechnet. "
                     "Gelb markiert " + (" oder ".join(teile) or "nichts") + "; grau = nur in einem Angebot.",
                     ParagraphStyle("vh", parent=S_KLEIN, textColor=GRAU)))
    if s["groesste"]:
        inhalt += [Spacer(1, 3 * mm), _p("Größte Abweichungen", S_H2)]
        daten = [_kopfzeile(["Artikel / Bezeichnung", "Stückpreis A [€]", "Stückpreis B [€]", "Differenz [%]",
                             "Differenz Gesamt [€]"])]
        stil = []
        for z in s["groesste"]:
            r = len(daten)
            daten.append([_p(av.kennung(z)), av.euro(z["stk_a"]), av.euro(z["stk_b"]), av.prozent(z["anteil"]),
                          av.euro(z["diff_ges"], True)])
            f = farbe(z["diff_ges"])
            if f is not None:
                stil.append(("TEXTCOLOR", (3, r), (4, r), f))
        tab = _tabelle(daten, [137 * mm, 34 * mm, 34 * mm, 30 * mm, 38 * mm], rechts=(1, 2, 3, 4))
        tab.setStyle(TableStyle(stil))
        inhalt.append(tab)
    inhalt += [Spacer(1, 4 * mm), _p("Alle Positionen", S_H2)]
    daten = [_kopfzeile(["Pos. A", "Pos. B", "Artikel / Bezeichnung", "Zuordnung", "Menge A", "Menge B",
                         "Stück A [€]", "Stück B [€]", "Diff. Stück [€]", "Diff. [%]", "Gesamt A [€]",
                         "Gesamt B [€]", "Diff. Gesamt [€]", "Hinweise"])]
    stil = []
    for z in zeilen:
        a, b = z["a"] or {}, z["b"] or {}
        r = len(daten)
        daten.append([a.get("pos", ""), b.get("pos", ""), _p(av.kennung(z), S_ZELLE), z["zuordnung"],
                      av._t(z.get("menge_a")), av._t(z.get("menge_b")), av.euro(z.get("stk_a")),
                      av.euro(z.get("stk_b")), av.euro(z.get("diff_stk"), True), av.prozent(z.get("anteil")),
                      av.euro(z.get("ges_a")), av.euro(z.get("ges_b")), av.euro(z.get("diff_ges"), True),
                      _p("; ".join(z["hinweise"]), S_KLEIN)])
        if z["markiert"]:
            stil.append(("BACKGROUND", (0, r), (-1, r),
                         colors.HexColor(design.Z_GRAU_STANGE if z["art"] != "paar" else "#FFF2CC")))
        f = farbe(z.get("diff_stk"))
        if f is not None:
            stil += [("TEXTCOLOR", (8, r), (9, r), f), ("TEXTCOLOR", (12, r), (12, r), f)]
    tab = _tabelle(daten, [11 * mm, 11 * mm, 52 * mm, 20 * mm, 13 * mm, 13 * mm, 17 * mm, 17 * mm, 17 * mm,
                           15 * mm, 19 * mm, 19 * mm, 20 * mm, 29 * mm], rechts=tuple(range(4, 13)), zebra=False)
    tab.setStyle(TableStyle(stil))
    inhalt.append(tab)
    doc.build(inhalt, canvasmaker=leinwand)

# ------------------------------------------------------------------ Palettenbegleitschein
PS_LINIE = colors.HexColor(design.RAHMEN)          # Palettenschein in den Farben des Designsystems (12.11.2026)
PS_FLAECHE = colors.HexColor(design.FLAECHE)
PS_BLAU = BLAU
PS_TINTE = TINTE
PS_GRAU = GRAU
HINWEIS_SCHRIFT = {"normal": 11, "klein": 9.5, "sehr klein": 8.5, "zu lang": 8, "leer": 11}


def _datum_text(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%d.%m.%Y") if iso else ""
    except ValueError:
        return str(iso)


def _passend(text, schrift, groesse, breite, mindest=6):
    """Schriftgröße, mit der text in breite passt (höchstens groesse, mindestens mindest)."""
    from reportlab.pdfbase.pdfmetrics import stringWidth
    while groesse > mindest and stringWidth(text, schrift, groesse) > breite:
        groesse -= 0.5
    return groesse


class PalettenscheinSeite(Flowable):
    """Ein Palettenbegleitschein (A4 quer, ganze Seite) wie im Tool v97: Logo und Titel, Auftrag mit Kunde und
    Bestellnummer, Lieferdatum, Paletten gesamt und Palette x / n, Arbeitsschritte zum Abhaken je Gruppe, Inhalt
    dieser Palette (aus der Packliste), Auftragsstatus, Hinweis, Stück auf Palette, Bearbeiter und Datum.
    s = ein Eintrag aus palettenschein.seiten."""

    def __init__(self, s, einst=None, kunde=False):
        super().__init__()
        self.s, self.einst, self.kunde = s, einst or {}, kunde

    def wrap(self, breite, hoehe):
        self.b, self.h = breite, min(hoehe, 183 * mm)
        return self.b, self.h

    # ---------------------------------------------------- Zeichenhilfen
    def _box(self, x, oben, w, h, titel, flaeche=False, titel_gr=9):
        c = self.canv
        y = oben - h
        c.setStrokeColor(PS_LINIE)
        c.setLineWidth(0.8)
        c.setFillColor(PS_FLAECHE if flaeche else colors.white)
        c.roundRect(x, y, w, h, 2.2 * mm, stroke=1, fill=1)
        band = 7.5 * mm
        c.setFillColor(PS_BLAU)
        c.rect(x + 0.4, oben - band, 2.6 * mm, band - 0.6, stroke=0, fill=1)
        c.setStrokeColor(PS_LINIE)
        c.line(x, oben - band, x + w, oben - band)
        c.setFillColor(PS_BLAU)
        c.setFont(FETT, titel_gr)
        c.drawString(x + 6 * mm, oben - band + 2.4 * mm, titel.upper())
        return oben - band

    def _kaestchen(self, x, y, g=3.6 * mm):
        c = self.canv
        c.setStrokeColor(colors.HexColor("#404040"))
        c.setLineWidth(0.8)
        c.rect(x, y, g, g, stroke=1, fill=0)

    def _text(self, x, y, text, schrift=SCHRIFT, gr=10, farbe=PS_TINTE, breite=None, mitte=False, rechts=False,
              mindest=6):
        c = self.canv
        if breite:
            gr = _passend(text, schrift, gr, breite, mindest)
            text = _kuerzen(text, schrift, gr, breite)      # auch in der kleinsten Schrift zu lang: nicht überlappen
        c.setFont(schrift, gr)
        c.setFillColor(farbe)
        (c.drawCentredString if mitte else c.drawRightString if rechts else c.drawString)(x, y, text)
        return gr

    # ---------------------------------------------------- Seite
    def draw(self):
        if self.kunde:
            return self._kundenschein()
        from reportlab.lib.utils import simpleSplit
        s, c, W, H = self.s, self.canv, self.b, self.h
        luecke = 3 * mm
        oben = H
        # Kopf: Logo links, Titel
        kopf_h = 22 * mm
        c.setStrokeColor(PS_LINIE)
        c.setFillColor(colors.white)
        c.roundRect(0, oben - kopf_h, W, kopf_h, 2.2 * mm, stroke=1, fill=1)
        c.setStrokeColor(PS_BLAU)
        c.setLineWidth(1.5)
        c.line(1.5 * mm, oben - kopf_h, W - 1.5 * mm, oben - kopf_h)
        logo = logo_bild(self.einst, 70 * mm, 16 * mm)
        if logo is not None:
            logo.drawOn(c, 6 * mm, oben - kopf_h + (kopf_h - logo.drawHeight) / 2)
        self._text(W * 0.62, oben - kopf_h / 2 - 3 * mm, "PALETTENBEGLEITSCHEIN", FETT, 22, mitte=True)
        oben -= kopf_h + luecke
        # Zeile 1: Auftrag, Lieferdatum, Paletten
        z1 = 31 * mm
        w_a, w_l = W * 0.39, W * 0.28
        w_p = W - w_a - w_l - 2 * luecke
        y = self._box(0, oben, w_a, z1, "Auftragsnummer", True)
        self._text(6 * mm, y - 10 * mm, s.get("auftrag") or "", FETT, 22, breite=w_a - 12 * mm)
        self._text(6 * mm, y - 15.5 * mm, f"Kunde: {s.get('kunde') or ''}", FETT, 9.5, PS_GRAU, breite=w_a - 12 * mm)
        if s.get("bestellnummer"):
            self._text(6 * mm, y - 20 * mm, f"Bestellnummer: {s['bestellnummer']}", FETT, 8.5, PS_GRAU,
                       breite=w_a - 12 * mm)
        x = w_a + luecke
        y = self._box(x, oben, w_l, z1, "Lieferdatum ab Werk", True)
        self._text(x + w_l / 2, y - 13 * mm, _datum_text(s.get("lieferdatum")) or "–", FETT, 22, mitte=True)
        x += w_l + luecke
        halb = w_p / 2
        y = self._box(x, oben, halb, z1, "Paletten gesamt", True, 8)
        self._box(x + halb, oben, w_p - halb, z1, "Palette", True, 8)
        gesamt = s.get("gesamt")
        self._text(x + halb / 2, y - 13 * mm, str(gesamt) if gesamt else "", FETT, 22, mitte=True)
        self._text(x + halb + (w_p - halb) / 2, y - 13 * mm, f"{s['nr']} / {gesamt}" if s.get("nr") else "", FETT, 22,
                   PS_BLAU, mitte=True)
        self._text(x + halb - 3 * mm, oben - z1 + 2.5 * mm, "GESAMT", FETT, 6, PS_GRAU, rechts=True)
        self._text(x + w_p - 3 * mm, oben - z1 + 2.5 * mm, "AKTUELL", FETT, 6, PS_GRAU, rechts=True)
        oben -= z1 + luecke
        # Zeile 3 (unten) zuerst festlegen, Zeile 2 nimmt den Rest
        z3 = 40 * mm
        z2 = oben - z3 - luecke
        inhalt = s.get("inhalt") or []
        w_s = W * 0.25
        w_i = W * 0.27 if inhalt else 0
        w_ar = W - w_s - w_i - (2 if inhalt else 1) * luecke
        # Arbeitsschritte
        y = self._box(0, oben, w_ar, z2, "Arbeitsschritte")
        gruppen = [(g, liste) for g, liste in (s.get("arbeiten") or {}).items() if liste]
        if not gruppen:
            self._text(6 * mm, y - 8 * mm, "Keine Arbeitsschritte ausgewählt", SCHRIFT, 9, PS_GRAU)
        else:
            frei = y - (oben - z2) - 12 * mm
            for zeile_h, gr in ((5.6 * mm, 10), (4.6 * mm, 8.5), (3.9 * mm, 7.5), (3.4 * mm, 6.5)):
                je_spalte = max(1, int(frei // zeile_h))
                spalten = sum(-(-len(liste) // je_spalte) for _, liste in gruppen)
                sw = min((w_ar - 8 * mm) / spalten, 62 * mm)
                if sw >= 30 * mm or gr == 6.5:
                    break
            xs = 4 * mm
            for g, liste in gruppen:
                n = -(-len(liste) // je_spalte)
                gw = sw * n - 2 * mm
                c.setStrokeColor(PS_TINTE)
                c.setLineWidth(0.6)
                self._text(xs, y - 5.5 * mm, g.upper(), FETT, gr, breite=gw)
                c.line(xs, y - 6.8 * mm, xs + gw, y - 6.8 * mm)
                for i, schritt in enumerate(liste):
                    sp, zl = divmod(i, je_spalte)
                    xx = xs + sp * sw
                    yy = y - 6.8 * mm - (zl + 1) * zeile_h
                    k = min(3.6 * mm, zeile_h * 0.7)
                    self._kaestchen(xx, yy, k)
                    self._text(xx + k + 1.6 * mm, yy + 0.4 * mm, schritt, SCHRIFT, gr, breite=sw - k - 3 * mm)
                xs += sw * n
        x = w_ar + luecke
        # Inhalt dieser Palette
        if inhalt:
            y = self._box(x, oben, w_i, z2, "Inhalt dieser Palette")
            gr, zh = 8.5, 4.4 * mm
            self._text(x + 4 * mm, y - 5 * mm, "Pos.", FETT, 7.5, PS_GRAU)
            self._text(x + 14 * mm, y - 5 * mm, "Artikel / Bezeichnung", FETT, 7.5, PS_GRAU)
            self._text(x + w_i - 4 * mm, y - 5 * mm, "Stück", FETT, 7.5, PS_GRAU, rechts=True)
            platz = int((y - 6.5 * mm - (oben - z2) - 9 * mm) // zh)
            zeigen = inhalt if len(inhalt) <= platz else inhalt[:max(1, platz - 1)]
            yy = y - 6.5 * mm
            for pos, artikel, bez, n in zeigen:
                yy -= zh
                self._text(x + 4 * mm, yy, str(pos if pos is not None else ""), FETT, gr)
                text = " · ".join(t for t in (artikel, bez) if t) or "–"
                self._text(x + 14 * mm, yy, text, SCHRIFT, gr, breite=w_i - 30 * mm, mindest=7)
                self._text(x + w_i - 4 * mm, yy, zahl_als_text(n, 0), FETT, gr, rechts=True)
            if len(zeigen) < len(inhalt):
                yy -= zh
                self._text(x + 14 * mm, yy, f"… und {len(inhalt) - len(zeigen)} weitere Positionen", SCHRIFT, gr,
                           PS_GRAU)
            unten = oben - z2 + 3 * mm
            c.setStrokeColor(PS_LINIE)
            c.line(x + 3 * mm, unten + 4.5 * mm, x + w_i - 3 * mm, unten + 4.5 * mm)
            summe = f"{zahl_als_text(s.get('stueck') or 0, 0)} Stück"
            if s.get("gewicht"):
                summe += f" · ca. {zahl_als_text(s['gewicht'], 0)} kg brutto"
            if s.get("lht"):
                summe += f" · {s['lht']}"
            self._text(x + 4 * mm, unten, summe, FETT, 8, breite=w_i - 8 * mm)
            x += w_i + luecke
        # Auftragsstatus
        y = self._box(x, oben, W - x, z2, "Auftragsstatus")
        if s.get("status"):
            yy = y - 2 * mm
            for st in s["status"]:
                yy -= 7 * mm
                self._kaestchen(x + 5 * mm, yy - 0.6 * mm, 4.2 * mm)
                self._text(x + 12 * mm, yy, st, FETT if st == "Versendet" else SCHRIFT, 10.5,
                           PS_BLAU if st == "Versendet" else PS_TINTE, breite=W - x - 16 * mm)
        else:
            self._text(x + 6 * mm, y - 8 * mm, "Kein Status ausgewählt", SCHRIFT, 9, PS_GRAU)
        oben -= z2 + luecke
        # Zeile 3: Hinweis, Stück auf Palette, Bearbeiter, Datum
        w_h, w_st, w_b = W * 0.4, W * 0.18, W * 0.18
        w_d = W - w_h - w_st - w_b - 3 * luecke
        y = self._box(0, oben, w_h, z3, "Hinweis")
        stufe = palettenschein_stufe(s.get("hinweis"))
        gr = HINWEIS_SCHRIFT[stufe]
        zeilen = []
        for absatz in str(s.get("hinweis") or "").split("\n"):
            zeilen += simpleSplit(absatz, SCHRIFT, gr, w_h - 12 * mm) or [""]
        platz = int((y - (oben - z3) - 4 * mm) // (gr * 1.25))
        c.setFont(SCHRIFT, gr)
        c.setFillColor(PS_TINTE)
        for i, z in enumerate(zeilen[:platz]):
            c.drawString(6 * mm, y - 6 * mm - i * gr * 1.25, z)
        x = w_h + luecke
        einzel = s.get("gesamt") == 1 and s.get("stueck") is not None
        y = self._box(x, oben, w_st, z3, "Stückzahl auf Palette" if einzel else "Stück auf Palette", titel_gr=7.5)
        if s.get("stueck") is not None:
            self._text(x + w_st / 2, y - 14 * mm, zahl_als_text(s["stueck"], 0), FETT, 24, mitte=True)
            self._text(x + w_st / 2, y - 19.5 * mm, "STÜCK", FETT, 8, PS_GRAU, mitte=True)
        else:
            for i, t in enumerate(simpleSplit("Stück werden beim Packen ergänzt", FETT, 8, w_st - 8 * mm)):
                self._text(x + w_st / 2, y - 6 * mm - i * 10, t, FETT, 8, PS_GRAU, mitte=True)
            c.setStrokeColor(PS_TINTE)
            c.line(x + 4 * mm, oben - z3 + 10 * mm, x + w_st - 4 * mm, oben - z3 + 10 * mm)
        if s.get("auftragsmenge"):
            self._text(x + w_st / 2, oben - z3 + 3.5 * mm, f"Auftragsmenge: {zahl_als_text(s['auftragsmenge'], 0)} Stück",
                       FETT, 6.5, PS_GRAU, mitte=True, breite=w_st - 6 * mm)
        x += w_st + luecke
        self._box(x, oben, w_b, z3, "Bearbeiter")
        c.setStrokeColor(PS_TINTE)
        c.line(x + 5 * mm, oben - z3 + 12 * mm, x + w_b - 5 * mm, oben - z3 + 12 * mm)
        x += w_b + luecke
        y = self._box(x, oben, w_d, z3, "Datum")
        self._text(x + 6 * mm, y - 8 * mm, _datum_text(s.get("datum")), FETT, 11)
        c.setStrokeColor(PS_TINTE)
        c.line(x + 5 * mm, oben - z3 + 12 * mm, x + w_d - 5 * mm, oben - z3 + 12 * mm)
        meta = f"Auftrag {s.get('auftrag') or ''}" + (f" · Palette {s['nr']} / {s['gesamt']}" if s.get("nr") else "")
        self._text(x + 6 * mm, oben - z3 + 4 * mm, meta, FETT, 6.5, PS_GRAU, breite=w_d - 10 * mm)


    def _kundenschein(self):
        """Palettenschein für den Kunden (Patrick 13.11.2026): nur, was der Empfänger braucht – Absender, Empfänger,
        Bestellnummer, Lieferdatum, Palette x / n, Inhalt mit Stück und Gewicht. Ohne Arbeitsschritte,
        Auftragsstatus, Hinweis und Bearbeiter (die bleiben auf dem Abhakzettel der Halle)."""
        s, c, W, H = self.s, self.canv, self.b, self.h
        luecke = 3 * mm
        oben = H
        kopf_h = 22 * mm
        c.setStrokeColor(PS_LINIE)
        c.setFillColor(colors.white)
        c.roundRect(0, oben - kopf_h, W, kopf_h, 2.2 * mm, stroke=1, fill=1)
        c.setStrokeColor(PS_BLAU)
        c.setLineWidth(1.5)
        c.line(1.5 * mm, oben - kopf_h, W - 1.5 * mm, oben - kopf_h)
        logo = logo_bild(self.einst, 70 * mm, 16 * mm)
        if logo is not None:
            logo.drawOn(c, 6 * mm, oben - kopf_h + (kopf_h - logo.drawHeight) / 2)
        else:
            self._text(6 * mm, oben - kopf_h / 2 - 2 * mm, self.einst.get("briefkopf_1") or "", FETT, 13,
                       breite=80 * mm)
        self._text(W * 0.62, oben - kopf_h / 2 - 3 * mm, "PALETTENSCHEIN", FETT, 22, mitte=True)
        oben -= kopf_h + luecke
        # Zeile 1: Empfänger mit Bestellnummer, Lieferdatum, Palette
        z1 = 34 * mm
        w_e, w_l = W * 0.5, W * 0.22
        w_p = W - w_e - w_l - 2 * luecke
        y = self._box(0, oben, w_e, z1, "Empfänger", True)
        self._text(6 * mm, y - 10 * mm, s.get("kunde") or "", FETT, 20, breite=w_e - 12 * mm)
        zeilen = [t for t in (f"Ihre Bestellung: {s['bestellnummer']}" if s.get("bestellnummer") else "",
                              f"Unser Auftrag: {s.get('auftrag') or ''}") if t]
        for i, t in enumerate(zeilen):
            self._text(6 * mm, y - 16.5 * mm - i * 5 * mm, t, FETT, 10, PS_GRAU, breite=w_e - 12 * mm)
        x = w_e + luecke
        y = self._box(x, oben, w_l, z1, "Lieferdatum", True)
        self._text(x + w_l / 2, y - 14 * mm, _datum_text(s.get("lieferdatum")) or "–", FETT, 20, mitte=True,
                   breite=w_l - 8 * mm)
        x += w_l + luecke
        y = self._box(x, oben, w_p, z1, "Palette", True)
        gesamt = s.get("gesamt")
        self._text(x + w_p / 2, y - 14 * mm, f"{s['nr']} / {gesamt}" if s.get("nr") else "", FETT, 26, PS_BLAU,
                   mitte=True)
        oben -= z1 + luecke
        # Zeile 3 (unten): Stück, Gewicht, Absender
        z3 = 30 * mm
        z2 = oben - z3 - luecke
        inhalt = s.get("inhalt") or []
        y = self._box(0, oben, W, z2, "Inhalt dieser Palette")
        if inhalt:
            gr, zh = 11, 6.2 * mm
            spalten = (4 * mm, 24 * mm, 78 * mm)
            for xx, t in zip(spalten, ("Pos.", "Artikelnummer", "Bezeichnung")):
                self._text(xx, y - 6 * mm, t, FETT, 8.5, PS_GRAU)
            self._text(W - 6 * mm, y - 6 * mm, "Stück", FETT, 8.5, PS_GRAU, rechts=True)
            platz = int((y - 8 * mm - (oben - z2) - 4 * mm) // zh)
            zeigen = inhalt if len(inhalt) <= platz else inhalt[:max(1, platz - 1)]
            yy = y - 8 * mm
            for pos, artikel, bez, n in zeigen:
                yy -= zh
                c.setStrokeColor(PS_LINIE)
                c.setLineWidth(0.5)
                c.line(4 * mm, yy + zh - 1.6 * mm, W - 4 * mm, yy + zh - 1.6 * mm)
                self._text(spalten[0], yy, str(pos if pos is not None else ""), FETT, gr)
                self._text(spalten[1], yy, artikel or "", SCHRIFT, gr, breite=spalten[2] - spalten[1] - 3 * mm,
                           mindest=7)
                self._text(spalten[2], yy, bez or "", SCHRIFT, gr, breite=W - spalten[2] - 30 * mm, mindest=7)
                self._text(W - 6 * mm, yy, zahl_als_text(n, 0), FETT, gr, rechts=True)
            if len(zeigen) < len(inhalt):
                yy -= zh
                self._text(spalten[1], yy, f"… und {len(inhalt) - len(zeigen)} weitere Positionen", SCHRIFT, gr,
                           PS_GRAU)
        else:
            self._text(6 * mm, y - 9 * mm, "Positionen siehe Lieferschein", SCHRIFT, 11, PS_GRAU)
        oben -= z2 + luecke
        w_st, w_g = W * 0.22, W * 0.22
        y = self._box(0, oben, w_st, z3, "Stück auf Palette")
        if s.get("stueck") is not None:
            self._text(w_st / 2, y - 13 * mm, zahl_als_text(s["stueck"], 0), FETT, 24, mitte=True)
        else:
            c.setStrokeColor(PS_TINTE)
            c.line(5 * mm, oben - z3 + 8 * mm, w_st - 5 * mm, oben - z3 + 8 * mm)
        x = w_st + luecke
        y = self._box(x, oben, w_g, z3, "Gewicht brutto")
        if s.get("gewicht"):
            self._text(x + w_g / 2, y - 13 * mm, f"ca. {zahl_als_text(s['gewicht'], 0)} kg", FETT, 20, mitte=True,
                       breite=w_g - 8 * mm)
        else:
            c.setStrokeColor(PS_TINTE)
            c.line(x + 5 * mm, oben - z3 + 8 * mm, x + w_g - 5 * mm, oben - z3 + 8 * mm)
        if s.get("lht"):
            self._text(x + w_g / 2, oben - z3 + 3.5 * mm, s["lht"], FETT, 7.5, PS_GRAU, mitte=True,
                       breite=w_g - 6 * mm)
        x += w_g + luecke
        y = self._box(x, oben, W - x, z3, "Absender")
        absender = [self.einst.get(f"briefkopf_{i}") or "" for i in range(1, 4)]
        for i, t in enumerate(t for t in absender if t):
            self._text(x + 6 * mm, y - 6 * mm - i * 5 * mm, t, FETT if i == 0 else SCHRIFT, 10 if i == 0 else 9,
                       breite=W - x - 12 * mm)


def palettenschein_stufe(text):
    from .palettenschein import hinweis_stufe
    return hinweis_stufe(text)


def palettenschein_inhalt(seiten, einst=None, kunde=False):
    """Flowables: je Schein eine Seite (für ein Dokument mit Vorlage 'quer'); kunde = Kundenschein."""
    out = []
    for i, s in enumerate(seiten):
        if i:
            out.append(PageBreak())
        out.append(PalettenscheinSeite(s, einst, kunde))
    return out


def palettenschein_pdf(pfad, seiten, einst=None, titel=None, kunde=False):
    """Palettenbegleitscheine als PDF (A4 quer, je Palette eine Seite; seiten aus palettenschein.seiten, auch von
    mehreren Aufträgen hintereinander). kunde = Palettenschein für den Kunden ohne interne Felder."""
    nr = titel or (seiten[0].get("auftrag") if seiten else "")
    name = "Palettenschein" if kunde else "Palettenbegleitschein"
    doc, leinwand = _dokument(pfad, f"{name} {nr}", _fuss(einst, f"{name} {nr}"), quer=True)
    doc.build(palettenschein_inhalt(seiten, einst, kunde) or [_p("Keine Palettenscheine.", S_FETT)],
              canvasmaker=leinwand)


def verladeliste_pdf(pfad, zeilen, einst=None, titel="Verladeliste"):
    """Liste der gewählten Aufträge zum Verladen: [{auftrag, kunde, bestellnummer, lieferdatum, paletten, stueck,
    gewicht, stand}]."""
    doc, leinwand = _dokument(pfad, titel, _fuss(einst, titel), quer=True)
    breite = 273 * mm
    inhalt = _dok_kopf(titel, {}, einst, breite, angaben=[("erstellt", _erstellt()), ("Aufträge", str(len(zeilen)))])
    daten = [_kopfzeile(["Auftrag", "Kunde", "Bestellnummer", "Lieferdatum", "Paletten", "Stück", "Gewicht [kg]",
                         "Stand", "verladen"])]
    for z in zeilen:
        daten.append([_p(z.get("auftrag"), S_FETT), _p(z.get("kunde")), _p(z.get("bestellnummer")),
                      _datum_text(z.get("lieferdatum")), _z(z.get("paletten"), 0), _z(z.get("stueck"), 0),
                      _z(z.get("gewicht"), 0), _p(z.get("stand"), S_KLEIN), Kaestchen()])
    tab = _tabelle(daten, [30 * mm, 62 * mm, 36 * mm, 24 * mm, 18 * mm, 18 * mm, 24 * mm, 41 * mm, 20 * mm],
                   rechts=(4, 5, 6))
    tab.setStyle(TableStyle([("ALIGN", (8, 0), (8, -1), "CENTER")]))
    summe = sum(z.get("paletten") or 0 for z in zeilen)
    inhalt += [tab, Spacer(1, 3 * mm), _p(f"Paletten gesamt: {summe}", S_FETT)]
    doc.build(inhalt, canvasmaker=leinwand)


# ------------------------------------------------------------------ Materialanfrage (13.11.2026)
def materialanfrage_pdf(pfad, kopf, lieferant, zeilen, k, einst=None, extra=None):
    """Materialliste einer Anfrage an einen Lieferanten (Anhang der E-Mail, Materialanfragen über Outlook F3a):
    Kopf mit Anfrage, Projekt, Datum, Liefertermin und Gültigkeit, Tabelle Menge | Material | Angaben. zeilen =
    Zeilen der Anfrage mit 'menge' (Stangen bzw. Stück)."""
    from . import materialanfrage as ma, materialanfragen as mv
    einst, extra = einst or {}, extra or {}
    kenn = next((m.group(0) for m in mv.KENNUNG.finditer(extra.get("betreff") or "")), None)
    titel = "Materialanfrage" + (f" {kenn[3:]}" if kenn else "")
    doc, leinwand = _dokument(pfad, titel, _fuss(einst, titel))
    breite = 186 * mm
    inhalt = _dok_kopf(titel, kopf, einst, breite, angaben=[
        ("an", lieferant if lieferant != ma.OHNE_LIEFERANT else ""), ("Projekt", mv.projekt(kopf)),
        ("Datum", datetime.date.today().strftime("%d.%m.%Y")), ("Liefertermin", extra.get("liefertermin")),
        ("Angebot gültig bis", extra.get("gueltig"))])
    daten = [_kopfzeile(["Menge", "Material", "Angaben"])]
    for z in zeilen:
        n = z.get("menge") or z.get("stangen")
        if z.get("art") == "zukauf":
            menge = f"{_z(n, 0 if float(n).is_integer() else 2)} {z.get('einheit') or 'Stück'}"
            material = mv.zukauf_text(z, n).split(" ", 2)[-1]
            angaben = [mv.artikel_text(z)]
        else:
            menge = f"{_z(n, 0)} {'Stange' if n == 1 else 'Stangen'}"
            material = ma.zeile_text(z, k, n).split(" ", 2)[-1]
            angaben = [ma.zuschnitt_text(z), ma.naht_text(z), z.get("anforderungen"), ma.ek_text(z)]
        daten.append([_p(menge, S_FETT), _p(material), _p("<br/>".join(t for t in angaben if t), S_KLEIN)])
    inhalt.append(_tabelle(daten, [28 * mm, 98 * mm, 60 * mm]))
    if (extra.get("info") or "").strip():
        inhalt += [Spacer(1, 4 * mm), _p(extra["info"].strip())]
    inhalt += [Spacer(1, 4 * mm), _p("Bitte geben Sie in Ihrem Angebot Preis, Lieferzeit und die Kennung der Anfrage an.",
                                     S_KLEIN)]
    doc.build(inhalt, canvasmaker=leinwand)
    return pfad
