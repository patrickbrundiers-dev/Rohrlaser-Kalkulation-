"""Gewinde als eigene Zeilen mit Zeit (Plan „Gewinde als eigene Zusatzarbeit mit Zeiten“, Patrick 16.12.2026, P3).

GewindeTabelle ist ein eigenständiges Bauteil (kein fester Teil eines Dialogs): das Zusatzarbeiten-Fenster nutzt es
heute, das gemeinsame Fenster „Zusatzarbeiten“ (Reiter Bohrungen und Gewinde) setzt es unverändert ein.

Je Zeile: Gewinde (Größe aus den Stammdaten), Anzahl je Teil, Verfahren (schneiden | formen), Länge (leer = Wand,
formen = Wand × Kragenfaktor), Zeit je Gewinde (leer = berechnet, Platzhalter zeigt den gerechneten Wert), Zeit je Teil,
€ je Gewinde (leer = Bohrungen prüfen bzw. Stammdaten), Haken „nach dem Schweißen“ (Zeit zählt an der Baugruppe) und
Herkunft. Unten: Summe je Teil (Preis, Zeit) und der Hinweis, wenn ein Preis je Gewinde unter Zeit × Stundensatz liegt
(F3a, keine Preisänderung).

Schnittstelle:
  setzen(p, k, tabellen, kopf=None)   Position laden (gewinde.liste)
  liste()                             Zeilen [{groesse, anzahl, verfahren, laenge, zeit, preis, quelle, nach_schweissen}]
  text()                              Text „Gewinde geprüft“ ('4xM8; 2xM6') oder None
  json()                              positionen.gewinde_liste (JSON) oder None
  zeile_neu(z=None)                   Zeile anhängen
  geaendert                           Signal bei jeder Änderung
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QVBoxLayout, QWidget)

from . import gewinde, rechnen
from .eingabe import RechenSpinGanz
from .stil import ROT

SPALTEN = ("Gewinde", "Anzahl je Teil", "Verfahren", "Länge mm", "Zeit je Gewinde s", "Zeit je Teil",
           "€ je Gewinde", "nach dem Schweißen", "Herkunft")
TIPPS = ("Gewindegröße aus den Stammdaten Gewinde",
         "Gewinde dieser Größe und dieses Verfahrens je Teil",
         "schneiden = Gewinde schneiden (Standard), formen = nach Flowdrill geformt (Länge mit Kragenfaktor)",
         "Gewindelänge in mm: leer = Wand an der Bohrung (Rohr: Profilwand, Blech: Dicke), formen × Kragenfaktor",
         "Zeit je Gewinde in s: leer = berechnet (Grundzeit + Länge × 2 ÷ (Steigung × Drehzahl)) × Werkstofffaktor",
         "Zeit je Gewinde × Anzahl (nur für die Zeiten, nicht für den Preis)",
         "Preis je Gewinde in €: leer = Preis aus „Bohrungen prüfen“ bzw. den Stammdaten Gewinde",
         "Haken: wird erst an der Schweißbaugruppe geschnitten; die Zeit zählt dort (Arbeitsgang Gewindeschneiden)",
         "Woher die Zeile kommt: Bohrungen prüfen, STEP, Zeichnung oder von Hand")
GROESSE, ANZAHL, VERFAHREN, LAENGE, ZEIT, TEIL, PREIS, SCHWEISSEN, QUELLE = range(9)


def _zahl(text):
    t = (text or "").strip().replace(",", ".")
    if not t:
        return None
    try:
        return float(t)
    except ValueError:
        return None


def stundensatz(kopf, k, tabellen):
    """Stundensatz des Arbeitsschritts Gewinde [€/h] (wie in der Kalkulation) oder None."""
    if k is None:
        return None
    try:
        zb = rechnen.zeitbasis(kopf or {}, k, tabellen)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None         # ohne Maschine/Zeitbasis kein Hinweis „Preis unter Zeit“, Tabelle bleibt nutzbar
    schritt = {z.get("schritt"): z for z in zb["schritte"]}
    return rechnen._schritt_satz(zb, schritt.get("Gewinde"), "Gewinde")[1]


class GewindeTabelle(QWidget):
    geaendert = Signal()

    def __init__(self, parent=None, schweissen=True):
        """schweissen=False blendet die Spalte „nach dem Schweißen“ aus (Positionen ohne Baugruppe)."""
        super().__init__(parent)
        self.p, self.k, self.tabellen, self.kopf = {}, None, {}, None
        self.gewinde_tab, self.einst = [], {}
        self.wand = self.kategorie = self.werkstoff = None
        self.satz = None
        self._laden = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tabelle = QTableWidget(0, len(SPALTEN))
        self.tabelle.setObjectName("gewinde_tabelle")
        self.tabelle.setHorizontalHeaderLabels(SPALTEN)
        for i, tipp in enumerate(TIPPS):
            self.tabelle.horizontalHeaderItem(i).setToolTip(tipp)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabelle.verticalHeader().setDefaultSectionSize(26)
        self.tabelle.verticalHeader().hide()
        for i, b in enumerate((80, 105, 100, 85, 130, 85, 100, 160)):
            self.tabelle.setColumnWidth(i, b)
        self.tabelle.horizontalHeader().setSectionResizeMode(QUELLE, QHeaderView.Stretch)
        self.tabelle.setColumnHidden(SCHWEISSEN, not schweissen)
        lay.addWidget(self.tabelle, 1)
        leiste = QHBoxLayout()
        self.dazu = QPushButton("Gewinde hinzufügen")
        self.dazu.setToolTip("Neue Zeile: Gewinde, Anzahl und Verfahren in der Zeile wählen")
        self.dazu.clicked.connect(lambda: self.zeile_neu())
        self.weg = QPushButton("Markierte entfernen")
        self.weg.clicked.connect(self.entfernen)
        leiste.addWidget(self.dazu)
        leiste.addWidget(self.weg)
        leiste.addStretch(1)
        self.summe = QLabel()
        self.summe.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        leiste.addWidget(self.summe)
        lay.addLayout(leiste)
        self.hinweis = QLabel()
        self.hinweis.setObjectName("nebentext")
        self.hinweis.setWordWrap(True)
        lay.addWidget(self.hinweis)

    # ------------------------------------------------------------------ Laden
    def setzen(self, p, k, tabellen, kopf=None):
        self.p, self.k, self.tabellen, self.kopf = dict(p or {}), k, tabellen or {}, kopf
        self.gewinde_tab = list(self.tabellen.get("gewinde") or ())
        self.einst = self.tabellen.get("einstellungen") or {}
        if k is not None:
            self.wand, self.kategorie, self.werkstoff = gewinde._wand_werkstoff(self.p, k)
        tab = dict(self.tabellen, einstellungen=self.einst)
        self.satz = stundensatz(kopf, k, tab)
        self._laden = True
        self.tabelle.setRowCount(0)
        for z in gewinde.liste(self.p, self.gewinde_tab, self.einst):
            self.zeile_neu(z)
        self._laden = False
        self.aktualisieren()

    def zeile_neu(self, z=None):
        z = dict(z or {})
        r = self.tabelle.rowCount()
        self.tabelle.insertRow(r)
        groesse = QComboBox()
        namen = [str(g.get("gewinde")) for g in self.gewinde_tab if g.get("gewinde")]
        if z.get("groesse") and z["groesse"] not in namen:
            namen.append(z["groesse"])
        groesse.addItems(namen)
        if z.get("groesse"):
            groesse.setCurrentText(z["groesse"])
        anzahl = RechenSpinGanz()
        anzahl.setRange(1, 999)
        anzahl.setSuffix(" ×")
        anzahl.setValue(int(z.get("anzahl") or 1))
        verfahren = QComboBox()
        for v in gewinde.VERFAHREN:
            verfahren.addItem(v, v)
        verfahren.setCurrentText(z.get("verfahren") or gewinde.einstellung(self.einst, "gewinde_verfahren"))
        laenge, zeit, preis = QLineEdit(), QLineEdit(), QLineEdit()
        for feld, n in ((laenge, "laenge"), (zeit, "zeit"), (preis, "preis")):
            if isinstance(z.get(n), (int, float)):
                feld.setText(rechnen.zahl(z[n], 2))
            feld.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            feld.textChanged.connect(self._geaendert)
        schweissen = QCheckBox()
        schweissen.setChecked(bool(z.get("nach_schweissen")))
        teil = QLabel()
        teil.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        quelle = QLabel(z.get("quelle") or gewinde.HAND)
        quelle.setProperty("quelle", z.get("quelle") or gewinde.HAND)
        for spalte, w in ((GROESSE, groesse), (ANZAHL, anzahl), (VERFAHREN, verfahren), (LAENGE, laenge),
                          (ZEIT, zeit), (TEIL, teil), (PREIS, preis), (SCHWEISSEN, schweissen), (QUELLE, quelle)):
            self.tabelle.setCellWidget(r, spalte, w)
        groesse.currentTextChanged.connect(self._geaendert)
        verfahren.currentTextChanged.connect(self._geaendert)
        anzahl.valueChanged.connect(self._geaendert)
        schweissen.toggled.connect(self._geaendert)
        if not self._laden:
            self.aktualisieren()
            self.geaendert.emit()
        return r

    def entfernen(self):
        for r in sorted({i.row() for i in self.tabelle.selectedIndexes()}, reverse=True):
            self.tabelle.removeRow(r)
        self.aktualisieren()
        self.geaendert.emit()

    def _geaendert(self, *_):
        if self._laden:
            return
        self.aktualisieren()
        self.geaendert.emit()

    # ------------------------------------------------------------------ Werte
    def _zeile(self, r):
        w = self.tabelle.cellWidget
        return dict(groesse=w(r, GROESSE).currentText().strip(), anzahl=int(w(r, ANZAHL).value()),
                    verfahren=w(r, VERFAHREN).currentData() or gewinde.SCHNEIDEN,
                    laenge=_zahl(w(r, LAENGE).text()), zeit=_zahl(w(r, ZEIT).text()), preis=_zahl(w(r, PREIS).text()),
                    quelle=w(r, QUELLE).property("quelle") or gewinde.HAND,
                    nach_schweissen=w(r, SCHWEISSEN).isChecked())

    def liste(self):
        return [z for z in (self._zeile(r) for r in range(self.tabelle.rowCount())) if z["groesse"]]

    def text(self):
        return gewinde.text(self.liste())

    def json(self):
        return gewinde.schreiben(self.liste())

    def fehler(self):
        """Erste ungültige Eingabe (Text) oder None."""
        w = self.tabelle.cellWidget
        for r in range(self.tabelle.rowCount()):
            for spalte, name in ((LAENGE, "Länge"), (ZEIT, "Zeit"), (PREIS, "Preis")):
                t = w(r, spalte).text().strip()
                if t and (_zahl(t) is None or _zahl(t) < 0):
                    return f"Gewinde Zeile {r + 1}: {name} „{t}“ ist keine Zahl ≥ 0."
        preis = {}
        for z in self.liste():       # Preis je Gewinde gilt je Größe (rechnen.gewinde_preis: Anzahl × Preis)
            if z["preis"] is not None and preis.setdefault(z["groesse"], z["preis"]) != z["preis"]:
                return (f"Gewinde {z['groesse']}: verschiedene Preise je Gewinde in mehreren Zeilen; der Preis gilt "
                        "für alle Gewinde einer Größe.")
        return None

    # ------------------------------------------------------------------ Anzeige
    def _preis(self, z, preise_pos):
        if z.get("preis") is not None:
            return z["preis"]
        if z["groesse"] in preise_pos:
            return preise_pos[z["groesse"]]
        return gewinde._tab_zeile(z["groesse"], self.gewinde_tab).get("preis")

    def aktualisieren(self):
        """Platzhalter (berechnete Werte), Zeit je Teil, Summe und Hinweis neu."""
        preise_pos = {}
        if self.p.get("bohrbild"):
            from .bohrbild import gewinde_preise
            preise_pos = gewinde_preise(self.p["bohrbild"])
        w = self.tabelle.cellWidget
        summe_eur = summe_s = schweissen_s = 0.0
        zeilen, preise_ = [], {}
        hand = gewinde.preise(self.liste())
        for r in range(self.tabelle.rowCount()):
            z = self._zeile(r)
            if not z["groesse"]:
                continue
            ohne = dict(z, zeit=None)
            berechnet = gewinde.zeit_je_gewinde(ohne, self.wand, self.kategorie, self.werkstoff, self.gewinde_tab,
                                                self.einst) if self.k is not None else None
            w(r, LAENGE).setPlaceholderText(rechnen.zahl(gewinde.laenge(ohne, self.wand, self.einst), 1)
                                            if self.wand else "")
            w(r, ZEIT).setPlaceholderText(rechnen.zahl(berechnet, 1) if berechnet is not None else "")
            preis = self._preis(dict(z, preis=None), preise_pos)
            w(r, PREIS).setPlaceholderText(rechnen.zahl(preis, 2) if isinstance(preis, (int, float)) else "–")
            t = z["zeit"] if z["zeit"] is not None else berechnet
            w(r, TEIL).setText(f"{rechnen.zahl(t * z['anzahl'], 1)} s" if t is not None else "")
            p_eff = self._preis(dict(z, preis=hand.get(z["groesse"])), preise_pos)
            summe_eur += z["anzahl"] * (p_eff or 0.0)
            if t is not None:
                if z["nach_schweissen"]:
                    schweissen_s += t * z["anzahl"]
                else:
                    summe_s += t * z["anzahl"]
                zeilen.append(dict(z, zeit_s=t))
            if isinstance(p_eff, (int, float)):
                preise_.setdefault(z["groesse"], p_eff)
        an = gewinde.zeiten_an(self.einst)
        text = f"Je Teil {rechnen.zahl(summe_eur)} €"
        if self.k is not None and an:
            text += f" · Zeit {rechnen.zahl(summe_s, 1)} s"
            if schweissen_s:
                text += f" (+ {rechnen.zahl(schweissen_s, 1)} s an der Baugruppe)"
        self.summe.setText(text)
        teile = []
        if not an:
            teile.append("Gewindezeiten sind aus (Einstellungen → Gewinde (Zeiten)); der Preis bleibt € je Gewinde.")
        else:
            teile.append("Preis bleibt € je Gewinde; die Zeit zählt nur für Zeiten, Auslastung und Nachkalkulation.")
        unter = gewinde.preis_unter_zeit(zeilen, preise_, self.satz) if an else []
        if unter:
            teile.append(f"<span style='color:{ROT}'>Preis unter Zeit × Stundensatz ({rechnen.zahl(self.satz, 2)} €/h): "
                         + ", ".join(f"{g} {rechnen.zahl(pr)} € &lt; {rechnen.zahl(ko)} €" for g, pr, ko in unter)
                         + "</span>")
        self.hinweis.setText(" ".join(teile))
        self.unter_zeit = unter
