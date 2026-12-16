"""Einheitlicher Dialog-Rahmen, Variante B (Freigabe Patrick 28.11.2026, Auftrag „Expertenmodus professionalisieren“).

Aufbau eines freigegebenen Dialogs:
- Kopf über die volle Breite: Titel und die Erklärung des Dialogs (erstes Label mit Umbruch oder langem Text);
- Aktionen auf markierte Zeilen als Leiste über der Tabelle: höchstens drei sichtbar, der Rest und alles Gefährliche
  (Löschen, Vergessen, Zurücksetzen, …) unter „Weitere Aktionen“, Gefährliches mit Trennstrich am Ende;
- Fußleiste: rechts Hauptaktion (OK, Übernehmen) und Schließen/Abbrechen.
Ohne Tabelle bleiben die Aktionen links in der Fußleiste.

Seit 0.9.561 („Alle Empfehlungen umsetzen“, Patrick 28.11.2026) bekommen ihn alle Dialoge mit Inhalt (passt()):
Tabelle, Liste, Text oder Reiter und eine Knopfleiste (QDialogButtonBox) unten im Dialog. Nicht: Meldungen, Datei-
und Eingabedialoge, kurze Rückfragen, Fenster mit eigenem Kopf (Seitentitel) und die Editoren (eigene Freigabe).
Eigenschaft dialog_rahmen = True erzwingt, = False verhindert den Rahmen. Die zentrale Fensterverwaltung
(einrichten(), Filter an der Anwendung) setzt ihn beim ersten Zeigen. Knöpfe bleiben dieselben Objekte:
Signale, Tastenkürzel und Aktivierung (setEnabled) gelten weiter, versteckte Knöpfe stehen im Menü mit ihrem Zustand.
Farben stehen im Stylesheet des Themes (stil.STIL), Dunkel und Hoher Kontrast setzen sie um.
"""
from PySide6.QtCore import SIGNAL, QEvent, QObject, Qt
from PySide6.QtWidgets import (QAbstractItemView, QColorDialog, QDialog, QDialogButtonBox, QFileDialog, QFontDialog,
                               QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QMenu, QMessageBox,
                               QProgressDialog, QPushButton, QVBoxLayout, QWidget)

EIGENSCHAFT = "dialog_rahmen"
# Erste Freigabe (Freigabeseite 1, Variante B, 28.11.2026): diese Ansichten sind ausdrücklich vorgemerkt
FREIGEGEBEN = ("Lernzentrale", "Angebots-Cache", "Automatik-Protokoll", "Preis-Simulator", "Diagnose: Rechenzähler",
               "Sicherung wiederherstellen", "Archiv durchsuchen", "Referenzangebote prüfen", "Kostentreiber")
GEFAHR = ("löschen", "vergessen", "zurücksetzen", "aufräumen", "neu aufbauen", "nicht mehr lernen", "entfernen")
MAX_SICHTBAR = 3
HINWEIS = "Zeilen markieren, dann Aktion wählen"


NIE = (QMessageBox, QFileDialog, QInputDialog, QProgressDialog, QColorDialog, QFontDialog)
EIGENER_KOPF = ("seitentitel", "seitenkopf", "kopfband", "bandtitel", "titel", "e_kopf", "dialogkopf")


def passt(d):
    """Bekommt dieser Dialog den Rahmen? (Eigenschaft dialog_rahmen entscheidet vorab.)"""
    wahl = d.property(EIGENSCHAFT)
    if wahl is not None:
        return bool(wahl)
    if not isinstance(d, QDialog) or isinstance(d, NIE) or "Editor" in type(d).__name__:
        return False
    lay = d.layout()
    if not isinstance(lay, QVBoxLayout):
        return False
    box = next((b for b in d.findChildren(QDialogButtonBox) if b.window() is d), None)
    if box is None or lay.indexOf(box) < 0 or not box.buttons():
        return False
    if any(w.window() is d for n in EIGENER_KOPF for w in d.findChildren(QWidget, n)):
        return False
    from .fenster_merken import mit_inhalt
    return mit_inhalt(d)


def vormerken(d):
    """Dialog für den Rahmen vormerken (vor dem ersten Zeigen). Ergebnis: der Dialog."""
    d.setProperty(EIGENSCHAFT, True)
    return d


