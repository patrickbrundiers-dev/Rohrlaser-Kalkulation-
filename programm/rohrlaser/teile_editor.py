"""Teile-Editor (Plan S6): ein Rahmen für Rohr/Profil (Schneidweg-Rechner) und Blech/Kantteil (Blech-Editor).

Die Rechnung bleibt in den Fenstern (schneidweg.py, blech.py über SchneidwegDialog bzw. BlechDialog); der Rahmen legt
nur dazu:
- links den Merkmalsbaum (Teil, Enden, Innenkonturen, Knicke, Biegungen, Anbauteile, Schweißnaht, Gravur) mit der Herkunft
  jedes Werts: STEP (wie gemessen), manuell (von Hand, bei geänderten STEP-Werten mit „auf STEP-Wert
  zurücksetzen“) oder Vorgabe (unverändert aus den Grundwerten);
- unten die Prüfmeldungen (Fertigungsprüfung dfm.py, Fehler und Hinweise der Rechnung); ein Klick wählt das
  Merkmal und hebt die Stelle in Tabelle, Skizze und 3D-Ansicht hervor;
- oben Rückgängig/Wiederholen (QUndoStack, Strg+Z/Strg+Y) und Messen im 3D (Punkt–Punkt);
- Auswahl in Baum, Tabelle, Skizze und 3D gleich: ein Klick auf eine Kontur in der 3D-Ansicht wählt die Zeile.
Baum und Prüfmeldungen werden 150 ms nach der letzten Eingabe neu aufgebaut (beim Tippen kein Hänger); jeder
Zwischenstand ist dann ein Schritt für Rückgängig.
"""
import copy
import json
import math
import time

