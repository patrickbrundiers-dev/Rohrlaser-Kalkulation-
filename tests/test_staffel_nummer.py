"""C-2026-005 P6-A: feste Kennung S1, S2 … je Stufe (Nummer 2026-00042-S2 des Einzelangebots), sicher vergeben.

Geprüft wird (Auftrag P6, Testfälle 8, 9, 19, 21):
1. Kennung/Nummer: 'S2' <-> 2, '2026-00042' + 'S2' -> '2026-00042-S2'.
2. Vergabe: S1, S2 der Reihe nach; eine Stufe behält ihre Kennung; nach Löschen einer Stufe wird keine Kennung
   wieder vergeben; ein vorhandenes Einzelangebot (…-S5) zählt mit.
3. Eindeutiger Index (angebot_id, kennung): dieselbe Kennung zweimal im selben Angebot wird abgewiesen, leere beliebig.
4. Gleichzeitig: 12 Verbindungen vergeben Kennungen und legen Stufen an: keine Kennung und keine Stufennummer doppelt.
5. Kopie und Fassung des Hauptangebots: Stufen ohne Kennung, Zähler leer; Fassungsnummer übersieht -S…
6. Migration Schema 112 -> 113: neue Spalte, Index, doppelte Kennungen bleiben nur bei der ersten Stufe; Stufen sonst
   unverändert.
7. Prüfsumme: staffel_bezug lässt keine Stufe veralten.

Aufruf: python tests/test_staffel_nummer.py   (PostgreSQL wie in CI über werkzeuge/mit_pg.py)
"""
import sys
import tempfile
import threading
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import db_verbindung, staffeln  # noqa: E402
from rohrlaser.datenbank import SCHEMA_VERSION, AenderungsKonflikt, Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


# ------------------------------------------------------------------ 1 Kennung und Nummer
assert staffeln.kennung_text(2) == "S2" and staffeln.kennung_zahl("S2") == 2 and staffeln.kennung_zahl("s12") == 12
assert staffeln.kennung_zahl("") == staffeln.kennung_zahl(None) == staffeln.kennung_zahl("S") == staffeln.kennung_zahl("X1") == 0
assert staffeln.nummer_der_stufe("2026-00042", "S2") == "2026-00042-S2"
assert staffeln.bezug_lesen('{"kennung_hoch": 3}') == {"kennung_hoch": 3}
assert staffeln.bezug_lesen("kaputt") == staffeln.bezug_lesen(None) == staffeln.bezug_lesen("[1]") == {}
ok("Kennung S2 <-> 2, Nummer 2026-00042-S2, Verknüpfung lesen")

# ------------------------------------------------------------------ 2 Vergabe
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
haupt = db.angebot_neu(dict(kunde="Staffelkunde", nummer="2026-00042"))
s1, s2, s3 = (db.staffel_stufe_neu(haupt, dict(bemerkung=f"Stufe {i}")) for i in (1, 2, 3))
assert [st["nr"] for st in db.staffel_stufen(haupt)] == [1, 2, 3]
assert db.staffel_kennung_vergeben(s2) == "S1" and db.staffel_kennung_vergeben(s1) == "S2"
assert db.staffel_kennung_vergeben(s2) == "S1", "Kennung bleibt"
assert db.angebot(haupt)["staffel_bezug"] == {"kennung_hoch": 2}
db.staffel_stufen_loeschen([s1])                    # S2 gelöscht: wird nie wieder vergeben
assert db.staffel_kennung_vergeben(s3) == "S3"
s4 = db.staffel_stufe_neu(haupt)
assert db.staffel_stufen(haupt)[-1]["nr"] == 4
db.angebot_neu(dict(kunde="Staffelkunde", nummer="2026-00042-S7"))     # Einzelangebot einer gelöschten Stufe
assert db.staffel_kennung_vergeben(s4) == "S8"
try:
    db.staffel_kennung_vergeben(s1)
    raise AssertionError("gelöschte Stufe bekam eine Kennung")
except AenderungsKonflikt:
    pass
ok("Vergabe S1, S2 …: bleibt fest, nach Löschen keine Wiederholung, Einzelangebote zählen mit")

# ------------------------------------------------------------------ 3 eindeutiger Index
try:
    with db.con:
        db.con.execute("UPDATE staffel_stufen SET kennung='S1' WHERE id=?", (s3,))
    raise AssertionError("doppelte Kennung angenommen")
except Exception as e:  # noqa: BLE001
    assert "kennung" in str(e).lower() or "unique" in str(e).lower() or "eindeutig" in str(e).lower(), e
anderes = db.angebot_neu(dict(kunde="Anderer"))
fremd = db.staffel_stufe_neu(anderes)
assert db.staffel_kennung_vergeben(fremd) == "S1", "Kennung je Hauptangebot"
leer = [db.staffel_stufe_neu(anderes) for _ in range(3)]
assert all(st["kennung"] in (None, "") for st in db.staffel_stufen(anderes) if st["id"] in leer)
ok("Index: Kennung je Angebot eindeutig, leer beliebig oft")

