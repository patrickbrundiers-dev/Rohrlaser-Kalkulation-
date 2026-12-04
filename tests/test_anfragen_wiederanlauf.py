"""Paket 1a C-2026-001 (03.12.2026): Anlegen einer Anfrage-Akte ist absturzsicher (Befund F-1 der Voranalyse).
Vorher blieb nach einem Abbruch mitten im Anlegen ein Doppel-Schlüssel ohne Nummer stehen; dieselbe Mail wurde danach
nie mehr zur Akte. Geprüft für DbAblage (PostgreSQL, Serverbetrieb) und OrdnerAblage (gemeinsamer Ordner):

- W1 Datenbank: Abbruch vor dem Bestätigen (beim Kopieren, in der Transaktion) lässt nichts zurück; Wiederholung legt
  genau eine Akte an.
- W2 Datenbank: Abbruch nach dem Bestätigen (Umbenennen in den Aktenordner scheitert): Akte steht, Wiederholung liefert
  sie, eingang_aufraeumen bringt die Dateien nach.
- W3 Datenbank: Schlüssel ohne Nummer aus einer älteren Version: mit Akte sofort geheilt, ohne Akte erst „wird gerade
  angelegt“, nach VERWAIST_MIN neu angelegt.
- W4 Datenbank: 12 Plätze legen dieselbe Mail gleichzeitig an: genau eine Akte, alle bekommen dieselbe Nummer.
- W5 Ordner: Abbruch nach Nummer und Kopf im Vorbereitungsordner: junge Reservierung meldet „wird gerade angelegt“,
  eingang_aufraeumen stellt die Akte fertig, danach liefert die Wiederholung sie (ein Ereignis „eingegangen“).
- W6 Ordner: leere Reservierung (ältere Version) ohne Akte: jung = AblageFehler, älter als VERWAIST_MIN = übernommen
  und neu angelegt; Akte mit dem Schlüssel im Kopf heilt sofort.
- W7 Übernahme aus den Ordnern nimmt Reservierungen ohne Nummer nicht als Doppel-Schlüssel mit; aus_ordner überspringt
  eine gerade angelegte Anfrage, statt abzubrechen.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfragen_wiederanlauf.py
"""
import datetime
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from rohrlaser import anfragen  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_db as adb  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(t):
    print("OK    ", t)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
if db.con.art != "postgres":
    print("Übersprungen: keine PostgreSQL-Datenbank (Aufruf über werkzeuge/mit_pg.py)")
    sys.exit(0)
JETZT = datetime.datetime(2026, 12, 3, 8, 0)
KOPF = dict(quelle="outlook", betreff="Anfrage Halter", absender="einkauf@kunde.example", eingang=JETZT, kurz="x")


def datei(name, inhalt):
    p = tmp / "quelle" / name
    p.parent.mkdir(exist_ok=True)
    p.write_text(inhalt, encoding="utf-8")
    return p


STEP, PDF = datei("teil.step", "ISO-10303-21; A"), datei("zeichnung.pdf", "%PDF-1.4 x")


def fehler(f, text=""):
    try:
        f()
    except ak.AblageFehler as e:
        assert text in str(e), e
        return
    raise AssertionError("kein AblageFehler")


def altern(pfad, minuten):
    t = time.time() - minuten * 60
    os.utime(pfad, (t, t))


def eingang(abl):
    e = abl.wurzel / ak.EINGANG
    return sorted(p.name for p in e.iterdir()) if e.exists() else []


def zeilen(con, sql, *werte):
    return con.execute(sql, werte).fetchall()


def neue_db_ablage(name, kuerzel="PB", platz="P1", leeren=True):
    """Ablage auf eigener Verbindung; leeren: Tabellen vorher leeren (jedes Szenario beginnt bei A-2026-00001)."""
    con = db.con.zweite()
    adb.einrichten(con)
    for t in (adb.AKTEN, adb.EREIGNISSE, adb.SCHLUESSEL, adb.SPERREN) if leeren else ():
        with con:
            con.execute(f"DELETE FROM {t}")
    return adb.DbAblage(tmp / name, kuerzel, platz=platz, con=con)


# ------------------------------------------------------------------ W1 Datenbank: Abbruch vor dem Bestätigen
abl = neue_db_ablage("w1")
con = abl.con()
echt = ak.anhaenge_auspacken
ak.anhaenge_auspacken = lambda *a, **k: (_ for _ in ()).throw(OSError("Netz weg beim Kopieren"))
try:
    abl.anlegen(KOPF, [STEP, PDF], "mid-1", jetzt=JETZT)
    raise AssertionError("kein Fehler")
