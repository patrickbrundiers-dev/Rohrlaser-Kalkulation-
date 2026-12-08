"""Paket 2a C-2026-001 (03.12.2026): Übergabe Anfrage → Angebot idempotent (Befunde F-3 und F-4 der Voranalyse).
Vorher legten Doppelklick oder zwei Plätze zwei Angebote an, ein Abbruch nach dem Anlegen hinterließ ein Angebot ohne
Verweis in der Anfrage (Fehler still verschluckt), und gleichzeitiges Verknüpfen konnte einen Eintrag in
zusatz.anfrage_akte verlieren.

- U1 Reservierung (Ordner und Datenbank): zwei Plätze, genau einer übergibt, der andere bekommt UebergabeLaeuft mit
  Kürzel und Platz; nach dem Abschluss ist ein weiteres Angebot (neue Kennung) erlaubt.
- U2 12 Plätze gleichzeitig (Ordner und Datenbank): genau einer gewinnt.
- U3 Frist abgelaufen: genau ein Platz übernimmt (Vergleichen und setzen), dieselbe Kennung, Wiederanlauf; der alte
  Halter kann danach nichts mehr abschließen. Eigener Absturz (gleiches Kürzel und gleicher Platz) sofort übernehmbar.
- U4 F-4: zwei Verbindungen ergänzen gleichzeitig zusatz.anfrage_akte eines Angebots: nichts geht verloren.
- U5 Programm (Seite Anfragen, Kalkulieren): Angebot trägt uebergabe_id ab dem Anlegen; Abbruch zwischen Anlegen und
  Verknüpfen bzw. mitten im Import: der nächste Klick verknüpft das vorhandene Angebot statt ein zweites anzulegen;
  ein anderer Platz übergibt gerade: kein Angebot, Meldung; danach weiteres Angebot möglich.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_anfragen_uebergabe.py
"""
import datetime
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

import mail_testdateien  # noqa: E402
from rohrlaser import anfragen  # noqa: E402
from rohrlaser import anfragen_akten as ak  # noqa: E402
from rohrlaser import anfragen_db as adb  # noqa: E402
from rohrlaser.angebot_fenster import AngebotSeite  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK    ", t)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
if db.con.art != "postgres":
    print("Übersprungen: keine PostgreSQL-Datenbank (Aufruf über werkzeuge/mit_pg.py)")
    sys.exit(0)
JETZT = datetime.datetime(2026, 12, 3, 8, 0)
KOPF = dict(quelle="outlook", betreff="Anfrage Halter", absender="einkauf@kunde.example", eingang=JETZT, kurz="x")
STEP = tmp / "quelle" / "teil.step"
STEP.parent.mkdir()
STEP.write_text("ISO-10303-21; A", encoding="utf-8")


def db_ablage(name, kuerzel, platz):
    con = db.con.zweite()
    adb.einrichten(con)
    return adb.DbAblage(tmp / name, kuerzel, platz=platz, con=con)


def ablagen(name):
    """Je Betriebsart zwei Plätze auf denselben Akten: (Art, Platz 1, Platz 2, Fabrik für weitere Plätze)."""
    w = tmp / name
    with db.con.zweite() as con:
        adb.einrichten(con)
        for t in (adb.AKTEN, adb.EREIGNISSE, adb.SCHLUESSEL, adb.SPERREN):
            con.execute(f"DELETE FROM {t}")
    return [("Ordner", ak.OrdnerAblage(w / "o", "PB", platz="P1"), ak.OrdnerAblage(w / "o", "MK", platz="P2"),
             lambda i: ak.OrdnerAblage(w / "o", f"K{i}", platz=f"P{i}")),
            ("Datenbank", db_ablage(f"{name}/d", "PB", "P1"), db_ablage(f"{name}/d", "MK", "P2"),
             lambda i: db_ablage(f"{name}/d", f"K{i}", f"P{i}"))]


def fehler(f, art=ak.AblageFehler):
    try:
        f()
    except art as e:
        return e
    raise AssertionError(f"kein {art.__name__}")


