"""Fenster des Server-Einrichtungs-Assistenten (server_assistent): Variante wählen (Standard, Benutzerdefiniert,
Erweitert, Update), Seiten mit Angaben je nach Variante, eine Seite Ausführen mit Fortschritt je Schritt,
„Wiederholen“ ab dem misslungenen Schritt, Ergebnis mit Zusammenfassung, Zugangsdatei und Fingerabdruck. Die Arbeit
macht server_assistent.ausfuehren in einem eigenen Faden, das Fenster bleibt dabei bedienbar."""
import logging
import os
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
                               QRadioButton, QSizePolicy, QSpinBox, QTextBrowser,
                               QVBoxLayout, QWidget, QWizard, QWizardPage)

from . import server_assistent as sa
from . import server_sicherung as ss
from . import stil
from . import bausteine

ZEICHEN = {"läuft": "◐", "gut": "✓", "Warnung": "!", "übersprungen": "–", "Fehler": "✗", "offen": "○", "erledigt": "✓"}
# Seiten: 0 Willkommen, 1 Variante, 2 Server, 3 Administrator, 4 Netzwerk, 5 Sicherung/Konto, 6 Zusammenfassung, 7 Lauf
SEITEN = {"standard": (0, 1, 2, 3, 5, 6, 7), "benutzerdefiniert": (0, 1, 2, 3, 4, 5, 6, 7),
          "erweitert": (0, 1, 2, 3, 4, 5, 6, 7), "update": (0, 1, 2, 5, 6, 7),
          "wiederherstellen": (0, 1, 2, 3, 8, 5, 6, 7)}       # 8 Sicherung (S8, nach dem Lauf angehängt)


def _hinweis(text):
    lb = QLabel(text)
    lb.setWordWrap(True)
    lb.setTextFormat(Qt.RichText)
    lb.setStyleSheet("color: palette(mid);")
    lb.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    lb.setMinimumWidth(420)
    return lb


def _ordner_zeile(feld, titel):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.addWidget(feld, 1)
    b = QPushButton("…")
    b.setFixedWidth(32)

    def waehlen():
        p = QFileDialog.getExistingDirectory(w, titel, feld.text())
        if p:
            feld.setText(os.path.normpath(p))
    b.clicked.connect(waehlen)
    h.addWidget(b)
    return w


MS_KONTO_HINWEIS = ("Microsoft-Konto (Anmeldung mit E-Mail-Adresse): das Passwort des Microsoft-Kontos eingeben, "
                    "nicht die PIN. Ist „nur Windows Hello-Anmeldung zulassen“ eingeschaltet, dies unter "
                    "Einstellungen → Konten → Anmeldeoptionen ausschalten und sich einmal mit dem Passwort anmelden. "
                    "Als Konto geht auch MicrosoftAccount\\&lt;E-Mail-Adresse&gt;.")


def seite_fuer_schritt(liste, nr):
    """Seite (Nummer) mit den Angaben, die Schritt nr (ab 1) braucht."""
    if not 1 <= int(nr or 0) <= len(liste):
        return 2
    sch = liste[nr - 1]
    b = (sch.befehl or [""])[0] if sch.befehl else ""
    if sch.art == "windows" and "SmbShare" in b or sch.art == "windows" and "Firewall" in b or b == "netz" \
            or sch.titel.startswith(("Freigabe", "Firewall", "Ablage")):
        return 4
    if b in ("aufgaben", "sicherungsziel", "sichern"):
        return 5
    if sch.art == "daten":
        return 3
    return 2


