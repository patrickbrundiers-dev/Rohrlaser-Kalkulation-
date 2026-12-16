"""Oberfläche der Alternativpositionen (C-2026-007 P2/P3, Patrick 05.12.2026): Fenster „Alternativen“ zu einer
Position mit Übersicht, Erstellen, Bearbeiten, Duplizieren, Status, Übernehmen, Umwandeln, Löschen und dem direkten
Vergleich (Hauptposition | A | B …). Alle Werte kommen aus alternativen.py (Austauschlauf mit dem Kalkulationskern);
dieses Modul rechnet nichts selbst.
"""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMenu, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout)

from . import design
from . import alternativen as alt
from . import ausgabe, funktionen, stil
from . import bausteine

OHNE = "(ohne Oberfläche)"
# Farbe des Technik-Zustands (P7): grün = gerechnet, gelb = prüfen, rot = nicht berechenbar
# (themeabhängig über stil.farbe_fest: im Dunkelmodus hell genug, Copilot-Befund #856)
TECHNIK_FARBE = {"neu_aufgebaut": stil.farbe_fest(design.GRUEN), "unveraendert": stil.farbe_fest(design.ORANGE),
                 "nicht_berechenbar": stil.farbe_fest(design.ROT), "neu_noetig": stil.farbe_fest(design.ORANGE)}
GLEICH = "(wie Hauptposition)"


def _txt(w):
    return "" if w is None else str(w)


def _eur(w):
    return (ausgabe.euro_text(w) + " €") if isinstance(w, (int, float)) else "–"


class AusfuehrungTabelle(QTableWidget):
    """Zeilen mit Ausführungen (Titel, Werkstoff, Abmessung, Oberfläche, Stückzahl). Leer bzw. „wie Hauptposition“ =
    Wert der Vorlage. Wird auch vom Was-wäre-wenn-Fenster benutzt."""
    SPALTEN = ("Titel (leer = Vorschlag)", "Werkstoff", "Abmessung", "Oberfläche", "Stückzahl")

    def __init__(self, vorlage, k, parent=None):
        super().__init__(0, len(self.SPALTEN), parent)
        self.vorlage, self.k = vorlage, k
        self.setHorizontalHeaderLabels(self.SPALTEN)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.verticalHeader().setVisible(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)

    def _combo(self, werte, aktuell, frei=False):
        c = QComboBox()
        c.setEditable(frei)
        c.addItem(GLEICH)
        for w in werte:
            c.addItem(w)
        if aktuell not in (None, ""):
            i = c.findText(aktuell)
            if i >= 0:
                c.setCurrentIndex(i)
            elif frei:
                c.setEditText(aktuell)
        return c

    def profile_sortiert(self):
        """Profile gleicher Form und gleichen Außenmaßes (andere Wandstärke) zuerst, dann gleiche Form, dann alle."""
        p0 = self.k.profile.get(self.vorlage.get("profil_id")) or {}

        def rang(pid):
            z = self.k.profile[pid]
            gleich = z.get("form") == p0.get("form")
            return (0 if gleich and z.get("a") == p0.get("a") and z.get("b") == p0.get("b") else 1 if gleich else 2,
                    str(pid))
        return sorted(self.k.profile, key=rang)

    def zeile_neu(self, werte=None):
        werte = werte or {}
        r = self.rowCount()
        self.insertRow(r)
        self.setItem(r, 0, QTableWidgetItem(_txt(werte.get("alt_titel"))))
        self.setCellWidget(r, 1, self._combo(sorted(self.k.werkstoffe), werte.get("werkstoff_id")))
        self.setCellWidget(r, 2, self._combo(self.profile_sortiert(), werte.get("profil_id"), frei=True))
        ob = self._combo([OHNE] + sorted(self.k.oberflaechen), werte.get("oberflaeche"))
        self.setCellWidget(r, 3, ob)
        s = QSpinBox()
        s.setRange(0, 10_000_000)
        s.setSpecialValueText(GLEICH)
        s.setValue(int(werte.get("stueck") or 0))
        self.setCellWidget(r, 4, s)
        return r

    def aenderungen(self, r):
        """(Titel oder None, {Feld: Wert}) der Zeile r gegenüber der Vorlage."""
        out = {}
        for feld, c in (("werkstoff_id", 1), ("profil_id", 2), ("oberflaeche", 3)):
            t = self.cellWidget(r, c).currentText().strip()
            if t and t != GLEICH:
                w = None if t == OHNE else t
                if w != self.vorlage.get(feld):
                    out[feld] = w
        n = self.cellWidget(r, 4).value()
        if n and n != self.vorlage.get("stueck"):
            out["stueck"] = n
        titel = (self.item(r, 0).text() if self.item(r, 0) else "").strip()
        return titel or None, out

    def alle(self):
        return [self.aenderungen(r) for r in range(self.rowCount())]