def gefaehrlich(text):
    t = text.replace("&", "").lower()
    return any(g in t for g in GEFAHR)


def _knoepfe(d):
    """Knopfleiste des Dialogs: (Box, Aktionen, Hauptaktionen). Aktionen sind eigene Knöpfe ohne Standardrolle
    (Aktion, Zurücksetzen, Hilfe, Folgenreich); sie verlassen die Box. OK/Übernehmen/Abbrechen/Schließen bleiben in
    der Box (Programmcode greift über box.button(…) darauf zu). Hängt etwas am Signal clicked der Box, bleibt alles
    dort."""
    box = next((b for b in d.findChildren(QDialogButtonBox) if b.window() is d), None)
    if box is None:
        return None, [], []
    haupt = [b for b in box.buttons() if box.buttonRole(b) in (QDialogButtonBox.AcceptRole, QDialogButtonBox.YesRole)]
    try:
        verbunden = box.receivers(SIGNAL("clicked(QAbstractButton*)")) > 0
    except Exception:               # noqa: BLE001 – im Zweifel nichts herauslösen
        verbunden = True
    if verbunden:
        return box, [], haupt
    rollen = (QDialogButtonBox.ActionRole, QDialogButtonBox.ResetRole, QDialogButtonBox.HelpRole,
              QDialogButtonBox.DestructiveRole)
    aktionen = [b for b in box.buttons()
                if box.standardButton(b) == QDialogButtonBox.NoButton and box.buttonRole(b) in rollen]
    return box, aktionen, haupt


def weitere_knopf(liste, eltern):
    """Knopf „Weitere Aktionen“ mit Menü; die Einträge übernehmen Text, Tooltip und Aktivierung beim Öffnen. Die
    Knöpfe selbst werden ausgeblendet und bleiben Objekte des Aufrufers (auch für die Hauptbereiche)."""
    if not liste:
        return None
    k = QPushButton("Weitere Aktionen", eltern)
    k.setObjectName("weitere")
    m = QMenu(k)
    eintraege = []
    for i, b in enumerate(liste):
        if i and gefaehrlich(b.text()) and not gefaehrlich(liste[i - 1].text()):
            m.addSeparator()
        a = m.addAction(b.text())
        a.setToolTip(b.toolTip())
        a.triggered.connect(b.click)
        eintraege.append((a, b))
        b.hide()

    def auffrischen():
        for a, b in eintraege:
            a.setText(b.text())
            a.setEnabled(b.isEnabled())
    m.aboutToShow.connect(auffrischen)
    m.setToolTipsVisible(True)
    k.setMenu(m)
    return k


def _tabelle(d):
    """Tabelle/Liste, auf deren markierte Zeilen die Aktionen wirken: direkt im Dialog (nicht in einem Reiter) und
    mit Zeilenauswahl. Sonst bleiben die Aktionen links in der Fußleiste."""
    lay = d.layout()
    for v in d.findChildren(QAbstractItemView):
        if (v.window() is d and not isinstance(v, QHeaderView) and v.isVisibleTo(d) and lay.indexOf(v) >= 0
                and v.selectionMode() != QAbstractItemView.NoSelection):
            return v
    return None


