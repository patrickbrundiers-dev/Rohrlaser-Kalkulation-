"""Arbeitsgänge je Position als Kürzel und Detailbereich unter der Positionsliste (UI-Modernisierung U4, Patrick
12./13.11.2026, Konzeptbild „Oberfläche Rohrlaser-Kalkulation“).

Spalte „Arbeitsgänge“: je Arbeitsgang ein kleines Kürzel (P Programmieren, L Laser, G Gewinde, E Entgraten …), blau
wenn gerechnet, gelb wenn nur vorgeschlagen oder zu prüfen; der Tooltip nennt alle Namen. Detailbereich: für die
gewählte Position die Arbeitsgänge ausgeschrieben, Material und Preis je Teil. Alles nur Anzeige aus den Werten,
die das Programm ohnehin rechnet (arbeitsgaenge.position, rechnen.kalkulation); die Rechnung ändert sich nicht.
"""
from html import escape

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget

from . import design
from . import ek_anzeige
from . import arbeitsgaenge as ag
from . import stil

GERECHNET, VORSCHLAG, PRUEFEN = "gerechnet", "vorschlag", "pruefen"
DETAIL_RECHTS_AB = 1400         # Breite der Positionsseite (px), ab der das Detailpanel rechts neben der Liste steht
DETAIL_RECHTS_BREITE = 340

# (Wortanfang klein, Kürzel); sonst der erste Buchstabe des Namens
KUERZEL = (("programm", "P"), ("laser", "L"), ("gewinde", "G"), ("entgrat", "E"), ("säg", "S"), ("saeg", "S"),
           ("bieg", "B"), ("kant", "K"), ("schweiß", "W"), ("schweiss", "W"), ("zukauf", "Z"), ("strahl", "St"),
           ("pulver", "Pb"), ("verzink", "V"), ("lack", "La"), ("senk", "Se"), ("flowdrill", "F"), ("bohr", "Bo"),
           ("richt", "R"), ("wasch", "Wa"), ("verpack", "Vp"))

# Farben (Text, Fläche) je Art; Dunkelmodus über stil.farbe
FARBEN = {GERECHNET: (design.AKZENT, design.BLAU_FLAECHE), VORSCHLAG: (design.GELB_TEXT, design.GELB_FLAECHE), PRUEFEN: (design.GELB_TEXT, design.GELB_FLAECHE)}


def kuerzel(name):
    n = (name or "").strip().lower()
    for anfang, k in KUERZEL:
        if n.startswith(anfang) or f" {anfang}" in n:
            return k
    return (name or "?").strip()[:1].upper() or "?"


def _zeit(sekunden):
    if not sekunden:
        return ""
    return f"{sekunden:.1f} s".replace(".", ",") if sekunden < 60 else f"{sekunden / 60:.0f} min"


def eintraege(zeilen, prog_min=None, laser_s=None):
    """Arbeitsgänge einer Position für Spalte und Detailbereich: [dict(kuerzel, name, text, art)].

    zeilen: arbeitsgaenge.position(...) dieser Position; prog_min: Programmierzeit [min] (vorn als P, wenn > 0);
    laser_s: Schneidzeit je Teil [s] (am Laser-Eintrag). Abgelehnte Vorschläge fehlen, mehrere Gewinde werden ein
    Kürzel G mit allen Größen."""
    out = []
    if prog_min:
        out.append(dict(kuerzel="P", name="Programmieren", text=f"Programmieren {prog_min:.0f} min", art=GERECHNET))
    gewinde = []
    for z in zeilen or ():
        status = z.get("status")
        if status == ag.ABGELEHNT:
            continue
        art = GERECHNET if status in (ag.IM_ANGEBOT, ag.AUTOMATISCH) else PRUEFEN if status == ag.ZU_PRUEFEN \
            else VORSCHLAG
        name = z.get("name") or z.get("arbeitsgang") or ""
        if name.startswith("Gewinde "):
            gewinde.append((name[len("Gewinde "):], art, z.get("menge")))
            continue
        text = z.get("arbeitsgang") or name
        if name == "Laser schneiden" and laser_s:
            text = f"Laser {_zeit(laser_s)}"
        if art == VORSCHLAG:
            text += " · Vorschlag"
        elif art == PRUEFEN:
            text += " · prüfen"
        out.append(dict(kuerzel=kuerzel(name), name=name, text=text, art=art))
    if gewinde:
        art = GERECHNET if all(a == GERECHNET for _, a, _ in gewinde) else PRUEFEN
        teile = ", ".join((f"{m:.0f}× " if m and m > 1 else "") + g for g, _, m in gewinde)
        out.append(dict(kuerzel="G", name="Gewinde", text=f"Gewinde {teile}" + (" · prüfen" if art == PRUEFEN else ""),
                        art=art))
    return out


