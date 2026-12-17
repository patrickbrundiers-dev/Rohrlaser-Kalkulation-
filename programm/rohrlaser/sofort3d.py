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

from PySide6.QtCore import QCoreApplication, QObject, QProcess, QTimer, Signal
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
# wie step_vorschau3d.FEIN_HOECHSTENS (Test prüft Gleichheit): darüber gibt es kein feines Vorschaunetz
FEIN_HOECHSTENS = 400_000
DIENST_EINSTELLUNG = "step_vorschau_dienst"     # V6 (Entscheidung E3): Vorschau-Dienst warm halten, Vorgabe ja
DIENST_MIN = 10             # so viele Minuten nach dem letzten Auftrag bleibt der Dienst offen (~300 MB)


def an(db):
    """Vorschau eingeschaltet (Einstellung step_3d_vorschau, Vorgabe ja)."""
    try:
        return (db.einstellung(EINSTELLUNG) or "ja") != "nein"
    except Exception:       # noqa: BLE001 – ohne Datenbank: Vorgabe
        return True


def vorschau_dateien(dateien):
    """Dateien, für die es eine Vorschau gibt (STEP/IGES, OpenCascade); andere Formate kommen mit der Messung."""
    return [str(d) for d in dateien if Path(d).suffix.lower() in ENDUNGEN]


def befehl(mess_befehl, dateien, ordner, cache=None, stufen=("grob", "fein")):
    """Aufruf des Vorschau-Prozesses (dieselbe STEP-Import.exe wie die Messung)."""
    liste = Path(ordner) / "vorschau_liste.txt"
    liste.write_text("\n".join(str(d) for d in dateien), encoding="utf-8")
    return list(mess_befehl) + ["--vorschau", str(Path(ordner) / "netze"), "--liste", str(liste)] \
        + (["--cache", str(cache)] if cache else []) \
        + (["--stufen", ",".join(stufen)] if tuple(stufen) != ("grob", "fein") else [])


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

    def __init__(self, mess_befehl, dateien, cache=None, parent=None, stufen=("grob", "fein")):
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
        b = befehl(mess_befehl, self.dateien, self.ordner, cache, stufen)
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


def _db_von(obj):
    """Datenbank des Aufrufers (Attribut db am Objekt oder an einem seiner Eltern) oder None."""
    for _ in range(10):
        if obj is None:
            return None
        db = getattr(obj, "db", None)
        if db is not None:
            return db
        obj = obj.parent() if hasattr(obj, "parent") and callable(obj.parent) else None
    return None


def dienst_an(db):
    """Vorschau-Dienst eingeschaltet (Einstellung step_vorschau_dienst, Vorgabe ja; ohne Datenbank ja)."""
    if db is None:
        return True
    try:
        return (db.einstellung(DIENST_EINSTELLUNG) or "ja") != "nein"
    except Exception:       # noqa: BLE001 – ohne Datenbank: Vorgabe
        return True


