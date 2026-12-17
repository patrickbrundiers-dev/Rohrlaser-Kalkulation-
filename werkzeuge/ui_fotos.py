"""Bildschirmfotos aller Seiten (UI 3.0, Paket U0 Messbasis, 16.12.2026). Nur Entwicklung, ändert nichts am Programm.

Startet das echte Hauptfenster ohne Bildschirm mit erfundenen Testangeboten und fotografiert:
  haupt_*      jeden sichtbaren Hauptbereich der Seitenleiste
  sub_*        jeden Unterreiter darin (rekursiv, auch Reiter in Reitern)
  angebot_*    jeden Reiter und Unterreiter eines geöffneten Testangebots
  einst_*      jede Seite der Einstellungen
Die Dialogfenster fotografiert werkzeuge/dialog_direkt.py --fotos ORDNER. Zwei Fotoordner vergleicht
werkzeuge/ui_bildvergleich.py (Vorher/Nachher je PR).

Dateinamen sind stabil (Pfad der Reiter, ohne Zähler), damit Vorher und Nachher zueinander finden. Neben die Bilder
schreibt das Werkzeug fotos.json (Name -> Pfad der Reiter, Größe).

Aufruf (nicht als root, braucht PostgreSQL):
  python werkzeuge/mit_pg.py -- python werkzeuge/ui_fotos.py ZIEL [--thema Hell|Dunkel] [--groesse 1366x728]
      [--nur haupt,angebot,einst] [--max N]
"""
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QLocale  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QTabWidget  # noqa: E402

TEILE = ("haupt", "angebot", "einst")


def dateiname(pfad):
    """Stabiler Dateiname aus dem Reiterpfad: nur Buchstaben, Ziffern und _, höchstens 90 Zeichen."""
    t = re.sub(r"[^0-9A-Za-zÄÖÜäöüß]+", "_", pfad.replace("&&", "&").replace("&", "")).strip("_")
    return t[:90] or "leer"


def testdaten(db, anzahl=3):
    """Erfundene Testangebote aus den Abnahmeangeboten (Kundenname mit „(erfunden)“)."""
    from abnahme_angebote import ANGEBOTE
    ids = []
    for v in ANGEBOTE[:anzahl]:
        a = db.angebot_neu(dict(nummer=v["nummer"].replace("ABN", "A-2026"), kunde=v["kunde"] + " (erfunden)",
                                kundennr="10417", maschine=v["maschine"], stange=v["stange"]))
        for p in v["positionen"]:
            db.position_neu(a, dict(pos=p["pos"], artikel=p["artikel"], bezeichnung=p["bezeichnung"],
                                    profil_id=p["profil"], werkstoff_id=p["werkstoff"], laenge=p["laenge"],
                                    stueck=p["stueck"], schneidweg=p.get("schneidweg"),
                                    einstiche=p.get("einstiche")))
        ids.append(a)
    return ids


class Fotograf:
    def __init__(self, ziel, f, maximal=0):
        self.ziel, self.f, self.maximal = Path(ziel), f, maximal
        self.ziel.mkdir(parents=True, exist_ok=True)
        self.liste = {}

    def warte(self, n=4):
        for _ in range(n):
            QApplication.processEvents()
        QTest.qWait(60)

    def foto(self, art, pfad, w=None):
        if self.maximal and len(self.liste) >= self.maximal:
            return
        name = f"{art}_{dateiname(pfad)}"
        while name in self.liste:            # gleicher Pfad zweimal (gleich benannte Reiter): eindeutig machen
            name += "_"
        self.warte()
        bild = (w or self.f).grab()
        bild.save(str(self.ziel / f"{name}.png"))
        self.liste[name] = dict(pfad=pfad, breite=bild.width(), hoehe=bild.height())

    def reiter_rekursiv(self, w, pfad, art):
        for tw in w.findChildren(QTabWidget):
            p, tiefer = tw.parentWidget(), False
            while p is not None and p is not w:          # nur Reiterfelder dieser Ebene
                if isinstance(p, QTabWidget):
                    tiefer = True
                    break
                p = p.parentWidget()
            if tiefer:
                continue
            for j in range(tw.count()):
                if not tw.isTabVisible(j):
                    continue
                tw.setCurrentIndex(j)
                name = f"{pfad} > {tw.tabText(j).replace('&', '')}"
                self.foto(art, name)
                self.reiter_rekursiv(tw.widget(j), name, art)