def tooltip(liste):
    if not liste:
        return "Keine Arbeitsgänge"
    zeichen = {GERECHNET: "✓", VORSCHLAG: "?", PRUEFEN: "!"}
    return "\n".join(f"{zeichen[e['art']]} {e['kuerzel']}: {e['text']}" for e in liste) + \
        "\n✓ wird gerechnet · ? Vorschlag, noch nicht gerechnet · ! zu prüfen"


class ArbeitsgangDelegate(QStyledItemDelegate):
    """Zeichnet die Kürzel der Spalte „Arbeitsgänge“ als kleine Kästchen (Daten: UserRole = eintraege(...))."""

    ABSTAND, RAND = 3, 4

    def _font(self, option):
        f = QFont(option.font)
        f.setPointSizeF(max(6.5, f.pointSizeF() * 0.8))
        f.setBold(True)
        return f

    def paint(self, painter, option, index):
        self.initStyleOption(option, index)
        option.text = ""
        option.widget.style().drawControl(QStyle.CE_ItemViewItem, option, painter, option.widget) \
            if option.widget else super().paint(painter, option, index)
        liste = index.data(Qt.ItemDataRole.UserRole) or ()
        if not liste:
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        f = self._font(option)
        painter.setFont(f)
        fm = QFontMetrics(f)
        h = fm.height() + 2
        x = option.rect.x() + self.RAND
        # Zeilen mit Kopfband (Satz, Baugruppe) sind höher, das Band steht oben: Kürzel in die normale Zeile unten
        zeile = option.rect.height()
        kopf = getattr(option.widget, "verticalHeader", None)
        if kopf is not None:
            zeile = min(zeile, kopf().defaultSectionSize())
        y = option.rect.bottom() - zeile + 1 + (zeile - h) // 2
        for e in liste:
            w = max(h, fm.horizontalAdvance(e["kuerzel"]) + 8)
            if x + w > option.rect.right() - 2:
                painter.setPen(QColor(stil.farbe(design.TEXT_GRAU)))
                painter.drawText(QRect(x, y, 14, h), Qt.AlignCenter, "…")
                break
            text, flaeche = FARBEN[e["art"]]
            r = QRect(x, y, w, h)
            painter.setPen(QPen(QColor(stil.farbe(text)), 1) if e["art"] != GERECHNET else Qt.NoPen)
            painter.setBrush(QColor(stil.farbe(flaeche)))
            painter.drawRoundedRect(r, 3, 3)
            painter.setPen(QColor(stil.farbe(text)))
            painter.drawText(r, Qt.AlignCenter, e["kuerzel"])
            x += w + self.ABSTAND
        painter.restore()

    def sizeHint(self, option, index):
        liste = index.data(Qt.ItemDataRole.UserRole) or ()
        fm = QFontMetrics(self._font(option))
        h = fm.height() + 2
        breite = sum(max(h, fm.horizontalAdvance(e["kuerzel"]) + 8) + self.ABSTAND for e in liste)
        return QSize(max(60, breite + 2 * self.RAND), h + 6)


def _z(w, stellen=2):
    if w is None:
        return "–"
    return f"{w:,.{stellen}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def _s(w):
    return f"{_z(w, 1)} s"