class KontoAbfrage(QDialog):
    """Vor „Wiederholen“ der Aufgabenplanung: Dienstkonto und Windows-Passwort neu eingeben (Echttest 29.11.2026:
    sonst lief die Wiederholung mit dem abgelehnten Passwort und brach sofort wieder ab)."""

    def __init__(self, konto, nur_angemeldet=False, fehler="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Dienstkonto für die Aufgabenplanung")
        form = QFormLayout(self)
        if fehler:
            lb = _hinweis(f"<b>Windows meldet:</b> {fehler}")
            form.addRow(lb)
        self.f_konto = QLineEdit(konto)
        form.addRow("Dienstkonto", self.f_konto)
        self.f_pw = QLineEdit()
        self.f_pw.setEchoMode(QLineEdit.Password)
        form.addRow("Windows-Passwort", self.f_pw)
        form.addRow("", _hinweis(MS_KONTO_HINWEIS))
        self.f_nurang = QCheckBox("Aufgaben nur bei Anmeldung (ohne Passwort, für Test- oder Einzelplatz)")
        self.f_nurang.setChecked(nur_angemeldet)
        self.f_nurang.toggled.connect(lambda an: self.f_pw.setEnabled(not an))
        self.f_pw.setEnabled(not nur_angemeldet)
        form.addRow(self.f_nurang)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        knoepfe.button(QDialogButtonBox.Ok).setText("Wiederholen")
        knoepfe.accepted.connect(self._ok)
        knoepfe.rejected.connect(self.reject)
        form.addRow(knoepfe)
        self.f_pw.setFocus()

    def _ok(self):
        if not self.f_konto.text().strip():
            bausteine.warnen(self, "Bitte prüfen", "Dienstkonto fehlt.")
            return
        if os.name == "nt" and not self.f_nurang.isChecked() and not self.f_pw.text():
            bausteine.warnen(self, "Bitte prüfen", "Bitte das Windows-Passwort eingeben (nicht die PIN).")
            return
        self.accept()


class Seite(QWizardPage):
    def __init__(self, titel, unter):
        super().__init__()
        self.setTitle(titel)
        self.setSubTitle(unter)
        self.form = QFormLayout(self)
        self.form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)


class Bote(QObject):
    zeile = Signal(str)
    stand = Signal(int, int, str, str)
    fertig = Signal(dict)


