"""Editor 'Schweißbaugruppe' (Plan Schweißbaugruppen, Teil 2): Kopf (Bezeichnung, Artikelnummer, Anzahl), Reiter
Stammdaten, Struktur und Teile (Unterbaugruppen mit Menge, Einzelteile aus der Positionsliste), Nahtgruppen,
Arbeitsgänge (mit Einmalkosten und Umlage) und Übersicht. Gerechnet wird mit baugruppe.rechnen, live bei jeder
Eingabe; gespeichert wird erst mit OK (ergebnis), das Angebot schreibt dann Position und Zuordnung der Teile.

Kennwerte einer Nahtgruppe: Beim Speichern merkt sich jede vollständig berechenbare Nahtgruppe ihren Stand
(baugruppe.naht_stand), damit spätere Änderungen der Stammdaten ein Angebot nicht verändern. Ändert man Verfahren,
Nahtart, Nahtgröße, Lage, Zugänglichkeit oder Qualität, gilt der neue Stand aus den Stammdaten; 'Kennwerte neu aus
Stammdaten' setzt alle Nahtgruppen auf die aktuellen Stammdaten."""
import copy
import datetime
import html
import json
import math
import re

from PySide6.QtCore import QEvent, QItemSelectionModel, QPoint, Qt, QTimer
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton, QGroupBox, QInputDialog, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import design
from . import baugruppe, baugruppe_vorschlaege as bv, bg_mengen, blech, einblendung, hilfe, naht, schneidweg, skizze, steckverbindung, stil, \
    tastatur, vorkalk
from . import bg_prozess, bg_stueckliste, bg_vorgabe, funktionen, tempo
from .fluss import FlussLayout
from .muster_haken import MusterHaken
from .eingabe import RechenSpinGanz
from .baugruppe_step import StepBaugruppe
from .bg_verlauf import BgVerlauf
from .verbund_kontur import VerbundKonturen
from .bg_varianten_seite import VariantenEditor
from .editor_ursprung import URSPRUNG, UrsprungEditor
from .kostenbalken import Kostenbalken
from .angebot import BAUGRUPPE, ist_baugruppe, kein_laserteil
from .stammdaten import KATEGORIEN, NACHARBEIT_STUFEN, NAHTARTEN, POSITIONIERHILFEN, zahl_als_text, zahl_aus_text
from .stil import BLAU_FLAECHE, GELB_FLAECHE, GELB_TEXT
from . import geister  # noqa: E402
from . import bausteine

FEHLER_FARBE = design.ROT
GRAU = design.TEXT_GRAU
WARNUNG = "warnung"         # Anzeige (Text, WARNUNG): Zeile gelb hinterlegt (D4)
VORLAGEN = "baugruppen_vorlagen"
RICHTWERT = (f"<span style='background: {BLAU_FLAECHE}; color: {design.AKZENT}; border-radius: 3px;'>&nbsp;Richtwert&nbsp;"
             "</span>")
DIREKT = "(Baugruppe selbst)"
NAHT_SCHLUESSEL = vorkalk.NAHT_SCHLUESSEL       # neuer Stand, wenn geändert
ARBEITSGAENGE = ("Vorrichten", "Heften", "Richten", "Schleifen", "Verputzen", "Entgraten", "Bohren", "Gewindeschneiden",
                 "Montage", "Prüfen", "Reinigen", "Verpacken", "Vorrichtung", "Programmierung Roboter",
                 "Strahlen (Fremd)", "Verzinken (Fremd)", "Pulverbeschichten (Fremd)")
LANGTEXT = ("beschreibung", "bemerkung", "intern")
STAMM_RECHNEN = {   # Felder der Stammdaten, die die Rechnung ändern: (Platzhalter, Tooltip)
    "serie": ("leer = aus", "Lernkurve: je Verdopplung der Anzahl Baugruppen so viel % weniger Zeit für Schweißen und "
                            "eigene Arbeitsgänge (z. B. 10). Gilt je Staffelstufe mit deren Menge; Fremdleistungen, "
                            "Material und Einmalkosten bleiben"),
    "serie_min": ("leer = 70", "Untergrenze des Serieneffekts in % der Zeit für 1 Stück"),
    "los": ("leer = ein Los je Auftrag", "Rüstzeiten der Arbeitsgänge fallen je Los an: aufrunden(Anzahl ÷ Losgröße) "
                                         "× Rüstzeit; Einmalbeträge (Vorrichtung) bleiben einmal je Auftrag")}
HERKUNFT = {vorkalk.VORSCHLAG: "Vorschlag der Vorkalkulation (gelb, mit „Vorschläge bestätigen“ übernehmen)",
            vorkalk.BESTAETIGT: "Vorschlag bestätigt", vorkalk.HAND: "von Hand (die Vorkalkulation lässt den Wert stehen)",
            bg_mengen.AUTO: "automatisch aus den Einzelteilen (Bezug; eine Menge von Hand stellt auf „von Hand“)"}


def _text(w, stellen=None):
    return zahl_als_text(w, stellen, tausender=False) if isinstance(w, (int, float)) and not isinstance(w, bool) else ""


def _euro(w):
    return zahl_als_text(round(w or 0.0, 2), 2) + " €"


def _min(w):
    return zahl_als_text(round(w or 0.0, 1), 1) + " min"


class Spalte:
    """Spalte einer ZeilenTabelle. typ: text, zahl, ganz, auswahl (optionen() = [(Text, Wert)], frei = eigene Texte
    erlaubt), haken oder anzeige (anzeige(zeile, index) = Text, nur lesen; (Text, True) rot, (Text, WARNUNG) gelb
    hinterlegt mit markierter Zeilennummer). vk: Feld zeigt die Herkunft der Vorkalkulation (Vorschlag gelb, Tooltip
    mit Begründung), siehe ZeilenTabelle.herkunft."""

    def __init__(self, schluessel, titel, typ="text", breite=90, optionen=None, frei=False, anzeige=None, tipp="",
                 vk=False):
        self.schluessel, self.titel, self.typ, self.breite = schluessel, titel, typ, breite
        self.optionen, self.frei, self.anzeige, self.tipp, self.vk = optionen, frei, anzeige, tipp, vk


class ZeilenTabelle(QTableWidget):
    """Tabelle über einer Liste von dicts (self.zeilen): jede Eingabe ändert sofort das dict und ruft geaendert();
    Anzeigespalten werden mit auffrischen() neu beschriftet. Ungültige Zahlen: Feld rot, Wert None, in self.ungueltig.
    herkunft(zeile, schlüssel) = (Status, Begründung) oder None für Spalten mit vk (Vorkalkulation)."""

    def __init__(self, spalten, zeilen, geaendert, herkunft=None):
        super().__init__(0, len(spalten))
        self.spalten, self.zeilen, self.geaendert, self.herkunft = spalten, zeilen, geaendert, herkunft
        self.ungueltig = set()
        self.verstecken = None      # z -> True: Zeile ausblenden (Filter, z. B. nur Teile der Baugruppe)
        self.setHorizontalHeaderLabels([s.titel for s in spalten])
        for c, s in enumerate(spalten):
            self.setColumnWidth(c, s.breite)
            if s.tipp:
                self.horizontalHeaderItem(c).setToolTip(s.tipp)
        self.horizontalHeader().setSectionResizeMode(len(spalten) - 1, QHeaderView.Stretch)
        self.horizontalHeader().setMinimumHeight(40)         # zweizeilige Spaltentitel
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.verticalHeader().setDefaultSectionSize(28)
        self.aufbauen()

    def aufbauen(self):
        self.setRowCount(0)         # alte Felder weg, sonst bleiben sie bis zum nächsten Ereignis sichtbar
        self.setRowCount(len(self.zeilen))
        self.ungueltig = set()
        for r, z in enumerate(self.zeilen):
            for c, s in enumerate(self.spalten):
                f = self._feld(z, s)
                self._zeile_klick(f)
                self.setCellWidget(r, c, f)
        self.auffrischen()
        self.filtern()

    def filtern(self):
        """Zeilen nach self.verstecken aus- bzw. einblenden."""
        for r, z in enumerate(self.zeilen):
            self.setRowHidden(r, bool(self.verstecken and self.verstecken(z)))

    def _zeile_klick(self, f):
        """Klick oder Fokus in ein Feld markiert seine Zeile (die Felder fangen den Klick sonst ab; Patrick 26.10.2026:
        gewählte Zeile im 3D zeigen). Strg: Zeile dazu."""
        for w in (f, getattr(f, "feld", None), f.lineEdit() if isinstance(f, QComboBox) and f.isEditable() else None):
            if w is not None:
                w.installEventFilter(self)

    def eventFilter(self, obj, e):
        if e.type() in (QEvent.FocusIn, QEvent.MouseButtonPress) and isinstance(obj, QWidget):
            pos = self.viewport().mapFromGlobal(obj.mapToGlobal(QPoint(1, 1)))
            r = self.indexAt(pos).row()
            if r >= 0 and r not in self.markierte():
                strg = bool(QApplication.keyboardModifiers() & Qt.ControlModifier)
                self.selectionModel().select(self.model().index(r, 0), (
                    QItemSelectionModel.Select if strg else QItemSelectionModel.ClearAndSelect) | QItemSelectionModel.Rows)
        return super().eventFilter(obj, e)

    def _feld(self, z, s):
        w = z.get(s.schluessel)
        if s.typ == "haken":
            f = QCheckBox()
            f.setChecked(bool(w))
            f.toggled.connect(lambda an, z=z, s=s: self._setzen(z, s, bool(an)))
            huelle = QWidget()
            lay = QHBoxLayout(huelle)
            lay.setContentsMargins(6, 0, 0, 0)
            lay.addWidget(f)
            huelle.feld = f
            return huelle
        if s.typ == "auswahl":
            f = QComboBox()
            f.setEditable(s.frei)
            self._optionen_setzen(f, s, w)
            if s.frei:
                f.currentTextChanged.connect(lambda t, z=z, s=s: self._setzen(z, s, t.strip() or None))
            else:
                f.currentIndexChanged.connect(lambda i, f=f, z=z, s=s: self._setzen(z, s, f.itemData(i)))
            return f
        if s.typ == "anzeige":
            from .angebot_oben import KurzZeile      # zu lang: „…“ und ganzer Text im Tooltip (11.11.2026, L5)
            f = KurzZeile()
            f.setTextFormat(Qt.RichText)
            f.setStyleSheet(f"color: {GRAU}; padding-left: 4px;")
            return f
        f = QLineEdit(_text(w) if s.typ in ("zahl", "ganz") else str(w or ""))
        if s.typ in ("zahl", "ganz"):
            f.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        f.textChanged.connect(lambda t, f=f, z=z, s=s: self._text(f, z, s, t))
        return f

    def _optionen_setzen(self, f, s, w):
        f.blockSignals(True)
        f.clear()
        optionen = list(s.optionen() if callable(s.optionen) else s.optionen or ())
        for text, wert in optionen:
            f.addItem(text, wert)
        i = next((i for i, (_, wert) in enumerate(optionen) if wert == w), -1)
        if i < 0 and w not in (None, ""):
            f.addItem(f"{w} (unbekannt)" if not s.frei else str(w), w)
            i = f.count() - 1
        f.setCurrentIndex(max(i, 0) if optionen or i >= 0 else -1)
        if s.frei:
            f.setEditText(str(w or ""))
        f.blockSignals(False)

    def felder_neu(self, schluessel):
        """Felder einer Spalte aus den Zeilen neu anzeigen (z. B. Menge aus den Einzelteilen), ohne die Tabelle neu
        aufzubauen; ein Feld, in dem gerade getippt wird, bleibt."""
        c = next((c for c, s in enumerate(self.spalten) if s.schluessel == schluessel), None)
        if c is None:
            return
        s = self.spalten[c]
        for r, z in enumerate(self.zeilen):
            f = self.cellWidget(r, c)
            if isinstance(f, QComboBox):
                self._optionen_setzen(f, s, z.get(schluessel))
            elif isinstance(f, QLineEdit) and not f.hasFocus():
                t = _text(z.get(schluessel)) if s.typ in ("zahl", "ganz") else str(z.get(schluessel) or "")
                if f.text() != t:
                    f.blockSignals(True)
                    f.setText(t)
                    f.blockSignals(False)
            elif isinstance(getattr(f, "feld", None), QCheckBox) and f.feld.isChecked() != bool(z.get(schluessel)):
                f.feld.blockSignals(True)
                f.feld.setChecked(bool(z.get(schluessel)))
                f.feld.blockSignals(False)

    def optionen_neu(self):
        """Auswahllisten neu füllen (z. B. nach neuer Unterbaugruppe), gewählte Werte bleiben."""
        for r, z in enumerate(self.zeilen):
            for c, s in enumerate(self.spalten):
                if s.typ == "auswahl" and callable(s.optionen):
                    self._optionen_setzen(self.cellWidget(r, c), s, z.get(s.schluessel))

    def _text(self, f, z, s, t):
        t = t.strip()
        if s.typ in ("zahl", "ganz"):
            try:
                w = zahl_aus_text(t) if t else None
                if w is not None and s.typ == "ganz":
                    w = int(round(w))
                self.ungueltig.discard((id(z), s.schluessel))
                f.setStyleSheet("")
            except ValueError:
                w = None
                self.ungueltig.add((id(z), s.schluessel))
                f.setStyleSheet(f"color: {FEHLER_FARBE};")
            self._setzen(z, s, w)
        else:
            self._setzen(z, s, t or None)

    def _setzen(self, z, s, w):
        if w is None:
            z.pop(s.schluessel, None)
        else:
            z[s.schluessel] = w
        self.geaendert()

    def auffrischen(self):
        self.warnzeilen = set()
        for r, z in enumerate(self.zeilen):
            for c, s in enumerate(self.spalten):
                if s.typ == "anzeige" and s.anzeige:
                    w = self.cellWidget(r, c)
                    t = s.anzeige(z, r)
                    w.setText(html.escape(t[0] if isinstance(t, tuple) else t).replace(html.escape(RICHTWERT), RICHTWERT))
                    art = t[1] if isinstance(t, tuple) else None
                    if art == WARNUNG:
                        self.warnzeilen.add(r)
                        w.setStyleSheet(f"color: {GELB_TEXT}; background: {GELB_FLAECHE}; padding-left: 4px;")
                    else:
                        w.setStyleSheet(f"color: {FEHLER_FARBE if art else GRAU}; padding-left: 4px;")
                elif s.vk and self.herkunft:
                    self._herkunft_zeigen(self.cellWidget(r, c), z, s)
            kopf = self.verticalHeaderItem(r) or QTableWidgetItem(str(r + 1))
            kopf.setText(f"⚠ {r + 1}" if r in self.warnzeilen else str(r + 1))
            kopf.setToolTip("Zeile prüfen (Hinweis)" if r in self.warnzeilen else "")
            kopf.setBackground(stil.farbe(GELB_FLAECHE) if r in self.warnzeilen else QBrush())
            self.setVerticalHeaderItem(r, kopf)

    def _herkunft_zeigen(self, w, z, s):
        """Vorschlag gelb mit Begründung im Tooltip; bestätigt und von Hand normal, Tooltip nennt die Herkunft."""
        if (id(z), s.schluessel) in self.ungueltig:
            return
        h = self.herkunft(z, s.schluessel)
        st, grund = h if h else (None, None)
        stil_neu = f"background: {GELB_FLAECHE}; color: {GELB_TEXT};" if st == vorkalk.VORSCHLAG else ""
        ziel = getattr(w, "feld", w)
        if ziel.styleSheet() != stil_neu:
            ziel.setStyleSheet(stil_neu)
        w.setToolTip(f"{HERKUNFT[st]}: {grund}" if st and grund else HERKUNFT.get(st, ""))

    def zeigen(self, r):
        """Zeile r markieren und hineinscrollen (Sprung vom Status, D4)."""
        if 0 <= r < self.rowCount():
            self.selectRow(r)
            self.scrollTo(self.model().index(r, 0))

    def markierte(self):
        return sorted({i.row() for i in self.selectionModel().selectedRows()})


def teile_markieren(tab, teile, ids):
    """Zeilen der Teile ids (Positions-IDs) in der Teiletabelle tab markieren, ohne Signal (Auswahl im 3D)."""
    sel = tab.selectionModel()
    tab.blockSignals(True)
    tab.clearSelection()
    for r, t in enumerate(teile):
        if t["_id"] in ids and r < tab.rowCount():
            sel.select(tab.model().index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
    tab.blockSignals(False)


def gravierbar(q):
    """Artikelnummer gravierbar: Rohrlaserteil oder Blechteil aus dem Blech-Editor."""
    return not kein_laserteil(q) or blech.lesen(q.get("technik")) is not None


def blech_gravur_alt(q, hoehe):
    """Blechteil, dessen Gravur-Zeile nicht mehr zur Artikelnummer bzw. Schrifthöhe passt (neu schreiben)."""
    e = blech.lesen(q.get("technik"))
    if e is None:
        return False
    z = next((z for z in e.get("konturen") or () if z.get("art") == blech.sw.TEXT_GRAVUR and z.get("artikel")),
             None)
    if not hoehe:
        return z is not None
    return z is None or z.get("text") != str(q.get("artikel") or "").strip() or z.get("hoehe") != hoehe


NAHT_TOLERANZ = 1.0      # mm: gezeichneter Nahtpunkt gilt als am Teil, wenn er so nah an dessen Oberfläche liegt


def _abstand_dreieck(q, a, b, c):
    """Abstand Punkt q zum Dreieck a, b, c (nächster Punkt nach Ericson, Real-Time Collision Detection 5.1.5)."""
    ab, ac, aq = [b[k] - a[k] for k in range(3)], [c[k] - a[k] for k in range(3)], [q[k] - a[k] for k in range(3)]
    dot = lambda u, v: u[0] * v[0] + u[1] * v[1] + u[2] * v[2]  # noqa: E731
    d1, d2 = dot(ab, aq), dot(ac, aq)
    if d1 <= 0 and d2 <= 0:
        return math.dist(q, a)
    bq = [q[k] - b[k] for k in range(3)]
    d3, d4 = dot(ab, bq), dot(ac, bq)
    if d3 >= 0 and d4 <= d3:
        return math.dist(q, b)
    vc = d1 * d4 - d3 * d2
    if vc <= 0 and d1 >= 0 and d3 <= 0:
        v = d1 / (d1 - d3)
        return math.dist(q, [a[k] + v * ab[k] for k in range(3)])
    cq = [q[k] - c[k] for k in range(3)]
    d5, d6 = dot(ab, cq), dot(ac, cq)
    if d6 >= 0 and d5 <= d6:
        return math.dist(q, c)
    vb = d5 * d2 - d1 * d6
    if vb <= 0 and d2 >= 0 and d6 <= 0:
        w = d2 / (d2 - d6)
        return math.dist(q, [a[k] + w * ac[k] for k in range(3)])
    va = d3 * d6 - d5 * d4
    if va <= 0 and d4 - d3 >= 0 and d5 - d6 >= 0:
        w = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        return math.dist(q, [b[k] + w * (c[k] - b[k]) for k in range(3)])
    n = 1.0 / (va + vb + vc)
    v, w = vb * n, vc * n
    return math.dist(q, [a[k] + ab[k] * v + ac[k] * w for k in range(3)])


def _abstand_flaeche(q, p, dreiecke):
    """Kleinster Abstand von q zu den Dreiecken (Punktnummern je 3) im Punktfeld p."""
    beste = math.inf
    for i in range(0, len(dreiecke) - 2, 3):
        a, b, c = (p[3 * dreiecke[i + j]:3 * dreiecke[i + j] + 3] for j in range(3))
        if any(q[k] < min(a[k], b[k], c[k]) - beste or q[k] > max(a[k], b[k], c[k]) + beste for k in range(3)):
            continue                                        # Hüllquader des Dreiecks weiter weg als der beste
        beste = min(beste, _abstand_dreieck(q, a, b, c))
        if beste < 1e-6:
            break
    return beste


class StrukturBaum(QTreeWidget):
    """Baum Baugruppe → Unterbaugruppen → Einzelteile und Nahtgruppen (D1). Einzelteile lassen sich auf eine
    (Unter-)Baugruppe ziehen: verschieben(Positions-ID, Knoten-ID); den Baum baut danach der Dialog neu."""

    def __init__(self, verschieben):
        super().__init__()
        self.verschieben = verschieben
        self.setHeaderLabels(["Struktur", "Menge", "Stück je Baugruppe"])
        self.setColumnWidth(0, 300)
        self.setColumnWidth(1, 60)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)

    def dropEvent(self, e):
        quelle, ziel = self.currentItem(), self.itemAt(e.position().toPoint())
        e.ignore()                  # nichts im Baum selbst verschieben: der Dialog ordnet zu und baut neu auf
        if quelle is None or ziel is None:
            return
        art, pid = quelle.data(0, Qt.UserRole)
        while ziel is not None and ziel.data(0, Qt.UserRole)[0] not in ("bg", "knoten"):
            ziel = ziel.parent()
        if art == "teil" and ziel is not None:
            kn = ziel.data(0, Qt.UserRole)[1]
            QTimer.singleShot(0, lambda: self.verschieben(pid, kn))


