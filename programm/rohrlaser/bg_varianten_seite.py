"""Reiter „Fertigungsvarianten“ im Schweißbaugruppen-Editor (Patrick 01.12.2026, Paket 1; Rechnung in bg_prozess).

Vier Standardvarianten A–D (roh, mechanisch, Oberfläche, komplett) und eigene Varianten nebeneinander: Preis je
Baugruppe und für die Anzahl mit der vollen Angebotskalkulation, Abstand zu A, eigene Fertigung, Fremdleistung,
Einmalkosten, Kosten je Prozessgruppe und Status (geprüft / Richtwert / offen). Auf Knopfdruck der Preis je Baugruppe
bei 1, 5, 10, 25, 50 und 100 Stück (je Menge ein Mengenlauf wie eine Staffelstufe; es wird keine Staffel angelegt).
Die Auswahl einer Zeile ist nur Ansicht: erst „Für das Angebot übernehmen“ legt die Variante fest
(bg['variante']); „Alle Arbeitsgänge“ nimmt sie wieder zurück (Rechnung wie bisher).

Dazu Fertigungsfolge im Reiter Arbeitsgänge: Zeile nach oben/unten, Reihenfolge nach Prozessgruppen vorschlagen,
Widersprüche der Reihenfolge mit Grund.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QProgressDialog, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import bg_prozess, hilfe
from .stammdaten import zahl_als_text
from .stil import GELB_FLAECHE, GRUEN_FLAECHE

SPALTEN = ("Variante", "Enthält", "Preis je BG", "Gesamt", "zu A", "Eigene Fertigung", "Fremdleistung",
           "Einmal je BG", "Status", "Hinweis")


def _euro(w):
    return "–" if w is None else f"{zahl_als_text(w, 2)} €"


def _diff(x):
    if x.get("diff") is None:
        return "–"
    if x["id"] == "A":
        return "Basis"
    pct = f" ({'+' if x['diff_pct'] >= 0 else ''}{zahl_als_text(x['diff_pct'], 1)} %)" if x.get("diff_pct") is not None \
        else ""
    return f"{'+' if x['diff'] >= 0 else ''}{zahl_als_text(x['diff'], 2)} €{pct}"


def gruppen_text(x):
    """Kosten je Prozessgruppe (nur die mit Kosten) als Tooltip."""
    t = [f"{bg_prozess.TITEL[g]}: {_euro(w['eigen'] + w['fremd'])}"
         + (f" (davon fremd {_euro(w['fremd'])})" if w["fremd"] and w["eigen"] else "")
         for g, w in x["gruppen"].items() if abs(w["eigen"]) + abs(w["fremd"]) > 1e-9]
    return "Kosten je Prozessgruppe und Baugruppe (ohne Einzelteile):\n" + "\n".join(t) if t else ""


class VarianteDialog(QDialog):
    """Eigene Variante: Name, Mechanik, Oberfläche und einzelne Arbeitsgänge an/aus."""

    def __init__(self, parent, bg, v=None):
        super().__init__(parent)
        self.setWindowTitle("Eigene Fertigungsvariante")
        self.bg = bg
        v = v or dict(name="", mech=False, ob=False, an={})
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(v.get("name") or "")
        self.name.setPlaceholderText("z. B. geschweißt + gebohrt + extern verzinkt")
        self.mech = QCheckBox("Mechanische Bearbeitung")
        self.mech.setChecked(bool(v.get("mech")))
        self.ob = QCheckBox("Oberfläche (Vorbereitung und Beschichtung)")
        self.ob.setChecked(bool(v.get("ob")))
        form.addRow("Name", self.name)
        form.addRow("", self.mech)
        form.addRow("", self.ob)
        lay.addLayout(form)
        lay.addWidget(QLabel("Arbeitsgänge (Haken = enthalten; abweichend von der Gruppe einzeln wählbar):"))
        self.liste = QListWidget()
        self.an = dict(v.get("an") or {})
        for a in bg.get("arbeitsgaenge") or ():
            it = QListWidgetItem(f"{a.get('name') or 'Arbeitsgang'}  ·  {bg_prozess.TITEL[bg_prozess.gruppe(a)]}")
            it.setData(Qt.UserRole, a.get("id"))
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            self.liste.addItem(it)
        lay.addWidget(self.liste, 1)
        self._haken()
        self.mech.toggled.connect(self._schalter)
        self.ob.toggled.connect(self._schalter)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(520, 480)

    def _haken(self):
        v = self.wert(mit_an=True)
        ags = {a.get("id"): a for a in self.bg.get("arbeitsgaenge") or ()}
        for i in range(self.liste.count()):
            it = self.liste.item(i)
            it.setCheckState(Qt.Checked if bg_prozess.aktiv(ags[it.data(Qt.UserRole)], v) else Qt.Unchecked)

    def _schalter(self):
        self.an = {}            # neue Grundauswahl: Einzelwahl verwerfen
        self._haken()

    def wert(self, mit_an=False):
        """Variante aus den Eingaben; 'an' nur für Arbeitsgänge, die von der Regel der Gruppe abweichen."""
        v = dict(name=self.name.text().strip(), mech=self.mech.isChecked(), ob=self.ob.isChecked(), an=dict(self.an))
        if mit_an or not hasattr(self, "liste"):
            return v
        ags = {a.get("id"): a for a in self.bg.get("arbeitsgaenge") or ()}
        grund = dict(v, an={})
        an = {}
        for i in range(self.liste.count()):
            it = self.liste.item(i)
            aid = it.data(Qt.UserRole)
            drin = it.checkState() == Qt.Checked
            if drin != bg_prozess.aktiv(ags[aid], grund):
                an[aid] = drin
        v["an"] = an
        return v


class VariantenEditor:
    """Mixin für BaugruppeDialog: Reiter Fertigungsvarianten und Fertigungsfolge der Arbeitsgänge."""

    def _seite_varianten(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.var_info = QLabel()
        self.var_info.setWordWrap(True)
        self.var_info.setTextFormat(Qt.RichText)
        lay.addWidget(self.var_info)
        self.var_tab = QTableWidget(0, len(SPALTEN))
        self.var_tab.setHorizontalHeaderLabels(SPALTEN)
        self.var_tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.var_tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.var_tab.setSelectionMode(QAbstractItemView.SingleSelection)
        self.var_tab.verticalHeader().setVisible(False)
        self.var_tab.horizontalHeader().setSectionResizeMode(len(SPALTEN) - 1, QHeaderView.Stretch)
        for c, b in enumerate((200, 150, 85, 85, 120, 100, 95, 85, 110)):
            self.var_tab.setColumnWidth(c, b)
        self.var_tab.doubleClicked.connect(lambda *_: self.variante_bearbeiten())
        lay.addWidget(self.var_tab, 2)
        leiste = QHBoxLayout()
        knoepfe = (("Neu rechnen", "Alle Varianten mit den aktuellen Eingaben neu rechnen", self.varianten_rechnen),
                   ("Mengen 1–100 rechnen", "Preis je Baugruppe bei 1, 5, 10, 25, 50 und 100 Stück je Variante (je "
                    "Menge ein eigener Mengenlauf wie eine Staffelstufe; es wird keine Staffel angelegt)",
                    self.varianten_mengen),
                   ("Eigene Variante …", "Eigene Variante anlegen: Mechanik, Oberfläche und einzelne Arbeitsgänge",
                    self.variante_neu),
                   ("Bearbeiten …", "Markierte eigene Variante ändern", self.variante_bearbeiten),
                   ("Entfernen", "Markierte eigene Variante entfernen (A–D bleiben immer)", self.variante_weg),
                   ("Für das Angebot übernehmen", "Die markierte Variante gilt für Angebot, Staffeln und PDF; "
                    "Arbeitsgänge außerhalb der Variante werden nicht gerechnet (bleiben aber gespeichert)",
                    self.variante_uebernehmen),
                   ("Alle Arbeitsgänge", "Keine Variante: alle Arbeitsgänge rechnen wie bisher", self.variante_aus))
        self.var_knoepfe = {}
        for text, tipp, f in knoepfe:
            b = QPushButton(text)
            b.setToolTip(tipp)
            b.clicked.connect(lambda *_, f=f: f())
            leiste.addWidget(b)
            self.var_knoepfe[text] = b
        leiste.addStretch(1)
        lay.addLayout(leiste)
        self.var_mengen = QTableWidget(0, 0)
        self.var_mengen.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.var_mengen.verticalHeader().setVisible(False)
        self.var_mengen.setVisible(False)
        lay.addWidget(self.var_mengen, 1)
        lay.addWidget(hilfe.Hinweis(
            "Jede Variante rechnet auf einer eigenen Kopie aus denselben Daten: A roh (ohne mechanische Bearbeitung "
            "und Oberfläche), B mit mechanischer Bearbeitung, C mit Oberfläche, D komplett. Welche Arbeitsgänge "
            "dazugehören, folgt aus ihrer Prozessgruppe (Reiter Arbeitsgänge); Pflichtarbeiten wie Spritzer entfernen "
            "bleiben in jeder Variante. Ohne Oberfläche zählen auch die Oberflächen-Zusatzarbeiten der Einzelteile "
            "nicht. Die günstigste Variante wird nur markiert, wenn sie vollständig kalkulierbar ist.",
            schluessel="baugruppe_varianten"))
        if self.nur_lesen:
            for t in ("Eigene Variante …", "Bearbeiten …", "Entfernen", "Für das Angebot übernehmen", "Alle Arbeitsgänge"):
                self.var_knoepfe[t].setEnabled(False)
        self._var_erg = None
        return w

    # -------------------------------------------------------------- Rechnen
    def _var_daten(self):
        """(Positionen mit dieser Baugruppe zuletzt, Index, Kopf, Einstellungen, Schnittplan)."""
        p = self._position()
        positionen = self._positionen_neu(p)
        kopf, einst = self._kopf_wirksam()
        return positionen, len(positionen) - 1, kopf, einst, getattr(self.parent(), "ergebnis", None)

    def varianten_rechnen(self):
        """Vergleich A–D und eigene Varianten rechnen und anzeigen. Ergebnis: Liste aus bg_prozess.vergleich."""
        positionen, bi, kopf, einst, erg = self._var_daten()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._var_erg = bg_prozess.vergleich(positionen, bi, self.tabellen, self.saetze, self.k, kopf, erg, einst)
        finally:
            QApplication.restoreOverrideCursor()
        self._var_zeigen()
        return self._var_erg

    def _var_zeigen(self):
        vs = self._var_erg or []
        gew = self.bg.get("variante")
        n = self.anzahl.value()
        self.var_tab.setRowCount(len(vs))
        for r, x in enumerate(vs):
            name = x["name"] + ("  ✓ im Angebot" if x["id"] == gew else "")
            werte = (name, x["inhalt"], _euro(x["preis"]), _euro(x["gesamt"]), _diff(x), _euro(x["eigen"]),
                     _euro(x["fremd"]), _euro(x["einmal"]) if x["einmal"] else "",
                     x["status"] + (" · günstigste" if x["guenstigste"] else ""),
                     "; ".join(x["gruende"] + [y["text"] for y in x["reihenfolge"]]))
            for c, t in enumerate(werte):
                it = QTableWidgetItem(t)
                if c in (2, 3, 4, 5, 6, 7):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c in (2, 5, 6):
                    it.setToolTip(gruppen_text(x))
                if c == 9 and t:
                    it.setToolTip(t)
                if x["status"] == bg_prozess.OFFEN:
                    it.setBackground(QBrush(QColor(GELB_FLAECHE)))
                elif x["guenstigste"]:
                    it.setBackground(QBrush(QColor(GRUEN_FLAECHE)))
                if x["id"] == gew:
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                it.setData(Qt.UserRole, x["id"])
                self.var_tab.setItem(r, c, it)
        v = bg_prozess.gewaehlt(self.bg)
        ohne_preis = vs and all(x["preis"] is None for x in vs)
        self.var_info.setText(
            f"<b>Im Angebot:</b> {v['name'] if v else 'alle Arbeitsgänge (keine Variante gewählt)'} · Anzahl {n} Stk."
            + ("<br>Preise mit Einzelteilen nur, wenn der Editor aus einem Angebot geöffnet ist; hier nur die eigenen "
               "Leistungen der Baugruppe." if ohne_preis else ""))

    def varianten_mengen(self, mengen=bg_prozess.MENGEN):
        """Preis je Baugruppe bei 1–100 Stück je Variante (Mengenläufe). Ergebnis: {Variante: {Menge: Preis}}."""
        positionen, bi, kopf, einst, _ = self._var_daten()
        if kopf is None or self.k is None:
            QMessageBox.information(self, "Mengen", "Mengenpreise gibt es nur, wenn der Editor aus einem Angebot "
                                                     "geöffnet ist.")
            return {}
        if self._var_erg is None:
            self.varianten_rechnen()
        vids = [x["id"] for x in self._var_erg or ()]
        fort = QProgressDialog("Mengen je Variante rechnen …", "Abbrechen", 0, len(vids) * len(mengen), self)
        fort.setWindowModality(Qt.WindowModal)
        fort.setMinimumDuration(300)
        abbruch = []

        def schritt(i, gesamt):
            fort.setValue(i)
            QApplication.processEvents()
            if fort.wasCanceled():
                abbruch.append(True)
                raise KeyboardInterrupt

        try:
            out = bg_prozess.staffel(kopf, positionen, self.k, self.tabellen, einst, bi, vids, mengen, schritt)
        except KeyboardInterrupt:
            return {}
        finally:
            fort.close()
        namen = {x["id"]: x["name"] for x in self._var_erg or ()}
        t = self.var_mengen
        t.setVisible(True)
        t.setColumnCount(len(mengen) + 1)
        t.setHorizontalHeaderLabels(["Preis je Baugruppe bei"] + [f"{m} Stk." for m in mengen])
        t.setColumnWidth(0, 230)
        t.setRowCount(len(vids))
        for r, vid in enumerate(vids):
            t.setItem(r, 0, QTableWidgetItem(namen.get(vid, vid)))
            for c, m in enumerate(mengen, 1):
                it = QTableWidgetItem(_euro(out[vid].get(m)))
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                t.setItem(r, c, it)
        return out

    # -------------------------------------------------------------- Varianten pflegen
    def _var_markiert(self):
        r = self.var_tab.currentRow()
        it = self.var_tab.item(r, 0) if r >= 0 else None
        return it.data(Qt.UserRole) if it is not None else None

    def variante_neu(self, werte=None):
        """Eigene Variante anlegen (werte: dict ohne Dialog, für Tests). Ergebnis: Kennung oder None."""
        if werte is None:
            d = VarianteDialog(self, self.bg)
            if d.exec() != QDialog.Accepted:
                return None
            werte = d.wert()
        v = bg_prozess.neue_variante(self.bg, werte.get("name"), werte.get("mech"), werte.get("ob"), werte.get("an"))
        self.aktualisieren()
        self.varianten_rechnen()
        return v["id"]

    def variante_bearbeiten(self, vid=None, werte=None):
        vid = vid or self._var_markiert()
        if self.nur_lesen or not vid or vid in bg_prozess.STANDARD_IDS:
            return False
        v = next((x for x in self.bg.get("varianten") or () if x.get("id") == vid), None)
        if v is None:
            return False
        if werte is None:
            d = VarianteDialog(self, self.bg, v)
            if d.exec() != QDialog.Accepted:
                return False
            werte = d.wert()
        v.update(name=werte.get("name") or v["name"], mech=bool(werte.get("mech")), ob=bool(werte.get("ob")),
                 an=dict(werte.get("an") or {}))
        self.aktualisieren()
        self.varianten_rechnen()
        return True

    def variante_weg(self, vid=None):
        vid = vid or self._var_markiert()
        if not vid or not bg_prozess.variante_entfernen(self.bg, vid):
            return False
        self.aktualisieren()
        self.varianten_rechnen()
        return True

    def variante_uebernehmen(self, vid=None):
        """Markierte Variante für das Angebot festlegen (bewusste Übernahme)."""
        vid = vid or self._var_markiert()
        if not vid or bg_prozess.variante(self.bg, vid) is None:
            return False
        self.bg["variante"] = vid
        self.aktualisieren()
        bg_prozess.stand_merken(self.bg, self.varianten_rechnen())
        return True

    def variante_aus(self):
        if "variante" not in self.bg:
            return False
        self.bg.pop("variante")
        self.bg.pop("varianten_stand", None)
        self.aktualisieren()
        self.varianten_rechnen()
        return True

    # -------------------------------------------------------------- Fertigungsfolge (Reiter Arbeitsgänge)
    def _folge_leiste(self):
        leiste = QHBoxLayout()
        for text, tipp, f in (("▲ Nach oben", "Markierten Arbeitsgang in der Fertigungsfolge eins nach vorn",
                               lambda: self.ag_schieben(-1)),
                              ("▼ Nach unten", "Markierten Arbeitsgang eins nach hinten", lambda: self.ag_schieben(1)),
                              ("Reihenfolge vorschlagen", "Arbeitsgänge nach Prozessgruppen ordnen: Schweißen, "
                               "Nachbearbeitung, Mechanik, Oberflächenvorbereitung, Oberfläche, Prüfung, Abschluss",
                               self.ag_reihenfolge),
                              ("Details …", "Markierten Arbeitsgang im Detail: Rechenweg, Maschine und Personal, "
                               "Aufspannungen, Mindestbetrag, Transport, Maskieren, Preisstand, intern/extern",
                               self.ag_details)):
            b = QPushButton(text)
            b.setToolTip(tipp)
            b.setEnabled(not self.nur_lesen)
            b.clicked.connect(lambda *_, f=f: f())
            leiste.addWidget(b)
        self.folge_info = QLabel()
        self.folge_info.setWordWrap(True)
        leiste.addWidget(self.folge_info, 1)
        return leiste

    def ag_schieben(self, schritt, zeile=None):
        ags = self.bg["arbeitsgaenge"]
        r = zeile if zeile is not None else (self.ag_tab.markierte() or [None])[0]
        if r is None or not 0 <= r + schritt < len(ags):
            return False
        ags[r], ags[r + schritt] = ags[r + schritt], ags[r]
        self.ag_tab.aufbauen()
        self.ag_tab.selectRow(r + schritt)
        self.aktualisieren()
        return True

    def ag_details(self, zeile=None, werte=None):
        """Arbeitsgang im Detail (bg_ag_detail). werte: Ergebnis ohne Dialog (Tests). Ergebnis: True bei Änderung."""
        from .bg_ag_detail import ArbeitsgangDetail
        r = zeile if zeile is not None else (self.ag_tab.markierte() or [None])[0]
        ags = self.bg["arbeitsgaenge"]
        if r is None or not 0 <= r < len(ags):
            return False
        ag = ags[r]
        z = next((x for x in (self.erg or {}).get("zeilen", ()) if x["art"] == "Arbeitsgang" and x["id"] == ag.get("id")),
                 None)
        rechenweg = ((z or {}).get("werte") or {}).get("rechenweg") or ""
        if z is None and ag.get("id") in ((self.erg or {}).get("inaktiv") or ()):
            rechenweg = f"nicht in {(self.erg or {}).get('variante')} (wird nicht gerechnet)"
        if werte is None:
            d = ArbeitsgangDetail(self, ag, self.saetze, rechenweg, self.make_or_buy, self.nur_lesen,
                                  auto=self.ag_automatik, zusatz=self._zusatz_namen())
            if d.exec() != QDialog.Accepted:
                return False
            werte = d.ergebnis()
        ags[r] = werte
        self.ag_tab.aufbauen()
        self.aktualisieren()
        return True

    def ag_automatik(self, ag):
        """Automatischer Vorschlag (bg_auto.berechnen) für einen (geänderten) Arbeitsgang dieser Baugruppe."""
        from . import bg_auto
        return bg_auto.berechnen(ag, self.daten(), self.tabellen, self.saetze, self.mengen)

    def _zusatz_namen(self):
        return sorted({str(z["name"]) for z in (self.tabellen or {}).get("zusatzarbeiten") or ()
                       if z.get("name") and z.get("aktiv", "ja") != "nein" and z.get("art") not in ("€/h", "s/Stück")})

    def make_or_buy(self, ag):
        """Intern gegen extern für einen (geänderten) Arbeitsgang mit den Eingaben des Fensters."""
        bg = self.daten()
        bg["arbeitsgaenge"] = [ag if a.get("id") == ag.get("id") else a for a in bg["arbeitsgaenge"]]
        return bg_prozess.make_or_buy(self._position(bg), ag.get("id"), self.tabellen, self.saetze, self.mengen,
                                      self.anzahl.value())

    def ag_reihenfolge(self):
        neu = bg_prozess.reihenfolge_vorschlag(self.bg)
        if [a.get("id") for a in neu] == [a.get("id") for a in self.bg["arbeitsgaenge"]]:
            return False
        self.bg["arbeitsgaenge"][:] = neu
        self.ag_tab.aufbauen()
        self.aktualisieren()
        return True

    def _folge_zeigen(self):
        if getattr(self, "folge_info", None) is None:
            return
        w = (self.erg or {}).get("reihenfolge") or []
        self.folge_info.setText("Reihenfolge: " + ("; ".join(w) if w else "keine Widersprüche"))
        self.folge_info.setStyleSheet(f"background: {GELB_FLAECHE};" if w else "")
