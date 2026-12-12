"""C-2026-005 P6-F: Oberfläche und Auswertungen der Einzelangebote (Auftrag P6 Teil 11/12, Testfälle 19–21).

Geprüft wird:
1. Tabelle der Stufen: Spalten Einzelangebot und Status (Farbe wie die Angebotsübersicht); ohne Kennung keine
   Abfrage nach Einzelangeboten.
2. Knopfleiste: „PDF der Stufe“ schreibt das PDF des Einzelangebots (Vorgang Verschickt), das Hauptangebot bleibt.
3. Angebotsübersicht: Einzelangebote eingerückt direkt unter ihrem Hauptangebot, Filter „Ohne
   Staffel-Einzelangebote“.
4. Auswertungen: Hauptangebot und Einzelangebote = ein Vorgang (Pipeline, Monatsbericht, Kundenwert).

Aufruf: python tests/test_staffel_oberflaeche.py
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
import beispiel_angebot  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import cockpit, kundenwert, monatsbericht  # noqa: E402
from rohrlaser import staffel_einzelangebot as se  # noqa: E402
from rohrlaser.angebot_fenster import VORGANG_FILTER, unter_hauptangebot  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.staffel_seite import EINZEL, STATUS  # noqa: E402


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
heute = datetime.date.today().isoformat()
aid = beispiel_angebot.anlegen(db, dict(nummer="2026-00042", datum=heute))
for st in db.staffel_stufen(aid):
    db.staffel_stufen_loeschen([st["id"]])
s1 = db.staffel_stufe_neu(aid, dict(bezeichnung="Serie 72"))
db.staffel_neu(aid, dict(schluessel="10", menge=72, stufe_id=s1))
s2 = db.staffel_stufe_neu(aid, dict(bezeichnung="Serie 150"))
db.staffel_neu(aid, dict(schluessel="10", menge=150, stufe_id=s2))
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(aid)
seite = s.st_seite
aufrufe = []
_ea = db.staffel_einzelangebote
db.staffel_einzelangebote = lambda i: (aufrufe.append(i), _ea(i))[1]


def zeile(sid):
    return next(i for i, x in enumerate(seite.modell.daten) if x["id"] == sid)


def markieren(sid):
    seite.ansicht.setCurrentIndex(seite.modell.index(zeile(sid), 0))


# ------------------------------------------------------------------ 1 Spalten Einzelangebot und Status
seite.stand()
assert not aufrufe, "ohne Kennung keine Abfrage"
assert seite.modell.headerData(EINZEL, Qt.Horizontal) == "Einzelangebot"
assert seite.modell.headerData(STATUS, Qt.Horizontal) == "Status"
assert seite.modell.text(zeile(s1), EINZEL) == "" and seite.modell.text(zeile(s1), STATUS) == ""
markieren(s1)
e1 = seite.einzelangebot_erstellen(oeffnen=False)
assert e1
assert seite.modell.text(zeile(s1), EINZEL) == "2026-00042-S1" and seite.modell.text(zeile(s1), STATUS) == "Entwurf"
assert seite.modell.text(zeile(s2), EINZEL) == ""
aufrufe.clear()
seite.stand()
assert len(aufrufe) == 1, aufrufe
markieren(s2)
assert seite.stufe_beauftragen(auftrag=("A-1", "2026-12-24"))
e2 = se.aktuelles(db, aid, s2)["id"]
assert seite.modell.text(zeile(s2), STATUS) == "Beauftragt"
farbe = seite.modell.data(seite.modell.index(zeile(s2), STATUS), Qt.ItemDataRole.BackgroundRole)
assert farbe is not None and farbe.color().name().lower() == "#e3f4e8", farbe
ok("Tabelle der Stufen: Spalten Einzelangebot und Status mit Farbe; ohne Kennung keine Abfrage")

# ------------------------------------------------------------------ 2 Knopfleiste: PDF der Stufe
for t in ("PDF der Stufe", "E-Mail der Stufe …", "Stufe beauftragen …", "Als Einzelangebot erstellen"):
    assert t in seite.knoepfe, t
vorher = db.angebot_stand(aid)["positionen"]
markieren(s1)
pfad = seite.einzelangebot_pdf()
assert pfad and Path(pfad).exists() and "2026-00042-S1" in Path(pfad).name, pfad
assert not db.angebot(e1).get("vorgang"), "PDF und Versand getrennt (11.12.2026): das PDF allein verschickt nichts"
assert not (db.angebot(aid).get("vorgang") or "") and db.angebot_stand(aid)["positionen"] == vorher
ok("„PDF der Stufe“: PDF des Einzelangebots, Vorgang bleibt Entwurf; Hauptangebot unverändert")

# ------------------------------------------------------------------ 3 Angebotsübersicht
anderes = beispiel_angebot.anlegen(db, dict(nummer="2026-00050", datum=heute))
liste = fenster.angebote
liste.vorgang_filter.setCurrentText("Alle Angebote")
liste.neu_laden()
nummern = [z["nummer"] for z in liste.modell.zeilen]
i = nummern.index("2026-00042")
assert nummern[i + 1:i + 3] == ["2026-00042-S1", "2026-00042-S2"], nummern
r = i + 1
assert liste.modell.data(liste.modell.index(r, 0)) == "  ↳ 2026-00042-S1"
assert "Staffel S1 zu Angebot 2026-00042" in liste.modell.data(liste.modell.index(r, 0), Qt.ItemDataRole.ToolTipRole)
assert liste.modell.data(liste.modell.index(i, 0)) == "2026-00042"
assert unter_hauptangebot([dict(nummer="X")]) == [dict(nummer="X")]
lose = [dict(nummer="2026-00099-S1", staffel=dict(haupt_nummer="2026-00099", kennung="S1")), dict(nummer="Y")]
assert unter_hauptangebot(lose) == lose, "Hauptangebot nicht in der Liste: Einzelangebot bleibt an seinem Platz"
liste.vorgang_filter.setCurrentText("Ohne Staffel-Einzelangebote")
liste.neu_laden()
assert [z["nummer"] for z in liste.modell.zeilen if z["nummer"].startswith("2026-00042")] == ["2026-00042"]
assert "Ohne Staffel-Einzelangebote" in VORGANG_FILTER
liste.vorgang_filter.setCurrentText("Alle Angebote")
ok("Angebotsübersicht: Einzelangebote eingerückt unter dem Hauptangebot, Filter zum Ausblenden")

# ------------------------------------------------------------------ 4 Auswertungen: ein Vorgang
db.vorgang_setzen(aid, "Verschickt")
alle = db.angebote()
vg = se.ein_vorgang(alle)
haupt = [z for z in vg if str(z.get("nummer")).startswith("2026-00042")]
assert len(haupt) == 1 and haupt[0]["vorgang"] == "Beauftragt", haupt
vk2 = db.angebot(e2)["vk_netto"]
assert isinstance(vk2, (int, float)) and abs(haupt[0]["vk_netto"] - vk2) < 1e-9, (haupt[0]["vk_netto"], vk2)
assert se.ein_vorgang([z for z in alle if not z.get("staffel")]) == [z for z in alle if not z.get("staffel")]
p = dict((v, n) for v, n, _ in cockpit.pipeline(vg))
assert p["Beauftragt"] == 1 and p.get("Verschickt", 0) == 0, p
jetzt = datetime.date.today()
b = monatsbericht.bericht(db, jetzt.year, jetzt.month)
assert b["angebote"] == 2 and b["beauftragt"] == 1, (b["angebote"], b["beauftragt"])
kw = [z for z in kundenwert.zeilen(db) if z["jahr"] == str(jetzt.year)]
assert sum(z["angebote"] for z in kw) == 2 and sum(z["auftraege"] for z in kw) == 1
assert abs(sum(z["umsatz"] for z in kw) - vk2) < 1e-6
ok("Auswertungen: Hauptangebot und Stufen = ein Vorgang (Pipeline, Monatsbericht, Kundenwert), Umsatz der Stufe")
db.schliessen()
print("test_staffel_oberflaeche OK")
