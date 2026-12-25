"""Abwicklung als eigenes Fenster im Teile-Editor (Patrick 25.10.2026): Knopf „Abwicklung“ oben rechts im Menüband
öffnet sie groß in einem Fenster, Esc schließt nur dieses Fenster, der Editor bleibt offen.

Rohr: Skizze im Modus Abwicklung (Umfang aufgerollt, Konturen ausgeschnitten), Blech: Zuschnitt mit Biegelinien.
Die Abwicklung folgt jeder Eingabe; Klick wählt die Kontur, Ziehen verschiebt sie wie in der Skizze des Editors.
Seit 0.9.427 zeigt das Rohr die echte Außenhaut (Eckradien, abwicklung.Mantel) und lässt sich als DXF (Layer
AUSSENKONTUR, INNENKONTUR, KANTE, RADIUS, GRAVUR, BESCHRIFTUNG) und als PDF speichern.
"""
from PySide6.QtCore import QMarginsF, QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from . import einblendung, skizze_widget


class AbwicklungFenster(QDialog):
    """Nicht modales Fenster mit der Abwicklung des Teils; rahmen ist der EditorRahmen."""
    geschlossen = Signal()

    def __init__(self, rahmen):
        d = rahmen.d
        super().__init__(d)
        self.r = rahmen
        self.setWindowTitle("Abwicklung")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        lay = QVBoxLayout(self)
        if rahmen.art == "rohr":
            self.bild = skizze_widget.Skizze(d.skizze.profil, d.skizze.laenge)
            self.bild.modus = skizze_widget.ABWICKLUNG
            self.bild.gewaehlt.connect(d._auswahl_skizze)
            self.bild.verschoben.connect(d._verschoben)
            if hasattr(d, "_ende_geaendert"):       # P3: Griffe an den Enden
                self.bild.ende_geaendert.connect(d._ende_geaendert)
        else:
            from .blech_dialog import BlechSkizze
            self.bild = BlechSkizze()
            self.bild.gewaehlt.connect(rahmen.waehlen)
            self.bild.geaendert.connect(d.skizze_geaendert)
        self.bild.setToolTip("Abwicklung des Teils: Klick wählt eine Kontur, Ziehen verschiebt sie; Griffe an den Enden "
                             "ändern Gehrung und Endkontur; Mausrad zoomt, "
                             "Doppelklick passt ein; Umschalt+Klick wählt mehrere Konturen (gemeinsam ziehen, Rechtsklick: "
                             "ausrichten, verteilen). Esc schließt das Fenster, der Editor bleibt offen.")
        lay.addWidget(self.bild, 1)
        unten = QHBoxLayout()
        hinweis = QLabel("Esc schließt dieses Fenster, der Editor bleibt offen.")
        hinweis.setObjectName("nebentext")
        unten.addWidget(hinweis, 1)
        if rahmen.art == "rohr":            # S4 Teil 2 (24.12.2026): Messen in der Abwicklung, zwei Klicks
            self.messen = QCheckBox("Messen")
            self.messen.setToolTip("Zwei Klicks in die Abwicklung messen den Abstand längs, am Umfang (echte "
                                   "Außenhaut) und direkt; fängt auf Mitten und Ecken der Konturen und an den Enden")
            self.messen.toggled.connect(self.bild.messen_setzen)
            unten.addWidget(self.messen)
        self.gegenprobe = QLabel("")
        self.gegenprobe.setWordWrap(True)
        self.gegenprobe.hide()
        lay.addWidget(self.gegenprobe)
        if rahmen.art == "rohr":
            self.mit_mass = QCheckBox("Maße in der DXF")
            self.mit_mass.setChecked(True)
            self.mit_mass.setToolTip("Seitenbreiten, Umfang und je Kontur Kurztext mit Lage (x längs, t am Umfang) auf "
                                     "dem Layer BESCHRIFTUNG")
            k_dxf = QPushButton("DXF speichern …")
            k_dxf.setToolTip("Abwicklung der Außenhaut als DXF R12: Umriss, Konturen, Kanten, Radiuslinien, "
                             "Gravuren und Beschriftung je auf eigenem Layer")
            k_dxf.clicked.connect(lambda: self.dxf_speichern())
            k_pdf = QPushButton("PDF speichern …")
            k_pdf.setToolTip("Abwicklung wie gezeigt als PDF (A4 quer, Vektor)")
            k_pdf.clicked.connect(lambda: self.pdf_speichern())
            self.original = QCheckBox("Original (Import) zeigen")
            self.original.setToolTip("Konturen wie aus STEP/DXF importiert gestrichelt grau über die bearbeitete "
                                     "Abwicklung legen (Vergleich Original gegen bearbeitet)")
            self.original.toggled.connect(lambda _a: self.auffrischen())
        # P4 (15.12.2026): Schneidfolge auch hier, dieselben Schritte wie die Schneidvorschau im 3D; S5 Teil 3 auch Blech
        self.folge = QCheckBox("Schneidfolge")
        self.folge.setToolTip("Reihenfolge des Lasers in der Abwicklung zeigen, wie die Schneidvorschau im 3D: "
                              "Nummer je Schritt, Einstich (grün), Mikrostege (gelb), Abfallschnitte (rot) und "
                              "Leerweg (gestrichelt); schaltet die Schneidvorschau im Editor mit")
        self.folge.toggled.connect(self._folge_umschalten)
        self.folge_zurueck = QPushButton("◀")
        self.folge_zurueck.setToolTip("Schneidfolge: einen Schritt zurück")
        self.folge_zurueck.clicked.connect(lambda: self._folge_schritt(-1))
        self.folge_vor = QPushButton("▶")
        self.folge_vor.setToolTip("Schneidfolge: nächster Schritt")
        self.folge_vor.clicked.connect(lambda: self._folge_schritt(1))
        for k in (self.folge_zurueck, self.folge_vor):
            k.setMaximumWidth(36)
            k.setEnabled(False)
        if rahmen.art == "rohr":            # P3.2 (Update-Plan 24.12.2026 Paket 5): Verschneidungen im Satz
            self.verschneidung = QCheckBox("Verschneidungen")
            self.verschneidung.setToolTip("Linien zeigen, an denen die anderen Rohre des Satzes dieses Rohr schneiden "
                                          "(Einbaulage aus dem STEP-Import), mit Namen des Nachbarrohrs; nur Anzeige")
            self.verschneidung.toggled.connect(lambda _a: self._verschneidung())
            self._verschneidung_pruefen()
        for w in (self.folge, self.folge_zurueck, self.folge_vor) + (
                (self.verschneidung, self.original, self.mit_mass, k_dxf, k_pdf) if rahmen.art == "rohr" else ()):
            unten.addWidget(w)
        self.folge_text = QLabel("")
        self.folge_text.setObjectName("nebentext")
        self.folge_text.setWordWrap(True)
        self.folge_text.hide()
        lay.addWidget(self.folge_text)
        lay.addLayout(unten)
        g = d.geometry()
        self.resize(max(700, int(g.width() * 0.8)), max(420, int(g.height() * 0.6)))

    def auffrischen(self):
        """Stand der Skizze des Editors übernehmen (Eingaben, Ergebnis, Profil, Länge, Markierung)."""
        quelle, b = self.r.d.skizze, self.bild
        if self.r.art == "rohr":
            neu_profil = b.profil is not quelle.profil
            b.profil, b.qs, b.laenge = quelle.profil, quelle.qs, quelle.laenge
            b.naht, b.grenze = quelle.naht, quelle.grenze
            b.pruefen = list(getattr(quelle, "pruefen", None) or [])
            b.markiert = quelle.markiert
            u = self.r.ursprung_import() if hasattr(self.r, "ursprung_import") else None
            self.original.setEnabled(u is not None)
            b.original = u if u is not None and self.original.isChecked() else None
            b.ursprung = u
            b.zeigen(quelle.eingaben, quelle.ergebnis)
            if neu_profil:
                b.einpassen()
            self._gegenprobe()
            self._verschneidung()
        else:
            b.markiert = quelle.markiert
            b.setzen(quelle.eingaben, quelle.zuschnitt)

    def _liste_verschneidung(self):
        quelle = getattr(self.r.d, "verschneidungen", None)
        return quelle() if callable(quelle) else []

    def _verschneidung_pruefen(self):
        """Häkchen nur, wenn das Rohr in einem Satz mit Einbaulagen Nachbarn berührt."""
        liste = self._liste_verschneidung()
        self.verschneidung.setEnabled(bool(liste))
        if liste:
            from . import verschneidung
            self.verschneidung.setToolTip(self.verschneidung.toolTip().split("\n")[0] + "\n" + verschneidung.text(liste))
        else:
            self.verschneidung.setToolTip(self.verschneidung.toolTip().split("\n")[0] + "\nKein Nachbarrohr im Satz "
                                          "(nur bei Sätzen aus einer STEP-Baugruppe)")

    def _verschneidung(self):
        """Verschneidungen nach dem Häkchen zeigen (Liste aus dem Rechner, gemerkt je Länge und Querschnitt)."""
        if self.r.art != "rohr" or not hasattr(self, "verschneidung"):
            return
        self.bild.verschneidung_setzen(self._liste_verschneidung() if self.verschneidung.isChecked() else [])

    def _folge_umschalten(self, an):
        """Schneidfolge ein/aus: schaltet die Schneidvorschau des Editors (Knopf im Reiter Ausgabe) mit."""
        k = getattr(self.r, "folge_knopf", None)
        if k is not None and k.isChecked() != bool(an):
            k.setChecked(bool(an))          # löst EditorRahmen._folge_umschalten aus (auch die Abwicklung hier)
        elif k is None:
            self.folge_anzeigen()

    def _folge_schritt(self, richtung):
        if hasattr(self.r, "_folge_schritt"):
            self.r._folge_schritt(richtung)

    def folge_anzeigen(self):
        """Häkchen, Knöpfe und Textzeile zur Schneidfolge nach dem Stand des Editors."""
        from . import schneidfolge as sf
        an = bool(getattr(self.r, "folge_an", False))
        liste = getattr(self.r, "folge_liste", None) or []
        self.folge.blockSignals(True)
        self.folge.setChecked(an)
        self.folge.blockSignals(False)
        for k in (self.folge_zurueck, self.folge_vor):
            k.setEnabled(an and bool(liste))
        if not an:
            self.folge_text.hide()
            return
        if liste and self.bild.folge:
            text = sf.text_schritt(liste, getattr(self.r, "folge_i", None)).replace(" – ◀ ▶ Schritt, ▶▶ Ablauf", "")
        elif liste and hasattr(self.r, "_folge_2d_moeglich") and not self.r._folge_2d_moeglich():
            text = "Schneidfolge: beim Biegerohr in der Abwicklung nicht darstellbar"
        elif liste:
            text = "Schneidfolge: in der Abwicklung nicht darstellbar"
        else:
            text = getattr(getattr(self.r, "mass", None), "text", lambda: "")() or "Schneidfolge: keine Konturen"
        self.folge_text.setText(text)
        self.folge_text.show()

    def _gegenprobe(self):
        """P6.1: Konturlänge der Rechnung gegen die Abwicklung (nur Hinweis, rechnet nichts neu)."""
        from . import abwicklung, rechnen
        b = self.bild
        try:
            abw = abwicklung.gegenprobe(b.qs, b.eingaben, b.L, b.ergebnis)
        except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError):
            abw = []
        if not abw:
            self.gegenprobe.hide()
            return
        teile = [f"Zeile {g['zeile'] + 1} {g['text']}: Rechnung {rechnen.zahl(g['rechnung'], 1)} mm, Abwicklung "
                 f"{rechnen.zahl(g['abwicklung'], 1)} mm ({'+' if g['prozent'] > 0 else ''}"
                 f"{rechnen.zahl(g['prozent'], 1)} %)" for g in abw]
        self.gegenprobe.setText("Gegenprobe Konturlänge (nur Hinweis, Preis unverändert): " + "; ".join(teile))
        self.gegenprobe.setObjectName("warntext")
        self.gegenprobe.show()

    def _name(self):
        p = getattr(self.r.d, "p", None) or {}
        return (f"Pos {p.get('pos') or ''} {p.get('artikel') or ''}".strip() or "Teil") + " Abwicklung"

    def dxf_speichern(self, pfad=None):
        """Rohrabwicklung als DXF (abwicklung.dxf_speichern). Ergebnis: Pfad oder None."""
        from . import abwicklung
        b = self.bild
        if pfad is None:
            pfad, _ = QFileDialog.getSaveFileName(self, "DXF speichern", self._name() + ".dxf", "DXF-Datei (*.dxf)")
            if not pfad:
                return None
        try:
            abwicklung.dxf_speichern(pfad, b.qs, b.eingaben, b.L, self.mit_mass.isChecked())
        except (OSError, ValueError) as x:
            einblendung.melden(self, f"DXF nicht gespeichert: {x}")
            return None
        einblendung.melden(self, f"DXF gespeichert: {pfad}")
        return pfad

    def pdf_speichern(self, pfad=None):
        """Abwicklung wie gezeigt als PDF (A4 quer, ohne Bedienhinweise). Ergebnis: Pfad oder None."""
        if pfad is None:
            pfad, _ = QFileDialog.getSaveFileName(self, "PDF speichern", self._name() + ".pdf", "PDF-Datei (*.pdf)")
            if not pfad:
                return None
        b = self.bild
        w = QPdfWriter(pfad)
        w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(10, 10, 10, 10)))
        w.setResolution(150)
        w.setTitle(self._name())
        g = QPainter()
        if not g.begin(w):
            einblendung.melden(self, f"PDF nicht gespeichert: {pfad}")
            return None
        k = skizze_widget.Skizze(b.profil, b.laenge)       # eigene Kopie, das Fenster bleibt unverändert
        k.qs, k.naht, k.grenze, k.modus, k.druck = b.qs, b.naht, b.grenze, skizze_widget.ABWICKLUNG, True
        k.zeigen(b.eingaben, b.ergebnis)
        try:
            r = g.viewport()
            k.resize(r.width(), r.height() - 40)
            k.render(g, QPoint())
            g.drawText(QRectF(0, r.height() - 36, r.width(), 32), Qt.AlignLeft | Qt.AlignVCenter, self._name())
        finally:
            g.end()
            k.deleteLater()
        return pfad

    def showEvent(self, e):
        super().showEvent(e)
        self.auffrischen()

    def closeEvent(self, e):
        super().closeEvent(e)
        self.geschlossen.emit()

    def done(self, r):              # Esc (reject) schließt nur dieses Fenster
        super().done(r)
        self.geschlossen.emit()
