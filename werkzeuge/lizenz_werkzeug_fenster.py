"""Fenster des Lizenz-Werkzeugs (nur bei Patrick): Schlüssel erzeugen, Lizenz ausstellen, Entwickler-Ausweis, Register mit Status und
Erinnerung, verlängern, Kundenübersicht, sperren und Sperrliste hochladen.

Start: Doppelklick auf Lizenz-Werkzeug.exe bzw. python werkzeuge/lizenz_werkzeug.py ohne Befehl. Die Logik steht
in lizenz_werkzeug.py; hier nur die Bedienung. Fehler meldet die Logik als SystemExit mit Text.
"""
import datetime
import sys
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

import lizenz_werkzeug as wz
from rohrlaser import lizenz
from rl_auslastung import lizenzen

# Benutzer- und Testlizenzen nur noch als Lizenz 2.0 (Knopf „Lizenzen 2.0 …“), E6a Zugangssystem Paket E
ARTEN = (("Admin (unbefristet)", "admin"),
         ("Hauptadmin (ohne Rechner-ID, alle eigenen Rechner, Passwort beim Start)", "hauptadmin"),
         ("Nur Auslastung (Platz ohne Kalkulation)", lizenzen.ART))
# Spalten der Tabelle: Registerfelder plus der berechnete Status
ANZEIGE = (("lizenz_id", "Lizenz-ID"), ("art", "Art"), ("inhaber", "Inhaber"), ("firma", "Firma"),
           ("rechner", "Rechner"), ("ausgestellt", "Ausgestellt"), ("gueltig_bis", "Gültig bis"),
           ("status", "Status"), ("gesperrt", "Gesperrt"), ("datei", "Datei"))
FARBE = dict(abgelaufen="#FDE2E1", laeuft_ab="#FEF3C7", gesperrt="#E5E7EB")


FARBE_DUNKEL = dict(abgelaufen="#4A1F1D", laeuft_ab="#47380F", gesperrt="#353A42", ersetzt="#2C3138")
STATUS_ZEICHEN = dict(abgelaufen="✕", laeuft_ab="!", gesperrt="⊘")
ZEILEN_KNOEPFE = 3          # Aktionen auf markierte Zeilen: so viele sichtbar, der Rest unter „Weitere Aktionen“


def dunkel():
    """Ist das wirksame Farbschema dunkel (Theme Dunkel/Hoher Kontrast oder Windows dunkel ohne Stylesheet)?"""
    app = QApplication.instance()
    return bool(app) and app.palette().base().color().lightness() < 128


def zeilenfarbe(status, farben=None):
    """(Fläche, Schrift) für eine markierte Registerzeile oder None. Hell: die bisherigen Flächen (FARBE); dunkel:
    gedeckte Flächen mit heller Schrift. Die Schrift wird immer gesetzt, sonst stand im Windows-Dunkelmodus weiße
    Schrift auf Hellrot/Hellgelb (Foto Patrick 29.11.2026)."""
    farben = farben or FARBE
    if status not in farben:
        return None
    flaeche = QColor((FARBE_DUNKEL if dunkel() else farben)[status])
    from rohrlaser import stil
    return flaeche, stil.schrift_auf(flaeche)


def aussehen(app, thema="Wie Windows"):
    """Design des Programms (Designsystem „Klar“) auch im Lizenz-Werkzeug: Theme wie Windows (hell/dunkel), Karten,
    Hauptknopf blau, Hinweisband, Dialog-Rahmen B. Ergebnis: wirksames Theme."""
    from rohrlaser import dialog_rahmen, stil
    app.setStyle("Fusion")
    wirksam = stil.anwenden(app, thema)
    app.setStyleSheet(stil.stylesheet(wirksam))
    dialog_rahmen.einrichten(app)
    return wirksam


