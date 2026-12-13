"""Fenster „Normteilkatalog …“ (A-2026-007 P2a, Konzept 4.3): Familien und Varianten suchen, anlegen und ändern
(mit Parametern und Toleranzen), Status, Aliasse, Verlauf, Übernahme aus Zukaufartikeln, Dubletten, Import/Export
JSON und CSV mit Vorschau. Alle Regeln (Kennungen, Version, Verlauf, Maße nur mit Quelle) stehen in
normteil_katalog.py; das Fenster zeigt deren Meldungen in der Statuszeile. Geöffnet aus Zukaufartikel → Artikel."""
import json
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QFrame, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import normteil_katalog as nk
from . import bausteine
from . import stil
from .tabelle_dialog import TabellenDialog

FAMILIE_SPALTEN = ("ID", "Norm / Bezeichnung", "Kategorie", "Status", "Varianten")
PARAMETER_SPALTEN = ("Name", "Einheit", "Toleranz +", "Toleranz −", "Pflicht (ja/nein)")
VARIANTE_FEST = ("ID", "Größe", "Werkstoff", "Festigkeit", "Oberfläche", "Zukaufartikel", "Status", "Quelle")
VORSCHAU_SPALTEN = ("Art", "Kennung", "Aktion", "Unterschiede / Fehler")


def _zahl_text(w):
    return "" if w is None else f"{w:g}".replace(".", ",")


def _tabelle(spalten, bearbeitbar=False):
    t = QTableWidget(0, len(spalten))
    t.setHorizontalHeaderLabels(list(spalten))
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    if not bearbeitbar:
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    return t


def _combo(werte, editierbar=False):
    c = QComboBox()
    c.addItems([""] + list(werte))
    c.setEditable(editierbar)
    return c


