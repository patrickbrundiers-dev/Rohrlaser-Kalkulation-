"""Angebote: Übersicht, Angebotsbearbeitung (Kopf, Positionen), STEP-Import, Optimierung, Ergebnisse."""
import contextlib
import copy
import datetime
import functools
import hashlib
import json
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QAbstractTableModel, QSize, QEvent, QEventLoop, QItemSelectionModel, QModelIndex, QPointF, QProcess, QRect, QRectF, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QFont, QFontMetrics, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame,
    QFormLayout, QInputDialog, QMenu, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QProgressDialog, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStyle, QTableView,
    QStyleOptionViewItem, QTabWidget, QTextBrowser, QToolButton, QToolTip,
    QVBoxLayout, QWidget, QWidgetAction)

from . import design
from . import zusatz_offen
from . import angebot_papierkorb
from . import ek_anzeige
from . import abmessung, anbau, profil_neu, blech, drehfraes_preis, dreid, fracht_angebot, ausgabe, naht, rechnen, schneidweg, step, tastatur, \
    teilen, virtuell, vorschau, zukauf, zukauf_ek, baugruppe, bg_mengen, blech_preis, hintergrund
from .angebot_ausgabe import AusgabeMixin
from .akte_ausgabe import AkteMixin
from .klartext import fehler_text
from .vorschlaege_mixin import VorschlaegeMixin
from .familie_mixin import FamilieMixin
from .anfrage_ohne_step_dialog import OhneStepMixin
from .nachkalk_seite import NachkalkulationSeite
from .staffel_seite import StaffelSeite
from . import masstext, plausibel, satz_flaeche, satz_menge, zusatz_dialog, zusatz_erkennung
from .schneidweg_dialog import SchneidwegDialog, gewinde_liste
from .naht_dialog import NahtDialog
from .baugruppe_dialog import BaugruppeDialog
from .zukauf_dialog import ZukaufDialog, datum_text
from .zukauf_schnell import SchnellDialog, artikel_werte
from .zeiten_seite import ZeitenSeite
from .datenbank import VORGAENGE, AenderungsKonflikt
from . import konflikt_dialog, verbindung_waechter
from .angebot import BAUGRUPPE, EIGENMATERIAL, POSITIONEN, STEP_FELDER, ZUKAUFTEIL, aktiv as position_aktiv, ist_baugruppe, \
    ist_muster, ist_zukaufteil, kein_laserteil
from .angebot_oben import (KALK_NAMEN, KALK_OFFEN_EINSTELLUNG, KopfBereich, LinksStreifen, UebersichtBereich,
                          UebersichtRahmen, UebersichtStreifen, _kundennr)
from .sichtbarkeit import sichtbar, spalte_sichtbar
from .angebot_spalten import AUSW_SPALTEN, FEHLER_SPALTEN, KALK_SPALTEN, KOMPAKT_SPALTEN, STANGEN_SPALTEN, TEIL_SPALTEN, \
    kompakt_zeilen
from .leiste import UmbruchLeiste
from .einstellungen_nav import NurSichtbareSeite
from . import alternativen, angebot_check, angebotsordner, nummern as angebotsnummern, optimierung as opt, reihenfolge, schritte, step_ablage, \
    step_einstellungen, stil, tabellen_eingabe, teile_editor, vorkalk
from .schritte import Schrittanzeige
from .stangen_ansicht import UEBERSICHT as STANGEN_UEBERSICHT, StangenSeite
from .teile_baum import TeileBaum
from .geometrie import wenden_erlaubt
from . import funktionen, geometrie, muster_haken, stangen_abwicklung, tempo, vollmaterial
from .step_ablage import AblageFeld
from .fenster import FARBE_BERECHNET, FARBE_EINGABE, FARBE_STATUS, Auswahl, Sortierung
from . import spaltenbreite
from .spaltenbreite import AutoGroesse
from . import position_kopie, positionsmenue, satzgruppen, umwandeln, unterzeilen
from . import diagnose
from .unterzeilen import Unterzeilen, UnterzeilenDelegat, UnterzeilenMixin
from .verlauf import Verlauf
from .stammdaten import ZEITRAUM, ZEITRAUM_ALLE, wert_aus_text, wert_als_text, zahl_als_text, zahl_aus_text
from .erp import t as erp_t
from . import bausteine

FEIN = 0.05          # Zeitwächter: Abschnitte im Angebot schon ab 50 ms ins Protokoll (Performance-Update 10.11.2026)


def preis_aenderung(vorher, nachher):
    """Kurztext zur Preisänderung, z. B. 'Verkaufspreis netto 1.234,00 € → 1.290,50 €.'"""
    if vorher is None or nachher is None:
        return ""
    if abs(vorher - nachher) < 0.005:
        return f"Verkaufspreis netto unverändert {zahl_als_text(vorher, 2)} €."
    return f"Verkaufspreis netto {zahl_als_text(vorher, 2)} € → {zahl_als_text(nachher, 2)} €."


def _z(w, stellen=2):
    return zahl_als_text(w, stellen) if isinstance(w, (int, float)) and not isinstance(w, bool) else ("" if w is None else str(w))


def _farbe_status(text):
    return FARBE_STATUS.get(str(text).split(":")[0])


def _tabelle(modell, sortieren=True, name=None):
    """Tabelle mit AutoGroesse. name: fester Name fürs Merken der Spaltenansicht je Arbeitsplatz (sonst
    Modellklasse + Titel der 1. Spalte, den sich mehrere Tabellen teilen können); Spaltenkennung aus modell.kennung."""
    v = QTableView()
    if sortieren and not isinstance(modell, Sortierung):
        proxy = Sortierung(v)
        proxy.setSourceModel(modell)
        modell = proxy
    v.setModel(modell)
    v.setSelectionBehavior(QAbstractItemView.SelectRows)
    v.setSortingEnabled(sortieren)
    v.sortByColumn(-1, Qt.AscendingOrder)   # zuerst in der gelieferten Reihenfolge (Pos. aufsteigend)
    kopf = v.horizontalHeader()
    kopf.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)   # wie alle Tabellen (Klar)
    kopf.setMinimumHeight(48)
    v.verticalHeader().setDefaultSectionSize(22)
    AutoGroesse(v)                  # Breite und Höhe passend zum Inhalt (spaltenbreite.py)
    if name:
        quelle = modell.sourceModel() if hasattr(modell, "sourceModel") else modell
        if hasattr(quelle, "kennung"):
            v.spalten_kennung = quelle.kennung
        v.benutzer_an_merken = True     # leere/gleiche Spalten blendet das Programm nur vorübergehend aus
        alt = spaltenbreite.tabellen_schluessel(v)
        v.setObjectName(name)
        spaltenbreite.schluessel_umziehen(alt, name, behalten=True)    # alter Schlüssel ggf. von mehreren genutzt
    return v


LISTE_ROLLEN = frozenset((Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.UserRole, Qt.ItemDataRole.TextAlignmentRole, Qt.ItemDataRole.BackgroundRole,
                          Qt.ItemDataRole.ForegroundRole, Qt.ItemDataRole.FontRole))



def kopf_zeichen(text):
    """Zeilenkopf ohne laufende Nummer (Patrick 04.11.2026: zweite Nummerierung neben „Pos.“ verwirrt): „▾ 12“ → „▾“,
    ohne Gruppe leer (der Zeilenkopf bleibt als Griff zum Verschieben)."""
    t = str(text or "").split(" ")[0]
    return t if t in ("▾", "▸", "│", "└") else ""


def _lst_messbar(pfad):
    """True, wenn die LST genau ein Programm mit einem Teil und einem lesbaren, zum Maschinenweg passenden
    Schneidweg enthält (dann wird sie wie eine STEP gemessen, step_lst)."""
    from . import trumpf_programm
    try:
        teile = trumpf_programm.lst_lesen(pfad)
    except (trumpf_programm.TrumpfFehler, OSError, ValueError):
        return False
    return len(teile) == 1 and teile[0].get("teile_im_programm") == 1 and bool(teile[0].get("schnittlaenge_material"))



# Funktionstest 29.11.2026: nach „Beauftragt“ öffneten Etiketten und Übernahme nacheinander ohne Hinweis
UEBERNAHME_HINWEIS = ("Das Angebot ist beauftragt, die gewählten Unterlagen sind erstellt. Letzter Schritt: Auftragsdaten "
                      "prüfen und den Auftrag anlegen. „Abbrechen“ legt keinen Auftrag an; das geht später über "
                      "Vorgang → In Auftrag übernehmen.")

class Liste(QAbstractTableModel):
    """Nur-Lese-Tabelle aus dicts. spalten: [(Titel, Schlüssel oder Funktion(zeile), Nachkommastellen, Breite)]."""

    def __init__(self, spalten, zeilen=(), max_stellen=None):
        super().__init__()
        self.spalten, self.zeilen = spalten, list(zeilen)
        self.max_stellen = max_stellen      # Anzeige höchstens so viele Nachkommastellen, Tooltip genau

    def setzen(self, zeilen):
        self.beginResetModel()
        self.zeilen = list(zeilen)
        self.endResetModel()

    def kennung(self, c):
        """Feste Kennung der Spalte c fürs Merken der Spaltenansicht (C-2026-011): Schlüssel, bei berechneten Spalten
        die Kennung der Funktion (angebot_spalten._k); sonst None (dann gilt der Titel). Doppelte Schlüssel: #2, #3."""
        if not 0 <= c < len(self.spalten):
            return None
        q = self.spalten[c][1]
        k = q if isinstance(q, str) else getattr(q, "kennung", None)
        if not k:
            return None
        n = sum(1 for sp in self.spalten[:c] if (sp[1] if isinstance(sp[1], str) else getattr(sp[1], "kennung", None)) == k)
        return f"{k}#{n + 1}" if n else k

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.zeilen)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.spalten)

    kopf_text = {}          # Zeilenkopf gruppierter Zeilen (Kalkulation wie Positionsliste: ▾ ▸ │ └)
    ohne_nummer = False     # Zeilenkopf nur mit Klammer, ohne laufende Nummer (Kalkulation, 04.11.2026)

    def headerData(self, abschnitt, richtung, rolle=Qt.ItemDataRole.DisplayRole):
        if rolle == Qt.ItemDataRole.DisplayRole:
            if richtung == Qt.Horizontal:
                return self.spalten[abschnitt][0]
            if self.ohne_nummer:
                return kopf_zeichen(self.kopf_text.get(abschnitt))
            return self.kopf_text.get(abschnitt) or str(abschnitt + 1)
        return None

    def wert(self, r, c):
        schl = self.spalten[c][1]
        z = self.zeilen[r]
        return schl(z) if callable(schl) else z.get(schl)

    def text(self, r, c, w=None, anzeige=True):
        """Angezeigter Text der Zelle (wie data mit DisplayRole, ohne QModelIndex; anzeige=False = Tooltip)."""
        w = self.wert(r, c) if w is None else w
        stellen = self.spalten[c][2]
        if isinstance(w, datetime.datetime):
            return w.strftime("%d.%m.%Y %H:%M")
        if stellen is not None and self.max_stellen is not None and anzeige:
            stellen = min(stellen, self.max_stellen)
        return _z(w, stellen) if stellen is not None else ("" if w is None else str(w))

    def data(self, index, rolle=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or rolle not in LISTE_ROLLEN:     # andere Rollen fragt Qt oft ab, Antwort immer None
            return None
        w = self.wert(index.row(), index.column())
        if rolle in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            return self.text(index.row(), index.column(), w, rolle == Qt.ItemDataRole.DisplayRole)
        if rolle == Qt.ItemDataRole.UserRole:
            return w
        if rolle == Qt.ItemDataRole.TextAlignmentRole and isinstance(w, (int, float)) and not isinstance(w, bool):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if rolle == Qt.ItemDataRole.BackgroundRole and isinstance(w, str):
            f = _farbe_status(w) or ({"ÜBERBELEGT": FARBE_STATUS["FEHLER"]}.get(w))
            if f is not None:
                return QBrush(f)
        # Zeilen eines Satzes getönt, Satzname fett in der Farbe des Satzes (satzgruppen.zeilen_markieren)
        z = self.zeilen[index.row()] if index.row() < len(self.zeilen) else None
        ton = z.get("satz_ton") if isinstance(z, dict) else None
        if ton is None:
            return None
        if rolle == Qt.ItemDataRole.BackgroundRole:
            return QBrush(satzgruppen.mischen(stil.farbe(design.WEISS), stil.farbe(satzgruppen.FLAECHEN[ton])))
        if self.spalten[index.column()][1] == "satz":
            if rolle == Qt.ItemDataRole.ForegroundRole:
                return QBrush(stil.farbe(satzgruppen.TEXTE[ton]))
            if rolle == Qt.ItemDataRole.FontRole:
                f = QFont()
                f.setBold(True)
                return f
        return None


def leere_ausblenden(ansicht, liste, immer=()):
    """Spalten ohne Wert in allen Zeilen (0, leer) ausblenden wie in der Positionsliste (sichtbarkeit.py); Spalten
    mit Schlüssel in immer bleiben. Ergebnis: Anzahl ausgeblendeter Spalten."""
    n = 0
    for c, sp in enumerate(liste.spalten):
        zeigen = (not liste.zeilen or sp[1] in immer
                  or spalte_sichtbar([liste.wert(r, c) for r in range(len(liste.zeilen))]))
        ansicht.setColumnHidden(c, not zeigen)
        n += not zeigen
    return n


def gleiche_ausblenden(ansicht, liste, schluessel):
    """Spalten (Schlüssel aus schluessel), die in allen Zeilen denselben Wert haben, ausblenden; Ergebnis: Text
    'Titel Wert' je ausgeblendeter Spalte für eine Zeile über der Tabelle (Gleiches steht nur einmal da)."""
    teile = []
    for c, sp in enumerate(liste.spalten):
        if sp[1] not in schluessel:
            continue
        werte = {liste.text(r, c) for r in range(len(liste.zeilen))}       # ohne QModelIndex (Plan A2)
        gleich = len(liste.zeilen) > 1 and len(werte) == 1
        ansicht.setColumnHidden(c, gleich)
        if gleich:
            titel, einheit = sp[0], ""
            if "[" in titel:
                titel, einheit = titel.split("[", 1)
                einheit = " " + einheit.rstrip("]")
            teile.append(f"{titel.strip()} <b>{werte.pop()}{einheit}</b>")
    return teile


def _breiten(ansicht, spalten):
    for i, s in enumerate(spalten):
        ansicht.setColumnWidth(i, s[3] if len(s) > 3 else 90)


# ------------------------------------------------------------------ Übersicht der Angebote
# Stand eines Angebots in der Liste: Text und Farbe (wie die Etiketten in der Übersicht des Angebots)
STATUS_FARBE = {"Nachkalkuliert": design.BLAU_FLAECHE, "Optimiert": design.GRUEN_FLAECHE, "Veraltet": design.ROT_FLAECHE,
                "Nicht optimiert": design.GELB_FLAECHE}
VORGANG_FARBE = {"Verschickt": design.BLAU_FLAECHE, "Beauftragt": design.GRUEN_FLAECHE, "Abgelehnt": design.NEUTRAL_FLAECHE, "Abgelaufen": design.ROT_FLAECHE,
                 "Ersetzt": design.NEUTRAL_FLAECHE}
# Filter der Angebotsliste: Titel -> Prüfung je Zeile (Vorgang, abgelaufen)
# Filter der Angebotsliste: (Vorgang, abgelaufen, Zeile der Liste) -> zeigen
VORGANG_FILTER = {"Alle Angebote": lambda v, ab, z: True,
                  "Offen (Entwurf, Verschickt)": lambda v, ab, z: v in ("Entwurf", "Verschickt"),
                  "Entwurf": lambda v, ab, z: v == "Entwurf", "Verschickt": lambda v, ab, z: v == "Verschickt",
                  "Verschickt und abgelaufen": lambda v, ab, z: v == "Verschickt" and ab,
                  # Plan A9: wie die Wiedervorlage der Startseite (nachfassen, Gültigkeit endet, Datum von Hand)
                  "Wiedervorlage fällig": lambda v, ab, z: bool(z.get("_wv")),
                  "Beauftragt": lambda v, ab, z: v == "Beauftragt",
                  # Plan Arbeitsabläufe W9: beauftragt, aber noch ohne Ist-Werte (eine Bemerkung allein zählt nicht)
                  "Nachkalkulation offen": lambda v, ab, z: v == "Beauftragt" and not z.get("ist_erfasst"),
                  "Abgelehnt": lambda v, ab, z: v == "Abgelehnt",
                  "Ersetzt (alte Fassungen)": lambda v, ab, z: v == "Ersetzt",
                  # C-2026-005 P6-F: Einzelangebote der Stufen (…-S1) ausblenden, sie stehen sonst unter ihrem Angebot
                  "Ohne Staffel-Einzelangebote": lambda v, ab, z: not z.get("staffel")}


# Statusfilter über der Angebotsliste (UI-Masterplan P5): Schlüssel = Eintrag in VORGANG_FILTER, Text des Chips
STATUS_CHIPS = (("Alle Angebote", "Alle"), ("Offen (Entwurf, Verschickt)", "Offen"), ("Entwurf", "Entwurf"),
                ("Verschickt", "Verschickt"), ("Wiedervorlage fällig", "Wiedervorlage"), ("Beauftragt", "Beauftragt"),
                ("Abgelehnt", "Abgelehnt"))


def unter_hauptangebot(zeilen):
    """Einzelangebote der Stufen (…-S1, Zeilen mit 'staffel') direkt unter ihr Hauptangebot stellen, wenn es in
    der Liste steht (C-2026-005 P6-F), nach Nummer; sonst bleiben sie, wo sie sind. Ohne Einzelangebote: unverändert."""
    if not any(z.get("staffel") for z in zeilen):
        return zeilen
    da = {z.get("nummer") for z in zeilen if not z.get("staffel")}
    unter = {}
    for z in zeilen:
        h = (z.get("staffel") or {}).get("haupt_nummer")
        if h in da:
            unter.setdefault(h, []).append(z)
    out = []
    for z in zeilen:
        if (z.get("staffel") or {}).get("haupt_nummer") in da:
            continue
        out.append(z)
        if not z.get("staffel"):
            out += sorted(unter.get(z.get("nummer"), ()), key=lambda e: str(e.get("nummer") or ""))
    return out


ERSETZT = "Ersetzt"      # alte Fassung (Plan Arbeitsabläufe W10, angebote.ersetzt_durch), kein eigener Vorgang


def vorgang(z):
    if z.get("ersetzt_durch"):
        return ERSETZT
    return z.get("vorgang") or VORGAENGE[0]


def gueltig_bis(z, tage):
    """Datum, bis zu dem das Angebot gilt (Angebotsdatum + Gültigkeit in Tagen), None ohne Datum."""
    try:
        return datetime.date.fromisoformat(z.get("datum") or "") + datetime.timedelta(days=int(tage or 0))
    except (ValueError, TypeError):
        return None


def abgelaufen(z, tage, heute=None):
    """Verschicktes Angebot, dessen Gültigkeit vorbei ist (Entwurf, Beauftragt, Abgelehnt laufen nicht ab)."""
    g = gueltig_bis(z, tage)
    return vorgang(z) == "Verschickt" and g is not None and g < (heute or datetime.date.today())


def offener_auftrag(z, heute=None):
    """Beauftragt und noch nicht versendet (wie Versand → Aktuell: nicht archiviert, auch nicht automatisch);
    bleibt in der Angebotsliste trotz Zeitraum sichtbar."""
    from . import palettenschein
    if vorgang(z) != "Beauftragt":
        return False
    d = palettenschein.lesen(z.get("_schein"))
    return not palettenschein.ist_versendet(d) and not palettenschein.archiviert(z, d, heute)


def angebot_status(z):
    """'Nachkalkuliert', 'Optimiert', 'Veraltet' oder 'Nicht optimiert'; ohne gemerkten Stand (Angebot seit dem
    Update nicht geöffnet) zählt, ob es ein Optimierungsergebnis gibt."""
    if z.get("nachkalkuliert"):
        return "Nachkalkuliert"
    if not z.get("optimiert_am") or z.get("stand") == "offen":
        return "Nicht optimiert"
    return "Veraltet" if z.get("stand") == "veraltet" else "Optimiert"


def gewinn_wirksam(summen, einst):
    """Gewinn [%], mit dem das Angebot gerechnet ist: gestaffelt der Satz der Stufe, sonst der feste Gewinn (Angebot
    bzw. Einstellungen); für die Spalte Gewinn der Angebotsliste (Patrick 08.11.2026)."""
    satz = summen.get("gewinn_satz") if summen and summen.get("gewinn_gestaffelt") else (einst or {}).get("gewinn")
    return round(100 * satz, 2) if isinstance(satz, (int, float)) and not isinstance(satz, bool) else None


def gewinn_liste(z):
    """Gewinn [%] einer Zeile der Angebotsliste: eigener (fester) Gewinn des Angebots, sonst der beim letzten Öffnen
    gemerkte wirksame Gewinn (gestaffelt bzw. aus den Einstellungen), sonst leer."""
    g = z.get("gewinn")
    return g if isinstance(g, (int, float)) else z.get("vk_gewinn")


CHANCE_SPALTE = "Chance [%]"
CHANCE_FARBE = {"grün": design.GRUEN_FLAECHE, "gelb": design.GELB_FLAECHE, "rot": design.ROT_FLAECHE}


class AngeboteListe(Liste):
    EIGENE_ROLLEN = frozenset((Qt.ItemDataRole.ForegroundRole, Qt.ItemDataRole.FontRole, Qt.ItemDataRole.BackgroundRole, Qt.ItemDataRole.ToolTipRole))
    # Spalte „Status“ ist der Stand der Kalkulation, nicht der Vorgang (Laptop-Test 29.11.2026: „Optimiert“ in der
    # Liste, „Verschickt“ im Kopf); angezeigt als „Kalkulation“, intern bleibt der Name (gespeicherte Spalten)
    KOPF_ANZEIGE = {"Status": ("Kalkulation", "Stand der Kalkulation: Optimiert, Veraltet, Nicht optimiert oder "
                                              "Nachkalkuliert. Verschickt/Beauftragt steht in der Spalte Vorgang.")}

    def headerData(self, abschnitt, richtung, rolle=Qt.ItemDataRole.DisplayRole):
        if richtung == Qt.Horizontal and 0 <= abschnitt < len(self.spalten) and \
                rolle in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            if self.spalten[abschnitt][1] == "ppease":      # Name des ERP-Systems aus den Einstellungen (erp.py)
                return erp_t("PPEASE-Nr.") if rolle == Qt.ItemDataRole.DisplayRole else erp_t(
                    "Angebotsnummer im ERP-System (PPEASE); rechte Maustaste auf das Angebot zum Eingeben")
            anz = self.KOPF_ANZEIGE.get(self.spalten[abschnitt][0])
            if anz:
                return anz[0] if rolle == Qt.ItemDataRole.DisplayRole else anz[1]
        return super().headerData(abschnitt, richtung, rolle)

    def data(self, index, rolle=Qt.ItemDataRole.DisplayRole):
        if rolle == Qt.ItemDataRole.DisplayRole and index.isValid() and self.zeilen[index.row()].get("staffel") \
                and self.spalten[index.column()][1] == "nummer":     # Einzelangebot einer Stufe: eingerückt (P6-F)
            return "  ↳ " + str(self.zeilen[index.row()].get("nummer") or "")
        if rolle not in self.EIGENE_ROLLEN:        # schneller Weg für die übrigen Rollen (Liste.data)
            return super().data(index, rolle)
        if rolle == Qt.ItemDataRole.ToolTipRole and index.isValid() and self.zeilen[index.row()].get("staffel") \
                and self.spalten[index.column()][1] == "nummer":
            st = self.zeilen[index.row()]["staffel"]
            return f"Einzelangebot der Staffel {st.get('kennung') or ''} zu Angebot {st['haupt_nummer']}"
        if rolle == Qt.ItemDataRole.ForegroundRole and index.isValid() and self.zeilen[index.row()].get("fremd"):
            return QBrush(stil.farbe(FREMD_FARBE))          # Angebote anderer Mitarbeiter: grau, nur zum Ansehen
        if rolle == Qt.ItemDataRole.FontRole and index.isValid() and self.zeilen[index.row()].get("fremd"):
            f = QFont()
            f.setItalic(True)
            return f
        if rolle == Qt.ItemDataRole.ForegroundRole and index.isValid():
            # Entwurf 4 (UI-M2): Verkaufspreis dezent grün, Gewinn grün wenn positiv, rot wenn negativ
            spalte = self.spalten[index.column()]
            if spalte[1] == "vk_netto" and self.zeilen[index.row()].get("vk_netto"):
                return QBrush(stil.farbe(design.VK_TEXT))
            if spalte[0] == "Gewinn [%]":
                g = self.wert(index.row(), index.column())
                if isinstance(g, (int, float)) and g:
                    return QBrush(stil.farbe(design.PLUS_TEXT if g > 0 else design.MINUS_TEXT))
        if rolle == Qt.ItemDataRole.BackgroundRole and index.isValid() and self.spalten[index.column()][0] in ("Status", "Vorgang"):
            w = self.wert(index.row(), index.column())
            farbe = STATUS_FARBE.get(w) or VORGANG_FARBE.get(str(w).split(" ")[0])
            return QBrush(stil.farbe(farbe)) if farbe else None
        if index.isValid() and self.spalten[index.column()][0] == CHANCE_SPALTE and \
                rolle in (Qt.ItemDataRole.BackgroundRole, Qt.ItemDataRole.ToolTipRole):
            c = self.zeilen[index.row()].get("_chance")
            if not c:
                return None
            if rolle == Qt.ItemDataRole.ToolTipRole:
                return c[1]
            from .lernen import chance_ampel
            return QBrush(stil.farbe(CHANCE_FARBE[chance_ampel(c[0])]))
        if rolle == Qt.ItemDataRole.ToolTipRole and index.isValid() and self.spalten[index.column()][0] == "Vorgang":
            from .absage import letzte
            a = letzte(self.zeilen[index.row()]) if str(self.wert(index.row(), index.column())).startswith(
                "Abgelehnt") else None
            if a:
                return f"Absagegrund: {a.get('grund')}" + (f" – {a['bemerkung']}" if a.get("bemerkung") else "")
        if rolle == Qt.ItemDataRole.ToolTipRole and index.isValid() and self.spalten[index.column()][1] == "ppease":
            return (erp_t("Angebotsnummer in PPEASE. Eingeben oder ändern: rechte Maustaste auf das Angebot → "
                    "„PPEASE-Nummer eingeben …“"))
        if rolle == Qt.ItemDataRole.ToolTipRole and index.isValid() and self.spalten[index.column()][0] == "Gewinn [%]":
            z = self.zeilen[index.row()]
            if isinstance(z.get("gewinn"), (int, float)):
                return "Fester Gewinn dieses Angebots (Kalkulation dieses Angebots)"
            am = z.get("vk_am")
            return ("Gewinn ohne eigenen Wert im Angebot: gestaffelt nach Auftragswert bzw. aus den Einstellungen"
                    + (f", Stand vom {_zeit(am)}" if am else "") if z.get("vk_gewinn") is not None else
                    "Wird beim Öffnen des Angebots gerechnet")
        if rolle == Qt.ItemDataRole.ToolTipRole and index.isValid() and self.spalten[index.column()][1] == "vk_netto":
            am = self.zeilen[index.row()].get("vk_am")
            return (f"Stand vom {_zeit(am)} (zuletzt beim Öffnen des Angebots gerechnet)" if am else
                    "Wird beim Öffnen des Angebots gerechnet")
        return super().data(index, rolle)


FREMD_FARBE = design.TEXT_GRAU


def _offen_text(z):
    """„ ● geöffnet“ (Kollege hat sein Angebot offen) bzw. im Serverbetrieb „ ● XY“, wenn ein anderer als der
    Bearbeiter es gerade bearbeitet."""
    if not z.get("_offen"):
        return ""
    k = z.get("_offen_server")
    return f" ● {k} bearbeitet" if k and k != bearbeiter(z) else " ● geöffnet"


def bearbeiter(z):
    """Kürzel des Bearbeiters; Angebote eines Kollegen ohne Kürzel (vor 0.8.30 angelegt): das Kürzel seiner Datei."""
    return z.get("bearbeiter") or z.get("fremd") or ""
MEINE, ALLE = "Meine Angebote", "Alle Mitarbeiter"
SUCHE_PAUSE_MS = 250


FASSUNG = object()        # Ergebnis des Kopieren-Dialogs: neue Fassung statt Kopie


def step_neu_pfade(ereignis):
    """Gezogene Dateien/Ordner, wenn STEP-Dateien oder Ordner darunter sind (Angebotsliste, Startseite), sonst [].
    Ordner werden hier nicht durchsucht (das stockt beim Ziehen), sondern erst nach dem Ablegen."""
    urls = ereignis.mimeData().urls() if ereignis.mimeData().hasUrls() else []
    pfade = [u.toLocalFile() for u in urls if u.isLocalFile()]
    mail = any(Path(p).suffix.lower() in (".msg", ".eml", ".zip") for p in pfade)  # E-Mail/ZIP mit STEP (28.10.2026)
    return pfade if step.step_kandidaten(pfade) or mail else []


MESSUNG_RUHE_S = 1800      # Systemaudit SYS-020: meldet die Messung so lange nichts, wird sie beendet (Zeitlimit)


def messung_ruhe_s(befehl):
    """Wie lange die Messung höchstens nichts melden darf: MESSUNG_RUHE_S, mindestens das Dreifache des Zeitlimits je
    Körper (--zeitlimit), damit ein langer, aber beaufsichtigter Körper nie vorher abgebrochen wird."""
    try:
        je_koerper = float(befehl[befehl.index("--zeitlimit") + 1]) if "--zeitlimit" in befehl else 0.0
    except (ValueError, IndexError):
        je_koerper = 0.0
    return max(MESSUNG_RUHE_S, 3 * je_koerper)


def step_messung_protokollieren(dauer, anzahl, stand, befehl, abgebrochen=False):
    """STEP-Messung (Unterprozess, blockiert die Oberfläche nicht und fehlte darum im tempo.log) als Zeile
    „Messung STEP-Messung N s | …“ ins Tempo-Protokoll (Plan 10.11.2026): Dateien, MB, Körper, Prozesse, Lesen,
    Abschluss (Auswertungen über die Baugruppe), langsamste Körper. Ergebnis: Text oder None."""
    from . import tempo
    try:
        mb = 0.0
        if "--liste" in befehl:
            liste = Path(befehl[befehl.index("--liste") + 1])
            for z in liste.read_text(encoding="utf-8").splitlines():
                try:
                    mb += Path(z).stat().st_size / 1e6 if Path(z).is_file() else 0
                except OSError:
                    pass
        teile = [f"{anzahl} Datei{'en' if anzahl != 1 else ''}", f"{mb:.1f} MB"]
        if stand.get("aus_speicher"):
            teile.append(f"{stand['aus_speicher']} aus dem Zwischenspeicher")
        z = stand.get("zeiten") or {}
        if z:
            teile.append(f"{z.get('koerper_n', 0)} Körper verteilt ({z.get('koerper_s', 0):g} s), "
                         f"{z.get('prozesse', 0)} Prozesse")
            lesen = sum(d.get("lesen", 0) + d.get("ganz", 0) for d in (z.get("dateien") or {}).values())
            abschluss = sum(d.get("abschluss", 0) for d in (z.get("dateien") or {}).values())
            teile.append(f"Lesen/ganze Dateien {lesen:.1f} s, Abschluss {abschluss:.1f} s")
            sch = [d.get("schritte") or {} for d in (z.get("dateien") or {}).values()]
            if any(sch):    # Schritte beim Lesen (Master-Auftrag 21.11.2026)
                def summe(k):
                    return sum(x.get(k, 0) for x in sch)
                teile.append(f"davon STEP lesen {summe('lesen_s'):.1f} s, umwandeln/heilen {summe('uebertragen_s'):.1f} s, "
                             f"nähen {summe('naehen_s'):.1f} s, Struktur {summe('struktur_s'):.1f} s, "
                             f"Kopien suchen {summe('kopien_s'):.1f} s; Kopien: {summe('verschoben')} verschoben, "
                             f"{summe('gedreht')} gedreht")
                ak = [x["abwicklungskern"] for x in sch if x.get("abwicklungskern")]
                if ak:          # Abwicklungskern (24.11.2026): Methode je Profilmessung (step_abwicklungskern)
                    teile.append(f"Abwicklungskern ({ak[0].get('modus', '')}): "
                                 f"{sum(x.get('neu', 0) for x in ak)} neu, "
                                 f"{sum(x.get('rueckfall', 0) for x in ak)} bisherige Rechnung, "
                                 f"{sum(x.get('ungleich', 0) for x in ak)} ungleich, "
                                 f"{sum(x.get('stichproben', 0) for x in ak)} Stichproben (Dauer-Vergleich)")
                if any("messen_s" in x for x in sch):     # ganz in einem Prozess gemessene Dateien
                    teile.append(f"Körper messen {summe('messen_s'):.1f} s ({summe('gemessen')} Körper), "
                                 f"Baugruppe auswerten {summe('abschluss_s'):.1f} s")
            if z.get("langsamste"):
                teile.append("langsamste: " + "; ".join(f"{n} K{k} {s:g} s" for n, k, s in z["langsamste"][:3]))
        if stand.get("erstes_bild_s") is not None:     # sofortige 3D-Vorschau (01.12.2026): Zeit bis zum ersten Modell
            teile.append(f"3D-Vorschau nach {stand['erstes_bild_s']:.1f} s")
        if abgebrochen:
            teile.append("abgebrochen")
        from . import leistung      # Median/Perzentile je STEP-Schritt (Master-Auftrag 24.11.2026, Punkt 12)
        leistung.step_zeiten(z, dauer, anzahl, round(mb, 1))
        return tempo.messung("STEP-Messung", dauer, ", ".join(teile))
    except Exception:       # noqa: BLE001 – Protokoll ist Zusatz
        return None


def step_drop(fenster, ereignis, ziel, aufruf):
    """Abgelegte STEP-Dateien: Drop sofort annehmen und den Import erst danach starten. Windows hält den Explorer
    fest, bis dropEvent zurückkehrt – liefe der Import (Messung, Prüfdialog) darin, hinge der Explorer so lange.
    Während ein Import läuft, wird ein weiterer Drop mit Hinweis abgelehnt. ziel: Widget, dessen Fenster nach vorne
    kommt; aufruf: startet den Import. Ergebnis: True = angenommen."""
    if fenster.step_drop_laeuft:
        ereignis.ignore()
        fenster.meldung("Es läuft schon ein STEP-Import. Bitte erst diesen abschließen.", fehler=True)
        return False
    ereignis.acceptProposedAction()
    fenster.step_drop_laeuft = True

    def starten():
        try:
            if not fenster.stumm:       # Explorer liegt meist vorne: Programm nach vorne holen (Prüfdialog)
                ziel.window().raise_()
                ziel.window().activateWindow()
            aufruf()
        finally:
            fenster.step_drop_laeuft = False
    QTimer.singleShot(0, starten)
    return True


class AngeboteSeite(QWidget):
    oeffnen = Signal(int)
    KUERZEL = {"neu": "neu", "loeschen": ("loeschen", "ansicht")}     # Tastenkürzel, siehe tastatur.py

    SPALTEN = [("Angebotsnummer", "nummer", None, 150),
               ("Bearbeiter", lambda z: bearbeiter(z) + _offen_text(z), None, 70),
               ("Kunde", "kunde", None, 200), ("Kundennr.", "kundennr", None, 90),
               ("Anfrage-Nr.", "kundenreferenz", None, 110),       # Anfrage des Kunden (Patrick 08.11.2026)
               ("ERP-Nr.", "ppease", None, 100),     # Angebotsnummer im ERP (Anzeige erp.name), Rechtsklick (Patrick 30.11.2026)
               ("Datum", lambda z: _datum(z.get("datum")), None, 85),
               ("Vorgang", lambda z: (f"Ersetzt durch {z['ersetzt_durch']}" if z.get("ersetzt_durch") else
                                      vorgang(z) + (" (abgelaufen)" if z.get("_abgelaufen") else "")), None, 140),
               ("Gültig bis", lambda z: _datum(z["_gueltig"].isoformat()) if z.get("_gueltig") else "", None, 85),
               ("Auftragsnr.", "auftragsnr", None, 100),
               ("ab Werk", lambda z: _datum(z.get("liefertermin")), None, 85),     # Liefertermin ab Werk (frachtzeit)
               ("frei Haus", lambda z: _datum(z.get("liefertermin_frei_haus")), None, 85),   # Ankunft (frachtzeit)
               ("Status", lambda z: angebot_status(z), None, 120),
               ("Verkaufspreis netto [€]", "vk_netto", 2, 110),
               ("Gewinn [%]", gewinn_liste, 1, 70),               # was aufgeschlagen ist (Patrick 08.11.2026)
               # geschätzte Auftragschance verschickter Angebote als Ampel (Plan Neuerungen B3, lernen.chancen_db)
               (CHANCE_SPALTE, lambda z: round(100 * z["_chance"][0]) if z.get("_chance") else None, 0, 70),
               ("Maschine", "maschine", None, 70),
               ("Positionen", "positionen", 0, 70), ("Teile", "teile", 0, 70),
               ("Optimiert am", lambda z: _zeit(z.get("optimiert_am")), None, 120),
               ("Geändert am", lambda z: _zeit(z.get("geaendert")), None, 120),
               ("Nachkalkuliert", lambda z: "ja" if z.get("nachkalkuliert") else "", None, 85)]

    def __init__(self, fenster):
        super().__init__()
        self.f, self.db = fenster, fenster.db
        self.modell = AngeboteListe(self.SPALTEN)
        self.filter = Sortierung()
        self.filter.setSourceModel(self.modell)
        self.ansicht = _tabelle(self.filter)
        self.ansicht.setEditTriggers(QAbstractItemView.NoEditTriggers)
        _breiten(self.ansicht, self.SPALTEN)
        self.ansicht.doubleClicked.connect(lambda i: self.oeffnen.emit(self._id(i)))
        # Angebotsvergleich (Plan 30.10.2026, 7a): zwei markierte Angebote über die rechte Maustaste vergleichen
        self.ansicht.setContextMenuPolicy(Qt.CustomContextMenu)
        self.ansicht.customContextMenuRequested.connect(lambda p: self.kontextmenue(p))
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen: Angebot, Kunde, Artikel …")
        self.suche.setMinimumWidth(230)      # Platzhalter ganz lesbar; schmal rückt die Suche in eine 2. Zeile
        self.suche.setToolTip(erp_t("Suchen nach Angebotsnummer, Kunde, Anfrage-Nr., PPEASE-Nr., Artikel oder Auftragsnummer"))
        self.suche.setClearButtonEnabled(True)
        # Suche erst nach einer kurzen Tipp-Pause (Performance-Audit F1): nicht bei jeder Taste die ganze Liste
        self._such_timer = QTimer(self)
        self._such_timer.setSingleShot(True)
        self._such_timer.setInterval(SUCHE_PAUSE_MS)
        self._such_timer.timeout.connect(self.neu_laden)
        self.suche.textChanged.connect(self._such_timer.start)
        tastatur.suche_esc(self.suche)
        self.vorgang_filter = QComboBox()
        self.vorgang_filter.addItems(list(VORGANG_FILTER))
        self.vorgang_filter.setToolTip("Angebote nach Vorgang zeigen; abgelaufen = verschickt und Gültigkeit vorbei")
        self.vorgang_filter.currentTextChanged.connect(self.neu_laden)
        # Statusfilter als Chips mit Zahl über der Liste (UI-Masterplan P5, Muster Vorgangsliste): die häufigen
        # Vorgänge mit einem Klick; die Auswahlliste rechts bleibt für die seltenen Filter
        from . import bausteine
        self.status_chips = bausteine.statusfilter(STATUS_CHIPS, lambda k: self.vorgang_filter.setCurrentText(k))
        self.status_chips.setToolTip("Angebote nach Vorgang zeigen; die Zahl zählt die Angebote im gewählten Zeitraum "
                                     "und für den gewählten Bearbeiter")
        # Zeitraum (Patrick 29.10.2026): ältere Angebote ausblenden, Vorgabe in den Einstellungen → Angebot
        self.zeitraum_filter = QComboBox()
        self.zeitraum_filter.addItems(list(ZEITRAUM))
        self.zeitraum_filter.setToolTip("Nur Angebote mit Datum oder Änderung in diesem Zeitraum zeigen. Fällige "
                                        "Wiedervorlagen, nicht versendete Aufträge und geöffnete Angebote bleiben "
                                        "immer sichtbar, die Suche findet alle.")
        self._zeitraum_vorgabe = None
        self.zeitraum_filter.currentTextChanged.connect(self.neu_laden)
        self.zeitraum_hinweis = QLabel()
        self.zeitraum_hinweis.setObjectName("kennzahltitel")
        self.zeitraum_hinweis.setTextFormat(Qt.RichText)
        self.zeitraum_hinweis.linkActivated.connect(lambda _: self.zeitraum_filter.setCurrentText(ZEITRAUM_ALLE))
        self.zeitraum_hinweis.hide()
        # Mehrere Arbeitsplätze (teilen.py): eigene Angebote, alle oder die eines Kollegen
        self.wer_filter = QComboBox()
        self.wer_filter.setToolTip("Eigene Angebote, alle oder die eines Kollegen zeigen. Angebote der Kollegen "
                                   "(grau) lassen sich ansehen und als Kopie übernehmen.")
        self.wer_filter.currentTextChanged.connect(self.neu_laden)
        self.abgleich_knopf = QPushButton("Abgleichen")
        self.abgleich_knopf.setToolTip("Eigene Angebote in den gemeinsamen Ordner legen und Angebote und Stammdaten "
                                       "der Kollegen holen (auch beim Start und Beenden)")
        self.abgleich_knopf.clicked.connect(lambda: self.f.abgleichen())
        self.vorgang_knopf = QPushButton("Vorgang")       # Pfeil zeichnet Qt (Menü), nicht doppelt im Text
        self.vorgang_knopf.setToolTip("Vorgang des gewählten Angebots setzen: Entwurf, Verschickt (setzt das "
                                      "Angebots-PDF selbst), Beauftragt (mit Auftragsnummer und Liefertermin), Abgelehnt; Nachfassen vermerken "
                                      "und Wiedervorlage")
        menue = QMenu(self.vorgang_knopf)
        for v in VORGAENGE:
            menue.addAction(v, lambda v=v: self.vorgang_setzen(v))
        # Auftragsworkflow (13.11.2026, Paket 1): beauftragte Angebote in einen Auftrag übernehmen
        self.auftrag_aktion = menue.addAction("In Auftrag übernehmen …", lambda: self.in_auftrag())
        self.auftrag_aktion.setToolTip("Markierte beauftragte Angebote mit Zusammenfassung in einen Auftrag übernehmen")
        menue.aboutToShow.connect(lambda: self.auftrag_aktion.setVisible(self.f.auftraege_an()))
        # Rahmenaufträge (20.11.2026): Rahmenauftrag mit Abrufen aus dem Angebot
        self.rahmen_aktion = menue.addAction("Rahmenauftrag aus Angebot …",
                                             lambda: self.f.rahmen_aus_angebot(self._gewaehlt()))
        self.rahmen_aktion.setToolTip("Rahmenauftrag mit Abrufplan, Losplanung und Preisstaffel aus diesem Angebot")
        menue.aboutToShow.connect(lambda: self.rahmen_aktion.setVisible(self.f.rahmen_an()))
        menue.addSeparator()            # Plan A9
        self.nachfassen_aktionen = (menue.addAction("Nachfassen vermerken …", lambda: self.nachfassen()),
                                    menue.addAction("Wiedervorlage …", lambda: self.wiedervorlage_setzen()))
        menue.aboutToShow.connect(lambda: [a.setVisible(funktionen.an(n)) for a, n in zip(
            self.nachfassen_aktionen, (funktionen.NACHFASSEN, funktionen.WIEDERVORLAGE))])
        # Zusammenarbeit (Patrick 28.10.2026): eigenes Angebot an einen Kollegen abgeben
        self.uebergeben_aktion = menue.addAction("An Kollegen übergeben …", lambda: self.uebergeben())
        self.notiz_aktion = menue.addAction("Notiz an Kollegen …", lambda: self.notiz())
        # Serverbetrieb (S4b): Angebot eines Kollegen – den Bearbeiter fragen, ob er es übergibt
        self.anfragen_aktion = menue.addAction("Übernahme anfragen …", lambda: self.uebernahme_anfragen())
        # Änderungsverlauf (Patrick 01.11.2026, Paket D): wer hat wann was geändert
        self.verlauf_aktion = menue.addAction("Verlauf (wer hat was geändert) …", lambda: self.verlauf_zeigen())
        # Lückenplan L04: gelöschte Angebote 30 Tage im Papierkorb
        self.papierkorb_aktion = menue.addAction("Papierkorb (gelöschte Angebote) …", lambda: self.papierkorb_zeigen())
        trenner = menue.addSeparator()  # Plan Palettenbegleitschein (ausgeblendet, wenn Versand aus)
        ps = menue.addAction("Palettenbegleitschein …", lambda: self._gewaehlt() and self.f.palettenschein(self._gewaehlt()))
        self.palettenschein_aktionen = (trenner, ps)
        menue.aboutToShow.connect(lambda: [a.setVisible(self.f.versand_an()) for a in self.palettenschein_aktionen])
        menue.aboutToShow.connect(lambda: [a.setVisible(teilen.zusammenarbeit(self.db))
                                           for a in (self.uebergeben_aktion, self.notiz_aktion, self.verlauf_aktion)])
        menue.aboutToShow.connect(lambda: self.anfragen_aktion.setVisible(teilen.server(self.db)))
        self.vorgang_knopf.setMenu(menue)
        for taste in (Qt.Key_Return, Qt.Key_Enter):         # Eingabe öffnet das markierte Angebot
            k = QShortcut(QKeySequence(taste), self.ansicht, self.oeffnen_gewaehlt)
            k.setContext(Qt.WidgetShortcut)
        # Knöpfe links, Filter und Suche rechts; reicht die Breite nicht (Seitenleiste, 1280 px), rücken Filter und
        # Suche in eine zweite Zeile (0.9.301)
        from .leiste import UmbruchLeiste
        self.leiste = UmbruchLeiste()
        leiste = self.leiste.links_layout
        for text, ziel in (("Neues Angebot", self.neu), ("Öffnen", self.oeffnen_gewaehlt), ("Kopieren", self.kopieren),
                           ("Löschen", self.loeschen), ("Ordner öffnen", self.ordner_oeffnen)):
            b = QPushButton(text)
            if text == "Neues Angebot":
                b.setObjectName("primaer")
            if text == "Neues Angebot":
                b.setToolTip("Neues Angebot anlegen. Aus STEP-Dateien: Dateien oder einen Ordner auf die Liste "
                             "ziehen oder Datei → Neues Angebot aus STEP …")
            if text == "Löschen":
                b.setToolTip("Markiertes Angebot mit allen Positionen in den Papierkorb legen (30 Tage, Vorgang → "
                             "Papierkorb …). Mit Löschschutz (Einstellungen → Angebot) lassen sich einmal optimierte "
                             "Angebote nur mit Admin-Rechten löschen.")
            if text == "Ordner öffnen":
                b.setToolTip("Ordner des markierten Angebots in der Ablage öffnen (PDFs, CSV, Materialanfrage, "
                             "STEP); ohne Markierung die ganze Ablage")
            b.clicked.connect(lambda _=False, ziel=ziel: ziel())
            leiste.addWidget(b)
        leiste.addWidget(self.vorgang_knopf)
        leiste.addWidget(self.abgleich_knopf)
        leiste = self.leiste.rechts_layout
        leiste.addWidget(self.wer_filter)
        # schmale Fenster (1024 px): die Auswahlen dürfen schmaler werden als ihr längster Eintrag, damit der
        # Zeitraum die Mindestbreite des Hauptfensters nicht erhöht
        self.vorgang_filter.setMinimumWidth(120)
        self.zeitraum_filter.setMinimumWidth(70)
        leiste.addWidget(self.vorgang_filter)
        leiste.addWidget(self.zeitraum_filter)
        leiste.addWidget(self.suche, 1)
        lay = QVBoxLayout(self)
        lay.addWidget(self.leiste)
        lay.addWidget(self.status_chips)
        # Detailbereich rechts (UI-Masterplan P5): das gewählte Angebot auf einen Blick, ab 1.500 px Breite; schmaler
        # zeigt die Tabelle allein (sie hat alle Spalten)
        bausteine.moderne_tabelle(self.ansicht)
        self.detail = bausteine.DetailPanel("Ein Angebot wählen: hier stehen Vorgang, Preis, Termine und die "
                                            "nächsten Schritte.")
        self.detail.setMinimumWidth(300)
        self.detail.setMaximumWidth(440)
        self.liste_detail = bausteine.ListeMitDetail(self.ansicht, self.detail, breite_ab=0, anteil=(3, 1),
                                                     verbergen_unter=1500)
        lay.addWidget(self.liste_detail, 1)
        lay.addWidget(self.zeitraum_hinweis)
        self.ansicht.selectionModel().currentRowChanged.connect(lambda *_: self.detail_zeigen())
        self.modell.modelReset.connect(self.detail_zeigen)
        self.setAcceptDrops(True)
        self.neu_laden()

    def detail_zeigen(self):
        """Detailbereich für das gewählte Angebot füllen (nur Anzeige aus der Listenzeile, keine Rechnung)."""
        d = getattr(self, "detail", None)
        if d is None or d.isHidden():
            return
        i = self.ansicht.currentIndex()
        if not i.isValid():
            d.leeren()
            return
        r = self.filter.mapToSource(i).row()
        if not 0 <= r < len(self.modell.zeilen):
            d.leeren()
            return
        z = self.modell.zeilen[r]
        text = {sp[0]: self.modell.text(r, c) for c, sp in enumerate(self.SPALTEN)}
        from . import bausteine
        v = text.get("Vorgang", "")
        stufe = {"Entwurf": "neutral", "Verschickt": "info", "Beauftragt": "ok", "Abgelehnt": "fehler"}.get(
            v.split(" ")[0], "neutral")
        chips = [(v, stufe)] if v else []
        if text.get("Status"):
            chips.append((text["Status"], "warnung" if text["Status"] in ("Veraltet", "Nicht optimiert") else "neutral"))
        if z.get("_wv"):
            chips.append(("Wiedervorlage fällig", "warnung"))
        oeffnen = bausteine.knopf("Öffnen", haupt=True, klick=self.oeffnen_gewaehlt)
        d.kopf_setzen(f"{text.get('Angebotsnummer', '')} · {z.get('kunde') or ''}", chips, [oeffnen])
        d.inhalt_leeren()
        glieder = [(f"Anfrage {z['kundenreferenz']}", None)] if z.get("kundenreferenz") else []
        glieder.append((str(z.get("nummer") or ""), None))
        if z.get("auftragsnr"):
            glieder.append((f"Auftrag {z['auftragsnr']}", None))
        if len(glieder) > 1:
            d.abschnitt(bausteine.vorgangskette(glieder))
        preis = [(t, text.get(t, "")) for t in ("Gewinn [%]", "Positionen", "Teile", "Maschine") if text.get(t)]
        vk = text.get("Verkaufspreis netto [€]")
        d.abschnitt(bausteine.ergebniskarte("Preis", preis, ("Verkaufspreis netto", f"{vk} €") if vk else None))
        termine = [(t, text.get(t, "")) for t in ("Datum", "Gültig bis", "ab Werk", "frei Haus", "Geändert am",
                                                   "Optimiert am") if text.get(t)]
        if termine:
            d.abschnitt(bausteine.ergebniskarte("Termine", termine))
        kunde = [(t, text.get(t, "")) for t in ("Kundennr.", "Anfrage-Nr.", "Bearbeiter") if text.get(t)]
        if kunde:
            d.abschnitt(bausteine.ergebniskarte("Kunde und Vorgang", kunde))
        weiter = QHBoxLayout()
        for t, ziel in (("Kopieren", self.kopieren), ("Ordner öffnen", self.ordner_oeffnen)):
            weiter.addWidget(bausteine.knopf(t, klick=ziel))
        weiter.addStretch(1)
        zeile = QWidget()
        zeile.setLayout(weiter)
        d.abschnitt(zeile)

    def suchen(self, text):
        """Suchtext setzen und die Liste sofort filtern (ohne Tipp-Pause), z. B. Angebote eines Kunden zeigen."""
        self.suche.setText(text)
        self.neu_laden()

    def neu_laden(self, *_):
        self._such_timer.stop()
        tage = self.db.einstellung("gueltigkeit")
        passt = VORGANG_FILTER.get(self.vorgang_filter.currentText(), VORGANG_FILTER["Alle Angebote"])
        such = self.suche.text().strip()
        seit = self._zeitraum_seit()
        offen = sorted(i for i in (getattr(self.f, "offen", None) or ()) if isinstance(i, int))
        with tempo.abschnitt("Angebotsliste: Angebote lesen", FEIN):     # P-01 (29.11.2026): Schritte messen
            alle = self.db.angebote(such, seit=seit, dazu=offen)
        wer = self._wer_fuellen(alle)
        from . import cockpit
        wv_an = funktionen.an(funktionen.WIEDERVORLAGE)
        with tempo.abschnitt("Angebotsliste: Wiedervorlagen", FEIN):
            faellig = {id(w.z): w for w in cockpit.wiedervorlagen(alle, tage,
                                                                 nachfassen=self.db.einstellung("nachfassen_tage"))
                       } if wv_an else {}
        if not such:                # Zähler „Wiedervorlage fällig“ in der Seitenleiste (UI Next Level Phase 2)
            from .navigation import zahl_melden
            spaet = sum(1 for w in faellig.values() if w[2] < 0)
            zahl_melden(self.f, "Angebote", len(faellig), hervor=bool(spaet),
                        tipp=f"{len(faellig)} Angebote zur Wiedervorlage fällig" + (f", {spaet} überfällig" if spaet else ""))
        i = self.vorgang_filter.findText("Wiedervorlage fällig")    # Filter nur mit eingeschalteter Wiedervorlage
        self.vorgang_filter.view().setRowHidden(i, not wv_an)
        if not wv_an and i == self.vorgang_filter.currentIndex():
            self.vorgang_filter.setCurrentIndex(0)
        from . import lernen
        try:                        # B3: Chance je verschicktem Angebot (aus allen Angeboten, nicht nur den gezeigten)
            with tempo.abschnitt("Angebotsliste: Auftragschance", FEIN):
                chancen = lernen.chancen_db(self.db, zeilen=None if such or seit else alle)
        except Exception:           # nur Anzeige: nie die Liste blockieren
            chancen = {}
        for z in alle:
            z["_wv"] = faellig.get(id(z))
            z["_chance"] = chancen.get(z["id"])
        if seit and not such:
            heute = datetime.date.today()
            alle = [z for z in alle if z.get("_im_zeitraum") or z["_wv"] or z["id"] in offen
                    or offener_auftrag(z, heute)]
        self._zeitraum_hinweis_setzen(self.db.angebote_anzahl() - len(alle) if seit and not such else 0)
        zeilen = []
        geteilt = teilen.aktiv(self.db)
        # Serverbetrieb (S4b): „Meine Angebote“ = ich bin Bearbeiter (alte ohne Bearbeiter zählen mit)
        ich_server = teilen.kuerzel(self.db) if teilen.server(self.db) else ""
        in_arbeit = {}
        if teilen.server(self.db):     # Serverbetrieb (S2): Angebote, die Kollegen gerade bearbeiten
            from . import server_mehrplatz
            try:
                with tempo.abschnitt("Angebotsliste: Reservierungen am Server", FEIN):
                    in_arbeit = server_mehrplatz.angebote_in_bearbeitung(self.db)
            except Exception:       # noqa: BLE001 - nur Anzeige
                in_arbeit = {}
        zaehler = dict.fromkeys((k for k, _ in STATUS_CHIPS), 0)
        for z in alle:
            z["_offen"] = teilen.offen_bei(self.db, z.get("nummer")) if geteilt and z.get("fremd") else None
            if z["id"] in in_arbeit:
                z["_offen"] = (in_arbeit[z["id"]]["kuerzel"], in_arbeit[z["id"]]["seit"])
                z["_offen_server"] = in_arbeit[z["id"]]["kuerzel"]
            z["_gueltig"], z["_abgelaufen"] = gueltig_bis(z, tage), abgelaufen(z, tage)
            if wer == MEINE and (z.get("fremd") or ich_server and bearbeiter(z) not in ("", ich_server)) \
                    or wer not in (MEINE, ALLE) and bearbeiter(z) != wer:
                continue
            v = vorgang(z)
            for k in zaehler:
                if VORGANG_FILTER[k](v, z["_abgelaufen"], z):
                    zaehler[k] += 1
            if not passt(v, z["_abgelaufen"], z):
                continue
            zeilen.append(z)
        for k, n in zaehler.items():
            self.status_chips.zahl(k, n)
        self.status_chips.zeigen("Wiedervorlage fällig", wv_an)
        self.status_chips.waehlen(self.vorgang_filter.currentText())
        zeilen = unter_hauptangebot(zeilen)
        with tempo.abschnitt("Angebotsliste: Tabelle füllen", FEIN):
            self.modell.setzen(zeilen)
            self._leere_spalten()
        merken = getattr(self.f, "anzeige_merken", None)    # Reiterwechsel ohne Änderung: nicht neu laden (19.11.)
        if merken is not None:
            merken(self)

    def _zeitraum_seit(self):
        """ISO-Datum, ab dem die Liste Angebote zeigt (Auswahl Zeitraum), None = alle. Folgt der Einstellung
        'angebote_zeitraum', sobald sie sich ändert."""
        vorgabe = self.db.einstellung("angebote_zeitraum")
        if vorgabe != self._zeitraum_vorgabe:
            self._zeitraum_vorgabe = vorgabe
            if vorgabe in ZEITRAUM:
                self.zeitraum_filter.blockSignals(True)
                self.zeitraum_filter.setCurrentText(vorgabe)
                self.zeitraum_filter.blockSignals(False)
        tage = ZEITRAUM.get(self.zeitraum_filter.currentText())
        return (datetime.date.today() - datetime.timedelta(days=tage)).isoformat() if tage else None

    def _zeitraum_hinweis_setzen(self, anzahl):
        if anzahl > 0:
            self.zeitraum_hinweis.setText(
                f"{anzahl:,} ältere Angebote ausgeblendet (Zeitraum {self.zeitraum_filter.currentText()}).".replace(",", ".")
                + " <a href='alle'>Alle zeigen</a> · Die Suche findet alle.")
        self.zeitraum_hinweis.setVisible(anzahl > 0)

    AUSBLENDBAR = ("Bearbeiter", "Nachkalkuliert", "Auftragsnr.", "ab Werk", "frei Haus", CHANCE_SPALTE)    # leer: ausgeblendet (L6, W8)

    def _leere_spalten(self):
        for c, (titel, quelle, _, _) in enumerate(self.SPALTEN):
            if titel in self.AUSBLENDBAR:
                leer = all(not (quelle(z) if callable(quelle) else z.get(quelle)) for z in self.modell.zeilen)
                self.ansicht.setColumnHidden(c, leer)

    def _wer_fuellen(self, alle):
        """Auswahl Meine/Alle/Kürzel nur, wenn geteilt wird oder Angebote anderer da sind. Ergebnis: Auswahl."""
        server = teilen.server(self.db)
        kuerzel = sorted({bearbeiter(z) for z in alle if z.get("fremd") or server} - {None, "", teilen.kuerzel(self.db)})
        eintraege = [MEINE, ALLE] + kuerzel if (kuerzel or teilen.zusammenarbeit(self.db)) else []
        sichtbar_jetzt = bool(eintraege)
        self.wer_filter.setVisible(sichtbar_jetzt)
        self.abgleich_knopf.setVisible(teilen.aktiv(self.db))
        if [self.wer_filter.itemText(i) for i in range(self.wer_filter.count())] != eintraege:
            alt = self.wer_filter.currentText()
            self.wer_filter.blockSignals(True)
            self.wer_filter.clear()
            self.wer_filter.addItems(eintraege)
            self.wer_filter.setCurrentText(alt if alt in eintraege else ALLE if eintraege else "")
            self.wer_filter.blockSignals(False)
        return self.wer_filter.currentText() if sichtbar_jetzt else ALLE

    def uebergeben(self, angebot_id=None, an=None, notiz=""):
        """Vorgang → An Kollegen übergeben: das gewählte eigene Angebot gehört danach dem Kollegen."""
        from . import teilen_fenster
        i = angebot_id or self._gewaehlt()
        if i is None or self._fremd(i, "Übergeben"):
            return False
        return teilen_fenster.uebergeben(self.f, i, an, notiz)

    def uebernahme_anfragen(self, angebot_id=None, notiz=None):
        """Vorgang → Übernahme anfragen (Serverbetrieb): den Bearbeiter des gewählten Angebots fragen."""
        from . import teilen_fenster
        i = angebot_id or self._gewaehlt()
        if i is None:
            return False
        return teilen_fenster.anfragen(self.f, i, notiz)

    def notiz(self, angebot_id=None, an=None, text="", faellig=None):
        """Vorgang → Notiz an Kollegen: zum gewählten Angebot (auch eines Kollegen), wahlweise mit Wiedervorlage."""
        from . import teilen_fenster
        i = angebot_id or self._gewaehlt()
        if i is None:
            return False
        return teilen_fenster.notiz_senden(self.f, i, an, text, faellig)

    def verlauf_zeigen(self, angebot_id=None):
        """Vorgang → Verlauf: Änderungen am gewählten Angebot (alle Arbeitsplätze), alte Werte zurückholen."""
        from . import aenderungsverlauf_dialog
        i = angebot_id or self._gewaehlt()
        if i is None:
            return None
        return aenderungsverlauf_dialog.zeigen(self.f, i)

    def _fremd(self, i, was):
        """Angebot eines Kollegen: Hinweis statt Ändern. Ergebnis: True = fremd (nichts tun)."""
        a = self.db.angebot(i) or {}
        if not a.get("fremd"):
            return False
        self.f.meldung(f"Angebot {a['nummer']} gehört {a['fremd']}: {was} kann nur {a['fremd']}. "
                       "Zum Weiterarbeiten „Kopieren“ (eigene Kopie mit eigener Nummer).", fehler=True)
        return True

    def _termin_frueh(self, angebot_id):
        """Frühester Liefertermin nach Auslastung (Vorschlag V2) für das Fenster „Beauftragt“, None ohne
        Schnittplan oder ohne Funktion Maschinenauslastung."""
        from . import funktionen, terminplan
        if not funktionen.an("funktion_auslastung", self.db):
            return None
        try:
            return terminplan.fruehester(self.db, angebot_id)
        except Exception:           # Vorschlag darf das Beauftragen nie verhindern
            return None

    def vorgang_setzen(self, v, angebot_id=None, auftrag=None, absage=None, schritte=None, zweite_stufe=None):
        """Vorgang des gewählten Angebots setzen (Beauftragt, Abgelehnt …). Beauftragt: Fenster für Auftragsnummer
        und Liefertermin (W8); auftrag = (Auftragsnummer, ISO-Termin) setzt beides ohne Fenster. Abgelehnt: Fenster
        für den Absagegrund (Plan 29.10.2026 1b); absage = (Grund, Bemerkung, Preis Wettbewerb) ohne Fenster.
        schritte = Schritte nach dem Auftrag (auftrag_start, Automationen 03.11.2026 2a), sonst aus dem Fenster."""
        i = angebot_id or self._gewaehlt()
        if not i or self._fremd(i, "den Vorgang setzen"):
            return False
        a = self.db.angebot(i) or {}
        n_versand = len(a.get("versand") or [])
        if v == "Verschickt" and (a.get("vorgang") or "Entwurf") == "Entwurf" and not self.f.stumm:
            # Angebots-Check auch vor „Verschickt“ von Hand (Plan A2): das Angebot öffnet sich dafür
            seite = self.f.angebot_oeffnen(i)
            if seite is None or not seite.vor_verschickt():
                return False
        from . import staffel_einzelangebot as se
        stufe = v == "Beauftragt" and se.ist_einzelangebot(a) and (a.get("vorgang") or "") != "Beauftragt"
        if stufe:       # C-2026-005 P6-D (E11): weitere Stufe desselben Hauptangebots nur nach Rückfrage
            andere = se.beauftragte_stufen(self.db, a)
            if andere and not zweite_stufe:
                if self.f.stumm or zweite_stufe is False:
                    self.f.meldung(se.zweite_stufe_frage(a, andere).replace("Wirklich", "Nicht beauftragt:"), fehler=True)
                    return False
                if not bausteine.entscheiden(self, "Weitere Staffel beauftragen", se.zweite_stufe_frage(a, andere),
                                             ja="Beauftragen", nein="Abbrechen", standard_nein=True):
                    return False
        if v == "Beauftragt" and auftrag is None and not self.f.stumm and not self.db.nur_lesen:
            from . import auftrag as auftrag_fenster, auftrag_start
            gewaehlt = auftrag_start.gewaehlt(self.db) if schritte is None else list(schritte)
            from . import frachtzeit
            auftrag = auftrag_fenster.abfragen(self, a, self.db.einstellung("versand_bundesland"),
                                               frueh=self._termin_frueh(i), schritte=gewaehlt,
                                               lz=frachtzeit.fuer_angebot(self.db, a))
            if auftrag is None:
                return False
            auftrag_start.merken(self.db, gewaehlt)
            schritte = gewaehlt
        if v == "Abgelehnt" and absage is None and not self.f.stumm and not self.db.nur_lesen:
            from . import absage_dialog
            absage = absage_dialog.abfragen(self, a)
            if absage is None:
                return False
        self.db.vorgang_setzen(i, v)
        text = ""
        if v == "Verschickt" and (a.get("vorgang") or "Entwurf") == "Entwurf" and not self.db.nur_lesen and \
                len((self.db.angebot(i) or {}).get("versand") or []) == n_versand:
            # „Als verschickt markieren“ von Hand (PDF und Versand getrennt 11.12.2026): mit Zeit und Kürzel
            from . import anfragen_akten, protokoll
            jetzt = datetime.datetime.now()
            try:
                wer = anfragen_akten.kuerzel(self.db)
            except Exception:       # noqa: BLE001 – ohne Kürzel buchen
                protokoll.warnung("Als verschickt markieren: Kürzel nicht bestimmbar")
                wer = ""
            self.db.versand_merken(i, dict(datum=jetzt.date().isoformat(), zeit=jetzt.isoformat(timespec="minutes"),
                                           netto=None, datei=None, markiert=True, wer=wer))
        if v == "Abgelehnt" and absage is not None:
            self.db.absage_merken(i, *absage)
            text = f", Grund: {absage[0]}"
        if v == "Beauftragt" and auftrag is not None:
            self.db.auftrag_setzen(i, *auftrag)
            fh = (self.db.angebot(i) or {}).get("liefertermin_frei_haus")
            text = "".join((f", Auftrag {auftrag[0]}" if auftrag[0] else "",
                            f", Liefertermin ab Werk {_datum(auftrag[1])}" if auftrag[1] else "",
                            f", frei Haus {_datum(fh)}" if auftrag[1] and fh and fh != auftrag[1] else ""))
        if stufe and not self.db.nur_lesen:      # Protokoll in Hauptangebot und Einzelangebot (P6-D)
            self.db.staffel_beauftragt_merken(i)
            b = a.get("staffel_bezug") or {}
            text += f" – Staffel {b.get('kennung')} von Angebot {b.get('haupt_nummer')}"
        self.neu_laden()
        if v == "Beauftragt" and self.f.versand_an():
            text += " – Palettenschein und Versand im Reiter Versand"
            self.f.versand.neu_laden()
        self.f.meldung(f"Angebot {self.db.angebot(i)['nummer']}: Vorgang {v}{text}.")
        if v == "Beauftragt" and schritte and not self.db.nur_lesen:
            from . import auftrag_start
            auftrag_start.ausfuehren(self.f, i, schritte)
        if v == "Beauftragt" and not self.db.nur_lesen:     # Plan PROfirst G5: Programm/Skript (Vorgabe aus)
            from . import auftrag_skript
            if auftrag_skript.befehl(self.db):
                try:
                    ordner = self.f.angebot_ordner(self.db.angebot(i))
                except OSError:
                    ordner = None
                if ordner is not None:
                    _, t = auftrag_skript.starten(self.db, i, ordner)
                    if t:
                        self.f.meldung(t, fehler="nicht möglich" in t)
        from . import auslastung_austausch          # Schnittstelle zur Rohrlaser Auslastung (wirft nie)
        auslastung_austausch.abgleich(self.db, i)
        if v == "Beauftragt":       # nach den Meldungen des Auftragsstarts, damit er nicht überdeckt wird (Codex #841)
            self._alternativen_auswahl_melden(i)
        if (v == "Beauftragt" and not self.f.stumm and not self.db.nur_lesen and self.f.auftraege_an()
                and self.db.einstellung("auftrag_nach_beauftragt") != "nein"):
            from . import auftraege
            if not auftraege.von_angebot(self.db, i):
                self.f.in_auftrag_uebernehmen([i], hinweis=UEBERNAHME_HINWEIS)     # Abbrechen: später über das Menü
        return True

    def in_auftrag(self, angebot_ids=None, dialog=None):
        """Vorgang → In Auftrag übernehmen …: markierte beauftragte Angebote (eigene) in einen Auftrag."""
        ids = list(angebot_ids or self.markierte_ids() or ([self._gewaehlt()] if self._gewaehlt() else []))
        ids = [i for i in ids if i]
        nicht = [(self.db.angebot(i) or {}).get("nummer") for i in ids if self.db.vorgang(i) != "Beauftragt"]
        if not ids:
            return None
        if nicht:
            self.f.meldung(f"Nur beauftragte Angebote lassen sich übernehmen (nicht beauftragt: {', '.join(nicht)}).",
                           fehler=True)
            return None
        for i in ids:
            self._alternativen_auswahl_melden(i)
        return self.f.in_auftrag_uebernehmen(ids, dialog)

    def _alternativen_auswahl_melden(self, angebot_id):
        """C-2026-007 P4: Auftrag aus einem Angebot mit ausgewählter, aber nicht übernommener Alternative – der
        Auftrag enthält nur die Hauptpositionen, darum ein deutlicher Hinweis (nichts wird still getauscht)."""
        if not funktionen.an("funktion_alternativen", self.db):
            return ""
        try:
            t = alternativen.auswahl_hinweis(self.db, angebot_id)
        except Exception:           # noqa: BLE001 – Hinweis nie wichtiger als der Auftrag
            return ""
        if t:
            self.f.meldung(f"Angebot {(self.db.angebot(angebot_id) or {}).get('nummer')}: {t}.", fehler=True)
        return t

    def nachfassen(self, angebot_id=None, dialog=None):
        """Nachfassen beim Kunden vermerken (Plan A9, nachfassen_dialog)."""
        from .nachfassen_dialog import nachfassen_dialog
        i = angebot_id or self._gewaehlt()
        return nachfassen_dialog(self.f, i, self, dialog) if i else None

    def wiedervorlage_setzen(self, angebot_id=None, dialog=None):
        from .nachfassen_dialog import wiedervorlage_dialog
        i = angebot_id or self._gewaehlt()
        return wiedervorlage_dialog(self.f, i, self, dialog) if i else None

    def _id(self, index):
        return self.modell.zeilen[self.filter.mapToSource(index).row()]["id"]

    def markierte_ids(self):
        """IDs der markierten Angebote in der Reihenfolge der Liste."""
        zeilen = sorted({i.row() for i in self.ansicht.selectionModel().selectedRows()})
        return [self._id(self.filter.index(r, 0)) for r in zeilen]

    def kontextmenue(self, punkt=None, zeigen=True):
        """Rechte Maustaste in der Angebotsliste: Öffnen, „Vergleichen …“ (genau zwei markierte Angebote) und für ein
        Angebot PPEASE-Nummer, In Auftrag umwandeln, Absage mit Grund (_vorgang_menue), Angebotsakte, Ablage.
        Ergebnis: das Menü (zeigen=False für Tests)."""
        menue = QMenu(self.ansicht)
        ids = self.markierte_ids()
        menue.addAction("Öffnen", self.oeffnen_gewaehlt).setEnabled(bool(ids))
        if funktionen.an("funktion_vergleich"):
            a = menue.addAction("Vergleichen …" if len(ids) == 2 else "Vergleichen … (zwei Angebote markieren)",
                                lambda: self.f.angebote_vergleichen(*ids[:2]))
            a.setEnabled(len(ids) == 2)
            a.setToolTip("Die zwei markierten Angebote Position für Position vergleichen (Strg+Klick markiert ein "
                         "zweites Angebot)")
        if len(ids) == 1:          # Angebotsakte (18.11.2026): öffnen, getrennt öffnen, drucken, neu erzeugen
            kopf = self.db.angebot(ids[0])
            if kopf:
                self._vorgang_menue(menue, kopf)
                from .akte_ausgabe import menue_fuellen
                menue_fuellen(menue, self.f, kopf)
                menue.addAction(erp_t("Dokumentenablage / PPEASE-Verknüpfung …"), lambda: self.f.ppease_ablage(kopf))
        from . import admin_schutz
        if ids and admin_schutz.ist_admin(self.db):     # K4 Prüfangebote (ohne Admin-Passwort: jeder)
            from . import pruefangebote
            ist = pruefangebote.ist_pruefangebot(self.db, ids[0])
            a = menue.addAction("Prüfangebot aufheben" if ist else "Als Prüfangebot markieren",
                                lambda: self.pruefangebot_umschalten(ids, not ist))
            a.setToolTip("Prüfangebote rechnet das Programm nach jedem Update neu und meldet Preisänderungen ab 2 % "
                         "(Analyse → Prüfangebote …). Nur Admin.")
            a.setEnabled(not self.db.nur_lesen)
        if zeigen and punkt is not None:
            menue.exec(self.ansicht.viewport().mapToGlobal(punkt))
        return menue

    def _vorgang_menue(self, menue, kopf):
        """Rechte Maustaste auf ein Angebot (Patrick 30.11.2026): PPEASE-Nummer eingeben, in Auftrag umwandeln
        (Vorgang Beauftragt mit Auftragsnummer, danach wie bisher die Übernahme in einen Auftrag) und Absage mit
        Grund. Nutzt dieselben Wege wie der Knopf „Vorgang“, in beiden Modi (einfach und Experte)."""
        i, v = kopf["id"], kopf.get("vorgang") or "Entwurf"
        sperre = bool(kopf.get("fremd")) or bool(self.db.nur_lesen) or bool(kopf.get("ersetzt_durch"))
        menue.addSeparator()
        from .ppease_ablage import gemerkt
        nr = gemerkt(self.db, i).get("nummer")
        a = menue.addAction(erp_t(f"PPEASE-Nummer ändern ({nr}) …") if nr else erp_t("PPEASE-Nummer eingeben …"),
                            lambda: self.ppease_nummer(i))
        a.setToolTip(erp_t("Angebotsnummer aus PPEASE an diesem Angebot speichern; sie steht in der Spalte PPEASE-Nr. "
                     "und gilt auch für die Dokumentenablage."))
        a.setEnabled(not kopf.get("fremd") and not self.db.nur_lesen)
        if v == "Beauftragt":
            from . import auftraege
            if self.f.auftraege_an() and not auftraege.von_angebot(self.db, i):
                a = menue.addAction("In Auftrag übernehmen …", lambda: self.in_auftrag([i]))
                a.setEnabled(not sperre)
            else:
                menue.addAction("Beauftragt" + (f" (Auftrag {kopf['auftragsnr']})" if kopf.get("auftragsnr") else
                                                "")).setEnabled(False)
        else:
            a = menue.addAction("In Auftrag umwandeln (beauftragt) …", lambda: self.vorgang_setzen("Beauftragt", i))
            a.setToolTip("Vorgang Beauftragt mit Auftragsnummer und Liefertermin; danach die Übernahme in einen "
                         "Auftrag wie über den Knopf „Vorgang“.")
            a.setEnabled(not sperre)
        if v == "Abgelehnt":
            from .absage import letzte
            ab = letzte(kopf)
            menue.addAction("Abgesagt" + (f": {ab.get('grund')}" if ab else "")).setEnabled(False)
        else:
            a = menue.addAction("Absage mit Grund …", lambda: self.vorgang_setzen("Abgelehnt", i))
            a.setToolTip("Vorgang Abgelehnt mit Absagegrund, Preis des Wettbewerbs und Bemerkung (für die Auswertung "
                         "Trefferquote und Absagegründe)")
            a.setEnabled(not sperre)
        menue.addSeparator()

    def ppease_nummer(self, angebot_id=None, nummer=None):
        """PPEASE-Angebotsnummer am Angebot eingeben oder ändern (Patrick 30.11.2026). nummer: ohne Fenster (Tests);
        leer = Nummer entfernen. Prüft wie die Dokumentenablage (ppease_ablage.nummer_pruefen). Ergebnis: die
        gespeicherte Nummer, "" (entfernt) oder None (abgebrochen)."""
        from . import ppease_ablage as pa
        i = angebot_id or self._gewaehlt()
        if not i or self._fremd(i, erp_t("die PPEASE-Nummer eintragen")):
            return None
        if self.db.nur_lesen:
            self.f.meldung(erp_t("Nur-Lesen: die PPEASE-Nummer lässt sich nicht speichern."), fehler=True)
            return None
        a = self.db.angebot(i) or {}
        alt = pa.gemerkt(self.db, i)
        muster = pa.vorgaben(self.db).muster
        text = nummer
        while True:
            if text is None:
                if self.f.stumm:
                    return None
                text, ok = QInputDialog.getText(
                    self, erp_t("PPEASE-Nummer"), erp_t(f"Angebotsnummer aus PPEASE für Angebot {a.get('nummer', '')}\n"
                    f"({pa.muster_text(muster)}; leer lassen = Nummer entfernen):"), QLineEdit.Normal,
                    alt.get("nummer") or "")
                if not ok:
                    return None
            if not str(text).strip():
                if alt:
                    self.db.zusatz_setzen(i, pa.ZUSATZ, None)
                    self.neu_laden()
                    self.f.meldung(erp_t(f"Angebot {a.get('nummer', '')}: PPEASE-Nummer entfernt."))
                return ""
            nr, fehler, hinweis = pa.nummer_pruefen(text, muster)
            if fehler:
                if nummer is not None or self.f.stumm:
                    self.f.meldung(fehler, fehler=True)
                    return None
                bausteine.warnen(self, erp_t("PPEASE-Nummer"), fehler)
                text = None
                continue
            if hinweis and nummer is None and not self.f.stumm and not bausteine.entscheiden(
                    self, erp_t("PPEASE-Nummer"), hinweis + "\n\nTrotzdem speichern?",
                    ja="Speichern", nein="Abbrechen"):
                text = None
                continue
            break
        if nr == alt.get("nummer"):
            return nr
        # andere Nummer: die Verknüpfung mit dem alten PPEASE-Ordner gilt nicht mehr (der Ordner gehört zur Nummer)
        pa.merken(self.db, i, nr, alt.get("kunde") or a.get("kunde") or "", alt.get("bezeichnung") or "",
                  alt.get("ordner") if alt.get("nummer") in (None, "", nr) else "")
        self.neu_laden()
        self.f.meldung(erp_t(f"Angebot {a.get('nummer', '')}: PPEASE-Nummer {nr}")
                       + (f" (vorher {alt['nummer']})" if alt.get("nummer") else "") + " gespeichert.")
        return nr

    def pruefangebot_umschalten(self, ids, an=True):
        """K4 (Plan Angebotskalkulation): Angebote als Prüfangebot markieren (Referenz von heute) bzw. aufheben.
        Ergebnis: Anzahl."""
        from . import VERSION, pruefangebote
        n, fehler = 0, []
        for i in ids:
            try:
                if an:
                    pruefangebote.markieren(self.db, i, VERSION)
                else:
                    pruefangebote.aufheben(self.db, i)
                n += 1
            except ValueError as e:
                fehler.append(str(e))
        self.neu_laden()
        self.f.meldung((f"{n} Prüfangebot(e) markiert; nach jedem Update rechnet das Programm sie neu." if an else
                        f"{n} Prüfangebot(e) aufgehoben.") + (" " + " ".join(fehler) if fehler else ""),
                       fehler=bool(fehler) and not n)
        return n

    def _gewaehlt(self):
        i = self.ansicht.currentIndex()
        if not i.isValid():
            self.f.meldung("Bitte zuerst ein Angebot wählen.", fehler=True)
            return None
        return self._id(i)

    def rolle_gesperrt(self, was="Angebote anlegen"):
        """Benutzerverwaltung: ohne Recht „Angebote bearbeiten“ Hinweis statt Anlegen (Prüfdurchgang 15.11.2026)."""
        from . import rollen
        if rollen.darf(self.db, rollen.B_ANGEBOTE):
            return False
        self.f.meldung(f"Ihre Rolle darf keine {was} (Rechte: Einstellungen → Arbeitsplätze und Rechte).", fehler=True)
        return True

    def neu(self):
        if self.rolle_gesperrt():
            return None
        i = self.db.angebot_neu()
        self.neu_laden()
        self.oeffnen.emit(i)

    def neu_aus_step(self, dateien=None, kundennr=None, **weitere):
        """Neues Angebot aus STEP-Dateien (Plan Arbeitsabläufe W11, step_neu.py); weitere: kopf, formulare,
        vorschlag, hinweis, werkstoff_text, neuer_kunde (Anfrage-Ordner, E-Mail)."""
        if self.rolle_gesperrt():
            return None
        from . import step_neu
        return step_neu.neues_angebot(self.f, dateien, kundennr, **weitere)

    def neu_ohne_step(self, kundennr=None, **weitere):
        """Neues Angebot ohne Positionen aus einer Anfrage ohne STEP (Patrick 17.11.2026, anfrage_ohne_step_dialog);
        weitere: kopf, vorschlag, hinweis, werkstoff_text, neuer_kunde, dateien, dialog."""
        if self.rolle_gesperrt():
            return None
        from . import anfrage_ohne_step_dialog
        return anfrage_ohne_step_dialog.neues_angebot(self.f, kundennr, **weitere)

    # STEP-Dateien oder Ordner auf die Liste ziehen: neues Angebot (W11)
    def dragEnterEvent(self, ereignis):
        if step_neu_pfade(ereignis):
            ereignis.acceptProposedAction()

    def dropEvent(self, ereignis):
        pfade = step_neu_pfade(ereignis)
        if pfade:
            step_drop(self.f, ereignis, self, lambda: self.neu_aus_step(pfade))

    def oeffnen_gewaehlt(self):
        i = self._gewaehlt()
        if i:
            self.oeffnen.emit(i)

    def ordner_oeffnen(self):
        """Ordner des markierten Angebots öffnen, ohne Markierung die Ablage. Ergebnis: Ordner oder None."""
        i = self._gewaehlt()
        return self.f.angebot_ordner_oeffnen(self.db.angebot(i) if i else None)

    def kopieren(self, kundennr=None):
        """Angebot kopieren; im Dialog lässt sich ein anderer Kunde wählen (kundennr setzt ihn ohne Dialog)."""
        if self.rolle_gesperrt():
            return None
        i = self._gewaehlt()
        if not i:
            return None
        if kundennr is None and not self.f.stumm:
            kundennr = self._kunde_fuer_kopie(self.db.angebot(i))
            if kundennr is False:
                return None
            if kundennr is FASSUNG:
                return self.neue_fassung(i)
        neu = self.db.angebot_kopieren(i, kundennr)
        self.neu_laden()
        self.oeffnen.emit(neu)
        return neu

    def _kunde_fuer_kopie(self, a):
        """Dialog: Kunde der Kopie. Ergebnis: Kundennummer ('' = ohne Kunde) oder False (abgebrochen)."""
        d = QDialog(self)
        d.setWindowTitle(f"Angebot {a['nummer']} kopieren")
        form = QFormLayout(d)
        kunde = QComboBox()
        kunde.setEditable(True)
        kunde.setInsertPolicy(QComboBox.NoInsert)
        for kd in self.db.zeilen("kunden"):
            if kd.get("kundennr"):
                kunde.addItem(f"{kd['kundennr']} – {kd.get('name') or ''}", kd["kundennr"])
        i = kunde.findData(a.get("kundennr"))
        kunde.setCurrentIndex(i)
        if i < 0:
            kunde.setEditText(a.get("kundennr") or "")
        text = QLabel(("Angebot von " + a["fremd"] + ": " if a.get("fremd") else "") +
                      "Die Kopie bekommt eine neue, eigene Nummer und das heutige Datum. Für einen anderen Kunden "
                      "kommen Name und Zahlungsbedingungen aus dem Kundenstamm.")
        text.setWordWrap(True)
        d.setMinimumWidth(460)
        form.addRow(text)
        form.addRow("Kunde", kunde)
        fassung = None
        if not a.get("fremd"):          # W10: neue Fassung statt Kopie (nur eigene Angebote)
            fassung = QCheckBox(f"Neue Fassung {self.db.fassung_nummer(a['id'])} statt Kopie")
            fassung.setToolTip(f"Gleicher Kunde, aktuelle Preise; {a['nummer']} steht danach auf „Ersetzt“")
            form.addRow(fassung)
            fassung_text = QLabel(f"gleicher Kunde, aktuelle Preise; {a['nummer']} wird „ersetzt“")
            fassung_text.setWordWrap(True)
            fassung_text.setStyleSheet(f"color: {design.TEXT_GRAU}; margin-left: 22px;")
            fassung.toggled.connect(kunde.setDisabled)
            form.addRow(fassung_text)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(d.accept)
        knoepfe.rejected.connect(d.reject)
        form.addRow(knoepfe)
        if d.exec() != QDialog.Accepted:
            return False
        if fassung is not None and fassung.isChecked():
            return FASSUNG
        return _kundennr(kunde.currentText())

    def neue_fassung(self, angebot_id=None):
        """Neue Fassung des gewählten Angebots (Plan Arbeitsabläufe W10): gleiche Nummer mit Zusatz -2, -3 …,
        gleicher Kunde, aktuelle Preise; die bisherige Fassung steht danach auf „Ersetzt“. Ergebnis: neue ID."""
        if self.rolle_gesperrt("neuen Fassungen von Angeboten anlegen"):
            return None
        i = angebot_id or self._gewaehlt()
        if not i or self._fremd(i, "eine neue Fassung anlegen"):
            return None
        if self.db.nur_lesen:
            self.f.meldung("Lesemodus: es lassen sich keine Angebote anlegen.", fehler=True)
            return None
        alt = self.db.angebot(i)["nummer"]
        neu = self.db.angebot_fassung(i)
        self.f.angebot_schliessen(i)            # offene alte Fassung: Reiter zu, sie ist jetzt ersetzt
        self.neu_laden()
        self.oeffnen.emit(neu)
        self.f.meldung(f"Neue Fassung {self.db.angebot(neu)['nummer']} angelegt; {alt} ist ersetzt.")
        return neu

    def loeschen(self):
        i = self._gewaehlt()
        if not i or self._fremd(i, "löschen"):
            return
        a = self.db.angebot(i)
        grund = self.db.loeschschutz(i)         # Löschschutz (Patrick 28.10.2026): einmal optimiert = bleibt
        admin = bool(getattr(self.f, "bereich", None) and self.f.bereich.admin)
        if grund and not admin:
            bausteine.mitteilen(self, "Angebot löschen", grund)
            self.f.meldung(f"Angebot {a['nummer']} ist gegen Löschen geschützt.", fehler=True)
            return
        rueckweg = (f"Es liegt danach {angebot_papierkorb.TAGE} Tage im Papierkorb (Vorgang → Papierkorb …) und lässt "
                    "sich dort wiederherstellen.")
        frage = f"Angebot {a['nummer']} mit allen Positionen löschen?\n\n{rueckweg}"
        if grund:
            frage = f"{grund}\n\nMit Admin-Rechten trotzdem löschen?\n\n{rueckweg}"
        if bausteine.entscheiden(self, "Angebot löschen", frage, ja="Löschen", nein="Behalten", gefaehrlich=True):
            self.f.angebot_schliessen(i)
            eintrag = self.db.angebot_in_papierkorb(i, trotz_schutz=bool(grund))
            self.neu_laden()
            # Lückenplan L04: Rückweg direkt in der Meldung wie beim Löschen einer Anfrage (UI 3.0 U3)
            self.f.meldung(f"Angebot {a['nummer']} liegt im Papierkorb.",
                           aktion=("Rückgängig", lambda: self.aus_papierkorb(eintrag)))

    def aus_papierkorb(self, eintrag_id):
        """Angebot aus dem Papierkorb zurückholen, Liste neu laden und es markieren. Ergebnis: Angebots-ID oder None."""
        if self.db.nur_lesen:
            self.f.meldung("Lesemodus: es lassen sich keine Angebote wiederherstellen.", fehler=True)
            return None
        try:
            neu, nummer, hinweis = self.db.angebot_wiederherstellen(eintrag_id)
        except angebot_papierkorb.PapierkorbFehler as e:
            self.f.meldung(str(e), fehler=True)
            return None
        self.neu_laden()
        self.f.meldung(f"Angebot {nummer} wiederhergestellt." + (f" {hinweis}" if hinweis else ""))
        return neu

    def papierkorb_zeigen(self):
        """Vorgang → Papierkorb …: gelöschte Angebote der letzten 30 Tage, wiederherstellen oder (Admin) endgültig."""
        from .papierkorb_dialog import PapierkorbDialog
        admin = bool(getattr(self.f, "bereich", None) and self.f.bereich.admin)
        d = PapierkorbDialog(self, self.db, admin=admin, wiederherstellen=self.aus_papierkorb)
        self.papierkorb_dialog = d          # Tests
        if not getattr(self.f, "stumm", False):
            d.exec()
        return d


def _datum(iso):
    try:
        return datetime.date.fromisoformat(iso).strftime("%d.%m.%Y") if iso else ""
    except ValueError:
        return iso


def _zeit(iso):
    try:
        return datetime.datetime.fromisoformat(iso).strftime("%d.%m.%Y %H:%M") if iso else ""
    except ValueError:
        return iso


# ------------------------------------------------------------------ Positionen
BERECHNET = [("Profilform", "profilform", None), ("Querschnitt [mm²]", "querschnitt", 1), ("Wandstärke [mm]", "wand", 2),
             ("Metergewicht [kg/m]", "kg_m", 3), ("Gewicht je Teil [kg]", "gewicht", 3),
             ("Länge gesamt [mm]", "laenge_gesamt", 0), ("Stangenlänge wirksam [mm]", "stange", 0),
             ("Endbeschnitt wirksam [mm]", "end", 0), ("Greiferrest wirksam [mm]", "greif", 0),
             ("Nutzlänge Stange [mm]", "nutz", 0), ("Preis hinterlegt", "preis_hinterlegt", None),
             ("Vorschub groß [mm/min]", "vorschub", 0), ("Schneidgas", "gas", None), ("Gewicht Position [kg]", "gewicht_position", 2),
             ("Eingeplant [Stk]", "eingeplant", 0), ("Nicht eingeplant [Stk]", "nicht_eingeplant", 0)]
# Zusatzarbeiten gleich hinter der Artikelnummer, mit den Gewinden davor (Plan Angebotsablauf V6: auch bei 1366 px
# sichtbar, was an jedem Teil gemacht wird); Satz und Stück je Satz gleich hinter Pos. (Sätze abheben, 27.10.2026)
SICHTBAR = ["pos", "satz", "je_satz", "art", "artikel", "zusatz", "bezeichnung", "profil_id", "werkstoff_id", "oberflaeche",
            "laenge", "stueck", "muster", "geometrie", "wenden", "schneidtechnik", "qualitaet", "offene_frage",
            "schneidweg", "einstiche", "zeit_manuell", "prog_zeit", "stange", "maschine", "preis_m", "material_herkunft",
            "gewinde", "zukauf",
            "naht_vorgabe", "anbauteile", "gewicht_teil", "je_umfang"]
# Optionale Spalten: erscheinen, sobald eine Position einen Wert hat, oder über 'Weitere Spalten'
OPTIONALE_SPALTEN = ("art", "oberflaeche", "stange", "maschine", "satz", "je_satz", "material_herkunft", "gewinde", "zusatz",
                     "zukauf", "ek_blech", "naht_vorgabe", "anbauteile", "gewicht_teil", "je_umfang", "muster",
                     "geometrie", "wenden", "schneidtechnik", "qualitaet", "offene_frage", "sicherheit", "genauigkeit")
EIGENE = ("zusatz", "zukauf", "naht", "bohrbild", "anbau")        # Spalten mit eigenem Dialog (Doppelklick)
# Profilwechsel einer STEP-Position in der Tabelle: diese Felder rechnet der Schneidweg-Rechner neu (profil_gewechselt)
PROFILWECHSEL_FELDER = ("schneidweg", "einstiche", "a_schnitt", "b_schnitt", "a_gerade", "b_gerade", "innen",
                        "konturen", "kontur_grenzen", "klein_n", "klein_mm", "mittel_n", "mittel_mm", "gross_n",
                        "gross_mm")
RECHNER_SPALTEN = {"schneidweg", "einstiche"} | set(STEP_FELDER)     # Doppelklick: Schneidweg-Rechner
# Ändert sich eines davon, wird das Vorschaubild der Artikelnummer neu gezeichnet
VORSCHAU_FELDER = ("technik", "laenge", "profil_id", "art", "konturen", "a_ende", "b_ende", "a_schnitt", "b_schnitt")
BOHRBILD_SPALTEN = ("gewinde", "bohrungen", "gewinde_vorschlag")     # Doppelklick: Bohrungen prüfen


def maschinen_uebersicht(positionen, zeilen, summen, kopf):
    """MACH-006: „T03: 2 Positionen · 1,4 h Laser · LT7: 3 Positionen · 0,8 h Laser“ bei mehreren eingesetzten
    Maschinen (Laserzeit netto aus der Kalkulation), sonst ''."""
    masch = summen.get("maschinen") or ()
    if len(masch) < 2:
        return ""
    je = {m: [0, 0.0] for m in masch}
    for p, z in zip(positionen, zeilen):
        if z is None or kein_laserteil(p) or not position_aktiv(p) or alternativen.ist_alternative(p):
            continue
        m = rechnen.maschine_abweichend(p, kopf) or kopf.get("maschine")
        if m in je:
            je[m][0] += 1
            je[m][1] += rechnen._n(z.get("laser_netto")) * rechnen._n(z.get("stueck"))
    return "Maschinen: " + " · ".join(f"{m}: {n} Position{'en' if n != 1 else ''} · {_z(s / 3600, 2)} h Laser"
                                      for m, (n, s) in je.items())


def bohrbild_moeglich(p):
    """Bohrungen prüfen für Laserteile und Bleche (Gewinde in Blechen, Patrick 03.11.2026), nicht für andere
    Zukaufteile und Schweißbaugruppen."""
    return not kein_laserteil(p) or (p.get("art") == ZUKAUFTEIL and blech.lesen(p.get("technik")) is not None)
# Doppelklick auf den Status: (Stichwort im Status, Ziel, Tooltip); erstes passendes gilt. Ziel = Methode der
# Angebotsseite (bekommt die Zeile) oder "feld:" + Spalte (Zelle zum Eintragen öffnen, Spalte notfalls einblenden).
STATUS_ZIELE = (
    # Schweißbaugruppe (Status der Baugruppe und ihrer Teile): Editor; vor 'Naht', 'Zusatzarbeit' und 'Stückzahl'
    ("Baugruppe", "baugruppe_bearbeiten", "Schweißbaugruppe bearbeiten"),
    ("Nahtgruppe", "baugruppe_bearbeiten", "Schweißbaugruppe bearbeiten"),
    ("Stundensatz fehlt", "baugruppe_bearbeiten", "Schweißbaugruppe bearbeiten"),
    ("doppelt?", "baugruppe_bearbeiten", "Schweißbaugruppe bearbeiten"),
    ("Richtwerten", "baugruppe_bearbeiten", "Schweißbaugruppe bearbeiten"),
    ("Vorrichtung", "baugruppe_bearbeiten", "Schweißbaugruppe bearbeiten"),
    ("keine Nahtgruppen", "baugruppe_bearbeiten", "Schweißbaugruppe bearbeiten"),
    ("Bohrungen prüfen", "bohrungen_pruefen", "Bohrungen prüfen"),
    ("Anbauteile prüfen", "anbauteile_pruefen", "Anbauteile prüfen"),
    ("Zukaufartikel fehlt", "zukaufteile", "Zukaufteile wählen"),
    ("EK fehlt", "zukauf_ek", "Einkaufspreis eintragen"),
    ("Zusatzarbeit", "zusatzarbeiten", "Zusatzarbeiten wählen"),
    ("Schweißnaht", "schweissnaht", "Schweißnaht wählen"),
    ("Naht", "schweissnaht", "Schweißnaht wählen"),
    ("Schneidweg fehlt", "schneidweg_berechnen", "Schneidweg-Rechner öffnen"),
    ("Kontur", "schneidweg_berechnen", "Schneidweg-Rechner öffnen"),
    ("Profil unbekannt", "feld:profil_id", "Profil wählen"),
    ("Querschnitt fehlt", "feld:profil_id", "Profil wählen"),
    ("Hüllkreis", "feld:profil_id", "Profil wählen"),
    ("Metergewicht", "feld:profil_id", "Profil wählen"),
    ("Werkstoff unbekannt", "feld:werkstoff_id", "Werkstoff wählen"),
    ("Oberfläche", "feld:oberflaeche", "Oberfläche wählen"),
    ("Teilelänge fehlt", "feld:laenge", "Teilelänge eintragen"),
    ("Teil länger als Nutzlänge", "feld:laenge", "Teilelänge prüfen"),
    ("Stückzahl", "feld:stueck", "Stückzahl eintragen"),
    ("Stange länger", "feld:stange", "Stangenlänge eintragen"),
    ("kein gültiger Materialpreis", "feld:preis_m", "Meterpreis eintragen"),
    ("keine Schneiddaten", "feld:zeit_manuell", "Schneidzeit von Hand eintragen"),
    ("Schneidzeit manuell", "feld:zeit_manuell", "Schneidzeit ändern"),
    ("beigestellt", "feld:material_herkunft", "Material ändern"),
    ("nicht vollständig eingeplant", "optimieren", "Optimieren"),
    ("nur kalkuliert", "geometrie_umschalten", "Geometrie als geprüft markieren"),
    ("Qualitätsstufe", "feld:qualitaet", "Qualitätsstufe wählen"),
    ("Stundensatz QS", "feld:qualitaet", "Qualitätsstufe prüfen"),
    ("Maschine", "feld:maschine", "Maschine der Position wählen"),      # MACH-006: unbekannt oder Grenze
)


def status_ziel(status):
    """(Ziel, Tooltip) für den Doppelklick auf einen Status, sonst None."""
    return next(((z, t) for wort, z, t in STATUS_ZIELE if wort in str(status or "")), None)


SPALTEN_EINSTELLUNG = "ansicht_positionsspalten"     # gemerkte Wahl {Spalte: True/False}; fehlt = automatisch
POS_TABELLE = "angebot_positionen"     # Name der Positionsliste fürs Merken von Breiten/Reihenfolge (spaltenbreite)
# Spalten-Ansichten der Positionsliste (Optimierungsplan 04.11.2026, B3): feste Auswahl je Arbeitsschritt statt
# vieler Einzelhäkchen. „Alle“ = bisherige Automatik (Standardspalten + optionale mit Werten). Eigene Wahl unter
# „Weitere Spalten“ und die Häkchen STEP-Werte / Berechnete Werte gelten in jeder Ansicht zusätzlich.
SPALTEN_ANSICHT_EINSTELLUNG = "ansicht_positionen_ansicht"
_IMMER = {"pos", "status", "satz", "je_satz", "art", "artikel", "bezeichnung", "stueck"}
SPALTEN_ANSICHTEN = {
    "Erfassen": _IMMER | {"profil_id", "werkstoff_id", "oberflaeche", "laenge", "stange", "maschine", "material_herkunft",
                          "muster",
                          "zusatz"},
    "Prüfen": _IMMER | {"arbeitsgaenge", "sicherheit", "genauigkeit", "profil_id", "laenge", "zusatz", "schneidweg", "einstiche", "bohrungen", "gewinde",
                        "gewinde_vorschlag", "naht_vorgabe", "anbauteile", "a_gerade", "a_schnitt", "b_gerade",
                        "b_schnitt", "innen", "gravur", "abweichung", "geometrie", "wenden"},
    "Preis": _IMMER | {"arbeitsgaenge", "sicherheit", "genauigkeit", "laenge", "zeit_manuell", "prog_zeit", "preis_m", "ek_blech", "zukauf", "gewicht_teil",
                       "material_herkunft", "zusatz", "qualitaet"},
}
SPALTEN_ANSICHT_HILFE = {
    "Alle": "Alle Standardspalten, optionale Spalten nur mit Werten (wie bisher)",
    "Erfassen": "Zum Eintippen: Artikel, Bezeichnung, Profil, Werkstoff, Oberfläche, Länge, Stückzahl",
    "Prüfen": "Zum Kontrollieren: Status, Zusatzarbeiten, Schneidweg, Einstiche, Bohrungen, Gewinde, Naht, Anbauteile "
              "und die Werte aus der STEP (Anfangs-/Endschnitt, Innenkonturen, Gravur, Abweichung)",
    "Preis": "Für den Preis: Schneid- und Programmierzeit, Materialpreis, EK Blech, Zukaufteile, Gewicht",
}
ABWEICHUNG_MM = 0.25    # STEP-Teilwerte sind auf 0,1 mm gerundet: kleinere Unterschiede sind keine Änderung


def schneidweg_abweichung(p):
    """Eingetragener Schneidweg − (Anfangs- + Endschnitt + Innenkonturen aus STEP) [mm]; None ohne STEP-Werte
    oder wenn beide gleich sind (der Schneidweg wurde nicht von Hand geändert)."""
    teile = [p.get(n) for n in ("a_schnitt", "b_schnitt", "innen")]
    if any(not isinstance(t, (int, float)) for t in teile) or not isinstance(p.get("schneidweg"), (int, float)):
        return None
    d = p["schneidweg"] - sum(teile)
    return d if abs(d) > ABWEICHUNG_MM else None


# Vorschaubilder aus dem 3D-Netz, solange das Programm läuft (Performance-Plan P3, Frage 3a): gleiches Netz = gleiches
# Bild, auch nach Schließen und erneutem Öffnen des Angebots. Ein großes Netz (Rohr mit 1.000 Bohrungen) braucht sonst
# bei jedem Öffnen Sekunden.
VORSCHAU_MERKEN = 2000
_vorschau_merker = {}


def netz_vorschau(daten):
    """Vorschaubild (64 × 18) aus gepackten Netz-Bytes (Datenbank) oder None; gemerkt nach dem Inhalt."""
    if not daten:
        return None
    import hashlib
    schl = hashlib.blake2b(daten, digest_size=16).digest()
    if schl in _vorschau_merker:
        _vorschau_merker[schl] = _vorschau_merker.pop(schl)       # zuletzt benutzt nach hinten
        return _vorschau_merker[schl]
    from .ansicht3d import entpacken, vorschaubild
    bild = vorschaubild(entpacken(daten), 64, 18)
    _vorschau_merker[schl] = bild
    while len(_vorschau_merker) > VORSCHAU_MERKEN:
        _vorschau_merker.pop(next(iter(_vorschau_merker)))
    return bild

def eingaben_vorschau(seite, p):
    """Vorschaubild (64 × 18, schräg in 3D wie bei STEP-Teilen) einer selbst angelegten Position aus den Eingaben
    ihres Editors oder None (dann die flache Draufsicht wie bisher)."""
    f = getattr(seite, "eingaben_netz", None)
    netz = f(p) if f else None
    if not netz:
        return None
    from .ansicht3d import vorschaubild
    return vorschaubild(netz, 64, 18)


class PositionenModell(QAbstractTableModel):
    geaendert = Signal()

    def __init__(self, seite):
        super().__init__()
        self.s = seite
        felder = {f.name: f for f in POSITIONEN.felder}
        art = lambda f: "bohrbild" if f.name in BOHRBILD_SPALTEN else f.art if f.art in EIGENE else "feld"
        # Status gleich nach der Positionsnummer: Fehler und Warnungen auch bei schmalem Fenster sichtbar
        self.spalten = ([(art(felder[n]), felder[n]) for n in SICHTBAR[:1]] + [("status", None)]
                        + [(art(felder[n]), felder[n]) for n in SICHTBAR[1:]]
                        + [("berechnet", b) for b in BERECHNET]
                        + [(art(f), f) for f in POSITIONEN.felder if f.name in STEP_FELDER]
                        + [("abweichung", None)])
        # EK der Bleche gleich hinter der Stückzahl (auch bei schmalem Fenster sichtbar): Richtpreis grau,
        # Angebotspreis schwarz (Patrick 03.11.2026)
        c = next((i for i, (a, x) in enumerate(self.spalten) if a == "feld" and x.name == "stueck"),
                 len(self.spalten) - 1)
        self.spalten.insert(c + 1, ("ek_blech", None))
        # Arbeitsgänge als Kürzel gleich hinter der Stückzahl (UI-Modernisierung U4, positions_detail.py)
        self.spalten.insert(c + 1, ("arbeitsgaenge", None))
        # A3 (Plan Phase 3 und 4, CALC-028): Sicherheit je Position gleich hinter dem Status; leer = alles sicher
        st = next(i for i, (a, _) in enumerate(self.spalten) if a == "status")
        self.spalten.insert(st + 1, ("sicherheit", None))
        # Plan 4.0 R4 (F-4): Genauigkeitsklasse aus dem STEP-Import gleich hinter der Sicherheit; optional (erscheint mit
        # Werten), ausblendbar je Arbeitsplatz über Weitere Spalten / Rechtsklick auf den Kopf
        self.spalten.insert(st + 2, ("genauigkeit", None))
        self._genau = {}        # Zeile -> (step_merkmale-Objekt, Klasse): JSON nur einmal je Stand lesen (Malen)
        self.sicherheit = []
        self._ag = {}
        self.blech_ek = []
        self.daten, self.werte, self.status = [], [], []
        self.mit_netz, self.bilder = set(), {}
        self.kopf_text = {}         # Zeilenkopf gruppierter Baugruppen (D3): ▾/▸ an der Baugruppe, └ an den Teilen
        self.satz, self.satz_zu = {}, set()     # Sätze (satzgruppen.info) und zugeklappte Sätze, von _gruppieren
        self.satz_flaeche = {}                  # {Satz: satz_flaeche.mengen} (Fläche/Gewicht je Satz, 03.11.2026)

    def vorschau(self, r):
        """Kleines Bild der Position: 3D aus dem STEP-Import, sonst selbst angelegt die Draufsicht des Rohrs
        (Schneidweg-Rechner) bzw. der Zuschnitt (Blech-Editor). Neu gezeichnet, sobald sich Technik, Länge, Profil
        oder Enden ändern."""
        p = self.daten[r]
        pid = p.get("id")
        schluessel = (pid in self.mit_netz,) + tuple(p.get(n) for n in VORSCHAU_FELDER)
        alt = self.bilder.get(pid)
        if alt is None or alt[0] != schluessel:
            try:
                if pid in self.mit_netz:
                    hand = self.s.hand_netz(p) if hasattr(self.s, "hand_netz") else None
                    if hand is not None:        # V5: von Hand geändert -> Bild aus den Eingaben
                        from .ansicht3d import vorschaubild
                        neu = vorschaubild(hand, 64, 18)
                    else:
                        neu = netz_vorschau(self.s.db.netz(pid))
                elif (neu := eingaben_vorschau(self.s, p)) is not None:
                    pass                        # 3D aus den Eingaben (Patrick 12.11.2026), wie bei STEP-Teilen
                elif blech.lesen(p.get("technik")):
                    neu = vorschau.bild(p, None)
                elif not kein_laserteil(p):
                    neu = vorschau.rohr(p, self.k.profile.get(p.get("profil_id")))
                else:
                    neu = None
            except Exception:       # beschädigte Daten: ohne Bild weiter
                neu = None
            self.bilder[pid] = alt = (schluessel, neu)
        return alt[1]

    def rechnen(self):
        s = self.s
        self.beginResetModel()
        self.daten = s.positionen
        self.mit_netz = s.db.netz_ids(s.id)
        ids = {p.get("id") for p in self.daten}
        self.bilder = {pid: b for pid, b in self.bilder.items() if pid in ids}
        erg = s.ergebnis
        eingeplant = rechnen.eingeplant_je_position(erg) if erg and erg["stangen"] else None
        self.werte, self.status, self.zeiten, self.meterpreise, self.prog_zeiten = [], [], [], [], []
        self._ag, self._ag_regeln = {}, None
        # offene Vorschläge je Position (Erkennungswörter, Regeln mit Zuordnung Vorschlag; Plan 03.11.2026)
        self.vorschlaege = [zusatz_erkennung.offen(p, s.kopf, s.k, s.tabellen) for p in self.daten]
        # Maschine je Position (MACH-006): Werte, Schneidzeit und Status (Maschinengrenzen) mit der Maschine der
        # Position wie der Rechenkern (rechnen.kopf_von), sonst zeigten Liste und Angebots-Check die Grenzen der
        # Kopfmaschine (Fehleranalyse 11.12.2026). Ein Kopf je Maschine, damit der Positionswerte-Merker trifft.
        koepfe = {}
        for i, p in enumerate(self.daten):
            kp = koepfe.setdefault(rechnen.maschine_abweichend(p, s.kopf), rechnen.kopf_von(p, s.kopf))
            w = rechnen.position_werte(p, kp, s.k, s.tabellen)
            self.meterpreise.append(rechnen.meterpreis(p, s.kopf, self.daten, s.k, s.tabellen))  # (berechnet, wirksam, fehlt)
            self.zeiten.append(rechnen.schneidzeit(p, kp, w.get("wand_schneiden"), s.tabellen, s.k)[2])   # berechnet [s]
            # Programmierzeit ohne Eintrag von Hand: Grundzeit + Zeit je Innenkontur [min] (Zukaufteile: keine)
            self.prog_zeiten.append(None if kein_laserteil(p) else
                                    rechnen.programmier_zeit(dict(p, prog_zeit=None), s.einst,
                                                             p.get("id") in rechnen.wiederholt_ids(s.kopf))[0])
            ein = eingeplant.get(rechnen.schluessel(p, i), 0) if eingeplant is not None else None
            w["eingeplant"] = ein if p.get("profil_id") and not kein_laserteil(p) else None
            if kein_laserteil(p):
                ein = None              # Zukaufteile werden nicht eingeplant
            w["nicht_eingeplant"] = (rechnen.rohrstuecke(p) - ein) if ein is not None and p.get("stueck") is not None \
                else None
            self.werte.append(w)
            self.status.append(rechnen.status(p, w, kp, s.k, ein, self.daten))
        daten = getattr(s, "blech_daten", None)
        self.blech_ek = [blech_preis.stand(p, daten) if blech.lesen(p.get("technik")) else None for p in self.daten]
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.daten)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.spalten)

    @property
    def k(self):
        return self.s.k

    def headerData(self, abschnitt, richtung, rolle=Qt.ItemDataRole.DisplayRole):
        if rolle != Qt.ItemDataRole.DisplayRole:
            return None
        if richtung == Qt.Vertical:     # nur die Klammer ▾ ▸ │ └, die Nummer steht in „Pos.“ (04.11.2026)
            return kopf_zeichen(self.kopf_text.get(abschnitt))
        art, x = self.spalten[abschnitt]
        if art == "zusatz":
            return "Gewinde · Zusatzarbeiten"
        if art == "arbeitsgaenge":
            return "Arbeitsgänge"
        if art == "sicherheit":
            return "Sicherheit"
        if art == "genauigkeit":
            return "Genauigkeit"
        return x.titel if art in ("feld",) + EIGENE else {"status": "Status", "ek_blech": "EK Blech [€/St]",
                                                          "abweichung": "Abweichung Schneidweg zu STEP [mm]"}.get(art) or x[0]

    def arbeitsgaenge(self, r):
        """Arbeitsgänge der Zeile r als Kürzel-Einträge (positions_detail.eintraege), gemerkt bis zum Neurechnen."""
        if r not in self._ag:
            from . import arbeitsgaenge as ag
            from .positions_detail import eintraege
            s, p = self.s, self.daten[r]
            try:
                if self._ag_regeln is None:
                    self._ag_regeln = s.db.zeilen("arbeitsgang_regeln")
                zeilen = ag.position(p, s.kopf, s.k, s.tabellen, self._ag_regeln)
            except Exception:       # noqa: BLE001 – unvollständige Position: ohne Arbeitsgänge anzeigen
                zeilen = []
            prog = p.get("prog_zeit") if p.get("prog_zeit") is not None else \
                (self.prog_zeiten[r] if r < len(self.prog_zeiten) else None)
            laser = p.get("zeit_manuell") if p.get("zeit_manuell") is not None else \
                (self.zeiten[r] if r < len(self.zeiten) else None)
            self._ag[r] = eintraege(zeilen, prog if not kein_laserteil(p) else None, laser)
        return self._ag[r]

    def sicherheit_setzen(self, zeilen):
        """A3: Sicherheit je Position aus den Bausteinen des Preises (herkunft.bausteine der Kalkulationszeilen,
        parallel zu den Positionen); nach jeder Kalkulation. Ergebnis: True, wenn sich etwas geändert hat."""
        from . import herkunft
        s, alt = self.s, [x.get("text") for x in self.sicherheit]
        neu = []
        for i, p in enumerate(self.daten):
            z = zeilen[i] if zeilen and i < len(zeilen) and isinstance(zeilen[i], dict) else None
            try:
                bs = herkunft.bausteine(z, p, s.kopf, s.k, s.tabellen) if z else []
            except Exception:       # noqa: BLE001 – nur Anzeige
                bs = []
            neu.append(herkunft.position_stufe(bs))
        self.sicherheit = neu
        c = next((i for i, (a, _) in enumerate(self.spalten) if a == "sicherheit"), None)
        if c is not None and self.daten:
            self.dataChanged.emit(self.index(0, c), self.index(len(self.daten) - 1, c))
        return alt != [x["text"] for x in neu]

    def _zusatz_auto(self, p):
        """Automatische Zusatzarbeiten der Position aus den Arbeitsgang-Regeln, z. B. „Strahlen (automatisch)“."""
        tab = getattr(self.s, "tabellen", None) or {}
        if not tab.get("arbeitsgang_regeln") or getattr(self.s, "k", None) is None:
            return ""
        from . import zusatz_regeln
        vorhanden = {e["name"] for e in rechnen.zusatz_liste(p)}
        return "; ".join(f"{a['name']} (automatisch)" for a in
                         zusatz_regeln.automatische(p, getattr(self.s, "kopf", None), self.s.k, tab, vorhanden))

    def name(self, c):
        """Name einer Spalte (Feldname, 'status', 'abweichung' oder 'berechnet:' + Schlüssel)."""
        art, x = self.spalten[c]
        return x.name if art in ("feld",) + EIGENE else ("berechnet:" + x[1] if art == "berechnet" else art)

    def _genauigkeit(self, r):
        """Genauigkeitsklasse der Zeile r (Plan 4.0 R4), gemerkt solange step_merkmale dasselbe Objekt ist."""
        sm = self.daten[r].get("step_merkmale")
        alt = self._genau.get(r)
        if alt is not None and alt[0] is sm:
            return alt[1]
        from . import genauigkeit
        k = genauigkeit.position_klasse(self.daten[r])
        self._genau[r] = (sm, k)
        return k

    def roh(self, r, c):
        art, x = self.spalten[c]
        if art in ("feld", "bohrbild"):
            return self.daten[r].get(x.name)
        if art == "status":
            return self.status[r]
        if art == "zusatz":         # V6: Gewinde und Zusatzarbeiten zusammen, z. B. „4xM6 · Senken; feuerverzinkt“
            p = self.daten[r]
            vorschlag = zusatz_erkennung.kurz(self.vorschlaege[r]) if r < len(getattr(self, "vorschlaege", ())) else ""
            return " · ".join(t for t in ((p.get("gewinde") or "").strip(), rechnen.zusatz_text(p),
                                          self._zusatz_auto(p), vorschlag) if t)
        if art == "zukauf":
            return zukauf.zukauf_text(self.daten[r])
        if art == "arbeitsgaenge":
            return " ".join(e["kuerzel"] for e in self.arbeitsgaenge(r))
        if art == "sicherheit":
            return (self.sicherheit[r]["text"] or None) if r < len(self.sicherheit) else None
        if art == "genauigkeit":
            return self._genauigkeit(r) or None
        if art == "naht":
            return naht.text(self.daten[r], self.k.profile.get(self.daten[r].get("profil_id")))
        if art == "anbau":
            return anbau.kurz(anbau.lesen(self.daten[r].get("anbauteile")))
        if art == "abweichung":
            return schneidweg_abweichung(self.daten[r])
        if art == "ek_blech":
            st = self.blech_ek[r] if r < len(self.blech_ek) else None
            return st["ek"] if st else None
        w = self.werte[r].get(x[1])
        return {True: "ja", False: "nein"}.get(w, w) if isinstance(w, bool) else w

    # Während die Tabelle ihre Spalten und Zeilen einpasst (spaltenbreite.AutoGroesse), fragt Qt jede Zelle mehrfach
    # und mit vielen Rollen ab; das Modell ändert sich dabei nicht. Dann einmal je Zelle und Rolle rechnen
    # (Performance-Plan P6, Frage 6a: Breiten exakt wie bisher).
    _merk = None

    def merken_an(self, an):
        self._merk = {} if an else None

    # Spalten mit Einkaufspreisen: ohne Recht „Einkaufspreise anzeigen“ „–“ und nicht bearbeitbar (M2.1 E,
    # Patrick 27.12.2026). Gerechnet wird unverändert; das Recht wird je Modell einmal gelesen (Anmeldung wechselt
    # nur mit Neustart der Seite).
    _ek_frei = None

    def ek_verborgen(self, spalte):
        art, x = self.spalten[spalte]
        if art != "ek_blech" and not (art == "feld" and getattr(x, "name", None) == "preis_m"):
            return False
        if self._ek_frei is None:
            self._ek_frei = ek_anzeige.sichtbar(self.s.db)
        return not self._ek_frei

    def data(self, index, rolle=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        if self.ek_verborgen(index.column()):
            if rolle == Qt.ItemDataRole.DisplayRole:
                return ek_anzeige.VERBORGEN
            if rolle == Qt.ItemDataRole.ToolTipRole:
                return ek_anzeige.EK_GRUND
            if rolle == Qt.ItemDataRole.EditRole:
                return None
        if self._merk is None:
            return self._anzeige(index, rolle, self._data(index, rolle))
        schl = (index.row(), index.column(), int(rolle))
        if schl not in self._merk:
            self._merk[schl] = self._anzeige(index, rolle, self._data(index, rolle))
        return self._merk[schl]

    # Spalten mit Material-/Profilabmessungen: Anzeige in der einheitlichen kompakten Schreibweise ('QR 40x40x3',
    # masstext, Patrick 25.11.2026); gespeichert bleibt der Wert, wie er ist (Bearbeiten zeigt ihn unverändert)
    MASS_SPALTEN = frozenset(("profil_id", "bezeichnung", "material"))
    # Felder, deren Auswahlliste nicht frei beschreibbar ist: Maschine je Position nur aus den Stammdaten (ein
    # getipptes „lt7“ wäre eine unbekannte Maschine, Fehleranalyse MACH-006 11.12.2026)
    NUR_LISTE = frozenset(("maschine",))

    def _anzeige(self, index, rolle, w):
        if rolle not in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole) or not isinstance(w, str) or not w:
            return w
        art, x = self.spalten[index.column()]
        if art == "feld" and getattr(x, "name", None) in self.MASS_SPALTEN:
            return masstext.text(w)
        return w

    def _data(self, index, rolle):
        s = self.satz.get(index.row())
        if s is None:
            return self._data_zelle(index, rolle)
        # Positionen eines Satzes (Patrick 27.10.2026): getönt, an der ersten fett Name und Anzahl Sätze
        art, x = self.spalten[index.column()]
        if art == "feld" and x.name == "satz" and s.get("bg"):
            # Schweißbaugruppe (Patrick 03.11.2026): grün, an der Baugruppe ⚙ Name und Anzahl
            if rolle == Qt.ItemDataRole.DisplayRole:         # Name steht im Kopfband (04.11.2026, F3a)
                return ""
            if rolle == Qt.ItemDataRole.ForegroundRole:
                return QBrush(stil.farbe(satzgruppen.TEXTE[s["ton"]] if s["erste"] else design.TEXT_GRAU))
            if rolle == Qt.ItemDataRole.FontRole and s["erste"]:
                f = QFont()
                f.setBold(True)
                return f
            if rolle == Qt.ItemDataRole.ToolTipRole:
                return (f"Schweißbaugruppe {s['name']}: {s['teile']} Einzelteil(e)"
                        + (f", {s['saetze']} Stk." if s["saetze"] else "")
                        + (".\nKlick auf ▾/▸ im Zeilenkopf: Einzelteile zu- bzw. aufklappen." if s["teile"] else ".")
                        + self._satz_flaeche_tipp(s["name"]))
        elif art == "feld" and x.name == "satz":
            if rolle == Qt.ItemDataRole.DisplayRole:         # Name steht im Kopfband (04.11.2026, F3a)
                return ""
            if rolle == Qt.ItemDataRole.ForegroundRole:
                return QBrush(stil.farbe(satzgruppen.TEXTE[s["ton"]] if s["erste"] else design.TEXT_GRAU))
            if rolle == Qt.ItemDataRole.FontRole and s["erste"]:
                f = QFont()
                f.setBold(True)
                return f
            if rolle == Qt.ItemDataRole.ToolTipRole:
                return (f"Satz {s['name']}: {s['teile']} Position(en)"
                        + (f", {s['saetze']} {'Satz' if s['saetze'] == 1 else 'Sätze'}" if s["saetze"] else "")
                        + (".\nKlick auf ▾/▸ im Zeilenkopf: Positionen des Satzes zu- bzw. aufklappen."
                           if s["teile"] > 1 else ".") + self._satz_flaeche_tipp(s["name"]))
        w = self._data_zelle(index, rolle)
        if rolle == Qt.ItemDataRole.BackgroundRole and isinstance(w, QBrush) and art != "status" \
                and w.color() in (FARBE_EINGABE, FARBE_BERECHNET):
            return QBrush(satzgruppen.mischen(w.color(), stil.farbe(satzgruppen.FLAECHEN[s["ton"]])))
        return w

    def _satz_flaeche_tipp(self, satz):
        m = self.satz_flaeche.get(satz)
        if not m:
            return ""
        f = satz_flaeche.fehlt_text(m)
        return ("\nPulverbeschichten/Verzinken: " + satz_flaeche.text(m) + (f"\n({f})" if f else "")
                + "\nRechtsklick → Zusatzarbeit für ganzen Satz …")

    def _data_zelle(self, index, rolle):
        art, x = self.spalten[index.column()]
        w = self.roh(index.row(), index.column())
        if art == "ek_blech":
            return self._data_ek_blech(index.row(), rolle)
        if art == "sicherheit":
            x = self.sicherheit[index.row()] if index.row() < len(self.sicherheit) else None
            if rolle == Qt.ItemDataRole.DisplayRole:
                return (x or {}).get("text") or ""
            if rolle == Qt.ItemDataRole.ToolTipRole:
                return (x or {}).get("tipp") or "Alle Bausteine des Preises sicher (oder noch keine Kalkulation)."
            if rolle == Qt.ItemDataRole.ForegroundRole and x and x.get("stufe"):
                from . import herkunft
                return QBrush(stil.farbe(stil.ROT if x["stufe"] == herkunft.UNSICHER else "#B7791F"
                                         if x["stufe"] == herkunft.PRUEFEN else stil.GRUEN))
            if rolle == Qt.ItemDataRole.BackgroundRole:
                return QBrush(FARBE_BERECHNET)
            return None
        if art == "genauigkeit":
            from . import genauigkeit
            if rolle == Qt.ItemDataRole.DisplayRole:
                return w or ""
            if rolle == Qt.ItemDataRole.ToolTipRole:
                t = genauigkeit.position_text(self.daten[index.row()])
                return (f"Genauigkeit {t}\nA analytisch exakt · B numerisch mit Toleranz · C aus STEP-Kanten · "
                        "E unsicher (Grund in Klammern). Nur Information, der Preis ändert sich nicht."
                        if t else "Keine Genauigkeitsklasse (nicht aus dem STEP-Import oder vor 0.9.740 eingelesen).")
            if rolle == Qt.ItemDataRole.ForegroundRole and w == genauigkeit.E:
                return QBrush(stil.farbe(stil.ROT))
            if rolle == Qt.ItemDataRole.TextAlignmentRole:
                return int(Qt.AlignmentFlag.AlignCenter)
            if rolle == Qt.ItemDataRole.BackgroundRole:
                return QBrush(FARBE_BERECHNET)
            return None
        if art == "arbeitsgaenge":
            from .positions_detail import tooltip
            if rolle == Qt.ItemDataRole.UserRole:
                return self.arbeitsgaenge(index.row())
            if rolle == Qt.ItemDataRole.ToolTipRole:
                return tooltip(self.arbeitsgaenge(index.row())) + "\nDoppelklick: Gewinde und Zusatzarbeiten wählen"
            if rolle == Qt.ItemDataRole.BackgroundRole:
                return QBrush(FARBE_BERECHNET)
            return None
        if art == "feld" and x.name == "zeit_manuell":      # Schneidzeit: berechnet, von Hand überschreibbar
            berechnet = self.zeiten[index.row()]
            if rolle == Qt.ItemDataRole.DisplayRole and w is None:
                return _z(berechnet, 1) if berechnet is not None else ""
            if rolle == Qt.ItemDataRole.ToolTipRole:
                return (f"Berechnet: {_z(berechnet, 1)} s je Teil (ohne Einsparung gemeinsamer Schnitte). "
                        if berechnet is not None else "Keine Schneiddaten: Zeit von Hand eintragen. ") + \
                    ("Von Hand eingetragen; leeren = wieder berechnet." if w is not None
                     else "Doppelklick zum Anpassen.")
            if rolle == Qt.ItemDataRole.EditRole and w is None:
                return _z(berechnet, 1) if berechnet is not None else ""
            if rolle == Qt.ItemDataRole.ForegroundRole:
                return QBrush(stil.farbe("#000000" if w is not None else design.TEXT_GRAU))
            if rolle == Qt.ItemDataRole.FontRole and w is not None:
                f = QFont()
                f.setBold(True)
                return f
        if art == "feld" and x.name == "prog_zeit":         # Programmierzeit: berechnet, von Hand überschreibbar
            berechnet = self.prog_zeiten[index.row()] if index.row() < len(self.prog_zeiten) else None
            if rolle in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole) and w is None:
                return _z(berechnet, 1) if berechnet is not None else ""
            if rolle == Qt.ItemDataRole.ToolTipRole:
                n = rechnen.konturen_anzahl(self.daten[index.row()])
                return ((f"Berechnet: {_z(berechnet, 1)} min = Grundzeit je Position + Zeit je Innenkontur × {n} "
                         "Innenkontur(en) (Kalkulation des Angebots). " if berechnet is not None
                         else "Verschicktes Angebot: Betrag je Position festgeschrieben. ")
                        + ("Von Hand eingetragen; leeren = wieder berechnet." if w is not None
                           else "Doppelklick zum Anpassen."))
            if rolle == Qt.ItemDataRole.ForegroundRole:
                return QBrush(stil.farbe("#000000" if w is not None else design.TEXT_GRAU))
            if rolle == Qt.ItemDataRole.FontRole and w is not None:
                f = QFont()
                f.setBold(True)
                return f
        if art == "feld" and x.name == "maschine":          # MACH-006: wirksame Maschine der Position
            p = self.daten[index.row()]
            kopf_m = self.s.kopf.get("maschine") or ""
            laser = not kein_laserteil(p) and not alternativen.ist_alternative(p)
            abw = rechnen.maschine_abweichend(p, self.s.kopf)
            if rolle == Qt.ItemDataRole.DisplayRole and not w and laser:
                return kopf_m           # nur Anzeige: leer = Maschine des Angebotskopfs, gespeichert bleibt leer
            if rolle == Qt.ItemDataRole.ToolTipRole:
                if not laser:
                    return "Keine Rohrlaser-Position: keine Maschine (Zukaufteil, Schweißbaugruppe oder Alternative)."
                if abw and abw not in self.k.maschinen:
                    return f"Maschine {abw} ist nicht in den Stammdaten: Position wird nicht eingeplant (FEHLER)."
                if abw:
                    return (f"Läuft auf {abw} statt {kopf_m} (Angebotskopf): eigene Stangen, Schneiddaten, "
                            "Maschinengrenzen und Stundensätze dieser Maschine, Rüsten Maschine einmal mehr. "
                            "Leeren = wieder Maschine des Angebotskopfs.")
                return (f"Maschine des Angebotskopfs ({kopf_m}). Eine andere Maschine wählen, wenn nur diese "
                        "Position dort laufen soll (nicht „Maschinen vergleichen“: das stellt das ganze Angebot um).")
            if rolle == Qt.ItemDataRole.ForegroundRole:
                return QBrush(stil.farbe(design.ROT if abw and abw not in self.k.maschinen else
                                         design.TEXT if abw else design.TEXT_GRAU))
            if rolle == Qt.ItemDataRole.FontRole and abw:
                f = QFont()
                f.setBold(True)
                return f
        if art == "feld" and x.name == "preis_m":           # Meterpreis: berechnet, von Hand überschreibbar
            berechnet, wirksam, fehlt = self.meterpreise[index.row()]
            eigen = rechnen._n(w) > 0
            # Preis von Hand einer anderen Position derselben Stangengruppe gilt für alle Stangen der Gruppe
            fremd = not eigen and wirksam is not None and berechnet is not None and abs(wirksam - berechnet) > 0.005
            anzeige = wirksam if fremd else berechnet
            if rolle in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole) and not eigen:
                return _z(anzeige, 2) if anzeige is not None else ""
            if rolle == Qt.ItemDataRole.ToolTipRole:
                if kein_laserteil(self.daten[index.row()]):
                    return "Zukaufteil bzw. Schweißbaugruppe: kein Materialpreis je m."
                t = (f"Berechnet: {_z(berechnet, 2)} €/m (Lieferlänge, Preise bzw. Tonnenpreis, mit Aufpreis der "
                     "Oberfläche). " if berechnet is not None else "Kein berechneter Meterpreis: Preis von Hand "
                                                                    "eintragen. ")
                if fehlt and berechnet is not None:
                    t += f"Achtung: {fehlt}. "
                h = rechnen.preis_herkunft(self.daten[index.row()], self.s.kopf, self.s.k, self.s.tabellen)
                if h:
                    t += h + ". "
                if eigen:
                    return t + ("Von Hand eingetragen, gilt für alle Positionen mit gleichem Profil, Werkstoff, "
                                "Oberfläche und Stangenlänge; leeren = wieder berechnet.")
                if fremd:
                    return t + (f"Es gilt {_z(wirksam, 2)} €/m, von Hand bei einer anderen Position mit gleichem "
                                "Profil, Werkstoff, Oberfläche und Stangenlänge eingetragen.")
                return t + "Doppelklick zum Anpassen (günstiger oder teurer)."
            if rolle == Qt.ItemDataRole.ForegroundRole:
                return QBrush(stil.farbe("#000000" if eigen else design.TEXT_GRAU))
            if rolle == Qt.ItemDataRole.FontRole and (eigen or fremd):
                f = QFont()
                f.setBold(eigen)
                f.setItalic(fremd)
                return f
        if rolle == Qt.ItemDataRole.ToolTipRole and art == "status" and status_ziel(w):
            return f"{w}\nDoppelklick: {status_ziel(w)[1]}"
        if rolle == Qt.ItemDataRole.ToolTipRole and art == "feld" and (x.name in RECHNER_SPALTEN or x.name == "artikel"):
            p = self.daten[index.row()]
            text = wert_als_text(x, w)
            if x.name == "artikel" and p.get("id") in self.mit_netz:
                return (text + "\n" if text else "") + "Doppelklick aufs Bild: " + \
                    ("Blech-Editor" if blech.lesen(p.get("technik")) else "Schneidweg-Rechner") + \
                    " · Doppelklick auf die Nummer: 3D-Ansicht · Tippen oder F2: Artikelnummer ändern"
            if x.name == "artikel" and self.vorschau(index.row()):
                return (text + "\n" if text else "") + "Doppelklick aufs Bild: " + \
                    ("Blech-Editor" if blech.lesen(p.get("technik")) else "Schneidweg-Rechner") + \
                    " · Doppelklick auf die Nummer: 3D-Ansicht (aus den Eingaben) · Tippen oder F2: Artikelnummer ändern"
            if x.name in RECHNER_SPALTEN and not kein_laserteil(p) and p.get("profil_id") in self.k.profile:
                return (text + "\n" if text else "") + "Doppelklick: Schneidweg-Rechner · Tippen oder F2: Wert eintragen"
        if rolle == Qt.ItemDataRole.DisplayRole and art == "status":
            # nur das Symbol, ganzer Text im Tooltip (Patrick 04.11.2026: Spalte schmal; Farbe und Symbol zeigen
            # Fehler, Warnung, Hinweis); ohne Symbol bleibt der Kurztext
            return "" if str(w or "").strip() == "OK" or stil.status_symbol(w) is not None else satzgruppen.kurz(w)
        if rolle == Qt.ItemDataRole.ToolTipRole and art == "status" and str(w or "").strip() == "OK":
            return "OK: alle Angaben vollständig"
        if rolle in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            if art == "bohrbild" and rolle == Qt.ItemDataRole.ToolTipRole:
                return (wert_als_text(x, w) + "\n" if w not in (None, "") else "") + \
                    "Doppelklick: Bohrungen prüfen (Gewinde, Senkungen, Flowdrill bestätigen oder ablehnen)"
            if art == "feld" and x.name == "pos":       # Alternativen der Position (C-2026-007): „10 +A,B“
                ka = getattr(self.s, "alt_kennungen", {}).get(self.daten[index.row()].get("id"))
                if ka:
                    if rolle == Qt.ItemDataRole.ToolTipRole:
                        return (f"Alternativen: {', '.join(wert_als_text(x, w) + k for k, _ in ka)} – eigene "
                                "Kalkulation, nicht in der Angebotssumme. Rechtsklick → Alternativen")
                    return f"{wert_als_text(x, w)} +{','.join(k for k, _ in ka)}"
            if art in ("feld", "bohrbild"):
                return wert_als_text(x, w)
            if art == "berechnet":
                return _z(w, x[2]) if x[2] is not None else ("" if w is None else str(w))
            if art == "abweichung":
                if rolle == Qt.ItemDataRole.ToolTipRole:
                    return ("Schneidweg von Hand geändert: eingetragen minus Summe aus Anfangsschnitt, Endschnitt und "
                            "Innenkonturen laut STEP." if w is not None else "Schneidweg wie aus STEP gemessen.")
                return _z(w, 1) if w is not None else ""
            if art == "zusatz" and rolle == Qt.ItemDataRole.ToolTipRole:
                vs = self.vorschlaege[index.row()] if index.row() < len(getattr(self, "vorschlaege", ())) else ()
                return (w + "\n" if w else "") + "".join(
                    f"Vorschlag {v['name']} ({v['herkunft']}) – noch nicht gerechnet\n" for v in vs) + \
                    "Doppelklick: Gewinde und Zusatzarbeiten wählen" + \
                    (" · ✓ rechts in der Zelle: Vorschläge übernehmen, ✗: ablehnen · gelber Knopf oben: je "
                     "Zusatzarbeit für alle Teile" if vs else "")
            if art == "zukauf" and rolle == Qt.ItemDataRole.ToolTipRole:
                return (w + "\n" if w else "") + "Doppelklick: Zukaufteile wählen"
            if art == "anbau" and rolle == Qt.ItemDataRole.ToolTipRole:
                return (w + "\n" if w else "") + "Doppelklick: Anbauteile prüfen (aufgeschweißte Teile, nur Gravur)"
            if art == "naht" and rolle == Qt.ItemDataRole.ToolTipRole:
                return (w + "\n" if w else "Keine Vorgabe: frei drehbar\n") + \
                    "Doppelklick: Schweißnaht am Querschnitt wählen (Blick von Ende A, 0° oben, 90° rechts)"
            return w
        if rolle == Qt.ItemDataRole.EditRole and art == "feld":
            return wert_als_text(x, w, bearbeiten=True)
        if rolle == Qt.ItemDataRole.DecorationRole and art == "status":
            return stil.status_symbol(w)
        if rolle == Qt.ItemDataRole.DecorationRole and art == "feld" and x.name == "artikel":
            return self.vorschau(index.row())
        if rolle == Qt.ItemDataRole.UserRole:
            return w
        if rolle == Qt.ItemDataRole.TextAlignmentRole and (art == "berechnet" and x[2] is not None or art == "abweichung"
                                              or art == "feld" and x.art in ("zahl", "ganz")):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if rolle == Qt.ItemDataRole.BackgroundRole:
            if art == "status":
                return QBrush(_farbe_status(w) or (stil.farbe(design.GELB_FLAECHE) if str(w).startswith("HINWEIS") else FARBE_BERECHNET))
            if art == "abweichung" and w is not None:
                return QBrush(stil.farbe(design.GELB_FLAECHE))
            if art == "zusatz" and index.row() < len(getattr(self, "vorschlaege", ())) and self.vorschlaege[index.row()]:
                return QBrush(stil.farbe(design.GELB_FLAECHE))      # gelb: Vorschlag offen, wird noch nicht gerechnet
            return QBrush(FARBE_EINGABE if art in ("feld",) + EIGENE else FARBE_BERECHNET)
        if rolle == Qt.ItemDataRole.ForegroundRole and art == "status":
            return QBrush(stil.farbe({"FEHLER": "#8C1D18", "WARNUNG": design.GELB_TEXT}.get(str(w).split(":")[0], design.TEXT)))
        return None

    def _data_ek_blech(self, r, rolle):
        """Spalte „EK Blech“: Richtpreis grau, Angebotspreis des Lieferanten fett schwarz; leer bei anderen Teilen."""
        st = self.blech_ek[r] if r < len(self.blech_ek) else None
        if st is None:
            return None
        if rolle in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            return blech_preis.text(st)
        if rolle == Qt.ItemDataRole.ToolTipRole:
            return blech_preis.tooltip(st)
        if rolle == Qt.ItemDataRole.ForegroundRole:
            return QBrush(stil.farbe("#000000" if st["angebot"] else design.TEXT_GRAU))
        if rolle == Qt.ItemDataRole.FontRole and st["angebot"]:
            f = QFont()
            f.setBold(True)
            return f
        if rolle == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if rolle == Qt.ItemDataRole.BackgroundRole:
            return QBrush(FARBE_EINGABE)
        if rolle == Qt.ItemDataRole.UserRole:
            return st["ek"]
        return None

    def flags(self, index):
        f = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if self.ek_verborgen(index.column()):
            return f
        art = self.spalten[index.column()][0]
        if art == "feld" and not (self.s.kopf or {}).get("fremd"):
            f |= Qt.ItemIsEditable
        if art == "ek_blech" and index.row() < len(self.blech_ek) and self.blech_ek[index.row()] is not None \
                and not (self.s.kopf or {}).get("fremd"):
            f |= Qt.ItemIsEditable
        return f

    def setData(self, index, text, rolle=Qt.ItemDataRole.EditRole):
        if rolle != Qt.ItemDataRole.EditRole or not index.isValid():
            return False
        art, f = self.spalten[index.column()]
        if art == "ek_blech":
            st = self.blech_ek[index.row()] if index.row() < len(self.blech_ek) else None
            try:
                wert = zahl_aus_text(text) if str(text or "").strip() else None
            except ValueError as e:
                self.s.f.meldung(str(e), fehler=True)
                return False
            if wert is not None and wert <= 0:
                wert = None
            if st is None or (wert is not None and st["ek"] is not None and abs(wert - st["ek"]) < 0.005) \
                    or (wert is None and not st["angebot"]):
                return False            # unverändert bestätigt bzw. Richtpreis gilt schon
            QTimer.singleShot(0, self, lambda r=index.row(), w=wert: self.s.blech_preis_setzen(r, w))
            return True
        if art != "feld":
            return False
        p = self.daten[index.row()]
        try:
            wert = wert_aus_text(f, text)
        except ValueError as e:
            self.s.f.meldung(str(e), fehler=True)
            return False
        if f.name == "profil_id" and wert and wert not in self.k.profile:   # andere Schreibweise ('qr 40 x 40 x 3')
            wert = masstext.finde(wert, self.k.profile) or wert             # = vorhandenes Profil, nicht neu anlegen
        if wert == p.get(f.name):
            return False
        if f.name == "zeit_manuell" and p.get(f.name) is None and wert is not None \
                and self.zeiten[index.row()] is not None and abs(wert - round(self.zeiten[index.row()], 1)) < 0.05:
            return False                # berechnete Zeit unverändert bestätigt: bleibt berechnet
        if f.name == "prog_zeit" and p.get(f.name) is None and wert is not None \
                and self.prog_zeiten[index.row()] is not None \
                and abs(wert - round(self.prog_zeiten[index.row()], 1)) < 0.05:
            return False                # berechnete Programmierzeit unverändert bestätigt: bleibt berechnet
        if f.name == "preis_m":
            if wert is not None and wert <= 0:
                wert = None             # 0 = kein Preis von Hand
            berechnet = self.meterpreise[index.row()][0]
            if wert is not None and rechnen._n(p.get(f.name)) <= 0 and berechnet is not None \
                    and abs(wert - round(berechnet, 2)) < 0.005:
                return False            # berechneter Meterpreis unverändert bestätigt: bleibt berechnet
            if wert == p.get(f.name):
                return False
        if not self.s.position_speichern(p, f, wert):
            return False
        if f.name == "werkstoff_id" and p.get("profil_id"):     # aus Nacharbeit lernen (Paket D, E5)
            from . import nacharbeit
            nacharbeit.anbieten(self.s, "werkstoff", wert)
        if f.name in ("konturen", "kontur_grenzen"):     # Konturliste geändert: beim Neuladen neu einteilen
            self.s.db.position_aendern(p["id"], "kontur_grenzen", None)
        neu = self.s.profil_gewechselt(dict(p, profil_id=wert)) if f.name == "profil_id" else None
        if f.name in ("stueck", "je_satz"):     # Satz (Patrick 31.10.2026): Stückzahl und Stück je Satz passen zusammen
            neu = self.s.satz_nachziehen(p, f.name, wert)
        self.s.f.meldung(f"{f.titel} gespeichert." + (f" {neu}" if neu else ""))
        self.geaendert.emit()
        if f.name == "profil_id" and wert and wert not in self.k.profile:     # Abmessung fehlt: anlegen anbieten
            QTimer.singleShot(0, self, lambda: self._abmessung_anbieten(p["id"], wert, index.column()))
        return True

    def _abmessung_anbieten(self, pos_id, text, spalte):
        """Profilspalte: getippte Abmessung fehlt in den Stammdaten -> Menü an der Zelle; angelegt mit anderer
        Profil-ID (z. B. 'QR 50x4' -> 'QR 50x50x4') bekommt die Position die neue ID."""
        ansicht = self.s.pos_ansicht
        zeile = next((i for i, x in enumerate(self.daten) if x.get("id") == pos_id), None)
        index = self.index(zeile, spalte) if zeile is not None else QModelIndex()
        vi = ansicht.model().mapFromSource(index) if hasattr(ansicht.model(), "mapFromSource") else index
        r = ansicht.visualRect(vi)

        def weiter(pid):
            if pid != text:
                self.s.db.position_aendern(pos_id, "profil_id", pid)
            self.s.neu_laden()
        m = self.s.abmessung_neu_anbieten(text, None, weiter)
        if m is not None and r.isValid():
            m.move(ansicht.viewport().mapToGlobal(r.bottomLeft()))


# ------------------------------------------------------------------ Stangenbild
class Stangenbild(QWidget):
    """Je Stangenmuster ein maßstäblicher Balken: Endbeschnitt grau, Teile farbig mit Pos. und Länge,
    dicke Linie = Schnitt, Rest hellgrau, Greiferrest rot. Schweißnaht als roter Strich auf jedem Teil, im Kopf je
    Stange Querschnitt mit Nahtlage (roter Punkt) und gedrehte Teile; Gehrungen ineinander: grüne Schnittkanten,
    Ersparnis einmal je Stange. Seit 24.11.2026 (Nesting-Arbeitsplatz 2.0) mit der gemeinsamen Zeichnung
    stangen_ansicht.stange_zeichnen: gemeinsamer Schnitt als blaues Dreieck, Schnittfugen, Rest grün (verwertbar) bzw.
    rot schraffiert (rest_regel), Maßkette und Lineal unter jeder Stange; Strg + Mausrad zoomt."""
    ZEILE = 104
    LEGENDE = 20
    GRUEN = design.GRUEN
    doppelklick = Signal(str)       # Bezug (ref) des Teils unter der Maus
    klick = Signal(str)             # Bezug (ref) des angeklickten Teils (Abmessungs-Fenster: Zeile der Teileliste)
    nesting = Signal(int)           # Stangennummer: im Nesting-Arbeitsplatz öffnen (Rechtsklick, Nesting 2.0)

    def __init__(self):
        super().__init__()
        self.muster, self.farben, self.flaechen = [], {}, []
        self.markiert = None        # Bezug (ref) der hervorgehobenen Teile
        self.rest_regel = None      # rest_regel(Stange) -> True verwertbar / False Verschnitt / None unbekannt
        self.nesting_an = False     # Rechtsklick-Menü „im Nesting-Arbeitsplatz bearbeiten“ (nur im Angebot)
        self.zoom = 1.0
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip("Doppelklick auf ein Teil: zur Position")

    def teil_bei(self, punkt):
        """Bezug (ref) des Teils an der Stelle punkt, sonst None."""
        t = self._teil_bei(punkt)
        return t["ref"] if t else None

    def _teil_bei(self, punkt):
        return next((t for r, t in self.flaechen if r.contains(QPointF(punkt))), None)

    def mouseDoubleClickEvent(self, ereignis):
        ref = self.teil_bei(ereignis.position() if hasattr(ereignis, "position") else ereignis.pos())
        if ref:
            self.doppelklick.emit(ref)

    def mousePressEvent(self, ereignis):
        ref = self.teil_bei(ereignis.position() if hasattr(ereignis, "position") else ereignis.pos())
        if ref:
            self.klick.emit(ref)
        super().mousePressEvent(ereignis)

    def muster_bei(self, y):
        """Index des Stangenmusters an der Höhe y [px] oder None."""
        y0 = self.muster_y(0)
        i = int((y - y0) // self.ZEILE) if y >= y0 else -1
        return i if 0 <= i < len(self.muster) else None

    def contextMenuEvent(self, ereignis):
        """Rechtsklick auf eine Stange: „Im Nesting-Arbeitsplatz bearbeiten“ (Teile ziehen, von Hand verschachteln)."""
        from PySide6.QtWidgets import QMenu
        i = self.muster_bei(ereignis.pos().y())
        if i is None or not self.nesting_an:
            return
        nr = self.muster[i][1][0]
        menue = QMenu(self)
        aktion = menue.addAction(f"Stange {nr} im Nesting-Arbeitsplatz bearbeiten …")
        if menue.exec(ereignis.globalPos()) is aktion:
            self.nesting.emit(nr)

    def markieren(self, ref):
        """Teile mit dem Bezug ref hervorheben (None = keins)."""
        self.markiert = ref
        self.update()

    def wheelEvent(self, ereignis):
        """Strg + Mausrad: waagerecht zoomen (Breite wächst, der Rollbereich verschiebt), sonst blättern."""
        if not ereignis.modifiers() & Qt.ControlModifier:
            return super().wheelEvent(ereignis)
        self.zoom = max(1.0, min(20.0, self.zoom * (1.25 if ereignis.angleDelta().y() > 0 else 0.8)))
        basis = self.parentWidget().width() if self.parentWidget() is not None else self.width()
        self.setMinimumWidth(int(basis * self.zoom) if self.zoom > 1.0 else 0)
        self.update()
        ereignis.accept()

    def muster_y(self, i):
        """Obere Kante des i-ten Stangenmusters [px] (zum Hinscrollen)."""
        return 10 + (self.LEGENDE if self._legende() else 0) + self.ZEILE * i

    def event(self, ereignis):
        if ereignis.type() == QEvent.ToolTip:
            t = self._teil_bei(ereignis.pos())
            QToolTip.showText(ereignis.globalPos(), self.tipp(t) if t else self.toolTip(), self)
            return True
        return super().event(ereignis)

    @staticmethod
    def tipp(t):
        """Tooltip eines Teils: Pos., Länge, Naht, Drehung, Trennung zum Vorgänger, Ersparnis."""
        zeilen = [f"Pos. {t['pos'] if t['pos'] is not None else t['artikel']} · {_z(t['laenge'], 1)} mm"]
        _, text = rechnen.teil_zeichen(t)
        zeilen.append(text or "Keine Nahtvorgabe, nicht gedreht")
        if t.get("trennung"):
            zeilen.append(f"Zum Vorgänger: {t['trennung']}")
        if t.get("eingespart_mm"):
            zeilen.append(f"Gemeinsamer Schnitt: {_z(t['eingespart_mm'], 1)} mm Schneidweg gespart")
        zeilen.append("Doppelklick: zur Position")
        return "\n".join(zeilen)

    def _legende(self):
        return any(rechnen.gehrung_gespart(s) > 0 or rechnen.stange_zeichen(s)[2] for s, _ in self.muster)

    def setzen(self, ergebnis, farben=None):
        """farben = {ref: Farbe} von außen (Stangen-Detail: dieselben Farben wie in der Übersicht), sonst je Position
        in der Reihenfolge des ersten Auftretens."""
        self.muster = rechnen.stangenmuster(ergebnis)
        if farben is None:
            from .stangen_ansicht import teil_farben
            farben = teil_farben([s for s, _ in self.muster])
        self.farben = {r: QColor(f) for r, f in farben.items()}
        hoehe = 20 + self.ZEILE * len(self.muster) + (self.LEGENDE if self._legende() else 0)
        self.setMinimumHeight(max(60, hoehe))
        self.update()

    def _symbol(self, p, q, lage, x, y):
        """Querschnitt (Blick von Ende A) mit rotem Punkt an der Naht, Kantenlänge 12 px ab (x, y) oben links."""
        b, h = rechnen.symbol_masse(q)
        g = 12
        mx, my = x + g / 2, y + g / 2
        r = QRectF(mx - b * g / 2, my - h * g / 2, b * g, h * g)
        p.setPen(QPen(stil.farbe("#404040"), 1.2))
        p.setBrush(Qt.NoBrush)
        p.setRenderHint(QPainter.Antialiasing, True)
        if q and q[0] == "Kasten":
            p.drawRect(r)
        else:
            p.drawEllipse(r)
        if lage is not None:
            nx, ny = rechnen.naht_punkt(q, lage)
            p.setPen(Qt.NoPen)
            p.setBrush(stil.farbe(design.Z_ROT))
            p.drawEllipse(QPointF(mx + nx * g, my - ny * g), 2.6, 2.6)
            p.setBrush(Qt.NoBrush)
        p.setRenderHint(QPainter.Antialiasing, False)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, False)
        if not self.muster:
            p.drawText(self.rect(), Qt.AlignCenter, "Noch nicht optimiert.")
            return
        x0, breite = 10, max(200, self.width() - 20)
        self.flaechen = []
        klein = QFont(self.font())
        klein.setPointSizeF(max(7.0, klein.pointSizeF() - 1.5))
        fett = QFont(self.font())
        fett.setBold(True)
        y = 10
        if self._legende():
            p.setFont(klein)
            p.setPen(stil.farbe("#404040"))
            p.drawText(x0, y, breite, 16, Qt.AlignLeft | Qt.AlignVCenter,
                       "Roter Strich = Schweißnaht (gestrichelt: hinten liegend); hinter dem Stangentitel der "
                       "Querschnitt von Ende A mit rotem Punkt an der Naht.  Grün = Gehrungen ineinandergelegt; die "
                       "Ersparnis ist in Rest und Ausnutzung schon enthalten.")
            y += self.LEGENDE
        for s, nummern in self.muster:
            p.setPen(stil.farbe(design.Z_SCHWARZ))
            p.setFont(fett)
            anz = len(nummern)
            nr_text = ", ".join(map(str, nummern)) if anz <= 6 else f"{nummern[0]}–{nummern[-1]}"
            kopf = (f"{anz} × Stange {nr_text}: {s['profil']}  {rechnen.material_text(s['werkstoff'], s.get('oberflaeche'))}  {_z(s['stange'], 0)} mm")
            if any(t.get("ansicht") == "von oben" for t in s["teile"]):
                kopf += "  (Ansicht von oben)"
            p.drawText(x0, y + 12, kopf)
            lage, q, zeichen = rechnen.stange_zeichen(s)
            if zeichen:                     # Naht und Drehung einmal je Stange
                xs = x0 + p.fontMetrics().horizontalAdvance(kopf) + 12
                self._symbol(p, q, lage, xs, y + 2)
                p.setFont(klein)
                p.setPen(stil.farbe(design.Z_SCHWARZ))
                p.drawText(QRectF(xs + 17, y, 400, 16), Qt.AlignLeft | Qt.AlignVCenter, zeichen)
            summe = sum(t["laenge"] for t in s["teile"])
            rest = s["stange"] - s["end"] - summe - s["verlust"]
            gespart = rechnen.gehrung_gespart(s)
            p.setFont(klein)
            p.setPen(stil.farbe(design.Z_SCHWARZ))
            werte = f"{len(s['teile'])} Teile · Rest {_z(rest, 1)} mm · Ausnutzung {_z(100 * summe / s['stange'], 1)} %"
            p.drawText(x0 + breite - 330, y, 330, 16, Qt.AlignRight | Qt.AlignVCenter, werte)
            if gespart > 0:                 # Ersparnis einmal je Stange, links neben Rest und Ausnutzung
                p.setPen(QColor(self.GRUEN))
                rechts = x0 + breite - p.fontMetrics().horizontalAdvance(werte) - 12
                p.drawText(QRectF(rechts - 300, y, 300, 16), Qt.AlignRight | Qt.AlignVCenter,
                           f"Gehrungen ineinander: {_z(gespart, 1)} mm gespart ·")
            m = breite / s["stange"]
            yb, hb = y + 20, 34
            # gemeinsame Zeichnung mit dem Nesting-Arbeitsplatz (Patrick 24.11.2026): Gehrungen, ineinander,
            # gemeinsame Schnitte, Schnittfugen, Naht, Rest/Verschnitt, Maßkette und Lineal
            from .stangen_ansicht import stange_zeichnen
            regel = self.rest_regel(s) if self.rest_regel is not None else None
            for r, t, _ in stange_zeichnen(p, s, x0, yb, hb, m, self.farben, self.markiert, regel, schrift=self.font()):
                self.flaechen.append((QRectF(r), t))
            y += self.ZEILE
        p.end()


def laengen_html(erg, kopf, positionen, k, tabellen, einst, nur=None):
    """Vergleich der Lieferlängen je Gruppe als HTML: Kennzahlen je Variante, Empfehlung mit Begründung und Links
    zum Übernehmen (laenge:<Gruppe>:<Länge>, 0 = Stangenlänge des Angebots). nur = Indizes der Gruppen, die
    gezeigt werden (Abmessungs-Fenster), None = alle."""
    if not erg:
        return "<i>Noch nicht optimiert.</i>"
    if not erg.get("laengen") and not rechnen.laengen_vergleichen(einst):
        return ("Der Vergleich mit anderen Lieferlängen (z. B. 12 m) ist ausgeschaltet: Einstellungen → Vorgaben → "
                "Lieferlängen, „beim Optimieren andere Lieferlängen vergleichen“ = ja. Ist die Stangenlänge des "
                "Angebots für ein Profil nicht lieferbar, wird trotzdem mit einer lieferbaren Länge geplant.")
    if not erg.get("laengen"):
        return ("Für die Profile dieses Angebots gibt es keine weitere Lieferlänge: verglichen wird, was unter "
                "Einstellungen → Lieferlängen steht, und ohne Eintrag Profile über dem Hüllkreis-Ø aus den "
                "Einstellungen (Vorgabe 70 mm) mit 12 m. Kleinere Profile ohne Eintrag werden nie mit 12 m geplant.")
    zeilen = [("Benötigte Stangen", lambda v: _z(v["lieferstangen"], 0)),
              ("Beladungen der Maschine (Stangen)", lambda v: _z(v["werkstuecke"], 0)),
              ("Zuschnitte beim Lieferanten", lambda v: _z(v["zuschnitte"], 0) if v["zuschnitt"] else "–"),
              ("Stangenlängen nach Zuschnitt [mm]", lambda v: ", ".join(_z(l, 0) for l in v["werkstueck_laengen"]) or "–"),
              ("Materiallänge [m]", lambda v: _z(v["material_mm"] / 1000, 1)),
              ("Materialkosten [€]", lambda v: _z(v["material"])),
              ("Stangenwechsel / je Beladung [€]", lambda v: _z(v["werkstueck_kosten"])),
              ("Zuschnittkosten [€]", lambda v: _z(v["zuschnitt_kosten"]) if v["zuschnitt"] else "–"),
              ("Handhabung lange Stangen [€]", lambda v: _z(v["handling_kosten"]) if v.get("handling_kosten") else "–"),
              ("Reststückwert [€]", lambda v: (f"− {_z(v['rest_wert'])} ({_z(v['rest_verwertbar_mm'] / 1000, 1)} m "
                                                "verwertbar)") if v.get("rest_wert") else
               ("nicht angerechnet (nur mit Lager und Reststücken)" if not rechnen.reste_an(einst) else "–")),
              ("<b>Gesamtkosten [€]</b>", lambda v: f"<b>{_z(v['gesamt'])}</b>"),
              ("Verschnitt [mm]", lambda v: _z(v["verschnitt_mm"], 0)),
              ("Verschnitt [%]", lambda v: _z(100 * v["verschnitt_anteil"], 1)),
              ("Angaben fehlen", lambda v: ", ".join(v["fehlt"]) or "–")]
    farbe = {rechnen.LAENGE_ALTERNATIVE: design.GRUEN, rechnen.LAENGE_NUR_ALTERNATIVE: design.GRUEN,
             rechnen.LAENGE_ANGABEN_FEHLEN: design.ORANGE}
    teile = []
    for i, vg in enumerate(erg["laengen"]):
        if nur is not None and i not in nur:
            continue
        b = rechnen.laengen_bewerten(vg, kopf, positionen, k, tabellen, einst)
        geplant = vg.get("gewaehlt") or vg["stange"]
        kopfz = "".join(f"<th align='right'>{rechnen.m_text(v['laenge'])}-m-Variante"
                        + (" (geplant)" if v["laenge"] == geplant else "") + "</th>" for v in b["varianten"])
        if not vg["basis_lieferbar"]:
            kopfz = f"<th align='right'>{rechnen.m_text(vg['stange'])} m: nicht lieferbar</th>" + kopfz
        html = [f"<p><b>{vg['profil']} · {rechnen.material_text(vg['werkstoff'], vg.get('oberflaeche'))}</b> "
                f"(Stangenlänge des Angebots {_z(vg['stange'], 0)} mm, max. Beladelänge "
                f"{_z(vg.get('max_werkstueck'), 0) if vg.get('max_werkstueck') else '–'} mm)"
                + ("<br><i>12 m ohne Eintrag in Lieferlängen angenommen (Hüllkreis-Ø über der Grenze in den "
                   "Einstellungen), Preis wie unter Preise.</i>" if vg.get("automatisch") else "") + "</p>",
                "<table border='1' cellspacing='0' cellpadding='3'><tr><th align='left'>Kennzahl</th>" + kopfz + "</tr>"]
        for n, (titel, f) in enumerate(zeilen):
            # nicht ausführbare Variante: Grund in der ersten Zeile, sonst leer
            wert = lambda v: f(v) if not v["fehler"] else ("nicht ausführbar: " + v["fehler"] if n == 0 else "")
            zellen = "".join(f"<td align='right'>{wert(v)}</td>" for v in b["varianten"])
            if not vg["basis_lieferbar"]:
                zellen = "<td></td>" + zellen
            html.append(f"<tr><td>{titel}</td>{zellen}</tr>")
        html.append("</table>")
        vk = b.get("vergleich")
        if vk:          # Kurzvergleich wie im Auftrag 24.11.2026 (Rohre, Material, Verschnitt, Gesamtkosten)
            lb, l12 = rechnen.m_text(vk["basis_laenge"]), rechnen.m_text(vk["laenge"])
            html.append(
                "<p><b>Materialoptimierung:</b><br>"
                f"{lb}-m-Material: {vk['basis_rohre']} {'Rohr' if vk['basis_rohre'] == 1 else 'Rohre'} · "
                f"{l12}-m-Material" + (" (Zuschnitt)" if vk["zuschnitt"] else "")
                + f": {vk['rohre']} {'Rohr' if vk['rohre'] == 1 else 'Rohre'}<br>"
                f"Materialeinsparung: {_z(vk['material_ersparnis'])} € · Verschnitteinsparung: "
                f"{_z(100 * vk['verschnitt_ersparnis'], 1)} %-Punkte · Gesamtkosteneinsparung: "
                f"{_z(vk['gesamt_ersparnis'])} €"
                + (f" ({_z(vk['je_teil'], 3)} € je Teil)" if vk.get("je_teil") is not None else "")
                + f"<br><b>Empfehlung: {l12 + '-m-Material verwenden' if vk['lohnt'] else lb + '-m-Material verwenden'}"
                  "</b></p>")
        html.append(f"<p><span style='color:{farbe.get(b['empfehlung'], design.Z_SCHWARZ)}'><b>{b['titel']}</b></span><br>"
                    f"{b['begruendung']}</p>")
        mi = b.get("mischung")
        if mi:      # Vorschlag Mischen: nur zum Ansehen, der Schnittplan bleibt (Patrick 28.10.2026)
            statt = " bzw. ".join(f"{_z(x)} € mit nur {rechnen.m_text(l)} m" for x, l in
                                  ((mi["statt_basis"], vg["stange"]), (mi["statt_lang"], mi["laenge"])) if x is not None)
            html.append(f"<p><span style='color:#1E5BA8'><b>Vorschlag Mischen: {mi['text']}</b></span><br>"
                        f"Die am schlechtesten belegten {rechnen.m_text(mi['laenge'])}-m-Stangen werden durch "
                        f"{rechnen.m_text(vg['stange'])}-m-Stangen ersetzt: {_z(mi['gesamt'])} € statt {statt} "
                        f"(spart {_z(mi['ersparnis'])} €, Materiallänge {_z(mi['mischung']['material_mm'] / 1000, 1)} m, "
                        f"{_z(mi['mischung']['werkstuecke'], 0)} Beladungen"
                        + (f", Angaben fehlen: {', '.join(mi['fehlt'])}" if mi["fehlt"] else "")
                        + f"). <a href='mischung:{i}:{mi['laenge']}'>Stangenbelegung ansehen …</a> <i>Nur ein "
                        "Vorschlag zum Ansehen – der Schnittplan wird dadurch nicht geändert.</i></p>")
        links = [f"<a href='laenge:{i}:{v['laenge']}'>{rechnen.m_text(v['laenge'])}-m-Stangen übernehmen</a>"
                 for v in b["varianten"] if v["laenge"] != geplant and v["laenge"] != vg["stange"] and not v["fehler"]]
        if geplant != vg["stange"] and vg["basis_lieferbar"]:
            links.append(f"<a href='laenge:{i}:0'>wieder {rechnen.m_text(vg['stange'])}-m-Stangen verwenden</a>")
        if links:
            hand = vg["schluessel"] in (kopf.get("laengenwahl") or {})
            quelle = " (von Hand gewählt)" if hand else (" (automatisch nach Gesamtkosten)"
                                                         if geplant != vg["stange"] else "")
            html.append("<p>Geplant: " + f"{rechnen.m_text(geplant)} m{quelle}. " + " · ".join(links) + "</p>")
        teile.append("".join(html))
    return "<hr>".join(teile)


def laengen_sinnvoll(erg, kopf, positionen, k, tabellen, einst):
    """Kurztext, wenn der Vergleich der Lieferlängen eine sinnvolle Lösung zeigt (eine andere Länge ist empfohlen
    oder nur sie ist lieferbar) oder schon eine andere Länge geplant ist; sonst None (Knopf ausgeblendet)."""
    texte = []
    for vg in (erg or {}).get("laengen") or []:
        b = rechnen.laengen_bewerten(vg, kopf, positionen, k, tabellen, einst)
        if vg.get("gewaehlt") and vg["gewaehlt"] != vg["stange"]:
            texte.append(f"{vg['profil']}: {rechnen.m_text(vg['gewaehlt'])} m geplant")
        elif b["empfehlung"] in (rechnen.LAENGE_ALTERNATIVE, rechnen.LAENGE_NUR_ALTERNATIVE):
            texte.append(f"{vg['profil']}: {b['titel']}")
        if b.get("mischung") and not b["mischung"]["fehlt"]:
            texte.append(f"{vg['profil']}: Vorschlag Mischen {b['mischung']['text']} spart {_z(b['mischung']['ersparnis'])} €")
    return " · ".join(texte) or None


class WerteUebernehmenDialog(QDialog):
    """Wiederholteil (Plan A1): übernehmbare Werte der alten Position einzeln an- oder abwählen; nie den Preis."""

    def __init__(self, parent, position, treffer, felder):
        from .wiederholteile import text
        super().__init__(parent)
        self.setWindowTitle("Werte übernehmen")
        lay = QVBoxLayout(self)
        kopf = QLabel(f"<b>Pos. {position.get('pos')} · {position.get('artikel') or position.get('bezeichnung') or ''}"
                      f"</b><br>{text([treffer])}<br>Aus Pos. {treffer.position.get('pos')} in "
                      f"{treffer.angebot['nummer']} ({treffer.angebot.get('kunde') or ''}):")
        kopf.setWordWrap(True)
        lay.addWidget(kopf)
        self.haken = {}
        for f, titel in felder:
            if f not in treffer.werte:
                continue
            alt, neu = position.get(f), treffer.werte[f]
            c = QCheckBox(f"{titel}: {_wert_kurz(neu)}" + (f"   (bisher {_wert_kurz(alt)})" if alt not in (None, "") else ""))
            c.setChecked(True)
            lay.addWidget(c)
            self.haken[f] = c
        hinweis = QLabel("Der Preis wird nicht übernommen, er entsteht neu aus der Kalkulation.")
        stil.textrolle(hinweis, "neben")
        lay.addWidget(hinweis)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Übernehmen")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)

    def gewaehlt(self):
        return [f for f, c in self.haken.items() if c.isChecked()]


def _wert_kurz(w, laenge=60):
    if isinstance(w, float):
        return zahl_als_text(w, 2 if w % 1 else 0)
    t = str(w)
    if t.startswith(("[", "{")):        # Zusatzarbeiten, Naht: JSON
        try:
            daten = json.loads(t)
            if isinstance(daten, list):
                t = ", ".join(str(x.get("name") or x.get("bezeichnung") or x) if isinstance(x, dict) else str(x)
                              for x in daten)
            elif isinstance(daten, dict):
                t = ", ".join(f"{k}: {v}" for k, v in daten.items() if v not in (None, ""))
        except ValueError:
            pass
    return t if len(t) <= laenge else t[:laenge - 1] + "…"


class LaengenDialog(QDialog):
    """Vergleich der Lieferlängen (6 m gegen 12 m) groß in einem eigenen Fenster; Links übernehmen eine Länge."""

    def __init__(self, seite):
        super().__init__(seite)
        self.setWindowTitle("Lieferlängen: 6 m gegen 12 m")
        self.resize(1250, 820)
        lay = QVBoxLayout(self)
        self.ansicht = QTextBrowser()
        self.ansicht.setOpenLinks(False)
        self.ansicht.zoomIn(4)          # groß: bessere Übersicht als im Reiter
        self.ansicht.anchorClicked.connect(lambda url: seite.laenge_waehlen(url.toString()))
        lay.addWidget(self.ansicht, 1)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)


# ------------------------------------------------------------------ Angebot
def _d(w):
    return float(w) if w is not None else None


def zukauf_zeilen(gruppen):
    """Zeilen der Tabelle Zukaufteile aus summen['zukauf'] (zukauf.rechnen): eine Zeile je Artikel und Preisstand."""
    out = []
    for g in gruppen:
        st, b = g["stand"], g["bestellung"]
        out.append(dict(artikel=st.get("artikelnr"), bezeichnung=st.get("bezeichnung"),
                        einheit=zukauf.EINHEIT_KURZ.get(st.get("einheit"), st.get("einheit")),
                        lieferant=b.get("lieferant"), positionen=g["positionen"], verbrauch=_d(b["verbrauch"]),
                        bestellt=_d(b["bestellt"]), mehrmenge=_d(b["mehrmenge"]) or None,
                        staffel=f"ab {zahl_als_text(float(b['staffel']['ab']), 0)}" if b.get("staffel") else None,
                        ek=_d(b["ek"]), einkauf=_d(b["einkauf"]), bezug=_d(b["bezug"]), einstand=_d(g["einstand"]),
                        regel=g["regel"], aufschlag=_d(g["aufschlag"]), vk=_d(g["vk"]),
                        db_pct=_d(g["aufschlag"] / g["vk"] * 100) if g["vk"] else None,
                        stand=datum_text(st.get("datum")) + (" · ohne Stamm" if g.get("artikel_id") is None else ""),
                        hinweis=("FEHLER: " + g["fehler"]) if g["fehler"]
                        else ("WARNUNG: " + g["warnung"]) if g["warnung"] else ""))
    return out


def ausw_kennzahlen(ausw):
    """Summen der Auswertung je Abmessung für die Kennzahlleiste (dieselben Werte wie die Tabelle, nur addiert;
    Ausnutzung = Teilelänge / Materialbedarf wie je Zeile)."""
    if not ausw:
        return dict.fromkeys(("stangen", "bedarf", "laenge", "verschnitt", "ausnutzung", "ersparnis", "gemeinsam"), "–")
    s = {k: sum(z.get(k) or 0 for z in ausw) for k in ("stangen", "manuell", "bedarf", "laenge", "verschnitt",
                                                       "gemeinsam")}
    return dict(stangen=_z(s["stangen"], 0), bedarf=f"{_z(s['bedarf'])} m", laenge=f"{_z(s['laenge'])} m",
                verschnitt=f"{_z(s['verschnitt'])} m",
                ausnutzung=f"{_z(100 * s['laenge'] / s['bedarf'], 1)} %" if s["bedarf"] else "–",
                ersparnis=f"{_z(s['manuell'] - s['stangen'], 0)} Stangen", gemeinsam=_z(s["gemeinsam"], 0))


# Spalten der Zukauf-Übersicht, die den Einkaufspreis zeigen oder verraten (ohne Recht „–“, M2.1 E)
ZUKAUF_EK = ("ek", "einkauf", "bezug", "einstand", "aufschlag", "db_pct")


def zukauf_info(summen, ek=True):
    n = len(summen["zukauf"])
    if not n:
        return ("Keine Zukaufteile. Zukaufteile einer Position: Position markieren, dann 'Zukaufteile …' "
                "(oder Doppelklick in die Spalte Zukaufteile) und den Artikel direkt eintippen, ohne Artikelstamm.")
    e, a = summen["zukauf_einstand"], summen["zukauf_aufschlag"]
    if not ek:
        return (f"{n} Artikel · Verkauf {_z(e + a)} € (netto, ohne Skonto). Gleiche Artikel aller Positionen werden "
                "zusammen bestellt.")
    return (f"{n} Artikel · Einstand {_z(e)} € · Aufschlag {_z(a)} € · Verkauf {_z(e + a)} € (netto, ohne Skonto). "
            "Gleiche Artikel aller Positionen werden zusammen bestellt; gerechnet wird mit dem Preisstand, der in "
            "den Positionen gespeichert ist.")


ZUKAUF_SPALTEN = [("Artikelnr.", "artikel", None, 90), ("Bezeichnung", "bezeichnung", None, 180),
                  ("Einheit", "einheit", None, 50), ("Lieferant", "lieferant", None, 120),
                  ("Positionen", "positionen", 0, 70), ("Verbrauch", "verbrauch", 2, 75),
                  ("Bestellmenge", "bestellt", 2, 95), ("Mehrmenge", "mehrmenge", 2, 75),
                  ("Preisstaffel", "staffel", None, 75), ("EK je Einheit [€]", "ek", 4, 85),
                  ("Einkauf [€]", "einkauf", 2, 80), ("Bezugskosten [€]", "bezug", 2, 95),
                  ("Einstand [€]", "einstand", 2, 80), ("Aufschlagsregel", "regel", None, 170),
                  ("Aufschlag [€]", "aufschlag", 2, 80), ("Verkauf netto [€]", "vk", 2, 85),
                  ("Deckungsbeitrag [% vom VK]", "db_pct", 1, 110), ("Preisstand", "stand", None, 80),
                  ("Hinweis", "hinweis", None, 220)]
PROT_SPALTEN = [(t, (lambda i: lambda z: z[i] if i < len(z) else None)(i), None, 90) for i, t in enumerate(step.PROTOKOLL)]


KALK_IMMER = {"pos", "artikel", "stueck", "material_teil", "herstell_teil", "preis_teil", "preis_position"}
KOMPAKT_IMMER = {"pos", "artikel", "profil", "stueck", "laenge", "material", "oberflaeche", "laser_brutto", "laser_netto",
                 "preis_teil", "preis_position"}
# Reiter Stangenbild: Stangenmuster, Übersicht oder Detail; seit 0.9.146 neuer Name, damit für alle zuerst die Übersicht
# gilt (Patrick 26.10.2026: „Übersicht als Standardansicht“), danach wird die Wahl wieder gemerkt
STANGENBILD_EINSTELLUNG = "ansicht_stangenbild_2"
KOMPAKT_EINSTELLUNG = "ansicht_kalk_kompakt"    # Reiter Kalkulation: kompakte Übersicht (Vorgabe) oder alle Spalten
PREISAUFBAU_EINSTELLUNG = "angebot_preisaufbau_offen"     # Preisaufbau im Detail aufgeklappt (Entwurf 4)
PLAN_GLEICH = {"profil", "werkstoff", "oberflaeche", "stange", "end", "greif"}   # einmal über dem Schnittplan
UEBERSICHT_MIN, UEBERSICHT_BREIT = 320, 400      # Breite der Übersicht rechts (1366 px bzw. ab 1700 px)
# Dreispaltige Angebotsseite (UI-Modernisierung U3, Patrick 12.11.2026): links Kopf, Kalkulation und Fracht,
# Mitte Positionen und Reiter, rechts die Übersicht. Einstellung: automatisch (ab DREI_SPALTEN_AB px Seitenbreite),
# drei oder zwei (Kopf über den Positionen wie bis 0.9.296)
DETAIL_ERSTE_AB = 760          # Seitenhöhe (px), ab der der Detailbereich ohne Auswahl die erste Position zeigt
DETAIL_EINSTELLUNG = "ansicht_positions_detail"     # False = Detailbereich unter den Positionen aus (U4)
DREI_SPALTEN_EINSTELLUNG = "ansicht_angebot_dreispaltig"
SPALTEN_MODI = ("automatisch", "drei", "zwei")
DREI_SPALTEN_AB = 1700
LINKS_BREIT = 430
# Linke Spalte im Reiter Positionen offen (True) oder auf den Streifen eingeklappt (Vorgabe); Patrick 15.11.2026:
# „Kopf, Kalkulation und Fracht nicht dauerhaft daneben, nimmt viel Platz weg“. Neue Angebote ohne Kunde: offen.
LINKS_OFFEN_EINSTELLUNG = "ansicht_angebot_links_offen"
UEBERSICHT_EINSTELLUNG = "ansicht_uebersicht"     # Knopf „Übersicht“: rechts ein (Vorgabe) oder aus (04.11.2026)


class _AuswahlUnter(UnterzeilenMixin, Auswahl):
    """Auswahl der Positionsliste, Zelle oben, darunter die Zusatzarbeiten (unterzeilen.py). In der Spalte
    „Gewinde · Zusatzarbeiten“ einer Position mit offenen Vorschlägen stehen rechts ✓ und ✗: Vorschläge dieser
    Position übernehmen bzw. ablehnen (Patrick 04.11.2026); ansicht.vorschlag_klick(Zeile, ja) führt aus."""

    KNOPF = 20

    def _mit_vorschlag(self, index):
        m = index.model()
        if not hasattr(m, "spalten") or not getattr(self.parent(), "vorschlag_klick", None):
            return False
        vs = getattr(m, "vorschlaege", ())
        return m.spalten[index.column()][0] == "zusatz" and index.row() < len(vs) and bool(vs[index.row()])

    def vorschlag_knoepfe(self, option, index):
        """(Rechteck ✓, Rechteck ✗) in der Zelle bzw. None."""
        if not self._mit_vorschlag(index):
            return None
        oben = self._oben(option, index)
        o = QRect(oben.rect)              # Kopie: die Option ist nur eine Zwischenvariable
        if o.height() <= 0 or o.width() < 3 * self.KNOPF:
            return None
        h = min(o.height() - 2, self.KNOPF - 2)
        y = o.top() + (o.height() - h) // 2
        nein = QRect(o.right() - self.KNOPF + 1, y, self.KNOPF - 2, h)
        return QRect(nein.left() - self.KNOPF, y, self.KNOPF - 2, h), nein

    def sizeHint(self, option, index):
        """Mit offenen Vorschlägen Platz für ✓ und ✗ dazu: sonst passt die Spalte nur den Text ein, die Knöpfe nehmen
        ihm die Breite und es bleibt nur „＋ …“ stehen (Patrick 30.11.2026: „nur Annehmen und Ablehnen, aber nicht
        was es ist“)."""
        s = super().sizeHint(option, index)
        if self._mit_vorschlag(index):
            o = QStyleOptionViewItem(option)
            self.initStyleOption(o, index)
            text = QFontMetrics(o.font).horizontalAdvance(o.text) + 16      # Innenabstand links/rechts
            s.setWidth(max(s.width(), text) + 2 * self.KNOPF + 4)
        return s

    def paint(self, painter, option, index):
        k = self.vorschlag_knoepfe(option, index)
        if not k:
            return super().paint(painter, option, index)
        o = QStyleOptionViewItem(option)
        o.rect = option.rect.adjusted(0, 0, -2 * self.KNOPF, 0)
        # Text einzeilig, rechts gekürzt: umgebrochen blieb in der schmalen Zeile nur „＋ …“ übrig
        o.features &= ~QStyleOptionViewItem.ViewItemFeature.WrapText
        o.textElideMode = Qt.ElideRight
        super().paint(painter, o, index)
        painter.save()
        painter.fillRect(QRect(o.rect.right() + 1, k[0].top() - 1, 2 * self.KNOPF, k[0].height() + 2),
                         index.data(Qt.ItemDataRole.BackgroundRole) or stil.farbe(design.GELB_FLAECHE))
        for r, zeichen, f in ((k[0], "✓", design.GRUEN), (k[1], "✗", design.ROT)):
            painter.setPen(stil.farbe(f))
            painter.drawRoundedRect(r.adjusted(0, 0, -1, -1), 3, 3)
            schrift = QFont(option.font)
            schrift.setBold(True)
            painter.setFont(schrift)
            painter.drawText(r, Qt.AlignCenter, zeichen)
        painter.restore()

    def editorEvent(self, ereignis, modell, option, index):
        if ereignis.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick):
            k = self.vorschlag_knoepfe(option, index)
            pos = ereignis.position().toPoint() if k else None
            treffer = next((ja for r, ja in zip(k, (True, False)) if r.contains(pos)), None) if k else None
            if treffer is not None:
                if ereignis.type() == QEvent.MouseButtonRelease and ereignis.button() == Qt.LeftButton:
                    self.parent().vorschlag_klick(index.row(), treffer)
                return True
        return super().editorEvent(ereignis, modell, option, index)


class AngebotReiter(QTabWidget):
    """Reiter eines Angebots. Zusammengehörige Seiten liegen als Unterreiter in einem Reiter (Kalkulation mit
    Zeiten, Schnittplan mit Stangenbild und Auswertung). setCurrentWidget, indexOf und waehlen finden auch
    Seiten in den Unterreitern."""

    def __init__(self):
        super().__init__()
        self.gruppen = []
        self._nur_sichtbar = NurSichtbareSeite(self)    # Mindestbreite nur von der sichtbaren Reiterseite

    def resizeEvent(self, ereignis):
        super().resizeEvent(ereignis)
        self.ecke_anpassen()

    def ecke_anpassen(self):
        """Schrittanzeige rechts neben den Reitern so weit kürzen, dass alle Reiter ohne Blätterpfeile passen
        (Layout-Prüfung 11.11.2026, L1)."""
        ecke = self.cornerWidget(Qt.TopRightCorner)
        if ecke is None or not hasattr(ecke, "kompakt"):
            return
        reiter = self.tabBar().sizeHint().width() + 12
        stufe = next((s for s in (0, 1, 2) if reiter + ecke.breite_bei(s) <= self.width()), 2)
        # neu einsetzen auch bei gleicher Stufe, wenn der Text länger wurde („Weiter: Angebot (PDF) ▸“): die Ecke
        # behält sonst ihre alte Breite und der Knopf wird gequetscht (seit Phase 3 ist die Übersicht ab Werk aus)
        if stufe != ecke.stufe or ecke.sizeHint().width() > ecke.width():
            ecke.kompakt(stufe)
            ecke.updateGeometry()
            QTimer.singleShot(0, self, lambda: (self.setCornerWidget(ecke, Qt.TopRightCorner), ecke.show()))

    def gruppe(self, text, seiten):
        g = QTabWidget()
        g.setDocumentMode(True)
        g.tabBar().setObjectName("unterreiter")     # Unterreiter als Segmentknöpfe (UI-Masterplan P4c, stil.py)
        g.tabBar().setDrawBase(False)
        g.gruppe_von = self              # Strg+Bild↓/↑ blättert in den Reitern des Angebots, nicht hier
        g._nur_sichtbar = NurSichtbareSeite(g)
        for w, t in seiten:
            g.addTab(w, t)
        self.gruppen.append(g)
        self.addTab(g, text)
        return g

    @staticmethod
    def _in(seite, w):
        return seite is w or seite.isAncestorOf(w)

    def indexOf(self, w):
        for i in range(self.count()):
            if self._in(self.widget(i), w):
                return i
        return -1

    def setCurrentWidget(self, w):
        i = self.indexOf(w)
        if i < 0:
            return
        self.setCurrentIndex(i)
        g = self.widget(i)
        if g in self.gruppen and g is not w:
            j = next((j for j in range(g.count()) if self._in(g.widget(j), w)), -1)
            if j >= 0:
                g.setCurrentIndex(j)

    def ort(self, text):
        """(Reiterleiste, Index) des Reiters oder Unterreiters mit diesem Text."""
        for i in range(self.count()):
            if self.tabText(i) == text:
                return self, i
        for g in self.gruppen:
            for j in range(g.count()):
                if g.tabText(j) == text:
                    return g, j
        raise KeyError(text)

    def waehlen(self, text):
        leiste, i = self.ort(text)
        if leiste is self:
            self.setCurrentIndex(i)
            if self.widget(i) in self.gruppen:
                self.widget(i).setCurrentIndex(0)
        else:
            self.setCurrentWidget(leiste.widget(i))

    def texte(self):
        """Alle Reiter- und Unterreitertexte (für den Abgleich mit der Anleitung)."""
        return [self.tabText(i) for i in range(self.count())] + [g.tabText(j) for g in self.gruppen
                                                               for j in range(g.count())]


class SchnellFeld(QLineEdit):
    """Eingabefeld der Schnellzeile: Einfügen mehrerer Zeilen meldet sie (mehrzeilig) statt sie zu verbinden."""
    mehrzeilig = Signal(str)

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.Paste):
            text = QApplication.clipboard().text()
            if "\n" in text.strip():
                self.mehrzeilig.emit(text)
                return
        super().keyPressEvent(e)


def blaetterbar(liste=False):
    """Editor-Methode der Angebotsseite mit Blättern (Plan Bedienung B3): ◀ ▶ im Editor schließt ihn (Änderungen
    übernommen, Freigabe F3a) und öffnet gleich die vorige bzw. nächste Position derselben Art. liste: die Methode
    erwartet eine Liste von Zeilen (Baugruppe)."""
    def deko(methode):
        @functools.wraps(methode)
        def huelle(self, *a, **kw):
            if getattr(self, "_blaettern_laeuft", False):
                return methode(self, *a, **kw)
            self._blaettern_laeuft = True
            try:
                self._blaettern_ziel = None
                erg = methode(self, *a, **kw)
                while self._blaettern_ziel is not None:
                    ziel, self._blaettern_ziel = self._blaettern_ziel, None
                    if not 0 <= ziel < len(self.positionen):
                        break
                    self.pos_ansicht.selectRow(ziel)
                    weiter = {n: v for n, v in kw.items() if n == "dialog"}
                    erg = methode(self, [ziel] if liste else ziel, **weiter)
            finally:
                self._blaettern_laeuft = False
            return erg
        return huelle
    return deko


def _ids_ersetzen(x, karte):
    """Vorläufige Positions-IDs (karte {'<ID>~<n>': neue ID}) in einer verschachtelten Struktur ersetzen, auch in
    Schlüsseln und in eingebetteten JSON-Texten."""
    if isinstance(x, dict):
        return {(karte.get(k, k) if isinstance(k, str) else k): _ids_ersetzen(w, karte) for k, w in x.items()}
    if isinstance(x, (list, tuple)):
        return type(x)(_ids_ersetzen(w, karte) for w in x)
    if isinstance(x, str):
        if x in karte:
            return karte[x]
        if x[:1] in "{[" and any(k in x for k in karte):
            try:
                return json.dumps(_ids_ersetzen(json.loads(x), karte), ensure_ascii=False)
            except ValueError:
                return x
    return x


class AngebotSeite(VorschlaegeMixin, FamilieMixin, OhneStepMixin, AkteMixin, AusgabeMixin, QWidget):
    # Tastenkürzel (siehe tastatur.py); Entf nur in der Positionsliste
    KUERZEL = {"neu": "position_neu", "loeschen": ("positionen_loeschen", "pos_ansicht"),
               "problem": "naechstes_problem", "problem_zurueck": "vorheriges_problem",
               "rueckgaengig": "rueckgaengig", "wiederholen": "wiederholen", "einfuegen": "_einfuegen",
               "ausschneiden": "_ausschneiden", "optimieren": "optimieren", "drucken": "angebot_pdf",
               "importieren": "step_importieren", "staffeln": "staffelpreise_rechnen", "werkstatt": "werkstatt_pdf",
               "kalkulation": "kalkulation_pdf", "material": "material_anfragen", "stueck": "stueck_aendern",
               "duplizieren": "position_duplizieren", "hoch": ("positionen_hoch", "pos_ansicht"), "runter": ("positionen_runter", "pos_ansicht")}

    def __init__(self, fenster, angebot_id):
        super().__init__()
        self.setAcceptDrops(True)       # STEP-Dateien und Ordner per Drag & Drop importieren
        self.f, self.db, self.id = fenster, fenster.db, angebot_id
        self.verlauf = Verlauf(self.db, angebot_id)     # Rückgängig/Wiederholen
        self._laden = False
        self.kopf, self.positionen, self.ergebnis = {}, [], None

        # Kopf und Kalkulationseinstellungen (links), Übersicht (rechts): siehe angebot_oben.py
        self.kopf_bereich = KopfBereich(self)
        self.felder = self.kopf_bereich.felder
        self.maschinenwerte = self.kopf_bereich.maschinenwerte
        self.uebersicht_bereich = UebersichtBereich()
        self.uebersicht_bereich.auf_preisleiter = self.preisleiter
        self.stand = self.uebersicht_bereich.stand
        self.uebersicht = self.uebersicht_bereich.uebersicht
        self.uebersicht_bereich.preise_knopf.clicked.connect(lambda _=False: self.preise_aktualisieren())
        self.uebersicht_bereich.wiederholteile.linkActivated.connect(self.wiederholteil_link)
        self.uebersicht_bereich.freigabe.linkActivated.connect(self.check_link)
        oben_rahmen = QScrollArea()          # kleine Fenster: Kopf und Kalkulation scrollen
        oben_rahmen.setWidgetResizable(True)
        oben_rahmen.setFrameShape(QFrame.NoFrame)
        oben_rahmen.setWidget(self.kopf_bereich)
        oben_rahmen.setMinimumHeight(24)     # sonst gilt die Mindesthöhe einer Bildlaufläche (~70 px), Plan B1
        oben_rahmen.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.oben_rahmen = oben_rahmen
        self.kopf_bereich.installEventFilter(self)     # dreispaltig: linke Spalte wächst mit Kalkulation/Fracht mit
        # Übersicht als rechte Spalte über die ganze Höhe: Preise immer im Blick, die Reiter bekommen mehr Höhe
        self.uebersicht_rahmen = UebersichtRahmen(self.uebersicht_bereich, UEBERSICHT_MIN)

        # Aktionen in drei Gruppen (Layout-Plan L9): Erfassen · Rechnen · Ausgeben. Rechts nur Angebot (PDF) als
        # Knopf, alle weiteren Ausgaben im Menü „Ausgaben“; Positionen löschen über Rechtsklick oder Entf
        # (Bearbeiten → Löschen …).
        self.leiste = UmbruchLeiste()     # bei schmalem Fenster rückt die Ausgabe in eine zweite Zeile
        # etwas schmalere Knöpfe (Layout B1 04.11.2026): bei 1366 px mit Übersicht passt die Leiste in eine Zeile
        self.leiste.setStyleSheet("QPushButton { padding-left: 7px; padding-right: 7px; }")
        leiste = self.leiste.links_layout
        # „STEP importieren …“ steht nur noch im Menü (Strg+I): das Ablagefeld lädt STEP und DXF per Ziehen oder Klick
        b = QPushButton("Neue Position")
        b.clicked.connect(lambda: self.position_neu())
        leiste.addWidget(b)
        self.ablage_klein = AblageFeld()       # sichtbares Ziel für Drag & Drop direkt neben „Neue Position“
        self.ablage_klein.geklickt.connect(lambda: self.dateien_waehlen())
        leiste.addWidget(self.ablage_klein)
        leiste.addSpacing(8)
        optimieren = QPushButton("Optimieren")
        optimieren.setObjectName("primaer")     # Hauptknöpfe (dunkelblau): Optimieren und Angebot (PDF)
        optimieren.clicked.connect(lambda: self.optimieren())
        leiste.addWidget(optimieren)
        zusatz = QPushButton("Zusatzarbeiten …")
        zusatz.clicked.connect(lambda: self.zusatzarbeiten())
        leiste.addWidget(zusatz)
        # erkannte bzw. vorgeschlagene Zusatzarbeiten (Plan Zusatzarbeiten erkennen 03.11.2026, 1a): gelb, nur mit
        # offenen Vorschlägen sichtbar; gerechnet wird erst nach Übernehmen
        self.vorschlag_knopf = QPushButton()
        stil.flaeche(self.vorschlag_knopf, "warn")
        self.vorschlag_knopf.setToolTip("Erkannte Zusatzarbeiten (Erkennungswörter in Bezeichnung, Artikelnummer, "
                                        "STEP-Name, Anfrage-Mail, Zeichnung) und Vorschläge der Arbeitsgang-Regeln: "
                                        "noch nicht gerechnet")
        # je Zusatzarbeit für alle Teile übernehmen oder ablehnen (Patrick 04.11.2026), dazu alle bzw. einzeln
        self.vorschlag_menue = QMenu(self.vorschlag_knopf)
        self.vorschlag_menue.aboutToShow.connect(self._vorschlag_menue_fuellen)
        self.vorschlag_knopf.setMenu(self.vorschlag_menue)
        self.vorschlag_knopf.hide()
        leiste.addWidget(self.vorschlag_knopf)
        self.zukauf_knopf = QPushButton("Zukaufteile …")      # Auswahlmenü statt weiterer Knöpfe
        menue = QMenu(self.zukauf_knopf)
        menue.addAction("Zukaufteile bearbeiten …", lambda: self.zukaufteile())
        menue.addAction("Neuer Zukaufartikel …", lambda: self.zukauf_schnell())
        menue.addAction("EK eintragen …", lambda: self.zukauf_ek())
        menue.addAction("Bleche: Richtwerte, Angebotspreise, Tafelbelegung …", lambda: self.bleche_uebersicht())
        self.zukauf_knopf.setMenu(menue)
        self.zukauf_knopf.setStyleSheet("QPushButton::menu-indicator { image: none; width: 0px; }")
        leiste.addWidget(self.zukauf_knopf)
        # Material je Abmessung (Patrick 22.10.2026)
        self.material_knopf = QPushButton("Material …")
        self.material_knopf.setToolTip("Materialeinsatz je Abmessung; Werkstoff, Oberfläche, Lieferlänge, Material und "
                                       "Meterpreis ändern")
        # Patrick 23.11.2026: der Knopf öffnet weiter direkt das Fenster; Materialdatenbank, Zuweisen und
        # Lieferantenvergleich stehen im Fenster selbst (meterpreis_dialog.py)
        self.material_knopf.clicked.connect(lambda: self.material_einstellen())
        leiste.addWidget(self.material_knopf)
        ansicht = QPushButton("3D-Ansicht …")
        ansicht.clicked.connect(lambda: self.ansicht_3d())
        leiste.addWidget(ansicht)
        leiste = self.leiste.rechts_layout
        pdf = QPushButton("Angebot (PDF)")
        pdf.setObjectName("primaer")
        pdf.clicked.connect(lambda: self.angebot_pdf())
        self.pdf_knopf = pdf                    # steht im Kopfband (UI Next Level Phase 3), siehe unten
        # Übersicht rechts ein-/ausblenden (Patrick 04.11.2026: mehr Platz für die Liste), gemerkt je Platz
        # Plan B2 04.11.2026: « im schmalen Streifen blendet ein, » im Titel der Übersicht blendet aus
        self.uebersicht_knopf = QToolButton()
        self.uebersicht_knopf.setText("«")
        self.uebersicht_knopf.setAutoRaise(True)
        self.uebersicht_knopf.setCheckable(True)
        # Vorgabe aus (Patrick 26.11.2026, F4): Verkaufspreis und Marge stehen im Kopfband; wer die Übersicht
        # eingeschaltet hat (Einstellung True), behält sie
        self.uebersicht_knopf.setChecked(self.db.einstellung(UEBERSICHT_EINSTELLUNG) is True)
        self.uebersicht_knopf.setToolTip("Übersicht rechts (Preise, Zeiten, Meldungen) ein- bzw. ausblenden: "
                                         "ausgeblendet hat die Positionsliste die ganze Breite, rechts bleibt ein schmaler "
                                         "Streifen mit Verkaufspreis und Stand")
        self.uebersicht_knopf.toggled.connect(self.uebersicht_zeigen)
        self.uebersicht_streifen = UebersichtStreifen(self.uebersicht_bereich, self.uebersicht_knopf)
        self.uebersicht_bereich.ausblenden_knopf.clicked.connect(lambda _=False: self.uebersicht_zeigen(False))
        self.weitere = QPushButton("Ausgaben")
        self.weitere.setToolTip("Werkstattpapiere, Kalkulation, Materialanfrage, CSV-Export und weitere Aktionen")
        menue = QMenu(self.weitere)
        # nur bei eingeklappter Übersicht: sonst steht der Angebots-Check dort (Plan B4 04.11.2026)
        self.check_aktion = menue.addAction("Angebots-Check …", lambda: self.check_zeigen())
        menue.aboutToShow.connect(lambda: self.check_aktion.setVisible(not self.uebersicht_knopf.isChecked()))
        # UI 3.0, U4: alle Ausgaben in einem Fenster mit Vorschau (angebot_ausgabebereich.py); Menü bleibt
        self.ausgabe_bereich_aktion = menue.addAction("Alle Ausgaben im Überblick …", lambda: self.ausgabe_bereich())
        fa = self.funktion_aktionen = []          # (Aktion, Funktion): ausgeblendet, wenn die Funktion aus ist
        # Angebot per E-Mail (Vorschlag V1, 31.10.2026): PDF + Outlook, als Antwort auf die Anfrage-Mail
        fa.append((menue.addAction("Angebot per E-Mail …", lambda: self.angebot_mail()), "funktion_angebot_mail"))
        # Fertigstellen in einem Zug (Paket D, E1): PDF, Outlook-Antwort, Verschickt, Wiedervorlage, nächste Anfrage
        fa.append((menue.addAction("Fertigstellen (PDF, E-Mail, Verschickt) …", lambda: self.fertigstellen()),
                   "funktion_angebot_mail"))
        menue.addSeparator()
        # Auftragsbestätigung (Plan 29.10.2026 1c): im Layout des Angebots, mit Bestellnummer und Liefertermin
        fa.append((menue.addAction("Auftragsbestätigung (PDF)", lambda: self.auftragsbestaetigung_pdf()), "funktion_ab"))
        menue.addAction("Werkstattpapiere (PDF)", lambda: self.werkstatt_pdf())
        # Prüfplan und Messprotokoll aus den Sollmaßen der STEP (Vorschlag S1, pruefplan.py)
        menue.addAction("Prüfplan / Messprotokoll (PDF) …", lambda: self.pruefplan_pdf())
        # Fassungen vergleichen (Vorschlag F2): nur sichtbar, wenn es eine vorige Fassung gibt
        self.fassung_aktion = menue.addAction("Mit voriger Fassung vergleichen …", lambda: self.fassung_vergleichen())
        # Vorschläge vom 02.11.2026: Lieferschein (F6), Freigabe (H2), Rückfrage (H5), Positionsvorlage (H6)
        self.lieferschein_aktion = menue.addAction("Lieferschein …", lambda: self.lieferschein())
        menue.aboutToShow.connect(lambda: self.lieferschein_aktion.setEnabled(
            self.db.vorgang(self.id) == "Beauftragt" and not self.fremd()))
        self.freigabe_aktion = menue.addAction("Freigeben (Admin) …", lambda: self.freigeben())
        menue.aboutToShow.connect(lambda: self.freigabe_aktion.setVisible(
            bool(rechnen._n(self.db.einstellung("freigabe_ab")) or rechnen._n(self.db.einstellung("freigabe_marge")))))
        menue.addAction("Rückfrage an Kunden …", lambda: self.rueckfrage())
        menue.addAction("Warum teurer? Positionen vergleichen …", lambda: self.warum_teurer())     # KI-002 Weg A
        menue.addAction("Position als Vorlage speichern …", lambda: self.als_vorlage_speichern())
        menue.addAction("Bauteilbibliothek …", lambda: self.position_aus_vorlage())     # 19.11.2026
        # Teilefamilie (CAD-010, Plan N4 16.11.2026): aus einer Position mit Wertetabelle mehrere Positionen
        menue.addAction("Teilefamilie aus Position …", lambda: self.teilefamilie())
        menue.aboutToShow.connect(lambda: self.fassung_aktion.setVisible(self._vorige_fassung() is not None))
        # Übergabeordner fürs Rohr-CAM: STEP je Position, Stückliste, Schnittplan (Vorschlag S4, cam_paket.py)
        menue.addAction("Übergabe an CAM (Ordner) …", lambda: self.cam_paket())
        menue.addAction("Teilebilder je Position (PNG) …", lambda: self.teilebilder())     # Plan PROfirst G4
        menue.addAction("Füllteile vorschlagen …", lambda: self.fuellteile())     # Plan PROfirst H3 (nur Vorschlag)
        # Etiketten mit QR-Code für die Rückmeldung per Scan (Plan 29.10.2026 2a, etiketten.py)
        fa.append((menue.addAction("Etiketten mit QR-Code (PDF) …", lambda: self.etiketten_pdf()), "funktion_etiketten"))
        self.palettenschein_aktion = menue.addAction("Palettenbegleitschein …", lambda: self.f.palettenschein(self.id))
        menue.aboutToShow.connect(lambda: self.palettenschein_aktion.setVisible(self.f.versand_an()))
        menue.addAction("Kalkulation (PDF)", lambda: self.kalkulation_pdf())
        # Angebotsakte (18.11.2026): Kundenangebot und interne Kalkulation als neues Dokument mit Ablage und Versionen
        menue.addAction("Angebotsdokument erstellen …", lambda: self.angebotsdokument())
        # Angebotswesen P4 (20.11.2026): Varianten A–E nebeneinander, Original bleibt, als Fassung übernehmen
        menue.addAction("Angebotsvarianten A–E …", lambda: self.angebotsvarianten())
        menue.addAction("Preisleiter …", lambda: self.preisleiter())
        # Dokumentenablage nach PPEASE-Angebotsnummer (19.11.2026): ausgewählte Dokumente in den Ordner des PPEASE-Angebots
        menue.addAction(erp_t("Dokumentenablage / PPEASE-Verknüpfung …"), lambda: self.f.ppease_ablage(self.kopf))
        # Materialanfrage (Patrick 22.10.2026): Stangenbedarf beim Lieferanten anfragen, gesendet wird nur im Mailprogramm
        self.anfrage_aktion = menue.addAction("Materialanfrage (E-Mail)", lambda: self.material_anfragen())
        fa.append((self.anfrage_aktion, "funktion_materialanfrage"))
        # Antworten der Lieferanten erfassen, vergleichen, übernehmen; Bewertung (Vorschläge F4/H7)
        fa.append((menue.addAction("Lieferantenangebote …", lambda: self.lieferantenangebote()),
                   "funktion_materialanfrage"))
        # Verlauf der Materialanfragen dieses Angebots (Reiter Materialanfragen, gefiltert; 13.11.2026)
        fa.append((menue.addAction("Verlauf der Lieferanten-Anfragen …", lambda: self.f.materialanfragen_zeigen(
            self.kopf.get("nummer"))), "funktion_materialanfrage"))
        # Materialbestand und Reststücke (lager.py): nur mit Einstellung 'lager_aktiv'
        self.lager_aktion = menue.addAction("Material aus Lager …", lambda: self.material_aus_lager())
        menue.aboutToShow.connect(lambda: self.lager_aktion.setVisible(self.f.lager_an()))
        # Freigabe und Fertigungsstatus (fertigung.py): Reiter Fertigung mit diesem Auftrag
        self.fertigung_aktion = menue.addAction("Fertigungsstatus …", lambda: self.f.fertigung_zeigen(self.id))
        menue.aboutToShow.connect(lambda: self.fertigung_aktion.setVisible(self.f.fertigung_an()))
        # Material-/Fertigungsvarianten mit Zielgröße (varianten.py)
        fa.append((menue.addAction("Varianten vergleichen …", lambda: self.varianten_vergleichen()), "funktion_simulator"))
        # Arbeitsgänge je Position mit Vorschlägen der Arbeitsgang-Regeln (arbeitsgaenge.py)
        menue.addAction("Arbeitsgänge vorschlagen …", lambda: self.arbeitsgaenge_vorschlagen())
        # Referenzangebot als Prüfrechnung (Optimierungsplan D1): Verkaufspreis festhalten, Hilfe → prüfen
        self.referenz_aktion = menue.addAction("Als Referenzangebot festhalten", lambda: self.referenz_umschalten())
        self.referenz_aktion.setCheckable(True)
        menue.aboutToShow.connect(self._referenz_stand)
        # Reklamationen je Auftrag/Position mit Kosten in der Nachkalkulation (Plan 29.10.2026 2c)
        self.reklamation_aktion = menue.addAction("Reklamation erfassen …", lambda: self.reklamation_erfassen())
        fa.append((self.reklamation_aktion, "funktion_reklamation"))
        menue.aboutToShow.connect(lambda: self.reklamation_aktion.setEnabled(
            self.db.vorgang(self.id) == "Beauftragt" and not self.fremd()))
        fa.append((menue.addAction("Nachfassen vermerken …", lambda: self.f.angebote.nachfassen(self.id)),  # Plan A9
                   "funktion_nachfassen"))
        fa.append((menue.addAction("Wiedervorlage …", lambda: self.f.angebote.wiedervorlage_setzen(self.id)),
                   funktionen.WIEDERVORLAGE))
        # CSV-Export (export.py): Angebotskopf und Angebotspositionen als einzelne Dateien, Ordner wählbar
        csv = menue.addMenu("CSV-Export")
        csv.setToolTipsVisible(True)
        for text, ziel in (("Kopf + Positionen …", self.csv_export), ("Nur Angebotskopf …", self.csv_kopf),
                           ("Nur Angebotspositionen …", self.csv_positionen),
                           ("Stückliste je Satz/Baugruppe …", self.csv_stueckliste)):
            csv.addAction(text, lambda ziel=ziel: ziel())
        menue.addSeparator()
        for text, ziel in (("Schneidweg berechnen …", lambda: self.schneidweg_berechnen()),
                           ("Schweißnaht …", lambda: self.schweissnaht()),
                           ("Ordner öffnen", lambda: self.f.angebot_ordner_oeffnen(self.kopf)),
                           ("Dateien im Austausch", lambda: self.f.austausch_angebot(self.kopf))):
            a = menue.addAction(text, lambda ziel=ziel: ziel())
            if text == "Schweißnaht …":
                fa.append((a, "funktion_schweissen"))
            if text == "Dateien im Austausch":          # Austausch aus: Eintrag weg (A-2026-004 Ergänzung A)
                fa.append((a, funktionen.AUSTAUSCH))
        menue.aboutToShow.connect(lambda: [a.setVisible(funktionen.an(n)) for a, n in self.funktion_aktionen])
        self._ausgaben_gruppieren(menue)
        self.weitere.setMenu(menue)
        leiste.addWidget(self.weitere)

        # Positionen und Ergebnisse
        self.pos_modell = PositionenModell(self)
        self.pos_modell.geaendert.connect(self.neu_laden)
        self.pos_ansicht = _tabelle(self.pos_modell, sortieren=False)
        self._spalten_einrichten()
        self.pos_modell.modelReset.connect(lambda: hasattr(self, "pos_info") and self._pos_info_zeigen())
        self.pos_ansicht.setItemDelegate(_AuswahlUnter(self.pos_modell, self.pos_ansicht))
        # ✓/✗ in der Zelle: Vorschläge dieser Position übernehmen bzw. ablehnen (Patrick 04.11.2026)
        self.pos_ansicht.vorschlag_klick = lambda r, ja: self.vorschlaege_uebernehmen([r]) if ja else \
            self.vorschlaege_ablehnen([r])
        # Doppelklick entscheidet _doppelklick (Dialog oder Zelle bearbeiten); Tippen und F2 bearbeiten immer
        self.pos_ansicht.setEditTriggers(QAbstractItemView.EditKeyPressed | QAbstractItemView.AnyKeyPressed
                                      | QAbstractItemView.SelectedClicked)   # Klick in die gewählte Zelle
        self.pos_ansicht.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.pos_ansicht.setIconSize(QSize(64, 18))     # 3D-Vorschau in der Spalte Artikelnummer
        # Eingabe springt weiter, ↓ in der letzten Zeile = neue Position, Strg+D = Wert von oben (Plan W5)
        self.excel = tabellen_eingabe.ExcelEingabe(
            self.pos_ansicht, lambda: self.db.einstellung("eingabe_richtung"), self.zeile_anhaengen,
            lambda: self._gesammelt(tabellen_eingabe.von_oben))
        self.pos_ansicht.horizontalHeader().setStretchLastSection(True)
        for i, (art, x) in enumerate(self.pos_modell.spalten):
            # Status schmaler (OK nur Symbol), Satz schmal: der Name steht im Kopfband (04.11.2026)
            self.pos_ansicht.setColumnWidth(i, 50 if art == "feld" and x.name == "satz" else x.breite
                                            if art in ("feld",) + EIGENE else (34 if art == "status" else 85))
        from .positions_detail import ArbeitsgangDelegate
        self._ag_delegate = ArbeitsgangDelegate(self.pos_ansicht)
        for i, (art, _x) in enumerate(self.pos_modell.spalten):
            if art == "arbeitsgaenge":
                self.pos_ansicht.setItemDelegateForColumn(i, self._ag_delegate)
                self.pos_ansicht.setColumnWidth(i, 96)
        # Rechtsklick auf eine Position: Bearbeiten-Aktionen ohne weitere Knöpfe in der Leiste. Plan Bedienung B5: nur
        # die Einträge, die zur Art der markierten Positionen passen (MENUE_ARTEN), mit Tastenkürzel; bei mehreren
        # markierten Zeilen zusätzlich „Für markierte setzen …“ (Werkstoff, Oberfläche).
        self.pos_ansicht.setContextMenuPolicy(Qt.CustomContextMenu)
        self.pos_menue = QMenu(self.pos_ansicht)
        self.pos_aktionen = {}
        # Aufgeräumt (Patrick 26.11.2026, positionsmenue.py): oben die täglichen Aktionen, Seltenes in Untermenüs,
        # Löschen abgesetzt unten. Die Ziele sind dieselben wie bisher.
        ziele = {text: (ziel, tasten) for text, ziel, tasten in (
                ("Schneidweg berechnen …", lambda: self.schneidweg_berechnen(), ""),
                ("Blech-Editor …", lambda: self.blech_bearbeiten(), ""),
                ("Richtpreis Dreh-/Frästeil …", lambda: self.drehfraes_bearbeiten(), ""),
                ("Art ändern (Blech / Rohr / Dreh-/Frästeil) …", lambda: self.art_aendern(), ""),
                ("3D aus STEP nachladen …", lambda: self.step_3d_nachladen(), ""),
                ("Fräsen nach Bearbeitung …", lambda: self.fraesen_nach(), ""),
                ("Baugruppe bearbeiten …", lambda: self.baugruppe_bearbeiten(self._markierte_zeilen()), ""),
                ("Schweißnaht …", lambda: self.schweissnaht(), ""),
                ("Zusatzarbeiten …", lambda: self.zusatzarbeiten(), ""),
                ("Material …", lambda: self.material_einstellen(), ""),
                ("Material suchen und zuweisen …", lambda: self.material_plattform(), ""),
                ("Bohrungen prüfen …", lambda: self.bohrungen_pruefen(), ""),
                ("Anbauteile prüfen …", lambda: self.anbauteile_pruefen(), ""),
                ("STEP-Merkmale prüfen …", lambda: self.step_merkmale_pruefen(), ""),
                ("Im STEP-Viewer öffnen …", lambda: self.step_viewer_position(), ""),
                ("Ähnliche Teile und Revisionen …", lambda: self.aehnliche_teile(), ""),
                ("Zukaufteile bearbeiten …", lambda: self.zukaufteile(), ""),
                ("Satz in 3D …", lambda: self.satz_3d(), ""),
                ("Satz per Text ändern …", lambda: self.bauteil_aus_text(satz=self._satz_der_zeile()), ""),
                ("Konstruktion bearbeiten …", lambda: self.konstruktion_generator(satz=self._satz_der_zeile()), ""),
                ("Satz bearbeiten (Anzahl Sätze) …", lambda: self.satz_bearbeiten(), ""),
                ("Zusatzarbeit für ganzen Satz …", lambda: self.zusatz_satz(), ""),
                # Einzelteile ↔ Satz ↔ Schweißbaugruppe umwandeln (umwandeln.py, Patrick 06.11.2026)
                ("Als Satz zusammenfassen …", lambda: self.als_satz(), ""),
                ("Satz auflösen (Einzelteile)", lambda: self.satz_aufloesen(), ""),
                ("Satz → Schweißbaugruppe …", lambda: self.satz_zu_bg(), ""),
                ("Schweißbaugruppe → Satz", lambda: self.bg_zu_satz(), ""),
                ("Alle Schweißbaugruppen nachrechnen", lambda: self.baugruppen_alle_nachrechnen(), ""),
                ("Virtuelles Bauteil als STEP …", lambda: self.virtuell_step_speichern(), ""),
                ("Stege abtrennen an/aus", lambda: self.stege_abtrennen(), ""),
                ("Muster an/aus", lambda: self.muster_umschalten(), ""),
                ("Geometrie geprüft / nur kalkuliert", lambda: self.geometrie_umschalten(), ""),
                ("Wenden erlaubt / nicht wenden", lambda: self.wenden_umschalten(), ""),
                ("Abwicklung 1:1 drucken (PDF) …", lambda: self.abwicklung_drucken(), ""),
                ("Position duplizieren", lambda: self.position_duplizieren(), "Strg+Umschalt+D"),
                ("Teil wenden (gewendetes Duplikat) …", lambda: self.teil_wenden(), ""),
                ("Rohr teilen …", lambda: self.rohr_teilen(), ""),
                ("Teilefamilie (mehrere Längen/Varianten) …", lambda: self.teilefamilie(), ""),
                ("Positionen aus anderem Angebot übernehmen …", lambda: self.positionen_uebernehmen(), ""),
                ("Baugruppe in anderes Angebot kopieren …", lambda: self.baugruppe_kopieren(), ""),
                ("Für markierte setzen …", lambda: self.fuer_markierte_setzen(), ""),
                ("Wandstärke ändern …", lambda: self.wand_aendern(), ""),
                ("Stückzahl ändern …", lambda: self.stueck_aendern(), "Strg+Umschalt+S"),
                ("Nach oben", lambda: self.positionen_verschieben(reihenfolge.OBEN), "Alt+↑"),
                ("Nach unten", lambda: self.positionen_verschieben(reihenfolge.UNTEN), "Alt+↓"),
                ("An den Anfang", lambda: self.positionen_verschieben(reihenfolge.ANFANG), ""),
                ("Ans Ende", lambda: self.positionen_verschieben(reihenfolge.ENDE), ""),
                ("Positionsnummern neu vergeben (10, 20, 30 …)", lambda: self.positionsnummern_vergeben(), ""),
                ("Alternative erstellen …", lambda: self.alternativen(erstellen=True), ""),
                ("Alternativen anzeigen und vergleichen …", lambda: self.alternativen(), ""),
                ("Ausführungen durchspielen (was wäre wenn) …", lambda: self.was_waere_wenn(), ""),
                ("Positionen löschen", self.positionen_loeschen, "Entf"))}
        self.pos_untermenues = {}
        for teil in positionsmenue.STRUKTUR:
            if teil == positionsmenue.TRENNER:
                self.pos_menue.addSeparator()
                continue
            titel, texte = teil
            menue = self.pos_menue
            if titel:
                menue = QMenu(titel, self.pos_menue)
                self.pos_untermenues[titel] = menue
                self.pos_menue.addMenu(menue)
            for text in texte:
                if text == "Zusatzarbeit hinzufügen":       # Schnellmenü (Plan Zusatzarbeiten erkennen 03.11.2026, 6a)
                    self.zusatz_schnellmenue = QMenu("Zusatzarbeit hinzufügen", menue)
                    self.zusatz_schnellmenue.aboutToShow.connect(self._zusatz_schnellmenue_fuellen)
                    self.pos_aktionen[text] = menue.addMenu(self.zusatz_schnellmenue)
                    continue
                ziel, tasten = ziele[text]
                # Kürzel nur als Text rechts (Tabulator), die Kürzel selbst hängen am Menü Bearbeiten
                a = menue.addAction(text + (f"\t{tasten}" if tasten else ""), lambda ziel=ziel: ziel())
                self.pos_aktionen[text] = a
        self.pos_aktionen["Positionen löschen"].setIcon(self.style().standardIcon(QStyle.SP_TrashIcon))
        self.pos_aktionen["Positionen löschen"].setToolTip("Markierte Positionen löschen (ab "
                                                         f"{positionsmenue.LOESCHEN_FRAGEN_AB} Positionen mit Rückfrage, "
                                                         "danach Rückgängig möglich)")
        self.pos_menue.aboutToShow.connect(self._pos_menue_anpassen)
        self.pos_ansicht.customContextMenuRequested.connect(
            lambda punkt: self.fremd() or self._menue_zeile(punkt) or
            self.pos_menue.exec(self.pos_ansicht.viewport().mapToGlobal(punkt)))
        self.pos_ansicht.doubleClicked.connect(self._doppelklick)
        self.bg_zu, self.bg_zeilen = set(), {}
        self.satz_zu, self.satz_zeilen, self.einzel_zu = set(), {}, set()
        self._gruppen_laden()               # zugeklappte Gruppen dieses Angebots (03.11.2026)
        # Zusatzarbeiten unter der Position (Patrick 26.10.2026): je Arbeitsschritt eine eingerückte Zeile
        self.unter_texte = {}            # Index der Position -> [(Text, Warnung)] (unterzeilen.schritte)
        self.zukauf_offen = set()        # IDs der Positionen mit aufgeklappten Zukaufartikeln (12.11.2026, F6)
        unter_an = self.db.einstellung(unterzeilen.EINSTELLUNG) is not False
        artikel = next(c for c in range(len(self.pos_modell.spalten)) if self.pos_modell.name(c) == "artikel")
        self.kopf_baender = {}           # Index der Position -> Kopfband des Satzes/der Baugruppe (04.11.2026)
        self.pos_unter = Unterzeilen(self.pos_ansicht, lambda r: self.unter_texte.get(r, ()), artikel,
                                     lambda r: r < len(self.positionen) and self.zusatzarbeiten([r]), unter_an,
                                     kopf=self.kopf_baender.get, kopf_klick=self.band_klick,
                                     knopf_klick=self.unter_knopf, klapp_klick=self.zukauf_klappen)
        self.pos_ansicht.verticalHeader().sectionClicked.connect(self._kopf_klick)
        self.pos_ansicht.verticalHeader().setToolTip("Klick auf ▾/▸ einer Schweißbaugruppe bzw. eines Satzes: "
                                                     "Einzelteile bzw. Positionen des Satzes zu- bzw. aufklappen. "
                                                     "Zeilenkopf ziehen: Position an eine andere Stelle "
                                                     "verschieben (auch Alt+↑/↓, Rechtsklick → Nach oben/unten)")
        # Reihenfolge per Drag & Drop am Zeilenkopf (Patrick 29.10.2026, reihenfolge.py)
        self.pos_ansicht.verticalHeader().setSectionsMovable(True)
        self.pos_ansicht.verticalHeader().sectionMoved.connect(self._kopf_gezogen)

        self.kalk = Liste(KALK_SPALTEN, max_stellen=2)
        self.kalk.ohne_nummer = True
        self.stangen = Liste(STANGEN_SPALTEN)
        self.teile = Liste(TEIL_SPALTEN)
        self.ausw = Liste(AUSW_SPALTEN)
        self.fehler = Liste(FEHLER_SPALTEN)
        self.prot = Liste(PROT_SPALTEN)
        self.zukauf = Liste(ZUKAUF_SPALTEN)
        kalk_ansicht = self.kalk_ansicht = _tabelle(self.kalk, name="angebot_kalkulation")
        _breiten(kalk_ansicht, KALK_SPALTEN)
        self.summen = QLabel()
        self.summen.setWordWrap(True)
        self.summen.setObjectName("summenzeile")
        self.kalk_info = QLabel()
        self.kalk_info.setObjectName("nebentext")
        # Kompakte Übersicht (Vorgabe): das Wichtigste je Bauteil; 'Alle Spalten' zeigt die ganze Kalkulation
        self.kompakt = Liste(KOMPAKT_SPALTEN, max_stellen=2)
        self.kompakt.ohne_nummer = True
        self.kompakt_ansicht = _tabelle(self.kompakt, name="angebot_kalk_kompakt")
        _breiten(self.kompakt_ansicht, KOMPAKT_SPALTEN)
        self.kompakt_ansicht.setItemDelegate(UnterzeilenDelegat(self.kompakt_ansicht))
        self.kompakt_unter = Unterzeilen(self.kompakt_ansicht, self._kompakt_unter_texte, 1, an=unter_an,
                                         kopf=lambda r: self.kopf_baender.get(self._kompakt_position(r)),
                                         kopf_klick=self._kompakt_band_klick,
                                         klapp_klick=lambda r: self.zukauf_klappen(self._kompakt_position(r)))
        self.kompakt_ansicht.setToolTip("Doppelklick: zur Position")
        self.kompakt_ansicht.doubleClicked.connect(self._kompakt_doppelklick)
        for ansicht, liste in ((self.kompakt_ansicht, self.kompakt), (kalk_ansicht, self.kalk)):
            ansicht.verticalHeader().sectionClicked.connect(
                lambda r, a=ansicht, li=liste: self._kalk_kopf_klick(a, li, r))
            ansicht.verticalHeader().setToolTip("Klick auf ▾/▸: Schweißbaugruppe bzw. Satz zu- oder aufklappen")
            # Rechtsklick auch in der Kalkulation (Patrick 04.11.2026): Zusatzarbeiten der Position bzw. des Satzes
            ansicht.setContextMenuPolicy(Qt.CustomContextMenu)
            ansicht.customContextMenuRequested.connect(
                lambda punkt, a=ansicht, li=liste: self._kalk_menue(a, li, punkt))
        self.kalk_kompakt = QCheckBox("Kompakt")
        self.kalk_kompakt.setToolTip("Kompakt: Profil, Stückzahl, Länge, Material, Oberfläche, Laserzeit berechnet und "
                                     "genutzt, Verkaufspreis je Bauteil.\nOhne Häkchen: alle Spalten der Kalkulation.")
        self.kalk_kompakt.setChecked(self.db.einstellung(KOMPAKT_EINSTELLUNG) is not False)
        self.kalk_kompakt.toggled.connect(self._kompakt_umschalten)
        kalk_seite = QWidget()
        kl = QVBoxLayout(kalk_seite)
        from .kalk_kopf import KalkKopf          # Kennzahlen und Preisbalken (UI Next Level Phase 3)
        self.kalk_kopf = KalkKopf()
        kl.addWidget(self.kalk_kopf)
        # Entwurf 4 (UI-M2): der Preisaufbau Zeile für Zeile ist aufklappbar (Kennzahlen und Balken darüber reichen
        # meist); offen/zu merkt sich der Arbeitsplatz
        self.preisaufbau = bausteine.aufklappbereich("Preisaufbau im Detail",
                                                     offen=self.db.einstellung(PREISAUFBAU_EINSTELLUNG) is True,
                                                     inhalt=self.summen)
        self.preisaufbau.knopf.setToolTip("Alle Kostenarten des Angebots einzeln mit Beträgen (wie im Kalkulations-PDF)")
        self.preisaufbau.knopf.toggled.connect(self._preisaufbau_merken)
        kl.addWidget(self.preisaufbau)
        kz = QHBoxLayout()
        kz.addWidget(self.kalk_info, 1)
        self.unter_haken_kalk = self._unter_haken(unter_an)
        kz.addWidget(self._gruppen_knopf())
        kz.addWidget(self.unter_haken_kalk)
        kz.addWidget(self.kalk_kompakt)
        kl.addLayout(kz)
        kl.addWidget(self.kompakt_ansicht, 1)
        kl.addWidget(kalk_ansicht, 1)
        self._kompakt_umschalten(self.kalk_kompakt.isChecked(), merken=False)
        self.stangen_ansicht = _tabelle(self.stangen, sortieren=False, name="angebot_stangen")
        _breiten(self.stangen_ansicht, STANGEN_SPALTEN)
        self.stangen_ansicht.selectionModel().currentRowChanged.connect(self._stange_gewaehlt)
        teile_ansicht = self.teile_ansicht = _tabelle(self.teile, sortieren=False, name="angebot_teile")
        from .stangen_ui import tabelle_einheitlich       # Einheitliches UI (Vorschlag 30.11.2026)
        for _t in (self.stangen_ansicht, teile_ansicht):
            tabelle_einheitlich(_t)
        _breiten(teile_ansicht, TEIL_SPALTEN)
        for _t in (self.stangen_ansicht, teile_ansicht):     # kein Spaltenkopf gekürzt (UI-Masterplan P4c): Kopf
            _t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)    # zweizeilig
            spaltenbreite.koepfe_ganz(_t)
        plan = QSplitter(Qt.Vertical)
        plan_oben = QWidget()
        po = QVBoxLayout(plan_oben)
        po.setContentsMargins(0, 4, 0, 0)
        self.plan_info = QLabel()           # was für alle Stangen gleich ist, steht nur hier einmal
        self.plan_info.setWordWrap(True)
        po.addWidget(self.plan_info)
        po.addWidget(self.stangen_ansicht, 1)
        plan_unten = QWidget()
        pu = QVBoxLayout(plan_unten)
        pu.setContentsMargins(0, 4, 0, 0)
        self.teile_titel = QLabel()
        pu.addWidget(self.teile_titel)
        pu.addWidget(teile_ansicht, 1)
        plan.addWidget(plan_oben)
        plan.addWidget(plan_unten)
        # Stangenbild: Umschalter Stangenmuster / Übersicht / Detail (Lantek-Ideen L1, L2, L4)
        self.stangen_seite = StangenSeite(self.db.einstellung(STANGENBILD_EINSTELLUNG) or STANGEN_UEBERSICHT,
                                          lambda a: self.db.einstellung_setzen(STANGENBILD_EINSTELLUNG, a))
        self.stangen_seite.doppelklick.connect(self.zur_position)
        self.bild = self.stangen_seite.bild
        from .stangen_ansicht import rest_regel
        self.bild.rest_regel = rest_regel(lambda: self.einst)      # Rest grün/rot wie im Nesting-Arbeitsplatz
        self.bild.nesting.connect(self.nesting_von_stange)
        self.bild.nesting_an = True
        teile_ansicht.setToolTip("Doppelklick auf ein Teil: zur Position")
        teile_ansicht.doubleClicked.connect(
            lambda i: self.zur_position(self.teile.zeilen[i.row()].get("ref")) if i.row() < len(self.teile.zeilen) else None)
        ausw_seite = QWidget()
        al = QVBoxLayout(ausw_seite)
        from . import angebot_ui
        self.ausw_leiste = angebot_ui.leiste((("stangen", "Stangen"), ("bedarf", "Materialbedarf"),
                                              ("laenge", "Teilelänge"), ("verschnitt", "Verschnitt"),
                                              ("ausnutzung", "Ausnutzung"), ("ersparnis", "Ersparnis gegen manuell"),
                                              ("gemeinsam", "Gemeinsame Schnitte")))
        al.addWidget(self.ausw_leiste)
        ausw_ansicht = _tabelle(self.ausw, name="angebot_auswertung")
        _breiten(ausw_ansicht, AUSW_SPALTEN)
        ausw_ansicht.verticalHeader().setSectionResizeMode(ausw_ansicht.verticalHeader().ResizeMode.Fixed)     # alle Zeilen gleich hoch (Klar)
        fehler_ansicht = _tabelle(self.fehler, name="angebot_fehler")
        _breiten(fehler_ansicht, FEHLER_SPALTEN)
        al.addWidget(ausw_ansicht, 2)
        self.fehler_titel = QLabel()
        self.fehler_titel.setWordWrap(True)
        al.addWidget(self.fehler_titel)
        self.fehler_ansicht = fehler_ansicht
        al.addWidget(fehler_ansicht, 1)
        # Lieferlängen: Knopf nur bei einer sinnvollen Lösung, der Vergleich selbst groß im eigenen Fenster
        self.laengen_dialog = LaengenDialog(self)
        self.laengen_ansicht = self.laengen_dialog.ansicht
        lz = QHBoxLayout()
        self.laengen_knopf = QPushButton("12-m-Lösung ansehen …")
        self.laengen_knopf.setToolTip("Lieferlängen: 6 m gegen 12 m – Vergleich je Gruppe in einem großen Fenster")
        self.laengen_knopf.clicked.connect(lambda: self.laengen_zeigen())
        self.laengen_hinweis = QLabel()
        self.laengen_hinweis.setWordWrap(True)
        lz.addWidget(self.laengen_knopf)
        lz.addWidget(self.laengen_hinweis, 1)
        al.addLayout(lz)
        self.laengen_knopf.setVisible(False)
        self.laengen_hinweis.setVisible(False)
        zk_seite = QWidget()            # Zukaufteile: Bestellung je Artikel und Preisstand (ganzes Angebot)
        zl = QVBoxLayout(zk_seite)
        self.zukauf_info = QLabel()
        self.zukauf_info.setWordWrap(True)
        zl.addWidget(self.zukauf_info)
        self.zukauf_ansicht = _tabelle(self.zukauf, name="angebot_zukauf")
        _breiten(self.zukauf_ansicht, ZUKAUF_SPALTEN)
        zl.addWidget(self.zukauf_ansicht, 1)
        prot_ansicht = _tabelle(self.prot, name="angebot_step_protokoll")
        _breiten(prot_ansicht, PROT_SPALTEN)
        prot_ansicht.setToolTip("Doppelklick auf eine Zeile: zur Position")
        prot_ansicht.doubleClicked.connect(lambda i: self.protokoll_zur_position(prot_ansicht.model().mapToSource(i).row()))
        # Staffeln: Mengenstufen mit Werten je Stufe (Eingabe) und Kosten je Stufe (Ergebnis), siehe staffel_seite.py
        st_seite = StaffelSeite(self)
        self.staffel_modell, self.staffel_ansicht, self.staffel_info = st_seite.modell, st_seite.ansicht, st_seite.info

        self.reiter = AngebotReiter()
        self.schritte = Schrittanzeige()         # ① erfasst → ② optimiert → ③ geprüft → ④ verschickt (L10)
        self.schritte.gewaehlt.connect(self.schritt_ausfuehren)        # B2: Schritte anklickbar, „Weiter: …“
        self.reiter.setCornerWidget(self.schritte, Qt.TopRightCorner)
        self.pos_seite = QWidget()            # Positionsliste mit Spaltenauswahl darüber
        self.pos_leiste = QHBoxLayout()
        self.pos_leiste.setContentsMargins(0, 0, 0, 0)
        pl = QVBoxLayout(self.pos_seite)
        pl.setContentsMargins(0, 4, 0, 0)
        pl.setSpacing(4)
        pl.addLayout(self.pos_leiste)
        # Schnellzeile (Plan Bedienung B6): „QR 40x3 S235 1250 20“ + Eingabe legt die Position an
        self.schnell = SchnellFeld()
        # kurz genug auch für breitere Schriften (CI 07.11.2026: 50 px abgeschnitten); die Reihenfolge steht im Tooltip
        self.schnell.setPlaceholderText("Schnellzeile: z. B. QR 40x3 S235 1250 20")    # Rest im Tooltip (1024 px)
        self.schnell.setToolTip("Profil, Werkstoff, Länge [mm] und Stückzahl in einer Zeile, z. B. QR 40x3 S235 1250 20 "
                                "(Profil, Werkstoff, Länge, Stück). Eindeutig mit L=1250, "
                                "1250mm, 20 Stk, x20; Artikelnummer mit #. Mehrere Zeilen (z. B. aus einer E-Mail "
                                "oder Excel) mit Strg+V einfügen: je Zeile eine Position. Die Eingabetaste legt die "
                                "Position an.")
        self.schnell_vorschau = QLabel()
        self.schnell_vorschau.setObjectName("nebentext")
        self.schnell.textChanged.connect(self._schnell_vorschau)
        self.schnell.returnPressed.connect(lambda: self.schnellzeile())
        self.schnell.mehrzeilig.connect(lambda text: self.schnellzeile(text))
        self.schnell_vorschau.setMaximumWidth(280)
        self.pos_leiste.addWidget(self.schnell, 1)
        self.pos_leiste.addWidget(self.schnell_vorschau)
        # Liste und Detailpanel (UI-Masterplan P4b): breit rechts neben der Liste, schmal darunter (U4)
        self.pos_mitte = QHBoxLayout()
        self.pos_mitte.setContentsMargins(0, 0, 0, 0)
        self.pos_mitte.setSpacing(6)
        self.pos_mitte.addWidget(self.pos_ansicht, 1)
        pl.addLayout(self.pos_mitte, 1)
        # Summenzeile fest unter der Liste (UI 3.0, U4): Positionen, Teile, Gewicht, Verkaufspreis wie im Kopfband
        from .angebot_oben import KurzZeile
        self.pos_summe = KurzZeile()
        self.pos_summe.setObjectName("nebentext")      # schlicht und flach: die Liste behält ihre Zeilen (1366 × 728)
        pl.addWidget(self.pos_summe)
        # Detailbereich der gewählten Position (U4): Arbeitsgänge, Material, Preis je Teil
        from .positions_detail import PositionsDetail
        self.pos_detail = PositionsDetail()
        self.pos_detail.arbeitsgang_neu.connect(lambda: self._detail_zusatz())
        self.pos_detail.hide()
        pl.addWidget(self.pos_detail)
        self.pos_seite.installEventFilter(self)
        self.pos_ansicht.selectionModel().currentRowChanged.connect(lambda *_: self.detail_zeigen())
        # leeres Angebot: großes Ablagefeld statt der leeren Positionsliste
        self.ablage_gross = AblageFeld(gross=True)
        self.ablage_gross.geklickt.connect(lambda: self.dateien_waehlen())
        pl.addWidget(self.ablage_gross, 1)
        self.reiter.addTab(self.pos_seite, "Positionen")
        self.kalk_seite = kalk_seite
        self.zeiten_seite = ZeitenSeite(self)
        from .optimierung_seite import OptimierungSeite         # Plan X6: Unterreiter von Kalkulation (Reiterleiste
        self.optimierung_seite = OptimierungSeite(self)         # bleibt bei 1280 px ohne Blätterpfeile)
        # Zusatzarbeiten flexibel (Patrick 23.11.2026): allgemeine Zusatzarbeiten des Angebots und Übersicht je Position,
        # als Unterreiter von Kalkulation (Reiterleiste bleibt bei 1280 px ohne Blätterpfeile)
        from .zusatz_global_seite import ZusatzGlobalSeite
        self.zusatz_seite = ZusatzGlobalSeite(self)
        self.reiter.gruppe("Kalkulation", [(kalk_seite, "Kalkulation"), (self.zeiten_seite, "Zeiten && Arbeitskosten"),
                                           (self.zusatz_seite, "Zusatzarbeiten"),
                                           (self.optimierung_seite, "Optimierung")])
        self.reiter.addTab(zk_seite, "Zukaufteile")
        self._zukauf_seite = zk_seite
        # Teilebaum mit Offen-Spalte und 3D-Vorschau links neben dem Schnittplan (Lantek-Idee L3)
        self.teile_baum = TeileBaum(self._vorschau_netz)
        self.teile_baum.gewaehlt.connect(self._baum_gewaehlt)
        self.teile_baum.doppelklick.connect(self.zur_position)
        plan_seite = QSplitter(Qt.Horizontal)
        plan_seite.addWidget(self.teile_baum)
        plan_seite.addWidget(plan)
        plan_seite.setStretchFactor(1, 1)
        plan_seite.setSizes([440, 860])
        self.reiter.gruppe("Schnittplan", [(plan_seite, "Schnittplan"), (self.stangen_seite, "Stangenbild"),
                                           (ausw_seite, "Auswertung")])
        self.reiter.addTab(st_seite, "Staffeln")
        self._nachkalk = NachkalkulationSeite(self)
        self.reiter.addTab(self._nachkalk, "Nachkalkulation")
        self.reiter.addTab(prot_ansicht, "STEP-Protokoll")
        # Einheitliches UI (30.11.2026): alle Tabellen im Angebot wie Stangenbild und Nesting-Arbeitsplatz; die
        # Positions- und Kalkulationstabellen behalten ihren Zeilenkopf (▾/▸ Gruppen, Zeilen ziehen)
        for ansicht in (self.pos_ansicht, self.kompakt_ansicht, kalk_ansicht):
            ansicht.setProperty(angebot_ui.ZEILENKOPF, True)
        angebot_ui.tabellen(self.reiter)
        angebot_ui.als_hinweis(self.zukauf_info)
        self._st_seite = st_seite
        self.reiter.currentChanged.connect(lambda _: self._verdeckte_fuellen(self.reiter.currentWidget()))
        self.reiter.currentChanged.connect(lambda _: self._links_nach_reiter())
        self.reiter.currentChanged.connect(lambda _: self.pos_info.setVisible(self.reiter.currentWidget() is self.pos_seite))
        self.reiter.currentChanged.connect(lambda _: QTimer.singleShot(0, self, self.detail_zeigen))

        # Spaltenauswahl der Positionsliste (Zeile über der Liste, Reiter behalten die volle Breite)
        el = self.pos_leiste
        from .angebot_oben import KurzZeile
        self.pos_info = KurzZeile()     # schmales Fenster: Text endet mit „…“, ganz im Tooltip (11.11.2026)
        self.pos_info.setObjectName("nebentext")
        self.pos_info.linkActivated.connect(lambda _l: self.naechstes_problem())
        self.spalten_knopf = QPushButton("Weitere Spalten")
        self.spalten_knopf.setToolTip("Optionale Spalten der Positionsliste ein- oder ausblenden. Spalten mit Werten "
                                      "erscheinen automatisch.")
        self.spalten_menue = QMenu(self.spalten_knopf)
        self.spalten_menue.aboutToShow.connect(self._spalten_menue_fuellen)
        self.spalten_knopf.setMenu(self.spalten_menue)
        self.zeige_step = QCheckBox("STEP-Werte (aus CAD)")
        self.zeige_step.setToolTip("Aus dem importierten CAD-Modell (STEP) gemessene Werte: Anfangs- und Endschnitt, "
                                   "Innenkonturen, Gravur, Bohrungen, Konturgrößen.")
        self.zeige_berechnet = QCheckBox("Berechnete Werte (Programm)")
        self.zeige_berechnet.setToolTip("Vom Programm ermittelte Werte: Profilform, Gewicht, wirksame Stangenlänge, "
                                        "Vorschub, eingeplante Teile usw.")
        # Hinweiszeile (offene Punkte, Anzahl Positionen) steht in der Knopfleiste, Schnellzeile und Spalten-Ansichten
        # teilen sich eine Zeile (UI-Masterplan P4a: eine Leiste weniger über der Positionsliste)
        self.leiste.mitte_setzen(self.pos_info)
        self.unter_haken_pos = self._unter_haken(self.pos_unter.an)
        # Ansichten Alle / Erfassen / Prüfen / Preis (B3); STEP-Werte und Berechnete Werte stehen im Menü „Weitere
        # Spalten“ (die Häkchen bleiben als Schalter dahinter, sichtbar sind sie nicht mehr)
        self.spalten_ansicht = self.db.einstellung(SPALTEN_ANSICHT_EINSTELLUNG) or "Alle"
        if self.spalten_ansicht not in SPALTEN_ANSICHT_HILFE:
            self.spalten_ansicht = "Alle"
        ansichten = QWidget()
        al = QHBoxLayout(ansichten)
        al.setContentsMargins(0, 0, 0, 0)
        al.setSpacing(0)
        self.ansicht_knoepfe = {}
        for name, hilfe_text in SPALTEN_ANSICHT_HILFE.items():
            k = QPushButton(name)
            k.setCheckable(True)
            k.setChecked(name == self.spalten_ansicht)
            k.setToolTip(f"Spalten-Ansicht {name}: {hilfe_text}")
            k.setObjectName("ansicht")
            k.clicked.connect(lambda _=False, name=name: self.ansicht_waehlen(name))
            al.addWidget(k)
            self.ansicht_knoepfe[name] = k
        ansichten.setStyleSheet("QPushButton#ansicht { border-radius: 0; padding: 4px 9px; margin-left: -1px; } "
                                "QPushButton#ansicht:checked { background: #1F5FAD; color: white; "
                                "border-color: #1F5FAD; }")
        self.ansicht_leiste = ansichten
        for w in (ansichten, self._gruppen_knopf(), self.unter_haken_pos, self.spalten_knopf):
            el.addWidget(w)
        for c in (self.zeige_berechnet, self.zeige_step):
            c.setParent(self.pos_seite)
            c.hide()
            c.toggled.connect(self._spalten_zeigen)

        unten = QWidget()
        ul = QVBoxLayout(unten)
        ul.setContentsMargins(0, 0, 0, 0)
        ul.addWidget(self.leiste)
        ul.addWidget(self.reiter, 1)
        self.teiler = QSplitter(Qt.Vertical)
        self.teiler.addWidget(oben_rahmen)
        self.teiler.addWidget(unten)
        self.teiler.setStretchFactor(0, 0)
        self.teiler.setStretchFactor(1, 1)
        self.teiler.setChildrenCollapsible(False)
        # Mitte: Kopf über den Reitern (teiler) oder dreispaltig Kopf links daneben (spalten_anwenden, U3)
        self.mitte = QSplitter(Qt.Horizontal)
        # Prüfrundgang 13.11.2026 (Punkt 1): dreispaltig steht die linke Spalte nur beim Reiter Positionen voll; bei
        # den breiten Reitern (Kalkulation, Schnittplan, Nachkalkulation …) bleibt ein schmaler Streifen, ein Klick
        # darauf klappt sie wieder auf
        self.links_streifen = LinksStreifen(lambda: self.links_zeigen(True, von_hand=True))
        self.links_streifen.hide()
        mitte_rechts = QWidget()
        lmr = QHBoxLayout(mitte_rechts)
        lmr.setContentsMargins(0, 0, 0, 0)
        lmr.setSpacing(4)
        lmr.addWidget(self.links_streifen)
        lmr.addWidget(self.teiler, 1)
        self.mitte.addWidget(mitte_rechts)
        self.mitte.setChildrenCollapsible(False)
        self.spalten = QSplitter(Qt.Horizontal)       # links Kopf und Reiter, rechts die Übersicht
        self.spalten.addWidget(self.mitte)
        self.spalten.addWidget(self.uebersicht_rahmen)
        self.spalten.addWidget(self.uebersicht_streifen)
        self.spalten.setStretchFactor(0, 1)
        self.spalten.setStretchFactor(1, 0)
        self.spalten.setChildrenCollapsible(False)
        self.uebersicht_rahmen.setVisible(self.uebersicht_knopf.isChecked())
        self.uebersicht_streifen.setVisible(False)      # Kopfband zeigt Verkaufspreis und Stand (Phase 3)
        # Kopfband (UI Next Level Phase 3): Nummer, Vorgang, Stand, Kunde, Verkaufspreis, Marge, Angebot (PDF)
        from .angebot_kopfband import Kopfband
        self.kopfband = Kopfband([self.pdf_knopf], uebersicht_umschalten=self.uebersicht_zeigen)
        self.kopfband.uebersicht.setChecked(self.uebersicht_knopf.isChecked())
        self.kopfband.versand.clicked.connect(lambda: self.versand_bestaetigen())
        # Angebot eines Kollegen (teilen.py): Hinweis mit Kopieren, Eingaben gesperrt
        self.fremd_leiste = QFrame()
        self.fremd_leiste.setStyleSheet(f"QFrame {{ background: {design.GELB_FLAECHE}; border: 1px solid #E8C66B; border-radius: 4px; }}"
                                        "QLabel { border: none; }")
        fl = QHBoxLayout(self.fremd_leiste)
        fl.setContentsMargins(10, 6, 10, 6)
        self.fremd_text = QLabel()
        self.fremd_text.setWordWrap(True)
        fl.addWidget(self.fremd_text, 1)
        kopie = QPushButton("Als Kopie übernehmen")
        kopie.setToolTip("Eigene Kopie mit eigener Nummer und heutigem Datum anlegen und öffnen")
        kopie.clicked.connect(lambda: self.als_kopie())
        fl.addWidget(kopie)
        # Zusammenarbeit (Patrick 28.10.2026): Übernahme beim Bearbeiter anfragen, eigene Übergabe zurücknehmen
        self.anfrage_knopf = QPushButton("Übernahme anfragen …")
        self.anfrage_knopf.setToolTip("Den Bearbeiter fragen, ob er Ihnen das Angebot übergibt (er wird beim nächsten "
                                      "Abgleich gefragt)")
        self.anfrage_knopf.clicked.connect(lambda: self._anfragen())
        fl.addWidget(self.anfrage_knopf)
        self.zurueck_knopf = QPushButton("Übergabe zurücknehmen")
        self.zurueck_knopf.setToolTip("Das Angebot wieder selbst bearbeiten (nur solange der Kollege es noch nicht "
                                      "übernommen hat)")
        self.zurueck_knopf.clicked.connect(lambda: self._zuruecknehmen())
        fl.addWidget(self.zurueck_knopf)
        # Serverbetrieb (S2): Bearbeitung von einem anderen Arbeitsplatz übernehmen
        self.server_knopf = QPushButton("Übernehmen …")
        self.server_knopf.setToolTip("Das Angebot hier bearbeiten; der Kollege sieht es danach nur noch an")
        self.server_knopf.clicked.connect(lambda: self._server_uebernehmen())
        self.server_knopf.hide()
        fl.addWidget(self.server_knopf)
        self.fremd_leiste.hide()
        # Nachtrag des Kunden (Automationen 03.11.2026, 5a): Änderungen aus der Mail übernehmen oder ablehnen
        self.nachtrag_leiste = QFrame()
        self.nachtrag_leiste.setStyleSheet(self.fremd_leiste.styleSheet())
        nl = QHBoxLayout(self.nachtrag_leiste)
        nl.setContentsMargins(10, 6, 10, 6)
        self.nachtrag_text = QLabel()
        self.nachtrag_text.setWordWrap(True)
        nl.addWidget(self.nachtrag_text, 1)
        for text, ziel in (("Übernehmen", lambda: self.nachtrag_entscheiden(True)),
                           ("Ablehnen", lambda: self.nachtrag_entscheiden(False))):
            b = QPushButton(text)
            b.clicked.connect(ziel)
            nl.addWidget(b)
        self.nachtrag_leiste.hide()
        # Anfrage ohne STEP (Patrick 17.11.2026, F3-F5 a): Dateien der Anfrage, STEP anfragen, nachgereichte STEP
        self._ohne_leiste_bauen(self.fremd_leiste.styleSheet())
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 4)
        lay.addWidget(self.kopfband)
        lay.addWidget(self.fremd_leiste)
        lay.addWidget(self.nachtrag_leiste)
        lay.addWidget(self.ohne_leiste)
        lay.addWidget(self.spalten, 1)
        self.spalten_wahl = self.db.einstellung(SPALTEN_EINSTELLUNG) or {}
        self.neu_laden()
        self.funktionen_anwenden()

    def funktionen_anwenden(self):
        """Funktionen ein/aus (funktionen.py): Knöpfe Zukaufteile und Fracht berechnen, Reiter Nachkalkulation.
        Menüeinträge prüfen beim Öffnen selbst."""
        self.zukauf_zeigen()
        self.kopf_bereich.fracht_knopf.setVisible(funktionen.an("funktion_fracht") and not self.kopf_bereich.einzeilig)
        self.reiter.setTabVisible(self.reiter.indexOf(self._nachkalk), funktionen.an("funktion_nachkalkulation"))

    def zukauf_im_angebot(self):
        """Enthält das Angebot Zukaufteile (Positionen der Art Zukaufteil oder Zukaufteile in den Summen)?"""
        return (any(ist_zukaufteil(p) for p in getattr(self, "positionen", ()))
                or getattr(self, "zukauf", None) is not None and self.zukauf.rowCount() > 0)

    def zukauf_zeigen(self):
        """Knopf und Reiter Zukaufteile nur, wenn das Angebot Zukaufteile enthält (Patrick 12.11.2026). Das erste
        Zukaufteil kommt über „Neue Position“ → Zukaufteil oder Blech ins Angebot."""
        da = self.zukauf_im_angebot()
        self.zukauf_knopf.setVisible(da)
        i = self.reiter.indexOf(self._zukauf_seite)
        if i >= 0 and self.reiter.isTabVisible(i) != da:
            self.reiter.setTabVisible(i, da)

    def zukauf_stamm(self):
        """Zentrale Zukaufartikelverwaltung an (funktionen.ZUKAUF_STAMM, Vorgabe aus, Patrick 23.11.2026)? Aus: kein
        Lesen oder Schreiben im Artikelstamm, Zukaufartikel gehören nur zum Angebot."""
        return funktionen.zukauf_stamm(self.db)

    def _zukauf_ek(self, e, preis, lieferant=None, ab=None, bemerkung=None):
        """EK eines Zukauf-Eintrags e eintragen: Stammartikel mit zentraler Verwaltung im Artikelstamm (Staffelzeile
        'ab', neuer Preisstand), sonst nur im Preisstand der Position (zukauf.ek_eintragen, gleiche Staffelregel).
        ValueError bei ungültigem Preis."""
        aid = e.get("artikel_id")
        if aid is not None and self.zukauf_stamm():
            self.db.zukauf_ek_eintragen(aid, preis, lieferant, ab=ab, bemerkung=bemerkung)
            e["stand"] = self.db.zukauf_stand(aid, lieferant)
        else:
            zukauf.ek_eintragen(e, preis, lieferant, ab)

    def _zukauf_neu(self, werte, bezuege, bemerkung):
        """Neuer Zukaufartikel für eine Position: mit zentraler Verwaltung im Artikelstamm gespeichert (Eintrag mit
        artikel_id und Preisstand), sonst nur im Angebot (freier Eintrag mit gleichem Preisstand). ValueError aus
        der Prüfung des Stamms."""
        if self.zukauf_stamm():
            aid = self.db.zukauf_speichern(None, werte, bezuege, bemerkung)
            return dict(artikel_id=aid, menge=1, stand=self.db.zukauf_stand(aid))
        return self.db.zukauf_frei(werte, bezuege)

    # -------------------------------------------------------------- Laden und Rechnen
    def titel(self):
        nr = self.kopf.get("nummer") or ""
        return (f"Angebot {nr}" + (" (vorläufige Nummer)" if angebotsnummern.vorlaeufig(nr) else "")
                + (f" ({self.kopf['fremd']})" if self.kopf.get("fremd") else ""))

    def nummer_endgueltig(self, wofuer):
        """Vor Angebots-PDF und Materialanfrage: eine vorläufige Nummer (Ordner war beim Anlegen nicht erreichbar) jetzt
        im gemeinsamen Ordner endgültig vergeben. False = Ordner weiter nicht erreichbar (Meldung)."""
        if self.fremd() or not angebotsnummern.vorlaeufig(self.kopf.get("nummer")):
            return True
        try:
            umn = angebotsnummern.endgueltig(self.db, self.id)
        except OSError:
            text = (f"{wofuer} erst mit endgültiger Angebotsnummer: der gemeinsame Ordner ist nicht erreichbar. "
                    "Die Nummer kommt beim nächsten Abgleich.")
            if self.f.stumm:
                self.f.meldung(text, fehler=True)
            else:
                bausteine.warnen(self, wofuer, text)
            return False
        self.neu_laden()
        self.f.angebote.neu_laden()
        if umn:
            self.f.meldung(f"Angebotsnummer {umn[0][0]} → {umn[0][1]} (endgültig).")
        return True

    def fremd(self):
        """Kürzel des Kollegen, wenn das Angebot einem anderen Mitarbeiter gehört (nur ansehen), sonst None.
        Serverbetrieb (S2): auch, solange ein anderer Arbeitsplatz das Angebot bearbeitet (Reservierung)."""
        k = (self.kopf or {}).get("fremd") or None
        if k:
            return k
        b = self.server_inhaber()
        return b["kuerzel"] if b else None

    def server_inhaber(self):
        """Serverbetrieb: wer das Angebot gerade an einem anderen Arbeitsplatz bearbeitet (dict kuerzel, platz,
        seit), sonst None."""
        return (getattr(self.f, "_server_belegt", None) or {}).get(self.id)

    def _fremd_anzeigen(self):
        k = self.fremd()
        lesen = bool(self.db.nur_lesen)            # Lizenz: Lesemodus wie ein fremdes Angebot, nur ansehen
        self.fremd_leiste.setVisible(bool(k) or lesen)
        self.kopf_bereich.setEnabled(not k and not lesen)
        self.schnell.setEnabled(not k and not lesen)
        self.leiste.links.setEnabled(not k)          # Lesemodus: Knöpfe einzeln (3D-Ansicht bleibt)
        self.setAcceptDrops(not k and not lesen)
        if lesen and not k:
            self.fremd_text.setText(f"<b>Lesemodus</b> – {self.db.nur_lesen}. Das Angebot lässt sich ansehen, aber "
                                    "nicht ändern (Hilfe → Lizenz …).")
        if not k and not lesen and self.id:     # Auftragsworkflow: Stand im Auftrag eingefroren (Paket 1)
            from . import auftraege
            au_uid = auftraege.von_angebot(self.db, self.id)
            if au_uid:
                self.fremd_leiste.setVisible(True)
                self.fremd_text.setText(f"<b>Im Auftrag {auftraege.nummer(self.db, au_uid)}</b> – der Auftrag rechnet "
                                        "mit dem Stand der Übernahme. Eine Änderung hier kommt erst mit „Änderung "
                                        "übernehmen …“ auf der Seite Aufträge in den Auftrag (mit Historie).")
        nr = (self.kopf or {}).get("nummer")
        uebergabe = teilen.vorgang_offen(self.db, nr, teilen.UEBERGABE) if k else None
        anfrage = teilen.vorgang_offen(self.db, nr, teilen.ANFRAGE) if k else None
        self.zurueck_knopf.setVisible(bool(uebergabe) and not lesen)
        self.anfrage_knopf.setVisible(bool(k) and not uebergabe and not lesen and teilen.aktiv(self.db))
        self.anfrage_knopf.setEnabled(not anfrage)
        self.anfrage_knopf.setText("Übernahme angefragt" if anfrage else "Übernahme anfragen …")
        b = self.server_inhaber() if not (self.kopf or {}).get("fremd") else None
        self.server_knopf.setVisible(bool(b) and not lesen)
        if b:           # Serverbetrieb (S2): ein Kollege bearbeitet das Angebot gerade
            name = (teilen.lebenszeichen(self.db).get(b["kuerzel"]) or {}).get("name") or ""
            wer = f"{name} ({b['kuerzel']})" if name else b["kuerzel"]
            self.fremd_text.setText(
                f"<b>{wer} bearbeitet dieses Angebot gerade</b> (Arbeitsplatz {b['platz']}, seit "
                f"{str(b.get('seit') or '')[11:16]}). Hier nur zum Ansehen; sobald es dort geschlossen ist, lässt es "
                "sich hier bearbeiten. Sofort weiterarbeiten: „Übernehmen …“ (dort dann nur noch Ansehen).")
            return
        if k:
            m = teilen.mitarbeiter(self.db, k)
            wer = f"{m.get('name')} ({k})" if m.get("name") else k
            if uebergabe:
                self.fremd_text.setText(f"<b>An {wer} übergeben</b> – {k} übernimmt das Angebot beim nächsten Abgleich. "
                                        "Bis dahin lässt sich die Übergabe zurücknehmen.")
                return
            offen = teilen.offen_bei(self.db, nr)
            jetzt = (f" <b>{k} hat es gerade geöffnet</b> (seit {str(offen[1])[11:16] or offen[1]})."
                     if offen else "")
            self.fremd_text.setText(f"<b>Angebot von {wer}</b> – nur zum Ansehen (Stand des letzten Abgleichs).{jetzt} "
                                    "Ändern kann es nur der Bearbeiter; zum Weiterarbeiten als eigene Kopie übernehmen "
                                    "oder die Übernahme anfragen.")

    def _anfragen(self, notiz=None):
        from . import teilen_fenster
        return teilen_fenster.anfragen(self.f, self.id, notiz)

    def _zuruecknehmen(self):
        from . import teilen_fenster
        return teilen_fenster.zuruecknehmen(self.f, self.id)

    def _server_uebernehmen(self, fragen=True):
        from . import server_dialog
        return server_dialog.uebernehmen(self.f, self.id, fragen)

    def als_kopie(self):
        """Fremdes (oder eigenes) Angebot kopieren: eigene Nummer, öffnet die Kopie."""
        neu = self.db.angebot_kopieren(self.id)
        self.f.angebote.neu_laden()
        self.f.angebot_oeffnen(neu)
        self.f.meldung(f"Kopie {self.db.angebot(neu)['nummer']} von Angebot {self.kopf.get('nummer')} angelegt.")
        return neu

    @diagnose.bedienschritt("Angebot neu laden")    # C-2026-009 Phase 7: Rechnungen je Bedienschritt
    def neu_laden(self, *_):
        # Kalkulation nur einmal je Neuladen rechnen (Übersicht, Staffeln, Nachkalkulation; Performance-Audit 22.10.2026)
        self._kalk_merken = {}
        self._anzeige_merk = None
        try:
            with tempo.abschnitt("Angebot neu laden", FEIN):
                self._neu_laden()
            with tempo.abschnitt("Angebot: Auto-Optimieren/Staffeln planen", FEIN):
                self._auto_planen()          # nutzt den eben geprüften Optimierungsstand mit (Plan C2)
                self._st_seite.planen()      # angelegte Staffeln nach Änderungen selbst neu rechnen (28.10.2026)
        finally:
            self._kalk_merken = None
        merken = getattr(self.f, "anzeige_merken", None)    # Reiterwechsel ohne Änderung: nicht neu laden (19.11.)
        if merken is not None:
            merken(self)

    # Plan Arbeitsabläufe W1: kurz nach einer Änderung selbst optimieren (nur Entwürfe, kleine Angebote, eigene)
    AUTO_PAUSE_MS = 800
    AUTO_BIS_TEILEN = 500       # darüber dauert es spürbar (1.500 Teile ≈ 1,3 s): dann weiter F9 bzw. Knopf;
                                # ab HINTERGRUND_AB_TEILEN rechnet auch das automatische Optimieren im Hintergrund

    def auto_optimieren_moeglich(self):
        """True, wenn das Angebot jetzt automatisch optimiert werden soll: Optimierung nicht aktuell, Entwurf, eigenes
        Angebot ohne Lesemodus, 1 … Einstellung 'auto_optimieren_bis' aktive Positionen, weniger als AUTO_BIS_TEILEN
        Teile, und nicht schon mit genau diesen Eingaben gescheitert."""
        grenze = self.db.einstellung("auto_optimieren_bis") or 0
        aktiv = [p for p in self.positionen if position_aktiv(p)]
        if not grenze or not aktiv or len(aktiv) > grenze or self.fremd() or self.db.nur_lesen:
            return False
        if (self.kopf.get("vorgang") or "Entwurf") != "Entwurf":
            return False        # verschickte Angebote behalten ihren Schnittplan, bis jemand von Hand optimiert
        if sum(int(rechnen._n(p.get("stueck"))) for p in aktiv) >= self.AUTO_BIS_TEILEN:
            return False
        if self.stand_optimierung() == "aktuell":
            return False
        return self._eingabe_kennung() != getattr(self, "_auto_fehlgeschlagen", None)

    def _auto_planen(self):
        if not hasattr(self, "_auto_timer"):
            self._auto_timer = QTimer(self)
            self._auto_timer.setSingleShot(True)
            self._auto_timer.timeout.connect(self.auto_optimieren)
        if self.auto_optimieren_moeglich():
            self._auto_timer.start(self.AUTO_PAUSE_MS)      # jede weitere Änderung schiebt den Lauf hinaus
            self.uebersicht_bereich.wird_berechnet()        # V7: kein vorläufiger Preis ohne Material
            if getattr(self, "kopfband", None) is not None:
                self.kopfband.vk_setzen("wird berechnet …")
        else:
            self._auto_timer.stop()

    def auto_optimieren(self):
        """Automatisch optimieren (W1), ohne Meldungsfenster. Ergebnis: True = optimiert, False = nicht nötig oder
        gescheitert (Grund in der Statuszeile, gleiche Eingaben werden nicht erneut versucht)."""
        # Dialog offen oder Zelle in Bearbeitung (Neuladen würde den Editor schließen): danach erneut versuchen
        if QApplication.activeModalWidget() is not None or \
                self.pos_ansicht.state() == QAbstractItemView.EditingState:
            self._auto_timer.start(self.AUTO_PAUSE_MS)
            return False
        if not self.auto_optimieren_moeglich():
            return False
        kennung = rechnen.eingabe_kennung(self.kopf, self.positionen, self.k, self.tabellen, self.einst)
        ok = self.optimieren(automatisch=True)
        if not ok:
            self._auto_fehlgeschlagen = kennung
            # „wird berechnet …“ wieder durch vorläufige Preise ersetzen (Design-Prüfung); _auto_planen plant für
            # dieselben Eingaben nicht noch einmal
            self.neu_laden()
        return ok

    def _neu_laden(self):
        with tempo.abschnitt("Angebot: Daten lesen", FEIN):
            a = self._daten_lesen()
        if a is None:
            return
        self._kopf_anzeigen()
        # Positionstabelle und Kalkulation rechnen dieselben Positionswerte, Schneiddaten und Stangenpreise: je
        # Neuladen einmal (Performance-Update 10.11.2026, bitgleich)
        with rechnen.merker():
            with tempo.abschnitt("Angebot: Positionstabelle rechnen", FEIN):
                self.pos_modell.rechnen()
                self._vorschlag_knopf_setzen()
            with tempo.abschnitt("Angebot: Positionen gruppieren", FEIN):
                self._gruppieren()
                leer = not self.positionen
                self.ablage_gross.setVisible(leer)
                self.pos_ansicht.setVisible(not leer)
                with tempo.abschnitt("Gruppieren: Spalten zeigen", FEIN):
                    self._spalten_zeigen()
            with tempo.abschnitt("Angebot: Ergebnisse anzeigen", FEIN):
                self._ergebnisse_anzeigen()
        self.f.reiter_titel(self)
        self.verlauf.merken()

    def position_speichern(self, p, f, wert):
        """Eingabe in der Positionstabelle mit optimistischer Sperre (Schritt 3): Versionsnummer beim Laden und
        angezeigter Wert. Inzwischen woanders geändert: Rückfrage; False = nicht gespeichert (neu geladen)."""
        pv = getattr(self, "pos_versionen", None)
        if pv is None:
            pv = self.pos_versionen = {}
        def tun(erzwingen=False, pid=p["id"], feld=f.name, wert=wert, version=pv.get(p["id"], 0),
                erwartet=p.get(f.name)):
            if erzwingen:
                pv[pid] = self.db.position_aendern(pid, feld, wert)
            else:
                pv[pid] = self.db.position_aendern(pid, feld, wert, version=version, erwartet=erwartet)
        text = f"Position {p.get('pos') or p['id']}: {f.titel}"
        vg = verbindung_waechter.vorgang(self.db, "position", p["id"], f.name, wert, version=pv.get(p["id"], 0),
                                         erwartet=p.get(f.name), text=text)      # S2: als Datei merkbar
        try:
            try:
                verbindung_waechter.speichern(self.db, tun, text, vg)
            except AenderungsKonflikt as k:
                if konflikt_dialog.fragen(k, f.titel, self) != konflikt_dialog.MEINE:
                    self.f.meldung(f"{f.titel} nicht gespeichert: inzwischen woanders geändert, neu geladen.",
                                   fehler=True)
                    QTimer.singleShot(0, self, self.neu_laden)        # nicht mitten in setData der Tabelle
                    return False
                verbindung_waechter.speichern(self.db, lambda: tun(erzwingen=True), text, dict(vg, erzwingen=True))
        except verbindung_waechter.SpaeterGespeichert:      # Schritt 5: Eingabe bleibt, wird nachgetragen
            p[f.name] = wert
            self.f.meldung(f"{f.titel}: keine Verbindung zur Datenbank – die Eingabe ist gemerkt und wird "
                           "gespeichert, sobald die Datenbank wieder erreichbar ist.", fehler=True)
            return False
        return True

    def _daten_lesen(self):
        """Angebot, Positionen, Stammdaten und Einstellungen aus der Datenbank (Teil von _neu_laden); None = Angebot
        gibt es nicht mehr."""
        # Versionsnummern VOR den Daten lesen (Schritt 3): ändert jemand dazwischen, gilt die Zeile als geändert
        self.kopf_version = self.db.version("angebote", self.id)
        self.pos_versionen = self.db.positions_versionen(self.id)
        a = self.db.angebot(self.id)
        if a is None:
            return None
        if not self.db.nur_lesen and not self.server_inhaber() and self.db.fracht_auto_nachfuehren(self.id, a):      # Haken 'Fracht automatisch berechnen': nach jeder Änderung
            a = self.db.angebot(self.id)
        self.kopf = a
        self._fremd_anzeigen()
        self.ergebnis = a["ergebnis"]
        self.positionen = self.db.positionen(self.id)
        self._alternativen_laden()
        if not self.db.nur_lesen and not self.server_inhaber():
            self._baugruppen_abgleichen()
        # festgeschriebene Materialpreise und Schneiddaten gehen den aktuellen Stammdaten vor
        self.k_aktuell, self.tabellen_aktuell = self.db.kontext(), self.db.tabellen()
        self.k, self.tabellen = rechnen.preisbasis_anwenden(a, self.k_aktuell, self.tabellen_aktuell)
        self._konturen_einteilen()
        self._baugruppen_nachrechnen()
        # mit Werten des Angebots; nach dem Angebots-PDF mit den festgeschriebenen Einstellungen (Zuschläge, Mindestpreis …)
        self.einst = rechnen.einstellungen_angebot(a, rechnen.einstellungen_fest(self.tabellen, self.db.einstellungen()))
        self.stufen = self.db.staffeln(self.id)
        self.stufen_daten = self.db.staffel_stufen(self.id)
        self.blech_daten = self.db.blech_daten()        # Richtpreis der Blechteile je Staffelstufe
        self.drehfraes_einst = self.db.drehfraes_einstellungen()    # Richtpreis der Dreh-/Frästeile je Stufe
        return a

    def _gruppieren(self):
        """Positionsliste gruppiert (D3): Einzelteile direkt unter ihrer Schweißbaugruppe (nur die Anzeige; die
        Zeilennummern im Modell bleiben), Klick auf den Zeilenkopf der Baugruppe klappt die Teile zu bzw. auf."""
        folge, zu = baugruppe.gruppen_reihenfolge(self.positionen)
        # Sätze (27.10.2026): Positionen eines Satzes zusammen, Klammer am Zeilenkopf, zuklappbar
        aus = set(zu) | {i for i, _ in baugruppe.baugruppen(self.positionen).values()}
        saetze = satzgruppen.saetze(self.positionen, aus)
        folge = satzgruppen.ordnen(folge, saetze)
        self.satz_zeilen = {ix[0]: n for n, ix in saetze.items() if len(ix) > 1}
        self.satz_zu &= set(self.satz_zeilen.values())
        self.pos_modell.satz, self.pos_modell.satz_zu = satzgruppen.info(self.positionen, saetze), self.satz_zu
        # Abschnitte (Performance-Plan 16.12.2026): Gruppieren dauerte am PC 3-12 s auch bei wenigen Positionen,
        # im Container 0,2 s; die Teilschritte zeigen im tempo.log, wo die Zeit bleibt
        with tempo.abschnitt("Gruppieren: Flächen der Sätze", FEIN):
            self.pos_modell.satz_flaeche = {n: satz_flaeche.mengen(self.positionen, n, self.k) for n in saetze}
            for i, _ in baugruppe.baugruppen(self.positionen).values():  # Schweißbaugruppen: Fläche der Einzelteile
                n = satz_menge.name(self.positionen[i])
                if n and n not in self.pos_modell.satz_flaeche:
                    self.pos_modell.satz_flaeche[n] = satz_flaeche.mengen(self.positionen, n, self.k)
        kopf = self.pos_ansicht.verticalHeader()
        self._kopf_ordnet = True        # eigenes Umsortieren ist kein Drag & Drop (_kopf_gezogen)
        try:
            with tempo.abschnitt("Gruppieren: Zeilen ordnen", FEIN):
                for v, logisch in enumerate(folge):
                    if kopf.visualIndex(logisch) != v:
                        kopf.moveSection(kopf.visualIndex(logisch), v)
        finally:
            self._kopf_ordnet = False
        self.bg_zeilen = {i: bg_id for bg_id, (i, _) in baugruppe.baugruppen(self.positionen).items()} if zu else {}
        self.bg_zu &= set(self.bg_zeilen.values())
        # Schweißbaugruppen grün wie die Sätze (Patrick 03.11.2026)
        self.pos_modell.satz.update(satzgruppen.bg_info(self.positionen, self.bg_zu))
        texte = {i: ("▸ " if b in self.bg_zu else "▾ ") + str(i + 1) for i, b in self.bg_zeilen.items()}
        texte.update({j: "└ " + str(j + 1) for j in zu})
        texte.update(satzgruppen.kopf_texte(saetze, self.satz_zu))
        # Einzelteile (weder Satz noch Baugruppe) mit eigenem Kopfband, zuklappbar (Patrick 04.11.2026, F1a/F3a)
        self.einzel_laeufe = satzgruppen.einzel_laeufe(self.positionen, folge)
        self.einzel_zeilen = {ix[0]: self.positionen[ix[0]].get("id") for ix in self.einzel_laeufe if len(ix) > 1}
        self.einzel_zu &= set(self.einzel_zeilen.values())
        einzel_zu = {i for ix in self.einzel_laeufe if self.einzel_zeilen.get(ix[0]) in self.einzel_zu
                     for i in ix[1:]}
        texte.update(satzgruppen.kopf_texte({f"einzel{n}": ix for n, ix in enumerate(self.einzel_laeufe)},
                                            {f"einzel{n}" for n, ix in enumerate(self.einzel_laeufe)
                                             if self.einzel_zeilen.get(ix[0]) in self.einzel_zu}))
        self.pos_modell.kopf_text = texte
        satz_zu = {i for n in self.satz_zu for i in saetze[n][1:]}
        with tempo.abschnitt("Gruppieren: Zeilen ein-/ausblenden", FEIN):
            for r in range(len(self.positionen)):
                self.pos_ansicht.setRowHidden(r, zu.get(r) in self.bg_zu or r in satz_zu or r in einzel_zu)
        if self.positionen:
            with tempo.abschnitt("Gruppieren: Tabelle neu zeichnen", FEIN):
                self.pos_modell.headerDataChanged.emit(Qt.Vertical, 0, len(self.positionen) - 1)
                self.pos_modell.dataChanged.emit(self.pos_modell.index(0, 0),
                                                 self.pos_modell.index(len(self.positionen) - 1,
                                                                       len(self.pos_modell.spalten) - 1))
        with tempo.abschnitt("Gruppieren: Kalkulation", FEIN):
            self._kalk_gruppieren()
        self._gruppen_knopf_setzen()
        if hasattr(self, "kopf_baender"):          # Bänder folgen der Gruppierung (Einzelteile-Abschnitte)
            with tempo.abschnitt("Gruppieren: Kopfbänder", FEIN):
                self._baender_setzen()

    def gruppen_alle(self, zu):
        """Alle Sätze und Schweißbaugruppen zu- bzw. aufklappen (Positionsliste und Kalkulation)."""
        self.satz_zu = set(self.satz_zeilen.values()) if zu else set()
        self.bg_zu = set(self.bg_zeilen.values()) if zu else set()
        self.einzel_zu = set(getattr(self, "einzel_zeilen", {}).values()) if zu else set()
        self._gruppieren()
        self._gruppen_merken()
        self._baender_setzen()

    def _gruppen_anzahl(self):
        """(Anzahl zuklappbarer Gruppen, davon zugeklappt): Sätze, Baugruppen, Abschnitte Einzelteile."""
        einzel = getattr(self, "einzel_zeilen", {})
        return (len(self.satz_zeilen) + len(self.bg_zeilen) + len(einzel),
                len(self.satz_zu) + len(self.bg_zu) + len(getattr(self, "einzel_zu", ())))

    def _gruppen_knopf_setzen(self):
        n, n_zu = self._gruppen_anzahl()
        alle_zu = n > 0 and n_zu >= n
        for knopf in getattr(self, "gruppen_knoepfe", ()):
            knopf.setVisible(n > 0)
            knopf.setText("▾ Alle aufklappen" if alle_zu else "▸ Alle zuklappen")     # kurz (Plan B4)

    def _gruppen_knopf(self):
        """Knopf „Alle Gruppen zu-/aufklappen“ (Sätze und Schweißbaugruppen, Positionsliste und Kalkulation)."""
        b = QPushButton("▸ Alle zuklappen")
        b.setToolTip("Alle Sätze und Schweißbaugruppen auf eine Zeile zuklappen bzw. wieder aufklappen. Einzeln: "
                     "Klick auf ▾/▸ im Zeilenkopf. Wird je Angebot gemerkt.")
        b.clicked.connect(self._gruppen_klick)
        b.setVisible(False)
        self.gruppen_knoepfe = getattr(self, "gruppen_knoepfe", []) + [b]
        return b

    def _gruppen_klick(self):
        n, n_zu = self._gruppen_anzahl()
        self.gruppen_alle(n_zu < n)

    def _gruppen_merken(self):
        """Zugeklappte Gruppen je Angebot merken (Einstellung ansicht_gruppen_zu, nur dieser Arbeitsplatz)."""
        if self.db.nur_lesen or not self.id:
            return
        alle = dict(self.db.einstellung("ansicht_gruppen_zu") or {})
        eintrag = dict(satz=sorted(self.satz_zu), bg=sorted(self.bg_zu), einzel=sorted(self.einzel_zu))
        if eintrag["satz"] or eintrag["bg"] or eintrag["einzel"]:
            alle[str(self.id)] = eintrag
        else:
            alle.pop(str(self.id), None)
        if len(alle) > 200:                 # nur die letzten Angebote merken
            alle = dict(list(alle.items())[-200:])
        self.db.einstellung_setzen("ansicht_gruppen_zu", alle)

    def _gruppen_laden(self):
        try:
            e = (self.db.einstellung("ansicht_gruppen_zu") or {}).get(str(self.id)) or {}
        except AttributeError:
            e = {}
        self.satz_zu, self.bg_zu = set(e.get("satz") or ()), set(e.get("bg") or ())
        self.einzel_zu = set(e.get("einzel") or ())

    def _kalk_gruppieren(self):
        """Kalkulation (kompakt und alle Spalten) wie die Positionsliste: zugeklappte Gruppen ausblenden, Zeilenkopf
        mit ▾ ▸ │ └ (Patrick 03.11.2026)."""
        kopf = getattr(self.pos_modell, "kopf_text", {}) or {}
        versteckt = {r for r in range(len(self.positionen)) if self.pos_ansicht.isRowHidden(r)}
        for liste, ansicht in ((getattr(self, "kalk", None), getattr(self, "kalk_ansicht", None)),
                               (getattr(self, "kompakt", None), getattr(self, "kompakt_ansicht", None))):
            if liste is None or ansicht is None:
                continue
            liste.kopf_text = {r: kopf[z["zeile"]] for r, z in enumerate(liste.zeilen)
                               if isinstance(z, dict) and z.get("zeile") in kopf}
            modell = ansicht.model()
            for r, z in enumerate(liste.zeilen):
                q = modell.mapFromSource(liste.index(r, 0)).row() if hasattr(modell, "mapFromSource") else r
                ansicht.setRowHidden(q, isinstance(z, dict) and z.get("zeile") in versteckt)
            if liste.zeilen:
                liste.headerDataChanged.emit(Qt.Vertical, 0, len(liste.zeilen) - 1)

    # ------------------------------------------------------- Kopfbänder je Satz und Baugruppe (04.11.2026)
    def _baender_setzen(self):
        """Kopfbänder neu (nach Rechnen und nach Zu-/Aufklappen): Titel, Summen, Farbe je Satz."""
        self.kopf_baender.clear()
        self.kopf_baender.update(satzgruppen.kopf_baender(
            self.positionen, getattr(self, "_band_zeilen", None), self.satz_zu, self.bg_zu,
            getattr(self.pos_modell, "satz_flaeche", None), getattr(self, "einzel_laeufe", ()), self.einzel_zu,
            getattr(self.pos_modell, "vorschlaege", None), getattr(self, "k", None)))
        for u in (getattr(self, "pos_unter", None), getattr(self, "kompakt_unter", None)):
            if u is not None:
                u.aktualisieren()

    def band_zeilen(self, zeile):
        """Alle Positionen, für die das Kopfband der Zeile steht (Satz bzw. Baugruppe mit Einzelteilen)."""
        k = self.kopf_baender.get(zeile)
        if not k:
            return []
        if k["art"] == "bg":
            return [zeile] + baugruppe.teile(self.positionen, k["bg_id"])
        if k["art"] == "einzel":
            return next((list(ix) for ix in getattr(self, "einzel_laeufe", ()) if ix[0] == zeile), [zeile])
        return satz_menge.satz_positionen(self.positionen, k["name"])

    def band_klick(self, zeile, art, x=99):
        """Klick auf das Kopfband: ▾/▸ klappt zu bzw. auf, sonst werden alle Positionen des Satzes markiert (dann
        wirken Zusatzarbeiten …, Stückzahl ändern usw. auf den ganzen Satz); Doppelklick öffnet „Satz bearbeiten“
        bzw. den Baugruppen-Editor; Rechtsklick markiert und öffnet das Menü."""
        k = self.kopf_baender.get(zeile)
        if not k:
            return
        if art == "klick" and x < 30:
            self._kopf_klick(zeile)
            return
        if art == "doppel":
            if k["art"] == "einzel":
                self._kopf_klick(zeile)
            elif k["art"] == "bg":
                self.baugruppe_bearbeiten([zeile])
            else:
                self.satz_bearbeiten(satz=k["name"])
            return
        sm = self.pos_ansicht.selectionModel()
        sm.clearSelection()
        for r in self.band_zeilen(zeile):
            sm.select(self.pos_modell.index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        sm.setCurrentIndex(self.pos_modell.index(zeile, 0), QItemSelectionModel.NoUpdate)

    def _kompakt_position(self, r):
        modell = self.kompakt_ansicht.model()
        q = modell.mapToSource(modell.index(r, 0)).row() if hasattr(modell, "mapToSource") else r
        z = self.kompakt.zeilen[q] if 0 <= q < len(self.kompakt.zeilen) else None
        return z.get("zeile") if isinstance(z, dict) else None

    def _kompakt_band_klick(self, r, art, x=99):
        zeile = self._kompakt_position(r)
        if zeile is None:
            return
        if art == "klick" and x < 30:
            self._kopf_klick(zeile)
        elif art == "doppel":
            self.zur_position(zeile=zeile)

    def uebersicht_zeigen(self, an):
        """Übersicht rechts ein- bzw. ausblenden (» im Titel, « bzw. Klick im schmalen Streifen), gemerkt je Platz."""
        self.uebersicht_rahmen.setVisible(bool(an))
        band = getattr(self, "kopfband", None)
        self.uebersicht_streifen.setVisible(not an and band is None)    # mit Kopfband kein Streifen (Phase 3)
        if self.uebersicht_knopf.isChecked() != bool(an):
            self.uebersicht_knopf.setChecked(bool(an))
        if band is not None and band.uebersicht.isChecked() != bool(an):
            band.uebersicht.setChecked(bool(an))
        if not self.db.nur_lesen:
            self.db.einstellung_setzen(UEBERSICHT_EINSTELLUNG, bool(an))

    def _kalk_kopf_klick(self, ansicht, liste, r):
        modell = ansicht.model()
        q = modell.mapToSource(modell.index(r, 0)).row() if hasattr(modell, "mapToSource") else r
        if 0 <= q < len(liste.zeilen) and isinstance(liste.zeilen[q], dict) and liste.zeilen[q].get("zeile") is not None:
            self._kopf_klick(liste.zeilen[q]["zeile"])

    def _kopf_klick(self, zeile):
        """Zeilenkopf einer Schweißbaugruppe: ihre Einzelteile zu- bzw. aufklappen (D3)."""
        bg_id = getattr(self, "bg_zeilen", {}).get(zeile)
        satz = getattr(self, "satz_zeilen", {}).get(zeile)
        einzel = getattr(self, "einzel_zeilen", {}).get(zeile)
        if einzel and not bg_id and not satz:
            self.einzel_zu ^= {einzel}
            self._gruppieren()
            self._gruppen_merken()
            self._baender_setzen()
            return
        if bg_id:
            self.bg_zu ^= {bg_id}
            self._gruppieren()
            self._gruppen_merken()
        elif satz:
            self.satz_zu ^= {satz}
            self._gruppieren()
            self._gruppen_merken()
        if bg_id or satz:
            self._baender_setzen()

    def _baugruppen_abgleichen(self):
        """Satz, Stück je Satz und Stückzahl der Schweißbaugruppen und ihrer Teile folgen der Struktur
        (baugruppe.abgleich), z. B. nach geänderter Anzahl Baugruppen. Ohne Baugruppen ändert sich nichts."""
        aenderungen = baugruppe.abgleich(self.positionen)
        for i, feld, wert in aenderungen:
            self.db.position_aendern(self.positionen[i]["id"], feld, wert)
        if aenderungen:
            self.positionen = self.db.positionen(self.id)
            self.f.meldung(f"Stückzahlen von {len({i for i, _, _ in aenderungen})} Position(en) an die "
                           "Schweißbaugruppe angepasst.")

    def bg_automatik_moeglich(self):
        """True, wenn Schweißbaugruppen sich hier selbst nachrechnen dürfen: eigener Entwurf ohne Lesemodus
        (verschickte Angebote ändern ihren Preis nicht von selbst)."""
        return bool(self.id) and not (self.fremd() or self.db.nur_lesen) \
            and (self.kopf.get("vorgang") or "Entwurf") == "Entwurf"

    def _baugruppen_nachrechnen(self):
        """Vorkalkulation automatisch außerhalb des Baugruppen-Editors (Plan Schweißbaugruppe 10.11.2026, A1, A3, A4):
        hat sich an den Einzelteilen einer Baugruppe mit 'Vorkalkulation automatisch' etwas geändert (Profil, Länge,
        Werkstoff, Stück je Baugruppe, Teil dazu oder weg, STEP neu eingelesen) oder liefern die Stammdaten für
        ungeprüfte Nahtgruppen andere Kennwerte, werden die Vorschläge neu gerechnet (vorkalk.nachfuehren). Werte
        von Hand und bestätigte bleiben; jede Änderung wird gemeldet. Die erste Sicht auf ein Angebot merkt nur den
        Stand der Teile."""
        alt = getattr(self, "_bg_kennung", None)
        self._bg_kennung = neu = {}
        gruppen = baugruppe.baugruppen(self.positionen)
        if not gruppen:
            return
        darf = self.bg_automatik_moeglich()
        vorgabe = self.db.einstellung("schweiss_vk_step") == "ja"
        einst = saetze = None
        texte = []
        for bg_id, (i, bg) in gruppen.items():
            neu[bg_id] = vorkalk.teile_kennung(bg, self.positionen)
            if not darf or not baugruppe.vk_auto(bg, vorgabe):
                continue
            teile_neu = alt is not None and bg_id in alt and alt[bg_id] != neu[bg_id]
            if not teile_neu and not any(vorkalk.naht_offen(nt) and baugruppe.stand_veraltet(nt, self.tabellen)
                                         for nt in bg["naehte"]):
                continue
            p = self.positionen[i]
            einst = einst or self._vk_einstellungen()
            try:
                r = vorkalk.nachfuehren(p, self.positionen, self.tabellen, einst, self.k) if teile_neu else None
                if r is None:               # nur die Kennwerte der Stammdaten (A3)
                    n_neu, _ = vorkalk.kennwerte_nachfuehren(bg, self.tabellen)
                    r = dict(bg=bg, geaendert=bool(n_neu),
                             aenderungen=[f"Kennwerte aus den Stammdaten: {n_neu} Nahtgruppe(n)"])
            except Exception as e:  # noqa: BLE001 – die Automatik darf das Laden des Angebots nie verhindern
                from . import protokoll
                protokoll.info(f"Schweißbaugruppe nachrechnen übersprungen: {type(e).__name__}: {e}")
                continue
            if r["bg"] is None or not r["geaendert"]:
                continue
            saetze = saetze or self._saetze()
            vorher = baugruppe.rechnen(p, self.tabellen, saetze)
            text = baugruppe.speichern(r["bg"])
            self.db.position_aendern(p["id"], "baugruppe", text)
            nachher = baugruppe.rechnen(dict(p, baugruppe=text), self.tabellen, saetze)
            diff = (nachher["eigen"] + nachher["fremd"]) - (vorher["eigen"] + vorher["fremd"])
            texte.append(f"Schweißbaugruppe {baugruppe.name(p)}: {len(r['aenderungen'])} Vorschlag/Vorschläge neu"
                         + (f", {'+' if diff > 0 else '−'}{abs(diff):.2f} € je Baugruppe".replace(".", ",")
                            if abs(diff) >= 0.005 else ", Preis unverändert"))
        if texte:
            self.positionen = self.db.positionen(self.id)
            self.f.meldung("Automatisch nachgerechnet – " + "; ".join(texte) + ".")

    def baugruppen_alle_nachrechnen(self):
        """Alle Schweißbaugruppen des Angebots auf einmal nachrechnen (Plan Schweißbaugruppe Teil 2, A7), z. B. nach
        geänderten Stammdaten: Nahtlängen aus den Teilen, Vorschläge der Vorkalkulation und Kennwerte ungeprüfter
        Nahtgruppen (vorkalk.nachfuehren). Werte von Hand und bestätigte bleiben. Baugruppen ohne „Vorkalkulation
        automatisch“ bekommen nur die neuen Kennwerte, keine neuen Vorschläge. Meldung mit Vorher-Nachher-Liste
        (Bericht) und Rückgängig. Ergebnis: [(Name, vorher €, nachher €)] der geänderten Baugruppen."""
        gruppen = baugruppe.baugruppen(self.positionen)
        if not gruppen:
            self.f.meldung("Dieses Angebot hat keine Schweißbaugruppen.")
            return []
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Nur lesend geöffnet: Schweißbaugruppen werden nicht nachgerechnet.", fehler=True)
            return []
        self.schweiss_richtwerte_auto()
        vorgabe = self.db.einstellung("schweiss_vk_step") == "ja"
        einst, saetze = self._vk_einstellungen(), self._saetze()
        liste, gleich, zeilen = [], 0, []
        self.verlauf.merken()
        for _bg_id, (i, bg) in gruppen.items():
            p = self.positionen[i]
            try:
                if baugruppe.vk_auto(bg, vorgabe):
                    r = vorkalk.nachfuehren(p, self.positionen, self.tabellen, einst, self.k)
                else:
                    vorher_text = baugruppe.speichern(bg)
                    n_neu, _ = vorkalk.kennwerte_nachfuehren(bg, self.tabellen)
                    r = dict(bg=bg, geaendert=baugruppe.speichern(bg) != vorher_text,
                             aenderungen=[f"Kennwerte aus den Stammdaten: {n_neu} Nahtgruppe(n)"] if n_neu else [])
            except Exception as e:  # noqa: BLE001 – eine kaputte Baugruppe hält die anderen nicht auf
                zeilen.append(f"{baugruppe.name(p)}: übersprungen ({type(e).__name__}: {e})")
                continue
            if r["bg"] is None or not r["geaendert"]:
                gleich += 1
                continue
            v = baugruppe.rechnen(p, self.tabellen, saetze)
            text = baugruppe.speichern(r["bg"])
            self.db.position_aendern(p["id"], "baugruppe", text)
            n = baugruppe.rechnen(dict(p, baugruppe=text), self.tabellen, saetze)
            alt, neu = v["eigen"] + v["fremd"], n["eigen"] + n["fremd"]
            liste.append((baugruppe.name(p), alt, neu))
            zeilen.append(f"{baugruppe.name(p)}: {alt:.2f} € → {neu:.2f} € je Baugruppe".replace(".", ",")
                          + (" (" + "; ".join(r["aenderungen"][:4]) + ")" if r["aenderungen"] else ""))
        if not liste:
            self.f.meldung(f"Alle {len(gruppen)} Schweißbaugruppe(n) sind aktuell: nichts geändert.",
                           bericht=("Schweißbaugruppen nachrechnen", "\n".join(zeilen)) if zeilen else None)
            return []
        self.neu_laden()
        diff = sum(n - a for _, a, n in liste)
        self.rueckgaengig_anbieten(
            f"{len(liste)} Schweißbaugruppe(n) nachgerechnet"
            + (f", {gleich} unverändert" if gleich else "")
            + (f": zusammen {'+' if diff > 0 else '−'}{abs(diff):.2f} € je Baugruppe".replace(".", ",")
               if abs(diff) >= 0.005 else ": Preise unverändert") + ".",
            bericht=("Schweißbaugruppen nachrechnen", "\n".join(zeilen)))
        return liste

    def _konturen_einteilen(self):
        """Konturklassen neu einteilen, wenn die Regel (Grenzen und Faktoren der Maschine, Wandstärke des Profils) nicht
        die ist, mit der die Konturliste der Position eingeteilt wurde (andere Maschine oder anderes Profil gewählt,
        Grenzen in den Stammdaten geändert)."""
        m = rechnen.maschine(self.kopf, self.k)
        if m is None:
            return
        # Maschine je Position (MACH-006): Grenzen der Maschine der Position; eine unbekannte abweichende Maschine
        # teilt nicht neu ein (FEHLER im Status, nie still mit der Kopfmaschine)
        neu = [(p, z) for p in self.positionen
               if (mp := rechnen.maschine(rechnen.kopf_von(p, self.kopf), self.k)) is not None
               and (z := rechnen.konturklassen_neu(p, mp, rechnen.wand_position(p, self.k)))]
        for p, z in neu:
            for feld, wert in z.items():
                self.db.position_aendern(p["id"], feld, wert)
        if neu:
            self.positionen = self.db.positionen(self.id)
            self.f.meldung(f"Konturklassen von {len(neu)} Position(en) mit den Grenzen der Maschine "
                           f"{self.kopf.get('maschine')} ({neu[0][1]['kontur_grenzen']}) neu eingeteilt.")

    def _kopf_anzeigen(self):
        self._laden = True
        try:
            self.kopf_bereich.anzeigen()
            self.kopf_bereich.kopf_aufklappen(self.kopf_bereich.seitlich or not self.kopf_bereich.kopf_ausgefuellt(),
                                              automatisch=True)
        finally:
            self._laden = False
        self.streifen_aktualisieren()

    def resizeEvent(self, ereignis):
        super().resizeEvent(ereignis)
        self.spalten_anwenden(ereignis.size().width())
        self.kopf_bereich.breite_anpassen(ereignis.size().width(), ereignis.size().height())

    def drei_spalten(self, breite=None):
        """Soll die Angebotsseite dreispaltig sein (Einstellung bzw. ab DREI_SPALTEN_AB px Seitenbreite)?"""
        modus = self.db.einstellung(DREI_SPALTEN_EINSTELLUNG) or "automatisch"
        if modus in ("drei", "zwei"):
            return modus == "drei"
        return (breite if breite is not None else self.width()) >= DREI_SPALTEN_AB

    def links_offen_gemerkt(self):
        """Soll die linke Spalte beim Reiter Positionen offen stehen? Gemerkte Wahl (« / », Strg+Umschalt+L), bei
        einem Angebot ohne Kunden immer (neues Angebot: Kopf ausfüllen)."""
        return self.db.einstellung(LINKS_OFFEN_EINSTELLUNG) is True or not self.kopf.get("kunde")

    def _links_nach_reiter(self):
        """Dreispaltig: beim Reiter Positionen die linke Spalte wie gemerkt zeigen (Vorgabe eingeklappt), bei den
        übrigen (breiten) Reitern einklappen. Ein Aufklappen von Hand bei einem breiten Reiter gilt, bis der Reiter
        wechselt."""
        if self.kopf_bereich.seitlich:
            self.links_zeigen(self.reiter.currentWidget() is self.pos_seite and self.links_offen_gemerkt())

    def links_umschalten(self):
        """Strg+Umschalt+L bzw. Ansicht → Angebotskopf, Kalkulation und Fracht links: linke Spalte auf- oder
        einklappen. Zweispaltig stehen die Bereiche zugeklappt über den Positionen: dann nur ein Hinweis."""
        if not self.kopf_bereich.seitlich:
            self.f.meldung("Angebotskopf, Kalkulation und Fracht stehen über den Positionen (zweispaltige Ansicht) und "
                           "werden dort einzeln auf- und zugeklappt.")
            return False
        self.links_zeigen(not self.oben_rahmen.isVisibleTo(self), von_hand=True)
        return True

    def streifen_aktualisieren(self):
        """Kurzinfo im eingeklappten Streifen (Nummer, Kunde, Warnpunkt) auf den Stand des Kopfs bringen."""
        if hasattr(self, "links_streifen"):
            self.links_streifen.info_setzen(*self.kopf_bereich.streifen_info())

    def links_zeigen(self, an, von_hand=False):
        """Linke Spalte (Kopf, Kalkulation, Fracht) dreispaltig zeigen oder auf den schmalen Streifen einklappen.
        von_hand beim Reiter Positionen: Wahl für alle Angebote merken (LINKS_OFFEN_EINSTELLUNG)."""
        if not self.kopf_bereich.seitlich:
            self.links_streifen.hide()
            return
        if von_hand and self.reiter.currentWidget() is self.pos_seite and not self.db.nur_lesen:
            self.db.einstellung_setzen(LINKS_OFFEN_EINSTELLUNG, True if an else None)
        if an == self.oben_rahmen.isVisibleTo(self) and an != self.links_streifen.isVisibleTo(self):
            return
        if not an:
            self._links_breite = self.mitte.sizes()[0] or getattr(self, "_links_breite", LINKS_BREIT)
        self.oben_rahmen.setVisible(an)
        self.links_streifen.setVisible(not an)
        if an:
            g = sum(self.mitte.sizes())
            links = max(getattr(self, "_links_breite", LINKS_BREIT), LINKS_BREIT)
            if g > links + 400:
                self.mitte.setSizes([links, g - links])
            self.links_einpassen()

    def links_einpassen(self):
        """Dreispaltig: die linke Spalte so breit ziehen wie Kopf, Kalkulation und Fracht samt senkrechter
        Bildlaufleiste es brauchen, auch nach dem Aufklappen einer Gruppe (kein waagrechter Bildlauf links). Nur über
        die Teilung, nicht als Mindestbreite: das Fenster selbst wird dadurch nicht breiter."""
        kb = self.kopf_bereich
        if not kb.seitlich:
            return
        noetig = kb.minimumSizeHint().width() + self.oben_rahmen.verticalScrollBar().sizeHint().width() + 2
        groessen = self.mitte.sizes()
        if len(groessen) == 2 and 0 < groessen[0] < noetig and sum(groessen) - noetig >= 400:
            self.mitte.setSizes([noetig, sum(groessen) - noetig])

    def eventFilter(self, objekt, e):
        if objekt is self.kopf_bereich and e.type() == QEvent.LayoutRequest:
            QTimer.singleShot(0, self, self.links_einpassen)
        elif objekt is getattr(self, "pos_seite", None) and e.type() == QEvent.Resize:
            self.detail_lage(e.size().width())
        return super().eventFilter(objekt, e)

    def detail_lage(self, breite):
        """Detailpanel rechts neben der Positionsliste ab DETAIL_RECHTS_AB px Breite, sonst darunter (P4b)."""
        from .positions_detail import DETAIL_RECHTS_AB
        d = self.pos_detail
        rechts = breite >= DETAIL_RECHTS_AB
        if rechts == d.rechts:
            return
        sichtbar = not d.isHidden()
        self.pos_seite.layout().removeWidget(d)
        self.pos_mitte.removeWidget(d)
        d.lage_setzen(rechts)
        if rechts:
            self.pos_mitte.addWidget(d)
        else:
            self.pos_seite.layout().insertWidget(self.pos_seite.layout().indexOf(self.ablage_gross), d)
        d.setVisible(sichtbar)
        QTimer.singleShot(0, self, self.detail_zeigen)

    def spalten_anwenden(self, breite=None):
        """Kopf, Kalkulation und Fracht als linke Spalte (dreispaltig) oder über den Positionen (zweispaltig)."""
        drei = self.drei_spalten(breite)
        kb = self.kopf_bereich
        if drei == kb.seitlich:
            return
        if drei:
            self.mitte.insertWidget(0, self.oben_rahmen)
            self.oben_rahmen.setMinimumHeight(0)
        else:
            self.teiler.insertWidget(0, self.oben_rahmen)
            self.oben_rahmen.setMinimumHeight(24)
        self.oben_rahmen.show()
        kb.seitlich_setzen(drei)
        if drei:
            kb.kopf_aufklappen(True, automatisch=True)
            b = self.mitte.width() or (breite or self.width()) - UEBERSICHT_BREIT
            links = max(LINKS_BREIT, kb.minimumSizeHint().width() + 30)
            self.mitte.setSizes([links, max(b - links, 400)])
            self.links_einpassen()
            self.mitte.setStretchFactor(0, 0)
            self.mitte.setStretchFactor(1, 1)
            self._links_nach_reiter()
        else:
            self.links_streifen.hide()
            # zurück auf zwei Spalten: ausgefüllten Kopf wieder zuklappen wie beim Öffnen (nur wenn nicht von Hand gewählt)
            kb.kopf_aufklappen(not kb.kopf_ausgefuellt(), automatisch=True)
            self.teiler.setStretchFactor(0, 0)
            self.teiler.setStretchFactor(1, 1)
            self.oben_anpassen()

    def showEvent(self, ereignis):
        super().showEvent(ereignis)
        QTimer.singleShot(0, self, self.detail_zeigen)     # erst sichtbar kann die erste Position gewählt werden
        if not getattr(self, "_teiler_gesetzt", False):
            self._teiler_gesetzt = True
            b = self.spalten.width()
            self.spalten_anwenden()
            drei = self.kopf_bereich.seitlich        # dreispaltig: Übersicht schmal bis 2100 px, Mitte breiter
            rechts = UEBERSICHT_BREIT if b >= (2100 if drei else 1700) else UEBERSICHT_MIN
            self.spalten.setSizes([max(b - rechts, 400), rechts])
            if drei:
                links = max(LINKS_BREIT, self.kopf_bereich.minimumSizeHint().width() + 30)
                self.mitte.setSizes([links, max(b - rechts - links, 400)])
            if self.teiler.height() < 700 and self.db.einstellung(KALK_OFFEN_EINSTELLUNG) is None:   # kleiner Bildschirm
                self.kopf_bereich.kalkulation_aufklappen(False)
            self._oben_anpassen_jetzt()

    def oben_anpassen(self):
        """Oberen Teil (Kopf, Kalkulation, Fracht) so hoch wie nötig, höchstens gut die Hälfte; nach dem Auf- oder
        Zuklappen des Angebotskopfs. Dreispaltig steht er links über die ganze Höhe (nichts anzupassen)."""
        if getattr(self, "_teiler_gesetzt", False) and not self.kopf_bereich.seitlich:
            QTimer.singleShot(0, self, self._oben_anpassen_jetzt)      # erst nach dem Layout des Auf- oder Zuklappens

    def _oben_anpassen_jetzt(self):
        if self.kopf_bereich.seitlich:
            return
        h = self.teiler.height()
        self.kopf_bereich.adjustSize()
        oben = min(self.kopf_bereich.sizeHint().height() + 6, int(h * 0.55))
        self.teiler.setSizes([oben, max(h - oben, 200)])

    def _kopf_speichern(self, fd, wert):
        if self._laden or wert == self.kopf.get(fd.name):
            return
        vorher = self._verkauf() if fd.name in KALK_NAMEN or fd.name == "mindestpreis_anwenden" else None
        def tun(erzwingen=False, aid=self.id, feld=fd.name, wert=wert, version=getattr(self, "kopf_version", None),
                erwartet=self.kopf.get(fd.name)):
            if erzwingen:
                self.kopf_version = self.db.angebot_aendern(aid, feld, wert)
            else:
                self.kopf_version = self.db.angebot_aendern(aid, feld, wert, version=version, erwartet=erwartet)
        text = f"Angebot {self.kopf.get('nummer') or self.id}: {fd.titel}"
        vg = verbindung_waechter.vorgang(self.db, "angebot", self.id, fd.name, wert,       # S2: als Datei merkbar
                                         version=getattr(self, "kopf_version", None), erwartet=self.kopf.get(fd.name),
                                         text=text)
        try:
            try:
                verbindung_waechter.speichern(self.db, tun, text, vg)
            except AenderungsKonflikt as k:      # Schritt 3: nichts still überschreiben
                if konflikt_dialog.fragen(k, fd.titel, self) != konflikt_dialog.MEINE:
                    self.f.meldung(f"{fd.titel} nicht gespeichert: inzwischen woanders geändert, neu geladen.",
                                   fehler=True)
                    QTimer.singleShot(0, self, self.neu_laden)
                    return
                verbindung_waechter.speichern(self.db, lambda: tun(erzwingen=True), text, dict(vg, erzwingen=True))
        except verbindung_waechter.SpaeterGespeichert:      # Schritt 5: Eingabe bleibt, wird nachgetragen
            self.kopf[fd.name] = wert
            self.f.meldung(f"{fd.titel}: keine Verbindung zur Datenbank – die Eingabe ist gemerkt und wird "
                           "gespeichert, sobald die Datenbank wieder erreichbar ist.", fehler=True)
            return
        except ValueError as e:
            self.f.meldung(str(e), fehler=True)
            self._kopf_anzeigen()
            return
        meldung = f"{fd.titel} gespeichert."
        if fd.name == "stange" and wert and not getattr(self, "_laden", False):     # aus Nacharbeit lernen (E5)
            from . import nacharbeit
            if nacharbeit.merken(self.db, self.kopf.get("kundennr"), self.id, "stange", wert):
                self.neu_laden()
                nacharbeit.anbieten(self, "stange", wert)
                return
        a = self.db.angebot(self.id) or {}
        if fd.name.startswith("lieferzeit") and a.get("lieferzeit_art") == "Lieferdatum" and a.get("lieferzeit_wert") \
                and a["lieferzeit_wert"] < (a.get("datum") or ""):
            meldung += " Achtung: Das Lieferdatum liegt vor dem Angebotsdatum."
        self.neu_laden()
        if vorher is not None:          # Kalkulationswert: was sich am Preis ändert, in der Statuszeile
            meldung += f" {preis_aenderung(vorher, self._verkauf())}"
        zu_lang = self.stange_zu_lang() if fd.name in ("stange", "maschine") else None
        if zu_lang:                     # Nesting-Test 29.11.2026: 12000 mm bei T03 (max. 6500) ohne Warnung
            self.f.meldung(meldung + " " + zu_lang, fehler=True)
            if not self.f.stumm and QApplication.platformName() != "offscreen":
                bausteine.warnen(self, fd.titel, zu_lang)
            return
        self.f.meldung(meldung)

    def stange_zu_lang(self):
        """Warntext, wenn die Stangenlänge des Angebots länger ist als die max. Stangenlänge der Maschine, sonst
        None. Die Positionen bekommen dann FEHLER (kein Material, kein Schnittplan)."""
        m = rechnen.maschine(self.kopf, self.k) or {}
        maxw, stange = rechnen._n(m.get("max_stange")), rechnen._n(self.kopf.get("stange"))
        if not maxw or not stange or stange <= maxw + 1e-6:
            return None
        return (f"Achtung: Stangenlänge {_z(stange, 0)} mm ist länger als die max. Stangenlänge der Maschine "
                f"{self.kopf.get('maschine') or ''} ({_z(maxw, 0)} mm). Diese Stange lässt sich nicht laden: "
                "Material und Schnittplan fehlen, der Preis ist unvollständig. Bitte höchstens "
                f"{_z(maxw, 0)} mm eingeben (längere Lieferlängen schneidet der Lieferant zu).")

    def lieferzeit_speichern(self, text):
        """Lieferzeit aus dem einen Feld im Angebotskopf (Verbesserungsplan 06.11.2026, E3): Art, Wert und Zusatz
        erkennen und speichern; ungültige Angaben (KW 60, 31.02.) melden und den alten Stand zeigen."""
        from .angebot import lieferzeit_lesen
        if self._laden:
            return
        try:
            art, wert, zusatz = lieferzeit_lesen(text, self.kopf.get("datum"))
        except ValueError as e:
            self.f.meldung(str(e), fehler=True)
            self._kopf_anzeigen()
            return
        neu = dict(lieferzeit_art=art, lieferzeit_wert=wert, lieferzeit_zusatz=zusatz)
        if all(neu[n] == self.kopf.get(n) for n in neu):
            self._kopf_anzeigen()           # gleiche Angabe, nur anders geschrieben: Kurzform zeigen
            return
        try:
            self.db.angebot_aendern(self.id, "lieferzeit_wert", None)
            self.db.angebot_aendern(self.id, "lieferzeit_art", art)
            self.db.angebot_aendern(self.id, "lieferzeit_wert", wert)
            self.db.angebot_aendern(self.id, "lieferzeit_zusatz", zusatz)
        except ValueError as e:
            self.f.meldung(str(e), fehler=True)
        meldung = "Lieferzeit gespeichert."
        if art == "Lieferdatum" and wert and wert < (self.kopf.get("datum") or ""):
            meldung += " Achtung: Das Lieferdatum liegt vor dem Angebotsdatum."
        self.neu_laden()
        self.f.meldung(meldung)

    # UI-Masterplan P4a: 44 Einträge unter „Ausgaben“ in Gruppen statt einer langen Liste. Dieselben QAction-Objekte
    # (Kürzel, Sichtbarkeit, Befehlssuche bleiben); oben bleiben Angebots-Check, Ordner und Austausch.
    AUSGABEN_GRUPPEN = (
        ("Versenden und Abschluss", ("Angebot per E-Mail …", "Fertigstellen (PDF, E-Mail, Verschickt) …",
                                     "Angebotsdokument erstellen …", "Auftragsbestätigung (PDF)", "Freigeben (Admin) …",
                                     "Rückfrage an Kunden …", "Nachfassen vermerken …", "Wiedervorlage …",
                                     "Dokumentenablage / PPEASE-Verknüpfung …")),
        ("Dokumente und Export", ("Kalkulation (PDF)", "Werkstattpapiere (PDF)", "Prüfplan / Messprotokoll (PDF) …",
                                  "Lieferschein …", "Etiketten mit QR-Code (PDF) …", "Palettenbegleitschein …",
                                  "Teilebilder je Position (PNG) …", "Übergabe an CAM (Ordner) …", "CSV-Export")),
        ("Material und Einkauf", ("Materialanfrage (E-Mail)", "Lieferantenangebote …",
                                  "Verlauf der Lieferanten-Anfragen …", "Material aus Lager …")),
        ("Prüfen und Vergleichen", ("Mit voriger Fassung vergleichen …", "Warum teurer? Positionen vergleichen …",
                                    "Angebotsvarianten A–E …", "Preisleiter …", "Varianten vergleichen …",
                                    "Als Referenzangebot festhalten")),
        ("Positionen und Fertigung", ("Position als Vorlage speichern …", "Bauteilbibliothek …",
                                      "Teilefamilie aus Position …", "Füllteile vorschlagen …",
                                      "Arbeitsgänge vorschlagen …", "Schneidweg berechnen …", "Schweißnaht …",
                                      "Fertigungsstatus …", "Reklamation erfassen …")),
    )

    def _ausgaben_gruppieren(self, menue):
        nach_text = {a.text().replace("&", ""): a for a in menue.actions() if a.text()}
        self.ausgaben_gruppen = {}
        gruppen = []
        for titel, texte in self.AUSGABEN_GRUPPEN:
            sub = QMenu(titel, menue)
            sub.setToolTipsVisible(True)
            for t in texte:
                a = nach_text.pop(erp_t(t) if "PPEASE" in t else t, None)
                if a is not None:
                    menue.removeAction(a)
                    sub.addAction(a)
            if sub.actions():
                self.ausgaben_gruppen[titel] = sub
                gruppen.append(sub)
        oben = (self.check_aktion, getattr(self, "ausgabe_bereich_aktion", None))
        rest = [a for a in menue.actions() if a not in oben and not a.isSeparator()]
        for a in menue.actions():
            if a not in oben:
                menue.removeAction(a)
        for sub in gruppen:                 # Reihenfolge: Angebots-Check, Gruppen, Trennstrich, Ordner/Austausch
            menue.addMenu(sub)
        if rest:
            menue.addSeparator()
            for a in rest:
                menue.addAction(a)

        def leere_ausblenden():
            for sub in self.ausgaben_gruppen.values():
                sub.menuAction().setVisible(any(a.isVisible() for a in sub.actions()))
        menue.aboutToShow.connect(leere_ausblenden)

    def ausgabe_bereich(self, zeigen=True):
        """Fenster „Ausgaben“ (UI 3.0, U4): Gruppen, Vorschau, Ausführen. zeigen=False: nur bauen (Tests)."""
        from .angebot_ausgabebereich import AusgabeBereich
        d = AusgabeBereich(self)
        if zeigen:
            d.exec()
        return d

    def ausgaben_aktionen(self):
        """Alle Einträge unter „Ausgaben“, auch die in den Gruppen (für Befehlssuche und Tests)."""
        def flach(m):
            for a in m.actions():
                if a.menu() is not None and a.menu() in self.ausgaben_gruppen.values():
                    yield from flach(a.menu())
                else:
                    yield a
        return list(flach(self.weitere.menu()))

    def _vorige_fassung(self):
        from . import fassung_vergleich
        try:
            return fassung_vergleich.vorgaenger(self.db, self.id)
        except Exception:
            return None

    def fassung_vergleichen(self, zeigen=True):
        """Ausgaben → Mit voriger Fassung vergleichen … (Vorschlag F2). Ergebnis: Vergleich oder None."""
        from . import fassung_vergleich
        alt = self._vorige_fassung()
        if alt is None:
            self.f.meldung("Es gibt keine vorige Fassung dieses Angebots.", fehler=True)
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            v = fassung_vergleich.vergleich(self.db, alt, self.id)
        finally:
            QApplication.restoreOverrideCursor()
        if zeigen and not self.f.stumm:
            from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout as VBox
            d = QDialog(self)
            d.setWindowTitle(f"Fassungen vergleichen: {v['alt']} → {v['neu']}")
            d.resize(980, 460)
            text = QTextBrowser()
            nur = QCheckBox("Nur Änderungen")
            nur.setChecked(True)
            text.setHtml(fassung_vergleich.html(v, True))
            nur.toggled.connect(lambda an: text.setHtml(fassung_vergleich.html(v, an)))
            k = QDialogButtonBox(QDialogButtonBox.Close)
            k.rejected.connect(d.reject)
            lay = VBox(d)
            lay.addWidget(nur)
            lay.addWidget(text)
            lay.addWidget(k)
            d.exec()
        return v

    def maschinen_vergleich_liste(self):
        """Ergebnis von maschinen_vergleich.vergleich für dieses Angebot (ohne Speichern; gleiche Eingaben: das
        gemerkte Ergebnis, auch aus dem Angebots-Check)."""
        from . import maschinen_vergleich
        return maschinen_vergleich.vergleich(*self._mv_eingaben())

    def _mv_eingaben(self, fest=False):
        """Eingaben des Maschinenvergleichs. fest=True: Kopien und Zeitbasis vorab gelesen, damit ein Hintergrund-
        Thread ohne Datenbank und ohne die Objekte des Fensters rechnet (gleicher Schlüssel, gleiches Ergebnis)."""
        einst = self.db.einstellungen()
        if not fest:
            return self.kopf, self.positionen, self.k_aktuell, self.tabellen_aktuell, einst, self.db.zeitbasis_vorgabe
        zb = {m: self.db.zeitbasis_vorgabe(m) for m in self.k_aktuell.maschinen} if self.kopf.get("zeitbasis") else {}
        return (rechnen.kopie(self.kopf), rechnen.kopie(self.positionen), self.k_aktuell, self.tabellen_aktuell, einst,
                zb.get if zb else None)

    def maschinen_vergleichen(self, waehlen=None):
        """Knopf „Maschinen vergleichen …“ (Vorschlag F1). waehlen = Maschine ohne Fenster übernehmen (Tests), False =
        nur rechnen. Ergebnis: Liste je Maschine."""
        from . import terminplan
        from .angebot import KOPF
        if not any(position_aktiv(p) and p.get("profil_id") for p in self.positionen):
            self.f.meldung("Maschinen vergleichen: keine Rohrlaserteile im Angebot.", fehler=True)
            return []
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            liste = self.maschinen_vergleich_liste()
            termine = {}
            if self.ergebnis and funktionen.an("funktion_auslastung", self.db):
                try:
                    from . import auslastung
                    aus = auslastung.berechnen(self.db, wochen=terminplan.WOCHEN)
                    for z in liste:
                        if z["moeglich"]:
                            t = terminplan.fruehester(self.db, self.id, auslast=aus, maschine=z["maschine"],
                                                      laser_h=z["laser_h"])
                            termine[z["maschine"]] = (f"KW {t.datum.isocalendar()[1]} ({t.datum:%d.%m.})"
                                                      if t and t.datum else "nicht frei")
                except Exception:          # Termin ist Zusatz; der Preisvergleich zählt
                    termine = {}
        finally:
            QApplication.restoreOverrideCursor()
        if waehlen is None and not self.f.stumm:
            from .maschinen_vergleich_dialog import MaschinenVergleich
            d = MaschinenVergleich(self, liste, self.kopf.get("maschine"), termine)
            waehlen = d.gewaehlt if d.exec() else None
        if waehlen and waehlen != self.kopf.get("maschine") and not (self.fremd() or self.db.nur_lesen):
            self._kopf_speichern(next(f for f in KOPF if f.name == "maschine"), waehlen)
            self.optimieren(automatisch=True)
        return liste

    # Stabilitäts-Auftrag 18.11.2026 (D1): der Maschinenvergleich rechnet das Angebot auf jeder Maschine (4,8 s bei 38
    # Positionen). Im Angebots-Check nach einer Änderung läuft er darum im Hintergrund; der Hinweis kommt nach, sobald
    # er fertig ist (Ergebnis wie vorher, nur später). None = im Programm ja, ohne Bildschirm (Tests) sofort.
    MASCHINEN_HINTERGRUND = None

    def _maschinen_punkt(self):
        """Angebots-Check: Hinweis, wenn eine andere Maschine mehr als 5 % günstiger ist (Vorschlag F1b)."""
        from . import maschinen_vergleich
        if len(self.k_aktuell.maschinen) < 2 or not self.ergebnis or len(self.positionen) > 80 \
                or not funktionen.an(funktionen.MASCHINENVERGLEICH, self.db):
            return []
        try:
            eingaben = self._mv_eingaben()
            liste = maschinen_vergleich.gemerkt(*eingaben)
            if liste is None:
                hinter = (not self.f.stumm) if self.MASCHINEN_HINTERGRUND is None else self.MASCHINEN_HINTERGRUND
                if hinter:
                    self._mv_hintergrund()
                    return []
                liste = maschinen_vergleich.vergleich(*eingaben)
            p = maschinen_vergleich.check_punkt(liste, self.kopf.get("maschine"))
        except Exception:           # Hinweis ist Zusatz: nie das Angebot blockieren
            p = None
        return [p] if p else []

    def _mv_hintergrund(self):
        """Maschinenvergleich in einem Thread rechnen (nur der neueste Stand zählt); fertig: Check neu anzeigen."""
        from . import maschinen_vergleich
        eingaben = self._mv_eingaben(fest=True)
        schl = maschinen_vergleich.schluessel(*eingaben)
        lauf = self.__dict__.get("_mv_lauf")
        if lauf is not None and lauf[0] == schl and lauf[1].is_alive():
            return                  # läuft schon für genau diesen Stand
        if schl is None or schl != maschinen_vergleich.schluessel(*self._mv_eingaben()):
            return                  # Kopie ergäbe einen anderen Schlüssel: der Hinweis käme nie an, nicht rechnen
        t = threading.Thread(target=lambda: self._mv_rechnen(eingaben), name="Maschinenvergleich", daemon=True)
        self._mv_lauf = (schl, t)
        t.start()
        hintergrund.melden(t)
        uhr = self.__dict__.get("_mv_uhr")
        if uhr is None:
            uhr = self._mv_uhr = QTimer(self)
            uhr.setInterval(100)
            uhr.timeout.connect(self._mv_fertig)
        uhr.start()

    @staticmethod
    def _mv_rechnen(eingaben):
        from . import maschinen_vergleich
        try:
            maschinen_vergleich.vergleich(*eingaben)     # legt das Ergebnis im Merker ab
        except Exception as e:      # noqa: BLE001 – Hinweis entfällt, das Angebot bleibt bedienbar
            from . import protokoll
            protokoll.warnung(f"Maschinenvergleich im Hintergrund: {type(e).__name__}: {e}")

    def _mv_fertig(self):
        lauf = self.__dict__.get("_mv_lauf")
        if lauf is not None and lauf[1].is_alive():
            return
        self._mv_uhr.stop()
        self._mv_lauf = None
        from . import maschinen_vergleich
        letzte = self.__dict__.get("_check_letzte")
        if letzte is not None and "_check_daten" not in self.__dict__ and \
                lauf is not None and maschinen_vergleich.schluessel(*self._mv_eingaben()) == lauf[0]:
            self._check_daten = letzte      # Check mit demselben Stand noch einmal: jetzt mit Maschinen-Hinweis
            self._check_jetzt()

    def termin_pruefen(self, antwort=None):
        """Knopf „Termin prüfen …“ (Vorschlag V2, terminplan.py): frühester Liefertermin nach Maschinenauslastung und
        Material-Lieferzeit; „Als Lieferzeit übernehmen“ setzt die Lieferzeit auf diese Kalenderwoche. antwort: True =
        übernehmen, False = nur ansehen (Tests ohne Fenster). Ergebnis: terminplan.Termin oder None."""
        from . import auftrag, terminplan
        from .stammdaten import KALENDERWOCHE
        if not self.ergebnis:
            self.f.meldung("Termin prüfen: bitte zuerst optimieren (die Laserzeit kommt aus dem Schnittplan).",
                           fehler=True)
            return None
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            t = terminplan.fruehester(self.db, self.id)
        finally:
            QApplication.restoreOverrideCursor()
        from . import frachtzeit
        land = self.db.einstellung("versand_bundesland") or None
        # Lieferzeit und Wunschtermin meinen bei frei Haus die Ankunft beim Kunden: verglichen wird ab Werk
        # (Patrick 10.11.2026, frachtzeit.py)
        lz = frachtzeit.fuer_angebot(self.db, self.kopf)
        zugesagt = auftrag.termin_vorschlag(self.kopf, land=land, lz=lz) if self.kopf.get("lieferzeit_art") and \
            self.kopf.get("lieferzeit_wert") or self.kopf.get("liefertermin") else None
        text = terminplan.text(t, zugesagt)
        try:                        # freie Laserzeit bis zum Wunschtermin (Plan Maschinenauslastung 10.11.2026)
            from .auslastung_ansicht import frei_satz
            text += frei_satz(self.db, self.kopf.get("maschine"), zugesagt or (t.datum if t else None))
        except Exception:           # noqa: BLE001 – Zusatzsatz, nie den Terminplan verhindern (C8-10: protokolliert)
            from . import protokoll
            protokoll.warnung("Terminplan: freie Laserzeit nicht ermittelt")
        if t is None or t.datum is None:
            self.f.meldung(text, fehler=t is None)
            return t
        kunde = frachtzeit.kundentermin(t.datum, lz, land)
        if lz.frei_haus:
            text += (f" Frei Haus beim Kunden frühestens KW {kunde.isocalendar()[1]} ({kunde:%d.%m.%Y}): "
                     f"{frachtzeit.hinweis(lz)}.")
        eil = terminplan.eil_vorschlag(t, zugesagt, self.db.einstellungen(), land)
        if eil:
            text += (f" Wunschtermin {eil[0]} Arbeitstag{'e' if eil[0] > 1 else ''} zu früh: Vorschlag Eilzuschlag "
                     f"{rechnen.zahl(100 * eil[1], 0)} % auf die Fertigung.")
        if antwort is None and not self.f.stumm:
            box = QMessageBox(QMessageBox.Information, "Liefertermin nach Auslastung", text, parent=self)
            ja = box.addButton(f"Als Lieferzeit übernehmen (KW {kunde.isocalendar()[1]} {frachtzeit.art(lz)})",
                               QMessageBox.AcceptRole)
            eil_knopf = box.addButton(f"Termin halten mit Eilzuschlag {rechnen.zahl(100 * eil[1], 0)} %",
                                      QMessageBox.YesRole) if eil and not self.fremd() else None
            box.addButton("Schließen", QMessageBox.RejectRole)
            box.exec()
            antwort = box.clickedButton() is ja
            if eil_knopf is not None and box.clickedButton() is eil_knopf:
                antwort = "eil"
        if antwort == "eil" and eil:
            self.eilzuschlag_setzen(100 * eil[1])
            return t
        if antwort:
            self.db.angebot_aendern(self.id, "lieferzeit_art", KALENDERWOCHE)
            self.db.angebot_aendern(self.id, "lieferzeit_wert", terminplan.kw_wert(kunde))
            self.neu_laden()
            self.f.meldung(f"Lieferzeit auf KW {terminplan.kw_wert(kunde)} {frachtzeit.art(lz)} gesetzt. {text}")
        else:
            self.f.meldung(text)
        return t

    def eilzuschlag_setzen(self, prozent):
        """Eilzuschlag des Angebots [%] setzen (Vorschlag K2; 0/None = keiner). Ergebnis: Meldungstext."""
        vorher = self._verkauf()
        self.db.angebot_aendern(self.id, "eilzuschlag", prozent or None)
        self.neu_laden()
        t = (f"Eilzuschlag {rechnen.zahl(prozent, 1)} % auf die Fertigung gesetzt. " if prozent else
             "Eilzuschlag entfernt. ") + (preis_aenderung(vorher, self._verkauf()) if vorher is not None else "")
        self.f.meldung(t)
        return t

    def abruf_bearbeiten(self, werte=None):
        """Fenster „Abruf-/Rahmenangebot“ (abruf_dialog); werte = Kopffelder ohne Fenster übernehmen (Tests).
        Ergebnis: True, wenn gespeichert."""
        from .abruf_dialog import AbrufDialog
        if werte is None:
            stueck = max((rechnen._n(p.get("stueck")) for p in self.positionen if position_aktiv(p)), default=0)
            try:
                los = self.losgroesse()
            except (ValueError, KeyError, ZeroDivisionError, TypeError):
                los = None
            d = AbrufDialog(self, self.kopf, self.db.einstellungen(), stueck=stueck or None, losgroesse=los,
                            auswerten=self.abruf_auswertung)
            if self.f.stumm or not d.exec():
                self._kopf_anzeigen()
                return False
            werte = d.werte()
        vorher = self._verkauf()
        try:
            for n, w in werte.items():
                if w != self.kopf.get(n):
                    self.db.angebot_aendern(self.id, n, w)
        except ValueError as e:
            self.f.meldung(str(e), fehler=True)
            self._kopf_anzeigen()
            return False
        self.neu_laden()
        self.f.meldung("Abruf-/Rahmenangebot gespeichert. " + (preis_aenderung(vorher, self._verkauf())
                                                                 if vorher is not None else ""))
        return True

    def abruf_auswertung(self, werte=None):
        """Wirtschaftlichkeit des Abruf-Angebots mit der Rechnung des Rahmenauftrags (rahmen_kalk; Patrick 20.11.2026):
        werte = Kopffelder aus dem Fenster (sonst die gespeicherten). Ändert am Angebot nichts."""
        from . import rahmen_kalk as rk
        kopf = dict(self.kopf, **(werte or {}))
        einst = rechnen.einstellungen_angebot(kopf, self.db.einstellungen())
        return rk.angebot_auswertung(kopf, self.positionen, self.db.kontext(), self.db.tabellen(), einst)

    def gleitklausel_pruefen(self, antwort=None):
        """Knopf „Gleitklausel prüfen …“ (Vorschlag K1, gleitklausel.py): festgeschriebene Materialpreise gegen die
        aktuellen; „Neue Materialpreise übernehmen“ setzt sie in die Preisbasis (nur Material) und vermerkt die
        Anpassung im Versandverlauf. antwort: True = übernehmen, False = nur ansehen (Tests). Ergebnis: Vergleich."""
        from . import gleitklausel
        v = gleitklausel.pruefen(self.kopf, self.positionen, self.ergebnis, self.k_aktuell, self.tabellen_aktuell,
                                 self.einst)
        if v.get("fehlt"):
            self.f.meldung(v["fehlt"], fehler=True)
            return v
        if antwort is None and not self.f.stumm:
            box = QMessageBox(QMessageBox.Information, "Gleitklausel Material", gleitklausel.text(v), parent=self)
            ja = box.addButton("Neue Materialpreise übernehmen", QMessageBox.AcceptRole)
            box.addButton("Schließen", QMessageBox.RejectRole)
            if self.fremd() or self.db.nur_lesen:
                ja.setEnabled(False)
            box.exec()
            antwort = box.clickedButton() is ja
        if antwort and not (self.fremd() or self.db.nur_lesen):
            self.db.preisbasis_speichern(self.id, v["preisbasis"])
            self.db.versand_merken(self.id, gleitklausel.eintrag(v))
            self.neu_laden()
            self.f.meldung(gleitklausel.verlauf_text(gleitklausel.eintrag(v)).split(": ", 1)[1])
        return v

    def abruf_umschalten(self, an):
        """Haken „Abruf-/Rahmenangebot“: an ohne Jahres-/Abrufmenge öffnet das Fenster, aus behält die Werte."""
        from . import abruf
        if an and not abruf.daten(dict(self.kopf, abruf="ja")):
            return self.abruf_bearbeiten()
        return self.abruf_bearbeiten({"abruf": "ja" if an else None})

    def _verkauf(self):
        """Verkaufspreis netto des Angebots mit den gespeicherten Werten (None ohne Positionen)."""
        if not any(position_aktiv(p) for p in self.positionen):
            return None
        return self._rechnung()[1]["verkauf"]

    def material_fuer_alle(self, herkunft):
        """Material (Eigenmaterial / Kunde beigestellt) für alle Rohrlaserteil-Positionen setzen."""
        n = 0
        for p in self.positionen:
            if not kein_laserteil(p) and (p.get("material_herkunft") or EIGENMATERIAL) != herkunft:
                self.db.position_aendern(p["id"], "material_herkunft", herkunft)
                n += 1
        self.neu_laden()
        self.f.meldung(f"Material „{herkunft}“ für {n} Position(en) gesetzt." if n else
                       f"Alle Positionen haben schon „{herkunft}“.")
        return n

    def kalkulation_zuruecksetzen(self):
        """Kalkulationswerte, Stundensätze und Zeitvorgaben des Angebots auf die Einstellungen setzen; die Rückfrage
        nennt, was sich ändert."""
        kalk, zeiten = self.kopf_bereich.abweichungen()
        if not kalk and not zeiten:
            self.f.meldung("Alle Kalkulationswerte, Stundensätze und Zeitvorgaben entsprechen den Einstellungen.")
            return False
        liste = [f"{f.titel.split('[')[0].strip()}: {zahl_als_text(w, f.stellen)} → {zahl_als_text(std, f.stellen)}"
                 for f, w, std in kalk] + zeiten
        # ohne Rückfrage, mit „Rückgängig“; die Liste der Werte steht im Bericht (Plan Bedienung B2)
        vorher = self._verkauf()
        self.db.kalkulation_zuruecksetzen(self.id)
        self.neu_laden()
        self.rueckgaengig_anbieten(
            f"{len(liste)} Werte aus den Einstellungen übernommen. {preis_aenderung(vorher, self._verkauf())}",
            bericht=("Kalkulation", "\n".join(liste) + "\n\nVon Hand eingetragene Werte an den Positionen "
                     "(Meterpreis, Schneidzeit, Zukaufteile) bleiben."))
        return True

    def stangenwechsel_setzen(self, sekunden):
        """Stangenwechsel je Stange (ohne feste Schweißnaht) nur für dieses Angebot ändern: im Snapshot der
        Zeitvorgaben (kopf['zeitbasis']); der Stangenwechsel SN bleibt. Ergebnis: True, wenn geändert."""
        if self._laden:
            return False
        zb = self.kopf.get("zeitbasis")
        zb = copy.deepcopy(zb) if isinstance(zb, dict) else self.db.zeitbasis_vorgabe(self.kopf.get("maschine"))
        m = zb.get("maschine") or {}
        if m.get("maschinen_id") != self.kopf.get("maschine"):
            m = self.db.zeitbasis_vorgabe(self.kopf.get("maschine"))["maschine"]
        if rechnen._n(m.get("stangenwechsel")) == sekunden:
            return False
        if m.get("stangenwechsel_sn") is None:      # Snapshot vor 0.8.10: SN behält den bisherigen Wert
            m["stangenwechsel_sn"] = m.get("stangenwechsel")
        m["stangenwechsel"] = sekunden
        zb["maschine"] = m
        vorher = self._verkauf()
        self.db.zeitbasis_speichern(self.id, zb)
        self.neu_laden()
        self.f.meldung(f"Stangenwechsel je Stange {sekunden} s für dieses Angebot gespeichert. "
                       f"{preis_aenderung(vorher, self._verkauf())}")
        return True

    def fracht_berechnen(self):
        """Dialog 'Fracht berechnen' (fracht_seite.FrachtDialog); im stummen Betrieb (Tests) nur anlegen."""
        from .fracht_seite import FrachtDialog
        d = FrachtDialog(self)
        if not self.f.stumm:
            d.exec()
        return d

    def fracht_auto_setzen(self, an):
        """Haken 'Fracht automatisch berechnen': an = Ziel-PLZ (leer: aus dem Kunden) und Tarifkopie festhalten."""
        if self._laden or an == fracht_angebot.auto(self.kopf):
            return
        if an:
            if not self.kopf.get("fracht_plz"):
                plz, land = fracht_angebot.ziel_aus_kunde(self.db.kunde(self.kopf.get("kundennr")))
                self.db.angebot_aendern(self.id, "fracht_plz", plz or None)
                self.db.angebot_aendern(self.id, "fracht_land", land)
            self.db.angebot_aendern(self.id, "fracht_auto", "ja")
            self._fracht_auto_rechnen()
        else:
            self.db.angebot_aendern(self.id, "fracht_auto", None)
            self.f.meldung("Fracht wird nicht mehr automatisch berechnet (letzter Betrag bleibt).")
        self.neu_laden()

    def fracht_ziel_setzen(self, plz, land):
        """Ziel-PLZ und Land der automatischen Fracht ändern (neue Zone und Tarifkopie)."""
        plz = "".join(str(plz or "").split()).upper() or None
        land = (land or "").strip().upper() or "DE"
        if self._laden or (plz == self.kopf.get("fracht_plz") and land == (self.kopf.get("fracht_land") or "DE")):
            return
        self.db.angebot_aendern(self.id, "fracht_plz", plz)
        self.db.angebot_aendern(self.id, "fracht_land", land)
        if fracht_angebot.auto(self.kopf):
            self._fracht_auto_rechnen()
        self.neu_laden()

    def fracht_km_setzen(self, text):
        """Entfernung der automatischen Fracht von Hand (km); leer = wieder aus den PLZ (Patrick 11.11.2026)."""
        t = str(text or "").strip().replace(",", ".")
        try:
            km = float(t) if t else None
        except ValueError:
            self.f.meldung(f"Entfernung „{text}“ ist keine Zahl.", fehler=True)
            return
        if km is not None and not 0 < km <= 5000:
            self.f.meldung("Entfernung bitte zwischen 1 und 5.000 km eintragen.", fehler=True)
            return
        if self._laden or km == self.kopf.get("fracht_km"):
            return
        self.db.angebot_aendern(self.id, "fracht_km", km)
        if fracht_angebot.auto(self.kopf):
            self._fracht_auto_rechnen()
        self.neu_laden()

    def _fracht_auto_rechnen(self):
        d = self.db.fracht_auto_aktualisieren(self.id)
        if d.get("fehler"):
            self.f.meldung("Fracht nicht berechnet: " + d["fehler"], fehler=True)
        else:
            self.f.meldung(f"Fracht automatisch berechnet: {d.get('text')}.")

    def kunde_waehlen(self, kundennr):
        """Kundennummer übernehmen; steht der Kunde im Kundenstamm, auch Name und Zahlungsbedingungen."""
        kundennr = (kundennr or "").strip() or None
        if self._laden or kundennr == self.kopf.get("kundennr"):
            return
        # Kundenbindung (25.11.2026): ein beauftragtes Angebot (Auftrag) wechselt den Kunden nie versehentlich
        if (self.kopf.get("vorgang") == "Beauftragt" or self.kopf.get("auftragsnr")) and self.kopf.get("kundennr"):
            if not self.f.stumm and not bausteine.entscheiden(
                    self, "Kunde im Auftrag ändern", f"Angebot {self.kopf.get('nummer') or ''} ist beauftragt "
                    f"(Kunde {self.kopf.get('kundennr')}). Kunden wirklich auf {kundennr or 'ohne Kunde'} ändern?",
                    ja="Ändern", nein="Abbrechen"):
                self.f.meldung("Beauftragtes Angebot: Kunde nicht geändert.")
                self.neu_laden()
                return
        k = self.db.kunde_uebernehmen(self.id, kundennr)
        try:            # Anfrage folgt dem Angebot (gleicher Kunde in Anfrage, Angebot, Mail-Antworten)
            from . import kundenbindung
            akten = kundenbindung.akte_folgen(self.db, self.id, kundennr, (k or {}).get("name") or "")
        except Exception:       # noqa: BLE001 – Ablage nicht erreichbar: Angebot ist geändert
            akten = []
        vorgaben = (k or {}).get("vorgaben")
        from . import kundenhinweis
        hw = kundenhinweis.hinweis(self.db.kunde(kundennr)) if k else ""
        self.f.meldung((f"Kunde {k['name']} übernommen (Name und Zahlungsbedingungen"
                        + (f"; Kundenvorgaben: {', '.join(vorgaben)}" if vorgaben else "") + ")."
                        + (f" Kundenhinweis: {hw}" if hw else "") if k
                        else "Kundennummer gespeichert (nicht im Kundenstamm).")
                       + (f" Kunde auch in Anfrage {', '.join(akten)} geändert." if akten else ""))
        if k and fracht_angebot.auto(self.kopf):     # automatische Fracht: Ziel des neuen Kunden
            plz, land = fracht_angebot.ziel_aus_kunde(k)
            if plz:
                self.db.angebot_aendern(self.id, "fracht_plz", plz)
                self.db.angebot_aendern(self.id, "fracht_land", land)
            self._fracht_auto_rechnen()
        self.neu_laden()

    def kunde_suchen(self, kundennr=None):
        """Knopf „…“ am Kundenfeld: Kundensuche (mit „Neuer Kunde …“, vorbelegt mit dem getippten Text); der gewählte
        Kunde wird mit Name, Konditionen, Ansprechpartner und Lieferadresse übernommen. Gesperrte Kunden: Rückfrage.
        kundennr (Tests): ohne Dialog. Ergebnis: Kundennummer oder None."""
        from . import kunden_daten
        if kundennr is None:
            if self.f.stumm:
                return None
            from .kunden_seite import KundenSuche
            text = self.felder["kundennr"].currentText() if "kundennr" in self.felder else ""
            if self.kopf.get("kundennr") and text.startswith(str(self.kopf["kundennr"])):
                text = ""
            d = KundenSuche(self, self.db, text, titel="Kunde für das Angebot wählen",
                            neu=lambda s: self.f.kunden.neuer_kunde(vorschlag={"name": s}, oeffnen=False))
            if d.exec() != QDialog.Accepted or not d.kundennr:
                return None
            kundennr = d.kundennr
        k = kunden_daten.kunde(self.db, kundennr) or {}
        if k.get("status") == kunden_daten.GESPERRT and not self.f.stumm:
            if not bausteine.entscheiden(self, "Kunde gesperrt", f"{kundennr} {k.get('name') or ''} ist gesperrt. Trotzdem "
                                         "übernehmen?", ja="Übernehmen", nein="Abbrechen"):
                return None
        self.kunde_waehlen(kundennr)
        return kundennr

    def ansprech_waehlen(self, uid):
        """Ansprechpartner des Angebots (Auswahl im Kopf); steht im Angebot als „z. Hd.“."""
        from . import kunden_daten
        if self._laden:
            return None
        p = kunden_daten.angebot_person_setzen(self.db, self.id, uid)
        self.f.meldung(f"Ansprechpartner {kunden_daten.name_voll(p)} übernommen." if p else "Ohne Ansprechpartner.")
        self.neu_laden()
        return p

    def liefer_waehlen(self, uid):
        """Lieferadresse des Angebots; bei automatischer Fracht wird sie das Frachtziel."""
        from . import kunden_daten
        if self._laden:
            return None
        a = kunden_daten.angebot_adresse_setzen(self.db, self.id, uid, self.kopf.get("kundennr"))
        self.f.meldung("Lieferadresse übernommen." if a else "Lieferung an die Firmenanschrift.")
        if fracht_angebot.auto(self.db.angebot(self.id)):
            k = self.db.kunde(self.kopf.get("kundennr")) or {}
            plz, land = (a.get("plz"), a.get("land") or "DE") if a and a.get("plz") else \
                fracht_angebot.ziel_aus_kunde(k)
            if plz:
                self.db.angebot_aendern(self.id, "fracht_plz", plz)
                self.db.angebot_aendern(self.id, "fracht_land", land)
                self._fracht_auto_rechnen()
        self.neu_laden()
        return a

    def kunde_zeigen(self):
        """Doppelklick auf Kunde im Angebotskopf: Kunden des Angebots im Reiter Kunden zeigen."""
        return self.f.kunde_zeigen(self.kopf.get("kundennr"), self.kopf.get("kunde"))

    def stand_optimierung(self):
        if not self.ergebnis:
            return "noch nicht optimiert"
        aktuell = self._eingabe_kennung() == self.ergebnis.get("kennung")
        return "aktuell" if aktuell else "VERALTET – Angebot oder Stammdaten geändert, bitte neu optimieren"

    def _eingabe_kennung(self):
        """rechnen.eingabe_kennung der jetzigen Eingaben; während neu_laden nur einmal gerechnet (Plan C2)."""
        merken = getattr(self, "_kalk_merken", None)
        if merken is None:
            return rechnen.eingabe_kennung(self.kopf, self.positionen, self.k, self.tabellen, self.einst)
        if "kennung" not in merken:
            merken["kennung"] = rechnen.eingabe_kennung(self.kopf, self.positionen, self.k, self.tabellen, self.einst)
        return merken["kennung"]

    # Angebots-Check nach einer Änderung: Maschinenvergleich und Kalkulationsbasis (Grundwerte, Auslastung, Markt)
    # rechnen erst nach dieser Ruhezeit (Prüfung „Programm langsam“ 04.11.2026, Variante a); bis dahin gelten ihre
    # letzten Punkte. Check-Dialog, PDF und Automatik rechnen immer sofort. None = ohne Bildschirm (stumm) sofort.
    CHECK_RUHE_MS = 1000
    CHECK_SOFORT = None

    def freigabe_punkte(self, summen=None, zeilen=None, preis_abweichung=None, spaeter=False, mehrmenge=False):
        """Angebots-Check (Plan A2): alle offenen Punkte vor dem Angebots-PDF (rechnen.freigabe_punkte). spaeter=True
        (Anzeige nach einer Änderung): Maschinenvergleich und Kalkulationsbasis aus dem letzten Lauf, neu gerechnet
        wird nach CHECK_RUHE_MS Ruhe (_check_spaeter). mehrmenge=True (Fenster Angebots-Check): Probe-Optimierung für
        „x Stück mehr passen“ rechnen; sonst nur ein schon gerechnetes Ergebnis zum selben Schnittplan."""
        if summen is None or zeilen is None:
            zeilen, summen = self._rechnung()
        try:
            veraltet = self._st_seite.anzahl_veraltet() if self.stufen else 0     # ohne Füllen (P9)
        except (ValueError, TypeError, KeyError):
            veraltet = 0
        if preis_abweichung is None:
            preis_abweichung = rechnen.preisbasis_abweichung(self.kopf, self.k_aktuell, self.tabellen_aktuell)
        kundennr = self.kopf.get("kundennr")
        from . import regelkatalog        # QA-006: eingestellte Stufen der Regeln (FEHLER nie)
        return regelkatalog.anwenden(self._freigabe_roh(summen, zeilen, preis_abweichung, veraltet, kundennr, spaeter,
                                                        mehrmenge), regelkatalog.laden(self.db))

    def _freigabe_roh(self, summen, zeilen, preis_abweichung, veraltet, kundennr, spaeter, mehrmenge=False):
        # Supportpaket 04.12.2026 (Angebots-Check nach Pause 5–9 s bei 57 Positionen, ohne erkennbaren Schritt): jeder
        # Teil des Checks als eigener Abschnitt im Zeitwächter, damit das nächste Supportpaket den langsamen zeigt;
        # Reihenfolge und Ergebnis wie bisher
        def teil(name, fn, *args):
            with tempo.abschnitt("Check: " + name, FEIN):
                return fn(*args)
        kunde = teil("Kunde lesen", lambda: (self.db.kunde(kundennr) or {}) if kundennr else None)
        gueltig = teil("Gültigkeit", lambda: gueltig_bis(self.kopf, ausgabe.gueltigkeit_tage(
            dict(self.einst, gueltigkeit=self.db.einstellung("gueltigkeit")), self.positionen, self.k)))
        laser = teil("Laserhinweise", lambda: rechnen.laser_hinweise(self.positionen, self.k)
                     + rechnen.teuerung_hinweise(self.positionen, self.k))
        staffel = teil("Staffelpreise", self._staffel_widersprueche, zeilen)
        plaus = teil("Plausibilität", lambda: plausibel.punkte(self.positionen, zeilen, summen, self.k,
                                                                self._preis_vergleich(),
                                                                getattr(self, "_preis_fein_cache", None)))
        plaus += teil("Wiederholteile", self._wiederholteil_punkte)
        plaus += self._teure_punkte(summen, spaeter, zeilen)
        for name, fn, args in (
                ("Freigabe", self._freigabe_punkte, (summen,)), ("Normteile", self._normteil_punkte, ()),
                ("Lieferzeit", self._lieferzeit_punkte, ()), ("Einsichten", self._einsicht_punkte, ()),
                ("Preislücke", self._preisluecke_punkte, ()), ("Preisalter", self._preisalter_punkte, ()),
                ("Mehrmenge", self._mehrmenge_punkte, (zeilen, mehrmenge)),
                ("Angebotsregeln", self._angebotsregel_punkte, ()), ("Herkunft", self._herkunft_punkte, (zeilen,)),
                ("Gravur Kunde", self._gravur_kunde_punkte, ()),
                ("Teilbestellung", self._teilbestell_punkte, (zeilen, mehrmenge)),
                ("Material", self._material_punkte, ()), ("Bestellpreis", self._bestellpreis_punkte, ()),
                ("Spiegelteile", self._spiegel_punkte, ()), ("Kalkulation mehr", self._kalk_mehr_punkte, (zeilen,)),
                ("Angebot mehr", self._angebot_mehr_punkte, (zeilen, summen)),
                ("Maschine je Position", self._maschine_punkte, ()), ("Verbinder", self._verbinder_punkte, ()),
                ("Alternativen", self._alternativen_punkte, ())):
            plaus += teil(name, fn, *args)
        mindestmarge = self.db.einstellung("mindestmarge") or 0
        with tempo.abschnitt("Check: Punkte zusammenstellen", FEIN):
            return rechnen.freigabe_punkte(
                self.kopf, self.positionen, self.pos_modell.status, self.stand_optimierung(), summen, veraltet,
                gueltig, kalk_zeilen=zeilen, kunde=kunde, preis_abweichung=preis_abweichung,
                mindestmarge=mindestmarge,
                admin=bool(getattr(self.f, "bereich", None) and self.f.bereich.admin),
                laser_hinweise=laser, staffel_widersprueche=staffel, plausibel=plaus)

    def _laserzeit_band_text(self, minuten):
        """D2 MACH-012: Bandbreite der Laserzeit aus der Nachkalkulation dieser Maschine als zweite Zeile der Kachel
        (nur Anzeige); je Maschine einmal gelesen."""
        from . import kalibrierung
        m = (self.kopf or {}).get("maschine")
        cache = getattr(self, "_band_cache", None)
        if cache is None:
            cache = self._band_cache = {}
        if m not in cache:
            try:
                cache[m] = kalibrierung.laserzeit_band(self.db, m)
            except Exception:           # noqa: BLE001 – nur Anzeige
                cache[m] = None
        t = kalibrierung.band_text(cache[m], minuten)
        return (f"<br><span style='font-weight:normal;font-size:small;color:{stil.umsetzen(design.TEXT_GRAU)}'>{t}</span>"
                if t else "")

    def _maschine_punkte(self):
        """MACH-006: Positionen mit abweichender Maschine als HINWEIS (eigene Schnittplan-Gruppen und Rüsten)."""
        je = {}
        for p in self.positionen:
            m = rechnen.maschine_abweichend(p, self.kopf)
            if m and position_aktiv(p):
                je.setdefault(m, []).append(str(p.get("pos") or p.get("artikel") or "?"))
        out = []
        for m, nrn in je.items():
            if m not in self.k.maschinen:
                out.append(("FEHLER", f"Maschine {m} (Pos. {', '.join(nrn[:8])}) ist nicht in den Stammdaten",
                            "kalkulation"))
            else:
                out.append(("HINWEIS", f"Abweichende Maschine {m} für Pos. {', '.join(nrn[:8])}"
                            f"{' …' if len(nrn) > 8 else ''}: eigene Stangen, Schneiddaten und Stundensätze, "
                            f"Rüsten Maschine einmal mehr", "kalkulation"))
        return out

    def _alternativen_punkte(self):
        """C-2026-007 P4: ausgewählte, aber nicht übernommene Alternativen als HINWEIS an ihrer Hauptposition."""
        if not funktionen.an("funktion_alternativen", self.db):    # Funktion aus = unsichtbar (Codex #841)
            return []
        if not getattr(self, "alt_kennungen", None) or not any(
                s == alternativen.AUSGEWAEHLT for ka in self.alt_kennungen.values() for _, s in ka):
            return []
        out = []
        for a, h in alternativen.ausgewaehlt_offen(alternativen.alle(self.db, self.id)):
            i = next((r for r, p in enumerate(self.positionen) if p.get("id") == h.get("id")), None)
            out.append(("HINWEIS", f"Alternative {alternativen.nummer(a)} ist ausgewählt, aber nicht übernommen: "
                        f"Summe und Schnittplan rechnen mit Pos. {alternativen.nummer(h)} (Rechtsklick › Alternativen "
                        "› Als Hauptposition übernehmen)", i))
        return out

    def _verbinder_punkte(self):
        """Paket C (Plan Phase 3 und 4): Sätze mit Bohrungen ohne Schraube (PART-010) und Rohrteile mit offenen Enden
        ohne Endkappe (PART-012) – nur Hinweise, nichts wird angelegt."""
        from . import verbindungselemente as ve
        out = []
        try:
            aktiv = [p for p in self.positionen if position_aktiv(p)]
            for s, n in ve.satz_ohne_schraube(aktiv):
                out.append(("HINWEIS", f"Satz „{s}“: {n} Bohrungen ohne Gewinde, aber keine Schraube/Mutter bei den "
                            "Zukaufteilen – Verbindungselemente vergessen? (nur Hinweis)", "kalkulation"))
            if (self.einst or {}).get("endkappen_hinweis", "ja") != "nein":
                offen = ve.offene_enden(aktiv, self.k)
                if offen:
                    nrn = [str(pos) for pos, _n in offen]
                    out.append(("HINWEIS", f"Offene Rohrenden ohne Endkappe: Pos. {', '.join(nrn[:8])}"
                                f"{' …' if len(nrn) > 8 else ''} – Endkappen als Zukaufteil und „{ve.ENDKAPPE}“ "
                                "ankreuzen, falls gewünscht (nur Hinweis)", "kalkulation"))
        except Exception:           # noqa: BLE001 – nur Hinweise
            return []
        return out

    def _spiegel_punkte(self):
        """GEO-013: Spiegelteile als HINWEIS (Programmierung zählt einmal, wenn programmierung_gleich an ist)."""
        from . import spiegel
        try:
            paare = spiegel.paare(self.positionen)
        except Exception:           # noqa: BLE001 – nur Hinweis
            return []
        if not paare or (self.einst or {}).get("programmierung_gleich", "ja") == "nein":
            return []
        t = "; ".join(f"Pos. {self.positionen[i].get('pos')} und {self.positionen[j].get('pos')} ({a} gespiegelt)"
                      for i, j, a in paare[:5])
        return [("HINWEIS", f"Spiegelteile: {t} – die Programmierzeit zählt je Paar einmal", "kalkulation")]

    # ---------------------------------------------- CALC-025: Artikelnummer gravieren als Kundenvorgabe
    def gravur_kunde_hoehe(self):
        """Schrifthöhe [mm] aus den Kundenvorgaben (Spalte gravur_artikel) des Kunden im Angebot, 0 = keine Vorgabe."""
        from .kundenvorgabe import fuer_kunde
        try:
            h = (fuer_kunde(self.db, self.kopf.get("kundennr")) or {}).get("gravur_artikel")
        except Exception:           # Kundenvorgaben nicht lesbar: keine Vorgabe
            return 0.0
        return float(h) if isinstance(h, (int, float)) and not isinstance(h, bool) and h > 0 else 0.0

    def gravur_kunde_offen(self, pos=None):
        """Positionen, die nach der Kundenvorgabe die Artikelnummer graviert bekommen: aktive Rohr- und Blechteile mit
        Artikelnummer, ohne eigene Wahl (bg_gravur leer; 0 = bewusst nicht) und ohne Gravurtext mit Platzhaltern.
        pos: nur diese Pos.-Nummern."""
        from .baugruppe_dialog import gravierbar
        return [q for q in self.positionen if position_aktiv(q) and not ist_baugruppe(q) and q.get("bg_gravur") is None
                and str(q.get("artikel") or "").strip() and not str(q.get("gravur_text") or "").strip()
                and gravierbar(q) and (pos is None or q.get("pos") in pos)]

    def gravur_kunde(self, pos=None, bericht=None):
        """Artikelnummer nach der Kundenvorgabe auf alle offenen Teile gravieren (gravur_kunde_offen), Bleche als
        Zeile Text-Gravur im Blech-Editor. Ergebnis: Anzahl Teile."""
        h = self.gravur_kunde_hoehe()
        offen = self.gravur_kunde_offen(pos) if h else []
        for q in offen:
            self.db.position_aendern(q["id"], "bg_gravur", h)
            hinweis = self.blech_gravur(dict(q, bg_gravur=h), h)
            if hinweis and bericht is not None:
                bericht.append(hinweis)
        if offen:
            if bericht is not None:
                bericht.append(f"Gravur Artikelnummer (Kundenvorgabe {rechnen.zahl(h, 1)} mm): {len(offen)} Teil(e)")
            self.neu_laden()
        return len(offen)

    def _gravur_kunde_punkte(self):
        """Angebots-Check: der Kunde wünscht die Artikelnummer graviert, Teile haben noch keine Gravur (Erledigen)."""
        h = self.gravur_kunde_hoehe()
        offen = self.gravur_kunde_offen() if h else []
        if not offen:
            return []
        zeile = next((i for i, q in enumerate(self.positionen) if q is offen[0]), 0)
        return [angebot_check.Punkt(
            angebot_check.HINWEIS, f"Kundenvorgabe Artikelnummer gravieren ({rechnen.zahl(h, 1)} mm): "
            f"{len(offen)} Teil{'e' if len(offen) > 1 else ''} noch ohne Gravur, z. B. Pos. {offen[0].get('pos') or ''}",
            f"pos:{zeile}", aktion="gravur")]

    def herkunft_uebersicht(self, zeilen=None):
        """CALC-028: Herkunft und Sicherheit je Baustein des Preises (herkunft.uebersicht)."""
        from . import herkunft
        if zeilen is None:
            zeilen, _ = self._rechnung()
        return herkunft.uebersicht(self.kopf, self.positionen, zeilen, self.k, self.tabellen)

    def _herkunft_punkte(self, zeilen):
        """CALC-028: HINWEIS mit dem unsicheren Anteil am Preis (ab herkunft.HINWEIS_AB) und den größten Gründen."""
        from . import herkunft
        try:
            u = self.herkunft_uebersicht(zeilen)
        except Exception:           # nur Hinweis: nie den Check blockieren
            return []
        self._herkunft = u
        w = getattr(getattr(self, "uebersicht_bereich", None), "kennzahl", {}).get("unsicher")
        if w is not None:
            w.setText(f"{rechnen.zahl(u['unsicher_eur'], 0)} € ({rechnen.zahl(u['unsicher_pct'], 1)} %)")
            w.setToolTip(herkunft.text(u))
        if not u["gesamt"] or u["unsicher_pct"] < 100 * herkunft.HINWEIS_AB:
            return []
        gr = "; ".join(f"Pos. {p} {b}: {rechnen.zahl(e)} € ({g})" for p, b, e, g in herkunft.gruende(u))
        return [("HINWEIS", f"Unsicherer Anteil am Preis: {herkunft.text(u)}. Größte: {gr}", "kalkulation")]

    def _einsicht_punkte(self):
        """I8 Reklamation bei Wiederholteilen, I9 Nachkalkulation ähnlicher Aufträge (einsichten.py) – Hinweise."""
        from . import einsichten
        try:
            treffer = self.wiederholteile_suchen(warten=False) or getattr(self, "_wt", None) or {}
            out = einsichten.reklamation_punkte(self.db, treffer, self.positionen)
            t = einsichten.nachkalk_hinweis(self.db, self.kopf, self.positionen, self.id)
        except Exception:           # nur Hinweise: nie den Check blockieren
            return []
        return out + ([("HINWEIS", t, None)] if t else [])

    def _preisluecke_punkte(self):
        """A1 (Plan Kalkulation 11.11.2026): Profil ohne eigenen Preis rechnet mit einem Tonnenpreis deutlich unter
        ähnlichen Profilpreisen – WARNUNG mit „Erledigen“ (preisluecke.py)."""
        from . import preisluecke
        try:
            return preisluecke.punkte(self.kopf, self.positionen, self.k, self.tabellen, self.einst)
        except Exception:           # nur Hinweis: nie den Check blockieren
            return []

    def _preisalter_punkte(self):
        """MAT-009 (Roadmap Kalkulation Phase 1): Materialpreis älter als die Einstellung preisalter_tage – Hinweis mit
        Ziel Materialanfrage (preisalter.py)."""
        from . import preisalter
        try:
            return preisalter.punkte(self.positionen, self.k, self.tabellen, self.einst)
        except Exception:           # nur Hinweis: nie den Check blockieren
            return []

    def _bestellpreis_liste(self):
        """K3 (Plan Angebotskalkulation): Abmessungen, deren letzter Bestellpreis über dem kalkulierten Meterpreis liegt
        (bestellpreis.py); nur mit aktuellem Schnittplan, nie bei festgeschriebenen Preisen."""
        from . import bestellpreis, nachkalkulation
        if self.stand_optimierung() != "aktuell" or not self.ergebnis or self.fremd():
            return []
        gruppen = nachkalkulation.gruppen(self.ergebnis, self.kopf, self.positionen, self.k, self.tabellen)
        return bestellpreis.abweichungen(gruppen, bestellpreis.letzte(self.db, self.k), self.id)

    def _bestellpreis_punkte(self):
        from . import bestellpreis
        try:
            return bestellpreis.punkte(self._bestellpreis_liste())
        except Exception:           # nur Hinweis: nie den Check blockieren
            return []

    def bestellpreise_uebernehmen(self):
        """„Erledigen“ zu K3: letzte Bestellpreise in die Stammdaten Preise, mit Rückgängig."""
        from . import bestellpreis
        liste = self._bestellpreis_liste()
        if not liste or self.db.nur_lesen:
            return False
        vorher = self._verkauf()
        aend = bestellpreis.uebernehmen(self.db, liste)
        self.neu_laden()
        fest = isinstance(self.kopf.get("preisbasis"), dict)

        def zurueck():
            bestellpreis.zurueck(self.db, aend)
            self.neu_laden()
            self.f.meldung("Bestellpreise in den Preisen zurückgenommen.")
        namen = ", ".join(f"{x['profil_id']} {x['werkstoff_id']}" for x in liste)
        self.f.meldung(f"Bestellpreis übernommen ({namen}, Stammdaten → Preise). "
                       + ("Die Preise dieses Angebots sind festgeschrieben: gilt nach „Aktuelle Preise übernehmen“."
                          if fest else preis_aenderung(vorher, self._verkauf())),
                       aktion=("Rückgängig", zurueck))
        return True

    def _material_punkte(self):
        """Paket 2b (Roadmap Phase 2): Mindestabnahme des Lieferanten (MAT-013), Vormaterial schon veredelt (MAT-014),
        Gewicht aus STEP-Volumen (MAT-019) und EK-Preissprung der Zukaufartikel (PART-013) – nur Hinweise."""
        from . import material_pruefung as mp, preisverlauf, zukauf
        out = []
        try:
            if self.stand_optimierung() == "aktuell" and self.ergebnis:
                sw = rechnen.stangen_werte(self.ergebnis, self.kopf, self.positionen, self.k, self.tabellen)
                out += mp.mindest_punkte(self.ergebnis, sw, self.tabellen, self.einst)
                out += mp.veredeln_punkte(mp.veredeln_vergleich(self.kopf, self.positionen, self.ergebnis, self.k,
                                                                self.tabellen, self.einst))
            out += mp.gewicht_punkte(self.positionen, self.k, self.einst)
            grenze = preisverlauf.schwelle(self.einst)
            ids = {e.get("artikel_id") for p in self.positionen for e in zukauf.eintraege(p)} - {None} \
                if funktionen.zukauf_stamm(self.db) else set()       # Preisprotokoll gehört zum Artikelstamm (23.11.2026)
            if grenze and ids:
                verlauf = {schl: [r[-1]] for schl, r in preisverlauf.ek_verlauf(self.db.zukauf_historie()).items()
                           if schl[0] in ids and r}           # nur die letzte Änderung je Artikel und Lieferant
                out += [angebot_check.Punkt(angebot_check.HINWEIS, preisverlauf.sprung_text(x), None)
                        for x in preisverlauf.spruenge(verlauf, grenze)]
        except Exception:           # noqa: BLE001 – nur Hinweise: nie den Check blockieren (C8-10: protokolliert)
            from . import protokoll
            protokoll.warnung("Angebots-Check: Hinweise zu EK-Preissprüngen nicht ermittelt")
        return out

    def termine_preise(self, summen=None):
        """OFFER-016: (termine, {express, standard, flexibel} netto) oder (None, {}) – ohne Einstellungen aus."""
        from . import angebot_mehr as am
        t = am.termine(self.einst, am.standard_tage(self.kopf))
        if not t:
            return None, {}
        if summen is None:
            _, summen = self._rechnung()
        std = rechnen._n((summen or {}).get("verkauf"))
        preise = dict(standard=std)
        if t[0]:
            e = dict(self.einst, eilzuschlag=rechnen._n(self.einst.get("eilzuschlag"))
                     + rechnen._n(self.db.einstellung("eil_zuschlag_1") or 0.15))
            preise["express"] = rechnen.kalkulation(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen,
                                                    e)[1]["verkauf"]
        if t[1]:
            preise["flexibel"] = std * (1 - t[2] / 100)
        return t, preise

    def _angebot_mehr_punkte(self, zeilen, summen):
        """Paket 2d (Roadmap Phase 2): Preisband ähnlicher Teile (OFFER-009), Rabattstaffel (OFFER-013), drei
        Liefertermine (OFFER-016), Zukauf-Lieferzeit (PART-007), Arbeitsplan (CALC-009) – nur Hinweise."""
        import datetime
        from . import angebot_mehr as am, auftrag, kundenvorgabe, plausibel
        out = []
        H = angebot_check.HINWEIS
        try:
            kv = kundenvorgabe.fuer_kunde(self.db, self.kopf.get("kundennr")) or {}
            if str(kv.get("rabatt_staffel") or "").strip():
                t = am.rabatt_punkt(self.kopf, kv["rabatt_staffel"],
                                    am.jahresumsatz(self.db.angebote(), self.kopf.get("kundennr")))
                if t:
                    out.append(angebot_check.Punkt(H, t, None))
            t, preise = self.termine_preise(summen)
            if t:
                out.append(angebot_check.Punkt(H, am.termine_text(t, preise), None))
            from . import englisch          # OFFER-015 (Paket 2e)
            t = englisch.check_punkt(self.kopf, self.einst)
            if t:
                out.append(angebot_check.Punkt(H, t, None))
            tage, name = am.zukauf_lieferzeit(self.positionen, self.db.zukauf_artikel if funktionen.zukauf_stamm(self.db) else None)
            if tage and (self.kopf.get("lieferzeit_wert") or self.kopf.get("liefertermin")):
                txt = am.lieferzeit_punkt(tage, name, auftrag.termin_vorschlag(self.kopf, datetime.date.today()))
                if txt:
                    out.append(angebot_check.Punkt(H, txt, None))
            liege = rechnen._n(self.db.einstellung("liegezeit_tage"))
            std = am.standard_tage(self.kopf)
            if liege > 0 and std:
                for i, p in enumerate(self.positionen):
                    if rechnen._n(p.get("stueck")) <= 0:
                        continue
                    schritte, d = am.arbeitsplan(p, self.tabellen, liege)
                    if d > std + 1e-9:
                        out.append(angebot_check.Punkt(H, f"Pos. {p.get('pos')}: Arbeitsplan "
                                                       f"{am.arbeitsplan_text(schritte, d)} – länger als die "
                                                       f"Lieferzeit ({std} Arbeitstage).", f"pos:{i}"))
            daten = getattr(self, "_band_cache", None)
            if daten is None:
                daten = self._band_cache = am.band_daten(self.db.versand_mit_vorgang(self.id))
            if daten:
                for w in plausibel.kennwerte(self.positionen, zeilen, self.k):
                    i = next((j for j, p in enumerate(self.positionen) if p.get("profil_id") == w["profil_id"]
                              and abs(rechnen._n(p.get("laenge")) - w["laenge"]) < 0.1), None)
                    pos = self.positionen[i].get("pos") if i is not None else "?"
                    txt = am.band_punkt(pos, w, am.band(daten, w))
                    if txt:
                        out.append(angebot_check.Punkt(H, txt, f"pos:{i}" if i is not None else None))
        except Exception:           # noqa: BLE001 – nur Hinweise: nie den Check blockieren (C8-10: protokolliert)
            from . import protokoll
            protokoll.warnung("Angebots-Check: Hinweise zu Lieferlängen nicht ermittelt")
        return out

    def _kalk_mehr_punkte(self, zeilen):
        """Paket 2c (Roadmap Phase 2): Sägen statt Lasern (CALC-010), Lieferzeit der Fremdleistung (CALC-016) und
        Hinweise zu Paaren von Zusatzarbeiten (CALC-024) – nur Hinweise."""
        from . import kalk_mehr, zusatz_mehr
        out = []
        try:
            for i, pos, laser, saege in kalk_mehr.saege_vergleich(self.positionen, zeilen, self.einst):
                st = 3 if laser < 1 else 2
                c = int(self.positionen[i].get("stueck") or 0)
                out.append(angebot_check.Punkt(
                    angebot_check.HINWEIS, f"Pos. {pos}: Sägen wäre günstiger als Lasern ({zahl_als_text(saege, st)} € "
                    f"statt {zahl_als_text(laser, st)} € je Teil, {zahl_als_text((laser - saege) * c, 2)} € bei {c} "
                    "Stück) – gerades Teil ohne Innenkonturen; bitte prüfen, nichts umgestellt.", f"pos:{i}"))
            tage, name = zusatz_mehr.lieferzeit_tage(self.positionen, self.tabellen)
            if tage:
                out.append(angebot_check.Punkt(
                    angebot_check.HINWEIS, f"Fremdleistung „{name}“ verlängert die Lieferzeit um {tage} Arbeitstage "
                    "– Lieferzeit im Angebot prüfen.", None))
            for i, p in enumerate(self.positionen):
                for n, andere, text in zusatz_mehr.hinweise(p, self.tabellen):
                    out.append(angebot_check.Punkt(angebot_check.HINWEIS, f"Pos. {p.get('pos')}: {text} ({n} + "
                                                   f"{andere}).", f"pos:{i}"))
        except Exception:           # noqa: BLE001 – nur Hinweise: nie den Check blockieren (C8-10: protokolliert)
            from . import protokoll
            protokoll.warnung("Angebots-Check: Hinweise zu Fremdleistungen nicht ermittelt")
        return out

    def _mehrmenge_punkte(self, kalk_zeilen, rechnen_=True):
        """CAM-010 (Roadmap Kalkulation Phase 1): „bis zu x Stück mehr passen ohne weitere Stange“ – Hinweis
        (mehrmenge.py). Nur mit aktuellem Schnittplan; die Probe-Rechnung wird je Schnittplan einmal gemacht."""
        from . import mehrmenge
        if self.stand_optimierung() != "aktuell" or not self.ergebnis:
            return []
        schl = (id(self.ergebnis), tuple((p.get("id"), p.get("stueck")) for p in self.positionen))
        merk = getattr(self, "_mehrmenge_cache", None)
        if merk and merk[0] == schl:
            return merk[1]
        if not rechnen_:            # Hintergrund-Check: keine Probe-Optimierung (Tempo)
            return []
        try:
            out = mehrmenge.punkte(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen, self.einst,
                                   kalk_zeilen)
        except Exception:           # nur Hinweis: nie den Check blockieren
            out = []
        self._mehrmenge_cache = (schl, out)
        return out

    def _teilbestell_punkte(self, kalk_zeilen, rechnen_=True):
        """OFFER-003 (Roadmap Phase 2): Teilbestell-Risiko (teilbestellung.py), nur mit Schwelle > 0 und aktuellem
        Schnittplan; jede Position bzw. jeder Satz wird einmal je Schnittplan allein gerechnet."""
        from . import teilbestellung
        if not teilbestellung.schwelle(self.einst) or self.stand_optimierung() != "aktuell" or not self.ergebnis:
            return []
        schl = (id(self.ergebnis), self.kopf.get("teilbestell_vorbehalt"),
                tuple((p.get("id"), p.get("stueck")) for p in self.positionen))
        merk = getattr(self, "_teilbestell_cache", None)
        if merk and merk[0] == schl:
            return merk[1]
        if not rechnen_:            # Hintergrund-Check: keine Probe-Rechnung (Tempo)
            return []
        try:
            out = teilbestellung.punkte(self.kopf, self.positionen, kalk_zeilen or self._rechnung()[0], self.k,
                                        self.st_seite._args()[4], self.einst)
        except Exception:           # nur Hinweis: nie den Check blockieren
            out = []
        self._teilbestell_cache = (schl, out)
        return out

    def teilbestell_vorbehalt_setzen(self):
        """„Erledigen“ zu OFFER-003: Haken „Vorbehalt bei Teilbestellung“ im Angebotskopf setzen."""
        from .angebot_oben import KOPF_FELD
        self._kopf_speichern(KOPF_FELD["teilbestell_vorbehalt"], "ja")
        self._kopf_anzeigen()
        return True

    def _angebotsregel_punkte(self):
        """V4 (Vorschläge 11.11.2026): eigene Wenn-Dann-Regeln (angebotsregeln.py). Hinweise, Warnungen, Rückfragen und
        „Nicht anbieten“ nach den aktuellen Regeln; Zuschläge nach den Regeln, mit denen das Angebot rechnet
        (festgeschrieben: Preisbasis)."""
        from . import angebotsregeln as ar
        try:
            aktuell = [r for r in (self.tabellen_aktuell or {}).get("angebotsregeln") or ()
                       if ar.wirkung(r) != ar.ZUSCHLAG]
            zuschlag = [r for r in (self.tabellen or {}).get("angebotsregeln") or () if ar.wirkung(r) == ar.ZUSCHLAG]
            return ar.punkte(aktuell + zuschlag, self.kopf, self.positionen, self.k,
                             (self.tabellen or {}).get("gewinde") or ())
        except Exception:           # nur Hinweise: nie den Check blockieren
            return []

    def preisluecken_uebernehmen(self):
        """„Erledigen“ zu A1: ähnliche Profilpreise als Zeilen in 'Preise' anlegen, mit Rückgängig."""
        from . import preisluecke
        liste = preisluecke.luecken(self.kopf, self.positionen, self.k, self.tabellen, self.einst)
        vorher = self._verkauf()
        ids = preisluecke.uebernehmen(self.db, liste)
        if not ids:
            return False
        self.neu_laden()
        namen = ", ".join(f"{e['profil_id']} {e['werkstoff_id']}" for e in liste)
        fest = isinstance(self.kopf.get("preisbasis"), dict)

        def zurueck():
            self.db.loeschen("preise", ids)
            self.neu_laden()
            self.f.meldung("Übernommene Profilpreise wieder gelöscht.")
        self.f.meldung(f"Profilpreis angelegt ({namen}, Stammdaten → Preise). "
                       + ("Die Preise dieses Angebots sind festgeschrieben: gilt nach „Aktuelle Preise übernehmen“."
                          if fest else preis_aenderung(vorher, self._verkauf())),
                       aktion=("Rückgängig", zurueck))
        return True

    def _lieferzeit_punkte(self):
        """I6: zugesagte Lieferzeit kürzer als die gelernte Durchlaufzeit (lernen.lieferzeit_hinweis) – Hinweis."""
        from . import lernen
        try:
            t = lernen.lieferzeit_hinweis(self.db, self.kopf)
        except Exception:
            return []
        return [("HINWEIS", t, None)] if t else []

    def _normteil_punkte(self):
        """M6: Normteile dieses Angebots ohne Einkaufspreis – Hinweis mit Sprung zu Zukaufartikel → Normteile ohne
        Preis (dort alle auf einmal eintragen)."""
        from . import zukauf
        kandidaten = {i: e["artikel_id"] for i, p in enumerate(self.positionen) if p.get("art") == ZUKAUFTEIL
                      for e in zukauf.eintraege(p)[:1] if e.get("artikel_id") is not None}
        if not kandidaten or not funktionen.zukauf_stamm(self.db):      # Liste „Normteile ohne Preis“ gehört zum Stamm
            return []
        try:
            from .normteil_preise import ids_ohne_preis
            ohne = ids_ohne_preis(self.db)
        except Exception:           # Hinweis nie wichtiger als das Angebot
            return []
        zeilen = [i for i, aid in kandidaten.items() if aid in ohne]
        if not zeilen:
            return []
        nr = [str(self.positionen[i].get("pos") or i + 1) for i in zeilen]
        return [angebot_check.Punkt(
            angebot_check.HINWEIS, f"{len(zeilen)} Normteil{'e' if len(zeilen) != 1 else ''} ohne Einkaufspreis – "
            "alle auf einmal eintragen: Zukaufartikel → Normteile ohne Preis", "normteile",
            "Pos. " + ", ".join(nr[:6]) + (" …" if len(nr) > 6 else ""))]

    def _teure_punkte(self, summen, spaeter=False, zeilen=None):
        """Maschinenvergleich (rechnet je Maschine) und Kalkulationsbasis; spaeter: die zuletzt gerechneten."""
        if spaeter:
            return list(self.__dict__.get("_teure_merker") or ())
        with tempo.abschnitt("Check: Maschinenvergleich", FEIN):
            punkte = list(self._maschinen_punkt())      # eigene Liste (der Maschinenvergleich merkt seine)
        with tempo.abschnitt("Check: Kalkulationsbasis", FEIN):
            punkte += self._kalk_punkte(summen, zeilen)
        self._teure_merker = list(punkte)
        return punkte

    def _check_spaeter(self, summen, zeilen, preis_abweichung):
        """Nach CHECK_RUHE_MS ohne weitere Änderung den Angebots-Check vollständig rechnen und anzeigen (jede neue
        Änderung startet die Ruhezeit neu)."""
        self._check_daten = (summen, zeilen, preis_abweichung)
        uhr = self.__dict__.get("_check_uhr")
        if uhr is None:
            uhr = self._check_uhr = QTimer(self)
            uhr.setSingleShot(True)
            uhr.timeout.connect(self._check_jetzt)
        uhr.start(self.CHECK_RUHE_MS)

    def _check_jetzt(self):
        daten = self.__dict__.pop("_check_daten", None)
        if daten is None or getattr(self.f, "offen", {}).get(self.id) is not self:     # Angebot inzwischen zu
            return
        self._check_letzte = daten
        # ein Stand: Eingabe-Kennung einmal, Positionswerte und Schneiddaten aus dem Merker (Performance-Update)
        self._kalk_merken = {}
        try:
            with rechnen.merker(), tempo.abschnitt("Angebots-Check nach Pause", FEIN):
                punkte = self.freigabe_punkte(*daten)
        except Exception:           # Hinweise nie wichtiger als das Angebot
            return
        finally:
            self._kalk_merken = None
        if punkte != getattr(self, "_punkte", None):
            self._punkte = punkte
            self.uebersicht_bereich.freigabe_setzen(punkte)
            self._schritte_setzen()
            self.uebersicht_rahmen.jetzt_anpassen()

    def _freigabe_punkte(self, summen):
        g = self.freigabe_offen(summen)
        return [("WARNUNG", f"Vier-Augen-Freigabe nötig ({g}) – Ausgaben → Freigeben (Admin) …", None)] if g else []

    def _preis_vergleich(self):
        """€/kg je Abmessung aus früher verschickten Angeboten (Plan C3), einmal je geöffnetem Angebot gelesen."""
        if getattr(self, "_preis_vergleich_cache", None) is None:
            try:
                verlaeufe = self.db.versand_verlaeufe(self.id)
                self._preis_vergleich_cache = plausibel.vergleich_aus(verlaeufe)
                self._preis_fein_cache = (plausibel.fein_aus(verlaeufe)       # I1: ähnliche Länge
                                          if funktionen.an(funktionen.PREIS_HINWEISE, self.db) else {})
            except Exception:       # Plausibilität ist nur ein Hinweis: nie das Angebot blockieren
                self._preis_vergleich_cache, self._preis_fein_cache = {}, {}
        return self._preis_vergleich_cache

    def _staffel_widersprueche(self, kalk_zeilen):
        """Staffelpreise (letzter gespeicherter Stand), die im Angebots-PDF dem Preis der Zeile widersprechen
        (ausgabe.staffel_widersprueche); ohne Stufen nichts."""
        sp = (self.kopf.get("staffelpreise") or {}).get("zeilen")
        if not self.stufen or not sp:
            return []
        try:
            return ausgabe.staffel_widersprueche(ausgabe.angebot(self.kopf, self.positionen, kalk_zeilen, self.k,
                                                                 self.einst, sp, ergebnis=self.ergebnis))
        except (ValueError, TypeError, KeyError, ZeroDivisionError):     # unvollständiges Angebot: ohne Prüfung
            return []

    def check_link(self, ziel):
        """„Hinspringen“ aus dem Angebots-Check (Übersicht oder Fenster); ziel wie angebot_check (ohne 'check:')."""
        art, _, wert = ziel.removeprefix("check:").partition(":")
        self.f.reiter.setCurrentWidget(self)
        if art == "pos":
            return self.zur_position(zeile=int(wert))
        if art == "bg":                 # Schweißbaugruppe öffnen (Plan Schweißbaugruppe Teil 2, A6)
            return self.baugruppe_bearbeiten([int(wert)])
        if art == "kopf":
            return self.kopf_bereich.feld_zeigen(wert)
        if art == "kunde":
            return self.kunde_zeigen()
        if art == "fracht":
            return self.kopf_bereich.feld_zeigen("fracht_modus")
        if art == "optimieren":
            return self.optimieren()
        if art == "staffeln":
            return self.reiter.setCurrentWidget(self.st_seite)
        if art == "preise":
            return self.preise_aktualisieren()
        if art == "kalkulation":
            return self.reiter.setCurrentWidget(self.kalk_seite)
        if art == "zusatzarbeiten":
            return self.reiter.setCurrentWidget(self.zusatz_seite)
        if art == "bohrungen":
            return self.bohrungen_alle_pruefen()
        if art == "stepgelb":           # K3: ungeprüfte STEP-Teile der Reihe nach bestätigen
            return self.step_gelb_pruefen([int(x) for x in wert.split(",") if x.strip().isdigit()])
        if art == "materialanfrage":     # MAT-009: alter Materialpreis → Anfrage an den Lieferanten
            return self.material_anfragen()
        if art == "ki":                 # lokale KI-Plattform: Angebotsprüfung aller Fach-Agenten
            return self.ki_pruefung()
        if art == "lernsystem" and hasattr(self.f, "lernsystem"):     # Produktionsdaten-Intelligenz
            return self.f.lernsystem()
        if art == "normteile" and getattr(self.f, "zukauf", None) is not None:      # M6
            self.f.reiter.setCurrentWidget(self.f.zukauf)
            return self.f.zukauf.normteile_zeigen()
        return None

    def ki_pruefung(self):
        """KI-Prüfung: öffnet den KI-Assistenten mit der vollständigen Angebotsprüfung (nur Vorschläge)."""
        if not hasattr(self.f, "ki_assistent"):
            return None
        d = self.f.ki_assistent()
        d.pruefen()
        return d

    def check_erledigen(self, aktionen):
        """K1: Punkte des Angebots-Checks vom Programm erledigen lassen. Ergebnis: erledigte Aktionen."""
        tun = {"optimieren": self.optimieren, "staffeln_rechnen": self.staffelpreise_rechnen,
               "preise": self.preise_aktualisieren, "preisluecke": self.preisluecken_uebernehmen,
               "gravur": self.gravur_kunde, "teilbestell": self.teilbestell_vorbehalt_setzen,
               "bestellpreis": self.bestellpreise_uebernehmen}
        erledigt = []
        for a in aktionen:
            if a in tun:
                tun[a]()
                erledigt.append(a)
        return erledigt

    def vor_verschickt(self):
        """Angebots-Check vor dem Vorgang „Verschickt“ ohne PDF. Wurde ein FEHLER oder eine WARNUNG übergangen, steht das
        mit Begründung im Versandverlauf. Ergebnis: True = Vorgang setzen."""
        punkte = self.freigabe_punkte()
        if not angebot_check.offen(punkte):
            return True
        ok, begruendung = self.check_zeigen("Als verschickt markieren", punkte)
        if ok:
            self.db.versand_merken(self.id, dict(datum=datetime.date.today().isoformat(), netto=None, datei=None,
                                                 zeit=datetime.datetime.now().isoformat(timespec="minutes"),
                                                 markiert=True, wer=self._wer_kuerzel(),
                                                 check=angebot_check.versand_eintrag(punkte, begruendung)))
        return ok

    def check_zeigen(self, weiter=None, punkte=None):
        """Fenster Angebots-Check; weiter = Text des Weiter-Knopfs (None = nur ansehen). Ergebnis: (weiter ja/nein,
        Begründung). „Hinspringen“ springt nach dem Schließen zur Stelle und zählt als Abbrechen."""
        from .angebot_check_dialog import CheckDialog
        erledigen = not (self.fremd() or self.db.nur_lesen)
        for _ in range(4):             # K1: „Erledigen“ führt aus und zeigt den Check neu
            d = CheckDialog(self, self.freigabe_punkte(mehrmenge=True) if punkte is None else punkte, weiter,
                            erledigen=erledigen)
            ok = d.exec() == QDialog.Accepted
            if not d.aktionen:
                break
            self.check_erledigen(d.aktionen)
            punkte = None
        if d.ziel:
            self.check_link(d.ziel)
        return ok, d.text_begruendung()

    def schritt_ausfuehren(self, i):
        """Schritt der Schrittanzeige ausführen (Verbesserungsplan 06.11.2026, B2): 0 Neue Position, 1 Optimieren,
        2 Angebots-Check, 3 Angebot (PDF)."""
        aktion = (self.position_neu, self.optimieren, self.check_zeigen, self.angebot_pdf)
        if 0 <= i < len(aktion):
            return aktion[i]()
        return None

    def _schritte_setzen(self):
        """Schrittanzeige; „Verschickt“ erst mit CSV-Export im Versandverlauf (Patrick 24.10.2026)."""
        csv = any(isinstance(e, dict) and e.get("art") == "csv" for e in self.kopf.get("versand") or ())
        self.schritte.setzen(schritte.erledigt(self.positionen, self.stand_optimierung(),
                                               angebot_check.offen(getattr(self, "_punkte", [])), vorgang(self.kopf),
                                               csv))
        self.reiter.ecke_anpassen()

    def _ergebnisse_anzeigen(self):
        self.uebersicht_bereich.stand_setzen(self.stand_optimierung())
        erg = self.ergebnis
        with tempo.abschnitt("Angebot: Kalkulation", FEIN):
            zeilen, summen = self._rechnung()
            summen = self.mit_cent_rundung(zeilen, summen)
        preis_abw = rechnen.preisbasis_abweichung(self.kopf, self.k_aktuell, self.tabellen_aktuell)
        self.uebersicht_bereich.preisstand_setzen(
            self.kopf.get("preisbasis"), preis_abw,
            rechnen.verschickt_abweichung(self.kopf.get("preisbasis"), summen.get("verkauf")),
            self.kopf.get("versand"))
        markiert = satzgruppen.zeilen_markieren(self.positionen, zeilen)      # Sätze getönt (27.10.2026)
        if len(summen.get("maschinen") or ()) > 1:      # MACH-006: Maschine je Zeile (nur Anzeige, Kopien)
            markiert = [dict(z, maschine=rechnen.maschine_abweichend(p, self.kopf) or self.kopf.get("maschine"))
                        if z is not None and not kein_laserteil(p) else z for p, z in zip(self.positionen, markiert)]
        self._maschinen_text = maschinen_uebersicht(self.positionen, zeilen, summen, self.kopf)
        folge = satzgruppen.anzeige_folge(self.positionen)                    # wie die Positionsliste (03.11.2026)
        self.kalk.setzen([markiert[i] for i in folge if i < len(markiert) and markiert[i]])
        if self._maschinen_text or "Maschinen:" in self.kalk_info.text():
            self._kalk_info_setzen()        # Laserstunden je Maschine gleich mit der Kalkulation (MACH-006)
        self._kalk_zeilen = zeilen
        if self.pos_modell.sicherheit_setzen(zeilen):      # A3: Spalte Sicherheit (zeigt sich mit Werten)
            self._spalten_zeigen()
        self.detail_zeigen()
        stat = self.pos_modell.status
        teile = sum(p.get("stueck") or 0 for p in self.positionen)
        gewicht = sum(w["gewicht_position"] or 0 for w in self.pos_modell.werte)
        self.uebersicht_bereich.kennzahlen_setzen(dict(
            positionen=str(sum(1 for s in stat if s)), stueck=f"{_z(teile, 0)} Stk",
            gewicht=f"{_z(gewicht)} kg"))
        self.uebersicht_bereich.meldungen_setzen(
            [(p.get("pos"), st) for p, st in zip(self.positionen, stat) if st.startswith(("FEHLER", "WARNUNG", "HINWEIS"))])
        spaeter = not self.f.stumm if self.CHECK_SOFORT is None else not self.CHECK_SOFORT
        with tempo.abschnitt("Angebot: Check", FEIN):
            punkte = self.freigabe_punkte(summen, zeilen, preis_abw, spaeter=spaeter)
        self.uebersicht_bereich.freigabe_setzen(punkte)
        self._punkte = punkte
        self._schritte_setzen()
        if spaeter:
            self._check_spaeter(summen, zeilen, preis_abw)
        kosten = rechnen.kostenarten(summen, self.einst)
        from . import co2
        self.uebersicht_bereich.kosten_setzen(kosten, co2.text(co2.angebot(self.kopf, self.positionen, zeilen, self.k,
                                                                         self.einst))
                                              if funktionen.an("funktion_co2", self.db) else None)
        vk = next(w for (_, w, _), (_, n, _) in zip(kosten, rechnen.KOSTENARTEN) if n == "verkauf")
        stand = self.stand_optimierung()
        self.kopf_bereich.gewinn_satz_setzen(summen)       # gestaffelter Gewinn: wirksamer Satz (08.11.2026)
        self.uebersicht_bereich.treffer_setzen(self._treffer_text())     # Trefferquote des Kunden (L4)
        from . import kundenhinweis
        self.kopf_bereich.kundenhinweis_setzen(kundenhinweis.fuer_angebot(self.db, self.kopf))     # Plan PROfirst G1
        if not self.db.nur_lesen:          # Kennzahlen für die Angebotsliste (im Lesemodus bleibt der alte Stand)
            self.db.kennzahlen_merken(self.id, round(vk, 2) if isinstance(vk, (int, float)) else None,
                                      "aktuell" if stand == "aktuell" else "offen" if not self.ergebnis else "veraltet",
                                      gewinn=gewinn_wirksam(summen, self.einst))
        zs = rechnen.zeit_summen(summen["zeiten"], summen.get("teile"))
        self.uebersicht_bereich.zeiten_setzen(zs)
        # Kacheln Laserzeit, Arbeitszeit, Deckungsbeitrag (U4, Konzeptbild): dieselben Zahlen wie Zeiten und
        # „Ertrag nach Herstellkosten“ im Preisaufbau
        from . import ertrag
        e = ertrag.angebot({n: w for (_, w, _), (_, n, _) in zip(kosten, rechnen.KOSTENARTEN)})
        self.uebersicht_bereich.kennzahlen_setzen(dict(
            laserzeit=rechnen.zeit_text(zs["maschine_min"]) + self._laserzeit_band_text(zs["maschine_min"]),
            arbeitszeit=rechnen.zeit_text(zs["bearbeitung_min"]),
            # Anteil in einer zweiten Zeile: die Kachel bleibt schmal (Übersicht bei 1366 px ohne Abschneiden)
            deckung=f"{_z(e['netto'])} €" + (f"<br><span style='font-weight:normal;color:{stil.umsetzen(design.TEXT_GRAU)}'>"
                                            f"{_z(100 * e['netto_anteil'], 1)} %</span>"
                                            if e["netto_anteil"] is not None else "")))
        self._wirtschaft_setzen(summen)
        self._kopfband_setzen(vk, stand, e.get("netto"))
        self._pdf_knopf_setzen()
        self.kalk_kopf.setzen(kosten, self._wirtschaft if hasattr(self, "_wirtschaft") else None,
                              {"herstell": f"{rechnen.zeit_text(zs['maschine_min'])} Maschinenzeit"})
        self.uebersicht_bereich.zeitbild_setzen(summen)
        self.uebersicht_bereich.baugruppen_setzen(self._baugruppen_kosten())
        self.uebersicht_rahmen.jetzt_anpassen()
        with tempo.abschnitt("Angebot: Wiederholteile", FEIN):
            self.wiederholteile_anzeigen()
        self.zeiten_seite.setzen(summen)
        self.zusatz_seite.setzen(summen)
        ek = ek_anzeige.sichtbar(self.db)       # ohne Recht „Einkaufspreise anzeigen“: EK-Spalten „–“ (M2.1 E)
        self.zukauf.setzen([z if ek else dict(z, **dict.fromkeys(ZUKAUF_EK, ek_anzeige.VERBORGEN))
                            for z in zukauf_zeilen(summen["zukauf"])])
        self.zukauf_info.setText(zukauf_info(summen, ek))
        self.zukauf_zeigen()
        self.summen.setText(" · ".join(f"<b>{t} {_z(w)} €</b>" if fett else f"{t} {_z(w)} €"
                                       for t, w, fett in kosten if fett or sichtbar(w)))
        self.kompakt.setzen(sorted(kompakt_zeilen(self.positionen, markiert),
                                   key=lambda z, rang={i: n for n, i in enumerate(folge)}: rang.get(z["zeile"], 0)))
        self.kompakt_ansicht.setColumnHidden(next(c for c, sp in enumerate(KOMPAKT_SPALTEN) if sp[1] == "satz"),
                                             not any(z.get("satz") for z in self.kompakt.zeilen))
        self._band_zeilen = list(zeilen)
        self._unter_texte_setzen()
        self._vorschlag_knopf_setzen()
        self._baender_setzen()
        self.pos_unter.aktualisieren()
        self.kompakt_unter.aktualisieren()
        leere_ausblenden(self.kompakt_ansicht, self.kompakt, KOMPAKT_IMMER)
        self._kalk_gruppieren()
        self._kalk_info_setzen()
        if erg:
            sw = rechnen.stangen_werte(erg, self.kopf, self.positionen, self.k, self.tabellen)
            # Schnittplan wie geladen: zugeschnittene Lieferstangen als ihre Werkstücke
            paare = rechnen.anzeige_stangen(erg, sw)
            self.stangen.setzen([dict(s, **w) for s, w in paare])
            ausw = rechnen.auswertung_zeilen(erg, sw)
            self.ausw.setzen(ausw)
            self._ausw_leiste_setzen(ausw)
            self.fehler.setzen(erg["fehler"])
        else:
            paare = []
            self.stangen.setzen([])
            self.ausw.setzen([])
            self._ausw_leiste_setzen([])
            self.fehler.setzen([])
        gleich = gleiche_ausblenden(self.stangen_ansicht, self.stangen, PLAN_GLEICH)
        self.plan_info.setText(f"{len(self.stangen.zeilen)} Stangen" + (" · für alle gleich: " + " · ".join(gleich)
                                                                          if gleich else "")
                               if self.stangen.zeilen else "Noch nicht optimiert.")
        self.fehler_titel.setText(
            "" if not erg else f"<span style='color:{design.GRUEN}'><b>✓ Alle Teile eingeplant.</b></span>"
            if not erg["fehler"] else f"<span style='color:{design.ROT}'><b>Nicht eingeplante Teile "
                                      f"({len(erg['fehler'])})</b></span>")
        self.fehler_ansicht.setVisible(bool(erg and erg["fehler"]))
        self.teile.setzen([])
        self.laengen_ansicht.setHtml(laengen_html(erg, self.kopf, self.positionen, self.k, self.tabellen, self.einst))
        hinweis = laengen_sinnvoll(erg, self.kopf, self.positionen, self.k, self.tabellen, self.einst)
        self.laengen_knopf.setVisible(bool(hinweis))
        self.laengen_hinweis.setVisible(bool(hinweis))
        self.laengen_hinweis.setText(f"<b>Lieferlängen:</b> {hinweis}" if hinweis else "")
        self.stangen_seite.setzen(paare, self._abwicklung_funktion() if erg else None)
        self.teile_baum.setzen(abmessung.teilebaum(self.kopf, self.positionen, erg))
        self.prot.setzen(self.db.protokoll(self.id))
        self._spaeter_fuellen("st_seite", lambda: self._st_seite.setzen())
        self._spaeter_fuellen("nachkalk", lambda: self._nachkalk.neu_laden())
        if self.stangen.zeilen:          # Teile der ersten Stange gleich zeigen, nicht erst nach einem Klick
            zeile = max(self.stangen_ansicht.currentIndex().row(), 0)
            self.stangen_ansicht.selectRow(min(zeile, len(self.stangen.zeilen) - 1))
            self._stange_gewaehlt(self.stangen_ansicht.currentIndex())

    # Performance-Plan P9: Staffeln und Nachkalkulation erst füllen, wenn ihr Reiter gezeigt wird oder jemand sie
    # braucht (Zugriff über self.st_seite bzw. self.nachkalk füllt nach). Ergebnis gleich, Neuladen schneller.
    def _spaeter_fuellen(self, name, fuellen):
        offen = self.__dict__.setdefault("_offen_fuellen", {})
        if self.reiter.currentWidget() is getattr(self, "_" + name):
            offen.pop(name, None)
            fuellen()
        else:
            offen[name] = fuellen

    def _verdeckte_fuellen(self, seite):
        for name in ("st_seite", "nachkalk"):
            if seite is getattr(self, "_" + name, None):
                getattr(self, name)

    def _gefuellt(self, name):
        fuellen = self.__dict__.get("_offen_fuellen", {}).pop(name, None)
        if fuellen is not None:
            fuellen()
        return getattr(self, "_" + name)

    st_seite = property(lambda self: self._gefuellt("st_seite"))
    nachkalk = property(lambda self: self._gefuellt("nachkalk"))

    def _abwicklung_funktion(self):
        """Abwicklung einer Stange für Stangen-Detail (stangen_abwicklung.stange) mit den Positionen dieses Stands."""
        positionen, profil_von = list(self.positionen), stangen_abwicklung.profil_funktion(self.kopf, self.k)
        merker = {}         # gleiche Teile auf mehreren Stangen einmal (Performance-Plan P7)
        return lambda s: stangen_abwicklung.stange(s, positionen, profil_von, merker)

    def _vorschau_netz(self, zeile):
        """3D-Modell einer Position für die Vorschau im Teilebaum: (Netz oder None, Titel). Netz aus dem STEP-Import,
        sonst aus den Eingaben des Teile-Editors (rohr3d bzw. blech3d)."""
        if not 0 <= zeile < len(self.positionen):
            return None, ""
        p = self.positionen[zeile]
        if p.get("id") is not None:
            daten = self.db.netz(p["id"])
            if daten:
                hand = self.hand_netz(p, daten)
                if hand is not None:        # V5: nach Änderung im Editor nie das alte STEP-Modell zeigen
                    from . import hand_geaendert
                    return hand, "3D aus den Eingaben – STEP " + hand_geaendert.text(p, kurz=True)
                return daten, "3D aus dem STEP-Import"
        netz = self.eingaben_netz(p)
        return netz, "3D-Modell aus den Eingaben" if netz else ""

    def hand_netz(self, p, step_daten=None):
        """Plan 3D-Viewer 18.11.2026 (V5): 3D-Modell einer STEP-Position, deren STEP-Werte im Editor von Hand geändert
        wurden: aus den Eingaben (wie im Editor), unbekannte Konturen in ihrer STEP-Form. None = unverändert (dann
        gilt das STEP-Netz) oder ohne verwertbare Eingaben."""
        from . import hand_geaendert
        if not hand_geaendert.liste(p):
            return None
        from .ansicht3d import entpacken
        daten = step_daten if step_daten is not None else (self.db.netz(p["id"]) if p.get("id") else None)
        return self.eingaben_netz(p, step_netz=entpacken(daten) if daten else None)

    def eingaben_netz(self, p, step_netz=None):
        """3D-Modell einer selbst angelegten Position aus den Eingaben ihres Editors (Patrick 12.11.2026: 3D wie bei
        STEP auch ohne STEP): Rohr/Profil aus dem Schneidweg-Rechner (rohr3d), Blech aus dem Blech-Editor
        (blech3d, gefaltet). Nur zum Ansehen, nichts wird gespeichert. None ohne verwertbare Eingaben."""
        e = blech.lesen(p.get("technik"))
        try:
            if e:
                from . import blech3d
                return blech3d.netz(e, blech.zuschnitt(e))
            profil = self.k.profile.get(p.get("profil_id"))
            if not profil or kein_laserteil(p) or not p.get("laenge"):
                return None
            from . import rohr3d
            profil = rechnen.profil_im_angebot(profil, self.kopf, p.get("profil_id"), p.get("werkstoff_id"), self.k)
            from .anbau import eingaben_mit_gravur
            e = eingaben_mit_gravur(schneidweg.aus_position(schneidweg.lesen(p.get("technik")), p, profil)[0], p)
            netz = rohr3d.netz(e, profil,
                               p.get("laenge"), p.get("naht_winkel") if naht.vorgabe(p) == naht.FEST else None,
                               dreid.schwenk_grenze(rechnen.maschine(self.kopf, self.k)))
            return rohr3d.mit_step(netz, step_netz, e, profil, p.get("laenge")) if step_netz else netz
        except (ValueError, TypeError, KeyError, ZeroDivisionError, AttributeError, IndexError):
            return None

    def _baum_gewaehlt(self, ref):
        """Position im Teilebaum gewählt: im Stangenbild hervorheben, im Schnittplan die erste Stange mit dem Teil."""
        self.stangen_seite.markieren(ref)
        if not self.ergebnis:
            return
        stangen = rechnen.anzeige_stangen(self.ergebnis)
        i = next((i for i, s in enumerate(stangen) if any(t["ref"] == ref for t in s["teile"])), None)
        if i is None:
            return
        modell = self.stangen_ansicht.model()
        quelle = modell.sourceModel() if hasattr(modell, "sourceModel") else None
        index = modell.mapFromSource(quelle.index(i, 0)) if quelle is not None else modell.index(i, 0)
        if index.isValid():
            self.stangen_ansicht.setCurrentIndex(index)
            self.stangen_ansicht.scrollTo(index)
            r = next((j for j, t in enumerate(self.teile.zeilen) if t.get("ref") == ref), None)
            if r is not None:
                self.teile_ansicht.selectRow(r)

    def _stange_gewaehlt(self, aktuell, _=None):
        if not aktuell.isValid() or not self.ergebnis:
            self.teile.setzen([])
            self.teile_titel.setText("")
            return
        zeile = self.stangen_ansicht.model().mapToSource(aktuell).row() if hasattr(
            self.stangen_ansicht.model(), "mapToSource") else aktuell.row()
        s = rechnen.anzeige_stangen(self.ergebnis)[zeile]     # in der Liste ist 'teile' die Anzahl
        self.teile.setzen([dict(t, platz=i) for i, t in enumerate(s["teile"], start=1)])
        leere_ausblenden(self.teile_ansicht, self.teile, {"platz", "pos", "artikel", "laenge", "von", "bis"})
        self.teile_titel.setText(f"<b>Teile auf Stange {s.get('nr') or zeile + 1}</b> (Stange oben wählen)")

    def _spalten_zeigen(self):
        """Sichtbare Spalten der Positionsliste: Standardspalten immer, optionale Spalten mit Werten oder nach Wahl
        unter 'Weitere Spalten', STEP-Werte und berechnete Werte über die Häkchen."""
        m = self.pos_modell
        neu = set()
        auswahl = SPALTEN_ANSICHTEN.get(getattr(self, "spalten_ansicht", "Alle"))
        for i, (art, x) in enumerate(m.spalten):
            name = m.name(i)
            # Vorrang: 1. fachlich nicht verfügbar (gibt es in der Positionsliste derzeit nicht, jede Spalte hat
            # immer ein Feld), 2. Wahl des Benutzers (Weitere Spalten / Rechtsklick auf den Kopf, je Arbeitsplatz),
            # 3. Ansicht Erfassen/Prüfen/Preis, Häkchen STEP-/berechnete Werte, leere optionale Spalten ausblenden
            if isinstance(self.spalten_wahl.get(name), bool):
                zeigen = self.spalten_wahl[name]
            elif auswahl is not None and name not in ("satz", "je_satz", "art"):
                # feste Ansicht: ihre Spalten (leere optionale nicht), dazu eigene Wahl und die beiden Schalter
                if name in self.spalten_wahl:
                    zeigen = self.spalten_wahl[name]
                elif art == "berechnet":
                    zeigen = self.zeige_berechnet.isChecked()
                elif art == "feld" and x.name in STEP_FELDER and self.zeige_step.isChecked():
                    zeigen = True
                elif name in auswahl:
                    leer_weg = name in OPTIONALE_SPALTEN or name in STEP_FELDER or art == "abweichung"
                    zeigen = not leer_weg or name == "zusatz" or self._spalte_hat_werte(i)
                else:
                    zeigen = False
            elif art == "berechnet":
                zeigen = self.zeige_berechnet.isChecked()
            elif art == "feld" and x.name in STEP_FELDER:
                zeigen = self.zeige_step.isChecked()
            elif art == "abweichung":
                zeigen = self.zeige_step.isChecked() or self._spalte_hat_werte(i)
            elif name == "satz":            # Name steht im Kopfband (04.11.2026, F3a); eintragen über Weitere Spalten
                zeigen = self.spalten_wahl.get(name, False)
            elif name == "je_satz":         # nur mit Sätzen (Einzelteile aufräumen, 04.11.2026)
                zeigen = self.spalten_wahl.get(name, any(satzgruppen.name(p) for p in self.positionen))
            elif name == "art":             # Schweißbaugruppen zeigt ihr Kopfband, nur andere Arten zählen
                zeigen = self.spalten_wahl.get(name, spalte_sichtbar(
                    [m.roh(r, i) for r in range(m.rowCount()) if not ist_baugruppe(self.positionen[r])]))
            elif name in OPTIONALE_SPALTEN:
                zeigen = self.spalten_wahl.get(name, self._spalte_hat_werte(i))
            else:
                zeigen = True
            if zeigen and self.pos_ansicht.isColumnHidden(i):
                neu.add(i)
            self.pos_ansicht.setColumnHidden(i, not zeigen)
        if neu and self.pos_ansicht.auto_groesse.eingepasst:     # neu gezeigte Spalten einpassen (sonst beim Füllen)
            self.pos_ansicht.auto_groesse.einpassen(neu)
        aus = sum(1 for i, (art, _) in enumerate(m.spalten) if m.name(i) in OPTIONALE_SPALTEN
                  and self.pos_ansicht.isColumnHidden(i))
        n = sum(1 for p in self.positionen if position_aktiv(p) or p.get("artikel"))
        if auswahl is not None:
            aus = 0
        self._pos_info_basis = (f"{n} {'Position' if n == 1 else 'Positionen'}"
                                + (f" · {aus} optionale Spalten ausgeblendet (Weitere Spalten)" if aus else ""))
        self._pos_info_zeigen()

    def _kalk_zeile(self, p):
        """Zeile der Kalkulation (Werte je Teil) zur Position p aus dem letzten Neuladen."""
        zeilen = getattr(self, "_kalk_zeilen", None) or []
        i = next((j for j, x in enumerate(self.positionen) if x is p), None)
        z = zeilen[i] if i is not None and i < len(zeilen) else None
        if isinstance(z, dict) and z.get("pos") == p.get("pos") and z.get("artikel") == p.get("artikel"):
            return z
        return next((z for z in zeilen if isinstance(z, dict) and z.get("pos") == p.get("pos")
                     and z.get("artikel") == p.get("artikel")), None)

    def detail_zeigen(self):
        """Detailbereich unter der Positionsliste für die aktuelle Zeile füllen (U4); ohne Zeile oder abgeschaltet
        (Ansicht → Detailbereich unter den Positionen) ausgeblendet."""
        d = getattr(self, "pos_detail", None)
        if d is None:
            return
        i = self.pos_ansicht.currentIndex()
        m = self.pos_modell
        r = i.row() if i.isValid() else -1
        modell = self.pos_ansicht.model()
        if r < 0 and modell is not None and modell.rowCount() and (self.height() >= DETAIL_ERSTE_AB or d.rechts):
            # ohne aktuelle Zeile zeigt der Detailbereich die erste Position (Prüfrundgang 13.11.2026, Punkt 3); die
            # Tabelle bekommt dafür keine aktuelle Zeile, sonst würde Entf o. Ä. ohne Auswahl die erste Position treffen.
            # Auf niedrigen Bildschirmen (Laptop 1366 × 768) bleibt die Höhe der Positionsliste, bis eine Zeile gewählt ist
            erste = modell.index(0, 0)
            r = modell.mapToSource(erste).row() if hasattr(modell, "mapToSource") else erste.row()
        if not 0 <= r < len(m.daten) or self.db.einstellung(DETAIL_EINSTELLUNG) is False \
                or not self.pos_ansicht.isVisible():
            d.hide()
            return
        p = m.daten[r]
        mp = m.meterpreise[r] if r < len(m.meterpreise) else None
        z = self._kalk_zeile(p)
        from . import herkunft
        d.setzen(p, m.arbeitsgaenge(r), m.werte[r] if r < len(m.werte) else None, z,
                 mp[1] if isinstance(mp, (tuple, list)) and len(mp) > 1 else None,
                 rechenweg=lambda: herkunft.bausteine(z, p, self.kopf, self.k, self.tabellen))
        d.bild_setzen(self._detail_bild(p, r) if d.rechts else None)
        d.show()

    def _detail_bild(self, p, r):
        """3D-Vorschau der Position fürs Detailpanel rechts (Entwurf 4, UI-M2): dasselbe Modell wie das kleine Bild in
        der Liste (STEP-Netz, von Hand geändert aus den Eingaben, sonst aus den Eingaben des Editors), nur größer.
        Gemerkt je Position, solange sich Technik, Länge, Profil oder Enden nicht ändern. None ohne Modell."""
        from .positions_detail import DETAIL_RECHTS_BREITE, PositionsDetail
        m = self.pos_modell
        pid = p.get("id")
        schluessel = (pid, pid in m.mit_netz) + tuple(p.get(n) for n in VORSCHAU_FELDER)
        merker = self.__dict__.setdefault("_detail_bilder", {})
        if schluessel in merker:
            return merker[schluessel]
        bild = None
        try:
            from .ansicht3d import entpacken, vorschaubild
            netz = None
            if pid in m.mit_netz:
                netz = self.hand_netz(p)
                if netz is None:
                    daten = self.db.netz(pid)
                    netz = entpacken(daten) if daten else None
            else:
                netz = self.eingaben_netz(p)
            if netz:
                bild = vorschaubild(netz, DETAIL_RECHTS_BREITE - 40, PositionsDetail.BILD_HOEHE,
                                    self.devicePixelRatioF())
        except Exception:       # noqa: BLE001  beschädigte Daten: Detailpanel ohne Bild, nie das Angebot stören
            bild = None
        if len(merker) > 64:
            merker.clear()
        merker[schluessel] = bild
        return bild

    def _preisaufbau_merken(self, an):
        self.db.einstellung_setzen(PREISAUFBAU_EINSTELLUNG, bool(an))

    def _detail_zusatz(self):
        i = self.pos_ansicht.currentIndex()
        if i.isValid():
            self.zusatzarbeiten([i.row()])

    def _pos_info_zeigen(self):
        """Zeile über der Positionsliste; mit offenen Punkten deren Zahl und das Kürzel F7 (U4)."""
        n = len(self.offene_punkte()) if hasattr(self, "pos_ansicht") else 0
        wort = "offener Punkt" if n == 1 else "offene Punkte"
        offen = f"<a href='f7' style='color:{stil.ORANGE}'>{n} {wort} (F7)</a> · " if n else ""
        self.pos_info.setText(offen + getattr(self, "_pos_info_basis", ""))     # vorn: wird nie abgekürzt

    def _spalte_hat_werte(self, c):
        return spalte_sichtbar([self.pos_modell.roh(r, c) for r in range(self.pos_modell.rowCount())])

    def _spalten_einrichten(self):
        """Positionsliste an die gemeinsame Spaltenverwaltung (spaltenbreite.AutoGroesse) anbinden (Angebotsspalten je
        Arbeitsplatz, 11.12.2026): Spalten am Kopf verschieben, Rechtsklick → ein-/ausblenden, Breite ziehen,
        Standardansicht. Kennung jeder Spalte ist ihr fester Name (pos_modell.name: Feldname, 'status',
        'berechnet:…'), nie Titel oder Nummer. Ein-/Ausblenden geht über dieselbe Wahl wie „Weitere Spalten“
        (spalten_wahl, Einstellung SPALTEN_EINSTELLUNG), es gibt nur eine Spaltenverwaltung."""
        v = self.pos_ansicht
        alt = spaltenbreite.tabellen_schluessel(v)          # bisher „PositionenModell:Pos.“ (Titel der 1. Spalte)
        v.setObjectName(POS_TABELLE)
        spaltenbreite.schluessel_umziehen(alt, POS_TABELLE)
        v.spalten_kennung = self.pos_modell.name
        v.spalte_waehlen_hook = self.spalte_waehlen
        v.sichtbarkeit_standard_hook = lambda: self.spalte_waehlen(None, None)
        v.spalten_gruppe = self._spalten_gruppe

    def _spalten_gruppe(self, c):
        art, x = self.pos_modell.spalten[c]
        if art == "berechnet":
            return "Berechnete Werte (Programm)"
        if art == "abweichung" or (art == "feld" and x.name in STEP_FELDER):
            return "STEP-Werte (aus CAD)"
        return None

    def spalten_standard(self):
        """Standardansicht der Positionsliste: Reihenfolge, Sichtbarkeit (automatisch) und Breiten zurück."""
        self.pos_ansicht.auto_groesse.standard_wiederherstellen()

    def _spalten_menue_fuellen(self):
        m, menue = self.pos_modell, self.spalten_menue
        menue.clear()
        for i, (art, x) in enumerate(m.spalten):
            name = m.name(i)
            if name not in OPTIONALE_SPALTEN:
                continue
            a = menue.addAction(str(m.headerData(i, Qt.Horizontal)) + ("" if self._spalte_hat_werte(i) else "  (leer)"))
            a.setCheckable(True)
            a.setChecked(not self.pos_ansicht.isColumnHidden(i))
            a.toggled.connect(lambda an, name=name: self.spalte_waehlen(name, an))
        menue.addSeparator()
        for haken in (self.zeige_step, self.zeige_berechnet):        # früher Häkchen neben dem Knopf (B3)
            a = menue.addAction(haken.text())
            a.setToolTip(haken.toolTip())
            a.setCheckable(True)
            a.setChecked(haken.isChecked())
            a.toggled.connect(haken.setChecked)
        menue.addSeparator()
        menue.addAction("Automatisch: Spalten mit Werten zeigen", lambda: self.spalte_waehlen(None, None))
        # Alle Spalten, Reihenfolge und Breiten: Rechtsklick auf den Spaltenkopf (gleiche Wahl, nur dieser Platz)
        standard = menue.addAction("Standardansicht wiederherstellen", self.spalten_standard)
        standard.setToolTip("Reihenfolge, Sichtbarkeit und Breiten der Spalten wie vorgegeben (nur dieser "
                            "Arbeitsplatz). Spalten verschieben: Spaltenkopf ziehen; alle Spalten ein-/ausblenden: "
                            "Rechtsklick auf den Spaltenkopf.")
        menue.setToolTipsVisible(True)

    def ansicht_waehlen(self, name):
        """Spalten-Ansicht Alle / Erfassen / Prüfen / Preis (B3) wählen, gemerkt für alle Angebote (Arbeitsplatz)."""
        if name not in SPALTEN_ANSICHT_HILFE:
            return
        self.spalten_ansicht = name
        for n, k in self.ansicht_knoepfe.items():
            k.setChecked(n == name)
        if not self.db.nur_lesen:
            self.db.einstellung_setzen(SPALTEN_ANSICHT_EINSTELLUNG, name)
        self._spalten_zeigen()

    def spalte_waehlen(self, name, zeigen):
        """Optionale Spalte fest ein- (True) oder ausblenden (False); name=None: alle wieder automatisch."""
        if name is None:
            self.spalten_wahl = {}
        else:
            self.spalten_wahl[name] = zeigen
        if not self.db.nur_lesen:          # Spaltenwahl ist Ansicht: im Lesemodus nur für diese Sitzung
            self.db.einstellung_setzen(SPALTEN_EINSTELLUNG, self.spalten_wahl)
        self._spalten_zeigen()

    # -------------------------------------------------------------- Bearbeiten
    def position_neu(self, typ=None, dialog=None):
        """Neue Position: zuerst der Typ (neue_position.TypDialog), dann Rohr / Profil = Schneidweg-Rechner mit
        Kopfzeile, Blech / Kantteil = Blech-Editor (Richtpreis als EK), Zukaufteil = Schnellanlage Zukaufartikel, leere
        Zeile = wie bisher. Ohne Rückfragen (stumm) und ohne typ:
        leere Zeile. dialog(d) bedient den Rechner statt exec (Tests). Ergebnis: Typ oder None (abgebrochen)."""
        from .neue_position import (BLECH, BLM, DXF, LEER, PDF, RAHMEN, RAHMEN3D, ROHR, ROHRZUG, SCHWEISS,
                                    TEXT_BAUTEIL, TRUMPF, UEBERNEHMEN, VORLAGE, ZUKAUF, TypDialog)
        if typ is None:
            if self.f.stumm:
                typ = LEER
            else:
                d = TypDialog(self, pdf=self.db.einstellung("pdf_zeichnung") == "ja",
                              ohne=[t for t, n in ((BLECH, "funktion_blech"), (ZUKAUF, "funktion_zukauf"),
                                                   (SCHWEISS, "funktion_schweissen")) if not funktionen.an(n)])
                if d.exec() != QDialog.Accepted or not d.typ:
                    return None
                typ = d.typ
        if typ == BLECH:
            return typ if self.blech_neu(dialog=dialog) else None
        if typ == DXF:
            return typ if self.blech_aus_dxf() else None
        if typ == TRUMPF:
            return typ if self.aus_trumpf() else None
        if typ == BLM:
            return typ if self.aus_blm() else None
        if typ == PDF:
            return typ if self.rohr_aus_pdf(dialog=dialog) else None
        if typ == ZUKAUF:
            return typ if self.zukauf_schnell(zeilen=[], blech=False) else None
        if typ == ROHR:
            return typ if self.rohr_neu(dialog=dialog) else None
        if typ == SCHWEISS:
            return typ if self.baugruppe_neu(dialog=dialog) else None
        if typ == RAHMEN:
            return typ if self.rahmen_assistent(dialog=dialog) else None
        if typ == ROHRZUG:
            return typ if self.rohrzug_assistent(dialog=dialog) else None
        if typ == RAHMEN3D:
            return typ if self.konstruktion_generator(dialog=dialog) else None
        if typ == TEXT_BAUTEIL:
            return typ if self.bauteil_aus_text(dialog=dialog) else None
        if typ == UEBERNEHMEN:
            return typ if self.positionen_uebernehmen(dialog=dialog) else None
        if typ == VORLAGE:
            return typ if self.position_aus_vorlage() else None
        self.db.position_neu(self.id, {"pos": self._naechste_pos()})
        self.neu_laden()
        r = len(self.positionen) - 1
        i = self.pos_modell.index(r, 1)
        self.reiter.setCurrentIndex(0)
        self.pos_ansicht.scrollTo(i)
        self.pos_ansicht.setCurrentIndex(i)
        self.pos_ansicht.edit(i)
        return typ

    def zeile_anhaengen(self):
        """Leere Position am Ende (↓ bzw. Eingabe in der letzten Zeile, W5), ohne Dialog; nicht, solange die letzte
        Position noch ganz leer ist (gehaltenes ↓ legt keine Reihe leerer Zeilen an). Ergebnis: True = angelegt."""
        if self.db.nur_lesen or self.fremd():
            return False
        if self.positionen and not any(self.positionen[-1].get(n) for n in ("artikel", "bezeichnung", "profil_id",
                                                                             "laenge", "stueck", "zukauf")):
            self.f.meldung("Die letzte Position ist noch leer.")
            return False
        self.db.position_neu(self.id, {"pos": self._naechste_pos()})
        self.neu_laden()
        self.f.meldung("Neue Position angelegt.")
        return True

    def _schnell_vorschau(self, text):
        from . import schnellzeile
        zeilen = schnellzeile.lesen(text, self.k.profile, self.k.werkstoffe, self._schnell_bevorzugt()) \
            if text.strip() else []
        self.schnell_vorschau.setText(schnellzeile.vorschau(zeilen[0], lambda z: rechnen.zahl(z, 1)) if zeilen else "")

    def _schnell_bevorzugt(self):
        """Werkstoffe für ein mehrdeutiges Wort der Schnellzeile (S235): letzte Position, Vorgabe step_werkstoff, dann
        die zuletzt benutzten."""
        letzter = next((p.get("werkstoff_id") for p in reversed(self.positionen) if p.get("werkstoff_id")), None)
        try:
            zuletzt = self.db.zuletzt_benutzt("werkstoff")
        except Exception:       # noqa: BLE001 – Datendatei geschlossen o. Ä.
            zuletzt = []
        return [w for w in dict.fromkeys([letzter, self.db.einstellung("step_werkstoff"), *zuletzt]) if w]

    def schnellzeile(self, text=None):
        """Positionen aus der Schnellzeile (B6) anlegen; text = mehrere Zeilen (Einfügen), sonst das Feld. Werkstoff
        ohne Angabe: der der letzten Position bzw. die Vorgabe der Einstellungen. Zeilen mit Fehler bleiben im Feld.
        Ergebnis: Anzahl angelegter Positionen."""
        from . import schnellzeile
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return 0
        quelle = self.schnell.text() if text is None else text
        zeilen = schnellzeile.lesen(quelle, self.k.profile, self.k.werkstoffe, self._schnell_bevorzugt())
        if not zeilen:
            return 0
        for z in zeilen:        # eben neu angelegte Abmessung mit eigener Profil-ID (abmessung_neu)
            pid = getattr(self, "abm_zuordnung", {}).get(z.get("rest"))
            if pid in self.k.profile and not z.get("profil_id"):
                z["profil_id"] = pid
                z["fehler"] = [x for x in z["fehler"] if "nicht gefunden" not in x]
        letzter = next((p.get("werkstoff_id") for p in reversed(self.positionen) if p.get("werkstoff_id")), None)
        vorgabe = letzter or self.db.einstellung("step_werkstoff") or None
        vorgabe = vorgabe if vorgabe in self.k.werkstoffe else None
        gut, schlecht = [], []
        self.verlauf.pause += 1
        try:
            for z in zeilen:
                if z["fehler"]:
                    schlecht.append(z)
                    continue
                werte = dict(pos=self._naechste_pos(), profil_id=z["profil_id"], laenge=z["laenge"],
                             stueck=z.get("stueck") or 1, werkstoff_id=z.get("werkstoff_id") or vorgabe)
                if z.get("artikel"):
                    werte["artikel"] = z["artikel"]
                self.db.position_neu(self.id, werte)
                self.positionen.append(dict(werte))         # für die nächste Pos.-Nummer
                gut.append(z)
        finally:
            self.verlauf.pause -= 1
        # nicht erkannte Zeilen: die erste ins Feld, die übrigen folgen nacheinander nach Eingabe (nichts geht verloren)
        rest = [z["text"] for z in schlecht] + getattr(self, "schnell_rest", [])
        self.schnell_rest = rest[1:]
        self.schnell.setText(rest[0] if rest else "")
        bericht = ("Schnellzeile – nicht erkannt", "\n".join(f"{z['text']}  ({', '.join(z['fehler'])})"
                                                             for z in schlecht)) if len(schlecht) > 1 else None
        if gut:
            self.neu_laden()
            text_ = f"{len(gut)} Position(en) aus der Schnellzeile angelegt."
            if schlecht:
                text_ += f" {len(schlecht)} Zeile(n) nicht erkannt: " + "; ".join(
                    f"„{z['text']}“ ({', '.join(z['fehler'])})" for z in schlecht[:3])
            self.rueckgaengig_anbieten(text_, bericht=bericht)
        else:
            self.f.meldung("Schnellzeile: " + "; ".join(f"„{z['text']}“: {', '.join(z['fehler'])}"
                                                        for z in schlecht[:3]), fehler=True, bericht=bericht)
        # Abmessung der Zeile im Feld fehlt in den Stammdaten: Menü „neu anlegen …“ unter dem Feld (Patrick 28.10.)
        erste = schlecht[0] if schlecht else None
        if erste and erste.get("rest") and not erste.get("profil_id") and \
                any("nicht gefunden" in x for x in erste["fehler"]):
            self.abmessung_neu_anbieten(erste["rest"], self.schnell, lambda pid: self.schnellzeile())
        return len(gut)

    def abmessung_neu_anbieten(self, text, feld=None, weiter=None):
        """Getippte Abmessung fehlt in den Stammdaten (Schnellzeile, Profilspalte): Menü unter dem Feld mit
        „Abmessung … neu anlegen …“ (profil_neu.anbieten). weiter(pid) läuft nach dem Anlegen. Ergebnis: Menü
        oder None (nur ansehen, keine Zahl im Text)."""
        if self.fremd() or self.db.nur_lesen:
            return None
        wo = feld.mapToGlobal(feld.rect().bottomLeft()) if feld is not None else None
        self.abm_menue = profil_neu.anbieten(self, text, lambda t: self.abmessung_neu(t, weiter), wo)
        return self.abm_menue

    def abmessung_neu(self, text, weiter=None, dialog=None):
        """Fenster „Neue Abmessung anlegen“ mit Form und Maßen aus text (profil_neu.vorschlag); bestätigt: Zeile in
        den Stammdaten (Profile), danach weiter(pid). Den Materialpreis rät das Programm nicht: die Meldung weist
        darauf hin, die Position zeigt ihn als fehlend. dialog(d) bedient das Fenster (Tests). Ergebnis: Profil-ID
        oder None."""
        d = profil_neu.ProfilNeuDialog(self, self.k.profile, None, self.k.profilformen, eingabe=text,
                                       bemerkung=f"im Angebot angelegt ({datetime.date.today():%d.%m.%Y})")
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or d.fehler():
            return None
        werte = d.werte()
        pid = werte["profil_id"]
        self.db.profile_anlegen([werte])
        zeile = next((z for z in self.db.zeilen("profile") if z.get("profil_id") == pid), werte)
        for k in {id(x): x for x in (self.k, getattr(self, "k_aktuell", None)) if x is not None}.values():
            k.profile[pid] = zeile
        self.abm_zuordnung = dict(getattr(self, "abm_zuordnung", {}), **{" ".join(text.split()): pid})
        if weiter:
            weiter(pid)
        self.f.meldung(f"Abmessung {pid} in den Stammdaten angelegt. Materialpreis fehlt noch: unter Einstellungen → "
                       "Werkstoffe/Materialpreise oder im Angebot über „Material …“ als Meterpreis eintragen.")
        return pid

    def _naechste_pos(self):
        vorher = [p["pos"] for p in self.positionen if isinstance(p.get("pos"), (int, float))]
        return int(max(vorher, default=0)) + 10

    def rahmen_assistent(self, dialog=None, satz_dialog=None):
        """Rahmen-Assistent (A8): Rechteckrahmen oder Quader aus Rohr ohne STEP-Datei als Satz. Die Rohre werden
        Positionen (Länge, Enden, Schneidweg) mit Netz, Einbaulage und Stößen; danach öffnet Satz in 3D (mit
        „stumpf mit Steckverbindungen“ sind die Verbindungen dort schon angelegt, mit „Knickrahmen“ öffnet
        Knickrahmen erstellen für alle Rohre). dialog(d) bzw. satz_dialog(d)
        bedienen die Fenster (Tests). Ergebnis: Name des Satzes oder None."""
        from .rahmen_dialog import RahmenDialog
        letzte = next((p for p in reversed(self.positionen) if p.get("werkstoff_id")), {})
        d = RahmenDialog(self, self.k.profile, self.k.werkstoffe,
                         letzte.get("werkstoff_id") or self.db.einstellung("step_werkstoff"))
        if not d.profile:
            self.f.meldung("Rahmen-Assistent: In den Profilen gibt es kein Quadrat-, Rechteck- oder Rundrohr.",
                           fehler=True)
            return None
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.ergebnis:
            return None
        w = d.ergebnis
        name, hinweise = self._rohre_als_satz(w)
        self.f.meldung(f"Rahmen-Assistent: Satz {name} mit {sum(len(t['lagen']) for t in w['erg']['teile'])} Rohren "
                       "angelegt." + "".join(f" {h}" for h in hinweise))
        stecken, knick = w["erg"]["stecken"], w["erg"].get("knick")
        if satz_dialog is not None or not self.f.stumm or stecken or knick:
            def bedienen(sd):
                if stecken:
                    sd.steck_alle(melden=False)
                if knick:           # Ecke Knickrahmen: alle Rohre markiert, Knickrahmen-Fenster (stumm: Vorgaben)
                    sd.teile_tab.selectAll()
                    sd.knick_erstellen(dialog=(lambda kd: QDialog.Accepted) if self.f.stumm else None,
                                       melden=not self.f.stumm)
                if satz_dialog is not None:
                    return satz_dialog(sd)
                if self.f.stumm:
                    sd._ok()
                    return sd.result()
                return sd.exec()
            self.satz_3d(satz=name, dialog=bedienen)
        return name

    def _rohre_als_satz(self, w, name_fest=False):
        """Rohre aus rahmen.bauen bzw. rohrzug.bauen (w = Ergebnis des Fensters) als Positionen eines Satzes mit
        Netz, Einbaulage und Stößen anlegen und den Schneidweg rechnen; name_fest: den Namen auch dann nehmen, wenn
        es den Satz schon gibt (Konstruktion bearbeiten, Blechteile des Satzes bleiben). Ergebnis: (Satzname,
        Hinweise)."""
        from . import rahmen
        from .ansicht3d import packen
        from .satz3d import saetze
        profil = self.k.profile[w["profil_id"]]
        name, n = w["name"], 2
        while name in saetze(self.positionen) and not name_fest:
            name, n = f"{w['name']} {n}", n + 1
        hinweise, neu = [], []
        pos_nr = self._naechste_pos()
        for t in w["erg"]["teile"]:
            je = len(t["lagen"])
            # eigenes Profil je Teil (Bauteil-Generator: Querstreben aus anderem Rohr), sonst das des Satzes
            t_pid = t.get("profil_id") or w["profil_id"]
            profil = self.k.profile[t_pid]
            pid = self.db.position_neu(self.id, dict(
                pos=pos_nr, profil_id=t_pid, werkstoff_id=t.get("werkstoff_id") or w["werkstoff_id"],
                laenge=t["laenge"], stueck=w["saetze"] * je, satz=name, je_satz=je,
                bezeichnung=f"{name} {t['name']}", technik=schneidweg.speichern(t["eingaben"])))
            pos_nr += 10
            netz = rahmen.netz(t, profil)
            if netz:
                self.db.netz_speichern(pid, packen(netz))
            neu.append((pid, t))
        # erst alle Positionen anlegen, einmal laden, je Rohr den Schneidweg rechnen (ohne neu zu laden) und am Ende
        # einmal laden: vorher wurde je Position zweimal geladen (Patrick 11.12.2026 „prüfen, ob bei jeder Position
        # neu geladen werden muss“: nein – der Schneidweg braucht nur die neue Position selbst)
        self.neu_laden()
        for pid, t in neu:
            zeile = next(r for r, q in enumerate(self.positionen) if q["id"] == pid)
            alt_stumm, self.f.stumm = self.f.stumm, True
            try:
                if not self.schneidweg_berechnen(zeile, t["eingaben"], ueberschreiben=True, laden=False):
                    hinweise.append(f"{t['name']}: Schneidweg nicht gerechnet")
            finally:
                self.f.stumm = alt_stumm
        self.db.satz_daten_speichern(self.id, name, dict(stoesse=w["erg"]["stoesse"]))
        self.neu_laden()
        return name, hinweise

    def bauteil_aus_text(self, dialog=None, satz_dialog=None, text=None, satz=None):
        """Bauteil-Generator (bauteil_generator.py, Wettbewerbsanalyse 247TailorSteel 20.11.2026): Beschreibung als
        Text, das Fenster zeigt Teile, 3D, Annahmen und Prüfung. Rohrrahmen: die Rohre werden ein Satz wie beim
        Rahmen-Assistenten (Positionen mit Schneidweg, Netz, Einbaulage, Stößen), Befestigungsplatten Blechteile
        (Blech-Editor, Richtpreis als EK) im selben Satz; danach öffnet Satz in 3D. Blechteil allein: eine Position
        wie aus dem Blech-Editor. Beschreibung und Verlauf stehen in den Daten des Satzes. dialog(d) bzw.
        satz_dialog(d) bedienen die Fenster (Tests), text füllt die Beschreibung vor. satz = gespeicherter Satz aus
        dem Generator („Satz per Text ändern“, Stufe 2): Beschreibung und Änderungen werden erneut abgespielt, nach OK
        ersetzen die neuen Positionen die alten des Satzes (gleicher Name, ein Schritt Rückgängig). Ergebnis: Name
        oder None."""
        from . import bauteil_generator as bgen, blech
        from .bauteil_generator_dialog import BauteilGeneratorDialog
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return None
        letzte = next((p for p in reversed(self.positionen) if p.get("werkstoff_id")), {})
        daten = getattr(self, "blech_daten", None) or self.db.blech_daten()
        d = BauteilGeneratorDialog(self, self.k.profile, self.k.werkstoffe,
                                   letzte.get("werkstoff_id") or self.db.einstellung("step_werkstoff"),
                                   daten["werkstoffe"], float(self.kopf.get("stange") or 6000.0),
                                   profil_anlegen=lambda t: self.abmessung_neu(t))
        alt = []
        if satz:
            gen = (self.db.satz_daten(self.id).get(satz) or {}).get("generator") or {}
            alt = [p for p in self.positionen if p.get("satz") == satz]
            if not gen.get("verlauf") or not alt:
                self.f.meldung(f"Satz {satz} stammt nicht aus „Bauteil aus Text“: dafür Satz in 3D bzw. die "
                               "Editoren nutzen.", fehler=True)
                return None
            d.setWindowTitle(f"Satz {satz} per Text ändern – Übernehmen legt den Satz neu an (Rückgängig möglich)")
            d.name.setText(satz)
            rohr = next((p for p in alt if p.get("je_satz") and p.get("profil_id")), alt[0])
            if rohr.get("werkstoff_id") in d.werkstoffe:
                d.werkstoff.setCurrentText(rohr["werkstoff_id"])
            d.wiederherstellen(gen["verlauf"])
            if rohr.get("je_satz"):
                d.saetze.setValue(max(1, round(float(rohr.get("stueck") or 0) / float(rohr["je_satz"]))))
        if text:
            d.erstellen(text)
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.ergebnis:
            return None
        g = d.ergebnis
        plan, name = g["plan"], g["name"]
        if alt and plan.get("blech"):
            self.f.meldung("Satz per Text ändern: aus dem Satz wurde ein einzelnes Blechteil. Bitte als neues "
                           "Bauteil aus Text anlegen.", fehler=True)
            return None
        e = bgen.blech_e(plan, g["blech_werkstoff_id"])
        lieferant = zukauf.lieferant_vorgabe("Blechteile")
        if plan.get("blech"):                       # einzelnes Blechteil
            erg = blech.rechnen(dict(e, stueck=g["saetze"]), daten["werkstoffe"], daten["laser"], daten["einst"])
            if erg["fehler"] or not erg.get("richtpreis"):
                self.f.meldung("Bauteil aus Text: " + "; ".join(erg["fehler"] or ["kein Richtpreis"]), fehler=True)
                return None
            ok = self._blech_anlegen(dict(e, generator=dict(text=g["text"], verlauf=g["verlauf"])), erg,
                                     dict(bezeichnung=name, artikelnr=None, stueck=g["saetze"], lieferant=lieferant))
            return name if ok else None
        teile = [dict(t, profil_id=plan["streben_profil_id"] if t.get("profil") else None)
                 for t in plan["erg"]["teile"]]
        w = dict(erg=dict(plan["erg"], teile=teile), profil_id=plan["profil_id"], werkstoff_id=g["werkstoff_id"],
                 saetze=g["saetze"], name=name)
        self.verlauf.pause += 1
        try:
            if alt:                     # alte Positionen des Satzes ersetzen (Rückgängig stellt sie wieder her)
                self.db.positionen_loeschen([p["id"] for p in alt])
                self.db.satz_daten_speichern(self.id, satz, None)
                self.neu_laden()
            name, hinweise = self._rohre_als_satz(w)
            if plan.get("platten"):
                n = plan["platten"]["anzahl"]
                erg = blech.rechnen(dict(e, stueck=n * g["saetze"]), daten["werkstoffe"], daten["laser"],
                                    daten["einst"])
                if erg["fehler"] or not erg.get("richtpreis"):
                    hinweise.append("Befestigungsplatte nicht angelegt: " + "; ".join(erg["fehler"] or
                                                                                      ["kein Richtpreis"]))
                else:
                    self._blech_anlegen(e, erg, dict(bezeichnung=f"{name} Befestigungsplatte", artikelnr=None,
                                                     stueck=n * g["saetze"], lieferant=lieferant),
                                        extra=dict(satz=name, je_satz=n), leise=True)
            sd = self.db.satz_daten(self.id).get(name) or {}
            self.db.satz_daten_speichern(self.id, name, dict(sd, generator=dict(
                text=g["text"], verlauf=g["verlauf"], annahmen=plan["annahmen"])))
        finally:
            self.verlauf.pause -= 1
        self.neu_laden()
        anzahl = sum(len(t["lagen"]) for t in teile)
        self.rueckgaengig_anbieten(
            f"Bauteil aus Text: Satz {name} mit {anzahl} Rohren" + (
                f" und {plan['platten']['anzahl']} Platten" if plan.get("platten") else "") +
            (f" geändert ({len(alt)} alte Positionen ersetzt)." if alt else " angelegt.")
            + "".join(f" {h}" for h in hinweise),
            bericht=("Bauteil aus Text", "\n".join([f"Beschreibung: {g['text']}"] +
                                                   [f"Änderung: {v}" for v in g["verlauf"][1:]] +
                                                   bgen.zusammenfassung(plan) +
                                                   [f"Annahme: {a}" for a in plan["annahmen"]] +
                                                   [f"Hinweis: {h}" for h in plan["hinweise"] + hinweise])))
        stecken = plan["erg"]["stecken"]
        if satz_dialog is not None or not self.f.stumm or stecken:
            def bedienen(sd_):
                if stecken:
                    sd_.steck_alle(melden=False)
                if satz_dialog is not None:
                    return satz_dialog(sd_)
                if self.f.stumm:
                    sd_._ok()
                    return sd_.result()
                return sd_.exec()
            self.satz_3d(satz=name, dialog=bedienen)
        return name

    def konstruktion_generator(self, dialog=None, satz_dialog=None, satz=None):
        """Rahmen- und Gestellgenerator (3D) (Rahmengenerator 2.0, Phase 4): Knoten und Rohre in beliebigen Ebenen und
        Winkeln im Konstruktionsfenster (konstruktion_dialog). Die Rohre werden ein Satz wie beim Rahmen-Assistenten
        (Positionen mit Schneidweg, Netz, Einbaulage, Stößen), die Konstruktion steht in den Daten des Satzes
        („konstruktion“); danach öffnet Satz in 3D (mit „Stöße stecken“ sind die Steckverbindungen schon angelegt).
        satz = gespeicherter Satz („Konstruktion bearbeiten“): das Fenster öffnet mit der Konstruktion, nach OK
        ersetzen die neuen Positionen die alten des Satzes (gleicher Name, ein Schritt Rückgängig). dialog(d) bzw.
        satz_dialog(d) bedienen die Fenster (Tests). Ergebnis: Name des Satzes oder None."""
        from . import konstruktion_ausgabe
        from .konstruktion_dialog import KonstruktionDialog
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return None
        letzte = next((p for p in reversed(self.positionen) if p.get("werkstoff_id")), {})
        werkstoff = letzte.get("werkstoff_id") or self.db.einstellung("step_werkstoff")
        alt, kons = [], None
        if satz:
            kons = (self.db.satz_daten(self.id).get(satz) or {}).get("konstruktion")
            alt = [p for p in self.positionen if p.get("satz") == satz]
            if not kons and alt:        # Satz aus Rahmen-Assistent, Bauteil aus Text …: Rohre exakt übernehmen
                kons, alt, grund = self._satz_als_konstruktion(satz)
                if kons is None:
                    self.f.meldung(f"Satz {satz} lässt sich nicht genau als Konstruktion übernehmen ({grund}): dafür "
                                   "Satz in 3D bzw. die Editoren nutzen.", fehler=True)
                    return None
            if not kons or not alt:
                self.f.meldung(f"Satz {satz} stammt nicht aus dem Rahmen- und Gestellgenerator: dafür Satz in 3D "
                               "bzw. die Editoren nutzen.", fehler=True)
                return None
        d = KonstruktionDialog(self, self.k.profile, self.k.werkstoffe, konstruktion=kons,
                               profil_id=letzte.get("profil_id"), werkstoff=werkstoff, name=satz or "", db=self.db)
        if not d.profile:
            self.f.meldung("Rahmen- und Gestellgenerator: In den Profilen gibt es kein Quadrat-, Rechteck- oder "
                           "Rundrohr.", fehler=True)
            return None
        if alt:
            d.setWindowTitle(f"Konstruktion {satz} bearbeiten – OK legt den Satz neu an (Rückgängig möglich)")
            rohr = next((p for p in alt if p.get("je_satz")), alt[0])
            if rohr.get("je_satz"):
                d.saetze.setValue(max(1, round(float(rohr.get("stueck") or 0) / float(rohr["je_satz"]))))
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.ergebnis:
            return None
        w = d.ergebnis
        self.verlauf.pause += 1
        try:
            if alt:                     # alte Positionen des Satzes ersetzen (Rückgängig stellt sie wieder her)
                self.db.positionen_loeschen([p["id"] for p in alt])
                self.db.satz_daten_speichern(self.id, satz, None)
                self.neu_laden()
            # Blechteile usw. eines übernommenen Satzes bleiben: dann denselben Namen behalten
            name, hinweise = self._rohre_als_satz(w, name_fest=bool(alt) and w["name"] == satz)
            sd = self.db.satz_daten(self.id).get(name) or {}
            self.db.satz_daten_speichern(self.id, name, dict(sd, konstruktion=w["konstruktion"]))
            namen = [name]
            if w.get("gespiegelt"):     # zusätzlich die gespiegelte Ausführung als eigener Satz
                from . import konstruktion as ko, konstruktion_pruefung as kp
                k2, h2 = ko.spiegeln(w["konstruktion"])
                r2 = ko.berechnen(k2, self.k.profile)
                hinweise += h2
                if r2["erg"] is None or r2["status"] == kp.ROT:
                    hinweise.append("Gespiegelte Ausführung nicht angelegt: " + "; ".join(
                        b["text"] for b in r2["befunde"] if b["stufe"] == kp.ROT))
                else:
                    n2, h3 = self._rohre_als_satz(dict(w, konstruktion=k2, erg=r2["erg"], name=f"{name} gespiegelt"))
                    hinweise += h3
                    sd = self.db.satz_daten(self.id).get(n2) or {}
                    self.db.satz_daten_speichern(self.id, n2, dict(sd, konstruktion=k2))
                    namen.append(n2)
        finally:
            self.verlauf.pause -= 1
        self.neu_laden()
        anzahl = sum(len(t["lagen"]) for t in w["erg"]["teile"])
        self.rueckgaengig_anbieten(
            f"Rahmen- und Gestellgenerator: Satz {name} mit {anzahl} Rohren" +
            (f" geändert ({len(alt)} alte Positionen ersetzt)." if alt else " angelegt.") +
            (f" Gespiegelt: Satz {namen[1]}." if len(namen) > 1 else "")
            + "".join(f" {h}" for h in hinweise),
            bericht=("Rahmen- und Gestellgenerator (3D)", "\n".join(
                konstruktion_ausgabe.text(w["konstruktion"], w["erg"], w.get("elemente"), w["saetze"]) +
                [f"Hinweis: {b['text']}" for b in w.get("befunde") or ()] + [f"Hinweis: {h}" for h in hinweise])))
        stecken, knick = w["erg"]["stecken"], w["erg"].get("knick")
        if satz_dialog is not None or not self.f.stumm or stecken or knick:
            def bedienen(sd_):
                if stecken:
                    sd_.steck_alle(melden=False)
                if knick:           # Schalter Knickrahmen: alle Rohre markiert, Knickrahmen-Fenster (stumm: Vorgaben)
                    sd_.teile_tab.selectAll()
                    sd_.knick_erstellen(dialog=(lambda kd: QDialog.Accepted) if self.f.stumm else None,
                                        melden=not self.f.stumm)
                if satz_dialog is not None:
                    return satz_dialog(sd_)
                if self.f.stumm:
                    sd_._ok()
                    return sd_.result()
                return sd_.exec()
            for n_ in namen:
                self.satz_3d(satz=n_, dialog=bedienen)
        return name

    def _satz_als_konstruktion(self, satz):
        """Rohre eines vorhandenen Satzes (gerade Rohre mit Einbaulage, z. B. aus Rahmen-Assistent oder Bauteil aus
        Text) als Konstruktion: konstruktion_vorlagen.aus_koerpern rechnet nach, dass jedes Rohr genau gleich
        herauskommt. Ergebnis (Konstruktion, Rohr-Positionen, None) oder (None, [], Grund). Andere Positionen des
        Satzes (Blechteile) gehören nicht dazu und bleiben."""
        from . import konstruktion_vorlagen as kv, rahmen
        from .netz_daten import entpacken
        netze = self.db.netze(self.id)
        rohre, pos = [], []
        for p in self.positionen:
            if p.get("satz") != satz or (self.k.profile.get(p.get("profil_id")) or {}).get("form") not in \
                    rahmen.PROFILE:
                continue
            netz = entpacken(netze[p["id"]]) if p["id"] in netze else {}
            lagen = netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else [])
            if not lagen or not p.get("laenge"):
                return None, [], f"Position {p.get('pos')} ohne Einbaulage"
            e = schneidweg.lesen(p.get("technik"))
            rohre.append(dict(name=(p.get("bezeichnung") or "").removeprefix(f"{satz} ").strip() or "Rohr",
                              profil_id=p["profil_id"], werkstoff_id=p.get("werkstoff_id"), laenge=float(p["laenge"]),
                              eingaben=dict(a=e.get("a") or {}, b=e.get("b") or {}, konturen=e.get("konturen") or []),
                              lagen=lagen))
            pos.append(p)
        if not rohre:
            return None, [], "keine Rohre"
        k, grund = kv.aus_koerpern(rohre, self.k.profile)
        return (k, pos, None) if k else (None, [], grund)

    def rohrzug_assistent(self, dialog=None, bg_dialog=None):
        """Rohrzug aus XYZ-Punkten (Plan Paket K4): gerade Rohre mit Gehrungen an den Knicken (rohrzug.py) werden
        Positionen eines Satzes mit Einbaulage wie beim Rahmen-Assistent; danach öffnet der Editor der
        Schweißbaugruppe mit allen Rohren (Satz → Schweißbaugruppe), wenn das Schweißen eingeschaltet ist.
        dialog(d) bzw. bg_dialog(d) bedienen die Fenster (Tests). Ergebnis: Name oder None."""
        from .rohrzug_dialog import RohrzugDialog
        letzte = next((p for p in reversed(self.positionen) if p.get("werkstoff_id")), {})
        d = RohrzugDialog(self, self.k.profile, self.k.werkstoffe,
                          letzte.get("werkstoff_id") or self.db.einstellung("step_werkstoff"))
        if not d.profile:
            self.f.meldung("Rohrzug: In den Profilen gibt es kein Quadrat-, Rechteck- oder Rundrohr.", fehler=True)
            return None
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.ergebnis:
            return None
        w = d.ergebnis
        name, hinweise = self._rohre_als_satz(w)
        n = w["erg"]["rohre"]
        if not funktionen.an("funktion_schweissen"):
            self.f.meldung(f"Rohrzug: Satz {name} mit {n} Rohren angelegt." + "".join(f" {h}" for h in hinweise))
            return name
        if bg_dialog is None and self.f.stumm:
            bg_dialog = lambda bd: bd._ok() or bd.result()      # noqa: E731
        ok = self.satz_zu_bg(satz=name, dialog=bg_dialog)
        self.f.meldung(f"Rohrzug: {n} Rohre mit Gehrungen angelegt" + (
            f", Schweißbaugruppe {name}." if ok else f" als Satz {name}.") + "".join(f" {h}" for h in hinweise))
        return name

    def rohr_neu(self, dialog=None, dxf=None):
        """Neue Rohr-/Profilposition im Schneidweg-Rechner mit Kopfzeile anlegen. Vorbelegt: Profil und Werkstoff der
        letzten Rohrposition (sonst erstes Profil, Werkstoff aus der Einstellung step_werkstoff), Stückzahl 1.
        dxf = (Dateiname, Ergebnis von dxf_rohr.erkennen): alles aus der Zeichnung vorbelegt (Plan 3E-12).
        Ergebnis: True = angelegt."""
        if not self.k.profile:
            self.f.meldung("Neue Position: Es gibt noch keine Profile in den Stammdaten.", fehler=True)
            return False
        letzte = next((p for p in reversed(self.positionen) if not kein_laserteil(p)
                       and p.get("profil_id") in self.k.profile), {})
        pid = letzte.get("profil_id") or sorted(self.k.profile, key=str.lower)[0]
        wst = letzte.get("werkstoff_id") or self.db.einstellung("step_werkstoff") or None
        if dxf:
            from . import dxf_rohr
            pid = dxf_rohr.profil_id(dxf[1]["profil"], self.k.profile) or \
                dxf_rohr.ersatz_profil(dxf[1]["profil"], self.k.profile) or pid
        p = dict(pos=self._naechste_pos(), profil_id=pid, werkstoff_id=wst if wst in self.k.werkstoffe else None,
                 stueck=(dxf[1].get("stueck") if dxf else None) or 1)
        d = SchneidwegDialog(self, p, self.k.profile[pid], self.kopf, self.k, self.tabellen, self.db, self.positionen,
                             neu=True)
        if dxf:
            d.dxf_uebernehmen(dxf[1], dxf[0])
        if (dialog(d) if dialog else teile_editor.ausfuehren(d)) != QDialog.Accepted:
            return False
        eingaben = d.eingaben()
        grenzen = rechnen.kontur_regel(rechnen.maschine(self.kopf, self.k), rechnen.wand_schneiden(d.profil))
        erg = schneidweg.rechnen(eingaben, d.profil, grenzen, gewinde_liste(self.tabellen), rechnen.maschine(self.kopf, self.k))
        if erg["fehler"] or d.kopf_fehler():
            self.f.meldung("Neue Position: " + " ".join(erg["fehler"] + d.kopf_fehler()), fehler=True)
            return False
        werte = dict(pos=p["pos"], **d.kopf_werte(), **erg["felder"], technik=schneidweg.speichern(eingaben))
        werte.update({k_: v for k_, v in d.naht_werte().items() if v is not None})
        werte["muster"] = d.muster_haken.wert()
        if dxf and geometrie.aus_zeichnung(dxf[1]):     # PDF/Scan: nur kalkuliert (Plan PROfirst I3)
            werte["geometrie"] = geometrie.aus_zeichnung(dxf[1])
        from . import bohrbild     # Gewinde, Senken, Flowdrill, Bohren < 0,7 × Wand: von Hand eingegeben = bestätigt
        bild = bohrbild.aus_rechner(erg, [], gewinde_liste(self.tabellen) or step.KERNLOCH,
                                    rechnen.wand_schneiden(d.profil), self.db.einstellung("fliessloch_laser"),
                                    self.db.einstellung("bohren_laser"))
        if bild:
            werte.update(bohrbild.anwenden(werte, bild, None, self.tabellen.get("zusatzarbeiten") or [],
                                           rechnen.stundensaetze(self.tabellen)))
            werte.pop("_fehlt", None)
        if erg.get("laenge"):           # Knickrahmen: gestreckte Länge
            werte["laenge"] = erg["laenge"]
        self._knicken_eintragen(werte, werte, erg)
        self._stege_eintragen(werte, werte)
        if dxf and (dxf[1].get("werkstoff_text") or dxf[1].get("text")):
            # Zeichnung (PDF/DXF): erkannte Zusatzarbeiten als Vorschlag (2a); ganzer Text: Flowdrill, Senken,
            # Einnietmuttern mit Anzahl, Gewinde als Gewinde-Vorschlag (Patrick 03.11.2026, 3a)
            from . import zeichnung_hinweise
            zh = zeichnung_hinweise.lesen(dxf[1].get("text"))
            werte["arbeitsgaenge"] = zusatz_erkennung.text_merken(
                werte.get("arbeitsgaenge"),
                " ".join(str(dxf[1].get(n) or "") for n in ("werkstoff_text", "name", "text")),
                self.db.zeilen("zusatzarbeiten"), "Zeichnung", zeichnung_hinweise.zusatz_mengen(zh, mit_bohrbild=False))
            if not werte.get("gewinde_vorschlag") and zeichnung_hinweise.gewinde_vorschlag(zh):
                werte["gewinde_vorschlag"] = zeichnung_hinweise.gewinde_vorschlag(zh)
            from . import ki_auslesen       # KI 2: lokales Sprachmodell findet weitere Zusatzarbeiten (Vorschlag)
            if ki_auslesen._aktiv(self.db):
                werte["arbeitsgaenge"] = ki_auslesen.text_merken_ki(
                    werte.get("arbeitsgaenge"), ki_auslesen.zusatz_ki(self.db, dxf[1].get("text"),
                                                                      self.db.zeilen("zusatzarbeiten")), "Zeichnung")
        pid_neu = self.db.position_neu(self.id, {k_: v for k_, v in werte.items() if v is not None})
        self.zusatz_3d_anwenden(pid_neu, getattr(d, "zusatz_neu", None))     # CAD-009
        self._radius_uebernehmen(dict(werte, id=pid_neu), eingaben)
        self.neu_laden()
        self.f.meldung(f"Pos. {p['pos']} angelegt: {werte.get('profil_id')}, Schneidweg "
                       f"{rechnen.zahl(erg['schneidweg'], 1)} mm.")
        neu_p = next((x for x in self.positionen if x.get("id") == pid_neu), None)
        fam = self.familie_aus_editor(d, neu_p)          # Teilefamilie im Editor gefüllt (CAD-010)
        if fam:
            self.f.meldung(f"Pos. {p['pos']} angelegt." + fam)
        self.zur_position(zeile=next((r for r, x in enumerate(self.positionen) if x["id"] == pid_neu), None))
        return True

    def rohr_aus_pdf(self, pfade=None, dialog=None, zuordnung=None, wand=None):
        """Rohrteile aus PDF-Zeichnungen (Plan W7, Test): ein PDF aus dem CAD (Linien) geht durch die Rohrerkennung
        der DXF (Stufe 2, pdf_vektor.py: Enden und Konturen, bei Unsicherheit das Zuordnungsfenster); sonst Profil,
        Länge, Werkstoff, Artikel, Benennung und Stückzahl aus dem Text (Stufe 1, Scans mit Tesseract,
        pdf_zeichnung.py). Profil nur aus den Maßen am Schnitt (ohne Wand): die Wandstärke wird aus den passenden
        Profilen der Stammdaten gewählt. Je Datei öffnet der Rohr-Editor damit. dialog(d) bedient den Rohr-Editor,
        zuordnung(d) das Zuordnungsfenster, wand(liste) die Wahl der Wandstärke statt exec (Tests). Ergebnis: Anzahl
        angelegter Positionen."""
        from . import dxf_rohr_dialog, pdf_vektor, pdf_zeichnung
        if self.fremd():
            return 0
        if not pfade:
            pfade, _ = QFileDialog.getOpenFileNames(self, "Aus PDF-Zeichnung", str(self.db.einstellung("dxf_ordner") or ""),
                                                    "Zeichnungen (*.pdf *.PDF *.png *.jpg *.jpeg *.tif *.tiff)")
            if not pfade:
                return 0
            self.db.einstellung_setzen("dxf_ordner", str(Path(pfade[0]).parent))
        n = 0
        for pfad in pfade:
            QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                erg = pdf_zeichnung.erkennen(pfad, self.f.programmordner)
                try:
                    linien = pdf_vektor.dxf_text(pfad) if Path(pfad).suffix.lower() == ".pdf" else None
                except Exception:       # beschädigtes PDF o. ä.: nur der Text
                    linien = None
            finally:
                QApplication.restoreOverrideCursor()
            if linien:
                lin = dxf_rohr_dialog.rohr_erkennen(self, self.db, pfad, dialog=zuordnung, text=linien)
                if lin["ok"] and not lin.get("abgebrochen"):
                    erg = pdf_zeichnung.mit_linien(lin, erg)
                elif erg["ok"]:         # Zuordnung abgebrochen oder kein Rohr in den Linien: nur der Text
                    erg["hinweise"].append("Die Linien der Zeichnung ergaben kein Rohr: nur Angaben aus dem Text.")
            if not erg["ok"]:
                self.f.meldung(f"{Path(pfad).name}: " + " ".join(erg["warnungen"]), fehler=True)
                continue
            if erg["profil"].get("wand") is None and not self._wand_waehlen(erg, Path(pfad).name, wand):
                continue
            n += bool(self.rohr_neu(dialog=dialog, dxf=(Path(pfad).name, erg)))
        if n > 1:
            self.f.meldung(f"{n} Positionen aus PDF-Zeichnungen angelegt.")
        return n

    def _wand_waehlen(self, erg, name, wand=None):
        """Profil ohne Wandstärke (aus den Maßen am Schnitt einer PDF-Zeichnung): die Profile der Stammdaten mit
        gleicher Form und gleichem Außenmaß zur Wahl (eines: ohne Frage), ohne solche das ähnlichste der Form. Setzt
        erg['profil']['wand']; False = abgebrochen oder kein Profil der Form."""
        from . import dxf_rohr
        pr = erg["profil"]
        passend = sorted((pid for pid, p in self.k.profile.items() if p.get("form") == pr["form"]
                          and abs(float(p.get("a") or 0) - pr["a"]) < 0.05
                          and abs(float(p.get("b") or p.get("a") or 0) - pr["b"]) < 0.05),
                         key=lambda pid: float(self.k.profile[pid].get("wand") or 0))
        if not passend:
            pid = dxf_rohr.ersatz_profil(dict(pr, wand=0.0), self.k.profile)
            if not pid:
                self.f.meldung(f"{name}: kein {pr['form']} in den Stammdaten.", fehler=True)
                return False
            erg["warnungen"].append(f"Kein Profil {dxf_rohr._z(pr['a'])}×{dxf_rohr._z(pr['b'])} in den Stammdaten: "
                                    f"das ähnlichste ({pid}) ist gewählt.")
        elif len(passend) == 1:
            pid = passend[0]
        else:
            if wand:
                pid = wand(passend)
            else:
                pid, ok = QInputDialog.getItem(self, "Wandstärke wählen",
                                               f"{name}: Profil {dxf_rohr._z(pr['a'])}×{dxf_rohr._z(pr['b'])} aus den "
                                               "Maßen am Schnitt, die Wandstärke steht nicht in der Zeichnung.\n"
                                               "Profil:", passend, 0, False)
                pid = pid if ok else None
            if not pid:
                return False
        p = self.k.profile[pid]
        erg["profil"] = dict(form=p.get("form"), a=float(p.get("a") or 0), b=float(p.get("b") or p.get("a") or 0),
                             wand=float(p.get("wand") or 0))
        return True

    def blech_neu(self, dialog=None):
        """Blech- oder Kantteil im Blech-Editor beschreiben; der Richtpreis wird EK eines neuen Zukaufartikels
        (Kategorie Blechteile, Artikeltyp Blech) und die Position (Zukaufteil) behält die Eingaben in 'technik'.
        dialog(d) bedient den Editor statt exec (Tests). Ergebnis: True = angelegt."""
        from .blech_dialog import BlechDialog
        d = BlechDialog(self, self.db, neu=True)
        if (dialog(d) if dialog else teile_editor.ausfuehren(d)) != QDialog.Accepted or not d.ergebnis.get("richtpreis"):
            return False
        ok = self._blech_anlegen(d.eingaben(), d.ergebnis, d.kopf_werte(), getattr(d, "zusatz_neu", None))
        if ok and getattr(d, "familie", None):          # Teilefamilie im Editor gefüllt (CAD-010)
            neu_p = next((x for x in self.positionen if x.get("id") == self._blech_pid), None)
            fam = self.familie_aus_editor(d, neu_p)
            if fam:
                self.f.meldung("Blech angelegt." + fam)
        return ok

    def _blech_anlegen(self, e, erg, kopf, zusatz_neu=None, extra=None, leise=False):
        """Neue Position (Zukaufteil) mit neuem Zukaufartikel aus Blech-Eingaben e und Ergebnis erg (blech.rechnen);
        kopf: bezeichnung, artikelnr, lieferant, stueck. extra: weitere Felder der Position (Teilefamilie: Satz,
        Baugruppe); leise: ohne Neuladen und Meldung. Ergebnis: True (leise: ID der Position) = angelegt."""
        zs = erg["zuschnitt"]
        werte, bezuege = artikel_werte(kopf["bezeichnung"], kopf["artikelnr"], "Blechteile", kopf["lieferant"],
                                       erg["richtpreis"], None)
        werte.update(artikeltyp="Blech", laenge=round(zs["laenge"], 1), breite=round(zs["breite"], 1),
                     dicke=e["dicke"], werkstoff=e["werkstoff"], herkunft=blech.QUELLE)
        try:
            eintrag = self._zukauf_neu(werte, bezuege, "Richtpreis aus dem Blech-Editor")
        except ValueError as x:
            self.f.meldung(f"Blech-Editor: {x}", fehler=True)
            return False
        extra = dict(extra or {})
        nr = extra.pop("pos", None) or self._naechste_pos()
        pid_neu = self.db.position_neu(self.id, dict(
            pos=nr, art=ZUKAUFTEIL, artikel=kopf["artikelnr"] or kopf["bezeichnung"], bezeichnung=kopf["bezeichnung"],
            stueck=kopf["stueck"], technik=blech.speichern(dict(e, richtpreise=[dict(ab=1, preis=erg["richtpreis"])])),
            gewicht_teil=round(erg["gewicht"], 3), muster=kopf.get("muster"),
            zukauf=json.dumps([eintrag], ensure_ascii=False),
            **self._blech_gewinde_felder({}, (erg.get("bohrungen") or {}).get("gewinde")), **(extra or {})))
        self._blech_pid = pid_neu
        if leise:
            return pid_neu
        zusatz_text = self.zusatz_3d_anwenden(pid_neu, zusatz_neu)       # CAD-009
        self.neu_laden()
        self.f.meldung(f"Pos. {nr} angelegt: {kopf['bezeichnung']}, Richtpreis {rechnen.zahl(erg['richtpreis'], 2)} € "
                       "je Stück als EK (Zukaufteil)." + zusatz_text)
        return True

    def aus_blm(self, pfade=None):
        """BLM/Adige-Programme (ARTUBE, BPF; Patrick 24.11.2026) wählen und wie STEP messen (step_messung/step_blm.py):
        Prüfdialog, 3D, Position wie beim STEP-Import. Ergebnis: Anzahl gewählter Dateien (0 = abgebrochen)."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return 0
        if not pfade:
            pfade, _ = QFileDialog.getOpenFileNames(
                self, "Aus BLM-Programm", str(self.db.einstellung("blm_ordner") or ""),
                "BLM ArTube und Teileprogramme (*.artube *.ARTUBE *.bpf *.BPF);;Alle (*)")
            if not pfade:
                return 0
            self.db.einstellung_setzen("blm_ordner", str(Path(pfade[0]).parent))
        from . import cad_import
        doppelt = cad_import.blm_doppelte([Path(p) for p in pfade])     # BPF neben seiner ARTUBE: nur einmal
        pfade = [str(p) for p in pfade if Path(p) not in doppelt]
        self.step_importieren(pfade)
        return len(pfade)

    def aus_trumpf(self, pfade=None):
        """Positionen aus TRUMPF-Rohrprogrammen (LST und TUBX, trumpf_programm; Patrick 20.11.2026): je Teil eine
        Position mit Profil, Werkstoff, Länge, Stückzahl (Sollanzahl der Job-Liste), Schneidweg und Einstichen aus
        dem Programm; die von TRUMPF berechnete Zeit je Teil wird Schneidzeit je Teil, wenn die Einstellung
        trumpf_zeit = ja ist. Ergebnis: Anzahl angelegter Positionen."""
        from . import step as step_mod
        from . import trumpf_programm as tp
        from .schnellzeile import werkstoff_finden
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return 0
        if not pfade:
            pfade, _ = QFileDialog.getOpenFileNames(
                self, "Aus TRUMPF-Programm", str(self.db.einstellung("trumpf_ordner") or ""),
                "TRUMPF-Rohrprogramme (*.lst *.LST *.tubx *.TUBX);;Alle (*)")
            if not pfade:
                return 0
            self.db.einstellung_setzen("trumpf_ordner", str(Path(pfade[0]).parent))
        tubx = [p for p in pfade if str(p).lower().endswith(".tubx")]
        # LST mit genau einem Teil und lesbarem Schneidweg wie eine STEP messen (Patrick 24.11.2026): 3D-Rohr aus
        # dem Schneidweg, Bohrungen, Konturen, Prüfdialog; Job-Listen und Programme ohne NC bleiben beim Wertepfad
        tubx += [p for p in pfade if str(p).lower().endswith(".lst") and p not in tubx and _lst_messbar(p)]
        if tubx:        # TUBX wie eine STEP messen (Patrick 20.11.2026): Netz, Bohrungen, Konturen, 3D, Prüfdialog
            stämme = {Path(p).stem.lower() for p in tubx}
            pfade = [p for p in pfade if p not in tubx and Path(p).stem.lower() not in stämme]
            self.step_importieren([str(p) for p in tubx])
            if not pfade:
                return len(tubx)
        teile, fehler = tp.lesen(pfade)
        modus = str(self.db.einstellung("trumpf_zeit") or "ja")
        letzter = next((p.get("werkstoff_id") for p in reversed(self.positionen) if p.get("werkstoff_id")), None)
        vorgabe = self.db.einstellung("step_werkstoff") or letzter
        hinweise, klassen, n = [], [], 0
        self.verlauf.pause += 1
        try:
            for t in teile:
                m = dict(profilform=t["profilform"], abm_a=t["a"], abm_b=t["b"], wandstaerke=t["wand"])
                pid = step_mod.finde_profil(m, self.k.profile) if t["profilform"] and t["a"] else None
                wst = werkstoff_finden(tp.werkstoff_wort(t), self.k.werkstoffe, [vorgabe, letzter]) or \
                    (vorgabe if vorgabe in self.k.werkstoffe else None)
                werte = dict(pos=self._naechste_pos(), artikel=t["artikel"], profil_id=pid, werkstoff_id=wst,
                             laenge=t["laenge"], stueck=t["stueck"] or 1, schneidweg=t["schneidweg"],
                             einstiche=t["einstiche"])
                if t["artikel"] != t["programm"]:
                    werte["bezeichnung"] = t["programm"]
                if t.get("enden") or t.get("innen"):     # Konturen je Klasse aus dem Schneidweg der LST
                    werte["konturen"] = rechnen.konturen_text(t.get("innen") or (), t.get("enden") or ())
                    m_ = rechnen.maschine(self.kopf, self.k)
                    if m_ is not None:
                        grenzen = rechnen.kontur_regel(m_, t.get("wand"))
                        werte.update(rechnen.konturklassen(t.get("innen") or (), grenzen),
                                     kontur_grenzen=rechnen.grenzen_text(grenzen))
                        klassen.append(f"{t['artikel']}: Konturen " + rechnen.klassen_text(werte))
                daten = {k_: t.get(k_) for k_ in tp._PROGRAMM_FELDER if t.get(k_) not in (None, "")}
                if daten.get("laser_an_s"):
                    werte["step_merkmale"] = json.dumps({"programm": daten}, ensure_ascii=False)
                    if modus == "ja":
                        klassen.append(f"{t['artikel']}: Zeit aus der LST je Teil: Laser an {daten['laser_an_s']:g} s"
                                       + (f", Verfahren und Drehen {daten['verfahren_s']:g} s"
                                          if daten.get("verfahren_s") is not None else "")
                                       + (f", an der Maschine gemessen {daten['gemessen_s']:g} s"
                                          if daten.get("gemessen_s") else "")
                                       + "; dazu berechnet: Nebenzeit, Messen, Entnahme und Beladen")
                # ja: Laser-an-Zeit = reine Laserzeit, Rest berechnet (rechnen.programm_laserzeit); ohne Laser-an-Zeit
                # oder ganz: ganze TRUMPF-Zeit je Teil als Schneidzeit von Hand
                if t["zeit_s"] and (modus == "ganz" or (modus != "nein" and not daten.get("laser_an_s"))):
                    werte["zeit_manuell"] = t["zeit_s"]
                self.db.position_neu(self.id, {k_: v for k_, v in werte.items() if v is not None})
                self.positionen.append(dict(werte))
                n += 1
                fehlt = [x for x, w in (("Profil", pid), ("Werkstoff", wst)) if not w]
                notiz = t["hinweise"] + ([f"{' und '.join(fehlt)} nicht gefunden ({tp.text(t)}, "
                                          f"{t['werkstoff'] or '?'}): bitte wählen"] if fehlt else [])
                if notiz:
                    hinweise.append(f"Pos. {werte['pos']} {t['artikel']}: " + "; ".join(notiz))
        finally:
            self.verlauf.pause -= 1
        bericht = ("Aus TRUMPF-Programm", "\n".join(
            [f"{t['quelle']}: {t['artikel']} – {tp.text(t)}" for t in teile] + hinweise
            + klassen + fehler))
        if n:
            self.neu_laden()
            text_ = f"{n} Position(en) aus TRUMPF-Programm angelegt"
            text_ += f", {len(hinweise)} mit Hinweis (Bericht)." if hinweise else "."
            if fehler:
                text_ += " Nicht lesbar: " + "; ".join(fehler[:2])
            self.rueckgaengig_anbieten(text_, bericht=bericht)
        else:
            self.f.meldung("Aus TRUMPF-Programm: " + ("; ".join(fehler[:3]) or "kein Teil gefunden."), fehler=True,
                           bericht=bericht)
        return n

    def blech_aus_dxf(self, pfade=None, dialog=None, rohr_dialog=None, zuordnung=None):
        """Bleche aus DXF-Dateien (3E-9): je Datei das Importfenster (alle Teile mit Haken), je angehaktem Teil eine
        Position wie aus dem Blech-Editor. Zeigt die Datei ein Rohrlaserteil in Ansichten (Rohrschnitt, 3E-12), öffnet
        stattdessen der Rohr-Editor mit Profil, Länge, Enden und Konturen aus der Zeichnung. dialog(d) bzw.
        rohr_dialog(d) bedient das Fenster statt exec (Tests). Ist die Rohrzeichnung unsicher (3E-15), kommt erst das
        Zuordnungsfenster (zuordnung(d) statt exec). Ergebnis: Anzahl."""
        from . import dxf_rohr_dialog
        from .dxf_import_dialog import DxfImportDialog
        if self.fremd():
            return 0
        if not pfade:
            pfade, _ = QFileDialog.getOpenFileNames(self, "Aus DXF", str(self.db.einstellung("dxf_ordner") or ""),
                                                    "DXF-Dateien (*.dxf *.DXF)")
            if not pfade:
                return 0
            self.db.einstellung_setzen("dxf_ordner", str(Path(pfade[0]).parent))
        werkstoffe = {z["blech_werkstoff_id"]: z for z in self.db.zeilen("blech_werkstoffe")
                      if z.get("blech_werkstoff_id")}
        laser, einst = self.db.zeilen("blechlaser"), self.db.blech_einstellungen()
        n = 0
        for pfad in pfade:
            # Rohrzeichnung (Ansichten eines Rohrlaserteils, 3E-12): Rohr-Editor mit allem aus der Zeichnung
            try:
                rohr = dxf_rohr_dialog.rohr_erkennen(self, self.db, pfad, dialog=zuordnung, blech_moeglich=True)
            except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError):
                rohr = None
            if rohr and rohr.get("abgebrochen"):
                continue
            if rohr and rohr["ok"]:
                n += bool(self.rohr_neu(dialog=rohr_dialog, dxf=(Path(pfad).name, rohr)))
                continue
            d = DxfImportDialog(self, self.db, pfad)
            if d.fehler:
                self.f.meldung(f"{Path(pfad).name}: {d.fehler}", fehler=True)
                continue
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
                continue
            for e, kopf in d.ergebnisse():
                erg = blech.rechnen(e, werkstoffe, laser, einst)
                if erg["fehler"] or not erg.get("richtpreis"):
                    self.f.meldung(f"{kopf.get('bezeichnung') or Path(pfad).name}: " + "; ".join(erg["fehler"]
                                   or ["kein Richtpreis"]), fehler=True)
                    continue
                bez = kopf.get("bezeichnung") or blech.bezeichnung_vorschlag(e, erg["zuschnitt"])
                # Stand aus der DXF merken (Blech-Editor: Zurücksetzen → wie aus STEP/DXF, Patrick 03.11.2026)
                e = dict(e, ursprung={k_: v for k_, v in e.items() if k_ not in ("stueck", "step", "ursprung")})
                if self._blech_anlegen(e, erg, dict(bezeichnung=bez, artikelnr=None, stueck=kopf["stueck"],
                                                    lieferant=zukauf.lieferant_vorgabe("Blechteile"))):
                    n += 1
        if n > 1:
            self.f.meldung(f"{n} Positionen aus DXF angelegt.")
        return n

    @blaetterbar()
    def blech_bearbeiten(self, zeile=None, dialog=None):
        """Blech-Editor einer Position aus dem Blech-Editor wieder öffnen; der neue Richtpreis wird als EK ab der
        Stückzahl der Position im Artikel eingetragen. Ergebnis: True = übernommen."""
        from .blech_dialog import BlechDialog
        if zeile is None:
            zeile = self.pos_ansicht.currentIndex().row()
        if zeile is None or not 0 <= zeile < len(self.positionen):
            return False
        p = self.positionen[zeile]
        e = blech.lesen(p.get("technik"))
        liste = zukauf.json_liste(p.get("zukauf"))
        if e is None or not liste:
            self.f.meldung("Diese Position stammt nicht aus dem Blech-Editor.", fehler=True)
            return False
        lief = ((liste[0].get("stand") or {}).get("bezug") or {}).get("lieferant") or \
            zukauf.lieferant_vorgabe("Blechteile")
        d = BlechDialog(self, self.db, dict(e, stueck=p.get("stueck") or e.get("stueck")),
                        dict(bezeichnung=p.get("bezeichnung"), artikelnr=None, lieferant=lief,
                             stueck=p.get("stueck"), muster=p.get("muster")), neu=False)
        d.p = p                 # STEP speichern: Netz der Position für die Prüfung gegen die Mutter-STEP
        self._blaettern_einbauen(d, zeile, lambda: (d.eingaben(), d.kopf_werte()))
        self._art_knopf_einbauen(d, [zeile])
        self._zusatz_knopf_einbauen(d, [zeile])
        if (dialog(d) if dialog else teile_editor.ausfuehren(d)) != QDialog.Accepted or not d.ergebnis.get("richtpreis"):
            return False
        e, erg, kopf = d.eingaben(), d.ergebnis, d.kopf_werte()
        self._blech_uebernehmen(p, e, erg, kopf["lieferant"], kopf["stueck"])
        if kopf.get("muster") != (p.get("muster") or None):     # Häkchen Muster (wie in allen Editoren)
            self.db.position_aendern(p["id"], "muster", kopf.get("muster"))
        zusatz_text = self._zusatz_editor_anwenden(d)          # Fenster „Zusatzarbeiten“ im Editor (Z4)
        zusatz_text += self.zusatz_3d_anwenden(p["id"], getattr(d, "zusatz_neu", None))     # CAD-009
        self.neu_laden()
        zusatz_text += self.familie_aus_editor(d, next((x for x in self.positionen if x.get("id") == p["id"]), None))
        st = blech_preis.stand(self.positionen[zeile]) if zeile < len(self.positionen) else None
        if st and st["angebot"]:
            self.f.meldung(f"Richtpreis {rechnen.zahl(erg['richtpreis'], 2)} € je Stück berechnet; es gilt weiter der "
                           f"Angebotspreis {blech_preis.text(st)} € (Spalte EK Blech leeren = Richtpreis)." + zusatz_text)
        else:
            self.f.meldung(f"Richtpreis {rechnen.zahl(erg['richtpreis'], 2)} € je Stück als EK übernommen." + zusatz_text)
        return True

    def blech_preis_setzen(self, zeile, preis, lieferant=None):
        """EK eines Blechteils im Angebot (Spalte „EK Blech“, Übersicht Bleche; Patrick 03.11.2026): preis > 0 =
        eingeholter Angebotspreis des Lieferanten (lieferant, sonst der des Preisstands) als Staffelzeile ab Verbrauch im
        Artikel, er gilt statt des Richtpreises; preis None = wieder der berechnete Richtpreis. Ergebnis: True =
        geändert."""
        if self.fremd() or not 0 <= zeile < len(self.positionen):
            return False
        p = self.positionen[zeile]
        st = blech_preis.stand(p, getattr(self, "blech_daten", None))
        e = blech.lesen(p.get("technik"))
        if st is None or e is None:
            return False
        liste = zukauf.json_liste(p.get("zukauf"))
        pos = p.get("pos") or zeile + 1
        alt = e.get("angebotspreis") or {}
        vorher = alt.get("vorher") or st["lieferant"] or zukauf.lieferant_vorgabe("Blechteile")
        if preis:
            menge = float(st["menge"] or p.get("stueck") or 1)
            menge = int(menge) if menge.is_integer() else menge
            lief = (lieferant or "").strip() or st["lieferant"] or zukauf.lieferant_vorgabe("Blechteile")
            try:
                self._zukauf_ek(liste[0], preis, lief, ab=menge, bemerkung=(
                    f"Angebot {lief} für Angebot {self.kopf.get('nummer') or ''} (ab {menge} St)").replace("  ", " "))
            except ValueError as x:
                self.f.meldung(str(x), fehler=True)
                return False
            e = dict(e, angebotspreis=dict(preis=round(float(preis), 4), lieferant=lief, ab=menge, vorher=vorher,
                                           datum=datetime.date.today().strftime("%d.%m.%Y")))
            self.db.position_aendern(p["id"], "technik", blech.speichern(e))
            self.db.position_aendern(p["id"], "zukauf", json.dumps(liste, ensure_ascii=False))
            self.neu_laden()
            rp = f" (Richtpreis {rechnen.zahl(st['richtpreis'], 2)} €)" if st.get("richtpreis") else ""
            self.f.meldung(f"Pos. {pos}: Angebotspreis {rechnen.zahl(preis, 2)} € je Stück von {lief} gilt{rp}.")
            return True
        daten = getattr(self, "blech_daten", None) or self.db.blech_daten()
        stueck = p.get("stueck") or e.get("stueck")
        erg = blech.rechnen(dict(e, stueck=stueck), daten["werkstoffe"], daten["laser"], daten["einst"])
        if not erg.get("richtpreis"):
            self.f.meldung(f"Pos. {pos}: kein Richtpreis – " + "; ".join(erg["fehler"]), fehler=True)
            return False
        self._blech_uebernehmen(p, e, erg, vorher, stueck, richtpreis_eintragen=True)
        self.neu_laden()
        self.f.meldung(f"Pos. {pos}: wieder Richtpreis {rechnen.zahl(erg['richtpreis'], 2)} € je Stück.")
        return True

    def bleche_uebersicht(self, dialog=None):
        """Alle Bleche des Angebots mit Richtwerten, Richtpreis und Angebotspreis (änderbar) und je Werkstoff und
        Dicke die Tafelbelegung zum Ansehen (Patrick 03.11.2026). dialog(d) bedient das Fenster statt exec (Tests).
        Ergebnis: Anzahl geänderter Preise."""
        if not ek_anzeige.pruefen(self, self.db):       # Richt- und Angebotspreise sind Einkaufspreise (M2.1 E)
            return 0
        from .blech_uebersicht import BlecheDialog
        zeilen = [r for r, p in enumerate(self.positionen) if blech.lesen(p.get("technik"))
                  and blech_preis.stand(p) is not None]
        if not zeilen:
            self.f.meldung("Im Angebot stehen keine Bleche aus dem Blech-Editor oder der STEP.", fehler=True)
            return 0
        d = BlecheDialog(self, [(r, self.positionen[r]) for r in zeilen], getattr(self, "blech_daten", None)
                         or self.db.blech_daten(), nur_lesen=bool(self.fremd() or self.db.nur_lesen))
        from .blech_uebersicht import OEFFNEN
        antwort = dialog(d) if dialog else d.exec()
        if antwort not in (QDialog.Accepted, OEFFNEN):
            return 0
        aenderungen = d.aenderungen()
        ids = {r: self.positionen[r].get("id") for r, _, _ in aenderungen}
        n = 0
        for r, preis, lief in aenderungen:       # nach jedem Setzen neu geladen: Zeile über die ID suchen
            zeile = next((i for i, p in enumerate(self.positionen) if p.get("id") == ids[r]), None)
            if zeile is not None:
                n += bool(self.blech_preis_setzen(zeile, preis, lief))
        if antwort == OEFFNEN and d.oeffnen_zeile is not None and not dialog:
            self.blech_bearbeiten(d.oeffnen_zeile)
        return n

    def step_datei_neu(self, p, wahl=None, eltern=None):
        """Datei für „STEP neu einlesen“ (Plan Teil C, A4): die gemerkte Datei der Position, eine neuere Revision im
        selben Ordner (neu_einlesen.neuere_revision) oder eine andere. wahl (Tests): 'gemerkt', 'neuer', 'andere'
        oder None = Abfrage (stumm: gemerkte Datei). Ergebnis: Pfad, ANDERE (Dateidialog gewünscht bzw. nichts
        gemerkt) oder None (abgebrochen)."""
        from . import neu_einlesen, step_pruefung
        datei = self.step_der_position(p)
        if datei is None:
            return self.ANDERE
        neuer = neu_einlesen.neuere_revision(datei)
        if wahl is None and self.f.stumm:
            wahl = "gemerkt"
        elif wahl is None:
            box = QMessageBox(QMessageBox.Question, "STEP neu einlesen",
                              f"Zu dieser Position ist die Datei\n{datei}\ngemerkt."
                              + (f"\n\n{stand}" if (stand := step_pruefung.datei_stand(p, datei)[1]) else "")
                              + (f"\n\nIm selben Ordner liegt eine neuere Datei: {neuer.name}" if neuer else ""),
                              parent=eltern or self)
            k_neu = box.addButton(f"Neuere Datei ({neuer.name})", QMessageBox.AcceptRole) if neuer else None
            k_gem = box.addButton("Gemerkte Datei", QMessageBox.AcceptRole)
            k_and = box.addButton("Andere Datei …", QMessageBox.ActionRole)
            box.addButton("Abbrechen", QMessageBox.RejectRole)
            box.setDefaultButton(k_neu or k_gem)
            box.exec()
            k = box.clickedButton()
            wahl = "neuer" if k_neu is not None and k is k_neu else "gemerkt" if k is k_gem else \
                "andere" if k is k_and else None
        if wahl == "andere":
            return self.ANDERE
        if wahl == "neuer" and neuer is not None:
            return neuer
        return datei if wahl == "gemerkt" else None

    ANDERE = "andere"

    def step_neu_lesen(self, p, wahl=None, enden=None):
        """„STEP neu einlesen“ im Rohr-Editor: Datei wie step_datei_neu wählen und messen (statt immer den
        Dateidialog zu öffnen). enden: Ende A/B dieses Teils (step_einstellungen.mit_enden; None = wie eingestellt).
        Ergebnis: Messwerte oder None."""
        datei = self.step_datei_neu(p, wahl)
        if datei is None:
            return None
        if datei == self.ANDERE:
            return self.step_messen(titel="STEP-Datei dieses Teils wählen", enden=enden)
        return self.step_messen(dateien=[str(datei)], enden=enden)

    def step_der_position(self, p):
        """STEP-Datei einer Position (Art ändern): gemerkte Herkunft, sonst im Ordner STEP des Angebotsordners bzw.
        unter den zuletzt eingelesenen Dateien nach Dateiname/Artikelnummer; None = nicht gefunden."""
        h = step.herkunft(p) or {}
        kandidaten = [Path(h["datei"])] if h.get("datei") else []
        namen = {n for n in (h.get("name"), ) if n}
        art = str(p.get("artikel") or "")
        stamm = re.sub(r"-K\d+$", "", art)
        try:
            ordner = self.f.angebot_ordner(self.kopf) / angebotsordner.STEP_ORDNER
            if h.get("name"):
                kandidaten.append(ordner / h["name"])
            kandidaten += [ordner / f"{stamm}{e}" for e in step.CAD_ENDUNGEN + tuple(x.upper() for x in step.CAD_ENDUNGEN)]
        except (OSError, AttributeError, TypeError):
            pass
        for d in getattr(self, "step_dateien_zuletzt", None) or ():
            if Path(d).name in namen or Path(d).stem == stamm:
                kandidaten.append(Path(d))
        gefunden = next((k for k in kandidaten if k and k.is_file()), None)
        if gefunden is None:            # in den PPEASE-Angebotsordner verschoben (26.11.2026)
            from . import ppease_ablage
            for k in kandidaten:
                try:
                    neu = ppease_ablage.wo(self.db, self.id, k) if k else None
                except OSError:
                    neu = None
                if neu is not None and neu.is_file():
                    return neu
        return gefunden

    def art_aendern(self, zeile=None, pfad=None, dialog=None, grund="Art geändert"):
        """Rechtsklick „Art ändern (Blech / Rohr / Dreh-/Frästeil) …“ (Patrick 04.11.2026): das Teil der Position aus
        seiner STEP-Datei neu messen, im Prüfdialog die Art wählen, Übernehmen ersetzt die Position (Pos.-Nummer,
        Stückzahl, Zusatzarbeiten bleiben; Rückgängig möglich). Ohne gefundene Datei fragt das Programm danach."""
        if zeile is None:
            zeile = self.pos_ansicht.currentIndex().row()
        if zeile is None or not 0 <= zeile < len(self.positionen):
            self.f.meldung("Bitte zuerst die Position markieren, deren Art geändert werden soll.", fehler=True)
            return None
        p = self.positionen[zeile]
        if ist_baugruppe(p):
            self.f.meldung("Eine Schweißbaugruppe hat keine Art: bitte eines ihrer Teile markieren.", fehler=True)
            return None
        pfad = pfad or self.step_der_position(p)
        if pfad is None:
            if self.f.stumm:
                self.f.meldung("Art ändern: STEP-Datei der Position nicht gefunden.", fehler=True)
                return None
            datei, _ = QFileDialog.getOpenFileName(self, f"STEP-Datei von Pos. {p.get('pos') or ''} wählen",
                                                   str(step_ablage.start_ordner(self.db)),
                                                   step.CAD_FILTER)
            if not datei:
                return None
            pfad = Path(datei)
        self.verlauf.merken()
        erg = self.step_importieren([str(pfad)], ersetzen=dict(p))
        if erg is not None:
            self.rueckgaengig_anbieten(f"Pos. {p.get('pos') or ''}: {grund}.")
        return erg

    def step_3d_nachladen(self, zeilen=None):
        """Rechtsklick „3D aus STEP nachladen …“ (Schnellimport 24.11.2026): Positionen aus der Schnellkalkulation
        bekommen den Körper der STEP für 3D-Ansicht und 3D-Editor. Die Datei wird einmal vollständig gemessen (gleiche
        Messung, Zwischenspeicher), nur das Netz wird gespeichert; Werte, Kalkulation und Zusatzarbeiten der Position
        bleiben unverändert. Weicht die neue Messung ab (z. B. andere Programmversion), steht das im Bericht.
        Ergebnis: Anzahl nachgeladener Positionen oder None."""
        from . import schnellimport
        zeilen = self._markierte_zeilen() if zeilen is None else zeilen
        offen = [r for r in zeilen if 0 <= r < len(self.positionen) and schnellimport.ist_schnell(self.positionen[r])]
        if not offen:
            self.f.meldung("3D aus STEP nachladen: keine markierte Position aus dem Schnellimport (die anderen haben "
                           "ihren STEP-Körper schon).", fehler=True)
            return None
        if self.fremd() or self.db.nur_lesen:
            return None
        je_datei = {}
        for r in offen:
            p = self.positionen[r]
            pfad = self.step_der_position(p)
            if pfad is None:
                self.f.meldung(f"3D aus STEP nachladen: STEP-Datei von Pos. {p.get('pos') or ''} nicht gefunden.",
                               fehler=True)
                continue
            je_datei.setdefault(str(pfad), []).append(p)
        n, bericht = 0, []
        for pfad, liste in je_datei.items():
            # Ende A/B, im Rohr-Editor für dieses Teil gewählt, gilt auch hier (Regel: alle Editoren, 29.11.2026)
            messwerte = self.step_messen(dateien=[pfad], modus=schnellimport.MODUS_VOLL,
                                         enden=(schneidweg.lesen(liste[0].get("technik")) or {}).get("ende_a"))
            if not messwerte:
                continue
            for m in messwerte:
                m.setdefault("_pfad", pfad)
            for p in liste:
                info = schnellimport.lesen(p) or {}
                i = schnellimport.koerper_finden(messwerte, info)
                if i is None or not messwerte[i].get("_netz"):
                    bericht.append(f"Pos. {p.get('pos') or ''}: Körper {info.get('koerper')} nicht in der Messung")
                    continue
                m = messwerte[i]
                alt = (info.get("erkennung") or {})
                if round(float(m.get("schneidweg") or 0), 2) != alt.get("schneidweg") or \
                        int(float(m.get("konturen") or 0)) != alt.get("konturen"):
                    bericht.append(f"Pos. {p.get('pos') or ''}: neue Messung weicht ab (Schneidweg "
                                   f"{alt.get('schneidweg')} → {round(float(m.get('schneidweg') or 0), 2)} mm) – Werte "
                                   "der Position bleiben, bei Bedarf „Art ändern …“ neu übernehmen")
                self.db.netz_speichern(p["id"], step.netz_mit_lagen(messwerte, [i]))
                q = schnellimport.nachgeladen(dict(p))
                self.db.position_aendern(p["id"], "technik", q["technik"])
                n += 1
        self.neu_laden()
        self.f.meldung(f"3D aus STEP nachgeladen: {n} Position(en); Werte und Kalkulation unverändert.",
                       bericht=("3D nachladen", "\n".join(bericht)) if bericht else None)
        return n

    def _art_knopf_einbauen(self, d, zeilen, step_knopf=True):
        """Knopf „Art ändern …“ im Editor (Rohr, Blech, Dreh-/Frästeil, Baugruppe, Satz in 3D; Patrick 04.11.2026:
        Schritte aus einem Editor in allen Editoren). Bei mehreren Teilen (Baugruppe, Satz) wird gefragt, welches; der
        Editor schließt ohne Speichern, danach öffnet der Prüfdialog des Teils."""
        zeilen = [r for r in zeilen if 0 <= r < len(self.positionen) and not ist_baugruppe(self.positionen[r])]
        boxen = d.findChildren(QDialogButtonBox)
        if not zeilen or not boxen or self.fremd() or self.db.nur_lesen:
            return None
        b = QPushButton("Art ändern …")
        b.setToolTip("Blech, Rohr/Profil oder Dreh-/Frästeil: das Teil aus der STEP neu messen und die Art wählen "
                     "(Änderungen in diesem Editor werden nicht gespeichert)")

        def los():
            r = zeilen[0]
            if len(zeilen) > 1:
                texte = [f"Pos. {self.positionen[z].get('pos') or ''} {self.positionen[z].get('artikel') or ''} "
                         f"{self.positionen[z].get('bezeichnung') or ''}".strip() for z in zeilen]
                wahl, ok = QInputDialog.getItem(d, "Art ändern", "Teil:", texte, 0, False)
                if not ok:
                    return
                r = zeilen[texte.index(wahl)]
            pid = self.positionen[r].get("id")
            d.reject()
            QTimer.singleShot(0, lambda: self.art_aendern(
                next((i for i, q in enumerate(self.positionen) if q.get("id") == pid), r)))
        b.clicked.connect(los)
        boxen[0].addButton(b, QDialogButtonBox.ResetRole)
        d.art_knopf = b
        if step_knopf:
            self._step_neu_knopf_einbauen(d, zeilen, boxen[0])
        return b

    def _zusatz_knopf_einbauen(self, d, zeilen, dialog=None):
        """Knopf „Zusatzarbeiten …“ im Editor (Plan Zusatzarbeiten zusammenführen, Z4; Regel 24.10.: in Rohr-,
        Blech-, Baugruppen-Editor und Satz in 3D gleich). Öffnet das Fenster „Zusatzarbeiten“ für die Position bzw.
        die Teile (Geltungsbereich: alle Teile oder ein Teil) auf dem Zwischenstand des Editors; geschrieben wird erst
        mit dem OK des Editors (_zusatz_editor_anwenden). dialog(f) bedient das Fenster statt exec (Tests)."""
        zeilen = [r for r in zeilen if 0 <= r < len(self.positionen) and not ist_baugruppe(self.positionen[r])]
        boxen = d.findChildren(QDialogButtonBox)
        if not zeilen or not boxen or self.fremd() or self.db.nur_lesen:
            return None
        b = QPushButton("Zusatzarbeiten …")
        b.setToolTip("Vorschläge, Gewinde und Zusatzarbeiten " + ("der Teile" if len(zeilen) > 1 else "der Position")
                     + " im gemeinsamen Fenster; gespeichert mit OK dieses Editors")
        d.zusatz_entwuerfe = {}
        ids = [self.positionen[r]["id"] for r in zeilen]

        def los(_=False, reiter=None, bedienen=None):
            from .zusatz_fenster import ZusatzFenster
            z = [i for pid in ids for i, q in enumerate(self.positionen) if q["id"] == pid]
            if not z:
                return False
            bereiche = []
            if len(z) > 1:
                bereiche.append((f"Alle Teile ({len(z)} Positionen)", z, None))
            for r in z:
                q = self.positionen[r]
                bereiche.append((" ".join(str(x) for x in ("Pos.", q.get("pos"), q.get("artikel") or
                                                           q.get("bezeichnung")) if x), [r], None))
            f = ZusatzFenster(self, z, reiter, None, None if self.fremd() or self.db.nur_lesen else
                              (lambda: self._zusatz_neu_eintrag(self.positionen[z[0]])),
                              bereiche=bereiche, editor=True, vorlage=d.zusatz_entwuerfe)
            f.setParent(d, f.windowFlags())
            bedienen = bedienen or dialog
            if bedienen is not None:
                bedienen(f)
            elif f.exec() != QDialog.Accepted:
                return False
            if f.ergebnis is None:
                return False
            d.zusatz_entwuerfe = {**d.zusatz_entwuerfe, **f.zwischenstand()}
            for pid in f.entwuerfe:         # zurückgenommen: wieder wie beim Öffnen
                if pid not in f.ergebnis:
                    d.zusatz_entwuerfe.pop(pid, None)
            n = len(d.zusatz_entwuerfe)
            b.setText("Zusatzarbeiten … ●" if n else "Zusatzarbeiten …")
            b.setToolTip((f"Geändert für {n} Position{'en' if n != 1 else ''}, gespeichert mit OK dieses Editors. "
                          if n else "") + "Vorschläge, Gewinde und Zusatzarbeiten im gemeinsamen Fenster")
            return True
        b.clicked.connect(los)
        boxen[0].addButton(b, QDialogButtonBox.ResetRole)
        d.zusatz_knopf, d.zusatz_oeffnen = b, los
        return b

    def _zusatz_editor_anwenden(self, d):
        """Im Editor im Fenster „Zusatzarbeiten“ Geändertes nach dem OK des Editors schreiben (Z4): je Position
        frisch aus der Datenbank, zusammengeführt mit dem, was der Editor selbst gespeichert hat (editor_felder).
        Ergebnis: Text für die Meldung ("" = nichts)."""
        from .zusatz_fenster import editor_felder
        n = 0
        for pid, (original, entwurf, _b) in (getattr(d, "zusatz_entwuerfe", None) or {}).items():
            q = self._position_frisch(pid)
            if q is None:
                continue
            felder = editor_felder(q, original, entwurf)
            for name, wert in felder.items():
                self.db.position_aendern(pid, name, wert)
            n += bool(felder)
        return f" Zusatzarbeiten für {n} Position{'en' if n != 1 else ''} gespeichert." if n else ""

    def _step_neu_knopf_einbauen(self, d, zeilen, box):
        """Knopf „STEP neu einlesen …“ in Blech-, Dreh-/Frästeil-, Baugruppen- und Satz-Editor (Plan Teil C, A1;
        Regel: Schritte aus einem Editor in allen Editoren). Der Rohr-Editor hat ihn im Menüband mit Vorschau. Das
        Teil wird aus seiner gemerkten Datei, einer neueren Revision oder einer anderen Datei neu gemessen und im
        Prüfdialog gezeigt; Übernehmen ersetzt die Position (Pos.-Nummer, Stückzahl, Zusatzarbeiten bleiben,
        Rückgängig möglich). Der Editor schließt vorher ohne Speichern."""
        b = QPushButton("STEP neu einlesen …")
        b.setToolTip("Das Teil aus seiner STEP-Datei neu messen (gemerkte Datei, neuere Revision im selben Ordner "
                     "oder andere Datei); Pos.-Nummer, Stückzahl und Zusatzarbeiten bleiben "
                     "(Änderungen in diesem Editor werden nicht gespeichert)")

        def los(wahl=None, teil=None):
            r = zeilen[0] if teil is None else teil
            if len(zeilen) > 1 and teil is None:
                texte = [f"Pos. {self.positionen[z].get('pos') or ''} {self.positionen[z].get('artikel') or ''} "
                         f"{self.positionen[z].get('bezeichnung') or ''}".strip() for z in zeilen]
                text, ok = QInputDialog.getItem(d, "STEP neu einlesen", "Teil:", texte, 0, False)
                if not ok:
                    return None
                r = zeilen[texte.index(text)]
            p = self.positionen[r]
            datei = self.step_datei_neu(p, wahl, eltern=d)
            if datei is None:
                return None
            if datei == self.ANDERE:
                if self.f.stumm:
                    self.f.meldung("STEP neu einlesen: STEP-Datei der Position nicht gefunden.", fehler=True)
                    return None
                name, _ = QFileDialog.getOpenFileName(d, f"STEP-Datei von Pos. {p.get('pos') or ''} wählen",
                                                      str(step_ablage.start_ordner(self.db)), step.CAD_FILTER)
                if not name:
                    return None
                datei = Path(name)
            pid = p.get("id")
            d.reject()

            def weiter():
                return self.art_aendern(next((i for i, q in enumerate(self.positionen) if q.get("id") == pid), r),
                                        pfad=datei, grund="STEP neu eingelesen")
            if self.f.stumm:
                return weiter()
            QTimer.singleShot(0, weiter)
            return datei
        b.clicked.connect(lambda: los())
        box.addButton(b, QDialogButtonBox.ResetRole)
        d.step_neu_knopf, d.step_neu_los = b, los
        return b

    def drehfraes_bearbeiten(self, zeile=None, dialog=None):
        """Richtpreis eines Dreh-/Frästeils (Arbeitsgänge, Rohling, Zeiten von Hand) zeigen und ändern; Übernehmen
        trägt ihn als EK ab der Stückzahl der Position im Artikel ein (Hinweis „Fremdangebot einholen“). dialog(d)
        bedient das Fenster statt exec (Tests). Ergebnis: True = übernommen."""
        from .drehfraes_dialog import DrehfraesDialog
        if zeile is None:
            zeile = self.pos_ansicht.currentIndex().row()
        if zeile is None or not 0 <= zeile < len(self.positionen):
            return False
        p = self.positionen[zeile]
        e = drehfraes_preis.lesen(p.get("technik"))
        liste = zukauf.json_liste(p.get("zukauf"))
        if e is None or not liste:
            self.f.meldung("Diese Position ist kein Dreh-/Frästeil aus dem STEP-Import.", fehler=True)
            return False
        lief = ((liste[0].get("stand") or {}).get("bezug") or {}).get("lieferant")
        netz = None
        if p.get("id") and hasattr(self.db, "netz"):        # 3D wie in der STEP (echte Form und Lage, goldgelb)
            netz = step.netz_der_art(dict(profilform=(e.get("daten") or {}).get("art") or step.DREHFRAES[0],
                                          _netz=self.db.netz(p["id"])))
        d = DrehfraesDialog(self, dict(e, stueck=p.get("stueck") or e.get("stueck") or 1),
                            self.db.drehfraes_einstellungen(), titel=p.get("bezeichnung") or "",
                            nur_lesen=self.fremd() or self.db.nur_lesen, netz=netz)
        self._art_knopf_einbauen(d, [zeile])
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.ergebnis.get("richtpreis"):
            return False
        e, erg = d.eingaben(), d.ergebnis
        stueck = e.get("stueck") or p.get("stueck") or 1
        if liste[0].get("artikel_id") is None:         # ohne Artikelstamm (12.11.2026): EK nur in der Position
            zukauf.stand_setzen(liste[0], "ek", erg["richtpreis"])
        else:               # Stammartikel: mit zentraler Verwaltung im Stamm, sonst nur in der Position (23.11.2026)
            self._zukauf_ek(liste[0], erg["richtpreis"], lief, ab=stueck,
                            bemerkung=f"{drehfraes_preis.HINWEIS} (ab {stueck:g} St)")
        ab = max(1, float(stueck))
        merk = [r for r in e.get("richtpreise") or () if isinstance(r, dict) and r.get("ab") != ab] + \
            [dict(ab=ab, preis=erg["richtpreis"])]
        for feld, wert in (("technik", drehfraes_preis.speichern(dict(e, richtpreise=merk))), ("stueck", stueck),
                           ("zukauf", json.dumps(liste, ensure_ascii=False))):
            self.db.position_aendern(p["id"], feld, wert)
        if stueck != p.get("stueck") and p.get("id"):
            h = self.satz_nachziehen(p, "stueck", stueck)
            if h:
                self.f.meldung(h)
        self.neu_laden()
        self.f.meldung(f"Richtpreis {rechnen.zahl(erg['richtpreis'], 2)} € je Stück als EK übernommen "
                       f"({drehfraes_preis.HINWEIS}).")
        return True

    def fraesen_nach(self, zeile=None, dialog=None):
        """Teil oder Baugruppe nach dem Lasern/Schweißen noch fräsen (Patrick 03.11.2026): Bearbeitungen eingeben,
        Zeiten mit den Schnittwerten des Dreh-/Frästeil-Richtpreises; Übernehmen setzt die Zusatzarbeit „Fräsen nach
        Bearbeitung“ (€/Stück) an der Position (ersetzt eine vorhandene). dialog(d) statt exec (Tests).
        Ergebnis: True = übernommen."""
        from . import fraesen_nach as fn
        from .fraesen_nach_dialog import FraesenNachDialog
        if self.fremd():
            return False
        if zeile is None:
            zeile = self.pos_ansicht.currentIndex().row()
        if zeile is None or not 0 <= zeile < len(self.positionen):
            self.f.meldung("Bitte zuerst die Position markieren.", fehler=True)
            return False
        p = self.positionen[zeile]
        e = fn.aus_position(p) or dict(werkstoff=p.get("werkstoff_id"), gewicht=p.get("gewicht_teil"),
                                       laenge=p.get("laenge"), bearbeitungen=[dict(art=fn.PLAN, anzahl=1)])
        e["stueck"] = p.get("stueck") or e.get("stueck") or 1
        d = FraesenNachDialog(self, e, self.db.drehfraes_einstellungen(),
                              titel=f"Pos. {p.get('pos') or ''} {p.get('bezeichnung') or p.get('artikel') or ''}",
                              nur_lesen=self.db.nur_lesen)
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.ergebnis.get("preis"):
            return False
        e = d.eingaben()
        liste = [z for z in rechnen.zusatz_liste(p) if z.get("quelle") != fn.QUELLE]
        liste.append(fn.eintrag(e, d.ergebnis))
        self.db.position_aendern(p["id"], "zusatz", json.dumps(liste, ensure_ascii=False))
        self.neu_laden()
        self.f.meldung(f"Pos. {p.get('pos') or ''}: Fräsen nach Bearbeitung {rechnen.zahl(d.ergebnis['preis'], 2)} € "
                       "je Stück als Zusatzarbeit eingetragen.")
        return True

    def _blech_uebernehmen(self, p, e, erg, lieferant, stueck, richtpreis_eintragen=None):
        """Eingaben e und Richtpreis erg des Blech-Editors in die Position p und als EK ab stueck in den Artikel.
        Gilt ein Angebotspreis des Lieferanten (blech_preis), bleibt er der EK (richtpreis_eintragen=True erzwingt den
        Richtpreis, z. B. beim Zurücksetzen)."""
        liste = zukauf.json_liste(p.get("zukauf"))
        aid = liste[0].get("artikel_id")
        st = blech_preis.stand(p)
        if richtpreis_eintragen is None:
            richtpreis_eintragen = not (st and st["angebot"])
        if richtpreis_eintragen:
            if aid is None and not (liste[0].get("stand") or {}).get(zukauf.MERKMALE):
                zukauf.stand_setzen(liste[0], "ek", erg["richtpreis"])     # ohne Artikelstamm (12.11.2026)
            else:       # Stammartikel bzw. nur im Angebot angelegtes Blech (23.11.2026): Staffelzeile ab Stückzahl
                self._zukauf_ek(liste[0], erg["richtpreis"], lieferant, ab=stueck,
                                bemerkung=f"Richtpreis Blech-Editor (ab {stueck} St)")
            e = {n: v for n, v in e.items() if n != "angebotspreis"}
        elif (blech.lesen(p.get("technik")) or {}).get("angebotspreis"):
            e = dict(e, angebotspreis=blech.lesen(p.get("technik"))["angebotspreis"])
        ab = max(1, float(stueck or 1))      # gemerkte Richtpreise: so unterscheiden die Stufen sie vom EK
        merk = [r for r in (blech.lesen(p.get("technik")) or {}).get("richtpreise") or ()
                if isinstance(r, dict) and r.get("ab") != ab] + [dict(ab=ab, preis=erg["richtpreis"])]
        for feld, wert in (("technik", blech.speichern(dict(e, richtpreise=merk))), ("stueck", stueck),
                           ("gewicht_teil", round(erg["gewicht"], 3)),
                           ("zukauf", json.dumps(liste, ensure_ascii=False))):
            self.db.position_aendern(p["id"], feld, wert)
        for feld, wert in self._blech_gewinde_felder(p, (erg.get("bohrungen") or {}).get("gewinde")).items():
            self.db.position_aendern(p["id"], feld, wert)
        if stueck != p.get("stueck") and p.get("id"):     # Satzposition: Stück je Satz folgt (31.10.2026)
            h = self.satz_nachziehen(p, "stueck", stueck)
            if h:
                self.f.meldung(h)

    def _blech_gewinde_felder(self, p, gewinde):
        """Im Blech-Editor gewählte Gewinde ({Gewinde: Anzahl je Teil}, Ausführung „Gewinde schneiden“) ins Bohrbild der
        Position, bestätigt: sie kosten € je Stück zusätzlich zum Blech-EK, nicht im Richtpreis (Patrick 03.11.2026).
        Zeilen gleichen Gewindes aus dem STEP-Import werden bestätigt, fehlende angehängt. Ergebnis: Feldänderungen."""
        if not gewinde:
            return {}
        from . import bohrbild
        kern = {g["gewinde"]: g.get("kernloch") for g in self.tabellen.get("gewinde") or () if g.get("gewinde")}
        liste = [dict(z) for z in bohrbild.lesen(p.get("bohrbild"))]
        for g, n in gewinde.items():
            zeilen = [z for z in liste if z.get("art") == "Bohrung" and z.get("gewinde") == g]
            for z in zeilen:
                z["status"] = bohrbild.BESTAETIGT
            if not zeilen:
                liste.append(dict(art="Bohrung", d=float(kern.get(g) or 0), anzahl=int(n), gewinde=g,
                                  status=bohrbild.BESTAETIGT))
        felder = bohrbild.anwenden(p, liste)
        return {n: felder[n] for n in ("gewinde", "gewinde_vorschlag", "bohrbild") if felder.get(n) != p.get(n)}

    def blech_gravur(self, p, hoehe):
        """Text-Gravur der Artikelnummer im Blechteil p setzen (hoehe > 0, Lage automatisch bzw. wie bisher) oder
        entfernen und den Richtpreis neu rechnen. Ergebnis: Hinweis oder None."""
        e = blech.lesen(p.get("technik"))
        liste = zukauf.json_liste(p.get("zukauf"))
        if e is None or not liste:
            return None
        text = str(p.get("artikel") or "").strip()
        alt = next((z for z in e.get("konturen") or () if z.get("art") == schneidweg.TEXT_GRAVUR and z.get("artikel")),
                   None)
        konturen = [z for z in e.get("konturen") or () if z is not alt]
        if hoehe and text:
            z = dict(alt or {}, art=schneidweg.TEXT_GRAVUR, anzahl=1, text=text, hoehe=hoehe, artikel=True)
            if alt is None or alt.get("text") != text or alt.get("hoehe") != hoehe:
                lage = blech.gravur_lage(dict(e, konturen=konturen), z) or {}
                z.update({n: lage[n] for n in ("x", "y", "winkel") if n in lage})
            konturen.append(z)
        if konturen == list(e.get("konturen") or ()):
            return None
        e = dict(e, konturen=konturen)
        werkstoffe = {z["blech_werkstoff_id"]: z for z in self.db.zeilen("blech_werkstoffe")
                      if z.get("blech_werkstoff_id")}
        stueck = p.get("stueck") or e.get("stueck")
        erg = blech.rechnen(dict(e, stueck=stueck), werkstoffe, self.db.zeilen("blechlaser"),
                            self.db.blech_einstellungen())
        if not erg.get("richtpreis"):
            return f"Pos. {p.get('pos') or ''}: Gravur nicht übernommen, " + " ".join(erg["fehler"])
        lief = ((liste[0].get("stand") or {}).get("bezug") or {}).get("lieferant") or \
            zukauf.lieferant_vorgabe("Blechteile")
        self._blech_uebernehmen(p, e, erg, lief, stueck)
        return "; ".join(f"Pos. {p.get('pos') or ''}: {h}" for h in erg["hinweise"] if "Gravur" in h) or None

    def zusatz_satz(self, zeile=None, werte=None):
        """Zusatzarbeiten für alle Positionen des Satzes der Zeile (Rechtsklick „Zusatzarbeit für ganzen Satz …“,
        Patrick 03.11.2026): das Fenster zeigt Fläche und Gewicht je Satz und € je Satz. Ergebnis wie zusatzarbeiten."""
        if zeile is None:
            zeilen = self._markierte_zeilen()
            zeile = zeilen[0] if zeilen else None
        p = self.positionen[zeile] if zeile is not None and 0 <= zeile < len(self.positionen) else None
        # auch Schweißbaugruppen im Satz und ihre Einzelteile (Patrick 04.11.2026, F2a)
        satz = satz_menge.von(p, self.positionen) if p else ""
        zeilen = [i for i, _ in satz_menge.zusatz_positionen(self.positionen, satz)] if satz else []
        if not zeilen:
            self.f.meldung("Zusatzarbeit für ganzen Satz: Bitte eine Position markieren, die in einem Satz steht "
                           "(Spalte Satz).", fehler=True)
            return False
        return self.zusatzarbeiten(zeilen, werte, satz=satz)

    def _satz_info(self, satz, zeilen):
        """Angaben für das Zusatz-Fenster eines ganzen Satzes: Positionen, Stück je Satz (Einzelteile von Baugruppen:
        je Baugruppe × Baugruppen je Satz), Fläche und Gewicht."""
        je = dict(satz_menge.zusatz_positionen(self.positionen, satz))
        art = "Baugruppe" if any(ist_baugruppe(q) and satz_menge.name(q) == satz for q in self.positionen) else "Satz"
        return dict(name=satz, art=art, positionen=[self.positionen[r] for r in zeilen],
                    je=[je.get(r, satz_menge.je_satz(self.positionen[r])) for r in zeilen],
                    mengen=satz_flaeche.mengen(self.positionen, satz, self.k))

    def _zusatz_zeilen(self):
        """Markierte Zeilen für Zusatzarbeiten: ist nur die Kopfzeile eines zugeklappten Satzes markiert, steht sie
        für den ganzen Satz (Patrick 04.11.2026). Ergebnis: (Zeilen, Satzname oder None)."""
        zeilen = self._markierte_zeilen()
        if len(zeilen) == 1:
            satz = getattr(self, "satz_zeilen", {}).get(zeilen[0])
            if satz and satz in self.satz_zu:
                alle = [i for i, _ in satz_menge.zusatz_positionen(self.positionen, satz)]
                if alle:
                    return alle, satz
        # alle Positionen eines Satzes markiert (Klick auf das Kopfband, 04.11.2026): Fenster für den ganzen Satz
        satz = satz_menge.von(self.positionen[zeilen[0]], self.positionen) if zeilen else ""
        if satz and len(zeilen) > 1:
            alle = [i for i, _ in satz_menge.zusatz_positionen(self.positionen, satz)]
            if set(zeilen) - {i for i in zeilen if ist_baugruppe(self.positionen[i])} == set(alle):
                return alle, satz
        return zeilen, None

    def zusatzarbeiten(self, zeilen=None, werte=None, satz=None):
        """Gewinde und Zusatzarbeiten der markierten Positionen wählen (gemeinsames Fenster, zusatz_fenster).
        werte = (Gewinde, JSON) setzt sie ohne Fenster (Tests, Bildschirmfotos); satz = Name, wenn zeilen alle Positionen eines Satzes sind (das
        Fenster zeigt dann Fläche, Gewicht und € je Satz). Ergebnis: True = gespeichert."""
        if zeilen is None:
            zeilen, satz = self._zusatz_zeilen()
        if not zeilen:
            self.f.meldung("Bitte zuerst die Position(en) markieren.", fehler=True)
            return False
        if werte is None:           # gemeinsames Fenster für Position, Markierte oder Satz (Plan Z3)
            return self.zusatz_fenster(zeilen, satz=satz)
        # Mehrere Positionen (Plan Angebotsablauf V0): nur das Gemeinsame zeigen und ändern, eigene Werte bleiben
        vorher = zusatz_dialog.gemeinsam([self.positionen[r] for r in zeilen]) if len(zeilen) > 1 else None
        # Stand beim Öffnen je Position (Plan Zusatzarbeiten zusammenführen, Z0): ändert „Bohrungen prüfen …“ aus dem
        # offenen Fenster die Position, darf das OK des Fensters das nicht mit seinem alten Stand überschreiben
        beim_oeffnen = {self.positionen[r]["id"]: zusatz_dialog.stand_merken(self.positionen[r]) for r in zeilen}
        ids = list(beim_oeffnen)        # IDs in Reihenfolge der Zeilen beim Öffnen
        for i, r in enumerate(zeilen):
            p = next((x for x in self.positionen if x["id"] == ids[i]), None) if i < len(ids) else None
            p = p or self.positionen[r]     # Liste kann inzwischen neu geladen sein: Position über die ID
            if vorher is None:
                gewinde, zusatz = zusatz_dialog.nachgezogen(p, beim_oeffnen.get(p["id"]), werte)
            else:
                gewinde, zusatz = zusatz_dialog.zusammenfuehren(p, vorher, werte)
            self.db.position_aendern(p["id"], "gewinde", gewinde)
            self.db.position_aendern(p["id"], "zusatz", zusatz)
        self.f.meldung(f"Zusatzarbeiten für {self._satz_info(satz, zeilen)['art']} {satz} ({len(zeilen)} Positionen) "
                       "gespeichert." if satz else
                       f"Zusatzarbeiten für {len(zeilen)} Position(en) gespeichert.")
        self.neu_laden()
        return True

    def _zusatz_bereiche(self, zeilen, satz=None, titel=None):
        """Geltungsbereiche zur Wahl im Fenster „Zusatzarbeiten“ (Plan Z3): [(Text, Zeilen, Satz)], zuerst der aus
        dem Einsprung, dann diese Position, ihr Satz und das ganze Angebot (doppelte fallen weg)."""
        def text(z, sname):
            if sname:
                art = "Baugruppe" if any(ist_baugruppe(q) and satz_menge.name(q) == sname
                                         for q in self.positionen) else "Satz"
                return f"{art} {sname} ({len(z)} Positionen)"
            if len(z) == 1:
                q = self.positionen[z[0]]
                return "Diese Position" + (f" (Pos. {q['pos']})" if q.get("pos") else "")
            if len(z) == len(self.positionen):
                return f"Ganzes Angebot ({len(z)} Positionen)"
            return f"Markierte ({len(z)} Positionen)"
        out = []

        def dazu(t, z, sname):
            if z and not any(sorted(x[1]) == sorted(z) for x in out):
                out.append((t or text(z, sname), list(z), sname))
        dazu(titel, zeilen, satz)
        dazu(None, zeilen[:1], None)
        sname = satz_menge.von(self.positionen[zeilen[0]], self.positionen)
        if sname:
            dazu(None, [i for i, _ in satz_menge.zusatz_positionen(self.positionen, sname)], sname)
        dazu(None, list(range(len(self.positionen))), None)
        return out

    def zusatz_fenster(self, zeilen, reiter=None, dialog=None, satz=None, titel=None, alle_arbeitsgaenge=False):
        """Gemeinsames Fenster „Zusatzarbeiten“ (Plan „Zusatzarbeiten, Bohrungen prüfen und Vorschläge
        zusammenführen“, Z3) für die Position in Zeile zeilen bzw. die Positionen in zeilen (satz = ganzer Satz,
        titel = Text des Geltungsbereichs): Reiter Offen, Bohrungen und Gewinde, Zusatzarbeiten auf Entwürfen; OK
        speichert nur die geänderten Felder. dialog(d) bedient das Fenster statt exec (Tests).
        Ergebnis: True = mit OK geschlossen."""
        from .zusatz_fenster import ZusatzFenster
        zeilen = [zeilen] if isinstance(zeilen, int) else list(zeilen)
        zeilen = [r for r in zeilen if r < len(self.positionen)]
        if not zeilen:
            return False
        p = self.positionen[zeilen[0]]
        weitere = {} if kein_laserteil(p) else {"Schweißnaht …": lambda: self.schweissnaht(zeilen[:1])}
        neu = None if self.fremd() or self.db.nur_lesen else lambda: self._zusatz_neu_eintrag(p)
        with tempo.abschnitt("Zusatzarbeiten: Fenster aufbauen"):
            d = ZusatzFenster(self, zeilen, reiter, weitere, neu, satz=satz,
                              bereiche=self._zusatz_bereiche(zeilen, satz, titel),
                              alle_arbeitsgaenge=alle_arbeitsgaenge)
        if dialog is not None:
            dialog(d)
        elif d.exec() != QDialog.Accepted:
            return False
        if d.ergebnis is None:
            return False
        for pid, felder in d.ergebnis.items():
            for name, wert in felder.items():
                self.db.position_aendern(pid, name, wert)
        fehlt = sorted(d.fehlt)
        nach = {q["id"]: q for q in self.positionen}
        if len(d.ergebnis) == 1:
            q = nach.get(next(iter(d.ergebnis))) or {}
            text = f"Zusatzarbeiten von Pos. {q.get('pos') or ''} gespeichert."
        elif d.ergebnis:
            text = f"Zusatzarbeiten für {len(d.ergebnis)} Positionen gespeichert."
        else:
            text = "Nichts geändert."
        self.f.meldung(text + (f" Zusatzarbeit {', '.join(fehlt)} fehlt in den Stammdaten (Einstellungen › "
                               "Zusatzarbeiten)." if fehlt else ""), fehler=bool(fehlt))
        if d.ergebnis:
            self.neu_laden()
        return True                 # OK gedrückt (wie bisher auch ohne Änderung)

    # ------------------------------------------------------- Vorschläge und Schnellmenü (Plan 03.11.2026)
    def _vorschlag_zeilen(self, zeilen):
        return [r for r in (range(len(self.positionen)) if zeilen is None else zeilen) if r < len(self.positionen)]

    def vorschlaege_uebernehmen(self, zeilen=None, namen=None):
        """Offene Vorschläge (Erkennung, Regeln) der Positionen (alle oder zeilen) übernehmen, mit Preisstand und
        Herkunft; namen = nur diese Zusatzarbeiten. Ergebnis: Anzahl übernommener Zusatzarbeiten."""
        if self.fremd() or self.db.nur_lesen:
            return 0
        n = 0
        for r in self._vorschlag_zeilen(zeilen):
            p = self.positionen[r]
            vs = [v for v in self.pos_modell.vorschlaege[r] if namen is None or v["name"] in namen]
            if not vs:
                continue
            neu = zusatz_erkennung.uebernehmen(p, vs, self.tabellen)
            if neu != p.get("zusatz"):
                self.db.position_aendern(p["id"], "zusatz", neu)
                n += len(rechnen.zusatz_liste(dict(zusatz=neu))) - len(rechnen.zusatz_liste(p))
        self.f.meldung(f"{n} Vorschlag übernommen, wird jetzt gerechnet." if n == 1 else
                       f"{n} Vorschläge übernommen, werden jetzt gerechnet." if n else "Keine offenen Vorschläge.")
        self.neu_laden()
        return n

    # ------------------------------------------------------- ✓/✗ je Zusatzarbeit, Gewinde, Bohrung (04.11.2026)
    def _bohrbild(self, r):
        """Bohrbild der Position r wie im Dialog „Bohrungen prüfen“ (aus STEP ergänzt), [] ohne."""
        from . import bohrbild
        p = self.positionen[r] if r < len(self.positionen) else None
        if not p or not bohrbild_moeglich(p) or self.fremd():
            return []
        gewinde = [(g["gewinde"], g.get("kernloch")) for g in self.tabellen.get("gewinde") or () if g.get("gewinde")]
        try:
            return bohrbild.aus_position(p, gewinde, rechnen.wand_position(p, self.k))
        except Exception:           # Anzeige darf nie scheitern
            return []

    def unter_knopf(self, r, aktion, ja):
        """✓ bzw. ✗ an einer Unterzeile (Patrick 04.11.2026: „so für alle Zusatzarbeiten“, auch Gewinde und Bohrungen):
        eingetragene Zusatzarbeit bzw. Gewinde ✓ = bestätigt (grün gefüllt, noch einmal = zurück), ✗ = entfernen;
        automatische (Regel) ✓ = fest übernehmen, ✗ = abwählen; offene Bohrung aus STEP ✓ = bestätigen, ✗ =
        ablehnen. Ergebnis: True = geändert."""
        from . import arbeitsgaenge, bohrbild
        if r >= len(self.positionen) or self.fremd() or self.db.nur_lesen:
            return False
        p = self.positionen[r]
        art, name = aktion["art"], aktion["name"]
        nr = p.get("pos") or ""
        if art == "auto":
            return self.arbeitsgang_annehmen(p["id"], name) if ja else self.arbeitsgang_ablehnen(p["id"], name)
        if art == "bohr":
            paar = self.offen_paare().get(r) if ja else None
            if paar and any(i == name for _g, i in paar[1]):     # Senkung bestätigt: Einnietmuttern nicht dazu (F6a)
                pid = p["id"]
                self.vorschlaege_ablehnen([r], namen={paar[0]})
                r = next((i for i, q in enumerate(self.positionen) if q["id"] == pid), r)
            liste = self._bohrbild(r)
            if not isinstance(name, int) or name >= len(liste):
                return False
            liste[name] = dict(liste[name], status=bohrbild.BESTAETIGT if ja else bohrbild.ABGELEHNT)
            return self.bohrungen_pruefen([r], werte=(liste, None))
        if ja:
            self.db.position_aendern(p["id"], "arbeitsgaenge", arbeitsgaenge.bestaetigen(p, name, zurueck=aktion.get("ok")))
            self.f.meldung(f"Pos. {nr}: „{name}“ " + ("nicht mehr als bestätigt markiert." if aktion.get("ok")
                                                       else "bestätigt."))
            self.neu_laden()
            return True
        if art == "gewinde":
            liste = [dict(z, status=bohrbild.ABGELEHNT) if z.get("status") == bohrbild.BESTAETIGT and z.get("gewinde")
                     else z for z in self._bohrbild(r)]
            if liste:
                ok = self.bohrungen_pruefen([r], werte=(liste, ""))
            else:
                self.db.position_aendern(p["id"], "gewinde", None)
                ok = True
            self.db.position_aendern(p["id"], "arbeitsgaenge", arbeitsgaenge.bestaetigen(
                self._position_frisch(p["id"]) or p, name, zurueck=True))
            self.f.meldung(f"Pos. {nr}: Gewinde entfernt (zurückholen: Doppelklick auf die Spalte Bohrungen bzw. "
                           "Gewinde).")
            self.neu_laden()
            return ok
        liste = [e for e in rechnen.zusatz_liste(p) if e.get("name") != name]
        self.db.position_aendern(p["id"], "zusatz", json.dumps(liste, ensure_ascii=False) if liste else None)
        self.db.position_aendern(p["id"], "arbeitsgaenge", arbeitsgaenge.bestaetigen(
            self._position_frisch(p["id"]) or p, name, zurueck=True))
        self.f.meldung(f"Pos. {nr}: „{name}“ entfernt (wieder eintragen: Rechtsklick → Zusatzarbeit hinzufügen).")
        self.neu_laden()
        return True

    def bohr_vorschlaege(self):
        """Offene Bohrungen aus STEP je Gruppe: {(Ausführung, Gewinde): [(Zeile, Index im Bohrbild)]} (aus den
        Unterzeilen, ohne neu zu rechnen)."""
        out = {}
        for r, zeilen in sorted(getattr(self, "unter_texte", {}).items()):
            for z in zeilen:
                a = getattr(z, "aktion", None)
                if a and a["art"] == "bohr":
                    out.setdefault((a.get("gruppe"), a.get("gewinde")), []).append((r, a["name"]))
        return out

    def bohr_alle(self, gruppe, ja):
        """Alle offenen Bohrungen einer Gruppe (bohr_vorschlaege) bestätigen bzw. ablehnen. Ergebnis: Anzahl."""
        from . import bohrbild
        if self.fremd() or self.db.nur_lesen:
            return 0
        if ja and gruppe and gruppe[0] == zusatz_offen.SENKUNG:
            self._paar_niet_ablehnen(gruppe)      # Senkung gilt, nicht zusätzlich Einnietmuttern (F6a)
        je_zeile = {}
        for r, i in self.bohr_vorschlaege().get(gruppe, ()):
            je_zeile.setdefault(r, []).append(i)
        werte = {}
        for r, ix in je_zeile.items():
            liste = self._bohrbild(r)
            for i in ix:
                if i < len(liste):
                    liste[i] = dict(liste[i], status=bohrbild.BESTAETIGT if ja else bohrbild.ABGELEHNT)
            werte[r] = liste
        if werte:
            self.bohrungen_alle_pruefen(list(werte), werte=werte)
        return sum(len(ix) for ix in je_zeile.values())

    def _vorschlag_knopf_setzen(self):
        """Gelber Knopf: Anzahl offener Vorschläge (Zusatzarbeiten und Bohrungen aus STEP)."""
        n = self.offen_anzahl()
        self.vorschlag_knopf.setText(zusatz_offen.text(n))
        self.vorschlag_knopf.setVisible(bool(n) and not self.fremd())

    def offen_paare(self):
        """Senkung aus STEP und Einnietmuttern-Vorschlag derselben Position als eine Entscheidung (zusatz_offen.paare,
        Plan Zusatzarbeiten zusammenführen F6a): {Zeile: (Name, [(Gruppe, Index)])}."""
        return zusatz_offen.paare(self.positionen, getattr(self.pos_modell, "vorschlaege", ()), self.bohr_vorschlaege())

    def offen_anzahl(self):
        """Offene Entscheidungen (Vorschläge + Bohrungen aus STEP, Paare einmal): gelber Knopf und einfacher Modus."""
        return zusatz_offen.anzahl(getattr(self.pos_modell, "vorschlaege", ()), self.bohr_vorschlaege(),
                                   self.offen_paare())

    def vorschlaege_je_name(self):
        """Offene Vorschläge nach Zusatzarbeit: {Name: [Zeilen]} in der Reihenfolge des ersten Auftretens; der
        Einnietmuttern-Vorschlag einer Position mit offener Senkung steht bei der Senkung (offen_paare)."""
        out = {}
        paare = self.offen_paare()
        for r, vs in enumerate(getattr(self.pos_modell, "vorschlaege", ())):
            for v in vs:
                if r in paare and paare[r][0] == v["name"]:
                    continue
                out.setdefault(v["name"], []).append(r)
        return out

    def niet_statt_senkung(self, zeilen=None):
        """Positionen mit offener Senkung und Einnietmuttern-Vorschlag: stattdessen Einnietmuttern (Vorschlag
        übernehmen, Senkungen als nur gelasert ablehnen; dieselben Wege wie ✓ und ✗). Ergebnis: Anzahl Positionen."""
        from . import bohrbild
        if self.fremd() or self.db.nur_lesen:
            return 0
        paare = {r: v for r, v in self.offen_paare().items() if zeilen is None or r in zeilen}
        ids = {self.positionen[r]["id"]: v for r, v in paare.items()}
        for pid, (name, ix) in ids.items():
            r = next((i for i, p in enumerate(self.positionen) if p["id"] == pid), None)
            if r is None:
                continue
            self.vorschlaege_uebernehmen([r], namen={name})
            r = next((i for i, p in enumerate(self.positionen) if p["id"] == pid), None)
            liste = self._bohrbild(r) if r is not None else []
            for _g, i in ix:
                if i < len(liste):
                    liste[i] = dict(liste[i], status=bohrbild.ABGELEHNT)
            if liste:
                self.bohrungen_alle_pruefen([r], werte={r: liste})
        return len(ids)

    def _paar_niet_ablehnen(self, gruppe=None):
        """Vor „Senkung bestätigen“ (für alle bzw. alle Vorschläge): den Einnietmuttern-Vorschlag derselben
        Positionen ablehnen, damit nicht beides gerechnet wird (F6a)."""
        paare = self.offen_paare()
        je_name = {}
        for r, (name, ix) in paare.items():
            if gruppe is None or any(g == gruppe for g, _ in ix):
                je_name.setdefault(name, []).append(r)
        for name, zeilen in je_name.items():
            self.vorschlaege_ablehnen(zeilen, namen={name})

    def vorschlag_menue_aktionen(self):
        """Einträge des gelben Knopfs: [(Text, Funktion)]; je Zusatzarbeit „✓ für alle übernehmen“ und „✗ für alle
        ablehnen“ (Patrick 04.11.2026: Zusatzarbeiten bei allen Teilen bestätigen oder ablehnen), None = Trenner."""
        out = []
        for name, zeilen in self.vorschlaege_je_name().items():
            teile = ", ".join(str(self.positionen[r].get("pos") or "") for r in zeilen[:4]) + \
                (" …" if len(zeilen) > 4 else "")
            n = f"{len(zeilen)} {'Teil' if len(zeilen) == 1 else 'Teile'}"
            fuer = "für alle " if len(zeilen) > 1 else ""
            out.append((f"{name} · {n} (Pos. {teile})", None))
            out.append((f"    ✓ {fuer}übernehmen", lambda name=name: self.vorschlaege_uebernehmen(namen={name})))
            out.append((f"    ✗ {fuer}ablehnen", lambda name=name: self.vorschlaege_ablehnen(namen={name})))
        for gruppe, ix in self.bohr_vorschlaege().items():       # Gewinde, Senkungen, Flowdrill aus STEP
            teile = sorted({r for r, _ in ix})
            nummern = ", ".join(str(self.positionen[r].get("pos") or "") for r in teile[:4]) + \
                (" …" if len(teile) > 4 else "")
            fuer = "für alle " if len(ix) > 1 else ""
            out.append((f"{gruppe[0]}{' ' + gruppe[1] if gruppe[1] else ''} (STEP) · {len(teile)} "
                        f"{'Teil' if len(teile) == 1 else 'Teile'} (Pos. {nummern})", None))
            paar = sorted({r for r, (_n, ix_) in self.offen_paare().items() if any(g == gruppe for g, _ in ix_)})
            out.append((f"    ✓ {fuer}bestätigen", lambda g=gruppe: self.bohr_alle(g, True)))
            if paar:            # F6a: Senkung oder Einnietmuttern, eine Entscheidung
                name = self.offen_paare()[paar[0]][0]
                out.append((f"    ⇄ stattdessen {name}" + (f" ({len(paar)} Teile)" if len(paar) > 1 else ""),
                            lambda z=paar: self.niet_statt_senkung(z)))
            out.append((f"    ✗ {fuer}ablehnen", lambda g=gruppe: self.bohr_alle(g, False)))
        if out:
            out.append(None)
        out += [("Alle Vorschläge übernehmen", lambda: self.alle_vorschlaege(True)),
                ("Einzeln prüfen …", lambda: self.offene_pruefen()),
                ("Alle Vorschläge ablehnen", lambda: self.alle_vorschlaege(False))]
        return out

    def offene_pruefen(self, dialog=None):
        """Gelber Knopf „Einzeln prüfen …“: gemeinsames Fenster „Zusatzarbeiten“ (Plan Z3) für alle Positionen mit
        offenen Vorschlägen oder Bohrungen aus STEP, Reiter Offen. dialog(d) bedient das Fenster (Tests)."""
        from . import zusatz_fenster
        zeilen = sorted({r for r, vs in enumerate(getattr(self.pos_modell, "vorschlaege", ())) if vs}
                        | {r for ix in self.bohr_vorschlaege().values() for r, _ in ix})
        if not zeilen:
            self.f.meldung("Keine offenen Vorschläge.")
            return False
        return self.zusatz_fenster(zeilen, zusatz_fenster.OFFEN, dialog=dialog,
                                   titel=f"Mit offenen Punkten ({len(zeilen)} Positionen)" if len(zeilen) > 1 else None)

    def alle_vorschlaege(self, ja):
        """Alle offenen Vorschläge übernehmen bzw. ablehnen: Zusatzarbeiten und Bohrungen aus STEP. Ergebnis: Anzahl."""
        n = 0
        if ja:
            self._paar_niet_ablehnen()        # Senkung gilt, nicht zusätzlich Einnietmuttern (F6a)
        for g in list(self.bohr_vorschlaege()):
            n += self.bohr_alle(g, ja)
        return n + (self.vorschlaege_uebernehmen() if ja else self.vorschlaege_ablehnen())

    def _vorschlag_menue_fuellen(self):
        m = self.vorschlag_menue
        m.clear()
        for e in self.vorschlag_menue_aktionen():
            if e is None:
                m.addSeparator()
            elif e[1] is None:
                # Überschrift je Zusatzarbeit als eigene fette Zeile: addSection zeigt im Stil Fusion (und mit dem
                # Stylesheet) keinen Text, dann standen nur „✓ für alle übernehmen“/„✗ …“ ohne Namen da (Patrick
                # 30.11.2026: „nicht was es ist“)
                if m.actions() and not m.actions()[-1].isSeparator():
                    m.addSeparator()
                titel = QLabel(e[0])
                titel.setStyleSheet("font-weight: 600; padding: 6px 12px 2px 12px;")
                w = QWidgetAction(m)
                w.setDefaultWidget(titel)
                w.setText(e[0])
                m.addAction(w)
            else:
                m.addAction(e[0], e[1])

    def vorschlaege_ablehnen(self, zeilen=None, namen=None):
        """Offene Vorschläge der Positionen (alle oder zeilen) ablehnen, namen = nur diese Zusatzarbeiten (gemerkt je
        Position, in „Arbeitsgänge vorschlagen …“ zurücknehmbar). Ergebnis: Anzahl."""
        from . import arbeitsgaenge
        if self.fremd() or self.db.nur_lesen:
            return 0
        n, namen_n = 0, []
        for r in self._vorschlag_zeilen(zeilen):
            p = dict(self.positionen[r])
            for v in self.pos_modell.vorschlaege[r]:
                if namen is not None and v["name"] not in namen:
                    continue
                p["arbeitsgaenge"] = arbeitsgaenge.ablehnen(p, v["name"])
                namen_n.append(v["name"])
                n += 1
            if p.get("arbeitsgaenge") != self.positionen[r].get("arbeitsgaenge"):
                self.db.position_aendern(p["id"], "arbeitsgaenge", p["arbeitsgaenge"])
        gelernt = "".join(self.zusatz_lernen(x, False) for x in dict.fromkeys(namen_n))      # je Angebot einmal
        self.f.meldung((f"{n} Vorschlag abgelehnt" if n == 1 else f"{n} Vorschläge abgelehnt")
                       + " (zurücknehmen: „Arbeitsgänge vorschlagen …“)." + gelernt)
        self.neu_laden()
        return n

    def zusatz_schnell(self, name, zeilen=None):
        """Zusatzarbeit name (Stammdaten oder nur in diesem Angebot) an die markierten Positionen hängen, mit
        Preisstand; Positionen, die sie schon haben, bleiben. Ergebnis: Anzahl geänderter Positionen."""
        zeilen = [r for r in (self._zusatz_zeilen()[0] if zeilen is None else zeilen)
                  if r < len(self.positionen) and not ist_baugruppe(self.positionen[r])]
        if not zeilen or self.fremd() or self.db.nur_lesen:
            return 0
        e0 = zusatz_dialog.neuer_eintrag(name, self.tabellen, self.positionen)
        if e0 is None:
            self.f.meldung(f"„{name}“ ist keine Zusatzarbeit.", fehler=True)
            return 0
        n, vorschlag = 0, False
        for r in zeilen:
            p = self.positionen[r]
            liste = rechnen.zusatz_liste(p)
            if name in {e["name"] for e in liste}:
                continue
            v = next((x for x in self.pos_modell.vorschlaege[r] if x["name"] == name), None)
            vorschlag = vorschlag or v is not None
            e = dict(e0, text=v.get("text"), quelle=v["herkunft"]) if v else dict(e0)
            self.db.position_aendern(p["id"], "zusatz", json.dumps(liste + [e], ensure_ascii=False))
            n += 1
        self.f.meldung((f"{name} bei {n} Position(en) hinzugefügt." if n else f"{name} ist schon überall eingetragen.")
                       + (self.zusatz_lernen(name, True) if vorschlag else ""))
        if n:                       # aus Nacharbeit lernen (Paket D, E5)
            from . import nacharbeit
            nacharbeit.anbieten(self, "zusatz", name)
        self.neu_laden()
        return n

    def _zusatz_schnellmenue_fuellen(self):
        """Rechtsklick → Zusatzarbeit hinzufügen: Vorschläge der markierten Positionen, die 8 häufigsten, die nur in
        diesem Angebot angelegten, „Weitere …“ und „Neue Zusatzarbeit …“."""
        m = self.zusatz_schnellmenue
        m.clear()
        zeilen, satz = self._zusatz_zeilen()
        vs = {}
        for r in zeilen:
            for v in self.pos_modell.vorschlaege[r] if r < len(self.pos_modell.vorschlaege) else ():
                vs.setdefault(v["name"], v)
        if vs:
            m.addAction(f"Vorschläge übernehmen ({', '.join(vs)})", lambda: self.vorschlaege_uebernehmen(zeilen))
            m.addSeparator()
        for name in zusatz_dialog.haeufigste(self.tabellen, self.db.zusatz_haeufigkeit(), 8):
            m.addAction(name, lambda name=name: self.zusatz_schnell(name, zeilen))
        eigene = zusatz_dialog.angebot_eigene(self.positionen, self.tabellen)
        if eigene:
            m.addSeparator()
            for name in eigene:
                m.addAction(f"{name} (nur dieses Angebot)", lambda name=name: self.zusatz_schnell(name, zeilen))
        m.addSeparator()
        m.addAction("Weitere …", lambda: self.zusatzarbeiten(zeilen, satz=satz))
        m.addAction("Neue Zusatzarbeit …", lambda: self.zusatz_neu_anlegen(zeilen))

    def zusatz_gesperrt(self):
        """True, wenn die Zusatzarbeiten der Einstellungen an diesem Platz gerade nur der Admin ändert."""
        bereich = getattr(self.f, "bereich", None)
        return bool(self.db.nur_lesen or bereich is not None and bereich.bereich_gesperrt("zusatzarbeiten"))

    def _zusatz_neu_eintrag(self, p, dialog=None):
        """Kurzformular öffnen; Ergebnis: Eintrag für positionen.zusatz (mit Preisstand; 'stammdaten' = Zeile, wenn
        sie in die Einstellungen übernommen wurde) oder None."""
        from .zusatz_neu_dialog import ZusatzNeuDialog
        d = ZusatzNeuDialog(self, self.db, p, self.k, self.tabellen, self.positionen, self.zusatz_gesperrt())
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.ergebnis:
            return None
        name, zeile, stammdaten = d.ergebnis
        if stammdaten:
            self.db.zusatz_speichern(None, zeile)
            self.tabellen = self.db.tabellen()
        e = dict(name=name, menge=None, preis=None, text=None, quelle=None if stammdaten else zusatz_dialog.EIGEN,
                 stand=rechnen.zusatz_stand(zeile, rechnen.stundensaetze(self.tabellen)))
        if stammdaten:
            e["stammdaten"] = zeile
        else:               # für „Aus Angeboten übernehmen“ in den Einstellungen: alle Felder des Kurzformulars
            e["stand"]["vorlage"] = {n: zeile.get(n) for n in ("kategorie", "erkennung", "art", "preis", "satz",
                                                                "zeit_einheit", "fremd", "mindest", "angebotstext")}
        return e

    def zusatz_neu_anlegen(self, zeilen=None, dialog=None):
        """Kurzformular „Neue Zusatzarbeit“ (zusatz_neu_dialog.py, Plan 3c): gilt erst nur in diesem Angebot (Eintrag
        mit Preisstand an den markierten Positionen), ein Admin kann sie gleich in die Einstellungen übernehmen.
        dialog(d) bedient das Fenster statt exec (Tests). Ergebnis: Name oder None."""
        if self.fremd() or self.db.nur_lesen:
            return None
        zeilen = [r for r in (self._markierte_zeilen() if zeilen is None else zeilen) if r < len(self.positionen)]
        e = self._zusatz_neu_eintrag(self.positionen[zeilen[0]] if zeilen else {}, dialog)
        if e is None:
            return None
        stammdaten = bool(e.pop("stammdaten", None))
        name = e["name"]
        for r in zeilen:
            q = self.positionen[r]
            liste = rechnen.zusatz_liste(q)
            if name not in {x["name"] for x in liste} and not ist_baugruppe(q):
                self.db.position_aendern(q["id"], "zusatz", json.dumps(liste + [e], ensure_ascii=False))
        self.f.meldung(f"Zusatzarbeit „{name}“ angelegt" + (" und in die Einstellungen übernommen" if stammdaten else
                       " (nur in diesem Angebot)") + (f", bei {len(zeilen)} Position(en) eingetragen." if zeilen else "."))
        self.neu_laden()
        return name

    def _doppelklick(self, i, auf_bild=None):
        """Doppelklick in der Positionsliste: Spalten mit eigenem Dialog; Status führt zur Lösung (STATUS_ZIELE);
        Schneidweg, Einstiche und STEP-Werte öffnen den Schneidweg-Rechner, bei einem Teil mit 3D-Daten das kleine
        STEP-Bild der Artikelnummer ebenfalls (auf_bild, ohne Angabe aus der Mausposition), die Nummer daneben die
        3D-Ansicht; das Bild einer selbst angelegten Position öffnet ihren Editor (Rechner bzw. Blech-Editor); sonst
        wird die Zelle bearbeitet."""
        if not i.isValid() or i.row() >= len(self.positionen):
            return
        art, name, r = self.pos_modell.spalten[i.column()][0], self.pos_modell.name(i.column()), i.row()
        p = self.positionen[r]
        if art == "status":
            self.status_beheben(r)
            return
        if name == "bezeichnung" and self.pos_modell.flags(i) & Qt.ItemIsEditable:
            self.pos_ansicht.edit(i)            # Bezeichnung: immer direkt bearbeiten (Patrick 19.11.2026)
            return
        if ist_baugruppe(p) and art != "zukauf":
            self.baugruppe_bearbeiten([r])
            return
        if name == "satz" and p.get("satz") and not self.fremd():     # Satz (31.10.2026): Anzahl Sätze …
            from . import satz_menge
            if satz_menge.gehoert_zum_satz(p, self.positionen):
                self.satz_bearbeiten(r)
                return
        ziel = {"zusatz": self.zusatzarbeiten, "arbeitsgaenge": self.zusatzarbeiten, "zukauf": self.zukaufteile, "naht": self.schweissnaht,
                "bohrbild": self.bohrungen_pruefen, "anbau": self.anbauteile_pruefen}.get(art)
        if ziel:
            ziel([r])
        elif art == "ek_blech" and self.pos_modell.flags(i) & Qt.ItemIsEditable:
            self.pos_ansicht.edit(i)            # EK Blech: Angebotspreis eintragen (Patrick 03.11.2026)
        elif ist_zukaufteil(p) and blech.lesen(p.get("technik")) and art != "zukauf" and not (
                name == "artikel" and not self._auf_bild(i, auf_bild)
                and (p.get("id") in self.pos_modell.mit_netz or self.eingaben_netz(p))):
            self.blech_bearbeiten(r)            # Blech (auch aus STEP): Editor; Nummer mit 3D-Modell: 3D-Ansicht
        elif ist_zukaufteil(p) and drehfraes_preis.lesen(p.get("technik")) and art != "zukauf" and not (
                name == "artikel" and p.get("id") in self.pos_modell.mit_netz and not self._auf_bild(i, auf_bild)):
            self.drehfraes_bearbeiten(r)        # Dreh-/Frästeil: Richtpreis-Dialog
        elif (name in RECHNER_SPALTEN or art == "abweichung") and not kein_laserteil(p) \
                and p.get("profil_id") in self.k.profile:
            self.schneidweg_berechnen(r)
        elif name == "artikel" and (p.get("id") in self.pos_modell.mit_netz or self.pos_modell.vorschau(r)):
            auf_bild = self._auf_bild(i, auf_bild)
            rechner = not kein_laserteil(p) and p.get("profil_id") in self.k.profile
            if p.get("id") not in self.pos_modell.mit_netz and not auf_bild and not self.eingaben_netz(p):
                if self.pos_modell.flags(i) & Qt.ItemIsEditable:     # selbst angelegt ohne 3D: Nummer bearbeiten
                    self.pos_ansicht.edit(i)
            elif auf_bild and rechner:
                self.schneidweg_berechnen(r)
            else:
                self.ansicht_3d(r)
        elif self.pos_modell.flags(i) & Qt.ItemIsEditable:
            self.pos_ansicht.edit(i)

    def _vorlagen_db(self):
        """Datenbank für Baugruppen-Vorlagen im Editor; im Lesemodus keine (Speichern schreibt)."""
        return None if self.db.nur_lesen else self.db

    # Rechtsklick (B5): Eintrag -> Arten, für die er erscheint (rohr, blech, zukauf, baugruppe); fehlt = immer
    MENUE_ARTEN = {"Schneidweg berechnen …": {"rohr"}, "Blech-Editor …": {"blech"},
                   "Richtpreis Dreh-/Frästeil …": {"drehfraes"},
                   "Art ändern (Blech / Rohr / Dreh-/Frästeil) …": {"rohr", "blech", "drehfraes", "zukauf"},
                   "3D aus STEP nachladen …": {"rohr", "blech"},
                   "Baugruppe bearbeiten …": {"baugruppe"}, "Schweißnaht …": {"rohr"}, "Material …": {"rohr"}, "Material suchen und zuweisen …": {"rohr"},
                   "Bohrungen prüfen …": {"rohr"}, "Anbauteile prüfen …": {"rohr"},
                   "STEP-Merkmale prüfen …": {"rohr"}, "Wandstärke ändern …": {"rohr"},
                   "Im STEP-Viewer öffnen …": {"rohr", "blech", "drehfraes", "zukauf", "baugruppe"},
                   "Ähnliche Teile und Revisionen …": {"rohr"}}

    def _markierte_zeilen(self):
        return sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()
                       if i.row() < len(self.positionen)})

    def position_art(self, p):
        """Art einer Position für Rechtsklick und Editoren: rohr, blech, zukauf oder baugruppe."""
        if ist_baugruppe(p):
            return "baugruppe"
        if ist_zukaufteil(p):
            if drehfraes_preis.lesen(p.get("technik")):
                return "drehfraes"
            return "blech" if blech.lesen(p.get("technik")) else "zukauf"
        return "rohr"

    def editor_art(self, p):
        """Welcher Editor eine Position bearbeitet (Blättern, B3): rohr (mit Profil), blech, baugruppe oder None."""
        art = self.position_art(p)
        if art == "rohr":
            return "rohr" if p.get("profil_id") in self.k.profile else None
        if art == "blech":
            return "blech" if zukauf.json_liste(p.get("zukauf")) else None
        return "baugruppe" if art == "baugruppe" else None

    def zusatz_3d_anwenden(self, pid, eintraege):
        """CAD-009: im 3D angelegte Zusatzarbeiten (Teile-Editor dialog.zusatz_neu, Baugruppe/Satz je Teil) in die
        Spalte Zusatzarbeiten der Position pid schreiben (frisch aus der Datenbank, damit nichts anderes verloren
        geht). Ergebnis: Text für die Meldung ("" = nichts)."""
        if not eintraege or pid is None:
            return ""
        from . import zusatz_3d
        q = next((x for x in self.db.positionen(self.id) if x["id"] == pid), None)
        if q is None:
            return ""
        js, fehlt = zusatz_3d.anwenden(q.get("zusatz"), eintraege, self.tabellen.get("zusatzarbeiten") or [],
                                       rechnen.stundensaetze(self.tabellen))
        self.db.position_aendern(pid, "zusatz", js)
        gew = zusatz_3d.gewinde_anwenden(q, eintraege, self.tabellen.get("gewinde") or (),
                                         self.tabellen.get("einstellungen"))
        if gew is not None:         # Gewinde aus dem 3D: Gewinde geprüft + Gewindeliste (16.12.2026)
            self.db.position_aendern(pid, "gewinde", gew[0])
            self.db.position_aendern(pid, "gewinde_liste", gew[1])
        n_gew = sum(1 for e in eintraege if e.get("gewinde"))
        n = len(eintraege) - len(fehlt) - n_gew
        return ((f" {n} Zusatzarbeit{'en' if n != 1 else ''} aus dem 3D übernommen." if n else "") +
                (f" {n_gew} Gewinde aus dem 3D übernommen." if n_gew else "") +
                (f" Nicht in den Stammdaten: {', '.join(map(str, fehlt))}." if fehlt else ""))

    def _blaettern_einbauen(self, d, zeile, zustand=None):
        """Knöpfe ◀ Vorige / Nächste ▶ (Alt+← / Alt+→) im Editor der Position in zeile (B3). Beim Wechsel werden
        Änderungen übernommen (F3a); ohne Änderung (zustand() wie beim Öffnen) schließt der Editor ohne Speichern.
        Der Titel zeigt Pos. und „n von m“ der Positionen dieser Art."""
        p = self.positionen[zeile] if 0 <= zeile < len(self.positionen) else None
        art = self.editor_art(p) if p else None
        reihe = [r for r, q in enumerate(self.positionen) if art and self.editor_art(q) == art]
        if zeile not in reihe or len(reihe) < 2:
            return None
        i = reihe.index(zeile)
        start = zustand() if zustand else None
        d.blaettern_knoepfe = {}

        def gehen(schritt):
            if not 0 <= i + schritt < len(reihe):
                return
            self._blaettern_ziel = reihe[i + schritt]
            if zustand is not None and zustand() == start and not getattr(d, "zusatz_neu", None) and \
                    not getattr(d, "zusatz_entwuerfe", None):
                d.reject()                  # nichts geändert: nicht speichern (keine Rückfrage zu STEP-Werten)
            else:
                getattr(d, "_ok", d.accept)()           # wie OK: prüfen und Ergebnis setzen (Baugruppe, Schneidweg)
                if d.result() != QDialog.Accepted:      # Eingaben unvollständig: Editor bleibt offen
                    self._blaettern_ziel = None
        boxen = d.findChildren(QDialogButtonBox)
        for text, schritt, taste in (("◀ Vorige", -1, "Alt+Left"), ("Nächste ▶", 1, "Alt+Right")):
            b = QPushButton(text)
            b.setToolTip(f"{'Vorige' if schritt < 0 else 'Nächste'} Position dieser Art öffnen ({taste.replace('Left', '←').replace('Right', '→')}); "
                         "Änderungen werden übernommen")
            b.setEnabled(0 <= i + schritt < len(reihe))
            b.clicked.connect(lambda _=False, s=schritt: gehen(s))
            QShortcut(QKeySequence(taste), d, activated=lambda s=schritt: gehen(s))
            if boxen:
                boxen[0].addButton(b, QDialogButtonBox.ResetRole)
            d.blaettern_knoepfe[schritt] = b
        d.setWindowTitle(f"{d.windowTitle()} – Pos. {p.get('pos') or ''} ({i + 1} von {len(reihe)})")
        return reihe

    def material_plattform(self):
        """Seite Material zeigen, gefiltert auf die Profilart der markierten Position und mit deren Material markiert;
        dort „Den markierten Positionen des offenen Angebots zuweisen“ (Materialplattform 23.11.2026)."""
        zeilen = self._markierte_zeilen()
        p = self.positionen[zeilen[0]] if zeilen else None
        if hasattr(self.f, "material_zeigen"):
            return self.f.material_zeigen(p, self)
        return None

    def material_bereich(self, name):
        """Seite Material mit diesem Bereich der Materialdatenbank zeigen (Menü „Material …“)."""
        if not hasattr(self.f, "material_zeigen"):
            return None
        m = self.f.material_zeigen(None, self)
        from . import material_bereiche
        material_bereiche.bereich_zeigen(m, name)
        return m

    def material_lieferanten(self, bedarf=None, frage=True):
        """Lieferantenvergleich für das Material der markierten Position (Bedarf in m wird gefragt)."""
        zeilen = self._markierte_zeilen()
        p = self.positionen[zeilen[0]] if zeilen else None
        if not p or not p.get("profil_id") or not p.get("werkstoff_id") or not hasattr(self.f, "material"):
            self.f.meldung("Bitte zuerst eine Rohr-Position mit Profil und Werkstoff markieren.")
            return None
        from . import material_bereiche
        return material_bereiche.lieferantenvergleich(self.f.material, p["profil_id"], p["werkstoff_id"], bedarf,
                                                      frage=frage)

    def _pos_menue_anpassen(self):
        """Rechtsklick-Menü passend zu den markierten Positionen (B5)."""
        zeilen = self._markierte_zeilen()
        arten = {self.position_art(self.positionen[r]) for r in zeilen}
        mit_bg = any(ist_baugruppe(self.positionen[r]) or baugruppe.zuordnung(self.positionen[r])[0] for r in zeilen)
        mit_satz = any(self.positionen[r].get("satz") for r in zeilen)
        mit_satz_zusatz = any(satz_menge.von(self.positionen[r], self.positionen) for r in zeilen)
        mit_virtuell = any(virtuell.technik_lesen(self.positionen[r]) for r in zeilen)
        for text, a in self.pos_aktionen.items():
            noetig = self.MENUE_ARTEN.get(text)
            sichtbar = not zeilen or noetig is None or bool(arten & noetig)
            if text == "Satz in 3D …":
                sichtbar = mit_satz
            elif text == "Satz bearbeiten (Anzahl Sätze) …":     # auch Blech-EK je Satz/Baugruppe (Patrick 07.11.2026)
                sichtbar = mit_satz or mit_bg
            elif text == "Satz per Text ändern …":         # nur Sätze aus „Bauteil aus Text“
                satz = self._satz_der_zeile() if zeilen else None
                sichtbar = bool(satz) and not self.fremd() and not self.db.nur_lesen and bool(
                    (self.db.satz_daten(self.id).get(satz) or {}).get("generator"))
            elif text == "Konstruktion bearbeiten …":     # Sätze aus Generator, Assistent, Bauteil aus Text
                satz = self._satz_der_zeile() if zeilen else None
                sd = (self.db.satz_daten(self.id).get(satz) or {}) if satz else {}
                sichtbar = bool(satz) and not self.fremd() and not self.db.nur_lesen and bool(
                    sd.get("konstruktion") or sd.get("generator") or sd.get("stoesse"))
            elif text == "Zusatzarbeit für ganzen Satz …":
                sichtbar = mit_satz_zusatz and not self.fremd() and not self.db.nur_lesen
            elif text == "Baugruppe in anderes Angebot kopieren …":
                sichtbar = mit_bg
            elif text == "3D aus STEP nachladen …":          # nur mit Funktion Schnellimport (24.11.2026)
                sichtbar = sichtbar and funktionen.an(funktionen.SCHNELLIMPORT, self.db)
            elif text == "Alle Schweißbaugruppen nachrechnen":      # Teil 2, A7
                sichtbar = bool(baugruppe.baugruppen(self.positionen)) and not self.fremd() \
                    and not self.db.nur_lesen
            elif text in ("Als Satz zusammenfassen …", "Satz auflösen (Einzelteile)", "Satz → Schweißbaugruppe …",
                          "Schweißbaugruppe → Satz"):
                sichtbar = bool(zeilen) and not self.fremd() and not self.db.nur_lesen and (
                    mit_bg if text == "Schweißbaugruppe → Satz" else
                    not mit_bg if text == "Als Satz zusammenfassen …" else
                    satz_menge.gehoert_zum_satz(self.positionen[zeilen[0]], self.positionen))
            elif text in ("Virtuelles Bauteil als STEP …", "Stege abtrennen an/aus"):
                sichtbar = mit_virtuell
            elif text == "Für markierte setzen …":
                sichtbar = len(zeilen) > 1 and "rohr" in arten
            elif text == "Teilefamilie (mehrere Längen/Varianten) …":      # CAD-010
                from . import teilefamilie
                sichtbar = len(zeilen) == 1 and teilefamilie.teil_art(self.positionen[zeilen[0]]) is not None \
                    and not self.fremd() and not self.db.nur_lesen
            elif text == "Rohr teilen …":         # P6.2: eine Rohrposition ohne STEP-3D
                sichtbar = len(zeilen) == 1 and not self.fremd() and not self.db.nur_lesen and \
                    self._teilbar(self.positionen[zeilen[0]]) is None
            elif text in ("Position duplizieren", "Positionen aus anderem Angebot übernehmen …"):
                sichtbar = text != "Position duplizieren" or bool(zeilen)
            elif text == "Muster an/aus" and not funktionen.an("funktion_muster"):
                sichtbar = any(ist_muster(self.positionen[r]) for r in zeilen)     # vorhandene Muster zurücknehmen
            elif text == "Schweißnaht …" and not funktionen.an("funktion_schweissen"):
                sichtbar = False
            elif text == "Zusatzarbeit hinzufügen":
                sichtbar = bool(zeilen) and arten != {"baugruppe"}
            elif text in ("Alternative erstellen …", "Alternativen anzeigen und vergleichen …",
                          "Ausführungen durchspielen (was wäre wenn) …"):     # C-2026-007
                p1 = self.positionen[zeilen[0]] if len(zeilen) == 1 else None
                sichtbar = p1 is not None and funktionen.an("funktion_alternativen", self.db) and (
                    alternativen.erlaubt(p1) is None and not self.fremd() and not self.db.nur_lesen
                    if text == "Alternative erstellen …" else alternativen.erlaubt(p1) is None
                    if text.startswith("Ausführungen") else bool(self.alt_kennungen.get(p1.get("id"))))
            a.setVisible(sichtbar)
        for menue in self.pos_untermenues.values():        # Untermenü ohne passenden Eintrag: ganz weg (26.11.2026)
            menue.menuAction().setVisible(any(a.isVisible() for a in menue.actions() if not a.isSeparator()))
        return [t for t, a in self.pos_aktionen.items() if a.isVisible()]

    def _alternativen_laden(self):
        """Kennungen der Alternativen je Hauptposition für die Spalte Pos. („10 +A,B“) und das Menü (C-2026-007).
        Die Positionsliste (self.positionen) bleibt die Hauptliste ohne Alternativen: ihr Index passt zum
        Schnittplan."""
        self.alt_kennungen = {}
        haupt = {p.get("alt_gruppe"): p["id"] for p in self.positionen if p.get("alt_gruppe")}
        if not haupt:
            return
        for p in self.db.positionen(self.id, mit_alternativen=True):
            if alternativen.ist_alternative(p) and p.get("alt_gruppe") in haupt and \
                    alternativen.status(p) != alternativen.ERSETZT:
                self.alt_kennungen.setdefault(haupt[p["alt_gruppe"]], []).append(
                    (p["alt_kennung"], alternativen.status(p)))

    def alternativen(self, zeile=None, erstellen=False, dialog=None):
        """Fenster „Alternativen“ der markierten Position (C-2026-007): Übersicht, Vergleich und Aktionen; erstellen =
        gleich „Alternative erstellen“. dialog(d) bedient die Fenster statt exec (Tests). Ergebnis: das Fenster oder
        None."""
        from . import alternativen_dialog
        zeilen = [zeile] if zeile is not None else self._markierte_zeilen()
        if len(zeilen) != 1:
            self.f.meldung("Alternativen: bitte genau eine Position markieren.", fehler=True)
            return None
        p = self.positionen[zeilen[0]]
        grund = alternativen.erlaubt(p)
        if erstellen and grund:
            self.f.meldung("Alternative erstellen: " + grund, fehler=True)
            return None
        return alternativen_dialog.fenster_oeffnen(self, p["id"], dialog=dialog, erstellen=erstellen)

    def was_waere_wenn(self, zeile=None, dialog=None):
        """Ausführungen der markierten Position durchspielen (C-2026-007 P6): nur im Speicher rechnen, markierte als
        Alternativen übernehmen. dialog(d) bedient das Fenster statt exec (Tests)."""
        from . import alternativen_dialog
        zeilen = [zeile] if zeile is not None else self._markierte_zeilen()
        if len(zeilen) != 1:
            self.f.meldung("Ausführungen durchspielen: bitte genau eine Position markieren.", fehler=True)
            return None
        p = self.positionen[zeilen[0]]
        grund = alternativen.erlaubt(p)
        if grund:
            self.f.meldung("Ausführungen durchspielen: " + grund, fehler=True)
            return None
        return alternativen_dialog.was_waere_wenn(self, p["id"], dialog=dialog)

    def wand_aendern(self, zeilen=None, wand=None, alle=False, ids=None, dialog=None):
        """Wandstärke der markierten Rohrlaserteile ändern (Patrick 31.10.2026, Plan 5a, wand_dialog.py): gleiche Form
        und gleiches Außenmaß, Profil aus den Stammdaten oder neu angelegt; alle = alle Positionen der Abmessung
        (Profil-ID) im Angebot. ids = Positionen aus dem Material-Fenster (eine Abmessung, dann alle). Ohne wand fragt
        das Fenster; dialog(d) bedient es statt exec (Tests). Ein Schritt für Rückgängig. Ergebnis: Anzahl geänderter
        Positionen oder None (abgebrochen, nicht möglich)."""
        from . import wand_dialog
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return None
        if ids is not None:
            zeilen, alle = [r for r, p in enumerate(self.positionen) if p.get("id") in set(ids)], True
        zeilen = [r for r in (zeilen if zeilen is not None else self._markierte_zeilen())
                  if self.position_art(self.positionen[r]) == "rohr"]
        pids = {self.positionen[r].get("profil_id") for r in zeilen}
        if not zeilen or len(pids) != 1:
            self.f.meldung("Wandstärke ändern: bitte Rohrlaserteile einer Abmessung markieren." if zeilen else
                           "Wandstärke ändern: bitte zuerst Rohrlaserteile markieren.", fehler=True)
            return None
        pid = pids.pop()
        profil = dict(self.k.profile.get(pid) or {}, profil_id=pid) if pid in self.k.profile else None
        grund = wand_dialog.aenderbar(pid, profil)
        if grund:
            self.f.meldung("Wandstärke ändern: " + grund, fehler=True)
            return None
        gruppe = [r for r, p in enumerate(self.positionen) if p.get("profil_id") == pid
                  and self.position_art(p) == "rohr"]
        if wand is None:
            d = wand_dialog.WandDialog(self, profil, self.k.profile, 0 if ids is not None else len(zeilen), len(gruppe))
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
                return None
            wand, alle = d.wand, d.alle
        neu, zeile = wand_dialog.ziel_profil(profil, float(wand), self.k.profile)
        if zeile is not None:
            self.db.profile_anlegen([zeile])
            z = next((x for x in self.db.zeilen("profile") if x.get("profil_id") == neu), zeile)
            for k in {id(x): x for x in (self.k, getattr(self, "k_aktuell", None)) if x is not None}.values():
                k.profile[neu] = z
        hinweise = []
        for r in (gruppe if alle else zeilen):
            p = self.positionen[r]
            self.db.position_aendern(p["id"], "profil_id", neu)
            h = self.profil_gewechselt(dict(p, profil_id=neu))       # STEP-Teil: Enden und Konturen neu rechnen
            if h:
                hinweise.append(h)
        n = len(gruppe if alle else zeilen)
        self.neu_laden()
        self.rueckgaengig_anbieten(f"Wandstärke {wand_dialog._z(wand)} mm: {n} Position(en) von {pid} auf {neu} "
                                   "geändert." + (" Abmessung neu in den Stammdaten angelegt, Materialpreis fehlt noch."
                                                  if zeile is not None else "")
                                   + (" Bitte neu optimieren." if self.ergebnis else ""))
        return n

    def fuer_markierte_setzen(self, zeilen=None, werkstoff=None, oberflaeche=None, dialog=None):
        """Werkstoff und/oder Oberfläche für alle markierten Rohrlaserteile auf einmal setzen (B5), ein Schritt für
        Rückgängig. Ohne Werte fragt ein kleiner Dialog; dialog(d) bedient ihn statt exec (Tests). Ergebnis: Anzahl
        geänderter Positionen oder None (abgebrochen)."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return None
        zeilen = [r for r in (zeilen if zeilen is not None else self._markierte_zeilen())
                  if self.position_art(self.positionen[r]) == "rohr"]
        if not zeilen:
            self.f.meldung("Bitte zuerst Rohrlaserteile markieren.", fehler=True)
            return None
        if werkstoff is None and oberflaeche is None:
            from .fenster import liste_fuellen
            d = QDialog(self)
            d.setWindowTitle(f"Für {len(zeilen)} markierte Positionen setzen")
            form = QFormLayout(d)
            ws, ob = QComboBox(), QComboBox()
            liste_fuellen(ws, self.k, "werkstoff", "(nicht ändern)")
            liste_fuellen(ob, self.k, "oberflaeche", "(nicht ändern)")
            ob.insertItem(1, "(ohne Oberfläche)")
            form.addRow("Werkstoff-ID", ws)
            form.addRow("Oberfläche", ob)
            knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            knoepfe.accepted.connect(d.accept)
            knoepfe.rejected.connect(d.reject)
            form.addRow(knoepfe)
            d.ws, d.ob = ws, ob
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
                return None
            werkstoff = ws.currentText() if ws.currentIndex() > 0 else None
            oberflaeche = ("" if ob.currentIndex() == 1 else ob.currentText()) if ob.currentIndex() > 0 else None
        n = 0
        for r in zeilen:
            p = self.positionen[r]
            neu = False
            if werkstoff is not None and p.get("werkstoff_id") != werkstoff:
                self.db.position_aendern(p["id"], "werkstoff_id", werkstoff)
                neu = True
            if oberflaeche is not None and (p.get("oberflaeche") or "") != oberflaeche:
                self.db.position_aendern(p["id"], "oberflaeche", oberflaeche or None)
                neu = True
            n += neu
        if n and werkstoff:         # aus Nacharbeit lernen (Paket D, E5)
            from . import nacharbeit
            if nacharbeit.anbieten(self, "werkstoff", werkstoff):
                self.neu_laden()
                return n
        if n:
            self.neu_laden()
            self.rueckgaengig_anbieten(f"{n} Position(en) geändert"
                                       + (f": Werkstoff {werkstoff}" if werkstoff is not None else "")
                                       + (f", Oberfläche {oberflaeche or 'ohne'}" if oberflaeche is not None else "")
                                       + ".")
        else:
            self.f.meldung("Nichts geändert: die markierten Positionen haben diese Werte schon.")
        return n

    def _menue_zeile(self, punkt):
        """Rechtsklick auf eine nicht markierte Zeile: diese Zeile markieren, damit das Menü für sie gilt."""
        i = self.pos_ansicht.indexAt(punkt)
        if i.isValid() and i.row() not in {x.row() for x in self.pos_ansicht.selectedIndexes()}:
            self.pos_ansicht.setCurrentIndex(i)

    def baugruppe_kopieren(self, zeilen=None, ziel=None):
        """Schweißbaugruppe der Zeile (oder des Einzelteils) mit allen Einzelteilen in ein anderes Angebot kopieren
        (P7): neue Kennung, Zuordnung der Teile mitgenommen, Pos.-Nummern hinter den vorhandenen, 3D-Modelle mit.
        ziel = Angebots-ID (sonst Auswahl). Ergebnis: Anzahl kopierter Positionen (0 = nichts kopiert)."""
        if self.db.nur_lesen:
            self.f.meldung("Im Lesemodus kann nichts kopiert werden.", fehler=True)
            return 0
        zeilen = zeilen if zeilen is not None else sorted({i.row() for i in self.pos_ansicht.selectedIndexes()})
        if not zeilen or zeilen[0] >= len(self.positionen):
            self.f.meldung("Bitte eine Schweißbaugruppe oder eines ihrer Teile markieren.", fehler=True)
            return 0
        p = self.positionen[zeilen[0]]
        bg_id = (baugruppe.lesen(p.get("baugruppe")) or {}).get("id") if ist_baugruppe(p) else baugruppe.zuordnung(p)[0]
        if not bg_id or bg_id not in baugruppe.baugruppen(self.positionen):
            self.f.meldung("Bitte eine Schweißbaugruppe oder eines ihrer Teile markieren.", fehler=True)
            return 0
        if ziel is None:
            andere = [a for a in self.db.angebote() if a["id"] != self.id and not a.get("fremd")]
            if not andere:
                self.f.meldung("Es gibt kein anderes eigenes Angebot.", fehler=True)
                return 0
            texte = [f"{a.get('nummer') or a['id']}  {a.get('kunde') or ''}".strip() for a in andere]
            wahl, ok = QInputDialog.getItem(self, "Baugruppe kopieren", "In welches Angebot?", texte, 0, False)
            if not ok:
                return 0
            ziel = andere[texte.index(wahl)]["id"]
        vorhanden = [q.get("pos") for q in self.db.positionen(ziel) if isinstance(q.get("pos"), (int, float))]
        neu = baugruppe.kopie(self.positionen, bg_id, int(max(vorhanden, default=0)) + 10)
        netze = self.db.netze(self.id)
        for alt, werte in neu:
            i = self.db.position_neu(ziel, werte)
            if alt.get("id") in netze:
                self.db.netz_speichern(i, netze[alt["id"]])
        nummer = (self.db.angebot(ziel) or {}).get("nummer") or ziel
        self.f.meldung(f"Schweißbaugruppe mit {len(neu) - 1} Einzelteil(en) in Angebot {nummer} kopiert.")
        return len(neu)

    # -------------------------------------------------------------- Position als neue Position kopieren (30.10.2026)
    def position_duplizieren(self, zeilen=None):
        """Markierte Positionen im selben Angebot als neue Positionen kopieren (position_kopie.py): alles, was zur
        Position gehört, eindeutige Artikelnummer; eine Position bzw. Gruppe direkt hinter das Original, wenn dort
        Positionsnummern frei sind, sonst ans Ende. Ergebnis: Anzahl neuer Positionen (0 = nichts kopiert)."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen. Zum Weiterarbeiten das Angebot kopieren.",
                           fehler=True)
            return 0
        zeilen = self._markierte_zeilen() if zeilen is None else list(zeilen)
        einheiten = position_kopie.einheiten(self.positionen, zeilen)
        if not einheiten:
            self.f.meldung("Bitte zuerst die Position markieren, die kopiert werden soll.", fehler=True)
            return 0
        return self._kopien_einfuegen(self.id, self.positionen, einheiten, gleiches=True)

    def positionen_uebernehmen(self, quelle=None, zeilen=None, staffeln=True, dialog=None):
        """Positionen aus einem anderen Angebot (auch eines Kollegen oder festgeschrieben, wird nur gelesen) als neue
        Positionen ans Ende übernehmen. Ohne quelle: Auswahl im Fenster (position_kopie_dialog); dialog(d) bedient es
        statt exec (Tests). Ergebnis: Anzahl neuer Positionen (0 = nichts übernommen)."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return 0
        if quelle is None:
            from .position_kopie_dialog import UebernehmenDialog
            d = UebernehmenDialog(self, self.db, self.id)
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.quelle:
                return 0
            quelle, zeilen, staffeln = d.quelle, d.zeilen, d.staffeln
        if quelle == self.id:
            return self.position_duplizieren(zeilen)
        positionen = self.db.positionen(quelle)
        einheiten = position_kopie.einheiten(positionen, zeilen or [])
        if not einheiten:
            self.f.meldung("Keine Position gewählt.", fehler=True)
            return 0
        return self._kopien_einfuegen(quelle, positionen, einheiten, gleiches=False, staffeln=staffeln)

    def _kopien_einfuegen(self, quelle_id, quelle, einheiten, gleiches, staffeln=True):
        """Kopien der Einheiten (position_kopie.einheiten) aus dem Angebot quelle_id anlegen: Positionen, 3D-Netze,
        Daten „Satz in 3D“, Staffeln; ein Schritt für Rückgängig. Ergebnis: Anzahl neuer Positionen."""
        paare, saetze = position_kopie.kopien(quelle, einheiten, self.positionen, gleiches)
        if not paare:
            return 0
        original = None
        if gleiches and len(einheiten) == 1 and reihenfolge.aufsteigend(self.positionen):
            i0 = einheiten[0][1][0]
            block = next((ix for _, ix in reihenfolge.bloecke(self.positionen) if i0 in ix), [i0])
            nummern = [self.positionen[i].get("pos") for i in block
                       if isinstance(self.positionen[i].get("pos"), (int, float))]
            frei = position_kopie.luecke(self.positionen, max(nummern), len(paare)) if nummern else None
            if frei:
                for (_, w), n in zip(paare, frei):
                    w["pos"] = n
                original = self.positionen[i0]["id"]
        self.verlauf.pause += 1         # Anlegen und Einordnen: ein Schritt für Rückgängig
        try:
            neue = self._kopien_schreiben(quelle_id, paare, saetze, staffeln, original)
        finally:
            self.verlauf.pause -= 1
        zeilen = [k for k, p in enumerate(self.positionen) if p["id"] in set(neue)]
        if zeilen:
            self.zur_position(zeile=zeilen[0])
            auswahl = self.pos_ansicht.selectionModel()
            for r in zeilen:
                auswahl.select(self.pos_modell.index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        if gleiches:
            artikel = [w.get("artikel") for _, w in paare if w.get("artikel")]
            text = (f"{position_kopie.text(paare)} als Kopie angelegt"
                    + (f" (Artikel {', '.join(artikel[:3])}{' …' if len(artikel) > 3 else ''})" if artikel else "")
                    + (", direkt hinter dem Original." if original is not None else ", am Ende."))
        else:
            nummer = (self.db.angebot(quelle_id) or {}).get("nummer") or quelle_id
            text = f"{position_kopie.text(paare)} aus Angebot {nummer} übernommen."
        self.rueckgaengig_anbieten(text)
        return len(paare)

    def _kopien_schreiben(self, quelle_id, paare, saetze, staffeln, original):
        """Teil von _kopien_einfuegen: Positionen, Netze, Satz in 3D und Staffeln schreiben, dann (original = ID)
        hinter das Original einordnen. Ergebnis: neue Positions-IDs."""
        netze = self.db.netze(quelle_id)
        neue = []
        for alt, w in paare:
            pid = self.db.position_neu(self.id, w)
            neue.append(pid)
            if alt.get("id") in netze:
                self.db.netz_speichern(pid, netze[alt["id"]])
        daten = self.db.satz_daten(quelle_id)
        for alt_name, neu_name in saetze.items():
            if daten.get(alt_name):
                self.db.satz_daten_speichern(self.id, neu_name, daten[alt_name])
        if staffeln:
            for stufe, mengen in position_kopie.staffeln_kopieren(self.db.staffeln(quelle_id),
                                                                  self.db.staffel_stufen(quelle_id), paare, saetze):
                sid = self.db.staffel_stufe_neu(self.id, stufe)
                for z in mengen:
                    self.db.staffel_neu(self.id, dict(z, stufe_id=sid))
        self.neu_laden()
        if original is not None:
            ix = {p["id"]: k for k, p in enumerate(self.positionen)}
            folge = position_kopie.folge_dahinter(self.positionen, neue, ix[original])
            self.db.positionen_ordnen(self.id, [(pid, self.positionen[ix[pid]].get("pos")) for pid in folge])
            self.neu_laden()
        return neue

    def teil_wenden(self, zeile=None):
        """Teil wenden (wenden.py, Plan ArTube G8): gewendetes Duplikat der markierten Position anlegen, die
        Stückzahl so aufgeteilt, dass die wenigsten Stangen nötig sind; das Original bleibt ungedreht. Ergebnis: Stück
        im Duplikat (0 = nichts angelegt)."""
        from . import wenden
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return 0
        if zeile is None:
            zeilen = self._markierte_zeilen()
            if len(zeilen) != 1:
                self.f.meldung("Bitte genau eine Position markieren, die gewendet werden soll.", fehler=True)
                return 0
            zeile = zeilen[0]
        p = self.positionen[zeile]
        grund = wenden.erlaubt(p)
        if grund:
            self.f.meldung(f"Teil wenden geht nicht: {grund}.", fehler=True)
            return 0
        try:
            a = wenden.aufteilen(self.kopf, self.positionen, zeile, self.k, self.tabellen, self.einst)
        except ValueError as e:
            self.f.meldung(f"Teil wenden: {e}", fehler=True)
            return 0
        if not a["gewendet"]:
            self.f.meldung(f"Teil wenden spart nichts: weiter {a['stangen_ohne']} Stangen, Position bleibt wie sie "
                           "ist.")
            return 0
        n = int(p["stueck"])
        paare, _ = position_kopie.kopien(self.positionen, [(position_kopie.EINZEL, [zeile])], self.positionen, True)
        paare = [(alt, dict(w, artikel=p.get("artikel"), stueck=a["gewendet"], gewendet="ja")) for alt, w in paare]
        self.verlauf.pause += 1
        try:
            neue = self._kopien_schreiben(self.id, paare, {}, False, p["id"])
            self.db.position_aendern(p["id"], "stueck", n - a["gewendet"])
            self.neu_laden()
        finally:
            self.verlauf.pause -= 1
        self.rueckgaengig_anbieten(f"Teil wenden: {n - a['gewendet']} Stück wie bisher, {a['gewendet']} Stück "
                                   f"gewendet (neue Position) – {a['stangen']} statt {a['stangen_ohne']} Stangen")
        return a["gewendet"] if neue else 0

    def _teilbar(self, p):
        """Grund, warum die Position nicht geteilt werden kann, oder None (P6.2 Rohr teilen)."""
        if ist_baugruppe(p) or kein_laserteil(p) or blech.lesen(p.get("technik")) is not None:
            return "nur Rohrlaserteile lassen sich teilen"
        if p.get("profil_id") not in self.k.profile:
            return "Profil fehlt in den Stammdaten"
        if not float(p.get("laenge") or 0) > 0:
            return "Teilelänge fehlt"
        if p.get("id") in self.db.netz_ids(self.id):
            return ("das Teil kommt aus einer STEP-Datei (Konturen bleiben 100 % wie in der STEP) – bitte im CAD "
                    "teilen und neu einlesen")
        return None

    def rohr_teilen(self, zeile=None, x=None):
        """P6.2 Rohr teilen (Plan 3D/Abwicklung, Patrick 20.11.2026): die markierte Rohrposition an der Stelle x ab
        Ende A in zwei Positionen teilen (rohr_teilen.py): Teil 1 behält Ende A, Teil 2 Ende B, die Trennstelle ist
        je ein gerades Ende, jede Kontur geht zu dem Teil, in dem sie liegt. Beide Teile werden wie jede Position
        gerechnet (schneidweg.rechnen). Ein Schritt für Rückgängig. Ergebnis: True = geteilt."""
        from . import rohr_teilen as rt, skizze as sk
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return False
        if zeile is None:
            zeilen = self._markierte_zeilen()
            if len(zeilen) != 1:
                self.f.meldung("Bitte genau eine Rohrposition markieren, die geteilt werden soll.", fehler=True)
                return False
            zeile = zeilen[0]
        p = self.positionen[zeile]
        grund = self._teilbar(p)
        if grund:
            self.f.meldung(f"Rohr teilen geht nicht: {grund}.", fehler=True)
            return False
        profil, L = self.k.profile[p["profil_id"]], float(p["laenge"])
        if x is None:
            x, ok = QInputDialog.getDouble(self, "Rohr teilen", f"Trennstelle ab Ende A [mm] (Teilelänge "
                                           f"{rechnen.zahl(L, 1)} mm):", round(L / 2, 1), 1.0, L - 1.0, 1)
            if not ok:
                return False
        e = schneidweg.aus_position(schneidweg.lesen(p.get("technik")), p, profil)[0]
        t1, t2 = rt.teilen(e, L, x, sk.Querschnitt(profil))
        if t1 is None:
            self.f.meldung(f"Rohr teilen: {t2}", fehler=True)
            return False
        maschine = rechnen.maschine(self.kopf, self.k)
        grenzen = rechnen.kontur_regel(maschine, rechnen.wand_schneiden(profil))
        werte = []
        for t in (t1, t2):
            erg = schneidweg.rechnen(t["eingaben"], profil, grenzen, gewinde_liste(self.tabellen), maschine,
                                     laenge=t["laenge"])
            if erg["fehler"]:
                self.f.meldung("Rohr teilen: " + " ".join(erg["fehler"]), fehler=True)
                return False
            werte.append(dict(erg["felder"], laenge=t["laenge"], technik=schneidweg.speichern(t["eingaben"])))
        paare, _ = position_kopie.kopien(self.positionen, [(position_kopie.EINZEL, [zeile])], self.positionen, True)
        paare = [(alt, dict(w, **werte[1])) for alt, w in paare]
        self.verlauf.pause += 1         # beide Teile: ein Schritt für Rückgängig
        try:
            neue = self._kopien_schreiben(self.id, paare, {}, False, p["id"])
            for k_, v in werte[0].items():
                self.db.position_aendern(p["id"], k_, v)
            self.neu_laden()
        finally:
            self.verlauf.pause -= 1
        self.rueckgaengig_anbieten(f"Rohr geteilt bei {rechnen.zahl(x, 1)} mm: Pos. {p.get('pos')} jetzt "
                                   f"{rechnen.zahl(t1['laenge'], 1)} mm, neue Position {rechnen.zahl(t2['laenge'], 1)} "
                                   "mm (Trennstelle je gerade).")
        return bool(neue)

    def _baugruppen_kosten(self):
        """Kostenbalken je Schweißbaugruppe für die Übersicht (D2): Titel, Kostenteile und größte Posten je Baugruppe."""
        out, saetze = [], None
        for p in self.positionen:
            if not ist_baugruppe(p) or baugruppe.daten_fehler(p.get("baugruppe")):
                continue
            saetze = saetze if saetze is not None else self._saetze()
            r = baugruppe.rechnen(p, self.tabellen, saetze, None,
                                  bg_mengen.je_knoten(baugruppe.lesen(p.get("baugruppe")), self.positionen, self.k))
            out.append((f"Pos. {p.get('pos') or ''} {baugruppe.name(p)}".strip(), baugruppe.kostenaufteilung(r),
                        baugruppe.groesste_posten(r)))
        return out

    def baugruppe_neu(self, dialog=None, vorlage=None):
        """Neue Schweißbaugruppe im Editor anlegen; markierte Positionen sind als Einzelteile vorgewählt.
        vorlage: Vorbelegung aus umwandeln.satz_zu_bg (Position, Zuordnung der Teile, weitere Felder).
        dialog(d) bedient den Editor statt exec (Tests). Ergebnis: True = angelegt."""
        if vorlage:
            vorwahl = dict(vorlage["vorwahl"])
            p = dict(vorlage["position"], pos=self._naechste_pos())
        else:
            markiert = sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()})
            vorwahl = {self.positionen[r]["id"] for r in markiert if r < len(self.positionen)
                       and not ist_baugruppe(self.positionen[r]) and not self.positionen[r].get("bg_knoten")}
            p = dict(pos=self._naechste_pos(), art=BAUGRUPPE, stueck=1)
        self.schweiss_richtwerte_auto()         # leere Schweiß-Stammdaten: Richtwerte einmal selbst laden (A2)
        d = BaugruppeDialog(self, p, self.positionen, self.tabellen, self._saetze(), vorwahl, db=self._vorlagen_db(),
                            einstellungen=self._vk_einstellungen(), netze=self.db.netze(self.id),
                            profile=self.k.profile)
        if (dialog(d) if dialog else teile_editor.ausfuehren(d)) != QDialog.Accepted or not d.ergebnis:
            return False
        self._bg_kopf_anwenden(d.ergebnis.get("kopf"))
        vorab = self.teilen_anwenden(d.ergebnis)
        werte = dict((vorlage or {}).get("extra") or {}, **d.ergebnis["position"], pos=p["pos"])
        pid = self.db.position_neu(self.id, {k_: v for k_, v in werte.items() if v is not None})
        hinweise = vorab + self._baugruppe_teile(d.ergebnis["teile"], None)
        self.naehte_schreiben(d.ergebnis.get("naehte"))
        hinweise += self.stecken_anwenden(d.ergebnis.get("stecken"))
        hinweise += self.knicke_anwenden(d.ergebnis.get("knicke"))
        hinweise += self.familien_aus_baugruppe(d.ergebnis.get("familien"))
        self.neu_laden()
        self.f.meldung(f"Schweißbaugruppe Pos. {p['pos']} angelegt." + "".join(f" {h}" for h in hinweise))
        self.zur_position(zeile=next((r for r, x in enumerate(self.positionen) if x["id"] == pid), None))
        return True

    @blaetterbar(liste=True)
    def baugruppe_bearbeiten(self, zeilen, dialog=None, fokus=None):
        """Editor der Schweißbaugruppe in der Zeile; bei einem Einzelteil der Editor seiner Baugruppe.
        fokus: Status, dessen Zeile der Editor zeigt (Doppelklick auf den Status). Ergebnis: True = gespeichert."""
        zeilen = [z for z in (zeilen or ()) if 0 <= z < len(self.positionen)]
        if not zeilen:      # Rechtsklick ins Leere ohne Markierung (Fehler-Durchgang 01.11.2026): Hinweis statt Absturz
            self.f.meldung("Bitte zuerst die Baugruppe oder eines ihrer Einzelteile markieren.", fehler=True)
            return False
        p = self.positionen[zeilen[0]]
        if fokus and not ist_baugruppe(p):
            fokus = f"Pos. {p.get('pos') or ''}: {fokus}"
        if not ist_baugruppe(p):
            bg_id = baugruppe.zuordnung(p)[0]
            ziel = baugruppe.baugruppen(self.positionen).get(bg_id)
            if ziel is None:
                self.f.meldung("Die Baugruppe dieser Position gibt es nicht mehr: Spalte 'Baugruppe (Zuordnung)' "
                               "leeren oder das Teil im Editor einer Baugruppe neu zuordnen.", fehler=True)
                return False
            p = self.positionen[ziel[0]]
        d = BaugruppeDialog(self, p, self.positionen, self.tabellen, self._saetze(), db=self._vorlagen_db(),
                            nur_lesen=bool(self.fremd() or self.db.nur_lesen), einstellungen=self._vk_einstellungen(),
                            netze=self.db.netze(self.id), profile=self.k.profile)
        d.editor_fabrik = self._editor_im_hintergrund       # S8: Konturen am Teil im 3D bearbeiten
        if fokus:
            d.fokus(fokus)
        self._blaettern_einbauen(d, next(r for r, q in enumerate(self.positionen) if q["id"] == p["id"]))
        self._art_knopf_einbauen(d, [r for r, q in enumerate(self.positionen)
                                     if not ist_baugruppe(q) and baugruppe.zuordnung(q)[0] == baugruppe.zuordnung(p)[0]
                                     and baugruppe.zuordnung(q)[0]])
        self._zusatz_knopf_einbauen(d, [r for r, q in enumerate(self.positionen)
                                        if not ist_baugruppe(q) and baugruppe.zuordnung(q)[0] ==
                                        baugruppe.zuordnung(p)[0] and baugruppe.zuordnung(q)[0]])
        if (dialog(d) if dialog else teile_editor.ausfuehren(d)) != QDialog.Accepted or not d.ergebnis or d.nur_lesen:
            return False
        alt_name = baugruppe.name(p)
        self._bg_kopf_anwenden(d.ergebnis.get("kopf"))
        vorab = self._konturen_anwenden(d.ergebnis.get("technik"))       # S8: im 3D bearbeitete Teile zuerst
        vorab += self.teilen_anwenden(d.ergebnis)
        for feld, wert in d.ergebnis["position"].items():
            if p.get(feld) != wert:
                self.db.position_aendern(p["id"], feld, wert)
        hinweise = vorab + self._baugruppe_teile(d.ergebnis["teile"], alt_name)
        self.naehte_schreiben(d.ergebnis.get("naehte"))
        hinweise += self.stecken_anwenden(d.ergebnis.get("stecken"))
        hinweise += self.knicke_anwenden(d.ergebnis.get("knicke"))
        hinweise += self.familien_aus_baugruppe(d.ergebnis.get("familien"))
        hinweise += [t.strip() for t in (self._zusatz_editor_anwenden(d),) if t]      # Fenster im Editor (Z4)
        hinweise += [t.strip() for t in (self.zusatz_3d_anwenden(pid, z) for pid, z in
                                         (d.ergebnis.get("zusatz_neu") or {}).items()) if t]      # CAD-009
        self.neu_laden()
        bg_id = (baugruppe.lesen(d.ergebnis["position"].get("baugruppe")) or baugruppe.lesen(p.get("baugruppe"))
                 or {}).get("id")
        hinweise += self.einkauf_anwenden(d.ergebnis.get("einkauf"), bg=bg_id)
        self.f.meldung(f"Schweißbaugruppe Pos. {p.get('pos') or ''} gespeichert." + "".join(f" {h}" for h in hinweise))
        self._nach_editor_umwandeln(d, bg_pid=p["id"])
        return True

    def _bg_kopf_anwenden(self, kopf):
        """Gewinn bzw. Zuschlag Fremdleistung des Angebots, im Fenster Schweißbaugruppe geändert (12.11.2026)."""
        if not kopf:
            return
        jetzt = self.db.angebot(self.id) or {}
        for feld, wert in kopf.items():
            if feld in ("gewinn", "zuschlag_fremdleistung") and jetzt.get(feld) != wert:
                self.db.angebot_aendern(self.id, feld, wert)

    def _baugruppe_teile(self, teile, alt_name):
        """Zuordnung der Einzelteile schreiben; ein herausgenommenes Teil verliert auch Satz und Stück je Satz der
        Baugruppe (Satz und Stückzahlen setzt danach _baugruppen_abgleichen)."""
        nach_id = {q["id"]: q for q in self.positionen}
        hinweise = []
        for pid, z in teile.items():
            for feld, wert in z.items():
                self.db.position_aendern(pid, feld, wert)
            if "bg_gravur" in z and nach_id.get(pid):     # Blechteil: Gravur als Zeile des Blech-Editors
                h = self.blech_gravur(dict(nach_id[pid], bg_gravur=z["bg_gravur"]), z["bg_gravur"])
                if h:
                    hinweise.append(h)
            q = nach_id.get(pid) or {}
            if z.get("bg_knoten") is None and q.get("bg_knoten") and (q.get("satz") or None) in (alt_name, None):
                self.db.position_aendern(pid, "satz", None)
                self.db.position_aendern(pid, "je_satz", None)
        return hinweise

    def _vk_einstellungen(self):
        return {n: self.db.einstellung(n) for n in ("schweiss_vk_satz", "schweiss_vk_satz_nacharbeit", "gravur_artikel",
                                                    "gravur_schrifthoehe", "schweiss_vk_step", "schweiss_a_regel",
                                                    "steck_anzahl", "steck_nase_min", "steck_nase_rand", "knick_z", "knick_freistich",
                                                    "knick_k",
                                                    "steck_spiel", "steck_ueberstand", "steck_marke", "step_naht_spalt")}

    def naehte_schreiben(self, naehte):
        """Längsnähte aus dem 3D (Längsnaht per Klick) in die Positionen: {Positions-ID: Nahtfelder}."""
        for pid, felder in (naehte or {}).items():
            for name, wert in felder.items():
                self.db.position_aendern(pid, name, wert)

    def stecken_anwenden(self, stecken):
        """Steckverbindungen aus dem Editor der Baugruppe in die Teile schreiben (stecken = dict(weg, dazu) aus
        steckverbindung.aenderungen): Schlitze in die Aufnahme, Nasen an das Ende des Steckers, Schneidweg neu,
        Länge des Steckers um die Nasen länger (bzw. wieder kürzer). Ergebnis: Hinweise."""
        from . import steckverbindung as sv
        if not stecken or not (stecken.get("weg") or stecken.get("dazu")):
            return []
        self.neu_laden()
        nach_id = {q["id"]: q for q in self.positionen}
        eing, laenge, hinweise = {}, {}, []

        def eingaben(pid):
            if pid not in eing:
                q = nach_id[pid]
                profil = self.k.profile.get(q.get("profil_id")) or {}
                eing[pid] = schneidweg.aus_position(schneidweg.lesen(q.get("technik")), q, profil)[0]
                laenge[pid] = 0.0
            return eing[pid]
        for v in stecken.get("weg") or ():
            for pid in {q["id"] for q in self.positionen if v["id"] in sv.rollen(q.get("technik"))}:
                eing[pid], weniger = sv.entfernen(eingaben(pid), v["id"])
                laenge[pid] -= weniger
        for v in stecken.get("dazu") or ():
            a, s_ = (v.get("aufnahme") or {}).get("id"), (v.get("stecker") or {}).get("id")
            if a not in nach_id or s_ not in nach_id:
                hinweise.append(f"Steckverbindung {v['id']}: Teil fehlt, nicht übernommen")
                continue
            pa, ps = (self.k.profile.get(nach_id[x].get("profil_id")) or {} for x in (a, s_))
            try:
                ea, es = eingaben(a), eingaben(s_)
                lg = [nach_id[x].get("laenge") for x in (a, s_)]
                lg = [g + laenge[x] if isinstance(g, (int, float)) else None for g, x in zip(lg, (a, s_))]
                eing[a], eing[s_], plus = sv.anwenden(v, ea, es, pa, ps, lg, hinweise)
            except ValueError as f:
                hinweise.append(f"Steckverbindung Pos. {nach_id[a].get('pos') or ''}/{nach_id[s_].get('pos') or ''}: {f}")
                continue
            laenge[s_] += plus
        for pid, e in eing.items():
            zeile = next((r for r, q in enumerate(self.positionen) if q["id"] == pid), None)
            if zeile is None:
                continue
            if laenge[pid] and isinstance(self.positionen[zeile].get("laenge"), (int, float)):
                self.db.position_aendern(pid, "laenge", round(self.positionen[zeile]["laenge"] + laenge[pid], 1))
                self.neu_laden()
                zeile = next(r for r, q in enumerate(self.positionen) if q["id"] == pid)
            alt_stumm, self.f.stumm = self.f.stumm, True
            try:
                ok = self.schneidweg_berechnen(zeile, e, ueberschreiben=True)
            finally:
                self.f.stumm = alt_stumm
            if not ok:
                hinweise.append(f"Pos. {self.positionen[zeile].get('pos') or ''}: Steckverbindung, Schneidweg nicht "
                                "gerechnet (Schneidweg-Rechner öffnen)")
        n = len(stecken.get("dazu") or ())
        if n:
            hinweise.append(f"{n} Steckverbindung(en) in die Teile geschrieben (Schlitze und Nasen).")
        return hinweise

    def teilen_anwenden(self, ergebnis):
        """Gleiche Teile mit anderer Lage der Nasen oder Schlitze in eigene Positionen (Alle Stöße stecken, Patrick
        25.10.2026; ergebnis['teilen'] = [dict(von, neu, koerper)]): je Eintrag eine Kopie der Position mit diesen
        Körpern (je Satz, Stück, Netz), die alte zählt sie nicht mehr. Die vorläufigen IDs '<ID>~<n>' im Ergebnis des
        Editors werden durch die neuen ersetzt (in place). Ergebnis: Hinweise."""
        from .ansicht3d import entpacken, packen
        hinweise = []
        for pid, lagen in ((ergebnis or {}).get("lagen") or {}).items():     # gedreht/gewendet eingebaute gleiche Rohre
            netz = entpacken(self.db.netz(pid))
            if not netz or not lagen:
                continue
            koerper = [str(k) for k in netz.get("koerper") or ()]
            alt = netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else [])
            if len(alt) != len(koerper):
                continue
            neu = [lagen.get(k, alt[j]) for j, k in enumerate(koerper)]
            self.db.netz_speichern(pid, packen(dict(netz, lagen=neu, lage=neu[0])))
        teilen = (ergebnis or {}).get("teilen") or []
        if not teilen:
            return hinweise
        self.neu_laden()
        karte = {}
        nr = int(max((q["pos"] for q in self.positionen if isinstance(q.get("pos"), (int, float))), default=0))
        for t in teilen:
            q = next((x for x in self.positionen if x["id"] == t["von"]), None)
            netz = entpacken(self.db.netz(t["von"])) if q else None
            if not netz:
                continue
            lagen = netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else [])
            koerper = [str(k) for k in netz.get("koerper") or ()]
            idx = [koerper.index(str(k)) for k in t["koerper"] if str(k) in koerper]
            rest = [j for j in range(len(koerper)) if j not in idx]
            if not idx or not rest:
                continue
            je_alt = q.get("je_satz") or len(koerper)
            je = len(idx)
            saetze_ = q["stueck"] / je_alt if isinstance(q.get("stueck"), (int, float)) and je_alt else None
            werte = {n: w for n, w in q.items() if n not in ("id", "nr", "angebot_id")}
            nr += 10
            werte.update(pos=nr, je_satz=je if q.get("satz") else None,
                         stueck=round(saetze_ * je) if saetze_ else q.get("stueck"))
            if isinstance(q.get("je_knoten"), (int, float)) and q["je_knoten"] > 0:
                werte["je_knoten"] = max(1, round(q["je_knoten"] * je / je_alt))
            pid = self.db.position_neu(self.id, werte)
            for n_, liste in (("neu", idx), ("alt", rest)):
                teil = dict(netz, lage=lagen[liste[0]], koerper=[netz["koerper"][j] for j in liste])
                if len(liste) > 1:
                    teil["lagen"] = [lagen[j] for j in liste]
                else:
                    teil.pop("lagen", None)
                self.db.netz_speichern(pid if n_ == "neu" else t["von"], packen(teil))
            je_rest = je_alt - je
            self.db.position_aendern(t["von"], "je_satz", je_rest if q.get("satz") else q.get("je_satz"))
            if saetze_:
                self.db.position_aendern(t["von"], "stueck", round(saetze_ * je_rest))
            if isinstance(q.get("je_knoten"), (int, float)) and q["je_knoten"] > 0:
                self.db.position_aendern(t["von"], "je_knoten", max(1, q["je_knoten"] - werte["je_knoten"]))
            karte[t["neu"]] = pid
            hinweise.append(f"Pos. {q.get('pos') or ''} geteilt: {je} Stück mit anderen Nasen/Schlitzen als Pos. {nr}.")
            self.neu_laden()
        if karte:
            ergebnis.update({n: _ids_ersetzen(w, karte) for n, w in ergebnis.items() if n not in ("teilen", "lagen")})
        return hinweise

    def knicke_anwenden(self, knicke):
        """Neue Knickrahmen aus dem Fenster „Satz in 3D“ (knicke = [dict(koerper, leit, eingaben, netz, text)]):
        je Rahmen eine Position wie das Leitteil mit dem gestreckten Rohr (Schneidweg-Rechner, Länge, Zusatzarbeit
        Knicken) und dem gefalteten Netz; gleiche Rahmen werden eine Position mit „je Satz“ = Anzahl. Die Rohre
        zählen je Satz weniger, ohne übrige Körper fällt die Position weg. Ergebnis: Hinweise."""
        from .ansicht3d import entpacken, packen
        if not knicke:
            return []
        self.neu_laden()
        nach_id = {q["id"]: q for q in self.positionen}
        gruppen = {}
        for k in knicke:
            if k["leit"] in nach_id:
                gruppen.setdefault(json.dumps([k["leit"], k["eingaben"]], sort_keys=True, default=str), []).append(k)
        verbraucht = {}
        for k in knicke:
            for pid, j in k["koerper"]:
                verbraucht.setdefault(pid, set()).add(j)

        def saetze(q):
            je, st = q.get("je_satz") or 1, q.get("stueck")
            return st / je if isinstance(st, (int, float)) and je else None

        def je_knoten(q, je):
            """Stück je Unterbaugruppe (Teil einer Schweißbaugruppe) im Verhältnis zu je Satz."""
            alt, js = q.get("je_knoten"), q.get("je_satz") or 1
            return max(1, round(alt * je / js)) if isinstance(alt, (int, float)) and alt > 0 else alt
        hinweise, nr = [], int(max((q["pos"] for q in self.positionen if isinstance(q.get("pos"), (int, float))),
                                   default=0))
        for gr in gruppen.values():
            q = nach_id[gr[0]["leit"]]
            werte = {n: w for n, w in q.items() if n not in ("id", "nr", "angebot_id")}
            nr += 10
            s_ = saetze(q)
            werte.update(pos=nr, je_satz=len(gr) if q.get("satz") else None,
                         stueck=round(s_ * len(gr)) if s_ else q.get("stueck"), je_knoten=je_knoten(q, len(gr)))
            pid = self.db.position_neu(self.id, werte)
            netz = entpacken(gr[0]["netz"]) if gr[0].get("netz") else None
            if netz:
                if len(gr) > 1:         # Lage je Körper passend zum Netz des ersten (gedreht/gewendet eingebaut)
                    from .lage_abgleich import lagen_abgleichen
                    netz["lagen"] = lagen_abgleichen(netz, [entpacken(k["netz"]) or {} for k in gr])
                nummern = [x for k in gr for x in k.get("nummern") or ()]
                if nummern:             # Körper der Schenkel: Nahtgruppen und Stöße finden das Teil
                    netz["koerper"] = nummern
                self.db.netz_speichern(pid, packen(netz))
            self.neu_laden()
            zeile = next(r for r, x in enumerate(self.positionen) if x["id"] == pid)
            alt_stumm, self.f.stumm = self.f.stumm, True
            try:
                ok = self.schneidweg_berechnen(zeile, gr[0]["eingaben"], ueberschreiben=True)
            finally:
                self.f.stumm = alt_stumm
            hinweise.append(f"Pos. {nr}: {gr[0]['text']}" + (f", {len(gr)} je Satz" if len(gr) > 1 else "") + "."
                            + ("" if ok else " Schneidweg nicht gerechnet (Schneidweg-Rechner öffnen)."))
        weg = []
        for pid, nrs in verbraucht.items():
            q = nach_id.get(pid)
            if q is None:
                continue
            netz = entpacken(self.db.netz(pid)) or {}
            lagen = netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else [])
            rest = [j for j in range(len(lagen)) if j not in nrs]
            je = (q.get("je_satz") or len(lagen) or 1) - len(nrs)
            if je <= 0 or not rest:
                weg.append(pid)
                continue
            s_ = saetze(q)
            if q.get("bg_knoten") and q.get("je_knoten"):
                self.db.position_aendern(pid, "je_knoten", je_knoten(q, je))
            self.db.position_aendern(pid, "je_satz", je)
            if s_:
                self.db.position_aendern(pid, "stueck", round(s_ * je))
            koerper = netz.get("koerper") or []
            netz["lage"] = lagen[rest[0]]
            if len(rest) > 1:
                netz["lagen"] = [lagen[j] for j in rest]
            else:
                netz.pop("lagen", None)
            if len(koerper) == len(lagen):
                netz["koerper"] = [koerper[j] for j in rest]
            self.db.netz_speichern(pid, packen(netz))
            hinweise.append(f"Pos. {q.get('pos') or ''}: {je} je Satz (übrige im Knickrahmen).")
        if weg:
            self.db.positionen_loeschen(weg)
            hinweise.append("Im Knickrahmen aufgegangen und entfernt: Pos. "
                            + ", ".join(str(nach_id[p].get("pos") or "") for p in weg) + ".")
        self.neu_laden()
        self._baugruppen_abgleichen()           # Teile einer Schweißbaugruppe: Satz und Stück folgen der Struktur
        return hinweise

    def gravur_vorgeben(self, pos, bericht):
        """Einstellung gravur_artikel = ja nach dem STEP-Import: Artikelnummer auf alle Bleche und Rohre der neuen
        Schweißbaugruppen (Pos.-Nummern pos) gravieren, die noch keine Wahl haben."""
        from .baugruppe_dialog import gravierbar
        h = self.db.einstellung("gravur_schrifthoehe") or 10
        ids = {baugruppe.lesen(p.get("baugruppe")).get("id") for p in self.positionen if ist_baugruppe(p)
               and p.get("pos") in pos and baugruppe.lesen(p.get("baugruppe"))} - {None}
        n = 0
        for q in self.positionen:
            if baugruppe.zuordnung(q)[0] not in ids or q.get("bg_gravur") is not None or not gravierbar(q):
                continue
            self.db.position_aendern(q["id"], "bg_gravur", float(h))
            hinweis = self.blech_gravur(dict(q, bg_gravur=h), h)
            if hinweis:
                bericht.append(hinweis)
            n += 1
        if n:
            bericht.append(f"Gravur Artikelnummer (Einstellung): {n} Teil(e) der Schweißbaugruppe(n)")
            self.neu_laden()

    def schweiss_richtwerte_auto(self):
        """Neue Installation ohne Schweiß-Stammdaten (Plan Schweißbaugruppe 10.11.2026, A2): sind Verfahren, Kennwerte
        und Regeln alle leer, die Richtwerte einmal selbst laden (Status 'Richtwert', mit Rückgängig), damit die
        Vorkalkulation rechnen kann. Ergebnis: Anzahl neuer Zeilen (0 = nichts getan)."""
        if self.db.nur_lesen or any(self.db.anzahl(t) for t in ("schweissverfahren", "schweiss_kennwerte",
                                                                "schweiss_regeln")):
            return 0
        fehlt = baugruppe.richtwerte_fehlend(self.db.tabellen())
        neue = []
        for name in ("schweissverfahren", "schweiss_kennwerte", "schweiss_faktoren", "schweiss_regeln"):
            for z in fehlt[name]:
                neue.append((name, self.db.neu(name, z)))
        if not neue:
            return 0
        laden = (lambda: self.f.alles_neu_laden()) if hasattr(self.f, "alles_neu_laden") else self.neu_laden
        laden()

        def zurueck():
            for name, i in reversed(neue):
                self.db.loeschen(name, [i])
            laden()
            self.f.meldung(f"Schweiß-Richtwerte entfernt: {len(neue)} Zeile(n).")
        self.f.meldung(f"Schweiß-Stammdaten waren leer: {len(neue)} Richtwerte geladen (Verfahren, Kennwerte, Faktoren, "
                       "Regeln; Status Richtwert, bitte an die eigene Fertigung anpassen).",
                       aktion=("Rückgängig", zurueck))
        return len(neue)

    def _vorkalkulieren(self, pos, bericht):
        """Vorkalkulation der neuen Schweißbaugruppen (Pos.-Nummern pos) nach dem STEP-Import (Einstellung
        schweiss_vk_step): Vorschläge in die Baugruppe schreiben, Ergebnis in den Bericht."""
        einst = self._vk_einstellungen()
        if self.schweiss_richtwerte_auto():
            bericht.append("Schweiß-Stammdaten waren leer: Richtwerte geladen (bitte prüfen)")
        for p in [p for p in self.positionen if ist_baugruppe(p) and p.get("pos") in pos]:
            r = vorkalk.komplett(p, self.positionen, self.tabellen, einst, self.k)
            if r["bg"] is None:
                continue
            r["bg"]["stamm"]["vk_auto"] = True
            self.db.position_aendern(p["id"], "baugruppe", baugruppe.speichern(r["bg"]))
            bericht.append(f"Schweißbaugruppe {baugruppe.name(p)}: Vorkalkulation, {len(r['aenderungen'])} "
                           "Vorschläge" + (", " + "; ".join(r["hinweise"]) if r["hinweise"] else ""))
        self.neu_laden()

    def _saetze(self):
        return rechnen.zeitbasis(self.kopf, self.k, self.tabellen)["saetze"]

    def laser_teil_eur(self, q, eingaben=None, laenge=None):
        """Laserkosten je Teil für den €-Vergleich der Vorschläge (Plan Baugruppen automatisch, P1): Schneidweg-Rechner
        mit den Eingaben (ohne: die der Position), Schneidzeit mit den Schneiddaten des Angebots × Stundensatz
        Maschine. Ergebnis (€ oder None, Grund)."""
        profil = self.k.profile.get(q.get("profil_id"))
        if not profil:
            return None, "Profil fehlt in den Stammdaten"
        if eingaben is None:
            try:
                eingaben = schneidweg.aus_position(schneidweg.lesen(q.get("technik")), q, profil)[0]
            except (ValueError, TypeError, KeyError) as f:
                return None, str(f)
        kp = rechnen.kopf_von(q, self.kopf)         # Maschine der Position (MACH-006)
        profil = rechnen.profil_im_angebot(profil, self.kopf, q.get("profil_id"), q.get("werkstoff_id"), self.k)
        m = rechnen.maschine(kp, self.k)
        erg = schneidweg.rechnen(eingaben, profil, rechnen.kontur_regel(m, rechnen.wand_schneiden(profil)),
                                 gewinde_liste(self.tabellen), m, laenge=laenge or q.get("laenge"))
        if erg["fehler"]:
            return None, " ".join(erg["fehler"])
        p = dict(q, **erg["felder"])
        if laenge:
            p["laenge"] = laenge
        _, _, zeit = rechnen.schneidzeit(p, kp, rechnen.wand_position(p, self.k), self.tabellen, self.k)
        satz = (rechnen.zeitbasis(kp, self.k, self.tabellen).get("maschine") or {}).get("stundensatz")
        if zeit is None:
            return None, "keine Schneiddaten für Maschine und Werkstoff"
        if not isinstance(satz, (int, float)) or satz <= 0:
            return None, "Stundensatz Maschine fehlt"
        return zeit / 3600 * satz, None

    def _auf_bild(self, i, auf_bild=None):
        """Doppelklick auf das kleine Bild der Zelle i (auf_bild vorgegeben: Tests), sonst aus der Mausposition."""
        if auf_bild is not None:
            return auf_bild
        maus = self.pos_ansicht.viewport().mapFromGlobal(QCursor.pos())
        zelle = self.pos_ansicht.visualRect(i)
        return zelle.contains(maus) and maus.x() <= zelle.left() + self.pos_ansicht.iconSize().width() + 8

    # -------------------------------------------------------------- Wiederholteile (Plan A1, wiederholteile.py)
    def wiederholteile_suchen(self, warten=True):
        """{Positions-ID: [Treffer]}; gerechnet nur, wenn sich die suchrelevanten Werte oder andere Angebote geändert
        haben. warten=False (Anzeige): die Datenbank liefert die möglichen Treffer sofort, eingestuft wird in einem
        eigenen Thread; bis dahin bleibt das bisherige Ergebnis (None, wenn es noch keines gibt), danach zeigt
        _wt_fertig() das neue an. Ohne Bildschirm (stumm) wird immer gleich gerechnet."""
        from . import wiederholteile
        kennung = wiederholteile.kennung(self.db, self.id, self.kopf.get("kundennr"), self.positionen)
        if getattr(self, "_wt_kennung", None) == kennung:
            return self._wt
        zeilen = wiederholteile.laden(self.db, self.id, self.positionen)
        if warten or self.f.stumm:
            self._wt_kennung, self._wt_lauf = kennung, None
            self._wt = wiederholteile.auswerten(zeilen, self.kopf.get("kundennr"), self.positionen)
            return self._wt
        lauf = getattr(self, "_wt_lauf", None)
        if lauf is not None and lauf[0] == kennung:
            return getattr(self, "_wt", None)
        ende = {}
        positionen, kundennr = [dict(p) for p in self.positionen], self.kopf.get("kundennr")

        def rechnen_():
            ende["treffer"] = wiederholteile.auswerten(zeilen, kundennr, positionen)

        t = threading.Thread(target=rechnen_, name="Wiederholteile", daemon=True)
        self._wt_lauf = (kennung, t, ende)
        t.start()
        hintergrund.melden(t)
        if getattr(self, "_wt_zeitgeber", None) is None:
            self._wt_zeitgeber = QTimer(self)
            self._wt_zeitgeber.setInterval(50)
            self._wt_zeitgeber.timeout.connect(self._wt_fertig)
        self._wt_zeitgeber.start()
        return getattr(self, "_wt", None)

    def _wt_fertig(self):
        """Zeitgeber: Einstufen im Thread fertig -> Ergebnis übernehmen und anzeigen (nur der neueste Lauf zählt)."""
        lauf = getattr(self, "_wt_lauf", None)
        if lauf is None:
            self._wt_zeitgeber.stop()
            return
        kennung, t, ende = lauf
        if t.is_alive():
            return
        self._wt_zeitgeber.stop()
        self._wt_lauf = None
        if "treffer" in ende:
            self._wt_kennung, self._wt = kennung, ende["treffer"]
        self.wiederholteile_anzeigen()

    def _wiederholteil_punkte(self):
        """Hinweise zu Wiederholteilen für den Angebots-Check: Nachkalkulation (Vorschlag K4) und neue Revision
        eines Artikels mit Staffelpreis heute/damals (B1)."""
        from . import wiederholteile
        try:
            treffer = self.wiederholteile_suchen(warten=False) or getattr(self, "_wt", None) or {}
        except Exception:           # Prüfhinweis nie wichtiger als der Check selbst
            return []
        return wiederholteile.check_punkte(treffer, self.positionen) + \
            wiederholteile.revision_punkte(treffer, self.positionen, self.kopf.get("staffelpreise"))

    def wiederholteile_anzeigen(self):
        treffer = self.wiederholteile_suchen(warten=False)
        if treffer is None:             # erstes Ergebnis kommt noch aus dem Thread
            return
        geaendert = self.wiederholt_aktualisieren(treffer)     # Programmierzeit Wiederholteile (Kalkulationsbasis 3)
        if self.neuteile_aktualisieren(treffer) or geaendert:      # Neuteil-Zuschlag (J6): rechnet neu
            return
        self.uebersicht_bereich.wiederholteile_setzen(
            [(r, " · ".join(str(x) for x in (f"Pos. {p.get('pos')}" if p.get("pos") is not None else None,
                                            p.get("artikel") or p.get("bezeichnung")) if x), treffer[p["id"]])
             for r, p in enumerate(self.positionen) if p["id"] in treffer])

    def aehnliche_teile(self, zeile=None, dialog=None):
        """GEO-014/019: ähnliche Teile aus früheren Angeboten (Geometrie-Fingerabdruck) mit Preis von damals und der
        Preiswirkung jeder Änderung (aehnliche_teile.py). dialog(d) bedient das Fenster statt exec (Tests).
        Ergebnis: Liste der Treffer oder None (keine Rohrposition markiert)."""
        from . import aehnliche_teile as at
        from .aehnliche_dialog import AehnlicheDialog
        if zeile is None:
            zeilen = [r for r in self._markierte_zeilen() if self.position_art(self.positionen[r]) == "rohr"]
            zeile = zeilen[0] if zeilen else None
        if zeile is None or not 0 <= zeile < len(self.positionen):
            self.f.meldung("Ähnliche Teile: bitte zuerst eine Rohrposition markieren.", fehler=True)
            return None
        p = self.positionen[zeile]
        treffer = at.suchen(self.db, self.id, p, self.k)
        einst = self.db.einstellungen()
        d = AehnlicheDialog(self, p, treffer,
                            lambda alt: at.preiswirkung(self.kopf, p, alt, self.k, self.tabellen, einst),
                            lambda aid: self.f.angebot_oeffnen(aid))
        if dialog is not None:
            dialog(d)
        else:
            d.exec()
        return treffer

    def wiederholteil_link(self, ziel):
        art, _, wert = ziel.partition(":")
        if art == "hin":
            self.f.reiter.setCurrentWidget(self)
            self.zur_position(zeile=int(wert))
        elif art == "oeffnen":
            self.f.angebot_oeffnen(int(wert))
        elif art == "werte":
            self.werte_uebernehmen(int(wert))
        elif art == "erklaeren":
            self.wiederholpreis_erklaeren(int(wert))

    def wiederholpreis_erklaeren(self, zeile, zeigen=True):
        """OFFER-008 (Roadmap Phase 2): Unterschied des Stückpreises zum besten Treffer mit gleicher Artikelnummer in
        Ursachen zerlegt (wiederhol_erklaerung.erklaeren), mit Satz für den Kunden zum Kopieren. zeigen=False: nur das
        Ergebnis (Tests). Ergebnis: dict oder None."""
        from . import wiederhol_erklaerung as we
        from .wiederholteile import AEHNLICH
        p = self.positionen[zeile]
        t = next((t for t in (self.wiederholteile_suchen().get(p["id"]) or ()) if t.art != AEHNLICH), None)
        if t is None:
            self.f.meldung("Kein Wiederholteil mit gleicher Artikelnummer gefunden.", fehler=True)
            return None
        if self.stand_optimierung() != "aktuell":
            self.f.meldung("Bitte zuerst (neu) optimieren.", fehler=True)
            return None
        alt = self.db.angebot(t.angebot["id"]) or {}
        r = we.erklaeren(zeile, self.kopf, self.positionen, self._rechnung()[0], self.k, self.tabellen, self.einst, t,
                         alt, self.db.positionen(t.angebot["id"]) if t.angebot.get("id") else [], self.k_aktuell,
                         self.tabellen_aktuell, self.db.einstellungen())
        if r is None:
            self.f.meldung("Der Preis von damals lässt sich nicht nachrechnen (Menge oder Stammdaten fehlen).",
                           fehler=True)
            return None
        if zeigen:
            from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel, QTextEdit, QVBoxLayout
            z = rechnen.zahl
            d = QDialog(self)
            d.setWindowTitle(f"Preis erklären: Pos. {p.get('pos')} gegen {r['nummer']}")
            lay = QVBoxLayout(d)
            zeilen = [f"<b>Damals</b> {z(r['damals'])} € je Stück bei {z(r['menge_damals'], 0)} Stück"
                      + (" (nachgerechnet, ohne gespeicherte Staffelpreise)" if r["nachgerechnet"] else "")]
            for s in r["schritte"]:
                zeilen.append(f"{'+' if s['eur'] >= 0 else '−'} {z(abs(s['eur']))} € {s['name']}"
                              + (f" <span style='color:gray'>({s['text']})</span>" if s["text"] else ""))
            zeilen.append(f"<b>Heute</b> {z(r['heute'])} € je Stück bei {z(r['menge_heute'], 0)} Stück")
            info = QLabel("<br>".join(zeilen))
            info.setWordWrap(True)
            lay.addWidget(info)
            lay.addWidget(QLabel("Satz für den Kunden:"))
            satz = QTextEdit(r["satz"])
            satz.setMaximumHeight(80)
            lay.addWidget(satz)
            k = QDialogButtonBox(QDialogButtonBox.Close)
            kopieren = k.addButton("Satz kopieren", QDialogButtonBox.ActionRole)
            kopieren.clicked.connect(lambda: QApplication.clipboard().setText(satz.toPlainText()))
            k.rejected.connect(d.reject)
            lay.addWidget(k)
            d.setMinimumWidth(640)
            d.exec()
        return r

    def werte_uebernehmen(self, zeile, felder=None):
        """Übernehmbare Werte des besten Treffers in die Position (Dialog mit Haken je Wert; felder = ohne Dialog).
        Der Preis wird nie übernommen. Ergebnis: Liste der übernommenen Felder."""
        from .wiederholteile import UEBERNEHMBAR
        p = self.positionen[zeile]
        treffer = (self.wiederholteile_suchen().get(p["id"]) or [None])[0]
        if treffer is None or not treffer.werte:
            return []
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return []
        if felder is None:
            d = WerteUebernehmenDialog(self, p, treffer, UEBERNEHMBAR)
            if d.exec() != QDialog.Accepted:
                return []
            felder = d.gewaehlt()
        felder = [f for f in felder if f in treffer.werte]
        for f in felder:
            self.db.position_aendern(p["id"], f, treffer.werte[f])
        if felder:
            self.f.meldung(f"{len(felder)} Wert(e) aus {treffer.angebot['nummer']} übernommen.")
            self.neu_laden()
        return felder

    def zur_position(self, ref=None, zeile=None):
        """Reiter Positionen zeigen und die Position markieren (ref = Bezug aus der Optimierung oder zeile).
        Ergebnis: Zeile oder None."""
        if zeile is None:
            zeile = next((r for r, p in enumerate(self.positionen) if rechnen.schluessel(p, r) == ref), None)
        if zeile is None or zeile >= len(self.positionen):
            return None
        self.reiter.setCurrentWidget(self.pos_seite)
        c = self.pos_ansicht.currentIndex().column()
        index = self.pos_modell.index(zeile, c if c >= 0 and not self.pos_ansicht.isColumnHidden(c) else 0)
        self.pos_ansicht.scrollTo(index)
        self.pos_ansicht.setCurrentIndex(index)
        self.pos_ansicht.selectRow(zeile)
        self.pos_ansicht.setFocus()
        return zeile

    def protokoll_zur_position(self, zeile):
        """Zeile des STEP-Protokolls: zur Position mit derselben Pos.-Nummer springen."""
        if zeile >= len(self.prot.zeilen):
            return None
        pos = self.prot.zeilen[zeile][step.PROTOKOLL.index("Pos.")]
        r = next((r for r, p in enumerate(self.positionen) if pos is not None and p.get("pos") == pos), None)
        if r is None:
            self.f.meldung("Zu dieser Protokollzeile gibt es keine Position (mehr).", fehler=True)
            return None
        return self.zur_position(zeile=r)

    def status_beheben(self, zeile):
        """Zum Status der Position springen: passenden Dialog öffnen oder die Zelle zum Eintragen öffnen.
        Ergebnis: das Ziel aus STATUS_ZIELE oder None (Status ohne Ziel, z. B. OK)."""
        ziel = status_ziel(self.pos_modell.status[zeile])
        if not ziel:
            return None
        ziel = ziel[0]
        if ziel.startswith("feld:"):
            self.zelle_bearbeiten(zeile, ziel[5:])
        elif ziel == "optimieren":
            self.optimieren()
        elif ziel == "schneidweg_berechnen":
            self.schneidweg_berechnen(zeile)
        elif ziel == "baugruppe_bearbeiten":
            self.baugruppe_bearbeiten([zeile], fokus=self.pos_modell.status[zeile])
        elif ziel == "bohrungen_pruefen" and len(offen := self.bohrungen_offen()) > 1:
            self.bohrungen_alle_pruefen(offen)      # V3: alle offenen in einem Fenster, nicht eines je Position
        else:
            getattr(self, ziel)([zeile])
        return ziel

    def zelle_bearbeiten(self, zeile, name):
        """Zelle der Spalte name in der Zeile markieren und zum Eintragen öffnen (ausgeblendete Spalte einblenden)."""
        m = self.pos_modell
        c = next((c for c in range(m.columnCount()) if m.name(c) == name), None)
        if c is None:
            return False
        if self.pos_ansicht.isColumnHidden(c):
            if name in OPTIONALE_SPALTEN or self.spalten_wahl.get(name) is False:
                self.spalte_waehlen(name, True)
            else:
                self.pos_ansicht.setColumnHidden(c, False)
        index = m.index(zeile, c)
        self.pos_ansicht.scrollTo(index)
        self.pos_ansicht.setCurrentIndex(index)
        self.pos_ansicht.edit(index)
        return True

    def bohrungen_pruefen(self, zeilen=None, werte=None):
        """Gewinde-Vorschläge, Senkungen und Fließlochbohrungen der (ersten) markierten Position bestätigen oder
        ablehnen (BohrbildDialog). werte = (Bohrbild-Liste, Gewinde von Hand) setzt sie ohne Dialog (Tests).
        Ergebnis: True = gespeichert."""
        from . import bohrbild
        if zeilen is None:
            zeilen = sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()})
        zeilen = [r for r in zeilen if r < len(self.positionen)]
        if not zeilen:
            self.f.meldung("Bitte zuerst eine Position markieren.", fehler=True)
            return False
        gewinde = [(g["gewinde"], g.get("kernloch")) for g in self.tabellen["gewinde"] if g.get("gewinde")]
        if werte is None and len(zeilen) > 1:       # mehrere markiert: ein Fenster für alle (Plan Angebotsablauf V3)
            mit = [r for r in zeilen if bohrbild_moeglich(self.positionen[r]) and bohrbild.aus_position(
                self.positionen[r], gewinde, rechnen.wand_position(self.positionen[r], self.k))]
            if len(mit) > 1:            # gemeinsames Fenster, Reiter Bohrungen (Plan Z3 zweite Stufe)
                from . import zusatz_fenster
                return self.zusatz_fenster(mit, zusatz_fenster.BOHRUNGEN)
            zeilen = mit or zeilen[:1]
        p = self.positionen[zeilen[0]]
        katalog = self.tabellen.get("zusatzarbeiten") or []
        if werte is None:                   # gemeinsames Fenster, Reiter Bohrungen und Gewinde (Plan Z3, F5a)
            from . import zusatz_fenster
            return self.zusatz_fenster(zeilen[0], zusatz_fenster.BOHRUNGEN)
        liste, hand = werte
        felder = bohrbild.anwenden(p, liste, hand, katalog, rechnen.stundensaetze(self.tabellen))
        fehlt = felder.pop("_fehlt", None)
        for name, wert in felder.items():
            self.db.position_aendern(p["id"], name, wert)
        self._gewinde_merken(p, liste)
        arbeiten = bohrbild.arbeiten_text(liste)
        hinweis = bohrbild.step_hinweis(liste)
        self.f.meldung(f"Bohrungen von Pos. {p.get('pos') or ''} gespeichert"
                       + (f", Zusatzarbeiten {arbeiten}" if arbeiten else "")
                       + (f", {bohrbild.offen(liste)} noch offen" if bohrbild.offen(liste) else "") + "."
                       + (f" {hinweis}." if hinweis else "")
                       + (f" Zusatzarbeit {', '.join(fehlt)} fehlt in den Stammdaten (Einstellungen › Zusatzarbeiten)."
                          if fehlt else ""), fehler=bool(fehlt))
        self.neu_laden()
        return True

    def _gewinde_merken(self, p, liste):
        """Gewindeerkennung G5: Bestätigen/Ablehnen von Gewindezeilen je Kunde merken (gewinde_lernen, nur Hinweis
        beim nächsten Import). Nie an der Bedienung scheitern."""
        from . import bohrbild, gewinde_lernen
        if self.fremd() or self.db.nur_lesen:
            return
        try:
            gewinde_lernen.merken(self.db, self.kopf.get("kundennr"), self.id, bohrbild.lesen(p.get("bohrbild")),
                                  liste)
        except Exception:  # noqa: BLE001 – Lernen ist Zusatz: Grund ins Protokoll statt still
            from . import protokoll
            protokoll.warnung("Gewinde je Kunde merken fehlgeschlagen")

    def bohrungen_offen(self):
        """Zeilen der Positionen mit ungeprüften Gewinde-Vorschlägen, Senkungen, Flowdrill oder Bohren."""
        from . import bohrbild
        gewinde = [(g["gewinde"], g.get("kernloch")) for g in self.tabellen["gewinde"] if g.get("gewinde")]
        return [r for r, p in enumerate(self.positionen) if bohrbild_moeglich(p) and bohrbild.offen(
            bohrbild.aus_position(p, gewinde, rechnen.wand_position(p, self.k)))]

    def bohrungen_alle_pruefen(self, zeilen=None, werte=None, dialog=None):
        """Bohrungen mehrerer Positionen in einem Fenster prüfen (Plan Angebotsablauf V3, BohrbildSammelDialog);
        ohne zeilen alle mit offenen Zeilen. werte = {Zeile: Bohrbild} setzt sie ohne Dialog, dialog(d) bedient das
        Fenster statt exec (Tests). Ergebnis: True = gespeichert."""
        from . import bohrbild
        zeilen = self.bohrungen_offen() if zeilen is None else [r for r in zeilen if r < len(self.positionen)]
        if not zeilen:
            self.f.meldung("Keine Position mit offenen Bohrungen oder Gewinde-Vorschlägen.")
            return False
        katalog = self.tabellen.get("zusatzarbeiten") or []
        if werte is None:           # gemeinsames Fenster, Reiter Bohrungen (Plan Z3 zweite Stufe)
            from . import zusatz_fenster
            return self.zusatz_fenster(zeilen, zusatz_fenster.BOHRUNGEN, dialog=dialog,
                                       titel=f"Offene Bohrungen ({len(zeilen)} Positionen)" if len(zeilen) > 1 else None)
        fehlt, offen = set(), 0
        for r, liste in werte.items():
            p = self.positionen[r]
            felder = bohrbild.anwenden(p, liste, None, katalog, rechnen.stundensaetze(self.tabellen))
            fehlt |= set(felder.pop("_fehlt", None) or ())
            for name, wert in felder.items():
                self.db.position_aendern(p["id"], name, wert)
            self._gewinde_merken(p, liste)
            offen += bohrbild.offen(liste)
        self.f.meldung(f"Bohrungen von {len(werte)} Position(en) gespeichert"
                       + (f", {offen} Zeile(n) noch offen" if offen else "") + "."
                       + (f" Zusatzarbeit {', '.join(sorted(fehlt))} fehlt in den Stammdaten (Einstellungen › "
                          "Zusatzarbeiten)." if fehlt else ""), fehler=bool(fehlt))
        self.neu_laden()
        return True

    def step_merkmale_pruefen(self, zeilen=None, dialog=None):
        """Prüfstatus je STEP-Merkmal der (ersten) markierten Position mit Rohdaten und Korrekturen (step_pruefung);
        „Alle geprüft“ bestätigt sie. dialog(d) bedient das Fenster statt exec (Tests). Ergebnis: Dialog oder None."""
        from . import step_pruefung
        from .step_pruefung_dialog import MerkmaleDialog
        if zeilen is None:
            zeilen = self._markierte_zeilen()
        zeilen = [r for r in zeilen if r < len(self.positionen)]
        if not zeilen:
            self.f.meldung("Bitte zuerst eine Position markieren.", fehler=True)
            return None
        p = self.positionen[zeilen[0]]
        aktuell = next((x for x in self.db.positionen(self.id) if x["id"] == p["id"]), p)      # mit Korrekturen
        if not step_pruefung.lesen(aktuell.get("step_merkmale")):
            self.f.meldung(f"Pos. {p.get('pos') or ''}: keine STEP-Merkmale (nicht aus dem STEP-Import oder vor "
                           "Version 0.9.161 importiert).", fehler=True)
            return None
        d = MerkmaleDialog(self, aktuell)
        (dialog(d) if dialog else d.exec())
        if d.bestaetigt:
            self.db.position_aendern(p["id"], "step_merkmale", step_pruefung.bestaetigen(
                aktuell.get("step_merkmale"), self.db.einstellung("benutzer_kuerzel") or ""))
            self.f.meldung(f"Pos. {p.get('pos') or ''}: STEP-Merkmale als geprüft bestätigt.")
            self.neu_laden()
        return d

    def step_gelb_pruefen(self, zeilen, dialog=None):
        """K3 (Patrick 08.11.2026): ungeprüfte STEP-Teile (Angebots-Check „ungeprüft (gelb)“ bzw. „vereinfacht
        gemessen“) der Reihe nach zeigen: die Position wird markiert, das Fenster STEP-Merkmale nennt den gelben Grund;
        „Passt, nächstes“ bestätigt, „Überspringen“ geht weiter, Schließen hört auf. dialog(d) bedient das Fenster
        (Tests). Ergebnis: Zahl der bestätigten Positionen."""
        from . import step_pruefung
        from .step_pruefung_dialog import MerkmaleDialog
        ids = [self.positionen[r]["id"] for r in zeilen if 0 <= r < len(self.positionen)]
        n = 0
        for k, pid in enumerate(ids):
            aktuell = next((x for x in self.db.positionen(self.id) if x["id"] == pid), None)
            if aktuell is None or not step_pruefung.lesen(aktuell.get("step_merkmale")):
                continue
            r = next((i for i, p in enumerate(self.positionen) if p["id"] == pid), None)
            if r is not None:
                self.zur_position(zeile=r)
            d = MerkmaleDialog(self, aktuell, weitere=len(ids) - k - 1)
            (dialog(d) if dialog else d.exec())
            if d.bestaetigt:
                self.db.position_aendern(pid, "step_merkmale", step_pruefung.bestaetigen(
                    aktuell.get("step_merkmale"), self.db.einstellung("benutzer_kuerzel") or ""))
                n += 1
            if not d.weiter:
                break
        if n:
            self.f.meldung(f"{n} Teil{'e' if n != 1 else ''} aus dem STEP-Import als geprüft bestätigt.")
            self.neu_laden()
        return n

    def arbeitsgaenge_zeilen(self):
        """Arbeitsgänge aller Positionen mit Vorschlägen der Arbeitsgang-Regeln (arbeitsgaenge.uebersicht)."""
        from . import arbeitsgaenge
        return arbeitsgaenge.uebersicht(self.kopf, self.positionen, self.k, self.tabellen,
                                        self.db.zeilen("arbeitsgang_regeln"))

    def _referenz_stand(self):
        from . import referenzangebote
        self.referenz_aktion.setChecked(referenzangebote.ist_referenz(self.db, self.id))

    def referenz_umschalten(self):
        """Ausgaben → Als Referenzangebot festhalten (D1): Verkaufspreis von heute merken bzw. wieder entfernen.
        Ergebnis: der Eintrag oder None (entfernt)."""
        from . import referenzangebote
        if referenzangebote.ist_referenz(self.db, self.id):
            referenzangebote.entfernen(self.db, self.id)
            self.f.meldung("Referenzangebot entfernt.")
            return None
        r = referenzangebote.festhalten(self.db, self.id)
        from .ausgabe import euro_text
        self.f.meldung(f"Referenzangebot festgehalten: {euro_text(r['verkauf'])} € netto. Hilfe → "
                       f"Referenzangebote prüfen … rechnet es nach einem Update neu.")
        return r

    def arbeitsgaenge_vorschlagen(self, dialog=None):
        """Menü „Arbeitsgänge vorschlagen …“: Fenster „Zusatzarbeiten“ für das ganze Angebot, Reiter Offen mit Haken
        „Alle Arbeitsgänge zeigen“ (Plan Zusatzarbeiten zusammenführen, Z6; vorher eigenes Fenster „Arbeitsgänge je
        Position“). dialog(d) bedient das Fenster statt exec (Tests). Ergebnis: True = mit OK geschlossen."""
        from . import zusatz_fenster
        if not self.positionen:
            self.f.meldung("Das Angebot hat noch keine Positionen.")
            return False
        return self.zusatz_fenster(list(range(len(self.positionen))), zusatz_fenster.OFFEN, dialog=dialog,
                                   alle_arbeitsgaenge=True)

    def _position_frisch(self, position_id):
        return next((x for x in self.db.positionen(self.id) if x["id"] == position_id), None)

    def _treffer_text(self):
        """Trefferquote des Kunden als Hinweis neben dem Gewinn (lernen.trefferquote), gemerkt je Kunde, bis sich die
        Angebotsliste ändert; '' ohne Kunde oder mit zu wenig entschiedenen Angeboten."""
        from . import lernen
        nr = self.kopf.get("kundennr")
        try:
            stand = (nr, self.db.con.execute("SELECT COUNT(*), MAX(geaendert), SUM(CASE WHEN vorgang='Beauftragt' "
                                             "THEN 1 ELSE 0 END), SUM(CASE WHEN vorgang='Abgelehnt' THEN 1 ELSE 0 "
                                             "END) FROM angebote WHERE kundennr=?",
                                             (str(nr or ""),)).fetchone()[:])
        except Exception:
            return ""
        if getattr(self, "_treffer", (None, ""))[0] != stand:
            self._treffer = (stand, lernen.treffer_text(lernen.trefferquote(self.db, nr, self.id)))
        text = self._treffer[1]
        # Trefferquote je Gewinnhöhe über alle Kunden (Master-Prompt 21.11.2026, Punkt 8): nur Hinweis
        try:
            alle = self.db.con.execute("SELECT COUNT(*), MAX(geaendert) FROM angebote").fetchone()[:]
            if getattr(self, "_treffer_gewinn", (None, None))[0] != alle:
                self._treffer_gewinn = (alle, lernen.trefferquote_gewinn(self.db, self.id))
            g = gewinn_wirksam(self._rechnung()[1], self.einst)
            hinweis = lernen.gewinn_hinweis(self._treffer_gewinn[1], g)
        except Exception:           # nur Hinweis
            hinweis = ""
        return " · ".join(x for x in (text, hinweis) if x)

    def _ist_vorschlag(self, p, name):
        """True, wenn name an der Position ein Zusatzarbeit-Vorschlag ist (offen oder abgelehnt), keine automatische
        Zusatzarbeit (Arbeitsgang-Regel automatisch) – nur daraus lernt das Programm (lernen.py)."""
        from . import zusatz_erkennung
        from . import zusatz_regeln as zr
        try:
            if any(v["name"] == name for v in zusatz_erkennung.offen(p, self.kopf, self.k, self.tabellen)):
                return True
            auto = {r.get("zusatzarbeit") for r in self.tabellen.get("arbeitsgang_regeln") or ()
                    if zr.zuordnung(r) == zr.AUTOMATISCH}
            return name in zr.abgelehnt(p) and name not in auto
        except Exception:
            return False

    def zusatz_lernen(self, name, ja):
        """Entscheidung zu einem Zusatzarbeit-Vorschlag merken (Plan „Programm soll lernen“ L2). Ergebnis: Text, wenn
        das Programm es damit gelernt hat (für die Meldung), sonst ''."""
        from . import lernen
        if self.fremd() or self.db.nur_lesen:
            return ""
        w = lernen.entscheiden(self.db, lernen.ZUSATZ, self.kopf.get("kundennr"), name, ja, self.id, titel=name)
        return " " + lernen.text_gelernt(name, w, self.kopf.get("kundennr")) if w else ""

    def arbeitsgang_annehmen(self, position_id, name):
        """Vorgeschlagene Zusatzarbeit in die Position übernehmen (mit Preisstand); doppelt nie. Ergebnis: True."""
        from . import arbeitsgaenge
        p = self._position_frisch(position_id)
        lernen_ = bool(p) and self._ist_vorschlag(p, name)
        neu = arbeitsgaenge.annehmen(p, name, self.db.zeilen("arbeitsgang_regeln"), self.tabellen,
                                                self.kopf, self.k) if p else None
        if neu is None:
            self.f.meldung(f"„{name}“ ist schon in der Position oder nicht in den Zusatzarbeiten.", fehler=True)
            return False
        self.db.position_aendern(position_id, "zusatz", neu)
        if name in arbeitsgaenge.lesen(p)["abgelehnt"]:
            self.db.position_aendern(position_id, "arbeitsgaenge", arbeitsgaenge.ablehnen(p, name, zurueck=True))
        self.f.meldung(f"Pos. {p.get('pos') or ''}: „{name}“ angenommen, wird jetzt gerechnet."
                       + (self.zusatz_lernen(name, True) if lernen_ else ""))
        self.neu_laden()
        return True

    def arbeitsgang_ablehnen(self, position_id, name, zurueck=False):
        """Vorschlag ablehnen bzw. Ablehnung zurücknehmen (bleibt in positionen.arbeitsgaenge). Ergebnis: True."""
        from . import arbeitsgaenge
        p = self._position_frisch(position_id)
        if p is None:
            return False
        gelernt = self.zusatz_lernen(name, False) if not zurueck and self._ist_vorschlag(p, name) else ""
        self.db.position_aendern(position_id, "arbeitsgaenge", arbeitsgaenge.ablehnen(p, name, zurueck))
        if gelernt:
            self.f.meldung(gelernt.strip())
        self.neu_laden()
        return True

    def anbauteile_pruefen(self, zeilen=None, werte=None):
        """Anbauteile der (ersten) markierten Position aus dem STEP-Import prüfen (AnbauDialog): Art, Bearbeitung,
        Gravur, bestätigen oder ausschließen. werte = neue Liste setzt sie ohne Dialog (Tests). Ergebnis: True =
        gespeichert."""
        if zeilen is None:
            zeilen = sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()})
        zeilen = [r for r in zeilen if r < len(self.positionen)]
        if not zeilen:
            self.f.meldung("Bitte zuerst eine Position markieren.", fehler=True)
            return False
        p = self.positionen[zeilen[0]]
        if not anbau.lesen(p.get("anbauteile")):
            self.f.meldung(f"Pos. {p.get('pos') or ''} hat keine Anbauteile aus dem STEP-Import.", fehler=True)
            return False
        if werte is None:
            from .anbau_dialog import AnbauDialog
            titel = " ".join(str(x) for x in (f"Pos. {p.get('pos')}" if p.get("pos") else "", p.get("artikel")) if x)
            d = AnbauDialog(self, p.get("anbauteile"), titel, p.get("gravur"))
            if d.exec() != QDialog.Accepted:
                return False
            werte = d.ergebnis
        for name, wert in anbau.position_anwenden(p, werte).items():
            self.db.position_aendern(p["id"], name, wert)
        n = anbau.offen(werte)
        self.f.meldung(f"Anbauteile von Pos. {p.get('pos') or ''} gespeichert" + (f", {n} noch offen." if n else "."))
        self.neu_laden()
        return True

    def _rechner_felder(self, p, eingaben, profil, naht_neu=None):
        """Felder einer Position aus Eingaben des Rohr-Editors (Schneidweg, Konturen, Bohrbild, Knickrahmen, Stege):
        (felder, erg); erg["fehler"] nicht leer = nichts zu übernehmen. Auch für die Teilefamilie (CAD-010)."""
        profil = rechnen.profil_im_angebot(profil, self.kopf, p.get("profil_id"), p.get("werkstoff_id"), self.k)
        grenzen = rechnen.kontur_regel(rechnen.maschine(self.kopf, self.k), rechnen.wand_schneiden(profil))
        erg = schneidweg.rechnen(eingaben, profil, grenzen, gewinde_liste(self.tabellen), rechnen.maschine(self.kopf, self.k),
                                 laenge=p.get("laenge"))
        if erg["fehler"]:
            return {}, erg
        felder = dict(erg["felder"], technik=schneidweg.speichern(eingaben), **(naht_neu or {}))
        # Bohrbild neu aus den Eingaben (Gewinde, Senken, Flowdrill, Bohren < 0,7 × Wand; neu eingegeben = bestätigt),
        # Prüfstatus gleicher Bohrungen bleibt; Gewinde von Hand ohne Zeile im alten Bohrbild bleiben stehen
        from . import bohrbild
        g_liste = gewinde_liste(self.tabellen) or step.KERNLOCH
        alt = bohrbild.aus_position(p, g_liste)         # ohne Bohrbild: aus Gewinde-Vorschlag und Gewinde geprüft
        bild = bohrbild.aus_rechner(erg, alt, g_liste,
                                    rechnen.wand_schneiden(profil), self.db.einstellung("fliessloch_laser"),
                                    self.db.einstellung("bohren_laser"))
        if bild or p.get("bohrbild") or erg["felder"].get("gewinde_vorschlag"):
            felder.update(bohrbild.anwenden(dict(p, **felder, bohrbild=None), bild, bohrbild.hand_gewinde(p, alt),
                                            self.tabellen.get("zusatzarbeiten") or [],
                                            rechnen.stundensaetze(self.tabellen)))
            felder.pop("_fehlt", None)
        if erg.get("laenge"):           # Knickrahmen: gestreckte Länge
            felder["laenge"] = erg["laenge"]
        self._knicken_eintragen(felder, dict(p, **felder), erg)
        self._stege_eintragen(felder, dict(p, **felder))
        return felder, erg

    @blaetterbar()
    def schneidweg_berechnen(self, zeile=None, eingaben=None, dialog=None, ueberschreiben=None, laden=True):
        """Schneidweg-Rechner für die markierte Position (Dialog): Enden, Konturen und Gravur eingeben, Werte in die
        Position übernehmen. eingaben = dict setzt sie ohne Dialog, dialog(d) bedient den Dialog statt exec,
        ueberschreiben = False lässt Werte aus dem STEP-Import stehen (sonst ersetzt, mit „Rückgängig“, B3).
        laden = False (nur mit eingaben): danach nicht neu laden – der Aufrufer lädt einmal für viele Positionen
        (_rohre_als_satz). Ergebnis: True = gespeichert."""
        if zeile is None:
            zeilen = sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()})
            if len(zeilen) != 1:
                self.f.meldung("Bitte genau eine Position markieren.", fehler=True)
                return False
            zeile = zeilen[0]
        p = self.positionen[zeile]
        profil = self.k.profile.get(p.get("profil_id"))
        if kein_laserteil(p) or not profil:
            self.f.meldung("Schneidweg-Rechner: Die Position braucht ein Profil aus den Stammdaten (kein Zukaufteil).",
                           fehler=True)
            return False
        if eingaben is None:
            d = SchneidwegDialog(self, p, profil, self.kopf, self.k, self.tabellen, self.db, self.positionen,
                                 step_lesen=lambda enden=None: self.step_neu_lesen(p, enden=enden))
            self._blaettern_einbauen(d, zeile, lambda: (d.eingaben(), d.naht_geaendert(), d.muster_geaendert()))
            self._art_knopf_einbauen(d, [zeile], step_knopf=False)     # Rohr-Editor: eigener Knopf mit Vorschau
            self._zusatz_knopf_einbauen(d, [zeile])
            try:
                vorher = d.eingaben()
            except Exception:       # noqa: BLE001 – nur für die Kennzeichnung (V5)
                vorher = None
            if (dialog(d) if dialog else teile_editor.ausfuehren(d)) != QDialog.Accepted:
                return False
            eingaben = d.eingaben()
            eingaben = self._hand_kennzeichnen(p, d, vorher, eingaben)
            zusatz_neu = getattr(d, "zusatz_neu", None)          # CAD-009: Zusatzarbeiten aus dem 3D
            naht_neu = dict(d.naht_geaendert(), **d.muster_geaendert())
            pid_datei = getattr(d, "profil_aus_datei", None)
            if pid_datei and pid_datei in self.k.profile and pid_datei != p.get("profil_id"):
                # „Profil aus Datei übernehmen“ in der Vorschau von STEP neu einlesen (Plan Teil C, A6)
                self.db.position_aendern(p["id"], "profil_id", pid_datei)
                p = dict(p, profil_id=pid_datei)
                profil = self.k.profile[pid_datei]
        else:
            naht_neu, zusatz_neu, d = {}, None, None
        felder, erg = self._rechner_felder(p, eingaben, profil, naht_neu)
        if erg["fehler"]:
            self.f.meldung("Schneidweg-Rechner: " + " ".join(erg["fehler"]), fehler=True)
            return False
        step_werte = p.get("a_schnitt") is not None and schneidweg.lesen(p.get("technik")).get("quelle") != \
            schneidweg.QUELLE
        # B3 (Verbesserungsplan 06.11.2026): Werte aus dem STEP-Import ohne Rückfrage ersetzen, dafür „Rückgängig“
        if step_werte and ueberschreiben is False:
            return False
        for name, wert in felder.items():
            self.db.position_aendern(p["id"], name, wert)
        weitere = self._radius_uebernehmen(p, eingaben)
        text = (f"Pos. {p.get('pos') or ''}: Schneidweg {rechnen.zahl(erg['schneidweg'], 1)} mm, "
                f"{erg['einstiche']} Einstiche aus dem Schneidweg-Rechner übernommen"
                + (" (statt der Werte aus dem STEP-Import)." if step_werte else ".")
                + (f" Außenradius auch für {weitere} weitere Position(en) neu gerechnet." if weitere else ""))
        if d is not None:
            text += self._zusatz_editor_anwenden(d)            # Fenster „Zusatzarbeiten“ im Editor (Z4)
        text += self.zusatz_3d_anwenden(p["id"], zusatz_neu)
        if laden or d is not None:
            self.neu_laden()
        if d is not None:           # Teilefamilie im Editor gefüllt (CAD-010)
            text += self.familie_aus_editor(d, next((x for x in self.positionen if x.get("id") == p["id"]), None))
        if step_werte:
            self.rueckgaengig_anbieten(text)
        else:
            self.f.meldung(text)
        return True

    def _editor_im_hintergrund(self, q):
        """S8: Schneidweg-Rechner einer Position, nicht gezeigt; „Satz in 3D“ und der Editor der Schweißbaugruppe
        bearbeiten damit Konturen am Teil im 3D (verbund_kontur). None ohne Profil."""
        profil = self.k.profile.get(q.get("profil_id"))
        if kein_laserteil(q) or not profil:
            return None
        return SchneidwegDialog(self, dict(q), profil, self.kopf, self.k, self.tabellen, self.db, self.positionen)

    def _konturen_anwenden(self, technik):
        """S8: im Satz-/Baugruppen-3D bearbeitete Teile {Positions-ID: technik} über den Schneidweg-Rechner in die
        Positionen schreiben (wie OK im Rohr-Editor, STEP-Teile als von Hand geändert gekennzeichnet). -> Hinweise."""
        from . import hand_geaendert
        n = 0
        for pid, t in (technik or {}).items():
            zeile = next((r for r, q in enumerate(self.positionen) if q.get("id") == pid), None)
            if zeile is None:
                continue
            p = self.positionen[zeile]
            e = schneidweg.lesen(t)
            if p.get("step_merkmale") or p.get("a_schnitt") is not None or hand_geaendert.liste(p):
                e = hand_geaendert.eintragen(e, list(dict.fromkeys(
                    ["Konturen im 3D von Satz/Baugruppe geändert"] + hand_geaendert.liste(p)))[:8])
            if self.schneidweg_berechnen(zeile, eingaben=e, laden=False):
                n += 1
        if n:
            self.neu_laden()
        return [f"Konturen im 3D geändert: {n} Teil{'e' if n != 1 else ''} neu gerechnet."] if n else []

    def _hand_kennzeichnen(self, p, d, vorher, eingaben):
        """Plan 3D-Viewer 18.11.2026 (V5): STEP-Teil im Rohr-Editor geändert -> in den Eingaben merken, welche
        STEP-Werte von Hand geändert sind (hand_geaendert.py). Bleibt, bis die STEP neu eingelesen wird; neue
        Änderungen kommen dazu. Ohne STEP-Herkunft: nichts."""
        from . import hand_geaendert
        alt = hand_geaendert.liste(p)
        if not (p.get("step_merkmale") or alt or p.get("a_schnitt") is not None):
            return eingaben
        neu = list(d.editor.hand_geaendert()) if getattr(d, "editor", None) is not None else []
        if not neu and vorher is not None and vorher != eingaben:
            neu = ["Eingaben im Editor geändert"]
        if not neu and not alt:
            return eingaben
        texte = list(dict.fromkeys(neu + [t for t in alt if t not in neu]))[:8]
        return hand_geaendert.eintragen(eingaben, texte)

    def profil_gewechselt(self, p):
        """Profil einer Position aus dem STEP-Import in der Tabelle geändert (Patrick 25.10.2026: Winkel 33x30x6 auf
        60x40x6): Enden, Konturen und – bei Winkel/U/C aus einem größeren Profil – die Längsschnitte zwischen den
        Stegen 2 mm wie im Rohr-Editor neu rechnen und in die Position schreiben. Rechenweg = derselbe Kern wie
        Alternativen und „Was wäre wenn“ (alternativen_technik.technik_neu, C-2026-007 P7). Ergebnis: Text für die
        Meldung oder None (keine STEP-Werte, Profil unbekannt, Fehler)."""
        t = self.technik_neu(p, p)
        if t is None or not t["felder"]:
            return None
        self.technik_schreiben(p["id"], t)
        if t.get("text"):
            return t["text"]
        sk = next((h for h in t["hinweise"] if "Schenkel gekürzt" in h or "aus dem Rohr" in h), None)
        return f"Schneidweg für {p.get('profil_id')} neu gerechnet: {rechnen.zahl(t['schneidweg'], 1)} mm" + \
            (f" ({sk})" if sk else "") + "."

    def technik_neu(self, quelle, neu, messen=True):
        """Technische Felder der Ausführung neu (Profil/Werkstoff/Länge aus neu) aus der STEP-Messung von quelle
        (alternativen_technik.technik_neu, mit Neumessung von Winkel/U über den Messprozess). None: keine STEP-Werte,
        Profil unbekannt."""
        from . import alternativen_technik as at
        if not at.ist_step(quelle) or not at.profil_wirksam(neu, self.kopf, self.k):
            return None
        t = at.technik_neu(quelle, neu, self.kopf, self.k, self.tabellen,
                           messen=self._neu_messen_werte if messen else None)
        return t

    def technik_schreiben(self, position_id, t):
        """Ergebnis von technik_neu in die Position schreiben (Felder, 3D-Netz der Neumessung)."""
        for name, wert in t["felder"].items():
            self.db.position_aendern(position_id, name, wert)
        if t.get("netz"):
            self.db.netz_speichern(position_id, t["netz"])

    def _neu_messen_werte(self, p, e, profil):
        """Profilwechsel einer Position mit gemessenem Winkel/U (technik step_datei, schenkel_mess): größeres Profil
        gleicher Form -> virtuelles Bauteil mit Stegen messen, gezeichnetes Profil -> wie gezeichnet messen. Ergebnis
        dict(felder (Profilwechsel-Felder, technik, Stege), netz, text) oder None (keine Datei, nicht messbar).
        Schreibt nichts; gleiche STEP-Datei + Körper + Profil + Werkstoff + Stückzahl wird im Programmlauf nur einmal
        gemessen (Zwischenspeicher)."""
        mess = schneidweg._messprofil(e.get("schenkel_mess"))
        pfad = e.get("step_datei")
        if not mess or not profil or not pfad or not Path(pfad).is_file() or profil.get("form") != mess["form"]:
            return None
        try:
            datei = hashlib.sha256(Path(pfad).read_bytes()).hexdigest()
        except OSError:
            return None
        # Schlüssel = alle rechenrelevanten Eingaben (Copilot-Befund #856): STEP-Datei, Körper, Profil samt
        # Stammdaten, Werkstoff, Stückzahl, Maschine (Konturgrenzen), Gewinde, Stege
        schluessel = hashlib.sha256(json.dumps(
            [datei, str(e.get("step_koerper") or 1), profil, p.get("werkstoff_id"), p.get("stueck"),
             bool(e.get("stege_abtrennen")), e.get("schenkel_mess"), rechnen.maschine(self.kopf, self.k),
             self.tabellen.get("gewinde")], sort_keys=True, default=str).encode()).hexdigest()
        merker = self.__dict__.setdefault("_neu_gemessen", {})
        if schluessel in merker:
            return copy.deepcopy(merker[schluessel])
        m0 = dict(profilform=mess["form"], abm_a=mess["a"], abm_b=mess["b"], wandstaerke=mess["wand"],
                  laenge=e.get("l_step"))
        ziel = step.stege_ziel(m0, profil)
        gleich = not ziel and all(abs(float(profil.get(x) or 0) - y) <= step.TOL_MASS
                                  for x, y in (("a", max(mess["a"], mess["b"] or 0)), ("b", min(mess["a"], mess["b"] or 0))))
        if not ziel and not gleich:
            return None
        if ziel:
            zeilen = self._virtuell_messen(pfad, ziel)
        else:
            zeilen = self.step_messen([pfad])
        z = next((x for x in zeilen or () if str(x.get("koerper")) == str(e.get("step_koerper") or 1)), None)
        if z is None or (ziel and "stege=virtuell" not in (z.get("sicherheit") or "")):
            return None
        m = dict(z, _uebernehmen=True, _pfad=pfad, _profil=profil["profil_id"])
        if ziel:
            m["_mess_original"] = m0
        erg = step.uebernehmen([m], [], self.k, self.tabellen["gewinde"], rechnen.maschine(self.kopf, self.k),
                               p.get("werkstoff_id"), p.get("stueck"))
        if not erg["positionen"]:
            return None
        q = erg["positionen"][0]
        t_neu = schneidweg.lesen(q.get("technik"))
        if e.get("stege_abtrennen") and virtuell.ist_virtuell(t_neu):     # Wahl „Stege abtrennen“ bleibt
            q["technik"] = json.dumps(dict(t_neu, stege_abtrennen=True), ensure_ascii=False)
        felder = {name: q[name] for name in PROFILWECHSEL_FELDER + ("technik",) if name in q}
        zusatz = {}
        self._stege_eintragen(zusatz, dict(p, technik=q.get("technik")))
        felder.update(zusatz)
        out = dict(felder=felder, netz=q.get("_netz"), schneidweg=q.get("schneidweg"), datei_summe=datei,
                   text=(f"Schneidweg für {profil['profil_id']} neu gemessen: {rechnen.zahl(q['schneidweg'], 1)} mm"
                         + (" (Bauteil mit Stegen 2 mm)." if ziel else " (wie gezeichnet).")))
        merker[schluessel] = copy.deepcopy(out)
        return out

    def _radius_uebernehmen(self, p, eingaben):
        """Außenradius aus dem Rechner (eingaben['r_aussen']) als Radius des Angebots für Profil + Werkstoff speichern
        und die übrigen Positionen der Gruppe mit Eingaben des Rechners neu rechnen (Positionen ohne Eingaben rechnen
        die Schnittlänge ohnehin mit dem Radius des Angebots, gemessene STEP-Werte bleiben). Ergebnis: Anzahl der
        neu gerechneten Positionen."""
        r = eingaben.get("r_aussen")
        r = float(r) if isinstance(r, (int, float)) and not isinstance(r, bool) and r >= 0 else None
        pid, wst = p.get("profil_id"), p.get("werkstoff_id")
        if r == rechnen.radius_angebot(self.kopf, pid, wst) or (self.k.profile.get(pid) or {}).get("form") \
                not in opt.RADIUS_FORMEN:
            return 0
        radien = dict(self.kopf.get("radien") or {})
        radien[naht.gruppe_schluessel(pid, wst)] = r
        radien = {g: w for g, w in radien.items() if w is not None}
        self.db.radien_speichern(self.id, radien)
        self.kopf["radien"] = radien or None
        n = 0
        for q in self.positionen:
            if q["id"] == p["id"] or q.get("profil_id") != pid or q.get("werkstoff_id") != wst:
                continue
            e = schneidweg.lesen(q.get("technik"))
            if not q.get("technik") or e.get("quelle") != schneidweg.QUELLE:
                continue
            profil = rechnen.profil_im_angebot(self.k.profile[pid], self.kopf, pid, wst, self.k)
            grenzen = rechnen.kontur_regel(rechnen.maschine(self.kopf, self.k), rechnen.wand_schneiden(profil))
            erg = schneidweg.rechnen(e, profil, grenzen, gewinde_liste(self.tabellen),
                                     rechnen.maschine(self.kopf, self.k), laenge=q.get("laenge"))
            if erg["fehler"]:
                continue
            for name in ("schneidweg", "a_schnitt", "b_schnitt"):
                if name in erg["felder"]:
                    self.db.position_aendern(q["id"], name, erg["felder"][name])
            n += 1
        return n

    def _stege_eintragen(self, felder, p):
        """Zusatzarbeit 'Stege abtrennen' (virtuelles Bauteil) nach technik stege_abtrennen in felder['zusatz']
        eintragen bzw. wieder herausnehmen (nur Einträge aus dem Schneidweg-Rechner)."""
        an = bool(virtuell.technik_lesen(p).get("stege_abtrennen"))
        alt = p.get("zusatz") or None
        if not an and virtuell.ZUSATZ_STEGE not in str(alt or ""):
            return
        zu, fehlt = virtuell.zusatz_eintragen(alt, an, self.tabellen.get("zusatzarbeiten") or [], schneidweg.QUELLE)
        if zu != alt:
            felder["zusatz"] = zu
        if fehlt:
            self.f.meldung(f"Zusatzarbeit '{virtuell.ZUSATZ_STEGE}' fehlt in den Stammdaten.", fehler=True)

    def muster_umschalten(self, zeilen=None, an=None):
        """Markierte Positionen als Musterteil kennzeichnen (an=True) oder wieder als Serienteil (False); None =
        umschalten nach der ersten Zeile. Ein Satz wird immer ganz umgeschaltet. Musterteile stehen mit 0 € im
        Angebot, ihre Kosten gehen auf die Serie (Patrick 28.10.2026). Ergebnis: Zahl geänderter Positionen."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return 0
        zeilen = [r for r in (zeilen if zeilen is not None else self._markierte_zeilen()) if r < len(self.positionen)]
        if not zeilen:
            self.f.meldung("Bitte zuerst die Position(en) markieren.", fehler=True)
            return 0
        saetze = {self.positionen[r].get("satz") for r in zeilen if self.positionen[r].get("satz")}
        zeilen = sorted(set(zeilen) | {r for r, q in enumerate(self.positionen) if q.get("satz") in saetze})
        if an is None:
            an = not ist_muster(self.positionen[zeilen[0]])
        n = 0
        for r in zeilen:
            p = self.positionen[r]
            if ist_muster(p) != an:
                self.db.position_aendern(p["id"], "muster", muster_haken.wert(an))
                n += 1
        if n:
            self.neu_laden()
            self.f.meldung(f"{n} Position(en) " + ("als Muster gekennzeichnet: 0 € im Angebot, Kosten auf die Serie."
                                                   if an else "wieder als Serienteil gerechnet."))
        return n

    def geometrie_umschalten(self, zeilen=None, an=None):
        """Plan PROfirst I3: markierte Positionen als „geprüft“ (an=True) oder „nur kalkuliert“ (False) kennzeichnen;
        None = umschalten nach der ersten Zeile. Nur kalkulierte Positionen bekommen in der Übergabe an CAM keine
        STEP-Datei. Ergebnis: Zahl geänderter Positionen."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return 0
        zeilen = [r for r in (zeilen if zeilen is not None else self._markierte_zeilen()) if r < len(self.positionen)]
        if not zeilen:
            self.f.meldung("Bitte zuerst die Position(en) markieren.", fehler=True)
            return 0
        neu = geometrie.umschalten(self.positionen[zeilen[0]], an)
        n = 0
        for r in zeilen:
            p = self.positionen[r]
            if geometrie.wert(p) != neu:
                self.db.position_aendern(p["id"], "geometrie", neu)
                n += 1
        if n:
            self.neu_laden()
            self.f.meldung(f"{n} Position(en) " + ("als geprüft markiert: die Übergabe an CAM baut ihre STEP-Datei."
                                                   if neu == geometrie.GEPRUEFT else
                                                   "als nur kalkuliert markiert: keine STEP-Datei für das CAM."))
        return n

    def wenden_umschalten(self, zeilen=None, an=None):
        """Plan PROfirst H4: markierte Positionen „nicht wenden“ (an=False: Sichtseite, Folie, Schliff) oder wieder
        „Wenden erlaubt“ (True, Feld leer); None = umschalten nach der ersten Zeile. Ein Satz wird ganz umgeschaltet.
        Ergebnis: Zahl geänderter Positionen."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return 0
        zeilen = [r for r in (zeilen if zeilen is not None else self._markierte_zeilen()) if r < len(self.positionen)]
        if not zeilen:
            self.f.meldung("Bitte zuerst die Position(en) markieren.", fehler=True)
            return 0
        saetze = {self.positionen[r].get("satz") for r in zeilen if self.positionen[r].get("satz")}
        zeilen = sorted(set(zeilen) | {r for r, q in enumerate(self.positionen) if q.get("satz") in saetze})
        if an is None:
            an = not wenden_erlaubt(self.positionen[zeilen[0]])
        n = 0
        for r in zeilen:
            p = self.positionen[r]
            if wenden_erlaubt(p) != an:
                self.db.position_aendern(p["id"], "wenden", None if an else "nein")
                n += 1
        if n:
            self.neu_laden()
            self.f.meldung(f"{n} Position(en) " + ("dürfen wieder gewendet werden." if an else
                                                   "nicht wenden (Sichtseite, Folie oder Schliff)."))
        return n

    def stege_abtrennen(self, zeilen=None, an=None):
        """Virtuelles Bauteil (Winkel aus größerem Profil, offenes Rohr): Stege 2 mm an den Enden abtrennen (an=True,
        Zusatzarbeit, Gewicht wie gezeichnet) oder am Teil lassen (False); None = umschalten nach der ersten Zeile.
        Ergebnis: Zahl geänderter Positionen."""
        if zeilen is None:
            zeilen = self._markierte_zeilen()
        ziele = [(r, virtuell.technik_lesen(self.positionen[r])) for r in zeilen if r < len(self.positionen)]
        ziele = [(r, e) for r, e in ziele if e]
        if not ziele:
            self.f.meldung("Keine Position mit virtuellem Bauteil (Stege 2 mm) markiert.", fehler=True)
            return 0
        if an is None:
            an = not ziele[0][1].get("stege_abtrennen")
        n = 0
        for r, e in ziele:
            if bool(e.get("stege_abtrennen")) == an:
                continue
            p = self.positionen[r]
            e = dict(e)
            if an:
                e["stege_abtrennen"] = True
            else:
                e.pop("stege_abtrennen", None)
            felder = dict(technik=json.dumps(e, ensure_ascii=False))
            self._stege_eintragen(felder, dict(p, **felder))
            for name, wert in felder.items():
                self.db.position_aendern(p["id"], name, wert)
            n += 1
        if n:
            self.neu_laden()
            self.f.meldung(f"{n} Position(en): Stege {'werden abgetrennt (Nacharbeit)' if an else 'bleiben am Teil'}.")
        return n

    def virtuell_erzeugen(self, p, ordner):
        """Körper des virtuellen Bauteils der Position p (Teil mit Stegen bzw. Ringen, so wird gelasert) als STEP
        in Dateilage: die Kundendatei wird mit STEP-Import.exe --virtuell neu gemessen (je Datei und Zielprofil
        einmal, Unterordner von ordner). Ergebnis: Pfad oder None (Datei fehlt, Messung ohne Stege)."""
        import hashlib
        e = virtuell.technik_lesen(p)
        datei = e.get("step_datei")
        if not e or not datei or not Path(datei).is_file():
            return None
        befehl = step.messprogramm(self.f.programmordner)
        if befehl is None:
            return None
        ziel_stege = None
        if e.get("stege_virtuell"):
            pr = self.k.profile.get(p.get("profil_id")) or {}
            ziel_stege = "|".join([str(pr.get("form") or ""), f"{float(pr.get('a') or 0):g}",
                                   f"{float(pr.get('b') or pr.get('a') or 0):g}", f"{float(pr.get('wand') or 0):g}"])
        unter = Path(ordner) / hashlib.sha1(f"{datei}|{ziel_stege}".encode("utf-8")).hexdigest()[:16]
        if not unter.is_dir():
            ausgabe = unter / "messwerte.txt"
            unter.mkdir(parents=True)
            self._messen(befehl + [str(datei), "--ausgabe", str(ausgabe), "--virtuell", str(unter / "virtuell"),
                                   "--flachstahl-bis", str(self.flach_bis())]
                         + (["--stege", ziel_stege] if ziel_stege else [])
                         + step_einstellungen.mess_argumente(self.db), 1, ausgabe)
        quelle = unter / "virtuell" / f"k{int(e.get('step_koerper') or 1)}.step"
        return quelle if quelle.is_file() else None

    def virtuell_step_speichern(self, zeile=None, pfad=None):
        """Virtuelles Bauteil (so wird gelasert: Teil mit Stegen bzw. Ringen) als STEP: die Kundendatei wird mit
        STEP-Import.exe --virtuell neu gemessen, der Körper unverändert in Dateilage geschrieben. Ohne pfad:
        Dateidialog. Ergebnis: Pfad oder None."""
        if zeile is None:           # die erste markierte virtuelle Position (das Menü zeigt den Eintrag, wenn eine es ist)
            zeilen = self._markierte_zeilen()
            zeile = next((z for z in zeilen if z < len(self.positionen) and virtuell.technik_lesen(self.positionen[z])),
                         zeilen[0] if zeilen else None)
        if zeile is None or zeile >= len(self.positionen):
            return None
        p = self.positionen[zeile]
        e = virtuell.technik_lesen(p)
        datei = e.get("step_datei")
        if not e or not datei or not Path(datei).is_file():
            self.f.meldung("Virtuelles Bauteil: STEP-Datei der Position nicht gefunden (nur für Teile aus dem "
                           "STEP-Import mit Stegen).", fehler=True)
            return None
        if step.messprogramm(self.f.programmordner) is None:
            self.f.meldung("STEP-Messprogramm nicht gefunden.", fehler=True)
            return None
        if pfad is None:
            name = f"Pos {p.get('pos') or ''} {p.get('artikel') or ''} virtuell".strip()
            vorschlag = self._ziel(name, ".step") if hasattr(self, "_ziel") else name + ".step"
            pfad, _ = QFileDialog.getSaveFileName(self, "Virtuelles Bauteil als STEP", str(vorschlag),
                                                  "STEP-Dateien (*.step *.stp)")
            if not pfad:
                return None
        with tempfile.TemporaryDirectory() as tmp:
            quelle = self.virtuell_erzeugen(p, tmp)
            if quelle is None:
                self.f.meldung("Virtuelles Bauteil konnte nicht erzeugt werden (Messung ohne Stege, z. B. Enden "
                               "nicht eben).", fehler=True)
                return None
            shutil.copyfile(quelle, pfad)
        self.f.meldung(f"Virtuelles Bauteil gespeichert: {pfad}")
        return pfad

    def _knicken_eintragen(self, felder, p, erg):
        """Zusatzarbeit Knicken mit der Zahl der V-Ausschnitte (Knickrahmen) in felder['zusatz'] eintragen bzw. wieder
        herausnehmen (nur Einträge aus dem Schneidweg-Rechner)."""
        from . import knickrahmen
        n = erg.get("knicke") or 0
        alt = p.get("zusatz") or None
        if not n and knickrahmen.ZUSATZ_KNICKEN not in str(alt or ""):
            return
        zu, fehlt = knickrahmen.zusatz_eintragen(alt, n, self.tabellen.get("zusatzarbeiten") or [], schneidweg.QUELLE)
        if zu != alt:
            felder["zusatz"] = zu
        if fehlt:
            self.f.meldung(f"Zusatzarbeit '{knickrahmen.ZUSATZ_KNICKEN}' fehlt in den Stammdaten.", fehler=True)

    def schweissnaht(self, zeilen=None, werte=None, dialog=None, stange=None):
        """Schweißnaht der markierten Positionen wählen (Dialog mit Querschnitt). werte = dict der Nahtfelder setzt
        sie ohne Dialog, stange dazu die Nahtlage der Lieferstange ('' = aus den Teilen, None = unverändert);
        dialog(d) bedient den Dialog statt exec (Tests, Bildschirmfotos). Ergebnis: True = gespeichert."""
        if zeilen is None:
            zeilen = sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()})
        zeilen = [z for z in zeilen if not kein_laserteil(self.positionen[z])]
        if not zeilen:
            self.f.meldung("Bitte zuerst die Rohrlaserteil-Position(en) markieren.", fehler=True)
            return False
        p = self.positionen[zeilen[0]]
        eigene = False          # Nahtwinkel je Position behalten (mehrere Positionen, Winkel nicht geändert)
        if werte is None:
            winkel = {(q.get("naht_winkel"), q.get("querschnitt_lage")) for q in (self.positionen[z] for z in zeilen)
                      if naht.vorgabe(q) == naht.FEST}
            d = NahtDialog(self, p, self.k.profile.get(p.get("profil_id")), len(zeilen),
                           naht.stange_eingetragen(self.kopf, p.get("profil_id"), p.get("werkstoff_id")),
                           unterschiedlich=len(winkel) > 1)
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
                return False
            werte = d.werte()
            eigene = d.unterschiedlich and not d.winkel_geaendert
            if werte.get("naht_vorgabe") == naht.FEST and naht.form_von(d.profil) == "Rechteckrohr":
                stange = d.stange_wert() or ""       # "" = aus den Teilen (Eintrag löschen)
        if stange is not None:      # Nahtlage der Lieferstange gilt für die Rechteckrohr-Gruppen der Positionen
            self.naht_stange_setzen({(q.get("profil_id"), q.get("werkstoff_id")) for q in
                                     (self.positionen[z] for z in zeilen)
                                     if naht.form_von(self.k.profile.get(q.get("profil_id"))) == "Rechteckrohr"},
                                    stange or None, laden=False)
        for z in zeilen:
            q = self.positionen[z]
            for name, wert in self._naht_fuer(q, werte, eigene).items():
                if q.get(name) != wert:
                    self.db.position_aendern(q["id"], name, wert)
        self.f.meldung(f"Schweißnaht für {len(zeilen)} Position(en) gespeichert.")
        self.neu_laden()
        return True

    def _naht_fuer(self, q, werte, eigene=False):
        """Nahtfelder für Position q, wenn werte (aus dem Dialog der ersten markierten Position) für mehrere Positionen
        gelten (29.10.2026): eigene = Winkel und Lage einer Position mit fester Naht bleiben unverändert; sonst gibt
        es die Querschnittslage nur bei Rechteckrohr, und bei Quadrat- und Rechteckrohr liegt die Naht auf einer
        Seitenmitte (0°, 90°, 180°, 270°), auch wenn der Winkel von einem Rundrohr kommt."""
        w = dict(werte)
        if w.get("naht_vorgabe") != naht.FEST:
            return w
        if eigene and naht.vorgabe(q) == naht.FEST and q.get("naht_winkel") is not None:
            return dict(w, naht_winkel=q.get("naht_winkel"), querschnitt_lage=q.get("querschnitt_lage"))
        profil = self.k.profile.get(q.get("profil_id"))
        form = naht.form_von(profil)
        if form != "Rechteckrohr":
            w["querschnitt_lage"] = None
        if form in ("Quadratrohr", "Rechteckrohr") and w.get("naht_winkel") is not None:
            mitte = naht.wirksamer_winkel(profil, w["naht_winkel"])
            w["naht_winkel"] = mitte if mitte is not None else naht.normieren(round(
                naht.normieren(w["naht_winkel"]) / 90) * 90)
        return w

    def naht_stange_setzen(self, gruppen, wert, laden=True):
        """Nahtlage der Lieferstange (Breitseite/Schmalseite, None = aus den Teilen) für Gruppen {(Profil, Werkstoff)}
        im Angebot speichern."""
        wahl = dict(self.kopf.get("naht_stangen") or {})
        for profil, werkstoff in gruppen:
            wahl[naht.gruppe_schluessel(profil, werkstoff)] = wert
        self.db.naht_stangen_speichern(self.id, wahl)
        self.kopf["naht_stangen"] = {s: w for s, w in wahl.items() if w} or None
        if laden:
            self.neu_laden()

    def zukaufteile(self, zeilen=None, werte=None, dialog=None):
        """Zukaufteile der markierten Positionen wählen (Dialog). werte = JSON (oder None) setzt sie ohne Dialog;
        dialog(d) bedient den Dialog statt exec (Tests, Bildschirmfotos). Ergebnis: True = gespeichert."""
        if zeilen is None:
            zeilen, satz = self._zusatz_zeilen()
        if not zeilen:
            self.f.meldung("Bitte zuerst die Position(en) markieren.", fehler=True)
            return False
        if werte is None:
            d = ZukaufDialog(self, self.db, self.positionen[zeilen[0]], len(zeilen))
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
                return False
            werte = d.ergebnis
        for r in zeilen:
            self.db.position_aendern(self.positionen[r]["id"], "zukauf", werte)
        self.f.meldung(f"Zukaufteile für {len(zeilen)} Position(en) gespeichert.")
        self.neu_laden()
        return True

    def zukauf_schnell(self, zeilen=None, dialog=None, blech=True):
        """Neue Zukaufartikel schnell anlegen (z. B. Bleche): jeder wird eine eigene Position der Art Zukaufteil.
        Die Menge bezieht sich auf die erste markierte Position: 'je Satz' = gleicher Satz mit Menge als Stück je
        Satz, 'je Teil' = Menge × Stückzahl der markierten Position; ohne Markierung ist sie die Stückzahl.
        dialog(d) bedient den Dialog statt exec (Tests). Ergebnis: Anzahl neuer Positionen."""
        if zeilen is None:
            zeilen = sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()})
        bezug = self.positionen[zeilen[0]] if zeilen else None
        satz = str((bezug or {}).get("satz") or "").strip()
        if bezug is None:
            hinweis = "Jeder Artikel wird eine eigene Position (Zukaufteil) mit dieser Stückzahl."
        else:
            hinweis = (f"Jeder Artikel wird eine eigene Position (Zukaufteil). Bezug Pos. {bezug.get('pos') or ''}: "
                       + (f"je Satz = Stück je Satz {satz}, " if satz else "")
                       + "je Teil = Menge × Stückzahl dieser Position.")
        d = SchnellDialog(self, self.db, bool(satz), ganz=True, hinweis=hinweis, ohne_je=bezug is None, blech=blech)
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.ergebnis:
            return 0
        nr = int(max((p["pos"] for p in self.positionen if isinstance(p.get("pos"), (int, float))), default=0))
        for x in d.ergebnis:
            nr += 10
            menge = int(x["menge"])
            liste = [dict(artikel_id=x["artikel_id"], menge=1, stand=self.db.zukauf_stand(x["artikel_id"]))] \
                if x.get("artikel_id") is not None else [x["eintrag"]]      # ohne Artikelstamm (12.11.2026, F5)
            p = dict(pos=nr, art=ZUKAUFTEIL, artikel=x["artikelnr"] or x["bezeichnung"], bezeichnung=x["bezeichnung"],
                     zukauf=json.dumps(liste, ensure_ascii=False), **(x.get("position") or {}))
            if bezug is None:
                p["stueck"] = menge
            elif x["je"] == zukauf.JE_SATZ and satz:
                saetze = zukauf.bezugsmenge(dict(je=zukauf.JE_SATZ), bezug)
                p.update(satz=bezug.get("satz"), je_satz=menge, stueck=round(saetze * menge) or None)
            else:
                s = bezug.get("stueck")
                p["stueck"] = round(s * menge) if isinstance(s, (int, float)) and s > 0 else None
            self.db.position_neu(self.id, p)
        self.f.meldung(f"{len(d.ergebnis)} Zukaufartikel übernommen, je als eigene Position (Zukaufteil).")
        self.neu_laden()
        return len(d.ergebnis)

    def zukauf_ek(self, zeilen=None, preise=None, dialog=None):
        """Einkaufspreise der Zukaufteile im Angebot eintragen (z. B. Bleche aus dem STEP-Import ohne EK): markierte
        Positionen, ohne Markierung alle Zukaufteile ohne EK. Der Preis wird im Artikel beim Lieferanten des
        Preisstands (sonst zukauf.BLECH_LIEFERANT) als Staffelzeile 'ab Stückzahl der Position' gespeichert und die
        Position bekommt den neuen Preisstand. preise = [Preis je Zeile oder None] statt Dialog; dialog(d) bedient den
        Dialog statt exec (Tests). Ergebnis: Anzahl eingetragener Preise."""
        if not ek_anzeige.pruefen(self, self.db):
            return 0
        if zeilen is None:
            zeilen = sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()})
        liste = zukauf_ek.zeilen([(r, self.positionen[r]) for r in (zeilen or range(len(self.positionen)))],
                                 nur_fehlend=not zeilen)
        if not liste:
            self.f.meldung("Keine Zukaufteile ohne EK gefunden." if not zeilen
                           else "Die markierten Positionen haben keine Zukaufteile.", fehler=True)
            return 0
        if preise is None:
            d = zukauf_ek.EkDialog(self, liste)
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
                return 0
            paare = d.ergebnis
        else:
            paare = [(z, w) for z, w in zip(liste, preise) if w]
        nummer = self.kopf.get("nummer") or ""
        geaendert = {}
        for z, preis in paare:
            menge = float(z["menge"])
            menge = int(menge) if menge.is_integer() else menge
            p = self.positionen[z["zeile"]]
            liste_p = geaendert.setdefault(z["zeile"], zukauf.json_liste(p.get("zukauf")))
            if z["artikel_id"] is None:          # ohne Artikelstamm: EK nur in der Position (12.11.2026)
                zukauf.stand_setzen(liste_p[z["nr"]], "ek", preis)
                continue
            lief = z["lieferant"] or zukauf.BLECH_LIEFERANT["Blechteile"]
            self._zukauf_ek(liste_p[z["nr"]], preis, lief, ab=menge,       # ohne zentrale Verwaltung: nur Position
                            bemerkung=f"EK aus Angebot {nummer} (ab {menge} St)".replace("  ", " "))
        for r, liste_p in geaendert.items():
            self.db.position_aendern(self.positionen[r]["id"], "zukauf", json.dumps(liste_p, ensure_ascii=False))
        self.f.meldung(f"EK für {len(paare)} Zukaufteil(e) eingetragen" + (
            " (Stammartikel im Artikel gespeichert)." if funktionen.zukauf_stamm(self.db) else " (nur in diesem Angebot)."))
        self.neu_laden()
        return len(paare)

    # -------------------------------------------------------------- Rückgängig, Einfügen (Tastenkürzel)
    def fertigstellen(self, dialog=None, ausfuehren=None):
        """Ausgaben → „Fertigstellen …“ (Paket D, E1): angebot_automatik.fertigstellen."""
        from . import angebot_automatik
        return angebot_automatik.fertigstellen(self, dialog, ausfuehren)

    def nachtraege_melden(self):
        """Offenen Nachtrag des Kunden (nachtrag.py) als gelbe Leiste zeigen. Ergebnis: (Index, Eintrag) oder None."""
        from . import nachtrag
        try:
            offen = [] if self.fremd() else nachtrag.offene(self.db, self.id)
        except Exception:
            offen = []
        self.nachtrag_leiste.setVisible(bool(offen))
        if not offen:
            return None
        i, e = offen[0]
        self.nachtrag_text.setText(f"<b>Nachtrag des Kunden</b> ({e.get('betreff') or ''}): {nachtrag.text(e)}"
                                   + (f" – noch {len(offen) - 1} weiterer" if len(offen) > 1 else ""))
        return i, e

    def nachtrag_entscheiden(self, uebernehmen):
        """Ältesten offenen Nachtrag übernehmen (ins Angebot, mit Rückgängig) oder ablehnen."""
        from . import nachtrag
        offen = nachtrag.offene(self.db, self.id)
        if not offen or self.db.nur_lesen:
            return None
        i, e = offen[0]
        if uebernehmen:
            self.verlauf.merken()
            n = nachtrag.anwenden(self.db, self.id, e)
            nachtrag.status_setzen(self.db, self.id, i, nachtrag.UEBERNOMMEN)
            self.neu_laden()
            self.rueckgaengig_anbieten(f"Nachtrag übernommen: {nachtrag.text(e)} ({n} Änderung(en)).")
        else:
            nachtrag.status_setzen(self.db, self.id, i, nachtrag.ABGELEHNT)
            self.f.meldung("Nachtrag abgelehnt; das Angebot bleibt, wie es ist.")
        self.nachtraege_melden()
        return True

    def rueckgaengig_anbieten(self, text, bericht=None):
        """Meldung nach einer Änderung ohne Rückfrage (Plan Bedienung B2) mit Knopf „Rückgängig“. Der Knopf nimmt
        nur genau diese Änderung zurück: kam inzwischen eine weitere dazu, verweist er auf Strg+Z."""
        self.verlauf.merken()
        stand = self.verlauf.stand

        def zurueck():
            self.verlauf.merken()
            if self.verlauf.stand is not stand or not self.verlauf.zurueck:
                self.f.meldung("Inzwischen wurde weiter geändert: bitte Bearbeiten → Rückgängig (Strg+Z) nutzen.",
                               fehler=True)
                return None
            return self.rueckgaengig()
        self.f.meldung(text, aktion=("Rückgängig", zurueck), bericht=bericht)
        return zurueck

    def rueckgaengig(self):
        return self._verlauf_schritt(self.verlauf.rueckgaengig, "Rückgängig", "Nichts mehr rückgängig zu machen.")

    def wiederholen(self):
        return self._verlauf_schritt(self.verlauf.wiederholen, "Wiederholt", "Nichts zu wiederholen.")

    def _verlauf_schritt(self, schritt, wort, nichts):
        was = schritt()
        if was is None:
            self.f.meldung(nichts, fehler=True)
            return None
        aktuell = self.pos_ansicht.currentIndex()
        self.pos_modell.bilder.clear()
        self.neu_laden()
        if aktuell.isValid() and aktuell.row() < self.pos_modell.rowCount():
            self.pos_ansicht.setCurrentIndex(self.pos_modell.index(aktuell.row(), aktuell.column()))
        self.f.meldung(f"{wort}: {was}")
        return was

    def _gesammelt(self, aendern):
        """Mehrere Zellen ändern, einmal neu rechnen, ein Schritt für Rückgängig."""
        self.verlauf.pause += 1
        self.pos_modell.blockSignals(True)
        try:
            n = aendern(self.pos_ansicht)
        finally:
            self.pos_modell.blockSignals(False)
            self.verlauf.pause -= 1
        if n:
            self.neu_laden()
        self.f.meldung(f"{n} Zelle(n) geändert." if n else "Keine bearbeitbare Zelle.", fehler=not n)
        return n

    def _einfuegen(self, text=None):
        if QApplication.focusWidget() is not self.pos_ansicht and text is None:
            return False                        # andere Tabelle: allgemeines Einfügen im Hauptfenster
        return self._gesammelt(lambda v: tastatur.einfuegen(v, text))

    def _ausschneiden(self):
        if QApplication.focusWidget() is not self.pos_ansicht:
            return False
        tastatur.kopieren(self.pos_ansicht)
        return self._gesammelt(tastatur.leeren)

    def stueck_aendern(self, zeilen=None, faktor=None, wert=None, dialog=None):
        """Stückzahl der markierten Positionen (ohne Markierung: aller aktiven) × Faktor oder = Wert setzen (Plan
        Arbeitsabläufe W4), ein Schritt für Rückgängig. Ohne faktor und wert fragt ein Dialog; dialog(d) bedient ihn
        statt exec (Tests). Ergebnis: Anzahl geänderter Positionen oder None (abgebrochen)."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return None
        if zeilen is None:
            zeilen = sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()})
        alle = not zeilen
        if alle:
            zeilen = [r for r, p in enumerate(self.positionen) if position_aktiv(p)]
        if not zeilen:
            self.f.meldung("Das Angebot hat noch keine Positionen.", fehler=True)
            return None
        if faktor is None and wert is None:
            from .mengen_dialog import StueckDialog
            d = StueckDialog(self, len(zeilen), alle)
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
                return None
            faktor, wert = d.faktor, d.wert
        from .mengen_dialog import neue_stueckzahl
        n = 0
        for r in zeilen:
            p = self.positionen[r]
            neu = neue_stueckzahl(p.get("stueck"), faktor, wert)
            if neu is not None and neu != p.get("stueck"):
                self.db.position_aendern(p["id"], "stueck", neu)
                n += 1
        if n:
            self.neu_laden()
        self.f.meldung(f"Stückzahl in {n} Position(en) geändert." if n else "Keine Stückzahl geändert.", fehler=not n)
        return n

    # -------------------------------------------------------------- Sätze (Patrick 31.10.2026)
    def satz_nachziehen(self, p, feld, wert):
        """Nach einer Eingabe in Stückzahl bzw. Stück je Satz einer Satzposition p (Stand vor der Eingabe): Stück je
        Satz bzw. Stückzahl ziehen mit (satz_menge). Ergebnis: Hinweis für die Meldung oder None."""
        from . import satz_menge
        if feld == "stueck":
            aend, hinweis = satz_menge.stueck_geaendert(p, self.positionen, wert)
        else:
            aend, hinweis = satz_menge.je_satz_geaendert(p, self.positionen, wert)
        for pid, f, w in aend:
            self.db.position_aendern(pid, f, w)
        return hinweis

    def saetze_anwenden(self, satz, n, je=None, kosten=None):
        """n Sätze (und Stück je Satz je = {Positions-ID: Wert}) in die Positionen des Satzes schreiben, ohne neu zu
        laden; kosten {Art: € je Satz} legt die Zukaufkosten je Satz auf die Teile um (satz_kosten.py). Ergebnis:
        Anzahl geänderter Positionen."""
        from . import satz_kosten, satz_menge
        aend = satz_menge.saetze_setzen(self.positionen, satz, n, je)
        if kosten:
            aend = list(aend) + satz_kosten.verteilen(self.positionen, satz, kosten, je)
        for pid, f, w in aend:
            self.db.position_aendern(pid, f, w)
        return len({pid for pid, _, _ in aend})

    def einkauf_anwenden(self, kosten, satz=None, bg=None):
        """Einkauf je Satz bzw. je Baugruppe (Patrick 07.11.2026) aus Satz in 3D und dem Baugruppen-Editor auf die
        Teile umlegen (satz_kosten.py), nach dem Speichern der übrigen Änderungen. Ergebnis: Hinweise für die
        Meldung."""
        from . import satz_kosten
        if not kosten or not (satz or bg):
            return []
        aend = satz_kosten.verteilen(self.positionen, satz, kosten, bg=bg)
        for pid, f, w in aend:
            self.db.position_aendern(pid, f, w)
        if not aend:
            return []
        self.neu_laden()
        wer = "Baugruppe" if bg else "Satz"
        return [f"Einkauf je {wer} auf {len(aend)} Position(en) umgelegt."]

    def satz_bearbeiten(self, zeile=None, satz=None, dialog=None):
        """Fenster „Satz bearbeiten“ (satz_dialog.py) für den Satz der Zeile: Anzahl Sätze und Stück je Satz, die
        Stückzahlen folgen; ein Schritt für Rückgängig. dialog(d) bedient das Fenster statt exec (Tests).
        Ergebnis: True = gespeichert."""
        from . import satz_menge
        from .satz_dialog import SatzDialog
        if satz is None:
            if zeile is None:
                zeilen = self._markierte_zeilen()
                zeile = zeilen[0] if zeilen else None
            p = self.positionen[zeile] if zeile is not None and 0 <= zeile < len(self.positionen) else None
            satz = satz_menge.name(p)
        if not satz or not satz_menge.satz_positionen(self.positionen, satz):
            r = zeile if zeile is not None else -1
            if 0 <= r < len(self.positionen) and baugruppe.zuordnung(self.positionen[r])[0]:
                return self.baugruppe_bearbeiten([r], dialog=dialog)    # Schweißbaugruppe: Anzahl Baugruppen dort
            self.f.meldung("Satz bearbeiten: Bitte eine Position markieren, die in einem Satz steht (Spalte Satz).",
                           fehler=True)
            return False
        d = SatzDialog(self, satz, self.positionen, nur_lesen=bool(self.fremd() or self.db.nur_lesen))
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or d.saetze is None:
            return False
        n = self.saetze_anwenden(satz, d.saetze, d.je, d.kosten)
        if n:
            self.neu_laden()
        self.f.meldung(f"Satz {satz}: {d.saetze} {'Satz' if d.saetze == 1 else 'Sätze'}, {n} Position(en) geändert."
                       if n else f"Satz {satz}: nichts geändert.")
        self._nach_editor_umwandeln(d, satz=satz)
        return True

    # -------------------------------------------------------------- Einzelteile ↔ Satz ↔ Schweißbaugruppe (06.11.2026)
    def _umwandeln_gesperrt(self):
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return True
        return False

    def _satz_der_zeile(self, zeile=None):
        if zeile is None:
            zeilen = self._markierte_zeilen()
            zeile = zeilen[0] if zeilen else None
        p = self.positionen[zeile] if zeile is not None and 0 <= zeile < len(self.positionen) else None
        return satz_menge.name(p)

    def _nach_editor_umwandeln(self, d, satz=None, bg_pid=None):
        """Knopf „In … umwandeln“ bzw. „… auflösen“ eines Editors (umwandeln_dialog.knoepfe_einbauen): nach dem
        Speichern umwandeln. Den Editor der neuen Baugruppe bedient self.umwandeln_folge (Tests), sonst exec."""
        ziel = getattr(d, "umwandeln", None)
        if not ziel:
            return None
        if bg_pid is not None:
            r = next((i for i, q in enumerate(self.positionen) if q.get("id") == bg_pid), None)
            satz = self.bg_zu_satz([r]) if r is not None else None
            if ziel == "auf" and satz:
                self.satz_aufloesen(satz=satz)
            return satz
        if ziel == "bg":
            return self.satz_zu_bg(satz=satz, dialog=getattr(self, "umwandeln_folge", None))
        return self.satz_aufloesen(satz=satz)

    def als_satz(self, zeilen=None, name=None, saetze=None, dialog=None):
        """Markierte Einzelteile zu einem Satz zusammenfassen (umwandeln.satz_bilden, F1a): Fenster mit Name und
        Anzahl Sätze (name/saetze setzen sie ohne Fenster); Stückzahlen bleiben. Ergebnis: Satzname oder None."""
        from .umwandeln_dialog import SatzBildenDialog
        if self._umwandeln_gesperrt():
            return None
        zeilen = self._markierte_zeilen() if zeilen is None else sorted(set(zeilen))
        if name is None or saetze is None:
            d = SatzBildenDialog(self, self.positionen, zeilen)
            if name is not None:
                d.name_feld.setText(name)
            if saetze is not None:
                d.saetze_feld.setValue(int(saetze))
            if (dialog(d) if dialog else d.exec()) != QDialog.Accepted or not d.name:
                return None
            name, saetze = d.name, d.saetze
        fehler = umwandeln.satz_bilden_pruefen(self.positionen, zeilen, name, saetze)
        if fehler:
            self.f.meldung(fehler, fehler=True)
            return None
        for pid, feld, wert in umwandeln.satz_bilden(self.positionen, zeilen, name, saetze):
            self.db.position_aendern(pid, feld, wert)
        self.neu_laden()
        self.rueckgaengig_anbieten(f"Satz {name}: {len(zeilen)} Position(en), {int(saetze)} "
                                   f"{'Satz' if int(saetze) == 1 else 'Sätze'}. Stückzahlen unverändert.")
        return name

    def satz_aufloesen(self, zeile=None, satz=None):
        """Satz der Zeile in Einzelteile auflösen (F4a): Satz und Stück je Satz leer, Gesamtstückzahl bleibt.
        Ergebnis: Anzahl geänderter Positionen."""
        if self._umwandeln_gesperrt():
            return 0
        satz = satz or self._satz_der_zeile(zeile)
        aend = umwandeln.satz_aufloesen(self.positionen, satz)
        if not aend:
            self.f.meldung("Satz auflösen: Bitte eine Position markieren, die in einem Satz steht (Spalte Satz). "
                           "Eine Schweißbaugruppe zuerst mit „Schweißbaugruppe → Satz“ umwandeln.", fehler=True)
            return 0
        for pid, feld, wert in aend:
            self.db.position_aendern(pid, feld, wert)
        n = len({pid for pid, _, _ in aend})
        self.neu_laden()
        h = umwandeln.staffeln_hinweis(self.db.staffeln(self.id), satz)
        self.rueckgaengig_anbieten(f"Satz {satz} aufgelöst: {n} Einzelteil(e), Stückzahlen unverändert."
                                   + (f" {h}" if h else ""))
        return n

    def bg_zu_satz(self, zeilen=None):
        """Schweißbaugruppe der Zeile (oder eines ihrer Teile) in einen Satz umwandeln (F2a, F3a): Position der
        Baugruppe weg, Teile mit dem Baugruppennamen als Satz; die Baugruppe wird am Satz gemerkt. Ergebnis: Satz."""
        if self._umwandeln_gesperrt():
            return None
        zeilen = self._markierte_zeilen() if zeilen is None else list(zeilen)
        bg_id = umwandeln.bg_von_zeile(self.positionen, zeilen[0]) if zeilen else None
        if not bg_id:
            self.f.meldung("Bitte eine Schweißbaugruppe oder eines ihrer Teile markieren.", fehler=True)
            return None
        alt = self.db.satz_daten(self.id)
        i = baugruppe.baugruppen(self.positionen)[bg_id][0]
        e = umwandeln.bg_zu_satz(self.positionen, bg_id, alt.get(baugruppe.name(self.positionen[i])))
        for pid, feld, wert in e["aenderungen"]:
            self.db.position_aendern(pid, feld, wert)
        self.db.satz_daten_speichern(self.id, e["satz"], e["daten"])
        self.db.positionen_loeschen(e["loeschen"])
        self.neu_laden()
        n = len(satz_menge.satz_positionen(self.positionen, e["satz"]))
        self.rueckgaengig_anbieten(f"Schweißbaugruppe {e['satz']} ist jetzt ein Satz mit {n} Position(en). Nähte, "
                                   "Arbeitsgänge und Vorrichtungen sind gemerkt: „Satz → Schweißbaugruppe“ setzt sie "
                                   "wieder ein.")
        return e["satz"]

    def satz_zu_bg(self, zeile=None, satz=None, dialog=None):
        """Satz der Zeile in eine Schweißbaugruppe umwandeln: Editor mit allen Teilen des Satzes, Anzahl
        Baugruppen = Anzahl Sätze, gemerkter Stand wieder eingesetzt. dialog(d) bedient den Editor (Tests).
        Ergebnis: True = angelegt."""
        if self._umwandeln_gesperrt():
            return False
        satz = satz or self._satz_der_zeile(zeile)
        fehler = umwandeln.satz_zu_bg_pruefen(self.positionen, satz)
        if fehler:
            self.f.meldung(fehler, fehler=True)
            return False
        daten = self.db.satz_daten(self.id).get(satz) or {}
        vorlage = umwandeln.satz_zu_bg(self.positionen, satz, daten)
        self.verlauf.pause += 1         # Anlegen und Aufräumen der Satzdaten: ein Schritt für Rückgängig
        try:
            ok = self.baugruppe_neu(dialog=dialog, vorlage=vorlage)
            if ok and umwandeln.MERK in daten:
                self.db.satz_daten_speichern(self.id, satz, umwandeln.ohne_merk(daten))
        finally:
            self.verlauf.pause -= 1
        if ok:
            self.rueckgaengig_anbieten(f"Satz {satz} ist jetzt eine Schweißbaugruppe"
                                       + (" (gemerkter Stand wieder eingesetzt)." if vorlage["wieder"] else "."))
        return ok

    def positionen_loeschen(self):
        zeilen = sorted({i.row() for i in self.pos_ansicht.selectionModel().selectedIndexes()})
        if not zeilen:
            self.f.meldung("Bitte zuerst die Positionen markieren, die gelöscht werden sollen.", fehler=True)
            return
        # „Rückgängig“ in der Einblendung (Plan Bedienung B2, Freigabe F1a); ab mehreren Positionen bzw. bei ganzen
        # Baugruppen/Sätzen zusätzlich eine Rückfrage (Patrick 26.11.2026, positionsmenue.loeschen_fragen)
        zeilen = [r for r in zeilen if r < len(self.positionen)]
        saetze = {satz_menge.name(self.positionen[r]) for r in zeilen} - {None, ""}
        ganze = any(ist_baugruppe(self.positionen[r]) for r in zeilen) or any(
            set(satz_menge.satz_positionen(self.positionen, n)) <= set(zeilen) for n in saetze
            if len(satz_menge.satz_positionen(self.positionen, n)) > 1)
        if positionsmenue.loeschen_fragen(len(zeilen), ganze) and not self.f.stumm:
            if not bausteine.entscheiden(self, "Positionen löschen",
                                         f"{len(zeilen)} Position(en) löschen?" + ("\n\nDarunter eine ganze Baugruppe bzw. "
                                                                              "ein ganzer Satz." if ganze else "")
                                         + "\n\nDanach lässt sich das Löschen mit „Rückgängig“ (Strg+Z) zurücknehmen.",
                                         ja="Löschen", nein="Behalten", gefaehrlich=True):
                return
        self.db.positionen_loeschen([self.positionen[r]["id"] for r in zeilen])
        self.neu_laden()
        self.rueckgaengig_anbieten(f"{len(zeilen)} Position(en) gelöscht.")

    # -------------------------------------------------------------- Reihenfolge der Positionen (29.10.2026)
    def positionen_hoch(self):
        return self.positionen_verschieben(reihenfolge.OBEN)

    def positionen_runter(self):
        return self.positionen_verschieben(reihenfolge.UNTEN)

    def positionen_verschieben(self, ziel, zeilen=None):
        """Markierte Positionen eine Zeile nach oben/unten bzw. an den Anfang/ans Ende (reihenfolge.verschieben):
        Baugruppen wandern mit ihren Teilen, Sätze mit ihren Positionen. Ergebnis: True = umgestellt."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return False
        zeilen = self._markierte_zeilen() if zeilen is None else list(zeilen)
        if not zeilen:
            self.f.meldung("Bitte zuerst die Positionen markieren, die verschoben werden sollen.", fehler=True)
            return False
        return self._reihenfolge_setzen(reihenfolge.verschieben(self.positionen, zeilen, ziel), zeilen)

    def _kopf_gezogen(self, logisch, _alt, neu):
        """Zeilenkopf per Drag & Drop verschoben: Position vor die Zeile setzen, die jetzt darunter steht."""
        if getattr(self, "_kopf_ordnet", False):
            return
        kopf = self.pos_ansicht.verticalHeader()
        vor = next((kopf.logicalIndex(v) for v in range(neu + 1, kopf.count())
                    if not self.pos_ansicht.isRowHidden(kopf.logicalIndex(v))), None)
        folge = None if self.fremd() or self.db.nur_lesen else \
            reihenfolge.einsetzen(self.positionen, logisch, vor)
        if folge is None:               # nicht erlaubt bzw. unverändert: Anzeige wie vorher
            QTimer.singleShot(0, self._gruppieren)
            if self.fremd() or self.db.nur_lesen:
                self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return
        QTimer.singleShot(0, lambda: self._reihenfolge_setzen(folge, [logisch]))

    def positionsnummern_vergeben(self):
        """Positionsnummern neu vergeben: 10, 20, 30 … in der Reihenfolge der Liste (reihenfolge.nummern)."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return False
        folge = reihenfolge.anzeige(self.positionen)
        if [p.get("pos") for p in reihenfolge.anordnung(self.positionen, folge, True)[0]] == \
                [self.positionen[i].get("pos") for i in folge] and folge == list(range(len(folge))):
            self.f.meldung("Positionsnummern sind schon 10, 20, 30 … in der Reihenfolge der Liste.")
            return False
        return self._reihenfolge_setzen(folge, neu_vergeben=True)

    def _reihenfolge_setzen(self, folge, markiert=(), neu_vergeben=False):
        """Neue Reihenfolge speichern (Liste alter Indizes, reihenfolge.py): nr und Positionsnummern, Staffeln je
        Position; ein aktueller Schnittplan bleibt aktuell (gleiche Stangen, neue Nummern). Ein Schritt für
        Rückgängig. Ergebnis: True = umgestellt."""
        if folge is None:
            self.f.meldung("Reihenfolge unverändert (schon ganz oben bzw. ganz unten).")
            return False
        neu, pos_neu = reihenfolge.anordnung(self.positionen, folge, neu_vergeben)
        geaendert = sum(self.positionen[i].get("pos") != p.get("pos") for i, p in zip(folge, neu))
        ergebnis = False                # Schnittplan veraltet ohnehin: so lassen
        if self.ergebnis and self.stand_optimierung() == "aktuell":
            ergebnis = reihenfolge.ergebnis_umstellen(self.ergebnis, self.positionen, folge, pos_neu)
            ergebnis["kennung"] = rechnen.eingabe_kennung(self.kopf, neu, self.k, self.tabellen, self.einst)
        self.db.positionen_ordnen(self.id, [(p["id"], p["pos"]) for p in neu],
                                  reihenfolge.staffel_schluessel(self.positionen, folge, pos_neu), ergebnis)
        self.neu_laden()
        neu_ix = {alt: k for k, alt in enumerate(folge)}
        zeilen = sorted(neu_ix[i] for i in markiert if i in neu_ix)
        if zeilen:                      # die verschobenen Positionen bleiben markiert
            c = max(self.pos_ansicht.currentIndex().column(), 0)
            self.pos_ansicht.setCurrentIndex(self.pos_modell.index(zeilen[0], c))
            auswahl = self.pos_ansicht.selectionModel()
            for r in zeilen:
                auswahl.select(self.pos_modell.index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
            self.pos_ansicht.scrollTo(self.pos_modell.index(zeilen[0], c))
        self.rueckgaengig_anbieten("Positionsnummern neu vergeben (10, 20, 30 …)." if neu_vergeben else
                                   f"Reihenfolge geändert ({len(zeilen)} Position(en) verschoben"
                                   + (f", {geaendert} Positionsnummer(n) mitgezogen)." if geaendert else ")."))
        return True

    # ab so vielen Teilen rechnet die Optimierung im Hintergrund mit Fortschritt und Abbruch (Prüfbericht B-6)
    HINTERGRUND_AB_TEILEN = 150

    def _optimierung_rechnen(self):
        """rechnen.optimieren für dieses Angebot. Große Angebote rechnen in einem Hintergrund-Thread; das Fenster
        zeigt solange Fortschritt und Abbrechen (Eingaben gesperrt, damit sich die Daten nicht ändern). Ergebnis wie
        rechnen.optimieren; abgebrochen: rechnen.Abbruch."""
        args = (self.kopf, self.positionen, self.k, self.nesting_tabellen(), self.einst)
        # CAM-006: bisheriger Plan als Vorlage, damit er bei kleiner Mengenänderung möglichst gleich bleibt
        frueher = self.kopf.get("ergebnis") if ((self.einst or {}).get("stangenplan_stabil") or "ja") == "ja" else None
        teile = sum(int(rechnen._n(p.get("stueck"))) for p in self.positionen if position_aktiv(p))
        if teile < self.HINTERGRUND_AB_TEILEN:
            return rechnen.optimieren(*args, frueher=frueher)
        stand, ende, abbrechen = dict(schritt=0, schritte=1, text="Gruppen bilden"), {}, threading.Event()

        def fortschritt(schritt, schritte, text):
            stand.update(schritt=schritt, schritte=max(schritte, 1), text=text)
            if abbrechen.is_set():
                raise rechnen.Abbruch()

        def lauf():
            try:
                ende["erg"] = rechnen.optimieren(*args, fortschritt=fortschritt, frueher=frueher)
            except BaseException as e:      # noqa: BLE001 – im Hauptthread weitergeben
                ende["fehler"] = e

        t = threading.Thread(target=lauf, name="Optimieren", daemon=True)
        t.start()
        hintergrund.melden(t)
        dlg = QProgressDialog("Optimieren …", "Abbrechen", 0, 1000, self)
        dlg.setWindowTitle("Optimieren")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(400)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        start = time.monotonic()
        # Zeitwächter (P0 15.12.2026): steht dieser Abschnitt in einem langen Eintrag, hing die Oberfläche trotz
        # Hintergrund-Faden (die Schritte der Rechnung stehen in „Messung Hintergrund Optimieren“)
        with tempo.abschnitt("Optimieren: auf Hintergrund warten"):
            while t.is_alive():
                t.join(0.03)
                if dlg.wasCanceled() and not abbrechen.is_set():
                    abbrechen.set()
                    dlg.setLabelText("Wird abgebrochen … (nach der laufenden Abmessung)")
                elif not abbrechen.is_set():
                    dlg.setValue(int(1000 * stand["schritt"] / stand["schritte"]))
                    dlg.setLabelText(f"{stand['text']}\n{teile} Teile · {time.monotonic() - start:.0f} s")
                QApplication.processEvents(QEventLoop.AllEvents, 30)
        dlg.close()
        if "fehler" in ende:
            raise ende["fehler"]
        return ende["erg"]

    @diagnose.bedienschritt("Optimieren")    # C-2026-009 Phase 7: Rechnungen je Bedienschritt
    def optimieren(self, automatisch=False):
        """Optimieren und speichern. automatisch=True (W1): Fehler nur in der Statuszeile, Meldung „automatisch“."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            erg = self._optimierung_rechnen()
        except rechnen.Abbruch:
            QApplication.restoreOverrideCursor()
            self.f.meldung("Optimieren abgebrochen, nichts gespeichert.")
            return False
        except ValueError as e:
            QApplication.restoreOverrideCursor()
            if automatisch:
                self.f.meldung(f"Automatisch optimieren nicht möglich: {fehler_text(e)}", fehler=True)
            else:
                bausteine.warnen(self, "Optimieren", str(e))
            return False
        except AssertionError as e:   # Kontrolle der Optimierung angeschlagen: nie ein falsches Ergebnis speichern
            QApplication.restoreOverrideCursor()
            if automatisch:
                self.f.meldung(f"Automatisch optimieren: Kontrolle hat angeschlagen ({fehler_text(e)}), bitte F9.", fehler=True)
            else:
                bausteine.warnen(self, "Optimieren", f"Die Kontrolle der Optimierung hat angeschlagen: {fehler_text(e)}", fehler=True)
            return False
        QApplication.restoreOverrideCursor()
        if erg["neue_profile"]:
            self.db.profile_anlegen(erg["neue_profile"])
            erg["kennung"] = rechnen.eingabe_kennung(self.kopf, self.positionen, self.db.kontext(), self.tabellen,
                                                     self.einst)
        self.db.ergebnis_speichern(self.id, erg, von_hand=not automatisch)
        self.erp_vorschlagen(erg)
        self.neu_laden()
        n_teile = sum(len(s["teile"]) for s in erg["stangen"])
        text = f"{len(erg['stangen'])} Stangen, {n_teile} Teile eingeplant"
        if erg["fehler"]:
            text += f", {sum(f['anzahl'] for f in erg['fehler'])} Teile nicht eingeplant (siehe Auswertung)"
        if erg["neue_profile"]:
            text += f", {len(erg['neue_profile'])} Profil(e) aus dem Namen angelegt"
        self.f.meldung(("Automatisch optimiert: " if automatisch else "") + text + ".")
        return True

    def erp_vorschlagen(self, erg=None):
        """ERP-Preise je Abmessung zum Bedarf laut Schnittplan wählen und am Angebot speichern (erp_preise.py, Plan
        30.10.2026); nur mit Funktion, nie bei festgeschriebenen Preisen. Ergebnis: Anzahl gewählter Preise."""
        if not funktionen.an("funktion_erp_preise") or self.kopf.get("preisbasis") is not None:
            return 0
        from . import erp_preise
        try:
            daten = erp_preise.angebot_vorschlag(self.db, self.kopf, self.positionen, erg or self.ergebnis,
                                                 self.db.kontext(), self.db.tabellen())
        except Exception as e:      # der Vorschlag darf das Optimieren nie verhindern
            self.f.meldung(f"ERP-Preise: {e}", fehler=True)
            return 0
        if daten != (self.kopf.get("erp_preise") or {}):
            erp_preise.angebot_speichern(self.db, self.id, daten)
        return len(daten)

    def laengen_zeigen(self, nur=None):
        """Vergleich der Lieferlängen im großen Fenster öffnen; nur = Indizes der Gruppen (eine Abmessung aus dem
        Material-Fenster), None = alle."""
        self.laengen_ansicht.setHtml(laengen_html(self.ergebnis, self.kopf, self.positionen, self.k, self.tabellen,
                                                  self.einst, nur))
        self.laengen_dialog.setWindowTitle("Lieferlängen: 6 m gegen 12 m" + (" – eine Abmessung" if nur else ""))
        self.laengen_dialog.show()
        self.laengen_dialog.raise_()
        self.laengen_dialog.activateWindow()

    def laenge_waehlen(self, link):
        """Link 'laenge:<Gruppe>:<Länge>' aus dem Vergleich der Lieferlängen: Länge für die Gruppe übernehmen (0 = wieder
        die Stangenlänge des Angebots), speichern und neu optimieren. 'mischung:<Gruppe>:<Länge>': Stangenbelegung
        des Vorschlags Mischen ansehen (mischung_zeigen)."""
        if link.startswith("mischung:"):
            return self.mischung_zeigen(link)
        try:
            _, i, laenge = link.split(":")
            vg = self.ergebnis["laengen"][int(i)]
            laenge = int(laenge)
        except (ValueError, IndexError, KeyError, TypeError):
            return False
        wahl = dict(self.kopf.get("laengenwahl") or {})
        if laenge:
            wahl[vg["schluessel"]] = laenge
        elif rechnen.laenge_automatisch(self.einst):
            wahl[vg["schluessel"]] = vg["stange"]     # von Hand übersteuert: auch die Automatik bleibt bei der Länge
        else:
            wahl.pop(vg["schluessel"], None)
        self.db.laengenwahl_speichern(self.id, wahl)
        self.neu_laden()
        ok = self.optimieren()
        if ok:
            self.f.meldung(f"{vg['profil']} / {vg['werkstoff']}: " + (
                f"{rechnen.m_text(laenge)}-m-Stangen übernommen, Schnittplan neu optimiert." if laenge else
                f"wieder mit {rechnen.m_text(vg['stange'])}-m-Stangen geplant, Schnittplan neu optimiert."))
        return ok

    def mischung_zeigen(self, link):
        """Stangenbelegung des Vorschlags Mischen (z. B. 10 × 12 m + 1 × 6 m) in einem eigenen Fenster, nur zum
        Ansehen: der Schnittplan bleibt (Patrick 28.10.2026)."""
        try:
            _, i, laenge = link.split(":")
            vg = self.ergebnis["laengen"][int(i)]
            laenge = int(laenge)
        except (ValueError, IndexError, KeyError, TypeError):
            return False
        stangen = rechnen.mischung_stangen(self.kopf, self.positionen, self.k, self.tabellen, self.einst, vg, laenge)
        if not stangen:
            self.f.meldung("Der Vorschlag Mischen gilt nicht mehr: bitte neu optimieren.", fehler=True)
            return False
        n_lang = sum(1 for s in stangen if s["stange"] == laenge)
        titel = (f"Vorschlag Mischen {vg['profil']}: {n_lang} × {rechnen.m_text(laenge)} m + "
                 f"{len(stangen) - n_lang} × {rechnen.m_text(vg['stange'])} m (nur Ansicht)")
        d = QDialog(self)
        d.setWindowTitle(titel)
        d.resize(1250, 760)
        lay = QVBoxLayout(d)
        hinweis = QLabel(f"<b>{titel}</b><br>Zugeschnittene {rechnen.m_text(laenge)}-m-Stangen erscheinen als ihre "
                         "Werkstücke. Nur ein Vorschlag: Schnittplan und Kalkulation bleiben unverändert.")
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        seite = StangenSeite(STANGEN_UEBERSICHT)
        seite.setzen([(s, None) for s in rechnen.anzeige_stangen(dict(stangen=stangen))])
        lay.addWidget(seite, 1)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        self.mischung_dialog = d          # Verweis halten (nicht modal)
        d.show()
        return True

    # -------------------------------------------------------------- Staffeln (staffel_seite.py)
    def staffel_neu(self):
        self.st_seite.neu()

    def staffeln_aus_angebot(self):
        return self.st_seite.aus_angebot()

    def offene_punkte(self):
        """Zeilen der Positionsliste mit Status ungleich OK (Fehler, Warnung, Hinweis), ausgeblendete Zeilen nicht."""
        m, v = self.pos_modell, self.pos_ansicht
        return [r for r in range(m.rowCount()) if r < len(m.status) and str(m.status[r] or "").strip() not in ("", "OK")
                and not v.isRowHidden(r)]

    def naechstes_problem(self, schritt=1):
        """UI-Modernisierung U4 (F7 / Umschalt+F7): zur nächsten bzw. vorherigen Position mit offenem Punkt springen
        (am Ende geht es vorn weiter); der Status steht in der Statuszeile. Ergebnis: Zeile oder None."""
        zeilen = self.offene_punkte()
        if not zeilen:
            self.f.meldung("Keine offenen Punkte: alle Positionen sind OK.")
            return None
        if self.reiter.currentWidget() is not self.pos_seite:
            self.reiter.setCurrentWidget(self.pos_seite)
        jetzt = self.pos_ansicht.currentIndex().row()
        if schritt > 0:
            r = next((z for z in zeilen if z > jetzt), zeilen[0])
        else:
            r = next((z for z in reversed(zeilen) if z < jetzt), zeilen[-1])
        m = self.pos_modell
        c = next((i for i, (art, _) in enumerate(m.spalten) if art == "status"), 0)
        i = m.index(r, c)
        self.pos_ansicht.setCurrentIndex(i)
        self.pos_ansicht.scrollTo(i)
        self.pos_ansicht.setFocus()
        pos = (m.daten[r].get("pos") if r < len(m.daten) else None) or r + 1
        self.f.meldung(f"Pos. {pos} ({zeilen.index(r) + 1} von {len(zeilen)} offenen Punkten): "
                       f"{str(m.status[r]).strip()}")
        return r

    def vorheriges_problem(self):
        return self.naechstes_problem(-1)

    def staffeln_loeschen(self):
        self.st_seite.loeschen()

    def staffelpreise_rechnen(self):
        """Alle Stufen neu rechnen und speichern. Ergebnis: bepreiste Zeilen oder None (abgebrochen bzw. Angebot nur
        zum Ansehen: fremdes Angebot oder Lesemodus, F8)."""
        if self.fremd() or self.db.nur_lesen:
            self.f.meldung("Dieses Angebot lässt sich nur ansehen.", fehler=True)
            return None
        return self.st_seite.rechnen()

    def staffelpreise_aktuell(self):
        """Staffelpreise fürs Angebot; veraltete Stufen werden vorher neu gerechnet. None = abgebrochen."""
        return self.st_seite.aktuell()

    # -------------------------------------------------------------- Ansicht Kalkulation
    def _ausw_leiste_setzen(self, ausw):
        from . import angebot_ui
        angebot_ui.leiste_setzen(self.ausw_leiste, ausw_kennzahlen(ausw))

    def _kalk_info_setzen(self):
        if self.kalk_kompakt.isChecked():
            text = "kompakte Übersicht, alle Spalten ohne Häkchen „Kompakt“"
        else:
            n = leere_ausblenden(self.kalk_ansicht, self.kalk, KALK_IMMER)
            text = "Beträge auf 2 Stellen (genauer Wert im Tooltip)" + (f" · {n} Spalten ohne Werte ausgeblendet" if n else "")
        m = getattr(self, "_maschinen_text", "")
        self.kalk_info.setText(f"{len(self.kalk.zeilen)} Positionen · {text}" + (f"\n{m}" if m else ""))

    def _kompakt_umschalten(self, an, merken=True):
        self.kompakt_ansicht.setVisible(an)
        self.kalk_ansicht.setVisible(not an)
        if merken:
            self.db.einstellung_setzen(KOMPAKT_EINSTELLUNG, bool(an))
            self._kalk_info_setzen()

    def _unter_haken(self, an):
        """Häkchen „Zusatzarbeiten unter Position“ (Positionsliste und kompakte Kalkulation, gleiche Einstellung)."""
        c = QCheckBox("Zusatzarbeiten unter Position")
        c.setToolTip("Unter jeder Position je Arbeitsschritt eine Zeile: Programmieren, Gewinde, Zusatzarbeiten und "
                     "Zukaufteile mit Menge, Preis je Einheit, € je Teil und € der Position.\nDoppelklick auf die "
                     "Zeilen: Zusatzarbeiten der Position bearbeiten.")
        c.setChecked(an)
        c.toggled.connect(self._unter_umschalten)
        return c

    def _unter_umschalten(self, an):
        for c in (getattr(self, "unter_haken_pos", None), getattr(self, "unter_haken_kalk", None)):
            if c is not None and c.isChecked() != an:
                c.blockSignals(True)
                c.setChecked(an)
                c.blockSignals(False)
        self.pos_unter.setzen(an)
        self.kompakt_unter.setzen(an)
        if not self.db.nur_lesen:
            self.db.einstellung_setzen(unterzeilen.EINSTELLUNG, bool(an))

    def _unter_texte_setzen(self):
        """Unterzeilen aller Positionen aus der letzten Rechnung (self._band_zeilen)."""
        katalog = self.tabellen.get("zusatzarbeiten") or ()
        self.unter_texte = {i: unterzeilen.schritte(p, z, katalog, p.get("id") in self.zukauf_offen)
                            + unterzeilen.bohr_schritte(self._bohrbild(i))
                            for i, (p, z) in enumerate(zip(self.positionen, self._band_zeilen))}

    def zukauf_klappen(self, i):
        """Zukaufartikel der Position i (Index) unter der Position auf- bzw. zuklappen (Summenzeile, F6)."""
        if i is None or not 0 <= i < len(self.positionen):
            return False
        pid = self.positionen[i].get("id")
        self.zukauf_offen ^= {pid}
        self._unter_texte_setzen()
        self.pos_unter.aktualisieren()
        self.kompakt_unter.aktualisieren()
        return pid in self.zukauf_offen

    def _kompakt_unter_texte(self, r):
        modell = self.kompakt_ansicht.model()
        q = modell.mapToSource(modell.index(r, 0)).row() if hasattr(modell, "mapToSource") else r
        return self.unter_texte.get(self.kompakt.zeilen[q]["zeile"], ()) if 0 <= q < len(self.kompakt.zeilen) else ()

    def kalk_positionen(self, ansicht, liste):
        """Indizes der Positionen zu den markierten Zeilen einer Kalkulationstabelle (ohne Summen- und Leerzeilen)."""
        modell = ansicht.model()
        out = set()
        for i in ansicht.selectionModel().selectedIndexes() if ansicht.selectionModel() else ():
            r = modell.mapToSource(i).row() if hasattr(modell, "mapToSource") else i.row()
            z = liste.zeilen[r] if 0 <= r < len(liste.zeilen) else None
            if isinstance(z, dict) and isinstance(z.get("zeile"), int) and z["zeile"] < len(self.positionen):
                out.add(z["zeile"])
        return sorted(out)

    def kalk_menue_aktionen(self, zeilen):
        """[(Text, Funktion)] des Rechtsklick-Menüs der Kalkulation für die Positionen zeilen."""
        if not zeilen:
            return []
        out = [("Zur Position", lambda: self.zur_position(zeile=zeilen[0]))]
        if not self.fremd() and not self.db.nur_lesen:
            ohne_bg = [r for r in zeilen if not ist_baugruppe(self.positionen[r])]
            if ohne_bg:
                out.append(("Zusatzarbeiten …", lambda: self.zusatzarbeiten(list(ohne_bg))))
            if any(satz_menge.von(self.positionen[r], self.positionen) for r in zeilen):
                erste = next(r for r in zeilen if satz_menge.von(self.positionen[r], self.positionen))
                out.append(("Zusatzarbeit für ganzen Satz …", lambda: self.zusatz_satz(erste)))
        return out

    def _kalk_menue(self, ansicht, liste, punkt):
        aktionen = self.kalk_menue_aktionen(self.kalk_positionen(ansicht, liste))
        if not aktionen:
            return
        m = QMenu(ansicht)
        for text, ziel in aktionen:
            m.addAction(text, ziel)
        m.exec(ansicht.viewport().mapToGlobal(punkt))

    def _kompakt_doppelklick(self, index):
        modell = self.kompakt_ansicht.model()
        r = modell.mapToSource(index).row() if hasattr(modell, "mapToSource") else index.row()
        if 0 <= r < len(self.kompakt.zeilen):
            self.zur_position(zeile=self.kompakt.zeilen[r]["zeile"])

    def _rechnung(self):
        """rechnen.kalkulation für dieses Angebot. Während neu_laden wird sie nur einmal gerechnet; jeder Aufrufer
        bekommt eine eigene Kopie (die Eingaben ändern sich innerhalb eines Neuladens nicht)."""
        merken = getattr(self, "_kalk_merken", None)
        if merken is None:
            return self._rechnung_kurz()
        if "ergebnis" not in merken:
            merken["ergebnis"] = self._rechnung_kurz()
        return rechnen.kopie(merken["ergebnis"])

    RECHNUNG_GILT_S = 10.0      # so lange gilt die letzte Kalkulation außerhalb des Neuladens bei gleichen Eingaben

    def _rechnung_kurz(self):
        """Kalkulation außerhalb des Neuladens (Angebots-PDF, Check, Staffeln …; ein Klick rechnete sie bis zu 9-mal):
        bei genau gleichen Eingaben – Kopf, Positionen, Schnittplan und Einstellungen gleich im Inhalt (repr),
        Stammdaten dasselbe Objekt – und höchstens RECHNUNG_GILT_S alt die letzte, als eigene Kopie
        (Performance-Update 10.11.2026, Schritt 3; Ergebnis bitgleich)."""
        try:
            inhalt = repr((self.kopf, self.positionen, self.ergebnis, self.einst))
        except Exception:           # noqa: BLE001 – ohne Merker rechnen
            inhalt = None
        letzte = self.__dict__.get("_kalk_letzte")
        jetzt = time.monotonic()
        if (inhalt is not None and letzte is not None and letzte[0] == inhalt and letzte[1] is self.k
                and letzte[2] is self.tabellen and jetzt - letzte[3] <= self.RECHNUNG_GILT_S):
            return rechnen.kopie(letzte[4])
        erg = rechnen.kalkulation(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen, self.einst)
        if inhalt is not None:
            self._kalk_letzte = (inhalt, self.k, self.tabellen, jetzt, rechnen.kopie(erg))
        return erg

    def _kopfband_setzen(self, vk=None, stand=None, deckung=None):
        """Kopfband mit den Werten des Angebots füllen (ohne eigene Rechnung, siehe angebot_kopfband.py)."""
        band = getattr(self, "kopfband", None)
        if band is None:
            return None
        if self.uebersicht_bereich.preis.get("verkauf") is not None and \
                self.uebersicht_bereich.preis["verkauf"].text() == "wird berechnet …":
            vk = "wird berechnet …"
        self._summenzeile_setzen(vk)
        return band.setzen(self.kopf, vk, stand or self.stand_optimierung(), getattr(self, "_wirtschaft", None),
                           deckung, gueltig_bis(self.kopf, ausgabe.gueltigkeit_tage(
                               dict(self.einst, gueltigkeit=self.db.einstellung("gueltigkeit")), self.positionen,
                               self.k)), vorgang(self.kopf), fehler=self.fehler_positionen())

    def _summenzeile_setzen(self, vk=None):
        """Summenzeile unter der Positionsliste (UI 3.0, U4); gleicher Verkaufspreis wie im Kopfband."""
        zeile = getattr(self, "pos_summe", None)
        if zeile is None:
            return
        from html import escape
        from .angebot_kopfband import summenzeile
        werte = getattr(getattr(self, "pos_modell", None), "werte", None) or ()
        zeile.setText(escape(summenzeile(self.positionen, position_aktiv, werte, vk)))
        zeile.setVisible(bool(self.positionen))

    def mit_cent_rundung(self, zeilen, summen):
        """Summen mit der Rundung der Angebotszeilen auf Cent (ausgabe.angebot rundung_cent): Verkaufspreis im Kopf,
        Preisaufbau und Angebotsliste = Summe im Angebots-PDF und in der AB (Funktionstest 29.11.2026: Kopf 784,74 €,
        PDF 784,86 €). Die Differenz steht im Preisaufbau unter „Rundung“; die Kalkulation selbst bleibt unverändert."""
        try:
            diff = ausgabe.angebot(self.kopf, self.positionen, zeilen, self.k, self.einst).get("rundung_cent") or 0
        except Exception as fehler:          # noqa: BLE001  Anzeige darf an der Ausgabe nie scheitern
            from . import protokoll
            protokoll.warnung(f"Angebot: Cent-Rundung nicht gerechnet ({type(fehler).__name__}: {fehler})")
            return summen
        if not diff or summen.get("verkauf") is None:
            return summen
        art = summen.get("rundung_art")
        return dict(summen, verkauf=summen["verkauf"] + diff, rundung=(summen.get("rundung") or 0) + diff,
                    rundung_cent=diff, rundung_art=(f"{art}; " if art and summen.get("rundung") else "")
                    + "Stückpreise auf Cent wie im Angebot")

    def fehler_positionen(self):
        """Zahl der aktiven Positionen mit FEHLER (Status der Positionsliste); 0 ohne Liste."""
        stat = getattr(getattr(self, "pos_modell", None), "status", None) or ()
        return sum(1 for p, st in zip(self.positionen, stat) if position_aktiv(p) and str(st).startswith("FEHLER"))

    def _pdf_knopf_setzen(self):
        """Angebot (PDF) deutlich warnen, solange Positionen FEHLER haben (Preis unvollständig); der Klick führt
        weiter über den Angebots-Check, der den FEHLER nennt und eine Begründung verlangt."""
        knopf = getattr(self, "pdf_knopf", None)
        if knopf is None:
            return
        from .angebot_kopfband import fehler_text
        n = self.fehler_positionen()
        knopf.setText("⚠ Angebot (PDF)" if n else "Angebot (PDF)")
        knopf.setObjectName("gefahr" if n else "primaer")
        knopf.setToolTip(f"Achtung: {fehler_text(n)}, Preis unvollständig. Vor dem PDF fragt der "
                         "Angebots-Check nach." if n else "")
        knopf.style().unpolish(knopf)
        knopf.style().polish(knopf)

    def _wirtschaft_setzen(self, summen):
        """Kacheln „Gewinn und Marge“ und „Wirtschaftlichkeit“ (Master-Prompt 21.11.2026, preisleiter.py)."""
        from . import preisleiter as pl
        kz = getattr(self.uebersicht_bereich, "kennzahl", {})
        if "gewinn" not in kz:
            return
        b = pl.bewertung(summen, self.einst, self.unsicher_anteil())
        self._wirtschaft = b or None        # auch fürs Kopfband; ohne Bewertung keine alte Marge stehen lassen
        grau = stil.umsetzen(design.TEXT_GRAU)
        if not b:
            kz["gewinn"].setText("–")
            kz["wirtschaft"].setText("–")
            return
        kz["gewinn"].setText(f"{_z(b['gewinn'])} €<br><span style='font-weight:normal;color:{grau}'>Marge "
                             + (f"{_z(100 * b['marge'], 1)} %" if b["marge"] is not None else "–")
                             + (f"<br>Aufschlag {_z(100 * b['aufschlag'], 1)} %" if b["aufschlag"] is not None else "")
                             + "</span>")
        farbe = stil.umsetzen({pl.GUT: stil.GRUEN, pl.KNAPP: stil.ORANGE, pl.KRITISCH: stil.ROT}[b["stufe"]])
        kz["wirtschaft"].setText(f"<a href='preisleiter' style='text-decoration:none;color:{farbe}'>● {b['stufe']}</a>"
                                 f"<br><span style='font-weight:normal;color:{grau}'>Preisleiter …</span>")
        kz["wirtschaft"].setToolTip(b["text"] + "".join("\n• " + g for g in b["gruende"]))
        self._wirtschaft = b

    def angebotsvarianten(self, dialog=None):
        """Fenster „Angebotsvarianten A–E“ (angebot_varianten_dialog.py); nur mit Schnittplan. dialog(d) bedient das
        Fenster statt exec (Tests). Ergebnis: das Fenster oder None."""
        if not self.ergebnis:
            self.f.meldung("Varianten: bitte zuerst optimieren (die Varianten rechnen mit dem Schnittplan).",
                           fehler=True)
            return None
        from .angebot_varianten_dialog import VariantenDialog
        d = VariantenDialog(self, self)
        (dialog(d) if dialog else d.exec())
        neu = getattr(d, "neue_fassung", None)
        if neu:
            self.neu_laden()
            if hasattr(self.f, "angebot_oeffnen"):
                self.f.angebot_oeffnen(neu)
        return d

    # Ausgaben (PDF, E-Mail, CSV, Material, Materialanfrage): angebot_ausgabe.AusgabeMixin

    # -------------------------------------------------------------- Lager
    def material_aus_lager(self, dialog=None):
        """Fenster „Material aus Lager“ (lager_seite.LagerplanDialog): nur beauftragte, optimierte Angebote.
        dialog(d) bedient das Fenster statt exec (Tests)."""
        from .lager_seite import LagerplanDialog
        if not self.f.lager_an():
            return None
        if self.kopf.get("vorgang") != "Beauftragt":
            self.f.meldung("Material aus Lager: erst nach „Beauftragt“ (Vorgang ▾).", fehler=True)
            return None
        if not self.ergebnis or not self.ergebnis.get("stangen") or self.stand_optimierung() != "aktuell":
            self.f.meldung("Material aus Lager: bitte zuerst (neu) optimieren.", fehler=True)
            return None
        d = LagerplanDialog(self)
        (dialog(d) if dialog else d.exec())
        return d

    def varianten_gruppen(self):
        """Varianten je Stangengruppe (varianten.gruppen); mit Lager-Variante, wenn das Lager eingeschaltet und der
        Schnittplan aktuell ist (Planung ohne Buchung)."""
        from . import lager, varianten
        if not self.ergebnis or self.stand_optimierung() != "aktuell":
            return []
        plan = None
        if self.f.lager_an():
            werte = rechnen.stangen_werte(self.ergebnis, self.kopf, self.positionen, self.k, self.tabellen)
            plan = lager.planen(self.db, self.id, self.ergebnis, werte)
        return varianten.gruppen(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen, self.einst, plan)

    def nesting_tabellen(self):
        """Tabellen für die Optimierung; mit Lager UND Reststücken zusätzlich die freien Reststücke für die
        Verschachtelung (lager.reste_fuer_nesting, Patrick 23.11.2026: Reste und Lager nur optional)."""
        from . import lager
        if not rechnen.reste_an(self.einst):
            return self.tabellen
        try:
            reste = lager.reste_fuer_nesting(self.db, self.id)
        except Exception:       # noqa: BLE001 – ohne Lagerdaten rechnet die Verschachtelung ohne Reste
            reste = []
        return dict(self.tabellen, lager_reste=reste) if reste else self.tabellen

    def nesting_vergleich(self, fortschritt=None, abbruch=None, status=None):
        """Strategievergleich je Abmessung (nesting_vergleich.vergleich) mit denselben Daten wie das Optimieren;
        mit dem gespeicherten Schnittplan als Zeile „aktuell“ (Nesting-Arbeitsplatz 2.0) und Live-Status."""
        from . import nesting_vergleich
        return nesting_vergleich.vergleich(self.kopf, self.positionen, self.k, self.nesting_tabellen(), self.einst,
                                           abbruch, fortschritt, ergebnis=self.ergebnis, status=status)

    def nesting_start(self, nr):
        """(Abmessungsschlüssel, nr) der Stange nr (1 …) des gespeicherten Schnittplans oder None."""
        st = (self.ergebnis or {}).get("stangen") or []
        if not (1 <= nr <= len(st)):
            return None
        return rechnen.laengen_schluessel(rechnen.gruppe_der_stange(st[nr - 1])), nr

    def _nesting_schluessel(self):
        """Prüfsumme aller Eingaben des Strategievergleichs (Angebot, Positionen, Einstellungen, gespeicherter Plan,
        Stamm- und Tabellenstand). Gleiche Prüfsumme = gleiches Ergebnis: Der Nesting-Arbeitsplatz rechnet beim
        erneuten Öffnen nicht noch einmal (Supportpaket 25.11.2026: 5 von 15 Läufen doppelt). None = keine sichere
        Prüfsumme möglich, dann wird gerechnet."""
        import hashlib
        try:
            text = repr((self.kopf, self.positionen, self.einst, self.ergebnis, self.nesting_tabellen().get(
                "lager_reste"), id(self.k), id(self.tabellen)))
        except Exception:           # noqa: BLE001 – ohne Darstellung kein Merker
            return None
        if " at 0x" in text:
            return None
        return hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=16).digest()

    def nesting_von_stange(self, nr, dialog=None):
        """Sprung aus dem Stangenbild (Rechtsklick): Nesting-Arbeitsplatz bei dieser Abmessung und Stange öffnen."""
        return self.nesting_arbeitsplatz(dialog=dialog, start=self.nesting_start(nr))

    def _nur_einmal(self, name, f):
        """Fenster name höchstens einmal je Angebot offen (Performance-Audit P-08: 3D-Ansicht und Nesting-Arbeitsplatz
        ließen sich während Rechnen/Laden mehrfach öffnen und belegten je Fenster Hunderte MB). Ist es schon offen,
        kommt das offene nach vorn."""
        offen = self.__dict__.setdefault("_offen_einmal", set())
        if name in offen:
            w = QApplication.activeModalWidget()
            if w is not None:
                w.raise_()
                w.activateWindow()
            return None
        offen.add(name)
        try:
            return f()
        finally:
            offen.discard(name)

    @staticmethod
    def _fenster_freigeben(d):
        """Dialog nach dem Schließen wirklich löschen (P-08): mit Elternfenster lebte er sonst samt 3D-Szene bis zum
        Schließen des Angebots weiter."""
        with contextlib.suppress(RuntimeError):
            d.deleteLater()

    def nesting_arbeitsplatz(self, dialog=None, start=None):
        if dialog is not None:
            return self._nesting_arbeitsplatz(dialog, start)
        return self._nur_einmal("nesting", lambda: self._nesting_arbeitsplatz(dialog, start))

    def _nesting_arbeitsplatz(self, dialog=None, start=None):
        """Nesting-Arbeitsplatz (Patrick 23.11.2026): Strategien je Abmessung vergleichen, Stangen ansehen, Teile von
        Hand umsetzen; Übernehmen speichert Strategie bzw. Belegung je Abmessung (angebote.nesting) und optimiert
        neu. Die Rechnung läuft im Hintergrund mit Fortschritt und Abbruch. dialog(d) statt exec (Tests).
        start = (Abmessungsschlüssel, Stangennummer) öffnet bei dieser Abmessung/Stange (Sprung aus dem Stangenbild).
        Ergebnis: True = übernommen und neu optimiert, False = nichts geändert, None = abgebrochen."""
        from PySide6.QtWidgets import QDialog, QProgressDialog
        from . import diagnose, nesting_dialog
        stand, ende, abbrechen = dict(schritt=0, schritte=1, text="Abmessungen"), {}, threading.Event()
        live = {}

        def fortschritt(schritt, schritte, text):
            stand.update(schritt=schritt, schritte=max(schritte, 1), text=text)

        def status(d):
            live.clear()
            live.update(d)

        def lauf():
            try:
                with diagnose.messen("Nesting-Vergleich", (self.kopf, self.positionen, self.einst)):
                    ende["v"] = self.nesting_vergleich(fortschritt, abbrechen.is_set, status)
            except BaseException as e:      # noqa: BLE001 – im Hauptthread weitergeben
                ende["fehler"] = e
        schluessel = self._nesting_schluessel()
        merker = getattr(self, "_nesting_merker", None)
        if schluessel is not None and merker and merker[0] == schluessel:
            ende["v"] = copy.deepcopy(merker[1])      # gleiche Eingaben: nicht noch einmal rechnen (Diagnose 25.11.)
        else:
            t = threading.Thread(target=lauf, name="Nesting", daemon=True)
            t.start()
            hintergrund.melden(t)
            dlg = QProgressDialog("Strategien rechnen …", "Abbrechen", 0, 1000, self)
            dlg.setWindowTitle("Nesting-Arbeitsplatz")
            dlg.setWindowModality(Qt.WindowModal)
            dlg.setMinimumDuration(400)
            while t.is_alive():
                t.join(0.03)
                if dlg.wasCanceled():
                    abbrechen.set()
                dlg.setValue(int(1000 * stand["schritt"] / stand["schritte"]))
                dlg.setLabelText(f"Strategien rechnen: {stand['text']}" + nesting_dialog.status_text(dict(live)))
                QApplication.processEvents()
            dlg.close()
            if "fehler" in ende:
                raise ende["fehler"]
            if abbrechen.is_set():
                return None
            if schluessel is not None:
                self._nesting_merker = (schluessel, copy.deepcopy(ende["v"]))
        d = nesting_dialog.NestingDialog(ende["v"], self.positionen, self, nur_lesen=bool(self.db.nur_lesen),
                                         start=start)
        angenommen = dialog(d) if dialog else d.exec() == QDialog.Accepted
        d_wahl, d_hand = dict(d.wahl), dict(d.hand)
        if dialog is None:
            self._fenster_freigeben(d)
        if not angenommen:
            return False
        wahl = dict(self.kopf.get("nesting") or {})
        hand = dict(self.kopf.get("stangen_hand") or {})
        for schl, w in d_wahl.items():
            global_an = ((self.einst or {}).get("nesting_strategie") or "bisher") != "bisher"
            if w == "bisher" and not global_an:
                wahl.pop(schl, None)        # wie bisher = keine Wahl speichern
            else:
                wahl[schl] = w              # „bisher“ schlägt eine Strategie aus den Einstellungen
        for schl, h in d_hand.items():
            if h:
                hand[schl] = h
            else:
                hand.pop(schl, None)
        if not d_wahl and not d_hand:
            return False
        self.db.nesting_speichern(self.id, wahl, hand)
        self.neu_laden()
        ok = self.optimieren()
        if ok:
            self.f.meldung(f"Verschachtelung übernommen ({len(d_wahl) + sum(1 for h in d_hand.values() if h)} "
                           "Abmessung(en)), Schnittplan neu optimiert.")
        return ok

    def optimierung_vorschlaege(self, maschinen=True):
        """Vorschläge des Reiters Optimierung (optimierungsvorschlaege.alle, Plan X6); maschinen = auch den
        Maschinenvergleich rechnen (dauert)."""
        from . import nachkalkulation, optimierungsvorschlaege as ov
        if not self.ergebnis or self.stand_optimierung() != "aktuell":
            return []
        zeilen = self._rechnung()[0]
        liste = self.maschinen_vergleich_liste() if maschinen and len(self.k_aktuell.maschinen) > 1 \
            and funktionen.an(funktionen.MASCHINENVERGLEICH, self.db) else None
        try:
            faelle = nachkalkulation.faelle_laserzeit_teil(self.db)
        except Exception:       # noqa: BLE001 – ohne Nachkalkulation keine Schneiddaten-Vorschläge
            faelle = []
        try:        # Verschachtelung je Abmessung (Nesting 2.0): nur beim vollen Rechnen, Zwischenspeicher je Gruppe
            nesting = self.nesting_vergleich() if maschinen else None
        except Exception:       # noqa: BLE001 – ohne Strategievergleich keine Verschachtelungs-Vorschläge
            nesting = None
        return ov.alle(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen, self.einst,
                       self.db.einstellungen(), zeilen, self.varianten_gruppen(), liste, faelle, nesting)

    def warum_teurer(self, i=None, j=None, zeigen=True):
        """KI-002 Weg A: „Warum ist Position i teurer als Position j?“ regelbasiert aus dem Rechenweg
        (erklaerung.warum). Ohne i/j: Dialog mit zwei Auswahllisten (vorbelegt: markierte und vorige Position).
        zeigen=False: nur das Ergebnis bzw. der Dialog (Tests)."""
        from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QVBoxLayout
        from . import erklaerung
        zeilen = self._rechnung()[0]
        namen = [f"Pos. {p.get('pos')} {p.get('artikel') or ''}".strip() for p in self.positionen]
        if len(self.positionen) < 2:
            self.f.meldung("Zum Vergleichen braucht es mindestens zwei Positionen.", fehler=True)
            return None
        if i is not None and j is not None:
            return erklaerung.warum(i, j, self.kopf, self.positionen, zeilen, self.k, self.tabellen)
        d = QDialog(self)
        d.setWindowTitle("Warum teurer?")
        lay = QVBoxLayout(d)
        oben = QHBoxLayout()
        d.a, d.b = QComboBox(), QComboBox()
        d.a.addItems(namen)
        d.b.addItems(namen)
        idx = self.pos_ansicht.currentIndex()
        d.a.setCurrentIndex(idx.row() if idx.isValid() and idx.row() < len(namen) else 1)
        d.b.setCurrentIndex(0 if d.a.currentIndex() else 1)
        for w in (QLabel("Warum kostet"), d.a, QLabel("anders als"), d.b, QLabel("?")):
            oben.addWidget(w)
        oben.addStretch(1)
        lay.addLayout(oben)
        d.antwort = QLabel()
        d.antwort.setWordWrap(True)
        d.antwort.setMinimumWidth(640)
        lay.addWidget(d.antwort)
        lay.addWidget(QLabel("Antwort nur aus den Zahlen der Kalkulation; die Unterschiede ergeben zusammen den "
                             "Preisunterschied je Teil."))

        def neu(*_):
            r = erklaerung.warum(d.a.currentIndex(), d.b.currentIndex(), self.kopf, self.positionen, zeilen, self.k,
                                 self.tabellen)
            d.antwort.setText(r["antwort"])
            d.ergebnis = r
        d.a.currentIndexChanged.connect(neu)
        d.b.currentIndexChanged.connect(neu)
        neu()
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(d.reject)
        lay.addWidget(knoepfe)
        if zeigen:
            d.exec()
        return d

    def empfindlichkeit(self):
        """CALC-029: Preisänderung bei ±10 % je Annahme (empfindlichkeit.rechnen_alle); None ohne aktuellen Plan."""
        from . import empfindlichkeit
        if not self.ergebnis or self.stand_optimierung() != "aktuell":
            return None
        return empfindlichkeit.rechnen_alle(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen,
                                            rechnen.einstellungen_fest(self.tabellen, self.db.einstellungen()))

    def vorschlag_uebernehmen(self, v):
        """Vorschlag als neue Fassung (Plan X6, Patrick 12.11.2026: nur neue Fassung): Fassung anlegen, dort Lieferlänge
        bzw. Maschine umstellen, öffnen. Diese Fassung bleibt unverändert (steht danach auf Ersetzt). Ergebnis: ID."""
        a = (v or {}).get("aktion")
        if not a or self.db.nur_lesen:
            return None
        neu = self.db.angebot_fassung(self.id)
        if a["typ"] == "laenge":
            wahl = dict(self.db.angebot(neu).get("laengenwahl") or {})
            if a["laenge"]:
                wahl[a["schluessel"]] = a["laenge"]
            else:
                wahl.pop(a["schluessel"], None)
            self.db.laengenwahl_speichern(neu, wahl)
        elif a["typ"] == "maschine":
            self.db.angebot_aendern(neu, "maschine", a["maschine"])
        elif a["typ"] == "nesting":         # Nesting 2.0: Strategie je Abmessung, Belegung von Hand entfällt dort
            na = self.db.angebot(neu)
            wahl, hand = dict(na.get("nesting") or {}), dict(na.get("stangen_hand") or {})
            wahl[a["schluessel"]] = a["strategie"]
            hand.pop(a["schluessel"], None)
            self.db.nesting_speichern(neu, wahl, hand)
        nummer = self.db.angebot(neu)["nummer"]
        if hasattr(self.f, "angebot_oeffnen"):
            self.f.angebot_oeffnen(neu)
        self.f.meldung(f"Vorschlag „{v['titel']}“ als neue Fassung {nummer} angelegt; bitte dort optimieren. "
                       "Vergleich: Fassung vergleichen.")
        return neu

    def schachtel_vergleich(self):
        """Schachtelvergleich je Stangengruppe (schachtelvergleich.py, Plan X3); Lager-Zeile nur mit eingeschaltetem
        Lager."""
        from . import lager, schachtelvergleich
        if not self.ergebnis or self.stand_optimierung() != "aktuell":
            return []
        an = self.f.lager_an()
        plan = None
        if an:
            werte = rechnen.stangen_werte(self.ergebnis, self.kopf, self.positionen, self.k, self.tabellen)
            plan = lager.planen(self.db, self.id, self.ergebnis, werte)
        zeilen = self._rechnung()[0]
        return schachtelvergleich.vergleich(self.kopf, self.positionen, self.ergebnis, self.k, self.tabellen,
                                            self.einst, zeilen, plan, an)

    def varianten_vergleichen(self, dialog=None):
        """Fenster „Varianten vergleichen“ (varianten_dialog). dialog(d) bedient das Fenster statt exec (Tests)."""
        from .varianten_dialog import VariantenDialog
        if not self.ergebnis or self.stand_optimierung() != "aktuell":
            self.f.meldung("Varianten vergleichen: bitte zuerst (neu) optimieren.", fehler=True)
            return None
        d = VariantenDialog(self, self)
        (dialog(d) if dialog else d.exec())
        return d

    # -------------------------------------------------------------- STEP-Import
    def _gezogene_dateien(self, ereignis):
        return step.step_dateien(self._gezogene_pfade(ereignis))

    def _ablage_hervorheben(self, an):
        for feld in (self.ablage_klein, self.ablage_gross):
            feld.hervorheben(an)

    def _gezogene_pfade(self, ereignis):
        urls = ereignis.mimeData().urls() if ereignis.mimeData().hasUrls() else []
        return [u.toLocalFile() for u in urls if u.isLocalFile()]

    @staticmethod
    def _dxf_pfade(pfade):
        return [p for p in pfade if str(p).lower().endswith(".dxf")]

    def dragEnterEvent(self, ereignis):
        from . import trumpf_programm
        pfade = self._gezogene_pfade(ereignis)
        if step.step_kandidaten(pfade) or self._dxf_pfade(pfade) or trumpf_programm.lst_dateien(pfade):  # ohne Ordnersuche
            ereignis.acceptProposedAction()
            self._ablage_hervorheben(True)

    def dragLeaveEvent(self, ereignis):
        self._ablage_hervorheben(False)

    def dropEvent(self, ereignis):
        self._ablage_hervorheben(False)
        from . import trumpf_programm
        pfade = self._gezogene_pfade(ereignis)
        tp_pfade = trumpf_programm.lst_dateien(pfade)   # TRUMPF-Programme LST (20.11.2026); TUBX wie STEP
        if tp_pfade and not self.fremd():
            pfade = [p for p in pfade if p not in tp_pfade]
            dxf_ = self._dxf_pfade(pfade)
            step_ = [p for p in pfade if p not in dxf_ and step.step_kandidaten([p])]
            step_drop(self.f, ereignis, self, lambda: (self.aus_trumpf(tp_pfade),
                                                       self._drop_importieren(step_) if step_ else 0,
                                                       self.blech_aus_dxf(dxf_) if dxf_ else 0))
            return
        dxf_pfade = self._dxf_pfade(pfade)
        rest = [p for p in pfade if p not in dxf_pfade]
        if dxf_pfade and not self.fremd() and not step.step_kandidaten(rest):    # DXF: je Datei Bleche (3E-9)
            step_drop(self.f, ereignis, self, lambda: self.blech_aus_dxf(dxf_pfade))
        elif step.step_kandidaten(rest) and not self.fremd():
            step_drop(self.f, ereignis, self, lambda: (self._drop_importieren(rest),
                                                       self.blech_aus_dxf(dxf_pfade) if dxf_pfade else 0))

    def dateien_waehlen(self, dateien=None):
        """Klick aufs Ablagefeld: STEP- und DXF-Dateien in einem Dateidialog wählen (auch beides zugleich); STEP geht
        in den STEP-Import, DXF ins DXF-Importfenster (Bleche bzw. Rohr aus Ansichten). dateien = statt des Dialogs
        (Tests). Ergebnis: (STEP-Dateien, DXF-Dateien) oder None (abgebrochen)."""
        if self.fremd():
            return None
        if dateien is None:
            dateien, _ = QFileDialog.getOpenFileNames(
                self, "STEP- und DXF-Dateien wählen", str(step_ablage.start_ordner(self.db)),
                "STEP, IGES, ZIP, DXF, TRUMPF und BLM (*.step *.stp *.igs *.iges *.zip *.STEP *.STP *.IGS *.IGES *.ZIP "
                "*.dxf *.DXF *.lst *.LST *.tubx *.TUBX *.artube *.ARTUBE *.bpf *.BPF);;"
                f"{step.CAD_FILTER};;"
                "DXF-Dateien (*.dxf *.DXF);;TRUMPF-Rohrprogramme (*.lst *.LST *.tubx *.TUBX)")
            if not dateien:
                return None
        from . import trumpf_programm
        tp_pfade = trumpf_programm.lst_dateien(dateien)  # TRUMPF LST (20.11.2026); TUBX geht in den STEP-Import
        if tp_pfade:
            dateien = [p for p in dateien if p not in tp_pfade]
            self.aus_trumpf(tp_pfade)
        dxf_pfade = self._dxf_pfade(dateien)
        step_pfade = [p for p in dateien if p not in dxf_pfade]
        if step_pfade:
            step_ablage.ordner_merken(self.db, step_pfade)
            self.step_importieren(step_pfade)
        if dxf_pfade:
            self.db.einstellung_setzen("dxf_ordner", str(Path(dxf_pfade[0]).parent))
            self.blech_aus_dxf(dxf_pfade)
        return step_pfade, dxf_pfade

    def _drop_importieren(self, pfade):
        """Nach dem Drop (step_drop): Ordner durchsuchen und importieren."""
        from . import cad_import
        dateien = [str(d) for d in step.step_dateien(pfade)]       # Ordner durchsucht, ZIP entpackt
        # Herstellerformate (SLDPRT, CATPART …) mitgeben: der Import meldet sie als nicht lesbar (Importengine 20.11.)
        nativ = [str(x) for p in map(Path, pfade) for x in (sorted(p.rglob("*")) if p.is_dir() else [p])
                 if x.suffix.lower() in cad_import.NATIV]
        if not dateien and not nativ:
            self.f.meldung("Keine STEP-Dateien gefunden.", fehler=True)
            return None
        return self.step_importieren(dateien + nativ)

    def importprofil(self):
        """Importprofil (STEP) des Kunden dieses Angebots oder None."""
        from . import importprofil
        return importprofil.fuer_kunde(self.db, (self.kopf or {}).get("kundennr"))

    def flach_bis(self, kundennr=None):
        """Grenze Flachstahl/Blech für die Messung: 0 = ebene flache Teile immer als Blech (Einstellung flach_als,
        Vorgabe, oder Importprofil des Kunden; kundennr = anderer Kunde als im Angebot), Flachstahl bleibt im
        Prüfdialog als andere Art wählbar."""
        kundennr = kundennr if kundennr is not None else (getattr(self, "kopf", None) or {}).get("kundennr")
        return step_einstellungen.flach_bis(self.db, kundennr)

    def step_messen(self, dateien=None, mit_ablage=False, titel="STEP-Dateien wählen", zwischen=False, modus=None,
                    modus_waehlen=False, enden=None):
        """STEP-Dateien wählen (ohne dateien) und mit STEP-Import.exe messen. Ergebnis: Messwerte (mit_ablage:
        (Messwerte, Pfad des abgelegten JSON-Ergebnisses)) oder None (abgebrochen, Fehler gemeldet).
        zwischen (N4): messen nur noch langsame Körper, kommt der Zwischenstand zurück (sie als „Messung läuft noch“)
        und die Messung läuft in self.nachmessung weiter (nachmessung.Nachmessung; der Aufrufer beendet sie).
        modus (Schnellimport 24.11.2026): schnellimport.MODUS_SCHNELL misst ohne Dreiecksnetz (nur Linienzüge);
        modus_waehlen: nach der Dateiwahl fragen (Einstellung step_importmodus_fragen). Der gewählte Modus steht danach
        in self.step_modus_zuletzt."""
        from . import schnellimport
        from . import nachmessung
        befehl = step.messprogramm(self.f.programmordner)
        if befehl is None:
            bausteine.warnen(self, "STEP-Import", "STEP-Import.exe wurde nicht gefunden.\n\nDer Ordner 'STEP-Import' "
                             f"muss im Programmordner liegen:\n{self.f.programmordner}")
            return None
        if not dateien:
            # Start im Standardordner (Einstellungen), sonst im zuletzt benutzten STEP-Ordner
            dateien, _ = QFileDialog.getOpenFileNames(self, titel, str(step_ablage.start_ordner(self.db)),
                                                      f"{step.CAD_FILTER};;{step.CAD_FILTER_ANDERE}")
            if not dateien:
                return None
            step_ablage.ordner_merken(self.db, dateien)
        # Importengine (20.11.2026): ZIP entpacken, Herstellerformate/leere/defekte/doppelte Dateien melden
        from . import cad_import, fertigbarkeit
        vorbereitung = cad_import.vorbereiten(dateien)
        self.import_vorbereitung = vorbereitung
        if not vorbereitung.dateien:
            text = "\n".join(vorbereitung.zeilen()) or "Keine STEP- oder IGES-Dateien gefunden."
            if self.f.stumm:
                self.f.meldung("STEP-Import: " + text.replace("\n", "; "), fehler=True)
            else:
                bausteine.warnen(self, "STEP-Import", "Keine messbare CAD-Datei:\n\n" + text)
            return None
        dateien = [str(d) for d in vorbereitung.dateien]
        # S7: Übersicht vor dem Messen und Moduswahl in einem Startfenster
        vorschau = self._vorschau_zeilen(dateien) if not self.f.stumm and \
            self.db.einstellung("step_vorschau") != "nein" else None
        if modus is None:
            modus = self._importmodus_waehlen(dateien, vorschau) if modus_waehlen else schnellimport.MODUS_VOLL
            if modus is None:
                return None
            if getattr(self, "_vorschau_gezeigt", False):
                vorschau = None             # stand schon im Startfenster
        self.step_modus_zuletzt = modus
        if vorschau and not self._step_vorschau(dateien, vorschau):
            return None
        gross = step.grosse_dateien(step.step_dateien(dateien))     # R8: Hinweis in der Fortschrittsanzeige
        step_einstellungen.anwenden(self.db)
        laufend = None
        if zwischen:
            self.nachmessung = None
        tmp = tempfile.mkdtemp()
        try:
            liste, ausgabe = Path(tmp) / "liste.txt", Path(tmp) / "messwerte.txt"
            self.step_dateien_zuletzt = [str(d) for d in dateien]     # für die Kopie in den Angebotsordner
            liste.write_text("\n".join(str(d) for d in dateien), encoding="utf-8")
            netze, ergebnis = Path(tmp) / "netze", Path(tmp) / "messung.json"
            nach = {} if zwischen and not self.f.stumm else None
            rechnung = (["--flachstahl-bis", str(self.flach_bis())]
                        + step_einstellungen.mit_enden(step_einstellungen.mess_argumente(self.db), enden)
                        + schnellimport.mess_argumente(modus))
            # gemessen wird nur hier am Arbeitsplatz, auch im Serverbetrieb (Patrick 02.12.2026)
            if not self._messen(befehl + ["--liste", str(liste), "--ausgabe", str(ausgabe), "--netze", str(netze),
                                          "--json", str(ergebnis)] + rechnung
                                + (["--zwischenstand", f"{nachmessung.ZWISCHENSTAND_S:g}"] if nach is not None else []),
                                len(dateien), ausgabe, zwischen=nach, hinweis=gross, vorschau=(befehl, dateien)):
                return None
            if nach and nach.get("proz") is not None:       # langsame Teile laufen weiter (N4)
                laufend = self.nachmessung = nachmessung.Nachmessung(nach["proz"], tmp, ausgabe, netze, ergebnis,
                                                                       ruhe_s=nach.get("ruhe_s"))
                ausgabe, ergebnis = Path(str(ausgabe) + ".zwischen"), Path(str(ergebnis) + ".zwischen")
            if not ausgabe.exists():
                bausteine.warnen(self, "STEP-Import", "Die Messung hat keine Messwerte geschrieben.")
                return None
            with tempo.abschnitt("STEP: Messwerte einlesen"):
                messwerte = step.struktur_anhaengen(step.lade_netze(step.lies_messwerte(ausgabe), netze), ergebnis)
            messwerte += cad_import.fehler_zeilen(vorbereitung, messwerte[0] if messwerte else None)
            if messwerte and vorbereitung.befunde:
                messwerte[0]["_import_befunde"] = list(vorbereitung.befunde)
            # Konstruktionsregeln der Maschine des Angebots (Laserhub-Vergleich L1): nur Hinweis im Prüfdialog
            fertigbarkeit.markieren(messwerte, rechnen.maschine(self.kopf, self.k))
            # Plausibilität (STEP-Import mit KI 21.11.2026, 3C): nur aus Messwerten + Stammdaten, nur Hinweis
            from . import step_plausibel
            try:
                step_plausibel.markieren(messwerte, self.db.zeilen("profile"))
            except Exception as e:      # noqa: BLE001 – Zusatzprüfung darf den Import nie stören
                __import__("logging").getLogger(__name__).warning("Plausibilität nicht geprüft: %s", e)
            json_ablage = self._messung_ablegen(ergebnis) if mit_ablage and laufend is None else None
        finally:
            if laufend is None:
                shutil.rmtree(tmp, ignore_errors=True)
        return (messwerte, json_ablage) if mit_ablage else messwerte

    def _importmodus_waehlen(self, dateien, vorschau=None):
        """Importmodus vor dem Messen (Schnellimport 24.11.2026): vollständiger CAD-Import oder Schneidweg &
        Zusatzarbeiten. Ohne Frage (stumm, Einstellung step_importmodus_fragen = nein) die Vorgabe. None = abgebrochen.
        vorschau: Zeilen der Übersicht vor dem Messen, stehen im selben Startfenster (S7; _vorschau_gezeigt)."""
        from . import schnellimport
        self._vorschau_gezeigt = False
        vorgabe = schnellimport.vorgabe(self.db)
        if self.f.stumm or not schnellimport.fragen(self.db):
            return vorgabe
        from .schnellimport_dialog import ModusDialog
        dlg = ModusDialog(self, len(step.step_dateien(dateien)), vorgabe, vorschau=vorschau)
        self._vorschau_gezeigt = bool(vorschau)
        if dlg.exec() != QDialog.Accepted:
            self.f.meldung("STEP-Import abgebrochen.")
            return None
        if dlg.als_vorgabe() and not self.db.nur_lesen:
            self.db.einstellung_setzen("step_importmodus", schnellimport.EINSTELLUNG_TEXT[dlg.modus])
        return dlg.modus

    def _vorschau_zeilen(self, dateien):
        """Zeilen der Übersicht vor dem Messen (CAD-Plan Paket 5), nur bei größeren Importen, sonst None."""
        from . import step_vorschau
        pfade = [p for p in step.step_dateien(dateien) if Path(p).suffix.lower() in (".step", ".stp")]
        if not pfade:
            return None
        u = step_vorschau.zusammen(pfade)
        return step_vorschau.zeilen(u) if step_vorschau.zeigen_noetig(u) else None

    def _step_vorschau(self, dateien, zeilen=None):
        """Übersicht vor dem Messen ohne Moduswahl (Startfenster nur mit Übersicht, S7); False = abgebrochen."""
        zeilen = zeilen if zeilen is not None else self._vorschau_zeilen(dateien)
        if not zeilen:
            return True
        from .schnellimport_dialog import ModusDialog
        dlg = ModusDialog(self, len(step.step_dateien(dateien)), None, vorschau=zeilen, modus_waehlen=False)
        return dlg.exec() == QDialog.Accepted

    def _mail_werte(self, fundstellen, ws_mail, ws_vorgabe, wort):
        """KI-001 (Patrick 13.11.2026 „Übernahme nur mit Häkchen“): aus der Mail vorbelegte Werte für die Häkchen im
        Prüfdialog. Nur was wirklich vorbelegt ist: Anfrage-Nr. (Kopf), Wunschtermin (Lieferzeit im Kopf), Werkstoff
        (eindeutig gelesen). „sicher“ ist angehakt, „prüfen“ nicht."""
        from . import mail_fundstellen as mf
        self._fundstellen = fundstellen
        fs = {x["feld"]: x for x in fundstellen or () if x.get("feld") in ("anfrage_nr", "termin", "werkstoff")}
        out = []
        x = fs.get("anfrage_nr")
        if x and str(self.kopf.get("kundenreferenz") or "") == str(x["wert"]):
            out.append(dict(x, an=x["sicherheit"] == mf.SICHER))
        x = fs.get("termin")
        if x and self.kopf.get("lieferzeit_art"):
            from .angebot import lieferzeit_text
            out.append(dict(x, wert=lieferzeit_text(self.kopf).rstrip("."), an=x["sicherheit"] == mf.SICHER))
        if ws_mail:
            x = fs.get("werkstoff") if (fs.get("werkstoff") or {}).get("wert") == ws_mail else None
            sicher = x["sicherheit"] if x else mf.PRUEFEN
            out.append(dict(feld="werkstoff", titel=mf.TITEL["werkstoff"], wert=ws_mail, sicherheit=sicher,
                            fundstelle=(x or {}).get("fundstelle") or str(wort or ""),
                            an=sicher == mf.SICHER, vorgabe=ws_vorgabe))
        return out

    def _mail_abgewaehlt(self, felder, mail_werte):
        """Mail-Werte ohne Häkchen zurücknehmen: Anfrage-Nr. leer, Lieferzeit wie in den Einstellungen (KI-001)."""
        if not felder or self.db.nur_lesen:
            return
        werte = {w["feld"]: w for w in mail_werte or ()}
        if "anfrage_nr" in felder and str(self.kopf.get("kundenreferenz") or "") == str(werte["anfrage_nr"]["wert"]):
            self.db.angebot_aendern(self.id, "kundenreferenz", None)
        if "termin" in felder:
            v = self.db.lieferzeit_vorgabe(self.kopf.get("datum"))
            for n, w in (("lieferzeit_wert", None), ("lieferzeit_art", v["lieferzeit_art"]),
                         ("lieferzeit_wert", v["lieferzeit_wert"]), ("lieferzeit_zusatz", v["lieferzeit_zusatz"])):
                try:            # erst den Wert leeren, dann Art und Wert der Einstellung (Wert passt zur Art)
                    self.db.angebot_aendern(self.id, n, w)
                except ValueError:
                    continue
        self.neu_laden()

    @diagnose.bedienschritt("STEP-Import")    # C-2026-009 Phase 7: Rechnungen je Bedienschritt
    def step_importieren(self, dateien=None, werkstoff=None, stueck=None, als_satz=None, kunde_waehlen=False,
                         formulare=None, referenz=None, hinweis=None, werkstoff_text=None, ersetzen=None,
                         fundstellen=None, modus=None):
        """STEP-Dateien messen und übernehmen. modus (Schnellimport 24.11.2026): schnellimport.MODUS_VOLL bzw.
        MODUS_SCHNELL, None = nach der Dateiwahl fragen bzw. Vorgabe (Art ändern misst immer vollständig). formulare: gelesene Anfrageformulare (W6b/W6c, dict text/ocr/unsicher):
        Stückzahlen je
        Artikelnummer bzw. Dateiname werden im Prüfdialog vorbelegt. als_satz: Mehrteilige Dateien als Satz anlegen (None = wie im
        Prüfdialog im Feld „Sätze“ eingetragen, ohne Rückfragen ja). kunde_waehlen: Kunde oben im Prüfdialog wählen
        (neues Angebot aus STEP, Plan Bedienung B1); referenz = Vorschlag der Anfrage-Nr. des Kunden (aus dem
        Ordnernamen, Plan Angebotsablauf V5). Alles Weitere fragt der Prüfdialog selbst (fehlende Profile,
        doppelte Artikel); danach eine ruhige Meldung mit Bericht, mit „Übernehmen und Angebot (PDF)“ gleich das PDF.
        Aus einer E-Mail der Anfrage (28.10.2026): hinweis = Zeilen „Aus E-Mail/Formular“ oben im Prüfdialog; werkstoff_text
        = Mailtext, ein dort eindeutig genannter Werkstoff (mail.werkstoff) ersetzt die Vorgabe. ersetzen = Position
        („Art ändern …“, Patrick 04.11.2026): nur ihr Körper wird gezeigt (Stückzahl wie die Position), die neuen
        Positionen ersetzen sie (Pos.-Nummer, Zusatzarbeiten und Arbeitsgänge bleiben, Rückgängig möglich)."""
        from . import importprofil
        ws_aus_mail, ws_vorgabe, ws_wort = False, None, None
        profil = self.importprofil()
        vorgaben = importprofil.vorgaben(profil)
        if werkstoff is None:       # Vorgabe für Rohre und Profile (Importprofil, Einstellung), Bleche bleiben offen
            werkstoff = vorgaben.get("werkstoff") or self.db.einstellung("step_werkstoff") or None
            werkstoff = werkstoff if werkstoff in self.k.werkstoffe else None
            hinweis = list(hinweis or ())
            if werkstoff_text:      # Werkstoff aus der E-Mail: nur eindeutig, sonst nur Hinweis
                from . import mail
                ws, wort, kandidaten = mail.werkstoff(werkstoff_text, self.db.zeilen("werkstoffe"), werkstoff)
                if ws and ws in self.k.werkstoffe:
                    ws_vorgabe, ws_wort = werkstoff, wort
                    werkstoff, ws_aus_mail = ws, True
                    hinweis.append(f"Werkstoff {ws} (aus „{wort}“)")
                elif wort:
                    hinweis.append(f"Werkstoff „{wort}“ nicht eindeutig ({', '.join(kandidaten[:4])}) – bitte wählen")
        flach_gemessen = self.flach_bis()
        from . import schnellimport
        if ersetzen is not None:
            modus = schnellimport.MODUS_VOLL
        uhr = __import__("time").perf_counter()
        # Ende A/B, im Rohr-Editor für die ersetzte Position gewählt, gilt auch beim Neu-Messen aus Art ändern bzw. dem
        # Knopf „STEP neu einlesen“ der anderen Editoren (Patrick 29.11.2026, Regel: alle Editoren)
        enden = (schneidweg.lesen(ersetzen.get("technik")) or {}).get("ende_a") if ersetzen is not None else None
        gemessen = self.step_messen(dateien, mit_ablage=True, zwischen=True, modus=modus, modus_waehlen=modus is None,
                                    enden=enden)
        if gemessen is None:
            return None
        messwerte, json_ablage = gemessen
        self._step_modus = getattr(self, "step_modus_zuletzt", None) or schnellimport.MODUS_VOLL
        self._step_mess_s = __import__("time").perf_counter() - uhr
        eigene = getattr(self, "nachmessung", None)
        try:
            mail_werte = self._mail_werte(fundstellen, werkstoff if ws_aus_mail else None, ws_vorgabe, ws_wort)
            return self._step_importieren(messwerte, json_ablage, dateien, werkstoff, stueck, als_satz, kunde_waehlen,
                                          formulare, referenz, hinweis, ws_aus_mail, profil, vorgaben, flach_gemessen,
                                          ersetzen, werkstoff_text, mail_werte)
        finally:
            if eigene is not None:
                eigene.beenden()
            if getattr(self, "nachmessung", None) is eigene:
                self.nachmessung = None

    def _step_importieren(self, messwerte, json_ablage, dateien, werkstoff, stueck, als_satz, kunde_waehlen,
                          formulare, referenz, hinweis, ws_aus_mail, profil, vorgaben, flach_gemessen, ersetzen,
                          werkstoff_text, mail_werte=None):
        """Rest von step_importieren nach der Messung (die Messung langsamer Teile läuft ggf. noch, N4)."""
        from . import importprofil
        dateien = list(getattr(self, "step_dateien_zuletzt", None) or dateien or [])
        pfade = {Path(d).name: str(d) for d in step.step_dateien(dateien)}
        for m in messwerte:             # STEP-Datei je Teil (virtuelles Bauteil beim Profilwechsel, step_schenkel)
            if m.get("datei") in pfade:
                m["_pfad"] = pfade[m["datei"]]
        if ersetzen is not None:        # Art ändern: nur der Körper der Position
            messwerte = step.nur_koerper(messwerte, step.herkunft(ersetzen), ersetzen)
            for m in messwerte:
                m["_stueck"], m["_uebernehmen"] = ersetzen.get("stueck") or 1, True
            hinweis = list(hinweis or ()) + [
                f"Art ändern: Pos. {ersetzen.get('pos') or ''} {ersetzen.get('artikel') or ''} – in der Spalte Art "
                "Blech, Rohr/Profil oder Dreh-/Frästeil wählen; Übernehmen ersetzt die Position"]
        # Artikel aus Bauteilnamen, Normteile abwählen, Anbauteile wie im Importprofil des Kunden
        from . import normteil_abgleich
        importprofil.anwenden(messwerte, profil, self._step_einstellungen(self.kopf.get("kundennr")),
                              normteil_abgleich.katalog_laden(self.db))
        from . import step_material         # Werkstoff aus den Material-Einträgen der STEP als Vorschlag (Paket 2)
        step_material.anwenden(messwerte, self.k.werkstoffe, werkstoff)
        if werkstoff == self.db.einstellung("step_werkstoff") and not vorgaben.get("werkstoff") \
                and self.db.einstellung("erp_werkstoff_vorwahl") != "nein":
            # Patrick 23.11.2026: Werkstoff je Profil nach dem EK vorwählen (Mail und Importprofil des Kunden gehen vor)
            from . import erp_anlegen
            erp_anlegen.vorauswahl(messwerte, self.k.profile, erp_anlegen.werkstoff_je_profil(self.db), werkstoff,
                                   stamm=self.db.zeilen("materialstamm"), k=self.k)
        if ws_aus_mail:                 # A-2026-006 P0-3 (F2): Werkstoff der Mail vor STEP-Material, Abweichung gelb
            from . import pdf_art
            pdf_art.mail_werkstoff(messwerte, werkstoff)
        if "anbau_weglassen" in vorgaben:
            for m in messwerte:
                m.setdefault("_anbau_weglassen", vorgaben["anbau_weglassen"])
        katalog_namen = [z["name"] for z in self.db.zeilen("zusatzarbeiten") if z.get("name")
                         and z.get("aktiv") != "nein"]
        self._step_zusatz = [n for n in vorgaben.get("zusatz") or () if n in katalog_namen]
        for m in messwerte:             # Importprofil: Zusatzarbeiten für alle Teile (Plan Angebotsablauf V4)
            if self._step_zusatz:
                m.setdefault("_zusatz", list(self._step_zusatz))
        if any("nietmutter" in str(n).lower() for n in self._step_zusatz):     # Einnietmuttern prüfen (247-Vergleich)
            from . import fertigbarkeit
            fertigbarkeit.markieren(messwerte, rechnen.maschine(self.kopf, self.k))
        formular_bericht, pdf_neu = None, None
        if formulare:                   # Stückzahlen aus dem Anfrageformular (Plan W6b/W6c, Formular gilt)
            from . import pdf_art
            # A-2026-006 P0-3 (F2): Zeichnungen auch bei einem Werkstoff aus der Mail lesen (Zeichnung geht vor,
            # Abweichung gelb)
            ws_zeilen = self.db.zeilen("werkstoffe")
            ws_formular = self.db.zeilen("werkstoffe")      # Werkstoff je Position aus dem Formular (31.10.2026)
            wahl = {}                   # Datei -> Wahl im Prüfdialog (pdf_art.AUTO, FORMULAR, ZEICHNUNG, NICHT)

            def anwenden():
                aktiv = [pdf_art.zusammen(f, wahl.get(f.get("datei"), f.get("wahl", pdf_art.AUTO))) if f.get("seiten") else f
                         for f in formulare]
                erg = pdf_art.anwenden(messwerte, aktiv, ws_zeilen, ws_formular)
                # Zeichnung/Formular kennen jetzt z. B. Einnietmuttern: Fertigbarkeit neu prüfen (nur Hinweis)
                from . import fertigbarkeit
                fertigbarkeit.markieren(messwerte, rechnen.maschine(self.kopf, self.k))
                n, unsicher = erg["formular"], erg["unsicher"]
                quelle = "der E-Mail" if all(f.get("mail") for f in formulare) else "dem Anfrageformular"
                return (f"Stückzahlen aus {quelle}: {n} Teil(e)"
                        + (f", davon {unsicher} unsicher (bitte prüfen)" if unsicher else "")
                        + (f"; ohne Treffer: {len(messwerte) - n}" if n < len(messwerte) else "")
                        + (f"; Werkstoff aus dem Formular: {erg['werkstoff']} Teil(e), bitte prüfen"
                           if erg.get("werkstoff") else "")
                        + (f"; aus Zeichnungen (Schriftfeld): {erg['zeichnung']} Teil(e), bitte prüfen"
                           if erg["zeichnung"] else "")
                        + (f"; Gewinde/Senkungen/Bearbeitung aus dem Formular: {erg['bearbeitung']} Teil(e) "
                           "(Vorschlag)" if erg.get("bearbeitung") else "")
                        + (f"; Staffel angefragt: {st} Teil(e) (erste Menge eingesetzt, sicher erkannte als Stufen)"
                           if (st := sum(1 for m in messwerte if m.get("_stueck_staffel"))) else "")
                        + (f"; Zeichnung weicht vom Formular ab: {ab} Teil(e) (gelb, es gilt das Formular)"
                           if (ab := sum(1 for m in messwerte if m.get("_stueck_zeichnung")
                                         or m.get("_werkstoff_zeichnung"))) else ""))

            def pdf_neu(datei, w):      # im Prüfdialog umgeschaltet: neu zuordnen, nichts neu lesen
                nonlocal formular_bericht
                wahl[datei] = w
                formular_bericht = anwenden()

            with tempo.abschnitt("STEP: Formular/Zeichnungen zuordnen"):
                formular_bericht = anwenden()
        # Art wie beim letzten Mal von Hand gewählt (Blech, Rohr/Profil, Dreh-/Frästeil; Patrick 04.11.2026), seit
        # A-2026-007 P4 je Kunde (Tabelle gelernt, Fingerabdruck v2), freigegebene für alle, dann der Altbestand
        from . import step_lernen
        step.arten_gelernt_anwenden(messwerte, step_lernen.arten_wirksam(self.db, self.kopf.get("kundennr"),
                                                                         self.db.einstellung(step.ART_GELERNT)))
        # Rollen der Konturen wie im STEP-Viewer von Hand gesetzt (Master-Auftrag 25.11.2026, nur Anzeige)
        from . import step_viewer
        step_viewer.rollen_gelernt_anwenden(messwerte, self.db.einstellung(step_viewer.ROLLE_GELERNT) or {})
        # Profil wie beim letzten Mal bei diesem Kunden von Hand gewählt (Optimierungsplan C3, automatisch, gelb)
        profil_regeln = self.db.einstellung(step.PROFIL_GELERNT) or {}
        step.profile_gelernt_anwenden(messwerte, profil_regeln.get(str(self.kopf.get("kundennr") or "")) or {},
                                      self.k.profile)
        # Bleche werden Zukaufteile (Dubletten aus dieser Liste); ohne zentrale Verwaltung nur im Angebot (23.11.2026)
        zk_stamm = self.zukauf_stamm()
        zukauf_liste = self.db.zukauf_artikel_liste() if zk_stamm else []
        # Bleche: Blech-Werkstoffe und Richtpreis wie im Blech-Editor (nie die Rohrlaser-Daten)
        blech_daten = dict(werkstoffe={z["blech_werkstoff_id"]: z for z in self.db.zeilen("blech_werkstoffe")
                                       if z.get("blech_werkstoff_id")},
                           laserdaten=self.db.zeilen("blechlaser"),
                           einst=self.db.blech_einstellungen())
        kopieren = self.db.einstellung("step_kopieren") == "ja"    # STEP-Dateien in den Angebotsordner
        with tempo.abschnitt("STEP: Vorprüfung"):
            fehlend, doppelt = step.vorpruefung(messwerte, self.positionen, self.k)
        neue_profile, erneut, pdf_danach = True, False, False   # ohne Dialog: Profile anlegen, Doppelte überspringen
        fertig_danach = False
        gelernt = None
        from . import schnellimport
        schnell = getattr(self, "_step_modus", None) == schnellimport.MODUS_SCHNELL
        nicht_gemessen = []
        if not self.f.stumm:        # Rohre und Bleche prüfen: je Teil übernehmen, Profil bzw. Zukaufartikel, Werkstoff
            from .step_dialog import StepPruefDialog
            # Stückzahl der Einzelteile im Dialog: 1 vorbelegt (Sätze zählt das Feld „Sätze“, Vorgabe 1 Satz)
            knick = {n: self.db.einstellung(f"knick_{n}") for n in ("z", "freistich", "k")}
            with tempo.abschnitt("STEP: Prüfdialog aufbauen"):
                dlg = StepPruefDialog(self, messwerte, self.k, werkstoff, 1 if stueck is None else stueck,
                                      zukauf_liste, blech_daten["werkstoffe"], knick, step_kopieren=kopieren,
                                      maschine_3d=dreid.kann_3d(rechnen.maschine(self.kopf, self.k)),
                                      kunden=self.db.zeilen("kunden") if kunde_waehlen else None,
                                      kundennr=self.kopf.get("kundennr"), kunde_gewechselt=lambda nr: self._step_kunde_gewechselt(nr, messwerte),
                                      vorpruefung=lambda: step.vorpruefung(messwerte, self.positionen, self.k),
                                      lernen=True, maschine=rechnen.maschine(self.kopf, self.k),
                                      zusatzarbeiten=katalog_namen, zusatz_vorgabe=vorgaben.get("zusatz"),
                                      referenz=(self.kopf.get("kundenreferenz") or referenz or "") if kunde_waehlen
                                      or referenz else None, hinweis=hinweis,
                                      pdf_formulare=[f for f in formulare or () if f.get("seiten")], pdf_neu=pdf_neu,
                                      vorhandene_artikel=[p.get("artikel") for p in self.positionen],
                                      flach_grenzen=(self.db.einstellung("flachstahl_bis") or 150,
                                                     self.db.einstellung("step_flach_laenge") or 3.0),
                                      blech_daten=blech_daten, aufteilen=self._aufteilen_messen,
                                      nachmessung=getattr(self, "nachmessung", None),
                                      profil_anlegen=None if self.fremd() or self.db.nur_lesen else self.abmessung_neu,
                                      mail_werte=mail_werte, nachmessen=self._koerper_nachmessen)
            if schnell:     # Schnellimport: Vorgaben des Prüfdialogs, kompakte Übersicht statt des Dialogs
                offen = dlg._nachmessung_offen() if dlg.nachmessung is not None else []
                if offen and dlg.nachmessung.laeuft():       # N4: langsame Teile wie beim Übernehmen abwarten
                    dlg.nachmessung.warten(self, len(offen))
                if offen:
                    dlg.nachmessung_pruefen()
                with tempo.abschnitt("STEP: Schnellübersicht vorbereiten"):
                    dlg.werte_schreiben()
                    # wie accept() im Prüfdialog: nie halbfertige Teile übernehmen (24.11.2026)
                    dlg.nicht_gemessen = step.ohne_nachmessung(dlg.messwerte) if dlg.nachmessung is not None else []
                    if dlg.nicht_gemessen:
                        dlg._baum_fuellen()
                        dlg.werte_schreiben()
                weiter = self._schnell_uebersicht(messwerte, fehlend, doppelt)
                if weiter == "voll":
                    self.f.meldung("STEP-Import: vollständig neu messen (mit 3D) …")
                    return self.step_importieren(dateien, None, stueck, als_satz, kunde_waehlen, formulare, referenz,
                                                 [h for h in hinweis or () if not h.startswith("Werkstoff")],
                                                 werkstoff_text, ersetzen, getattr(self, "_fundstellen", None),
                                                 modus=schnellimport.MODUS_VOLL)
                if weiter is None:
                    self.f.meldung("STEP-Import abgebrochen.")
                    return None
            elif dlg.exec() != QDialog.Accepted:
                self.f.meldung("STEP-Import abgebrochen.")
                return None
            nach = getattr(self, "nachmessung", None)
            if nach is not None and nach.ok():          # N4: endgültiges Messergebnis ablegen
                json_ablage = self._messung_ablegen(nach.ergebnis_json)
            kopieren = dlg.kopieren_haken.isChecked()
            nicht_gemessen = list(getattr(dlg, "nicht_gemessen", None) or ())     # 24.11.2026: nie halbfertig
            with tempo.abschnitt("STEP: Vorprüfung nach dem Prüfdialog"):
                fehlend, doppelt = step.vorpruefung(messwerte, self.positionen, self.k)
            neue_profile, erneut, pdf_danach = dlg.neue_profile_anlegen(), dlg.doppelte_eintragen(), dlg.pdf_danach
            fertig_danach = getattr(dlg, "fertig_danach", False)
            werkstoff = dlg.werkstoff
            if dlg.referenz_text() and dlg.referenz_text() != (self.kopf.get("kundenreferenz") or None):
                self.db.angebot_aendern(self.id, "kundenreferenz", dlg.referenz_text())     # V5
                self.neu_laden()
            self._mail_abgewaehlt(dlg.mail_abgewaehlt(), mail_werte)
            if kunde_waehlen and str(dlg.kundennr or "") != str(self.kopf.get("kundennr") or ""):
                self.kunde_waehlen(str(dlg.kundennr or ""))
                self.f.angebote.neu_laden()
                if self.flach_bis() != flach_gemessen:      # flache Teile gibt der Kunde anders vor: neu messen
                    self.f.meldung("Der gewählte Kunde gibt flache Teile anders vor (Importprofil) – die STEP-Dateien "
                                   "werden dafür neu gemessen.")
                    return self.step_importieren(dateien, None, stueck, als_satz, formulare=formulare,
                                                 referenz=referenz, hinweis=[h for h in hinweis or ()
                                                                             if not h.startswith("Werkstoff")],
                                                 werkstoff_text=werkstoff_text,
                                                 fundstellen=getattr(self, "_fundstellen", None))
            if getattr(dlg, "art_korrekturen", None) and not self.db.nur_lesen:      # N5: Prüfsammlung
                from . import art_korrekturen
                try:
                    art_korrekturen.merken(art_korrekturen.ordner(self.db.pfad), dlg.art_korrekturen)
                except OSError:
                    pass
            if not self.db.nur_lesen:       # STEP-Dateien der Problemteile fürs Support-Paket (Patrick 01.12.2026)
                from . import art_korrekturen
                try:
                    gruende = art_korrekturen.problem_dateien(getattr(dlg, "messwerte", messwerte),
                                                              getattr(dlg, "art_korrekturen", None))
                    if gruende:
                        quellen = {m["datei"]: Path(m["_pfad"]) for m in messwerte      # Pfad je Teil (oben)
                                   if m.get("datei") and m.get("_pfad")}
                        art_korrekturen.step_merken(art_korrekturen.ordner(self.db.pfad), quellen, gruende)
                except Exception as e:      # noqa: BLE001 – das Ablegen darf den Import nie stören
                    from . import protokoll
                    protokoll.warnung(f"STEP-Dateien für die Prüfsammlung: {type(e).__name__}: {e}")
            if not self.db.nur_lesen:       # Art und Zukauf-/Fertigungsteil von Hand fürs nächste Mal, je Kunde in
                from . import step_lernen, zukaufteile      # der Tabelle gelernt (A-2026-007 P4, Fingerabdruck v2)
                alle = getattr(dlg, "messwerte", messwerte)
                zk_neu = zukaufteile.entscheidungen(alle, step_lernen.zukauf_wirksam(
                    self.db, dlg.kundennr, self.db.einstellung(zukaufteile.GELERNT)))
                step_lernen.merken(self.db, dlg.kundennr, arten=getattr(dlg, "art_merken", None), zukauf=zk_neu,
                                   titel=step_lernen.titel(alle), angebot_id=self.id)
                step_lernen.angewendet(self.db, dlg.kundennr, alle)
            kunde_nr = str(dlg.kundennr or "")
            if kunde_nr and not self.db.nur_lesen:      # C3: Profil-Korrekturen als Regel des Kunden
                regeln = dict(self.db.einstellung(step.PROFIL_GELERNT) or {})
                neu_r = step.profile_gelernt_merken(regeln.get(kunde_nr) or {}, messwerte, self.k.profile)
                if neu_r != (regeln.get(kunde_nr) or {}):
                    regeln[kunde_nr] = neu_r
                    self.db.einstellung_setzen(step.PROFIL_GELERNT, regeln)
            if dlg.lernen_werte and not self.db.nur_lesen:      # B8: Korrekturen fürs nächste Mal
                gelernt = importprofil.merken(self.db, dlg.kundennr, dlg.lernen_werte)
        neue_profile = bool(fehlend) and neue_profile
        erneut = (bool(doppelt) and erneut) or ersetzen is not None     # Art ändern: gleiche Artikelnummer erneut
        mehr = step.mehrteilig(messwerte, mit_blechen=True)
        if als_satz is None:        # Prüfdialog: Feld „Sätze“ je Datei (leer = Einzelpositionen); ohne Dialog als Satz
            als_satz = self.f.stumm and not any("_saetze" in m for m in messwerte)
        with tempo.abschnitt("STEP: Stege messen"):
            stege_bericht = self._stege_messen(messwerte)
        m = rechnen.maschine(self.kopf, self.k)
        with tempo.abschnitt("STEP: Teile übernehmen"):
            uhr = tempo.weiter(None, "STEP: Übernehmen: Positionen bilden")   # Performance-Plan P2: Teilschritte
            erg = step.uebernehmen(messwerte, self.positionen, self.k, self.tabellen["gewinde"], m, werkstoff, stueck,
                                   neue_profile, erneut, saetze=list(mehr) if als_satz else (), zukauf_liste=zukauf_liste,
                                   fliessloch_laser=self.db.einstellung("fliessloch_laser"),
                                   bohren_laser=self.db.einstellung("bohren_laser"), blech_daten=blech_daten,
                                   biegerohr_faktor=self.db.einstellung("biegerohr_faktor"),
                                   zusatz_katalog=self.db.zeilen("zusatzarbeiten"),
                                   drehfraes_einst=self.db.drehfraes_einstellungen()
                                   if funktionen.an("funktion_zukauf", self.db) else None)
            uhr = tempo.weiter(uhr, "STEP: Übernehmen: Profile anlegen")
            self.db.profile_anlegen(erg["profile"])
            uhr = tempo.weiter(uhr, "STEP: Übernehmen: Zukaufartikel anlegen")
            if zk_stamm:
                neue_ids = {schl: self.db.zukauf_speichern(None, werte, bezuege, bemerkung="aus STEP-Import angelegt")
                            for schl, (werte, bezuege) in erg["zukauf_neu"].items()}
                neue_frei = {}
            else:       # nur im Angebot: je Schlüssel ein Preisstand, gleiche Teile = eine Bestellung
                neue_ids = {}
                neue_frei = {schl: self.db.zukauf_frei(werte, bezuege)
                             for schl, (werte, bezuege) in erg["zukauf_neu"].items()}
            tempo.weiter(uhr, None)
        from . import drehfraes
        df_neu = [w for w, _ in erg["zukauf_neu"].values() if w.get("artikeltyp") in drehfraes.ARTEN]
        bleche_neu = [b for w, b in erg["zukauf_neu"].values() if not vollmaterial.ist_voll(w)
                      and w.get("artikeltyp") not in drehfraes.ARTEN]
        voll_neu = len(erg["zukauf_neu"]) - len(bleche_neu) - len(df_neu)
        df_rp = sum(any(b.get("preise") for b in bz) for w, bz in erg["zukauf_neu"].values()
                    if w.get("artikeltyp") in drehfraes.ARTEN)
        if df_rp:
            erg["bericht"].append(f"{df_rp} Zukaufartikel (Dreh-/Frästeil) neu angelegt, EK = Richtpreis (Schätzung "
                                  "aus Arbeitsgängen, Material und Rüsten): bitte Fremdangebot einholen; "
                                  "Rechtsklick → „Richtpreis Dreh-/Frästeil …“ zeigt die Rechnung.")
        if len(df_neu) - df_rp:
            erg["bericht"].append(f"{len(df_neu) - df_rp} Zukaufartikel (Dreh-/Frästeil) neu angelegt, ohne EK: bitte "
                                  "beim Lieferanten anfragen und unter Zukaufartikel mit 'EK eintragen …' nachtragen.")
        ohne_ek = sum(not any(b.get("preise") for b in bezuege) for bezuege in bleche_neu)
        if voll_neu:
            erg["bericht"].append(f"{voll_neu} Zukaufartikel (Vollmaterial) neu angelegt, EK = Gewicht × €/kg "
                                  "(Vorgabe Tonnenpreis des Werkstoffs, bitte prüfen); Sägen als Zusatzarbeit.")
        if bleche_neu:
            erg["bericht"].append(f"{len(bleche_neu)} Zukaufartikel (Blech) neu angelegt" + (
                f", {ohne_ek} ohne EK (Blech-Werkstoff offen): bitte unter Zukaufartikel mit 'EK eintragen …' "
                "nachtragen." if ohne_ek else ", EK = Blech-Richtpreis (bitte durch das Angebot des Lieferanten "
                                              "ersetzen)."))
        if not zk_stamm:        # ohne zentrale Verwaltung: die Artikel stehen nur im Angebot
            erg["bericht"] = [t.replace("Zukaufartikel (", "Zukaufartikel im Angebot (").replace(
                "unter Zukaufartikel mit 'EK eintragen …'", "mit Zukaufteile … → „EK eintragen …“")
                if re.match(r"\d+ Zukaufartikel \(", t) else t for t in erg["bericht"]]
        katalog_erk = self.db.zeilen("zusatzarbeiten") \
            if werkstoff_text or any(p.get("_zeichnung_text") for p in erg["positionen"]) else ()
        from . import ki_auslesen, zeichnung_hinweise
        mit_zeichnung = any(p.get("_zeichnung_text") for p in erg["positionen"])
        ki_prof = self.db.zeilen("profile") if mit_zeichnung else ()
        ki_ws = self.db.zeilen("werkstoffe") if mit_zeichnung else ()
        for p in erg["positionen"]:
            z_text, z_quelle = p.pop("_zeichnung_text", None), p.pop("_zeichnung_quelle", None)
            reiben = p.pop("_reiben", None)
            if z_text and not ist_baugruppe(p):     # Zeichnung des Teils: Zusatzarbeiten + Einnietmuttern mit Anzahl
                zh = zeichnung_hinweise.lesen(z_text)   # GEO-010: Passung → Reiben mit Anzahl der Bohrungen
                p["arbeitsgaenge"] = zusatz_erkennung.text_merken(p.get("arbeitsgaenge"), z_text, katalog_erk,
                                                                  z_quelle or "Zeichnung",
                                                                  zeichnung_hinweise.zusatz_mengen(zh, reiben=reiben))
                fehlt = zeichnung_hinweise.nicht_abgedeckt(zh)
                if fehlt:
                    erg["bericht"].append(f"{p.get('artikel') or p.get('bezeichnung') or ''}: {fehlt}")
                # KI 2: Widersprüche STEP ↔ Zeichnung (Profil, Wand, Länge, Werkstoff) und – mit lokalem
                # Sprachmodell – weitere Zusatzarbeiten als Vorschlag
                ki_auslesen.import_pruefen(self.db, p, z_text, z_quelle or "Zeichnung", katalog_erk, ki_prof, ki_ws,
                                           erg["bericht"])
            if werkstoff_text and not ist_baugruppe(p):     # Anfrage-Mail: erkannte Zusatzarbeiten als Vorschlag (2a)
                p["arbeitsgaenge"] = zusatz_erkennung.text_merken(p.get("arbeitsgaenge"), werkstoff_text, katalog_erk,
                                                                  "E-Mail", ziel=dict(artikel=p.get("artikel")))
            for u in zusatz_erkennung.unbekannt(p):     # A-2026-006 P3: Anforderung ohne Zusatzarbeit im Katalog
                erg["bericht"].append(f"{p.get('artikel') or p.get('bezeichnung') or ''}: Anforderung nicht "
                                      f"zugeordnet – {u.get('text') or u.get('name')} ({u.get('quelle')}), bitte prüfen")
            verweis = p.pop("_zukauf", None)
            if verweis and not verweis.get("artikel_id") and verweis.get("neu") in neue_frei:
                p["zukauf"] = json.dumps([copy.deepcopy(neue_frei[verweis["neu"]])], ensure_ascii=False)
            elif verweis:
                aid = verweis.get("artikel_id") or neue_ids.get(verweis.get("neu"))
                p["zukauf"] = json.dumps([dict(artikel_id=aid, menge=1, stand=self.db.zukauf_stand(aid))],
                                         ensure_ascii=False)
            netz = p.pop("_netz", None)
            if schnell:     # Schnellimport: kein STEP-Körper (Netz hat nur Linienzüge), Modus und Erkennung merken
                netz = None
                i_q = schnellimport.koerper_finden(messwerte, step.herkunft(p) or {}) if step.herkunft(p) else None
                if i_q is not None:
                    from . import VERSION as _version
                    schnellimport.merken(p, messwerte[i_q], _version, self.k.profile)
            if ersetzen is not None:    # Art ändern: Pos.-Nummer, Zusatzarbeiten und Arbeitsgänge der alten Position
                p.update({f: ersetzen.get(f) for f in ("pos", "zusatz", "arbeitsgaenge", "satz", "muster")
                          if ersetzen.get(f) not in (None, "")})
                wahl = (schneidweg.lesen(ersetzen.get("technik")) or {}).get("ende_a")
                if wahl is not None and p.get("technik"):       # Wahl Ende A/B bleibt an der Position
                    p["technik"] = json.dumps(dict(schneidweg.lesen(p["technik"]), ende_a=wahl))
            with tempo.abschnitt("STEP: Positionen speichern"):
                pid = self.db.position_neu(self.id, p)
                if netz:
                    self.db.netz_speichern(pid, netz)
        if ersetzen is not None and erg["positionen"] and ersetzen.get("id"):
            self.db.positionen_loeschen([ersetzen["id"]])
            erg["bericht"].append(f"Pos. {ersetzen.get('pos') or ''}: Art geändert, alte Position ersetzt")
        self.db.protokoll_anhaengen(self.id, erg["protokoll"])
        alt = self.db.satz_daten(self.id)
        for satz, daten in (erg.get("satz_daten") or {}).items():    # Stöße je Satz für „Satz in 3D“
            self.db.satz_daten_speichern(self.id, satz, dict(alt.get(satz) or {}, **daten))
        with tempo.abschnitt("STEP: Angebot neu laden"):
            self.neu_laden()
        staffel_text = self._staffel_aus_anfrage(messwerte, werkstoff_text, erg)
        if staffel_text:
            erg["bericht"].append(staffel_text)
        if any(ist_baugruppe(p) for p in erg["positionen"]) and self.db.einstellung("gravur_artikel") == "ja":
            with tempo.abschnitt("STEP: Gravur vorgeben"):
                self.gravur_vorgeben({p["pos"] for p in erg["positionen"] if ist_baugruppe(p)}, erg["bericht"])
        if erg["positionen"] and self.gravur_kunde_hoehe():      # CALC-025: Kundenvorgabe Artikelnummer gravieren
            with tempo.abschnitt("STEP: Gravur nach Kundenvorgabe"):
                self.gravur_kunde({p["pos"] for p in erg["positionen"]}, erg["bericht"])
        if any(ist_baugruppe(p) for p in erg["positionen"]) and self.db.einstellung("schweiss_vk_step") == "ja":
            with tempo.abschnitt("STEP: Baugruppen vorkalkulieren"):
                self._vorkalkulieren({p["pos"] for p in erg["positionen"] if ist_baugruppe(p)}, erg["bericht"])
        if json_ablage:
            erg["bericht"].append(f"Messergebnis (JSON): {json_ablage}")
        if gelernt:
            erg["bericht"].append(gelernt)
        if formular_bericht:
            erg["bericht"].append(formular_bericht)
        if stege_bericht:
            erg["bericht"].append(stege_bericht)
        if kopieren:
            with tempo.abschnitt("STEP: Dateien in den Angebotsordner kopieren"):
                erg["bericht"].append(self._step_kopieren(getattr(self, "step_dateien_zuletzt", [])))
        text = f"{len(erg['positionen'])} Position(en) in das Angebot übernommen."
        if nicht_gemessen:
            weg = (f"{len(nicht_gemessen)} Teil(e) nicht übernommen, Messung nicht fertig (Bohrungen/Konturen fehlten): "
                   + ", ".join(nicht_gemessen[:6]) + (" …" if len(nicht_gemessen) > 6 else "")
                   + " – STEP erneut einlesen und die Messung abwarten.")
            text += " " + weg
            erg["bericht"].append(weg)
        aktion = None
        if len(self.positionen) == len(erg["positionen"]) and (self.db.einstellung("angebot_automatik") or "ja") \
                == "ja" and (not self.f.stumm or getattr(self.f, "automatik_testen", False)):
            # neues Angebot: Automationen Paket D (03.11.2026); in den übrigen Tests (stumm) aus
            from . import angebot_automatik
            with tempo.abschnitt("STEP: Automatik nach dem Import"):
                auto = angebot_automatik.nach_import(self, werkstoff_text)
            if auto["texte"]:
                text += " Automatisch: " + "; ".join(auto["texte"]) + "."
                erg["bericht"].append("Automatisch (Analyse → Automatik-Protokoll): " + "; ".join(auto["texte"]))
            erg["bericht"] += auto["bericht"]
            aktion = auto["aktion"]
        # ruhige Meldung statt Fenster (B1/B2); Einzelheiten hinter „Bericht …“ und im Meldungsverlauf. Offene
        # Bohrungen (Gewinde, Senkungen, Flowdrill): Knopf führt gleich zum Prüfen aller (Plan Angebotsablauf V3)
        # Z6 (Plan Zusatzarbeiten zusammenführen): alle offenen Punkte (Vorschläge und Bohrungen) im Fenster
        # „Zusatzarbeiten“, Reiter Offen, dieselbe Zählung wie der gelbe Knopf
        with tempo.abschnitt("STEP: offene Punkte suchen"):
            n_offen = self.offen_anzahl()
        if n_offen and not pdf_danach and not fertig_danach:
            text += f" {n_offen} offene{'r' if n_offen == 1 else ''} Punkt{'e' if n_offen != 1 else ''} " \
                    "(Vorschläge, Bohrungen) zu prüfen."
            aktion = ("Offene Punkte prüfen …", lambda: self.offene_pruefen())
        dateien, hinweise = list(erg.get("importbericht") or []), list(erg["bericht"])
        neu_ids = {(p.get("pos"), p.get("artikel")) for p in erg["positionen"]}
        self.f.meldung(text, aktion=aktion, bericht=(
            "STEP-Import", "\n".join(dateien + hinweise),
            lambda eltern, t, d=dateien, h=hinweise, n=neu_ids: self.importbericht_zeigen(t, d, h, n, eltern)))
        if fertig_danach:           # E1: Übernehmen und fertigstellen
            from . import angebot_automatik
            angebot_automatik.fertigstellen(self)
        elif pdf_danach:
            self.angebot_pdf()
        return erg

    def importbericht_zeigen(self, text, dateien, hinweise, neu_ids=(), eltern=None, dialog=True):
        """Bericht des STEP-Imports als Fenster (Paket S9): Kennzahlen, offene Punkte der neuen Positionen, Dateien
        und Hinweise; Klick springt zur Position, „Text kopieren“ wie bisher. dialog=False: nur bauen (Tests)."""
        from .step_importbericht import ImportberichtFenster
        neu = [r for r, p in enumerate(self.positionen) if (p.get("pos"), p.get("artikel")) in set(neu_ids)]
        m = self.pos_modell

        def status(r):
            return m.status[r] if r < len(m.status) else ""
        w = ImportberichtFenster(eltern or self, text, dateien, hinweise, self.positionen, neu, status,
                                 lambda r: self.zur_position(zeile=r))
        if dialog:
            w.show()
        return w

    def _schnell_uebersicht(self, messwerte, fehlend=(), doppelt=0):
        """Ergebnisübersicht des Schnellimports (schnellimport_dialog.UebersichtDialog): "uebernehmen", "voll"
        (vollständig importieren) oder None (abgebrochen)."""
        from .schnellimport_dialog import UebersichtDialog
        with tempo.abschnitt("STEP: Gegenprobe Rohre"):      # wie beim Übernehmen, Ergebnis wird dort weiterbenutzt
            step.kantteile_gegenprobe(messwerte)
            step.rohre_gegenprobe(messwerte, self.k.profile)
        dlg = UebersichtDialog(self, messwerte, self.k.profile, getattr(self, "_step_mess_s", None), doppelt, fehlend)
        if dlg.exec() != QDialog.Accepted:
            return None
        return dlg.ergebnis

    def _staffel_aus_anfrage(self, messwerte, werkstoff_text, erg):
        """Sicher erkannte Staffel der Anfrage als Stufen anlegen (Patrick 17.11.2026): Mengenzelle „50/100/250“ des
        Anfrageformulars genau für dieses Teil bzw. „Preise für 10 / 50 / 100 Stk“ in der Mail. Nur in einem neuen
        Angebot ohne Stufen; die Preise rechnet die Staffelseite wie bei jeder veralteten Stufe von selbst.
        Ergebnis: Text für den Bericht oder None."""
        from . import mail, staffeln
        je = {m["artikel"]: m["_stueck_staffel"] for m in messwerte
              if m.get("_stueck_staffel_sicher") and m.get("_stueck_staffel") and m.get("artikel")}
        mengen = [] if je else mail.staffel_mengen(werkstoff_text or "")
        if not (je or mengen) or len(self.positionen) != len(erg["positionen"]) or self.db.staffel_stufen(self.id):
            return None
        stufen, hinweis = staffeln.aus_anfrage(self.positionen, je, mengen)
        if not stufen:
            return f"Staffel angefragt: {hinweis}" if hinweis else None
        for zeilen in stufen:
            sid = self.db.staffel_stufe_neu(self.id, dict(bemerkung="aus der Anfrage"))
            for schl, menge in zeilen:
                self.db.staffel_neu(self.id, dict(schluessel=schl, menge=menge, stufe_id=sid))
        self.neu_laden()
        quelle = "Anfrageformular" if je else "E-Mail"
        werte = " / ".join(str(m) for m in (next(iter(je.values())) if je else mengen))
        return (f"Staffel aus der Anfrage angelegt ({quelle}): {len(stufen)} Stufen ({werte} Stück) – Preise unter "
                "Staffelpreise, bitte prüfen")

    def _step_einstellungen(self, kundennr):
        """Einstellungen für importprofil.anwenden; das Gelernte Zukauf-/Fertigungsteil je Kunde, freigegeben und
        Altbestand (step_lernen, A-2026-007 P4)."""
        from . import importprofil, step_lernen, zukaufteile
        e = {n: self.db.einstellung(n) for n in importprofil.EINSTELLUNGEN}
        e[zukaufteile.GELERNT] = step_lernen.zukauf_wirksam(self.db, kundennr, e.get(zukaufteile.GELERNT))
        return e

    def _step_kunde_gewechselt(self, kundennr, messwerte):
        """Prüfdialog (B1): Kunde gewechselt. Importprofil des neuen Kunden auf die Messwerte anwenden (Benennung,
        Normteile, Zusatzarbeiten) und (Werkstoff-Vorgabe, Zusatzarbeiten) liefern. Der Angebotskopf folgt erst beim
        Übernehmen."""
        from . import importprofil
        profil = importprofil.fuer_kunde(self.db, kundennr)
        from . import normteil_abgleich, step_lernen
        importprofil.anwenden(messwerte, profil, self._step_einstellungen(kundennr),
                              normteil_abgleich.katalog_laden(self.db))
        # Art wie bei diesem Kunden von Hand gewählt (A-2026-007 P4): gelernte Arten des alten Kunden zurücknehmen,
        # von Hand Umgestelltes bleibt
        step.arten_gelernt_zuruecknehmen(messwerte)
        step.arten_gelernt_anwenden([m for m in messwerte if not m.get("_art_gelernt")],
                                    step_lernen.arten_wirksam(self.db, kundennr, self.db.einstellung(step.ART_GELERNT)))
        step.profile_gelernt_zuruecknehmen(messwerte)        # C3: Regeln des neuen Kunden statt des alten
        step.profile_gelernt_anwenden(messwerte, (self.db.einstellung(step.PROFIL_GELERNT) or {}).get(
            str(kundennr or "")) or {}, self.k.profile)
        ws = importprofil.vorgaben(profil).get("werkstoff") or self.db.einstellung("step_werkstoff") or None
        # Zusatzarbeiten des alten Importprofils durch die des neuen ersetzen, von Hand gewählte bleiben (V4)
        katalog = {z["name"] for z in self.db.zeilen("zusatzarbeiten") if z.get("name") and z.get("aktiv") != "nein"}
        alt = getattr(self, "_step_zusatz", [])
        neu = [n for n in importprofil.vorgaben(profil).get("zusatz") or () if n in katalog]
        for m in messwerte:
            liste = [n for n in m.get("_zusatz") or () if n not in alt]
            liste += [n for n in neu if n not in liste]
            if liste:
                m["_zusatz"] = liste
            else:
                m.pop("_zusatz", None)
        self._step_zusatz = neu
        return (ws if ws in self.k.werkstoffe else None), neu

    def _virtuell_messen(self, pfad, ziel):
        """Eine STEP-Datei mit STEP-Import.exe --stege ziel messen (Winkel/U aus größerem Profil als virtuelles
        Bauteil, step_messung/step_schenkel). Ergebnis: Messwerte je Körper (mit 3D-Netz) oder None."""
        befehl = step.messprogramm(self.f.programmordner)
        if befehl is None or not Path(pfad).is_file():
            return None
        with tempfile.TemporaryDirectory() as tmp:
            ausgabe, netze = Path(tmp) / "messwerte.txt", Path(tmp) / "netze"
            if not self._messen(befehl + [str(pfad), "--ausgabe", str(ausgabe), "--netze", str(netze), "--stege", ziel,
                                          "--flachstahl-bis", str(self.flach_bis())]
                                + step_einstellungen.mess_argumente(self.db), 1, ausgabe) or not ausgabe.exists():
                return None
            return step.lade_netze(step.lies_messwerte(ausgabe), netze)

    def _aufteilen_messen(self, m, punkte=None):
        """Vorschlag N3 (Knopf „Aufteilen“ im Prüfdialog): Körper m (gelb „mehrere Teile in einem Körper“) mit
        STEP-Import.exe --aufteilen an Muttern/Kugeln trennen und die Teile messen. Ergebnis: Messwerte der Teile
        (step.aufgeteilt, Normteile markiert) oder None, wenn nichts zu trennen ist."""
        befehl = step.messprogramm(self.f.programmordner)
        pfad = m.get("_pfad")
        if befehl is None or not pfad or not Path(pfad).is_file():
            return None
        with tempfile.TemporaryDirectory() as tmp:
            ausgabe, netze = Path(tmp) / "messwerte.txt", Path(tmp) / "netze"
            self._messen(befehl + [str(pfad), "--ausgabe", str(ausgabe), "--netze", str(netze), "--aufteilen",
                                   str(int(float(m.get("koerper") or 0))), "--flachstahl-bis", str(self.flach_bis())]
                         + (["--aufteilen-an", ";".join(",".join(f"{x:.4f}" for x in p) for p in punkte)]
                            if punkte else [])
                         + step_einstellungen.mess_argumente(self.db), 1, ausgabe)
            return step.aufteilen_ergebnis(m, ausgabe, netze)

    def _koerper_nachmessen(self, m):
        """A-2026-007 P1c (Prüfdialog, Konzept 3.2): Körper m aus seiner STEP-Datei mit STEP-Import.exe --koerper neu
        messen, voll (--normteile-voll: auch ein Normteil laut Name bekommt Rohr-, Blech- und Konturmessung) und mit
        dem Pool aller Arten. Im Vordergrund mit Fortschritt wie „Aufteilen“. Ergebnis: Messwerte (dict) oder None."""
        befehl = step.messprogramm(self.f.programmordner)
        pfad, nr = m.get("_pfad"), str(m.get("koerper") or "").split(".")[0]
        if befehl is None or not pfad or not Path(pfad).is_file() or not nr.isdigit():
            return None
        with tempfile.TemporaryDirectory() as tmp:
            ausgabe, netze = Path(tmp) / "messwerte.txt", Path(tmp) / "netze"
            ok = self._messen(befehl + [str(pfad), "--ausgabe", str(ausgabe), "--netze", str(netze), "--koerper", nr,
                                        "--normteile-voll", "--flachstahl-bis", str(self.flach_bis())]
                              + step_einstellungen.mess_argumente(self.db), 1, ausgabe)
            if not ok or not ausgabe.exists():
                return None
            neu = step.lade_netze(step.lies_messwerte(ausgabe), netze)
        return neu[0] if neu else None

    def _stege_messen(self, messwerte):
        """Winkel/U, für die im Prüfdialog ein größeres Profil gleicher Form gewählt ist (Patrick 26.10.2026: „ein
        virtuelles Bauteil anlegen“): Teil + Stege 2 mm des größeren Profils neu messen und die Messwerte ersetzen;
        ohne Messung (Datei fehlt, Enden nicht eben) rechnet die Übernahme mit der Formel. Ergebnis: Berichtzeile."""
        auftraege = {}
        for i, m in enumerate(messwerte):
            if m.get("fehler") or not step.gewaehlt(m) or not m.get("_pfad") or not m.get("_profil"):
                continue
            pr = self.k.profile.get(m["_profil"]) or opt.profil_aus_name(m["_profil"])
            ziel = step.stege_ziel(m, pr)
            if ziel:
                auftraege.setdefault((m["_pfad"], ziel), []).append(i)
        gemessen, formel = 0, 0
        for (pfad, ziel), liste in auftraege.items():
            neu = {str(z.get("koerper")): z for z in self._virtuell_messen(pfad, ziel) or ()}
            for i in liste:
                z = neu.get(str(messwerte[i].get("koerper")))
                if z and step.virtuell_einsetzen(messwerte[i], z):
                    gemessen += 1
                else:
                    formel += 1
        if not gemessen and not formel:
            return None
        return (f"Winkel/U aus größerem Profil: {gemessen} Teil(e) als Bauteil mit Stegen 2 mm gemessen"
                + (f", {formel} mit der Formel gerechnet (Enden nicht eben oder Messung nicht möglich)" if formel else ""))

    def _step_kopieren(self, dateien):
        """STEP-Dateien in den Unterordner STEP des Angebotsordners kopieren. Ergebnis: Zeile für den Bericht."""
        try:
            ziel = self.f.angebot_ordner(self.kopf) / angebotsordner.STEP_ORDNER
        except OSError as e:
            return f"STEP-Dateien nicht kopiert: {e}"
        kopiert, fehler = angebotsordner.step_kopieren(dateien, ziel)
        text = f"{kopiert} STEP-Datei(en) nach {ziel} kopiert"
        return text + (" (nicht kopiert: " + "; ".join(fehler) + ")" if fehler else "")

    def _messung_ablegen(self, ergebnis):
        """Messergebnis im JSON-Format (versioniert, siehe step_messung/step_ergebnis.py) in die Ablage kopieren:
        '<Angebot> STEP-Messung <Datum Uhrzeit>.json'. Im Selbsttest (stumm) nicht. Ergebnis: Pfad oder None."""
        if self.f.stumm or not ergebnis.exists():
            return None
        ziel = self._ziel(f"STEP-Messung {datetime.datetime.now():%Y-%m-%d %H%M%S}", ".json")
        if ziel is None:
            return None
        try:
            ziel.write_bytes(ergebnis.read_bytes())
        except OSError as e:
            self.f.meldung(f"Messergebnis (JSON) nicht gespeichert: {fehler_text(e)}")
            return None
        return ziel

    def editor_oeffnen(self, r):
        """Editor der Position in Zeile r: Baugruppe, Blech-Editor oder Schneidweg-Rechner (Teile-Editor); False, wenn
        die Position keinen hat."""
        if not 0 <= r < len(self.positionen):
            return False
        p = self.positionen[r]
        if ist_baugruppe(p):
            self.baugruppe_bearbeiten([r])
        elif ist_zukaufteil(p) and blech.lesen(p.get("technik")):
            self.blech_bearbeiten(r)
        elif ist_zukaufteil(p) and drehfraes_preis.lesen(p.get("technik")):
            self.drehfraes_bearbeiten(r)
        elif not kein_laserteil(p) and p.get("profil_id") in self.k.profile:
            self.schneidweg_berechnen(r)
        else:
            self.f.meldung("Für diese Position gibt es keinen Teile-Editor (kein Laserteil).", fehler=True)
            return False
        return True

    def step_viewer_position(self, zeile=None):
        """STEP-Datei der Position im STEP-Viewer öffnen (Master-Auftrag 24.11.2026). Ergebnis: Fenster oder None."""
        if zeile is None:
            i = self.pos_ansicht.currentIndex()
            zeile = i.row() if i.isValid() else None
        if zeile is None or not 0 <= zeile < len(self.positionen):
            return None
        p = self.positionen[zeile]
        datei = (step.herkunft(p) or {}).get("datei") or virtuell.technik_lesen(p).get("step_datei")
        if not datei or not Path(datei).is_file():
            self.f.meldung("STEP-Viewer: Zu dieser Position ist keine STEP-Datei mehr vorhanden (nur Teile aus dem "
                           "STEP-Import, Datei am alten Ort).", fehler=True)
            return None
        return self.f.step_viewer(datei, stelle="Position › STEP-Viewer")

    def ansicht_3d(self, zeile=None):
        if self.f.stumm:
            return self._ansicht_3d(zeile)
        return self._nur_einmal("3d", lambda: self._ansicht_3d(zeile))

    def _ansicht_3d(self, zeile=None):
        """3D-Ansicht der Positionen: Teile aus dem STEP-Import und (Patrick 12.11.2026) selbst angelegte Teile mit
        dem Modell aus den Eingaben ihres Editors; zeigt zuerst die markierte Position."""
        from .step_dialog import Positionen3DDialog
        netze = self.db.netze(self.id)
        if not netze and not any(self.eingaben_netz(p) for p in self.positionen):
            self.f.meldung("3D-Ansicht: In diesem Angebot gibt es keine Teile mit 3D-Daten (STEP-Import oder Eingaben "
                           "im Schneidweg-Rechner bzw. Blech-Editor).", fehler=True)
            return None
        if zeile is None:
            i = self.pos_ansicht.currentIndex()
            zeile = i.row() if i.isValid() else 0
        d = Positionen3DDialog(self, self.positionen, netze, zeile, bearbeiten=self.editor_oeffnen,
                               erzeugen=self.eingaben_netz)
        if not self.f.stumm:
            d.exec()
            self._fenster_freigeben(d)
        return d

    def satz_3d(self, zeile=None, satz=None, dialog=None):
        """Fenster „Satz in 3D“ (satz3d.py) für den Satz der markierten Position (ohne Satz: der einzige Satz des
        Angebots bzw. Auswahl). Mit OK: Längsnähte, Steckverbindungen (Schlitze, Nasen, Länge, Schneidweg) und die
        Daten des Satzes speichern. dialog(d) bedient das Fenster statt exec (Tests). Ergebnis: True = gespeichert."""
        from .satz3d import Satz3dDialog, saetze, satz_teile
        if satz is None:
            if zeile is None:
                i = self.pos_ansicht.currentIndex()
                zeile = i.row() if i.isValid() else None
            if zeile is not None and 0 <= zeile < len(self.positionen):
                satz = self.positionen[zeile].get("satz")
            alle = saetze(self.positionen)
            if not satz and len(alle) == 1:
                satz = alle[0]
            elif not satz and alle and not self.f.stumm:
                satz, ok = QInputDialog.getItem(self, "Satz in 3D", "Satz:", alle, 0, False)
                satz = satz if ok else None
            if not satz:
                if not alle:
                    self.f.meldung("Satz in 3D: Im Angebot gibt es keinen Satz (Teile mit Eintrag in der Spalte Satz, "
                                   "z. B. aus dem STEP-Import einer Baugruppe).", fehler=True)
                return False
        teile = [self.positionen[i] for i in satz_teile(self.positionen, satz)]
        bg = next((r for r, q in enumerate(self.positionen) if ist_baugruppe(q) and q.get("satz") == satz), None)
        if bg is not None or any(q.get("bg_knoten") for q in teile):
            self.f.meldung(f"Satz {satz} ist eine Schweißbaugruppe: Steckverbindungen und 3D im Editor der "
                           "Schweißbaugruppe.")
            return self.baugruppe_bearbeiten([bg if bg is not None else self.positionen.index(teile[0])],
                                             dialog=dialog)
        d = Satz3dDialog(self, satz, self.positionen, self.k.profile, self._vk_einstellungen(), self.db.netze(self.id),
                         self.db.satz_daten(self.id).get(satz), nur_lesen=bool(self.fremd() or self.db.nur_lesen))
        d.editor_fabrik = self._editor_im_hintergrund       # S8: Konturen am Teil im 3D bearbeiten
        self._art_knopf_einbauen(d, satz_teile(self.positionen, satz))
        self._zusatz_knopf_einbauen(d, satz_teile(self.positionen, satz))
        if (dialog(d) if dialog else teile_editor.ausfuehren(d)) != QDialog.Accepted or not d.ergebnis or d.nur_lesen:
            return False
        vorab = self._konturen_anwenden(d.ergebnis.get("technik"))       # S8: im 3D bearbeitete Teile zuerst
        vorab += self.teilen_anwenden(d.ergebnis)
        self.naehte_schreiben(d.ergebnis["naehte"])
        if "muster" in d.ergebnis:          # Häkchen „Satz als Muster“: alle Teile des Satzes
            for q in teile:
                self.db.position_aendern(q["id"], "muster", d.ergebnis["muster"])
        # Beschreibung des Bauteil-Generators bleibt (Satz per Text ändern), alles andere kommt aus dem Fenster
        # ebenso die Konstruktion des Rahmen- und Gestellgenerators (Konstruktion bearbeiten)
        alt_sd = self.db.satz_daten(self.id).get(satz) or {}
        self.db.satz_daten_speichern(self.id, satz, dict(d.ergebnis["daten"], **{
            k: alt_sd[k] for k in ("generator", "konstruktion") if alt_sd.get(k)}))
        hinweise = vorab + self.stecken_anwenden(d.ergebnis["stecken"]) + self.knicke_anwenden(d.ergebnis.get("knicke"))
        hinweise += self.familien_aus_baugruppe(d.ergebnis.get("familien"))
        if d.ergebnis.get("saetze"):        # Anzahl Sätze geändert (31.10.2026): Stückzahlen folgen
            self.neu_laden()
            n = d.ergebnis["saetze"]
            if self.saetze_anwenden(satz, n):
                hinweise.append(f"Anzahl Sätze: {n}, Stückzahlen angepasst.")
        self.neu_laden()
        hinweise += self.einkauf_anwenden(d.ergebnis.get("einkauf"), satz=satz)
        hinweise += [t.strip() for t in (self._zusatz_editor_anwenden(d),) if t]      # Fenster im Editor (Z4)
        hinweise += [t.strip() for t in (self.zusatz_3d_anwenden(pid, z) for pid, z in
                                         (d.ergebnis.get("zusatz_neu") or {}).items()) if t]      # CAD-009
        n = len(d.ergebnis["naehte"])
        self.f.meldung(f"Satz {satz} gespeichert." + (f" Längsnaht für {n} Teil(e) gesetzt." if n else "")
                       + "".join(f" {h}" for h in hinweise))
        self._nach_editor_umwandeln(d, satz=satz)
        return True

    def _teilergebnis(self, ausgabe_datei, anzahl):
        """Nach Abbruch: gibt es schon gemessene Dateien, gehen sie gleich in den Prüfdialog (R9, Patrick 07.11.2026:
        keine Rückfrage; dort verwirft „Abbrechen“ sie wieder)."""
        try:
            text = ausgabe_datei.read_text(encoding="utf-8") if ausgabe_datei else ""
            if text and not text.endswith("\n"):       # beim Abbruch halb geschriebene Zeile weglassen
                text = text[:text.rfind("\n") + 1]
                ausgabe_datei.write_text(text, encoding="utf-8")
            zeilen = text.splitlines()[1:]
        except OSError:
            zeilen = []
        n = len({z.split("\t", 1)[0] for z in zeilen if z.strip()})
        if not n or self.f.stumm:
            return False
        self.f.meldung(f"Messung abgebrochen: {n} von {anzahl} Dateien sind gemessen und stehen im Prüfdialog "
                       "(dort „Abbrechen“ verwirft sie).")
        return True

    def _messen(self, befehl, anzahl, ausgabe_datei=None, zwischen=None, hinweis=None, vorschau=None):
        """Messung als eigener Prozess mit Fortschrittsanzeige (Datei, Körper, Restzeit). True = Messung beendet
        oder nach Abbruch die schon gemessenen Dateien übernehmen (stehen in ausgabe_datei). zwischen = {} (N4): meldet
        die Messung ZWISCHENSTAND, kehrt es gleich zurück, der Prozess läuft weiter (zwischen["proz"]).
        vorschau = (Messprogramm, Dateien): sofortige 3D-Vorschau im Fortschrittsfenster (sofort3d, 01.12.2026), ein
        eigener Prozess neben der Messung; nur Bild, die Messwerte kommen weiter allein aus der Messung."""
        from . import sofort3d
        proz = QProcess(self)
        text = "STEP-Dateien werden gemessen …" + (f"\n{hinweis}" if hinweis else "")
        if vorschau and not self.f.stumm and sofort3d.an(self.db):
            fortschritt = sofort3d.ImportFenster(text, "Abbrechen", 0, anzahl, self)
            cache = befehl[befehl.index("--cache") + 1] if "--cache" in befehl else None
            fortschritt.vorschau_starten(vorschau[0], vorschau[1], cache)
        else:
            fortschritt = QProgressDialog(text, "Abbrechen", 0, anzahl, self)
        fortschritt.setWindowModality(Qt.WindowModal)
        fortschritt.setMinimumDuration(0 if getattr(self.f, "step_drop_laeuft", False) else 300)   # nach einem Drop gleich zeigen
        schleife = QEventLoop()
        start, stand = time.monotonic(), dict(fertig=0, aus_speicher=0)

        def restzeit():
            n = stand["fertig"] - stand["aus_speicher"]
            if n < 1 or stand["fertig"] >= anzahl:
                return ""
            s = (time.monotonic() - start) / n * (anzahl - stand["fertig"])
            return f"\nRestzeit etwa {s / 60:.0f} min" if s >= 90 else f"\nRestzeit etwa {max(5, round(s, -1)):.0f} s"

        ruhe = dict(zuletzt=time.monotonic(), grenze=messung_ruhe_s(befehl))

        def ausgabe():
            ruhe["zuletzt"] = time.monotonic()
            for z in bytes(proz.readAllStandardOutput()).decode("utf-8", "replace").splitlines():
                if z.strip() == "ZWISCHENSTAND" and zwischen is not None:
                    stand["zwischen"] = True
                    schleife.quit()
                    return
                if z.startswith("ZEITEN "):     # Tempo-Protokoll der Messung (step_messen._zeiten_melden)
                    try:
                        stand["zeiten"] = json.loads(z[7:])
                    except ValueError:
                        pass
                    continue
                if z.startswith("{"):           # je Körper (Messung mit Zeitlimit)
                    try:
                        d = json.loads(z)
                        text = f"Datei {d['datei']} von {d['dateien']}: {d['name']}"
                        if d.get("koerper"):
                            text += f"\nKörper {d['koerper']} von {d['koerper_n']}"
                        if d.get("phase"):      # Schritt der Messung (Master-Auftrag 21.11.2026)
                            text += f"\nSchritt: {d['phase']}"
                        if d.get("kopien"):
                            text += f"\n{d['kopien']} gleiche Körper übernehmen die Messung ihres Vorbilds"
                        fortschritt.setLabelText(text + restzeit() + (f"\n{hinweis}" if hinweis else ""))
                    except (ValueError, KeyError, TypeError):
                        pass
                elif z.startswith("[") and "/" in z:
                    try:
                        stand["fertig"] = int(z[1:z.index("/")])
                        if z.endswith("aus dem Zwischenspeicher"):
                            stand["aus_speicher"] = stand["fertig"]
                        fortschritt.setValue(stand["fertig"] - 1 if stand["fertig"] < anzahl else anzahl - 1)
                        fortschritt.setLabelText(z + restzeit() + (f"\n{hinweis}" if hinweis else ""))
                    except ValueError:
                        pass
        proz.readyReadStandardOutput.connect(ausgabe)
        proz.finished.connect(schleife.quit)
        proz.errorOccurred.connect(lambda _: schleife.quit())
        abgebrochen, zeitlimit = [], []
        fortschritt.canceled.connect(lambda: (abgebrochen.append(1), proz.kill()) if proz.state() != QProcess.NotRunning else None)

        def waechter_pruefen():
            # Systemaudit SYS-020: auch ohne Benutzer endet jede Messung (Fenster offen, niemand am Platz)
            if proz.state() != QProcess.NotRunning and time.monotonic() - ruhe["zuletzt"] > ruhe["grenze"]:
                zeitlimit.append(1)
                proz.kill()
        waechter = QTimer(self)
        waechter.setInterval(int(min(5000, max(50, ruhe["grenze"] * 250))))
        waechter.timeout.connect(waechter_pruefen)
        waechter.start()
        umgebung = proz.processEnvironment()
        umgebung.insert("PYTHONIOENCODING", "utf-8")
        proz.setProcessEnvironment(umgebung)
        proz.start(befehl[0], befehl[1:])
        if proz.state() != QProcess.NotRunning or proz.waitForStarted(5000):
            schleife.exec()
        waechter.stop()
        if stand.get("zwischen") and proz.state() != QProcess.NotRunning:     # N4: weiter im Hintergrund
            fortschritt.canceled.disconnect()
            proz.readyReadStandardOutput.disconnect()
            fortschritt.close()
            zwischen["proz"] = proz
            zwischen["ruhe_s"] = ruhe["grenze"]     # das Zeitlimit gilt auch im Hintergrund (Nachmessung)
            return True
        fortschritt.close()     # close() meldet auch 'canceled', darum zählt nur ein Abbruch bei laufender Messung
        if getattr(fortschritt, "erstes_bild_s", None) is not None:
            stand["erstes_bild_s"] = fortschritt.erstes_bild_s
        step_messung_protokollieren(time.monotonic() - start, anzahl, stand, befehl, abgebrochen or zeitlimit)
        if zeitlimit and not abgebrochen:
            from . import protokoll
            text = (f"STEP-Messung beendet: {ruhe['grenze'] / 60:.0f} Minuten ohne Rückmeldung – nicht messbar "
                    "(Zeitlimit). Schon gemessene Dateien werden übernommen.")
            protokoll.warnung(text)
            self.messung_zeitlimit = text
            if not self.f.stumm and QApplication.platformName() != "offscreen":
                bausteine.warnen(self, "STEP-Messung", text)
            return self._teilergebnis(ausgabe_datei, anzahl)
        if abgebrochen:
            return self._teilergebnis(ausgabe_datei, anzahl)
        if proz.exitStatus() != QProcess.NormalExit or proz.exitCode() not in (0, 1):
            fehler = bytes(proz.readAllStandardError()).decode("utf-8", "replace")[-800:]
            bausteine.warnen(self, "STEP-Import", f"Die Messung ist fehlgeschlagen (Rückgabewert {proz.exitCode()})."
                             + (f"\n\n{fehler}" if fehler else ""))
            return False
        return True
