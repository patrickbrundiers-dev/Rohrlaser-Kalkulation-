"""Reiter „Lager“ (Materialbestand und Reststücke, lager.py) und Fenster „Material aus Lager“ eines beauftragten
Angebots. Nur mit der Einstellung 'lager_aktiv' sichtbar."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from . import design
from . import lager, leerhinweis, rechnen
from .stammdaten import zahl_als_text, zahl_aus_text

SPALTEN = (("Kennung", "kennung"), ("Art", "art"), ("Profil-ID", "profil"), ("Werkstoff-ID", "werkstoff"),
           ("Oberfläche", "oberflaeche"), ("Länge [mm]", "laenge"), ("Bestand", "anzahl"), ("reserviert", "reserviert"),
           ("verfügbar", "verfuegbar"), ("Zustand", "status"), ("verwertbar", "verwertbar"), ("Charge", "charge"), ("Lagerort", "lagerort"), ("Herkunft", "herkunft"),
           ("Werkszeugnis", "zeugnis_name"))
BUCHUNG_SPALTEN = (("Zeit", "zeit"), ("Buchung", "art"), ("Kennung", "kennung"), ("Angebot", "nummer"),
                   ("Anzahl", "anzahl"), ("Länge [mm]", "laenge"), ("Text", "text"), ("Kürzel", "kuerzel"))
MELDE_SPALTEN = (("Profil-ID", "profil"), ("Werkstoff-ID", "werkstoff"), ("Oberfläche", "oberflaeche"),
                 ("Meldebestand [Stangen]", "mindest"), ("verfügbar", "verfuegbar"), ("fehlt", "fehlt"))
PLAN_SPALTEN = (("Stange", "nr"), ("Profil-ID", "profil"), ("Werkstoff-ID", "werkstoff"), ("Länge Plan [mm]", "stange"),
                ("Bedarf [mm]", "bedarf"), ("Quelle", "quelle"), ("Kennung", "kennung"), ("Länge Posten [mm]", "laenge"),
                ("Charge", "charge"), ("Lagerort", "lagerort"), ("Neukauf gespart [€]", "ersparnis"))


def _text(w):
    if isinstance(w, float):
        return zahl_als_text(w, 2 if abs(w - round(w)) > 1e-9 and abs(w) < 1000 else 0)
    return "" if w is None else str(w)


def _fuellen(tabelle, spalten, zeilen):
    tabelle.setRowCount(len(zeilen))
    for r, z in enumerate(zeilen):
        for c, (_, name) in enumerate(spalten):
            it = QTableWidgetItem(_text(z.get(name)))
            if isinstance(z.get(name), (int, float)):
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            tabelle.setItem(r, c, it)


def _tabelle(spalten):
    t = QTableWidget(0, len(spalten))
    t.setHorizontalHeaderLabels([s for s, _ in spalten])
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    # leere Tabelle: Spalten nicht schmaler als 72 px, sonst klebten die Köpfe zusammen und die letzte Spalte nahm
    # fast die ganze Breite (Fertigung, Prüfrundgang 13.11.2026, Punkt 6)
    t.horizontalHeader().setMinimumSectionSize(72)
    return t


class ZugangDialog(QDialog):
    """Zugang erfassen: Art, Profil, Werkstoff, Oberfläche, Länge, Anzahl, Charge, Lagerort, Bemerkung."""

    def __init__(self, parent, db):
        super().__init__(parent)
        self.setWindowTitle("Lager: Zugang")
        self.db = db
        k = db.kontext()
        form = QFormLayout(self)
        self.art = QComboBox()
        self.art.addItems(["Stange"] + (["Rest"] if lager.reste_aktiv(db) else []))
        self.profil = QComboBox()
        self.profil.setEditable(True)
        self.profil.addItems(sorted(k.profile))
        self.werkstoff = QComboBox()
        self.werkstoff.setEditable(True)
        self.werkstoff.addItems(sorted(k.werkstoffe))
        self.oberflaeche = QLineEdit()
        self.laenge = QLineEdit("6000")
        self.anzahl = QSpinBox()
        self.anzahl.setRange(1, 10000)
        self.charge, self.lagerort, self.bemerkung = QLineEdit(), QLineEdit(), QLineEdit()
        for titel, w in (("Art", self.art), ("Profil-ID", self.profil), ("Werkstoff-ID", self.werkstoff),
                         ("Oberfläche (leer = roh)", self.oberflaeche), ("Länge [mm]", self.laenge),
                         ("Anzahl", self.anzahl), ("Charge", self.charge), ("Lagerort", self.lagerort),
                         ("Bemerkung", self.bemerkung)):
            form.addRow(titel, w)
        self.fehler = QLabel()
        self.fehler.setObjectName("fehlertext")
        form.addRow(self.fehler)
        kn = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        kn.accepted.connect(self.speichern)
        kn.rejected.connect(self.reject)
        form.addRow(kn)
        self.ids = []

    def speichern(self):
        try:
            laenge = zahl_aus_text(self.laenge.text())
            self.ids = lager.zugang(self.db, self.art.currentText(), self.profil.currentText(),
                                    self.werkstoff.currentText(), laenge, self.anzahl.value(), self.oberflaeche.text(),
                                    self.charge.text(), self.lagerort.text(), "Zugang", self.bemerkung.text())
        except (ValueError, PermissionError) as e:
            self.fehler.setText(str(e))
            return
        self.accept()


class LagerSeite(QWidget):
    titel = "Lager"

    def __init__(self, fenster):
        super().__init__()
        self.f, self.db = fenster, fenster.db
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen …")   # kurz, passt bei 1024 px (UI 3.0, U4); Felder im Tooltip
        self.suche.setToolTip("Suchen nach Kennung, Profil, Werkstoff, Charge oder Lagerort")
        self.suche.setClearButtonEnabled(True)
        self.suche.textChanged.connect(self.neu_laden)
        oben = QHBoxLayout()
        oben.addWidget(self.suche, 1)
        for text, ziel, tip in (("Zugang …", self.zugang, "Stangen oder Reststücke ins Lager buchen"),
                                ("Bestand korrigieren …", self.korrigieren, "Bestand des markierten Postens setzen "
                                 "(Inventur)"),
                                ("Ausbuchen …", self.ausbuchen, "Markierten Posten ganz ausbuchen (Schrott, verkauft)"),
                                ("Werkszeugnis …", self.zeugnis, "Werkszeugnis (PDF) an den markierten Posten hängen; "
                                 "beim Lieferschein mit „Werkszeugnis 3.1 verlangt“ wird es mitgesammelt"),
                                ("Zustand …", self.zustand, "Markierten Posten freigeben, sperren (z. B. krumm, "
                                 "zurückgehalten) oder als Ausschuss kennzeichnen; gesperrte und Ausschuss-Posten "
                                 "plant weder der Lagerplan noch die Verschachtelung ein"),
                                ("Meldebestand …", self.meldebestand, "Mindestzahl ganzer Stangen für Profil, Werkstoff "
                                 "und Oberfläche des markierten Postens; darunter Hinweis auf der Startseite und "
                                 "Vorschlag in der Materialanfrage (0 = keiner)")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, ziel=ziel: ziel())
            oben.addWidget(b)
        self.tabelle = _tabelle(SPALTEN)
        leerhinweis.setzen(self.tabelle, "Noch kein Material im Lager. „Zugang …“ bucht Stangen oder Reststücke ein.")
        self.buchungen = _tabelle(BUCHUNG_SPALTEN)
        leerhinweis.setzen(self.buchungen, "Noch keine Buchungen.")
        self.reiter = QTabWidget()
        self.reiter.addTab(self.tabelle, "Bestand")
        self.reiter.addTab(self.buchungen, "Buchungen")
        self.melde = _tabelle(MELDE_SPALTEN)
        leerhinweis.setzen(self.melde, "Kein Meldebestand. Posten markieren und „Meldebestand …“ wählen.")
        self.reiter.addTab(self.melde, "Meldebestand")
        self.info = QLabel()
        self.info.setWordWrap(True)
        lay = QVBoxLayout(self)
        lay.addLayout(oben)
        lay.addWidget(self.reiter, 1)
        lay.addWidget(self.info)
        self.zeilen = []
        self.neu_laden()

    def neu_laden(self, *_):
        such = self.suche.text().strip().lower()
        zeilen = lager.bestand(self.db)
        if such:
            zeilen = [z for z in zeilen if such in " ".join(str(z.get(n) or "") for n in
                                                        ("kennung", "profil", "werkstoff", "charge", "lagerort",
                                                         "herkunft")).lower()]
        # verwertbar (Verschachtelung 23.11.2026): ein Reststück gilt erst als wiederverwendbar, wenn nach Endbeschnitt
        # und Greiferrest der Maschine noch rest_min_nutz bleibt und es mindestens rest_min_laenge lang ist
        grenze = self.verwertbar_ab()
        for z in zeilen:
            z["verwertbar"] = ("" if z["art"] != "Rest" else "nein" if z["status"] != "frei" else
                               "ja" if grenze is None or z["laenge"] + 1e-6 >= grenze else "nein (zu kurz)")
        self.zeilen = zeilen
        _fuellen(self.tabelle, SPALTEN, zeilen)
        _fuellen(self.buchungen, BUCHUNG_SPALTEN, lager.buchungen(self.db)[:2000])
        self.melde_zeilen = lager.meldebestaende(self.db)
        _fuellen(self.melde, MELDE_SPALTEN, self.melde_zeilen)
        reste = sum(1 for z in zeilen if z["art"] == "Rest")
        self.info.setText(f"{len(zeilen)} Posten, davon {reste} Reststücke; reserviert "
                          f"{sum(z['reserviert'] for z in zeilen)} Stück. "
                          + ("Reststücke werden verwaltet." if lager.reste_aktiv(self.db) else
                             "Reststücke sind aus (Einstellungen → Lager und Fertigung)."))

    def _gewaehlt(self):
        r = self.tabelle.currentRow()
        return self.zeilen[r] if 0 <= r < len(self.zeilen) else None

    def zugang(self, dialog=None):
        d = ZugangDialog(self, self.db)
        if not (dialog(d) if dialog else d.exec() == QDialog.Accepted) or not d.ids:
            return None
        self.neu_laden()
        self.f.meldung(f"Lager: {len(d.ids)} Posten gebucht.")
        return d.ids

    def korrigieren(self, anzahl=None, grund=None):
        z = self._gewaehlt()
        if z is None:
            return self.f.meldung("Lager: bitte einen Posten markieren.", fehler=True)
        if anzahl is None:
            anzahl, ok = QInputDialog.getInt(self, "Bestand korrigieren", f"{z['kennung']}: neuer Bestand",
                                             z["anzahl"], 0, 1 if z["art"] == "Rest" else 100000)
            if not ok:
                return None
        if grund is None:
            grund, ok = QInputDialog.getText(self, "Bestand korrigieren", "Grund (z. B. Inventur):")
            if not ok:
                return None
        try:
            lager.korrigieren(self.db, z["id"], anzahl, grund)
        except (ValueError, PermissionError) as e:
            return self.f.meldung(str(e), fehler=True)
        self.neu_laden()
        self.f.meldung(f"Lager: {z['kennung']} auf {anzahl} gesetzt.")
        return True

    def zeugnis(self, pfad=None):
        """Werkszeugnis (PDF) an den markierten Posten hängen (Vorschlag F5a). Ergebnis: Pfad oder None."""
        from PySide6.QtWidgets import QFileDialog
        z = self._gewaehlt()
        if z is None:
            return self.f.meldung("Lager: bitte einen Posten markieren.", fehler=True)
        if pfad is None:
            pfad, _ = QFileDialog.getOpenFileName(self, f"Werkszeugnis für {z['kennung']}", "", "PDF (*.pdf)")
            if not pfad:
                return None
        try:
            lager.zeugnis_setzen(self.db, z["id"], str(pfad))
        except (ValueError, PermissionError) as e:
            return self.f.meldung(str(e), fehler=True)
        self.neu_laden()
        self.f.meldung(f"Lager: Werkszeugnis an {z['kennung']} gehängt.")
        return pfad

    def meldebestand(self, anzahl=None):
        """Meldebestand für Profil/Werkstoff/Oberfläche des markierten Postens setzen (Plan PROfirst H2)."""
        z = self._gewaehlt()
        if z is None:
            return self.f.meldung("Bitte einen Posten markieren.", fehler=True)
        alt = next((r["mindest"] for r in lager.meldebestaende(self.db) if r["profil"] == z["profil"]
                    and r["werkstoff"] == z["werkstoff"] and lager._ob(r["oberflaeche"]) ==
                    lager._ob(z.get("oberflaeche"))), 0)
        if anzahl is None:
            from PySide6.QtWidgets import QInputDialog
            anzahl, ok = QInputDialog.getInt(self, "Meldebestand", f"Mindestzahl ganzer Stangen für {z['profil']} "
                                             f"{z['werkstoff']} (0 = kein Meldebestand):", alt or 0, 0, 100000)
            if not ok:
                return None
        try:
            lager.meldebestand_setzen(self.db, z["profil"], z["werkstoff"], anzahl, z.get("oberflaeche"))
        except lager.LagerFehler as e:
            return self.f.meldung(str(e), fehler=True)
        self.neu_laden()
        self.f.meldung(f"Meldebestand {z['profil']} {z['werkstoff']}: {anzahl} Stangen." if anzahl else
                       f"Meldebestand {z['profil']} {z['werkstoff']} gelöscht.")
        return anzahl

    def verwertbar_ab(self):
        """Kleinste verwertbare Restlänge [mm] auf der Vorgabemaschine (nesting.verwertbar): max(rest_min_laenge,
        Endbeschnitt + Greiferrest + Schnitt + rest_min_nutz); None ohne Maschine."""
        from . import optimierung as opt
        try:
            m = self.db.kontext().maschinen.get(self.db.einstellung("standard_maschine") or "") or next(
                iter(self.db.kontext().maschinen.values()), None)
        except Exception:       # noqa: BLE001 – Anzeige ohne Maschine
            m = None
        if not m:
            return None
        n = rechnen._n
        g = opt.Gruppe("", "", 0, n(m.get("endbeschnitt")), n(m.get("greiferrest")), n(m.get("schnittverlust")), 0)
        e = self.db.einstellungen()
        nutz = n(rechnen.einstellung_wert(e, "rest_min_nutz"))
        return max(n(rechnen.einstellung_wert(e, "rest_min_laenge")), g.endbeschnitt + g.greiferrest + g.kerf + nutz)

    def zustand(self, status=None, grund=""):
        """Zustand des markierten Postens setzen (frei, gesperrt, Ausschuss)."""
        z = self._gewaehlt()
        if z is None:
            return self.f.meldung("Lager: bitte einen Posten markieren.", fehler=True)
        if status is None:
            status, ok = QInputDialog.getItem(self, "Zustand", f"{z['kennung']}: Zustand", list(lager.STATUS),
                                              list(lager.STATUS).index(z.get("status") or "frei"), False)
            if not ok:
                return None
            grund, ok = QInputDialog.getText(self, "Zustand", "Grund (optional):")
            if not ok:
                return None
        try:
            lager.status_setzen(self.db, z["id"], status, grund)
        except (ValueError, PermissionError) as e:
            return self.f.meldung(str(e), fehler=True)
        self.neu_laden()
        self.f.meldung(f"Lager: {z['kennung']} ist jetzt {status}.")
        return status

    def ausbuchen(self, grund=None):
        z = self._gewaehlt()
        return self.korrigieren(0, grund) if z is not None else self.korrigieren()


class LagerplanDialog(QDialog):
    """Material eines beauftragten Angebots aus dem Lager: Plan zeigen, reservieren, freigeben, Verbrauch buchen und
    stornieren. s = Angebotsseite (db, id, kopf, positionen, ergebnis, k, tabellen)."""

    def __init__(self, s):
        super().__init__(s)
        self.s, self.db = s, s.db
        self.setWindowTitle(f"Material aus Lager – {s.kopf.get('nummer') or ''}")
        self.resize(1100, 520)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.tabelle = _tabelle(PLAN_SPALTEN)
        self.summe = QLabel()
        self.summe.setWordWrap(True)
        kn = QHBoxLayout()
        self.knoepfe = {}
        for text, ziel in (("Neu planen", self.neu_planen), ("Reservieren", self.reservieren),
                           ("Reservierung freigeben", self.freigeben), ("Verbrauch buchen", self.verbrauchen),
                           ("Verbrauch stornieren …", self.stornieren)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, ziel=ziel: ziel())
            kn.addWidget(b)
            self.knoepfe[text] = b
        kn.addStretch(1)
        zu = QPushButton("Schließen")
        zu.clicked.connect(self.accept)
        kn.addWidget(zu)
        lay = QVBoxLayout(self)
        lay.addWidget(self.status)
        lay.addWidget(self.tabelle, 1)
        lay.addWidget(self.summe)
        lay.addLayout(kn)
        self.meldung = ""
        self.plan = None
        self.neu_planen(laden=True)

    def _werte(self):
        s = self.s
        return rechnen.stangen_werte(s.ergebnis, s.kopf, s.positionen, s.k, s.tabellen)

    def neu_planen(self, laden=False):
        a = lager.auftrag(self.db, self.s.id)
        if laden and a and a["status"] in ("reserviert", "verbraucht") and not lager.veraltet(self.db, self.s.id,
                                                                                              self.s.ergebnis):
            self.plan = a["plan"]
        else:
            self.plan = lager.planen(self.db, self.s.id, self.s.ergebnis, self._werte())
        self._zeigen()

    def _zeigen(self):
        a = lager.auftrag(self.db, self.s.id)
        st = a["status"] if a else "nicht geplant"
        veraltet = lager.veraltet(self.db, self.s.id, self.s.ergebnis)
        self.status.setText(f"<b>Lagerauftrag: {st}</b>"
                            + (f" – <b style='color:{design.ROT}'>das Angebot ist seit der Reservierung anders optimiert: "
                               "bitte neu planen und reservieren.</b>" if veraltet else "")
                            + "<br>Die Teile liegen genau wie im Schnittplan; ein Posten wird nur genommen, wenn er "
                            "mindestens so lang ist wie der Bedarf der Stange (Endbeschnitt + Teile + Schnitte + "
                            "Greiferrest). Die Kalkulation des Angebots ändert sich dadurch nicht.")
        p = self.plan
        _fuellen(self.tabelle, PLAN_SPALTEN, p["stangen"])
        self.summe.setText(f"Aus dem Lager: {p['aus_lager']} Stangen (Lagerwert {zahl_als_text(p['lagerwert'], 2)} €), "
                           f"Neukauf: {p['neukauf']} Stangen. Neukauf gespart: {zahl_als_text(p['ersparnis'], 2)} €."
                           + (f" Neue Reststücke: {len(p.get('neue_reste') or ())}." if p.get("neue_reste") else ""))
        self.knoepfe["Reservieren"].setEnabled(st != "verbraucht" and p["aus_lager"] > 0)
        self.knoepfe["Reservierung freigeben"].setEnabled(st == "reserviert")
        self.knoepfe["Verbrauch buchen"].setEnabled(st == "reserviert" and not veraltet)
        self.knoepfe["Verbrauch stornieren …"].setEnabled(st == "verbraucht")

    def _tun(self, f, text):
        try:
            erg = f()
        except (ValueError, PermissionError) as e:
            self.meldung = str(e)
            self.s.f.meldung(str(e), fehler=True)
            self._zeigen()
            return None
        self.meldung = text if not isinstance(erg, list) else text + (f" Neue Reststücke: {', '.join(erg)}." if erg else "")
        self.s.f.meldung(self.meldung)
        self.neu_planen(laden=True)
        if hasattr(self.s.f, "lager"):
            self.s.f.lager.neu_laden()
        return True

    def reservieren(self):
        return self._tun(lambda: lager.reservieren(self.db, self.s.id, self.s.kopf.get("nummer"), self.plan),
                         "Lager: Material reserviert.")

    def freigeben(self):
        return self._tun(lambda: lager.freigeben(self.db, self.s.id, "von Hand"), "Lager: Reservierung freigegeben.")

    def verbrauchen(self):
        return self._tun(lambda: lager.verbrauchen(self.db, self.s.id), "Lager: Verbrauch gebucht.")

    def stornieren(self, grund=None):
        if grund is None:
            grund, ok = QInputDialog.getText(self, "Verbrauch stornieren", "Grund:")
            if not ok:
                return None
        return self._tun(lambda: lager.verbrauch_stornieren(self.db, self.s.id, grund), "Lager: Verbrauch storniert.")