class VorschauDienst(QObject):
    """Ein offener Vorschau-Prozess für alle Klicks (Plan „STEP sofort beim Klick anzeigen“ V6, E3): erst beim ersten
    Klick gestartet, nach DIENST_MIN Minuten ohne Auftrag beendet. Spart je Klick Prozessstart und Laden von
    OpenCascade. Ein Auftrag nach dem anderen; wird ein laufender Auftrag abgebrochen (anderer Klick), endet der
    Prozess und der nächste Klick startet ihn neu (sonst müsste er warten)."""
    zeile = Signal(object)          # VORSCHAU-dict
    fertig = Signal(int)            # Auftrag nr fertig
    ende = Signal()                 # Prozess beendet

    def __init__(self, mess_befehl):
        super().__init__()
        self.befehl = list(mess_befehl)
        self.ordner = Path(tempfile.mkdtemp(prefix="vorschau_dienst_"))
        self.nr = 0
        self.offen = []             # Aufträge in Arbeit (nr)
        self.verworfen = set()      # Aufträge, auf die keiner mehr wartet (rechnen zu Ende, außer es kommt ein neuer)
        self._rest = b""
        self.uhr = QTimer(self)
        self.uhr.setSingleShot(True)
        self.uhr.timeout.connect(self.stoppen)
        self.proz = QProcess(self)
        self.proz.readyReadStandardOutput.connect(self._lesen)
        self.proz.finished.connect(self._zu)
        self.proz.errorOccurred.connect(lambda _: self._zu())
        umgebung = self.proz.processEnvironment()
        umgebung.insert("PYTHONIOENCODING", "utf-8")
        self.proz.setProcessEnvironment(umgebung)
        self.proz.start(self.befehl[0], self.befehl[1:] + ["--vorschau", str(self.ordner), "--dienst"])
        self.uhr.start(DIENST_MIN * 60_000)

    def laeuft(self):
        return self.proz.state() != QProcess.NotRunning

    def frei(self):
        """Kann ein neuer Auftrag sofort beginnen? Nein, solange ein verworfener Auftrag noch rechnet."""
        return not any(nr in self.verworfen for nr in self.offen)

    def auftrag(self, pfad, cache, stufen):
        """Auftrag senden. Ergebnis: Nummer (in VORSCHAU-Zeilen und fertig)."""
        self.nr += 1
        self.offen.append(self.nr)
        self.uhr.stop()
        z = json.dumps(dict(nr=self.nr, datei=str(pfad), cache=str(cache) if cache else None, stufen=list(stufen)))
        self.proz.write((z + "\n").encode("utf-8"))
        return self.nr

    def _lesen(self):
        daten = self._rest + bytes(self.proz.readAllStandardOutput())
        *zeilen, self._rest = daten.split(b"\n")
        for z in zeilen:
            z = z.decode("utf-8", "replace").strip()
            if z.startswith("DIENST "):
                try:
                    d = json.loads(z[7:])
                except ValueError:
                    continue
                if "fertig" in d:
                    nr = d["fertig"]
                    self.verworfen.discard(nr)
                    if nr in self.offen:
                        self.offen.remove(nr)
                    if not self.offen:
                        self.uhr.start(DIENST_MIN * 60_000)
                    self.fertig.emit(nr)
                continue
            d = zeile_lesen(z)
            if d is not None and d.get("nr") in self.verworfen:
                try:
                    Path(d.get("netz") or "").unlink()      # keiner holt es ab
                except OSError:
                    pass
            elif d is not None:
                self.zeile.emit(d)

    def _zu(self, *_):
        self.offen, self.verworfen = [], set()
        try:
            self.ende.emit()
        except RuntimeError:        # Programmende: Objekt schon abgebaut
            pass

    def stoppen(self):
        """Dienst beenden (Zeit um, Abbruch eines laufenden Auftrags, Programmende)."""
        self.uhr.stop()
        if self.proz.state() != QProcess.NotRunning:
            self.proz.write(b"ende\n")
            self.proz.closeWriteChannel()
            if not self.proz.waitForFinished(1500):
                self.proz.kill()
                self.proz.waitForFinished(3000)
        shutil.rmtree(self.ordner, ignore_errors=True)


_dienst = {"d": None}


def dienst_holen(mess_befehl):
    """Laufenden Vorschau-Dienst für diesen Messbefehl oder einen neuen."""
    d = _dienst["d"]
    if d is not None and (not d.laeuft() or d.befehl != list(mess_befehl) or not d.frei()):
        d.stoppen()             # tot, anderes Programm oder rechnet noch an einem verworfenen Auftrag: neu starten
        d = None
    if d is None:
        d = _dienst["d"] = VorschauDienst(mess_befehl)
        app = QCoreApplication.instance()
        if not _dienst.get("haken"):    # beim Programmende nicht offen lassen (auch ohne app.exec, z. B. Tests)
            if app is not None:
                app.aboutToQuit.connect(dienst_stoppen)
            import atexit
            atexit.register(dienst_stoppen)
            _dienst["haken"] = True
    return d