# ------------------------------------------------------------------ U1 zwei Plätze
for art, p1, p2, _ in ablagen("u1"):
    a, _ = p1.anlegen(KOPF, [STEP], "mid-u1", jetzt=JETZT)
    u = p1.uebergabe_beginnen(a, jetzt=JETZT)
    assert u["zustand"] == ak.LAEUFT and not u.get("wiederanlauf") and len(u["id"]) == 32
    e = fehler(lambda: p2.uebergabe_beginnen(p2.neu_lesen(a), jetzt=JETZT), ak.UebergabeLaeuft)
    assert e.kuerzel == "PB" and e.platz == "P1" and "PB (P1)" in str(e) and "03.12.2026 08:00" in str(e), str(e)
    e = fehler(lambda: p1.uebergabe_beginnen(a, jetzt=JETZT), ak.UebergabeLaeuft)       # Doppelklick am selben Platz
    assert p1.uebergabe_ende(a, u, nummer="2026-00001")
    assert p2.uebergabe(p2.neu_lesen(a))["zustand"] == ak.FERTIG and p2.uebergabe(a)["nummer"] == "2026-00001"
    u2 = p2.uebergabe_beginnen(p2.neu_lesen(a), jetzt=JETZT)          # weiteres Angebot: neue Kennung
    assert u2["id"] != u["id"] and u2["kuerzel"] == "MK" and not u2.get("wiederanlauf")
    assert p2.uebergabe_ende(a, u2, abgebrochen=True) and p1.uebergabe(a)["zustand"] == ak.ABGEBROCHEN
    ok(f"U1 {art}: genau ein Platz übergibt, der andere (und der Doppelklick) bekommt „wird gerade übergeben“ "
       "mit Kürzel/Platz; danach weiteres Angebot mit neuer Kennung")

# ------------------------------------------------------------------ U2 12 Plätze gleichzeitig
for art, p1, _p2, platz in ablagen("u2"):
    a, _ = p1.anlegen(KOPF, [STEP], "mid-u2", jetzt=JETZT)
    plaetze = [platz(i) for i in range(12)]
    start, erg = threading.Barrier(12), {}

    def los(i):
        start.wait()
        try:
            erg[i] = plaetze[i].uebergabe_beginnen(plaetze[i].neu_lesen(a), jetzt=JETZT)["id"]
        except ak.UebergabeLaeuft as e:
            erg[i] = e
    fs = [threading.Thread(target=los, args=(i,)) for i in range(12)]
    [f.start() for f in fs]
    [f.join() for f in fs]
    gewinner = [i for i, w in erg.items() if isinstance(w, str)]
    assert len(erg) == 12 and len(gewinner) == 1, erg
    assert p1.uebergabe(a)["kuerzel"] == f"K{gewinner[0]}"
    assert all(isinstance(w, ak.UebergabeLaeuft) and w.kuerzel == f"K{gewinner[0]}" for i, w in erg.items()
               if i not in gewinner)
    ok(f"U2 {art}: 12 Plätze gleichzeitig, genau einer gewinnt, alle anderen nennen ihn")