# Zeit je Teil offen gelegt (Patrick 16.11.2026: „die Zeitberechnung je Teil transparent im unteren Bereich“):
# (Zeitanteil, Text, Erklärung) je Baustein der Laserzeit
ZEIT_GRUPPEN = (
    ("Schneiden", (("gross", "groß"), ("mittel", "mittel"), ("klein", "klein"), ("gravur", "Gravur"),
                   ("d3", "3D-Mehrzeit"), ("doppel", "Wanddicke je Schnitt"), ("abfall", "Abfall zerteilen"))),
    ("Einstechen", (("einstiche", None),)),
    ("Ecken und Radien", (("ecken", None),)),
    ("Verfahren, Drehen, Kopfweg", (("anfahren", "Leerwege"), ("drehen", "Drehen"), ("anfahrweg", "Anfahrweg"))),
    ("Nebenzeit", (("neben", "Ausschieben, Entladen"), ("messen", "Messen"), ("entnahme", "Entnahme von Hand"))),
)


def zeit_zeilen(kalk):
    """Zeilen (Text, Wert, fett, Erklärung) der Laserzeit je Teil aus der Kalkulationszeile: je Baustein mit seinen
    Anteilen, Summe, gemeinsame Schnitte, Faktor Laserzeit und die je Teil umgelegten Zeiten (Stangenwechsel,
    Rüsten); leer ohne Laserzeit."""
    k = kalk or {}
    if not k.get("laser_netto") and not k.get("laser_brutto"):
        return []
    n = lambda x: float(k.get(f"zeit_{x}") or 0)      # noqa: E731
    out = []
    if k.get("zeit_manuell") == "ja":
        out.append(("Laserzeit von Hand", _s(k.get("laser_netto")), True, "Zeit je Teil von Hand eingetragen"))
        return out
    v = k.get("vorschub_gross")
    for titel, teile in ZEIT_GRUPPEN:
        summe = sum(n(x) for x, _ in teile)
        if summe <= 0:
            continue
        if titel == "Einstechen":
            erkl = (f"{_z(k.get('einstiche_teil'), 0)} Einstiche × {_z(k.get('einstechzeit'), 2)} s"
                    if k.get("einstiche_teil") and k.get("einstechzeit") else "")
        elif titel == "Schneiden":
            erkl = f"Vorschub groß {_z(v, 0)} mm/min" if v else ""
        else:
            erkl = ""
        out.append((titel, _s(summe), False, erkl))
        if len([x for x, _ in teile if n(x) > 0]) > 1 or (titel == "Schneiden" and n("gross") != summe):
            for x, t in teile:
                if n(x) > 0 and t:
                    out.append(("   " + t, _s(n(x)), False, ""))
    brutto, netto = float(k.get("laser_brutto") or 0), float(k.get("laser_netto") or 0)
    f = float(k.get("faktor_laserzeit") or 1) or 1.0
    if brutto and abs(brutto * f - netto) > 0.05:
        out.append(("Gemeinsame Schnitte, Prüfzeit", _s(netto - brutto * f), False,
                    "Einsparung gemeinsamer Schnitte, Zusatz- und Prüfzeiten"))
    if abs(f - 1) > 1e-9:
        out.append(("Faktor Laserzeit", f"× {_z(f, 2)}", False, "Hochrechnung der Laserzeit im Angebot"))
    out.append(("Laserzeit je Teil", _s(netto), True, ""))
    umgelegt = [("Stangenwechsel (Anteil)", n("stangenwechsel")), ("Rüsten Maschine (Anteil)", n("ruest_maschine")),
                ("Rüsten Abmessung (Anteil)", n("ruest_abm"))]
    for t, w in umgelegt:
        if w > 0:
            out.append((t, _s(w), False, "auf die Teile umgelegt"))
    gesamt = netto + sum(w for _, w in umgelegt)
    if gesamt > netto + 0.05:
        out.append(("Maschinenzeit je Teil", _s(gesamt), True, ""))
    if float(k.get("gewindezeit") or 0) > 0:      # Gewinde mit Zeiten (16.12.2026): Personal, parallel, ohne Preis
        out.append(("Gewinde (Personal)", _s(float(k["gewindezeit"])), False,
                    "Zeit der Gewinde je Teil aus der Gewindeliste; läuft parallel zur Maschine und ändert den Preis "
                    "nicht (Preis je Gewinde)"))
    return out