class NormteilKatalogDialog(QDialog):
    def __init__(self, parent, db):
        super().__init__(parent)
        self.db = db
        self.familie_k = self.variante_k = None
        self.setWindowTitle("Normteilkatalog")
        self.resize(1280, 900)
        lay = QVBoxLayout(self)
        hinweis = QLabel("Technische Referenz für Normteile: Familien (Norm, Parameter mit Toleranzen) und Varianten "
                         "(Größe mit Maßen). Maße nur mit Quelle (Norm mit Ausgabe, Referenz-STEP, Hersteller); das "
                         "Programm enthält keine Normmaße und lädt nichts aus dem Internet. Preise und Lieferanten "
                         "bleiben bei den Zukaufartikeln.")
        hinweis.setWordWrap(True)
        lay.addWidget(hinweis)
        filter_ = QHBoxLayout()
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen: Norm, Größe, Kennung, Alias …")
        self.kategorie = _combo(nk.KATEGORIEN)
        self.status_filter = _combo(nk.STATUS)
        self.ohne_masse = QCheckBox("nur „Maße fehlen“")
        for w in (self.suche, QLabel("Kategorie:"), self.kategorie, QLabel("Status:"), self.status_filter,
                  self.ohne_masse):
            filter_.addWidget(w)
        self.suche.textChanged.connect(lambda _: self.neu_laden())
        self.kategorie.currentIndexChanged.connect(lambda _: self.neu_laden())
        self.status_filter.currentIndexChanged.connect(lambda _: self.neu_laden())
        self.ohne_masse.toggled.connect(lambda _: self.neu_laden())
        lay.addLayout(filter_)

        teiler = QSplitter(Qt.Horizontal)
        self.familien_t = _tabelle(FAMILIE_SPALTEN)
        self.familien_t.itemSelectionChanged.connect(self._familie_gewaehlt)
        teiler.addWidget(self.familien_t)
        rechts = QWidget()
        rl = QVBoxLayout(rechts)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self._familie_bereich())
        rl.addWidget(self._varianten_bereich(), 1)
        # Familie und Varianten untereinander brauchen 716 px Höhe: im Rollbereich passt das Fenster auch auf einen
        # 1366 × 768-Bildschirm (vorher 828 px Mindesthöhe, UI-Funktionsprüfung 13.12.2026, Befund F-01)
        rollen = QScrollArea()
        rollen.setWidgetResizable(True)
        rollen.setFrameShape(QFrame.NoFrame)
        rollen.setWidget(rechts)
        teiler.addWidget(rollen)
        teiler.setSizes([380, 870])
        lay.addWidget(teiler, 1)

        self.meldung_l = QLabel()
        self.meldung_l.setWordWrap(True)
        lay.addWidget(self.meldung_l)
        leiste = QDialogButtonBox(QDialogButtonBox.Close)
        self.knoepfe = {}
        for text, fn, tipp in (
                ("Aus Zukaufartikeln …", self.aus_zukauf, "Familien und Varianten (ohne Maße) aus den Zukaufartikeln "
                 "vom Typ Normteil anlegen; zuerst eine Liste zum Prüfen"),
                ("Dubletten …", self.dubletten_zeigen, "Familien mit gleicher oder gleichwertiger Norm und Varianten "
                 "gleicher Größe"),
                ("Import …", self.importieren, "JSON (ganzer Katalog) oder CSV (Varianten) einlesen: erst Vorschau "
                 "mit Prüfung, übernommen wird nach Bestätigung"),
                ("Export JSON …", lambda: self.exportieren("json"), "Ganzer Katalog mit Aliassen"),
                ("Export CSV …", lambda: self.exportieren("csv"), "Varianten mit einer Spalte je Parameter")):
            k = QPushButton(text)
            k.setToolTip(tipp)
            k.clicked.connect(lambda _=False, f=fn: f())
            leiste.addButton(k, QDialogButtonBox.ActionRole)
            self.knoepfe[text] = k
        leiste.rejected.connect(self.reject)
        lay.addWidget(leiste)
        self.nur_lesen = bool(getattr(db, "nur_lesen", False))
        if self.nur_lesen:
            self.meldung("Lesemodus: der Katalog lässt sich nur ansehen.", fehler=True)
        self.neu_laden()

    # ------------------------------------------------------------------ Aufbau
    def _familie_bereich(self):
        g = QGroupBox("Familie")
        lay = QHBoxLayout(g)
        form = QFormLayout()
        self.f = dict(kategorie=_combo(nk.KATEGORIEN, True), normfamilie=_combo(nk.NORMFAMILIEN),
                      normnummer=QLineEdit(), normteil_nr=QLineEdit(), ausgabe=QLineEdit(), bezeichnung=QLineEdit(),
                      geometrieklasse=QLineEdit(), status=_combo(nk.STATUS), ersetzt_durch=QLineEdit(),
                      quelle=QLineEdit(), quelle_nachweis=QLineEdit())
        for name, titel in (("kategorie", "Kategorie"), ("normfamilie", "Normfamilie"), ("normnummer", "Normnummer"),
                            ("normteil_nr", "Teil/Blatt"), ("ausgabe", "Ausgabe"), ("bezeichnung", "Bezeichnung"),
                            ("geometrieklasse", "Geometrieklasse"), ("status", "Status"),
                            ("ersetzt_durch", "Ersetzt durch (NF-…)"), ("quelle", "Quelle"),
                            ("quelle_nachweis", "Nachweis")):
            form.addRow(titel + ":", self.f[name])
        lay.addLayout(form, 1)
        rechts = QVBoxLayout()
        rechts.addWidget(QLabel("Parameter (Maße je Variante, Toleranz in der Einheit):"))
        self.parameter_t = _tabelle(PARAMETER_SPALTEN, bearbeitbar=True)
        rechts.addWidget(self.parameter_t, 1)
        z = QHBoxLayout()
        for text, fn in (("+ Parameter", self.parameter_neu), ("− Parameter", self.parameter_weg),
                         ("Neue Familie", self.familie_neu), ("Familie speichern", self.familie_speichern),
                         ("Verlauf …", lambda: self.verlauf_zeigen(self.familie_k))):
            k = QPushButton(text)
            k.clicked.connect(lambda _=False, f=fn: f())
            z.addWidget(k)
        rechts.addLayout(z)
        lay.addLayout(rechts, 1)
        return g

    def _varianten_bereich(self):
        g = QGroupBox("Varianten der Familie")
        lay = QVBoxLayout(g)
        self.varianten_t = _tabelle(VARIANTE_FEST)
        self.varianten_t.itemSelectionChanged.connect(self._variante_gewaehlt)
        lay.addWidget(self.varianten_t, 1)
        unten = QHBoxLayout()
        form = QFormLayout()
        self.v = dict(groesse=QLineEdit(), werkstoff=QLineEdit(), festigkeit=QLineEdit(), oberflaeche=QLineEdit(),
                      artikel=QLineEdit(), status=_combo(nk.STATUS), quelle=QLineEdit())
        for name, titel in (("groesse", "Größe"), ("werkstoff", "Werkstoff"), ("festigkeit", "Festigkeit"),
                            ("oberflaeche", "Oberfläche"), ("artikel", "Zukaufartikel (Nr.)"), ("status", "Status"),
                            ("quelle", "Quelle der Maße")):
            form.addRow(titel + ":", self.v[name])
        unten.addLayout(form, 1)
        werte = QVBoxLayout()
        werte.addWidget(QLabel("Maße der Variante:"))
        self.werte_t = _tabelle(("Parameter", "Wert", "Einheit"), bearbeitbar=True)
        werte.addWidget(self.werte_t, 1)
        al = QHBoxLayout()
        self.alias_text = QLineEdit()
        self.alias_text.setPlaceholderText("Alias (andere Schreibweise, Kundenbezeichnung …)")
        bausteine.platzhalter_lesbar(self.alias_text)
        self.alias_art = _combo(nk.ALIAS_ARTEN)
        self.alias_art.setCurrentText(nk.ALIAS_ARTEN[0])
        k = QPushButton("Alias hinzufügen")
        k.clicked.connect(lambda: self.alias_hinzufuegen())
        al.addWidget(self.alias_text, 1)
        al.addWidget(self.alias_art)
        al.addWidget(k)
        werte.addLayout(al)
        self.alias_l = QLabel()
        self.alias_l.setWordWrap(True)
        werte.addWidget(self.alias_l)
        z = QHBoxLayout()
        for text, fn in (("Neue Variante", self.variante_neu), ("Variante speichern", self.variante_speichern),
                         ("Verlauf …", lambda: self.verlauf_zeigen(self.variante_k))):
            k = QPushButton(text)
            k.clicked.connect(lambda _=False, f=fn: f())
            z.addWidget(k)
        werte.addLayout(z)
        unten.addLayout(werte, 1)
        lay.addLayout(unten)
        return g

    # ------------------------------------------------------------------ Anzeige
    def meldung(self, text, fehler=False):
        self.meldung_l.setText(text)
        self.meldung_l.setStyleSheet(f"color: {stil.ROT};" if fehler else "")

    def neu_laden(self, familie_k=None):
        """Familienliste nach Filter neu aufbauen; familie_k (Vorgabe: die gewählte) wieder wählen."""
        ziel = familie_k or self.familie_k
        treffer = nk.suchen(self.db, self.suche.text(), self.kategorie.currentText() or None,
                            self.status_filter.currentText() or None, self.ohne_masse.isChecked())
        anzahl = {}
        for t in treffer:
            anzahl[t["familie"].get("kennung")] = anzahl.get(t["familie"].get("kennung"), 0) + 1
        ohne_filter = not (self.suche.text() or self.kategorie.currentText() or self.status_filter.currentText()
                           or self.ohne_masse.isChecked())
        fams = [f for f in nk.familien(self.db) if f["kennung"] in anzahl or ohne_filter
                or self.suche.text().lower() in nk.familie_text(f).lower() and self.suche.text()]
        self.fams = fams
        t = self.familien_t
        t.blockSignals(True)
        t.setRowCount(len(fams))
        for r, f in enumerate(fams):
            n = len(nk.varianten(self.db, f["kennung"]))
            for c, w in enumerate((f["kennung"], nk.familie_text(f), f.get("kategorie") or "", f.get("status") or "",
                                   str(n))):
                t.setItem(r, c, QTableWidgetItem(w))
        t.blockSignals(False)
        r = next((i for i, f in enumerate(fams) if f["kennung"] == ziel), 0 if fams else -1)
        if r >= 0:
            t.selectRow(r)
        self._familie_gewaehlt()

    def _familie_gewaehlt(self):
        r = self.familien_t.currentRow()
        f = self.fams[r] if 0 <= r < len(self.fams) and self.familien_t.selectionModel().hasSelection() else None
        self.familie_k = f["kennung"] if f else None
        self._familie_zeigen(f or {})
        self._varianten_zeigen()

    def _familie_zeigen(self, f):
        for name, w in self.f.items():
            wert = str(f.get(name) or "")
            w.setCurrentText(wert) if isinstance(w, QComboBox) else w.setText(wert)
        defs = nk.parameter_def(f)
        self.parameter_t.setRowCount(len(defs))
        for r, p in enumerate(defs):
            for c, w in enumerate((p["name"], p["einheit"], _zahl_text(p["toleranz_plus"]),
                                   _zahl_text(p["toleranz_minus"]), "ja" if p["pflicht"] else "nein")):
                self.parameter_t.setItem(r, c, QTableWidgetItem(w))

    def _varianten_zeigen(self, variante_k=None):
        f = nk.familie(self.db, self.familie_k) if self.familie_k else None
        self.defs = nk.parameter_def(f)
        self.vs = nk.varianten(self.db, self.familie_k) if f else []
        namen = [p["name"] for p in self.defs]
        t = self.varianten_t
        t.blockSignals(True)
        t.setColumnCount(len(VARIANTE_FEST) + len(namen))
        t.setHorizontalHeaderLabels(list(VARIANTE_FEST[:2]) + namen + list(VARIANTE_FEST[2:]))
        t.setRowCount(len(self.vs))
        for r, v in enumerate(self.vs):
            p = nk.parameter(v)
            werte = [v["kennung"], v.get("groesse") or ""] + [_zahl_text(p.get(n)) for n in namen] + \
                [v.get(k) or "" for k in ("werkstoff", "festigkeit", "oberflaeche", "artikel", "status", "quelle")]
            for c, w in enumerate(werte):
                t.setItem(r, c, QTableWidgetItem(w))
        t.blockSignals(False)
        ziel = variante_k or self.variante_k
        r = next((i for i, v in enumerate(self.vs) if v["kennung"] == ziel), -1)
        if r >= 0:
            t.selectRow(r)
        self._variante_gewaehlt()

    def _variante_gewaehlt(self):
        r = self.varianten_t.currentRow()
        v = self.vs[r] if 0 <= r < len(self.vs) and self.varianten_t.selectionModel().hasSelection() else None
        self.variante_k = v["kennung"] if v else None
        self._variante_zeigen(v or {})

    def _variante_zeigen(self, v):
        for name, w in self.v.items():
            wert = str(v.get(name) or "")
            w.setCurrentText(wert) if isinstance(w, QComboBox) else w.setText(wert)
        p = nk.parameter(v)
        self.werte_t.setRowCount(len(self.defs))
        for r, d in enumerate(self.defs):
            for c, w in enumerate((d["name"], _zahl_text(p.get(d["name"])), d["einheit"])):
                it = QTableWidgetItem(w)
                if c != 1:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.werte_t.setItem(r, c, it)
        al = nk.aliasse(self.db, self.variante_k) if self.variante_k else []
        self.alias_l.setText("Aliasse: " + ", ".join(f"{a['text']} ({a['art']})" for a in al) if al else "")

    # ------------------------------------------------------------------ Familie
    def parameter_neu(self):
        r = self.parameter_t.rowCount()
        self.parameter_t.setRowCount(r + 1)
        for c, w in enumerate(("", "mm", "", "", "ja")):
            self.parameter_t.setItem(r, c, QTableWidgetItem(w))
        return r

    def parameter_weg(self):
        r = self.parameter_t.currentRow()
        if r >= 0:
            self.parameter_t.removeRow(r)

    def familie_neu(self):
        self.familien_t.clearSelection()
        self.familie_k = None
        self._familie_zeigen({})
        self._varianten_zeigen()
        self.meldung("Neue Familie: Felder ausfüllen und „Familie speichern“.")

    def familie_werte(self):
        werte = {n: (w.currentText() if isinstance(w, QComboBox) else w.text()).strip() for n, w in self.f.items()}
        defs = []
        for r in range(self.parameter_t.rowCount()):
            z = [(self.parameter_t.item(r, c).text() if self.parameter_t.item(r, c) else "").strip()
                 for c in range(len(PARAMETER_SPALTEN))]
            if not any(z):
                continue
            defs.append(dict(name=z[0], einheit=z[1], toleranz_plus=z[2].replace(",", ".") or None,
                             toleranz_minus=z[3].replace(",", ".") or None, pflicht=z[4].lower() != "nein"))
        werte["parameter_def"] = defs
        if self.familie_k:
            werte["kennung"] = self.familie_k
        return werte

    def familie_speichern(self, grund=""):
        """Familie aus dem Formular speichern; Ergebnis: Kennung oder None (Meldung)."""
        try:
            k, geaendert = nk.familie_speichern(self.db, self.familie_werte(), grund)
        except nk.KatalogFehler as e:
            self.meldung(f"Familie nicht gespeichert: {e}", fehler=True)
            return None
        self.meldung(f"Familie {k} {'gespeichert' if geaendert else 'unverändert'} (Katalogstand "
                     f"{nk.katalogstand(self.db)}).")
        self.neu_laden(k)
        return k

    # ------------------------------------------------------------------ Variante
    def variante_neu(self):
        if not self.familie_k:
            self.meldung("Bitte zuerst eine Familie wählen oder anlegen.", fehler=True)
            return
        self.varianten_t.clearSelection()
        self.variante_k = None
        self._variante_zeigen({})
        self.meldung("Neue Variante: Größe, Maße mit Quelle, dann „Variante speichern“.")

    def variante_werte(self):
        werte = {n: (w.currentText() if isinstance(w, QComboBox) else w.text()).strip() for n, w in self.v.items()}
        p = {}
        for r in range(self.werte_t.rowCount()):
            name = self.werte_t.item(r, 0).text()
            roh = (self.werte_t.item(r, 1).text() if self.werte_t.item(r, 1) else "").strip()
            if roh:
                p[name] = roh.replace(",", ".")
        werte["parameter"] = p
        werte["familie"] = self.familie_k
        if self.variante_k:
            werte["kennung"] = self.variante_k
        return werte

    def variante_speichern(self, grund=""):
        if not self.familie_k:
            self.meldung("Bitte zuerst eine Familie wählen oder anlegen.", fehler=True)
            return None
        try:
            k, geaendert = nk.variante_speichern(self.db, self.variante_werte(), grund)
        except nk.KatalogFehler as e:
            self.meldung(f"Variante nicht gespeichert: {e}", fehler=True)
            return None
        v = nk.variante(self.db, k)
        self.meldung(f"Variante {k} {'gespeichert' if geaendert else 'unverändert'}, Status {v['status']}.")
        self.variante_k = k
        self.neu_laden(self.familie_k)
        self._varianten_zeigen(k)
        return k

    def alias_hinzufuegen(self):
        ziel = self.variante_k or self.familie_k
        if not ziel:
            self.meldung("Bitte zuerst eine Familie oder Variante wählen.", fehler=True)
            return False
        try:
            neu = nk.alias_setzen(self.db, ziel, self.alias_text.text(), self.alias_art.currentText())
        except nk.KatalogFehler as e:
            self.meldung(f"Alias nicht gespeichert: {e}", fehler=True)
            return False
        self.meldung(f"Alias für {ziel} {'gespeichert' if neu else 'gab es schon'}.")
        self.alias_text.clear()
        self._variante_zeigen(nk.variante(self.db, self.variante_k) or {} if self.variante_k else {})
        return neu

    # ------------------------------------------------------------------ Werkzeuge
    def verlauf_zeigen(self, kennung, dialog=None):
        if not kennung:
            self.meldung("Bitte zuerst eine Familie oder Variante wählen.", fehler=True)
            return None
        zeilen = [(e["zeit"], e["kuerzel"], e["grund"], e["alt"][:120], e["neu"][:120])
                  for e in reversed(nk.verlauf(self.db, kennung))]
        d = TabellenDialog(self, f"Verlauf {kennung}", "Jede Änderung mit altem und neuem Stand (neueste oben).",
                           ("Zeit", "Wer", "Grund", "Alt", "Neu"), zeilen, breite=1000)
        dialog(d) if dialog else d.exec()
        return d

    def aus_zukauf(self, dialog=None):
        """Vorschläge aus den Zukaufartikeln zeigen; „Übernehmen“ legt die noch fehlenden an."""
        vs = nk.aus_zukaufartikeln(self.db)
        if not vs:
            self.meldung("Keine Zukaufartikel vom Typ Normteil mit Norm und Größe gefunden.")
            return None
        zeilen = [(s["artikel"], f"{s['familie']['normfamilie']} {s['familie']['normnummer']}".strip(),
                   s["variante"]["groesse"], s["variante"]["artikel"], s["vorhanden"] or "neu (Maße fehlen)")
                  for s in vs]

        def uebernehmen(_markiert):
            try:
                nf, nv = nk.zukaufartikel_uebernehmen(self.db, vs)
            except nk.KatalogFehler as e:
                self.meldung(f"Übernahme abgebrochen: {e}", fehler=True)
                return
            self.meldung(f"Aus Zukaufartikeln: {nf} Familien und {nv} Varianten angelegt (ohne Maße).")
            self.neu_laden()
            d.accept()
        d = TabellenDialog(self, "Aus Zukaufartikeln übernehmen", "Familie und Größe aus den Zukaufartikeln vom Typ "
                           "Normteil. Maße kommen nicht mit (Status „Maße fehlen“); vorhandene bleiben unverändert.",
                           ("Artikel", "Norm", "Größe", "Artikel-Nr.", "Katalog"), zeilen,
                           knoepfe=[] if self.nur_lesen else [("Übernehmen", uebernehmen)])
        dialog(d) if dialog else d.exec()
        return d

    def dubletten_zeigen(self, dialog=None):
        d_ = nk.dubletten(self.db)
        zeilen = [(x["art"], ", ".join(x["kennungen"]), x["grund"]) for x in d_]
        d = TabellenDialog(self, "Dubletten", "Gleiche bzw. gleichwertige Einträge. Zusammenführen: den einen auf "
                           "„ersetzt“ (Familie) bzw. „veraltet“ (Variante) setzen; der Verlauf hält es fest."
                           if d_ else "Keine Dubletten gefunden.", ("Art", "Kennungen", "Grund"), zeilen)
        dialog(d) if dialog else d.exec()
        return d

    def importieren(self, pfad=None, dialog=None):
        """Datei (JSON oder CSV) lesen, Vorschau zeigen, „Übernehmen“ schreibt die fehlerfreien Zeilen."""
        if pfad is None:
            pfad, _ = QFileDialog.getOpenFileName(self, "Normteilkatalog importieren", "",
                                                  "Normteilkatalog (*.json *.csv)")
            if not pfad:
                return None
        try:
            text = Path(pfad).read_text(encoding="utf-8-sig")
            daten = nk.lesen_csv(text) if str(pfad).lower().endswith(".csv") else json.loads(text)
            vorschau = nk.import_vorschau(self.db, daten)
        except (OSError, ValueError) as e:
            self.meldung(f"Import nicht möglich: {e}", fehler=True)
            return None
        zeilen = [(z["art"], z["kennung"] or "(neu)", z["aktion"],
                   "; ".join(z["fehler"]) or "; ".join(f"{f}: {a or '–'} → {n or '–'}" for f, a, n in z["unterschiede"]))
                  for z in vorschau]
        zahl = {a: sum(1 for z in vorschau if z["aktion"] == a) for a in ("neu", "ändern", "gleich", "Fehler")}

        def uebernehmen(_markiert):
            try:
                n = nk.import_anwenden(self.db, vorschau, f"Import {Path(pfad).name}")
            except nk.KatalogFehler as e:
                self.meldung(f"Import abgebrochen: {e}", fehler=True)
                return
            self.meldung(f"Import: {n['neu']} neu, {n['geaendert']} geändert, {n['fehler']} mit Fehler übersprungen.")
            self.neu_laden()
            d.accept()
        d = TabellenDialog(self, "Import prüfen", f"{zahl['neu']} neu, {zahl['ändern']} geändert, {zahl['gleich']} "
                           f"gleich, {zahl['Fehler']} mit Fehler (werden nicht übernommen).", VORSCHAU_SPALTEN, zeilen,
                           knoepfe=[] if self.nur_lesen else [("Übernehmen", uebernehmen)], breite=1000)
        dialog(d) if dialog else d.exec()
        return d

    def exportieren(self, art, pfad=None):
        if pfad is None:
            filt = "JSON (*.json)" if art == "json" else "CSV (*.csv)"
            pfad, _ = QFileDialog.getSaveFileName(self, "Normteilkatalog exportieren", f"normteilkatalog.{art}", filt)
            if not pfad:
                return None
        try:
            if art == "json":
                nk.export_json(self.db, pfad)
            else:
                Path(pfad).write_text(nk.export_csv(self.db), encoding="utf-8-sig")
        except OSError as e:
            self.meldung(f"Export nicht möglich: {e}", fehler=True)
            return None
        self.meldung(f"Exportiert: {pfad}")
        return pfad