def dienst_stoppen():
    """Programmende/Einstellung aus/Tests: Dienst beenden."""
    d, _dienst["d"] = _dienst["d"], None
    if d is not None:
        d.stoppen()


class DienstLauf(QObject):
    """Ein Auftrag an den Vorschau-Dienst mit derselben Schnittstelle wie VorschauLauf (netz_da, meldung, fertig,
    laeuft, beenden)."""
    netz_da = Signal(int, str, object, object)
    meldung = Signal(int, str, str)
    fertig = Signal()

    def __init__(self, mess_befehl, pfad, cache=None, parent=None, stufen=("grob", "fein")):
        super().__init__(parent)
        self.dienst = dienst_holen(mess_befehl)
        self.aktiv = True
        self.dienst.zeile.connect(self._zeile)
        self.dienst.fertig.connect(self._fertig)
        self.dienst.ende.connect(self._ende)
        self.nr = self.dienst.auftrag(pfad, cache, stufen)

    def laeuft(self):
        return self.aktiv

    def _zeile(self, d):
        if not self.aktiv or d.get("nr") != self.nr:
            return
        stufe = d.get("stufe") or ""
        if d.get("fehler"):
            self.meldung.emit(self.nr, stufe, str(d["fehler"]))
            return
        erg = vorschau_netz.netz_lesen(d.get("netz") or "")
        try:
            Path(d.get("netz") or "").unlink()      # der Dienst-Ordner wächst sonst mit jedem Klick
        except OSError:
            pass
        if erg is None:
            self.meldung.emit(self.nr, stufe, "Vorschaunetz nicht lesbar")
            return
        kopf, netz = erg
        self.netz_da.emit(self.nr, stufe, netz, dict(kopf, s=d.get("s"), speicher=d.get("speicher"),
                                                       datei=d.get("datei")))

    def _fertig(self, nr):
        if self.aktiv and nr == self.nr:
            self._loesen()
            self.fertig.emit()

    def _ende(self):
        if self.aktiv:              # Dienst abgestürzt: wie ein Prozess ohne (weiteres) Ergebnis
            self._loesen()
            self.fertig.emit()

    def _loesen(self):
        self.aktiv = False
        for sig, slot in ((self.dienst.zeile, self._zeile), (self.dienst.fertig, self._fertig),
                          (self.dienst.ende, self._ende)):
            try:
                sig.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def beenden(self):
        """Abbruch (anderer Klick, Fenster zu, Messung fertig): läuft der Auftrag noch, rechnet der Dienst ihn zu Ende
        (meist nur noch das feine Netz, der Dienst bleibt warm). Kommt vorher ein neuer Auftrag, startet der Dienst
        neu (dienst_holen), damit der nicht hinter dem verworfenen warten muss."""
        if self.aktiv:
            self._loesen()
            if self.nr in self.dienst.offen:
                self.dienst.verworfen.add(self.nr)


def cache_von(db):
    """Zwischenspeicher-Ordner der Messung (dort liegen auch die Vorschaunetze vorschau_<Schlüssel>) oder None, wenn der
    Zwischenspeicher aus ist oder es keine Datenbank gibt (Plan „STEP sofort beim Klick anzeigen“ V1)."""
    if db is None:
        return None
    try:
        from . import anfrage_vorab, step_einstellungen
        return anfrage_vorab.cache_aus(step_einstellungen.mess_argumente(db))
    except Exception:       # noqa: BLE001 – ohne Speicher wird eben neu gerechnet
        from . import protokoll
        protokoll.warnung("Sofort-Bild: Zwischenspeicher-Ordner nicht bestimmbar")
        return None


def _mb(pfad):
    try:
        return Path(pfad).stat().st_size / 1e6
    except OSError:
        return 0.0


