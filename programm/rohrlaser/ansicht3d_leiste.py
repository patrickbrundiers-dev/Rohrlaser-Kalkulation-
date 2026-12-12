"""Gemeinsame Bedienung aller 3D-Fenster (Plan 3D-Ansicht 3E-11, M1, Patrick 24.10.2026 „alle a“): Blickrichtungen
(Isometrie, sechs Seiten, Auf Auswahl, um 90° drehen), Perspektive, Darstellung und Messen sehen in jedem 3D-Fenster
gleich aus – Rohr- und Blech-Editor (Menüband, gleiches Menü „Blick“), STEP-Prüfdialog, Teilebaum, Schweißbaugruppe,
Schneidweg-Rechner (Leiste unter dem Bild, Ansicht3DMitKnoepfen).
"""
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QComboBox, QDialog, QLayout, QMenu, QPushButton, QToolButton, QWidget

from .ansicht3d import BLICKE, DARSTELLUNG_TIPP, DARSTELLUNGEN, ISOMETRIE, MESS_ABSTAND, MESS_WINKEL

AUF_AUSWAHL = "Auf Auswahl"
PERSPEKTIVISCH = "Perspektivisch"
RASTER, ACHSENKREUZ = "Raster", "Achsenkreuz"
SCHNITTKOERPER = "Schnittkörper"
SCHNITTKOERPER_TIPP = ("Jede Kontur als halb durchsichtiger Körper, so tief wie sie schneidet (eine Wand, beide Wände, "
                       "Gravurtiefe); Maus darüber zeigt die Tiefe, Farbe je Konturart")
DREHEN = (("90° nach links drehen", "Strg+←", (-1, 0)), ("90° nach rechts drehen", "Strg+→", (1, 0)),
          ("90° nach oben kippen", "Strg+↑", (0, 1)), ("90° nach unten kippen", "Strg+↓", (0, -1)))


def blick_menue(menue, ansicht, vorher=None):
    """Menü „Blick“ füllen: Isometrie, Vorn, Hinten, Oben, Unten, Ende A, Ende B, Auf Auswahl, um 90° drehen und
    Perspektivisch (Haken). ansicht: Ansicht3D oder Funktion, die sie liefert (Teile-Editor); vorher: wird vor
    jedem Blick aufgerufen (z. B. 3D einblenden)."""
    def a3():
        a = ansicht() if callable(ansicht) else ansicht
        if a is not None and vorher is not None:
            vorher()
        return a

    def blick(name):
        a = a3()
        if a is not None:
            a.blick(name)
    for name in (ISOMETRIE,) + tuple(n for n, _ in BLICKE):
        menue.addAction(name, lambda n=name: blick(n))
    menue.addSeparator()
    x = menue.addAction(AUF_AUSWAHL, lambda: (a3() or _Leer).auf_auswahl())
    x.setToolTip("Senkrecht auf das gewählte Merkmal schauen und es groß in die Mitte holen")
    dm = menue.addMenu("Um 90° drehen")
    for text, taste, (g, n) in DREHEN:
        dm.addAction(f"{text}\t{taste}", lambda g=g, n=n: (a3() or _Leer).drehen(g, n))
    dm.addAction("90° um die Blickachse drehen\tStrg+Bild↑", lambda: (a3() or _Leer).drehen(0, 0, 1))
    dm.addSeparator()
    x = dm.addAction("Um Achse drehen …", lambda: drehen_fragen(a3()))
    x.setToolTip("Exakter Winkel um eine Achse des Modells (X, Y, Z) oder des Bildschirms; Alt+Pfeile drehen in "
                 "15°-Schritten")
    menue.addSeparator()
    p = QAction(PERSPEKTIVISCH, menue, checkable=True)
    p.setToolTip("Perspektivisch zeigt die Tiefe besser; orthogonal (ohne Haken) bleiben Maße vergleichbar")
    p.triggered.connect(lambda an: (a3() or _Leer).perspektive_setzen(an))
    menue.addAction(p)
    k = QAction(SCHNITTKOERPER, menue, checkable=True)
    k.setToolTip(SCHNITTKOERPER_TIPP)
    k.triggered.connect(lambda an: (a3() or _Leer).koerper_setzen(an))
    menue.addAction(k)
    r = QAction(RASTER, menue, checkable=True)       # A7 (Plan 3D-Editor 19.11.2026), in allen 3D-Fenstern
    r.setToolTip("Raster unter dem Modell (Weite passt sich der Modellgröße an, jede 5. Linie kräftiger)")
    r.triggered.connect(lambda an: (a3() or _Leer).raster_setzen(an))
    menue.addAction(r)
    x = QAction(ACHSENKREUZ, menue, checkable=True)
    x.setToolTip("Achsenkreuz X (rot), Y (grün), Z (blau) unten links; dreht sich mit dem Modell")
    x.triggered.connect(lambda an: (a3() or _Leer).achsen_setzen(an))
    menue.addAction(x)

    def vor_dem_zeigen():
        a = ansicht() if callable(ansicht) else ansicht
        p.setChecked(bool(a is not None and a.perspektive))
        k.setChecked(bool(a is not None and a.koerper_an))
        r.setChecked(bool(a is not None and getattr(a, "raster_an", False)))
        x.setChecked(bool(a is not None and getattr(a, "achsen_an", True)))
    menue.aboutToShow.connect(vor_dem_zeigen)
    return menue


