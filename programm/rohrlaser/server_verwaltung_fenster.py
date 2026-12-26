"""Serververwaltung (Serverversion professionell ausbauen, Paket B, Patrick 29.11.2026): Fenster für Verwalter.

Reiter Status, Benutzer, Sitzungen, Anmeldungen, Arbeitsplätze, Protokolle, Sicherungen. Die Daten liefert
server_verwaltung.py; Benutzer anlegen, Rollen und Einzelrechte bleiben auf der Seite „Arbeitsplätze, Benutzer und
Rechte“ des Zugangssystems (Knopf springt dorthin). Aufruf: Zusammenarbeit → Serververwaltung … bzw. Datei → Datenbank.
"""
import html

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
                               QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from . import design
from . import server_verwaltung as V
from . import spaltenbreite
from . import bausteine

AUFFRISCHEN_MS = 30_000
ROT, GELB, GRUEN = design.ROT, design.ORANGE, design.GRUEN


def _tabelle(spalten):
    t = QTableWidget(0, len(spalten))
    t.setHorizontalHeaderLabels(list(spalten))
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.setSelectionMode(QTableWidget.SingleSelection)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    t.horizontalHeader().setSectionResizeMode(len(spalten) - 1, QHeaderView.Stretch)
    spaltenbreite.koepfe_ganz(t)        # auch leer (ohne Server) kein Spaltenkopf gekürzt (F-02)
    return t


def _fuellen(t, zeilen, farben=None):
    t.setRowCount(len(zeilen))
    for r, zeile in enumerate(zeilen):
        for c, wert in enumerate(zeile):
            it = QTableWidgetItem("" if wert is None else str(wert))
            if farben and farben[r]:
                it.setForeground(Qt.GlobalColor.red if farben[r] == ROT else Qt.GlobalColor.darkYellow)
            t.setItem(r, c, it)
    t.resizeColumnsToContents()
    t.horizontalHeader().setSectionResizeMode(t.columnCount() - 1, QHeaderView.Stretch)
    spaltenbreite.koepfe_ganz(t)  # kein Spaltenkopf gekürzt (UI-Funktionsprüfung F-02)


def _gewaehlt(t, spalte=0):
    r = t.currentRow()
    if r < 0 or t.item(r, spalte) is None:
        return None
    return t.item(r, spalte).text()