# ------------------------------------------------------------------ 4 gleichzeitig
gleich = db.angebot_neu(dict(kunde="Gleichzeitig", nummer="2026-00777"))
PLAETZE = 12
fehler, ergebnis, sperre = [], [], threading.Lock()
start = threading.Barrier(PLAETZE)


def platz(n):
    d = Datenbank(tmp / "rohrlaser.db")
    try:
        start.wait(60)
        for _ in range(2):
            sid = d.staffel_stufe_neu(gleich, dict(bemerkung=f"Platz {n}"))
            k = d.staffel_kennung_vergeben(sid)
            with sperre:
                ergebnis.append(k)
    except Exception as e:  # noqa: BLE001
        with sperre:
            fehler.append(f"{type(e).__name__}: {e}")
    finally:
        d.schliessen()


faeden = [threading.Thread(target=platz, args=(n,)) for n in range(PLAETZE)]
for t in faeden:
    t.start()
for t in faeden:
    t.join(300)
assert not fehler, fehler[:3]
stufen = db.staffel_stufen(gleich)
assert sorted(staffeln.kennung_zahl(k) for k in ergebnis) == list(range(1, 2 * PLAETZE + 1)), ergebnis
nr = [st["nr"] for st in stufen]
if not db_verbindung.ist_sqlite(db.con):        # SQLite sperrt die ganze Datei, PostgreSQL nur mit FOR UPDATE
    assert sorted(nr) == list(range(1, 2 * PLAETZE + 1)), nr
ok(f"{PLAETZE} Verbindungen gleichzeitig: Kennungen S1–S{2 * PLAETZE} und Stufennummern ohne Doppel")

# ------------------------------------------------------------------ 5 Kopie und Fassung
kopie = db.angebot_kopieren(haupt)
assert all(not st["kennung"] for st in db.staffel_stufen(kopie)) and db.angebot(kopie)["staffel_bezug"] == {}
assert db.fassung_nummer(haupt) == "2026-00042-2", db.fassung_nummer(haupt)
fassung = db.angebot_fassung(haupt)
assert db.angebot(fassung)["nummer"] == "2026-00042-2" and db.angebot(fassung)["staffel_bezug"] == {}
assert db.staffel_kennung_vergeben(db.staffel_stufen(fassung)[0]["id"]) == "S1"
ok("Kopie/Fassung: Stufen ohne Kennung, eigener Zähler; Fassungsnummer übersieht -S…")

# ------------------------------------------------------------------ 7 Prüfsumme
assert "staffel_bezug" in staffeln.KOPF_NICHT_RECHNEN
assert staffeln.kopf_rechnen(dict(staffel_bezug={"kennung_hoch": 3})) == {}
ok("Prüfsumme: Verknüpfung/Zähler lässt keine Stufe veralten")

# ------------------------------------------------------------------ 6 Migration 112 -> 113
vorher = {st["id"]: {k: v for k, v in st.items() if k not in ("kennung", "geaendert")} for st in db.staffel_stufen(haupt)}
with db.con:
    db.con.execute("DROP INDEX IF EXISTS staffel_stufen_kennung")
    db.con.execute("ALTER TABLE angebote DROP COLUMN staffel_bezug")
    db.con.execute("UPDATE staffel_stufen SET kennung='S1' WHERE id=?", (s3,))      # doppelt (ältere Datei)
db_verbindung.schema_version_setzen(db.con, 112)
db.con.commit() if db.con.in_transaction else None
db.schliessen()
db = Datenbank(tmp / "rohrlaser.db")
assert db_verbindung.schema_version(db.con) == SCHEMA_VERSION >= 113
assert "staffel_bezug" in db_verbindung.spalten(db.con, "angebote")
st = {s["id"]: s for s in db.staffel_stufen(haupt)}
assert st[s2]["kennung"] == "S1" and not st[s3]["kennung"], "doppelte Kennung bleibt bei der ersten Stufe"
assert {i: {k: v for k, v in s.items() if k not in ("kennung", "geaendert")} for i, s in st.items()} == vorher
assert db.angebot(haupt)["staffel_bezug"] == {}
assert db.staffel_kennung_vergeben(s3) == "S9", "Zähler aus Kennungen und Einzelangeboten"
try:
    with db.con:
        db.con.execute("UPDATE staffel_stufen SET kennung='S1' WHERE id=?", (s4,))
    raise AssertionError("Index fehlt nach der Migration")
except AssertionError:
    raise
except Exception:  # noqa: BLE001
    pass
ok("Migration 112 -> 113: Spalte und Index neu, Doppel bereinigt, Stufen unverändert")
db.schliessen()
print("test_staffel_nummer OK")
