"""Reiter 'Nachkalkulation' im Angebot: Ist-Werte nach dem Auftrag erfassen und mit der Kalkulation vergleichen."""
import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from . import angebot_ui, baugruppe, bausteine, nachkalk_rueckmeldung as nr, reklamation, stil
from . import nachkalkulation as nk
from .spaltenbreite import AutoGroesse
from .stil import GRUEN, GRUEN_FLAECHE, ROT, ROT_FLAECHE
from .stammdaten import zahl_als_text, zahl_aus_text

VERGLEICH_SPALTEN = [("Kostenart", "text", None, 230), ("Einheit", "einheit", None, 60),
                     ("Menge Soll", "soll_menge", 2, 85), ("Menge Ist", "ist_menge", 2, 85),
                     ("Soll [€]", "soll", 2, 90), ("Ist [€]", "ist", 2, 90), ("Abweichung [€]", "abweichung", 2, 95),
                     ("Abweichung [%]", "prozent", 1, 90), ("Erfasst / Quelle", "quelle", None, 150)]
SUMMEN = ("Einzelkosten", "Erlös", "Deckungsbeitrag (Erlös − Einzelkosten)")   # die drei Zeilen unter den Kostenarten
MEHR_IST_GUT = SUMMEN[1:]               # Erlös und Deckungsbeitrag: mehr Ist ist besser (Farbe umgekehrt)
# Doppelklick auf eine Zeile des Vergleichs öffnet den Unterreiter, in dem ihr Ist eingetragen wird
ZEILE_BEREICH = {"Material": "Material", "Laserzeit": "Fertigung", "Rüsten + Stangenwechsel": "Fertigung",
                 "Erlös": "Zusatzkosten"}
GRUPPEN_TITEL = ("Profil-ID", "Werkstoff-ID", "Stangenlänge [mm]", "Stangen Soll", "Stangen Ist",
                 "EK-Meterpreis Soll [€/m]", "EK-Meterpreis Ist [€/m]")
TEILE_TITEL = ("Pos.", "Soll [s/Teil]", "Ist [s/Teil]", "Profil-ID", "Schneiddaten")
TEIL_IST = 2            # editierbare Spalte der Laufzeit je Teil (UI 2.0: Soll vor Ist wie überall)
RUECK_FLAECHE = "#E8F0FA"     # Ist-Wert aus den Rückmeldungen des Auftrags (K1)
EINGABE = {4: ("stangen", True), 6: ("meterpreis", False)}   # editierbare Spalten: (Schlüssel in ist, ganze Zahl)
# Schweißbaugruppen: Spalte -> (Feld in ist['baugruppen'][ID] oder None, Titel); Ist-Spalten und Grund editierbar
BG_SPALTEN = [(None, "Baugruppe")] + [x for n, titel, e, _ in nk.BG_FELDER
                                      for x in ((None, f"{titel} Soll [{e}]"), (n, f"{titel} Ist [{e}]"))] + [
    ("grund", "Abweichungsgrund"), (None, "Schweißen Soll [min/m Naht]"), (None, "Schweißen Ist [min/m Naht]")] + [
    x for n, titel, *_ in nk.BG_TEILE for x in ((None, f"{titel} Soll [h]"), (n, f"{titel} Ist [h]"))] + [
    x for n, titel, e, _ in nk.BG_GRUPPEN for x in ((None, f"{titel} Soll [{e}]"), (n, f"{titel} Ist [{e}]"))]
# Unterteilung (davon Rüsten/Positionieren/Verputzen, Mechanik/Oberfläche) nur mit „Details“ (UI 2.0 Phase C)
BG_DETAIL_AB = len(BG_SPALTEN) - 2 * (len(nk.BG_TEILE) + len(nk.BG_GRUPPEN))


FELDER_FERTIGUNG = ("laser_h", "ruest_min")     # Felder im Unterreiter Fertigung, die übrigen unter Zusatzkosten
# Karten im Unterreiter Zusatzkosten (UI 2.0 Phase C): Titel -> Felder aus nk.FELDER
KARTEN_ZUSATZ = (("Kosten", ("zusatz", "zukauf", "sonstiges", "fracht")), ("Ausschuss", ("ausschuss", "ausschuss_stk")),
                 ("Erlös", ("erloes",)))
LEISTE_TIPPS = {
    "db_soll": "Erlös Soll − Einzelkosten Soll (Erlös Soll = Summe netto des verschickten Angebots)",
    "db_ist": "Erlös Ist − Einzelkosten Ist; leere Ist-Werte zählen wie kalkuliert",
    "abweichung": "Deckungsbeitrag Ist − Soll (negativ = weniger verdient als kalkuliert)",
    "einzel_soll": "Einzelkosten laut Schnittplan und Kalkulation, ohne Zuschläge und Gewinn",
    "einzel_ist": "Einzelkosten mit den Ist-Werten; leere Ist-Werte zählen wie kalkuliert",
    "herstell": "Nur zur Einordnung: Herstellkosten der Kalkulation mit Zuschlägen, nicht mit Einzelkosten vergleichen",
}
BEREICH_BG = "Schweißbaugruppen"
RM_TIPP = ("Ist-Zeiten je Arbeitsgang und Ausschuss aus den Rückmeldungen des Auftrags in die leeren Felder übernehmen "
           "(beim Abschließen des Auftrags geschieht das automatisch). Von Hand eingetragene Werte bleiben.")


def _rollend(w):
    """Unterreiter, der auf kleinen Bildschirmen senkrecht rollt, statt den Angebotskopf zu verdrängen."""
    r = QScrollArea()
    r.setWidgetResizable(True)
    r.setFrameShape(QFrame.NoFrame)
    r.setWidget(w)
    return r


def _ungueltig(w, meldung):
    """Eingabefeld als ungültig markieren (meldung) bzw. die Markierung aufheben (None)."""
    if bool(w.property("ungueltig")) == bool(meldung):
        return
    w.setProperty("ungueltig", bool(meldung))
    w.setToolTip(meldung or "")
    w.style().unpolish(w)
    w.style().polish(w)


def _nebentext(text):
    n = QLabel(text)
    n.setObjectName("nebentext")
    n.setWordWrap(True)
    return n


def _zeile(*knoepfe):
    """Knöpfe linksbündig in ihrer natürlichen Breite."""
    w = bausteine.knopfzeile(*knoepfe, rechts=False)
    w.layout().addStretch(1)
    return w


def _pfeil(w):
    """Betrag mit Richtung, damit sie nicht nur an der Farbe hängt: ▲ +1,00 / ▼ -1,00 / 0,00."""
    if abs(w) < 0.005:
        return _z(0.0)
    return ("▲ +" if w > 0 else "▼ -") + _z(abs(w))


def _z(w, stellen=2):
    return zahl_als_text(w, stellen) if isinstance(w, (int, float)) and not isinstance(w, bool) else ""


_VERGLEICH_KLASSE = []


def VergleichListe(spalten, seite):
    """Vergleichstabelle (UI 2.0 Phase D). Die Klasse entsteht beim ersten Aufruf, weil Liste in angebot_fenster
    steht und angebot_fenster dieses Modul importiert."""
    if not _VERGLEICH_KLASSE:
        _VERGLEICH_KLASSE.append(_vergleich_klasse())
    return _VERGLEICH_KLASSE[0](spalten, seite)


