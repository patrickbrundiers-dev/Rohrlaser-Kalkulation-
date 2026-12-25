"""Fenster der Betriebsart Server (Serverversion S1, Patrick 26.11.2026): Anmelden beim Start, Arbeitsplatz mit dem
Server verbinden (Zugangsdatei einlesen), zurück zur lokalen Datenbank, Hinweise beim Start. Regeln in
server_betrieb.py."""
from pathlib import Path

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout)

from . import design
from . import NAME, datenspeicher, db_verbindung
from . import server_betrieb as sb
from . import bausteine

ROT = f"color: {design.ROT};"
GRUEN = f"color: {design.GRUEN};"


def fehler_text(e):
    return str(e) or type(e).__name__


class AnmeldeDialog(QDialog):
    """Anmeldung am zentralen Server mit Kürzel und Passwort (beim Start). Die Prüfung macht der Server selbst."""

    def __init__(self, eltern, merk_pfad, meldung=""):
        super().__init__(eltern)
        self.merk_pfad = merk_pfad
        self.merk = datenspeicher.merkdatei_lesen(merk_pfad) or {}
        self.setWindowTitle(f"{NAME} – Anmelden am Server")
        self.setMinimumWidth(420)
        form = QFormLayout(self)
        name = self.merk.get("name") or "Rohrlaser-Server"
        kopf = QLabel(f"<b>{name}</b><br>{self.merk.get('host', '')}:{self.merk.get('port', sb.PORT)}")
        form.addRow(kopf)
        self.kuerzel = QLineEdit(self.merk.get("kuerzel") or sb.angemeldet())
        self.passwort = QLineEdit()
        self.passwort.setEchoMode(QLineEdit.Password)
        form.addRow("Kürzel", self.kuerzel)
        form.addRow("Passwort", self.passwort)
        self.fehler = QLabel(meldung)
        self.fehler.setWordWrap(True)
        self.fehler.setStyleSheet(ROT)
        form.addRow(self.fehler)
        self.entwickler_knopf = QPushButton("Mit Entwickler-Ausweis …")
        self.entwickler_knopf.setFlat(True)
        self.entwickler_knopf.setToolTip("Nur für den Entwickler: Ausweis vom USB-Stick, der Server gibt einen "
                                         "Zugang für 12 Stunden frei (ohne Entwicklerpasswort am Server).")
        self.entwickler_knopf.clicked.connect(lambda: self.entwickler())
        form.addRow(self.entwickler_knopf)
        # Plan B (Patrick 02.12.2026): Server oder Netz weg -> Notbetrieb mit dem Spiegel dieses PCs
        self.daten = Path(merk_pfad).parent
        self.notbetrieb = None              # Ergebnis der Offline-Anmeldung, wenn im Notbetrieb gestartet wird
        self.notbetrieb_knopf = QPushButton("Im Notbetrieb arbeiten …")
        self.notbetrieb_knopf.setToolTip("Ohne Server mit dem Spiegel der Serverdaten auf diesem PC weiterarbeiten. "
                                         "Änderungen werden später zum Server übertragen (mit Konfliktprüfung).")
        self.notbetrieb_knopf.clicked.connect(lambda: self.notbetrieb_starten())
        self.notbetrieb_knopf.hide()
        form.addRow(self.notbetrieb_knopf)
        k = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        k.button(QDialogButtonBox.Ok).setText("Anmelden")
        k.button(QDialogButtonBox.Cancel).setText("Beenden")
        k.accepted.connect(self.pruefen)
        k.rejected.connect(self.reject)
        form.addRow(k)
        (self.passwort if self.kuerzel.text() else self.kuerzel).setFocus()
        self.ergebnis = None

    def pruefen(self):
        k, pw = self.kuerzel.text().strip().upper(), self.passwort.text()
        if not k or not pw:
            self.fehler.setText("Bitte Kürzel und Passwort eingeben.")
            return
        from . import notbetrieb
        try:
            self.ergebnis = sb.anmeldung_pruefen(self.merk_pfad, k, pw, self.merk)
        except db_verbindung.VerbindungWeg as e:
            self.fehler.setText(fehler_text(e) + notbetrieb_hinweis(self.daten))
            self.notbetrieb_knopf.setVisible(notbetrieb.moeglich(self.daten))
            return
        except (sb.ServerFehler, db_verbindung.DbFehler) as e:
            if isinstance(e, sb.AnmeldeFehler) and "gesperrt" in str(e) and "kurz gesperrt" not in str(e):
                notbetrieb.anmeldung_vergessen(self.daten, k)       # gesperrt am Server: auch offline nicht mehr
            self.fehler.setText(fehler_text(e))
            self.passwort.clear()
            return
        try:                    # Offline-Anmeldung für den Notbetrieb (14 Tage, nur Prüfwert, an diesen PC gebunden)
            notbetrieb.anmeldung_merken(self.daten, k, pw, self.ergebnis.get("recht"), self.merk.get("name", ""),
                                        self.ergebnis.get("name", ""))
        except (OSError, ValueError) as e:
            from . import protokoll
            protokoll.warnung(f"Offline-Anmeldung nicht gemerkt: {e}")
        sb.anmelden(k, pw)
        self._kuerzel_merken(k, ablage=self.ergebnis.get("ablage"), installation=self.ergebnis.get("installation"))
        self.accept()

    def entwickler(self, passwort=None, stick_wurzeln=None, warten_s=None, schluessel=None):
        """Anmeldung mit dem Entwickler-Ausweis (zugang_server): Ausweis vom Stick prüfen, Tresor öffnen, Anfrage
        über die Ablage an den Server-Dienst, mit dem Einmal-Passwort anmelden. Ergebnis: angemeldet ja/nein."""
        from PySide6.QtWidgets import QApplication, QInputDialog
        from PySide6.QtCore import Qt

        from . import zugang_ausweis as aw
        from . import zugang_server as zs
        p = aw.auf_stick_suchen(stick_wurzeln)
        if p is None:
            self.fehler.setText("Kein Entwickler-Ausweis auf einem USB-Stick gefunden (am Server nur mit Stick).")
            return False
        kennung = self.merk.get("installation") or ""
        try:
            daten, inhalt = aw.pruefen(p, schluessel, installation=kennung or None)
        except (aw.AusweisFehler, OSError, ValueError) as e:
            self.fehler.setText(str(e))
            return False
        if passwort is None:
            passwort, ok = QInputDialog.getText(self, "Entwickler-Ausweis", "Passwort des Ausweises:",
                                                QLineEdit.Password)
            if not ok:
                return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            seed = aw.tresor_oeffnen(daten, passwort)
            if seed is None:
                self.fehler.setText("Benutzername oder Passwort falsch.")
                return False
            if not kennung:
                self.fehler.setText("Dieser Arbeitsplatz kennt den Server noch nicht genau genug (Kennung fehlt). "
                                    "Bitte einmal mit einem Mitarbeiter anmelden oder die Zugangsdatei neu einlesen.")
                return False
            pw = zs.am_server_anmelden(self.merk.get("ablage") or "", daten, seed, inhalt, kennung,
                                       **({} if warten_s is None else dict(warten_s=warten_s)))
            self.ergebnis = sb.anmeldung_pruefen(self.merk_pfad, zs.KUERZEL, pw, self.merk)
        except (zs.DienstFehler, sb.ServerFehler, db_verbindung.DbFehler, OSError) as e:
            self.fehler.setText(fehler_text(e))
            return False
        finally:
            QApplication.restoreOverrideCursor()
        sb.anmelden(zs.KUERZEL, pw)
        self.accept()
        return True

    def notbetrieb_starten(self):
        """Offline-Anmeldung mit Kürzel und Passwort aus den Feldern; gelingt sie, startet das Programm im Notbetrieb."""
        from . import notbetrieb
        k, pw = self.kuerzel.text().strip().upper(), self.passwort.text()
        try:
            self.notbetrieb = notbetrieb_anmelden(self.daten, k, pw)
        except notbetrieb.NotbetriebFehler as e:
            self.fehler.setText(fehler_text(e))
            self.passwort.clear()
            return
        self.accept()

    def _kuerzel_merken(self, k, ablage=None, installation=None):
        """Kürzel für das nächste Mal in der Merkdatei (kein Passwort), dazu Ablage und Kennung des Servers (für die
        Anmeldung mit dem Entwickler-Ausweis vor der ersten Verbindung)."""
        neu = {n: w for n, w in (("ablage", ablage), ("installation", installation)) if w}
        if self.merk.get("kuerzel") == k and all(self.merk.get(n) == w for n, w in neu.items()):
            return
        import os
        werte = dict(self.merk, kuerzel=k, **neu)
        try:
            tmp = datenspeicher._merkdatei_schreiben(self.merk_pfad, werte)
            os.replace(tmp, self.merk_pfad)
        except OSError:
            pass


