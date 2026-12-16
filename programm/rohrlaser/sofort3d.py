"""Sofortige 3D-Vorschau beim STEP-Import (Entwicklungsauftrag Patrick 01.12.2026 „STEP-Import mit sofortiger
3D-Vorschau und progressiver Geometrieverarbeitung“).

Bisher war das Bauteil erst zu sehen, wenn die ganze Messung fertig war. Jetzt startet neben der Messung ein kleiner
Vorschau-Prozess (STEP-Import.exe --vorschau, step_messung/step_vorschau3d.py): er liest die Datei, rechnet ein grobes
Dreiecksnetz und gleich danach ein feineres. Das Programm zeigt das grobe Netz sofort und tauscht es gegen das feine,
ohne den Blick zurückzusetzen. Die Messung läuft unverändert daneben weiter (eigener Prozess, Messwerte bitgleich).

Trennung (Abschnitt 8 des Auftrags): Das Vorschaunetz ist nur Bild. Es kommt nie in die Messwerte, die 3D-Ansicht
sperrt darauf Messen und Teil messen (Ansicht3D.nur_bild), und die Anzeige sagt „Vorschau – Messung läuft“. Erst der
Prüfdialog bzw. der STEP-Viewer zeigt nach der Messung die gemessenen Teile.

VorschauLauf: Prozess starten, Zeilen lesen, Netze laden (vorschau_netz.netz_lesen prüft sie), Signal netz_da.
Jeder Lauf hat eine eigene Nummer (Generation): Meldungen eines beendeten oder ersetzten Laufs werden verworfen.
beenden(): Prozess beenden (Abbruch = Prozess weg, damit ist auch sein Speicher frei) und den Ordner löschen.

ImportFenster: Fortschrittsfenster des STEP-Imports mit dieser Vorschau. Es verhält sich nach außen wie der bisherige
QProgressDialog (setLabelText, setValue, canceled, close …), damit der Messablauf (AngebotSeite._messen) gleich
bleibt.
"""
import json
import shutil
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout)

from . import stil
from . import vorschau_netz

EINSTELLUNG = "step_3d_vorschau"
ENDUNGEN = (".step", ".stp", ".igs", ".iges")
HINWEIS = ("Vorschau: nur Darstellung. Maße, Konturen, Schneidweg und Preis kommen aus der Messung, die gerade "
           "läuft.")
# Zustände (Abschnitt 5.2): Text für den Kopf des Fensters
PRUEFEN = "Datei wird geprüft"
EINLESEN = "STEP-Geometrie wird eingelesen, Vorschau wird erzeugt"
GEZEIGT = "Modell wird angezeigt (Vorschau), präzise Geometrieanalyse läuft"
FEIN = "Modell wird angezeigt (feine Vorschau), präzise Geometrieanalyse läuft"
OHNE = "Keine Vorschau möglich, präzise Geometrieanalyse läuft"
_lauf_nr = [0]
# Große Vorschau-Modelle „Schattiert“ zeichnen: die Kantenberechnung kostet beim ersten Bild ein Vielfaches (gemessen
# 74.000 Dreiecke: Mit Kanten 6,1 s, Schattiert 1,3 s); danach gilt wieder die Darstellung des Benutzers
SCHATTIERT_AB = 20_000


def an(db):
    """Vorschau eingeschaltet (Einstellung step_3d_vorschau, Vorgabe ja)."""
    try:
        return (db.einstellung(EINSTELLUNG) or "ja") != "nein"
    except Exception:       # noqa: BLE001 – ohne Datenbank: Vorgabe
        return True


def vorschau_dateien(dateien):
    """Dateien, für die es eine Vorschau gibt (STEP/IGES, OpenCascade); andere Formate kommen mit der Messung."""
    return [str(d) for d in dateien if Path(d).suffix.lower() in ENDUNGEN]


def befehl(mess_befehl, dateien, ordner, cache=None):
    """Aufruf des Vorschau-Prozesses (dieselbe STEP-Import.exe wie die Messung)."""
    liste = Path(ordner) / "vorschau_liste.txt"
    liste.write_text("\n".join(str(d) for d in dateien), encoding="utf-8")
    return list(mess_befehl) + ["--vorschau", str(Path(ordner) / "netze"), "--liste", str(liste)] \
        + (["--cache", str(cache)] if cache else [])


