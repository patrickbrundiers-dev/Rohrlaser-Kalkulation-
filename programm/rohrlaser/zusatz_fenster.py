"""Gemeinsames Fenster „Zusatzarbeiten“ (Plan „Zusatzarbeiten, Bohrungen prüfen und Vorschläge zusammenführen“,
Paket Z3, Patrick 16.12.2026, Freigabe „Alle Empfehlungen“).

Ein Fenster mit drei Reitern statt dreier Fenster: „Offen“ (jede offene Entscheidung mit ✓/✗), „Bohrungen und
Gewinde“ (die Tabelle aus „Bohrungen prüfen“) und „Zusatzarbeiten“ (Suchliste und gewählte Zusatzarbeiten mit Gewinde-
Tabelle). Das Fenster arbeitet auf einem Entwurf der Position: jeder Reiter schreibt beim Verlassen mit den
bestehenden Funktionen in den Entwurf (bohrbild.anwenden, zusatz_erkennung.uebernehmen, arbeitsgaenge.ablehnen,
ZusatzDialog.werte), der nächste Reiter wird aus dem Entwurf neu aufgebaut. Darum sieht der Reiter Zusatzarbeiten
die Folgen der Bohrungsprüfung sofort, und erst OK speichert, und zwar nur die geänderten Felder. Befund B3 (OK
schreibt alten Stand zurück) kann so nicht auftreten. Gerechnet wird nichts anders als mit den alten Fenstern.

Geltungsbereich (Z3 zweite Stufe): diese Position, die markierten Positionen, ein Satz oder das ganze Angebot; der
Bereich ergibt sich aus dem Einsprung und lässt sich oben im Fenster wechseln. Jede Position hat ihren eigenen Entwurf;
bei mehreren Positionen zeigt der Reiter Offen die Vorschläge nach Zusatzarbeit gruppiert mit „für alle“, der Reiter
Bohrungen die Sammeltabelle und der Reiter Zusatzarbeiten nur das Gemeinsame (zusatz_dialog.gemeinsam/zusammenfuehren
wie bisher bei Mehrfachauswahl).

Im Editor (Z4, Regel 24.10.: in allen Editoren gleich): Knopf „Zusatzarbeiten …“ in Rohr-, Blech-, Baugruppen-Editor
und Satz in 3D öffnet das Fenster mit editor=True. Es wirkt dann auf den Zwischenstand des Editors und wird erst mit
dessen OK geschrieben (editor_felder führt den Entwurf mit dem Stand nach dem Editor zusammen). Bohrungen und Gewinde
aus STEP stellt man im Editor ein (Ausführung je Kontur in den Eigenschaften, eine Quelle): der Reiter zeigt dann nur
den Hinweis, und offene Bohrungen stehen nicht im Reiter Offen.
"""
import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QTabWidget, QVBoxLayout, QWidget)

from . import arbeitsgaenge, bausteine, bohrbild, rechnen, zusatz_dialog, zusatz_erkennung, zusatz_offen

OFFEN, BOHRUNGEN, ZUSATZ = range(3)
REITER = ("Offen", "Bohrungen und Gewinde", "Zusatzarbeiten")


def _eingebettet(d):
    """Dialog als Teil des Fensters: ohne eigenen Rahmen und ohne eigene OK/Abbrechen-Knöpfe."""
    d.setWindowFlags(Qt.Widget)
    for bb in d.findChildren(QDialogButtonBox):
        bb.hide()
    return d


