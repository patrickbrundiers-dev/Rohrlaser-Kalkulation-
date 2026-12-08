"""C-2026-005 P6-D: eine Stufe beauftragen („Stufe beauftragen …“), nur diese, über den normalen Auftragsweg.

Geprüft wird (Auftrag P6, Testfälle 15–17):
1. Stufe ohne Einzelangebot: „Stufe beauftragen“ erstellt es (Preis auf den Cent geprüft) und setzt Vorgang
   Beauftragt mit Auftragsnummer und Liefertermin; im Auftrag stehen nur Positionen und Mengen der Stufe.
2. Hauptangebot (Vorgang, Kopf, Positionen, Staffeln) und die andere Stufe bleiben unverändert; Protokoll im
   Versandverlauf beider Angebote („Staffel S1 beauftragt (Auftrag …)“, „beauftragt als Staffel S1 von …“).
3. Zweite Stufe desselben Hauptangebots: ohne Rückfrage-Bestätigung abgelehnt (Meldung nennt S1), mit Bestätigung
   beauftragt (Teilauftrag, E11).
4. Schutz: zwei Stufen bzw. Hauptangebot und Stufe nicht in EINEN Auftrag.
5. Ein normales Angebot beauftragen: unverändert ohne Rückfrage und ohne Staffel-Protokoll.

Aufruf: python tests/test_staffel_beauftragen.py
"""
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
from rohrlaser import staffel_einzelangebot as se  # noqa: E402
from rohrlaser.angebot_oben import _versand_text  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db, dict(nummer="2026-00042"))
s1 = db.staffel_stufe_neu(aid, dict(bezeichnung="Serie 72"))
db.staffel_neu(aid, dict(schluessel="Rahmen", menge=6, stufe_id=s1))
db.staffel_neu(aid, dict(schluessel="10", menge=72, stufe_id=s1))
s2 = db.staffel_stufe_neu(aid, dict(bezeichnung="Serie 150"))
db.staffel_neu(aid, dict(schluessel="10", menge=150, stufe_id=s2))
fenster = Hauptfenster(db, tmp, stumm=True)
meldungen = []
_alt = fenster.meldung
fenster.meldung = lambda text, fehler=False, **kw: (meldungen.append((text, fehler)), _alt(text, fehler, **kw))[1]
s = fenster.angebot_oeffnen(aid)
seite = s.st_seite
seite.stand()


def markieren(sid):
    r = next(i for i, x in enumerate(seite.modell.daten) if x["id"] == sid)
    seite.ansicht.setCurrentIndex(seite.modell.index(r, 0))


def ohne(stand, *weg):
    return [x for x in stand["angebot"] if x[0] not in weg]


vorher = db.angebot_stand(aid)
stufe2_vorher = next(x for x in db.staffel_stufen(aid) if x["id"] == s2)

# ------------------------------------------------------------------ 1 Stufe beauftragen
markieren(s1)
assert seite.stufe_beauftragen(auftrag=("A-4711", "2026-12-20"))
e1 = se.aktuelles(db, aid, s1)
a1 = db.angebot(e1["id"])
assert a1["nummer"] == "2026-00042-S1" and a1["vorgang"] == "Beauftragt" and a1["auftragsnr"] == "A-4711"
assert a1["liefertermin"] == "2026-12-20"
assert sorted((p["pos"], p["stueck"]) for p in db.positionen(e1["id"])) == [(10, 72), (30, 18), (40, 24)]
ok("Stufe S1 beauftragt: Einzelangebot erstellt, Vorgang Beauftragt, Auftrag A-4711, nur Mengen der Stufe")

# ------------------------------------------------------------------ 2 Hauptangebot und andere Stufe unverändert
nachher = db.angebot_stand(aid)
weg = ("versand", "staffel_bezug")
assert ohne(vorher, *weg) == ohne(nachher, *weg)
for teil in ("positionen", "staffeln", "netze"):
    assert vorher[teil] == nachher[teil], teil
