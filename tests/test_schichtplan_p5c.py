"""Lückenplan Paket 5 Teil 3 (Entscheidung D-6 a), Befund 19.12.2026): ein Schichtplan für Kalkulation und Auslastung.

- S1 nicht verbunden: Kapazität wie bisher aus dem Schichtkalender der Kalkulation (8 h × 5 × 85 % = 34 h)
- S2 verbunden: Kapazität je Woche = Stunden der Rohrlaser Auslastung (Vorgaben: 40 h, KW mit Feiertag 32 h);
  Einlastung je Tag aus demselben Plan; Quelle steht im Ergebnis
- S3 zwei Schichten in der Auslastung (Früh + Spät, je 30 min Pause): 75 h je Woche auch in der Kalkulation;
  Terminvorschlag (terminplan) wird früher
- S4 Maschine, die die Auslastung nicht kennt, und Fehler beim Lesen: eigener Kalender, nichts reißt ab
- S5 Maschinenstundensatz bleibt bei den Stunden der Kalkulation (kein Preis ändert sich)

Aufruf: python tests/test_schichtplan_p5c.py   (QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["RLA_BENUTZER"] = "test"
from rl_auslastung import daten  # noqa: E402
from rohrlaser import auslastung, auslastung_modul, db_verbindung, einlastung, stundensatz  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

D = datetime.date
tmp = Path(tempfile.mkdtemp())
SQLITE = not db_verbindung.pg_test_an()        # im PG-Testmodus legt die Auslastung keine Datei an


def ok(t):
    print("OK", t)


db = Datenbank(tmp / "kalk" / "rohrlaser.db")
heute = D(2026, 12, 14)                         # Montag KW 51
kw51, kw52, kw1 = D(2026, 12, 14), D(2026, 12, 21), D(2027, 1, 4)
maschinen = set(db.kontext().maschinen)
assert {"LT7", "T03"} <= maschinen, maschinen

# ---------------------------------------------------------------- S1 nicht verbunden
d = auslastung.berechnen(db, heute, 4)
assert abs(d["kapazitaet"][("LT7", kw51)] - 34.0) < 1e-6 and abs(d["kapazitaet"][("LT7", kw52)] - 27.2) < 1e-6
assert d["tag_kap"] == {} and d["kalender_quelle"] is None
assert auslastung_modul.tageskapazitaet(db, heute, 7) is None
ok("S1 ohne Verbindung: Schichtkalender der Kalkulation wie bisher (34 h / 27,2 h)")

if not SQLITE:
    print("Hinweis: PG-Testmodus, S2-S4 brauchen eine Auslastungs-Datei und laufen nur mit SQLite")
    sys.exit(0)

# ---------------------------------------------------------------- S2 verbunden, Vorgaben der Auslastung
pfad = tmp / "gemeinsam" / "Daten" / "Auslastung.db"
adb = daten.Daten(pfad)
namen = {m["name"] for m in adb.maschinen()}
adb.schliessen()
auslastung_modul.ort_merken(db, pfad)
auslastung_modul._MERKER.clear()
d = auslastung.berechnen(db, heute, 4)
assert "Rohrlaser Auslastung" in d["kalender_quelle"], d["kalender_quelle"]
assert d["kapazitaet"][("LT7", kw51)] == 40.0 and d["kapazitaet"][("LT7", kw52)] == 32.0, d["kapazitaet"]
assert d["kapazitaet"][("LT7", kw1)] == 40.0
assert d["tag_kap"][("LT7", D(2026, 12, 25))] == 0.0 and d["tag_kap"][("LT7", D(2026, 12, 14))] == 8.0
assert einlastung.tagesstunden(d, "LT7", D(2026, 12, 15)) == 8.0
assert einlastung.tagesstunden(d, "LT7", D(2026, 12, 19)) == 0.0          # Samstag: 0 h wie in der Auslastung
probe = einlastung.Szenario()
probe.samstag = 6.0
assert einlastung.tagesstunden(d, "LT7", D(2026, 12, 19), probe) == 6.0   # Was-wäre-wenn-Samstag gilt weiter
ok("S2 verbunden: 40 h / 32 h aus der Auslastung, Tage für die Einlastung, Was-wäre-wenn-Samstag")

# ---------------------------------------------------------------- S3 zwei Schichten
adb = daten.Daten(pfad)
adb.maschine_speichern("LT7", 8, True, alt="LT7", schichten=["Früh", "Spät"])
adb.schliessen()
auslastung_modul._MERKER.clear()
d2 = auslastung.berechnen(db, heute, 4)
assert d2["kapazitaet"][("LT7", kw51)] == 75.0, d2["kapazitaet"][("LT7", kw51)]
assert d2["tag_kap"][("LT7", D(2026, 12, 15))] == 15.0
from rohrlaser import terminplan  # noqa: E402
frei_ohne = terminplan.verteilen(70.0, [(mo, d["kapazitaet"][("LT7", mo)]) for mo in (kw51, kw52)], kw51)[0]
frei_mit = terminplan.verteilen(70.0, [(mo, d2["kapazitaet"][("LT7", mo)]) for mo in (kw51, kw52)], kw51)[0]
assert frei_ohne == kw52 and frei_mit == kw51, (frei_ohne, frei_mit)
ok("S3 zwei Schichten: 75 h je Woche auch in der Kalkulation, 70 h passen schon in KW 51")

# ---------------------------------------------------------------- S4 unbekannte Maschine, Lesefehler
fremd = sorted(maschinen - namen)
if fremd:
    assert abs(d2["kapazitaet"][(fremd[0], kw51)] - 34.0) < 1e-6, "Maschine ohne Auslastung: eigener Kalender"
alt = auslastung_modul.oeffnen
auslastung_modul._MERKER.clear()
try:
    def kaputt(*_a, **_k):
        raise RuntimeError("Datei gesperrt")
    auslastung_modul.oeffnen = kaputt
    d3 = auslastung.berechnen(db, heute, 4)
finally:
    auslastung_modul.oeffnen = alt
assert d3["kalender_quelle"] is None and abs(d3["kapazitaet"][("LT7", kw51)] - 34.0) < 1e-6
auslastung_modul.ort_merken(db, tmp / "fehlt" / "Auslastung.db")
auslastung_modul._MERKER.clear()
assert auslastung_modul.tageskapazitaet(db, heute, 7) is None and not (tmp / "fehlt").exists()
ok("S4 unbekannte Maschine und Lesefehler: eigener Kalender, keine Datei angelegt")

# ---------------------------------------------------------------- S5 Stundensatz unverändert
auslastung_modul.ort_merken(db, pfad)
m = dict(db.kontext().maschinen["LT7"])
einst = db.einstellungen()
vorher = stundensatz.stunden_jahr(m, einst)
auslastung_modul._MERKER.clear()
auslastung.berechnen(db, heute, 4)
assert stundensatz.stunden_jahr(m, einst) == vorher
ok("S5 Maschinenstundensatz rechnet weiter mit den Stunden der Kalkulation")
print("Alles in Ordnung.")
