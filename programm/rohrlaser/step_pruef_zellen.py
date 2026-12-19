"""Ruhige Teileliste im STEP-Prüfdialog (STEP-Import-Dialog modernisieren, Paket S3).

Bisher steckte in jeder Zeile ein eigenes Auswahlfeld für Art, Profil, Werkstoff und Stückzahl (setItemWidget): bei
300 Teilen rund 800 eingebettete Felder, unruhig und langsam. Jetzt zeigt die Zelle den Wert als Text; das
Auswahlfeld entsteht erst beim Klick (oder F2) und verschwindet nach der Wahl wieder.

ZellAuswahl und ZellZahl verhalten sich nach außen wie QComboBox bzw. QSpinBox (gleiche Methoden und Signale, soweit
der Dialog und die Tests sie nutzen), sind aber keine Fenster: der Dialog und alle Tests arbeiten unverändert mit
z.pr, z.ws, z.sp und baum.itemWidget(it, Spalte). ZellBaum hängt sie an die Zellen, ZellDelegat baut das echte
Auswahlfeld beim Bearbeiten (gleiches Listenmodell, also gleiche Einträge, gesperrte Zwischenzeilen und Tooltips).
"""
import re

from PySide6.QtCore import QObject, QTimer, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QApplication, QComboBox, QStyle, QStyledItemDelegate, QTreeWidget

from . import stil

ROLLE_ZELLE = Qt.UserRole + 40      # Zellobjekt (ZellAuswahl/ZellZahl) einer Zelle
ROLLE_KOPF = Qt.UserRole + 41       # True: Gruppenkopf mit Auswahl per Klick (▾ hinter dem Text)
PFEIL = "▾"                         # zeigt beim Darüberfahren: Zelle ist änderbar (E2)
_HINTERGRUND = re.compile(r"background(?:-color)?\s*:\s*([^;]+)")


