"""Fenster „Rahmen- und Gestellgenerator (3D)“ (Rahmengenerator 2.0, Phase 2, Patrick 11.12.2026): Rahmen und
Gestelle ohne CAD aus Knoten und Rohren aufbauen.

Links Tabellen (Rohre, Knoten, Parameter, Verbindungen) für die genaue Eingabe – Zahlen oder Rechnungen mit Parametern
wie B/2 –, rechts die 3D-Ansicht mit dem Werkzeug konstruktion_werkzeug (wählen, Knoten ziehen mit Fang). Oben die
Aktionen (Vorlage, Knoten, Rohr, Teilen, Löschen, Verbindungen vorschlagen, Rückgängig/Wiederholen, Fugen prüfen),
unten Ampel und Prüfliste; ein Klick auf einen Befund wählt das Element bzw. den Knoten.
Jede Änderung ist genau ein Rückgängig-Schritt und rechnet die Konstruktion neu (konstruktion.berechnen). Solange sie
rot ist, zeigt die Vorschau nur das Gerüst aus geraden Rohren und OK ist gesperrt.
Reiter Stückliste: Stück- und Zuschnittliste (konstruktion_ausgabe).
Nach OK steht in self.ergebnis dict(konstruktion, erg, profil_id, werkstoff_id, saetze, name, befunde, elemente)."""
import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMenu, QPlainTextEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QVBoxLayout, QWidget)

from . import konstruktion as ko
from . import konstruktion_pruefung as kp
from . import konstruktion_verbindung as kvb
from . import konstruktion_vorlagen as kv
from . import rahmen, stil
from .eingabe import RechenSpinGanz

RASTER = 10.0
MAX_VERLAUF = 200
FARBE = {kp.ROT: "#C62828", kp.GELB: "#B26A00", kp.GRUEN: "#2E7D32"}
TEXT = {kp.ROT: "Rot: nicht übernehmbar", kp.GELB: "Gelb: übernehmbar, bitte Hinweise prüfen",
        kp.GRUEN: "Grün: gerechnet ohne Befund"}
VORLAGEN = ("Rechteckrahmen 1200 × 800 (Gehrung)", "Trapezrahmen 1200/800 × 900 (Gehrung)",
            "Untergestell 1200 × 800, vorne 900, hinten 1400", "A-Gestell 1200 × 1500 mit Querträger und Mittelsteg",
            "Portalrahmen 2000 × 1800 mit Diagonalen", "Schräges Untergestell mit Diagonalstreben",
            "Räumliches Gestell (Böcke, zwei Ebenen, Diagonale)", "Freies Fünfeck mit Strebe",
            "Rahmen mit Überständen, Stutzen und Bohrungen (Beispiel PX5 725 × 700)",
            "Kastengestell mit Zwischenebene (Länge × Breite × Höhe, Abstand)",
            "Triangel-Rahmen aus zwei A-Böcken (Rundrohr)")
RICHTUNGEN = {"+X": (1.0, 0.0, 0.0), "−X": (-1.0, 0.0, 0.0), "+Y": (0.0, 1.0, 0.0), "−Y": (0.0, -1.0, 0.0),
              "+Z": (0.0, 0.0, 1.0), "−Z": (0.0, 0.0, -1.0)}
E_SPALTEN = ("Rohr", "von", "bis", "Name", "Gruppe", "Profil", "Drehung °", "Überstand von", "Überstand bis",
             "Länge")
K_SPALTEN = ("Knoten", "X", "Y", "Z")


def _wert_text(w):
    if w is None:
        return ""
    if isinstance(w, float) and w.is_integer():
        return str(int(w))
    return str(w)


def _wert_lesen(text):
    """Zahl, wenn der Text eine ist, sonst der Text (Rechnung mit Parametern)."""
    t = (text or "").strip().replace(",", ".")
    if not t:
        return 0.0
    try:
        return float(t)
    except ValueError:
        return (text or "").strip()


def neue_id(praefix, vorhanden):
    vorhanden = set(vorhanden)
    i = 1
    while f"{praefix}{i}" in vorhanden:
        i += 1
    return f"{praefix}{i}"


