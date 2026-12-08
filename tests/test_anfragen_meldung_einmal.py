"""Anfragen nur EINMAL melden + kleine Anzeige über der Taskleiste (Patrick 02.12.2026).

Fehler: Lagen offene Anfragen (.msg) im Anfrage-Ordner, kam alle paar Minuten erneut „Neue Anfrage“. Ursache: jedes
Lesen ersetzte die Liste der schon gemeldeten Anfragen; fehlte eine Akte einmal (Netzlaufwerk kurz weg, Datei gerade
von einem anderen Rechner geschrieben), meldete das nächste Lesen sie wieder als neu. Dazu die dauerhafte Anzeige
„N offene Anfragen“ unten rechts (anfragen_anzeige.py). Nur erfundene Testmails.

Aufruf: python tests/test_anfragen_meldung_einmal.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

import mail_testdateien as mt  # noqa: E402
from rohrlaser import anfragen, anfragen_anzeige  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
ein = tmp / "eingang"
ein.mkdir()
ALT = time.time() - 3600            # älter als die Ruhezeit des Ordners


def mail_ablegen(name, absender, step):
    p = ein / f"{name}.msg"
    p.write_bytes(mt.msg(name, "Bitte anbieten.", "Max Muster", absender, anhaenge=[(f"{name}.step", step)]))
    os.utime(p, (ALT, ALT))


mail_ablegen("Anfrage Halter", "max@muster-metall.example", b"ISO-10303-21; Halter")
mail_ablegen("Anfrage Rahmen", "erika@beispiel-bau.example", b"ISO-10303-21; Rahmen")

app = QApplication.instance() or QApplication([])
db = Datenbank(tmp / "prog" / "rohrlaser.db")
db.einstellung_setzen("benutzer_kuerzel", "PB")
db.einstellung_setzen(anfragen.EINSTELLUNG, str(ein))
f = Hauptfenster(db, tmp / "prog", stumm=True)
f.meldung_immer = True              # Windows-Meldung auch, wenn das Fenster vorn ist (Test)
f.anzeige_immer = True              # Anzeige auch, wenn das Programm vorn ist (Test)
seite, karte = f.anfragen_seite, f.start.anfragen


def meldungen():
    return [m[0] for m in f.__dict__.get("windows_meldungen", [])]


def runde():
    karte.neu_laden(erzwingen=True)
    seite.neu_laden(takt=True)
    seite.neu_laden()


for _ in range(3):
    runde()
assert len(seite.akten) == 2 and all(a.status == ak.NEU for a in seite.akten)
assert meldungen() == [], meldungen()           # beim Start schon da: keine Meldung
ok("Offene Anfragen im Ordner: mehrere Takte, keine Meldung")

mail_ablegen("Anfrage Winkel", "eva@winkel.example", b"ISO-10303-21; Winkel")
runde()
runde()
assert meldungen() == ["Neue Anfrage"], meldungen()
ok("Neue .msg im Ordner: genau eine Meldung, beim nächsten Takt keine zweite")

# eine Akte kurz nicht lesbar (Kopf gerade geschrieben, Netz kurz weg) -> danach wieder da: keine neue Meldung
abl = seite.ablage()
alle = abl.alle
abl.alle = lambda: alle()[:-1]
seite.neu_laden()
abl.alle = alle
seite.neu_laden()
assert meldungen() == ["Neue Anfrage"], meldungen()
# alle Akten nicht lesbar (Netzlaufwerk weg)


def weg():
    raise OSError("Netzwerkpfad nicht gefunden")


abl.alle = weg
seite.neu_laden()
assert seite._lesefehler and not seite.hinweis.isHidden() and not seite.akten
abl.alle = alle
seite.neu_laden()
runde()
assert meldungen() == ["Neue Anfrage"], meldungen()
ok("Akte kurz nicht lesbar oder ganzer Ordner kurz weg: dieselben Anfragen werden nicht noch einmal gemeldet")

# Antwort des Kunden: einmal, auch nach einem Lesefehler nicht wieder
w = next(a for a in seite.akten if a.betreff == "Anfrage Winkel")
(tmp / "antwort.pdf").write_bytes(b"%PDF Antwort")
abl.dateien_dazu(w, [tmp / "antwort.pdf"], antwort=True)
seite.neu_laden()
abl.alle = lambda: [a for a in alle() if a.nr != w.nr]
seite.neu_laden()
abl.alle = alle
seite.neu_laden()
assert meldungen() == ["Neue Anfrage", "Antwort des Kunden"], meldungen()
ok("Antwort des Kunden: eine Meldung, nach Lesefehler keine Wiederholung")

# ------------------------------------------------------------------ Anzeige über der Taskleiste
a = anfragen_anzeige.anzeige(f, erzeugen=False)
assert a is not None and a.isVisible(), a
assert a.anzeige_text().startswith("3 offene Anfragen"), a.anzeige_text()
assert a.windowTitle() == "Offene Anfragen" and a.property("eigenes_fenster")
assert anfragen_anzeige.text(1) == "1 offene Anfrage" and anfragen_anzeige.text(0) == ""
assert anfragen_anzeige.text(4, 2, 1) == "4 offene Anfragen · 2 für Sie · 1 überfällig"
g = (f.screen() or app.primaryScreen()).availableGeometry()
assert a.geometry().right() <= g.right() and a.geometry().bottom() <= g.bottom()            # über der Taskleiste
assert g.right() - a.geometry().right() <= anfragen_anzeige.RAND + 1
ok("Anzeige: „3 offene Anfragen“ unten rechts über der Taskleiste")

# Die Ablage fängt Netzwerkfehler beim Auflisten selbst ab; die Seite muss sie trotzdem erkennen.
iterdir = Path.iterdir
for fehler_ordner in (abl.wurzel, next(p for p in abl.wurzel.iterdir() if p.name.isdigit())):
    def iterdir_fehler(p):
        if p == fehler_ordner:
            raise PermissionError("Netzwerkpfad nicht lesbar")
        return iterdir(p)

    with patch.object(Path, "iterdir", iterdir_fehler):
        seite.neu_laden()
        assert seite._lesefehler and a.isVisible() and a.anzeige_text().startswith("3 offene")
    seite.neu_laden()
    assert not seite._lesefehler and meldungen() == ["Neue Anfrage", "Antwort des Kunden"]

bekannt = seite._bekannt
seite._bekannt = None
fehler_ordner = abl.wurzel
with patch.object(Path, "iterdir", iterdir_fehler):
    seite.neu_laden()
    assert seite._bekannt is None
seite.neu_laden()
assert meldungen() == ["Neue Anfrage", "Antwort des Kunden"]
seite._bekannt = bekannt
ok("Echte Fehler beim Lesen des Akten- und Jahresordners erhalten die Anzeige")

abl.alle = weg
seite.neu_laden()
assert a.isVisible() and a.anzeige_text().startswith("3 offene"), "Lesefehler lässt die Anzeige stehen"
abl.alle = alle
seite.neu_laden()

a.ausblenden()
runde()
assert not a.isVisible()
mail_ablegen("Anfrage Konsole", "kauf@konsole.example", b"ISO-10303-21; Konsole")
runde()
assert a.isVisible() and a.anzeige_text().startswith("4 offene Anfragen"), a.anzeige_text()
assert meldungen().count("Neue Anfrage") == 2, meldungen()
ok("„×“ blendet aus, bis eine weitere Anfrage kommt; dann wieder sichtbar mit neuer Zahl")

f.reiter.setCurrentIndex(0)
f.anzeige_immer = False                 # 03.12.2026: dauerhaft, auch wenn das Programm vorn ist
QTest.mouseClick(a, Qt.MouseButton.LeftButton, pos=a.label.geometry().center())
assert f.reiter.currentWidget() is seite and seite.ordner == "neu" and a.isVisible(), "Feld bleibt nach dem Klick"
seite.neu_laden()
assert a.isVisible()
konsole = next(x.nr for x in seite.akten if x.betreff == "Anfrage Konsole")
assert a.neu.isVisible() and konsole in a.neu_nrn and a.neu.text() == f"+{len(a.neu_nrn)} neu", a.neu.text()
a._neu_aus()
assert not a.neu.isVisible()
ok("Neue Anfrage: „+N neu“ im Feld, nach Ablauf wieder weg")

# Ausbau 03.12.2026: Teile einzeln anklickbar, Kurzliste, Ausblenden mit Wahl
f.reiter.setCurrentIndex(0)
a.meine.setVisible(True)
a.adjustSize()
QTest.mouseClick(a, Qt.MouseButton.LeftButton, pos=a.meine.geometry().center())
assert f.reiter.currentWidget() is seite and seite.ampel_filter == "meine" and a.isVisible()
assert a.ziel_bei(a.spaet.geometry().center()) in ("ueberfaellig", "neu")
a._link("ueberfaellig")
assert seite.ampel_filter == "ueberfaellig"
seite.filter_setzen("")
seite.neu_laden()
ok("„für Sie“ öffnet Meine Anfragen, „überfällig“ den Filter Überfällig")

a.liste_zeigen()
lf = a.liste_fenster
assert lf.isVisible() and len(lf.zeilen) == min(len(a.offen), anfragen_anzeige.LISTE_MAX), lf.zeilen
assert lf.geometry().bottom() < a.geometry().top()          # über dem Feld
ziel = lf.zeilen[-1][0]
f.reiter.setCurrentIndex(0)
QTest.mouseClick(lf.zeilen[-1][1], Qt.MouseButton.LeftButton)
assert f.reiter.currentWidget() is seite and seite._gewaehlt == ziel and not lf.isVisible() and a.isVisible()
seite.neu_laden()
ok("Kurzliste: offene Anfragen über dem Feld, Klick öffnet genau diese Anfrage")

# verschieben mit der Maus (Patrick 03.12.2026), Stelle je Arbeitsplatz gemerkt
from PySide6.QtCore import QPoint, QPointF  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtCore import QEvent  # noqa: E402


def maus(art, lokal, knopf=Qt.MouseButton.LeftButton, knoepfe=Qt.MouseButton.LeftButton):
    QApplication.sendEvent(a, QMouseEvent(art, QPointF(lokal), QPointF(a.mapToGlobal(lokal)), knopf, knoepfe,
                                          Qt.KeyboardModifier.NoModifier))


g = (f.screen() or app.primaryScreen()).availableGeometry()
vorher = a.pos()
f.reiter.setCurrentIndex(0)
start = QPoint(5, 5)
maus(QEvent.Type.MouseButtonPress, start)
QApplication.sendEvent(a, QMouseEvent(QEvent.Type.MouseMove, QPointF(start), QPointF(a.mapToGlobal(start) - QPoint(300, 200)),
                                      Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
maus(QEvent.Type.MouseButtonRelease, start, knoepfe=Qt.MouseButton.NoButton)
assert a.pos() == vorher - QPoint(300, 200), (a.pos(), vorher)
assert f.reiter.currentIndex() == 0, "Ziehen öffnet nichts"
from rohrlaser import fenster_merken  # noqa: E402
gemerkt = db.einstellung(fenster_merken.GEOMETRIE)[anfragen_anzeige.POSITION]["p"]
assert gemerkt == [a.x() + a.width() - 1, a.y() + a.height() - 1], gemerkt
a.liste_zeigen()
assert a.liste_fenster.geometry().right() == a.geometry().right() and a.liste_fenster.y() < a.y()
a.liste_zu()
neu_a = anfragen_anzeige.AnfragenAnzeige(f)            # neuer Start: gemerkte Stelle
neu_a.setzen(a.offen, 0, 0)
assert neu_a.geometry().bottomRight() == QPoint(*gemerkt), (neu_a.geometry(), gemerkt)
neu_a.hide()
neu_a.deleteLater()
a.verschieben(QPoint(g.right() + 500, g.bottom() + 500))            # nicht vom Bildschirm schieben
assert g.contains(a.geometry()), (a.geometry(), g)
a.position_zuruecksetzen()
assert anfragen_anzeige.POSITION not in db.einstellung(fenster_merken.GEOMETRIE)
assert g.right() - a.geometry().right() <= anfragen_anzeige.RAND + 1 and g.bottom() - a.geometry().bottom() <= anfragen_anzeige.RAND + 1
ok("Feld mit der Maus verschieben: Stelle gemerkt, bleibt auf dem Bildschirm, zurücksetzen nach unten rechts")

import datetime  # noqa: E402
jetzt = datetime.datetime(2026, 12, 3, 21, 0)
assert anfragen_anzeige.alter(jetzt - datetime.timedelta(minutes=5), jetzt) == "vor 5 Min."
assert anfragen_anzeige.alter(jetzt - datetime.timedelta(hours=26), jetzt) == "vor 1 Tag"
assert anfragen_anzeige.alter(None) == ""
a.ruhe(datetime.timedelta(hours=1))
mail_ablegen("Anfrage Bügel", "kauf@buegel.example", b"ISO-10303-21; Buegel")
runde()
assert not a.isVisible() and a.anzeige_text().startswith("5 offene"), "1 Stunde Ruhe: auch neue Anfragen still"
a.ruhe_bis = datetime.datetime.now() - datetime.timedelta(seconds=1)
a._ruhe_aus()
assert a.isVisible() and a.ruhe_bis is None
a.ruhe_bis_morgen()
assert a.ruhe_bis.date() == datetime.date.today() + datetime.timedelta(days=1) and a.ruhe_bis.hour == 0
assert not a.isVisible()
a.ruhe_bis = None
a.aktualisieren()
assert a.isVisible()
texte = [x.text() for x in a.menue.actions() if x.text()]
assert len(texte) == 5 and texte[0].startswith("Ausblenden bis"), texte
a.abschalten()
assert db.einstellung(anfragen_anzeige.EINSTELLUNG) == "nein" and not a.isVisible()
db.einstellung_setzen(anfragen_anzeige.EINSTELLUNG, "ja")
seite.neu_laden()
assert a.isVisible()
db.nur_lesen = True                     # Lesemodus: Abschalten wirkt trotzdem bis zum Neustart (Codex #800)
a.abschalten()
seite.neu_laden()
assert not a.isVisible() and db.einstellung(anfragen_anzeige.EINSTELLUNG) == "ja"
db.nur_lesen = False
a.abgeschaltet = False
a.aktualisieren()
assert a.isVisible()
ok("Ausblenden mit Wahl: 1 Stunde Ruhe, Ruhe bis morgen, Anzeige abschalten")
a.aktualisieren()
assert a.isVisible(), "dauerhaft sichtbar, auch wenn das Programm vorn ist"
ok("Klick: Seite Anfragen (Ordner Neu), Feld bleibt dauerhaft stehen")

f.anzeige_immer = True
db.einstellung_setzen(anfragen_anzeige.EINSTELLUNG, "nein")
seite.neu_laden()
assert not a.isVisible()
db.einstellung_setzen(anfragen_anzeige.EINSTELLUNG, "ja")
seite.neu_laden()
assert a.isVisible()
abl.uebernehmen(seite.akten[0])
seite.neu_laden()
bearbeitet = next(x for x in seite.akten if x.status == ak.BEARBEITUNG)
seite.ampeln = {bearbeitet.nr: ("rot", None, "")}
seite._kacheln_melden()
assert "überfällig" not in a.anzeige_text(), a.anzeige_text()
ok("Überfällige bearbeitete Anfragen erhöhen nicht die Zahl der angezeigten neuen Anfragen")
for x in list(seite.akten):
    if x.status == ak.NEU:
        abl.uebernehmen(x)
seite.neu_laden()
assert not a.isVisible()
ok("Einstellung „nein“ blendet aus; nichts mehr offen: Anzeige weg")

f.close()
assert anfragen_anzeige.anzeige(f, erzeugen=False) is None
ok("Programm schließen: Anzeige weg")
app.processEvents()                     # deleteLater ausführen, bevor Python aufräumt
db.schliessen()
