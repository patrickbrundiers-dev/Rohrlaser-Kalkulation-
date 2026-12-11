"""Update in der Oberfläche – nur aus einer Update-Datei (.rlupdate) oder dem internen Update-Ordner, nie aus dem
Internet (Patrick 01.12.2026). Beim Start wird nichts gesucht, außer der Admin hat „beim Start im Update-Ordner
nachsehen“ eingeschaltet (Dateizugriff im Firmennetz). Auf Klick nur Geändertes auspacken, vorher die Datendatei
sichern. Dann beendet sich das Programm geordnet (Fenster, STEP-Messung, Abgleich, Sicherung,
Datendatei, Datensperre) und tauscht erst danach die Dateien aus (nach_beenden): gesperrte Dateien abwarten,
Wiederholen/Abbrechen, bei Fehler alles zurück, dann neu starten (Logik in update.py)."""
import html
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QMessageBox,
                               QProgressDialog, QStyle, QVBoxLayout)

from . import NAME, protokoll, update, update_quellen, update_verteilen
from .klartext import fehler_text

SUCHEN_NACH_MS = 3000        # nach dem Start etwas warten, das Fenster soll zuerst da sein
SPAETER_FRAGEN_MS = 30000    # ist gerade ein Dialog offen (z. B. STEP-Import), später nachfragen
HINTERGRUND = ("Optimieren",)   # Threads, die vor dem Austausch fertig sein sollen
HINTERGRUND_WARTEN_S = 15


class _Suche(QObject):
    """Update-Ordner in einem eigenen Thread lesen, damit das Fenster nicht hängt (langsames Netzlaufwerk)."""
    fertig = Signal(object)               # Ergebnis von update_quellen.suchen
    lizenz = Signal(object)               # Sperrliste der Lizenz aus dem Update-Ordner (update.sperrliste_lesen)

    def starten(self, quellen):
        def arbeit():
            erg = update_quellen.suchen(quellen)
            if erg["beste"] is not None:
                sperr = erg["beste"][0].sperrliste()
                if sperr:
                    self.lizenz.emit(dict(sperrliste=sperr))
            self.fertig.emit(erg)
        threading.Thread(target=arbeit, daemon=True).start()


def mb(n):
    return f"{n / 1e6:.1f} MB".replace(".", ",")


