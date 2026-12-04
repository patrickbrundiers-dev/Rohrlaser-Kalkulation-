"""Paket 2b C-2026-001 (03.12.2026): zwei Aufträge aus einem Angebot (Befunde F-2 und F-7 der Voranalyse).

- M1 Betriebsart B (PostgreSQL je PC + gemeinsamer Ordner): zwei Plätze übernehmen dasselbe Angebot je in einen
  eigenen Auftrag. Beim Einlesen der Kollegen-Ereignisse bricht nichts ab; beide Plätze kommen zum selben Ergebnis:
  der frühere Auftrag behält das Angebot, der andere zeigt einen Konflikt (auch bei gleicher Sekunde, in beiden
  Lesereihenfolgen).
- M2 Altfall: Ereignisse schon gespeichert, Sicht unvollständig (Stand einer älteren Version nach dem Abbruch):
  das nächste Einlesen baut die Sicht auch ohne neue Ereignisse vollständig auf.
- M3 Änderung des Kollegen an einer Position seines Konflikt-Auftrags ändert nicht die Position im Gewinner
  (gleiche Positions-uid aus demselben Angebot).
- M4 Serverbetrieb (eine Datenbank): zwei Plätze übernehmen gleichzeitig: genau ein Auftrag, der andere bekommt die
  Fachmeldung „… in den Auftrag … übernommen“ mit Sprungziel statt eines Datenbankfehlers.
- M5 Programm: ein Kollege übernimmt, während das Übernahme-Fenster offen ist: Meldung und Sprung zu seinem Auftrag.

Aufruf: python werkzeuge/mit_pg.py -- python tests/test_auftrag_mehrplatz.py
"""
import os
import sys
import tempfile
import threading
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import auftraege as au  # noqa: E402
from rohrlaser import auftraege_seite  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK    ", t)


tmp = Path(tempfile.mkdtemp())
probe = Datenbank(tmp / "probe" / "rohrlaser.db")
if probe.con.art != "postgres":
    print("Übersprungen: keine PostgreSQL-Datenbank (Aufruf über werkzeuge/mit_pg.py)")
    sys.exit(0)
N = [0]


def platz(name, kuerzel):
    d = Datenbank(tmp / name / "rohrlaser.db")
    d.einstellung_setzen("benutzer_kuerzel", kuerzel)
    return d


def angebot_auf_beiden(d1, d2, mit_positionen=False):
    """Dasselbe Angebot auf zwei Plätzen (gleiche uid, gleiche Positions-uids wie nach dem Abgleich)."""
    N[0] += 1
    ids = []
    for d in (d1, d2):
        i = d.angebot_neu(dict(nummer=f"2026-90{N[0]:03d}", kunde="Becker GmbH", kundennr="10023"))
        for n in range(2 if mit_positionen else 0):
            d.position_neu(i, dict(pos=n + 1, artikel=f"BG-{n}", bezeichnung=f"Teil {n}", profil_id="RR 42,4x2,0",
                                   werkstoff_id="S235-10219", laenge=1000, stueck=10, schneidweg=300, einstiche=2))
        ids.append(i)
    uid = au.angebot_uid(d1, ids[0])
    with d2.con:
        d2.con.execute("UPDATE angebote SET uid=? WHERE id=?", (uid, ids[1]))
        for (p1,), (p2,) in zip(d1.con.execute("SELECT uid FROM positionen WHERE angebot_id=? ORDER BY pos",
                                               (ids[0],)).fetchall(),
                                d2.con.execute("SELECT id FROM positionen WHERE angebot_id=? ORDER BY pos",
                                               (ids[1],)).fetchall()):
            d2.con.execute("UPDATE positionen SET uid=? WHERE id=?", (p1, p2))
    return ids


def fremde(d):
    out = []
    for e in au.ereignisse(d):
        e = dict(e)
        e["daten"] = au._json(e["daten"]) if isinstance(e["daten"], (dict, list)) else e["daten"]
        out.append(e)
    return out


def sicht(d, angebot_id):
    """(Aufträge in der Sicht, Halter des Angebots, Konflikte)."""
    n = d.con.execute("SELECT COUNT(*) FROM auftrag_kopf").fetchone()[0]
    return n, au.von_angebot(d, angebot_id), sorted((k["auftrag"], k["gewinner"]) for k in au.konflikte(d))


