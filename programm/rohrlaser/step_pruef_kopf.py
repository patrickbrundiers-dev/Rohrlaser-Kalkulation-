"""Kopf des STEP-Prüfdialogs (Masterplan STEP-Import-Dialog, Paket S2, 16.12.2026).

- Statuschips der Erkennung oben (Alle · Zu prüfen · Nicht übernehmbar · Sicher, mit Zahl; Klick filtert die Liste),
  statt der Zeile „Erkennung: …“ mit Häkchen „Nur zu prüfende“ unten in der Werteleiste
- Aufgabenband: die einzelnen Hinweiszeilen (Knickrahmen möglich, Aufteilen, Profil fehlt, langsame Teile, doppelte
  Artikelnummern) stehen in EINEM Band „Offene Punkte (n)“ über der Liste; ohne offene Punkte ist es weg

Nur Anzeige und Filter: Erkennung, Positionen und Preise bleiben unverändert.
"""
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from . import bausteine, design

STATUS = (("alle", "Alle"), ("pruefen", "! Zu prüfen"), ("rot", "✕ Nicht übernehmbar"), ("gruen", "✓ Sicher"))
TIPPS = {"alle": "Alle Teile aller STEP-Dateien zeigen",
         "pruefen": "Nur gelbe (bitte prüfen) und rote (nicht übernehmbar) Teile zeigen; F8 springt zum nächsten",
         "rot": "Nur Teile, die so nicht übernommen werden können (darunter Profilform/Profil-ID nachtragen)",
         "gruen": "Nur sicher erkannte Teile zeigen"}
ERLAUBT = {"alle": None, "pruefen": {"gelb", "rot"}, "rot": {"rot"}, "gruen": {"gruen"}}


def statuschips(bei_wahl):
    """Statuschips der Erkennungs-Ampel; bei_wahl(schlüssel) bei Klick. Ergebnis: bausteine.statusfilter."""
    w = bausteine.statusfilter(STATUS, bei_wahl)
    w.setToolTip("Wie sicher Art, Profil und Konturen aus der STEP-Datei erkannt sind (Punkt in der Spalte Hinweis, "
                 "Grund im Tooltip). Klick zeigt nur diese Teile.")
    for key, b in w.knoepfe.items():
        b.setToolTip(TIPPS[key])
    return w


def chips_setzen(w, gruen, gelb, rot):
    """Zahlen eintragen; Chips ohne Teile ausblenden, bei lauter grünen Teilen die ganze Zeile (nichts zu filtern)."""
    w.zahl("alle", gruen + gelb + rot)
    w.zahl("pruefen", gelb + rot)
    w.zahl("rot", rot)
    w.zahl("gruen", gruen)
    w.zeigen("pruefen", gelb or rot)
    w.zeigen("rot", rot)
    w.zeigen("gruen", gruen and (gelb or rot))
    w.setVisible(bool(gelb or rot))


def sichtbar(ampel, filt):
    """Zeile mit dieser Ampel (gruen/gelb/rot) unter dem Statusfilter filt sichtbar?"""
    erlaubt = ERLAUBT.get(filt)
    return erlaubt is None or (ampel or "gruen") in erlaubt


class Aufgabenband(QFrame):
    """Band „Offene Punkte (n)“ über der Liste mit den Hinweiszeilen des Prüfdialogs. Die Zeilen schalten sich wie
    bisher selbst ein und aus (setVisible); das Band zählt mit und blendet sich ohne offene Punkte aus."""

    def __init__(self, zeilen):
        super().__init__()
        self.setObjectName("hinweis_warnung")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(design.ABSTAND + 2, design.ABSTAND_KLEIN, design.ABSTAND_KLEIN, design.ABSTAND_KLEIN)
        lay.setSpacing(design.ABSTAND_KLEIN)
        self.titel = QLabel()
        lay.addWidget(self.titel)
        self.zeilen = list(zeilen)
        for z in self.zeilen:
            lay.addWidget(z)
            z.installEventFilter(self)
        self.auffrischen()

    def offen(self):
        return [z for z in self.zeilen if not z.isHidden()]

    def auffrischen(self):
        n = len(self.offen())
        self.titel.setText(f"<b>Offene Punkte ({n})</b>")
        self.setVisible(n > 0)

    def eventFilter(self, obj, ereignis):
        if ereignis.type() in (QEvent.ShowToParent, QEvent.HideToParent):
            self.auffrischen()
        return False