# ------------------------------------------------------------------ U3 Frist abgelaufen / eigener Absturz
SPAETER = JETZT + datetime.timedelta(minutes=ak.UEBERGABE_FRIST_MIN + 1)
for art, p1, p2, platz in ablagen("u3"):
    a, _ = p1.anlegen(KOPF, [STEP], "mid-u3", jetzt=JETZT)
    u = p1.uebergabe_beginnen(a, jetzt=JETZT)
    fehler(lambda: p2.uebergabe_beginnen(a, jetzt=JETZT + datetime.timedelta(minutes=5)), ak.UebergabeLaeuft)
    plaetze = [platz(i) for i in range(8)]
    start, erg = threading.Barrier(8), {}

    def los(i):
        start.wait()
        try:
            erg[i] = plaetze[i].uebergabe_beginnen(plaetze[i].neu_lesen(a), jetzt=SPAETER)
        except ak.AblageFehler as e:
            erg[i] = e
    fs = [threading.Thread(target=los, args=(i,)) for i in range(8)]
    [f.start() for f in fs]
    [f.join() for f in fs]
    neu = [w for w in erg.values() if isinstance(w, dict)]
    assert len(neu) == 1 and neu[0]["id"] == u["id"] and neu[0]["wiederanlauf"], erg
    assert not p1.uebergabe_ende(a, u, nummer="2026-00009"), "alter Halter darf nach der Übernahme nicht abschließen"
    assert p1.uebergabe(a)["zustand"] == ak.LAEUFT and p1.uebergabe(a)["kuerzel"] == neu[0]["kuerzel"]
    # eigener Absturz: gleiches Kürzel, gleicher Platz, neues Programm (Kennung nicht mehr in diesem Prozess)
    b, _ = p1.anlegen(KOPF, [STEP], "mid-u3b", jetzt=JETZT)
    ub = p1.uebergabe_beginnen(b, jetzt=JETZT)
    p1.uebergabe_loslassen(ub)
    wieder = p1.uebergabe_beginnen(b, jetzt=JETZT + datetime.timedelta(minutes=1))
    assert wieder["id"] == ub["id"] and wieder["wiederanlauf"]
    fehler(lambda: p2.uebergabe_beginnen(b, jetzt=JETZT + datetime.timedelta(minutes=2)), ak.UebergabeLaeuft)
    # Verlängern (Codex #779): langer Dialog hält die Übergabe; nach Übernahme durch andere kein Verlängern mehr
    c, _ = p1.anlegen(KOPF, [STEP], "mid-u3c", jetzt=JETZT)
    uc = p1.uebergabe_beginnen(c, jetzt=JETZT)
    assert p1.uebergabe_verlaengern(c, uc, jetzt=JETZT + datetime.timedelta(minutes=25))
    fehler(lambda: p2.uebergabe_beginnen(c, jetzt=SPAETER), ak.UebergabeLaeuft)
    weg = p2.uebergabe_beginnen(c, jetzt=SPAETER + datetime.timedelta(minutes=30))
    assert weg["wiederanlauf"] and not p1.uebergabe_verlaengern(c, uc, jetzt=SPAETER + datetime.timedelta(minutes=31))
    assert p1.uebergabe(c)["kuerzel"] == "MK" and not p1.uebergabe_ende(c, uc, nummer="2026-00010")
    ok(f"U3 {art}: Frist abgelaufen, von 8 Plätzen übernimmt genau einer mit derselben Kennung, der alte Halter "
       "schließt nichts mehr ab; eigener Absturz sofort übernehmbar, für andere Plätze weiter gesperrt")

# ------------------------------------------------------------------ U4 F-4 zusatz ohne verlorene Einträge
i = db.angebot_neu(dict(kunde="Probe F-4", zusatz=dict(uebergabe_id="abc", anfrage_akte="A-2026-00001")))
assert db.zusatz(i) == dict(uebergabe_id="abc", anfrage_akte="A-2026-00001")
assert ak.angebot_zur_uebergabe(db, "abc") == i and ak.angebot_zur_uebergabe(db, "abd") is None
dbs = [Datenbank(tmp / "rohrlaser.db") for _ in range(2)]
start = threading.Barrier(2)


def ergaenzen(k):
    start.wait()
    for n in range(10):
        ak.anfrage_akte_ergaenzen(dbs[k], i, f"A-2026-{k + 1}{n:04d}")
        dbs[k].zusatz_setzen(i, f"platz_{k}_{n}", n)      # anderer Eintrag gleichzeitig
fs = [threading.Thread(target=ergaenzen, args=(k,)) for k in range(2)]
[f.start() for f in fs]
[f.join() for f in fs]
z = db.zusatz(i)
assert len(ak.akten_zum_angebot(db, i)) == 21 and z["uebergabe_id"] == "abc", z
assert all(z.get(f"platz_{k}_{n}") == n for k in range(2) for n in range(10)), z
ak.anfrage_akte_ergaenzen(db, i, "A-2026-00001")
assert len(ak.akten_zum_angebot(db, i)) == 21
ok("U4 zwei Plätze ergänzen gleichzeitig zusatz eines Angebots (anfrage_akte und andere Einträge): nichts verloren, "
   "keine Nummer doppelt")

# ------------------------------------------------------------------ U5 Programm: Kalkulieren
app = QApplication.instance() or QApplication([])
pdb = Datenbank(tmp / "prog" / "rohrlaser.db")
pdb.einstellung_setzen("benutzer_kuerzel", "PB")
pdb.einstellung_setzen("ablageordner", str(tmp / "Ablage"))
eing = tmp / "Eingang"
eing.mkdir()
alt = (datetime.datetime.now() - datetime.timedelta(minutes=10)).timestamp()
for n, name in enumerate(("Winkel", "Halter", "Rahmen")):
    m = eing / f"Anfrage {name}.eml"
    m.write_bytes(mail_testdateien.eml(f"Anfrage {name}", f"Bitte 5 Stück {name} anbieten.", "Erika Beispiel",
                                       "erika@beispiel-bau.example", datetime.datetime(2026, 11, 12, 15, n),
                                       [(f"{name.lower()}.step", b"ISO-10303-21; " + name.encode())]))
    os.utime(m, (alt, alt))