def zeile_lesen(z):
    """Eine Ausgabezeile des Vorschau-Prozesses als dict, sonst None."""
    if not z.startswith("VORSCHAU "):
        return None
    try:
        d = json.loads(z[9:])
    except ValueError:
        return None
    return d if isinstance(d, dict) and isinstance(d.get("nr"), int) else None


def zeigen(fenster3d, netz, titel, info="", kamera_behalten=False):
    """Vorschaunetz in einer Ansicht3DMitKnoepfen zeigen; große Modelle schattiert (die vorige Darstellung merkt sich
    die Ansicht in _darstellung_vor_vorschau, ende() stellt sie zurück)."""
    from .ansicht3d import SCHATTIERT
    a = fenster3d.ansicht
    n = sum(len(v) for v in (netz.get("t") or {}).values()) // 3
    if n > SCHATTIERT_AB and a.darstellung != SCHATTIERT:
        if getattr(a, "_darstellung_vor_vorschau", None) is None:
            a._darstellung_vor_vorschau = a.darstellung
        a.darstellung_setzen(SCHATTIERT)
    fenster3d.setzen(netz, titel, info, kamera_behalten=kamera_behalten)


def ende(fenster3d):
    """Nach der Vorschau: Darstellung des Benutzers zurück (falls zeigen() sie für ein großes Modell umgestellt hat)."""
    a = fenster3d.ansicht
    vorher = getattr(a, "_darstellung_vor_vorschau", None)
    if vorher is not None:
        a._darstellung_vor_vorschau = None
        a.darstellung_setzen(vorher)
        fenster3d.leiste.stand()


class VorschauLauf(QObject):
    """Vorschau-Prozess für eine Liste von Dateien. Signale: netz_da(nr, stufe, netz, kopf) je gültigem Netz,
    meldung(nr, stufe, text) bei Fehler/ausgelassener Stufe, fertig() wenn der Prozess endet."""
    netz_da = Signal(int, str, object, object)
    meldung = Signal(int, str, str)
    fertig = Signal()

    def __init__(self, mess_befehl, dateien, cache=None, parent=None):
        super().__init__(parent)
        _lauf_nr[0] += 1
        self.nummer = _lauf_nr[0]           # Generation: nur Meldungen dieses Laufs gelten
        self.dateien = [str(d) for d in dateien]
        self.ordner = Path(tempfile.mkdtemp(prefix="vorschau3d_"))
        self.aktiv = True
        self.zeiten = {}                    # (nr, stufe) -> Sekunden seit Start (Messreihe, Leistungsanzeige)
        self.start = time.monotonic()
        self._rest = b""
        self.proz = QProcess(self)
        self.proz.readyReadStandardOutput.connect(self._lesen)
        self.proz.finished.connect(self._zu_ende)
        self.proz.errorOccurred.connect(lambda _: self._zu_ende())
        umgebung = self.proz.processEnvironment()
        umgebung.insert("PYTHONIOENCODING", "utf-8")
        self.proz.setProcessEnvironment(umgebung)
        b = befehl(mess_befehl, self.dateien, self.ordner, cache)
        self.proz.start(b[0], b[1:])

    def laeuft(self):
        return self.aktiv and self.proz.state() != QProcess.NotRunning

    def _lesen(self):
        if not self.aktiv:
            return
        daten = self._rest + bytes(self.proz.readAllStandardOutput())
        *zeilen, self._rest = daten.split(b"\n")
        for z in zeilen:
            d = zeile_lesen(z.decode("utf-8", "replace").strip())
            if d is None or not self.aktiv:
                continue
            stufe = d.get("stufe") or ""
            if d.get("fehler"):
                self.meldung.emit(d["nr"], stufe, str(d["fehler"]))
                continue
            erg = vorschau_netz.netz_lesen(d.get("netz") or "")
            if erg is None:             # unvollständig oder beschädigt: nie zeigen
                self.meldung.emit(d["nr"], stufe, "Vorschaunetz nicht lesbar")
                continue
            kopf, netz = erg
            kopf = dict(kopf, s=d.get("s"), speicher=d.get("speicher"), datei=d.get("datei"))
            self.zeiten[(d["nr"], stufe)] = time.monotonic() - self.start
            self.netz_da.emit(d["nr"], stufe, netz, kopf)

    def _zu_ende(self, *_):
        if self.aktiv:
            self._lesen()
            self.fertig.emit()

    def beenden(self):
        """Abbrechen bzw. aufräumen: Prozess beenden, Ordner löschen; spätere Meldungen werden verworfen."""
        self.aktiv = False
        if self.proz.state() != QProcess.NotRunning:
            self.proz.kill()
            self.proz.waitForFinished(3000)
        shutil.rmtree(self.ordner, ignore_errors=True)