class SteckEditor:
    """Steckverbindungen (Plan K2) und Rohre aus den Eingaben für die 3D-Ansicht (B2), gemeinsam für den Editor der
    Schweißbaugruppe und das Fenster „Satz in 3D“ (Patrick 24.10.2026: Schritte eines Editors auch in den anderen).
    Erwartet self.teile (je Teil _id, _q = Position, drin, knoten), self.teile_tab, self.bg['steckverbindungen']
    (Zeilen der Tabelle) und ['stoesse'], self.profile, self.einstellungen, self.netze, self._netz_cache,
    self.nur_lesen und self.aktualisieren()."""
    STECK_WAS = "Baugruppe"     # im Text: „Teile dieser Baugruppe“
    STECK_MARKIEREN = "im Reiter „Struktur und Teile“"
    STECK_OHNE_STOESSE = ("Nur Baugruppen aus dem STEP-Import (Häkchen „als Schweißbaugruppe“) kennen die Lage der "
                          "Rohrenden.")

    # -------------------------------------------------------------- Steckverbindungen (Plan K2)
    def _steck_flach(self, v):
        """Verbindung als Zeile der Tabelle: Aufnahme, Stecker und Ende als eigene Felder."""
        z = copy.deepcopy(v)
        z["_auf"] = (v.get("aufnahme") or {}).get("id")
        z["_st"] = (v.get("stecker") or {}).get("id")
        z["_ende"] = (v.get("stecker") or {}).get("ende") or "a"
        z["_schlitze"], z["_nasen"] = v.get("schlitze") is not False, v.get("nasen") is not False
        return z

    def _steck_daten(self, z):
        """Zeile der Tabelle -> gespeicherte Verbindung (Aufnahme und Stecker mit Position und Unterbaugruppe)."""
        v = {k: w for k, w in z.items() if not k.startswith("_")}
        teile = {t["_id"]: t for t in self.teile}
        for rolle, pid in (("aufnahme", z.get("_auf")), ("stecker", z.get("_st"))):
            t = teile.get(pid)
            v[rolle] = dict(id=pid, pos=t["_q"].get("pos") if t else None, knoten=(t or {}).get("knoten") or "")
        v["stecker"]["ende"] = z.get("_ende") or "a"
        for k in ("schlitze", "nasen"):
            v.pop(k, None)
            if z.get("_" + k) is False:
                v[k] = False
        if str(v.get("marke") or "").strip():       # Montagemarke: Höhe wie die Artikelnummer-Gravur
            v["marke"] = str(v["marke"]).strip()
            v.setdefault("marke_h", self._marke_hoehe())
        else:
            v.pop("marke", None)
            v.pop("marke_h", None)
        return v

    def _marke_hoehe(self):
        try:
            return float(self.einstellungen.get("gravur_schrifthoehe") or steckverbindung.MARKE_HOEHE)
        except (TypeError, ValueError):
            return steckverbindung.MARKE_HOEHE

    def _steck_marke_neu(self, z):
        """Neue Verbindung: Montagemarke, wenn die Einstellung steck_marke an ist (Vorgabe aus). Dasselbe Ende
        desselben Steckers (gleiche Teile, Nasen nur einmal geschnitten) behält seine Zahl, sonst die nächste."""
        if str(self.einstellungen.get("steck_marke") or "nein") == "ja" and not str(z.get("marke") or "").strip():
            gleich = next((y.get("marke") for y in self.bg["steckverbindungen"] if str(y.get("marke") or "").strip()
                           and (y.get("_st"), y.get("_ende")) == (z.get("_st"), z.get("_ende"))), None)
            z["marke"] = gleich or steckverbindung.marke_naechste(self.bg["steckverbindungen"])
        return z

    def steck_pruefen(self, melden=True):
        """„Steckbarkeit prüfen“ (A5): Reihenfolge, in der sich alle Teile stecken lassen (steck_montage), dazu
        Schlitze über anderen Konturen und feste Längsnähte auf Schlitzen oder Nasen. Ergebnis dict(ok, schritte,
        offen, texte) mit Körpernummern; ohne Stöße aus der STEP-Datei nur die örtlichen Prüfungen."""
        from . import steck_montage as sm
        koerper, name = {}, {}
        for t in self.teile:
            if not t.get("drin"):
                continue
            netz = self._netz(t["_id"])
            for j, lage in enumerate(netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else [])):
                nummern = netz.get("koerper") or []
                if j < len(nummern):
                    koerper[str(nummern[j])] = (t["_id"], lage)
                    name[str(nummern[j])] = f"Pos. {t['_q'].get('pos') or ''}"
        verb = [(z.get("_auf"), z.get("_st"), z.get("_ende") or "a") for z in self.bg["steckverbindungen"]]
        kanten = sm.kanten(koerper, self.bg.get("stoesse"), verb)
        erg = sm.reihenfolge(kanten)
        texte = [f"{name.get(k, k)} (Körper {k}): {sm.konflikt(k, erg['schritte'], kanten)}" for k in erg["offen"]]
        eing, _ = self._rohr_eingaben()
        fest = dict(getattr(self, "laengsnaehte", {}) or {})
        for t in self.teile:
            q = t["_q"]
            if t["_id"] not in fest and q.get("naht_vorgabe") == "feste Position" and \
                    isinstance(q.get("naht_winkel"), (int, float)):
                fest[t["_id"]] = q["naht_winkel"]
        for t in self.teile:
            if not t.get("drin") or t["_id"] not in eing:
                continue
            e, lg = eing[t["_id"]]
            profil = self._steck_profil(t["_id"]) or {}
            pos = f"Pos. {t['_q'].get('pos') or ''}"
            texte += [f"{pos}: {x}" for x in sm.schlitz_ueberschneidungen(profil, e, lg)]
            if sm.naht_auf_schlitz(profil, e, lg, fest.get(t["_id"])):
                texte.append(f"{pos}: feste Längsnaht liegt auf einem Schlitz oder einer Nase")
        erg = dict(erg, texte=texte, ok=erg["ok"] and not texte, kanten=len(kanten), name=name)
        if melden:
            if not kanten and not texte:
                kopf = ("Keine Stöße aus der STEP-Datei zu den Steckverbindungen: die Reihenfolge lässt sich nicht "
                        "prüfen; Schlitze und Längsnähte sind in Ordnung.")
            elif erg["ok"]:
                folge = " → ".join(name.get(k, k) for k, _ in erg["schritte"])
                kopf = f"Alle {len(erg['schritte'])} Teile lassen sich stecken. Reihenfolge: {folge}"
            else:
                kopf = "Achtung, so nicht steckbar bzw. nicht sauber:\n" + "\n".join(texte or ["?"])
            bausteine.mitteilen(self, "Steckbarkeit prüfen", kopf)
        return erg

    def marken_nummerieren(self):
        """„Marken nummerieren“: 1, 2, 3 … je Ende eines Steckers (gleiche Zahl auf Schlitz und Nase; Verbindungen
        an demselben Ende gleicher Teile teilen sich die Zahl). Ergebnis: Anzahl der Zahlen."""
        zahl = {}
        for z in self.bg["steckverbindungen"]:
            z["marke"] = zahl.setdefault((z.get("_st"), z.get("_ende")), str(len(zahl) + 1))
        self.steck_tab.aufbauen()
        self.aktualisieren()
        return len(zahl)

    def _steck_profil(self, pid):
        t = next((t for t in self.teile if t["_id"] == pid), None)
        return self.profile.get(t["_q"].get("profil_id")) if t else None

    def _steck_einst(self):
        return {n[6:]: w for n, w in self.einstellungen.items() if n.startswith("steck_")}

    def _steck_fehler(self, z):
        ids = {t["_id"] for t in self.teile if t.get("drin")}
        if z.get("_auf") not in ids or z.get("_st") not in ids:
            return f"Aufnahme und Stecker müssen Teile dieser {self.STECK_WAS} sein"
        if z.get("_nasen") is not False:        # je Ende des Steckers nur eine Verbindung mit Nasen
            for n, y in enumerate(self.bg["steckverbindungen"], 1):
                if y is z:
                    break
                if y.get("_st") == z.get("_st") and y.get("_ende") == z.get("_ende") and y.get("_nasen") is not False:
                    return (f"Ende {'A' if z.get('_ende') == 'a' else 'E'} des Steckers hat schon Nasen aus "
                            f"Steckverbindung {n}: Haken „Nasen schneiden“ weg")
        return steckverbindung.pruefen(self._steck_daten(z), self._steck_profil(z["_auf"]) or {},
                                       self._steck_profil(z["_st"]) or {})

    def _steck_teile(self):
        return [(f"Pos. {t['_q'].get('pos') or ''} {t['_q'].get('artikel') or t['_q'].get('profil_id') or ''}".strip(),
                 t["_id"]) for t in self.teile if t.get("drin") and t["_q"].get("profil_id")]

    def _steck_text(self, z, _r):
        f = self._steck_fehler(z)
        if f:
            return (f, True)
        v = self._steck_daten(z)
        t = steckverbindung.text(v, steckverbindung.masse(v, self._steck_profil(z["_auf"]), self._steck_profil(z["_st"])))
        return t + (f"; {z['_hinweis']}" if z.get("_hinweis") else "")

    def _seite_stecken(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.steck_tab = ZeilenTabelle([
            Spalte("_auf", "Aufnahme\n(Schlitze)", "auswahl", 150, optionen=self._steck_teile),
            Spalte("_st", "Stecker\n(Nasen)", "auswahl", 150, optionen=self._steck_teile),
            Spalte("_ende", "Ende\nStecker", "auswahl", 60, optionen=[("A", "a"), ("E", "b")]),
            Spalte("x", "Lage x auf der\nAufnahme [mm]", "zahl", 95, tipp="Mitte des Steckers ab Ende A der Aufnahme"),
            Spalte("seite", "Seite der\nAufnahme", "auswahl", 80, frei=True,
                   optionen=[(t, t) for t in steckverbindung.SEITEN_KASTEN],
                   tipp="Wand der Aufnahme, an der der Stecker sitzt (Rundrohr: Winkel, z. B. 90°)"),
            Spalte("anzahl", "Nasen", "auswahl", 55, optionen=[(str(n), n) for n in steckverbindung.ANZAHLEN]),
            Spalte("bN", "Nasen-\nbreite [mm]", "zahl", 70,
                   tipp="Höchstens gerade Wandfläche − 2 × Rand (Einstellung steck_nase_rand), breiter wird gekürzt"),
            Spalte("c", "Spiel je\nSeite [mm]", "zahl", 76),
            Spalte("ueberstand", "Über-\nstand [mm]", "zahl", 76),
            Spalte("waende", "Wände mit\nNasen", "auswahl", 75, optionen=[(t, t) for t in steckverbindung.WAENDE],
                   tipp="quer = Wände quer zur Achse der Aufnahme (Vorgabe), längs = um 90° gedreht"),
            Spalte("winkel", "Winkel der\nAchsen [°]", "zahl", 70, tipp="90 = senkrecht, schräg bis 30°"),
            Spalte("_schlitze", "Schlitze\nschneiden", "haken", 65,
                   tipp="Aus: gleiches Teil, die Schlitze schneidet schon eine andere Verbindung"),
            Spalte("_nasen", "Nasen\nschneiden", "haken", 65,
                   tipp="Aus: dieses Ende des Steckers hat die Nasen schon aus einer anderen Verbindung"),
            Spalte("marke", "Montage-\nmarke", "text", 60,
                   tipp="Zahl, die als Gravur neben die Schlitze und auf die Nasenwand des Steckers kommt (leer = keine); "
                        "Höhe wie die Artikelnummer (Einstellung Gravur: Schrifthöhe)"),
            Spalte("_text", "Schlitz und Nasen", "anzeige", 260, anzeige=self._steck_text)],
            self.bg["steckverbindungen"], self.aktualisieren)
        lay.addWidget(self.steck_tab, 1)
        leiste = FlussLayout()
        neu = QPushButton("Steckverbindung hinzufügen")
        neu.setToolTip(f"Zwischen den zwei {self.STECK_MARKIEREN} markierten Teilen (sonst den ersten beiden Rohren "
                       f"der {self.STECK_WAS}); Vorgaben aus den Einstellungen")
        neu.clicked.connect(lambda: self.steck_neu())
        tausch = QPushButton("Aufnahme und Stecker tauschen")
        tausch.clicked.connect(lambda: self.steck_tauschen())
        alle = QPushButton("Alle Stöße stecken")
        alle.setToolTip("Je Rohrende, das in der STEP-Datei auf einem anderen Rohr sitzt, eine Steckverbindung mit "
                        "Lage und Seite aus der Datei (nur aus dem STEP-Import)")
        alle.clicked.connect(lambda: self.steck_alle())
        weg = QPushButton("Markierte entfernen")
        weg.setToolTip("Schlitze und Nasen fallen beim Speichern in beiden Teilen weg")
        weg.clicked.connect(lambda: self.steck_entfernen())
        marken = QPushButton("Marken nummerieren")
        marken.setToolTip("Montagemarken 1, 2, 3 … für alle Verbindungen: dieselbe Zahl wird neben die Schlitze der "
                          "Aufnahme und auf die Nasenwand des Steckers graviert")
        marken.clicked.connect(lambda: self.marken_nummerieren())
        pruef = QPushButton("Steckbarkeit prüfen")
        pruef.setToolTip("Lassen sich alle Teile nacheinander stecken (jedes Teil in eine Richtung)? Dazu Schlitze "
                         "über anderen Konturen und feste Längsnähte auf Schlitzen oder Nasen")
        pruef.clicked.connect(lambda: self.steck_pruefen())
        for b in (neu, alle, tausch, marken, weg):
            b.setEnabled(not self.nur_lesen if hasattr(self, "nur_lesen") else True)
            leiste.addWidget(b)
        leiste.addWidget(pruef)             # Prüfen geht auch nur lesend
        leiste.addStretch(1)
        lay.addLayout(leiste)
        lay.addWidget(hilfe.Hinweis(
            "Der Stecker stößt mit einem Ende an die Aufnahme. Beim Speichern bekommt die Aufnahme je Nase einen "
            "Schlitz (Rechteck mit Spiel), das Ende des Steckers die Nasen; Schneidweg, Einstiche und die Länge des "
            "Steckers werden neu gerechnet. Lage x und Seite: Mitte des Steckers auf der Aufnahme.",
            schluessel="baugruppe_steckverbindungen"))
        return w

    def steck_neu(self, auf=None, st=None, **werte):
        """Neue Steckverbindung (auf/st = Positions-IDs; ohne: markierte Teile bzw. die ersten beiden Rohre). Der
        Stecker ist das zweite Teil. Ergebnis: Kennung oder None."""
        if auf is None or st is None:
            rohre = [t for t in self.teile if t.get("drin") and (self.profile.get(t["_q"].get("profil_id")) or {})
                     .get("form") in steckverbindung.FORMEN]
            mark = [self.teile[r] for r in self.teile_tab.markierte() if r < len(self.teile)]
            wahl = [t for t in mark if t in rohre] if len(mark) == 2 else rohre[:2]
            if len(wahl) < 2:
                einblendung.melden(self, f"Die {self.STECK_WAS} braucht zwei Rohre (Quadrat-, "
                                        f"Rechteck- oder Rundrohr); {self.STECK_MARKIEREN} zwei markieren.")
                return None
            auf, st = wahl[0]["_id"], wahl[1]["_id"]
        teile = {t["_id"]: t["_q"] for t in self.teile}
        v = steckverbindung.neu(teile[auf], teile[st], self._steck_profil(st) or {}, self._steck_einst(),
                                **werte) if (self._steck_profil(st) or {}).get("form") in steckverbindung.FORMEN \
            else dict(id=baugruppe.neue_id(), aufnahme=dict(id=auf), stecker=dict(id=st, ende=werte.get("ende") or "a"),
                      anzahl=2, c=0.1, **{k: w for k, w in werte.items() if k in ("x", "seite") and w is not None})
        self.bg["steckverbindungen"].append(self._steck_marke_neu(self._steck_flach(v)))
        self.steck_tab.aufbauen()
        self.aktualisieren()
        return v["id"]

    def steck_plan(self, teilen=False, _gedreht=False):
        """Steckverbindungen aus den Stößen der STEP-Messung (bg['stoesse']: Rohrende an Rohrwand, Körpernummern), wie
        „Alle Stöße stecken“ sie anlegt: ([dict(auf, st, ende, x, seite, winkel, schlitze, nasen, nasen_werte,
        koerper)], Zahl der Stöße ohne Rohr). Nasen nie in die Außenwand (steckverbindung.nasen_wahl, an Ecken
        nasen_wahl_ecke). Gleiche Teile (eine Position, mehrere Körper) tragen dieselben Schlitze und Nasen: Körper
        mit anderer Lage von Schlitzen oder Nasen kommen mit teilen=True in eigene Positionen (Patrick 25.10.2026,
        self.steck_trennen = [(Positions-ID, [Körpergruppen])], neue IDs '<ID>~<n>'), sonst bekommen nur die Körper
        wie der erste Verbindungen. Schon vorhandene Verbindungen bleiben (nicht im Plan). None ohne Stöße."""
        stoesse = [s_ for s_ in self.bg.get("stoesse") or () if isinstance(s_, dict)]
        self.steck_ohne_nase, self.steck_trennen = 0, []
        if not stoesse:
            return None, 0
        besitzer = {}
        for t in self.teile:
            if t.get("drin") and (self._steck_profil(t["_id"]) or {}).get("form") in steckverbindung.FORMEN:
                for k in self._netz(t["_id"]).get("koerper") or ():
                    besitzer.setdefault(str(k), set()).add(t["_id"])
        einst = self._steck_einst()
        liste, weg = [], 0
        trafo = getattr(self, "_steck_trafo", None) or {}
        for s_ in stoesse:
            auf_, st_ = besitzer.get(str(s_.get("aufnahme"))) or (), besitzer.get(str(s_.get("stecker"))) or ()
            ende = s_.get("ende") if s_.get("ende") in ("a", "b") else None
            if len(auf_) != 1 or len(st_) != 1 or not ende or not isinstance(s_.get("z"), (int, float)):
                weg += 1
                continue
            auf, st = next(iter(auf_)), next(iter(st_))
            if self._steck_profil(auf).get("form") == "Rundrohr":
                seite = skizze.winkel_text(s_["winkel"]) if isinstance(s_.get("winkel"), (int, float)) else None
            else:
                seite = steckverbindung.SEITE_STEP.get(s_.get("seite"))
            x = round(float(s_["z"]), 1)
            dreh_a, dreh_s = trafo.get(str(s_.get("aufnahme"))), trafo.get(str(s_.get("stecker")))
            if dreh_a:                  # Aufnahme gedreht/gewendet (_steck_drehen): Seite und x im neuen Rohrsystem
                seite, x = steckverbindung.seite_drehen(seite, *dreh_a[:2]), round(dreh_a[2] - x, 1) if dreh_a[1] else x
            if dreh_s and dreh_s[1]:
                ende = "b" if ende == "a" else "a"
            w = s_.get("achswinkel")
            winkel = round(w, 1) if isinstance(w, (int, float)) and steckverbindung.WINKEL_MIN <= w < 89.5 else None
            kontakt = self._steck_kontakt(auf, s_.get("aufnahme"), st, s_.get("stecker"), ende)
            if kontakt and winkel is None and 0 <= kontakt["w"] <= kontakt["laenge"]:
                x = round(kontakt["w"], 1)      # Mitte des Steckers (der Kontakt ist an Ecken nur ein Teil davon)
            liste.append(dict(auf=auf, st=st, ende=ende, x=x, seite=seite, winkel=winkel, kontakt=kontakt,
                              k_auf=str(s_.get("aufnahme")), k_st=str(s_.get("stecker"))))
        # Nasen je Körper und Ende des Steckers
        enden = {}
        for e in liste:
            enden.setdefault((e["k_st"], e["ende"]), []).append(e)
        muster = {}                 # (Körper, Ende) -> Nasen am Stecker (Winkelmenge, Werte)
        for (k_st, ende), es in enden.items():
            profil_s = self._steck_profil(es[0]["st"]) or {}
            mit = [e for e in es if e.get("kontakt") and (self._steck_profil(e["auf"]) or {}).get("form")
                   in steckverbindung.FORMEN]
            if profil_s.get("form") not in steckverbindung.FORMEN or not mit:
                for e in es:
                    e["traegt"] = e is es[0]
                continue
            v = steckverbindung.vorgaben(profil_s, einst)
            kont = [dict(e["kontakt"], profil_a=self._steck_profil(e["auf"])) for e in mit]
            try:
                if len(mit) == 1:
                    werte, seiten, hinweis = steckverbindung.nasen_wahl(v, profil_s, kont, einst.get("nase_min"))
                    wahl = [dict(werte, traegt=True, **({"nase_seite": -1} if werte.get("anzahl") == 1
                                                         and seiten[0] < 0 else {}))] if werte else [None]
                else:
                    wahl, hinweis = steckverbindung.nasen_wahl_ecke(v, profil_s, kont, einst.get("nase_min"))
            except ValueError:
                continue
            for e, x in zip(mit, wahl):
                if x is None:
                    e["_weg"] = True
                    self.steck_ohne_nase += 1
                    continue
                e["nasen_werte"] = {n: w for n, w in x.items() if n != "traegt"}
                e["traegt"], e["hinweis"] = x["traegt"], hinweis
                if x["traegt"]:
                    muster[(k_st, ende)] = (steckverbindung.nasen_winkel_menge(x, e["kontakt"]["phi"],
                                                                               profil_s.get("form")),
                                            round(x.get("bN") or 0, 1))
        liste = [e for e in liste if not e.get("_weg")]
        # Schlitze je Körper der Aufnahme
        schlitz = {}
        for e in liste:
            pa, ps = self._steck_profil(e["auf"]) or {}, self._steck_profil(e["st"]) or {}
            if ps.get("form") not in steckverbindung.FORMEN or pa.get("form") not in steckverbindung.FORMEN:
                continue
            v = dict(steckverbindung.vorgaben(ps, einst), id="x", x=e["x"], seite=e["seite"],
                     **({"winkel": e["winkel"]} if e["winkel"] is not None else {}), **(e.get("nasen_werte") or {}))
            try:
                zeilen = steckverbindung.schlitz_zeilen(v, pa, ps)
            except ValueError:
                continue
            schlitz.setdefault(e["k_auf"], []).extend(
                {n: w for n, w in z.items() if n not in ("quelle", "text")} for z in zeilen)
        vorhanden = self.bg["steckverbindungen"]
        belegt = {z.get("_auf") for z in vorhanden} | {z.get("_st") for z in vorhanden}
        if not _gedreht and self._steck_drehen(muster, schlitz, belegt):
            return self.steck_plan(teilen, _gedreht=True)
        # gleiche Teile: Körper nach Schlitzen und Nasen gruppieren
        gruppe_von, vertreter = {}, set()
        for t in self.teile:
            pid = t["_id"]
            koerper = [str(k) for k in self._netz(pid).get("koerper") or ()]
            if not t.get("drin") or not koerper:
                continue
            gruppen = {}
            for k in koerper:
                kennung = json.dumps([muster.get((k, "a")), muster.get((k, "b")),
                                      sorted(json.dumps(z, sort_keys=True) for z in schlitz.get(k) or ())])
                gruppen.setdefault(kennung, []).append(k)
            reihe = list(gruppen.values())
            if len(reihe) > 1 and teilen and pid not in belegt:
                self.steck_trennen.append((pid, reihe))
                for n, gr in enumerate(reihe):
                    for k in gr:
                        gruppe_von[k] = pid if n == 0 else f"{pid}~{n}"
                    vertreter.add(gr[0])
            else:
                erste = next((gr for gr in reihe if koerper[0] in gr), reihe[0])
                for k in koerper:
                    gruppe_von[k] = pid
                vertreter.add(erste[0])
                if len(reihe) > 1:      # ohne Teilen: nur die Körper wie der erste
                    for gr in reihe:
                        if gr is not erste:
                            for k in gr:
                                gruppe_von[k] = None
        schlitze = {(z.get("_auf"), round(float(z.get("x") or 0)), str(z.get("seite") or ""))
                    for z in vorhanden if z.get("_schlitze") is not False}
        nasen = {(z.get("_st"), z.get("_ende")) for z in vorhanden if z.get("_nasen") is not False}
        plan = []
        for e in liste:
            auf, st = gruppe_von.get(e["k_auf"]), gruppe_von.get(e["k_st"])
            if auf is None or st is None:
                continue
            mit_schlitz = e["k_auf"] in vertreter and (auf, round(e["x"]), str(e["seite"] or "")) not in schlitze
            mit_nasen = e["k_st"] in vertreter and e.get("traegt", True) and (st, e["ende"]) not in nasen
            if not (mit_schlitz or mit_nasen):
                continue
            plan.append(dict(auf=auf, st=st, ende=e["ende"], x=e["x"], seite=e["seite"], schlitze=mit_schlitz,
                             nasen=mit_nasen, schlitz_ort=e["k_auf"] in vertreter, winkel=e["winkel"],
                             nasen_werte=e.get("nasen_werte"), hinweis=e.get("hinweis"),
                             koerper=[e["k_auf"], e["k_st"]]))
            schlitze.add((auf, round(e["x"]), str(e["seite"] or "")))
            if mit_nasen:
                nasen.add((st, e["ende"]))
        return plan, weg

    def _steck_drehen(self, muster, schlitz, belegt):
        """Gleiche Rohre, die nur gedreht oder gewendet eingebaut sind (keine eigenen Konturen, gerade Enden), sind
        keine verschiedenen Teile: ihre Einbaulage so drehen/wenden (steckverbindung.gleich_lagen/lage_drehen), dass
        Nasen und Schlitze wie beim ersten Körper liegen; die Lage geht mit OK in das Netz (self.steck_lagen). True,
        wenn eine Lage geändert wurde (dann steck_plan neu)."""
        geaendert = False
        for t in self.teile:
            pid = t["_id"]
            netz = self._netz(pid)
            koerper = [str(k) for k in netz.get("koerper") or ()]
            lagen = netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else [])
            profil = self._steck_profil(pid) or {}
            if (not t.get("drin") or len(koerper) < 2 or len(lagen) != len(koerper) or pid in belegt
                    or profil.get("form") not in steckverbindung.FORMEN or not netz.get("p")
                    or not self._steck_symmetrisch(t, profil)):
                continue
            laenge = max(netz["p"][2::3])
            quadrat = abs(steckverbindung._z(profil.get("a")) - steckverbindung._z(profil.get("b") or profil.get("a"))) < 1e-6

            def varianten(k):
                return steckverbindung.gleich_lagen(muster.get((k, "a")), muster.get((k, "b")), schlitz.get(k) or [],
                                                    laenge, profil.get("form"), quadrat)
            alle = {k: varianten(k) for k in koerper}
            if len({v[0][0] for v in alle.values()}) < 2:
                continue                # schon alle gleich
            ziele, neu = [], list(lagen)        # je Gruppe die Kennung ihres ersten Körpers
            for j, k in enumerate(koerper):
                treffer = next(((d, w) for kenn, d, w in alle[k] if kenn in ziele), None)
                if treffer is None:
                    ziele.append(alle[k][0][0])
                elif treffer[0] or treffer[1]:
                    neu[j] = steckverbindung.lage_drehen(lagen[j], treffer[0], treffer[1], laenge)
                    self.__dict__.setdefault("_steck_trafo", {})[k] = (treffer[0], treffer[1], laenge)
            if neu != list(lagen):
                self._netz_cache[pid] = dict(netz, lagen=neu, lage=neu[0])
                self.__dict__.setdefault("steck_lagen", {})[pid] = dict(zip(koerper, neu))
                geaendert = True
        if geaendert:
            self.__dict__.pop("_rohr_cache", None)
        return geaendert

    def _steck_symmetrisch(self, t, profil):
        """True, wenn das Rohr ohne die Steckverbindungen keine eigenen Konturen, zwei gerade Enden und keine
        Vorgabe für die Schweißnaht der Lieferstange hat (die würde mitgedreht)."""
        from .baugruppe_ansicht import eingaben_stecken
        if t["_q"].get("naht_vorgabe"):
            return False
        e = (eingaben_stecken({t["_id"]: t["_q"]}, [], lambda _: profil).get(t["_id"]) or (None,))[0]
        if not e or e.get("konturen") or e.get("biegerohr"):
            return False
        return all(not (e.get(s) or {}).get("winkel") and (e.get(s) or {}).get("form") in (None, "", "gerade")
                   for s in ("a", "b"))

    def steck_teilen(self):
        """Die in steck_plan gefundenen Trennungen ausführen (im Speicher, mit OK in die Positionen): je weitere
        Körpergruppe ein neues Teil '<ID>~<n>' mit diesen Körpern, das alte behält die erste Gruppe. Ergebnis: Zahl
        der neuen Teile."""
        neu = 0
        for pid, gruppen in self.steck_trennen or ():
            t = next((x for x in self.teile if x["_id"] == pid), None)
            if t is None:
                continue
            netz = self._netz(pid)
            lagen = netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else [])
            koerper = [str(k) for k in netz.get("koerper") or ()]
            gesamt = len(koerper) or 1
            je_alt = t.get("je") or gesamt
            stelle = self.teile.index(t)
            for n, gr in enumerate(gruppen):
                idx = [koerper.index(k) for k in gr if k in koerper]
                teil_netz = dict(netz, lage=lagen[idx[0]] if idx and idx[0] < len(lagen) else netz.get("lage"),
                                 koerper=[netz["koerper"][j] for j in idx])
                if len(idx) > 1:
                    teil_netz["lagen"] = [lagen[j] for j in idx if j < len(lagen)]
                else:
                    teil_netz.pop("lagen", None)
                je = max(1, round(je_alt * len(idx) / gesamt))
                if n == 0:
                    self._netz_cache[pid] = teil_netz
                    t["_q"] = dict(t["_q"], je_satz=len(idx))
                    t["je"] = je
                    continue
                nid = f"{pid}~{n}"
                self._netz_cache[nid] = teil_netz
                q = dict(t["_q"], id=nid, je_satz=len(idx))
                self.teile.insert(stelle + n, dict(t, _id=nid, _q=q, je=je))
                self.__dict__.setdefault("steck_getrennt", []).append(dict(von=pid, neu=nid, koerper=list(gr)))
                neu += 1
        self.steck_trennen = []
        self.__dict__.pop("_rohr_cache", None)
        return neu

    def _steck_kontakt(self, auf, k_auf, st, k_st, ende):
        """Lage des Steckerendes auf der Aufnahme aus den Einbaulagen der STEP-Messung (für steckverbindung.nasen_wahl):
        dict(w, q, laenge, halb, quer, phi) oder None."""
        from .baugruppe_ansicht import _lage_achsen

        def lage(pid, k):
            n = self._netz(pid)
            lagen = n.get("lagen") or ([n["lage"]] if n.get("lage") else [])
            nummern = [str(x) for x in n.get("koerper") or ()]
            j = nummern.index(str(k)) if str(k) in nummern else 0
            return (lagen[j] if j < len(lagen) else None), n

        def dot(a, b):
            return sum(x * y for x, y in zip(a, b))
        try:
            (la, na), (ls, ns) = lage(auf, k_auf), lage(st, k_st)
            if not la or not ls or len(la) != 9 or len(ls) != 9 or not na.get("p") or not ns.get("p"):
                return None
            oa, xa, ya, za = _lage_achsen(la)
            os_, xs, ys, zs = _lage_achsen(ls)
            pa, ps = na["p"], ns["p"]
            laenge_s = max(ps[2::3])
            ende_p = os_ if ende == "a" else tuple(os_[i] + zs[i] * laenge_s for i in range(3))
            d = [ende_p[i] - oa[i] for i in range(3)]
            w = dot(d, za)
            ein = list(zs) if ende == "b" else [-x for x in zs]         # vom Ende in die Aufnahme
            n_k = [ein[i] - dot(ein, za) * za[i] for i in range(3)]
            hx, hy = max(abs(v) for v in pa[0::3]), max(abs(v) for v in pa[1::3])
            if abs(dot(n_k, xa)) / hx >= abs(dot(n_k, ya)) / hy:        # Stoßwand: Normale X, Breite längs Y
                t, halb = ya, hy
            else:
                t, halb = xa, hx
            if (self._steck_profil(auf) or {}).get("form") == "Rundrohr":
                laenge_n = math.sqrt(dot(n_k, n_k)) or 1.0
                n1 = [x / laenge_n for x in n_k]
                t = [za[1] * n1[2] - za[2] * n1[1], za[2] * n1[0] - za[0] * n1[2], za[0] * n1[1] - za[1] * n1[0]]
                halb = max(hx, hy)
            q = dot(d, t)
            # Querschnitt des Steckers: Ausdehnung längs der Aufnahme (Abstand der 'quer'-Wände) und quer dazu
            sx, sy = max(abs(v) for v in ps[0::3]) * 2, max(abs(v) for v in ps[1::3]) * 2
            ax = abs(dot(xs, za)) >= abs(dot(ys, za))
            abstand, breite = (sx, sy) if ax else (sy, sx)
            phi = math.degrees(math.atan2(-dot(za, xs), dot(za, ys)))     # wie baugruppe_ansicht.nasen_winkel
            return dict(w=w, q=q, laenge=max(pa[2::3]), halb=halb, quer=(breite, abstand), phi=phi)
        except (ValueError, TypeError, KeyError, IndexError, ZeroDivisionError):
            return None

    def steck_schnitte(self, e):
        """Schlitze/Nasen eines Plan-Eintrags gegen die jetzt vorhandenen Verbindungen neu bestimmen (wer nur einen
        späteren Vorschlag übernimmt, braucht dessen Schlitze und Nasen selbst). None: beides gibt es schon."""
        vorhanden = self.bg["steckverbindungen"]
        mit_schlitz = e.get("schlitz_ort", e["schlitze"]) and not any(
            z.get("_schlitze") is not False and (z.get("_auf"), round(float(z.get("x") or 0)), str(z.get("seite") or ""))
            == (e["auf"], round(e["x"]), str(e["seite"] or "")) for z in vorhanden)
        mit_nasen = not any(z.get("_nasen") is not False and (z.get("_st"), z.get("_ende")) == (e["st"], e["ende"])
                            for z in vorhanden)
        if not (mit_schlitz or mit_nasen):
            return None
        return dict(e, schlitze=bool(mit_schlitz), nasen=mit_nasen)

    def steck_zeile(self, e):
        """Zeile der Tabelle Steckverbindungen für einen Eintrag von steck_plan (noch nicht angelegt)."""
        teile = {t["_id"]: t["_q"] for t in self.teile}
        profil = self._steck_profil(e["st"]) or {}
        if profil.get("form") in steckverbindung.FORMEN:
            v = steckverbindung.neu(teile[e["auf"]], teile[e["st"]], profil, self._steck_einst(), ende=e["ende"],
                                    x=e["x"], seite=e["seite"])
        else:
            v = dict(id=baugruppe.neue_id(), aufnahme=dict(id=e["auf"]), stecker=dict(id=e["st"], ende=e["ende"]),
                     anzahl=2, c=0.1, x=e["x"], seite=e["seite"])
        if e.get("winkel") is not None:
            v["winkel"] = e["winkel"]
        if e.get("nasen_werte"):
            v.update(e["nasen_werte"])
        if e.get("koerper"):
            v["koerper"] = list(e["koerper"])         # Körper der Aufnahme und des Steckers (Winkel der Nasen)
        z = self._steck_flach(v)
        z["_schlitze"], z["_nasen"] = e["schlitze"], e["nasen"]
        if e.get("hinweis"):
            z["_hinweis"] = e["hinweis"]
        return self._steck_marke_neu(z)

    def steck_alle(self, melden=True):
        """„Alle Stöße stecken“: je Stoß der STEP-Messung eine Verbindung mit Lage, Seite und Achswinkel aus der Datei
        (steck_plan). Ergebnis: (neu, übersprungen)."""
        plan, weg = self.steck_plan(teilen=not getattr(self, "nur_lesen", False))
        getrennt = self.steck_teilen() if plan is not None else 0
        if plan is None:
            if melden:
                einblendung.melden(self, f"Keine Stöße aus der STEP-Datei: "
                                        f"{self.STECK_OHNE_STOESSE} Sonst mit „Steckverbindung hinzufügen“ anlegen.")
            return 0, 0
        for e in plan:
            self.bg["steckverbindungen"].append(self.steck_zeile(e))
        neu = len(plan)
        if getrennt and hasattr(getattr(self, "teile_tab", None), "aufbauen"):     # Satz: aktualisieren füllt neu
            self.teile_tab.aufbauen()
        self.steck_tab.aufbauen()
        self.aktualisieren()
        if melden:
            ohne = getattr(self, "steck_ohne_nase", 0)
            geaendert = sum(1 for z in self.bg["steckverbindungen"][-neu:] if z.get("_hinweis")) if neu else 0
            einblendung.melden(self, f"{neu} Steckverbindung(en) angelegt"
                                    + (f", {weg} Stoß/Stöße nicht zuordenbar (Teil fehlt in der {self.STECK_WAS} oder ist "
                                       "kein Rohr)" if weg else "")
                                    + (f", {geaendert} mit Nasen um 90° versetzt bzw. nur einer Nase (sonst in der "
                                       "Außenwand)" if geaendert else "")
                                    + (f", {ohne} ohne Steckverbindung (keine Nase passt in die Stoßwand)" if ohne else "")
                                    + (f", {getrennt} neue Position(en): gleiche Teile mit anderer Lage der Nasen "
                                       "oder Schlitze geteilt (mit OK)" if getrennt else "")
                                    + ". Lage und Seite bitte prüfen.")
        return neu, weg

    def steck_entfernen(self):
        for r in reversed(self.steck_tab.markierte()):
            del self.bg["steckverbindungen"][r]
        self.steck_tab.aufbauen()
        self.aktualisieren()

    def steck_tauschen(self, zeilen=None):
        for r in zeilen if zeilen is not None else self.steck_tab.markierte():
            z = self.bg["steckverbindungen"][r]
            v = steckverbindung.tauschen(self._steck_daten(z), self._steck_profil(z.get("_auf")) or {},
                                         self._steck_einst()) if self._steck_profil(z.get("_auf")) else None
            if v:
                self.bg["steckverbindungen"][r] = self._steck_flach(v)
        self.steck_tab.aufbauen()
        self.aktualisieren()

    def _netz(self, pid):
        if pid not in self._netz_cache:
            from .ansicht3d import entpacken
            self._netz_cache[pid] = entpacken(self.netze.get(pid)) or {}
        return self._netz_cache[pid]

    def _rohr_eingaben(self):
        """Eingaben und Länge der Rohre mit den Steckverbindungen des Editors {Positions-ID: (Eingaben, Länge)} und
        die Winkel der Nasen {Positions-ID: {Ende: Winkel}} (für 3D und STEP-Export)."""
        from .baugruppe_ansicht import eingaben_stecken, nasen_winkel
        drin = {t["_id"]: t["_q"] for t in self.teile if t.get("drin") and self._steck_profil(t["_id"])}
        verbindungen = [self._steck_daten(z) for z in self.bg.get("steckverbindungen") or ()
                        if z.get("_auf") in drin and z.get("_st") in drin]
        eing = eingaben_stecken(drin, verbindungen, self._steck_profil)
        winkel = {}
        for v in verbindungen:
            if v.get("nasen") is False:
                continue
            auf, st = self._netz(v["aufnahme"]["id"]), self._netz(v["stecker"]["id"])
            k_auf, k_st = (list(v.get("koerper") or ()) + [None, None])[:2]
            la, ls = _lage_des(auf, k_auf), _lage_des(st, k_st)
            w = nasen_winkel(v, la, ls, (self._steck_profil(v["stecker"]["id"]) or {}).get("form"))
            if w is not None:
                winkel.setdefault(v["stecker"]["id"], {})[v["stecker"]["ende"]] = w
        return eing, winkel

    def _rohr_modelle(self):
        """Rohre aus den Eingaben (B2): {Positions-ID: Netz im Rohrsystem} mit den Steckverbindungen des Editors;
        Teile ohne Eingaben, Biegerohr, Knickrahmen oder mit Anbauteilen fehlen (dort bleibt das STEP-Netz)."""
        from . import rohr3d
        from .baugruppe_ansicht import eigenes_modell, rohr_netz
        eing, winkel = self._rohr_eingaben()
        cache = self.__dict__.setdefault("_rohr_cache", {})
        out = {}
        for pid, (e, laenge) in eing.items():
            if not eigenes_modell(e, self._netz(pid)) or not laenge:
                continue
            schluessel = json.dumps([e, laenge, winkel.get(pid)], sort_keys=True, default=str)
            if (cache.get(pid) or (None,))[0] != schluessel:
                n = rohr_netz(e, self._steck_profil(pid), laenge, winkel.get(pid))
                cache[pid] = (schluessel, rohr3d.mit_step(n, self._netz(pid), e, self._steck_profil(pid), laenge))
            if cache[pid][1]:
                out[pid] = cache[pid][1]
        return out



def _lage_des(netz, koerper=None):
    """Einbaulage des Körpers koerper eines Teils (sonst die erste)."""
    lagen = netz.get("lagen") or [netz.get("lage")]
    nummern = [str(k) for k in netz.get("koerper") or ()]
    j = nummern.index(str(koerper)) if koerper is not None and str(koerper) in nummern else 0
    return lagen[j] if j < len(lagen) else lagen[0]


def knick_messwerte(teile, netz, profil):
    """Je Körper der Teile (teile = [(Positions-ID, Position)], netz(pid) = entpacktes Netz mit lage bzw. lagen,
    profil(pid) = Profil der Stammdaten) Messwerte wie aus der STEP-Messung für knickverbindung.kette: Profil, Länge,
    Lage und die Gehrungen der Enden aus den Eingaben der Position. pid und lage_nr sagen, welcher Körper es ist."""
    out = []
    for pid, q in teile:
        n, p, e = netz(pid) or {}, profil(pid) or {}, schneidweg.lesen(q.get("technik"))
        liste = [dict(art=art, form="Gehrung", gehrung=x["winkel"], richtung=x["richtung"])
                 for art, x in (("Ende A", e.get("a") or {}), ("Ende B", e.get("b") or {}))
                 if x.get("winkel") and x.get("richtung") is not None and x.get("achse") != schneidweg.ACHSE_ZWEI]
        lagen = n.get("lagen") or ([n["lage"]] if n.get("lage") else [None])
        koerper = n.get("koerper") or []
        for j, lage in enumerate(lagen):
            mehr = f" ({j + 1}/{len(lagen)})" if len(lagen) > 1 else ""
            out.append(dict(artikel=f"Pos. {_text(q.get('pos'))} {q.get('artikel') or ''}".strip() + mehr,
                            koerper=koerper[j] if j < len(koerper) else None, profilform=p.get("form"),
                            abm_a=p.get("a"), abm_b=p.get("b"), wandstaerke=p.get("wand"), laenge=q.get("laenge"),
                            _netz=dict(n, lage=lage) if lage else None, konturen_liste=json.dumps(liste), pid=pid,
                            lage_nr=j))
    return out


def knick_grund(q):
    """Grund, warum die Position nicht in einen Knickrahmen kann, oder None."""
    e = schneidweg.lesen(q.get("technik"))
    if e.get("knickrahmen"):
        return "ist schon ein Knickrahmen"
    if steckverbindung.rollen(q.get("technik")):
        return "hat eine Steckverbindung (erst entfernen)"
    return None