AUSWAHL = "Auswahl"
AUSWAHL_TIPP = ("Körper, Fläche, Kante oder Punkt im 3D wählen: Maus darüber zeigt die Art, Klick wählt, Strg+Klick "
                "dazu/weg, Umschalt+Ziehen = Fenster. Pfeil: Filter, Auf Auswahl zoomen, Ausblenden (H), Isolieren (I), "
                "Alle einblenden (Umschalt+H), Alle wählen (Strg+A), Umkehren (Strg+I), Auswahlgruppen. Die Eigenschaften des Gewählten stehen in der Tafel im Bild.")


def auswahl_menue(menue, ansicht, vorher=None):
    """Menü „Auswahl“ füllen (in allen 3D-Fenstern gleich, CAD-Entwicklungsplan Paket 3): an/aus, Filter (Alles,
    Körper, Fläche, Kante, Punkt), Auf Auswahl zoomen, Auswahl aufheben, Ausblenden, Isolieren, Alle einblenden,
    Sichtbarkeit rückgängig/wiederholen.
    ansicht: Ansicht3D oder Funktion, die sie liefert; vorher: wird vor jeder Aktion aufgerufen (3D einblenden)."""
    from PySide6.QtGui import QActionGroup

    from .auswahl3d import FILTER

    def wahl():
        a = ansicht() if callable(ansicht) else ansicht
        if a is not None and vorher is not None:
            vorher()
        return a.wahl if a is not None else None

    def tun(name, *args):
        w = wahl()
        if w is not None:
            getattr(w, name)(*args)
    an = QAction("Auswählen", menue, checkable=True)
    an.setToolTip(AUSWAHL_TIPP)
    an.triggered.connect(lambda x: tun("setzen", x))
    menue.addAction(an)
    menue.addSeparator()
    gruppe = QActionGroup(menue)
    filter_ = {}
    for name in FILTER:
        x = QAction(f"Filter: {name}", menue, checkable=True)
        x.triggered.connect(lambda _=False, n=name: tun("setzen", True, n))
        gruppe.addAction(x)
        menue.addAction(x)
        filter_[name] = x
    menue.addSeparator()
    zoom = menue.addAction("Auf Auswahl zoomen", lambda: tun("auf_auswahl"))
    auf = menue.addAction("Auswahl aufheben" + "\tEsc", lambda: tun("aufheben"))
    # 19.11.2026: alle wählen, umkehren, Auswahlgruppen
    alle_w = menue.addAction("Alle Körper wählen" + "\tStrg+A", lambda: tun("setzen", True) or tun("alle_waehlen"))
    umk = menue.addAction("Auswahl umkehren" + "\tStrg+I", lambda: tun("umkehren"))
    umk.setToolTip("Alle anderen sichtbaren Körper wählen, die gewählten abwählen")

    def merken():
        w = wahl()
        if w is None:
            return
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(menue.parentWidget(), "Auswahlgruppe merken", "Name der Gruppe:",
                                        text=f"Gruppe {len(w.gruppen) + 1}")
        if ok:
            w.gruppe_merken(name)
    merk = menue.addAction("Als Auswahlgruppe merken …", merken)
    merk.setToolTip("Die gewählten Körper unter einem Namen merken und später mit einem Klick wieder wählen")
    gm = menue.addMenu("Auswahlgruppen")
    menue.addSeparator()
    aus = menue.addAction("Ausblenden" + "\tH", lambda: tun("ausblenden"))
    aus.setToolTip("Die gewählten Körper ausblenden (bei einer Fläche: ihren Körper)")
    iso = menue.addAction("Isolieren" + "\tI", lambda: tun("isolieren"))
    iso.setToolTip("Nur die gewählten Körper zeigen, alle anderen ausblenden")
    alle = menue.addAction("Alle einblenden" + "\tUmschalt+H", lambda: tun("alle_einblenden"))
    durch = menue.addAction("Durchsichtig schalten" + "\tT", lambda: tun("durchsichtig_schalten"))
    durch.setToolTip("Die gewählten Teile durchsichtig (bzw. wieder deckend): Innenkanten, Bohrungsränder und Teile "
                     "dahinter werden sichtbar. Nur Anzeige")
    deckend = menue.addAction("Alle deckend" + "\tUmschalt+T", lambda: tun("alle_deckend"))
    zur = menue.addAction("Sichtbarkeit: Rückgängig", lambda: tun("sicht_zurueck"))
    vor = menue.addAction("Sichtbarkeit: Wiederholen", lambda: tun("sicht_vor"))
    menue.setToolTipsVisible(True)

    def vor_dem_zeigen():
        a = ansicht() if callable(ansicht) else ansicht
        w = a.wahl if a is not None else None
        an.setChecked(bool(w is not None and w.an))
        for name, x in filter_.items():
            x.setChecked(bool(w is not None and w.filter == name))
        gewaehlt = bool(w is not None and w.an and w.gewaehlt)
        for x in (zoom, auf):
            x.setEnabled(gewaehlt)
        for x in (aus, iso, durch):
            x.setEnabled(bool(gewaehlt and w.koerper_ids()))
        deckend.setEnabled(bool(w is not None and w.durchsichtig))
        alle.setEnabled(bool(w is not None and w.versteckt))
        alle_w.setEnabled(bool(w is not None and w.elemente() is not None and len(w.elemente().koerper) > 1))
        umk.setEnabled(alle_w.isEnabled() and bool(w.an))
        merk.setEnabled(bool(gewaehlt and w.koerper_ids()))
        gm.clear()
        gruppen = dict(w.gruppen) if w is not None else {}
        gm.setEnabled(bool(gruppen))
        for name, ids in gruppen.items():
            gm.addAction(f"{name} ({len(ids)})", lambda n=name: tun("setzen", True) or tun("gruppe_waehlen", n))
        if gruppen:
            lm = gm.addMenu("Gruppe entfernen")
            for name in gruppen:
                lm.addAction(name, lambda n=name: tun("gruppe_entfernen", n))
        zur.setEnabled(bool(w is not None and w._sicht_nr > 0))
        vor.setEnabled(bool(w is not None and w._sicht_nr < len(w._sicht) - 1))
        alle.setText(f"Alle einblenden ({len(w.versteckt)})\tUmschalt+H" if w is not None and w.versteckt
                     else "Alle einblenden" + "\tUmschalt+H")
    menue.aboutToShow.connect(vor_dem_zeigen)
    return menue