def _vergleich_klasse():
    from .angebot_fenster import Liste

    class VergleichListe(Liste):
        """Vergleichstabelle (UI 2.0 Phase D): dieselben Zeilen wie nachkalkulation.vergleich, nur anders dargestellt –
        Ist nicht erfasster Zeilen grau kursiv („wie kalkuliert“), Abweichung ab der bestehenden Grenze
        (nk.ABWEICHUNG_GRENZE) farbig mit ▲/▼, Summenzeilen fett, Spalte „Erfasst / Quelle“."""

        IST = ("ist_menge", "ist")

        def __init__(self, spalten, seite):
            super().__init__(spalten)
            self.seite = seite
            self.kosten = []

        def wert(self, r, c):
            if self.spalten[c][1] == "quelle":
                return self.seite.quelle(self.zeilen[r], self.kosten)
            return super().wert(r, c)

        def _urteil(self, z):
            if z["erfasst"] != "ja" and z["text"] not in SUMMEN:
                return None
            b = nk.bewertung(z["soll"], z["ist"])
            if b is None:
                return None
            gut = (b == "hoch") == (z["text"] in MEHR_IST_GUT)
            return "gut" if gut else "schlecht"

        def text(self, r, c, w=None, anzeige=True):
            z = self.zeilen[r]
            if self.spalten[c][1] == "abweichung" and anzeige and abs(z["abweichung"]) >= 0.005:
                return ("▲ +" if z["abweichung"] > 0 else "▼ -") + super().text(r, c, abs(z["abweichung"]), anzeige)
            return super().text(r, c, w, anzeige)

        def data(self, index, rolle=Qt.ItemDataRole.DisplayRole):
            if not index.isValid():
                return None
            z = self.zeilen[index.row()]
            schl = self.spalten[index.column()][1]
            summe = z["text"] in SUMMEN
            if rolle == Qt.ItemDataRole.FontRole and (summe or (schl in self.IST and z["erfasst"] != "ja")):
                from PySide6.QtGui import QFont
                f = QFont()
                f.setBold(summe)
                f.setItalic(not summe)
                return f
            if rolle == Qt.ItemDataRole.ForegroundRole:
                if schl in self.IST and z["erfasst"] != "ja" and not summe:
                    return QBrush(stil.farbe("#6B7280"))
                u = self._urteil(z) if schl in ("abweichung", "prozent") else None
                if u:
                    return QBrush(stil.farbe(GRUEN if u == "gut" else ROT))
            if rolle == Qt.ItemDataRole.BackgroundRole:
                u = self._urteil(z) if schl in ("abweichung", "prozent") else None
                if u:
                    return QBrush(stil.farbe(GRUEN_FLAECHE if u == "gut" else ROT_FLAECHE))
                if summe:
                    return QBrush(stil.farbe("#F2F4F7"))
            if rolle == Qt.ItemDataRole.ToolTipRole and schl in self.IST and z["erfasst"] != "ja" and not summe:
                return "Nicht erfasst: zählt wie kalkuliert (Soll)"
            if rolle == Qt.ItemDataRole.ToolTipRole and schl in ("abweichung", "prozent") and self._urteil(z):
                return (f"Ist weicht um mindestens {nk.ABWEICHUNG_GRENZE:.0%} vom Soll ab: "
                        + ("besser" if self._urteil(z) == "gut" else "schlechter") + " als kalkuliert").replace("%", " %")
            return super().data(index, rolle)

    return VergleichListe