class KnickEditor:
    """Knickrahmen aus markierten Rohren mit Gehrung (Patrick 24.10.2026, wie im STEP-Prüfdialog), gemeinsam für das
    Fenster „Satz in 3D“ und den Editor der Schweißbaugruppe. Erwartet wie SteckEditor self.teile, self.teile_tab,
    self.bg['steckverbindungen'], self._netz, self._steck_profil, self.einstellungen, self.nur_lesen und
    self.aktualisieren(); neue Rahmen stehen in self.knicke (mit OK: angebot_fenster.knicke_anwenden)."""

    def knick_knoepfe(self):
        """Leiste mit „Knickrahmen erstellen …“ und „Knickrahmen lösen“."""
        zeile = QHBoxLayout()
        self.knick_knopf = QPushButton("Knickrahmen erstellen …")
        self.knick_knopf.setToolTip("Markierte Quadrat- oder Rechteckrohre, die mit Gehrung aneinanderstoßen, werden ein "
                                    "Knickrahmen: eine Position mit dem gestreckten Rohr und einem V-Ausschnitt je Ecke")
        self.knick_knopf.clicked.connect(lambda: self.knick_erstellen())
        self.knick_weg_knopf = QPushButton("Knickrahmen lösen")
        self.knick_weg_knopf.setToolTip("Knickrahmen der markierten Teile wieder lösen (nur die in diesem Fenster "
                                        "erstellten)")
        self.knick_weg_knopf.clicked.connect(self.knick_loesen)
        for k in (self.knick_knopf, self.knick_weg_knopf):
            k.setEnabled(not self.nur_lesen)
            zeile.addWidget(k)
        if not funktionen.an("funktion_knick_steck"):      # Funktion ausgeschaltet: nur „lösen“ bleibt
            self.knick_knopf.hide()
        # Teilefamilie (CAD-010, Plan N4 16.11.2026): aus dem markierten Teil weitere Teile in dieser Baugruppe
        self.familien = []
        self.familie_knopf = QPushButton("Teilefamilie …")
        self.familie_knopf.setToolTip("Aus dem markierten Teil weitere Teile mit anderer Länge, Lochzahl, Profil oder "
                                      "Werkstoff (Wertetabelle, auch aus Excel); mit OK kommen sie als neue Positionen "
                                      "in diese Baugruppe bzw. diesen Satz")
        self.familie_knopf.clicked.connect(lambda: self.teilefamilie_teil())
        self.familie_knopf.setEnabled(not self.nur_lesen and hasattr(self.parent(), "familie_fenster"))
        zeile.addWidget(self.familie_knopf)
        if hasattr(self, "vorschlag_knopf"):        # Vorschläge (P1) in derselben Leiste
            zeile.addWidget(self.vorschlag_knopf())
            self.vorschlag_info = QLabel()
            self.vorschlag_info.setObjectName("nebentext")
            zeile.addWidget(self.vorschlag_info, 1)
        zeile.addStretch(1)
        return zeile

    def teilefamilie_teil(self, dialog=None, melden=True):
        """Teilefamilie aus dem markierten Teil (Reiter Teile oder Klick im 3D): Fenster mit Wertetabelle; die Zeilen
        merkt sich das Fenster (self.familien), angelegt wird mit OK (angebot_fenster.familien_aus_baugruppe).
        Ergebnis: Anzahl Zeilen bzw. Text, warum es nicht geht."""
        seite = self.parent()
        if self.nur_lesen or not hasattr(seite, "familie_fenster"):
            return 0
        teile = [self.teile[r] for r in self.teile_tab.markierte() if r < len(self.teile)]
        if not teile and getattr(self, "wahl_3d", None):
            teile = [t for t in self.teile if t["_id"] in self.wahl_3d]
        if len(teile) != 1:
            return self._knick_melden("Genau ein Teil markieren (Reiter Teile oder Klick im 3D).", melden)
        q = teile[0]["_q"]
        b = seite._familie_basis(q)
        if b["art"] is None:
            return self._knick_melden(b["fehler"], melden)
        b["_p"] = q
        alt = next((z for pid, z in self.familien if pid == q["id"]), None)
        if alt:
            b["start"] = (None, alt)
        wahl = seite.familie_fenster(b, dialog)
        if wahl is None:
            return 0
        self.familien = [(pid, z) for pid, z in self.familien if pid != q["id"]] + [(q["id"], wahl[1])]
        n = sum(len(z) for _, z in self.familien)
        self.familie_knopf.setText(f"Teilefamilie … ({n})")
        if hasattr(self, "verlauf_merken"):
            self.verlauf_merken("Teilefamilie")
        return self._knick_melden(f"Teilefamilie: {len(wahl[1])} weitere Teile aus Pos. {_text(q.get('pos'))} "
                                  "werden mit OK angelegt.", melden) and len(wahl[1])

    def _knick_melden(self, text, melden):
        if melden:
            einblendung.melden(self, text)
        return text

    def knick_erstellen(self, dialog=None, melden=True):
        """Knickrahmen aus den markierten Rohren (alle ihre Körper, ohne die schon verbundenen) wie im STEP-Prüfdialog:
        Kette erkennen, Dialog (erster Schenkel, Laufrichtung, Freistich, Zugabe, K-Faktor, Innenwand), gestreckte
        Eingaben und gefaltetes Netz. Mehrere getrennte Rahmen bekommen dieselben Werte. dialog(d) bedient den Dialog
        statt exec (Tests). Ergebnis: Anzahl neuer Knickrahmen bzw. Text, warum keiner geht."""
        from . import knickverbindung as kv
        from .knickrahmen_dialog import KnickverbindungDialog
        if self.nur_lesen:
            return 0
        teile = [self.teile[r] for r in self.teile_tab.markierte() if r < len(self.teile) and self.teile[r].get("drin")]
        if len(teile) < 1:
            return self._knick_melden("Rohre markieren (Reiter Teile oder Strg+Klick im 3D), die mit Gehrung "
                                      "aneinanderstoßen.", melden)
        for t in teile:
            grund = knick_grund(t["_q"])
            if grund:
                return self._knick_melden(f"Pos. {_text(t['_q'].get('pos'))}: {grund}.", melden)
        belegt = {kp for k in self.knicke for kp in k["koerper"]}
        steck = {z.get(r) for z in self.bg["steckverbindungen"] for r in ("_auf", "_st")}
        if steck & {t["_id"] for t in teile}:
            return self._knick_melden("Ein markiertes Teil hat eine Steckverbindung (erst im Reiter Steckverbindungen "
                                      "entfernen).", melden)
        mw = [m for m in knick_messwerte([(t["_id"], t["_q"]) for t in teile], self._netz, self._steck_profil)
              if (m["pid"], m["lage_nr"]) not in belegt]
        gruppen = kv.vorschlaege(mw)
        if not gruppen:
            try:
                kv.kette(mw, list(range(len(mw))))
                grund = "Die markierten Rohre ergeben keinen Knickrahmen."
            except ValueError as f:
                grund = str(f)
            return self._knick_melden(grund, melden)
        vorgaben = {n: self.einstellungen.get(f"knick_{n}") for n in ("z", "freistich", "k")}
        try:
            d = KnickverbindungDialog(self, mw, gruppen[0], vorgaben)
        except ValueError as f:
            return self._knick_melden(str(f), melden)
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
            return 0
        werte = d.werte()
        start_pid = mw[d.kette["teile"][0]["i"]]["pid"]
        neu = []
        try:
            for nr, gruppe in enumerate(gruppen):
                if nr == 0:
                    k = d.kette
                else:
                    start = next((i for i in gruppe if mw[i]["pid"] == start_pid), None)
                    k = kv.kette(mw, gruppe, start, d.umkehren.isChecked())
                neu.append(self.knick_bauen(mw, k, werte))
        except ValueError as f:
            return self._knick_melden(str(f), melden)
        self.knicke += neu
        self._knick_vorschlaege()
        self.aktualisieren()
        return len(neu)

    def knick_vorgaben(self):
        """Werte des Knickrahmens aus den Einstellungen (wie die Vorbelegung des Dialogs)."""
        from . import knickrahmen as kn
        z, fs, kf = (self.einstellungen.get(f"knick_{n}") for n in ("z", "freistich", "k"))
        return dict(freistich=fs or None, z=z or None, kf=kf if isinstance(kf, (int, float)) and kf > 0 else kn.K_FAKTOR,
                    schraeg=False)

    def knick_bauen(self, mw, k, werte):
        """Knickrahmen aus der Kette k der Messwerte mw (knick_messwerte; erstellen ändert sie): dict(koerper, leit,
        eingaben, laenge, knicke, netz, text, nummern, ecken). ValueError, wenn der Rahmen nicht geht."""
        from . import knickverbindung as kv
        leit = kv.erstellen(mw, k, **werte)
        m = mw[leit]
        profil = dict(self._steck_profil(m["pid"]) or {})
        je_teil = {t["i"]: schneidweg.lesen(self._teil_q(mw[t["i"]]["pid"]).get("technik")) for t in k["teile"]}
        eing, _ = kv.eingaben(m, je_teil, profil)
        nrs = [mw[t["i"]].get("koerper") for t in k["teile"]]
        return dict(koerper=[(mw[t["i"]]["pid"], mw[t["i"]]["lage_nr"]) for t in k["teile"]],
                    leit=m["pid"], eingaben=eing, laenge=m.get("_knick_laenge"), knicke=len(k["teile"]) - 1,
                    netz=kv.netz_gefaltet(mw, m), text=kv.text(m), nummern=[str(x) for x in nrs if x not in (None, "")],
                    ecken=[sorted((str(a), str(b))) for a, b in zip(nrs, nrs[1:])
                           if a not in (None, "") and b not in (None, "")])

    def knick_kandidaten(self):
        """Mögliche Knickrahmen aus allen Rohren (ohne Knickrahmen, Steckverbindung und schon neu verbundene Körper):
        (Messwerte, [Kette]) für knick_bauen."""
        from . import knickverbindung as kv
        steck = {z.get(r) for z in self.bg["steckverbindungen"] for r in ("_auf", "_st")}
        teile = [t for t in self.teile if t.get("drin") and not knick_grund(t["_q"]) and t["_id"] not in steck
                 and (self._steck_profil(t["_id"]) or {}).get("form") in ("Quadratrohr", "Rechteckrohr")]
        belegt = {kp for k in self.knicke for kp in k["koerper"]}
        mw = [m for m in knick_messwerte([(t["_id"], t["_q"]) for t in teile], self._netz, self._steck_profil)
              if (m["pid"], m["lage_nr"]) not in belegt]
        ketten = []
        for gruppe in kv.vorschlaege(mw):
            try:
                ketten.append(kv.kette(mw, gruppe))
            except ValueError:
                continue
        return mw, ketten

    def _knick_vorschlaege(self):
        """Nahtvorschläge aus der STEP-Datei an den Ecken neuer Knickrahmen fallen weg (dort wird geknickt, nicht
        geschweißt); der Stoß eines geschlossenen Rahmens bleibt. Die Vorschläge vor dem ersten Knickrahmen merkt
        sich der Editor, damit Lösen sie zurückholt."""
        ecken = {tuple(e) for k in self.knicke for e in k.get("ecken") or ()}

        def ohne_ecken(v, feld):
            """Kopie ohne die Ecken (None: alle Paare sind Ecken, fällt weg)."""
            v = copy.deepcopy(v)
            paare = v.get(feld) or []
            rest = [p for p in paare if not (isinstance(p, (list, tuple)) and len(p) == 2
                                             and tuple(sorted(map(str, p))) in ecken)]
            if paare and not rest:
                return None
            if len(rest) != len(paare):
                je = max(1, len(paare) // max(1, v.get("anzahl") or 1))
                v.update({feld: rest, "anzahl": max(1, len(rest) // je)})
            return v
        if "vorschlaege" in self.bg:
            if not hasattr(self, "_vorschlaege_vor_knick"):
                self._vorschlaege_vor_knick = copy.deepcopy(self.bg["vorschlaege"])
            self.bg["vorschlaege"] = [v for v in (ohne_ecken(x, "teile") for x in self._vorschlaege_vor_knick) if v]
            if hasattr(self, "_vorschlaege_zeigen"):
                self._vorschlaege_zeigen()
        # Nahtgruppen aus den STEP-Vorschlägen (Vorkalkulation automatisch, mit Paaren): die Ecken fallen ebenso weg,
        # Lösen holt sie zurück; Gruppen ohne Ecke bleiben, wie sie sind
        if "naehte" not in self.bg:
            return
        vor = self.__dict__.setdefault("_naehte_vor_knick", {})
        weg = self.__dict__.setdefault("_naehte_weg", set())
        for n in self.bg["naehte"]:
            if n.get("paare") and n.get("id") not in vor:
                vor[n["id"]] = copy.deepcopy(n)
        aktuell = {n.get("id"): n for n in self.bg["naehte"]}
        out, geaendert = list(self.bg["naehte"]), False
        for nid, orig in vor.items():
            neu, da = ohne_ecken(orig, "paare"), aktuell.get(nid)
            if neu is None:
                if da is not None:
                    out.remove(da)
                    weg.add(nid)
                    geaendert = True
            elif da is not None:
                if da.get("paare") != neu.get("paare"):
                    da.update(paare=neu.get("paare"), anzahl=neu.get("anzahl"))
                    geaendert = True
            elif nid in weg:
                out.append(neu)
                weg.discard(nid)
                geaendert = True
        if geaendert:
            self.bg["naehte"][:] = out
            if hasattr(self, "naht_tab"):
                self.naht_tab.aufbauen()

    def _teil_q(self, pid):
        return next(t["_q"] for t in self.teile if t["_id"] == pid)

    def knick_loesen(self):
        """Neue Knickrahmen, zu denen die markierten Teile gehören, wieder lösen. Ergebnis: Anzahl gelöster."""
        ids = {self.teile[r]["_id"] for r in self.teile_tab.markierte() if r < len(self.teile)}
        vorher = len(self.knicke)
        self.knicke = [k for k in self.knicke if not ids & {pid for pid, _ in k["koerper"]}]
        if len(self.knicke) != vorher:
            self._knick_vorschlaege()
            self.aktualisieren()
        return vorher - len(self.knicke)

    def knick_pruefen(self):
        """Fehlertext, wenn eine Steckverbindung an einem Teil eines neuen Knickrahmens hängt, sonst None."""
        im_knick = {pid for k in self.knicke for pid, _ in k["koerper"]}
        for n, z in enumerate(self.bg["steckverbindungen"], 1):
            if {z.get("_auf"), z.get("_st")} & im_knick:
                return f"Steckverbindung {n}: Teil ist in einem neuen Knickrahmen (erst Knickrahmen lösen)."
        return None


class AuswahlEditor:
    """Auswahl im 3D (Patrick 26.10.2026 „Alle umsetzen“), gemeinsam für das Fenster „Satz in 3D“ und den Editor der
    Schweißbaugruppe: Doppelklick auf ein Rohr wählt die ganze Gehrungskette (Rohre, die zusammen einen Knickrahmen
    ergeben), Rechtsklick öffnet ein Menü mit Knickrahmen, Steckverbindung und Ansicht. Erwartet auswahl() (gewählte
    Positions-IDs in Klickfolge), auswahl_setzen(ids), self.ansicht3d und die Methoden von SteckEditor/KnickEditor."""

    def auswahl_signale(self):
        a = self.ansicht3d.ansicht
        a.doppelt.connect(self.doppelt_geklickt)
        a.kontext.connect(lambda t, pos: self.kontext_menue(t, pos))

    def teil_aus_treffer(self, treffer):
        """Positions-ID des angeklickten Körpers (Kennung teil:<Nr.>) oder None."""
        kennung = str((treffer or {}).get("id") or "")
        lagen = getattr(self, "_koerper_lage", None)
        if lagen is None:
            lagen = getattr(self, "_koerper", [])
        if not kennung.startswith("teil:"):
            return None
        nr = int(kennung[5:])
        return lagen[nr][0] if nr < len(lagen) else None

    def kette_zu(self, pid):
        """Positions-IDs der Rohre, die mit pid einen Knickrahmen ergeben (bzw. schon einen neuen bilden), sonst
        [pid]."""
        from . import knickverbindung as kv
        for k in self.knicke:
            ids = list(dict.fromkeys(p for p, _ in k["koerper"]))
            if pid in ids:
                return ids
        steck = {z.get(r) for z in self.bg["steckverbindungen"] for r in ("_auf", "_st")}
        teile = [(t["_id"], t["_q"]) for t in self.teile
                 if t.get("drin") and not knick_grund(t["_q"]) and t["_id"] not in steck]
        if pid not in {x for x, _ in teile}:
            return [pid]
        belegt = {kp for k in self.knicke for kp in k["koerper"]}
        mw = [m for m in knick_messwerte(teile, self._netz, self._steck_profil) if (m["pid"], m["lage_nr"]) not in belegt]
        for gruppe in kv.vorschlaege(mw):
            ids = list(dict.fromkeys(mw[i]["pid"] for i in gruppe))
            if pid in ids:
                return ids
        return [pid]

    def doppelt_geklickt(self, treffer):
        """Doppelklick auf ein Teil: die ganze Gehrungskette wählen. Ergebnis: gewählte Positions-IDs oder None."""
        pid = self.teil_aus_treffer(treffer)
        if pid is None or self.laengsnaht_knopf.isChecked():
            return None
        ids = self.kette_zu(pid)
        self.auswahl_setzen(ids)
        return ids

    def _steck_zeilen(self, ids):
        """Zeilen der Steckverbindungen der Teile ids: ein Teil alle seine, mehrere die zwischen ihnen."""
        ids = set(ids)
        return [r for r, z in enumerate(self.bg["steckverbindungen"])
                if ({z.get("_auf"), z.get("_st")} & ids if len(ids) == 1 else {z.get("_auf"), z.get("_st")} <= ids)]

    def _steck_weg(self, zeilen):
        for r in sorted(zeilen, reverse=True):
            del self.bg["steckverbindungen"][r]
        self.steck_tab.aufbauen()
        self.aktualisieren()

    def kontext_eintraege(self, ids):
        """Einträge des Rechtsklick-Menüs für die gewählten Teile: [(Text, möglich, Aktion)]."""
        schreiben = not self.nur_lesen
        kette = self.kette_zu(ids[-1]) if ids else []
        im_knick = {p for k in self.knicke for p, _ in k["koerper"]}
        zeilen = self._steck_zeilen(ids) if ids else []
        nur = self.ansicht3d.nur_knopf
        from . import flaechen_markieren as fm
        return [
            ("Ganze Gehrungskette wählen (Doppelklick)", len(kette) > 1 and set(kette) != set(ids),
             lambda: self.auswahl_setzen(kette)),
            ("Knickrahmen erstellen …", schreiben and bool(ids), lambda: self.knick_erstellen()),
            ("Knickrahmen lösen", schreiben and bool(im_knick & set(ids)), lambda: self.knick_loesen()),
            (None, False, None),
            (None, False, None),
            ("Zusatzarbeit für dieses Teil …", schreiben and len(ids) == 1, lambda: self.zusatz_teil(ids[0])),
        ] + [   # CAD-008: gewählte Flächen (bzw. das ganze Teil) markieren
            (f"Fläche markieren als {mk}", schreiben and len(ids) == 1, lambda mk=mk: fm.markieren(self, lambda: self.flaeche_teil(ids[0], mk), self))
            for mk in fm.MARKEN
        ] + [
            (None, False, None),
            ("Steckverbindung hinzufügen (erstes = Aufnahme)", schreiben and len(ids) == 2,
             lambda: self.steck_neu(ids[0], ids[1])),
            ("Aufnahme und Stecker tauschen", schreiben and bool(zeilen), lambda: self.steck_tauschen(zeilen)),
            (f"Steckverbindung{'en' if len(zeilen) != 1 else ''} entfernen", schreiben and bool(zeilen),
             lambda: self._steck_weg(zeilen)),
            (None, False, None),
            ("Alle anderen zeigen" if nur.isChecked() else "Nur Gewähltes zeigen", bool(ids),
             lambda: nur.setChecked(not nur.isChecked())),
            ("Auswahl aufheben", bool(ids), lambda: self.auswahl_setzen([]))]

    def zusatz_teil(self, pid, wahl=None):
        """CAD-009: Zusatzarbeit für das Teil pid (Rechtsklick im 3D), gemerkt in self.zusatz_neu {Positions-ID:
        [Einträge]} und mit OK in die Position geschrieben. wahl = dict(name, menge) ohne Dialog (Tests). Ergebnis:
        Eintrag oder None."""
        from . import zusatz_3d
        t = next((t for t in self.teile if t["_id"] == pid), None)
        if t is None:
            return None
        tab = getattr(self, "tabellen", None) or getattr(self.parent(), "tabellen", None) or {}
        q = t.get("_q") or {}
        titel = " ".join(str(x) for x in (f"Pos. {q.get('pos') or ''}", q.get("artikel") or q.get("bezeichnung") or "")
                         if x).strip()
        e = zusatz_3d.fragen(self, tab.get("zusatzarbeiten") or [], titel, 1, wahl, tab.get("gewinde") or ())
        if e is None:
            return None
        if getattr(self, "zusatz_neu", None) is None:
            self.zusatz_neu = {}
        self.zusatz_neu.setdefault(pid, []).append(e)
        return e

    def flaeche_teil(self, pid, marke, gewaehlt=None):
        """CAD-008: gewählte Flächen im 3D (sonst das ganze Teil pid) als Sichtfläche, Abkleben oder Schweißfläche
        markieren; Zusatzarbeit mit dem Flächeninhalt in self.zusatz_neu, mit OK geschrieben. Ergebnis: Eintrag oder
        None (Zusatzarbeit fehlt in den Stammdaten, Hinweis in self.flaeche_hinweis)."""
        from . import flaechen_markieren as fm
        if not any(t["_id"] == pid for t in self.teile):
            return None
        tab = getattr(self, "tabellen", None) or getattr(self.parent(), "tabellen", None) or {}
        fl = fm.flaechen(self.ansicht3d.ansicht) if gewaehlt is None else gewaehlt
        e = fm.eintrag(marke, tab.get("zusatzarbeiten") or [], fm.inhalt_m2(fl))
        self.flaeche_hinweis = None if e is not None else fm.fehlt_text(marke)
        if e is not None:
            if getattr(self, "zusatz_neu", None) is None:
                self.zusatz_neu = {}
            self.zusatz_neu.setdefault(pid, []).append(e)
        return e

    def kontext_menue(self, treffer, pos=None, wahl=None):
        """Rechtsklick auf ein Teil: es wird gewählt (wenn es nicht schon dazugehört), dann das Menü. wahl = Text
        eines Eintrags führt ihn ohne Menü aus (Tests). Ergebnis: [(Text, möglich)] der Einträge."""
        pid = self.teil_aus_treffer(treffer)
        if pid is None:
            return []
        if pid not in self.auswahl():
            self.auswahl_setzen([pid])
        eintraege = self.kontext_eintraege(self.auswahl())
        if wahl is not None:
            for text, an, aktion in eintraege:
                if text == wahl and an:
                    aktion()
        elif pos is not None:
            menue = QMenu(self)
            for text, an, aktion in eintraege:
                if text is None:
                    menue.addSeparator()
                    continue
                a = menue.addAction(text)
                a.setEnabled(an)
                a.triggered.connect(lambda _=False, f=aktion: f())
            menue.exec(pos)
        return [(t, an) for t, an, _ in eintraege if t]


class VorschlaegeDialog(QDialog):
    """Fenster „Vorschläge“ (Plan Baugruppen automatisch, P1): je Vorschlag Haken, Art, Text, Ersparnis und
    Rechenweg; Klick auf eine Zeile zeigt die Teile im 3D. „Übernehmen“ schließt mit Accepted, die Haken stehen in
    den Vorschlägen (an)."""

    def __init__(self, besitzer, liste):
        super().__init__(besitzer)
        self.besitzer, self.liste = besitzer, liste
        self.setWindowTitle("Vorschläge")
        self.resize(1100, 480)
        lay = QVBoxLayout(self)
        kopf = QLabel("Das Programm schlägt vor, was sich hier knicken, stecken oder günstiger legen lässt, und rechnet "
                      "mit den Werten aus den Einstellungen, was es spart (+) oder kostet (−). Nichts ändert sich von "
                      "selbst: anhaken und „Übernehmen“.")
        kopf.setWordWrap(True)
        lay.addWidget(kopf)
        self.tab = QTableWidget(len(liste), 5)
        self.tab.setHorizontalHeaderLabels(["", "Art", "Vorschlag", "Ersparnis", "Rechnung"])
        self.tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tab.verticalHeader().setVisible(False)
        self.tab.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        for c, b in enumerate((28, 110, 330, 80)):
            self.tab.setColumnWidth(c, b)
        for r, v in enumerate(liste):
            haken = QTableWidgetItem()
            haken.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            haken.setCheckState(Qt.Checked if v["an"] else Qt.Unchecked)
            self.tab.setItem(r, 0, haken)
            rechnung = bv.rechnung_text(v)
            for c, text in enumerate((v["art"], v["titel"], bv.euro(v["saldo"]), rechnung), 1):
                it = QTableWidgetItem(text)
                it.setToolTip(rechnung)
                if c == 3 and v["saldo"] is not None:
                    it.setForeground(QBrush(stil.farbe_fest(design.GRUEN if v["saldo"] >= 0 else FEHLER_FARBE)))
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tab.setItem(r, c, it)
        self.tab.itemChanged.connect(self._haken)
        self.tab.currentCellChanged.connect(lambda r, *_: self._zeigen(r))
        lay.addWidget(self.tab, 1)
        self.summe = QLabel()
        lay.addWidget(self.summe)
        leiste = QHBoxLayout()
        for text, wahl in (("Alle mit Ersparnis anhaken", lambda v: (v["saldo"] or 0) > 0),
                           ("Alle anhaken", lambda v: True), ("Keine", lambda v: False)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, w=wahl: self.anhaken(w))
            leiste.addWidget(b)
        leiste.addStretch(1)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Close)
        self.ok_knopf = knoepfe.button(QDialogButtonBox.Ok)
        self.ok_knopf.setText("Übernehmen")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        leiste.addWidget(knoepfe)
        lay.addLayout(leiste)
        self._summe()

    def anhaken(self, wahl):
        self.tab.blockSignals(True)
        for r, v in enumerate(self.liste):
            v["an"] = bool(wahl(v))
            self.tab.item(r, 0).setCheckState(Qt.Checked if v["an"] else Qt.Unchecked)
        self.tab.blockSignals(False)
        self._summe()

    def _haken(self, it):
        if it.column() == 0:
            self.liste[it.row()]["an"] = it.checkState() == Qt.Checked
            self._summe()

    def _summe(self):
        an = [v for v in self.liste if v["an"]]
        self.summe.setText(f"{len(an)} von {len(self.liste)} angehakt" + (
            f", zusammen {'+' if bv.summe(an) >= 0 else '−'}{bv.euro(abs(bv.summe(an)))} je Baugruppe bzw. Satz"
            if any(v["saldo"] is not None for v in an) else ""))
        self.ok_knopf.setEnabled(bool(an))

    def _zeigen(self, r):
        if 0 <= r < len(self.liste):
            self.besitzer.vorschlag_zeigen(self.liste[r])


class VorschlagEditor:
    """Vorschläge Knickrahmen, Steckverbindung und Längsnaht (Plan Baugruppen automatisch, P1), gemeinsam für den
    Editor der Schweißbaugruppe und das Fenster „Satz in 3D“. Rechnen: baugruppe_vorschlaege; erwartet SteckEditor,
    KnickEditor und LaengsnahtEditor. Schweißposten nur mit self.saetze (Editor der Schweißbaugruppe)."""

    def vorschlag_knopf(self):
        self.vorschlag_k = QPushButton("Vorschläge …")
        self.vorschlag_k.setToolTip("Knickrahmen, Steckverbindungen und Lage der Längsnaht vorschlagen, mit Ersparnis in €; "
                                    "nichts ändert sich ohne „Übernehmen“")
        self.vorschlag_k.clicked.connect(lambda: self.vorschlaege_zeigen())
        self.vorschlag_k.setEnabled(not self.nur_lesen)
        return self.vorschlag_k

    def _vorschlag_preise(self, laser=True):
        eltern = self.parent()
        lz = getattr(eltern, "laser_teil_eur", None) if laser else None
        if hasattr(self, "saetze"):
            return bv.Preise(self.tabellen, self.saetze, self.einstellungen, lz)
        saetze = eltern._saetze() if hasattr(eltern, "_saetze") else {}
        return bv.Preise(getattr(eltern, "tabellen", None), saetze, self.einstellungen, lz, schweissen=False)

    def _vorschlag_hilfen(self):
        vk = getattr(self, "hilfe_vk", {}) or {}
        return {t["_id"]: t.get("hilfe") or (vk.get(t["_id"]) or (None,))[0] for t in self.teile if t.get("drin")}

    def _vorschlag_eingaben(self, extra=(), nur=None):
        """{pid: (Eingaben, Länge)} der Rohre mit den Steckverbindungen des Editors (und extra)."""
        from .baugruppe_ansicht import eingaben_stecken
        drin = {t["_id"]: t["_q"] for t in self.teile if t.get("drin") and self._steck_profil(t["_id"])
                and (nur is None or t["_id"] in nur)}
        verb = [self._steck_daten(z) for z in self.bg["steckverbindungen"]] + list(extra)
        return eingaben_stecken(drin, verb, self._steck_profil)

    def _baugruppe_mitte(self):
        """Schwerpunkt der Körpermitten in Dateilage oder None."""
        from .baugruppe_ansicht import _spannen, in_lage
        punkte = []
        for t in self.teile:
            if not t.get("drin"):
                continue
            netz = self._netz(t["_id"])
            for lage in netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else []):
                if netz.get("p") and lage and len(lage) == 9:
                    _, _, z0, z1 = _spannen(netz)
                    punkte.append(in_lage((0.0, 0.0, (z0 + z1) / 2), lage))
        return bv.mitte(punkte) if len(punkte) > 1 else None

    def _naht_vorschlaege(self, eingaben, ausser=()):
        mitte, out = self._baugruppe_mitte(), []
        for t in self.teile:
            pid, q = t["_id"], t["_q"]
            if not t.get("drin") or pid in ausser or pid not in eingaben or self.laengsnaht(pid) is not None \
                    or naht.vorgabe(q) != naht.KEINE:
                continue
            profil = self._steck_profil(pid) or {}
            netz = self._netz(pid)
            lage = (netz.get("lagen") or [netz.get("lage")])[0]
            innen = bv.winkel_innen(mitte, lage, netz, profil.get("form"))
            e, lg = eingaben[pid]
            v = bv.naht_vorschlag(pid, q, profil, e, lg, innen)
            if v:
                out.append(v)
        return out

    def vorschlaege_sammeln(self, laser=True):
        """Alle Vorschläge, größte Ersparnis zuerst. laser=False: ohne Laserzeit (schnell, für den Hinweis)."""
        preise, hilfen = self._vorschlag_preise(laser), self._vorschlag_hilfen()
        teile_q = {t["_id"]: t["_q"] for t in self.teile if t.get("drin")}
        regel = self._regel_faktor() if hasattr(self, "_regel_faktor") else None
        out = []
        mw, ketten = self.knick_kandidaten()
        for k in ketten:
            try:
                r = self.knick_bauen([dict(m) for m in mw], k, self.knick_vorgaben())
            except ValueError:
                continue
            out.append(bv.knick_bewerten(preise, r, teile_q, hilfen, self.bg.get("vorschlaege"), self.bg.get("naehte"),
                                         regel))
        im_knick = {pid for k in self.knicke for pid, _ in k["koerper"]}
        plan, _ = self.steck_plan()
        vorher = self._vorschlag_eingaben()
        for e in plan or ():
            if {e["auf"], e["st"]} & im_knick:
                continue
            z = self.steck_zeile(e)
            v = self._steck_daten(z)
            nachher = self._vorschlag_eingaben([v], {e["auf"], e["st"]})
            m = steckverbindung.masse(v, self._steck_profil(e["auf"]), self._steck_profil(e["st"])) \
                if (self._steck_profil(e["st"]) or {}).get("form") in steckverbindung.FORMEN else None
            out.append(bv.steck_bewerten(preise, e, teile_q, hilfen, vorher, nachher, steckverbindung.text(v, m)))
        out += self._naht_vorschlaege(vorher, im_knick)
        return bv.sortieren(out)

    def vorschlaege_info_neu(self):
        """Hinweis neben dem Knopf: wie viele Vorschläge es gibt (ohne Laserzeit gezählt)."""
        lab = getattr(self, "vorschlag_info", None)
        if lab is None or self.nur_lesen:
            return None
        try:
            liste = self.vorschlaege_sammeln(laser=False)
        except (ValueError, TypeError, KeyError, ZeroDivisionError):
            liste = []
        je = {a: sum(1 for v in liste if v["art"] == a) for a in bv.ARTEN}
        mehr = {bv.KNICK: "Knickrahmen", bv.STECK: "Steckverbindungen", bv.NAHT: "Längsnähte"}
        teile = [f"{n} {a if n == 1 else mehr[a]}" for a, n in je.items() if n]
        lab.setText(("Vorschläge: " + ", ".join(teile) + " – „Vorschläge …“ zeigt sie mit Ersparnis") if teile else "")
        return liste

    def vorschlag_zeigen(self, v):
        """Teile eines Vorschlags markieren und im 3D zeigen."""
        ids = set(v["teile"])
        tab = self.teile_tab
        tab.blockSignals(True)
        tab.clearSelection()
        for r, t in enumerate(self.teile):
            if t["_id"] in ids:
                tab.selectionModel().select(tab.model().index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        tab.blockSignals(False)
        if hasattr(self, "zeige_3d"):
            if self.ansicht3d is not None:
                self.zeige_3d(hervor=ids, text=v["titel"])
        else:
            self.zeigen()

    def vorschlaege_zeigen(self, dialog=None):
        """Fenster Vorschläge; dialog(d) bedient es statt exec (Tests). Ergebnis: (übernommen, nicht übernommen)."""
        liste = self.vorschlaege_sammeln()
        if not liste:
            einblendung.melden(self, "Keine Vorschläge: kein Knickrahmen, keine Steckverbindung aus "
                                    "den Stößen der STEP-Datei und keine Längsnaht, die sich günstiger legen lässt.")
            return 0, []
        d = VorschlaegeDialog(self, liste)
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
            return 0, []
        n, nicht = self.vorschlaege_anwenden(liste)
        if nicht:
            einblendung.melden(self, f"{n} übernommen, {len(nicht)} nicht übernommen.", bericht=("Vorschläge", "Nicht übernommen:\n" + "\n".join(nicht)))
        return n, nicht

    def vorschlaege_anwenden(self, liste):
        """Angehakte Vorschläge umsetzen: erst Knickrahmen, dann Steckverbindungen, dann Längsnähte (neu gerechnet mit
        den neuen Schlitzen und Nasen). Ergebnis: (Anzahl, [Text, warum nicht])."""
        n, nicht = 0, []
        an = [v for v in liste if v["an"]]
        knick = [v for v in an if v["art"] == bv.KNICK]
        for v in knick:
            mw, ketten = self.knick_kandidaten()
            ziel = {tuple(x) for x in v["daten"]["koerper"]}
            k = next((k for k in ketten if {(mw[t["i"]]["pid"], mw[t["i"]]["lage_nr"]) for t in k["teile"]} == ziel),
                     None)
            try:
                if k is None:
                    raise ValueError("geht nicht mehr (Teile geändert)")
                self.knicke.append(self.knick_bauen(mw, k, self.knick_vorgaben()))
                n += 1
            except ValueError as f:
                nicht.append(f"{v['titel']}: {f}")
        if knick:
            self._knick_vorschlaege()
        im_knick = {pid for k in self.knicke for pid, _ in k["koerper"]}
        steck = [v for v in an if v["art"] == bv.STECK]
        for v in steck:
            if {v["daten"]["auf"], v["daten"]["st"]} & im_knick:
                nicht.append(f"{v['titel']}: Teil ist jetzt in einem Knickrahmen")
                continue
            e = self.steck_schnitte(v["daten"])
            if e is None:
                nicht.append(f"{v['titel']}: Schlitze und Nasen gibt es schon")
                continue
            self.bg["steckverbindungen"].append(self.steck_zeile(e))
            n += 1
        if steck:
            self.steck_tab.aufbauen()
        naehte = {v["daten"]["pid"]: v for v in an if v["art"] == bv.NAHT}
        if naehte:
            neu = {x["daten"]["pid"]: x for x in self._naht_vorschlaege(self._vorschlag_eingaben(), im_knick)}
            for pid, v in naehte.items():
                if pid not in neu:
                    nicht.append(f"{v['titel']}: keine freie Stelle mehr (neue Schlitze oder Nasen)")
                    continue
                self.__dict__.setdefault("laengsnaehte", {})[pid] = neu[pid]["daten"]["winkel"]
                n += 1
        self.aktualisieren()
        self.vorschlaege_info_neu()
        return n, nicht


class MontageEditor:
    """Montagefolge im 3D (Plan „Baugruppen automatisch“ A6): Knopf „Montage“ in der Leiste über dem 3D, Schieber
    Schritt (bis dahin aufgebaut, aktueller Schritt blau) und Explosion (jedes gesteckte Teil rückt gegen seine
    Steckrichtung heraus). Reihenfolge aus steck_montage wie „Steckbarkeit prüfen“. Gemeinsam für den Editor der
    Schweißbaugruppe und das Fenster „Satz in 3D“; erwartet self.ansicht3d (BaugruppenAnsicht), self.teile,
    self._netz und self.bg['steckverbindungen'] / ['stoesse']."""

    def montage_knopf_anlegen(self):
        self._montage = None
        return self.ansicht3d.montage_leiste()

    def montage_berechnen(self):
        """Steckfolge, Versatz und Texte für die eingeschaltete Montage, sonst None (in self._montage)."""
        from . import steck_montage as sm
        zustand = self.ansicht3d.montage_zustand() if getattr(self, "ansicht3d", None) is not None and \
            getattr(self.ansicht3d, "montage", None) is not None else None
        self._montage = None
        if zustand is None:
            return None
        netze = {t["_id"]: self._netz(t["_id"]) for t in self.teile if t.get("drin")}
        koerper, enden = sm.koerper_aus_netzen(netze)
        verb = [(z.get("_auf"), z.get("_st"), z.get("_ende") or "a") for z in self.bg["steckverbindungen"]]
        kanten = sm.kanten(koerper, self.bg.get("stoesse"), verb)
        erg = sm.reihenfolge(kanten)
        name = {t["_id"]: f"Pos. {t['_q'].get('pos') or ''}" for t in self.teile}
        marken = {}
        for st in self.bg.get("stoesse") or ():
            if isinstance(st, dict) and str(st.get("aufnahme")) in koerper and str(st.get("stecker")) in koerper:
                ka, ks = str(st["aufnahme"]), str(st["stecker"])
                z = next((z for z in self.bg["steckverbindungen"] if (z.get("_auf"), z.get("_st"), z.get("_ende")) ==
                          (koerper[ka][0], koerper[ks][0], st.get("ende")) and str(z.get("marke") or "").strip()), None)
                if z:
                    marken[(ka, ks)] = str(z["marke"]).strip()
        texte = sm.schritt_texte(erg["schritte"], kanten, koerper, name, marken)
        n = len(erg["schritte"])
        self.ansicht3d.montage_schritte(n)
        schritt, faktor = self.ansicht3d.montage_zustand()
        self._montage = dict(nummer={k: i for i, (k, _) in enumerate(erg["schritte"], 1)}, schritt=min(schritt, n),
                             n=n, versatz=sm.explosion(erg["schritte"], kanten, enden, faktor), texte=texte,
                             offen=erg["offen"])
        if not n:
            self.ansicht3d.montage_text.setText("Keine Steckverbindung mit Stoß aus der STEP-Datei: keine Montagefolge.")
        else:
            t = texte[self._montage["schritt"] - 1]
            self.ansicht3d.montage_text.setText(
                f"Schritt {t['nr']}/{n}: {t['teil']} {t['text']}" + (f", Richtung {t['richtung']}" if t["richtung"]
                                                                     else "")
                + (f". Nicht steckbar: {len(erg['offen'])} Teil(e)" if erg["offen"] else ""))
        return self._montage

    def montage_lage(self, kn, lage):
        """(Einbaulage mit Versatz oder None = in diesem Schritt noch nicht da, aktueller Schritt ja/nein)."""
        m = getattr(self, "_montage", None)
        if not m or kn is None or not lage:
            return lage, False
        nr = m["nummer"].get(str(kn))
        if nr is not None and nr > m["schritt"] and m["schritt"] < m["n"]:
            return None, False
        v = m["versatz"].get(str(kn))
        if v and any(v):
            lage = [lage[0] + v[0], lage[1] + v[1], lage[2] + v[2]] + list(lage[3:])
        return lage, nr is not None and nr == m["schritt"] and m["schritt"] < m["n"]


class LaengsnahtEditor:
    """Längsnaht per Klick im 3D (Patrick 24.10.2026): „Längsnaht wählen“ an, dann die Fläche eines Rohrs anklicken;
    Quadrat-/Rechteckrohr: Mitte der Wand, Rundrohr: genau dort. Ergebnis je Teil: feste Position, Quelle manuell
    (wie der Dialog Schweißnaht). Gemeinsam für den Editor der Schweißbaugruppe und das Fenster „Satz in 3D“;
    erwartet self.teile, self.ansicht3d (BaugruppenAnsicht), self._steck_profil, self._netz und self.aktualisieren()."""

    def laengsnaht_knopf_anlegen(self, nur_lesen=False):
        self.__dict__.setdefault("laengsnaehte", {})
        self.laengsnaht_knopf = self.ansicht3d.knopf(
            "Längsnaht wählen", "Fläche eines Rohrs anklicken: die Längsnaht liegt dort (Quadrat-/Rechteckrohr in der "
            "Mitte der Wand, Rundrohr genau dort); feste Position, Quelle manuell", True, self._laengsnaht_modus)
        self.laengsnaht_knopf.setEnabled(not nur_lesen)
        return self.laengsnaht_knopf

    def _laengsnaht_modus(self, an):
        if an:
            self.ansicht3d.messen_aus()
            self.ansicht3d.ansicht.messen_setzen(False)
            if hasattr(self, "zeichnen_knopf") and self.zeichnen_knopf.isChecked():
                self.naht_zeichnen(False)
        self.ansicht3d.mass.setText("Fläche eines Rohrs anklicken" if an else "")

    def laengsnaht_aus(self):
        k = getattr(self, "laengsnaht_knopf", None)
        if k is not None and k.isChecked():
            k.setChecked(False)

    def laengsnaht(self, pid):
        """Nahtwinkel des Teils (per Klick gewählt oder feste Position aus der Position), sonst None."""
        neu = self.__dict__.get("laengsnaehte") or {}
        if pid in neu:
            return neu[pid]
        q = next((t["_q"] for t in self.teile if t["_id"] == pid), {})
        w = q.get("naht_winkel")
        return float(w) if q.get("naht_vorgabe") == naht.FEST and isinstance(w, (int, float)) else None

    def laengsnaht_linien(self, koerper):
        """Rote Linien der Längsnähte für die Körper [(Positions-ID, Lage, Netz)] in Dateilage."""
        from .baugruppe_ansicht import laengsnaht_linie
        out = []
        for pid, lage, modell in koerper:
            w = self.laengsnaht(pid)
            linie = laengsnaht_linie(lage, self._netz(pid) or modell, w,
                                     (self._steck_profil(pid) or {}).get("form")) if w is not None else None
            if linie:
                out.append(linie)
        return out

    def laengsnaht_setzen(self, pid, punkt, lage, modell=None):
        """Längsnaht des Teils pid an die angeklickte Stelle (Punkt in der Dateilage). Ergebnis: Winkel oder None."""
        from .baugruppe_ansicht import laengsnaht_winkel
        form = (self._steck_profil(pid) or {}).get("form")
        if form not in steckverbindung.FORMEN:
            self.ansicht3d.mass.setText("Längsnaht nur für Quadrat-, Rechteck- und Rundrohre")
            return None
        w = laengsnaht_winkel(punkt, lage, self._netz(pid) or modell or {}, form)
        if w is None:
            return None
        self.__dict__.setdefault("laengsnaehte", {})[pid] = w
        q = next(t["_q"] for t in self.teile if t["_id"] == pid)
        self.ansicht3d.mass.setText(f"Pos. {_text(q.get('pos'))}: Längsnaht {_text(w, 0)}° (von Ende A gesehen, "
                                    "0° oben, 90° rechts)")
        self.aktualisieren()
        if hasattr(self, "baum_gewaehlt"):          # Editor der Baugruppe: 3D mit der neuen Linie
            self.baum_gewaehlt()
        return w

    def laengsnaht_werte(self):
        """{Positions-ID: Nahtfelder} der per Klick geänderten Längsnähte."""
        out = {}
        for pid, w in (self.__dict__.get("laengsnaehte") or {}).items():
            q = next((t["_q"] for t in self.teile if t["_id"] == pid), None)
            neu = dict(naht_vorgabe=naht.FEST, naht_winkel=w, naht_quelle="manuell")
            if q is not None and any(q.get(k) != v for k, v in neu.items()):
                out[pid] = neu
        return out


class BaugruppeDialog(VerbundKonturen, SteckEditor, LaengsnahtEditor, KnickEditor, VorschlagEditor, MontageEditor, AuswahlEditor,
                      StepBaugruppe, UrsprungEditor, BgVerlauf, VariantenEditor, QDialog):
    """p: Position der Art Schweißbaugruppe (neu: leeres dict mit pos); positionen: alle Positionen des Angebots;
    tabellen: Stammdaten (Schweißverfahren, -kennwerte, -faktoren); saetze: Stundensätze des Angebots {ID: €/h}.
    vorwahl: IDs von Positionen, die neu in die Baugruppe kommen (markierte Zeilen beim Anlegen); als dict
    {ID: (Knoten-ID, Stück je Knoten, Positionierhilfe)} mit vorgegebener Zuordnung (Satz → Schweißbaugruppe)."""

    def __init__(self, parent, p, positionen, tabellen, saetze, vorwahl=(), db=None, nur_lesen=False,
                 einstellungen=None, netze=None, profile=None):
        super().__init__(parent)
        # Profile der Stammdaten {profil_id: Zeile} für die Steckverbindungen (ohne: die der Angebotsseite)
        self.profile = profile or getattr(getattr(parent, "k", None), "profile", None) or {}
        self.p, self.positionen, self.tabellen, self.saetze = p, positionen, tabellen, saetze
        self.k = getattr(parent, "k", None)     # Profile und Werkstoffe: Gewicht und Fläche der Teile (bg_mengen)
        self.mengen = {}
        self.einstellungen = einstellungen or {}     # Stundensätze der Vorkalkulation (schweiss_vk_satz …)
        self.hilfe_vk, self.vk_ergebnis = {}, None
        self.netze = netze or {}    # {Positions-ID: Netz-Bytes} aus dem STEP-Import (3D im Strukturbaum, D1)
        self._netz_cache, self.ansicht3d = {}, None
        self.wahl_3d = []           # im 3D angeklickte Teile (Positions-IDs, Strg+Klick: mehrere)
        self.db = db                # Datenbank für Vorlagen (P1); ohne db keine Vorlagen-Knöpfe
        self.bg = baugruppe.lesen(p.get("baugruppe")) or baugruppe.leer()
        self.bg = copy.deepcopy(self.bg)
        self.bg["steckverbindungen"] = [self._steck_flach(v) for v in steckverbindung.liste(self.bg)]
        self.knicke = []            # neue Knickrahmen (mit OK zu Positionen, angebot_fenster.knicke_anwenden)
        self.steck_alt = copy.deepcopy(steckverbindung.liste(baugruppe.lesen(p.get("baugruppe")) or {}))
        self.stand_alt = {n.get("id"): {k: n.get(k) for k in NAHT_SCHLUESSEL} for n in self.bg["naehte"]}
        self.stand_verwerfen = False
        self.ergebnis, self.erg, self.status = None, None, None
        self._teile_aufbauen(vorwahl)
        self.nur_lesen = nur_lesen  # T6: Angebot eines Kollegen bzw. Lesemodus – ansehen, nicht speichern
        self.setWindowTitle(f"Schweißbaugruppe Pos. {p.get('pos') or ''} {baugruppe.name(p, self.bg)}".strip()
                            + (" (nur ansehen)" if nur_lesen else ""))
        self.resize(1400, 720)
        lay = QVBoxLayout(self)
        kopf = QHBoxLayout()
        self.bezeichnung = QLineEdit(p.get("bezeichnung") or "")
        self.bezeichnung.setPlaceholderText("z. B. Rahmen Förderband")
        self.artikel = QLineEdit(p.get("artikel") or "")
        self.anzahl = RechenSpinGanz()
        self.anzahl.setRange(1, 100000)
        self.anzahl.setValue(int(p.get("stueck") or 1))
        self.anzahl.setSuffix(" Stk.")
        for titel, w, streck in (("Bezeichnung", self.bezeichnung, 3), ("Artikelnummer", self.artikel, 2),
                                 ("Anzahl Baugruppen", self.anzahl, 0)):
            kopf.addWidget(QLabel(titel))
            kopf.addWidget(w, streck)
        # Musterteil (Patrick 28.10.2026): in allen Editoren gleich (muster_haken.py)
        self.muster_haken = MusterHaken(p)
        kopf.addWidget(self.muster_haken)
        # Kopfzeile (Paket 5): Status und Gesamtpreis auf einen Blick
        self.kopf_info = QLabel()
        self.kopf_info.setObjectName("bg_kopf_info")
        self.kopf_info.setTextFormat(Qt.RichText)
        kopf.addWidget(self.kopf_info)
        self._kopf_preis = ""
        self.bezeichnung.textChanged.connect(self.aktualisieren)
        self.anzahl.valueChanged.connect(self.aktualisieren)
        lay.addLayout(kopf)
        # Einkauf je Baugruppe (Patrick 07.11.2026): kompletter Blech-EK, nach Gewicht auf die Teile umgelegt
        from .einkauf_felder import EinkaufFelder
        self.einkauf = EinkaufFelder(positionen, bg=self.bg.get("id"), nur_lesen=nur_lesen)
        lay.addWidget(self.einkauf)
        self.reiter = QTabWidget()
        self.reiter.addTab(self._seite_struktur(), "Struktur und Teile")
        self.reiter.addTab(self._seite_naehte(), "Nahtgruppen")
        self.reiter.addTab(self._seite_arbeitsgaenge(), "Arbeitsgänge und Vorrichtungen")
        i = self.reiter.addTab(self._seite_stecken(), "Steckverbindungen")
        # Funktion Knickrahmen und Steckverbindung aus: Reiter nur, wenn die Baugruppe schon welche hat
        self.reiter.setTabVisible(i, funktionen.an("funktion_knick_steck") or bool(self.bg.get("steckverbindungen")))
        self.reiter.addTab(self._seite_stamm(), "Stammdaten")
        self._var_reiter = self.reiter.addTab(self._seite_varianten(), "Fertigungsvarianten")
        self.reiter.addTab(self._seite_uebersicht(), "Übersicht")
        self.reiter.currentChanged.connect(lambda i: self.varianten_rechnen() if i == self._var_reiter else None)
        self._baum_seite = self._seite_baum()      # Strukturbaum links und 3D in der Mitte (Rahmen wie alle Editoren, N1)
        lay.addWidget(self.reiter, 1)
        # Zeit von Hand, Rüst-/Stückzeit, Komplexität (Konzept Schweißbaugruppen-Kalkulation 12.11.2026, Paket 1)
        from .bg_zeit_feld import ZeitFeld
        self.zeit_feld = ZeitFeld(saetze, nur_lesen)
        self.zeit_feld.geaendert.connect(self.zeit_vorgabe)
        self.zeit_feld.vorschlag_nehmen.connect(self.zeit_vorschlag_nehmen)
        self.zeit_feld.vergleichbare.connect(self.zeit_vergleichbare_zeigen)
        self.zeit_feld.auswertung.connect(self.zeit_auswertung_zeigen)
        self.zeit_feld.bestaetigt.connect(self.zeit_bestaetigen)
        self.zeit_feld.protokoll.connect(self.zeit_protokoll_zeigen)
        lay.addWidget(self.zeit_feld)
        QTimer.singleShot(0, self.erfahrung_zeigen)
        # Kostenübersicht mit Einzelteilen, Zuschlägen, Preis und Marge (Paket 2), nach Eingaben kurz verzögert
        from .bg_kosten_feld import KostenFeld
        self.kopf_neu = {}           # Gewinn/Zuschlag Fremdleistung des Angebots, im Fenster geändert
        self.kosten_feld = KostenFeld(nur_lesen=nur_lesen, mit_angebot=getattr(parent, "kopf", None) is not None)
        self.kosten_feld.preis_geaendert.connect(self.preis_hand)
        self.kosten_feld.kopf_geaendert.connect(self.kopf_aendern)
        lay.addWidget(self.kosten_feld)
        # ASM-005 (Plan Phase 3 und 4, Paket C): Varianten ohne Oberfläche/Zukauf nebeneinander, auf Knopfdruck
        if getattr(parent, "kopf", None) is not None:
            vz = QHBoxLayout()
            self.varianten_knopf = QPushButton("Varianten vergleichen")
            self.varianten_knopf.setToolTip("Preis je Baugruppe wie angeboten, ohne Oberfläche, ohne Zukauf und ohne "
                                            "beides (gleiche Kalkulation auf einer Kopie). Nur Anzeige, keine Staffel.")
            self.varianten_knopf.clicked.connect(self.varianten_zeigen)
            self.varianten_text = QLabel()
            self.varianten_text.setWordWrap(True)
            vz.addWidget(self.varianten_knopf)
            vz.addWidget(self.varianten_text, 1)
            lay.addLayout(vz)
        self._kosten_timer = QTimer(self)
        self._kosten_timer.setSingleShot(True)
        self._kosten_timer.setInterval(400)
        self._kosten_timer.timeout.connect(self.kosten_neu)
        self.summe = QLabel()
        self.summe.setWordWrap(True)
        lay.addWidget(self.summe)
        self.vk_info = QLabel()
        self.vk_info.setWordWrap(True)
        self.vk_info.setObjectName("nebentext")
        lay.addWidget(self.vk_info)
        self.fehler = QLabel()
        self.fehler.setWordWrap(True)
        self.fehler.setObjectName("fehlertext")
        lay.addWidget(self.fehler)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(self._ok)
        knoepfe.rejected.connect(self.reject)
        knoepfe.button(QDialogButtonBox.Ok).setEnabled(not nur_lesen)
        from .umwandeln_dialog import knoepfe_einbauen          # Baugruppe umwandeln (06.11.2026)
        self.umwandeln_knoepfe = knoepfe_einbauen(self, knoepfe, (
            ("In Satz umwandeln", "satz", "Speichern und die Baugruppe in einen Satz umwandeln: Teile bleiben, Nähte, "
             "Arbeitsgänge und Vorrichtungen werden am Satz gemerkt"),
            ("In Einzelteile auflösen", "auf", "Speichern, in einen Satz umwandeln und den Satz auflösen "
             "(Stückzahlen bleiben)")), aktiv=not nur_lesen and bool(p.get("id")))
        if self.umwandeln_weitere is not None:
            self.umwandeln_weitere.setVisible(bool(p.get("id")))     # neue Baugruppe: nichts umzuwandeln
        unten = QHBoxLayout()
        rechnen_k = QPushButton("Vorkalkulation rechnen")
        rechnen_k.setToolTip("Rüsten, Positionieren, Wenden, Heftpunkte und Verputzen aus Struktur, Teilen und den Regeln "
                             "(Einstellungen → Schweiß-Vorkalkulation) vorschlagen; Werte von Hand bleiben")
        rechnen_k.clicked.connect(lambda: self.vorkalkulation())
        bestaetigen = QPushButton("Vorschläge bestätigen")
        bestaetigen.setToolTip("Alle gelben Vorschläge als geprüft übernehmen (eine neue Vorkalkulation lässt sie stehen)")
        bestaetigen.clicked.connect(lambda: self.vorschlaege_bestaetigen())
        self.vk_auto = QCheckBox("Vorkalkulation automatisch")
        self.vk_auto.setToolTip("Nahtvorschläge aus dem STEP übernehmen (a-Maß nach Regel), Schweißen, Heften, Verputzen, "
                                "Rüsten, Positionieren und Wenden bei jeder Änderung neu vorschlagen; Werte von Hand und "
                                "bestätigte bleiben. Vorgabe: Einstellung Vorkalkulation automatisch")
        self.vk_auto.setChecked(baugruppe.vk_auto(self.bg, self.einstellungen.get("schweiss_vk_step") == "ja"))
        self.vk_auto.setEnabled(not nur_lesen)
        self._vk_laeuft = False
        self._vk_timer = QTimer(self)
        self._vk_timer.setSingleShot(True)
        self._vk_timer.setInterval(800)
        self._vk_timer.timeout.connect(self._vk_nach_eingabe)
        self.vk_auto.toggled.connect(lambda an: self.vorkalkulation() if an else self.aktualisieren())
        unten.addWidget(self.vk_auto)
        for b in (rechnen_k, bestaetigen):
            b.setEnabled(not nur_lesen)
            unten.addWidget(b)
        einsetzen = merken = None
        if db is not None:
            einsetzen = QPushButton("Vorlage einsetzen …")
            einsetzen.setToolTip("Struktur, Nahtgruppen und Arbeitsgänge aus einer gespeicherten Vorlage übernehmen")
            einsetzen.clicked.connect(lambda: self.vorlage_waehlen())
            merken = QPushButton("Als Vorlage speichern …")
            merken.setToolTip("Struktur, Nahtgruppen, Arbeitsgänge, Zeitvorgabe und Komplexität (ohne Einzelteile und "
                              "ohne Preis von Hand) für spätere Baugruppen merken")
            merken.clicked.connect(lambda: self.vorlage_merken())
            ablauf = QPushButton("Ablauf einsetzen …")
            ablauf.setObjectName("ablauf_einsetzen")
            ablauf.setToolTip("Nur Arbeitsgänge mit Bereich, Rüst- und Stückzeit, Zeitvorgabe und Komplexität aus einer "
                              "Vorlage übernehmen; Struktur und Nahtgruppen bleiben")
            ablauf.clicked.connect(lambda: self.vorlage_waehlen(nur_ablauf=True))
            ablauf.setEnabled(not nur_lesen)
            unten.addWidget(einsetzen)
            unten.addWidget(ablauf)
            unten.addWidget(merken)
        step_k, ursprung_k, stl_k = self.step_knopf(), self.ursprung_knopf(), self.stl_knopf()
        unten.addWidget(step_k)
        unten.addWidget(stl_k)
        unten.addWidget(ursprung_k)
        unten.addStretch(1)
        unten.addWidget(knoepfe)
        lay.addLayout(unten)
        self._rahmen_bauen(unten, {ursprung_k: ("Konstruktion", "Bearbeiten"),
                                   self.vk_auto: ("Konstruktion", "Vorkalkulation"),
                                   rechnen_k: ("Konstruktion", "Vorkalkulation"),
                                   bestaetigen: ("Konstruktion", "Vorkalkulation"),
                                   einsetzen: ("Konstruktion", "Vorlagen"), merken: ("Konstruktion", "Vorlagen"),
                                   step_k: ("Ausgabe", "Ausgabe"), stl_k: ("Ausgabe", "Ausgabe")})
        tastatur.enter_sperren(self)        # Enter nach einer Eingabe schließt das Fenster nicht
        self.aktualisieren()
        # Supportpaket 24.11.2026: der Rahmen hat den Baum samt 3D schon gebaut (_rahmen_bauen → auffrischen →
        # _baum_nachziehen); ein zweites baum_aufbauen baute das ganze 3D-Modell mit Kanten noch einmal (Öffnen
        # bis 13 s). Neu nur, wenn sich Teile, Unterbaugruppen oder Nähte seitdem geändert haben.
        self._baum_nachziehen()
        if self.vk_auto.isChecked() and not nur_lesen:
            self.vorkalkulation()
        self.vorschlaege_info_neu()
        self.ursprung_merken()

    # -------------------------------------------------------------- Zurücksetzen auf den Ursprung (editor_ursprung)
    def _ursprung_kopf(self):
        return dict(bezeichnung=self.bezeichnung.text(), artikel=self.artikel.text(), anzahl=self.anzahl.value(),
                    muster=self.muster_haken.isChecked(), vk_auto=self.vk_auto.isChecked(),
                    stamm={n: f.toPlainText() if isinstance(f, QPlainTextEdit) else f.text()
                           for n, f in self.stamm_felder.items()},
                    wahl={n: f.isChecked() for n, f in self.stamm_wahl.items()})

    def _ursprung_kopf_setzen(self, k):
        felder = [self.bezeichnung, self.artikel, self.anzahl, self.muster_haken, self.vk_auto,
                  *self.stamm_felder.values(), *self.stamm_wahl.values()]
        for f in felder:
            f.blockSignals(True)
        try:
            self.bezeichnung.setText(k["bezeichnung"])
            self.artikel.setText(k["artikel"])
            self.anzahl.setValue(k["anzahl"])
            self.muster_haken.setChecked(k["muster"])
            self.vk_auto.setChecked(k["vk_auto"])
            for n, f in self.stamm_felder.items():
                w = k["stamm"].get(n) or ""
                f.setPlainText(w) if isinstance(f, QPlainTextEdit) else f.setText(w)
            for n, f in self.stamm_wahl.items():
                f.setChecked(bool(k["wahl"].get(n)))
        finally:
            for f in felder:
                f.blockSignals(False)

    def _ursprung_anzeigen(self):
        for tab in (self.knoten_tab, self.teile_tab, self.naht_tab, self.ag_tab, self.steck_tab):
            tab.aufbauen()
        self.wahl_3d = []
        self._vorschlaege_zeigen()
        self.aktualisieren()
        self.vorschlaege_info_neu()

    def ursprung_import(self):
        """Stand aus dem STEP-Import (bg['ursprung'], beim Import gemerkt) oder None."""
        u = self.bg.get(URSPRUNG)
        if not isinstance(u, dict):
            return None
        bg = copy.deepcopy({k: v for k, v in u.items() if k not in ("teile", "kopf")})
        bg.update(id=self.bg["id"], ursprung=copy.deepcopy(u))
        for n in ("knoten", "arbeitsgaenge", "naehte"):
            bg[n] = [x for x in bg.get(n) or () if isinstance(x, dict)]
        bg["stamm"] = bg.get("stamm") if isinstance(bg.get("stamm"), dict) else {}
        bg["steckverbindungen"] = [self._steck_flach(v) for v in steckverbindung.liste(bg)]
        zuordnung = {(z[0], z[1]): z for z in u.get("teile") or () if isinstance(z, list) and len(z) == 4}
        teile, gefunden = [], set()
        for t in self.teile:
            t = dict(t)
            z = zuordnung.get((t["_q"].get("pos"), t["_q"].get("artikel")))
            if z is not None:
                gefunden.add((z[0], z[1]))
                t.update(drin=True, knoten=baugruppe.zuordnung(dict(bg_knoten=z[2]))[1] or "", je=z[3] or 1,
                         hilfe=None)
            teile.append(t)
        if zuordnung and len(gefunden) == len(zuordnung):       # alle wiedergefunden: von Hand dazu = wieder raus
            for t in teile:
                if (t["_q"].get("pos"), t["_q"].get("artikel")) not in gefunden:
                    t["drin"] = False
        kopf = dict(self._ursprung_kopf(), stamm={n: str(v) for n, v in bg["stamm"].items() if not isinstance(v, bool)},
                    wahl={n: v for n, v in bg["stamm"].items() if isinstance(v, bool)})
        kopf.update({k: v for k, v in (u.get("kopf") or {}).items() if k in ("bezeichnung", "anzahl")})
        return dict(bg=bg, teile=teile, knicke=[], laengsnaehte={}, getrennt=[], lagen={}, kopf=kopf)

    # -------------------------------------------------------------- Struktur und Teile
    def _teile_aufbauen(self, vorwahl):
        """Zeilen der Teiletabelle: alle Positionen außer Baugruppen und Teilen anderer Baugruppen."""
        self.teile = []
        self.fremd = 0
        for q in self.positionen:
            if ist_baugruppe(q) or not q.get("id"):
                continue
            bg_id, kn = baugruppe.zuordnung(q)
            if bg_id and bg_id != self.bg["id"]:
                self.fremd += 1
                continue
            drin = bg_id == self.bg["id"] or q["id"] in vorwahl
            if isinstance(vorwahl, dict) and not bg_id and isinstance(vorwahl.get(q["id"]), tuple):
                # Satz → Schweißbaugruppe (umwandeln.py): Knoten, Stück je Knoten und Positionierhilfe vorgegeben
                kn_v, je_v, hilfe_v = (tuple(vorwahl[q["id"]]) + (None, None, None))[:3]
                self.teile.append(dict(_id=q["id"], _q=q, drin=True, knoten=kn_v or "", je=je_v or 1, hilfe=hilfe_v,
                                       haupt=q.get("bg_haupt") == "ja", **self._gravur_vorgabe(q)))
                continue
            self.teile.append(dict(_id=q["id"], _q=q, drin=drin, knoten=kn or "",
                                   je=q.get("je_knoten") if drin and bg_id else
                                   (q.get("je_satz") or 1) if drin else 1,
                                   hilfe=q.get("bg_hilfe") if drin and bg_id else None,
                                   haupt=bool(drin and bg_id and q.get("bg_haupt") == "ja"), **self._gravur_vorgabe(q)))
        # Übersicht bei vielen Positionen (Patrick 03.11.2026): zuerst die Teile dieser Baugruppe, dann die freien
        # Positionen nach Satz zusammen (ohne Satz zuletzt), sonst wie im Angebot
        satz_rang = {}
        for t in self.teile:
            satz_rang.setdefault(str(t["_q"].get("satz") or "").strip() or None, len(satz_rang))
        self.teile.sort(key=lambda t: (not t["drin"], satz_rang[str(t["_q"].get("satz") or "").strip() or None]
                                       if str(t["_q"].get("satz") or "").strip() else len(satz_rang)))

    def _teil_verstecken(self, z):
        """Filter der Einzelteile: ohne „Alle Positionen zeigen“ nur die Teile der Baugruppe (keine drin: alle);
        Suchtext in Pos., Artikel, Bezeichnung, Profil oder Satz."""
        alle = getattr(self, "teile_alle", None)
        if alle is not None and not alle.isChecked() and not z.get("drin") and any(t.get("drin") for t in self.teile):
            return True
        such = getattr(self, "teile_suche", None)
        text = such.text().strip().lower() if such is not None else ""
        if not text:
            return False
        q = z["_q"]
        return not any(text in str(q.get(n) or "").lower() for n in ("pos", "artikel", "bezeichnung", "profil_id",
                                                                       "satz"))

    def _teile_filter_geaendert(self, *_):
        self.teile_tab.filtern()
        frei = sum(1 for t in self.teile if not t.get("drin"))
        self.teile_alle.setText(f"Alle Positionen zeigen (+{frei} freie)" if frei else "Alle Positionen zeigen")

    def _gravur_vorgabe(self, q):
        """Häkchen und Schrifthöhe der Artikelnummer-Gravur: gespeichert (Spalte bg_gravur), sonst nach den
        Einstellungen gravur_artikel und gravur_schrifthoehe."""
        h_einst = self.einstellungen.get("gravur_schrifthoehe") or 10
        h = q.get("bg_gravur")
        if h is None:
            return dict(gravur=bool(gravierbar(q) and self.einstellungen.get("gravur_artikel") == "ja"),
                        gravur_h=h_einst)
        return dict(gravur=h > 0, gravur_h=h if h > 0 else h_einst)

    def alle_gravieren(self, an=True):
        """Häkchen Artikelnr. gravieren für alle Teile der Baugruppe setzen bzw. entfernen."""
        for t in self.teile:
            if t.get("drin") and gravierbar(t["_q"]):
                t["gravur"] = an
        self.teile_tab.aufbauen()
        self.aktualisieren()

    def _teil_optionen(self):
        """Einzelteile der Baugruppe für die Spalte Teil der Nahtgruppen (Länge aus)."""
        return [("", None)] + [(" ".join(x for x in (f"Pos. {_text(t['_q'].get('pos'))}", str(t["_q"].get("artikel") or ""),
                                                     str(t["_q"].get("profil_id") or "")) if x), t["_id"])
                               for t in self.teile if t.get("drin")]

    def _laengen_aus(self):
        """Länge je Naht aus dem gewählten Einzelteil (Spalte Länge aus, Patrick 03.11.2026); eine Länge von Hand
        (anders als die zuletzt gerechnete) schaltet zurück auf frei. Ergebnis: True, wenn sich etwas geändert hat."""
        teile = {t["_id"]: t["_q"] for t in self.teile if t.get("drin")}
        neu = False
        for n in self.bg["naehte"]:
            art = n.get("laenge_aus")
            if art not in bg_mengen.LAENGE_AUS:
                for f in ("laenge_aus", "laenge_auto", "laenge_teil", "laenge_text"):
                    n.pop(f, None)
                continue
            if baugruppe._zahl(n.get("laenge_auto")) and n.get("laenge") != n["laenge_auto"]:
                for f in ("laenge_aus", "laenge_auto", "laenge_teil", "laenge_text"):
                    n.pop(f, None)
                neu = True
                continue
            if n.get("laenge_teil") not in teile and teile:
                n["laenge_teil"] = next(iter(teile))
                neu = True
            wert, text = bg_mengen.naht_laenge_aus(art, teile.get(n.get("laenge_teil")), self.k)
            n["laenge_text"] = text
            if wert is not None:
                if n.get("laenge") != wert:
                    n["laenge"] = wert
                    neu = True
                n["laenge_auto"] = wert
        return neu

    def _knoten_optionen(self, ohne=None):
        out = [(DIREKT, "")]
        for k in self.bg["knoten"]:
            if k.get("id") != ohne:
                out.append((k.get("name") or "Unterbaugruppe", k["id"]))
        return out

    def _seite_struktur(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        links = QVBoxLayout()
        links.addWidget(QLabel("<b>Unterbaugruppen</b>"))
        self.knoten_tab = ZeilenTabelle([
            Spalte("name", "Name", breite=150),
            Spalte("menge", "Menge", "ganz", 60, tipp="Stück dieser Unterbaugruppe je übergeordneter Baugruppe"),
            Spalte("parent", "gehört zu", "auswahl", 140, optionen=lambda: self._knoten_optionen()),
            Spalte("_je", "Stück je\nBaugruppe", "anzeige", 110, anzeige=self._knoten_je)],
            self.bg["knoten"], self._struktur_geaendert)
        links.addWidget(self.knoten_tab, 1)
        leiste = QHBoxLayout()
        neu = QPushButton("Unterbaugruppe hinzufügen")
        neu.clicked.connect(lambda: self.knoten_neu())
        weg = QPushButton("Unterbaugruppe entfernen")
        weg.setToolTip("Teile, Nahtgruppen und Arbeitsgänge der Unterbaugruppe wandern eine Ebene höher")
        weg.clicked.connect(lambda: self.knoten_entfernen(self.knoten_tab.markierte()))
        leiste.addWidget(neu)
        leiste.addWidget(weg)
        leiste.addStretch(1)
        links.addLayout(leiste)
        lay.addLayout(links, 2)
        rechts = QVBoxLayout()
        kopf = QHBoxLayout()
        kopf.addWidget(QLabel("<b>Einzelteile</b> (Positionen des Angebots)"))
        kopf.addStretch(1)
        self.teile_suche = QLineEdit()
        self.teile_suche.setPlaceholderText("Suchen …")
        self.teile_suche.setToolTip("Sucht in Pos., Artikelnummer, Profil und Satz")
        self.teile_suche.setClearButtonEnabled(True)
        self.teile_suche.setMaximumWidth(260)
        kopf.addWidget(self.teile_suche)
        self.teile_alle = QCheckBox("Alle Positionen zeigen")
        self.teile_alle.setToolTip("Ohne Häkchen stehen nur die Teile dieser Baugruppe in der Liste. Mit Häkchen auch "
                                   "die freien Positionen des Angebots (nach Satz geordnet), um Teile hinzuzufügen. "
                                   "Teile anderer Baugruppen stehen nie hier.")
        kopf.addWidget(self.teile_alle)
        rechts.addLayout(kopf)
        self.teile_tab = ZeilenTabelle([
            Spalte("drin", "in Bau-\ngruppe", "haken", 60),
            Spalte("haupt", "Haupt-\nteil", "haken", 55,
                   tipp="Hauptbauteil der Baugruppe (höchstens eins): steht in Stückliste und Angebot zuerst"),
            Spalte("_pos", "Pos.", "anzeige", 50, anzeige=lambda z, r: str(z["_q"].get("pos") or "")),
            Spalte("_teil", "Teil", "anzeige", 260, anzeige=self._teil_text),
            Spalte("knoten", "Unterbaugruppe", "auswahl", 150, optionen=lambda: self._knoten_optionen()),
            Spalte("je", "Stück je Unter-\nbaugruppe", "ganz", 90),
            Spalte("_je", "Stück je\nBaugruppe", "anzeige", 110, anzeige=self._teil_je),
            Spalte("hilfe", "Positionier-\nhilfe", "auswahl", 125, vk=True,
                   optionen=[("(Vorschlag)", None)] + [(h, h) for h in POSITIONIERHILFEN],
                   tipp="Wie das Teil beim Schweißen seine Lage findet; leer = Vorschlag der Vorkalkulation"),
            Spalte("gravur", "Artikelnr.\ngravieren", "haken", 75,
                   tipp="Artikelnummer auf das Rohr bzw. Blech gravieren (Positionierhilfe beim Schweißen); Lage "
                        "automatisch, beim Blech im Blech-Editor verschiebbar"),
            Spalte("gravur_h", "Schrift-\nhöhe [mm]", "zahl", 70, tipp="Schrifthöhe der Gravur (Vorgabe in den "
                                                                       "Einstellungen)"),
            Spalte("_gravur_info", "Gravur", "anzeige", 140, anzeige=self._gravur_text),
            Spalte("_hilfe_vk", "Vorschlag", "anzeige", 200, anzeige=self._hilfe_text)],
            self.teile, self.aktualisieren, self._teil_herkunft)
        self.teile_tab.verstecken = self._teil_verstecken
        self.teile_suche.textChanged.connect(self._teile_filter_geaendert)
        self.teile_alle.toggled.connect(self._teile_filter_geaendert)
        self._teile_filter_geaendert()
        rechts.addWidget(self.teile_tab, 1)
        leiste = QHBoxLayout()
        for text, an in (("Alle gravieren", True), ("Keine gravieren", False)):
            b = QPushButton(text)
            b.setToolTip("Häkchen Artikelnr. gravieren für alle Bleche und Rohre der Baugruppe")
            b.clicked.connect(lambda _=False, an=an: self.alle_gravieren(an))
            leiste.addWidget(b)
        leiste.addStretch(1)
        rechts.addLayout(leiste)
        # Knickrahmen aus markierten Rohren mit Gehrung (wie im STEP-Prüfdialog und im Fenster Satz in 3D)
        rechts.addLayout(self.knick_knoepfe())
        self.knick_info = QLabel()
        self.knick_info.setWordWrap(True)
        self.knick_info.setObjectName("nebentext")
        rechts.addWidget(self.knick_info)
        if self.fremd:
            rechts.addWidget(QLabel(f"{self.fremd} weitere Position(en) gehören zu einer anderen Baugruppe."))
        lay.addLayout(rechts, 3)
        return w

    def _knoten_je(self, z, _r):
        f = baugruppe.faktor(self.bg, z.get("id"))
        return _text(f) if f is not None else ("?", True)

    def _teil_text(self, z, _r):
        q = z["_q"]
        teile = [q.get("artikel"), q.get("bezeichnung"), q.get("profil_id"),
                 _text(q.get("laenge")) + " mm" if q.get("laenge") else None]
        return " · ".join(str(t) for t in teile if t) or q.get("art") or ""

    def _teil_je(self, z, _r):
        if not z.get("drin"):
            return ""
        f = baugruppe.faktor(self.bg, z.get("knoten") or "")
        if f is None:
            return ("?", True)
        return _text((z.get("je") or 1) * f)

    def _gravur_text(self, z, _r):
        if not z.get("drin") or not z.get("gravur"):
            return ""
        q = z["_q"]
        if not gravierbar(q):
            return ("nur Rohrlaser- und Blechteile", True)
        if not str(q.get("artikel") or "").strip():
            return ("Artikelnummer fehlt", WARNUNG)
        from . import gravur_text
        b, h = gravur_text.masse(q["artikel"], z.get("gravur_h") or 0)
        if not kein_laserteil(q) and q.get("laenge") and not gravur_text.lage_laengs(q["laenge"], (), b):
            return (f"{_text(b, 0)} mm lang: Rohr zu kurz", WARNUNG)
        return f"{_text(b, 0)} × {_text(h, 0)} mm"

    def _hilfe_text(self, z, _r):
        v = self.hilfe_vk.get(z["_id"]) if z.get("drin") else None
        return f"{v[0]}: {v[1]}" if v else ""

    def _teil_herkunft(self, z, feld):
        if feld != "hilfe" or not z.get("drin"):
            return None
        v = self.hilfe_vk.get(z["_id"])
        if z.get("hilfe"):
            return (vorkalk.HAND, f"Vorschlag wäre {v[0]}" if v else None)
        return (vorkalk.VORSCHLAG, f"{v[0]}, {v[1]}") if v else None

    def knoten_neu(self, name=None, menge=1, parent=""):
        k = dict(id=baugruppe.neue_id(), name=name or f"Unterbaugruppe {len(self.bg['knoten']) + 1}", menge=menge,
                 parent=parent or None)
        self.bg["knoten"].append(k)
        self.knoten_tab.aufbauen()
        self._auswahl_neu()
        self.aktualisieren()
        return k["id"]

    def knoten_entfernen(self, zeilen):
        for r in sorted(zeilen, reverse=True):
            k = self.bg["knoten"][r]
            oben = k.get("parent") or ""
            for x in self.bg["knoten"]:
                if x.get("parent") == k["id"]:
                    x["parent"] = oben or None
            for x in self.bg["naehte"] + self.bg["arbeitsgaenge"]:
                if x.get("knoten") == k["id"]:
                    x["knoten"] = oben or None
            for t in self.teile:
                if t.get("knoten") == k["id"]:
                    t["knoten"] = oben
            del self.bg["knoten"][r]
        self.knoten_tab.aufbauen()
        self._auswahl_neu()
        self.aktualisieren()

    def _struktur_geaendert(self):
        """Zyklus sofort abweisen: 'gehört zu' zurück auf die Baugruppe selbst."""
        for k in self.bg["knoten"]:
            if k.get("parent") and (k["parent"] == k["id"] or not baugruppe.darf_unter(self.bg, k["id"], k["parent"])):
                self.fehler.setText(f"'{k.get('name')}' kann nicht unter sich selbst hängen.")
                k["parent"] = None
                self.knoten_tab.optionen_neu()
        self._auswahl_neu()
        self.aktualisieren()

    def _auswahl_neu(self):
        for tab in (self.knoten_tab, getattr(self, "teile_tab", None), getattr(self, "naht_tab", None),
                    getattr(self, "ag_tab", None)):
            if tab is not None:
                tab.optionen_neu()

    def teil_setzen(self, position_id, drin=True, knoten="", je=1):
        """Einzelteil zuordnen (Tests): knoten = Knoten-ID ('' = Baugruppe selbst)."""
        z = next(t for t in self.teile if t["_id"] == position_id)
        z.update(drin=drin, knoten=knoten, je=je)
        self.teile_tab.aufbauen()
        self.aktualisieren()

    # -------------------------------------------------------------- Nahtgruppen
    def _verfahren_optionen(self):
        return [("", None)] + [(z["verfahren"], z["verfahren"]) for z in self.tabellen.get("schweissverfahren") or ()
                               if z.get("verfahren") and z.get("aktiv", True) is not False]

    def _faktor_optionen(self, art, vorgabe=()):
        werte = [str(z["wert"]) for z in self.tabellen.get("schweiss_faktoren") or ()
                 if z.get("art") == art and z.get("wert")]
        return [("", None)] + [(w, w) for w in (werte or list(vorgabe))]

    def _seite_naehte(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.naht_tab = ZeilenTabelle([
            Spalte("nr", "Nr.", breite=45),
            Spalte("knoten", "Unterbaugruppe", "auswahl", 130, optionen=lambda: self._knoten_optionen()),
            Spalte("verfahren", "Verfahren", "auswahl", 90, optionen=self._verfahren_optionen),
            Spalte("nahtart", "Nahtart", "auswahl", 95, optionen=[(n, n) for n in NAHTARTEN]),
            Spalte("mass", "a-Maß /\nDicke [mm]", "zahl", 80, tipp="Kehlnaht: a-Maß; Stumpf- und Ecknaht: Blechdicke"),
            Spalte("dicke", "Wand-\ndicke [mm]", "zahl", 70,
                   tipp="Kleinere Wanddicke der verbundenen Teile (Heftabstand der Vorkalkulation); leer bei Stumpf- "
                        "und Ecknaht = Dicke"),
            Spalte("spalt", "Spalt\n[mm]", "zahl", 55,
                   tipp="Spalt zwischen den Teilen (aus STEP): mehr Schweißgut, Kehlnaht rechnet mit a + Spalt, "
                        "Stumpf- und Ecknaht mit Spalt × Dicke; leer oder 0 = ohne"),
            Spalte("laenge_aus", "Länge aus", "auswahl", 105,
                   optionen=[("frei", None)] + [(x, x) for x in bg_mengen.LAENGE_AUS],
                   tipp="Länge je Naht aus einem Einzelteil rechnen: rundum Teil = Umfang des Profils, Längsnaht Teil "
                        "= Länge des Teils, 2 Seiten = 2 × Breite des Profils; frei = Länge selbst eintragen. Ändert "
                        "man die Länge von Hand, gilt wieder frei"),
            Spalte("laenge_teil", "Teil", "auswahl", 150, optionen=lambda: self._teil_optionen(),
                   tipp="Einzelteil, aus dem die Länge kommt (Spalte Länge aus)"),
            Spalte("laenge", "Länge je\nNaht [mm]", "zahl", 85),
            Spalte("anzahl", "Anzahl", "ganz", 55, tipp="Gleiche Nähte je Stück der Unterbaugruppe"),
            Spalte("beidseitig", "beidseitig", "haken", 65),
            Spalte("geschweisst", "geschweißt\n[%]", "zahl", 70,
                   tipp="Stichnaht: Anteil der Länge, der geschweißt wird (z. B. 50 = Stichnaht 50/100); leer = 100 % "
                        "durchgehend. Je weiteren Stich ein Ansatz mit der Zeit je Heftpunkt"),
            Spalte("heftpunkte", "Heftpunkte\nje Naht", "ganz", 75, vk=True),
            Spalte("gesteckt", "gesteckt", "haken", 60, tipp="Teile gesteckt (Stecknase): weniger Heftpunkte"),
            Spalte("rundum", "rundum", "haken", 55, tipp="Umfangsnaht um ein Rohr (Mindestzahl Heftpunkte rundum)"),
            Spalte("lage", "Lage", "auswahl", 60, optionen=lambda: self._faktor_optionen("Schweißlage", baugruppe.LAGEN),
                   vk=True, tipp=", ".join(f"{k} {v}" for k, v in baugruppe.LAGEN.items()) + "; die Vorkalkulation "
                   "schlägt sie aus dem Nahtverlauf im STEP vor (Regel Schweißlage)"),
            Spalte("zugang", "Zugänglichkeit", "auswahl", 95, vk=True,
                   optionen=lambda: self._faktor_optionen("Zugänglichkeit"),
                   tipp="Zugänglichkeit für den Brenner (Faktor auf die Lichtbogenzeit und das Verputzen); die "
                        "Vorkalkulation schlägt sie aus der Erreichbarkeit im STEP vor"),
            Spalte("qualitaet", "Qualität", "auswahl", 85, optionen=lambda: self._faktor_optionen("Qualität")),
            Spalte("werkstoff", "Werkstoff", "auswahl", 90, vk=True,
                   optionen=lambda: self._faktor_optionen("Werkstoff", KATEGORIEN),
                   tipp="Werkstoff der Teile (Faktor Werkstoff auf die Lichtbogenzeit, Edelstahl: Beizen); leer = "
                        "Stahl. Die Vorkalkulation schlägt ihn aus den Teilen vor"),
            Spalte("nacharbeit", "Nacharbeit", "auswahl", 120, vk=True,
                   optionen=[("", None)] + [(n, n) for n in NACHARBEIT_STUFEN],
                   tipp="Verputzen bzw. Schleifen der Naht (Arbeitsgang Verputzen der Vorkalkulation)"),
            Spalte("zeit_hand", "Zeit von\nHand [min]", "zahl", 80, tipp="Zeit je Stück der Unterbaugruppe; geht vor"),
            Spalte("_zeit", "Zeit je\nBaugruppe", "anzeige", 95, anzeige=lambda z, r: self._zeile_wert("Naht", z, "zeit")),
            Spalte("_kosten", "Kosten je\nBaugruppe", "anzeige", 95,
                   anzeige=lambda z, r: self._zeile_wert("Naht", z, "kosten")),
            Spalte("_rechenweg", "Rechenweg (je Stück der Unterbaugruppe)", "anzeige", 330,
                   anzeige=lambda z, r: self._naht_ergebnis(z).get("rechenweg") or "",
                   tipp="Naht [m] × Lichtbogenzeit je m × Faktoren ÷ Lichtbogenzeitfaktor + Heftpunkte × Zeit je "
                        "Heftpunkt (+ Zusatzlagen)"),
            Spalte("_hinweis", "Hinweis", "anzeige", 200, anzeige=lambda z, r: self._zeile_wert("Naht", z, "hinweis"))],
            self.bg["naehte"], self.aktualisieren, self._naht_herkunft)
        # Plan Schweißbaugruppe 10.11.2026, L1: Grundansicht ohne Querscrollen, die übrigen Spalten per Schalter;
        # was die Grundansicht nicht zeigt, steht zur markierten Nahtgruppe im Feld unter der Tabelle
        kopf = QHBoxLayout()
        self.naht_alle = QCheckBox("Alle Spalten")
        self.naht_alle.setToolTip("Aus: Grundansicht (Nr., Unterbaugruppe, Verfahren, Nahtart, a-Maß, Länge, Anzahl, "
                                  "Heftpunkte, Zeit, Kosten, Hinweis). An: auch Wanddicke, Spalt, Länge aus Teil, "
                                  "beidseitig, Stichnaht, Lage, Zugänglichkeit, Qualität, Werkstoff, Nacharbeit, "
                                  "Zeit von Hand und Rechenweg zum Ändern")
        self.naht_alle.setChecked(bool(BaugruppeDialog.NAHT_ALLE_SPALTEN))
        self.naht_alle.toggled.connect(self._naht_spalten)
        self.naht_spalten_info = QLabel()
        self.naht_spalten_info.setObjectName("nebentext")
        kopf.addWidget(self.naht_alle)
        kopf.addWidget(self.naht_spalten_info, 1)
        lay.addLayout(kopf)
        lay.addWidget(self.naht_tab, 1)
        self.naht_tab.itemSelectionChanged.connect(self._naht_detail)
        # Rechenweg je Nahtgruppe sichtbar ohne Scrollen (Patrick 03.11.2026)
        self.naht_weg = QLabel()
        self.naht_weg.setWordWrap(True)
        self.naht_weg.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.naht_weg.setStyleSheet(f"color: {design.AKZENT_DUNKEL};")
        lay.addWidget(self.naht_weg)
        leiste = FlussLayout()
        neu = QPushButton("Nahtgruppe hinzufügen")
        neu.clicked.connect(lambda: self.naht_neu())
        kopie = QPushButton("Markierte kopieren")
        kopie.clicked.connect(lambda: self._kopieren(self.bg["naehte"], self.naht_tab))
        weg = QPushButton("Markierte entfernen")
        weg.clicked.connect(lambda: self._entfernen(self.bg["naehte"], self.naht_tab))
        stamm = QPushButton("Kennwerte neu aus Stammdaten")
        stamm.setToolTip("Gemerkte Kennwerte aller Nahtgruppen verwerfen und mit den aktuellen Stammdaten rechnen")
        stamm.clicked.connect(self.kennwerte_neu)
        regel = QPushButton("a-Maß und Spalt bestätigen")
        regel.setToolTip("a-Maß nach Regel und eingerechneten Spalt der markierten Nahtgruppen als geprüft übernehmen")
        regel.clicked.connect(lambda: self.regel_bestaetigen(self.naht_tab.markierte()))
        zeichnung = QPushButton("Aus Zeichnung …")
        zeichnung.setToolTip("Zeichnung der Baugruppe (PDF, DXF, Scan) lesen: a-Maße der Schweißangaben in die "
                             "Kehlnähte übernehmen, Stückliste mit den Einzelteilen vergleichen")
        zeichnung.clicked.connect(lambda: self.aus_zeichnung())
        zeichnung.setEnabled(not self.nur_lesen)
        for b in (neu, kopie, weg, stamm, regel, zeichnung):
            leiste.addWidget(b)
        leiste.addStretch(1)
        lay.addLayout(leiste)
        lay.addWidget(self._vorschlaege_box())
        lay.addWidget(hilfe.Hinweis(
            "Je Zeile eine Gruppe gleicher Nähte. Schweißzeit = Naht [m] × Kennwert [min/m] × Faktoren (Lage, "
            "Zugänglichkeit, Qualität) ÷ Lichtbogenzeitfaktor + Heftpunkte × Zeit je Heftpunkt; Kennwerte und "
            "Faktoren stehen unter Einstellungen (Schweißverfahren, Schweiß-Kennwerte, Schweiß-Faktoren). Fehlt ein "
            "Kennwert, rechnet die Zeile keine Zeit und zeigt den Grund. Eine Zeit von Hand geht immer vor.",
            schluessel="baugruppe_naehte"))
        return w

    NAHT_ALLE_SPALTEN = False       # Schalter 'Alle Spalten' gilt, bis das Programm endet (für jede Baugruppe)
    NAHT_GRUND = ("nr", "knoten", "verfahren", "nahtart", "mass", "laenge", "anzahl", "heftpunkte", "_zeit",
                  "_kosten", "_hinweis")
    NAHT_DETAIL = (("lage", "Lage"), ("zugang", "Zugänglichkeit"), ("qualitaet", "Qualität"),
                   ("werkstoff", "Werkstoff"), ("nacharbeit", "Nacharbeit"), ("dicke", "Wand [mm]"),
                   ("spalt", "Spalt [mm]"), ("geschweisst", "geschweißt [%]"), ("zeit_hand", "Zeit von Hand [min]"))

    def _naht_spalten(self, *_):
        """Grundansicht oder alle Spalten der Nahtgruppen (L1); Spalten, in denen eine Eingabe ungültig ist, bleiben
        sichtbar."""
        alle = self.naht_alle.isChecked()
        BaugruppeDialog.NAHT_ALLE_SPALTEN = alle
        versteckt = 0
        for c, sp in enumerate(self.naht_tab.spalten):
            weg = not alle and sp.schluessel not in self.NAHT_GRUND
            self.naht_tab.setColumnHidden(c, weg)
            versteckt += weg
        # Teil 2, L6: die Grundansicht passt immer in die Breite (kein waagerechter Rollbalken); mit allen Spalten
        # gelten wieder die frei ziehbaren Breiten
        kopf = self.naht_tab.horizontalHeader()
        if alle:
            if getattr(self, "_naht_breiten", None):
                kopf.setSectionResizeMode(QHeaderView.Interactive)
                for c, b in enumerate(self._naht_breiten):
                    self.naht_tab.setColumnWidth(c, b)
        else:
            if getattr(self, "_naht_breiten", None) is None:
                self._naht_breiten = [self.naht_tab.columnWidth(c) for c in range(len(self.naht_tab.spalten))]
            for c, sp in enumerate(self.naht_tab.spalten):
                schmal = sp.schluessel in ("nr", "anzahl", "heftpunkte")
                kopf.setSectionResizeMode(c, QHeaderView.Fixed if schmal else QHeaderView.Stretch)
                if schmal:
                    self.naht_tab.setColumnWidth(c, 64 if sp.schluessel == "nr" else 92)
        self.naht_spalten_info.setText(f"Grundansicht: {versteckt} Spalten ausgeblendet" if versteckt else "")
        self.naht_spalten_info.setToolTip("Lage, Zugänglichkeit, Qualität, Werkstoff, Nacharbeit, Stichnaht, Zeit von "
                                          "Hand …: ihre Werte stehen zur markierten Nahtgruppe unter der Tabelle")
        self._naht_detail()

    def _naht_detail(self):
        """Feld unter der Tabelle: zur markierten Nahtgruppe (sonst zur ersten) die Werte, die die Grundansicht
        nicht zeigt, gelbe Vorschläge mit Begründung, Rechenweg und Hinweis."""
        lab = getattr(self, "naht_weg", None)
        if lab is None:
            return
        naehte = self.bg["naehte"]
        if not naehte:
            lab.setText("")
            return
        mark = [r for r in self.naht_tab.markierte() if r < len(naehte)]
        n = naehte[mark[0] if mark else 0]
        teile = []
        for feld, titel in self.NAHT_DETAIL:
            w = n.get(feld)
            if w in (None, ""):
                continue
            t = f"{titel} <b>{_text(w) if isinstance(w, (int, float)) else w}</b>"
            if vorkalk.naht_status(n, feld) == vorkalk.VORSCHLAG:
                grund = ((n.get("vk") or {}).get(feld) or {}).get("text")
                t += (f" <span style='background: {GELB_FLAECHE};'>&nbsp;Vorschlag"
                      + (f": {grund}" if grund else "") + "&nbsp;</span>")
            teile.append(t)
        for feld, titel in (("beidseitig", "beidseitig"), ("gesteckt", "gesteckt"), ("rundum", "rundum")):
            if n.get(feld):
                teile.append(f"<b>{titel}</b>")
        weg = self._naht_ergebnis(n).get("rechenweg")
        hinweis = self._zeile_wert("Naht", n, "hinweis")
        hinweis = hinweis[0] if isinstance(hinweis, tuple) else hinweis
        zeilen = [f"<b>Nahtgruppe {n.get('nr') or ''}</b>" + (" · " + " · ".join(teile) if teile else "")]
        if weg:
            zeilen.append(f"Rechenweg (je Stück der Unterbaugruppe): {weg}")
        if hinweis:
            zeilen.append(f"Hinweis: {hinweis}")
        lab.setTextFormat(Qt.RichText)
        lab.setText("<br>".join(zeilen))

    def _vorschlaege_box(self):
        """Nahtkandidaten aus der STEP-Messung: nur Vorschläge, erst 'Markierte übernehmen' macht Nahtgruppen."""
        self.vorschlag_rahmen = QGroupBox("Nahtkandidaten aus STEP (prüfen, dann übernehmen)")
        vl = QVBoxLayout(self.vorschlag_rahmen)
        self.vorschlag_tab = QTableWidget(0, 7)
        self.vorschlag_tab.setHorizontalHeaderLabels(["Unterbaugruppe", "Stoßart", "Länge je Naht [mm]", "Anzahl",
                                                      "Dicke [mm]", "Körper", "Aufteilung der Länge"])
        self.vorschlag_tab.horizontalHeader().setStretchLastSection(True)
        self.vorschlag_tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.vorschlag_tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.vorschlag_tab.verticalHeader().setDefaultSectionSize(22)
        self.vorschlag_tab.setMaximumHeight(150)
        vl.addWidget(self.vorschlag_tab)
        leiste = QHBoxLayout()
        uebernehmen = QPushButton("Markierte übernehmen")
        uebernehmen.setToolTip("Markierte Vorschläge als Nahtgruppen anlegen; Verfahren und a-Maß danach eintragen")
        uebernehmen.clicked.connect(lambda: self.vorschlaege_uebernehmen())
        verwerfen = QPushButton("Markierte verwerfen")
        verwerfen.clicked.connect(lambda: self.vorschlaege_verwerfen())
        self.regel_haken = QCheckBox("a-Maß nach Regel vorschlagen")
        self.regel_haken.setToolTip(f"Kehlnaht: a = {_text(self._regel_faktor())} × kleinere Wanddicke, abgerundet auf "
                                    "0,5 mm (Faktor unter Einstellungen); bis zur Bestätigung als Hinweis markiert")
        leiste.addWidget(uebernehmen)
        leiste.addWidget(verwerfen)
        leiste.addWidget(self.regel_haken)
        leiste.addStretch(1)
        vl.addLayout(leiste)
        self._vorschlaege_zeigen()
        return self.vorschlag_rahmen

    def _vorschlaege_zeigen(self):
        vs = self.bg.setdefault("vorschlaege", [])
        namen = {k["id"]: k.get("name") or "Unterbaugruppe" for k in self.bg["knoten"]}
        self.vorschlag_tab.setRowCount(len(vs))
        for r, v in enumerate(vs):
            texte = [namen.get(v.get("knoten"), DIREKT), v.get("nahtart") or "", _text(v.get("laenge")),
                     _text(v.get("anzahl")), _text(v.get("dicke")),
                     ", ".join(f"{a}+{b}" for a, b in (x for x in v.get("teile") or () if x and len(x) == 2)),
                     v.get("aufteilung") or ""]
            for c, s in enumerate(texte):
                self.vorschlag_tab.setItem(r, c, QTableWidgetItem(s))
        self.vorschlag_rahmen.setVisible(bool(vs))

    def _vorschlag_zeilen(self, zeilen=None):
        if zeilen is None:
            zeilen = {i.row() for i in self.vorschlag_tab.selectionModel().selectedIndexes()}
        return sorted(z for z in zeilen if 0 <= z < len(self.bg["vorschlaege"]))

    def vorschlaege_uebernehmen(self, zeilen=None):
        """Markierte Vorschläge (zeilen: Indizes, sonst die Auswahl) als Nahtgruppen anlegen und aus der Liste nehmen.
        Ergebnis: IDs der neuen Nahtgruppen."""
        zeilen = self._vorschlag_zeilen(zeilen)
        regel = self._regel_faktor() if self.regel_haken.isChecked() else None
        neu = [self.naht_neu(baugruppe.vorschlag_naht(self.bg["vorschlaege"][r], regel)) for r in zeilen]
        self.vorschlaege_verwerfen(zeilen)
        return neu

    def _regel_faktor(self):
        w = self.db.einstellung("schweiss_a_regel") if self.db is not None else None
        return w if isinstance(w, (int, float)) and w > 0 else baugruppe.A_REGEL_VORGABE

    def aus_zeichnung(self, pfad=None, melden=True):
        """Zeichnung der Baugruppe lesen (zeichnung_baugruppe, Plan S9): a-Maße in die Kehlnähte ohne bzw. mit a-Maß
        nach Regel (Zeichnung maßgebend), Stückliste gegen die Einzelteile. pfad: sonst Dateiauswahl. Ergebnis:
        dict(geaendert, a_masse, abweichungen, hinweise) oder None (abgebrochen)."""
        from PySide6.QtWidgets import QFileDialog
        from . import zeichnung_baugruppe as zb
        if self.nur_lesen:
            return None
        if pfad is None:
            pfad, _ = QFileDialog.getOpenFileName(self, "Zeichnung der Baugruppe", "",
                                                  "Zeichnung (*.pdf *.dxf *.png *.jpg *.jpeg *.tif *.tiff)")
            if not pfad:
                return None
        ordner = getattr(getattr(self.parent(), "f", None), "programmordner", None)    # Tesseract für Scans
        erg = zb.lesen(pfad, ordner)
        geaendert = zb.anwenden(self.bg, erg, self._regel_faktor())
        teile = [dict(name=t["_q"].get("bezeichnung") or t["_q"].get("artikel") or "",
                      menge=int((t.get("je") or 1) * (baugruppe.faktor(self.bg, t.get("knoten") or "") or 1)))
                 for t in self.teile if t.get("drin")]
        abw = zb.abgleich(erg, teile)
        masse = zb.a_masse(erg)
        self.bg["zeichnung"] = dict(datei=str(pfad).replace("\\", "/").rsplit("/", 1)[-1], a_masse=masse,
                                    stueckliste=len(erg["stueckliste"]), abweichungen=abw)
        if geaendert:
            self.naht_tab.aufbauen()
        self.aktualisieren()
        out = dict(geaendert=geaendert, a_masse=masse, abweichungen=abw, hinweise=erg["hinweise"])
        if melden:
            zeilen = [f"a-Maße der Zeichnung: {', '.join(_text(a) for a in masse) or 'keine'}; "
                      f"{geaendert} Kehlnaht-Gruppe{'n' if geaendert != 1 else ''} gesetzt"
                      + (" (mehrere Größen: nach Wanddicke, bitte bestätigen)" if len(masse) > 1 and geaendert else "")]
            if erg["stueckliste"]:
                zeilen.append("Stückliste passt zu den Einzelteilen." if not abw else
                              "Stückliste weicht ab:\n" + "\n".join(abw[:10]))
            zeilen += erg["hinweise"]
            bausteine.mitteilen(self, "Zeichnung der Baugruppe", "\n".join(zeilen))
        return out

    def regel_bestaetigen(self, zeilen=None):
        """a-Maß nach Regel und Spalt der markierten Nahtgruppen (zeilen: Indizes, sonst alle) als geprüft
        übernehmen."""
        zeilen = range(len(self.bg["naehte"])) if zeilen is None else zeilen
        for r in zeilen:
            self.bg["naehte"][r].pop("mass_regel", None)
            if baugruppe.spalt_faktor(self.bg["naehte"][r]) > 1:
                self.bg["naehte"][r]["spalt_ok"] = True
        self.aktualisieren()

    def vorschlaege_verwerfen(self, zeilen=None):
        weg = set(self._vorschlag_zeilen(zeilen))
        self.bg["vorschlaege"] = [v for i, v in enumerate(self.bg["vorschlaege"]) if i not in weg]
        self._vorschlaege_zeigen()

    @tempo.gemessen("BG: Naht anlegen")
    def naht_neu(self, werte=None):
        nr = max([int(n["nr"]) for n in self.bg["naehte"] if str(n.get("nr") or "").isdigit()], default=0) + 1
        vorlage = self.bg["naehte"][-1] if self.bg["naehte"] else {}
        n = dict(id=baugruppe.neue_id(), nr=str(nr), anzahl=1,
                 verfahren=vorlage.get("verfahren") or next((v for _, v in self._verfahren_optionen() if v), None),
                 nahtart=vorlage.get("nahtart") or NAHTARTEN[0])
        n.update(werte or {})
        self.bg["naehte"].append({k: v for k, v in n.items() if v is not None})
        self.naht_tab.aufbauen()
        self.aktualisieren()
        return n["id"]

    def kennwerte_neu(self):
        self.stand_verwerfen = True
        for n in self.bg["naehte"]:
            n.pop("stand", None)
        self.aktualisieren()

    def _naht_aktuell(self, n):
        """Nahtgruppe so, wie sie gerechnet wird: geänderte Schlüsselwerte = ohne gemerkten Stand."""
        alt = self.stand_alt.get(n.get("id"))
        if "stand" in n and (alt is None or any(alt.get(k) != n.get(k) for k in NAHT_SCHLUESSEL)):
            n = {k: v for k, v in n.items() if k != "stand"}
        return n

    # -------------------------------------------------------------- Arbeitsgänge
    def _satz_optionen(self):
        return [("", None)] + [(f"{s} ({_text(v)} €/h)" if isinstance(v, (int, float)) else s, s)
                               for s, v in sorted(self.saetze.items())]

    def _seite_arbeitsgaenge(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.ag_tab = ZeilenTabelle([
            Spalte("name", "Arbeitsgang", "auswahl", 150, optionen=[(a, a) for a in ARBEITSGAENGE], frei=True, vk=True),
            Spalte("bereich", "Bereich", "auswahl", 115,
                   optionen=[("automatisch", None)] + [(b, b) for b in bg_vorgabe.BEREICHE],
                   tipp="Bereich in der Kalkulation (Vorbereitung, Heften, Schweißen, Nachbearbeitung, Weitere); "
                        "automatisch = aus der Vorkalkulation bzw. dem Namen, Fremdleistung immer eigener Bereich"),
            Spalte("gruppe", "Prozess-\ngruppe", "auswahl", 130,
                   optionen=[("automatisch", None)] + [(t, g) for g, t, _ in bg_prozess.GRUPPEN],
                   tipp="Prozessgruppe für Fertigungsfolge und Varianten (Mechanik und Oberfläche lassen sich je "
                        "Variante schalten); automatisch = aus dem Namen"),
            Spalte("nur_oberflaeche", "nur mit\nOberfläche", "haken", 78,
                   tipp="Nur in Varianten mit Oberfläche (z. B. Nähte bündig schleifen für die Beschichtung); "
                        "Pflichtarbeiten wie Spritzer entfernen ohne Haken"),
            Spalte("knoten", "Unterbaugruppe", "auswahl", 130, optionen=lambda: self._knoten_optionen()),
            Spalte("satz_id", "Stundensatz", "auswahl", 150, optionen=self._satz_optionen),
            Spalte("menge", "Menge", "zahl", 55, tipp="Einheiten je Stück der Unterbaugruppe (leer = 1)", vk=True),
            Spalte("bezug", "Menge aus", "auswahl", 95, optionen=[(b, None if b == bg_mengen.HAND else b)
                                                                   for b in bg_mengen.BEZUEGE],
                   tipp="Menge automatisch aus den Einzelteilen: Gewicht [kg], Oberfläche [m²], Länge [m], Naht [m] "
                        "oder Anzahl Teile je Stück der Unterbaugruppe (z. B. Verzinken €/kg, Pulvern €/m²)"),
            Spalte("zeit_min", "Zeit je\nEinheit [min]", "zahl", 80, vk=True),
            Spalte("kosten_einheit", "Kosten je\nEinheit [€]", "zahl", 80, tipp="z. B. Fremdleistung, Material"),
            Spalte("ruest_min", "Rüstzeit\n[min]", "zahl", 70, tipp="einmal je Auftrag bzw. Staffelstufe", vk=True),
            Spalte("einmal_eur", "Einmal-\nbetrag [€]", "zahl", 80, tipp="Vorrichtung, Lehre, Prüfmittel, Programm …"),
            Spalte("umlage", "Umlage", "auswahl", 115, optionen=[(u, u) for u in baugruppe.UMLAGEN]),
            Spalte("anteil", "Anteil [%]", "zahl", 60, tipp="nur bei Umlage 'anteilig'"),
            Spalte("fremd", "Fremd", "haken", 50, tipp="Fremdleistung (Zuschlag Fremdleistung statt Fertigung)"),
            Spalte("_kosten", "je Baugruppe", "anzeige", 90,
                   anzeige=lambda z, r: self._zeile_wert("Arbeitsgang", z, "kosten")),
            Spalte("_einmal", "einmalig", "anzeige", 80,
                   anzeige=lambda z, r: self._zeile_wert("Arbeitsgang", z, "einmal")),
            Spalte("_hinweis", "Hinweis", "anzeige", 160,
                   anzeige=lambda z, r: self._zeile_wert("Arbeitsgang", z, "hinweis"))],
            self.bg["arbeitsgaenge"], self.aktualisieren, self._ag_herkunft)
        self.mengen_info = QLabel()
        self.mengen_info.setObjectName("nebentext")
        self.mengen_info.setToolTip("Mengen je Baugruppe aus den Einzelteilen (Gewicht, Außenfläche, Nahtlänge, Teile); "
                                    "Arbeitsgänge mit „Menge aus“ rechnen damit")
        lay.addWidget(self.mengen_info)
        lay.addWidget(self.ag_tab, 1)
        leiste = FlussLayout()
        neu = QPushButton("Arbeitsgang hinzufügen")
        neu.clicked.connect(lambda: self.arbeitsgang_neu())
        vor = QPushButton("Vorrichtung hinzufügen")
        vor.setToolTip("Einmalkosten für eine Vorrichtung (Umlage je Auftrag)")
        vor.clicked.connect(lambda: self.arbeitsgang_neu(dict(name="Vorrichtung", umlage=baugruppe.UMLAGE_AUFTRAG)))
        katalog = QPushButton("Aus Zusatzarbeiten …")
        katalog.setToolTip("Arbeitsgang aus den Zusatzarbeiten der Stammdaten übernehmen (Stundensatz, Zeit, Preis)")
        katalog.setEnabled(bool(self._katalog()))
        katalog.clicked.connect(lambda: self.arbeitsgang_aus_katalog())
        kopie = QPushButton("Markierte kopieren")
        kopie.clicked.connect(lambda: self._kopieren(self.bg["arbeitsgaenge"], self.ag_tab))
        weg = QPushButton("Markierte entfernen")
        weg.clicked.connect(lambda: self._entfernen(self.bg["arbeitsgaenge"], self.ag_tab))
        for b in (neu, vor, katalog, kopie, weg):
            leiste.addWidget(b)
        leiste.addStretch(1)
        leiste.addWidget(QLabel("Wendevorgänge je Baugruppe"))
        self.wenden = RechenSpinGanz()
        self.wenden.setRange(0, 99)
        self.wenden.setValue(int(self.bg.get("wenden") or 0))
        self.wenden.setToolTip("Wie oft die Baugruppe beim Schweißen gewendet oder umgespannt wird (Vorkalkulation: "
                               "Zeit je Wenden × Faktor nach Gewicht aus den Stammdaten der Baugruppe)")
        self.wenden.valueChanged.connect(self._wenden_geaendert)
        self._wenden_zeigen()
        leiste.addWidget(self.wenden)
        lay.addLayout(leiste)
        lay.addLayout(self._folge_leiste())
        lay.addLayout(self._vorrichtung_leiste())
        lay.addWidget(hilfe.Hinweis(
            "Laufende Kosten je Stück: Zeit je Einheit × Menge × Stundensatz + Kosten je Einheit × Menge. Rüstzeit "
            "und Einmalbetrag fallen einmal je Auftrag bzw. Staffelstufe an und werden auf die Baugruppen verteilt: "
            "'je Auftrag' ganz, 'anteilig' mit dem Anteil in %, 'wiederverwendbar' gar nicht (Vorrichtung schon "
            "vorhanden). Fremd = Fremdleistung mit Zuschlag Fremdleistung.", schluessel="baugruppe_arbeitsgaenge"))
        return w

    # ------------------------------------------------------------------ ASM-006 Vorrichtungskosten (Plan N4)
    def _vorrichtung_leiste(self):
        """Haken enge Toleranz, Vorschlag für den Einmalbetrag einer Vorrichtung mit „Übernehmen“ und Hinweis auf eine
        schon gebaute Vorrichtung (Wiederholauftrag desselben Kunden) mit „Übernehmen“ (vorrichtung.py)."""
        from . import vorrichtung
        box = QVBoxLayout()
        zeile = QHBoxLayout()
        self.toleranz_haken = QCheckBox("enge Toleranz")
        self.toleranz_haken.setToolTip("Baugruppe mit enger Toleranz: Vorrichtung aufwendiger (Faktor enge Toleranz in "
                                       "den Stammdaten der Schweißbaugruppe, Art Vorrichtung)")
        self.toleranz_haken.setChecked(bool(self.bg.get(vorrichtung.TOLERANZ)))
        self.toleranz_haken.toggled.connect(self._toleranz_geaendert)
        self.toleranz_haken.setEnabled(not self.nur_lesen)
        zeile.addWidget(self.toleranz_haken)
        self.vorrichtung_knopf = QPushButton("Vorschlag übernehmen")
        self.vorrichtung_knopf.setToolTip("Vorgeschlagenen Einmalbetrag in die Vorrichtung eintragen (ohne Vorrichtung: "
                                          "neue Zeile Vorrichtung)")
        self.vorrichtung_knopf.clicked.connect(lambda: self.vorrichtung_vorschlag_uebernehmen())
        zeile.addWidget(self.vorrichtung_knopf)
        self.vorrichtung_info_text = QLabel()
        self.vorrichtung_info_text.setWordWrap(True)
        self.vorrichtung_info_text.setMinimumWidth(10)
        self.vorrichtung_info_text.setObjectName("nebentext")
        zeile.addWidget(self.vorrichtung_info_text, 1)
        box.addLayout(zeile)
        zeile = QHBoxLayout()
        self.wieder_knopf = QPushButton("Übernehmen")
        self.wieder_knopf.setToolTip("Vorrichtung als „wiederverwendbar“ rechnen: kein neuer Einmalbetrag")
        self.wieder_knopf.clicked.connect(lambda: self.vorrichtung_wieder_uebernehmen())
        zeile.addWidget(self.wieder_knopf)
        self.wieder_text = QLabel()
        self.wieder_text.setWordWrap(True)
        self.wieder_text.setMinimumWidth(10)
        zeile.addWidget(self.wieder_text, 1)
        box.addLayout(zeile)
        seite = self.parent()
        kopf = getattr(seite, "kopf", None) or {}
        self.vorrichtung_frueher = vorrichtung.frueher(
            self.db or getattr(seite, "db", None), getattr(seite, "id", None), kopf.get("kundennr"),
            self.p.get("artikel"), self.p.get("bezeichnung"))
        self._vorrichtung_zeigen()
        return box

    def _toleranz_geaendert(self, an):
        from . import vorrichtung
        if an:
            self.bg[vorrichtung.TOLERANZ] = True
        else:
            self.bg.pop(vorrichtung.TOLERANZ, None)
        self.aktualisieren()

    def vorrichtung_vorschlag(self):
        from . import vorrichtung
        try:
            return vorrichtung.vorschlag(self.bg, self._positionen_mit_zuordnung(), self.tabellen)
        except Exception:       # noqa: BLE001 – Vorschlag ist Beiwerk
            return None

    def _positionen_mit_zuordnung(self):
        """Positionen mit der Zuordnung wie gerade im Fenster (Teile drin/raus, Unterbaugruppe, Stück je)."""
        out = [dict(q) for q in self.positionen]
        ids = {q.get("id"): i for i, q in enumerate(out)}
        for t in getattr(self, "teile", ()):
            i = ids.get(t["_id"])
            if i is None:
                continue
            if t.get("drin"):
                out[i]["bg_knoten"] = baugruppe.zuordnung_text(self.bg["id"], t.get("knoten") or "")
                out[i]["je_knoten"] = t.get("je") or 1
            elif baugruppe.zuordnung(out[i])[0] == self.bg["id"]:
                out[i]["bg_knoten"] = None
        return out

    def _vorrichtung_zeigen(self):
        from . import vorrichtung
        if getattr(self, "vorrichtung_info_text", None) is None:
            return
        v = self.vorrichtung_vorschlag()
        self.vorrichtung_info_text.setText("Vorschlag Vorrichtung: " + v["text"] if v else
                                           "Vorschlag Vorrichtung: erst Einzelteile in die Baugruppe nehmen.")
        self.vorrichtung_knopf.setEnabled(bool(v) and not self.nur_lesen)
        tr = getattr(self, "vorrichtung_frueher", None)
        offen = vorrichtung.wieder_offen(self.bg, tr)
        self.wieder_text.setText("HINWEIS: " + vorrichtung.hinweis_wieder(tr) if offen else "")
        geister.sichtbar(self.wieder_text, offen)     # nie als eigenes Fenster (Supportpaket 27.11.2026)
        geister.sichtbar(self.wieder_knopf, offen)
        self.wieder_knopf.setEnabled(not self.nur_lesen)

    def vorrichtung_vorschlag_uebernehmen(self):
        """„Vorschlag übernehmen“: Einmalbetrag der Vorrichtung = Vorschlag. Ergebnis: Betrag oder None."""
        from . import vorrichtung
        v = self.vorrichtung_vorschlag()
        if not v or self.nur_lesen:
            return None
        vorrichtung.uebernehmen(self.bg, v["betrag"])
        self.ag_tab.aufbauen()
        self.aktualisieren()
        return v["betrag"]

    def vorrichtung_wieder_uebernehmen(self):
        """Hinweis Wiederholauftrag „Übernehmen“: Vorrichtung als wiederverwendbar. Ergebnis: Anzahl Zeilen."""
        from . import vorrichtung
        if not self.vorrichtung_frueher or self.nur_lesen:
            return 0
        n = vorrichtung.wieder_uebernehmen(self.bg, self.vorrichtung_frueher)
        self.ag_tab.aufbauen()
        self.aktualisieren()
        return n

    def _wenden_geaendert(self, n):
        if n:
            self.bg["wenden"] = n
        else:
            self.bg.pop("wenden", None)
        self._wenden_zeigen()
        self.aktualisieren()

    def _wenden_zeigen(self):
        """Wendevorgänge aus STEP als Vorschlag gelb mit Begründung (wie die Felder der Tabellen)."""
        st = vorkalk.wenden_status(self.bg)
        self.wenden.setStyleSheet(f"background: {GELB_FLAECHE}; color: {GELB_TEXT};" if st == vorkalk.VORSCHLAG else "")
        grund = ((self.bg.get("vk") or {}).get("wenden") or {}).get("text")
        tipp = ("Wie oft die Baugruppe beim Schweißen gewendet oder umgespannt wird (Vorkalkulation: Zeit je Wenden × "
                "Faktor nach Gewicht; Vorschlag aus der Erreichbarkeit der Nähte im STEP)")
        self.wenden.setToolTip(f"{HERKUNFT[st]}: {grund}\n\n{tipp}" if st and grund else tipp)

    def arbeitsgang_neu(self, werte=None):
        a = dict(id=baugruppe.neue_id(), name="Vorrichten", umlage=baugruppe.UMLAGE_AUFTRAG,
                 satz_id="Schweißen" if "Schweißen" in self.saetze else None)
        if werte and ("satz" in werte or "satz_id" in werte):
            a.pop("satz_id")
        a.update(werte or {})
        self.bg["arbeitsgaenge"].append({k: v for k, v in a.items() if v is not None})
        self.ag_tab.aufbauen()
        self.aktualisieren()
        return a["id"]

    def _katalog(self):
        """Aktive Zusatzarbeiten der Stammdaten, die an einer Baugruppe Sinn ergeben (ohne s/Stück = Laserzeit)."""
        return {z["name"]: z for z in self.tabellen.get("zusatzarbeiten") or ()
                if z.get("name") and z.get("aktiv") != "nein" and z.get("art") != "s/Stück"}

    def arbeitsgang_aus_katalog(self, name=None, dialog=None):
        """Arbeitsgang aus einer Zusatzarbeit anlegen (name vorgegeben: ohne Auswahlfenster). Ohne name: Auswahl mit
        Suche und Häkchen wie im Fenster Zusatzarbeiten (Plan 03.11.2026), oben die an der Bezeichnung der Baugruppe
        erkannten; mehrere auf einmal. dialog(d) bedient die Auswahl statt exec (Tests). Ergebnis: ID (bei mehreren
        die letzte) oder None."""
        katalog = self._katalog()
        if name is None:
            from . import zusatz_erkennung
            from .zusatz_dialog import ZusatzWahl
            da = {a.get("name") for a in self.bg.get("arbeitsgaenge") or ()}
            vs = [e["name"] for e in zusatz_erkennung.erkannt(self.p or {}, list(katalog.values())) if e["name"] not in da]
            d = ZusatzWahl(self, katalog, vs, "Arbeitsgang aus Zusatzarbeiten")
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
                return None
            ids = [self.arbeitsgang_aus_katalog(n) for n in d.gewaehlt()]
            return ids[-1] if ids else None
        if name not in katalog:
            return None
        from .zusatz_regeln import katalog_mit_regel      # Preis der passenden Arbeitsgang-Regel (Abrechnungsregeln)
        z = katalog_mit_regel(katalog[name], self.p, None, self.k, self.tabellen) if self.k else katalog[name]
        return self.arbeitsgang_neu(baugruppe.arbeitsgang_vorlage(z))

    def _kopieren(self, liste, tab):
        for r in tab.markierte():
            neu = {k: v for k, v in copy.deepcopy(liste[r]).items() if k not in ("stand", "vk")}
            neu["id"] = baugruppe.neue_id()
            if "nr" in neu:
                neu["nr"] = str(max([int(n["nr"]) for n in liste if str(n.get("nr") or "").isdigit()], default=0) + 1)
            liste.append(neu)
        tab.aufbauen()
        self.aktualisieren()

    def _entfernen(self, liste, tab):
        for r in reversed(tab.markierte()):
            del liste[r]
        tab.aufbauen()
        self.aktualisieren()

    # -------------------------------------------------------------- Stammdaten und Übersicht
    def _seite_stamm(self):
        w = QWidget()
        form = QFormLayout(w)
        self.stamm_felder = {}
        for n, titel in baugruppe.STAMM_FELDER:
            if n in LANGTEXT:
                f = QPlainTextEdit(str(self.bg["stamm"].get(n) or ""))
                f.setFixedHeight(54)
            else:
                f = QLineEdit(str(self.bg["stamm"].get(n) or ""))
            if n in STAMM_RECHNEN:          # Serieneffekt, Losgröße: rechnen sofort mit
                f.setPlaceholderText(STAMM_RECHNEN[n][0])
                f.setToolTip(STAMM_RECHNEN[n][1])
                f.textChanged.connect(self.aktualisieren)
            self.stamm_felder[n] = f
            form.addRow(titel, f)
        self.stamm_wahl = {}
        for n, titel, tipp in baugruppe.STAMM_WAHL:
            f = QCheckBox(titel)
            f.setChecked(bool(self.bg["stamm"].get(n)))
            f.setToolTip(tipp)
            self.stamm_wahl[n] = f
            form.addRow("", f)
        # Oberfläche strukturiert und Beschichtungsfläche (Paket 2, 01.12.2026)
        kopf = QLabel("<b>Oberfläche / Beschichtung</b> (Spezifikation und abrechenbare Fläche)")
        kopf.setTextFormat(Qt.RichText)
        form.addRow(kopf)
        for n, titel, tipp in baugruppe.OB_FELDER:
            f = QLineEdit(str(self.bg["stamm"].get(n) or ""))
            f.setPlaceholderText(tipp)
            f.setToolTip(tipp)
            if n in baugruppe.OB_RECHNEN:
                f.textChanged.connect(self.aktualisieren)
            self.stamm_felder[n] = f
            form.addRow(titel, f)
        for n, titel, tipp in baugruppe.OB_WAHL:
            f = QCheckBox(titel)
            f.setChecked(bool(self.bg["stamm"].get(n)))
            f.setToolTip(tipp)
            f.toggled.connect(self.aktualisieren)
            self.stamm_wahl[n] = f
            form.addRow("", f)
        self.flaeche_info = QLabel()
        self.flaeche_info.setWordWrap(True)
        form.addRow("Fläche je BG", self.flaeche_info)
        return w

    def _seite_uebersicht(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.balken = Kostenbalken("Kosten je Baugruppe")
        lay.addWidget(self.balken)
        self.uebersicht = QLabel()
        self.uebersicht.setWordWrap(True)
        self.uebersicht.setTextFormat(Qt.RichText)
        self.uebersicht.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        lay.addWidget(self.uebersicht, 1)
        return w

    # -------------------------------------------------------------- Rechnen
    def daten(self):
        """Baugruppe mit den aktuellen Eingaben (Stand nur, wo er gilt)."""
        bg = copy.deepcopy(self.bg)
        bg["naehte"] = [self._naht_aktuell(n) for n in bg["naehte"]]
        bg["stamm"] = {}
        for n, f in getattr(self, "stamm_felder", {}).items():
            t = (f.toPlainText() if isinstance(f, QPlainTextEdit) else f.text()).strip()
            if t:
                bg["stamm"][n] = t
        for n, f in getattr(self, "stamm_wahl", {}).items():
            if f.isChecked():
                bg["stamm"][n] = True
        bg["steckverbindungen"] = [self._steck_daten(v) for v in self.bg["steckverbindungen"]]
        if not bg["steckverbindungen"]:
            bg.pop("steckverbindungen")
        if hasattr(self, "vk_auto"):
            bg["stamm"]["vk_auto"] = self.vk_auto.isChecked()
        return bg

    def _position(self, bg=None):
        return dict(self.p, art=BAUGRUPPE, stueck=self.anzahl.value(), baugruppe=baugruppe.speichern(bg or self.daten()),
                    bezeichnung=self.bezeichnung.text().strip() or None, artikel=self.artikel.text().strip() or None,
                    muster=self.muster_haken.wert() if hasattr(self, "muster_haken") else self.p.get("muster"))

    def _positionen_neu(self, p):
        """Positionen des Angebots mit dieser Baugruppe und den Zuordnungen des Dialogs, abgeglichen (für den Status)."""
        teile = {t["_id"]: t for t in self.teile}
        out = []
        for q in self.positionen:
            if q is self.p or (self.p.get("id") and q.get("id") == self.p.get("id")):
                continue
            t = teile.get(q.get("id"))
            if t is not None:
                q = dict(q, **self._zuordnung(t))
            out.append(q)
        out.append(p)
        for i, feld, wert in baugruppe.abgleich(out):     # wie nach OK: Satz und Stückzahlen folgen der Struktur
            out[i] = dict(out[i], **{feld: wert})
        return out

    def _zuordnung(self, t):
        if not t.get("drin"):
            return dict(bg_knoten=None, je_knoten=None, bg_hilfe=None, bg_gravur=None, bg_haupt=None)
        return dict(bg_knoten=baugruppe.zuordnung_text(self.bg["id"], t.get("knoten") or ""), je_knoten=t.get("je") or 1,
                    bg_hilfe=t.get("hilfe") or None, bg_haupt="ja" if t.get("haupt") else None,
                    bg_gravur=float(t.get("gravur_h") or 0) if t.get("gravur") and gravierbar(t["_q"]) else 0.0)

    def _zeile_wert(self, art, z, was):
        r = next((x for x in (self.erg or {}).get("zeilen", ()) if x["art"] == art and x["id"] == z.get("id")), None)
        if r is None and art == "Arbeitsgang" and z.get("id") in ((self.erg or {}).get("inaktiv") or ()):
            return f"nicht in {(self.erg or {}).get('variante') or 'der Variante'}" if was == "hinweis" else ""
        if r is None:
            return ("Unterbaugruppe fehlt", WARNUNG) if was == "hinweis" else ""
        if was == "zeit":
            return _min(r["zeit_min"])
        if was == "kosten":
            return _euro(r["kosten"])
        if was == "einmal":
            return _euro(r["einmal"]) if r["einmal"] else ""
        w = r["werte"]
        if w.get("fehlt"):
            return (w["fehlt"], WARNUNG)
        if art == "Naht":
            teile = [f"{_text(round(w['naht_m'] * r['faktor'], 2))} m"]
            if z.get("laenge_aus") and z.get("laenge_text"):
                teile.append(f"Länge: {z['laenge_text']}")
            elif z.get("aufteilung"):
                teile.append(f"Länge aus STEP: {z['aufteilung']}")
            if w.get("hand"):
                teile.append("Zeit von Hand")
            elif w.get("richtwert"):
                teile.append(RICHTWERT)
            if w.get("material"):
                teile.append(f"Zusatz/Gas {_euro(w['material'] * r['faktor'])}")
            if w.get("verbrauch_hinweis"):
                teile.append(w["verbrauch_hinweis"])
            if w.get("spalt_faktor", 1) > 1:
                teile.append(f"Spalt {_text(z.get('spalt'))} mm (Schweißgut ×{_text(round(w['spalt_faktor'], 2))})")
            if w.get("lagen", 1) > 1:
                teile.append(f"{w['lagen']} Lagen (+ {_text(round(w['zwischen_min'], 2))} min Zwischenzeit)")
            regel_text = baugruppe.a_mass_text(z.get("dicke"), self._regel_faktor(), z.get("dicke_max"))
            offen = ([f"a-Maß nach Regel ({regel_text})" if regel_text else "a-Maß nach Regel"]
                     if baugruppe.regel_offen(z) else []) + \
                (["Spalt"] if baugruppe.spalt_offen(z) else [])
            if offen:
                return (", ".join(teile + [" und ".join(offen) + ", bitte bestätigen"]), WARNUNG)
            if self._naht_aktuell(z).get("stand"):
                teile.append(f"Kennwerte vom {z['stand'].get('datum') or '?'}")
                if baugruppe.stand_veraltet(z, self.tabellen):       # A3: geprüfte Nahtgruppe, Stammdaten neuer
                    teile.append("in den Stammdaten geändert (Knopf „Kennwerte neu aus Stammdaten“)")
            return ", ".join(teile)
        if w.get("umlage") == baugruppe.UMLAGE_WIEDER and w.get("einmal"):
            return "wiederverwendbar: einmalig nicht berechnet"
        a = w.get("auto")                       # Automatik je Arbeitsgang (01.12.2026)
        if a:
            if a["hand"]:
                return f"{a['herkunft']} (automatisch wäre: {a['text'] or a['fehlt'] or '–'})"
            return a["herkunft"] + (f": {a['text']}" if a["text"] else "")
        return ""

    def zeit_vorgabe(self, w, vorschlag=None):
        """Eingaben des Felds Kalkulation: Zeit (bg_zeit_feld) in die Baugruppe übernehmen und neu rechnen. Die
        automatische Zeit und die Merkmale beim Setzen werden gemerkt (Hinweis, wenn sich die Baugruppe später
        ändert), jede Änderung der Zeiten kommt ins Protokoll der Baugruppe. vorschlag = übernommener Lernvorschlag."""
        if self.nur_lesen:
            return
        from . import bg_vorgabe
        alt = bg_vorgabe.vorgabe(self.bg)
        neu = dict(gesamt_min=w.get("gesamt_min"), stueck_min=w["stueck_min"], ruest_min=w["ruest_min"],
                   bereiche=w["bereiche"])
        zahlen_neu = any(neu[n] != alt[n] for n in neu)
        z = (self.erg or {}).get("zeiten")
        auto = z if zahlen_neu else None
        wer = self._kuerzel()
        if zahlen_neu:
            vs = dict(min=vorschlag["min"], n=vorschlag["n"]) if vorschlag else None
            if not vorschlag and alt["vorschlag"] and neu["gesamt_min"] == alt["gesamt_min"]:
                vs = alt["vorschlag"]           # die Gesamtzeit aus dem Vorschlag steht noch
        else:
            vs = alt["vorschlag"]
        bg_vorgabe.vorgabe_setzen(self.bg, auto=auto, merkmale=getattr(self, "_zeit_merkmale", None) if zahlen_neu
                                  else None, satz_id=w["satz_id"], grund=w["grund"],
                                  frei=None if w.get("frei", True) else False, vorschlag=vs,
                                  am=datetime.date.today().strftime("%d.%m.%Y") if zahlen_neu else alt["am"] or None,
                                  von=wer if zahlen_neu else alt["von"] or None, **neu)
        if zahlen_neu:
            bg_vorgabe.protokollieren(self.bg, alt, auto_min=(z or {}).get("auto_je_bg_min"), von=wer,
                                      am=datetime.datetime.now().strftime("%d.%m.%Y %H:%M"), grund=w["grund"],
                                      vorschlag=dict(min=vorschlag["min"], n=vorschlag["n"]) if vorschlag else None)
        if zahlen_neu or w.get("frei", True) != alt["frei"]:
            self._zeit_entschieden = True       # beim Speichern als Kalkulationsentscheidung merken (bg_zeitlernen)
        bg_vorgabe.komplex_setzen(self.bg, w["komplex_faktor"], w["komplex_gruende"])
        bg_vorgabe.schnell_setzen(self.bg, w.get("material_eur"), w.get("zukauf_eur"))
        self.aktualisieren()

    def _kuerzel(self):
        try:
            return str(self.db.einstellung("benutzer_kuerzel") or "") if self.db is not None else ""
        except Exception:       # noqa: BLE001
            return ""

    def _angebot_nummer(self):
        kopf = getattr(self.parent(), "kopf", None) or {}
        return str(kopf.get("nummer") or "")

    def _zeit_lernen_zeigen(self, bg, positionen):
        """Editor 2.0: Merkmale der Baugruppe, Hinweis „Zeit von Hand prüfen“ und Zeitvorschlag aus vergleichbaren
        Baugruppen im Feld Kalkulation: Zeit. Reine Anzeige: nichts wird von allein übernommen."""
        from . import bg_vorgabe, bg_zeitlernen
        z = (self.erg or {}).get("zeiten")
        try:
            self._zeit_merkmale = m = bg_zeitlernen.merkmale(bg, positionen, self.k, self.erg)
        except Exception:       # noqa: BLE001 – Beiwerk, das Fenster darf daran nicht scheitern
            self._zeit_merkmale = m = None
        self.zeit_feld.pruef_setzen(bg_vorgabe.pruefen(bg, z, m))
        vs = None
        if self.db is not None and z and m:
            if getattr(self, "_zeit_faelle", None) is None:
                self._zeit_faelle = bg_zeitlernen.faelle(self.db)
            vs = bg_zeitlernen.vorschlag(None, m, z.get("auto_je_bg_min"), ohne=(self._angebot_nummer(), bg.get("id")),
                                         daten=self._zeit_faelle)
        self._zeit_vorschlag = vs
        v = bg_vorgabe.vorgabe(bg)
        genommen = bool(vs and v["gesamt_min"] is not None and abs(v["gesamt_min"] - vs["min"]) < 0.05)
        self.zeit_feld.vorschlag_setzen(vs, uebernommen=genommen)
        if getattr(self, "zeit_vorschlag_knopf", None) is not None:
            self.zeit_vorschlag_knopf.setEnabled(bool(vs) and not genommen and not self.nur_lesen)

    def stueckliste_zeigen(self):
        """Editor 2.0: Stückliste aus dem Stand des Fensters (bg_stueckliste)."""
        d = bg_stueckliste.StuecklisteDialog(self, self.daten(), self.teile, self.anzahl.value(), self.step_name())
        d.exec()

    def zeit_gesamt_fokus(self):
        """Schnellzugriff „Gesamtzeit überschreiben“: Abschnitt Zeit aufklappen und ins Feld springen."""
        k = getattr(self, "klappen", None)
        if k:
            k["zeit"].oeffnen(True)
        f = self.zeit_feld.felder["gesamt_min"]
        f.setFocus()
        f.selectAll()

    def zeit_vorschlag_nehmen(self):
        """Lernvorschlag als Gesamtzeit je Baugruppe von Hand übernehmen (nur mit diesem Knopf)."""
        vs = getattr(self, "_zeit_vorschlag", None)
        if self.nur_lesen or not vs:
            return
        from . import bg_vorgabe
        try:
            w = self.zeit_feld.werte()
        except bg_vorgabe.Fehler:
            return
        w["gesamt_min"] = vs["min"]
        if not w["grund"]:
            w["grund"] = f"Lernvorschlag aus {vs['n']} vergleichbaren Baugruppen"
        self.zeit_vorgabe(w, vorschlag=vs)

    def zeit_bestaetigen(self):
        """Hinweis „Zeit von Hand prüfen“: die Zeit gilt weiter, heutiger Stand als Grundlage."""
        if self.nur_lesen:
            return
        from . import bg_vorgabe
        bg_vorgabe.bestaetigen(self.bg, (self.erg or {}).get("zeiten"), getattr(self, "_zeit_merkmale", None))
        self.aktualisieren()

    def zeit_vergleichbare_zeigen(self):
        from . import bg_zeit_dialoge
        vs = getattr(self, "_zeit_vorschlag", None)
        if vs:
            bg_zeit_dialoge.VergleichDialog(self, vs, (self.erg or {}).get("zeiten")).exec()

    def zeit_protokoll_zeigen(self):
        from . import bg_zeit_dialoge
        bg_zeit_dialoge.ProtokollDialog(self, self.bg).exec()

    def zeit_auswertung_zeigen(self):
        from . import bg_zeit_dialoge
        bg_zeit_dialoge.AuswertungDialog(self, self.db).exec()

    def zeit_lernen_merken(self):
        """Beim Speichern des Fensters: die Zeitentscheidung dieser Baugruppe für Lernvorschläge festhalten (eine
        Zeile je Angebot und Baugruppe). Nur, wenn die Zeit in diesem Fenster entschieden wurde oder es die Zeile
        schon gibt: eine kopierte Baugruppe zählt nicht noch einmal."""
        from . import bg_zeitlernen
        nr = self._angebot_nummer()
        if self.db is None or not nr:
            return None
        bg = self.daten()
        if not getattr(self, "_zeit_entschieden", False) and bg_zeitlernen.zeile(self.db, nr, bg.get("id")) is None:
            return None
        return bg_zeitlernen.merken(self.db, nr, baugruppe.name(self._position(bg), bg), bg,
                                    (self.erg or {}).get("zeiten"), getattr(self, "_zeit_merkmale", None),
                                    self._kuerzel())

    def _kopf_zeigen(self):
        """Status als farbiges Kennzeichen und Gesamtpreis des Auftrags in der Kopfzeile."""
        if getattr(self, "kopf_info", None) is None:
            return
        st = str(self.status or "")
        art = st.split(":", 1)[0] if ":" in st else ("OK" if st.startswith("OK") else "")
        farbe = {"FEHLER": stil.ROT, "WARNUNG": stil.ORANGE, "HINWEIS": stil.TEXT_GRAU}.get(art, stil.GRUEN)
        kurz = {"FEHLER": "Fehler", "WARNUNG": "Warnung", "HINWEIS": "Hinweis"}.get(art, "OK")
        self.kopf_info.setToolTip(st)
        self.kopf_info.setText(f"<span style='color:{stil.umsetzen(farbe)}'>● <b>{kurz}</b></span>"
                               + (f"&nbsp;&nbsp;{self._kopf_preis}" if self._kopf_preis else ""))

    def _kopf_rechts_zeigen(self):
        """L5: das Wichtigste oben rechts, ohne Rollen: Preis (mit Einzelteilen, sobald die Kostenübersicht
        gerechnet ist), Fertigung je Baugruppe, Zeit. Die Kopfzeilen der zugeklappten Abschnitte zeigen ihren
        Kurzwert."""
        if getattr(self, "kopf_rechts", None) is None:
            return
        from .bg_kosten_feld import euro
        e = self.erg or {}
        u = getattr(self.kosten_feld, "u", None) or {}
        zt = e.get("zeiten") or {}
        hand = bool(zt.get("hand"))
        zeile = "<tr><td>{}</td><td align=right>&nbsp;&nbsp;<b>{}</b></td></tr>".format
        fert = (e.get("eigen") or 0) + (e.get("fremd") or 0)
        t = "<table cellspacing=0 cellpadding=1>"
        if u.get("verkauf") is not None:
            t += ("<tr><td>Preis je Baugruppe</td><td align=right>&nbsp;&nbsp;<span style='font-size:14pt'><b>"
                  f"{euro(u['verkauf'])}</b></span></td></tr>"
                  + zeile(f"Gesamt bei {self.anzahl.value()} Stk.", euro(u.get("verkauf_auftrag"))))
        t += zeile("Schweißen, Arbeitsgänge, Fremd", _euro(fert))
        t += zeile("Zeit je Baugruppe" + (" (von Hand)" if hand else ""), _min(e.get("zeit_min") or 0))
        from . import bg_sicherheit         # Teil 2, G8: wie sicher sind die Fertigungskosten?
        self.sicherheit = si = bg_sicherheit.bewerten(self.bg, e, getattr(self, "_erfahrung", None))
        if si:
            farbe = {"grün": stil.GRUEN, "gelb": stil.ORANGE, "rot": stil.ROT}[si["ampel"]]
            t += zeile("Sicherheit", f"<span style='color:{stil.umsetzen(farbe)}'>●</span> {si['kurz']}")
        self.kopf_rechts.setToolTip(si["text"] if si else "")
        self.kopf_rechts.setText(t + "</table>")
        k = getattr(self, "klappen", None)
        if k:
            k["zeit"].kurz_setzen(_min(e.get("zeit_min") or 0) + (" · von Hand" if hand else " · automatisch"))
            k["kosten"].kurz_setzen(euro(u["verkauf"]) if u.get("verkauf") is not None else "")
            k["werte"].kurz_setzen(f"{sum(1 for t_ in self.teile if t_.get('drin'))} Teile")

    def erfahrung_zeigen(self):
        """Letzte Ist-Zeit derselben oder einer ähnlichen Baugruppe (bg_erfahrung.letzte) im Feld Kalkulation."""
        if self.db is None or getattr(self, "zeit_feld", None) is None:
            return None
        from . import bg_erfahrung
        e = bg_erfahrung.letzte(self.db, self._position(), self.bg)
        self._erfahrung = e
        self.zeit_feld.erfahrung_setzen(bg_erfahrung.text(e))
        self._kopf_rechts_zeigen()
        return e

    def preis_hand(self, w):
        """Verkaufspreis je Baugruppe von Hand (Feld Kosten) für die aktuelle Anzahl; None = berechnet."""
        if self.nur_lesen:
            return
        if w is None:
            self.bg.pop("preis_hand", None)
        else:
            self.bg["preis_hand"] = dict(preis=w, menge=self.anzahl.value())
        self.aktualisieren()

    def kopf_aendern(self, werte):
        """Gewinn bzw. Zuschlag Fremdleistung des Angebots aus dem Fenster (gilt fürs ganze Angebot, mit OK
        gespeichert; ergebnis['kopf'])."""
        if self.nur_lesen:
            return
        self.kopf_neu.update(werte)
        self.aktualisieren()

    def _kopf_wirksam(self):
        """(Kopf, Einstellungen) des Eltern-Angebots mit den Änderungen aus dem Fenster, sonst (None, None)."""
        par = self.parent()
        if not all(getattr(par, a, None) is not None for a in ("kopf", "k", "tabellen", "einst")):
            return None, None
        if not self.kopf_neu:
            return par.kopf, par.einst
        kopf = dict(par.kopf, **self.kopf_neu)
        db = getattr(par, "db", None)
        if db is not None:
            from . import rechnen
            return kopf, rechnen.einstellungen_angebot(kopf, db.einstellungen())
        from .angebot import KALK_PROZENT
        einst = dict(par.einst)
        for n, w in self.kopf_neu.items():
            if w is not None:
                einst[n] = w / 100 if n in KALK_PROZENT else w
                if n == "gewinn":
                    einst["gewinn_bis_1"] = 0
        return kopf, einst

    def varianten_zeigen(self):
        """ASM-005: Varianten je Baugruppe mit den Eingaben des Fensters rechnen und anzeigen (nur Anzeige)."""
        from . import satz_varianten
        kopf, einst = self._kopf_wirksam()
        par = self.parent()
        v = []
        if kopf is not None:
            try:
                positionen = self._positionen_neu(self._position())
                v = satz_varianten.fuer_baugruppe(kopf, positionen, getattr(par, "ergebnis", None), par.k,
                                                  par.tabellen, einst, len(positionen) - 1)
            except Exception:       # noqa: BLE001 – nur Anzeige
                v = []
        self.varianten_text.setText(satz_varianten.html(v, "BG") if v else
                                    "Keine Varianten: die Baugruppe hat weder Oberfläche noch Zukaufteile.")
        return v

    @tempo.gemessen("BG: Kostenübersicht")
    def kosten_neu(self):
        """Kostenübersicht (bg_kosten): Angebotskalkulation mit den Eingaben des Fensters, wenn das Fenster aus einem
        Angebot kommt (Kopf, Schnittplan, Einstellungen des Eltern-Fensters); sonst nur die eigenen Leistungen."""
        if getattr(self, "kosten_feld", None) is None or self.erg is None:
            return None
        from . import bg_kosten, rechnen
        p = self._position()
        positionen = self._positionen_neu(p)
        par = self.parent()
        zeilen = None
        kopf, einst = self._kopf_wirksam()
        if kopf is not None:
            try:
                zeilen, _ = rechnen.kalkulation(kopf, positionen, getattr(par, "ergebnis", None), par.k,
                                                par.tabellen, einst)
            except Exception:       # noqa: BLE001 – Übersicht ohne Einzelteile statt Abbruch im Fenster
                zeilen = None
        u = bg_kosten.uebersicht(positionen, zeilen, len(positionen) - 1, self.erg)
        alt = getattr(self, "_teil_kosten", None)
        self._teil_kosten = bg_kosten.teil_kosten(positionen, zeilen)       # CAD-005 Kostenfarben im 3D
        if alt != self._teil_kosten and getattr(self.ansicht3d, "kosten", False):
            self.baum_gewaehlt()
        self.kosten_feld.setzen(u)
        from .bg_kosten_feld import euro
        self._kopf_preis = (f"Gesamtpreis <b>{euro(u['verkauf_auftrag'])}</b> ({euro(u['verkauf'])} je BG)"
                            if u.get("verkauf") is not None else "")
        self._kopf_zeigen()
        self._kopf_rechts_zeigen()
        ph = bg_vorgabe.preis_hand(self.bg, self.anzahl.value())
        self.kosten_feld.werte_setzen(ph, {n: (kopf or {}).get(n) for n in ("gewinn", "zuschlag_fremdleistung")})
        return u

    @tempo.gemessen("BG: Fenster aktualisieren")
    def _haupt_eins(self):
        """ASM-002: höchstens ein Hauptbauteil; ein neu gesetztes Häkchen nimmt es dem bisherigen."""
        an = [t for t in self.teile if t.get("haupt")]
        alt = getattr(self, "_haupt_id", None)
        if len(an) > 1:
            neu = next((t for t in an if t["_id"] != alt), an[-1])
            for t in an:
                t["haupt"] = t is neu
            if getattr(self, "teile_tab", None) is not None:
                self.teile_tab.felder_neu("haupt")
            an = [neu]
        self._haupt_id = an[0]["_id"] if an else None

    def aktualisieren(self, *_):
        if getattr(self, "teile", None) is not None:
            self._haupt_eins()
        if getattr(self, "vk_auto", None) is not None and self.vk_auto.isChecked() and not self._vk_laeuft \
                and not self.nur_lesen:
            self._vk_timer.start()      # Vorkalkulation automatisch: nach der Eingabe neu vorschlagen
        if not self.nur_lesen and self._laengen_aus() and getattr(self, "naht_tab", None) is not None:
            for n in ("laenge_aus", "laenge_teil", "laenge"):
                self.naht_tab.felder_neu(n)
        bg = self.daten()
        p = self._position(bg)
        positionen = self._positionen_neu(p)
        if not self.nur_lesen and bg_mengen.anwenden(self.bg, positionen, self.k):   # Menge aus den Einzelteilen
            bg = self.daten()
            p = self._position(bg)
            positionen[-1] = dict(positionen[-1], baugruppe=p["baugruppe"])
            if getattr(self, "ag_tab", None) is not None:
                for n in ("menge", "bezug"):
                    self.ag_tab.felder_neu(n)
        self.mengen = bg_mengen.je_knoten(bg, positionen, self.k)
        self.erg = baugruppe.rechnen(p, self.tabellen, self.saetze, None, self.mengen)
        self._folge_zeigen()
        if getattr(self, "zeit_feld", None) is not None:
            self.zeit_feld.ohne_teile = not any(t.get("drin") for t in self.teile)
            self.zeit_feld.setzen(bg, self.erg.get("zeiten"))
            self._zeit_lernen_zeigen(bg, positionen)
        if getattr(self, "_kosten_timer", None) is not None:
            self._kosten_timer.start()
        m = bg_mengen.mengen(bg, positionen, self.k)
        if getattr(self, "mengen_info", None) is not None:
            self.mengen_info.setText("Je Baugruppe aus den Einzelteilen: " + bg_mengen.text(m))
        if getattr(self, "flaeche_info", None) is not None:
            self.flaeche_info.setText(bg_mengen.flaeche_text(m))
        g = getattr(self, "stamm_felder", {}).get("gewicht")
        if g is not None:
            g.setPlaceholderText(f"leer = aus den Einzelteilen {_text(round(m['gewicht'], 1))} kg" if m["gewicht"]
                                 else "leer = aus den Einzelteilen (Gewicht unbekannt)")
        hv = vorkalk.hilfen_vorschlag(bg, positionen, bg["id"])
        self.hilfe_vk = {positionen[i]["id"]: v for i, v in hv.items()}
        try:        # Teil 2, G7: lohnt sich eine Vorrichtung? (nur Hinweis in den Prüfmeldungen)
            self.vorrichtung_info = vorkalk.vorrichtung_vergleich(
                bg, positionen, vorkalk.Regeln(self.tabellen), {i: vorkalk.hilfe(positionen[i], v)[0]
                                                               for i, v in hv.items()}, self.anzahl.value(), self.k)
        except Exception:       # noqa: BLE001 – Beiwerk, die Rechnung darf daran nicht scheitern
            self.vorrichtung_info = None
        self._vorrichtung_zeigen()
        for tab in (getattr(self, "knoten_tab", None), getattr(self, "teile_tab", None),
                    getattr(self, "naht_tab", None), getattr(self, "ag_tab", None)):
            if tab is not None:
                tab.auffrischen()
        if getattr(self, "naht_weg", None) is not None:
            self._naht_spalten()            # Spalten bleiben nach dem Neuaufbau der Tabelle, Detailfeld neu
        self.verlauf_merken()                   # 3D-Schritt für Rückgängig (bg_verlauf)
        if getattr(self, "knick_info", None) is not None:
            pos = {t_["_id"]: t_["_q"].get("pos") for t_ in self.teile}
            self.knick_info.setText("; ".join(
                f"Neuer Knickrahmen {n} aus Pos. " + ", ".join(sorted({_text(pos.get(pid)) for pid, _ in k["koerper"]}))
                + f": {k['text']} (mit OK eine Position)" for n, k in enumerate(self.knicke, 1)))
        if not hasattr(self, "summe"):
            return
        w = dict(bg_tabellen=self.tabellen, saetze=self.saetze)
        self.status = baugruppe.status(p, w, positionen)
        self._kopf_zeigen()
        e = self.erg
        anzahl = self.anzahl.value()
        n_teile = sum(1 for t in self.teile if t.get("drin"))
        # Plan Schweißbaugruppe 10.11.2026, L3: Ergebnis als Zeilen statt Fließtext, Kostenbalken auch rechts
        zeile = "<tr><td>{}</td><td align=right>&nbsp;<b>{}</b></td></tr>".format
        zt = e.get("zeiten") or {}
        self.summe.setText(
            "<b>Je Baugruppe</b><table cellspacing=0 cellpadding=1>"
            + zeile("Schweißen und Arbeitsgänge", _euro(e["eigen"]))
            + zeile("Fremdleistungen", _euro(e["fremd"]))
            + zeile("davon Einmalkosten umgelegt", _euro(e["einmal"]))
            + zeile(f"Einmalkosten gesamt bei {anzahl} Stk.", _euro(e["einmal_gesamt"]))
            + zeile("Zeit (inkl. Rüstanteil)", _min(e["zeit_min"]))
            + zeile("davon Schweißen", _min(e["schweiss_min"]))
            + (zeile("Stückzeit" + (" (von Hand)" if zt.get("hand_stueck") or zt.get("hand_bereiche") else ""),
                     _min(zt["stueck_min"])) + zeile("Rüstzeit je Auftrag" + (" (von Hand)" if zt.get("hand_ruest")
                                                                               else ""), _min(zt["ruest_min"]))
               if zt else "")
            + zeile("Einzelteile", n_teile)
            + (zeile("Rüsten", f"{e['lose']} Lose") if e.get("lose", 1) > 1 else "")
            + "</table>"
            + (f"{e['serie_text']}<br>" if e.get("serie_text") else "")
            + f"<b>Status:</b> {self.status}")
        self.summe.setTextFormat(Qt.RichText)
        self._kopf_rechts_zeigen()
        self.balken.setzen(baugruppe.kostenaufteilung(e))
        if getattr(self, "balken_rechts", None) is not None:
            self.balken_rechts.setzen(baugruppe.kostenaufteilung(e))
        naht = ", ".join(f"{v} {_text(round(m, 2))} m" for v, m in sorted(e["naht_m"].items())) or "keine"
        zeilen = "".join(
            f"<tr><td>{x['art']}</td><td>{x['name']}</td><td>{x['knoten'] or DIREKT}</td><td align=right>"
            f"{_text(x['faktor'])}</td><td align=right>{_min(x['zeit_min'])}</td><td align=right>{_euro(x['kosten'])}"
            f"</td><td align=right>{_euro(x['einmal']) if x['einmal'] else ''}</td><td>"
            f"{'Fremdleistung' if x['fremd'] else ''}</td></tr>" for x in e["zeilen"])
        warn = "".join(f"<li>{t}</li>" for t in e["warnungen"] + [f"Reihenfolge: {x}" for x in e.get("reihenfolge") or ()])
        self.uebersicht.setText(
            (f"<p><b>Fertigungsvariante im Angebot:</b> {e['variante']}</p>" if e.get("variante") else "")
            + f"<p><b>Nahtlänge je Baugruppe:</b> {naht}</p>"
            f"<table cellspacing=0 cellpadding=3 border=1><tr><th>Art</th><th>Name</th><th>Unterbaugruppe</th>"
            f"<th>Stück je BG</th><th>Zeit je BG</th><th>Kosten je BG</th><th>einmalig</th><th></th></tr>{zeilen}"
            f"</table>" + (f"<p><b>Warnungen</b></p><ul>{warn}</ul>" if warn else ""))
        if getattr(self, "rahmen", None) is not None:
            self.rahmen.spaeter()

    def fokus(self, status):
        """Zur Zeile springen, die ein Status nennt (D4, Doppelklick auf den Status im Angebot): Reiter wählen und Zeile
        markieren. Ergebnis: (Reiter, Zeile) oder None, wenn der Status keine Zeile nennt."""
        t = str(status or "")
        reiter = {"struktur": 0, "naht": 1, "ag": 2}
        m = re.search(r"Pos\. (\S+?)(?::| hat)", t)
        if m:
            r = next((i for i, z in enumerate(self.teile) if str(z["_q"].get("pos") or "") == m.group(1)), None)
            return self._springen(reiter["struktur"], self.teile_tab, r)
        m = re.search(r"Nahtgruppe (\S+?)(?::| hat|$)", t)
        if m:
            r = next((i for i, n in enumerate(self.bg["naehte"]) if str(n.get("nr") or "") == m.group(1)), None)
            return self._springen(reiter["naht"], self.naht_tab, r)
        m = re.search(r"Stundensatz fehlt \((.+)\)", t) or re.search(r"(?:WARNUNG|FEHLER): (.+?): Unterbaugruppe fehlt", t) \
            or re.search(r"(?:WARNUNG|FEHLER): (.+?): Zeit bzw\. Preis fehlt", t)
        if m:
            r = next((i for i, a in enumerate(self.bg["arbeitsgaenge"])
                      if (a.get("name") or "Arbeitsgang") == m.group(1)), None)
            return self._springen(reiter["ag"], self.ag_tab, r)
        m = re.search(r"Unterbaugruppe '(.+?)'", t)
        if m:
            r = next((i for i, k in enumerate(self.bg["knoten"]) if (k.get("name") or k.get("id")) == m.group(1)), None)
            return self._springen(reiter["struktur"], self.knoten_tab, r)
        if "der Vorkalkulation offen" in t:
            r = next((i for i, n in enumerate(self.bg["naehte"]) if any(vorkalk.naht_status(n, f) == vorkalk.VORSCHLAG
                                                                        for f in vorkalk.NAHT_FELDER)), None)
            if r is not None:
                return self._springen(reiter["naht"], self.naht_tab, r)
            r = next((i for i, a in enumerate(self.bg["arbeitsgaenge"]) if vorkalk.ag_status(a) == vorkalk.VORSCHLAG),
                     None)
            return self._springen(reiter["ag"], self.ag_tab, r)
        if "Richtwert" in t:
            r = next((i for i, n in enumerate(self.bg["naehte"]) if self._naht_ergebnis(n).get("richtwert")), None)
            return self._springen(reiter["naht"], self.naht_tab, r)
        if "Vorrichtung" in t:
            r = next((i for i, a in enumerate(self.bg["arbeitsgaenge"]) if a.get("umlage") == baugruppe.UMLAGE_WIEDER
                      and a.get("einmal_eur")), None)
            return self._springen(reiter["ag"], self.ag_tab, r)
        if "keine Nahtgruppen" in t:
            return self._springen(reiter["naht"], self.naht_tab, None)
        if "Einzelteile" in t or "doppelt" in t:
            return self._springen(reiter["struktur"], self.teile_tab, None)
        r = min(self.naht_tab.warnzeilen, default=None)
        if r is not None:
            return self._springen(reiter["naht"], self.naht_tab, r)
        return None

    # -------------------------------------------------------------- Vorkalkulation (vorkalk.py)
    def _naht_herkunft(self, z, feld):
        st = vorkalk.naht_status(z, feld)
        return (st, ((z.get("vk") or {}).get(feld) or {}).get("text")) if st else None

    def _ag_herkunft(self, z, feld):
        if feld == "menge" and bg_mengen.bezug(z):
            _, grund = bg_mengen.menge(z, (self.mengen or {}).get(z.get("knoten") or ""))
            return bg_mengen.AUTO, grund
        st = vorkalk.ag_status(z)
        return (st, (z.get("vk") or {}).get("text")) if st else None

    def vorkalkulation(self):
        """Vorschläge rechnen (Knopf 'Vorkalkulation rechnen'): Heftpunkte und Nacharbeit der Nahtgruppen, Arbeitsgänge
        Rüsten, Positionieren, Wenden, Verputzen; Werte von Hand und bestätigte bleiben. Mit 'Vorkalkulation
        automatisch' vorher alle Nahtvorschläge aus dem STEP als Nahtgruppen (a-Maß nach Regel). Ergebnis:
        vorkalk-Ergebnis."""
        if self.nur_lesen:
            return None
        self._vk_timer.stop()
        self._vk_laeuft = True
        try:
            return self._vorkalkulation()
        finally:
            self._vk_laeuft = False

    def _vk_nach_eingabe(self):
        """Vorkalkulation automatisch nach einer Eingabe; solange in Nahtgruppen oder Arbeitsgängen getippt wird,
        warten (die Tabellen werden dabei neu aufgebaut)."""
        f = QApplication.focusWidget()
        if f is not None and any(t.isAncestorOf(f) for t in (self.naht_tab, self.ag_tab)):
            self._vk_timer.start()
            return
        self.vorkalkulation()

    def _vorkalkulation(self):
        n_neu = 0
        if self.vk_auto.isChecked() and self.bg.get("vorschlaege"):
            verfahren = next((v for _, v in self._verfahren_optionen() if v), None)
            n_neu = baugruppe.vorschlaege_anlegen(self.bg, self._regel_faktor(), verfahren)
            self._vorschlaege_zeigen()
        if self.vk_auto.isChecked():            # A3: ungeprüfte Nahtgruppen folgen geänderten Stammdaten
            for n in self.bg["naehte"]:
                if "stand" in n and vorkalk.naht_offen(n) and baugruppe.stand_veraltet(n, self.tabellen):
                    n.pop("stand")
        p = self._position()
        r = vorkalk.vorkalkulieren(p, self._positionen_neu(p), self.tabellen, self.einstellungen, self.k)
        neu = {n.get("id"): n for n in r["bg"]["naehte"]}
        for n in self.bg["naehte"]:
            x = neu.get(n.get("id"))
            if x is None:
                continue
            for feld in vorkalk.NAHT_FELDER + ("vk",):
                if x.get(feld) is None:
                    n.pop(feld, None)
                else:
                    n[feld] = x[feld]
        self.bg["arbeitsgaenge"][:] = r["bg"]["arbeitsgaenge"]       # gleiche Liste, die Tabelle zeigt sie
        for feld in ("wenden", "vk"):                                  # Wendevorgänge aus STEP (Vorschlag)
            if r["bg"].get(feld) is None:
                self.bg.pop(feld, None)
            else:
                self.bg[feld] = r["bg"][feld]
        if getattr(self, "wenden", None) is not None:
            self.wenden.blockSignals(True)
            self.wenden.setValue(int(self.bg.get("wenden") or 0))
            self.wenden.blockSignals(False)
            self._wenden_zeigen()
        self.vk_ergebnis = r
        self.naht_tab.aufbauen()
        self.ag_tab.aufbauen()
        self.aktualisieren()
        teile = [f"Vorkalkulation: {len(r['aenderungen'])} Änderung(en)"
                 + (f", {n_neu} Nahtgruppe(n) aus den STEP-Vorschlägen" if n_neu else "")
                 + (", Werte noch Richtwerte" if r["richtwert"] else "")]
        teile += r["hinweise"]
        self.vk_info.setText(" · ".join(teile))
        return r

    def vorschlaege_bestaetigen(self):
        """Alle offenen Vorschläge (gelb) bestätigen, auch die Positionierhilfe der Teile. Ergebnis: Anzahl."""
        if self.nur_lesen:
            return 0
        n = vorkalk.bestaetigen(self.bg)
        if getattr(self, "wenden", None) is not None:
            self._wenden_zeigen()
        for t in self.teile:
            v = self.hilfe_vk.get(t["_id"])
            if t.get("drin") and not t.get("hilfe") and v:
                t["hilfe"] = v[0]
                n += 1
        self.teile_tab.aufbauen()
        self.aktualisieren()
        self.vk_info.setText(f"{n} Vorschläge bestätigt.")
        return n

    def _springen(self, reiter, tab, r):
        self.reiter.setCurrentIndex(reiter)
        if r is not None:
            tab.zeigen(r)
        return reiter, r

    def _naht_ergebnis(self, n):
        x = next((x for x in (self.erg or {}).get("zeilen", ()) if x["art"] == "Naht" and x["id"] == n.get("id")), None)
        return x["werte"] if x else {}

    # -------------------------------------------------------------- Strukturbaum und 3D (D1)

    def _seite_baum(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        teil = QSplitter(Qt.Horizontal)
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(0, 0, 0, 0)
        self.baum = StrukturBaum(self.teil_verschieben)
        self.baum.itemSelectionChanged.connect(self._baum_klick)
        ll.addWidget(self.baum, 1)
        ll.addWidget(hilfe.Hinweis(
            "Klick auf eine Unterbaugruppe, ein Teil oder eine Nahtgruppe hebt die Teile in der 3D-Ansicht blau "
            "hervor. Ein Einzelteil auf eine andere (Unter-)Baugruppe ziehen ändert seine Zuordnung; die Stück je "
            "Baugruppe bleiben, wenn es aufgeht. Naht zeichnen: Punkte entlang der Naht am Modell anklicken, dann als "
            "Nahtgruppe übernehmen.", schluessel="baugruppe_baum"))
        self.baum_rechts = QWidget()
        self.baum_rechts_lay = QVBoxLayout(self.baum_rechts)
        self.baum_rechts_lay.setContentsMargins(0, 0, 0, 0)
        self.baum_info = QLabel()
        self.baum_info.setWordWrap(True)
        self.baum_rechts_lay.addWidget(self.baum_info)
        # Naht im 3D von Hand zeichnen (N2): Punkte am Modell anklicken, Länge und Teile ermittelt das Programm
        self.zeichnen_leiste = QWidget()
        zl = QHBoxLayout(self.zeichnen_leiste)
        zl.setContentsMargins(0, 0, 0, 0)
        self.zeichnen_knopf = QPushButton("Naht zeichnen")
        self.zeichnen_knopf.setCheckable(True)
        self.zeichnen_knopf.setToolTip("Punkte entlang der Naht am Modell anklicken (fängt die nächste Ecke); "
                                       "danach als Nahtgruppe übernehmen")
        self.zeichnen_knopf.toggled.connect(self.naht_zeichnen)
        self.zeichnen_art = QComboBox()
        self.zeichnen_art.addItems(NAHTARTEN)
        self.zeichnen_zurueck = QPushButton("Punkt zurück")
        self.zeichnen_zurueck.clicked.connect(lambda: self.ansicht3d and self.ansicht3d.ansicht.punkt_zurueck())
        self.zeichnen_ok = QPushButton("Als Nahtgruppe übernehmen")
        self.zeichnen_ok.clicked.connect(lambda: self.naht_aus_punkten())
        self.zeichnen_text = QLabel()
        for x in (self.zeichnen_knopf, self.zeichnen_art, self.zeichnen_zurueck, self.zeichnen_ok):
            zl.addWidget(x)
        zl.addWidget(self.zeichnen_text, 1)
        self.zeichnen_leiste.setVisible(False)
        self.baum_rechts_lay.addWidget(self.zeichnen_leiste)
        # Auswahl im 3D (Patrick 26.10.2026): angeklickte Rohre direkt zum Knickrahmen bzw. zur Steckverbindung
        self.auswahl_leiste = QWidget()
        al = QHBoxLayout(self.auswahl_leiste)
        al.setContentsMargins(0, 0, 0, 0)
        self.auswahl_text = QLabel()
        self.auswahl_text.setObjectName("nebentext")
        self.auswahl_knick = QPushButton("Knickrahmen erstellen …")
        self.auswahl_knick.setToolTip("Die im 3D gewählten Rohre (Strg+Klick), die mit Gehrung aneinanderstoßen, werden "
                                      "ein Knickrahmen")
        self.auswahl_knick.clicked.connect(lambda: self.knick_erstellen())
        self.auswahl_steck = QPushButton("Steckverbindung hinzufügen")
        self.auswahl_steck.setToolTip("Zwischen den zwei im 3D gewählten Rohren: das erste ist die Aufnahme (Schlitze), "
                                      "das zweite der Stecker (Nasen)")
        self.auswahl_steck.clicked.connect(lambda: self.steck_aus_3d())
        al.addWidget(self.auswahl_text, 1)
        for b in (self.auswahl_knick, self.auswahl_steck):
            al.addWidget(b)
        self.auswahl_leiste.setVisible(False)
        self.baum_rechts_lay.addWidget(self.auswahl_leiste)
        teil.addWidget(links)
        teil.addWidget(self.baum_rechts)
        teil.setSizes([540, 760])
        lay.addWidget(teil, 1)
        self.baum_links = links
        return w

    # -------------------------------------------------------------- Rahmen wie alle Editoren (N1, 07.11.2026)
    def _rahmen_bauen(self, fuss, ziele):
        """Menüband oben, Strukturbaum links, 3D und Reiter in der Mitte, Ergebnis rechts, Kacheln und Prüfmeldungen
        unten (gruppen_rahmen). Knöpfe der Fußleiste ziehen ins Band."""
        from .gruppen_rahmen import GruppenRahmen
        self.balken_rechts = Kostenbalken("")           # L3: Kostenanteile immer sichtbar, nicht nur im Reiter
        # Plan Schweißbaugruppe Teil 2 (13.11.2026), L5/L7: oben fest Preis, Zeit, Preis von Hand und Kostenbalken;
        # Zeit, Kosten und Einzelwerte darunter als zuklappbare Abschnitte (Zustand wird gemerkt)
        from .klappe import Klappe
        self.kopf_rechts = QLabel()
        self.kopf_rechts.setObjectName("bg_kopf_rechts")
        self.kopf_rechts.setTextFormat(Qt.RichText)
        self.preis_zeile = self.kosten_feld.preis_zeile()
        geister.sichtbar(self.preis_zeile, not self.kosten_feld.felder["preis"][1].isHidden())
        self.zeit_feld.titel.hide()
        self.kosten_feld.titel.hide()
        vg = self.bg.get("vorgabe") if isinstance(self.bg.get("vorgabe"), dict) else None
        self.klappen = {
            "zeit": Klappe("Kalkulation: Zeit", self.zeit_feld, "bg_zeit", self.db, offen=bool(vg)),
            "kosten": Klappe("Kalkulation: Kosten je Baugruppe", self.kosten_feld, "bg_kosten", self.db),
            "werte": Klappe("Einzelwerte", self.summe, "bg_werte", self.db)}
        r = GruppenRahmen(self, self.reiter, self.baum_links, self.reiter,
                          [self.kopf_rechts, self.preis_zeile, self.balken_rechts, self.klappen["zeit"],
                           self.klappen["kosten"], self.klappen["werte"], self.vk_info, self.fehler, self.baum_info,
                           self.zeichnen_leiste, self.auswahl_leiste], nachher=self._baum_nachziehen,
                          kacheln=self._rahmen_kacheln, meldungen=self._rahmen_meldungen,
                          springen=lambda t: self.fokus(t))
        r.fuss_leeren(fuss, ziele)
        r.einsetzen("Konstruktion", "Naht zeichnen", self.zeichnen_knopf, self.zeichnen_zurueck, self.zeichnen_ok,
                    self.zeichnen_art)
        r.einsetzen("Konstruktion", "Auswahl im 3D", self.auswahl_knick, self.auswahl_steck)
        # Editor 2.0 (19.11.2026): Schnellzugriffe auf die Zeit von Hand
        self.zeit_knopf = QPushButton("Gesamtzeit überschreiben")
        self.zeit_knopf.setObjectName("bg_zeit_ueberschreiben")
        self.zeit_knopf.setToolTip("Die ganze Bearbeitungszeit der Baugruppe mit einem Wert von Hand festlegen "
                                   "(öffnet „Kalkulation: Zeit“ und springt ins Feld Gesamtzeit je Baugruppe)")
        self.zeit_knopf.clicked.connect(self.zeit_gesamt_fokus)
        self.zeit_knopf.setEnabled(not self.nur_lesen)
        self.zeit_vorschlag_knopf = QPushButton("Lernvorschlag übernehmen")
        self.zeit_vorschlag_knopf.setObjectName("bg_zeit_vorschlag")
        self.zeit_vorschlag_knopf.setToolTip("Zeitvorschlag aus vergleichbaren Baugruppen als Gesamtzeit von Hand "
                                             "übernehmen (nur wenn es einen Vorschlag gibt)")
        self.zeit_vorschlag_knopf.clicked.connect(self.zeit_vorschlag_nehmen)
        self.zeit_vorschlag_knopf.setEnabled(False)
        self.zeit_auswertung_knopf = QPushButton("Auswertung Zeiten …")
        self.zeit_auswertung_knopf.setObjectName("bg_zeit_auswertung")
        self.zeit_auswertung_knopf.clicked.connect(self.zeit_auswertung_zeigen)
        self.zeit_auswertung_knopf.setEnabled(self.db is not None)
        self.stueckliste_knopf = QPushButton("Stückliste …")
        self.stueckliste_knopf.setObjectName("bg_stueckliste")
        self.stueckliste_knopf.setToolTip("Alle Einzelteile der Baugruppe mit Art, Unterbaugruppe und Stückzahlen; "
                                          "kopieren oder als CSV speichern")
        self.stueckliste_knopf.clicked.connect(self.stueckliste_zeigen)
        r.einsetzen("Ausgabe", "Ausgabe", self.stueckliste_knopf)
        r.einsetzen("Konstruktion", "Zeit von Hand", self.zeit_knopf, self.zeit_vorschlag_knopf,
                    self.zeit_auswertung_knopf)
        self._band_3d_knoepfe()
        r.auffrischen()

    def _band_3d_knoepfe(self):
        """Werkzeuge, die die 3D-Ansicht brauchen, erst mit 3D-Daten (und nicht im Lesemodus) bedienbar."""
        an = self.ansicht3d is not None and not self.nur_lesen
        for k in (self.zeichnen_knopf, self.zeichnen_art):
            k.setEnabled(an)
        if not an:
            for k in (self.zeichnen_zurueck, self.zeichnen_ok, self.auswahl_knick, self.auswahl_steck):
                k.setEnabled(False)

    def _rahmen_kacheln(self):
        from . import bg_schwerpunkt
        e = self.erg or {}
        if not e:
            return []
        n_teile = sum(1 for t in self.teile if t.get("drin"))
        return [("Je Baugruppe", _euro((e.get("eigen") or 0) + (e.get("fremd") or 0)),
                 "Schweißen, Arbeitsgänge und Fremdleistungen je Baugruppe (ohne Einzelteile)"),
                ("Zeit je Baugruppe" + (" (von Hand)" if (e.get("zeiten") or {}).get("hand") else ""),
                 _min(e.get("zeit_min") or 0), "Alle Arbeitsgänge je Baugruppe inkl. Rüstanteil; Zeit von Hand im "
                 "Feld Kalkulation: Zeit"),
                ("davon Schweißen", _min(e.get("schweiss_min") or 0), "Schweißzeit je Baugruppe"),
                ("Einzelteile", str(n_teile), "Positionen in der Baugruppe"),
                *([("Sicherheit", self.sicherheit["kurz"], self.sicherheit["text"])]
                  if getattr(self, "sicherheit", None) else []),
                *([("Zeitvorschlag", _min(self._zeit_vorschlag["min"]),
                    f"Aus {self._zeit_vorschlag['n']} vergleichbaren Baugruppen (Kalkulation: Zeit). Wird nur mit "
                    "dem Knopf übernommen.")] if getattr(self, "_zeit_vorschlag", None) else []),
                ("Vorschläge offen", str(vorkalk.offen(self.bg)),
                 "Gelbe Vorschläge der Vorkalkulation, die noch nicht bestätigt sind (Prüfmeldungen: Klick springt "
                 "zur ersten Zeile; „Vorschläge bestätigen“ übernimmt alle)"),
                ("Gewicht (Näherung)", *bg_schwerpunkt.text(getattr(self, "_masse", None)))]

    def _rahmen_meldungen(self):
        out = []
        for t in [self.fehler.text() and ("" if self.fehler.text().upper().startswith(("FEHLER", "WARNUNG"))
                                          else "FEHLER: ") + self.fehler.text(),
                  self.status if str(self.status or "").startswith(("FEHLER", "WARNUNG", "HINWEIS")) else "",
                  *("WARNUNG: " + w for w in (self.erg or {}).get("warnungen") or ())]:
            if t and t not in out:
                out.append(t)
        # Plan Schweißbaugruppe 10.11.2026, L4: offene Vorschläge und Hinweise der Vorkalkulation in derselben Leiste
        n = vorkalk.offen(self.bg)
        if n and not any("der Vorkalkulation offen" in t for t in out):
            out.append(f"HINWEIS: {n} Vorschl{'ag' if n == 1 else 'äge'} der Vorkalkulation offen (prüfen und "
                       "bestätigen)")
        vv = getattr(self, "vorrichtung_info", None)
        if vv and vv["lohnt"]:          # Teil 2, G7
            out.append("HINWEIS: " + vv["text"])
        tr = getattr(self, "vorrichtung_frueher", None)     # ASM-006: Vorrichtung schon gebaut (Wiederholauftrag)
        if tr:
            from . import vorrichtung
            if vorrichtung.wieder_offen(self.bg, tr):
                out.append("HINWEIS: " + vorrichtung.hinweis_wieder(tr))
        from . import bg_vorgabe as _bv        # Editor 2.0: Baugruppe seit der Zeit von Hand geändert
        gruende = _bv.pruefen(self.bg, (self.erg or {}).get("zeiten"), getattr(self, "_zeit_merkmale", None))
        if gruende:
            out.append("HINWEIS: Zeit von Hand prüfen, die Baugruppe hat sich seit der Vorgabe geändert ("
                       + "; ".join(gruende) + "). Die Zeit bleibt bestehen.")
        for h in (getattr(self, "vk_ergebnis", None) or {}).get("hinweise") or ():
            t = f"HINWEIS: Vorkalkulation: {h}"
            if t not in out:
                out.append(t)
        return out

    def _baum_nachziehen(self):
        """Nach Eingaben: Strukturbaum neu, wenn sich Teile, Unterbaugruppen oder Nahtgruppen geändert haben."""
        stand = (tuple((t["_id"], bool(t.get("drin")), t.get("knoten") or "", t.get("je")) for t in self.teile),
                 tuple((k.get("id"), k.get("parent"), k.get("name"), k.get("menge")) for k in self.bg["knoten"]),
                 tuple((n.get("id"), n.get("nr"), n.get("knoten"), n.get("laenge"), n.get("anzahl"))
                       for n in self.bg["naehte"]), self.bezeichnung.text())
        if stand != getattr(self, "_baum_stand", None):
            self._baum_stand = stand
            self.baum_aufbauen()

    def _teil_knoten(self, kid):
        """Knoten-IDs kid und aller Unterbaugruppen darunter ('' = ganze Baugruppe)."""
        ids, neu = {kid}, True
        while neu:
            neu = {k["id"] for k in self.bg["knoten"] if (k.get("parent") or "") in ids} - ids
            ids |= neu
        return ids

    def _teil_titel(self, q):
        return " ".join(str(x) for x in (f"Pos. {q.get('pos') or ''}", q.get("artikel") or q.get("bezeichnung") or "")
                        if x).strip()

    @tempo.gemessen("BG: Strukturbaum aufbauen")
    def baum_aufbauen(self):
        """Baum neu: Baugruppe, Unterbaugruppen mit Menge, darin die Einzelteile (Stück je Unterbaugruppe und je
        Baugruppe) und Nahtgruppen; die gewählte Zeile bleibt gewählt."""
        alt = self.baum.currentItem().data(0, Qt.UserRole) if self.baum.currentItem() else ("bg", "")
        self.baum.blockSignals(True)
        self.baum.clear()
        self.baum_items = {}

        def item(eltern, daten, texte, ziehen=False):
            it = QTreeWidgetItem(eltern, [str(t) for t in texte])
            it.setData(0, Qt.UserRole, daten)
            for c in (1, 2):
                it.setTextAlignment(c, int(Qt.AlignRight | Qt.AlignVCenter))
            flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable | (Qt.ItemIsDragEnabled if ziehen else Qt.ItemIsDropEnabled)
            it.setFlags(flags)
            self.baum_items[daten] = it
            return it

        def fuellen(eltern, kid):
            for t in self.teile:
                if t.get("drin") and (t.get("knoten") or "") == kid:
                    f = baugruppe.faktor(self.bg, kid)
                    je = t.get("je") or 1
                    it = item(eltern, ("teil", t["_id"]), (self._teil_titel(t["_q"]), _text(je),
                                                           _text(je * f) if f is not None else "?"), True)
                    it.setToolTip(0, bg_stueckliste.teil_art(t["_q"]) + ": " + self._teil_text(t, 0)
                                  + ("" if t["_id"] in self.netze else " (ohne 3D-Daten)"))
            for n in self.bg["naehte"]:
                if (n.get("knoten") or "") == kid:
                    text = f"Nahtgruppe {n.get('nr') or ''}: {n.get('nahtart') or ''} {_text(n.get('laenge'))} mm"
                    it = item(eltern, ("naht", n.get("id")), (text.strip(), _text(n.get("anzahl") or 1), ""))
                    it.setForeground(0, QBrush(stil.farbe(GRAU)))
            for nr, a in enumerate(self.bg["arbeitsgaenge"]):   # Editor 2.0: Bearbeitungsschritte in der Struktur
                if (a.get("knoten") or "") == kid:
                    it = item(eltern, ("ag", nr), ("Arbeitsgang: " + str(a.get("name") or ""), "", ""))
                    it.setForeground(0, QBrush(stil.farbe(GRAU)))
                    it.setToolTip(0, "Bearbeitungsschritt (Reiter Arbeitsgänge und Vorrichtungen), Bereich "
                                  + bg_vorgabe.bereich(a))
            for k in self.bg["knoten"]:
                if (k.get("parent") or "") == kid:
                    f = baugruppe.faktor(self.bg, k["id"])
                    it = item(eltern, ("knoten", k["id"]), (k.get("name") or "Unterbaugruppe", _text(k.get("menge") or 1),
                                                            _text(f) if f is not None else "?"))
                    fuellen(it, k["id"])

        wurzel = item(self.baum, ("bg", ""), (self.bezeichnung.text().strip() or "Baugruppe", "",
                                              _text(1)))
        fuellen(wurzel, "")
        self.baum.expandAll()
        self.baum.setCurrentItem(self.baum_items.get(alt) or wurzel)
        self.baum.blockSignals(False)
        if self.ansicht3d is None and self.netze and any(t["_id"] in self.netze for t in self.teile):
            from .baugruppe_ansicht import BaugruppenAnsicht
            self.ansicht3d = BaugruppenAnsicht(geaendert=self.baum_gewaehlt, vor_messen=self._vor_messen)
            self.laengsnaht_knopf_anlegen(self.nur_lesen)
            self.montage_knopf_anlegen()
            self.kontur_knopf_anlegen(self.nur_lesen)   # S8: Konturen am Teil im 3D bearbeiten (verbund_kontur)
            self.verlauf_anlegen(self.nur_lesen)        # Rückgängig der 3D-Schritte (Plan 3D-Viewer V4)
            self.ansicht3d.ansicht.angeklickt.connect(self._3d_geklickt)
            self.auswahl_signale()
            from .auswahl3d import TeileKopplung       # Auswahl im 3D <-> Liste (CAD-Entwicklungsplan Paket 3)
            self.kopplung_3d = TeileKopplung(
                self.ansicht3d.ansicht, lambda: getattr(self, "_koerper_lage", []),
                lambda pid: next((t["_q"] for t in self.teile if t["_id"] == pid), None),
                self.auswahl, self.auswahl_setzen, gruppe=self._explosion_gruppe)
            from .explosion_dialog import ablage_einhaengen     # Explosionsansichten mit der Baugruppe (20.11.)
            ablage_einhaengen(self.ansicht3d.ansicht, lambda: self.bg, self.parent())
            if getattr(self, "rahmen", None) is not None:
                self.rahmen.ansicht_einhaengen(self.ansicht3d)
            else:
                self.baum_rechts_lay.insertWidget(0, self.ansicht3d, 1)
            self.ansicht3d.ansicht.gemessen.connect(lambda _: self._zeichnen_stand())
            self.zeichnen_leiste.setVisible(not self.nur_lesen)
            self.auswahl_leiste.setVisible(not self.nur_lesen)
            self._zeichnen_stand()
            if getattr(self, "rahmen", None) is not None:
                self._band_3d_knoepfe()
        self.baum_gewaehlt()

    def _explosion_gruppe(self, pid):
        """Oberste Unterbaugruppe des Teils (Explosion nach Ebenen: Unterbaugruppen gehen als Ganzes auseinander,
        tiefere Ebenen mit), None = direkt in der Baugruppe."""
        t = next((x for x in self.teile if x["_id"] == pid), None)
        kn = (t or {}).get("knoten") or ""
        eltern = {k.get("id"): k.get("parent") or "" for k in self.bg.get("knoten") or ()}
        seen = set()
        while kn and eltern.get(kn) and kn not in seen:
            seen.add(kn)
            kn = eltern[kn]
        return kn or None

    def _gewaehlte_teile(self, daten):
        """(Positions-IDs zum Hervorheben, Text) für eine Zeile des Baums."""
        art, wert = daten
        drin = [t for t in self.teile if t.get("drin")]
        if art == "teil":
            q = next((t["_q"] for t in drin if t["_id"] == wert), {})
            return {wert}, f"blau: {self._teil_titel(q)}"
        if art == "knoten":
            ids = self._teil_knoten(wert)
            name = next((k.get("name") for k in self.bg["knoten"] if k["id"] == wert), "")
            return {t["_id"] for t in drin if (t.get("knoten") or "") in ids}, f"blau: Teile von {name}"
        if art == "naht":
            n = next((x for x in self.bg["naehte"] if x.get("id") == wert), {})
            koerper = set(n.get("koerper") or ())
            mit = {t["_id"] for t in drin if koerper & set(self._netz(t["_id"]).get("koerper") or ())}
            if mit:
                return mit, f"blau: Teile der Nahtgruppe {n.get('nr') or ''} (aus den Nahtkandidaten)"
            ids = self._teil_knoten(n.get("knoten") or "")
            return ({t["_id"] for t in drin if (t.get("knoten") or "") in ids},
                    f"blau: Teile der Unterbaugruppe der Nahtgruppe {n.get('nr') or ''}")
        return set(), "gleiche Teile in gleicher Farbe"

    def _baum_klick(self):
        """Zeile im Baum gewählt: ein Teil wird auch die Auswahl im 3D und im Reiter Struktur und Teile."""
        it = self.baum.currentItem()
        art, kid = it.data(0, Qt.UserRole) if it else ("bg", "")
        self.wahl_3d = [kid] if art == "teil" else []
        if self.wahl_3d:
            teile_markieren(self.teile_tab, self.teile, self.wahl_3d)
        self.baum_gewaehlt()

    def baum_gewaehlt(self):
        it = self.baum.currentItem()
        art, kid = it.data(0, Qt.UserRole) if it else ("bg", "")
        hervor, text = self._gewaehlte_teile((art, kid))
        if self.wahl_3d:
            hervor = set(self.wahl_3d)
            titel = {t["_id"]: self._teil_titel(t["_q"]) for t in self.teile}
            text = "blau: " + ", ".join(titel.get(p, "") for p in self.wahl_3d)
        self._auswahl_stand()
        self.baum_hervor = hervor
        self.zeige_3d(hervor, text, naht=kid if art == "naht" else None)

    def naht_linien(self, naht=None):
        """Schweißnähte für die 3D-Ansicht: {Art: [Linienzüge]} mit SN = Nahtgruppen, SV = noch offene Nahtvorschläge
        aus dem STEP-Import, SH = Nahtgruppe naht (gewählt), SX = laut STEP nicht erreichbar (orange). Nur Nähte mit Nahtverlauf (STEP-JSON 1.16)."""
        linien = {}
        for art, zuege, _, _ in self._naehte_3d(naht):
            linien.setdefault(art, []).extend(zuege)
        return linien

    def _naehte_3d(self, naht=None, koerper_netz=None, nur_koerper=None):
        """Nähte für die Raupen (B3): [(Art, Linienzüge, Nahtart, Größe)]; Größe = a-Maß bzw. Dicke (ohne: nur
        für das Bild eine Vorgabe). Nahtgruppen ohne Verlauf bekommen ihn aus dem Stoß (koerper_netz, 3a).
        nur_koerper: nur Nähte zwischen diesen Körpern (Nur Gewähltes) und die gewählte."""
        from .baugruppe_ansicht import verlauf_aus_stoss
        out, self._abgeleitet = [], 0
        for n in self.bg.get("naehte") or []:
            zuege = n.get("linien")
            if not zuege and koerper_netz:
                zuege = verlauf_aus_stoss(n, self.bg.get("stoesse"), koerper_netz)
                self._abgeleitet += 1 if zuege else 0
            if nur_koerper is not None and n.get("id") != naht and \
                    not {str(k) for k in n.get("koerper") or ()} <= nur_koerper:
                continue
            if zuege:
                groesse = n.get("mass") if isinstance(n.get("mass"), (int, float)) and n["mass"] > 0 else \
                    (0.7 * n["dicke"] if n.get("nahtart") == "Kehlnaht" else n["dicke"]) \
                    if isinstance(n.get("dicke"), (int, float)) and n["dicke"] > 0 else None
                art = "SH" if n.get("id") == naht else \
                    "SX" if n.get("zugang_step") == baugruppe.NICHT_ERREICHBAR else "SN"
                out.append((art, zuege, n.get("nahtart"), groesse))
        for v in self.bg.get("vorschlaege") or []:
            koerper = {str(k) for paar in v.get("teile") or () if isinstance(paar, (list, tuple)) for k in paar}
            if nur_koerper is not None and not koerper <= nur_koerper:
                continue
            if v.get("linien"):
                d = v.get("dicke") if isinstance(v.get("dicke"), (int, float)) and v["dicke"] > 0 else None
                out.append(("SX" if v.get("zugang") == baugruppe.NICHT_ERREICHBAR else "SV", v["linien"],
                            v.get("nahtart"),
                            (0.7 * d if v.get("nahtart") == "Kehlnaht" else d) if d else None))
        return out

    @tempo.gemessen("BG: 3D zeigen")
    def zeige_3d(self, hervor=(), text="", naht=None):
        """Baugruppe in Einbaulage: je Einzelteil alle gleichen Körper der STEP-Datei, hervor (Positions-IDs) blau,
        dazu die Schweißnähte als Raupe (naht = ID der gewählten Nahtgruppe, rot). Rohre aus den Eingaben mit
        Schlitzen und Nasen (B2), sonst das STEP-Netz. Ergebnis: Anzahl gezeigter Körper."""
        nur = bool(hervor) and getattr(self.ansicht3d, "nur_gewaehlt", False)
        with tempo.abschnitt("BG: Rohre aus den Eingaben"):     # Abschnitte: Supportpaket 02.12.2026
            rohre = self._rohr_modelle() if self.ansicht3d is not None else {}
        netze, besitzer, farbe, koerper, koerper_netz, lagen = [], [], [], [], {}, []
        montage = self.montage_berechnen() if self.ansicht3d is not None else None
        aktuell = set()
        for n, t in enumerate(x for x in self.teile if x.get("drin")):
            netz = self._netz(t["_id"])
            nummern = netz.get("koerper") or []
            modell = rohre.get(t["_id"])
            for j, lage in enumerate(netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else [])):
                kn = nummern[j] if j < len(nummern) else None
                akt = False
                if montage:
                    lage, akt = self.montage_lage(kn, lage)
                    if lage is None:
                        continue
                if kn is not None:
                    koerper_netz[str(kn)] = (modell or netz, lage)
                if nur and t["_id"] not in hervor:
                    continue
                if akt:             # erst nach dem Filter „Nur Gewähltes“: Index des gezeigten Netzes
                    aktuell.add(len(netze))
                netze.append(dict(modell or netz, lage=lage))
                besitzer.append(t["_id"])
                farbe.append(n)
                koerper.append(kn)
                lagen.append((t["_id"], lage, modell or netz))
        n_teile = sum(1 for t in self.teile if t.get("drin"))
        ohne = n_teile - len(set(besitzer)) if not nur else 0
        if self.ansicht3d is None:
            self.baum_info.setText("Keine 3D-Daten: die Teile kommen nicht aus dem STEP-Import (oder aus einer älteren "
                                   "Messung ohne Einbaulage)." if n_teile else "Noch keine Einzelteile zugeordnet.")
            self.baum_info.setVisible(not n_teile)      # L3: derselbe Satz steht schon über den Eingaben
            return 0
        from .ansicht3d import baugruppe as zusammen
        from .baugruppe_ansicht import flaechen_merken, naehte_einsetzen, teil_kennung
        bereiche = []
        kosten = None
        if getattr(self.ansicht3d, "kosten", False):        # CAD-005: Teile nach ihrem €-Anteil (Selbstkosten)
            from .kostenfarben import stufen
            tk = getattr(self, "_teil_kosten", None) or {}
            st = stufen({nr: tk[b] for nr, b in enumerate(besitzer) if b in tk})
            kosten = {nr: s for nr, (s, _) in st.items()}
            text = (text + ", " if text else "") + ("Kostenfarben nach Selbstkosten je Teil" if kosten else
                                                     "Kostenfarben: keine Kalkulation (Fenster ohne Angebot)")
        with tempo.abschnitt("BG: Netz zusammensetzen"):
            netz, _ = zusammen(netze, {i for i, b in enumerate(besitzer) if b in hervor and not nur} | aktuell, farbe,
                               bereiche=bereiche, kosten=kosten)
        self._koerper_lage = lagen
        if not nur:                 # ASM-008: Gewicht und Schwerpunkt aller Körper (Paket C)
            from . import bg_schwerpunkt
            try:
                with tempo.abschnitt("BG: Gewicht und Schwerpunkt"):
                    self._masse = bg_schwerpunkt.rechnen(lagen, self.positionen, self.k)
            except Exception:       # noqa: BLE001 – nur Anzeige
                self._masse = None
        if netz:                    # Klick auf eine Fläche findet ihr Teil (Längsnaht wählen)
            teil_kennung(netz, bereiche, [f"teil:{i}" for i in range(len(netze))])
            nl = self.laengsnaht_linien(lagen)
            if nl:
                netz["l"]["NL"] = nl
        self._koerper_3d = [(besitzer[nr], koerper[nr], netz["p"], von, bis, dreiecke)
                            for nr, von, bis, dreiecke in bereiche] if netz else []
        info = f"{len(netze)} Körper in Einbaulage, {text}."
        if not nur and getattr(self, "_masse", None):         # ASM-008 (Paket C)
            from .bg_schwerpunkt import zeile
            info += zeile(self._masse)
        if rohre:
            info += " Rohre aus den Eingaben (mit Schlitzen und Nasen der Steckverbindungen)."
        if netz and getattr(self.ansicht3d, "naehte", True):
            naehte = self._naehte_3d(naht, koerper_netz, {str(k) for k in koerper} if nur else None)
            schluessel = json.dumps([[b, k] for b, k in zip(besitzer, koerper)] + [sorted(
                (pid, (self._rohr_cache.get(pid) or ("",))[0]) for pid in rohre)], default=str)
            # Flächen (Raster aller Dreiecke, Sekunden bei großen Baugruppen) nur, wenn eine Naht einen Verlauf hat
            # (Supportpaket 02.12.2026); dieselben Flächen wie vorher, Raupen also gleich
            def flaechen():
                if getattr(self, "_flaechen", (None,))[0] != schluessel:
                    with tempo.abschnitt("BG: Flächen an den Nähten"):
                        self._flaechen = (schluessel, flaechen_merken(netz, schluessel))
                return self._flaechen[1]
            with tempo.abschnitt("BG: Nähte einsetzen"):
                raupen = naehte_einsetzen(netz, naehte, flaechen)
            ohne_verlauf = sum(1 for n in self.bg.get("naehte") or [] if not n.get("linien")) - self._abgeleitet
            if naehte:
                info += (" Schweißnähte als Raupe schwarz, Vorschläge magenta, gewählte Naht rot" +
                         (f" ({self._abgeleitet} Verlauf aus dem Stoß abgeleitet)" if self._abgeleitet else "") + "."
                         if raupen else " Schweißnähte schwarz, Vorschläge magenta, gewählte Naht rot.")
            if ohne_verlauf > 0:
                info += (f" {ohne_verlauf} Nahtgruppe{'n' if ohne_verlauf != 1 else ''} ohne Nahtverlauf (im Reiter "
                         "Nahtgruppen angelegt oder älterer STEP-Import: neu importieren oder im 3D zeichnen).")
        if ohne:
            info += f" {ohne} Teil{'e' if ohne != 1 else ''} ohne 3D-Daten fehlen."
        if netz:
            info += self.kb_einsetzen(netz, bereiche, lagen)       # S8: bearbeitetes Teil, Konflikte rot
        weniger = self.weniger_im_3d(besitzer) if not nur else []
        if weniger:
            info += (" Nicht alle Stück im 3D (die STEP-Datei enthält weniger Körper, z. B. Menge von Hand erhöht oder "
                     "Unterbaugruppe aus eigener Datei): " + "; ".join(weniger) + ".")
        with tempo.abschnitt("BG: 3D-Ansicht setzen"):
            self.ansicht3d.setzen(netz, self.bezeichnung.text().strip() or "Baugruppe", info)
        if getattr(self, "kopplung_3d", None) is not None:
            self.kopplung_3d.nach_zeigen()
        self.baum_info.setText("")
        self.baum_info.setVisible(True)
        return len(netze)

    def weniger_im_3d(self, besitzer):
        """Teile, die öfter in der Baugruppe stecken, als die 3D-Ansicht Körper hat: ['Pos. 10 …: 1 von 4 Stück']."""
        out = []
        for t in self.teile:
            if not t.get("drin") or t["_id"] not in besitzer:
                continue
            soll = (t.get("je") or 1) * (baugruppe.faktor(self.bg, t.get("knoten") or "") or 1)
            ist = besitzer.count(t["_id"])
            if ist < soll:
                out.append(f"{self._teil_titel(t['_q'])}: {ist} von {soll} Stück")
        return out

    # -------------------------------------------------------------- Naht im 3D zeichnen (N2)
    def _vor_messen(self):
        self.naht_zeichnen(False)
        self.laengsnaht_aus()

    def _3d_geklickt(self, treffer, strg=None):
        """Klick auf eine Fläche im 3D: mit „Längsnaht wählen“ die Längsnaht dieses Rohrs setzen, sonst das Teil
        wählen (Strg: dazu bzw. weg; Baum und Reiter Struktur und Teile gehen mit). Ergebnis: Nahtwinkel bzw.
        Positions-ID."""
        kennung = str((treffer or {}).get("id") or "")
        lagen = getattr(self, "_koerper_lage", [])
        if not kennung.startswith("teil:"):
            return None
        nr = int(kennung[5:])
        if nr >= len(lagen):
            return None
        pid, lage, modell = lagen[nr]
        if self.laengsnaht_knopf.isChecked():
            return None if self.nur_lesen else self.laengsnaht_setzen(pid, treffer["punkt"], lage, modell)
        if self.kb_klick(pid, lage, treffer):      # S8: Konturen bearbeiten
            return pid
        if strg is None:
            strg = bool(QApplication.keyboardModifiers() & Qt.ControlModifier)
        wahl = list(self.wahl_3d) if strg else []
        wahl = [x for x in wahl if x != pid] if pid in wahl else wahl + [pid]
        self.teile_waehlen(wahl)
        return pid

    def auswahl(self):
        return list(self.wahl_3d)

    def zeigen_neu(self):
        self.baum_gewaehlt()

    def teil_waehlen_3d(self, pid):
        self.teile_waehlen([pid])

    def auswahl_setzen(self, ids):
        self.teile_waehlen(ids)

    def teile_waehlen(self, ids):
        """Teile ids (Positions-IDs, Reihenfolge = Klickfolge) wählen: blau im 3D, im Baum (ein Teil) und markiert im
        Reiter Struktur und Teile (für Knickrahmen und Steckverbindung)."""
        self.wahl_3d = list(ids)
        teile_markieren(self.teile_tab, self.teile, self.wahl_3d)
        self.baum.blockSignals(True)
        it = self.baum_items.get(("teil", self.wahl_3d[-1])) if self.wahl_3d else None
        self.baum.setCurrentItem(it or self.baum.topLevelItem(0))
        self.baum.blockSignals(False)
        self.baum_gewaehlt()

    def _auswahl_stand(self):
        n = len(self.wahl_3d)
        self.auswahl_text.setText(f"{n} Teil{'e' if n != 1 else ''} gewählt" if n else
                                  "Klick auf ein Teil wählt es, Strg+Klick nimmt Teile dazu")
        self.auswahl_knick.setEnabled(n >= 1 and not self.nur_lesen)
        self.auswahl_steck.setEnabled(n == 2 and not self.nur_lesen)

    def steck_aus_3d(self):
        """Steckverbindung zwischen den zwei im 3D gewählten Teilen (erstes = Aufnahme). Ergebnis: Kennung oder None."""
        if len(self.wahl_3d) != 2:
            einblendung.melden(self, "Im 3D genau zwei Rohre wählen (Strg+Klick).")
            return None
        kennung = self.steck_neu(*self.wahl_3d)
        if kennung:
            einblendung.melden(self, "Steckverbindung angelegt (Werte im Reiter Steckverbindungen).")
        return kennung

    def naht_zeichnen(self, an):
        """Zeichenmodus der 3D-Ansicht an/aus: Klicks setzen Punkte eines Linienzugs (fängt die nächste Ecke)."""
        if an:
            self.laengsnaht_aus()
        if self.ansicht3d is not None:
            if an and hasattr(self.ansicht3d, "messen_aus"):
                self.ansicht3d.messen_aus()             # Messen der Leiste aus, die Klicks gehören der Naht
            self.ansicht3d.ansicht.messen_setzen(bool(an), punkte=0)
        if self.zeichnen_knopf.isChecked() != bool(an):
            self.zeichnen_knopf.setChecked(bool(an))
        self._zeichnen_stand()

    def _zeichnen_stand(self):
        a = self.ansicht3d.ansicht if self.ansicht3d is not None else None
        n = len(a.messpunkte) if a is not None and a.messen else 0
        self.zeichnen_zurueck.setEnabled(n > 0)
        self.zeichnen_ok.setEnabled(n > 1)
        self.zeichnen_text.setText(f"{n} Punkt{'e' if n != 1 else ''}, {zahl_als_text(round(a.abstand(), 1))} mm"
                                   if n > 1 else f"{n} Punkt" if n else "")

    @tempo.gemessen("BG: Teile an der Naht suchen")
    def teile_an(self, punkte, toleranz=NAHT_TOLERANZ, mit_abstand=False):
        """Körper, die alle Punkte berühren (Abstand zur Oberfläche ≤ toleranz mm): [(Positions-ID, Körpernummer)],
        nächste zuerst; mit_abstand: [(Positions-ID, Körpernummer, größter Abstand)]."""
        treffer = []
        for pid, kn, p, von, bis, dreiecke in getattr(self, "_koerper_3d", []):
            box = [(min(p[3 * von + k:3 * bis:3]) - toleranz, max(p[3 * von + k:3 * bis:3]) + toleranz)
                   for k in range(3)]
            if any(not all(box[k][0] <= q[k] <= box[k][1] for k in range(3)) for q in punkte):
                continue
            abstand = max(_abstand_flaeche(q, p, dreiecke) for q in punkte)
            if abstand <= toleranz:
                treffer.append((abstand, pid, kn))
        return [(pid, kn, a) if mit_abstand else (pid, kn) for a, pid, kn in sorted(treffer, key=lambda x: x[0])]

    def _naht_spalt(self):
        """Spalt bis [mm], der beim Zeichnen noch als Stoß gilt (Einstellung step_naht_spalt, Vorgabe 3 mm)."""
        w = (self.einstellungen or {}).get("step_naht_spalt")
        return float(w) if isinstance(w, (int, float)) and w >= 0 else 3.0

    def _gemeinsamer_knoten(self, knoten):
        """Unterste (Unter-)Baugruppe, die alle knoten enthält ('' = Baugruppe)."""
        def kette(k):
            out = [k]
            while k:
                k = next((x.get("parent") or "" for x in self.bg["knoten"] if x["id"] == k), "")
                out.append(k)
            return out
        ketten = [kette(k or "") for k in knoten]
        if not ketten:
            return ""
        return next((k for k in ketten[0] if all(k in c for c in ketten[1:])), "")

    def _wand(self, pids):
        """Kleinste Wanddicke der Teile pids aus den Profilen (Stammdaten) oder None."""
        if self.db is None:
            return None
        ids = {str(t["_q"].get("profil_id")) for t in self.teile if t["_id"] in pids and t["_q"].get("profil_id")}
        werte = [z["wand"] for z in self.db.zeilen("profile")
                 if str(z.get("profil_id")) in ids and isinstance(z.get("wand"), (int, float)) and z["wand"] > 0]
        return min(werte) if werte else None

    @tempo.gemessen("BG: Als Nahtgruppe übernehmen")
    def naht_aus_punkten(self, punkte=None, nahtart=None):
        """Nahtgruppe aus einem im 3D gezeichneten Linienzug (punkte, sonst die geklickten): Länge = Länge des Zugs,
        Teile = Körper, die den ganzen Zug berühren, Unterbaugruppe = gemeinsame der Teile, Dicke = dünnste Wand.
        Ergebnis: ID der Nahtgruppe oder None (weniger als 2 Punkte)."""
        if punkte is None:
            punkte = self.ansicht3d.ansicht.messpunkte if self.ansicht3d is not None else []
        punkte = [tuple(q) for q in punkte]
        if len(punkte) < 2 or self.nur_lesen:
            return None
        laenge = sum(math.dist(a, b) for a, b in zip(punkte, punkte[1:]))
        # Spalt (Patrick 26.10.2026): der Zug liegt auf einem Teil, das andere darf bis step_naht_spalt entfernt sein
        mit = self.teile_an(punkte, max(NAHT_TOLERANZ, self._naht_spalt() + NAHT_TOLERANZ), mit_abstand=True)
        nah_ = [x for x in mit if x[2] <= NAHT_TOLERANZ]
        mit = nah_ + [x for x in mit if x[2] > NAHT_TOLERANZ][:1] if len(nah_) == 1 else nah_
        teile = [(pid, kn) for pid, kn, _ in mit]
        spalt = max((a for _, _, a in mit), default=0.0)
        pids = {pid for pid, _ in teile}
        knoten = self._gemeinsamer_knoten([next((t.get("knoten") or "" for t in self.teile if t["_id"] == pid), "")
                                           for pid in pids])
        werte = dict(knoten=knoten, nahtart=nahtart or self.zeichnen_art.currentText(), laenge=round(laenge, 1),
                     anzahl=1, quelle="3D", linien=[[round(v, 1) for q in punkte for v in q]])
        if teile and all(kn is not None for _, kn in teile):
            werte["koerper"] = sorted({str(kn) for _, kn in teile})
        if len(teile) >= 2 and spalt > NAHT_TOLERANZ:
            werte["spalt"] = round(spalt, 1)
        wand = self._wand(pids)
        if wand:
            werte["dicke"] = wand
            if werte["nahtart"] != "Kehlnaht":
                werte["mass"] = wand
        nid = self.naht_neu(werte)
        if self.ansicht3d is not None:
            self.ansicht3d.ansicht.messen_setzen(self.zeichnen_knopf.isChecked(), punkte=0)
        self.baum_aufbauen()
        if ("naht", nid) in self.baum_items:
            self.baum.setCurrentItem(self.baum_items[("naht", nid)])
        self._zeichnen_stand()
        return nid

    def teil_verschieben(self, pid, knoten):
        """Einzelteil pid in die (Unter-)Baugruppe knoten ('' = Baugruppe selbst) legen (Ziehen im Baum). Stück je
        Unterbaugruppe so, dass das Stück je Baugruppe bleibt, wenn die Teilung aufgeht."""
        t = next((x for x in self.teile if x["_id"] == pid), None)
        if t is None or self.nur_lesen or (t.get("knoten") or "") == knoten:
            return False
        alt = baugruppe.faktor(self.bg, t.get("knoten") or "") or 1
        neu = baugruppe.faktor(self.bg, knoten) or 1
        gesamt = (t.get("je") or 1) * alt
        je = gesamt // neu if gesamt % neu == 0 else (t.get("je") or 1)
        self.teil_setzen(pid, True, knoten, int(je))
        self.baum_aufbauen()
        return True

    # -------------------------------------------------------------- Vorlagen (P1)
    def vorlagen(self):
        return self.db.zeilen(VORLAGEN) if self.db is not None else []

    def vorlage_speichern(self, name, bemerkung=None, ueberschreiben=False):
        """Aktuelle Baugruppe ohne Einzelteile als Vorlage name speichern. ValueError, wenn es den Namen schon gibt und
        ueberschreiben nicht gesetzt ist. Ergebnis: ID der Vorlage."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Bitte einen Namen für die Vorlage eintragen.")
        v = baugruppe.vorlage_aus(self.daten())
        werte = dict(name=name, inhalt=baugruppe.vorlage_inhalt(v), daten=json.dumps(v, ensure_ascii=False),
                     angelegt=datetime.datetime.now().isoformat(timespec="seconds"), bemerkung=bemerkung)
        alt = next((z for z in self.vorlagen() if z["name"] == name), None)
        if alt and not ueberschreiben:
            raise ValueError(f"Die Vorlage '{name}' gibt es schon.")
        if alt:
            for feld in ("inhalt", "daten", "angelegt", "bemerkung"):
                self.db.aendern(VORLAGEN, alt["id"], feld, werte[feld])
            return alt["id"]
        return self.db.neu(VORLAGEN, werte)

    def vorlage_einsetzen(self, vorlage_id, nur_ablauf=False):
        """Vorlage übernehmen: Stammdaten, Unterbaugruppen, Nahtgruppen und Arbeitsgänge werden ersetzt, die Teile
        bleiben in der Baugruppe (in einer Unterbaugruppe, die es nicht mehr gibt: direkt an der Baugruppe).
        Kennwerte gelten aus den aktuellen Stammdaten. Ergebnis: True = eingesetzt."""
        z = next((x for x in self.vorlagen() if x["id"] == vorlage_id), None)
        try:
            v = json.loads(z["daten"]) if z else None
        except (TypeError, ValueError):
            v = None
        if not isinstance(v, dict):
            self.fehler.setText("Die Vorlage ist leer oder beschädigt.")
            return False
        knoten = baugruppe.vorlage_einsetzen(self.bg, v, z.get("name"), nur_ablauf=nur_ablauf)
        for t in self.teile:
            if t.get("knoten") and t["knoten"] not in knoten:
                t["knoten"] = ""
        self.stand_alt = {}
        for n, f in self.stamm_felder.items():
            w = str(self.bg["stamm"].get(n) or "")
            f.setPlainText(w) if isinstance(f, QPlainTextEdit) else f.setText(w)
        for n, f in self.stamm_wahl.items():
            f.setChecked(bool(self.bg["stamm"].get(n)))
        for tab in (self.knoten_tab, self.teile_tab, self.naht_tab, self.ag_tab):
            tab.aufbauen()
        self._vorschlaege_zeigen()
        self.aktualisieren()
        return True

    def vorlage_merken(self):
        name, ok = QInputDialog.getText(self, "Als Vorlage speichern", "Name der Vorlage:",
                                        text=self.bezeichnung.text().strip())
        if not ok:
            return None
        try:
            return self.vorlage_speichern(name)
        except ValueError as e:
            if "gibt es schon" not in str(e):
                bausteine.warnen(self, "Vorlage", str(e))
                return None
            # Rückgängig statt Rückfrage (R4, Patrick 07.11.2026): die alte Vorlage kommt mit „Rückgängig“ zurück
            alt = dict(next(z for z in self.vorlagen() if z["name"] == name.strip()))
            vid = self.vorlage_speichern(name, ueberschreiben=True)

            def zurueck():
                for feld in ("inhalt", "daten", "angelegt", "bemerkung"):
                    self.db.aendern(VORLAGEN, alt["id"], feld, alt.get(feld))
                einblendung.melden(self, f"Vorlage „{alt['name']}“ wiederhergestellt.")
            einblendung.melden(self, f"Vorlage „{alt['name']}“ überschrieben.", aktion=("Rückgängig", zurueck))
            return vid

    def vorlage_waehlen(self, nur_ablauf=False):
        liste = self.vorlagen()
        if not liste:
            einblendung.melden(self, "Noch keine Vorlage gespeichert: eine fertige Baugruppe mit "
                                                      "„Als Vorlage speichern …“ merken.")
            return False
        texte = [f"{z['name']} ({z.get('inhalt') or ''})" for z in liste]
        frage = ("Ablauf (ersetzt Arbeitsgänge, Zeitvorgabe und Komplexität; Struktur und Nahtgruppen bleiben):"
                 if nur_ablauf else "Vorlage (ersetzt Struktur, Nahtgruppen, Arbeitsgänge und Zeitvorgabe):")
        wahl, ok = QInputDialog.getItem(self, "Ablauf einsetzen" if nur_ablauf else "Vorlage einsetzen", frage, texte,
                                        0, False)
        if not ok:
            return False
        return self.vorlage_einsetzen(liste[texte.index(wahl)]["id"], nur_ablauf=nur_ablauf)

    def pruefen(self):
        """Fehlertext (ungültige Zahlen, Struktur), sonst None."""
        for tab in (self.knoten_tab, self.teile_tab, self.naht_tab, self.ag_tab, self.steck_tab):
            if tab.ungueltig:
                return "Bitte nur Zahlen eintragen (rot markierte Felder)."
        fehler = baugruppe.struktur_fehler(self.bg)
        if fehler:
            return fehler
        if any(t.get("drin") and t.get("gravur") and not 1 <= (t.get("gravur_h") or 0) <= 200 for t in self.teile):
            return "Schrifthöhe der Gravur zwischen 1 und 200 mm eingeben."
        for n, v in enumerate(self.bg["steckverbindungen"], 1):
            f = self._steck_fehler(v)
            if f:
                return f"Steckverbindung {n}: {f}"
        f = self.knick_pruefen()
        if f:
            return f
        for liste in (self.bg["naehte"], self.bg["arbeitsgaenge"]):
            for x in liste:
                for k, v in x.items():
                    if isinstance(v, (int, float)) and not isinstance(v, bool) and v < 0:
                        return "Negative Werte sind nicht erlaubt."
        return None

    def step_name(self):
        return self.bezeichnung.text().strip() or self.artikel.text().strip() or "Baugruppe"

    def _ok(self):
        if self.nur_lesen:
            return
        f = self.pruefen()
        if f:
            self.fehler.setText(f)
            return
        if self.vk_auto.isChecked():
            self.vorkalkulation()
        self.ergebnis = self.werte()
        self.zeit_lernen_merken()
        self.accept()

    def werte(self):
        """Ergebnis: dict(position = Felder der Baugruppen-Position, teile = {Positions-ID: dict(bg_knoten,
        je_knoten, bg_hilfe)} nur für geänderte Zuordnungen)."""
        bg = self.daten()
        for n in bg["naehte"]:          # Kennwerte merken, wenn die Nahtgruppe damit vollständig rechnet
            if "stand" not in n:
                st = baugruppe.naht_stand(n, self.tabellen)
                if not baugruppe.naht_rechnen(dict(n, stand=st), self.tabellen, self.saetze)["fehlt"]:
                    n["stand"] = st
        p = self._position(bg)
        teile = {}
        for t in self.teile:
            neu = self._zuordnung(t)
            q = t["_q"]
            if any(w != (q.get(k) or None) for k, w in neu.items()) or blech_gravur_alt(q, neu["bg_gravur"]):
                teile[t["_id"]] = neu
        weg, dazu = steckverbindung.aenderungen(self.steck_alt, bg.get("steckverbindungen") or [])
        return dict(kopf=dict(self.kopf_neu),
                    position={k: p.get(k) for k in ("art", "stueck", "baugruppe", "bezeichnung", "artikel", "muster")},
                    teile=teile, stecken=dict(weg=weg, dazu=dazu), naehte=self.laengsnaht_werte(),
                    knicke=list(self.knicke), familien=list(getattr(self, "familien", [])),
                    teilen=list(getattr(self, "steck_getrennt", [])),
                    lagen=dict(getattr(self, "steck_lagen", {})), einkauf=self.einkauf.geaendert(),
                    zusatz_neu=dict(getattr(self, "zusatz_neu", None) or {}), technik=self.technik_geaendert())
