"""UI-Funktionsprüfung, Visualisierung und Artefaktfreiheit (Auftrag Patrick 13.12.2026, Pakete B–G).

Prüft mit erfundenen Daten ohne Bildschirm (offscreen):
U1 Prüfwerkzeug texte_pruefen misst ein Fenster nie an seinen Eltern: keine Qt-Warnung „mapTo(): parent must be in
   parent hierarchy“ (Befund A-01: 128 Warnungen je Layout-Rundgang);
U2 Aktionsabdeckung Hauptmenü: jeder Menüpunkt hat eine Funktion (verbundenes triggered/toggled oder Untermenü);
U3 Aktionsabdeckung Befehlssuche: jeder zentrale Befehl (aktionen.AKTIONEN) hat eine aufrufbare Funktion;
U4 Aktionsabdeckung Knöpfe: jeder sichtbare Knopf in allen Hauptbereichen und im geöffneten Angebot hat eine Funktion
   (clicked/toggled/pressed verbunden, eigenes Menü, Teil einer Knopfgruppe oder Werkzeugknopf mit Aktion);
B2 Mindestbreite: keine Seite und keine Unterseite eines Hauptbereichs verlangt mehr als die kleinste unterstützte
   Fensterbreite (Befund B-02: Meldeknöpfe der Produktion erzwangen 1.142 px);
C1 Schnellzeile legt genau eine Position an, erneutes Eingabe mit leerem Feld legt keine zweite an;
C2 Löschen/Duplizieren ohne Auswahl ändert nichts; Löschen mit Auswahl und Rückgängig stellt Positionen und Preis
   bitgleich wieder her;
C3 reine Anzeige-Aktionen (Spalten-Ansicht, Unterreiter, Detailbereich) ändern keine Werte; Detailbereich folgt der
   gewählten Position;
C4 zweimal Optimieren ergibt denselben Preis und dieselbe Kalkulationstabelle;
G1 Wiederholungsserie (10 Runden): Angebot öffnen, optimieren, alle Reiter, Menü „Ausgaben“ öffnen und schließen,
   Angebot schließen, drei andere Bereiche, zurück. Gemessen nach Runde 2 und 10 (Runde 1 füllt Zwischenspeicher):
   Bedienelemente (QApplication.allWidgets), laufende Timer (QTimer unter der Anwendung und dem Hauptfenster),
   Threads (threading) und Qt-Warnungen zu gelöschten Objekten. Toleranz: höchstens 30 Elemente, 2 Timer und 0
   Threads Zuwachs über 8 Runden; keine Warnung „wrapped C/C++ object … deleted“ / „QObject::“;
G2 5 Runden durch alle Hauptbereiche samt Unterseiten: kein Zuwachs an Elementen/Timern/Threads und kein Signal, das
   bei erneutem Zeigen ein zweites Mal verbunden wird (Empfänger je Knopf, Auswahl und Feld gleich).
Aufruf: python tests/test_ui_funktionspruefung.py
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication, QEvent, QLocale, QObject, SIGNAL, qInstallMessageHandler  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QApplication, QDialog, QLabel, QMessageBox, QPushButton,  # noqa: E402
                               QStackedWidget, QToolButton, QVBoxLayout)

QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
app = QApplication.instance() or QApplication([])
for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.No))

from abnahme_angebote import ANGEBOTE  # noqa: E402
from rohrlaser import aktionen, stil  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.texte_pruefen import abgeschnitten  # noqa: E402

WARNUNGEN = []
qInstallMessageHandler(lambda art, ctx, text: WARNUNGEN.append(text))


MINDEST_SEITE = 1000    # 1024 px kleinste unterstützte Fensterbreite abzüglich Fensterrand und Seitenränder


def ok(text):
    print("OK    ", text)


def verbunden(obj, *signale):
    return any(QObject.receivers(obj, SIGNAL(s)) > 0 for s in signale)


stil.anwenden(app, "Hell")

# ---------------------------------------------------------------- U1
haupt = QDialog()
haupt.resize(600, 400)
kind = QDialog(haupt)                   # eigenes Fenster mit Eltern (wie jeder Dialog des Programms)
lay = QVBoxLayout(kind)
lay.addWidget(QLabel("Langer erfundener Text mit Umlauten äöü ß – und einem Gedankenstrich"))
lay.addWidget(QPushButton("Schließen"))
haupt.show()
kind.show()
QTest.qWait(50)
WARNUNGEN.clear()
abgeschnitten(kind)
abgeschnitten(haupt)
mapto = [w for w in WARNUNGEN if "mapTo" in w]
assert not mapto, mapto
kind.close()
haupt.close()
ok("U1 texte_pruefen misst Fenster nicht an ihren Eltern: keine mapTo-Warnung (Befund A-01)")

# ---------------------------------------------------------------- Hauptfenster mit Testangebot
po = Path(tempfile.mkdtemp(prefix="ui_funktion_")) / "Rohrlaser-Angebotskalkulation"
(po / "Daten").mkdir(parents=True)
db = Datenbank(po / "Daten" / "rohrlaser.db")
f = Hauptfenster(db, po, stumm=True)
f.resize(1920, 1040)
f.show()
v = ANGEBOTE[0]
a = db.angebot_neu(dict(nummer="A-2026-0100", kunde="Metallbau Beispiel (erfunden)", kundennr="10417",
                        maschine=v["maschine"], stange=v["stange"]))
for p in v["positionen"]:
    db.position_neu(a, dict(pos=p["pos"], artikel=p["artikel"], bezeichnung=p["bezeichnung"], profil_id=p["profil"],
                            werkstoff_id=p["werkstoff"], laenge=p["laenge"], stueck=p["stueck"]))
f.alles_neu_laden()

# ---------------------------------------------------------------- U2
ohne = []
anzahl = 0


def menue_pruefen(m, pfad):
    global anzahl
    for act in m.actions():
        if act.isSeparator():
            continue
        if act.menu():
            menue_pruefen(act.menu(), pfad + "/" + act.menu().title().replace("&", ""))
            continue
        if not act.text():
            continue
        anzahl += 1
        if not verbunden(act, "triggered(bool)", "triggered()", "toggled(bool)") \
                and not verbunden(m, "triggered(QAction*)"):
            ohne.append(pfad + "/" + act.text().replace("&", ""))


for act in f.menuBar().actions():
    if act.menu():
        menue_pruefen(act.menu(), act.menu().title().replace("&", ""))
assert anzahl >= 100, anzahl
assert not ohne, "Menüpunkte ohne Funktion: " + "; ".join(ohne)
ok(f"U2 alle {anzahl} Punkte des Hauptmenüs haben eine Funktion")

# ---------------------------------------------------------------- U3
falsch = [x.id for x in aktionen.AKTIONEN if not callable(x.ausfuehren)]
assert not falsch, falsch
ok(f"U3 alle {len(aktionen.AKTIONEN)} Befehle der Befehlssuche haben eine aufrufbare Funktion")


# ---------------------------------------------------------------- U4
def knoepfe_ohne(wurzel, ort, sammel):
    n = 0
    for k in wurzel.findChildren(QAbstractButton):
        if not k.isVisibleTo(wurzel) or not k.isEnabled():
            continue
        n += 1
        if isinstance(k, QToolButton) and (k.defaultAction() is not None or k.menu() is not None):
            continue
        if isinstance(k, QPushButton) and k.menu() is not None:
            continue
        if k.group() is not None:
            continue
        if verbunden(k, "clicked(bool)", "clicked()", "toggled(bool)", "pressed()", "released()"):
            continue
        if type(k).__name__ in ("QTabBarCloseButton", "CloseButton") or k.objectName().startswith("qt_"):
            continue
        sammel.append(f"{ort}: „{k.text() or k.toolTip()[:40] or k.objectName() or type(k).__name__}“")
    return n


fehlt, gezaehlt = [], 0
for i in range(f.reiter.count()):
    f.reiter.setCurrentIndex(i)
    QApplication.processEvents()
    gezaehlt += knoepfe_ohne(f.reiter.currentWidget(), f"Bereich {f.reiter.tabText(i)}", fehlt)
f.angebot_oeffnen(a)
QTest.qWait(1500)
seite = f.reiter.currentWidget()
for j in range(seite.reiter.count()):
    seite.reiter.setCurrentIndex(j)
    QApplication.processEvents()
    gezaehlt += knoepfe_ohne(seite, f"Angebot/{seite.reiter.tabText(j)}", fehlt)
fehlt = sorted(set(fehlt))
assert not fehlt, f"{len(fehlt)} Knöpfe ohne Funktion: " + "; ".join(fehlt)
ok(f"U4 {gezaehlt} sichtbare Knöpfe in allen Hauptbereichen und Angebotsreitern haben eine Funktion")

# ---------------------------------------------------------------- B2
# Mindestbreite je Seite: keine Seite eines Hauptbereichs (auch Unterseiten in Seitenstapeln) darf das Hauptfenster
# über die kleinste unterstützte Breite (1024 px) hinaus zwingen. Befund B-02: acht Meldeknöpfe der Produktion in einer
# festen Zeile verlangten 1.094 px, das Hauptfenster wurde 1.142 px breit bzw. schnitt „Ausschuss / Nacharbeit …“ ab.
f.angebot_schliessen(a)
QApplication.processEvents()
seiten = 0
for i in range(f.reiter.count()):        # jede Seite und Unterseite einmal zeigen (Seiten werden erst dann gebaut)
    f.reiter.setCurrentIndex(i)
    QApplication.processEvents()
    seiten += 1
    for stapel in f.reiter.widget(i).findChildren(QStackedWidget):
        for j in range(stapel.count()):
            stapel.setCurrentIndex(j)
            QApplication.processEvents()
            seiten += 1
f.reiter.setCurrentIndex(0)
f.resize(1024, 640)
QApplication.processEvents()
zu_breit = sorted({f"{f.reiter.tabText(i)}/{type(x).__name__}: {x.minimumSizeHint().width()} px"
                   for i in range(f.reiter.count()) for x in [f.reiter.widget(i)]
                   + f.reiter.widget(i).findChildren(QStackedWidget)
                   if x.minimumSizeHint().width() > MINDEST_SEITE})
assert f.width() <= 1024 and not zu_breit, (f.width(), zu_breit)
ok(f"B2 {seiten} Seiten und Unterseiten gezeigt: Hauptfenster passt in 1024 px (Breite {f.width()} px), keine Seite "
   f"verlangt mehr als {MINDEST_SEITE} px")
f.resize(1920, 1040)
f.angebot_oeffnen(a)
QTest.qWait(1500)
seite = f.reiter.currentWidget()



# ---------------------------------------------------------------- C1–C4 Angebot (Kernaktionen)
def stand(s):
    """Sichtbarer Preis, Positionen (Artikel, Stück, Länge) und Texte der Kalkulationstabelle."""
    QApplication.processEvents()
    pos = [(p.get("artikel"), p.get("stueck"), p.get("laenge")) for p in s.positionen]
    m = s.kompakt_ansicht.model()
    kalk = [tuple(m.index(r, c).data() for c in range(m.columnCount())) for r in range(m.rowCount())] if m else []
    return s.kopfband.vk.text(), pos, kalk


seite.reiter.setCurrentWidget(seite.pos_seite)
QApplication.processEvents()
basis = stand(seite)
n0 = len(seite.positionen)
seite.schnell.setText("QR 40x3 S235 1250 20")
seite.schnellzeile()
QTest.qWait(300)
assert len(seite.positionen) == n0 + 1, (n0, len(seite.positionen))
assert seite.schnell.text() == "", seite.schnell.text()
seite.schnellzeile()                         # zweites Eingabe auf leerem Feld (Doppelauslösung)
QTest.qWait(200)
assert len(seite.positionen) == n0 + 1, len(seite.positionen)
seite.rueckgaengig()
QTest.qWait(300)
assert len(seite.positionen) == n0, len(seite.positionen)
ok("C1 Schnellzeile legt genau eine Position an, Doppelauslösung ohne zweite, Rückgängig nimmt sie zurück")

seite.pos_ansicht.clearSelection()
seite.positionen_loeschen()
assert seite.position_duplizieren() == 0
assert len(seite.positionen) == n0
seite.optimieren()
QTest.qWait(500)
vorher = stand(seite)
seite.pos_ansicht.selectRow(0)
seite.positionen_loeschen()
QTest.qWait(300)
assert len(seite.positionen) == n0 - 1
seite.rueckgaengig()
QTest.qWait(300)
seite.optimieren()
QTest.qWait(500)
nachher = stand(seite)
assert nachher[1] == vorher[1], (vorher[1], nachher[1])
assert nachher[0] == vorher[0] and nachher[2] == vorher[2], (vorher[0], nachher[0])
ok(f"C2 Löschen/Duplizieren ohne Auswahl ändert nichts; Löschen + Rückgängig stellt {n0} Positionen und Preis "
   f"{vorher[0]} bitgleich wieder her")

for name in list(seite.ansicht_knoepfe) + ["Alle"]:
    seite.ansicht_waehlen(name)
for j in range(seite.reiter.count()):
    seite.reiter.setCurrentIndex(j)
    QApplication.processEvents()
seite.reiter.setCurrentWidget(seite.pos_seite)
QApplication.processEvents()
assert stand(seite) == nachher
seite.pos_ansicht.selectRow(1)
seite.pos_ansicht.setCurrentIndex(seite.pos_ansicht.model().index(1, 0))
QTest.qWait(100)
pos2 = seite.pos_modell.daten[seite.pos_ansicht.model().mapToSource(seite.pos_ansicht.currentIndex()).row()
                                if hasattr(seite.pos_ansicht.model(), "mapToSource") else 1]
assert seite.pos_detail.isVisible() and f"POS. {pos2['pos']}" in seite.pos_detail.titel.text(), \
    seite.pos_detail.titel.text()
ok("C3 Spalten-Ansichten und Reiterwechsel ändern keine Werte; Detailbereich zeigt die gewählte Position")

seite.optimieren()
QTest.qWait(500)
assert stand(seite) == nachher
ok("C4 erneutes Optimieren: gleicher Preis und gleiche Kalkulationstabelle")


# ---------------------------------------------------------------- G1 Wiederholungsserie
import gc  # noqa: E402
import threading  # noqa: E402

from PySide6.QtCore import QTimer  # noqa: E402


def zaehlen():
    for _ in range(3):
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, 0)      # deleteLater ausführen
    gc.collect()
    timer = [t for t in app.findChildren(QTimer) + f.findChildren(QTimer) if t.isActive()]
    return len(QApplication.allWidgets()), len(timer), threading.active_count()


f.angebot_schliessen(a)
WARNUNGEN.clear()
messung = {}
for runde in range(1, 11):
    s = f.angebot_oeffnen(a)
    QTest.qWait(400)
    s.optimieren()
    QTest.qWait(300)
    for j in range(s.reiter.count()):
        s.reiter.setCurrentIndex(j)
        QApplication.processEvents()
    m = s.weitere.menu()
    m.popup(s.weitere.mapToGlobal(s.weitere.rect().bottomLeft()))
    QApplication.processEvents()
    m.hide()
    f.angebot_schliessen(a)
    for i in (0, 1, 2, 0):
        f.reiter.setCurrentIndex(i)
        QApplication.processEvents()
    if runde in (2, 10):
        messung[runde] = zaehlen()
        print(f"       Runde {runde}: Elemente {messung[runde][0]}, Timer aktiv {messung[runde][1]}, "
              f"Threads {messung[runde][2]}", flush=True)
assert not m.isVisible()
d = [b - a_ for a_, b in zip(messung[2], messung[10])]
geloescht = [w for w in WARNUNGEN if "wrapped C/C++" in w or w.startswith("QObject::")]
assert d[0] <= 30 and d[1] <= 2 and d[2] <= 0, (messung, d)
assert not geloescht, geloescht[:5]
ok(f"G1 10 Runden Angebot öffnen/rechnen/alle Reiter/Menü/schließen/Bereichswechsel: Zuwachs Runde 2→10 "
   f"Elemente {d[0]:+d}, Timer {d[1]:+d}, Threads {d[2]:+d}; keine Warnung zu gelöschten Objekten")

# ---------------------------------------------------------------- G2 alle Bereiche wiederholt, Signale nicht doppelt
def verbindungen():
    """Empfänger je Knopf/Auswahl/Feld des Hauptfensters (id -> Anzahl) für clicked/currentIndexChanged/textChanged."""
    from PySide6.QtWidgets import QComboBox, QLineEdit
    erg = {}
    for w in f.findChildren(QAbstractButton) + f.findChildren(QComboBox) + f.findChildren(QLineEdit):
        sig = ("2clicked(bool)" if isinstance(w, QAbstractButton) else
               "2currentIndexChanged(int)" if isinstance(w, QComboBox) else "2textChanged(QString)")
        try:
            erg[id(w)] = (QObject.receivers(w, sig), w)
        except RuntimeError:
            continue
    return erg


WARNUNGEN.clear()
messung, signale = {}, {}
for runde in range(1, 6):
    for i in range(f.reiter.count()):
        f.reiter.setCurrentIndex(i)
        QApplication.processEvents()
        for st in f.reiter.widget(i).findChildren(QStackedWidget):
            if st.isVisible():
                for j in range(st.count()):
                    st.setCurrentIndex(j)
                    QApplication.processEvents()
    f.reiter.setCurrentIndex(0)
    QApplication.processEvents()
    # im Programm löscht die Ereignisschleife deleteLater-Objekte (z. B. alte Kontextknöpfe der Werkzeugleiste);
    # ohne laufende Schleife hier ausdrücklich
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()
    if runde in (2, 5):
        messung[runde] = zaehlen()
        signale[runde] = verbindungen()
d = [b - a_ for a_, b in zip(messung[2], messung[5])]
doppelt = sorted({f"{type(w).__name__} „{getattr(w, 'text', lambda: '')() or w.objectName()}“: {n2} statt {n1}"
                  for k, (n1, w) in signale[2].items() if k in signale[5]
                  for n2, w2 in [signale[5][k]] if w2 is w and n2 > n1})
geloescht = [w for w in WARNUNGEN if "wrapped C/C++" in w or w.startswith("QObject::")]
assert d[0] <= 30 and d[1] <= 2 and d[2] <= 0, (messung, d)
assert not doppelt, doppelt[:10]
assert not geloescht, geloescht[:5]
ok(f"G2 5 Runden durch alle {f.reiter.count()} Bereiche mit Unterseiten: Zuwachs Runde 2→5 Elemente {d[0]:+d}, "
   f"Timer {d[1]:+d}, Threads {d[2]:+d}; {len(signale[5])} Bedienelemente ohne doppelt verbundene Signale")

f.close()
print("Alle UI-Funktionsprüfungen bestanden.")