class NachkalkulationSeite(QWidget):
    def __init__(self, seite):
        super().__init__()
        from .angebot_fenster import _breiten, _tabelle
        self.s = seite
        self._laden = False
        self.ist = {}
        self.stand = QLabel()
        self.stand.setWordWrap(True)

        # Nachkalkulation UI 2.0 Phase B (11.12.2026): Kopf mit Status, Kennzahlleiste, darunter Unterreiter wie
        # Schnittplan/Staffeln; dieselben Tabellen, Felder und Knöpfe wie bisher, nur anders angeordnet
        self.gruppen = QTableWidget(0, len(GRUPPEN_TITEL))
        self.gruppen.setHorizontalHeaderLabels(GRUPPEN_TITEL)
        self.gruppen.verticalHeader().setDefaultSectionSize(22)
        for i, b in enumerate((110, 100, 115, 80, 80, 130, 130)):
            self.gruppen.setColumnWidth(i, b)
        self.gruppen.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                                     | QAbstractItemView.AnyKeyPressed | QAbstractItemView.SelectedClicked)
        self.gruppen.itemChanged.connect(self._stangen_geaendert)
        AutoGroesse(self.gruppen)
        self.felder = {}
        formulare = {"fertigung": QFormLayout(), **{k: QFormLayout() for k, _ in KARTEN_ZUSATZ}}
        karte_von = {n: k for k, namen in KARTEN_ZUSATZ for n in namen}
        for name, titel, _ in nk.FELDER:
            w = QLineEdit()
            w.setClearButtonEnabled(True)
            w.setMaximumWidth(220)          # Zahlenfeld, nicht über die ganze Breite (UI 2.0)
            w.editingFinished.connect(lambda name=name, w=w: self._feld_geaendert(name, w))
            self.felder[name] = w
            formulare["fertigung" if name in FELDER_FERTIGUNG else karte_von.get(name, "Kosten")].addRow(titel, w)
        self.bemerkung = QLineEdit()
        self.bemerkung.setMaximumWidth(640)
        self.bemerkung.editingFinished.connect(self._bemerkung_geaendert)
        formulare["Erlös"].addRow("Bemerkung Nachkalkulation", self.bemerkung)
        # Reklamationskosten kommen automatisch aus den Reklamationen (Plan 29.10.2026 2c), hier nur angezeigt
        self.reklamation = QLabel()
        self.reklamation.setObjectName("nebentext")
        self.reklamation.setToolTip("Summe der Reklamationskosten dieses Auftrags (Ausgaben → Reklamation erfassen …); "
                                    "wird nicht hier eingetragen")
        formulare["Kosten"].addRow("Reklamationen (automatisch)", self.reklamation)
        # H4b: Laserzeit aus den Scans „Laser Start“/„Laser Ende“ als Vorschlag, übernommen nur auf Knopfdruck
        self.scan_text = QLabel()
        self.scan_text.setWordWrap(True)
        self.scan_knopf = QPushButton("Scan-Zeit übernehmen")
        self.scan_knopf.clicked.connect(lambda: self.scan_uebernehmen())
        # E2: Laufzeiten der Maschine aus einer CSV-Datei, Spalten zuordnen
        self.csv_knopf = QPushButton("Ist-Zeiten aus CSV …")
        self.csv_knopf.setToolTip("Laufzeiten aus der Maschine oder dem Leitrechner (CSV) den Laserteilen zuordnen und "
                                  "als Laufzeit je Teil eintragen")
        self.csv_knopf.clicked.connect(lambda: self.csv_uebernehmen())
        # CAM-004: verbrauchte Stangen aus der Rückmeldung der Rohrlaser Auslastung, übernommen nur auf Knopfdruck
        self.stangen_knopf = QPushButton("Verbrauchte Stangen übernehmen")
        self.stangen_knopf.setToolTip("Tatsächlich verbrauchte Stangen je Abmessung aus der Rückmeldung der "
                                      "Fertigung (Rohrlaser Auslastung) als Ist-Stangen eintragen")
        self.stangen_knopf.clicked.connect(lambda: self.stangen_uebernehmen())
        # Plan Angebotskalkulation K1: Ist-Zeiten aus den Rückmeldungen des Auftrags (geschieht beim Abschluss auch
        # automatisch); von Hand Eingetragenes bleibt
        self.rm_knopf = QPushButton("Aus Rückmeldungen übernehmen")
        self.rm_knopf.setToolTip(RM_TIPP)
        self.rm_knopf.clicked.connect(lambda: self.rueckmeldungen_uebernehmen())
        # Laufzeit je Teil von der Maschine (Vorschlag V3b): daraus lernen die Schneiddaten je Werkstoff und Wandstärke
        self.teile = QTableWidget(0, len(TEILE_TITEL))
        self.teile.setHorizontalHeaderLabels(TEILE_TITEL)
        self.teile.verticalHeader().setVisible(False)
        self.teile.verticalHeader().setDefaultSectionSize(22)
        self.teile.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                                   | QAbstractItemView.AnyKeyPressed | QAbstractItemView.SelectedClicked)
        self.teile.itemChanged.connect(self._teil_geaendert)
        AutoGroesse(self.teile)
        self.bg_rahmen = QWidget()
        bl = QVBoxLayout(self.bg_rahmen)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(angebot_ui.abschnitt(
            "Schweißbaugruppen (leer = wie kalkuliert)",
            "Tatsächliche Zeiten und Kosten je Baugruppe für den ganzen Auftrag. Die Schweißzeit je Meter Naht hilft, "
            "die Schweiß-Kennwerte zu prüfen; sie ändert keine Stammdaten."))
        self.bg_tabelle = QTableWidget(0, len(BG_SPALTEN))
        self.bg_tabelle.setHorizontalHeaderLabels([t for _, t in BG_SPALTEN])
        self.bg_tabelle.verticalHeader().setDefaultSectionSize(22)
        self.bg_tabelle.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
                                        | QAbstractItemView.AnyKeyPressed | QAbstractItemView.SelectedClicked)
        self.bg_tabelle.itemChanged.connect(self._bg_geaendert)
        AutoGroesse(self.bg_tabelle)
        self.bg_details = QCheckBox("Details zeigen")
        self.bg_details.setToolTip("Unterteilung der Arbeitsgänge und Prozessgruppen je Baugruppe: " + ", ".join(
            [x[1] for x in nk.BG_TEILE] + [x[1] for x in nk.BG_GRUPPEN]) + " (freiwillig, zählt nicht extra zu "
                                   "den Kosten)")
        self.bg_details.toggled.connect(self._bg_spalten)
        bl.addWidget(self.bg_details)
        bl.addWidget(self.bg_tabelle, 1)
        self._bg_spalten()
        # Aktionen (UI 2.0): häufige als Knopf, seltene und Löschen in „Weitere Aktionen ▾“ (Löschen abgesetzt,
        # weiter ohne Rückfrage mit „Rückgängig“)
        self.rest_knopf = QPushButton("Rest wie geplant")
        self.rest_knopf.setToolTip("Nur die noch leeren Ist-Werte auf das Soll setzen; nur Abweichungen von Hand "
                                   "eintragen. Eingetragene Werte bleiben.")
        self.rest_knopf.clicked.connect(lambda: self.rest_wie_geplant())
        self.weitere = bausteine.aktionsmenue([
            ("pdf", "Nachkalkulation (PDF)", lambda: self.pdf()),
            ("auswertung", "Auswertung aller Aufträge …", lambda: self.auswertung()),
            ("loeschen", "Ist-Werte löschen", lambda: self.loeschen(), True)])
        self.weitere.aktionen["loeschen"].setToolTip("Alle Ist-Werte dieses Angebots löschen (mit Rückgängig)")

        # Vergleich
        self.vergleich = VergleichListe(VERGLEICH_SPALTEN, self)
        ansicht = self.vergleich_ansicht = _tabelle(self.vergleich, sortieren=False)
        _breiten(ansicht, VERGLEICH_SPALTEN)
        self.ergebnis = QLabel()
        self.ergebnis.setWordWrap(True)

        # Kopf: Titel, Status, Erfassungsstand, Aktionen
        kopf = QHBoxLayout()
        kopf.setContentsMargins(0, 0, 0, 0)
        titel = QLabel("Nachkalkulation")
        titel.setObjectName("abschnitt")
        self.status_chip = bausteine.chip("–")
        self.status_chip.setToolTip("Stand des Schnittplans: nur mit aktuellem Schnittplan passt das Soll zum Angebot")
        self.erfasst_chip = bausteine.chip("–")
        self.erfasst_chip.setToolTip("Kostenarten mit eingetragenem Ist-Wert; leere zählen wie kalkuliert")
        from .angebot_oben import KurzZeile     # Layout-Befund 1024 px (UI 3.0, U4): kürzt mit „…“ statt Seite zu verbreitern
        self.geaendert = KurzZeile()
        self.geaendert.setObjectName("nebentext")
        for w in (titel, self.status_chip, self.erfasst_chip, self.geaendert):
            kopf.addWidget(w)
        kopf.addStretch(1)
        for w in (self.rm_knopf, self.rest_knopf, self.weitere):
            kopf.addWidget(w)
        # Kennzahlleiste (Einheitliches UI 30.11.2026); Herstellkosten klein als Zusatz, nicht mit Einzelkosten verwechseln
        self.leiste = angebot_ui.leiste((("db_soll", "Deckungsbeitrag Soll"), ("db_ist", "Deckungsbeitrag Ist"),
                                         ("abweichung", "Abweichung"), ("einzel_soll", "Einzelkosten Soll"),
                                         ("einzel_ist", "Einzelkosten Ist"),
                                         ("herstell", "Herstellkosten Kalkulation (mit Zuschlägen)")))
        self.leiste.werte["herstell"].setObjectName("nebentext")
        for k, tip in LEISTE_TIPPS.items():
            self.leiste.titel[k].setToolTip(tip)
            self.leiste.werte[k].setToolTip(tip)

        # Unterreiter
        self.bereiche = QTabWidget()
        self.bereiche.setDocumentMode(True)
        ueb = QWidget()
        ul = QVBoxLayout(ueb)
        ul.setContentsMargins(0, 6, 0, 0)
        ul.addWidget(angebot_ui.abschnitt("Soll (Kalkulation) gegen Ist",
                                          "Einzelkosten ohne Zuschläge und Gewinn; leere Ist-Werte zählen wie kalkuliert."))
        ul.addWidget(ansicht, 1)
        ul.addWidget(self.ergebnis)
        self.treiber = QLabel()          # größte Abweichungen (nur erfasste Kostenarten)
        self.treiber.setObjectName("nebentext")
        self.treiber.setWordWrap(True)
        ul.addWidget(self.treiber)
        ansicht.doubleClicked.connect(self._zeile_oeffnen)
        ansicht.setToolTip("Doppelklick öffnet den Bereich, in dem das Ist eingetragen wird")
        mat = QWidget()
        ml = QVBoxLayout(mat)
        ml.setContentsMargins(0, 6, 0, 0)
        ml.addWidget(angebot_ui.abschnitt(
            "Stangen und Meterpreis",
            "Verbrauchte Stangen und tatsächlicher EK-Meterpreis je Profil, Werkstoff und Stangenlänge "
            "(Meterpreis leer = kalkulierter Meterpreis)."))
        ml.addWidget(self.gruppen, 1)
        ml.addWidget(_zeile(self.stangen_knopf))
        fer = QWidget()
        fl = QVBoxLayout(fer)
        fl.setContentsMargins(0, 6, 0, 0)
        k_zeit = bausteine.karte("Zeiten der Maschine")
        k_zeit.inhalt.addLayout(formulare["fertigung"])
        k_zeit.inhalt.addWidget(self.scan_text)
        k_zeit.inhalt.addWidget(_zeile(self.scan_knopf, self.csv_knopf))
        fl.addWidget(k_zeit)
        k_teile = bausteine.karte("Laufzeit je Teil laut Maschine [s] (freiwillig)")
        k_teile.inhalt.addWidget(_nebentext(
            "Sind alle Teile eingetragen, ergibt sich die Ist-Laserzeit daraus; jede Zeile wird ein Fall für die "
            "Kennwert-Vorschläge der Schneiddaten (Datei → Kennwerte)."))
        k_teile.inhalt.addWidget(self.teile, 1)
        fl.addWidget(k_teile, 1)
        zus = QWidget()
        zl = QVBoxLayout(zus)
        zl.setContentsMargins(0, 6, 0, 0)
        zl.addWidget(_nebentext("Leere Felder zählen wie kalkuliert; grau im Feld steht das Soll."))
        spalten = QHBoxLayout()
        links, rechts = QVBoxLayout(), QVBoxLayout()
        for titel, _ in KARTEN_ZUSATZ:
            k = bausteine.karte(titel)
            k.inhalt.addLayout(formulare[titel])
            (links if titel == "Kosten" else rechts).addWidget(k)
        links.addStretch(1)
        rechts.addStretch(1)
        spalten.addLayout(links, 1)
        spalten.addLayout(rechts, 1)
        zl.addLayout(spalten)
        zl.addStretch(1)
        for w, t in ((ueb, "Übersicht"), (mat, "Material"), (_rollend(fer), "Fertigung"),
                     (_rollend(zus), "Zusatzkosten"), (self.bg_rahmen, "Schweißbaugruppen")):
            self.bereiche.addTab(w, t)
        lay = QVBoxLayout(self)
        lay.addLayout(kopf)
        lay.addWidget(self.leiste)
        lay.addWidget(self.stand)
        lay.addWidget(self.bereiche, 1)
        self.stand_band = angebot_ui.als_hinweis(self.stand)

    def _bg_spalten(self, *_):
        for c in range(BG_DETAIL_AB, len(BG_SPALTEN)):
            self.bg_tabelle.setColumnHidden(c, not self.bg_details.isChecked())

    def bereich(self, name):
        """Unterreiter zeigen (Übersicht, Material, Fertigung, Zusatzkosten, Schweißbaugruppen); Ergebnis: Index."""
        for i in range(self.bereiche.count()):
            if self.bereiche.tabText(i) == name:
                self.bereiche.setCurrentIndex(i)
                return i
        return -1

    def _band_stufe(self, stufe):
        """Stufe des Hinweisbands (info/warnung/fehler) ändern; das Label self.stand bleibt dasselbe."""
        from . import design
        b = self.stand_band
        if b.objectName() == "hinweis_" + stufe:
            return
        b.setObjectName("hinweis_" + stufe)
        zeichen = b.layout().itemAt(0).widget()
        if zeichen is not None:
            zeichen.setText(f"<b>{design.CHIPS[stufe][2] or 'i'}</b>")
        for w in (b, zeichen, self.stand):
            if w is not None:
                w.style().unpolish(w)
                w.style().polish(w)

    # -------------------------------------------------------------- Anzeige
    def neu_laden(self):
        # Kalkulation des Angebots einmal statt dreimal (Vergleich, Teile, Baugruppen; Plan A2, 04.11.2026): wie
        # AngebotSeite.neu_laden mit dem Merker; läuft gerade ein Neuladen, gilt dessen Merker
        s = self.s
        if getattr(s, "_kalk_merken", None) is not None:
            return self._neu_laden()
        s._kalk_merken = {}
        try:
            return self._neu_laden()
        finally:
            s._kalk_merken = None

    def _neu_laden(self):
        s = self.s
        self.ist = dict(s.kopf.get("nachkalkulation") or {})
        rk = reklamation.kosten(s.db, s.id)      # Reklamationskosten immer aktuell (Plan 29.10.2026 2c)
        if rk is None:
            self.ist.pop("reklamation", None)
        else:
            self.ist["reklamation"] = rk
        self._scan_zeigen()
        self._laden = True
        am = self.ist.get("am")
        self.geaendert.setText(f"zuletzt geändert {datetime.datetime.fromisoformat(am):%d.%m.%Y %H:%M}" if am else
                               "noch keine Ist-Werte")
        if not s.ergebnis or not s.ergebnis.get("stangen"):
            self._band_stufe("warnung")
            bausteine.chip_setzen(self.status_chip, "Noch nicht optimiert", "warnung")
            self.stand.setText("<b>Noch nicht optimiert: die Nachkalkulation vergleicht mit dem "
                               "Schnittplan und der Kalkulation. Bitte zuerst optimieren.</b>")
        elif s.stand_optimierung() != "aktuell":
            self._band_stufe("fehler")
            bausteine.chip_setzen(self.status_chip, "Soll veraltet", "fehler")
            self.stand.setText("<b>Optimierung VERALTET: das Soll passt nicht mehr zum Angebot. "
                               "Neu optimieren, bevor nachkalkuliert wird.</b>")
        else:
            self._band_stufe("info")
            bausteine.chip_setzen(self.status_chip, "Soll aktuell", "ok")
            self.stand.setText("Nach dem Auftrag die tatsächlichen Werte eintragen (Stangen aus dem Lager, Laserzeit "
                               "der Maschine, Rechnungen für Verzinken usw.). Leere Felder zählen wie kalkuliert.")
        v = self._rechnen()
        self.gruppen.setRowCount(len(v["gruppen"]))
        # bis zu 5 Gruppen ohne Rollen sichtbar (sonst drückt das Formular die Tabelle auf eine Zeile zusammen)
        kopf = self.gruppen.horizontalHeader().sizeHint().height()
        leiste = self.gruppen.horizontalScrollBar().sizeHint().height()
        self.gruppen.setMinimumHeight(kopf + leiste + 4 + 22 * max(2, min(len(v["gruppen"]), 5)))
        for r, g in enumerate(v["gruppen"]):
            for c, w in enumerate((g["profil"], g["werkstoff"], _z(g["stange"], 0), _z(g["soll"], 0),
                                   "" if g["ist"] is None else _z(g["ist"], 0), _z(g["meterpreis"], 2),
                                   "" if g["meterpreis_ist"] is None else _z(g["meterpreis_ist"], 2))):
                it = QTableWidgetItem(w)
                it.setData(Qt.UserRole, g["schluessel"])
                if c == 6:
                    it.setToolTip(f"Leer = kalkulierter Meterpreis {_z(g['meterpreis'], 2)} €/m")
                if c not in EINGABE:
                    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    it.setBackground(QBrush(stil.farbe("#F2F2F2")))
                elif c == 6 and nr.aus_rueckmeldung(self.ist, "meterpreis", bg_id=g["schluessel"]):
                    it.setBackground(QBrush(stil.farbe(RUECK_FLAECHE)))      # K3: aus der Bestellung
                    it.setToolTip("Bestellpreis aus der gewählten Lieferantenantwort (von Hand ändern: geht dann vor)")
                else:
                    it.setBackground(QBrush(stil.farbe("#FFF9E5")))
                if c >= 2:
                    it.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
                self.gruppen.setItem(r, c, it)
        for name, _, stellen in nk.FELDER:
            w = self.ist.get(name)
            self.felder[name].setText(_z(w, stellen) if w is not None else "")
            _ungueltig(self.felder[name], None)
            rm = nr.aus_rueckmeldung(self.ist, name)
            self.felder[name].setToolTip(f"Aus den Rückmeldungen von Auftrag {self.ist.get('aus_auftrag') or ''}"
                                         " (von Hand ändern: geht dann vor)" if rm else "")
            self.felder[name].setStyleSheet(f"background: {RUECK_FLAECHE};" if rm else "")
        auftrag = self._auftrag()
        self.rm_knopf.setEnabled(auftrag is not None and not self.s.db.nur_lesen)
        self.rm_knopf.setToolTip(RM_TIPP + ("" if self.rm_knopf.isEnabled() else "\n\nGerade nicht möglich: " + (
            "nur lesen" if self.s.db.nur_lesen else "zu diesem Angebot gibt es noch keinen Auftrag") + "."))
        rk = self.ist.get("reklamation")
        self.reklamation.setText("keine" if rk is None else f"{_z(rk)} €")
        self.bemerkung.setText(self.ist.get("bemerkung") or "")
        self._teile_zeigen()
        self._bg_zeigen(v)
        self._platzhalter(v)
        self._laden = False

    def quelle(self, z, alle=None):
        """Text der Spalte „Erfasst / Quelle“ für eine Zeile des Vergleichs (nur Anzeige)."""
        ist = self.ist
        if z["text"] == SUMMEN[0] and alle is not None:
            n = sum(x["erfasst"] == "ja" for x in alle)
            return f"{n} von {len(alle)} erfasst"
        if z["text"] == SUMMEN[2]:
            return "" if z["erfasst"] == "ja" else "vorläufig"
        if z["erfasst"] != "ja":
            return "nicht erfasst (wie kalk.)"
        if z["text"] == SUMMEN[1]:
            return "laut Rechnung"
        if z.get("feld") == "reklamation":
            return "aus Reklamationen"
        if z.get("bg_id") is not None:
            return "Rückmeldung" if nr.aus_rueckmeldung(ist, z.get("bg_feld"), bg_id=z["bg_id"]) else "eingetragen"
        if z["text"] == "Material":
            mp = ist.get("meterpreis") or {}
            return "eingetragen, Preis aus Bestellung" if any(
                nr.aus_rueckmeldung(ist, "meterpreis", bg_id=g) for g in mp) else "eingetragen"
        feld = {"Laserzeit": "laser_h", "Rüsten + Stangenwechsel": "ruest_min"}.get(z["text"], z.get("feld"))
        if feld == "laser_h" and ist.get("laser_h") is None:
            return "aus Laufzeit je Teil"
        return "Rückmeldung" if feld and nr.aus_rueckmeldung(ist, feld) else "eingetragen"

    def _zeile_oeffnen(self, index):
        z = self.vergleich.zeilen[index.row()] if index.isValid() else None
        if not z:
            return None
        ziel = (BEREICH_BG if z.get("bg_id") is not None else ZEILE_BEREICH.get(z["text"])
                or ("Zusatzkosten" if z.get("feld") else None))
        if ziel:
            self.bereich(ziel)
        return ziel

    def _rechnen(self):
        s = self.s
        v = nk.vergleich(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen, s.einst, self.ist, kalk=s._rechnung())
        self.vergleich.kosten = v["zeilen"]
        self.vergleich.setzen(v["zeilen"] + [v["summe"], v["erloes"], v["db"]])
        groesste = sorted((z for z in v["zeilen"] if z["erfasst"] == "ja" and abs(z["abweichung"]) >= 0.005),
                          key=lambda z: -abs(z["abweichung"]))[:3]
        self.treiber.setText("Größte Abweichungen: " + " · ".join(
            f"{z['text']} {'▲ +' if z['abweichung'] > 0 else '▼ '}{_z(z['abweichung'])} €" for z in groesste)
            if groesste else "Noch keine Abweichung erfasst.")
        db = v["db"]
        farbe = "#1E6B34" if db["abweichung"] >= 0 else "#B42318"
        self.ergebnis.setText(
            f"Deckungsbeitrag Soll {_z(db['soll'])} € · Ist <b style='color:{farbe}'>{_z(db['ist'])} €</b> "
            f"(Abweichung {_z(db['abweichung'])} €). Einzelkosten Ist {_z(v['summe']['ist'])} € gegen Soll "
            f"{_z(v['summe']['soll'])} €. Herstellkosten laut Kalkulation (mit Zuschlägen) {_z(v['herstell'])} €."
            + (" Soll-Laserzeit je Maschine: " + ", ".join(f"{m} {_z(h, 2)} h" for m, h in v["laser_je_maschine"].items())
               + " (Ist-Stunden mit dem mittleren Satz bewertet)" if len(v.get("laser_je_maschine") or ()) > 1 else ""))
        self.ergebnis.setVisible(len(v.get("laser_je_maschine") or ()) > 1)     # sonst steht alles in der Leiste
        n = sum(z["erfasst"] == "ja" for z in v["zeilen"])
        bausteine.chip_setzen(self.erfasst_chip, f"{n} von {len(v['zeilen'])} Kostenarten erfasst",
                              "ok" if n == len(v["zeilen"]) else "neutral")
        angebot_ui.leiste_setzen(self.leiste, dict(
            db_soll=f"{_z(db['soll'])} €", db_ist=f"{_z(db['ist'])} €", abweichung=_pfeil(db["abweichung"]) + " €",
            einzel_soll=f"{_z(v['summe']['soll'])} €", einzel_ist=f"{_z(v['summe']['ist'])} €",
            herstell=f"{_z(v['herstell'])} €"))
        return v

    def _bg_zeigen(self, v):
        s = self.s
        soll = {b["id"]: b for b in nk.baugruppen_soll(s.positionen, s._rechnung()[0])}
        info = v.get("baugruppen") or []
        self.bereiche.setTabVisible(self.bereiche.indexOf(self.bg_rahmen), bool(info))
        self.bg_tabelle.setRowCount(len(info))
        ist_bg = self.ist.get("baugruppen") or {}
        vorlagen = {}
        for p in s.positionen:
            g = baugruppe.lesen(p.get("baugruppe")) if p.get("baugruppe") else None
            if g and g.get("vorlage"):
                vorlagen[g["id"]] = g["vorlage"]
        for r, b in enumerate(info):
            e, w = ist_bg.get(b["id"]) or {}, soll[b["id"]]["werte"]
            texte, urteil = [b["name"]], {}
            for n, _, einheit, st in nk.BG_FELDER:
                menge, betrag = w[n]
                sw = menge if einheit == "h" else betrag
                texte += [_z(sw, st), "" if e.get(n) is None else _z(e.get(n), st)]
                urteil[len(texte) - 1] = nk.bewertung(sw, e.get(n))
            texte += [b["grund"], _z(b["soll_min_m"], 2), _z(b["ist_min_m"], 2)]
            urteil[len(texte) - 1] = nk.bewertung(b["soll_min_m"], b["ist_min_m"])
            for n, *_ in nk.BG_TEILE:       # davon Rüsten, Positionieren, Verputzen (Lernen der Vorkalkulation)
                sw = (soll[b["id"]].get("teile") or {}).get(n)
                texte += [_z(sw, 2), "" if e.get(n) is None else _z(e.get(n), 2)]
                urteil[len(texte) - 1] = nk.bewertung(sw, e.get(n))
            for n, _, _, st in nk.BG_GRUPPEN:   # davon Mechanik, Oberfläche (Prozessgruppen, nur zur Auswertung)
                sw = (soll[b["id"]].get("gruppen") or {}).get(n)
                texte += [_z(sw, st), "" if e.get(n) is None else _z(e.get(n), st)]
                urteil[len(texte) - 1] = nk.bewertung(sw, e.get(n))
            verlauf = self._verlauf(vorlagen.get(b["id"]))
            for c, (feld, _) in enumerate(BG_SPALTEN):
                it = QTableWidgetItem(texte[c])
                it.setData(Qt.UserRole, b["id"])
                if c == 0 and verlauf:
                    it.setToolTip(verlauf)
                if feld is None:
                    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    it.setBackground(QBrush(stil.farbe("#F2F2F2")))
                else:
                    rm = nr.aus_rueckmeldung(self.ist, feld, bg_id=b["id"])
                    it.setBackground(QBrush(stil.farbe(RUECK_FLAECHE if rm else "#FFF9E5")))
                    if rm:
                        it.setToolTip("Aus den Rückmeldungen des Auftrags (Faktor Ist ÷ Soll des Arbeitsgangs "
                                      "Schweißen)")
                if c and feld != "grund":
                    it.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
                if urteil.get(c):                   # D5: ab 10 % Abweichung rot (teurer) bzw. grün (günstiger)
                    hoch = urteil[c] == "hoch"
                    it.setForeground(QBrush(stil.farbe(ROT if hoch else GRUEN)))
                    it.setBackground(QBrush(stil.farbe(ROT_FLAECHE if hoch else GRUEN_FLAECHE)))
                    it.setToolTip(f"Ist {'über' if hoch else 'unter'} Soll um mindestens "
                                  f"{nk.ABWEICHUNG_GRENZE:.0%}".replace("%", " %"))
                self.bg_tabelle.setItem(r, c, it)
        self.bg_tabelle.resizeColumnsToContents()

    def _verlauf(self, vorlage):
        """Tooltip: Schweißzeit Ist ÷ Soll der bisherigen Aufträge aus derselben Vorlage (D5), leer ohne Vorlage."""
        if not vorlage:
            return ""
        from . import kennwerte
        zeilen = [f"{v['angebot']} ({str(v['datum'])[:10]}): Ist ÷ Soll {_z(v['faktor'], 2)}"
                  for v in kennwerte.verlauf_vorlage(self.s.db, vorlage) if v["faktor"] is not None]
        return (f"Vorlage {vorlage}: Schweißzeit bisher\n" + "\n".join(zeilen[-10:])) if zeilen else \
            f"Vorlage {vorlage}: noch keine nachkalkulierten Aufträge"

    def _bg_geaendert(self, it):
        feld = BG_SPALTEN[it.column()][0]
        if self._laden or feld is None:
            return
        if feld == "grund":
            wert = it.text().strip() or None
        else:
            try:
                wert = self._zahl(it.text())
            except ValueError as e:
                self.s.f.meldung(str(e), fehler=True)
                self.neu_laden()
                return
        e = self.ist.setdefault("baugruppen", {}).setdefault(it.data(Qt.UserRole), {})
        if e.get(feld) == wert:
            return
        e[feld] = wert
        nr.von_hand(self.ist, feld, bg_id=it.data(Qt.UserRole))
        self._speichern()
        self.neu_laden()

    def setzen_baugruppe(self, bg_id, **werte):
        """Ist-Werte einer Schweißbaugruppe ohne Oberfläche setzen (Tests, Bildschirmfotos)."""
        self.ist.setdefault("baugruppen", {}).setdefault(bg_id, {}).update(werte)
        self._speichern()
        self.neu_laden()

    def _platzhalter(self, v):
        z = {x["text"]: x for x in v["zeilen"]}
        soll = {"laser_h": (v["zeilen"][1]["soll_menge"], 2), "ruest_min": (v["zeilen"][2]["soll_menge"], 0),
                "zusatz": (v["zeilen"][3]["soll"], 2), "zukauf": (v["zeilen"][4]["soll"], 2), "sonstiges": (0, 2),
                "fracht": (z["Fracht"]["soll"], 2), "ausschuss": (0, 2), "ausschuss_stk": (0, 0),
                "erloes": (v["erloes"]["soll"], 2)}
        for name, (w, st) in soll.items():
            self.felder[name].setPlaceholderText(f"leer = Soll {_z(w, st)}")
            bausteine.platzhalter_lesbar(self.felder[name])    # bei echten 1024 px sonst abgeschnitten (UI 3.0 U4)

    # -------------------------------------------------------------- Speichern
    def _speichern(self):
        self.ist["am"] = datetime.datetime.now().isoformat(timespec="seconds")
        if not nk.erfasst(self.ist) and not self.ist.get("bemerkung"):
            self.ist = {}
        elif self.s.ergebnis and self.s.ergebnis.get("stangen"):
            # Soll und Ist festhalten (Auswertung und Kennwert-Vorschläge über alle Aufträge, P0-2)
            s = self.s
            self.ist.pop("soll", None)
            v = nk.vergleich(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen, s.einst, self.ist, kalk=s._rechnung())
            self.ist["soll"] = nk.soll_stand(v, s.kopf, s.positionen, s.ergebnis, s.k, teile=self._teile_soll())
        self.s.db.nachkalkulation_speichern(self.s.id, self.ist or None)
        self.s.kopf["nachkalkulation"] = self.ist or None
        from . import nachkalk_vorbelegen
        nachkalk_vorbelegen.geprueft(self.s.db, self.s.id)     # nicht mehr unter „Nachkalkulation prüfen“
        self.s.f.meldung("Nachkalkulation gespeichert.")
        self.s.verlauf.merken()
        self._platzhalter(self._rechnen())

    def _teile_soll(self):
        s = self.s
        return nk.teile_soll(s.kopf, s.positionen, s._rechnung()[0], s.k, s.tabellen)

    def _teile_zeigen(self):
        je = self.ist.get("laufzeit") or {}
        teile = self._teile_soll()
        self.teile.setRowCount(len(teile))
        for r, t in enumerate(teile):
            m, wer, wand, gas = t["schluessel"]
            sd = f"{str(wer).removeprefix('Kategorie ')} ≤ {_z(wand, 1)} mm{' ' + gas if gas else ''}"
            for c, w in enumerate((str(t["pos"] or ""), _z(t["soll_s"], 1), _z(je.get(str(t["id"])), 1), t["profil"],
                                   sd)):
                it = QTableWidgetItem(w)
                it.setData(Qt.UserRole, t["id"])
                it.setToolTip(f"{t['artikel']} · Schneiddaten {wer}, Wandstärke bis {_z(wand, 1)} mm"
                              + (f", {gas}" if gas else ""))
                if c == TEIL_IST:
                    rm = nr.aus_rueckmeldung(self.ist, "", position_id=t["id"])
                    it.setBackground(QBrush(stil.farbe(RUECK_FLAECHE if rm else "#FFF9E5")))
                    if rm:
                        it.setToolTip("Aus den Rückmeldungen des Auftrags (Faktor Ist ÷ Soll des Arbeitsgangs "
                                      "Rohrlaser)")
                else:
                    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                    it.setBackground(QBrush(stil.farbe("#F2F2F2")))
                if c in (1, 2):
                    it.setTextAlignment(int(Qt.AlignRight | Qt.AlignVCenter))
                self.teile.setItem(r, c, it)
        kopf = self.teile.horizontalHeader().sizeHint().height()
        self.teile.setMinimumHeight(kopf + 6 + 22 * max(1, min(len(teile), 5)))
        self.teile.setVisible(bool(teile))

    def _teil_geaendert(self, it):
        if self._laden or it.column() != TEIL_IST:
            return
        try:
            w = self._zahl(it.text())
        except ValueError as e:
            self.s.f.meldung(str(e), fehler=True)
            self.neu_laden()
            return
        je = dict(self.ist.get("laufzeit") or {})
        schl = str(it.data(Qt.UserRole))
        if w is None:
            je.pop(schl, None)
        else:
            je[schl] = w
        self.ist["laufzeit"] = je
        nr.von_hand(self.ist, "", position_id=schl)
        self._speichern()
        self.neu_laden()

    def setzen(self, werte=None, stangen=None, meterpreis=None, teile=None):
        """Ist-Werte ohne Oberfläche setzen (Tests, Bildschirmfotos): werte {Feld: Zahl}, stangen {Gruppe: Anzahl},
        meterpreis {Gruppe: €/m}, teile {Positions-ID: Laufzeit je Teil [s]}."""
        if teile:
            self.ist.setdefault("laufzeit", {}).update({str(i): v for i, v in teile.items()})
        self.ist.update(werte or {})
        self.ist.setdefault("stangen", {}).update(stangen or {})
        if meterpreis:
            self.ist.setdefault("meterpreis", {}).update(meterpreis)
        self._speichern()
        self.neu_laden()

    def _zahl(self, text, ganz=False):
        t = (text or "").strip()
        if not t:
            return None
        try:
            w = zahl_aus_text(t)
        except ValueError:
            raise ValueError(f"'{t}' ist keine Zahl.")
        if w < 0 or (ganz and w != int(w)):
            raise ValueError("Bitte eine " + ("ganze " if ganz else "") + "Zahl ab 0 eingeben.")
        return int(w) if ganz else w

    def _scan_zeigen(self):
        from . import etiketten
        try:
            self.scan = etiketten.laserzeit(self.s.db, self.s.id) if self.s.id else None
        except Exception:       # ohne Rückmeldungstabelle (alte Datenbank) kein Vorschlag
            self.scan = None
        sc = self.scan
        self.scan_text.setText("" if not sc else
                               f"Laserzeit laut Scan: <b>{_z(sc['stunden'])} h</b> ({sc['laeufe']} "
                               f"{'Lauf' if sc['laeufe'] == 1 else 'Läufe'} Laser Start bis Laser Ende)"
                               + (" – ein Start hat noch kein Ende" if sc["offen"] else ""))
        self.scan_text.setVisible(bool(sc))
        self.scan_knopf.setVisible(bool(sc))
        try:                    # CAM-004
            from . import auslastung_austausch
            self.stangen_rueck = auslastung_austausch.ist_stangen(self.s.db, dict(self.s.kopf, ergebnis=self.s.ergebnis),
                                                                  self.s.k) if self.s.id and self.s.ergebnis else {}
        except Exception:       # noqa: BLE001 – ohne Rückmeldung kein Vorschlag
            self.stangen_rueck = {}
        n = sum(self.stangen_rueck.values())
        self.stangen_knopf.setVisible(bool(self.stangen_rueck))
        self.stangen_knopf.setText(f"Verbrauchte Stangen übernehmen ({n})")

    def stangen_uebernehmen(self):
        """CAM-004: verbrauchte Stangen aus der Rückmeldung als Ist-Stangen je Gruppe eintragen."""
        if not getattr(self, "stangen_rueck", None):
            return False
        self.setzen(stangen=dict(self.stangen_rueck))
        return True

    def scan_uebernehmen(self):
        """Vorschlag aus den Scans als Ist-Laserzeit eintragen (H4b)."""
        if not getattr(self, "scan", None):
            return False
        self.setzen({"laser_h": round(self.scan["stunden"], 2)})
        return True

    def csv_uebernehmen(self, pfad=None, zuordnung=None, einheit=None, gilt=None):
        """Ist-Zeiten aus einer CSV-Datei (E2): ohne pfad Dateiauswahl, ohne zuordnung Dialog mit Vorschlag.
        Gibt {Positions-ID: s je Teil} zurück oder None (abgebrochen)."""
        from . import istzeiten
        if pfad is None:
            from PySide6.QtWidgets import QFileDialog
            pfad, _ = QFileDialog.getOpenFileName(self, "Ist-Zeiten aus CSV", "", "CSV (*.csv *.txt);;Alle (*)")
            if not pfad:
                return None
        try:
            kopf, zeilen = istzeiten.lesen(pfad)
        except OSError as e:
            self.s.f.meldung(f"CSV nicht lesbar: {e}", fehler=True)
            return None
        teile = self._teile_soll()
        if zuordnung is None:
            d = IstZeitenDialog(self, kopf, zeilen, teile)
            if d.exec() != QDialog.Accepted:
                return None
            zuordnung, einheit, gilt = d.werte()
        je, offen = istzeiten.zuordnen(teile, zeilen, zuordnung, einheit or "s", gilt or istzeiten.JE_TEIL)
        if je:
            self.setzen(teile=je)
        self.s.f.meldung(f"Ist-Zeiten aus CSV: {len(je)} von {len(teile)} Laserteilen eingetragen"
                         + (f", {len(offen)} Zeilen ohne passendes Teil" if offen else "") + ".",
                         fehler=not je)
        return je

    def _feld_geaendert(self, name, w):
        if self._laden:
            return
        try:
            wert = self._zahl(w.text())
        except ValueError as e:
            # UI 2.0 Phase C: Feld rot markieren, Eingabe bleibt zum Korrigieren stehen (gespeichert wird nichts)
            _ungueltig(w, str(e))
            self.s.f.meldung(str(e), fehler=True)
            return
        _ungueltig(w, None)
        if wert == self.ist.get(name):
            return
        self.ist[name] = wert
        nr.von_hand(self.ist, name)
        self._speichern()

    def _auftrag(self):
        from . import auftraege
        try:
            return auftraege.von_angebot(self.s.db, self.s.id)
        except Exception:
            return None

    def rueckmeldungen_uebernehmen(self):
        """K1: Ist-Werte aus den Rückmeldungen des Auftrags übernehmen. Ergebnis: Anzahl Felder."""
        uid = self._auftrag()
        if uid is None or self.s.db.nur_lesen:
            return 0
        n = nr.uebernehmen(self.s.db, uid)
        self.s.kopf["nachkalkulation"] = self.s.db.angebot(self.s.id).get("nachkalkulation")
        self.s.f.meldung(f"{n} Ist-Werte aus den Rückmeldungen übernommen." if n else
                         "Keine neuen Ist-Werte in den Rückmeldungen (nur fertige Arbeitsgänge mit Zeit zählen).")
        self.neu_laden()
        return n

    def _bemerkung_geaendert(self):
        if self._laden or (self.bemerkung.text().strip() or None) == self.ist.get("bemerkung"):
            return
        self.ist["bemerkung"] = self.bemerkung.text().strip() or None
        self._speichern()

    def _stangen_geaendert(self, it):
        if self._laden or it.column() not in EINGABE:
            return
        name, ganz = EINGABE[it.column()]
        try:
            wert = self._zahl(it.text(), ganz=ganz)
        except ValueError as e:
            self.s.f.meldung(str(e), fehler=True)
            self.neu_laden()
            return
        st = self.ist.setdefault(name, {})
        if st.get(it.data(Qt.UserRole)) == wert:
            return
        st[it.data(Qt.UserRole)] = wert
        if name == "meterpreis":
            nr.von_hand(self.ist, "meterpreis", bg_id=it.data(Qt.UserRole))
        self._speichern()

    def rest_wie_geplant(self):
        """Leere Ist-Werte = Soll (Plan Arbeitsabläufe W9). Ergebnis: Anzahl gesetzter Werte (None = nicht möglich)."""
        s = self.s
        if not s.ergebnis or not s.ergebnis.get("stangen") or s.stand_optimierung() != "aktuell":
            s.f.meldung("Nachkalkulation: bitte zuerst (neu) optimieren, das Soll passt sonst nicht.", fehler=True)
            return None
        v = nk.vergleich(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen, s.einst, self.ist, kalk=s._rechnung())
        self.ist, n = nk.rest_wie_geplant(v, self.ist)
        if not n:
            s.f.meldung("Alle Ist-Werte sind schon eingetragen.")
            return 0
        self._speichern()
        self.neu_laden()
        s.f.meldung(f"{n} Ist-Wert(e) wie geplant übernommen.")
        return n

    def loeschen(self):
        if not self.ist:
            return
        self.ist = {}           # ohne Rückfrage, mit „Rückgängig“ (Plan Bedienung B2)
        self.s.db.nachkalkulation_speichern(self.s.id, None)
        self.s.kopf["nachkalkulation"] = None
        self.neu_laden()
        self.s.rueckgaengig_anbieten("Alle Ist-Werte der Nachkalkulation gelöscht.")

    def pdf(self):
        from . import pdf
        s = self.s
        if not s.ergebnis or not s.ergebnis.get("stangen"):
            self.s.f.meldung("Nachkalkulation: bitte zuerst optimieren.", fehler=True)
            return None
        v = nk.vergleich(s.kopf, s.positionen, s.ergebnis, s.k, s.tabellen, s.einst, self.ist, kalk=s._rechnung())
        aktuell = s.stand_optimierung() == "aktuell"
        return s._schreiben("Nachkalkulation", s._ziel("Nachkalkulation", ".pdf"),
                            lambda p: pdf.nachkalkulation_pdf(p, s.kopf, v, self.ist, aktuell, s.einst))

    def auswertung(self, dialog=None):
        """Fenster „Auswertung der Nachkalkulation“ über alle Aufträge (nachkalkulation.auswertung)."""
        d = AuswertungDialog(self, self.s.db)
        (dialog(d) if dialog else d.exec())
        return d