class SofortBild(QObject):
    """Sofort-Bild einer STEP/IGES-Datei für jede Klickstelle (Plan „STEP sofort beim Klick anzeigen“, Patrick
    17.12.2026, Pakete V0/V1): STEP-Viewer, Anhang-Vorschau (Anfragen, Austauschordner, Dokumentenablage), Position
    „Im STEP-Viewer öffnen“. Weg: Vorschau-Prozess (grob, dann fein) mit dem Zwischenspeicher der Messung.

    Signale: bild(stufe, netz, kopf) je Netz (stufe „grob“ | „fein“), fehler(text) wenn es keine Vorschau gibt (dann
    zeigt der Aufrufer wie bisher das Netz der Messung). Das Netz ist nur Bild (Schlüssel „vorschau“: Messen gesperrt).

    Messpunkt (V0): gezeigt(stufe) nach dem Anzeigen aufrufen; nach dem ersten gezeichneten Bild steht im tempo.log
    „Messung STEP-Bild N s | Stelle, Weg, Teilzeiten, Datei“. start = Zeitpunkt des Klicks (perf_counter)."""
    bild = Signal(str, object, object)
    fehler = Signal(str)

    def __init__(self, mess_befehl, pfad, cache=None, parent=None, stelle="", start=None):
        super().__init__(parent)
        self.pfad = Path(pfad)
        self.stelle = stelle or "STEP"
        self.start = time.perf_counter() if start is None else start
        self.weg = None             # „Vorschau-Prozess“ bzw. „Speicher“ (Prozess mit Treffer im Vorschau-Speicher)
        self.teile = {}             # Teilzeiten für die Messzeile
        self.gemeldet = False
        self.lauf = None
        self._fehler_gemeldet = False
        self._beendet = False
        if mess_befehl is None or not vorschau_dateien([self.pfad]):
            QTimer.singleShot(0, lambda: self.fehler.emit("keine Vorschau für dieses Format"))
            return
        from . import vorab_netz
        vorab_netz.pause()          # der Klick geht vor: kein neuer Hintergrund-Durchgang (V4)
        # V3: Treffer im Vorschau-Speicher direkt lesen (ohne Prozess); fein bevorzugt, grob genügt fürs erste Bild
        stufen = ("grob", "fein")
        uhr = time.perf_counter()
        for stufe in ("fein", "grob"):
            erg = vorschau_netz.speicher_direkt(cache, self.pfad, stufe, mess_befehl[0])
            if erg is not None:
                kopf, netz = erg
                self.teile.update(speicher_s=time.perf_counter() - uhr, dreiecke=kopf.get("dreiecke"),
                                  netz_da_s=time.perf_counter() - self.start)
                self.weg = "Speicher"
                QTimer.singleShot(0, lambda st=stufe, n=netz, k=dict(kopf, speicher=True): self._direkt(st, n, k))
                if stufe == "fein" or (kopf.get("dreiecke") or 0) * 8 > FEIN_HOECHSTENS:
                    return          # nichts mehr zu rechnen (feines Netz da bzw. bei sehr großen Modellen ausgelassen)
                stufen = ("fein",)  # grob ist da: der Prozess rechnet nur noch das feine Netz
                break
        self._auftrag = (mess_befehl, cache, stufen)
        self._starten(dienst_an(_db_von(parent)))

    def _starten(self, dienst):
        mess_befehl, cache, stufen = self._auftrag
        if dienst:
            self.lauf = DienstLauf(mess_befehl, self.pfad, cache, self, stufen=stufen)
        else:
            self.lauf = VorschauLauf(mess_befehl, [self.pfad], cache, self, stufen=stufen)
        self.lauf.netz_da.connect(self._netz_da)
        self.lauf.meldung.connect(self._meldung)
        self.lauf.fertig.connect(self._fertig)

    def _direkt(self, stufe, netz, kopf):
        if self._beendet:
            return
        self.bild.emit(stufe, netz, kopf)

    def fertig_oder_fehler(self):
        """Tests/Aufrufer: kommt von diesem Sofort-Bild nichts mehr (Prozess zu Ende oder beendet)?"""
        return self.lauf is None or not self.lauf.laeuft()

    def _fertig(self):
        if self.lauf is None or self.sender() is not self.lauf:
            return
        if isinstance(self.lauf, DienstLauf) and "netz_da_s" not in self.teile and not self._fehler_gemeldet \
                and not self._beendet:
            from . import protokoll         # Dienst ohne Ergebnis beendet (Absturz): einmal als eigener Prozess
            protokoll.warnung(f"Vorschau-Dienst ohne Ergebnis für {self.pfad.name}: eigener Vorschau-Prozess")
            self._starten(False)
            return
        if "netz_da_s" not in self.teile and not self._fehler_gemeldet:
            self._fehler_gemeldet = True
            self.fehler.emit("Vorschau-Prozess ohne Ergebnis")

    def _netz_da(self, nr, stufe, netz, kopf):
        if self.lauf is None or self.sender() is not self.lauf:
            return
        if "netz_da_s" not in self.teile:
            jetzt = time.perf_counter() - self.start
            self.teile["netz_da_s"] = jetzt
            s = kopf.get("s")
            if isinstance(s, (int, float)):
                self.teile["prozessstart_s"] = max(jetzt - s, 0.0)
            speicher = bool(kopf.get("speicher"))
            self.teile["lesen_s"] = None if speicher else kopf.get("lesen_s")
            self.teile["netz_s"] = None if speicher else kopf.get("netz_s")
            self.teile["dreiecke"] = kopf.get("dreiecke")
            art = "Dienst" if isinstance(self.lauf, DienstLauf) else "Prozess"
            self.weg = f"Speicher über {art}" if speicher else f"Vorschau-{art}"
        self.bild.emit(stufe, netz, kopf)

    def _meldung(self, nr, stufe, text):
        if self.lauf is None or self.sender() is not self.lauf:
            return
        if "netz_da_s" in self.teile or self._fehler_gemeldet:
            return                  # die grobe Vorschau bleibt bzw. Fehler schon gemeldet
        self._fehler_gemeldet = True
        self.fehler.emit(text)

    def gezeigt(self, stufe=""):
        """Aufrufer hat das Netz angezeigt: nach dem Zeichnen (nächster Durchlauf der Ereignisschleife) einmal die
        Messzeile schreiben. Ergebnis: None."""
        if self.gemeldet:
            return
        self.gemeldet = True
        bis_netz = self.teile.get("netz_da_s") or 0.0
        QTimer.singleShot(0, lambda: self._melden(stufe, bis_netz))

    def _melden(self, stufe, bis_netz):
        from . import tempo
        gesamt = time.perf_counter() - self.start
        self.teile["zeichnen_s"] = max(gesamt - bis_netz, 0.0)
        self.teile["gesamt_s"] = gesamt
        self.zeile = tempo.messung("STEP-Bild", gesamt, messzeile(self.stelle, self.weg, stufe, self.teile,
                                                                  self.pfad))

    def beenden(self):
        self._beendet = True
        if self.lauf is not None:
            self.lauf.beenden()
            self.lauf = None


def messzeile(stelle, weg, stufe, teile, pfad):
    """Details der tempo-Zeile „Messung STEP-Bild“ (V0): Stelle, Weg, Teilzeiten, Datei mit Größe."""
    def z(k):
        v = teile.get(k)
        return f"{v:.2f} s" if isinstance(v, (int, float)) else "–"
    return (f"{stelle}, Weg {weg or '–'}, {stufe or '–'}, Speicher {z('speicher_s')}, "
            f"Prozessstart {z('prozessstart_s')}, Lesen {z('lesen_s')}, "
            f"Netz {z('netz_s')}, bis Netz {z('netz_da_s')}, Zeichnen {z('zeichnen_s')}, "
            f"{teile.get('dreiecke') or 0} Dreiecke, {Path(pfad).name} {_mb(pfad):.2f} MB")


def bild_holen(mess_befehl, pfad, cache=None, parent=None, stelle="", start=None):
    """Sofort-Bild starten (siehe SofortBild). Ergebnis: das SofortBild (Signale bild/fehler, beenden())."""
    return SofortBild(mess_befehl, pfad, cache, parent, stelle, start)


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