class ErstellenDialog(QDialog):
    """Eine oder mehrere Alternativen auf einmal anlegen (Abschnitt 4.1): Werkstoff, Abmessung/Wandstärke,
    Oberfläche, Stückzahl je Zeile; alles Weitere (Zusatzarbeiten, Länge …) danach unter „Bearbeiten“."""

    def __init__(self, parent, haupt, k):
        super().__init__(parent)
        self.setWindowTitle(f"Alternative erstellen – Pos. {alt.nummer(haupt)}")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            f"<b>Pos. {alt.nummer(haupt)}</b> {_txt(haupt.get('bezeichnung') or haupt.get('artikel'))} · "
            f"{_txt(haupt.get('profil_id'))} · {_txt(haupt.get('werkstoff_id'))} · {_txt(haupt.get('stueck'))} Stk."
            "<br>Je Zeile entsteht eine Alternative als vollständige Kopie mit eigener Kalkulation. Die Hauptposition "
            "bleibt unverändert; Alternativen zählen nie in die Angebotssumme."))
        self.tabelle = AusfuehrungTabelle(haupt, k, self)
        self.tabelle.zeile_neu()
        lay.addWidget(self.tabelle)
        zeile = QHBoxLayout()
        plus, minus = QPushButton("Weitere Ausführung"), QPushButton("Zeile entfernen")
        plus.clicked.connect(lambda: self.tabelle.zeile_neu())
        minus.clicked.connect(lambda: self.tabelle.removeRow(self.tabelle.currentRow())
                              if self.tabelle.rowCount() > 1 else None)
        zeile.addWidget(plus)
        zeile.addWidget(minus)
        zeile.addStretch(1)
        lay.addLayout(zeile)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.button(QDialogButtonBox.StandardButton.Ok).setText("Alternativen erstellen")
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.resize(900, 320)

    def ergebnis(self):
        return self.tabelle.alle()