def auswahl_knopf(ansicht, parent=None):
    """Knopf „Auswahl“ (Umschalter mit Menü) für die Leiste eines 3D-Fensters; folgt dem Stand der Ansicht."""
    k = QToolButton(parent)
    k.setText(AUSWAHL)
    k.setCheckable(True)
    k.setToolTip(AUSWAHL_TIPP)
    k.setPopupMode(QToolButton.MenuButtonPopup)
    k.setMenu(auswahl_menue(QMenu(k), ansicht))
    k.toggled.connect(lambda an: ansicht.wahl.setzen(an) if ansicht.wahl.an != an else None)

    def stand():
        k.blockSignals(True)
        k.setChecked(ansicht.wahl.an)
        k.blockSignals(False)
    ansicht.wahl.geaendert.connect(stand)
    return k


ACHSEN_DREHEN = (("Modellachse X", "X"), ("Modellachse Y", "Y"), ("Modellachse Z (Rohrachse)", "Z"),
                 ("Bildschirm waagrecht", "y"), ("Bildschirm senkrecht", "x"), ("Blickachse", "z"))


def drehen_fragen(a, achse=None, grad=None):
    """Exakte Winkeleingabe (360°-Navigation 19.11.2026): Achse und Winkel abfragen und die Ansicht drehen; die
    Bauteilkoordinaten ändern sich nicht. Ergebnis: True, wenn gedreht."""
    if a is None or not hasattr(a, "drehen_um"):
        return False
    if achse is None or grad is None:
        from PySide6.QtWidgets import QInputDialog
        namen = [n for n, _ in ACHSEN_DREHEN]
        wahl, ok = QInputDialog.getItem(a, "Um Achse drehen", "Achse", namen, 0, False)
        if not ok:
            return False
        grad, ok = QInputDialog.getDouble(a, "Um Achse drehen", f"Winkel um {wahl} [°] (+ = gegen den Uhrzeiger)",
                                          90.0, -3600.0, 3600.0, 2)
        if not ok:
            return False
        achse = dict(ACHSEN_DREHEN)[wahl]
    a.drehen_um(achse, grad)
    return True


class _Leer:
    """Ersatz, wenn (noch) keine 3D-Ansicht da ist: alles tut nichts."""
    @staticmethod
    def auf_auswahl():
        return False

    @staticmethod
    def drehen(*_):
        pass

    @staticmethod
    def perspektive_setzen(*_):
        pass

    @staticmethod
    def raster_setzen(*_):
        pass

    @staticmethod
    def achsen_setzen(*_):
        pass

    @staticmethod
    def koerper_setzen(*_):
        pass