AUSWERTUNG_SPALTEN = (("Gruppe", "gruppe", None), ("Kostenart", "kostenart", None), ("Aufträge", "n", 0),
                      ("Soll [€]", "soll", 2), ("Ist [€]", "ist", 2), ("Abweichung [€]", "abweichung", 2),
                      ("Abweichung [%]", "prozent", 1), ("Median Ist ÷ Soll", "median", 3),
                      ("Streuung (MAD)", "streuung", 3))


class AuswertungDialog(QDialog):
    def __init__(self, parent, db):
        super().__init__(parent)
        self.db = db
        self.setWindowTitle("Auswertung der Nachkalkulation")
        self.resize(980, 560)
        self.merkmal = QComboBox()
        for name, titel in nk.MERKMALE.items():
            self.merkmal.addItem(titel, name)
        self.merkmal.currentIndexChanged.connect(self.neu_laden)
        oben = QHBoxLayout()
        oben.addWidget(QLabel("Gruppieren nach:"))
        oben.addWidget(self.merkmal)
        oben.addStretch(1)
        self.tabelle = QTableWidget(0, len(AUSWERTUNG_SPALTEN))
        self.tabelle.setHorizontalHeaderLabels([t for t, _, _ in AUSWERTUNG_SPALTEN])
        self.tabelle.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabelle.verticalHeader().setVisible(False)
        angebot_ui.tabelle(self.tabelle)         # wie die Tabellen im Angebot (UI 2.0 Phase D)
        self.info = QLabel()
        self.info.setObjectName("nebentext")
        self.info.setWordWrap(True)
        lay = QVBoxLayout(self)
        lay.addLayout(oben)
        lay.addWidget(self.tabelle, 1)
        lay.addWidget(self.info)
        kn = QDialogButtonBox(QDialogButtonBox.Close)
        kn.rejected.connect(self.reject)
        lay.addWidget(kn)
        self.ergebnis = None
        self.neu_laden()

    def neu_laden(self, *_):
        self.ergebnis = e = nk.auswertung(self.db, self.merkmal.currentData())
        self.tabelle.setRowCount(len(e["zeilen"]))
        for r, z in enumerate(e["zeilen"]):
            for c, (_, name, st) in enumerate(AUSWERTUNG_SPALTEN):
                w = z.get(name)
                it = QTableWidgetItem(_z(w, st) if st is not None else str(w or ""))
                if st is not None:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if name == "prozent":
                    b = nk.bewertung(z["soll"], z["ist"])
                    if b:
                        it.setBackground(QBrush(stil.farbe(ROT_FLAECHE if b == "hoch" else GRUEN_FLAECHE)))
                self.tabelle.setItem(r, c, it)
        self.tabelle.resizeColumnsToContents()
        a = e["ausschuss"]
        self.info.setText(
            f"{e['auftraege']} nachkalkulierte Aufträge ausgewertet; nur erfasste Ist-Werte zählen (leer ist weder "
            "0 € noch „wie geplant“). Median und Streuung zeigen, wie sicher eine Abweichung ist; Richtwerte ändern "
            "sich nur über Einstellungen → Kennwerte aus der Nachkalkulation (mit Freigabe)."
            + (f" {e['ohne_soll']} ältere Nachkalkulation(en) ohne gespeichertes Soll: einmal öffnen und einen "
               "Ist-Wert speichern." if e["ohne_soll"] else "")
            + (f" Ausschuss: {a['stueck']:g} von {a['teile']} Teilen ({_z(100 * a['quote'], 2)} %)." if a["quote"]
               is not None else ""))