def anwenden(d):
    """Rahmen einsetzen (einmal je Dialog). Ergebnis: True, wenn gesetzt."""
    lay = d.layout()
    if not isinstance(lay, QVBoxLayout) or d.property("_dialog_rahmen_gesetzt"):
        return False
    d.setProperty("_dialog_rahmen_gesetzt", True)
    # 1 Kopf: Titel + Erklärung
    erkl = None
    if lay.count() and isinstance(lay.itemAt(0).widget(), QLabel):
        erste = lay.itemAt(0).widget()
        if erste.wordWrap() or len(erste.text()) > 60:
            erkl = erste
            lay.removeWidget(erste)
    kopf = QFrame(d)
    kopf.setObjectName("dialogkopf")
    kz = QVBoxLayout(kopf)
    kz.setContentsMargins(20, 14, 20, 12)
    kz.setSpacing(3)
    titel = QLabel(d.windowTitle(), kopf)
    titel.setObjectName("dialogtitel")
    d.windowTitleChanged.connect(titel.setText)
    kz.addWidget(titel)
    if erkl is not None:
        erkl.setObjectName("nebentext")
        erkl.setWordWrap(True)
        kz.addWidget(erkl)
    # 2 Knöpfe
    box, aktionen, haupt = _knoepfe(d)
    for b in aktionen:
        box.removeButton(b)
        b.setParent(d)          # removeButton nimmt den Eltern weg: ohne Eltern bliebe der Knopf nach dem Schließen übrig
    for b in haupt[:1]:
        b.setObjectName("primaer")
    normal = [b for b in aktionen if not gefaehrlich(b.text())]
    sichtbar = normal[:MAX_SICHTBAR]
    mehr = normal[MAX_SICHTBAR:] + [b for b in aktionen if gefaehrlich(b.text())]
    fuss = QFrame(d)
    fuss.setObjectName("dialogfuss")
    fz = QHBoxLayout(fuss)
    fz.setContentsMargins(20, 10, 20, 10)
    fz.setSpacing(8)
    tabelle = _tabelle(d)
    if tabelle is not None and aktionen:
        leiste = QWidget(d)
        leiste.setObjectName("dialogaktionen")
        lz = QHBoxLayout(leiste)
        lz.setContentsMargins(0, 0, 0, 6)
        lz.setSpacing(8)
        for b in sichtbar:
            lz.addWidget(b)
        w = weitere_knopf(mehr, leiste)
        if w is not None:
            lz.addWidget(w)
        lz.addStretch(1)
        h = QLabel(HINWEIS, leiste)
        h.setObjectName("nebentext")
        lz.addWidget(h)
        lay.insertWidget(lay.indexOf(tabelle), leiste)
    else:
        for b in sichtbar:
            fz.addWidget(b)
        w = weitere_knopf(mehr, fuss)
        if w is not None:
            fz.addWidget(w)
    fz.addStretch(1)
    if box is not None:
        fz.addWidget(box)
        box.setVisible(bool(box.buttons()))
    if haupt:
        haupt[0].setDefault(True)
    # 3 Inhalt mit 20 px Rand, Kopf und Fuß über die volle Breite; Platz für Tabelle/Text
    inhalt = QWidget(d)
    il = QVBoxLayout(inhalt)
    il.setContentsMargins(20, 14, 20, 14)
    il.setSpacing(max(6, lay.spacing()))
    while lay.count():
        it = lay.takeAt(0)
        if it.widget() is not None:
            if it.widget() is not box:
                il.addWidget(it.widget())
        elif it.layout() is not None:
            il.addLayout(it.layout())
        elif it.spacerItem() is not None:
            il.addItem(it.spacerItem())
    gross = ("QPlainTextEdit", "QTextEdit", "QTextBrowser", "QTabWidget", "QSplitter")
    for i in range(il.count()):
        wdg = il.itemAt(i).widget()
        if wdg is not None and (isinstance(wdg, QAbstractItemView) or type(wdg).__name__ in gross
                                or (wdg.objectName() != "dialogaktionen" and wdg.findChild(QAbstractItemView))):
            il.setStretch(i, 1)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    lay.addWidget(kopf)
    lay.addWidget(inhalt, 1)
    lay.addWidget(fuss)
    return True


# ---------------------------------------------------------------- UI 3.0, Paket U8 (Freigabe Patrick 16.12.2026)
# Drei Größenklassen für Dialoge mit Rahmen und eine Höhe, die umbrochene Texte ganz zeigt.
GROESSEN = {"klein": (440, 0), "mittel": (720, 480), "gross": (1000, 640)}
BILDSCHIRM_ANTEIL = 0.92        # nie größer als dieser Anteil des freien Bildschirms (1366 × 768 bleibt bedienbar)


def groessenklasse(d):
    """klein (Formular, Rückfrage mit Feldern), mittel (Tabelle, Liste oder Text) oder gross (Reiter, Teiler oder
    Tabelle mit mehr als 6 Spalten). Eigenschaft groesse = "klein"/"mittel"/"gross" legt sie fest."""
    from PySide6.QtWidgets import QSplitter, QTabWidget, QTableView, QTableWidget
    wahl = d.property("groesse")
    if wahl in GROESSEN:
        return wahl
    eigene = [w for w in d.findChildren(QWidget) if w.window() is d]
    if any(isinstance(w, (QTabWidget, QSplitter)) for w in eigene):
        return "gross"
    tabellen = [w for w in eigene if isinstance(w, (QTableView, QTableWidget))]
    if any(t.model() is not None and t.model().columnCount() > 6 for t in tabellen):
        return "gross"
    if tabellen or any(isinstance(w, QAbstractItemView) for w in eigene) or \
            any(type(w).__name__ in ("QPlainTextEdit", "QTextEdit", "QTextBrowser") for w in eigene):
        return "mittel"
    return "klein"