class VerwaltungDialog(QDialog):
    def __init__(self, f, db):
        super().__init__(f)
        self.f, self.db = f, db
        self.setWindowTitle("Serververwaltung")
        self.resize(1150, 680)
        lay = QVBoxLayout(self)
        self.kopf = QLabel()
        self.kopf.setWordWrap(True)
        self.kopf.setTextFormat(Qt.RichText)
        lay.addWidget(self.kopf)
        self.reiter = QTabWidget()
        lay.addWidget(self.reiter, 1)
        self._status_bauen()
        self._benutzer_bauen()
        self._sitzungen_bauen()
        self._anmeldungen_bauen()
        self._plaetze_bauen()
        self._protokoll_bauen()
        self._sicherungen_bauen()
        self._leistung_bauen()
        unten = QDialogButtonBox(QDialogButtonBox.Close)
        unten.button(QDialogButtonBox.Close).setText("Schließen")
        unten.rejected.connect(self.reject)
        for text, ziel in (("Aktualisieren", self.laden), ("Als Text kopieren", self.kopieren)):
            unten.addButton(text, QDialogButtonBox.ActionRole).clicked.connect(ziel)
        lay.addWidget(unten)
        self.reiter.currentChanged.connect(lambda _: self.laden())
        self.uhr = QTimer(self)
        self.uhr.setInterval(AUFFRISCHEN_MS)
        self.uhr.timeout.connect(self.laden)
        self.uhr.start()
        self.laden()

    # ------------------------------------------------------------------ Aufbau
    def _seite(self, titel, hinweis=""):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(4, 6, 4, 4)
        if hinweis:
            h = QLabel(hinweis)
            h.setWordWrap(True)
            v.addWidget(h)
        self.reiter.addTab(w, titel)
        return w, v

    def _knoepfe(self, v, paare):
        zeile = QHBoxLayout()
        out = []
        for text, ziel in paare:
            k = QPushButton(text)
            k.clicked.connect(ziel)
            zeile.addWidget(k)
            out.append(k)
        zeile.addStretch(1)
        v.addLayout(zeile)
        return out

    def _status_bauen(self):
        _, v = self._seite("Status")
        self.status_text = QLabel()
        self.status_text.setWordWrap(True)
        self.status_text.setTextFormat(Qt.RichText)
        self.status_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.status_text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        v.addWidget(self.status_text, 1)
        # Server vom Arbeitsplatz aus aktualisieren (Patrick 29.11.2026), seit 01.12.2026 nur aus einer
        # Update-Datei (.rlupdate): der Server lädt nichts aus dem Internet
        from . import server_dialog
        paare = [("Server aktualisieren …", lambda: server_dialog.update_datei_waehlen(self.f, self)),
                 ("Serverbericht erstellen …", lambda: self.bericht()),
                 ("Ablage prüfen …", lambda: self.ablage_pruefen()),
                 ("Notbetrieb-Listen …", lambda: self.notbetrieb_listen())]
        self.update_knoepfe = self._knoepfe(v, paare)

    def _benutzer_bauen(self):
        _, v = self._seite("Benutzer", "Mitarbeiter-Logins am Server. Anlegen, Rollen, Einzelrechte und Passwörter "
                                       "über „Benutzer und Rechte …“ (Zugangssystem).")
        self.benutzer_tab = _tabelle(("Kürzel", "Name", "Recht", "Login", "Online an", "Letzte Anmeldung",
                                      "Anmeldeschutz"))
        v.addWidget(self.benutzer_tab, 1)
        self._knoepfe(v, (("Abmelden …", lambda: self.abmelden(self.benutzer_tab)),
                          ("Sperre aufheben", lambda: self.entsperren(_gewaehlt(self.benutzer_tab))),
                          ("Anmeldungen ansehen", self._anmeldungen_von),
                          ("Benutzer und Rechte …", self._zu_benutzern)))

    def _sitzungen_bauen(self):
        _, v = self._seite("Sitzungen", "Wer gerade mit dem Server verbunden ist. „Abmelden“ trennt alle "
                                        "Verbindungen; das Programm des Mitarbeiters schließt sich mit Hinweis.")
        self.sitz_tab = _tabelle(("Kürzel", "Arbeitsplatz", "Adresse", "Verbindungen", "Seit", "Zuletzt aktiv"))
        v.addWidget(self.sitz_tab, 1)
        self._knoepfe(v, (("Abmelden …", lambda: self.abmelden(self.sitz_tab)),))

    def _anmeldungen_bauen(self):
        _, v = self._seite("Anmeldungen", "Anmelde-Historie: An- und Abmeldungen, Sperren nach Fehlversuchen und "
                                          "Abmeldungen durch den Verwalter.")
        zeile = QHBoxLayout()
        zeile.addWidget(QLabel("Kürzel:"))
        self.anm_filter = QLineEdit()
        self.anm_filter.setPlaceholderText("alle")
        self.anm_filter.setMaximumWidth(140)
        self.anm_filter.returnPressed.connect(self.laden)
        zeile.addWidget(self.anm_filter)
        zeile.addStretch(1)
        v.addLayout(zeile)
        self.anm_tab = _tabelle(("Zeit", "Kürzel", "Arbeitsplatz", "Ereignis", "Text"))
        v.addWidget(self.anm_tab, 1)
        self.sperr_text = QLabel()
        self.sperr_text.setWordWrap(True)
        v.addWidget(self.sperr_text)
        self._knoepfe(v, (("Sperre aufheben …", self._entsperren_fragen),))

    def _plaetze_bauen(self):
        _, v = self._seite("Arbeitsplätze", "Alle registrierten Arbeitsplätze mit letzter Verbindung, Version und "
                                            "erkannten Problemen.")
        self.platz_tab = _tabelle(("Kennung", "Name", "Status", "Online", "Mitarbeiter", "Version", "Zuletzt",
                                   "Probleme"))
        v.addWidget(self.platz_tab, 1)
        self._knoepfe(v, (("Umbenennen …", self.umbenennen), ("Deaktivieren …", lambda: self.platz_sperren(True)),
                          ("Freigeben", lambda: self.platz_sperren(False))))

    def _protokoll_bauen(self):
        _, v = self._seite("Protokolle")
        zeile = QHBoxLayout()
        self.bereich = QComboBox()
        for k, t in V.BEREICH_TEXT.items():
            self.bereich.addItem(t, k)
        self.bereich.currentIndexChanged.connect(self.laden)
        zeile.addWidget(QLabel("Bereich:"))
        zeile.addWidget(self.bereich)
        self.suche = QLineEdit()
        self.suche.setPlaceholderText("Suchen …")
        self.suche.returnPressed.connect(self.laden)
        zeile.addWidget(self.suche, 1)
        v.addLayout(zeile)
        self.prot_tab = _tabelle(("Zeit", "Quelle", "Art", "Kürzel", "Arbeitsplatz", "Text"))
        v.addWidget(self.prot_tab, 1)

    def _sicherungen_bauen(self):
        _, v = self._seite("Sicherungen", "Sicherungen am Server mit Rücksicherungsprobe. „Jetzt sichern“ beauftragt "
                                          "den Server-Dienst; das Ergebnis erscheint unten nach seiner nächsten "
                                          "Runde (höchstens eine Minute).")
        self.sich_text = QLabel()
        self.sich_text.setWordWrap(True)
        v.addWidget(self.sich_text)
        self.sich_tab = _tabelle(("Zeit", "Datei", "Anlass", "MB", "Probe"))
        v.addWidget(self.sich_tab, 1)
        v.addWidget(QLabel("Aufträge an den Server-Dienst:"))
        self.auftr_tab = _tabelle(("Nr.", "Art", "Zustand", "Von", "Angelegt", "Fertig", "Ergebnis"))
        self.auftr_tab.setMaximumHeight(170)
        v.addWidget(self.auftr_tab)
        self._knoepfe(v, (("Jetzt sichern", self.sichern), ("Auf Zeitpunkt zurückholen …", self.zeitpunkt)))

    # ------------------------------------------------------------------ Laden
    def laden(self):
        try:
            self.u = V.ueberblick(self.db)
        except Exception as e:      # noqa: BLE001 – Fenster bleibt offen, Grund steht oben
            self.kopf.setText(f"<span style='color:{ROT}'>Server nicht lesbar: {e}</span>")
            return
        w = self.u["warnungen"]
        s = self.u["server"]
        kopf = f"<b>{s['name']}</b> ({s['adresse']}), Version {s['programm'] or '?'}, Schema {s['schema'] or '?'}"
        kopf += ("<br>" + "<br>".join(f"<span style='color:{ROT}'>⚠ {x}</span>" for x in w) if w
                 else f" · <span style='color:{GRUEN}'>alles in Ordnung</span>")
        self.kopf.setText(kopf)
        i = self.reiter.currentIndex()
        [self._status, self._benutzer, self._sitzungen, self._anmeldungen, self._plaetze, self._protokoll,
         self._sicherungen, self._leistung][i]()

    def _status(self):
        u = self.u
        zst = u["zustand"] or {}
        d = zst.get("dienst") or {}
        z = []
        a = u.get("ampel")
        if a:                           # S5: dieselbe Ampel wie in der Statusleiste, mit Weg zur Lösung
            from . import server_ampel
            farbe = {"gruen": GRUEN, "gelb": GELB, "rot": ROT}[a["farbe"]]
            z.append(f"<b>Server-Ampel</b>: <span style='color:{farbe}'>● {a['satz']}</span>"
                     + "".join(f"<br>• {html.escape(p['text'])}<br>&nbsp;&nbsp;Lösung: {html.escape(p['loesung'])}"
                               for p in sorted(a["punkte"], key=lambda p: p["farbe"] != server_ampel.ROT)))
        if d:
            ram = (f"{V.groesse(d['ram_belegt'])} von {V.groesse(d['ram_gesamt'])} belegt"
                   if d.get("ram_belegt") is not None and d.get("ram_gesamt") else "?")
            cpu = "wird gemessen" if d.get("cpu") is None else f"{d['cpu']:.0f} %".replace(".", ",")
            z.append(f"<b>Server-Rechner {d.get('rechner') or ''}</b> ({d.get('system') or '?'}, {d.get('kerne') or '?'}"
                     f" Kerne): CPU {cpu}, Arbeitsspeicher {ram}, Platte frei {V.groesse(d.get('platte_frei'))} von "
                     f"{V.groesse(d.get('platte_gesamt'))}")
            z.append(f"Rechner läuft seit {V.dauer(d.get('laufzeit_s'))}, Server-Dienst Version "
                     f"{d.get('version') or '?'} seit {str(d.get('dienst_seit') or '?')[:16].replace('T', ' ')}, "
                     f"letzte Meldung vor {int(d.get('alter_s') or 0)} s")
        else:
            z.append(f"<span style='color:{ROT}'>Der Server-Dienst hat noch keine Werte gemeldet.</span>")
        if zst.get("datenbank_seit"):
            z.append(f"<b>Datenbank</b>: läuft seit {zst['datenbank_seit']} ({V.dauer(zst.get('datenbank_laufzeit_s'))}),"
                     f" Größe {V.groesse(zst.get('datenbank_groesse'))}, {zst.get('verbindungen', '?')} Verbindungen")
        z.append(f"<b>Online</b>: {len(zst.get('benutzer') or [])} Benutzer ({', '.join(zst.get('benutzer') or []) or '–'})"
                 f" an {len(zst.get('plaetze') or [])} Arbeitsplätzen")
        z.append(V.pg_text(self.db, d))
        z += [u["sicherung"], u["rechner"], u["ablage"].get("text") or "Ablage am Server: keine eingetragen",
              "Datenbank-Netz: " + (", ".join(u["netze"]) if u["netze"] else "Vorgabe (Firmennetz)"), u["verbindung"],
              V.zertifikate_text(d)]
        self.status_text.setText("<br><br>".join(str(x) for x in z if x))

    def _benutzer(self):
        self.benutzer = V.benutzer(self.db)
        _fuellen(self.benutzer_tab, [(b["kuerzel"], b["name"], b["recht"], "gesperrt" if b["gesperrt"] else "aktiv",
                                      ", ".join(b["plaetze"]), b["letzte_anmeldung"],
                                      f"gesperrt bis {b['schutz_bis']}" if b["schutz_bis"] else "")
                                     for b in self.benutzer],
                 [ROT if b["schutz_bis"] or b["gesperrt"] else None for b in self.benutzer])

    def _sitzungen(self):
        self.sitz = V.sitzungen(self.db)
        _fuellen(self.sitz_tab, [(x["kuerzel"], ", ".join(x["plaetze"]), x["adressen"], x["verbindungen"],
                                  x["seit"], x["aktiv"]) for x in self.sitz])

    def _anmeldungen(self):
        zeilen = V.anmeldehistorie(self.db, kuerzel=self.anm_filter.text().strip() or None)
        _fuellen(self.anm_tab, [(z["zeit"], z["kuerzel"], z["platz"], z["art"], z["text"]) for z in zeilen],
                 [ROT if z["art"] in ("anmeldeschutz", "abgemeldet") else None for z in zeilen])
        sp = V._gesperrt(self.db)
        self.sperr_text.setText("Aktive Sperren: " + (", ".join(f"{w} bis {b}" for _, w, b in sp) if sp else "keine"))

    def _plaetze(self):
        self.plaetze = V.arbeitsplaetze(self.db)
        _fuellen(self.platz_tab, [(p["platz"], p["name"], p["status"], "ja" if p["online"] else "", p["kuerzel"],
                                   p["version"], str(p["zuletzt"])[:16].replace("T", " "), "; ".join(p["probleme"]))
                                  for p in self.plaetze],
                 [ROT if p["probleme"] else None for p in self.plaetze])

    def _protokoll(self):
        zeilen = V.protokoll(self.db, self.bereich.currentData(), suche=self.suche.text().strip())
        _fuellen(self.prot_tab, [(z["zeit"], z["quelle"], z["art"], z["kuerzel"], z["platz"], z["text"])
                                 for z in zeilen])

    def _leistung_bauen(self):
        """S6: langsamste Abfragen, Aufblähung, VACUUM/ANALYZE, Indizes, Verbindungen (sammelt der Server-Dienst)."""
        from PySide6.QtGui import QFontDatabase
        from PySide6.QtWidgets import QScrollArea
        _, v = self._seite("Leistung", "Werte für Tempo und Pflege der Datenbank; der Server-Dienst sammelt sie alle "
                                       "10 Minuten. Es wird nichts automatisch geändert.")
        self.leistung_text = QLabel()
        self.leistung_text.setTextFormat(Qt.PlainText)
        self.leistung_text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.leistung_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.leistung_text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        rollen = QScrollArea()
        rollen.setWidgetResizable(True)
        rollen.setWidget(self.leistung_text)
        v.addWidget(rollen, 1)

    def _leistung(self):
        self.leistung_text.setText(V.leistung_text(self.db))

    def _sicherungen(self):
        self.sich_text.setText(self.u["sicherung"])
        liste = V.sicherungen(self.db)
        _fuellen(self.sich_tab, [(str(s.get("zeit") or "")[:16].replace("T", " "), s.get("datei"), s.get("anlass"),
                                  f"{float(s.get('mb') or 0):.1f}", "gut" if s.get("gut") else "MISSLUNGEN")
                                 for s in liste], [None if s.get("gut") else ROT for s in liste])
        a = V.auftraege(self.db)
        _fuellen(self.auftr_tab, [(x["id"], x["art"], x["zustand"], x["wer"], x["erstellt"], x["fertig"],
                                   x["ergebnis"]) for x in a], [ROT if x["zustand"] == "fehler" else None for x in a])

    # ------------------------------------------------------------------ Aktionen
    def _melden(self, text, fehler=False):
        if hasattr(self.f, "meldung"):
            self.f.meldung(text, fehler=fehler)
        if not getattr(self.f, "stumm", False):
            (QMessageBox.warning if fehler else QMessageBox.information)(self, "Serververwaltung", text)

    def abmelden(self, tab, kuerzel=None, grund=None):
        k = kuerzel or _gewaehlt(tab)
        if not k:
            return self._melden("Bitte zuerst einen Mitarbeiter wählen.", True)
        if grund is None:
            grund, ok = QInputDialog.getText(self, "Abmelden", f"{k} jetzt abmelden? Ungespeicherte Eingaben an "
                                             f"seinem Arbeitsplatz gehen verloren.\nGrund (wird ihm angezeigt):")
            if not ok:
                return None
        try:
            n = V.abmelden(self.db, k, grund)
        except Exception as e:      # noqa: BLE001
            return self._melden(f"Abmelden misslungen: {e}", True)
        self.laden()
        self._melden(f"{k} abgemeldet ({n} Verbindungen getrennt).")
        return n

    def entsperren(self, wert):
        if not wert:
            return self._melden("Bitte zuerst einen Mitarbeiter wählen.", True)
        n = V.entsperren(self.db, wert)
        self.laden()
        self._melden(f"Sperre {wert} aufgehoben." if n else f"{wert} war nicht gesperrt.")
        return n

    def _entsperren_fragen(self):
        sp = [w for _, w, _ in V._gesperrt(self.db)]
        if not sp:
            return self._melden("Es gibt keine aktive Sperre.")
        w, ok = QInputDialog.getItem(self, "Sperre aufheben", "Kürzel oder Adresse:", sp, 0, False)
        if ok:
            self.entsperren(w)

    def _anmeldungen_von(self):
        k = _gewaehlt(self.benutzer_tab)
        self.anm_filter.setText(k or "")
        self.reiter.setCurrentIndex(3)

    def _zu_benutzern(self):
        seite = getattr(self.f, "plaetze_seite", None)
        if seite is not None and hasattr(self.f, "zeigen"):
            self.f.zeigen(seite)
            self.accept()

    def umbenennen(self, platz=None, name=None):
        p = platz or _gewaehlt(self.platz_tab)
        if not p:
            return self._melden("Bitte zuerst einen Arbeitsplatz wählen.", True)
        if name is None:
            alt = _gewaehlt(self.platz_tab, 1) or p
            name, ok = QInputDialog.getText(self, "Arbeitsplatz umbenennen", f"Neuer Name für {p}:", text=alt)
            if not ok:
                return None
        try:
            V.platz_umbenennen(self.db, p, name)
        except Exception as e:      # noqa: BLE001
            return self._melden(str(e), True)
        self.laden()
        return name

    def platz_sperren(self, an, platz=None, grund=None):
        p = platz or _gewaehlt(self.platz_tab)
        if not p:
            return self._melden("Bitte zuerst einen Arbeitsplatz wählen.", True)
        if an and grund is None:
            grund, ok = QInputDialog.getText(self, "Arbeitsplatz deaktivieren", f"{p} deaktivieren: dort meldet sich "
                                             "niemand mehr an.\nGrund:")
            if not ok:
                return None
        try:
            V.platz_sperren(self.db, p, an, grund or "")
        except Exception as e:      # noqa: BLE001
            return self._melden(str(e), True)
        self.laden()
        return True

    def sichern(self):
        try:
            nr = V.sichern(self.db)
        except Exception as e:      # noqa: BLE001
            return self._melden(f"Sicherung nicht angefordert: {e}", True)
        self.laden()
        self._melden(f"Sicherung beim Server-Dienst angefordert (Auftrag {nr}). Das Ergebnis steht nach seiner "
                     "nächsten Runde unten in der Liste.")
        return nr

    def bericht(self, ziel=None, anonym=None):
        """Serverbericht (Plan Serverbetrieb robuster, S0): nur lesend, als ZIP in einen gewählten Ordner. Ergebnis:
        Pfad oder None."""
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog
        from . import server_bericht as SB
        if ziel is None:
            ziel = QFileDialog.getExistingDirectory(self, "Serverbericht speichern in", str(Path.home()))
            if not ziel:
                return None
        if anonym is None:
            from . import bausteine
            anonym = bausteine.entscheiden(self, "Serverbericht", "Kürzel, Adressen und Rechnernamen im Bericht "
                                           "durch Prüfwerte ersetzen (zum Weitergeben)?", ja="Ohne Namen",
                                           nein="Mit Namen")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            b = SB.erheben(self.db.con, db=self.db)
            pfad = SB.schreiben(SB.anonymisieren(b) if anonym else b, ziel)
        except Exception as e:      # noqa: BLE001
            return self._melden(f"Serverbericht nicht erstellt: {e}", True)
        finally:
            QApplication.restoreOverrideCursor()
        rest = f" ({len(b['fehler'])} Abschnitte ohne Recht nicht lesbar; vollständig nur am Server-Rechner mit " \
               "„--server bericht“)" if b["fehler"] else ""
        self._melden(f"Serverbericht gespeichert: {pfad}{rest}")
        return pfad

    def ablage_pruefen(self, genau=None, aufraeumen=None):
        """S7: Ablage am Server prüfen (nur lesen): fehlende/abweichende Dateien der Anfrage-Akten, Dateien ohne
        Verweis, Angebotsordner ohne Angebot, Reste. Aufräumen nur nach Bestätigung, verschiebt nach _Aussortiert.
        genau/aufraeumen: Antworten vorgeben (Tests). Ergebnis: Prüfergebnis oder None."""
        from . import ablage_pruefung as AP
        if genau is None:
            genau = bausteine.entscheiden(self, "Ablage prüfen", "Auch die Prüfsummen aller Dateien vergleichen? "
                                          "Das liest jede Datei einmal ganz (dauert bei großer Ablage einige "
                                          "Minuten).", ja="Mit Prüfsummen", nein="Nur Größe")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            e = AP.pruefen(self.db, genau=genau)
        except Exception as fehler:      # noqa: BLE001 - Grund steht in der Meldung
            return self._melden(f"Ablage nicht geprüft: {fehler}", True)
        finally:
            QApplication.restoreOverrideCursor()
        self.ablage_ergebnis = e
        wahl = e["reste"] + e["ohne_verweis"] + e["ordner_ohne_angebot"]
        if not wahl:
            if not getattr(self.f, "stumm", False):
                bausteine.mitteilen(self, "Ablage prüfen", AP.text(e))
            return e
        if aufraeumen is None:
            aufraeumen = bausteine.entscheiden(
                self, "Ablage prüfen", AP.text(e) + f"\n\n{len(wahl)} Reste, Dateien ohne Verweis und Ordner ohne "
                "Angebot nach „_Aussortiert“ verschieben? Gelöscht wird nichts; fehlende Dateien bleiben gemeldet.",
                ja="Verschieben", nein="Nichts ändern", gefaehrlich=True)
        if aufraeumen:
            ziel, n = AP.aussortieren(e["ablage"], wahl)
            e["aussortiert"] = dict(ziel=str(ziel), anzahl=n)
            self._melden(f"Ablage: {n} Einträge nach {ziel} verschoben (nichts gelöscht).")
        return e

    def zeitpunkt(self, text=None):
        """S8: Datenbank auf einen Zeitpunkt zurückholen. Das ersetzt den Stand für alle und geht nur am Server-Rechner
        (Basissicherung + WAL-Archiv liegen dort): das Fenster prüft den Zeitpunkt gegen den Stand des WAL-Archivs und
        nennt den Befehl zum Kopieren; geändert wird von hier aus nichts. Ergebnis: dict(befehl, fehler) (Tests)."""
        dienst = ((self.u or {}).get("zustand") or {}).get("dienst") or {}
        w = dienst.get("wal") or {}
        if text is None:
            d = ZeitpunktDialog(self, w)
            if not d.exec():
                return None
            text = d.feld.text()
        e = zeitpunkt_pruefen(text, w)
        if e["befehl"]:
            QApplication.clipboard().setText(e["befehl"])
        return e

    def notbetrieb_listen(self, zeigen=True):
        """S7: offline geänderte Stammdaten/Einstellungen und gelöschte Angebote aus dem Notbetrieb übernehmen oder
        verwerfen (Zeile für Zeile). Ergebnis: der Dialog (Tests) oder None ohne Ablage am Server."""
        from . import notbetrieb_fenster, teilen
        ablage = teilen.server_ablage(self.db)
        if ablage is None:
            return self._melden("Keine Ablage am Server eingetragen: die Notbetrieb-Listen liegen dort.", True)
        d = notbetrieb_fenster.RueckkehrDialog(self, self.db, ablage)
        if zeigen:
            d.exec()
        return d

    # ------------------------------------------------------------------ Text
    def text(self):
        aus = []
        for i in range(self.reiter.count()):
            self.reiter.setCurrentIndex(i)
            aus.append(f"== {self.reiter.tabText(i)} ==")
            seite = self.reiter.widget(i)
            for lab in seite.findChildren(QLabel):
                if lab.text():
                    aus.append(lab.text().replace("<br>", "\n"))
            for t in seite.findChildren(QTableWidget):
                aus.append(" | ".join(t.horizontalHeaderItem(c).text() for c in range(t.columnCount())))
                for r in range(t.rowCount()):
                    aus.append(" | ".join(t.item(r, c).text() if t.item(r, c) else "" for c in range(t.columnCount())))
            aus.append("")
        return "\n".join(aus)

    def kopieren(self):
        QApplication.clipboard().setText(self.text())
        if hasattr(self.f, "meldung"):
            self.f.meldung("Serververwaltung als Text in die Zwischenablage kopiert.")