class FlussLayout(QLayout):
    """Knöpfe nebeneinander; reicht die Breite nicht, geht es in der nächsten Zeile weiter, statt die Knöpfe zu
    quetschen (Verbesserungsplan 06.11.2026, E1: „spektiv“, „nittkör“ in schmalen 3D-Fenstern)."""

    def __init__(self, parent=None, abstand=6):
        super().__init__(parent)
        self._teile, self._abstand = [], abstand
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._teile.append(item)

    def count(self):
        return len(self._teile)

    def itemAt(self, i):
        return self._teile[i] if 0 <= i < len(self._teile) else None

    def takeAt(self, i):
        return self._teile.pop(i) if 0 <= i < len(self._teile) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, breite):
        return self._legen(QRect(0, 0, breite, 0), nur_messen=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._legen(rect)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        g = QSize()
        for t in self._teile:
            g = g.expandedTo(t.minimumSize())
        m = self.contentsMargins()
        return g + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _legen(self, rect, nur_messen=False):
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, zeile = r.x(), r.y(), 0
        for t in self._teile:
            if t.widget() is not None and t.widget().isHidden():
                continue
            g = t.sizeHint()
            if x > r.x() and x + g.width() > r.right() + 1:
                x, y, zeile = r.x(), y + zeile + self._abstand, 0
            if not nur_messen:
                t.setGeometry(QRect(QPoint(x, y), g))
            x += g.width() + self._abstand
            zeile = max(zeile, g.height())
        return y + zeile - rect.y() + m.bottom()


def aussehen_menue(menue):
    """Menü „Aussehen“ (V2): Material, Licht, Hintergrund (je eine Auswahl) und Schatten ein/aus. Gilt sofort in allen
    3D-Ansichten und wird für diesen Arbeitsplatz gemerkt (dieselben Einstellungen wie Einstellungen → 3D-Ansicht)."""
    from . import ansicht3d, visualisierung
    from PySide6.QtGui import QActionGroup
    teile = (("Material", "ansicht3d_material", visualisierung.MATERIALIEN),
             ("Licht", "ansicht3d_licht", visualisierung.LICHTPROFILE),
             ("Hintergrund", "ansicht3d_hintergrund", visualisierung.HINTERGRUENDE))
    aktionen = {}
    for titel, name, werte in teile:
        um = menue.addMenu(titel)
        gruppe = QActionGroup(um)
        for wert in werte:
            act = um.addAction(wert, lambda n=name, w=wert: ansicht3d.aussehen_setzen({n: w}, merken=True))
            act.setCheckable(True)
            gruppe.addAction(act)
            aktionen[(name, wert)] = act
    schatten = menue.addAction("Schatten unter dem Modell")
    schatten.setCheckable(True)
    schatten.toggled.connect(lambda an: ansicht3d.aussehen_setzen({"ansicht3d_schatten": "ja" if an else "nein"},
                                                                 merken=True))
    # Kanten und Durchsicht (Auftrag Kantenvisualisierung, 20.11.2026): dieselben Einstellungen wie Einstellungen →
    # 3D-Ansicht und Navigation → Kanten und Durchsicht
    km = menue.addMenu("Kanten und Durchsicht")
    schalter = {}
    for name, text, tipp in (
            ("ansicht3d_kanten", "Körperkanten zeigen", "Kanten aus dem Knickwinkel der Flächen (keine Netzdreiecke)"),
            ("ansicht3d_verdeckt", "Verdeckte Kanten gestrichelt",
             "In allen Darstellungen mit Kanten: was hinter einer Wand liegt, hell gestrichelt statt weggelassen"),
            ("ansicht3d_innenkanten", "Innenkanten blau",
             "Kanten der Rohr-Innenwand (Wandstärke, Bohrungsränder innen) blau, damit sie sich von außen abheben")):
        act = km.addAction(text)
        act.setCheckable(True)
        act.setToolTip(tipp)
        act.toggled.connect(lambda an, n=name: ansicht3d.aussehen_setzen({n: "ja" if an else "nein"}, merken=True))
        schalter[name] = act
    km.addSeparator()
    for titel, name, werte in (("Kantenfarbe", "ansicht3d_kantenfarbe", visualisierung.KANTENFARBEN),
                               ("Kantenstärke", "ansicht3d_kantenstaerke", visualisierung.KANTENSTAERKEN),
                               ("Kantenwinkel", "ansicht3d_kantenwinkel", {f"{w}°": float(w) for w in KANTENWINKEL}),
                               ("Deckkraft durchsichtiger Teile", "ansicht3d_deckkraft",
                                {f"{w} %": float(w) for w in DECKKRAFT})):
        um = km.addMenu(titel)
        gruppe = QActionGroup(um)
        for text, wert in werte.items():
            w = text if name in ("ansicht3d_kantenfarbe", "ansicht3d_kantenstaerke") else wert
            act = um.addAction(text, lambda n=name, w=w: ansicht3d.aussehen_setzen({n: w}, merken=True))
            act.setCheckable(True)
            gruppe.addAction(act)
            aktionen[(name, w)] = act
    km.setToolTipsVisible(True)

    def vor_dem_zeigen():
        jetzt = visualisierung.aktuell()
        for (name, wert), act in aktionen.items():
            act.setChecked(jetzt[name] == wert if isinstance(wert, str) else abs(float(jetzt[name]) - wert) < 0.01)
        schatten.blockSignals(True)
        schatten.setChecked(visualisierung.schatten_an())
        schatten.blockSignals(False)
        for name, act in schalter.items():
            act.blockSignals(True)
            act.setChecked(jetzt[name] == "ja")
            act.blockSignals(False)
    menue.aboutToShow.connect(vor_dem_zeigen)
    return menue


KANTENWINKEL = (10, 15, 20, 25, 30, 40, 50, 60)
DECKKRAFT = (15, 25, 32, 50, 70)
SCHNELL_SCHNITTE = (("Quer zur Rohrachse (Mitte)", "Z"), ("Längs senkrecht (Mitte)", "X"),
                    ("Längs waagrecht (Mitte)", "Y"))
EXPLOSION_STUFEN = (0.0, 0.5, 1.0, 1.5, 2.0)


class SchnittDialog(QDialog):
    """V6: bis zu drei Schnittebenen einstellen (Richtung, Lage, Neigung, Seite); wirkt sofort, nur Anzeige."""

    def __init__(self, ansicht, parent=None):
        super().__init__(parent or ansicht)
        from PySide6.QtWidgets import QCheckBox, QDoubleSpinBox, QGridLayout, QLabel, QSlider
        from . import schnitt_explosion
        self.setWindowTitle("Schnittansicht")
        self.ansicht = ansicht
        lay = QGridLayout(self)
        lay.addWidget(QLabel("Bis zu drei Ebenen. Nur Anzeige: Teil, Konturen, Export und Kalkulation bleiben "
                             "genau gleich."), 0, 0, 1, 6)
        for sp, t in enumerate(("an", "Richtung", "Lage", "", "Neigung °", "andere Seite")):
            lay.addWidget(QLabel(t), 1, sp)
        self.zeilen = []
        alt = list(ansicht.schnittebenen)
        for nr in range(schnitt_explosion.MAX_EBENEN):
            e = alt[nr] if nr < len(alt) else {}
            an = QCheckBox()
            an.setChecked(nr < len(alt))
            richtung = QComboBox()
            richtung.addItems(list(schnitt_explosion.RICHTUNGEN))
            achsen = list(schnitt_explosion.RICHTUNGEN.values())
            richtung.setCurrentIndex(achsen.index(e.get("achse", achsen[nr]))
                                     if e.get("achse", achsen[nr]) in achsen else 0)
            lage = QSlider(Qt.Horizontal)
            lage.setRange(0, 1000)
            lage.setValue(int(round(e.get("anteil", 0.5) * 1000)))
            wert = QLabel()
            neigung = QDoubleSpinBox()
            neigung.setRange(-80.0, 80.0)
            neigung.setSingleStep(5.0)
            neigung.setValue(float(e.get("neigung", 0.0)))
            seite = QCheckBox()
            seite.setChecked(bool(e.get("umkehren")))
            for sp, w in enumerate((an, richtung, lage, wert, neigung, seite)):
                lay.addWidget(w, 2 + nr, sp)
            for sig in (an.toggled, richtung.currentIndexChanged, lage.valueChanged, neigung.valueChanged,
                        seite.toggled):
                sig.connect(self.anwenden)
            self.zeilen.append((an, richtung, lage, wert, neigung, seite))
        self.wand = QLabel()
        lay.addWidget(self.wand, 5, 0, 1, 6)
        aus = QPushButton("Alle aus")
        aus.clicked.connect(lambda: [z[0].setChecked(False) for z in self.zeilen])
        zu = QPushButton("Schließen")
        zu.clicked.connect(self.close)
        lay.addWidget(aus, 6, 4)
        lay.addWidget(zu, 6, 5)
        self.anwenden()

    def ebenen(self):
        from . import schnitt_explosion
        achsen = list(schnitt_explosion.RICHTUNGEN.values())
        return [dict(achse=achsen[r.currentIndex()], anteil=lg.value() / 1000.0, neigung=ng.value(),
                     umkehren=se.isChecked()) for an, r, lg, _, ng, se in self.zeilen if an.isChecked()]

    def anwenden(self, *_):
        a = self.ansicht
        a.schnittebenen_setzen(self.ebenen())
        m = a.voll
        for an, r, lg, wert, ng, se in self.zeilen:
            if m is None:
                wert.setText("")
                continue
            i = r.currentIndex()
            achse = "ZXY"[i]
            k = "XYZ".index(achse)
            wert.setText(f"{m.min[k] + (m.max[k] - m.min[k]) * lg.value() / 1000.0:.1f} mm")
        hw = a.anzeige_hinweis()
        self.wand.setText(hw or "Kein Schnitt aktiv.")


def ansicht_speichern(ansicht, pfad=None):
    """V6: Ansicht, wie gerade zu sehen (mit Schnitt/Explosion und Hinweis), als PNG oder PDF speichern. Ohne pfad
    fragt ein Dialog. Ergebnis: Pfad oder None."""
    if pfad is None:
        from PySide6.QtWidgets import QFileDialog
        pfad, _ = QFileDialog.getSaveFileName(ansicht, "Ansicht speichern", "Ansicht.png",
                                              "Bild (*.png);;PDF (*.pdf)")
        if not pfad:
            return None
    bild = ansicht.grab()
    if pfad.lower().endswith(".pdf"):
        from PySide6.QtCore import QMarginsF, QRectF
        from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter
        w = QPdfWriter(pfad)
        w.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(12, 12, 12, 12)))
        w.setResolution(150)
        p = QPainter(w)
        try:
            r = p.viewport()
            titel = " · ".join(t for t in (ansicht.titel, ansicht.anzeige_hinweis()) if t)
            p.drawText(QRectF(0, 0, r.width(), 40), Qt.AlignLeft | Qt.AlignVCenter, titel or "3D-Ansicht")
            ziel = QRectF(0, 50, r.width(), r.height() - 50)
            sk = min(ziel.width() / max(1, bild.width()), ziel.height() / max(1, bild.height()))
            p.drawPixmap(QRectF(0, 50, bild.width() * sk, bild.height() * sk), bild, QRectF(bild.rect()))
        finally:
            p.end()
    else:
        if not pfad.lower().endswith(".png"):
            pfad += ".png"
        bild.save(pfad, "PNG")
    return pfad


