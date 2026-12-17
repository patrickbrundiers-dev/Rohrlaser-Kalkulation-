"""Dialog 'Gegenrohr …' (Plan 3D-Editor G2, Schritt 3E-7): ein Ende des Rohrs auf ein Gegenrohr setzen – rund oder
rechteckig, schräg, mit Versatz, Achse waagerecht oder senkrecht, beim Rundrohr auch um die Rohrachse gedreht (z. B.
ein Rohranschluss aus dem STEP-Import, Patrick 30.10.2026), mit Schweißspalt und Kontakt innen oder außen (Paket K3). Das Programm rechnet die Schnittkurve (durchdringung.py)
und zeigt sie sofort; das Gegenrohr erscheint im 3D als pinker Hilfskörper.

Ergebnis (Eingabe des Endes 'gegen'): dict(d, t, r, winkel, versatz, lage, drehung) bzw. None (kein Gegenrohr).
Stufe 2 S2 (B07, 16.12.2026): Häkchen „Zweites Gegenrohr (Y-/K-Knoten)“ – das Ende liegt an zwei Rohren an, die
Schnittkante ist die innere Hülle beider (durchdringung.zweites); Ergebnis dann mit 'zweites' = dict(d, t, winkel,
versatz, lage, drehung, abstand).
"""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QPushButton, QVBoxLayout)

from . import design
from . import durchdringung as dd, rechnen, schneidweg as sw, skizze as sk
from .eingabe import RechenSpin

RUND, ECKIG = "rund", "rechteckig"
LAGE_TEXT = {dd.WAAGERECHT: "waagerecht (Achse quer, Sattel von vorne sichtbar)",
             dd.SENKRECHT: "senkrecht (Achse hoch, Sattel von oben sichtbar)"}


def _spin(minimum, maximum, wert, einheit, tipp, stellen=1):
    f = RechenSpin()
    f.setRange(minimum, maximum)
    f.setDecimals(stellen)
    f.setSuffix(f" {einheit}")
    f.setValue(wert)
    f.setToolTip(tipp)
    return f