from PySide6.QtCore import QItemSelectionModel, QObject, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QKeySequence, QShortcut, QUndoCommand, QUndoStack
from PySide6.QtWidgets import (QComboBox, QDialogButtonBox, QDoubleSpinBox, QHeaderView, QLabel, QListWidget, QListWidgetItem, QMenu,
                               QScrollArea, QSplitter, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from . import (ansicht3d_leiste, biegerohr, dfm, editor_ausschnitt, editor_griffe, editor_kanten, einblendung, nachzeichnen_dialog, naht, rechnen, rohr3d, stil, symbole,
               tastatur)
from . import design, editor_konturwerkzeuge, funktionen, werkzeug_koerper
from . import schneidweg as sw
from . import teilefamilie as tf
from .ansicht3d import (DARSTELLUNG_TIPP, DARSTELLUNGEN, DURCHSICHTIG, MESS_WINKEL, MIT_KANTEN, SCHATTIERT,
                        Ansicht3D)
from .editor_ansicht import BEIDES, D3, SKIZZE, Ansichtsbereich
from .editor_eigenschaften import Eigenschaften
from .editor_ergebnis import Ergebnisleiste
from .menueband import Menueband
from .eingabe import RechenSpin

# Herkunft eines Merkmals: in teile_status.py ohne Qt (Audit 26.11.2026, A-01), hier unverändert weitergeführt
from .teile_status import GEAENDERT, MANUELL, STEP, VORGABE  # noqa: E402,F401


def modell_nur_step(d):
    """Halbflachoval, Elliptisch (Supportpaket 30.11.2026), Vieleckrohr (Q2): das Editor-Modell kennt nur das Hüllrechteck, die
    3D-Ansicht zeigt daher den Körper der STEP mit allen Konturen (wie beim Biegerohr)."""
    from . import ovalprofile, vieleckprofile
    return (getattr(d, "profil", None) or {}).get("form") in ovalprofile.NUR_STEP_MODELL + (vieleckprofile.FORM,)


OEFFNEN, IMPORT = "oeffnen", "import"       # Zurücksetzen auf den Ursprung (Patrick 03.11.2026)
GRUPPEN = ("Teil", "Enden", "Innenkonturen", "Knicke", "Biegungen", "Anbauteile", "Schweißnaht", "Gravur")
FARBE_HERKUNFT = {STEP: stil.GRUEN, GEAENDERT: stil.ORANGE, MANUELL: stil.TEXT, VORGABE: stil.TEXT_GRAU}
FARBE_STUFE = {dfm.FEHLER: stil.ROT, dfm.WARNUNG: stil.GELB_TEXT, dfm.HINWEIS: stil.TEXT_GRAU}
FOLGE_TAKT = 1000           # ms je Schritt beim Abspielen der Schneidvorschau
ANSICHT_ANTEIL = design.EDITOR_ANSICHT_ANTEIL     # Rohr-Editor: Anteil der Ansichten (3D und Skizze)
VERZOEGERUNG = 150          # ms nach der letzten Eingabe: Baum, Prüfmeldungen, Rückgängig-Schritt
VERZOEGERUNG_MAX = 600      # A1: höchstens so lange bei großen Teilen (1,5 × Dauer des letzten Neuaufbaus)
BAND_SYMBOL = {sw.BOHRUNG: "bohrung", sw.SENKUNG: "bohrung", sw.FLOWDRILL: "bohrung", sw.LANGLOCH: "langloch",
               sw.RECHTECK: "rechteck", sw.SCHLITZ: "ausklinkung", sw.AUSKLINKUNG: "ausklinkung",
               sw.POLYGON: "polygon", sw.SONDERKONTUR: "sonderkontur", sw.SONSTIGE: "sonderkontur",
               sw.GRAVUR: "gravur", sw.V_AUSSCHNITT: "v_ausschnitt", sw.LOCHFELD: "lochfeld",
               sw.DURCHBRUCH: "gegenrohr", sw.AUSSCHNITT: "ausklinkung"}
# Vorgaben beim Einfügen (3E-7): Lochfeld 5 × 2 Löcher Ø 8, Durchbruch halb so breit wie das Rohr
EINFUEGEN = {sw.LOCHFELD: dict(anzahl=5, d=8, abstand=25, reihen=2, teilung_q=20)}
# Bestehende Konturen, die zu einer Ausklinkung mit Tiefe werden können (Kontur als Bearbeitungsgrundlage)
ZU_AUSSCHNITT = (sw.BOHRUNG, sw.LANGLOCH, sw.RECHTECK, sw.POLYGON)


TIPP_STL = ("Das 3D-Modell, wie es die Ansicht zeigt, als STL-Datei speichern (Dreiecke, Maße in mm), "
            "z. B. für 3D-Druck oder eine schnelle Ansicht beim Kunden; für CAD bleibt STEP maßgeblich")

class Merkmal:
    """Eintrag im Merkmalsbaum. id: 'teil', 'ende:a', 'kontur:3', 'biegung:0', 'naht', 'gravur', 'anbau';
    zurueck: STEP-Wert zum Zurücksetzen vorhanden (Herkunft GEAENDERT)."""
    __slots__ = ("id", "gruppe", "text", "herkunft")

    def __init__(self, id_, gruppe, text, herkunft):
        self.id, self.gruppe, self.text, self.herkunft = id_, gruppe, text, herkunft

    def __repr__(self):
        return f"{self.id}: {self.text} [{self.herkunft}]"


def _z(v, stellen=1):
    """Zahl mit Komma, ohne Nullen am Ende (8 statt 8,0)."""
    t = f"{sw._z(v):.{stellen}f}"
    return (t.rstrip("0").rstrip(".") if "." in t else t).replace(".", ",")


def kontur_text(i, z):
    """'3. Bohrung Ø d 8 × 2 bei x = 120' (Zeile ab 0)."""
    art = z.get("art") or "?"
    masse = []
    for k, titel in sw.MASSE.get(art, ()):
        v = z.get(k)
        if v in (None, ""):
            continue
        masse.append(f"{titel.split(' (')[0]} {v if isinstance(v, str) else _z(v)}")
    n = int(sw._z(z.get("anzahl")) or 1)
    lage = ""
    if z.get("x") is not None:
        lage = f" bei x = {_z(z['x'], 0)}" + (f", y = {_z(z['y'], 0)}" if z.get("y") is not None else "")
    form = z.get("form_erkannt") if isinstance(z.get("form_erkannt"), dict) else None    # Sonderkontur: erkannte Form
    return f"{i + 1}. {art}" + (f" ({form['text']})" if form and form.get("text") else "") + \
        (f" {', '.join(masse)}" if masse else "") + (f" × {n}" if n > 1 else "") + lage


def ende_text(x):
    x = x or {}
    if isinstance(x.get("gegen"), dict) and sw._z(x["gegen"].get("d")):
        return f"auf Gegenrohr {sw.gegen_text(x['gegen'])}"
    if sw._z(x.get("sattel")):
        return f"Sattel auf Ø {_z(x['sattel'])}"
    if x.get("achse") == sw.ACHSE_ZWEI:
        return f"Schrägschnitt {_z(x.get('winkel_h'))}° / {_z(x.get('winkel_b'))}°"
    from . import endkontur
    w = sw._z(x.get("winkel"))
    kontur = endkontur.lesen(x.get("kontur"))
    if kontur and not w:                    # Endkontur (V/U/Bogen/Stufen …) aus dem Endkontur-Dialog
        return f"Endkontur {endkontur.text(kontur)}"
    erkannt = x.get("kontur_erkannt") if isinstance(x.get("kontur_erkannt"), dict) else None
    if not w and erkannt and endkontur.erkannt_text(erkannt) and x.get("umriss"):
        # komplexes Ende, als Konturart erkannt (Umriss bleibt maßgebend, Patrick 25.11.2026)
        return f"{endkontur.erkannt_text(erkannt)} (erkannt, Umriss wie STEP)"
    if not w:      # komplexes Ende aus der STEP (z. B. Ausschnitt bis ans Ende, Ecke schräg): nicht „gerade“ nennen
        return "gerade" if x.get("form") in (None, "", "gerade") else f"{x['form']} (Umriss wie STEP)"
    return f"Gehrung {_z(w)}°" + (f" {x['achse']}" if x.get("achse") else "") + (" 3D" if x.get("d3") else "")


def merkmale_rohr(e, laenge=None, step_enden=None, step_zeilen=None, naht_text=None, anbau_text=None):
    """Merkmale eines Rohrteils aus den Eingaben des Schneidweg-Rechners. step_enden / step_zeilen: je Ende
    ('a', 'b') bzw. Konturzeile True = wie gemessen, False = gemessen und von Hand geändert (fehlt = kein STEP)."""
    step_enden, step_zeilen = step_enden or {}, step_zeilen or {}

    def herkunft(stand, vorgabe=False):
        return STEP if stand is True else GEAENDERT if stand is False else VORGABE if vorgabe else MANUELL
    out = [Merkmal("teil", "Teil", f"Länge {_z(laenge)} mm" if laenge else "Länge –", MANUELL)]
    for s, titel in (("a", "Ende A"), ("b", "Ende B")):
        x = e.get(s) or {}
        gerade = not sw._z(x.get("winkel")) and not sw._z(x.get("sattel")) and not x.get("gegen")
        out.append(Merkmal(f"ende:{s}", "Enden", f"{titel}: {ende_text(x)}", herkunft(step_enden.get(s), gerade)))
    from . import knickrahmen as kn
    knick = kn.lesen(e)
    knick_herkunft = STEP if knick and str(knick.get("herkunft") or "").startswith("STEP") else MANUELL
    nr = 0
    for i, z in enumerate(e.get("konturen") or ()):
        if z.get("art") == sw.V_AUSSCHNITT:     # Knickrahmen: V-Ausschnitte in der Gruppe Knicke
            nr += 1
            out.append(Merkmal(f"kontur:{i}", "Knicke",
                               f"K{nr}: β {_z(z.get('beta'))}° bei x = {_z(z.get('x'))}, Stegwand {z.get('seite') or 'oben'}"
                               + (f", Freistich Ø {_z(z['freistich'])}" if sw._z(z.get("freistich")) else "")
                               + (", Innenwand schräg 3D" if z.get("d3") else ""), knick_herkunft))
            continue
        out.append(Merkmal(f"kontur:{i}", "Gravur" if z.get("art") == sw.GRAVUR else "Innenkonturen",
                           kontur_text(i, z), herkunft(step_zeilen.get(i))))
    if knick:
        sch = knick.get("schenkel") or []
        text = (f"Knickrahmen: {len(sch)} Schenkel " + " / ".join(_z(x) for x in sch) + " mm, "
                + ("geschlossen" if knick.get("geschlossen") else "offen")
                + (f" ({knick['herkunft']})" if knick.get("herkunft") else ""))
        out.append(Merkmal("knickrahmen", "Knicke", text, knick_herkunft))
    br = biegerohr.lesen(e)
    if br:      # Biegerohr aus dem STEP-Import: Biegedaten fest aus der Messung
        out[0] = Merkmal("teil", "Teil", f"Länge {_z(laenge)} mm gestreckt, Biegerohr" if laenge else
                         "Länge –", STEP)
        for b in biegerohr.biegungen(br):
            out.append(Merkmal(f"biegung:{b['nr'] - 1}", "Biegungen",
                               f"B{b['nr']}: L {_z(b['gerade'])} · R {_z(b['drehung'])}° · A {_z(b['winkel'])}° · "
                               f"Radius {_z(b['radius'])} (x {_z(b['x0'])}–{_z(b['x1'])} mm)", STEP))
        out.append(Merkmal("biegedaten", "Biegungen", "Biegedaten: " + biegerohr.kurz(br), STEP))
        if br.get("xyz"):
            out.append(Merkmal("xyz", "Biegungen", "XYZ: " + "; ".join(biegerohr.xyz_zeilen(br)), STEP))
    if anbau_text:
        out.append(Merkmal("anbau", "Anbauteile", anbau_text, STEP))
    if naht_text is not None:
        out.append(Merkmal("naht", "Schweißnaht", naht_text[0], naht_text[1]))
    if sw._z(e.get("gravur")):
        out.append(Merkmal("gravur", "Gravur", f"weitere Gravur {_z(e['gravur'])} mm je Teil", MANUELL))
    return out


def _zuschnitt_werte(e):
    return tuple(e.get(k) for k in ("art", "form", "punkte", "laenge", "breite", "eckradius", "kantlaenge"))


def merkmale_blech(e, step=None, start=None):
    """Merkmale eines Blechteils aus den Eingaben des Blech-Editors. step: Werte wie im STEP-Import gemessen
    (e['step'], blech.aus_step) oder None; start: Eingaben beim Öffnen eines neuen Teils (unverändert = Vorgabe)."""
    from . import blech

    def herkunft(jetzt, gemessen, vorgabe):
        if step is not None:
            return STEP if jetzt == gemessen else GEAENDERT if gemessen is not None else MANUELL
        return VORGABE if start is not None and jetzt == vorgabe else MANUELL
    s = step or {}
    st = start or {}
    kant = e.get("art") == blech.KANTTEIL
    if e.get("form") == blech.POLYGON:
        umriss = f"Polygon ({len([x for x in (e.get('punkte') or '').split(';') if x.strip()])} Punkte)"
    elif kant:
        umriss = f"Kantteil, Kantlänge {_z(e.get('kantlaenge'))} mm"
    else:
        umriss = f"Rechteck {_z(e.get('laenge'))} × {_z(e.get('breite'))} mm"
    out = [Merkmal("teil", "Teil", f"{e.get('werkstoff') or '–'} {_z(e.get('dicke'))} mm, {umriss}",
                   herkunft(_zuschnitt_werte(e) + (e.get("dicke"),),
                            _zuschnitt_werte(s) + (s.get("dicke"),) if step is not None else None,
                            _zuschnitt_werte(st) + (st.get("dicke"),)))]
    if kant:
        schenkel = e.get("schenkel") or []
        for i, x in enumerate(schenkel[:-1]):
            gem = (s.get("schenkel") or [])[i] if i < len(s.get("schenkel") or []) else None
            vor = (st.get("schenkel") or [])[i] if i < len(st.get("schenkel") or []) else None
            out.append(Merkmal(f"biegung:{i}", "Biegungen",
                               f"B{i + 1}: {_z(x.get('winkel'))}° nach Schenkel {_z(x.get('laenge'))} mm"
                               + (f", r {_z(x['radius'])}" if x.get("radius") is not None else ""),
                               herkunft(x, gem, vor)))
    else:
        for i, x in enumerate(e.get("biegelinien") or ()):
            out.append(Merkmal(f"biegung:{i}", "Biegungen", f"B{i + 1}: {_z(x.get('winkel'))}° (aus dem STEP-Import)",
                               STEP if step is not None else MANUELL))
    gem_k, vor_k = s.get("konturen") or [], st.get("konturen") or []
    for i, z in enumerate(e.get("konturen") or ()):
        out.append(Merkmal(f"kontur:{i}", "Gravur" if z.get("art") == sw.GRAVUR else "Innenkonturen",
                           kontur_text(i, z), herkunft(_kontur_kern(z), _kontur_kern(gem_k[i]) if i < len(gem_k)
                                                       else None, _kontur_kern(vor_k[i]) if i < len(vor_k) else None)))
    return out


def _kontur_kern(z):
    """Kontur ohne leere Felder (die Tabelle schreibt fehlende Maße als None)."""
    return {k: v for k, v in (z or {}).items() if v not in (None, "")} if z is not None else None


def ziele(befund):
    """Merkmale, die ein Befund betrifft: Konturzeilen, sonst Teil bzw. Biegungen."""
    if befund.zeilen:
        return [f"kontur:{i}" for i in befund.zeilen]
    if befund.regel == dfm.KANTBARKEIT:
        return ["biegung:0"]
    return ["teil"]


def ausfuehren(dialog):
    """Teile-Editor (Schneidweg-Rechner, Blech-Editor) öffnen: immer maximiert (Patrick 24.10.2026), mit Knöpfen zum
    Verkleinern; Ergebnis wie QDialog.exec()."""
    dialog.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
    dialog.setWindowFlag(Qt.WindowMinimizeButtonHint, True)
    dialog.setWindowState(dialog.windowState() | Qt.WindowMaximized)
    try:
        return dialog.exec()
    finally:
        # Plan 3D-Viewer 18.11.2026 (V1, F2): der Editor hängt am Angebotsfenster und blieb sonst bis zu dessen
        # Schließen im Speicher (je Öffnen etwa 6 MB samt 3D-Ansicht und Timern). deleteLater löscht erst, wenn die
        # Steuerung in die aufrufende Ereignisschleife zurückkehrt: der Aufrufer liest seine Ergebnisse vorher.
        dialog.deleteLater()


class _Schritt(QUndoCommand):
    """Ein Rückgängig-Schritt: Zustand vorher und nachher (das erste redo beim Ablegen ist schon geschehen)."""

    def __init__(self, rahmen, vorher, nachher):
        from .editor_arbeitsbereich import schritt_text
        super().__init__(schritt_text(vorher, nachher))        # Name im Verlauf (Plan 3D-Editor 19.11.2026, A6)
        self.rahmen, self.vorher, self.nachher, self._erst = rahmen, vorher, nachher, True

    def redo(self):
        if self._erst:
            self._erst = False
            return
        self.rahmen.zustand_setzen(self.nachher)

    def undo(self):
        self.rahmen.zustand_setzen(self.vorher)


class EditorRahmen(QObject):
    """Rahmen um ein Fenster (dialog.teiler wird eingebettet); art 'rohr' (SchneidwegDialog) oder 'blech'
    (BlechDialog). Danach dialog.editor = self: die Fenster melden jede Rechnung mit geaendert()."""

    def __init__(self, dialog, art):
        super().__init__(dialog)
        from . import tempo           # Supportpaket 24.11.2026: Abschnitt im Zeitwächter
        with tempo.abschnitt("Editor: Rahmen und 3D aufbauen"):
            self._init(dialog, art)

    def _init(self, dialog, art):
        self.d, self.art = dialog, art
        self.merkmale, self.befunde, self.gewaehlt = [], [], None
        self._still = False
        self.verlauf = QUndoStack(self)
        self.zeitgeber = QTimer(self)
        self.zeitgeber.setSingleShot(True)
        self.zeitgeber.setInterval(VERZOEGERUNG)
        self.zeitgeber.timeout.connect(self.aktualisieren)
        self._bauen()
        self._fuss_ordnen()
        self.enter_sperre = tastatur.enter_sperren(dialog)
        self.start = self.d.eingaben() if art == "blech" and getattr(dialog, "neu", False) else None
        self._letzter = self.zustand()
        self.oeffnen = copy.deepcopy(self._letzter)        # Stand beim Öffnen (Zurücksetzen, Patrick 03.11.2026)
        dialog.editor = self
        self.aktualisieren()
        self.eigenschaften.zeigen("teil")
        from .editor_arbeitsbereich import Arbeitsbereich
        self.arbeitsbereich = Arbeitsbereich(self)      # Werkzeugleiste, Reiter links, Statuszeile (A4–A9)
        # Editoren 28.11.2026: Seitenleisten wachsen beim Vergrößern mit (je 1/6 des Zuwachses), damit Merkmalsnamen
        # und Eigenschaften auf großen Bildschirmen nicht abgeschnitten werden; die Mitte behält den Großteil. Erst
        # hier, weil der Arbeitsbereich links die Reiter einsetzt (neues Teil der Leiste).
        for i, faktor in enumerate((1, 4, 1)):
            self.waagerecht.setStretchFactor(i, faktor)
        if self._einstellung(f"editor_seiten_{art}", None) is None:     # nichts von Hand gezogen: Startbreiten
            self.waagerecht.setSizes(self._seiten_start)
        self._wh_einrichten()

    # -------------------------------------------------------------- Oberfläche
    def _fuss_ordnen(self):
        """Fußleiste wie in den Dialogen (Patrick 28.11.2026, Editoren): die Hauptaktion (In Position übernehmen,
        Als Zukaufteil anlegen …) blau; beim Blech stehen DXF und Zeichnung als PDF unter „Weitere Aktionen“ (beide
        auch im Menüband unter Ausgabe)."""
        d = self.d
        ok = getattr(d, "ok_knopf", None)
        if ok is not None:
            ok.setObjectName("primaer")
            ok.setDefault(True)
            ok.style().unpolish(ok)         # der Knopf ist schon gestaltet (sizeHint beim Aufbau): neu anwenden
            ok.style().polish(ok)
        box = getattr(d, "knoepfe", None)
        selten = [k for k in (getattr(d, "dxf_knopf", None), getattr(d, "zeichnung_knopf", None))
                  if k is not None and box is not None and k in box.buttons()]
        if not selten:
            return
        from . import dialog_rahmen
        for k in selten:
            box.removeButton(k)
            k.setParent(d)
        weitere = dialog_rahmen.weitere_knopf(selten, d)
        box.addButton(weitere, QDialogButtonBox.ActionRole)
        self.weitere_knopf = weitere

    def _bauen(self):
        """Menüband oben, links Merkmale, in der Mitte die Ansichten (3D und Skizze bzw. Abwicklung), rechts das
        Ergebnis, unten Kennzahlen und Prüfmeldungen (Plan 3D-Editor 3E-1). Die Eingaben der Fenster bleiben: beim
        Rohr unter den Ansichten (aufklappbar), beim Blech links unter den Merkmalen."""
        d = self.d
        rohr = self.art == "rohr"
        self._band_bauen()
        # links Merkmalsbaum, unten Prüfmeldungen
        self.baum = QTreeWidget()
        # Rohr: Zeit und Kosten je Bearbeitung (Plan X1, bearbeitung.py) als weitere Spalten
        # A3 (Plan Phase 3 und 4): Sicherheit je Merkmal aus der Herkunft (herkunft.merkmal_sicherheit)
        # schmal als Punkt (der Merkmalsbaum ist schmal): grün = sicher, orange = prüfen, Text im Tooltip
        self.baum.setHeaderLabels(["Merkmal", "Herkunft", "Zeit [s]", "Laser [€]", "●"])
        self.baum.headerItem().setToolTip(4, "Sicherheit je Merkmal: grün = sicher (aus dem STEP gemessen oder von "
                                             "Hand), orange = prüfen (Grundwert oder geänderter STEP-Wert)")
        kopf = self.baum.header()
        kopf.setStretchLastSection(False)
        kopf.setSectionResizeMode(0, QHeaderView.Stretch)
        for spalte in range(1, self.baum.columnCount()):
            kopf.setSectionResizeMode(spalte, QHeaderView.ResizeToContents)
        self.baum.setToolTip("Merkmale des Teils. Herkunft: STEP = wie gemessen, manuell = von Hand, Vorgabe = "
                             "Grundwert. Sicherheit: sicher = gemessen oder von Hand, prüfen = Grundwert oder "
                             "geänderter STEP-Wert. Klick wählt das Merkmal in Tabelle, Skizze und 3D-Ansicht.")
        self.baum.currentItemChanged.connect(lambda neu, _: self._baum_gewaehlt(neu))
        self.baum.setContextMenuPolicy(Qt.CustomContextMenu)
        self.baum.customContextMenuRequested.connect(self._baum_menue)
        self.meldungen = QListWidget()
        self.meldungen.setWordWrap(True)
        self.meldungen.setToolTip("Prüfmeldungen der Fertigungsprüfung und der Rechnung; Klick zeigt die Stelle")
        self.meldungen.currentItemChanged.connect(lambda neu, _: self._meldung_gewaehlt(neu))
        self.meldungen.itemClicked.connect(self._meldung_gewaehlt)
        haupt = d.layout()
        teiler = d.teiler
        stelle = haupt.indexOf(teiler)
        haupt.removeWidget(teiler)
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel("<b>Merkmale</b>"))
        ll.addWidget(self.baum, 1)
        links.setMinimumWidth(200)
        d.ergebnis_bereich.setMinimumWidth(260)
        # Ansichten aus den Fenstern holen (Rohr: früher Reiter, Blech: früher untereinander rechts)
        self.ansichten = Ansichtsbereich(d.skizze, d.ansicht3d, self._einstellung("editor_ansicht", BEIDES))
        d.kontur_leiste.hide()
        self.waagerecht = QSplitter(Qt.Horizontal)
        self.waagerecht.setChildrenCollapsible(False)
        self.eigenschaften = Eigenschaften(d, self.art)
        self.eigenschaften.setMinimumWidth(260)
        self.eigenschaften.duplizieren.connect(self.duplizieren)
        self.eigenschaften.entfernen.connect(self.entfernen)
        rechts = QSplitter(Qt.Vertical)
        rechts.setChildrenCollapsible(False)
        rechts.addWidget(self.eigenschaften)
        erg_rollen = QScrollArea()          # Ergebnis-Text rollt, statt die Fensterhöhe zu erzwingen
        erg_rollen.setWidgetResizable(True)
        erg_rollen.setFrameShape(QScrollArea.NoFrame)
        erg_rollen.setWidget(d.ergebnis_bereich)
        rechts.addWidget(erg_rollen)
        rechts.setStretchFactor(0, 3)
        rechts.setStretchFactor(1, 2)
        rechts.setSizes([420, 280] if rohr else [300, 620])     # Blech: Richtwerte und Tafelbelegung brauchen Platz
        self.rechts = rechts
        if rohr:
            d.skizze_kopf.hide()
            d.bilder.hide()
            d.bilder = self.ansichten
            self.mitte = QSplitter(Qt.Vertical)
            self.mitte.setChildrenCollapsible(True)
            self.mitte.addWidget(self.ansichten)
            rollen = QScrollArea()          # schmaler Bildschirm: die Eingaben rollen statt das Fenster zu verbreitern
            rollen.setWidgetResizable(True)
            rollen.setFrameShape(QScrollArea.NoFrame)
            rollen.setWidget(d.eingabe_bereich)
            self.mitte.addWidget(rollen)
            self.tabelle_bereich = rollen
            self.mitte.setStretchFactor(0, 3)
            self.mitte.setStretchFactor(1, 2)
            self.waagerecht.addWidget(links)
            self.waagerecht.addWidget(self.mitte)
            self.waagerecht.addWidget(rechts)
            teiler.hide()
        else:
            d.bilder_teiler.hide()
            spalte = QSplitter(Qt.Vertical)
            spalte.addWidget(links)
            rollen = QScrollArea()
            rollen.setWidgetResizable(True)
            rollen.setFrameShape(QScrollArea.NoFrame)
            rollen.setWidget(d.eingabe_bereich)
            spalte.addWidget(rollen)
            spalte.setStretchFactor(0, 1)
            spalte.setStretchFactor(1, 4)
            spalte.setSizes([170, max(500, d.height() - 400)])
            d.ergebnis_bereich.layout().addStretch(1)
            self.mitte = self.ansichten
            self.tabelle_bereich = rollen
            self.waagerecht.addWidget(spalte)
            self.waagerecht.addWidget(self.ansichten)
            self.waagerecht.addWidget(rechts)
            teiler.hide()
        self.waagerecht.setStretchFactor(0, 0)
        self.waagerecht.setStretchFactor(1, 1)
        self.waagerecht.setStretchFactor(2, 0)
        breite = max(900, d.width())
        links_b, rechts_b = (300, 340) if rohr else (470, 380)     # Rohr: Merkmal lesbar neben Zeit, € und Sicherheit
        if breite > 1366:       # Editoren 28.11.2026: großer Bildschirm, Merkmalsnamen und Eigenschaften ganz lesbar
            links_b, rechts_b = links_b + (breite - 1366) // 3, rechts_b + (breite - 1366) // 4
        self._seiten_start = [links_b, breite - links_b - rechts_b, rechts_b]
        self.waagerecht.setSizes(self._seiten_start)
        if rohr:
            hoehe = max(500, d.height() - 260)
            # Entwurf 4 (UI-M3): Ansichten 62 % statt 55 % der Höhe, die Eingaben darunter rollen
            self.mitte.setSizes([int(hoehe * ANSICHT_ANTEIL), hoehe - int(hoehe * ANSICHT_ANTEIL)])
            oben = int(hoehe * ANSICHT_ANTEIL)
            # die Skizze behält ihre volle Höhe (Maße lesbar), höchstens die halbe; den Rest bekommt die 3D-Ansicht
            skizze = min(max(d.skizze.sizeHint().height(), d.skizze.minimumHeight()), oben // 2)
            self.ansichten.teiler.setSizes([oben - skizze, skizze])
        unten = QWidget()
        ul = QVBoxLayout(unten)
        ul.setContentsMargins(0, 0, 0, 0)
        self.meldung_titel = QLabel()
        ul.addWidget(self.meldung_titel)
        ul.addWidget(self.meldungen, 1)
        self.meldung_bereich = unten
        self.senkrecht = QSplitter(Qt.Vertical)
        self.senkrecht.addWidget(self.waagerecht)
        self.senkrecht.addWidget(unten)
        self.senkrecht.setStretchFactor(0, 1)
        self.senkrecht.setStretchFactor(1, 0)
        self.senkrecht.setSizes([max(400, d.height() - 140), 110])
        self.leiste_unten = Ergebnisleiste()
        self.mass = self.leiste_unten.mass
        self.leiste_unten.aufgeklappt.connect(unten.setVisible)
        unten.setVisible(False)
        haupt.insertWidget(stelle, self.leiste_unten)
        haupt.insertWidget(stelle, self.senkrecht, 1)
        haupt.insertWidget(stelle, self.band)
        a3 = self.ansicht()
        if a3 is None:
            self.werkzeug = None
        elif self.art == "blech":               # P5: Griffe der Innenkonturen am gefalteten Blech
            from .editor_griffe_blech import BlechWerkzeug
            self.werkzeug = BlechWerkzeug(self)
        else:
            self.werkzeug = editor_griffe.Werkzeug(self)
        if a3 is not None:
            a3.vorher_auto = True               # V3: erster Stand = „vorher“ (Vorher-Nachher im Rechtsklick, Taste V)
            if a3.netz is not None and a3.vorher_netz is None:
                a3.vorher_netz = a3.netz
            a3.werkzeug_setzen(self.werkzeug)
            self._darstellung_laden()
            a3.angeklickt.connect(self._3d_geklickt)
            if rohr:                        # P5.2: Hover 3D <-> Skizze/Abwicklung
                a3.ueber.connect(self._3d_ueber)
                d.skizze.ueber.connect(self._skizze_ueber)
            a3.gemessen.connect(lambda _w: self.mass.setText(a3.mess_text() or ""))
            a3.wahl.geaendert.connect(self._auswahl_stand)
            a3.wahl.aktionen = lambda gew: editor_kanten.aktionen(self, gew)     # Paket 6: Knöpfe zur Auswahl
        if rohr:
            self.pruefen_setzen()           # P3.1: unsichere Merkmale aus dem STEP-Import gelb
        self.step_netz = a3.netz if rohr and a3 is not None else None      # Rohr: Netz des STEP-Imports
        # Biegerohr: seit S6 gebogenes Modell aus den Eingaben (Griffe im 3D), die STEP bleibt per Knopf
        self.modell_step = bool(self.step_netz) and modell_nur_step(d)
        if rohr:
            d.tabelle.itemSelectionChanged.connect(self._tabelle_gewaehlt)
            d.tabelle.itemSelectionChanged.connect(self._abwicklung_auffrischen)
        else:
            d.tabelle.itemSelectionChanged.connect(lambda: self._tabelle_gewaehlt())
            d.schenkel.itemSelectionChanged.connect(self._schenkel_gewaehlt)
            d.skizze.gewaehlt.connect(self.waehlen)
        self._modus_knoepfe(self.ansichten.modus)
        self.tabelle_zeigen(self._einstellung("editor_tabelle", True) is not False)
        # Tastatur: Entf in Baum, Tabelle und 3D entfernt die gewählte Kontur, Strg+D dupliziert sie
        for w in (self.baum, d.tabelle, d.ansicht3d.ansicht):
            k = QShortcut(QKeySequence.Delete, w, context=Qt.WidgetWithChildrenShortcut)
            k.activated.connect(lambda: self._taste_mehrfach("entfernen"))
        k = QShortcut(QKeySequence("Ctrl+D"), d, context=Qt.WindowShortcut)
        k.activated.connect(lambda: self._taste_mehrfach("duplizieren"))

    def _taste_mehrfach(self, was):
        """Entf / Strg+D: mehrere markierte Konturen gemeinsam (A10), sonst die gewählte."""
        ab = getattr(self, "arbeitsbereich", None)
        if ab is not None and ab.mehrfach_aktiv():
            getattr(ab.mehrfach, was)()
            return
        r = self._gewaehlte_zeile()
        if r is not None:
            getattr(self, was)(r)

    def _vorlagen_knopf_bauen(self, g, familie_gruppe=None):
        m = QMenu(self.band)
        m.aboutToShow.connect(lambda: self._vorlagen_menue(m))
        self.konturvorlagen_menue = m
        k = g.knopf("Kontur-Vorlagen", "vorlage", menue=m, gross=False,
                    tipp="Markierte Konturen (z. B. Bohrbild, Steckverbindung) mit ihren Abständen als Vorlage "
                         "speichern oder eine Vorlage einsetzen; auf Wunsch nur für den Kunden des Angebots")
        k.setEnabled(getattr(self.d, "db", None) is not None)
        # Teilefamilie (CAD-010, Plan N4 16.11.2026): mit OK des Editors weitere Positionen aus einer Wertetabelle
        self.familie_knopf = (familie_gruppe or g).knopf("Teilefamilie", "teilefamilie", lambda: self.teilefamilie(), gross=False,
                                     tipp="Aus diesem Teil mehrere Teile mit anderer Länge, Anzahl der Löcher, Profil "
                                          "oder Werkstoff: Wertetabelle füllen (auch aus Excel), mit OK werden alle "
                                          "als neue Positionen angelegt")
        self.familie_knopf.setEnabled(hasattr(self.d.parent(), "familie_fenster"))
        return k

    def teilefamilie(self, dialog=None):
        """Fenster Teilefamilie mit dem Stand des Editors; die Zeilen merkt sich der Editor (d.familie), angelegt
        wird mit OK (angebot_fenster: familie_aus_editor). Ergebnis: Anzahl Zeilen oder None."""
        from . import blech
        from .angebot import ZUKAUFTEIL
        d, seite = self.d, self.d.parent()
        if not hasattr(seite, "familie_fenster"):
            return None
        e = d.eingaben()
        if self.art == "rohr":
            p = dict(d.p, technik=sw.speichern(e))
            p.update({k: v for k, v in (d.kopf_werte() or {}).items() if v not in (None, "")})
            b = tf.basis(p, e, getattr(d, "profil", None))
        else:
            kopf = d.kopf_werte()
            p = dict(getattr(d, "p", None) or {}, art=ZUKAUFTEIL, technik=blech.speichern(e),
                     artikel=kopf.get("artikelnr") or "", bezeichnung=kopf.get("bezeichnung") or "",
                     stueck=kopf.get("stueck"))
            b = tf.basis(p, e)
        if b["art"] is None:
            return None
        b["_p"] = p
        alt = getattr(d, "familie", None)
        if alt:
            b["start"] = (alt["variablen"], alt["zeilen"])
        wahl = seite.familie_fenster(b, dialog)
        if wahl is None:
            return None
        d.familie = dict(variablen=wahl[0], zeilen=wahl[1])
        n = len(wahl[1])
        self.familie_knopf.setText(f"Teilefamilie ({n})" if n else "Teilefamilie")
        self.familie_knopf.setToolTip(f"{n} weitere Teile werden mit OK als neue Positionen angelegt (Klick: "
                                      "Tabelle ändern)")
        return n

    def _einstellung(self, name, vorgabe):
        db = getattr(self.d, "db", None)
        try:
            v = db.einstellung(name) if db is not None else None
        except Exception:           # z. B. Lesemodus fremder Daten
            v = None
        return v if v not in (None, "") else vorgabe

    def _band_bauen(self):
        d = self.d
        rohr = self.art == "rohr"
        self.band = Menueband()
        kon, ans, aus = (self.band.reiter(n) for n in ("Konstruktion", "Ansicht", "Ausgabe"))
        g = kon.gruppe("Bearbeiten")
        for attr, aktion, text, taste, sym in (
                ("rueck", self.verlauf.createUndoAction(self, "Rückgängig"), "Rückgängig", QKeySequence.Undo,
                 "rueckgaengig"),
                ("vor", self.verlauf.createRedoAction(self, "Wiederholen"), "Wiederholen", QKeySequence.Redo,
                 "wiederholen")):
            aktion.setShortcut(taste)
            aktion.setShortcutContext(Qt.WindowShortcut)
            aktion.setToolTip(f"{text} ({QKeySequence(taste).toString(QKeySequence.NativeText)})")
            aktion.setIcon(symbole.symbol(sym))
            d.addAction(aktion)
            knopf = g.knopf(text, sym)
            knopf.setDefaultAction(aktion)
            knopf.setText(text)
            setattr(self, attr, knopf)
        menue = QMenu(self.band)
        self.ursprung_aktionen = {}
        for wie, text, tipp in ((OEFFNEN, "Alles wie beim Öffnen",
                                 "Alle Änderungen seit dem Öffnen dieses Fensters verwerfen"),
                                (IMPORT, "Alles wie aus STEP/DXF importiert",
                                 "Das ganze Teil wieder so setzen, wie es aus der STEP- bzw. DXF-Datei kam (auch "
                                 "gelöschte Konturen kommen zurück)")):
            a = menue.addAction(symbole.symbol("wiederherstellen"), text)
            a.setToolTip(tipp)
            a.triggered.connect(lambda _=False, wie=wie: self.ursprung(wie))
            self.ursprung_aktionen[wie] = a
        menue.aboutToShow.connect(self._ursprung_pruefen)
        self.ursprung_knopf = g.knopf("Zurücksetzen", "wiederherstellen", menue=menue,
                                      tipp="Ganzes Teil auf den Ursprung zurücksetzen: wie beim Öffnen oder wie aus "
                                           "STEP/DXF importiert (Strg+Z holt es wieder)")
        self.zurueck_knopf = g.knopf("Auf STEP-Wert", "rueckgaengig", lambda: self.zuruecksetzen(), gross=False,
                                     tipp="Das gewählte Merkmal wieder so setzen, wie es im STEP-Import gemessen wurde")
        g.knopf("Duplizieren", "duplizieren", lambda: self._gewaehlte_zeile() is not None and
                self.duplizieren(self._gewaehlte_zeile()), gross=False, tipp="Gewählte Kontur kopieren",
                taste="Strg+D")
        g.knopf("Entfernen", "loeschen", lambda: (d._entfernen if rohr else d._kontur_weg)(), gross=False,
                tipp="Markierte Konturzeilen entfernen", taste="Entf")
        # Konturen: die häufigsten groß, alle weiteren im Menü
        g = kon.gruppe("Konturen")
        arten = sw.ARTEN if rohr else (sw.BOHRUNG, sw.LANGLOCH, sw.RECHTECK, sw.POLYGON, sw.SONSTIGE)
        haupt = (sw.BOHRUNG, sw.LANGLOCH, sw.RECHTECK)
        for art in haupt:
            g.knopf(art, BAND_SYMBOL.get(art), lambda _=False, art=art: self.kontur_einfuegen(art),
                    tipp=f"{art} einfügen: neue Zeile, Lage und Maße im Eingabebereich")
        mehr = QMenu(self.band)
        for art in arten:
            if art not in haupt:
                a = mehr.addAction(symbole.symbol(BAND_SYMBOL.get(art, "mehr")), art)
                a.triggered.connect(lambda _=False, art=art: self.kontur_einfuegen(art))
        g.knopf("Weitere", "mehr", menue=mehr, tipp="Weitere Konturarten")
        g.knopf("Aus Kanten", "sonderkontur", lambda: editor_kanten.aus_kanten(self), gross=False,
                tipp=editor_kanten.TIPP_KANTEN)
        g.knopf("Skalieren", None,  # ohne Symbol: Editor muss auf 1.366 px passen (E7)
                lambda: editor_kanten.skalieren(self), gross=False,
                tipp=editor_kanten.TIPP_SKALIEREN)
        g.knopf("Bearbeiten", "bearbeiten", menue=editor_konturwerkzeuge.menue(self, self.band), gross=False,
                tipp=editor_konturwerkzeuge.TIPP)
        if rohr:
            g = kon.gruppe("Rohr")
            k = g.knopf("Knickrahmen", "v_ausschnitt", lambda: d.knickrahmen(),
                        tipp=d.knick_knopf.toolTip())
            k.setEnabled(d.knick_knopf.isEnabled())
            if not funktionen.an("funktion_knick_steck"):    # Funktion ausgeschaltet (funktionen.py)
                k.hide()
            gm = QMenu(self.band)
            gm.addAction("An Ende A …", lambda: d.gegenrohr("a"))
            gm.addAction("An Ende B …", lambda: d.gegenrohr("b"))
            gm.addAction("Durchbruch (Rohr durch die Wand)", lambda: self.kontur_einfuegen(sw.DURCHBRUCH))
            # Endkontur (V, U, S, Bogen, Stufen, Freiform …) im selben Menü: das Menüband bleibt so breit wie bisher
            gm.addSeparator()
            for s_, titel in (("a", "A"), ("b", "B")):
                ka = gm.addAction(f"Endkontur an Ende {titel} …", lambda s_=s_: d.endkontur(s_))
                ka.setToolTip("Freie Anfangs-/Endkontur: schräg, V, U, S, Bogen, Stufen, Freiform oder mehrere "
                              "überlagert; die Stangenoptimierung legt passende Konturen ineinander")
                ka.setEnabled(d.kontur_knopf["a"].isEnabled())
            gm.addSeparator()
            wa = gm.addAction(werkzeug_koerper.TITEL + " …", lambda: werkzeug_koerper.aus_koerper(self))
            wa.setToolTip(werkzeug_koerper.TIPP)
            gm.setToolTipsVisible(True)
            self.werkzeug_aktion = wa
            k = g.knopf("Gegenrohr", "gegenrohr", lambda: d.gegenrohr(self._gewaehltes_ende() or "a"), menue=gm,
                        tipp="Ende auf ein Gegenrohr setzen (rund oder rechteckig, schräg, mit Versatz) oder einen "
                             "Durchbruch einfügen; das Gegenrohr erscheint im 3D pink. Im Menü auch die Endkontur "
                             "(V, U, S, Bogen, Stufen, Freiform)")
            k.setEnabled(d.gegen_knopf["a"].isEnabled())
            g.knopf("Lochfeld", "lochfeld", lambda: self.kontur_einfuegen(sw.LOCHFELD),
                    tipp="Raster aus Bohrungen (oder Langlöchern) als eine Zeile: Löcher längs, Reihen quer, versetzt")
            g.knopf("Ecken", "fase", menue=self._ecken_menue(), gross=False,
                    tipp="Ecken der gewählten Ausklinkung bzw. des Rechtecks runden oder fasen")
            am = QMenu(self.band)
            am.addAction("Neu auf der gewählten Fläche", lambda: editor_ausschnitt.einfuegen(self))
            am.addAction("Gewählte Kontur umwandeln", lambda: editor_ausschnitt.umwandeln(self))
            g.knopf(editor_ausschnitt.TITEL, "ausklinkung", lambda: editor_ausschnitt.einfuegen(self), menue=am,
                    tipp=editor_ausschnitt.TIPP_ROHR)
            g = kon.gruppe("Übernehmen")
            k = g.knopf("Aus Position", "import", lambda: d._kopieren_waehlen(), gross=False,
                        tipp="Konturen einer anderen Position dieses Angebots anhängen")
            g.knopf(nachzeichnen_dialog.TITEL, "bild", lambda: nachzeichnen_dialog.aus_bild(self), gross=False,
                    tipp=nachzeichnen_dialog.TIPP)
            k.setEnabled(bool(d.positionen))
            k = g.knopf("Teil-Vorlagen", "vorlage", menue=d.vorlagen_knopf.menu(), gross=False,
                        tipp=d.vorlagen_knopf.toolTip())
            k.setEnabled(d.vorlagen_knopf.isEnabled())
            g.knopf("DXF importieren", "dxf_import", lambda: d.dxf_importieren(), gross=False,
                    tipp="Rohrteil aus einer DXF-Zeichnung mit Ansichten (Vorderansicht, Draufsicht, Schnitt) "
                         "übernehmen: Profil, Länge, Gehrungen, Bohrungen und Ausschnitte auf der richtigen Seite")
            self._vorlagen_knopf_bauen(g)
        else:
            g = kon.gruppe("Außenkontur")
            g.knopf("Zeichnen", "polygon", lambda: d.skizze.zeichnen_starten(),
                    tipp="Außenkontur der Abwicklung mit Klicks zeichnen (Umschalt = waagerecht/senkrecht); auf den "
                         "ersten Punkt, Doppelklick oder Eingabe schließt. Eckpunkte danach am Griff ziehen, "
                         "Rechtsklick auf eine Ecke rundet oder fast sie")
            g.knopf(editor_ausschnitt.TITEL, "ausklinkung", lambda: editor_ausschnitt.blech_dialog(self),
                    tipp=editor_ausschnitt.TIPP_BLECH)
            g.knopf("Als Polygon", "polygon", lambda: d.skizze.als_polygon(), gross=False,
                    tipp="Rechteck bzw. Abwicklung als Polygon mit vier Ecken übernehmen (z. B. zum Abrunden einer "
                         "Ecke oder für eine Ausklinkung)")
            g_aussen, g = g, kon.gruppe("Übernehmen")
            g.knopf("DXF importieren", "dxf_import", lambda: d.dxf_importieren(), gross=False,
                    tipp="Abwicklung aus einer DXF-Datei übernehmen: genaue Außenkontur mit Bögen, Innenkonturen, "
                         "Gravur und Biegelinien; Werkstoff und Dicke werden vorgeschlagen")
            g.knopf(nachzeichnen_dialog.TITEL, "bild", lambda: nachzeichnen_dialog.aus_bild(self), gross=False,
                    tipp=nachzeichnen_dialog.TIPP)
            # Teilefamilie unter „Als Polygon“ (freier Platz; das Band passt sonst nicht mehr auf 1366 Pixel)
            self._vorlagen_knopf_bauen(g, familie_gruppe=g_aussen)
            g = kon.gruppe("Kantteil")
            for b, sym in zip(d.schenkel_knoepfe, ("neu", "loeschen")):
                g.knopf(b.text().replace("+ ", ""), sym, lambda _=False, b=b: b.click(), gross=False,
                        tipp="Schenkel anhängen" if sym == "neu" else "Markierte Schenkel entfernen")
        # Ansicht
        g = ans.gruppe("Darstellung")
        self.modus_knoepfe = {}
        for modus, text, sym in ((D3, "3D", "wuerfel"), (SKIZZE, "Skizze" if rohr else "Abwicklung", "abwicklung"),
                                 (BEIDES, "Beides", "beides")):
            self.modus_knoepfe[modus] = g.knopf(text, sym, lambda an, m=modus: an and self.modus_setzen(m),
                                                umschalter=True, tipp=f"Mitte: {text}")
        self.tabelle_knopf = g.knopf("Tabelle", "tabelle", self.tabelle_zeigen, umschalter=True,
                                     tipp="Eingaben als Tabelle zeigen (zum schnellen Durchtippen vieler Zeilen)")
        g = ans.gruppe("3D-Darstellung")
        self.darstellung_wahl = QComboBox()
        self.darstellung_wahl.addItems(DARSTELLUNGEN)
        # Breite wie bisher (bis „Durchsichtig“), damit das Menüband auf 1366 px passt; die Liste zeigt alles ganz
        probe = QComboBox()
        probe.addItems(DARSTELLUNGEN[:DARSTELLUNGEN.index(DURCHSICHTIG) + 1])
        self.darstellung_wahl.setMaximumWidth(probe.sizeHint().width())
        self.darstellung_wahl.setToolTip(DARSTELLUNG_TIPP)
        self.darstellung_wahl.currentTextChanged.connect(lambda t: self.darstellung_setzen(t))
        g.widget(self.darstellung_wahl)
        self.nur_gewaehlt_knopf = g.knopf("Nur Gewähltes", None, lambda an: self.darstellung_setzen(nur_gewaehlt=an),
                                          gross=False, umschalter=True,
                                          tipp="Gewähltes Merkmal hervorheben, den Rest blass zeigen")
        if rohr:
            self.ebenen_knopf = g.knopf("Schnittebenen", None, lambda an: self.anzeige_setzen("ebenen", an),
                                        gross=False, umschalter=True,
                                        tipp="Schnittebenen an Ende A/B zeigen; der Griff an der Ebene stellt die "
                                             "Gehrung")
            self.masse_knopf = g.knopf("Maße am Modell", None, lambda an: self.anzeige_setzen("masse", an),
                                       gross=False, umschalter=True,
                                       tipp="Gewählte Kontur: Lage ab Ende A, bis Ende B und zur Nachbarkontur; "
                                            "Doppelklick aufs Maß ändert es")
            g = ans.gruppe("Fangen")
            self.fangen_knopf = g.knopf("Fangen", None, lambda an: self.anzeige_setzen("fangen_an", an), gross=False,
                                        umschalter=True, tipp="Beim Ziehen der Griffe auf das Raster, die Teilmitte "
                                                              "und die Flächenmitte fangen (Alt beim Ziehen = frei)")
            self.raster_feld = RechenSpin()
            self.raster_feld.setRange(0.1, 500)
            self.raster_feld.setDecimals(1)
            self.raster_feld.setSuffix(" mm")
            self.raster_feld.setToolTip("Raster für Griffe und Pfeiltasten (Umschalt = ×10)")
            self.raster_feld.valueChanged.connect(lambda v: self.anzeige_setzen("raster", v))
            self.raster_winkel_feld = RechenSpin()
            self.raster_winkel_feld.setRange(0.5, 90)
            self.raster_winkel_feld.setDecimals(1)
            self.raster_winkel_feld.setSuffix(" °")
            self.raster_winkel_feld.setToolTip("Rundrohr: Winkelraster am Umfang für Griffe und Pfeiltasten")
            self.raster_winkel_feld.valueChanged.connect(lambda v: self.anzeige_setzen("raster_winkel", v))
            for f in (self.raster_feld, self.raster_winkel_feld):
                f.setButtonSymbols(QDoubleSpinBox.NoButtons)
                f.setFixedWidth(70)
                g.widget(f, klein=True)     # unter „Fangen“ in dieselbe Spalte: das Menüband passt auf 1366 px
        g = ans.gruppe("Blickrichtung")
        # ein Knopf mit Menü (das Menüband passt auf 1366 px), dasselbe Menü wie in allen 3D-Fenstern (3E-11)
        blick = ansicht3d_leiste.blick_menue(QMenu(self.band), self.ansicht, vorher=self._3d_zeigen)
        g.knopf("Blick", "wuerfel", lambda: self._blick(*Ansicht3D.GRUND), menue=blick,
                tipp="Isometrie; Pfeil: Vorn, Hinten, Oben, Unten, Ende A, Ende B, Auf Auswahl, um 90° drehen "
                     "(Strg + Pfeiltasten), Perspektivisch (oder den Ansichtswürfel anklicken)")
        # Auswahl Körper/Fläche/Kante/Punkt wie in allen 3D-Fenstern (CAD-Entwicklungsplan Paket 3)
        auswahl = ansicht3d_leiste.auswahl_menue(QMenu(self.band), self.ansicht, vorher=self._3d_zeigen)
        self.auswahl_knopf = g.knopf(ansicht3d_leiste.AUSWAHL, "auswahl", self._auswahl_3d, umschalter=True, menue=auswahl,
                                     tipp=ansicht3d_leiste.AUSWAHL_TIPP)
        # V2/V6 (19.11.2026): Aussehen, Schnitt, Explosion wie in allen 3D-Fenstern – hier im Menü „Blick“ (eine
        # weitere Spalte passt nicht mehr auf 1366 px)
        blick.addSeparator()
        blick.addMenu(ansicht3d_leiste.aussehen_menue(QMenu("Aussehen", blick)))
        ansicht3d_leiste.schnitt_menue(blick.addMenu("Schnitt"), self.ansicht, vorher=self._3d_zeigen)
        ansicht3d_leiste.explosion_menue(blick.addMenu("Explosion"), self.ansicht, vorher=self._3d_zeigen)
        if rohr:
            g = ans.gruppe("Modell")
            self.step_knopf = g.knopf("STEP-Modell", "step", lambda an: self.modell_setzen(an), umschalter=True,
                                      tipp="3D: gemessenes Modell aus dem STEP-Import statt des Modells aus den "
                                           "Eingaben (das zeigt jede Änderung sofort)")
            g = ans.gruppe("Skizze")
            g.widget(d.ansicht_wahl)
            g.knopf("Einpassen", "einpassen", lambda: d.skizze.einpassen(), gross=False)
            self.schnitt_knopf = g.knopf("Querschnitt", "schnitt", self._schnitt, umschalter=True, gross=False,
                                         tipp="Querschnitt an einer Stelle längs des Rohrs: Wand mit allen "
                                              "Konturen, die dort schneiden; Stelle im 3D markiert")
        g = ans.gruppe("Kosten")             # CAD-005: Kostentreiber farbig (Rohr und Blech)
        # Einfärben und Maße löschen ohne Symbol: Editor muss auch mit breiterer Schrift (DejaVu) auf 1.366 px passen (E7)
        from .kostenfarben import TIPP as KOSTEN_TIPP
        self.kosten_knopf = g.knopf("Einfärben", None, self._kosten_umschalten, umschalter=True, gross=False,
                                    tipp=KOSTEN_TIPP)
        g = ans.gruppe("Messen")
        self.messen_knopf = g.knopf("Messen", "lineal", self._messen, umschalter=True, gross=False,
                                    tipp="In der 3D-Ansicht zwei Punkte anklicken (die nächste Ecke oder Konturmitte "
                                         "wird gefangen): Abstand in mm; das Maß bleibt stehen")
        self.winkel_knopf = g.knopf("Winkel", "winkel", self._winkel_messen, umschalter=True, gross=False,
                                    tipp="Drei Punkte anklicken, der mittlere ist der Scheitel: Winkel in Grad")
        g.knopf("Maße löschen", None, self._masse_loeschen, gross=False, tipp="Alle stehenden Maße im 3D entfernen")
        # Ausgabe
        g = aus.gruppe("Schneiden")          # Recherche 16.11.2026 V1: Schneidvorschau (Reiter Ausgabe, Ansicht ist voll)
        self.folge_knopf = g.knopf("Schneidvorschau", "schneidweg", self._folge_umschalten, umschalter=True, gross=False,
                                   tipp="Im 3D zeigen, in welcher Reihenfolge der Laser schneidet: Nummer je Kontur, "
                                        "Einstich (grün), Mikrostege (gelb), Leerweg des Kopfs (gestrichelt) und Zeit "
                                        "je Schritt; Schneidfolge, Anschnitt und Mikrostege in den Eigenschaften "
                                        "der Kontur")
        self.folge_zurueck = g.knopf("Zurück", "schritt_zurueck", lambda: self._folge_schritt(-1), gross=False,
                                     tipp="Schneidvorschau: einen Schritt zurück")
        self.folge_vor = g.knopf("Weiter", "schritt_vor", lambda: self._folge_schritt(1), gross=False,
                                 tipp="Schneidvorschau: nächster Schritt")
        for k in (self.folge_zurueck, self.folge_vor):            # nur Symbol (früher ◀ ▶), Tooltip nennt es
            k.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.folge_ablauf = g.knopf("Abspielen", "beginnen", self._folge_abspielen, umschalter=True, gross=False,
                                    tipp="Schneidvorschau als Ablauf: ein Schritt je Sekunde, am Ende von vorn")
        self.folge_an, self.folge_i, self.folge_liste = False, None, []
        self.folge_takt = QTimer(self)
        self.folge_takt.setInterval(FOLGE_TAKT)
        self.folge_takt.timeout.connect(lambda: self._folge_schritt(1, rundum=True))
        for k in (self.folge_zurueck, self.folge_vor, self.folge_ablauf):
            k.setEnabled(False)
        g = aus.gruppe("Ausgabe")
        if rohr:
            g.knopf("Zeichnung als PDF", "abwicklung", lambda: d.zeichnung_pdf(), tipp=d.zeichnung_knopf.toolTip())
            k = g.knopf("STEP neu einlesen", "step_import", lambda: d.step_einlesen(), tipp=d.step_knopf.toolTip())
            k.setEnabled(d.step_knopf.isEnabled())
            # Ende A/B dieses Teils (Patrick 29.11.2026): Menü mit den Einträgen der Auswahl im Rechner
            if hasattr(d, "ende_a_wahl"):
                menue = QMenu(self.band)

                def waehlen(i):
                    d.ende_a_wahl.setCurrentIndex(i)
                    d._ende_a_gewaehlt()

                def haken():
                    for j, akt in enumerate(menue.actions()):
                        akt.setChecked(j == d.ende_a_wahl.currentIndex())
                for i in range(d.ende_a_wahl.count()):
                    akt = menue.addAction(d.ende_a_wahl.itemText(i))
                    akt.setCheckable(True)
                    akt.triggered.connect(lambda _an=False, i=i: waehlen(i))
                menue.aboutToShow.connect(haken)
                self.ende_a_knopf = g.knopf("Ende A/B", "art_aendern", None, tipp=d.ende_a_wahl.toolTip(), menue=menue)
                self.ende_a_knopf.setEnabled(d.ende_a_wahl.isEnabled())
        else:
            g.knopf("Zeichnung als PDF", "abwicklung", lambda: d.zeichnung_pdf(), tipp=d.zeichnung_knopf.toolTip())
            g.knopf("DXF speichern", "export", lambda: d.dxf_speichern(), tipp=d.dxf_knopf.toolTip())
        self.step_export_knopf = g.knopf(
            "STEP speichern", "step_export", lambda: d.step_speichern(),
            tipp="Das Teil als STEP-Datei mit echtem Volumenkörper speichern (für CAD und Kunden): " +
                 ("Gehrungen, Ausklinkungen, Konturen, Nasen und Gravuren wie im 3D-Modell" if rohr else
                  "Außen- und Innenkonturen mit echten Bögen, Gravuren als Rille 0,1 mm tief; nur ebene Bleche"))
        self.stl_export_knopf = g.knopf("STL speichern", "step_export", self.stl_speichern, tipp=TIPP_STL)
        # oben rechts, auf jedem Reiter: Abwicklung im eigenen Fenster (Esc schließt nur das Fenster)
        self.abwicklung_knopf = QToolButton()
        self.abwicklung_knopf.setText("Abwicklung")
        self.abwicklung_knopf.setIcon(symbole.symbol("abwicklung"))
        self.abwicklung_knopf.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.abwicklung_knopf.setCheckable(True)
        self.abwicklung_knopf.setAutoRaise(True)
        self.abwicklung_knopf.setToolTip("Abwicklung des Teils groß in einem eigenen Fenster zeigen (folgt jeder "
                                         "Eingabe); Esc schließt das Fenster, der Editor bleibt offen")
        self.abwicklung_knopf.toggled.connect(self._abwicklung)
        self.band.ecke(self.abwicklung_knopf)
        self.band.eingeklappt_geaendert.connect(lambda an: self._merken("editor_band_zu", an))
        if self._einstellung("editor_band_zu", False) is True:
            self.band.einklappen(True)

    # -------------------------------------------------------------- Darstellung und Werkzeug (3E-3)
    ANZEIGE = dict(ebenen=("editor_ebenen", True), masse=("editor_masse", True), fangen_an=("editor_fangen", True),
                   raster=("editor_raster", editor_griffe.RASTER),
                   raster_winkel=("editor_raster_winkel", editor_griffe.RASTER_WINKEL))

    def _darstellung_laden(self):
        """Gemerkte Darstellung und Fangen (je Benutzer) in Ansicht, Werkzeug und Menüband."""
        a = self.ansicht()
        dar = self._einstellung("editor_darstellung", MIT_KANTEN)
        a.darstellung_setzen(dar if dar in DARSTELLUNGEN else SCHATTIERT,
                             self._einstellung("editor_nur_gewaehlt", False) is True)
        for attr, (name, vorgabe) in self.ANZEIGE.items():
            v = self._einstellung(name, vorgabe)
            if isinstance(vorgabe, bool):
                v = v is not False
            else:
                try:
                    v = float(v) if float(v) > 0 else vorgabe
                except (TypeError, ValueError):
                    v = vorgabe
            setattr(self.werkzeug, attr, v)
        self._darstellung_knoepfe()

    def _darstellung_knoepfe(self):
        a, w = self.ansicht(), self.werkzeug
        paare = [(self.darstellung_wahl, a.darstellung), (self.nur_gewaehlt_knopf, a.nur_gewaehlt)]
        if self.art == "rohr":
            paare += [(self.ebenen_knopf, w.ebenen), (self.masse_knopf, w.masse), (self.fangen_knopf, w.fangen_an),
                      (self.raster_feld, w.raster), (self.raster_winkel_feld, w.raster_winkel)]
        for knopf, wert in paare:
            knopf.blockSignals(True)
            if isinstance(knopf, QComboBox):
                knopf.setCurrentText(wert)
            elif isinstance(knopf, QDoubleSpinBox):
                knopf.setValue(wert)
            else:
                knopf.setChecked(bool(wert))
            knopf.blockSignals(False)
        if self.art == "rohr":
            self.raster_feld.setEnabled(w.fangen_an)
            self.raster_winkel_feld.setEnabled(w.fangen_an)

    def koerper_setzen(self, an):
        """Schnittkörper der Konturen ein/aus (Kontextmenü Darstellung, Menü Blick; je Benutzer gemerkt)."""
        a = self.ansicht()
        if a is not None:
            a.koerper_setzen(an)

    def darstellung_setzen(self, darstellung=None, nur_gewaehlt=None):
        """Darstellungsart der 3D-Ansicht bzw. „nur Gewähltes hervorheben“ (je Benutzer gemerkt)."""
        a = self.ansicht()
        if a is None:
            return
        a.darstellung_setzen(darstellung, nur_gewaehlt)
        if darstellung in DARSTELLUNGEN:
            self._merken("editor_darstellung", darstellung)
        if nur_gewaehlt is not None:
            self._merken("editor_nur_gewaehlt", bool(nur_gewaehlt))
        self._darstellung_knoepfe()

    def anzeige_setzen(self, attr, wert):
        """Schnittebenen, Maße am Modell, Fangen und Raster des Werkzeugs (je Benutzer gemerkt)."""
        if self.werkzeug is None or attr not in self.ANZEIGE:
            return
        setattr(self.werkzeug, attr, wert)
        self._merken(self.ANZEIGE[attr][0], wert)
        self._darstellung_knoepfe()
        self.ansicht().update()

    def kontextmenue(self, mid, punkt=None):
        """Kontextmenü zum Merkmal (3D-Ansicht und Merkmalsbaum); punkt = Bildpunkt im 3D für „Messen von hier“."""
        return editor_griffe.menue_bauen(self, mid, punkt, self.d)

    def _zusatz_katalog(self):
        d = self.d
        t = getattr(d, "tabellen", None) or {}
        if t.get("zusatzarbeiten") is not None:
            return t["zusatzarbeiten"]
        try:
            return d.db.zeilen("zusatzarbeiten") if getattr(d, "db", None) is not None else []
        except Exception:           # noqa: BLE001 – ohne Datenbank keine Auswahl
            return []

    def zusatz_anlegen(self, mid=None, wahl=None):
        """CAD-009: Zusatzarbeit am Merkmal mid (Rechtsklick im 3D oder im Merkmalsbaum); gemerkt in
        dialog.zusatz_neu, geschrieben erst mit OK. wahl = dict(name, menge) ohne Dialog (Tests). Ergebnis: Eintrag
        oder None."""
        from . import zusatz_3d
        merkmal = next((x for x in self.merkmale if x.id == mid), None)
        e = zusatz_3d.fragen(self.d, self._zusatz_katalog(), merkmal.text if merkmal else None,
                             zusatz_3d.menge_vorgabe(mid, self.d.eingaben()), wahl,
                             (getattr(self.d, "tabellen", None) or {}).get("gewinde") or ())
        if e is None:
            return None
        e["merkmal"] = mid
        if getattr(self.d, "zusatz_neu", None) is None:
            self.d.zusatz_neu = []
        self.d.zusatz_neu.append(e)
        self._baum_fuellen()
        return e

    def flaeche_markieren(self, marke, gewaehlt=None):
        """CAD-008: gewählte Flächen im 3D (gewaehlt = Liste wie auswahl3d, sonst die Auswahl der Ansicht) als
        Sichtfläche, Abkleben oder Schweißfläche markieren: Zusatzarbeit mit dem Flächeninhalt in dialog.zusatz_neu,
        mit OK geschrieben. Ergebnis: Eintrag oder None (Zusatzarbeit fehlt in den Stammdaten; Hinweis in
        self.flaeche_hinweis)."""
        from . import flaechen_markieren as fm
        fl = fm.flaechen(self.ansicht()) if gewaehlt is None else gewaehlt
        e = fm.eintrag(marke, self._zusatz_katalog(), fm.inhalt_m2(fl))
        self.flaeche_hinweis = None if e is not None else fm.fehlt_text(marke)
        if e is None:
            return None
        e["merkmal"] = None
        if getattr(self.d, "zusatz_neu", None) is None:
            self.d.zusatz_neu = []
        self.d.zusatz_neu.append(e)
        self._baum_fuellen()
        return e

    def _baum_menue(self, pos):
        it = self.baum.itemAt(pos)
        mid = it.data(0, Qt.UserRole) if it is not None else None
        if mid:
            self.waehlen(mid)
        self.kontextmenue(mid).exec(self.baum.viewport().mapToGlobal(pos))

    def teil_laenge(self):
        d = self.d
        return sw._z(d.k_laenge.value() if getattr(d, "neu", False) and hasattr(d, "k_laenge") else d.p.get("laenge"))

    def spiegeln(self, r):
        """Konturzeile r zur Teilmitte spiegeln (ein Muster bleibt ein Muster)."""
        neu = editor_griffe.gespiegelt(self.d.eingaben()["konturen"][r], self.werkzeug.lagen(r), self.teil_laenge())
        if not neu:
            return False
        self.d._verschoben(r, neu)
        self.waehlen(f"kontur:{r}")
        return True

    def gegenseite(self, r):
        """Konturzeile r auf die gegenüberliegende Seite setzen."""
        neu = editor_griffe.gegenseite(self.d.qs, self.d.eingaben()["konturen"][r])
        if not neu:
            return False
        self.d._verschoben(r, neu)
        self.waehlen(f"kontur:{r}")
        return True

    def eckpunkte(self, r, bedienen=None):
        """Eckpunkte der Konturzeile r bearbeiten (Polygon, Sonderkontur mit Umriss; Plan 3D-Viewer V4): Fenster
        eckpunkte_dialog, danach Maß 1 bzw. Umriss, Schnittlänge und Lage in die Zeile, ein Schritt für Rückgängig.
        bedienen(dialog) statt exec (Tests). True = übernommen."""
        from . import eckpunkte_dialog as ed
        d = self.d
        if self.art != "rohr" or not 0 <= r < d.tabelle.rowCount():
            return False
        e = d.eingaben()["konturen"][r]
        if not ed.bearbeitbar(e):
            return False
        dlg = ed.EckpunkteDialog(d, e, f"Zeile {r + 1}, {e.get('art')}")
        try:
            ok = bedienen(dlg) if bedienen is not None else ausfuehren(dlg)
            neu = dlg.neu if ok else None
        finally:
            dlg.deleteLater()
        if not neu:
            return False
        aenderung, dx, dq = neu
        tab = d.tabelle
        tab.blockSignals(True)
        if "punkte" in aenderung:
            tab.item(r, 2).setText(aenderung["punkte"])
        else:
            combo = tab.cellWidget(r, 0)
            extra = dict((getattr(combo, "extra", None) or (None, {}))[1])
            extra["umriss"] = aenderung["umriss"]
            combo.extra = (combo.currentText(), extra)
            tab.item(r, 2).setText(rechnen.zahl(aenderung["laenge"], 3))
            tab.item(r, 3).setText(rechnen.zahl(aenderung["huelle"], 3))
        tab.blockSignals(False)
        lage = {}
        if abs(dx) > 1e-9 and e.get("x") is not None:
            lage.update(editor_griffe.x_neu(e, None, sw._z(e.get("x")) + dx, d._teil_laenge()))
        if abs(dq) > 1e-9:
            lage.update(editor_griffe.quer_neu(d.qs, e, dq, 0, an=False))
        d._verschoben(r, lage)          # schreibt die Lage und rechnet neu (auch ohne Lageänderung)
        self.waehlen(f"kontur:{r}")
        return True

    def messen_ab(self, punkt):
        """Messen einschalten, erster Punkt = Ecke beim Rechtsklick."""
        self.messen_knopf.setChecked(True)
        a = self.ansicht()
        if a is not None and a.messen:
            a.klicken(*punkt)

    def _merken(self, name, wert):
        db = getattr(self.d, "db", None)
        try:
            if db is not None:
                db.einstellung_setzen(name, wert)
        except Exception:           # Lesemodus: dann eben nicht merken
            pass

    def _modus_knoepfe(self, modus):
        for m, b in self.modus_knoepfe.items():
            b.blockSignals(True)
            b.setChecked(m == modus)
            b.blockSignals(False)

    def modus_setzen(self, modus):
        """Mitte: 3D, Skizze/Abwicklung oder beides (wird je Benutzer gemerkt)."""
        self.ansichten.modus_setzen(modus)
        self._modus_knoepfe(modus)
        self._merken("editor_ansicht", modus)

    def tabelle_zeigen(self, an):
        """Eingabetabelle(n) zeigen oder nur Ansichten + Eigenschaften (wird je Benutzer gemerkt)."""
        an = bool(an)
        self.tabelle_bereich.setVisible(an)
        self.tabelle_knopf.blockSignals(True)
        self.tabelle_knopf.setChecked(an)
        self.tabelle_knopf.blockSignals(False)
        self._merken("editor_tabelle", an)

    def _gewaehlte_zeile(self):
        art, _, nr = (self.gewaehlt or "").partition(":")
        if art == "kontur" and nr.isdigit() and int(nr) < self.d.tabelle.rowCount():
            return int(nr)
        return None

    def duplizieren(self, r):
        """Konturzeile r kopieren (ohne Messwerte des STEP-Imports) und die Kopie wählen."""
        d = self.d
        konturen = d.eingaben().get("konturen") or []
        if not 0 <= r < len(konturen):
            return False
        z = {k: v for k, v in copy.deepcopy(konturen[r]).items() if k not in ("gemessen", "huelle_gemessen")}
        (d.zeile_neu if self.art == "rohr" else d.kontur_neu)(z)
        neu = d.tabelle.rowCount() - 1
        d.tabelle.selectRow(neu)
        self.aktualisieren()
        self.waehlen(f"kontur:{neu}")
        return True

    def entfernen(self, r):
        """Konturzeile r entfernen."""
        d = self.d
        if not 0 <= r < d.tabelle.rowCount():
            return False
        d.tabelle.removeRow(r)
        self.gewaehlt = None
        d.rechnen()
        self.aktualisieren()
        self.eigenschaften.zeigen(None)
        return True

    def _3d_zeigen(self):
        if self.ansichten.modus == SKIZZE:
            self.modus_setzen(BEIDES)

    def _auswahl_3d(self, an):
        """Knopf „Auswahl“: Auswahl im 3D an/aus (Körper, Fläche, Kante, Punkt – wie in allen 3D-Fenstern)."""
        a = self.ansicht()
        if a is None:
            return
        if an:
            self._3d_zeigen()
        if a.wahl.an != bool(an):
            a.wahl.setzen(an)

    def _auswahl_stand(self):
        a = self.ansicht()
        k = getattr(self, "auswahl_knopf", None)
        if a is not None and k is not None and k.isChecked() != a.wahl.an:
            k.blockSignals(True)
            k.setChecked(a.wahl.an)
            k.blockSignals(False)

    def _blick(self, gier, nick):
        a = self.ansicht()
        if a is None:
            return
        self._3d_zeigen()
        a.ansicht(gier, nick)

    def _gewaehltes_ende(self):
        mid = self.gewaehlt or ""
        return mid.split(":")[1] if mid.startswith("ende:") else None

    def _ecken_menue(self):
        m = QMenu(self.band)
        m.addAction("Ecken runden …", lambda: self.ecken_fragen(self._gewaehlte_zeile(), "runden"))
        m.addAction("Ecken fasen …", lambda: self.ecken_fragen(self._gewaehlte_zeile(), "fasen"))
        m.addAction("Ecken scharf", lambda: self.ecken(self._gewaehlte_zeile(), "scharf"))
        return m

    def ecken(self, r, art, mass=0.0):
        """Ecken der Konturzeile r (Rechteck, Ausklinkung): art 'runden' (Eckradius r), 'fasen' (Eigenschaft fase)
        oder 'scharf'. Plan 3D-Editor G6."""
        d = self.d
        if r is None or not 0 <= r < d.tabelle.rowCount():
            return False
        combo = d.tabelle.cellWidget(r, 0)
        if combo.currentText() not in sw.MIT_FASE:
            return False
        spalte = 2 + [k for k, _ in sw.MASSE[combo.currentText()]].index("r")
        eig = dict(getattr(combo, "eig", None) or {})
        eig.pop("fase", None)
        if art == "fasen" and mass > 0:
            eig["fase"] = round(mass, 3)
        combo.eig = eig
        d.tabelle.item(r, spalte).setText(rechnen.zahl(mass, 3) if art == "runden" and mass > 0 else "")
        d.rechnen()
        return True

    def ecken_fragen(self, r, art):
        from PySide6.QtWidgets import QInputDialog
        d = self.d
        if r is None or not 0 <= r < d.tabelle.rowCount() or d.tabelle.cellWidget(r, 0).currentText() not in sw.MIT_FASE:
            einblendung.melden(d, "Erst eine Ausklinkung oder ein Rechteck wählen.")
            return
        mass, ok = QInputDialog.getDouble(d, "Ecken " + art, "Eckradius [mm]" if art == "runden" else
                                          "Fase je Kante [mm]", 3.0, 0.1, 500, 1)
        if ok:
            self.ecken(r, art, mass)

    def kontur_einfuegen(self, art):
        """Neue Konturzeile der Art anhängen und wählen."""
        d = self.d
        if self.art == "rohr":
            z = dict(EINFUEGEN.get(art) or dict(anzahl=1), art=art)
            if art == sw.AUSSCHNITT:    # Ausklinkung mit Tiefe: auf der im 3D gewählten Fläche, mit Vorgabemaßen
                editor_ausschnitt.einfuegen(self)
                return
            if art == sw.DURCHBRUCH:
                z["d"] = round(min(d.qs.B, d.qs.H) / 2, 1)
            d.zeile_neu(z)
        else:
            d.kontur_neu(dict(art=art, anzahl=1))
        r = d.tabelle.rowCount() - 1
        if r >= 0:
            d.tabelle.selectRow(r)
            d.tabelle.setFocus()
            self.aktualisieren()
            self.waehlen(f"kontur:{r}")

    # -------------------------------------------------------------- Kontur-Vorlagen (3E-6, Plan E1)
    def _vorlagen_art(self):
        from . import konturvorlagen as kv
        return kv.ROHR if self.art == "rohr" else kv.BLECH

    def kunde(self):
        """Kundennummer des Angebots (für Vorlagen nur dieses Kunden) oder None."""
        kopf = getattr(self.d, "kopf", None)
        if not isinstance(kopf, dict):
            kopf = getattr(self.d.parent(), "kopf", None) if self.d.parent() is not None else None
        return (kopf or {}).get("kundennr") or None if isinstance(kopf, dict) else None

    def markierte_zeilen(self):
        """Markierte Konturzeilen der Tabelle, sonst die gewählte Kontur."""
        zeilen = sorted({i.row() for i in self.d.tabelle.selectedIndexes()})
        if not zeilen and self._gewaehlte_zeile() is not None:
            zeilen = [self._gewaehlte_zeile()]
        return zeilen

    def vorlage_speichern(self, name, zeilen=None, nur_kunde=False, ueberschreiben=False):
        """Konturzeilen (Vorgabe: markierte) als Kontur-Vorlage speichern; ValueError wie konturvorlagen.speichern."""
        from . import konturvorlagen as kv
        d = self.d
        zeilen = self.markierte_zeilen() if zeilen is None else zeilen
        alle = d.eingaben().get("konturen") or []
        k = [alle[r] for r in zeilen if 0 <= r < len(alle)]
        form = (getattr(d, "profil", None) or {}).get("form") if self.art == "rohr" else None
        return kv.speichern(d.db, name, self._vorlagen_art(), k, kunde=self.kunde() if nur_kunde else None,
                            profilform=form, ueberschreiben=ueberschreiben)

    def vorlage_einsetzen(self, vorlage_id):
        """Konturzeilen der Vorlage anhängen (außerhalb des Teils mittig hineingeschoben) und die erste wählen."""
        from . import konturvorlagen as kv
        d = self.d
        z = next((x for x in d.db.zeilen(kv.TABELLE) if x["id"] == vorlage_id), None) if d.db is not None else None
        if self.art == "rohr":
            k = kv.einsetzbar(z, kv.ROHR, self.teil_laenge())
        else:
            zs = (d.ergebnis or {}).get("zuschnitt") or {}
            k = kv.einsetzbar(z, kv.BLECH, zs.get("laenge"), zs.get("breite"))
        if not k:
            return 0
        erste = d.tabelle.rowCount()
        for x in k:
            (d.zeile_neu if self.art == "rohr" else d.kontur_neu)(x, rechnen_=False)
        d.rechnen()
        d.tabelle.selectRow(erste)
        self.aktualisieren()
        self.waehlen(f"kontur:{erste}")
        return len(k)

    def _vorlagen_menue(self, m):
        """Menü der Kontur-Vorlagen: speichern, einsetzen (mit Bild), löschen."""
        from . import konturvorlagen as kv
        m.clear()
        d = self.d
        db = getattr(d, "db", None)
        a = m.addAction("Markierte Konturen als Vorlage speichern …", self._vorlage_speichern_fragen)
        a.setEnabled(db is not None and bool(self.markierte_zeilen()))
        zeilen = kv.liste(db, self._vorlagen_art(), self.kunde())
        if zeilen:
            m.addSeparator()
        profil = getattr(d, "profil", None) if self.art == "rohr" else None
        for z in zeilen:
            pm = kv.bild(z, self._vorlagen_art(), profil, 120, 30)
            text = f"{z['name']}  ({z.get('inhalt') or ''})" + (f" · Kunde {z['kunde']}" if z.get("kunde") else "")
            x = m.addAction(QIcon(pm) if pm is not None else QIcon(), text)
            x.triggered.connect(lambda _=False, i=z["id"]: self.vorlage_einsetzen(i))
        weg = m.addMenu("Vorlage löschen")
        for z in zeilen:
            weg.addAction(z["name"], lambda i=z["id"], n=z["name"]: self._vorlage_loeschen_fragen(i, n))
        weg.setEnabled(bool(zeilen))

    def _vorlage_speichern_fragen(self):
        from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit
        dlg = QDialog(self.d)
        dlg.setWindowTitle("Kontur-Vorlage speichern")
        f = QFormLayout(dlg)
        name = QLineEdit()
        name.setPlaceholderText("z. B. Bohrbild Flansch 4 × M8")
        f.addRow("Name", name)
        kunde = self.kunde()
        nur = QCheckBox(f"nur für Kunde {kunde}" if kunde else "nur für den Kunden (kein Kunde im Angebot)")
        nur.setEnabled(bool(kunde))
        f.addRow(nur)
        f.addRow(QLabel(f"{len(self.markierte_zeilen())} Konturzeile(n) mit ihrer Lage"))
        kn = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        kn.accepted.connect(dlg.accept)
        kn.rejected.connect(dlg.reject)
        f.addRow(kn)
        if dlg.exec() != QDialog.Accepted:
            return None
        try:
            return self.vorlage_speichern(name.text(), nur_kunde=nur.isChecked())
        except ValueError as x:
            if "gibt es schon" not in str(x):
                einblendung.melden(self.d, str(x))
                return None
        # Rückgängig statt Rückfrage (R5, Patrick 07.11.2026): ersetzen, die alte Vorlage kommt mit „Rückgängig“ zurück
        from . import konturvorlagen as kv
        vorher = {z["id"]: dict(z) for z in self.d.db.zeilen(kv.TABELLE, mit_uid=True)}
        vid = self.vorlage_speichern(name.text(), nur_kunde=nur.isChecked(), ueberschreiben=True)
        alt = vorher.get(vid)

        def zurueck():
            if alt:
                for feld in ("profilform", "konturen", "inhalt", "angelegt", "bemerkung"):
                    self.d.db.aendern(kv.TABELLE, vid, feld, alt.get(feld))
                einblendung.melden(self.d, f"Kontur-Vorlage „{alt['name']}“ wiederhergestellt.")
        einblendung.melden(self.d, f"Kontur-Vorlage „{name.text().strip()}“ ersetzt.", aktion=("Rückgängig", zurueck))
        return vid

    def _vorlage_loeschen_fragen(self, vorlage_id, name):
        """Kontur-Vorlage löschen, „Rückgängig“ holt sie zurück (R6, Patrick 07.11.2026: statt Rückfrage)."""
        from . import konturvorlagen as kv
        alt = [z for z in self.d.db.zeilen(kv.TABELLE, mit_uid=True) if z["id"] == vorlage_id]
        kv.loeschen(self.d.db, vorlage_id)
        einblendung.melden(self.d, f"Kontur-Vorlage „{name}“ gelöscht.", aktion=(
            "Rückgängig", lambda: (self.d.db.zeilen_zurueck(kv.TABELLE, alt),
                                   einblendung.melden(self.d, f"Kontur-Vorlage „{name}“ wiederhergestellt."))))

    def modell_setzen(self, step):
        """Rohr: 3D-Modell aus dem STEP-Import (step=True) oder aus den Eingaben."""
        self.modell_step = bool(step) and bool(self.step_netz)
        self._modell_zeigen(self.d.eingaben())
        self._kosten_zeigen()
        self._folge_zeigen()

    def _kosten_umschalten(self, an):
        self.kosten_an = bool(an)
        self._kosten_zeigen()

    def _kosten_zeigen(self):
        """CAD-005: Merkmale im 3D nach ihrem €-Anteil an der Bearbeitung färben (Werte aus _bearbeitungen, also der
        Bearbeitungsliste mit den Schneiddaten des Angebots), mit Legende. Modell aus den Eingaben bzw. Blech: je
        Linie des Merkmals; STEP-Netz des Rohrs: Bereich längs der Achse. Aus: Farben weg. Ergebnis: {Merkmal-ID:
        Stufe} (leer, wenn aus oder ohne Zeiten)."""
        a = self.ansicht()
        if a is None:
            return {}
        if not getattr(self, "kosten_an", False):
            if a.kosten_linien or a.kosten_z:
                a.kosten_setzen()
            return {}
        from .kostenfarben import farbe, legende, stufen
        b = self._bearbeitungen()
        st = stufen({mid: eur for mid, (_, eur) in (b[0] if b else {}).items()})
        if not st:
            a.kosten_setzen()
            return {}
        belegt = {s_ for s_, _ in st.values()}
        if self.art == "blech" or self._modell_aus_eingaben():
            a.kosten_setzen(linien={mid: farbe(s_) for mid, (s_, _) in st.items()}, legende=legende(belegt))
        else:                   # teuerste zuerst: überlappende Bereiche zeigen die höhere Stufe
            z = []
            for mid, (s_, _) in sorted(st.items(), key=lambda x: x[1][0]):
                zb = self._z_bereich([mid])
                if zb:
                    z.append((zb[0], zb[1], farbe(s_)))
            a.kosten_setzen(z_bereiche=z, legende=legende(belegt))
        return {mid: s_ for mid, (s_, _) in st.items()}

    def _folge_umschalten(self, an):
        self.folge_an, self.folge_i = bool(an), None
        for k in (self.folge_zurueck, self.folge_vor, self.folge_ablauf):
            k.setEnabled(self.folge_an)
        if not an:
            self.folge_takt.stop()
            self.folge_ablauf.setChecked(False)
        elif hasattr(self, "ansichten") and getattr(self.d, "ansicht3d", None) is not None:
            self.ansichten.setCurrentWidget(self.d.ansicht3d)
        self._folge_zeigen()

    def _folge_schritt(self, richtung, rundum=False):
        n = len(self.folge_liste)
        if not self.folge_an or not n:
            return
        i = self.folge_i
        if i is None:
            i = 0 if richtung > 0 else n - 1
        else:
            i += richtung
            if i >= n:
                i = 0 if rundum else None
            elif i < 0:
                i = None
        self.folge_i = i
        self._folge_zeigen(neu=False)

    def _folge_abspielen(self, an):
        if an and self.folge_an:
            if self.folge_i is None:
                self.folge_i = -1
            self.folge_takt.start()
            self._folge_schritt(1, rundum=True)
        else:
            self.folge_takt.stop()

    def _folge_zeigen(self, neu=True):
        """Schneidvorschau im 3D (_folge_zeigen_3d) und dieselben Schritte in der Abwicklung (P4, _folge_2d)."""
        liste = self._folge_zeigen_3d(neu)
        self._folge_2d()
        return liste

    def _folge_2d(self):
        """P4 (15.12.2026): Schneidfolge auch in der Abwicklung (eigenes Fenster und Skizze im Modus Abwicklung),
        aus denselben Schritten wie im 3D (abwicklung.folge_2d legt nur die Punkte auf die Abwicklung). S5 Teil 3
        (Stufe 2): auch beim Blech (blech3d.folge_2d faltet die Punkte zurück in den Zuschnitt) und beim Rohr mit
        STEP-Modell, wenn der Querschnitt geschlossen ist (das STEP-Netz liegt dann im Bezug der Abwicklung, S5)."""
        an = bool(getattr(self, "folge_an", False) and getattr(self, "folge_liste", None)) and self._folge_2d_moeglich()
        f = getattr(self, "abwicklung_fenster", None)
        for b in (getattr(self.d, "skizze", None), getattr(f, "bild", None)):
            if b is None or not hasattr(b, "folge_setzen"):
                continue
            if not an:
                b.folge_setzen()
                continue
            from . import abwicklung, blech3d
            try:
                if self.art == "rohr":
                    liste = abwicklung.folge_2d(b.qs, self.folge_liste)
                else:
                    liste = blech3d.folge_2d(b.eingaben, b.zuschnitt, self.folge_liste)
            except (ValueError, TypeError, ZeroDivisionError, KeyError, IndexError, AttributeError):
                liste = []      # Querschnitt ohne Flächen, Blech ohne Zuschnitt o. ä.: in der Abwicklung keine Folge
            b.folge_setzen(liste, self.folge_i)
        if f is not None and hasattr(f, "folge_anzeigen"):
            f.folge_anzeigen()

    def _folge_2d_moeglich(self):
        """Schneidfolge in der Abwicklung darstellbar: Blech immer, Rohr außer dem Biegerohr (die Schritte kommen beim
        Rohr immer aus dem Netz der Eingaben, siehe _folge_netz)."""
        if self.art != "rohr":
            return self.art == "blech"
        return not getattr(self.d, "biegerohr", None)

    def _folge_netz(self, a):
        """(Netz für die Schritte der Schneidvorschau, im 3D zeigen). Rohr mit STEP-Modell (S5 Teil 3): die Schritte
        aus dem Netz der Eingaben (die Konturen stimmen mit der STEP überein; das STEP-Netz trägt Innen- und Außenkanten
        ohne Enden); im 3D über der STEP nur beim geschlossenen Querschnitt, ein offenes Profil liegt im STEP in eigener
        Lage (werkzeuge/schnittweg_2d_step.lage_offen) – dann nur in der Abwicklung."""
        if self.art != "rohr" or self._modell_aus_eingaben():
            return a.netz, True
        if getattr(self.d, "biegerohr", None):
            return None, False
        from . import skizze as sk
        qs = getattr(self.d, "qs", None)
        return self._netz_eingaben(self.d.eingaben()), qs is not None and not sk._offen(qs)

    def _folge_zeigen_3d(self, neu=True):
        """Schneidvorschau (V1/V2) im 3D: Schritte aus schneidfolge.schritte mit dem Netz der Ansicht und den Zeiten
        der Bearbeitungsliste (_bearbeitungen). STEP-Netz des Rohrs ohne Merkmale: Hinweis, keine Schritte."""
        a = self.ansicht()
        if a is None:
            return []
        if not getattr(self, "folge_an", False):
            if a.folge:
                a.folge_setzen()
            return []
        from . import schneidfolge as sf
        if neu:
            b = self._bearbeitungen()
            zeiten = {mid: s_ for mid, (s_, _) in (b[0] if b else {}).items()}
            try:
                rg, wand = self._folge_regel()
                netz, self._folge_3d = self._folge_netz(a)
                self.folge_liste = sf.schritte(self.d.eingaben(), netz, self.art, zeiten, rg, wand,
                                               profil=getattr(self.d, "profil", None)) if netz else []
            except Exception:       # unvollständige Eingaben: keine Vorschau
                self.folge_liste = []
            if self.folge_i is not None and self.folge_i >= len(self.folge_liste):
                self.folge_i = None
        if not self.folge_liste:
            a.folge_setzen()
            self.mass.setText("Schneidvorschau: nur im Modell aus den Eingaben (STEP-Modell aus)"
                              if self.art == "rohr" and not self._modell_aus_eingaben() else
                              "Schneidvorschau: keine Konturen")
            return []
        if not getattr(self, "_folge_3d", True):
            a.folge_setzen()
            self.mass.setText("Schneidvorschau: beim offenen Profil mit STEP-Modell nur in der Abwicklung "
                              "(Fenster Abwicklung, Häkchen Schneidfolge)")
            return self.folge_liste
        a.folge_setzen(self.folge_liste, self.folge_i, sf.text_schritt(self.folge_liste, self.folge_i))
        return self.folge_liste

    def _folge_regel(self):
        """(schneidfolge.regel aus Einstellungen und Maschine, Wand- bzw. Blechdicke [mm]) für die Vorschau."""
        from . import schneidfolge as sf
        d = self.d
        if self.art == "rohr":
            einst = (getattr(d, "tabellen", None) or {}).get("einstellungen")
            m = rechnen.maschine(getattr(d, "kopf", None) or {}, d.k) if getattr(d, "k", None) is not None else None
            return sf.regel(einst, m), sw._z((getattr(d, "profil", None) or {}).get("wand"))
        db = getattr(d, "db", None)
        try:
            einst = db.einstellungen() if db is not None else None
        except Exception:       # ohne Datenbank: Vorgaben
            einst = None
        return sf.regel(einst), sw._z(d.dicke.value()) if hasattr(d, "dicke") else None

    def _netz_eingaben(self, e):
        """Rohr: 3D-Netz aus den Eingaben e (wie das Modell aus den Eingaben, gemerkt in rohr3d.netz) oder None."""
        d = self.d
        laenge = d.k_laenge.value() if getattr(d, "neu", False) and hasattr(d, "k_laenge") else d.p.get("laenge")
        try:
            nw = d.naht_werte() if hasattr(d, "naht_werte") else {}
            from .anbau import eingaben_mit_gravur
            netz = rohr3d.netz(eingaben_mit_gravur(e, getattr(d, "p", None)), d.profil, laenge,
                               nw.get("naht_winkel") if nw.get("naht_vorgabe") == naht.FEST else None,
                               d.schwenk_grenze() if hasattr(d, "schwenk_grenze") else None)
            return rohr3d.mit_step(netz, self.step_netz, e, d.profil, laenge)   # unbekannte Konturen wie STEP
        except (ValueError, TypeError, ZeroDivisionError):
            return None

    def _modell_zeigen(self, e):
        """Rohr: Netz der 3D-Ansicht setzen, Blickrichtung behalten."""
        d = self.d
        a = self.ansicht()
        if a is None or self.art != "rohr":
            return
        if hasattr(self, "step_knopf"):
            self.step_knopf.setEnabled(bool(self.step_netz))
            self.step_knopf.blockSignals(True)
            self.step_knopf.setChecked(self.modell_step)
            self.step_knopf.blockSignals(False)
        if self.modell_step:
            netz, titel = self.step_netz, "3D-Ansicht (STEP-Import)"
        elif getattr(d, "biegerohr", None):
            netz = None
            try:
                netz = biegerohr.netz_biegen(rohr3d.netz(e, d.profil, d.p.get("laenge")), d.biegerohr)
            except (ValueError, TypeError, KeyError, ZeroDivisionError):
                netz = None
            netz, titel = netz or self.step_netz, "3D-Modell (aus den Eingaben, gebogen)"
        else:
            netz, titel = self._netz_eingaben(e) or self.step_netz, "3D-Modell (aus den Eingaben)"
        if netz is a.netz or (netz is not None and netz == a.netz):     # gleiches Netz: nicht neu aufbauen
            return
        alt = a.netz is not None
        blick = (a.gier, a.nick, a.zoom, a.versatz)
        d.ansicht3d.setzen(netz, titel)
        if alt and netz:            # beim Tippen die Blickrichtung behalten
            a.gier, a.nick, a.zoom, a.versatz = blick
            a.update()
        if self.gewaehlt:
            self._3d_markieren([self.gewaehlt])

    def _modell_aus_eingaben(self):
        a = self.ansicht()
        return a is not None and bool((a.netz or {}).get("eingaben"))

    def _kacheln(self):
        d, erg = self.d, self.d.ergebnis or {}
        if self.art == "rohr":
            f = erg.get("felder") or {}
            if not f:
                self.leiste_unten.kacheln_setzen([])
                return
            try:
                zeit = d.schneidzeit()
            except Exception:       # ohne Schneiddaten bzw. unvollständige Eingaben
                zeit = None
            kacheln = []
            try:                    # CAD-004: Stückpreis live mit Differenz zum Öffnen
                lp = d.live_preis() if hasattr(d, "live_preis") else None
            except Exception:       # Preis ist nur Anzeige: nie den Editor stören
                lp = None
            if lp:
                from . import live_preis
                kacheln.append(("Stückpreis", *live_preis.text(*lp)))
            self.leiste_unten.kacheln_setzen(kacheln + [
                ("Schneidweg", f"{rechnen.zahl(f.get('schneidweg'), 1)} mm",
                 f"Enden {rechnen.zahl(f.get('a_schnitt'), 1)} + {rechnen.zahl(f.get('b_schnitt'), 1)} mm, "
                 f"Innenkonturen {rechnen.zahl(f.get('innen'), 1)} mm"),
                ("Einstiche", *(d.einstiche_text(f.get("einstiche") or 0) if zeit is not None and hasattr(
                    d, "einstiche_text") else (str(f.get("einstiche") or 0), ""))),
                ("Schneidzeit", f"{rechnen.zahl(zeit, 1)} s" if zeit is not None else "–",
                 "je Teil mit den Schneiddaten der Maschine" if zeit is not None else "keine Schneiddaten"),
                ("Konturen klein/mittel/groß", f"{f.get('klein_n', 0)} / {f.get('mittel_n', 0)} / {f.get('gross_n', 0)}",
                 "Konturklassen nach Hüllmaß")])
            return
        if not erg.get("richtpreis"):
            self.leiste_unten.kacheln_setzen([])
            return
        zs = erg.get("zuschnitt") or {}
        self.leiste_unten.kacheln_setzen([
            ("Richtpreis je Stück", f"{erg['richtpreis']:.2f} €".replace(".", ","), "EK-Vorschlag"),
            ("Zuschnitt", f"{rechnen.zahl(zs.get('laenge'), 1)} × {rechnen.zahl(zs.get('breite'), 1)} mm", ""),
            ("Gewicht", f"{rechnen.zahl(erg.get('gewicht'), 2)} kg", "je Teil"),
            ("Laserzeit", f"{rechnen.zahl(erg.get('zeit'), 1)} s",
             f"Schneidweg {rechnen.zahl(erg.get('schneidweg'), 0)} mm, {erg.get('einstiche')} Einstiche")])

    def stl_speichern(self, pfad=None):
        """3D-Modell, wie es die Ansicht zeigt, als STL (stl_export, Plan Paket K5). Ergebnis: Pfad oder None."""
        from PySide6.QtWidgets import QFileDialog
        from . import step_export, stl_export
        a = self.ansicht()
        netz = a.netz if a is not None else None
        if not netz:
            einblendung.melden(self.d, "Kein 3D-Modell: erst die Eingaben vervollständigen.")
            return None
        p = getattr(self.d, "p", None) or {}
        name = f"Pos {p.get('pos') or ''} {p.get('artikel') or ''}".strip() or "Teil"
        if pfad is None:
            vor = step_export.vorschlag(self.d, name)
            vor = vor[:-5] + ".stl" if vor.lower().endswith(".step") else vor + ".stl"
            pfad, _ = QFileDialog.getSaveFileName(self.d, "STL speichern", vor, "STL-Datei (*.stl)")
            if not pfad:
                return None
        try:
            n = stl_export.speichern(pfad, netz, "rohr" if self.art == "rohr" else "blech", name)
        except OSError as x:
            einblendung.melden(self.d, f"STL nicht gespeichert: {x}")
            return None
        if not n:
            einblendung.melden(self.d, "Das 3D-Modell hat keine Flächen des Teils, keine STL geschrieben.")
            return None
        einblendung.melden(self.d, f"STL gespeichert: {n} Dreiecke, Maße in mm.")
        return pfad

    def ansicht(self):
        a = getattr(self.d, "ansicht3d", None)
        return a.ansicht if a is not None else None

    def _messen(self, an, art=None):
        a = self.ansicht()
        if a is None:
            return
        andere = self.winkel_knopf if art is None else self.messen_knopf
        if an and andere.isChecked():
            andere.blockSignals(True)
            andere.setChecked(False)
            andere.blockSignals(False)
        if an:
            self.ansichten.setCurrentWidget(self.d.ansicht3d)
        a.messen_setzen(an, art=art)
        self.mass.setText(("Drei Punkte anklicken, der mittlere ist der Scheitel" if art == MESS_WINKEL
                           else "Zwei Punkte in der 3D-Ansicht anklicken") if an else "")

    def _winkel_messen(self, an):
        self._messen(an, MESS_WINKEL)

    def _masse_loeschen(self):
        a = self.ansicht()
        if a is not None:
            a.masse_loeschen()
        self.mass.setText("")

    def _abwicklung(self, an):
        """Abwicklungs-Fenster (editor_abwicklung) ein/aus."""
        from . import editor_abwicklung
        f = getattr(self, "abwicklung_fenster", None)
        if an:
            if f is None:
                f = self.abwicklung_fenster = editor_abwicklung.AbwicklungFenster(self)
                f.geschlossen.connect(lambda: self.abwicklung_knopf.setChecked(False))
                if self.art == "rohr":      # P5.2: Hover in der Abwicklung hebt die Kontur im 3D hervor
                    f.bild.ueber.connect(self._skizze_ueber)
            f.show()
            f.raise_()
            f.activateWindow()
            self._folge_2d()
        elif f is not None and f.isVisible():
            f.hide()

    def _abwicklung_auffrischen(self):
        f = getattr(self, "abwicklung_fenster", None)
        if f is not None and f.isVisible():
            f.auffrischen()
            self._folge_2d()

    def _schnitt(self, an):
        """Querschnitt-Fenster (editor_schnitt) ein/aus; die Stelle markiert das 3D."""
        from . import editor_schnitt
        if an:
            if getattr(self, "schnitt_fenster", None) is None:
                self.schnitt_fenster = editor_schnitt.SchnittFenster(self)
                self.schnitt_fenster.geschlossen.connect(lambda: self.schnitt_knopf.setChecked(False))
            self.schnitt_fenster.show()
            self.schnitt_fenster.auffrischen()
        elif getattr(self, "schnitt_fenster", None) is not None:
            self.schnitt_fenster.hide()
            a = self.ansicht()
            if a is not None:
                a.markieren(a.markiert)

    # -------------------------------------------------------------- Zustand und Rückgängig
    def zustand(self):
        """Alles, was Rückgängig wiederherstellt (Eingaben samt STEP-Merkern der Zeilen und Enden)."""
        d = self.d
        if self.art == "blech":
            return dict(e=d.eingaben())
        zeilen = [copy.deepcopy(getattr(d.tabelle.cellWidget(r, 0), "step", None))
                  for r in range(d.tabelle.rowCount())]
        return dict(e=d.eingaben(), naht=d.naht_werte(), zeilen=zeilen, enden=copy.deepcopy(d._ende_step))

    def zustand_setzen(self, z):
        d = self.d
        self._still = True
        try:
            if self.art == "blech":
                d.eingaben_setzen(copy.deepcopy(z["e"]))
            else:
                self._rohr_setzen(z)
        finally:
            self._still = False
        self.zeitgeber.stop()
        self._letzter = self.zustand()
        self.aktualisieren()
        self._wh_sichern(self._letzter)        # A3: auch Rückgängig/Wiederholen gesichert

    def _rohr_setzen(self, z):
        from . import naht
        from .schneidweg_dialog import NAHT_WAHL, ohne_messung
        d = self.d
        e = copy.deepcopy(z["e"])
        d.eingaben_setzen(ohne_messung(e))
        d.d3.setChecked(e.get("d3") is True)
        for s in ("a", "b"):
            d.ende_3d[s].setChecked(bool((e.get(s) or {}).get("d3")))
        n = z.get("naht") or {}
        if d.naht_form is not None and n:
            d.naht_vorgabe.setCurrentText(n.get("naht_vorgabe") or naht.KEINE)
            w = n.get("naht_winkel")
            if isinstance(w, (int, float)):
                if hasattr(d.naht_winkel, "setValue"):
                    d.naht_winkel.setValue(w)
                else:
                    d.naht_winkel.setCurrentText(next((t for t, v in NAHT_WAHL.items() if v == w),
                                                      d.naht_winkel.currentText()))
            if n.get("naht_quelle"):
                d.naht_quelle.setCurrentText(n["naht_quelle"])
        d._ende_step = copy.deepcopy(z.get("enden") or {})
        for r, step in enumerate(z.get("zeilen") or ()):
            if r < d.tabelle.rowCount():
                d.tabelle.cellWidget(r, 0).step = copy.deepcopy(step)
        self._rohr_farben()
        d._step_hinweis()
        d.rechnen()

    def _rohr_farben(self):
        """Grün = wie gemessen (Enden: Winkel, Konturen: Anzahl), wie beim Einlesen im Schneidweg-Rechner."""
        d = self.d
        for s in ("a", "b"):
            gleich = s in d._ende_step and d._ende_werte(s) == d._ende_step[s][0]
            stil.flaeche(d.winkel[s], "ok" if gleich else None)
        d.tabelle.blockSignals(True)
        for r in range(d.tabelle.rowCount()):
            it = d.tabelle.item(r, 1)
            if it is not None:
                it.setBackground(stil.farbe(stil.GRUEN_FLAECHE) if self._zeile_step(r) is True else QColor(0, 0, 0, 0))
        d.tabelle.blockSignals(False)

    def _zeile_step(self, r):
        """True = Zeile wie gemessen, False = gemessen und geändert, None = ohne STEP."""
        combo = self.d.tabelle.cellWidget(r, 0)
        step = getattr(combo, "step", None)
        if not step:
            return None
        return step[0] == combo.currentText() and tuple(step[1]) == self.d._mass_texte(r)

    def geaendert(self):
        """Das Fenster hat neu gerechnet: Baum, Prüfmeldungen und Rückgängig nach kurzer Ruhe."""
        self._abwicklung_auffrischen()
        if not self._still:
            self.zeitgeber.start()

    def aktualisieren(self):
        beginn = time.perf_counter()
        z = self.zustand()
        if not self._still and z != self._letzter:
            self.verlauf.push(_Schritt(self, self._letzter, z))
            self._letzter = z
            self._wh_sichern(z)
        self.merkmale = self._merkmale(z)
        self._baum_fuellen()
        self._meldungen_fuellen()
        self._zurueck_pruefen()
        self._modell_zeigen(z["e"])
        a3 = self.ansicht()
        if a3 is not None:
            a3.schnitt_laengen_setzen(self.schnitt_laengen())
        self._kosten_zeigen()
        self._folge_zeigen()
        self._kacheln()
        self.eigenschaften.auffrischen()
        if getattr(self, "schnitt_fenster", None) is not None and self.schnitt_fenster.isVisible():
            self.schnitt_fenster.auffrischen()
        # A1 (Plan 3D-Editor 19.11.2026): bei großen Teilen (viele Konturen) dauert ein Neuaufbau länger; dann wartet
        # der Editor beim Tippen etwas länger auf Ruhe, statt nach jeder Ziffer neu zu rechnen (bleibt flüssig)
        if getattr(self, "arbeitsbereich", None) is not None:
            self.arbeitsbereich.auffrischen()
        dauer_ms = (time.perf_counter() - beginn) * 1000
        self.zeitgeber.setInterval(int(max(VERZOEGERUNG, min(VERZOEGERUNG_MAX, dauer_ms * 1.5))))

    # -------------------------------------------------------------- Wiederherstellung (A3)
    def _wh_einrichten(self):
        """Automatische Wiederherstellung (editor_wiederherstellung): liegt vom letzten Mal (Absturz) ein anderer
        Stand dieser Position, Leiste mit „Wiederherstellen“ zeigen; beim normalen Schließen Sicherung löschen."""
        from . import editor_wiederherstellung as ewh
        self._wh_db = getattr(self.d, "db", None)
        self._wh_schl = ewh.schluessel(self.art, self.d)
        self._wh_alt = ewh.lesen(self._wh_db, self._wh_schl)
        self.wh_leiste = None
        if hasattr(self.d, "finished"):
            self.d.finished.connect(lambda *_: ewh.loeschen(self._wh_db, self._wh_schl))
        if self._wh_alt is None:
            return
        try:
            jetzt = json.loads(json.dumps(self._letzter, default=repr))
        except (TypeError, ValueError):
            jetzt = None
        if jetzt == self._wh_alt["zustand"]:
            ewh.loeschen(self._wh_db, self._wh_schl)
            self._wh_alt = None
            return
        self.wh_leiste = ewh.Leiste(ewh.zeit_text(self._wh_alt), self._wh_schl.endswith("-neu"))
        self.wh_leiste.wiederherstellen.connect(self.wiederherstellen)
        self.wh_leiste.verwerfen.connect(self._wh_verwerfen)
        haupt = self.d.layout()
        haupt.insertWidget(max(0, haupt.indexOf(self.band) + 1), self.wh_leiste)

    def _wh_sichern(self, z):
        if getattr(self, "_wh_schl", None):
            from . import editor_wiederherstellung as ewh
            ewh.sichern(self._wh_db, self._wh_schl, z, getattr(self.d, "windowTitle", lambda: "")())

    def _wh_verwerfen(self):
        from . import editor_wiederherstellung as ewh
        self._wh_alt = None
        if self.wh_leiste is not None:
            self.wh_leiste.hide()
        if self.verlauf.count() == 0:       # noch nichts geändert: auch die Datei weg
            ewh.loeschen(self._wh_db, self._wh_schl)

    def wiederherstellen(self):
        """Gesicherten Stand setzen (ein Schritt für Rückgängig). Passt er nicht mehr (z. B. Profil inzwischen
        anders), bleibt der Stand beim Öffnen und es kommt eine verständliche Meldung."""
        alt, self._wh_alt = self._wh_alt, None
        if self.wh_leiste is not None:
            self.wh_leiste.hide()
        if alt is None:
            return False
        vorher = copy.deepcopy(self._letzter)
        try:
            self.zustand_setzen(copy.deepcopy(alt["zustand"]))
        except Exception:   # noqa: BLE001 – ein unpassender Stand darf den Editor nie beschädigen
            from . import protokoll
            protokoll.warnung("Wiederherstellung nicht möglich")
            self.zustand_setzen(vorher)
            einblendung.melden(self.d, "Der gesicherte Stand passt nicht mehr zu diesem Teil und wurde nicht "
                                       "übernommen. Es gilt der gespeicherte Stand.", fehler=True)
            return False
        if self._letzter != vorher:
            self.verlauf.push(_Schritt(self, vorher, copy.deepcopy(self._letzter)))
        self._wh_sichern(self._letzter)
        einblendung.melden(self.d, "Ungespeicherte Änderungen wiederhergestellt (Rückgängig mit Strg+Z).")
        return True

    # -------------------------------------------------------------- Merkmale
    def hand_geaendert(self):
        """Texte der Merkmale, deren STEP-Wert von Hand geändert wurde (Herkunft GEAENDERT), für die Kennzeichnung in
        Angebot und 3D-Vorschau (hand_geaendert.py, Plan 3D-Viewer V5)."""
        try:
            return [m.text for m in self._merkmale(self.zustand()) if m.herkunft == GEAENDERT]
        except Exception:       # noqa: BLE001 – Kennzeichnung ist Zusatz, nie das Speichern verhindern
            return []

    def _merkmale(self, z):
        d = self.d
        e = z["e"]
        if self.art == "blech":
            return merkmale_blech(e, getattr(d, "step_werte", None), self.start)
        from . import anbau, naht
        enden = {s: d._ende_werte(s) == werte for s, (werte, _) in d._ende_step.items()}
        zeilen = {r: self._zeile_step(r) for r in range(d.tabelle.rowCount())}
        laenge = d.k_laenge.value() if hasattr(d, "k_laenge") else d.p.get("laenge")
        naht_text = None
        if d.naht_form is not None:
            v = d.naht_vorgabe.currentText()
            if v == naht.FEST:
                w = z["naht"].get("naht_winkel")
                naht_text = (f"feste Position {rechnen.zahl(w, 0)}° ({z['naht'].get('naht_quelle')})",
                             STEP if z["naht"].get("naht_quelle") == "STEP" else MANUELL)
            else:
                naht_text = (v, VORGABE if v == naht.KEINE else MANUELL)
        anbauteile = anbau.lesen(d.p.get("anbauteile"))
        return merkmale_rohr(e, laenge, enden, {r: s for r, s in zeilen.items() if s is not None}, naht_text,
                             anbau.kurz(anbauteile) if anbauteile else None)

    def schnitt_laengen(self):
        """Rohr: {Merkmal-ID: (Schnittlänge je Kontur, alle Konturen der Zeile)} [mm] je Teil, aus den Schritten der
        Rechnung (Enden und Konturen; Zuordnung wie _bearbeitungen über die Eingabe der Kontur). Für die Mess-Tafel (Plan 3D-Viewer V2)."""
        d = self.d
        erg = getattr(d, "ergebnis", None) or {}
        schritte = erg.get("schritte") or ()
        if self.art != "rohr" or not schritte:
            return {}
        try:
            konturen = list(d.eingaben().get("konturen") or ())
        except Exception:       # noqa: BLE001 – nur Anzeige
            return {}
        frei, out = list(range(len(konturen))), {}
        for nr, x in enumerate(schritte):
            lg, ges = sw._z(x.get("laenge_stueck")), sw._z(x.get("laenge"))
            if not lg and not ges:
                continue
            if nr < 2:
                mid = ("ende:a", "ende:b")[nr]
            else:
                j = next((j for j in frei if konturen[j] == x.get("eingabe")), None)
                if j is None:
                    continue
                frei.remove(j)
                mid = f"kontur:{j}"
            alt = out.get(mid, (0.0, 0.0))
            out[mid] = (alt[0] + (lg or ges), alt[1] + (ges or lg))
        return out

    def _bearbeitungen(self):
        """Rohr: ({Merkmal-ID: (Zeit [s], Kosten [€])}, [Zeilen ohne Merkmal], Summe [s]) aus bearbeitung.liste mit
        den Schneiddaten des Angebots; ohne Schneiddaten oder Ergebnis (None)."""
        if self.art != "rohr":
            erg = self.d.ergebnis or {}
            b = erg.get("bearbeitung")
            if not b:
                return None
            satz = (erg.get("werte") or {}).get("stundensatz")
            satz = float(satz) if isinstance(satz, (int, float)) else 0.0
            werte = {mid: (s, s / 3600 * satz) for mid, s in b.items() if mid != "abgleich"}
            ohne = ([dict(text="Abgleich (STEP-Umfang, eigener Schneidweg oder eigene Laserzeit)", s=b["abgleich"],
                          eur=b["abgleich"] / 3600 * satz)] if "abgleich" in b else [])
            return werte, ohne, sum(b.values()), sum(b.values()) / 3600 * satz
        d = self.d
        erg = d.ergebnis or {}
        if not erg.get("felder") or erg.get("fehler") or not getattr(d, "k", None):
            return None
        from . import bearbeitung
        try:
            e = d.eingaben()
            p = dict(d.p, **erg["felder"], technik=sw.speichern(e))
            pr = d.profil
            t = rechnen._schneidzeit_teile(p, d.kopf, rechnen.wand_schneiden(pr), d.tabellen, d.k)
            m = rechnen.maschine(d.kopf, d.k)
            grenzen = rechnen.grenzen_lesen(p.get("kontur_grenzen")) or rechnen.kontur_regel(
                m, rechnen.wand_schneiden(pr))
            zb = rechnen.zeitbasis(d.kopf, d.k, d.tabellen)
            satz = rechnen._schritt_satz(zb, next((x for x in zb["schritte"] if x.get("schritt") == "Laser schneiden"),
                                                  None), "Laser schneiden")[1]
            zeilen = bearbeitung.liste(erg.get("schritte") or (), t, grenzen, satz)
        except Exception:       # unvollständige Eingaben, fehlende Stammdaten: ohne Zeiten
            return None
        if not zeilen:
            return None
        konturen = list(e.get("konturen") or ())
        frei = list(range(len(konturen)))
        werte, ohne = {}, []
        for x in zeilen:
            if x["schritt"] is None:
                ohne.append(x)
                continue
            if x["schritt"] < 2:
                mid = ("ende:a", "ende:b")[x["schritt"]]
            else:
                eingabe = (erg["schritte"][x["schritt"]] or {}).get("eingabe")
                j = next((j for j in frei if konturen[j] == eingabe), None)
                if j is None:
                    ohne.append(x)
                    continue
                frei.remove(j)
                mid = f"kontur:{j}"
            alt = werte.get(mid, (0.0, 0.0))
            werte[mid] = (alt[0] + x["s"], alt[1] + x["eur"])
        return werte, ohne, sum(x["s"] for x in zeilen), sum(x["eur"] for x in zeilen)

    def _baum_fuellen(self):
        b = self.baum
        b.blockSignals(True)
        b.clear()
        gruppen = {}
        wahl = None
        bearb = self._bearbeitungen()
        werte = bearb[0] if bearb else {}
        a3 = self.ansicht()
        if a3 is not None:      # Mess-Tafel: Zeit und Kosten der angeklickten Kontur, dieselben Zahlen wie im Baum
            a3.bearbeitung_setzen(dict(werte, **{"": (bearb[2], bearb[3])}) if bearb else None)
        from . import herkunft as herkunft_mod
        for m in self.merkmale:
            if m.gruppe not in gruppen:
                g = QTreeWidgetItem([m.gruppe, ""])
                g.setFlags(g.flags() & ~Qt.ItemIsSelectable)
                f = g.font(0)
                f.setBold(True)
                g.setFont(0, f)
                gruppen[m.gruppe] = g
            zeit = werte.get(m.id)
            it = QTreeWidgetItem([m.text, m.herkunft] + ([rechnen.zahl(zeit[0], 2), rechnen.zahl(zeit[1], 3)]
                                                       if zeit else []))
            if zeit:
                for spalte in (2, 3):
                    it.setTextAlignment(spalte, Qt.AlignRight | Qt.AlignVCenter)
            sh = herkunft_mod.merkmal_sicherheit(m.herkunft)
            it.setText(4, "●")
            it.setData(4, Qt.UserRole, sh)
            it.setToolTip(4, f"Sicherheit: {sh}")
            it.setForeground(4, stil.farbe(stil.GRUEN if sh == herkunft_mod.SICHER else stil.ORANGE))
            it.setData(0, Qt.UserRole, m.id)
            it.setToolTip(0, m.text)
            it.setForeground(1, stil.farbe(FARBE_HERKUNFT.get(m.herkunft, stil.TEXT)))
            gruppen[m.gruppe].addChild(it)
            if m.id == self.gewaehlt:
                wahl = it
        for name in GRUPPEN:
            if name in gruppen:
                b.addTopLevelItem(gruppen[name])
                gruppen[name].setExpanded(True)
        if bearb:       # Zeiten ohne eigenes Merkmal und die Summe = Laserzeit brutto je Teil (Plan X1)
            g = QTreeWidgetItem(["Zeiten ohne Merkmal", "", rechnen.zahl(bearb[2], 2), rechnen.zahl(bearb[3], 3)])
            g.setFlags(g.flags() & ~Qt.ItemIsSelectable)
            f = g.font(0)
            f.setBold(True)
            for spalte in (0, 2, 3):
                g.setFont(spalte, f)
            g.setToolTip(0, "Summe aller Zeilen = Laserzeit brutto je Teil (ohne Einsparung gemeinsamer Schnitte). "
                            "Gewinde, Senken, Flowdrill und Bohren sind Zusatzarbeiten (€/Stück).")
            for x in bearb[1]:
                it = QTreeWidgetItem([x["text"], "", rechnen.zahl(x["s"], 2), rechnen.zahl(x["eur"], 3)])
                it.setFlags(it.flags() & ~Qt.ItemIsSelectable)
                it.setForeground(0, stil.farbe(stil.TEXT_GRAU))
                g.addChild(it)
            for it in [g] + [g.child(n) for n in range(g.childCount())]:
                for spalte in (2, 3):
                    it.setTextAlignment(spalte, Qt.AlignRight | Qt.AlignVCenter)
            b.addTopLevelItem(g)
            g.setExpanded(True)
        neu = getattr(self.d, "zusatz_neu", None) or []
        if neu:                 # CAD-009: im 3D angelegte Zusatzarbeiten, gespeichert mit OK
            g = QTreeWidgetItem(["Zusatzarbeiten neu (mit OK)", ""])
            g.setFlags(g.flags() & ~Qt.ItemIsSelectable)
            f = g.font(0)
            f.setBold(True)
            g.setFont(0, f)
            for x in neu:
                ganz = isinstance(x.get("menge"), int) or (isinstance(x.get("menge"), float) and x["menge"].is_integer())
                it = QTreeWidgetItem([f"{x['name']}" + (f" × {x['menge']:g}" if x.get("menge") and ganz else "") +
                                      (f" – {x['text'][8:]}" if str(x.get("text") or "").startswith("aus 3D: ") else ""),
                                      "3D"])
                it.setData(0, Qt.UserRole, x.get("merkmal"))
                g.addChild(it)
            b.addTopLevelItem(g)
            g.setExpanded(True)
        if wahl is not None:
            b.setCurrentItem(wahl)
        b.blockSignals(False)

    def _meldungen_fuellen(self):
        d = self.d
        liste = self.meldungen
        liste.blockSignals(True)
        liste.clear()
        self.befunde = list(d.pruefung())
        erg = d.ergebnis or {}
        eintraege = [(b.stufe, b.zeile(), ziele(b)) for b in self.befunde]
        eintraege += [(dfm.FEHLER, f, []) for f in erg.get("fehler") or ()]
        eintraege += [(dfm.HINWEIS, h, []) for h in erg.get("hinweise") or ()]
        for stufe, text, z in sorted(eintraege, key=lambda t: -dfm.RANG[t[0]]):
            it = QListWidgetItem(f"{stufe}: {text}")
            it.setForeground(stil.farbe(FARBE_STUFE[stufe]))
            it.setData(Qt.UserRole, z)
            it.setToolTip(text + ("\nKlick zeigt die Stelle" if z else ""))
            liste.addItem(it)
        if not eintraege:
            it = QListWidgetItem("Keine Prüfmeldungen")
            it.setForeground(stil.farbe(stil.GRUEN))
            liste.addItem(it)
        liste.blockSignals(False)
        n = len(eintraege)
        # E2 (Verbesserungsplan 06.11.2026): ohne Meldungen nur eine Zeile hoch statt einer leeren Fläche
        if eintraege:
            liste.setMaximumHeight(16777215)
        else:
            liste.setMaximumHeight(liste.sizeHintForRow(0) + 2 * liste.frameWidth() + 4)
        self.meldung_titel.setText(f"<b>Prüfmeldungen</b> ({n})" if n else "<b>Prüfmeldungen</b>")
        self.leiste_unten.zaehler_setzen([e[0] for e in eintraege])

    def _zurueck_pruefen(self):
        m = next((x for x in self.merkmale if x.id == self.gewaehlt), None)
        self.zurueck_knopf.setEnabled(m is not None and m.herkunft == GEAENDERT)

    # -------------------------------------------------------------- Auswahl
    def waehlen(self, merkmal_id):
        """Merkmal wählen: im Baum markieren und in Tabelle, Skizze und 3D zeigen."""
        self.gewaehlt = merkmal_id
        b = self.baum
        b.blockSignals(True)
        for i in range(b.topLevelItemCount()):
            g = b.topLevelItem(i)
            for k in range(g.childCount()):
                if g.child(k).data(0, Qt.UserRole) == merkmal_id:
                    b.setCurrentItem(g.child(k))
        b.blockSignals(False)
        self._zeigen(merkmal_id)
        self._zurueck_pruefen()
        if getattr(self, "arbeitsbereich", None) is not None:
            self.arbeitsbereich.auffrischen()

    def _baum_gewaehlt(self, it):
        if it is not None and it.data(0, Qt.UserRole):
            self.waehlen(it.data(0, Qt.UserRole))

    def _meldung_gewaehlt(self, it):
        z = it.data(Qt.UserRole) if it is not None else None
        if not z:
            return
        self.waehlen(z[0])
        if len(z) > 1:
            self._zeilen_markieren([int(x.split(":")[1]) for x in z if x.startswith("kontur:")])

    def _zeilen_markieren(self, zeilen):
        """Mehrere Konturzeilen markieren (z. B. beide Konturen eines zu schmalen Stegs)."""
        t = self.d.tabelle
        if not zeilen:
            return
        t.blockSignals(True)
        t.clearSelection()
        for r in zeilen:
            if 0 <= r < t.rowCount():
                t.selectionModel().select(t.model().index(r, 0),
                                          QItemSelectionModel.Select | QItemSelectionModel.Rows)
        t.blockSignals(False)
        if self.art == "rohr":
            self.d._auswahl_tabelle()
        self._3d_markieren([f"kontur:{r}" for r in zeilen])

    def _tabelle_gewaehlt(self):
        zeilen = sorted({i.row() for i in self.d.tabelle.selectedIndexes()})
        if zeilen and self.gewaehlt != f"kontur:{zeilen[0]}":
            self.gewaehlt = f"kontur:{zeilen[0]}"
            self.waehlen(self.gewaehlt)

    def _schenkel_gewaehlt(self):
        r = self.d.schenkel.currentRow()
        if r >= 0 and self.gewaehlt != f"biegung:{r}":
            self.waehlen(f"biegung:{r}")

    def _zeigen(self, mid):
        d = self.d
        art, _, nr = mid.partition(":")
        if art == "kontur":
            r = int(nr)
            if 0 <= r < d.tabelle.rowCount() and r not in {i.row() for i in d.tabelle.selectedIndexes()}:
                d.tabelle.selectRow(r)
                d.tabelle.scrollToItem(d.tabelle.item(r, 1))
        elif art == "biegung" and self.art == "blech" and d.schenkel.rowCount() > int(nr):
            d.schenkel.blockSignals(True)
            d.schenkel.selectRow(int(nr))
            d.schenkel.blockSignals(False)
        elif art == "ende":
            d.winkel[nr].setFocus()
        elif art == "naht":
            d.naht_vorgabe.setFocus()
        elif art == "gravur":
            d.gravur.setFocus()
        elif art == "knickrahmen" and hasattr(d, "knick_knopf"):
            d.knick_knopf.setFocus()
        if self.art == "blech":
            d.skizze.markieren(mid)
        self._abwicklung_auffrischen()
        self._3d_markieren([mid])
        if self.eigenschaften.mid != mid:
            self.eigenschaften.zeigen(mid)

    def _3d_markieren(self, ids):
        a = self.ansicht()
        if a is None:
            return
        if self.art == "blech" or self._modell_aus_eingaben():
            a.markieren(ids)
            return
        a.markieren((), self._z_bereich(ids))

    def _z_bereich(self, ids):
        """Rohr (STEP-Netz, Achse Z ab Ende A): Bereich längs der Achse um die Konturen bzw. das Ende."""
        from . import skizze as sk
        a = self.ansicht()
        if a is None or a.modell is None or getattr(self.d, "biegerohr", None):
            return None             # Biegerohr: das Netz ist gebogen, Lagen gelten am gestreckten Rohr
        d = self.d
        z0, z1 = a.modell.min[2], a.modell.max[2]
        bereiche = []
        e = d.eingaben()
        lagen = {x["zeile"]: x for x in sk.lagen(e.get("konturen") or [], z1 - z0, getattr(d, "qs", None)) if x.get("nr") == 0}
        hoehe = max(sw._z(d.profil.get("a")), sw._z(d.profil.get("b")), 10.0)
        for mid in ids:
            art, _, nr = mid.partition(":")
            if art == "kontur" and int(nr) in lagen:
                x = lagen[int(nr)]
                h = max(sw._z(x.get("huelle")), 6.0) / 2 + 2
                bereiche.append((z0 + x["x"] - h, z0 + x["x"] + h))
            elif art == "ende":
                w = math.radians(min(sw._z((e.get(nr) or {}).get("winkel")), 80))
                tief = hoehe * math.tan(w) + 3
                bereiche.append((z0 - 1, z0 + tief) if nr == "a" else (z1 - tief, z1 + 1))
        if not bereiche:
            return None
        return min(b[0] for b in bereiche), max(b[1] for b in bereiche)

    def _3d_geklickt(self, treffer):
        """Klick auf eine Linie in der 3D-Ansicht: Merkmal wählen (Blech: Kennung der Linie, Rohr: nächste Kontur
        bzw. Ende längs der Achse)."""
        if self.art == "blech" or (self._modell_aus_eingaben() and treffer.get("id")):
            if treffer.get("id"):
                self.waehlen(treffer["id"])
            return
        kennung = self._kennung_bei(treffer.get("punkt"))
        if kennung:
            self.waehlen(kennung)

    def _kennung_bei(self, punkt):
        """Rohr ohne Kennungen im Netz (STEP-Netz): Merkmal zum 3D-Punkt (nächste Kontur längs der Achse; liegen
        mehrere an derselben Stelle, entscheidet die Lage am Umfang, P5.1) bzw. Ende; None ohne Modell."""
        from . import skizze as sk
        if getattr(self.d, "biegerohr", None) or punkt is None:
            return None
        a = self.ansicht()
        if a is None or a.modell is None:
            return None
        z0, z1 = a.modell.min[2], a.modell.max[2]
        x = punkt[2] - z0
        qs = getattr(self.d, "qs", None)
        s_p = None
        if qs is not None and qs.umfang:      # Lage am Umfang aus dem Punkt (Mitte des Querschnitts = Mitte Modell)
            u = -(punkt[0] - (a.modell.min[0] + a.modell.max[0]) / 2)
            v = punkt[1] - (a.modell.min[1] + a.modell.max[1]) / 2
            s_p = sk.uv_zu_s(qs, u, v)
        e = self.d.eingaben()
        kand = []
        for lage in sk.lagen(e.get("konturen") or [], z1 - z0, qs):
            dist = abs(lage["x"] - x) - max(sw._z(lage.get("huelle")), 6.0) / 2
            ds = 0.0
            if s_p is not None:
                d_ = abs(sk.s_lage(qs, lage["eingabe"]) % qs.umfang - s_p)
                ds = min(d_, qs.umfang - d_)
            kand.append((dist, ds, f"kontur:{lage['zeile']}"))
        beste = None
        if kand:
            d_min = min(k[0] for k in kand)
            beste = min((k for k in kand if k[0] <= d_min + 3.0), key=lambda k: (k[1], k[0]))
            beste = (beste[0], beste[2])
        enden = [(x, "ende:a"), (z1 - z0 - x, "ende:b")]
        ende = min(enden)
        if beste is None or (ende[0] < 5 and ende[0] < beste[0]):
            beste = ende
        return beste[1]

    def pruefen_setzen(self):
        """P3.1: unsichere Merkmale der Importanalyse (Konfidenz unter 90 %, bauteil_analyse) gelb in 3D und
        Abwicklung. Nur Anzeige; Teile ohne Analyse (von Hand, alte Positionen) zeigen nichts."""
        from . import abwicklung, bauteil_analyse as ba, rohr3d
        d = self.d
        qs, p, skizze = getattr(d, "qs", None), getattr(d, "p", None), getattr(d, "skizze", None)
        try:
            liste = abwicklung.unsichere(qs, ba.aus_position(p), getattr(skizze, "L", None)) if qs and p else []
        except (TypeError, ValueError, KeyError, AttributeError):
            liste = []
        if skizze is not None:
            skizze.pruefen = liste
        a = self.ansicht()
        if a is None or a.modell is None:
            return
        eigen = self._modell_aus_eingaben()
        mn, mx = a.modell.min, a.modell.max
        punkte = []
        for m in liste:
            (u, v) = (0.0, qs.H / 2) if m["s"] is None else qs.s_zu_uv(m["s"] % qs.umfang)[0]
            if eigen:
                pt = rohr3d._xyz(m["x"], u, v)
            else:
                pt = ((mn[0] + mx[0]) / 2 - u, (mn[1] + mx[1]) / 2 + v, mn[2] + m["x"])
            punkte.append((pt, m["text"]))
        a.pruef_punkte = punkte
        a.update()

    def _3d_ueber(self, treffer):
        """P5.2: Maus über einer Linie im 3D: dieselbe Kontur in Skizze und Abwicklung hervorheben."""
        kennung = None
        if treffer:
            kennung = treffer.get("id") if self._modell_aus_eingaben() else self._kennung_bei(treffer.get("punkt"))
        zeile = None
        if isinstance(kennung, str) and kennung.startswith("kontur:"):
            try:
                zeile = int(kennung.split(":")[1])
            except ValueError:
                zeile = None
        for b in (getattr(self.d, "skizze", None), getattr(getattr(self, "abwicklung_fenster", None), "bild", None)):
            if b is not None and hasattr(b, "hover_setzen"):
                b.hover_setzen(zeile)

    def _skizze_ueber(self, zeile):
        """P5.2: Maus über einer Kontur in Skizze bzw. Abwicklung: im 3D hervorheben."""
        a = self.ansicht()
        if a is not None:
            a.hover_setzen(f"kontur:{zeile}" if zeile is not None else None)

    # -------------------------------------------------------------- Zurücksetzen auf den Ursprung
    def ursprung_import(self):
        """Eingaben wie aus STEP/DXF importiert (beim Import in der Position gemerkt) oder None. Blech ohne
        Importstand: die Werte des STEP-Imports (step_werte)."""
        d = self.d
        if self.art == "blech":
            u = getattr(d, "ursprung", None) or getattr(d, "step_werte", None)
            return copy.deepcopy(u) if isinstance(u, dict) else None
        u = (getattr(d, "_mess_extra", None) or {}).get("ursprung")
        return copy.deepcopy(u) if isinstance(u, dict) else None

    def _ursprung_alt(self):
        """Ältere Position ohne gemerkten Importstand: Merkmale mit STEP-Wert, die geändert wurden."""
        return [m.id for m in self.merkmale if m.herkunft == GEAENDERT]

    def _ursprung_pruefen(self):
        a = self.ursprung_aktionen
        a[OEFFNEN].setEnabled(self.zustand() != self.oeffnen)
        imp = self.ursprung_import() is not None
        a[IMPORT].setEnabled(imp or bool(self._ursprung_alt()))
        a[IMPORT].setText("Alles wie aus STEP/DXF importiert" if imp or not self._ursprung_alt() else
                          "Alle Merkmale auf STEP-Wert")
        a[IMPORT].setToolTip(a[IMPORT].toolTip() if imp else
                             "Kein Importstand gespeichert (Position vor Version 0.9.243 importiert oder von Hand "
                             "angelegt): setzt alle geänderten Merkmale mit STEP-Wert zurück; gelöschte Konturen "
                             "kommen nur mit „STEP neu einlesen“ zurück")

    def ursprung(self, wie=OEFFNEN, fragen=True):
        """Ganzes Teil zurücksetzen: OEFFNEN = Stand beim Öffnen des Fensters, IMPORT = wie aus STEP/DXF
        importiert. Ohne Rückfrage (B3; fragen bleibt für ältere Aufrufe), danach ein Schritt für Rückgängig."""
        d = self.d
        u = self.ursprung_import() if wie == IMPORT else None
        alt = self._ursprung_alt() if wie == IMPORT and u is None else []
        if wie == IMPORT and u is None and not alt:
            einblendung.melden(d, "Für dieses Teil ist kein Stand aus STEP oder DXF gespeichert.")
            return False
        if wie == OEFFNEN and self.zustand() == self.oeffnen:
            return False
        # B3 (Verbesserungsplan 06.11.2026): ohne Rückfrage, die Einblendung bietet „Rückgängig“ (wie Strg+Z)
        self.zeitgeber.stop()
        self.aktualisieren()                # offene Eingaben vorher als eigener Schritt
        self._still = True
        try:
            if wie == OEFFNEN:
                if self.art == "blech":
                    d.eingaben_setzen(copy.deepcopy(self.oeffnen["e"]))
                else:
                    self._rohr_setzen(copy.deepcopy(self.oeffnen))
            elif u is not None and self.art == "blech":
                d.eingaben_setzen(dict(u, stueck=d.stueck.value()))
            elif u is not None:
                d.aus_position = False
                d.eingaben_setzen(u, mit_messung=True)
                d.d3.setChecked(u.get("d3") is True)
                for s in ("a", "b"):
                    d.ende_3d[s].setChecked(bool((u.get(s) or {}).get("d3")))
                self._rohr_farben()
                d.rechnen()
            else:
                for mid in alt:
                    self.zuruecksetzen(mid)
        finally:
            self._still = False
        self.zeitgeber.stop()
        self.aktualisieren()                # ein Schritt für Rückgängig
        einblendung.melden(d, "Teil wie beim Öffnen." if wie == OEFFNEN else "Teil wie aus STEP/DXF importiert."
                           if u is not None else "Geänderte Merkmale auf STEP-Wert zurückgesetzt.",
                           aktion=("Rückgängig", self.verlauf.undo))
        return True

    # -------------------------------------------------------------- Zurücksetzen
    def zuruecksetzen(self, mid=None):
        """Gewähltes Merkmal auf den STEP-Wert zurücksetzen (ein Schritt für Rückgängig)."""
        mid = mid or self.gewaehlt
        d = self.d
        if not mid:
            return False
        art, _, nr = mid.partition(":")
        if self.art == "rohr":
            if art == "ende" and nr in d._ende_step:
                w, achse, sattel, richtung, wb, gegen = d._ende_step[nr][0][:6]
                kontur = d._ende_step[nr][0][6] if len(d._ende_step[nr][0]) > 6 else "null"
                d.kontur[nr] = json.loads(kontur)
                d._kontur_text(nr)
                d.gegen[nr] = json.loads(gegen)
                d._gegen_text(nr)
                d.achse[nr].setCurrentText(achse)
                d.winkel[nr].setValue(w)
                d.winkel_b[nr].setValue(wb)
                d.sattel[nr].setValue(sattel)
                d.richtung[nr].setCurrentText(richtung)
            elif art == "kontur":
                r = int(nr)
                combo = d.tabelle.cellWidget(r, 0)
                step = getattr(combo, "step", None)
                if not step:
                    return False
                combo.setCurrentText(step[0])
                d.tabelle.blockSignals(True)
                for i, text in enumerate(step[1]):
                    d.tabelle.item(r, 2 + i).setText(text)
                d.tabelle.blockSignals(False)
            else:
                return False
            self._rohr_farben()
            d.rechnen()
            return True
        step = getattr(d, "step_werte", None)
        if not step:
            return False
        e = d.eingaben()
        if art == "kontur" and int(nr) < len(step.get("konturen") or []) and int(nr) < len(e["konturen"]):
            e["konturen"][int(nr)] = copy.deepcopy(step["konturen"][int(nr)])
        elif art == "biegung" and int(nr) < min(len(step.get("schenkel") or []), len(e["schenkel"])):
            e["schenkel"][int(nr)] = copy.deepcopy(step["schenkel"][int(nr)])      # nur diese Biegung
        elif art == "teil":
            for k in ("art", "form", "punkte", "laenge", "breite", "eckradius", "kantlaenge", "dicke"):
                e[k] = step.get(k)
        else:
            return False
        d.eingaben_setzen(e)
        return True
