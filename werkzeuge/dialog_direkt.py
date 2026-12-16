"""Dialog-Direktaufruf (UI-Funktionsprüfung 13.12.2026, Paket F). Nur Entwicklung, ändert nichts am Programm.

Der Dialog-Rundgang (werkzeuge/dialog_rundgang.py) erreicht nur Fenster, deren Knopf ohne passende Daten frei ist.
Dieses Werkzeug baut jede Dialogklasse des Programms direkt: die Pflichtargumente des Konstruktors werden nach ihrem
Namen mit erfundenen Testdaten belegt (Hauptfenster, Datenbank, geöffnetes Testangebot mit Positionen, Titel …).
Klassen, die sich so nicht bauen lassen, stehen mit Grund im Bericht. Jedes gebaute Fenster wird wie im Rundgang
geprüft (abgeschnittene Texte, Überlappungen, herausragende Elemente, Bedienregeln: Elternfenster, Mindestgröße,
Escape schließt) und danach geschlossen und gelöscht.

Rückfragen antworten „Nein“, Dateiauswahl bricht ab, Links und Ordner werden nicht geöffnet, exec() startet keine
Schleife. Bereiche anderer Aufträge (Staffeln 2.0, Nachkalkulation 2.0, Rahmengenerator 2.0) werden nur gemessen.

Aufruf (nicht als root, braucht PostgreSQL):
  python werkzeuge/mit_pg.py -- python werkzeuge/dialog_direkt.py AUSGABE.json [--thema Hell] [--groesse 1366x728]
      [--register] [--fotos ORDNER]
"""
import argparse
import importlib
import inspect
import json
import pkgutil
import signal
import sys
import tempfile
import traceback
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "tests"), str(HIER)]

import dialog_rundgang as dr  # noqa: E402  (setzt offscreen, Rückfragen, Dateiauswahl)
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QMessageBox, QWidget  # noqa: E402

GRENZE_S = 20       # Bau eines Fensters dauert länger: abbrechen und im Bericht vermerken


class _Zeit(Exception):
    pass


def _alarm(*_):
    raise _Zeit()


def klassen():
    """Alle QDialog-Unterklassen, die in einem Modul von rohrlaser definiert sind (Modul, Name, Klasse)."""
    import rohrlaser
    gefunden, fehler = [], []
    for m in sorted(pkgutil.iter_modules(rohrlaser.__path__), key=lambda m: m.name):
        try:
            mod = importlib.import_module(f"rohrlaser.{m.name}")
        except Exception as e:  # noqa: BLE001 – Modul ohne Qt-Fenster (z. B. nur Windows) im Bericht
            fehler.append(f"{m.name}: {type(e).__name__}: {e}")
            continue
        for name, k in vars(mod).items():
            if inspect.isclass(k) and issubclass(k, QDialog) and k.__module__ == mod.__name__:
                gefunden.append((m.name, name, k))
    return gefunden, fehler


class Belegung:
    """Testwerte für Konstruktor-Argumente nach Namen (erfundene Daten)."""

    def __init__(self, f, db, seite, a):
        self.f, self.db, self.seite, self.a = f, db, seite, a

    def wert(self, name, eltern_seite=False):
        f, db, s = self.f, self.db, self.seite
        haupt = s if eltern_seite else f
        tabelle = {
            "parent": haupt, "eltern": haupt, "fenster": f, "f": f, "haupt": f, "hauptfenster": f, "elternfenster": f,
            "seite": s, "angebot_seite": s, "db": db, "datenbank": db,
            "titel": "Prüfung (erfundene Daten)", "text": "Prüftext (erfundene Daten)", "hinweis": "Prüfhinweis",
            "frage": "Prüffrage?", "name": "Prüfung", "nummer": "A-2026-0100",
            "angebot_id": self.a, "angebot": db.angebot(self.a), "kopf": db.angebot(self.a),
            "positionen": list(s.positionen), "p": dict(s.positionen[0]), "position": dict(s.positionen[0]),
            "pos": dict(s.positionen[0]), "einst": db.einstellungen() if hasattr(db, "einstellungen") else {},
            "profile": db.kontext().profile, "werkstoffe": db.kontext().werkstoffe,
            "profil": next(iter(db.kontext().profile.values())), "material": dict(s.positionen[0]),
            "zeilen": [], "liste": [], "eintraege": [], "daten": {}, "werte": {}, "treffer": [], "teile": [],
            "dateien": [], "spalten": [], "alle": [], "gruppen": [], "tabellen": [], "lieferanten": [],
            "saetze": [], "akten": [], "anzahl": 1, "alt": "", "suche": "", "ansicht": s,
        }
        if name in tabelle:
            return tabelle[name]
        raise LookupError(name)


# signal.alarm gibt es nur unter POSIX; unter Windows läuft der Bau ohne Zeitgrenze (Codex-Review #906)
_MIT_ALARM = hasattr(signal, "SIGALRM") and hasattr(signal, "alarm")


