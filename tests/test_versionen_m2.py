"""Versionsnummern je Zeile für alle Fachtabellen (Desktop Next Generation M2.2, docs/project/M2_PLAN.md).

1. Jede Tabelle einer frischen Datenbank ist eingeordnet: versioniert (Datenbank.VERSION_TABELLEN oder Stammdaten
   ALLE_TABELLE) oder mit Grund in Datenbank.OHNE_VERSION – nie beides, kein veralteter Eintrag. Eine neue Tabelle
   lässt diesen Test scheitern, bis jemand entscheidet, ob sie eine Versionsnummer braucht.
2. Jede versionierte Tabelle hat eine Spalte id und (PostgreSQL) ihre Trigger zv_<Tabelle>_update/_delete.
3. Ablauf an einer der neu versionierten Tabellen (reklamationen): Anlegen = Version 0, jedes Ändern +1, Löschen
   entfernt den Eintrag; die optimistische Sperre (db.aendern mit version) erkennt eine fremde Änderung.
4. Serverbetrieb: ein Login ohne Strukturrecht legt fehlende Trigger nicht an (rl_ddl_schutz würde ablehnen),
   vorhandene bleiben.

Aufruf: python tests/test_versionen_m2.py   (PostgreSQL über werkzeuge/mit_pg.py oder ROHRLASER_PG_TEST)
"""
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import db_trigger, db_verbindung, reklamation  # noqa: E402
from rohrlaser.datenbank import ALLE_TABELLE, AenderungsKonflikt, Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


db = Datenbank(os.path.join(tempfile.mkdtemp(prefix="versionen_"), "t.db"))
pg = not db_verbindung.ist_sqlite(db.con)
alle = set(db_verbindung.tabellen(db.con))
versioniert = set(Datenbank.VERSION_TABELLEN) | set(ALLE_TABELLE)
ohne = set(Datenbank.OHNE_VERSION)

# ------------------------------------------------------------------ 1. jede Tabelle eingeordnet
assert not versioniert & ohne, f"versioniert UND ohne Version: {sorted(versioniert & ohne)}"
offen = sorted(alle - versioniert - ohne)
assert not offen, ("Tabellen ohne Einordnung (Datenbank.VERSION_TABELLEN oder OHNE_VERSION mit Grund): "
                   + ", ".join(offen))
veraltet = sorted(ohne - alle)
assert not veraltet, f"OHNE_VERSION nennt Tabellen, die es nicht gibt: {veraltet}"
assert set(Datenbank.OHNE_VERSION.values()) <= {Datenbank.PROTOKOLL, Datenbank.ZAEHLER, Datenbank.SCHLUESSEL,
                                                 Datenbank.EREIGNIS, Datenbank.ABLEITUNG}
ok(f"{len(alle)} Tabellen eingeordnet: {len(alle & versioniert)} mit Versionsnummer, {len(alle & ohne)} ohne "
   "(mit Grund)")


# ------------------------------------------------------------------ 2. Spalte id und Trigger
def spalten(t):
    if pg:
        return {r[0] for r in db.con.execute("SELECT column_name FROM information_schema.columns WHERE "
                                             "table_schema = current_schema() AND table_name = ?", (t,)).fetchall()}
    return {r[1] for r in db.con.execute(f'PRAGMA table_info("{t}")').fetchall()}


ohne_id = sorted(t for t in alle & versioniert if "id" not in spalten(t))
assert not ohne_id, f"versionierte Tabellen ohne Spalte id: {ohne_id}"
if pg:
    trigger = set(db_trigger.namen(db.con, "_update")) | set(db_trigger.namen(db.con, "_delete"))
    fehlt = sorted(t for t in alle & versioniert
                   if (f"zv_{t}_update", t) not in trigger or (f"zv_{t}_delete", t) not in trigger)
    assert not fehlt, f"Versions-Trigger fehlen: {fehlt}"
    ok("alle versionierten Tabellen haben eine Spalte id und ihre Versions-Trigger")
else:
    ok("alle versionierten Tabellen haben eine Spalte id (SQLite: Trigger je Verbindung)")

# ------------------------------------------------------------------ 3. Ablauf an reklamationen
aid = db.angebot_neu(dict(kunde="Versionsprobe"))
db.vorgang_setzen(aid, "Beauftragt")
werte = dict(fehlerart="Maß", menge=1, bemerkung="Probe")
rid = reklamation.speichern(db, aid, werte, wer="PR")
assert db.version("reklamationen", rid) == 0
reklamation.speichern(db, aid, dict(werte, menge=2), reklamation_id=rid, version=0)
reklamation.erledigen(db, rid)
assert db.version("reklamationen", rid) == 2, db.version("reklamationen", rid)
gelesen = db.version("reklamationen", rid)
reklamation.speichern(db, aid, dict(werte, kosten=10.0), reklamation_id=rid)     # ein Kollege speichert
try:
    reklamation.speichern(db, aid, dict(werte, kosten=20.0), reklamation_id=rid, version=gelesen)
    raise AssertionError("fremde Änderung nicht erkannt")
except AenderungsKonflikt:
    pass
r = next(x for x in reklamation.liste(db, aid) if x["id"] == rid)
assert r["kosten"] == 10.0, r                                     # die Eingabe des Kollegen bleibt
reklamation.loeschen(db, rid)
try:
    reklamation.speichern(db, aid, werte, reklamation_id=rid, version=gelesen + 1)
    raise AssertionError("gelöschte Reklamation nicht erkannt")
except AenderungsKonflikt as e:
    assert e.geloescht
assert rid not in db.versionen("reklamationen")
ok("reklamationen: Version zählt je Änderung, optimistische Sperre greift, Löschen räumt den Eintrag")

# ------------------------------------------------------------------ 4. ohne Strukturrecht keine neuen Trigger
if pg:
    db_trigger.loeschen(db.con, "zv_automatik_update", "automatik")
    db._darf_struktur_aendern = lambda: False
    db._stand_einrichten()
    assert not db_trigger.vorhanden(db.con, "zv_automatik_update", "automatik")
    assert db_trigger.vorhanden(db.con, "zv_reklamationen_update", "reklamationen")
    del db._darf_struktur_aendern
    db._stand_einrichten()
    assert db_trigger.vorhanden(db.con, "zv_automatik_update", "automatik")
    ok("ohne Strukturrecht: fehlender Trigger wird nicht angelegt, vorhandene bleiben; mit Recht nachgeholt")

db.schliessen() if hasattr(db, "schliessen") else None
print("Versionen M2.2 in Ordnung.")
