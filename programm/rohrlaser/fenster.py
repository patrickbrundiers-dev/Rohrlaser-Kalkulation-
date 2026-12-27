"""Hauptfenster: Start, Angebote (Übersicht und je offenes Angebot ein Reiter), Kunden, Frachtkosten,
Zukaufartikel und Einstellungen.

Der Reiter Einstellungen ist mit einem Passwort geschützt (Einstellung 'passwort') und enthält als Unterreiter die
allgemeinen Vorgaben und alle Stammdaten außer den Kunden. Im Reiter Frachtkosten ist der Rechner frei, die
Pflegebereiche öffnen mit demselben Passwort.

Lizenz (lizenz.py): Hauptfenster(…, lizenz=LizenzStelle) zeigt Hinweise in der Statusleiste, Hilfe → Lizenz …, und
schaltet im Lesemodus die ändernden Aktionen ab; mit der Admin-Lizenz (Admin-Passwort beim Start) öffnen die Einstellungen ohne Passwort. Ohne
lizenz (Tests, Entwicklung) voller Zugriff ohne Hinweise."""
import datetime
import html
import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QAbstractTableModel, QEvent, QModelIndex, QSortFilterProxyModel, QTimer, QUrl, Signal
from PySide6.QtCore import QBuffer, QByteArray, QPoint
from PySide6.QtGui import QAction, QActionGroup, QBrush, QDesktopServices, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (QFrame, QSizePolicy,
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
    QApplication, QFileDialog, QSpinBox, QSplitter, QStyle, QStyledItemDelegate, QStyleOptionButton, QStyleOptionViewItem, QTableView, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from . import design
from . import admin_schutz, masstext, stil
from .leiste import UmbruchLeiste
from .klartext import fehler_text
from . import NAME, URHEBER, VERSION, angebotsordner, ausgabe, funktionen, hilfe, lizenzbedingungen, pdf, schneiddaten_standard, tabellen_eingabe, tastatur, teilen, update
from .angebot import kuerzel_sauber
from .spaltenbreite import AutoGroesse
from . import einstellungen_extras, einstellungen_nav
from . import db_verbindung, konflikt_dialog, verbindung_waechter
from .datenbank import AenderungsKonflikt
from .einstellungen_nav import NavigationsReiter
from .hauptreiter import HauptReiter
from .stil import AKZENT, STIL  # noqa: F401 – Stilwerte zentral in stil.py
from .stammdaten import TABELLEN, EINSTELLUNG, EINSTELLUNGEN, Feld, Kontext, pruefen, wert_aus_text, wert_als_text, werkstoff_info, zahl_als_text
from .eingabe import RechenSpin, RechenSpinGanz, Schalter, Segment, segment_passt
from .erp import t as erp_t
from . import bausteine
from . import stammdaten_formular

ANLEITUNG = "Bedienungsanleitung.pdf"
ANLEITUNG_KOPIE = "Anleitung"     # Unterordner im Datenordner (anleitung_kopie)
KURZANLEITUNG = "Kurzanleitung.pdf"
FARBE_EINGABE = stil.farbe_fest("#FFFCF0")   # Eingabefelder (dezent gelb, Layout-Plan L3)
FARBE_BERECHNET = stil.farbe_fest(design.NEUTRAL_FLAECHE)
FARBE_ABWEICHUNG = stil.farbe_fest("#FCE4D6")    # Schneiddaten: Wert weicht vom mitgelieferten Standard ab
# Prüfstatus: nur Auffälliges ist farbig (FEHLER rot, WARNUNG gelb), OK bleibt neutral grau
FARBE_STATUS = {"FEHLER": stil.farbe_fest("#F8CBAD"), "WARNUNG": stil.farbe_fest("#FFD966"), "OK": FARBE_BERECHNET}



def anleitung_kopie(pfad, ordner):
    """Kopie der Anleitung im Datenordner (Unterordner Anleitung), damit der PDF-Betrachter nie die Datei im
    Programmordner festhält: die ließe sich sonst beim Online-Update nicht austauschen (WinError 32). Die Kopie wird
    erneuert, wenn sie fehlt oder sich Größe bzw. Zeitstempel unterscheiden. Ist die alte Kopie gerade geöffnet,
    bleibt sie; ganz ohne Kopie das Original."""
    ziel = Path(ordner) / Path(pfad).name
    try:
        q = Path(pfad).stat()
        if ziel.is_file():
            z = ziel.stat()
            if z.st_size == q.st_size and int(z.st_mtime) == int(q.st_mtime):
                return ziel
        ziel.parent.mkdir(parents=True, exist_ok=True)
        tmp = ziel.with_name(ziel.name + ".neu")
        shutil.copy2(pfad, tmp)
        os.replace(tmp, ziel)
        return ziel
    except OSError:
        return ziel if ziel.is_file() else Path(pfad)

def zeile_trotzdem(db, titel, k, vor_s):
    """Weiche Sperre (Paket E1, Frage 2a): ein Kollege hat diese Stammdaten-Zeile gerade geändert. Ergebnis: True =
    trotzdem ändern. In Tests (ZEILE_ANTWORT gesetzt) ohne Fenster."""
    if ZEILE_ANTWORT is not None:
        return ZEILE_ANTWORT
    m = teilen.mitarbeiter(db, k) or {}
    wer = f"{m.get('name')} ({k})" if m.get("name") else k
    knopf = QMessageBox.question(
        QApplication.activeWindow(), "Zeile wird gerade geändert",
        f"{wer} hat diese Zeile in „{titel}“ {teilen.zuletzt_text(vor_s)} geändert und arbeitet vermutlich gerade "
        "daran.\n\nTrotzdem ändern? Es gilt die neueste Änderung; der Verlauf zeigt beide.",
        QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return knopf == QMessageBox.Yes


ZEILE_ANTWORT = None        # Tests: True/False statt der Rückfrage


class StammdatenModell(QAbstractTableModel):
    """Eine Stammdatentabelle: Eingabefelder, berechnete Spalten, Prüfung. Jede Änderung wird sofort
    gespeichert."""

    def __init__(self, db, tabelle, meldung):
        super().__init__()
        self.db, self.t, self.meldung = db, tabelle, meldung
        self.spalten = ([("feld", f) for f in tabelle.felder] + [("berechnet", b) for b in tabelle.berechnet]
                        + [("pruefung", None)])
        self.neu_laden()

    def neu_laden(self):
        self._ek_frei = None            # Recht „Einkaufspreise anzeigen“ beim nächsten Zugriff neu lesen
        self.beginResetModel()
        # Versionen VOR den Zeilen lesen: ändert jemand dazwischen, gilt die Zeile als geändert (nie umgekehrt)
        self.versionen = self.db.versionen(self.t.name)
        self.daten = self.db.zeilen(self.t.name)
        self.k = self.db.kontext()
        if self.t.name == "schneiddaten" and not hasattr(self, "standard"):
            self.standard = schneiddaten_standard.standard_je_schluessel()
        self.endResetModel()

    def standard_wert(self, zeile, spalte):
        """Schneiddaten: (True, Standardwert), wenn die Zelle vom mitgelieferten Richtwert abweicht, sonst None."""
        if self.t.name != "schneiddaten":
            return None
        art, f = self.spalten[spalte]
        if art != "feld" or f.name not in schneiddaten_standard.WERTE:
            return None
        std = self.standard.get(schneiddaten_standard.schluessel(self.daten[zeile]))
        if std is None or schneiddaten_standard.gleich(self.daten[zeile].get(f.name), std.get(f.name)):
            return None
        return True, std.get(f.name)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.daten)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.spalten)

    def headerData(self, abschnitt, richtung, rolle=Qt.ItemDataRole.DisplayRole):
        if rolle != Qt.ItemDataRole.DisplayRole:
            return None
        if richtung == Qt.Vertical:
            return str(abschnitt + 1)
        art, s = self.spalten[abschnitt]
        return s.titel if art == "feld" else (s[0] if art == "berechnet" else "Prüfung")

    def ek_verborgen(self, spalte):
        """M2.1 E: Einkaufspreis-Spalte ohne Recht „Einkaufspreise anzeigen“ (Anzeige „–“, nicht änderbar)."""
        from . import ek_anzeige
        art, s = self.spalten[spalte]
        name = s.name if art == "feld" else (s[0] if art == "berechnet" else "")
        if not ek_anzeige.ek_spalte(self.t.name, name):
            return False
        if getattr(self, "_ek_frei", None) is None:     # einmal je Laden, nicht je Zelle (neu_laden setzt zurück)
            self._ek_frei = ek_anzeige.sichtbar(self.db)
        return not self._ek_frei

    def roh(self, zeile, spalte):
        """Wert für Sortierung und Prüfung."""
        z = self.daten[zeile]
        art, s = self.spalten[spalte]
        if art != "pruefung" and self.ek_verborgen(spalte):
            return None
        if art == "feld":
            return z.get(s.name)
        if art == "berechnet":
            return s[1](z, self.k)
        return pruefen(self.t, z, self.k)

    def data(self, index, rolle=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        art, s = self.spalten[index.column()]
        if art != "pruefung" and rolle in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole,
                                           Qt.ItemDataRole.EditRole) and self.ek_verborgen(index.column()):
            from .ek_anzeige import VERBORGEN
            return VERBORGEN if rolle == Qt.ItemDataRole.DisplayRole else None
        w = self.roh(index.row(), index.column())
        if rolle == Qt.ItemDataRole.ToolTipRole and (abw := self.standard_wert(index.row(), index.column())):
            return f"{wert_als_text(s, w) or 'leer'} – Standard: {wert_als_text(s, abw[1]) or 'leer'}"
        if rolle in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            if art == "feld":       # Abmessungen kompakt anzeigen ('QR 40x40x3'), gespeichert bleibt der Wert (masstext)
                return masstext.text(wert_als_text(s, w))
            if art == "berechnet":
                return zahl_als_text(w, s[2]) if w is not None else ""
            return w
        if rolle == Qt.ItemDataRole.EditRole and art == "feld":
            return wert_als_text(s, w, bearbeiten=True)
        if rolle == Qt.ItemDataRole.UserRole:
            return w
        if rolle == Qt.ItemDataRole.TextAlignmentRole:
            if art == "berechnet" or (art == "feld" and s.art in ("zahl", "ganz")):
                return int(Qt.AlignRight | Qt.AlignVCenter)
        if rolle == Qt.ItemDataRole.BackgroundRole:
            if art == "pruefung":
                return QBrush(FARBE_STATUS.get(str(w).split(":")[0], FARBE_BERECHNET))
            if self.standard_wert(index.row(), index.column()):
                return QBrush(FARBE_ABWEICHUNG)
            return QBrush(FARBE_EINGABE if art == "feld" else FARBE_BERECHNET)
        return None

    admin_gesperrt = False      # Admin-Schutz (admin_schutz_fenster.sperren): ansehen ja, ändern nein

    def flags(self, index):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if self.spalten[index.column()][0] == "feld" and not self.admin_gesperrt \
                and not self.ek_verborgen(index.column()):
            f |= Qt.ItemIsEditable
        return f

    def setData(self, index, text, rolle=Qt.ItemDataRole.EditRole):
        if rolle != Qt.ItemDataRole.EditRole or not index.isValid() or self.admin_gesperrt:
            return False
        art, f = self.spalten[index.column()]
        if art != "feld":
            return False
        z = self.daten[index.row()]
        try:
            wert = wert_aus_text(f, text)
            if wert == z.get(f.name):
                return False
            uid = self._uid(z) if teilen.mehrplatz(self.db) else None
            bei = teilen.zeile_bei_kollegen(self.db, self.t.name, uid) if uid else None
            if bei and not zeile_trotzdem(self.db, self.t.titel, *bei):
                self.meldung(f"Nicht geändert: {bei[0]} ändert diese Zeile gerade.")
                return False
            def tun(erzwingen=False, tabelle=self.t.name, zid=z["id"], feld=f.name, wert=wert,
                    version=self.versionen.get(z["id"], 0), erwartet=z.get(f.name)):
                if erzwingen:
                    return self.db.aendern(tabelle, zid, feld, wert)
                return self.db.aendern(tabelle, zid, feld, wert, version=version, erwartet=erwartet)
            text_ = f"{self.t.titel}: {f.titel}"
            vg = verbindung_waechter.vorgang(self.db, "feld", z["id"], f.name, wert,         # S2: als Datei merkbar
                                             version=self.versionen.get(z["id"], 0), erwartet=z.get(f.name),
                                             tabelle=self.t.name, text=text_)
            try:
                try:
                    verbindung_waechter.speichern(self.db, tun, text_, vg)
                except AenderungsKonflikt as k:      # Schritt 3: nichts still überschreiben
                    if konflikt_dialog.fragen(k, f.titel) != konflikt_dialog.MEINE:
                        self.neu_laden()
                        self.meldung(f"{f.titel} nicht gespeichert: inzwischen woanders geändert, neu geladen.",
                                     fehler=True)
                        return False
                    verbindung_waechter.speichern(self.db, lambda: tun(erzwingen=True), text_,
                                                  dict(vg, erzwingen=True))
            except verbindung_waechter.SpaeterGespeichert:      # Schritt 5: Eingabe bleibt, wird nachgetragen
                z[f.name] = wert
                self.dataChanged.emit(index, index)
                self.meldung(f"{f.titel}: keine Verbindung zur Datenbank – die Eingabe ist gemerkt und wird "
                             "gespeichert, sobald die Datenbank wieder erreichbar ist.", fehler=True)
                return True
            if uid:
                teilen.zeile_merken(self.db, self.t.name, uid)
                if teilen.server(self.db):          # Serverbetrieb: Änderung mit Kürzel in den Verlauf
                    from . import aenderungsverlauf
                    try:
                        with self.db.con:
                            aenderungsverlauf.eintrag_stamm(self.db.con, self.db.server.kuerzel, self.t.name, uid,
                                                            aenderungsverlauf._bezug_stamm(self.t.name, z), f.name,
                                                            z.get(f.name), wert)
                    except Exception:       # noqa: BLE001 – Verlauf darf das Speichern nicht verhindern
                        from . import protokoll
                        protokoll.warnung("Änderungsverlauf der Stammdaten am Server nicht geschrieben")
        except ValueError as e:
            self.meldung(str(e), fehler=True)
            return False
        self.neu_laden()   # berechnete Spalten und Prüfung der übrigen Zeilen können sich ändern
        self.meldung(f"{f.titel} gespeichert.")
        return True

    def _uid(self, z):
        r = self.db.con.execute(f'SELECT uid FROM "{self.t.name}" WHERE id=?', (z["id"],)).fetchone()
        return r[0] if r else None

    def zeile_neu(self, werte=None):
        self.db.neu(self.t.name, werte)
        self.neu_laden()
        return len(self.daten) - 1

    def zeilen_loeschen(self, zeilen):
        self.db.loeschen(self.t.name, [self.daten[r]["id"] for r in zeilen])
        self.neu_laden()


class Sortierung(QSortFilterProxyModel):
    """Sortiert nach dem gespeicherten Wert (Zahlen als Zahlen), leere Werte zuletzt. fest = (Spalte, Wert): nur
    Zeilen mit genau diesem Wert (z. B. Preisstaffeln eines Tarifs). nur_auffaellig = Spalte der Prüfung: nur Zeilen
    mit FEHLER oder WARNUNG."""
    fest = None
    nur_auffaellig = None

    def filterAcceptsRow(self, zeile, eltern):
        if self.fest is not None:
            spalte, wert = self.fest
            if self.sourceModel().roh(zeile, spalte) != wert:
                return False
        if self.nur_auffaellig is not None:
            if not str(self.sourceModel().roh(zeile, self.nur_auffaellig) or "").startswith(("FEHLER", "WARNUNG")):
                return False
        if self.such:           # Suche: Schreibweise der Abmessung egal ('40 x 40 x 3' findet 'QR 40x40x3' und umgekehrt)
            m = self.sourceModel()
            return any(self.such in masstext.suchschluessel(m.data(m.index(zeile, sp, eltern)) or "")
                       for sp in range(m.columnCount(eltern)))
        return super().filterAcceptsRow(zeile, eltern)

    such = ""

    def suchen(self, text):
        """Suchtext setzen (statt setFilterFixedString): Abmessungen in alter und neuer Schreibweise finden."""
        self.such = masstext.suchschluessel(text)
        self.invalidateFilter()

    def lessThan(self, links, rechts):
        a, b = links.data(Qt.ItemDataRole.UserRole), rechts.data(Qt.ItemDataRole.UserRole)
        if a is None or b is None:
            return a is not None and b is None
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return a < b
        return str(a).lower() < str(b).lower()


# Plan Bedienung B7: Funktion(quelle) -> zuletzt benutzte Werte (neueste zuerst); setzt das Hauptfenster
# (Datenbank.zuletzt_benutzt), im stummen Betrieb (Tests) bleibt sie leer
zuletzt_quelle = None
ZULETZT_ANZAHL = 5
ZULETZT_TITEL = "— Zuletzt benutzt —"


def ueberschrift(cb, titel):
    """Nicht wählbare, fette Zwischenzeile in einer Auswahlliste."""
    cb.addItem(titel)
    it = cb.model().item(cb.count() - 1)
    it.setEnabled(False)
    f = it.font()
    f.setBold(True)
    it.setFont(f)


def zuletzt_einfuegen(cb, quelle, erlaubt):
    """Die zuletzt benutzten Werte (nur solche aus erlaubt) als eigene Gruppe oben in die Liste (B7)."""
    if zuletzt_quelle is None:
        return []
    try:
        werte = [w for w in zuletzt_quelle(quelle) if w in erlaubt][:ZULETZT_ANZAHL]
    except Exception:       # noqa: BLE001 – Datendatei geschlossen o. Ä.: ohne Gruppe
        return []
    if werte:
        ueberschrift(cb, ZULETZT_TITEL)
        cb.addItems(werte)
    return werte


def liste_fuellen(cb, k, quelle, erster=""):
    """Auswahlliste füllen; Werkstoffe und Oberflächen mit Überschriften je Kategorie (nicht wählbar), oben die
    zuletzt benutzten (B7). erster: Eintrag vor der Liste (None = keiner)."""
    if erster is not None:
        cb.addItem(erster)
    gruppen = list(k.gruppiert(quelle))
    if quelle in ("profil", "werkstoff", "oberflaeche"):
        zuletzt = zuletzt_einfuegen(cb, quelle, {w for _, werte in gruppen for w in werte})
        if zuletzt and gruppen and not gruppen[0][0]:
            gruppen[0] = ("Alle", gruppen[0][1])     # Trennung der Gruppe „zuletzt“ von der vollen Liste
    for titel, werte in gruppen:
        if titel:
            ueberschrift(cb, f"— {titel} —")
        cb.addItems(werte)
        if quelle == "werkstoff":      # Norm, Rohrlaser-Eigenschaften und Laser-Hinweis als Tooltip (24.10.2026)
            for i in range(cb.count() - len(werte), cb.count()):
                info = werkstoff_info(k.werkstoffe.get(cb.itemText(i)))
                if info:
                    cb.setItemData(i, info, Qt.ItemDataRole.ToolTipRole)


class Auswahl(QStyledItemDelegate):
    """Auswahlliste für Felder mit fester Liste (Profilform, Preisbasis, Profil-ID, …)."""

    def __init__(self, modell, parent):
        super().__init__(parent)
        self.modell = modell

    def _feld(self, index):
        quelle = self.modell.mapToSource(index) if hasattr(self.modell, "mapToSource") else index
        art, f = quelle.model().spalten[quelle.column()]
        return f if art == "feld" else None

    def _janein(self, index):
        """Spalte ja/nein: Häkchen in der Zelle statt Auswahlliste (Plan Eingabefelder E1)."""
        f = self._feld(index) if index.isValid() else None
        return f is not None and f.art == "auswahl" and f.auswahl == "janein"

    def _haken_rechteck(self, option):
        st = option.widget.style() if option.widget else QApplication.style()
        o = QStyleOptionButton()
        r = st.subElementRect(QStyle.SE_CheckBoxIndicator, o, option.widget)
        r.moveCenter(option.rect.center())
        return r

    def paint(self, painter, option, index):
        if not self._janein(index):
            return super().paint(painter, option, index)
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        wert = str(index.data(Qt.ItemDataRole.EditRole) or "").strip().lower()
        opt.text = ""
        st = opt.widget.style() if opt.widget else QApplication.style()
        st.drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        haken = QStyleOptionButton()
        haken.rect = self._haken_rechteck(option)
        haken.state = QStyle.State_Enabled | (QStyle.State_On if wert == "ja" else
                                              QStyle.State_NoChange if wert not in ("ja", "nein") else QStyle.State_Off)
        if not (index.flags() & Qt.ItemIsEditable):
            haken.state &= ~QStyle.State_Enabled
        st.drawPrimitive(QStyle.PE_IndicatorCheckBox, haken, painter, opt.widget)

    def editorEvent(self, ereignis, modell, option, index):
        if not self._janein(index) or not (index.flags() & Qt.ItemIsEditable):
            return super().editorEvent(ereignis, modell, option, index)
        t = ereignis.type()
        if t == QEvent.MouseButtonDblClick:
            return True                     # kein Editor, das Umschalten macht der Klick
        if t == QEvent.MouseButtonRelease and ereignis.button() == Qt.LeftButton:
            if not self._haken_rechteck(option).adjusted(-6, -6, 6, 6).contains(ereignis.position().toPoint()):
                return False                # Klick neben das Häkchen: nur auswählen
            return self._umschalten(modell, index)
        if t == QEvent.KeyPress:
            taste = ereignis.key()
            if taste in (Qt.Key_Space, Qt.Key_Select):
                return self._umschalten(modell, index)
            if taste in (Qt.Key_J, Qt.Key_N):
                return modell.setData(index, "ja" if taste == Qt.Key_J else "nein", Qt.ItemDataRole.EditRole)
        return False

    @staticmethod
    def _umschalten(modell, index):
        alt = str(index.data(Qt.ItemDataRole.EditRole) or "").strip().lower()
        modell.setData(index, "nein" if alt == "ja" else "ja", Qt.ItemDataRole.EditRole)
        return True

    def createEditor(self, parent, option, index):
        if self._janein(index):
            return None
        quelle = self.modell.mapToSource(index) if hasattr(self.modell, "mapToSource") else index
        art, f = quelle.model().spalten[quelle.column()]
        if art == "feld" and f.art == "mehrfach":       # mehrere aus der Liste ankreuzen (Materialgruppen, 13.11.2026)
            from .mehrfach_auswahl import mehrfach_waehlen
            neu = mehrfach_waehlen(parent, f.titel, quelle.model().k.auswahl(f.auswahl),
                                   index.data(Qt.ItemDataRole.EditRole) or "")
            if neu is not None:
                self.modell.setData(index, neu, Qt.ItemDataRole.EditRole)
            return None
        if art == "feld" and f.art == "auswahl":
            cb = QComboBox(parent)
            cb.setEditable(f.auswahl not in ("preisbasis", "profilform", "zusatzart", "janein", "satzart", "betriebsart", "verpackungsart",
                                              "materialherkunft",
                                              "zeugnis")
                           and f.name not in getattr(quelle.model(), "NUR_LISTE", ()))
            liste_fuellen(cb, quelle.model().k, f.auswahl)
            if f.auswahl == "profil":           # „40x3“ findet „QR 40x40x3“ (Plan Arbeitsabläufe W5)
                tabellen_eingabe.profil_vervollstaendigen(cb)
            elif cb.isEditable():               # Tippen findet auch Teilwörter, z. B. „4301“ (B7)
                tabellen_eingabe.teilwort(cb)
            return cb
        return super().createEditor(parent, option, index)

    def setEditorData(self, editor, index):
        if isinstance(editor, QComboBox):
            editor.setCurrentText(index.data(Qt.ItemDataRole.EditRole) or "")
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, modell, index):
        if isinstance(editor, QComboBox):
            text = editor.currentText()
            if editor.property("profil_namen") is not None:
                text = tabellen_eingabe.profil_aufloesen(text, editor.property("profil_namen"))
            modell.setData(index, text, Qt.ItemDataRole.EditRole)
        else:
            super().setModelData(editor, modell, index)


class StammdatenSeite(QWidget):
    KUERZEL = {"neu": "zeile_neu", "loeschen": ("zeilen_loeschen", "ansicht")}     # siehe tastatur.py

    def __init__(self, db, tabelle, meldung):
        super().__init__()
        self.t = tabelle
        self.modell = StammdatenModell(db, tabelle, meldung)
        self.filter = Sortierung()
        self.filter.setSourceModel(self.modell)
        self.filter.setFilterKeyColumn(-1)
        self.filter.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.db, self.meldung = db, meldung
        self.vorgabe = {}           # Werte neuer Zeilen (z. B. Tarif bei gefilterten Preisstaffeln)

        self.hinweis = hilfe.Hinweis(tabelle.hinweis, db, f"tabelle:{tabelle.name}")
        neu = QPushButton("Neue Zeile")
        neu.clicked.connect(self.zeile_neu)
        weg = QPushButton("Zeilen löschen")
        weg.clicked.connect(self.zeilen_loeschen)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen …")
        self.suche.setClearButtonEnabled(True)
        self.suche.textChanged.connect(self.filter.suchen)
        tastatur.suche_esc(self.suche)
        self.anzahl = QLabel()
        self.pruefspalte = next((i for i, (art, _) in enumerate(self.modell.spalten) if art == "pruefung"), None)
        self.nur_fehler = QCheckBox("Nur Fehler und Warnungen")
        self.nur_fehler.setToolTip("Nur Zeilen zeigen, deren Prüfung FEHLER oder WARNUNG meldet")
        self.nur_fehler.toggled.connect(self.fehler_filtern)
        if self.pruefspalte is None:  # nur ausblenden (geister.py)
            self.nur_fehler.hide()
        # Knöpfe links, Suche dazwischen, Filter und Anzahl rechts; reicht die Breite nicht (1024 px, Tabelle „Preise“
        # im Bereich Material), rücken Suche, Filter und Anzahl in eine zweite Zeile, statt gequetscht zu werden
        # (UI-Funktionsprüfung B-02)
        self.leiste = UmbruchLeiste()
        leiste = self.leiste.links_layout
        for w in (neu, weg):
            leiste.addWidget(w)
        if tabelle.name == "schneiddaten":
            standard = QPushButton("Auf Standard zurücksetzen …")
            standard.setToolTip("Schneiddaten aller Maschinen, einer Maschine oder nur der markierten Zeilen auf "
                                "die mitgelieferten Richtwerte zurücksetzen: mit Vorschau und Rückfrage, vorher "
                                "Datensicherung. Orange Zellen weichen vom Standard ab.")
            standard.clicked.connect(lambda: self.schneiddaten_zuruecksetzen())
            leiste.addWidget(standard)
            kal = QPushButton("Kalibrieren …")           # D1/D3 MACH-005/004 (kalibrierung.py)
            kal.setToolTip("Vorschläge je Wandstufe und Wandbereich aus den Laufzeiten der Nachkalkulation (Ist ÷ "
                           "Soll, mit Bandbreite); übernommen nur mit „Übernehmen“, Quelle Nachkalkulation")
            kal.clicked.connect(lambda: self.kalibrieren())
            leiste.addWidget(kal)
            self.kalibrier_knopf = kal
        if tabelle.name in ("schneiddaten", "preise", "stundensaetze", "maschinen"):   # nicht bei Profile: Leiste sonst zu breit für 1024 px
            sp = QPushButton("Stammdaten prüfen …")
            sp.setToolTip("Prüft über Zeilen hinweg: FEHLER (Stundensatz 0, Preis 0, Vorschub 0, Wandstufe doppelt) "
                          "und WARNUNG (Vorschub steigt mit der Wand, Einstechzeit sinkt, €/kg mehr als doppelt so "
                          "hoch wie bei der Nachbarabmessung); Warnungen lassen sich quittieren; ändert nichts")
            sp.clicked.connect(lambda: self.stammdaten_pruefen())
            leiste.addWidget(sp)
        if tabelle.name in ("preise", "lieferlaengen", "werkstoffe"):     # MAT-008: Materialpreise als Zeitreihe
            pv = QPushButton("Preisverlauf …")
            pv.setToolTip("Alle Preisstände der markierten Zeile mit Datum, als Kurve, mit Durchschnitt und Änderung "
                          "über 3/6/12 Monate; ändert nichts")
            pv.clicked.connect(lambda: self.preisverlauf())
            leiste.addWidget(pv)
        if tabelle.name == "preise":       # Online-Preise der Lieferanten (18.11.2026)
            op_ = QPushButton("Online-Preise …")
            op_.setToolTip("Preisvergleich der Lieferanten für die markierte Zeile (Preislisten, OCI, Shop-Suche); "
                           "Übernehmen schreibt den Preis hierher, mit Quelle und Datum")
            op_.clicked.connect(lambda: self.onlinepreise_stammdaten())
            leiste.addWidget(op_)
        if tabelle.name == "arbeitsgang_regeln":      # GEO-009: alle Merkmal-Regeln des Programms auf einen Blick
            mr = QPushButton("Alle Merkmal-Regeln …")
            mr.setToolTip("Übersicht: was ein Merkmal auslöst, aus Arbeitsgang-Regeln, Erkennungswörtern, "
                          "Geometrie-Erkennung, Prüfregeln und Angebotsregeln; ändert nichts")
            mr.clicked.connect(lambda: self.merkmal_regeln())
            leiste.addWidget(mr)
        if tabelle.name == "maschinen":
            satz = QPushButton("Stundensatz ermitteln …")
            satz.setToolTip("Maschinenstundensatz der markierten Maschine aus Anschaffung, Nutzungsdauer, Raum, "
                            "Instandhaltung, Wartung, Strom, Verschleiß und Bediener ermitteln; Übernehmen stellt "
                            "die Maschine auf „ermittelt“ (Schneidgas kommt dann je Teil dazu)")
            satz.clicked.connect(lambda: self.stundensatz_ermitteln())
            # zweite Zeile wie bei Kunden: sonst wird der Reiter Maschinen breiter als ein 1024er-Bildschirm
            zweite = QHBoxLayout()
            zweite.addWidget(satz)
            gw = QPushButton("Grundwerte prüfen …")
            gw.setToolTip("Zeigt leere Grundwerte (Nebenzeit je Teil, Zeit je Kontur, Beispiel-Stundensätze, "
                          "Zuschlag Material, Schneidgas) und doppelt gezählte Zuschläge; ändert nichts")
            gw.clicked.connect(lambda: self.grundwerte_pruefen())
            zweite.addWidget(gw)
            from PySide6.QtWidgets import QMenu
            datei = QPushButton("Datei")         # MACH-009: ein Knopf mit Menü, damit die Leiste schmal bleibt
            datei.setToolTip("Maschine samt Schneiddaten als Datei speichern oder einlesen (z. B. für einen zweiten "
                             "Standort oder einen Test-PC); beim Einlesen vorher Datensicherung")
            dm = QMenu(datei)
            dm.addAction("Maschine speichern …", lambda: self.maschine_speichern())
            dm.addAction("Maschine einlesen …", lambda: self.maschine_einlesen())
            datei.setMenu(dm)
            zweite.addWidget(datei)
            # Maschinen-Editor je Maschine (Patrick 16.11.2026): Liste links, Gruppen und Werte rechts; Tabelle umschaltbar
            self.als_tabelle = QPushButton("Als Tabelle")
            self.als_tabelle.setCheckable(True)
            self.als_tabelle.setToolTip("Alle Maschinen als Tabelle mit allen Werten in einer Zeile (zum Vergleichen); "
                                        "aus = Editor je Maschine mit Gruppen")
            self.als_tabelle.toggled.connect(lambda an: self.maschinen_ansicht(an))
            zweite.addWidget(self.als_tabelle)
            # Richtwerte aktualisieren (Patrick 16.11.2026): Vergleich vorher, eigene Werte bleiben
            self.richtwerte_knopf = QPushButton("Richtwerte aktualisieren …")
            self.richtwerte_knopf.setToolTip("Vergleicht die Werte aller Maschinen mit den mitgelieferten, "
                                             "recherchierten Richtwerten und übernimmt die ausgewählten. Vorgeschlagen "
                                             "werden nur leere Felder und Werte, die das Programm eingetragen hat; "
                                             "eigene Werte bleiben, solange du sie nicht selbst anhakst.")
            self.richtwerte_knopf.clicked.connect(lambda: self.richtwerte_aktualisieren())
            zweite.addWidget(self.richtwerte_knopf)
            zweite.addStretch(1)
        if tabelle.name in ("schweissverfahren", "schweiss_kennwerte", "schweiss_faktoren", "schweiss_regeln"):
            richt = QPushButton("Richtwerte laden")
            richt.setToolTip("Fehlende Schweißverfahren, Kennwerte, Faktoren und Regeln der Vorkalkulation als "
                             "Richtwerte eintragen; vorhandene Zeilen bleiben unverändert. Ist nichts mehr zu "
                             "laden, bietet die Meldung an, Kennwerte auf dem alten Richtwert nach Nahtgröße zu "
                             "staffeln")
            richt.clicked.connect(lambda: self.schweiss_richtwerte())
            leiste.addWidget(richt)
        if tabelle.name == "schweiss_kennwerte":
            lernen = QPushButton("Kennwerte aus Nachkalkulation …")
            lernen.setToolTip("Vorschläge Ist ÷ Soll aus nachkalkulierten Schweißbaugruppen prüfen, mit Begründung "
                              "freigeben oder frühere Freigaben zurücknehmen")
            lernen.clicked.connect(lambda: self.kennwerte_lernen())
            leiste.addWidget(lernen)
            self.lernen_knopf = lernen
        if tabelle.name == "kunden":
            export = QPushButton("CSV exportieren")
            export.setToolTip("Alle Kunden als CSV-Datei speichern (Semikolon, für Excel)")
            export.clicked.connect(lambda: self.kunden_exportieren())
            einlesen = QPushButton("CSV importieren …")
            einlesen.setToolTip("Kunden aus einer CSV-Datei: zuerst Vorschau mit Prüfung, vorhandene Kundennummern "
                                "werden geändert, vorher Datensicherung")
            einlesen.clicked.connect(lambda: self.kunden_importieren())
            leiste.addWidget(export)
            leiste.addWidget(einlesen)
            auskunft = QPushButton("Datenauskunft (PDF) …")
            auskunft.setToolTip("Datenschutz: PDF mit allen gespeicherten Daten zum gewählten Kunden (Kundenstamm, "
                                "Angebote, Mail-Adressen)")
            auskunft.clicked.connect(lambda: self.datenauskunft())
            anonym = QPushButton("Anonymisieren …")
            anonym.setToolTip("Datenschutz (nur Admin): Ansprechpartner, Telefon und Mails des gewählten Kunden "
                              "entfernen; Preise und Zahlen bleiben")
            anonym.clicked.connect(lambda: self.anonymisieren())
            katalog = QPushButton("Teilekatalog …")
            katalog.setToolTip("Alle Teile des gewählten Kunden mit letztem Preis, Datum und Vorgang; CSV und "
                               "neues Angebot aus der Auswahl")
            katalog.clicked.connect(lambda: self.teilekatalog())
            # zweite Zeile: sonst wird der Reiter Kunden breiter als ein 1024er-Bildschirm
            wert = QPushButton("Kundenwert …")          # OFFER-012 (kundenwert.py)
            wert.setToolTip("Je Kunde und Jahr: Angebote, Aufträge, Auftragsquote, Umsatz und Deckungsbeitrag aus der "
                            "Nachkalkulation; nur Anzeige")
            wert.clicked.connect(lambda: self.kundenwert())
            self.kundenwert_knopf = wert
            zweite = QHBoxLayout()
            for k_ in (katalog, wert, auskunft, anonym):
                zweite.addWidget(k_)
            zweite.addStretch(1)
        if tabelle.name == "preise":
            # Plan Materialpreise aus ERP-CSV (30.10.2026): nur mit Funktion „Materialpreise aus ERP-CSV“ (Vorgabe aus)
            erp = QPushButton("Preise aus ERP-CSV …")
            erp.setToolTip("Einkaufsdaten aus dem ERP (Kaufdatum, Menge, Meterpreis, Artikelnummer, EK-Artikel) "
                           "laden: Profil, Werkstoff und Oberfläche erkennen und die Preise je Profil + Werkstoff "
                           "zeigen. Die Preise hier bleiben unverändert; Angebote nehmen nach dem Optimieren je "
                           "Abmessung den Kauf mit passender Menge.")
            erp.clicked.connect(lambda: self.erp_preise())
            leiste.addWidget(erp)
            self.erp_knopf = erp
        if tabelle.name == "profile":
            rp = QPushButton("RP-Profile aus MegaCAD laden …")
            rp.setToolTip("RP-Profile (Rohre mit Anschlag) aus MegaCAD-Makros (.mac) einlesen: Profil-ID 'RP ' + "
                          "Dateiname, Maße, Fläche und Schnittlänge aus der Kontur. Die mitgelieferte Bibliothek "
                          "RP-ROHRE ist schon eingetragen.")
            rp.clicked.connect(lambda: self.rp_laden())
            quer = QPushButton("RP-Querschnitt …")
            quer.setToolTip("Querschnitt und Kennwerte des gewählten RP-Profils zeigen")
            quer.clicked.connect(lambda: self.rp_querschnitt())
            leiste.addWidget(rp)
            leiste.addWidget(quer)
        from .bausteine import platzhalter_lesbar
        platzhalter_lesbar(self.suche)
        self.leiste.mitte_setzen(self.suche)
        self.leiste.rechts_layout.addWidget(self.nur_fehler)
        self.leiste.rechts_layout.addWidget(self.anzahl)

        self.ansicht = QTableView()
        self.ansicht.setModel(self.filter)
        self.ansicht.setItemDelegate(Auswahl(self.filter, self.ansicht))
        self.ansicht.setSortingEnabled(True)
        self.ansicht.sortByColumn(-1, Qt.AscendingOrder)
        self.ansicht.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.ansicht.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                                     | QAbstractItemView.AnyKeyPressed | QAbstractItemView.SelectedClicked)
        self.ansicht.setAlternatingRowColors(False)
        kopf = self.ansicht.horizontalHeader()
        kopf.setDefaultAlignment(Qt.AlignCenter | Qt.TextWordWrap)
        kopf.setMinimumHeight(48)
        kopf.setSectionResizeMode(QHeaderView.Interactive)
        for i, (art, s) in enumerate(self.modell.spalten):
            self.ansicht.setColumnWidth(i, s.breite if art == "feld" else (110 if art == "berechnet" else 260))
        self.ansicht.verticalHeader().setDefaultSectionSize(24)
        AutoGroesse(self.ansicht)        # Breite und Höhe passend zum Inhalt, Vorgabebreiten bis zum ersten Füllen

        lay = QVBoxLayout(self)
        lay.addWidget(self.hinweis)
        lay.addWidget(self.leiste)
        if tabelle.name in ("kunden", "maschinen"):
            lay.addLayout(zweite)
        if tabelle.name == "maschinen":
            from .einstellungen_nav import SeitenStapel
            from .maschinen_editor import MaschinenEditor
            self.editor = MaschinenEditor(self)
            self.ansicht_stapel = SeitenStapel()
            self.ansicht_stapel.addWidget(self.editor)
            self.ansicht_stapel.addWidget(self.ansicht)
            lay.addWidget(self.ansicht_stapel, 1)
        elif tabelle.name in stammdaten_formular.OHNE:
            lay.addWidget(self.ansicht, 1)
        else:
            # UI 3.0 U7: Formular der gewählten Zeile rechts (ab BREITE_AB px; schmaler nur die Tabelle wie bisher)
            self.formular = stammdaten_formular.StammdatenFormular(self)
            self.liste_detail = bausteine.ListeMitDetail(self.ansicht, self.formular, breite_ab=0, anteil=(3, 1),
                                                         verbergen_unter=stammdaten_formular.BREITE_AB)
            self.formular.hide()
            lay.addWidget(self.liste_detail, 1)
        self.modell.modelReset.connect(self.zaehlen)
        self.zaehlen()

    def maschinen_ansicht(self, tabelle):
        """Maschinen: Tabelle (alle Werte in einer Zeile) oder Editor je Maschine (Standard)."""
        self.ansicht_stapel.setCurrentIndex(1 if tabelle else 0)
        if self.als_tabelle.isChecked() != bool(tabelle):
            self.als_tabelle.setChecked(bool(tabelle))

    def funktionen_anwenden(self):
        """Funktionen ein/aus: „Kennwerte aus Nachkalkulation …“ (Nachkalkulation) und die Spalten Teuerungszuschlag
        der Werkstoffe (Teuerung; eingetragene Zuschläge bleiben sichtbar)."""
        if getattr(self, "lernen_knopf", None) is not None:
            self.lernen_knopf.setVisible(funktionen.an("funktion_nachkalkulation"))
        if getattr(self, "erp_knopf", None) is not None:
            self.erp_knopf.setVisible(funktionen.an("funktion_erp_preise"))
        if self.t.name == "werkstoffe":
            an = funktionen.an("funktion_teuerung") or any(z.get("teuerung_wert") for z in self.modell.daten)
            for i, (art, f) in enumerate(self.modell.spalten):
                if art == "feld" and f.name.startswith("teuerung_"):
                    self.ansicht.setColumnHidden(i, not an)
            co2 = funktionen.an("funktion_co2") or any(z.get("co2_faktor") for z in self.modell.daten)
            for i, (art, f) in enumerate(self.modell.spalten):
                if art == "feld" and f.name == "co2_faktor":
                    self.ansicht.setColumnHidden(i, not co2)

    def doppelklick_setzen(self, aktion, tooltip):
        """Doppelklick auf eine Zeile ruft aktion(Zeile als dict) auf statt die Zelle zu bearbeiten (Tippen und F2
        bearbeiten weiter)."""
        self.ansicht.setEditTriggers(QAbstractItemView.EditKeyPressed | QAbstractItemView.AnyKeyPressed
                                     | QAbstractItemView.SelectedClicked)    # Klick in die gewählte Zeile
        self.ansicht.setToolTip(tooltip)
        self.ansicht.doubleClicked.connect(
            lambda i: aktion(self.modell.daten[self.filter.mapToSource(i).row()]) if i.isValid() else None)

    def zaehlen(self):
        if self.filter.fest is not None:
            spalte, wert = self.filter.fest
            zeilen = [r for r in range(len(self.modell.daten)) if self.modell.roh(r, spalte) == wert]
        else:
            zeilen = range(len(self.modell.daten))
        status = [str(self.modell.roh(r, self.pruefspalte)) if self.pruefspalte is not None else "" for r in zeilen]
        fehler = sum(1 for t in status if t.startswith("FEHLER"))
        warnung = sum(1 for t in status if t.startswith("WARNUNG"))
        teile = [f"{fehler} mit FEHLER"] * bool(fehler) + [f"{warnung} mit WARNUNG"] * bool(warnung)
        self.anzahl.setText(f"{len(status)} Zeilen" + "".join(", " + t for t in teile))
        if getattr(self, "richtwerte_knopf", None) is not None:       # Maschinen: Anzahl vorgeschlagener Richtwerte
            from . import richtwerte
            n = richtwerte.anzahl_vorschlaege(self.modell.daten, self.db.einstellung(richtwerte.MERKER))
            self.richtwerte_knopf.setText(f"Richtwerte aktualisieren ({n}) …" if n else "Richtwerte aktualisieren …")

    def fehler_filtern(self, an):
        """Nur Zeilen mit FEHLER oder WARNUNG zeigen (an) oder wieder alle."""
        self.filter.nur_auffaellig = self.pruefspalte if an else None
        self.filter.invalidateFilter()

    def neu_laden(self):
        self.modell.neu_laden()

    def nur(self, feld, wert):
        """Nur Zeilen mit feld = wert zeigen (None = alle); neue Zeilen bekommen den Wert."""
        spalte = next(i for i, (art, f) in enumerate(self.modell.spalten) if art == "feld" and f.name == feld)
        self.filter.fest = None if wert is None else (spalte, wert)
        self.vorgabe = {} if wert is None else {feld: wert}
        self.filter.invalidateFilter()
        self.zaehlen()

    def ausgewaehlt(self):
        """Zeile (dict) der aktuellen Auswahl oder None."""
        idx = self.ansicht.currentIndex()
        if not idx.isValid():
            return None
        return self.modell.daten[self.filter.mapToSource(idx).row()]

    def zeile_neu(self):
        from .admin_schutz_fenster import gesperrt_melden
        if gesperrt_melden(self):
            return
        self.suche.clear()
        try:
            r = self.modell.zeile_neu(self.vorgabe or None)
        except sqlite3.IntegrityError:
            self.meldung("Es gibt schon eine leere neue Zeile mit diesem Schlüssel – bitte zuerst ausfüllen.", fehler=True)
            return
        idx = self.filter.mapFromSource(self.modell.index(r, 0))
        self.ansicht.scrollTo(idx)
        self.ansicht.setCurrentIndex(idx)
        self.ansicht.edit(idx)

    def zeilen_loeschen(self):
        from .admin_schutz_fenster import gesperrt_melden
        if gesperrt_melden(self):
            return
        zeilen = sorted({self.filter.mapToSource(i).row() for i in self.ansicht.selectionModel().selectedIndexes()})
        if not zeilen:
            self.meldung("Bitte zuerst die Zeilen markieren, die gelöscht werden sollen.", fehler=True)
            return
        verweise = sum(self.db.verweise(self.t.name, self.modell.daten[r]["id"]) for r in zeilen)
        # Rückgängig statt Rückfrage (R1, Patrick 07.11.2026): die Zeilen kommen samt Werten und Kennung zurück
        ids = {self.modell.daten[r]["id"] for r in zeilen}
        alt = [z for z in self.db.zeilen(self.t.name, mit_uid=True) if z["id"] in ids]
        self.modell.zeilen_loeschen(zeilen)
        tabelle = self.t.name

        def zurueck():
            n = self.db.zeilen_zurueck(tabelle, alt)
            self.modell.neu_laden()
            self.meldung(f"{n} Zeile(n) in '{self.t.titel}' wiederhergestellt.")
        self.meldung(f"{len(zeilen)} Zeile(n) aus '{self.t.titel}' gelöscht."
                     + (f" {verweise} Zeile(n) in anderen Tabellen verweisen darauf und zeigen FEHLER." if verweise
                        else ""), aktion=("Rückgängig", zurueck))

    def kunden_exportieren(self, pfad=None):
        from .kunden_csv_dialog import csv_exportieren
        try:
            pfad = csv_exportieren(self, self.db, pfad)
        except OSError as e:
            self.meldung(f"CSV-Export: {fehler_text(e)}", fehler=True)
            return None
        if pfad:
            self.meldung(f"Kunden exportiert: {pfad}")
        return pfad

    def datenauskunft(self, kundennr=None, pfad=None):
        """Kunden → Datenauskunft (PDF) … (Vorschlag S3a). Ergebnis: Pfad oder None."""
        from PySide6.QtWidgets import QFileDialog
        from . import datenschutz
        kundennr = kundennr or (self.ausgewaehlt() or {}).get("kundennr")
        if not kundennr:
            self.meldung("Bitte zuerst einen Kunden wählen.", fehler=True)
            return None
        if pfad is None:
            vorschlag = str(Path.home() / f"Datenauskunft_{kundennr}.pdf")
            pfad, _ = QFileDialog.getSaveFileName(self, "Datenauskunft speichern", vorschlag, "PDF (*.pdf)")
            if not pfad:
                return None
        try:
            datenschutz.auskunft_pdf(pfad, datenschutz.auskunft(self.db, kundennr), self.db.einstellungen())
        except OSError as e:
            self.meldung(f"Datenauskunft: {fehler_text(e)}", fehler=True)
            return None
        self.meldung(f"Datenauskunft gespeichert: {pfad}")
        if not getattr(self.window(), "stumm", False):
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(pfad)))
        return pfad

    def teilekatalog(self, kundennr=None, zeigen=True):
        """Kunden → Teilekatalog … (Vorschlag F3a): Fenster mit allen Teilen des Kunden. zeigen=False: nur den Dialog
        bauen (Tests). Ergebnis: der Dialog oder None."""
        from . import teilekatalog
        from .tabelle_dialog import TabellenDialog
        z = self.ausgewaehlt() or {}
        kundennr = kundennr or z.get("kundennr")
        if not kundennr:
            self.meldung("Bitte zuerst einen Kunden wählen.", fehler=True)
            return None
        liste = teilekatalog.katalog(self.db, kundennr)
        zeilen = [[("" if r[n] is None else (zahl_als_text(r[n], 2) if n in ("preis", "laenge") else r[n]))
                   for _, n in teilekatalog.SPALTEN] for r in liste]
        d = TabellenDialog(self, f"Teilekatalog {kundennr} {z.get('name') or ''}".strip(),
                           f"{len(liste)} Teile aus allen Angeboten des Kunden (ohne abgelöste Fassungen). Preis = "
                           "letzter Preis je Stück aus den Staffelpreisen, Menge am nächsten an der angefragten.",
                           [t for t, _ in teilekatalog.SPALTEN], zeilen, rechts=(4, 5, 6, 10, 11),
                           knoepfe=[("CSV exportieren …", lambda m: self._katalog_csv(liste, kundennr)),
                                    ("Kundenpreisliste (CSV) …",
                                     lambda m: self._katalog_csv(liste, kundennr, preisliste=True)),
                                    ("Neues Angebot aus Auswahl", lambda m: self.katalog_angebot(
                                        kundennr, [liste[i] for i in m], d))])
        d.liste = liste
        if zeigen:
            d.exec()
        return d

    def _katalog_csv(self, liste, kundennr, pfad=None, preisliste=False):
        """Teilekatalog bzw. (preisliste, OFFER-006) Kundenpreisliste ohne interne Spalten als CSV speichern."""
        from PySide6.QtWidgets import QFileDialog
        from . import teilekatalog
        name = "Preisliste" if preisliste else "Teilekatalog"
        if pfad is None:
            pfad, _ = QFileDialog.getSaveFileName(self, f"{name} speichern",
                                                  str(Path.home() / f"{name}_{kundennr}.csv"), "CSV (*.csv)")
            if not pfad:
                return None
        try:
            Path(pfad).write_text(teilekatalog.preisliste_csv(liste) if preisliste else teilekatalog.csv_text(liste),
                                  encoding="utf-8-sig")
        except OSError as e:
            self.meldung(f"{name}: {fehler_text(e)}", fehler=True)
            return None
        self.meldung(f"{name} gespeichert: {pfad}")
        return pfad

    def katalog_angebot(self, kundennr, auswahl, dialog=None):
        """Neues Angebot für den Kunden mit den gewählten Katalog-Teilen (Positionen der neuesten Angebote werden
        kopiert, ohne Staffeln). Ergebnis: ID des neuen Angebots oder None."""
        from . import position_kopie, teilekatalog
        if not auswahl:
            self.meldung("Bitte im Teilekatalog Teile markieren.", fehler=True)
            return None
        if self.db.nur_lesen:
            self.meldung("Die Datendatei ist nur zum Lesen geöffnet.", fehler=True)
            return None
        f = self.window()
        i = self.db.angebot_neu(dict(kundennr=kundennr))
        seite = f.angebot_oeffnen(i)
        for quelle, ids in teilekatalog.nach_angebot(auswahl).items():
            pos = self.db.positionen(quelle)
            zeilen = [n for n, p in enumerate(pos) if p["id"] in ids]
            if position_kopie.einheiten(pos, zeilen):
                seite.positionen_uebernehmen(quelle, zeilen, staffeln=False)
        if hasattr(f, "angebote"):
            f.angebote.neu_laden()
        if dialog is not None:
            dialog.accept()
        self.meldung(f"Neues Angebot mit {len(auswahl)} Teilen aus dem Teilekatalog angelegt.")
        return i

    def anonymisieren(self, kundennr=None, alles=None):
        """Kunden → Anonymisieren … (nur Admin, Vorschlag S3a). alles: True/False = ohne Rückfrage (Tests).
        Ergebnis: dict wie datenschutz.anonymisieren oder None."""
        from . import datenschutz
        if not admin_schutz.ist_admin(self.db):
            self.meldung("Anonymisieren darf nur der Admin (Schloss oben in den Einstellungen).", fehler=True)
            return None
        z = self.ausgewaehlt() or {}
        kundennr = kundennr or z.get("kundennr")
        if not kundennr:
            self.meldung("Bitte zuerst einen Kunden wählen.", fehler=True)
            return None
        if alles is None:
            m = QMessageBox(QMessageBox.Warning, "Kunde anonymisieren",
                            f"Ansprechpartner, Telefon und Mail von {kundennr} {z.get('name') or ''} sowie die "
                            "Mail-Adressen im Versandverlauf seiner Angebote endgültig entfernen? Preise, Mengen und "
                            "Positionen bleiben für Auswertungen. Das lässt sich nicht rückgängig machen (nur über "
                            "eine Datensicherung).", QMessageBox.Yes | QMessageBox.Cancel, self)
            haken = QCheckBox("Auch Name und Anschrift (Privatperson)")
            m.setCheckBox(haken)
            if m.exec() != QMessageBox.Yes:
                return None
            alles = haken.isChecked()
        e = datenschutz.anonymisieren(self.db, kundennr, alles=alles)
        self.neu_laden()
        self.meldung(datenschutz.text(e))
        return e

    def kunden_importieren(self, pfad=None, bestaetigt=None, nur_neue=False):
        """CSV-Import mit Vorschau (kunden_csv_dialog). Ergebnis: (neu, geändert, Sicherung) oder None."""
        from .kunden_csv_dialog import csv_importieren
        try:
            _, erg = csv_importieren(self, self.db, pfad, bestaetigt, nur_neue)
        except (OSError, ValueError) as e:
            self.meldung(f"CSV-Import: {fehler_text(e)}", fehler=True)
            return None
        if erg and erg[2]:
            f = self.window()
            f.alles_neu_laden() if hasattr(f, "alles_neu_laden") else self.neu_laden()
            self.meldung(f"CSV-Import: {erg[0]} Kunden neu, {erg[1]} geändert. Sicherung vorher: {erg[2]}")
        return erg

    def erp_preise(self, pfad=None, **kw):
        """Materialpreise aus ERP-CSV (erp_preise_dialog.importieren). Ergebnis: das Fenster oder None."""
        from .erp_preise import ErpFehler
        from .erp_preise_dialog import importieren
        try:
            d = importieren(self, self.db, pfad, **kw)
        except (OSError, ErpFehler) as e:
            self.meldung(f"ERP-Preise: {e}", fehler=True)
            return None
        if d is not None:
            self.neu_laden()            # im Fenster angelegte Profile
        return d

    def rp_laden(self, pfade=None):
        """MegaCAD-Makros als RP-Profile einlesen (rp_dialog.makros_laden). Ergebnis: (neu, geändert, Meldungen)."""
        from .rp_dialog import makros_laden
        erg = makros_laden(self, self.db, pfade)
        if erg is None:
            return None
        neu, geaendert, meldungen = erg
        if neu or geaendert:
            f = self.window()
            f.alles_neu_laden() if hasattr(f, "alles_neu_laden") else self.neu_laden()
        text = f"RP-Profile: {neu} neu, {geaendert} geändert"
        if meldungen:
            text += f", {len(meldungen)} nicht übernommen ({'; '.join(meldungen[:3])}{' …' * (len(meldungen) > 3)})"
        self.meldung(text + ".", fehler=bool(meldungen) and not (neu or geaendert))
        return erg

    def rp_querschnitt(self, stumm=False):
        """Querschnitt des gewählten RP-Profils zeigen (rp_dialog.querschnitt_zeigen)."""
        from .rp_dialog import querschnitt_zeigen
        z = self.ausgewaehlt()
        return querschnitt_zeigen(self, (z or {}).get("profil_id", ""), stumm)

    def schweiss_richtwerte(self, bestaetigt=None):
        """Fehlende Richtwerte der Schweiß-Stammdaten eintragen (baugruppe.richtwerte_fehlend); vorhandene Zeilen
        bleiben, wie sie sind. bestaetigt: Antwort auf die Rückfrage (Tests). Ergebnis: Anzahl neuer Zeilen."""
        from . import baugruppe
        fehlt = baugruppe.richtwerte_fehlend(self.db.tabellen())
        n = sum(len(z) for z in fehlt.values())
        if not n:
            # Plan Schweißbaugruppe 10.11.2026, G3: Kennwerte auf dem alten Richtwert auf Wunsch staffeln
            alt = len(baugruppe.kennwerte_staffelbar(self.db.tabellen()))
            if alt and bestaetigt is None:
                self.meldung(f"Alle Richtwerte sind schon eingetragen. {alt} Kennwert(e) stehen noch unverändert auf "
                             "dem alten Richtwert (eine Abschmelzleistung für alle Nahtgrößen): kleine Nähte sind "
                             "damit zu schnell, dicke zu langsam gerechnet.",
                             aktion=("Nach Nahtgröße staffeln", self.schweiss_kennwerte_staffeln))
                return 0
            self.meldung("Alle Richtwerte sind schon eingetragen; vorhandene Zeilen werden nicht geändert.")
            return 0
        if bestaetigt is False:         # Tests: abgelehnt (früher Rückfrage, seit R2 Rückgängig)
            return 0
        neue = []
        for name in ("schweissverfahren", "schweiss_kennwerte", "schweiss_faktoren", "schweiss_regeln"):  # Verfahren zuerst
            for z in fehlt[name]:
                neue.append((name, self.db.neu(name, z)))
        f = self.window()
        laden = (lambda: f.alles_neu_laden()) if hasattr(f, "alles_neu_laden") else self.neu_laden
        laden()

        def zurueck():                  # R2: die neuen Zeilen wieder entfernen (Regeln zuerst)
            for name, i in reversed(neue):
                self.db.loeschen(name, [i])
            laden()
            self.meldung(f"Richtwerte entfernt: {len(neue)} Zeile(n).")
        self.meldung(f"Richtwerte geladen: {n} Zeile(n) neu (Status Richtwert, bitte prüfen), vorhandene unverändert.",
                     aktion=("Rückgängig", zurueck))
        return n

    def schweiss_kennwerte_staffeln(self):
        """Kennwerte auf dem alten Richtwert auf die Abschmelzleistung nach Nahtgröße umstellen (Plan Schweißbaugruppe
        10.11.2026, G3; baugruppe.kennwerte_staffelbar). Nur unveränderte Zeilen mit Status Richtwert. Ergebnis:
        Anzahl geänderter Zeilen."""
        from . import baugruppe
        liste = baugruppe.kennwerte_staffelbar(self.db.tabellen())
        if not liste:
            self.meldung("Keine Kennwerte auf dem alten Richtwert: nichts zu staffeln (geänderte und geprüfte Zeilen "
                         "bleiben, wie sie sind).")
            return 0
        alt = [(z["id"], z.get("min_m"), z.get("bemerkung")) for z, _, _ in liste]
        for z, min_m, bem in liste:
            self.db.aendern("schweiss_kennwerte", z["id"], "min_m", min_m)
            self.db.aendern("schweiss_kennwerte", z["id"], "bemerkung", bem)
        f = self.window()
        laden = (lambda: f.alles_neu_laden()) if hasattr(f, "alles_neu_laden") else self.neu_laden
        laden()

        def zurueck():
            for i, min_m, bem in alt:
                self.db.aendern("schweiss_kennwerte", i, "min_m", min_m)
                self.db.aendern("schweiss_kennwerte", i, "bemerkung", bem)
            laden()
            self.meldung(f"Staffel zurückgenommen: {len(alt)} Kennwert(e) wieder auf dem alten Richtwert.")
        self.meldung(f"{len(liste)} Kennwert(e) nach Nahtgröße gestaffelt (Status Richtwert, bitte prüfen); geänderte "
                     "und geprüfte Zeilen unverändert.", aktion=("Rückgängig", zurueck))
        return len(liste)

    def kundenwert(self, dialog=None):
        """Fenster Kundenwert (kundenwert_dialog); dialog(d) statt exec (Tests)."""
        from .kundenwert_dialog import KundenwertDialog
        d = KundenwertDialog(self, self.db)
        dialog(d) if dialog else d.exec()
        return d

    def kalibrieren(self, dialog=None):
        """Fenster Schneiddaten aus Nachkalkulation kalibrieren (kalibrierung_dialog); dialog(d) statt exec (Tests)."""
        from .kalibrierung_dialog import KalibrierDialog
        d = KalibrierDialog(self, self.db)
        dialog(d) if dialog else d.exec()
        if d.geaendert:
            f = self.window()
            f.alles_neu_laden() if hasattr(f, "alles_neu_laden") else self.neu_laden()
        return d

    def kennwerte_lernen(self, dialog=None):
        """Fenster Kennwerte aus der Nachkalkulation (kennwerte_dialog); dialog(d) statt exec (Tests)."""
        from .kennwerte_dialog import KennwerteDialog
        d = KennwerteDialog(self, self.db)
        dialog(d) if dialog else d.exec()
        if d.geaendert:
            f = self.window()
            f.alles_neu_laden() if hasattr(f, "alles_neu_laden") else self.neu_laden()
        return d

    def stammdaten_pruefen(self, zeigen=True):
        """Stammdaten-Prüfung über Zeilen hinweg (QA-005, stammdaten_pruefung.py); zeigen=False nur die Meldungen
        (Tests). Warnungen lassen sich im Fenster quittieren, FEHLER nicht."""
        from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHeaderView, QTableWidget,
                                       QTableWidgetItem, QVBoxLayout)
        from . import stammdaten_pruefung as sp
        meldungen = sp.pruefen_db(self.db)
        if not zeigen:
            return meldungen
        d = QDialog(self)
        d.setWindowTitle("Stammdaten prüfen")
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel("FEHLER machen die Rechnung unmöglich oder sicher falsch, WARNUNG ist auffällig und kann "
                             "gewollt sein (Quittieren blendet sie aus). Geändert wird nichts."
                             if meldungen else "Keine Auffälligkeiten in Schneiddaten, Preisen und Stundensätzen."))
        t = QTableWidget(len(meldungen), 3)
        t.setHorizontalHeaderLabels(["Stufe", "Tabelle", "Meldung"])
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        for r, m in enumerate(meldungen):
            for c, w in enumerate((m["stufe"], m["tabelle"], m["text"])):
                t.setItem(r, c, QTableWidgetItem(w))
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        t.setMinimumWidth(820)
        if not meldungen:  # nur ausblenden (geister.py)
            t.hide()
        lay.addWidget(t)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        quitt = knoepfe.addButton("Warnung quittieren", QDialogButtonBox.ActionRole)

        def _quitt():
            r = t.currentRow()
            if 0 <= r < len(meldungen) and meldungen[r]["stufe"] == sp.WARNUNG and not self.db.nur_lesen:
                sp.quittieren(self.db, meldungen[r]["schluessel"])
                t.hideRow(r)
        quitt.clicked.connect(_quitt)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        d.exec()
        return meldungen

    def preisverlauf(self, zeigen=True):
        """MAT-008 (Roadmap Phase 2): Fenster Preisverlauf, vorgewählt die markierte Zeile; zeigen=False: nur der
        Dialog (Tests)."""
        from .preisverlauf import ART_LIEFERLAENGE, ART_PREIS, ART_TONNE
        from .preisverlauf_dialog import PreisverlaufDialog
        reihen = sorted({self.filter.mapToSource(i).row() for i in self.ansicht.selectionModel().selectedIndexes()})
        z = self.modell.daten[reihen[0]] if reihen and self.modell.daten else None
        auswahl = None
        if z is not None:
            t = self.t.name
            laenge = float(z["laenge"]) if t == "lieferlaengen" and z.get("laenge") is not None else None
            auswahl = ({"preise": ART_PREIS, "lieferlaengen": ART_LIEFERLAENGE}.get(t, ART_TONNE),
                       z.get("profil_id") if t != "werkstoffe" else None, z.get("werkstoff_id"), laenge)
        d = PreisverlaufDialog(self.db, self, auswahl)
        if zeigen:
            d.exec()
        return d

    def onlinepreise_stammdaten(self, zeigen=True):
        """Online-Preise für die markierte Zeile der Stammdaten Preise."""
        reihen = sorted({self.filter.mapToSource(i).row() for i in self.ansicht.selectionModel().selectedIndexes()})
        z = self.modell.daten[reihen[0]] if reihen and self.modell.daten else {}
        from .onlinepreise_dialog import OnlinePreiseDialog
        d = OnlinePreiseDialog(self.db, self, dict(profil_id=z.get("profil_id"), werkstoff_id=z.get("werkstoff_id"),
                                                   stangenlaenge=z.get("lieferlaenge")))
        if zeigen:
            d.exec()
            if d.uebernommen:
                self.neu_laden()
        return d

    def merkmal_regeln(self, zeigen=True):
        """GEO-009 (Roadmap Phase 2): alle Merkmal-Regeln (merkmal_regeln.liste) in einer Tabelle, filterbar nach
        Quelle; zeigen=False nur die Liste (Tests). Geändert wird jede Regel an ihrer Stelle."""
        from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHeaderView,
                                       QTableWidget, QTableWidgetItem, QVBoxLayout)
        from . import merkmal_regeln as mr
        regeln = mr.liste(self.db.tabellen())
        if not zeigen:
            return regeln
        d = QDialog(self)
        d.setWindowTitle("Alle Merkmal-Regeln")
        lay = QVBoxLayout(d)
        n = mr.zaehlen(regeln)
        kopf = QLabel("Was ein Merkmal des Teils auslöst – " + ", ".join(
            f"{q}: {a} von {g} aktiv" for q, (a, g) in n.items() if g) + ". Ändern an der Stelle der Regel "
            "(Stammdaten der Quelle); diese Übersicht ändert nichts.")
        kopf.setWordWrap(True)
        lay.addWidget(kopf)
        wahl = QComboBox()
        wahl.addItems(["Alle Quellen"] + list(mr.QUELLEN))
        lay.addWidget(wahl)
        t = QTableWidget(len(regeln), len(mr.SPALTEN))
        t.setHorizontalHeaderLabels(list(mr.SPALTEN))
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        for r, x in enumerate(regeln):
            for c, w in enumerate((x["quelle"], x["regel"], x["wenn"], x["dann"], x["wie"],
                                   "ja" if x["aktiv"] else "nein")):
                t.setItem(r, c, QTableWidgetItem(str(w)))
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        t.setColumnWidth(0, 130)
        t.setColumnWidth(1, 150)
        t.setColumnWidth(3, 200)
        t.setMinimumWidth(900)
        t.setMinimumHeight(420)

        def filtern(i):
            for r, x in enumerate(regeln):
                t.setRowHidden(r, i > 0 and x["quelle"] != mr.QUELLEN[i - 1])
        wahl.currentIndexChanged.connect(filtern)
        lay.addWidget(t)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        d.tabelle, d.wahl = t, wahl
        d.exec()
        return regeln

    def grundwerte_pruefen(self, zeigen=True):
        """Grundwerte-Check (Prüfung Kalkulationsbasis 1 und 5): Liste der leeren Grundwerte und Doppelzählungen;
        zeigen=False nur die Punkte (Tests). Ergebnis [(Art, Bereich, Text)]."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QHeaderView, QTableWidget, QTableWidgetItem, QVBoxLayout
        from . import grundwerte
        punkte = grundwerte.punkte(self.db.kontext(), self.db.tabellen(), self.db.einstellungen())
        if not zeigen:
            return punkte
        d = QDialog(self)
        d.setWindowTitle("Grundwerte prüfen")
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel("Leere Grundwerte rechnen nicht mit, doppelte Zuschläge zählen zweimal. Geändert wird "
                             "nichts; die Werte trägst du in den Stammdaten bzw. Einstellungen ein."
                             if punkte else "Alle geprüften Grundwerte sind eingetragen, nichts zählt doppelt."))
        if punkte:
            t = QTableWidget(len(punkte), 3)
            t.setHorizontalHeaderLabels(["Art", "Bereich", "Hinweis"])
            for r, zeile in enumerate(punkte):
                for c, w in enumerate(zeile):
                    t.setItem(r, c, QTableWidgetItem(w))
            t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
            t.setWordWrap(True)
            t.resizeRowsToContents()
            t.setMinimumWidth(820)
            lay.addWidget(t)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        d.exec()
        return punkte

    def richtwerte_aktualisieren(self, auswahl=None):
        """Fenster „Richtwerte aktualisieren“: Vergleich aktueller Wert ↔ Richtwert je Maschine und Feld
        (richtwerte.vergleich), angehakt nur nicht selbst geänderte Werte; auswahl ohne Fenster (Tests):
        "vorschlag" = die vorgeschlagenen Zeilen, sonst [(maschinen_id, feld)]. Ergebnis Anzahl geänderter Werte."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHeaderView, QTableWidget, QTableWidgetItem,
                                       QVBoxLayout)
        from . import richtwerte
        if self.modell.admin_gesperrt:
            self.meldung("Richtwerte ändern darf nur ein Admin.")
            return 0
        zeilen = richtwerte.vergleich(self.db.zeilen("maschinen"), self.db.einstellung(richtwerte.MERKER))
        if auswahl is not None:
            wahl = [v for v in zeilen if (v["vorschlag"] if auswahl == "vorschlag"
                                          else (v["maschinen_id"], v["feld"]) in set(auswahl))]
        else:
            d = QDialog(self)
            d.setWindowTitle("Richtwerte aktualisieren")
            d.resize(1100, 640)
            lay = QVBoxLayout(d)
            vor = sum(1 for v in zeilen if v["vorschlag"])
            lay.addWidget(QLabel(
                ("Alle Werte stimmen mit den Richtwerten überein." if not zeilen else
                 f"{len(zeilen)} Werte weichen von den Richtwerten ab, {vor} davon sind vorgeschlagen (leer oder vom "
                 "Programm eingetragen). Eigene Werte bleiben, solange du sie nicht anhakst. Übernehmen ändert nur "
                 "neue Kalkulationen; festgeschriebene Angebote rechnen wie bisher.")))
            t = QTableWidget(len(zeilen), 7)
            t.setHorizontalHeaderLabels(["Übernehmen", "Maschine", "Gruppe", "Wert", "Aktuell", "Richtwert",
                                         "Art / Quelle"])
            for r, v in enumerate(zeilen):
                h = QTableWidgetItem()
                h.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                h.setCheckState(Qt.Checked if v["vorschlag"] else Qt.Unchecked)
                t.setItem(r, 0, h)
                for c, w in enumerate((v["maschinen_id"], v["gruppe"], v["titel"], richtwerte.text(v["aktuell"]),
                                       richtwerte.text(v["richtwert"]), f"{v['art']} · {v['quelle']}"), 1):
                    it = QTableWidgetItem(str(w))
                    it.setFlags(Qt.ItemIsEnabled)
                    t.setItem(r, c, it)
            t.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
            t.resizeColumnsToContents()
            lay.addWidget(t, 1)
            knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            knoepfe.button(QDialogButtonBox.Ok).setText("Angehakte übernehmen")
            knoepfe.button(QDialogButtonBox.Ok).setEnabled(bool(zeilen))
            knoepfe.button(QDialogButtonBox.Cancel).setText("Abbrechen")
            knoepfe.accepted.connect(d.accept)
            knoepfe.rejected.connect(d.reject)
            lay.addWidget(knoepfe)
            self._richtwerte_fenster = d
            if d.exec() != QDialog.Accepted:
                return 0
            wahl = [v for r, v in enumerate(zeilen) if t.item(r, 0).checkState() == Qt.Checked]
        n = richtwerte.uebernehmen(self.db, wahl)
        if n:
            self.neu_laden()
            self.meldung(f"{n} Richtwerte übernommen (gilt für neue Kalkulationen).")
        return n

    def stundensatz_ermitteln(self, werte=None, zeile=None):
        """Dialog „Stundensatz ermitteln …“ für die markierte Maschine (sonst die erste); werte = {Feld: Wert} ohne
        Dialog (Tests). Speichert die Werte, satz_art = ermittelt und den Satz; Ergebnis die Werte oder None."""
        from . import stundensatz_dialog
        if zeile is None:
            reihen = sorted({self.filter.mapToSource(i).row() for i in self.ansicht.selectionModel().selectedIndexes()})
            if not reihen and not self.modell.daten:
                return None
            zeile = self.modell.daten[reihen[0] if reihen else 0]
        if werte is None:
            werte = stundensatz_dialog.dialog_zeigen(self, zeile, self.db.einstellungen())
            if werte is None:
                return None
        for n, w in werte.items():
            self.db.aendern("maschinen", zeile["id"], n, w)
        self.neu_laden()
        self.meldung(f"Stundensatz {zeile.get('maschinen_id')}: {zahl_als_text(werte['stundensatz'], 2)} €/h "
                     "ermittelt (gilt für neue Angebote).")
        return werte

    def maschine_speichern(self, pfad=None, zeile=None):
        """MACH-009: markierte Maschine (sonst die erste) samt Schneiddaten als Datei (maschinen_datei); pfad ohne
        Dialog (Tests). Ergebnis: Pfad oder None."""
        from PySide6.QtWidgets import QFileDialog
        from . import maschinen_datei as md
        if zeile is None:
            reihen = sorted({self.filter.mapToSource(i).row() for i in self.ansicht.selectionModel().selectedIndexes()})
            if not self.modell.daten:
                return None
            zeile = self.modell.daten[reihen[0] if reihen else 0]
        mid = zeile.get("maschinen_id")
        if not mid:
            return None
        if pfad is None:
            pfad, _ = QFileDialog.getSaveFileName(self, "Maschine speichern", f"{mid}{md.ENDUNG}",
                                                  f"Maschinendatei (*{md.ENDUNG})")
            if not pfad:
                return None
        try:
            n = md.exportieren(self.db, mid, pfad)
        except (OSError, ValueError) as e:
            self.meldung(f"Maschine speichern: {fehler_text(e)}", fehler=True)
            return None
        self.meldung(f"Maschine {mid} mit {n} Schneiddaten gespeichert: {pfad}")
        return Path(pfad)

    def maschine_einlesen(self, pfad=None, neue_id=None, ersetzen=None):
        """MACH-009: Maschine aus einer Datei eintragen; gibt es die ID schon, fragt das Programm: neue ID oder
        ersetzen (neue_id/ersetzen ohne Dialog, Tests). Ergebnis wie maschinen_datei.importieren oder None."""
        from PySide6.QtWidgets import QFileDialog, QInputDialog
        from . import maschinen_datei as md
        if pfad is None:
            pfad, _ = QFileDialog.getOpenFileName(self, "Maschine einlesen", "", f"Maschinendatei (*{md.ENDUNG})")
            if not pfad:
                return None
        try:
            d = md.lesen(pfad)
            mid = d["maschine"]["maschinen_id"]
            if md.vorhanden(self.db, neue_id or mid) and not ersetzen:
                if neue_id is not None or ersetzen is not None:
                    raise ValueError(f"Die Maschine '{neue_id or mid}' gibt es schon.")
                box = QMessageBox(QMessageBox.Question, "Maschine einlesen",
                                  f"Die Maschine „{mid}“ gibt es schon.\n\nUnter einer neuen Maschinen-ID anlegen "
                                  "oder die vorhandene samt ihrer Schneiddaten ersetzen?", parent=self)
                neu_k = box.addButton("Neue Maschinen-ID …", QMessageBox.AcceptRole)
                ers_k = box.addButton("Ersetzen", QMessageBox.DestructiveRole)
                box.addButton("Abbrechen", QMessageBox.RejectRole)
                box.exec()
                if box.clickedButton() is ers_k:
                    ersetzen = True
                elif box.clickedButton() is neu_k:
                    neue_id, ok = QInputDialog.getText(self, "Maschine einlesen", "Neue Maschinen-ID:",
                                                       text=f"{mid} (2)")
                    if not ok or not neue_id.strip():
                        return None
                else:
                    return None
            erg = md.importieren(self.db, d, neue_id=neue_id, ersetzen=bool(ersetzen))
        except (OSError, ValueError) as e:
            self.meldung(f"Maschine einlesen: {fehler_text(e)}", fehler=True)
            return None
        f = self.window()
        f.alles_neu_laden() if hasattr(f, "alles_neu_laden") else self.neu_laden()
        self.meldung(f"Maschine {erg['maschinen_id']} {'ersetzt' if erg['ersetzt'] else 'neu angelegt'} mit "
                     f"{erg['schneiddaten']} Schneiddaten" + (f" (nicht übernommen: {', '.join(erg['weggelassen'])})"
                                                               if erg["weggelassen"] else "")
                     + (f". Sicherung vorher: {erg['sicherung']}" if erg["sicherung"] else ""))
        return erg

    def schneiddaten_zuruecksetzen(self, wahl=None):
        """Schneiddaten auf die mitgelieferten Standardwerte zurücksetzen (schneiddaten_standard.StandardDialog: alle
        Maschinen mit Richtwerten, eine Maschine oder die markierten Zeilen, mit Vorschau und Rückfrage; vorher
        Datensicherung). wahl = dict(maschinen, ids, eigene_behalten) ohne Dialog (Tests). Ergebnis wie
        Datenbank.schneiddaten_standard_setzen oder None."""
        if wahl is None:
            markiert = [self.modell.daten[r]["id"] for r in
                        sorted({self.filter.mapToSource(i).row() for i in self.ansicht.selectionModel().selectedIndexes()})]
            wahl = schneiddaten_standard.dialog_zeigen(self, self.modell.daten, markiert)
            if wahl is None:
                return None
        try:
            r = self.db.schneiddaten_standard_setzen(**wahl)
        except OSError as e:
            self.meldung(f"Zurücksetzen abgebrochen, Datensicherung nicht möglich: {fehler_text(e)}", fehler=True)
            return None
        self.neu_laden()
        self.meldung(f"Schneiddaten auf Standard zurückgesetzt: {r['geaendert']} Zeile(n) geändert, {r['weg']} "
                     f"entfernt, {r['neu']} ergänzt" + (f"; Sicherung {Path(r['pfad']).name}." if r["pfad"] else "."))
        return r


class MehrzeiligEingabe(QPlainTextEdit):
    fertig = Signal()

    def focusOutEvent(self, ereignis):
        super().focusOutEvent(ereignis)
        self.fertig.emit()


def logo_aus_datei(pfad, groesste=1200):
    """Bilddatei (PNG, JPG, BMP …) als Base64-PNG für die Einstellung 'logo', auf höchstens `groesste` Pixel
    verkleinert. ValueError, wenn die Datei kein lesbares Bild ist."""
    bild = QImage(str(pfad))
    if bild.isNull():
        raise ValueError(f"{Path(pfad).name} ist kein lesbares Bild (PNG oder JPG wählen).")
    if max(bild.width(), bild.height()) > groesste:
        bild = bild.scaled(groesste, groesste, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    roh = QByteArray()
    puffer = QBuffer(roh)
    puffer.open(QBuffer.WriteOnly)
    bild.save(puffer, "PNG")
    return bytes(roh.toBase64()).decode("ascii")


class LogoEingabe(QWidget):
    """Einstellung 'bild': Vorschau, 'Bild wählen …' und 'Entfernen'. geaendert(daten) mit Base64-PNG oder ''."""
    geaendert = Signal(str)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.vorschau = QLabel("kein Logo")
        self.vorschau.setFixedSize(160, 60)
        self.vorschau.setAlignment(Qt.AlignCenter)
        self.vorschau.setStyleSheet("border: 1px solid #BFBFBF; background: white;")
        waehlen, weg = QPushButton("Bild wählen …"), QPushButton("Entfernen")
        waehlen.clicked.connect(self._waehlen)
        weg.clicked.connect(lambda: self._setzen(""))
        for w in (self.vorschau, waehlen, weg):
            lay.addWidget(w)
        lay.addStretch(1)

    def anzeigen(self, daten):
        bild = QPixmap()
        if daten and bild.loadFromData(QByteArray.fromBase64(daten.encode("ascii"))):
            self.vorschau.setPixmap(bild.scaled(156, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.vorschau.clear()
            self.vorschau.setText("kein Logo")

    def _waehlen(self):
        from PySide6.QtWidgets import QFileDialog
        pfad, _ = QFileDialog.getOpenFileName(self, "Firmenlogo wählen", "", "Bilder (*.png *.jpg *.jpeg *.bmp *.gif)")
        if not pfad:
            return
        try:
            self._setzen(logo_aus_datei(pfad))
        except ValueError as fehler:
            bausteine.warnen(self, "Firmenlogo", str(fehler))

    def _setzen(self, daten):
        self.anzeigen(daten)
        self.geaendert.emit(daten)


class PasswortEingabe(QWidget):
    """Einstellung 'passwort': gespeichert ist nur der Hash (passwort.py), das Feld bleibt deshalb leer. Ein neu
    eingegebenes Passwort ersetzt das alte, 'Entfernen' = ohne Passwort. geaendert(text) mit dem neuen Passwort oder ''."""
    geaendert = Signal(str)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.feld = QLineEdit()
        self.feld.setEchoMode(QLineEdit.Password)
        self.feld.editingFinished.connect(self._neu)
        self.weg = QPushButton("Entfernen")
        self.weg.clicked.connect(lambda: self.geaendert.emit(""))
        lay.addWidget(self.feld, 1)
        lay.addWidget(self.weg)

    frei = False            # nur mit Admin-Rechten änderbar (Freigabe 25.10.2026, freigeben())

    def anzeigen(self, gesetzt):
        self.gesetzt = bool(gesetzt)
        self.feld.clear()
        self.feld.setPlaceholderText("gesetzt – zum Ändern neu eingeben" if gesetzt else "ohne Passwort")
        # nie schmaler als der Hinweis (zweispaltige Einstellungen mit breiter Schrift: Feld war 39 px, 11.11.2026)
        self.feld.setMinimumWidth(min(300, self.feld.fontMetrics().horizontalAdvance(self.feld.placeholderText()) + 20))
        self.weg.setEnabled(self.frei and self.gesetzt)

    def freigeben(self, an):
        """Setzen, Ändern und Entfernen nur mit Admin-Rechten (Admin-Lizenz und Admin-Passwort in dieser Sitzung)."""
        self.frei = bool(an)
        self.feld.setEnabled(self.frei)
        self.weg.setEnabled(self.frei and getattr(self, "gesetzt", False))
        tipp = "" if self.frei else "Ändern nur mit Admin-Rechten (Admin-Lizenz, Hilfe → Lizenz …)"
        self.feld.setToolTip(tipp)
        if tipp:
            self.weg.setToolTip(tipp)
        else:
            self.weg.setToolTip("Einstellungen ohne Passwort öffnen (ohne Admin-Lizenz-Passwort auch keine "
                                "Admin-Abfrage beim Start)")

    def _neu(self):
        text = self.feld.text()
        self.feld.clear()
        if text and self.frei:
            self.geaendert.emit(text)


class OrdnerEingabe(QWidget):
    """Einstellung 'ordner': Pfad, 'Ordner wählen …' und 'Leeren'. geaendert(pfad) mit dem Ordner oder ''."""
    geaendert = Signal(str)

    def __init__(self, titel, beschriftung=""):
        super().__init__()
        self.titel = titel
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.pfad = QLineEdit()
        import re
        leer = re.search(r"\(leer = ([^)]+)\)", beschriftung or "")   # „(leer = Unterordner 'Auslastung' …)“
        self.pfad.setPlaceholderText(leer.group(1) if leer else "zuletzt benutzter Ordner")
        self.pfad.editingFinished.connect(lambda: self.geaendert.emit(self.pfad.text().strip()))
        waehlen, weg = QPushButton("Ordner wählen …"), QPushButton("Leeren")
        self.waehlen, self.weg = waehlen, weg
        waehlen.clicked.connect(self._waehlen)
        weg.clicked.connect(lambda: self._setzen(""))
        lay.addWidget(self.pfad, 1)
        lay.addWidget(waehlen)
        lay.addWidget(weg)

    def anzeigen(self, pfad):
        self.pfad.setText(pfad or "")

    def _waehlen(self):
        from PySide6.QtWidgets import QFileDialog
        pfad = QFileDialog.getExistingDirectory(self, self.titel, self.pfad.text().strip())
        if pfad:
            self._setzen(str(Path(pfad)))

    def _setzen(self, pfad):
        self.anzeigen(pfad)
        self.geaendert.emit(pfad)


class EinstellungenSeite(QScrollArea):
    """Einstellungen als Formular; gruppen = nur diese Gruppen, ohne = diese Gruppen nicht (je Gruppe eine Karte),
    oder seite = eine Seite aus einstellungen_ordnung.SEITEN (je Abschnitt eine Karte, Expertenabschnitte eingeklappt).
    Ab ZWEI_SPALTEN px Breite stehen die Karten in zwei Spalten (auf die kürzere Spalte verteilt)."""
    ZWEI_SPALTEN = 1150
    TEILEN_AB, LANG = 1000, 8      # U6: ab dieser Breite lange Karten (ab LANG Zeilen) in zwei Zeilenspalten
    BREITE_ZAHL, BREITE_TEXT, BREITE_TITEL = 160, 380, 300

    admin = False           # Admin-Rechte: nur dann ist das Passwort der Einstellungen änderbar (admin_setzen)
    gesperrte = frozenset()     # Admin-Schutz: diese Einstellungen grau (schutz_setzen)
    schluessel = "vorgaben"     # Navigation der Einstellungen (einstellungen_nav.GRUPPEN)
    ebene = "experte"           # angezeigte Ebene (einstellungen_ordnung.EBENEN); die Navigation setzt sie

    # Generalüberholung 24.11.2026 (Paket 2): mit spaet=True baut die Seite ihre Felder erst, wenn sie zum ersten Mal
    # gezeigt wird oder jemand ihre Felder braucht (felder, boxen …). Das Hauptfenster hat 29 Seiten mit über 400
    # Feldern; bis 0.9.472 entstanden alle beim Start, obwohl meist keine einzige geöffnet wird.
    _SPAET = frozenset(("felder", "wert_schalter", "boxen", "zeilen", "_formulare", "sterne", "zurueck", "kopf",
                        "warnung", "hinweis", "spalten", "_spalten_lay", "zweispaltig", "geteilt", "profil_3d",
                        "_titel_label", "nur_geaenderte"))

    def __init__(self, db, meldung, gruppen=None, ohne=(), seite=None, spaet=False):
        super().__init__()
        self.db, self.meldung = db, meldung
        self.seite = seite
        if seite is not None:       # Plan „Einstellungen aufräumen“: eine Seite je Thema, Karten = Abschnitte
            self.schluessel, self.titel = seite.schluessel, seite.titel
            abschnitte = [(a.titel, [EINSTELLUNG[n] for n in a.namen], a.experte) for a in seite.abschnitte]
        else:
            abschnitte = []
            for e in EINSTELLUNGEN:
                if (gruppen is None or e.gruppe in gruppen) and e.gruppe not in ohne:
                    if not abschnitte or abschnitte[-1][0] != e.gruppe:
                        abschnitte.append((e.gruppe, [], False))
                    abschnitte[-1][1].append(e)
        self.liste = [e for _, liste, _ in abschnitte for e in liste]
        self.setWidgetResizable(True)
        self._suche = ""
        self._abschnitte = abschnitte
        self._gebaut = False
        if not spaet:
            self._bauen()

    def __getattr__(self, name):
        # nur für die Teile, die erst _bauen anlegt: beim ersten Zugriff die Seite bauen
        if name in EinstellungenSeite._SPAET and not self.__dict__.get("_gebaut", True):
            self._bauen()
            return getattr(self, name)
        raise AttributeError(f"{type(self).__name__!r} hat kein Attribut {name!r}")

    @property
    def gebaut(self):
        return self._gebaut

    def showEvent(self, e):
        if not self._gebaut:
            self._bauen()
            self._stufe_anwenden()
        super().showEvent(e)

    def _bauen(self):
        from . import einstellungen_ordnung as ordnung
        self._gebaut = True
        seite, abschnitte = self.seite, self._abschnitte
        innen = QWidget()
        aussen = QVBoxLayout(innen)
        if seite is not None and seite.hinweis:
            self.hinweis = QLabel(seite.hinweis)
            self.hinweis.setWordWrap(True)
            self.hinweis.setObjectName("nebentext")
            aussen.addWidget(self.hinweis)
        self.kopf = None
        self.nur_geaenderte = None
        self._zustaende = {}
        if seite is not None and getattr(seite, "schluessel", "") != "e_favoriten":
            aussen.addLayout(self._kopf_bauen())
        # Plausibilitätsprüfung (19.11.2026): Warnungen zu den Werten dieser Seite
        self.warnung = QLabel("")
        self.warnung.setWordWrap(True)
        self.warnung.setObjectName("einstellungen_warnung")
        stil.flaeche(self.warnung, "warn")
        self.warnung.hide()
        aussen.addWidget(self.warnung)
        lay = QHBoxLayout()
        aussen.addLayout(lay, 1)
        self._spalten_lay = lay
        self.spalten = [QVBoxLayout(), QVBoxLayout()]
        for sp in self.spalten:
            sp.setSpacing(10)
            lay.addLayout(sp, 1)
        self.felder = {}
        self.wert_schalter = {}     # Name -> Schalter vor einem Wert mit „0 = aus“ (einstellungen_ordnung.WERT_SCHALTER)
        self.boxen = []
        self.zeilen = []            # (Einstellung, Formular, Zeile, Karte) für die Suche (filtern)
        self._titel_label = {}      # Name -> (Bezeichnung links, Tooltip ohne Zustand) für zustand_zeigen (UI 3.0 U7)
        self._formulare = {}        # id(Karte) -> (Formular links, rechts, [(Einstellung, Titel, Eingabe)])
        self._box_ebene = {}        # id(Karte) -> Ebene des Abschnitts (26.11.2026)
        lokal = ordnung.lokal() if seite is not None and seite.schluessel not in ("e_arbeitsplatz", "e_navigation",
                                                                                  "e_kanten3d", "e_arbeitsplatz_server") \
            else ()
        for titel_karte, liste, experte in abschnitte:
            box = QGroupBox(f"{titel_karte} (Experte)" if experte else titel_karte)
            # zwei Formulare nebeneinander: lange Karten (Funktionen …) teilen ihre Zeilen auf breiten Seiten (U6)
            hl = QHBoxLayout(box)
            form, form2 = QFormLayout(), QFormLayout()
            for fo in (form, form2):
                fo.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                # Abstände wie ein eigenes Formular der Karte (sonst erbt es die 24 px zwischen den Hälften)
                fo.setHorizontalSpacing(box.style().pixelMetric(QStyle.PM_LayoutHorizontalSpacing))
                fo.setVerticalSpacing(box.style().pixelMetric(QStyle.PM_LayoutVerticalSpacing))
                hl.addLayout(fo, 1 if fo is form else 0)        # rechts erst geteilt (teilen)
                hl.setAlignment(fo, Qt.AlignTop)     # Zeilen nicht auseinanderziehen, wenn die andere Hälfte höher ist
            hl.setSpacing(0)
            self._formulare[id(box)] = (form, form2, [])
            self.boxen.append(box)
            self._box_ebene[id(box)] = ordnung.abschnitt_ebene(self.schluessel, titel_karte, experte) \
                if seite is not None else ordnung.EXPERTE
            for e in liste:
                w = feld = self._eingabe(e)
                self.felder[e.name] = feld
                text = self._kurztitel(e, feld, ordnung.kurztitel(e) if seite is not None else e.titel)
                if seite is not None and e.name in ordnung.WERT_SCHALTER:     # Schalter vor dem Wert
                    w = self._mit_schalter(e, feld)
                w = self._mit_knoepfen(e, w)    # Favorit und Standard (19.11.2026)
                if e.name in lokal:
                    text += " · nur dieser Arbeitsplatz"
                titel = QLabel(text)
                titel.setToolTip(einstellungen_extras.beschreibung(e))
                f = funktionen.SCHALTER.get(e.name)
                if f is not None:           # Seite Funktionen: was beim Ausschalten verschwindet
                    titel.setText(f"{text}<br><span style='color:{design.TEXT_GRAU}'>{f.text}</span>")
                    titel.setToolTip(f.text)
                titel.setWordWrap(True)
                titel.setFixedWidth(self.BREITE_TITEL)
                self._titel_label[e.name] = (titel, titel.toolTip())
                self.zeilen.append((e, form, form.rowCount(), box))
                self._formulare[id(box)][2].append((e, titel, w))
                form.addRow(titel, w)
            if experte:             # eingeklappt; Haken in der Kartenüberschrift klappt auf
                box.setCheckable(True)
                box.setChecked(False)
                box.setToolTip("Selten geänderte Werte: Haken setzen zum Aufklappen")
                box.toggled.connect(lambda an, box=box: self._experte(box, an))
                self._experte(box, False)
        if "step_cache" in self.felder:
            knopf = QPushButton("Zwischenspeicher leeren")
            knopf.setToolTip("Gemerkte Messungen löschen: der nächste STEP-Import misst alle Dateien neu")
            knopf.clicked.connect(self._step_cache_leeren)
            knopf.setMaximumWidth(self.BREITE_ZAHL + 60)
            box = next(b for e, _, _, b in self.zeilen if e.name == "step_cache")
            leer = QLabel("")
            self._formulare[id(box)][2].append((None, leer, knopf))
            self._formulare[id(box)][0].addRow(leer, knopf)
        if "ansicht3d_material" in self.felder:     # V7 (19.11.2026): Profile, Export/Import, Selbsttest der 3D-Ansicht
            self._profil_zeile()
        self.zweispaltig = None
        self.geteilt = False
        self._anordnen(False)
        self.setWidget(innen)
        self.neu_laden()
        self.filtern(self._suche)   # Suche bzw. Ebene galt schon, bevor die Seite gebaut war

    def _mit_knoepfen(self, e, w):
        """Rechts neben dem Wert: ☆/★ Favorit und ↺ Standard (nur sichtbar, wenn der Wert vom Standard abweicht).
        Großes UI- und Funktionsupdate 19.11.2026, Punkt 3.3."""
        if not hasattr(self, "sterne"):
            self.sterne, self.zurueck = {}, {}
        rahmen = QWidget()
        lay = QHBoxLayout(rahmen)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        # Feld mit fester Höchstbreite (Zahl, Auswahl) bleibt links, Stern und ↺ direkt daneben; nur Felder ohne
        # Grenze (lange Texte) wachsen. Bis 0.9.408 stand das Feld mitten im freien Platz und der Stern weit rechts.
        breit = w.maximumWidth() >= 4000 and type(w) is not QWidget     # QWidget: Schalter + Wert (_mit_schalter)
        text_feld = False       # Text bis zur Grenze breit, Stern und ↺ direkt daneben (Laptop-Test 29.11.2026)
        if not breit and w.maximumWidth() <= 400:
            # so breit wie der Inhalt verlangt (Wert ganz lesbar), höchstens die Grenze des Felds; nicht fest die
            # Grenze, sonst braucht die Seite bei 1024 px eine Bildlaufleiste (Fracht → Historie und Einstellungen)
            w.setMinimumWidth(min(w.maximumWidth(), max(w.minimumWidth(), w.sizeHint().width())))
        if e is not None and e.art in ("text", "mehrzeilig") and isinstance(w, (QLineEdit, QPlainTextEdit)):
            # Texte (Briefkopf, Betreff, AGB-Hinweis …) nutzen den freien Platz bis zur Grenze des Felds; vorher
            # blieben sie bei ~130 px und schnitten lange Werte ab (Laptop-Test 29.11.2026)
            w.setMinimumWidth(min(w.maximumWidth(), max(w.minimumWidth(), 260)))
            w.setSizePolicy(QSizePolicy.Expanding, w.sizePolicy().verticalPolicy())
            text_feld = True
        elif e is not None and e.art == "ordner" and getattr(w, "pfad", None) is not None \
                and e.name != "auslastung_ordner":         # Ordnerpfade ganz lesbar (Mein Arbeitsplatz)
            w.pfad.setMinimumWidth(max(w.pfad.minimumWidth(), 130))   # Rest per Expanding (zweispaltig bleibt möglich)
            w.pfad.setSizePolicy(QSizePolicy.Expanding, w.pfad.sizePolicy().verticalPolicy())
            w.setSizePolicy(QSizePolicy.Expanding, w.sizePolicy().verticalPolicy())
            text_feld = True
        if not breit and not text_feld:     # nie schmaler als der Inhalt (Auswahl ganz lesbar)
            for x in [w] + w.findChildren(QComboBox):
                x.setSizePolicy(QSizePolicy.Minimum, x.sizePolicy().verticalPolicy())
        lay.addWidget(w, 1 if breit or text_feld else 0)
        for le in ([w] if isinstance(w, QLineEdit) else []) + w.findChildren(QLineEdit):
            if le.placeholderText():    # Platzhalter ganz lesbar, auch mit breiterer Schrift (Layout-Rundgang)
                breite = max(le.minimumWidth(), le.fontMetrics().horizontalAdvance(le.placeholderText()) + 24)
                le.setMinimumWidth(breite)
                le.setMaximumWidth(max(le.maximumWidth(), breite))     # z. B. zahl_leer (160 px) bei breiter Schrift
        stern = QToolButton()
        stern.setAutoRaise(True)
        stern.setCheckable(True)
        stern.setToolTip("Als Favorit merken: steht dann unter Einstellungen → Favoriten (nur für Sie)")
        stern.clicked.connect(lambda an, e=e: self.favorit_setzen(e.name, an))
        lay.addWidget(stern)
        zur = QToolButton()
        zur.setAutoRaise(True)
        zur.setText("↺")
        zur.setToolTip(f"Auf den Standard zurücksetzen ({einstellungen_extras.wert_text(e, e.vorgabe)})")
        zur.clicked.connect(lambda _=False, e=e: self.wert_zuruecksetzen(e.name))
        lay.addWidget(zur)
        if not breit:
            lay.addStretch(1)
        self.sterne[e.name], self.zurueck[e.name] = stern, zur
        return rahmen

    def _kopf_bauen(self):
        """Kopfleiste einer Einstellungsseite: Seite auf Standard, Export/Import, Profil, Änderungsverlauf."""
        from PySide6.QtWidgets import QMenu
        kopf = QHBoxLayout()
        kopf.setSpacing(6)
        self.kopf = {}
        for name, text, tipp, tun in (
                ("standard", "Seite auf Standard …", "Alle Werte dieser Seite auf den Standard (Passwort, Nummern, "
                 "Kürzel, Ordner und gesperrte Werte bleiben; vorher eine Datensicherung)", self.seite_zuruecksetzen),
                ("verlauf", "Änderungsverlauf …", "Wer hat wann welche Einstellung geändert (dieser Arbeitsplatz)",
                 self.verlauf_zeigen)):
            k = QPushButton(text)
            k.setFlat(True)
            k.setToolTip(tipp)
            k.clicked.connect(lambda _=False, tun=tun: tun())
            kopf.addWidget(k)
            self.kopf[name] = k
        k = QToolButton()
        k.setText("Export / Import")
        k.setPopupMode(QToolButton.InstantPopup)
        k.setAutoRaise(True)
        m = QMenu(k)
        m.addAction("Einstellungen exportieren …", lambda: self.exportieren())
        m.addAction("Einstellungen importieren …", lambda: self.importieren())
        m.addSeparator()
        m.addAction("Mein Profil exportieren …", lambda: self.profil_exportieren())
        m.addAction("Mein Profil importieren …", lambda: self.profil_importieren())
        m.setToolTipsVisible(True)
        k.setMenu(m)
        k.setToolTip("Einstellungen bzw. Ihr persönliches Profil (Darstellung, Editor-Layout, Fenster, Favoriten) "
                     "als Datei sichern oder übernehmen")
        kopf.addWidget(k)
        self.kopf["export"] = k
        kopf.addStretch(1)
        # UI 3.0 U7: nur die vom Standard abweichenden Werte zeigen (geänderte stehen fett in Akzentfarbe)
        self.nur_geaenderte = QCheckBox("Nur geänderte Werte")
        self.nur_geaenderte.setToolTip("Nur Einstellungen zeigen, die vom Standard abweichen; sie stehen fett und "
                                       "blau, ↺ daneben setzt den einzelnen Wert zurück")
        self.nur_geaenderte.toggled.connect(lambda _an: self.filtern(self._suche))
        kopf.addWidget(self.nur_geaenderte)
        return kopf

    # ------------------------------------------------ Favoriten, Standard, Verlauf, Export (19.11.2026)
    def favorit_setzen(self, name, an=None):
        an = einstellungen_extras.favorit_setzen(self.db, name, an)
        self._knoepfe_aktualisieren()
        self.meldung(f"„{EINSTELLUNG[name].titel}“ {'ist jetzt Favorit' if an else 'kein Favorit mehr'}.")
        haupt = self.window()
        fav = getattr(getattr(haupt, "bereich", None), "favoriten", None)
        if fav is not None and fav is not self:
            fav.neu_bauen()
        return an

    def wert_zuruecksetzen(self, name):
        """Eine Einstellung auf ihren Standard (gesperrte und geschützte nicht). Ergebnis: geändert?"""
        if name in self.gesperrte or name not in einstellungen_extras.erlaubte([name]):
            self.meldung("Diese Einstellung lässt sich hier nicht zurücksetzen.", fehler=True)
            return False
        e = EINSTELLUNG[name]
        if einstellungen_extras.ist_standard(self.db, name):
            return False
        self._speichern(e, e.vorgabe)
        self.neu_laden()
        return True

    def _seite_namen(self):
        return [e.name for e in self.liste]

    def seite_zuruecksetzen(self, frage=True):
        """Alle Werte dieser Seite auf den Standard. Ergebnis: Liste der geänderten Namen."""
        namen = [n for n in einstellungen_extras.erlaubte(self._seite_namen(), self.gesperrte)
                 if not einstellungen_extras.ist_standard(self.db, n)]
        if not namen:
            self.meldung("Alle Werte dieser Seite stehen schon auf dem Standard.")
            return []
        if frage and not bausteine.entscheiden(
                self, "Seite auf Standard", f"{len(namen)} Wert(e) dieser Seite auf den Standard zurücksetzen?\n\n"
                + "\n".join(f"• {EINSTELLUNG[n].titel}" for n in namen[:12]) + ("\n…" if len(namen) > 12 else "")
                + "\n\nVorher wird eine Datensicherung angelegt.",
                ja="Zurücksetzen", nein="Behalten", gefaehrlich=True):
            return []
        geaendert, _ = einstellungen_extras.zuruecksetzen(self.db, namen, self.gesperrte)
        self.neu_laden()
        self.meldung(f"{len(geaendert)} Wert(e) auf den Standard gesetzt (Datensicherung vorher angelegt).")
        return geaendert

    def verlauf_zeigen(self):
        from .einstellungen_extras_dialog import VerlaufDialog
        d = VerlaufDialog(self.db, self)
        if not getattr(self.window(), "stumm", False):
            d.exec()
        return d

    def _datei(self, speichern, titel, name):
        if speichern:
            pfad, _ = QFileDialog.getSaveFileName(self, titel, name, "Einstellungen (*.json)")
        else:
            pfad, _ = QFileDialog.getOpenFileName(self, titel, "", "Einstellungen (*.json)")
        return pfad or None

    def exportieren(self, ziel=None):
        ziel = ziel or self._datei(True, "Einstellungen exportieren",
                                   f"Einstellungen_{datetime.date.today():%Y-%m-%d}.json")
        if not ziel:
            return 0
        n = einstellungen_extras.exportieren(self.db, ziel)
        self.meldung(f"{n} Einstellungen exportiert: {ziel}")
        return n

    def importieren(self, quelle=None, frage=True):
        """Einstellungen aus einer Datei: Vorschau (wie viele ändern sich, was ist gesperrt, Plausibilität), dann
        übernehmen. Ergebnis: dict von einstellungen_extras.importieren oder None."""
        quelle = quelle or self._datei(False, "Einstellungen importieren", "")
        if not quelle:
            return None
        gesperrt = self._alle_gesperrten()
        try:
            v = einstellungen_extras.import_vorschau(self.db, quelle, gesperrt)
        except einstellungen_extras.ImportFehler as fehler:
            self.meldung(str(fehler), fehler=True)
            return None
        if not v["aendern"]:
            self.meldung("Die Datei enthält keine abweichenden Werte.")
            return dict(geaendert=[], uebersprungen=v["gesperrt"], sicherung=None)
        if frage:
            text = (f"{len(v['aendern'])} Einstellung(en) ändern sich:\n"
                    + "\n".join(f"• {EINSTELLUNG[n].titel}: {einstellungen_extras.wert_text(EINSTELLUNG[n], a)} → "
                                 f"{einstellungen_extras.wert_text(EINSTELLUNG[n], w)}" for n, a, w in v["aendern"][:12])
                    + ("\n…" if len(v["aendern"]) > 12 else ""))
            if v["gesperrt"]:
                text += f"\n\n{len(v['gesperrt'])} gesperrte Einstellung(en) bleiben unverändert."
            if v["befunde"]:
                text += "\n\nPrüfung danach:\n" + "\n".join(f"• {t}" for _, t, _ in v["befunde"][:6])
            if not bausteine.entscheiden(self, "Einstellungen importieren", text + "\n\nÜbernehmen? (vorher wird eine "
                                         "Datensicherung angelegt)", ja="Importieren", nein="Abbrechen"):
                return None
        erg = einstellungen_extras.importieren(self.db, quelle, gesperrt)
        haupt = self.window()
        if hasattr(haupt, "einstellungen"):
            haupt.einstellungen.neu_laden()
        else:
            self.neu_laden()
        self.meldung(f"{len(erg['geaendert'])} Einstellung(en) übernommen"
                     + (f", {len(erg['uebersprungen'])} übersprungen" if erg["uebersprungen"] else "") + ".")
        return erg

    def _alle_gesperrten(self):
        haupt = self.window()
        seiten = getattr(getattr(haupt, "einstellungen", None), "seiten", None) or [self]
        return frozenset().union(*(getattr(s, "gesperrte", frozenset()) for s in seiten))

    def profil_exportieren(self, ziel=None):
        ziel = ziel or self._datei(True, "Mein Profil exportieren", "Mein_Profil.json")
        if not ziel:
            return 0
        n = einstellungen_extras.profil_exportieren(self.db, ziel)
        self.meldung(f"Profil mit {n} persönlichen Werten exportiert: {ziel}")
        return n

    def profil_importieren(self, quelle=None):
        quelle = quelle or self._datei(False, "Mein Profil importieren", "")
        if not quelle:
            return None
        try:
            n = einstellungen_extras.profil_importieren(self.db, quelle)
        except einstellungen_extras.ImportFehler as fehler:
            self.meldung(str(fehler), fehler=True)
            return None
        haupt = self.window()
        if hasattr(haupt, "ansicht_anwenden"):
            haupt.ansicht_anwenden()
        self.neu_laden()
        self.meldung(f"Profil übernommen: {n} persönliche Werte (Darstellung, Layout, Favoriten).")
        return n

    def _knoepfe_aktualisieren(self):
        if not self._gebaut:
            return
        sterne = getattr(self, "sterne", {})
        if not sterne:
            return
        fav = set(einstellungen_extras.favoriten(self.db))
        frei = set(einstellungen_extras.erlaubte(list(sterne)))
        self._geaendert = set()
        for name, stern in sterne.items():
            an = name in fav
            stern.setChecked(an)
            stern.setText("★" if an else "☆")
            z = self.zurueck[name]
            geaendert = name in frei and not einstellungen_extras.ist_standard(self.db, name)
            if geaendert:
                self._geaendert.add(name)
            z.setVisible(geaendert)
            z.setEnabled(name not in self.gesperrte)
        self._zustand_zeigen()
        befunde = einstellungen_extras.pruefen_fuer(self.db.einstellungen(), sterne)
        if befunde:
            self.warnung.setText("Prüfung: " + " · ".join(t for _, t, _ in befunde))
        self.warnung.setVisible(bool(befunde))

    def _mit_schalter(self, e, feld):
        """Schalter an/aus vor dem Wert (Plan Funktionen Schritt 3): aus speichert 0 bzw. leer und merkt sich den
        Wert, an holt ihn zurück. Das Feld bleibt in felder, der Schalter steht in wert_schalter."""
        rahmen = QWidget()
        lay = QHBoxLayout(rahmen)
        lay.setContentsMargins(0, 0, 0, 0)
        sw = Schalter(text_an="an", text_aus="aus")
        sw.setToolTip("Aus: der Wert wird nicht verwendet, bleibt aber gemerkt und kommt beim Einschalten zurück")
        lay.addWidget(sw)
        lay.addWidget(feld)
        lay.addStretch(1)           # links bündig, auch wenn die Karte breit ist (11.11.2026)
        self.wert_schalter[e.name] = sw
        sw.toggled.connect(lambda an, e=e: self._wert_schalten(e, an))
        return rahmen

    def _wert_schalten(self, e, an):
        from .einstellungen_ordnung import WERT_GEMERKT, WERT_SCHALTER
        if getattr(self, "_laden", False):
            return
        gemerkt = dict(self.db.einstellung(WERT_GEMERKT) or {})
        if an:
            wert = gemerkt.get(e.name) or WERT_SCHALTER[e.name]
        else:
            alt = self.db.einstellung(e.name)
            if alt:
                gemerkt[e.name] = alt
                self.db.einstellung_setzen(WERT_GEMERKT, gemerkt)
            wert = "" if e.art == "text" else 0
        self._speichern(e, wert)
        self.neu_laden()

    def _experte(self, box, an):
        """Expertenabschnitt auf- oder zuklappen (zu: nur die Überschrift mit Haken). Zu nur so hoch wie die
        Überschrift: bis 0.9.408 blieb darunter eine leere weiße Karte stehen (Patrick 19.11.2026)."""
        box.setFlat(not an)
        box.setMaximumHeight(16777215 if an else box.fontMetrics().height() + 10)
        # zu: keine Karte (Rahmen, Fläche), nur Haken und Titel; der Haken behält seinen Rahmen
        box.setStyleSheet("" if an else stil.umsetzen(
            "QGroupBox { border: none; background: transparent; } QGroupBox::indicator { width: 13px; height: 13px; "
            f"border: 1px solid #8593A4; border-radius: 3px; background: {design.WEISS}; }}"))
        for e, form, zeile, b in self.zeilen:
            if b is box:
                form.setRowVisible(zeile, an)

    def filtern(self, suche):
        """Suche der Einstellungen: nur passende Einstellungen und Karten zeigen (leer = alle). Ein Treffer in einem
        eingeklappten Expertenabschnitt klappt ihn auf."""
        self._suche = suche
        if not self._gebaut:        # gilt beim Bauen
            return
        from .einstellungen_ordnung import kurztitel
        from .einstellungen_nav import passt
        sichtbar = {}
        for e, form, zeile, box in self.zeilen:
            ja = not suche.strip() or passt(f"{e.titel} {kurztitel(e)} {e.gruppe} {box.title()}", suche)
            # A-2026-004 Ergänzung A: Einstellungen ausgeschalteter Bereiche sind nicht zu sehen
            ja = ja and funktionen.einstellung_zeigen(e.name, self.schluessel)
            nur = self.nur_geaenderte is not None and self.nur_geaenderte.isChecked()
            if nur:
                ja = ja and self.zustand(e.name) == "geaendert"
            if ja and (suche.strip() or nur) and box.isCheckable() and not box.isChecked():
                box.setChecked(True)
            form.setRowVisible(zeile, ja and (not box.isCheckable() or box.isChecked()))
            sichtbar[id(box)] = sichtbar.get(id(box), False) or ja
        from .einstellungen_ordnung import zeigen
        for box in self.boxen:      # Ebenen (26.11.2026): die Suche findet auch Abschnitte über der Ebene
            box.setVisible(sichtbar.get(id(box), False) and (
                bool(suche.strip()) or zeigen(self._box_ebene.get(id(box), "experte"), self.ebene)))

    def ebene_setzen(self, ebene):
        """Nur Abschnitte bis zu dieser Ebene zeigen (Navigation der Einstellungen, 26.11.2026)."""
        self.ebene = ebene
        if self._gebaut:
            self.filtern(self._suche)

    def _anordnen(self, zwei):
        """Karten auf eine oder zwei Spalten verteilen (Reihenfolge bleibt, je Karte in die kürzere Spalte)."""
        if zwei == self.zweispaltig:
            return
        self.zweispaltig = zwei
        for sp in self.spalten:
            while sp.count():
                sp.takeAt(0)
        hoehe = [0, 0]
        for box in self.boxen:
            i = hoehe.index(min(hoehe)) if zwei else 0
            self.spalten[i].addWidget(box)
            hoehe[i] += box.sizeHint().height()
        for sp in self.spalten:
            sp.addStretch(1)
        # einspaltig: die Karten nutzen die ganze Breite (vorher nur die halbe, Ordnerfelder waren zu schmal;
        # Layout-Prüfung 11.11.2026)
        self._spalten_lay.setStretch(1, 1 if zwei else 0)

    def _teilbar(self, box, breite):
        """Passt die Karte geteilt (zwei Zeilenspalten nebeneinander) in diese Breite?"""
        liste = self._formulare[id(box)][2]
        if len(liste) < self.LANG:
            return False
        feld = max((max(w.sizeHint().width(), w.minimumWidth()) for _, _, w in liste), default=0)
        return 2 * (self.BREITE_TITEL + 12 + feld) + 24 + 40 <= breite

    def teilen(self, an, breite=None):
        """UI-Modernisierung U6: lange Karten (ab LANG Zeilen) auf breiten Seiten in zwei Zeilenspalten, damit die
        Seite weniger rollt; die Karten stehen dann untereinander über die ganze Breite."""
        breite = breite if breite is not None else self.viewport().width()
        auswahl = frozenset(id(b) for b in self.boxen if an and self._teilbar(b, breite))
        if (an, auswahl) == (self.geteilt, getattr(self, "_geteilt_boxen", None)):
            return
        self.geteilt, self._geteilt_boxen = an, auswahl
        zeilen = {}
        for box in self.boxen:
            form, form2, liste = self._formulare[id(box)]
            for fo in (form, form2):
                while fo.rowCount():
                    fo.takeRow(0)
            haelfte = (len(liste) + 1) // 2 if id(box) in auswahl else len(liste)
            # leere rechte Hälfte bekommt keinen Platz (sonst nur die halbe Breite für die Felder)
            box.layout().setStretch(1, 1 if id(box) in auswahl else 0)
            box.layout().setSpacing(24 if id(box) in auswahl else 0)
            for i, (e, titel, w) in enumerate(liste):
                fo = form if i < haelfte else form2
                if e is not None:
                    zeilen[e.name] = (fo, fo.rowCount())
                fo.addRow(titel, w)
                titel.show()
                w.show()
            box.layout().activate()
            box.updateGeometry()            # neue Mindestbreite der Karte sofort nach oben melden
        self.zeilen = [(e, *zeilen[e.name], box) for e, _, _, box in self.zeilen]
        self.filtern(self._suche)           # Sichtbarkeit (Suche, Expertenkarten) neu anwenden

    def resizeEvent(self, e):
        if self._gebaut:
            self._stufe_anwenden()
        super().resizeEvent(e)

    def _stufe_anwenden(self):
        """Karten je nach Breite teilen und/oder zweispaltig anordnen (bei jeder Größenänderung)."""
        b = self.viewport().width()
        lang = any(self._teilbar(box, b) for box in self.boxen)
        # zwei Spalten nur, wenn jede Karte in halber Breite ihre Wunschbreite hat (Auswahlen ganz lesbar); sonst
        # bekam z. B. die Karte „Maus“ neben der breiten Karte „Aussehen“ nur 474 px (CI-Fund 20.11.2026)
        wunsch = max((box.sizeHint().width() for box in self.boxen), default=0)
        stufe = (b >= self.TEILEN_AB and lang, b >= self.ZWEI_SPALTEN and 2 * wunsch + 24 <= b)
        if stufe != getattr(self, "_stufe", None):
            self._stufe = stufe
            teilen, zwei = stufe
            if teilen and zwei:     # beides möglich: die Anordnung, bei der die Seite am wenigsten rollt
                hoehen = {}
                for wahl in ((True, False), (False, True)):
                    self.teilen(wahl[0], b)
                    self._anordnen(wahl[1])
                    self.widget().layout().activate()
                    hoehen[wahl] = self.widget().sizeHint().height()
                teilen, zwei = min(hoehen, key=hoehen.get)
            elif teilen:
                zwei = False
            self.teilen(teilen, b)
            self._anordnen(zwei)
            self.widget().layout().activate()   # neue Mindestbreite gilt sofort, sonst rollt die Seite kurz quer

    def _eingabe(self, e):
        if e.art == "anteil":
            w = RechenSpin()
            w.setRange(e.von * 100, e.bis * 100)
            w.setDecimals(1)
            w.setSuffix(" %")
            w.editingFinished.connect(lambda e=e, w=w: self._speichern(e, round(w.value() / 100, 6)))
        elif e.art == "zahl":
            w = RechenSpin()
            w.setRange(e.von, e.bis)
            w.setDecimals(2)
            w.setGroupSeparatorShown(True)
            w.editingFinished.connect(lambda e=e, w=w: self._speichern(e, round(w.value(), 2)))
        elif e.art == "zahl_leer":          # Zahl, die auch leer bleiben darf (leer = keine Vorgabe)
            w = QLineEdit()
            w.setPlaceholderText("leer")
            w.setMaximumWidth(160)
            w.editingFinished.connect(lambda e=e, w=w: self._zahl_leer(e, w))
        elif e.art == "ganz":
            w = RechenSpinGanz()
            w.setRange(int(e.von), int(e.bis))
            w.setGroupSeparatorShown(True)
            w.editingFinished.connect(lambda e=e, w=w: self._speichern(e, w.value()))
        elif e.art == "mehrzeilig":
            w = MehrzeiligEingabe()
            w.setFixedHeight(80)
            w.fertig.connect(lambda e=e, w=w: self._speichern(e, w.toPlainText().strip()))
        elif e.art == "auswahl":
            # Plan Eingabefelder E1/E2: ja/nein als Schalter, wenige kurze Möglichkeiten als Knopfreihe, feste
            # Listen nur mit ihren Werten; Listen aus den Stammdaten (Maschine, Werkstoff …) mit Teilwortsuche
            fest = Kontext().auswahl(e.auswahl)
            if e.auswahl == "janein":
                w = Schalter()
            elif segment_passt(fest):
                w = Segment(fest)
            else:
                w = QComboBox()
                w.setEditable(not fest)
            w.currentTextChanged.connect(lambda text, e=e: self._speichern(e, text.strip()))
        elif e.art == "passwort":
            w = PasswortEingabe()
            w.freigeben(self.admin)
            w.geaendert.connect(lambda text, e=e, w=w: (self._speichern(e, text), w.anzeigen(text)))
        elif e.art == "bild":
            w = LogoEingabe()
            w.geaendert.connect(lambda daten, e=e: self._speichern(e, daten))
        elif e.art == "ordner":
            w = OrdnerEingabe({"teilen_ordner": "Gemeinsamen Ordner wählen",
                               "ablageordner": "Ablageordner wählen",
                               "ppease_ordner": erp_t("Hauptordner der PPEASE-Ablage wählen"),
                               "csv_ordner": "Ordner für den CSV-Export wählen",
                               "anfrage_ordner": "Anfrage-Ordner wählen",
                               "auslastung_ordner": "Ordner der Rohrlaser Auslastung wählen",
                               "lst_ordner": "Ordner der gefertigten LST- und BPF-Dateien wählen",
                               "server_ablage_hier": "Ablage am Server wählen"}.get(e.name, "Standardordner wählen"),
                              e.titel)
            if e.name == "teilen_ordner":
                w.pfad.setPlaceholderText("nicht teilen")
            if e.name == "ablageordner":
                w.pfad.setPlaceholderText("Vorgabe: Ordner 'Angebote' neben dem Programm")
            w.setMaximumWidth(self.BREITE_TEXT + 280)       # breiter, damit Pfad und Hinweis passen (11.11.2026)
            w.pfad.setMinimumWidth(min(340, w.pfad.fontMetrics().horizontalAdvance(w.pfad.placeholderText()) + 20))
            if e.name == "auslastung_ordner":       # zweite Spalte der Seite Auslastung: schmaler, Hinweis im Tooltip
                w.pfad.setPlaceholderText("Auslastung")    # langer Hinweis würde bei 1280 px abgeschnitten
                w.pfad.setMinimumWidth(max(110, w.pfad.fontMetrics().horizontalAdvance("Auslastung") + 30))
                w.waehlen.setText("Wählen …")
                w.weg.setText("Leer")
                w.pfad.setToolTip("Leer = Unterordner 'Auslastung' neben der Datendatei der Kalkulation")
            w.geaendert.connect(lambda pfad, e=e: self._speichern(e, pfad))
        else:
            w = QLineEdit()
            w.editingFinished.connect(lambda e=e, w=w: self._speichern(e, w.text().strip()))
        if e.art in ("anteil", "zahl", "zahl_leer", "ganz"):
            w.setMaximumWidth(self.BREITE_ZAHL)
        elif e.art == "auswahl" and not isinstance(w, Schalter):
            w.setMaximumWidth(self.BREITE_TEXT)
        elif e.art == "text":
            w.setMaximumWidth(self.BREITE_TEXT)
        elif e.art == "passwort":
            w.setMaximumWidth(self.BREITE_TEXT + 100)
        elif e.art == "mehrzeilig":
            w.setMaximumWidth(self.BREITE_TEXT + 160)
        return w

    def admin_setzen(self, an):
        """Admin-Rechte an/aus (Hauptfenster.lizenz_anwenden): Passwortfelder nur mit Admin-Rechten änderbar."""
        self.admin = bool(an)
        if not self._gebaut:        # gilt beim Bauen (_eingabe, neu_laden)
            return
        for w in self.felder.values():
            if isinstance(w, PasswortEingabe):
                w.freigeben(self.admin)

    EINHEIT = re.compile(r"\s*\[([^\]]{1,12})\]")
    SONDER = re.compile(r"\s*\((0|leer) = ([^);]+)\)")

    def _kurztitel(self, e, w, titel=None):
        """Vorgaben-Formular (Layout-Plan L12): Einheit als Suffix rechts im Feld statt im Titel, Sonderfall
        („0 = aus“, „leer = keiner“) als grauer Text im Feld. Der volle Titel bleibt Tooltip."""
        titel = e.titel if titel is None else titel
        if isinstance(w, (QSpinBox, QDoubleSpinBox)) and e.art in ("zahl", "ganz"):
            m = self.EINHEIT.search(titel)
            if m:
                w.setSuffix(" " + m.group(1))
                titel = titel[:m.start()] + titel[m.end():]
            m = self.SONDER.search(titel)
            if m and m.group(1) == "0" and w.minimum() == 0:
                w.setSpecialValueText(m.group(2).strip())
                titel = titel[:m.start()] + titel[m.end():]
        elif e.art in ("text", "zahl_leer", "ordner"):
            m = self.SONDER.search(titel)
            feld = getattr(w, "pfad", w)
            if m and m.group(1) == "leer" and isinstance(feld, QLineEdit):
                if e.art != "ordner" or not feld.placeholderText():
                    feld.setPlaceholderText(m.group(2).strip())
                titel = titel[:m.start()] + titel[m.end():]
        return titel.strip()

    def _zahl_leer(self, e, w):
        try:
            wert = wert_aus_text(Feld(e.name, e.titel, "zahl", e.von, e.bis), w.text())
        except ValueError as fehler:
            self.meldung(str(fehler), fehler=True)
            v = self.db.einstellung(e.name)
            w.setText(zahl_als_text(v, None, tausender=False) if v is not None else "")
            return
        self._speichern(e, wert)
        w.setText(zahl_als_text(wert, None, tausender=False) if wert is not None else "")

    def _profil_zeile(self):
        """Seite 3D-Ansicht: Profile (fest und eigene), Export/Import als Datei und Selbsttest unter „Aussehen“."""
        from PySide6.QtWidgets import QMenu
        from . import ansicht3d_profile as ap
        from PySide6.QtWidgets import QGridLayout
        zeile = QWidget()
        hl = QGridLayout(zeile)        # 2 × 2, damit die Zeile die Seite auch bei 1280 px nicht verbreitert
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setColumnStretch(2, 1)
        profil = QToolButton()
        profil.setText("Profil")
        profil.setPopupMode(QToolButton.InstantPopup)
        profil.setToolTip("Fertige Zusammenstellungen (Präsentation, Werkstatt, Technisch, schwacher PC, Mausbelegung "
                          "wie Inventor/SolidWorks/Creo) oder Ihre eigenen Profile übernehmen bzw. speichern")
        menue = QMenu(profil)

        def fuellen():
            menue.clear()
            for name in ap.alle(self.db):
                menue.addAction(name, lambda n=name: self.profil_3d_anwenden(n))
            menue.addSeparator()
            menue.addAction("Aktuelle Werte als eigenes Profil speichern …", lambda: self.profil_3d_speichern())
            eig = ap.eigene(self.db)
            if eig:
                lm = menue.addMenu("Eigenes Profil löschen")
                for name in eig:
                    lm.addAction(name, lambda n=name: (ap.loeschen(self.db, n), self.meldung(f"Profil „{n}“ gelöscht.")))
        menue.aboutToShow.connect(fuellen)
        profil.setMenu(menue)
        profil.setToolButtonStyle(Qt.ToolButtonTextOnly)
        profil.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        hl.addWidget(profil, 0, 0)
        for text, tipp, tun in (("Exportieren …", "3D-Einstellungen und eigene Profile als Datei (JSON) sichern",
                                 lambda: self.einst_3d_exportieren()),
                                ("Importieren …", "3D-Einstellungen aus einer Datei übernehmen (geprüft)",
                                 lambda: self.einst_3d_importieren()),
                                ("Selbsttest …", "Prüfrohr in allen Darstellungen, Materialien und Lichtprofilen "
                                 "zeichnen und Zeiten, Schnitt und Netz prüfen (ändert nichts)",
                                 lambda: self.selbsttest_3d())):
            k = QPushButton(text)
            k.setToolTip(tipp)
            k.clicked.connect(lambda _=False, tun=tun: tun())
            pos = len(zeile.findChildren(QPushButton)) + 1     # 0 = Profil
            hl.addWidget(k, pos // 2, pos % 2)
        box = next(b for e, _, _, b in self.zeilen if e.name == "ansicht3d_material")
        leer = QLabel("")
        self._formulare[id(box)][2].append((None, leer, zeile))
        self._formulare[id(box)][0].addRow(leer, zeile)
        self.profil_3d = profil

    def profil_3d_anwenden(self, name):
        from . import ansicht3d_profile as ap
        werte = ap.alle(self.db).get(name)
        if werte is None:
            return []
        geaendert = ap.anwenden(self.db, werte)
        self.neu_laden()
        self.meldung(f"3D-Profil „{name}“ übernommen ({len(geaendert)} Wert(e) geändert).")
        return geaendert

    def profil_3d_speichern(self, name=None):
        from PySide6.QtWidgets import QInputDialog
        from . import ansicht3d_profile as ap
        if name is None:
            name, ok = QInputDialog.getText(self, "Eigenes 3D-Profil", "Name des Profils:")
            if not ok:
                return None
        try:
            name = ap.speichern(self.db, name)
        except ap.ProfilFehler as fehler:
            self.meldung(str(fehler), fehler=True)
            return None
        self.meldung(f"Eigenes 3D-Profil „{name}“ gespeichert (nur dieser Arbeitsplatz).")
        return name

    def einst_3d_exportieren(self, ziel=None):
        from . import ansicht3d_profile as ap
        ziel = ziel or self._datei(True, "3D-Einstellungen exportieren", "3D-Einstellungen.json")
        if not ziel:
            return 0
        n = ap.exportieren(self.db, ziel)
        self.meldung(f"{n} 3D-Einstellungen exportiert: {ziel}")
        return n

    def einst_3d_importieren(self, quelle=None):
        from . import ansicht3d_profile as ap
        quelle = quelle or self._datei(False, "3D-Einstellungen importieren", "")
        if not quelle:
            return None
        try:
            geaendert, weg = ap.importieren(self.db, quelle)
        except ap.ProfilFehler as fehler:
            self.meldung(str(fehler), fehler=True)
            return None
        self.neu_laden()
        self.meldung(f"{len(geaendert)} 3D-Einstellung(en) übernommen" + (f", {len(weg)} ungültige verworfen ("
                     + "; ".join(weg[:3]) + ")" if weg else "") + ".")
        return geaendert

    def selbsttest_3d(self, zeigen=True):
        """Qualitätsprüfung der 3D-Anzeige (ansicht3d_profile.selbsttest) mit Ergebnisliste."""
        from . import ansicht3d_profile as ap
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            erg = ap.selbsttest()
        finally:
            QApplication.restoreOverrideCursor()
        schlecht = [e for e in erg if not e[1]]
        text = "\n".join(f"{'✓' if gut else '✗'} {titel}: {info}" for titel, gut, info in erg)
        self.meldung(f"3D-Selbsttest: {len(erg) - len(schlecht)} von {len(erg)} Prüfungen in Ordnung.",
                     fehler=bool(schlecht))
        if zeigen and not getattr(self.window(), "stumm", False):
            box = QMessageBox(QMessageBox.Warning if schlecht else QMessageBox.Information, "3D-Selbsttest",
                              f"{len(erg) - len(schlecht)} von {len(erg)} Prüfungen in Ordnung.", QMessageBox.Ok, self)
            box.setDetailedText(text)
            box.exec()
        return erg

    def _step_cache_leeren(self):
        from . import step_einstellungen
        n = step_einstellungen.cache_leeren(self.db)
        self.meldung(f"Zwischenspeicher des STEP-Imports geleert ({n} Messungen).")

    def _speichern(self, e, wert):
        if e.name == "benutzer_kuerzel":
            wert = kuerzel_sauber(wert)
        alt = None if getattr(self, "_laden", False) else self.db.einstellung(e.name)
        if getattr(self, "_laden", False) or alt == wert:
            return
        self.db.einstellung_setzen(e.name, wert)
        einstellungen_extras.verlauf_eintragen(self.db, e.name, alt, wert)     # Änderungsverlauf (19.11.2026)
        self._knoepfe_aktualisieren()
        warnung = einstellungen_extras.pruefen_fuer(self.db.einstellungen(), [e.name])
        if e.name == "benutzer_kuerzel":
            teilen.bearbeiter_nachtragen(self.db)
        if e.name == hilfe.HILFE_EINSTELLUNG:
            hilfe.alle_aktualisieren()
        from . import step_einstellungen
        if e.name in step_einstellungen.EINSTELLUNGEN or e.name in step_einstellungen.WEITERE:
            step_einstellungen.anwenden(self.db)
        if e.name in ("ansicht_thema", "ansicht_schrift", "ansicht_dichte"):
            haupt = self.window()
            if hasattr(haupt, "ansicht_anwenden"):
                haupt.ansicht_anwenden()            # sofort wirksam (Dunkelmodus verbessern, 24.10.2026)
            self.meldung(f"{e.titel} gespeichert und angewendet.")
            return
        if e.name == "versand_aktiv":
            haupt = self.window()
            if hasattr(haupt, "versand_anwenden"):
                haupt.versand_anwenden()
        if e.name == "auftraege_aktiv":
            haupt = self.window()
            for seite in ("auftraege", "produktion", "auswertung"):
                if hasattr(haupt, seite):
                    haupt.reiter.setTabVisible(haupt.reiter.indexOf(getattr(haupt, seite)), haupt.auftraege_an())
            if hasattr(haupt, "rechte_anwenden"):
                haupt.rechte_anwenden()
        if e.name == "austausch_aktiv":
            haupt = self.window()
            if hasattr(haupt, "austausch"):
                haupt.reiter.setTabVisible(haupt.reiter.indexOf(haupt.austausch),
                                           self.db.einstellung("austausch_aktiv") != "nein")
        if e.name in ("fertigung_aktiv", "fertigung_status"):
            haupt = self.window()
            if hasattr(haupt, "fertigung_anwenden"):
                haupt.fertigung_anwenden()
        if e.name in ("lager_aktiv", "reste_aktiv"):
            haupt = self.window()
            if hasattr(haupt, "lager_anwenden"):
                haupt.lager_anwenden()
        if e.name in funktionen.SCHALTER:          # Funktionen und Bereiche ein/aus: Reiter, Menüs, Seiten, Angebote
            haupt = self.window()
            if hasattr(haupt, "funktionen_anwenden"):
                haupt.funktionen_anwenden()
        if e.name == funktionen.ZUKAUF_STAMM and not warnung:     # Bestandsprüfung (nur lesen, 23.11.2026)
            from . import zukauf_bestand
            self.meldung(zukauf_bestand.text(zukauf_bestand.pruefen(self.db), wert == "ja"))
            return
        if e.name == "ansicht_3d":
            from . import ansicht3d
            ansicht3d.renderer_setzen(wert)
        from . import visualisierung
        if e.name in visualisierung.NAMEN:
            from . import ansicht3d     # V2: Aussehen gilt sofort in allen offenen 3D-Ansichten
            ansicht3d.aussehen_setzen({e.name: wert})
        if e.name in self.wert_schalter and not getattr(self, "_laden", False):
            self.wert_schalter[e.name].blockSignals(True)       # 0 bzw. leer von Hand: Schalter folgt
            self.wert_schalter[e.name].setChecked(bool(wert))
            self.wert_schalter[e.name].blockSignals(False)
            self.felder[e.name].setEnabled(bool(wert))
        if warnung:
            self.meldung(f"{e.titel} gespeichert. Bitte prüfen: {warnung[0][1]}", fehler=warnung[0][0] == "FEHLER")
            return
        self.meldung(f"{e.titel} gespeichert.")

    def neu_laden(self):
        if not self._gebaut:        # lädt beim Bauen
            return
        self._laden = True
        k = self.db.kontext()
        for e in self.liste:
            w, v = self.felder[e.name], self.db.einstellung(e.name)
            if e.art == "anteil":
                w.setValue((v or 0) * 100)
            elif e.art == "zahl":
                w.setValue(v or 0)
            elif e.art == "zahl_leer":
                w.setText(zahl_als_text(v, None, tausender=False) if isinstance(v, (int, float)) else "")
            elif e.art == "ganz":
                w.setValue(int(v or 0))
            elif e.art == "mehrzeilig":
                w.setPlainText(v or "")
                # so hoch wie der Inhalt (Laptop-Test 29.11.2026: letzte Zeile der Listen halb abgeschnitten),
                # mindestens 80 px, höchstens 12 Zeilen; mehr scrollt
                zeilen = max(1, str(v or "").count("\n") + 1)
                w.setFixedHeight(min(max(80, (zeilen + 1) * w.fontMetrics().lineSpacing() + 14),
                                     12 * w.fontMetrics().lineSpacing() + 14))
            elif e.art == "auswahl":
                werte = k.auswahl(e.auswahl)
                if isinstance(w, QComboBox):
                    w.clear()
                    w.addItems(werte)
                    if w.isEditable():
                        tabellen_eingabe.teilwort(w)    # Tippen findet Teilwörter (B7)
                    elif v and v not in werte:
                        w.addItem(v)         # alter Wert, den es in der Liste nicht mehr gibt: sichtbar lassen
                else:
                    w.addItems(werte)
                w.setCurrentText(v or "")
            elif e.art in ("bild", "ordner"):
                w.anzeigen(v or "")
            elif e.art == "passwort":
                w.anzeigen(bool(v))
            else:
                w.setText(v or "")
        if self.wert_schalter:
            from .einstellungen_ordnung import WERT_GEMERKT
            gemerkt = self.db.einstellung(WERT_GEMERKT) or {}
            for name, sw in self.wert_schalter.items():
                e, w, v = EINSTELLUNG[name], self.felder[name], self.db.einstellung(name)
                an = bool(v)
                sw.setChecked(an)
                w.setEnabled(an)
                g = gemerkt.get(name)
                if not an and g:            # aus: den gemerkten Wert grau zeigen (nicht gespeichert)
                    if e.art == "anteil":
                        w.setValue(g * 100)
                    elif e.art == "ganz":
                        w.setValue(int(g))
                    elif e.art == "zahl":
                        w.setValue(g)
                    else:
                        w.setText(str(g))
        self._laden = False
        self._schutz_anwenden()
        self._knoepfe_aktualisieren()

    def schutz_setzen(self, namen):
        """Admin-Schutz: Einstellungen namen sind gesperrt (grau, nicht änderbar), alle anderen frei."""
        self.gesperrte = frozenset(namen)
        self._schutz_anwenden()

    # ------------------------------------------------ UI 3.0 U7: geändert / vom Admin gesperrt sichtbar
    def zustand(self, name):
        """„geaendert“ (weicht vom Standard ab, auch wenn gesperrt), „gesperrt“ (Admin-Vorgabe) oder ""."""
        if name in getattr(self, "_geaendert", ()):
            return "geaendert"
        return "gesperrt" if name in self.gesperrte else ""

    def feld_titel(self, name):
        """Bezeichnung (QLabel) links neben der Einstellung name oder None."""
        paar = self._titel_label.get(name)
        return paar[0] if paar else None

    def _zustand_zeigen(self):
        """Bezeichnungen markieren: geändert fett in Akzentfarbe, gesperrt grau mit Hinweis im Tooltip."""
        if not self._gebaut:
            return
        zusatz = {"geaendert": "Geändert: weicht vom Standard ab. ↺ rechts daneben setzt den Wert zurück.",
                  "gesperrt": "Vom Admin vorgegeben: nur der Administrator kann diesen Wert ändern."}
        for name, (label, tipp) in self._titel_label.items():
            z = self.zustand(name)
            teile = [zusatz["geaendert"]] * (z == "geaendert") + [zusatz["gesperrt"]] * (name in self.gesperrte)
            if self._zustaende.get(name) == (z, len(teile)):
                continue
            self._zustaende[name] = (z, len(teile))
            label.setProperty("zustand", z)
            label.setToolTip("<br><br>".join([tipp] * bool(tipp) + [f"<i>{t}</i>" for t in teile]))
            label.style().unpolish(label)
            label.style().polish(label)

    def _schutz_anwenden(self):
        if not self._gebaut:        # gilt beim Bauen (neu_laden)
            return
        self._zustand_zeigen()
        for name, z in getattr(self, "zurueck", {}).items():
            z.setEnabled(name not in self.gesperrte)
        for name, w in self.felder.items():
            zu = name in self.gesperrte
            sw = self.wert_schalter.get(name)
            if sw is not None:
                sw.setEnabled(not zu)
                w.setEnabled(not zu and sw.isChecked())
            else:
                w.setEnabled(not zu)


class EinstellungenSammlung:
    """Alle Seiten der Einstellungen zusammen (bis 0.9.196 eine Seite „Vorgaben“): Felder aller Seiten, Laden, Suche
    und Admin-Rechte gemeinsam. Steht eine Einstellung auf zwei Seiten, zählt in felder die erste."""

    def __init__(self, seiten):
        self.seiten = list(seiten)
        self.liste, self._seite = [], {}
        for s in self.seiten:
            for e in s.liste:
                if e.name not in self._seite:
                    self._seite[e.name] = s
                    self.liste.append(e)

    @property
    def felder(self):
        """Name -> Eingabefeld (erste Seite der Einstellung). Baut dafür alle noch nicht gebauten Seiten."""
        return {e.name: self._seite[e.name].felder[e.name] for e in self.liste}

    @property
    def boxen(self):
        return [b for s in self.seiten for b in s.boxen]

    def seite_von(self, name):
        """Erste Seite, auf der die Einstellung steht (oder None)."""
        return self._seite.get(name)

    def neu_laden(self):
        for s in self.seiten:
            s.neu_laden()

    def filtern(self, suche):
        for s in self.seiten:
            s.filtern(suche)

    def admin_setzen(self, an):
        for s in self.seiten:
            s.admin_setzen(an)

    def findChildren(self, typ):
        for s in self.seiten:
            if not s.gebaut:
                s._bauen()
        return [w for s in self.seiten for w in s.findChildren(typ)]

    def setEnabled(self, an):
        for s in self.seiten:
            s.setEnabled(an)

    def setToolTip(self, text):
        for s in self.seiten:
            s.setToolTip(text)


class ZeitvorgabenSeite(QWidget):
    """Unterreiter 'Stundensätze und Zeitvorgaben': Stundensätze oben, Arbeitsschritte darunter."""
    titel = "Stundensätze und Zeitvorgaben"
    schluessel = "zeitvorgaben"

    def __init__(self, saetze, schritte):
        super().__init__()
        self.saetze, self.schritte = saetze, schritte
        self.teilseiten = (saetze, schritte)        # für die Suche der Einstellungen
        teiler = QSplitter(Qt.Vertical)
        for s in (saetze, schritte):
            box = QGroupBox(s.t.titel)
            bl = QVBoxLayout(box)
            bl.setContentsMargins(4, 4, 4, 4)
            bl.addWidget(s)
            teiler.addWidget(box)
        teiler.setSizes([260, 420])
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(teiler)

    def neu_laden(self):
        self.saetze.neu_laden()
        self.schritte.neu_laden()


GESCHUETZT_VERBINDEN = ("Das Umstellen dieses Arbeitsplatzes auf den Server ist geschützt: zuerst unter "
                        "Einstellungen „Als Admin freischalten …“ (Admin-Passwort der Kalkulation). Windows-"
                        "Administratorrechte sind dafür nicht nötig.")


class EinstellungenBereich(QWidget):
    """Reiter Einstellungen: Unterreiter Vorgaben und Stammdaten (ohne Kunden), frei zugänglich. Seiten mit Admin-
    Schutz (admin_schutz.py, Plan 30.10.2026) ändert nur der Admin: oben die Schlossleiste mit Admin-Passwort und
    „Als Admin freischalten …“. Freigeschaltet bleibt es bis 'Admin sperren', Programmende oder 15 Minuten ohne
    Eingabe. Bis 0.9.207 war der ganze Reiter mit einem Passwort gesperrt (Frage 5a: entfällt). Weitere Admins
    (Seite Arbeitsplätze und Rechte) schalten sich mit dem eigenen Passwort frei; Admin-Schutz und Rechte bleiben
    dann für den Hauptadmin."""
    favoriten = None        # Seite „Favoriten“ (einstellungen_extras_dialog.FavoritenSeite), vom Hauptfenster gesetzt

    def __init__(self, db, vorgaben, seiten):
        from . import admin_schutz
        from .admin_schutz_fenster import SchlossLeiste
        super().__init__()
        self.db = db
        self.sitzung = admin_schutz.Sitzung()
        admin_schutz.SITZUNG = self.sitzung
        self.pruefer = db.passwort_pruefen      # Hauptfenster: Lizenz (Admin-Lizenz, Notfallcode)
        self.passwort_in_lizenz = False         # Admin-Passwort steht in der Admin-Lizenz (Lizenz-Werkzeug)
        self.lizenz_gueltig = lambda: True      # Hauptfenster: weitere Admins nur mit gültiger Lizenz an diesem Platz
        self.schluessel_fuer = lambda passwort: None    # Hauptfenster: Signaturschlüssel des Hauptadmins (SEC-01)
        self.stumm = False                      # Tests: kein Dialog für das neue Passwort nach dem Startpasswort
        self.neues_passwort_noetig = ""         # Kürzel des Admins, der noch sein Startpasswort hat
        self.nach_schutz = None                 # Rückruf nach jeder Änderung des Schutzes (Frachtkosten)
        self.vorgaben = vorgaben
        self.leiste = SchlossLeiste(self)
        self.passwort, self.fehler = self.leiste.passwort, self.leiste.fehler
        self.unter = NavigationsReiter()     # Navigation links mit Suche (Layout-Plan L11)
        for s in (vorgaben.seiten if isinstance(vorgaben, EinstellungenSammlung) else [vorgaben]):
            self.unter.addTab(s, getattr(s, "titel", None) or "Vorgaben")
        for s in seiten:
            self.unter.addTab(s, getattr(s, "titel", None) or s.t.titel)
        self.grundtitel = [self.unter.tabText(i) for i in range(self.unter.count())]
        # Ebenen (Patrick 26.11.2026): Grundeinstellungen / Erweitert / Expertenbereich je Benutzer bzw. Arbeitsplatz
        from . import bedienmodus
        try:
            ebene = bedienmodus.einstellungen_ebene(db)
        except Exception:       # noqa: BLE001 – ohne lesbare Einstellung die Vorgabe
            ebene = "grund"
        self.unter.ebene_setzen(ebene, merken=False)
        self.unter.ebene_merken = lambda e: bedienmodus.einstellungen_ebene_setzen(db, e)
        self.unter.currentChanged.connect(lambda _: self.neu_laden())
        self.sperren_knopf = self.leiste.sperren
        # Seitenkopf (UI Next Level Phase 4), einzeilig wie die übrigen Bereiche: Titel, gewählte Seite, Erklärung
        # und rechts die Ebene Grund · Erweitert · Experte
        from . import design, seitenkoepfe
        self.kopf = seitenkoepfe.kopf("Einstellungen", "Gelten für alle Arbeitsplätze, Abgleich über den "
                                      "gemeinsamen Ordner. Seiten mit Schloss ändert nur der Admin.")
        zeile = self.kopf.layout()
        zeile.insertWidget(1, self.unter.titel_herausnehmen())
        zeile.addWidget(self.unter.ebene_segment)
        # Rand nur am Kopf: die Seiten behalten die volle Breite (zwei Kartenspalten ab 1150 px, test_ansicht)
        m = zeile.contentsMargins()
        zeile.setContentsMargins(design.ABSTAND_GROSS, m.top(), design.ABSTAND_GROSS, m.bottom())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, design.ABSTAND, 0, 0)
        lay.setSpacing(design.ABSTAND_KLEIN)
        lay.addWidget(self.kopf)
        lay.addWidget(self.leiste)
        lay.addWidget(self.unter, 1)
        self.schutz_anwenden()

    admin = False           # Admin-Lizenz: Kennzahlen, Auswertung (Hauptfenster.lizenz_anwenden)

    @property
    def offen(self):
        """Als Admin freigeschaltet (oder kein Admin-Passwort gesetzt)."""
        return not self.gesperrt()

    @offen.setter
    def offen(self, an):
        if an:
            self.sitzung.freischalten()
        else:
            self.sitzung.sperren()

    def gesperrt(self):
        """True, wenn die geschützten Seiten gerade gesperrt sind (Admin-Passwort gesetzt, nicht freigeschaltet)."""
        from . import admin_schutz
        return not admin_schutz.ist_admin(self.db, self.sitzung)

    def bereich_gesperrt(self, schluessel):
        """True, wenn der Bereich (Seite oder Tabelle, admin_schutz.bereiche) für diesen Platz gerade gesperrt ist."""
        from . import admin_schutz
        if schluessel in admin_schutz.HAUPT_SEITEN:
            return not admin_schutz.ist_haupt(self.db, self.sitzung)
        return schluessel in admin_schutz.gesperrt_hier(self.db, self.sitzung)       # mit Rolle (ERP-003)

    def oeffnen(self, passwort=None):
        """Freischalten mit dem Passwort aus der Schlossleiste (oder dem übergebenen): als Hauptadmin mit dem Admin-
        Passwort der Admin-Lizenz, dem Passwort der Einstellungen oder einem Notfallcode; als weiterer Admin mit dem
        eigenen Passwort (Seite Arbeitsplätze und Rechte, nur mit gültiger Lizenz). Ergebnis: freigeschaltet ja/nein."""
        from . import admin_schutz
        text = self.passwort.text() if passwort is None or isinstance(passwort, bool) else passwort
        self.passwort.clear()
        if self.pruefer(text):
            self.sitzung.freischalten(admin_schutz.HAUPTADMIN, self.schluessel_fuer(text))
        else:
            k, e = admin_schutz.admin_finden(self.db, text)
            if k is None:
                self.fehler.setText(e or "Passwort falsch.")
                return False
            if not self.lizenz_gueltig():
                self.fehler.setText("Für Admin-Rechte braucht dieser Arbeitsplatz eine gültige Lizenz.")
                return False
            from . import admin_signatur        # signiert seine Admin-Vorgaben (Systemprüfung SEC-01)
            self.sitzung.freischalten(k, admin_signatur.admin_schluessel(k, text, e))
            self.neues_passwort_noetig = k if e.get("neu") else ""
        self.fehler.clear()
        self.neu_laden()
        if self.neues_passwort_noetig and not self.stumm:
            self.mein_passwort(erstes=True)
        return True

    def mein_passwort(self, neu=None, erstes=False):
        """Weiterer Admin ändert sein Passwort (Pflicht nach dem Startpasswort: Abbrechen sperrt wieder)."""
        from . import admin_schutz
        k = self.sitzung.wer if self.sitzung.freigeschaltet else ""
        if not k or k == admin_schutz.HAUPTADMIN:
            return False
        if neu is None:
            from .admin_schutz_fenster import passwort_fragen
            neu = passwort_fragen(self, "Eigenes Admin-Passwort",
                                  ("Bitte jetzt ein eigenes Passwort festlegen (statt des Startpassworts), mindestens 6 "
                                   "Zeichen:") if erstes else "Neues Passwort (mindestens 6 Zeichen):")
            if neu is None:
                if erstes:
                    self.sperren()
                    self.fehler.setText("Erst mit eigenem Passwort freigeschaltet.")
                return False
        fehler = admin_schutz.passwort_aendern(self.db, k, neu, self.sitzung)
        if fehler:
            self.fehler.setText(fehler)
            if erstes:
                self.sperren()
            return False
        self.neues_passwort_noetig = ""
        return True

    def sperren(self):
        self.sitzung.sperren()
        self.schutz_anwenden()

    def schutz_anwenden(self):
        """Schutz auf alle Seiten: geschützte Einstellungen grau, geschützte Tabellen nicht änderbar, Schloss vor den
        geschützten Seiten in der Navigation, Schlossleiste passend zur gewählten Seite."""
        from . import admin_schutz
        from .admin_schutz_fenster import SCHLOSS, sperren
        from .einstellungen_nav import schluessel
        aktiv = admin_schutz.aktiv(self.db)
        zu = self.gesperrt()
        rolle = admin_schutz.rolle_gesperrt(self.db, self.sitzung)          # ERP-003: Bereiche der anderen Rolle
        schutz = admin_schutz.geschuetzt_liste(self.db) | rolle
        namen = admin_schutz.einstellungen_geschuetzt(self.db, sorted(schutz) if rolle else None) if zu else set()
        haupt = admin_schutz.ist_haupt(self.db, self.sitzung)
        for i in range(self.unter.count()):
            seite = self.unter.widget(i)
            k = getattr(seite, "schutz_bereich", None) or schluessel(seite)
            gesch = k in schutz
            self.unter.setTabText(i, f"{self.grundtitel[i]} {SCHLOSS}" if aktiv and gesch else self.grundtitel[i])
            if hasattr(seite, "schutz_setzen") and (isinstance(seite, EinstellungenSeite)
                                                    or getattr(seite, "schluessel", "") == "e_favoriten"):
                seite.schutz_setzen(namen)
            elif hasattr(seite, "schutz_setzen"):
                seite.schutz_setzen((not haupt) if k in admin_schutz.HAUPT_SEITEN else zu)
            else:
                sperren(seite, zu and gesch)
        admin = aktiv and not zu
        if isinstance(self.vorgaben, EinstellungenSammlung):
            self.vorgaben.admin_setzen(haupt and not self.passwort_in_lizenz)
        w = self.unter.currentWidget()
        aktuell = (getattr(w, "schutz_bereich", None) or schluessel(w)) if w is not None else ""
        wer = ""
        if admin and self.sitzung.freigeschaltet:
            k = self.sitzung.wer
            wer = k if k == admin_schutz.HAUPTADMIN else (admin_schutz.admins(self.db).get(k) or {}).get("name") or k
        gesperrt = (not haupt) if aktuell in admin_schutz.HAUPT_SEITEN else (zu and aktuell in schutz)
        self.leiste.anzeigen(aktiv, admin, gesperrt, wer)
        if self.nach_schutz:
            self.nach_schutz()

    def zeigen(self, seite):
        """Unterreiter auswählen (z. B. Vorgaben oder eine Stammdatenseite)."""
        self.unter.setCurrentWidget(seite)

    def neu_laden(self):
        w = self.unter.currentWidget()
        if hasattr(w, "neu_laden"):
            w.neu_laden()
        self.schutz_anwenden()


class StartSeite(QWidget):
    """Startseite als Übersicht: Angebote (neu, zuletzt bearbeitet), Stand der Stammdaten, Datensicherung."""
    ZULETZT = 8         # so viele zuletzt geänderte Angebote

    def __init__(self, fenster):
        from .angebot_fenster import AngeboteListe, _tabelle, _zeit, angebot_status
        from .angebot_oben import Aufklapper, karte
        super().__init__()
        self.f = fenster
        from . import bausteine, design
        self.version_text = f"{NAME} · Version {update.stand_text(fenster.updater.lokal)}"

        # Angebote: neu anlegen, Liste öffnen, zuletzt bearbeitete mit Doppelklick öffnen
        angebote, al = karte("Angebote")
        zeile = QHBoxLayout()
        self.angebote_knoepfe = []          # Neues Angebot / Aus STEP: nur mit Recht „Angebote bearbeiten“
        for text, ziel, primaer in (("Neues Angebot", lambda: fenster.angebote.neu(), True),
                                    ("Aus STEP …", lambda: fenster.angebote.neu_aus_step(), False),
                                    ("Alle Angebote", lambda: fenster.reiter.setCurrentWidget(fenster.angebote), False)):
            b = QPushButton(text)
            if primaer:
                b.setObjectName("primaer")
            if text == "Aus STEP …":
                b.setToolTip("Neues Angebot aus STEP-Dateien (oder STEP-Dateien hierher ziehen)")
            b.clicked.connect(lambda _=False, ziel=ziel: ziel())
            zeile.addWidget(b)
            if text != "Alle Angebote":
                self.angebote_knoepfe.append(b)
        zeile.addStretch(1)
        al.addLayout(zeile)
        self.angebote_karte = angebote
        al.addWidget(QLabel("<b>Zuletzt bearbeitet</b> (Doppelklick öffnet)"))
        self.zuletzt = AngeboteListe([("Angebot", "nummer", None, 110), ("Kunde", "kunde", None, 180),
                                      ("Status", angebot_status, None, 110),
                                      ("Verkaufspreis netto [€]", "vk_netto", 2, 110),
                                      ("Geändert am", lambda z: _zeit(z.get("geaendert")), None, 120)])
        self.zuletzt_ansicht = _tabelle(self.zuletzt, sortieren=False)
        self.zuletzt_ansicht.setEditTriggers(QAbstractItemView.NoEditTriggers)
        bausteine.moderne_tabelle(self.zuletzt_ansicht)      # ohne Zeilennummern und Gitter (UI-Masterplan P3)
        # die Kundenspalte bekommt die freie Breite, nicht „Geändert am“ (Prüfrundgang 13.11.2026, Punkt 5)
        self.zuletzt_ansicht.horizontalHeader().setStretchLastSection(False)
        self.zuletzt_ansicht.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.zuletzt_ansicht.doubleClicked.connect(
            lambda i: fenster.angebot_oeffnen(self.zuletzt.zeilen[i.row()]["id"]))
        al.addWidget(self.zuletzt_ansicht, 1)
        self.keine = QLabel("Noch keine Angebote. <b>Neues Angebot</b> legt das erste an, oder STEP-Dateien "
                            "hierher ziehen.")
        self.keine.setWordWrap(True)
        self.keine.setObjectName("nebentext")
        al.addWidget(self.keine)
        al.addStretch(0)                    # ohne Angebote: Knöpfe und Hinweis oben statt verteilt (L8)
        self.angebote_layout = al

        # Cockpit (Layout-Plan L21): Pipeline je Vorgang, Wiedervorlagen, Kennzahlen nur für Admin
        heute, hl = karte("Heute zu tun")
        # Vorgänge als Chips mit Zahl statt unterstrichener Links (UI-Masterplan P3, Muster Startseite): ein Klick
        # zeigt die Angebotsliste mit diesem Filter; self.pipeline hält Titel und Chips zusammen (Rechte blenden aus)
        self.pipeline = QWidget()
        pv = QVBoxLayout(self.pipeline)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(design.ABSTAND_KLEIN)
        self.pipeline_titel = QLabel("<b>Eigene Angebote</b>")
        pv.addWidget(self.pipeline_titel)
        self.pipeline_chips = bausteine.FlussLayout()
        self.pipeline_knoepfe = {}
        pv.addLayout(self.pipeline_chips)
        self.pipeline.setToolTip("Klick auf einen Vorgang zeigt die Angebotsliste mit diesem Filter")
        hl.addWidget(self.pipeline)
        self.wv_titel = QLabel()
        self.wv_titel.setWordWrap(True)
        hl.addWidget(self.wv_titel)
        self.wiedervorlage = QListWidget()
        # lange Zeilen umbrechen statt waagerecht zu blättern (Laptop-Test 29.11.2026)
        self.wiedervorlage.setWordWrap(True)
        self.wiedervorlage.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.wiedervorlage.setResizeMode(QListWidget.Adjust)
        self.wiedervorlage.setTextElideMode(Qt.ElideNone)
        self.wiedervorlage.setToolTip("Angebote zum Nachfassen: verschickt und seit einigen Tagen ohne Antwort, "
                                      "Gültigkeit endet bald, oder Wiedervorlage erreicht (Doppelklick öffnet)")
        self.wiedervorlage.itemActivated.connect(
            lambda it: fenster.angebot_oeffnen(it.data(Qt.ItemDataRole.UserRole)))
        hl.addWidget(self.wiedervorlage)
        self.wv_knoepfe = QWidget()          # Plan A9: für das markierte Angebot
        wk = QHBoxLayout(self.wv_knoepfe)
        wk.setContentsMargins(0, 0, 0, 0)
        for text, ziel in (("Öffnen", fenster.angebot_oeffnen), ("Nachfassen vermerken …", self.nachfassen),
                           ("Wiedervorlage …", self.wiedervorlage_setzen)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, ziel=ziel: self._wv_aktion(ziel))
            wk.addWidget(b)
        wk.addStretch(1)
        hl.addWidget(self.wv_knoepfe)
        # Notizen der Kollegen (gemeinsamer Ordner, Patrick 28.10.2026)
        self.notiz_titel = QLabel()
        hl.addWidget(self.notiz_titel)
        self.notizen = QListWidget()
        self.notizen.setToolTip("Notizen der Kollegen; Doppelklick öffnet das Angebot, „Erledigt“ nimmt die Notiz "
                                "aus der Liste")
        self.notizen.setMaximumHeight(120)
        self.notizen.itemActivated.connect(lambda it: self._notiz_oeffnen(it))
        hl.addWidget(self.notizen)
        self.notiz_knoepfe = QWidget()
        nk = QHBoxLayout(self.notiz_knoepfe)
        nk.setContentsMargins(0, 0, 0, 0)
        for text, ziel in (("Erledigt", self.notiz_erledigt), ("Antworten …", self.notiz_antworten)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, ziel=ziel: ziel())
            nk.addWidget(b)
        nk.addStretch(1)
        hl.addWidget(self.notiz_knoepfe)
        # Was die Automationen melden (03.11.2026): Wareneingang, Nachkalkulation prüfen, Preiswächter
        self.auto_titel = QLabel()
        self.auto_titel.setTextFormat(Qt.RichText)
        self.auto_titel.linkActivated.connect(lambda _: fenster.automatik_protokoll())
        hl.addWidget(self.auto_titel)
        self.automatik = QListWidget()
        self.automatik.setToolTip("Hinweise der Automationen; Doppelklick öffnet das Angebot bzw. die Prüfung der "
                                  "offenen Angebote")
        self.automatik.setMaximumHeight(100)
        self.automatik.itemActivated.connect(self._automatik_oeffnen)
        hl.addWidget(self.automatik)
        self.kennzahlen = QLabel()
        self.kennzahlen.setTextFormat(Qt.RichText)
        self.kennzahlen.setWordWrap(True)
        hl.addWidget(self.kennzahlen)
        # Laserzeit Soll/Ist je Maschine aus der Nachkalkulation (Optimierungsplan D2), erst ab 3 Aufträgen
        self.laserzeit = QLabel()
        self.laserzeit.setTextFormat(Qt.RichText)
        self.laserzeit.setWordWrap(True)
        self.laserzeit.setToolTip("Summe der erfassten Laserzeit (Ist) gegen die geplante (Soll) aller nachkalkulierten "
                                  "Aufträge je Maschine. Plus = länger als geplant. Ab 10 % Abweichung farbig; "
                                  "Vorschübe anpassen unter Einstellungen → Kennwerte lernen.")
        hl.addWidget(self.laserzeit)
        # Auslastung dieser und der nächsten Wochen je Maschine (Plan Maschinenauslastung 10.11.2026); gerechnet kurz
        # nach dem Anzeigen, damit die Startseite sofort da ist
        from .auslastung_ansicht import AuslastungKachel
        self.auslastung_kachel = AuslastungKachel()
        self.auslastung_kachel.geklickt.connect(lambda: fenster.auslastung_seite())
        self.auslastung_kachel.hide()
        self.auslastung_uhr = QTimer(self)
        self.auslastung_uhr.setSingleShot(True)
        self.auslastung_uhr.timeout.connect(self.auslastung_laden)
        hl.addWidget(self.auslastung_kachel)
        hl.addStretch(1)

        # Stammdaten: Herkunft, Stand, Anzahl je Tabelle
        stamm, sl = karte("Stammdaten")
        self.stamm = QLabel()
        self.stamm.setWordWrap(True)
        self.stamm.setTextInteractionFlags(Qt.TextSelectableByMouse)
        sl.addWidget(self.stamm)
        self.stamm_tabellen = QLabel()       # Anzahl je Tabelle nur bei Bedarf (L8)
        self.stamm_tabellen.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.stamm_aufklapper = Aufklapper("Tabellen", self.stamm_tabellen)
        sl.addWidget(self.stamm_aufklapper)
        b = QPushButton("Einstellungen öffnen")
        b.clicked.connect(lambda: fenster.reiter.setCurrentWidget(fenster.bereich))
        zeile = QHBoxLayout()
        zeile.addWidget(b)
        zeile.addStretch(1)
        sl.addLayout(zeile)
        sl.addStretch(1)

        # Datensicherung und Datendatei
        sicherung, dl = karte("Daten und Sicherung")
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        dl.addWidget(self.info)
        knoepfe = QHBoxLayout()
        for text, ziel in (("Datensicherung erstellen", fenster.sicherung_erstellen),
                           ("Sicherung wiederherstellen …", fenster.wiederherstellen_dialog),
                           ("Datenordner öffnen", fenster.datenordner_oeffnen)):
            b = QPushButton(text)
            b.clicked.connect(ziel)
            knoepfe.addWidget(b)
        knoepfe.addStretch(1)
        dl.addLayout(knoepfe)
        # Fehler seit gestern mit Knopf Support-Paket (Optimierungsplan E1)
        fz = QHBoxLayout()
        self.fehler = QLabel()
        self.fehler.setTextFormat(Qt.RichText)
        self.fehler.setWordWrap(True)
        fz.addWidget(self.fehler, 1)
        self.support_knopf = QPushButton("Support-Paket …")
        self.support_knopf.setToolTip("ZIP mit Fehlerprotokoll, Version und Einstellungen (ohne Kunden und Preise) "
                                      "für den Support erstellen")
        self.support_knopf.clicked.connect(lambda: fenster.support_paket())
        fz.addWidget(self.support_knopf)
        dl.addLayout(fz)
        # Lager unter Meldebestand (Plan PROfirst H2): nur mit Lager und unterschrittenem Meldebestand sichtbar
        self.meldebestand = QLabel()
        self.meldebestand.setObjectName("meldebestand")
        self.meldebestand.setWordWrap(True)
        stil.textrolle(self.meldebestand, "warn")
        self.meldebestand.setVisible(False)
        dl.addWidget(self.meldebestand)

        # Angebotsvolumen der letzten 6 Monate (Entwurf 4 „Premium Kalkulation“, Dashboard): angeboten und beauftragt
        from .startseite_karten import VolumenDiagramm
        volumen, vl = karte("Angebotsvolumen")
        self.volumen = VolumenDiagramm()
        vl.addWidget(self.volumen)
        self.volumen_text = QLabel()
        self.volumen_text.setObjectName("nebentext")
        self.volumen_text.setMinimumWidth(1)       # eine Zeile; schmaler wird sie abgeschnitten statt zu überlappen
        vl.addWidget(self.volumen_text)
        self.volumen_karte = volumen

        # Neue Anfragen aus dem Anfrage-Ordner (Plan W6a), über den Angeboten; nur mit Einstellung sichtbar
        from .anfragen_karte import AnfragenKarte
        self.anfragen = AnfragenKarte(fenster)
        # Schnellzugriffe (Design- und Layout-Update 19.11.2026): eigene Auswahl aus der Aktionsbibliothek
        from .startseite_karten import SchnellKarte
        self.schnell = SchnellKarte(fenster)
        lay = QVBoxLayout(self)
        # Seitenkopf (UI Next Level Phase 2): Begrüßung, Datum und Version, „Dashboard anpassen“ rechts
        anpassen = QPushButton("Dashboard anpassen …")
        anpassen.setToolTip("Karten ein- und ausblenden und per Drag & Drop anordnen")
        anpassen.clicked.connect(lambda: fenster.startseite_anpassen())
        self.kopf = bausteine.seitenkopf(self.begruessung(), self._untertitel(), [anpassen])
        lay.addWidget(self.kopf)
        # Hinweisband über die volle Breite, solange die Stammdaten Beispielwerte sind (vorher roter Text in der Karte)
        self.beispiel_band = bausteine.hinweisband(
            "<b>Die Stammdaten sind Beispielwerte.</b> Bitte unter Einstellungen durch die eigenen Werte ersetzen "
            "(Stundensätze, Maschinen, Material).", "warnung", "Einstellungen öffnen",
            lambda: fenster.reiter.setCurrentWidget(fenster.bereich), schliessen=True)
        self.beispiel_band.setVisible(False)
        lay.addWidget(self.beispiel_band)
        from .kacheln import KachelZeile         # U5: Kennzahlen als Kacheln für alle (Marge nur Admin, unten)
        self.kacheln = KachelZeile()
        self.kacheln.geklickt.connect(self._kachel_geklickt)
        from .kacheln import AUFTRAG_KACHELN       # Aufträge (Auftragsworkflow, Paket 7)
        self.auftrag_kacheln = KachelZeile(AUFTRAG_KACHELN)
        self.auftrag_kacheln.geklickt.connect(self._auftrag_kachel)
        from .kacheln import ANFRAGEN_KACHELN       # Anfragen (Paket 6): gefüllt von der Seite Anfragen
        self.anfragen_kacheln = KachelZeile(ANFRAGEN_KACHELN)
        self.anfragen_kacheln.geklickt.connect(self._anfragen_kachel)
        self.anfragen_kacheln.setVisible(False)
        # Dashboard (19.11.2026): jede Karte steckt in einer Hülle; die Anordnung (werkzeugleiste.startseite) setzt die
        # Hüllen in die Bereiche oben/links/rechts und blendet nicht gewählte aus. Die Karten selbst behalten ihre
        # eigene Sichtbarkeit (Rechte, Funktionen, „nur mit Daten“).
        from .startseite_karten import Huelle
        self.huellen = {k: Huelle(w, lambda: self.spalten_pruefen()) for k, w in (
            ("kacheln", self.kacheln), ("auftrag_kacheln", self.auftrag_kacheln),
            ("anfragen_kacheln", self.anfragen_kacheln), ("anfragen", self.anfragen.karte), ("angebote", angebote),
            ("volumen", volumen), ("heute", heute), ("schnellzugriffe", self.schnell), ("stammdaten", stamm), ("sicherung", sicherung))}
        # Karten in einem Rollbereich: die Startseite verlangt so nie mehr Höhe als der Bildschirm hat, sonst wächst
        # das maximierte Fenster beim Reiterwechsel über den Rand (Patrick 20.11.2026: „Maximierter Bildschirm darf
        # sich nicht verändern“)
        flaeche = QWidget()
        fl = QVBoxLayout(flaeche)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.setSpacing(10)
        rollen_bereich = QScrollArea()
        rollen_bereich.setObjectName("startseite_rollbereich")
        rollen_bereich.setWidgetResizable(True)
        rollen_bereich.setFrameShape(QFrame.NoFrame)
        rollen_bereich.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        rollen_bereich.setWidget(flaeche)
        lay.addWidget(rollen_bereich, 1)
        self.oben = QVBoxLayout()
        self.oben.setSpacing(10)
        fl.addLayout(self.oben)
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(10)
        rechts = QWidget()
        rl = QVBoxLayout(rechts)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(10)
        raster = QGridLayout()
        raster.setSpacing(10)
        raster.addWidget(links, 0, 0)
        raster.addWidget(rechts, 0, 1)
        raster.setColumnStretch(0, 3)
        raster.setColumnStretch(1, 2)
        self.links_spalte, self.rechts_spalte, self.raster = links, rechts, raster
        fl.addLayout(raster, 1)
        self.karten_anordnen()
        self.setAcceptDrops(True)
        self.neu_laden()

    def begruessung(self, jetzt=None):
        """„Guten Morgen, Name“ (bis 11 Uhr), „Guten Tag“, ab 18 Uhr „Guten Abend“; Name des angemeldeten Benutzers."""
        jetzt = jetzt or datetime.datetime.now()
        gruss = "Guten Morgen" if jetzt.hour < 11 else "Guten Abend" if jetzt.hour >= 18 else "Guten Tag"
        try:
            from . import rollen
            name = rollen.name(self.f.db)
        except Exception:           # noqa: BLE001
            name = ""
        return f"{gruss}, {name}" if name else gruss

    def _untertitel(self, heute=None):
        heute = heute or datetime.date.today()
        tage = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
        monate = ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
                  "November", "Dezember")
        return f"{tage[heute.weekday()]}, {heute.day}. {monate[heute.month - 1]} {heute.year} · {self.version_text}"

    def karten_anordnen(self):
        """Karten nach der Anordnung des Benutzers (Dashboard anpassen) in die Bereiche setzen; nicht gewählte
        ausblenden."""
        from . import werkzeugleiste
        anordnung = werkzeugleiste.startseite(self.f.db)
        ziele = {"oben": self.oben, "links": self.links_spalte.layout(), "rechts": self.rechts_spalte.layout()}
        for h in self.huellen.values():
            h.gewaehlt = False
            h.hide()
            h.setParent(None)
        for lay in ziele.values():
            while lay.count():
                lay.takeAt(0)
        for bereich, karten in anordnung.items():
            for karte in karten:
                h = self.huellen[karte]
                # die Liste „zuletzt bearbeitet“ und die Wiedervorlage bekommen den freien Platz (L8)
                ziele[bereich].addWidget(h, 1 if karte in ("angebote", "heute") else 0)
                h.gewaehlt = True
                h.aktualisieren()
        for lay in (self.links_spalte.layout(), self.rechts_spalte.layout()):
            lay.addStretch(0)
        self.schnell.neu_laden()
        self.spalten_pruefen()
        return anordnung

    def spalten_pruefen(self):
        """Spalte ohne sichtbare Karte ausblenden (z. B. ohne Recht „Angebote sehen“ oder alles nach rechts)."""
        sehen = getattr(self, "_sehen", True)
        for n, spalte in enumerate((self.links_spalte, self.rechts_spalte)):
            voll = any(h.parent() is spalte and h.inhalt_sichtbar() and (sehen or k not in ("angebote", "anfragen", "volumen"))
                       for k, h in self.huellen.items())
            spalte.setVisible(voll)
            self.raster.setColumnStretch(n, (3, 2)[n] if voll else 0)

    def rolle_anwenden(self):
        """Benutzerverwaltung (rollen.py): ohne Recht „Angebote sehen“ (z. B. Mitarbeiter Produktion) keine Angebote,
        Preise und Vertriebszahlen auf der Startseite; ohne „bearbeiten“ kein neues Angebot (Prüfdurchgang 15.11.2026).
        Ohne Benutzerverwaltung darf jeder alles, es bleibt wie bisher."""
        from . import rollen
        sehen = rollen.darf(self.f.db, rollen.B_ANGEBOTE, rollen.SEHEN)
        bearbeiten = rollen.darf(self.f.db, rollen.B_ANGEBOTE) and not self.f.db.nur_lesen
        self.angebote_karte.setVisible(sehen)
        self.volumen_karte.setVisible(sehen)     # Verkaufspreise wie in der Angebotsliste: nur mit „Angebote sehen“
        self._sehen = sehen
        if hasattr(self, "links_spalte"):           # ohne Angebote (und Anfragen) keine leere linke Spalte
            self.spalten_pruefen()
        for b in self.angebote_knoepfe:
            b.setEnabled(bearbeiten)
        if not sehen:
            for w in (self.pipeline, self.wv_titel, self.wiedervorlage, self.wv_knoepfe, self.kennzahlen,
                      self.kacheln):
                w.setVisible(False)
        self.setAcceptDrops(bearbeiten)

    # STEP-Dateien oder Ordner auf die Startseite ziehen: neues Angebot (Plan Arbeitsabläufe W11)
    def dragEnterEvent(self, ereignis):
        from .angebot_fenster import step_neu_pfade
        if step_neu_pfade(ereignis):
            ereignis.acceptProposedAction()

    def dropEvent(self, ereignis):
        from .angebot_fenster import step_drop, step_neu_pfade
        pfade = step_neu_pfade(ereignis)
        if pfade:
            step_drop(self.f, ereignis, self, lambda: self.f.angebote.neu_aus_step(pfade))

    def neu_laden(self):
        """Startseite füllen. Verdeckt (Programmstart im Reiter Angebote, Aktualisieren aus anderen Reitern) nur als
        veraltet merken und beim nächsten Zeigen füllen: Cockpit, Automatik und Einsichten brauchen bei 1.000
        Angeboten ~0,9 s (Messung 10.11.2026), die sonst jeder Start und jede Änderung im Hintergrund kostete.
        Im Selbsttest (stumm) sofort, wie bisher."""
        if not self.f.stumm and not self.isVisible():
            self._veraltet = True
            return
        self._veraltet = False
        self._neu_laden()

    def showEvent(self, ereignis):
        super().showEvent(ereignis)
        if getattr(self, "_veraltet", False):
            from . import tempo
            self._veraltet = False
            with tempo.abschnitt("Startseite füllen"):
                self._neu_laden()

    def _neu_laden(self):
        db = self.f.db
        herkunft = db.einstellung("stammdaten_herkunft") or "–"
        stand = db.einstellung("stammdaten_stand") or ""
        if stand:
            stand = datetime.datetime.fromisoformat(stand).strftime("%d.%m.%Y %H:%M")
        warnung = ""
        beispiel = herkunft == "Beispieldaten"
        if beispiel:                # Hinweis steht groß im Band oben; in der Karte nur kurz
            warnung = "<p><b>Beispielwerte</b>, bitte durch die eigenen ersetzen.</p>"
        if getattr(self, "_band_zustand", None) != beispiel:    # „Später“ blendet bis zur nächsten Änderung aus
            self._band_zustand = beispiel
            self.beispiel_band.setVisible(beispiel)
        self.kopf.titel.setText(self.begruessung())
        self.kopf.untertitel.setText(self._untertitel())
        tabellen = [(t.titel, db.anzahl(t.name)) for t in TABELLEN]
        haelfte = (len(tabellen) + 1) // 2           # zwei Spalten: kurze Liste statt einer langen
        zeilen = "".join(
            "<tr>" + "".join(f"<td>{t}</td><td align='right' style='padding-right:18px'><b>{n}</b></td>"
                             for t, n in tabellen[i::haelfte]) + "</tr>" for i in range(haelfte))
        self.stamm.setText(f"<p>{herkunft} (Stand {stand})</p>{warnung}")
        self.stamm_tabellen.setText(f"<table cellpadding='2'>{zeilen}</table>")
        self.stamm_aufklapper.setze_titel(f"{len(tabellen)} Tabellen, {sum(n for _, n in tabellen)} Einträge")
        # kurze Statuszeile statt Dateipfad (UI-Masterplan P3); der Pfad steht im Tooltip und unter Daten und
        # Sicherung → Datenbank
        self.info.setText("✓ Täglich automatische Sicherung · vor großen Änderungen zusätzlich eine Sicherung erstellen")
        self.info.setToolTip(f"Datendatei: {db.pfad}{self.f.datenort_text()}")
        self.fehler_laden()
        self.meldebestand_laden()
        self.anfragen.neu_laden()
        alle = db.angebote()
        self.cockpit_laden(alle)
        zuletzt = sorted(alle, key=lambda z: z.get("geaendert") or "", reverse=True)[:self.ZULETZT]
        self.zuletzt.setzen(zuletzt)
        self.zuletzt_ansicht.setVisible(bool(zuletzt))
        self.keine.setVisible(not zuletzt)
        self.angebote_layout.setStretch(self.angebote_layout.count() - 1, 0 if zuletzt else 1)

    def cockpit_laden(self, alle):
        from . import cockpit
        from .ausgabe import euro_text
        from .staffel_einzelangebot import ein_vorgang       # Haupt- und Einzelangebote der Stufen: ein Vorgang
        vorgaenge = ein_vorgang(alle)           # Pipeline und Kennzahlen; die Wiedervorlage bleibt je Angebot
        self.pipeline_werte = cockpit.pipeline(vorgaenge)
        daten = cockpit.volumen(vorgaenge)
        self.volumen.setzen(daten)
        angeboten, beauftragt = sum(x[1] for x in daten), sum(x[2] for x in daten)
        blau, gruen = stil.farbe(design.PREIS_BALKEN[3]).name(), stil.farbe(design.GRUEN).name()
        self.volumen_text.setText(f"<span style='color:{blau}'>■</span> angeboten {euro_text(angeboten)} €&nbsp;&nbsp; "
                                  f"<span style='color:{gruen}'>■</span> beauftragt {euro_text(beauftragt)} € "
                                  f"(6 Monate, eigene Angebote, netto)" if angeboten else
                                  "Noch keine Angebote mit Verkaufspreis in den letzten 6 Monaten.")
        self.pipeline_setzen([(v, f"{v}  {n}" + (f" · {euro_text(summe)} €" if summe else ""))
                              for v, n, summe in self.pipeline_werte])
        self.wiedervorlagen = cockpit.wiedervorlagen(alle, self.f.db.einstellung("gueltigkeit"),
                                                     nachfassen=self.f.db.einstellung("nachfassen_tage"))
        self.wiedervorlage.clear()
        from . import lernen
        try:                        # I2: geschätzte Auftragschance, die aussichtsreichsten (Chance × Wert) zuerst
            self.chancen = lernen.chancen(alle) if funktionen.an(funktionen.CHANCE) else {}
        except Exception:
            self.chancen = {}
        if self.chancen:
            self.wiedervorlagen.sort(key=lambda w: -self.chancen.get(w.z["id"], 0) * (
                w.z.get("vk_netto") if isinstance(w.z.get("vk_netto"), (int, float)) else 0))
        for w in self.wiedervorlagen:
            z, rest = w.z, w.rest
            wann = (f"seit {-rest} Tagen fällig" if rest < -1 else "seit gestern fällig" if rest == -1
                    else "heute fällig" if rest == 0 else f"in {rest} Tagen" if rest > 1 else "morgen")
            c = self.chancen.get(z["id"])
            chance = f"  (Chance ca. {100 * c:.0f} %)" if c is not None else ""    # vorn, damit sie sichtbar bleibt
            it = QListWidgetItem(f"{z.get('nummer') or ''}  {z.get('kunde') or ''}{chance}  –  "
                                 f"{', '.join(w.gruende)} ({wann})")
            it.setData(Qt.ItemDataRole.UserRole, z["id"])
            it.setToolTip(it.text())
            if rest < 0:
                it.setForeground(QBrush(stil.farbe(design.ROT)))
            self.wiedervorlage.addItem(it)
        n = len(self.wiedervorlagen)
        self.wv_titel.setText(f"<b>Wiedervorlage</b> ({n})" if n else
                              "<b>Wiedervorlage:</b> nichts fällig")
        nachfassen = funktionen.an(funktionen.WIEDERVORLAGE)  # Funktion ausgeschaltet: keine Wiedervorlage
        self.wv_titel.setVisible(nachfassen)
        self.wiedervorlage.setVisible(bool(n) and nachfassen)
        self.wv_knoepfe.setVisible(bool(n) and nachfassen)
        self.kacheln.setzen(self.pipeline_werte, cockpit.kennzahlen(vorgaenge), sum(1 for w in self.wiedervorlagen
                                                                                     if w.rest <= 0), euro_text)
        self.kacheln.kacheln["wiedervorlage"].setVisible(nachfassen)
        self.auftraege_laden()
        self.notizen_laden()
        self.automatik_laden()
        self.laserzeit_laden()
        if not self.f.stumm:
            self.auslastung_uhr.start(1500)
        admin = bool(getattr(self.f, "bereich", None) and self.f.bereich.admin)
        self.kennzahlen.setVisible(admin)
        if admin:
            k = cockpit.kennzahlen(vorgaenge)
            quote = f"{k['trefferquote'] * 100:.0f} %" if k["trefferquote"] is not None else "–"
            schnitt = f"{euro_text(k['durchschnitt'])} €" if k["durchschnitt"] is not None else "–"
            self.kennzahlen.setText(
                f"<b>Letzte {k['zeitraum']} Tage</b> (nur Admin): {k['angebote']} Angebote, "
                f"{euro_text(k['summe'])} € angeboten, Ø {schnitt}; {k['beauftragt']} beauftragt "
                f"({euro_text(k['auftragswert'])} €), Trefferquote {quote}"
                + (f", {k['abgelehnt']} verloren ({euro_text(k['abgelehnt_wert'])} €)" if k.get("abgelehnt") else "")
                + (f", Ø Gewinn {k['gewinn_mittel']:.1f} %".replace(".", ",") if k.get("gewinn_mittel") is not None
                   else "")
                + (f", Umsatzpotenzial offen {euro_text(k['potenzial'])} €" if k.get("potenzial") else "")
                + self._reaktion_text(alle))

        self.rolle_anwenden()
    def _reaktion_text(self, alle):
        """V1 (Vorschläge 11.11.2026): mittlere Reaktionszeit Anfrage bis Angebot der letzten 30 Tage."""
        from . import feiertage, vertrieb
        try:
            r = vertrieb.reaktion_kennzahl(alle, self.f.db.anfrage_eingaenge(),
                                           self.f.db.einstellung("versand_bundesland") or feiertage.VORGABE)
        except Exception:
            r = None
        self.reaktion = r
        if not r:
            return ""
        return (f"; Reaktionszeit Anfrage bis Angebot Ø {vertrieb.stunden_text(r['mittel'])} "
                f"({r['n']} Angebote, letzte {vertrieb.REAKTION_TAGE} Tage)")

    def meldebestand_laden(self):
        """Hinweis „Lager unter Meldebestand“ (Plan PROfirst H2)."""
        from . import lager
        try:
            t = lager.meldebestand_text(self.f.db)
        except Exception:
            t = ""
        self.meldebestand.setText(t)
        self.meldebestand.setVisible(bool(t))
        return t

    def fehler_laden(self, jetzt=None):
        """„N Fehler seit gestern“ aus Daten/Protokoll/fehler.log (Optimierungsplan E1); Knopf Support-Paket nur mit
        Fehlern. jetzt: für Tests."""
        from . import protokoll
        jetzt = jetzt or datetime.datetime.now()
        seit = datetime.datetime.combine(jetzt.date() - datetime.timedelta(days=1), datetime.time())
        try:
            self.fehler_liste = protokoll.fehler_seit(Path(self.f.db.pfad).parent / "Protokoll", seit)
        except Exception:
            self.fehler_liste = []
        n = len(self.fehler_liste)
        if n:
            zuletzt = self.fehler_liste[-1]
            self.fehler.setText(f"<b style='color:{design.ROT}'>{n} Fehler seit gestern</b> · zuletzt "
                                f"{zuletzt[0]:%d.%m. %H:%M}: {html.escape(zuletzt[1])}")
            self.fehler.setToolTip("\n".join(f"{z:%d.%m. %H:%M}  {t}" for z, t in self.fehler_liste[-10:]))
        else:
            self.fehler.setText(f"<span style='color:{design.TEXT_GRAU}'>Keine Fehler seit gestern</span>")
            self.fehler.setToolTip("")
        self.support_knopf.setVisible(bool(n))

    def auslastung_laden(self, heute=None):
        """Kachel Auslastung füllen; unsichtbar ohne beauftragte Aufträge oder mit ausgeschalteter Funktion."""
        zeigen = False
        try:
            if funktionen.an("funktion_auslastung"):
                zeigen = self.auslastung_kachel.laden(self.f.db, heute)
        except Exception:               # die Kachel ist nie wichtiger als die Startseite
            zeigen = False
        self.auslastung_kachel.setVisible(zeigen)
        return zeigen

    def laserzeit_laden(self):
        """Laserzeit Soll/Ist je Maschine (Optimierungsplan D2), nur mit genug nachkalkulierten Aufträgen."""
        from . import nachkalkulation
        try:
            self.laserzeit_werte = nachkalkulation.laserzeit_je_maschine(self.f.db)
        except Exception:
            self.laserzeit_werte = []
        teile = []
        for w in self.laserzeit_werte:
            p = w["prozent"]
            farbe = design.ROT if p >= 10 else design.GRUEN if p <= -10 else None
            wert = f"{p:+.0f} %".replace("-", "−")
            wert = f"<b style='color:{farbe}'>{wert}</b>" if farbe else f"<b>{wert}</b>"
            teile.append(f"{html.escape(str(w['maschine']))} {wert} ({w['n']} Aufträge)")
        self.laserzeit.setText("<b>Laserzeit Ist gegen Soll:</b> " + " · ".join(teile) if teile else "")
        self.laserzeit.setVisible(bool(teile))

    def automatik_laden(self):
        """Hinweise der Automationen (automatik.aufgaben) unter „Heute“."""
        from . import automatik
        try:
            self.automatik_aufgaben = automatik.aufgaben(self.f.db)
        except Exception:
            self.automatik_aufgaben = []
        self.automatik.clear()
        for a in self.automatik_aufgaben:
            it = QListWidgetItem(a["text"])
            it.setData(Qt.ItemDataRole.UserRole, a)
            self.automatik.addItem(it)
        n = len(self.automatik_aufgaben)
        self.auto_titel.setText(f"<b>Automatik</b> ({n}) · <a href='p'>Protokoll …</a>" if n else
                                f"<span style='color:{design.TEXT_GRAU}'>Automatik: nichts zu prüfen · <a href='p'>Protokoll …"
                                "</a></span>")
        self.automatik.setVisible(bool(n))

    def _automatik_oeffnen(self, it):
        a = it.data(Qt.ItemDataRole.UserRole) or {}
        if a.get("angebot_id"):
            self.f.angebot_oeffnen(a["angebot_id"])
        elif a.get("art") == "preiswaechter":
            self.f.offene_pruefen()
        elif a.get("art") in ("kennwerte", "muster"):
            self.f.lernzentrale()
        elif a.get("art") == "verlust":
            self.f.angebots_auswertung()
        elif a.get("art") == "schweiss_richtwerte":
            self.f.schweiss_richtwerte_neu()
        elif a.get("art") == "still":
            self.f.stiller_kunde(a.get("kundennr"))

    def notizen_laden(self):
        """Offene Notizen der Kollegen: fällige zuerst, mit Wiedervorlage in der Zukunft grau."""
        offen = sorted(teilen.notizen(self.f.db, offen_nur=True), key=lambda n: not n["faellig_jetzt"])
        self.notizen.clear()
        for n in offen:
            wann = ""
            if n.get("faellig"):
                wann = f" · Wiedervorlage {datetime.date.fromisoformat(n['faellig']):%d.%m.%Y}"
            it = QListWidgetItem(f"{n['von']}: {n['notiz']}" + (f"  (Angebot {n['nummer']})" if n.get("nummer") else "")
                                 + wann)
            it.setData(Qt.ItemDataRole.UserRole, n["id"])
            if not n["faellig_jetzt"]:
                it.setForeground(self.notizen.palette().placeholderText())
            self.notizen.addItem(it)
        faellig = sum(1 for n in offen if n["faellig_jetzt"])
        self.notiz_titel.setText(f"<b>Notizen von Kollegen</b> ({faellig})" if offen else "")
        for w in (self.notiz_titel, self.notizen, self.notiz_knoepfe):
            w.setVisible(bool(offen))

    def _notiz(self, it=None):
        it = it or self.notizen.currentItem() or (self.notizen.item(0) if self.notizen.count() else None)
        nid = it.data(Qt.ItemDataRole.UserRole) if it else None
        return next((n for n in teilen.notizen(self.f.db) if n["id"] == nid), None)

    def _notiz_oeffnen(self, it):
        n = self._notiz(it)
        a = next((z for z in self.f.db.angebote() if n and z.get("nummer") == n.get("nummer")), None)
        if a:
            self.f.angebot_oeffnen(a["id"])

    def notiz_erledigt(self):
        n = self._notiz()
        if n:
            teilen.notiz_erledigt(self.f.db, n["id"])
            self.notizen_laden()

    def notiz_antworten(self):
        from . import teilen_fenster
        n = self._notiz()
        if not n:
            return False
        a = next((z for z in self.f.db.angebote() if z.get("nummer") == n.get("nummer")), None)
        return teilen_fenster.notiz_senden(self.f, a["id"] if a else None, vorschlag=n["von"])

    def _wv_aktion(self, ziel):
        it = self.wiedervorlage.currentItem() or (self.wiedervorlage.item(0) if self.wiedervorlage.count() else None)
        if it is None:
            return None
        return ziel(it.data(Qt.ItemDataRole.UserRole))

    def nachfassen(self, angebot_id):
        from .nachfassen_dialog import nachfassen_dialog
        return nachfassen_dialog(self.f, angebot_id, self)

    def wiedervorlage_setzen(self, angebot_id):
        from .nachfassen_dialog import wiedervorlage_dialog
        return wiedervorlage_dialog(self.f, angebot_id, self)

    def auftraege_laden(self):
        """Kacheln der Aufträge (Paket 7): nur mit Seite Aufträge, Recht Aufträge sehen und mindestens einem Auftrag."""
        from . import auftrag_auswertung, rollen
        from .ausgabe import euro_text
        from .kacheln import auftraege_setzen
        f = self.f
        an = (hasattr(f, "auftraege_an") and f.auftraege_an() and rollen.darf(f.db, rollen.B_AUFTRAEGE, rollen.SEHEN)
              and f.db.con.execute("SELECT 1 FROM auftrag_kopf LIMIT 1").fetchone() is not None)
        self.auftrag_kacheln.setVisible(bool(an))
        if an:
            auftraege_setzen(self.auftrag_kacheln, auftrag_auswertung.dashboard(f.db), euro_text)

    def _auftrag_kachel(self, schluessel):
        f = self.f
        if schluessel == "produktion" and f.reiter.isTabVisible(f.reiter.indexOf(f.produktion)):
            f.reiter.setCurrentWidget(f.produktion)
            return
        status, termin = {"offen": ("Offen", "Alle Termine"), "verzoegert": ("Verzögert", "Alle Termine"),
                          "qs": ("Qualitätskontrolle", "Alle Termine"), "lieferbar": ("Fertiggestellt", "Alle Termine"),
                          "woche": ("Offen", "Diese Woche")}.get(schluessel, ("Offen", "Alle Termine"))
        f.reiter.setCurrentWidget(f.auftraege)
        f.auftraege.filter_setzen(status, termin)

    def anfragen_kacheln_setzen(self, zahlen):
        """Kacheln der Anfragen (Paket 6): nur wenn die Seite Anfragen zu sehen ist und etwas offen ist."""
        from .kacheln import anfragen_setzen
        f = self.f
        seite = getattr(f, "anfragen_seite", None)
        try:
            an = seite is not None and f.reiter.isTabVisible(f.reiter.indexOf(seite))
        except Exception:           # noqa: BLE001
            an = False
        an = an and any(zahlen.values())       # nichts offen: keine eigene Zeile (Platz auf kleinen Bildschirmen)
        self.anfragen_kacheln.setVisible(bool(an))
        if an:
            anfragen_setzen(self.anfragen_kacheln, zahlen)

    def _anfragen_kachel(self, schluessel):
        seite = getattr(self.f, "anfragen_seite", None)
        if seite is None:
            return
        self.f.reiter.setCurrentWidget(seite)
        seite.filter_setzen(schluessel)

    def _kachel_geklickt(self, schluessel):
        if schluessel in ("Entwurf", "Verschickt", "Beauftragt"):
            self.vorgang_zeigen(schluessel)
        elif schluessel == "wiedervorlage" and self.wiedervorlage.count():
            self.wiedervorlage.setCurrentRow(0)
            self.wiedervorlage.setFocus()

    def pipeline_setzen(self, eintraege):
        """Chips der Vorgänge [(Vorgang, Text)] setzen; vorhandene Knöpfe werden weiterverwendet."""
        for v, text in eintraege:
            b = self.pipeline_knoepfe.get(v)
            if b is None:
                b = self.pipeline_knoepfe[v] = QPushButton()
                b.setObjectName("statuschip")
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=False, v=v: self.vorgang_zeigen(v))
                self.pipeline_chips.addWidget(b)
            b.setText(text)
        for v, b in self.pipeline_knoepfe.items():
            b.setVisible(any(v == e[0] for e in eintraege))

    def pipeline_text(self):
        """Text der Vorgänge wie angezeigt (Tests, Befehlssuche)."""
        return " · ".join(b.text() for b in self.pipeline_knoepfe.values() if not b.isHidden())

    def vorgang_zeigen(self, v):
        """Angebotsliste mit dem Filter des Vorgangs (nur eigene Angebote wie in der Pipeline)."""
        from .angebot_fenster import MEINE
        a = self.f.angebote
        a.suche.clear()
        if a.wer_filter.findText(MEINE) >= 0:
            a.wer_filter.setCurrentText(MEINE)
        a.vorgang_filter.setCurrentText(v)
        self.f.reiter.setCurrentWidget(a)


class Hauptfenster(QMainWindow):
    def __init__(self, db, programmordner=None, stumm=False, orte=None, lizenz=None):
        from .angebot_fenster import AngeboteSeite
        super().__init__()
        self.db = db
        from . import erp
        erp.db_setzen(db)           # Anzeigename des ERP-Systems (Patrick 30.11.2026)
        from . import rollen        # Benutzer und Rollen (Plan Auftragsworkflow, Paket 6)
        self.rollen_sitzung = rollen.Sitzung()
        rollen.SITZUNG = self.rollen_sitzung
        self.lizenz = lizenz        # lizenz.LizenzStelle oder None (voller Zugriff, keine Hinweise)
        self._anmeldung = None      # zugang_anmeldung.Anmeldung (Zugangssystem Paket C), beim ersten Gebrauch
        self.sperr_waechter = None  # zugang_fenster.Waechter: Sperre nach Inaktivität (self.waechter = Verbindung)
        hilfe.einrichten(db)
        self.programmordner = Path(programmordner or Path(__file__).resolve().parent.parent)
        self.orte = orte            # orte.Orte (Datenort portabel/installiert, Vorgabe der Ablage) oder None
        db.dokumente_ablage = self.ablage       # Schritt 4: Angebotsdokumente mit jeder Sicherung spiegeln
        # Schritt 5: Verbindung überwachen, bei Abbruch neu verbinden, gemerkte Eingaben nachtragen
        self.waechter = verbindung_waechter.Waechter(self) if not stumm else None
        self.stumm = stumm          # Selbsttest: keine Rückfragen und Meldungsfenster
        self.step_drop_laeuft = False   # STEP-Import nach Drag & Drop läuft (angebot_fenster.step_drop)
        self.offen = {}             # Angebots-ID -> AngebotSeite
        from . import protokoll
        protokoll.SUPPORT = lambda: self.support_paket()     # Knopf „Support-Paket …“ in der Fehlermeldung (S2a)
        protokoll.VERBINDUNG = lambda fehler: self.verbindung_weg_melden(fehler)    # B5-02 (29.11.2026)
        try:                        # frühere Zeichnungsablage einmalig aufräumen (seit 0.6.28 entfernt)
            db.zeichnungen_entfernen(self.ablage_lokal())
        except OSError:
            pass
        from . import step_einstellungen
        step_einstellungen.anwenden(db)     # Toleranzen des STEP-Imports aus den Einstellungen
        from . import dauermerker           # Rechenergebnisse über den Programmstart hinaus (19.11.2026)
        dauermerker.einrichten(Path(db.pfad).parent / dauermerker.ORDNER if getattr(db, "pfad", None) else None)
        self._cache_aufraeumen()
        self._aufbewahrung_starten()
        self._cache_abgleich_starten()
        from . import ansicht3d
        ansicht3d.renderer_setzen(db.einstellung("ansicht_3d"))     # OpenGL oder QPainter
        ansicht3d.speicher_setzen(db)       # Perspektive je Benutzer merken (3E-11)
        from . import visualisierung
        visualisierung.lesen(db)            # V2: Material, Licht, Hintergrund, Schatten (dieser Arbeitsplatz)
        from . import spaltenbreite
        spaltenbreite.speicher_setzen(db)        # von Hand gezogene Spaltenbreiten merken (Layout-Plan L15)
        from . import tempo
        tempo.start_marke("Hauptfenster: Update-Prüfung")
        from .update_fenster import Updater
        self.updater = Updater(self, os.environ.get("RL_UPDATE_QUELLE"))   # Quellen: update_quellen
        self.setWindowTitle(f"{NAME} {update.stand_text(self.updater.lokal)}")
        stil.fenster_stil(self)                # Theme und Dichte aus stil.anwenden (beim Start)
        self.resize(1400, 800)
        self.reiter = HauptReiter()     # feste Reiter oben, geöffnete Angebote in eigener Zeile (Layout-Plan L13)
        self.reiter.tabCloseRequested.connect(self._reiter_schliessen)
        tempo.start_marke("Hauptfenster: Startseite")
        self.start = StartSeite(self)
        self.reiter.addTab(self.start, "Start")
        # Anfragen: Neu · In Bearbeitung · Erledigt mit Verlauf (Anfragenverwaltung 13.11.2026, Paket 1)
        tempo.start_marke("Hauptfenster: Anfragen")
        from .anfragen_seite import AnfragenSeite
        self.anfragen_seite = AnfragenSeite(self)
        self.reiter.addTab(self.anfragen_seite, "Anfragen")
        self.reiter.setTabVisible(self.reiter.indexOf(self.anfragen_seite), funktionen.an(funktionen.ANFRAGEN, db))
        self.anfragen_seite.neu_laden()
        # Austausch: Austauschordner 2.0 als Datei- und Projektmanager im Programm (Patrick 24.11.2026)
        tempo.start_marke("Hauptfenster: Austausch bis Lager")
        from .austausch_seite import AustauschSeite
        self.austausch = AustauschSeite(self)
        self.reiter.addTab(self.austausch, self.austausch.titel)
        self.reiter.setTabVisible(self.reiter.indexOf(self.austausch), funktionen.an(funktionen.AUSTAUSCH, db))
        # Materialanfragen an Lieferanten: Historie mit Status (Materialanfragen über Outlook, 13.11.2026)
        from .materialanfragen_seite import MaterialanfragenSeite
        self.materialanfragen = MaterialanfragenSeite(self)
        self.reiter.addTab(self.materialanfragen, self.materialanfragen.titel)
        self.materialanfragen.zahl_melden()      # Zähler in der Seitenleiste gleich beim Start (Codex #686)
        self.angebote = AngeboteSeite(self)
        self.angebote.oeffnen.connect(self.angebot_oeffnen)
        self.reiter.addTab(self.angebote, "Angebote")
        # Aufträge: Auftragsverwaltung (Plan Auftragsworkflow 13.11.2026, Paket 1), Einstellung 'auftraege_aktiv'
        from .auftraege_seite import AuftraegeSeite
        self.auftraege = AuftraegeSeite(self)
        self.reiter.addTab(self.auftraege, "Aufträge")
        self.reiter.setTabVisible(self.reiter.indexOf(self.auftraege), self.auftraege_an())
        # Rahmenaufträge und Abrufe (Patrick 20.11.2026), Einstellung 'rahmen_aktiv' (Vorgabe ja)
        from .rahmen_seite import RahmenSeite
        self.rahmen = RahmenSeite(self)
        self.reiter.addTab(self.rahmen, RahmenSeite.titel)
        self.reiter.setTabVisible(self.reiter.indexOf(self.rahmen), self.rahmen_an())
        # Produktion: Rückmeldung je Arbeitsgang (Plan Auftragsworkflow, Paket 4), mit der Seite Aufträge
        from .produktion_seite import ProduktionSeite
        self.produktion = ProduktionSeite(self)
        self.reiter.addTab(self.produktion, "Produktion")
        self.reiter.setTabVisible(self.reiter.indexOf(self.produktion), self.auftraege_an())
        # Auswertung der Aufträge: Durchlaufzeit, Termintreue, Ausschuss, Produktivität, Kosten (Paket 7)
        from .auftrag_auswertung_seite import AuswertungSeite
        self.auswertung = AuswertungSeite(self)
        self.reiter.addTab(self.auswertung, "Auswertung")
        self.reiter.setTabVisible(self.reiter.indexOf(self.auswertung), self.auftraege_an())
        # Versand: beauftragte Angebote mit Palettenschein, Lieferdatum und Stand (Plan Palettenbegleitschein P3)
        from .versand_seite import VersandSeite
        self.versand = VersandSeite(self)
        self.reiter.addTab(self.versand, "Versand")
        self.reiter.setTabVisible(self.reiter.indexOf(self.versand), self.versand_an())
        # Fertigung: Freigabe und Status beauftragter Angebote (Wettbewerbsvergleich P1-6), Einstellung 'fertigung_aktiv'
        from .fertigung_seite import FertigungSeite
        self.fertigung = FertigungSeite(self)
        self.reiter.addTab(self.fertigung, "Fertigung")
        self.reiter.setTabVisible(self.reiter.indexOf(self.fertigung), self.fertigung_an())
        # Lager: Materialbestand und Reststücke (Wettbewerbsvergleich P0-1), nur mit Einstellung 'lager_aktiv'
        from .lager_seite import LagerSeite
        self.lager = LagerSeite(self)
        self.reiter.addTab(self.lager, "Lager")
        self.reiter.setTabVisible(self.reiter.indexOf(self.lager), self.lager_an())
        tempo.start_marke("Hauptfenster: Stammdaten und Kunden")
        self.seiten = [StammdatenSeite(db, t, self.meldung) for t in TABELLEN]
        for s in self.seiten:           # Kunden als eigener Reiter, die übrigen Stammdaten unter Einstellungen
            if s.t.name == "kunden":
                # Kundenverwaltung (23.11.2026): eigener Bereich mit Übersicht, Profil und Eingabemaske; die bisherige
                # Tabelle bleibt darin als „Tabellenansicht (alle Felder)“
                from .kunden_seite import KundenBereich
                s.doppelklick_setzen(lambda z: self.kunden_angebote(z.get("kundennr"), z.get("name")),
                                     "Doppelklick: Angebote dieses Kunden zeigen · Tippen oder F2: Wert ändern")
                self.kunden = KundenBereich(self, s, stumm=stumm)
                self.reiter.addTab(self.kunden, s.t.titel)
        # Einstellungen nach Themen (Plan „Einstellungen aufräumen“, 29.10.2026): je Seite der Ordnung ein Formular
        tempo.start_marke("Hauptfenster: Einstellungen")    # Performance-Plan P5: Teilschritte (vorher ein Schritt
        # „Einstellungen, Menüs, Leisten“, PC 17.12. 24,7 s)
        from .einstellungen_ordnung import SEITEN as EINSTELLUNGS_SEITEN
        funktionen.db_setzen(db)
        self.einstellungen = EinstellungenSammlung(EinstellungenSeite(db, self.meldung, seite=s, spaet=True)
                                                   for s in EINSTELLUNGS_SEITEN)
        seite = {s.t.name: s for s in self.seiten}
        self.zeitvorgaben = ZeitvorgabenSeite(seite["stundensaetze"], seite["arbeitsschritte"])
        # Zusatzarbeiten: eigene Verwaltung (Übersicht, Formular, Preisvorschau) statt der Stammdatentabelle
        from .zusatz_verwaltung import ZusatzVerwaltung
        self.zusatz = ZusatzVerwaltung(db, self.meldung)
        unter = [self.zusatz if s.t.name == "zusatzarbeiten" else s for s in self.seiten
                 if s.t.name not in ("kunden", "stundensaetze", "arbeitsschritte")]
        # Admin-Schutz (Plan 30.10.2026): Seite mit den Häkchen je Bereich
        from .admin_schutz_fenster import AdminSchutzSeite, EingabeWaechter, PlaetzeSeite
        self.admin_seite = AdminSchutzSeite(db, self.meldung, lambda: self.bereich.schutz_anwenden())
        self.plaetze_seite = PlaetzeSeite(db, self.meldung, lambda: self.bereich.schutz_anwenden())
        self.plaetze_seite.stumm = stumm
        # Frachtkosten: Rechner als eigener Reiter, die Pflegeseiten unter Einstellungen → Fracht (0.9.211)
        tempo.start_marke("Hauptfenster: Fracht, Vorlagen, Darstellung")
        from .fracht_seite import FrachtBereich
        self.fracht = FrachtBereich(self)
        # E-Mail-Vorlagen der Materialanfrage (Materialanfragen über Outlook, 13.11.2026)
        from .mail_vorlagen_seite import MailVorlagenSeite
        self.mail_vorlagen = MailVorlagenSeite(db, self.meldung)
        # Favoriten der Einstellungen (19.11.2026): eigene Seite ganz oben unter Allgemein
        from .einstellungen_extras_dialog import FavoritenSeite
        self.einstellungen_favoriten = FavoritenSeite(db, self.meldung)
        # Darstellung und Bedienoberfläche (25.11.2026): Einfacher Modus oder Experten-Pro-Modus je Benutzer
        from .bedienmodus_seite import BedienmodusSeite
        self.bedienmodus_seite = BedienmodusSeite(self)
        self.bereich = EinstellungenBereich(db, self.einstellungen, [self.einstellungen_favoriten, self.bedienmodus_seite] + unter
                                            + [self.zeitvorgaben, self.admin_seite, self.plaetze_seite,
                                               self.mail_vorlagen] + self.fracht.pflege)
        self.bereich.favoriten = self.einstellungen_favoriten
        if self.lizenz is not None:
            self.bereich.pruefer = self.lizenz.passwort_gilt
            self.bereich.schluessel_fuer = self._haupt_schluessel
            self.bereich.lizenz_gueltig = lambda: admin_schutz.lizenz_gueltig(
                admin_schutz.lizenz_info(self.lizenz.zustand or self.lizenz.pruefen()))
        self.bereich.stumm = stumm
        self.reiter.addTab(self.fracht, "Frachtkosten")
        # Zukaufartikel: eigener Reiter (Artikel, Kategorien, Lieferanten), tägliche Arbeit ohne Passwort
        tempo.start_marke("Hauptfenster: Zukauf und Material")
        from .zukauf_seite import ZukaufBereich
        self.zukauf = ZukaufBereich(db, self.meldung)
        self.reiter.addTab(self.zukauf, self.zukauf.titel)
        # Material: Abmessung × Werkstoff mit Suche, Filter, Lieferanten, Vergleich, Prüfvorschlägen (23.11.2026);
        # liest und schreibt die Stammdaten-Tabellen, keine zweite Materialverwaltung
        from .material_seite import MaterialBereich
        self.material = MaterialBereich(self)
        self.reiter.addTab(self.material, self.material.titel)
        # Entwurf 4 (Patrick 27.12.2026): Bauteile und Stammdaten als eigene Einträge, nur neue Wege zu Vorhandenem
        from .pflege_seiten import BauteileSeite, StammdatenUebersicht
        self.bauteile = BauteileSeite(self)
        self.reiter.addTab(self.bauteile, self.bauteile.titel)
        self.stammdaten = StammdatenUebersicht(self, [(w.t.titel, w, w.t.name) if hasattr(w, "t") else
                                                      ("Zusatzarbeiten", w, "zusatzarbeiten") for w in unter]
                                               + [("Zeitvorgaben", self.zeitvorgaben, None)])
        self.reiter.addTab(self.stammdaten, self.stammdaten.titel)
        self.reiter.addTab(self.bereich, "Einstellungen")
        from . import seitenkoepfe
        seitenkoepfe.anwenden(self)                 # einheitlicher Kopf der Bereiche (UI/UX Next Level Phase 5)
        self.reiter.gruppe_setzen(self.angebote)     # ab hier: geöffnete Angebote in der Zeile unter „Angebote“
        self.reiter.currentChanged.connect(self.reiter_gewechselt)
        # zentrales Widget setzt einfach_seite.einrichten (Stapel aus Experten- und einfacher Oberfläche); vorher hier
        # schon einmal gesetzt und dort wieder abgenommen: zweimal alle Stile neu anwenden (Performance-Plan P5,
        # 17.12.2026: 0,6 von 3,2 s Hauptfenster im Testsystem, PC Schritt „Einstellungen, Menüs, Leisten“ 10-25 s)
        tempo.start_marke("Hauptfenster: Menüs und Werkzeugleiste")
        from .navigation import EINSTELLUNG as LEISTE, Menueleiste
        self.setMenuBar(Menueleiste())          # so hoch wie die Reiter der offenen Angebote in ihrer Ecke
        self.reiter.oben.modus_setzen(db.einstellung(LEISTE) or "automatisch", 1400)
        self.reiter.oben.modus_geaendert.connect(lambda m: self.leiste_modus(m))
        self._menue()
        # Meine Werkzeugleiste, Info-Panel, Arbeitsbereiche (Design- und Layout-Update 19.11.2026)
        from . import werkzeugleiste_qt
        werkzeugleiste_qt.einrichten(self)
        self.funktionen_anwenden()          # ausgeschaltete Funktionen gleich beim Start ausblenden
        # Einfacher Modus (25.11.2026): zweite Oberfläche auf dieselben Angebote; Expertenoberfläche bleibt self.reiter
        tempo.start_marke("Hauptfenster: Einfacher Modus und Statusleiste")
        from . import einfach_seite
        einfach_seite.einrichten(self)
        self.benutzer_info = QLabel()
        self.benutzer_info.setTextFormat(Qt.PlainText)
        self.benutzer_info.hide()
        self.statusBar().addPermanentWidget(self.benutzer_info)
        self.rechte_anwenden()
        self.lizenz_hinweis = QLabel()
        self.lizenz_hinweis.setTextFormat(Qt.PlainText)
        self.lizenz_hinweis.hide()
        self.statusBar().addPermanentWidget(self.lizenz_hinweis)
        from .einblendung import Einblendung, Verlauf
        self.einblendung = Einblendung(self)        # ruhige Meldungen unten rechts (Layout-Plan L14)
        self.verlauf = Verlauf()
        self.statusBar().addPermanentWidget(self.verlauf)
        self.statusBar().showMessage("Bereit")
        tempo.start_marke("Hauptfenster: Symbole, Lizenz, Rest")
        from . import symbole
        symbole.versehen(self, alle_knoepfe=True)   # Symbole an Knöpfen und Menüpunkten (L19, Icons 11.12.)
        symbole.einrichten(QApplication.instance())     # jedes Menü beim Öffnen (Icon-Design 11.12.2026)
        self.lizenz_anwenden()
        from . import fenster_wache         # geschlossene Dialoge freigeben (Speicherleck, Auftrag 27.11.2026)
        fenster_wache.einrichten()
        from . import dialog_rahmen         # einheitlicher Dialog-Rahmen (Variante B, 28.11.2026)
        dialog_rahmen.einrichten()
        self.fenster_merker = None
        if not stumm:
            self.updater.beim_start()
            global zuletzt_quelle                       # zuletzt benutzte Werte oben in Auswahllisten (B7)
            zuletzt_quelle = db.zuletzt_benutzt
            from . import fenster_platz     # Fenster passen auf den Bildschirm, offenes Fenster bleibt vorne (E3/E6)
            self.fenster_platz = fenster_platz.einrichten(self)
            self.eingabe_waechter = EingabeWaechter(self.bereich.sitzung)  # Admin sperrt nach 15 min ohne Eingabe
            from . import ereignis_verteiler      # ein gemeinsamer Filter der Anwendung (B9)
            ereignis_verteiler.anmelden(self.eingabe_waechter, EingabeWaechter.ARTEN)
            self.admin_uhr = QTimer(self)
            self.admin_uhr.setInterval(30_000)
            self.admin_uhr.timeout.connect(self.admin_ablauf)
            self.admin_uhr.start()
            from .fenster_merken import FensterMerker     # Größe, Lage, Teiler der Dialoge (Plan Bedienung B4)
            self.fenster_merker = FensterMerker(db, self)
            from .fenster_merken import ARTEN as FENSTER_ARTEN     # zentrale Fensterverwaltung (26.11.2026)
            ereignis_verteiler.anmelden(self.fenster_merker, FENSTER_ARTEN)

    def starten(self):
        """Programmstart: Fenster maximiert (mit Taskleiste) und gleich im Reiter Angebote; danach Benutzer (beim
        ersten Start) und Angebote der anderen Mitarbeiter holen."""
        from . import tempo
        tempo.start_marke("Fenster zeigen")
        self.reiter.setCurrentWidget(self.angebote)
        self.showMaximized()
        self.lose_dateien_verschieben()
        if not self.stumm:
            from . import fenster_merken            # zuletzt offene Angebote wieder öffnen (B4, Freigabe F2a)
            tempo.start_marke("Zuletzt offene Angebote öffnen")
            fenster_merken.sitzung_wiederherstellen(self)
            tempo.start_marke("Dienste einrichten")
            QTimer.singleShot(200, self._start_teilen)
            QTimer.singleShot(800, self._start_systempruefung)
            QTimer.singleShot(1500, self._start_datenschutz)
            QTimer.singleShot(2500, self._start_erste_schritte)
            # Preiswächter (Automationen 03.11.2026, 9a): beim Start und alle 10 Minuten
            QTimer.singleShot(20_000, self.preiswaechter)
            QTimer.singleShot(30_000, self._start_pruefangebote)   # K4: Prüfangebote nach einem Update rechnen
            self.preis_uhr = QTimer(self)
            self.preis_uhr.timeout.connect(self.preiswaechter)
            self.preis_uhr.start(600_000)
            # Online-Preise (18.11.2026): fällige Lieferanten beim Start und jede Stunde (Einstellung je Lieferant)
            QTimer.singleShot(45_000, lambda: self.onlinepreise_auto("start"))
            self.online_uhr = QTimer(self)
            self.online_uhr.timeout.connect(lambda: self.onlinepreise_auto("uhr"))
            self.online_uhr.start(3_600_000)
            self.tempo_starten()
            # Plan B Server-/Netzausfall (02.12.2026, B4): vor vollem Laufwerk warnen, nicht erst beim Speicherfehler
            from .notbetrieb import SpeicherMelder
            self.speicher_melder = SpeicherMelder(self.db.pfad.parent)
            self.speicher_uhr = QTimer(self)
            self.speicher_uhr.timeout.connect(self.speicher_pruefen)
            self.speicher_uhr.start(300_000)
            QTimer.singleShot(5_000, self.speicher_pruefen)
            from . import notbetrieb_fenster            # Statusanzeige, Spiegel, Hinweise (Plan B)
            notbetrieb_fenster.einrichten(self)
            tempo.start_marke("Erste Anzeige")
            QTimer.singleShot(0, self._start_messen)       # Startzeit ins Tempo-Protokoll (Plan 10.11.2026)
            z = self.lizenz.zustand if self.lizenz else None
            if z is not None and z.start_hinweis and (z.hinweis or z.grund):
                QTimer.singleShot(400, lambda: QMessageBox.warning(self, "Lizenz", f"{z.hinweis or z.grund}\n\n"
                                                                                  "Mehr unter Hilfe → Lizenz …"))

    def speicher_pruefen(self):
        """Alle 5 Minuten: freien Platz im Datenordner prüfen, bei schlechterer Stufe einmal melden."""
        melder = getattr(self, "speicher_melder", None)
        erg = melder.pruefen() if melder is not None else None
        if erg:
            self.meldung(erg[0], fehler=erg[1])
        from . import dauermerker       # Rechenmerker nach vollem Datenträger wieder an (Supportpaket 17.12.2026)
        merker = dauermerker.nach_voll_pruefen()
        if merker:
            self.meldung(merker[0], fehler=merker[1])
        return erg or merker

    def _start_messen(self):
        """Programmstart bis Fenster bereit (erste Ereignisrunde nach dem Zeigen) als Messung ins tempo.log."""
        from . import tempo
        alter = tempo.prozess_alter()
        if alter is not None:
            try:
                n = self.db.anzahl("angebote")
            except Exception:       # noqa: BLE001
                n = None
            warten = tempo.start_warten.stoppen() if tempo.start_warten is not None else 0.0
            tempo.start_warten = None
            teile = [f"{n} Angebote"] if n is not None else []
            if warten >= 0.5:           # P-05 (29.11.2026): Wartezeit auf Anmeldung und Rückfragen nicht mitzählen
                teile.append(f"ohne {warten:.0f} s Warten auf Eingaben (gesamt {alter:.0f} s)")
            schritte = tempo.start_schritte(warten_ende=warten)     # P0: welcher Startschritt wie lange (ohne Warten)
            if schritte:
                teile.append("Schritte: " + "; ".join(f"{name} {d:.1f} s" for name, d in schritte))
            return tempo.messung("Programmstart", max(alter - warten, 0.0), ", ".join(teile))
        return None

    def tempo_starten(self):
        """Zeitwächter (Optimierungsplan 04.11.2026, A3): Blockaden über 0,5 s in Daten/Protokoll/tempo.log."""
        from . import tempo
        try:
            self.tempo = tempo.Waechter(Path(self.db.pfad).parent / "Protokoll", kontext=self.tempo_ort)
            self.tempo.starten()
        except Exception:           # noqa: BLE001 – der Wächter ist Zusatz, der Start geht immer vor
            self.tempo = None

    def tempo_ort(self):
        """Ort für den Zeitwächter: 'Angebote › Angebot 2026-00002 (50 Pos., 678 Teile) › Positionen'."""
        from PySide6.QtWidgets import QTabWidget
        r = self.reiter
        teile = [r.tabText(r.currentIndex())]
        w = r.currentWidget()
        seite = next((s for s in self.offen.values() if s is w), None)
        if seite is not None:
            pos = getattr(seite, "positionen", None) or []
            stueck = sum(int(p.get("stueck") or 0) for p in pos)
            teile[-1] += f" ({len(pos)} Pos., {stueck} Teile)"
        for _ in range(3):          # sichtbare Unterreiter
            unter = next((c for c in w.findChildren(QTabWidget) if c.isVisible()), None) if w is not None else None
            if unter is None or unter.count() == 0:
                break
            teile.append(unter.tabText(unter.currentIndex()))
            w = unter.currentWidget()
        aktiv = QApplication.activeModalWidget()
        if aktiv is not None and aktiv.windowTitle():
            teile.append(f"Fenster „{aktiv.windowTitle()}“")
        return " › ".join(t for t in teile if t)

    def sicherung_beobachten(self, lauf):
        """Tägliche Sicherung im Hintergrund (Datenbank.sicherung_heute): bei Fehler eine Meldung."""
        if not lauf.fertig():
            QTimer.singleShot(1000, lambda: self.sicherung_beobachten(lauf))
        elif lauf.fehler is not None:
            from . import protokoll
            protokoll.warnung(f"Tägliche Sicherung fehlgeschlagen: {lauf.fehler}")
            self.meldung(f"Die tägliche Sicherung ist fehlgeschlagen: {lauf.fehler}", fehler=True)
            if not self.stumm:              # Schritt 4: Benachrichtigung, nicht nur in der Statuszeile
                bausteine.warnen(self, "Datensicherung", "Die tägliche Sicherung ist fehlgeschlagen:\n\n"
                                 f"{fehler_text(lauf.fehler)}\n\nBitte über Daten und Sicherung → Sicherung erstellen erneut "
                                 "versuchen; hilft das nicht, das Supportpaket schicken.")
        elif (lauf.info or {}).get("pg_abbild_fehler") or (lauf.info or {}).get("dokumente_fehler"):
            i = lauf.info
            teile = ([f"PostgreSQL-Abbild fehlt ({i['pg_abbild_fehler']})"] if i.get("pg_abbild_fehler") else []) + \
                ([f"{len(i['dokumente_fehler'])} Angebotsdokumente nicht gesichert"] if i.get("dokumente_fehler")
                 else [])
            self.meldung("Tägliche Sicherung erstellt, aber: " + "; ".join(teile) + " (Protokoll).", fehler=True)
        elif lauf.pruefung is not None:         # Phase 7: wöchentliche Probe-Wiederherstellung
            from . import protokoll
            protokoll.info(lauf.pruefung.get("text", ""))
            if not lauf.pruefung.get("ok"):
                self.meldung(lauf.pruefung.get("text", "") + " Bitte die Sicherungen prüfen (Daten und Sicherung → Sicherung "
                             "wiederherstellen …).", fehler=True)

    def _start_teilen(self):
        from . import teilen_fenster
        try:
            ohne_kuerzel = not teilen.kuerzel(self.db)
        except sqlite3.ProgrammingError:        # Fenster schon geschlossen (Tests)
            return
        if self.db.nur_lesen:                   # Lesemodus: kein Benutzer anlegen, kein Abgleich (beides schreibt)
            return
        if ohne_kuerzel:
            teilen_fenster.benutzer_bearbeiten(self, erststart=True)
        elif teilen.aktiv(self.db):
            from . import tempo
            with tempo.abschnitt("Start: Abgleich mit dem gemeinsamen Ordner"):
                teilen_fenster.abgleichen(self, schreiben=False, leise=True)
        # Zusammenarbeit (Patrick 28.10.2026): alle paar Minuten von selbst abgleichen (Einstellung teilen_takt)
        self.teilen_takt = QTimer(self)
        self.teilen_takt.timeout.connect(self._teilen_takt)
        self._teilen_takt(starten=True)
        # Lebenszeichen und Sofort-Schreiben (Paket B, Patrick 31.10.2026)
        self.teilen_puls = QTimer(self)
        self.teilen_puls.timeout.connect(self._teilen_puls)
        self.teilen_puls.start(teilen_fenster.PULS_TICK_MS)
        if getattr(self.db, "server", None) is not None:     # Serverversion S2: Anwesenheit, Reservierung, Live
            from . import server_dialog
            server_dialog.mehrplatz_starten(self)

    def _teilen_puls(self):
        from . import teilen_fenster
        try:
            if getattr(self.db, "server", None) is not None:
                from . import server_dialog
                server_dialog.puls(self)
                return
            teilen_fenster.puls(self)
        except sqlite3.ProgrammingError:        # Fenster schon geschlossen (Tests)
            self.teilen_puls.stop()

    def _teilen_takt(self, starten=False):
        from . import teilen_fenster
        try:
            ms = teilen_fenster.takt_ms(self.db)
            if not starten and ms:
                teilen_fenster.auto_abgleich(self)
        except sqlite3.ProgrammingError:        # Fenster schon geschlossen (Tests)
            self.teilen_takt.stop()
            return
        self.teilen_takt.start(ms or 60_000)    # aus: jede Minute nachsehen, ob es eingeschaltet wurde

    def benutzer_bearbeiten(self):
        from . import teilen_fenster
        return teilen_fenster.benutzer_bearbeiten(self)

    def abgleichen(self):
        """Knopf Abgleichen: Angebote und Stammdaten mit dem gemeinsamen Ordner abgleichen."""
        from . import teilen_fenster
        erg = teilen_fenster.abgleichen(self)
        from . import werkzeugleiste
        werkzeugleiste.vorgaben_lesen(self.db)      # Standardlayouts des Admins je Rolle (gemeinsamer Ordner)
        self.funktionen_anwenden()          # Funktionen ein/aus gelten für alle Plätze und kommen mit dem Abgleich
        if hasattr(self, "auftraege"):      # Aufträge der Kollegen (Ereignisse aus dem Abgleich)
            self.auftraege.neu_laden()
            self.produktion.neu_laden()
        return erg

    # -------------------------------------------------------------- Werkzeugleiste, Dashboard, Info-Panel
    def werkzeugleiste_konfigurieren(self, reiter=None):
        """Ansicht → Werkzeugleiste konfigurieren (werkzeugleiste_dialog.KonfiguratorDialog); reiter 0/1/2 = Meine
        Leiste, Kontextknöpfe, Schnellzugriffe."""
        from .werkzeugleiste_dialog import KonfiguratorDialog
        d = KonfiguratorDialog(self)
        if reiter is not None:
            d.reiter.setCurrentIndex(reiter)
        if not self.stumm and d.exec():
            d.uebernehmen()
        return d

    def startseite_anpassen(self):
        from . import werkzeugleiste_qt
        return werkzeugleiste_qt.startseite_anpassen(self)

    def info_panel_umschalten(self, an=None):
        from . import werkzeugleiste_qt
        return werkzeugleiste_qt.info_umschalten(self, an)

    def konflikte_zeigen(self):
        """Zusammenarbeit → Abgleich-Konflikte: Stammdaten, die hier und bei einem Kollegen verschieden geändert wurden."""
        from . import teilen_fenster
        return teilen_fenster.konflikte_zeigen(self)

    def kollegen_zeigen(self):
        """Zusammenarbeit → Kollegen im gemeinsamen Ordner: wer ist da, Version, letzter Abgleich, geöffnete Angebote."""
        from . import kollegen_dialog
        return kollegen_dialog.zeigen(self)

    def arbeitsplatz_einrichten(self):
        """Zusammenarbeit → Arbeitsplatz einrichten (Assistent): Ordner, Kürzel, erster Abgleich (Paket F2)."""
        from . import ordner_assistent
        return ordner_assistent.assistent(self)

    def ordner_umziehen(self, ziel=None):
        """Zusammenarbeit → Gemeinsamen Ordner umziehen (nur Admin, Paket F2)."""
        from . import ordner_assistent
        return ordner_assistent.umziehen(self, ziel)

    def ordner_pruefen(self):
        """Zusammenarbeit → Gemeinsamen Ordner prüfen: Erreichbarkeit, Uhr, Konfliktkopien, Versionen der Kollegen …"""
        from . import ordner_pruefung_dialog
        d = ordner_pruefung_dialog.zeigen(self)
        from . import teilen_fenster
        if teilen.aktiv(self.db):
            teilen_fenster._status_nach(self, {})
        return d

    def _menue(self):
        datei = self.menuBar().addMenu("&Datei")
        self.datei_aktionen = {}
        for text, ziel, taste in (("Neues Angebot aus STEP …", lambda: self.angebote.neu_aus_step(), None),
                                  ("STEP-Viewer (Datei ansehen und prüfen) …", lambda: self.step_viewer(), "Ctrl+Shift+O"),
                                  ("Neue Fassung des Angebots", self.neue_fassung, None),
                                  (None, None, None),
                                  ("Benutzer und gemeinsamer Ordner …", self.benutzer_bearbeiten, None),
                                  ("Benutzer anmelden …", lambda: self.benutzer_anmelden(), None),
                                  ("Benutzer wechseln …", lambda: self.benutzer_wechseln(), "Ctrl+Alt+W"),
                                  ("Abmelden und sperren", lambda: self.sitzung_sperren(), "Ctrl+Alt+L"),
                                  ("Mit den Kollegen abgleichen", self.abgleichen, "Ctrl+Shift+A"),
                                  ("Abgleich-Konflikte …", self.konflikte_zeigen, None),
                                  ("Gemeinsamen Ordner prüfen …", self.ordner_pruefen, None),
                                  ("Kollegen im gemeinsamen Ordner …", self.kollegen_zeigen, None),
                                  ("Arbeitsplatz einrichten (Assistent) …", self.arbeitsplatz_einrichten, None),
                                  ("Gemeinsamen Ordner umziehen …", self.ordner_umziehen, None),
                                  (None, None, None),
                                  ("Datensicherung erstellen", self.sicherung_erstellen, None),
                                  ("Sicherung wiederherstellen …", self.wiederherstellen_dialog, None),
                                  ("Datenbank (PostgreSQL) …", lambda: self.datenspeicher_anzeigen(), None),
                                  ("Serververwaltung …", lambda: self.serververwaltung(), None),
                                  (None, None, None),
                                  ("Alte Angebote archivieren …", self.archivieren, None),
                                  ("Archiv durchsuchen …", self.archiv_dialog, None),
                                  (None, None, None),
                                  ("Schnellpreis …", self.schnellpreis, "Ctrl+Alt+P"),
                                  ("Angebots-Auswertung …", self.angebots_auswertung, None),
                                  ("Preis-Simulator …", self.preis_simulator, None),
                                  ("Online-Preise …", lambda: self.onlinepreise(), None),
                                  ("Angebote vergleichen …", lambda: self.angebote_vergleichen(), None),
                                  ("Offene Angebote prüfen …", self.offene_pruefen, None),
                                  ("Prüfangebote …", lambda: self.pruefangebote_zeigen(), None),
                                  ("Automatik-Protokoll …", self.automatik_protokoll, None),
                                  ("Prüfregeln (Regelkatalog) …", lambda: self.regelkatalog_zeigen(), None),
                                  ("Kostentreiber …", lambda: self.kostentreiber_zeigen(), None),
                                  ("Lernzentrale …", self.lernzentrale, None),
                                  ("KI-Zentrale …", lambda: self.ki_zentrale(), None),
                                  ("KI-Assistent …", lambda: self.ki_assistent(), "Ctrl+Alt+K"),
                                  ("Produktionsdaten-Intelligenz …", lambda: self.lernsystem(), None),
                                  ("Monatsbericht …", self.monatsbericht, None),
                                  ("Maschinenauslastung …", self.maschinenauslastung, None),
                                  ("Reklamationen …", self.reklamationen, None),
                                  (None, None, None),
                                  ("Daten exportieren …", self.daten_exportieren, None),
                                  ("Daten importieren …", self.daten_importieren, None),
                                  (None, None, None),
                                  ("Datenordner öffnen", self.datenordner_oeffnen, None),
                                  ("Ablageordner öffnen (PDF, CSV)", self.ablage_oeffnen, None),
                                  (erp_t("Dokumentenablage / PPEASE-Verknüpfung …"), lambda: self.ppease_ablage(), None),
                                  (None, None, None),
                                  ("Beenden", self.close, QKeySequence.Quit)):
            if text is None:
                datei.addSeparator()
                continue
            a = QAction(text, self)
            a.triggered.connect(ziel)
            if taste:
                a.setShortcut(taste)
            datei.addAction(a)
            self.datei_aktionen[text] = a
        bearbeiten = self.menuBar().addMenu("&Bearbeiten")
        self.kuerzel_aktionen = {}
        for name, text, tasten in (("rueckgaengig", "Rückgängig", [QKeySequence.Undo]),
                                   ("wiederholen", "Wiederholen", ["Ctrl+Y", "Ctrl+Shift+Z"]),
                                   (None, None, None),
                                   ("ausschneiden", "Ausschneiden", [QKeySequence.Cut]),
                                   ("kopieren", "Kopieren", [QKeySequence.Copy]),
                                   ("einfuegen", "Einfügen", [QKeySequence.Paste]),
                                   ("loeschen", "Löschen …", [QKeySequence.Delete]),
                                   (None, None, None),
                                   ("neu", "Neu", [QKeySequence.New]),
                                   ("suchen", "Suchen", [QKeySequence.Find]),
                                   ("speichern", "Eingabe speichern", [QKeySequence.Save]),
                                   ("aktualisieren", "Aktualisieren", ["F5"]),
                                   (None, None, None),
                                   ("optimieren", "Optimieren", ["F9"]),
                                   ("problem", "Nächster offener Punkt", ["F7"]),
                                   ("problem_zurueck", "Vorheriger offener Punkt", ["Shift+F7"]),
                                   ("importieren", "STEP importieren …", ["Ctrl+I"]),
                                   ("drucken", "Angebot (PDF)", [QKeySequence.Print]),
                                   ("werkstatt", "Werkstattpapiere (PDF)", ["Ctrl+Shift+P"]),
                                   ("kalkulation", "Kalkulation (PDF)", ["Ctrl+Shift+K"]),
                                   ("staffeln", "Staffelpreise rechnen", ["F8"]),
                                   ("stueck", "Stückzahl ändern …", ["Ctrl+Shift+S"]),
                                   ("duplizieren", "Position duplizieren", ["Ctrl+Shift+D"]),
                                   ("hoch", "Position nach oben", ["Alt+Up"]),
                                   ("runter", "Position nach unten", ["Alt+Down"]),
                                   ("material", "Materialanfrage (E-Mail) …", ["Ctrl+Shift+M"]),
                                   ("schliessen", "Angebot schließen", ["Ctrl+W", "Ctrl+F4"])):
            if name is None:
                bearbeiten.addSeparator()
                continue
            a = QAction(text, self)
            a.setShortcuts([QKeySequence(t) for t in tasten])
            a.triggered.connect(lambda _=False, name=name: self.kuerzel(name))
            bearbeiten.addAction(a)
            self.kuerzel_aktionen[name] = a
        from .kunden_seite import menue_einrichten
        self.kunden_menue = menue_einrichten(self, self.menuBar().addMenu("&Kunden"))
        ansicht = self.menuBar().addMenu("&Ansicht")
        from .einfach_seite import menue_eintrag      # Einfacher Modus / Experten-Pro-Modus (25.11.2026)
        menue_eintrag(self, ansicht)
        ansicht.addSeparator()
        for text, taste, schritt, innen in (("Nächster Reiter", "Ctrl+Tab", 1, False),
                                            ("Vorheriger Reiter", "Ctrl+Shift+Tab", -1, False),
                                            ("Nächster Unterreiter", "Ctrl+PgDown", 1, True),
                                            ("Vorheriger Unterreiter", "Ctrl+PgUp", -1, True)):
            a = QAction(text, self)
            a.setShortcut(QKeySequence(taste))
            a.triggered.connect(lambda _=False, schritt=schritt, innen=innen: self.reiter_weiter(schritt, innen))
            ansicht.addAction(a)
        ansicht.addSeparator()
        leiste_menue = ansicht.addMenu("Seitenleiste")         # U2: Breite der Navigation links
        self.leiste_wahl = QActionGroup(self)
        for modus, text in (("automatisch", "Automatisch (ab 1600 px mit Text)"), ("breit", "Mit Beschriftung"),
                            ("schmal", "Nur Symbole")):
            a = QAction(text, self, checkable=True)
            a.setData(modus)
            a.triggered.connect(lambda _=False, modus=modus: self.leiste_modus(modus))
            self.leiste_wahl.addAction(a)
            leiste_menue.addAction(a)
        leiste_menue.aboutToShow.connect(lambda: [a.setChecked(a.data() == self.reiter.oben.modus)
                                                  for a in self.leiste_wahl.actions()])
        spalten_menue = ansicht.addMenu("Angebotsseite")        # U3: Kopf links (drei Spalten) oder oben
        self.angebot_spalten_wahl = QActionGroup(self)
        for modus, text in (("automatisch", "Automatisch (drei Spalten ab Full HD, 1920 px)"),
                            ("drei", "Drei Spalten: Kopf, Kalkulation und Fracht links"),
                            ("zwei", "Zwei Spalten: Kopf über den Positionen")):
            a = QAction(text, self, checkable=True)
            a.setData(modus)
            a.triggered.connect(lambda _=False, modus=modus: self.angebot_spalten(modus))
            self.angebot_spalten_wahl.addAction(a)
            spalten_menue.addAction(a)
        spalten_menue.aboutToShow.connect(lambda: [a.setChecked(a.data() == (self.db.einstellung(
            "ansicht_angebot_dreispaltig") or "automatisch")) for a in self.angebot_spalten_wahl.actions()])
        # linke Spalte der Angebotsseite ein- oder ausklappen (Patrick 15.11.2026), gemerkt für alle Angebote
        self.links_aktion = QAction("Angebotskopf, Kalkulation und Fracht links ein-/ausklappen", self)
        self.links_aktion.setShortcut(QKeySequence("Ctrl+Shift+L"))
        self.links_aktion.triggered.connect(lambda _=False: self.angebot_links_umschalten())
        ansicht.addAction(self.links_aktion)
        # Detailbereich unter den Positionen (U4): Arbeitsgänge, Material und Preis je Teil der gewählten Position
        self.positions_detail_aktion = QAction("Detailbereich unter den Positionen", self, checkable=True)
        self.positions_detail_aktion.toggled.connect(lambda an: self.positions_detail(an))
        ansicht.addAction(self.positions_detail_aktion)
        ansicht.aboutToShow.connect(lambda: self.positions_detail_aktion.setChecked(
            self.db.einstellung("ansicht_positions_detail") is not False))
        ansicht.addSeparator()
        a = QAction("Suchen und ausführen …", self)       # Befehlspalette (Layout-Plan L20)
        a.setShortcut(QKeySequence("Ctrl+K"))
        a.triggered.connect(lambda: self.befehlspalette())
        ansicht.addAction(a)
        # B1 (Verbesserungsplan 06.11.2026): die Suche sichtbar oben rechts, nicht nur über Strg+K
        self.suchknopf = QPushButton("⌕  Befehl, Angebot oder Kunde suchen    Strg+K")
        self.suchknopf.setObjectName("suchknopf")       # Aussehen im Stylesheet (stil.py, Designsystem „Klar“)
        self.suchknopf.setCursor(Qt.PointingHandCursor)
        self.suchknopf.setToolTip("Angebote, Kunden, Profile, Einstellungen, Menübefehle und Knöpfe der offenen Seite "
                                  "suchen und ausführen (Strg+K)")
        self.suchknopf.clicked.connect(lambda: self.befehlspalette())
        # U2 (UI-Modernisierung 12.11.2026): offene Angebote und Suche in der Menüzeile, rechts neben den Menüs
        from .navigation import MenueEcke
        self.menue_ecke = MenueEcke(self.menuBar(), self.reiter.zeile_herausgeben(), self.suchknopf)
        self.menuBar().setCornerWidget(self.menue_ecke, Qt.TopRightCorner)
        hilfe = self.menuBar().addMenu("&Hilfe")
        a = QAction("Bedienungsanleitung (PDF)", self)
        a.setShortcut(QKeySequence.HelpContents)
        a.triggered.connect(lambda: self.anleitung_oeffnen())
        hilfe.addAction(a)
        a = QAction("Kurzanleitung (PDF)", self)
        a.triggered.connect(lambda: self.anleitung_oeffnen(KURZANLEITUNG))
        hilfe.addAction(a)
        a = QAction("Erste Schritte …", self)              # B4 (Verbesserungsplan 06.11.2026)
        a.triggered.connect(lambda: self.erste_schritte())
        hilfe.addAction(a)
        a = QAction("Was ist neu …", self)
        a.triggered.connect(self.neuerungen_zeigen)
        hilfe.addAction(a)
        a = QAction("Tastenkürzel …", self)
        a.setShortcut(QKeySequence("Ctrl+F1"))         # UI 3.0 U9: Kürzelübersicht mit Suche
        a.triggered.connect(self.kuerzel_zeigen)
        hilfe.addAction(a)
        a = QAction("Systemprüfung …", self)
        a.triggered.connect(lambda: self.systempruefung_zeigen())
        hilfe.addAction(a)
        a = QAction("Support-Paket erstellen …", self)
        a.triggered.connect(lambda: self.support_paket())
        hilfe.addAction(a)
        a = QAction("Referenzangebote prüfen …", self)
        a.triggered.connect(lambda: self.referenzen_pruefen())
        hilfe.addAction(a)
        a = QAction("Lizenz …", self)
        a.triggered.connect(lambda: self.lizenz_zeigen())
        hilfe.addAction(a)
        a = QAction("Lizenzbedingungen …", self)
        a.triggered.connect(self.lizenzbedingungen_zeigen)
        hilfe.addAction(a)
        a = QAction("Update aus .rlupdate installieren …", self)     # nur Datei, nie Internet (01.12.2026)
        a.triggered.connect(lambda: self.update_datei_installieren())
        hilfe.addAction(a)
        a = QAction("Update-Center …", self)        # Offline, Netzwerkordner, Diagnose (19.11.2026)
        a.triggered.connect(self.update_center_zeigen)
        hilfe.addAction(a)
        a = QAction("Über …", self)
        a.triggered.connect(lambda: self.ueber_zeigen())
        hilfe.addAction(a)
        from . import hauptadmin_menue      # Menü Hauptadmin (nur nach der Hauptadmin-Anmeldung sichtbar)
        hauptadmin_menue.einrichten(self)
        from . import zugang_uebersicht_fenster   # Menü Entwickler (nur mit Entwickler-Ausweis, Paket F)
        zugang_uebersicht_fenster.einrichten(self)
        from . import kopfleiste            # Knopf „Menü“ statt aller Menüs nebeneinander (UI Next Level Phase 2)
        from . import fenster_merken                  # Ansicht: Fenster mit Inhalt maximiert, Größen zurücksetzen
        fenster_merken.menue_eintraege(self, ansicht)
        kopfleiste.einrichten(self)

    def update_center_zeigen(self):
        from . import update_center
        return update_center.zeigen(self)

    def update_datei_installieren(self, pfad=None):
        """Hilfe → Update aus .rlupdate installieren …: Datei wählen, derselbe Prüf- und Installationsweg wie im
        Update-Center (Updater.datei_einspielen). Kein Internet."""
        if not pfad:
            from PySide6.QtWidgets import QFileDialog

            from . import update_quellen, update_verteilen
            start = update_quellen.update_ordner(self.db)
            pfad, _ = QFileDialog.getOpenFileName(self, "Update aus .rlupdate installieren",
                                                  str(start) if start else "",
                                                  f"Update-Datei (*{update_verteilen.ENDUNG})")
        return bool(pfad) and bool(self.updater.datei_einspielen(pfad))

    # -------------------------------------------------------------- Tastenkürzel
    def _seite(self):
        """Innerste sichtbare Seite des aktuellen Reiters (Unterreiter von Einstellungen, Zukauf, Fracht)."""
        w = self.reiter.currentWidget()
        while hasattr(getattr(w, "unter", None), "currentWidget") and w.unter.currentWidget() is not None:
            w = w.unter.currentWidget()
        return w

    def kuerzel(self, name):
        """Tastenkürzel ausführen: zuerst die Seite, in der der Fokus steht (von innen nach außen), sonst die
        sichtbare Seite. Ergebnis: True, wenn eine Seite das Kürzel ausgeführt hat."""
        from PySide6.QtWidgets import QApplication
        fokus = QApplication.focusWidget()
        if fokus is not None and not self.isAncestorOf(fokus):
            fokus = None
        if name == "speichern":
            return self._eingabe_abschliessen(fokus)
        if name == "kopieren" and tastatur.ist_tabelle(fokus):
            n = len(tastatur.kopieren(fokus).splitlines())
            self.meldung(f"{n} Zeile(n) kopiert." if n else "Nichts markiert.")
            return bool(n)
        if name == "material" and not funktionen.an("funktion_materialanfrage"):
            return False                # ausgeschaltet: Kürzel tut nichts (A-2026-004 Ergänzung A, direkte Aufrufe)
        if name == "schliessen":
            seite = self.reiter.currentWidget()
            for aid, s in list(self.offen.items()):
                if s is seite:
                    self.angebot_schliessen(aid)
                    return True
            return False
        kette, w = [], fokus
        while w is not None and w is not self:
            kette.append(w)
            w = w.parentWidget()
        w = self._seite()               # danach die sichtbare Seite (Fokus z. B. auf der Reiterleiste)
        while w is not None and w is not self:
            if w not in kette:
                kette.append(w)
            w = w.parentWidget()
        for w in kette:
            if self._kuerzel_auf(w, name, fokus):
                return True
        if name in ("einfuegen", "ausschneiden") and tastatur.ist_tabelle(fokus):
            if name == "ausschneiden":
                tastatur.kopieren(fokus)
            n = tastatur.einfuegen(fokus) if name == "einfuegen" else tastatur.leeren(fokus)
            self.meldung(f"{n} Zelle(n) geändert." if n else "Keine bearbeitbare Zelle.", fehler=not n)
            return bool(n)
        if name == "aktualisieren":
            for w in kette:
                if hasattr(w, "neu_laden"):
                    w.neu_laden()
                    self.meldung("Aktualisiert.")
                    return True
        if name == "suchen":
            for w in kette:
                if isinstance(getattr(w, "suche", None), QLineEdit):
                    w.suche.setFocus()
                    w.suche.selectAll()
                    return True
        hinweis = {"rueckgaengig": "Rückgängig gibt es im geöffneten Angebot.",
                   "wiederholen": "Wiederholen gibt es im geöffneten Angebot.",
                   "loeschen": "Bitte zuerst in einer Tabelle markieren, was gelöscht werden soll."}
        self.meldung(hinweis.get(name, "Dieses Tastenkürzel gilt hier nicht."), fehler=True)
        return False

    def reiter_weiter(self, schritt, innen=False):
        """Strg+Tab: Hauptreiter wechseln; Strg+Bild↓/↑ (wie Blätter in Excel): Unterreiter der Seite, in der
        der Fokus steht (z. B. Positionen, Kalkulation, Staffeln im Angebot)."""
        from PySide6.QtWidgets import QApplication
        reiter = self.reiter
        if innen:
            w = QApplication.focusWidget()
            if w is None or not self.reiter.currentWidget().isAncestorOf(w):
                w = self._seite()
            ziel = None
            while w is not None and w is not self.reiter:
                if isinstance(w, (QTabWidget, NavigationsReiter)):
                    ziel = getattr(w, "gruppe_von", None) or w     # Unterreiter-Gruppe: Reiter des Angebots
                    break
                w = w.parentWidget()
            if ziel is None:            # Fokus außerhalb: erster Unterreiter der sichtbaren Seite
                seite = self.reiter.currentWidget()
                ziel = next((t for t in seite.findChildren(NavigationsReiter) + seite.findChildren(QTabWidget)
                             if t.isVisible()), None)
            if ziel is None:
                return None
            reiter = ziel
        if reiter.count():
            reiter.setCurrentIndex((reiter.currentIndex() + schritt) % reiter.count())
        return reiter

    def _kuerzel_auf(self, w, name, fokus):
        ziel = getattr(w, "KUERZEL", {}).get(name)
        if ziel is None:
            return False
        if isinstance(ziel, tuple):             # nur, wenn der Fokus in dieser Tabelle steht
            ziel, tabelle = ziel
            if fokus is None or fokus is not getattr(w, tabelle, None):
                return False
        ergebnis = getattr(w, ziel)()
        return ergebnis is not False

    def _eingabe_abschliessen(self, fokus):
        """Strg+S: offene Eingabe übernehmen (Zelle, Textfeld). Gespeichert wird ohnehin jede Eingabe sofort."""
        if fokus is not None:
            ansicht = fokus.parentWidget()
            while ansicht is not None and not tastatur.ist_tabelle(ansicht):
                ansicht = ansicht.parentWidget()
            fokus.clearFocus()          # Zelleneditor und Textfelder speichern beim Verlassen
            (ansicht or fokus).setFocus()
        self.meldung("Gespeichert – das Programm speichert jede Eingabe sofort.")
        return True

    def kuerzel_zeigen(self):
        """Hilfe → Tastenkürzel … (Strg+F1): alle Kürzel als Tabelle mit Suche nach Taste, Wirkung oder Ort
        (UI 3.0 U9; bis 0.9.746 ein langer Text ohne Suche und ohne Rollbalken)."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTableWidget, QTableWidgetItem
        from .einstellungen_nav import passt
        d = QDialog(self)
        d.setWindowTitle("Tastenkürzel")
        lay = QVBoxLayout(d)
        erkl = QLabel("Alle Tastenkürzel des Programms. Suchen nach Taste, Wirkung oder Ort, z. B. „Strg+D“, "
                      "„Position“ oder „3D“. In Textfeldern wirken Strg+Z, Strg+C, Strg+V, Strg+X und Entf wie "
                      "gewohnt im Text.")
        erkl.setWordWrap(True)
        lay.addWidget(erkl)
        d.suche = QLineEdit()
        d.suche.setPlaceholderText("Kürzel suchen …")
        d.suche.setClearButtonEnabled(True)
        lay.addWidget(d.suche)
        t = QTableWidget(len(tastatur.UEBERSICHT), 3)
        t.setHorizontalHeaderLabels(["Taste", "Wirkung", "Wo"])
        t.verticalHeader().hide()
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.setWordWrap(True)
        for r, zeile in enumerate(tastatur.UEBERSICHT):
            for c, wert in enumerate(zeile):
                it = QTableWidgetItem(wert)
                it.setToolTip(wert)
                t.setItem(r, c, it)
        kopf = t.horizontalHeader()
        kopf.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        kopf.setSectionResizeMode(1, QHeaderView.Stretch)
        kopf.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        t.resizeRowsToContents()
        lay.addWidget(t, 1)
        d.tabelle = t

        def filtern(text):
            for r, zeile in enumerate(tastatur.UEBERSICHT):
                t.setRowHidden(r, bool(text.strip()) and not passt(" ".join(zeile), text))
        d.suche.textChanged.connect(filtern)
        d.filtern = filtern
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        d.setProperty("groesse", "gross")
        d.resize(860, 620)          # wie Lizenzbedingungen; der Dialog-Rahmen begrenzt auf den Bildschirm
        if not self.stumm:
            d.exec()
        return d

    def lizenzbedingungen_zeigen(self):
        """Hilfe → Lizenzbedingungen …: derselbe Text wie im Setup (rohrlaser/Lizenzbedingungen.txt)."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser
        d = QDialog(self)
        d.setWindowTitle("Lizenzbedingungen")
        d.resize(760, 640)
        text = QTextBrowser()
        text.setPlainText(lizenzbedingungen())
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay = QVBoxLayout(d)
        lay.addWidget(text)
        lay.addWidget(knoepfe)
        if not self.stumm:
            d.exec()
        return d

    def referenzen_pruefen(self, zeigen=True):
        """Hilfe → Referenzangebote prüfen … (Optimierungsplan D1): festgehaltene Angebote mit heutigem Programm und
        heutigen Stammdaten neu rechnen, Tabelle festgehalten / heute / Abweichung. Ergebnis: Liste wie
        referenzangebote.pruefen."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTableWidget, QTableWidgetItem
        from . import referenzangebote
        from .ausgabe import euro_text
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            erg = referenzangebote.pruefen(self.db)
        finally:
            QApplication.restoreOverrideCursor()
        if not zeigen:
            return erg
        d = QDialog(self)
        d.setWindowTitle("Referenzangebote prüfen")
        d.setProperty("dialog_rahmen", True)       # freigegebener Dialog-Rahmen (Variante B, 28.11.2026)
        lay = QVBoxLayout(d)
        kopf = QLabel(referenzangebote.text(erg))
        kopf.setWordWrap(True)
        lay.addWidget(kopf)
        t = QTableWidget(len(erg), 5)
        t.setHorizontalHeaderLabels(["Angebot", "Kunde", "Festgehalten", "Heute", "Abweichung"])
        for r, e in enumerate(erg):
            fest = f"{euro_text(e['verkauf'])} € ({e['am'][:10]})"
            heute = f"{euro_text(e['neu'])} €" if e["neu"] is not None else e["fehler"]
            abw = "gleich" if e["status"] == "gleich" else (
                f"{e['prozent']:+.1f} %".replace(".", ",") if e["prozent"] is not None else "–")
            for c, w in enumerate((e["nummer"], e["kunde"], fest, heute, abw)):
                it = QTableWidgetItem(str(w))
                if c == 4 and e["status"] != "gleich":
                    it.setForeground(QBrush(stil.farbe(stil.ROT)))
                t.setItem(r, c, it)
        t.resizeColumnsToContents()
        fm = t.horizontalHeader().fontMetrics()         # Spaltenköpfe ganz sichtbar, auch ohne Zeilen (11.11.2026)
        for c in range(t.columnCount()):
            t.setColumnWidth(c, max(t.columnWidth(c), fm.horizontalAdvance(t.horizontalHeaderItem(c).text()) + 28))
        t.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(t)
        hinweis = QLabel("Festhalten im Angebot über Ausgaben → „Als Referenzangebot festhalten“ (höchstens "
                         f"{referenzangebote.HOECHSTENS}). Abweichung = heutiger Verkaufspreis gegen den festgehaltenen.")
        hinweis.setWordWrap(True)
        stil.textrolle(hinweis, "neben")
        lay.addWidget(hinweis)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        d.resize(680, 320)
        from . import fenster_wache     # das vorige Fenster freigeben statt es im Speicher zu lassen (27.11.2026)
        fenster_wache.ersetzen(self, "referenz_dialog", d)
        d.open()
        return erg

    def support_paket(self, mit_angebot=None, oeffnen=True, mit_step=None):
        """Hilfe → Support-Paket erstellen … (Vorschlag S2a): ZIP in Daten/Support, danach den Ordner öffnen.
        mit_angebot: True/False = ohne Rückfrage (Tests); None = fragen (Haken „offenes Angebot beilegen“, Vorgabe
        aus; Haken „STEP-Dateien der Problemteile mitsenden“, Vorgabe an, Patrick 01.12.2026). mit_step ohne Rückfrage:
        None = nein. Ergebnis: dict wie support.erstellen oder None (abgebrochen)."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLabel, QVBoxLayout
        from . import art_korrekturen, support
        w = self.reiter.currentWidget()
        offen = next((aid for aid, s in self.offen.items() if s is w), None)
        if mit_angebot is None:
            n_step = len(art_korrekturen.step_eintraege(art_korrekturen.ordner(self.db.pfad)))
            d = QDialog(self)
            d.setWindowTitle("Support-Paket erstellen")
            lay = QVBoxLayout(d)
            t = QLabel("ZIP mit Fehlerprotokoll, Version, Lizenzstand, Systemprüfung und Einstellungen (ohne Kunden, "
                       "Preise und Passwörter) erstellen? Den Versand an den Support machst du selbst.")
            t.setWordWrap(True)
            lay.addWidget(t)
            haken = QCheckBox("Offenes Angebot beilegen (mit Rechenprobe zum Nachrechnen, ohne Kundenname)")
            haken.setToolTip("Kopf, Positionen und die Stammdaten, die das Angebot zum Rechnen braucht (Preise, "
                             "Maschinen, Schneiddaten). Damit lassen sich langsame Rechnungen beim Entwickler genau "
                             "nachmessen. Kundenname, Ansprechpartner und Passwörter sind nicht enthalten.")
            haken.setEnabled(offen is not None)
            lay.addWidget(haken)
            step_haken = QCheckBox(f"STEP-Dateien der Problemteile mitsenden ({n_step})" if n_step else
                                   "STEP-Dateien der Problemteile mitsenden (noch keine abgelegt)")
            step_haken.setToolTip("STEP-Dateien, bei denen im Prüfdialog die Art von Hand geändert wurde oder ein "
                                  "Teil nicht messbar war (die neuesten 30). Das sind Kundendaten.")
            step_haken.setChecked(bool(n_step))
            step_haken.setEnabled(bool(n_step))
            lay.addWidget(step_haken)
            knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            knoepfe.accepted.connect(d.accept)
            knoepfe.rejected.connect(d.reject)
            lay.addWidget(knoepfe)
            self._support_dialog = d        # Tests
            if d.exec() != QDialog.Accepted:
                return None
            mit_angebot, mit_step = haken.isChecked(), step_haken.isChecked()
        try:
            lt = self.lizenz.text() if self.lizenz is not None else "ohne Lizenzprüfung"
        except Exception as f:
            lt = f"nicht lesbar ({type(f).__name__})"
        probe = None
        if mit_angebot and offen is not None:       # Performance-Plan P0: Angebot zum Nachrechnen und Messen
            probe = self._rechenprobe(self.offen[offen])
        try:
            e = support.erstellen(self.db, lizenz_text=lt, angebot_id=offen if mit_angebot else None,
                                  mit_step=bool(mit_step), rechenprobe=probe)
        except OSError as f:
            bausteine.warnen(self, "Support-Paket", f"Das Support-Paket ließ sich nicht schreiben: {f}")
            return None
        if oeffnen:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(e["pfad"]).parent)))
            bausteine.mitteilen(self, "Support-Paket", support.text(e))
        return e

    def _rechenprobe(self, seite):
        """Rechenprobe des offenen Angebots (rechenprobe.py) mit dessen Eingaben; Fehler: None (Paket geht vor)."""
        from . import protokoll, rechenprobe, tempo
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            with tempo.abschnitt("Support: Rechenprobe"):
                return rechenprobe.erstellen(self.db, seite.id, kopf=seite.kopf, positionen=seite.positionen,
                                             k_live=seite.k, tab_live=seite.tabellen, einst_live=seite.einst)
        except Exception as f:          # noqa: BLE001 – das Support-Paket entsteht auch ohne Probe
            protokoll.warnung(f"Rechenprobe nicht möglich: {type(f).__name__}: {f}")
            return None
        finally:
            QApplication.restoreOverrideCursor()

    def systempruefung_zeigen(self, zeilen=None):
        """Hilfe → Systemprüfung …: dieser Rechner gegen die Systemvoraussetzungen (systempruefung.py)."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser
        from . import systempruefung
        if zeilen is None:
            zeilen = systempruefung.pruefen(self.db.pfad.parent)
        d = QDialog(self)
        d.setWindowTitle("Systemprüfung")
        d.resize(980, 380)
        text = QTextBrowser()
        text.setHtml(systempruefung.html(zeilen))
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay = QVBoxLayout(d)
        zu_wenig = systempruefung.unter_minimum(zeilen)
        info = QLabel((f"<b style='color:{design.ROT}'>Unter dem Minimum: " + ", ".join(z[0] for z in zu_wenig) +
                       ".</b> Das Programm läuft, große Angebote, STEP-Dateien und 3D-Ansichten können aber sehr "
                       "langsam werden.") if zu_wenig else
                      "Dieser Rechner erfüllt die Mindestvoraussetzungen. „Empfohlen“ gilt für große STEP-Dateien "
                      "(1.000 Bohrungen und mehr) und große Baugruppen.")
        info.setWordWrap(True)
        lay.addWidget(info)
        lay.addWidget(text)
        lay.addWidget(knoepfe)
        self.systempruefung_ergebnis = zeilen
        if not self.stumm:
            d.exec()
        return d

    def _start_datenschutz(self):
        """Datenschutz-Frist (Einstellung datenschutz_jahre, Vorgabe aus) höchstens einmal am Tag (S3a)."""
        from . import datenschutz
        try:
            erg = datenschutz.beim_start(self.db)
        except (sqlite3.Error, OSError):
            return None
        if erg and (erg["mails"] or erg["kunden"]):
            self.meldung(f"Datenschutz-Frist: {erg['mails']} Mail-Adresse(n) in {erg['angebote']} abgelehnten "
                         f"Angeboten entfernt, {erg['kunden']} Kunde(n) anonymisiert.")
        return erg

    def erste_schritte(self):
        """Hilfe → Erste Schritte …: Liste für neue Arbeitsplätze (B4)."""
        from . import erste_schritte
        return erste_schritte.zeigen(self)

    def _start_erste_schritte(self):
        """B4: beim ersten Start eines Platzes die Liste zeigen (nicht über einem anderen Dialog)."""
        from . import erste_schritte
        try:
            if QApplication.activeModalWidget() is not None or not erste_schritte.beim_start_zeigen(self.db):
                return None
        except sqlite3.Error:
            return None
        return self.erste_schritte()

    def _start_systempruefung(self):
        """7a: einmal nach Installation bzw. Update prüfen und nur warnen, wenn etwas unter dem Minimum liegt."""
        from . import systempruefung
        try:
            if not systempruefung.start_pruefung_noetig(self.db, VERSION):
                frei = systempruefung.platz_knapp(self.db.pfad.parent)   # Speicherplatz bei jedem Start (09.12.2026)
                if frei is not None:
                    self.meldung(systempruefung.platz_text(frei), fehler=True)
                return None
            from . import tempo
            with tempo.abschnitt("Start: Systemprüfung"):
                zeilen = systempruefung.pruefen(self.db.pfad.parent)
        except sqlite3.ProgrammingError:        # Fenster schon geschlossen (Tests)
            return None
        systempruefung.start_gepruft(self.db, VERSION)
        if systempruefung.unter_minimum(zeilen):
            return self.systempruefung_zeigen(zeilen)
        return None

    def neuerungen_zeigen(self):
        """Hilfe → Was ist neu …: alle Versionen ausführlich (die Bedienungsanleitung zeigt nur die letzten)."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser
        from .neuerungen import als_html
        d = QDialog(self)
        d.setWindowTitle("Was ist neu")
        d.resize(900, 640)
        text = QTextBrowser()
        text.setHtml(als_html())
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel(f"Änderungen je Programmversion, neueste zuerst. Installiert ist {VERSION}."))
        lay.addWidget(text)
        lay.addWidget(knoepfe)
        if not self.stumm:
            d.exec()
        return d

    def _aufbewahrung_starten(self):
        """Einmal am Tag im Hintergrund: Kopien und Zwischenstände älter als 30 Tage entfernen (aufbewahrung.py,
        Patrick 15.12.2026), nur wenn das Original noch da ist. Nie in der PPEASE-Ablage."""
        if self.stumm or getattr(self.db, "nur_lesen", False) or not getattr(self.db, "pfad", None):
            return None
        from . import aufbewahrung, protokoll
        try:                        # Papierkorb der Angebote: nach 30 Tagen endgültig (Lückenplan L04)
            n = self.db.papierkorb_aufraeumen()
            if n:
                protokoll.info(f"Papierkorb: {n} Angebot(e) älter als 30 Tage endgültig gelöscht")
        except Exception as e:      # noqa: BLE001 – Aufräumen darf den Start nie stören
            protokoll.warnung(f"Papierkorb: Aufräumen nicht möglich ({type(e).__name__}: {e})")
        daten = Path(self.db.pfad).parent
        if not aufbewahrung.faellig(daten):
            return None
        try:
            wurzeln = list(dict.fromkeys(str(p) for p in (self.ablage_lokal(), self.ablage()) if p))
            austausch = aufbewahrung.austausch_wurzeln(self.db)
            from . import ppease_ablage
            sperre = [ppease_ablage.vorgaben(self.db).ordner or None, austausch.get("ppease")]
        except Exception as e:      # noqa: BLE001 – Aufräumen darf den Start nie stören
            protokoll.warnung(f"Aufbewahrung: Ordner nicht lesbar ({e})")
            return None
        if not sperre[0] and not sperre[1] and (self.db.einstellung("ppease_ordner") or "").strip():
            return None             # PPEASE eingerichtet, Ordner aber unklar: lieber nichts löschen

        def lauf():
            try:
                aufbewahrung.taeglich(daten, wurzeln, austausch, sperre=[x for x in sperre if x])
            except Exception as e:  # noqa: BLE001 – Hintergrund darf nie abstürzen
                protokoll.warnung(f"Aufbewahrung: {type(e).__name__}: {e}")
        import threading
        t = threading.Thread(target=lauf, name="Aufbewahrung", daemon=True)
        t.start()
        return t

    def _cache_aufraeumen(self):
        """Angebots-Cache beim Start im Hintergrund aufräumen: Dateien gelöschter Angebote, alte Programmversionen,
        lange Unbenutztes (dauermerker.aufraeumen). Die Angebots-IDs liest der Hauptfaden."""
        from . import dauermerker
        if dauermerker.ordner() is None:
            return None
        try:
            ids = {r[0] for r in self.db.con.execute("SELECT id FROM angebote").fetchall()}
        except Exception:           # noqa: BLE001 – ohne Liste nur Versionen und Alter aufräumen
            from . import protokoll
            protokoll.warnung("Angebots-Cache: Angebotsliste für das Aufräumen nicht lesbar")
            ids = None
        geteilt = self._cache_geteilt()
        kennungen = None            # uid -> Angebots-ID dieses PCs
        if geteilt is not None:
            try:
                kennungen = {r[0]: r[1] for r in self.db.con.execute("SELECT uid, id FROM angebote").fetchall()
                             if r[0]}
            except Exception:       # noqa: BLE001 – ohne Kennungen nichts im gemeinsamen Ordner aufräumen
                from . import protokoll
                protokoll.warnung("Angebots-Cache: Kennungen für das Aufräumen im gemeinsamen Ordner nicht lesbar")

        def aufraeumen():
            dauermerker.aufraeumen(ids)
            if geteilt is not None and kennungen is not None:
                dauermerker.teilen_aufraeumen(geteilt[0], set(kennungen), geteilt[1])
                dauermerker.teilen_vorwaermen(geteilt[0], geteilt[1], kennungen)
        import threading
        t = threading.Thread(target=aufraeumen, name="Angebots-Cache aufräumen", daemon=True)
        t.start()
        return t

    def _cache_geteilt(self):
        """(Ordner Rechenmerker im gemeinsamen Ordner, eigenes Kürzel), wenn geteilt wird; sonst None. Darüber teilen
        die Plätze fertige Ergebnisse des Angebots-Caches (dauermerker.teilen_*)."""
        from . import dauermerker, teilen
        try:
            if dauermerker.ordner() is None or not teilen.dateien_geteilt(self.db):
                return None
            return teilen.dateiordner(self.db) / dauermerker.TEILEN_ORDNER, teilen.kuerzel(self.db)
        except Exception:           # noqa: BLE001 – Einstellungen nicht lesbar: ohne Teilen
            from . import protokoll
            protokoll.warnung("Angebots-Cache: gemeinsamer Ordner nicht bestimmbar, es wird je Platz gerechnet")
            return None

    def _cache_uid(self, angebot_id):
        try:
            r = self.db.con.execute("SELECT uid FROM angebote WHERE id=?", (angebot_id,)).fetchone()
        except Exception:           # noqa: BLE001 – ohne Kennung nicht teilen
            from . import protokoll
            protokoll.warnung("Angebots-Cache: Kennung des Angebots nicht lesbar")
            return None
        return r[0] if r else None

    CACHE_ABGLEICH_S = 60           # so oft gleicht der Angebots-Cache offene Angebote mit den Kollegen ab

    def _cache_abgleich_starten(self):
        """Laufender Abgleich des Angebots-Caches (Patrick 19.11.2026: „dass dort auch immer jeder Rechner aktuell
        ist“): jede Minute im Hintergrund für alle offenen Angebote und die allgemeinen Ergebnisse."""
        from PySide6.QtCore import QTimer
        self._cache_abgleich_faden = None
        self.cache_abgleich_uhr = QTimer(self)
        self.cache_abgleich_uhr.timeout.connect(self._cache_abgleich)
        self.cache_abgleich_uhr.start(int(self.CACHE_ABGLEICH_S * 1000))

    def _cache_abgleich(self):
        """Ein Abgleich im Hintergrund (nie zwei gleichzeitig). Ergebnis: Faden oder None."""
        alt = getattr(self, "_cache_abgleich_faden", None)
        if alt is not None and alt.is_alive():
            return None
        geteilt = self._cache_geteilt()
        if geteilt is None:
            return None
        from . import dauermerker
        paare = [(None, dauermerker.ALLGEMEIN)]
        for aid in list(getattr(self, "offen", {}) or {}):
            uid = self._cache_uid(aid)
            if uid:
                paare.append((aid, uid))
        import threading
        t = threading.Thread(target=dauermerker.teilen_abgleich, args=(paare, geteilt[0], geteilt[1]),
                             name="Angebots-Cache abgleichen", daemon=True)
        t.start()
        self._cache_abgleich_faden = t
        return t

    def _cache_beim_beenden(self, warten_s=5.0):
        """Beim Beenden: Ergebnisse der offenen Angebote und die allgemeinen für die Kollegen ablegen (höchstens
        warten_s, ein langsames Netz hält das Beenden nicht auf)."""
        uhr = getattr(self, "cache_abgleich_uhr", None)
        if uhr is not None:
            uhr.stop()
        geteilt = self._cache_geteilt()
        if geteilt is None:
            return None
        from . import dauermerker
        paare = [(None, dauermerker.ALLGEMEIN)] + [(a, u) for a in list(getattr(self, "offen", {}) or {})
                                                   if (u := self._cache_uid(a))]

        def ablegen():
            for a, u in paare:
                dauermerker.teilen_ablegen(a, u, geteilt[0], geteilt[1])
        import threading
        t = threading.Thread(target=ablegen, name="Angebots-Cache beim Beenden", daemon=True)
        t.start()
        t.join(warten_s)
        return t

    CACHE_HOLEN_WARTEN_S = 2.0      # so lange wartet das Öffnen höchstens auf die Ergebnisse der Kollegen

    def _cache_von_kollegen(self, angebot_id):
        """Vor dem Öffnen: passende Ergebnisse der Kollegen übernehmen (im Hintergrund, höchstens
        CACHE_HOLEN_WARTEN_S warten; ein langsames Netz bremst das Öffnen nicht)."""
        geteilt = self._cache_geteilt()
        uid = self._cache_uid(angebot_id) if geteilt else None
        if not uid:
            return None
        from . import dauermerker
        import threading
        t = threading.Thread(target=dauermerker.teilen_holen, args=(angebot_id, uid, geteilt[0], geteilt[1]),
                             name="Angebots-Cache von Kollegen", daemon=True)
        t.start()
        t.join(self.CACHE_HOLEN_WARTEN_S)
        return t

    def _cache_fuer_kollegen(self, angebot_id):
        """Nach dem Schließen: eigene Ergebnisse als Kopie in den gemeinsamen Ordner (im Hintergrund)."""
        geteilt = self._cache_geteilt()
        uid = self._cache_uid(angebot_id) if geteilt else None
        if not uid:
            return None
        from . import dauermerker
        import threading
        def ablegen():
            dauermerker.teilen_ablegen(angebot_id, uid, geteilt[0], geteilt[1])
            dauermerker.teilen_ablegen(None, dauermerker.ALLGEMEIN, geteilt[0], geteilt[1])
        t = threading.Thread(target=ablegen, name="Angebots-Cache für Kollegen", daemon=True)
        t.start()
        return t

    def angebot_oeffnen(self, angebot_id):
        from .angebot_fenster import AngebotSeite
        seite = self.offen.get(angebot_id)
        neu = seite is None
        if neu:
            from . import dauermerker
            dauermerker.angebot_benutzt(angebot_id, (self.db.angebot(angebot_id) or {}).get("nummer"))
            self._cache_von_kollegen(angebot_id)
            if getattr(self.db, "server", None) is not None:     # Serverbetrieb: hier bearbeiten oder nur ansehen
                from . import server_dialog
                server_dialog.reservieren(self, angebot_id)
            seite = AngebotSeite(self, angebot_id)      # lädt das Angebot selbst
            from . import symbole
            symbole.versehen(seite)
            self.offen[angebot_id] = seite
            self.lesemodus_anwenden(seite)
            from . import rollen
            if not rollen.darf(self.db, rollen.B_ANGEBOTE):    # Rolle darf Angebote nur sehen (Paket 6)
                from .lizenz_dialog import lesemodus_anwenden
                lesemodus_anwenden(seite)
            self.reiter.addTab(seite, seite.titel())
        if hasattr(seite, "nachtraege_melden"):     # Nachtrag des Kunden (Automationen 03.11.2026, 5a)
            seite.nachtraege_melden()
        if hasattr(seite, "anfrage_ohne_step_melden"):  # Anfrage ohne STEP (17.11.2026): Leiste, nachgereichte STEP
            seite.anfrage_ohne_step_melden()
        if neu and not self.stumm:     # Online-Preise „beim Öffnen“: nur die Abmessungen dieses Angebots
            paare = {(p.get("profil_id"), p.get("werkstoff_id")) for p in getattr(seite, "positionen", None) or ()
                     if p.get("profil_id") and p.get("werkstoff_id")}
            if paare:
                QTimer.singleShot(1500, lambda: self.onlinepreise_auto("oeffnen", paare))
        self._frisch = seite if neu else None           # gerade geladen: beim Reiterwechsel nicht noch einmal
        try:
            self.reiter.setCurrentWidget(seite)
        finally:
            self._frisch = None
        return seite

    # -------------------------------------------------------------- Lizenz
    SCHREIBENDE_KUERZEL = ("rueckgaengig", "wiederholen", "ausschneiden", "einfuegen", "loeschen", "neu", "speichern",
                           "optimieren", "importieren", "drucken", "staffeln", "stueck", "hoch", "runter")
    SCHREIBENDE_DATEI = ("Benutzer und gemeinsamer Ordner …", "Mit den Kollegen abgleichen", "Abgleich-Konflikte …",
                         "Gemeinsamen Ordner prüfen …", "Kollegen im gemeinsamen Ordner …",
                         "Arbeitsplatz einrichten (Assistent) …", "Gemeinsamen Ordner umziehen …",
                         "Alte Angebote archivieren …", "Neue Fassung des Angebots")

    # Ändern an Angeboten: aus ohne Recht „Angebote bearbeiten“ (rechte_anwenden); Datei-Menüpunkte nach Text
    ANGEBOT_KUERZEL = ("optimieren", "importieren", "staffeln", "stueck")
    ANGEBOT_DATEI = ("Neue Fassung des Angebots",)

    def _haupt_schluessel(self, passwort=None):
        """Signaturschlüssel des Hauptadmins für die Admin-Vorgaben (admin_signatur, Systemprüfung SEC-01): nach der
        Anmeldung aus dem Speicher, beim Freischalten mit passwort aus dem Tresor der Hauptadmin-Lizenz dieses
        Rechners. None ohne Hauptadmin-Lizenz hier (dann schreibt dieser Platz keine signierten Vorgaben)."""
        from . import admin_signatur
        from . import hauptadmin as H
        if self.lizenz is None:
            return None
        daten, _, _ = self.lizenz.hauptadmin_lesen()
        if daten is None:
            return None
        seed = getattr(self.lizenz, "hauptadmin_seed", None) if passwort is None else H.tresor_oeffnen(daten, passwort)
        return admin_signatur.hauptadmin_schluessel(daten, seed) if seed else None

    def lizenz_anwenden(self):
        """Lizenzzustand auf die Oberfläche: Hinweis in der Statusleiste, Fenstertitel, Admin-Rechte (Einstellungen
        ohne Passwort), Aufdruck TESTVERSION, im Lesemodus ändernde Aktionen aus."""
        z = self.lizenz.zustand if self.lizenz else None
        if z is None:
            if self.db.nur_lesen:           # Lizenzprüfung fehlgeschlagen (Stufe 2): Lesemodus mit Grund anzeigen
                self.lizenz_hinweis.setText(f"Lesemodus: {self.db.nur_lesen}")
                stil.flaeche(self.lizenz_hinweis, "fehler")
                self.lizenz_hinweis.setVisible(True)
                self.lesemodus_anwenden()
            return
        farbe = "rot" if z.nur_lesen else z.farbe
        self.lizenz_hinweis.setText(z.hinweis if not z.nur_lesen else f"Lesemodus: {z.nur_lesen}")
        self.lizenz_hinweis.setToolTip("Hilfe → Lizenz …")
        stil.flaeche(self.lizenz_hinweis, {"gelb": "warn", "rot": "fehler"}.get(farbe))
        self.lizenz_hinweis.setVisible(bool(self.lizenz_hinweis.text()) and not z.admin)
        self.bereich.admin = z.admin
        info = admin_schutz.lizenz_info(z)       # für die Seite Arbeitsplätze und Rechte (über den Ordner)
        if self.db.einstellung(admin_schutz.LIZENZ_INFO) != info and not self.db.nur_lesen:
            self.db.einstellung_setzen(admin_schutz.LIZENZ_INFO, info)
        lizenz_pw = (z.inhalt or {}).get("admin_passwort") if z.stufe == "admin" else ""
        self.bereich.passwort_in_lizenz = bool(lizenz_pw) or z.hauptadmin   # Hauptadmin: Passwort über sein Menü
        from . import hauptadmin_menue
        hauptadmin_menue.anwenden(self, z)
        if z.admin and lizenz_pw and self.db.einstellung("passwort") != lizenz_pw and not self.db.nur_lesen:
            self.db.einstellung_setzen("passwort", lizenz_pw)   # nur der Hash: gilt so an allen Plätzen (Frage 3a)
        if z.admin and not self.bereich.sitzung.jemals:
            self.bereich.offen = True           # Admin-Passwort beim Start eingegeben
        if getattr(z, "hauptadmin", False) and self.bereich.sitzung.schluessel is None:
            self.bereich.sitzung.schluessel = self._haupt_schluessel()  # signiert die Admin-Vorgaben (SEC-01)
        self.bereich.neu_laden()
        pdf.AUFDRUCK = "TESTVERSION" if z.test else ""
        titel = f"{NAME} {update.stand_text(self.updater.lokal)}"
        self.setWindowTitle(titel + (" – Lesemodus" if z.nur_lesen else " – TESTVERSION" if z.test else ""))
        if z.nur_lesen:
            self.lesemodus_anwenden()
            self._lesemodus_aktiv = True
        elif getattr(self, "_lesemodus_aktiv", False) and not self.stumm:     # neue Lizenz geladen
            bausteine.mitteilen(self, "Lizenz", "Ändern ist wieder möglich. Bitte das Programm einmal neu starten, "
                                "damit alle Knöpfe wieder frei sind.")

    def lesemodus_anwenden(self, seite=None):
        """Im Lesemodus: ändernde Menüpunkte und Knöpfe aus (ansehen, exportieren, sichern geht weiter)."""
        if not self.db.nur_lesen:
            return
        from .lizenz_dialog import LESEMODUS_TIPP, lesemodus_anwenden
        if seite is not None:
            lesemodus_anwenden(seite)
            return
        for name in self.SCHREIBENDE_KUERZEL:
            self.kuerzel_aktionen[name].setEnabled(False)
        for text in self.SCHREIBENDE_DATEI:
            self.datei_aktionen[text].setEnabled(False)
        for w in [self.angebote, self.kunden, self.fracht, self.zukauf, self.material, self.bereich,
                  *self.offen.values()]:
            lesemodus_anwenden(w)
        self.einstellungen.setEnabled(False)
        self.einstellungen.setToolTip(LESEMODUS_TIPP)

    def admin_ablauf(self):
        """Uhr alle 30 s: nach admin_schutz.MINUTEN ohne Eingabe die geschützten Seiten wieder sperren."""
        if self.bereich.sitzung.ablauf_pruefen():
            self.bereich.schutz_anwenden()
            self.meldung("Admin gesperrt (15 Minuten ohne Eingabe).")

    def lizenz_zusatz(self, zusatz):
        """Aus Update-Datei bzw. Update-Ordner: neue Sperrliste übernehmen (kein Zeitabgleich übers Netz mehr,
        01.12.2026), dann den Zustand neu anzeigen."""
        if self.lizenz is None or not zusatz:
            return
        vorher = self.lizenz.zustand.stufe if self.lizenz.zustand else None
        try:
            if zusatz.get("sperrliste"):
                self.lizenz.sperrliste(zusatz["sperrliste"].decode("utf-8", "replace"))
            if zusatz.get("datum"):
                self.lizenz.zeit_abgleich(zusatz["datum"])
        except (OSError, ValueError):
            return
        if self.lizenz.zustand and self.lizenz.zustand.stufe != vorher:
            self.lizenz_anwenden()

    def lizenz_zeigen(self):
        from . import lizenz as lz
        from .lizenz_dialog import LizenzDialog
        if self.lizenz is None:         # Entwicklung/Tests: Zustand ohne Speichern anzeigen
            self.lizenz = lz.LizenzStelle(lz.ordner(self.db.pfad.parent), None)
        d = LizenzDialog(self, self.lizenz, stumm=self.stumm)
        if not self.stumm:
            d.exec()
        return d

    def neue_fassung(self):
        """Datei → Neue Fassung des Angebots (W10): für das offene Angebot, sonst für das in der Liste gewählte."""
        from .angebot_fenster import AngebotSeite
        seite = self.reiter.currentWidget()
        return self.angebote.neue_fassung(seite.id if isinstance(seite, AngebotSeite) else None)

    def angebot_schliessen(self, angebot_id):
        seite = self.offen.pop(angebot_id, None)
        if seite is not None:
            from . import dauermerker
            dauermerker.leeren()                # Angebots-Cache: alles Gerechnete geschrieben, bevor es zu ist
            self._cache_fuer_kollegen(angebot_id)
            if getattr(self.db, "server", None) is not None:     # Serverbetrieb: Verlauf, Reservierung frei
                from . import server_dialog
                server_dialog.freigeben(self, angebot_id)
            self.reiter.removeTab(self.reiter.indexOf(seite))
            from . import freigeben
            freigeben.nach_loeschen(seite)      # Systemcheck 19.11.: sonst bleibt das Angebot ganz im Speicher
            seite.deleteLater()
            if (self.db.angebot(angebot_id) or {}).get("vorgang") == "Beauftragt":
                from . import auslastung_austausch      # geänderter Auftrag: neue Freigabe für die Auslastung
                auslastung_austausch.abgleich(self.db, angebot_id)

    def _reiter_schliessen(self, i):
        w = self.reiter.widget(i)
        for aid, seite in list(self.offen.items()):
            if seite is w:
                self.angebot_schliessen(aid)

    def reiter_titel(self, seite):
        i = self.reiter.indexOf(seite)
        if i >= 0:
            self.reiter.setTabText(i, seite.titel())

    def befehlspalette(self):
        """Strg+K: Angebote, Kunden, Profile, Einstellungen und Befehle suchen und ausführen."""
        from .befehlspalette import Befehlspalette
        d = Befehlspalette(self)
        if not self.stumm:
            d.exec()
        return d

    def kunde_zeigen(self, kundennr, name=None):
        """Reiter Kunden mit diesem Kunden (gesucht nach Kundennummer, sonst Name) zeigen, eindeutig: Kundenprofil.
        Ergebnis: Treffer."""
        such = str(kundennr or name or "").strip()
        if not such:
            self.meldung("Im Angebot ist noch kein Kunde eingetragen.", fehler=True)
            return 0
        n = self.kunden.kunde_suchen(such)     # genau ein Treffer bzw. Kundennummer: gleich das Kundenprofil
        if not n:
            self.meldung(f"„{such}“ steht nicht im Kundenstamm.", fehler=True)
        return n

    def kunden_angebote(self, kundennr, name=None):
        """Reiter Angebote, gefiltert auf den Kunden (Kundennummer, sonst Name). Ergebnis: Anzahl Angebote."""
        such = str(kundennr or name or "").strip()
        if not such:
            return 0
        self.reiter.setCurrentWidget(self.angebote)
        self.angebote.suchen(such)
        return self.angebote.filter.rowCount()

    def server_ampel_verbindung(self, da):
        """S5: Server-Ampel bei Verbindungsverlust rot (da False) bzw. zurück auf den letzten Stand (da True)."""
        from . import server_dialog
        if da:
            server_dialog.ampel_wieder_da(self)
        else:
            server_dialog.ampel_zeigen(self, None)

    def notbetrieb_wechseln(self):
        """S2: Wechsel in den Notbetrieb ohne Neustart (Knopf aus verbindung_waechter, Entscheidung E4)."""
        from . import server_dialog
        return server_dialog.notbetrieb_wechseln(self)

    def meldung(self, text, fehler=False, aktion=None, bericht=None):
        """Ruhige Meldung in Einblendung und Verlauf (Selbsttest/stumm: Statusleiste). aktion = (Knopftext, Funktion), z. B. Rückgängig;
        bericht = (Titel, Einzelheiten): Knopf „Bericht“ (wenn keine andere Aktion) und Eintrag im Verlauf."""
        self.letzte_meldung = text
        self.letzte_aktion = aktion                 # Tests: die angebotene Aktion
        einblenden = not self.stumm and getattr(self, "verlauf", None) is not None
        # nicht doppelt (Plan B4 04.11.2026): mit Einblendung bleibt die Statusleiste leer, der Verlauf behält alles
        self.statusBar().setStyleSheet(f"color: {design.ROT};" if fehler else "")
        if einblenden:
            self.statusBar().clearMessage()
        else:
            self.statusBar().showMessage(text, 8000)
        if getattr(self, "verlauf", None) is None:  # noch beim Aufbau des Fensters
            return
        self.verlauf.merken(text, fehler, bericht)
        if aktion is None and bericht:
            from .einblendung import bericht_oeffnen
            aktion = ("Bericht …", lambda: bericht_oeffnen(self, bericht, text))
        if not self.stumm:                          # Selbsttest und Bildschirmfotos ohne Einblendung
            self.einblendung.zeigen(text, fehler, aktion)

    def einblendung_grenze(self):
        """Linker Rand der Übersicht des sichtbaren Angebots (Fensterkoordinaten) oder None: Einblendungen stehen
        links davon, damit sie Preise und Zeiten nicht verdecken (Prüfung 29.10.2026, O2)."""
        for s in self.offen.values():
            r = getattr(s, "uebersicht_rahmen", None)
            if s.isVisible() and r is not None and r.isVisible():
                return r.mapTo(self, QPoint(0, 0)).x()
        return None

    def angebot_spalten(self, modus):
        """Angebotsseite automatisch, drei- oder zweispaltig (U3); gilt sofort für alle offenen Angebote."""
        from .angebot_fenster import DREI_SPALTEN_EINSTELLUNG
        if getattr(self.db, "nur_lesen", False):
            return
        self.db.einstellung_setzen(DREI_SPALTEN_EINSTELLUNG, None if modus == "automatisch" else modus)
        for seite in list(self.offen.values()):
            seite.spalten_anwenden()

    def angebot_links_umschalten(self):
        """Strg+Umschalt+L: im sichtbaren Angebot die linke Spalte (Kopf, Kalkulation, Fracht) auf- oder einklappen."""
        seite = self.reiter.currentWidget()
        if any(s is seite for s in self.offen.values()):
            return seite.links_umschalten()
        self.meldung("Erst ein Angebot öffnen: Strg+Umschalt+L klappt dort Angebotskopf, Kalkulation und Fracht ein.")
        return False

    def positions_detail(self, an):
        """Detailbereich unter der Positionsliste ein- oder ausblenden (U4); gilt sofort für alle offenen Angebote."""
        from .angebot_fenster import DETAIL_EINSTELLUNG
        if (self.db.einstellung(DETAIL_EINSTELLUNG) is not False) == an or getattr(self.db, "nur_lesen", False):
            return
        self.db.einstellung_setzen(DETAIL_EINSTELLUNG, None if an else False)
        for seite in list(self.offen.values()):
            seite.detail_zeigen()

    def leiste_modus(self, modus, merken=True):
        """Seitenleiste automatisch, breit oder schmal (U2); merken = Wahl in den Einstellungen speichern."""
        self.reiter.oben.modus_setzen(modus, self.width())
        if merken and not getattr(self.db, "nur_lesen", False):
            from .navigation import EINSTELLUNG
            self.db.einstellung_setzen(EINSTELLUNG, self.reiter.oben.modus)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if getattr(self, "reiter", None) is not None:
            self.reiter.oben.fenster_breite(self.width())
        if getattr(self, "einblendung", None) is not None and self.einblendung.isVisible():
            self.einblendung.platzieren()

    def zeigen(self, seite):
        """Reiter oder Unterreiter der Einstellungen anzeigen (gesperrt: erst die Passwortabfrage). Die Sammlung
        der Einstellungen zeigt ihre erste Seite (Funktionen)."""
        if seite is self.einstellungen:
            seite = self.einstellungen.seiten[0]
        if seite in (self.zeitvorgaben.saetze, self.zeitvorgaben.schritte):
            seite = self.zeitvorgaben
        if getattr(seite, "t", None) is not None and seite.t.name == "zusatzarbeiten":
            seite = self.zusatz
        if hasattr(self, "kunden") and seite is self.kunden.tabelle:   # Kundentabelle steht im Bereich Kunden
            self.kunden.zeigen("tabelle")
            seite = self.kunden
        if self.bereich.unter.indexOf(seite) >= 0:
            self.bereich.zeigen(seite)
            seite = self.bereich
        self.reiter.setCurrentWidget(seite)

    def materialanfragen_zeigen(self, nummer=None):
        """Reiter Materialanfragen, gefiltert auf ein Angebot."""
        self.reiter.setCurrentWidget(self.materialanfragen)
        self.materialanfragen.zeigen_fuer(nummer)
        return self.materialanfragen

    def material_zeigen(self, position=None, seite=None):
        """Seite Material zeigen; mit Position: gefiltert auf deren Profilart, deren Material markiert. Die Seite merkt
        sich das Angebot als Ziel für „Zuweisen“."""
        m = self.material
        m.ziel_seite = seite
        self.reiter.setCurrentWidget(m)
        m.neu_laden()
        if position:
            pr = self.db.kontext().profile.get(position.get("profil_id")) or {}
            m.suche.setText("")
            if pr.get("form"):
                m.filter_setzen("form", {pr["form"]})
            if not m.auswaehlen(position.get("profil_id"), position.get("werkstoff_id")):
                m.alle_box.setChecked(True)
                m.auswaehlen(position.get("profil_id"), position.get("werkstoff_id"))
        return m

    def einstellung_zeigen(self, name):
        """Seite der Einstellungen mit dieser Einstellung zeigen (Befehlspalette, Hinweise). Einstellungen
        ausgeschalteter Bereiche zeigt sie nicht (A-2026-004 Ergänzung A)."""
        if not funktionen.einstellung_an(name):
            return None
        seite = self.einstellungen.seite_von(name)
        if seite is not None:
            from . import einstellungen_ordnung
            self.bereich.unter.mindestens(einstellungen_ordnung.ebene_von(name))     # Ebene reicht (26.11.2026)
            self.zeigen(seite)
        return seite


    def ueber_zeigen(self, zeigen=True):
        """Hilfe → Über: Marke NexTube mit Icon, Version, Daten, Lizenz. Ergebnis: Text (Tests)."""
        from . import marke, versionsmanifest
        text = (f"<b style='font-size:16pt'>{NAME}</b> {update.stand_text(self.updater.lokal)}<br>{marke.UNTERTITEL}."
                f"<br>{versionsmanifest.kurz()}"       # gemeinsamer Auslastungskern (A-2026-005, E-14)
                f"<br>{URHEBER}<br>Daten: {self.db.pfad}{self.datenort_text()}"
                + (f"<br>{self.lizenz.text()}<br>Rechner-ID: {self.lizenz.rechner}" if self.lizenz else ""))
        if zeigen:
            box = QMessageBox(QMessageBox.NoIcon, f"Über {NAME}", text, QMessageBox.Ok, self)
            box.setIconPixmap(marke.pixmap(96))
            box.exec()
        return text

    def funktionen_anwenden(self):
        """Funktionen ein/aus (funktionen.py) sofort anwenden: Hauptreiter, Menü Datei, Seiten der Einstellungen,
        Startseite und offene Angebote."""
        for f in funktionen.FUNKTIONEN:
            if f.reiter and hasattr(self, f.reiter):
                self.reiter.setTabVisible(self.reiter.indexOf(getattr(self, f.reiter)), funktionen.an(f.name))
        for text, a in getattr(self, "datei_aktionen", {}).items():
            a.setVisible(funktionen.datei_an(text))
        nav = self.bereich.unter
        for i in range(nav.count()):
            nav.verbergen(i, not funktionen.seite_an(einstellungen_nav.schluessel(nav.widget(i))))
        for w in self.einstellungen.seiten:        # Einstellungen ausgeschalteter Bereiche (A-2026-004 Erg. A)
            if w.gebaut:
                w.filtern(w._suche)
        if "material" in getattr(self, "kuerzel_aktionen", {}):    # Bearbeiten → Materialanfrage (E-Mail) …
            self.kuerzel_aktionen["material"].setVisible(funktionen.an("funktion_materialanfrage"))
        self.rechte_anwenden()          # Rollen kommen wie die Funktionen mit dem Abgleich (Paket 6)
        if not funktionen.an(funktionen.ANFRAGEN):      # Anzeige über der Taskleiste weg (A-2026-004 Erg. A)
            from . import anfragen_anzeige
            a = anfragen_anzeige.anzeige(self, erzeugen=False)
            if a is not None:
                a.hide()
        if hasattr(getattr(self, "kunden", None), "funktionen_anwenden"):    # Aufträge beim Kunden
            self.kunden.funktionen_anwenden()
        for s in self.seiten:
            if hasattr(s, "funktionen_anwenden"):
                s.funktionen_anwenden()
        self.start.neu_laden()
        if hasattr(getattr(self, "zukauf", None), "funktionen_anwenden"):     # zentrale Zukaufartikelverwaltung
            self.zukauf.funktionen_anwenden()
        for seite in list(getattr(self, "offen", {}).values()):
            if hasattr(seite, "funktionen_anwenden"):
                seite.funktionen_anwenden()

    # Großes System-Update 19.11.2026: Reiterwechsel ohne Änderung rechnet nicht alles neu. Angebot und Angebotsliste
    # werden beim Zeigen nur neu geladen, wenn sich seit ihrem letzten Laden etwas in der Datendatei geändert hat
    # (Stammdaten, irgendein Angebot, jede Änderung über diese Verbindung, Schreiben anderer Programme), ein Kollege
    # das Angebot geöffnet hat, der Tag gewechselt hat oder das Laden länger als ANZEIGE_HOECHSTENS_S her ist.
    ANZEIGE_HOECHSTENS_S = 300

    def anzeige_stand(self, w):
        """Merkmal für „seit dem letzten Laden unverändert“ der Seite w (nur Angebot und Angebotsliste), sonst None."""
        from .angebot_fenster import AngebotSeite, AngeboteSeite
        if not isinstance(w, (AngebotSeite, AngeboteSeite)):
            return None
        try:
            kollegen = teilen.kollegen_offen(self.db) if teilen.mehrplatz(self.db) else {}
            if isinstance(w, AngebotSeite):
                kollegen = kollegen.get((getattr(w, "kopf", None) or {}).get("nummer"))
            else:
                kollegen = sorted(kollegen.items())
            return (self.db.stammdaten_stand(), self.db.angebote_stand(), self.db.con.total_changes,
                    datetime.date.today(), repr(kollegen))
        except Exception:           # noqa: BLE001 – im Zweifel neu laden wie bisher
            return None

    def reiter_gewechselt(self, _):
        w = self.reiter.currentWidget()
        if not hasattr(w, "neu_laden") or w is getattr(self, "_frisch", None):
            return
        import time
        from . import diagnose
        merk = getattr(w, "_anzeige_merk", None)
        from . import tempo
        with tempo.abschnitt("Reiterwechsel: Stand prüfen", 0.05):
            stand = self.anzeige_stand(w)
        if stand is not None and merk is not None and merk[0] == stand \
                and time.monotonic() - merk[1] < self.ANZEIGE_HOECHSTENS_S:
            diagnose.merker_zaehlen("Reiterwechsel ohne Neuladen", True)
            return
        if stand is not None:
            diagnose.merker_zaehlen("Reiterwechsel ohne Neuladen", False)
        w.neu_laden()           # merkt sich danach selbst ihren Stand (anzeige_merken)

    def anzeige_merken(self, w):
        """Nach jedem vollständigen Laden von Angebot oder Angebotsliste: Stand merken (reiter_gewechselt)."""
        import time
        stand = self.anzeige_stand(w)
        w._anzeige_merk = (stand, time.monotonic()) if stand is not None else None

    def versand_an(self):
        """Reiter Versand und Palettenschein eingeschaltet (Einstellung 'versand_aktiv', Vorgabe ja)?"""
        return funktionen.an(funktionen.VERSAND, self.db)

    # -------------------------------------------------------------- Benutzer und Rollen (Paket 6)
    def rechte_anwenden(self):
        """Rechte des angemeldeten Benutzers (rollen.py): Seiten ohne Recht ausblenden, Angebote nur sehen =
        Lesemodus, Reiter der Aufträge; in der Statusleiste der Benutzer."""
        from . import rollen
        if not hasattr(self, "versand"):
            return
        if self._anmeldung is not None:
            self._anmeldung.auffrischen()       # geänderte Rollen/Rechte gelten sofort (Zugangssystem Paket D)
        from . import zugang_uebersicht_fenster
        zugang_uebersicht_fenster.anwenden(self)
        # Schalter (funktionen.reiter_an, eine Quelle für alle Bereiche) und zusätzlich die Rechte (A-2026-004 Erg. A)
        for name, bereich in (
                ("angebote", rollen.B_ANGEBOTE), ("anfragen_seite", rollen.B_ANGEBOTE),
                ("materialanfragen", rollen.B_ANGEBOTE), ("kunden", rollen.B_ANGEBOTE), ("fracht", rollen.B_ANGEBOTE),
                ("zukauf", rollen.B_ANGEBOTE), ("auftraege", rollen.B_AUFTRAEGE), ("produktion", rollen.B_PRODUKTION),
                ("auswertung", rollen.B_AUSWERTUNG), ("versand", rollen.B_VERSAND), ("fertigung", rollen.B_PRODUKTION),
                ("lager", rollen.B_PRODUKTION), ("rahmen", None), ("austausch", None)):
            i = self.reiter.indexOf(getattr(self, name, None)) if hasattr(self, name) else -1
            if i >= 0:
                self.reiter.setTabVisible(i, funktionen.reiter_an(name, self.db) and (
                    bereich is None or rollen.darf(self.db, bereich, rollen.SEHEN)))
        self.auftraege.rechte_anwenden()
        self.auftraege.knopf["austausch"].setVisible(funktionen.an(funktionen.AUSTAUSCH, self.db))
        if hasattr(self, "start"):
            self.start.rolle_anwenden()
        if hasattr(self, "meine_leiste"):       # Leiste des (neu) angemeldeten Benutzers, Funktionen ein/aus
            from . import werkzeugleiste_qt
            werkzeugleiste_qt.aendern(self)
        darf_angebote = rollen.darf(self.db, rollen.B_ANGEBOTE) and not self.db.nur_lesen
        for name in self.ANGEBOT_KUERZEL:           # Menü und Tastenkürzel, die Angebote anlegen oder ändern
            if name in getattr(self, "kuerzel_aktionen", {}):
                self.kuerzel_aktionen[name].setEnabled(darf_angebote)
        for text in self.ANGEBOT_DATEI:
            if text in getattr(self, "datei_aktionen", {}):
                self.datei_aktionen[text].setEnabled(darf_angebote)
        from . import einfach_seite         # angemeldeter Benutzer: seine Bedienoberfläche (25.11.2026)
        einfach_seite.benutzer_pruefen(self)
        if not rollen.darf(self.db, rollen.B_ANGEBOTE):
            from .lizenz_dialog import lesemodus_anwenden
            for w in (self.angebote, *self.offen.values()):
                lesemodus_anwenden(w)
        info = getattr(self, "benutzer_info", None)
        if info is not None:
            an = rollen.aktiv(self.db)
            k = rollen.angemeldet(self.db)
            e = rollen.benutzer(self.db).get(k) or {}
            s = self._anmeldung.sitzung if self._anmeldung is not None else None
            if s is not None and not s.beendet and s.entwickler:      # Entwickler-Ausweis (Paket C)
                info.setText(f"Benutzer: {self._anmeldung.text()}")
                an = True
            else:
                info.setText(f"Benutzer: {e.get('name') or k or '–'} ("
                             + (", ".join(rollen.ROLLE_TITEL[x] for x in e.get("rollen") or ()) or "nur sehen")
                             + ")")
            info.setVisible(an)

    @property
    def anmeldung(self):
        """Anmeldung dieses Programms (Zugangssystem Paket C, zugang_anmeldung)."""
        if self._anmeldung is None:
            from . import zugang_anmeldung
            self._anmeldung = zugang_anmeldung.Anmeldung(self.db, self.lizenz)
        return self._anmeldung

    def benutzer_anmelden(self, kuerzel=None, geheim=None, totp_code=None):
        """Zusammenarbeit → Benutzer anmelden …: Benutzer wählen, Passwort/PIN (und Einmalcode) oder Entwickler-Ausweis
        (zugang_fenster.AnmeldeDialog). Mit kuerzel und geheim ohne Fenster. Ergebnis: ja/nein."""
        an = self.anmeldung
        if kuerzel is None:
            if not an.auswahl() and not an.ausweis_finden()[0]:
                self.meldung("Es gibt noch keine Benutzer mit Passwort oder PIN: Benutzer legt der Admin unter "
                             "Einstellungen → Arbeitsplätze und Rechte an. Bis dahin gilt das Kürzel dieses "
                             "Arbeitsplatzes.")
                return False
            from PySide6.QtWidgets import QDialog
            from .zugang_fenster import AnmeldeDialog
            if AnmeldeDialog(self, an).exec() != QDialog.Accepted:
                return False
        else:
            if not an.pflicht():
                self.meldung("Die Benutzerverwaltung ist aus: Rollen vergibt der Admin unter Einstellungen → "
                             "Arbeitsplätze und Rechte. Bis dahin gilt das Kürzel dieses Arbeitsplatzes.")
                return False
            e = an.anmelden(kuerzel, geheim, totp_code)
            if not e.ok:
                self.meldung(e.text, fehler=True)
                return False
        self._nach_anmeldung()
        self.meldung(f"Angemeldet: {an.text()}.")
        return True

    def _nach_anmeldung(self):
        self.rechte_anwenden()
        if self.sperr_waechter is None and not self.stumm:
            from .zugang_fenster import Waechter
            self.sperr_waechter = Waechter(self, self.anmeldung)

    def anmeldung_beim_start(self):
        """Beim Start anmelden, sobald es Benutzer mit Passwort oder PIN gibt (E5a, ohne automatisches Anmelden).
        Ergebnis: weiter ja/nein (Beenden = Programm zu)."""
        from . import rollen
        if self.db.server is not None:      # Serverbetrieb: schon am Server angemeldet (eigener Login)
            if rollen.SITZUNG is not None:
                rollen.SITZUNG.kuerzel = self.db.server.kuerzel
            self.rechte_anwenden()
            return True
        if self.db.notbetrieb is not None:  # Notbetrieb: offline mit dem Server-Kürzel angemeldet (Plan B 02.12.2026)
            if rollen.SITZUNG is not None:
                rollen.SITZUNG.kuerzel = self.db.notbetrieb.get("kuerzel", "")
            self.rechte_anwenden()
            return True
        if self.stumm or not self.anmeldung.pflicht():
            return True
        from PySide6.QtWidgets import QDialog
        from .zugang_fenster import AnmeldeDialog
        d = AnmeldeDialog(None, self.anmeldung, beim_start=True)
        if d.exec() != QDialog.Accepted:
            return False
        self._nach_anmeldung()
        if d.ergebnis is not None and d.ergebnis.passwort_aendern:
            self.meldung("Der Administrator hat ein neues Passwort verlangt: bitte unter Einstellungen → "
                         "Arbeitsplätze und Rechte ändern lassen.", fehler=True)
        return True

    def benutzer_wechseln(self, frage=True):
        """Benutzer → Benutzer wechseln: offene Fenster schließen (jedes fragt nach Ungespeichertem), abmelden und
        das Anmeldefenster zeigen. Abbrechen dort: Programm bleibt gesperrt, bis sich jemand anmeldet."""
        from . import zugang_fenster
        if frage and not self.stumm and not zugang_fenster.wechsel_fragen(self):
            return False
        if not zugang_fenster.offene_fenster_schliessen(self):
            self.meldung("Benutzer nicht gewechselt: ein Fenster ist noch offen.", fehler=True)
            return False
        self.anmeldung.abmelden(wechsel=True)
        self.rechte_anwenden()
        if self.stumm:
            return True
        from PySide6.QtWidgets import QDialog
        while True:
            d = zugang_fenster.AnmeldeDialog(self, self.anmeldung, beim_start=True, titel="Benutzer wechseln")
            if d.exec() == QDialog.Accepted:
                self._nach_anmeldung()
                self.meldung(f"Angemeldet: {self.anmeldung.text()}.")
                return True
            if self.anmeldung.pflicht():    # ohne Anmeldung kein Weiterarbeiten: Beenden schließt das Programm
                self.close()
                return False
            return True

    def sitzung_sperren(self):
        """Sofort sperren (Strg+Alt+L): weiter nur mit dem eigenen Passwort."""
        if not self.anmeldung.angemeldet():
            self.meldung("Niemand angemeldet.")
            return False
        self.anmeldung.sperren()
        self.sitzung_gesperrt()
        return True

    def sitzung_gesperrt(self):
        """Sperrbildschirm (Waechter nach Inaktivität oder sitzung_sperren)."""
        if self.stumm:
            return
        from .zugang_fenster import SperrDialog
        d = SperrDialog(self, self.anmeldung)
        if d.exec() == SperrDialog.WECHSELN:
            self.benutzer_wechseln(frage=False)

    def versand_anwenden(self):
        """Reiter Versand nach der Einstellung ein- oder ausblenden (Menüeinträge prüfen beim Öffnen selbst)."""
        self.reiter.setTabVisible(self.reiter.indexOf(self.versand), self.versand_an())
        self.rechte_anwenden()
        if self.versand_an():
            self.versand.neu_laden()

    def auftraege_an(self):
        """Seite Aufträge eingeschaltet (Einstellung 'auftraege_aktiv', Vorgabe ja)?"""
        return funktionen.an(funktionen.AUFTRAEGE, self.db)

    def auftrag_zeigen(self, uid):
        """Seite Aufträge mit diesem Auftrag zeigen."""
        if not self.auftraege_an():
            return False
        self.reiter.setCurrentWidget(self.auftraege)
        self.auftraege.suche.blockSignals(True)
        self.auftraege.suche.clear()
        self.auftraege.suche.blockSignals(False)
        self.auftraege.filter_setzen("Alle", "Alle Termine", "")
        return self.auftraege.waehlen(uid)

    def rahmen_an(self):
        """Seite Rahmenaufträge eingeschaltet (Einstellung 'rahmen_aktiv', Vorgabe ja)?"""
        return funktionen.an(funktionen.RAHMEN, self.db)

    def rahmen_aus_angebot(self, angebot_id):
        """„Rahmenauftrag aus Angebot …“ (Vorgang-Menü der Angebotsliste): Rahmen anlegen und öffnen."""
        if not angebot_id or not self.rahmen_an():
            return None
        self.reiter.setCurrentWidget(self.rahmen)
        return self.rahmen.aus_angebot(angebot_id=angebot_id)

    def in_auftrag_uebernehmen(self, angebot_ids, dialog=None, hinweis=""):
        """„Angebot in Auftrag übernehmen“ (Angebotsliste, nach „Beauftragt“): Zusammenfassung, dann Auftrag."""
        from . import auftraege_seite
        if not self.auftraege_an() or not angebot_ids:
            return None
        from .staffel_einzelangebot import auftrag_konflikt     # nur eine Stufe je Auftrag (C-2026-005 P6-D)
        konflikt = auftrag_konflikt(self.db, angebot_ids)
        if konflikt:
            self.meldung(konflikt, fehler=True)
            return None
        uid = auftraege_seite.uebernehmen_mit_dialog(self, angebot_ids, dialog, hinweis=hinweis)
        if uid:
            self.auftraege.neu_laden()
        return uid

    def fertigung_an(self):
        """Reiter Fertigung eingeschaltet (Einstellung 'fertigung_aktiv', Vorgabe ja)?"""
        return funktionen.an(funktionen.FERTIGUNG, self.db)

    def fertigung_anwenden(self):
        self.reiter.setTabVisible(self.reiter.indexOf(self.fertigung), self.fertigung_an())
        self.rechte_anwenden()
        if self.fertigung_an():
            self.fertigung.neu_laden()

    def fertigung_zeigen(self, angebot_id):
        """Reiter Fertigung mit dem Auftrag markiert; nur beauftragte Angebote (sonst Hinweis). Ergebnis: True."""
        if not self.fertigung_an():
            return False
        self.fertigung.neu_laden()
        if not any(z["id"] == angebot_id for z in self.fertigung.zeilen):
            self.meldung("Fertigungsstatus: erst nach „Beauftragt“ (Vorgang ▾).", fehler=True)
            return False
        self.reiter.setCurrentWidget(self.fertigung)
        self.fertigung.waehlen(angebot_id)
        return True

    def lager_an(self):
        """Reiter Lager und „Material aus Lager …“ eingeschaltet (Einstellung 'lager_aktiv', Vorgabe nein)?"""
        return funktionen.an(funktionen.LAGER, self.db)

    def lager_anwenden(self):
        self.reiter.setTabVisible(self.reiter.indexOf(self.lager), self.lager_an())
        self.rechte_anwenden()
        if self.lager_an():
            self.lager.neu_laden()

    def palettenschein(self, angebot_id):
        """Fenster „Palettenbegleitschein“ eines Angebots (nur beauftragte; sonst Hinweis)."""
        if not self.versand_an():
            return None
        a = self.db.angebot(angebot_id) or {}
        if a.get("vorgang") != "Beauftragt":
            self.meldung(f"Angebot {a.get('nummer') or ''}: Palettenschein erst nach „Beauftragt“ (Vorgang ▾).",
                         fehler=True)
            return None
        from . import palettenschein_dialog
        return palettenschein_dialog.oeffnen(self, angebot_id)

    def nachfassen_geaendert(self, angebot_id):
        """Nach Nachfassen/Wiedervorlage (Plan A9): Startseite, Angebotsliste und Versandverlauf im Angebot neu."""
        self.start.neu_laden()
        self.angebote.neu_laden()
        seite = self.offen.get(angebot_id)
        if seite is not None:
            seite.kopf["versand"] = (self.db.angebot(angebot_id) or {}).get("versand") or []
            seite._ergebnisse_anzeigen()

    def ansicht_anwenden(self):
        """Theme, Schriftgröße und Dichte aus den Einstellungen sofort übernehmen (ohne Neustart).
        Qt muss dabei jedes offene Fenster neu gestalten; mit großen offenen Angeboten dauerte das 11 s ohne jedes
        Zeichen (Supportpaket 16.12.2026, Dichte „komfortabel“): darum Sanduhr und ein benannter Abschnitt im
        tempo.log."""
        from PySide6.QtWidgets import QApplication
        from . import tempo
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            with tempo.abschnitt("Ansicht wechseln (alle offenen Fenster neu gestalten)"):
                stil.ansicht_wechseln(QApplication.instance(), self, self.db.einstellung("ansicht_thema"),
                                      self.db.einstellung("ansicht_schrift"), self.db.einstellung("ansicht_dichte"))
                from . import symbole
                symbole.versehen(self, nur_auffrischen=True)    # gesetzte Symbole in der neuen Theme-Farbe
                if hasattr(self, "meine_leiste"):   # Symbole der eigenen Leiste und Schnellzugriffe in Theme-Farbe
                    from . import werkzeugleiste_qt
                    werkzeugleiste_qt.aendern(self)
        finally:
            QApplication.restoreOverrideCursor()

    def alles_neu_laden(self):
        self.start.neu_laden()
        self.angebote.neu_laden()
        self.versand.neu_laden()
        self.auftraege.neu_laden()
        self.produktion.neu_laden()
        for seite in self.offen.values():
            seite.neu_laden()
        for s in self.seiten:
            s.neu_laden()
        self.zukauf.neu_laden()
        self.material.neu_laden(erzwingen=True)
        self.zusatz.neu_laden()
        self.einstellungen.neu_laden()
        self.fracht.neu_laden()

    def anleitung_oeffnen(self, datei=ANLEITUNG):
        """Bedienungsanleitung.pdf bzw. Kurzanleitung.pdf neben dem Programm (liegt im ZIP), beim Entwickeln aus dem
        Ordner anleitung. Geöffnet wird eine Kopie im Datenordner (anleitung_kopie). Ergebnis: geöffnete Datei."""
        for pfad in (self.programmordner / datei, self.programmordner.parent / "anleitung" / datei):
            if pfad.is_file():
                pfad = anleitung_kopie(pfad, self.db.pfad.parent / ANLEITUNG_KOPIE)
                self.datei_oeffnen(pfad)
                return pfad
        bausteine.warnen(self, Path(datei).stem, f"{datei} wurde nicht gefunden.\n\n"
                         f"Sie gehört in den Programmordner:\n{self.programmordner}")
        return None

    def sicherung_erstellen(self):
        pfade, fehler = self.db.sicherungen()
        if fehler:
            self.meldung(fehler, fehler=True)
            if not self.stumm:
                bausteine.warnen(self, "Datensicherung", f"Sicherung erstellt: {pfade[0]}\n\n{fehler_text(fehler)}")
        else:
            self.meldung("Sicherung erstellt: " + " und ".join(str(p) for p in pfade))
        return pfade

    def closeEvent(self, ereignis):
        """Beim Beenden die eigenen Angebote in den gemeinsamen Ordner legen und eine Sicherung (eine je Tag, wird
        überschrieben), auch in den zweiten Sicherungsordner. Die Schritte stehen als Abschnitte „Beenden: …“ im
        Zeitwächter und als Zeile „Messung Programmende“ im tempo.log (Supportpaket 17.12.2026: jedes Programmende
        stand dort als „Hänger“ mit irreführendem Ort und letztem Klick, ohne Dauer)."""
        import time
        from . import tempo
        t0 = time.perf_counter()
        schritte = []
        with tempo.abschnitt("Programm beenden"):
            weiter = self._beenden_schritte(schritte)
        if not weiter:
            ereignis.ignore()
            return
        if getattr(self, "tempo", None) is not None:
            tempo.messung("Programmende", time.perf_counter() - t0,
                          "Abschnitte: " + tempo._abschnitte_text(schritte) if schritte else "")
            self.tempo.stoppen()
        from . import anfragen_anzeige          # kleine Anzeige über der Taskleiste mit dem Programm schließen
        anfragen_anzeige.schliessen(self)
        modul = getattr(getattr(self, "fertigung", None), "auslastung_modul", None)
        if modul is not None:                   # eingebettete Rohrlaser Auslastung: Takt aus, Datenbank zu
            modul.schliessen()
        if self.sperr_waechter is not None:
            self.sperr_waechter.beenden()
        if self._anmeldung is not None and self._anmeldung.angemeldet():
            self._anmeldung.ps.abmelden()          # Sitzung endet mit dem Programm (zg_sitzungen, Protokoll)
        super().closeEvent(ereignis)

    def _beenden_schritte(self, schritte):
        """Schritte von closeEvent vor dem Schließen; schritte bekommt (Name, Dauer) je Schritt. Ergebnis: False, wenn
        das Beenden abgebrochen wird (Rückfrage mit Nein)."""
        import contextlib
        import time
        from . import tempo

        @contextlib.contextmanager
        def schritt(name):
            t = time.perf_counter()
            with tempo.abschnitt(f"Beenden: {name}", 0.05):
                try:
                    yield
                finally:
                    d = time.perf_counter() - t
                    if d >= 0.05:
                        schritte.append((f"Beenden: {name}", d))

        con = getattr(self.db, "con", None)
        if not self.stumm and con is not None and not db_verbindung.ist_sqlite(con):     # S2: gemerkte Eingaben
            n = len(verbindung_waechter.ausstehend(self.db))
            if n:
                from . import bausteine
                bausteine.mitteilen(self, "Eingaben noch nicht gespeichert",
                                    f"{n} Eingabe(n) sind noch nicht in der Datenbank (Server nicht erreichbar). Sie "
                                    "sind auf diesem PC als Datei gemerkt und werden beim nächsten Start nachgetragen.")
        if not self.stumm and not self.db.nur_lesen and teilen.aktiv(self.db):
            from . import teilen_fenster
            with schritt("Abgleich gemeinsamer Ordner"):
                abgeglichen = teilen_fenster.abgleichen(self, lesen=False, leise=True, beenden=True)
            if abgeglichen is None and QMessageBox.warning(
                    self, "Abgleichen", "Die eigenen Angebote ließen sich nicht in den gemeinsamen Ordner legen "
                    "(siehe Statuszeile). Die Kollegen sehen den Stand nach dem nächsten Abgleich.\n\n"
                    "Trotzdem beenden?", QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
                return False
            with schritt("Angebots-Cache ablegen"):
                self._cache_beim_beenden()
                try:
                    teilen.lebenszeichen_schreiben(self.db, ende=True)      # Kollegen sehen gleich: nicht mehr da
                except OSError:
                    pass
        if getattr(self.db, "server", None) is not None:     # Serverbetrieb: abmelden, Reservierungen frei
            from . import server_dialog
            with schritt("am Server abmelden"):
                try:
                    server_dialog.mehrplatz_beenden(self)
                except Exception:       # noqa: BLE001 – darf das Beenden nie abbrechen
                    from . import protokoll
                    protokoll.warnung("Zusammenarbeit am Server beim Beenden nicht sauber abgemeldet")
        if not self.stumm:
            from . import fenster_merken, werkzeugleiste_qt
            with schritt("Fenster merken"):
                fenster_merken.sitzung_merken(self)     # offene Angebote für den nächsten Start (B4)
                werkzeugleiste_qt.zustand_merken(self)  # Lage von Werkzeugleiste und Info-Panel je Benutzer
            with schritt("Sicherung"):
                try:
                    _, fehler = self.db.sicherungen(zusatz="beenden")
                except Exception as e:      # noqa: BLE001 – ein Fehler in der Sicherung darf das Beenden nie abbrechen
                    fehler = f"{type(e).__name__}: {e}"     # (sonst laufen Hintergrund-Threads weiter, Absturz 20.11.)
                    from . import protokoll
                    protokoll.warnung(f"Sicherung beim Beenden: {fehler}")
            if fehler and QMessageBox.warning(
                    self, "Datensicherung", f"Die Sicherung beim Beenden ist nicht vollständig:\n\n{fehler}\n\n"
                    "Trotzdem beenden?", QMessageBox.Yes | QMessageBox.No) != QMessageBox.Yes:
                return False
        return True

    def datenort_text(self):
        """' (portabel)' bzw. ' (installiert)' hinter dem Pfad der Datendatei."""
        return f" ({self.orte.art})" if self.orte else ""

    def archivieren(self):
        """Daten und Sicherung → Alte Angebote archivieren (archiv_dialog.py, Vorschlag 5b)."""
        from . import archiv_dialog
        return archiv_dialog.archivieren(self)

    def archiv_dialog(self):
        from .archiv_dialog import ArchivDialog
        d = ArchivDialog(self)
        if d.exec() and d.zurueckgeholt:
            self.angebot_oeffnen(d.zurueckgeholt)

    def angebots_auswertung(self):
        """Analyse → Angebots-Auswertung: Trefferquote je Kunde, Kategorie, Preisklasse, Absagegründe (nur Admin, wie
        die Kennzahlen der Startseite)."""
        if not (getattr(self, "bereich", None) and self.bereich.admin):
            self.meldung("Die Angebots-Auswertung zeigt Kennzahlen und braucht Admin-Rechte "
                         "(Hilfe → Lizenz → Admin freischalten …).", fehler=True)
            return None
        from .absage_dialog import AuswertungDialog
        d = AuswertungDialog(self)
        if not self.stumm:
            d.exec()
        return d

    def stiller_kunde(self, kundennr, wahl=None):
        """V3 (Vorschläge 11.11.2026): still gewordener Stammkunde – Nachfass-Mail (E-Mail-Datei mit den zuletzt
        gefertigten Artikeln) oder 4 Wochen ausblenden. wahl 'mail' / 'aus' ersetzt die Rückfrage (Tests).
        Ergebnis: Pfad der E-Mail-Datei, 'aus' oder None."""
        import json
        from . import mail as mail_
        from . import materialanfrage as ma
        from . import vertrieb
        kunde = self.db.kunde(kundennr) or {}
        if wahl is None:
            box = QMessageBox(self)
            box.setWindowTitle("Lange nichts bestellt")
            box.setText(f"{kunde.get('name') or kundennr}: Nachfass-Mail vorbereiten oder den Hinweis 4 Wochen "
                        "ausblenden?")
            mail_k = box.addButton("Nachfass-Mail …", QMessageBox.AcceptRole)
            aus_k = box.addButton("4 Wochen ausblenden", QMessageBox.DestructiveRole)
            box.addButton("Abbrechen", QMessageBox.RejectRole)
            box.exec()
            wahl = "mail" if box.clickedButton() is mail_k else "aus" if box.clickedButton() is aus_k else None
        if wahl == "aus":
            try:
                d = json.loads(self.db.einstellung(vertrieb.STILL_AUS) or "{}")
            except (TypeError, ValueError):
                d = {}
            d[str(kundennr)] = (datetime.date.today() + datetime.timedelta(days=28)).isoformat()
            self.db.einstellung_setzen(vertrieb.STILL_AUS, json.dumps(d))
            self.start.neu_laden()
            return "aus"
        if wahl != "mail":
            return None
        einst = self.db.einstellungen()
        text = vertrieb.nachfass_text(kunde, vertrieb.letzte_artikel(self.db, kundennr))
        ziel = Path(self.db.einstellung("ablageordner") or Path.home()) / (
            f"Nachfassen {mail_.sauber(str(kunde.get('name') or kundennr))} {datetime.date.today():%Y-%m-%d}.eml")
        try:
            ziel.parent.mkdir(parents=True, exist_ok=True)
            pfad = ma.eml(ziel, str(kunde.get("email") or ""), "Neue Laserteile bei uns?",
                          ma.mit_signatur(text, ma.signatur(einst)))
        except OSError as e:
            self.meldung(f"Nachfass-Mail nicht gespeichert: {fehler_text(e)}", fehler=True)
            return None
        if not self.stumm:
            self.datei_oeffnen(pfad)
        self.meldung(f"Nachfass-Mail an {kunde.get('name') or kundennr} vorbereitet: {pfad}")
        return pfad

    def onlinepreise(self, vorwahl=None, zeigen=True):
        """Analyse → Online-Preise (18.11.2026): Preisvergleich, Preisverlauf, Lieferanten, Protokoll."""
        from .onlinepreise_dialog import OnlinePreiseDialog
        d = OnlinePreiseDialog(self.db, self, vorwahl)
        if zeigen and not self.stumm:
            d.exec()
        return d

    def onlinepreise_auto(self, anlass, paare=None):
        """Automatischer Abruf der fälligen Lieferanten (Start, Uhr, Öffnen eines Angebots); nie ein Fehler."""
        try:
            from .onlinepreise_dialog import auto_abruf
            return auto_abruf(self, anlass, paare)
        except Exception:
            return []

    def schnellpreis(self):
        """Analyse → Schnellpreis (Vorschlag V5): Richtpreis für Telefonanfragen, nichts wird gespeichert. Ergebnis:
        der Dialog (im Selbsttest ohne exec)."""
        from .schnellpreis_dialog import SchnellpreisDialog
        d = SchnellpreisDialog(self)
        if not self.stumm:
            d.exec()
        return d

    def step_viewer(self, pfad=None, stelle="STEP-Viewer"):
        """Eigener STEP-Viewer (Master-Auftrag 24.11.2026): Datei ohne Angebot öffnen, messen, Konturen und Schneidweg
        prüfen, bei Bedarf ins Angebot übernehmen (step_viewer_fenster.py). Ergebnis: das Fenster."""
        from . import step_viewer_fenster
        return step_viewer_fenster.oeffnen(self, pfad, stelle=stelle)

    def kostentreiber_zeigen(self, zeigen=True, zeitraum=None):
        """CALC-030: Kostentreiber über die beauftragten Angebote (kostentreiber.auswertung), je Bearbeitungsart und
        Abmessung Top 10 mit Anzahl der Aufträge. zeigen=False: nur der Dialog (Tests)."""
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHeaderView, QTableWidget,
                                       QTableWidgetItem, QVBoxLayout)
        from . import kostentreiber as kt
        from .rechnen import zahl
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            r = kt.auswertung(self.db, zeitraum=kt.ZEITRAUM if zeitraum is None else zeitraum)
        finally:
            QApplication.restoreOverrideCursor()
        d = QDialog(self)
        d.setWindowTitle("Kostentreiber")
        d.setProperty("dialog_rahmen", True)       # freigegebener Dialog-Rahmen (Variante B, 28.11.2026)
        d.ergebnis = r
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel(
            f"Beauftragte Angebote der letzten 12 Monate: {r['auftraege']} (gerechnet {r['gerechnet']}, ohne "
            f"Schnittplan {r['nicht_gerechnet']}). Laser und Gas zusammen {zahl(r['summe_eur'])} €, "
            f"{zahl(r['summe_s'] / 3600, 1)} h. Je Zeile die Anzahl der Aufträge: wenige Aufträge = wenig Aussage."))

        def tabelle(titel, zeilen, mit_ist):
            lay.addWidget(QLabel(f"<b>{titel}</b> (Top {kt.TOP} nach Kosten)"))
            sp = ["Name", "Zeit [h]", "Kosten [€]", "Teile", "Aufträge"] + (["Ist gegen Soll", "Teile mit Ist"]
                                                                             if mit_ist else [])
            t = QTableWidget(len(zeilen), len(sp))
            t.setHorizontalHeaderLabels(sp)
            for i, x in enumerate(zeilen):
                werte = [x["name"], zahl(x["s"] / 3600, 2), f"{x['eur']:.2f}".replace(".", ","), zahl(x["teile"], 0),
                         str(x["auftraege"])]
                if mit_ist:
                    werte += ["" if x["abweichung"] is None else f"{zahl(100 * x['abweichung'], 1)} %",
                              str(x["n_ist"])]
                for c, w in enumerate(werte):
                    t.setItem(i, c, QTableWidgetItem(w))
            t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
            lay.addWidget(t)
            return t
        d.arten = tabelle("Je Bearbeitungsart", r["arten"], False)
        d.abmessungen = tabelle("Je Abmessung", r["abmessungen"], True)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        d.resize(900, 640)
        if zeigen:
            d.exec()
        return d

    def regelkatalog_zeigen(self, zeigen=True):
        """QA-006: alle Regeln des Angebots-Checks mit ID, Stufe, Grund und Ort; WARNUNG und HINWEIS einstellbar
        (WARNUNG, HINWEIS, aus), FEHLER nicht. zeigen=False: nur der Dialog (Tests)."""
        from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHeaderView, QTableWidget,
                                       QTableWidgetItem, QVBoxLayout)
        from . import regelkatalog as rk
        d = QDialog(self)
        d.setWindowTitle("Prüfregeln (Regelkatalog)")
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel("Alle Regeln des Angebots-Checks. WARNUNG und HINWEIS lassen sich auf eine andere Stufe "
                             "stellen oder abschalten; FEHLER bleibt immer FEHLER."))
        t = QTableWidget(len(rk.REGELN), 6)
        t.setHorizontalHeaderLabels(["ID", "Regel", "Vorgabe", "Stufe", "Grund", "Ort"])
        stufen = rk.laden(self.db)
        d.auswahl = {}
        for r, regel in enumerate(rk.REGELN):
            for c, w in ((0, regel.id), (1, regel.titel), (2, regel.stufe), (4, regel.grund), (5, regel.ort)):
                t.setItem(r, c, QTableWidgetItem(w))
            if regel.stufe == rk.FEHLER:
                t.setItem(r, 3, QTableWidgetItem(rk.FEHLER))
                continue
            box = QComboBox()
            box.addItems(list(rk.WAEHLBAR))
            box.setCurrentText(rk.stufe(regel, stufen))
            box.setEnabled(not self.db.nur_lesen)
            box.currentTextChanged.connect(lambda w, rid=regel.id: rk.setzen(self.db, rid, w))
            t.setCellWidget(r, 3, box)
            d.auswahl[regel.id] = box
        t.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        t.setMinimumWidth(900)
        lay.addWidget(t)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        if zeigen:
            d.exec()
        return d

    def automatik_protokoll(self, dialog=None):
        """Analyse → Automatik-Protokoll … (Automationen 03.11.2026, 14a): was das Programm von selbst erledigt hat,
        mit Rückgängig."""
        from . import automatik_dialog
        return automatik_dialog.zeigen(self, dialog)

    def schweiss_richtwerte_neu(self, antwort=None):
        """Aufgabe „Neue Schweiß-Richtwerte verfügbar“ (schweiss_neu, Plan Schweißbaugruppe Teil 2, A5): Rückfrage
        mit den neuen Regeln; „Laden“ trägt sie als Richtwert ein (Rückgängig in der Meldung), „Nicht mehr melden“
        blendet die Aufgabe aus. antwort (Tests): "laden", "aus" oder "nein". Ergebnis: Anzahl neuer Zeilen."""
        from . import schweiss_neu
        zeilen = schweiss_neu.offen(self.db)
        if not zeilen:
            self.meldung("Alle Schweiß-Richtwerte sind schon eingetragen.")
            return 0
        if antwort is None:
            box = QMessageBox(self)
            box.setWindowTitle("Neue Schweiß-Richtwerte")
            box.setText(f"Das Programm kennt {len(zeilen)} neue Regel(n) der Schweiß-Vorkalkulation, die in den "
                        "Stammdaten noch fehlen. Vorhandene Werte werden nicht geändert; die neuen Zeilen bekommen "
                        "den Status „Richtwert“ und wirken ab dem nächsten Vorkalkulieren.")
            box.setInformativeText("\n".join(f"{z['art']} – {z['wert']}: {zahl_als_text(z['zahl'], 2)} "
                                             f"{z.get('einheit') or ''}" for z in zeilen[:20]))
            ja = box.addButton("Laden", QMessageBox.AcceptRole)
            aus = box.addButton("Nicht mehr melden", QMessageBox.DestructiveRole)
            box.addButton("Abbrechen", QMessageBox.RejectRole)
            box.exec()
            antwort = "laden" if box.clickedButton() is ja else "aus" if box.clickedButton() is aus else "nein"
        if antwort == "aus":
            schweiss_neu.ausblenden(self.db)
            self.start.automatik_laden()
            self.meldung("Neue Schweiß-Richtwerte werden nicht mehr gemeldet (Einstellungen › Schweiß-Vorkalkulation "
                         "› Richtwerte laden holt sie jederzeit nach).")
            return 0
        if antwort != "laden":
            return 0
        neue = schweiss_neu.laden(self.db)
        self.alles_neu_laden()

        def zurueck():
            schweiss_neu.zurueck(self.db, neue)
            self.alles_neu_laden()
            self.meldung(f"Richtwerte entfernt: {len(neue)} Zeile(n).")
        self.meldung(f"Schweiß-Richtwerte geladen: {len(neue)} Regel(n) neu ({', '.join(schweiss_neu.arten(zeilen))}), "
                     "vorhandene unverändert.", aktion=("Rückgängig", zurueck))
        return len(neue)

    def ki_zentrale(self, dialog=None):
        """KI → KI-Zentrale … (lokale KI-Plattform 20.11.2026): Status, Modelle, Empfehlungen, Lernen, Wissen,
        Protokoll. Alles nur auf diesem PC bzw. im Firmennetz."""
        from . import ki_zentrale
        return ki_zentrale.zeigen(self, dialog)

    def ki_assistent(self):
        """KI → KI-Assistent … (Strg+Alt+K): Fragen zum offenen Angebot oder zu allen Daten; ändert nichts."""
        from . import ki_assistent
        return ki_assistent.zeigen(self)

    def lernsystem(self, dialog=None):
        """Datei → Produktionsdaten & Lernsystem … (Patrick 20.11.2026): gemessene Zeiten der TRUMPF-LST gegen die
        Kalkulation, gelernte Faktoren freigeben (lst_dashboard.py)."""
        from . import lst_dashboard
        return lst_dashboard.zeigen(self, dialog)

    def lernzentrale(self, dialog=None):
        """KI → Lernzentrale … (Patrick 08.11.2026 „Programm soll lernen“): alles Gelernte, einzeln vergessen."""
        from . import lernen_dialog
        return lernen_dialog.zeigen(self, dialog)

    def preiswaechter(self):
        """Preiswächter (9a): haben sich Preis-Stammdaten geändert, einmal die Sammel-Preisprüfung rechnen; das
        Ergebnis zeigt die Startseite. Läuft beim Start und alle paar Minuten; ändert nie ein Angebot."""
        from . import preiswaechter
        if self.db.nur_lesen:
            return None
        try:
            if not preiswaechter.noetig(self.db):
                return None
            erg = preiswaechter.pruefen(self.db)
        except Exception:
            return None
        if erg.get("angebote"):
            self.start.neu_laden()
        return erg

    def _start_pruefangebote(self):
        """K4 (Plan Angebotskalkulation): einmal je Programmversion alle Prüfangebote neu rechnen; ab 2 % Abweichung
        eine Meldung mit „Anzeigen“. Ändert nie ein Angebot. Ergebnis: auffällige Zeilen oder None."""
        from . import pruefangebote
        try:
            if self.db.nur_lesen or not pruefangebote.nach_update_noetig(self.db, VERSION):
                return None
            liste = pruefangebote.pruefen(self.db)
            pruefangebote.nach_update_gerechnet(self.db, VERSION)
        except Exception:
            return None
        auff = pruefangebote.auffaellig(liste)
        if auff:
            self.meldung(f"Prüfangebote nach dem Update auf {VERSION}: {len(auff)} von {len(liste)} weichen um "
                         f"mindestens 2 % ab.", fehler=True, aktion=("Anzeigen", lambda: self.pruefangebote_zeigen()))
        else:
            self.meldung(f"Prüfangebote nach dem Update auf {VERSION}: alle {len(liste)} unverändert (unter 2 %).")
        return auff

    def pruefangebote_zeigen(self, zeigen=True):
        """Analyse → Prüfangebote … (K4): alle Prüfangebote mit der Basis ihrer Referenz neu gerechnet. Ergebnis: der
        Dialog."""
        from . import pruefangebote
        from .tabelle_dialog import TabellenDialog
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            liste = pruefangebote.pruefen(self.db)
        finally:
            QApplication.restoreOverrideCursor()

        def referenz(m):
            if not m:
                return self.meldung("Bitte Prüfangebote markieren.", fehler=True)
            if self.db.nur_lesen or not (getattr(self, "bereich", None) and self.bereich.admin):
                return self.meldung("Neue Referenz nur als Admin und nicht im Lesemodus.", fehler=True)
            n = pruefangebote.neue_referenz(self.db, [liste[r]["id"] for r in m], VERSION)
            self.meldung(f"{n} Prüfangebot(e): Preise von heute als neue Referenz übernommen.")
            d.accept()

        def pz(x):
            return "" if x is None else zahl_als_text(x, 2)
        zeilen = [[r["nummer"], r["kunde"], f"{r['seit']} ({r['version']})", pz(r["alt"]), pz(r["neu"]),
                   pz(r["abweichung"]), (zahl_als_text(100 * r["prozent"], 1) + " %") if r["prozent"] is not None
                   else "", r["fehler"] or pruefangebote.bausteine_text(r)] for r in liste]
        auff = pruefangebote.auffaellig(liste)
        farben = {i: stil.farbe(stil.ROT) for i, r in enumerate(liste) if r in auff}
        d = TabellenDialog(self, "Prüfangebote",
                           f"{len(liste)} Prüfangebote, neu gerechnet mit den Preisen und Zeiten ihrer Referenz. Rot = "
                           "mindestens 2 % Abweichung (durch ein Programm-Update oder geänderte Stammdaten wie "
                           "Zusatzarbeiten und Einstellungen). Am Angebot ändert sich nichts. Markieren: rechte "
                           "Maustaste in der Angebotsliste (Admin).",
                           ["Angebot", "Kunde", "Referenz seit", "Netto Referenz [€]", "Netto heute [€]",
                            "Abweichung [€]", "Abweichung", "Größte Änderungen"], zeilen, rechts=(3, 4, 5, 6),
                           farben=farben, knoepfe=[("Als neue Referenz übernehmen", referenz)], breite=1100)
        d.liste = liste
        if zeigen and not self.stumm:
            d.exec()
        return d

    def offene_pruefen(self, zeigen=True):
        """Analyse → Offene Angebote prüfen … (Vorschlag H1a): verschickte, gültige Angebote mit festgeschriebenen
        Preisen gegen die aktuellen Stammdaten; neue Fassung für markierte. Ergebnis: der Dialog."""
        from . import sammel_preis
        from .tabelle_dialog import TabellenDialog
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            liste = sammel_preis.pruefen(self.db)
        finally:
            QApplication.restoreOverrideCursor()

        def fassungen(m):
            if not m:
                return self.meldung("Bitte Angebote markieren.", fehler=True)
            if self.db.nur_lesen:
                return self.meldung("Die Datendatei ist nur zum Lesen geöffnet.", fehler=True)
            neu = sammel_preis.neue_fassungen(self.db, [liste[r]["id"] for r in m])
            self.angebote.neu_laden()
            self.meldung(f"{len(neu)} neue Fassung(en) mit aktuellen Preisen angelegt.")
            d.accept()

        zeilen = [[r["nummer"], r["kunde"], r["datum"], r["gueltig_bis"], zahl_als_text(r["alt"], 2),
                   zahl_als_text(r["neu"], 2), zahl_als_text(r["abweichung"], 2),
                   (zahl_als_text(100 * r["prozent"], 1) + " %") if r["prozent"] is not None else ""] for r in liste]
        farben = {i: stil.farbe(stil.ROT) for i, r in enumerate(liste) if (r["prozent"] or 0) > 0.02}
        d = TabellenDialog(self, "Offene Angebote prüfen",
                           f"{len(liste)} verschickte, noch gültige Angebote mit festgeschriebenen Preisen, gerechnet "
                           "mit den aktuellen Stammdaten. Rot = heute mehr als 2 % teurer.",
                           ["Angebot", "Kunde", "Datum", "gültig bis", "Netto fest [€]", "Netto heute [€]",
                            "Abweichung [€]", "Abweichung"], zeilen, rechts=(4, 5, 6, 7), farben=farben,
                           knoepfe=[("Neue Fassung für markierte", fassungen)])
        d.liste = liste
        if zeigen and not self.stumm:
            d.exec()
        return d

    def monatsbericht(self, jahr=None, monat=None, pfad=None):
        """Analyse → Monatsbericht … (Vorschlag H3b, nur Admin): PDF eines Monats (Vorgabe: Vormonat).
        Ergebnis: Pfad oder None."""
        from PySide6.QtWidgets import QFileDialog
        from . import monatsbericht
        if not admin_schutz.ist_admin(self.db):
            self.meldung("Den Monatsbericht erstellt nur ein Admin (Schloss oben in den Einstellungen).", fehler=True)
            return None
        if jahr is None or monat is None:
            h = datetime.date.today().replace(day=1) - datetime.timedelta(days=1)
            jahr, monat = jahr or h.year, monat or h.month
            if not self.stumm:
                from PySide6.QtWidgets import QInputDialog
                text, ok = QInputDialog.getText(self, "Monatsbericht", "Monat (MM.JJJJ):", text=f"{monat:02d}.{jahr}")
                if not ok:
                    return None
                try:
                    monat, jahr = (int(x) for x in text.strip().split("."))
                except ValueError:
                    self.meldung("Bitte den Monat als MM.JJJJ eingeben.", fehler=True)
                    return None
        if pfad is None:
            vorschlag = str(Path(self.db.einstellung("ablageordner") or Path.home()) / f"Monatsbericht_{jahr}-{monat:02d}.pdf")
            if self.stumm:
                pfad = vorschlag
            else:
                pfad, _ = QFileDialog.getSaveFileName(self, "Monatsbericht speichern", vorschlag, "PDF (*.pdf)")
                if not pfad:
                    return None
        try:
            monatsbericht.pdf(pfad, monatsbericht.bericht(self.db, jahr, monat), self.db.einstellungen())
        except OSError as e:
            self.meldung(f"Monatsbericht: {fehler_text(e)}", fehler=True)
            return None
        self.meldung(f"Monatsbericht gespeichert: {pfad}")
        if not self.stumm:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(pfad)))
        return pfad

    def preis_simulator(self):
        """Analyse → Preis-Simulator: Was-wäre-wenn für die offenen Angebote (nichts wird gespeichert)."""
        from .preis_simulator_dialog import PreisSimulatorDialog
        d = PreisSimulatorDialog(self)
        d.rechnen()
        d.exec()

    def angebote_vergleichen(self, a=None, b=None):
        """Analyse → Angebote vergleichen (angebotsvergleich_dialog): zwei Angebote aus CSV/ZIP oder der Angebotsliste
        Position für Position; a, b = IDs aus der Angebotsliste (Kontextmenü „Vergleichen …“). Ergebnis: der Dialog
        (im Selbsttest ohne exec)."""
        from .angebotsvergleich_dialog import AngebotsvergleichDialog
        d = AngebotsvergleichDialog(self)
        if a is not None:
            d.angebot_waehlen("A", a)
        if b is not None:
            d.angebot_waehlen("B", b)
        if not self.stumm:
            d.exec()
        return d

    def auslastung_seite(self):
        """Seite Auslastung zeigen: im Reiter Fertigung, sonst (Reiter ausgeschaltet) als Fenster."""
        seite = getattr(self, "fertigung", None)
        if seite is not None and self.reiter.isTabVisible(self.reiter.indexOf(seite)):
            self.reiter.setCurrentWidget(seite)
            seite.auslastung_zeigen()
            return seite.auslastung
        return self.maschinenauslastung()

    def maschinenauslastung(self):
        """Analyse → Maschinenauslastung: Bedarf und Kapazität je Maschine und Woche (auslastung.py). Ergebnis: der
        Dialog (im Selbsttest ohne exec)."""
        from .auslastung_dialog import AuslastungDialog
        d = AuslastungDialog(self)
        if not self.stumm:
            d.exec()
        return d

    def reklamationen(self):
        """Analyse → Reklamationen: offene bzw. alle Reklamationen und Quote je Fehlerart, Kunde, Werkstoff
        (reklamation.py). Ergebnis: der Dialog (im Selbsttest ohne exec)."""
        from .reklamation_dialog import ReklamationenDialog
        d = ReklamationenDialog(self)
        if not self.stumm:
            d.exec()
        return d

    def wiederherstellen_dialog(self):
        from .sicherung_dialog import WiederherstellenDialog
        d = WiederherstellenDialog(self)
        if d.exec() and d.gewaehlt:
            self.daten_ersetzen(d.gewaehlt, dokumente=d.dokumente)

    def datenspeicher_anzeigen(self):
        """Daten und Sicherung → Datenbank: wo die Daten liegen (PostgreSQL auf diesem PC, einzige Datenbank seit dem
        19.11.2026). Ein Wechsel zurück auf SQLite ist nicht mehr vorgesehen. Ergebnis: der Text."""
        from . import datenspeicher
        text = datenspeicher.status(self.db)
        self.meldung(text)
        if not self.stumm:
            m = QMessageBox(QMessageBox.Information, "Datenbank", text, parent=self)
            verbinden = zurueck = ablage = verwaltung = uebertragen = notbetrieb_ = None
            if self.db.server is not None or self.db.notbetrieb is not None:     # Plan B 02.12.2026
                notbetrieb_ = m.addButton("Server, Netz und Notbetrieb …", QMessageBox.ActionRole)
            if self.db.server is not None and self.db.server.verwalter:     # Patrick 29.11.: 200+ Angebote per Knopf
                from . import server_uebertragen
                if server_uebertragen.lokal_vorhanden(self.db.pfad) is not None:
                    uebertragen = m.addButton("Lokale Daten auf den Server übertragen …", QMessageBox.ActionRole)
            if self.db.notbetrieb is not None:      # im Notbetrieb wird die Betriebsart nicht umgestellt
                pass
            elif self.ist_hauptadmin_oder_frei():     # Umstellen der Betriebsart (Serverversion S1)
                if self.db.server is None:
                    verbinden = m.addButton("Mit dem Server verbinden …", QMessageBox.ActionRole)
                else:
                    verwaltung = m.addButton("Serververwaltung …", QMessageBox.ActionRole)    # Paket B 29.11.
                    ablage = m.addButton("Ablage am Server …", QMessageBox.ActionRole)       # S3
                    zurueck = m.addButton("Zurück zur lokalen Datenbank …", QMessageBox.ActionRole)
            elif self.db.server is None:    # Echttest 29.11.2026: Knopf immer zeigen, Freischalten erklären
                verbinden = m.addButton("Mit dem Server verbinden …", QMessageBox.ActionRole)
                m.setInformativeText(GESCHUETZT_VERBINDEN)
            m.addButton(QMessageBox.Close)
            m.exec()
            from . import server_dialog
            if notbetrieb_ is not None and m.clickedButton() is notbetrieb_:
                from . import notbetrieb_fenster
                notbetrieb_fenster.status_dialog(self)
            elif uebertragen is not None and m.clickedButton() is uebertragen:
                server_dialog.lokal_uebertragen(self)
            elif verwaltung is not None and m.clickedButton() is verwaltung:
                self.serververwaltung()
            elif ablage is not None and m.clickedButton() is ablage:
                server_dialog.ablage_einstellen(self)
            elif verbinden is not None and m.clickedButton() is verbinden:
                if not self.ist_hauptadmin_oder_frei():
                    bausteine.mitteilen(self, "Mit dem Server verbinden", GESCHUETZT_VERBINDEN)
                    return text
                server_dialog.verbinden(self, self.db.pfad)
            elif zurueck is not None and m.clickedButton() is zurueck:
                server_dialog.zurueck(self, self.db.pfad)
        return text

    def serververwaltung(self):
        """Zusammenarbeit → Serververwaltung (nur Verwalter am Server, Paket B 29.11.2026). Ergebnis: Dialog oder None."""
        from . import server_verwaltung_fenster
        return server_verwaltung_fenster.oeffnen(self)

    def ist_hauptadmin_oder_frei(self):
        """Darf die Betriebsart umstellen: Hauptadmin-Lizenz, freigeschalteter Admin oder Verwalter am Server."""
        if self.db.server is not None:
            return self.db.server.verwalter
        try:
            from . import admin_schutz
            if not admin_schutz.aktiv(self.db) or admin_schutz.ist_admin(self.db):
                return True
        except Exception:       # noqa: BLE001 – im Zweifel nur mit Hauptadmin-Lizenz
            from . import protokoll
            protokoll.warnung("Admin-Prüfung für die Betriebsart misslungen")
        stelle = getattr(self, "lizenz", None)
        return bool(getattr(stelle, "hauptadmin", False))

    def daten_exportieren(self):
        from PySide6.QtWidgets import QFileDialog
        vorschlag = self.ablage_lokal() / f"Rohrlaser-Daten {datetime.date.today():%Y-%m-%d}.zip"
        ziel, _ = QFileDialog.getSaveFileName(self, "Daten exportieren", str(vorschlag), "Export-Datei (*.zip)")
        if ziel:
            self.export_schreiben(ziel)

    def export_schreiben(self, ziel):
        try:
            info = self.db.exportieren(ziel)
        except (OSError, RuntimeError) as e:
            self.meldung(f"Export nicht gelungen: {fehler_text(e)}", fehler=True)
            if not self.stumm:
                bausteine.warnen(self, "Daten exportieren", f"Der Export ist nicht gelungen:\n\n{fehler_text(e)}")
            return None
        self.meldung(f"Daten exportiert: {ziel} ({info['anzahl'].get('angebote', 0)} Angebote)")
        if not self.stumm:
            bausteine.mitteilen(self, "Daten exportieren",
                                f"Alle Daten stehen in\n{ziel}\n\n{info['anzahl'].get('angebote', 0)} Angebote, "
                                f"{info['anzahl'].get('positionen', 0)} Positionen. Mit „Daten importieren …“ "
                                "lassen sie sich in der portablen oder installierten Version oder auf einem "
                                "anderen Rechner einlesen.")
        return info

    def daten_importieren(self):
        from PySide6.QtWidgets import QFileDialog
        datei, _ = QFileDialog.getOpenFileName(self, "Daten importieren", str(self.ablage_lokal()),
                                               "Export, Sicherung oder Datendatei (*.zip *.db)")
        if datei:
            self.daten_ersetzen(datei, zusatz="vor_Import")

    def daten_ersetzen(self, quelle, zusatz="vor_Wiederherstellung", dokumente=False):
        """Alle Daten durch eine Sicherung, Datendatei oder Export-Datei ersetzen (vorher Sicherung des jetzigen
        Stands). Offene Angebote werden geschlossen und alles neu geladen. dokumente: auch die Angebotsdokumente
        auf den Stand der Sicherung bringen (Schritt 4, dokumente_sicherung.zurueckholen). Ergebnis: info oder None."""
        from .datenbank import datei_info
        if Path(quelle).resolve() == self.db.pfad.resolve():
            self.meldung("Das ist die Datendatei, mit der das Programm gerade arbeitet.", fehler=True)
            return None
        if not self.stumm:
            try:
                i = datei_info(quelle) if Path(quelle).suffix.lower() == ".db" else None
            except Exception:
                i = None
            inhalt = (f"\n\nInhalt: {i['anzahl'].get('angebote', 0)} Angebote, letzte Änderung "
                      f"{i.get('letzte_aenderung') or '–'}." if i else "")
            if not bausteine.entscheiden(
                    self, "Daten ersetzen", f"Alle Daten (Stammdaten, Einstellungen, Angebote) durch\n{quelle}\n"
                    f"ersetzen?{inhalt}\n\nDer jetzige Stand wird vorher gesichert (Sicherung …_{zusatz}) und lässt "
                    "sich damit zurückholen.", ja="Ersetzen", nein="Behalten", gefaehrlich=True):
                return None
        for aid in list(self.offen):
            self.angebot_schliessen(aid)
        try:
            info, vorher = self.db.wiederherstellen(quelle, zusatz=zusatz)
        except (OSError, RuntimeError) as e:
            self.meldung(f"Nicht ersetzt: {fehler_text(e)}", fehler=True)
            if not self.stumm:
                bausteine.warnen(self, "Daten ersetzen", f"Die Daten wurden nicht ersetzt:\n\n{fehler_text(e)}")
            return None
        self.alles_neu_laden()
        doku = ""
        if dokumente:
            from . import dokumente_sicherung
            try:
                doku = " " + dokumente_sicherung.text(dokumente_sicherung.zurueckholen(quelle, self.ablage()))
            except OSError as e:
                doku = f" Angebotsdokumente nicht zurückgeholt: {fehler_text(e)}"
        self.meldung(f"Daten ersetzt aus {Path(quelle).name}; der vorige Stand liegt in {vorher.name}.{doku}")
        if not self.stumm:
            bausteine.mitteilen(self, "Daten ersetzt", f"Die Daten stammen jetzt aus\n{quelle}\n\n"
                                f"Der vorige Stand ist gesichert:\n{vorher}" + (f"\n\n{doku.strip()}" if doku
                                                                                 else ""))
        return info

    def datenordner_oeffnen(self):
        self.datei_oeffnen(self.db.pfad.parent)

    def verbindung_weg_melden(self, fehler):
        """Verbindung zur Datenbank brach während einer Aktion ab (Laptop-Test 29.11.2026, B5-02: vorher „Unerwarteter
        Fehler“). Geführte Meldung: Noch einmal (gleich neu verbinden), Weiter (der Wächter verbindet von selbst neu),
        Beenden. Ergebnis: 'nochmal', 'weiter' oder 'beenden'."""
        from . import protokoll
        if self.stumm:
            return "weiter"
        while True:
            box = QMessageBox(QMessageBox.Warning, "Verbindung zum Server unterbrochen", protokoll.verbindung_text(
                fehler_text(fehler)) + "\n\nLokal arbeiten (eigene Daten dieses PCs) geht nach einem Neustart des "
                "Programms im Startfenster.")
            nochmal = box.addButton("Noch einmal", QMessageBox.AcceptRole)
            box.addButton("Weiter", QMessageBox.RejectRole)
            beenden = box.addButton("Beenden", QMessageBox.DestructiveRole)
            box.exec()
            if box.clickedButton() is beenden:
                self.close()
                return "beenden"
            if box.clickedButton() is not nochmal:
                return "weiter"
            if verbindung_waechter.erreichbar(self.db):
                self.meldung("Verbindung zum Server wieder da.")
                return "nochmal"

    def ablage(self):
        """Ordner für PDF und CSV-Export: mit gemeinsamem Ordner dessen Unterordner „Angebote“ (Einstellung
        teilen_ablage, Patrick 28.10.2026), sonst die eigene Ablage (ablage_lokal)."""
        gemeinsam = teilen.unterordner(self.db, teilen.ANGEBOTE, "teilen_ablage", anlegen=True)
        if gemeinsam is None and teilen.server(self.db):
            p, ok, text = teilen.ablage_zustand(self.db)
            if p is not None and not ok:    # Echttest 29.11.2026: nicht still in den lokalen Ordner ausweichen
                from . import protokoll
                protokoll.warnung(f"Ablage am Server nicht erreichbar, Ausgabe vorerst lokal: {text}")
        return gemeinsam if gemeinsam is not None else self.ablage_lokal()

    def ablage_lokal(self):
        """Ablage dieses Arbeitsplatzes (Einstellung 'Ablageordner', sonst portabel 'Angebote' neben dem Programm,
        installiert Dokumente\\Rohrlaser Angebote)."""
        vorgabe = self.orte.ablage if self.orte else self.programmordner / ausgabe.ABLAGE
        return ausgabe.ablageordner(self.db.einstellung("ablageordner"), vorgabe)

    def ablage_oeffnen(self):
        try:
            self.datei_oeffnen(self.ablage())
        except OSError as e:
            bausteine.warnen(self, "Ablage", f"Der Ablageordner lässt sich nicht öffnen:\n{fehler_text(e)}")

    def angebot_ordner(self, kopf):
        """Ordner des Angebots in der Ablage ('2026-00042 Kunde', Fassungen 'Fassung 2' darin), wird angelegt.
        Vorher werden Ordner vorläufiger Nummern auf die endgültige umbenannt. OSError: nicht anlegbar."""
        ablage = self.ablage()
        lokal = self.ablage_lokal()
        grund = angebotsordner.teile(kopf)[0]
        if ablage != lokal and not angebotsordner.finden(ablage, grund) and angebotsordner.finden(lokal, grund):
            if teilen.server(self.db):
                # Serverbetrieb (Echttest 29.11.2026, Angebot aus der lokalen Datenbank übernommen): jede Ausgabe in
                # die Ablage am Server; der bisherige Ordner kommt einmal mit (nichts überschrieben, lokal bleibt er)
                n = angebotsordner.mitnehmen(angebotsordner.finden(lokal, grund), ablage)
                from . import protokoll
                protokoll.info(f"Angebotsordner {grund}: {n} Dateien aus {lokal} in die Ablage am Server kopiert")
            else:
                ablage = lokal      # Ordner aus der Zeit vor dem gemeinsamen Ordner bleibt, wo er ist
        angebotsordner.umnummerieren_offen(self.db, ablage)
        return angebotsordner.ordner(ablage, kopf)

    def austausch_zeigen(self, kundennr="", angebot="", auftrag="", titel=""):
        """Knopf „Dateien im Austausch“ (Kunde, Angebot, Auftrag): Reiter Austausch mit den zugeordneten Dateien."""
        seite = getattr(self, "austausch", None)
        if seite is None:
            return None
        if not funktionen.an(funktionen.AUSTAUSCH, self.db):      # ausgeschaltet: direkter Aufruf tut nichts
            return None
        self.reiter.setCurrentWidget(seite)
        return seite.zeige_zuordnung(kundennr=kundennr, angebot=angebot, auftrag=auftrag, titel=titel)

    def austausch_angebot(self, kopf=None):
        """„Dateien im Austausch“ zum Angebot: Angebotsnummer, PPEASE-Nummer und Auftragsnummer des Kunden."""
        if kopf is None:
            w = self.reiter.currentWidget()
            kopf = getattr(w, "kopf", None) if any(x is w for x in self.offen.values()) else None
        if not kopf:
            self.meldung("Bitte zuerst ein Angebot öffnen.")
            return None
        from . import ppease_ablage
        nummern = [kopf.get("nummer"), ppease_ablage.gemerkt(self.db, kopf.get("id")).get("nummer")]
        return self.austausch_zeigen(angebot=[str(n) for n in nummern if n], auftrag=kopf.get("auftragsnr") or "",
                                     titel=f"Angebot {kopf.get('nummer') or ''}".strip())

    def angebot_ordner_oeffnen(self, kopf):
        """Knopf „Ordner öffnen“: Ordner des Angebots im Explorer (ohne Angebot: die ganze Ablage)."""
        if not kopf:
            return self.ablage_oeffnen()
        try:
            ordner = self.angebot_ordner(kopf)
        except OSError as e:
            bausteine.warnen(self, "Ablage", f"Der Ordner des Angebots lässt sich nicht anlegen:\n{fehler_text(e)}")
            return None
        self.datei_oeffnen(ordner)
        return ordner

    def ppease_ablage(self, kopf=None, dialog=None):
        """Dokumentenablage nach PPEASE-Angebotsnummer (Patrick 19.11.2026, ppease_dialog.py). kopf: Angebot; ohne:
        das sichtbare Angebot, sonst nur hinzugefügte Dateien. dialog(d) bedient das Fenster statt exec (Tests).
        Ergebnis: das Fenster."""
        from . import anfragen_akten
        from .ppease_dialog import PpeaseDialog
        seite = None
        if kopf is None:
            w = self.reiter.currentWidget()
            seite = w if any(s is w for s in self.offen.values()) else None
            kopf = getattr(seite, "kopf", None)
        elif kopf.get("id") in self.offen:
            seite = self.offen[kopf["id"]]
        if kopf and kopf.get("id"):
            kopf = self.db.angebot(kopf["id"]) or kopf
        ordner = None
        if kopf:
            try:
                ordner = self.angebot_ordner(kopf)
            except OSError:
                ordner = None
        dateien = []
        if kopf and kopf.get("id"):
            try:
                if anfragen_akten.aktiv(self.db):
                    if not getattr(self.db, "nur_lesen", False):
                        # Vermerk „abgelegt“ nachholen, falls er beim letzten Verschieben nicht gespeichert wurde
                        from . import ppease_ablage
                        anfragen_akten.abgelegt_vermerken(self.db, kopf["id"],
                                                          ppease_ablage.verschoben_paare(self.db, kopf["id"]))
                    abl = anfragen_akten.ablage(self.db)
                    for nr in anfragen_akten.akten_zum_angebot(self.db, kopf["id"]):
                        akte = abl.lesen(nr)
                        if akte is not None:
                            dateien += [d["pfad"] for d in akte.dateien() if not d.get("gesperrt")
                                        and not d.get("abgelegt")]      # schon im PPEASE-Ordner (26.11.2026)
            except (OSError, ValueError):
                dateien = []
        erstellen = None
        if seite is not None and hasattr(seite, "angebotsdokument"):
            erstellen = lambda: seite.angebotsdokument(oeffnen=False)  # noqa: E731
        d = PpeaseDialog(self, self.db, kopf, ordner, dateien, oeffnen=self.datei_oeffnen,
                         kuerzel=anfragen_akten.kuerzel(self.db), stumm=self.stumm, akte_erstellen=erstellen,
                         nach_verschieben=lambda paare, i=(kopf or {}).get("id"):
                         anfragen_akten.abgelegt_vermerken(self.db, i, paare) if i else 0)
        if dialog:
            dialog(d)
        elif not self.stumm:
            d.exec()
        return d

    def lose_dateien_verschieben(self):
        """Einmalig je Ablage: Dateien aus der Zeit vor den Angebotsordnern in den Ordner ihres Angebots."""
        try:
            n = angebotsordner.lose_verschieben_einmal(self.db, self.ablage_lokal())
        except (OSError, sqlite3.Error):
            return 0
        if n:
            self.meldung(f"{n} Datei(en) der Ablage in die Ordner ihrer Angebote verschoben.")
        return n

    def datei_oeffnen(self, pfad):
        """Datei oder Ordner mit dem zugehörigen Programm öffnen (im Selbsttest nicht)."""
        if self.stumm:
            return
        if sys.platform == "win32":
            os.startfile(str(pfad))
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(pfad)))