class Frage(QDialog):
    """Hinweis auf den neuen Stand mit „Jetzt aktualisieren“ und „Später“."""

    def __init__(self, eltern, online, lokal, quelle_text="", freigabe=None, plan=None):
        super().__init__(eltern)
        freigabe = freigabe or {}
        m = update.manifest_text(online)
        pflicht = update_verteilen.pflicht_faellig(freigabe)
        self.setWindowTitle("Pflicht-Update" if pflicht else "Update verfügbar")
        symbol = QLabel()
        symbol.setPixmap(self.style().standardIcon(QStyle.SP_MessageBoxInformation).pixmap(40, 40))
        aenderung = html.escape(online.get("aenderung") or "")
        self.hinweis = QLabel(
            f"<b>Eine neue Version ist verfügbar.</b><br><br>"
            f"Installiert: {update.stand_text(lokal)}<br>Neu: {update.stand_text(online)}"
            + (f"<br>Zuletzt geändert: <i>{aenderung}</i>" if aenderung else "")
            + (f"<br>Quelle: {html.escape(quelle_text)}" if quelle_text else "")
            + f"<br>Signatur: {html.escape(m['signatur'])}"
            + (f"<br>Herausgeber: {html.escape(m['herausgeber'])}" if m["herausgeber"] else "")
            + (f"<br>Erstellt: {html.escape(m['erstellt'] or m['datum'])}" if m["erstellt"] or m["datum"] else "")
            + f"<br>Komponente: {html.escape(m['komponente'])}"
            + (f"<br>Update-ID: {html.escape(m['update_id'])}" if m["update_id"] else "")
            + f"<br>Inhalt: {m['dateien']} Programmdateien, {mb(m['groesse'])}"
            + ("<br><b>Vom Administrator als Pflicht-Update freigegeben</b>"
               + (f" (ab {html.escape(freigabe['pflicht_ab'])})" if freigabe.get("pflicht_ab") else "")
               if freigabe.get("pflicht") else "")
            + (f"<br>Hinweis: {html.escape(freigabe['hinweis'])}" if freigabe.get("hinweis") else "")
            + (f"<br>Wartungsfenster: {html.escape(freigabe['wartung'])}" if freigabe.get("wartung") else "")
            + "<br><br>Es werden nur die geänderten Programmdateien ausgepackt. Danach sichert das Programm die "
              "Datendatei, schließt alles, tauscht die Dateien aus und startet neu (Neustart nötig). Geht dabei "
              "etwas schief, kommt der vorige Stand automatisch zurück. Daten und Angebote bleiben, wie sie sind. "
              "Es wird keine Internetverbindung aufgebaut.")
        self.hinweis.setWordWrap(True)
        self.hinweis.setMinimumWidth(460)
        knoepfe = QDialogButtonBox()
        self.jetzt = knoepfe.addButton("Jetzt aktualisieren", QDialogButtonBox.AcceptRole)
        # geplanter Zeitpunkt: jetzt laden und sichern, erst beim normalen Beenden austauschen
        self.beenden = knoepfe.addButton("Beim Beenden", QDialogButtonBox.AcceptRole)
        self.beenden.setToolTip("Jetzt laden und sichern, eingespielt wird beim Beenden des Programms – "
                                "kein Unterbrechen der laufenden Arbeit.")
        self.spaeter = knoepfe.addButton("Später", QDialogButtonBox.RejectRole)
        self.spaeter.setVisible(not pflicht)     # fälliges Pflicht-Update: nur jetzt oder beim Beenden
        self.jetzt.setDefault(True)
        self._geklickt = None
        knoepfe.clicked.connect(self._klick)
        oben = QHBoxLayout()
        oben.addWidget(symbol, 0, Qt.AlignTop)
        oben.addWidget(self.hinweis, 1)
        lay = QVBoxLayout(self)
        lay.addLayout(oben)
        lay.addWidget(knoepfe)

    def _klick(self, knopf):
        self._geklickt = knopf
        self.accept() if knopf in (self.jetzt, self.beenden) else self.reject()

    def clickedButton(self):
        return self._geklickt

    def text(self):
        return self.hinweis.text()

    def buttons(self):
        return [k for k in (self.jetzt, self.beenden, self.spaeter) if not k.isHidden()]


def frage(eltern, online, lokal, quelle_text="", freigabe=None):
    return Frage(eltern, online, lokal, quelle_text, freigabe)


