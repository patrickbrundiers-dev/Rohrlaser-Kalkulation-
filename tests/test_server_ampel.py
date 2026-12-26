"""Serverbetrieb robuster, Paket S5 (Patrick 25.12.2026): Server-Ampel und Windows-Ereignisprotokoll.

Prüft ohne Server:
- Ampelstufen: grün ohne Befund; gelb bei Sicherung über 26 h, Platte unter 10 %, Zertifikat unter 90 Tagen,
  WAL-Archiv hängt, Dienst still; rot bei Server weg, Platte unter 5 %, Sicherung über 48 h oder keiner;
  die schlimmste Stufe zählt; bei knapper Platte steht dabei, was Platz belegt;
- Melder (Server-Dienst): jede Warnung genau einmal ins Ereignisprotokoll (eigene Nummern 410-441, rot = ERROR,
  gelb = WARNING), Wechsel gelb -> rot neu, „behoben“ (400) wenn weg; Dienst-Runde misst belegt nur bei knapper
  Platte und schreibt nichts nach außen;
- belegt(): misst Sicherungen, WAL-Archiv, Ablage, Protokolle, löscht nichts;
- Statusleiste: Mitarbeiter sehen Farbe und einen Satz, Verwalter zusätzlich die Befunde (Tooltip, Klick); Server weg
  -> rot, wieder da -> zuletzt gelesene Ampel (Puls mit echtem Server: test_server_puls).

Aufruf: python tests/test_server_ampel.py
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))

from rohrlaser import server_ampel as sa  # noqa: E402


def ok(text):
    print("OK     " + text)


JETZT = datetime.datetime(2026, 12, 25, 12, 0)
GB = 1024 ** 3


def info(stunden=10, probe="ok"):
    gut = (JETZT - datetime.timedelta(hours=stunden)).isoformat(timespec="seconds")
    return dict(sicherung_zeit=gut, sicherung_gut=gut, sicherung_probe=probe)


def dienst(**w):
    d = dict(alter_s=5, platte_frei=50 * GB, platte_gesamt=100 * GB,
             zertifikate=dict(server_tage=700, ca_tage=3000, fehler=[], warnungen=[]), wal=dict(warnen=False))
    d.update(w)
    return d


# ---------------------------------------------------------------- Stufen
a = sa.stufe(dienst(), info(), jetzt=JETZT)
assert a["farbe"] == sa.GRUEN and not a["punkte"] and a["satz"] == sa.SATZ[sa.GRUEN], a
ok("ohne Befund grün, ein Satz")

faelle = [
    ("Sicherung 27 h", dienst(), info(27), sa.GELB, "sicherung"),
    ("Sicherung 49 h", dienst(), info(49), sa.ROT, "sicherung"),
    ("keine Sicherung", dienst(), {}, sa.ROT, "sicherung"),
    ("Probe misslungen", dienst(), info(3, probe="FEHLER"), sa.GELB, "sicherung"),
    ("Platte 9 %", dienst(platte_frei=9 * GB), info(), sa.GELB, "platte"),
    ("Platte 4 %", dienst(platte_frei=4 * GB), info(), sa.ROT, "platte"),
    ("Zertifikat 60 Tage", dienst(zertifikate=dict(server_tage=60, ca_tage=3000, fehler=[])), info(), sa.GELB,
     "zertifikat"),
    ("Zertifikat fehlerhaft", dienst(zertifikate=dict(server_tage=700, fehler=["Kette kaputt"])), info(), sa.GELB,
     "zertifikat"),
    ("WAL hängt", dienst(wal=dict(warnen=True, text="hängt seit 20 min")), info(), sa.GELB, "wal"),
    ("Dienst still", dienst(alter_s=600), info(), sa.GELB, "dienst"),
]
for name, d, i, farbe, art in faelle:
    a = sa.stufe(d, i, jetzt=JETZT)
    assert a["farbe"] == farbe, (name, a)
    assert [p["art"] for p in a["punkte"]] == [art], (name, a["punkte"])
    assert all(p["loesung"] for p in a["punkte"]), name
ok("Stufen: " + ", ".join(f"{n} {f}" for n, _, _, f, _ in faelle))

a = sa.stufe(dienst(platte_frei=8 * GB, wal=dict(warnen=True, text="x")), info(50), jetzt=JETZT)
assert a["farbe"] == sa.ROT and len(a["punkte"]) == 3, a
assert sa.einzelheiten(a).startswith("● ROT: "), sa.einzelheiten(a)
ok("schlimmste Stufe zählt, Einzelheiten rot zuerst mit Lösung")

a = sa.stufe(None, None, verbunden=False)
assert a["farbe"] == sa.ROT and a["satz"] == sa.SATZ_WEG
ok("Server weg -> rot")

a = sa.stufe(dienst(platte_frei=7 * GB, belegt={"Sicherungen": 40 * GB, "WAL-Archiv": 12 * GB, "Ablage": 0}),
             info(), jetzt=JETZT)
t = a["punkte"][0]["text"]
assert "Belegt: Sicherungen 40,0 GB, WAL-Archiv 12,0 GB." in t and "Ablage" not in t, t
assert "löscht nichts" in a["punkte"][0]["loesung"]
ok("knappe Platte nennt, was belegt (größtes zuerst), nichts wird gelöscht")

# ---------------------------------------------------------------- Melder
geschrieben = []
m = sa.Melder(lambda text, typ, nummer: geschrieben.append((nummer, typ)))
m.melden(sa.punkte(dienst(platte_frei=9 * GB), info(), JETZT))
m.melden(sa.punkte(dienst(platte_frei=9 * GB), info(), JETZT))
assert geschrieben == [(410, "WARNING")], geschrieben
m.melden(sa.punkte(dienst(platte_frei=4 * GB, wal=dict(warnen=True, text="x")), info(), JETZT))
assert geschrieben[1:] == [(411, "ERROR"), (440, "WARNING")], geschrieben
m.melden(sa.punkte(dienst(), info(), JETZT))
assert geschrieben[3:] == [(400, "INFORMATION"), (400, "INFORMATION")], geschrieben
m.melden(sa.punkte(dienst(alter_s=900), info(), JETZT))      # „Dienst still“ meldet der Dienst nicht über sich
assert len(geschrieben) == 5
assert all(1 <= n <= 1000 for n, _ in geschrieben)
ok("Ereignisprotokoll: einmal je Befund, gelb->rot neu, behoben, Nummern 1-1000")

# ---------------------------------------------------------------- belegt / Dienst-Runde
from rohrlaser import server_dienst as sd  # noqa: E402
from rohrlaser import server_sicherung as ss  # noqa: E402
from rohrlaser import server_wal  # noqa: E402


class Server:
    def __init__(self, ordner):
        self.daten = Path(ordner)
        self.pg = self.daten / "pg"


with tempfile.TemporaryDirectory() as tmp:
    s = Server(tmp)
    for pfad, n in ((ss.ordner(s) / "a.db", 3000), (server_wal.ordner(s) / "000000010000000000000001", 2000),
                    (s.daten / "Ablage" / "x" / "y.pdf", 500), (s.pg / sd.LOG_ORDNER / "p.log", 100),
                    (s.daten / "pg_server.log", 50)):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(b"x" * n)
    b = sa.belegt(s)
    assert b == {"Sicherungen": 3000, "WAL-Archiv": 2000, "Ablage": 500, "Protokolle": 150}, b
    assert (ss.ordner(s) / "a.db").is_file()
    ok("belegt: Sicherungen, WAL-Archiv, Ablage, Protokolle gemessen, nichts gelöscht")

    w = sd.Waechter.__new__(sd.Waechter)
    w.server, w.ausgabe = s, lambda t: None
    assert w.belegt(dict(platte_frei=50, platte_gesamt=100)) is None
    assert w.belegt(dict(platte_frei=5, platte_gesamt=100))["Sicherungen"] == 3000
    ok("Dienst misst Belegung nur bei knapper Platte")

    class Con:
        def execute(self, sql, werte=()):
            class R:
                def fetchall(self_):
                    # Die Dienst-Runde rechnet mit der echten Uhr (nicht JETZT): Sicherung 30 h vor jetzt
                    gut = (datetime.datetime.now() - datetime.timedelta(hours=30)).isoformat(timespec="seconds")
                    return list(dict(sicherung_zeit=gut, sicherung_gut=gut, sicherung_probe="ok").items())
            return R()
    w.melder = sa.Melder(lambda text, typ, nummer: geschrieben.append((nummer, typ)))
    vorher = len(geschrieben)
    w.ampel_melden(Con(), dienst())
    assert geschrieben[vorher:] == [(420, "WARNING")], geschrieben[vorher:]
    ok("Dienst-Runde meldet Sicherung über 26 h als Ereignis 420")

# ---------------------------------------------------------------- Statusleiste
from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

from rohrlaser import bausteine, server_dialog  # noqa: E402

app = QApplication.instance() or QApplication([])


class Srv:
    verwalter = False


class Db:
    server = Srv()


class Fenster(QMainWindow):
    stumm = True
    db = Db()


f = Fenster()
gelb = sa.stufe(dienst(), info(30), jetzt=JETZT)
server_dialog.ampel_zeigen(f, gelb)
k = f.ampel_knopf
assert k.text() == "● Server" and k.toolTip() == sa.SATZ[sa.GELB], k.toolTip()
assert k.palette().buttonText().color().name().upper() == "#B35C00" and k.property("ampel") == "gelb"
gezeigt = []
bausteine_alt = bausteine.mitteilen
bausteine.mitteilen = lambda e, titel, text: gezeigt.append(text)
try:
    server_dialog.ampel_einzelheiten(f)
    assert "Verwalter" in gezeigt[-1] and "Lösung" not in gezeigt[-1], gezeigt
    ok("Mitarbeiter: Farbe und ein Satz, keine Einzelheiten")
    Srv.verwalter = True
    server_dialog.ampel_zeigen(f, gelb)
    assert "30 Stunden alt" in k.toolTip() and "Klick" in k.toolTip(), k.toolTip()
    server_dialog.ampel_einzelheiten(f)
    assert "Lösung:" in gezeigt[-1], gezeigt
    ok("Verwalter: Befunde im Tooltip, Klick zeigt Lösung")
finally:
    bausteine.mitteilen = bausteine_alt

server_dialog.ampel_zeigen(f, None)
assert k.property("ampel") == "rot" and sa.SATZ_WEG in k.toolTip()
server_dialog.ampel_wieder_da(f)
assert k.property("ampel") == "gelb"
ok("Server weg -> rot, wieder da -> zuletzt gelesene Ampel")

print("Alle Prüfungen der Server-Ampel bestanden.")