class _Zelle(QObject):
    """Gemeinsames: Tooltip, Stil (Hintergrundfarbe der Zelle), aktiv, Bindung an (Eintrag, Spalte)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tipp = ""
        self._stil = ""
        self._aktiv = True
        self._it = None
        self._sp = None

    # --- wie QWidget ---------------------------------------------------------------------------------------------
    def setToolTip(self, t):
        self._tipp = t or ""
        if self._it is not None:
            _sicher(self._it.setToolTip, self._sp, self._tipp)

    def toolTip(self):
        return self._tipp

    def _stil_setzen(self, s):
        """Wie QWidget.setStyleSheet: kein Stylesheet, nur die Hintergrundfarbe der Zelle (Gelb/Rot der Erkennung)."""
        self._stil = s or ""
        self._farbe_zeigen()

    setStyleSheet = _stil_setzen

    def styleSheet(self):
        return self._stil

    def setEnabled(self, an):
        self._aktiv = bool(an)

    def isEnabled(self):
        return self._aktiv

    # --- Zelle ---------------------------------------------------------------------------------------------------
    def binden(self, it, spalte):
        self._it, self._sp = it, spalte
        it.setData(spalte, ROLLE_ZELLE, self)
        it.setFlags(it.flags() | Qt.ItemIsEditable)     # Bearbeiten nur über ZellDelegat (übrige Spalten: keins)
        self._zeigen()
        if self._tipp:
            it.setToolTip(spalte, self._tipp)
        self._farbe_zeigen()

    def loesen(self):
        """Zeile gelöscht (Liste neu aufgebaut): wie ein gelöschtes Auswahlfeld keine Signale mehr senden."""
        self._it = None
        self.blockSignals(True)

    def ort(self):
        """(Fenster, QRect darin) der Zelle, z. B. für Markierungen in Bildschirmfotos der Anleitung."""
        baum = self._it.treeWidget() if self._it is not None else None
        if baum is None:
            return None, None
        return baum.viewport(), baum.visualRect(baum.indexFromItem(self._it, self._sp))

    def _farbe_zeigen(self):
        if self._it is None:
            return
        treffer = _HINTERGRUND.search(self._stil)
        _sicher(self._it.setBackground, self._sp, QBrush(QColor(treffer.group(1).strip())) if treffer else QBrush())

    def _zeigen(self):
        if self._it is not None:
            _sicher(self._it.setText, self._sp, self.anzeige())

    def anzeige(self):
        return ""


class ZellAuswahl(_Zelle):
    """Auswahl einer Zelle: Methoden und Signale wie QComboBox (Einträge in einem QStandardItemModel)."""
    currentIndexChanged = Signal(int)
    currentTextChanged = Signal(str)
    editTextChanged = Signal(str)
    activated = Signal(int)
    textActivated = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._modell = QStandardItemModel(self)
        self._i = -1
        self._frei = None           # eingetippter Text (editierbar), sonst None
        self._editierbar = False

    # --- Einträge ------------------------------------------------------------------------------------------------
    def model(self):
        return self._modell

    def count(self):
        return self._modell.rowCount()

    def addItem(self, text, data=None):
        e = QStandardItem(str(text))
        if data is not None:
            e.setData(data, Qt.UserRole)
        self._modell.appendRow(e)
        if self._i < 0:
            self.setCurrentIndex(0)

    def addItems(self, texte):
        for t in texte:
            self.addItem(t)

    def insertItem(self, i, text, data=None):
        e = QStandardItem(str(text))
        if data is not None:
            e.setData(data, Qt.UserRole)
        self._modell.insertRow(i, e)
        if self._i < 0:
            self.setCurrentIndex(0)
        elif i <= self._i:
            self._i += 1

    def clear(self):
        alt = self.currentText()
        self._modell.clear()
        self._i, self._frei = -1, None
        self.currentIndexChanged.emit(-1)
        if alt:
            self.currentTextChanged.emit("")
        self._zeigen()

    def itemText(self, i):
        e = self._modell.item(i) if 0 <= i < self.count() else None
        return e.text() if e is not None else ""

    def setItemText(self, i, text):
        if 0 <= i < self.count():
            self._modell.item(i).setText(text)
            if i == self._i:
                self._zeigen()

    def itemData(self, i, rolle=Qt.UserRole):
        e = self._modell.item(i) if 0 <= i < self.count() else None
        return e.data(rolle) if e is not None else None

    def setItemData(self, i, wert, rolle=Qt.UserRole):
        if 0 <= i < self.count():
            self._modell.item(i).setData(wert, rolle)

    def findData(self, wert, rolle=Qt.UserRole):
        for i in range(self.count()):
            if self.itemData(i, rolle) == wert:
                return i
        return -1

    def findText(self, text, *_flags):
        for i in range(self.count()):
            if self.itemText(i) == text:
                return i
        return -1

    # --- Wahl ----------------------------------------------------------------------------------------------------
    def setEditable(self, an):
        self._editierbar = bool(an)

    def isEditable(self):
        return self._editierbar

    def currentIndex(self):
        return self._i

    def currentText(self):
        return self._frei if self._frei is not None else self.itemText(self._i)

    def currentData(self, rolle=Qt.UserRole):
        return self.itemData(self._i, rolle)

    def setCurrentIndex(self, i):
        i = i if 0 <= i < self.count() else -1
        alt = self.currentText()
        if i == self._i and self._frei is None:
            return
        self._i, self._frei = i, None
        self._zeigen()
        self.currentIndexChanged.emit(i)
        if self.currentText() != alt:
            self.currentTextChanged.emit(self.currentText())

    def setCurrentText(self, text):
        """Wie QComboBox: editierbar = Text übernehmen (Index bleibt), sonst den passenden Eintrag wählen."""
        if not self._editierbar:
            i = self.findText(text)
            if i >= 0:
                self.setCurrentIndex(i)
            return
        alt = self.currentText()
        self._frei = text
        if text != alt:
            self._zeigen()
            self.editTextChanged.emit(text)
            self.currentTextChanged.emit(text)

    setEditText = setCurrentText

    def anzeige(self):
        return self.currentText()


class ZellZahl(_Zelle):
    """Stückzahl einer Zelle: Methoden und Signale wie QSpinBox (Wert, Bereich, Text für den kleinsten Wert)."""
    valueChanged = Signal(int)
    textChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._wert, self._min, self._max = 0, 0, 99
        self._sonder = ""

    def setRange(self, a, b):
        self._min, self._max = int(a), int(b)
        self.setValue(self._wert)

    def setMinimum(self, a):
        self.setRange(a, max(a, self._max))

    def setMaximum(self, b):
        self.setRange(min(self._min, b), b)

    def minimum(self):
        return self._min

    def maximum(self):
        return self._max

    def setSpecialValueText(self, t):
        self._sonder = t or ""
        self._zeigen()

    def specialValueText(self):
        return self._sonder

    def value(self):
        return self._wert

    def setValue(self, v):
        v = min(max(int(round(float(v or 0))), self._min), self._max)
        if v == self._wert:
            self._zeigen()
            return
        self._wert = v
        self._zeigen()
        self.valueChanged.emit(v)
        self.textChanged.emit(self.anzeige())

    def text(self):
        return self.anzeige()

    def anzeige(self):
        return self._sonder if self._sonder and self._wert == self._min else str(self._wert)


def zelle(it, spalte):
    """Zellobjekt (ZellAuswahl/ZellZahl) der Zelle oder None."""
    return it.data(spalte, ROLLE_ZELLE) if it is not None else None


class ZellBaum(QTreeWidget):
    """QTreeWidget, dessen Zellen ZellAuswahl/ZellZahl tragen können: setItemWidget bindet sie (ohne Fenster),
    itemWidget gibt sie zurück; ein Klick ohne Umschalt/Strg oder F2 öffnet das Auswahlfeld."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setItemDelegate(ZellDelegat(self))
        self.setEditTriggers(QTreeWidget.EditKeyPressed)
        self.setMouseTracking(True)                 # Pfeil beim Darüberfahren
        self.clicked.connect(self._geklickt)

    def clear(self):
        """Wie QTreeWidget.clear; die Zellobjekte der alten Zeilen verstummen (wie gelöschte Auswahlfelder)."""
        from PySide6.QtWidgets import QTreeWidgetItemIterator
        it = QTreeWidgetItemIterator(self)
        while it.value() is not None:
            for c in range(self.columnCount()):
                z = zelle(it.value(), c)
                if z is not None:
                    z.loesen()
            it += 1
        super().clear()

    def setItemWidget(self, it, spalte, w):
        if isinstance(w, _Zelle):
            w.binden(it, spalte)
        else:
            super().setItemWidget(it, spalte, w)

    def itemWidget(self, it, spalte):
        w = super().itemWidget(it, spalte)
        return w if w is not None else zelle(it, spalte)

    def _geklickt(self, index):
        if QApplication.keyboardModifiers() & (Qt.ShiftModifier | Qt.ControlModifier):
            return                                  # Mehrfachauswahl (S5): nur markieren
        z = zelle(self.itemFromIndex(index), index.column())
        if z is not None and z.isEnabled():
            self.edit(index)

    def zelle_bearbeiten(self, it=None, spalte=None):
        """Auswahlfeld der Zelle öffnen (F2); False, wenn dort keins ist."""
        it = it or self.currentItem()
        spalte = self.currentColumn() if spalte is None else spalte
        if zelle(it, spalte) is None:
            return False
        self.edit(self.indexFromItem(it, spalte))
        return True