class AlternativenFenster(QDialog):
    """Alternativen einer Hauptposition: Übersicht und Vergleich. seite = AngebotSeite (db, id, k, tabellen, einst,
    kopf); haupt_id = ID der Hauptposition. dialog(d) bedient Unterfenster statt exec (Tests)."""

    def __init__(self, seite, haupt_id, dialog=None):
        super().__init__(seite)
        self.s, self.haupt_id, self.dialog = seite, haupt_id, dialog
        self.geaendert = False
        self.texte = []                     # Meldungen der Änderungen (für „Rückgängig“ nach dem Schließen)
        self.fehler_text = ""
        lay = QVBoxLayout(self)
        self.kopf = QLabel()
        self.kopf.setWordWrap(True)
        lay.addWidget(self.kopf)
        leiste = QHBoxLayout()
        self.k_neu = QPushButton("Alternative erstellen …")
        self.k_bearbeiten = QPushButton("Bearbeiten …")
        self.k_mehr = QPushButton("Weitere Aktionen ▾")
        for b in (self.k_neu, self.k_bearbeiten, self.k_mehr):
            leiste.addWidget(b)
        leiste.addStretch(1)
        self.status_wahl = QComboBox()
        self.status_wahl.addItems([alt.STATUS_NAME[s] for s in alt.STATUS])
        leiste.addWidget(QLabel("Status:"))
        leiste.addWidget(self.status_wahl)
        lay.addLayout(leiste)
        self.mehr = QMenu(self)
        self.a_dupl = self.mehr.addAction("Alternative duplizieren", self.duplizieren)
        self.a_neu_rechnen = self.mehr.addAction("Neu rechnen", lambda: self.laden(neu=True))
        self.a_technik = self.mehr.addAction("Technik aus der STEP neu berechnen", self.technik_neu_berechnen)
        self.mehr.addSeparator()
        self.a_uebernehmen = self.mehr.addAction("Als Hauptposition übernehmen …", self.uebernehmen)
        self.a_eigen = self.mehr.addAction("In eigenständige Position umwandeln", self.eigenstaendig)
        self.mehr.addSeparator()
        self.a_loeschen = self.mehr.addAction("Alternative löschen", self.loeschen)
        self.k_mehr.setMenu(self.mehr)
        self.k_neu.clicked.connect(self.erstellen)
        self.k_bearbeiten.clicked.connect(self.bearbeiten)
        self.status_wahl.activated.connect(self.status_setzen)
        self.reiter = QTabWidget()
        self.liste = QTableWidget(0, 10)
        self.liste.setHorizontalHeaderLabels(["Pos.", "Titel", "Werkstoff", "Abmessung", "Stück", "Preis je Stück",
                                              "Differenz", "Angebotssumme damit", "Status", "Technik (STEP)"])
        self.liste.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.liste.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.liste.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.liste.verticalHeader().setVisible(False)
        self.liste.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.liste.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.liste.itemSelectionChanged.connect(self._knoepfe)
        self.liste.doubleClicked.connect(lambda *_: self.bearbeiten())
        self.vergleich = QTableWidget(0, 0)
        self.vergleich.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.reiter.addTab(self.liste, "Übersicht")
        self.reiter.addTab(self.vergleich, "Vergleich")
        lay.addWidget(self.reiter, 1)
        self.hinweis = QLabel("Alternativen sind eigene Ausführungen mit eigener Kalkulation. Sie rechnen so, als "
                              "hätte der Kunde sie statt der Hauptposition gewählt, und zählen nie in die "
                              "Angebotssumme.")
        self.hinweis.setWordWrap(True)
        lay.addWidget(self.hinweis)
        zu = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        zu.rejected.connect(self.reject)
        lay.addWidget(zu)
        self.resize(1100, 560)
        self.nur_lesen = bool(seite.fremd() or seite.db.nur_lesen)
        self.laden()

    # ---------------------------------------------------------------- Daten
    def _haupt(self):
        return next((p for p in self.haupt_liste if p["id"] == self.haupt_id), None)

    def laden(self, neu=False):
        s = self.s
        alle = alt.alle(s.db, s.id)
        self.haupt_liste, _ = alt.trennen(alle)
        h = self._haupt()
        if h is None:                       # Hauptposition wurde getauscht oder gelöscht
            self.alts, self.ergebnisse = [], {}
            self.kopf.setText("Die Position ist nicht mehr im Angebot.")
            self._liste_fuellen()
            return
        verschickt = (s.db.vorgang(s.id) or "Entwurf") in alt.VERSCHICKT
        if not self.nur_lesen and not verschickt:      # verschickte Fassung bleibt bitgleich: nur im Speicher rechnen
            try:
                if alt.nachrechnen(s.db, s.id, s.k, s.tabellen, s.einst, nur_veraltete=not neu):
                    alle = alt.alle(s.db, s.id)
                    self.haupt_liste, _ = alt.trennen(alle)
                    h = self._haupt()
            except Exception as ex:     # noqa: BLE001 – Fenster bleibt offen, Fehler steht im Hinweis
                self.hinweis.setText(f"Alternativen konnten nicht gerechnet werden: {ex}")
        self.alts = alt.von(h, alle)
        kopf = s.db.angebot(s.id)
        self.haupt_erg = alt.rechnen_alternative(kopf, self.haupt_liste, h, s.k, s.tabellen, s.einst)
        self.ergebnisse = {a["id"]: alt.ergebnis(a) for a in self.alts}
        self.technik = {}
        for a in self.alts:             # P7: Zustand der Technik (vollständig, neu aufgebaut, … neu erforderlich)
            try:
                self.technik[a["id"]] = alt.zustand_technik(h, a, kopf, s.k, s.tabellen)
            except Exception as ex:     # noqa: BLE001 – Anzeige; die Alternative rechnet trotzdem
                self.technik[a["id"]] = dict(zustand="nicht_berechenbar", text="Technisch nicht berechenbar",
                                             hinweise=[str(ex)])
        self.veraltet = {a["id"]: alt.status(a) != alt.ERSETZT and alt.veraltet(a, kopf, self.haupt_liste, s.k,
                                                                                 s.tabellen, s.einst)
                         for a in self.alts}
        if verschickt:
            for a in self.alts:
                if self.veraltet[a["id"]]:
                    try:
                        self.ergebnisse[a["id"]] = alt.rechnen_alternative(kopf, self.haupt_liste, a, s.k, s.tabellen,
                                                                           s.einst)
                        self.veraltet[a["id"]] = False
                    except Exception as ex:     # noqa: BLE001 – Anzeige; Fehler steht in der Zeile
                        self.ergebnisse[a["id"]] = dict(fehler=str(ex))
        self.setWindowTitle(f"Alternativen – Pos. {alt.nummer(h)}")
        self.kopf.setText(f"<b>Pos. {alt.nummer(h)}</b> {_txt(h.get('bezeichnung') or h.get('artikel'))} · "
                          f"{_txt(h.get('profil_id'))} · {_txt(h.get('werkstoff_id'))} · {_txt(h.get('stueck'))} Stk. "
                          f"· {len(self.alts)} Alternative(n)")
        self._liste_fuellen()
        self._vergleich_fuellen()

    def _liste_fuellen(self):
        h = self._haupt()
        zeilen = ([(h, self.haupt_erg)] if h else []) + [(a, self.ergebnisse.get(a["id"])) for a in self.alts]
        self.liste.setRowCount(len(zeilen))
        for r, (p, e) in enumerate(zeilen):
            diff = alt.differenz_text(alt.differenz(self.haupt_erg, e)) if r and h else ""
            stand = "Hauptposition" if r == 0 else alt.STATUS_NAME.get(alt.status(p), "")
            if r and (e or {}).get("fehler"):
                stand += " · FEHLER: " + e["fehler"]
            elif r and self.veraltet.get(p["id"]):
                stand += " · veraltet (neu rechnen)"
            tz = getattr(self, "technik", {}).get(p["id"]) if r else None
            werte = [alt.nummer(p), _txt(p.get("alt_titel")) if r else "Grundausführung", _txt(p.get("werkstoff_id")),
                     _txt(p.get("profil_id")), _txt(p.get("stueck")), alt.preis_text(e), diff,
                     _eur((e or {}).get("netto")), stand, (tz or {}).get("text") or ("STEP" if r == 0 else "")]
            for c, w in enumerate(werte):
                it = QTableWidgetItem(w)
                it.setData(Qt.ItemDataRole.UserRole, p["id"])
                if c in (4, 5, 6, 7):
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if (e or {}).get("hinweis") and c == 5:
                    it.setToolTip(e["hinweis"])
                if c == 9 and tz:
                    it.setToolTip("\n".join(tz.get("hinweise") or ()) or tz["text"])
                    farbe = TECHNIK_FARBE.get(tz["zustand"])
                    if farbe:
                        it.setForeground(QBrush(QColor(farbe)))
                self.liste.setItem(r, c, it)
        if self.alts and not self.liste.selectedItems():
            self.liste.selectRow(1)
        self._knoepfe()

    def _vergleich_fuellen(self):
        h = self._haupt()
        if h is None:
            self.vergleich.setRowCount(0)
            return
        spalten = [(h, self.haupt_erg)] + [(a, self.ergebnisse.get(a["id"])) for a in self.alts
                                            if alt.status(a) != alt.ERSETZT]
        v = alt.vergleich(spalten, self.s.k)
        self.vergleich.setColumnCount(len(v["titel"]))
        self.vergleich.setHorizontalHeaderLabels(
            [f"{t}\n{'Hauptposition' if i == 0 else _txt(spalten[i][0].get('alt_titel'))}"
             for i, t in enumerate(v["titel"])])
        self.vergleich.setRowCount(len(v["zeilen"]))
        self.vergleich.setVerticalHeaderLabels([t for t, _ in v["zeilen"]])
        for r, (_, werte) in enumerate(v["zeilen"]):
            for c, w in enumerate(werte):
                it = QTableWidgetItem(w)
                it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.vergleich.setItem(r, c, it)
        self.vergleich.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

    def gewaehlt(self):
        """Gewählte Alternative (Position) oder None (nichts oder die Hauptposition gewählt)."""
        r = self.liste.currentRow()
        it = self.liste.item(r, 0) if r >= 0 else None
        pid = it.data(Qt.ItemDataRole.UserRole) if it else None
        return next((a for a in self.alts if a["id"] == pid), None)

    def _darf_schreiben(self):
        """Schreiben nur, wenn das Angebot nicht schreibgeschützt ist und die Funktion Alternativpositionen noch
        eingeschaltet ist (kann an einem anderen Platz abgeschaltet worden sein, Codex-Befund #840)."""
        return not self.nur_lesen and funktionen.an("funktion_alternativen", getattr(self.s, "db", None))

    def _knoepfe(self):
        a = self.gewaehlt()
        schreiben = self._darf_schreiben()
        ersetzt = a is not None and alt.status(a) == alt.ERSETZT
        h = self._haupt()
        self.k_neu.setEnabled(schreiben and h is not None and alt.erlaubt(h) is None)
        self.k_bearbeiten.setEnabled(schreiben and a is not None and not ersetzt)
        for x in (self.a_dupl, self.a_eigen, self.a_loeschen):
            x.setEnabled(schreiben and a is not None)
        self.a_uebernehmen.setEnabled(schreiben and a is not None and not ersetzt)
        self.a_neu_rechnen.setEnabled(schreiben)
        self.a_technik.setEnabled(schreiben and a is not None and not ersetzt)
        self.status_wahl.setEnabled(schreiben and a is not None and not ersetzt)
        if a is not None and alt.status(a) in alt.STATUS:
            self.status_wahl.setCurrentIndex(alt.STATUS.index(alt.status(a)))

    def _zeigen(self, d):
        return self.dialog(d) if self.dialog else d.exec()

    def _fehler(self, ex):
        self.fehler_text = str(ex)
        if self.dialog:                     # Tests: keine blockierende Meldung
            if hasattr(self.s, "f"):
                self.s.f.meldung(f"Alternativen: {ex}", fehler=True)
            return
        bausteine.warnen(self, "Alternativen", str(ex))

    def _fertig(self, text):
        self.geaendert = True
        self.texte.append(text)
        self.laden()
        if hasattr(self.s, "f"):
            self.s.f.meldung(text)

    # ---------------------------------------------------------------- Aktionen
    def erstellen(self):
        if not self._darf_schreiben():
            self._knoepfe()
            return []
        h = self._haupt()
        if h is None:
            return []
        d = ErstellenDialog(self, h, self.s.k)
        if self._zeigen(d) != QDialog.DialogCode.Accepted:
            return []
        neu = []
        try:
            for titel, aend in d.ergebnis():
                aend2, t = alt.mit_technik(h, aend, self.s.db.angebot(self.s.id), self.s.k, self.s.tabellen,
                                           messen_von(self.s))
                neu.append(alt.erstellen(self.s.db, self.s.id, h["id"], aend2, titel=titel, wer=self._wer(),
                                         k=self.s.k))
                netz_setzen(self.s, neu[-1], h, t)
        except alt.AlternativeFehler as ex:
            self._fehler(ex)
        self._fertig(f"{len(neu)} Alternative(n) zu Pos. {alt.nummer(h)} erstellt.")
        return neu

    def _wer(self):
        return self.s.db.einstellung("benutzer_kuerzel") or ""

    def technik_neu_berechnen(self):
        """Technik der gewählten Alternative aus der STEP der Hauptposition neu berechnen (Zustand „Neuberechnung
        erforderlich“, P7/E14: bestehende Alternativen werden nie still geändert)."""
        if not self._darf_schreiben():
            self._knoepfe()
            return False
        a = self.gewaehlt()
        h = self._haupt()
        if a is None or h is None:
            return False
        werte, t = alt.mit_technik_aendern(h, a, {}, self.s.db.angebot(self.s.id), self.s.k, self.s.tabellen,
                                           messen_von(self.s))
        try:
            if werte:
                alt.aendern(self.s.db, self.s.id, a["id"], werte, wer=self._wer(), k=self.s.k)
            netz_setzen(self.s, a["id"], h, t)
        except alt.AlternativeFehler as ex:
            self._fehler(ex)
            return False
        self._fertig(f"Alternative {alt.nummer(a)}: {alt.technik_info(t)['text']}.")
        return True

    def bearbeiten(self):
        if not self._darf_schreiben():
            self._knoepfe()
            return False
        a = self.gewaehlt()
        if a is None:
            return False
        d = BearbeitenDialog(self, a, self.s)
        if self._zeigen(d) != QDialog.DialogCode.Accepted:
            return False
        try:
            werte, t = alt.mit_technik_aendern(self._haupt(), a, d.ergebnis(), self.s.db.angebot(self.s.id), self.s.k,
                                               self.s.tabellen, messen_von(self.s))
            alt.aendern(self.s.db, self.s.id, a["id"], werte, wer=self._wer(), k=self.s.k)
            netz_setzen(self.s, a["id"], self._haupt(), t)
        except alt.AlternativeFehler as ex:
            self._fehler(ex)
            return False
        self._fertig(f"Alternative {alt.nummer(a)} geändert und neu gerechnet.")
        return True

    def duplizieren(self):
        if not self._darf_schreiben():
            self._knoepfe()
            return None
        a = self.gewaehlt()
        if a is None:
            return None
        try:
            i = alt.erstellen(self.s.db, self.s.id, a["id"], wer=self._wer(), k=self.s.k)
        except alt.AlternativeFehler as ex:
            self._fehler(ex)
            return None
        self._fertig(f"Alternative {alt.nummer(a)} dupliziert.")
        return i

    def status_setzen(self, *_):
        if not self._darf_schreiben():
            self._knoepfe()
            return None
        a = self.gewaehlt()
        if a is None:
            return
        alt.status_setzen(self.s.db, self.s.id, a["id"], alt.STATUS[self.status_wahl.currentIndex()], self._wer())
        self._fertig(f"Alternative {alt.nummer(a)}: {self.status_wahl.currentText()}.")

    def loeschen(self, fragen=True):
        if not self._darf_schreiben():
            self._knoepfe()
            return False
        a = self.gewaehlt()
        if a is None:
            return False
        if fragen and not bausteine.entscheiden(self, "Alternative löschen", f"Alternative {alt.nummer(a)} löschen?",
                                                ja="Löschen", nein="Behalten", gefaehrlich=True):
            return False
        alt.loeschen(self.s.db, self.s.id, a["id"])
        self._fertig(f"Alternative {alt.nummer(a)} gelöscht.")
        return True

    def eigenstaendig(self):
        if not self._darf_schreiben():
            self._knoepfe()
            return False
        a = self.gewaehlt()
        if a is None:
            return False
        alt.eigenstaendig(self.s.db, self.s.id, a["id"], self._wer())
        self._fertig(f"Alternative {alt.nummer(a)} ist jetzt eine eigenständige Position und zählt in der Summe.")
        return True

    def uebernehmen(self, fragen=True):
        """Kundenentscheidung: Alternative wird Hauptposition (E5). Verschickt → neue Fassung."""
        if not self._darf_schreiben():
            self._knoepfe()
            return None
        a = self.gewaehlt()
        if a is None:
            return None
        verschickt = (self.s.db.vorgang(self.s.id) or "Entwurf") in alt.VERSCHICKT
        text = (f"Alternative {alt.nummer(a)} als Hauptposition übernehmen?\n\nDie bisherige Hauptposition bleibt "
                "als „ersetzt“ in der Gruppe (nicht im Angebot)." +
                ("\n\nDas Angebot ist schon verschickt: Es entsteht eine neue Fassung, die verschickte bleibt "
                 "unverändert." if verschickt else ""))
        if fragen and not bausteine.entscheiden(self, "Alternative übernehmen", text,
                                                ja="Übernehmen", nein="Abbrechen"):
            return None
        try:
            ziel, neu = alt.uebernehmen(self.s.db, self.s.id, a["id"], self._wer())
        except alt.AlternativeFehler as ex:
            self._fehler(ex)
            return None
        self.geaendert = True
        if ziel != self.s.id:
            nr = self.s.db.angebot(ziel)["nummer"]
            self.s.f.meldung(f"Neue Fassung {nr} angelegt, Alternative {alt.nummer(a)} ist dort Hauptposition.")
            self.ziel_angebot = ziel
            self.accept()
            return ziel, neu
        self.haupt_id = neu
        self._fertig(f"Alternative {alt.nummer(a)} ist jetzt Hauptposition {alt.nummer(dict(a, alt_kennung=None))}.")
        return ziel, neu


