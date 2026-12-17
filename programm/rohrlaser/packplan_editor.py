"""Packeditor: den Packplan einer Sendung von Hand bearbeiten (Auftrag A-2026-003, Konzept K-2026-003 Stufen E1/E2,
Freigabe Patrick 03.12.2026). Oberfläche zu packplan.py; jede Änderung läuft über packplan.ausfuehren (atomar,
geprüft), nie direkt am Plan.

Links die Packstücke als Baum (Inhalt je Position, Bündel, offene Teile), Mitte die Ladung in 2D/3D (pack_ansicht),
rechts die Eigenschaften des gewählten Packstücks (Ladungsträger, Außenmaß und Brutto von Hand, Sonderladung,
Sicherung), unten die Bilanz je Position (bestellt · gepackt · offen), Fracht live und das Protokoll.
Positionen lassen sich im Baum auf ein anderes Packstück ziehen (Menge wird abgefragt).
"""
import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QMessageBox,
                               QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from . import design
from . import packplan, stil
from .packplan import PlanFehler
from .stammdaten import zahl_als_text
from . import bausteine

ROT, GELB, GRUEN = design.ROT, design.ORANGE, design.GRUEN
ZIEL_NEU, ZIEL_OFFEN = "__neu__", "__offen__"


def _zahl(text):
    try:
        return float(str(text).replace(".", "").replace(",", ".")) if str(text).strip() else None
    except ValueError:
        return None


def _mm(x):
    return zahl_als_text(round(x or 0), 0)


class _Baum(QTreeWidget):
    """Baum der Packstücke; eine Position auf ein Packstück ziehen = verschieben."""

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setHeaderLabels(["Packstück / Inhalt", "Stück", "kg"])
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.header().setSectionResizeMode(0, QHeaderView.Stretch)

    def dropEvent(self, e):
        quelle = self.currentItem()
        ziel = self.itemAt(e.position().toPoint())
        e.ignore()                          # der Baum wird aus dem Plan neu aufgebaut, nie von Qt verschoben
        if quelle is None or ziel is None:
            return
        q = quelle.data(0, Qt.UserRole) or {}
        z = ziel.data(0, Qt.UserRole) or {}
        if q.get("art") != "inhalt":
            return
        nach = z.get("pid") if z.get("art") in ("packstueck", "inhalt") else (ZIEL_OFFEN if z.get("art") == "offen"
                                                                             else None)
        if nach is None or nach == q.get("pid"):
            return
        self.editor.verschieben_dialog(q["pos_id"], q.get("pid"), nach)