def rechenweg_zeilen(bausteine):
    """Rechenweg des Preises je Teil aus herkunft.bausteine als Tabellenzeilen (Text, Wert, fett):
    je Baustein die Kosten, dann „= Kosten“, „× Faktor“ (Zuschläge, Gewinn, Rundung: Preis ÷ Kosten) und
    „= Verkauf je Teil“. Nur Anzeige der vorhandenen Zahlen; Verkauf = Summe der Bausteine (eur)."""
    if not bausteine:
        return [("Kein Rechenweg (Position ohne Kalkulation)", "", False)]
    kosten = sum(b["kosten"] for b in bausteine)
    preis = sum(b["eur"] for b in bausteine)
    # Namen ohne Klammerzusatz (schmales Detailpanel rechts, 340 px); der Zusatz steht im Tooltip des Rechenwegs
    zeilen = [(f"   {b['baustein'].split(' (')[0]}", f"{_z(b['kosten'])} €", False) for b in bausteine]
    zeilen.append(("= Summe Kosten", f"{_z(kosten)} €", False))
    if abs(kosten) > 1e-12 and abs(preis - kosten) > 0.005:
        zeilen.append(("× Zuschläge und Gewinn", f"{_z(preis / kosten, 3)}", False))
    zeilen.append(("= Verkauf je Teil", f"{_z(preis)} €", True))
    return zeilen


