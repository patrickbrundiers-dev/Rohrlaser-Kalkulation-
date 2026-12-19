"""Seite Fertigung → Auslastung der Kalkulation (Lückenplan Paket 5 Teil 2, Design „Eine Auslastung“).

Verbunden mit einer Auslastungs-Datenbank zeigt die Seite die Rohrlaser Auslastung selbst (AuslastungArbeitsbereich:
alle Reiter, dieselbe Bedienung wie im eigenen Programm, dieselben Zahlen). Nicht verbunden bleibt die bisherige
Prognose der Kalkulation (auslastung_ansicht.AuslastungAnsicht) mit dem Knopf „Mit Rohrlaser Auslastung
verbinden …“. Verbunden lässt sich die Prognose aus Angeboten weiter zuschalten (Knopf „Prognose aus Angeboten“),
bis Teil 3 einen gemeinsamen Schichtplan bringt.

Der Kern wird erst beim ersten Öffnen geladen; ein Fehler dabei steht als Meldung mit Diagnose auf der Seite, die
Kalkulation läuft weiter. Ist die Seite verdeckt, ruht der 5-Sekunden-Takt des Kerns (keine Arbeit im Hintergrund)."""
import traceback
from pathlib import Path

from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QTextBrowser,
                               QVBoxLayout, QWidget)

from . import auslastung_modul as M
from . import protokoll, stil

PROGNOSE, MODUL, FEHLER = 0, 1, 2


