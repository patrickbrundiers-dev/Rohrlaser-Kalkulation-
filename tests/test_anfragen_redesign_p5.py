"""A-2026-004 Paket 5: Detailbereich der Anfrageverwaltung (Freigabe Patrick 03.12.2026, Designkonzept Abschnitt 2).

  D1 Kopf: Betreff als Titel, Nr./Von/Eingang, Chips Status, Priorität, Bearbeiter; ohne Auswahl „Keine Anfrage
     gewählt“
  D2 Band „Nächster Schritt“: nächste Aktion mit Stufe, Rückfrage …/Wartet … im Band, Warten beenden nur im
     Wartezustand (Klick beendet ihn), Erledigt ohne Band
  D3 Reiter: Übersicht (Karten) · E-Mails · Dateien · Technik · Verlauf mit Zählern; Erkannt/Fehlt in Technik, Verlauf nicht
     in der Übersicht

Aufruf: python tests/test_anfragen_redesign_p5.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import re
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
for n in ("rohr_a", "rohr_b"):
    ablegen(inbox, f"{n}.step", b"ISO-10303-21; " + n.encode())
fenster = Hauptfenster(db, tmp / "prog", stumm=True)
seite = fenster.anfragen_seite
seite.neu_laden()
nr = {a.betreff: a.nr for a in seite.akten}

# ---------------------------------------------------------------------------------------------- D1
seite._zeigen(None)
assert "Keine Anfrage gewählt" in seite.kopf_text() and seite.schritt.isHidden() and seite.kopf_titel.isHidden()
seite.waehlen(nr["rohr_a"])
assert seite.kopf_titel.text() == "rohr_a" and not seite.kopf_titel.isHidden()
assert nr["rohr_a"] in seite.kopf.text() and "Eingang" in seite.kopf.text()
chips = seite.kopf_text()
assert ak.STATUS_TEXT[ak.NEU] in chips
seite.prioritaet("hoch")
seite.waehlen(nr["rohr_a"])
assert ak.PRIORITAET_TEXT["hoch"] in seite.kopf_text()
ok("Kopf: Betreff als Titel, Nr./Eingang, Chips Status und Priorität; ohne Auswahl „Keine Anfrage gewählt“")

# ---------------------------------------------------------------------------------------------- D2
assert not seite.schritt.isHidden() and "Nächste Aktion" in seite.kopf_text()
assert seite.k_rueckfrage.parent() is seite.schritt and seite.k_warten.parent() is seite.schritt
assert seite.schritt_aktionen() == []
neu = seite.uebernehmen()
seite.waehlen(neu.nr)
assert "PB" in seite.kopf_text()
seite.warten_setzen("intern", datetime.date.today() + datetime.timedelta(days=3), "Preis klären")
assert "weiter" in seite.schritt_aktionen() and "Wartet:" in seite.kopf_text()
assert seite.schritt.objectName().startswith("hinweis_")
seite.schritt_knoepfe["weiter"].click()
assert not seite.akte(neu.nr).stand["warten"] and "weiter" not in seite.schritt_aktionen()
erl = seite.aktion("erledigen").ausfuehren()
seite.ordner_waehlen(ak.ERLEDIGT)
seite.waehlen(erl.nr)
assert seite.akte().status == ak.ERLEDIGT and "Keine Frist" not in seite.kopf_text()
ok("Band „Nächster Schritt“: Stufe, Rückfrage/Wartet im Band, Warten beenden nur beim Warten, Erledigt ohne Frist")

# ---------------------------------------------------------------------------------------------- D3
texte = [t.replace("&&", "&") for t in seite.reiter_texte()]
assert texte[0] == "Übersicht" and texte[1].startswith("E-Mails") and texte[2].startswith("Dateien") \
    and texte[3].startswith("Technik") and texte[4].startswith("Verlauf"), texte
seite.ordner_waehlen("neu")
seite.waehlen(nr["rohr_b"])
texte = seite.reiter_texte()
assert re.fullmatch(r"Verlauf \(\d+\)", texte[4]) and re.fullmatch(r"Dateien \(\d+\)", texte[2]), texte
assert "Erkannt" in seite.technik.toPlainText() or "Fehlt" in seite.technik.toPlainText(), seite.technik.toPlainText()
assert "Verlauf:" not in seite.inhalt.toPlainText() and "Verlauf:" in seite.chronik.toPlainText()
assert "Erkannt" not in seite.inhalt.toPlainText() and "Phase:" in seite.inhalt.toPlainText()
assert seite.detail_text().count("Verlauf:") == 1
uebersicht = seite.inhalt.toPlainText()
for titel in ("Kunde und Herkunft", "Stand", "Hinweise", "Anhänge ("):
    assert titel in uebersicht, (titel, uebersicht[:600])
assert uebersicht.index("Phase:") > uebersicht.index("Stand"), uebersicht[:600]
assert "letzte Aktivität" in seite.kopf_text() and "Nächster Schritt" in seite.kopf_text(), seite.kopf_text()
ok("Reiter mit Zählern: Übersicht als Karten, E-Mails, Dateien, Technik, Verlauf; Kopf mit letzter Aktivität")
print("Alle Tests bestanden.")
from testende import beenden  # noqa: E402
beenden()                       # Qt-Abbau beim Beenden stürzt im Container sonst manchmal ab (Segfault nach „Alle Tests bestanden“)