class KonstruktionDialog(QDialog):
    def __init__(self, parent, profile, werkstoffe, konstruktion=None, profil_id=None, werkstoff=None, name=""):
        super().__init__(parent)
        self.setWindowTitle("Rahmen- und Gestellgenerator (3D)")
        self.profile = {pid: p for pid, p in (profile or {}).items() if (p or {}).get("form") in rahmen.PROFILE}
        self.ergebnis = None
        self.raster = RASTER
        self.namen_zeigen = True
        self.auswahl = set()
        self.pkt, self.rechnung = {}, None
        self._still = 0
        if konstruktion is not None:
            self.k = ko.lesen(konstruktion)
        else:
            pid = profil_id if profil_id in self.profile else (sorted(self.profile, key=str.lower) or [None])[0]
            self.k = ko.neu(pid, werkstoff)
        self._verlauf, self._pos = [ko.text(self.k)], 0
        self._bauen(werkstoffe, werkstoff, name)
        self.neu_rechnen()

    # ------------------------------------------------------------------ Aufbau
    def _knopf(self, text, slot, tipp=""):
        b = QPushButton(text)
        b.setToolTip(tipp)
        b.clicked.connect(lambda _=False: slot())
        self._leiste.addWidget(b)
        return b

    def _bauen(self, werkstoffe, werkstoff, name):
        aussen = QVBoxLayout(self)
        oben = QWidget()
        self._leiste = QHBoxLayout(oben)
        self._leiste.setContentsMargins(0, 0, 0, 0)
        self.vorlage = QPushButton("Vorlage …")
        menue = QMenu(self.vorlage)
        for i, t in enumerate(VORLAGEN):
            menue.addAction(t).triggered.connect(lambda _=False, n=i: self.vorlage_laden(n))
        self.vorlage.setMenu(menue)
        self._leiste.addWidget(self.vorlage)
        self.k_neu = self._knopf("Knoten +", self.knoten_neu, "Neuer Knoten neben dem gewählten (bzw. im Nullpunkt)")
        self.e_neu = self._knopf("Rohr +", self.element_neu, "Rohr zwischen zwei gewählten Knoten; bei einem gewählten "
                                                             "Knoten mit neuem Knoten 500 mm daneben")
        self.teilen = self._knopf("Teilen", self.element_teilen, "Gewähltes Rohr in der Mitte teilen (neuer Knoten)")
        self.loeschen_k = self._knopf("Löschen", self.loeschen, "Gewählte Rohre und Knoten löschen (Entf)")
        self.vorschlag = self._knopf("Verbindungen vorschlagen", self.verbindungen_vorschlagen,
                                     "An jedem Knoten ohne Verbindung: Gehrung oder Stoß nach Regel")
        self.zurueck = self._knopf("Rückgängig", self.rueckgaengig, "Strg+Z")
        self.vor = self._knopf("Wiederholen", self.wiederholen, "Strg+Y")
        self.pruefen_k = self._knopf("Fugen prüfen", self.fugen_pruefen,
                                     "Alle Gehrungen und Stöße an den echten 3D-Rohren nachmessen")
        self.spiegeln_k = self._knopf("Spiegeln", self.spiegeln, "Ganze Konstruktion links/rechts spiegeln (an der "
                                                                 "Mitte quer zu X), Bohrungen mit")
        self.bohrung_k = self._knopf("Bohrung …", self.bohrung_dialog, "Bohrung in das gewählte Rohr (Ø, Abstand vom "
                                                                      "Rohrende, Richtung im Raum)")
        self._leiste.addStretch(1)
        self._leiste.addWidget(QLabel("Raster"))
        self.raster_feld = QDoubleSpinBox()
        self.raster_feld.setRange(0.0, 1000.0)
        self.raster_feld.setDecimals(1)
        self.raster_feld.setSuffix(" mm")
        self.raster_feld.setValue(self.raster)
        self.raster_feld.setToolTip("Fang beim Ziehen von Knoten; 0 = frei. Alt beim Ziehen = frei.")
        self.raster_feld.valueChanged.connect(self._raster)
        self._leiste.addWidget(self.raster_feld)
        self.stecken = QCheckBox("Stöße stecken")
        self.stecken.setToolTip("An allen Stößen Steckverbindungen (Nasen und Schlitze); Satz in 3D legt sie nach OK "
                                "an, wie beim Rahmen-Assistenten")
        self.stecken.setChecked(bool(self.k.get("stecken")))
        self.stecken.toggled.connect(self._stecken)
        self._leiste.addWidget(self.stecken)
        self.namen = QCheckBox("Namen")
        self.namen.setChecked(True)
        self.namen.toggled.connect(self._namen)
        self._leiste.addWidget(self.namen)
        aussen.addWidget(oben)

        teiler = QSplitter(Qt.Horizontal)
        links = QWidget()
        lay = QVBoxLayout(links)
        lay.setContentsMargins(0, 0, 0, 0)
        form = QFormLayout()
        self.profil = QComboBox()
        self.profil.addItems(sorted(self.profile, key=str.lower))
        if self.k.get("profil_id") in self.profile:
            self.profil.setCurrentText(self.k["profil_id"])
        self.profil.setToolTip("Profil aller Rohre ohne eigenes Profil")
        self.profil.currentTextChanged.connect(self._profil_vorgabe)
        self.werkstoff = QComboBox()
        self.werkstoff.addItems([""] + sorted(werkstoffe or (), key=str.lower))
        if (self.k.get("werkstoff_id") or werkstoff) in (werkstoffe or ()):
            self.werkstoff.setCurrentText(self.k.get("werkstoff_id") or werkstoff)
        self.werkstoff.currentTextChanged.connect(self._werkstoff_vorgabe)
        self.saetze = RechenSpinGanz()
        self.saetze.setRange(1, 100000)
        self.name = QLineEdit(name or "")
        self.name.setPlaceholderText("leer = Gestell")
        zeile = QHBoxLayout()
        zeile.addWidget(self.profil, 2)
        zeile.addWidget(QLabel("Werkstoff"))
        zeile.addWidget(self.werkstoff, 1)
        form.addRow("Profil", zeile)
        zeile2 = QHBoxLayout()
        zeile2.addWidget(self.name, 2)
        zeile2.addWidget(QLabel("Sätze"))
        zeile2.addWidget(self.saetze)
        self.gespiegelt = QCheckBox("gespiegelt dazu")
        self.gespiegelt.setToolTip("Beim OK zusätzlich die gespiegelte Ausführung als eigenen Satz anlegen (gleiche "
                                   "Anzahl Sätze), z. B. 2 × rechts und 2 × links")
        zeile2.addWidget(self.gespiegelt)
        form.addRow("Name", zeile2)
        lay.addLayout(form)
        self.reiter = QTabWidget()
        self.t_el = self._tabelle(E_SPALTEN)
        self.t_kn = self._tabelle(K_SPALTEN)
        self.t_par = self._tabelle(("Parameter", "Wert"))
        self.t_vb = self._tabelle(("Knoten", "Verbindung", "Rohre"))
        par = QWidget()
        pl = QVBoxLayout(par)
        pl.setContentsMargins(0, 0, 0, 0)
        pl.addWidget(self.t_par)
        b = QPushButton("Parameter +")
        b.clicked.connect(lambda _=False: self.parameter_neu())
        pl.addWidget(b)
        self.stueckliste = QPlainTextEdit()
        self.stueckliste.setReadOnly(True)
        sl = QWidget()
        sll = QVBoxLayout(sl)
        sll.setContentsMargins(0, 0, 0, 0)
        sll.addWidget(self.stueckliste)
        self.pdf_k = QPushButton("Stückliste als PDF …")
        self.pdf_k.setToolTip("Stückliste, Zuschnitt, Verbindungen und 3D-Bild als PDF (interne Dokumentation)")
        self.pdf_k.clicked.connect(lambda _=False: self.pdf_speichern())
        sll.addWidget(self.pdf_k)
        for t, w in (("Rohre", self.t_el), ("Knoten", self.t_kn), ("Parameter", par), ("Verbindungen", self.t_vb),
                     ("Stückliste", sl)):
            self.reiter.addTab(w, t)
        lay.addWidget(self.reiter, 1)
        self.ampel = QLabel()
        self.ampel.setWordWrap(True)
        lay.addWidget(self.ampel)
        self.befunde = QListWidget()
        self.befunde.setMaximumHeight(130)
        self.befunde.itemClicked.connect(self._befund_gewaehlt)
        lay.addWidget(self.befunde)
        self.rohre = QLabel()
        self.rohre.setWordWrap(True)
        lay.addWidget(self.rohre)
        teiler.addWidget(links)
        from .ansicht3d import Ansicht3DMitKnoepfen
        from .konstruktion_werkzeug import Werkzeug
        self.ansicht = Ansicht3DMitKnoepfen()
        self.ansicht.setMinimumSize(320, 260)
        teiler.addWidget(self.ansicht)
        teiler.setStretchFactor(0, 2)
        teiler.setStretchFactor(1, 3)
        aussen.addWidget(teiler, 1)
        self.werkzeug = Werkzeug(self)
        self.ansicht.ansicht.werkzeug_setzen(self.werkzeug)
        self.status = QLabel()
        aussen.addWidget(self.status)
        self.knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.knoepfe.accepted.connect(self._ok)
        self.knoepfe.rejected.connect(self.reject)
        aussen.addWidget(self.knoepfe)
        self.saetze.valueChanged.connect(lambda _=0: self._stueckliste_zeigen())
        self.t_el.cellChanged.connect(self._el_geaendert)
        self.t_kn.cellChanged.connect(self._kn_geaendert)
        self.t_par.cellChanged.connect(self._par_geaendert)
        for t in (self.t_el, self.t_kn):
            t.itemSelectionChanged.connect(self._tabelle_gewaehlt)
        self.resize(1200, 760)

    def _tabelle(self, spalten):
        t = QTableWidget(0, len(spalten))
        t.setHorizontalHeaderLabels(spalten)
        t.verticalHeader().setVisible(False)
        t.setSelectionBehavior(QAbstractItemView.SelectRows)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.horizontalHeader().setStretchLastSection(True)
        return t

    # ------------------------------------------------------------------ Verlauf
    def _schritt(self, neu=None):
        """Änderung abschließen: ein Rückgängig-Schritt, neu rechnen."""
        if neu is not None:
            self.k = neu
        t = ko.text(self.k)
        if t != self._verlauf[self._pos]:
            del self._verlauf[self._pos + 1:]
            self._verlauf.append(t)
            if len(self._verlauf) > MAX_VERLAUF:
                del self._verlauf[0]
            self._pos = len(self._verlauf) - 1
        self.neu_rechnen()

    def _stand_laden(self):
        self.k = ko.lesen(self._verlauf[self._pos])
        self._still += 1
        try:
            self.stecken.setChecked(bool(self.k.get("stecken")))
        finally:
            self._still -= 1

    def rueckgaengig(self):
        if self._pos > 0:
            self._pos -= 1
            self._stand_laden()
            self._auswahl_bereinigen()
            self.neu_rechnen()

    def wiederholen(self):
        if self._pos < len(self._verlauf) - 1:
            self._pos += 1
            self._stand_laden()
            self._auswahl_bereinigen()
            self.neu_rechnen()

    def keyPressEvent(self, e):
        if e.modifiers() & Qt.ControlModifier and e.key() == Qt.Key_Z:
            self.rueckgaengig()
            return
        if e.modifiers() & Qt.ControlModifier and e.key() == Qt.Key_Y:
            self.wiederholen()
            return
        super().keyPressEvent(e)

    # ------------------------------------------------------------------ Rechnen und Anzeigen
    def neu_rechnen(self):
        self.pkt, _ = ko.punkte(self.k)
        self.rechnung = ko.berechnen(self.k, self.profile)
        self._tabellen_fuellen()
        self._befunde_zeigen(self.rechnung["befunde"])
        self._vorschau()
        r = self.rechnung
        self.knoepfe.button(QDialogButtonBox.Ok).setEnabled(r["erg"] is not None and r["status"] != kp.ROT)
        self.zurueck.setEnabled(self._pos > 0)
        self.vor.setEnabled(self._pos < len(self._verlauf) - 1)
        self._knoepfe_stellen()

    def _befunde_zeigen(self, befunde, zusatz=""):
        st = kp.status(befunde)
        self.ampel.setText(f"<b style='color:{FARBE[st]}'>● {TEXT[st]}</b>" + (f" · {zusatz}" if zusatz else ""))
        self.befunde.clear()
        for b in befunde:
            it = QListWidgetItem(("● " if b["stufe"] == kp.ROT else "▲ ") + b["text"])
            it.setForeground(stil.farbe_fest(FARBE[b["stufe"]]))
            it.setData(Qt.UserRole, (b.get("element"), b.get("knoten")))
            self.befunde.addItem(it)
        self.befunde.setVisible(bool(befunde))

    def _vorschau(self):
        from . import rohr3d
        from .netz_daten import baugruppe
        r = self.rechnung
        teile = r["elemente"] if r["erg"] is not None else ko.geruest(self.k, self.profile)
        netze, farben, hervor, gruppen = [], [], [], {}
        for e in self.k.get("elemente") or ():
            d = teile.get(e["id"])
            if not d:
                continue
            prof = self.profile[e.get("profil_id") or self.k.get("profil_id")]
            n = rohr3d.netz(d["eingaben"], prof, d["laenge"]) or {}
            if not n:
                continue
            if ("e", e["id"]) in self.auswahl:
                hervor.append(len(netze))
            netze.append(dict(n, lage=d["lage"]))
            farben.append(gruppen.setdefault(e.get("gruppe") or e.get("name") or "", len(gruppen)))
        netz = baugruppe(netze, hervor, farben)[0] if netze else None
        titel = self.name.text().strip() or "Gestell"
        hinweis = "" if r["erg"] is not None else "Gerüst aus geraden Rohren (nicht berechnet, Konstruktion rot)"
        a = self.ansicht.ansicht
        if netz is None and self.pkt:
            netz = self._knoten_netz()
        a.setzen(netz, titel, kamera_behalten=a.modell is not None)
        self.ansicht.info.setText(hinweis)
        if r["erg"] is not None:
            from .rechnen import zahl
            self.rohre.setText("<b>Rohre je Satz:</b> " + " · ".join(
                f"{len(t['lagen'])} × {t['name']} {zahl(t['laenge'], 1)} mm" for t in r["erg"]["teile"]))
        else:
            self.rohre.setText("")
        self._stueckliste_zeigen()

    def _stueckliste_zeigen(self):
        """Reiter Stückliste: Stückliste je Satz und Zuschnitt für die Anzahl Sätze (konstruktion_ausgabe)."""
        from . import konstruktion_ausgabe
        r = self.rechnung
        if not r or r["erg"] is None:
            self.stueckliste.setPlainText("Konstruktion rot: noch keine Stückliste.")
            return
        self.stueckliste.setPlainText("\n".join(konstruktion_ausgabe.text(
            self.k, r["erg"], r["elemente"], self.saetze.value())))

    def _knoten_netz(self):
        """Ohne Rohre: kleine Würfel an den Knoten, damit die Ansicht einen Maßstab hat (Knoten anklickbar)."""
        p, t = [], []
        for q in self.pkt.values():
            b = len(p) // 3
            for dx in (-1, 1):
                for dy in (-1, 1):
                    for dz in (-1, 1):
                        p += [q[0] + dx, q[1] + dy, q[2] + dz]
            for f in ((0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6),
                      (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)):
                t += [b + i for i in f]
        return dict(p=p, t={"A": t}, ti={"A": ["teil"] * (len(t) // 3)}, l={}, ln={}, li={})

    def _tabellen_fuellen(self):
        self._still += 1
        try:
            els = self.k.get("elemente") or []
            lg = (self.rechnung or {}).get("elemente") or {}
            self.t_el.setRowCount(len(els))
            for i, e in enumerate(els):
                werte = (e["id"], e.get("von"), e.get("bis"), e.get("name") or "", e.get("gruppe") or "", None,
                         _wert_text(e.get("drehung") or 0), _wert_text(e.get("ueberstand_von") or 0),
                         _wert_text(e.get("ueberstand_bis") or 0),
                         _wert_text(lg[e["id"]]["laenge"]) if e["id"] in lg else "")
                for j, w in enumerate(werte):
                    if j == 5:
                        c = QComboBox()
                        c.addItem("(Vorgabe)")
                        c.addItems(sorted(self.profile, key=str.lower))
                        if e.get("profil_id") in self.profile:
                            c.setCurrentText(e["profil_id"])
                        c.currentTextChanged.connect(lambda t, eid=e["id"]: self.element_setzen(
                            eid, profil_id=None if t == "(Vorgabe)" else t))
                        self.t_el.setCellWidget(i, j, c)
                        continue
                    it = QTableWidgetItem(str(w))
                    if j in (0, 9):
                        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    self.t_el.setItem(i, j, it)
            kn = self.k.get("knoten") or []
            self.t_kn.setRowCount(len(kn))
            for i, q in enumerate(kn):
                for j, w in enumerate((q["id"], q.get("x"), q.get("y"), q.get("z"))):
                    it = QTableWidgetItem(_wert_text(w))
                    if j == 0:
                        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    self.t_kn.setItem(i, j, it)
            par = list((self.k.get("parameter") or {}).items())
            self.t_par.setRowCount(len(par))
            for i, (n, w) in enumerate(par):
                self.t_par.setItem(i, 0, QTableWidgetItem(n))
                self.t_par.setItem(i, 1, QTableWidgetItem(_wert_text(w)))
            vb = self.k.get("verbindungen") or []
            self.t_vb.setRowCount(len(vb))
            for i, v in enumerate(vb):
                self.t_vb.setItem(i, 0, QTableWidgetItem(v.get("knoten")))
                c = QComboBox()
                c.addItems(("gehrung", "stumpf", "(keine)"))
                c.setCurrentText(v.get("art"))
                c.currentTextChanged.connect(lambda t, kid=v.get("knoten"): self.verbindung_setzen(kid, t))
                self.t_vb.setCellWidget(i, 1, c)
                rohre = (", ".join(v.get("elemente") or []) if v.get("art") == "gehrung" else
                         f"{v.get('durchlauf')} durch; " + ", ".join(v.get("anschluss") or []))
                self.t_vb.setItem(i, 2, QTableWidgetItem(rohre))
                for j in (0, 2):
                    self.t_vb.item(i, j).setFlags(self.t_vb.item(i, j).flags() & ~Qt.ItemIsEditable)
            self._tabellen_auswahl()
        finally:
            self._still -= 1

    def _tabellen_auswahl(self):
        self._still += 1
        try:
            for t, art, liste in ((self.t_el, "e", self.k.get("elemente") or []),
                                  (self.t_kn, "k", self.k.get("knoten") or [])):
                t.clearSelection()
                t.setSelectionMode(QAbstractItemView.MultiSelection)
                for i, x in enumerate(liste):
                    if (art, x["id"]) in self.auswahl:
                        t.selectRow(i)
                t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        finally:
            self._still -= 1

    def _knoepfe_stellen(self):
        ks = [x for a, x in self.auswahl if a == "k"]
        es = [x for a, x in self.auswahl if a == "e"]
        self.e_neu.setEnabled(len(ks) in (1, 2) and not es)
        self.teilen.setEnabled(len(es) == 1)
        self.bohrung_k.setEnabled(len(es) == 1)
        self.loeschen_k.setEnabled(bool(self.auswahl))
        self.status.setText(f"{len(self.k.get('knoten') or [])} Knoten · {len(self.k.get('elemente') or [])} Rohre"
                            + (f" · gewählt: {', '.join(sorted(x for _, x in self.auswahl))}" if self.auswahl else ""))

    def meldung(self, text):
        self.status.setText(text)

    # ------------------------------------------------------------------ Auswahl
    def waehlen(self, ziele, dazu=False):
        neu = set(self.auswahl) if dazu else set()
        for z in ziele:
            if dazu and z in neu:
                neu.discard(z)
            else:
                neu.add(z)
        if neu != self.auswahl:
            self.auswahl = neu
            self._tabellen_auswahl()
            self._vorschau()
            self._knoepfe_stellen()
        self.ansicht.ansicht.update()

    def _auswahl_bereinigen(self):
        ids = {("k", q["id"]) for q in self.k.get("knoten") or ()} | {("e", e["id"]) for e in
                                                                       self.k.get("elemente") or ()}
        self.auswahl &= ids

    def _tabelle_gewaehlt(self):
        if self._still:
            return
        neu = set()
        for t, art, liste in ((self.t_el, "e", self.k.get("elemente") or []),
                              (self.t_kn, "k", self.k.get("knoten") or [])):
            for r in {i.row() for i in t.selectedIndexes()}:
                if r < len(liste):
                    neu.add((art, liste[r]["id"]))
        andere = {x for x in self.auswahl if x[0] not in ("e", "k")}
        if neu | andere != self.auswahl:
            self.auswahl = neu | andere
            self._vorschau()
            self._knoepfe_stellen()

    def in_tabelle(self, ziel):
        art, kid = ziel
        t, liste, nr = ((self.t_el, self.k.get("elemente") or [], 0) if art == "e" else
                        (self.t_kn, self.k.get("knoten") or [], 1))
        self.reiter.setCurrentIndex(nr)
        for i, x in enumerate(liste):
            if x["id"] == kid:
                t.setCurrentCell(i, 1)
                t.editItem(t.item(i, 1))
                break

    def _befund_gewaehlt(self, it):
        el, kn = it.data(Qt.UserRole) or (None, None)
        if el:
            self.waehlen([("e", el)])
        elif kn:
            self.waehlen([("k", kn)])

    # ------------------------------------------------------------------ Änderungen
    def _profil_vorgabe(self, t):
        if t and t != self.k.get("profil_id"):
            k = copy.deepcopy(self.k)
            k["profil_id"] = t
            self._schritt(k)

    def _werkstoff_vorgabe(self, t):
        k = copy.deepcopy(self.k)
        k["werkstoff_id"] = t or None
        self._schritt(k)

    def _stecken(self, an):
        if self._still:
            return
        if bool(an) != bool(self.k.get("stecken")):
            k = copy.deepcopy(self.k)
            k["stecken"] = bool(an)
            self._schritt(k)

    def _raster(self, w):
        self.raster = float(w)
        self.ansicht.ansicht.update()

    def _namen(self, an):
        self.namen_zeigen = bool(an)
        self.ansicht.ansicht.update()

    def knoten_gezogen(self, kid, achse, wert):
        q = next((x for x in self.k.get("knoten") or () if x["id"] == kid), None)
        alt = (q or {}).get(achse, 0)
        self.knoten_setzen(kid, {achse: wert})
        if isinstance(alt, str):
            self.meldung(f"Knoten {kid}: {achse.upper()} war „{alt}“, jetzt {wert:g} mm (Rückgängig holt die Rechnung "
                         "zurück).")

    def knoten_setzen(self, kid, werte):
        k = copy.deepcopy(self.k)
        for q in k["knoten"]:
            if q["id"] == kid:
                q.update(werte)
        self._schritt(k)

    def element_setzen(self, eid, **werte):
        if self._still:
            return
        k = copy.deepcopy(self.k)
        for e in k["elemente"]:
            if e["id"] == eid:
                for n, w in werte.items():
                    if w in (None, "", 0, 0.0) and n != "drehung":
                        e.pop(n, None)
                    else:
                        e[n] = w
        self._schritt(k)

    def verbindung_setzen(self, kid, art):
        if self._still:
            return
        k = copy.deepcopy(self.k)
        k["verbindungen"] = kvb.art_setzen(k, kid, None if art == "(keine)" else art)
        self._schritt(k)

    def _el_geaendert(self, r, c):
        if self._still:
            return
        e = (self.k.get("elemente") or [])[r]
        t = self.t_el.item(r, c).text().strip()
        feld = {1: "von", 2: "bis", 3: "name", 4: "gruppe", 6: "drehung", 7: "ueberstand_von", 8: "ueberstand_bis"}.get(c)
        if feld is None:
            return
        if c >= 6:
            w = _wert_lesen(t)
            if isinstance(w, str):
                self.neu_rechnen()
                self.meldung(f"{E_SPALTEN[c]}: bitte eine Zahl eingeben.")
                return
        else:
            w = t
        self.element_setzen(e["id"], **{feld: w})

    def _kn_geaendert(self, r, c):
        if self._still or c == 0:
            return
        q = (self.k.get("knoten") or [])[r]
        self.knoten_setzen(q["id"], {"xyz"[c - 1]: _wert_lesen(self.t_kn.item(r, c).text())})

    def _par_geaendert(self, r, c):
        if self._still:
            return
        alt = list((self.k.get("parameter") or {}).items())
        name = self.t_par.item(r, 0).text().strip() if self.t_par.item(r, 0) else ""
        wert = _wert_lesen(self.t_par.item(r, 1).text() if self.t_par.item(r, 1) else "")
        neu = {}
        for i, (n, w) in enumerate(alt):
            if i == r:
                if name:
                    neu[name] = wert
            else:
                neu[n] = w
        k = copy.deepcopy(self.k)
        k["parameter"] = neu
        self._schritt(k)

    def parameter_neu(self):
        k = copy.deepcopy(self.k)
        k.setdefault("parameter", {})[neue_id("P", k.get("parameter") or {})] = 0.0
        self.reiter.setCurrentIndex(2)
        self._schritt(k)

    def vorlage_laden(self, nr):
        pid = self.profil.currentText() or self.k.get("profil_id")
        prof = self.profile.get(pid) or {}
        d = float(prof.get("a") or 40.0)
        if nr == 0:
            k = kv.demo_rechteck(pid)
            k["parameter"]["D"] = d
        elif nr == 1:
            k = kv.demo_trapez(pid)
        elif nr == 2:
            k = kv.demo_untergestell(pid, d=d)
        else:
            k = (kv.demo_a_gestell, kv.demo_portal, kv.demo_untergestell_schraeg, kv.demo_raeumlich, kv.demo_frei,
                 kv.demo_px5, kv.demo_kasten, kv.demo_triangel)[nr - 3](pid, d=d)
        k["werkstoff_id"] = self.k.get("werkstoff_id")
        self.auswahl = set()
        self._schritt(k)

    def knoten_neu(self):
        k = copy.deepcopy(self.k)
        ks = [x for a, x in self.auswahl if a == "k"]
        basis = self.pkt.get(ks[0]) if ks else None
        kid = neue_id("K", [q["id"] for q in k["knoten"]])
        x, y, z = (basis[0] + 500.0, basis[1], basis[2]) if basis else (0.0, 0.0, 0.0)
        k["knoten"].append(dict(id=kid, x=round(x, 3), y=round(y, 3), z=round(z, 3)))
        self.auswahl = {("k", kid)}
        self._schritt(k)
        return kid

    def element_neu(self):
        ks = sorted(x for a, x in self.auswahl if a == "k")
        if len(ks) == 1:
            von = ks[0]
            bis = self.knoten_neu()
        elif len(ks) == 2:
            von, bis = ks
        else:
            self.meldung("Für ein Rohr zwei Knoten wählen (Strg+Klick) oder einen Knoten als Anfang.")
            return None
        k = copy.deepcopy(self.k)
        eid = neue_id("E", [e["id"] for e in k["elemente"]])
        k["elemente"].append(dict(id=eid, von=von, bis=bis, name="Rohr"))
        self.auswahl = {("e", eid)}
        self._schritt(k)
        return eid

    def element_teilen(self, n=2):
        """Gewähltes Rohr in n gleiche Stücke teilen (neue Knoten auf der Achse). Überstand und Bohrungen ab Ende A
        bleiben am ersten Stück, die ab Ende B am letzten; Verbindungen am alten Ende B und T-Stöße wandern mit.
        Ergebnis: erster neuer Knoten oder None."""
        es = [x for a, x in self.auswahl if a == "e"]
        n = int(n)
        if len(es) != 1 or n < 2:
            return None
        k = copy.deepcopy(self.k)
        e = next(x for x in k["elemente"] if x["id"] == es[0])
        a, b = self.pkt.get(e["von"]), self.pkt.get(e["bis"])
        if a is None or b is None:
            return None
        bis = e["bis"]
        bohr = e.pop("bohrungen", None) or []
        stuecke, kids = [e], []
        for j in range(1, n):
            kid = neue_id("K", [q["id"] for q in k["knoten"]])
            kids.append(kid)
            k["knoten"].append(dict(id=kid, **{c: round(a[i] + (b[i] - a[i]) * j / n, 3) for i, c in enumerate("xyz")}))
            neu = dict(copy.deepcopy(e), id=neue_id("E", [x["id"] for x in k["elemente"]]), von=kid, bis=bis)
            for feld in ("ueberstand_von", "konturen"):
                neu.pop(feld, None)
            stuecke[-1]["bis"] = kid
            stuecke[-1].pop("ueberstand_bis", None)
            k["elemente"].insert(k["elemente"].index(stuecke[-1]) + 1, neu)
            stuecke.append(neu)
        for x in bohr:
            ziel = stuecke[0] if x.get("ab", "von") == "von" else stuecke[-1]
            ziel.setdefault("bohrungen", []).append(x)
        letzte = stuecke[-1]
        for v in k["verbindungen"]:
            if v.get("knoten") == bis:          # Verbindung am alten Ende B gehört jetzt zum letzten Stück
                for feld in ("elemente", "anschluss"):
                    if feld in v:
                        v[feld] = [letzte["id"] if x == e["id"] else x for x in v[feld]]
                if v.get("durchlauf") == e["id"]:
                    v["durchlauf"] = letzte["id"]
            elif v.get("durchlauf") == e["id"] and v.get("knoten") in self.pkt:
                t = kp._auf_strecke(self.pkt[v["knoten"]], a, b)[1]           # T-Stoß: Stück, auf dem er liegt
                v["durchlauf"] = stuecke[min(n - 1, int(t * n))]["id"]
        self.auswahl = {("k", kids[0])}
        self._schritt(k)
        return kids[0]

    def element_teilen_n(self, n=None):
        """Menü „Rohr in gleiche Stücke teilen …“: Anzahl abfragen (n für Tests)."""
        if n is None:
            from PySide6.QtWidgets import QInputDialog
            n, ok = QInputDialog.getInt(self, "Rohr teilen", "In wie viele gleiche Stücke?", 3, 2, 50)
            if not ok:
                return None
        return self.element_teilen(n)

    def knoten_verteilen(self, n=None):
        """n − 1 Knoten gleichmäßig auf die Achse des gewählten Rohrs setzen, ohne es zu teilen (Anschlusspunkte für
        Streben in gleichen Abständen; ein dort endendes Rohr wird T-Stoß). Ergebnis: neue Knoten oder None."""
        es = [x for a, x in self.auswahl if a == "e"]
        if len(es) != 1:
            return None
        if n is None:
            from PySide6.QtWidgets import QInputDialog
            n, ok = QInputDialog.getInt(self, "Knoten verteilen", "In wie viele gleiche Abstände?", 4, 2, 50)
            if not ok:
                return None
        e = next(x for x in self.k["elemente"] if x["id"] == es[0])
        a, b = self.pkt.get(e["von"]), self.pkt.get(e["bis"])
        if a is None or b is None or int(n) < 2:
            return None
        k = copy.deepcopy(self.k)
        neu = []
        for j in range(1, int(n)):
            kid = neue_id("K", [q["id"] for q in k["knoten"]])
            k["knoten"].append(dict(id=kid, **{c: round(a[i] + (b[i] - a[i]) * j / int(n), 3)
                                               for i, c in enumerate("xyz")}))
            neu.append(kid)
        self.auswahl = {("k", x) for x in neu}
        self._schritt(k)
        return neu

    def spiegeln(self):
        """Ganze Konstruktion spiegeln (konstruktion.spiegeln, ein Rückgängig-Schritt)."""
        k, hinweise = ko.spiegeln(self.k)
        self._schritt(k)
        self.meldung("Gespiegelt." + "".join(f" {h}" for h in hinweise))

    def bohrung_setzen(self, eid, bohrungen):
        """Bohrungen des Elements eid ersetzen (Liste wie im Datenmodell; leer = keine)."""
        k = copy.deepcopy(self.k)
        e = next((x for x in k["elemente"] if x["id"] == eid), None)
        if e is None:
            return
        if bohrungen:
            e["bohrungen"] = [dict(b) for b in bohrungen]
        else:
            e.pop("bohrungen", None)
        self._schritt(k)

    def bohrung_dialog(self, dialog=None):
        """Fenster Bohrung für das gewählte Rohr: Ø, Abstand ab Ende (von/bis), Anzahl, Teilung, Richtung im Raum,
        durch beide Wände. dialog(d) bedient es (Tests). Eine vorhandene erste Bohrung ist vorbelegt."""
        es = [x for a, x in self.auswahl if a == "e"]
        if len(es) != 1:
            self.meldung("Bohrung: bitte genau ein Rohr wählen.")
            return None
        e = next(x for x in self.k["elemente"] if x["id"] == es[0])
        alt = (e.get("bohrungen") or [{}])[0]
        d = QDialog(self)
        d.setWindowTitle(f"Bohrung in {e.get('name') or e['id']}")
        f = QFormLayout(d)

        def zahl(w, lo, hi, suffix=" mm"):
            x = QDoubleSpinBox()
            x.setRange(lo, hi)
            x.setDecimals(1)
            x.setSuffix(suffix)
            x.setValue(w)
            return x
        d.d = zahl(float(alt.get("d") or 9.0), 0.5, 500.0)
        d.x = zahl(float(alt.get("x") or 20.0), 0.0, 50000.0)
        d.ab = QComboBox()
        d.ab.addItems([f"ab Anfang ({e['von']})", f"ab Ende ({e['bis']})"])
        d.ab.setCurrentIndex(1 if alt.get("ab") == "bis" else 0)
        d.anzahl = RechenSpinGanz()
        d.anzahl.setRange(0, 999)
        d.anzahl.setValue(int(alt.get("anzahl") or 1) if alt else 1)
        d.teilung = zahl(float(alt.get("abstand") or 0.0), 0.0, 50000.0)
        d.richtung = QComboBox()
        d.richtung.addItems(list(RICHTUNGEN))
        alt_r = tuple(float(c) for c in alt.get("richtung") or (0.0, 0.0, 1.0))
        d.richtung.setCurrentText(next((n for n, v in RICHTUNGEN.items() if v == alt_r), "+Z"))
        d.durch = QCheckBox("durch beide Wände")
        d.durch.setChecked(bool(alt.get("durch")))
        f.addRow("Ø", d.d)
        f.addRow("Lage", d.x)
        f.addRow("gemessen", d.ab)
        f.addRow("Anzahl (0 = keine)", d.anzahl)
        f.addRow("Teilung", d.teilung)
        f.addRow("Bohrachse zeigt nach", d.richtung)
        f.addRow("", d.durch)
        kn = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        kn.accepted.connect(d.accept)
        kn.rejected.connect(d.reject)
        f.addRow(kn)
        if (dialog(d) if dialog else d.exec()) != QDialog.Accepted:
            return None
        b = dict(d=d.d.value(), x=d.x.value(), ab="bis" if d.ab.currentIndex() else "von", anzahl=d.anzahl.value(),
                 abstand=d.teilung.value(), richtung=list(RICHTUNGEN[d.richtung.currentText()]),
                 durch=d.durch.isChecked())
        self.bohrung_setzen(e["id"], [b] if b["anzahl"] else [])
        return b

    def pdf_speichern(self, pfad=None):
        """Stückliste als PDF (konstruktion_ausgabe.pdf) mit Bild der 3D-Ansicht; pfad für Tests, sonst Dateiauswahl.
        Ergebnis: Pfad oder None."""
        from pathlib import Path

        from . import konstruktion_ausgabe
        r = self.rechnung
        if not r or r["erg"] is None:
            self.meldung("Stückliste als PDF: Konstruktion ist rot.")
            return None
        if pfad is None:
            from PySide6.QtWidgets import QFileDialog
            pfad, _ = QFileDialog.getSaveFileName(self, "Stückliste als PDF", f"{self.satz_name()} Stückliste.pdf",
                                                  "PDF (*.pdf)")
            if not pfad:
                return None
        import tempfile
        bild = Path(tempfile.mkdtemp()) / "ansicht.png"
        self.ansicht.ansicht.grab().save(str(bild))
        konstruktion_ausgabe.pdf(pfad, self.k, r["erg"], r["elemente"], self.saetze.value(), name=self.satz_name(),
                                 bild=str(bild) if bild.exists() else None, befunde=r["befunde"])
        self.meldung(f"Stückliste gespeichert: {pfad}")
        return pfad

    def loeschen(self):
        if not self.auswahl:
            return
        k = copy.deepcopy(self.k)
        weg_k = {x for a, x in self.auswahl if a == "k"}
        weg_e = {x for a, x in self.auswahl if a == "e"}
        weg_e |= {e["id"] for e in k["elemente"] if e["von"] in weg_k or e["bis"] in weg_k}
        k["elemente"] = [e for e in k["elemente"] if e["id"] not in weg_e]
        k["knoten"] = [q for q in k["knoten"] if q["id"] not in weg_k]
        vb = []
        for v in k["verbindungen"]:
            namen = set(v.get("elemente") or []) | set(v.get("anschluss") or []) | {v.get("durchlauf")}
            if v.get("knoten") not in weg_k and not (namen & weg_e):
                vb.append(v)
        k["verbindungen"] = vb
        self.auswahl = set()
        self._schritt(k)

    def verbindungen_vorschlagen(self):
        k = copy.deepcopy(self.k)
        k["verbindungen"] = kvb.vorschlagen(k)
        self._schritt(k)

    def fugen_pruefen(self):
        r = self.rechnung
        if r["erg"] is None:
            self.meldung("Erst die roten Befunde beheben, dann die Fugen prüfen.")
            return []
        f = ko.fugen(self.k, self.profile, r, hinweise=True)
        rot = [b for b in f if b["stufe"] == kp.ROT]
        self._befunde_zeigen(r["befunde"] + f, "Fugen an den 3D-Rohren geprüft" + ("" if rot else ": alle dicht"))
        if rot:
            self.knoepfe.button(QDialogButtonBox.Ok).setEnabled(False)
        return f

    def menue_eintraege(self):
        ks = [x for a, x in self.auswahl if a == "k"]
        es = [x for a, x in self.auswahl if a == "e"]
        return [("Rohr zwischen den Knoten" if len(ks) == 2 else "Rohr ab Knoten", self.element_neu,
                 len(ks) in (1, 2) and not es),
                ("Rohr in der Mitte teilen", self.element_teilen, len(es) == 1),
                ("Rohr in gleiche Stücke teilen …", self.element_teilen_n, len(es) == 1),
                ("Knoten gleichmäßig auf dem Rohr verteilen …", self.knoten_verteilen, len(es) == 1),
                ("Bohrung …", self.bohrung_dialog, len(es) == 1),
                ("Spiegeln", self.spiegeln, bool(self.k.get("elemente"))),
                ("Knoten +", self.knoten_neu, True),
                ("Löschen", self.loeschen, bool(self.auswahl)),
                ("Verbindungen vorschlagen", self.verbindungen_vorschlagen, True)]

    # ------------------------------------------------------------------ OK
    def satz_name(self):
        return self.name.text().strip() or "Gestell"

    def _ok(self):
        r = ko.berechnen(self.k, self.profile)
        if r["erg"] is None or r["status"] == kp.ROT:
            return
        if ko.fugen(self.k, self.profile, r):
            self.fugen_pruefen()
            return
        self.ergebnis = dict(konstruktion=copy.deepcopy(self.k), erg=r["erg"], profil_id=self.k.get("profil_id"),
                             werkstoff_id=self.k.get("werkstoff_id"), saetze=self.saetze.value(),
                             name=self.satz_name(), befunde=r["befunde"], elemente=r["elemente"],
                             gespiegelt=self.gespiegelt.isChecked())
        self.accept()