class Fenster(QWidget):
    def __init__(self, ordner):
        super().__init__()
        from rohrlaser import bausteine
        from rohrlaser.dialog_rahmen import weitere_knopf
        self.ordner = Path(ordner)
        self.setWindowTitle("Lizenz-Werkzeug – Rohrlaser Angebotskalkulation")
        self.resize(1120, 780)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(10)
        # Kopf: Titel, Lizenzordner und Schlüssel; rechts die Werkzeuge
        knoepfe = []
        for text, ziel in (("Ordner öffnen", self.ordner_oeffnen), ("Schlüssel erzeugen …", self.schluessel),
                           ("Update-Schlüssel …", self.update_schluessel),
                           ("Entwickler-Ausweis …", self.entwickler_ausweis),
                           ("Lizenzen 2.0 (Lizenzschlüssel) …", self.lizenzen2)):
            b = bausteine.knopf(text, klick=ziel)
            knoepfe.append(b)
            if text.startswith("Schlüssel"):
                self.schluessel_knopf = b
        kopf = bausteine.seitenkopf("Lizenz-Werkzeug", "", knoepfe)
        self.ordner_text = kopf.untertitel
        self.ordner_text.show()
        self.ordner_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(kopf)
        # Erinnerung: Lizenzen, die bald ablaufen oder abgelaufen sind (ohne Nachfolger). Hinweisband wie im Programm
        # statt fester Farben (heller Text auf Orange war im Windows-Dunkelmodus unlesbar)
        self.erinnerung_band = bausteine.hinweisband("", "warnung")
        self.erinnerung = self.erinnerung_band.text
        lay.addWidget(self.erinnerung_band)
        # Ausstellen
        box = bausteine.karte("Lizenz ausstellen")
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.art = QComboBox()
        for text, wert in ARTEN:
            self.art.addItem(text, wert)
        self.art.currentIndexChanged.connect(self.art_gewechselt)
        self.inhaber = QLineEdit()
        self.firma = QLineEdit()
        self.bis = QDateEdit()
        self.bis.setCalendarPopup(True)
        self.bis.setDisplayFormat("dd.MM.yyyy")
        self.bis.setMinimumWidth(140)
        self.rechner = QPlainTextEdit()
        self.rechner.setPlaceholderText("Rechner-IDs, eine je Zeile (RL-XXXX-XXXX-XXXX-XXXX, aus Hilfe → Lizenz …)")
        self.rechner.setFixedHeight(64)
        self.beliebig = QCheckBox("beliebiger Rechner (portabel an mehreren PCs)")
        self.beliebig.toggled.connect(lambda an: self.rechner.setEnabled(not an))
        self.hinweis = QLineEdit()
        self.hinweis.setPlaceholderText("optional, steht in der Lizenz")
        self.bis_text = QLabel()
        self.bis_text.setObjectName("nebentext")
        namen = QHBoxLayout()               # Inhaber und Firma nebeneinander, Gültig bis kompakt mit Erklärung
        namen.addWidget(self.inhaber, 1)
        firma_text = QLabel("Firma:")
        namen.addSpacing(12)
        namen.addWidget(firma_text)
        namen.addSpacing(4)
        namen.addWidget(self.firma, 1)
        bis_zeile = QHBoxLayout()
        bis_zeile.addWidget(self.bis)
        bis_zeile.addWidget(self.bis_text, 1)
        erstellen = bausteine.knopf("Lizenz erstellen …", haupt=True, klick=self.erstellen)
        self.erstellen_knopf = erstellen
        fuss = QHBoxLayout()
        fuss.addWidget(self.beliebig)
        fuss.addStretch(1)
        fuss.addWidget(erstellen)
        form.addRow("Art:", self.art)
        form.addRow("Inhaber:", namen)
        form.addRow("Gültig bis:", bis_zeile)
        form.addRow("Rechner:", self.rechner)
        form.addRow("Hinweis:", self.hinweis)
        form.addRow("", fuss)
        box.inhalt.addLayout(form)
        lay.addWidget(box)
        # Register: Suche und Aktionen über der Tabelle (wie Dialog-Rahmen B), höchstens drei sichtbar
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Suchen: Firma, Inhaber, Lizenz-ID oder Rechner-ID")
        self.filter.setClearButtonEnabled(True)
        self.filter.setMinimumWidth(320)
        self.filter.textChanged.connect(self.filtern)
        box = bausteine.karte("Ausgestellte Lizenzen", rechts=[self.filter])
        self.register_titel = box.titel
        zeile = QHBoxLayout()
        zeile.setSpacing(6)
        aktionen = []
        for text, ziel in (("Verlängern …", self.verlaengern), ("Notfallcode …", self.notfall),
                           ("Kunden …", self.kunden_zeigen), ("Lizenzdatei prüfen …", self.pruefen),
                           ("Sperrliste hochladen …", self.hochladen), ("Markierte sperren …", self.sperren)):
            b = bausteine.knopf(text, klick=ziel)
            zeile.addWidget(b)
            aktionen.append(b)
        self.weitere = weitere_knopf(aktionen[ZEILEN_KNOEPFE:], self)
        zeile.addWidget(self.weitere)
        zeile.addStretch(1)
        hinweis = QLabel("Zeilen markieren, dann Aktion wählen")
        hinweis.setObjectName("nebentext")
        zeile.addWidget(hinweis)
        zeile.addWidget(bausteine.knopf("Aktualisieren", klick=self.neu_laden))
        box.inhalt.addLayout(zeile)
        self.tabelle = QTableWidget(0, len(ANZEIGE))
        self.tabelle.setHorizontalHeaderLabels([t for _, t in ANZEIGE])
        self.tabelle.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabelle.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabelle.setAlternatingRowColors(True)
        self.tabelle.setWordWrap(False)
        self.tabelle.setTextElideMode(Qt.ElideMiddle)
        self.tabelle.verticalHeader().hide()
        kopf_t = self.tabelle.horizontalHeader()
        kopf_t.setSectionResizeMode(QHeaderView.Interactive)
        kopf_t.setStretchLastSection(True)
        box.inhalt.addWidget(self.tabelle, 1)
        lay.addWidget(box, 1)
        self.art_gewechselt()
        self.neu_laden()
        self.inhaber.setFocus()

    # ---------------------------------------------------------------- Hilfen
    def passwort(self, titel="Passwort des privaten Schlüssels"):
        pw, ok = QInputDialog.getText(self, titel, "Passwort:", QLineEdit.Password)
        return pw.encode("utf-8") if ok and pw else None

    def admin_passwort(self, titel="Admin-Passwort für das Programm"):
        """Neues Admin-Passwort zweimal abfragen (mindestens ADMIN_PASSWORT_MIN Zeichen). Ergebnis: Text oder None."""
        wo = ("verschlüsselt den Admin-Schlüssel, steht weder als Text noch als Hash in der Datei"
              if "Hauptadmin" in titel else "kommt als Hash in die Lizenz")
        pw, ok = QInputDialog.getText(self, titel, f"Admin-Passwort (mindestens {wz.ADMIN_PASSWORT_MIN} Zeichen, "
                                      f"{wo}):", QLineEdit.Password)
        if not ok:
            return None
        fehler = wz.admin_passwort_pruefen(pw)
        if fehler:
            self.fehler(fehler)
            return None
        noch, ok = QInputDialog.getText(self, titel, "Admin-Passwort wiederholen:", QLineEdit.Password)
        if not ok:
            return None
        if noch != pw:
            self.fehler("Die Admin-Passwörter stimmen nicht überein.")
            return None
        return pw

    def fehler(self, e):
        QMessageBox.warning(self, "Lizenz-Werkzeug", str(e))

    def schluessel_da(self):
        try:
            return wz.aktueller_schluessel(self.ordner)
        except SystemExit:
            return None

    def neu_laden(self):
        sid = self.schluessel_da()
        self.ordner_text.setText(f"Lizenzordner: {self.ordner} · Schlüssel: "
                                 + (f"<b>{sid}</b> vorhanden" if sid else "<b>noch keiner – zuerst „Schlüssel "
                                                                          "erzeugen …“</b>"))
        self.schluessel_knopf.setEnabled(not sid)
        self.schluessel_knopf.setVisible(not sid)     # nur nötig, solange es keinen Schlüssel gibt
        alle = wz.register_lesen(self.ordner)
        zeilen = sorted(alle, key=lambda z: z["gueltig_bis"])
        self.tabelle.setRowCount(len(zeilen))
        for i, z in enumerate(zeilen):
            st, _ = wz.status(z)
            farbe = zeilenfarbe(st)
            if st in ("abgelaufen", "laeuft_ab") and wz.hat_nachfolger(z, alle):
                farbe = None            # schon verlängert
            for j, (s, _) in enumerate(ANZEIGE):
                item = QTableWidgetItem(wz.status_text(z) if s == "status" else z.get(s) or "")
                if s == "status" and farbe and STATUS_ZEICHEN.get(st):
                    item.setText(f"{STATUS_ZEICHEN[st]} {item.text()}")   # Status nie nur an der Farbe
                if s in ("rechner", "datei") and item.text():
                    item.setToolTip(item.text().replace(" ", "\n"))
                if farbe:
                    item.setBackground(farbe[0])
                    item.setForeground(farbe[1])
                self.tabelle.setItem(i, j, item)
        self.register_titel.setText(f"Ausgestellte Lizenzen ({len(zeilen)}, lizenzen.csv)")
        self.spalten_anpassen()
        faellig = wz.faellig(alle)
        self.erinnerung_band.setVisible(bool(faellig))
        self.erinnerung.setVisible(bool(faellig))
        if faellig:
            self.erinnerung.setText(
                f"<b>Erinnerung:</b> {len(faellig)} Lizenz{'en' if len(faellig) != 1 else ''} "
                f"{'laufen' if len(faellig) != 1 else 'läuft'} in den nächsten {wz.ERINNERUNG_TAGE} Tagen ab oder "
                f"{'sind' if len(faellig) != 1 else 'ist'} abgelaufen: "
                + ", ".join(f"{z['lizenz_id']} {wz._kunde(z)} ({wz.status_text(z)})" for z, _, _ in faellig)
                + ". Markieren und <i>Verlängern …</i>.")
        self.filtern()

    def spalten_anpassen(self):
        """Spalten nach Inhalt, lange Spalten (Rechner, Datei) begrenzt und in der Mitte gekürzt (Tooltip zeigt
        alles): die ganze Tabelle passt ohne Querscrollen ins Fenster. Breiten bleiben von Hand änderbar."""
        self.tabelle.resizeColumnsToContents()
        grenzen = dict(firma=220, rechner=200, status=210, datei=240)
        for j, (s, _) in enumerate(ANZEIGE):
            if s in grenzen and self.tabelle.columnWidth(j) > grenzen[s]:
                self.tabelle.setColumnWidth(j, grenzen[s])

    def filtern(self, *_):
        text = self.filter.text().strip().casefold()
        for i in range(self.tabelle.rowCount()):
            zeile = " ".join(self.tabelle.item(i, j).text() for j in range(self.tabelle.columnCount())).casefold()
            self.tabelle.setRowHidden(i, bool(text) and text not in zeile)

    def markierte(self):
        return sorted({self.tabelle.item(i.row(), 0).text() for i in self.tabelle.selectedIndexes()})

    def art_gewechselt(self):
        art = self.art.currentData()
        heute = datetime.date.today()
        bis = (wz.monate_spaeter(heute, lizenz.STANDARD_MONATE) if art in ("benutzer", lizenzen.ART)
               else heute + datetime.timedelta(days=lizenz.TEST_TAGE - 1))
        self.bis.setDate(QDate(bis.year, bis.month, bis.day))
        self.bis.setEnabled(art not in ("admin", "hauptadmin"))
        self.beliebig.setEnabled(art not in ("admin", "hauptadmin"))
        self.rechner.setEnabled(art != "hauptadmin")
        self.bis_text.setText("unbefristet (Admin)" if art in ("admin", "hauptadmin") else
                              "Vorschlag nach Art, änderbar")
        if art in ("admin", "hauptadmin"):
            self.beliebig.setChecked(False)
            self.inhaber.setText(self.inhaber.text() or "Patrick")

    def lizenzen2(self):
        """Übersicht Lizenz 2.0: Lizenzen mit Lizenzschlüssel, Plätze, Anfragen beantworten (lizenz2_fenster)."""
        import lizenz2_fenster
        if not self.schluessel_da():
            return self.fehler("Zuerst „Schlüssel erzeugen …“.")
        self.dashboard2 = lizenz2_fenster.Lizenzen2(self, self.ordner)
        self.dashboard2.show()
        return self.dashboard2

    def ordner_oeffnen(self):
        self.ordner.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.ordner)))

    # ---------------------------------------------------------------- Aktionen
    def schluessel(self):
        pw = self.passwort("Neues Passwort (mindestens 8 Zeichen)")
        if not pw:
            return
        if len(pw) < 8:
            return self.fehler("Bitte ein Passwort mit mindestens 8 Zeichen.")
        if self.passwort("Passwort wiederholen") != pw:
            return self.fehler("Die Passwörter stimmen nicht überein.")
        try:
            text = wz.schluessel_erzeugen(self.ordner, "K1", pw)
        except SystemExit as e:
            return self.fehler(e)
        QGuiApplication.clipboard().setText(f'"K1": "{text}",')
        d = QDialog(self)
        d.setWindowTitle("Schlüssel erzeugt")
        lay = QVBoxLayout(d)
        info = QLabel(f"Privater Schlüssel: {wz.schluessel_pfad(self.ordner, 'K1')}<br><br><b>Jetzt zwei Kopien "
                      "sichern</b> (USB-Stick im Tresor, Passwortmanager) und das Passwort nicht vergessen.<br><br>"
                      "Diesen <b>öffentlichen</b> Schlüssel ins Programm übernehmen lassen (in die Zwischenablage "
                      "kopiert, z. B. im Chat schicken). Er ist kein Geheimnis:")
        info.setWordWrap(True)
        lay.addWidget(info)
        feld = QLineEdit(f'"K1": "{text}",')
        feld.setReadOnly(True)
        lay.addWidget(feld)
        k = QDialogButtonBox(QDialogButtonBox.Ok)
        k.accepted.connect(d.accept)
        lay.addWidget(k)
        d.exec()
        self.neu_laden()

    def update_schluessel(self):
        """Schlüssel für die Signatur der Update-Dateiliste (U1): erzeugen bzw. den Secret-Wert noch einmal zeigen."""
        sid = "U1"
        da = wz.schluessel_pfad(self.ordner, sid).exists()
        if da:
            pw = self.passwort(f"Passwort des Update-Schlüssels {sid}")
        else:
            pw = self.passwort("Neues Passwort für den Update-Schlüssel (mindestens 8 Zeichen)")
            if pw and len(pw) < 8:
                return self.fehler("Bitte ein Passwort mit mindestens 8 Zeichen.")
            if pw and self.passwort("Passwort wiederholen") != pw:
                return self.fehler("Die Passwörter stimmen nicht überein.")
        if not pw:
            return
        try:
            oeffentlich, geheim = (wz.update_secret if da else wz.update_schluessel_erzeugen)(self.ordner, sid, pw)
        except SystemExit as e:
            return self.fehler(e)
        d = QDialog(self)
        d.setWindowTitle(f"Update-Schlüssel {sid}")
        lay = QVBoxLayout(d)
        info = QLabel(f"Privater Schlüssel: {wz.schluessel_pfad(self.ordner, sid)} – <b>zwei Kopien sichern</b> "
                      "(USB-Stick im Tresor, Passwortmanager). Geht er verloren, brauchen alle Installationen einmal "
                      "das Setup.<br><br><b>1. Geheim:</b> diesen Wert in GitHub eintragen (Repository "
                      "Rohrlaser-Kalkulation- → Settings → Secrets and variables → Actions → New repository secret, "
                      "Name <b>UPDATE_SIGNATUR</b>). Nicht in den Chat, keine Datei:")
        info.setWordWrap(True)
        lay.addWidget(info)
        feld_geheim = QLineEdit(geheim)
        feld_geheim.setReadOnly(True)
        feld_geheim.setEchoMode(QLineEdit.Password)
        kopieren = QPushButton("Geheimen Wert kopieren")
        kopieren.clicked.connect(lambda: QGuiApplication.clipboard().setText(geheim))
        zeile = QHBoxLayout()
        zeile.addWidget(feld_geheim, 1)
        zeile.addWidget(kopieren)
        lay.addLayout(zeile)
        info2 = QLabel("<b>2. Öffentlich:</b> diese Zeile ins Programm übernehmen lassen (z. B. im Chat schicken), sie "
                       "ist kein Geheimnis:")
        info2.setWordWrap(True)
        lay.addWidget(info2)
        feld = QLineEdit(f'"{sid}": "{oeffentlich}",')
        feld.setReadOnly(True)
        lay.addWidget(feld)
        k = QDialogButtonBox(QDialogButtonBox.Ok)
        k.accepted.connect(d.accept)
        lay.addWidget(k)
        d.exec()
        QGuiApplication.clipboard().setText(f'"{sid}": "{oeffentlich}",')    # Geheimes nicht in der Ablage lassen

    def erstellen(self):
        art = self.art.currentData()
        if art == "hauptadmin":
            return self.hauptadmin_erstellen()
        rechner = [r.strip() for r in self.rechner.toPlainText().split() if r.strip()]
        if self.beliebig.isChecked() and art != "admin":
            rechner = []
        elif not rechner:
            return self.fehler("Bitte mindestens eine Rechner-ID eintragen (oder „beliebiger Rechner“).")
        if art == "admin" and len(rechner) > lizenz.ADMIN_RECHNER_MAX:
            return self.fehler(f"Eine Admin-Lizenz gilt für höchstens {lizenz.ADMIN_RECHNER_MAX} Rechner.")
        if not self.inhaber.text().strip():
            return self.fehler("Bitte den Inhaber eintragen.")
        admin_pw = self.admin_passwort() if art == "admin" else ""
        if admin_pw is None:
            return
        pw = self.passwort()
        if not pw:
            return
        q = self.bis.date()
        bis = None if art == "admin" else datetime.date(q.year(), q.month(), q.day())
        try:
            datei = wz.ausstellen(self.ordner, art, self.inhaber.text().strip(), self.firma.text().strip(), bis,
                                  rechner, self.hinweis.text().strip(), pw=pw, admin_passwort=admin_pw)
        except (SystemExit, lizenz.LizenzFehler, ValueError) as e:
            return self.fehler(e)
        self.neu_laden()
        if QMessageBox.question(self, "Lizenz erstellt", f"Lizenzdatei:\n{datei}\n\nOrdner öffnen? Die Datei an den "
                                "Benutzer schicken; er lädt sie unter Hilfe → Lizenz …") == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(datei.parent)))

    def verlaengern(self):
        ids = self.markierte()
        if len(ids) != 1:
            return self.fehler("Bitte genau eine Lizenz in der Liste markieren.")
        z = next((z for z in wz.register_lesen(self.ordner) if z["lizenz_id"] == ids[0]), None)
        if z is None:
            return
        if z["art"] == "admin":
            return self.admin_ersetzen(z)
        if z["art"] == "hauptadmin":
            return self.hauptadmin_erstellen(ersetzt=z["lizenz_id"])
        d = QDialog(self)
        d.setWindowTitle(f"{ids[0]} verlängern")
        form = QFormLayout(d)
        form.addRow("Kunde:", QLabel(f"{z['inhaber']} / {z['firma']}"))
        form.addRow("Rechner:", QLabel(z["rechner"]))
        form.addRow("Bisher gültig bis:", QLabel(z["gueltig_bis"]))
        bis = QDateEdit()
        bis.setCalendarPopup(True)
        bis.setDisplayFormat("dd.MM.yyyy")
        vorgabe = wz.verlaengerung_bis(z)
        bis.setDate(QDate(vorgabe.year, vorgabe.month, vorgabe.day))
        form.addRow("Neu gültig bis:", bis)
        k = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        k.accepted.connect(d.accept)
        k.rejected.connect(d.reject)
        form.addRow(k)
        if d.exec() != QDialog.Accepted:
            return
        pw = self.passwort()
        if not pw:
            return
        q = bis.date()
        try:
            datei = wz.verlaengern(self.ordner, ids[0], datetime.date(q.year(), q.month(), q.day()), pw=pw)
        except (SystemExit, lizenz.LizenzFehler, ValueError) as e:
            return self.fehler(e)
        self.neu_laden()
        if QMessageBox.question(self, "Lizenz verlängert", f"Neue Lizenzdatei:\n{datei}\n\nOrdner öffnen? Die Datei an "
                                "den Benutzer schicken; er lädt sie unter Hilfe → Lizenz …") == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(datei.parent)))

    def hauptadmin_erstellen(self, ersetzt=""):
        """Hauptadmin-Lizenz ohne Rechner-ID mit Passwort beim Start. ersetzt: bisherige Hauptadmin-Lizenz (Passwort
        vergessen oder bekannt geworden) – danach die alte sperren und die Sperrliste hochladen."""
        from rohrlaser import hauptadmin
        if ersetzt and QMessageBox.question(self, "Hauptadmin-Lizenz", f"Neue Hauptadmin-Lizenz als Ersatz für "
                                            f"{ersetzt} mit neuem Passwort ausstellen?") != QMessageBox.Yes:
            return
        admin_pw = self.admin_passwort("Passwort der Hauptadmin-Lizenz")
        if admin_pw is None:
            return
        fehler = hauptadmin.passwort_regeln(admin_pw)
        if fehler:
            return self.fehler(fehler)
        pw = self.passwort()
        if not pw:
            return
        try:
            datei = wz.hauptadmin_ausstellen(self.ordner, self.inhaber.text().strip() or "Patrick", admin_pw, pw=pw,
                                             ersetzt=ersetzt)
        except (SystemExit, lizenz.LizenzFehler, ValueError) as e:
            return self.fehler(e)
        self.neu_laden()
        extra = (f"\n\nDanach {ersetzt} sperren und die Sperrliste hochladen, damit die alte Datei nirgends mehr "
                 "gilt.") if ersetzt else ""
        if QMessageBox.question(self, "Hauptadmin-Lizenz", f"Hauptadmin-Lizenz:\n{datei}\n\nAuf jedem eigenen Rechner "
                                f"unter Hilfe → Lizenz … laden (fragt das Passwort).{extra}\n\nOrdner öffnen?"
                                ) == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(datei.parent)))
        return datei

    def entwickler_ausweis(self, werte=None, pw=None):
        """Entwickler-Ausweis ausstellen (Zugangssystem Paket F): Name, Laufzeit, Umgebungen, Ziel (z. B. der USB-Stick)
        und ein eigenes Passwort zweimal. Das Passwort öffnet später den Tresor im Ausweis; es steht nirgends in der
        Datei und nicht im Register. werte/pw: ohne Fenster (Test). Ergebnis: Pfad der Datei oder None."""
        if not isinstance(werte, dict):  # der Knopf übergibt den Klick-Wert False, nur ein dict ist eine Eingabe
            d = AusweisDialog(self, self.ordner / "Entwickler")
            if d.exec() != QDialog.Accepted:
                return None
            werte = d.werte()
        fehler = wz.entwickler_ausweis.passwort_regeln(werte["passwort"], eingebaut=bool(werte.get("programm")))
        if fehler:
            return self.fehler(fehler)
        if werte["passwort"] != werte["wiederholung"]:
            return self.fehler("Die Passwörter des Ausweises stimmen nicht überein.")
        if not werte["umgebungen"]:
            return self.fehler("Mindestens eine Umgebung wählen.")
        pw = pw or self.passwort()
        if not pw:
            return None
        try:
            datei = wz.ausweis_ausstellen(self.ordner, werte["name"] or "Patrick", werte["passwort"], werte["monate"],
                                          werte["umgebungen"], ziel=werte["ziel"], pw=pw, kdf=werte.get("kdf"),
                                          fuer_programm=bool(werte.get("programm")))
        except (SystemExit, lizenz.LizenzFehler, ValueError, OSError) as e:
            return self.fehler(e)
        self.neu_laden()
        if werte.get("still"):
            return datei
        if werte.get("programm"):
            QMessageBox.information(self, "Entwickler-Ausweis", f"Entwickler-Ausweis für das Programm gespeichert:\n"
                                    f"{datei}\n\nDiese Datei an den Entwickler geben (z. B. im Chat hochladen). Sie "
                                    "kommt ins nächste Update; danach reicht an jeder Installation dein Passwort.")
            return datei
        if QMessageBox.question(self, "Entwickler-Ausweis", f"Entwickler-Ausweis gespeichert:\n{datei}\n\nLiegt er "
                                "noch nicht auf dem USB-Stick, die Datei dorthin kopieren (Wurzel oder Ordner "
                                "NexTube). Im Programm: Anmeldefenster → Mit Entwickler-Ausweis …\n\nOrdner öffnen?"
                                ) == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(datei.parent)))
        return datei

    def admin_ersetzen(self, z):
        """Admin-Lizenz neu ausstellen (gleiche Rechner, neues Admin-Passwort). Die alte bleibt gültig, bis die neue
        geladen ist; danach gilt nur noch das neue Passwort."""
        if QMessageBox.question(self, "Admin-Lizenz", f"Admin-Lizenz {z['lizenz_id']} neu ausstellen (Rechner "
                                f"{z['rechner']}) mit neuem Admin-Passwort?") != QMessageBox.Yes:
            return
        admin_pw = self.admin_passwort("Neues Admin-Passwort")
        if admin_pw is None:
            return
        pw = self.passwort()
        if not pw:
            return
        try:
            datei = wz.verlaengern(self.ordner, z["lizenz_id"], pw=pw, admin_passwort=admin_pw)
        except (SystemExit, lizenz.LizenzFehler, ValueError) as e:
            return self.fehler(e)
        self.neu_laden()
        if QMessageBox.question(self, "Admin-Lizenz", f"Neue Admin-Lizenz:\n{datei}\n\nAm Rechner unter Hilfe → Lizenz … "
                                "laden. Ordner öffnen?") == QMessageBox.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(datei.parent)))

    def notfall(self):
        """Notfallcode (Admin-Passwort vergessen) für eine Rechner-ID, gültig heute und morgen."""
        ids = self.markierte()
        z = next((z for z in wz.register_lesen(self.ordner) if ids and z["lizenz_id"] == ids[0]), None)
        vorgabe = (z["rechner"].split() or [""])[0] if z and z["art"] == "admin" else ""
        rechner, ok = QInputDialog.getText(self, "Notfallcode", "Rechner-ID (Hilfe → Lizenz … am Rechner):",
                                           QLineEdit.Normal, vorgabe)
        if not ok or not rechner.strip():
            return
        pw = self.passwort()
        if not pw:
            return
        try:
            code = wz.notfallcode(self.ordner, rechner, pw)
        except SystemExit as e:
            return self.fehler(e)
        QGuiApplication.clipboard().setText(code)
        self.notfall_code = code
        QMessageBox.information(self, "Notfallcode", f"Notfallcode für {lizenz.id_normal(rechner)} (heute und morgen "
                                f"gültig, ist in der Zwischenablage):\n\n{code}\n\nAm Rechner statt des Admin-Passworts "
                                "eingeben. Danach die Admin-Lizenz mit „Verlängern …“ neu ausstellen (neues Passwort).")

    def kunden_zeigen(self):
        liste = wz.kunden(wz.register_lesen(self.ordner))
        d = QDialog(self)
        d.setWindowTitle("Kunden")
        d.resize(700, 400)
        lay = QVBoxLayout(d)
        t = QTableWidget(len(liste), 6)
        t.setHorizontalHeaderLabels(["Kunde", "Aktiv", "Rechner", "Nächster Ablauf", "Gesperrt", "Insgesamt"])
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        for i, k in enumerate(liste):
            for j, s in enumerate(("kunde", "aktiv", "rechner", "naechster_ablauf", "gesperrt", "gesamt")):
                t.setItem(i, j, QTableWidgetItem(str(k[s] if k[s] != "" else "–")))
        lay.addWidget(t)
        k = QDialogButtonBox(QDialogButtonBox.Ok)
        k.accepted.connect(d.accept)
        lay.addWidget(k)
        self.kunden_dialog = d
        d.exec()

    def hochladen(self):
        token, ok = QInputDialog.getText(
            self, "Sperrliste hochladen", "GitHub-Token für Rohrlaser-Updates (Fine-grained, Contents: Read and write). "
            "Er wird nicht gespeichert:", QLineEdit.Password)
        if not ok or not token.strip():
            return
        try:
            stand = wz.sperrliste_hochladen(self.ordner, token.strip())
        except SystemExit as e:
            return self.fehler(e)
        QMessageBox.information(self, "Sperrliste hochladen", f"Sperrliste Stand {stand} ist veröffentlicht und "
                                "geprüft. Die Programme übernehmen sie beim nächsten Update-Check.")

    def sperren(self):
        ids = self.markierte()
        if not ids:
            return self.fehler("Bitte zuerst Lizenzen in der Liste markieren.")
        if QMessageBox.question(self, "Sperren", f"Diese Lizenzen sperren?\n\n{', '.join(ids)}") != QMessageBox.Yes:
            return
        pw = self.passwort()
        if not pw:
            return
        try:
            p = wz.sperren(self.ordner, ids, pw)
        except SystemExit as e:
            return self.fehler(e)
        self.neu_laden()
        if QMessageBox.question(self, "Sperrliste", f"Neue Sperrliste:\n{p}\n\nJetzt veröffentlichen (Release "
                                "update-dateien von Rohrlaser-Updates)? Die Programme holen sie beim nächsten "
                                "Update-Check.") == QMessageBox.Yes:
            self.hochladen()

    def pruefen(self):
        datei, _ = QFileDialog.getOpenFileName(self, "Lizenzdatei prüfen", str(self.ordner),
                                               "Lizenzdatei (*.lizenz)")
        if not datei:
            return
        try:
            daten = lizenz.lesen(Path(datei))
            inhalt = lizenzen.pruefen(daten, wz.schluessel_bekannt(self.ordner))
        except lizenz.LizenzFehler as e:
            return self.fehler(f"UNGÜLTIG: {e}")
        z = lizenzen.ermitteln(daten, rechner=(inhalt["rechner"] or [""])[0], schluessel=wz.schluessel_bekannt(self.ordner),
                             durchsetzung=True)
        QMessageBox.information(self, "Lizenzdatei prüfen", f"Signatur gültig.\n\n{inhalt['lizenz_id']} "
                                f"({inhalt['art']}) für {inhalt['inhaber']}, bis {inhalt['gueltig_bis'] or 'unbefristet'}"
                                f"\nZustand heute: {z.stufe}" + (f" – {z.hinweis or z.grund}" if z.hinweis or z.grund
                                                                  else ""))