pdb.einstellung_setzen(anfragen.EINSTELLUNG, str(eing))
fenster = Hauptfenster(pdb, tmp / "prog", stumm=True)
seite = fenster.anfragen_seite
fenster.start.anfragen.neu_laden(erzwingen=True)
seite.neu_laden()
assert seite.tabelle.rowCount() == 3, seite.tabelle.rowCount()
nr = {a.betreff: a.nr for a in seite.akten}
meldungen = []
echt_meldung = fenster.meldung
fenster.meldung = lambda text, fehler=False, *a, **k: (meldungen.append((text, fehler)), echt_meldung(text, fehler))
importe = []


def step_importieren(self, dateien=None, *a, **kw):
    importe.append(dateien)
    return {}


AngebotSeite.step_importieren = step_importieren


def angebote_zu(nummer):
    return [x["id"] for x in pdb.angebote() if nummer in ak.akten_zum_angebot(pdb, x["id"])]


# a) normal
seite.waehlen(nr["Anfrage Winkel"])
s = seite.kalkulieren(kundennr="10417")
a = seite.akte(nr["Anfrage Winkel"])
assert s is not None and a.stand["angebote"] == [s.kopf["nummer"]]
assert pdb.zusatz(s.id, "uebergabe_id") == seite.ablage().uebergabe(a)["id"]
assert pdb.zusatz(s.id, "anfrage_akte") == a.nr and seite.ablage().uebergabe(a)["zustand"] == ak.FERTIG
assert seite.ablage().uebergabe(a)["nummer"] == s.kopf["nummer"]
assert pdb.zusatz(s.id, ak.UEBERGABE_VOLLSTAENDIG) is True
ok("U5a Kalkulieren: Angebot trägt die Übergabe-Kennung ab dem Anlegen, beide Richtungen verknüpft, Übergabe fertig")

# b) Abbruch zwischen Anlegen und Verknüpfen (Netz weg): kein zweites Angebot beim nächsten Klick
seite.waehlen(nr["Anfrage Halter"])
echt_verbinden, karte = ak.angebot_mit_akte_verbinden, fenster.start.anfragen
ak.angebot_mit_akte_verbinden = lambda *x, **k: (_ for _ in ()).throw(OSError("Server weg beim Verknüpfen"))
karte._akten_verknuepfen = lambda *x, **k: []           # auch der Weg über die Karte erreicht den Server nicht
vorher = len(pdb.angebote())
try:
    s = seite.kalkulieren(kundennr="10417")
finally:
    ak.angebot_mit_akte_verbinden = echt_verbinden
    del karte._akten_verknuepfen
assert s is not None and len(pdb.angebote()) == vorher + 1
assert meldungen[-1][1] and "noch einmal" in meldungen[-1][0], meldungen[-1]
a = seite.akte(nr["Anfrage Halter"])
assert not a.stand["angebote"] and seite.ablage().uebergabe(a)["zustand"] == ak.LAEUFT
s2 = seite.kalkulieren(kundennr="10417")
a = seite.akte(nr["Anfrage Halter"])
assert len(pdb.angebote()) == vorher + 1 and s2 is not None and s2.id == s.id, (len(pdb.angebote()), vorher)
assert a.stand["angebote"] == [s.kopf["nummer"]] and angebote_zu(a.nr) == [s.id]
assert "fortgesetzt" in meldungen[-1][0] and seite.ablage().uebergabe(a)["zustand"] == ak.FERTIG, meldungen[-3:]
ok("U5b Abbruch zwischen Anlegen und Verknüpfen: Meldung statt still verschluckt; nächster Klick verknüpft das "
   "vorhandene Angebot, kein zweites")

# c) Absturz mitten im Import (nach dem Anlegen des Angebots)
seite.waehlen(nr["Anfrage Rahmen"])


def absturz(self, dateien=None, *a, **kw):
    raise RuntimeError("Absturz mitten im Import")


AngebotSeite.step_importieren = absturz
vorher = len(pdb.angebote())
try:
    seite.kalkulieren(kundennr="10417")
    raise AssertionError("kein Absturz")