class ZellDelegat(QStyledItemDelegate):
    """Baut beim Bearbeiten das echte Auswahlfeld (QComboBox mit dem Listenmodell der Zelle bzw. RechenSpinGanz) und
    zeigt in änderbaren Zellen beim Darüberfahren den Pfeil ▾."""

    def createEditor(self, parent, option, index):
        z = index.data(ROLLE_ZELLE)
        if z is None:
            return super().createEditor(parent, option, index) if index.column() == 0 else None
        if isinstance(z, ZellZahl):
            from .eingabe import RechenSpinGanz
            sp = RechenSpinGanz(parent)
            sp.setRange(z.minimum(), z.maximum())
            sp.setSpecialValueText(z.specialValueText())
            sp.setToolTip(z.toolTip())
            return sp
        cb = QComboBox(parent)
        cb.setModel(z.model())
        cb.setEditable(z.isEditable())
        cb.setToolTip(z.toolTip())
        cb.setMaxVisibleItems(20)
        cb.activated.connect(lambda i, cb=cb, z=z: self._gewaehlt(cb, z, i))
        if not z.isEditable():
            QTimer.singleShot(0, lambda cb=cb: cb.isVisible() and cb.showPopup())
        return cb

    def setEditorData(self, editor, index):
        z = index.data(ROLLE_ZELLE)
        if isinstance(z, ZellZahl):
            editor.setValue(z.value())
        elif isinstance(z, ZellAuswahl):
            editor.setCurrentIndex(z.currentIndex())
            if z.isEditable():
                editor.setEditText(z.currentText())
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        z = index.data(ROLLE_ZELLE)
        if isinstance(z, ZellZahl):
            v = editor.value()
            QTimer.singleShot(0, lambda: _sicher(z.setValue, v))
        elif isinstance(z, ZellAuswahl):
            if z.isEditable():
                t = editor.currentText()
                if t != z.currentText():
                    QTimer.singleShot(0, lambda: _sicher(z.setCurrentText, t))
            elif editor.currentIndex() != z.currentIndex():
                i = editor.currentIndex()
                QTimer.singleShot(0, lambda: _sicher(z.setCurrentIndex, i))
        else:
            super().setModelData(editor, model, index)

    def _gewaehlt(self, cb, z, i):
        """Eintrag gewählt: Feld schließen, Wert danach setzen (eine neue Art baut die Liste neu auf)."""
        if z.isEditable():
            t = cb.itemText(i)
            QTimer.singleShot(0, lambda: _sicher(z.setCurrentText, t))
        elif i != z.currentIndex():
            QTimer.singleShot(0, lambda: _sicher(z.setCurrentIndex, i))
        cb.activated.disconnect()
        self.closeEditor.emit(cb, QStyledItemDelegate.NoHint)

    def _kopf_malen(self, painter, option, index):
        super().paint(painter, option, index)
        _kopf_pfeil(self, painter, option, index)

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect)

    def paint(self, painter, option, index):
        if index.data(ROLLE_KOPF):
            return self._kopf_malen(painter, option, index)
        z = index.data(ROLLE_ZELLE)
        if z is None or not (option.state & QStyle.State_MouseOver) or not z.isEnabled():
            return super().paint(painter, option, index)
        super().paint(painter, option, index)
        painter.save()
        painter.setPen(stil.farbe(stil.TEXT_GRAU))
        r = option.rect.adjusted(0, 0, -6, 0)
        painter.drawText(r, int(Qt.AlignRight | Qt.AlignVCenter), PFEIL if isinstance(z, ZellAuswahl) else "✎")
        painter.restore()


def _kopf_pfeil(delegat, painter, option, index):
    from PySide6.QtWidgets import QStyleOptionViewItem
    opt = QStyleOptionViewItem(option)
    delegat.initStyleOption(opt, index)
    w = opt.widget
    stil_ = w.style() if w is not None else QApplication.style()
    r = stil_.subElementRect(QStyle.SE_ItemViewItemText, opt, w)
    x = r.left() + opt.fontMetrics.horizontalAdvance(opt.text) + 10
    painter.save()
    painter.setFont(opt.font)
    painter.setPen(opt.palette.color(opt.palette.ColorRole.Text))
    painter.drawText(r.adjusted(x - r.left(), 0, 0, 0), int(Qt.AlignLeft | Qt.AlignVCenter), PFEIL)
    painter.restore()


def _sicher(f, *a):
    """Verzögerter Aufruf: die Zeile kann inzwischen neu aufgebaut sein (Zellobjekt gelöscht)."""
    try:
        f(*a)
    except RuntimeError:        # Qt-Objekt schon gelöscht
        pass