# ------------------------------------------------------------------ M1 Betriebsart B
for gleich in (False, True):
    for reihenfolge in ("1 zuerst", "2 zuerst"):
        d1, d2 = platz(f"m1{gleich}{reihenfolge[0]}a", "PB"), platz(f"m1{gleich}{reihenfolge[0]}b", "MK")
        a, b = angebot_auf_beiden(d1, d2)
        echt = au._jetzt
        try:                            # Platz 2 fünf Sekunden später bzw. in derselben Sekunde
            au._jetzt = lambda: "2026-12-03T10:00:00"
            u1 = au.uebernehmen(d1, [a])
            au._jetzt = lambda: "2026-12-03T10:00:00" if gleich else "2026-12-03T10:00:05"
            u2 = au.uebernehmen(d2, [b])
        finally:
            au._jetzt = echt
        e1, e2 = fremde(d1), fremde(d2)
        paare = [(d1, e2), (d2, e1)] if reihenfolge == "1 zuerst" else [(d2, e1), (d1, e2)]
        for d, e in paare:
            assert au.ereignisse_einlesen(d, e) == 2
        s1, s2 = sicht(d1, a), sicht(d2, b)
        gewinner = u1 if gleich is False else min(u1, u2)
        verlierer = u2 if gewinner == u1 else u1
        assert s1 == s2 == (2, gewinner, [(verlierer, gewinner)]), (s1, s2, u1, u2)
        assert au.ereignisse_einlesen(d1, e2) == 0 and sicht(d1, a) == s1
        k = au.konflikte(d1, verlierer)[0]
        assert k["angebot_nummer"] == d1.angebot(a)["nummer"] and k["gewinner_nummer"] == au.nummer(d1, gewinner)
        assert not au.auftrag(d1, verlierer)["angebote"] and len(au.auftrag(d1, gewinner)["angebote"]) == 1
        ok(f"M1 gemeinsamer Ordner ({'gleiche Sekunde' if gleich else 'nacheinander'}, Platz {reihenfolge}): kein "
           "Abbruch, beide Plätze: früherer Auftrag behält das Angebot, der andere zeigt den Konflikt")

# ------------------------------------------------------------------ M2 Altfall: Sicht unvollständig
d1, d2 = platz("m2a", "PB"), platz("m2b", "MK")
a, b = angebot_auf_beiden(d1, d2)
echt = au._jetzt
try:                                    # feste Zeiten: in derselben Sekunde entschiede die uid, nicht u1 (CI rot)
    au._jetzt = lambda: "2026-12-03T09:00:00"
    u1 = au.uebernehmen(d1, [a])
    au._jetzt = lambda: "2026-12-03T09:00:05"
    u2 = au.uebernehmen(d2, [b])
finally:
    au._jetzt = echt
with d1.con:                            # wie die ältere Version nach dem Abbruch: Ereignisse da, Sicht nicht
    for e in fremde(d2):
        d1.con.execute(f"INSERT INTO auftrag_ereignisse ({', '.join(au._FELDER)}, pruef) VALUES "
                       f"({', '.join('?' * (len(au._FELDER) + 1))})", [e.get(n) for n in au._FELDER] + [e["pruef"]])
assert sicht(d1, a)[0] == 1
au.konflikte_ungemeldet(d1)                # Konflikte aus M1 (dieselbe Datenbank) sind damit gemeldet
assert not [x for x in au.konflikte_ungemeldet(d1) if x["auftrag"] == u2]
assert au.ereignisse_einlesen(d1, fremde(d2)) == 0 and sicht(d1, a) == (2, u1, [(u2, u1)])
gemeldet = au.konflikte_ungemeldet(d1)      # Codex #780: Konflikt trotz 0 neuer Ereignisse beim Abgleich melden
assert [(x["auftrag"], x["gewinner"]) for x in gemeldet] == [(u2, u1)] and not au.konflikte_ungemeldet(d1)
ok("M2 Altfall (Ereignisse gespeichert, Sicht unvollständig): nächstes Einlesen baut die Sicht vollständig auf, "
   "der Konflikt wird beim Abgleich einmal gemeldet, auch ohne neue Ereignisse")

