"""Prüft die Anfrage-Akten in PostgreSQL (Serverbetrieb, anfragen_db.py, Patrick 02.12.2026 „Nur Serverbetrieb:
PostgreSQL“):
- Vertrag: OrdnerAblage und DbAblage ergeben für denselben Ablauf denselben Stand (Status, Bearbeiter, Verlauf,
  Dateien, Doppel-Schlüssel, Fehler).
- 25 Arbeitsplätze übernehmen dieselbe Anfrage gleichzeitig: genau einer gewinnt, die anderen erfahren den Gewinner.
- Übernahme aus den Ordnern: vollständig, geprüft, wiederholbar ohne Doppel, Ordner unverändert; Nummern laufen weiter.
- Rückweg: neue Ereignisse aus der Datenbank landen in den Ordnern, die Ordner-Ablage liest denselben Stand.
- Liste: nur geänderte Akten werden gelesen; Zeiten für 1.000 Akten.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfragen_db_0212.py
"""
import datetime
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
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
T0 = datetime.datetime(2026, 12, 2, 8, 0)


def t(minuten):
    return T0 + datetime.timedelta(minutes=minuten)


def datei(name, inhalt):
    p = tmp / "quelle" / name
    p.parent.mkdir(exist_ok=True)
    p.write_text(inhalt, encoding="utf-8")
    return p


step, pdf, nachtrag = datei("teil.step", "ISO-10303-21; A"), datei("zeichnung.pdf", "%PDF-1.4 x"), \
    datei("teil_rev_b.step", "ISO-10303-21; B")


def ablauf(abl, abl2):
    """Gleicher Ablauf auf beiden Ablagen (abl2: zweiter Mitarbeiter KM auf derselben Ablage)."""
    a, neu = abl.anlegen(dict(quelle="ordner", betreff="Anfrage Rahmen", absender="einkauf@kunde.example",
                              eingang=t(0), kurz="Bitte um Angebot"), [step, pdf], "schl-1", jetzt=t(0))
    assert neu and a.nr == "A-2026-00001", a
    b, neu2 = abl.anlegen(dict(quelle="ordner", betreff="nochmal"), [step], "schl-1", jetzt=t(1))
    assert not neu2 and b.nr == a.nr                         # Doppel-Schlüssel: dieselbe Akte
    abl.zuweisen(a, "KM", jetzt=t(2))
    abl.prioritaet(a, "hoch", jetzt=t(3))
    a = abl.uebernehmen(a, jetzt=t(4))
    try:
        abl2.uebernehmen(abl2.lesen(a.nr), jetzt=t(5))
        raise AssertionError("zweite Übernahme")
    except ak.SchonUebernommen as e:
        assert e.kuerzel == "PB", e.kuerzel
    abl.notiz(a, "Material klären", jetzt=t(6))
    abl.rueckfrage(a, "Welche Güte?", fehlt=["werkstoff"], jetzt=t(7))
    abl2.dateien_dazu(abl2.lesen(a.nr), [nachtrag], antwort=True, jetzt=t(8))
    abl.mail_vorbereitet(abl.neu_lesen(a), "2026-00900", "einkauf@kunde.example", "uebergeben", "k1", jetzt=t(9))
    abl.angebot_versendet(abl.neu_lesen(a), "2026-00900", "einkauf@kunde.example", kennung="k1", wie="von Hand",
                          jetzt=t(10))
    a = abl.wieder_oeffnen(abl.neu_lesen(a), jetzt=t(11))
    a = abl2.zurueckgeben(abl2.lesen(a.nr), jetzt=t(12))
    a = abl2.uebernehmen(abl2.lesen(a.nr), jetzt=t(13))     # neue Generation: jetzt darf KM
    abl.loeschen(abl.neu_lesen(a), "doppelt", jetzt=t(14))
    abl.wiederherstellen(abl.neu_lesen(a), jetzt=t(15))
    c, _ = abl.anlegen(dict(quelle="outlook", betreff="Zweite"), [pdf], "schl-2", jetzt=t(20))
    abl.aussortieren(c, "Werbung", jetzt=t(21))
    try:
        abl.erledigen(abl.neu_lesen(c))
        raise AssertionError("erledigen aus Erledigt")
    except ak.AblageFehler:
        pass
    return [abl.neu_lesen(x) for x in abl.alle()]


def vergleich(akte):
    s = dict(akte.stand)
    return (akte.nr, json.dumps(s, sort_keys=True, default=str), [d["name"] for d in akte.dateien()],
            sorted((e["aktion"], e.get("kuerzel"), e.get("zeit")) for e in akte.verlauf),
            {k: v for k, v in akte.kopf.items() if k not in ("angelegt", "eingang_id")})   # eingang_id: je Versuch neu


