"""C-2026-008 Paket 5 (C8-08): Fenster der Staffelstufe speichert in EINER Transaktion mit Versionsprüfung.

Vorher schrieb das Fenster jedes Feld einzeln (staffel_stufe_aendern ohne Version): arbeiteten zwei Plätze an derselben
Stufe, konnte ein Mischstand aus beiden entstehen. Geprüft wird:
1. Datenbank.staffel_stufe_speichern schreibt Angebotsdaten (JSON kopf), Einstellungen, Materialpreise, geänderte,
   neue und gelöschte Mengenzeilen auf einmal; Mengenzeilen anderer Stufen bleiben.
2. Zwei Verbindungen: hat Platz 2 die Stufe nach dem Öffnen geändert, AenderungsKonflikt und NICHTS geschrieben
   (weder Einstellungen noch Mengen); gelöschte Stufe ebenso.
3. Unbekanntes Feld: KeyError, nichts geschrieben.
4. Fenster der Stufe: Speichern ohne fremde Änderung schreibt alles; mit fremder Änderung Meldung, nichts gespeichert,
   die Änderung des anderen Platzes bleibt vollständig.

Aufruf: python tests/test_staffel_stufe_sperre.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import beispiel_angebot  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import staffeln  # noqa: E402
from rohrlaser.datenbank import AenderungsKonflikt, Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


def stufe(db, aid, sid):
    return next(x for x in db.staffel_stufen(aid) if x["id"] == sid)


def mengen(db, aid, sid):
    return sorted((staffeln.txt(z["schluessel"]), z["menge"], z.get("bis")) for z in db.staffeln(aid)
                  if z.get("stufe_id") == sid)


# ------------------------------------------------------------------ 1 alles auf einmal
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
s1 = db.staffel_stufe_neu(aid, {"bezeichnung": "S1", "gewinn": 25})
s2 = db.staffel_stufe_neu(aid, {"bezeichnung": "S2", "gewinn": 40})
m10 = db.staffel_neu(aid, dict(schluessel="10", menge=50, stufe_id=s1))
m20 = db.staffel_neu(aid, dict(schluessel="20", menge=50, stufe_id=s1))
db.staffel_neu(aid, dict(schluessel="10", menge=500, stufe_id=s2))
vorher_s2 = (dict(stufe(db, aid, s2)), mengen(db, aid, s2))
ver = db.version("staffel_stufen", s1)
neu_ver, ids = db.staffel_stufe_speichern(
    s1, kopf={"rabatt": 5}, werte={"gewinn": 30, "skonto": 2, "meterpreise": {"RR 40x2": 3.5}},
    mengen=[dict(id=m10, menge=100, bis=199, zukauf_ek=1.25), dict(schluessel="30", menge=100, bis=None)],
    loeschen=[m20], version=ver)
a = stufe(db, aid, s1)
assert a["gewinn"] == 30 and a["skonto"] == 2 and staffeln.kopf_werte(a) == {"rabatt": 5}
assert json.loads(a["meterpreise"]) == {"RR 40x2": 3.5}
assert mengen(db, aid, s1) == [("10", 100, 199), ("30", 100, None)], mengen(db, aid, s1)
assert ids[0] == m10 and len(ids) == 2 and ids[1] not in (m10, m20)
assert next(z for z in db.staffeln(aid) if z["id"] == m10)["zukauf_ek"] == 1.25
assert neu_ver == db.version("staffel_stufen", s1) and neu_ver != ver
assert (dict(stufe(db, aid, s2)), mengen(db, aid, s2)) == vorher_s2
assert len({z["nr"] for z in db.staffeln(aid)}) == len(db.staffeln(aid))       # Nummern eindeutig
ok("Speichern: Angebotsdaten, Einstellungen, Materialpreise, Mengen (ändern/neu/löschen) in einem Schritt; S2 bleibt")

# ------------------------------------------------------------------ 2 zwei Verbindungen
db2 = Datenbank(tmp / "rohrlaser.db")
ver = db.version("staffel_stufen", s1)
db2.staffel_stufe_aendern(s1, "gewinn", 44)          # Platz 2 nach dem Öffnen an Platz 1
stand = (dict(stufe(db, aid, s1)), mengen(db, aid, s1))
try:
    db.staffel_stufe_speichern(s1, kopf={"rabatt": 9}, werte={"gewinn": 31, "skonto": 3},
                               mengen=[dict(id=m10, menge=7, bis=None), dict(schluessel="40", menge=1)],
                               loeschen=[ids[1]], version=ver)
    raise AssertionError("Konflikt nicht erkannt")
except AenderungsKonflikt:
    pass
assert (dict(stufe(db, aid, s1)), mengen(db, aid, s1)) == stand and stand[0]["gewinn"] == 44
ok("Zwei Verbindungen: Änderung an Platz 2 nach dem Öffnen -> Konflikt, nichts geschrieben (auch keine Mengen)")

s3 = db.staffel_stufe_neu(aid, {"bezeichnung": "S3"})
v3 = db.version("staffel_stufen", s3)
db2.staffel_stufen_loeschen([s3])
try:
    db.staffel_stufe_speichern(s3, werte={"gewinn": 1}, mengen=[dict(schluessel="10", menge=1)], version=v3)
    raise AssertionError("gelöschte Stufe angenommen")
except AenderungsKonflikt as e:
    assert e.geloescht
assert not [z for z in db.staffeln(aid) if z.get("stufe_id") == s3]
ok("Gelöschte Stufe: Konflikt, keine verwaisten Mengenzeilen")

for falsch in (dict(werte={"gibtsnicht": 1}), dict(mengen=[dict(schluessel="10", menge=1, gibtsnicht=2)])):
    try:
        db.staffel_stufe_speichern(s1, **falsch)
        raise AssertionError("unbekanntes Feld angenommen")
    except KeyError:
        pass
assert (dict(stufe(db, aid, s1)), mengen(db, aid, s1)) == stand
ok("Unbekanntes Feld: KeyError, nichts geschrieben")

# ------------------------------------------------------------------ 4 Fenster der Stufe
from rohrlaser import staffel_seite  # noqa: E402
from rohrlaser.staffel_seite import StufeDialog  # noqa: E402

meldungen = []
staffel_seite.QMessageBox.warning = lambda *a, **k: meldungen.append(a[2] if len(a) > 2 else "")
app = QApplication.instance() or QApplication([])
fenster = Hauptfenster(db, tmp, stumm=True)
a2 = beispiel_angebot.anlegen(db)
s = fenster.angebot_oeffnen(a2)
assert s.optimieren()
seite = s.st_seite
sid = seite.aus_angebot()
s.neu_laden()
d = StufeDialog(seite, next(x for x in seite.modell.daten if x["id"] == sid))
d.felder["skonto"].setText("2")
assert d.speichern() and not meldungen
assert stufe(db, a2, sid)["skonto"] == 2
ok("Fenster: Speichern ohne fremde Änderung schreibt die Eingaben")

s.neu_laden()
d = StufeDialog(seite, next(x for x in seite.modell.daten if x["id"] == sid))
d.felder["skonto"].setText("3")
d.felder["gewinn"].setText("27")
mengen_vorher = mengen(db, a2, sid)
db2.staffel_stufe_aendern(sid, "gewinn", 41)         # anderer Platz, während das Fenster offen ist
assert not d.speichern() and meldungen and "anderen Platz" in meldungen[-1]
st = stufe(db, a2, sid)
assert st["gewinn"] == 41 and st["skonto"] == 2 and mengen(db, a2, sid) == mengen_vorher
db2.schliessen()
ok("Fenster: Änderung an anderem Platz -> Meldung, nichts gespeichert, fremde Änderung bleibt vollständig")

print("\nAlle Prüfungen bestanden.")
