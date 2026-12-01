"""Update in der Oberfläche – nur aus einer Update-Datei (.rlupdate), nie aus dem Internet (01.12.2026): Datei
wählen, prüfen, nur Geändertes auspacken, die Datenbank sichern, das Programm beenden und danach die Dateien
austauschen (nach_beenden), dann neu starten. Beim Start wird nichts gesucht. Die Logik steht in aktualisierung.py
(ohne Qt)."""
import html
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, Qt
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel,
                               QMessageBox, QProgressDialog, QStyle, QVBoxLayout)

from . import NAME
from . import aktualisierung as A

NACH_UPDATE_TEXT = dict(ok="Update eingespielt: {stand}.",
                        abgebrochen="Update abgebrochen, das Programm ist unverändert ({stand}).",
                        fehler="Update nicht gelungen, das Programm ist unverändert ({stand}).")


def mb(n):
    return f"{n / 1e6:.1f} MB".replace(".", ",")


def update_m(online):
    from rohrlaser import update
    return update.manifest_text(online)


class Frage(QDialog):
    """Hinweis auf den neuen Stand mit „Jetzt aktualisieren“ und „Später“."""

    def __init__(self, eltern, online, lokal):
        super().__init__(eltern)
        self.setWindowTitle("Update verfügbar")
        symbol = QLabel()
        symbol.setPixmap(self.style().standardIcon(QStyle.SP_MessageBoxInformation).pixmap(40, 40))
        aenderung = html.escape(online.get("aenderung") or "")
        self.hinweis = QLabel(
            f"<b>Eine neue Version von {NAME} ist verfügbar.</b><br><br>"
            f"Installiert: {A.stand_text(lokal)}<br>Neu: {A.stand_text(online)}"
            + f"<br>Signatur: {html.escape(update_m(online)['signatur'])}"
            + (f"<br>Update-ID: {html.escape(update_m(online)['update_id'])}" if update_m(online)["update_id"] else "")
            + (f"<br>Neu darin: <i>{aenderung}</i>" if aenderung else "")
            + "<br><br>Es werden nur die geänderten Programmdateien ausgepackt. Danach sichert das Programm die "
              "Datenbank, schließt sich, tauscht die Dateien aus und startet neu. Aufträge und Einstellungen "
              "bleiben, wie sie sind.<br><br>Arbeiten mehrere Plätze mit derselben Datenbank, bitte alle Plätze "
              "aktualisieren.")
        self.hinweis.setWordWrap(True)
        self.hinweis.setMinimumWidth(460)
        knoepfe = QDialogButtonBox()
        self.jetzt = knoepfe.addButton("Jetzt aktualisieren", QDialogButtonBox.AcceptRole)
        self.spaeter = knoepfe.addButton("Später", QDialogButtonBox.RejectRole)
        self.jetzt.setDefault(True)
        knoepfe.accepted.connect(self.accept)
        knoepfe.rejected.connect(self.reject)
        oben = QHBoxLayout()
        oben.addWidget(symbol, 0, Qt.AlignTop)
        oben.addWidget(self.hinweis, 1)
        lay = QVBoxLayout(self)
        lay.addLayout(oben)
        lay.addWidget(knoepfe)


