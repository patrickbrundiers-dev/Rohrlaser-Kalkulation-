"""Gemeinsames Fenster „Zusatzarbeiten“ (Plan „Zusatzarbeiten, Bohrungen prüfen und Vorschläge zusammenführen“,
Paket Z3, Patrick 16.12.2026, Freigabe „Alle Empfehlungen“).

Ein Fenster mit drei Reitern statt dreier Fenster: „Offen“ (jede offene Entscheidung mit ✓/✗), „Bohrungen und
Gewinde“ (die Tabelle aus „Bohrungen prüfen“) und „Zusatzarbeiten“ (Suchliste und gewählte Zusatzarbeiten mit Gewinde-
Tabelle). Das Fenster arbeitet auf einem Entwurf der Position: jeder Reiter schreibt beim Verlassen mit den
bestehenden Funktionen in den Entwurf (bohrbild.anwenden, zusatz_erkennung.uebernehmen, arbeitsgaenge.ablehnen,
ZusatzDialog.werte), der nächste Reiter wird aus dem Entwurf neu aufgebaut. Darum sieht der Reiter Zusatzarbeiten
die Folgen der Bohrungsprüfung sofort, und erst OK speichert, und zwar nur die geänderten Felder. Befund B3 (OK
schreibt alten Stand zurück) kann so nicht auftreten. Gerechnet wird nichts anders als mit den alten Fenstern.

Geltungsbereich in diesem Schritt: eine Position (Doppelklick, „Zusatzarbeiten …“, „Bohrungen prüfen …“ bei einer
Position). Mehrere Positionen, ein Satz und das ganze Angebot öffnen weiter die bisherigen Fenster.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QScrollArea, QTabWidget,
                               QVBoxLayout, QWidget)

from . import arbeitsgaenge, bausteine, bohrbild, rechnen, zusatz_erkennung, zusatz_offen

OFFEN, BOHRUNGEN, ZUSATZ = range(3)
REITER = ("Offen", "Bohrungen und Gewinde", "Zusatzarbeiten")


def _eingebettet(d):
    """Dialog als Teil des Fensters: ohne eigenen Rahmen und ohne eigene OK/Abbrechen-Knöpfe."""
    d.setWindowFlags(Qt.Widget)
    for bb in d.findChildren(QDialogButtonBox):
        bb.hide()
    return d


class ZusatzFenster(QDialog):
    """seite: Angebotsseite (positionen, k, kopf, tabellen, db); r: Zeile der Position; reiter: OFFEN, BOHRUNGEN oder
    ZUSATZ (None: Offen, wenn etwas offen ist, sonst Zusatzarbeiten). Nach OK: geaendert() = {Feld: Wert}."""

    def __init__(self, seite, r, reiter=None, weitere=None, neu=None):
        super().__init__(seite)
        self.seite = seite
        self.original = dict(seite.positionen[r])
        self.p = dict(self.original)            # Entwurf
        self.beruehrt = set()                   # Felder, die ein Reiter in den Entwurf geschrieben hat
        self.weitere, self.neu = weitere or {}, neu
        self.fehlt = set()
        self.ergebnis = None
        titel = " ".join(str(x) for x in (self.p.get("pos"), self.p.get("artikel")) if x)
        self.setWindowTitle(f"Zusatzarbeiten – Pos. {titel}")
        self.resize(1240, 720)
        lay = QVBoxLayout(self)
        kopf = QHBoxLayout()
        self.titel = QLabel(f"<b>Pos. {titel}</b>" + (f" · {self.p['bezeichnung']}" if self.p.get("bezeichnung")
                                                       else ""))
        kopf.addWidget(self.titel, 1)
        self.bereich = QLabel("Geltungsbereich: diese Position")
        self.bereich.setObjectName("nebentext")
        kopf.addWidget(self.bereich)
        lay.addLayout(kopf)
        self.reiter = QTabWidget()
        self.seiten = []
        for name in REITER:
            w = QWidget()
            QVBoxLayout(w).setContentsMargins(0, 0, 0, 0)
            self.reiter.addTab(w, name)
            self.seiten.append(w)
        lay.addWidget(self.reiter, 1)
        self.fehler = QLabel()
        self.fehler.setObjectName("fehlertext")
        lay.addWidget(self.fehler)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.accepted.connect(self._ok)
        knoepfe.rejected.connect(self.reject)
        lay.addWidget(knoepfe)
        self.bohr = self.zusatz = None
        self._jetzt = None
        if reiter is None:
            reiter = OFFEN if self.offene() else ZUSATZ
        self._aufbauen(reiter)
        self._jetzt = reiter
        self.reiter.setCurrentIndex(reiter)
        self.reiter.currentChanged.connect(self._gewechselt)
        self._reiter_texte()

    # -------------------------------------------------------------- Daten der Angebotsseite
    def _gewinde(self):
        return [(g["gewinde"], g.get("kernloch")) for g in self.seite.tabellen.get("gewinde") or () if g.get("gewinde")]

    def _katalog(self):
        return self.seite.tabellen.get("zusatzarbeiten") or []

    def _bohrbild(self):
        from .angebot_fenster import bohrbild_moeglich
        if not bohrbild_moeglich(self.p):
            return []
        return bohrbild.aus_position(self.p, self._gewinde(), rechnen.wand_position(self.p, self.seite.k))

    def vorschlaege(self):
        """Offene Vorschläge des Entwurfs (Erkennung, Regeln, Folge)."""
        return zusatz_erkennung.offen(self.p, self.seite.kopf, self.seite.k, self.seite.tabellen)

    def offene(self):
        """[(Art, Text, Schlüssel)] offener Entscheidungen; Art 'vorschlag' (Schlüssel Name) oder 'bohr' (Index).
        Einnietmuttern nur aus Senkungen und eine offene Senkung sind eine Entscheidung (Z1, F6a)."""
        liste = self._bohrbild()
        senkung = any(z.get("status", bohrbild.OFFEN) == bohrbild.OFFEN and bohrbild.ausfuehrung(z) == bohrbild.SENKEN for z in liste)
        out = []
        for v in self.vorschlaege():
            if senkung and zusatz_offen.ist_niet_statt_senkung(self.p, v):
                continue
            out.append(("vorschlag", v["name"] + (f" {v['text']}" if v.get("text") else "") + f" ({v['herkunft']})",
                        v["name"]))
        for i, z in enumerate(liste):
            if z.get("status", bohrbild.OFFEN) != bohrbild.OFFEN:
                continue
            aus = bohrbild.KURZ.get(bohrbild.ausfuehrung(z), bohrbild.ausfuehrung(z) or "")
            text = f"{z.get('anzahl') or ''}× {aus}" + (f" {z['gewinde']}" if z.get("gewinde") else "") + \
                   f" Ø {bohrbild.dez(z.get('d'))} (aus STEP)"
            if bohrbild.ausfuehrung(z) == bohrbild.SENKEN and any(zusatz_offen.ist_niet_statt_senkung(self.p, v)
                                                                  for v in self.vorschlaege()):
                text += " – oder stattdessen Einnietmuttern"
            if bohrbild.doppelt(z):         # Gewindeerkennung F1a: einzeln entscheiden, nicht in „Alle übernehmen“
                text += " · doppeldeutig" + (f": {z['doppelsinn']}" if z.get("doppelsinn") else "")
            out.append(("bohr", text, i))
        return out

    # -------------------------------------------------------------- Reiter
    def _reiter_texte(self):
        n = len(self.offene())
        self.reiter.setTabText(OFFEN, f"Offen ({n})" if n else "Offen")

    def _leeren(self, w):
        lay = w.layout()
        while lay.count():
            it = lay.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()

    def _aufbauen(self, i):
        w = self.seiten[i]
        self._leeren(w)
        if i == OFFEN:
            w.layout().addWidget(self._offen_liste())
        elif i == BOHRUNGEN:
            self.bohr = None
            if not self._bohrbild():
                w.layout().addWidget(QLabel("Diese Position hat keine Gewinde-Vorschläge, Senkungen, "
                                            "Fließlochbohrungen oder kleinen Bohrungen aus STEP."))
                w.layout().addStretch(1)
                return
            from .bohrbild_dialog import BohrbildDialog
            s = self.seite
            self.bohr = _eingebettet(BohrbildDialog(
                None, self.p, self._gewinde(), rechnen.wand_position(self.p, s.k), s.db.einstellung("bohren_laser"),
                self._katalog(), rechnen.stundensaetze(s.tabellen),
                {g["gewinde"]: g.get("preis") for g in s.tabellen.get("gewinde") or () if g.get("gewinde")},
                grenzen=bohrbild.grenzen_aus(s.db.einstellung)))
            w.layout().addWidget(self.bohr)
        else:
            from .zusatz_dialog import ZusatzDialog
            s = self.seite
            self.zusatz = _eingebettet(ZusatzDialog(
                None, self.p, 1, s.k, s.tabellen, s.db.zusatz_haeufigkeit(), self.weitere, kopf=s.kopf,
                kunde_haeufig=(s.db.zusatz_haeufigkeit((s.kopf or {}).get("kundennr"))
                               if (s.kopf or {}).get("kundennr") else None),
                positionen=s.positionen, neu=self.neu))
            w.layout().addWidget(self.zusatz)

    def _offen_liste(self):
        rahmen = QScrollArea()
        rahmen.setWidgetResizable(True)
        innen = QWidget()
        lay = QVBoxLayout(innen)
        offen = self.offene()
        if offen:
            n = sum(1 for a, _t, k in offen if not self._doppelt(a, k))
            alle = QPushButton(f"Alle {n} übernehmen")
            alle.setEnabled(bool(n))
            alle.setToolTip("Vorschläge eintragen und Bohrungen bestätigen (wie ✓ in jeder Zeile)")
            alle.clicked.connect(self.alle_uebernehmen)
            lay.addWidget(alle, 0, Qt.AlignLeft)
        else:
            lay.addWidget(QLabel("Nichts offen: alle Vorschläge und Bohrungen sind entschieden."))
        for art, text, schluessel in offen:
            zeile = bausteine.hinweisband(text, "warnung")          # gelb wie Vorschläge in der Positionsliste
            zl = zeile.layout()
            for ja, zeichen, tipp in ((True, "✓", "übernehmen bzw. bestätigen"), (False, "✗", "ablehnen")):
                b = QPushButton(zeichen)
                b.setToolTip(tipp)
                b.setFixedWidth(36)
                b.clicked.connect(lambda _=False, a=art, s=schluessel, j=ja: self.entscheiden(a, s, j))
                zl.addWidget(b)
            lay.addWidget(zeile)
        lay.addStretch(1)
        rahmen.setWidget(innen)
        return rahmen

    def _gewechselt(self, neu):
        alt = self._jetzt
        if alt == neu:
            return
        if not self._sichern(alt):
            self.reiter.blockSignals(True)
            self.reiter.setCurrentIndex(alt)
            self.reiter.blockSignals(False)
            return
        self._jetzt = neu
        self._aufbauen(neu)
        self._reiter_texte()

    def _sichern(self, i):
        """Stand des Reiters i in den Entwurf. False bei falscher Eingabe (Meldung unten)."""
        self.fehler.setText("")
        if i == BOHRUNGEN and self.bohr is not None:
            felder = bohrbild.anwenden(self.p, self.bohr.werte(), self.bohr.hand.text(), self._katalog(),
                                       rechnen.stundensaetze(self.seite.tabellen))
            self.fehlt |= set(felder.pop("_fehlt", None) or ())
            self._setzen(felder)
        elif i == ZUSATZ and self.zusatz is not None:
            try:
                g, z = self.zusatz.werte()
            except ValueError as e:
                self.fehler.setText(str(e))
                return False
            felder = dict(gewinde=g, zusatz=z)
            if getattr(self.zusatz, "gewinde_tabelle", None) is not None:
                felder["gewinde_liste"] = self.zusatz.gewinde_tabelle.json()
            self._setzen(felder)
        return True

    # -------------------------------------------------------------- Entscheidungen (Reiter Offen)
    def entscheiden(self, art, schluessel, ja, neu_aufbauen=True):
        """✓/✗ einer offenen Entscheidung auf dem Entwurf."""
        tabellen = self.seite.tabellen
        if art == "vorschlag":
            v = next((x for x in self.vorschlaege() if x["name"] == schluessel), None)
            if v is not None:
                if ja:
                    self._setzen(dict(zusatz=zusatz_erkennung.uebernehmen(self.p, [v], tabellen)))
                else:
                    self._setzen(dict(arbeitsgaenge=arbeitsgaenge.ablehnen(self.p, v["name"])))
        else:
            liste = self._bohrbild()
            if isinstance(schluessel, int) and schluessel < len(liste):
                z = liste[schluessel]
                if ja and bohrbild.ausfuehrung(z) == bohrbild.SENKEN:     # Senken statt Einnietmuttern (F6a)
                    for v in self.vorschlaege():
                        if zusatz_offen.ist_niet_statt_senkung(self.p, v):
                            self._setzen(dict(arbeitsgaenge=arbeitsgaenge.ablehnen(self.p, v["name"])))
                liste[schluessel] = dict(z, status=bohrbild.BESTAETIGT if ja else bohrbild.ABGELEHNT)
                felder = bohrbild.anwenden(self.p, liste, None, self._katalog(), rechnen.stundensaetze(tabellen))
                self.fehlt |= set(felder.pop("_fehlt", None) or ())
                self._setzen(felder)
        if neu_aufbauen:
            self._aufbauen(OFFEN)
            self._reiter_texte()

    def _doppelt(self, art, schluessel):
        liste = self._bohrbild() if art == "bohr" else []
        return isinstance(schluessel, int) and schluessel < len(liste) and bohrbild.doppelt(liste[schluessel])

    def alle_uebernehmen(self):
        """Alle offenen übernehmen, außer doppeldeutigen Bohrungen (bohrbild.doppelt, Gewindeerkennung F1a)."""
        for art, _text, schluessel in [e for e in self.offene() if not self._doppelt(e[0], e[2])]:
            self.entscheiden(art, schluessel, True, neu_aufbauen=False)
        self._aufbauen(OFFEN)
        self._reiter_texte()

    # -------------------------------------------------------------- Speichern
    def _setzen(self, felder):
        self.p.update(felder)
        self.beruehrt |= set(felder)

    def geaendert(self):
        """{Feld: Wert} des Entwurfs, die sich gegenüber dem Öffnen geändert haben (nur von diesem Fenster
        geschriebene Felder; was „Schweißnaht …“ inzwischen gespeichert hat, bleibt unberührt)."""
        return {f: self.p.get(f) for f in sorted(self.beruehrt)
                if (self.p.get(f) or None) != (self.original.get(f) or None)}

    def _ok(self):
        if not self._sichern(self.reiter.currentIndex()):
            return
        self.ergebnis = self.geaendert()
        self.accept()