except OSError:
    pass
finally:
    ak.anhaenge_auspacken = echt
echt_einfuegen = abl._einfuegen
abl._einfuegen = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Server weg mitten in der Transaktion"))
try:
    abl.anlegen(KOPF, [STEP, PDF], "mid-1", jetzt=JETZT)
    raise AssertionError("kein Fehler")
except RuntimeError:
    pass
finally:
    abl._einfuegen = echt_einfuegen
assert zeilen(con, f"SELECT * FROM {adb.SCHLUESSEL}") == [] and zeilen(con, f"SELECT * FROM {adb.AKTEN}") == []
assert zeilen(con, f"SELECT * FROM {adb.SPERREN}") == [] and eingang(abl) == [], eingang(abl)
a, neu = abl.anlegen(KOPF, [STEP, PDF], "mid-1", jetzt=JETZT)
assert neu and a.nr == "A-2026-00001" and [d["name"] for d in a.dateien()] == ["teil.step", "zeichnung.pdf"]
assert all(d["pfad"].is_file() for d in a.dateien()) and (a.pfad / ak.KOPF).is_file()
assert [e["aktion"] for e in a.verlauf] == [ak.EINGEGANGEN] and eingang(abl) == []
assert zeilen(con, f"SELECT nr FROM {adb.SCHLUESSEL}") == [("A-2026-00001",)]
b, neu = abl.anlegen(KOPF, [STEP], "mid-1", jetzt=JETZT)
assert not neu and b.nr == a.nr
ok("W1 Datenbank: Abbruch beim Kopieren bzw. in der Transaktion lässt nichts zurück, Wiederholung legt genau eine "
   "Akte an")

# ------------------------------------------------------------------ W2 Datenbank: Abbruch nach dem Bestätigen
abl = neue_db_ablage("w2")
echt_fertig = abl._fertigstellen
abl._fertigstellen = lambda *a: (_ for _ in ()).throw(OSError("Virenscanner sperrt den Ordner"))
try:
    abl.anlegen(KOPF, [STEP, PDF], "mid-2", jetzt=JETZT)
    raise AssertionError("kein Fehler")
except OSError:
    pass
finally:
    abl._fertigstellen = echt_fertig
st = eingang(abl)
assert len(st) == 1
a, neu = abl.anlegen(KOPF, [STEP, PDF], "mid-2", jetzt=JETZT)       # Akte steht: kommt zurück, keine zweite
assert not neu and a.nr == "A-2026-00001" and not (a.pfad / ak.DATEIEN).exists() and eingang(abl) == st, (neu, a.nr, (a.pfad / ak.DATEIEN).exists(), eingang(abl), st)
assert abl.eingang_aufraeumen() == 0                                  # zu jung: Besitzer arbeitet vielleicht noch
altern(abl.wurzel / ak.EINGANG / st[0], ak.AUFRAEUMEN_MIN + 1)
assert abl.eingang_aufraeumen() == 1 and eingang(abl) == []
a = abl.neu_lesen(a)
assert all(d["pfad"].is_file() for d in a.dateien()) and (a.pfad / ak.KOPF).is_file()
assert [e["aktion"] for e in a.verlauf] == [ak.EINGEGANGEN] and len(abl.alle()) == 1
ok("W2 Datenbank: Abbruch nach dem Bestätigen: Akte steht, Wiederholung liefert sie, Aufräumen bringt die Dateien "
   "nach (jüngere Vorbereitungen bleiben)")

# W2b Datenbank: Verbindung reißt beim COMMIT ab, die Transaktion ist aber bestätigt (Codex #775, C-2026-003 F-1):
# der Vorbereitungsordner bleibt, sonst stünde die Akte ohne Anhänge da
abl = neue_db_ablage("w2b")


class NachCommitWeg:
    einmal = [True]

    def __init__(self, c):
        self.c = c

    def __getattr__(self, name):
        return getattr(self.c, name)

    def __enter__(self):
        return self.c.__enter__()

    def __exit__(self, *fehler):
        erg = self.c.__exit__(*fehler)
        if fehler[0] is None and self.einmal:
            self.einmal.pop()
            raise OSError("Verbindung nach dem COMMIT abgerissen")
        return erg