class PackplanDialog(QDialog):
    """Packplan bearbeiten. plan: Packplan (dict, wird nicht verändert); ware = (Positionen, Werte); preis(lht) -> €
    oder None für die Fracht live. Ergebnis nach exec(): self.plan."""

    def __init__(self, parent, plan, ware, lht_zeilen, einst=None, std_id=None, lg_id=None, wer="", preis=None,
                 stumm=False):
        super().__init__(parent)
        self.setWindowTitle("Packplan bearbeiten")
        self.resize(1280, 820)
        self.plan = copy.deepcopy(plan)
        self.ware, self.lht_zeilen, self.einst = ware, list(lht_zeilen or ()), dict(einst or {})
        self.std_id, self.lg_id, self.wer, self.preis, self.stumm = std_id, lg_id, wer, preis, stumm
        self.zurueck, self.vor = [], []
        self.erg = None
        self.gewaehlt = None                # Packstück-ID
        self._laden = False
        lay = QVBoxLayout(self)

        kopf = QHBoxLayout()
        self.status = QLabel()
        self.status.setTextFormat(Qt.RichText)
        self.status.setWordWrap(True)
        kopf.addWidget(self.status, 1)
        self.k_zurueck = QPushButton("Rückgängig")
        self.k_vor = QPushButton("Wiederholen")
        self.k_vorschlag = QPushButton("Vorschlag neu …")
        self.k_vorschlag.setToolTip("Automatischen Packvorschlag holen; ersetzt die Packung erst nach Rückfrage")
        self.k_sperre = QPushButton("Bestätigen und sperren")
        for b in (self.k_zurueck, self.k_vor, self.k_vorschlag, self.k_sperre):
            kopf.addWidget(b)
        lay.addLayout(kopf)

        teiler = QSplitter(Qt.Horizontal)
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(0, 0, 0, 0)
        self.baum = _Baum(self)
        ll.addWidget(self.baum, 1)
        knoepfe = QHBoxLayout()
        self.k_verschieben = QPushButton("Verschieben …")
        self.k_neu = QPushButton("Neues Packstück …")
        self.k_teilen = QPushButton("Teilen …")
        self.k_zusammen = QPushButton("Zusammenführen …")
        self.k_weg = QPushButton("Entfernen")
        self.k_weg.setToolTip("Packstück entfernen; sein Inhalt wird offen (geht nie verloren)")
        self.k_buendel = QPushButton("Bündel …")
        self.k_einsortieren = QPushButton("Offene einsortieren")
        reihe2 = QHBoxLayout()
        for i, b in enumerate((self.k_verschieben, self.k_neu, self.k_teilen, self.k_zusammen, self.k_weg,
                               self.k_buendel, self.k_einsortieren)):
            (knoepfe if i < 4 else reihe2).addWidget(b)
        ll.addLayout(knoepfe)
        ll.addLayout(reihe2)
        teiler.addWidget(links)

        from .pack_ansicht import PackAnsicht
        self.ansicht = PackAnsicht(None)
        self.ansicht.nur_ansicht()
        teiler.addWidget(self.ansicht)

        rechts = QWidget()
        rl = QVBoxLayout(rechts)
        rl.setContentsMargins(0, 0, 0, 0)
        box = QGroupBox("Gewähltes Packstück")
        f = QFormLayout(box)
        self.p_lht = QComboBox()
        for z in self.lht_zeilen:
            if z.get("lht_id") and (z.get("aktiv") or "ja") != "nein":
                self.p_lht.addItem(f"{z['lht_id']} – {z.get('bezeichnung') or ''}", z["lht_id"])
        self.p_aussen = [QLineEdit() for _ in range(3)]
        ah = QHBoxLayout()
        for w, t in zip(self.p_aussen, ("L", "B", "H")):
            w.setPlaceholderText(t)
            w.setMaximumWidth(70)
            ah.addWidget(w)
        self.p_aussen_hand = QCheckBox("von Hand")
        ah.addWidget(self.p_aussen_hand)
        self.p_brutto = QLineEdit()
        self.p_brutto_hand = QCheckBox("von Hand")
        bh = QHBoxLayout()
        bh.addWidget(self.p_brutto)
        bh.addWidget(self.p_brutto_hand)
        self.p_sonder = QCheckBox("Sonderladung (Grenzen bewusst überschritten)")
        self.p_bemerkung = QLineEdit()
        self.p_bemerkung.setPlaceholderText("wie wird verladen? (Pflicht bei Sonderladung)")
        self.p_sicherung = QTableWidget(0, 4)
        self.p_sicherung.setHorizontalHeaderLabels(["Sicherung", "Anzahl", "€ je Stück", "kg je Stück"])
        self.p_sicherung.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.p_sicherung.setMaximumHeight(130)
        sk = QHBoxLayout()
        self.k_sich_plus = QPushButton("+ Sicherung")
        self.k_uebernehmen = QPushButton("Übernehmen")
        self.k_uebernehmen.setObjectName("primaer")
        sk.addWidget(self.k_sich_plus)
        sk.addStretch(1)
        sk.addWidget(self.k_uebernehmen)
        f.addRow("Ladungsträger", self.p_lht)
        f.addRow("Außenmaß [mm]", ah)
        f.addRow("Brutto [kg]", bh)
        f.addRow(self.p_sonder)
        f.addRow("Bemerkung", self.p_bemerkung)
        f.addRow(self.p_sicherung)
        f.addRow(sk)
        self.p_konflikte = QLabel()
        self.p_konflikte.setWordWrap(True)
        self.p_konflikte.setTextFormat(Qt.RichText)
        f.addRow(self.p_konflikte)
        rl.addWidget(box)
        self.protokoll = QListWidget()
        rl.addWidget(QLabel("Protokoll"))
        rl.addWidget(self.protokoll, 1)
        teiler.addWidget(rechts)
        teiler.setSizes([360, 560, 360])
        lay.addWidget(teiler, 1)

        unten = QHBoxLayout()
        self.bilanz = QTableWidget(0, 4)
        self.bilanz.setHorizontalHeaderLabels(["Position", "bestellt", "gepackt", "offen"])
        self.bilanz.verticalHeader().hide()
        self.bilanz.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.bilanz.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.bilanz.setMaximumHeight(150)
        unten.addWidget(self.bilanz, 2)
        self.fracht = QLabel()
        self.fracht.setWordWrap(True)
        self.fracht.setTextFormat(Qt.RichText)
        unten.addWidget(self.fracht, 1)
        lay.addLayout(unten)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Packplan übernehmen")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

        self.baum.currentItemChanged.connect(lambda *_: self._wahl())
        self.k_zurueck.clicked.connect(self.rueckgaengig)
        self.k_vor.clicked.connect(self.wiederholen)
        self.k_vorschlag.clicked.connect(lambda: self.vorschlag_neu())
        self.k_sperre.clicked.connect(self._sperre)
        self.k_verschieben.clicked.connect(lambda: self.verschieben_dialog())
        self.k_neu.clicked.connect(self._neues_packstueck)
        self.k_teilen.clicked.connect(self._teilen)
        self.k_zusammen.clicked.connect(self._zusammen)
        self.k_weg.clicked.connect(lambda: self.gewaehlt and self.aktion("loeschen", pid=self.gewaehlt))
        self.k_buendel.clicked.connect(self._buendel)
        self.k_einsortieren.clicked.connect(self.einsortieren)
        self.k_sich_plus.clicked.connect(lambda: self.p_sicherung.insertRow(self.p_sicherung.rowCount()))
        self.k_uebernehmen.clicked.connect(self.eigenschaften_uebernehmen)
        self.neu_zeigen()

    # ------------------------------------------------------------------ Kern: Aktion ausführen
    def meldung(self, text, fehler=False):
        if self.stumm:
            self.letzte_meldung = text
            return
        (QMessageBox.warning if fehler else QMessageBox.information)(self, "Packplan", text)

    def aktion(self, name, **args):
        """packplan.ausfuehren mit Rückgängig; Fehler als Meldung, der Plan bleibt dann unverändert. True = übernommen."""
        try:
            neu = packplan.ausfuehren(self.plan, name, self.ware, self.lht_zeilen, self.einst, wer=self.wer, **args)
        except PlanFehler as e:
            self.meldung(str(e), fehler=True)
            return False
        self.zurueck.append(self.plan)
        self.vor.clear()
        self.plan = neu
        self.neu_zeigen()
        return True

    def rueckgaengig(self):
        if self.zurueck:
            self.vor.append(self.plan)
            self.plan = self.zurueck.pop()
            self.neu_zeigen()

    def wiederholen(self):
        if self.vor:
            self.zurueck.append(self.plan)
            self.plan = self.vor.pop()
            self.neu_zeigen()

    # ------------------------------------------------------------------ Anzeige
    def neu_zeigen(self):
        pos, werte = self.ware
        self.erg = packplan.rechnen(self.plan, pos, werte, self.lht_zeilen, self.einst)
        self.namen = packplan.ware_text(pos, werte)
        self._laden = True
        wahl = self.gewaehlt
        self.baum.clear()
        stueck = packplan.ware_stuecke(pos, werte)
        for nr, ps in enumerate(self.plan["packstuecke"], start=1):
            e = self.erg["je"][ps["id"]]
            a = e.get("aussen")
            text = f"{nr}: {ps['lht_id']}" + (f" · {' × '.join(_mm(x) for x in a)} mm" if a else "")
            if ps.get("sonderladung"):
                text += " · Sonderladung"
            if e.get("hand"):
                text += " · von Hand"
            it = QTreeWidgetItem([text, str(sum(int(x["stueck"]) for x in ps["inhalt"])),
                                  zahl_als_text(e["brutto"], 0)])
            it.setData(0, Qt.UserRole, dict(art="packstueck", pid=ps["id"]))
            konf = e["konflikte"] + list(e.get("konflikte_sonderladung") or ())
            if konf:
                it.setForeground(0, stil.farbe(ROT if e["konflikte"] else GELB))
                it.setToolTip(0, "\n".join(konf))
            for x in ps["inhalt"]:
                s = stueck.get(str(x["pos_id"])) or {}
                b = [y for y in ps["buendel"] if str(y["pos_id"]) == str(x["pos_id"])]
                t = f"{self.namen.get(str(x['pos_id']), x['pos_id'])} {s.get('artikel') or ''}"
                if b:
                    t += f" ({len(b)} Bündel)"
                k = QTreeWidgetItem([t, str(x["stueck"]), zahl_als_text((s.get("gewicht") or 0) * x["stueck"], 0)])
                k.setData(0, Qt.UserRole, dict(art="inhalt", pid=ps["id"], pos_id=str(x["pos_id"])))
                it.addChild(k)
            self.baum.addTopLevelItem(it)
            it.setExpanded(True)
            if ps["id"] == wahl:
                self.baum.setCurrentItem(it)
        if self.erg["offen"]:
            it = QTreeWidgetItem([f"⚠ Offen: {sum(self.erg['offen'].values())} Stück", "", ""])
            it.setForeground(0, stil.farbe(ROT))
            it.setData(0, Qt.UserRole, dict(art="offen"))
            for k_, n in self.erg["offen"].items():
                c = QTreeWidgetItem([self.namen.get(k_, k_), str(n), ""])
                c.setData(0, Qt.UserRole, dict(art="inhalt", pid=None, pos_id=k_))
                it.addChild(c)
            self.baum.addTopLevelItem(it)
            it.setExpanded(True)
        if self.baum.currentItem() is None and self.baum.topLevelItemCount():
            self.baum.setCurrentItem(self.baum.topLevelItem(0))
        self._laden = False
        # Bilanz
        self.bilanz.setRowCount(0)
        for k_, s, g, o in self.erg["bilanz"]:
            r = self.bilanz.rowCount()
            self.bilanz.insertRow(r)
            for c, w in enumerate((self.namen.get(k_, k_), s, g, o)):
                item = QTableWidgetItem(str(w))
                if c == 3 and o:
                    item.setForeground(stil.farbe(ROT))
                self.bilanz.setItem(r, c, item)
        # Kopf
        st = packplan.STATUS_TEXT.get(self.plan.get("status"), "")
        farbe = GRUEN if not (self.erg["offen"] or self.erg["fehler"] or self.erg["konflikte"]) else ROT
        txt = f"<b>{packplan.kurztext(self.plan, self.erg)}</b>"
        if self.erg["fehler"]:
            txt += "<br><span style='color:%s'>%s</span>" % (ROT, "; ".join(self.erg["fehler"][:3]))
        elif self.erg["konflikte"]:
            txt += f"<br><span style='color:{ROT}'>Konflikte auf {len(self.erg['konflikte'])} Packstück(en) – im Baum rot</span>"
        else:
            txt += f"<br><span style='color:{farbe}'>Alle Teile gepackt, Grenzen eingehalten ({st}).</span>"
        self.status.setText(txt)
        gesperrt = self.plan.get("status") == packplan.BESTAETIGT
        self.k_sperre.setText("Entsperren" if gesperrt else "Bestätigen und sperren")
        for b in (self.k_verschieben, self.k_neu, self.k_teilen, self.k_zusammen, self.k_weg, self.k_buendel,
                  self.k_einsortieren, self.k_uebernehmen, self.k_vorschlag):
            b.setEnabled(not gesperrt)
        self.k_einsortieren.setEnabled(not gesperrt and bool(self.erg["offen"]))
        self.k_zurueck.setEnabled(bool(self.zurueck))
        self.k_vor.setEnabled(bool(self.vor))
        self.protokoll.clear()
        for p in reversed(self.plan.get("protokoll") or ()):
            wer = f" {p['wer']}" if p.get("wer") else ""
            self.protokoll.addItem(f"{p['zeit'][11:16]}{wer}: {p['text']}")
        # Ansicht und Fracht
        self.packliste = packplan.als_packliste(self.plan, self.erg, pos, werte, self.lht_zeilen, self.einst)
        self.ansicht.setzen(self.packliste)
        self._fracht_zeigen()
        self._wahl()

    def _untergrenze(self):
        """Mindestens nötige Ladungsträger (Betriebsstandard) für die Ware; gemerkt, die Ware ändert sich hier nie."""
        if not hasattr(self, "_ug"):
            pos, werte = self.ware
            try:
                self._ug = packplan.untergrenze(pos, werte, self.lht_zeilen, self.std_id, self.einst)
            except Exception:           # noqa: BLE001 – nur Anzeige
                self._ug = None
        return self._ug

    def _fracht_zeigen(self):
        lht = packplan.lht_liste(self.plan, self.erg, self.lht_zeilen)
        n = len(self.plan["packstuecke"])
        teile = [f"{n} Packstücke", f"{zahl_als_text(self.erg['brutto'], 0)} kg brutto"]
        m = self._untergrenze()
        if m:                   # C-2026-012 F4 (Patrick 16.12.2026): „4 Paletten, mindestens 1 nötig“
            teile[0] = (f"{n} Packstücke, <span style='color:{GELB}'><b>mindestens {m} nötig</b></span>" if n > m
                        else f"{n} Packstücke, mindestens {m} nötig")
        ldm = sum(x.get("ldm") or 0 for x in lht)
        if ldm:
            teile.append(f"{zahl_als_text(ldm, 2)} ldm")
        txt = "<b>Fracht live</b><br>" + ", ".join(teile)
        if self.preis is not None and lht:
            try:
                p = self.preis(lht)
            except Exception:           # noqa: BLE001 – Anzeige; die Fracht rechnet der Rechner danach richtig
                p = None
            txt += f"<br>Fracht: <b>{zahl_als_text(p, 2)} €</b>" if p is not None else "<br>Fracht: kein Tarif"
        self.fracht.setText(txt)

    def _wahl(self):
        if self._laden:
            return
        it = self.baum.currentItem()
        d = (it.data(0, Qt.UserRole) if it else None) or {}
        self.gewaehlt = d.get("pid")
        ps = next((p for p in self.plan["packstuecke"] if p["id"] == self.gewaehlt), None)
        for w in (self.p_lht, self.p_brutto, self.p_sonder, self.p_bemerkung, self.p_sicherung, self.k_uebernehmen,
                  self.p_aussen_hand, self.p_brutto_hand, *self.p_aussen):
            w.setEnabled(ps is not None and self.plan.get("status") != packplan.BESTAETIGT)
        if ps is None:
            self.p_konflikte.setText("")
            return
        e = self.erg["je"][ps["id"]]
        self.p_lht.setCurrentIndex(max(0, self.p_lht.findData(ps["lht_id"])))
        hand = ps.get("hand") or {}
        a = e.get("aussen") or (None, None, None)
        for w, x in zip(self.p_aussen, a):
            w.setText(_mm(x) if x else "")
        self.p_aussen_hand.setChecked(bool(hand.get("aussen")))
        self.p_brutto.setText(zahl_als_text(e["brutto"], 1))
        self.p_brutto_hand.setChecked(bool(hand.get("brutto")))
        self.p_sonder.setChecked(bool(ps.get("sonderladung")))
        self.p_bemerkung.setText(ps.get("bemerkung") or "")
        self.p_sicherung.setRowCount(0)
        for s in ps.get("sicherung") or ():
            r = self.p_sicherung.rowCount()
            self.p_sicherung.insertRow(r)
            for c, w in enumerate((s["art"], s["anzahl"], s.get("preis_je"), s.get("kg_je"))):
                self.p_sicherung.setItem(r, c, QTableWidgetItem("" if w is None else zahl_als_text(w, 2)
                                                                if isinstance(w, float) else str(w)))
        konf = e["konflikte"] + list(e.get("konflikte_sonderladung") or ())
        self.p_konflikte.setText("".join(f"<span style='color:{ROT if e['konflikte'] else GELB}'>• {k}</span><br>"
                                         for k in konf) if konf else
                                 f"<span style='color:{GRUEN}'>Packstück in Ordnung</span>")
        i = self.ansicht.packstueck.findData(self.plan["packstuecke"].index(ps) + 1)
        if i >= 0:
            self.ansicht.packstueck.setCurrentIndex(i)

    # ------------------------------------------------------------------ Bedienung
    def eigenschaften_uebernehmen(self):
        """Werte rechts in den Plan (eine Aktion je geänderter Eigenschaft, jede geprüft)."""
        ps = next((p for p in self.plan["packstuecke"] if p["id"] == self.gewaehlt), None)
        if ps is None:
            return
        pid = ps["id"]
        lid = self.p_lht.currentData()
        if lid and lid != ps["lht_id"] and not self.aktion("ladungstraeger", pid=pid, lht_id=lid):
            return
        hand = (next(p for p in self.plan["packstuecke"] if p["id"] == pid).get("hand") or {})
        aussen = [_zahl(w.text()) for w in self.p_aussen]
        a_neu = aussen if self.p_aussen_hand.isChecked() else packplan.WEG
        b_neu = _zahl(self.p_brutto.text()) if self.p_brutto_hand.isChecked() else packplan.WEG
        if (a_neu != packplan.WEG and a_neu != hand.get("aussen")) or (a_neu == packplan.WEG and hand.get("aussen")) \
                or (b_neu != packplan.WEG and b_neu != hand.get("brutto")) or (b_neu == packplan.WEG and
                                                                                 hand.get("brutto")):
            if not self.aktion("hand_werte", pid=pid, aussen=a_neu, brutto=b_neu):
                return
        ps = next(p for p in self.plan["packstuecke"] if p["id"] == pid)
        bem = self.p_bemerkung.text().strip()
        if self.p_sonder.isChecked() != bool(ps.get("sonderladung")) or (bem != (ps.get("bemerkung") or "")):
            if not self.aktion("sonderladung", pid=pid, an=self.p_sonder.isChecked(), bemerkung=bem):
                return
        liste = []
        for r in range(self.p_sicherung.rowCount()):
            def zelle(c, r=r):
                it = self.p_sicherung.item(r, c)
                return it.text() if it else ""
            liste.append(dict(art=zelle(0), anzahl=_zahl(zelle(1)), preis_je=_zahl(zelle(2)), kg_je=_zahl(zelle(3))))
        ps = next(p for p in self.plan["packstuecke"] if p["id"] == pid)
        alt = [(s["art"], s["anzahl"], s.get("preis_je"), s.get("kg_je")) for s in ps.get("sicherung") or ()]
        neu = [(s["art"].strip(), int(s["anzahl"] or 0), s["preis_je"] or None, s["kg_je"] or None) for s in liste
               if s["art"].strip() and (s["anzahl"] or 0) > 0]
        if alt != neu:
            self.aktion("sicherung", pid=pid, liste=liste)

    def verschieben_dialog(self, pos_id=None, von=None, nach=None, stueck=None):
        """Menge einer Position verschieben. Mit allen Angaben (Tests, Ziehen mit stueck) ohne Rückfrage."""
        if pos_id is None:
            it = self.baum.currentItem()
            d = (it.data(0, Qt.UserRole) if it else None) or {}
            if d.get("art") != "inhalt":
                self.meldung("Bitte im Baum eine Position (Zeile unter einem Packstück oder bei Offen) wählen.")
                return False
            pos_id, von = d["pos_id"], d.get("pid")
        da = (packplan.menge(packplan.packstueck(self.plan, von), pos_id) if von else
              self.erg["offen"].get(str(pos_id), 0))
        lht_id = None
        if stueck is None or nach is None:
            dlg = QDialog(self)
            dlg.setWindowTitle("Verschieben")
            f = QFormLayout(dlg)
            menge = QSpinBox()
            menge.setRange(1, max(1, da))
            menge.setValue(da)
            ziel = QComboBox()
            for nr, ps in enumerate(self.plan["packstuecke"], start=1):
                if ps["id"] != von:
                    ziel.addItem(f"Packstück {nr} ({ps['lht_id']})", ps["id"])
            ziel.addItem("neues Packstück", ZIEL_NEU)
            if von:
                ziel.addItem("zu den offenen Teilen", ZIEL_OFFEN)
            if nach is not None:
                ziel.setCurrentIndex(max(0, ziel.findData(nach)))
            lht = QComboBox()
            for i in range(self.p_lht.count()):
                lht.addItem(self.p_lht.itemText(i), self.p_lht.itemData(i))
            if von:
                lht.setCurrentIndex(max(0, lht.findData(packplan.packstueck(self.plan, von)["lht_id"])))
            f.addRow(f"{self.namen.get(str(pos_id), pos_id)}: Stück (von {da})", menge)
            f.addRow("nach", ziel)
            f.addRow("Ladungsträger (neues Packstück)", lht)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.accepted.connect(dlg.accept)
            bb.rejected.connect(dlg.reject)
            f.addRow(bb)
            if dlg.exec() != QDialog.Accepted:
                return False
            stueck, nach, lht_id = menge.value(), ziel.currentData(), lht.currentData()
        nach_arg = None if nach == ZIEL_NEU else ("offen" if nach == ZIEL_OFFEN else nach)
        return self.aktion("verschieben", pos_id=pos_id, stueck=stueck, von=von, nach=nach_arg, lht_id=lht_id)

    def _neues_packstueck(self):
        lid = self.p_lht.currentData() or self.std_id
        if not self.stumm:
            from PySide6.QtWidgets import QInputDialog
            namen = [self.p_lht.itemText(i) for i in range(self.p_lht.count())]
            t, ok = QInputDialog.getItem(self, "Neues Packstück", "Ladungsträger", namen,
                                         max(0, self.p_lht.findData(lid)), False)
            if not ok:
                return
            lid = self.p_lht.itemData(namen.index(t))
        self.aktion("neues_packstueck", lht_id=lid)

    def _teilen(self):
        if not self.gewaehlt:
            return
        n = 2
        if not self.stumm:
            from PySide6.QtWidgets import QInputDialog
            n, ok = QInputDialog.getInt(self, "Packstück teilen", "Gleichmäßig auf wie viele Packstücke?", 2, 2, 50)
            if not ok:
                return
        self.aktion("teilen", pid=self.gewaehlt, anzahl=n)

    def _zusammen(self):
        if not self.gewaehlt:
            return
        andere = [(f"Packstück {nr} ({ps['lht_id']})", ps["id"]) for nr, ps in enumerate(self.plan["packstuecke"], 1)
                  if ps["id"] != self.gewaehlt]
        if not andere:
            return
        mit = andere[0][1]
        if not self.stumm:
            from PySide6.QtWidgets import QInputDialog
            t, ok = QInputDialog.getItem(self, "Zusammenführen", "Inhalt dieses Packstücks dazu nehmen",
                                         [a for a, _ in andere], 0, False)
            if not ok:
                return
            mit = dict(andere)[t]
        self.aktion("zusammenfuehren", pid=self.gewaehlt, mit=mit)

    def _buendel(self):
        it = self.baum.currentItem()
        d = (it.data(0, Qt.UserRole) if it else None) or {}
        if d.get("art") != "inhalt" or not d.get("pid"):
            self.meldung("Bitte eine Position in einem Packstück wählen.")
            return
        da = packplan.menge(packplan.packstueck(self.plan, d["pid"]), d["pos_id"])
        from PySide6.QtWidgets import QInputDialog
        je, ok = QInputDialog.getInt(self, "Bündel", f"Stück je Bündel (0 = keine Bündel; im Packstück {da})",
                                     min(da, 25), 0, da)
        if not ok:
            return
        u, ok = QInputDialog.getInt(self, "Bündel", "Umreifungen je Bündel", 2, 0, 20)
        if ok:
            self.aktion("buendel", pid=d["pid"], pos_id=d["pos_id"], stueck_je=je, umreifung=u)

    def einsortieren(self):
        """Offene Teile per Packkern auf neue Packstücke (bestehende bleiben unverändert)."""
        pos, werte = self.ware
        v = packplan.vorschlag_offen(self.plan, pos, werte, self.lht_zeilen, self.std_id, self.lg_id, self.einst)
        self.aktion("offen_einsortieren", vorschlag=v)

    def vorschlag_neu(self, ohne_frage=False):
        """Automatischen Vorschlag holen – nur nach Rückfrage (die Änderungen von Hand gehen verloren, Rückgängig
        bleibt möglich)."""
        if self.plan.get("status") != packplan.VORSCHLAG and not ohne_frage and not self.stumm:
            if not bausteine.entscheiden(self, "Vorschlag neu", "Den Packplan durch einen neuen automatischen Vorschlag "
                                         "ersetzen? Die Änderungen von Hand gehen verloren (Rückgängig bleibt möglich).", ja="Ersetzen", nein="Behalten", gefaehrlich=True):
                return False
        from . import paletten
        pos, werte = self.ware
        e = {k: v for k, v in self.einst.items() if k != "palette_hand"}
        neu = packplan.aus_packliste(paletten.packen(pos, werte, self.lht_zeilen, self.std_id, self.lg_id, e),
                                     pos, werte, e, self.lht_zeilen)
        neu["protokoll"] = list(self.plan.get("protokoll") or ()) + [dict(
            zeit=packplan._jetzt(), wer=self.wer, aktion="vorschlag", text="Automatischer Vorschlag übernommen")]
        self.zurueck.append(self.plan)
        self.vor.clear()
        self.plan = neu
        self.neu_zeigen()
        return True

    def _sperre(self):
        self.aktion("entsperren" if self.plan.get("status") == packplan.BESTAETIGT else "bestaetigen")

    def _ok(self):
        if self.erg and self.erg["fehler"]:
            self.meldung("Packplan ungültig: " + "; ".join(self.erg["fehler"][:3]), fehler=True)
            return
        if self.erg and self.erg["offen"] and not self.stumm:
            if not bausteine.entscheiden(self, "Packplan", f"{sum(self.erg['offen'].values())} Stück sind noch keinem "
                                         "Packstück zugeordnet. Die Fracht rechnet dann weiter automatisch, bis alles "
                                         "zugeordnet ist. Trotzdem übernehmen?", ja="Übernehmen", nein="Abbrechen"):
                return
        self.accept()


__all__ = ["PackplanDialog"]