class _Arbeitsgaenge:
    """Quelle für die eingebettete Tabelle „Alle Arbeitsgänge“ (arbeitsgaenge_dialog, Z6): dieselben Aufrufe wie die
    Angebotsseite (arbeitsgaenge_zeilen, arbeitsgang_annehmen, arbeitsgang_ablehnen), aber auf den Entwürfen des
    Fensters; gespeichert wird mit OK."""

    def __init__(self, fenster):
        self.fenster = fenster
        self.db = fenster.seite.db

    def _regeln(self):
        try:
            return self.db.zeilen("arbeitsgang_regeln")
        except Exception:           # noqa: BLE001 – ohne Datenbank keine Regeln
            return []

    def arbeitsgaenge_zeilen(self):
        f, s = self.fenster, self.fenster.seite
        return arbeitsgaenge.uebersicht(s.kopf, [f.entwuerfe[pid] for pid in f.ids], s.k, s.tabellen, self._regeln())

    def arbeitsgang_annehmen(self, position_id, name):
        f, s = self.fenster, self.fenster.seite
        p = f.entwuerfe.get(position_id)
        neu = arbeitsgaenge.annehmen(p, name, self._regeln(), s.tabellen, s.kopf, s.k) if p else None
        if neu is None:
            f.fehler.setText(f"„{name}“ ist schon in der Position oder nicht in den Zusatzarbeiten.")
            return False
        felder = dict(zusatz=neu)
        if name in arbeitsgaenge.lesen(p)["abgelehnt"]:
            felder["arbeitsgaenge"] = arbeitsgaenge.ablehnen(p, name, zurueck=True)
        f._setzen(felder, position_id)
        f._reiter_texte()
        return True

    def arbeitsgang_ablehnen(self, position_id, name, zurueck=False):
        f = self.fenster
        p = f.entwuerfe.get(position_id)
        if p is None:
            return False
        f._setzen(dict(arbeitsgaenge=arbeitsgaenge.ablehnen(p, name, zurueck)), position_id)
        f._reiter_texte()
        return True


EDITOR_FELDER = ("gewinde", "zusatz", "arbeitsgaenge", "gewinde_liste")


def editor_felder(frisch, original, entwurf):
    """{Feld: Wert} zum Schreiben nach dem OK eines Editors (Z4): frisch = Position nach dem Speichern des Editors,
    original = Stand beim ersten Öffnen des Fensters, entwurf = Entwurf des Fensters. Gewinde und Zusatzarbeiten wie
    beim Fenster im Angebot (zusatz_dialog.nachgezogen: hat der Editor die Position inzwischen geändert, zählt nur,
    was im Fenster geändert wurde); abgelehnte Vorschläge werden auf den frischen Stand übertragen; die Gewindeliste
    gilt aus dem Fenster, wenn sie dort geändert wurde. Nur geänderte Felder."""
    out = {}
    alt = zusatz_dialog.stand_merken(original)
    neu = zusatz_dialog.stand_merken(entwurf)
    if neu != alt:
        g, z = zusatz_dialog.nachgezogen(frisch, alt, neu)
        if (g or None) != (frisch.get("gewinde") or None):
            out["gewinde"] = g
        if (z or None) != (frisch.get("zusatz") or None):
            out["zusatz"] = z
    a_alt, a_neu = set(arbeitsgaenge.lesen(original)["abgelehnt"]), set(arbeitsgaenge.lesen(entwurf)["abgelehnt"])
    if a_alt != a_neu:
        q = dict(frisch)
        for name in sorted(a_neu - a_alt):
            q["arbeitsgaenge"] = arbeitsgaenge.ablehnen(q, name)
        for name in sorted(a_alt - a_neu):
            q["arbeitsgaenge"] = arbeitsgaenge.ablehnen(q, name, zurueck=True)
        if (q.get("arbeitsgaenge") or None) != (frisch.get("arbeitsgaenge") or None):
            out["arbeitsgaenge"] = q.get("arbeitsgaenge")
    if (entwurf.get("gewinde_liste") or None) != (original.get("gewinde_liste") or None) and \
            (entwurf.get("gewinde_liste") or None) != (frisch.get("gewinde_liste") or None):
        out["gewinde_liste"] = entwurf.get("gewinde_liste")
    return out


def _pos_text(p):
    return "Pos. " + " ".join(str(x) for x in (p.get("pos"), p.get("artikel")) if x)


