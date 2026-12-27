"""Fenster 'Material …' im Angebot (Patrick 22.10.2026: "€/m je Abmessung über einen Button ändern", "Fenster mit
dem Materialeinsatz je Abmessung", "alles zum Material, was man einstellen kann"): je Abmessung eine Zeile mit
Querschnitt, Materialeinsatz aus dem Schnittplan und den Materialwerten zum Ändern.

Alle Werte werden wie in den Spalten der Positionen gespeichert, und zwar an allen Positionen der Abmessung: Werkstoff, Oberfläche,
Stangenlänge abweichend (Lieferlänge), Material (Eigen-/Kundenmaterial) und Materialpreis [€/m] (preis_m, leer =
wieder berechnet aus Lieferlängen, Preisen bzw. Tonnenpreis mit Aufpreis der Oberfläche).

Zusatzfenster (Patrick 23.10.2026, Freigabe 1a–6a, abmessung_fenster.py): Doppelklick auf Stangen, Pos., Meter oder
Gewicht öffnet das Abmessungs-Fenster (Stangenbild, Schnittmuster, Bilanz, Teileliste), auf Material € oder berechnet
€/m den Preis-Aufbau, auf Querschnitt oder Abmessung die Profil-Info; Rechtsklick auf eine Zeile zeigt alle Schritte.
"""
import datetime

from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import bausteine, design, ek_anzeige, erp_preise, hilfe, naht, querschnitt, rechnen, stil, tempo, wand_dialog
from .stammdaten import (EIGENMATERIAL, KUNDENMATERIAL, MATERIAL_HERKUNFT, ROH, ROHR_FORMEN, ROHRARTEN, zahl_als_text,
                         zahl_aus_text)

GRAU = design.TEXT_GRAU
SPALTEN = ("", "Abmessung", "Werkstoff", "Oberfläche", "Lieferlänge [mm]", "Material", "Pos.", "Stangen", "Meter",
           "Gewicht [kg]", "Material [€]", "berechnet [€/m]", "Meterpreis [€/m]", "Stangen vorgegeben", "Rohrart",
           "ERP-Vorschlag [€/m]", "Lieferzeit Ø", "Lieferant (Vorschlag)")
LIEFERANT = 17      # Lieferantenvorschlag zum Bedarf (material_stamm.lieferant_vorschlag), Doppelklick = Vergleich
ERP_VORSCHLAG, LIEFERZEIT = 15, 16      # ERP-Kauf zum Bedarf (ein Klick übernimmt ihn), Lieferzeit aus dem ERP-Einkauf
VORGABE = 13        # Spalte mit dem Knopf für die von Hand vorgegebenen Stangen (stangen_vorgabe_dialog.py)
ROHRART = 14        # Rohrart je Abmessung (Patrick 31.10.2026, Plan 6a), nur Rund-, Quadrat- und Rechteckrohr
WIE_WERKSTOFF = "wie Werkstoff"
BILD = 44
# Bereiche der Materialdatenbank im Knopf „Materialdatenbank“ (material_bereiche.BEREICHE)
DATENBANK_BEREICHE = ("Dashboard", "Materialübersicht", "Einkaufspreise", "Lieferanten", "Preisverlauf", "ERP-Import")
# Doppelklick je Spalte: (Ziel, Tooltip); Ziel = Fenster ('abmessung:<Fokus>', 'preis', 'profil')
DOPPELKLICK = {0: ("profil", "Profil-Info: Querschnitt, Kennwerte, passende Maschinen"),
               1: ("profil", "Profil-Info: Querschnitt, Kennwerte, passende Maschinen"),
               6: ("abmessung:teile", "Abmessung öffnen: Teileliste"),
               7: ("abmessung:stangen", "Abmessung öffnen: Stangenbild, Schnittmuster und Teile"),
               8: ("abmessung:bilanz", "Abmessung öffnen: Meterbilanz (Teile, Schnittfugen, Endbeschnitt, Greiferrest, "
                   "Verschnitt)"),
               9: ("abmessung:bilanz", "Abmessung öffnen: Gewichtsbilanz"),
               10: ("preis", "Preis-Aufbau: Einkauf je Lieferlänge, Zuschlag, Verteilung auf die Positionen"),
               11: ("preis", "Preis-Aufbau mit Herkunft des Meterpreises (Lieferant, Gültig ab)"),
               17: ("lieferanten", "Lieferantenvergleich für den Bedarf dieser Abmessung")}


def _z(w, stellen=2):
    return "" if w is None else zahl_als_text(w, stellen)