class Assistent(QWizard):
    def __init__(self, angaben=None):
        super().__init__()
        self.a = angaben or sa.vorschlag()
        self.ergebnis = None
        self.wieder_ab = 1          # nach „Angaben ändern“: ab diesem Schritt weitermachen
        self.setWindowTitle("NexTube Server einrichten")
        self.setWizardStyle(QWizard.ModernStyle)
        self.setOption(QWizard.NoBackButtonOnLastPage, True)
        self.setOption(QWizard.NoCancelButtonOnLastPage, True)
        self.setButtonText(QWizard.NextButton, "Weiter >")
        self.setButtonText(QWizard.BackButton, "< Zurück")
        self.setButtonText(QWizard.CancelButton, "Abbrechen")
        self.setButtonText(QWizard.FinishButton, "Fertig")
        self.resize(720, 560)
        a = self.a

        p = Seite("Willkommen", "Der Assistent richtet den zentralen Server auf diesem Rechner ein.")
        p.form.addRow(_hinweis(
            "Er erledigt in einem Durchgang, was im IT-Handbuch (Kapitel 3 bis 5) als Befehle steht: Datenbank mit "
            "Zertifikaten, erster Administrator, Firewall-Regel, Freigabe der Ablage, Aufgabenplanung (Start, "
            "Rechner-Dienst, Sicherung), zweites Sicherungsziel und die erste Sicherung mit Probe.<br><br>"
            "<b>Vorher</b>: als Dienstkonto angemeldet, Programm als Administrator gestartet, Laufwerk für den "
            "Server-Ordner vorhanden, feste IP und DNS-Name. Ein schon eingerichteter Server bleibt erhalten; der "
            "Assistent darf erneut laufen."))
        if not sa.ist_admin():
            p.form.addRow(_hinweis(f"<span style='color:{stil.ROT}'><b>Nicht als Administrator gestartet.</b> Bitte "
                                   "schließen und mit Rechtsklick → „Als Administrator ausführen“ neu starten."
                                   "</span>"))
        self.addPage(p)

        p = Seite("Art der Einrichtung", "Wie viel soll der Assistent fragen?")
        self.varianten = QButtonGroup(self)
        for i, (k, (titel, text)) in enumerate(sa.VARIANTEN.items()):
            r = QRadioButton(titel)
            r.setChecked(k == a.variante)
            self.varianten.addButton(r, i)
            p.form.addRow(r)
            p.form.addRow("", _hinweis(text))
        self.addPage(p)

        p = Seite("Server", "Wo die Daten liegen und wie der Server heißt.")
        self.f_ordner = QLineEdit(a.ordner)
        p.form.addRow("Server-Ordner", _ordner_zeile(self.f_ordner, "Server-Ordner wählen"))
        self.f_firma = QLineEdit(a.firma)
        self.f_firma.setPlaceholderText("z. B. Muster Rohrbearbeitung GmbH")
        p.form.addRow("Firmenname", self.f_firma)
        self.f_adressen = QLineEdit(" ".join(a.adressen))
        p.form.addRow("Name und IP", self.f_adressen)
        p.form.addRow("", _hinweis("DNS-Name und feste IP des Servers, mit Leerzeichen getrennt. Sie stehen im "
                                   "Zertifikat; die Arbeitsplätze verbinden sich darüber."))
        self.f_port = QSpinBox()
        self.f_port.setRange(1, 65535)
        self.f_port.setValue(int(a.port))
        p.form.addRow("Port", self.f_port)
        self.s_server = p
        self.addPage(p)

        p = Seite("Erster Administrator", "Mit diesem Zugang legt der Verwalter später die Mitarbeiter an.")
        self.f_admin = QLineEdit(a.admin)
        self.f_admin.setPlaceholderText("Kürzel, z. B. PB")
        self.f_admin.setMaxLength(8)
        p.form.addRow("Kürzel", self.f_admin)
        self.f_pw1 = QLineEdit()
        self.f_pw1.setEchoMode(QLineEdit.Password)
        self.f_pw2 = QLineEdit()
        self.f_pw2.setEchoMode(QLineEdit.Password)
        p.form.addRow("Passwort", self.f_pw1)
        p.form.addRow("Noch einmal", self.f_pw2)
        p.form.addRow("", _hinweis("Mindestens 8 Zeichen. Weitere Mitarbeiter danach im Programm unter "
                                   "Einstellungen → Benutzer und Rollen."))
        self.addPage(p)

        p = Seite("Netzwerk", "Firewall und Freigabe der gemeinsamen Dateien (Ablage).")
        self.f_fw = QCheckBox("Firewall-Regel für die Datenbank anlegen")
        self.f_fw.setChecked(a.firewall)
        p.form.addRow(self.f_fw)
        self.f_fwq = QLineEdit(a.firewall_quelle)
        p.form.addRow("Erlaubt aus", self.f_fwq)
        p.form.addRow("", _hinweis("LocalSubnet = eigenes Subnetz, oder z. B. 192.168.1.0/24."))
        self.f_fg = QCheckBox("Ablage im Netz freigeben (SMB) und Rechte setzen")
        self.f_fg.setChecked(a.freigabe)
        p.form.addRow(self.f_fg)
        self.f_fgn = QLineEdit(a.freigabe_name)
        p.form.addRow("Name der Freigabe", self.f_fgn)
        self.f_gruppe = QLineEdit(a.gruppe)
        p.form.addRow("Gruppe (Ändern)", self.f_gruppe)
        p.form.addRow("", _hinweis("Windows-Gruppe der Mitarbeiter, z. B. FIRMA\\GG-Rohrlaser-Benutzer. Das "
                                   "Dienstkonto bekommt Vollzugriff."))
        self.f_dienst = QCheckBox("Datenbank als Windows-Dienst (Neustart nach Absturz)")
        self.f_dienst.setChecked(a.dienst)
        p.form.addRow(self.f_dienst)
        self.f_suche = QCheckBox("Arbeitsplätze finden den Server im Netz (UDP-Antwort)")
        self.f_suche.setChecked(a.suche)
        p.form.addRow(self.f_suche)
        self.addPage(p)

        p = Seite("Sicherung und Dienstkonto", "Zeiten, zweites Ziel und das Konto der geplanten Aufgaben.")
        self.f_zeiten = QLineEdit(a.uhrzeiten)
        p.form.addRow("Sicherung um", self.f_zeiten)
        self.f_nas = QLineEdit(a.nas)
        self.f_nas.setPlaceholderText("\\\\NAS\\Backup\\Rohrlaser (empfohlen)")
        p.form.addRow("Zweites Ziel", _ordner_zeile(self.f_nas, "Zweites Sicherungsziel wählen"))
        p.form.addRow("", _hinweis("Jede gute Sicherung samt Ablage wird dorthin kopiert und per SHA-256 geprüft. "
                                   "Leer lassen, wenn die IT selbst kopiert."))
        self.f_konto = QLineEdit(a.konto)
        p.form.addRow("Dienstkonto", self.f_konto)
        self.f_kpw = QLineEdit()
        self.f_kpw.setEchoMode(QLineEdit.Password)
        p.form.addRow("Windows-Passwort", self.f_kpw)
        p.form.addRow("", _hinweis("Die Aufgaben laufen damit auch ohne Anmeldung. Das Passwort wird nur an die "
                                   "Windows-Aufgabenplanung übergeben, nirgends gespeichert."))
        p.form.addRow("", _hinweis(MS_KONTO_HINWEIS))
        self.f_nurang = QCheckBox("Aufgaben nur bei Anmeldung (ohne Passwort, für Test- oder Einzelplatz)")
        self.f_nurang.setChecked(a.nur_angemeldet)
        self.f_nurang.toggled.connect(lambda an: self.f_kpw.setEnabled(not an))
        p.form.addRow(self.f_nurang)
        self.f_erste = QCheckBox("Gleich die erste Sicherung mit Probe machen")
        self.f_erste.setChecked(a.erste_sicherung)
        p.form.addRow(self.f_erste)
        self.addPage(p)

        self.s_zus = Seite("Zusammenfassung", "Mit „Einrichten“ geht es los. Das dauert einige Minuten.")
        self.zus = QTextBrowser()
        self.zus.setFrameShape(QTextBrowser.NoFrame)
        self.zus.setStyleSheet("background: transparent;")
        self.s_zus.form.addRow(self.zus)
        self.s_zus.setButtonText(QWizard.NextButton, "Einrichten")
        self.addPage(self.s_zus)

        self.s_lauf = LaufSeite(self)
        self.addPage(self.s_lauf)

        p = Seite("Aus der Sicherung", "Woher die Daten kommen (Variante Server wiederherstellen).")
        self.f_quelle = QLineEdit(a.quelle)
        self.f_quelle.setPlaceholderText("\\\\NAS\\Backup\\Rohrlaser (zweites Sicherungsziel)")
        p.form.addRow("Sicherungsordner", _ordner_zeile(self.f_quelle, "Sicherungsordner wählen"))
        self.f_skw = QLineEdit()
        self.f_skw.setEchoMode(QLineEdit.Password)
        p.form.addRow("Sicherungskennwort", self.f_skw)
        self.f_zp = QLineEdit(a.zeitpunkt)
        self.f_zp.setPlaceholderText("leer = neueste Sicherung, sonst z. B. 2026-12-30 11:55")
        p.form.addRow("Zeitpunkt", self.f_zp)
        self.f_zert = QCheckBox("Zertifikate und Zugangsdatei aus der Sicherung übernehmen (empfohlen)")
        self.f_zert.setChecked(a.zertifikat)
        p.form.addRow(self.f_zert)
        self.f_quelle_text = _hinweis("")
        p.form.addRow("", self.f_quelle_text)
        p.form.addRow("", _hinweis("Das Kennwort ist das Sicherungskennwort des alten Servers (Notfallkarte). Mit den "
                                   "Zertifikaten aus der Sicherung verbinden sich alle Arbeitsplätze ohne neue "
                                   "Zugangsdatei; Name und IP des neuen Rechners müssen dann wie beim alten sein. "
                                   "Der Zeitpunkt braucht Basissicherung und WAL-Archiv im Sicherungsordner. "
                                   "Administrator: Kürzel des Verwalters, das Passwort gilt ab jetzt."))
        self.f_quelle.editingFinished.connect(self._quelle_zeigen)
        self.f_zp.editingFinished.connect(self._quelle_zeigen)
        self.s_quelle = p
        self.addPage(p)
        self.currentIdChanged.connect(self._seite)

    def variante(self):
        return list(sa.VARIANTEN)[max(0, self.varianten.checkedId())]

    def nextId(self):
        folge = SEITEN[self.variante()]
        i = self.currentId()
        if i in folge and folge.index(i) + 1 < len(folge):
            return folge[folge.index(i) + 1]
        return -1 if i == 7 else super().nextId()

    def angaben(self):
        a = self.a
        a.variante = self.variante()
        erweitert = a.variante == "erweitert"
        self.f_port.setEnabled(erweitert or a.variante == "update")
        self.f_dienst.setVisible(erweitert)
        self.f_suche.setVisible(erweitert)
        a.ordner = self.f_ordner.text().strip()
        a.firma = self.f_firma.text().strip()
        a.adressen = self.f_adressen.text().replace(",", " ").split()
        a.port = self.f_port.value()
        a.admin = self.f_admin.text().strip().upper()
        a.admin_passwort = self.f_pw1.text()
        a.firewall = self.f_fw.isChecked()
        a.firewall_quelle = self.f_fwq.text().strip() or "LocalSubnet"
        a.freigabe = self.f_fg.isChecked()
        a.freigabe_name = self.f_fgn.text().strip()
        a.gruppe = self.f_gruppe.text().strip()
        a.uhrzeiten = self.f_zeiten.text().strip()
        a.nas = self.f_nas.text().strip()
        a.konto = self.f_konto.text().strip()
        a.konto_passwort = self.f_kpw.text()
        a.nur_angemeldet = self.f_nurang.isChecked()
        a.erste_sicherung = self.f_erste.isChecked()
        a.dienst, a.suche = self.f_dienst.isChecked(), self.f_suche.isChecked()
        a.quelle = self.f_quelle.text().strip()
        a.sicherungs_kennwort = self.f_skw.text()
        a.zeitpunkt = self.f_zp.text().strip()
        a.zertifikat = self.f_zert.isChecked()
        if a.variante in ("standard", "wiederherstellen"):
            variante = a.variante
            a.variante = "standard"         # Wiederherstellen: Netz und Sicherung wie empfohlen
            sa.variante_anwenden(a)
            a.variante = variante
            a.erste_sicherung = variante == "standard"
        return a

    def _quelle_zeigen(self):
        from . import server_wiederherstellen as swh
        q = self.f_quelle.text().strip()
        self.f_quelle_text.setText(swh.text(swh.pruefen(q, self.f_zp.text().strip() or None)).replace("\n", "<br>")
                                   if q else "")

    def validateCurrentPage(self):
        if self.currentPage() is self.s_zus:
            return True
        a = self.angaben()
        idx = self.currentId()
        fehler = []
        if idx == 3 and self.f_pw1.text() != self.f_pw2.text():
            fehler.append("Die beiden Passwörter sind verschieden.")
        alle = sa.pruefen(a)
        felder = {2: ("Server-Ordner", "Firmenname", "Adresse", "Mindestens eine", "Port"),
                  3: ("Administrator",), 4: ("Name der Freigabe",),
                  5: ("Zweites Sicherungsziel", "Sicherungszeiten", "Windows-Passwort"),
                  8: ("Sicherungsordner", "Zeitpunkt", "Sicherungskennwort", "In ", "Für ", "Im Sicherungsordner",
                      "Server-Ordner: unter")}.get(idx, ())
        fehler += [f for f in alle if f.startswith(felder)] if felder else []
        if fehler:
            bausteine.warnen(self, "Bitte prüfen", "\n".join(fehler))
            return False
        return True

    def _seite(self, idx):
        if self.page(idx) is self.s_zus:
            a = self.angaben()
            zeilen = "".join(f"<li>{s.titel}</li>" for s in sa.schritte(a))
            self.zus.setText(
                f"Variante <b>{sa.VARIANTEN[a.variante][0]}</b><br>"
                f"<b>{a.firma}</b>, Server-Ordner <b>{a.ordner}</b>, Port {a.port}, Adressen "
                f"{', '.join(a.adressen)}<br>Administrator <b>{a.admin}</b>, Dienstkonto {a.konto}<br>"
                f"Ablage für die Arbeitsplätze: {sa.ablage_unc(a) if a.freigabe or a.ablage_pfad else '–'}<br>"
                f"Sicherung um {a.uhrzeiten}, zweites Ziel: {a.nas or '–'}<br><br>Schritte:<ol>{zeilen}</ol>")
        elif self.page(idx) is self.s_lauf:
            ab, self.wieder_ab = self.wieder_ab, 1
            if ab > 1:
                self.s_lauf.log.appendPlainText(f"\n--- Mit geänderten Angaben weiter ab Schritt {ab} ---")
            self.s_lauf.los(self.angaben(), ab=ab)

    def angaben_aendern(self, nr):
        """Nach einem Fehler (Patrick 29.11.2026): zurück auf die Seite mit den Angaben zu Schritt nr; mit „Weiter“
        bis „Einrichten“ geht es danach ab genau diesem Schritt weiter, die fertigen davor bleiben."""
        ziel = seite_fuer_schritt(sa.schritte(self.angaben()), nr)
        self.wieder_ab = max(1, int(nr or 1))
        while self.currentId() > ziel and self.currentId() > 0:
            vorher = self.currentId()
            self.back()
            if self.currentId() == vorher:
                break