def bauen(k, belegung):
    """Fenster bauen; Ergebnis (fenster, None) oder (None, Grund)."""
    try:
        sig = inspect.signature(k.__init__)
    except (TypeError, ValueError) as e:
        return None, f"Signatur: {e}"
    pflicht = [p for n, p in list(sig.parameters.items())[1:]
               if p.default is inspect.Parameter.empty and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    # ein optionales Elternfenster wird wie im Programm übergeben (ohne wäre „ohne Elternfenster“ ein Fund des
    # Werkzeugs, nicht des Programms)
    eltern = [n for n, p in list(sig.parameters.items())[1:]
              if p.default is not inspect.Parameter.empty and n in ("parent", "eltern", "fenster", "haupt", "f")]
    letzter = None
    for eltern_seite in (False, True):
        try:
            args = [belegung.wert(p.name, eltern_seite) for p in pflicht]
            kw = {n: belegung.wert(n, eltern_seite) for n in eltern}
        except LookupError as e:
            return None, f"Argument „{e.args[0]}“ ohne Testwert"
        if _MIT_ALARM:
            signal.alarm(GRENZE_S)
        try:
            return k(*args, **kw), None
        except _Zeit:
            return None, f"Bau dauert über {GRENZE_S} s"
        except Exception as e:  # noqa: BLE001 – Grund in den Bericht, nächste Belegung versuchen
            letzter = f"{type(e).__name__}: {e}"[:300]
        finally:
            if _MIT_ALARM:
                signal.alarm(0)
    return None, letzter


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ausgabe")
    ap.add_argument("--thema", default="Hell")
    ap.add_argument("--groesse", default="1366x728")
    ap.add_argument("--register", action="store_true")
    ap.add_argument("--fotos", default="", help="Ordner: je gebautem Fenster ein Bild dialog_Modul.Klasse.png (UI 3.0 U0)")
    arg = ap.parse_args()
    from abnahme_angebote import ANGEBOTE
    from rohrlaser import angebot_fenster, stil
    from rohrlaser.datenbank import Datenbank
    from rohrlaser.fenster import Hauptfenster
    angebot_fenster.AngebotSeite.CHECK_SOFORT = False
    app = QApplication.instance()
    stil.anwenden(app, arg.thema)
    b, h = (int(x) for x in arg.groesse.split("x"))
    po = Path(tempfile.mkdtemp(prefix="dialogdirekt_")) / "Rohrlaser-Angebotskalkulation"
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
    f.alles_neu_laden()
    f.angebot_oeffnen(a)
    QTest.qWait(1500)
    seite = f.reiter.currentWidget()
    belegung = Belegung(f, db, seite, a)
    if _MIT_ALARM:
        signal.signal(signal.SIGALRM, _alarm)
    alt = QDialog.exec, QMessageBox.exec, QMenu.exec
    QDialog.exec = lambda d, *x, **y: 0
    QMessageBox.exec = lambda d, *x, **y: QMessageBox.No
    QMenu.exec = lambda m, *x, **y: None

    gefunden, modulfehler = klassen()
    bericht = dict(thema=arg.thema, groesse=arg.groesse, klassen={}, modulfehler=modulfehler)
    gebaut = 0
    for modul, name, k in gefunden:
        vorher = set(QApplication.topLevelWidgets())
        d, grund = bauen(k, belegung)
        e = dict(modul=modul)
        if d is None:
            e["nicht_gebaut"] = grund
        else:
            gebaut += 1
            try:
                d.show()
                QApplication.processEvents()
                if arg.fotos:
                    Path(arg.fotos).mkdir(parents=True, exist_ok=True)
                    d.grab().save(str(Path(arg.fotos) / f"dialog_{modul}.{name}.png"))
                e["funde"] = dr.fenster_pruefen(d)
                e["lebenszyklus"] = dr.lebenszyklus(d, f)
            except Exception:  # noqa: BLE001 – Absturz beim Prüfen ist selbst ein Befund
                e["fehler"] = traceback.format_exc(limit=3)[-600:]
            for w in QApplication.topLevelWidgets():
                if w not in vorher and w is not f:
                    try:
                        w.close()
                        w.deleteLater()
                    except RuntimeError:
                        pass
            QApplication.processEvents()
        bericht["klassen"][f"{modul}.{name}"] = e
        print(f"{'OK  ' if d is not None else '--  '} {modul}.{name}"
              + (f"  ({grund})" if d is None else
                 f"  Funde {len(e.get('funde', []))}, Bedienregeln {len(e.get('lebenszyklus', []))}"), flush=True)
    QDialog.exec, QMessageBox.exec, QMenu.exec = alt
    Path(arg.ausgabe).write_text(json.dumps(bericht, ensure_ascii=False, indent=1), encoding="utf-8")
    mit = {n: e for n, e in bericht["klassen"].items() if e.get("funde") or e.get("lebenszyklus") or e.get("fehler")}
    print(f"{len(gefunden)} Dialogklassen, {gebaut} gebaut, {len(mit)} mit Fund", flush=True)
    for n, e in sorted(mit.items()):
        print(f"  {n}: " + "; ".join(e.get("funde", [])[:3] + e.get("lebenszyklus", [])
                                     + ([e["fehler"].splitlines()[-1]] if e.get("fehler") else [])), flush=True)
    if arg.register:
        import fenster_inventar
        reg = json.loads(fenster_inventar.REGISTER.read_text(encoding="utf-8"))
        n = 0
        for name, e in bericht["klassen"].items():
            r = reg.get(f"Klasse:{name.split('.')[-1]}")
            if (r and r["stand"] == "offen" and r["paket"] not in dr.GESCHUETZT and "nicht_gebaut" not in e
                    and not e.get("funde") and not e.get("lebenszyklus") and not e.get("fehler")):
                r["stand"] = "geprüft"
                n += 1
        fenster_inventar.register_schreiben(reg)
        print(f"Register: {n} Fensterklassen auf „geprüft“")
    for w in QApplication.topLevelWidgets():
        if isinstance(w, QWidget) and w is not f:
            w.close()
    f.close()
    db.schliessen()


if __name__ == "__main__":
    main()
