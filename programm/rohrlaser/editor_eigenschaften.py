"""Eigenschaften-Feld des Teile-Editors (Plan 3D-Editor B1/B2/B5): rechts nur die Felder des gewählten Merkmals –
Kontur mit Maßbild, Ende als Karte, Teil, Schweißnaht, Biegung – statt der breiten Tabelle.

Die Werte stehen weiter in den Eingaben der Fenster (Tabellenzeilen, Felder der Enden); das Feld liest sie von dort
und schreibt jede Änderung dorthin zurück. Damit rechnen Schneidweg-Rechner und Blech-Editor wie bisher, Rückgängig
und die Herkunft (STEP / manuell) bleiben gleich. Maßfelder nehmen Rechnungen an (rechenfeld.py), z. B. „L/2“;
das Musterfeld auch „3x25“ = 3 Stück im Abstand 25.

Felder, die bei der Wahl nichts bedeuten (Winkel über Breite ohne Schrägschnitt zweiachsig, Ausklinkung ohne
Rundrohr …), erscheinen nicht.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from . import design
from . import blech, bohrbild, massbild, optimierung as opt, rechenfeld as rf, schneidweg as sw, skizze as sk, stil

BEZUG = {"mitte_a": "Mitte ab Ende A", "kante_a": "Kante ab Ende A", "mitte_b": "Mitte ab Ende B",
         "kante_b": "Kante ab Ende B"}
SCHNITT = {"": "senkrecht zur Oberfläche", "parallel": "parallel zur Konturachse (3D)"}
ROHR_SPALTEN = dict(anzahl=1, lage=5, abstand=6, seite=7, quer=8, text=12, gewinde=13)
BLECH_SPALTEN = dict(anzahl=1, x=5, y=6)


def _zelle_text(tabelle, r, c):
    it = tabelle.item(r, c)
    return it.text() if it is not None else ""


def _zelle_zahl(tabelle, r, c):
    try:
        return rf.auswerten(_zelle_text(tabelle, r, c))
    except ValueError:
        return None


class Eigenschaften(QWidget):
    """art 'rohr' oder 'blech'; dialog = SchneidwegDialog bzw. BlechDialog. zeigen(merkmal_id) baut die Felder,
    auffrischen() übernimmt geänderte Werte (nicht, solange im Feld getippt wird)."""
    duplizieren = Signal(int)
    entfernen = Signal(int)

    def __init__(self, dialog, art, parent=None):
        super().__init__(parent)
        self.d, self.art = dialog, art
        self.mid = None
        self.felder = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.titel = QLabel("<b>Eigenschaften</b>")
        lay.addWidget(self.titel)
        self.rollen = QScrollArea()
        self.rollen.setWidgetResizable(True)
        self.rollen.setFrameShape(QScrollArea.NoFrame)
        lay.addWidget(self.rollen, 1)
        self._inhalt = None
        self.zeigen(None)

    # -------------------------------------------------------------- Größen für Rechenfelder
    def groessen(self):
        d = self.d
        if self.art == "rohr":
            qs = d.qs
            laenge = d.k_laenge.value() if getattr(d, "neu", False) and hasattr(d, "k_laenge") else d.p.get("laenge")
            return dict(L=sw._z(laenge), B=qs.B, H=qs.H, D=sw._z(d.profil.get("a")), S=sw._z(d.profil.get("wand")))
        zs = (d.ergebnis or {}).get("zuschnitt") or {}
        return dict(L=sw._z(zs.get("laenge")), B=sw._z(zs.get("breite")), S=d.dicke.value())

    # -------------------------------------------------------------- Aufbau
    def zeigen(self, mid):
        self.mid = mid
        self.felder = {}
        inhalt = QWidget()
        self._form = QFormLayout(inhalt)
        self._form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self._form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        art, _, nr = (mid or "").partition(":")
        titel = "Eigenschaften"
        try:
            if art == "kontur":
                titel = self._kontur(int(nr))
            elif art == "ende" and self.art == "rohr":
                titel = self._ende(nr)
            elif art == "biegung" and self.art == "blech":
                titel = self._biegung(int(nr))
            elif art == "teil":
                titel = self._teil()
            elif art == "naht" and self.art == "rohr":
                titel = self._naht()
            elif art == "gravur" and self.art == "rohr":
                titel = "Gravur je Teil"
                self._spin("Länge je Teil", self.d.gravur, "mm")
            else:
                hinweis = QLabel("<span style='color:%s'>Merkmal im Baum, in der Skizze oder im 3D wählen; hier "
                                 "stehen dann nur seine Felder.</span>" % stil.umsetzen(stil.TEXT_GRAU))
                hinweis.setWordWrap(True)
                self._form.addRow(hinweis)
        except (IndexError, AttributeError, ValueError):
            self._form.addRow(QLabel("–"))
        self.titel.setText(f"<b>{titel}</b>")
        alt = self.rollen.takeWidget()
        if alt is not None:
            alt.deleteLater()
        self.rollen.setWidget(inhalt)
        self._inhalt = inhalt

    def auffrischen(self):
        """Nach einer Rechnung: Felder neu aufbauen, außer der Benutzer tippt gerade hier."""
        fokus = QApplication.focusWidget()
        if fokus is not None and self.isAncestorOf(fokus):
            return
        self.zeigen(self.mid)

    # -------------------------------------------------------------- Bausteine
    def _rechen(self, titel, wert, schreiben, einheit="mm", tipp="", schluessel=None):
        f = rf.RechenFeld(wert, self.groessen(), einheit)
        f.setToolTip(tipp or "Zahl oder Rechnung, z. B. L/2 (L = Teilelänge), 1960 − 150")
        f.wert_geaendert.connect(schreiben)
        zeile = QHBoxLayout()
        zeile.addWidget(f, 1)
        if einheit:
            zeile.addWidget(QLabel(einheit))
        self._form.addRow(titel, zeile)
        self.felder[schluessel or titel] = f
        return f

    def _zelle(self, titel, tabelle, r, c, einheit="mm", tipp="", text=False, muster_zu=None):
        if text:
            f = QLineEdit(_zelle_text(tabelle, r, c))
            f.editingFinished.connect(lambda: self._setzen(tabelle, r, c, f.text().strip()))
            f.setToolTip(tipp)
            self._form.addRow(titel, f)
            self.felder[titel] = f
            return f

        def schreiben(v):
            self._setzen(tabelle, r, c, rf.zahl_text(v, 3) if v is not None else "")
        f = self._rechen(titel, _zelle_zahl(tabelle, r, c), schreiben, einheit, tipp)
        if muster_zu is not None:           # Abstand Muster: „3x25“ setzt Anzahl und Abstand
            alt = f.uebernehmen

            def muster():
                m = rf.muster(f.text())
                if m:
                    self._setzen(tabelle, r, muster_zu, str(m[0]))
                    f.setText(rf.zahl_text(m[1]))
                alt()
            f.editingFinished.disconnect()
            f.editingFinished.connect(muster)
            f.setToolTip("Abstand Mitte zu Mitte; „3x25“ = 3 Stück im Abstand 25")
        return f

    @staticmethod
    def _setzen(tabelle, r, c, text):
        it = tabelle.item(r, c)
        if it is not None and it.text() != text:
            it.setText(text)            # itemChanged: das Fenster rechnet neu

    def _combo(self, titel, quelle, tipp=""):
        f = QComboBox()
        f.addItems([quelle.itemText(i) for i in range(quelle.count())])
        f.setEditable(quelle.isEditable())
        f.setCurrentText(quelle.currentText())
        f.setEnabled(quelle.isEnabled())
        f.setToolTip(tipp or quelle.toolTip())
        if f.isEditable():
            f.lineEdit().editingFinished.connect(lambda: quelle.setCurrentText(f.currentText()))
        f.activated.connect(lambda _=None: quelle.setCurrentText(f.currentText()))
        self._form.addRow(titel, f)
        self.felder[titel] = f
        return f

    def _spin(self, titel, quelle, einheit="", tipp=""):
        return self._rechen(titel, quelle.value(), lambda v: quelle.setValue(v or 0), einheit,
                            tipp or quelle.toolTip())

    def _haken(self, titel, quelle, tipp=""):
        f = QCheckBox(titel)
        f.setChecked(quelle.isChecked())
        f.setEnabled(quelle.isEnabled())
        f.setToolTip(tipp or quelle.toolTip())
        f.toggled.connect(quelle.setChecked)
        self._form.addRow("", f)
        self.felder[titel] = f
        return f

    def _bild(self, art):
        b = QLabel()
        b.setPixmap(massbild.bild(art))
        b.setAlignment(Qt.AlignCenter)
        b.setToolTip("Maßbild: welches Maß welches ist (Längsrichtung des Teils waagerecht)")
        self._form.addRow(b)

    def _knoepfe(self, r):
        zeile = QHBoxLayout()
        for text, signal, tipp in (("Duplizieren", self.duplizieren, "Zeile kopieren (Strg+D)"),
                                   ("Entfernen", self.entfernen, "Zeile entfernen (Entf)")):
            b = QPushButton(text)
            b.setToolTip(tipp)
            b.clicked.connect(lambda _=False, s=signal: s.emit(r))
            zeile.addWidget(b)
        zeile.addStretch(1)
        self._form.addRow(zeile)

    # -------------------------------------------------------------- Merkmale
    def _kontur(self, r):
        d = self.d
        t = d.tabelle
        if not 0 <= r < t.rowCount():
            raise IndexError(r)
        combo = t.cellWidget(r, 0)
        art = combo.currentText()
        self._zeile = r
        self._combo("Art", combo)
        self._bild(art)
        for i, (k, titel) in enumerate(sw.MASSE.get(art, ())):
            if k == "punkte":
                self._zelle(titel, t, r, 2 + i, text=True, tipp="Eckpunkte x,y in mm, getrennt mit Semikolon")
            elif k == "beta":
                self._zelle("Knickwinkel β", t, r, 2 + i, einheit="°")
            elif k in ("winkel", "reihen"):
                self._zelle(titel.split(" (")[0].replace(" [°]", ""), t, r, 2 + i,
                            einheit="°" if k == "winkel" else "Stück", tipp=titel)
            else:
                self._zelle(titel.split(" (")[0], t, r, 2 + i)
        if self.art == "rohr":
            self._zelle("Anzahl", t, r, ROHR_SPALTEN["anzahl"], einheit="Stück")
            self._lage(r, combo)
            self._zelle("Abstand Muster", t, r, ROHR_SPALTEN["abstand"], muster_zu=ROHR_SPALTEN["anzahl"])
            self._combo("Seite", t.cellWidget(r, ROHR_SPALTEN["seite"]))
            if not d.qs.r:
                self._zelle("Versatz quer", t, r, ROHR_SPALTEN["quer"],
                            tipp="Versatz zur Flächenmitte (+ zur nächsten Fläche hin)")
            self._rohr_eigenschaften(combo, art)
            if art in sw.MIT_GEWINDE:
                self._combo("Gewinde", t.cellWidget(r, ROHR_SPALTEN["gewinde"]))
            if art in (sw.BOHRUNG, sw.FLOWDRILL, sw.SENKUNG):
                self._ausfuehrung(r, combo, art)
            self._zelle("Bemerkung", t, r, ROHR_SPALTEN["text"], text=True,
                        tipp="erscheint in Skizze und Zeichnung")
            if art not in sw.GRAVUREN:
                self._massbezug(combo, mit_bezug=not d.qs.r)
                self._schneiden(combo)
        else:
            self._zelle("Anzahl", t, r, BLECH_SPALTEN["anzahl"], einheit="Stück")
            self._zelle("Mitte x", t, r, BLECH_SPALTEN["x"], tipp="in der Abwicklung ab links")
            self._zelle("Mitte y", t, r, BLECH_SPALTEN["y"], tipp="in der Abwicklung ab unten")
            if art in blech.DREH_ARTEN:
                eig = getattr(combo, "eig", None) or {}
                self._rechen("Drehwinkel", sw._z(eig.get("drehung")) or 0.0,
                             lambda v: self._eig_setzen(combo, "drehung", round(v, 3) % 360 if v else None), "°",
                             "Drehung der Kontur um ihre Mitte, + = gegen den Uhrzeiger; 0 = Länge waagerecht in der "
                             "Abwicklung", schluessel="Drehwinkel")
            if art in blech.BOHR_ARTEN:
                self._ausfuehrung(r, combo, art)
            if art not in sw.GRAVUREN:
                self._massbezug(combo, mit_bezug=False)
                self._schneiden(combo)
        self._knoepfe(r)
        return f"{art} · Zeile {r + 1} von {t.rowCount()}"

    # -------------------------------------------------------------- Ausführung einer Bohrung (Patrick 03.11.2026)
    def _bohr_zeile(self, r, combo, art):
        """Konturzeile als Bohrbild-Zeile für die Vorschläge (bohrbild.vorschlaege): Ø, Senk-Ø, Gewindegröße."""
        t = self.d.tabelle
        eig = getattr(combo, "eig", None) or {}
        z = dict(art={sw.FLOWDRILL: "Fließloch", sw.SENKUNG: "Senkung"}.get(art, "Bohrung"), anzahl=1,
                 d=_zelle_zahl(t, r, 2) or 0, status=bohrbild.BESTAETIGT)
        if art == sw.SENKUNG and _zelle_zahl(t, r, 3):
            z["D"] = _zelle_zahl(t, r, 3)
        g = None
        if self.art == "rohr" and art in sw.MIT_GEWINDE:
            w = t.cellWidget(r, ROHR_SPALTEN["gewinde"]).currentText()
            g = w if w and w[:1].upper() == "M" else None
        g = g or eig.get("groesse") or bohrbild.groesse(z, self._gewinde_tab())
        if g:
            z["gewinde"] = g
        return z

    def _gewinde_tab(self):
        return [(n, k) for n, k in (getattr(self.d, "gewinde", None) or ()) if isinstance(k, (int, float))]

    def _ausfuehrung(self, r, combo, art):
        """Auswahl Ausführung (★ = Vorschlag nach Gewindegröße, Wandstärke, Werkstoff) und Gewindegröße; gespeichert
        als Eigenschaft aus/groesse der Konturzeile, wirkt über das Bohrbild auf Schneidweg und Zusatzarbeiten (Rohr)
        bzw. auf den Richtpreis (Blech). Die Kontur selbst bleibt."""
        eig = getattr(combo, "eig", None) or {}
        z = self._bohr_zeile(r, combo, art)
        wand = self.groessen().get("S")
        werkstoff = (getattr(self.d, "p", None) or {}).get("werkstoff_id") if self.art == "rohr" else \
            (self.d.werkstoff.currentText() if hasattr(self.d, "werkstoff") else None)
        v = bohrbild.vorschlaege(z, wand, werkstoff, self._gewinde_tab())
        f = QComboBox()
        f.addItem("wie Konturart", "")
        for x in v:
            f.addItem(("★ " if x["rang"] == 0 else "") + x["aus"] + (" (nicht empfohlen)" if x["rang"] == 2 else ""),
                      x["aus"])
            f.setItemData(f.count() - 1, x["grund"], Qt.ToolTipRole)
        if eig.get("aus") and f.findData(eig["aus"]) < 0:
            f.addItem(eig["aus"], eig["aus"])
        f.setCurrentIndex(max(0, f.findData(eig.get("aus") or "")))
        f.setToolTip("Was aus der Bohrung wird: Gewinde schneiden, Flowdrill + Gewinde formen, Einnietmutter, Senkung "
                     "oder nur lasern. ★ = Vorschlag; die Kontur (STEP) bleibt, gerechnet wird mit der Ausführung")
        f.activated.connect(lambda _=None: self._eig_setzen(combo, "aus", f.currentData() or None))
        self._form.addRow("Ausführung", f)
        self.felder["Ausführung"] = f
        stern = next((x for x in v if x["rang"] == 0), None)
        if stern:
            hinweis = QLabel(f"★ {bohrbild.KURZ[stern['aus']]}: {stern['grund']}")
            hinweis.setWordWrap(True)
            hinweis.setStyleSheet("color: #1B6E2E")
            hinweis.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)     # umbrechen statt verbreitern
            hinweis.setMinimumHeight(hinweis.fontMetrics().lineSpacing() * 3)
            self._form.addRow("", hinweis)
            self.felder["Vorschlag"] = hinweis
        aus = eig.get("aus")
        if aus in bohrbild.MIT_GROESSE + (bohrbild.SENKEN,) and (self.art == "blech" or art not in sw.MIT_GEWINDE):
            g = QComboBox()
            g.addItem("automatisch", "")
            for n in sorted(set(bohrbild.STEIGUNG) | {n for n, _ in self._gewinde_tab()},
                            key=lambda x: bohrbild._gr_zahl(x) or 0):
                g.addItem(n, n)
            g.setCurrentIndex(max(0, g.findData(eig.get("groesse") or "")))
            g.setToolTip(f"Gewindegröße (automatisch: {z.get('gewinde') or 'nicht erkannt'})")
            g.activated.connect(lambda _=None: self._eig_setzen(combo, "groesse", g.currentData() or None))
            self._form.addRow("Gewindegröße", g)
            self.felder["Gewindegröße"] = g
        self._gewinde_zeit(z, aus or ("" if art not in sw.MIT_GEWINDE else bohrbild.GEWINDE_SCHNEIDEN), wand,
                           werkstoff)

    def _gewinde_zeit(self, z, aus, wand, werkstoff):
        """Zeit je Gewinde (Plan Gewinde mit Zeiten 16.12.2026, P4): gleiches Zeitmodell wie die Kalkulation
        (gewinde.zeit_je_gewinde), nur Anzeige; Gewinde schneiden bzw. Flowdrill + Gewinde formen."""
        from . import gewinde as gw
        from .rechnen import zahl
        if aus not in (bohrbild.GEWINDE_SCHNEIDEN, bohrbild.FLOWDRILL) or not z.get("gewinde"):
            return
        tab = getattr(self.d, "tabellen", None) or {}
        verfahren = gw.FORMEN if aus == bohrbild.FLOWDRILL else gw.SCHNEIDEN
        zeile = dict(groesse=z["gewinde"], verfahren=verfahren)
        t = gw.zeit_je_gewinde(zeile, wand, None, werkstoff, tab.get("gewinde") or (), tab.get("einstellungen") or {})
        lab = QLabel(f"{zahl(t, 1)} s je Gewinde ({z['gewinde']} {gw.VERFAHREN_TEXT[verfahren]}, Länge "
                     f"{zahl(gw.laenge(zeile, wand, tab.get('einstellungen')), 1)} mm)")
        lab.setObjectName("nebentext")
        lab.setToolTip("Grundzeit + Länge × 2 ÷ (Steigung × Drehzahl), × Werkstofffaktor. Nur für die Zeiten "
                       "(Arbeitsschritt Gewinde); der Preis bleibt € je Gewinde. Ändern in der Gewinde-Tabelle der "
                       "Zusatzarbeiten.")
        self._form.addRow("Gewindezeit", lab)
        self.felder["Gewindezeit"] = lab

    # -------------------------------------------------------------- Eigenschaften je Kontur (3E-4, wie AlmaCAM)
    def _eig_setzen(self, combo, schl, wert):
        eig = dict(getattr(combo, "eig", None) or {})
        if wert in (None, "", 0):
            eig.pop(schl, None)
        else:
            eig[schl] = wert
        if eig != (getattr(combo, "eig", None) or {}):
            combo.eig = eig
            self.d.rechnen()
            self.zeigen(self.mid)       # Lage im neuen Bezug, Felder je Wahl (Anzahl am Umfang)

    def _lage(self, r, combo):
        """Lage mit Bezugspunkt: Mitte oder Kante der Kontur, ab Ende A oder B. In der Tabelle steht immer die Mitte
        ab Ende A; mit Bezug ab Ende B bleibt der Abstand zu Ende B, wenn sich die Teilelänge ändert."""
        t = self.d.tabelle
        eig = getattr(combo, "eig", None) or {}
        bezug = eig.get("bezug") or "mitte_a"
        b = QComboBox()
        for k, text in BEZUG.items():
            b.addItem(text, k)
        b.setCurrentIndex(max(0, b.findData(bezug)))
        b.setToolTip("Bezugspunkt der Lage: Mitte oder Kante der Kontur (bei Ende A die Kante zu A hin, bei Ende B "
                     "die zu B hin), gemessen ab Ende A oder Ende B")
        b.activated.connect(lambda _=None: self._eig_setzen(combo, "bezug", "" if b.currentData() == "mitte_a"
                                                            else b.currentData()))
        self._form.addRow("Bezug der Lage", b)
        self.felder["Bezug der Lage"] = b
        L = self.groessen()["L"]
        try:
            halb = sk.laenge_x(self.d.eingaben()["konturen"][r]) / 2
        except (IndexError, KeyError, TypeError, ValueError):
            halb = 0.0
        mitte = _zelle_zahl(t, r, ROHR_SPALTEN["lage"])

        def anzeige(x):
            if x is None:
                return None
            return {"kante_a": x - halb, "mitte_b": L - x, "kante_b": L - x - halb}.get(bezug, x)

        def schreiben(v):
            x = None if v is None else {"kante_a": v + halb, "mitte_b": L - v, "kante_b": L - v - halb}.get(bezug, v)
            self._setzen(t, r, ROHR_SPALTEN["lage"], rf.zahl_text(round(x, 3), 3) if x is not None else "")
        titel = BEZUG[bezug].replace("Mitte", "Lage Mitte").replace("Kante", "Lage Kante")
        f = self._rechen(titel, anzeige(mitte), schreiben, "mm",
                         "Lage der (ersten) Kontur; leer = gleichmäßig verteilt. Rechnung möglich, z. B. L/2",
                         schluessel="Lage")
        return f

    def _rohr_eigenschaften(self, combo, art):
        d = self.d
        eig = getattr(combo, "eig", None) or {}
        self._extra_3e7(combo, art)
        if art not in sk.DREH_OHNE and art not in (sw.SCHLITZ, sw.AUSKLINKUNG, sw.V_AUSSCHNITT, sw.DURCHBRUCH):
            self._rechen("Drehwinkel", sw._z(eig.get("drehung")) or 0.0,
                         lambda v: self._eig_setzen(combo, "drehung", round(v, 3) % 360 if v else None), "°",
                         "Drehung der Kontur auf der Fläche um ihre Mitte, + = gegen den Uhrzeiger (von außen gesehen); "
                         "0 = Länge längs zum Teil", schluessel="Drehwinkel")
        if art == sw.AUSSCHNITT:        # Tiefe statt Wände/Schnittrichtung: der Umriss folgt aus dem Profil
            self._ausschnitt(combo)
            return
        if art == sw.V_AUSSCHNITT:      # Schließung und Verankerung (Plan Paket 7)
            self._v_schliessung(combo)
            return
        if (d.qs.r or d.qs.radius) and art not in sw.GRAVUREN and art != sw.FLOWDRILL:
            f = QComboBox()
            for k, text in SCHNITT.items():
                f.addItem(text, k)
            f.setCurrentIndex(max(0, f.findData(eig.get("schnitt") or "")))
            f.setToolTip("Senkrecht (2D, Standard): Strahl je Punkt senkrecht zur Oberfläche, die Innenkante der "
                         "Kontur ist maßhaltig, außen wird sie auf Rundrohr und Eckradius breiter. Parallel (3D): "
                         "ebene Schnittfläche parallel zur Achse der Kontur wie gebohrt – braucht die "
                         "3D-Schnittbearbeitung (Häkchen am Teil)")
            f.activated.connect(lambda _=None: self._eig_setzen(combo, "schnitt", f.currentData()))
            self._form.addRow("Schnittrichtung", f)
            self.felder["Schnittrichtung"] = f
        arten = sk.waende_arten(d.qs)
        if len(arten) > 1:
            w = QComboBox()
            for k in arten:
                w.addItem(sk.WAENDE[k], k)
            w.setCurrentIndex(max(0, w.findData(eig.get("wand") or "")))
            w.setToolTip("Beide Wände: dieselbe Kontur durchgehend auf der gegenüberliegenden Wand (zählt doppelt im "
                         "Schneidweg). Alle vier Seiten bzw. am Umfang verteilt: Kopien rundherum")
            w.activated.connect(lambda _=None: self._eig_setzen(combo, "wand", w.currentData()))
            self._form.addRow("Wände", w)
            self.felder["Wände"] = w
            if eig.get("wand") == "umfang":
                self._rechen("Anzahl am Umfang", sw._z(eig.get("umfang_n")) or 2,
                             lambda v: self._eig_setzen(combo, "umfang_n", max(2, int(round(v or 2)))), "Stück",
                             "so viele Konturen gleichmäßig am Umfang (z. B. 4 = alle 90°)", schluessel="Anzahl am Umfang")

    def _v_schliessung(self, combo):
        """Schließung am Scheitel und Verankerung eines V-Ausschnitts (knickrahmen.schliessung); ohne Vorgaben."""
        from . import knickrahmen as kn
        eig = getattr(combo, "eig", None) or {}
        art = eig.get("schliessung") or kn.SPITZ
        f = QComboBox()
        f.addItems(list(kn.SCHLIESSUNGEN))
        f.setCurrentText(art)
        f.setToolTip("Form des Scheitels: spitz (auf Wunsch mit Freistich), abgeschrägt (gerades Stück = Grat), "
                     "Radius symmetrisch oder asymmetrisch (Deckel aus Außenradius und Korrektur; asymmetrisch: eine "
                     "Seite gerade)")
        f.activated.connect(lambda _=None: self._eig_setzen(combo, "schliessung", "" if f.currentText() == kn.SPITZ
                                                            else f.currentText()))
        self._form.addRow("Schließung", f)
        self.felder["Schließung"] = f
        felder = []
        if art == kn.ABGESCHRAEGT:
            felder.append(("grat", "Grat", "Länge des geraden Stücks am Scheitel"))
        elif art in (kn.RADIUS_SYM, kn.RADIUS_ASYM):
            felder += [("radius", "Außenradius", "Außenradius der Biegung an der Stegwand"),
                       ("korrektur", "Korrektur", "ändert den Abstand der beiden Seiten; negativ = zur Innenfläche")]
        felder += [("anker_b", "Verankerung Breite", "Breite der Nase (Aussparung gleich groß); 0 = ohne"),
                   ("anker_h", "Verankerung Höhe", "Höhe der Nase")]
        for schl, titel, tipp in felder:
            self._rechen(titel, sw._z(eig.get(schl)) or None,
                         lambda v, schl=schl: self._eig_setzen(combo, schl, round(v, 3) if v else None), "mm", tipp,
                         schluessel=titel)

    def _ausschnitt(self, combo):
        """Eigenschaften der Ausklinkung mit einstellbarer Tiefe (CAD-Entwicklungsplan Paket 4): Form der Kontur,
        Eckradius bzw. Eckpunkte, Richtung umkehren und darunter, was aus Kontur und Tiefe am Profil wird."""
        from . import ausschnitt
        eig = getattr(combo, "eig", None) or {}
        form = ausschnitt.form(eig)
        f = QComboBox()
        f.addItems(list(ausschnitt.FORMEN))
        f.setCurrentText(form)
        f.setToolTip("Form der Kontur auf der Fläche. Rund: Maß 1 ist der Durchmesser. Langloch: Maß 1 Länge, Maß 2 "
                     "Breite. Polygon: Eckpunkte unten eintragen")
        f.activated.connect(lambda _=None: self._eig_setzen(combo, "kontur_form",
                                                            "" if f.currentText() == ausschnitt.FORMEN[0]
                                                            else f.currentText()))
        self._form.addRow("Form der Kontur", f)
        self.felder["Form der Kontur"] = f
        if form == "Rechteck":
            self._rechen("Eckradius", sw._z(eig.get("eckradius")) or 0.0,
                         lambda v: self._eig_setzen(combo, "eckradius", round(v, 3) if v else None), "mm",
                         "Ecken der Kontur gerundet (0 = scharfkantig)", schluessel="Eckradius")
        elif form == "Polygon":
            p = QLineEdit(str(eig.get("eckpunkte") or ""))
            p.setToolTip("Eckpunkte x,y in mm, getrennt mit Semikolon, z. B. 0,0; 40,0; 40,20; 0,20 (x längs, y "
                         "quer); die Kontur wird von selbst geschlossen")
            p.editingFinished.connect(lambda: self._eig_setzen(combo, "eckpunkte", p.text().strip()))
            self._form.addRow("Eckpunkte", p)
            self.felder["Eckpunkte"] = p
        u = QCheckBox("Richtung umkehren (von der Gegenseite)")
        u.setChecked(bool(eig.get("umgekehrt")))
        u.setToolTip("Aus: die Tiefe zählt von der gewählten Fläche in das Profil. An: die Kontur bleibt an ihrer "
                     "Stelle, geschnitten wird von der gegenüberliegenden Seite um die Tiefe")
        u.toggled.connect(lambda an: self._eig_setzen(combo, "umgekehrt", True if an else None))
        self._form.addRow("", u)
        self.felder["Richtung umkehren"] = u
        r = getattr(self, "_zeile", -1)
        try:
            z = self.d.eingaben()["konturen"][r]
        except (IndexError, KeyError, TypeError, ValueError):
            z = {}
        if z.get("art") != sw.AUSSCHNITT:
            return
        if z.get("fehler_as"):
            text, farbe = z["fehler_as"].replace("Ausschnitt mit Tiefe: ", ""), design.ROT
        elif z.get("laenge_as"):
            text = (("Vollständiger Durchbruch durch beide Wände" if z.get("wand") == "beide" else
                     f"Erreichte Tiefe {rf.zahl_text(z.get('tiefe_ist') or 0, 2)} mm")
                    + f", Schnittlänge {rf.zahl_text(z['laenge_as'], 1)} mm")
            text = " ".join([text + "."] + list(z.get("hinweis_as") or ()))
            farbe = design.GRUEN if not z.get("hinweis_as") else design.GELB_TEXT
        else:
            return
        info = QLabel(text)
        info.setWordWrap(True)
        info.setStyleSheet(f"color: {farbe};")
        self._form.addRow("Ergebnis", info)
        self.felder["Ergebnis"] = info

    def _massbezug(self, combo, mit_bezug=True):
        """Maßbezug und verlangte Genauigkeit je Kontur (Plan Paket 7 nach LT8.20 Kapitel 3): stehen in Prüfplan
        und CAM-Paket (Massbezuege.csv); Zeit und Preis ändern sie nicht."""
        from . import pruefplan
        eig = getattr(combo, "eig", None) or {}
        if mit_bezug:
            b = QComboBox()
            for text in pruefplan.MASSBEZUEGE:
                b.addItem(text, "" if text == pruefplan.MASSBEZUEGE[0] else text)
            b.setCurrentIndex(max(0, b.findData(eig.get("massbezug") or "")))
            b.setToolTip("Worauf sich die Lage quer bezieht, wenn die Maschine misst: Mitte der Fläche (Standard), "
                         "Kante zur vorherigen oder zur folgenden Fläche")
            b.activated.connect(lambda _=None: self._eig_setzen(combo, "massbezug", b.currentData()))
            self._form.addRow("Maßbezug", b)
            self.felder["Maßbezug"] = b
        self._rechen("Genauigkeit ±", sw._z(eig.get("genauigkeit")) or None,
                     lambda v: self._eig_setzen(combo, "genauigkeit", round(abs(v), 3) if v else None), "mm",
                     "verlangte Genauigkeit dieser Kontur (leer = Allgemeintoleranz des Prüfplans); steht in Prüfplan "
                     "und CAM-Paket", schluessel="Genauigkeit")

    def _schneiden(self, combo=None, werte=None, setzen=None):
        """Schneidfolge, Anschnitt und Mikrostege einer Kontur (Recherche 16.11.2026 V2, schneidfolge.py): Platz in
        der Folge, Stelle des Einstichs in % des Umfangs, Anzahl und Breite der Stege. Leer = automatisch bzw.
        keine. Blech-Außenkontur: werte (dict) und setzen(Schlüssel, Wert) statt der Konturzeile. Zeit und Preis
        ändern sie nicht; sie stehen im 3D (Schneidvorschau) und im CAM-Paket (Schneidfolge.csv)."""
        from . import schneidfolge as sf
        eig = werte if werte is not None else (getattr(combo, "eig", None) or {})
        schreiben = setzen or (lambda k, v: self._eig_setzen(combo, k, v))
        aussen = werte is not None
        if not aussen:
            self._rechen("Schneidfolge", sw._z(eig.get("folge")) or None,
                         lambda v: schreiben("folge", max(1, int(round(v))) if v else None), "Nr.",
                         "Platz dieser Kontur in der Schneidfolge (1 = zuerst nach dem Anfangsschnitt bzw. den "
                         "Gravuren); leer = automatisch von Ende A nach Ende B (Blech: von unten nach oben)",
                         schluessel="Schneidfolge")
        an = eig.get("anschnitt")
        self._rechen("Anschnitt", (an % 100 or 100.0) if isinstance(an, (int, float)) else None,
                     lambda v: schreiben("anschnitt", (round(v % 100, 1) or 100.0) if v is not None else None), "%",
                     "Stelle des Einstichs am Umfang der Kontur in % ab dem Anfang des Umrisses (0 bzw. 100 = Anfang); "
                     "leer = automatisch (nächste Stelle zum vorigen Einstich, kürzester Leerweg)",
                     schluessel="Anschnitt")
        if not aussen:
            f = QComboBox()
            for text, wert in (("automatisch (Einstellung)", ""), (sf.MIKROSTEGE, sf.MIKROSTEGE),
                               ("klein schneiden", sf.ZERSCHNEIDEN), ("frei fallen lassen", sf.FREI)):
                f.addItem(text, wert)
            f.setCurrentIndex(max(0, f.findData(eig.get("abfall") or "")))
            f.setToolTip("Was mit dem Abfall dieser Kontur geschieht: automatisch = ab der Länge aus den Einstellungen "
                         "(vorbelegt 100 mm) mit Mikrostegen zu gleichen Teilen festsetzen bzw. klein schneiden "
                         "(Einstellung „Abfall großer Ausschnitte“); klein schneiden = so wenige Querschnitte wie "
                         "nötig, kein Stück länger als diese Länge (kostet Schnitt und Einstich)")
            f.activated.connect(lambda _=None: schreiben("abfall", f.currentData() or None))
            self._form.addRow("Abfall", f)
            self.felder["Abfall"] = f
        self._rechen("Mikrostege", sw._z(eig.get("mikrostege")) or None,
                     lambda v: schreiben("mikrostege", max(0, int(round(v))) or None if v else None), "Stück",
                     ("Stege, die das Teil im Blech halten" if aussen else
                      "Stege, die das Abfallstück halten (fällt nicht ins Rohr bzw. kippt nicht)") +
                     "; gleichmäßig am Umfang verteilt, im 3D gelb" +
                     ("" if aussen else "; leer = automatisch (großer Abfall, siehe Abfall)"), schluessel="Mikrostege")
        if sw._z(eig.get("mikrostege")):
            self._rechen("Stegbreite", sw._z(eig.get("steg_breite")) or None,
                         lambda v: schreiben("steg_breite", round(abs(v), 2) if v else None), "mm",
                         "Breite je Mikrosteg; leer = Einstellung (vorbelegt 0,5 mm)", schluessel="Stegbreite")

    def _aussen_setzen(self, schl, wert):
        """Blech: Anschnitt/Mikrostege der Außenkontur (eingaben['aussen_schneiden'])."""
        d = self.d
        w = dict(getattr(d, "aussen_schneiden", None) or {})
        if wert in (None, "", 0):
            w.pop(schl, None)
        else:
            w[schl] = wert
        if w != (getattr(d, "aussen_schneiden", None) or {}):
            d.aussen_schneiden = w or None
            d.rechnen()
            self.zeigen(self.mid)

    def _teil_schneiden(self):
        """Vorgaben je Teil (Patrick 16.11.2026): Abfall großer Ausschnitte, Abfallschnitte am Ende und Ende mit
        Mikrostegen sichern; leer = Einstellung, eine Vorgabe der Kontur geht vor (schneidfolge.mit_teil)."""
        from . import schneidfolge as sf
        t = self._teil_werte()
        self._form.addRow(QLabel("<b>Schneiden je Teil</b>"))
        wahl = [("Abfall großer Ausschnitte", "abfall",
                 (("wie Einstellung", ""), (sf.MIKROSTEGE, sf.MIKROSTEGE), ("klein schneiden", sf.ZERSCHNEIDEN),
                  ("frei fallen lassen", sf.FREI)),
                 "Für alle Konturen dieses Teils, deren Abfall länger ist als die Grenze der Einstellungen: mit "
                 "Mikrostegen festsetzen, klein schneiden oder frei fallen lassen; eine Vorgabe an der Kontur geht vor")]
        if self.art == "rohr":
            wahl += [("Abfallschnitte am Ende", "ende_abfall", (("wie Einstellung", ""), ("ja", "ja"), ("nein", "nein")),
                      "Abfall eines Sonderanschnitts am Rohrende in Stücke schneiden (ab der Tiefe der Einstellung, "
                      "vorbelegt 20 mm)"),
                     ("Ende mit Mikrostegen sichern", "ende_sichern",
                      (("wie Einstellung", ""), ("ja", "ja"), ("nein", "nein")),
                      "Je Stück Abfall am Rohrende ein Mikrosteg, damit es nicht kippt und mit dem Kopf kollidiert")]
        for titel, schl, optionen, tipp in wahl:
            f = QComboBox()
            for text, wert in optionen:
                f.addItem(text, wert)
            f.setCurrentIndex(max(0, f.findData(t.get(schl) or "")))
            f.setToolTip(tipp)
            f.activated.connect(lambda _=None, f_=f, k_=schl: self._teil_setzen(k_, f_.currentData() or None))
            self._form.addRow(titel, f)
            self.felder[titel] = f

    def _teil_werte(self):
        from . import schneidfolge as sf
        d = self.d
        quelle = getattr(d, "_mess_extra", None) if self.art == "rohr" else d.__dict__
        w = (quelle or {}).get(sf.TEIL)
        return dict(w) if isinstance(w, dict) else {}

    def _teil_setzen(self, schl, wert):
        """Vorgabe je Teil in eingaben['teil_schneiden'] (Rohr: über die durchgereichten Eingaben)."""
        from . import schneidfolge as sf
        d = self.d
        alt = self._teil_werte()
        w = dict(alt)
        if wert in (None, ""):
            w.pop(schl, None)
        else:
            w[schl] = wert
        if w == alt:
            return
        if self.art == "rohr":
            if w:
                d._mess_extra[sf.TEIL] = w
            else:
                d._mess_extra.pop(sf.TEIL, None)
        else:
            d.teil_schneiden = w or None
        d.rechnen()
        self.zeigen(self.mid)

    def _lochmuster(self, combo):
        """Muster des Lochfelds (Plan Paket 7): Raster (Reihen × Spalten), Lochkreis auf einer Fläche oder Spirale um
        ein Rundrohr, mit den Feldern des Musters."""
        eig = getattr(combo, "eig", None) or {}
        muster = eig.get("muster") or ""
        f = QComboBox()
        f.addItem("Raster", "")
        f.addItem(sk.LOCHKREIS, sk.LOCHKREIS)
        if self.d.qs.r:
            f.addItem(sk.SPIRALE, sk.SPIRALE)
        f.setCurrentIndex(max(0, f.findData(muster)))
        f.setToolTip("Raster: Reihen quer × Spalten längs. Lochkreis: Löcher auf einem Teilkreis um die Lage der "
                     "Kontur. Spirale (Rundrohr): je Loch um einen Winkel weiter um das Rohr und längs um die "
                     "Steigung. Anzahl und Abstand der Zeile wiederholen das Muster längs")
        f.activated.connect(lambda _=None: self._eig_setzen(combo, "muster", f.currentData()))
        self._form.addRow("Muster", f)
        self.felder["Muster"] = f
        felder = []
        if muster == sk.LOCHKREIS:
            felder = [("lk_d", "Teilkreis-Ø", "mm", "Durchmesser des Kreises durch die Lochmitten"),
                      ("lk_n", "Löcher im Kreis", "Stück", "Anzahl der Löcher, gleichmäßig verteilt"),
                      ("lk_start", "Startwinkel", "°", "Lage des ersten Lochs, 0° = längs zum Teil, gegen den Uhrzeiger")]
        elif muster == sk.SPIRALE:
            felder = [("lk_n", "Löcher", "Stück", "Anzahl der Löcher entlang der Spirale"),
                      ("sp_winkel", "Winkel je Loch", "°", "so weit dreht sich die Spirale von Loch zu Loch"),
                      ("sp_steigung", "Steigung je Umdrehung", "mm", "Weg längs für eine ganze Umdrehung (360°)"),
                      ("lk_start", "Startwinkel", "°", "Lage des ersten Lochs am Umfang ab der Seite der Zeile")]
        for schl, titel, einheit, tipp in felder:
            ganz = schl == "lk_n"
            self._rechen(titel, sw._z(eig.get(schl)) or None,
                         lambda v, schl=schl, ganz=ganz: self._eig_setzen(
                             combo, schl, (max(1, int(round(v))) if ganz else round(v, 3)) if v else None),
                         einheit, tipp, schluessel=titel)

    def _extra_3e7(self, combo, art):
        """Eigenschaften aus Schritt 3E-7: Lochfeld (Langloch, versetzt), Durchbruch (Versatz am Rundrohr, Eckradius
        des Gegenrohrs), Fase der Ecken (Rechteck, Ausklinkung)."""
        eig = getattr(combo, "eig", None) or {}
        if art == sw.LOCHFELD:
            self._lochmuster(combo)
            self._rechen("Langloch-Länge", sw._z(eig.get("lang")) or None,
                         lambda v: self._eig_setzen(combo, "lang", round(v, 3) if v else None), "mm",
                         "leer = Bohrungen; sonst Langlöcher dieser Länge (Breite = Ø)", schluessel="Langloch-Länge")
            if eig.get("muster"):
                return
            f = QCheckBox("jede 2. Reihe versetzt")
            f.setChecked(bool(eig.get("versetzt")))
            f.setToolTip("Reihen quer abwechselnd um die halbe Teilung längs verschoben")
            f.toggled.connect(lambda an: self._eig_setzen(combo, "versetzt", True if an else None))
            self._form.addRow("", f)
            self.felder["versetzt"] = f
        elif art == sw.TEXT_GRAVUR:     # D5: Schrift durchschneiden statt gravieren
            f = QCheckBox("ausschneiden (Schablonenschrift mit Stegen)")
            f.setChecked(bool(eig.get("ausschneiden")))
            f.setToolTip("Text wird durchgeschnitten statt graviert: jeder Strich ein Schlitz mit Stegen, damit "
                         "Innenteile (O, A, 8 …) nicht herausfallen; zählt als Schneidweg mit Einstichen")
            f.toggled.connect(lambda an: self._eig_setzen(combo, "ausschneiden", True if an else None))
            self._form.addRow("", f)
            self.felder["ausschneiden"] = f
        elif art == sw.DURCHBRUCH:
            if self.d.qs.r:
                self._rechen("Versatz", sw._z(eig.get("versatz")) or 0.0,
                             lambda v: self._eig_setzen(combo, "versatz", round(v, 3) if v else None), "mm",
                             "Achse des Gegenrohrs quer zur Rohrachse verschoben", schluessel="Versatz")
            self._rechen("Eckradius Gegenrohr", sw._z(eig.get("r_gegen")) or 0.0,
                         lambda v: self._eig_setzen(combo, "r_gegen", round(v, 3) if v else None), "mm",
                         "nur rechteckiges Gegenrohr (Tiefe eingegeben)", schluessel="Eckradius Gegenrohr")
        elif art in sw.MIT_FASE:
            self._rechen("Fase je Ecke", sw._z(eig.get("fase")) or 0.0,
                         lambda v: self._eig_setzen(combo, "fase", round(v, 3) if v else None), "mm",
                         "Ecken gefast statt gerundet (0 = Eckradius gilt); Rechtsklick auf die Kontur: Ecken",
                         schluessel="Fase je Ecke")

    def _ende(self, s):
        d = self.d
        self._spin("Gehrungswinkel", d.winkel[s], "°", "Abweichung vom rechtwinkligen Schnitt (0 = gerade)")
        self._combo("gekippt über", d.achse[s])
        if d.achse[s].currentText() == sw.ACHSE_ZWEI:
            self._spin("Winkel über Breite", d.winkel_b[s], "°")
        if d.richtung[s].isEnabled():
            self._combo("längste Seite", d.richtung[s])
        if d.sattel[s].isEnabled() and not d.gegen.get(s):
            self._spin("Ausklinkung auf Rundrohr Ø", d.sattel[s], "mm")
        if d.gegen_knopf[s].isEnabled():
            b = QPushButton(d.gegen_knopf[s].text())
            b.setToolTip(d.gegen_knopf[s].toolTip())
            b.clicked.connect(lambda: d.gegenrohr(s))
            self._form.addRow("Gegenrohr", b)
            self.felder["Gegenrohr"] = b
            if d.gegen.get(s):
                self._gegen_felder(s)
        if getattr(d, "kontur_knopf", {}).get(s) is not None and d.kontur_knopf[s].isEnabled():
            b = QPushButton(d.kontur_knopf[s].text())
            b.setToolTip(d.kontur_knopf[s].toolTip())
            b.clicked.connect(lambda: d.endkontur(s))
            self._form.addRow("Endkontur", b)
            self.felder["Endkontur"] = b
        if d.d3.isChecked():
            self._haken("Ende in 3D", d.ende_3d[s])
        return "Anfangsschnitt (Ende A)" if s == "a" else "Endschnitt (Ende B)"

    def _gegen_felder(self, s):
        """Gegenrohr direkt im 3D-Editor ändern (Rohranschluss aus der STEP oder von Hand, Patrick 30.10.2026): Ø,
        Winkel, Versatz und beim Rundrohr die Drehung um die Rohrachse; jede Änderung rechnet die Schnittkurve neu."""
        d = self.d
        g = d.gegen.get(s) or {}

        def setzen(schl, v):
            neu = dict(d.gegen.get(s) or {})
            if schl == "d" and not v:
                return
            if v:
                neu[schl] = round(v, 3)
            else:
                neu.pop(schl, None)
            d.gegenrohr(s, neu)
        felder = [("d", "Ø Gegenrohr", "mm", "Ø (bzw. Breite quer) des Gegenrohrs"),
                  ("winkel", "Winkel zum Gegenrohr", "°", "Abweichung der Achsen von rechtwinklig (0 = rechtwinklig)"),
                  ("versatz", "Versatz", "mm", "Achse des Gegenrohrs quer zur Rohrachse verschoben (0 = mittig)")]
        if d.qs.r:
            felder.append(("drehung", "Drehung um die Rohrachse", "°",
                           "Lage des Gegenrohrs am Umfang (0 = Achse waagerecht bzw. senkrecht wie gewählt)"))
        for schl, titel, einheit, tipp in felder:
            self._rechen(titel, sw._z(g.get(schl)) or (None if schl == "d" else 0.0),
                         lambda v, k_=schl: setzen(k_, v), einheit, tipp, schluessel=f"gegen_{schl}")

    def _teil(self):
        d = self.d
        if self.art == "rohr":
            self._profil()
            self._spin("Gravur je Teil", d.gravur, "mm")
            if d.profil.get("form") in opt.RADIUS_FORMEN:
                self._radius()
            self._haken("3D-Schnittbearbeitung", d.d3)
            info = QLabel("<span style='color:%s'>%s</span>" % (stil.umsetzen(stil.TEXT_GRAU), d.info.text()))
            info.setWordWrap(True)
            self._form.addRow(info)
            self._teil_schneiden()
            return "Profil und Teil"
        self._combo("Werkstoff", d.werkstoff)
        self._spin("Dicke", d.dicke, "mm")
        self._combo("Art", d.art)
        if d.art.currentText() == "Kantteil":
            self._spin("Kantlänge", d.kantlaenge, "mm")
        elif d.form.currentText() != "Polygon":
            self._spin("Länge", d.laenge, "mm")
            self._spin("Breite", d.breite, "mm")
            self._spin("Eckradius", d.eckradius, "mm")
        self._form.addRow(QLabel("<b>Außenkontur schneiden</b>"))
        self._schneiden(werte=getattr(d, "aussen_schneiden", None) or {}, setzen=self._aussen_setzen)
        self._teil_schneiden()
        return "Teil"

    def _profil(self):
        """Profil-Einstellungen (Klick aufs Profil im 3D, Patrick 24.10.2026): neue Position Profilform, Profil,
        Werkstoff, Teilelänge und Stückzahl änderbar; bestehende Position zeigt die Profilwerte (Profil und
        Werkstoff ändert man in der Positionstabelle des Angebots)."""
        d = self.d
        neu = getattr(d, "neu", False) and hasattr(d, "k_profil")
        if neu:
            self._combo("Profilform", d.k_form)
            self._combo("Profil", d.k_profil)
            self._combo("Werkstoff", d.k_werkstoff)
            self._spin("Teilelänge", d.k_laenge, "mm")
            self._spin("Stückzahl", d.k_stueck, "Stück")
        pr, p = d.profil or {}, d.p or {}
        werte = [] if neu else [("Profil", p.get("profil_id")), ("Profilform", pr.get("form"))]
        masse = " × ".join(rf.zahl_text(pr[k]) for k in ("a", "b") if sw._z(pr.get(k)))
        werte += [("Abmessung", masse and f"{masse} mm"),
                  ("Wandstärke", sw._z(pr.get("wand")) and f"{rf.zahl_text(pr['wand'])} mm")]
        if not neu:
            kat = (d.k.werkstoffe.get(p.get("werkstoff_id")) or {}).get("kategorie") if p.get("werkstoff_id") else None
            werte += [("Werkstoff", (p.get("werkstoff_id") or "–") + (f" ({kat})" if kat else "")),
                      ("Teilelänge", sw._z(p.get("laenge")) and f"{rf.zahl_text(p['laenge'])} mm")]
        for titel, wert in werte:
            lab = QLabel(str(wert) if wert else "–")
            lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self._form.addRow(titel, lab)
            self.felder[titel] = lab
        if not neu:
            h = QLabel("<span style='color:%s'>Profil und Werkstoff ändern: in der Positionstabelle des Angebots."
                       "</span>" % stil.umsetzen(stil.TEXT_GRAU))
            h.setWordWrap(True)
            self._form.addRow(h)

    def _radius(self):
        """Außenradius (gilt im Angebot je Profil + Werkstoff): leer = Stammdaten bzw. Vorgabe nach Norm (als Platzhalter
        angezeigt)."""
        d = self.d
        step_r = getattr(d, "r_step", None)
        eigen = step_r if isinstance(step_r, (int, float)) else getattr(d, "r_aussen", None)
        f = self._rechen("Außenradius", eigen, d.radius_setzen, "mm",
                         "Radius der Außenecken für Schnittlänge, Skizze und 3D. Gilt beim Übernehmen für alle "
                         "Positionen des Angebots mit gleichem Profil und Werkstoff. Leer = Wert der Stammdaten, bei "
                         "Aluminium 0, sonst Vorgabe nach EN 10219; 0 = scharfkantig. Teile aus einer STEP-Datei "
                         "zeigen den dort gemessenen Radius, damit Skizze und 3D genau zur STEP passen.")
        alu = d.profil.get("r_aussen") == 0 and (d.k.profile.get(d.p.get("profil_id")) or {}).get("r_aussen") in (None, "")
        f.setPlaceholderText(f"{rf.zahl_text(sw.radius(d.profil))} ({'Aluminium' if alu else 'Stammdaten'})")
        return f

    def _naht(self):
        d = self.d
        self._combo("Vorgabe", d.naht_vorgabe)
        if isinstance(d.naht_winkel, QComboBox):
            self._combo("Lage", d.naht_winkel)
        else:
            self._spin("Lage", d.naht_winkel, "°")
        self._combo("Quelle", d.naht_quelle)
        return "Schweißnaht"

    def _biegung(self, i):
        t = self.d.schenkel
        if not 0 <= i < t.rowCount():
            raise IndexError(i)
        self._zelle(f"Schenkel {i + 1} außen", t, i, 0)
        self._zelle("Biegewinkel danach", t, i, 1, einheit="°", tipp="+ nach oben, − nach unten, 90 = rechter Winkel")
        self._zelle("Innenradius", t, i, 2, tipp="leer = Blechdicke")
        return f"Biegung B{i + 1}"