def _holer(ansicht, vorher=None):
    """ansicht: Ansicht3D oder Funktion, die sie liefert (Teile-Editor, dort kann sie noch fehlen). Ergebnis: Funktion,
    die bei jedem Aufruf die Ansicht liefert (oder None); vorher wird davor aufgerufen (z. B. 3D einblenden)."""
    def hol():
        a = ansicht() if callable(ansicht) else ansicht
        if a is not None and vorher is not None:
            vorher()
        return a
    return hol


def _mit(hol, tun):
    a = hol()
    return tun(a) if a is not None else None


def schnitt_menue(menue, ansicht, vorher=None):
    """Menü „Schnitt“ (V6): schnelle Schnitte durch die Mitte, Einstellen (bis zu drei Ebenen) und Aus. ansicht:
    Ansicht3D oder Funktion, die sie liefert."""
    hol = _holer(ansicht, vorher)
    menue.addAction("Kein Schnitt", lambda: _mit(hol, lambda a: a.schnittebenen_setzen([])))
    for text, achse in SCHNELL_SCHNITTE:
        menue.addAction(text, lambda x=achse: _mit(hol, lambda a: a.schnittebenen_setzen([dict(achse=x, anteil=0.5)])))
    menue.addSeparator()

    def einstellen(a):
        d = getattr(a, "_schnitt_dialog", None)
        if d is None:
            d = a._schnitt_dialog = SchnittDialog(a, a.window())
        d.show()
        d.raise_()
    menue.addAction("Schnitt einstellen … (bis zu 3 Ebenen, kippbar)", lambda: _mit(hol, einstellen))
    menue.addAction("Ansicht als Bild/PDF speichern …", lambda: _mit(hol, ansicht_speichern))
    return menue


