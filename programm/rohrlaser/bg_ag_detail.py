"""Arbeitsgang im Detail (Schweißbaugruppe, Patrick 01.12.2026, Pakete 2 und 3): alle Angaben eines Arbeitsgangs,
die in der Tabelle keinen Platz haben, dazu der Rechenweg und der Vergleich intern gegen extern.

  Einordnung       Prozessgruppe, Zeitpunkt (mechanische Bearbeitung vor/nach dem Schweißen), Anforderung
  Maschine/Person  Personalsatz und Bedienanteil (nur, wenn der Maschinensatz den Bediener nicht enthält),
                   Aufspannungen × Zeit je Aufspannung, Prüf-/Messzeit, Werkzeug/Verbrauch je Stück
  Fremd/Oberfläche Mindestbetrag je Los (Untergrenze), Transport/Handling je Los, Maskierstellen × € je Stelle
  Preisstand       Herkunft (Richtwert, Angebot, Ist-Wert, von Hand), Lieferant, Datum, gültig bis, Lieferzeit
  Alternative      die andere Ausführung (intern bzw. extern) mit eigenen Werten; Vergleich und bewusstes Tauschen
  Automatik        (oben) automatischer Wert mit Rechenweg (bg_auto), Werte von Hand (z. B. aus einem Angebot)
                   überschreiben ihn; „Auf automatisch zurücksetzen“ leert sie wieder
Leere Felder rechnen wie bisher (nichts wird erfunden). Rechnung: baugruppe.arbeitsgang_rechnen/rechnen.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from . import baugruppe, bg_auto, bg_prozess
from .stammdaten import zahl_als_text, zahl_aus_text

# (Schlüssel, Titel, Art 'zahl'|'text'|'satz'|'quelle', Tipp)
EINORDNUNG = (("anforderung", "Anforderung", "text", "Toleranz, Oberflächengüte, Passung (Kostentreiber, Angabe)"),)
MASCHINE = (("personal_satz_id", "Personalsatz", "satz", "nur, wenn der Stundensatz des Arbeitsgangs den Bediener "
             "nicht enthält (sonst doppelt)"),
            ("bedien_pct", "Bedienanteil [%]", "zahl", "Anteil der Laufzeit mit Bediener (leer = 100 %); Rüsten "
             "immer mit vollem Personalsatz"),
            ("aufspannungen", "Aufspannungen je Stück", "zahl", "Anzahl Aufspannungen bzw. Umspannen"),
            ("spann_min", "Zeit je Aufspannung [min]", "zahl", "Spannen, Ausrichten, Nullpunkt"),
            ("pruef_min", "Prüf-/Messzeit je Stück [min]", "zahl", "Messen, Erstteilkontrolle anteilig"),
            ("werkzeug_eur", "Werkzeug/Verbrauch je Stück [€]", "zahl", "Werkzeugverschleiß, Verbrauchsmaterial"))
FREMD = (("mindestbetrag", "Mindestbetrag je Los [€]", "zahl", "Untergrenze: max(Mindestbetrag, Mengenpreis) – nie "
          "zusätzlich zum vollen Mengenpreis"),
         ("transport_eur", "Transport/Handling je Los [€]", "zahl", "wenn nicht im Lieferantenpreis enthalten"),
         ("maskier_stk", "Maskierstellen je Stück", "zahl", "Gewinde, Passflächen, Dichtflächen abdecken"),
         ("maskier_eur", "€ je Maskierstelle", "zahl", ""))
# Automatik (01.12.2026): Werte von Hand überschreiben den automatischen Wert; Eingaben, die die Automatik braucht
HAND = (("zeit_min", "Zeit je Einheit von Hand [min]", "zahl", "leer = automatisch"),
        ("ruest_min", "Rüstzeit von Hand [min]", "zahl", "leer = automatisch"),
        ("kosten_einheit", "Preis je Einheit von Hand [€]", "zahl", "z. B. aus dem Lieferantenangebot; leer = automatisch"),
        ("einmal_eur", "Einmalbetrag von Hand [€]", "zahl", "Pauschale, Programm, Gestell; leer = automatisch"))
AUTO_EINGABE = (("zusatz", "Zusatzarbeit (Preis je Stück)", "zusatz", "Bohren, Gewinde, Senken: Preis je Stück aus den "
                 "Stammdaten Zusatzarbeiten × Anzahl (Menge)"),
                ("flaeche_cm2", "Fräsfläche [cm²]", "zahl", "Planfräsen: Länge × Breite der Fläche"),
                ("abtrag_mm", "Abtrag [mm]", "zahl", "leer = Aufmaß Fräsen aus den Dreh-/Frästeil-Einstellungen"))
STAND = (("preis_quelle", "Herkunft", "quelle", "Richtwert bleibt Richtwert, bis er bestätigt ist"),
         ("lieferant", "Lieferant", "text", ""),
         ("angebot_nr", "Angebotsnummer des Lieferanten", "text", ""),
         ("preis_datum", "Preis vom (TT.MM.JJJJ)", "text", ""),
         ("preis_gueltig_bis", "gültig bis (TT.MM.JJJJ)", "text", "abgelaufene Preise werden gemeldet"),
         ("lieferzeit_tage", "Lieferzeit/Durchlauf [Tage]", "zahl", ""))
ALTERNATIVE = (("satz_id", "Stundensatz", "satz", ""), ("zeit_min", "Zeit je Einheit [min]", "zahl", ""),
               ("ruest_min", "Rüstzeit [min]", "zahl", ""), ("kosten_einheit", "Kosten je Einheit [€]", "zahl", ""),
               ("einmal_eur", "Einmalbetrag [€]", "zahl", "")) + FREMD[:2] + STAND


def _zahl_text(w):
    return zahl_als_text(w) if isinstance(w, (int, float)) and not isinstance(w, bool) else ""


class ArbeitsgangDetail(QDialog):
    """Ändert ag (dict) erst mit OK; Ergebnis über self.ergebnis()."""

    def __init__(self, parent, ag, saetze, rechenweg="", vergleich=None, nur_lesen=False, auto=None, zusatz=()):
        super().__init__(parent)
        self.setWindowTitle(f"Arbeitsgang: {ag.get('name') or 'Arbeitsgang'}")
        self.ag, self.saetze, self.vergleich_fn = dict(ag), saetze, vergleich
        self.auto_fn = auto if callable(auto) else (lambda _ag, a=auto: a)
        self.zusatz_namen = list(zusatz or ())
        self.felder, self.alt_felder = {}, {}
        lay = QVBoxLayout(self)
        rw = QLabel(f"<b>Rechenweg:</b> {rechenweg or '–'}")
        rw.setWordWrap(True)
        rw.setTextFormat(Qt.RichText)
        lay.addWidget(rw)
        innen = QWidget()
        il = QVBoxLayout(innen)
        box = QGroupBox("Automatik und Werte von Hand")
        f = QFormLayout(box)
        self.auto_text = QLabel()
        self.auto_text.setWordWrap(True)
        self.auto_text.setTextFormat(Qt.RichText)
        f.addRow(self.auto_text)
        self._felder(f, HAND + AUTO_EINGABE, self.ag, self.felder)
        a = bg_auto.art(self.ag)                     # Eingaben der Automatik nur, wo sie gebraucht werden
        for n, sichtbar in (("zusatz", a in (bg_auto.ZUSATZ, bg_auto.FRAESEN)),
                            ("flaeche_cm2", a == bg_auto.FRAESEN), ("abtrag_mm", a == bg_auto.FRAESEN)):
            f.setRowVisible(self.felder[n][0], sichtbar)
        self.auto_knopf = QPushButton("Auf automatisch zurücksetzen")
        self.auto_knopf.setToolTip("Zeit, Rüstzeit, Preis, Einmalbetrag und Preisstand von Hand leeren")
        self.auto_knopf.clicked.connect(self.auf_automatisch)
        f.addRow(self.auto_knopf)
        for n in ("zeit_min", "ruest_min", "kosten_einheit", "einmal_eur", "zusatz", "flaeche_cm2", "abtrag_mm"):
            w = self.felder[n][0]
            (w.currentIndexChanged if isinstance(w, QComboBox) else w.textChanged).connect(self.auto_zeigen)
        il.addWidget(box)
        box = QGroupBox("Einordnung")
        f = QFormLayout(box)
        self.gruppe = QComboBox()
        self.gruppe.addItem(f"automatisch ({bg_prozess.TITEL[bg_prozess.gruppe_auto(ag)]})", None)
        for g, t, _ in bg_prozess.GRUPPEN:
            self.gruppe.addItem(t, g)
        self.gruppe.setCurrentIndex(max(0, self.gruppe.findData(ag.get("gruppe"))))
        f.addRow("Prozessgruppe", self.gruppe)
        self.zeitpunkt = QComboBox()
        for t in bg_prozess.ZEITPUNKTE:
            self.zeitpunkt.addItem(t, t)
        self.zeitpunkt.setCurrentIndex(max(0, self.zeitpunkt.findData(ag.get("zeitpunkt"))))
        self.zeitpunkt.setToolTip("Mechanische Bearbeitung: vor dem Schweißen gehört sie als Zusatzarbeit an das "
                                  "Einzelteil (sonst doppelt), an der Baugruppe nur nach dem Schweißen")
        f.addRow("Zeitpunkt", self.zeitpunkt)
        self.nur_ob = QCheckBox("nur in Varianten mit Oberfläche")
        self.nur_ob.setChecked(bool(ag.get("nur_oberflaeche")))
        f.addRow("", self.nur_ob)
        self.ok_folge = QCheckBox("Reihenfolge bewusst so (keine Meldung)")
        self.ok_folge.setChecked(bool(ag.get("reihenfolge_ok")))
        f.addRow("", self.ok_folge)
        self._felder(f, EINORDNUNG, self.ag, self.felder)
        il.addWidget(box)
        for titel, felder in (("Maschine und Personal (intern)", MASCHINE), ("Fremdleistung und Oberfläche", FREMD),
                              ("Preisstand", STAND)):
            box = QGroupBox(titel)
            self._felder(QFormLayout(box), felder, self.ag, self.felder)
            il.addWidget(box)
        alt = self.ag.get("alternative") or {}
        box = QGroupBox("Alternative Ausführung (Make-or-Buy)")
        f = QFormLayout(box)
        self.alt_an = QCheckBox("Alternative erfassen")
        self.alt_an.setChecked(bool(alt))
        f.addRow("", self.alt_an)
        self.alt_fremd = QCheckBox("Alternative ist Fremdleistung (extern)")
        self.alt_fremd.setChecked(bool(alt.get("fremd")) if alt else not ag.get("fremd"))
        f.addRow("", self.alt_fremd)
        self._felder(f, ALTERNATIVE, alt, self.alt_felder)
        knopf = QHBoxLayout()
        self.vergleich_knopf = QPushButton("Intern / extern vergleichen")
        self.vergleich_knopf.clicked.connect(self.vergleichen)
        self.tausch_knopf = QPushButton("Alternative übernehmen (tauschen)")
        self.tausch_knopf.setToolTip("Die Alternative wird die gerechnete Ausführung, die bisherige die Alternative")
        self.tausch_knopf.clicked.connect(self.tauschen)
        knopf.addWidget(self.vergleich_knopf)
        knopf.addWidget(self.tausch_knopf)
        f.addRow(knopf)
        self.vergleich_text = QLabel()
        self.vergleich_text.setWordWrap(True)
        self.vergleich_text.setTextFormat(Qt.RichText)
        f.addRow(self.vergleich_text)
        il.addWidget(box)
        rolle = QScrollArea()
        rolle.setWidgetResizable(True)
        rolle.setWidget(innen)
        lay.addWidget(rolle, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.Ok).setEnabled(not nur_lesen)
        lay.addWidget(bb)
        self.getauscht = False
        self.auto_zeigen()
        self.resize(620, 760)

    def _felder(self, form, felder, quelle, ziel):
        for n, titel, art, tipp in felder:
            if art in ("satz", "quelle", "zusatz"):
                w = QComboBox()
                w.addItem("automatisch nach Name" if art == "zusatz" else "", None)
                liste = {"satz": sorted(self.saetze), "quelle": baugruppe.PREIS_QUELLEN,
                         "zusatz": self.zusatz_namen}[art]
                for x in liste:
                    w.addItem(f"{x} ({zahl_als_text(self.saetze[x])} €/h)" if art == "satz" else x, x)
                if art == "zusatz" and quelle.get(n) and w.findData(quelle.get(n)) < 0:
                    w.addItem(str(quelle[n]), quelle[n])
                w.setCurrentIndex(max(0, w.findData(quelle.get(n))))
            else:
                w = QLineEdit(_zahl_text(quelle.get(n)) if art == "zahl" else str(quelle.get(n) or ""))
            w.setToolTip(tipp)
            ziel[n] = (w, art)
            form.addRow(titel, w)

    @staticmethod
    def _werte(felder):
        out = {}
        for n, (w, art) in felder.items():
            if isinstance(w, QComboBox):
                out[n] = w.currentData()
            elif art == "zahl":
                out[n] = zahl_aus_text(w.text()) if w.text().strip() else None
            else:
                out[n] = w.text().strip() or None
        return out

    def ergebnis(self):
        """Arbeitsgang mit den Eingaben (leere Felder entfernt)."""
        ag = dict(self.ag)
        ag.update(self._werte(self.felder))
        ag.update(gruppe=self.gruppe.currentData(), nur_oberflaeche=self.nur_ob.isChecked() or None,
                  reihenfolge_ok=self.ok_folge.isChecked() or None,
                  zeitpunkt=self.zeitpunkt.currentData() if bg_prozess.gruppe(dict(ag, gruppe=self.gruppe.currentData()))
                  == bg_prozess.MECHANIK else None)
        if self.alt_an.isChecked():
            alt = {k: x for k, x in self._werte(self.alt_felder).items() if x is not None}
            alt["fremd"] = self.alt_fremd.isChecked() or None
            ag["alternative"] = {k: x for k, x in alt.items() if x is not None} or {"fremd": None}
        else:
            ag.pop("alternative", None)
        return {k: x for k, x in ag.items() if x is not None}

    def auto_zeigen(self, *_):
        """Automatischen Wert und was gerade gilt anzeigen (rechnet mit den Eingaben des Fensters)."""
        ag = self.ergebnis()
        a = self.auto_fn(ag)
        if a is None:
            self.auto_text.setText("Für diesen Arbeitsgang gibt es keine Automatik: Zeit bzw. Preis von Hand eintragen.")
            self.auto_knopf.setEnabled(False)
            return a
        hand = bg_auto.von_hand(ag)
        auto = a["text"] or (f"<span style='color:#D0021B'>{a['fehlt']}</span>" if a["fehlt"] else "–")
        stand = baugruppe.preis_stand_text(ag)
        self.auto_text.setText(f"<b>Automatisch:</b> {auto}<br><b>Es gilt:</b> "
                               + (f"von Hand{' (' + stand + ')' if stand else ''}" if hand else "automatisch"))
        self.auto_knopf.setEnabled(hand)
        return a

    def auf_automatisch(self):
        for n in bg_auto.AUTO_FELDER + ("preis_quelle", "lieferant", "angebot_nr", "preis_datum", "preis_gueltig_bis"):
            w, art = self.felder[n]
            if isinstance(w, QComboBox):
                w.setCurrentIndex(0)
            else:
                w.setText("")
        self.auto_zeigen()

    def vergleichen(self):
        """Intern gegen extern als kleine Tabelle (vergleich(ag) -> bg_prozess.make_or_buy)."""
        if self.vergleich_fn is None:
            return []
        v = self.vergleich_fn(self.ergebnis())
        if not v:
            self.vergleich_text.setText("Keine Alternative erfasst.")
            return v
        e = lambda w: f"{zahl_als_text(w, 2)} €"      # noqa: E731
        kopf = "".join(f"<th>{x['art']} ({x['ausfuehrung']})</th>" for x in v)
        zeilen = [("Rüst-/Einmalkosten je Auftrag", [e(x["einmal"]) for x in v]),
                  ("davon Mindestbetrag-Aufstockung", [e(x["mindest_auf"]) for x in v]),
                  ("davon Transport/Handling", [e(x["transport"]) for x in v]),
                  ("Stückkosten je BG", [e(x["stueck"]) for x in v]),
                  ("Kosten je BG gesamt", [e(x["je_bg"]) for x in v]),
                  ("Loskosten (Anzahl)", [e(x["los"]) for x in v]),
                  ("Lieferzeit", [f"{_zahl_text(x['lieferzeit'])} Tage" if x["lieferzeit"] else "–" for x in v]),
                  ("Preisstand", [x["stand"] or "–" for x in v]),
                  ("Fehlt", ["; ".join(x["fehlt"]) or "–" for x in v])]
        html = "".join(f"<tr><td>{t}</td>" + "".join(f"<td align=right>{w}</td>" for w in ws) + "</tr>" for t, ws in zeilen)
        g = next((x for x in v if x["guenstiger"]), None)
        self.vergleich_text.setText(
            f"<table cellspacing=0 cellpadding=3 border=1><tr><th></th>{kopf}</tr>{html}</table>"
            + (f"<p>Rechnerisch günstiger: <b>{g['art']} ({g['ausfuehrung']})</b>. Lieferzeit, Kapazität, Qualität und "
               "Prüfpflichten bitte selbst abwägen – die Entscheidung bleibt bei Ihnen.</p>" if g else
               "<p>Kein rechnerischer Vorteil markiert (gleich oder Werte fehlen).</p>"))
        return v

    def tauschen(self):
        neu = bg_prozess.tauschen(self.ergebnis())
        if neu is None:
            return False
        self.ag = neu
        for n, (w, art) in self.felder.items():
            if isinstance(w, QComboBox):
                w.setCurrentIndex(max(0, w.findData(neu.get(n))))
            else:
                w.setText(_zahl_text(neu.get(n)) if art == "zahl" else str(neu.get(n) or ""))
        alt = neu.get("alternative") or {}
        self.alt_fremd.setChecked(bool(alt.get("fremd")))
        for n, (w, art) in self.alt_felder.items():
            if isinstance(w, QComboBox):
                w.setCurrentIndex(max(0, w.findData(alt.get(n))))
            else:
                w.setText(_zahl_text(alt.get(n)) if art == "zahl" else str(alt.get(n) or ""))
        self.getauscht = True
        self.vergleichen()
        return True
