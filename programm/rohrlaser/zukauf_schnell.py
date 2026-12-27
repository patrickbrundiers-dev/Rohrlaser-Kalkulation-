"""Schnellanlage von Zukaufartikeln aus dem Angebot (z. B. 20 Bleche für einen Rahmen): Bezeichnung, Kategorie,
Lieferant, EK je Stück, Aufschlag und Menge je Teil bzw. je Satz in einem kurzen Formular.

Seit 12.11.2026 (Konzept „Zukaufartikel direkt in der Position“, F5 a) gehört der Artikel nur zur Position (freier
Eintrag, zukauf.frei_eintrag): Lieferant und EK sind dann freiwillig (EK leer = EK fehlt), der Aufschlag gilt für
diese Position. Mit dem Häkchen „auch im Artikelstamm speichern“ (Vorgabe aus) wird er wie bisher wie im Reiter
Zukaufartikel gespeichert (Einheit Stück, Preiseinheit 1, ein Lieferant, Pflicht Lieferant und EK) und kann dort
später ergänzt werden. Bei Kategorie Blechteile (oder 'Blech' in der Bezeichnung) ist der Lieferant
zukauf.BLECH_LIEFERANT vorbelegt. Ein leerer Aufschlag nimmt die Regel der Kategorie bzw. den Standard.
Art Rundstahl bzw. Vierkantstahl (Vollmaterial, vollmaterial.py): statt des EK Ø bzw. Kante, Länge, Werkstoff und
Preis je kg (leer = Tonnenpreis); die Position bekommt Werkstoff, Länge, Gewicht und die Zusatzarbeit Sägen."""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout)

from . import design
from . import ek_anzeige, vollmaterial, zukauf
from .stammdaten import zahl_als_text, zahl_aus_text
from . import geister  # noqa: E402

HERKUNFT = "Schnellanlage"


def _zahl(text, titel, leer_erlaubt=True):
    t = (text or "").strip()
    if not t:
        if leer_erlaubt:
            return None
        raise ValueError(f"Bitte {titel} eingeben.")
    try:
        w = zahl_aus_text(t)
    except ValueError:
        raise ValueError(f"{titel}: '{t}' ist keine Zahl.")
    if w < 0:
        raise ValueError(f"{titel} darf nicht negativ sein.")
    return w


def artikel_werte(bezeichnung, artikelnr, kategorie, lieferant, ek, aufschlag):
    """(Artikel, [Einkauf]) für db.zukauf_speichern; aufschlag None = Regel der Kategorie."""
    werte = dict(artikelnr=artikelnr or None, bezeichnung=bezeichnung, kategorie=kategorie or None, einheit="Stück",
                 status="aktiv", herkunft=HERKUNFT,
                 aufschlag_quelle=zukauf.KATEGORIE if aufschlag is None else zukauf.INDIVIDUELL,
                 aufschlag_methode=None if aufschlag is None else zukauf.PROZENT, aufschlag_wert=aufschlag)
    return werte, [dict(lieferant=lieferant, bevorzugt="ja", preiseinheit=1, preise=[dict(ab=1, preis=ek)])]