class Updater:
    """Update im Programm. Quellen: fest (Umgebungsvariable RL_UPDATE_QUELLE: Pfad einer Update.json, Tests und
    Build-Prüfung; Adressen werden abgelehnt) oder der Update-Ordner aus den Einstellungen; dazu jederzeit eine
    gewählte Update-Datei (datei_einspielen)."""

    def __init__(self, fenster, quelle=None):
        self.f = fenster
        self.hinweis = None
        if quelle and update.ist_adresse(quelle):
            self.hinweis = ("RL_UPDATE_QUELLE ist eine Internetadresse und wird nicht benutzt (Updates nur aus "
                            "Update-Datei oder Update-Ordner).")
            quelle = None
        self.feste_quelle = quelle or None
        self.quelle = quelle or None                # Pfad der Dateiliste der zuletzt gewählten Quelle
        self.quelle_obj = None
        self.letzte_suche = None                    # Ergebnis von update_quellen.suchen (Update-Center)
        self.freigabe = {}
        self.ordner = fenster.programmordner
        self.lokal = update.lokale_liste(self.ordner)
        self._suche = None
        self._laeuft = False
        self.ausstehend = None       # geladenes Update, wird nach dem Beenden eingespielt (nach_beenden)
        self.beim_beenden = False    # ausstehend nur beim normalen Beenden einspielen („Beim Beenden“)
        db = self._db()
        try:
            erstmals = db is not None and db.einstellung(update_quellen.MIGRIERT) != "1"
        except Exception:       # noqa: BLE001 – Lesemodus
            erstmals = False
        geaendert = update_quellen.migrieren(db)        # einmalig: Internet-Einstellungen abschalten
        if erstmals:
            # angefangene Internet-Downloads früherer Versionen verwerfen (alte Dateien unter _update/alt-* bleiben)
            if self.ordner and (Path(self.ordner) / update.ARBEITSORDNER / "pakete").exists():
                update.verwerfen(self.ordner)
                geaendert = list(geaendert) + ["angefangener Download verworfen"]
        if geaendert:
            protokoll.info("Update-Einstellungen auf Offline-Betrieb umgestellt: " + ", ".join(geaendert))

    def _db(self):
        return getattr(self.f, "db", None)

    def quellen(self):
        if self.feste_quelle:
            return [update_quellen.Quelle(self.feste_quelle, "fest eingestellt (RL_UPDATE_QUELLE)")]
        return update_quellen.quellen(self._db())

    def verlauf_pfad(self):
        return update_quellen.verlauf_pfad(self._db())

    def beim_start(self):
        """Nur im fertigen Programm und nur, wenn eingeschaltet (Vorgabe aus): still im Update-Ordner nachsehen
        (Dateizugriff, kein Internet). Ohne Update-Ordner passiert nichts, auch keine Meldung."""
        if self.lokal is not None and update_quellen.einstellungen(self._db())["beim_start"] and self.quellen():
            QTimer.singleShot(SUCHEN_NACH_MS, lambda: self.suchen(still=True))
        if self.hinweis:
            self.f.meldung(self.hinweis, fehler=True)
        if (self.ordner / update.ARBEITSORDNER).exists():       # alte Dateien nach dem Neustart frei: aufräumen
            QTimer.singleShot(15000, lambda: (update.nachholen(self.ordner), update.aufraeumen(self.ordner)))

    def suchen(self, still=False, fertig=None, anbieten=True):
        """In allen Quellen suchen; fertig(ergebnis) zusätzlich nach der Suche (Update-Center, dort mit
        anbieten=False: nur anzeigen, keine Frage)."""
        if self._laeuft:
            return
        if self.lokal is None and not getattr(sys, "frozen", False):
            if not still:
                self.f.meldung("Updates gibt es nur für das Programm aus dem ZIP (Release „aktuell“).")
            if fertig:
                fertig(None)
            return
        self._laeuft = True
        quellen = self.quellen()
        if not quellen:
            self._laeuft = False
            if not still:
                self.f.meldung("Kein Update-Ordner eingerichtet. Update-Datei wählen: Hilfe → Update-Center → "
                               "„Update aus .rlupdate installieren …“.")
            if fertig:
                fertig(dict(beste=None, ergebnisse=[]))
            return
        if not still:
            self.f.meldung("Suche im Update-Ordner …")
        self._suche = _Suche()
        self._suche.fertig.connect(lambda erg: self._ergebnis(erg, still, fertig, anbieten))
        self._suche.lizenz.connect(self._lizenz)
        self._suche.starten(quellen)

    def _lizenz(self, zusatz):
        """Sperrliste aus Update-Datei bzw. Update-Ordner an die Lizenz des Hauptfensters (nur mit Lizenzprüfung)."""
        if hasattr(self.f, "lizenz_zusatz"):
            self.f.lizenz_zusatz(zusatz)

    def _ergebnis(self, erg, still, fertig=None, anbieten=True):
        self.letzte_suche = erg
        for q, liste, fehler in erg["ergebnisse"]:
            protokoll.info(f"Update-Suche {q.text()}: " + (update.stand_text(liste) if liste else f"Fehler: {fehler}"))
        if erg["beste"] is None:
            fehler = "\n\n".join(f"{q.text()}:\n{f}" for q, _, f in erg["ergebnisse"]) or "Keine Update-Quelle."
            self._gefunden(None, fehler, still)
        else:
            self.quelle_obj, online = erg["beste"]
            self.quelle = self.quelle_obj.adresse()
            self.freigabe = self.quelle_obj.freigabe() if hasattr(self.quelle_obj, "freigabe") else {}
            if self.freigabe.get("hinweis") and update.neuer(online, self.lokal):
                self.f.meldung(f"Hinweis vom Administrator: {self.freigabe['hinweis']}")
            if anbieten:
                self._gefunden(online, None, still)
        self._laeuft = False
        if fertig:
            fertig(erg)

    def _gefunden(self, online, fehler, still):
        self._laeuft = False
        if fehler:
            if not still:
                QMessageBox.warning(self.f, "Update-Ordner", f"Der Update-Ordner lässt sich nicht lesen:\n\n"
                                    f"{fehler_text(fehler)}\n\nHilfe → Update-Center → Diagnose zeigt die Ursache.")
            return
        if not update.neuer(online, self.lokal):
            if not still:
                self.f.meldung(f"Das Programm ist aktuell: {update.stand_text(self.lokal)}.")
            return
        if still and QApplication.activeModalWidget() is not None:
            # gerade ist ein Dialog offen (STEP-Import, Optimieren …): nicht dazwischenfunken, später fragen
            QTimer.singleShot(SPAETER_FRAGEN_MS, lambda: self._gefunden(online, None, still))
            return
        self.anbieten(online)

    def anbieten(self, online):
        """Frage „Update verfügbar“ zeigen und je nach Klick einspielen. Ergebnis: True, wenn geladen."""
        quelle_text = self.quelle_obj.text() if self.quelle_obj is not None else ""
        m = frage(self.f, online, self.lokal, quelle_text, self.freigabe)
        m.exec()
        knopf = m.clickedButton()
        if knopf is m.jetzt:
            return self.einspielen(online)
        if knopf is getattr(m, "beenden", None):
            return self.einspielen(online, beim_beenden=True)
        update_quellen.verlauf_schreiben(self.verlauf_pfad(), art="später", nach=online.get("stand"),
                                         quelle=quelle_text)
        return False

    def datei_einspielen(self, pfad):
        """Update-Datei (.rlupdate von USB-Stick, Netzlaufwerk oder internem Update-Ordner) prüfen und anbieten.
        Derselbe Weg für Dateiauswahl und Drag-and-drop (Update-Center)."""
        from pathlib import Path
        if Path(str(pfad)).suffix.lower() != update_verteilen.ENDUNG or update.ist_adresse(pfad):
            QMessageBox.warning(self.f, "Update", f"Bitte eine Update-Datei ({update_verteilen.ENDUNG}) wählen.")
            return False
        q = update_quellen.DateiQuelle(pfad, self.ordner / update.ARBEITSORDNER / "import")
        return self._aus_quelle(q)

    def ordner_einspielen(self, pfad):
        """Update aus einem gewählten Ordner (USB-Stick, anderer Netzwerkordner) prüfen und anbieten."""
        return self._aus_quelle(update_quellen.OrdnerQuelle(pfad))

    def _aus_quelle(self, q):
        try:
            online = q.liste()
        except update.UpdateFehler as e:
            protokoll.info(f"Update aus {q.text()} abgelehnt: {e}")
            QMessageBox.warning(self.f, "Update", f"Das Update lässt sich nicht verwenden:\n\n{e}")
            return False
        if not update.neuer(online, self.lokal):
            QMessageBox.information(self.f, "Update", f"{q.text()} enthält {update.stand_text(online)}. Installiert "
                                    f"ist schon {update.stand_text(self.lokal)} – nichts zu tun (ältere Stände werden "
                                    "nie eingespielt).")
            return False
        self.quelle_obj, self.quelle = q, q.adresse()
        self.freigabe = q.freigabe() if hasattr(q, "freigabe") else {}
        sperr = q.sperrliste()
        if sperr:
            self._lizenz(dict(sperrliste=sperr))
        return self.anbieten(online)

    def _ausstehend(self, online, plan, neu_ordner, art="update"):
        quelle = self.quelle_obj.text() if self.quelle_obj is not None else str(self.quelle)
        return dict(online=online, plan=plan, neu_ordner=neu_ordner, art=art, quelle=quelle,
                    von=(self.lokal or {}).get("stand"), verlauf=self.verlauf_pfad(),
                    rueckmeldung=update_quellen.update_ordner(self._db()),
                    kuerzel=self._kuerzel())

    def _kuerzel(self):
        try:
            from . import teilen
            return teilen.kuerzel(self._db())
        except Exception:       # noqa: BLE001
            return ""

    def einspielen(self, online, beim_beenden=False):
        """Prüfen, laden, Datendatei sichern, dann das Programm geordnet beenden; ausgetauscht wird danach
        (nach_beenden). beim_beenden: laden und sichern, aber erst beim normalen Beenden austauschen.
        Ergebnis: True wenn geladen (und das Programm beendet wird bzw. beim Beenden einspielt)."""
        quelle = self.quelle_obj or update_quellen.Quelle(self.quelle)
        from .datenbank import SCHEMA_VERSION
        problem = update.schema_pruefen(online, SCHEMA_VERSION)
        if problem:
            protokoll.info("Update abgelehnt: " + problem)
            QMessageBox.warning(self.f, "Update", problem)
            return False
        fortschritt = QProgressDialog("Programmdateien prüfen …", "Abbrechen", 0, len(online["dateien"]), self.f)
        fortschritt.setWindowTitle("Update")
        fortschritt.setMinimumDuration(0)
        fortschritt.setAutoReset(False)
        fortschritt.setValue(0)
        stand = [0]
        hinweis = [""]          # „Verbindung unterbrochen, neuer Versuch …“ (update.holen)

        def pruefen(i, n):
            fortschritt.setValue(i)
            QApplication.processEvents()
            if fortschritt.wasCanceled():
                raise update.Abbruch()

        def geladen(n):
            if n:
                hinweis[0] = ""
            stand[0] += n
            fortschritt.setValue(min(stand[0], fortschritt.maximum()))
            fortschritt.setLabelText(f"Auspacken: {mb(stand[0])} von {mb(plan['groesse'])}"
                                     + (f"\n{hinweis[0]}" if hinweis[0] else ""))
            QApplication.processEvents()
            if fortschritt.wasCanceled():
                raise update.Abbruch()

        def melden(text):
            hinweis[0] = text
            geladen(0)

        m = update.manifest_text(online)
        protokoll.info(f"Update: {update.stand_text(online)} aus {quelle.text()} (Update-ID {m['update_id'] or '–'}, "
                       f"Signatur {m['signatur']})")
        verlauf = self.verlauf_pfad()
        try:
            for versuch in range(2):
                fortschritt.setRange(0, len(online["dateien"]))
                fortschritt.setLabelText("Programmdateien prüfen …")
                plan = update.planen(self.ordner, online, self.lokal, fortschritt=pruefen)
                # auch ohne geänderte Dateien einspielen: dann wird nur die Dateiliste (der Stand) erneuert
                fortschritt.setRange(0, max(1, plan["groesse"]))
                stand[0] = 0
                geladen(0)
                try:
                    quelle.vorbereiten(online, plan)
                    neu_ordner = update.laden(self.ordner, self.quelle, online, plan, geladen, melden=melden)
                    break
                except update.UpdateFehler as e:
                    protokoll.info(f"Update: Download fehlgeschlagen: {e}")
                    # Paket fehlt: seit der Suche hat ein neuerer Stand die Dateiliste ersetzt -> mit der neuen.
                    # Geladenes bleibt (inhaltsadressiert, geprüft): ein neuer Versuch setzt dort fort.
                    update.verwerfen(self.ordner, download_behalten=True)
                    frisch = update.neuere_liste(self.quelle, online) if versuch == 0 else None
                    if frisch is None:
                        raise
                    online = frisch
            fortschritt.setCancelButton(None)        # ab hier nicht mehr abbrechen
            fortschritt.setLabelText("Datendatei sichern …")
            QApplication.processEvents()
            _, fehler = self.f.db.sicherungen(zusatz="vor_update")
            if fehler:
                self.f.meldung(fehler, fehler=True)
        except update.Abbruch:
            fortschritt.close()
            update.verwerfen(self.ordner)
            self.f.meldung("Update abgebrochen, nichts geändert.")
            update_quellen.verlauf_schreiben(verlauf, art="geladen", ergebnis="abgebrochen", nach=online.get("stand"),
                                             quelle=quelle.text())
            return False
        except (update.UpdateFehler, OSError) as e:
            fortschritt.close()
            update.verwerfen(self.ordner, download_behalten=isinstance(e, update.UpdateFehler))
            protokoll.info(f"Update ließ sich nicht laden: {e}")
            update_quellen.verlauf_schreiben(verlauf, art="geladen", ergebnis="fehler", nach=online.get("stand"),
                                             quelle=quelle.text(), fehler=str(e))
            QMessageBox.warning(self.f, "Update", f"Das Update ließ sich nicht laden, das Programm bleibt wie es "
                                f"war.\n\n{e}\n\nDetails stehen im Protokoll (Daten\\Protokoll\\fehler.log). "
                                "Hilfe → Update-Center → Diagnose hilft bei der Ursache.")
            return False
        fortschritt.close()
        update_quellen.verlauf_schreiben(verlauf, art="geladen", ergebnis="ok", von=(self.lokal or {}).get("stand"),
                                         nach=online.get("stand"), quelle=quelle.text(),
                                         dateien=len(plan["neu"]), groesse=plan["groesse"],
                                         update_id=m["update_id"], signatur=m["signatur"],
                                         benutzer=self._kuerzel(), komponente=m["komponente"])
        self.ausstehend = self._ausstehend(online, plan, neu_ordner)
        if beim_beenden:
            self.beim_beenden = True
            protokoll.info(f"Update: {update.stand_text(online)} geladen, wird beim Beenden eingespielt")
            self.f.meldung(f"{update.stand_text(online)} ist geladen und gesichert; es wird beim Beenden des "
                           "Programms eingespielt.")
            return True
        protokoll.info(f"Update: {update.stand_text(online)} geladen ({len(plan['neu'])} Dateien), Programm wird "
                       "zum Austauschen beendet")
        QMessageBox.information(self.f, "Update", f"{update.stand_text(online)} ist geladen "
                                f"({len(plan['neu'])} Dateien, {mb(plan['groesse'])}).\n\n"
                                f"{NAME} schließt jetzt alle Fenster, legt die Angebote ab, sichert die Daten, "
                                "tauscht die Dateien aus und startet neu.")
        if not self.beenden():
            self.ausstehend = None
            update.verwerfen(self.ordner)
            self.f.meldung("Update abgebrochen (Programm nicht beendet), nichts geändert.")
            return False
        return True

    def zuruecksetzen(self):
        """Vorige Version wiederherstellen (Wiederherstellungspunkt aus dem letzten Update, ohne Internet)."""
        vorige = update.vorige_version(self.ordner)
        if vorige is None:
            QMessageBox.information(self.f, "Vorige Version", "Es ist keine vorige Version gespeichert. Sie entsteht "
                                    "beim nächsten Update.")
            return False
        from .datenbank import SCHEMA_VERSION
        schema = vorige.get("schema")
        warnung = ("\n\nAchtung: Die vorige Version kennt ein älteres Datenbank-Schema. Danach bitte die Sicherung "
                   "„vor_update“ wiederherstellen (Daten und Sicherung → Sicherung wiederherstellen …); Eingaben seit dem Update "
                   "gehen dabei verloren." if isinstance(schema, int) and schema < SCHEMA_VERSION else "")
        antwort = QMessageBox.question(
            self.f, "Vorige Version", f"Installiert: {update.stand_text(self.lokal)}\nZurück auf: "
            f"{update.stand_text(vorige)}\n\nDas Programm sichert die Daten, schließt sich, tauscht die Dateien "
            f"zurück und startet neu.{warnung}", QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if antwort != QMessageBox.Yes:
            return False
        try:
            aus = update.zurueck_vorbereiten(self.ordner)
            _, fehler = self.f.db.sicherungen(zusatz="vor_update")
            if fehler:
                self.f.meldung(fehler, fehler=True)
        except (update.UpdateFehler, OSError) as e:
            update.verwerfen(self.ordner)
            QMessageBox.warning(self.f, "Vorige Version", str(e))
            return False
        self.quelle_obj = None
        self.quelle = "vorige Version"
        self.ausstehend = self._ausstehend(aus["online"], aus["plan"], aus["neu_ordner"], art="zurück")
        protokoll.info(f"Update: zurück auf {update.stand_text(aus['online'])}, Programm wird beendet")
        if not self.beenden():
            self.ausstehend = None
            update.verwerfen(self.ordner)
            return False
        return True

    def beenden(self):
        """Alles schließen, was den Austausch behindern kann: andere Fenster und Dialoge, laufende Prozesse (STEP-
        Messung), dann das Hauptfenster wie beim normalen Beenden (Abgleich, Sicherung; der Benutzer kann dort
        abbrechen), Hintergrund-Rechnungen abwarten, Ereignisschleife beenden. True = Programm wird beendet."""
        for w in QApplication.topLevelWidgets():
            if w is not self.f and w.isVisible():
                w.close()
        for p in self.f.findChildren(QProcess):
            if p.state() != QProcess.NotRunning:
                p.kill()
                p.waitForFinished(5000)
        if not self.f.close():
            return False
        hintergrund_abwarten()
        hilfsprozesse_beenden()
        QApplication.closeAllWindows()
        QApplication.quit()
        return True


def hintergrund_abwarten(namen=HINTERGRUND, sekunden=HINTERGRUND_WARTEN_S):
    """Laufende Hintergrund-Rechnungen (Threads mit diesen Namen) bis zu sekunden zu Ende rechnen lassen."""
    ende = time.monotonic() + sekunden
    for t in threading.enumerate():
        if t.name in namen and t.is_alive() and t is not threading.current_thread():
            t.join(max(0.0, ende - time.monotonic()))


def nach_beenden(ordner, ausstehend, starten=None, exe=None):
    """Nach dem Beenden (Datendatei zu, Sperre frei): Dateien austauschen. Gesperrte Dateien bis zu
    update.SPERR_WARTEN_S abwarten, dann Wiederholen/Abbrechen anbieten; bei Fehler ist alles zurückgestellt.
    Danach das Programm neu starten (neue oder bei Abbruch die alte Version). Ergebnis: 'ok', 'abgebrochen' oder
    'fehler'. starten(exe, argumente) ersetzt QProcess.startDetached (Tests)."""
    online, plan, neu_ordner = ausstehend["online"], ausstehend["plan"], ausstehend["neu_ordner"]
    from . import datenspeicher
    datenspeicher.alle_stoppen()        # PostgreSQL des PCs beenden: seine Programmdateien (pgsql) sind sonst belegt
    hilfsprozesse_beenden()
    fortschritt = QProgressDialog("Dateien werden ausgetauscht …", None, 0, 0)
    fortschritt.setWindowTitle(f"{NAME} – Update")
    fortschritt.setMinimumDuration(0)
    fortschritt.show()
    QApplication.processEvents()

    def warten(gesperrt, rest):
        fortschritt.setLabelText(f"Warte, bis {gesperrt[0]} frei ist … (noch {rest:.0f} s)\n"
                                 f"{update.sperr_grund(gesperrt[0], ordner)}")
        QApplication.processEvents()

    ergebnis, fehler = None, None
    while ergebnis is None:
        gesperrt = update.warten_bis_frei(ordner, plan, melden=warten)
        fehler = None
        if not gesperrt:
            fortschritt.setLabelText("Dateien werden ausgetauscht …")
            QApplication.processEvents()
            try:
                update.einspielen(ordner, online, plan, neu_ordner)
                ergebnis = "ok"
                break
            except update.DateiGesperrt as e:
                gesperrt = e.dateien
            except (update.UpdateFehler, OSError) as e:
                fehler = str(e)
        if gesperrt and update.nur_anleitungen(gesperrt):
            # nur die Anleitung hält jemand fest (PDF-Programm, Vorschau, Virenscanner): das Programm trotzdem
            # aktualisieren, die Anleitung tauscht der nächste Start (update.nachholen)
            protokoll.info("Update: Anleitung gesperrt, wird beim nächsten Start getauscht: " + ", ".join(
                f"{r} ({update.sperr_grund(r, ordner)})" for r in gesperrt))
            plan = update.zurueckstellen(ordner, plan, neu_ordner, online, gesperrt)
            continue
        if gesperrt:
            protokoll.info("Update: gesperrt " + "; ".join(f"{r} ({update.sperr_grund(r, ordner)})"
                                                            for r in gesperrt))
            fortschritt.hide()
            reste = update.programm_reste(ordner, gesperrt)
            if reste:
                # Prozesse dieses Programms halten die Dateien (Hilfsprozesse, hängendes zweites Fenster): nach
                # Rückfrage beenden und weiter (Update 0.9.439, Patrick 21.11.2026)
                antwort = QMessageBox.question(None, f"{NAME} – Update", reste_text(gesperrt, reste),
                                               QMessageBox.Yes | QMessageBox.Retry | QMessageBox.Cancel,
                                               QMessageBox.Yes)
                if antwort == QMessageBox.Yes:
                    beendet = update.prozesse_beenden(list(reste), ordner)
                    protokoll.info(f"Update: Programm-Prozesse beendet: {beendet} (von {sorted(reste)})")
                if antwort in (QMessageBox.Yes, QMessageBox.Retry):
                    fortschritt.show()
                    continue
                ergebnis = "abgebrochen"
                break
            antwort = QMessageBox.warning(
                None, f"{NAME} – Update", f"{update.sperr_text(gesperrt, ordner)}\n\nBitte schließen und „Wiederholen“ "
                "klicken. „Abbrechen“ startet die bisherige Version, es wurde nichts geändert.",
                QMessageBox.Retry | QMessageBox.Cancel, QMessageBox.Retry)
            if antwort == QMessageBox.Retry:
                fortschritt.show()
                continue
            ergebnis = "abgebrochen"
        else:
            protokoll.info("Update fehlgeschlagen: " + fehler)
            fortschritt.hide()
            QMessageBox.warning(None, f"{NAME} – Update", "Das Update ist nicht gelungen, die bisherige Version "
                                f"bleibt und startet wieder.\n\n{fehler}")
            ergebnis = "fehler"
    fortschritt.close()
    if ergebnis != "ok":
        update.verwerfen(ordner)
    protokoll.info(f"Update: {ergebnis}" + (f", jetzt {update.stand_text(online)}" if ergebnis == "ok" else ""))
    melden_ergebnis(ausstehend, ergebnis, fehler)
    if starten is None and getattr(sys, "frozen", False):
        starten = QProcess.startDetached
    if starten is not None:
        starten(exe or sys.executable, ["--nach-update", ergebnis])
    return ergebnis


def hilfsprozesse_beenden():
    """Hilfsprozesse für Schnittpläne und STEP-Gegenprobe (parallel.py, dieselbe .exe mit --optimierer) beenden. Sie
    bleiben sonst bis zum Programmende bereit, also auch während des Austauschs, und halten Programmdateien offen
    (Update 0.9.439: „_internal/base_library.zip geöffnet in Rohrlaser Angebotskalkulation“)."""
    parallel = sys.modules.get(f"{__package__}.parallel")
    if parallel is None:
        return
    try:
        parallel.beenden()
    except Exception as e:      # noqa: BLE001 – sonst meldet die Sperrprüfung die Prozesse
        protokoll.info(f"Update: Hilfsprozesse ließen sich nicht beenden: {e}")


def reste_text(gesperrt, reste):
    """Rückfrage, wenn Prozesse dieses Programms Programmdateien festhalten."""
    prozesse = ", ".join(f"Nr. {pid}" for pid in sorted(reste))
    dateien = ", ".join(list(gesperrt)[:3]) + (f" und {len(gesperrt) - 3} weitere" if len(gesperrt) > 3 else "")
    return (f"Im Hintergrund läuft noch {NAME} ({len(reste)} Prozess{'e' if len(reste) != 1 else ''}: {prozesse}) "
            f"und hält Programmdateien fest ({dateien}).\n\nMeist ist das ein Hilfsprozess oder ein hängengebliebenes "
            "Programmfenster ohne offene Eingaben.\n\n„Ja“ beendet diese Prozesse und setzt das Update fort. "
            "„Wiederholen“ prüft noch einmal (z. B. nachdem Sie ein offenes Fenster selbst geschlossen haben). "
            "„Abbrechen“ startet die bisherige Version, es wurde nichts geändert.")


def melden_ergebnis(ausstehend, ergebnis, fehler=None):
    """Ergebnis des Einspielens in den Verlauf dieses Platzes und als Rückmeldung in den Update-Ordner (der Admin
    sieht dort, welcher Platz welche Version hat). Fehler beim Schreiben zählen nicht."""
    online = ausstehend["online"]
    stand = online.get("stand") if ergebnis == "ok" else ausstehend.get("von")
    version = online.get("version") if ergebnis == "ok" else None
    update_quellen.verlauf_schreiben(ausstehend.get("verlauf"), art="eingespielt", ergebnis=ergebnis,
                                     von=ausstehend.get("von"), nach=online.get("stand"), quelle=ausstehend.get("quelle"),
                                     zurueck=ausstehend.get("art") == "zurück", fehler=fehler,
                                     update_id=online.get("update_id", ""), komponente=online.get("komponente", ""),
                                     benutzer=ausstehend.get("kuerzel") or "",
                                     signatur="gültig" if ausstehend.get("art") != "zurück" else "",
                                     rollback="" if ergebnis == "ok" else "alte Dateien zurückgestellt")
    if ausstehend.get("rueckmeldung"):
        update_verteilen.rueckmelden(ausstehend["rueckmeldung"], dict(
            kuerzel=ausstehend.get("kuerzel"), version=version, stand=stand, ergebnis=ergebnis,
            quelle=ausstehend.get("quelle"), fehler=fehler))