echt_con = abl.con
abl.con = lambda: NachCommitWeg(echt_con())
try:
    abl.anlegen(KOPF, [STEP, PDF], "mid-2b", jetzt=JETZT)
    raise AssertionError("kein Fehler")
except OSError:
    pass
finally:
    abl.con = echt_con
st = eingang(abl)
assert len(st) == 1, st
a, neu = abl.anlegen(KOPF, [STEP, PDF], "mid-2b", jetzt=JETZT)
assert not neu and a.nr == "A-2026-00001" and len(abl.alle()) == 1
altern(abl.wurzel / ak.EINGANG / st[0], ak.AUFRAEUMEN_MIN + 1)
assert abl.eingang_aufraeumen() == 1 and eingang(abl) == []
a = abl.neu_lesen(a)
assert [d["name"] for d in a.dateien()] == ["teil.step", "zeichnung.pdf"] and all(d["pfad"].is_file()
                                                                                  for d in a.dateien())
ok("W2b Datenbank: Verbindung reißt beim COMMIT ab, Akte ist bestätigt: Vorbereitung bleibt, Wiederholung liefert "
   "die Akte, Aufräumen bringt die Anhänge nach")

# ------------------------------------------------------------------ W3 Datenbank: Schlüssel ohne Nummer (ältere Version)
abl = neue_db_ablage("w3")
con = abl.con()
with con:
    con.execute(f"INSERT INTO {adb.SCHLUESSEL} (schluessel, nr) VALUES ('mid-3', '')")
fehler(lambda: abl.anlegen(KOPF, [STEP], "mid-3", jetzt=JETZT), "wird gerade angelegt")
assert eingang(abl) == [] and zeilen(con, f"SELECT * FROM {adb.AKTEN}") == []
abl._verwaist_seit["mid-3"] -= ak.VERWAIST_MIN * 60 + 1
a, neu = abl.anlegen(KOPF, [STEP], "mid-3", jetzt=JETZT)
assert neu and zeilen(con, f"SELECT nr FROM {adb.SCHLUESSEL} WHERE schluessel='mid-3'") == [(a.nr,)]
# Akte da (Kopf trägt den Schlüssel), Schlüssel aber noch leer: sofort geheilt
b, _ = abl.anlegen(KOPF, [PDF], "mid-3b", jetzt=JETZT)
with con:
    con.execute(f"UPDATE {adb.SCHLUESSEL} SET nr='' WHERE schluessel='mid-3b'")
c, neu = abl.anlegen(KOPF, [PDF], "mid-3b", jetzt=JETZT)
assert not neu and c.nr == b.nr and abl.schluessel_akte("mid-3b") == b.nr and len(abl.alle()) == 2
ok("W3 Datenbank: Schlüssel ohne Nummer aus älterer Version: mit Akte sofort geheilt, ohne Akte erst „wird gerade "
   "angelegt“, nach der Wartezeit neu angelegt")

# ------------------------------------------------------------------ W4 Datenbank: viele Plätze gleichzeitig
plaetze = [neue_db_ablage("w4", f"M{i:02d}", f"P{i}", leeren=i == 0) for i in range(12)]
erg, fehl = [], []
start = threading.Barrier(len(plaetze))


def los(p):
    try:
        start.wait()
        erg.append(p.anlegen(KOPF, [STEP, PDF], "mid-4", jetzt=JETZT))
    except Exception as e:      # noqa: BLE001
        fehl.append(e)


faeden = [threading.Thread(target=los, args=(p,)) for p in plaetze]
for f in faeden:
    f.start()
for f in faeden:
    f.join()
assert not fehl, fehl
assert len({a.nr for a, _n in erg}) == 1 and sum(n for _a, n in erg) == 1, erg
assert len(plaetze[0].alle()) == 1 and eingang(plaetze[0]) == []
ok("W4 Datenbank: 12 Plätze legen dieselbe Mail gleichzeitig an: genau eine Akte, alle bekommen dieselbe Nummer")

# ------------------------------------------------------------------ W5 Ordner: Abbruch nach Nummer und Kopf
abl = ak.OrdnerAblage(tmp / "w5", "PB", platz="P1")
abl._fertigstellen = lambda *a: (_ for _ in ()).throw(KeyboardInterrupt("Absturz"))
try:
    abl.anlegen(KOPF, [STEP, PDF], "mid-5", jetzt=JETZT)
    raise AssertionError("kein Absturz")
