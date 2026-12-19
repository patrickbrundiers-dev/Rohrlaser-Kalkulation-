"""C-2026-005 P6-G: Abschluss „Staffel als eigenständiges Angebot“ (Auftrag P6 Teil 13, Testfälle 19, 20, 22).

Geprüft wird:
1. Sicherung und Wiederherstellung (PostgreSQL-Abbild) mit Einzelangeboten: Nummer, Verknüpfung, Kennung der Stufe
   und Zähler bleiben; nach der Wiederherstellung bekommt die nächste Stufe die nächste Kennung (keine doppelte).
2. Leistung mit 20 Stufen: Anzeige des Reiters Staffeln (stand), Vergleich und Erstellen eines Einzelangebots;
   Einzelangebote mit einer Abfrage je Anzeige (Messwerte werden ausgegeben).
3. Auswertungen nach Vorgang auch beim Lernen: Trefferquote des Kunden, Trefferquote je Gewinnklasse und
   Auftragschance zählen Hauptangebot + Stufen einmal.

Aufruf: python tests/test_staffel_p6_abnahme.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import beispiel_angebot  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import lernen, rechnen  # noqa: E402
from rohrlaser import staffel_einzelangebot as se  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)


def ok(text):
    print("OK    ", text)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
db.dokumente_ablage = lambda: None


def leeren(aid):
    for st in db.staffel_stufen(aid):
        db.staffel_stufen_loeschen([st["id"]])


def basis(aid):
    haupt = db.angebot(aid)
    k, tab = rechnen.preisbasis_anwenden(haupt, db.kontext(), db.tabellen())
    return k, tab, rechnen.einstellungen_fest(tab, db.einstellungen())


# ------------------------------------------------------------------ 1 Sicherung und Wiederherstellung
aid = beispiel_angebot.anlegen(db, dict(nummer="2026-00042"))
leeren(aid)
s1 = db.staffel_stufe_neu(aid, dict(bezeichnung="Serie 72"))
db.staffel_neu(aid, dict(schluessel="10", menge=72, stufe_id=s1))
s2 = db.staffel_stufe_neu(aid, dict(bezeichnung="Serie 150"))
db.staffel_neu(aid, dict(schluessel="10", menge=150, stufe_id=s2))
e1 = se.erstellen(db, aid, s1, *basis(aid))
bezug_vorher = db.angebot(e1)["staffel_bezug"]
sicherung = db.sicherung(dokumente=None)
quelle = sicherung                  # ein Format (0.9.723): die geprüfte Kopie, auch für PostgreSQL
db.angebot_loeschen(e1, trotz_schutz=True)
assert se.aktuelles(db, aid, s1) is None
db.wiederherstellen(quelle)
e = se.aktuelles(db, aid, s1)
assert e and e["nummer"] == "2026-00042-S1", e
assert db.angebot(e["id"])["staffel_bezug"] == bezug_vorher
assert next(x for x in db.staffel_stufen(aid) if x["id"] == s1)["kennung"] == "S1"
e2 = se.erstellen(db, aid, s2, *basis(aid))
assert db.angebot(e2)["nummer"] == "2026-00042-S2", "Zähler nach der Wiederherstellung: keine doppelte Kennung"
ok("Sicherung/Wiederherstellung (PostgreSQL-Abbild): Einzelangebot, Verknüpfung, Kennung und Zähler bleiben")

# ------------------------------------------------------------------ 2 Leistung mit 20 Stufen
a20 = beispiel_angebot.anlegen(db, dict(nummer="2026-00060"))
leeren(a20)
stufen = []
for n in range(20):
    sid = db.staffel_stufe_neu(a20, dict(bezeichnung=f"Menge {10 * (n + 1)}"))
    db.staffel_neu(a20, dict(schluessel="10", menge=10 * (n + 1), stufe_id=sid))
    stufen.append(sid)
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(a20)
assert s.optimieren()
t0 = time.perf_counter()
s.neu_laden()
s.staffelpreise_rechnen()
t_lauf = time.perf_counter() - t0
seite = s.st_seite
aufrufe = []
_ea = db.staffel_einzelangebote
db.staffel_einzelangebote = lambda i: (aufrufe.append(i), _ea(i))[1]
t0 = time.perf_counter()
seite.stand()
t_ohne = time.perf_counter() - t0
assert not aufrufe, "ohne Einzelangebot keine Abfrage"
r = next(i for i, x in enumerate(seite.modell.daten) if x["id"] == stufen[9])
seite.ansicht.setCurrentIndex(seite.modell.index(r, 0))
t0 = time.perf_counter()
assert seite.einzelangebot_erstellen(oeffnen=False)
t_erstellen = time.perf_counter() - t0
aufrufe.clear()
t0 = time.perf_counter()
seite.stand()
t_mit = time.perf_counter() - t0
assert len(aufrufe) == 1, aufrufe
t0 = time.perf_counter()
d = seite.vergleich_daten()
t_vergleich = time.perf_counter() - t0
assert len(d["spalten"]) == 20 and all(w is not None for w in
                                       next(z for z in d["zeilen"] if z["titel"] == "Gesamt netto [€]")["werte"])
print(f"MESSUNG 20 Stufen: Mengenlauf {t_lauf:.2f} s, Anzeige ohne Einzelangebot {t_ohne:.3f} s, mit "
      f"{t_mit:.3f} s, Vergleich {t_vergleich:.3f} s, Einzelangebot erstellen {t_erstellen:.2f} s")
assert unter(t_vergleich, 2.0) and unter(t_mit, max(5.0, 3 * t_ohne + 1.0)), (t_vergleich, t_mit, t_ohne)
ok("20 Stufen: Anzeige, Vergleich und Erstellen gemessen; Einzelangebote mit einer Abfrage je Anzeige")

# ------------------------------------------------------------------ 3 Lernen nach Vorgang
zeilen = [dict(id=1, nummer="A", kundennr="K1", vorgang="Abgelehnt", vk_netto=100.0, gewinn=20),
          dict(id=2, nummer="B", kundennr="K1", vorgang="Abgelehnt", vk_netto=100.0, gewinn=20),
          dict(id=3, nummer="C", kundennr="K1", vorgang="Verschickt", vk_netto=500.0, gewinn=20),
          dict(id=4, nummer="C-S1", kundennr="K1", vorgang="Beauftragt", vk_netto=300.0,
               staffel=dict(haupt_nummer="C", kennung="S1")),
          dict(id=5, nummer="C-S2", kundennr="K1", vorgang="Beauftragt", vk_netto=200.0,
               staffel=dict(haupt_nummer="C", kennung="S2")),
          dict(id=6, nummer="D", kundennr="K1", vorgang="Beauftragt", vk_netto=80.0, gewinn=20)]
vg = se.ein_vorgang(zeilen)
assert [z["nummer"] for z in vg] == ["A", "B", "C", "D"]
c = next(z for z in vg if z["nummer"] == "C")
assert c["vorgang"] == "Beauftragt" and c["vk_netto"] == 500.0 and c["staffel_auftraege"] == 2
assert zeilen[2]["vorgang"] == "Verschickt", "Eingabe bleibt unverändert"
ohne_vk = [dict(z) for z in zeilen]
ohne_vk[4]["vk_netto"] = None
assert next(z for z in se.ein_vorgang(ohne_vk) if z["nummer"] == "C")["vk_netto"] is None, "nie das Netto des Haupts"
# Auftragschance: zwei beauftragte Stufen = ein Auftrag (2 ja, 2 nein statt 3 ja, 2 nein)
zz = zeilen + [dict(id=7, nummer="E", kundennr="K1", vorgang="Verschickt", vk_netto=90.0, datum="2026-12-01",
                    versand=[])]
ch = lernen.chancen_grund(zz)
assert 7 in ch and "2 von 4" in ch[7][1], ch.get(7)
ok("Lernen nach Vorgang: Auftragschance zählt Hauptangebot + Stufen einmal, Netto nie vom Hauptangebot")
db.schliessen()
print("test_staffel_p6_abnahme OK")