def _frei(d):
    scr = d.screen() if hasattr(d, "screen") else None
    g = scr.availableGeometry() if scr is not None else None
    return (g.width(), g.height()) if g is not None else (10 ** 5, 10 ** 5)


def groesse_anwenden(d):
    """Dialog mindestens auf seine Größenklasse bringen (nie verkleinern, höchstens BILDSCHIRM_ANTEIL des freien
    Bildschirms). Ergebnis: Klasse."""
    k = groessenklasse(d)
    w, h = GROESSEN[k]
    fb, fh = _frei(d)
    w, h = min(w, int(fb * BILDSCHIRM_ANTEIL)), min(h, int(fh * BILDSCHIRM_ANTEIL))
    if d.width() < w or d.height() < h:
        d.resize(max(d.width(), w, d.minimumWidth()), max(d.height(), h, d.minimumHeight()))
    d.setProperty("groesse_klasse", k)
    return k


def hoehe_passend(d):
    """Umbrochene Texte (QLabel mit Zeilenumbruch) brauchen bei der gegebenen Breite mehr Höhe, als Qt einem Fenster
    von sich aus gibt; dann überlappten sie das Bild darüber (Naht 9 px, Preisverlauf 8 px, Funktionsprüfung 13.12.).
    Höhe auf das Nötige erhöhen, höchstens BILDSCHIRM_ANTEIL des freien Bildschirms. Ergebnis: True, wenn erhöht."""
    lay = d.layout()
    if lay is None or not lay.hasHeightForWidth():
        return False
    noetig = lay.totalHeightForWidth(d.width())
    if noetig <= d.height():
        return False
    neu = min(noetig, int(_frei(d)[1] * BILDSCHIRM_ANTEIL))
    if neu <= d.height():
        return False
    d.resize(d.width(), neu)
    return True


def meldung_einrichten(m):
    """Meldungen einheitlich: Text mit der Maus markierbar (zum Kopieren in Mails/Tickets), Links bleiben klickbar."""
    for name in ("qt_msgbox_label", "qt_msgbox_informativelabel"):
        lab = m.findChild(QLabel, name)
        if lab is not None:
            lab.setTextInteractionFlags(lab.textInteractionFlags() | Qt.TextSelectableByMouse)
    return True


class _Waechter(QObject):
    """Setzt den Rahmen beim ersten Zeigen eines passenden Dialogs (ein Filter für die ganze Anwendung)."""

    def eventFilter(self, w, e):     # noqa: N802 – Qt-Name
        if e.type() == QEvent.Show and isinstance(w, QDialog) and not w.property("_dialog_rahmen_geprueft"):
            w.setProperty("_dialog_rahmen_geprueft", True)
            try:
                if isinstance(w, QMessageBox):
                    meldung_einrichten(w)
                elif passt(w):
                    anwenden(w)
                    groesse_anwenden(w)
                if not isinstance(w, NIE):
                    # erst nach dem Zeigen: dann hat das Fenster seine endgültige Breite (Show kommt vorher)
                    from PySide6.QtCore import QTimer
                    QTimer.singleShot(0, w, lambda w=w: hoehe_passend(w))
            except Exception as ex:   # noqa: BLE001 – der Rahmen darf keinen Dialog verhindern
                from . import protokoll
                protokoll.warnung(f"Dialog-Rahmen für {type(w).__name__} nicht gesetzt: {ex}")
        return False


_waechter = None


def einrichten(app=None):
    """Einmal je Programm (Hauptfenster): Rahmen für alle passenden Dialoge."""
    global _waechter
    if _waechter is None:
        from PySide6.QtWidgets import QApplication
        from . import ereignis_verteiler
        app = app or QApplication.instance()
        _waechter = _Waechter(app)
        ereignis_verteiler.anmelden(_waechter, (QEvent.Show,), app)
    return _waechter