def querschnitt_pixmap(profil, groesse=BILD, farbe=design.AKZENT):
    """Querschnitt des Profils (querschnitt.kontur) als Bild groesse × groesse; leer bei unbekannter Form."""
    bild = QPixmap(groesse, groesse)
    bild.fill(Qt.transparent)
    q = querschnitt.kontur(profil)
    if not q:
        return bild
    f, dx, dy = querschnitt.einpassen(q, groesse, groesse, rand=3)
    p = QPainter(bild)
    p.setRenderHint(QPainter.Antialiasing)

    def punkt(x, y):
        return QPointF(dx + x * f, groesse - dy - y * f)
    if q["flaechen"]:
        pfad = QPainterPath()
        pfad.setFillRule(Qt.OddEvenFill)
        for poly in q["flaechen"]:
            pfad.moveTo(punkt(*poly[0]))
            for x in poly[1:]:
                pfad.lineTo(punkt(*x))
            pfad.closeSubpath()
        p.setPen(QPen(stil.farbe(farbe), 1))
        p.setBrush(stil.farbe(design.EINGABE_RAHMEN))
        p.drawPath(pfad)
    if q["linien"]:
        pfad = QPainterPath()
        for zug in q["linien"]:
            pfad.moveTo(punkt(*zug[0]))
            for x in zug[1:]:
                pfad.lineTo(punkt(*x))
        p.setPen(QPen(stil.farbe(farbe), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawPath(pfad)
    p.end()
    return bild


def laengen_text(g):
    """Lieferlänge(n) der Abmessung: '6.000 mm' bzw. aus dem Schnittplan '3 × 6.000 + 1 × 12.000 mm'."""
    if len(g["laengen"]) > 1:
        return " + ".join(f"{n} × {_z(l, 0)}" for l, n in sorted(g["laengen"].items())) + " mm"
    laenge = next(iter(g["laengen"]), g["stange"])
    return f"{_z(laenge, 0)} mm" if laenge else ""


class MeterpreisDialog(QDialog):
    """Fenster 'Material …': je Abmessung Werkstoff, Oberfläche, Lieferlänge, Material (Eigen-/Kundenmaterial) und Meterpreis
    änderbar, dazu der Materialeinsatz laut Schnittplan; unten Handling Kundenmaterial des Angebots und die
    Materialwerte aus den Einstellungen (nur Anzeige). gruppen = rechnen.material_abmessungen(...), k = Kontext
    (profile, oberflaechen), kopf = Angebotskopf, laengen(g) = Lieferlängen der Abmessung [mm], einst = Einstellungen,
    veraltet: Schnittplan passt nicht mehr zu den Positionen. Nach 'Übernehmen': self.aenderungen = [(Gruppe,
    {Feld: Wert})] (nur geänderte Abmessungen, Felder der Positionen) und self.kopf_aenderungen = {Feld: Wert}; sind
    die von Hand vorgegebenen Stangen geändert, self.vorgaben = {Gruppenschlüssel: [[Länge, Anzahl], …]} für das ganze
    Angebot (sonst None)."""

    def __init__(self, parent, gruppen, k, kopf, laengen=None, einst=None, veraltet=False, ohne_plan=False, seite=None):
        super().__init__(parent)
        self.gruppen, self.kopf, self.k = gruppen, kopf, k
        self.aenderungen, self.kopf_aenderungen, self.vorgaben = [], {}, None
        # von Hand vorgegebene Stangen je Zeile [(Länge, Anzahl)] (rechnen.stangen_vorgabe), Knöpfe in Spalte VORGABE
        self.max_laenge = (rechnen.maschine(kopf, k) or {}).get("max_stange") if getattr(k, "maschinen", None) else None
        self.vorrat = [rechnen.stangen_vorgabe(kopf, g["gruppe"]) for g in gruppen]
        self.vorrat_knoepfe = []
        # seite = Angebot (AngebotSeite) für die Zusatzfenster, None = ohne; nachher = (Schritt, Wert) nach dem Schließen
        self.seite, self.veraltet, self.ohne_plan, self.nachher = seite, veraltet, ohne_plan, None
        self.zeigen = lambda fenster: fenster.exec()        # Tests ersetzen das Öffnen der Zusatzfenster
        self.setWindowTitle("Material je Abmessung")
        self.resize(1500, 360 + 52 * min(len(gruppen), 8))
        lay = QVBoxLayout(self)
        # Kopf wie die Materialdatenbank (Patrick 23.11.2026): Titel, Kennzahlen als Kacheln, Aktionen
        # UI Next Level Phase 4: Kopf wie die übrigen Seiten (Angebot und Kunde klein darüber, Titel groß)
        kopfzeile = QHBoxLayout()
        kopf_links = QVBoxLayout()
        kopf_links.setSpacing(0)
        self.kontext = QLabel(" · ".join(x for x in (kopf.get("nummer"), kopf.get("kunde")) if x))
        self.kontext.setObjectName("nebentext")
        if not self.kontext.text():  # nur ausblenden (geister.py)
            self.kontext.hide()
        titel = QLabel("Material je Abmessung")
        titel.setObjectName("seitentitel")
        kopf_links.addWidget(self.kontext)
        kopf_links.addWidget(titel)
        kopfzeile.addLayout(kopf_links)
        kopfzeile.addStretch(1)
        self.aktionen = {}
        if seite is not None:
            for text, fn, tipp in (
                    ("Material suchen und zuweisen …", lambda: self.datenbank_zuweisen(),
                     "Übernimmt die Eingaben und zeigt die Materialübersicht mit dem Material der markierten "
                     "Abmessung; dort den Positionen ein anderes Material zuweisen"),
                    ("Lieferantenvergleich …", lambda: self.lieferantenvergleich(),
                     "Lieferantenpreise der markierten Abmessung für den Bedarf laut Schnittplan vergleichen")):
                b = QPushButton(text)
                b.setToolTip(tipp)
                b.clicked.connect(fn)
                self.aktionen[text] = b
                kopfzeile.addWidget(b)
            db_knopf = QPushButton("Materialdatenbank")
            db_knopf.setObjectName("primaer")
            db_knopf.setToolTip("Übernimmt die Eingaben und öffnet einen Bereich der Materialdatenbank (Seite Material)")
            self.datenbank_menue = QMenu(db_knopf)
            for name in DATENBANK_BEREICHE:
                self.datenbank_menue.addAction(name + (" …" if name == "ERP-Import" else ""),
                                               lambda n=name: self.schliessen_mit("datenbank", n))
            db_knopf.setMenu(self.datenbank_menue)
            self.aktionen["Materialdatenbank"] = db_knopf
            kopfzeile.addWidget(db_knopf)
        lay.addLayout(kopfzeile)
        # Kennzahlen als schmale Leiste statt großer Kacheln (Phase 4), rechts ein Chip „alle mit Preis“
        geplant = [g for g in gruppen if g["stangen"]]
        ohne_preis = sum(1 for g in gruppen if g["berechnet"] is None and g["manuell"] is None and not g["kunde"])
        kunde = sum(1 for g in gruppen if g["kunde"])
        self.preis_chip = bausteine.chip("Alle Abmessungen mit Preis" if not ohne_preis else
                                         f"{ohne_preis} Abmessung{'en' if ohne_preis != 1 else ''} ohne Preis",
                                         "ok" if not ohne_preis else "fehler")
        leiste = bausteine.kennzahlleiste((
            ("abmessungen", "Abmessungen", str(len(gruppen))),
            ("stangen", "Stangen", _z(sum(g["stangen"] for g in geplant), 0) if geplant else "–"),
            ("meter", "Meter Einkauf", _z(sum(g["meter"] for g in geplant), 1) + " m" if geplant else "–"),
            ("kg", "Gewicht", _z(sum(g["kg"] for g in geplant), 1) + " kg" if geplant else "–"),
            ("kosten", "Material", _z(sum(g["kosten"] for g in geplant)) + " €" if geplant else "–"),
            ("kunde", "Kundenmaterial", str(kunde) if kunde else "–"),
            ("ohne_preis", "Ohne Preis", str(ohne_preis) if ohne_preis else "–")), rechts=(self.preis_chip,))
        self.kacheln = leiste.werte
        if ohne_preis:
            stil.textrolle(self.kacheln["ohne_preis"], "fehler")
        lay.addWidget(leiste)
        lay.addWidget(hilfe.Hinweis(
            "Alles zum Material dieses Angebots je Abmessung: Werkstoff, Oberfläche, Lieferlänge, Eigen- oder Kundenmaterial und "
            "Meterpreis gelten für alle Positionen der Abmessung und gehen nach 'Übernehmen' in die Kalkulation ein. "
            "Meterpreis grau = berechnet aus Lieferlängen, Preisen bzw. Tonnenpreis (mit Aufpreis der Oberfläche); ein "
            "eigener Wert steht fett, Feld leeren = wieder berechnet. Stangen, Meter, Gewicht und Material € kommen "
            "aus dem Schnittplan; nach einem anderen Werkstoff, einer anderen Lieferlänge oder Oberfläche bitte neu optimieren. "
            "Rohrart (ganz rechts): geschweißt, nahtlos, stranggepresst oder Naht innen geschabt für dieses Angebot.",
            schluessel="meterpreise"))
        if ohne_plan or veraltet:
            t = QLabel("Noch nicht optimiert: Stangen, Meter und Gewicht folgen nach dem Optimieren." if ohne_plan else
                       "Der Schnittplan passt nicht mehr zu den Positionen: Materialeinsatz bitte nach dem Optimieren "
                       "prüfen.")
            t.setObjectName("fehlertext")
            lay.addWidget(t)
        self.tabelle = QTableWidget(len(gruppen), len(SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(SPALTEN)
        # ohne Recht „Einkaufspreise anzeigen“: Meterpreise und ERP-Vorschlag ausgeblendet (M2.1 E, 27.12.2026)
        self.ek_verborgen = ek_anzeige.spalten_ausblenden(self.tabelle, (11, 12, ERP_VORSCHLAG),
                                                          getattr(seite, "db", None))
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.verticalHeader().setDefaultSectionSize(BILD + 6)
        self.tabelle.setIconSize(QSize(BILD, BILD))
        self.tabelle.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabelle.setSelectionMode(QAbstractItemView.SingleSelection)     # markierte Abmessung für die Aktionen oben
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabelle.setAlternatingRowColors(True)
        self.tabelle.setShowGrid(False)
        self.felder, self.werkstoffe, self.oberflaechen, self.laengen, self.herkunft = [], [], [], [], []
        self.rohrarten = []         # je Zeile QComboBox oder None (kein Hohlprofil)
        self.erp_knoepfe = []       # je Zeile QPushButton (ERP-Vorschlag übernehmen) oder None
        self.lieferzeiten = self._lieferzeiten()
        fett = QFont()
        fett.setBold(True)
        ob_liste = [ROH] + sorted(o for o in k.oberflaechen if o.lower() != ROH)
        for r, g in enumerate(gruppen):
            werte = {0: None, 1: g["profil"],
                     6: ", ".join(_z(p, 0) for p in g["positionen"] if p is not None),
                     7: _z(g["stangen"], 0) if g["stangen"] else "–", 8: _z(g["meter"], 1) if g["stangen"] else "–",
                     9: _z(g["kg"], 1) if g["stangen"] else "–", 10: _z(g["kosten"]) if g["stangen"] else "–",
                     11: _z(g["berechnet"]) if g["berechnet"] is not None else "–"}
            for c, w in werte.items():
                it = QTableWidgetItem("" if w is None else w)
                if c >= 7:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == 11:
                    it.setForeground(stil.farbe(GRAU))
                    if g["fehlt"]:
                        it.setToolTip(g["fehlt"])
                    if g.get("erp"):        # ERP-Preis des Angebots (erp_preise.py): Bemerkung nur intern
                        it.setText(it.text() + " ⓔ")
                        it.setToolTip((it.toolTip() + "\n" if it.toolTip() else "") + g["erp"]["bemerkung"])
                if c == 1:
                    it.setFont(fett)
                    it.setToolTip(f"Teile {_z(g['teile_m'], 1)} m"
                                  + (f", Ausnutzung {_z(100 * g['ausnutzung'], 1)} %" if g["ausnutzung"] else "")
                                  + (f", Lieferlängen laut Schnittplan: {laengen_text(g)}" if g["laengen"] else ""))
                if seite is not None and c in DOPPELKLICK:
                    it.setToolTip((it.toolTip() + "\n" if it.toolTip() else "") + "Doppelklick: " + DOPPELKLICK[c][1])
                self.tabelle.setItem(r, c, it)
            self.tabelle.item(r, 0).setIcon(QIcon(querschnitt_pixmap(k.profile.get(g["profil"]))))
            ws = QComboBox()
            ws.addItems(sorted(set(k.werkstoffe) | {g["werkstoff"]}))
            ws.setCurrentText(g["werkstoff"])
            ws.setToolTip("Werkstoff aller Positionen dieser Abmessung")
            self.werkstoffe.append(ws)
            self.tabelle.setCellWidget(r, 2, ws)
            ob = QComboBox()
            ob.addItems(ob_liste)
            ob.setCurrentText(g["oberflaeche"] or ROH)
            self.oberflaechen.append(ob)
            self.tabelle.setCellWidget(r, 3, ob)
            lg = QComboBox()
            lg.setEditable(True)
            werte_l = sorted({x for x in ((laengen(g) if laengen else []) + [g["stange"]]) if x})
            lg.addItems([_z(x, 0) for x in werte_l])
            lg.setCurrentText(_z(g["stange"], 0) if g["stange"] else "")
            lg.setToolTip("Lieferlänge der Stangen dieser Abmessung [mm] (Liste aus den Stammdaten Lieferlängen, "
                          "andere Länge eintippen); gleich der Standard-Stangenlänge des Angebots = keine Abweichung")
            self.laengen.append(lg)
            self.tabelle.setCellWidget(r, 4, lg)
            hk = QComboBox()
            hk.addItems(MATERIAL_HERKUNFT)
            hk.setCurrentText(KUNDENMATERIAL if g["kunde"] else EIGENMATERIAL)
            self.herkunft.append(hk)
            self.tabelle.setCellWidget(r, 5, hk)
            feld = QLineEdit()
            feld.setAlignment(Qt.AlignRight)
            feld.setPlaceholderText(_z(g["berechnet"]) if g["berechnet"] is not None else "Preis eintragen")
            if g["manuell"] is not None:
                feld.setText(_z(g["manuell"]))
            feld.textChanged.connect(lambda t, feld=feld: self._fett(feld))       # eigener Wert fett, berechnet normal
            self._fett(feld)
            feld.setToolTip("Eigener Meterpreis für diese Abmessung; leer = berechnet")
            self.felder.append(feld)
            self.tabelle.setCellWidget(r, 12, feld)
            hk.currentTextChanged.connect(lambda t, feld=feld: self._kunde(feld, t))
            self._kunde(feld, hk.currentText())
            kv = QPushButton()
            kv.setToolTip("Stangen von Hand vorgeben: welche Längen wie oft da sind (z. B. 3 × 6.000 + 2 × 4.500 mm); "
                          "die Optimierung plant dann nur mit diesen Stangen")
            kv.clicked.connect(lambda _=False, r=r: self.vorgabe_bearbeiten(r))
            self.vorrat_knoepfe.append(kv)
            self.tabelle.setCellWidget(r, VORGABE, kv)
            self._vorgabe_text(r)
            self.rohrarten.append(self._rohrart_feld(r, g, k))
            self.erp_knoepfe.append(self._erp_feld(r, g))
            lz = self.lieferzeiten.get((g["profil"], g["werkstoff"]))
            it = QTableWidgetItem(erp_preise.lieferzeit_text(lz, kurz=True) if lz else "–")
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it.setToolTip(("Zugesagte Lieferzeit aus dem ERP-Einkauf (Liefertermin minus Erfassungsdatum): "
                           + erp_preise.lieferzeit_text(lz)) if lz else
                          "Keine Lieferzeit aus dem ERP-Einkauf (EK-CSV mit der Spalte L-Termin einlesen)")
            self.tabelle.setItem(r, LIEFERZEIT, it)
            v = None if g["kunde"] else self._lieferant(g)
            it = QTableWidgetItem(f"{v['lieferant']} · {_z(v['preis_m'])} €/m" if v else "–")
            it.setToolTip((v["begruendung"] + "\nDoppelklick: " + DOPPELKLICK[LIEFERANT][1]) if v else
                          ("Kundenmaterial: kein Einkauf" if g["kunde"] else
                           "Kein gültiger Lieferantenpreis für dieses Material (Materialdatenbank, Lieferanten)"))
            self.tabelle.setItem(r, LIEFERANT, it)
        kopf_z = self.tabelle.horizontalHeader()
        for i, b in enumerate((BILD + 10, 130, 150, 95, 125, 140, 70, 60, 65, 85, 85, 110, 115, 175, 175, 150, 95, 210)):
            if b:
                self.tabelle.setColumnWidth(i, b)
        kopf_z.setSectionResizeMode(1, QHeaderView.Stretch)
        if seite is not None:
            for c, (_, tipp) in DOPPELKLICK.items():
                self.tabelle.horizontalHeaderItem(c).setToolTip("Doppelklick: " + tipp)
            self.tabelle.cellDoubleClicked.connect(self.oeffnen)
            self.tabelle.setContextMenuPolicy(Qt.CustomContextMenu)
            self.tabelle.customContextMenuRequested.connect(
                lambda punkt: self.kontextmenue(self.tabelle.indexAt(punkt).row(),
                                                self.tabelle.viewport().mapToGlobal(punkt)))
        from .material_detail import AbmessungDetail
        aktionen = {}
        if seite is not None:
            aktionen = {"Abmessung mit Schnittplan …": lambda r: self.abmessung(r),
                        "Preise der Abmessung …": lambda r: self.preis(r),
                        "Lieferantenvergleich …": lambda r: self.lieferantenvergleich(r)}
        self.detail = AbmessungDetail(aktionen)
        self.tabelle.itemSelectionChanged.connect(self._detail_neu)
        mitte = QSplitter(Qt.Horizontal)
        mitte.setChildrenCollapsible(False)
        mitte.addWidget(self.tabelle)
        mitte.addWidget(self.detail)
        mitte.setStretchFactor(0, 1)
        mitte.setStretchFactor(1, 0)
        lay.addWidget(mitte, 1)
        if gruppen:
            self.tabelle.selectRow(0)
        self._detail_neu()
        summe = sum(g["kosten"] for g in gruppen)
        self.summe = QLabel(f"Material gesamt laut Schnittplan: {_z(summe)} €  ·  "
                            f"{_z(sum(g['meter'] for g in gruppen), 1)} m  ·  {_z(sum(g['kg'] for g in gruppen), 1)} kg")
        self.summe.setObjectName("nebentext")
        lay.addWidget(self.summe)
        self.summe.setVisible(False)        # steht oben in den Kacheln
        unten = QFormLayout()
        unten.setContentsMargins(0, 0, 0, 0)
        self.handling = QLineEdit(_z(kopf.get("handling_beistellung"), 3) if kopf.get("handling_beistellung") else "")
        self.handling.setPlaceholderText("0")
        self.handling.setMaximumWidth(120)
        self.handling.setToolTip("Prüfen, Einlagern, Transport je m der beigestellten Stangen (nur Kundenmaterial)")
        unten.addRow("Handling Kundenmaterial [€/m]:", self.handling)
        e = einst or {}
        art = e.get("zuschlag_material_art")
        info = QLabel(f"Aus den Einstellungen: Zuschlag Material {_z(100 * rechnen._n(e.get('zuschlag_material')), 1)} %"
                      f"  ·  Händler-Mehrlänge {_z(rechnen.einstellung_wert(e, 'haendler_mehr_kurz'), 0)} mm bis "
                      f"{_z(rechnen.einstellung_wert(e, 'haendler_mehr_grenze'), 0)} mm Stangenlänge, darüber "
                      f"{_z(rechnen.einstellung_wert(e, 'haendler_mehr_lang'), 0)} mm" + (f" ({art})" if art else ""))
        info.setObjectName("nebentext")
        info.setToolTip("Gilt für alle Angebote; änderbar unter Einstellungen")
        unten.addRow("", info)
        # Fußleiste (Phase 4): Handling und Hinweis links, Abbrechen und Übernehmen rechts in einer Zeile
        fuss = QFrame()
        fuss.setObjectName("fussleiste")
        fz = QHBoxLayout(fuss)
        fz.setContentsMargins(0, design.ABSTAND, 0, 0)
        fz.addLayout(unten, 1)
        self.fehler = QLabel()
        self.fehler.setObjectName("fehlertext")
        lay.addWidget(self.fehler)
        lay.addWidget(fuss)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Übernehmen")
        knoepfe.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        knoepfe.button(QDialogButtonBox.Ok).setObjectName("primaer")
        knoepfe.accepted.connect(self.annehmen)
        knoepfe.rejected.connect(self.reject)
        fz.addWidget(knoepfe, 0, Qt.AlignBottom)

    @tempo.gemessen("Material: Detailbereich")
    def _detail_neu(self):
        """Detailbereich rechts auf die markierte Abmessung stellen."""
        r = self.zeile()
        g = self.gruppen[r] if 0 <= r < len(self.gruppen) else None
        self.detail.setzen(g, r, laengen_text(g) if g and g.get("laengen") else "")

    @tempo.gemessen("Material: Rohrart")
    def _rohrart_feld(self, r, g, k):
        """Auswahl der Rohrart dieser Abmessung (Spalte ROHRART): „wie Werkstoff (…)“ oder eine Rohrart für dieses
        Angebot; ohne Hohlprofil ein Strich. Ergebnis: QComboBox oder None."""
        if (k.profile.get(g["profil"]) or {}).get("form") not in ROHR_FORMEN:
            self.tabelle.setItem(r, ROHRART, QTableWidgetItem("–"))
            return None
        ra = QComboBox()
        vom_werkstoff = (k.werkstoffe.get(g["werkstoff"]) or {}).get("rohrart") or "nicht angegeben"
        ra.addItem(f"{WIE_WERKSTOFF} ({vom_werkstoff})", None)
        for x in ROHRARTEN:
            ra.addItem(x, x)
        jetzt = rechnen.rohrart_angebot(self.kopf, g["profil"], g["werkstoff"])
        ra.setCurrentIndex(max(0, ra.findData(jetzt)) if jetzt else 0)
        ra.setToolTip("Rohrart dieser Abmessung in diesem Angebot (geschweißt, nahtlos, stranggepresst, Naht innen "
                      "geschabt); „wie Werkstoff“ = aus den Stammdaten Werkstoffe. Ohne Naht entfällt die Nahtvorgabe "
                      "der Teile; die Angabe steht in Materialanfrage, Angebot und Werkstattpapieren.")
        self.tabelle.setCellWidget(r, ROHRART, ra)
        return ra

    def rohrarten_neu(self):
        """{Gruppe Profil|Werkstoff: Rohrart} nach den Eingaben oder None (unverändert)."""
        alt = dict(self.kopf.get("rohrarten") or {})
        neu = dict(alt)
        for g, ra in zip(self.gruppen, self.rohrarten):
            if ra is None:
                continue
            schl = naht.gruppe_schluessel(g["profil"], g["werkstoff"])
            if ra.currentData():
                neu[schl] = ra.currentData()
            else:
                neu.pop(schl, None)
        return neu if neu != alt else None

    @staticmethod
    def _fett(feld):
        f = feld.font()
        f.setBold(bool(feld.text().strip()))
        feld.setFont(f)

    @staticmethod
    def _kunde(feld, herkunft):
        """Kundenmaterial hat keinen Meterpreis: Feld gesperrt."""
        kunde = herkunft == KUNDENMATERIAL
        feld.setEnabled(not kunde)
        if kunde:
            feld.setPlaceholderText("Kundenmaterial")

    @staticmethod
    def _zahl(text, name):
        try:
            w = zahl_aus_text(text)
        except ValueError:
            raise ValueError(f"{name}: „{text}“ ist keine Zahl.") from None
        if w < 0:
            raise ValueError(f"{name} darf nicht negativ sein.")
        return w

    def _preis(self, g, feld):
        t = feld.text().strip()
        if not t or not feld.isEnabled():
            return None
        w = self._zahl(t, f"{g['profil']}: Meterpreis")
        # 0 = kein Preis von Hand; berechneten Wert unverändert bestätigt = bleibt berechnet
        if w == 0 or g["manuell"] is None and g["berechnet"] is not None and abs(w - round(g["berechnet"], 2)) < 0.005:
            return None
        return round(w, 4)

    def werte(self):
        """([(Gruppe, {Feld: Wert})] der geänderten Abmessungen, {Kopffeld: Wert}); ValueError bei ungültiger Eingabe."""
        out = []
        for i, g in enumerate(self.gruppen):
            neu = {}
            preis = self._preis(g, self.felder[i])
            if (preis is None) != (g["manuell"] is None) or preis is not None and abs(preis - g["manuell"]) > 1e-9:
                neu["preis_m"] = preis
            ws = self.werkstoffe[i].currentText()
            if ws != g["werkstoff"]:
                neu["werkstoff_id"] = ws
            ob = self.oberflaechen[i].currentText()
            if (ob if ob.lower() != ROH else "") != (g["oberflaeche"] or ""):
                neu["oberflaeche"] = ob
            t = self.laengen[i].currentText().strip()
            laenge = self._zahl(t, f"{g['profil']}: Lieferlänge") if t else None
            if laenge is not None and not 500 <= laenge <= 20000:
                raise ValueError(f"{g['profil']}: Lieferlänge zwischen 500 und 20.000 mm eintragen.")
            if laenge is not None and abs(laenge - (g["stange"] or 0)) > 1e-6:
                neu["stange"] = None if abs(laenge - rechnen._n(self.kopf.get("stange"))) < 1e-6 else int(round(laenge))
            hk = self.herkunft[i].currentText()
            if (hk == KUNDENMATERIAL) != g["kunde"]:
                neu["material_herkunft"] = hk
            if neu:
                out.append((g, neu))
        kopf = {}
        t = self.handling.text().strip()
        h = self._zahl(t, "Handling Kundenmaterial") if t else None
        if (h or None) != (self.kopf.get("handling_beistellung") or None):
            kopf["handling_beistellung"] = h or None
        ra = self.rohrarten_neu()
        if ra is not None:
            kopf["rohrarten"] = ra
        return out, kopf

    def annehmen(self):
        try:
            self.aenderungen, self.kopf_aenderungen = self.werte()
        except ValueError as e:
            self.fehler.setText(str(e))
            return
        self.vorgaben = self.vorgaben_neu(self.aenderungen)
        self.accept()

    # -------------------------------------------------------------- Stangen von Hand vorgegeben
    def _vorgabe_text(self, r):
        v = self.vorrat[r]
        k = self.vorrat_knoepfe[r]
        k.setText(rechnen.vorrat_text(v) if v else "keine …")
        f = k.font()
        f.setBold(bool(v))
        k.setFont(f)

    def vorgabe_bearbeiten(self, r, dialog=None):
        """Vorgegebene Stangen der Zeile r bearbeiten (stangen_vorgabe_dialog.VorgabeDialog); dialog(d) bedient den
        Dialog statt exec (Tests). Gespeichert wird mit 'Übernehmen' des Material-Fensters. Ergebnis: True = geändert."""
        from .stangen_vorgabe_dialog import VorgabeDialog
        g = self.gruppen[r]
        t = self.laengen[r].currentText().strip()
        try:
            standard = zahl_aus_text(t) if t else g["stange"]
        except ValueError:
            standard = g["stange"]
        d = VorgabeDialog(self, f"{g['profil']} · {rechnen.material_text(g['werkstoff'], g['oberflaeche'])}",
                          self.vorrat[r], self.max_laenge, standard)
        if not (dialog(d) if dialog else d.exec() == QDialog.Accepted) or d.vorrat is None:
            return False
        neu = [tuple(x) for x in d.vorrat]
        if neu == list(self.vorrat[r]):
            return False
        self.vorrat[r] = neu
        self._vorgabe_text(r)
        return True

    def vorgaben_neu(self, aenderungen):
        """Vorgegebene Stangen des ganzen Angebots nach den Eingaben {Gruppenschlüssel: [[Länge, Anzahl], …]}, mit
        dem Schlüssel der geänderten Abmessung (anderer Werkstoff, Oberfläche, Lieferlänge oder Material wandern mit),
        oder None, wenn sich nichts geändert hat."""
        alt = dict(self.kopf.get("stangen_vorgabe") or {})
        neu = {s: v for s, v in alt.items() if s not in {rechnen.laengen_schluessel(g["gruppe"]) for g in self.gruppen}}
        felder = {id(g): f for g, f in aenderungen}
        for g, v in zip(self.gruppen, self.vorrat):
            if not v:
                continue
            f = felder.get(id(g), {})
            ob = f.get("oberflaeche", g["oberflaeche"]) or ""
            stange = f["stange"] or self.kopf.get("stange") if "stange" in f else g["stange"]
            kunde = f["material_herkunft"] == KUNDENMATERIAL if "material_herkunft" in f else g["kunde"]
            gr = (g["profil"], f.get("werkstoff_id", g["werkstoff"]), "" if ob.lower() == ROH else ob, stange) + \
                (("Kunde",) if kunde else ()) + ((rechnen.MUSTER,) if g["gruppe"][-1] == rechnen.MUSTER else ())
            neu[rechnen.laengen_schluessel(gr)] = [list(x) for x in v]
        return neu if neu != alt else None

    # -------------------------------------------------------------- Zusatzfenster
    def oeffnen(self, r, c):
        """Doppelklick in Zeile r, Spalte c: passendes Zusatzfenster (DOPPELKLICK). Ergebnis: das Fenster oder None."""
        if self.seite is None or not 0 <= r < len(self.gruppen) or c not in DOPPELKLICK:
            return None
        ziel = DOPPELKLICK[c][0]
        if ziel.startswith("abmessung"):
            return self.abmessung(r, ziel.split(":")[1])
        if ziel == "lieferanten":
            return self.lieferantenvergleich(r)
        return self.preis(r) if ziel == "preis" else self.profil(r)

    def abmessung(self, r, fokus="stangen"):
        from .abmessung_fenster import AbmessungFenster
        f = AbmessungFenster(self, self.gruppen[r], fokus)
        self.zeigen(f)
        return f

    def preis(self, r):
        from .abmessung_fenster import PreisFenster
        f = PreisFenster(self, self.gruppen[r])
        self.zeigen(f)
        return f

    def profil(self, r):
        from .abmessung_fenster import ProfilFenster
        f = ProfilFenster(self, self.gruppen[r])
        self.zeigen(f)
        return f

    def menue_eintraege(self, r):
        """Einträge des Kontextmenüs einer Zeile: [(Text, Funktion, aktiv)]."""
        g = self.gruppen[r]
        geplant = bool(g["stangen"])
        from . import abmessung
        return [("Abmessung öffnen …", lambda: self.abmessung(r), True),
                ("Preis-Aufbau …", lambda: self.preis(r), True),
                ("Profil-Info …", lambda: self.profil(r), True),
                ("Stangen vorgeben …", lambda: self.vorgabe_bearbeiten(r), True),
                ("Wandstärke ändern …", lambda: self.schliessen_mit("wand", g),
                 not wand_dialog.aenderbar(g["profil"], self.k.profile.get(g["profil"]))),
                (None, None, None),
                ("12-m-Lösung für diese Abmessung …",
                 lambda: self.schliessen_mit("laengen", abmessung.laengen_indizes(self.seite.ergebnis, g)),
                 self.laengen_sinnvoll(g)),
                ("Online-Preise vergleichen …", lambda: self.onlinepreise(r), True),
                ("Materialanfrage nur für diese Abmessung …", lambda: self.schliessen_mit("anfrage", g),
                 geplant and not g["kunde"]),
                ("Schnittplan dieser Abmessung drucken …", lambda: self.drucken(g), geplant),
                ("Positionen dieser Abmessung im Angebot markieren", lambda: self.schliessen_mit("markieren", g), True),
                (None, None, None),
                ("Lieferantenvergleich …", lambda: self.lieferantenvergleich(r), True),
                ("Material suchen und zuweisen …", lambda: self.datenbank_zuweisen(r), True)]

    def onlinepreise(self, r, zeigen=True):
        """Online-Preise der Lieferanten für diese Abmessung (Menge = Meter laut Schnittplan für den Einstand)."""
        from .onlinepreise_dialog import OnlinePreiseDialog
        g = self.gruppen[r]
        d = OnlinePreiseDialog(self.seite.db, self, dict(profil_id=g["profil"], werkstoff_id=g["werkstoff"],
                                                         menge_m=g.get("meter") or None, stangenlaenge=g.get("stange")))
        if zeigen:
            self.zeigen(d)
        return d

    @tempo.gemessen("Material: ERP-Lieferzeiten")
    def _lieferzeiten(self):
        """{(Profil, Werkstoff): erp_preise.lieferzeit} aus dem ERP-Einkauf; leer ohne Angebot/Käufe."""
        db = getattr(self.seite, "db", None)
        if db is None:
            return {}
        try:
            from . import materialplattform as mp
            return {s: g["lieferzeit"] for s, g in mp.erp_gruppen(db).items() if g.get("lieferzeit")}
        except Exception:           # noqa: BLE001  (Anzeige: nie das Fenster verhindern)
            return {}

    @tempo.gemessen("Material: Lieferantenvorschlag")
    def _lieferant(self, g):
        """Lieferantenvorschlag für die Abmessung zum Bedarf laut Schnittplan (ohne Plan: Meter der Teile): dict mit
        lieferant, preis_m, begruendung oder None. Nur Anzeige, ändert nichts am Angebot."""
        db = getattr(self.seite, "db", None)
        if db is None:
            return None
        try:
            from . import material_stamm as ms
            from . import materialplattform as mp
            if not hasattr(self, "_lieferanten_zeilen"):
                self._lieferanten_zeilen = db.zeilen(mp.LIEFERANTEN_TABELLE)
            kgm = mp.kg_je_m(self.k.profile.get(g["profil"]) or {}, self.k.werkstoffe.get(g["werkstoff"]) or {})
            return ms.lieferant_vorschlag(self._lieferanten_zeilen, g["profil"], g["werkstoff"], kgm,
                                          g.get("meter") or g.get("teile_m") or 30.0)
        except Exception:           # noqa: BLE001  (Anzeige: nie das Fenster verhindern)
            return None

    @tempo.gemessen("Material: ERP-Vorschlag")
    def _erp_feld(self, r, g):
        """Spalte ERP-Vorschlag: Kauf aus dem ERP-Einkauf zum Bedarf dieser Abmessung (erp_preise.angebot_vorschlag).
        Direkt eingesetzte Käufe stehen nur da; ein Vorschlag wird mit einem Klick als Meterpreis dieses Angebots
        eingetragen (gilt nach 'Übernehmen'). Ergebnis: der Knopf oder None."""
        e = g.get("erp") or (None if g["kunde"] else rechnen.erp_preis(self.kopf, g["gruppe"], vorschlag=True))
        if not e:
            it = QTableWidgetItem("–")
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it.setToolTip("Kein passender Kauf im ERP-Einkauf" if not g["kunde"] else "Kundenmaterial: kein Einkauf")
            self.tabelle.setItem(r, ERP_VORSCHLAG, it)
            return None
        try:
            tag = datetime.date.fromisoformat(str(e.get("datum"))[:10]).strftime("%d.%m.%Y")
        except ValueError:
            tag = ""
        if g.get("erp"):
            it = QTableWidgetItem(f"{_z(e['preis'])} eingesetzt")
            it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            it.setToolTip(e.get("bemerkung") or "")
            self.tabelle.setItem(r, ERP_VORSCHLAG, it)
            return None
        b = QPushButton(f"{_z(e['preis'])}" + (f"  ({tag})" if tag else ""))
        b.setToolTip((e.get("bemerkung") or "") + "\nKlick: als Meterpreis für dieses Angebot eintragen "
                     "(gilt nach 'Übernehmen'; die Stammdaten bleiben unverändert)")
        b.clicked.connect(lambda _=False, r=r, p=e["preis"]: self.erp_uebernehmen(r, p))
        self.tabelle.setCellWidget(r, ERP_VORSCHLAG, b)
        return b

    def erp_uebernehmen(self, r, preis):
        """ERP-Vorschlag der Zeile als eigenen Meterpreis eintragen (nur dieses Angebot)."""
        self.felder[r].setText(_z(preis))
        self.tabelle.selectRow(r)

    def zeile(self):
        """Markierte Abmessung (Zeile) für die Aktionen im Kopf; ohne Markierung die erste."""
        r = self.tabelle.currentRow()
        return r if 0 <= r < len(self.gruppen) else (0 if self.gruppen else -1)

    def datenbank_zuweisen(self, r=None):
        """Eingaben übernehmen und die Materialübersicht mit dem Material der Abmessung zeigen (Zuweisen dort)."""
        r = self.zeile() if r is None else r
        return self.schliessen_mit("zuweisen", self.gruppen[r]) if r >= 0 else False

    def lieferantenvergleich(self, r=None, frage=True, dialog=None):
        """Lieferantenvergleich der Abmessung mit dem Bedarf laut Schnittplan (ohne Plan: Meter der Teile).
        dialog(d) bedient das Vergleichsfenster statt exec (Tests)."""
        r = self.zeile() if r is None else r
        m = getattr(getattr(self.seite, "f", None), "material", None)
        if r < 0 or m is None:
            return None
        g = self.gruppen[r]
        from . import material_bereiche
        bedarf = g.get("meter") or g.get("teile_m") or None
        # Materialplan 3.2: Anfrage direkt an einen Lieferanten des Vergleichs, wie „Materialanfrage nur für diese
        # Abmessung“ (nur mit Schnittplan und Eigenmaterial)
        anfrage = (lambda lief: self.schliessen_mit("anfrage", dict(g, lieferant=lief))) \
            if g["stangen"] and not g["kunde"] else None
        return material_bereiche.lieferantenvergleich(m, g["profil"], self.werkstoffe[r].currentText(), bedarf,
                                                      frage=frage, eltern=self, anfrage=anfrage, dialog=dialog)

    def kontextmenue(self, r, wo):
        if self.seite is None or not 0 <= r < len(self.gruppen):
            return
        menue = QMenu(self)
        for text, f, aktiv in self.menue_eintraege(r):
            if text is None:
                menue.addSeparator()
                continue
            a = menue.addAction(text)
            a.setEnabled(bool(aktiv))
            a.triggered.connect(f)
        menue.exec(wo)

    def laengen_sinnvoll(self, g):
        """Zeigt der Vergleich der Lieferlängen für diese Abmessung eine sinnvolle Lösung (wie der Knopf im Reiter)?"""
        from . import abmessung
        from .angebot_fenster import laengen_sinnvoll
        s = self.seite
        nur = abmessung.laengen_indizes(s.ergebnis, g)
        if not nur:
            return False
        erg = dict(s.ergebnis, laengen=[s.ergebnis["laengen"][i] for i in nur])
        return bool(laengen_sinnvoll(erg, s.kopf, s.positionen, s.k, s.tabellen, s.einst))

    def drucken(self, g):
        """Werkstattpapiere nur dieser Abmessung (Fenster bleibt offen)."""
        return self.seite.werkstatt_pdf(gruppe=g)

    def schliessen_mit(self, aktion, wert=None):
        """Material-Fenster mit 'Übernehmen' schließen (Eingaben werden gespeichert) und danach im Angebot aktion
        ausführen. False bei ungültiger Eingabe (Fenster bleibt offen)."""
        try:
            self.aenderungen, self.kopf_aenderungen = self.werte()
        except ValueError as e:
            self.fehler.setText(str(e))
            return False
        self.vorgaben = self.vorgaben_neu(self.aenderungen)
        self.nachher = (aktion, wert)
        self.accept()
        return True
