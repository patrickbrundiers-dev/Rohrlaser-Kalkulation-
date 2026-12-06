"""C-2026-005 P6-B: Stufe als eigenständiges Angebot („Als Einzelangebot erstellen“, „Neue Fassung aus Stufe“).

Geprüft wird (Auftrag P6, Testfälle 3, 4, 6, 7, 10, 12, 23):
1. Erstellen: Nummer Haupt-S1, Kopf mit allen eigenen Werten der Stufe (Gewinn, Zahlungsziel, Lieferzeit), Positionen
   mit den Mengen der Stufe (Satz × Satzmenge), Verknüpfung, Status der Stufe, Eintrag im Versandverlauf des
   Hauptangebots; das Hauptangebot sonst unverändert (Fingerabdruck).
2. Preis: das gespeicherte Einzelangebot, gerechnet wie ein Angebot, hat je Zeile auf den Cent den Staffelpreis.
3. Ablehnung ohne Spuren: zweites Einzelangebot derselben Stufe, Sonderwerte „Erweitert“ (E9), Preis von Hand je
   Mengenzeile, vorläufige Nummer, Abruf, Lieferlänge je Stufe.
4. Transaktion: Fehler mitten im Anlegen = kein Angebot, Stufe und Hauptangebot unverändert.
5. Hauptangebot geändert: Einzelangebot bleibt, Hinweis; „Neue Fassung aus Stufe“ = …-S1-2 mit neuem Stand, die
   bisherige ist ersetzt; eine Fassung des Einzelangebots selbst bleibt verknüpft.
6. Alternativen der enthaltenen Positionen gehen mit, ihre Stückzahl folgt der Hauptposition.
7. Oberfläche: Knöpfe im Reiter Staffeln, Spalte Stufe mit Kennung, Fenster der Stufe gesperrt.

Aufruf: python tests/test_staffel_einzelangebot.py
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
from rohrlaser import alternativen, rechnen  # noqa: E402
from rohrlaser import staffel_einzelangebot as se  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db, dict(nummer="2026-00042"))
haupt = db.angebot(aid)
assert haupt["nummer"] == "2026-00042"
k, tab = rechnen.preisbasis_anwenden(haupt, db.kontext(), db.tabellen())
einst = rechnen.einstellungen_fest(tab, db.einstellungen())
pos = db.positionen(aid)
p10 = next(p for p in pos if p["pos"] == 10)
alt_id = alternativen.erstellen(db, aid, p10["id"], dict(werkstoff_id="S355-10219"))

# Stufe wie ein eigenes Angebot: Satz Rahmen × 6 und Pos. 10 × 72, eigene Werte (Spalte und JSON)
sid = db.staffel_stufe_neu(aid, dict(bezeichnung="Großserie", gewinn=35))
db.staffel_stufe_kopf_setzen(sid, dict(zahlungsziel=14, lieferzeit_art="Wochen", lieferzeit_wert=6,
                                       bemerkung="Preise für 72 Stück"))
db.staffel_neu(aid, dict(schluessel="Rahmen", menge=6, stufe_id=sid))
db.staffel_neu(aid, dict(schluessel="10", menge=72, stufe_id=sid))


def fingerabdruck(i):
    st = db.angebot_stand(i)
    return dict(st, angebot=tuple((n, w) for n, w in st["angebot"] if n not in ("versand", "staffel_bezug")),
                stufen=tuple(tuple(z) for z in st["stufen"]))


def anzahl():
    return db.con.execute("SELECT COUNT(*) FROM angebote").fetchone()[0]


# ------------------------------------------------------------------ 1 Erstellen
vorher = db.angebot_stand(aid)
t0 = time.perf_counter()
neu = se.erstellen(db, aid, sid, k, tab, einst)
dauer = time.perf_counter() - t0
e = db.angebot(neu)
assert e["nummer"] == "2026-00042-S1", e["nummer"]
assert (e["gewinn"], e["zahlungsziel"], e["lieferzeit_wert"]) == (35, 14, "6"), (e["gewinn"], e["zahlungsziel"], e["lieferzeit_wert"])
assert e["bemerkung"] == "Preise für 72 Stück" and e["kunde"] == haupt["kunde"] and e["kundennr"] == haupt["kundennr"]
assert not e.get("vorgang") and not e.get("ersetzt_durch")
b = e["staffel_bezug"]
assert b["haupt_nummer"] == "2026-00042" and b["kennung"] == "S1" and b["stufe_id"] == sid
assert set(b["preis_stufe"]) == {"Rahmen", "10"}
ep = db.positionen(neu, mit_alternativen=True)
stueck = {(p["pos"], p.get("alt_kennung") or ""): p["stueck"] for p in ep}
assert stueck == {(10, ""): 72, (10, "A"): 72, (30, ""): 18, (40, ""): 24}, stueck   # Rahmen 6 × je Satz 3 bzw. 4
st = next(s for s in db.staffel_stufen(aid) if s["id"] == sid)
assert st["status"] == se.STATUS and st["kennung"] == "S1"
eintrag = [x for x in db.angebot(aid)["versand"] if x.get("art") == se.VERSAND_ART]
assert len(eintrag) == 1 and eintrag[0]["nummer"] == "2026-00042-S1"
nachher = db.angebot_stand(aid)
weg = ("versand", "staffel_bezug")
assert [x for x in vorher["angebot"] if x[0] not in weg] == [x for x in nachher["angebot"] if x[0] not in weg]
for teil in ("positionen", "staffeln", "netze"):
    assert vorher[teil] == nachher[teil], teil
assert db.staffel_einzelangebote(aid) == [dict(id=neu, nummer="2026-00042-S1", vorgang=None, ersetzt_durch=None,
                                                kennung="S1", stufe_id=sid, erstellt_am=b["erstellt_am"])]
ok(f"Erstellen: 2026-00042-S1 mit Werten und Mengen der Stufe, Hauptangebot unverändert ({dauer:.2f} s)")

# ------------------------------------------------------------------ 2 Preis auf den Cent
haupt = db.angebot(aid)
mz = [z for z in db.staffeln(aid) if z.get("stufe_id") == sid]
soll = se.stufe_preise(haupt, db.positionen(aid), st, mz, k, tab, einst)
ist = se.rechnen_einzel(db.angebot(neu), db.positionen(neu), k, tab, einst)
assert not ist["fehler"] and se.abweichungen(soll, ist["preise"]) == [], (soll, ist)
assert all(isinstance(p, (int, float)) and p > 0 for p, _ in soll.values())
ok("Preis: gespeichertes Einzelangebot = Staffelpreis je Zeile auf den Cent "
   f"({', '.join(f'{s} {p:.2f} €' for s, (p, _) in sorted(soll.items()))})")


# ------------------------------------------------------------------ 3 Ablehnungen
def abgelehnt(stufe_id, text, **kw):
    n = anzahl()
    try:
        se.erstellen(db, aid, stufe_id, k, tab, einst, **kw)
        raise AssertionError(f"angelegt trotz {text}")
    except se.EinzelangebotFehler as ex:
        assert text in str(ex), (text, str(ex))
    assert anzahl() == n


abgelehnt(sid, "schon das Einzelangebot 2026-00042-S1")
s2 = db.staffel_stufe_neu(aid, dict(rabatt_proz=5, verlust=2))
db.staffel_neu(aid, dict(schluessel="10", menge=48, stufe_id=s2))
abgelehnt(s2, "Staffelrabatt")
abgelehnt(s2, "Materialverlust")
db.staffel_stufe_aendern(s2, "rabatt_proz", None)
db.staffel_stufe_aendern(s2, "verlust", None)
z2 = next(z for z in db.staffeln(aid) if z.get("stufe_id") == s2)
db.staffel_aendern(z2["id"], "preis_hand", 9.99)
abgelehnt(s2, "Preis von Hand")
db.staffel_aendern(z2["id"], "preis_hand", None)
db.staffel_stufe_aendern(s2, "laenge_auto", "ja")
abgelehnt(s2, "Lieferlänge je Stufe")
db.staffel_stufe_aendern(s2, "laenge_auto", None)
assert any("vorläufige Nummer" in g for g in se.hindernisse(dict(haupt, nummer="V-PB-7"), {}, mz))
assert any("Abruf" in g for g in se.hindernisse(dict(haupt, abruf="ja"), {}, mz))
assert se.hindernisse(haupt, next(s for s in db.staffel_stufen(aid) if s["id"] == s2), [z2]) == []
ok("Ablehnung ohne Spuren: zweites Einzelangebot, Staffelrabatt/Verlust (E9), Preis von Hand, Lieferlänge je "
   "Stufe, vorläufige Nummer, Abruf")

# ------------------------------------------------------------------ 4 Transaktion
stand = fingerabdruck(aid)
n = anzahl()
zaehler = {"n": 0}
original = db.position_neu


def kaputt(*a, **kw):
    zaehler["n"] += 1
    if zaehler["n"] == 2:
        raise RuntimeError("Absturz mitten im Anlegen (Test)")
    return original(*a, **kw)


db.position_neu = kaputt
try:
    se.erstellen(db, aid, s2, k, tab, einst)
    raise AssertionError("Fehler nicht durchgereicht")
except RuntimeError:
    pass
finally:
    db.position_neu = original
assert anzahl() == n and zaehler["n"] == 2
assert db.con.execute("SELECT COUNT(*) FROM angebote WHERE nummer LIKE '2026-00042-S2%'").fetchone()[0] == 0
nach = fingerabdruck(aid)
st2 = {s["id"]: s for s in db.staffel_stufen(aid)}[s2]
assert st2["kennung"] == "S2" and not st2["status"], "Kennung bleibt vergeben, Status nicht gesetzt"
assert nach["angebot"] == stand["angebot"] and nach["positionen"] == stand["positionen"]
assert not db.con.in_transaction
ok("Transaktion: Fehler beim Anlegen der 2. Position = kein Angebot, keine Positionen, Hauptangebot unverändert")
neu2 = se.erstellen(db, aid, s2, k, tab, einst)
assert db.angebot(neu2)["nummer"] == "2026-00042-S2"
ok("danach angelegt mit derselben Kennung: 2026-00042-S2")

# ------------------------------------------------------------------ 5 Hauptangebot geändert, neue Fassung
time.sleep(1.1)                     # Zeitstempel auf Sekunden
assert se.haupt_geaendert(db, neu) is None
db.angebot_aendern(aid, "bemerkung", "geänderter Text")
assert "geändert" in (se.haupt_geaendert(db, neu) or "")
assert db.positionen(neu)[0]["stueck"] in (72, 18, 24)      # Einzelangebot unverändert
f2 = se.erstellen(db, aid, sid, k, tab, einst, neue_fassung=True)
assert db.angebot(f2)["nummer"] == "2026-00042-S1-2"
assert db.angebot(neu)["ersetzt_durch"] == "2026-00042-S1-2"
assert se.aktuelles(db, aid, sid)["id"] == f2
assert db.angebot(f2)["staffel_bezug"]["kennung"] == "S1"
f3 = db.angebot_fassung(f2)
assert db.angebot(f3)["nummer"] == "2026-00042-S1-3" and db.angebot(f3)["staffel_bezug"]["haupt_nummer"] == "2026-00042"
assert se.aktuelles(db, aid, sid)["id"] == f3
assert db.fassung_nummer(aid) == "2026-00042-2", "Fassungen des Hauptangebots übersehen …-S…"
ok("Neue Fassung aus Stufe: 2026-00042-S1-2, bisherige ersetzt; Fassung des Einzelangebots bleibt verknüpft (-S1-3)")

# ------------------------------------------------------------------ 6 Alternativen
a_neu = [p for p in db.positionen(neu, mit_alternativen=True) if p.get("alt_kennung")]
assert len(a_neu) == 1 and a_neu[0]["werkstoff_id"] == "S355-10219" and a_neu[0]["stueck"] == 72
assert not a_neu[0].get("alt_ergebnis")
assert [p["stueck"] for p in db.positionen(neu2, mit_alternativen=True) if p.get("alt_kennung")] == [48]
ok("Alternativen der Position 10 mitkopiert, Stückzahl 72 wie die Hauptposition, Ergebnis neu zu rechnen")

# ------------------------------------------------------------------ 7 Oberfläche
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.staffel_seite import StufeDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(aid)
seite = s.st_seite
for t in ("Als Einzelangebot erstellen", "Einzelangebot öffnen", "Neue Fassung aus Stufe"):
    assert t in seite.knoepfe, t
r = next(i for i, x in enumerate(seite.modell.daten) if x["id"] == sid)
assert seite.modell.text(r, 0).endswith("· -S1"), seite.modell.text(r, 0)
d = StufeDialog(seite, seite.modell.daten[r])
assert d.gesperrt and "2026-00042-S1-3" in d.gesperrt and not d.daten_seite.isEnabled()
assert d.speichern()                # gesperrt: speichert nichts, meldet aber keinen Fehler
s3 = db.staffel_stufe_neu(aid, dict(bezeichnung="aus dem Fenster"))
db.staffel_neu(aid, dict(schluessel="Rahmen", menge=10, stufe_id=s3))
s.neu_laden()
seite.stand()
r3 = next(i for i, x in enumerate(seite.modell.daten) if x["id"] == s3)
seite.ansicht.setCurrentIndex(seite.modell.index(r3, 0))
n3 = seite.einzelangebot_erstellen()
assert n3 and db.angebot(n3)["nummer"] == "2026-00042-S3", getattr(seite, "letzter_fehler", None)
assert not StufeDialog(seite, seite.modell.daten[r3]).daten_seite.isEnabled()
ok("Oberfläche: Knöpfe, Spalte Stufe mit -S1, Fenster der Stufe gesperrt, Erstellen aus dem Reiter Staffeln (-S3)")

# ------------------------------------------------------------------ 8 im Angebotsfenster: dieselben Preise
from rohrlaser import ausgabe  # noqa: E402

w = fenster.angebot_oeffnen(neu2)
assert w.optimieren()
zeilen = ausgabe.angebot(w.kopf, w.positionen, w._rechnung()[0], w.k, w.einst)["zeilen"]
im_fenster = {str(z["pos"]): z["preis"] for z in zeilen if z.get("art") == "teil" and z.get("preis")}
soll2 = {sl: p for sl, p in db.angebot(neu2)["staffel_bezug"]["preis_stufe"].items()}
assert soll2 and all(abs(im_fenster[sl] - p) < se.CENT for sl, p in soll2.items()), (im_fenster, soll2)
ok(f"Angebotsfenster des Einzelangebots 2026-00042-S2: Preis = Staffelpreis ({soll2})")

# ------------------------------------------------------------------ 9 Abweichung = nichts angelegt
echt = se.rechnen_einzel
se.rechnen_einzel = lambda *a, **kw: dict(echt(*a, **kw), preise={"Rahmen": 1.0})
try:
    abgelehnt(s3, "Preis des Einzelangebots ≠ Staffelpreis", neue_fassung=True)
finally:
    se.rechnen_einzel = echt
ok("Abweichung beim Preis: Meldung mit Staffelpreis und Angebotspreis, nichts angelegt")

db.schliessen()
print("test_staffel_einzelangebot OK")