class ZusatzFenster(QDialog):
    """seite: Angebotsseite (positionen, k, kopf, tabellen, db); zeilen: Zeile oder Zeilen der Positionen; reiter: OFFEN,
    BOHRUNGEN oder ZUSATZ (None: Offen, wenn etwas offen ist, sonst Zusatzarbeiten); satz: Name, wenn zeilen ein ganzer
    Satz sind; bereiche: [(Text, Zeilen, Satz)] zur Wahl oben (der erste mit diesen Zeilen ist eingestellt).
    Nach OK: ergebnis = {Positions-ID: {Feld: Wert}} der geänderten Positionen.
    editor=True: Fenster aus einem Editor (Z4, siehe oben); vorlage = {Positions-ID: (Original, Entwurf, berührte
    Felder)} vom letzten Öffnen im selben Editor, damit der Zwischenstand beim erneuten Öffnen erhalten bleibt."""

    def __init__(self, seite, zeilen, reiter=None, weitere=None, neu=None, satz=None, bereiche=None, editor=False,
                 vorlage=None, alle_arbeitsgaenge=False):
        super().__init__(seite)
        self.seite = seite
        zeilen = [zeilen] if isinstance(zeilen, int) else list(zeilen)
        self.entwuerfe, self.originale, self.beruehrt_je = {}, {}, {}     # je Positions-ID
        self.weitere, self.neu = weitere or {}, neu
        self.fehlt = set()
        self.ergebnis = None
        self.editor, self.vorlage = editor, dict(vorlage or {})
        self.alle_arbeitsgaenge, self.arbeit = alle_arbeitsgaenge, None      # Haken im Reiter Offen (Z6)
        self.bereiche = list(bereiche or [(None, zeilen, satz)])
        self.resize(1240, 720)
        lay = QVBoxLayout(self)
        kopf = QHBoxLayout()
        self.titel = QLabel()
        kopf.addWidget(self.titel, 1)
        kopf.addWidget(QLabel("Geltungsbereich"))
        self.bereich = QComboBox()
        for text, z, _s in self.bereiche:
            self.bereich.addItem(text or self._bereich_text(z, _s))
        self.bereich.setEnabled(len(self.bereiche) > 1)
        self.bereich.setToolTip("Für welche Positionen das Fenster gilt. Was schon geändert ist, bleibt beim Wechsel "
                                "erhalten; gespeichert wird alles mit OK.")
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
        self._vorher = None                     # Gemeinsames beim Aufbau des Reiters Zusatzarbeiten (mehrere)
        self._jetzt = None
        self._bereich_setzen(zeilen, satz)
        if reiter is None:
            reiter = OFFEN if self.offene() else ZUSATZ
        self._aufbauen(reiter)
        self._jetzt = reiter
        self.reiter.setCurrentIndex(reiter)
        self.reiter.currentChanged.connect(self._gewechselt)
        self.bereich.currentIndexChanged.connect(self._bereich_gewechselt)
        self._reiter_texte()

    # -------------------------------------------------------------- Geltungsbereich und Entwürfe
    def _bereich_text(self, zeilen, satz):
        if satz:
            return f"Satz {satz} ({len(zeilen)} Positionen)"
        if len(zeilen) == 1:
            return "Diese Position"
        if len(zeilen) == len(self.seite.positionen):
            return f"Ganzes Angebot ({len(zeilen)} Positionen)"
        return f"Markierte ({len(zeilen)} Positionen)"

    def _bereich_setzen(self, zeilen, satz):
        self.zeilen = [r for r in zeilen if r < len(self.seite.positionen)]
        self.satz = satz
        self.ids = []
        for r in self.zeilen:
            q = self.seite.positionen[r]
            if q["id"] not in self.entwuerfe and q["id"] in self.vorlage:     # Zwischenstand im Editor (Z4)
                o, e, b = self.vorlage[q["id"]]
                self.originale[q["id"]], self.entwuerfe[q["id"]], self.beruehrt_je[q["id"]] = dict(o), dict(e), set(b)
            elif q["id"] not in self.entwuerfe:
                self.originale[q["id"]] = dict(q)
                self.entwuerfe[q["id"]] = dict(q)
                self.beruehrt_je[q["id"]] = set()
            self.ids.append(q["id"])
        if len(self.ids) == 1:
            titel = _pos_text(self.p)
            self.setWindowTitle(f"Zusatzarbeiten – {titel}")
            self.titel.setText(f"<b>{titel}</b>" + (f" · {self.p['bezeichnung']}" if self.p.get("bezeichnung")
                                                     else ""))
        else:
            titel = next((t for t, z, sn in self.bereiche if t and list(z) == self.zeilen and sn == satz), None) \
                or self._bereich_text(self.zeilen, satz)
            self.setWindowTitle(f"Zusatzarbeiten – {titel}")
            self.titel.setText(f"<b>{titel}</b>")

    def _bereich_gewechselt(self, i):
        if not self._sichern(self._jetzt):
            self.bereich.blockSignals(True)
            self.bereich.setCurrentIndex(next((j for j, (_t, z, _s) in enumerate(self.bereiche)
                                               if list(z) == self.zeilen), 0))
            self.bereich.blockSignals(False)
            return
        _t, zeilen, satz = self.bereiche[i]
        self._bereich_setzen(list(zeilen), satz)
        self._aufbauen(self._jetzt)
        self._reiter_texte()

    @property
    def mehrere(self):
        return len(self.ids) > 1

    @property
    def p(self):
        """Entwurf der (ersten) Position im Bereich."""
        return self.entwuerfe[self.ids[0]]

    @property
    def original(self):
        return self.originale[self.ids[0]]

    @property
    def beruehrt(self):
        return self.beruehrt_je[self.ids[0]]

    # -------------------------------------------------------------- Daten der Angebotsseite
    def _gewinde(self):
        return [(g["gewinde"], g.get("kernloch")) for g in self.seite.tabellen.get("gewinde") or () if g.get("gewinde")]

    def _katalog(self):
        return self.seite.tabellen.get("zusatzarbeiten") or []

    def _bohrbild(self, p=None):
        from .angebot_fenster import bohrbild_moeglich
        p = self.p if p is None else p
        if not bohrbild_moeglich(p):
            return []
        return bohrbild.aus_position(p, self._gewinde(), rechnen.wand_position(p, self.seite.k))

    def vorschlaege(self, p=None):
        """Offene Vorschläge des Entwurfs (Erkennung, Regeln, Folge)."""
        return zusatz_erkennung.offen(self.p if p is None else p, self.seite.kopf, self.seite.k, self.seite.tabellen)

    def _offene_von(self, p):
        """[(Art, Text, Schlüssel, Vorschlagsname oder None)] einer Position; Art 'vorschlag' (Schlüssel Name) oder
        'bohr' (Index). Einnietmuttern nur aus Senkungen und eine offene Senkung sind eine Entscheidung (Z1, F6a)."""
        liste = self._bohrbild(p)
        vs = self.vorschlaege(p)
        senkung = any(z.get("status", bohrbild.OFFEN) == bohrbild.OFFEN and bohrbild.ausfuehrung(z) == bohrbild.SENKEN
                      for z in liste)
        out = []
        for v in vs:
            if senkung and zusatz_offen.ist_niet_statt_senkung(p, v):
                continue
            out.append(("vorschlag", v["name"] + (f" {v['text']}" if v.get("text") else "") + f" ({v['herkunft']})",
                        v["name"], v["name"]))
        for i, z in enumerate(liste):
            if z.get("status", bohrbild.OFFEN) != bohrbild.OFFEN:
                continue
            aus = bohrbild.KURZ.get(bohrbild.ausfuehrung(z), bohrbild.ausfuehrung(z) or "")
            text = f"{z.get('anzahl') or ''}× {aus}" + (f" {z['gewinde']}" if z.get("gewinde") else "") + \
                   f" Ø {bohrbild.dez(z.get('d'))} (aus STEP)"
            if bohrbild.ausfuehrung(z) == bohrbild.SENKEN and any(zusatz_offen.ist_niet_statt_senkung(p, v)
                                                                  for v in vs):
                text += " – oder stattdessen Einnietmuttern"
            if bohrbild.doppelt(z):         # Gewindeerkennung F1a: einzeln entscheiden, nicht in „Alle übernehmen“
                text += " · doppeldeutig" + (f": {z['doppelsinn']}" if z.get("doppelsinn") else "")
            out.append(("bohr", text, i, None))
        if self.editor:             # Bohrungen stellt man im Editor ein (eine Quelle, Z4)
            out = [o for o in out if o[0] != "bohr"]
        return out

    def offene(self):
        """[(Art, Text, Schlüssel)] offener Entscheidungen im Bereich. Eine Position: Schlüssel = Name bzw. Index;
        mehrere: (Positions-ID, Name bzw. Index) und der Text beginnt mit der Position."""
        if not self.mehrere:
            return [(a, t, s) for a, t, s, _n in self._offene_von(self.p)]
        out = []
        for pid in self.ids:
            p = self.entwuerfe[pid]
            out += [(a, f"{_pos_text(p)}: {t}", (pid, s)) for a, t, s, _n in self._offene_von(p)]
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
        s = self.seite
        if i == OFFEN:
            from PySide6.QtWidgets import QCheckBox
            haken = QCheckBox("Alle Arbeitsgänge zeigen")
            haken.setToolTip("Alle Arbeitsgänge der Positionen mit Menge, Zeit und € je Teil, auch die gerechneten und "
                             "die abgelehnten; automatische abwählen oder fest übernehmen, Ablehnung zurücknehmen")
            haken.setChecked(self.alle_arbeitsgaenge)
            haken.toggled.connect(self._alle_arbeitsgaenge)
            w.layout().addWidget(haken)
            self.arbeit = None
            if self.alle_arbeitsgaenge:
                from .arbeitsgaenge_dialog import ArbeitsgaengeDialog
                self.arbeit = _eingebettet(ArbeitsgaengeDialog(None, _Arbeitsgaenge(self), eingebettet=True))
                w.layout().addWidget(self.arbeit, 1)
            else:
                w.layout().addWidget(self._offen_liste())
        elif i == BOHRUNGEN:
            self.bohr = None
            if self.editor:
                hinweis = QLabel("Bohrungen und Gewinde aus STEP stellst du hier im Editor ein: Ausführung je Kontur in "
                                 "den Eigenschaften. Gewinde und Zusatzarbeiten von Hand im Reiter Zusatzarbeiten.")
                hinweis.setWordWrap(True)
                w.layout().addWidget(hinweis)
                w.layout().addStretch(1)
                return
            mit = [pid for pid in self.ids if self._bohrbild(self.entwuerfe[pid])]
            if not mit:
                w.layout().addWidget(QLabel(("Keine der Positionen hat" if self.mehrere else "Diese Position hat")
                                            + " Gewinde-Vorschläge, Senkungen, Fließlochbohrungen oder kleine "
                                              "Bohrungen aus STEP."))
                w.layout().addStretch(1)
                return
            from .bohrbild_dialog import BohrbildDialog, BohrbildSammelDialog
            if self.mehrere:
                self.bohr = _eingebettet(BohrbildSammelDialog(
                    None, [(pid, self.entwuerfe[pid], rechnen.wand_position(self.entwuerfe[pid], s.k)) for pid in mit],
                    self._gewinde(), s.db.einstellung("bohren_laser"), bohrbild.grenzen_aus(s.db.einstellung),
                    kompakt=True))
            else:
                self.bohr = _eingebettet(BohrbildDialog(
                    None, self.p, self._gewinde(), rechnen.wand_position(self.p, s.k),
                    s.db.einstellung("bohren_laser"), self._katalog(), rechnen.stundensaetze(s.tabellen),
                    {g["gewinde"]: g.get("preis") for g in s.tabellen.get("gewinde") or () if g.get("gewinde")},
                    grenzen=bohrbild.grenzen_aus(s.db.einstellung), kompakt=True))
            w.layout().addWidget(self.bohr)
        else:
            from .zusatz_dialog import ZusatzDialog
            p, n, verschieden = self.p, 1, False
            self._vorher = None
            if self.mehrere:            # nur das Gemeinsame zeigen und ändern (wie bisher bei Mehrfachauswahl)
                self._vorher = zusatz_dialog.gemeinsam([self.entwuerfe[pid] for pid in self.ids])
                p = dict(self.p, gewinde=self._vorher[0] or "",
                         zusatz=json.dumps(self._vorher[1], ensure_ascii=False))
                n, verschieden = len(self.ids), self._vorher[0] is None
            satz = None
            if self.satz and hasattr(s, "_satz_info"):
                satz = s._satz_info(self.satz, self.zeilen)
            self.zusatz = _eingebettet(ZusatzDialog(
                None, p, n, s.k, s.tabellen, s.db.zusatz_haeufigkeit(), {} if self.mehrere else self.weitere,
                gewinde_verschieden=verschieden, kopf=s.kopf,
                kunde_haeufig=(s.db.zusatz_haeufigkeit((s.kopf or {}).get("kundennr"))
                               if (s.kopf or {}).get("kundennr") else None),
                positionen=s.positionen, neu=self.neu, satz=satz))
            w.layout().addWidget(self.zusatz)

    def _alle_arbeitsgaenge(self, an):
        self.alle_arbeitsgaenge = bool(an)
        self._aufbauen(OFFEN)

    def _knoepfe(self, zl, art, schluessel, nur_zeichen=True, wort=""):
        for ja, zeichen, tipp in ((True, "✓", "übernehmen bzw. bestätigen"), (False, "✗", "ablehnen")):
            b = QPushButton(zeichen + (f" {wort}" if wort else ""))
            b.setToolTip(tipp + (f" {wort}" if wort else ""))
            if nur_zeichen:
                b.setFixedWidth(36)
            b.clicked.connect(lambda _=False, a=art, s=schluessel, j=ja: self.entscheiden(a, s, j))
            zl.addWidget(b)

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
            alle.setToolTip("Vorschläge eintragen" + ("" if self.editor else " und Bohrungen bestätigen")
                            + " (wie ✓ in jeder Zeile)")
            alle.clicked.connect(self.alle_uebernehmen)
            lay.addWidget(alle, 0, Qt.AlignLeft)
        else:
            lay.addWidget(QLabel("Nichts offen: alle Vorschläge sind entschieden." if self.editor else
                                 "Nichts offen: alle Vorschläge und Bohrungen sind entschieden."))
        if self.mehrere:
            # nach Zusatzarbeit gruppiert mit „für alle“ (Plan Z3), Bohrungen je Position
            gruppen = {}
            for pid in self.ids:
                p = self.entwuerfe[pid]
                for a, t, s, name in self._offene_von(p):
                    gruppen.setdefault(name or "Bohrungen und Gewinde aus STEP", []).append(
                        (a, f"{_pos_text(p)}: {t}", (pid, s)))
            for name, eintraege in gruppen.items():
                kopf = QHBoxLayout()
                kopf.addWidget(QLabel(f"<b>{name}</b> · {len(eintraege)} offen"), 1)
                eindeutig = [e for e in eintraege if not self._doppelt(e[0], e[2])]
                if len(eindeutig) > 1:
                    for ja, zeichen in ((True, "✓"), (False, "✗")):
                        b = QPushButton(f"{zeichen} für alle {len(eindeutig)}")
                        b.clicked.connect(lambda _=False, e=eintraege, j=ja: self.fuer_alle(e, j))
                        kopf.addWidget(b)
                lay.addLayout(kopf)
                for art, text, schluessel in eintraege:
                    zeile = bausteine.hinweisband(text, "warnung")
                    self._knoepfe(zeile.layout(), art, schluessel)
                    lay.addWidget(zeile)
        else:
            for art, text, schluessel in offen:
                zeile = bausteine.hinweisband(text, "warnung")          # gelb wie Vorschläge in der Positionsliste
                self._knoepfe(zeile.layout(), art, schluessel)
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
        """Stand des Reiters i in die Entwürfe. False bei falscher Eingabe (Meldung unten)."""
        self.fehler.setText("")
        if i == BOHRUNGEN and self.bohr is not None:
            if self.mehrere:
                for pid, liste in self.bohr.werte().items():
                    self._anwenden(pid, liste, None)
            else:
                self._anwenden(self.ids[0], self.bohr.werte(), self.bohr.hand.text())
        elif i == ZUSATZ and self.zusatz is not None:
            try:
                werte = self.zusatz.werte()
            except ValueError as e:
                self.fehler.setText(str(e))
                return False
            if self.mehrere:
                for pid in self.ids:
                    g, z = zusatz_dialog.zusammenfuehren(self.entwuerfe[pid], self._vorher, werte)
                    self._setzen(dict(gewinde=g, zusatz=z), pid)
            else:
                felder = dict(gewinde=werte[0], zusatz=werte[1])
                if getattr(self.zusatz, "gewinde_tabelle", None) is not None:
                    felder["gewinde_liste"] = self.zusatz.gewinde_tabelle.json()
                self._setzen(felder)
        return True

    def _anwenden(self, pid, liste, hand):
        felder = bohrbild.anwenden(self.entwuerfe[pid], liste, hand, self._katalog(),
                                   rechnen.stundensaetze(self.seite.tabellen))
        self.fehlt |= set(felder.pop("_fehlt", None) or ())
        self._setzen(felder, pid)

    # -------------------------------------------------------------- Entscheidungen (Reiter Offen)
    def entscheiden(self, art, schluessel, ja, neu_aufbauen=True):
        """✓/✗ einer offenen Entscheidung auf dem Entwurf; schluessel wie in offene()."""
        pid = self.ids[0]
        if isinstance(schluessel, tuple):
            pid, schluessel = schluessel
        p = self.entwuerfe[pid]
        tabellen = self.seite.tabellen
        if art == "vorschlag":
            v = next((x for x in self.vorschlaege(p) if x["name"] == schluessel), None)
            if v is not None:
                if ja:
                    self._setzen(dict(zusatz=zusatz_erkennung.uebernehmen(p, [v], tabellen)), pid)
                else:
                    self._setzen(dict(arbeitsgaenge=arbeitsgaenge.ablehnen(p, v["name"])), pid)
        else:
            liste = self._bohrbild(p)
            if isinstance(schluessel, int) and schluessel < len(liste):
                z = liste[schluessel]
                if ja and bohrbild.ausfuehrung(z) == bohrbild.SENKEN:     # Senken statt Einnietmuttern (F6a)
                    for v in self.vorschlaege(p):
                        if zusatz_offen.ist_niet_statt_senkung(p, v):
                            self._setzen(dict(arbeitsgaenge=arbeitsgaenge.ablehnen(p, v["name"])), pid)
                liste[schluessel] = dict(z, status=bohrbild.BESTAETIGT if ja else bohrbild.ABGELEHNT)
                self._anwenden(pid, liste, None)
        if neu_aufbauen:
            self._aufbauen(OFFEN)
            self._reiter_texte()

    def _doppelt(self, art, schluessel):
        """Doppeldeutige offene Bohrung (bohrbild.doppelt, Gewindeerkennung F1a): nicht in „Alle“/„für alle“."""
        if art != "bohr":
            return False
        pid = self.ids[0]
        if isinstance(schluessel, tuple):
            pid, schluessel = schluessel
        liste = self._bohrbild(self.entwuerfe[pid])
        return isinstance(schluessel, int) and schluessel < len(liste) and bohrbild.doppelt(liste[schluessel])

    def _alle(self, eintraege, ja):
        # Bohrbild-Indizes bleiben gleich (Status ändert sich, die Liste nicht); Vorschläge über den Namen;
        # doppeldeutige Bohrungen werden einzeln entschieden
        for art, _text, schluessel in [e for e in eintraege if not self._doppelt(e[0], e[2])]:
            self.entscheiden(art, schluessel, ja, neu_aufbauen=False)
        self._aufbauen(OFFEN)
        self._reiter_texte()

    def alle_uebernehmen(self):
        self._alle(self.offene(), True)

    def fuer_alle(self, eintraege, ja):
        """✓/✗ „für alle“ einer Gruppe im Reiter Offen (mehrere Positionen)."""
        self._alle(eintraege, ja)

    # -------------------------------------------------------------- Speichern
    def _setzen(self, felder, pid=None):
        pid = self.ids[0] if pid is None else pid
        self.entwuerfe[pid].update(felder)
        self.beruehrt_je[pid] |= set(felder)

    def geaendert(self, pid=None):
        """{Feld: Wert} des Entwurfs, die sich gegenüber dem Öffnen geändert haben (nur von diesem Fenster
        geschriebene Felder; was „Schweißnaht …“ inzwischen gespeichert hat, bleibt unberührt)."""
        pid = self.ids[0] if pid is None else pid
        p, o = self.entwuerfe[pid], self.originale[pid]
        return {f: p.get(f) for f in sorted(self.beruehrt_je[pid]) if (p.get(f) or None) != (o.get(f) or None)}

    def _ok(self):
        if not self._sichern(self.reiter.currentIndex()):
            return
        self.ergebnis = {pid: f for pid in self.entwuerfe if (f := self.geaendert(pid))}
        self.accept()

    def zwischenstand(self):
        """{Positions-ID: (Original, Entwurf, berührte Felder)} der geänderten Positionen nach OK (für vorlage und
        editor_felder im Editor, Z4)."""
        return {pid: (self.originale[pid], self.entwuerfe[pid], set(self.beruehrt_je[pid]))
                for pid in (self.ergebnis or {})}
