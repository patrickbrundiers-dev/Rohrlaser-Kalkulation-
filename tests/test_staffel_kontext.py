"""C-2026-005 P1: Staffel als Einzelangebot – Datenmodell, Stufen-Kontext, Prüfsumme, Migration.

Geprüft wird:
1. Klassentabelle: jedes Feld aus angebot.KOPF (inkl. Kalkulation) ist eingeordnet (eigen, gemeinsam, Nummer); jedes
   eigene Feld liegt genau einmal entweder in einer Spalte der Stufe oder im JSON.
2. Bitgleich: ohne JSON-Werte ist der Kopf der Stufe genau der bisherige (stufe_kontext == stufe_kopf, gleiche
   Prüfsumme) und die Stufe rechnet dieselben Preise.
3. JSON-Werte überlagern den Kopf (eigene Felder), gemeinsame Felder und unbekannte Felder werden nie übernommen.
4. Prüfsumme: jeder rechenwirksame JSON-Wert macht die Stufe veraltet, reine Textfelder nicht; Befund B1: Werkszeugnis,
   Wiederholteile, Nesting, Radien, Rohrarten, ERP-Preise des Hauptangebots gehen in die Prüfsumme ein.
5. Rabatt % je Stufe (Feld, das es bisher nur im Angebot gab) wirkt wie im Angebot.
6. Datenbank: neue Spalten (Schema 111), kopf setzen mit Sperre (AenderungsKonflikt), Kopieren nimmt die Werte mit,
   aber nicht Kennung, Status und Versand; ältere Datei (Schema 110 ohne die Spalten) wird ergänzt, Daten bleiben.

Aufruf: python tests/test_staffel_kontext.py
"""
import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
import beispiel_angebot  # noqa: E402
from rohrlaser import angebot, db_verbindung, rechnen, staffeln  # noqa: E402
from rohrlaser.datenbank import SCHEMA_VERSION, AenderungsKonflikt, Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ 1 Klassentabelle
alle = {f.name for f in angebot.KOPF}
assert set(staffeln.STUFE_KOPF_KLASSE) == alle, alle ^ set(staffeln.STUFE_KOPF_KLASSE)
assert staffeln.STUFE_KOPF_KLASSE["nummer"] == staffeln.NUMMER
for n in ("kundennr", "kunde", "varianten", "abruf", "abruf_jahr_von"):
    assert staffeln.STUFE_KOPF_KLASSE[n] == staffeln.GEMEINSAM, n
eigen = {n for n, k in staffeln.STUFE_KOPF_KLASSE.items() if k == staffeln.EIGEN}
assert eigen == set(staffeln.SPALTEN_EIGEN) | set(staffeln.KOPF_JSON)
assert not set(staffeln.SPALTEN_EIGEN) & set(staffeln.KOPF_JSON)
for n in ("rabatt", "bemerkung", "maschine", "stange", "lieferzeit_art", "englisch", "aufschlag_blech", "mindestwert",
          "fracht_plz", "zahlungsziel"):
    assert n in staffeln.KOPF_JSON, n
assert set(staffeln.OHNE_RECHNUNG) <= set(staffeln.JSON_FELDER)
assert staffeln.nummer_der_stufe("2026-00042", "S1") == "2026-00042-S1"
ok(f"Klassentabelle: {len(alle)} Kopffelder eingeordnet, {len(staffeln.SPALTEN_EIGEN)} in Spalten, "
   f"{len(staffeln.KOPF_JSON)} im JSON")

# JSON lesen und schreiben
assert staffeln.kopf_werte({"kopf": '{"rabatt": 5, "kunde": "X", "foo": 1, "projekt": ""}'}) == {"rabatt": 5}
assert staffeln.kopf_werte({"kopf": "{kaputt"}) == {}
assert staffeln.kopf_werte_text({"rabatt": None}) is None
try:
    staffeln.kopf_werte_text({"kunde": "X"})
    raise AssertionError("gemeinsames Feld im JSON angenommen")
