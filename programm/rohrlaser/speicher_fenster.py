"""Hauptadmin → „Speicher und Sicherungen …“ (Arbeitsauftrag Datenhaltung, Phase C, Maßnahmen M1 und M4, 14.12.2026).

Zeigt, wo der Platz auf diesem Arbeitsplatz belegt ist: je Bereich (Datenbank, Sicherungen, Dokumentenspiegel,
Angebotsablage, Anfrage-Akten, Zwischenspeicher, Protokolle …), je Angebot und je Sicherung, dazu Dateien, die mehrfach
gespeichert sind. Die Auswertung ist dieselbe wie werkzeuge/speicheranalyse.py (speicheranalyse.py) und läuft im
Hintergrund. NUR LESEND: das Fenster hat keinen Knopf, der etwas löscht, verschiebt oder ändert. „Bericht speichern …“
schreibt den Bericht (bericht.md, ergebnis.json, dateien.csv, auf Wunsch anonym) in einen neuen Ordner, den Patrick
zur Auswertung weitergeben kann.

Hinweise (M4): Liegt der zweite Sicherungsordner auf demselben Laufwerk wie der Datenordner, schützt er weder vor
einer vollen noch vor einer defekten Platte; ist das Datenlaufwerk fast voll, scheitern Sicherungen und Zwischenspeicher
(Supportpakete 09.12. und 14.12.2026: „database or disk is full“).
"""
import datetime
import shutil
import threading
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QFileDialog, QHeaderView, QLabel, QPushButton, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout)

from . import bausteine, hintergrund
from . import speicheranalyse as sa

DOPPELT = "Doppelte Dateien zusammenlegen …"
FREI_WARNUNG = 5 * 1024 ** 3        # weniger frei auf dem Datenlaufwerk: Hinweis (4 GB Wachstum bei ~200 Angeboten)
LOG_HINWEIS = 50 * 1024 ** 2        # Server-Protokoll größer: Hinweis (wird ab 0.9.722 beim Start begrenzt)


def orte(f):
    """Ordner dieses Arbeitsplatzes wie in den Einstellungen: dict(daten, ablage, gemeinsam, sicherung2, ppease,
    programm); nicht eingerichtete Orte fehlen."""
    db = getattr(f, "db", None)
    o = {}
    pfad = getattr(db, "pfad", None)
    if pfad is not None:
        o["daten"] = str(Path(pfad).parent)
    try:
        o["ablage"] = str(f.ablage_lokal())
    except (AttributeError, OSError, TypeError):
        pass
    if db is not None:
        for art, name in (("gemeinsam", "teilen_ordner"), ("sicherung2", "sicherung_ordner2"),
                          ("ppease", "ppease_ordner")):
            wert = db.einstellung(name)
            wert = wert.strip() if isinstance(wert, str) else ""
            if wert:
                o[art] = wert
    prog = getattr(f, "programmordner", None)
    if prog:
        o["programm"] = str(prog)
    return o


def hinweise(o, erg=None):
    """Hinweise zu den Orten (ohne Messung) und, wenn vorhanden, zum Messergebnis. Liste von (Stufe, Text)."""
    h = []
    daten, zweit = o.get("daten"), o.get("sicherung2")
    if zweit and daten and sa.gleiches_laufwerk(daten, zweit):
        h.append(("warnung", "Der zweite Sicherungsordner liegt auf demselben Laufwerk wie der Datenordner und wird "
                             "deshalb nicht beschrieben (seit 0.9.723): eine zweite Kopie auf derselben Platte schützt "
                             "weder vor einer vollen noch vor einer defekten Festplatte. Für eine zweite Sicherung ein "
                             "Netzlaufwerk oder eine USB-Platte wählen (Mein Arbeitsplatz → Ordner)."))
    if daten:
        try:
            frei = shutil.disk_usage(daten).free
        except OSError:
            frei = None
        if frei is not None and frei < FREI_WARNUNG:
            h.append(("fehler" if frei < 1024 ** 3 else "warnung",
                      f"Auf dem Laufwerk des Datenordners sind nur noch {sa.groesse(frei)} frei. Ist die Platte voll, "
                      f"scheitern Sicherungen und der Angebots-Cache."))
    if erg:
        log = next((b for b in erg.get("bereiche", []) if "Server-Protokoll" in b[0]), None)
        if log and log[1] > LOG_HINWEIS:
            h.append(("info", f"Das Server-Protokoll (pg_server.log) belegt {sa.groesse(log[1])}. Seit 0.9.722 "
                              f"wird es beim Start auf 10 MB begrenzt (eine ältere Datei bleibt)."))
        dup = erg.get("duplikate", {})
        if dup.get("ueberzaehlig"):
            h.append(("info", f"{sa.groesse(dup['ueberzaehlig'])} liegen mehrfach auf der Platte "
                              f"({dup['gruppen']} gleiche Dateien an mehreren Orten, Details im Bericht)."))
    return h


