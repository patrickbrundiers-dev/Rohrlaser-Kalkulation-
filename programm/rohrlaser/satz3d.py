"""Fenster „Satz in 3D“ (Patrick 24.10.2026, Schritt 2 „A“): ein Satz aus Rohrlaserteilen, der keine
Schweißbaugruppe ist (z. B. ein Rahmen, den der Kunde als Stecksystem möchte), in der Einbaulage der STEP-Datei.

- Steckverbindungen wie im Editor der Schweißbaugruppe (gemeinsamer Code baugruppe_dialog.SteckEditor): zwei
  markierte Rohre (Reiter Teile oder Strg+Klick im 3D) oder „Alle Stöße stecken“ aus den Stößen der STEP-Messung.
  Die Rohre zeigt das 3D aus den Eingaben, mit Schlitzen und Nasen (baugruppe_ansicht.rohr_netz).
- Längsnaht per Klick: „Längsnaht wählen“ an, dann die Fläche eines Rohrs anklicken; Quadrat-/Rechteckrohr: Mitte
  der Wand, Rundrohr: genau dort. Ergebnis: feste Position, Quelle manuell (wie der Dialog Schweißnaht).
- Auswahl im 3D (Patrick 26.10.2026): Klick auf ein Teil (auch nahe einer Kante) markiert es in der Liste, Strg+Klick
  nimmt es dazu bzw. weg; auf dem Reiter Steckverbindungen markiert der Klick die Verbindungen des Teils (zwei Teile:
  die Verbindung zwischen ihnen), eine Zeile dort zeigt Aufnahme und Stecker blau. Doppelklick wählt die ganze
  Gehrungskette, Rechtsklick öffnet ein Menü (AuswahlEditor).
- Knickrahmen (Schritt 2b): markierte Quadrat-/Rechteckrohre, die mit Gehrung aneinanderstoßen, werden wie im
  STEP-Prüfdialog ein Knickrahmen (knickverbindung.py): eine Position mit dem gestreckten Rohr, V-Ausschnitten und
  Zusatzarbeit Knicken; die Rohre fallen weg bzw. zählen je Satz weniger. Mehrere gleiche Rahmen im Satz werden
  eine Position mit „je Satz“ = Anzahl.

Gespeichert wird je Satz in angebote.satz_daten {Satz: {steckverbindungen, stoesse}}; die Teile finden ihre
Verbindung über die Kennung in Schlitzen und Nasen (bleibt beim Kopieren des Angebots gleich). Schlitze, Nasen,
Länge und Schneidweg schreibt das Angebot mit OK (AngebotSeite.stecken_anwenden), die Längsnaht in die Felder
naht_vorgabe, naht_winkel und naht_quelle."""
import copy

from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog, QDialogButtonBox, QHBoxLayout,
                               QHeaderView, QLabel, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import schneidweg as sw, steckverbindung, tastatur
from .editor_ursprung import UrsprungEditor
from .angebot import ist_muster
from .muster_haken import MusterHaken
from .angebot import ist_baugruppe
from .baugruppe_dialog import (FEHLER_FARBE, GRAU, AuswahlEditor, KnickEditor, LaengsnahtEditor, MontageEditor, SteckEditor, VorschlagEditor,
                               _text, teile_markieren)
from .baugruppe_step import StepBaugruppe
from .bg_verlauf import BgVerlauf
from .verbund_kontur import VerbundKonturen

TEIL = "teil:"              # Kennung der Dreiecke im 3D: teil:<Nummer des Körpers>


def satz_teile(positionen, satz):
    """Indizes der Positionen des Satzes (ohne Schweißbaugruppen-Position)."""
    return [i for i, q in enumerate(positionen) if satz and (q.get("satz") or None) == satz and not ist_baugruppe(q)]


def saetze(positionen):
    """Namen der Sätze im Angebot, in der Reihenfolge der Positionen."""
    out = []
    for q in positionen:
        s = q.get("satz")
        if s and s not in out and not ist_baugruppe(q):
            out.append(s)
    return out


def verbindungen_laden(daten, positionen, indizes):
    """Gespeicherte Verbindungen des Satzes mit den heutigen Positions-IDs (Suche über die Kennung, sonst die alte
    ID); Verbindungen, deren Teile fehlen, fallen weg."""
    out = []
    for v in steckverbindung.liste(daten):
        auf, st = steckverbindung.teile_finden(positionen, indizes, v["id"], v)
        if auf is None or st is None:
            continue
        v = copy.deepcopy(v)
        v["aufnahme"] = dict(v.get("aufnahme") or {}, id=positionen[auf]["id"], pos=positionen[auf].get("pos"))
        v["stecker"] = dict(v.get("stecker") or {}, id=positionen[st]["id"], pos=positionen[st].get("pos"))
        out.append(v)
    return out


