"""Editoren wiederholt öffnen und schließen (UI-Funktionsprüfung 13.12.2026, Paket D).

Geöffnet werden die Editoren des Angebots über ihre echten Wege (wie der Knopf im Programm): Blech-Editor,
Rahmen- und Gestellgenerator (mit 3D-Ansicht), Schweißbaugruppe, Schneidweg-Rechner. exec() kehrt sofort mit
„Abbrechen“ zurück; alles andere läuft wie im Programm, auch die Freigabe geschlossener Fenster (fenster_wache,
teile_editor). Je Editor 25 Runden; gemessen nach Runde 3 und 25:
- Bedienelemente der Anwendung (QApplication.allWidgets): höchstens 30 Zuwachs,
- verbliebene Editor-Fenster dieser Klasse: keines,
- laufende Timer am Angebot und an der Anwendung: höchstens 2 Zuwachs, Threads: kein Zuwachs,
- keine Qt-Warnung zu gelöschten Objekten.
Positionen und Preis des Angebots bleiben unverändert (Abbrechen ändert nichts).
Aufruf: python tests/test_editoren_wiederholung.py
"""
import os
import sys
import tempfile
import threading
from pathlib import Path

HIER = Path(__file__).parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication, QEvent, QLocale, QTimer, qInstallMessageHandler  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
app = QApplication.instance() or QApplication([])
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.No))
WARNUNGEN = []
qInstallMessageHandler(lambda art, ort, text: WARNUNGEN.append(text))

from abnahme_angebote import ANGEBOTE  # noqa: E402
from rohrlaser import angebot_fenster, fenster_wache, stil  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

angebot_fenster.AngebotSeite.CHECK_SOFORT = False
stil.anwenden(app, "Hell")
po = Path(tempfile.mkdtemp(prefix="editoren_")) / "Rohrlaser-Angebotskalkulation"
(po / "Daten").mkdir(parents=True)
db = Datenbank(po / "Daten" / "rohrlaser.db")
f = Hauptfenster(db, po, stumm=True)
f.resize(1366, 728)
f.show()
v = ANGEBOTE[0]
a = db.angebot_neu(dict(nummer="A-2026-0100", kunde="Metallbau Beispiel (erfunden)", kundennr="10417",
                        maschine=v["maschine"], stange=v["stange"]))
for p in v["positionen"]:
    db.position_neu(a, dict(pos=p["pos"], artikel=p["artikel"], bezeichnung=p["bezeichnung"], profil_id=p["profil"],
                            werkstoff_id=p["werkstoff"], laenge=p["laenge"], stueck=p["stueck"]))
f.alles_neu_laden()
f.angebot_oeffnen(a)
QTest.qWait(1500)
s = f.reiter.currentWidget()
s.stumm = False

fenster_wache.einrichten()
GEOEFFNET = []


def _abbrechen(d, *a, **k):
    """exec ohne Schleife: Fenster einmal zeigen (baut 3D-Ansicht und Timer auf), dann Abbrechen."""
    GEOEFFNET.append(type(d).__name__)
    d.show()
    QApplication.processEvents()
    d.hide()
    return QDialog.Rejected


fenster_wache._alt_exec = _abbrechen


def aufraeumen():
    for _ in range(3):
        QApplication.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    fenster_wache.aufraeumen(sofort=True)
    for _ in range(3):
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        QApplication.processEvents()


def zaehlen(klasse):
    timer = sum(1 for t in app.findChildren(QTimer) + s.findChildren(QTimer) if t.isActive())
    reste = sum(1 for w in QApplication.allWidgets() if type(w).__name__ == klasse)
    return len(QApplication.allWidgets()), timer, threading.active_count(), reste


def stand():
    return s.kopfband.vk.text(), [(p.get("artikel"), p.get("stueck"), p.get("laenge")) for p in s.positionen]


s.reiter.setCurrentIndex(0)
QApplication.processEvents()
s.positionen_tabelle.selectRow(0) if hasattr(s, "positionen_tabelle") else None
vorher = stand()
EDITOREN = (("BlechDialog", lambda: s.blech_neu()),
            ("KonstruktionDialog", lambda: s.konstruktion_generator()),
            ("BaugruppeDialog", lambda: s.baugruppe_neu()),
            ("SchneidwegDialog", lambda: s.schneidweg_berechnen(zeile=0)))
for klasse, oeffnen in EDITOREN:
    GEOEFFNET.clear()
    WARNUNGEN.clear()
    messung = {}
    for runde in range(1, 26):
        oeffnen()
        aufraeumen()
        if runde in (3, 25):
            messung[runde] = zaehlen(klasse)
    assert GEOEFFNET and all(g == GEOEFFNET[0] for g in GEOEFFNET) and len(GEOEFFNET) == 25, (klasse, GEOEFFNET[:3])
    d = [b - a_ for a_, b in zip(messung[3], messung[25])]
    geloescht = [w for w in WARNUNGEN if "wrapped C/C++" in w or w.startswith("QObject::")]
    assert d[0] <= 30 and d[1] <= 2 and d[2] <= 0 and messung[25][3] == 0, (klasse, GEOEFFNET[0], messung, d)
    assert not geloescht, (klasse, geloescht[:3])
    assert stand() == vorher, (klasse, stand(), vorher)
    print(f"OK     {GEOEFFNET[0]} 25-mal geöffnet und abgebrochen: Zuwachs Runde 3→25 Elemente {d[0]:+d}, "
          f"Timer {d[1]:+d}, Threads {d[2]:+d}, kein Fenster übrig, Angebot unverändert", flush=True)

f.close()
print("Alle Editor-Wiederholungsprüfungen bestanden.")