def oeffnen(f):
    """Zusammenarbeit → Serververwaltung. Ergebnis: Dialog oder None (ohne Verwalter-Recht: Meldung)."""
    try:
        V.pruefen(f.db)
    except V.KeinVerwalter as e:
        f.meldung(str(e), fehler=True)
        if not getattr(f, "stumm", False):
            bausteine.mitteilen(f, "Serververwaltung", str(e))
        return None
    d = VerwaltungDialog(f, f.db)
    if not getattr(f, "stumm", False):
        d.show()
    return d


def zeitpunkt_pruefen(text, wal, jetzt=None):
    """Zeitpunkt (JJJJ-MM-TT HH:MM[:SS], Ortszeit des Servers) gegen den Stand des WAL-Archivs prüfen. Ergebnis:
    dict(befehl, fehler)."""
    import datetime
    from . import server_wal
    try:
        zp, zp_text = server_wal._zeit_text(text.strip())
    except (ValueError, server_wal.WalFehler, AttributeError):
        return dict(befehl=None, fehler="Bitte den Zeitpunkt als JJJJ-MM-TT HH:MM angeben, z. B. 2026-12-30 11:55.")
    jetzt = jetzt or datetime.datetime.now().astimezone()
    if not wal.get("an"):
        return dict(befehl=None, fehler="Das WAL-Archiv ist am Server nicht an: nur ganze Sicherungen zurückholen.")
    if zp > jetzt:
        return dict(befehl=None, fehler=f"{zp_text} liegt in der Zukunft.")
    ab = wal.get("basis_ab")
    if not ab or zp < datetime.datetime.fromisoformat(ab).astimezone():
        return dict(befehl=None, fehler=f"Für {zp_text} gibt es keine Basissicherung davor (WAL-Archiv ab "
                                        f"{str(ab or 'noch keiner Basissicherung')[:16].replace('T', ' ')}).")
    ordner = wal.get("ordner") or "<Server-Ordner>"     # ohne Meldung des Dienstes: Platzhalter, kein fester Pfad
    return dict(befehl=f'Rohrlaser-Angebotskalkulation.exe --server zurueckholen --ordner "{ordner}" '
                       f'--zeitpunkt "{zp:%Y-%m-%d %H:%M:%S}"', fehler=None)


