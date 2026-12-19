"""Ansichtsnavigation, Filterleiste und Filter-Chips der Anfrageverwaltung (A-2026-004 Paket 4, Designkonzept
Abschnitt 2 „Ansichtsnavigation“ und „Filter“, Freigabe Patrick 03.12.2026).

Nur Anzeige und Weiterleitung: welche Anfragen in einer Ansicht stehen, entscheiden weiter AnfragenSeite.sichtbare,
anfragen_akten.filtern und anfrage_status.passt. Links stehen zwei Gruppen:
- Arbeitsliste: Neu, Meine (Ordner wie bisher), Prüfbedürftig, Kalkulation, Warten, Überfällig (Statusfilter)
- Ablage: In Bearbeitung, Erledigt, Keine Anfrage, Gelöscht (Ordner)
Neu, Meine und Erledigt stehen nur einmal (F1). Tastatur Alt+1 … Alt+0 in dieser Reihenfolge.

Über der Liste: Bearbeiter, Kunde, Priorität, Sortierung (Standard / Wichtig zuerst), „Weitere Filter“ (Daten,
Mail-Art, Zeitraum, Schnellfilter als Häkchen). Jeder aktive Filter steht als Chip mit ✕ darunter.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QToolButton,
                               QVBoxLayout, QWidget)

from . import anfrage_status as ast
from . import anfragen_akten as ak
from . import bausteine as bs
from . import design

# (Schlüssel, Text, Art): Art "ordner" = ordner_waehlen, "status" = status_waehlen
ARBEITSLISTE = (("neu", "Neu", "ordner"), ("meine", "Meine", "ordner"),
                ("pruefen", ast.FILTER["pruefen"][0], "status"), ("kalkulation", ast.FILTER["kalkulation"][0], "status"),
                ("warten", ast.FILTER["warten"][0], "status"), ("ueberfaellig", ast.FILTER["ueberfaellig"][0], "status"))
ABLAGE = ((ak.BEARBEITUNG, "In Bearbeitung", "ordner"), (ak.ERLEDIGT, "Erledigt", "ordner"),
          (ak.AUSSORTIERT, "Keine Anfrage", "ordner"), (ak.GELOESCHT, "Gelöscht", "ordner"))
ANSICHTEN = ARBEITSLISTE + ABLAGE
ART = {k: art for k, _t, art in ANSICHTEN}
TITEL = {k: t for k, t, _a in ANSICHTEN}
# schmaler als diese Seitenbreite: Navigation als Klappliste über der Liste (F5, Fenster unter 1.280 px)
SCHMAL_PX = 1100


class Eintrag:
    """Zähler/Statusknopf der früheren Leisten (seite.zaehler, seite.status_knoepfe) auf die Ansichtsnavigation
    abgebildet: text(), toolTip(), isChecked() und click() verhalten sich wie vorher. Bestehende Aufrufer und Tests
    bleiben dadurch gültig."""

    def __init__(self, seite, key, art, titel, trenner=" "):
        self.seite, self.key, self.art, self.titel, self.trenner = seite, key, art, titel, trenner
        self.n, self._tipp = 0, ""

    def setzen(self, n):
        self.n = n

    def text(self):
        return f"{self.titel}{self.trenner}{self.n}"

    def setToolTip(self, t):
        self._tipp = t
        it = self.seite.ansicht.eintraege.get(self.key)
        if it is not None and (self.art == "ordner" or ART.get(self.key) == "status"):
            it.setToolTip(0, t)

    def toolTip(self):
        return self._tipp

    def isChecked(self):
        s = self.seite
        if self.art == "status":
            return s.status_filter == self.key
        return not s.status_filter and not s.ampel_filter and s.ordner == self.key or (
            s.ampel_filter == "meine" and self.key == "meine")

    def click(self):
        return self.seite.status_waehlen(self.key) if self.art == "status" else self.seite.ordner_waehlen(self.key)


def aufbauen(seite):
    """Baut Kopf, Navigation, Filterleiste und Chips auf der Seite auf (Attribute wie bisher: suche, filter_*,
    schnell, wichtig_zuerst, zaehler, status_knoepfe). Ergebnis: (kopf, links, filter) als Widgets."""
    s = seite
    # ---------------------------------------------------------------- Kopf: Titel, Suche, Aktualisieren, ⋯
    from PySide6.QtWidgets import QLineEdit, QMenu, QPushButton
    s.suche = QLineEdit()
    s.suche.setObjectName("suchfeld")
    s.suche.setPlaceholderText("Suchen …")      # kurz: passt auch in ein schmales Feld (Layout-Rundgang)
    s.suche.setToolTip("Suchen (Strg+F) in Kunde, Betreff, Text, Projekt-/Bestell-Nr., Datei, Mail, Angebot")
    s.suche.setClearButtonEnabled(True)
    s.suche.setMinimumWidth(200)
    s.suche.textChanged.connect(lambda _t: s.liste_fuellen())
    s.heute_knopf = QPushButton("Heute")     # Lückenplan Paket 4: Fenster „Heute zu erledigen“ (heute_dialog); kurz,
    #                                          sonst macht der Knopf die Navigation und damit die Seite breiter
    s.heute_knopf.setObjectName("primaer")
    s.heute_knopf.setToolTip("Heute zu erledigen: fällige Anfragen, Kundenantworten, Wiedervorlagen, unbestätigter "
                             "Versand, Bestellungen ohne Auftrag, fehlende Angaben und Lieferantenangebote")
    s.heute_knopf.clicked.connect(lambda: s.heute_zeigen())
    s.heute_knopf.setMaximumWidth(170)              # steht über der Navigation links (Seite bleibt schmal)
    aktualisieren = QPushButton("Aktualisieren")
    aktualisieren.setToolTip("Anfragen neu lesen (F5)")
    aktualisieren.clicked.connect(lambda: s.neu_laden(eingang=True))
    mehr = QToolButton()
    mehr.setText("⋯")
    mehr.setObjectName("seitenmenue")
    mehr.setToolTip("Outlook, Heute zu erledigen, Auswertung")
    mehr.setPopupMode(QToolButton.InstantPopup)
    m = QMenu(mehr)
    m.addAction("Outlook …", s.outlook_zeigen).setToolTip("Anfragen aus dem klassischen Outlook dieses Rechners holen")
    m.addAction("Heute zu erledigen …", lambda: s.heute_zeigen()).setToolTip(s.heute_knopf.toolTip())
    m.addAction("Auswertung …", s.mitarbeiter_zeigen).setToolTip(
        "Anfragen je Woche, Zeit bis zum Angebot, je Mitarbeiter, Trefferquote")
    mehr.setMenu(m)
    s.seitenmenue = m
    kopf = bs.seitenkopf("Anfragen", "", (s.suche, aktualisieren, mehr))
    kopf.titel.hide()                   # den Titel zeigt schon der Kopf des Hauptfensters
    kopf.layout().setContentsMargins(0, 0, 0, 0)
    QShortcut(QKeySequence.Find, s, activated=lambda: (s.suche.setFocus(), s.suche.selectAll()),
              context=Qt.WidgetWithChildrenShortcut)
    QShortcut(QKeySequence("F5"), s, activated=lambda: s.neu_laden(eingang=True),
              context=Qt.WidgetWithChildrenShortcut)

    # ---------------------------------------------------------------- Navigation links (+ Klappliste schmal)
    s.ansicht = bs.ansichtsliste([("Arbeitsliste", [(k, t) for k, t, _a in ARBEITSLISTE]),
                                  ("Ablage", [(k, t) for k, t, _a in ABLAGE])],
                                 bei_wahl=lambda k: _wahl(s, k))
    s.ansicht.setMinimumWidth(120)
    s.ansicht.setMaximumWidth(170)
    s.ansicht_box = QComboBox()
    s.ansicht_box.setToolTip("Ansicht")
    for k, t, _a in ANSICHTEN:
        s.ansicht_box.addItem(t, k)
    s.ansicht_box.activated.connect(lambda i: _wahl(s, s.ansicht_box.itemData(i)))
    s.ansicht_box.setVisible(False)
    for i, (k, _t, _a) in enumerate(ANSICHTEN[:10]):
        QShortcut(QKeySequence(f"Alt+{(i + 1) % 10}"), s, activated=lambda key=k: _wahl(s, key),
                  context=Qt.WidgetWithChildrenShortcut)
    s.zaehler = {key: Eintrag(s, key, "ordner", text, "  ") for key, text in
                 (("neu", "Neu"), (ak.BEARBEITUNG, "In Bearbeitung"), (ak.ERLEDIGT, "Erledigt"), ("meine", "Meine"),
                  (ak.AUSSORTIERT, "Keine Anfrage"), (ak.GELOESCHT, "Gelöscht"))}
    s.status_knoepfe = {key: Eintrag(s, key, "status", text) for key, (text, _t) in ast.FILTER.items()}
    for key, (_t, tipp) in ast.FILTER.items():
        it = s.ansicht.eintraege.get(key)
        if it is not None and ART[key] == "status":
            it.setToolTip(0, tipp)

    # ---------------------------------------------------------------- Filterleiste über der Liste
    s.filter_bearbeiter = QComboBox()
    s.filter_bearbeiter.setToolTip("Nur Anfragen dieses Bearbeiters")
    s.filter_bearbeiter.currentIndexChanged.connect(lambda _i: s.liste_fuellen())
    s.filter_kunde = QComboBox()
    s.filter_kunde.setToolTip("Nur Anfragen dieses Kunden")
    s.filter_kunde.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    s.filter_kunde.setMinimumContentsLength(12)
    s.filter_kunde.currentIndexChanged.connect(lambda _i: s.liste_fuellen())
    s.filter_prio = QComboBox()
    s.filter_prio.addItem("Alle Prioritäten", "")
    for p in reversed(ak.PRIORITAETEN):
        s.filter_prio.addItem(ak.PRIORITAET_TEXT[p], p)
    s.filter_prio.setToolTip("Nur Anfragen dieser Priorität")
    s.filter_prio.currentIndexChanged.connect(lambda _i: s.liste_fuellen())
    s.sortierung = QComboBox()
    s.sortierung.addItem("Standard", "")
    s.sortierung.addItem("Wichtig zuerst", "wichtig")
    s.sortierung.setToolTip("Sortierung. Standard: Erledigt neueste zuerst, sonst Priorität und ältester Eingang. Wichtig zuerst: "
                            "Frist, Priorität, Mail-Art (Bestellung, Reklamation …), Kunde und Menge; die Gründe "
                            "stehen im Kopf der Anfrage")
    s.wichtig_zuerst = QToolButton(s)      # Zustand der Sortierung (bestehende Aufrufer setzen ihn direkt)
    s.wichtig_zuerst.setCheckable(True)
    s.wichtig_zuerst.hide()
    s.wichtig_zuerst.toggled.connect(lambda an: (_sortierung_zeigen(s, an), s.liste_fuellen()))
    s.sortierung.activated.connect(lambda i: s.wichtig_zuerst.setChecked(s.sortierung.itemData(i) == "wichtig"))
    s.k_weitere_filter = QToolButton()
    s.k_weitere_filter.setText("Filter ▾")
    s.k_weitere_filter.setCheckable(True)
    s.k_weitere_filter.setToolTip("Weitere Filter: Daten, Mail-Art, Zeitraum und Schnellfilter")
    s.k_dichte = QToolButton()
    s.k_dichte.setText("Tabelle")
    s.k_dichte.setCheckable(True)
    s.k_dichte.setToolTip("Kompakt: eine Zeile je Anfrage mit Spalten (wie früher); aus: Einträge mit Betreff und "
                          "Status")

    s.filter_daten = QComboBox()            # Patrick 17.11.2026: Anfragen ohne STEP (nur PDF, ohne Anhang) finden
    for text, wert in (("Alle Anfragen", ""), ("Mit STEP", "step"), ("Ohne STEP", "ohne"), ("Kunde prüfen", "pruefen")):
        s.filter_daten.addItem(text, wert)
    s.filter_daten.setToolTip("Ohne STEP: nur PDF-Zeichnung, nur DXF oder Mail ohne Anhang")
    s.filter_daten.currentIndexChanged.connect(lambda _i: s.liste_fuellen())
    from . import anfrage_art as aa
    s.filter_art = QComboBox()              # 20.11.2026 (anfrage_art): nach Mail-Art filtern
    s.filter_art.addItem("Alle Mail-Arten", "")
    s.filter_art.addItem("Unklare Erkennung", "unklar")
    s.filter_art.addItem("Keine neue Anfrage", "andere")
    for art, titel in aa.ARTEN.items():
        s.filter_art.addItem(titel, art)
    s.filter_art.setToolTip("Was für eine Mail: Anfrage, Bestellung, Reklamation, Werbung … (erkannt beim Eingang, "
                            "von Hand änderbar)")
    s.filter_art.currentIndexChanged.connect(lambda _i: s.liste_fuellen())
    s.filter_art.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    s.filter_art.setMinimumContentsLength(9)
    s.filter_zeit = QComboBox()
    from .anfragen_seite import ERLEDIGT_TAGE, SCHNELL
    for text, tage in (("Letzte 90 Tage", ERLEDIGT_TAGE), ("Letztes Jahr", 365), ("Alle", 0)):
        s.filter_zeit.addItem(text, tage)
    s.filter_zeit.setToolTip("Zeitraum für Erledigt")
    s.filter_zeit.currentIndexChanged.connect(lambda _i: (s._zaehler_setzen(), s.liste_fuellen()))

    for box, n in ((s.filter_bearbeiter, 10), (s.filter_prio, 7), (s.sortierung, 7), (s.filter_daten, 8),
                   (s.filter_zeit, 8), (s.ansicht_box, 10)):
        box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        box.setMinimumContentsLength(n)    # Bearbeiter 10: „Alle Bearbeiter“ ganz lesbar bei 1024 px (UI 3.0 U4)
    s.filter_kunde.setMinimumContentsLength(8)
    filter_ = QWidget()
    v = QVBoxLayout(filter_)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(design.ABSTAND_KLEIN)
    z1 = QHBoxLayout()
    z1.setSpacing(design.ABSTAND_KLEIN)
    z1.addWidget(s.ansicht_box)
    z1.addWidget(s.filter_bearbeiter, 1)
    z1.addWidget(s.filter_kunde, 2)
    v.addLayout(z1)
    z2 = QHBoxLayout()
    z2.setSpacing(design.ABSTAND_KLEIN)
    z2.addWidget(s.filter_prio, 1)
    z2.addWidget(s.sortierung, 1)
    z2.addWidget(s.k_weitere_filter)
    z2.addWidget(s.k_dichte)
    v.addLayout(z2)
    s.weitere_filter = QFrame()
    s.weitere_filter.setObjectName("karte")
    g = QGridLayout(s.weitere_filter)
    g.setContentsMargins(design.ABSTAND, design.ABSTAND_KLEIN, design.ABSTAND, design.ABSTAND_KLEIN)
    g.setHorizontalSpacing(design.ABSTAND)
    g.setVerticalSpacing(2)
    zeile = QHBoxLayout()
    for w in (s.filter_daten, s.filter_art, s.filter_zeit):
        zeile.addWidget(w, 1)
    g.addLayout(zeile, 0, 0, 1, 3)
    s.schnell = {}
    for i, (k, (text, tipp)) in enumerate(SCHNELL.items()):
        b = QCheckBox(text)
        b.setToolTip(tipp)
        b.toggled.connect(lambda _an: s.liste_fuellen())
        g.addWidget(b, 1 + i // 3, i % 3)
        s.schnell[k] = b
    s.weitere_filter.setVisible(False)
    s.k_weitere_filter.toggled.connect(s.weitere_filter.setVisible)
    v.addWidget(s.weitere_filter)
    s.chips = bs.chipzeile(lambda: s.filter_zuruecksetzen())
    s.k_filter_zurueck = s.chips.zurueck
    s.k_filter_zurueck.setToolTip("Schnellfilter, Suche und alle Auswahlfelder auf Vorgabe (alle Anfragen)")
    v.addWidget(s.chips)

    links = QWidget()
    lv = QVBoxLayout(links)
    lv.setContentsMargins(0, 0, 0, 0)
    lv.addWidget(s.heute_knopf)
    lv.addWidget(s.ansicht)
    return kopf, links, filter_


def _sortierung_zeigen(s, wichtig):
    s.sortierung.blockSignals(True)
    s.sortierung.setCurrentIndex(1 if wichtig else 0)
    s.sortierung.blockSignals(False)


def _wahl(s, key):
    """Wahl in der Navigation (Klick, Klappliste oder Alt+Zahl)."""
    if ART.get(key) == "status":
        if s.status_filter != key:
            s.status_waehlen(key)
    else:
        s.ordner_waehlen(key)


def nav_abgleichen(s):
    """Markierung in Navigation und Klappliste nach dem Zustand der Seite (Ordner, Statusfilter, Startseiten-Filter)."""
    if s.ampel_filter and s.ampel_filter != "meine":
        key = None
    elif s.ampel_filter == "meine":
        key = "meine"
    elif s.status_filter:
        key = s.status_filter if s.status_filter in ART else None
    else:
        key = s.ordner
    s.ansicht.waehlen(key)
    i = s.ansicht_box.findData(key) if key else -1
    s.ansicht_box.blockSignals(True)
    s.ansicht_box.setCurrentIndex(i)
    s.ansicht_box.blockSignals(False)


def zaehler_zeigen(s, z, zs):
    """Zähler an Navigation und Eintrag-Objekte; z = anfragen_akten.zaehlen, zs = anfrage_status.zaehlen."""
    for key, e in s.zaehler.items():
        e.setzen(z[key])
    for key, e in s.status_knoepfe.items():
        e.setzen(zs[key])
    for key, _t, art in ANSICHTEN:
        if key == ak.ERLEDIGT:
            n = zs["erledigt"]          # C-2026-003: derselbe Zeitraum wie die Liste
        else:
            n = (z if art == "ordner" else zs).get(key, 0)
        stufe = "fehler" if key == "ueberfaellig" else "warnung" if key == "pruefen" else "neutral"
        s.ansicht.zahl(key, n, stufe)
        i = s.ansicht_box.findData(key)
        if i >= 0:
            s.ansicht_box.setItemText(i, f"{TITEL[key]} ({n})")


def chips_zeigen(s):
    """Chips der aktiven Filter (dieselben wie filter_aktiv) mit ✕ je Filter; Startseiten-Filter ebenso."""
    eintraege = []
    if s.ampel_filter:
        eintraege.append(("ampel", f"Startseite: {s.FILTER_TEXT.get(s.ampel_filter, s.ampel_filter)}",
                          lambda: s.filter_setzen("")))
    if s.suche.text().strip():
        eintraege.append(("suche", f"Suche: {s.suche.text().strip()}", s.suche.clear))
    for name, box in (("bearbeiter", s.filter_bearbeiter), ("kunde", s.filter_kunde), ("prio", s.filter_prio),
                      ("daten", s.filter_daten), ("art", s.filter_art)):
        if box.currentIndex() > 0:
            eintraege.append((name, box.currentText(), lambda b=box: b.setCurrentIndex(0)))
    for k, b in s.schnell.items():
        if b.isChecked():
            eintraege.append(("schnell_" + k, b.text(), lambda b=b: b.setChecked(False)))
    s.chips.setzen(eintraege)
    s.k_filter_zurueck.setVisible(bool(eintraege))
    aktiv = s.filter_aktiv()
    s.k_filter_zurueck.setToolTip("Aktiv: " + ", ".join(aktiv) + " – alles auf Vorgabe" if aktiv else "")


def breite_anpassen(s, breite):
    """Schmale Seite: Navigation als Klappliste über der Liste, sonst links (Designkonzept „Adaptiv“)."""
    schmal = breite < SCHMAL_PX
    s.ansicht.setVisible(not schmal)
    s.heute_knopf.setVisible(not schmal)        # schmal: „Heute zu erledigen …“ im Menü ⋯
    s.ansicht_box.setVisible(schmal)