def _fix_umschalten(a):
    ids = list(a.wahl.koerper_ids()) if a.wahl.an else []
    if ids:
        a.explo.fixieren(ids, not all(k in a.explo.fix for k in ids))
        a.explosion_anwenden()


def _explo_aus(a):
    """Explosion ganz aus: Stärke 0 und eigener Versatz weg (Rückgängig im Explosionsfenster)."""
    if a.explo.aktiv():
        a.explo.zuruecksetzen()
        a.explo.faktor = 0.0
    a.explosion_anwenden()


def explosion_menue(menue, ansicht, vorher=None):
    """Menü „Explosion“ (V6): Körper der Baugruppe/des Satzes auseinanderziehen, nur Anzeige."""
    from PySide6.QtGui import QActionGroup
    hol = _holer(ansicht, vorher)
    gruppe = QActionGroup(menue)
    aktionen = {}
    for f in EXPLOSION_STUFEN:
        act = menue.addAction("Aus" if not f else f"{f:.1f}×", lambda f=f: _mit(hol, lambda a: a.explosion_setzen(f)))
        act.setCheckable(True)
        gruppe.addAction(act)
        aktionen[f] = act
    menue.addSeparator()

    def fenster(a):
        from . import explosion_dialog
        return explosion_dialog.zeigen(a)
    menue.addAction("Explosion einstellen … (Richtung, Ebenen, Teile ziehen, Animation, Ansichten)",
                    lambda: _mit(hol, fenster))
    for text, art in (("Animation: auseinander", "auseinander"), ("Animation: zusammen", "zusammen"),
                      ("Animation: Montagereihenfolge", "montage")):
        menue.addAction(text, lambda art=art: _mit(hol, lambda a: a.explosion_animieren(art)))
    menue.addAction("Gewählte Teile fixieren/lösen", lambda: _mit(hol, _fix_umschalten))
    menue.addAction("Explosion zurücksetzen (alle Teile)", lambda: _mit(hol, _explo_aus))
    menue.addSeparator()
    menue.addAction("Explosionszeichnung mit Stückliste (PDF/Bild) …",
                    lambda: _mit(hol, lambda a: fenster(a).zeichnung()))
    menue.addAction("Ansicht als Bild/PDF speichern …", lambda: _mit(hol, ansicht_speichern))

    def zeigen():
        a = ansicht() if callable(ansicht) else ansicht
        for f, act in aktionen.items():
            act.setChecked(a is not None and abs(a.explosion - f) < 1e-6 and bool(f or not a.explo.aktiv()))
    menue.aboutToShow.connect(zeigen)
    return menue