except KeyError:
    pass
ok("JSON der Stufe: nur eigene Felder, leere Werte = wie Hauptangebot, gemeinsame Felder abgelehnt")

# ------------------------------------------------------------------ Datenbank und Beispielangebot
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
assert SCHEMA_VERSION >= 111 and db_verbindung.schema_version(db.con) == SCHEMA_VERSION
spalten = set(db_verbindung.spalten(db.con, "staffel_stufen"))
for f in staffeln.STUFE_VERWALTUNG:
    assert f.name in spalten, f.name
k, tab, e_db = db.kontext(), db.tabellen(), db.einstellungen()
aid = beispiel_angebot.anlegen(db)
kopf, pos = db.angebot(aid), db.positionen(aid)
e = rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab, e_db))
ok(f"Schema {SCHEMA_VERSION}: staffel_stufen mit {', '.join(f.name for f in staffeln.STUFE_VERWALTUNG)}")


def stufe(**werte):
    return dict(id=1, nr=1, **werte)


def rechnen_stufe(st, kopf_=None, faktor=2):
    mz = [dict(id=1000 + i, stufe_id=1, schluessel=schl, menge=int(menge * faktor))
          for i, (schl, _, menge) in enumerate(staffeln.auswahl(pos)) if menge]
    zeilen = staffeln.rechnen_alle(kopf_ or kopf, pos, mz, k, tab, e, stufen_daten=[st])
    return {z["schluessel"]: z.get("preis_einheit") for z in zeilen}, \
        staffeln.kennung(kopf_ or kopf, pos, mz, k, tab, e, stufen_daten=[st])


# ------------------------------------------------------------------ 2 bitgleich ohne JSON
for st in (stufe(), stufe(gewinn=30, fracht=55.0, skonto=2), stufe(kopf=None), stufe(kopf="{}")):
    assert staffeln.stufe_kontext(kopf, st) == staffeln.stufe_kopf(kopf, st)
    assert staffeln.stufe_einst(kopf, st, e) == rechnen.einstellungen_angebot(
        {f.name: st.get(f.name) for f in angebot.KALKULATION}, e)
p0, kenn0 = rechnen_stufe(stufe())
p1, kenn1 = rechnen_stufe(stufe(kopf="{}"))
assert p0 == p1 and kenn0 == kenn1 and any(p0.values()), (p0, p1)
ok(f"ohne JSON-Werte: Kopf, Einstellungen, Prüfsumme und Preise unverändert ({len(p0)} Preise)")

# ------------------------------------------------------------------ 3 Überlagerung
st = stufe(kopf=json.dumps({"lieferzeit_art": "Wochen", "lieferzeit_wert": "3", "englisch": "ja", "stange": 12000,
                            "kunde": "Fremd GmbH"}))
k2 = staffeln.stufe_kontext(kopf, st)
assert k2["lieferzeit_wert"] == "3" and k2["englisch"] == "ja" and k2["stange"] == 12000
assert k2["kunde"] == kopf["kunde"] and k2["nummer"] == kopf["nummer"]
assert kopf.get("stange") != 12000 and kopf.get("englisch") != "ja"       # Hauptangebot unverändert
mz_zeile = dict(schluessel="1", menge=5, kopf=json.dumps({"stange": 9000}))    # Mengenzeile ohne Stufe: kein JSON
assert staffeln.stufe_kontext(kopf, mz_zeile).get("stange") == kopf.get("stange")
ok("Stufen-Kontext: eigene Felder überlagern, Kunde und Nummer bleiben, Hauptangebot unverändert")

# ------------------------------------------------------------------ 4 Prüfsumme
_, kenn_text = rechnen_stufe(stufe(kopf=json.dumps({"projekt": "Halle 3", "lieferzeit_zusatz": "nach Absprache",
                                                    "englisch": "ja"})), faktor=2)