except KeyboardInterrupt:
    pass
del abl._fertigstellen
sdatei = abl.wurzel / ak.SCHLUESSEL / "mid-5.akte"
assert sdatei.read_text(encoding="utf-8").startswith("?") and abl.alle() == [] and abl.schluessel_akte("mid-5") is None
fehler(lambda: abl.anlegen(KOPF, [STEP, PDF], "mid-5", jetzt=JETZT), "wird gerade angelegt")
st = eingang(abl)
assert len(st) == 1
altern(abl.wurzel / ak.EINGANG / st[0], ak.AUFRAEUMEN_MIN + 1)
assert abl.eingang_aufraeumen() == 1 and eingang(abl) == []
a, neu = abl.anlegen(KOPF, [STEP, PDF], "mid-5", jetzt=JETZT)
assert not neu and a.nr == "A-2026-00001" and abl.schluessel_akte("mid-5") == a.nr
assert all(d["pfad"].is_file() for d in a.dateien()) and [e["aktion"] for e in a.verlauf] == [ak.EINGEGANGEN]
assert len(abl.alle()) == 1
ok("W5 Ordner: Abbruch nach Nummer und Kopf: junge Reservierung „wird gerade angelegt“, Aufräumen stellt die Akte "
   "fertig, danach genau eine Akte mit einem Eingangsereignis")

# ------------------------------------------------------------------ W6 Ordner: leere Reservierung (ältere Version)
abl = ak.OrdnerAblage(tmp / "w6", "PB", platz="P1")
sd = abl.wurzel / ak.SCHLUESSEL
sd.mkdir(parents=True)
(sd / "mid-6.akte").write_text("", encoding="utf-8")
fehler(lambda: abl.anlegen(KOPF, [STEP], "mid-6", jetzt=JETZT), "wird gerade angelegt")
altern(sd / "mid-6.akte", ak.VERWAIST_MIN + 1)
a, neu = abl.anlegen(KOPF, [STEP], "mid-6", jetzt=JETZT)
assert neu and abl.schluessel_akte("mid-6") == a.nr and eingang(abl) == []
assert len(list(sd.glob("mid-6.akte.verwaist-*"))) == 1        # nichts gelöscht, nur beiseitegelegt
b, _ = abl.anlegen(KOPF, [PDF], "mid-6b", jetzt=JETZT)
(sd / "mid-6b.akte").write_text("", encoding="utf-8")        # Absturz der älteren Version nach dem Kopf
c, neu = abl.anlegen(KOPF, [PDF], "mid-6b", jetzt=JETZT)
assert not neu and c.nr == b.nr and abl.schluessel_akte("mid-6b") == b.nr and len(abl.alle()) == 2
ok("W6 Ordner: leere Reservierung ohne Akte: jung „wird gerade angelegt“, verwaist übernommen und neu angelegt; "
   "mit Akte sofort geheilt")

# ------------------------------------------------------------------ W7 Übernahme und Anfrage-Ordner
quelle = tmp / "w7"
o = ak.OrdnerAblage(quelle, "PB")
a, _ = o.anlegen(KOPF, [STEP], "mid-7", jetzt=JETZT)
(quelle / ak.SCHLUESSEL / "mid-7x.akte").write_text("?abc|PB|P1|2026-12-03T08:00:00", encoding="utf-8")
con7 = db.con.zweite()
adb.einrichten(con7)
for t in (adb.AKTEN, adb.EREIGNISSE, adb.SCHLUESSEL, adb.SPERREN):
    with con7:
        con7.execute(f"DELETE FROM {t}")
bericht = adb.uebernehmen_aus_ordner(con7, quelle, "PB")
assert bericht["abweichend"] == [] and bericht["schluessel"] == 1, bericht
assert zeilen(con7, f"SELECT schluessel, nr FROM {adb.SCHLUESSEL}") == [("mid-7", a.nr)]


belegt = ak.OrdnerAblage(tmp / "w7b", "PB")
belegt.anlegen = lambda *a, **k: (_ for _ in ()).throw(ak.AblageFehler("wird gerade angelegt"))
assert ak.aus_ordner(belegt, [anfragen.Anfrage("teil", None, [STEP])]) == {}
ok("W7 Übernahme aus den Ordnern nimmt nur Schlüssel mit Nummer; Anfrage-Ordner überspringt eine gerade angelegte "
   "Anfrage statt abzubrechen")
print("Alle Prüfungen bestanden.")
