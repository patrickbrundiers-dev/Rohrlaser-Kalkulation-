"""Paket E mannloser Betrieb (Patrick 11.12.2026) in der Rohrlaser Auslastung (3.18.0): mannlose Minuten aus der
Austauschdatei (Spalte „Mannlos [min]“), Mitbetreuen einer zweiten Maschine, wenn die gebundenen Anteile in die
Schicht passen, sonst Konfliktwarnung; unbesetzte Schichten laufen nur mit dem mannlosen Anteil. Ohne mannlose
Minuten rechnet alles wie bisher.

Aufruf: python tests/test_auslastung_mannlos.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rl_auslastung import austausch, daten, rechnung, schnittstelle, warnungen  # noqa: E402

D = datetime.date
HEUTE = D(2026, 11, 11)             # Mittwoch
TAG = D(2026, 11, 12)               # Donnerstag: Meier fehlt
rechnung.UHRZEIT = datetime.time(9, 0)


def ok(t):
    print("OK    ", t)


def neue_db():
    db = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
    db.person_speichern(dict(name="Meier", maschinen=["T03"], abwesend="12.11.2026"))
    db.person_speichern(dict(name="Schulz", maschinen=["LT7", "T03"]))
    return db


def rechnen(db):
    aus, ein = rechnung.einlasten(db, HEUTE)
    return aus, ein, [w["text"] for w in warnungen.liste(db, aus, ein, HEUTE)]


# ---------------------------------------------------------------- E2.1 ohne mannlose Minuten: wie bisher
db = neue_db()
lt = db.auftrag_speichern(dict(nummer="L-1", maschine="LT7", kalk_min=40 * 60, liefertermin=D(2026, 11, 30)))
t3 = db.auftrag_speichern(dict(nummer="T-1", maschine="T03", kalk_min=40 * 60, liefertermin=D(2026, 11, 30)))
aus, ein, w = rechnen(db)
assert not aus["mannlos"]
assert ein["kapazitaet"][("LT7", TAG)] == 8.0 and ein["kapazitaet"][("T03", TAG)] == 0.0
assert "T03 am 12.11.2026: kein Bediener da (fehlt: Meier)" in w
x = aus["besetzung"].tag(aus, TAG)["T03"]
assert "mannlos" not in x and "mit" not in x and "konflikt" not in x
ok("E2.1 ohne mannlose Minuten: Besetzung, Kapazität und Warnung wie bisher")

# ---------------------------------------------------------------- E2.2 Mitbetreuen passt
db.auftrag_speichern(dict(db.auftrag(lt), mannlos_min=30 * 60))      # LT7 75 % mannlos -> 25 % gebunden
db.auftrag_speichern(dict(db.auftrag(t3), mannlos_min=20 * 60))      # T03 50 % mannlos -> 50 % gebunden
assert db.auftrag(lt)["mannlos_min"] == 1800 and "Davon mannlos: 1800 min" in db.verlauf(lt)[0]["was"]
aus, ein, w = rechnen(db)
assert abs(aus["mannlos"]["LT7"] - 0.75) < 1e-9 and abs(aus["mannlos"]["T03"] - 0.5) < 1e-9
x = aus["besetzung"].tag(aus, TAG)["T03"]
assert x["ist"] == 1 and x["mit"] == ["Schulz (auch LT7)"] and "konflikt" not in x, x
assert ein["kapazitaet"][("T03", TAG)] == 8.0 and ein["kapazitaet"][("LT7", TAG)] == 8.0
assert not any(t.startswith("T03 am 12.11.2026") for t in w), w
ok("E2.2 Schulz betreut T03 mit: gebunden 25 % (LT7) + 50 % (T03) passt in die Schicht, T03 läuft voll")

# ---------------------------------------------------------------- E2.3 Konflikt: gebunden zusammen über 100 %
db.auftrag_speichern(dict(db.auftrag(lt), mannlos_min=""))           # LT7 wieder ganz mit Bediener
aus, ein, w = rechnen(db)
assert "LT7" not in aus["mannlos"]
x = aus["besetzung"].tag(aus, TAG)["T03"]
assert x["ist"] == 0 and x["konflikt"] == ["Schulz (LT7): gebunden zusammen 150 % der Schicht"], x
assert ein["kapazitaet"][("T03", TAG)] == 4.0                       # nur der mannlose Anteil (50 %) läuft weiter
assert ("T03 am 12.11.2026: kein Bediener da (fehlt: Meier); läuft mannlos mit 50 % der offenen Arbeit weiter; "
        "mitbetreuen geht nicht: Schulz (LT7): gebunden zusammen 150 % der Schicht") in w, w
assert ein["besetzt"][("T03", TAG)]["ist"] == 0                     # Plantafel zeigt den Tag weiter als Bediener-Tag
db.schliessen()
ok("E2.3 Konflikt: LT7 ganz gebunden, Mitbetreuen geht nicht (150 %), T03 läuft nur mannlos mit 50 %, Warnung "
   "nennt beides")

# ---------------------------------------------------------------- E2.4 Austauschdatei mit „Mannlos [min]“
ordner = Path(tempfile.mkdtemp())
db = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
db.einstellung_setzen("uebergabe_ordner", str(ordner))
K = {"Format": "2", "Auftragsnummer": "M-1", "Freigabe": "1", "Maschine": "LT7", "Liefertermin": "04.12.2026"}
zeilen = [dict(K, Art="Position", Pos="1", **{"Stückzahl": "50", "Laserzeit [min]": "100", "Rüstzeit [min]": "20",
                                               "Mannlos [min]": "70"}),
          dict(K, Art="Position", Pos="2", **{"Stückzahl": "10", "Laserzeit [min]": "30", "Mannlos [min]": "40"})]
datei = ordner / "Auftrag-M-1-20261111-080000.csv"
datei.write_text("\n".join([";".join(schnittstelle.SPALTEN)]
                           + [";".join(z.get(s, "") for s in schnittstelle.SPALTEN) for z in zeilen]),
                 encoding="utf-8-sig")
e = austausch.lesen(db, datei)
assert len(e["neu"]) == 1 and not e["fehler"] and not e["spalten_fremd"], e
assert e["neu"][0]["mannlos_min"] == 110 and e["neu"][0]["kalk_min"] == 150
austausch.uebernehmen(db, e)
assert db.auftrag(nummer="M-1")["mannlos_min"] == 110
for b in sorted((HIER.parent / "docs" / "schnittstelle-beispiel").glob("Auftrag-*.csv")):   # Beispiele: ohne mannlos
    e = austausch.lesen(db, b)
    assert not e["fehler"] and all(n.get("mannlos_min") is None for n in e["neu"] + e["geaendert"]), b
db.schliessen()
ok("E2.4 Austauschdatei: Summe „Mannlos [min]“ der Positionen wird zur mannlosen Zeit des Auftrags (höchstens die "
   "Laserzeit); die Beispieldateien ohne Werte bleiben ohne")

# ---------------------------------------------------------------- E2.5 Kalkulation schreibt die Spalte
from rohrlaser import auslastung_austausch as aa  # noqa: E402

assert aa.SPALTEN == schnittstelle.SPALTEN
z1, z2 = dict(mannlos_teil=-0.2, stueck=50), dict(mannlos_teil=-0.1, stueck=20)
mm = aa._mannlos_min(dict(mannlos=-12.0, mannlos_h=2.0), [z1, z2])
assert abs(mm[id(z1)] - 100) < 1e-9 and abs(mm[id(z2)] - 20) < 1e-9
assert aa._mannlos_min(dict(mannlos=0.0, mannlos_h=0.0), [z1]) == {}
ok("E2.5 Kalkulation: mannlose Minuten je Position aus der Verteilung der Preisschicht, gleiche Spalten wie die "
   "Auslastung")
print("OK: Auslastung mannloser Betrieb (Paket E)")