def ansicht_knoepfe(ansicht, parent=None, vorher=None):
    """Knöpfe Aussehen (V2), Schnitt und Explosion (V6) – dieselben in allen Editoren (Rohr, Blech, Baugruppe, Satz
    und alle 3D-Fenster). ansicht: Ansicht3D oder Funktion, die sie liefert (Teile-Editor); vorher: vor jeder Aktion
    (z. B. 3D einblenden). Ergebnis: (aussehen, schnitt, explosion); stellen sich selbst nach der Ansicht."""
    hol = _holer(ansicht, vorher)
    aussehen = QToolButton(parent)
    aussehen.setText("Aussehen")
    aussehen.setToolTip("Material (Rohstahl, Edelstahl, Aluminium, Lackiert, Gebürstet, Matt), Lichtprofil, "
                        "Hintergrund und Schatten für alle 3D-Ansichten dieses Arbeitsplatzes. Nur Anzeige: "
                        "Konturfarben, Teil und Kalkulation bleiben.")
    aussehen.setPopupMode(QToolButton.InstantPopup)
    aussehen.setMenu(aussehen_menue(QMenu(aussehen)))
    schnitt = QToolButton(parent)
    schnitt.setText("Schnitt")
    schnitt.setCheckable(True)
    schnitt.setToolTip("Schnittansicht: Klick quer zur Rohrachse ein/aus; Pfeil: längs, bis zu drei Ebenen, kippbar, "
                       "Wandstärke an der Schnittstelle. Nur Anzeige.")
    schnitt.setPopupMode(QToolButton.MenuButtonPopup)
    schnitt.setMenu(schnitt_menue(QMenu(schnitt), ansicht, vorher))
    explosion = QToolButton(parent)
    explosion.setText("Explosion")
    explosion.setCheckable(True)
    explosion.setToolTip("Explosionsansicht (Baugruppe/Satz): Teile auseinanderziehen. Klick 1× ein/aus; Pfeil: "
                         "Stärke. Nur Anzeige, Messen ist dabei gesperrt.")
    explosion.setPopupMode(QToolButton.MenuButtonPopup)
    explosion.setMenu(explosion_menue(QMenu(explosion), ansicht, vorher))
    verbunden = []

    def stand(*_):
        a = ansicht() if callable(ansicht) else ansicht
        if a is not None and a not in verbunden:     # Teile-Editor: Ansicht entsteht später, dann verbinden
            verbunden.append(a)
            a.gedreht.connect(stand)
        for k, an in ((schnitt, bool(a is not None and a.schnittebenen)),
                      (explosion, bool(a is not None and a.explo.aktiv()))):
            k.blockSignals(True)
            k.setChecked(an)
            k.blockSignals(False)
    schnitt.clicked.connect(lambda: (_mit(hol, lambda a: a.schnittebenen_setzen(
        [] if a.schnittebenen else [dict(achse="Z", anteil=0.5)])), stand()))
    explosion.clicked.connect(lambda: (_mit(hol, lambda a: _explo_aus(a) if a.explo.aktiv() else a.explosion_setzen(1.0)),
                                       stand()))
    for m in (schnitt.menu(), explosion.menu()):
        m.aboutToHide.connect(stand)
    stand()
    return aussehen, schnitt, explosion