class Updater:
    """Gehört zum Hauptfenster. ordner: Programmordner (None beim Start aus dem Quelltext: dann gibt es kein
    Update). ausstehend: geladenes Update, das nach dem Beenden eingespielt wird (nach_beenden)."""

    def __init__(self, fenster, ordner=None, adresse=None, fragen=None):
        self.f, self.ordner, self.adresse = fenster, ordner, adresse or A.quelle()
        self.lokal = A.lokale_liste(ordner)
        self.fragen = fragen            # Tests: Funktion(online, lokal) -> True = jetzt aktualisieren
        self.ausstehend = None
        self.datei = None               # gewählte Update-Datei (.rlupdate)

    def moeglich(self):
        return self.ordner is not None and self.lokal is not None

    def stand(self):
        return A.stand_text(self.lokal)

    def beim_start(self):
        """Beim Start wird nicht gesucht (kein Internet, 01.12.2026)."""

    def arbeit(self):
        return (self.ordner or Path(".")) / "_update" / "import"

    def suchen(self, datei=None):
        """Knopf „Update aus .rlupdate installieren …“: Update-Datei wählen, prüfen, anbieten."""
        if not self.moeglich():
            self.f.hinweis("Updates gibt es nur für das Programm aus dem ZIP (ab Version 1.7).")
            return False
        if datei is None:
            datei, _ = QFileDialog.getOpenFileName(self.f, "Update aus .rlupdate installieren", "",
                                                   "Update-Datei (*.rlupdate)")
        if not datei:
            return False
        try:
            online, liste = A.datei_liste(datei, self.arbeit())
        except A.UpdateFehler as e:
            QMessageBox.warning(self.f, "Update", f"Die Update-Datei lässt sich nicht verwenden:\n\n{e}")
            return False
        self.datei, self.adresse = datei, liste
        return self.gefunden(online, None)

    def gefunden(self, online, fehler, still=False):
        if fehler:
            QMessageBox.warning(self.f, "Update", fehler)
            return False
        if not A.neuer(online, self.lokal):
            self.f.hinweis(f"Die Update-Datei enthält {A.stand_text(online)}; installiert ist schon {self.stand()} "
                           "(ältere Stände werden nie eingespielt).")
            return False
        if self.fragen is not None:
            ja = self.fragen(online, self.lokal)
        else:
            ja = Frage(self.f, online, self.lokal).exec() == QDialog.Accepted
        return self.einspielen(online) if ja else False

    def einspielen(self, online):
        """Laden, Datenbank sichern, dann das Programm beenden; ausgetauscht wird danach (nach_beenden).
        Ergebnis: True, wenn das Programm zum Einspielen beendet wird."""
        fortschritt = QProgressDialog("Programmdateien prüfen …", "Abbrechen", 0, len(online["dateien"]), self.f)
        fortschritt.setWindowTitle("Update")
        fortschritt.setMinimumDuration(0)
        fortschritt.setAutoReset(False)
        fortschritt.setValue(0)
        stand, hinweis, gesamt = [0], [""], [0]

        def pruefen(i, n):
            fortschritt.setRange(0, n)
            fortschritt.setValue(i)
            QApplication.processEvents()
            if fortschritt.wasCanceled():
                raise A.Abbruch()

        def geladen(n):
            if n:
                hinweis[0] = ""
            stand[0] += n
            fortschritt.setRange(0, max(1, gesamt[0], stand[0]))
            fortschritt.setValue(stand[0])
            fortschritt.setLabelText(f"Auspacken: {mb(stand[0])}" + (f"\n{hinweis[0]}" if hinweis[0] else ""))
            QApplication.processEvents()
            if fortschritt.wasCanceled():
                raise A.Abbruch()

        def melden(text):
            hinweis[0] = text
            geladen(0)

        try:
            vorbereiten = (lambda plan: A.datei_vorbereiten(self.datei, self.arbeit(), plan)) if self.datei else None
            aus = A.laden(self.ordner, online, self.lokal, self.adresse, pruefen, geladen, melden,
                          vorbereiten=vorbereiten)
            fortschritt.setCancelButton(None)        # ab hier nicht mehr abbrechen
            fortschritt.setLabelText("Datenbank sichern …")
            QApplication.processEvents()
            try:
                self.f.db.sichern("vor_update")
            except OSError as e:
                self.f.hinweis(f"Sicherung vor dem Update nicht möglich: {e}")
        except A.Abbruch:
            fortschritt.close()
            A.verwerfen(self.ordner)
            self.f.hinweis("Update abgebrochen, nichts geändert.")
            return False
        except (A.UpdateFehler, OSError) as e:
            fortschritt.close()
            QMessageBox.warning(self.f, "Update", "Das Update ließ sich nicht laden, das Programm bleibt, wie es "
                                f"war.\n\n{e}")
            return False
        fortschritt.close()
        plan = aus["plan"]
        if self.fragen is None:
            QMessageBox.information(self.f, "Update", f"{A.stand_text(aus['online'])} ist geladen "
                                    f"({len(plan['neu'])} Dateien, {mb(plan['groesse'])}).\n\n{NAME} schließt sich "
                                    "jetzt, tauscht die Dateien aus und startet neu.")
        self.ausstehend = aus
        for w in QApplication.topLevelWidgets():
            if w is not self.f and w.isVisible():
                w.close()
        self.f.close()
        QApplication.quit()
        return True


def nach_beenden(ordner, ausstehend, starten=None, exe=None, fragen=None):
    """Nach dem Beenden (Datenbank zu): Dateien austauschen. Hält ein anderes Programm eine Datei fest, wird gewartet
    und dann Wiederholen/Abbrechen angeboten; bei einem Fehler ist alles zurückgestellt. Danach startet das Programm
    neu (die neue oder bei Abbruch die alte Version). Ergebnis: 'ok', 'abgebrochen' oder 'fehler'.
    starten(exe, argumente) ersetzt QProcess.startDetached, fragen(gesperrt) die Rückfrage (Tests)."""
    from rohrlaser import update
    fortschritt = QProgressDialog("Dateien werden ausgetauscht …", None, 0, 0)
    fortschritt.setWindowTitle(f"{NAME} – Update")
    fortschritt.setMinimumDuration(0)
    fortschritt.show()
    QApplication.processEvents()

    def warten(gesperrt, rest):
        fortschritt.setLabelText(f"Warte, bis {gesperrt[0]} frei ist … (noch {rest:.0f} s)")
        QApplication.processEvents()

    ergebnis = None
    while ergebnis is None:
        try:
            gesperrt = A.austauschen(ordner, ausstehend, melden=warten)
        except (A.UpdateFehler, OSError) as e:
            fortschritt.hide()
            if fragen is None:
                QMessageBox.warning(None, f"{NAME} – Update", "Das Update ist nicht gelungen, die bisherige Version "
                                    f"bleibt und startet wieder.\n\n{e}")
            ergebnis = "fehler"
            break
        if not gesperrt:
            ergebnis = "ok"
            break
        fortschritt.hide()
        if fragen is not None:
            nochmal = fragen(gesperrt)
        else:
            nochmal = QMessageBox.warning(
                None, f"{NAME} – Update", f"{update.sperr_text(gesperrt, ordner)}\n\nLäuft das Programm noch an einem "
                "anderen Platz aus demselben Ordner? Bitte dort schließen und „Wiederholen“ klicken. „Abbrechen“ "
                "startet die bisherige Version, es wurde nichts geändert.",
                QMessageBox.Retry | QMessageBox.Cancel, QMessageBox.Retry) == QMessageBox.Retry
        if not nochmal:
            ergebnis = "abgebrochen"
        else:
            fortschritt.show()
    fortschritt.close()
    if ergebnis != "ok":
        A.verwerfen(ordner)
    if starten is None and getattr(sys, "frozen", False):
        starten = QProcess.startDetached
    if starten is not None:
        starten(exe or sys.executable, ["--nach-update", ergebnis])
    return ergebnis