class _Teile(QTableWidget):
    def markierte(self):
        return sorted({i.row() for i in self.selectionModel().selectedRows()})


class Satz3dDialog(SteckEditor, LaengsnahtEditor, KnickEditor, VorschlagEditor, MontageEditor, AuswahlEditor,
                   StepBaugruppe, UrsprungEditor, BgVerlauf, VerbundKonturen, QDialog):
    """satz: Name des Satzes; positionen: alle Positionen des Angebots; daten: gespeicherte Daten des Satzes
    (db.satz_daten); netze {Positions-ID: Netz-Bytes}. Ergebnis nach OK in self.ergebnis: dict(stecken = dict(weg,
    dazu), naehte = {Positions-ID: Nahtfelder}, daten = Daten des Satzes zum Speichern, knicke = neue Knickrahmen
    [dict(koerper = [(Positions-ID, Nr. der Lage)], leit, eingaben, netz, text)])."""
    STECK_WAS = "Satz"
    AKTUALISIEREN_ZEIGT = True      # verbund_kontur: aktualisieren() zeichnet das 3D neu
    STECK_MARKIEREN = "im Reiter „Teile“ (oder im 3D mit Strg+Klick)"
    STECK_OHNE_STOESSE = ("Die Lage der Rohrenden kennt nur ein Satz, der mit diesem Programmstand aus der STEP-Datei "
                          "eingelesen wurde (Datei neu einlesen).")

    def __init__(self, parent, satz, positionen, profile=None, einstellungen=None, netze=None, daten=None,
                 nur_lesen=False):
        super().__init__(parent)
        self.setWindowTitle(f"Satz in 3D: {satz}")
        self.resize(1400, 860)
        self.satz, self.positionen, self.nur_lesen = satz, positionen, nur_lesen
        self.profile = profile or getattr(getattr(parent, "k", None), "profile", None) or {}
        self.einstellungen = einstellungen or {}
        self.netze, self._netz_cache = netze or {}, {}
        indizes = satz_teile(positionen, satz)
        self.teile = [dict(_id=positionen[i]["id"], _q=positionen[i], drin=True, knoten="") for i in indizes]
        daten = daten or {}
        verbindungen = verbindungen_laden(daten, positionen, indizes)
        self.steck_alt = copy.deepcopy(verbindungen)
        self.bg = dict(steckverbindungen=[self._steck_flach(v) for v in verbindungen],
                       stoesse=[s_ for s_ in daten.get("stoesse") or () if isinstance(s_, dict)],
                       explosionen=[e for e in daten.get("explosionen") or () if isinstance(e, dict)])
        self.laengsnaehte = {}      # Positions-ID -> Nahtwinkel (per Klick gewählt)
        self.knicke = []            # neue Knickrahmen (mit OK zu Positionen)
        self.ergebnis, self._koerper = None, []
        self._k, self._masse = getattr(parent, "k", None), None     # ASM-008: Gewicht und Schwerpunkt (Paket C)

        lay = QVBoxLayout(self)
        kopf = QLabel(f"<b>Satz {satz}</b>: {len(self.teile)} Teile in der Einbaulage der STEP-Datei. Zwei Rohre "
                      "markieren (Reiter Teile oder Strg+Klick im 3D) und „Steckverbindung hinzufügen“, oder „Alle Stöße "
                      "stecken“; Längsnaht: „Längsnaht wählen“ und die Fläche eines Rohrs anklicken; Rohre mit Gehrung: "
                      "markieren (Doppelklick im 3D wählt die ganze Kette) und „Knickrahmen erstellen …“. Rechtsklick "
                      "im 3D: Menü.")
        kopf.setWordWrap(True)
        kopf.setStyleSheet(f"color: {GRAU};")
        self.kopf_hinweis = kopf      # steht im Rahmen rechts unter dem Ergebnis (N1)
        # Musterteil (Patrick 28.10.2026): in allen Editoren gleich; hier für alle Teile des Satzes
        self.muster_haken = MusterHaken(dict(muster="ja") if self.teile and all(
            ist_muster(t["_q"]) for t in self.teile) else None)
        self.muster_haken.setText("Satz als Muster")
        self.muster_haken.setEnabled(not nur_lesen)
        # Anzahl Sätze (Patrick 31.10.2026): wie im Fenster „Satz bearbeiten“, die Stückzahlen folgen mit OK
        from . import satz_menge
        from .eingabe import RechenSpinGanz
        from .mengen_dialog import STUECK_MAX
        zeile = QHBoxLayout()
        zeile.addWidget(self.muster_haken)
        zeile.addSpacing(24)
        zeile.addWidget(QLabel("Anzahl Sätze:"))
        n = satz_menge.anzahl(positionen, satz)
        self.saetze_alt = int(round(n)) if n else None
        self.saetze_feld = RechenSpinGanz()
        self.saetze_feld.setRange(1, STUECK_MAX)
        self.saetze_feld.setValue(self.saetze_alt or 1)
        self.saetze_feld.setSuffix(" Sätze")
        self.saetze_feld.setToolTip("Stückzahl aller Teile des Satzes = Sätze × Stück je Satz (mit OK).")
        self.saetze_feld.setEnabled(not nur_lesen)
        zeile.addWidget(self.saetze_feld)
        zeile.addStretch(1)
        lay.addLayout(zeile)
        # Einkauf je Satz (Patrick 07.11.2026): dieselben Felder wie im Fenster „Satz bearbeiten“
        from .einkauf_felder import EinkaufFelder
        self.einkauf = EinkaufFelder(positionen, satz=satz, nur_lesen=nur_lesen)
        lay.addWidget(self.einkauf)
        self._teil_kosten = {}          # CAD-005: Selbstkosten je Teil für die Kostenfarben im 3D
        self.kosten_feld = self._kosten_feld(parent, positionen, satz, n, self._teil_kosten)
        self.varianten_feld = self._varianten_feld(parent, positionen, satz, n)      # ASM-005 (Paket C)
        teilung = QSplitter(Qt.Horizontal)
        self.reiter = QTabWidget()
        self.reiter.addTab(self._seite_teile(), "Teile")
        self.reiter.addTab(self._seite_stecken(), "Steckverbindungen")
        self._sync = False
        self.steck_tab.itemSelectionChanged.connect(self._steck_gewaehlt)
        self.reiter.currentChanged.connect(lambda _: (self._steck_aus_teilen(), self.zeigen()))
        teilung.addWidget(self.reiter)
        from .baugruppe_ansicht import BaugruppenAnsicht
        self.ansicht3d = BaugruppenAnsicht(geaendert=self.zeigen, vor_messen=self.laengsnaht_aus)
        self.ansicht3d.naehte_knopf.hide()          # im Satz keine Nahtgruppen
        self.laengsnaht_knopf_anlegen(nur_lesen)
        self.montage_knopf_anlegen()
        self.kontur_knopf_anlegen(nur_lesen)        # S8: Konturen am Teil im 3D bearbeiten (verbund_kontur)
        self.verlauf_anlegen(nur_lesen)             # Rückgängig der 3D-Schritte (Plan 3D-Viewer V4)
        self.ansicht3d.ansicht.angeklickt.connect(self.geklickt)
        self.auswahl_signale()
        from .auswahl3d import TeileKopplung       # Auswahl im 3D <-> Liste (CAD-Entwicklungsplan Paket 3)
        self.kopplung_3d = TeileKopplung(
            self.ansicht3d.ansicht, lambda: getattr(self, "_koerper", []),
            lambda pid: next((t["_q"] for t in self.teile if t["_id"] == pid), None),
            self.auswahl, self.auswahl_setzen, TEIL)
        from .explosion_dialog import ablage_einhaengen     # Explosionsansichten mit dem Satz (20.11.2026)
        ablage_einhaengen(self.ansicht3d.ansicht, lambda: self.bg, parent)
        teilung.addWidget(self.ansicht3d)
        teilung.setSizes([560, 840])
        lay.addWidget(teilung, 1)
        self.teilung = teilung
        self.fehler = QLabel()
        self.fehler.setStyleSheet(f"color: {FEHLER_FARBE};")
        self.fehler.setWordWrap(True)
        lay.addWidget(self.fehler)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(self._ok)
        knoepfe.rejected.connect(self.reject)
        knoepfe.button(QDialogButtonBox.Ok).setEnabled(not nur_lesen)
        from .umwandeln_dialog import knoepfe_einbauen          # Satz umwandeln (06.11.2026)
        self.umwandeln_knoepfe = knoepfe_einbauen(self, knoepfe, (
            ("In Schweißbaugruppe umwandeln …", "bg", "Speichern und den Satz in eine Schweißbaugruppe umwandeln "
             "(Editor der Baugruppe mit allen Teilen, Anzahl Baugruppen = Anzahl Sätze)"),
            ("Satz auflösen", "auf", "Speichern und den Satz in Einzelteile auflösen (Stückzahlen bleiben)")),
            aktiv=not nur_lesen)
        lay.addWidget(knoepfe)
        self._rahmen_bauen()
        tastatur.enter_sperren(self)        # Enter nach einer Eingabe schließt das Fenster nicht
        self.aktualisieren()
        self.vorschlaege_info_neu()
        self.ursprung_merken()

    # -------------------------------------------------------------- Zurücksetzen auf den Ursprung (editor_ursprung)
    def _ursprung_kopf(self):
        return dict(saetze=self.saetze_feld.value(), muster=self.muster_haken.isChecked())

    def _ursprung_kopf_setzen(self, k):
        self.saetze_feld.setValue(k["saetze"])
        self.muster_haken.setChecked(k["muster"])

    def _ursprung_anzeigen(self):
        self.steck_tab.aufbauen()
        self.aktualisieren()
        self.vorschlaege_info_neu()

    def ursprung_import(self):
        """Satz wie aus STEP: ohne Steckverbindungen, neue Knickrahmen und per Klick gewählte Längsnähte (schon
        angelegte Knickrahmen sind eigene Positionen und bleiben). Nur für Sätze aus einer STEP-Datei."""
        if not (self.bg.get("stoesse") or self.netze):
            return None
        bg = dict(copy.deepcopy(self.bg), steckverbindungen=[])
        return dict(bg=bg, teile=[dict(t) for t in self.teile], knicke=[], laengsnaehte={}, getrennt=[], lagen={},
                    kopf=self._ursprung_kopf())

    # -------------------------------------------------------------- Teile
    def _seite_teile(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.teile_tab = _Teile(0, 6)
        self.teile_tab.setHorizontalHeaderLabels(["Pos.", "Artikel", "Profil", "Länge [mm]", "Längsnaht",
                                                  "Knickrahmen"])
        self.teile_tab.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.teile_tab.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.teile_tab.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        self.teile_tab.itemSelectionChanged.connect(self.zeigen)
        lay.addWidget(self.teile_tab, 1)
        zeile = self.knick_knoepfe()
        self._step_k, self._ursprung_k = self.step_knopf(), self.ursprung_knopf()
        zeile.insertWidget(zeile.count() - 1, self._step_k)
        self._stl_k = self.stl_knopf()
        zeile.insertWidget(zeile.count() - 1, self._stl_k)
        zeile.insertWidget(zeile.count() - 1, self._ursprung_k)
        self._teile_zeile = zeile
        lay.addLayout(zeile)
        return w

    # -------------------------------------------------------------- Rahmen wie alle Editoren (N1, 07.11.2026)
    def _rahmen_bauen(self):
        """Menüband oben, Teile des Satzes links, 3D und Reiter in der Mitte, Ergebnis rechts, Kacheln und
        Prüfmeldungen unten (gruppen_rahmen), wie in der Schweißbaugruppe und im Rohr-/Blech-Editor."""
        from .gruppen_rahmen import GruppenRahmen
        links = QWidget()
        ll = QVBoxLayout(links)
        ll.setContentsMargins(0, 0, 0, 0)
        self.struktur = QTreeWidget()
        self.struktur.setHeaderLabels(["Struktur", "Länge [mm]"])
        self.struktur.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.struktur.setToolTip("Teile des Satzes: Klick markiert das Teil im 3D und im Reiter Teile, Strg+Klick "
                                 "nimmt Teile dazu")
        self.struktur.itemSelectionChanged.connect(self._struktur_gewaehlt)
        self.struktur.header().setStretchLastSection(False)
        self.struktur.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.struktur.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        ll.addWidget(self.struktur, 1)
        rechts = [self.fehler, self.kopf_hinweis]
        if self.varianten_feld is not None:
            rechts.insert(0, self.varianten_feld)
        if self.kosten_feld is not None:
            rechts.insert(0, self.kosten_feld)
        self.rahmen = GruppenRahmen(self, self.teilung, links, self.reiter, rechts,
                                    ansicht3d=self.ansicht3d, kacheln=self._rahmen_kacheln,
                                    meldungen=lambda: [self.fehler.text() and "FEHLER: " + self.fehler.text()])
        self._teile_zeile.removeWidget(self._ursprung_k)
        self._teile_zeile.removeWidget(self._step_k)
        self._teile_zeile.removeWidget(self._stl_k)
        self.rahmen.einsetzen("Konstruktion", "Bearbeiten", self._ursprung_k)
        self.rahmen.einsetzen("Ausgabe", "Ausgabe", self._step_k)
        self.rahmen.einsetzen("Ausgabe", "Ausgabe", self._stl_k)

    @staticmethod
    def _varianten_feld(parent, positionen, satz, n):
        """ASM-005: Preis je Satz wie angeboten, ohne Oberfläche, ohne Zukauf, ohne beides (nur Anzeige)."""
        if not n or not all(getattr(parent, a, None) is not None for a in ("kopf", "k", "tabellen", "einst")):
            return None
        from . import satz_varianten
        try:
            v = satz_varianten.fuer_satz(parent.kopf, positionen, getattr(parent, "ergebnis", None), parent.k,
                                         parent.tabellen, parent.einst, satz, n)
        except Exception:       # noqa: BLE001 – nur Anzeige
            return None
        if not v:
            return None
        f = QLabel(satz_varianten.html(v))
        f.setWordWrap(True)
        f.setToolTip("Gleiche Kalkulation wie das Angebot, auf einer Kopie ohne die Oberflächen-Zusatzarbeiten bzw. "
                     "ohne die Zukaufteile des Satzes gerechnet. Zum Anbieten von Varianten: Staffel oder Position "
                     "von Hand anlegen.")
        f.varianten = v
        return f

    @staticmethod
    def _kosten_feld(parent, positionen, satz, n, teil_kosten=None):
        """Kalkulation je Satz (Schweißbaugruppen-Kalkulation 12.11.2026, Paket 5): Material, Fertigung der Teile,
        Zukauf, Zuschläge, Verkaufspreis, DB und Marge aus der Angebotskalkulation; ohne Angebot kein Feld."""
        if not n or not all(getattr(parent, a, None) is not None for a in ("kopf", "k", "tabellen", "einst")):
            return None
        from . import bg_kosten, rechnen
        from .bg_kosten_feld import KostenFeld
        try:
            zeilen, _ = rechnen.kalkulation(parent.kopf, positionen, getattr(parent, "ergebnis", None), parent.k,
                                            parent.tabellen, parent.einst)
        except Exception:       # noqa: BLE001 – Fenster ohne Kostenfeld statt Abbruch
            return None
        if teil_kosten is not None:
            teil_kosten.update(bg_kosten.teil_kosten(positionen, zeilen))
        u = bg_kosten.satz_uebersicht(positionen, zeilen, satz, n)
        if not u:
            return None
        f = KostenFeld(nur_lesen=True, mit_preis=False, einheit="Satz")
        f.setzen(u)
        f.u_satz = u
        return f

    def _rahmen_kacheln(self):
        n_steck = len(self.bg.get("steckverbindungen") or ())
        return [("Teile", str(len(self.teile)), "Positionen im Satz"),
                ("Steckverbindungen", str(n_steck), "Steckverbindungen zwischen den Rohren des Satzes"),
                ("Knickrahmen neu", str(len(self.knicke)), "Mit OK wird jeder Knickrahmen eine Position"),
                ("Längsnähte per Klick", str(len(getattr(self, "laengsnaehte", None) or {})),
                 "Im 3D gewählte Lage der Längsnaht"),
                self._masse_kachel()]

    def _masse_kachel(self):
        """ASM-008: Gewicht je Satz mit Schwerpunkt im Tooltip (Näherung, Herkunft genannt)."""
        from . import bg_schwerpunkt
        wert, tipp = bg_schwerpunkt.text(getattr(self, "_masse", None))
        return ("Gewicht (Näherung)", wert, tipp)

    def _struktur_fuellen(self):
        if not hasattr(self, "struktur"):
            return
        mark = {self.teile[r]["_id"] for r in self.teile_tab.markierte() if r < len(self.teile)}
        zeilen = [(t["_id"], " ".join(x for x in (f"Pos. {_text(t['_q'].get('pos'))}", t["_q"].get("artikel") or "")
                                       if x), _text(t["_q"].get("laenge"), 1)) for t in self.teile]
        self.struktur.blockSignals(True)
        wurzel = self.struktur.topLevelItem(0)
        if wurzel is not None and wurzel.childCount() == len(zeilen) and all(
                wurzel.child(i).data(0, Qt.UserRole) == z[0] for i, z in enumerate(zeilen)):
            # gleiche Teile: Zeilen behalten, nur Texte und Markierung. Kein clear(), denn zeigen() läuft auch
            # mitten im Klick in diese Liste (itemSelectionChanged -> auswahl_setzen); gelöschte Zeilen im
            # laufenden Klick ließen das Programm abstürzen (Speicherzugriff, test_satz3d 24.12.2026).
            for i, (pid, text, laenge) in enumerate(zeilen):
                it = wurzel.child(i)
                it.setText(0, text)
                it.setText(1, laenge)
                it.setSelected(pid in mark)
            wurzel.setText(0, f"Satz {self.satz}")
        else:
            self.struktur.clear()
            wurzel = QTreeWidgetItem(self.struktur, [f"Satz {self.satz}", ""])
            wurzel.setFlags(Qt.ItemIsEnabled)
            for pid, text, laenge in zeilen:
                it = QTreeWidgetItem(wurzel, [text, laenge])
                it.setData(0, Qt.UserRole, pid)
                it.setTextAlignment(1, int(Qt.AlignRight | Qt.AlignVCenter))
                it.setSelected(pid in mark)
            self.struktur.expandAll()
        self.struktur.blockSignals(False)

    def _struktur_gewaehlt(self):
        ids = [it.data(0, Qt.UserRole) for it in self.struktur.selectedItems() if it.data(0, Qt.UserRole)]
        self.auswahl_setzen(ids)

    def _teile_fuellen(self):
        tab = self.teile_tab
        mark = set(tab.markierte())
        tab.blockSignals(True)
        tab.setRowCount(len(self.teile))
        for r, t in enumerate(self.teile):
            q = t["_q"]
            w = self.laengsnaht(t["_id"])
            nahttext = (f"{_text(w, 0)}°" + (" (neu, per Klick)" if t["_id"] in self.laengsnaehte else "")) \
                if w is not None else (q.get("naht_vorgabe") or "")
            knick = ", ".join(f"Knickrahmen {n} (neu)" for n, k in enumerate(self.knicke, 1)
                              if any(pid == t["_id"] for pid, _ in k["koerper"]))
            if not knick and sw.lesen(q.get("technik")).get("knickrahmen"):
                knick = "ist Knickrahmen"
            for c, text in enumerate((_text(q.get("pos")), q.get("artikel") or "", q.get("profil_id") or "",
                                      _text(q.get("laenge"), 1), nahttext, knick)):
                tab.setItem(r, c, QTableWidgetItem(str(text)))
        tab.clearSelection()
        for r in mark:
            if r < len(self.teile):
                tab.selectionModel().select(tab.model().index(r, 0),
                                            QItemSelectionModel.Select | QItemSelectionModel.Rows)
        tab.blockSignals(False)

    # -------------------------------------------------------------- 3D
    def aktualisieren(self):
        """Nach jeder Eingabe: Teileliste, Prüfung der Verbindungen und 3D neu."""
        if hasattr(self, "steck_tab"):
            self.steck_tab.auffrischen()
        self._teile_fuellen()
        self.fehler.setText(self.pruefen() or "")
        self.zeigen()
        if getattr(self, "verlauf", None) is not None:
            self.verlauf_merken()               # 3D-Schritt für Rückgängig (bg_verlauf)

    def zeigen(self):
        """Alle Körper des Satzes in Einbaulage, markierte Teile blau, Rohre aus den Eingaben (Schlitze und Nasen),
        Längsnähte rot. Ergebnis: Anzahl gezeigter Körper."""
        from .ansicht3d import baugruppe as zusammen
        from .baugruppe_ansicht import teil_kennung
        if not hasattr(self, "ansicht3d"):
            return 0
        hervor = {self.teile[r]["_id"] for r in self.teile_tab.markierte() if r < len(self.teile)}
        nur = bool(hervor) and self.ansicht3d.nur_gewaehlt
        rohre = self._rohr_modelle()
        netze, farbe, self._koerper = [], [], []
        reihe = {t["_id"]: n for n, t in enumerate(self.teile)}
        im_knick = {kp: reihe.get(k["leit"], 0) for k in self.knicke for kp in k["koerper"]}   # Rahmen in einer Farbe
        montage, aktuell = self.montage_berechnen(), set()
        for n, t in enumerate(self.teile):
            netz = self._netz(t["_id"])
            nummern = netz.get("koerper") or []
            for j, lage in enumerate(netz.get("lagen") or ([netz["lage"]] if netz.get("lage") else [])):
                if nur and t["_id"] not in hervor:
                    continue
                if montage:
                    lage, akt = self.montage_lage(nummern[j] if j < len(nummern) else None, lage)
                    if lage is None:
                        continue
                    if akt:
                        aktuell.add(len(netze))
                modell = rohre.get(t["_id"]) or netz
                netze.append(dict(modell, lage=lage))
                farbe.append(im_knick.get((t["_id"], j), n))
                self._koerper.append((t["_id"], lage, modell))
        if not nur:
            from . import bg_schwerpunkt
            try:
                self._masse = bg_schwerpunkt.rechnen(self._koerper, self.positionen, self._k)
            except Exception:       # noqa: BLE001 – nur Anzeige
                self._masse = None
        bereiche, kosten = [], None
        if getattr(self.ansicht3d, "kosten", False):        # CAD-005: Teile nach ihrem €-Anteil (Selbstkosten)
            from .kostenfarben import stufen
            tk = self._teil_kosten
            kosten = {nr: s for nr, (s, _) in stufen({nr: tk[k[0]] for nr, k in enumerate(self._koerper)
                                                       if k[0] in tk}).items()}
        netz, _ = zusammen(netze, {i for i, k in enumerate(self._koerper) if k[0] in hervor and not nur} | aktuell,
                           farbe, bereiche=bereiche, kosten=kosten)
        ohne = len(self.teile) - len({k[0] for k in self._koerper}) if not nur else 0
        info = f"{len(netze)} Körper in Einbaulage" + (
            f", blau = markiert ({self._markiert_text()})" if hervor else
            ", Klick auf ein Teil markiert es, Strg+Klick nimmt Teile dazu") + "." + (
            (" Kostenfarben nach Selbstkosten je Teil." if kosten else " Kostenfarben: keine Kalkulation.")
            if getattr(self.ansicht3d, "kosten", False) else "")
        if not nur and self._masse:
            from .bg_schwerpunkt import zeile
            info += zeile(self._masse)
        if netz:
            teil_kennung(netz, bereiche, [f"{TEIL}{i}" for i in range(len(netze))])
            nl = self.laengsnaht_linien(self._koerper)
            if nl:
                netz["l"]["NL"] = nl
                info += " Längsnähte rot."
            if self.knicke:
                info += f" {len(self.knicke)} neue{'r' if len(self.knicke) == 1 else ''} Knickrahmen je in einer Farbe."
            if rohre:
                info += " Rohre aus den Eingaben (mit Schlitzen und Nasen der Steckverbindungen)."
        if ohne:
            info += f" {ohne} Teil{'e' if ohne != 1 else ''} ohne 3D-Daten (nicht aus dem STEP-Import) fehlen."
        if netz:
            info += self.kb_einsetzen(netz, bereiche, self._koerper)        # S8: bearbeitetes Teil, Konflikte rot
        self.ansicht3d.setzen(netz, f"Satz {self.satz}", info)
        if getattr(self, "kopplung_3d", None) is not None:
            self.kopplung_3d.nach_zeigen()
        self._struktur_fuellen()
        if getattr(self, "rahmen", None) is not None:
            self.rahmen.spaeter()
        return len(netze)

    def geklickt(self, treffer):
        """Klick im 3D: Längsnaht setzen (Modus an) bzw. Teil markieren (Strg: dazu/weg)."""
        kennung = str((treffer or {}).get("id") or "")
        if not kennung.startswith(TEIL):
            return None
        nr = int(kennung[len(TEIL):])
        if nr >= len(self._koerper):
            return None
        pid, lage, modell = self._koerper[nr]
        if self.laengsnaht_knopf.isChecked():
            return self.laengsnaht_setzen(pid, treffer["punkt"], lage, modell)
        if self.kb_klick(pid, lage, treffer):      # S8: Konturen bearbeiten
            return pid
        strg = bool(QApplication.keyboardModifiers() & Qt.ControlModifier)
        ids = [self.teile[r]["_id"] for r in self.teile_tab.markierte() if r < len(self.teile)] if strg else []
        self.auswahl_setzen([x for x in ids if x != pid] if pid in ids else ids + [pid])
        return pid

    def zeigen_neu(self):
        self.zeigen()

    def teil_waehlen_3d(self, pid):
        self.auswahl_setzen([pid])

    def auswahl(self):
        """Markierte Teile (Positions-IDs) in Klickfolge."""
        ids = [self.teile[r]["_id"] for r in self.teile_tab.markierte() if r < len(self.teile)]
        folge = [x for x in getattr(self, "_folge", []) if x in ids]
        return folge + [x for x in ids if x not in folge]

    def auswahl_setzen(self, ids):
        self._folge = list(ids)
        self.teile_markieren(ids)
        self._steck_aus_teilen()
        self.zeigen()

    def teile_markieren(self, ids):
        """Zeilen der Teile ids (Positions-IDs) im Reiter Teile markieren, ohne Neuzeichnen."""
        teile_markieren(self.teile_tab, self.teile, ids)

    def _markiert_text(self):
        pos = [_text(self.teile[r]["_q"].get("pos")) for r in self.teile_tab.markierte() if r < len(self.teile)]
        return "Pos. " + ", ".join(pos)

    def _steck_aus_teilen(self):
        """Auf dem Reiter Steckverbindungen: die Verbindungen der markierten Teile markieren (ein Teil: alle seine,
        mehrere: die zwischen ihnen)."""
        if self.reiter.currentIndex() != 1:
            return
        ids = {self.teile[r]["_id"] for r in self.teile_tab.markierte() if r < len(self.teile)}
        tab, sel = self.steck_tab, self.steck_tab.selectionModel()
        self._sync = True
        tab.clearSelection()
        for r, z in enumerate(self.bg["steckverbindungen"]):
            paar = {z.get("_auf"), z.get("_st")}
            if (paar & ids if len(ids) == 1 else paar <= ids) and r < tab.rowCount():
                sel.select(tab.model().index(r, 0), QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self._sync = False
        zeilen = tab.markierte()
        if zeilen:
            tab.scrollTo(tab.model().index(zeilen[0], 0))

    def _steck_gewaehlt(self):
        """Zeile im Reiter Steckverbindungen gewählt: Aufnahme und Stecker im 3D blau (und im Reiter Teile markiert)."""
        if self._sync:
            return
        zeilen = self.bg["steckverbindungen"]
        self.teile_markieren({zeilen[r].get(k) for r in self.steck_tab.markierte() if r < len(zeilen)
                              for k in ("_auf", "_st")})
        self.zeigen()

    # -------------------------------------------------------------- Speichern
    def step_name(self):
        return f"Satz {self.satz}"

    def pruefen(self):
        for n, z in enumerate(self.bg["steckverbindungen"], 1):
            f = self._steck_fehler(z)
            if f:
                return f"Steckverbindung {n}: {f}"
        return self.knick_pruefen()

    def werte(self):
        verbindungen = [self._steck_daten(z) for z in self.bg["steckverbindungen"]]
        weg, dazu = steckverbindung.aenderungen(self.steck_alt, verbindungen)
        return dict(stecken=dict(weg=weg, dazu=dazu), naehte=self.laengsnaht_werte(), knicke=list(self.knicke),
                    familien=list(getattr(self, "familien", [])),
                    teilen=list(getattr(self, "steck_getrennt", [])), lagen=dict(getattr(self, "steck_lagen", {})),
                    daten=dict(steckverbindungen=verbindungen, stoesse=self.bg["stoesse"],
                               **({"explosionen": self.bg["explosionen"]} if self.bg.get("explosionen") else {})),
                    einkauf=self.einkauf.geaendert(), zusatz_neu=dict(getattr(self, "zusatz_neu", None) or {}),
                    technik=self.technik_geaendert(), **self.muster_haken.geaendert(), **self.saetze_geaendert())

    def saetze_geaendert(self):
        """{'saetze': n}, wenn die Anzahl Sätze geändert wurde, sonst {}."""
        n = self.saetze_feld.value()
        return {} if n == self.saetze_alt else dict(saetze=n)

    def _ok(self):
        if self.nur_lesen:
            return
        f = self.pruefen()
        if f:
            self.fehler.setText(f)
            return
        self.ergebnis = self.werte()
        self.accept()
