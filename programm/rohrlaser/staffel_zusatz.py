"""Zusatzarbeiten je Staffel – Oberfläche (Patrick 16.12.2026, Plan „Zusatzarbeiten je Staffel“, Pakete C und D).

- ZusatzPreiseSeite: Unterreiter „Zusatzarbeiten“ im Fenster einer Stufe (Gruppe Einstellungen, neben
  „Materialpreise“). Je Zusatzarbeit des Angebots eine Zeile mit Abrechnung, wirksamem Preis im Hauptangebot und
  seiner Quelle; eingeben lassen sich Preis der Stufe, interne Kosten (nur bei „Preis = Verkaufspreis“), Fixanteil je
  Auftrag und Mindestbetrag, darunter je Position eine Ausnahme beim Preis. Leer = wie Hauptangebot.
- ZusatzMatrixDialog: Hauptansicht Staffeln → „Zusatzarbeiten je Stufe …“: Preise aller Stufen in einer Tabelle
  (Zeilen = Zusatzarbeiten, Spalten = Stufen), Einfügen aus der Zwischenablage (z. B. Lieferantenangebot).

Gespeichert wird im JSON der Stufe (staffeln.ZUSATZ_PREISE, zusatz_mehr.preise_lesen); gerechnet wird im Rechenkern
(rechnen.zusatz_werte). Gewinde, Senken, Flowdrill, Bohren und Reiben (nur € je Stück): nur ein anderer Preis je
Stück, Fixanteil und Mindestbetrag sind gesperrt. Die Funktionen bis „Oberfläche“ brauchen kein Fenster (Tests).

Gewinde je Stufe (Paket H, 24.12.2026): Gewinde der Positionen stehen als eigene Zeilen „Gewinde M8“ (nur Preis je
Gewinde, Ausnahme je Position) in beiden Tabellen; gespeichert getrennt unter staffeln.GEWINDE_PREISE je Größe.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                               QLabel, QPushButton, QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import hilfe, protokoll, rechnen, staffeln, zusatz_mehr
from .angebot import aktiv as position_aktiv, ist_alternative
from .stammdaten import zahl_als_text, zahl_aus_text
from .stil import TEXT_GRAU as GRAU
from .zusatz_regeln import nur_stueck

ZP = staffeln.ZUSATZ_PREISE
GP = staffeln.GEWINDE_PREISE
# Spalten der Seite im Fenster der Stufe
SPALTEN = ("Zusatzarbeit / Position", "Abrechnung", "Preis im Angebot", "Quelle", "Preis der Stufe",
           "Kosten der Stufe\n(Preis = Verkauf)", "Fix je Auftrag [€]", "Mindestbetrag [€]")
NAME, ART, ANGEBOT, QUELLE, PREIS, KOSTEN, FIX, MINDEST = range(len(SPALTEN))
FELD_SPALTE = {"preis": PREIS, "kosten": KOSTEN, "fix": FIX, "mindest": MINDEST}
HINWEIS = ("Preise der Zusatzarbeiten nur in dieser Stufe, z. B. das Angebot des Verzinkers für diese Menge. Leer = "
           "wie Hauptangebot. Der Preis der Stufe geht jedem anderen Preis vor (von Hand, Regel, Preisstaffel) und gilt "
           "schon für diese Menge (keine Lernkurve). Fix je Auftrag: einmal je Zusatzarbeit, auf die Teile umgelegt "
           "(z. B. Chargenpauschale). Gewinde, Senken, Flowdrill, Bohren: nur € je Stück. Unter einer Zusatzarbeit: "
           "abweichender Preis je Position. Zeilen „Gewinde M8“: Preis je Gewinde dieser Größe in der Stufe.")


def _z(w, stellen=2):
    return zahl_als_text(w, stellen) if isinstance(w, (int, float)) and not isinstance(w, bool) else ""


def _e(w):
    """Eingabefeld: alle Stellen, ohne Tausenderpunkt (Speichern ohne Änderung bleibt bitgleich)."""
    return f"{w:.15g}".replace(".", ",") if isinstance(w, (int, float)) and not isinstance(w, bool) else ""


def quelle(e, eintrag):
    """Woher der Preis einer gerechneten Zusatzarbeit (rechnen.zusatz_werte) kommt, als Text für die Anzeige."""
    if e.get("quelle_preis"):
        return e["quelle_preis"]
    eintrag = eintrag or {}
    if isinstance(eintrag.get("preis_staffel"), str) and zusatz_mehr.ab_tabelle(eintrag["preis_staffel"]):
        return f"{zusatz_mehr.QUELLE_STAFFEL} ({eintrag['preis_staffel']})"
    if isinstance(eintrag.get("preis"), (int, float)) and not isinstance(eintrag.get("preis"), bool):
        return "von Hand"
    if e.get("regel"):
        return f"Regel {e['regel']}"
    if e.get("staffel"):
        return "Preisstaffel der Stammdaten"
    return "Preisstand beim Hinzufügen" if isinstance(eintrag.get("stand"), dict) else "Stammdaten"


def arbeiten(kopf, positionen, k, tabellen):
    """Zusatzarbeiten des Angebots je Name (Reihenfolge des ersten Auftretens): [dict(name, art, einheit,
    nur_stueck, vk, fremd, preis, quelle, pos=[dict(pos, preis, quelle)])]. preis/quelle = erste Position; Preise
    der Stufen im Kopf zählen hier nicht (Hauptangebot)."""
    kopf = dict(kopf or {})
    z = kopf.get("zusatz")
    if zusatz_mehr.preise_im_kopf(kopf) and isinstance(z, dict):
        kopf["zusatz"] = {n: w for n, w in z.items() if n != ZP}
    pos_liste = [p for p in positionen or () if position_aktiv(p) and not ist_alternative(p)]
    zus, eintr = {}, {}
    for i, p in enumerate(pos_liste):
        eintraege = {e["name"]: e for e in rechnen.zusatz_liste(p)}
        if not eintraege and not (tabellen or {}).get("arbeitsgang_regeln"):
            continue
        try:
            zus[i] = rechnen.zusatz_werte(p, k, tabellen, kopf)
        except Exception as fehler:      # noqa: BLE001 – eine Position mit Fehler soll die Liste nicht verhindern
            protokoll.warnung(f"Zusatzarbeiten je Staffel: Pos. {p.get('pos')} nicht gelesen: {fehler}")
            continue
        eintr[i] = eintraege
    aktiv = sorted(zus)
    # Preisstaffeln (Stammdaten CALC-008 und Preis nach Menge) wie in der Kalkulation des Angebots: angezeigt wird der
    # Preis, mit dem das Angebot wirklich rechnet (Menge über alle Positionen)
    zusatz_mehr.staffeln_anwenden(zus, pos_liste, aktiv)
    zusatz_mehr.eintrag_staffeln_anwenden(zus, pos_liste, aktiv)
    out = {}
    for i in aktiv:
        p = pos_liste[i]
        for e in zus[i]:
            q = quelle(e, eintr[i].get(e["name"]))
            a = out.setdefault(e["name"], dict(name=e["name"], art=e.get("art"), einheit=e.get("einheit"),
                                               nur_stueck=nur_stueck(e["name"]), vk=bool(e.get("vk")),
                                               fremd=bool(e.get("fremd")), preis=e.get("preis"), quelle=q, pos=[]))
            a["vk"] = a["vk"] or bool(e.get("vk"))
            a["pos"].append(dict(pos=zusatz_mehr.pos_text(p.get("pos")), preis=e.get("preis"), quelle=q))
    return list(out.values()) + gewinde_zeilen(pos_liste, tabellen)


def gewinde_zeilen(pos_liste, tabellen):
    """Gewinde der Positionen je Größe (Paket H) wie Zusatzarbeiten: [dict(name="Gewinde M8", gewinde="M8",
    art="€/Stück", nur_stueck=True, preis, quelle, pos=[…])]; Preis = der des Hauptangebots (Position, sonst
    Einstellungen › Gewinde)."""
    tab = (tabellen or {}).get("gewinde") or ()
    if not tab:
        return []
    stamm = {g.get("gewinde"): g.get("preis") for g in tab}
    out = {}
    for p in pos_liste:
        if not p.get("gewinde"):
            continue
        try:
            anz = rechnen.gewinde_anzahl(p["gewinde"], tab)
            hand = rechnen.gewinde_preise_position(p)
        except Exception as fehler:      # noqa: BLE001 – eine Position mit Fehler soll die Liste nicht verhindern
            protokoll.warnung(f"Gewinde je Staffel: Pos. {p.get('pos')} nicht gelesen: {fehler}")
            continue
        for g in stamm:
            if not anz.get(g):
                continue
            preis = hand.get(g, stamm[g])
            q = "von Hand an der Position" if g in hand else "Einstellungen › Gewinde"
            a = out.setdefault(g, dict(name=zusatz_mehr.GEWINDE_TITEL + str(g), gewinde=g, art="€/Stück",
                                       einheit="Stück", nur_stueck=True, vk=False, fremd=False,
                                       preis=preis, quelle=q, pos=[]))
            a["pos"].append(dict(pos=zusatz_mehr.pos_text(p.get("pos")), preis=preis, quelle=q))
    return list(out.values())


def gesperrt(a, feld):
    """True, wenn das Feld für diese Zusatzarbeit nicht gilt (nur € je Stück, Kosten nur bei Preis = Verkauf,
    s/Stück ist Laserzeit)."""
    if a.get("art") == "s/Stück":
        return True
    if feld in ("fix", "mindest") and a.get("nur_stueck"):
        return True
    return feld == "kosten" and not a.get("vk")


def zahl_lesen(text, was):
    """Eingabe einer Zelle: leer -> None, sonst Zahl >= 0 (ValueError mit Meldung)."""
    t = str(text or "").strip()
    if not t:
        return None
    try:
        w = zahl_aus_text(t)
    except ValueError:
        raise ValueError(f"{was}: „{t}“ ist keine Zahl.") from None
    if w < 0:
        raise ValueError(f"{was}: der Wert darf nicht negativ sein.")
    return w


def zusammenfuehren(alt, name, feld, wert, pos=None):
    """Preise der Stufe mit einem geänderten Wert (None = Wert löschen); leere Einträge entfallen."""
    neu = {n: dict(w, pos={p: dict(x) for p, x in (w.get("pos") or {}).items()}) for n, w in (alt or {}).items()}
    e = neu.setdefault(name, {"pos": {}})
    ziel = e["pos"].setdefault(pos, {}) if pos is not None else e
    if wert is None:
        ziel.pop(feld, None)
    else:
        ziel[feld] = wert
    return zusatz_mehr.preise_lesen(neu)


def matrix_zeilen(arbeiten_liste, stufen):
    """Inhalt der Matrix: [(Zusatzarbeit, [Preis der Stufe bzw. None je Stufe])]; s/Stück entfällt (Laserzeit)."""
    werte = [staffeln.zusatz_preise(st) for st in stufen]
    gew = [staffeln.gewinde_preise(st) for st in stufen]
    return [(a, [(g.get(a["gewinde"]) or {}).get("preis") for g in gew] if a.get("gewinde") is not None else
             [(w.get(a["name"]) or {}).get("preis") for w in werte]) for a in arbeiten_liste
            if a.get("art") != "s/Stück"]


def zusammenfuehren_gewinde(alt, groesse, wert, pos=None):
    """Gewindepreise der Stufe mit einem geänderten Preis (None = löschen); leere Einträge entfallen."""
    return zusatz_mehr.gewinde_preise_lesen(zusammenfuehren(alt, groesse, "preis", wert, pos))


def einfuegen_text(text, zeile, spalte, zeilen, spalten):
    """Zwischenablage (Tabulator/Semikolon je Spalte, Zeile je Zeile) ab (zeile, spalte): [(z, s, Text)] innerhalb
    der Tabelle."""
    out = []
    for i, z in enumerate(str(text or "").replace("\r\n", "\n").rstrip("\n").split("\n")):
        teile = z.split("\t") if "\t" in z else z.split(";")
        for j, t in enumerate(teile):
            if zeile + i < zeilen and spalte + j < spalten:
                out.append((zeile + i, spalte + j, t.strip()))
    return out


# ------------------------------------------------------------------ Oberfläche
VORN = 3            # Matrix: Zusatzarbeit, Abrechnung, Preis im Angebot


class ZusatzPreiseSeite(QWidget):
    """Unterreiter „Zusatzarbeiten“ im Fenster einer Stufe."""

    def __init__(self, arbeiten_liste, stufe):
        super().__init__()
        self.arbeiten = list(arbeiten_liste or ())
        lay = QVBoxLayout(self)
        lay.addWidget(hilfe.Hinweis(HINWEIS))
        zeile = QHBoxLayout()
        zeile.addWidget(QLabel("<b>Zusatzarbeiten in dieser Stufe</b> (leer = wie Hauptangebot)"), 1)
        self.leeren_knopf = QPushButton("Alle wie Hauptangebot")
        self.leeren_knopf.setToolTip("Alle Preise, Kosten, Fixanteile und Mindestbeträge dieser Stufe leeren "
                                     "(wirksam nach dem Speichern)")
        self.leeren_knopf.clicked.connect(self.leeren)
        zeile.addWidget(self.leeren_knopf)
        lay.addLayout(zeile)
        self.baum = QTreeWidget()
        self.baum.setColumnCount(len(SPALTEN))
        self.baum.setHeaderLabels(list(SPALTEN))
        self.baum.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.baum.itemDoubleClicked.connect(self._bearbeiten)
        self.baum.setUniformRowHeights(True)
        self.baum.header().setStretchLastSection(False)
        self.baum.header().setSectionResizeMode(NAME, QHeaderView.Stretch)
        for c in range(1, len(SPALTEN)):
            self.baum.setColumnWidth(c, 150 if c == QUELLE else 105)
        lay.addWidget(self.baum, 1)
        self.leer = QLabel("Das Angebot hat keine Zusatzarbeiten an den Positionen.")
        lay.addWidget(self.leer)
        self.leer.setVisible(not self.arbeiten)      # erst nach dem Einsetzen (sonst kurz ein eigenes Fenster)
        self.zeilen = {}            # (Name, Pos. oder None) -> Item
        for a in self.arbeiten:
            top = QTreeWidgetItem([a["name"], a.get("art") or "", _z(a.get("preis")), a.get("quelle") or ""]
                                    + [""] * 4)
            top._a, top._pos = a, None
            tipp = ("Nur € je Stück: Fixanteil und Mindestbetrag gelten hier nicht." if a.get("nur_stueck") else
                    "Fremdleistung: Zuschlag Fremdleistung und Gewinn wie im Angebot." if a.get("fremd") else "")
            if tipp:
                top.setToolTip(NAME, tipp)
            self.baum.addTopLevelItem(top)
            self.zeilen[(a["name"], None)] = top
            if len(a.get("pos") or ()) > 1 or any(x["preis"] != a.get("preis") for x in a.get("pos") or ()):
                for x in a.get("pos") or ():
                    kind = QTreeWidgetItem([f"Pos. {x['pos']}", "", _z(x.get("preis")), x.get("quelle") or ""]
                                             + [""] * 4)
                    kind._a, kind._pos = a, x["pos"]
                    top.addChild(kind)
                    self.zeilen[(a["name"], x["pos"])] = kind
            for it in [top] + [top.child(i) for i in range(top.childCount())]:
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsEditable)
                for c in (ANGEBOT, PREIS, KOSTEN, FIX, MINDEST):
                    it.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
                for c in (ART, ANGEBOT, QUELLE):
                    it.setForeground(c, QBrush(GRAU))
                for feld, c in FELD_SPALTE.items():
                    if self._gesperrt(it, feld):
                        it.setText(c, "–")
                        it.setForeground(c, QBrush(GRAU))
        self.setzen(stufe)

    def _gesperrt(self, it, feld):
        if it._pos is not None and feld in ("fix", "mindest"):      # je Position nur Preis und Kosten
            return True
        return gesperrt(it._a, feld)

    def _bearbeiten(self, it, spalte):
        feld = next((f for f, c in FELD_SPALTE.items() if c == spalte), None)
        if feld and not self._gesperrt(it, feld):
            self.baum.editItem(it, spalte)

    def setzen(self, stufe):
        """Werte der Stufe in die Tabelle schreiben."""
        werte, gew = staffeln.zusatz_preise(stufe), staffeln.gewinde_preise(stufe)
        for (name, pos), it in self.zeilen.items():
            quelle_, schl = (gew, it._a["gewinde"]) if it._a.get("gewinde") is not None else (werte, name)
            w = (quelle_.get(schl) or {}) if pos is None else ((quelle_.get(schl) or {}).get("pos") or {}).get(pos, {})
            for feld, c in FELD_SPALTE.items():
                if not self._gesperrt(it, feld):
                    it.setText(c, _e(w.get(feld)))
        for i in range(self.baum.topLevelItemCount()):     # Positionen nur aufgeklappt, wenn sie abweichen
            top = self.baum.topLevelItem(i)
            top.setExpanded(len({x["preis"] for x in top._a.get("pos") or ()}) > 1 or any(
                top.child(j).text(c) not in ("", "–") for j in range(top.childCount()) for c in FELD_SPALTE.values()))

    def leeren(self):
        for it in self.zeilen.values():
            for feld, c in FELD_SPALTE.items():
                if not self._gesperrt(it, feld):
                    it.setText(c, "")

    def werte(self):
        """{Name: {preis, kosten, fix, mindest, pos}} der Eingaben (leer = {}); ValueError mit Meldung."""
        return zusatz_mehr.preise_lesen(self._roh(False))

    def werte_gewinde(self):
        """{Größe: {preis, pos}} der Gewindezeilen (leer = {}); ValueError mit Meldung."""
        return zusatz_mehr.gewinde_preise_lesen(self._roh(True))

    def _roh(self, gewinde):
        roh = {}
        for (name, pos), it in self.zeilen.items():
            if (it._a.get("gewinde") is not None) != gewinde:
                continue
            schl = it._a["gewinde"] if gewinde else name
            for feld, c in FELD_SPALTE.items():
                if self._gesperrt(it, feld):
                    continue
                w = zahl_lesen(it.text(c), f"Zusatzarbeit {name}" + (f", Pos. {pos}" if pos else "")
                               + f", {SPALTEN[c].splitlines()[0]}")
                if w is None:
                    continue
                e = roh.setdefault(schl, {})
                (e.setdefault("pos", {}).setdefault(pos, {}) if pos is not None else e)[feld] = w
        return roh



class _Tabelle(QTableWidget):
    def keyPressEvent(self, ereignis):      # noqa: N802 – Qt
        if ereignis.matches(QKeySequence.Paste):
            self.einfuegen(QApplication.clipboard().text())
            return
        super().keyPressEvent(ereignis)

    def einfuegen(self, text):
        i = self.currentIndex()
        z, s = (i.row(), i.column()) if i.isValid() else (0, VORN)
        for r, c, t in einfuegen_text(text, z, max(s, VORN), self.rowCount(), self.columnCount()):
            it = self.item(r, c)
            if it is not None and it.flags() & Qt.ItemIsEditable:
                it.setText(t)

class ZusatzMatrixDialog(QDialog):
    """Preise der Zusatzarbeiten in allen Stufen auf einen Blick."""

    def __init__(self, seite):
        super().__init__(seite)
        self.s = seite
        a = seite.s
        self.setWindowTitle("Zusatzarbeiten je Stufe")
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint)
        self.stufen = sorted(seite._daten() or (), key=lambda st: (staffeln._zahl(st.get("nr")), st["id"]))
        kopf, positionen, _, k, tab, _ = seite._args()
        self.arbeiten = arbeiten(kopf, positionen, k, tab)
        self.inhalt = matrix_zeilen(self.arbeiten, self.stufen)
        lay = QVBoxLayout(self)
        lay.addWidget(hilfe.Hinweis(
            "Preis je Einheit der Zusatzarbeiten in jeder Stufe (leer = wie Hauptangebot). Einfügen mit Strg+V, "
            "z. B. die Preise eines Lieferantenangebots als Zahlenreihe ab der markierten Zelle. Fixanteil, "
            "Mindestbetrag und Ausnahmen je Position: im Fenster der Stufe, Reiter Einstellungen → "
            "Zusatzarbeiten. Zeilen „Gewinde M8“: Preis je Gewinde."))
        mengen = {}
        for z in a.stufen:
            mengen.setdefault(z.get("stufe_id"), []).append(f"{z.get('schluessel')}: {_z(z.get('menge'), 0)}")
        self.tabelle = _Tabelle(len(self.inhalt), VORN + len(self.stufen))
        titel = ["Zusatzarbeit", "Abrechnung", "Preis im Angebot"] + [
            f"Stufe {seite.nummer(st)}\n{st.get('bezeichnung') or ''}".rstrip() for st in self.stufen]
        self.tabelle.setHorizontalHeaderLabels(titel)
        for j, st in enumerate(self.stufen):
            self.tabelle.horizontalHeaderItem(VORN + j).setToolTip(
                "Mengen: " + (", ".join(mengen.get(st["id"]) or []) or "keine"))
        self.tabelle.verticalHeader().setVisible(False)
        self.tabelle.horizontalHeader().setMinimumHeight(40)
        for r, (arb, preise) in enumerate(self.inhalt):
            for c, t in enumerate((arb["name"], arb.get("art") or "", _z(arb.get("preis")))):
                it = QTableWidgetItem(t)
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                if c:
                    it.setForeground(QBrush(GRAU))
                if c == 2:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    it.setToolTip(arb.get("quelle") or "")
                self.tabelle.setItem(r, c, it)
            for j, w in enumerate(preise):
                it = QTableWidgetItem(_e(w))
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tabelle.setItem(r, VORN + j, it)
        self.tabelle.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for c in range(1, self.tabelle.columnCount()):
            self.tabelle.setColumnWidth(c, 110)
        lay.addWidget(self.tabelle, 1)
        if not self.inhalt:
            lay.addWidget(QLabel("Das Angebot hat keine Zusatzarbeiten an den Positionen."))
        if not self.stufen:
            lay.addWidget(QLabel("Es gibt noch keine Stufe."))
        self.fehler = QLabel()
        self.fehler.setWordWrap(True)
        self.fehler.setObjectName("mengen_fehler")
        lay.addWidget(self.fehler)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Speichern und rechnen")
        knoepfe.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        knoepfe.accepted.connect(self.speichern)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.resize(min(1200, 420 + 120 * len(self.stufen)), 520)

    def neue_werte(self):
        """{Stufen-ID: Preise der Stufe} nur für geänderte Stufen; ValueError mit Meldung."""
        out = {}
        for j, st in enumerate(self.stufen):
            alt = staffeln.zusatz_preise(st)
            neu = alt
            for r, (arb, preise) in enumerate(self.inhalt):
                if arb.get("gewinde") is not None:
                    continue
                w = zahl_lesen(self.tabelle.item(r, VORN + j).text(),
                               f"Stufe {self.s.nummer(st)}, {arb['name']}")
                if w != preise[j]:
                    neu = zusammenfuehren(neu, arb["name"], "preis", w)
            if neu != alt:
                out[st["id"]] = neu
        return out

    def neue_werte_gewinde(self):
        """{Stufen-ID: Gewindepreise der Stufe} nur für geänderte Stufen (Paket H); ValueError mit Meldung."""
        out = {}
        for j, st in enumerate(self.stufen):
            alt = staffeln.gewinde_preise(st)
            neu = alt
            for r, (arb, preise) in enumerate(self.inhalt):
                if arb.get("gewinde") is None:
                    continue
                w = zahl_lesen(self.tabelle.item(r, VORN + j).text(), f"Stufe {self.s.nummer(st)}, {arb['name']}")
                if w != preise[j]:
                    neu = zusammenfuehren_gewinde(neu, arb["gewinde"], w)
            if neu != alt:
                out[st["id"]] = neu
        return out

    def speichern(self):
        try:
            zp, gp = self.neue_werte(), self.neue_werte_gewinde()
        except ValueError as e:
            self.fehler.setText(str(e))
            return False
        neu = {sid: {} for sid in list(zp) + list(gp)}
        for sid, w in zp.items():
            neu[sid][ZP] = w or None
        for sid, w in gp.items():
            neu[sid][GP] = w or None
        a = self.s.s
        try:
            for sid, w in neu.items():
                a.db.staffel_stufe_kopf_setzen(sid, w)
        except Exception as e:      # noqa: BLE001 – Datenbankfehler: anzeigen, Fenster bleibt offen
            from .klartext import fehler_text
            self.fehler.setText(fehler_text(e))
            return False
        if neu:
            a.verlauf.merken()          # Schritt für Rückgängig
            a.neu_laden()
            if self.s.anzahl_veraltet():
                self.s.rechnen(alle=False)
            a.f.meldung(f"Zusatzarbeiten je Stufe gespeichert ({len(neu)} Stufe(n)).")
        self.accept()
        return True

