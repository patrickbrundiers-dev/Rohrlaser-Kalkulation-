"""C-2026-005 P2: Herkunft der Werte einer Stufe, „Werte aus Hauptangebot übernehmen“ mit Vorschau, Zurücksetzen.

Geprüft wird (Auftrag Kap. 8 B „Unabhängigkeit“):
1. Herkunft je Feld: individuell (eigener Wert), wie Hauptangebot (gekoppelt), berechnet (Fracht berechnet).
2. Hauptangebot ändert ein gekoppeltes Feld: Hinweis „geändert“ (die Stufe rechnet schon damit); ein individueller
   Wert bleibt und erscheint nicht als geändert.
3. Vorschau: individuelle Werte nie vorgehakt, geänderte gekoppelte vorgehakt.
4. Übernehmen gewählter Felder koppelt nur diese (Spalte und JSON), bestätigt den Stand; Stufe 2 bleibt unverändert.
5. Zurücksetzen koppelt alle Felder; Mengen bleiben. Sperre: veraltete Version wird abgelehnt.
6. Fenster der Stufe: eigene Werte fett, Hinweistext, Übernehmen ohne Abweichung bestätigt nur.

Aufruf: python tests/test_staffel_herkunft.py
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
from rohrlaser import fracht_angebot, staffeln  # noqa: E402
from rohrlaser.datenbank import AenderungsKonflikt, Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ 1-3 reine Logik
kopf = dict(gewinn=20, englisch=None, stange=6000, rabatt=None, kunde="Beispiel", fracht_modus=None)
st = dict(id=1, gewinn=25, kopf=json.dumps({"englisch": "ja"}), kopf_vorlage=staffeln.vorlage_text(kopf))
h = staffeln.herkunft(kopf, st)
assert h["gewinn"] == (staffeln.INDIVIDUELL, 25, 20) and h["englisch"][0] == staffeln.INDIVIDUELL
assert h["stange"] == (staffeln.WIE_HAUPT, None, 6000) and "kunde" not in h
h2 = staffeln.herkunft(dict(kopf, fracht_modus=fracht_angebot.BERECHNET), st)
assert h2["fracht"][0] == staffeln.BERECHNET
ok("Herkunft: individuell, wie Hauptangebot, berechnet (Fracht); Kunde nicht je Stufe")

assert staffeln.hauptangebot_geaendert(kopf, st) == []
neu_kopf = dict(kopf, stange=12000, gewinn=30)
geaendert = staffeln.hauptangebot_geaendert(neu_kopf, st)
assert geaendert == [("stange", 6000, 12000)], geaendert      # Gewinn ist individuell: kein Hinweis
assert staffeln.stufe_kontext(neu_kopf, st)["stange"] == 12000 and staffeln.stufe_kontext(neu_kopf, st)["gewinn"] == 25
assert staffeln.hauptangebot_geaendert(neu_kopf, dict(st, kopf_vorlage=None)) == []     # ältere Stufe ohne Vorlage
ok("Hauptangebot geändert: gekoppelt folgt sofort (mit Hinweis), individueller Wert bleibt")

v = {z["feld"]: z for z in staffeln.uebernahme_vorschau(neu_kopf, st)}
assert set(v) == {"gewinn", "englisch", "stange"}
assert not v["gewinn"]["haken"] and not v["englisch"]["haken"] and v["stange"]["haken"]
assert v["gewinn"]["stufe"] == 25 and v["gewinn"]["haupt"] == 30
ok("Vorschau: eigene Werte nicht vorgehakt, geänderte gekoppelte vorgehakt")

assert staffeln.zuruecksetzen_werte(st, ["gewinn"]) == ({"gewinn": None}, {})
assert staffeln.zuruecksetzen_werte(st, ["englisch", "stange"]) == ({}, {"englisch": None})
assert staffeln.zuruecksetzen_werte(st) == ({"gewinn": None}, {"englisch": None})

# ------------------------------------------------------------------ 4-5 Datenbank
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
k = db.angebot(aid)
s1 = db.staffel_stufe_neu(aid, {"bezeichnung": "S1", "gewinn": 25, "skonto": 2})
s2 = db.staffel_stufe_neu(aid, {"bezeichnung": "S2", "gewinn": 40})
db.staffel_stufe_kopf_setzen(s1, {"englisch": "ja", "rabatt": 5})
db.staffel_neu(aid, dict(schluessel="10", menge=50, stufe_id=s1))
vorher_s2 = dict(db.staffel_stufen(aid)[-1])
ver = db.version("staffel_stufen", s1)
db.staffel_stufe_zuruecksetzen(s1, ["gewinn", "englisch"], staffeln.vorlage_text(k), version=ver)
a = next(x for x in db.staffel_stufen(aid) if x["id"] == s1)
assert a["gewinn"] is None and a["skonto"] == 2 and staffeln.kopf_werte(a) == {"rabatt": 5}
assert json.loads(a["kopf_vorlage"]) == staffeln.vorlage(k)
b = next(x for x in db.staffel_stufen(aid) if x["id"] == s2)
assert {n: b[n] for n in ("gewinn", "kopf", "kopf_vorlage")} == {n: vorher_s2[n] for n in ("gewinn", "kopf", "kopf_vorlage")}
ok("Übernehmen gewählter Felder: nur diese gekoppelt (Spalte und JSON), Stand bestätigt, Stufe 2 unverändert")

try:
    db.staffel_stufe_zuruecksetzen(s1, None, "{}", version=ver)
    raise AssertionError("veraltete Version angenommen")
except AenderungsKonflikt:
    pass
db.staffel_stufe_zuruecksetzen(s1, None, staffeln.vorlage_text(k))
a = next(x for x in db.staffel_stufen(aid) if x["id"] == s1)
assert staffeln.stufe_werte(a) == {} and a["bezeichnung"] == "S1"
assert [z["menge"] for z in db.staffeln(aid) if z.get("stufe_id") == s1] == [50]
ok("Zurücksetzen: alle Felder gekoppelt, Bezeichnung und Mengen bleiben; Sperre lehnt veraltete Version ab")

# ------------------------------------------------------------------ 6 Fenster der Stufe
from rohrlaser.staffel_seite import StufeDialog, UebernahmeDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
fenster = Hauptfenster(db, tmp, stumm=True)
a2 = beispiel_angebot.anlegen(db)
s = fenster.angebot_oeffnen(a2)
assert s.optimieren()
seite = s.st_seite
sid = seite.aus_angebot()
stufe = next(x for x in db.staffel_stufen(a2) if x["id"] == sid)
assert json.loads(stufe["kopf_vorlage"]) == staffeln.vorlage(s.kopf)        # neue Stufe merkt den Stand
db.staffel_stufe_aendern(sid, "gewinn", 33)
s.neu_laden()
d = StufeDialog(seite, next(x for x in seite.modell.daten if x["id"] == sid))
assert d.felder["gewinn"]._beschriftung.font().bold() and not d.felder["skonto"]._beschriftung.font().bold()
assert "1 eigene Werte" in d.herkunft_text.text() and d.zurueck_knopf.isEnabled()
zeilen = staffeln.uebernahme_vorschau(s.kopf, d.stufe)
u = UebernahmeDialog(d, zeilen)
assert [z["feld"] for z in zeilen] == ["gewinn"] and u.gewaehlt() == []
u.alle(True)
assert u.gewaehlt() == ["gewinn"]
assert d._koppeln(u.gewaehlt())
assert d.felder["gewinn"].text() == "" and not d.felder["gewinn"]._beschriftung.font().bold()
assert "Alle Werte wie Hauptangebot" in d.herkunft_text.text() and not d.zurueck_knopf.isEnabled()
ok("Fenster der Stufe: eigene Werte fett, Vorschau, Übernehmen leert das Feld und koppelt es")

# Codex-Befunde #827: nicht gespeicherte Eingaben anderer Felder bleiben; Sperre mit der Version beim Öffnen
from rohrlaser import staffel_seite  # noqa: E402
meldungen = []
staffel_seite.QMessageBox.warning = lambda *a, **k: meldungen.append(a[2] if len(a) > 2 else "")
db.staffel_stufe_aendern(sid, "gewinn", 31)
s.neu_laden()
d = StufeDialog(seite, next(x for x in seite.modell.daten if x["id"] == sid))
d.felder["skonto"].setText("3")                     # noch nicht gespeichert
assert d._koppeln(["gewinn"])
assert d.felder["skonto"].text() == "3" and d.felder["gewinn"].text() == ""
assert next(x for x in db.staffel_stufen(a2) if x["id"] == sid).get("skonto") is None     # nichts heimlich gespeichert
db.staffel_stufe_aendern(sid, "gewinn", 32)
s.neu_laden()
d = StufeDialog(seite, next(x for x in seite.modell.daten if x["id"] == sid))
db2 = Datenbank(tmp / "rohrlaser.db")
db2.staffel_stufe_aendern(sid, "gewinn", 40)        # anderer Platz, nachdem das Fenster offen ist
assert not d._koppeln(["gewinn"]) and meldungen
assert next(x for x in db.staffel_stufen(a2) if x["id"] == sid)["gewinn"] == 40
db2.schliessen()
ok("Übernehmen: ungespeicherte Eingaben anderer Felder bleiben; Änderung an anderem Platz wird gemeldet, nichts geändert")

print("\nAlle Prüfungen bestanden.")