class AusweisDialog(QDialog):
    """Eingaben für den Entwickler-Ausweis."""
    def __init__(self, eltern, ziel):
        super().__init__(eltern)
        self.setWindowTitle("Entwickler-Ausweis ausstellen")
        form = QFormLayout(self)
        erkl = QLabel("Persönlicher Ausweis für den Entwickler: voller Zugriff an jeder Installation, ohne Rechner-ID "
                      "und ohne Platzlizenz. Er wird mit dem privaten Lizenzschlüssel signiert und mit deinem "
                      "Passwort verschlüsselt. Das Passwort steht nirgends in der Datei – merken oder im "
                      "Passwortmanager sichern.")
        erkl.setWordWrap(True)
        form.addRow(erkl)
        self.name = QLineEdit("Patrick")
        form.addRow("Name:", self.name)
        self.monate = QComboBox()
        for m in (12, 24, 36):
            self.monate.addItem(f"{m} Monate", m)
        self.monate.setCurrentIndex(1)
        form.addRow("Gültig:", self.monate)
        self.umgebungen = {}
        zeile = QHBoxLayout()
        for u in wz.entwickler_ausweis.UMGEBUNGEN:
            c = QCheckBox(u.capitalize())
            c.setChecked(True)
            zeile.addWidget(c)
            self.umgebungen[u] = c
        form.addRow("Umgebungen:", zeile)
        zz = QHBoxLayout()
        self.ziel = QLineEdit(str(ziel))
        waehlen = QPushButton("USB-Stick wählen …")
        waehlen.clicked.connect(self._waehlen)
        zz.addWidget(self.ziel, 1)
        zz.addWidget(waehlen)
        form.addRow("Speichern in:", zz)
        self.programm = QCheckBox("Für das Programm (ohne USB-Stick, Passwort ab 16 Zeichen)")
        self.programm.setToolTip("Der Ausweis kommt verschlüsselt ins Programm: Anmeldung an jeder Installation nur mit "
                                 "dem Passwort. Dafür mindestens 16 Zeichen und eine absichtlich langsame Prüfung.")
        form.addRow("", self.programm)
        self.programm.toggled.connect(self._mindestlaenge)
        self.passwort = QLineEdit()
        self.passwort.setEchoMode(QLineEdit.Password)
        self.passwort.setPlaceholderText(f"mindestens {wz.entwickler_ausweis.PASSWORT_MIN} Zeichen, mindestens 6 verschiedene")
        self.wiederholung = QLineEdit()
        self.wiederholung.setEchoMode(QLineEdit.Password)
        form.addRow("Passwort des Ausweises:", self.passwort)
        form.addRow("Wiederholen:", self.wiederholung)
        hin = QLabel("Einmalcode (Authenticator-App): richtest du im Programm ein, wenn du den Ausweis an einer "
                     "Installation hinterlegst. Danach fragt das Programm dort Passwort und Code.")
        hin.setWordWrap(True)
        form.addRow(hin)
        k = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        k.button(QDialogButtonBox.Ok).setText("Ausweis erstellen …")
        k.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        k.accepted.connect(self.accept)
        k.rejected.connect(self.reject)
        form.addRow(k)

    def _mindestlaenge(self, programm):
        n = wz.entwickler_ausweis.EINGEBAUT_PASSWORT_MIN if programm else wz.entwickler_ausweis.PASSWORT_MIN
        self.passwort.setPlaceholderText(f"mindestens {n} Zeichen, mindestens 6 verschiedene")

    def _waehlen(self):
        o = QFileDialog.getExistingDirectory(self, "Ordner auf dem USB-Stick wählen", self.ziel.text())
        if o:
            self.ziel.setText(o)

    def werte(self):
        return dict(name=self.name.text().strip(), monate=self.monate.currentData(),
                    umgebungen=[u for u, c in self.umgebungen.items() if c.isChecked()],
                    ziel=self.ziel.text().strip() or None, passwort=self.passwort.text(),
                    wiederholung=self.wiederholung.text(), programm=self.programm.isChecked())


def starten(ordner):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    aussehen(app)
    f = Fenster(ordner)
    f.show()
    return app.exec()
