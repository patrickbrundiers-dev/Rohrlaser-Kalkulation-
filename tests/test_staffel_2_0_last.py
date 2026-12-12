"""C-2026-010 Paket F: Staffeln unter Last – Dauerlauf, Hintergrund parallel zum PDF, Abbruch.

1. Vor dem PDF (aktuell) läuft der Hintergrund gerade: der Vordergrund wartet auf ihn und rechnet nicht dieselben
   Stufen ein zweites Mal (vorher: kalkulation/optimieren doppelt, Berechnungslandkarte 11.12.2026).
2. Abbruch: Zustand „abgebrochen“, danach rechnet der nächste Lauf normal; nichts Halbes gespeichert.
3. Dauerlauf: viele zufällige Änderungen (Mengen, Gewinn der Stufe, Stückzahl im Angebot, Rabatt) mit
   Hintergrundlauf bzw. aktuell; nach jedem Schritt ist nichts veraltet und die angezeigten Preise sind bitgleich mit
   einer frischen Rechnung ohne Zwischenspeicher (stichprobenweise).

Aufruf: python tests/test_staffel_2_0_last.py [Schritte]   (Vorgabe 20 für die Testreihe; Abnahme C-2026-010 mit 500)
"""
import os
import random
import sys
import tempfile
import threading
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import beispiel_angebot  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import staffeln  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

SCHRITTE = int(sys.argv[1]) if len(sys.argv) > 1 else 20


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(aid)
assert s.optimieren()
s.neu_laden()
s.staffelpreise_rechnen()
seite = s.st_seite
seite.im_stummen = True
seite.PAUSE_MS = 10
assert seite.modell.daten and not seite.anzahl_veraltet()

laeufe = []
_lauf = staffeln.stufe_lauf


def zaehlen(*a, **k):
    laeufe.append(threading.current_thread().name)
    return _lauf(*a, **k)


staffeln.stufe_lauf = zaehlen


def frisch():
    """Preise einer frischen Rechnung ohne Zwischenspeicher (Referenz)."""
    z = staffeln.rechnen_alle(*seite._args(), stufen_daten=seite._daten())
    return [(x["stufe"], x["schluessel"], x["menge"], x.get("preis_einheit"), x.get("preis_gesamt")) for x in z]


def angezeigt():
    return [(x["stufe"], x["schluessel"], x["menge"], x.get("preis_einheit"), x.get("preis_gesamt"))
            for x in seite.zeilen]


pos10 = next(p for p in s.positionen if str(p["pos"]) == "10")

# ------------------------------------------------------------------ 1 PDF wartet auf den Hintergrund
db.position_aendern(pos10["id"], "stueck", int(pos10["stueck"]) + 1)
s.neu_laden()
assert seite.anzahl_veraltet()
seite._timer.stop()
laeufe.clear()
seite._hintergrund_starten()
assert seite._laeuft
sp = s.staffelpreise_aktuell()
assert sp and not seite.anzahl_veraltet() and not seite.laeuft()
assert laeufe and all(n == "Staffelpreise" for n in laeufe), laeufe     # kein Lauf im Vordergrund
n_hinten = len(laeufe)
assert angezeigt() == frisch()
ok(f"PDF wartet auf den laufenden Hintergrund: {n_hinten} Mengenläufe nur im Hintergrund, Preise = frisch")

# ------------------------------------------------------------------ 2 Abbruch
db.position_aendern(pos10["id"], "stueck", int(pos10["stueck"]) + 2)
s.neu_laden()
seite._timer.stop()
gespeichert = s.kopf.get("staffelpreise")
_ra = staffeln.rechnen_alle
staffeln.rechnen_alle = lambda *a, **k: None if k.get("fortschritt") else _ra(*a, **k)
assert seite.rechnen(alle=False) is None and seite.abgebrochen
assert s.kopf.get("staffelpreise") is gespeichert, "abgebrochen: nichts Halbes gespeichert"
seite.stand()
r = next(i for i in range(seite.modell.rowCount()) if seite.modell.text(i, 9).startswith("VERALTET"))
assert seite.modell.text(r, 9) == "VERALTET – Berechnung abgebrochen"
staffeln.rechnen_alle = _ra
assert seite.rechnen(alle=False) and not seite.abgebrochen and not seite.anzahl_veraltet()
assert angezeigt() == frisch()
ok("Abbruch: Zustand je Stufe, nichts gespeichert; der nächste Lauf rechnet normal")

# ------------------------------------------------------------------ 3 Dauerlauf
rnd = random.Random(20261211)
stufen = [st["id"] for st in seite.modell.daten]
geprueft = 0
for i in range(SCHRITTE):
    art = rnd.choice(("menge", "gewinn", "stueck", "rabatt"))
    sid = rnd.choice(stufen)
    if art == "menge":
        z = next(z for z in s.stufen if z.get("stufe_id") == sid)
        db.staffel_aendern(z["id"], "menge", rnd.randint(1, 400))
    elif art == "gewinn":
        db.staffel_stufe_aendern(sid, "gewinn", rnd.choice((None, 0.05, 0.1, 0.2, 0.35)))
    elif art == "stueck":
        db.position_aendern(pos10["id"], "stueck", rnd.randint(1, 60))
    else:
        db.staffel_stufe_kopf_setzen(sid, dict(rabatt=rnd.choice((None, 2, 5))))
    s.neu_laden()
    if rnd.random() < 0.5:                       # Hintergrund rechnet …
        seite.warten(120)
    else:                                        # … oder das PDF fragt sofort
        assert s.staffelpreise_aktuell() is not None
    assert not seite.anzahl_veraltet(), (i, art)
    if i % 5 == 0 or i == SCHRITTE - 1:
        seite.stand()
        assert angezeigt() == frisch(), (i, art)
        geprueft += 1
ok(f"Dauerlauf {SCHRITTE} Änderungen: nie veraltet, {geprueft} Stichproben bitgleich mit frischer Rechnung")

staffeln.stufe_lauf = _lauf
fenster.close()
print("OK: Staffeln unter Last (C-2026-010 Paket F)")