assert kenn_text == kenn0, "reine Textfelder dürfen die Stufe nicht veralten lassen"
for feld, wert in (("rabatt", 5), ("stange", 12000), ("zeugnis_31", "ja"), ("aufschlag_blech", 25),
                   ("mindestwert", 500), ("einmal_zeile", "ja"), ("fracht_plz", "80331")):
    mz = [dict(id=1000 + i, stufe_id=1, schluessel=schl, menge=int(menge * 2))
          for i, (schl, _, menge) in enumerate(staffeln.auswahl(pos)) if menge]
    kenn = staffeln.kennung(kopf, pos, mz, k, tab, e, stufen_daten=[stufe(kopf=json.dumps({feld: wert}))])
    assert kenn != kenn0, feld
mz = [dict(id=1000 + i, stufe_id=1, schluessel=schl, menge=int(menge * 2))
      for i, (schl, _, menge) in enumerate(staffeln.auswahl(pos)) if menge]
basis = staffeln.kennung(kopf, pos, mz, k, tab, e, stufen_daten=[stufe()])
for feld, wert in (("zeugnis_31", "ja"), ("wiederholt", "[1]"), ("nesting", "N"), ("radien", {"x": 2}),
                   ("rohrarten", {"x": "naht"}), ("erp_preise", {"x": 1})):
    assert staffeln.kennung(dict(kopf, **{feld: wert}), pos, mz, k, tab, e, stufen_daten=[stufe()]) != basis, feld
ok("Prüfsumme: rechenwirksame Werte der Stufe und Befund B1 (Zeugnis, Wiederholteile, Nesting, Radien, Rohrarten, "
   "ERP-Preise) lassen die Stufe veralten, reine Texte nicht")

# ------------------------------------------------------------------ 5 Rabatt % je Stufe wie im Angebot
p_r, _ = rechnen_stufe(stufe(kopf=json.dumps({"rabatt": 10})))
e_r = rechnen.einstellungen_angebot(dict(kopf, rabatt=10), rechnen.einstellungen_fest(tab, e_db))
mz = [dict(id=1000 + i, stufe_id=1, schluessel=schl, menge=int(menge * 2))
      for i, (schl, _, menge) in enumerate(staffeln.auswahl(pos)) if menge]
ang = {z["schluessel"]: z.get("preis_einheit")
       for z in staffeln.rechnen_alle(dict(kopf, rabatt=10), pos, mz, k, tab, e_r, stufen_daten=[stufe()])}
assert p_r == ang, (p_r, ang)
assert any(a is not None and b is not None and a < b for a, b in zip(p_r.values(), p0.values())), (p_r, p0)
ok("Rabatt 10 % nur in der Stufe = Hauptangebot mit Rabatt 10 % (gleiche Preise), billiger als ohne")

# ------------------------------------------------------------------ 6 Datenbank
sid = db.staffel_stufe_neu(aid, {"bezeichnung": "Stufe A", "gewinn": 25})
v = db.version("staffel_stufen", sid)
v = db.staffel_stufe_kopf_setzen(sid, {"rabatt": 5, "projekt": "Halle 3"}, version=v)
st = db.staffel_stufen(aid)[-1]
assert staffeln.kopf_werte(st) == {"rabatt": 5, "projekt": "Halle 3"} and st["geaendert"]
v = db.staffel_stufe_kopf_setzen(sid, {"projekt": None}, version=v)      # wieder wie Hauptangebot
assert staffeln.kopf_werte(db.staffel_stufen(aid)[-1]) == {"rabatt": 5}
try:
    db.staffel_stufe_kopf_setzen(sid, {"rabatt": 7}, version=v - 1)
    raise AssertionError("Konflikt nicht erkannt")
except AenderungsKonflikt:
    pass
assert staffeln.kopf_werte(db.staffel_stufen(aid)[-1]) == {"rabatt": 5}
try:
    db.staffel_stufe_kopf_setzen(sid, {"kunde": "X"})
    raise AssertionError("gemeinsames Feld gespeichert")