# ------------------------------------------------------------------ D1 Vertrag Ordner = Datenbank
ordner = ak.OrdnerAblage(tmp / "ordner", "PB", platz="P1")
ordner2 = ak.OrdnerAblage(tmp / "ordner", "KM", platz="P2")
con1, con2 = db.con.zweite(), db.con.zweite()
adb.einrichten(con1)
dba = adb.DbAblage(tmp / "dbakten", "PB", platz="P1", con=con1)
dba2 = adb.DbAblage(tmp / "dbakten", "KM", platz="P2", con=con2)
erg_o, erg_d = ablauf(ordner, ordner2), ablauf(dba, dba2)
assert len(erg_o) == len(erg_d) == 2
for x, y in zip(erg_o, erg_d):
    vx, vy = vergleich(x), vergleich(y)
    assert vx == vy, (vx, vy)
assert erg_d[0].status == ak.BEARBEITUNG and erg_d[0].bearbeiter == "KM" and erg_d[1].aussortiert == "Werbung"
assert (dba.ordner(erg_d[0].nr) / ak.DATEIEN / "teil.step").is_file()           # Dateien im Aktenordner
assert not list(dba.ordner(erg_d[0].nr).glob("verlauf_*.jsonl"))                 # Verlauf nur in der Datenbank
assert dba.schluessel_akte("schl-2") == erg_d[1].nr and not dba.schluessel_setzen("schl-2", "x")
ok("D1 Vertrag: Ordner- und Datenbank-Ablage ergeben denselben Stand, Verlauf, Dateien, Doppel-Schutz und Fehler")

# ------------------------------------------------------------------ D2 25 Plätze gleichzeitig
z, _ = dba.anlegen(dict(quelle="ordner", betreff="Wettlauf"), [step], "wettlauf", jetzt=t(30))
plaetze = [adb.DbAblage(tmp / "dbakten", f"M{i:02d}", platz=f"P{i}", con=db.con.zweite()) for i in range(25)]
start = threading.Barrier(25)
gewonnen, verloren = [], []


def versuch(abl):
    a = abl.lesen(z.nr)
    start.wait()
    try:
        abl.uebernehmen(a)
        gewonnen.append(abl.kuerzel)
    except ak.SchonUebernommen as e:
        verloren.append(e.kuerzel)


faeden = [threading.Thread(target=versuch, args=(p,)) for p in plaetze]
for f in faeden:
    f.start()
for f in faeden:
    f.join()
z = dba.neu_lesen(z)
assert len(gewonnen) == 1 and len(verloren) == 24 and set(verloren) == set(gewonnen), (gewonnen, verloren)
assert z.bearbeiter == gewonnen[0] and sum(e["aktion"] == ak.UEBERNOMMEN for e in z.verlauf) == 1
for p in plaetze:
    p.con().close()
ok(f"D2 25 Plätze übernehmen gleichzeitig: genau einer gewinnt ({gewonnen[0]}), 24 erfahren ihn, ein Ereignis")

# ------------------------------------------------------------------ D3 Übernahme aus den Ordnern
quelle = ak.OrdnerAblage(tmp / "alt", "PB", platz="P1")
q2 = ak.OrdnerAblage(tmp / "alt", "KM", platz="P2")
ablauf(quelle, q2)
for i in range(3, 13):
    a, _ = quelle.anlegen(dict(quelle="ordner", betreff=f"Alt {i}"), [datei(f"a{i}.step", f"S{i}")], f"alt-{i}",
                          jetzt=t(40 + i))
    if i % 2:
        quelle.uebernehmen(a, jetzt=t(60 + i))


def stempel(w):
    return {str(p.relative_to(w)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(w).rglob("*"))
            if p.is_file()}


vorher = stempel(tmp / "alt")
con3 = db.con.zweite()


def leeren():
    for tab in (adb.AKTEN, adb.EREIGNISSE, adb.SCHLUESSEL, adb.SPERREN, adb.INFO):
        with con3:
            con3.execute(f"DELETE FROM {tab}")


leeren()                    # eine Datenbank gehört zu genau einer Ablage (D1/D2 nutzten dieselben Tabellen)
b1 = adb.uebernehmen_aus_ordner(con3, tmp / "alt")
assert b1["akten"] == 12 and b1["ereignisse"] > 30 and b1["schluessel"] == 12 and not b1["fehler"], b1
assert b1["abweichend"] == [], b1
b2 = adb.uebernehmen_aus_ordner(con3, tmp / "alt")
assert b2["ereignisse"] == 0 and b2["schluessel"] == 0 and b2["abweichend"] == [], b2       # wiederholbar
assert stempel(tmp / "alt") == vorher                                                       # Ordner unverändert
neu_db = adb.DbAblage(tmp / "alt", "PB", platz="P1", con=con3)
ordner_akten = {a.nr: a for a in ak.OrdnerAblage(tmp / "alt", "X").alle()}
for a in neu_db.alle():
    assert vergleich(a)[:4] == vergleich(ordner_akten[a.nr])[:4], a.nr
try:
    neu_db.uebernehmen(neu_db.lesen("A-2026-00003"))       # in den Ordnern schon übernommen: Sperre mit übernommen
    raise AssertionError("doppelt übernommen")
except ak.SchonUebernommen:
    pass