class BearbeitenDialog(QDialog):
    """Eine Alternative bearbeiten: Titel, Werkstoff, Abmessung, Oberfläche, Stückzahl, Länge, Bezeichnung und
    Zusatzarbeiten (Fenster wie in der Positionsliste)."""

    def __init__(self, parent, a, seite):
        super().__init__(parent)
        self.a, self.s = a, seite
        self.zusatz = (a.get("gewinde"), a.get("zusatz"))
        self.setWindowTitle(f"Alternative {alt.nummer(a)} bearbeiten")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>Alternative {alt.nummer(a)}</b> – Änderungen gelten nur für diese Alternative und "
                             "werden protokolliert; danach rechnet sie neu."))
        self.tabelle = AusfuehrungTabelle(a, seite.k, self)
        self.tabelle.zeile_neu(dict(a))
        self.tabelle.setFixedHeight(80)
        lay.addWidget(self.tabelle)
        form = QHBoxLayout()
        self.bez, self.laenge = QLineEdit(_txt(a.get("bezeichnung"))), QLineEdit(_txt(a.get("laenge")))
        form.addWidget(QLabel("Bezeichnung"))
        form.addWidget(self.bez, 2)
        form.addWidget(QLabel("Länge [mm]"))
        form.addWidget(self.laenge)
        z = QPushButton("Zusatzarbeiten …")
        z.clicked.connect(self.zusatzarbeiten)
        form.addWidget(z)
        lay.addLayout(form)
        knoepfe = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.resize(900, 220)

    def zusatzarbeiten(self):
        from .zusatz_dialog import ZusatzDialog
        s = self.s
        d = ZusatzDialog(self, dict(self.a, gewinde=self.zusatz[0], zusatz=self.zusatz[1]), 1, s.k, s.tabellen,
                         s.db.zusatz_haeufigkeit(), {}, kopf=s.kopf, positionen=s.positionen)
        if d.exec() == QDialog.DialogCode.Accepted:
            self.zusatz = d.ergebnis

    def ergebnis(self):
        titel, aend = self.tabelle.aenderungen(0)
        aend["alt_titel"] = titel
        if self.bez.text().strip() != _txt(self.a.get("bezeichnung")):
            aend["bezeichnung"] = self.bez.text().strip() or None
        try:
            lg = float(self.laenge.text().replace(",", ".")) if self.laenge.text().strip() else None
        except ValueError:
            lg = self.a.get("laenge")
        if lg != self.a.get("laenge"):
            aend["laenge"] = lg
        if self.zusatz != (self.a.get("gewinde"), self.a.get("zusatz")):
            aend["gewinde"], aend["zusatz"] = self.zusatz
        return aend