def seite_zeigen(bereich, seite, fehler):
    """Einstellungsseite zeigen; scheitert das, steht sie in fehler (Liste) und das Foto fehlt sichtbar statt still
    (Codex-Befund #936: sonst fehlte die Seite unbemerkt in der Basis bzw. erschiene im Vergleich als entfernt)."""
    try:
        bereich.zeigen(seite)
        return True
    except Exception as e:  # noqa: BLE001  ein Fehler darf den Rundgang nicht beenden, wird aber gemeldet
        fehler.append(f"Einstellungen {getattr(seite, 'schluessel', '?')}: {type(e).__name__}: {e}")
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ziel")
    ap.add_argument("--thema", default="Hell")
    ap.add_argument("--groesse", default="1366x728")
    ap.add_argument("--nur", default=",".join(TEILE))
    ap.add_argument("--max", type=int, default=0, help="höchstens so viele Fotos (Schnelltest)")
    arg = ap.parse_args()
    fehler = []
    nur = set(arg.nur.split(","))
    QLocale.setDefault(QLocale(QLocale.German, QLocale.Germany))
    app = QApplication(sys.argv[:1])
    for n in ("information", "warning", "critical", "question"):
        setattr(QMessageBox, n, staticmethod(lambda *a, **k: QMessageBox.No))
    from rohrlaser import stil
    from rohrlaser.datenbank import Datenbank
    from rohrlaser.fenster import Hauptfenster
    stil.anwenden(app, arg.thema)
    b, h = (int(x) for x in arg.groesse.split("x"))
    po = Path(tempfile.mkdtemp(prefix="uifotos_")) / "Rohrlaser-Angebotskalkulation"
    (po / "Daten").mkdir(parents=True)
    db = Datenbank(po / "Daten" / "rohrlaser.db")
    f = Hauptfenster(db, po, stumm=True)
    f.resize(b, h)
    f.show()
    ids = testdaten(db)
    f.alles_neu_laden()
    fo = Fotograf(arg.ziel, f, arg.max)
    hr = f.reiter
    if "haupt" in nur:
        for i in range(hr.count()):
            if not hr.isTabVisible(i):
                continue
            hr.setCurrentIndex(i)
            w = hr.widget(i)
            if hasattr(w, "neu_laden"):
                try:
                    w.neu_laden()
                except Exception:  # noqa: BLE001 – Foto trotzdem, Fehler sieht man im Bild
                    pass
            titel = hr.tabText(i).replace("&", "")
            fo.foto("haupt", titel)
            fo.reiter_rekursiv(w, titel, "sub")
    if "angebot" in nur and ids:
        f.angebot_oeffnen(ids[min(1, len(ids) - 1)])
        QTest.qWait(1200)
        seite = f.reiter.currentWidget()
        r = getattr(seite, "reiter", None)
        if r is not None:
            for i in range(r.count()):
                if not r.isTabVisible(i):
                    continue
                r.setCurrentIndex(i)
                titel = "Angebot > " + r.tabText(i).replace("&", "")
                fo.foto("angebot", titel)
                fo.reiter_rekursiv(r.widget(i), titel, "angebot")
            r.setCurrentIndex(0)
    if "einst" in nur and hasattr(f, "einstellungen") and hasattr(f, "bereich"):
        f.reiter.setCurrentWidget(f.bereich)
        for s in f.einstellungen.seiten:
            if seite_zeigen(f.bereich, s, fehler):
                fo.foto("einst", f"{getattr(s, 'schluessel', '?')} {getattr(s, 'titel', '')}")
    (fo.ziel / "fotos.json").write_text(json.dumps(dict(thema=arg.thema, groesse=arg.groesse, fotos=fo.liste,
                                                        fehler=fehler),
                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(fo.liste)} Fotos in {fo.ziel}", flush=True)
    for z in fehler:
        print(f"FEHLER beim Fotografieren: {z}", flush=True)
    f.close()
    db.schliessen()


if __name__ == "__main__":
    main()