class SchnellDialog(QDialog):
    """Neue Zukaufartikel nacheinander anlegen. ergebnis: [{artikel_id (None = nur in der Position), eintrag (freier
    Eintrag mit Preisstand, nur ohne Stamm), bezeichnung, artikelnr, menge, je, position}] der angelegten Artikel. ganz: Menge nur ganzzahlig (eigene Positionen im Angebot); hinweis: Text unter dem Formular,
    der sagt, worauf sich die Menge bezieht; ohne_je: nur Stückzahl, ohne Wahl je Teil/je Satz; blech: Kategorie
    Blechteile vorbelegt."""

    def __init__(self, parent, db, satz=False, ganz=False, hinweis="", ohne_je=False, blech=True):
        super().__init__(parent)
        self.db, self.ganz = db, ganz
        self.ergebnis = []
        self._lief_von_hand = False
        self.setWindowTitle("Neuer Zukaufartikel")
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.bezeichnung = QLineEdit()
        self.bezeichnung.setPlaceholderText("z. B. Blech Lasche 80x40x5")
        self.artikelnr = QLineEdit()
        self.artikelnr.setPlaceholderText("optional")
        self.kategorie = QComboBox()
        kat = [n for n, z in db.zukauf_kategorien().items() if (z.get("aktiv") or "ja") == "ja"]
        self.kategorie.addItems([""] + kat)
        if blech and "Blechteile" in kat:
            self.kategorie.setCurrentText("Blechteile")
        self.lieferant = QComboBox()
        self.lieferant.setEditable(True)
        self.lieferant.addItems(sorted(z["name"] for z in db.zeilen("zukauf_lieferanten") if z.get("name")))
        self.lieferant.lineEdit().textEdited.connect(self._lief_gesetzt)
        self.ek = QLineEdit()
        self.ek.setPlaceholderText("€ je Stück")
        # Vollmaterial: Art, Ø bzw. Kante, Länge, Werkstoff, Preis je kg (EK = Gewicht × €/kg)
        self.art = QComboBox()
        self.art.addItem("Zukaufartikel", "")
        for f in vollmaterial.FORMEN:
            self.art.addItem(f + " (Vollmaterial)", f)
        self.v_abm, self.v_laenge, self.v_kg = QLineEdit(), QLineEdit(), QLineEdit()
        self.v_abm.setPlaceholderText("mm")
        self.v_laenge.setPlaceholderText("Zuschnittlänge in mm")
        self.v_kg.setPlaceholderText("leer = Tonnenpreis des Werkstoffs")
        self.werkstoffe = {z["werkstoff_id"]: z for z in db.zeilen("werkstoffe") if z.get("werkstoff_id")}
        self.v_werkstoff = QComboBox()
        self.v_werkstoff.setEditable(True)
        self.v_werkstoff.addItems([""] + sorted(self.werkstoffe))
        self.aufschlag = QLineEdit()
        self.aufschlag.setPlaceholderText("leer = Aufschlag der Kategorie bzw. Standard")
        self.menge = QLineEdit("1")
        self.je = QComboBox()
        self.je.addItem("je Teil", zukauf.JE_TEIL)
        self.je.addItem("je Satz", zukauf.JE_SATZ)
        self.je.setCurrentIndex(1 if satz else 0)
        self.je.setToolTip("je Satz: die Menge gilt je Satz (z. B. 20 Bleche je Rahmen); Sätze = Stückzahl / "
                           "Stück je Satz der Position")
        menge = QHBoxLayout()
        menge.addWidget(self.menge, 1)
        menge.addWidget(self.je)
        form.addRow("Art", self.art)
        form.addRow("Bezeichnung *", self.bezeichnung)
        form.addRow("Artikelnummer", self.artikelnr)
        form.addRow("Kategorie", self.kategorie)
        form.addRow("Lieferant *", self.lieferant)
        form.addRow("EK je Stück [€] *", self.ek)
        form.addRow("Ø bzw. Kante [mm] *", self.v_abm)
        form.addRow("Länge [mm] *", self.v_laenge)
        form.addRow("Werkstoff *", self.v_werkstoff)
        form.addRow("Preis [€/kg]", self.v_kg)
        self.form = form
        form.setRowVisible(self.art, not blech)
        form.addRow("Aufschlag [%]", self.aufschlag)
        form.addRow("Stückzahl" if ohne_je else "Menge", menge)
        geister.sichtbar(self.je, not ohne_je)     # nie eigenes Fenster (Supportpaket 27.11.2026)
        self.stamm = QCheckBox("auch im Artikelstamm speichern")
        self.stamm.setToolTip("Aus (Vorgabe): der Artikel gehört nur zu dieser Position und wird mit dem Angebot "
                              "gespeichert. An: zusätzlich im Artikelstamm anlegen (dann Lieferant und EK Pflicht).")
        self.stamm.toggled.connect(lambda _: self._pflicht_zeigen())
        form.addRow("", self.stamm)
        from . import funktionen        # zentrale Zukaufartikelverwaltung aus (Vorgabe, 23.11.2026): nur im Angebot
        form.setRowVisible(self.stamm, funktionen.zukauf_stamm(db))
        lay.addLayout(form)
        if hinweis:
            h = QLabel(hinweis)
            h.setWordWrap(True)
            h.setObjectName("nebentext")
            lay.addWidget(h)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color: #8C1D18;")
        lay.addWidget(self.info)
        knoepfe = QHBoxLayout()
        knoepfe.addStretch(1)
        self.weiter_knopf = QPushButton("Speichern + nächster")
        self.weiter_knopf.clicked.connect(self.weiter)
        self.ok_knopf = QPushButton("Speichern + schließen")
        self.ok_knopf.setObjectName("primaer")
        self.ok_knopf.setDefault(True)
        self.ok_knopf.clicked.connect(self.fertig)
        ab = QPushButton("Schließen")
        ab.clicked.connect(self._schliessen)
        for b in (self.weiter_knopf, self.ok_knopf, ab):
            knoepfe.addWidget(b)
        lay.addLayout(knoepfe)
        self.kategorie.currentTextChanged.connect(lambda _: self._vorgabe())
        self.bezeichnung.textChanged.connect(lambda _: self._vorgabe())
        self.art.currentIndexChanged.connect(lambda _: self._art_zeigen())
        for w in (self.v_abm, self.v_laenge, self.v_kg):
            w.textChanged.connect(lambda _: self._voll_info())
        self.v_werkstoff.currentTextChanged.connect(lambda _: self._voll_info())
        self._vorgabe()
        self._art_zeigen()
        self._pflicht_zeigen()
        self.resize(460, self.sizeHint().height())

    def _pflicht_zeigen(self):
        """Lieferant und EK sind nur für den Artikelstamm Pflicht (Sternchen)."""
        s = "*" if self.stamm.isChecked() else ""
        self.form.labelForField(self.lieferant).setText(f"Lieferant {s}".strip())
        self.form.labelForField(self.ek).setText(f"EK je Stück [€] {s}".strip())
        self.ok_knopf.setText("Speichern + schließen" if self.stamm.isChecked() else "Übernehmen + schließen")
        self.weiter_knopf.setText("Speichern + nächster" if self.stamm.isChecked() else "Übernehmen + nächster")

    def voll(self):
        """Gewählte Vollmaterial-Form (Rundstahl, Vierkantstahl) oder '' (normaler Zukaufartikel)."""
        return self.art.currentData() or ""

    def _art_zeigen(self):
        v = bool(self.voll())
        self.form.setRowVisible(self.ek, not v)
        for w in (self.v_abm, self.v_laenge, self.v_werkstoff, self.v_kg):
            self.form.setRowVisible(w, v)
        self.form.labelForField(self.bezeichnung).setText("Bezeichnung" if v else "Bezeichnung *")
        self.bezeichnung.setPlaceholderText("leer = automatisch, z. B. Rundstahl Ø20 × 150 mm S235JR" if v
                                            else "z. B. Blech Lasche 80x40x5")
        if v and not self.kategorie.currentText() and self.kategorie.findText(vollmaterial.KATEGORIE) >= 0:
            self.kategorie.setCurrentText(vollmaterial.KATEGORIE)
        self._voll_info()

    def _voll_werte(self):
        """(Werte, Einkauf) eines Vollmaterial-Artikels aus den Eingaben mit Gewicht und EK (ValueError)."""
        form = self.voll()
        abm = _zahl(self.v_abm.text(), "Ø bzw. Kante", False)
        laenge = _zahl(self.v_laenge.text(), "Länge", False)
        if abm <= 0 or laenge <= 0:
            raise ValueError("Ø bzw. Kante und Länge müssen größer als 0 sein.")
        wst = self.v_werkstoff.currentText().strip()
        if wst not in self.werkstoffe:
            raise ValueError("Bitte einen Werkstoff der Stammdaten wählen (für Dichte und Tonnenpreis).")
        werte, bezuege = vollmaterial.artikel(form, abm, laenge, wst, herkunft=HERKUNFT,
                                              lieferant=self.lieferant.currentText().strip() or None,
                                              preis_kg=_zahl(self.v_kg.text(), "Preis je kg"))
        werte, bezuege = vollmaterial.vorbereiten(werte, bezuege, self.werkstoffe)
        if vollmaterial.ek(werte.get("gewicht"), werte.get("preis_kg")) is None:
            raise ValueError("Bitte einen Preis je kg eingeben (der Werkstoff hat keinen Tonnenpreis).")
        return werte, bezuege

    def _voll_info(self):
        if not self.voll():
            return
        try:
            w, _ = self._voll_werte()
        except ValueError:
            self.info.setText("")
            return
        self.info.setStyleSheet(f"color: {design.TEXT_GRAU};")
        if not ek_anzeige.sichtbar(self.db):        # Recht „Einkaufspreise anzeigen“ fehlt (M2.1 E)
            self.info.setText(f"{w['bezeichnung']}: {zahl_als_text(w['gewicht'], 3)} kg je Stück; Sägen kommt als "
                              "Zusatzarbeit an die Position.")
            return
        self.info.setText(f"{w['bezeichnung']}: {zahl_als_text(w['gewicht'], 3)} kg × "
                          f"{zahl_als_text(w['preis_kg'], 2)} €/kg = EK "
                          f"{zahl_als_text(vollmaterial.ek(w['gewicht'], w['preis_kg']), 2)} € je Stück; Sägen kommt "
                          "als Zusatzarbeit an die Position.")

    def _lief_gesetzt(self, text):
        self._lief_von_hand = bool(text.strip())

    def _vorgabe(self):
        """Lieferant nach Kategorie bzw. Bezeichnung vorschlagen, solange er nicht von Hand eingetragen wurde."""
        if not self._lief_von_hand:
            self.lieferant.setCurrentText(zukauf.lieferant_vorgabe(self.kategorie.currentText(),
                                                                   self.bezeichnung.text()))

    def speichern(self):
        """Artikel aus den Eingaben übernehmen (ohne Häkchen nur für die Position, mit Häkchen auch im Artikelstamm);
        Ergebnis ID (im Stamm), 0 (nur Position) oder None (Meldung im Dialog)."""
        from . import funktionen
        stamm = self.stamm.isChecked() and funktionen.zukauf_stamm(self.db)
        try:
            bez = self.bezeichnung.text().strip()
            if not bez and not self.voll():
                raise ValueError("Bitte eine Bezeichnung eingeben.")
            lief = self.lieferant.currentText().strip()
            if not lief and stamm:
                raise ValueError("Bitte einen Lieferanten eingeben.")
            if self.voll():
                voll_werte = self._voll_werte()
                ek = 1                       # EK aus Gewicht × €/kg (voll_werte)
            else:
                ek = _zahl(self.ek.text(), "EK je Stück", not stamm)
            if ek is not None and ek <= 0:
                raise ValueError("EK je Stück muss größer als 0 € sein" + ("." if stamm else " (leer = EK fehlt)."))
            auf = _zahl(self.aufschlag.text(), "Aufschlag")
            menge = _zahl(self.menge.text(), "Menge", False)
            if menge <= 0:
                raise ValueError("Menge muss größer als 0 sein.")
            if self.ganz and menge != int(menge):
                raise ValueError("Menge muss eine ganze Zahl sein (Stück).")
            werte, bezuege = artikel_werte(bez, self.artikelnr.text().strip(), self.kategorie.currentText(), lief, ek,
                                           auf)
            position = {}
            if self.voll():                 # Vollmaterial: Maße, Gewicht, Preis je kg und EK aus _voll_werte
                vw, bezuege = voll_werte
                werte.update({n: vw[n] for n in ("artikeltyp", "abmessung", "laenge", "werkstoff", "gewicht",
                                                 "preis_kg")}, bezeichnung=bez or vw["bezeichnung"],
                             kategorie=werte["kategorie"] or vollmaterial.KATEGORIE)
                position = dict(werkstoff_id=vw["werkstoff"], laenge=vw["laenge"], gewicht_teil=vw["gewicht"])
                saegen = vollmaterial.saegen_zusatz(self.db.zeilen("zusatzarbeiten"), quelle=HERKUNFT)
                if saegen:
                    position["zusatz"] = saegen
            if stamm:
                aid, eintrag = self.db.zukauf_speichern(None, werte, bezuege, "Schnellanlage im Angebot"), None
            else:
                aid, eintrag = None, self._frei(werte, bezuege, ek, lief, auf)
        except ValueError as e:
            self.info.setStyleSheet("color: #8C1D18;")
            self.info.setText(str(e))
            return None
        self.ergebnis.append(dict(artikel_id=aid, eintrag=eintrag, bezeichnung=werte["bezeichnung"],
                                  artikelnr=werte["artikelnr"], menge=menge, je=self.je.currentData(),
                                  position=position))
        return aid if aid is not None else 0

    def _frei(self, werte, bezuege, ek, lief, auf):
        """Freier Eintrag (Menge 1, Aufschlag der Position) aus den Eingaben, ohne Artikelstamm."""
        kat, std = self.db.zukauf_kategorien(), self.db.einstellung("zukauf_aufschlag")
        regeln = zukauf.aufschlagsregeln(dict(kategorie=werte.get("kategorie")), kat, std)
        if self.voll():       # Vollmaterial: Preisstand wie ein Stammartikel (EK aus Gewicht × €/kg)
            b = dict(bezuege[0]) if bezuege else None
            st = zukauf.stand(dict(werte, aufschlag_quelle=zukauf.KATEGORIE), b, kat, std)
            merk = {n: werte[n] for n in zukauf.MERKMAL_FELDER if werte.get(n) not in (None, "")}
            if merk:            # Maße, Werkstoff, Gewicht für Materialanfrage und Anzeige ohne Stamm (23.11.2026)
                st[zukauf.MERKMALE] = merk
            return {zukauf.FREI: True, "menge": 1, "aufschlag": auf, "stand": st}
        return zukauf.frei_eintrag(werte["bezeichnung"], 1, aufschlag=auf, artikelnr=werte["artikelnr"],
                                   lieferant=lief, ek=ek, kategorie=werte.get("kategorie"), regeln=regeln)

    def weiter(self):
        """Speichern und Formular für den nächsten Artikel leeren (Kategorie, Lieferant, Aufschlag, je bleiben)."""
        if self.speichern() is None:
            return False
        self.info.setStyleSheet(f"color: {design.GRUEN};")
        self.info.setText(f"{self.bezeichnung.text().strip()} übernommen ({len(self.ergebnis)} Artikel).")
        for f in (self.bezeichnung, self.artikelnr, self.ek, self.v_abm, self.v_laenge):
            f.clear()
        self.menge.setText("1")
        self.bezeichnung.setFocus()
        return True

    def fertig(self):
        """Speichern und schließen; leeres Formular nach 'Speichern + nächster' schließt nur."""
        if not self.bezeichnung.text().strip() and not self.ek.text().strip() and not self.v_abm.text().strip() \
                and self.ergebnis:
            self.accept()
            return True
        if self.speichern() is None:
            return False
        self.accept()
        return True

    def _schliessen(self):
        (self.accept if self.ergebnis else self.reject)()
