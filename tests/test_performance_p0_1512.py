"""Performance-Plan 15.12.2026, Paket P0 (Messbarkeit): nur Messpunkte und Rechenprobe, keine Rechnung geändert.

Geprüft ohne Bildschirm:
- Abschnitte in Hintergrund-Fäden landen als „Messung Hintergrund <Name> N s | Abschnitte: …“ im tempo.log
  (bisher fehlten sie ganz: Optimieren ab 150 Teilen, Maschinenvergleich, Staffeln), kurze Läufe nicht;
- tempo.weiter/notieren (Schleifen mit vielen Ausgängen) und die Startschritte (start_marke/start_schritte),
  Hauptfenster._start_messen schreibt die Schritte in die Messung Programmstart;
- Optimieren im Hintergrund-Faden nennt seine Schritte je Abmessung und rechnet bitgleich wie im Vordergrund;
- Rechenprobe: ohne Kundenname, Passwort-Einstellungen auf der Vorgabe, Selbstprüfung bitgleich, nachgerechnet
  (rechenprobe.eingaben) gleicher Fingerabdruck wie die Eingaben des Programms, im Support-Paket als
  rechenprobe.json, werkzeuge/rechenprobe.py rechnet sie aus dem ZIP nach (gleicher Fingerabdruck);
- tempo.auswerten zeigt die längsten Hintergrund-Läufe mit Abschnitten.
Aufruf (PostgreSQL): python werkzeuge/mit_pg.py -- python tests/test_performance_p0_1512.py
"""
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import testangebote_gross  # noqa: E402
from rohrlaser import rechenprobe, rechnen, support, tempo  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


class Sammler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.zeilen = []

    def emit(self, r):
        self.zeilen.append(r.getMessage())


tmp = Path(tempfile.mkdtemp())
sammler = Sammler()
tempo._log.handlers = [sammler]
tempo._log.setLevel(logging.INFO)

# ------------------------------------------------------------------ Hintergrund-Abschnitte
def hinten(dauer_innen, name="Test"):
    def lauf():
        with tempo.abschnitt(name):
            with tempo.abschnitt("Schritt A"):
                time.sleep(dauer_innen)
            uhr = None
            for x in ("B1", "B2"):
                uhr = tempo.weiter(uhr, f"Schritt {x}")
                time.sleep(dauer_innen)
            tempo.weiter(uhr, None)
    t = threading.Thread(target=lauf)
    t.start()
    t.join()


alt = tempo.HINTERGRUND_MIN_S
tempo.HINTERGRUND_MIN_S = 0.3
hinten(0.25)
zeile = [z for z in sammler.zeilen if z.startswith("Messung Hintergrund Test")]
assert len(zeile) == 1, sammler.zeilen
assert "Abschnitte: " in zeile[0] and "Schritt A 0." in zeile[0] and "Schritt B1" in zeile[0] and "Schritt B2" in zeile[0], zeile
assert getattr(tempo._faden, "liste", None) is None
ok(f"Hintergrund-Faden: {zeile[0]}")
sammler.zeilen.clear()
hinten(0.01)
assert not sammler.zeilen, sammler.zeilen
ok("kurzer Hintergrund-Lauf schreibt nichts")
tempo.HINTERGRUND_MIN_S = alt

tempo._abschnitte.clear()
tempo.notieren("Vorne", 0.3)
tempo.notieren("zu kurz", 0.01)
u = tempo.weiter(None, "Vorne 2")
time.sleep(0.25)
tempo.weiter(u, None)
assert [n for n, _ in tempo._abschnitte] == ["Vorne", "Vorne 2"], tempo._abschnitte
tempo._abschnitte.clear()
ok("notieren/weiter im Oberflächen-Ablauf")

tempo.start_marke("Eins", neu=True)
time.sleep(0.15)
tempo.start_marke("Zwei")
time.sleep(0.12)
tempo.start_marke("Eins")
time.sleep(0.05)
schritte = dict(tempo.start_schritte())
assert schritte["Eins"] >= 0.19 and schritte["Zwei"] >= 0.11, schritte
assert list(schritte)[-2:] == ["Eins", "Zwei"] and not tempo._start_marken
ok(f"Startschritte zusammengezählt: {schritte}")

# ------------------------------------------------------------------ Optimieren im Hintergrund, bitgleich
db = Datenbank(tmp / "p0.db")
aid = testangebote_gross.anlegen(db, "M", staffeln=False)
kopf, pos = db.angebot(aid), db.positionen(aid)
k, tab, einst = db.kontext(), db.tabellen(), db.einstellungen()
k, tab = rechnen.preisbasis_anwenden(kopf, k, tab)
einst = rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab, einst))
vorne = rechnen.optimieren(kopf, pos, k, tab, einst)
sammler.zeilen.clear()
tempo.HINTERGRUND_MIN_S = 0.0
ende = {}
t = threading.Thread(target=lambda: ende.update(erg=rechnen.optimieren(kopf, pos, k, tab, einst)))
t.start()
t.join()
tempo.HINTERGRUND_MIN_S = alt
assert rechenprobe.fingerabdruck(ende["erg"]) == rechenprobe.fingerabdruck(vorne)
zeile = [z for z in sammler.zeilen if z.startswith("Messung Hintergrund Optimieren")]
assert len(zeile) == 1, sammler.zeilen
ok(f"Optimieren im Hintergrund bitgleich, Zeile: {zeile[0][:160]} …")