class ImportFenster(QDialog):
    """Fortschritt des STEP-Imports mit sofortiger 3D-Vorschau. API wie QProgressDialog, soweit der Messablauf sie
    braucht: setLabelText, setValue, setMaximum, setWindowModality, setMinimumDuration, canceled, wasCanceled, close.
    Die Vorschau ist drehbar, zoombar und verschiebbar; Messen ist gesperrt (nur Bild)."""
    canceled = Signal()

    def __init__(self, text, abbrechen_text, minimum, maximum, parent=None):
        super().__init__(parent)
        from .ansicht3d import Ansicht3DMitKnoepfen
        self.setWindowTitle("STEP-Import")
        self._abgebrochen = False
        self._zu = False
        self.lauf = None
        self.netze = {}         # nr -> (stufe, netz, kopf)
        self.meldungen = {}     # nr -> Text
        self.gezeigt = None     # (nr, stufe)
        self.erstes_bild_s = None
        self._start = time.monotonic()
        lay = QVBoxLayout(self)
        self.zustand = QLabel(PRUEFEN)
        stil.textrolle(self.zustand, fett=True)
        lay.addWidget(self.zustand)
        self.text = QLabel(text)
        self.text.setWordWrap(True)
        lay.addWidget(self.text)
        self.balken = QProgressBar()
        self.balken.setRange(minimum, maximum)
        lay.addWidget(self.balken)
        kopf = QHBoxLayout()
        self.datei_wahl = QComboBox()
        self.datei_wahl.setToolTip("Vorschau dieser Datei zeigen")
        self.datei_wahl.currentIndexChanged.connect(self._datei_gewaehlt)
        self.datei_wahl.setVisible(False)
        kopf.addWidget(self.datei_wahl, 1)
        lay.addLayout(kopf)
        self.ansicht = Ansicht3DMitKnoepfen()
        self.ansicht.setMinimumSize(560, 360)
        self.ansicht.setzen(None, "", "")
        lay.addWidget(self.ansicht, 1)
        self.hinweis = QLabel(HINWEIS)
        self.hinweis.setWordWrap(True)
        self.hinweis.setObjectName("warntext")
        lay.addWidget(self.hinweis)
        unten = QHBoxLayout()
        unten.addStretch(1)
        self.abbrechen = QPushButton(abbrechen_text or "Abbrechen")
        self.abbrechen.setToolTip("Import abbrechen: Messung und Vorschau werden beendet; schon gemessene Dateien "
                                  "können übernommen werden")
        self.abbrechen.clicked.connect(self.cancel)
        unten.addWidget(self.abbrechen)
        lay.addLayout(unten)
        self.resize(760, 620)
        self._zeigen_nach = QTimer(self)
        self._zeigen_nach.setSingleShot(True)
        self._zeigen_nach.timeout.connect(self._jetzt_zeigen)
        self._zeigen_nach.start(300)
        self._balken_stellen()

    # ---------------------------------------------------------------- QProgressDialog-API
    def setLabelText(self, text):
        self.text.setText(text)

    def labelText(self):
        return self.text.text()

    def setValue(self, wert):
        self.balken.setValue(wert)

    def value(self):
        return self.balken.value()

    def setMaximum(self, n):
        self.balken.setMaximum(n)
        self._balken_stellen()

    def setRange(self, a, b):
        self.balken.setRange(a, b)
        self._balken_stellen()

    def _balken_stellen(self):
        """Prozent nur mit belastbarem Fortschritt (mehrere Dateien); eine Datei: laufender Balken ohne Zahl."""
        if self.balken.maximum() <= 1:
            self.balken.setRange(0, 0)

    def setMinimumDuration(self, ms):
        self._zeigen_nach.start(max(0, int(ms)))

    def wasCanceled(self):
        return self._abgebrochen

    def cancel(self):
        if self._abgebrochen:
            return
        self._abgebrochen = True
        self.zustand.setText("Import wird abgebrochen …")
        self.canceled.emit()

    def _jetzt_zeigen(self):
        if not self._zu and not self.isVisible():
            self.show()

    def reject(self):           # Esc / Fenster schließen = Abbrechen (wie QProgressDialog)
        if self._zu:            # close() vom Messablauf: QDialog schließt über reject
            super().reject()
            return
        self.cancel()

    def closeEvent(self, e):
        if not self._zu:
            self.cancel()
            e.ignore()
            return
        super().closeEvent(e)

    def close(self):
        """Fenster schließen und Vorschau beenden (Messung fertig oder abgebrochen)."""
        self._zu = True
        self._zeigen_nach.stop()
        self.vorschau_beenden()
        return super().close()

    # ---------------------------------------------------------------- Vorschau
    def vorschau_starten(self, mess_befehl, dateien, cache=None):
        dateien = vorschau_dateien(dateien)
        if not dateien:
            self.zustand.setText(OHNE)
            self.ansicht.setzen(None, "", "Für diese Dateien gibt es keine Vorschau; das Modell kommt mit der Messung.")
            return None
        self.zustand.setText(EINLESEN)
        self.ansicht.setzen(None, "", "Die Datei wird eingelesen, die Vorschau erscheint gleich …")
        self._namen = [Path(d).name for d in dateien]
        self.lauf = VorschauLauf(mess_befehl, dateien, cache, self)
        self.lauf.netz_da.connect(self._netz_da)
        self.lauf.meldung.connect(self._meldung)
        return self.lauf

    def vorschau_beenden(self):
        if self.lauf is not None:
            self.lauf.beenden()

    def _netz_da(self, nr, stufe, netz, kopf):
        if self.lauf is None or self.sender() is not self.lauf or not self.lauf.aktiv:
            return                  # alter Lauf: verwerfen
        self.netze[nr] = (stufe, netz, kopf)
        if nr not in [self.datei_wahl.itemData(i) for i in range(self.datei_wahl.count())]:
            self.datei_wahl.blockSignals(True)
            self.datei_wahl.addItem(self._namen[nr - 1] if nr - 1 < len(self._namen) else f"Datei {nr}", nr)
            self.datei_wahl.blockSignals(False)
            self.datei_wahl.setVisible(len(self._namen) > 1)
        if self.gezeigt is None or self.gezeigt[0] == nr:
            self._anzeigen(nr)

    def _meldung(self, nr, stufe, text):
        if self.lauf is None or self.sender() is not self.lauf:
            return
        self.meldungen[nr] = text
        if stufe == "fein" and nr in self.netze:
            return                  # grobe Vorschau bleibt (z. B. feines Netz bei sehr großen Modellen ausgelassen)
        if self.gezeigt is None and nr == 1:
            self.zustand.setText(OHNE)
            self.ansicht.setzen(None, "", f"Keine Vorschau: {text}. Das Modell kommt mit der Messung.")

    def _datei_gewaehlt(self, i):
        nr = self.datei_wahl.itemData(i)
        if isinstance(nr, int) and nr in self.netze:
            self._anzeigen(nr, neu=True)

    def _anzeigen(self, nr, neu=False):
        stufe, netz, kopf = self.netze[nr]
        behalten = not neu and self.gezeigt is not None and self.gezeigt[0] == nr
        name = self._namen[nr - 1] if nr - 1 < len(self._namen) else ""
        n = kopf.get("koerper") or 0
        info = (f"Vorschau {'fein' if stufe == 'fein' else 'grob'}: {kopf.get('dreiecke', 0)} Dreiecke"
                + (f", {n} Körper" if n > 1 else "") + (" (aus dem Zwischenspeicher)" if kopf.get("speicher") else ""))
        zeigen(self.ansicht, netz, f"Vorschau – {name}", "", kamera_behalten=behalten)
        self.hinweis.setText(f"{info}. {HINWEIS}")
        self.gezeigt = (nr, stufe)
        self.zustand.setText(FEIN if stufe == "fein" else GEZEIGT)
        if self.erstes_bild_s is None:
            self.erstes_bild_s = time.monotonic() - self._start
            self._jetzt_zeigen()        # erstes Bild da: Fenster gleich zeigen