class IstZeitenDialog(QDialog):
    """Spalten der CSV zuordnen (Vorschlag nach den Überschriften) mit Vorschau, wie viele Teile getroffen werden."""

    def __init__(self, eltern, kopf, zeilen, teile):
        super().__init__(eltern)
        from . import istzeiten
        self._iz, self.kopf, self.zeilen, self.teile = istzeiten, kopf, zeilen, teile
        self.setWindowTitle("Ist-Zeiten aus CSV")
        lay = QVBoxLayout(self)
        t = QLabel(f"{len(zeilen)} Zeilen gelesen. Spalten zuordnen: die Zeilen werden über Position oder Artikel "
                   "(auch im Programmnamen) den Laserteilen zugeordnet.")
        t.setWordWrap(True)
        lay.addWidget(t)
        form = QFormLayout()
        vorschlag = istzeiten.vorschlag_zuordnung(kopf)
        self.wahl = {}
        for feld, titel in istzeiten.FELDER:
            cb = QComboBox()
            cb.addItem("– keine –", None)
            for i, k in enumerate(kopf):
                cb.addItem(k or f"Spalte {i + 1}", i)
            if vorschlag.get(feld) is not None:
                cb.setCurrentIndex(vorschlag[feld] + 1)
            cb.currentIndexChanged.connect(self._vorschau)
            form.addRow(titel, cb)
            self.wahl[feld] = cb
        self.einheit = QComboBox()
        self.einheit.addItems(istzeiten.EINHEITEN)
        self.einheit.currentIndexChanged.connect(self._vorschau)
        form.addRow("Einheit der Laufzeit (ohne Angabe)", self.einheit)
        self.gilt = QComboBox()
        self.gilt.addItems(istzeiten.ZEIT_GILT)
        self.gilt.currentIndexChanged.connect(self._vorschau)
        form.addRow("Laufzeit gilt", self.gilt)
        lay.addLayout(form)
        self.info = QLabel()
        self.info.setWordWrap(True)
        lay.addWidget(self.info)
        kn = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        kn.accepted.connect(self.accept)
        kn.rejected.connect(self.reject)
        lay.addWidget(kn)
        self._vorschau()

    def werte(self):
        return ({f: cb.currentData() for f, cb in self.wahl.items()}, self.einheit.currentText(),
                self.gilt.currentText())

    def _vorschau(self, *_):
        z, e, g = self.werte()
        if z.get("zeit") is None:
            self.info.setText("Bitte die Spalte Laufzeit wählen.")
            return
        je, offen = self._iz.zuordnen(self.teile, self.zeilen, z, e, g)
        self.info.setText(f"Treffer: {len(je)} von {len(self.teile)} Laserteilen"
                          + (f"; ohne Teil: {len(offen)} Zeilen (z. B. {offen[0]})" if offen else "") + ".")