except RuntimeError:
    pass
AngebotSeite.step_importieren = step_importieren
a = seite.akte(nr["Anfrage Rahmen"])
assert len(pdb.angebote()) == vorher + 1 and seite.ablage().uebergabe(a)["zustand"] == ak.LAEUFT
s = seite.kalkulieren(kundennr="10417")
a = seite.akte(nr["Anfrage Rahmen"])
assert len(pdb.angebote()) == vorher + 1 and a.stand["angebote"] == [s.kopf["nummer"]]
assert meldungen[-1][1] and "Import wurde nicht fertig" in meldungen[-1][0], meldungen[-1]
assert not pdb.zusatz(s.id, ak.UEBERGABE_VOLLSTAENDIG)
ok("U5c Absturz mitten im Import: Wiederanlauf am selben Platz findet das angelegte Angebot über die Kennung, "
   "verknüpft es und meldet den unvollständigen Import (nicht still als fertig)")

# d) anderer Platz übergibt gerade: kein Angebot; danach weiteres Angebot erlaubt
anderer = ak.OrdnerAblage(seite.ablage().wurzel, "MK", platz="BUERO2")
fremd = anderer.uebergabe_beginnen(anderer.neu_lesen(a))
vorher = len(pdb.angebote())
assert seite.kalkulieren(kundennr="10417") is None and len(pdb.angebote()) == vorher
assert meldungen[-1][1] and "MK (BUERO2)" in meldungen[-1][0], meldungen[-1]
anderer.uebergabe_ende(a, fremd, abgebrochen=True)
s3 = seite.kalkulieren(kundennr="10417")
a = seite.akte(nr["Anfrage Rahmen"])
assert s3 is not None and len(pdb.angebote()) == vorher + 1 and len(a.stand["angebote"]) == 2
assert json.loads(json.dumps(pdb.zusatz(s3.id)))["anfrage_akte"] == a.nr
ok("U5d anderer Platz übergibt gerade: kein Angebot, Meldung mit Kürzel und Platz; danach weiteres Angebot "
   "(Variante) zur selben Anfrage erlaubt")

# e) langer Prüfdialog (Codex #779): die Frist wird verlängert; übernimmt trotzdem ein anderer, gibt es eine Meldung
import time  # noqa: E402
seite.UEBERGABE_TAKT_S = 0.2
fristen = []


def langsam(zusatz):
    u = seite.ablage().uebergabe(seite.akte(a.nr))
    fristen.append((u["frist_bis"], u.get("verlaengert", 0)))
    ende = time.monotonic() + 1.5
    while time.monotonic() < ende:
        app.processEvents()
        time.sleep(0.02)
    u = seite.ablage().uebergabe(seite.akte(a.nr))
    fristen.append((u["frist_bis"], u.get("verlaengert", 0)))
    i = pdb.angebot_neu(dict(kunde="Langer Dialog", kundennr="10417", zusatz=zusatz))
    return i, None


erg = seite.angebot_uebergeben(seite.akte(a.nr), langsam)
assert erg and fristen[1][0] > fristen[0][0] and fristen[1][1] >= 3, fristen
assert seite.ablage().uebergabe(seite.akte(a.nr))["zustand"] == ak.FERTIG
uebernommen = []


def uebernimmt_anderer(zusatz):
    spaeter = datetime.datetime.now() + datetime.timedelta(minutes=ak.UEBERGABE_FRIST_MIN + 1)
    uebernommen.append(anderer.uebergabe_beginnen(anderer.neu_lesen(a), jetzt=spaeter))
    return pdb.angebot_neu(dict(kunde="Übernommen", kundennr="10417", zusatz=zusatz)), None


seite.UEBERGABE_TAKT_S = 600
erg = seite.angebot_uebergeben(seite.akte(a.nr), uebernimmt_anderer)
assert erg and meldungen[-1][1] and "inzwischen MK (BUERO2)" in meldungen[-1][0], meldungen[-1]
assert seite.ablage().uebergabe(seite.akte(a.nr))["kuerzel"] == "MK"
ok("U5e langer Prüfdialog: Übergabe-Frist wird verlängert; übernimmt ein anderer Platz trotzdem, meldet es das "
   "statt still abzuschließen")
print("Alle Tests bestanden.")