class Leiste3D(QWidget):
    """Leiste unter einer 3D-Ansicht: Blick (Menü), Darstellung, Perspektive, Schnittkörper, Messen, Winkel, Maße
    löschen."""

    def __init__(self, ansicht, parent=None):
        super().__init__(parent)
        self.ansicht = ansicht
        lay = FlussLayout(self)
        self.blick_knopf = QToolButton()
        self.blick_knopf.setText("Blick")
        self.blick_knopf.setToolTip("Klick: Isometrie; Pfeil: Vorn, Hinten, Oben, Unten, Ende A, Ende B, Auf Auswahl, "
                                    "um 90° drehen (Strg + Pfeiltasten), Perspektivisch")
        self.blick_knopf.setPopupMode(QToolButton.MenuButtonPopup)
        self.blick_menue = blick_menue(QMenu(self.blick_knopf), ansicht)
        self.blick_knopf.setMenu(self.blick_menue)
        self.blick_knopf.clicked.connect(lambda: ansicht.blick(ISOMETRIE))
        lay.addWidget(self.blick_knopf)
        self.darstellung = QComboBox()
        self.darstellung.addItems(DARSTELLUNGEN)
        self.darstellung.setToolTip(DARSTELLUNG_TIPP)
        self.darstellung.currentTextChanged.connect(lambda t: ansicht.darstellung_setzen(t))
        lay.addWidget(self.darstellung)
        self.aussehen, self.schnitt, self.explosion = ansicht_knoepfe(ansicht)
        for k in (self.aussehen, self.schnitt, self.explosion):
            lay.addWidget(k)
        self.perspektive = QPushButton(PERSPEKTIVISCH)
        self.perspektive.setCheckable(True)
        self.perspektive.setToolTip(self.blick_menue.actions()[-1].toolTip())
        self.perspektive.toggled.connect(lambda an: ansicht.perspektive_setzen(an))
        lay.addWidget(self.perspektive)
        self.koerper = QPushButton(SCHNITTKOERPER)
        self.koerper.setCheckable(True)
        self.koerper.setToolTip(SCHNITTKOERPER_TIPP)
        self.koerper.toggled.connect(lambda an: ansicht.koerper_setzen(an))
        lay.addWidget(self.koerper)
        self.messen = QPushButton("Messen")
        self.messen.setCheckable(True)
        self.messen.setToolTip("Zwei Punkte anklicken: fängt Kreismitte, Kantenmitte, Ecke oder Fläche; Ergebnis mit "
                               "Kernwerten in der Mess-Tafel (kopierbar)")
        self.messen.toggled.connect(lambda an: self._messen(an, MESS_ABSTAND))
        self.winkel = QPushButton("Winkel")
        self.winkel.setCheckable(True)
        self.winkel.setToolTip("Drei Punkte anklicken, der mittlere ist der Scheitel")
        self.winkel.toggled.connect(lambda an: self._messen(an, MESS_WINKEL))
        loeschen = QPushButton("Maße löschen")
        loeschen.clicked.connect(ansicht.masse_loeschen)
        self.teil = QPushButton("Teil messen")
        self.teil.setToolTip("Rohr, Konturen und Fertigung messen (Messplan M3): Profilform, Maße, Wand, Querschnitt, "
                             "Masse, Lochabstände, Reststege gegen die Prüfregeln – nur Prüfung")
        self.teil.clicked.connect(lambda: ansicht.teil_messen())
        self.auswahl = auswahl_knopf(ansicht)
        for b in (self.messen, self.winkel, loeschen, self.teil, self.auswahl):
            lay.addWidget(b)
        # V3 (Plan 3D-Viewer 18.11.2026): verständliche Symbole, Text bleibt; Tasten im Tooltip
        from . import symbole
        for knopf, name in ((self.blick_knopf, "blick"), (self.perspektive, "perspektive"), (self.koerper, "koerper"),
                            (self.messen, "lineal"), (self.winkel, "winkel"), (loeschen, "masse_weg"),
                            (self.teil, "pruefplan")):
            knopf.setIcon(symbole.symbol(name))
        self.blick_knopf.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.blick_knopf.setToolTip(self.blick_knopf.toolTip() + ". Tasten in der 3D-Ansicht: 1 Vorn, 2 Hinten, "
                                    "3 Oben, 4 Unten, 5 Ende A, 6 Ende B, 0 Isometrie, F einpassen")
        self.einpassen = QToolButton()
        self.einpassen.setIcon(symbole.symbol("einpassen"))
        self.einpassen.setToolTip("Einpassen (F): ganzes Modell bzw. die Auswahl zeigen, Blickrichtung bleibt")
        self.einpassen.clicked.connect(lambda: ansicht.einpassen())
        lay.addWidget(self.einpassen)
        self.vorher = QPushButton("Vorher")
        self.vorher.setCheckable(True)
        self.vorher.setIcon(symbole.symbol("vorher"))
        self.vorher.setToolTip("Vorher-Nachher (V): Stand beim Öffnen gestrichelt über das geänderte Modell legen")
        self.vorher.toggled.connect(lambda an: ansicht.vorher_zeigen(an))
        lay.addWidget(self.vorher)
        ansicht.wahl.geaendert.connect(self.stand)
        ansicht.messen_geaendert.connect(self.stand)
        ansicht.gedreht.connect(self.stand)
        self.stand()

    def _messen(self, an, art):
        a = self.ansicht
        if an:
            a.messen_setzen(True, art=art)
        elif a.messen and a.mess_max and a.mess_art == art:
            a.messen_setzen(False)
        self.stand()

    def stand(self):
        """Knöpfe nach der Ansicht stellen (auch wenn ein Fenster selbst umschaltet, z. B. Naht zeichnen)."""
        a = self.ansicht
        for knopf, an in ((self.messen, a.messen and a.mess_max == 2 and a.mess_art == MESS_ABSTAND),
                          (self.winkel, a.messen and a.mess_art == MESS_WINKEL),
                          (self.perspektive, a.perspektive), (self.koerper, a.koerper_an),
                          (self.vorher, a.vorher_an)):
            knopf.blockSignals(True)
            knopf.setChecked(bool(an))
            knopf.blockSignals(False)
        self.vorher.setVisible(a.vorher_netz is not None)
        bild = a.nur_bild() if hasattr(a, "nur_bild") else False     # sofortige 3D-Vorschau: Messen gesperrt
        for knopf in (self.messen, self.winkel, self.teil):
            knopf.setEnabled(not bild)
        self.darstellung.blockSignals(True)
        self.darstellung.setCurrentText(a.darstellung)
        self.darstellung.blockSignals(False)