class GegenrohrDialog(QDialog):
    def __init__(self, profil, gegen=None, titel="Ende", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Gegenrohr – {titel}")
        self.qs = sk.Querschnitt(profil)
        self.entfernt = False
        g = dict(gegen or {})
        lay = QVBoxLayout(self)
        info = QLabel("Das Ende wird so geschnitten, dass es genau auf dem Gegenrohr sitzt. Winkel 0° = rechtwinklig; "
                      "+ = Rohr zur Seite vorne bzw. oben länger. Versatz = Achse des Gegenrohrs quer verschoben.")
        info.setWordWrap(True)
        lay.addWidget(info)
        form = QFormLayout()
        self.form = QComboBox()
        self.form.addItems((RUND, ECKIG))
        self.form.setCurrentText(ECKIG if sw._z(g.get("t")) else RUND)
        self.d = _spin(1, 5000, sw._z(g.get("d")) or round(max(self.qs.B, self.qs.H) * 1.5, 1), "mm",
                       "Ø bzw. Breite des Gegenrohrs quer zum Rohr")
        self.t = _spin(1, 5000, sw._z(g.get("t")) or max(self.qs.B, self.qs.H), "mm",
                       "Tiefe des rechteckigen Gegenrohrs (in Richtung des Rohrs)")
        self.r = _spin(0, 500, sw._z(g.get("r")), "mm", "Eckradius außen des rechteckigen Gegenrohrs")
        self.winkel = _spin(-80, 80, sw._z(g.get("winkel")), "°", "Abweichung der Achsen von rechtwinklig")
        self.versatz = _spin(-2500, 2500, sw._z(g.get("versatz")), "mm",
                             "Achse des Gegenrohrs quer zur Rohrachse verschoben (0 = mittig)")
        self.drehung = _spin(-180, 180, sw._z(g.get("drehung")), "°",
                             "Nur Rundrohr: Achse des Gegenrohrs um die Rohrachse gedreht (0 = waagerecht bzw. senkrecht "
                             "wie gewählt), z. B. wie in der STEP gemessen")
        self.drehung.setEnabled(bool(self.qs.r))
        self.spalt = _spin(0, 20, dd.spalt(g), "mm", "Schweißspalt zwischen Ende und Gegenrohr (0 = liegt satt auf); "
                           "das Ende wird so viel kürzer, gemessen senkrecht zur Oberfläche des Gegenrohrs", stellen=2)
        self.kontakt = QComboBox()
        self.kontakt.addItem("außen (Außenkante liegt auf)", dd.KONTAKT_AUSSEN)
        self.kontakt.addItem("innen (Innenkante liegt auf, außen bleibt Platz für die Naht)", dd.KONTAKT_INNEN)
        self.kontakt.setCurrentIndex(1 if g.get("kontakt") == dd.KONTAKT_INNEN else 0)
        self.kontakt.setToolTip("Welche Kante des Rohrs auf dem Gegenrohr aufliegt. Innen: der Schnitt wird aus der "
                                "Innenkante gerechnet, die Außenkante steht dann frei (z. B. für eine Kehlnaht)")
        self.lage = QComboBox()
        for k, text in LAGE_TEXT.items():
            self.lage.addItem(text, k)
        self.lage.setCurrentIndex(max(0, self.lage.findData(g.get("lage") or dd.WAAGERECHT)))
        for titel_, f in (("Form", self.form), ("Ø bzw. Breite quer", self.d), ("Tiefe", self.t),
                          ("Eckradius", self.r), ("Winkel", self.winkel), ("Versatz", self.versatz),
                          ("Lage der Achse", self.lage), ("Drehung um die Rohrachse", self.drehung),
                          ("Schweißspalt", self.spalt), ("Kontakt", self.kontakt)):
            form.addRow(titel_, f)
        lay.addLayout(form)
        z = dict(g.get("zweites") or {})
        self.mit_zweitem = QCheckBox("Zweites Gegenrohr (Y-/K-Knoten)")
        self.mit_zweitem.setToolTip("Das Ende liegt an zwei Rohren an (z. B. Gurt und Strebe); geschnitten wird an der "
                                    "Fläche, die das Rohr zuerst trifft")
        self.mit_zweitem.setChecked(bool(z))
        lay.addWidget(self.mit_zweitem)
        self.form2 = QFormLayout()
        self.d2 = _spin(1, 5000, sw._z(z.get("d")) or self.d.value(), "mm", "Ø bzw. Breite des zweiten Gegenrohrs")
        self.t2 = _spin(0, 5000, sw._z(z.get("t")), "mm", "Tiefe, wenn das zweite Gegenrohr rechteckig ist (0 = rund)")
        self.r2 = _spin(0, 500, sw._z(z.get("r")), "mm", "Eckradius außen, wenn das zweite Gegenrohr rechteckig ist")
        self.winkel2 = _spin(-80, 80, sw._z(z.get("winkel")), "°", "Abweichung seiner Achse von rechtwinklig")
        self.versatz2 = _spin(-2500, 2500, sw._z(z.get("versatz")), "mm", "Achse quer zur Rohrachse verschoben")
        self.abstand2 = _spin(-2500, 2500, sw._z(z.get("abstand")), "mm",
                              "Kreuzungspunkt seiner Achse auf der Rohrachse gegenüber dem ersten Gegenrohr "
                              "(+ = zum Ende hin)")
        self.drehung2 = _spin(-180, 180, sw._z(z.get("drehung")), "°", "Nur Rundrohr: um die Rohrachse gedreht")
        self.drehung2.setEnabled(bool(self.qs.r))
        self.lage2 = QComboBox()
        for k, text in LAGE_TEXT.items():
            self.lage2.addItem(text, k)
        self.lage2.setCurrentIndex(max(0, self.lage2.findData(z.get("lage") or dd.SENKRECHT)))
        for titel_, f in (("Ø bzw. Breite quer", self.d2), ("Tiefe (0 = rund)", self.t2), ("Eckradius", self.r2),
                          ("Winkel", self.winkel2),
                          ("Versatz", self.versatz2), ("Abstand längs", self.abstand2),
                          ("Lage der Achse", self.lage2), ("Drehung um die Rohrachse", self.drehung2)):
            self.form2.addRow(titel_, f)
        lay.addLayout(self.form2)
        self.ergebnis = QLabel()
        self.ergebnis.setWordWrap(True)
        lay.addWidget(self.ergebnis)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        weg = QPushButton("Kein Gegenrohr")
        weg.setToolTip("Gegenrohr an diesem Ende entfernen (gerader Schnitt)")
        weg.setEnabled(bool(gegen))
        weg.clicked.connect(self._entfernen)
        knoepfe.addButton(weg, QDialogButtonBox.ResetRole)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.ok = knoepfe.button(QDialogButtonBox.Ok)
        for f in (self.d, self.t, self.r, self.winkel, self.versatz, self.drehung, self.spalt):
            f.valueChanged.connect(self._rechnen)
        for f in (self.d2, self.t2, self.r2, self.winkel2, self.versatz2, self.abstand2, self.drehung2):
            f.valueChanged.connect(self._rechnen)
        self.lage2.currentIndexChanged.connect(self._rechnen)
        self.mit_zweitem.toggled.connect(self._rechnen)
        self.form.currentTextChanged.connect(self._rechnen)
        self.lage.currentIndexChanged.connect(self._rechnen)
        self.kontakt.currentIndexChanged.connect(self._rechnen)
        self._rechnen()

    def wert(self):
        eckig = self.form.currentText() == ECKIG
        g = dict(d=round(self.d.value(), 3))
        for k, v in (("t", self.t.value() if eckig else 0), ("r", self.r.value() if eckig else 0),
                     ("winkel", self.winkel.value()), ("versatz", self.versatz.value())):
            if v:
                g[k] = round(v, 3)
        if self.lage.currentData() == dd.SENKRECHT:
            g["lage"] = dd.SENKRECHT
        if self.qs.r and self.drehung.value():
            g["drehung"] = round(self.drehung.value(), 3)
        if self.spalt.value():
            g["spalt"] = round(self.spalt.value(), 3)
        if self.kontakt.currentData() == dd.KONTAKT_INNEN:
            g["kontakt"] = dd.KONTAKT_INNEN
        if self.mit_zweitem.isChecked():
            z = dict(d=round(self.d2.value(), 3), lage=self.lage2.currentData())
            for k, v in (("t", self.t2.value()), ("r", self.r2.value() if self.t2.value() else 0),
                         ("winkel", self.winkel2.value()), ("versatz", self.versatz2.value()),
                         ("abstand", self.abstand2.value()), ("drehung", self.drehung2.value() if self.qs.r else 0)):
                if v:
                    z[k] = round(v, 3)
            g["zweites"] = z
        return g

    def _rechnen(self, *_):
        eckig = self.form.currentText() == ECKIG
        self.t.setEnabled(eckig)
        self.r.setEnabled(eckig)
        self.r2.setEnabled(self.t2.value() > 0)
        for i in range(self.form2.rowCount()):
            for rolle in (QFormLayout.LabelRole, QFormLayout.FieldRole):
                it = self.form2.itemAt(i, rolle)
                if it is not None and it.widget() is not None:
                    it.widget().setVisible(self.mit_zweitem.isChecked())
        try:
            e = dd.ende_gegen(self.qs, self.wert())
            self.ergebnis.setText(f"Schnittlänge {rechnen.zahl(e['laenge'], 1)} mm, Ausschnitt "
                                  f"{rechnen.zahl(e['tiefe'], 1)} mm tief (längste bis kürzeste Stelle)")
            self.ok.setEnabled(True)
        except ValueError as f:
            self.ergebnis.setText(f"<span style='color:{design.ROT}'>{f}</span>")
            self.ok.setEnabled(False)

    def _entfernen(self):
        self.entfernt = True
        self.accept()


def fragen(profil, gegen=None, titel="Ende", parent=None):
    """Dialog zeigen: (geändert, Gegenrohr oder None)."""
    dlg = GegenrohrDialog(profil, gegen, titel, parent)
    if dlg.exec() != QDialog.Accepted:
        return False, gegen
    return True, None if dlg.entfernt else dlg.wert()