class AuslastungModulSeite(QWidget):
    def __init__(self, fenster, prognose, prognose_rahmen=None, heute=None, parent=None):
        """prognose: die bisherige AuslastungAnsicht (laden()); prognose_rahmen: das Widget, in dem sie steckt
        (z. B. ein Rollbereich), Vorgabe prognose selbst."""
        super().__init__(parent)
        self.f, self.db, self.heute = fenster, fenster.db, heute
        self.prognose = prognose
        self.adb = self.bereich = None
        self.fehler_text = ""
        self.kopf_text = QLabel("")
        self.kopf_text.setWordWrap(True)
        self.k_verbinden = QPushButton("Mit Rohrlaser Auslastung verbinden …")
        self.k_verbinden.setToolTip("Datenbank der Rohrlaser Auslastung wählen (Auslastung.db, auch im gemeinsamen "
                                    "Ordner, oder den Ordner der Auslastung mit Auslastung.ini). Danach zeigt diese "
                                    "Seite die Auslastung selbst: dieselben Aufträge, Plantafel und Zahlen.")
        self.k_verbinden.clicked.connect(lambda _=False: self.verbinden())
        self.k_prognose = QPushButton("Prognose aus Angeboten")
        self.k_prognose.setCheckable(True)
        self.k_prognose.setToolTip("Bisherige Sicht der Kalkulation: Laserzeit der beauftragten und verschickten "
                                   "Angebote je Woche mit dem Schichtkalender der Kalkulation. Ein zweiter Klick "
                                   "zeigt wieder die Auslastung.")
        self.k_prognose.toggled.connect(lambda an: self.prognose_zeigen(an))
        self.k_loesen = QPushButton("Verbindung lösen")
        self.k_loesen.setToolTip("Diese Seite zeigt wieder nur die Prognose der Kalkulation. Die Datenbank der "
                                 "Auslastung bleibt unverändert.")
        self.k_loesen.clicked.connect(lambda _=False: self.loesen())
        kopf = QHBoxLayout()
        kopf.setContentsMargins(4, 2, 4, 2)
        kopf.addWidget(self.kopf_text, 1)
        for k in (self.k_verbinden, self.k_prognose, self.k_loesen):
            kopf.addWidget(k)
        self.stapel = QStackedWidget()
        self.stapel.addWidget(prognose_rahmen or prognose)
        self.modul_halter = QWidget()
        self.modul_lay = QVBoxLayout(self.modul_halter)
        self.modul_lay.setContentsMargins(0, 0, 0, 0)
        self.stapel.addWidget(self.modul_halter)
        self.fehler = QTextBrowser()
        self.stapel.addWidget(self.fehler)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        lay.addLayout(kopf)
        lay.addWidget(self.stapel, 1)
        self._kopf()

    # ---------------------------------------------------------------- Zustand
    def verbunden(self):
        return M.ort(self.db) is not None

    def _kopf(self):
        pfad = M.ort(self.db)
        if pfad is None:
            self.kopf_text.setText("Prognose aus den Angeboten der Kalkulation. Mit der Rohrlaser Auslastung "
                                   "verbunden zeigt diese Seite die Auslastung selbst.")
        elif self.fehler_text:
            self.kopf_text.setText(f"<b style='color:{stil.umsetzen(stil.ROT)}'>Rohrlaser Auslastung lässt sich "
                                   f"nicht öffnen</b> ({pfad})")
        else:
            self.kopf_text.setText(f"Rohrlaser Auslastung {M.version()} · Datenbank {pfad}")
        self.k_verbinden.setVisible(pfad is None or bool(self.fehler_text))
        self.k_prognose.setVisible(pfad is not None)
        self.k_loesen.setVisible(pfad is not None)

    def laden(self):
        """Beim Öffnen der Seite: Auslastung laden (einmal) bzw. die Prognose rechnen."""
        if not self.verbunden() or self.k_prognose.isChecked():
            self.stapel.setCurrentIndex(PROGNOSE)
            self._kopf()
            self.prognose.laden()
            return PROGNOSE
        if self.bereich is None and not self._bauen():
            self.stapel.setCurrentIndex(FEHLER)
            self._kopf()
            return FEHLER
        self.stapel.setCurrentIndex(MODUL)
        self._kopf()
        self.bereich.laden()
        return MODUL

    def _bauen(self):
        pfad = M.ort(self.db)
        try:
            self.adb = M.oeffnen(pfad)
            from rl_auslastung.fenster import AuslastungArbeitsbereich     # Kern erst jetzt laden (Lazy Load)
            self.bereich = AuslastungArbeitsbereich(self.adb, self.heute, self._platz(), False, None, None,
                                                    parent=self.modul_halter, eingebettet=True,
                                                    db_merken=lambda p: M.ort_merken(self.db, p))
        except Exception as e:                    # noqa: BLE001 – nie die Kalkulation mitreißen (A-2026-005 Abschn. 11)
            if self.adb is not None:
                try:
                    self.adb.schliessen()
                except Exception as f:            # noqa: BLE001
                    protokoll.warnung(f"Auslastung: Datenbank nach Fehler nicht geschlossen: {f}")
            self.adb = self.bereich = None
            self.fehler_text = f"{type(e).__name__}: {e}"
            self.fehler.setHtml(
                "<h3>Die Rohrlaser Auslastung lässt sich nicht öffnen</h3>"
                f"<p>Datenbank: <b>{pfad}</b></p><p>Grund: {self.fehler_text}</p>"
                "<p>Liegt sie in einem gemeinsamen Ordner, ist er gerade erreichbar? Ist die eigenständige "
                "Auslastung neuer als diese Kalkulation? Über <i>Mit Rohrlaser Auslastung verbinden …</i> lässt "
                "sich ein anderer Ort wählen, <i>Prognose aus Angeboten</i> zeigt weiter die Sicht der "
                "Kalkulation.</p><p>Diagnose:</p><pre>" + traceback.format_exc()[-3000:] + "</pre>")
            return False
        self.fehler_text = ""
        self.modul_lay.addWidget(self.bereich)
        return True

    def _platz(self):
        """Ordner für die Platz-Einstellungen der Auslastung (Auslastung.ini dieses Platzes) neben den Daten."""
        pfad = getattr(self.db, "pfad", None)
        try:
            return Path(pfad).parent / "Auslastung-Platz" if pfad else Path.home() / "Rohrlaser-Auslastung"
        except TypeError:
            return Path.home() / "Rohrlaser-Auslastung"

    # ---------------------------------------------------------------- Knöpfe
    def verbinden(self, pfad=None):
        """Datenbank der Auslastung wählen und die Seite damit neu aufbauen. Ergebnis: Seite (MODUL/FEHLER)."""
        if pfad is None:
            pfad, _ = QFileDialog.getOpenFileName(self, "Datenbank der Rohrlaser Auslastung", "",
                                                  "Auslastung (*.db);;Alle Dateien (*)")
            if not pfad:
                return None
        self.schliessen()
        M.ort_merken(self.db, M.pfad_aus_wahl(pfad))
        self.k_prognose.setChecked(False)
        return self.laden()

    def loesen(self):
        self.schliessen()
        M.ort_merken(self.db, None)
        self.fehler_text = ""
        self.k_prognose.setChecked(False)
        return self.laden()

    def prognose_zeigen(self, an):
        if self.isVisible():
            self.laden()
        elif an:
            self.stapel.setCurrentIndex(PROGNOSE)

    # ---------------------------------------------------------------- Ressourcen
    def _takt(self, an):
        uhr = getattr(self.bereich, "uhr", None)
        if uhr is not None and an:
            uhr.start(5000)
        elif uhr is not None:
            uhr.stop()

    def showEvent(self, e):
        self._takt(True)
        super().showEvent(e)

    def hideEvent(self, e):
        self._takt(False)
        super().hideEvent(e)

    def schliessen(self):
        """Bereich entfernen und die Datenbank der Auslastung schließen (beim Lösen, Wechseln, Beenden)."""
        if self.bereich is not None:
            self._takt(False)
            self.modul_lay.removeWidget(self.bereich)
            self.bereich.setParent(None)
            self.bereich.deleteLater()
            self.adb = self.bereich.db             # nach „Datenbank an anderem Ort“ die jetzt offene
            self.bereich = None
        if self.adb is not None:
            try:
                self.adb.schliessen()
            except Exception as f:                # noqa: BLE001
                protokoll.warnung(f"Auslastung: Datenbank nicht geschlossen: {f}")
            self.adb = None