class PositionsDetail(QFrame):
    """Detailbereich unter der Positionsliste: Arbeitsgänge, Material und Preis je Teil der gewählten Position."""

    arbeitsgang_neu = Signal()      # „+ Arbeitsgang“: Zusatzarbeiten der Position wählen

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("karte")
        lay = QGridLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setHorizontalSpacing(16)
        lay.setVerticalSpacing(2)
        self.titel, self.ag, self.material, self.preis = QLabel(), QLabel(), QLabel(), QLabel()
        self.zeit = QLabel()
        self.zeit.setObjectName("zeit_je_teil")
        for w in (self.titel, self.ag, self.material, self.preis, self.zeit):
            w.setTextFormat(Qt.RichText)
            w.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.ag.setWordWrap(True)
        # Titel darf umbrechen und die Spalten enger: sonst macht die Spalte Zeit je Teil die Mitte zu breit
        self.titel.setWordWrap(True)
        self.ag.linkActivated.connect(lambda _l: self.arbeitsgang_neu.emit())
        kopf = {}
        for i, t in enumerate(("Material", "Preis je Teil", "Zeit je Teil")):
            kopf[i] = QLabel(t.upper())
            kopf[i].setObjectName("kennzahltitel")
        self.kopf = kopf
        self.zeit_titel = kopf[2]
        self.ag_box = QWidget()
        spalte = QVBoxLayout(self.ag_box)
        spalte.setContentsMargins(0, 0, 0, 0)
        spalte.addWidget(self.ag)
        spalte.addStretch(1)
        self.titel.setObjectName("kennzahltitel")
        # Rechenweg aufklappbar (UI 3.0, Paket U4): Bausteine des Preises (herkunft.bausteine) als Formel
        self.formel_link = QLabel()
        self.formel_link.setObjectName("formel_link")
        self.formel_link.linkActivated.connect(lambda _l: self.formel_umschalten())
        self.formel = QLabel()
        self.formel.setObjectName("formel")
        self.formel.setTextFormat(Qt.RichText)
        self.formel.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.formel.setVisible(False)
        self._rechenweg = None
        self.preis_box = QWidget()
        ps = QVBoxLayout(self.preis_box)
        ps.setContentsMargins(0, 0, 0, 0)
        ps.setSpacing(2)
        ps.addWidget(self.preis)
        ps.addWidget(self.formel_link)
        ps.addWidget(self.formel)
        ps.addStretch(1)
        # Entwurf 4 (UI-M2): 3D-Vorschau der gewählten Position oben im Detailpanel rechts (nur Bild, schräg von vorn
        # oben wie in der Liste; die drehbare Ansicht öffnet weiter der Knopf „3D-Ansicht …“)
        self.bild = QLabel()
        self.bild.setObjectName("detail_bild")
        self.bild.setAlignment(Qt.AlignCenter)
        self.bild.setToolTip("3D-Vorschau der gewählten Position; drehen und messen: Knopf „3D-Ansicht …“")
        self.bild.hide()
        self.rechts = None
        self.lage_setzen(False)

    def lage_setzen(self, rechts):
        """rechts=True: Detailpanel rechts neben der Liste (breite Fenster ab DETAIL_RECHTS_AB, UI-Masterplan P4b),
        alles untereinander in einer Spalte; sonst unter der Liste mit vier Spalten nebeneinander."""
        if rechts == self.rechts:
            return
        self.rechts = rechts
        lay = self.layout()
        for w in (self.titel, self.bild, self.ag_box, self.material, self.preis_box, self.zeit, *self.kopf.values()):
            lay.removeWidget(w)
        for c in range(4):
            lay.setColumnStretch(c, 0)
        if rechts:
            folge = (self.titel, self.bild, self.ag_box, self.kopf[0], self.material, self.kopf[1], self.preis_box, self.kopf[2],
                     self.zeit)
            for i, w in enumerate(folge):
                lay.addWidget(w, i, 0)
                lay.setRowStretch(i, 0)
            lay.setRowStretch(len(folge), 1)
            lay.setVerticalSpacing(6)
            lay.setColumnStretch(0, 1)
            self.setFixedWidth(DETAIL_RECHTS_BREITE)
        else:
            self.bild.hide()                # unter der Liste ist kein Platz für das Bild
            lay.addWidget(self.titel, 0, 0)
            for i in range(3):
                lay.addWidget(self.kopf[i], 0, i + 1)
            lay.addWidget(self.ag_box, 1, 0)
            lay.addWidget(self.material, 1, 1)
            lay.addWidget(self.preis_box, 1, 2)
            lay.addWidget(self.zeit, 1, 3)
            for i in range(10):
                lay.setRowStretch(i, 0)
            lay.setVerticalSpacing(2)
            for c, st in enumerate((3, 2, 2, 2)):
                lay.setColumnStretch(c, st)
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)

    BILD_HOEHE = 90
    _pixmap = None

    def bild_setzen(self, pixmap):
        """3D-Vorschau (QPixmap oder None) oben im Detailpanel; nur in der Lage rechts und nur, wenn das Panel dafür
        Platz hat (das Bild darf die Positionsseite nie höher machen, sonst rücken Kopf und Fracht weg)."""
        self._pixmap = pixmap
        self.bild.setPixmap(pixmap if pixmap is not None else QPixmap())
        self._bild_pruefen()

    def _bild_pruefen(self):
        if not self.rechts or self._pixmap is None:
            self.bild.hide()
            return
        self.bild.hide()
        self.layout().invalidate()          # Mindesthöhe ohne Bild neu rechnen
        frei = self.height() - self.layout().minimumSize().height()
        self.bild.setVisible(frei >= self.BILD_HOEHE + self.layout().verticalSpacing())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._bild_pruefen()

    @staticmethod
    def _tabelle(zeilen):
        html = "<table width='100%' cellpadding='0' cellspacing='0'>"
        for t, w, fett in zeilen:
            a, b = ("<b>", "</b>") if fett else ("", "")
            if t.startswith("   "):     # Unterzeile (Anteil eines Bausteins): eingerückt und grau
                grau = stil.umsetzen(design.TEXT_GRAU)
                html += (f"<tr><td style='color:{grau}'>&nbsp;&nbsp;&nbsp;&nbsp;{escape(t.strip())}</td>"
                         f"<td align='right' style='color:{grau}'>&nbsp;&nbsp;{escape(w)}</td></tr>")
                continue
            html += f"<tr><td>{a}{escape(t)}{b}</td><td align='right'>&nbsp;&nbsp;{a}{escape(w)}{b}</td></tr>"
        return html + "</table>"

    formel_offen = False            # aufgeklappt bleibt aufgeklappt (für alle Positionen, bis zum Zuklappen)

    def formel_umschalten(self, offen=None):
        """Rechenweg auf- bzw. zuklappen; erst beim Aufklappen werden die Bausteine geholt."""
        PositionsDetail.formel_offen = (not PositionsDetail.formel_offen) if offen is None else bool(offen)
        self._formel_zeigen()

    def _formel_zeigen(self):
        offen = PositionsDetail.formel_offen and self._rechenweg is not None
        self.formel_link.setVisible(self._rechenweg is not None)
        akzent = stil.umsetzen(design.AKZENT)
        self.formel_link.setText(f"<a href='formel' style='color:{akzent}'>{'▾' if offen else '▸'} Rechenweg</a>")
        self.formel_link.setToolTip("Wie sich der Preis je Teil aus den Kosten zusammensetzt (nur Anzeige)")
        self.formel.setVisible(offen)
        self.formel.setToolTip("Herstellkosten plus Übriges (Programmierung, Pauschalen, Fracht), Zukauf und "
                               "Zusatzarbeiten; der Faktor enthält Zuschläge, Gewinn und Rundung. Zusammen genau der "
                               "Verkaufspreis je Teil der Kalkulation.")
        if offen:
            try:
                zeilen = rechenweg_zeilen(self._rechenweg())
            except Exception as fehler:     # noqa: BLE001  Anzeige darf das Angebot nie stören
                zeilen = [(f"Rechenweg nicht verfügbar ({type(fehler).__name__})", "", False)]
            self.formel.setText(self._tabelle(zeilen))

    def setzen(self, p, liste, werte=None, kalk=None, meterpreis=None, rechenweg=None):
        """p: Position; liste: eintraege(...); werte: rechnen.position_werte; kalk: Zeile der Kalkulation (je Teil);
        rechenweg: Funktion ohne Argumente -> herkunft.bausteine der Position (für den aufklappbaren Rechenweg)."""
        self._rechenweg = rechenweg if kalk else None
        werte, kalk = werte or {}, kalk or {}
        self.titel.setText(escape(f"Pos. {p.get('pos') or ''} · {p.get('artikel') or ''} "
                                  f"{p.get('bezeichnung') or ''}".strip().upper()) + " · ARBEITSGÄNGE")
        zeichen = {GERECHNET: "✓", VORSCHLAG: "?", PRUEFEN: "!"}
        chips = []
        for e in liste:
            text, flaeche = (stil.umsetzen(c) for c in FARBEN[e["art"]])
            chips.append(f"<span style='color:{text};background-color:{flaeche}'>&nbsp;{zeichen[e['art']]} "
                         f"{escape(e['text'])}&nbsp;</span>")
        chips.append(f"<a href='neu' style='color:{stil.umsetzen(design.AKZENT)}'>+ Arbeitsgang</a>")
        self.ag.setText(" &nbsp;".join(chips))
        mat = [(" · ".join(x for x in (p.get("profil_id"), p.get("werkstoff_id")) if x) or "–", "", False)]
        if meterpreis and ek_anzeige.sichtbar():        # Einkaufspreis nur mit Recht (M2.1 E)
            mat.append(("Meterpreis", f"{_z(meterpreis)} €/m", False))
        if p.get("laenge"):
            mat.append(("Länge", f"{_z(p['laenge'], 1)} mm", False))
        if werte.get("gewicht"):
            mat.append(("Gewicht je Teil", f"{_z(werte['gewicht'], 2)} kg", False))
        self.material.setText(self._tabelle(mat))
        n = lambda *namen: sum(kalk.get(x) or 0 for x in namen)     # noqa: E731
        preis = [("Material", f"{_z(kalk.get('material_teil'))} €", False),
                 ("Laser + Rüsten", f"{_z(n('laser_schneiden_teil', 'ruesten_maschine_teil', 'ruesten_abm_teil', 'stangenwechsel_teil'))} €", False)]
        if n("gewinde_teil", "zusatz_teil", "arbeit_teil"):
            preis.append(("Gewinde + Zusatzarbeiten", f"{_z(n('gewinde_teil', 'zusatz_teil', 'arbeit_teil'))} €", False))
        preis.append(("Herstellkosten", f"{_z(kalk.get('herstell_teil'))} €", False))
        preis.append(("Verkauf", f"{_z(kalk.get('preis_teil'))} €", True))
        self.preis.setText(self._tabelle(preis))
        zz = zeit_zeilen(kalk)
        self.zeit.setText(self._tabelle([(t, w, f) for t, w, f, _ in zz]))
        self.zeit.setToolTip("<br>".join(f"<b>{escape(t.strip())}</b>: {escape(e)}" for t, _, _, e in zz if e))
        self.zeit.setVisible(bool(zz))
        self.zeit_titel.setVisible(bool(zz))
        self._formel_zeigen()
