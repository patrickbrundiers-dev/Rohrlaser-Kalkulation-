"""Fenster „Heute zu erledigen“ der Anfragenseite (Lückenplan 17.12.2026 Paket 4, Plan „Anfrageverwaltung Next Level“
P2 B): der Arbeitskorb aus heute_korb in Gruppen, die dringendste zuerst. Doppelklick oder „Öffnen“ schließt das
Fenster und springt zur Anfrage bzw. öffnet das Angebot. „Nur meine“ zeigt, wofür ich (oder wen ich vertrete)
zuständig bin, dazu alles noch Unverteilte."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from . import design, heute_korb, stil

SPALTEN = ("Was", "Vorgang", "Kunde", "Fällig", "Zuständig")


def faellig_text(e):
    """Kurzer Text der Fälligkeit, z. B. „! überfällig 12.12.“ (Zeichen statt nur Farbe)."""
    d = e["faellig"]
    tag = f"{d:%d.%m.}" if d else ""
    if e["stufe"] >= 2:
        return f"! überfällig {tag}".strip()
    if e["stufe"] == 1:
        return "heute fällig"
    return tag


class HeuteDialog(QDialog):
    def __init__(self, eltern, seite, nur_meine=True):
        super().__init__(eltern)
        self.seite = seite
        self.eintraege, self.fehler, self.ziel = [], [], None
        self.setWindowTitle("Heute zu erledigen")
        self.setProperty("groesse", "mittel")       # UI 3.0 U8: Liste = mittel
        self.resize(900, 560)
        lay = QVBoxLayout(self)
        self.kopf = QLabel()
        self.kopf.setWordWrap(True)
        lay.addWidget(self.kopf)
        oben = QHBoxLayout()
        self.nur_meine = QCheckBox("Nur meine und unverteilte")
        self.nur_meine.setToolTip("Nur was ich (oder wen ich vertrete) erledigen muss, dazu alles ohne Bearbeiter")
        self.nur_meine.setChecked(nur_meine)
        self.nur_meine.toggled.connect(lambda _an: self.fuellen())
        oben.addWidget(self.nur_meine)
        oben.addStretch(1)
        lay.addLayout(oben)
        self.liste = QTreeWidget()
        self.liste.setColumnCount(len(SPALTEN))
        self.liste.setHeaderLabels(SPALTEN)
        self.liste.setRootIsDecorated(True)
        self.liste.setAlternatingRowColors(True)
        kopf_leiste = self.liste.header()
        kopf_leiste.setSectionResizeMode(QHeaderView.ResizeToContents)     # Spalten nie schmaler als ihr Inhalt
        kopf_leiste.setSectionResizeMode(0, QHeaderView.Stretch)            # „Was“ nimmt den Rest
        kopf_leiste.setStretchLastSection(False)
        kopf_leiste.setMinimumSectionSize(100)      # fette Spaltenköpfe ganz lesbar (dialog_rundgang)
        self.liste.itemDoubleClicked.connect(lambda it, _s: self.oeffnen(it))
        self.liste.currentItemChanged.connect(lambda _a, _b: self._knoepfe())
        lay.addWidget(self.liste, 1)
        self.leer = QLabel("Heute ist nichts zu erledigen.")
        lay.addWidget(self.leer)
        unten = QHBoxLayout()
        self.oeffnen_knopf = QPushButton("Öffnen")
        self.oeffnen_knopf.setObjectName("primaer")
        self.oeffnen_knopf.setToolTip("Zur Anfrage springen bzw. das Angebot öffnen")
        self.oeffnen_knopf.clicked.connect(lambda: self.oeffnen())     # nie checked an das Argument
        neu = QPushButton("Aktualisieren")
        neu.clicked.connect(self.laden)
        schliessen = QPushButton("Schließen")
        schliessen.clicked.connect(self.reject)
        unten.addWidget(self.oeffnen_knopf)
        unten.addWidget(neu)
        unten.addStretch(1)
        unten.addWidget(schliessen)
        lay.addLayout(unten)
        self.laden()

    def laden(self):
        self.eintraege, self.fehler = heute_korb.sammeln(self.seite)
        self.fuellen()

    def sichtbare(self):
        s = self.seite
        try:
            vertreten = s.vertreten()
        except Exception:           # noqa: BLE001 – ohne Abwesenheiten: niemand vertreten
            vertreten = set()
        return heute_korb.filtern(self.eintraege, s.ich(), vertreten, self.nur_meine.isChecked())

    def fuellen(self):
        self.liste.clear()
        rot = QBrush(stil.farbe(design.ROT))
        gruppen = heute_korb.gruppiert(self.sichtbare())
        erstes = None
        for _k, titel, eintraege in gruppen:
            g = QTreeWidgetItem(self.liste, [f"{titel} ({len(eintraege)})"])
            f = g.font(0)
            f.setBold(True)
            g.setFont(0, f)
            g.setFlags(g.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            for e in eintraege:
                it = QTreeWidgetItem(g, [e["was"], e["vorgang"], e["kunde"], faellig_text(e), e["wer"]])
                it.setData(0, Qt.ItemDataRole.UserRole, e["ziel"])
                it.setToolTip(0, e["was"])
                if e["stufe"] >= 2:
                    it.setForeground(3, rot)
                erstes = erstes or it
            g.setExpanded(True)
        n = sum(len(x[2]) for x in gruppen)
        self.kopf.setText(f"<b>{n} Aufgabe{'n' if n != 1 else ''}</b> aus Anfragen, Angeboten, Materialanfragen und "
                          "Lieferantenpreisen, "
                          "die dringendsten zuerst." if n else "Alles erledigt.")
        if self.fehler:
            self.kopf.setText(self.kopf.text() + f" <span style='color:{stil.farbe(design.ROT).name()}'>! Nicht "
                              f"gelesen: {', '.join(self.fehler)} (siehe Protokoll)</span>")
        self.leer.setVisible(not n)
        if erstes is not None:
            self.liste.setCurrentItem(erstes)
        self._knoepfe()

    def gewaehlt(self):
        it = self.liste.currentItem()
        return it.data(0, Qt.ItemDataRole.UserRole) if it is not None else None

    def _knoepfe(self):
        self.oeffnen_knopf.setEnabled(bool(self.gewaehlt()))

    def oeffnen(self, it=None):
        ziel = it.data(0, Qt.ItemDataRole.UserRole) if it is not None else self.gewaehlt()
        if not ziel:
            return None
        self.ziel = ziel
        self.accept()
        return ziel