except KeyError:
    pass
v2 = db.staffel_stufe_aendern(sid, "gewinn", 22, version=db.version("staffel_stufen", sid))
assert v2 > v
# Zwei Plätze mit derselben angezeigten Version gleichzeitig (Codex-Befund #824): der zweite wartet auf die Sperre
# der Zeile und bekommt danach einen Konflikt, statt das JSON aus dem alten Stand zusammenzusetzen
import threading  # noqa: E402
import time  # noqa: E402
if not db_verbindung.ist_sqlite(db.con):
    db2 = Datenbank(tmp / "rohrlaser.db")
    v = db.version("staffel_stufen", sid)
    ergebnis = []
    with db2.con:
        db2.con.execute("SELECT kopf FROM staffel_stufen WHERE id=? FOR UPDATE", (sid,))
        db2.con.execute("UPDATE staffel_stufen SET kopf=? WHERE id=?",
                        (staffeln.kopf_werte_text({"rabatt": 5, "projekt": "Platz 2"}), sid))

        def zweiter():
            try:
                ergebnis.append(db.staffel_stufe_kopf_setzen(sid, {"lieferzeit_zusatz": "2 Wochen"}, version=v))
            except AenderungsKonflikt as e:
                ergebnis.append(e)
        t = threading.Thread(target=zweiter)
        t.start()
        time.sleep(0.8)
        assert t.is_alive() and not ergebnis, "Zeile nicht gesperrt"
    t.join(20)
    assert ergebnis and isinstance(ergebnis[0], AenderungsKonflikt), ergebnis
    assert staffeln.kopf_werte(db.staffel_stufen(aid)[-1]) == {"rabatt": 5, "projekt": "Platz 2"}
    db2.schliessen()
    db.staffel_stufe_kopf_setzen(sid, {"projekt": None})
ok("Datenbank: Werte setzen und zurück auf gekoppelt, Sperre gegen Überschreiben, nur eigene Felder")

db.con.execute("UPDATE staffel_stufen SET kennung='S1', status='versendet', versand='[{\"datei\": \"a.pdf\"}]', "
               "kopf_vorlage='{\"gewinn\": 20}' WHERE id=?", (sid,))
db.con.commit()
neu = db.angebot_kopieren(aid)
kopie = [s for s in db.staffel_stufen(neu) if s.get("bezeichnung") == "Stufe A"][0]
assert staffeln.kopf_werte(kopie) == {"rabatt": 5} and kopie["gewinn"] == 22
assert kopie["kennung"] is None and kopie["status"] is None and kopie["versand"] is None
ok("Kopieren: Angebotswerte der Stufe gehen mit, Kennung, Status und Versand nicht")

# ------------------------------------------------------------------ ältere Datei (Schema 110)
alt = Path(tempfile.mkdtemp()) / "rohrlaser.db"
dba = Datenbank(alt)
aid_a = beispiel_angebot.anlegen(dba)
sid_a = dba.staffel_stufe_neu(aid_a, {"bezeichnung": "Alt", "gewinn": 18})
for f in staffeln.STUFE_VERWALTUNG:
    dba.con.execute(f'ALTER TABLE staffel_stufen DROP COLUMN "{f.name}"')
db_verbindung.schema_version_setzen(dba.con, 110)
dba.con.commit()
dba.schliessen()
dbn = Datenbank(alt)
sp = set(db_verbindung.spalten(dbn.con, "staffel_stufen"))
assert all(f.name in sp for f in staffeln.STUFE_VERWALTUNG)
st = [s for s in dbn.staffel_stufen(aid_a) if s["id"] == sid_a][0]
assert st["bezeichnung"] == "Alt" and st["gewinn"] == 18 and staffeln.kopf_werte(st) == {}
ok("ältere Datei ohne die neuen Spalten: Spalten ergänzt, Stufen und Werte unverändert")

print("\nAlle Prüfungen bestanden.")