class LaufSeite(QWizardPage):
    def __init__(self, wiz):
        super().__init__()
        self.wiz = wiz
        self.fertig_ = False
        self.setTitle("Einrichtung läuft")
        self.setSubTitle("Bitte warten, bis alle Schritte einen Haken haben.")
        v = QVBoxLayout(self)
        self.liste = QListWidget()
        v.addWidget(self.liste, 2)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QFont("Consolas", 9))
        v.addWidget(self.log, 3)
        self.ergebnis = QLabel()
        self.ergebnis.setWordWrap(True)
        self.ergebnis.setTextFormat(Qt.RichText)
        self.ergebnis.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.ergebnis)
        h = QHBoxLayout()
        self.b_wieder = QPushButton("Wiederholen")
        self.b_wieder.setVisible(False)
        self.b_wieder.clicked.connect(lambda: self.wiederholen())
        h.addWidget(self.b_wieder)
        self.b_aendern = QPushButton("Angaben ändern …")
        self.b_aendern.setToolTip("Zurück zu den Angaben dieses Schritts; danach geht es ab genau diesem Schritt weiter")
        self.b_aendern.setVisible(False)
        self.b_aendern.clicked.connect(lambda: self.wiz.angaben_aendern((self.wiz.ergebnis or {}).get("fehler_nr")))
        h.addWidget(self.b_aendern)
        self.b_ordner = QPushButton("Server-Ordner öffnen")
        self.b_handbuch = QPushButton("IT-Handbuch öffnen")
        for b in (self.b_ordner, self.b_handbuch):
            b.setEnabled(False)
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        self.b_ordner.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.wiz.a.ordner)))
        self.b_handbuch.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(handbuch()))))
        self.bote = Bote()
        self.bote.zeile.connect(self.log.appendPlainText)
        self.bote.stand.connect(self._stand)
        self.bote.fertig.connect(self._fertig)

    def isComplete(self):
        return self.fertig_

    def los(self, a, ab=1, faden=True):
        self.fertig_ = False
        self.b_wieder.setVisible(False)
        self.b_aendern.setVisible(False)
        self.completeChanged.emit()
        if ab == 1:
            self.liste.clear()
            for s in sa.schritte(a):
                self.liste.addItem(QListWidgetItem(f"{ZEICHEN['offen']}  {s.titel}"))
        if faden:
            threading.Thread(target=self._arbeiten, args=(a, ab), daemon=True).start()
        else:
            self._arbeiten(a, ab)

    def wiederholen(self, faden=True):
        """Nach einem Fehler: ab dem misslungenen Schritt weitermachen (die Angaben bleiben)."""
        nr = (self.wiz.ergebnis or {}).get("fehler_nr") or 1
        a = self.wiz.angaben()
        if sa.braucht_konto_passwort(a, nr) and not self.konto_neu(a):
            return
        self.setTitle(f"Wiederholen ab Schritt {nr}")
        self.log.appendPlainText(f"\n--- Wiederholen ab Schritt {nr} ---")
        self.los(self.wiz.angaben(), ab=nr, faden=faden)

    def konto_neu(self, a):
        """Konto und Passwort neu abfragen und in die Seite „Dienstkonto“ übernehmen. False = abgebrochen."""
        fehler = next((x["meldung"] for x in (self.wiz.ergebnis or {}).get("schritte") or []
                       if x["zustand"] == "Fehler"), "")
        d = KontoAbfrage(a.konto or ss.konto_vorgabe(), a.nur_angemeldet, fehler, self)
        if d.exec() != QDialog.Accepted:
            return False
        self.wiz.f_konto.setText(d.f_konto.text().strip())
        self.wiz.f_kpw.setText(d.f_pw.text())
        self.wiz.f_nurang.setChecked(d.f_nurang.isChecked())
        return True

    def _arbeiten(self, a, ab=1):
        try:
            erg = sa.ausfuehren(a, melden=self.bote.zeile.emit, fortschritt=self.bote.stand.emit, ab=ab)
        except Exception as e:      # noqa: BLE001
            erg = dict(gut=False, warnungen=[str(e)], protokoll=None)
        self.bote.fertig.emit(erg)

    def _stand(self, nr, anzahl, titel, zustand):
        it = self.liste.item(nr - 1)
        if it:
            it.setText(f"{ZEICHEN.get(zustand, '?')}  {titel}" + ("" if zustand in ("gut", "läuft") else
                                                                    f"  ({zustand})"))
            self.liste.scrollToItem(it)

    def _fertig(self, erg):
        self.wiz.ergebnis = erg
        self.fertig_ = True
        self.b_ordner.setEnabled(True)
        self.b_handbuch.setEnabled(handbuch().exists())
        if erg.get("gut"):
            self.setTitle("Server eingerichtet")
            self.setSubTitle("Der Server läuft und startet nach jedem Neustart von selbst.")
            warn = "".join(f"<li>{w}</li>" for w in erg.get("warnungen") or [])
            gut_ = sum(1 for x in erg.get("schritte") or [] if x["zustand"] in ("gut", "erledigt"))
            self.ergebnis.setText(
                f"<b>Zusammenfassung:</b> {gut_} von {len(erg.get('schritte') or [])} Schritten gut"
                + (f", {len(erg.get('warnungen') or [])} mit Hinweis" if warn else "") + "<br>"
                f"<b>Zugangsdatei für die Arbeitsplätze:</b> {erg['zugang']}<br>"
                f"<b>Fingerabdruck</b> (in der IT-Dokumentation notieren): <tt>{erg['fingerabdruck']}</tt><br>"
                f"Ablage: {erg['ablage']}<br>Protokoll: {erg.get('protokoll') or '–'}"
                + (f"<br><span style='color:{stil.ORANGE}'><b>Bitte von Hand nachholen:</b><ul>{warn}</ul></span>"
                   if warn else "")
                + "<br>Nächste Schritte: Server-Lizenz im Programm aktivieren, Mitarbeiter anlegen, Arbeitsplätze "
                  "verbinden (IT-Handbuch Kapitel 6).")
        else:
            nr = erg.get("fehler_nr")
            self.setTitle(f"Abgebrochen bei Schritt {nr}" if nr else "Einrichtung abgebrochen")
            self.setSubTitle("Fertige Schritte bleiben erhalten. Fehler beheben, dann „Wiederholen“, oder „Angaben "
                             "ändern …“ und mit „Weiter“ ab diesem Schritt fortsetzen.")
            fehler = next((x for x in erg.get("schritte") or [] if x["zustand"] == "Fehler"), None)
            self.ergebnis.setText(f"<span style='color:{stil.ROT}'><b>{fehler['titel'] if fehler else ''}</b>: "
                                  f"{fehler['meldung'] if fehler else ''}<br>Details stehen oben und im Protokoll "
                                  f"{erg.get('protokoll') or ''}.</span>")
            self.b_wieder.setVisible(bool(nr))
            self.b_aendern.setVisible(bool(nr))
            self.b_wieder.setText(f"Wiederholen ab Schritt {nr}" if nr else "Wiederholen")
        self.completeChanged.emit()


def handbuch():
    import sys
    basis = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parents[2] / "anleitung"
    return basis / "IT-Handbuch_Server.pdf"


def starten():
    import sys
    app = QApplication.instance() or QApplication(sys.argv[:1])
    try:
        from . import marke
        app.setWindowIcon(marke.icon())
    except Exception:       # noqa: BLE001 - ohne Symbol geht es auch
        logging.getLogger(__name__).debug("Server-Assistent: Fenstersymbol nicht gesetzt", exc_info=True)
    w = Assistent()
    w.show()
    app.exec()
    return 0 if (w.ergebnis or {}).get("gut") else 1