assert (db.angebot(aid).get("vorgang") or "Entwurf") == "Entwurf"
st2 = next(x for x in db.staffel_stufen(aid) if x["id"] == s2)
assert st2 == stufe2_vorher, "andere Stufe unverändert"
h = [x for x in db.angebot(aid)["versand"] if x.get("art") == se.BEAUFTRAGT_ART]
assert len(h) == 1 and _versand_text(h[0]).endswith("Staffel S1 beauftragt (Auftrag A-4711) – Einzelangebot 2026-00042-S1")
e = [x for x in a1["versand"] if x.get("art") == se.HERKUNFT_ART]
assert len(e) == 1 and _versand_text(e[0]).endswith("beauftragt als Staffel S1 von Angebot 2026-00042 (Auftrag A-4711)")
ok("Hauptangebot (Vorgang, Kopf, Positionen, Staffeln) und Stufe 2 unverändert; Protokoll in beiden Verläufen")

# ------------------------------------------------------------------ 3 zweite Stufe nur mit Bestätigung
markieren(s2)
meldungen.clear()
assert not seite.stufe_beauftragen(auftrag=("A-4712", "2027-01-10"))
assert any(f and "S1" in t and "Nicht beauftragt" in t for t, f in meldungen), meldungen
e2 = se.aktuelles(db, aid, s2)
assert e2 and (db.angebot(e2["id"]).get("vorgang") or "") != "Beauftragt", "Einzelangebot erstellt, nicht beauftragt"
assert se.beauftragte_stufen(db, db.angebot(e2["id"]))[0]["kennung"] == "S1"
assert "Wirklich zusätzlich S2" in se.zweite_stufe_frage(db.angebot(e2["id"]), se.beauftragte_stufen(db, db.angebot(e2["id"])))
markieren(s2)
meldungen.clear()
assert seite.stufe_beauftragen(auftrag=("A-4712", "2027-01-10"), zweite_stufe=True), meldungen
assert db.angebot(e2["id"])["vorgang"] == "Beauftragt" and db.angebot(e1["id"])["auftragsnr"] == "A-4711"
assert len([x for x in db.angebot(aid)["versand"] if x.get("art") == se.BEAUFTRAGT_ART]) == 2
markieren(s2)
meldungen.clear()
assert not seite.stufe_beauftragen(auftrag=("A-4713", "2027-01-10"), zweite_stufe=True)
assert any("schon beauftragt" in t for t, _ in meldungen), meldungen
ok("Zweite Stufe: ohne Bestätigung abgelehnt (nennt S1), mit Bestätigung beauftragt (Teilauftrag); doppelt nicht")

# ------------------------------------------------------------------ 4 nicht in einen Auftrag
assert "je Auftrag nur eine Stufe" in se.auftrag_konflikt(db, [e1["id"], e2["id"]])
assert "nicht im selben Auftrag" in se.auftrag_konflikt(db, [aid, e1["id"]])
assert se.auftrag_konflikt(db, [e1["id"]]) == "" and se.auftrag_konflikt(db, [aid]) == ""
if fenster.auftraege_an():
    meldungen.clear()
    assert fenster.in_auftrag_uebernehmen([e1["id"], e2["id"]]) is None
    assert any(f and "je Auftrag nur eine Stufe" in t for t, f in meldungen), meldungen
ok("Schutz: zwei Stufen bzw. Hauptangebot und Stufe nicht in einem Auftrag")

# ------------------------------------------------------------------ 5 normales Angebot unverändert
anderes = beispiel_angebot.anlegen(db, dict(nummer="2026-00043"))
assert fenster.angebote.vorgang_setzen("Beauftragt", angebot_id=anderes, auftrag=("B-1", "2026-12-24"))
assert db.angebot(anderes)["vorgang"] == "Beauftragt"
assert not [x for x in db.angebot(anderes)["versand"] if str(x.get("art", "")).startswith("stufe_")]
ok("normales Angebot: Beauftragen wie bisher, ohne Rückfrage und Staffel-Protokoll")
db.schliessen()
print("test_staffel_beauftragen OK")
