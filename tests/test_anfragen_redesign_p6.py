"""A-2026-004 Paket 6: Aktionsleiste der Anfrageverwaltung (Freigabe Patrick 03.12.2026, Designkonzept Abschnitt 2).

  L1 Eine Leiste: Bearbeiter links, sichtbare Aktionen, „Weitere Aktionen ▾“ (Priorität als Untermenü, Löschen …
     abgesetzt am Ende), Hauptaktion rechts blau mit ↵; Abwesenheit im Menü ⋯ der Seite
  L2 Vergleich alt = neu je Zustand (Neu, In Bearbeitung, Erledigt, Gelöscht) × Rolle (eigene, fremde) × Lesemodus:
     was die Leiste zeigt bzw. sperrt, entspricht genau dem Aktionsregister (Quelle _knoepfe)
  L3 Klicks laufen über das Register: Hauptaktion übernimmt, Priorität über das Untermenü, gesperrte Aktion tut nichts

Aufruf: python tests/test_anfragen_redesign_p6.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import anfragen  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_aktionen as aakt  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
ALT = (datetime.datetime.now() - datetime.timedelta(minutes=30)).timestamp()


def ablegen(ordner, name, inhalt):
    o = ordner / Path(name).stem
    o.mkdir(parents=True, exist_ok=True)
    p = o / name
    p.write_bytes(inhalt)
    os.utime(p, (ALT, ALT))
    return p


db = Datenbank(tmp / "prog" / "rohrlaser.db")
db.einstellung_setzen("benutzer_kuerzel", "PB")
db.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
inbox = tmp / "Eingang"
inbox.mkdir()
db.einstellung_setzen(anfragen.EINSTELLUNG, str(inbox))
for n in ("rohr_a", "rohr_b", "rohr_c", "rohr_d"):
    ablegen(inbox, f"{n}.step", b"ISO-10303-21; " + n.encode())
fenster = Hauptfenster(db, tmp / "prog", stumm=True)
seite = fenster.anfragen_seite
seite.neu_laden()
nr = {a.betreff: a.nr for a in seite.akten}

# ---------------------------------------------------------------------------------------------- L1
seite.waehlen(nr["rohr_a"])
haupt, knoepfe, menue = seite.leiste_aktionen()
assert haupt == "uebernehmen" and seite.k_haupt.text().endswith("↵") and seite.k_haupt.objectName() == "primaer"
assert knoepfe == ["kalkulieren", "keine"], knoepfe
assert menue[-1] == "prioritaet" or "prioritaet" in menue, menue
assert "loeschen" in menue and "abwesenheit" not in menue + knoepfe
acts = [q for q in seite.k_weitere.menue.actions()]
texte = [q.text() for q in acts]
i_loe = texte.index("Löschen …")
assert acts[i_loe - 1].isSeparator() and texte.index("Priorität") < i_loe, texte
assert not seite.wahl_bearbeiter.isHidden() and not seite.alte_knoepfe.isVisible()
lay = seite.leiste.layout()
assert lay.itemAt(0).widget() is seite.wahl_bearbeiter and lay.itemAt(lay.count() - 1).widget() is seite.k_haupt
assert seite.aktion_abwesenheit in seite.seitenmenue.actions() and seite.aktion("abwesenheit").sichtbar
assert seite.leiste.sizeHint().width() < 720, seite.leiste.sizeHint().width()
ok("Leiste: Bearbeiter links, Kalkulieren/Keine Anfrage, Weitere Aktionen ▾, Übernehmen ↵ rechts; Abwesenheit im ⋯")

# ---------------------------------------------------------------------------------------------- L2


def vergleichen(was):
    a = seite.akte()
    z = aakt.zustand_von(a)
    haupt_, sichtbar, menue_ = aakt.ORT[z]

    def soll(ids):
        out = []
        for k in ids:
            zs = seite.aktion(k)
            if zs.sichtbar:
                out.append(k if zs.frei else f"{k} (gesperrt)")
        return out
    ist = seite.leiste_aktionen()
    erwartet = ((soll([haupt_]) or [None])[0], soll(sichtbar), soll([k for k in menue_ if k != "prioritaet"])
                + soll([k for k in menue_ if k == "prioritaet"]))
    assert ist == erwartet, (was, ist, erwartet)
    return ist


gesehen = {}
seite.waehlen(nr["rohr_b"])
for lesen in (False, True):
    db.nur_lesen = lesen
    seite._knoepfe(seite.akte())
    gesehen[("neu", lesen)] = vergleichen(("neu", lesen))
db.nur_lesen = False
seite.waehlen(nr["rohr_b"])
seite.aktion("uebernehmen").ausfuehren()
seite.waehlen(nr["rohr_b"])
for rolle in ("PB", "MK"):
    db.nur_lesen = False
    db.einstellung_setzen("benutzer_kuerzel", rolle)
    for lesen in (False, True):
        db.nur_lesen = lesen
        seite._knoepfe(seite.akte())
        gesehen[("bearbeitung", rolle, lesen)] = vergleichen(("bearbeitung", rolle, lesen))
db.nur_lesen = False
db.einstellung_setzen("benutzer_kuerzel", "PB")
seite._knoepfe(seite.akte())
assert gesehen[("bearbeitung", "PB", False)][0] == "kalkulieren"
assert gesehen[("bearbeitung", "PB", False)][1] == ["bearbeiter", "erledigen"], gesehen
assert all("gesperrt" in k for k in gesehen[("bearbeitung", "PB", True)][1]), gesehen
erl = seite.aktion("erledigen").ausfuehren()
seite.ordner_waehlen(ak.ERLEDIGT)
seite.waehlen(erl.nr)
for lesen in (False, True):
    db.nur_lesen = lesen
    seite._knoepfe(seite.akte())
    gesehen[("erledigt", lesen)] = vergleichen(("erledigt", lesen))
db.nur_lesen = False
assert gesehen[("erledigt", False)][0] == "wieder" and not seite.k_haupt.text().endswith("↵")
seite.ordner_waehlen("neu")
seite.waehlen(nr["rohr_c"])
weg = seite.aktion("loeschen").ausfuehren("Test")
assert weg is not None and weg.geloescht
seite.ordner_waehlen(ak.GELOESCHT)
seite.waehlen(weg.nr)
for lesen in (False, True):
    db.nur_lesen = lesen
    seite._knoepfe(seite.akte())
    gesehen[("geloescht", lesen)] = vergleichen(("geloescht", lesen))
db.nur_lesen = False
assert gesehen[("geloescht", False)] == ("wiederherstellen", [], []), gesehen[("geloescht", False)]
ok(f"Vergleich alt = neu: {len(gesehen)} Fälle Zustand × Rolle × Lesemodus, Leiste = Aktionsregister")

# ---------------------------------------------------------------------------------------------- L3
seite.ordner_waehlen("neu")
seite.waehlen(nr["rohr_d"])
assert seite.leiste_aktionen()[0] == "uebernehmen"
seite.prio_aktionen["hoch"].trigger()
assert seite.akte(nr["rohr_d"]).prioritaet == "hoch"
seite.waehlen(nr["rohr_d"])
assert seite.prio_aktionen["hoch"].isChecked()
db.nur_lesen = True
seite._knoepfe(seite.akte())
seite.k_haupt.click()                           # gesperrt: nichts passiert
assert seite.akte(nr["rohr_d"]).status == ak.NEU
db.nur_lesen = False
seite._knoepfe(seite.akte())
seite.k_haupt.click()
assert seite.akte(nr["rohr_d"]).status == ak.BEARBEITUNG and seite.akte(nr["rohr_d"]).bearbeiter == "PB"
ok("Klicks über das Register: Priorität über das Untermenü, Hauptaktion übernimmt, gesperrt tut nichts")
print("Alle Tests bestanden.")
from testende import beenden  # noqa: E402
beenden()                       # Qt-Abbau beim Beenden stürzt im Container sonst manchmal ab (Segfault nach „Alle Tests bestanden“)