class WasWaereWennFenster(QDialog):
    """Was wäre wenn (C-2026-007 P6, E9): Ausführungen einer Position nur im Speicher durchrechnen (derselbe
    Austauschlauf wie bei gespeicherten Alternativen) und markierte als Alternativen übernehmen."""
    ERGEBNIS = ("Ausführung", "Preis je Stück", "Differenz", "Selbstkosten je Stück", "Angebotssumme damit",
                "Hinweis", "Technik (STEP)")

    def __init__(self, seite, haupt_id, dialog=None):
        super().__init__(seite)
        self.s, self.haupt_id, self.dialog = seite, haupt_id, dialog
        self.ergebnisse, self.uebernommen = [], []
        alle = alt.alle(seite.db, seite.id)
        self.haupt_liste, _ = alt.trennen(alle)
        self.haupt = next(p for p in self.haupt_liste if p["id"] == haupt_id)
        h = self.haupt
        self.setWindowTitle(f"Ausführungen durchspielen – Pos. {alt.nummer(h)}")
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(
            f"<b>Pos. {alt.nummer(h)}</b> {_txt(h.get('bezeichnung') or h.get('artikel'))} · "
            f"{_txt(h.get('profil_id'))} · {_txt(h.get('werkstoff_id'))} · {_txt(h.get('stueck'))} Stk.<br>"
            "Was wäre wenn: jede Zeile rechnet wie eine Alternative an Stelle der Position, nichts wird gespeichert. "
            "Markierte Zeilen lassen sich danach als Alternativen übernehmen."))
        self.tabelle = AusfuehrungTabelle(h, seite.k, self)
        self.tabelle.zeile_neu()
        self.tabelle.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        lay.addWidget(self.tabelle)
        zeile = QHBoxLayout()
        plus, minus = QPushButton("Weitere Ausführung"), QPushButton("Zeile entfernen")
        self.k_rechnen = QPushButton("Durchrechnen")
        self.k_uebernehmen = QPushButton("Markierte als Alternativen übernehmen")
        plus.clicked.connect(lambda: self.tabelle.zeile_neu())
        minus.clicked.connect(lambda: self.tabelle.removeRow(self.tabelle.currentRow())
                              if self.tabelle.rowCount() > 1 else None)
        self.k_rechnen.clicked.connect(lambda: self.rechnen())       # nicht checked als messen übergeben
        self.k_uebernehmen.clicked.connect(lambda: self.uebernehmen())
        for w in (plus, minus):
            zeile.addWidget(w)
        zeile.addStretch(1)
        zeile.addWidget(self.k_rechnen)
        zeile.addWidget(self.k_uebernehmen)
        lay.addLayout(zeile)
        self.ergebnis = QTableWidget(0, len(self.ERGEBNIS))
        self.ergebnis.setHorizontalHeaderLabels(self.ERGEBNIS)
        self.ergebnis.verticalHeader().setVisible(False)
        self.ergebnis.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.ergebnis.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.ergebnis.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.ergebnis)
        nur = seite.fremd() or seite.db.nur_lesen
        self.k_uebernehmen.setEnabled(False)
        self.k_uebernehmen.setVisible(not nur)
        zu = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        zu.rejected.connect(self.reject)
        lay.addWidget(zu)
        self.resize(1000, 560)

    def rechnen(self, messen=False):
        """Ausführungen durchrechnen. Erst ohne Neumessung (sofort); brauchen Winkel/U eine STEP-Neumessung (Zustand
        „Neuberechnung erforderlich“), folgt sie gleich danach mit Messfenster (P7, E13a)."""
        s = self.s
        ausf = self.tabelle.alle()
        self.gerechnet = ausf       # Übernehmen nur mit genau diesen Ausführungen (Codex-Befund #846)
        m = messen_von(s) if messen else None
        self.ergebnisse = alt.durchspielen(s.db.angebot(s.id), self.haupt_liste, self.haupt, ausf, s.k, s.tabellen,
                                           s.einst, messen=m)
        offen = any(((e or {}).get("technik") or {}).get("zustand") == "neu_noetig" for _t, _a, e in self.ergebnisse)
        if offen and not messen and messen_von(s) is not None:
            QTimer.singleShot(0, lambda: self.rechnen(messen=True) if self.tabelle.alle() == ausf else None)
        basis = self.ergebnisse[0][2]
        self.ergebnis.setRowCount(len(self.ergebnisse))
        for r, (titel, _aend, e) in enumerate(self.ergebnisse):
            diff = alt.differenz_text(alt.differenz(basis, e)) if r else ""
            tz = (e or {}).get("technik") if r else None
            werte = ["Hauptposition (heute)" if r == 0 else titel, alt.preis_text(e), diff, _eur((e or {}).get("selbst_teil")),
                     _eur((e or {}).get("netto")), (e or {}).get("fehler") or (e or {}).get("hinweis") or "",
                     (tz or {}).get("text") or ("STEP" if r == 0 else "")]
            for c, w in enumerate(werte):
                it = QTableWidgetItem(_txt(w))
                if c in (1, 2, 3, 4):
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if c == 6 and tz:
                    it.setToolTip("\n".join(tz.get("hinweise") or ()) or tz["text"])
                    farbe = TECHNIK_FARBE.get(tz["zustand"])
                    if farbe:
                        it.setForeground(QBrush(QColor(farbe)))
                self.ergebnis.setItem(r, c, it)
        self.k_uebernehmen.setEnabled(len(self.ergebnisse) > 1)
        return self.ergebnisse

    def uebernehmen(self, zeilen=None):
        """Markierte Ausführungen (Zeilen der oberen Tabelle; ohne Markierung alle) als Alternativen speichern.
        Ergebnis: IDs der neuen Alternativen."""
        s = self.s
        if not funktionen.an("funktion_alternativen", s.db) or s.db.nur_lesen:
            self.k_uebernehmen.setEnabled(False)        # inzwischen abgeschaltet (Codex-Befund #846)
            return []
        if getattr(self, "gerechnet", None) != self.tabelle.alle():
            self.k_uebernehmen.setEnabled(False)
            s.f.meldung("Ausführungen geändert: bitte erst „Durchrechnen“, dann übernehmen (Preise passen sonst nicht).",
                        fehler=True)
            return []
        if zeilen is None:
            zeilen = sorted({i.row() for i in self.tabelle.selectedIndexes()}) or list(range(self.tabelle.rowCount()))
        neu = []
        wer = s.db.einstellung("benutzer_kuerzel") or ""
        try:
            for r in zeilen:
                titel, aend = self.tabelle.aenderungen(r)
                aend2, t = alt.mit_technik(self.haupt, aend, s.db.angebot(s.id), s.k, s.tabellen, messen_von(s))
                neu.append(alt.erstellen(s.db, s.id, self.haupt_id, aend2, titel=titel, wer=wer, k=s.k))
                netz_setzen(s, neu[-1], self.haupt, t)
        except alt.AlternativeFehler as ex:
            s.f.meldung(f"Alternativen: {ex}", fehler=True)
        if neu:
            alt.nachrechnen(s.db, s.id, s.k, s.tabellen, s.einst)
            self.uebernommen += neu
            s.f.meldung(f"{len(neu)} Ausführung(en) als Alternative zu Pos. {alt.nummer(self.haupt)} übernommen.")
        return neu


