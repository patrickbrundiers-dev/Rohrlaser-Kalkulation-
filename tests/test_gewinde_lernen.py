"""Gewindeerkennung G5 (Plan „Gewindeerkennung deutlich verbessern“, Patrick 18.12.2026, F3a): Lernen je Kunde.
- Bestätigen/Ablehnen einer Gewindezeile in „Bohrungen prüfen“ wird je Kunde, Ø und Gewinde gemerkt (Tabelle
  gelernt der Lernzentrale, je Angebot einmal), Wiederöffnen ohne Änderung zählt nicht
- beim nächsten Import desselben Kunden: Hinweis an der offenen Zeile („zuletzt abgelehnt“ = gelb, „Alle bestätigen“
  lässt sie aus), zuletzt bestätigtes Gewinde ohne Vorschlag kommt als offene Zeile dazu; nie bestätigt, Preis gleich
- anderer Kunde: nichts; Lernzentrale zeigt den Eintrag als Hinweis; Rückgängig im Automatik-Protokoll

Aufruf: python tests/test_gewinde_lernen.py   (mit Datenbank: werkzeuge/mit_pg.py)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import beispiel_angebot  # noqa: E402
from rohrlaser import angebot_automatik as aa, automatik, bohrbild, gewinde_lernen as gl, lernen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

KERN = list(bohrbild.step_kernloch())


def ok(t):
    print("OK    ", t)


# --- ohne Datenbank: anwenden ---------------------------------------------------------------------------------------
liste = [dict(art="Bohrung", d=6.8, anzahl=4, gewinde="M8", status=bohrbild.OFFEN),
         dict(art="Bohrung", d=12.0, anzahl=2, gewinde="M14", status=bohrbild.OFFEN)]
gelernt = {"12|M14": (lernen.NEIN, 2), "6.6|M8": (lernen.JA, 1), "6.8|M8": (lernen.JA, 1)}
assert gl.anwenden(liste, gelernt, [(6.8, 4), (12.0, 2), (6.6, 6), (9.0, 2)]) == 3
assert liste[1]["gelernt_wert"] == "nein" and "zuletzt abgelehnt (Ø12 nicht als M14, 2×)" in liste[1]["gelernt"]
assert bohrbild.doppelt(liste[1]) and not bohrbild.doppelt(liste[0])
assert liste[0]["gelernt"] == "Bei diesem Kunden zuletzt als M8 bestätigt (Ø6,8)"
neu = liste[2]
assert (neu["d"], neu["anzahl"], neu["gewinde"], neu["status"]) == (6.6, 6, "M8", bohrbild.OFFEN), neu
assert len(liste) == 3                                  # Ø9 ohne Gelerntes: keine Zeile
assert gl.anwenden(liste, gelernt, [(6.6, 6)]) == 0     # zweimal angewendet: nichts doppelt
z = bohrbild.zusatz(liste)
assert z["schneidweg"] == 0 and z["einstiche"] == 0, z   # offene Zeilen ändern den Schneidweg nicht
ok("anwenden: Hinweise an offenen Zeilen, zuletzt bestätigtes M8 auf Ø6,6 als offene Zeile, Schneidweg gleich")

# --- mit Datenbank und Angebotsfenster -------------------------------------------------------------------------------
app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
fenster = Hauptfenster(db, tmp, stumm=True)
K = "K-7001"


def angebot(kunde=K):
    aid = beispiel_angebot.anlegen(db, dict(kundennr=kunde, kunde="Gewinde GmbH"))
    p = next(p for p in db.positionen(aid) if p.get("profil_id"))
    bild = bohrbild.aus_messung(dict(bohrungen="6.8:4|12.0:2"), KERN)
    db.position_aendern(p["id"], "bohrbild", bohrbild.schreiben(bild))
    db.position_aendern(p["id"], "bohrungen", "4xØ6,8; 2xØ12; 6xØ6,6")
    s = fenster.angebot_oeffnen(aid)
    r = next(i for i, x in enumerate(s.positionen) if x["id"] == p["id"])
    return aid, s, r


aid, s, r = angebot()
liste = bohrbild.lesen(s.positionen[r]["bohrbild"])
entschieden = [dict(z, status=bohrbild.ABGELEHNT if z.get("d") == 12.0 else bohrbild.BESTAETIGT)
               if z.get("gewinde") else z for z in liste]
assert s.bohrungen_pruefen([r], (entschieden, ""))
st = gl.stand(db, K)
assert st == {"12|M14": (lernen.NEIN, 1), "6.8|M8": (lernen.JA, 1)}, st
assert s.bohrungen_pruefen([r], (entschieden, ""))          # wieder gespeichert, nichts geändert: zählt nicht
assert gl.stand(db, K) == st
assert lernen.wirksam(db, lernen.ZUSATZ, K) == {}           # Zusatzarbeit-Lernen unberührt
ok("Bestätigen/Ablehnen in „Bohrungen prüfen“ je Kunde gemerkt, Wiederöffnen zählt nicht")

ein = next(e for e in lernen.uebersicht(db, mit_kennwerten=False) if e.get("bereich") == gl.TITEL)
assert ein["stand"] == "Hinweis beim nächsten Import" and not ein["gelernt"], ein
ok("Lernzentrale: Eintrag als Hinweis, einzeln vergessbar")

# nächstes Angebot desselben Kunden: Hinweise, nichts bestätigt, Preis gleich
aid2, s2, r2 = angebot()
vorher = s2._rechnung()[1]
out = dict(texte=[], aktion=None, bericht=[])
aa.gelernte_gewinde(s2, out)
assert out["texte"] and "nicht bestätigt" in out["texte"][0], out
bild = bohrbild.lesen(next(p for p in db.positionen(aid2) if p["id"] == s2.positionen[r2]["id"])["bohrbild"])
m14 = next(z for z in bild if z.get("gewinde") == "M14")
assert m14["gelernt_wert"] == "nein" and m14["status"] == bohrbild.OFFEN
assert all(z["status"] == bohrbild.OFFEN for z in bild if z.get("gewinde"))
s2.neu_laden()
assert s2._rechnung()[1] == vorher
from rohrlaser.bohrbild_dialog import BohrbildDialog  # noqa: E402
d = BohrbildDialog(None, s2.positionen[r2], KERN, 3.0)
texte = [d.tabelle.item(i, 0).text() for i in range(d.tabelle.rowCount())]
assert any("Kunde: abgelehnt" in t for t in texte) and any("Kunde: bestätigt" in t for t in texte), texte
d.alle_bestaetigen()
w = d.werte()
assert not any(z.get("gewinde") == "M14" and z["status"] == bohrbild.BESTAETIGT for z in w), w
d.deleteLater()
ok("nächstes Angebot: Hinweise im Fenster, zuletzt abgelehntes M14 bleibt bei „Alle bestätigen“ offen, Preis gleich")

e = next(x for x in automatik.liste(db) if x["art"] == "gelernt" and x.get("angebot_id") in (aid2, None))
automatik.rueckgaengig(db, e["id"])
bild = bohrbild.lesen(next(p for p in db.positionen(aid2) if p["id"] == s2.positionen[r2]["id"])["bohrbild"])
assert not any(z.get("gelernt") for z in bild), bild
ok("Rückgängig im Automatik-Protokoll")

# anderer Kunde: nichts
aid3, s3, r3 = angebot("K-9999")
out = dict(texte=[], aktion=None, bericht=[])
aa.gelernte_gewinde(s3, out)
assert out["texte"] == []
ok("anderer Kunde: keine Hinweise (F3a)")
print("Alle Tests bestanden.")