# ------------------------------------------------------------------ M3 Positionsänderung des Verlierers
d1, d2 = platz("m3a", "PB"), platz("m3b", "MK")
a, b = angebot_auf_beiden(d1, d2, mit_positionen=True)
echt = au._jetzt
try:
    au._jetzt = lambda: "2026-12-03T10:00:00"
    u1 = au.uebernehmen(d1, [a])
    au._jetzt = lambda: "2026-12-03T10:00:05"
    u2 = au.uebernehmen(d2, [b])
finally:
    au._jetzt = echt
pos = au.auftrag(d2, u2)["positionen"][0]
assert au.aendern(d2, u2, "menge", "999", position=pos["uid"])
au.ereignisse_einlesen(d1, fremde(d2))
au.ereignisse_einlesen(d2, fremde(d1))
for d in (d1, d2):
    g = au.auftrag(d, u1)
    assert [p["uid"] for p in g["positionen"]] == [p["uid"] for p in au.auftrag(d1, u1)["positionen"]]
    assert all(p.get("menge") != 999 for p in g["positionen"]), g["positionen"]
    assert not au.auftrag(d, u2)["positionen"] and au.konflikte(d, u2)
ok("M3 Änderung im Konflikt-Auftrag an einer Position desselben Angebots ändert den Gewinner nicht")

# ------------------------------------------------------------------ M4 Serverbetrieb, gleichzeitig
server = platz("m4", "PB")
zweiter = Datenbank(tmp / "m4" / "rohrlaser.db")
zweiter.einstellung_setzen("benutzer_kuerzel", "MK")
roh = 0
for runde in range(6):
    i = server.angebot_neu(dict(nummer=f"2026-95{runde:03d}", kunde="Becker GmbH", kundennr="10023"))
    start, erg = threading.Barrier(2), {}

    def los(k, d):
        start.wait()
        try:
            erg[k] = au.uebernehmen(d, [i])
        except au.AuftragFehler as e:
            erg[k] = e
        except Exception as e:          # noqa: BLE001 – vorher: roher Datenbankfehler (F-7)
            erg[k] = ("roh", e)
    fs = [threading.Thread(target=los, args=(k, d)) for k, d in enumerate((server, zweiter))]
    [f.start() for f in fs]
    [f.join() for f in fs]
    assert not any(isinstance(w, tuple) for w in erg.values()), erg
    uids = {w for w in erg.values() if isinstance(w, str)}
    halter = au.von_angebot(server, i)
    assert halter and uids <= {halter}, (erg, halter)
    for w in erg.values():
        if isinstance(w, au.AuftragFehler):
            assert w.auftrag == halter and au.nummer(server, halter) in str(w), str(w)
    assert server.con.execute("SELECT COUNT(*) FROM auftrag_angebote x JOIN angebote a ON a.uid=x.angebot "
                              "WHERE a.id=?", (i,)).fetchone()[0] == 1
ok("M4 Serverbetrieb: zwei Plätze gleichzeitig (6 Runden), genau ein Auftrag; der andere bekommt die Fachmeldung "
   "mit Sprungziel, nie einen rohen Datenbankfehler")

# ------------------------------------------------------------------ M5 Programm: Kollege war schneller
app = QApplication.instance() or QApplication([])
pdb = platz("m5", "PB")
kollege = Datenbank(tmp / "m5" / "rohrlaser.db")
kollege.einstellung_setzen("benutzer_kuerzel", "MK")
f = Hauptfenster(pdb, tmp / "m5", stumm=True)
i = pdb.angebot_neu(dict(nummer="2026-96001", kunde="Becker GmbH", kundennr="10023"))
meldungen, gezeigt = [], []
f.meldung = lambda text, fehler=False, *x, **k: meldungen.append((text, fehler))
f.auftrag_zeigen = gezeigt.append
fremd = {}


def dialog(d):
    fremd["uid"] = au.uebernehmen(kollege, [i])         # während das Fenster offen ist
    return True


uid = auftraege_seite.uebernehmen_mit_dialog(f, [i], dialog=dialog)
assert uid == fremd["uid"] and gezeigt == [fremd["uid"]], (uid, gezeigt)
assert meldungen and meldungen[-1][1] and au.nummer(pdb, uid) in meldungen[-1][0], meldungen
assert pdb.con.execute("SELECT COUNT(*) FROM auftrag_kopf").fetchone()[0] == 1
ok("M5 Programm: Kollege übernimmt, während das Fenster offen ist: Meldung und Sprung zu seinem Auftrag, kein "
   "zweiter Auftrag")
print("Alle Tests bestanden.")