def messen_von(seite):
    """Neumessung der STEP für Winkel/U (Angebotsfenster, mit Zwischenspeicher) oder None (Tests ohne Fenster)."""
    return getattr(seite, "_neu_messen_werte", None)


def netz_setzen(seite, position_id, haupt, t):
    """3D-Netz zur neu gerechneten Technik: Neumessung = ihr Netz, zurück auf die Technik der Hauptposition = deren
    Netz (P7)."""
    if t.get("netz"):
        seite.db.netz_speichern(position_id, t["netz"])
    elif t.get("quelle_netz") and haupt:
        n = seite.db.netz(haupt["id"])
        if n:
            seite.db.netz_speichern(position_id, n)


def was_waere_wenn(seite, haupt_id, dialog=None):
    """Fenster „Ausführungen durchspielen“; nach übernommenen Alternativen lädt das Angebot neu (ein Schritt für
    Rückgängig). Ergebnis: das Fenster."""
    f = WasWaereWennFenster(seite, haupt_id, dialog=dialog)
    if dialog:
        dialog(f)
    else:
        f.exec()
    if f.uebernommen:
        seite.neu_laden()
        if hasattr(seite, "rueckgaengig_anbieten"):
            seite.rueckgaengig_anbieten(f"{len(f.uebernommen)} Alternative(n) aus „Ausführungen durchspielen“ angelegt.")
    return f


def fenster_oeffnen(seite, haupt_id, dialog=None, erstellen=False):
    """Fenster „Alternativen“ zeigen (erstellen: zuerst „Alternative erstellen“); nach Änderungen lädt das Angebot
    neu. Ergebnis: das Fenster."""
    f = AlternativenFenster(seite, haupt_id, dialog=dialog)
    if erstellen and not f.erstellen():
        return f
    if dialog:
        dialog(f)
    else:
        f.exec()
    if f.geaendert:
        ziel = getattr(f, "ziel_angebot", None)
        if ziel and hasattr(seite, "f") and hasattr(seite.f, "angebot_oeffnen"):
            seite.f.angebot_oeffnen(ziel)
        else:
            seite.neu_laden()
            if hasattr(seite, "rueckgaengig_anbieten") and f.texte:     # alle Änderungen im Fenster = ein Schritt
                seite.rueckgaengig_anbieten(f.texte[-1] if len(f.texte) == 1 else
                                            f"{f.texte[-1]} ({len(f.texte)} Änderungen an Alternativen)")
    return f