x, neu = neu_db.anlegen(dict(quelle="ordner", betreff="Nach der Übernahme"), [step], "nach-1", jetzt=t(90))
assert neu and x.nr == "A-2026-00013", x.nr
assert neu_db.anlegen(dict(quelle="ordner"), [step], "alt-5", jetzt=t(91))[1] is False     # alter Doppel-Schlüssel
ok("D3 Übernahme: 12 Akten geprüft (Stand gleich), Wiederholung ohne Doppel, Ordner unverändert, Sperren und "
   "Doppel-Schlüssel übernommen, Nummern laufen weiter")

kaputt = tmp / "kaputt" / "2026"                        # Review 03.12.: Akte ohne lesbare kopf.json bricht ab
(kaputt / "A-2026-00001").mkdir(parents=True)          # leer (abgebrochene Nummernvergabe): nur Hinweis
(kaputt / "A-2026-00002").mkdir()
(kaputt / "A-2026-00002" / "mail.msg").write_bytes(b"x")    # Akte mit Dateien, kopf.json fehlt: nicht umschalten
b3 = adb.uebernehmen_aus_ordner(con3, tmp / "kaputt")
assert b3["abweichend"] == ["A-2026-00002"] and len(b3["fehler"]) == 2, b3
ok("D3b Übernahme: Akte mit Dateien ohne lesbare kopf.json zählt als abweichend (kein Umschalten), leerer Ordner "
   "nur als Hinweis")

# ------------------------------------------------------------------ D4 Rückweg
neu_db.notiz(neu_db.lesen("A-2026-00004"), "nach der Übernahme", jetzt=t(95))
r = adb.zurueck_in_ordner(con3, tmp / "alt")
assert r["akten"] == 13 and r["ereignisse"] >= 2, r
zurueck = {a.nr: a for a in ak.OrdnerAblage(tmp / "alt", "X").alle()}
for a in adb.DbAblage(tmp / "alt", "PB", con=con3).alle():
    assert vergleich(a)[:4] == vergleich(zurueck[a.nr])[:4], a.nr
assert adb.zurueck_in_ordner(con3, tmp / "alt")["ereignisse"] == 0                  # wiederholbar
assert adb.info(con3, "ablage") == adb.ORDNER
ok("D4 Rückweg: Ereignisse und neue Akten aus der Datenbank in die Ordner, Ordner-Ablage liest denselben Stand")

# ------------------------------------------------------------------ D5 Programm: einmalige Übernahme
leeren()
abl = adb.ablage(db, tmp / "alt", "PB", "P1")
assert isinstance(abl, adb.DbAblage) and adb.info(con3, "ablage") == adb.DATENBANK and len(abl.alle()) == 13
assert adb.ablage(db, tmp / "alt", "PB", "P1") is abl
assert json.loads(adb.info(con3, "uebernahme_bericht"))["akten"] == 13
adb.info_setzen(con3, "ablage", adb.ORDNER)
adb._ABLAGEN.clear()
assert adb.ablage(db, tmp / "alt", "PB", "P1") is None                  # nach dem Rückweg: Ordner
ok("D5 Erster Start: Übernahme einmal mit Bericht, danach Datenbank-Ablage; nach dem Rückweg wieder Ordner")

# ------------------------------------------------------------------ D6 Liste: nur Geändertes lesen, Zeiten
leeren()
gross_o = ak.OrdnerAblage(tmp / "gross_o", "PB")
gross_d = adb.DbAblage(tmp / "gross_d", "PB", con=db.con.zweite())
for abl_ in (gross_o, gross_d):
    for i in range(1000):
        a, _ = abl_.anlegen(dict(quelle="ordner", betreff=f"G{i}"), [], f"g{i}", jetzt=t(100))
        if i % 3 == 0:
            abl_.notiz(a, "x", jetzt=t(101))
gelesen = []
_laden = gross_d._laden
gross_d._laden = lambda n: (gelesen.append(len(list(n))), _laden(n))[1]
gross_d._cache.clear()
zeiten = {}
for name, abl_ in (("Ordner", ak.OrdnerAblage(tmp / "gross_o", "PB")), ("Datenbank", gross_d)):
    s = time.perf_counter()
    assert len(abl_.alle()) == 1000
    kalt = time.perf_counter() - s
    s = time.perf_counter()
    abl_.alle()
    zeiten[name] = (kalt, time.perf_counter() - s)
assert gelesen == [1000], gelesen
anderer = adb.DbAblage(tmp / "gross_d", "KM", con=db.con.zweite())     # ein anderer Platz ändert eine Akte
anderer.notiz(anderer.lesen("A-2026-00500"), "geändert")
gelesen.clear()
gross_d.alle()
assert gelesen == [1], gelesen
ok("D6 Liste: wiederholtes Lesen liest nur geänderte Akten; 1.000 Akten kalt/wiederholt: "
   + ", ".join(f"{n} {k * 1000:.0f}/{w * 1000:.0f} ms" for n, (k, w) in zeiten.items())
   + " (lokale Platte; im Netz kostet jeder Ordnerzugriff einen Netzweg, die Datenbank eine Abfrage)")
print("Alle Prüfungen bestanden.")