def anmelden_beim_start(merk_pfad, meldung=""):
    """Anmeldefenster beim Start. Ergebnis: True (angemeldet), False (Beenden) oder dict (Offline-Anmeldung für den
    Notbetrieb: kuerzel, recht, name …)."""
    d = AnmeldeDialog(None, merk_pfad, meldung)
    if d.exec() != QDialog.Accepted:
        return False
    return d.notbetrieb or True


def notbetrieb_hinweis(daten):
    """Zusatz zur Fehlermeldung, wenn der Server nicht erreichbar ist: ob und mit welchem Stand der Notbetrieb geht."""
    from . import notbetrieb
    z = notbetrieb.zustand(daten)
    if z is not None:
        return (f"\n\nAuf diesem PC gibt es einen Notbetrieb von {z.get('kuerzel')} (seit {z.get('angelegt', '')[:16]})"
                " mit noch nicht übertragenen Änderungen: „Im Notbetrieb arbeiten …“ öffnet ihn wieder.")
    p, meta = notbetrieb.spiegel_neuester(daten)
    if p is None:
        return ("\n\nEin Notbetrieb ist auf diesem PC noch nicht möglich: es gibt noch keinen Spiegel der "
                "Serverdaten (entsteht, sobald das Programm hier mit dem Server arbeitet).")
    return (f"\n\nNotbetrieb möglich mit dem Spiegel vom {meta['zeit'][8:10]}.{meta['zeit'][5:7]}. "
            f"{meta['zeit'][11:16]} Uhr: Kürzel und Passwort eingeben und „Im Notbetrieb arbeiten …“ wählen.")


def notbetrieb_anmelden(daten, kuerzel, passwort):
    """Offline-Anmeldung prüfen und Besitz eines vorhandenen Notbetriebs. Ergebnis: dict; NotbetriebFehler sonst."""
    from . import notbetrieb
    if not kuerzel or not passwort:
        raise notbetrieb.NotbetriebFehler("Bitte Kürzel und Passwort eingeben.")
    erg = notbetrieb.anmeldung_pruefen(daten, kuerzel, passwort)
    z = notbetrieb.zustand(daten)
    if z is not None and str(z.get("kuerzel", "")).upper() != erg["kuerzel"]:
        raise notbetrieb.NotbetriebFehler(
            f"Der Notbetrieb auf diesem PC gehört {z.get('kuerzel')} und hat noch nicht übertragene Änderungen. "
            f"Bitte {z.get('kuerzel')} anmelden lassen (oder nach der Rückkehr des Servers erst übertragen).")
    return erg