def _tabelle(spalten):
    t = QTableWidget(0, len(spalten))
    t.setHorizontalHeaderLabels(spalten)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    bausteine.moderne_tabelle(t)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)   # Köpfe immer ganz lesbar
    return t


def _fuellen(tabelle, zeilen):
    tabelle.setRowCount(len(zeilen))
    for i, werte in enumerate(zeilen):
        for j, w in enumerate(werte):
            tabelle.setItem(i, j, QTableWidgetItem(str(w)))


class SpeicherFenster(QDialog):
    def __init__(self, f=None):
        super().__init__(f)
        self.f = f
        self.setWindowTitle("Speicher und Sicherungen")
        self.resize(1100, 700)
        self.orte = orte(f)
        self.erg = self.dateien = None
        self.faden = None
        self._ergebnis = None
        lay = QVBoxLayout(self)
        kopf = QLabel("Wo der Platz auf diesem Arbeitsplatz belegt ist: Datenbank, Sicherungen, Spiegel, "
                      "Angebotsablage, Anfrage-Akten, Zwischenspeicher und Protokolle. Messen ändert nichts; "
                      "nur das Zusammenlegen doppelter Dateien ändert etwas, nach Vorschau und Bestätigung.")
        kopf.setWordWrap(True)
        lay.addWidget(kopf)
        self.leiste = bausteine.kennzahlleiste([("gesamt", "Belegt", "–"), ("frei", "Frei (Datenlaufwerk)", "–"),
                                                ("angebote", "Angebote", "–"), ("mittel", "Je Angebot (Mittel)", "–"),
                                                ("doppelt", "Mehrfach gespeichert", "–"),
                                                ("sicherungen", "Sicherungen", "–")])
        lay.addWidget(self.leiste)
        self.hinweis_lay = QVBoxLayout()
        lay.addLayout(self.hinweis_lay)
        self.reiter = QTabWidget()
        self.bereiche = _tabelle(("Bereich", "Art", "Größe", "Anteil", "Dateien"))
        self.angebote = _tabelle(("Angebot", "Größe", "Dateien", "PDF", "PDF-Versionen", "STEP", "Mails",
                                  "Kopien anderswo"))
        self.sicherungen = _tabelle(("Ordner", "Datei", "Art", "Zeit", "Kopie (SQLite)", "Abbild (.pgdump)",
                                     "Version", "Schema"))
        self.orte_tab = _tabelle(("Ort", "Ordner", "Größe", "Laufwerk frei"))
        for w, t in ((self.bereiche, "Bereiche"), (self.angebote, "Je Angebot"), (self.sicherungen, "Sicherungen"),
                     (self.orte_tab, "Orte")):
            self.reiter.addTab(w, t)
        lay.addWidget(self.reiter, 1)
        self.meldung = QLabel("Noch nicht gemessen. „Messen“ zählt alle Ordner durch (bei vielen Angeboten einige "
                              "Minuten; das Programm bleibt bedienbar).")
        self.meldung.setWordWrap(True)
        lay.addWidget(self.meldung)
        self.anonym = QCheckBox("Bericht anonym (ohne Kunden-, Datei- und Ordnernamen)")
        self.knoepfe = {}
        for name, tun, haupt in (("Messen", self.messen, True), ("Bericht speichern …", self.bericht_speichern, False),
                                 ("Datenordner öffnen", self.datenordner_oeffnen, False),
                                 (DOPPELT, self.doppelte, False)):
            self.knoepfe[name] = bausteine.knopf(name, haupt=haupt, klick=lambda _=False, t=tun: t())
        schliessen = QPushButton("Schließen")
        schliessen.clicked.connect(self.close)
        self.knoepfe["Bericht speichern …"].setEnabled(False)
        self.knoepfe["Messen"].setDefault(True)
        self.plan = self.doppelt_faden = self._doppelt = None
        lay.addWidget(bausteine.knopfzeile(self.anonym, self.knoepfe["Datenordner öffnen"], self.knoepfe[DOPPELT],
                                           self.knoepfe["Bericht speichern …"], self.knoepfe["Messen"], schliessen))
        self.uhr = QTimer(self)
        self.uhr.setInterval(250)
        self.uhr.timeout.connect(self._nachsehen)
        self._orte_zeigen()
        self._hinweise_zeigen()

    # ------------------------------------------------------------------ Anzeige
    def aktualisieren(self):
        """Erneutes Öffnen (fenster_wache): Orte und Hinweise neu. Haben sich die Ordner geändert, gilt die alte
        Messung nicht mehr (Codex-Review #910): Tabellen leeren, Bericht erst nach neuer Messung."""
        neu = orte(self.f)
        if neu != self.orte and self.erg is not None and (self.faden is None or not self.faden.is_alive()):
            self.erg = self.dateien = None
            for t in (self.bereiche, self.angebote, self.sicherungen):
                t.setRowCount(0)
            for w in self.leiste.werte.values():
                w.setText("–")
            self.knoepfe["Bericht speichern …"].setEnabled(False)
            self.meldung.setText("Die Ordner haben sich geändert: bitte neu messen.")
        self.orte = neu
        self._orte_zeigen()
        self._hinweise_zeigen()

    def _hinweise_zeigen(self):
        while self.hinweis_lay.count():
            w = self.hinweis_lay.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        self.hinweis_texte = hinweise(self.orte, self.erg)
        for stufe, text in self.hinweis_texte:
            self.hinweis_lay.addWidget(bausteine.hinweisband(text, stufe))

    def _orte_zeigen(self):
        namen = dict(daten="Datenordner", ablage="Angebotsablage", gemeinsam="Gemeinsamer Ordner",
                     sicherung2="Zweiter Sicherungsordner", ppease="ERP-Ablage", programm="Programmordner")
        je = {a: g for a, g, _ in (self.erg or {}).get("je_wurzel", [])}
        zeilen = []
        for art, pfad in self.orte.items():
            try:
                frei = sa.groesse(shutil.disk_usage(pfad).free)
            except OSError:
                frei = "nicht erreichbar"
            zeilen.append((namen.get(art, art), pfad, sa.groesse(je[art]) if art in je else "–", frei))
        _fuellen(self.orte_tab, zeilen)

    def _ergebnis_zeigen(self):
        erg = self.erg
        ges = erg["gesamt"] or 1
        rolle = {d["bereich"]: d["rolle"] for d in self.dateien}
        _fuellen(self.bereiche, [(b, rolle.get(b, ""), sa.groesse(g), sa.prozent(g, ges), n)
                                 for b, g, n in erg["bereiche"]])
        _fuellen(self.angebote, [(k, sa.groesse(v.get("gesamt", 0)), v.get("dateien", 0), v.get("pdf", 0),
                                  v.get("pdf_versionen", 0), v.get("step", 0), v.get("mails", 0),
                                  sa.groesse(v.get("spiegel", 0))) for k, v in erg["angebote"]["liste"]])
        _fuellen(self.sicherungen, [(Path(s["ordner"]).name, s["name"], s["art"], sa.zeit_text(s["zeit"]),
                                     sa.groesse(s["db"]), sa.groesse(s["pgdump"]) if s["pgdump"] else "–",
                                     s["version"], s["schema"]) for s in erg["sicherungen"]])
        a = erg["angebote"]
        w = self.leiste.werte
        anzahl = f"{erg['dateien_anzahl']:,}".replace(",", ".")
        w["gesamt"].setText(f"{sa.groesse(erg['gesamt'])} in {anzahl} Dateien")
        lw = next((x for x in erg["laufwerke"] if x["art"] == "daten"), None)
        w["frei"].setText(sa.groesse(lw["frei"]) if lw else "–")
        w["angebote"].setText(str(a.get("anzahl", 0)))
        w["mittel"].setText(sa.groesse(a["mittel"]) if a.get("anzahl") else "–")
        w["doppelt"].setText(sa.groesse(erg["duplikate"]["ueberzaehlig"]))
        sg = sum(s["db"] + s["pgdump"] for s in erg["sicherungen"])
        w["sicherungen"].setText(f"{len(erg['sicherungen'])} / {sa.groesse(sg)}")
        self._orte_zeigen()
        self._hinweise_zeigen()

    # ------------------------------------------------------------------ Messen
    def messen(self, warten=False):
        """Auswertung im Hintergrund starten (warten=True: blockierend, für Tests)."""
        if self.faden is not None and self.faden.is_alive():
            return self.faden
        args = sa.optionen(**self.orte)
        self._ergebnis = None

        def lauf():
            try:
                self._ergebnis = sa.auswerten(args)
            except (OSError, ValueError, SystemExit) as e:      # SystemExit: kein Ordner gefunden
                self._ergebnis = e
        self.faden = threading.Thread(target=lauf, name="Speicheranalyse", daemon=True)
        self.faden.start()
        hintergrund.melden(self.faden)
        self.knoepfe["Messen"].setEnabled(False)
        self.meldung.setText("Messung läuft … (nur lesend)")
        if warten:
            self.faden.join()
            self._nachsehen()
        else:
            self.uhr.start()
        return self.faden

    def _nachsehen(self):
        if self.doppelt_faden is not None and not self.doppelt_faden.is_alive() and self._doppelt is not None:
            self._doppelt_fertig()
        if any(t is not None and t.is_alive() for t in (self.faden, self.doppelt_faden)):
            return
        self.uhr.stop()
        if self.faden is None or self._ergebnis is None:
            return
        self.knoepfe["Messen"].setEnabled(True)
        e = self._ergebnis
        if not isinstance(e, tuple):
            self.meldung.setText(f"Messung nicht möglich: {e}")
            return
        self.erg, self.dateien = e
        self._ergebnis = None
        self._ergebnis_zeigen()
        self.knoepfe["Bericht speichern …"].setEnabled(True)
        fehler = f", {self.erg['fehler_anzahl']} Datei(en) nicht lesbar" if self.erg["fehler_anzahl"] else ""
        zeit = datetime.datetime.fromisoformat(self.erg["erstellt"]).strftime("%d.%m.%Y %H:%M")
        self.meldung.setText(f"Gemessen {zeit} in "
                             f"{self.erg['dauer_s']:.0f} s{fehler}. Es wurde nichts verändert.".replace(".0 s", " s"))

    # ------------------------------------------------------------------ doppelte Dateien (15.12.2026)
    def doppelt_wurzeln(self):
        """Ablage und Anfrage-Akten: dort liegen Kundendateien mehrfach (nie Sicherungen oder Spiegel)."""
        w = [self.orte.get("ablage")]
        db = getattr(self.f, "db", None)
        if db is not None:
            from . import anfragen_akten
            try:
                w.append(str(anfragen_akten.wurzel(db)))
            except (OSError, AttributeError, TypeError):
                pass
        return [x for x in dict.fromkeys(w) if x]

    def doppelte(self, warten=False):
        """1. Klick: im Hintergrund suchen und zeigen, was frei würde (Vorschau, ändert nichts). 2. Klick (Knopf
        „Jetzt zusammenlegen …“): Doppelungen durch Verweise auf das Original ersetzen. warten=True für Tests."""
        from . import doppelte_dateien as dd
        if self.doppelt_faden is not None and self.doppelt_faden.is_alive():
            return self.doppelt_faden
        plan = self.plan
        self._doppelt = None

        def lauf():
            try:
                self._doppelt = dd.zusammenlegen(plan) if plan else dd.planen(self.doppelt_wurzeln())
            except OSError as e:
                self._doppelt = e
        self.doppelt_faden = threading.Thread(target=lauf, name="Doppelte Dateien", daemon=True)
        self.doppelt_faden.start()
        hintergrund.melden(self.doppelt_faden)
        self.knoepfe[DOPPELT].setEnabled(False)
        self.meldung.setText("Doppelte Dateien werden zusammengelegt …" if plan else
                             "Suche doppelte Dateien in Ablage und Anfrage-Akten … (ändert nichts)")
        if warten:
            self.doppelt_faden.join()
            self._doppelt_fertig()
        else:
            self.uhr.start()
        return self.doppelt_faden

    def _doppelt_fertig(self):
        k = self.knoepfe[DOPPELT]
        k.setEnabled(True)
        e = self._doppelt
        if isinstance(e, OSError):
            self.plan = None
            k.setText(DOPPELT)
            self.meldung.setText(f"Doppelte Dateien: nicht möglich ({e})")
        elif "gruppen" in e:            # Vorschau
            self.plan = e if e["dateien"] else None
            if e["dateien"]:
                k.setText(f"Jetzt zusammenlegen ({e['dateien']} Dateien, {sa.groesse(e['frei'])})")
                self.meldung.setText(f"{e['dateien']} Dateien liegen inhaltsgleich ein zweites Mal in Ablage oder "
                                     f"Anfrage-Akten; zusammengelegt würden {sa.groesse(e['frei'])} frei. Jeder "
                                     f"Ordner behält seine Datei (Verweis auf das Original), kein Inhalt geht "
                                     f"verloren. Noch nichts geändert – zum Ausführen den Knopf erneut drücken.")
            else:
                self.meldung.setText("Keine doppelten Dateien in Ablage und Anfrage-Akten.")
        else:
            self.plan = None
            k.setText(DOPPELT)
            rest = f"; {len(e['fehler'])} blieben (geändert oder gesperrt, siehe Protokoll)" if e["fehler"] else ""
            self.meldung.setText(f"{e['ersetzt']} doppelte Dateien zusammengelegt, {sa.groesse(e['frei'])} frei{rest}. "
                                 f"Bitte neu messen.")
        self._doppelt = None

    # ------------------------------------------------------------------ Knöpfe
    def bericht_speichern(self, ziel=None):
        """Bericht in einen neuen Ordner (ziel = übergeordneter Ordner; None = fragen). Ergebnis: Ordner oder None."""
        if self.erg is None:
            return None
        if ziel is None:
            ziel = QFileDialog.getExistingDirectory(self, "Bericht speichern in …", str(Path.home()))
            if not ziel:
                return None
        import copy
        aus = Path(ziel) / f"Speicheranalyse {datetime.datetime.now():%Y-%m-%d %H%M%S}"
        try:
            aus = sa.schreiben(copy.deepcopy(self.erg), self.dateien, aus, self.anonym.isChecked(), mit_csv=True)
        except OSError as e:
            self.meldung.setText(f"Bericht nicht gespeichert: {e}")
            return None
        self.meldung.setText(f"Bericht gespeichert: {aus} (bericht.md, ergebnis.json, dateien.csv)")
        return aus

    def datenordner_oeffnen(self):
        from .hauptadmin_menue import ordner_oeffnen
        return ordner_oeffnen(self.orte.get("daten"))


def speicher_fenster(f, zeigen=True):
    from . import fenster_wache
    if zeigen:                      # nur ein Fenster; erneutes Öffnen holt es nach vorn
        return fenster_wache.einmal(f, "_speicher_fenster", lambda: SpeicherFenster(f))
    return fenster_wache.ersetzen(f, "_speicher_fenster", SpeicherFenster(f))