class ZeitpunktDialog(QDialog):
    """Zeitpunkt eingeben, Prüfung und Befehl für den Server-Rechner anzeigen (ändert nichts)."""

    def __init__(self, eltern, wal):
        super().__init__(eltern)
        self.setWindowTitle("Auf Zeitpunkt zurückholen")
        self.setMinimumWidth(640)
        self.wal = wal
        lay = QVBoxLayout(self)
        ab = str(wal.get("basis_ab") or "")[:16].replace("T", " ")
        info = QLabel("Setzt die Datenbank für alle auf den Stand zu einem Zeitpunkt (z. B. kurz vor einem "
                      "versehentlichen Löschen). Später Eingegebenes ist danach weg; vorher wird der jetzige Stand "
                      "gesichert. Das läuft am Server-Rechner, als Administrator, wenn niemand arbeitet."
                      + (f" Möglich ab {ab}." if ab else " Noch keine Basissicherung: nicht möglich."))
        info.setWordWrap(True)
        lay.addWidget(info)
        self.feld = QLineEdit()
        self.feld.setPlaceholderText("JJJJ-MM-TT HH:MM, z. B. 2026-12-30 11:55")
        lay.addWidget(self.feld)
        self.ergebnis = QPlainTextEdit()
        self.ergebnis.setReadOnly(True)
        self.ergebnis.setMaximumHeight(90)
        lay.addWidget(self.ergebnis)
        self.feld.textChanged.connect(self.pruefen)
        k = QDialogButtonBox(QDialogButtonBox.Close)
        kopieren = k.addButton("Befehl kopieren", QDialogButtonBox.ActionRole)
        kopieren.clicked.connect(lambda: QApplication.clipboard().setText(self.ergebnis.toPlainText()))
        k.rejected.connect(self.reject)
        lay.addWidget(k)

    def pruefen(self):
        e = zeitpunkt_pruefen(self.feld.text(), self.wal)
        self.ergebnis.setPlainText(e["befehl"] or e["fehler"])
        return e