def notbetrieb_oeffnen(daten, anmeldung):
    """Notbetriebs-Datenbank anlegen (aus dem Spiegel) oder wieder öffnen. Ergebnis: Datenbank mit db.notbetrieb."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    from . import notbetrieb, protokoll
    hinweis = None
    if notbetrieb.zustand(daten) is None:
        hinweis = QLabel("Notbetrieb wird vorbereitet: Spiegel der Serverdaten wird auf diesem PC eingelesen …")
        hinweis.setWindowFlags(Qt.SplashScreen | Qt.WindowStaysOnTopHint)
        hinweis.setMargin(24)
        hinweis.show()
        QApplication.processEvents()
    try:
        notbetrieb.anlegen(daten, anmeldung["kuerzel"])
    finally:
        if hinweis is not None:
            hinweis.close()
    db = notbetrieb.oeffnen(daten)
    db.notbetrieb = dict(db.notbetrieb, recht=anmeldung.get("recht", ""), name=anmeldung.get("name", ""))
    if anmeldung.get("recht") == sb.RECHT_LESEN:
        db.lesemodus("Notbetrieb mit Leserecht")
    protokoll.info(f"Start im NOTBETRIEB als {anmeldung['kuerzel']} (Spiegel {db.notbetrieb.get('spiegel_zeit')}, "
                   f"Offline-Anmeldung gültig bis {anmeldung['gueltig_bis']:%d.%m.%Y})")
    return db


def notbetrieb_wechseln(fenster, fragen=True):
    """S2/E4 (Patrick 25.12.2026): aus dem laufenden Programm in den Notbetrieb wechseln, ohne neu zu starten. Die
    Offline-Anmeldung nutzt Kürzel und Passwort der laufenden Sitzung (nur im Speicher). Das Hauptfenster schließt
    sich und öffnet sich im Notbetrieb neu (__main__); gemerkte Eingaben bleiben als Datei und werden nach der
    Rückkehr des Servers nachgetragen. Ergebnis: True, wenn gewechselt wird."""
    from . import notbetrieb
    db = fenster.db
    if getattr(db, "server", None) is None:
        return False
    daten = Path(db.pfad).parent
    k, pw = sb._anmeldung.get("kuerzel"), sb._anmeldung.get("passwort")
    try:
        anmeldung = notbetrieb_anmelden(daten, k, pw)
    except notbetrieb.NotbetriebFehler as e:
        fenster.meldung(f"Notbetrieb nicht möglich: {fehler_text(e)}", fehler=True)
        return False
    if fragen and not bausteine.entscheiden(
            fenster, f"{NAME} – Notbetrieb",
            "Der Server ist nicht erreichbar. Jetzt im Notbetrieb weiterarbeiten?\n\n"
            + notbetrieb_hinweis(daten).strip() + "\n\nDie offenen Fenster schließen sich und das Programm öffnet "
            "sich im Notbetrieb neu (ohne Neustart). Gemerkte Eingaben bleiben auf diesem PC und werden nach der "
            "Rückkehr des Servers nachgetragen.", ja="Im Notbetrieb weiterarbeiten", nein="Weiter warten"):
        return False
    v = getattr(db.con, "v", None)
    try:                                    # tote Verbindung sofort schließen: Beenden wartet nicht auf das Netz
        if v is not None:
            v.schliessen()
    except Exception as e:      # noqa: BLE001 - Verbindung ohnehin tot
        from . import protokoll
        protokoll.warnung(f"Wechsel in den Notbetrieb: Verbindung nicht sauber geschlossen: {e}")
    fenster.wechsel = dict(notbetrieb=anmeldung)
    if not fenster.close():
        fenster.wechsel = None
        return False
    return True


def heben_fragen(meldung):
    """Ein Verwalter startet eine neuere Version: Server umstellen (alle müssen danach aktualisieren) oder nur
    ansehen?"""
    m = QMessageBox(QMessageBox.Question, NAME, meldung + "\n\nJetzt umstellen? Vorher wird gesichert.")
    ja = m.addButton("Server umstellen", QMessageBox.AcceptRole)
    m.addButton("Nur ansehen", QMessageBox.RejectRole)
    m.exec()
    return m.clickedButton() is ja


def fehler_beim_start(merk_pfad, fehler):
    """Server nicht erreichbar oder Anmeldung abgelehnt. Ergebnis: 'nochmal', 'notbetrieb' oder 'beenden'.

    Plan B (Patrick 02.12.2026): früher stand hier „Lokal arbeiten (eigene Daten dieses PCs)“. Das stellte den PC
    dauerhaft auf die lokalen Daten von VOR der Umstellung zurück (alter Stand, Änderungen kamen nie zum Server).
    Jetzt geht es ohne Server nur in den Notbetrieb (Spiegel der Serverdaten, Rückübertragung mit Konfliktprüfung).
    Bewusst zurück zur lokalen Datenbank geht es weiter über Daten und Sicherung → Datenbank (mit Rückfrage)."""
    from . import notbetrieb
    daten = Path(merk_pfad).parent
    netz = isinstance(fehler, db_verbindung.VerbindungWeg)
    text = fehler_text(fehler) + (notbetrieb_hinweis(daten) if netz else "")
    box = QMessageBox(QMessageBox.Warning, NAME, f"Der Server ist nicht bereit:\n\n{text}")
    nochmal = box.addButton("Noch einmal", QMessageBox.AcceptRole)
    nb_knopf = (box.addButton("Im Notbetrieb arbeiten", QMessageBox.ActionRole)
                if netz and notbetrieb.moeglich(daten) else None)
    box.addButton("Beenden", QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is nochmal:
        return "nochmal"
    if nb_knopf is not None and box.clickedButton() is nb_knopf:
        return "notbetrieb"
    return "beenden"


class VerbindenDialog(QDialog):
    """Arbeitsplatz mit dem Server verbinden (Arbeitsplatz-Assistent, Paket C 29.11.2026): Server im Netz suchen, eine
    Adresse eingeben oder die Zugangsdatei (vom Administrator) wählen; Fingerabdruck vergleichen, Version prüfen,
    Name des Arbeitsplatzes, Verbindungstest und Anmeldung. Die lokalen Daten bleiben unverändert (zurück jederzeit
    möglich)."""

    def __init__(self, eltern, merk_pfad):
        super().__init__(eltern)
        self.merk_pfad = merk_pfad
        self.zugang = None
        self.setWindowTitle("Mit dem Server verbinden")
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        einleitung = QLabel("Den Server im Netz suchen oder seine Adresse eingeben. Ohne Antwort geht es mit der "
                            "Zugangsdatei (*.rlserver) vom Administrator. Die Daten dieses PCs bleiben unverändert.")
        einleitung.setWordWrap(True)
        lay.addWidget(einleitung)
        such = QHBoxLayout()
        self.suchen_knopf = QPushButton("Im Netz suchen")
        self.suchen_knopf.clicked.connect(lambda: self.suchen())
        such.addWidget(self.suchen_knopf)
        self.such_adresse = QLineEdit()
        self.such_adresse.setPlaceholderText("oder Adresse/Name des Servers, z. B. rohrlaser-srv")
        self.such_adresse.returnPressed.connect(lambda: self.adresse_fragen())
        such.addWidget(self.such_adresse, 1)
        fragen = QPushButton("Prüfen")
        fragen.clicked.connect(lambda: self.adresse_fragen())
        such.addWidget(fragen)
        lay.addLayout(such)
        self.gefunden = QListWidget()
        self.gefunden.setMaximumHeight(90)
        self.gefunden.currentRowChanged.connect(self._gewaehlt)
        lay.addWidget(self.gefunden)
        self.treffer = []
        zeile = QHBoxLayout()
        self.datei = QLineEdit()
        self.datei.setReadOnly(True)
        waehlen = QPushButton("Zugangsdatei wählen …")
        waehlen.clicked.connect(lambda: self.waehlen())
        zeile.addWidget(self.datei, 1)
        zeile.addWidget(waehlen)
        lay.addLayout(zeile)
        form = QFormLayout()
        self.name = QLabel("–")
        self.finger = QLabel("–")
        self.finger.setTextInteractionFlags(self.finger.textInteractionFlags())
        self.adresse = QComboBox()
        self.adresse.setEditable(True)
        self.kuerzel = QLineEdit()
        self.passwort = QLineEdit()
        self.passwort.setEchoMode(QLineEdit.Password)
        self.version = QLabel("–")
        self.version.setWordWrap(True)
        # Vertrauensaufbau (Auftrag 01.12.2026): ohne den Server-Code vom Administrator kein Verbinden, auch nicht
        # über die Netzsuche – eine gefälschte Antwort im Netz bringt so nie eine Verbindung zustande
        self.code = QLineEdit()
        self.code.setPlaceholderText("vom Administrator, z. B. A1B-2C3-D4E-5F6")
        self.code.setMaxLength(24)
        import socket
        self.platz_name = QLineEdit(socket.gethostname())
        self.platz_name.setMaxLength(60)
        form.addRow("Server", self.name)
        form.addRow("Version", self.version)
        form.addRow("Fingerabdruck", self.finger)
        form.addRow("Server-Code", self.code)
        form.addRow("Adresse", self.adresse)
        form.addRow("Kürzel", self.kuerzel)
        form.addRow("Passwort", self.passwort)
        form.addRow("Name dieses PCs", self.platz_name)
        lay.addLayout(form)
        self.hinweis = QLabel("Den Server-Code vom Administrator eingeben (steht am Server und in der "
                              "Serververwaltung).")
        self.hinweis.setWordWrap(True)
        lay.addWidget(self.hinweis)
        k = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = k.button(QDialogButtonBox.Ok)
        self.ok.setText("Verbinden")
        self.ok.setEnabled(False)
        k.accepted.connect(self.verbinden)
        k.rejected.connect(self.reject)
        lay.addWidget(k)

    def waehlen(self, pfad=None):
        if not pfad:
            pfad, _ = QFileDialog.getOpenFileName(self, "Zugangsdatei wählen", "", "Zugangsdatei (*.rlserver)")
            if not pfad:
                return
        try:
            self.zugang = sb.zugangsdatei_lesen(pfad)
        except sb.ServerFehler as e:
            self.hinweis.setText(fehler_text(e))
            self.hinweis.setStyleSheet(ROT)
            return
        self.datei.setText(str(pfad))
        self._zeigen(self.zugang)

    def _zeigen(self, zugang):
        from . import server_finden
        self.zugang = zugang
        self.version.setText(zugang.get("version") and (server_finden.version_vergleich(zugang["version"]) or
                                                        f"{zugang['version']} (passt)") or "–")
        self.name.setText(self.zugang.get("name") or "Rohrlaser-Server")
        self.finger.setText(self.zugang["fingerabdruck"])
        self.adresse.clear()
        self.adresse.addItems([str(a) for a in self.zugang["adressen"]])
        self.ok.setEnabled(True)
        self.hinweis.setStyleSheet("")
        self.hinweis.setText("Server-Code vom Administrator eingeben, dann anmelden.")

    def suchen(self, warten_s=1.5):
        """Server per Broadcast suchen und in der Liste zeigen. Ergebnis: Anzahl."""
        from . import server_finden
        self.hinweis.setText("Suche im Netz …")
        self.treffer = server_finden.suchen(warten_s)
        self._liste()
        if not self.treffer:
            self.hinweis.setStyleSheet(ROT)
            self.hinweis.setText("Kein Server geantwortet. Adresse eingeben und „Prüfen“, oder die Zugangsdatei "
                                 "wählen (anderes Netz, VPN oder Firewall am Server).")
        return len(self.treffer)

    def adresse_fragen(self, adresse=None, warten_s=1.5):
        """Eine Adresse gezielt fragen; ohne Antwort sagt der Hinweis, ob wenigstens der Datenbank-Port erreichbar
        ist. Ergebnis: True, wenn der Server geantwortet hat."""
        from . import server_finden
        adresse = (adresse or self.such_adresse.text()).strip()
        if not adresse:
            return False
        z = server_finden.fragen(adresse, warten_s)
        if z is None:
            weg = server_finden.erreichbar(adresse, sb.PORT, 3.0)
            self.hinweis.setStyleSheet(ROT)
            self.hinweis.setText(f"{adresse} antwortet nicht auf die Serversuche. "
                                 + (weg or "Der Datenbank-Port ist erreichbar: bitte die Zugangsdatei wählen."))
            return False
        self.treffer = [z] + [t for t in self.treffer if t["fingerabdruck"] != z["fingerabdruck"]]
        self._liste()
        return True

    def _liste(self):
        self.gefunden.clear()
        for t in self.treffer:
            self.gefunden.addItem(QListWidgetItem(f"{t['name']}  ({', '.join(t['adressen'][:3])}, Version "
                                                  f"{t.get('version') or '?'})"))
        if self.treffer:
            self.gefunden.setCurrentRow(0)

    def _gewaehlt(self, zeile):
        if not 0 <= zeile < len(self.treffer):
            return
        z = self.treffer[zeile]
        self.datei.setText("")
        self._zeigen(z)

    def verbinden(self):
        if self.zugang is None:
            return
        k, pw, adresse = self.kuerzel.text().strip().upper(), self.passwort.text(), self.adresse.currentText().strip()
        from . import server_finden, zertifikate
        if not zertifikate.code_passt(self.code.text(), self.zugang["fingerabdruck"]):
            self.hinweis.setText("Der Server-Code passt nicht zu diesem Server. Ist er richtig abgeschrieben, bitte "
                                 "nicht verbinden: dann meldet sich hier ein anderer Rechner als der Server. Den Code "
                                 "nennt der Administrator (Serververwaltung → Status oder Server-Befehl "
                                 "„zertifikate“).")
            self.hinweis.setStyleSheet(ROT)
            return
        weg = server_finden.erreichbar(adresse, self.zugang.get("port", sb.PORT), 5.0)
        if weg:
            self.hinweis.setText("Verbindungstest: " + weg)
            self.hinweis.setStyleSheet(ROT)
            return
        merk = sb.merk_werte(self.zugang, adresse, k)
        try:
            r = sb.anmeldung_pruefen(self.merk_pfad, k, pw, merk, self.zugang)
        except (sb.ServerFehler, db_verbindung.DbFehler) as e:
            self.hinweis.setText(fehler_text(e))
            self.hinweis.setStyleSheet(ROT)
            return
        sb.verbinden_einrichten(self.merk_pfad, self.zugang, adresse, k, platz_name=self.platz_name.text().strip())
        self.ergebnis = r
        self.accept()


def verbinden(fenster, merk_pfad):
    """Daten und Sicherung → Datenbank → Mit dem Server verbinden. Ergebnis: True, wenn umgestellt (Neustart nötig)."""
    d = VerbindenDialog(fenster, merk_pfad)
    if d.exec() != QDialog.Accepted:
        return False
    bausteine.mitteilen(fenster, NAME, f"Dieser Arbeitsplatz ist jetzt mit „{d.zugang.get('name')}“ verbunden "
                        f"(Recht: {d.ergebnis['recht']}).\n\nBitte das Programm neu starten.\n\nDie lokalen "
                        "Daten dieses PCs bleiben unverändert. Als Verwalter bringt sie danach "
                        "Daten und Sicherung → Datenbank → „Lokale Daten auf den Server übertragen …“ in einem "
                        "Schritt auf den Server.")
    return True


def zurueck(fenster, merk_pfad):
    """Daten und Sicherung → Datenbank → Zurück zur lokalen Datenbank. Ergebnis: True, wenn umgestellt (Neustart nötig)."""
    if not bausteine.entscheiden(fenster, NAME, "Wieder mit der lokalen Datenbank dieses PCs arbeiten? Die Daten am "
                                 "Server bleiben unverändert, die lokalen Daten sind auf dem Stand vor dem "
                                 "Umstellen.", ja="Umstellen", nein="Abbrechen"):
        return False
    if not sb.zurueck_lokal(merk_pfad):
        bausteine.warnen(fenster, NAME, "Auf diesem PC gibt es keine lokale Datenbank von vorher.")
        return False
    bausteine.mitteilen(fenster, NAME, "Umgestellt. Bitte das Programm neu starten.")
    return True


# ------------------------------------------------------------------------------------------------ Mehrbenutzer (S2)
# Anbindung an das Hauptfenster: Anwesenheit (Puls), Reservierung je geöffnetem Angebot, Live-Meldungen anderer
# Arbeitsplätze, Übernehmen mit Rückfrage, Abmelden beim Beenden. Regeln in server_mehrplatz.py.
LIVE_MS = 1000              # so oft holt das Fenster die Live-Meldungen ab
LISTE_RUHE_MS = 1500        # Angebotsliste höchstens so oft neu laden (viele Meldungen hintereinander)


def _sm():
    from . import server_mehrplatz
    return server_mehrplatz


def aktiv(fenster):
    return getattr(fenster.db, "server", None) is not None


def mehrplatz_starten(fenster):
    """Beim Öffnen des Hauptfensters im Serverbetrieb: Anmeldung protokollieren, ersten Puls senden, Zuhörer für
    Live-Meldungen starten."""
    if not aktiv(fenster):
        return None
    from PySide6.QtCore import QTimer
    sm = _sm()
    db = fenster.db
    fenster.__dict__.setdefault("_server_belegt", {})
    sm.protokollieren(db, sm.P_ANMELDEN, db.server.text())
    sm.platz_name_eintragen(db)         # Name aus dem Arbeitsplatz-Assistenten (Paket C 29.11.)
    try:
        sm.puls(db, {})
    except db_verbindung.DbFehler:
        pass
    z = None
    if not fenster.stumm:           # Tests starten den Zuhörer selbst
        z = sm.Zuhoerer(db)
        z.eigene_pid_lesen()
        z.start()
    fenster._server_zuhoerer = z
    fenster._server_live = QTimer(fenster)
    fenster._server_live.timeout.connect(lambda: live(fenster))
    fenster._server_live.start(LIVE_MS)
    return z


def reservieren(fenster, angebot_id):
    """Vor dem Öffnen eines Angebots: für diesen Platz reservieren. Hält es ein Kollege, öffnet es nur zum Ansehen
    (fenster._server_belegt[id] = Inhaber)."""
    if not aktiv(fenster):
        return None
    belegt = fenster.__dict__.setdefault("_server_belegt", {})
    db = fenster.db
    if db.nur_lesen:
        belegt.pop(angebot_id, None)
        return None
    sm = _sm()
    nummer = (db.angebot(angebot_id) or {}).get("nummer") or ""
    try:
        wer = sm.reservieren(db, sm.objekt_angebot(angebot_id), nummer)
    except db_verbindung.DbFehler:
        wer = None
    if wer:
        belegt[angebot_id] = wer
    else:
        if belegt.pop(angebot_id, None) is not None or angebot_id not in fenster.offen:
            # ab hier bearbeitet dieser Platz: Stand für den Änderungsverlauf merken
            verlauf_erfassen(db, [angebot_id], fenster.__dict__.setdefault("_server_verlauf_merk", {}))
    return wer


def freigeben(fenster, angebot_id):
    """Angebot geschlossen: Änderungen mit Kürzel in den Verlauf, Reservierung frei."""
    if not aktiv(fenster):
        return
    belegt = fenster.__dict__.setdefault("_server_belegt", {})
    if belegt.pop(angebot_id, None) is None and not fenster.db.nur_lesen:
        verlauf_erfassen(fenster.db, [angebot_id])
        _sm().freigeben(fenster.db, _sm().objekt_angebot(angebot_id))


def verlauf_erfassen(db, angebot_ids, merk=None):
    """Siehe server_puls.verlauf_erfassen (Qt-frei, auch im Puls-Faden)."""
    from . import server_puls
    return server_puls.verlauf_erfassen(db, angebot_ids, merk)


def _offen_eigene(fenster):
    belegt = fenster.__dict__.setdefault("_server_belegt", {})
    merk = fenster.__dict__.setdefault("_server_offen_seit", {})
    jetzt = __import__("datetime").datetime.now().isoformat(timespec="minutes")
    out = {}
    for aid, seite in list(fenster.offen.items()):
        if aid in belegt:
            continue
        nr = (getattr(seite, "kopf", None) or {}).get("nummer")
        if nr:
            out[nr] = merk.get(nr) or jetzt
    merk.clear()
    merk.update(out)
    return out


def puls(fenster):
    """Alle 15 s (Zeitwächter-Abschnitt „Server: Puls“, Performance-Audit 29.11.2026 P-01)."""
    from . import tempo
    with tempo.abschnitt("Server: Puls", 0.05):
        return _puls(fenster)


def _puls(fenster):
    """Anwesenheit melden, eigene Reservierungen verlängern; verlorene (übernommen) → nur Ansehen;
    Angebote, die ein Kollege freigegeben hat → hier bearbeiten; Liste neu, wenn sich Bearbeiter geändert haben.
    S3 (25.12.2026): die Arbeit am Server macht server_puls.PulsFaden mit eigener Verbindung; hier nur Auftrag aus
    dem Zustand der Oberfläche und Ergebnis anwenden, beides ohne Netz. Ohne Fenster (Tests) wie bisher direkt."""
    if not aktiv(fenster):
        return None
    sm = _sm()
    merk = fenster.__dict__.setdefault("_server_puls_merk", {})
    import time
    if getattr(fenster, "stumm", True):         # Tests ohne Hauptfenster: direkt, Schritt für Schritt prüfbar
        jetzt_ = time.monotonic()
        if jetzt_ - merk.get("zeit", -1e9) < sm.PULS_S - 1:
            return None
        merk["zeit"] = jetzt_
        from . import server_puls
        dauer = merk.setdefault("faden_merk", {"verlauf": fenster.__dict__.setdefault("_server_verlauf_merk", {})})
        try:
            erg = server_puls.arbeiten(fenster.db, _puls_auftrag(fenster, merk), dauer)
        except db_verbindung.DbFehler:
            return None
        return _puls_anwenden(fenster, merk, erg)
    faden = _puls_faden(fenster)
    erg = faden.ergebnis()
    if erg is not None:
        return _puls_anwenden(fenster, merk, erg)
    jetzt_ = time.monotonic()
    if jetzt_ - merk.get("zeit", -1e9) < sm.PULS_S - 1:
        return None
    merk["zeit"] = jetzt_
    faden.auftrag(_puls_auftrag(fenster, merk))
    return None


def _puls_faden(fenster):
    f = fenster.__dict__.get("_server_puls_faden")
    if f is None or not f.is_alive():
        from . import server_puls
        f = server_puls.PulsFaden(fenster.db)
        f.start()
        fenster._server_puls_faden = f
    return f


def _puls_auftrag(fenster, merk):
    """Zustand der Oberfläche für einen Puls (ohne Netz)."""
    import datetime
    from . import funktionen, teilen
    db = fenster.db
    jetzt_utc = teilen._utc(merk.get("versatz", 0.0))
    belegt = fenster.__dict__.setdefault("_server_belegt", {})
    s = getattr(db, "server", None)
    return dict(abmelden_ab=merk.get("abmelden_ab"), offen=_offen_eigene(fenster),
                zeilen=teilen._zeilen_frisch(db, jetzt_utc),
                verlauf_ids=[aid for aid in fenster.offen if aid not in belegt],
                wiedervorlage=funktionen.an(funktionen.WIEDERVORLAGE, db),
                heute=datetime.date.today().isoformat(),
                sicherung=bool(s is not None and s.verwalter and not fenster.__dict__.get("_sicherung_gewarnt")),
                einstellungen={"benutzer_name": db.einstellung("benutzer_name") or ""})


def _puls_anwenden(fenster, merk, erg):
    """Ergebnis eines Pulses in der Oberfläche zeigen (ohne Netz bis auf das Neu-Reservieren einzelner Angebote,
    das nur nach einem gelungenen Puls läuft). Ergebnis: Reservierungen, die dieser Platz hält (None: kein Puls)."""
    from . import teilen
    if "abmelden_ab" in erg:
        merk["abmelden_ab"] = erg["abmelden_ab"]
    if "versatz" in erg:            # auch für teilen.uhr_versatz in der Oberfläche (dort dann ohne Netz)
        import time
        merk["versatz"] = erg["versatz"]
        fenster.db._server_uhr = (time.monotonic(), erg["versatz"])
    if erg.get("abmeldung"):
        abmeldung_zeigen(fenster, merk, erg["abmeldung"])
        return None
    merk["letzter_puls"] = dict(ok=bool(erg.get("ok")), dauer_s=erg.get("dauer_s"), fehler=erg.get("fehler") or {})
    if "ampel" in erg:
        ampel_zeigen(fenster, erg["ampel"])
    elif erg.get("weg"):
        ampel_zeigen(fenster, None)
    if not erg.get("ok") or erg.get("halte") is None:
        return None
    halte = erg["halte"]
    db = fenster.db
    setattr(db, teilen.OFFEN_ZULETZT, erg.get("offen_gemeldet") or {})
    _reservierungen_pruefen(fenster, halte)
    stand = erg.get("stand", merk.get("stand"))
    if stand != merk.get("stand"):
        merk["stand"] = stand
        _liste_neu(fenster)
    from . import teilen_fenster       # Übergaben, Notizen, Anfragen der Kollegen (S4b)
    if "vorgaenge" in erg:
        teilen_fenster.server_vorgaenge(fenster, erg["vorgaenge"])
    elif "vorgaenge" in erg.get("fehler", {}):
        fenster.meldung(f"Vorgänge der Kollegen nicht lesbar: {erg['fehler']['vorgaenge']}", fehler=True)
    if "notizen" in erg:
        teilen_fenster.wiedervorlagen_melden(fenster, notizen=erg["notizen"])
    if "sicherung" in erg:
        sicherung_warnen(fenster, erg["sicherung"])
    return halte


def abmeldung_pruefen(fenster, merk):
    """Paket A 29.11.: hat ein Verwalter diesen Mitarbeiter am Server abgemeldet (Serververwaltung oder Befehl
    „abmelden“), schließt sich das Programm mit Hinweis. Ergebnis: True, wenn abgemeldet. (Seit S3 prüft das der
    Puls im Hintergrund; diese Form bleibt für direkte Aufrufe.)"""
    from . import server_dienst
    db = fenster.db
    try:
        if "abmelden_ab" not in merk:       # nur Abmeldungen nach dem Start dieses Programms zählen
            merk["abmelden_ab"] = db.con.execute("SELECT now()::text").fetchone()[0]
            return False
        a = server_dienst.abmeldung_pruefen(db, merk["abmelden_ab"])
    except db_verbindung.DbFehler:
        return False
    if not a:
        return False
    abmeldung_zeigen(fenster, merk, a)
    return True


def abmeldung_zeigen(fenster, merk, a):
    merk["abmelden_ab"] = "infinity"
    text = (f"Der Administrator {a['von']} hat Sie am Server abgemeldet ({a['zeit']})."
            + (f"\nGrund: {a['grund']}" if a["grund"] else "") + "\nIhre Eingaben sind gespeichert. Das Programm "
            "wird geschlossen; danach können Sie es neu starten und sich wieder anmelden.")
    from PySide6.QtCore import QTimer
    fenster.meldung("Vom Administrator abgemeldet.", fehler=True)

    def schliessen():
        fenster.close()
        bausteine.mitteilen(None, f"{NAME} – abgemeldet", text)
    QTimer.singleShot(0, schliessen)


AMPEL_FARBE = {"gruen": "GRUEN", "gelb": "ORANGE", "rot": "ROT"}


def ampel_zeigen(fenster, ampel):
    """S5: Server-Ampel rechts in der Statusleiste. ampel: server_ampel.stufe() oder None (Server von hier aus weg;
    dann rot, bis wieder verbunden: danach die zuletzt gelesene Ampel). Mitarbeiter: Farbe und ein Satz im Tooltip;
    Verwalter: Klick zeigt die Einzelheiten mit Lösungsweg. Ergebnis: die gezeigte Ampel."""
    from . import server_ampel
    if getattr(fenster, "stumm", True) and not hasattr(fenster, "statusBar"):
        return None
    if ampel is None:
        ampel = server_ampel.stufe(None, None, verbunden=False)
    else:
        fenster._ampel_letzte = ampel
    fenster._ampel = ampel
    knopf = fenster.__dict__.get("ampel_knopf")
    if knopf is None:
        from PySide6.QtWidgets import QToolButton
        knopf = fenster.ampel_knopf = QToolButton()
        knopf.setAutoRaise(True)
        knopf.setObjectName("server_ampel")
        knopf.clicked.connect(lambda: ampel_einzelheiten(fenster))
        fenster.statusBar().addPermanentWidget(knopf)
    from . import design
    farbe = getattr(design, AMPEL_FARBE[ampel["farbe"]])
    knopf.setText("● Server")
    from PySide6.QtGui import QColor, QPalette
    pal = knopf.palette()               # Farbe über die Palette (keine neue feste Stilvorgabe, UI-Obergrenzen)
    pal.setColor(QPalette.ButtonText, QColor(farbe))
    knopf.setPalette(pal)
    knopf.setProperty("ampel", ampel["farbe"])
    s = getattr(fenster.db, "server", None)
    tipp = ampel["satz"]
    if s is not None and s.verwalter and ampel["punkte"]:
        tipp += "\n\n" + "\n".join("• " + p["text"] for p in ampel["punkte"]) + "\n\nKlick: Einzelheiten und Lösung"
    knopf.setToolTip(tipp)
    knopf.setAccessibleName(f"Server-Ampel: {ampel['farbe']} – {ampel['satz']}")
    knopf.show()
    return ampel


def ampel_wieder_da(fenster):
    """Nach Wiederkehr der Verbindung: zuletzt gelesene Ampel statt rot (der nächste Puls liest sie neu)."""
    if fenster.__dict__.get("_ampel") is not None and fenster._ampel["punkte"][:1] and \
            fenster._ampel["punkte"][0]["art"] == "verbindung":
        letzte = fenster.__dict__.get("_ampel_letzte")
        if letzte is not None:
            ampel_zeigen(fenster, letzte)
        else:
            fenster.ampel_knopf.hide()


def ampel_einzelheiten(fenster):
    """Klick auf die Ampel: Verwalter sehen Befunde und Lösungswege, Mitarbeiter den einen Satz."""
    from . import bausteine, server_ampel
    ampel = fenster.__dict__.get("_ampel")
    if ampel is None:
        return
    s = getattr(fenster.db, "server", None)
    if s is not None and s.verwalter:
        text = server_ampel.einzelheiten(ampel) + "\n\nAlle Einzelheiten: Verwaltung → Serververwaltung."
    else:
        text = ampel["satz"] + ("\n\nDer Verwalter sieht die Einzelheiten in der Serververwaltung."
                                if ampel["farbe"] != server_ampel.GRUEN else "")
    bausteine.mitteilen(fenster, "Server-Ampel", text)


def sicherung_warnen(fenster, zustand=None):
    """S6: Verwalter einmal je Sitzung warnen, wenn die letzte gute Serversicherung fehlt oder älter als 36 h ist
    (oder die Rücksicherungsprobe fehlschlug). zustand: (Text, warnen) aus dem Puls (sonst hier gelesen). Ergebnis:
    Text der Warnung oder None."""
    db = fenster.db
    s = getattr(db, "server", None)
    if s is None or not s.verwalter or fenster.__dict__.get("_sicherung_gewarnt"):
        return None
    if zustand is None:
        from . import server_betrieb, server_sicherung
        try:
            zustand = server_sicherung.zustand(server_betrieb.info_lesen(db.con))
        except db_verbindung.DbFehler:
            return None
    text, warnen = zustand
    fenster._sicherung_gewarnt = True
    if not warnen:
        return None
    fenster.meldung(text, fehler=True)
    return text


def _reservierungen_pruefen(fenster, halte=None):
    """Offene Angebote mit der Lage am Server abgleichen. halte: Objekte, die dieser Platz noch hält (None: nur die
    Angebote prüfen, die ein Kollege bearbeitet)."""
    sm = _sm()
    db = fenster.db
    if db.nur_lesen:
        return
    belegt = fenster._server_belegt
    for aid, seite in list(fenster.offen.items()):
        obj = sm.objekt_angebot(aid)
        vorher = belegt.get(aid)
        if vorher is None and halte is not None and obj in halte:
            continue
        if vorher is None and halte is None:
            continue
        wer = reservieren(fenster, aid)
        nr = (getattr(seite, "kopf", None) or {}).get("nummer") or ""
        if vorher is None and wer is None:          # kurz abgelaufen (Netz), wieder hier reserviert
            continue
        if vorher is None and wer:
            fenster.meldung(f"{wer['kuerzel']} hat Angebot {nr} übernommen – hier jetzt nur zum Ansehen.", fehler=True)
        elif vorher is not None and wer is None:
            fenster.meldung(f"Angebot {nr} ist frei – Sie können es jetzt bearbeiten.")
        elif vorher is not None and wer and wer["kuerzel"] == vorher["kuerzel"] and wer["platz"] == vorher["platz"]:
            continue
        if hasattr(seite, "neu_laden"):
            seite.neu_laden()


def _liste_neu(fenster):
    liste = getattr(fenster, "angebote", None)
    if liste is None or not hasattr(liste, "neu_laden"):
        return
    import time
    merk = fenster.__dict__.setdefault("_server_puls_merk", {})
    if time.monotonic() - merk.get("liste", -1e9) < LISTE_RUHE_MS / 1000:
        merk["liste_offen"] = True
        return
    merk["liste"] = time.monotonic()
    merk["liste_offen"] = False
    liste.neu_laden()


def ablage_einstellen(fenster, pfad=None):
    """Daten und Sicherung → Datenbank → Ablage am Server … (Verwalter, S3): Pfad der Freigabe für die gemeinsamen Dateien
    eintragen und prüfen. pfad: ohne Rückfrage (Tests). Ergebnis: (Pfad oder None, erreichbar) oder None."""
    from PySide6.QtWidgets import QInputDialog

    from . import teilen
    db = fenster.db
    if pfad is None:
        alt = sb.ablage(db)
        pfad, ok = QInputDialog.getText(
            fenster, "Ablage am Server",
            "Ordner für Angebotsordner, Anfrage-Akten, Austausch und Updates, so wie ihn alle Arbeitsplätze im Netz "
            "erreichen (Freigabe des Ordners „Ablage“ im Server-Ordner, z. B. \\\\SERVER\\Rohrlaser-Ablage).\n"
            "Leer = keine Ablage (Dateien bleiben auf jedem Arbeitsplatz).", QLineEdit.Normal, alt)
        if not ok:
            return None
    try:
        erg = _sm().ablage_speichern(db, pfad)
    except (sb.ServerFehler, db_verbindung.DbFehler) as e:
        fenster.meldung(str(e))
        if not fenster.stumm:
            bausteine.warnen(fenster, "Ablage am Server", fehler_text(e))
        return None
    p, erreichbar = erg
    _, _, text = teilen.ablage_zustand(db)
    fenster.meldung(text)
    if not fenster.stumm:
        (QMessageBox.information if (p is None or erreichbar) else QMessageBox.warning)(
            fenster, "Ablage am Server", text + ("" if p is None or erreichbar else
                                                 "\n\nEingetragen ist der Pfad trotzdem; die anderen Arbeitsplätze "
                                                 "nutzen ihn, sobald er für sie erreichbar ist."))
    return erg


def sm_eigene(db):
    return _sm().eigene(db)


def live(fenster):
    """Live-Meldungen (Zeitwächter-Abschnitt „Server: Live-Meldungen“, P-01)."""
    from . import tempo
    with tempo.abschnitt("Server: Live-Meldungen", 0.05):
        return _live(fenster)


def _live(fenster):
    """Live-Meldungen anderer Arbeitsplätze verarbeiten: geänderte Angebote in der Liste und in hier nur angesehenen
    Angeboten neu laden, Reservierungswechsel sofort prüfen (statt erst beim nächsten Puls)."""
    z = getattr(fenster, "_server_zuhoerer", None)
    merk = fenster.__dict__.setdefault("_server_puls_merk", {})
    if z is None:
        return None
    m = z.abholen()
    if not (m["angebote"] or m["sperren"] or m["neu"]):
        if merk.get("liste_offen"):
            _liste_neu(fenster)
        return m
    belegt = fenster.__dict__.setdefault("_server_belegt", {})
    if m["sperren"] or m["neu"]:
        try:
            halte = sm_eigene(fenster.db)
        except db_verbindung.DbFehler:
            halte = None
        _reservierungen_pruefen(fenster, halte)     # auch eigene: übernommen → sofort nur Ansehen
    for aid in m["angebote"] | (set(fenster.offen) if m["neu"] else set()):
        seite = fenster.offen.get(aid)
        if seite is not None and aid in belegt and hasattr(seite, "neu_laden"):
            seite.neu_laden()       # nur angesehen: Stand des Kollegen zeigen
    _liste_neu(fenster)
    return m


def uebernehmen(fenster, angebot_id, fragen=True):
    """Bearbeitung eines Angebots vom Kollegen übernehmen (Rückfrage). Ergebnis: True = übernommen."""
    if not aktiv(fenster) or fenster.db.nur_lesen:
        return False
    sm = _sm()
    belegt = fenster.__dict__.setdefault("_server_belegt", {})
    wer = belegt.get(angebot_id)
    nr = (fenster.db.angebot(angebot_id) or {}).get("nummer") or ""
    if fragen and wer and not fenster.stumm and not bausteine.entscheiden(
            fenster, "Angebot übernehmen",
            f"{wer['kuerzel']} bearbeitet Angebot {nr} gerade am Arbeitsplatz {wer['platz']}.\n\nJetzt hier "
            f"übernehmen? {wer['kuerzel']} sieht es danach nur noch an; was dort schon eingegeben ist, bleibt "
            "gespeichert.", ja="Übernehmen", nein="Abbrechen"):
        return False
    try:
        sm.uebernehmen(fenster.db, sm.objekt_angebot(angebot_id), nr, erwartet=wer)
    except sm.SchonUebernommen as e:
        belegt[angebot_id] = e.inhaber
        seite = fenster.offen.get(angebot_id)
        if seite is not None and hasattr(seite, "neu_laden"):
            seite.neu_laden()
        fenster.meldung(f"Angebot {nr}: {e} Hier weiter nur zum Ansehen.", fehler=True)
        return False
    belegt.pop(angebot_id, None)
    seite = fenster.offen.get(angebot_id)
    if seite is not None and hasattr(seite, "neu_laden"):
        seite.neu_laden()
    fenster.meldung(f"Angebot {nr} übernommen – Sie bearbeiten es jetzt.")
    return True


def mehrplatz_beenden(fenster):
    """Programmende: Verlauf der offenen Angebote, Abmelden (alle Reservierungen frei), Zuhörer anhalten."""
    if not aktiv(fenster):
        return
    sm = _sm()
    db = fenster.db
    t = getattr(fenster, "_server_live", None)
    if t is not None:
        t.stop()
    z = getattr(fenster, "_server_zuhoerer", None)
    if z is not None:
        z.stoppen()
    f = fenster.__dict__.get("_server_puls_faden")
    if f is not None:
        f.stoppen()
    belegt = fenster.__dict__.setdefault("_server_belegt", {})
    verlauf_erfassen(db, [aid for aid in fenster.offen if aid not in belegt])
    try:
        sm.puls(db, ende=True)
    except db_verbindung.DbFehler:
        pass
    sm.protokollieren(db, sm.P_ABMELDEN, "")


def im_hintergrund(fenster, titel, arbeit):
    """arbeit(melden, fortschritt, abbruch) in einem eigenen Thread mit Fortschrittsfenster. Ergebnis: (Ergebnis,
    Fehlertext oder None)."""
    import threading
    import time

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QProgressDialog
    stand = dict(text="Vorbereiten …", fertig=0, gesamt=0, ende=False, ergebnis=None, fehler=None, abbruch=False)

    def melden(text):
        stand["text"] = str(text)

    def fortschritt(fertig, gesamt, text):
        stand.update(fertig=fertig, gesamt=gesamt)
        if text:
            stand["text"] = text

    def lauf():
        try:
            stand["ergebnis"] = arbeit(melden, fortschritt, lambda: stand["abbruch"])
        except Exception as e:      # noqa: BLE001 - Fehler im Fenster zeigen
            stand["fehler"] = fehler_text(e) if isinstance(e, sb.ServerFehler) else f"{type(e).__name__}: {e}"
        finally:
            stand["ende"] = True
    dlg = None
    if not fenster.stumm:
        dlg = QProgressDialog("Vorbereiten …", "Abbrechen", 0, 0, fenster)
        dlg.setWindowTitle(titel)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setMinimumWidth(520)
    t = threading.Thread(target=lauf, daemon=True)
    t.start()
    while not stand["ende"]:
        if dlg is not None:
            dlg.setMaximum(stand["gesamt"] or 0)
            if stand["gesamt"]:
                dlg.setValue(min(stand["fertig"], stand["gesamt"] - 1))
            dlg.setLabelText(stand["text"])
            if dlg.wasCanceled():
                stand["abbruch"] = True
        QApplication.processEvents()
        time.sleep(0.1)
    t.join()
    if dlg is not None:
        dlg.close()
    return stand["ergebnis"], stand["fehler"]


def lokal_uebertragen(fenster):
    """Daten und Sicherung → Datenbank → „Lokale Daten auf den Server übertragen …“ (Patrick 29.11.2026: über 200 Angebote per
    Knopf). Läuft in einem eigenen Thread mit Fortschritt; Abbrechen, solange der Server noch nicht übernimmt.
    Ergebnis: Bericht (dict) oder None."""
    from . import server_uebertragen as su
    titel = "Lokale Daten auf den Server übertragen"
    try:
        z = su.vorbereiten(fenster.db)
    except sb.ServerFehler as e:
        if not fenster.stumm:
            bausteine.warnen(fenster, titel, fehler_text(e))
        fenster.meldung(f"Übertragen nicht möglich: {fehler_text(e)}")
        return None
    frage = ("Alle lokalen Daten dieses PCs (aus der Zeit vor dem Serverbetrieb) werden auf den Server übertragen.\n\n"
             "• Ist der Server noch leer, kommt ALLES hinüber (Angebote, Kunden, Stammdaten, Einstellungen), danach "
             "Tabelle für Tabelle verglichen.\n"
             "• Stehen am Server schon Angebote, kommen die eigenen Angebote dieses PCs dazu (vorhandene ersetzt, neue "
             "angelegt; eine am Server schon vergebene Nummer wird nie überschrieben, sondern gemeldet).\n"
             "• Einstellungen dieses Arbeitsplatzes (Ordner, Ansicht …) bleiben die dieses Arbeitsplatzes.\n\n"
             "Der Server sichert vorher seinen Stand (Rückweg). Die lokalen Daten bleiben unverändert. Jetzt "
             "übertragen?")
    if not fenster.stumm and not bausteine.entscheiden(fenster, titel, frage, ja="Übertragen", nein="Abbrechen"):
        return None
    bericht, fehler = im_hintergrund(fenster, titel, lambda m, f, a: su.uebertragen(z, m, f, a))
    if fehler:
        fenster.meldung(f"Übertragen: {fehler}")
        if not fenster.stumm:
            bausteine.warnen(fenster, titel, fehler)
        return None
    text = su.bericht_text(bericht) + ordner_mitnehmen(fenster, bericht)
    fenster.meldung(f"{titel}: " + text.split("\n")[0])
    if not fenster.stumm:
        bausteine.mitteilen(fenster, titel, text)
    return bericht


def ordner_mitnehmen(fenster, bericht):
    """Nach dem Übertragen (Echttest 29.11.2026, Befund 10): die Angebotsordner der übertragenen Angebote aus der
    lokalen Ablage in die Ablage am Server kopieren (nichts überschrieben, lokal bleibt alles). Ergebnis: Zeile für
    den Bericht oder ""."""
    from . import angebotsordner, protokoll, teilen
    try:
        ziel = teilen.unterordner(fenster.db, teilen.ANGEBOTE, "teilen_ablage", anlegen=True)
        if ziel is None:
            return "\nAngebotsordner: Ablage am Server nicht erreichbar – sie kommen beim ersten Öffnen mit."
        nummern = None if bericht.get("art") == "alles" else [
            *bericht.get("neu", []), *bericht.get("ersetzt", []), *bericht.get("gleich", [])]
        o, d = angebotsordner.alle_mitnehmen(fenster.ablage_lokal(), ziel, nummern)
        bericht["ordner"] = dict(ordner=o, dateien=d, ziel=str(ziel))
        return f"\nAngebotsordner: {o} Ordner mit {d} Dateien in die Ablage am Server kopiert ({ziel})." if o else ""
    except OSError as e:
        protokoll.warnung(f"Angebotsordner nicht in die Ablage am Server kopiert: {e}")
        return f"\nAngebotsordner nicht kopiert ({e}); sie kommen beim ersten Öffnen eines Angebots mit."


def ist_entwickler(fenster):
    """Angemeldet mit dem Entwickler-Ausweis (Entwicklermodus)?"""
    a = getattr(fenster, "_anmeldung", None)
    s = getattr(a, "sitzung", None)
    return bool(s is not None and not getattr(s, "beendet", False) and getattr(s, "entwickler", False))


def server_aktualisieren(fenster, datei=None, eltern=None):
    """Serververwaltung → „Server aktualisieren …“ (Verwalter): nur aus einer Update-Datei (.rlupdate), die der
    Arbeitsplatz prüft und über die Ablage an den Server gibt; der Server prüft sie selbst noch einmal (01.12.2026).
    Ergebnis: Bericht (dict) oder None."""
    from . import update
    from . import server_fernupdate as fu
    eltern = eltern or fenster
    titel = "Server aktualisieren"
    if not datei:
        return update_datei_waehlen(fenster, eltern)
    try:
        z = fu.vorbereiten(fenster.db)
        ziel = fu.datei_pruefen(datei)
    except sb.ServerFehler as e:
        if not fenster.stumm:
            bausteine.warnen(eltern, titel, fehler_text(e))
        fenster.meldung(f"Server aktualisieren nicht möglich: {fehler_text(e)}")
        return None
    m = update.manifest_text(ziel)
    frage = (f"Server jetzt von Version {z['server_version']} auf {ziel.get('version')} aktualisieren?\n\n"
             f"Update-Datei: {Path(datei).name}\nSignatur: {m['signatur']}\nHerausgeber: {m['herausgeber'] or '–'}\n"
             f"Erstellt: {m['erstellt'] or m['datum'] or '–'}\nKomponente: {m['komponente']}\n"
             f"Update-ID: {m['update_id'] or '–'}\n\n"
             "Die Datei wird über die Ablage an den Server gegeben und dort noch einmal geprüft. Der Server sichert "
             "vorher seine Daten (mit Rücksicherungsprobe), tauscht die Programmdateien und startet den Server-Dienst "
             "neu. Verbundene Arbeitsplätze verlieren dabei kurz die Verbindung. Die Datenbank hebt danach wie gewohnt "
             "ein Verwalter beim Start der neuen Version. Es wird keine Internetverbindung aufgebaut.")
    if not fenster.stumm and not bausteine.entscheiden(eltern, titel, frage, ja="Update starten", nein="Abbrechen"):
        return None
    bericht, fehler = im_hintergrund(fenster, titel, lambda m_, f, a: fu.starten(z, datei, m_, f, a))
    if fehler:
        fenster.meldung(f"{titel}: {fehler}")
        if not fenster.stumm:
            bausteine.warnen(eltern, titel, fehler)
        return None
    text = fu.bericht_text(bericht)
    fenster.meldung(f"{titel}: " + text.split("\n")[0])
    if not fenster.stumm:
        bausteine.mitteilen(eltern, titel, text)
    return bericht


def update_datei_waehlen(fenster, eltern=None):
    """Update-Datei wählen (USB-Stick, interner Update-Ordner, Download-Ordner) und den Server damit aktualisieren."""
    db = getattr(fenster, "db", None)
    if getattr(db, "server", None) is not None and not db.server.verwalter:
        fenster.meldung("Den Server aktualisieren dürfen nur Verwalter.", fehler=True)
        return None
    if fenster.stumm:
        return None
    start = Path.home() / "Downloads"
    datei, _ = QFileDialog.getOpenFileName(eltern or fenster, "Update-Datei für den Server wählen",
                                           str(start if start.is_dir() else Path.home()),
                                           "Update-Datei (*.rlupdate)")
    if not datei:
        return None
    return server_aktualisieren(fenster, datei, eltern)
