"""Dialog-Rundgang (UI-Masterplan 11.12.2026, Paket P8). Nur Entwicklung, ändert nichts am Programm.

Startet das echte Hauptfenster ohne Bildschirm mit einem Testangebot (erfundene Daten) und öffnet so viele Fenster
wie möglich: jeden Menübefehl, jeden Knopf und jeden Eintrag eines Knopfmenüs auf allen Hauptreitern (mit ihren
Unterreitern) und im Angebot. Jedes Fenster, das dabei aufgeht, wird wie im Layout-Rundgang geprüft (abgeschnittene
Texte, Überlappungen, herausragende Elemente) und sofort wieder geschlossen. Rückfragen antworten „Nein“,
Dateiauswahl bricht ab, Links und Ordner werden nicht geöffnet; folgenreiche Knöpfe (Löschen, Senden, Beenden …)
werden ausgelassen.

Ergebnis (JSON): welche Fensterklasse über welchen Weg erreicht wurde und welche Funde sie hatte. Mit --register
werden in tests/ui_fensterregister.json die erreichten Klassen ohne Funde von „offen“ auf „geprüft“ gesetzt
(Bereiche anderer Aufträge – Staffeln 2.0, Nachkalkulation 2.0, Rahmengenerator 2.0 – bleiben unberührt).

Aufruf (nicht als root, braucht PostgreSQL):
  python werkzeuge/mit_pg.py -- python werkzeuge/dialog_rundgang.py AUSGABE.json [--register] [--thema Dunkel]
      [--groesse 1366x728] [--tief]
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "tests"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QLocale  # noqa: E402
from PySide6.QtGui import QDesktopServices  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractScrollArea, QApplication, QColorDialog,  # noqa: E402
                               QDialog, QFileDialog, QInputDialog, QMenu, QMessageBox, QRubberBand, QScrollBar,
                               QSizeGrip, QSplitterHandle, QStackedWidget, QTabWidget, QWidget)

QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
app = QApplication.instance() or QApplication([])

# Direkt erzeugte Fenster und Menüs (Register „Adhoc:“ und „Menü:“, Update-Plan 24.12. Paket 2): die Qt-Klassen werden
# vor dem Laden des Programms durch gleichnamige Unterklassen ersetzt, die sich ihre Erzeugungsstelle merken (Datei und
# Funktion wie in werkzeuge/fenster_inventar.py). Programmklassen erben davon nur mit, gemerkt werden nur direkte.
ERZEUGT = {}            # Registerschlüssel -> Objekt (zuletzt erzeugt)
_PROGRAMM = str(Path(__file__).resolve().parent.parent / "programm") + os.sep


def _stelle():
    import inspect
    rahmen = inspect.currentframe()
    while rahmen is not None:
        datei = rahmen.f_code.co_filename
        if datei.startswith(_PROGRAMM) and rahmen.f_code.co_name not in ("<lambda>", "<listcomp>", "<genexpr>"):
            teil = datei[len(_PROGRAMM):].replace(os.sep, "/")
            if teil.split("/")[0] in ("rohrlaser", "rl_auslastung"):
                name = rahmen.f_code.co_name
                return f"{teil}:{'<modul>' if name == '<module>' else name}"
        rahmen = rahmen.f_back
    return None


def _spur(basis, art):
    def __init__(self, *a, **k):
        basis.__init__(self, *a, **k)
        if type(self).__name__ == basis.__name__ and type(self).__module__ == __name__:
            stelle = _stelle()
            if stelle:
                self._rg_stelle = f"{art}:{stelle}"
                ERZEUGT[self._rg_stelle] = self
    return type(basis.__name__, (basis,), {"__init__": __init__, "__module__": __name__})


import PySide6.QtWidgets as _qw  # noqa: E402
for _n in ("QDialog", "QMainWindow", "QWizard", "QProgressDialog"):
    setattr(_qw, _n, _spur(getattr(_qw, _n), "Adhoc"))
_qw.QMenu = _spur(_qw.QMenu, "Menü")

for _n in ("information", "warning", "critical", "question"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: QMessageBox.No))
QMessageBox.about = staticmethod(lambda *a, **k: None)
QMessageBox.aboutQt = staticmethod(lambda *a, **k: None)
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))
QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([], ""))
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: "")
QInputDialog.getText = staticmethod(lambda *a, **k: ("", False))
QInputDialog.getMultiLineText = staticmethod(lambda *a, **k: ("", False))
QInputDialog.getItem = staticmethod(lambda *a, **k: ("", False))
QInputDialog.getInt = staticmethod(lambda *a, **k: (0, False))
QInputDialog.getDouble = staticmethod(lambda *a, **k: (0.0, False))
QColorDialog.getColor = staticmethod(lambda *a, **k: None)
QDesktopServices.openUrl = staticmethod(lambda *a, **k: True)

# Knöpfe und Befehle mit Folgen außerhalb des Fensters (oder ohne Fenster) nicht auslösen
AUSLASSEN = ("Beenden", "Schließen", "Wiederherstellen", "Update", "Anleitung", "löschen", "Löschen", "Entfernen",
             "entfernen", "Senden", "senden", "Mail", "Abmelden", "Zurücksetzen", "zurücksetzen", "Leeren", "Verwerfen",
             "Archiv", "archiv", "Abgleich", "Sicherung", "Neu starten", "Drucken", "Outlook", "Server", "umziehen",
             "Abbrechen", "Absage", "absagen", "Notbetrieb", "Lizenz", "Benutzer wechseln", "Herunterladen")
GESCHUETZT = {"Staffeln 2.0", "Nachkalkulation 2.0", "Rahmengenerator 2.0"}


def _ort(w):
    t = []
    while w is not None:
        t.append(w.objectName() or type(w).__name__)
        if w.isWindow():
            break
        w = w.parentWidget()
    return " < ".join(t[:5])


def _ignorieren(w):
    return (w.isWindow() or w.objectName().startswith("qt_") or w.width() <= 2 or w.height() <= 2
            or isinstance(w, (QScrollBar, QSplitterHandle, QRubberBand, QSizeGrip, QMenu))
            or isinstance(w.parentWidget(), QStackedWidget) or getattr(w, "ueberlagert", False))


def ueberlappungen(wurzel):
    funde = []
    for p in [wurzel] + wurzel.findChildren(QWidget):
        if not p.isVisible() or isinstance(p, QAbstractScrollArea):
            continue
        kinder = [k for k in p.children() if isinstance(k, QWidget) and k.isVisible() and not _ignorieren(k)]
        for i, a in enumerate(kinder):
            for b in kinder[i + 1:]:
                s = a.geometry().intersected(b.geometry())
                if s.width() > 3 and s.height() > 3:
                    funde.append(f"überlappt {s.width()}×{s.height()} px: {_ort(a)} / {_ort(b)}")
        if isinstance(p.parentWidget(), QAbstractScrollArea):
            continue
        r = p.rect()
        for k in kinder:
            g = k.geometry()
            if k.width() > 8 and k.height() > 8 and (g.right() > r.right() + 3 or g.bottom() > r.bottom() + 3
                                                       or g.left() < -3 or g.top() < -3):
                funde.append(f"ragt heraus ({g.x()},{g.y()} {g.width()}×{g.height()} in {r.width()}×{r.height()}): "
                             f"{_ort(k)}")
    return funde


def fenster_pruefen(d):
    """Alle Reiter eines Fensters durchgehen und Funde sammeln."""
    from rohrlaser.texte_pruefen import abgeschnitten
    funde = []

    def gehen(w, tiefe=0):
        tabs = [t for t in w.findChildren(QTabWidget) if t.isVisible() and t.window() is d]
        tabs = [t for t in tabs if not any(o is not t and o.isAncestorOf(t) for o in tabs)]
        if not tabs or tiefe > 3:
            QApplication.processEvents()
            funde.extend(str(x) for x in abgeschnitten(d))
            funde.extend(ueberlappungen(d))
            return
        for t in tabs:
            for i in range(t.count()):
                if t.isTabVisible(i) and t.isTabEnabled(i):
                    t.setCurrentIndex(i)
                    QApplication.processEvents()
                    gehen(t.widget(i), tiefe + 1)
    gehen(d)
    return sorted(set(funde))


def lebenszyklus(d, f):
    """Bedienregeln eines Fensters (UI-Funktionsprüfung 13.12.2026, Paket F): hat ein Elternfenster (liegt nie hinter
    dem Hauptfenster, wird mit ihm zu), passt auf den Bildschirm des Hauptfensters, Escape schließt einen Dialog (bzw.
    fragt nach, dann bleibt er offen und das steht im Bericht). Ergebnis: Liste der Abweichungen (Text)."""
    from PySide6.QtCore import Qt
    abw = []
    if d.parentWidget() is None:
        abw.append("ohne Elternfenster")
    bild = f.size()         # Größe des Hauptfensters = angenommener Bildschirm (ohne Bildschirm ist er 800 × 800)
    m = d.minimumSize().expandedTo(d.minimumSizeHint())
    if m.width() > bild.width() or m.height() > bild.height():
        abw.append(f"Mindestgröße {m.width()}×{m.height()} größer als das Hauptfenster {bild.width()}×{bild.height()}")
    if isinstance(d, QDialog) and d.isVisible():
        try:
            QTest.keyClick(d, Qt.Key_Escape)
            QApplication.processEvents()
            if d.isVisible():
                abw.append("Escape schließt nicht")
        except RuntimeError:
            pass
    return abw


class Rundgang:
    def __init__(self, f):
        self.f = f
        self.klassen = {}       # Klasse -> {"wege": [...], "funde": [...]}
        self.fehler = []        # Ausnahmen beim Auslösen
        self.ausgeloest = 0
        self.gesehen = set()
        self.gedrueckt = set()
        self.stapel_gesehen = set()
        self.tief = False
        self.ebene = 0

    def merken(self, d, weg):
        if isinstance(d, QMessageBox) or d is self.f:
            return
        name = getattr(d, "_rg_stelle", None) or type(d).__name__
        e = self.klassen.setdefault(name, {"wege": [], "funde": []})
        if len(e["wege"]) < 5:
            e["wege"].append(weg)
        if name not in self.gesehen:
            self.gesehen.add(name)
            d.show()
            QApplication.processEvents()
            e["funde"] = fenster_pruefen(d)
            e["lebenszyklus"] = lebenszyklus(d, self.f)
            if self.tief and self.ebene < 1:        # --tief: Knöpfe und Kontextmenüs im Fenster eine Ebene weiter
                self.ebene += 1
                try:
                    d.show()
                    QApplication.processEvents()
                    self.knoepfe(d, weg, fenster=d)
                except RuntimeError:
                    pass
                finally:
                    self.ebene -= 1

    def ausloesen(self, weg, tun):
        vorher = set(QApplication.topLevelWidgets())
        offen = []

        def exec_(d, *a, **k):
            offen.append(d)
            self.merken(d, weg)
            return 0

        def menue_exec(m, *a, **k):
            return None
        # auch auf den Spur-Klassen: das Programm (fenster_wache) setzt dort beim Laden ein eigenes exec
        ziele = [(QDialog, exec_), (QMessageBox, exec_), (QMenu, menue_exec), (_qw.QDialog, exec_),
                 (_qw.QMenu, menue_exec)]
        alt = [(k, k.__dict__.get("exec")) for k, _f in ziele]
        for k, fn in ziele:
            k.exec = fn
        try:
            tun()
            QApplication.processEvents()
        except Exception as e:  # noqa: BLE001 – Rundgang läuft weiter, Fehler kommt in den Bericht
            self.fehler.append(f"{weg}: {type(e).__name__}: {e}")
        finally:
            for k, fn in alt:
                if fn is None:
                    del k.exec
                else:
                    k.exec = fn
        self.ausgeloest += 1
        for w in QApplication.topLevelWidgets():
            if w not in vorher and w is not self.f and w.isVisible() and not isinstance(w, QMenu):
                if w not in offen and isinstance(w, QDialog):
                    self.merken(w, weg)
                w.close()
        for d in offen:
            try:
                d.close()
            except RuntimeError:
                pass
        QApplication.processEvents()

    def menue(self, m, pfad):
        for act in list(m.actions()):
            try:
                if act.menu():
                    self.menue(act.menu(), pfad + "/" + act.menu().title().replace("&", ""))
                    continue
                text = act.text().replace("&", "")
                if act.isSeparator() or not text or not act.isEnabled() or any(x in text for x in AUSLASSEN):
                    continue
            except RuntimeError:
                continue
            self.ausloesen(f"{pfad}/{text}", act.trigger)

    def zeile_waehlen(self, wurzel):
        """Erste Zeile jeder sichtbaren Liste wählen, damit Knöpfe wie „Bearbeiten …“ frei werden."""
        for v in wurzel.findChildren(QAbstractItemView):
            try:
                m = v.model()
                if v.isVisible() and m is not None and m.rowCount() > 0 and not v.selectionModel().hasSelection():
                    v.setCurrentIndex(m.index(0, 0))
            except (RuntimeError, AttributeError):
                continue
        QApplication.processEvents()

    def kontextmenues(self, wurzel, pfad, fenster=None):
        """Kontextmenü jeder sichtbaren Liste einmal anfordern (rechte Maustaste auf die gewählte Zeile)."""
        from PySide6.QtCore import QPoint, Qt
        for v in wurzel.findChildren(QAbstractItemView):
            try:
                if (not v.isVisible() or v.window() is not (fenster or self.f) or id(v) in self.gedrueckt
                        or v.contextMenuPolicy() != Qt.CustomContextMenu):
                    continue
                self.gedrueckt.add(id(v))
                idx = v.currentIndex()
                punkt = v.visualRect(idx).center() if idx.isValid() else QPoint(5, 5)
            except RuntimeError:
                continue
            self.ausloesen(f"{pfad}/Kontextmenü {type(v).__name__}", lambda v=v, p=punkt:
                           v.customContextMenuRequested.emit(p))

    def knoepfe(self, wurzel, pfad, ausser=(), fenster=None):
        self.zeile_waehlen(wurzel)
        self.kontextmenues(wurzel, pfad, fenster)
        knoepfe = [k for k in wurzel.findChildren(QAbstractButton) if k.isVisible() and k.isEnabled()
                   and k.window() is (fenster or self.f) and not k.isCheckable() and id(k) not in self.gedrueckt
                   and not any(t.isAncestorOf(k) for t in ausser)]
        if os.environ.get("RUNDGANG_DEBUG"):
            print("knoepfe", pfad, len(knoepfe), [(k.text() or k.toolTip())[:20] for k in knoepfe], flush=True)
        for k in knoepfe:
            try:
                if not (k.isVisible() and k.isEnabled()):
                    continue
                text = (k.text() or k.toolTip()).replace("&", "").strip()
            except RuntimeError:
                continue
            self.gedrueckt.add(id(k))
            if not text or any(x in text for x in AUSLASSEN):
                continue
            m = k.menu() if hasattr(k, "menu") else None
            if m is not None:
                self.menue(m, f"{pfad}/{text}")
            else:
                self.ausloesen(f"{pfad}/{text}", k.click)

    def seite(self, w, pfad, tiefe=0):
        tabs = [t for t in w.findChildren(QTabWidget) if t.isVisible() and t.window() is self.f
                and t is not self.f.reiter]
        tabs = [t for t in tabs if not any(o is not t and o.isAncestorOf(t) for o in tabs)]
        self.knoepfe(w, pfad, ausser=tabs if tiefe <= 2 else ())
        # Seiten in Seitenstapeln mit Seitenleiste (Einstellungen, Bereiche mit Unterseiten): jede Seite einmal zeigen
        from rohrlaser.einstellungen_nav import SeitenStapel
        if tiefe <= 2:
            stapel = [st for st in w.findChildren(SeitenStapel) if st.isVisible() and st.window() is self.f
                      and not any(t.isAncestorOf(st) for t in tabs)]
            for st in stapel:
                for j in range(st.count()):
                    try:
                        if id(st.widget(j)) in self.stapel_gesehen:
                            continue
                        self.stapel_gesehen.add(id(st.widget(j)))
                        st.setCurrentIndex(j)
                        QApplication.processEvents()
                        self.seite(st.widget(j), f"{pfad}/Seite {j + 1}", tiefe + 1)
                    except RuntimeError:
                        break
        if not tabs or tiefe > 2:
            return
        for t in tabs:
            for i in range(t.count()):
                try:
                    if not (t.isTabVisible(i) and t.isTabEnabled(i)):
                        continue
                    t.setCurrentIndex(i)
                    QApplication.processEvents()
                    self.seite(t.widget(i), f"{pfad}/{t.tabText(i)}", tiefe + 1)
                except RuntimeError:
                    break


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ausgabe")
    ap.add_argument("--register", action="store_true")
    ap.add_argument("--thema", default="Hell")
    ap.add_argument("--groesse", default="1366x728")
    ap.add_argument("--tief", action="store_true", help="auch Knöpfe in geöffneten Fenstern (eine Ebene)")
    arg = ap.parse_args()
    from abnahme_angebote import ANGEBOTE
    from rohrlaser import angebot_fenster, stil
    from rohrlaser.datenbank import Datenbank
    from rohrlaser.fenster import Hauptfenster
    import fenster_inventar
    angebot_fenster.AngebotSeite.CHECK_SOFORT = False
    stil.anwenden(app, arg.thema)
    b, h = (int(x) for x in arg.groesse.split("x"))
    po = Path(tempfile.mkdtemp(prefix="dialogrundgang_")) / "Rohrlaser-Angebotskalkulation"
    (po / "Daten").mkdir(parents=True)
    db = Datenbank(po / "Daten" / "rohrlaser.db")
    f = Hauptfenster(db, po, stumm=True)
    f.resize(b, h)
    f.show()
    v = ANGEBOTE[0]
    a = db.angebot_neu(dict(nummer="A-2026-0100", kunde="Metallbau Beispiel (erfunden)", kundennr="10417",
                            maschine=v["maschine"], stange=v["stange"]))
    for p in v["positionen"]:
        db.position_neu(a, dict(pos=p["pos"], artikel=p["artikel"], bezeichnung=p["bezeichnung"],
                                profil_id=p["profil"], werkstoff_id=p["werkstoff"], laenge=p["laenge"],
                                stueck=p["stueck"]))
    # zweites Angebot als Auftrag, freigegeben für die Produktion: Listen in Aufträge/Produktion/Versand sind nicht
    # leer, Knöpfe wie „Bearbeiten …“ werden frei (Paket F, mehr erreichte Fenster)
    from rohrlaser import auftraege as au, auftrag_av as av
    a2 = db.angebot_neu(dict(nummer="A-2026-0101", kunde="Metallbau Beispiel (erfunden)", kundennr="10417",
                             maschine=v["maschine"], stange=v["stange"]))
    for p in v["positionen"][:2]:
        db.position_neu(a2, dict(pos=p["pos"], artikel=p["artikel"], bezeichnung=p["bezeichnung"],
                                 profil_id=p["profil"], werkstoff_id=p["werkstoff"], laenge=p["laenge"],
                                 stueck=p["stueck"]))
    db.vorgang_setzen(a2, "Beauftragt")
    try:
        av.freigeben(db, au.uebernehmen(db, [a2]), "Prüflauf (erfundene Daten)")
    except Exception as e:  # noqa: BLE001 – ohne Auftrag läuft der Rundgang mit leeren Listen weiter
        print("Auftrag für den Rundgang nicht angelegt:", e, flush=True)
    f.alles_neu_laden()
    f.angebot_oeffnen(a)
    QTest.qWait(1500)
    # stumm gilt nur für den Aufbau: im Rundgang sollen die Knöpfe ihre Fenster öffnen (exec wird abgefangen)
    for w in [f] + f.findChildren(QWidget):
        if isinstance(getattr(w, "stumm", None), bool):
            w.stumm = False
    r = Rundgang(f)
    r.tief = arg.tief
    for i in range(f.reiter.count()):
        try:
            f.show()
            f.reiter.setCurrentIndex(i)
            QApplication.processEvents()
            r.seite(f.reiter.widget(i), f.reiter.tabText(i))
        except RuntimeError:
            continue
        print(f"{f.reiter.tabText(i)}: {len(r.klassen)} Fensterklassen", flush=True)
    f.show()
    for act in f.menuBar().actions():
        if act.menu():
            r.menue(act.menu(), "Menü " + act.menu().title().replace("&", ""))
    print(f"Menüs: {len(r.klassen)} Fensterklassen", flush=True)
    erzeugt = sorted(ERZEUGT)
    bericht = dict(thema=arg.thema, groesse=arg.groesse, ausgeloest=r.ausgeloest, klassen=r.klassen,
                   fehler=r.fehler, erzeugt=erzeugt)
    Path(arg.ausgabe).write_text(json.dumps(bericht, ensure_ascii=False, indent=1), encoding="utf-8")
    ohne = sorted(k for k, e in r.klassen.items() if not e["funde"])
    abw = {k: e["lebenszyklus"] for k, e in r.klassen.items() if e.get("lebenszyklus")}
    print(f"Lebenszyklus: {len(abw)} Fensterklassen mit Abweichung", flush=True)
    for k, x in sorted(abw.items()):
        print(f"  {k}: {'; '.join(x)}", flush=True)
    print(f"{r.ausgeloest} Auslöser, {len(r.klassen)} Fensterklassen, davon {len(ohne)} ohne Funde, "
          f"{len(r.fehler)} Fehler beim Auslösen")
    print(f"Erzeugt: {sum(k.startswith('Adhoc:') for k in erzeugt)} direkt erzeugte Fenster, "
          f"{sum(k.startswith('Menü:') for k in erzeugt)} Menü-Stellen", flush=True)
    if arg.register:
        reg = json.loads(fenster_inventar.REGISTER.read_text(encoding="utf-8"))
        n = 0
        # direkt erzeugte Fenster: geöffnet und ohne Funde; Menüs: beim Auslösen fehlerfrei aufgebaut
        menues = [k for k in erzeugt if k.startswith("Menü:")]
        for k in ohne + menues:
            e = reg.get(k if ":" in k else f"Klasse:{k}")
            if e and e["stand"] == "offen" and e["paket"] not in GESCHUETZT:
                e["stand"] = "geprüft"
                n += 1
        fenster_inventar.register_schreiben(reg)
        print(f"Register: {n} Einträge auf „geprüft“")
    f.close()
    db.schliessen()


if __name__ == "__main__":
    main()
