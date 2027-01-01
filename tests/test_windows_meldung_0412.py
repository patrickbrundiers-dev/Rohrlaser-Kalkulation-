"""Windows-Meldungen der Anfragen nur EINMAL (Patrick 04.12.2026: „Die Windows-Benachrichtigung kommt sehr oft bei
offenen Anfragen, die selbst gebaute Benachrichtigung funktioniert“).

Jede Windows-Meldung der Seite Anfragen (neue Anfrage, Antwort des Kunden, fällige/überfällige Anfragen, Virusfund)
hat jetzt einen Schlüssel je Anfrage und wird je Arbeitsplatz gemerkt (Einstellung anfragen_windows_gemeldet): dieselbe
Anfrage meldet sich nie zweimal, auch nicht nach einem Neustart, einem Lesefehler, einer kurz leeren Liste oder wenn der
Tagesmerker der Erinnerung nicht gespeichert werden kann. Nur erfundene Testmails.

Aufruf: python tests/test_windows_meldung_0412.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import mail_testdateien as mt  # noqa: E402
from rohrlaser import anfragen  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
ein = tmp / "eingang"
ein.mkdir()
ALT = time.time() - 14 * 86400      # seit zwei Wochen offen: Erinnerung fällig (auch am Wochenende,
                                    # Frist zählt Arbeitstage; 3 Tage waren sonntags noch nicht fällig)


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



from rohrlaser import anfragen_seite as ase  # noqa: E402

for _ in range(3):
    runde()
assert len(seite.akten) == 2 and all(a.status == ak.NEU for a in seite.akten)
erste = meldungen()
assert len(erste) <= 1, erste                   # höchstens die Erinnerung des Tages
mittag = datetime.datetime.combine(datetime.date.today(), datetime.time(12, 0))

# 1) Tagesmerker der Erinnerung geht verloren (z. B. nicht gespeichert): trotzdem keine zweite Meldung
for _ in range(5):
    db.einstellung_setzen(ase.ERINNERT, "")
    seite._erinnern(mittag)
    runde()
erinn = [m for m in meldungen() if "fällig" in m or "warte" in m]
assert len(erinn) == 1, meldungen()
ok("Offene Anfragen: Erinnerung höchstens einmal am Tag, auch wenn der Tagesmerker verloren geht")

# 2) neue Anfrage: einmal; danach kurz leere Liste und Neustart des Fensters -> nicht noch einmal
mail_ablegen("Anfrage Winkel", "eva@winkel.example", b"ISO-10303-21; Winkel")
runde()
runde()
assert meldungen().count("Neue Anfrage") == 1, meldungen()
vorher = len(meldungen())
seite._bekannt = set()          # wie eine neu aufgebaute Liste (Akten kurz nicht gelesen)
seite._gemeldet = None          # Gedächtnis aus der Einstellung neu lesen (wie nach einem Neustart)
runde()
runde()
assert len(meldungen()) == vorher, meldungen()[vorher:]
f2 = Hauptfenster(db, tmp / "prog", stumm=True)         # Neustart: neues Fenster, gleiche Daten
f2.meldung_immer = True
for _ in range(2):
    f2.anfragen_seite.neu_laden()
    f2.anfragen_seite._bekannt = set()
    f2.anfragen_seite.neu_laden()
    f2.anfragen_seite._erinnern(mittag)
assert not f2.__dict__.get("windows_meldungen"), f2.__dict__.get("windows_meldungen")
ok("Neue Anfrage: genau eine Windows-Meldung; leere Liste, neu gelesenes Gedächtnis und Neustart melden nicht erneut")

# 3) Gedächtnis: Schlüssel je Anfrage, alte Schlüssel fallen nach GEMELDET_TAGE weg, neue Anfrage wird gemeldet
merk = db.einstellung(ase.GEMELDET)
assert any(k.startswith("neu:") for k in merk) and any(k.startswith("erinnern:") for k in merk), merk
alt = (datetime.date.today() - datetime.timedelta(days=ase.GEMELDET_TAGE + 1)).isoformat()
seite._gemeldet = dict(merk, **{"neu:A-2025-00001": alt})
assert seite._windows_melden(lambda n: f"{n} neue Anfragen", [("neu:A-2026-09999", "Test: neu"),
                                                                  (next(k for k in merk if k.startswith("neu:")), "schon gemeldet")]) \
    == ["Test: neu"]
assert meldungen()[-1] == "1 neue Anfragen" and "neu:A-2025-00001" not in db.einstellung(ase.GEMELDET)
assert seite._windows_melden("x", [("neu:A-2026-09999", "Test: neu")]) == []
ok("Gedächtnis je Arbeitsplatz: nur noch nicht gemeldete Anfragen, Anzahl im Titel passt, alte Schlüssel verfallen")
print("Alle Prüfungen bestanden.")
