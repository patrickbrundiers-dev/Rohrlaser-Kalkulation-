"""Rechte Maustaste auf ein Angebot (Patrick 30.11.2026): ERP-Nummer eingeben (Spalte ERP-Nr. in der
Angebotsübersicht, Suche), Angebot in Auftrag umwandeln, Absage mit Grund – im Experten- und im einfachen Modus.

- K1 PPEASE-Nummer speichern, ändern, entfernen; ungültige Nummer wird nicht gespeichert; Spalte und Suche
- K2 Suche nach der PPEASE-Nummer trifft nur die Nummer, nicht den übrigen Inhalt der Zusatzdaten
- K3 Rechtsklick (Experte): Einträge je Vorgang, Absage und In Auftrag umwandeln setzen den Vorgang
- K4 Angebot eines Kollegen / Nur-Lesen: Einträge gesperrt
- K5 einfacher Modus: Spalte ERP-Nr. und dasselbe Menü in „Zuletzt bearbeitet“
- K6 eigener Name des ERP-Systems (Einstellung erp_name, z. B. PPEASE) in Spalte, Menü und Meldungen

Aufruf: python tests/test_ppease_kontext.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import absage, bedienmodus as bm, einfach_seite, ppease_ablage as pa  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK:", t)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
f = Hauptfenster(db, stumm=True)
db.einstellung_setzen("auftrag_nach_beauftragt", "nein")      # keine Übernahme-Fenster im Test
s = f.angebote


def angebot(kunde):
    a = db.angebot_neu(dict(kunde=kunde, skonto=0, stange=6000))
    db.position_neu(a, dict(pos=10, artikel="T", profil_id="RR 42,4x2,0", werkstoff_id="S235", laenge=1000, stueck=5))
    return a


def zeile(i):
    s.neu_laden()
    return next(z for z in s.modell.zeilen if z["id"] == i)


def spalte(titel):
    return next(c for c, sp in enumerate(s.SPALTEN) if sp[0] == titel)


def texte(menue):
    return [a.text() for a in menue.actions() if not a.isSeparator()]


def aktion(menue, anfang):
    return next(a for a in menue.actions() if a.text().startswith(anfang))


def waehlen(i):
    s.zeitraum_filter.setCurrentText(next(iter(s.zeitraum_filter.itemText(k) for k in range(s.zeitraum_filter.count())
                                               if "alle" in s.zeitraum_filter.itemText(k).lower()), ""))
    s.neu_laden()
    r = next(r for r, z in enumerate(s.modell.zeilen) if z["id"] == i)
    idx = s.filter.mapFromSource(s.modell.index(r, 0))
    s.ansicht.selectionModel().clearSelection()
    s.ansicht.setCurrentIndex(idx)
    s.ansicht.selectRow(idx.row())


# K1 speichern, ändern, entfernen
a1, a2, a3 = angebot("Muster GmbH"), angebot("Beispiel AG"), angebot("Dritte KG")
assert s.ppease_nummer(a1, "2026-44327") == "2026-44327"
assert pa.gemerkt(db, a1)["nummer"] == "2026-44327" and pa.gemerkt(db, a1)["kunde"] == "Muster GmbH"
assert zeile(a1)["ppease"] == "2026-44327" and zeile(a2)["ppease"] == ""
c = spalte("ERP-Nr.")
assert c == spalte("Anfrage-Nr.") + 1, "Spalte PPEASE-Nr. direkt neben der Anfrage-Nr."
r = next(r for r, z in enumerate(s.modell.zeilen) if z["id"] == a1)
assert s.modell.data(s.modell.index(r, c)) == "2026-44327"
assert "rechte Maustaste" in s.modell.data(s.modell.index(r, c), 3)           # ToolTipRole
assert s.ppease_nummer(a2, "a/b") is None and not pa.gemerkt(db, a2), "ungültige Nummer wird nicht gespeichert"
# Ordner gehört zur Nummer: bei gleicher Nummer bleibt er, bei anderer wird er gelöst
pa.merken(db, a1, "2026-44327", "Muster GmbH", "Gestell", str(tmp / "2026-44327"))
assert s.ppease_nummer(a1, "2026-44327") == "2026-44327" and pa.gemerkt(db, a1)["ordner"]
assert s.ppease_nummer(a1, "2026-44328") == "2026-44328"
g = pa.gemerkt(db, a1)
assert g["nummer"] == "2026-44328" and g["ordner"] == "" and g["bezeichnung"] == "Gestell"
assert s.ppease_nummer(a3, "2026-500") == "2026-500"
assert s.ppease_nummer(a3, "") == "" and not pa.gemerkt(db, a3) and zeile(a3)["ppease"] == ""
ok("K1 PPEASE-Nummer speichern/ändern/entfernen, ungültige abgelehnt, Spalte neben Anfrage-Nr. mit Tooltip")

# K2 Suche: nur die PPEASE-Nummer, nicht andere Zusatzdaten
db.zusatz_setzen(a2, "rueckfragen", [{"text": "Bezug 44328 alt"}])
ids = {z["id"] for z in db.angebote("44328")}
assert a1 in ids and a2 not in ids, ids
assert a1 in {z["id"] for z in db.angebote("2026-443")}
assert not db._ppease_treffer("") and db._ppease_treffer("44328") == [a1]
assert json.loads(db.con.execute("SELECT zusatz FROM angebote WHERE id=?", (a2,)).fetchone()[0])["rueckfragen"]
ok("K2 Suche findet die PPEASE-Nummer, nicht den übrigen Inhalt der Zusatzdaten")

# K3 Rechtsklick im Expertenmodus
waehlen(a2)
m = s.kontextmenue(zeigen=False)
t = texte(m)
for erwartet in ("ERP-Nummer eingeben …", "In Auftrag umwandeln (beauftragt) …", "Absage mit Grund …"):
    assert erwartet in t, t
waehlen(a1)
assert "ERP-Nummer ändern (2026-44328) …" in texte(s.kontextmenue(zeigen=False))
waehlen(a2)
aktion(s.kontextmenue(zeigen=False), "Absage mit Grund").trigger()       # stumm: ohne Fenster
assert db.vorgang(a2) == "Abgelehnt"
assert s.vorgang_setzen("Abgelehnt", angebot_id=a2, absage=("Preis zu hoch", "", None))
waehlen(a2)
t = texte(s.kontextmenue(zeigen=False))
assert "Abgesagt: Preis zu hoch" in t and "Absage mit Grund …" not in t, t
assert absage.letzte(db.angebot(a2))["grund"] == "Preis zu hoch"
waehlen(a1)
aktion(s.kontextmenue(zeigen=False), "In Auftrag umwandeln").trigger()
assert db.vorgang(a1) == "Beauftragt"
waehlen(a1)
m = s.kontextmenue(zeigen=False)
t = texte(m)
assert "In Auftrag übernehmen …" in t and "In Auftrag umwandeln (beauftragt) …" not in t, t
db.einstellung_setzen("auftraege_aktiv", "nein")
t = texte(s.kontextmenue(zeigen=False))
assert any(x.startswith("Beauftragt") for x in t) and "In Auftrag übernehmen …" not in t, t
db.einstellung_setzen("auftraege_aktiv", "ja")
ok("K3 Rechtsklick: PPEASE-Nummer, In Auftrag umwandeln, Absage mit Grund; danach Stand statt Aktion")

# K4 Angebot eines Kollegen: gesperrt
with db.con:
    db.con.execute("UPDATE angebote SET fremd='KO' WHERE id=?", (a3,))
waehlen(a3)
m = s.kontextmenue(zeigen=False)
for anfang in ("ERP-Nummer", "In Auftrag umwandeln", "Absage mit Grund"):
    assert not aktion(m, anfang).isEnabled(), anfang
assert s.ppease_nummer(a3, "2026-1234") is None and not pa.gemerkt(db, a3)
with db.con:
    db.con.execute("UPDATE angebote SET fremd=NULL WHERE id=?", (a3,))
ok("K4 Angebot eines Kollegen: PPEASE-Nummer, Auftrag und Absage gesperrt")

# K5 einfacher Modus
einfach_seite.umschalten(f, bm.EINFACH)
e = f.einfach
e._liste_fuellen()
kopf = [e.liste.horizontalHeaderItem(c).text() for c in range(e.liste.columnCount())]
assert kopf[3] == "ERP-Nr." and kopf[4] == "Stand", kopf
r = next(r for r in range(e.liste.rowCount()) if e.liste.item(r, 0).data(0x0100) == a1)
assert e.liste.item(r, 3).text() == "2026-44328" and e.liste.item(r, 4).text() == "Beauftragt"
r3 = next(r for r in range(e.liste.rowCount()) if e.liste.item(r, 0).data(0x0100) == a3)
e.liste.selectRow(r3)
m = e.liste_kontextmenue(zeigen=False)
t = texte(m)
assert t[0] == "Öffnen" and "ERP-Nummer eingeben …" in t and "Absage mit Grund …" in t, t
aktion(m, "In Auftrag umwandeln").trigger()
m.triggered.emit(aktion(m, "In Auftrag umwandeln"))
assert db.vorgang(a3) == "Beauftragt"
r3 = next(r for r in range(e.liste.rowCount()) if e.liste.item(r, 0).data(0x0100) == a3)
assert e.liste.item(r3, 4).text() == "Beauftragt", "Liste nach der Aktion neu gefüllt"
einfach_seite.umschalten(f, bm.EXPERTE)
ok("K5 einfacher Modus: Spalte ERP-Nr. und dasselbe Rechtsklick-Menü")

# K6 eigener Name des ERP-Systems
from rohrlaser import erp  # noqa: E402
assert erp.name(db) == "ERP" and erp.t("PPEASE-Nr.", db) == "ERP-Nr."
db.einstellung_setzen("erp_name", "PPEASE")
assert erp.name() == "PPEASE", "Hauptfenster setzt die Datenbank für Anzeigetexte"
assert s.modell.headerData(c, Qt.Horizontal) == "PPEASE-Nr."
waehlen(a2)
assert "PPEASE-Nummer eingeben …" in texte(s.kontextmenue(zeigen=False))
assert "Dokumentenablage / PPEASE-Verknüpfung …" in texte(s.kontextmenue(zeigen=False))
assert pa.nummer_pruefen("")[1] == "Bitte die Angebotsnummer aus PPEASE eingeben."
einfach_seite.umschalten(f, bm.EINFACH)
f.einfach._liste_fuellen()
assert f.einfach.liste.horizontalHeaderItem(3).text() == "PPEASE-Nr."
einfach_seite.umschalten(f, bm.EXPERTE)
db.einstellung_setzen("erp_name", "  ")
assert erp.name() == "ERP" and s.modell.headerData(c, Qt.Horizontal) == "ERP-Nr."
ok("K6 eigener ERP-Name (z. B. PPEASE) in Spalte, Rechtsklick, Meldungen und einfachem Modus; leer = ERP")
print("Alle Prüfungen bestanden.")
