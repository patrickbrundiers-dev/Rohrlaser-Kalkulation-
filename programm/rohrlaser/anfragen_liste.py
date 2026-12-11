"""Arbeitsliste der Anfrageverwaltung (A-2026-004 Paket 4, Designkonzept Abschnitt 2 „Arbeitsliste“, Freigabe
Patrick 03.12.2026).

Die Daten bleiben in der Tabelle der Seite (je Anfrage eine Zeile, Spalten wie bisher, Füllung in
AnfragenSeite.liste_fuellen); geändert wird nur die Darstellung:
- Einträge (Vorgabe): eine Zelle je Anfrage mit drei Zeilen: Nr. · Kunde … Eingang / Betreff / Chips (Status oder
  nächste Aktion mit Frist, Priorität ab hoch, Bearbeiter, Dateiarten). Fett = meine (wie bisher).
- Tabelle (kompakt): die bisherigen Spalten, eine Zeile je Anfrage.
Dazu Leerzustand („Keine Anfragen in dieser Ansicht.“ bzw. „Keine Treffer … · Filter zurücksetzen“) und ein
Kontextmenü mit denselben Aktionen wie die Aktionsleiste (anfragen_aktionen). Enter/Doppelklick = Hauptaktion und
Ziehen von Dateien/Mails auf einen Eintrag bleiben unverändert (AnfragenSeite).
"""
from PySide6.QtCore import QEvent, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPalette
from PySide6.QtWidgets import QApplication, QMenu, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QToolTip

from . import anfragen_akten as ak
from . import anfragen_aktionen as aakt
from . import bausteine as bs
from . import design
from . import stil

RAND = 8                        # px Innenabstand eines Eintrags


def _farbe_chip(text_farbe):
    """Fläche eines Chips aus seiner Schriftfarbe (aufgehellt, passt in Hell und Dunkel)."""
    f = QColor(text_farbe)
    f.setAlpha(36)
    return f