# ------------------------------------------------------------------ Rechenprobe
db.ergebnis_speichern(aid, vorne)
db.einstellung_setzen("passwort", "geheim123")
kopf = db.angebot(aid)
probe = rechenprobe.erstellen(db, aid)
roh = rechenprobe.text(probe)
assert "Leistungstest M" not in roh and probe["kopf"]["kunde"] == rechenprobe.KUNDE_ERSATZ
assert "geheim123" not in roh
assert probe["pruefung"]["bitgleich"] is True, probe["pruefung"]
ok(f"Rechenprobe ohne Kundenname, Selbstprüfung bitgleich ({len(roh) // 1024} KB, ersetzt {probe['ersetzt']})")
e = rechenprobe.eingaben(rechenprobe.laden(roh))
k2, tab2 = rechnen.preisbasis_anwenden(kopf, db.kontext(), db.tabellen())
einst2 = rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab2, db.einstellungen()))
direkt = rechenprobe.fingerabdruck(rechnen.optimieren(kopf, pos, k2, tab2, einst2, frueher=kopf["ergebnis"]))
nach = rechenprobe.fingerabdruck(rechnen.optimieren(e["kopf"], e["positionen"], e["k"], e["nesting_tabellen"],
                                                    e["einst"], frueher=e["frueher"]))
assert nach == direkt, (nach, direkt)
ok(f"nachgerechnetes Optimieren gleicher Fingerabdruck {nach}")

paket = support.erstellen(db, ziel_ordner=tmp / "Support", protokoll_ordner=tmp / "Protokoll", system=[],
                          angebot_id=aid, rechenprobe=probe)
with zipfile.ZipFile(paket["pfad"]) as z:
    assert "rechenprobe.json" in z.namelist()
    roh_angebot = z.read("angebot.json").decode("utf-8")     # Codex-Befund: auch angebot.json ohne Kundenname
    assert "Leistungstest M" not in roh_angebot and rechenprobe.KUNDE_ERSATZ in roh_angebot
assert "Rechenprobe des Angebots" in support.text(paket)
assert rechenprobe.laden(paket["pfad"])["nummer"] == kopf["nummer"]
ok("Support-Paket enthält rechenprobe.json, laden() liest sie aus dem ZIP")

aus = tmp / "lauf.json"
r = subprocess.run([sys.executable, str(HIER.parent / "werkzeuge" / "rechenprobe.py"), "lauf", paket["pfad"],
                    str(aus), "--nur", "optimieren,kalkulation"], capture_output=True, text=True, timeout=600)
assert r.returncode == 0, r.stdout + r.stderr
m = {x["name"]: x for x in json.loads(aus.read_text(encoding="utf-8"))["messungen"]}
assert m["Optimieren"]["fingerabdruck"] == direkt, (m, direkt)
# Teilschritte stehen drin (bei Laufzeiten um 0 s ist die Reihenfolge der höchstens MAX_ABSCHNITTE beliebig)
assert "Optimieren: " in m["Optimieren"]["abschnitte"], m["Optimieren"]
r = subprocess.run([sys.executable, str(HIER.parent / "werkzeuge" / "rechenprobe.py"), "vergleich", str(aus),
                    str(aus)], capture_output=True, text=True, timeout=60)
assert r.returncode == 0 and "bitgleich" in r.stdout, r.stdout + r.stderr
ok(f"werkzeuge/rechenprobe.py: gleicher Fingerabdruck, Abschnitte {m['Optimieren']['abschnitte'][:100]} …")

# ------------------------------------------------------------------ Auswertung und Programmstart
ordner = tmp / "Protokoll"
ordner.mkdir(exist_ok=True)
(ordner / tempo.DATEI).write_text(
    "2026-12-15 10:00:00,000 Messung Hintergrund Optimieren 74.0 s | Abschnitte: Optimieren: Schnittplan RR / S235 "
    "(900 Teile) 70.0 s\n", encoding="utf-8")
assert "Längste im Hintergrund mit Abschnitten:" in tempo.auswerten(ordner)
ok("tempo.auswerten zeigt die längsten Hintergrund-Läufe")

from PySide6.QtWidgets import QApplication  # noqa: E402
app = QApplication.instance() or QApplication([])
from rohrlaser.fenster import Hauptfenster  # noqa: E402
tempo.start_marke("Test-Start", neu=True)
f = Hauptfenster(db, stumm=True)
time.sleep(0.15)
text = f._start_messen()
assert text and "Schritte:" in text and "Programm laden (vor Python)" in text, text
ok(f"Programmstart mit Schritten: {text[:200]} …")
f.close()
db.schliessen()
print("Alle Prüfungen bestanden.")
from testende import beenden  # noqa: E402
beenden()  # Qt-Abbau beim Speicheraufräumen stürzt sonst gelegentlich ab (-11), siehe #912