class EintragDelegate(QStyledItemDelegate):
    """Zeichnet Spalte 0 als Eintrag aus den Zellen derselben Zeile (Spalten 0-7 wie SPALTEN)."""

    def _zelle(self, index, c):
        return index.siblingAtColumn(c)

    def _kompakt(self, option):
        return bool(option.widget is not None and option.widget.property("kompakt"))

    def sizeHint(self, option, index):
        if self._kompakt(option):
            return super().sizeHint(option, index)
        fm = QFontMetrics(option.font)
        return QSize(200, fm.height() * 3 + RAND * 2 + 8)

    def paint(self, painter, option, index):
        if self._kompakt(option):
            return super().paint(painter, option, index)
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        stil_ = opt.widget.style() if opt.widget else QApplication.style()
        stil_.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        gewaehlt = bool(option.state & QStyle.State_Selected)
        text_farbe = option.palette.color(QPalette.HighlightedText if gewaehlt and not _helle_auswahl(option)
                                          else QPalette.Text)
        grau = QColor(stil.farbe(design.TEXT_GRAU)) if not gewaehlt or _helle_auswahl(option) else text_farbe
        r = option.rect.adjusted(RAND, RAND // 2 + 2, -RAND, -RAND // 2)
        fett = index.data(Qt.FontRole)
        meine = bool(fett is not None and fett.bold())
        schrift = QApplication.font(opt.widget) if opt.widget else option.font
        fm = QFontMetrics(schrift)
        h = fm.height()
        painter.save()
        try:
            # Zeile 1: Nr. · Kunde … Eingang
            nr = str(self._zelle(index, 0).data() or "")
            kunde = str(self._zelle(index, 1).data() or "")
            eingang = str(self._zelle(index, 3).data() or "")[:10]
            f1 = schrift.__class__(schrift)
            f1.setBold(True)
            painter.setFont(f1)
            painter.setPen(text_farbe)
            fm1 = QFontMetrics(f1)
            nr_b = fm1.horizontalAdvance(nr)
            painter.drawText(QRect(r.left(), r.top(), nr_b + 2, h), Qt.AlignLeft | Qt.AlignVCenter, nr)
            painter.setFont(schrift)
            ein_b = fm.horizontalAdvance(eingang)
            painter.setPen(grau)
            painter.drawText(QRect(r.right() - ein_b, r.top(), ein_b, h), Qt.AlignRight | Qt.AlignVCenter, eingang)
            kunde_r = QRect(r.left() + nr_b + 10, r.top(), max(0, r.width() - nr_b - ein_b - 20), h)
            painter.setPen(QColor(stil.farbe(design.ORANGE)) if kunde.startswith("⚠") and not gewaehlt else text_farbe)
            painter.drawText(kunde_r, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(kunde, Qt.ElideRight,
                                                                                   kunde_r.width()))
            # Zeile 2: Betreff (fett = meine)
            betreff = str(self._zelle(index, 2).data() or "")
            f2 = schrift.__class__(schrift)
            f2.setBold(meine)
            painter.setFont(f2)
            painter.setPen(text_farbe)
            y2 = r.top() + h + 2
            painter.drawText(QRect(r.left(), y2, r.width(), h), Qt.AlignLeft | Qt.AlignVCenter,
                             QFontMetrics(f2).elidedText(betreff, Qt.ElideRight, r.width()))
            # Zeile 3: Chips
            painter.setFont(schrift)
            x, y3 = r.left(), y2 + h + 4
            for text, farbe in self.chips(index):
                b = fm.horizontalAdvance(text) + 14
                if x + b > r.right() + 1:
                    break
                rr = QRect(x, y3, b, h + 2)
                painter.setPen(Qt.NoPen)
                painter.setBrush(_farbe_chip(farbe))
                painter.drawRoundedRect(rr, design.CHIP_ECKE - 2, design.CHIP_ECKE - 2)
                painter.setPen(farbe if not gewaehlt or _helle_auswahl(option) else text_farbe)
                painter.drawText(rr, Qt.AlignCenter, text)
                x += b + 4
        finally:
            painter.restore()

    def chips(self, index):
        """[(Text, QColor)] für Zeile 3: Status/nächste Aktion, Priorität ab hoch, Bearbeiter, Dateiarten."""
        out = []
        st = self._zelle(index, 7)
        if st.data():
            out.append((str(st.data()), QColor(st.data(Qt.ForegroundRole).color()) if st.data(Qt.ForegroundRole)
                        is not None else QColor(stil.farbe(design.TEXT_GRAU))))
        pr = self._zelle(index, 5)
        if pr.data(Qt.ForegroundRole) is not None and pr.data():
            out.append((f"! {pr.data()}", QColor(pr.data(Qt.ForegroundRole).color())))
        grau = QColor(stil.farbe(design.TEXT_GRAU))
        for c in (6, 4):
            t = str(self._zelle(index, c).data() or "")
            if t:
                out.append((t, grau))
        return out

    def helpEvent(self, ereignis, ansicht, option, index):
        """Tooltip des Eintrags: nächste Aktion/Frist (Statusspalte), Mail-Art/Vormessung (Betreff), Kurztext."""
        if ereignis.type() == QEvent.ToolTip and index.isValid() and not self._kompakt(option):
            teile = [str(self._zelle(index, c).data(Qt.ToolTipRole) or "") for c in (7, 2, 0)]
            text = "\n".join(t for t in teile if t)
            if text:
                QToolTip.showText(ereignis.globalPos(), text, ansicht)
                return True
        return super().helpEvent(ereignis, ansicht, option, index)


def _helle_auswahl(option):
    """Auswahlfarbe hell (Designsystem: AUSWAHL)? Dann bleibt die normale Schriftfarbe lesbar."""
    return option.palette.color(QPalette.Highlight).lightness() > 160


def einrichten(seite):
    """Darstellung, Leerzustand und Kontextmenü an seite.tabelle anbringen."""
    t = seite.tabelle
    t.setObjectName("anfragenliste")
    t.setItemDelegateForColumn(0, EintragDelegate(t))     # nur am Objektbaum der Tabelle (kein Python-Verweis:
    # sonst stürzt Python beim Aufräumen gelegentlich ab)
    seite.leer = bs.leerzustand("Keine Anfragen in dieser Ansicht.", "", lambda: seite.filter_zuruecksetzen())
    seite.leer.setParent(t.viewport())
    seite.leer.setAttribute(Qt.WA_TransparentForMouseEvents, False)
    seite.leer.hide()
    from . import leerhinweis       # eigener Leerzustand: kein zweiter Satz „Keine Einträge“ darüber (UI-Masterplan P6)
    leerhinweis.setzen(t, "")
    t.setContextMenuPolicy(Qt.CustomContextMenu)
    t.customContextMenuRequested.connect(lambda pos: kontextmenue(seite, pos))
    seite.k_dichte.toggled.connect(lambda an: dichte_setzen(seite, an))
    dichte_setzen(seite, seite.k_dichte.isChecked())


def dichte_setzen(seite, kompakt):
    """kompakt=True: bisherige Spalten; sonst ein Eintrag je Anfrage (Spalte 0 mit EintragDelegate)."""
    from PySide6.QtWidgets import QHeaderView
    t = seite.tabelle
    kopf = t.horizontalHeader()
    for c in range(1, t.columnCount()):
        t.setColumnHidden(c, not kompakt)
    if kompakt:
        t.setProperty("kompakt", True)
        kopf.setVisible(True)
        kopf.setSectionResizeMode(QHeaderView.ResizeToContents)
        kopf.setSectionResizeMode(2, QHeaderView.Stretch)
        t.verticalHeader().setDefaultSectionSize(QFontMetrics(t.font()).height() + 10)
    else:
        t.setProperty("kompakt", False)
        kopf.setVisible(False)
        kopf.setSectionResizeMode(0, QHeaderView.Stretch)
        t.verticalHeader().setDefaultSectionSize(QFontMetrics(t.font()).height() * 3 + RAND * 2 + 8)
    t.setWordWrap(False)
    t.viewport().update()


def leer_zeigen(seite):
    """Leerzustand in der Mitte der Liste, wenn sie leer ist; mit „Filter zurücksetzen“, wenn ein Filter greift."""
    t = seite.tabelle
    if t.rowCount():
        seite.leer.hide()
        return
    if seite.filter_aktiv() or seite.ampel_filter:
        seite.leer.setzen("Keine Treffer für diese Suche und Filter.", "Filter zurücksetzen")
    else:
        seite.leer.setzen("Keine Anfragen in dieser Ansicht.")
    leer_platzieren(seite)
    seite.leer.show()
    seite.leer.raise_()


def leer_platzieren(seite):
    v = seite.tabelle.viewport()
    g = seite.leer.sizeHint()
    b = min(v.width(), max(g.width(), 320))
    seite.leer.setGeometry((v.width() - b) // 2, max(0, v.height() // 4 - 20), b, g.height())


def kontextmenue(seite, pos):
    """Rechtsklick auf einen Eintrag: Eintrag wählen, Menü mit den sichtbaren Aktionen in der Reihenfolge
    Hauptaktion, sichtbare, Band, „Weitere“; Löschen abgesetzt am Ende. Gesperrte Aktionen grau mit Grund."""
    t = seite.tabelle
    it = t.itemAt(pos)
    if it is None:
        return None
    seite.waehlen(it.data(Qt.ItemDataRole.UserRole))
    m = menue(seite)
    if m is not None and not getattr(seite.f, "stumm", False):
        m.exec(t.viewport().mapToGlobal(pos))
    return m


def menue(seite):
    """QMenu mit den Aktionen der gewählten Anfrage (auch für Tests ohne exec)."""
    a = seite.akte()
    z = aakt.zustand_von(a)
    if z is None:
        return None
    haupt, sichtbar, weitere = aakt.ORT[z]
    folge = [haupt, *sichtbar, *aakt.BAND, *weitere]
    m = QMenu(seite.tabelle)
    m.setObjectName("aktionsmenue")
    gefahr = []
    for i, kennung in enumerate(dict.fromkeys(folge)):
        akt = aakt.AKTION[kennung]
        zs = seite.aktion(kennung)
        if not zs.sichtbar:
            continue
        if akt.gefaehrlich:
            gefahr.append(zs)
            continue
        if kennung == "prioritaet":
            sub = m.addMenu("Priorität")
            sub.setEnabled(zs.frei)
            for p in ak.PRIORITAETEN:
                q = sub.addAction(ak.PRIORITAET_TEXT[p])
                q.setCheckable(True)
                q.setChecked(a.prioritaet == p)
                q.triggered.connect(lambda _=False, p=p: seite.aktion("prioritaet").ausfuehren(p))
            continue
        q = m.addAction(zs.text)
        q.setObjectName("aktion_" + kennung)
        q.setEnabled(zs.frei)
        q.setToolTip(zs.grund)
        if i == 0:
            f = q.font()
            f.setBold(True)
            q.setFont(f)
        q.triggered.connect(lambda _=False, k=kennung: seite.aktion(k).ausfuehren())
    if gefahr:
        m.addSeparator()
        for zs in gefahr:
            q = m.addAction(zs.text)
            q.setObjectName("aktion_" + zs.id)
            q.setEnabled(zs.frei)
            q.setToolTip(zs.grund)
            q.setProperty("gefaehrlich", True)
            q.triggered.connect(lambda _=False, k=zs.id: seite.aktion(k).ausfuehren())
    m.setToolTipsVisible(True)
    return m
