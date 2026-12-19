"""Prüft das eigene Programm „Rohrlaser Auslastung“ (programm/rl_auslastung, Patrick 11.11.2026):

- R1 Laufzeit in allen Schreibweisen lesen (1 Stunde 30 Minuten, 90 Minuten, 1:30, 1,5 h …), anzeigen, Fehlertexte
- R2 Datenbank: Aufträge anlegen/ändern/prüfen, Start/Stopp, Fertigmeldung, wieder öffnen, Maschinen, Zusatzfelder,
  zweiter Platz sieht Änderungen (stand), Sicherung, neuere Datei wird abgelehnt
- R3 Rechnung: Einlastung nur der offenen Aufträge mit Restlaufzeit, kein Tag über seiner Kapazität, Terminrisiko,
  tatsächliche Stunden vergangener Wochen, Soll und Ist je Auftrag und Maschine
- R4 CSV einlesen (neu, geändert, unverändert, fertig bleibt, Fehlerzeilen, neue Maschine, Zusatzfeld), speichern und
  wieder einlesen; Übergabedatei aus der Kalkulation
- R5 Fenster: Auftragsliste, Dialoge, Auslastung mit Wochenbalken und Plantafel, Soll und Ist, Einstellungen, PDF
- R6 unabhängig: das Programm lädt aus der Kalkulation nur einlastung, wochen, feiertage, stil, auslastung_grafik
  und für das Online-Update update
- R14 Schichtsystem (Schichten mit Uhrzeit je Maschine) und Tagesansicht der Plantafel mit Uhrzeiten
- R13 Online-Update: signierte Dateiliste nur für dieses Programm, nur Geändertes laden, Austausch nach dem Beenden

Aufruf: python tests/test_rl_auslastung.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import csv
import datetime
import io
import os
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)
import db_roh  # noqa: E402
from rohrlaser import db_verbindung  # noqa: E402

PG_TEST = db_verbindung.pg_test_an()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402
from rl_auslastung import austausch, daten, laufzeit, ort, rechnung, schnittstelle  # noqa: E402
from rl_auslastung.fenster import Hauptfenster, OptimierenDialog  # noqa: E402
from rohrlaser import einlastung  # noqa: E402


def ok(t):
    print("OK:", t)


def fehler(f, *a, **k):
    try:
        f(*a, **k)
    except (daten.Fehler, laufzeit.Fehler) as e:
        return str(e)
    raise AssertionError("kein Fehler gemeldet")


D = datetime.date
HEUTE = D(2026, 11, 11)             # Mittwoch
# Feste Uhrzeit: sonst hinge der Test an der Tageszeit (ein seit 7 Uhr laufender Auftrag ist nachmittags rechnerisch durch)
rechnung.UHRZEIT = datetime.time(9, 0)
tmp = Path(tempfile.mkdtemp())
# Die Tests vor 2.7 prüfen Optimieren und Ausweichmaschine ohne „die nächsten Tage nicht umplanen“ (N3, Vorgabe 2
# Arbeitstage); N3 selbst prüft R36 mit der echten Vorgabe.
daten.VORGABEN["einfrieren_tage"] = "0"

# ---------------------------------------------------------------- R1 Laufzeit
for text, minuten in (("1 Stunde 30 Minuten", 90), ("90 Minuten", 90), ("1:30", 90), ("1,5 h", 90), ("1.5 Std", 90),
                      ("1h30", 90), ("1 h 30 min", 90), ("1 Std. und 30 Min.", 90), ("90 min", 90), ("90'", 90),
                      ("90", 90), ("1,5", 90), ("2 Stunden", 120), ("45 Min", 45), ("0:45", 45), ("1:30:00", 90),
                      ("2 Tage 3 h", 3060), ("1 STUNDE 30 MINUTEN", 90), ("  90 m ", 90), ("30 sek", 1),
                      ("1 h 30 m 20 s", 90), ("12 h", 720)):
    assert laufzeit.lesen(text) == minuten, (text, laufzeit.lesen(text))
assert laufzeit.lesen("") is None and laufzeit.lesen(None) is None
assert laufzeit.lesen("2", "h") == 120 and laufzeit.lesen("2") == 2 and laufzeit.lesen("2 min", "h") == 2
for text in ("abc", "1 30", "1:75", "1 x", "h", "1 h zwei"):
    assert fehler(laufzeit.lesen, text), text
assert "1 Stunde 30 Minuten" in fehler(laufzeit.lesen, "abc")          # die Meldung nennt Beispiele
assert [laufzeit.text(90, f) for f in ("hm", "uhr", "dez", "min")] == ["1 h 30 min", "1:30 h", "1,50 h", "90 min"]
assert laufzeit.text(120) == "2 h" and laufzeit.text(45) == "45 min" and laufzeit.text(None) == ""
assert laufzeit.text(-20) == "-20 min" and laufzeit.text(0) == "0 min"
assert laufzeit.lang(90) == "1 Stunde 30 Minuten (90 Minuten)" and laufzeit.lang(1) == "1 Minute"
for f in laufzeit.FORMEN:                                               # jede Anzeige lässt sich wieder einlesen
    for n in (1, 45, 60, 90, 725, 3000):
        assert laufzeit.lesen(laufzeit.text(n, f)) == n, (f, n)
ok("R1 Laufzeit: alle Schreibweisen ergeben dieselben Minuten, Anzeige in vier Formen, verständliche Fehler")

# ---------------------------------------------------------------- R2 Datenbank
db = daten.Daten(tmp / "Daten" / "Auslastung.db")
assert [m["name"] for m in db.maschinen()] == ["LT7", "T03", "T11"]
a1 = db.auftrag_speichern(dict(nummer="A-1", kunde="Kramer", maschine="LT7", kalk_min=600, liefertermin=D(2026, 11, 13)))
a2 = db.auftrag_speichern(dict(nummer="A-2", maschine="LT7", kalk_min=960, liefertermin="17.11.2026"))
a3 = db.auftrag_speichern(dict(nummer="A-3", maschine="T03", kalk_min=90))
assert db.auftrag(a2)["liefertermin"] == "2026-11-17" and db.auftrag(a3)["liefertermin"] is None
assert db.auftrag(nummer="A-1")["id"] == a1 and db.auftrag(a1)["status"] == daten.OFFEN
assert "gibt es schon" in fehler(db.auftrag_speichern, dict(nummer="A-1", maschine="LT7", kalk_min=5))
assert fehler(db.auftrag_speichern, dict(nummer="", maschine="LT7", kalk_min=5))
assert fehler(db.auftrag_speichern, dict(nummer="A-9", maschine="LT7", kalk_min=0))
assert fehler(db.auftrag_speichern, dict(nummer="A-9", maschine="", kalk_min=5))
assert fehler(db.auftrag_speichern, dict(nummer="A-9", maschine="LT7", kalk_min=5, liefertermin="32.13.2026"))
assert len(db.auftraege()) == 3
db.auftrag_speichern(dict(db.auftrag(a1), kunde="Metallbau Kramer", kalk_min=630))
assert db.auftrag(a1)["kunde"] == "Metallbau Kramer" and db.auftrag(a1)["kalk_min"] == 630
# Start/Stopp sammelt die gelaufene Zeit, auch über mehrere Abschnitte
t0 = datetime.datetime(2026, 11, 11, 6, 0)
db.starten(a1, t0)
assert db.auftrag(a1)["status"] == daten.LAEUFT
assert db.gelaufen(db.auftrag(a1), t0 + datetime.timedelta(minutes=50)) == 50
assert db.stoppen(a1, t0 + datetime.timedelta(minutes=80)) == 80
db.starten(a1, t0 + datetime.timedelta(hours=3))
assert db.stoppen(a1, t0 + datetime.timedelta(hours=3, minutes=40)) == 120 and db.auftrag(a1)["start_am"] is None
assert fehler(db.fertig_melden, a1, 0) and fehler(db.fertig_melden, a1, None)
db.fertig_melden(a1, 655, D(2026, 11, 10))
f1 = db.auftrag(a1)
assert (f1["status"], f1["ist_min"], f1["fertig_am"]) == (daten.FERTIG, 655, "2026-11-10")
assert fehler(db.starten, a1)
assert [a["nummer"] for a in db.auftraege((daten.OFFEN, daten.LAEUFT))] == ["A-2", "A-3"]
db.wieder_oeffnen(a1)
assert db.auftrag(a1)["status"] == daten.OFFEN and db.auftrag(a1)["gelaufen_min"] == 655
db.fertig_melden(a1, 655, D(2026, 11, 10))
# Maschinen
db.maschine_speichern("T20", "7,5")
assert fehler(db.maschine_speichern, "T20") and fehler(db.maschine_speichern, "") and fehler(db.maschine_speichern, "X", 30)
db.maschine_speichern("LT8", 8, True, alt="LT7")                       # umbenennen zieht die Aufträge mit
assert db.auftrag(a2)["maschine"] == "LT8" and "LT7" not in [m["name"] for m in db.maschinen()]
db.maschine_speichern("LT7", 8, True, alt="LT8")
assert "Aufträge" in fehler(db.maschine_loeschen, "LT7")
db.maschine_loeschen("T20")
db.maschine_speichern("T11", 8, False, alt="T11")
assert [m["name"] for m in db.maschinen(nur_aktive=True)] == ["LT7", "T03"]
db.maschine_speichern("T11", 8, True, alt="T11")
# Zusatzfelder: Platz für Erweiterungen ohne Umbau
db.zusatzfeld_speichern("Material")
db.zusatzfeld_speichern("Stückzahl")
assert fehler(db.zusatzfeld_speichern, "material") and fehler(db.zusatzfeld_speichern, "Kunde")
db.auftrag_speichern(dict(db.auftrag(a2), zusatz={"Material": "S235", "Stückzahl": "40", "gibt es nicht": "x"}))
assert db.auftrag(a2)["zusatz"] == {"Material": "S235", "Stückzahl": "40"}
db.zusatzfeld_speichern("Werkstoff", alt="Material")
assert db.auftrag(a2)["zusatz"]["Werkstoff"] == "S235" and db.zusatz_gefuellt("Werkstoff") == 1
db.zusatzfeld_loeschen("Stückzahl")
assert db.auftrag(a2)["zusatz"] == {"Werkstoff": "S235"}
db.zusatzfeld_speichern("Material", alt="Werkstoff")
# zweiter Platz (zweite Verbindung auf dieselbe Datei)
platz2 = daten.Daten(tmp / "Daten" / "Auslastung.db")
s0 = platz2.stand()
db.auftrag_speichern(dict(nummer="A-4", maschine="T03", kalk_min=300, liefertermin=D(2026, 11, 20)))
assert platz2.stand() != s0 and platz2.auftrag(nummer="A-4")["kalk_min"] == 300
platz2.schliessen()
ziel = db.sichern()
assert ziel.exists() and ziel.parent.name == "Sicherung" and db.sichern() == ziel
db_verbindung.schema_version_setzen(db.con, daten.SCHEMA + 1)
assert "neueren Programmversion" in fehler(daten.Daten, db.pfad)
db_verbindung.schema_version_setzen(db.con, daten.SCHEMA)
assert db.einstellung("laufzeit_form") == "hm" and db.zahl("nutzungsgrad") == 100
db.einstellung_setzen("vorlauf_tage", 1)
assert db.zahl("vorlauf_tage") == 1
db.einstellung_setzen("vorlauf_tage", 0)
# Papierkorb (P3): gelöscht ist weg aus allen Listen, lässt sich 30 Tage zurückholen, danach endgültig entfernt
pk1 = db.auftrag_speichern(dict(nummer="PK-1", maschine=db.maschinen()[0]["name"], kalk_min=60))
pk2 = db.auftrag_speichern(dict(nummer="PK-2", maschine=db.maschinen()[0]["name"], kalk_min=60))
db.auftrag_loeschen(pk1, datetime.datetime(2026, 11, 1, 8, 0))
db.auftrag_loeschen(pk2, datetime.datetime(2026, 10, 1, 8, 0))
assert db.auftrag(pk1) is None and db.auftrag(nummer="PK-1") is None and db.im_papierkorb("PK-1")
assert "PK-1" not in [a["nummer"] for a in db.auftraege()] and [a["nummer"] for a in db.papierkorb()] == ["PK-1", "PK-2"]
assert "Papierkorb" in fehler(db.auftrag_speichern, dict(nummer="PK-1", maschine=db.maschinen()[0]["name"], kalk_min=5))
(tmp / "pk.csv").write_text("Auftragsnummer;Maschine;Kalkulierte Laufzeit\nPK-1;LT7;1 h\n", encoding="utf-8")
vorschau = austausch.lesen(db, tmp / "pk.csv")
assert not vorschau["neu"] and "Papierkorb" in vorschau["uebersprungen"][0]
assert db.papierkorb_leeren(D(2026, 11, 11)) == 1 and [a["nummer"] for a in db.papierkorb()] == ["PK-1"]
db.zurueckholen(pk1)
assert db.auftrag(pk1)["nummer"] == "PK-1" and not db.papierkorb()
db.auftrag_loeschen(pk1)
assert db.papierkorb_leeren(alle=True) == 1 and not db.papierkorb()
if not PG_TEST:       # alte SQLite-Datei von Hand gebaut: nur ohne PostgreSQL-Prüflauf
    # Datei aus Version 1.0 (Schema 1): wird beim Öffnen nachgezogen, die Daten bleiben
    alt = tmp / "alt.db"
    con = db_roh.verbinden(alt)
    con.executescript(daten.SCHRITTE[0] + "PRAGMA user_version = 1;")
    con.execute("INSERT INTO maschinen (name, stunden_tag, aktiv, reihenfolge) VALUES ('M1', 8, 1, 1)")
    con.commit()
    con.close()
    db_alt = daten.Daten(alt)
    assert db_verbindung.schema_version(db_alt.con) == daten.SCHEMA >= 2
    assert {m["name"]: m for m in db_alt.maschinen()}["M1"]["sperrtage"] == ""
    neu_id = db_alt.auftrag_speichern(dict(nummer="X-1", maschine="M1", kalk_min=30))
    assert db_alt.auftrag(neu_id)["vorrang"] == 0
    db_alt.schliessen()
ok("R2 Datenbank: Aufträge, Start/Stopp, Fertigmeldung, Maschinen, Zusatzfelder, zweiter Platz, Sicherung, Papierkorb, "
   "Datei aus Version 1.0")

# ---------------------------------------------------------------- R3 Rechnung
aus, ein = rechnung.einlasten(db, HEUTE, 8)
plan = {a["nummer"]: a for a in ein["auftraege"]}
assert set(plan) == {"A-2", "A-3", "A-4"}                              # fertige Aufträge belegen nichts mehr
assert abs(plan["A-2"]["h"] - 16.0) < 1e-9
for (m, tag), belegt in ein["belegt"].items():
    assert sum(belegt.values()) <= ein["kapazitaet"][(m, tag)] + 1e-9
assert abs(sum(sum(b.values()) for b in ein["belegt"].values()) - (960 + 90 + 300) / 60) < 1e-6
assert plan["A-2"]["start"] == HEUTE and plan["A-2"]["fertig"] == D(2026, 11, 12)      # 16 h = Mi + Do
assert plan["A-2"]["risiko"] == einlastung.OK and plan["A-2"]["puffer"] == 3
assert plan["A-3"]["risiko"] == einlastung.OHNE
assert plan["A-4"]["fertig"] == HEUTE                                  # auf T03: mit Termin vor dem ohne Termin
# schon gelaufene Zeit verkürzt die Restlaufzeit
db.starten(a2, datetime.datetime(2026, 11, 11, 6, 0))
db.stoppen(a2, datetime.datetime(2026, 11, 11, 10, 0))
aus, ein = rechnung.einlasten(db, HEUTE, 8)
assert abs({a["nummer"]: a for a in ein["auftraege"]}["A-2"]["h"] - 12.0) < 1e-9
# enger Termin -> überschritten; Betriebsruhe und Nutzungsgrad wirken auf die Kapazität
a5 = db.auftrag_speichern(dict(nummer="A-5", maschine="T11", kalk_min=40 * 60, liefertermin=D(2026, 11, 13)))
db.einstellung_setzen("betriebsruhe", "12.11.2026")
db.einstellung_setzen("nutzungsgrad", 50)
aus, ein = rechnung.einlasten(db, HEUTE, 8)
assert ein["kapazitaet"][("T11", D(2026, 11, 12))] == 0 and ein["kapazitaet"][("T11", HEUTE)] == 4.0
p5 = {a["nummer"]: a for a in ein["auftraege"]}["A-5"]
assert p5["risiko"] == einlastung.UEBER and p5["fertig"] > D(2026, 11, 13)
assert ein["risiko"][einlastung.UEBER] == 1 and einlastung.kritische(ein)[0]["nummer"] == "A-5"
db.einstellung_setzen("betriebsruhe", "")
db.einstellung_setzen("nutzungsgrad", 100)
db.auftrag_loeschen(a5)
# tatsächliche Stunden vergangener Wochen und Soll/Ist
for nr, m, kalk, ist, tag in (("F-1", "LT7", 600, 660, D(2026, 11, 4)), ("F-2", "T03", 900, 810, D(2026, 11, 5)),
                               ("F-3", "LT7", 300, 300, D(2026, 10, 20)), ("F-4", "T03", 100, 100, D(2025, 12, 1))):
    db.fertig_melden(db.auftrag_speichern(dict(nummer=nr, maschine=m, kalk_min=kalk)), ist, tag)
aus, ein = rechnung.einlasten(db, HEUTE, 8)
gem = rechnung.gemessen(db, aus, HEUTE, 4)
assert gem["montage"] == [D(2026, 10, 12), D(2026, 10, 19), D(2026, 10, 26), D(2026, 11, 2)]
assert gem["stunden"][("LT7", D(2026, 11, 2))] == 11.0 and gem["stunden"][("T03", D(2026, 11, 2))] == 13.5
assert gem["stunden"][("LT7", D(2026, 10, 19))] == 5.0 and gem["kapazitaet"][("LT7", D(2026, 11, 2))] == 40.0
assert gem["laeufe"] == 3                       # A-1 (10.11.) liegt in der laufenden Woche, F-4 im Vorjahr
si = rechnung.soll_ist(db)
assert si["gesamt"]["anzahl"] == 5 and si["gesamt"]["kalk_min"] == 630 + 600 + 900 + 300 + 100
lt7 = next(s for s in si["maschinen"] if s["maschine"] == "LT7")
assert (lt7["anzahl"], lt7["kalk_min"], lt7["ist_min"], lt7["diff_min"]) == (3, 1530, 1615, 85)
assert abs(lt7["diff_prozent"] - 85 / 1530 * 100) < 1e-9
f2 = next(z for z in si["zeilen"] if z["nummer"] == "F-2")
assert f2["diff_min"] == -90 and abs(f2["diff_prozent"] + 10) < 1e-9
assert rechnung.soll_ist(db, D(2026, 11, 1), D(2026, 11, 30))["gesamt"]["anzahl"] == 3
assert rechnung.abweichung(600, None) == (None, None)
ok("R3 Rechnung: Einlastung der offenen Aufträge mit Restlaufzeit, Terminrisiko, gemessene Wochen, Soll und Ist")

# ---------------------------------------------------------------- R4 CSV
csv1 = tmp / "ein.csv"
csv1.write_text(
    "Auftrag;Kunde;Maschine;Laufzeit;Termin;Material;Farbe\n"
    "C-1;Voss;T11;1 Stunde 30 Minuten;27.11.2026;S355;rot\n"
    "C-2;Ohm;T50;90 Minuten;;1.4301;\n"
    "A-2;;LT7;16:00;17.11.2026;S235;\n"                      # unverändert (Kunde leer wie bisher)
    "A-3;Hesse;T03;2,5 h;01.12.2026;;\n"                      # geändert
    "A-1;Kramer;LT7;5 h;;;\n"                                # fertig: bleibt
    "C-3;X;T11;abc;;;\n"                                     # Fehler
    ";Y;T11;1 h;;;\n"                                        # Fehler
    "C-1;Doppelt;T11;1 h;;;\n", encoding="utf-8")
e = austausch.lesen(db, csv1)
assert [a["nummer"] for a in e["neu"]] == ["C-1", "C-2"] and [a["nummer"] for a in e["geaendert"]] == ["A-3"]
assert e["neu"][0]["kalk_min"] == 90 and e["neu"][1]["kalk_min"] == 90 and e["gleich"] == 1
assert e["neu"][0]["zusatz"] == {"Material": "S355"} and e["spalten_fremd"] == ["Farbe"]
assert e["maschinen_neu"] == ["T50"] and len(e["uebersprungen"]) == 1 and len(e["fehler"]) == 3
assert "Zeile 7" in e["fehler"][0] and "T50" in austausch.zusammenfassung(e)
assert db.auftrag(nummer="C-1") is None                              # lesen() speichert noch nichts
assert austausch.uebernehmen(db, e) == 3
c1, a3n = db.auftrag(nummer="C-1"), db.auftrag(a3)
assert (c1["kalk_min"], c1["liefertermin"], c1["zusatz"]["Material"]) == (90, "2026-11-27", "S355")
assert (a3n["kalk_min"], a3n["kunde"], a3n["liefertermin"]) == (150, "Hesse", "2026-12-01")
assert db.auftrag(a1)["status"] == daten.FERTIG and "T50" in [m["name"] for m in db.maschinen()]
e = austausch.lesen(db, csv1)
assert not e["neu"] and not e["geaendert"] and e["gleich"] == 4       # zweimal einlesen ändert nichts
(tmp / "komma.csv").write_bytes("Nr,Maschine,Zeit\nK-1,LT7,45 min\n".encode("cp1252"))
assert austausch.lesen(db, tmp / "komma.csv")["neu"][0]["kalk_min"] == 45
(tmp / "ohne.csv").write_text("Auftrag;Kunde\nX;Y\n", encoding="utf-8")
assert "Maschine" in austausch.lesen(db, tmp / "ohne.csv")["fehler"][0]
# speichern und in eine leere Datenbank wieder einlesen: gleiche Aufträge, auch die fertigen mit Ist-Zeit
for form in laufzeit.FORMEN:
    aus_csv = austausch.schreiben(db, tmp / f"aus-{form}.csv", form=form)
    db2 = daten.Daten(tmp / f"zwei-{form}.db")
    db2.zusatzfeld_speichern("Material")
    e2 = austausch.lesen(db2, aus_csv)
    assert not e2["fehler"] and len(e2["neu"]) == len(db.auftraege()), (form, e2["fehler"])
    austausch.uebernehmen(db2, e2)
    for a in db.auftraege():
        b = db2.auftrag(nummer=a["nummer"])
        assert all(a[k] == b[k] for k in ("maschine", "kalk_min", "liefertermin", "kunde", "ist_min", "fertig_am")), a
        assert b["status"] == (daten.FERTIG if a["status"] == daten.FERTIG else daten.OFFEN)
        assert b["zusatz"].get("Material", "") == a["zusatz"].get("Material", "")
    db2.schliessen()
ok("R4 CSV: neu, geändert, unverändert, fertig bleibt, Fehlerzeilen, neue Maschine, Zusatzfeld; speichern und einlesen")

# ---------------------------------------------------------------- R5 Fenster
app = QApplication.instance() or QApplication([])
f = Hauptfenster(db, heute=HEUTE)
f.resize(1300, 800)
f.show()
app.processEvents()
kopf = [f.liste.horizontalHeaderItem(c).text() for c in range(f.liste.columnCount())]
assert kopf[:6] == ["Auftragsnummer", "Kunde", "Maschine", "Kalkulierte Laufzeit", "Liefertermin", "Status"]
assert kopf[-1] == "Material" and "Tatsächliche Laufzeit" in kopf
offen = len(db.auftraege((daten.OFFEN, daten.LAEUFT)))
assert f.liste.rowCount() == offen and f.liste.isColumnHidden(8) and not f.liste.isColumnHidden(7)
assert not f.k_aendern.isEnabled() and f.k_fertig.isEnabled() and f.k_neu.isEnabled()
f.suche.setText("voss")
assert f.liste.rowCount() == 1 and f.liste.item(0, 0).text() == "C-1"
f.suche.setText("")
# neuer Auftrag über den Dialog, Laufzeit in Worten; die Rückmeldung zeigt, wie sie verstanden wurde
d = f.neu(zeigen=False)
d.nummer.setText("N-1")
d.maschine.setCurrentText("T11")
d.kalk.eingabe.setText("1 Stunde 30 Minuten")
assert d.kalk.echo.text() == "= 1 Stunde 30 Minuten (90 Minuten)"
d.kalk.eingabe.setText("neunzig")
assert "keine Laufzeit" in d.kalk.echo.text() and not d.speichern() and d.fehler.text()
d.kalk.eingabe.setText("90 Minuten")
d.zusatz["Material"].setText("S235")
assert d.speichern()
n1 = db.auftrag(nummer="N-1")
assert n1["kalk_min"] == 90 and n1["zusatz"]["Material"] == "S235" and n1["liefertermin"]
d = f.neu(zeigen=False)                                            # doppelte Nummer: Meldung im Dialog, nichts gespeichert
d.nummer.setText("N-1")
d.kalk.eingabe.setText("10")
assert not d.speichern() and "gibt es schon" in d.fehler.text()
f.laden()
f.show()
app.processEvents()
assert f.waehlen(n1["id"]) and f.k_uhr.text() == "Start" and f.k_uhr.isEnabled() and not f.k_oeffnen.isVisible()
f.uhr_schalten()                                                   # P1: ein Knopf für Start und Stopp
assert f.waehlen(n1["id"]) and f.k_uhr.text() == "Stopp" and db.auftrag(n1["id"])["start_am"]
f.uhr_schalten(grund="")                                           # ohne Grund, ohne Nachfrage
assert f.waehlen(n1["id"]) and f.k_uhr.text() == "Start" and not db.auftrag(n1["id"])["start_am"]
f.uhr_schalten()
f.waehlen(n1["id"])
assert "läuft" in f.liste.item(f.liste.currentRow(), 5).text()
d = f.aendern(zeigen=False)                                        # Ändern zeigt die Laufzeit in der eingestellten Form
assert d.kalk.eingabe.text() == "1 h 30 min" and d.nummer.text() == "N-1"
d.kalk.eingabe.setText("2:15")
assert d.speichern() and db.auftrag(n1["id"])["kalk_min"] == 135
f.laden()
f.waehlen(n1["id"])
d = f.fertig_melden(zeigen=False)                                  # stoppt die Uhr und schlägt die gestoppte Zeit vor
assert db.auftrag(n1["id"])["start_am"] is None
d.ist.eingabe.setText("")
assert not d.speichern() and d.fehler.text()
d.ist.eingabe.setText("2 h 40 min")
assert d.speichern() and db.auftrag(n1["id"])["ist_min"] == 160 and db.auftrag(n1["id"])["status"] == daten.FERTIG
f.laden()
assert f.liste.rowCount() == offen                                 # fertig: nicht mehr bei den offenen
f.filter.setCurrentIndex(1)
assert f.liste.isColumnHidden(7) and not f.liste.isColumnHidden(8) and f.waehlen(n1["id"])
r = f.liste.currentRow()
assert f.liste.item(r, 8).text() == "2 h 40 min" and f.liste.item(r, 9).text().startswith("+25 min (+19 %")
assert f.k_oeffnen.isVisible() and not f.k_fertig.isVisible() and not f.k_uhr.isVisible()
f.wieder_oeffnen()
assert db.auftrag(n1["id"])["status"] == daten.OFFEN
f.filter.setCurrentIndex(2)
assert f.liste.rowCount() == len(db.auftraege()) and f.waehlen(n1["id"])
# P4 Reihenfolge von Hand: vorziehen, zurückstellen, wieder nach Liefertermin
db.auftrag_speichern(dict(db.auftrag(n1["id"]), kalk_min=600))     # Rest > 0, damit er eingeplant wird
f.laden()
f.waehlen(n1["id"])
assert not f.a_termin.isEnabled()
f.reihenfolge(1)
assert db.auftrag(n1["id"])["vorrang"] > 0 and f.waehlen(n1["id"]) and f.a_termin.isEnabled()
assert "vorgezogen" in f.liste.item(f.liste.currentRow(), 5).text()
assert rechnung.arbeitsliste(f.ein, n1["maschine"])[0]["nummer"] == "N-1"
f.reihenfolge(-1)
assert db.auftrag(n1["id"])["vorrang"] < 0 and f.waehlen(n1["id"])
assert "zurückgestellt" in f.liste.item(f.liste.currentRow(), 5).text()
assert rechnung.arbeitsliste(f.ein, n1["maschine"])[-1]["nummer"] == "N-1"
f.reihenfolge(0)
assert db.auftrag(n1["id"])["vorrang"] == 0 and f.waehlen(n1["id"])
# P3 Papierkorb: Löschen ohne Rückfrage, Zurückholen
alle = f.liste.rowCount()
f.loeschen()
assert db.auftrag(n1["id"]) is None and db.auftrag(nummer="N-1") is None and f.liste.rowCount() == alle - 1
assert "Papierkorb" in f.statusBar().currentMessage()
pk = f.papierkorb(zeigen=False)
assert pk.liste.rowCount() == len(db.papierkorb()) >= 1 and pk.k_zurueck.isEnabled()
zeile = [pk.liste.item(r, 0).text() for r in range(pk.liste.rowCount())].index("N-1")
pk.liste.selectRow(zeile)
assert pk.zurueckholen() == n1["id"] and db.auftrag(n1["id"])["nummer"] == "N-1" and f.liste.rowCount() == alle
f.waehlen(n1["id"])
f.loeschen()
f.filter.setCurrentIndex(0)
aus_csv = f.csv_speichern(tmp / "liste.csv")
assert Path(aus_csv).read_text(encoding="utf-8-sig").count("\n") == f.liste.rowCount() + 1
(tmp / "neu.csv").write_text("Auftragsnummer;Maschine;Kalkulierte Laufzeit;Liefertermin\nG-1;LT7;20 h;13.11.2026\n"
                             "G-2;LT7;1 Tag 6 h;16.11.2026\n", encoding="utf-8")
assert len(f.csv_einlesen(tmp / "neu.csv", fragen=False)["neu"]) == 2 and db.auftrag(nummer="G-2")["kalk_min"] == 1800
# Auslastung: Wochenbalken mit gemessenen Wochen, Plantafel, Terminrisiko, Woche wählen
f.reiter.setCurrentIndex(1)
app.processEvents()
assert [z["maschine"] for z in f.balken.zeilen] == f.ein["maschinen"]
spalten = f.balken.zeilen[0]["spalten"]
assert [s["art"] for s in spalten[:4]] == ["ist"] * 4 and len([s for s in spalten if s["art"] == "woche"]) == 8
assert spalten[3]["ist"] == 11.0 and spalten[4]["key"] == D(2026, 11, 9) and spalten[4]["kap"] == 24.0
assert "Terminrisiko" in f.info.text() and f.details.rowCount() == len(einlastung.kritische(f.ein)) >= 1
assert "G-1" in [f.details.item(r, 0).text() for r in range(f.details.rowCount())]
assert f.details.item(0, 7).text() in ("knapp", "überschritten")
f.balken.gewaehlt.emit("LT7", D(2026, 11, 16))
assert f.woche == ("LT7", D(2026, 11, 16)) and "KW 47" in f.details_titel.text() and f.details.rowCount() >= 1
f.wochen.setValue(4)
assert len(f.tafel.tage) == 28 and db.einstellung("wochen") == "4"
f.wochen.setValue(8)
f.k_risiko.click()
assert f.woche is None and "Terminrisiko" in f.details_titel.text()
f.tafel.repaint()
app.processEvents()
assert len(f.tafel.flaechen) >= len([a for a in f.ein["auftraege"] if a["stuecke"]])
pdf = f.pdf(tmp / "auslastung.pdf")
assert Path(pdf).read_bytes().startswith(b"%PDF") and Path(pdf).stat().st_size > 3000
# P6 Terminauskunft: rechnet je Maschine, speichert nichts; P7 Arbeitsliste je Maschine
stand = db.stand()
ta = f.terminauskunft(zeigen=False)
assert ta.tabelle.rowCount() == 0 and "Laufzeit eingeben" in ta.antwort.text()
ta.dauer.eingabe.setText("6 h")
assert ta.tabelle.rowCount() == len(f.ein["maschinen"]) and "Am frühesten auf" in ta.antwort.text()
erste = ta.rechnen()
assert erste[0]["fertig"] <= erste[-1]["fertig"] and erste[0]["start"] >= HEUTE and db.stand() == stand
assert {x["maschine"]: x for x in erste}["LT7"]["fertig"] > erste[0]["fertig"]      # LT7 ist am vollsten
al = f.arbeitsliste_pdf(tmp / "arbeitsliste.pdf")
assert Path(al).read_bytes().startswith(b"%PDF") and Path(al).stat().st_size > 3000
# Soll und Ist
f.reiter.setCurrentIndex(2)
assert f.si_liste.rowCount() == 5 and f.si_maschinen.rowCount() == 3 and "stimmen überein" in f.si_info.text()
assert f.si_maschinen.item(2, 0).text() == "Gesamt" and f.si_maschinen.item(0, 4).text().startswith("+1 h 25 min (+6 %")
f.zeitraum.setCurrentIndex(4)                                      # letztes Jahr: nur F-4
assert f.si_liste.rowCount() == 1 and f.si_liste.item(0, 0).text() == "F-4"
f.zeitraum.setCurrentIndex(0)
si_csv = Path(f.soll_ist_csv(tmp / "sollist.csv")).read_text(encoding="utf-8-sig")
assert "F-2;" in si_csv and "Gesamt;5;" in si_csv
assert Path(f.soll_ist_pdf(tmp / "sollist.pdf")).read_bytes().startswith(b"%PDF")
# Einstellungen
f.reiter.setCurrentIndex(4)
assert f.e_maschinen.rowCount() == len(db.maschinen()) and f.e_felder.rowCount() == 1 \
    and str(db.pfad.parent) in f.e_pfad.text()          # SQLite: Datei, PostgreSQL: Ordner
f.e_form.setCurrentIndex(f.e_form.findData("uhr"))
f.e_ohne.setCurrentIndex(f.e_ohne.findData("h"))
f.e_samstag.setValue(6)
f.e_vorlauf.setValue(2)                                            # P2: gilt sofort, kein Speichern-Knopf
assert not hasattr(f, "k_speichern")
assert db.einstellung("laufzeit_form") == "uhr" and db.einstellung("ohne_einheit") == "h" and db.zahl("vorlauf_tage") == 2
assert f.ein["kapazitaet"][("LT7", D(2026, 11, 14))] == 6.0 and laufzeit.lesen("2", db.einstellung("ohne_einheit")) == 120
f.reiter.setCurrentIndex(0)
assert f.liste.item(0, 3).text().endswith(" h") and ":" in f.liste.item(0, 3).text()
f.reiter.setCurrentIndex(4)
assert f.maschine_bearbeiten(neu=True, werte=("T30", 7.5, True)) and f.e_maschinen.rowCount() == len(db.maschinen())
f.e_maschinen.selectRow(f.e_maschinen.rowCount() - 1)
# P5 Sperrtage je Maschine: der Tag hat keine Kapazität, nur an dieser Maschine
assert f.maschine_bearbeiten(werte=("T30", 7.5, True, "17.11.2026-18.11.2026; 20.11.2026"))
zeile = f.e_maschinen.rowCount() - 1
assert "17.11.2026" in f.e_maschinen.item(zeile, 3).text()
assert f.ein["kapazitaet"][("T30", D(2026, 11, 17))] == 0 and f.ein["kapazitaet"][("T30", D(2026, 11, 20))] == 0
assert f.ein["kapazitaet"][("T30", D(2026, 11, 19))] == 7.5 and f.ein["kapazitaet"][("LT7", D(2026, 11, 17))] > 0
f.e_maschinen.selectRow(zeile)
gemeldet = []
f.meldung = gemeldet.append
assert not f.maschine_bearbeiten(werte=("T30", 7.5, True, "irgendwann"))            # unlesbar: Meldung, nichts gespeichert
assert "kein Datum" in gemeldet[0] and "17.11.2026" in {m["name"]: m for m in db.maschinen()}["T30"]["sperrtage"]
del f.meldung
f.e_maschinen.selectRow(zeile)
assert f.maschine_entfernen() and "T30" not in [m["name"] for m in db.maschinen()]
assert f.feld_bearbeiten(neu=True, name="Bearbeiter") and f.e_felder.rowCount() == 2
f.e_felder.selectRow(1)
assert f.feld_bearbeiten(name="Programmierer") and [x["name"] for x in db.zusatzfelder()] == ["Material", "Programmierer"]
f.e_felder.selectRow(1)
assert f.feld_entfernen(fragen=False) and f.e_felder.rowCount() == 1
assert f.jetzt_sichern().exists()
f.reiter.setCurrentIndex(5)                                        # P8 Hilfe im Programm
hilfe_text = f.hilfe.toPlainText()
assert all(w in hilfe_text for w in ("Papierkorb", "Terminauskunft", "Arbeitsliste", "Sperrtage", "1 Stunde 30 Minuten"))
# anderer Platz speichert: der Takt lädt neu
f.reiter.setCurrentIndex(0)
vorher = f.liste.rowCount()
platz2 = daten.Daten(db.pfad)
platz2.auftrag_speichern(dict(nummer="P-2", maschine="T11", kalk_min=60))
platz2.schliessen()
f.takt()
assert f.liste.rowCount() == vorher + 1
# Datenbank an anderem Ort (gemeinsamer Ordner): wird dorthin kopiert und gemerkt
alt_basis, ort.basis = ort.basis, lambda: tmp / "programm"
gemeinsam = tmp / "gemeinsam" / "Auslastung.db"
assert f.datenbank_waehlen(gemeinsam) and f.db.pfad == gemeinsam
assert PG_TEST or len(f.db.auftraege()) == vorher + 1 + 5    # Prüflauf: je Pfad eine eigene, neue PostgreSQL-Datenbank
assert ort.datenbank() == gemeinsam and "gemeinsam" in (tmp / "programm" / ort.INI).read_text(encoding="utf-8")
os.environ["RLA_DATENBANK"] = str(tmp / "x.db")
assert ort.datenbank() == tmp / "x.db"
del os.environ["RLA_DATENBANK"]
ort.basis = alt_basis
f.close()
ok("R5 Fenster: Aufträge, Dialoge mit Laufzeit-Rückmeldung, Auslastung, Soll und Ist, Einstellungen, PDF, zweiter Platz")

# ---------------------------------------------------------------- R7 Benutzerrechte und Änderungsverlauf
chef = daten.Daten(tmp / "rechte" / "Auslastung.db", wer="Chef")
assert chef.wer == "chef" and not chef.rechte_an() and chef.rolle() == daten.VERWALTUNG      # ohne Benutzer: alles frei
assert chef.rolle("irgendwer") == daten.VERWALTUNG and chef.darf("einstellungen", "irgendwer")
assert "Verwaltung" in fehler(chef.benutzer_speichern, "meier", daten.WERKSTATT)             # erster: Verwaltung
chef.benutzer_speichern("Chef", daten.VERWALTUNG)
chef.benutzer_speichern("Meier", daten.WERKSTATT)
chef.benutzer_speichern("planer", daten.PLANUNG)
assert chef.rechte_an() and [b["name"] for b in chef.benutzer()] == ["chef", "meier", "planer"]
assert chef.rolle("MEIER") == daten.WERKSTATT and chef.rolle("fremd") == daten.LESEN         # Vorgabe: nur lesen
assert chef.darf("melden", "meier") and not chef.darf("auftraege", "meier") and not chef.darf("melden", "fremd")
assert chef.darf("auftraege", "planer") and not chef.darf("einstellungen", "planer") and chef.darf("einstellungen")
chef.einstellung_setzen("rolle_vorgabe", daten.WERKSTATT)
assert chef.rolle("fremd") == daten.WERKSTATT
chef.einstellung_setzen("rolle_vorgabe", daten.LESEN)
assert "gibt es schon" in fehler(chef.benutzer_speichern, "meier", daten.PLANUNG)
assert "Verwaltung" in fehler(chef.benutzer_speichern, "chef", daten.PLANUNG, "chef")        # letzter Verwalter bleibt
assert "Verwaltung" in fehler(chef.benutzer_loeschen, "chef")
chef.benutzer_speichern("mayer", daten.WERKSTATT, alt="meier")
assert chef.rolle("mayer") == daten.WERKSTATT and chef.rolle("meier") == daten.LESEN
chef.benutzer_speichern("meier", daten.WERKSTATT, alt="mayer")
# Änderungsverlauf: wer hat wann was getan
v1 = chef.auftrag_speichern(dict(nummer="V-1", maschine="LT7", kalk_min=90, liefertermin="20.11.2026"))
chef.auftrag_speichern(dict(chef.auftrag(v1), kalk_min=120, kunde="Kramer"))
chef.auftrag_speichern(dict(chef.auftrag(v1)))                                               # nichts geändert: kein Eintrag
platz_meier = daten.Daten(chef.pfad, wer="meier")
platz_meier.starten(v1)
platz_meier.stoppen(v1)
platz_meier.fertig_melden(v1, 100, HEUTE)
chef.wieder_oeffnen(v1)
chef.vorrang_setzen(v1, 1)
chef.auftrag_loeschen(v1)
chef.zurueckholen(v1)
verlauf = chef.verlauf(v1)[::-1]
assert [z["wer"] for z in verlauf] == ["chef", "chef", "meier", "meier", "meier", "chef", "chef", "chef", "chef"]
assert verlauf[0]["was"] == "angelegt (LT7, 1 h 30 min)"
assert verlauf[1]["was"] == "geändert (Kunde: leer → Kramer; Kalkulierte Laufzeit: 1 h 30 min → 2 h 0 min)"
assert [z["was"].split(" (")[0] for z in verlauf[2:]] == [
    "gestartet", "gestoppt", "fertig gemeldet", "wieder geöffnet", "Reihenfolge: vorgezogen",
    "in den Papierkorb gelegt", "aus dem Papierkorb zurückgeholt"]
platz_meier.schliessen()
# Fenster je Rolle: gesperrte Knöpfe und Reiter, Name und Rolle unten
fm = Hauptfenster(daten.Daten(chef.pfad, wer="meier"), heute=HEUTE)                          # Werkstatt
fm.show()
app.processEvents()
assert fm.waehlen(v1) and "meier (Werkstatt)" in fm.wer_zeile.text()
assert fm.k_uhr.isEnabled() and fm.k_fertig.isEnabled() and not fm.k_neu.isEnabled() and not fm.k_aendern.isEnabled()
assert not fm.k_loeschen.isEnabled() and not fm.k_reihe.isEnabled() and not fm.a_csv_ein.isEnabled()
assert not fm.a_papierkorb.isEnabled() and fm.a_verlauf.isEnabled() and not fm.reiter.isTabEnabled(4)
assert fm.neu(zeigen=False) is None and fm.aendern(zeigen=False) is None and "Werkstatt" in fm.statusBar().currentMessage()
fm.loeschen()
fm.reihenfolge(-1)
assert fm.csv_einlesen(tmp / "neu.csv", fragen=False) is None and fm.papierkorb(zeigen=False) is None
assert chef.auftrag(v1)["vorrang"] > 0 and len(chef.auftraege()) == 1                        # nichts davon ist passiert
fm.uhr_schalten()
assert chef.auftrag(v1)["start_am"] and fm.terminauskunft(zeigen=False) is not None
vd = fm.verlauf(zeigen=False)
assert vd.liste.rowCount() == 10 and vd.liste.item(0, 1).text() == "meier" and vd.liste.item(0, 2).text() == "gestartet"
fm.db.schliessen()
fm.close()
fl = Hauptfenster(daten.Daten(chef.pfad, wer="besucher"), heute=HEUTE)                       # nicht eingetragen: nur lesen
fl.show()
app.processEvents()
assert fl.waehlen(v1) and "besucher (Nur lesen)" in fl.wer_zeile.text() and not fl.k_uhr.isEnabled()
assert not fl.k_fertig.isEnabled() and not fl.k_neu.isEnabled() and not fl.reiter.isTabEnabled(4)
fl.uhr_schalten()
assert fl.fertig_melden(zeigen=False) is None and chef.auftrag(v1)["start_am"] and chef.auftrag(v1)["status"] != daten.FERTIG
assert Path(fl.pdf(tmp / "lesen.pdf")).read_bytes().startswith(b"%PDF")                      # ansehen und drucken geht
fl.db.schliessen()
fl.close()
fc = Hauptfenster(chef, heute=HEUTE)                                                         # Verwaltung
fc.reiter.setCurrentIndex(4)
app.processEvents()
assert fc.reiter.isTabEnabled(4) and fc.e_benutzer.rowCount() == 3 and "Rechte sind an" in fc.e_rechte_info.text()
assert fc.benutzer_bearbeiten(neu=True, werte=("Schulz", daten.PLANUNG)) and fc.e_benutzer.rowCount() == 4
fc.e_benutzer.selectRow(3)
assert fc.e_benutzer.item(3, 0).text() == "schulz" and fc.e_benutzer.item(3, 1).text() == "Planung"
assert fc.benutzer_bearbeiten(werte=("schulz", daten.LESEN)) and chef.rolle("schulz") == daten.LESEN
fc.e_benutzer.selectRow(3)
assert fc.benutzer_entfernen() and fc.e_benutzer.rowCount() == 3
fc.e_rolle_vorgabe.setCurrentIndex(fc.e_rolle_vorgabe.findData(daten.WERKSTATT))
assert chef.einstellung("rolle_vorgabe") == daten.WERKSTATT and fc.e_rolle_vorgabe.findData(daten.VERWALTUNG) < 0
gemeldet = []
fc.meldung = gemeldet.append
fc.e_benutzer.selectRow(0)
assert not fc.benutzer_entfernen() and "Verwaltung" in gemeldet[0]                           # letzter Verwalter bleibt
for name in ("meier", "planer", "chef"):                                                     # alle weg: Rechte wieder aus
    chef.benutzer_loeschen(name)
fc.laden()
assert not chef.rechte_an() and "Rechte sind aus" in fc.e_rechte_info.text() and fc.wer_zeile.text() == ""
fc.close()
ok("R7 Benutzerrechte: vier Rollen nach Anmeldename, gesperrte Knöpfe und Reiter, Änderungsverlauf je Auftrag")

# ---------------------------------------------------------------- R8 Arbeitsgänge, mehrere Maschinen
db8 = daten.Daten(tmp / "acht.db", wer="planer")
assert not db8.mit_gaengen() and daten.VORGABEN["arbeitsgaenge"] == "0"            # Vorgabe: aus
for n, (m, minuten, termin) in enumerate((("LT7", 600, D(2026, 11, 13)), ("LT7", 300, D(2026, 11, 20)),
                                          ("T03", 1500, None), ("T11", 90, D(2026, 11, 12))), start=1):
    db8.auftrag_speichern(dict(nummer=f"E-{n}", maschine=m, kalk_min=minuten, liefertermin=termin))
aus8 = rechnung.grundlage(db8, HEUTE)
kern, eigen = einlastung.rechnen(aus8, schwelle=2), rechnung.planen(aus8, 2)


def _kurz(ein):
    return sorted((a["id"], a["start"], a["fertig"], a["lieferbar"], a["puffer"], a["risiko"],
                   tuple((t, round(v, 6), round(b, 6)) for t, v, b in a["stuecke"])) for a in ein["auftraege"])


assert _kurz(kern) == _kurz(eigen) and kern["risiko"] == eigen["risiko"] and kern["spaeter"] == eigen["spaeter"]
assert all(abs(sum(kern["belegt"][k].values()) - sum(eigen["belegt"][k].values())) < 1e-6 for k in kern["belegt"])
assert "plan" in rechnung.einlasten(db8, HEUTE)[1]
for a in db8.auftraege():
    db8.auftrag_loeschen(a["id"])
db8.papierkorb_leeren(alle=True)

# Auftrag auf zwei Maschinen: die Teile laufen gleichzeitig, fertig ist der Auftrag mit dem letzten Teil
m1 = db8.auftrag_speichern(dict(nummer="M-1", kunde="Kramer", liefertermin=D(2026, 11, 20), gaenge=[
    dict(name="Teil 1", platz="T11", kalk_min=240), dict(name="Teil 2", platz="LT7", kalk_min=720, gleichzeitig=True)]))
a = db8.auftrag(m1)
assert (a["maschine"], a["kalk_min"], a["status"]) == ("T11 + LT7", 960, daten.OFFEN)
assert [g["stufe"] for g in a["gaenge"]] == [0, 0] and len(db8.bereit(a["gaenge"])) == 2
_aus, ein = rechnung.einlasten(db8, HEUTE)
teile = {x["maschine"]: x for x in ein["auftraege"]}
assert teile["T11"]["fertig"] == HEUTE and teile["LT7"]["fertig"] == D(2026, 11, 12)
assert teile["LT7"]["stuecke"] == [(HEUTE, 0.0, 8.0), (D(2026, 11, 12), 0.0, 4.0)]
plan = ein["plan"][m1]
assert (plan["start"], plan["fertig"], plan["lieferbar"], plan["risiko"]) == (
    HEUTE, D(2026, 11, 12), D(2026, 11, 16), einlastung.OK)
assert ein["risiko"][einlastung.OK] == 1                           # ein Auftrag, nicht zwei
db8.starten(m1, gang_id=a["gaenge"][1]["id"])
assert db8.auftrag(m1)["status"] == daten.LAEUFT and db8.uhr_laeuft()
db8.fertig_melden(m1, 700, HEUTE, gang_id=a["gaenge"][1]["id"])
assert db8.auftrag(m1)["status"] == daten.LAEUFT and not db8.uhr_laeuft()
db8.fertig_melden(m1, 250, D(2026, 11, 12))                        # ohne Angabe: der nächste, der an der Reihe ist
a = db8.auftrag(m1)
assert (a["status"], a["ist_min"], a["fertig_am"]) == (daten.FERTIG, 950, "2026-11-12")
si = rechnung.soll_ist(db8)
assert [(s["maschine"], s["kalk_min"], s["ist_min"]) for s in si["maschinen"]] == [("LT7", 720, 700), ("T11", 240, 250)]
assert si["gesamt"]["anzahl"] == 1 and si["gesamt"]["ist_min"] == 950
db8.wieder_oeffnen(m1)                                             # die letzte fertige Zeile ist wieder offen
a = db8.auftrag(m1)
assert a["status"] == daten.LAEUFT and [g["status"] for g in a["gaenge"]] == [daten.FERTIG, daten.OFFEN]
db8.auftrag_loeschen(m1)

# Arbeitsgänge nacheinander: Laser, Entgraten, Fremdarbeit
db8.einstellung_setzen("arbeitsgaenge", "1")
db8.maschine_speichern("Entgraten", 8, True)
for falsch in ("Fremdarbeit", "A + B", "A → B"):
    try:
        db8.maschine_speichern(falsch)
        raise AssertionError(falsch)
    except daten.Fehler:
        pass
gaenge = [dict(name="Laser", platz="LT7", kalk_min=360), dict(name="Entgraten", platz="Entgraten", kalk_min=180),
          dict(name="Verzinken", platz="Fremdarbeit", tage=5)]
g1 = db8.auftrag_speichern(dict(nummer="G-1", kunde="Voss", liefertermin=D(2026, 11, 20), gaenge=gaenge))
db8.einstellung_setzen("fremd_tage", "")   # hier: Fremdarbeit an jedem Tag (Abholtage Mo/Mi prüft R33)
a = db8.auftrag(g1)
assert (a["maschine"], a["kalk_min"]) == ("LT7 → Entgraten → Fremdarbeit", 540)
assert [g["stufe"] for g in a["gaenge"]] == [0, 1, 2] and [g["name"] for g in db8.bereit(a["gaenge"])] == ["Laser"]
_aus, ein = rechnung.einlasten(db8, HEUTE)
je = {x["gang_name"]: x for x in ein["auftraege"]}
assert je["Laser"]["stuecke"] == [(HEUTE, 0.0, 6.0)]
# Übergangszeit 0: Entgraten beginnt am selben Tag, aber erst zur Tagesstunde, zu der der Laser fertig ist
assert je["Entgraten"]["stuecke"] == [(HEUTE, 6.0, 8.0), (D(2026, 11, 12), 0.0, 1.0)]
assert (je["Verzinken"]["start"], je["Verzinken"]["fertig"], je["Verzinken"]["stuecke"]) == (
    D(2026, 11, 12), D(2026, 11, 19), [])                          # 5 Arbeitstage, ohne Kapazität
plan = ein["plan"][g1]
assert (plan["start"], plan["fertig"], plan["durchlauf"], plan["lieferbar"]) == (
    HEUTE, D(2026, 11, 19), 7, D(2026, 11, 23))
assert plan["risiko"] == einlastung.UEBER and len(rechnung.kritische(ein)) == 1    # lieferbar nach dem 20.11.
db8.maschine_speichern("Entgraten", 8, True, alt="Entgraten", uebergang=1)         # ein Arbeitstag Übergang
_aus, ein = rechnung.einlasten(db8, HEUTE)
je = {x["gang_name"]: x for x in ein["auftraege"]}
assert je["Entgraten"]["stuecke"] == [(D(2026, 11, 12), 0.0, 3.0)] and je["Verzinken"]["fertig"] == D(2026, 11, 19)
# ein zweiter Auftrag nutzt die Lücke am Arbeitsplatz Entgraten, obwohl er später an der Reihe ist
g2 = db8.auftrag_speichern(dict(nummer="G-2", liefertermin=D(2026, 11, 27), gaenge=[
    dict(name="Entgraten", platz="Entgraten", kalk_min=120)]))
_aus, ein = rechnung.einlasten(db8, HEUTE)
assert ein["plan"][g2]["fertig"] == HEUTE
db8.auftrag_loeschen(g2)
# Terminauskunft rechnet auch mit Arbeitsgängen je Maschine für sich
frage = {x["maschine"]: x for x in rechnung.auskunft(db8, 480, HEUTE)}
assert frage["T03"]["fertig"] == HEUTE and frage["T03"]["lieferbar"] == D(2026, 11, 13)
assert frage["LT7"]["fertig"] == D(2026, 11, 12) and frage["LT7"]["lieferbar"] == D(2026, 11, 16)
# streng nacheinander
laser, entgraten, zink = (g["id"] for g in a["gaenge"])
for versuch in (lambda: db8.starten(g1, gang_id=entgraten), lambda: db8.fertig_melden(g1, 100, gang_id=zink)):
    try:
        versuch()
        raise AssertionError("nicht an der Reihe")
    except daten.Fehler as e:
        assert "noch nicht an der Reihe" in str(e) and "Laser" in str(e)
db8.starten(g1, jetzt=datetime.datetime(2026, 11, 11, 7, 0))
assert db8.stoppen(g1, jetzt=datetime.datetime(2026, 11, 11, 9, 30)) == 150
db8.fertig_melden(g1, 370, HEUTE)
db8.fertig_melden(g1, 200, D(2026, 11, 12))
a = db8.auftrag(g1)
assert a["status"] == daten.LAEUFT and [g["name"] for g in db8.bereit(a["gaenge"])] == ["Verzinken"]
db8.starten(g1, jetzt=datetime.datetime(2026, 11, 9, 8, 0))        # schon am Montag weggegeben
assert not db8.uhr_laeuft()                                        # Fremdarbeit: keine Uhr
_aus, ein = rechnung.einlasten(db8, HEUTE)
assert ein["plan"][g1]["fertig"] == D(2026, 11, 16)                # 5 Arbeitstage ab dem Start
db8.fertig_melden(g1, None, D(2026, 11, 17))                       # Fremdarbeit braucht keine Laufzeit
a = db8.auftrag(g1)
assert (a["status"], a["ist_min"], a["fertig_am"]) == (daten.FERTIG, 570, "2026-11-17")
assert [(s["maschine"], s["ist_min"]) for s in rechnung.soll_ist(db8)["maschinen"]] == [("Entgraten", 200), ("LT7", 370)]
gem8 = rechnung.gemessen(db8, rechnung.grundlage(db8, D(2026, 11, 18)), D(2026, 11, 18), 1)
assert abs(gem8["stunden"][("LT7", D(2026, 11, 9))] - 370 / 60) < 1e-9 and gem8["laeufe"] == 2
was = [v["was"] for v in db8.verlauf(g1)]
assert any(w.startswith("Arbeitsgänge: Laser (LT7, 6 h 0 min); Entgraten") for w in was)
assert "Laser: gestartet" in was and "Verzinken: fertig gemeldet" in was and "Laser: gestoppt (gelaufen 2 h 30 min)" in was
db8.maschine_speichern("Entgratung", 8, True, alt="Entgraten")                     # Umbenennen zieht die Gänge mit
assert db8.auftrag(g1)["maschine"] == "LT7 → Entgratung → Fremdarbeit"
try:
    db8.maschine_loeschen("Entgratung")
    raise AssertionError("Arbeitsplatz mit Arbeitsgängen")
except daten.Fehler:
    pass
# einteilig <-> mehrteilig: die gestoppte Zeit geht mit
e1 = db8.auftrag_speichern(dict(nummer="U-1", maschine="T03", kalk_min=300))
db8.starten(e1, jetzt=datetime.datetime(2026, 11, 11, 7, 0))
db8.stoppen(e1, jetzt=datetime.datetime(2026, 11, 11, 8, 0))
db8.auftrag_speichern(dict(db8.auftrag(e1), gaenge=[dict(platz="T03", kalk_min=200),
                                                   dict(platz="T11", kalk_min=100, gleichzeitig=True)]))
a = db8.auftrag(e1)
assert [g["gelaufen_min"] for g in a["gaenge"]] == [60, 0] and a["status"] == daten.LAEUFT
db8.auftrag_speichern(dict(a, bemerkung="eilt"))                   # ohne Schlüssel gaenge: Arbeitsgänge bleiben
assert len(db8.auftrag(e1)["gaenge"]) == 2 and db8.auftrag(e1)["bemerkung"] == "eilt"
db8.auftrag_speichern(dict(db8.auftrag(e1), gaenge=[], maschine="T03", kalk_min=300))
a = db8.auftrag(e1)
assert not a["gaenge"] and (a["maschine"], a["gelaufen_min"]) == ("T03", 60)
# CSV: mehrteilige Aufträge bleiben, wie sie im Programm stehen
db8.auftrag_speichern(dict(db8.auftrag(e1), gaenge=[dict(platz="T03", kalk_min=200),
                                                   dict(platz="T11", kalk_min=100, gleichzeitig=True)]))
csv8 = austausch.schreiben(db8, tmp / "acht.csv")
e8 = austausch.lesen(db8, csv8)
assert not e8["fehler"] and not e8["neu"] and not e8["geaendert"], e8
(tmp / "acht2.csv").write_text("Auftragsnummer;Maschine;Laufzeit;Liefertermin\nU-1;T03;5 h;30.11.2026\n"
                               "X-9;T03 + T11;5 h;\n", encoding="utf-8")
e8 = austausch.lesen(db8, tmp / "acht2.csv")
assert len(e8["geaendert"]) == 1 and "mehrere Arbeitsgänge" in e8["uebersprungen"][0] and "X-9" in e8["fehler"][0]
austausch.uebernehmen(db8, e8)
a = db8.auftrag(e1)
assert (a["maschine"], a["kalk_min"], a["liefertermin"]) == ("T03 + T11", 300, "2026-11-30")
# Vorlagen
db8.vorlage_speichern("Lasern und verzinken", [dict(name="Laser", platz="LT7"),
                                               dict(name="Verzinken", platz="Fremdarbeit", tage=5)])
try:
    db8.vorlage_speichern("Lasern und verzinken", [dict(name="Laser", platz="LT7")])
    raise AssertionError("Vorlage doppelt")
except daten.Fehler:
    pass
assert db8.vorlagen()[0]["gaenge"][1] == dict(name="Verzinken", platz="", kalk_min=0, tage=5, gleichzeitig=0)

# Fenster
f8 = Hauptfenster(db8, heute=HEUTE)
f8.show()
app.processEvents()
kopf8 = [f8.liste.horizontalHeaderItem(c).text() for c in range(f8.liste.columnCount())]
assert kopf8[6] == "Fertig (Plan)" and kopf8[12] == "Durchlaufzeit (Plan)" and not f8.liste.isColumnHidden(12)
d = f8.neu(zeigen=False)
assert d.mit_gaengen and not d.mehr.isChecked() and d.form.isRowVisible(d.maschine) and not d.form.isRowVisible(d.gaenge)
d.nummer.setText("G-3")
d.kalk.eingabe.setText("2 h")
d.mehr.setChecked(True)                                            # Maschine und Laufzeit werden die erste Zeile
assert not d.form.isRowVisible(d.maschine) and d.form.isRowVisible(d.gaenge) and len(d.gaenge.zeilen) == 1
assert d.gaenge.vorlage.count() == 2
d.gaenge._vorlage(1)                                               # Vorlage übernehmen, im Auftrag ändern
assert [z["name"] for z in d.gaenge.zeilen] == ["Laser", "Verzinken"] and d.gaenge.zeilen[1]["zeit"] == "5 Arbeitstage"
assert not d.speichern() and "Zeile 1" in d.fehler.text()          # Laufzeit fehlt noch
d.gaenge.tabelle.item(0, 2).setText("1:30")
d.gaenge.hinzu(name="Entgraten", platz="Entgratung", zeit="45 min")
d.gaenge.schieben(-1, 2)                                           # vor die Fremdarbeit
assert d.speichern()
a = db8.auftrag(nummer="G-3")
assert a["maschine"] == "LT7 → Entgratung → Fremdarbeit" and [g["kalk_min"] for g in a["gaenge"]] == [90, 45, 0]
f8.laden()
assert f8.waehlen(a["id"]) and f8.k_uhr.text() == "Start"
f8.uhr_schalten()
assert f8.k_uhr.text() == "Stopp" and "0 von 3 fertig, jetzt Laser" in f8.liste.item(f8.liste.currentRow(), 5).text()
assert f8.liste.item(f8.liste.currentRow(), 12).text().endswith("Arbeitstage")
fd = f8.fertig_melden(zeigen=False)
assert "„Laser“" in fd.windowTitle() and not fd.fremd
fd.ist.eingabe.setText("1 h 40 min")
assert fd.speichern()
f8.laden()
f8.waehlen(a["id"])
assert f8.k_oeffnen.isVisible() and f8.k_oeffnen.text() == "Letzten Arbeitsgang wieder öffnen"
assert "1 von 3 fertig, jetzt Entgraten" in f8.liste.item(f8.liste.currentRow(), 5).text()
f8.wieder_oeffnen()
assert db8.auftrag(a["id"])["gaenge"][0]["status"] == daten.OFFEN
# zwei Teile gleichzeitig: der Knopf fragt, welcher
f8.waehlen(e1)
assert f8.k_uhr.text() == "Start / Stopp …"
t03, t11 = (g["id"] for g in db8.auftrag(e1)["gaenge"])
f8.uhr_schalten(gang_id=t11)
assert [bool(g["start_am"]) for g in db8.auftrag(e1)["gaenge"]] == [False, True]
fd = f8.fertig_melden(zeigen=False, gang_id=t11)
fd.ist.eingabe.setText("95")
assert fd.speichern() and db8.auftrag(e1)["gaenge"][1]["ist_min"] == 95
# Einstellungen: Schalter, Übergangszeit, Vorlagen
f8.reiter.setCurrentIndex(4)
app.processEvents()
assert f8.e_gaenge.isChecked() and not f8.e_maschinen.isColumnHidden(4) and f8.e_vorlagen.rowCount() == 1
assert f8.g_maschinen.title() == "Maschinen und Arbeitsplätze"
assert f8.vorlage_bearbeiten(neu=True, werte=("Nur Laser", [dict(name="Laser", platz="T03")]))
f8.e_vorlagen.selectRow(1)
assert f8.vorlage_entfernen() and len(db8.vorlagen()) == 1
zeile = [m["name"] for m in db8.maschinen()].index("Entgratung")
f8.e_maschinen.selectRow(zeile)
assert f8.maschine_bearbeiten(werte=("Entgratung", 8, True, "", 2)) and "2 Arbeitstage" in f8.e_maschinen.item(zeile, 4).text()
f8.e_gaenge.setChecked(False)                                      # ausschalten: vorhandene Aufträge bleiben
assert not db8.mit_gaengen() and f8.e_maschinen.isColumnHidden(4) and not f8.e_vorlagen.isVisible()
assert len(db8.auftrag(a["id"])["gaenge"]) == 3
d = f8.aendern(a["id"], zeigen=False)                              # ein Auftrag mit Arbeitsgängen zeigt sie weiter
assert d.mit_gaengen and d.mehr.isChecked() and d.gaenge.art == "gaenge"
d = f8.neu(zeigen=False)                                           # sonst: nur „auf mehrere Maschinen aufteilen“
assert not d.mit_gaengen and d.gaenge.art == "teile" and "mehrere Maschinen" in d.mehr.text()
d.nummer.setText("M-2")
d.maschine.setCurrentText("T11")
d.kalk.eingabe.setText("3 h")
d.mehr.setChecked(True)
assert [z["platz"] for z in d.gaenge.zeilen] == ["T11", "LT7"] and d.gaenge.tabelle.isColumnHidden(3)
assert d.gaenge.tabelle.isColumnHidden(0) and d.gaenge.tabelle.isColumnHidden(4)
d.gaenge.tabelle.item(1, 2).setText("4,5 h")
assert d.speichern()
a = db8.auftrag(nummer="M-2")
assert (a["maschine"], a["kalk_min"], [g["gleichzeitig"] for g in a["gaenge"]]) == ("T11 + LT7", 450, [0, 1])
f8.reiter.setCurrentIndex(1)                                       # Auslastung und Arbeitsliste mit Arbeitsgängen
app.processEvents()
pdf8 = f8.arbeitsliste_pdf(tmp / "acht.pdf")
assert Path(pdf8).stat().st_size > 2000 and Path(f8.pdf(tmp / "acht-auslastung.pdf")).stat().st_size > 2000
f8.close()
if not PG_TEST:       # alte SQLite-Datei von Hand gebaut: nur ohne PostgreSQL-Prüflauf
    # eine Datenbank vom Stand 3 (Version 1.2 ohne Arbeitsgänge) wird nachgezogen
    alt8 = tmp / "stand3.db"
    con = db_roh.verbinden(alt8)
    con.executescript("".join(daten.SCHRITTE[:3]) + "INSERT INTO auftraege (nummer, maschine, kalk_min) VALUES "
                      "('ALT-1', 'LT7', 120); PRAGMA user_version = 3;")
    con.close()
    db9 = daten.Daten(alt8)
    assert db9.auftrag(nummer="ALT-1")["gaenge"] == [] and db9.maschinen()[0]["uebergang_tage"] == 0
    db9.schliessen()
db8.schliessen()
ok("R8 Arbeitsgänge (zuschaltbar, nacheinander, Übergangszeit, Fremdarbeit, Durchlaufzeit, Vorlagen) und Auftrag "
   "auf mehreren Maschinen")

# ---------------------------------------------------------------- R9 Planen wie an einer Plantafel (E1 bis E3)
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402

db9 = daten.Daten(tmp / "neun.db", wer="planer")
p1 = db9.auftrag_speichern(dict(nummer="P-1", maschine="LT7", kalk_min=960, liefertermin=D(2026, 11, 16)))   # 16 h
p2 = db9.auftrag_speichern(dict(nummer="P-2", maschine="LT7", kalk_min=960, liefertermin=D(2026, 11, 17)))
p3 = db9.auftrag_speichern(dict(nummer="P-3", maschine="LT7", kalk_min=480, liefertermin=D(2026, 11, 27)))
aus9, ein9 = rechnung.einlasten(db9, HEUTE)
assert [ein9["plan"][i]["fertig"] for i in (p1, p2, p3)] == [D(2026, 11, 12), D(2026, 11, 16), D(2026, 11, 17)]
assert [ein9["plan"][i]["risiko"] for i in (p1, p2, p3)] == [einlastung.KNAPP, einlastung.UEBER, einlastung.OK]
# E3 Ausweichmaschine: P-2 wäre auf T03 oder T11 heute und morgen fertig, niemand sonst wird schlechter
vor = rechnung.ausweichen(aus9, ein9, 2)
assert vor[p2]["fertig"] == D(2026, 11, 12) and vor[p2]["maschine"] in ("T03", "T11") and vor[p2]["tage"] == 2
assert vor[p2]["risiko"] == einlastung.KNAPP and p3 not in vor       # lieferbar 16.11., Termin 17.11.
db9.maschine_speichern("T03", 8, True, alt="T03", ausweich=False)                 # keine Ausweichmaschine mehr
db9.maschine_speichern("T11", 8, True, alt="T11", ausweich=False)
assert not rechnung.ausweichen(*rechnung.einlasten(db9, HEUTE), 2)
db9.maschine_speichern("T03", 8, True, alt="T03", ausweich=True)
# E2 Was-wäre-wenn: nur gerechnet, nichts gespeichert
probe = rechnung.rechnen(aus9, 2, probe=rechnung.Probe(samstag=8.0))
assert probe["plan"][p2]["fertig"] == D(2026, 11, 14) and ein9["plan"][p2]["fertig"] == D(2026, 11, 16)
probe = rechnung.rechnen(aus9, 2, probe=rechnung.Probe(zusatz={("LT7", D(2026, 11, 9)): 9.0}))   # 3 h je Tag Mi bis Fr
assert probe["kapazitaet"][("LT7", HEUTE)] == 11.0 and probe["plan"][p2]["fertig"] == D(2026, 11, 13)
probe = rechnung.rechnen(aus9, 2, probe=rechnung.Probe(maschine={p2: "T03"}))
diff = {x["id"]: x for x in rechnung.vergleich(ein9, probe)}
assert diff[p2]["fertig_neu"] == D(2026, 11, 12) and diff[p2]["schlechter"] < 0 and diff[p3]["tage"] == -4
assert db9.auftrag(p2)["maschine"] == "LT7" and db9.zahl("samstag_stunden") == 0
# E1 fester Platz: P-3 liegt fest ab heute, die anderen ordnen sich dahinter nach Liefertermin
davor = db9.festlegen(p3, HEUTE)
aus9, fest9 = rechnung.einlasten(db9, HEUTE)
assert [fest9["plan"][i]["fertig"] for i in (p3, p1, p2)] == [HEUTE, D(2026, 11, 13), D(2026, 11, 17)]
kippt = [x["id"] for x in rechnung.vergleich(ein9, fest9) if x["schlechter"] > 0]
assert kippt == [p1] and fest9["plan"][p1]["risiko"] == einlastung.UEBER
db9.zuruecksetzen(davor)
assert db9.auftrag(p3)["fest_ab"] is None
db9.festlegen(p3, D(2026, 11, 13), "T03")                          # anderer Tag und andere Maschine
a = db9.auftrag(p3)
assert (a["fest_ab"], a["maschine"]) == ("2026-11-13", "T03")
aus9, fest9 = rechnung.einlasten(db9, HEUTE)
assert fest9["plan"][p3]["start"] == D(2026, 11, 13) and fest9["plan"][p1]["fertig"] == D(2026, 11, 12)
# ein später angelegter dringender Auftrag füllt die freien Stunden vor dem festen Platz
p4 = db9.auftrag_speichern(dict(nummer="P-4", maschine="T03", kalk_min=600, liefertermin=D(2026, 11, 13)))
_aus, fest9 = rechnung.einlasten(db9, HEUTE)
je9 = {x["id"]: x for x in fest9["auftraege"]}
assert je9[p3]["stuecke"] == [(D(2026, 11, 13), 0.0, 8.0)]
assert [t for t, _v, _b in je9[p4]["stuecke"]] == [HEUTE, D(2026, 11, 12)]
was = [v["was"] for v in db9.verlauf(p3)]
assert was[0] == "in der Plantafel verschoben: fest ab 13.11.2026 auf T03" and "Verschieben rückgängig gemacht" in was
db9.fertig_melden(p4, 600, HEUTE)
db9.zusatzstunden_setzen({("LT7", D(2026, 11, 16)): 4, ("T03", D(2026, 11, 2)): 5})
assert db9.zusatzstunden(D(2026, 11, 9)) == {("LT7", D(2026, 11, 16)): 4.0}       # vergangene Wochen zählen nicht
db9.zusatzstunden_setzen({})

# Fenster: ziehen, Rückgängig, lösen, Was-wäre-wenn, Vorschlag
f9 = Hauptfenster(db9, heute=HEUTE)
f9.resize(1400, 860)
f9.show()
f9.reiter.setCurrentIndex(1)
app.processEvents()
tafel = f9.tafel
tafel.repaint()
balken = next(rect for rect, a in tafel.flaechen if a["id"] == p1)
zeile_t11 = tafel.KOPF + f9.ein["maschinen"].index("T11") * tafel.ZEILE + tafel.ZEILE / 2
ziel = QPointF(tafel._x(D(2026, 11, 17)) + 2, zeile_t11)
assert tafel.ziel_bei(ziel) == ("T11", D(2026, 11, 17))
assert tafel.ziel_bei(QPointF(tafel._x(D(2026, 11, 9)) + 2, zeile_t11)) == ("T11", HEUTE)   # nie vor heute
assert tafel.ziel_bei(QPointF(10, zeile_t11)) is None


def _maus(art, punkt, knopf=Qt.LeftButton):
    return QMouseEvent(art, punkt, tafel.mapToGlobal(punkt.toPoint()), knopf, knopf, Qt.NoModifier)


tafel.mousePressEvent(_maus(QEvent.MouseButtonPress, balken.center()))
tafel.mouseReleaseEvent(_maus(QEvent.MouseButtonRelease, balken.center()))     # Klick ohne Ziehen verschiebt nichts
assert db9.auftrag(p1)["fest_ab"] is None and not f9.k_rueck.isVisible()
tafel.mousePressEvent(_maus(QEvent.MouseButtonPress, balken.center()))
tafel.mouseMoveEvent(_maus(QEvent.MouseMove, ziel))
assert tafel.ziel == ("T11", D(2026, 11, 17))
tafel.repaint()
tafel.mouseReleaseEvent(_maus(QEvent.MouseButtonRelease, ziel))
a = db9.auftrag(p1)
assert (a["fest_ab"], a["maschine"]) == ("2026-11-17", "T11")
assert f9.k_rueck.isVisible() and "P-1 liegt jetzt fest ab Di 17.11.2026 auf T11" in f9.zug_zeile.text()
assert "kippt der Termin bei: P-1" in f9.zug_zeile.text()
tafel.repaint()
assert any(a.get("fest") for _r, a in tafel.flaechen)
f9.reiter.setCurrentIndex(0)
app.processEvents()
f9.waehlen(p1)
assert "fest ab 17.11.2026" in f9.liste.item(f9.liste.currentRow(), 5).text() and f9.a_loesen.isEnabled()
f9.reiter.setCurrentIndex(1)
assert f9.verschieben_rueckgaengig() and not f9.k_rueck.isVisible()
a = db9.auftrag(p1)
assert (a["fest_ab"], a["maschine"]) == (None, "LT7")
f9.platz_loesen(p3)
assert db9.auftrag(p3)["fest_ab"] is None
# Vorschlag Ausweichmaschine in der Liste der Aufträge mit Terminrisiko
app.processEvents()
assert not f9.details.isColumnHidden(8) and f9.k_vorschlag.isVisible() and p2 in f9.vorschlag
zeile = [f9.details.item(r, 0).data(Qt.UserRole) for r in range(f9.details.rowCount())].index(p2)
assert f9.details.item(zeile, 8).text().startswith("auf T03 fertig") and "früher" in f9.details.item(zeile, 8).text()
f9.details.selectRow(zeile)
assert f9.k_vorschlag.isEnabled() and f9.vorschlag_uebernehmen()
assert db9.auftrag(p2)["maschine"] == "T03" and db9.verlauf(p2)[0]["was"] == "geändert (Maschine: LT7 → T03)"
db9.maschine_wechseln(p2, "LT7")
f9.laden()
# Was-wäre-wenn
wd = f9.was_waere_wenn(zeigen=False)
assert not wd.diff and "kein Fertig-Tag" in wd.ergebnis.text()
wd.samstag.setValue(8)
assert wd.diff and "früher fertig" in wd.ergebnis.text() and wd.tabelle.rowCount() == len(wd.diff)
wd.zusatz_setzen("LT7", D(2026, 11, 9), 9)
wd.wechsel_setzen(p3, "T11")
assert wd.annahmen.rowCount() == 2 and wd.annahmen.item(1, 1).text() == "T03 → T11"
wd.entfernen(1)
assert wd.annahmen.rowCount() == 1 and not wd.wechsel
wd.wechsel_setzen(p2, "T03")
assert db9.zahl("samstag_stunden") == 0 and db9.auftrag(p2)["maschine"] == "LT7"  # bis hier nichts gespeichert
assert wd.uebernehmen()
assert db9.zahl("samstag_stunden") == 8 and db9.auftrag(p2)["maschine"] == "T03"
assert db9.zusatzstunden() == {("LT7", D(2026, 11, 9)): 9.0} and f9.ein["kapazitaet"][("LT7", HEUTE)] == 10.25  # 9 h auf Mi bis Sa
# Rechte: Werkstatt darf nicht verschieben
db9.benutzer_speichern("planer", daten.VERWALTUNG)
w9 = daten.Daten(tmp / "neun.db", wer="halle")
db9.benutzer_speichern("halle", daten.WERKSTATT)
fw9 = Hauptfenster(w9, heute=HEUTE)
fw9.reiter.setCurrentIndex(1)
app.processEvents()
assert not fw9.tafel.ziehbar and not fw9.tafel_verschoben(p1, None, "T11", D(2026, 11, 18))
assert w9.auftrag(p1)["fest_ab"] is None
fw9.close()
f9.close()
w9.schliessen()
db9.schliessen()
ok("R9 Plantafel: Auftrag mit der Maus verschieben (fester Platz, Rückgängig, lösen), Was-wäre-wenn, Ausweichmaschine")

# ---------------------------------------------------------------- R10 Werkstatt-Ansicht und Grund bei Stopp (1.4)
from PySide6.QtCore import QDate, QTime  # noqa: E402
from PySide6.QtWidgets import QDialog  # noqa: E402
from rl_auslastung.fenster import StoppDialog  # noqa: E402

db10 = daten.Daten(tmp / "zehn.db")
assert db10.stoppgruende() == ["Störung", "Material fehlt", "Rüsten", "Pause", "anderer Auftrag"]
assert db10.einstellung("stopp_fragen") == "1"
w1 = db10.auftrag_speichern(dict(nummer="W-1", kunde="Kramer", maschine="LT7", kalk_min=240,
                                 liefertermin=D(2026, 11, 13), bemerkung="Kiste 4"))
w2 = db10.auftrag_speichern(dict(nummer="W-2", kunde="Holt", maschine="LT7", kalk_min=120, liefertermin=D(2026, 11, 20)))
w3 = db10.auftrag_speichern(dict(nummer="W-3", kunde="Abel", maschine="T03", kalk_min=60, liefertermin=D(2026, 11, 20)))
T = datetime.datetime(2026, 11, 11, 7, 0)
M = datetime.timedelta
db10.starten(w1, T)
assert db10.stoppen(w1, T + M(minutes=60), grund="Material fehlt") == 60
assert db10.offener_stopp(w1) == "Material fehlt"
db10.starten(w1, T + M(minutes=90))                                 # 30 Minuten Stillstand
assert db10.offener_stopp(w1) == ""
db10.stoppen(w1, T + M(minutes=120), grund="Störung")
db10.starten(w1, T + M(minutes=130))                                # 10 Minuten
db10.stoppen(w1, T + M(minutes=150), grund="Material fehlt")        # bleibt offen: zählt nur in der Anzahl
db10.starten(w2, T + M(minutes=150))
db10.stoppen(w2, T + M(minutes=160))                                # ohne Grund: keine Aufzeichnung
u = rechnung.unterbrechungen(db10)
assert [(x["grund"], x["anzahl"], x["minuten"], x["gemessen"]) for x in u] == [
    ("Material fehlt", 2, 30, 1), ("Störung", 1, 10, 1), ("Gesamt", 3, 40, 2)], u
assert rechnung.unterbrechungen(db10, D(2026, 11, 12), D(2026, 11, 30)) == []
assert rechnung.unterbrechungen(db10, D(2026, 11, 11), D(2026, 11, 11))[-1]["anzahl"] == 3
assert any("Grund: Störung" in v["was"] for v in db10.verlauf(w1)), db10.verlauf(w1)
sd = StoppDialog(db10, "Stopp", gross=True)
assert [k.text() for k in sd.knoepfe] == db10.stoppgruende() and sd.grund is None
sd.knoepfe[2].click()
assert sd.grund == "Rüsten" and sd.result() == QDialog.Accepted
sd = StoppDialog(db10, "Stopp")
sd.k_ohne.click()
assert sd.grund == ""
platz = tmp / "platz10"
f10 = Hauptfenster(db10, heute=HEUTE, platz=platz)
f10.show()
app.processEvents()
assert not f10.werkstatt_ist_an() and f10.k_werkstatt.isVisible()
f10.waehlen(w1)
assert "gestoppt: Material fehlt" in f10.liste.item(f10.liste.currentRow(), 5).text()
f10.reiter.setCurrentIndex(2)                                       # Soll und Ist: Unterbrechungen nach Grund
app.processEvents()
assert f10.si_stopps.rowCount() == 3 and f10.si_stopps.item(0, 0).text() == "Material fehlt"
assert f10.si_stopps.item(0, 1).text() == "2" and f10.si_stopps.item(0, 3).text() == "75 %"
assert f10.si_stopps.item(2, 0).text() == "Gesamt" and "40" in f10.si_stopps.item(2, 2).text()
assert "Material fehlt;2;" in Path(f10.soll_ist_csv(tmp / "stopps.csv")).read_text(encoding="utf-8-sig")
assert Path(f10.soll_ist_pdf(tmp / "stopps.pdf")).read_bytes().startswith(b"%PDF")
f10.reiter.setCurrentIndex(4)                                       # Einstellungen: Gründe ändern, Frage abschalten
app.processEvents()
assert f10.e_stopp.isChecked() and f10.e_gruende.text().startswith("Störung; Material fehlt")
f10.e_gruende.setText("Störung; Material fehlt ;; Rüsten; Pause; anderer Auftrag; Werkzeugwechsel")
f10.e_gruende.editingFinished.emit()
assert db10.stoppgruende()[-1] == "Werkzeugwechsel" and len(db10.stoppgruende()) == 6
f10.e_stopp.setChecked(False)
assert db10.einstellung("stopp_fragen") == "0" and f10.stopp_grund("x") == ""       # dann fragt niemand
f10.e_stopp.setChecked(True)
assert f10.stopp_grund("x", "Pause") == "Pause"
f10.reiter.setCurrentIndex(0)
# Werkstatt-Ansicht: Maschine wählen, nächste Aufträge, Start, Stopp mit Grund, Fertig
f10.k_werkstatt.click()
app.processEvents()
assert f10.werkstatt_ist_an() and f10.w_maschine == "LT7" and list(f10.w_knoepfe) == f10.ein["maschinen"]
assert f10.w_knoepfe["LT7"].isChecked() and not f10.w_knoepfe["T03"].isChecked()
assert [z["nummer"] for z in f10.w_zeilen] == ["W-1", "W-2"] and f10.w_liste.rowCount() == 2
assert f10.w_liste.isColumnHidden(2) and f10.werkstatt_zeile()["nummer"] == "W-1"
assert f10.w_nummer.text() == "W-1 · Kramer" and "Kiste 4" in f10.w_text.text()
assert "Material fehlt" in f10.w_zustand.text() and f10.w_liste.item(0, 5).text().endswith("Material fehlt")
assert f10.k_w_start.isEnabled() and not f10.k_w_stopp.isEnabled() and f10.k_w_fertig.isEnabled()
assert "2 offene Aufträge" in f10.w_summe.text()
f10.k_w_start.click()
assert db10.auftrag(w1)["start_am"] and "Läuft seit" in f10.w_zustand.text() and db10.offener_stopp(w1) == ""
assert not f10.k_w_start.isEnabled() and f10.k_w_stopp.isEnabled()
f10.werkstatt_stopp(grund="Pause")
assert not db10.auftrag(w1)["start_am"] and db10.offener_stopp(w1) == "Pause" and "Pause" in f10.w_zustand.text()
assert f10.werkstatt_waehlen(w2) and f10.w_nummer.text() == "W-2 · Holt"
f10.k_w_start.click()
f10.laden()
assert f10.werkstatt_zeile()["nummer"] == "W-2" and f10.w_zeilen[0]["nummer"] == "W-2"      # was läuft, steht oben
fd = f10.werkstatt_fertig(zeigen=False)
assert not db10.auftrag(w2)["start_am"] and "W-2" in fd.windowTitle()
fd.ist.eingabe.setText("2 h 10 min")
assert fd.speichern()
f10.laden()
assert [z["nummer"] for z in f10.w_zeilen] == ["W-1"] and db10.auftrag(w2)["status"] == daten.FERTIG
f10.w_knoepfe["T03"].click()                                         # andere Maschine: der Platz merkt sie sich
assert f10.w_maschine == "T03" and [z["nummer"] for z in f10.w_zeilen] == ["W-3"]
assert ort.ini_lesen(platz) == {"maschine": "T03"}
f10.w_immer.setChecked(True)
assert ort.ini_lesen(platz) == {"maschine": "T03", "werkstatt": "1"}
ort.merken("datenbank", "x.db", platz)                              # die Datenbank-Zeile bleibt daneben erhalten
assert ort.ini_lesen(platz) == {"maschine": "T03", "werkstatt": "1", "datenbank": "x.db"}
ort.merken("datenbank", None, platz)
f10.k_w_zurueck.click()
assert not f10.werkstatt_ist_an() and f10.reiter.currentIndex() == 0
f10.close()
f10b = Hauptfenster(db10, heute=HEUTE, platz=platz)                 # nächster Start: gleich Werkstatt, gleiche Maschine
assert f10b.werkstatt_ist_an() and f10b.w_maschine == "T03" and f10b.w_immer.isChecked()
f10b.close()
f10_aus = Hauptfenster(db10, heute=HEUTE, platz=platz, werkstatt=False)   # Fenster halten (Paket 4: Bereich darin)
assert not f10_aus.werkstatt_ist_an()
# Rolle Werkstatt darf melden, Nur lesen sieht die Ansicht mit gesperrten Knöpfen
db10.benutzer_speichern("chef", daten.VERWALTUNG)
db10.benutzer_speichern("halle", daten.WERKSTATT)
fh = Hauptfenster(daten.Daten(db10.pfad, wer="halle"), heute=HEUTE, platz=tmp / "platz10b", werkstatt=True)
assert fh.werkstatt_ist_an() and fh.w_maschine == "LT7" and fh.k_w_start.isEnabled()
fh.werkstatt_start()
assert db10.auftrag(w1)["start_am"]
fh.werkstatt_stopp(grund="Rüsten")
assert db10.stopps()[0]["wer"] == "halle" and db10.stopps()[0]["grund"] == "Rüsten"
fh.db.schliessen()
fh.close()
fg = Hauptfenster(daten.Daten(db10.pfad, wer="gast"), heute=HEUTE, platz=tmp / "platz10c", werkstatt=True)
assert fg.w_liste.rowCount() == 1 and not (fg.k_w_start.isEnabled() or fg.k_w_fertig.isEnabled())
fg.werkstatt_start()
assert not db10.auftrag(w1)["start_am"]
fg.db.schliessen()
fg.close()
# Arbeitsgänge: je Arbeitsplatz der eigene Gang; was noch nicht an der Reihe ist, wartet
db10.einstellung_setzen("arbeitsgaenge", "1")
db10.maschine_speichern("Entgraten", 8, True)
wg = db10.auftrag_speichern(dict(nummer="W-4", kunde="Senn", liefertermin=D(2026, 11, 27), gaenge=[
    dict(name="Laser", platz="T11", kalk_min=90), dict(name="Entgraten", platz="Entgraten", kalk_min=30)]))
fc = Hauptfenster(daten.Daten(db10.pfad, wer="chef"), heute=HEUTE, platz=tmp / "platz10d", werkstatt=True)
fc.werkstatt_maschine("Entgraten")
z = fc.werkstatt_zeile()
assert z["nummer"] == "W-4" and z["name"] == "Entgraten" and not z["bereit"] and z["zustand"] == "wartet auf Laser"
assert not fc.w_liste.isColumnHidden(2) and not fc.k_w_start.isEnabled() and not fc.k_w_fertig.isEnabled()
fc.werkstatt_maschine("T11")
assert fc.werkstatt_zeile()["name"] == "Laser" and fc.k_w_start.isEnabled()
fc.werkstatt_start()
fc.werkstatt_stopp(grund="Störung")
g_laser = fc.db.auftrag(wg)["gaenge"][0]
assert fc.db.offener_stopp(wg, g_laser["id"]) == "Störung" and "Störung" in fc.w_zustand.text()
fd = fc.werkstatt_fertig(zeigen=False)
fd.ist.eingabe.setText("95 min")
assert fd.speichern()
fc.werkstatt_maschine("Entgraten")
assert fc.werkstatt_zeile()["bereit"] and fc.k_w_start.isEnabled()
fc.db.schliessen()
fc.close()
if not PG_TEST:       # alte SQLite-Datei von Hand gebaut: nur ohne PostgreSQL-Prüflauf
    # ältere Datenbank (Stand 1.3) bekommt die Tabelle der Stopps dazu
    con = db_roh.verbinden(tmp / "alt13.db")
    con.executescript("".join(daten.SCHRITTE[:5]) + "INSERT INTO auftraege (nummer, maschine, kalk_min) VALUES "
                      "('A-1', 'LT7', 60); PRAGMA user_version = 5;")
    con.close()
    alt13 = daten.Daten(tmp / "alt13.db")
    i13 = alt13.auftrag(nummer="A-1")["id"]
    alt13.starten(i13, T)
    alt13.stoppen(i13, T + M(minutes=5), grund="Pause")
    assert alt13.stopps()[0]["grund"] == "Pause" and alt13.stoppgruende()
    alt13.schliessen()
db10.schliessen()
ok("R10 Werkstatt-Ansicht mit Maschinenwahl, Start, Stopp und Fertig; Grund bei Stopp mit Auswertung")

# ---------------------------------------------------------------- R11 Material da ab, Übergabe-Ordner, Kennzahlen (1.5)
db11 = daten.Daten(tmp / "elf.db")
m1 = db11.auftrag_speichern(dict(nummer="M-1", kunde="Kramer", maschine="LT7", kalk_min=240,
                                 liefertermin=D(2026, 11, 13), material_ab=D(2026, 11, 16)))
m2 = db11.auftrag_speichern(dict(nummer="M-2", kunde="Holt", maschine="LT7", kalk_min=240, liefertermin=D(2026, 11, 27)))
assert db11.auftrag(m1)["material_ab"] == "2026-11-16" and db11.auftrag(m2)["material_ab"] is None
assert db11.wartet_auf_material(db11.auftrag(m1), HEUTE) == D(2026, 11, 16)
assert db11.wartet_auf_material(db11.auftrag(m1), D(2026, 11, 16)) is None       # der Tag ist da
aus11, ein11 = rechnung.einlasten(db11, HEUTE)
assert ein11["plan"][m1]["start"] == D(2026, 11, 16) and ein11["plan"][m1]["risiko"] == einlastung.UEBER
assert ein11["plan"][m2]["start"] == HEUTE                             # der spätere Auftrag nutzt die freie Zeit davor
db11.auftrag_speichern(dict(db11.auftrag(m2), kunde="Holt GmbH"))      # Schlüssel fehlt nicht: bleibt None
db11.auftrag_speichern(dict(id=m1, nummer="M-1", kunde="Kramer", maschine="LT7", kalk_min=240,
                            liefertermin=D(2026, 11, 13)))             # ohne Schlüssel bleibt das Datum
assert db11.auftrag(m1)["material_ab"] == "2026-11-16"
assert any("Material da ab: 16.11.2026" in v["was"] for v in db11.verlauf(m1))
db11.starten(m1, datetime.datetime(2026, 11, 11, 8, 0))               # begonnen: das Material ist offenbar da
db11.stoppen(m1, datetime.datetime(2026, 11, 11, 8, 30))
assert db11.wartet_auf_material(db11.auftrag(m1), HEUTE) is None
assert rechnung.einlasten(db11, HEUTE)[1]["plan"][m1]["start"] == HEUTE
m3 = db11.auftrag_speichern(dict(nummer="M-3", kunde="Abel", maschine="T03", kalk_min=120,
                                 liefertermin=D(2026, 11, 30), material_ab=D(2026, 11, 18)))
# CSV: Spalte „Material da ab“ hin und zurück
austausch.schreiben(db11, tmp / "material.csv")
kopf11 = (tmp / "material.csv").read_text(encoding="utf-8-sig").splitlines()[0]
assert "Material da ab" in kopf11
e11 = austausch.lesen(db11, tmp / "material.csv")
assert not e11["fehler"] and not e11["neu"] and not e11["geaendert"] and e11["gleich"] == 3
(tmp / "material2.csv").write_text("Auftragsnummer;Maschine;Laufzeit;Material ab\nM-3;T03;2 h;20.11.2026\n"
                                   "M-4;T03;1 h;\n", encoding="utf-8")
e11 = austausch.lesen(db11, tmp / "material2.csv")
assert len(e11["neu"]) == 1 and e11["geaendert"][0]["material_ab"] == "2026-11-20"
austausch.uebernehmen(db11, e11)
assert db11.auftrag(m3)["material_ab"] == "2026-11-20" and db11.auftrag(nummer="M-4")["material_ab"] is None
if not PG_TEST:       # alte SQLite-Datei von Hand gebaut: nur ohne PostgreSQL-Prüflauf
    # ältere Datenbank (Stand 1.4)
    con = db_roh.verbinden(tmp / "alt14.db")
    con.executescript("".join(daten.SCHRITTE[:6]) + "INSERT INTO auftraege (nummer, maschine, kalk_min) VALUES "
                      "('A-1', 'LT7', 60); PRAGMA user_version = 6;")
    con.close()
    alt14 = daten.Daten(tmp / "alt14.db")
    assert alt14.auftrag(nummer="A-1")["material_ab"] is None
    alt14.schliessen()
# Fenster: Dialog, Status, Werkstatt
f11 = Hauptfenster(db11, heute=HEUTE, platz=tmp / "platz11")
f11.show()
app.processEvents()
assert not f11.ueb_zeile.isVisible() and f11.reiter.tabText(3) == "Kennzahlen" and f11.reiter.count() == 6
f11.waehlen(m3)
assert "wartet auf Material (da ab 20.11.2026)" in f11.liste.item(f11.liste.currentRow(), 5).text()
d11 = f11.aendern(zeigen=False)
assert d11.mit_material.isChecked() and d11.material.date().toString("dd.MM.yyyy") == "20.11.2026"
d11.mit_material.setChecked(False)
assert d11.speichern() and db11.auftrag(m3)["material_ab"] is None
d11 = f11.neu(zeigen=False)
assert not d11.mit_material.isChecked() and not d11.material.isEnabled() and d11.werte()["material_ab"] is None
d11 = f11.aendern(m3, zeigen=False)
d11.mit_material.setChecked(True)
d11.material.setDate(d11.material.date().fromString("19.11.2026", "dd.MM.yyyy"))
assert d11.speichern()
f11.laden()
f11.werkstatt_an(True)
f11.werkstatt_maschine("T03")
assert f11.werkstatt_zeile()["zustand"].startswith("wartet auf Material (da ab Do 19.11.2026") or \
    "wartet auf Material" in f11.w_zeilen[-1]["zustand"], [z["zustand"] for z in f11.w_zeilen]
f11.werkstatt_an(False)
# Übergabe-Ordner: neue Datei wird erkannt, Einlesen mit Rückfrage, erledigte Dateien bleiben still
ordner11 = tmp / "uebergabe11"
ordner11.mkdir()
assert austausch.neue_dateien(db11) == [] and austausch.neue_dateien(db11, tmp / "gibt-es-nicht") == []
f11.reiter.setCurrentIndex(4)
app.processEvents()
f11.uebergabe_ordner_waehlen(ordner11)
assert db11.einstellung("uebergabe_ordner") == str(ordner11) and f11.e_ordner.text() == str(ordner11)
f11.reiter.setCurrentIndex(0)
assert f11.uebergabe_pruefen() is None
(ordner11 / "notiz.txt").write_text("keine Übergabe", encoding="utf-8")
(ordner11 / "gleich.csv").write_text("Auftragsnummer;Maschine;Laufzeit\nM-4;T03;1 h\n", encoding="utf-8")
assert f11.uebergabe_pruefen() is None and austausch.neue_dateien(db11) == []      # nichts Neues: gleich erledigt
(ordner11 / "kalk.csv").write_text("Auftragsnummer;Kunde;Maschine;Kalkulierte Laufzeit;Liefertermin\n"
                                   "U-1;Senn;LT7;3 h;27.11.2026\nU-2;Senn;T11;90 min;27.11.2026\n"
                                   "M-4;Abel;T03;2 h;\n", encoding="utf-8")
assert f11.uebergabe_pruefen() == ordner11 / "kalk.csv" and f11.ueb_zeile.isVisible()
assert "kalk.csv" in f11.ueb_text.text() and "2 neue Aufträge, 1 geänderter" in f11.ueb_text.text()
assert db11.auftrag(nummer="U-1") is None                              # ohne Bestätigung wird nichts übernommen
e11 = f11.uebergabe_einlesen(fragen=False)
assert len(e11["neu"]) == 2 and db11.auftrag(nummer="U-1")["kalk_min"] == 180
assert db11.auftrag(nummer="M-4")["kalk_min"] == 120 and not f11.ueb_zeile.isVisible()
assert austausch.neue_dateien(db11) == [] and f11.uebergabe_pruefen() is None
(ordner11 / "kalk.csv").write_text("Auftragsnummer;Maschine;Kalkulierte Laufzeit\nU-3;LT7;1 h\n", encoding="utf-8")
os.utime(ordner11 / "kalk.csv", (2000000000, 2000000000))             # neu geschrieben: wieder anbieten
assert f11.uebergabe_pruefen() == ordner11 / "kalk.csv" and "1 neuer Auftrag" in f11.ueb_text.text()
f11.k_ueb_nein.click()                                                 # Nicht einlesen
assert not f11.ueb_zeile.isVisible() and db11.auftrag(nummer="U-3") is None and austausch.neue_dateien(db11) == []
db11.benutzer_speichern("chef", daten.VERWALTUNG)
db11.benutzer_speichern("halle", daten.WERKSTATT)
os.utime(ordner11 / "kalk.csv", (2000000100, 2000000100))
fh11 = Hauptfenster(daten.Daten(db11.pfad, wer="halle"), heute=HEUTE, platz=tmp / "platz11b")
assert fh11.uebergabe_pruefen() is None and not fh11.ueb_zeile.isVisible()        # Werkstatt liest nichts ein
fh11.db.schliessen()
fh11.close()
f11.uebergabe_ablehnen()
f11.close()
db11.schliessen()
# Kennzahlen
db12 = daten.Daten(tmp / "zwoelf.db")
for nr, m, kalk, ist, termin, fertig in (
        ("K-1", "LT7", 600, 660, D(2026, 9, 15), D(2026, 9, 14)), ("K-2", "LT7", 300, 300, D(2026, 9, 20), D(2026, 9, 22)),
        ("K-3", "T03", 400, 380, D(2026, 10, 10), D(2026, 10, 10)), ("K-4", "T03", 500, 600, D(2026, 10, 20), D(2026, 10, 19)),
        ("K-5", "T11", 240, 240, None, D(2026, 10, 28)), ("K-6", "LT7", 480, 480, D(2026, 11, 6), D(2026, 11, 5)),
        ("K-7", "LT7", 100, 100, D(2025, 12, 1), D(2025, 12, 1))):
    i = db12.auftrag_speichern(dict(nummer=nr, kunde="Kunde", maschine=m, kalk_min=kalk, liefertermin=termin))
    db12.fertig_melden(i, ist, fertig)
o1 = db12.auftrag_speichern(dict(nummer="O-1", kunde="Alt", maschine="LT7", kalk_min=120, liefertermin=D(2026, 11, 9)))
o2 = db12.auftrag_speichern(dict(nummer="O-2", kunde="Eng", maschine="T03", kalk_min=3000, liefertermin=D(2026, 11, 13)))
o3 = db12.auftrag_speichern(dict(nummer="O-3", kunde="Gut", maschine="T11", kalk_min=120, liefertermin=D(2026, 12, 18)))
aus12, ein12 = rechnung.einlasten(db12, HEUTE)
gem12 = rechnung.gemessen(db12, aus12, HEUTE)
k = rechnung.kennzahlen(db12, ein12, gem12, HEUTE, D(2026, 1, 1), HEUTE)
assert (k["fertig"], k["mit_termin"], k["puenktlich"]) == (6, 5, 4) and round(k["treue"]) == 80
assert [(m["monat"], m["fertig"], m["puenktlich"]) for m in k["monate"]] == [
    ("2026-09", 2, 1), ("2026-10", 3, 2), ("2026-11", 1, 1)]
assert k["monate"][0]["treue"] == 50 and round(k["monate"][1]["diff_prozent"]) == 7 and k["monate"][2]["treue"] == 100
assert [(v["nummer"], v["art"]) for v in k["verspaetet"]] == [("O-1", "überfällig"), ("O-2", "wird zu spät")]
assert k["verspaetet"][0]["tage"] == 2 and k["verspaetet"][1]["tage"] > 0
lt7 = next(m for m in k["maschinen"] if m["maschine"] == "LT7")
assert lt7["ist_h"] == 8.0 and lt7["kap_h"] == 160.0 and lt7["plan_h"] == 2.0 and lt7["plan_kap_h"] == 144.0  # ab heute
assert rechnung.kennzahlen(db12, ein12, gem12, HEUTE)["fertig"] == 7              # alle Zeiten
leer = rechnung.kennzahlen(db12, ein12, gem12, HEUTE, D(2027, 1, 1), D(2027, 12, 31))
assert leer["treue"] is None and leer["monate"] == [] and leer["diff_prozent"] is None and len(leer["verspaetet"]) == 2
f12 = Hauptfenster(db12, heute=HEUTE, platz=tmp / "platz12")
f12.show()
f12.reiter.setCurrentIndex(3)
app.processEvents()
assert f12.kz_zeitraum.currentText() == "dieses Jahr" and f12.kz_kacheln["treue"][0].text() == "80 %"
assert "4 von 5" in f12.kz_kacheln["treue"][1].text() and f12.kz_kacheln["spaet"][0].text() == "2"
assert "1 überfällig, 1 werden" in f12.kz_kacheln["spaet"][1].text() and f12.kz_kacheln["kalk"][0].text() == "+6 %"
assert f12.kz_maschinen.rowCount() == 3 and f12.kz_spaet.rowCount() == 2 and len(f12.kz_balken.monate) == 3
assert f12.kz_spaet.item(0, 5).text() == "überfällig, 2 Tage" and f12.kz_spaet.item(1, 0).text() == "O-2"
assert not f12.kz_balken.grab().isNull()
f12.kz_zeitraum.setCurrentIndex(4)                                     # letztes Jahr
assert f12.kz_kacheln["treue"][0].text() == "100 %" and len(f12.kz_balken.monate) == 1
f12.kz_spaet.selectRow(1)
f12._kennzahl_auftrag()
assert f12.reiter.currentIndex() == 0 and f12.gewaehlt()["nummer"] == "O-2"
f12.close()
db12.schliessen()
ok("R11 Material da ab (Einlastung, Status, CSV), Übergabe-Ordner mit Bestätigung, Kennzahlen")

# ---------------------------------------------------------------- R12 Plantafel: Darstellung (1.6)
from rl_auslastung import fenster as F  # noqa: E402

db13 = daten.Daten(tmp / "dreizehn.db")
t1 = db13.auftrag_speichern(dict(nummer="T-1", kunde="Kramer", maschine="LT7", kalk_min=600, liefertermin=D(2026, 11, 12)))
t2 = db13.auftrag_speichern(dict(nummer="T-2", kunde="Holt", maschine="LT7", kalk_min=480, liefertermin=D(2026, 12, 18)))
t3 = db13.auftrag_speichern(dict(nummer="T-3", kunde="Abel", maschine="T03", kalk_min=480,
                                 liefertermin=D(2026, 12, 18), material_ab=D(2026, 11, 18)))
t4 = db13.auftrag_speichern(dict(nummer="T-4", kunde="Kramer", maschine="T03", kalk_min=240))
db13.starten(t1, datetime.datetime(2026, 11, 11, 6, 0))
db13.stoppen(t1, datetime.datetime(2026, 11, 11, 8, 30), grund="Störung")
db13.starten(t4, datetime.datetime(2026, 11, 11, 7, 0))
platz13 = tmp / "platz13"
f13 = Hauptfenster(db13, heute=HEUTE, platz=platz13)
f13.resize(1400, 900)
f13.show()
f13.reiter.setCurrentIndex(1)
app.processEvents()
tf = f13.tafel
assert tf.ZEILE > 60 and tf.farbe_nach == "Terminrisiko" and f13.t_zoom["2 Wochen"].isChecked()
assert f13.tafel_rahmen.tage == 14 and tf.tagbreite_fest and tf.minimumWidth() > f13.tafel_rahmen.viewport().width()
sicht13 = min(f13.tafel_rahmen.viewport().width(), f13.tafel_rahmen.aussen.viewport().width() - 4)
assert abs(tf.tagbreite_fest * 14 - (sicht13 - tf.LINKS - 4)) < 1          # 14 Tage füllen die sichtbare Breite
tf.repaint()
je = {a["id"]: a for _r, a in tf.flaechen}
assert set(je) == {t1, t2, t3, t4}
z13 = tf.zustand
assert z13[(t1, None)]["gestoppt"] and z13[(t1, None)]["grund"] == "Störung" and z13[(t1, None)]["anteil"] == 0.25
assert z13[(t4, None)]["laeuft"] == "07:00" and not z13[(t4, None)]["gestoppt"]
assert z13[(t3, None)]["material"] == D(2026, 11, 18) and z13[(t2, None)]["material"] is None
# Lückenplan Paket 5: im Termin blau, knapp orange, zu spät rot, ohne Termin grau
assert tf.balkenfarbe(je[t1]).name().upper() == F.T_ROT and tf.balkenfarbe(je[t2]).name().upper() == F.T_OK
assert tf.balkenfarbe(je[t4]).name().upper() == F.T_GRAU                # ohne Termin
assert [t for _f, t in tf.legende()] == ["im Termin", "knapp", "zu spät", "ohne Termin"]
assert "im Termin" in f13.t_legende.text()
tipp = tf.tipp(je[t3])
assert "<b>T-3</b> · Abel" in tipp and "Wartet auf Material, da ab Mi 18.11.2026" in tipp and "Liefertermin" in tipp
assert "Gestoppt: Störung · 25% erledigt" in tf.tipp(je[t1]).replace("\xa0", "") and "Läuft seit 07:00" in tf.tipp(je[t4])
f13.t_farbe.setCurrentText("Kunde")                                    # Farbe nach Kunde: gleicher Kunde, gleiche Farbe
assert tf.farbe_nach == "Kunde" and tf.balkenfarbe(je[t1]) == tf.balkenfarbe(je[t4]) != tf.balkenfarbe(je[t2])
assert {t for _f, t in tf.legende()} == {"Kramer", "Holt", "Abel"} and "Kramer" in f13.t_legende.text()
f13.t_farbe.setCurrentText("Status")
assert tf.balkenfarbe(je[t4]).name().upper() == F.T_GRUEN and tf.balkenfarbe(je[t1]).name().upper() == F.T_GELB
assert tf.balkenfarbe(je[t3]).name().upper() == F.T_GRAU and tf.balkenfarbe(je[t2]).name().upper() == F.T_BLAU
assert ort.ini_lesen(platz13)["tafel_farbe"] == "Status"
f13.t_zoom["Alles"].click()                                            # alles passend: nichts zu rollen
assert tf.tagbreite_fest is None and tf.minimumWidth() == 0 and f13.t_zoom["Alles"].isChecked()
assert ort.ini_lesen(platz13)["tafel_zoom"] == "Alles"
f13.t_zoom["1 Woche"].click()
assert f13.tafel_rahmen.tage == 7 and tf.tagbreite_fest > 100
f13.tafel_rahmen.horizontalScrollBar().setValue(300)                   # gerollt: die Maschinenspalte bleibt stehen
assert tf.versatz == 300 and tf._treffer(QPointF(300 + tf.LINKS - 5, tf.KOPF + 40)) is None
assert tf.ziel_bei(QPointF(300 + tf.LINKS - 5, tf.KOPF + 40)) is None
assert tf.ziel_bei(QPointF(300 + tf.LINKS + 5, tf.KOPF + 40))[0] == "LT7"
tf.repaint()
assert not tf.grab().isNull()
f13.tafel_rahmen.horizontalScrollBar().setValue(0)
tf.auswahl = t1                                                        # Auswahl: die anderen werden blass gezeichnet
tf.repaint()
assert Path(f13.pdf(tmp / "tafel13.pdf")).read_bytes().startswith(b"%PDF") and tf.tagbreite_fest > 100   # PDF passt ein
f13.close()
f13b = Hauptfenster(db13, heute=HEUTE, platz=platz13)                  # der Platz merkt sich Ansicht und Farbe
assert f13b.t_zoom["1 Woche"].isChecked() and f13b.tafel.farbe_nach == "Status" and f13b.t_farbe.currentText() == "Status"
f13b.close()
db13.schliessen()
ok("R12 Plantafel: große Balken, Ansicht mit Rollen, Farbe nach Terminrisiko, Kunde oder Status, Infokarte, Zustand")

# ---------------------------------------------------------------- R4b Übergabe aus der Kalkulation
from rohrlaser import auslastung_ansicht  # noqa: E402


class _Fenster:
    pass


ansicht = auslastung_ansicht.AuslastungAnsicht.__new__(auslastung_ansicht.AuslastungAnsicht)
ansicht.daten = dict(maschinen=["LT7"], auftraege={("LT7", "x"): [
    dict(id=1, nummer="2026-00010", kunde="Kramer; Söhne", art=einlastung.AUFTRAG, maschine="LT7", h=12.5,
         termin="2026-11-20"),
    dict(id=2, nummer="2026-00011", kunde="Angebot", art=einlastung.ANGEBOT, maschine="LT7", h=3.0, termin=None)]})
ueb = auslastung_ansicht.AuslastungAnsicht.uebergabe(ansicht, tmp / "uebergabe.csv")
db3 = daten.Daten(tmp / "drei.db")
e3 = austausch.lesen(db3, ueb)
assert not e3["fehler"] and len(e3["neu"]) == 1                    # nur beauftragte Aufträge, keine Angebote
assert (e3["neu"][0]["nummer"], e3["neu"][0]["kalk_min"], e3["neu"][0]["liefertermin"], e3["neu"][0]["kunde"]) == (
    "2026-00010", 750, "2026-11-20", "Kramer; Söhne")
db3.schliessen()
ok("R4b Übergabedatei aus der Kalkulation lässt sich im Programm einlesen")

# ---------------------------------------------------------------- R14 Schichtsystem und Tagesansicht (1.7)
t14 = Path(tempfile.mkdtemp())
db14 = daten.Daten(t14 / "s.db")
sch14 = db14.schichten()
assert [(x["name"], x["beginn"], x["ende"], x["pause"], x["stunden"]) for x in sch14] == [
    ("Früh", "06:00", "14:00", 30, 7.5), ("Spät", "14:00", "22:00", 30, 7.5), ("Nacht", "22:00", "06:00", 30, 7.5)]
assert daten.uhrzeit("6") == 360 and daten.uhrzeit("06.30") == 390 and daten.uhrzeit("14 Uhr") == 840
assert "keine Uhrzeit" in fehler(daten.uhrzeit, "25:00") and "keine Uhrzeit" in fehler(daten.uhrzeit, "früh")
db14.maschine_speichern("LT7", 8, True, alt="LT7", schichten=["Spät", "Früh"])        # Reihenfolge wie die Liste
m14 = {m["name"]: m for m in db14.maschinen()}
assert (m14["LT7"]["schichten"], m14["LT7"]["stunden_tag"]) == ("Früh,Spät", 15.0)
assert (m14["T03"]["schichten"], m14["T03"]["stunden_tag"]) == ("", 8.0)              # ohne Schicht: wie bisher
assert "gibt es nicht" in fehler(db14.maschine_speichern, "T03", 8, True, alt="T03", schichten=["Mittel"])
assert "Pause" in fehler(db14.schichten_setzen, [dict(name="Kurz", beginn="6:00", ende="7:00", pause=60)])
assert "doppelt" in fehler(db14.schichten_setzen, sch14 + [dict(name="früh", beginn="6", ende="8")])
db14.maschine_speichern("LT7", 3, True, alt="LT7")                                   # ohne Angabe bleiben die Schichten
assert {m["name"]: m for m in db14.maschinen()}["LT7"]["stunden_tag"] == 3.0
db14.maschine_speichern("LT7", 3, True, alt="LT7", schichten=["Früh", "Spät"])
h14 = datetime.date(2026, 11, 11)                                                     # Mittwoch
db14.auftrag_speichern(dict(nummer="S-1", maschine="LT7", kalk_min=20 * 60, liefertermin=datetime.date(2026, 11, 20)))
db14.auftrag_speichern(dict(nummer="S-2", maschine="T03", kalk_min=10 * 60, liefertermin=datetime.date(2026, 11, 20)))
aus14, ein14 = rechnung.einlasten(db14, h14, 4)
assert ein14["kapazitaet"][("LT7", h14)] == 15.0 and ein14["kapazitaet"][("T03", h14)] == 8.0
s1 = next(a for a in ein14["auftraege"] if a["nummer"] == "S-1")
assert s1["fertig"] == datetime.date(2026, 11, 12)                                    # 15 h am ersten Tag, Rest am zweiten
sp14 = rechnung.spannen(db14)
lt14 = sp14.teile("LT7", h14)
assert lt14 == [(360, 8.0, "Früh"), (840, 8.0, "Spät")] and sp14.teile("T03", h14) == [(360, 8.0, "")]
assert sp14.teile("LT7", datetime.date(2026, 11, 14)) == []                           # Samstag: keine Stunden eingestellt
assert rechnung.uhr_am(lt14, 0) == 360 and rechnung.uhr_am(lt14, 0.5) == 840
assert rechnung.uhr_am(lt14, 1) == 1320 and rechnung.uhr_am([], 0.5) is None
nacht = [(840, 8.0, "Spät"), (1320, 8.0, "Nacht")]
assert rechnung.uhr_am(nacht, 1) == 1320 + 480 and daten.uhr_text(1320 + 480) == "06:00"   # endet am Folgetag um 6
# Schicht ändern rechnet die Maschinen neu, entfernen nimmt sie bei der Maschine weg
db14.schichten_setzen([dict(sch14[0], ende="13:00")] + sch14[1:])
assert {m["name"]: m for m in db14.maschinen()}["LT7"]["stunden_tag"] == 14.0
db14.schichten_setzen(sch14[:1])
m14 = {m["name"]: m for m in db14.maschinen()}
assert (m14["LT7"]["schichten"], m14["LT7"]["stunden_tag"]) == ("Früh", 7.5)
db14.schichten_setzen(sch14)
db14.maschine_speichern("LT7", 8, True, alt="LT7", schichten=["Früh", "Spät"])
ok("R14 Schichten mit Uhrzeit und Pause, Stunden je Tag aus den Schichten, Einlastung rechnet damit, Uhrzeiten")

f14 = Hauptfenster(db14, heute=h14, platz=t14)
f14.resize(1400, 900)
f14.show()
f14.reiter.setCurrentIndex(4)
app.processEvents()
assert f14.e_schichten.rowCount() == 3 and "Früh + Spät" in f14.e_maschinen.item(0, 1).text()
assert f14.schicht_bearbeiten(neu=True, werte=("Tag", "7:00", "16:00", 45)) and f14.e_schichten.rowCount() == 4
f14.e_schichten.selectRow(0)
assert f14.schicht_bearbeiten(werte=("Frühschicht", "06:00", "14:00", 30))             # umbenennen: Maschine zieht mit
assert {m["name"]: m for m in db14.maschinen()}["LT7"]["schichten"] == "Frühschicht,Spät"
f14.e_schichten.selectRow(3)
assert f14.schicht_entfernen() and [x["name"] for x in db14.schichten()] == ["Frühschicht", "Spät", "Nacht"]
f14.e_maschinen.selectRow(1)
assert f14.maschine_bearbeiten(werte=("T03", 8, True, "", 0, True, ["Nacht"]))
assert {m["name"]: m for m in db14.maschinen()}["T03"]["stunden_tag"] == 7.5
f14.reiter.setCurrentIndex(1)
app.processEvents()
tf14, rahmen14 = f14.tafel, f14.tafel_rahmen
assert "Tag" in f14.t_zoom and not tf14.tag_an
f14.t_zoom["Tag"].click()
app.processEvents()
assert tf14.tag_an and tf14.ZEILE > 100 and ort.ini_lesen(t14)["tafel_zoom"] == "Tag"
assert rahmen14.tag_zeigen() == h14                                                   # springt auf heute
assert tf14.tagbreite_fest > 300 and tf14.uhr("LT7", h14, 0) == "06:00" and tf14.uhr("LT7", h14, 7.5) == "14:00"
assert tf14.uhr("LT7", h14, 15) == "22:00" and tf14.uhr("LT7", datetime.date(2026, 11, 15), 1) == ""   # Sonntag
assert tf14.uhr("T03", h14, 7.5) == "06:00"                                           # Nachtschicht endet am Folgetag
tf14.grab()
assert any(a["nummer"] == "S-1" for _r, a in tf14.flaechen)
rahmen14.blaettern(1)
assert rahmen14.tag_zeigen() == datetime.date(2026, 11, 12)
rahmen14.blaettern(-1)
rahmen14.blaettern(-1)
assert rahmen14.tag_zeigen() == datetime.date(2026, 11, 10)
rahmen14.zu_heute()
assert rahmen14.tag_zeigen() == h14
assert Path(f14.pdf(t14 / "tag.pdf")).read_bytes().startswith(b"%PDF") and tf14.tag_an   # PDF bleibt die Übersicht
f14.t_zoom["2 Wochen"].click()
app.processEvents()
assert not tf14.tag_an and tf14.ZEILE == 86 and rahmen14.tag_zeigen() is None
f14.t_zoom["Alles"].click()
assert not any(k.isEnabled() for k in f14.t_blaettern)
f14.close()
db14.schliessen()
ok("R14 Einstellungen Schichten (anlegen, umbenennen, entfernen, je Maschine wählen), Tagesansicht mit Uhrzeiten und Blättern")

# ---------------------------------------------------------------- R15 Wochenwechsel der Schichten (Version 1.8)
t15 = Path(tempfile.mkdtemp())
db15 = daten.Daten(t15 / "w.db")
sch15 = db15.schichten()
h15 = datetime.date(2026, 11, 11)                                                     # Mittwoch, KW 46
mo15 = datetime.date(2026, 11, 9)
db15.maschine_speichern("LT7", 8, True, alt="LT7", schichten=[["Früh"], ["Früh", "Spät"]], schicht_start=h15)
m15 = {m["name"]: m for m in db15.maschinen()}["LT7"]
assert (m15["schichten"], m15["schicht_start"], m15["stunden_tag"]) == ("Früh|Früh,Spät", "2026-11-09", 7.5)
assert daten.schichtfolge(m15) == [["Früh"], ["Früh", "Spät"]]
assert daten.schichten_woche(m15, mo15) == ["Früh"]
assert daten.schichten_woche(m15, mo15 + datetime.timedelta(weeks=1)) == ["Früh", "Spät"]
assert daten.schichten_woche(m15, mo15 + datetime.timedelta(weeks=2)) == ["Früh"]
assert daten.schichten_woche(m15, mo15 - datetime.timedelta(weeks=1)) == ["Früh", "Spät"]     # auch rückwärts
assert [x["name"] for x in db15.schichten_der("LT7", mo15 + datetime.timedelta(weeks=3))] == ["Früh", "Spät"]
assert "mindestens eine Schicht" in fehler(db15.maschine_speichern, "LT7", 8, True, alt="LT7",
                                           schichten=[["Früh"], []])
assert "höchstens" in fehler(db15.maschine_speichern, "LT7", 8, True, alt="LT7", schichten=[["Früh"]] * 5)
assert "„|“" in fehler(db15.schichten_setzen, [dict(name="A|B", beginn="6", ende="14")])
db15.auftrag_speichern(dict(nummer="W-1", maschine="LT7", kalk_min=40 * 60, liefertermin=datetime.date(2026, 12, 4)))
aus15, ein15 = rechnung.einlasten(db15, h15, 4)
kap15 = ein15["kapazitaet"]
assert kap15[("LT7", h15)] == 7.5 and kap15[("LT7", datetime.date(2026, 11, 16))] == 15.0     # KW 47 mit Spätschicht
assert kap15[("LT7", datetime.date(2026, 11, 20))] == 15.0 and kap15[("LT7", datetime.date(2026, 11, 23))] == 7.5
assert kap15[("T03", datetime.date(2026, 11, 16))] == 8.0                             # andere Maschinen unberührt
w1 = next(a for a in ein15["auftraege"] if a["nummer"] == "W-1")
assert w1["fertig"] == datetime.date(2026, 11, 17)        # 3 x 7,5 h in KW 46, dann 15 h am Montag, Rest am Dienstag
sp15 = rechnung.spannen(db15)
assert sp15.namen("LT7", h15) == ["Früh"] and sp15.stunden("LT7", datetime.date(2026, 11, 18)) == 15.0
assert sp15.teile("LT7", h15) == [(360, 8.0, "Früh")]
assert sp15.teile("LT7", datetime.date(2026, 11, 18)) == [(360, 8.0, "Früh"), (840, 8.0, "Spät")]
# Schicht ändern rechnet die kleinste Woche neu, entfernen nimmt sie aus jeder Woche; leere Wochen fallen weg
db15.schichten_setzen([dict(sch15[0], ende="13:00")] + sch15[1:])
assert {m["name"]: m for m in db15.maschinen()}["LT7"]["stunden_tag"] == 6.5
db15.schichten_setzen(sch15[1:])
m15 = {m["name"]: m for m in db15.maschinen()}["LT7"]
assert (m15["schichten"], m15["stunden_tag"]) == ("Spät", 7.5)
db15.schichten_setzen(sch15)
db15.maschine_speichern("LT7", 8, True, alt="LT7", schichten=[["Früh"], ["Spät"]], schicht_start=h15)
db15.maschine_speichern("LT7", 8, True, alt="LT7")                                   # ohne Angabe bleibt der Wechsel
assert {m["name"]: m for m in db15.maschinen()}["LT7"]["schichten"] == "Früh|Spät"
ok("R15 Wochenwechsel: Folge je Maschine, Beginn am Montag, Einlastung mit den Stunden der jeweiligen Woche")

f15 = Hauptfenster(db15, heute=h15, platz=t15)
f15.resize(1400, 900)
f15.show()
f15.reiter.setCurrentIndex(4)
app.processEvents()
assert "Früh / Spät im Wechsel" in f15.e_maschinen.item(0, 1).text()
f15.e_schichten.selectRow(0)
assert f15.schicht_bearbeiten(werte=("Frühschicht", "06:00", "14:00", 30))             # umbenennen in jeder Woche
assert {m["name"]: m for m in db15.maschinen()}["LT7"]["schichten"] == "Frühschicht|Spät"
f15.e_maschinen.selectRow(1)
assert f15.maschine_bearbeiten(werte=("T03", 8, True, "", 0, True, [["Nacht"], ["Frühschicht", "Spät"]],
                                      datetime.date(2026, 11, 18)))
m15 = {m["name"]: m for m in db15.maschinen()}["T03"]
assert (m15["schichten"], m15["schicht_start"], m15["stunden_tag"]) == ("Nacht|Frühschicht,Spät", "2026-11-16", 7.5)
f15.reiter.setCurrentIndex(1)
app.processEvents()
f15.t_zoom["Tag"].click()
app.processEvents()
tf15 = f15.tafel
assert tf15.uhr("LT7", h15, 7.5) == "14:00"                                           # KW 46: Frühschicht
assert tf15.uhr("LT7", datetime.date(2026, 11, 18), 0) == "14:00"                     # KW 47: Spätschicht
assert tf15.uhr("LT7", datetime.date(2026, 11, 18), 7.5) == "22:00"
assert tf15.uhr("T03", datetime.date(2026, 11, 18), 0) == "22:00"                     # T03 beginnt in KW 47 mit Nacht
tf15.grab()
f15.close()
db15.schliessen()
ok("R15 Wochenwechsel in den Einstellungen (Liste, Umbenennen, Maschine ändern) und in der Tagesansicht")

# ---------------------------------------------------------------- R16 Schichtkalender: Samstag, Ausnahmen (1.9)
t16 = Path(tempfile.mkdtemp())
db16 = daten.Daten(t16 / "k.db")
h16 = datetime.date(2026, 11, 11)                                                     # Mittwoch, KW 46
T16 = datetime.date
db16.maschine_speichern("LT7", 8, True, alt="LT7", schichten=["Früh"], samstag=["Früh"])
assert {m["name"]: m for m in db16.maschinen()}["LT7"]["schichten_sa"] == "Früh"
a1 = db16.ausnahme_speichern("LT7", "12.11.2026", schichten=["Früh", "Spät"], grund="Sonderschicht")
a2 = db16.ausnahme_speichern("", T16(2026, 11, 16), T16(2026, 11, 22), ["Früh"], "Kurzarbeit")
a3 = db16.ausnahme_speichern("T03", T16(2026, 11, 13), grund="Brückentag")            # ohne Schicht: frei
a4 = db16.ausnahme_speichern("T03", T16(2026, 11, 28), schichten=["Früh"], grund="Samstag einmalig")
assert [a["id"] for a in db16.ausnahmen()] == [a1, a3, a2, a4]
assert "kein Datum" in fehler(db16.ausnahme_speichern, "LT7", "morgen")
assert "vor „von“" in fehler(db16.ausnahme_speichern, "LT7", T16(2026, 11, 20), T16(2026, 11, 19))
assert "Sonntag" in fehler(db16.ausnahme_speichern, "LT7", T16(2026, 11, 15))
assert "gibt es nicht" in fehler(db16.ausnahme_speichern, "XX", T16(2026, 11, 20))
assert "gibt es nicht" in fehler(db16.ausnahme_speichern, "LT7", T16(2026, 11, 20), schichten=["Mittel"])
aus16, ein16 = rechnung.einlasten(db16, h16, 4)
k16 = ein16["kapazitaet"]
assert k16[("LT7", h16)] == 7.5 and k16[("LT7", T16(2026, 11, 12))] == 15.0           # Sonderschicht am Donnerstag
assert k16[("LT7", T16(2026, 11, 14))] == 7.5 and k16[("T03", T16(2026, 11, 14))] == 0.0   # Samstag nur LT7
assert k16[("T03", T16(2026, 11, 13))] == 0.0 and k16[("LT7", T16(2026, 11, 13))] == 7.5   # Brückentag nur T03
assert k16[("T03", T16(2026, 11, 17))] == 7.5 and k16[("T11", T16(2026, 11, 17))] == 7.5   # Kurzarbeit für alle
assert k16[("LT7", T16(2026, 11, 21))] == 7.5 and k16[("T03", T16(2026, 11, 21))] == 0.0   # Zeitraum gilt nicht Sa
assert k16[("T03", T16(2026, 11, 23))] == 8.0 and k16[("T03", T16(2026, 11, 28))] == 7.5   # danach normal; Sa einmalig
kal16 = rechnung.spannen(db16)
assert kal16.ausnahme("LT7", T16(2026, 11, 12))["grund"] == "Sonderschicht" and kal16.ausnahme("LT7", h16) is None
assert kal16.teile("LT7", T16(2026, 11, 12)) == [(360, 8.0, "Früh"), (840, 8.0, "Spät")]
assert kal16.teile("T03", T16(2026, 11, 13)) == [] and kal16.teile("LT7", T16(2026, 11, 14)) == [(360, 8.0, "Früh")]
gem16 = rechnung.grundlage(db16, h16, 4)
assert rechnung.tagesstunden(gem16, "LT7", T16(2026, 11, 15)) == 0.0                  # Sonntag bleibt frei
assert rechnung.tagesstunden(dict(gem16, kalender=None), "LT7", T16(2026, 11, 12)) == 7.5   # ohne Kalender: der Kern
db16.einstellung_setzen("samstag_stunden", "5")                                        # Samstag für alle: nur ohne eigene
k16 = rechnung.einlasten(db16, h16, 4)[1]["kapazitaet"]
assert k16[("LT7", T16(2026, 11, 14))] == 7.5 and k16[("T03", T16(2026, 11, 14))] == 5.0
db16.ausnahme_speichern("LT7", T16(2026, 11, 12), schichten=["Früh"], grund="doch normal", id=a1)
assert rechnung.einlasten(db16, h16, 4)[1]["kapazitaet"][("LT7", T16(2026, 11, 12))] == 7.5
sch16 = db16.schichten()
db16.schicht_umbenennen("Früh", "Tag")
db16.schichten_setzen([dict(sch16[0], name="Tag")] + sch16[1:])
m16 = {m["name"]: m for m in db16.maschinen()}["LT7"]
assert (m16["schichten"], m16["schichten_sa"]) == ("Tag", "Tag") and db16.ausnahmen()[0]["namen"] == ["Tag"]
db16.schichten_setzen(sch16[1:])                       # Schicht entfernt: Ausnahmen nur mit ihr fallen weg, „frei“ bleibt
assert [a["id"] for a in db16.ausnahmen()] == [a3] and \
    {m["name"]: m for m in db16.maschinen()}["LT7"]["schichten_sa"] == ""
db16.schichten_setzen(sch16)
db16.maschine_speichern("T3", 8, True, alt="T03")
assert db16.ausnahmen()[0]["maschine"] == "T3"                                        # Umbenennen zieht die Ausnahme mit
ok("R16 Schichtkalender: Schichten am Samstag je Maschine, Ausnahmen (Sonderschicht, Kurzarbeit, frei), Vorrang")

f16 = Hauptfenster(db16, heute=h16, platz=t16)
f16.resize(1400, 900)
f16.show()
f16.reiter.setCurrentIndex(4)
app.processEvents()
assert f16.e_ausnahmen.rowCount() == 1 and f16.e_ausnahmen.item(0, 2).text() == "frei"
assert f16.ausnahme_bearbeiten(neu=True, werte=("", h16, h16, ["Früh", "Spät"], "Sonderschicht"))
assert f16.e_ausnahmen.rowCount() == 2 and f16.e_ausnahmen.item(0, 1).text() == "alle"
assert "Mi 11.11.2026" in f16.e_ausnahmen.item(0, 0).text() and f16.e_ausnahmen.item(0, 2).text() == "Früh + Spät"
f16.e_ausnahmen.selectRow(0)
assert f16.ausnahme_bearbeiten(werte=("LT7", h16, T16(2026, 11, 12), ["Spät"], "Spät statt Früh"))
assert "bis Do 12.11.2026" in f16.e_ausnahmen.item(0, 0).text() and f16.e_ausnahmen.item(0, 1).text() == "LT7"
f16.e_schichten.selectRow(0)
assert f16.schicht_schieben(1) and [x["name"] for x in db16.schichten()] == ["Spät", "Früh", "Nacht"]
assert f16.e_schichten.currentRow() == 1 and not f16.schicht_schieben(-2)
assert f16.schicht_schieben(-1) and [x["name"] for x in db16.schichten()] == ["Früh", "Spät", "Nacht"]
f16.e_maschinen.selectRow(0)
assert f16.maschine_bearbeiten(werte=("LT7", 8, True, "", 0, True, ["Früh"], None, ["Früh", "Spät"]))
assert "Sa Früh + Spät" in f16.e_maschinen.item(0, 1).text()
f16.reiter.setCurrentIndex(1)
app.processEvents()
f16.t_zoom["Tag"].click()
app.processEvents()
assert f16.tafel.uhr("LT7", h16, 0) == "14:00" and f16.tafel.spannen.ausnahme("LT7", h16)["grund"] == "Spät statt Früh"
f16.tafel.grab()
f16.reiter.setCurrentIndex(4)
app.processEvents()
f16.e_ausnahmen.selectRow(0)
assert f16.ausnahme_entfernen() and f16.e_ausnahmen.rowCount() == 1
f16.close()
db16.schliessen()
ok("R16 Einstellungen: Ausnahmen anlegen, ändern, entfernen, Schichten umsortieren, Samstag bei der Maschine")

# ---------------------------------------------------------------- R17 Suchen, Vollbild, A3, Tages-PDF, Ist (1.9)
t17 = Path(tempfile.mkdtemp())
db17 = daten.Daten(t17 / "p.db")
h17 = datetime.date(2026, 11, 11)
J17 = datetime.datetime
for nr17, kunde17, masch17, minuten17, termin17 in (
        ("P-1", "Kramer", "LT7", 300, 13), ("P-2", "Gerüstbau Nord", "LT7", 900, 20), ("P-3", "Kramer", "T03", 200, 18),
        ("P-4", "Ohm", "T03", 120, 19)):
    db17.auftrag_speichern(dict(nummer=nr17, kunde=kunde17, maschine=masch17, kalk_min=minuten17,
                                liefertermin=datetime.date(2026, 11, termin17)))
i17 = {a["nummer"]: a["id"] for a in db17.auftraege()}
db17.starten(i17["P-1"], J17(2026, 11, 11, 7, 12))
db17.starten(i17["P-4"], J17(2026, 11, 11, 6, 5))
db17.fertig_melden(i17["P-4"], 150, h17)
ist17 = rechnung.tag_ist(db17, h17, jetzt=J17(2026, 11, 11, 13, 0))
assert [(x["nummer"], x["art"], x["ist_min"], x["kalk_min"], x["abweichung"]) for x in ist17] == [
    ("P-1", "laeuft", 348, 300, 48), ("P-4", "fertig", 150, 120, 30)]
assert ist17[0]["start"] == J17(2026, 11, 11, 7, 12) and ist17[1]["start"] is not None
txt17 = rechnung.tag_ist_text(ist17)
assert txt17["LT7"] == ["P-1 läuft seit 07:12, 5 h 48 min von 5 h 00 min, überzieht um 48 min"]
assert txt17["T03"][0].startswith("P-4 fertig") and txt17["T03"][0].endswith("2 h 30 min statt 2 h 00 min (+30 min)")
assert rechnung.tag_ist(db17, datetime.date(2026, 11, 12), jetzt=J17(2026, 11, 12, 8, 0))[0]["nummer"] == "P-1"
ok("R17 Tatsächliches je Tag: läuft seit, gelaufen gegen kalkuliert, überzieht, fertig mit Abweichung")

f17 = Hauptfenster(db17, heute=h17, platz=t17)
f17.resize(1400, 900)
f17.show()
f17.reiter.setCurrentIndex(1)
app.processEvents()
f17.t_zoom["1 Woche"].click()
app.processEvents()
assert f17.tafel_suchen("kramer") == i17["P-1"] and f17.tafel.auswahl == i17["P-1"]
assert f17.tafel_suchen("kramer", weiter=True) == i17["P-3"] and f17.tafel_suchen("kramer", weiter=True) == i17["P-1"]
assert f17.tafel_suchen("p-2") == i17["P-2"] and "1 von 1" in f17.statusBar().currentMessage()
assert f17.tafel_suchen("gibtsnicht") is None and f17.tafel.auswahl is None
f17.t_suche.setText("P-3")
assert f17.tafel.auswahl == i17["P-3"]
f17.t_suche.setText("")
assert f17.tafel.auswahl is None and not f17.t_ist.isVisible()
f17.t_zoom["Tag"].click()
app.processEvents()
assert f17.t_ist.isVisible() and "Heute tatsächlich" in f17.t_ist.text() and "P-4 fertig" in f17.t_ist.text()
z17 = f17.tafel_zustand()[(i17["P-1"], None)]
assert z17["laeuft"] == "07:12" and z17["kalk"] == 300 and z17["gelaufen"] >= 0
f17.tafel.grab()
tage17 = list(f17.tafel.tage)
pdf17 = f17.tag_pdf(t17 / "tag.pdf")
assert Path(pdf17).read_bytes().startswith(b"%PDF") and f17.tafel.tage == tage17 and f17.tafel.tag_an
assert f17.tafel_rahmen.tag_zeigen() == h17
a4, a3 = f17.pdf(t17 / "a4.pdf"), f17.pdf(t17 / "a3.pdf", gross=True)
assert Path(a3).read_bytes().startswith(b"%PDF") and Path(a3).stat().st_size > 2000
assert Path(a4).stat().st_size > 2000 and f17.k_pdf.menu() is not None and len(f17.k_pdf.menu().actions()) == 5
v17 = f17.tafel_vollbild(zeigen=False)
v17.resize(1600, 900)
v17.show()
app.processEvents()
assert v17.tafel.ein is f17.ein and not v17.tafel.ziehbar and "Plantafel" in v17.titel.text()
assert v17.knoepfe["1 Woche"].isChecked() and v17.rahmen.tage == 7
v17.ansicht("Tag")
app.processEvents()
assert v17.tafel.tag_an and v17.rahmen.tag_zeigen() == h17
v17.tafel.grab()
f17.laden()                                                                           # Neuladen füllt auch das Vollbild
assert v17.tafel.ein is f17.ein
v17.close()
f17.close()
db17.schliessen()
ok("R17 Plantafel: Suchen mit nächstem Treffer, Vollbild, PDF in A3, Tagesansicht als PDF, Zeile „Heute tatsächlich“")

# ---------------------------------------------------------------- R19 Automatische Optimierung (1.9)
t19 = Path(tempfile.mkdtemp())
db19 = daten.Daten(t19 / "o.db")
h19 = datetime.date(2026, 11, 11)
for nr19, masch19, minuten19, termin19 in (("O-1", "LT7", 900, 12), ("O-2", "LT7", 900, 13), ("O-3", "LT7", 600, 16),
                                           ("O-4", "T03", 120, 20), ("O-5", "LT7", 300, 12)):
    db19.auftrag_speichern(dict(nummer=nr19, kunde="Kunde", maschine=masch19, kalk_min=minuten19,
                                liefertermin=datetime.date(2026, 11, termin19)))
i19 = {a["nummer"]: a["id"] for a in db19.auftraege()}
db19.vorrang_setzen(i19["O-3"], 1)                                                    # von Hand vorgezogen
aus19, ein19 = rechnung.einlasten(db19, h19, 4)
vor19 = rechnung._guete(ein19)
opt19 = rechnung.optimieren(aus19, ein19, 2)
assert opt19 is not None and opt19["vorher"] == vor19 and opt19["nachher"] < vor19
assert opt19["schritte"] and all(x["art"] in ("maschine", "vorziehen", "termin") for x in opt19["schritte"])
assert opt19["aenderungen"] and rechnung._guete(opt19["ein"]) == opt19["nachher"]
assert [a["maschine"] for a in db19.auftraege()].count("LT7") == 4                    # rechnen speichert nichts
davor19 = db19.optimierung_uebernehmen(opt19["schritte"])
assert rechnung._guete(rechnung.einlasten(db19, h19, 4)[1]) == opt19["nachher"]       # gespeichert = vorhergesagt
assert any("automatische Optimierung übernommen" in v["was"] for v in db19.verlauf(opt19["schritte"][0]["id"]))
db19.optimierung_zurueck(davor19)
assert rechnung._guete(rechnung.einlasten(db19, h19, 4)[1]) == vor19
assert {a["nummer"]: (a["maschine"], a["vorrang"] > 0) for a in db19.auftraege()}["O-3"] == ("LT7", True)
# laufende Aufträge und feste Plätze bleiben unberührt
db19.starten(i19["O-1"], datetime.datetime(2026, 11, 11, 6, 0))
db19.festlegen(i19["O-2"], datetime.date(2026, 11, 12))
aus19, ein19 = rechnung.einlasten(db19, h19, 4)
opt19b = rechnung.optimieren(aus19, ein19, 2)
assert opt19b is None or not {x["id"] for x in opt19b["schritte"]} & {i19["O-1"], i19["O-2"]}
db19.stoppen(i19["O-1"], datetime.datetime(2026, 11, 11, 6, 0))
db19.loesen(i19["O-2"])
leer19 = daten.Daten(t19 / "leer.db")
aus19l, ein19l = rechnung.einlasten(leer19, h19, 4)
assert rechnung.optimieren(aus19l, ein19l, 2) is None                                 # nichts zu verbessern
leer19.schliessen()
ok("R19 Optimierung: Vorschlag verbessert die Termine, speichert nichts, Übernehmen = Vorhersage, Rückgängig")

f19 = Hauptfenster(db19, heute=h19, platz=t19)
f19.resize(1400, 900)
f19.show()
f19.reiter.setCurrentIndex(1)
app.processEvents()
v19 = f19.optimieren(zeigen=False, uebernehmen=False)
assert v19 is not None and not f19.k_rueck.isVisible() and f19.rueck_opt is None      # nur gerechnet
d19 = OptimierenDialog(f19, v19)
assert d19.schritte.rowCount() == len(v19["schritte"]) and d19.wirkung.rowCount() == len(v19["aenderungen"])
assert d19.k_ok.isEnabled()
d19.grab()
d19.close()
vorher19 = rechnung._guete(f19.ein)
assert f19.optimieren(zeigen=False, uebernehmen=True) is not None
assert rechnung._guete(f19.ein) == v19["nachher"] < vorher19
assert f19.k_rueck.isVisible() and f19.k_rueck.text() == "Optimierung rückgängig" and "übernommen" in f19.zug_zeile.text()
assert f19.verschieben_rueckgaengig() and rechnung._guete(f19.ein) == vorher19 and not f19.k_rueck.isVisible()
assert f19.k_rueck.text() == "Verschieben rückgängig"
f19.close()
db19.schliessen()
ok("R19 Knopf Optimieren: Dialog mit Änderungen und Wirkung, Übernehmen, Optimierung rückgängig")

# ---------------------------------------------------------------- R20 Rüstzeit (2.0, Plan A1)
t20 = Path(tempfile.mkdtemp())
db20 = daten.Daten(t20 / "a.db")
h20 = datetime.date(2026, 11, 16)                                                     # Montag
assert db_verbindung.schema_version(db20.con) == daten.SCHEMA >= 11
db20.maschine_speichern("LT7", 8, alt="LT7", ruest=30, max_durchmesser=150, max_laenge=6500)
db20.maschine_speichern("T03", 8, alt="T03", ruest=20, max_durchmesser=80)
m20 = {m["name"]: m for m in db20.maschinen()}
assert (m20["LT7"]["ruest_min"], m20["LT7"]["max_durchmesser"], m20["T03"]["max_laenge"]) == (30, 150, 0)
for falsch20 in (dict(ruest=-1), dict(ruest="x"), dict(max_durchmesser=-5)):
    try:
        db20.maschine_speichern("LT7", 8, alt="LT7", **falsch20)
        raise AssertionError(falsch20)
    except daten.Fehler:
        pass
i20 = {}
for nr20, termin20, material20 in (("A1", 20, "60x60x3 S235"), ("A2", 23, "Rohr 40x2"), ("A3", 24, "60x60x3 s235")):
    i20[nr20] = db20.auftrag_speichern(dict(nummer=nr20, maschine="LT7", kalk_min=120, material=material20,
                                            liefertermin=datetime.date(2026, 11, termin20)))
aus20, ein20 = rechnung.einlasten(db20, h20)
je20 = {a["nummer"]: a for a in ein20["auftraege"]}
assert all(abs(je20[n]["h"] - 2.5) < 1e-9 and je20[n]["ruest_h"] == 0.5 for n in ("A1", "A2", "A3"))   # 2 h + 30 min
assert abs(ein20["ruest_h"] - 1.5) < 1e-9 and ein20["ruest_gespart_h"] == 0
assert je20["A3"]["stuecke"][-1][2] == 7.5 and ein20["plan"][i20["A1"]]["ruest_h"] == 0.5
# gleiches Material direkt hintereinander (Groß und Klein egal): das Rüsten entfällt
db20.auftrag_speichern(dict(id=i20["A2"], nummer="A2", maschine="LT7", kalk_min=120, material="60X60X3 S235",
                            liefertermin=datetime.date(2026, 11, 23)))
ein20b = rechnung.einlasten(db20, h20)[1]
je20b = {a["nummer"]: a for a in ein20b["auftraege"]}
assert (je20b["A1"]["ruest_h"], je20b["A2"]["ruest_h"], je20b["A3"]["ruest_h"]) == (0.5, 0.0, 0.0)
assert je20b["A2"]["ruest_gespart_h"] == 0.5 and abs(je20b["A2"]["h"] - 2.0) < 1e-9 and ein20b["ruest_gespart_h"] == 1.0
# Rüstzeit nur für diesen Auftrag: eigene Zeit, 0 = ohne, leer = wieder wie die Maschine
db20.auftrag_speichern(dict(id=i20["A1"], nummer="A1", maschine="LT7", kalk_min=120, ruest_min="90",
                            liefertermin=datetime.date(2026, 11, 20)))
assert {a["nummer"]: a for a in rechnung.einlasten(db20, h20)[1]["auftraege"]}["A1"]["ruest_h"] == 1.5
assert any("Rüstzeit: 90 min" in v["was"] for v in db20.verlauf(i20["A1"]))
db20.auftrag_speichern(dict(id=i20["A1"], nummer="A1", maschine="LT7", kalk_min=120, ruest_min=0,
                            liefertermin=datetime.date(2026, 11, 20)))
assert not {a["nummer"]: a for a in rechnung.einlasten(db20, h20)[1]["auftraege"]}["A1"].get("ruest_h")
db20.auftrag_speichern(dict(id=i20["A1"], nummer="A1", maschine="LT7", kalk_min=120, ruest_min="",
                            liefertermin=datetime.date(2026, 11, 20)))
assert db20.auftrag(i20["A1"])["ruest_min"] is None
# was schon läuft oder gelaufen ist, ist gerüstet
db20.starten(i20["A1"], datetime.datetime(2026, 11, 16, 6, 0))
db20.stoppen(i20["A1"], datetime.datetime(2026, 11, 16, 6, 30))
je20c = {a["nummer"]: a for a in rechnung.einlasten(db20, h20)[1]["auftraege"]}
assert not je20c["A1"].get("ruest_h") and abs(je20c["A1"]["h"] - 1.5) < 1e-9 and je20c["A2"]["ruest_gespart_h"] == 0.5
# ohne Rüstzeit und ohne Paket-A-Angaben rechnet weiter der Kern der Kalkulation
alt20 = daten.Daten(t20 / "alt.db")
alt20.auftrag_speichern(dict(nummer="X", maschine="LT7", kalk_min=60))
assert "ruest_h" not in rechnung.einlasten(alt20, h20)[1]["auftraege"][0] and rechnung.einlasten(alt20, h20)[1]["ruest_h"] == 0
alt20.schliessen()
ok("R20 Rüstzeit je Maschine und je Auftrag; gleiches Material hintereinander spart das Rüsten; Laufendes ist gerüstet")

# ---------------------------------------------------------------- R21 Maschineneignung (2.0, Plan A3)
assert daten.passt_nicht(m20["T03"], 100, 0) and not daten.passt_nicht(m20["T03"], 80, 9000)
assert daten.passt_nicht(m20["LT7"], 0, 7000) and not daten.passt_nicht(m20["LT7"], 0, 0)
db20.auftrag_speichern(dict(id=i20["A3"], nummer="A3", maschine="LT7", kalk_min=120, durchmesser="100", laenge="6000",
                            liefertermin=datetime.date(2026, 11, 24)))
for tun20 in (lambda: db20.maschine_wechseln(i20["A3"], "T03"),
              lambda: db20.festlegen(i20["A3"], h20, maschine="T03"),
              lambda: db20.auftrag_speichern(dict(id=i20["A3"], nummer="A3", maschine="T03", kalk_min=120)),
              lambda: db20.auftrag_speichern(dict(nummer="A9", maschine="T03", kalk_min=60, durchmesser=81))):
    try:
        tun20()
        raise AssertionError("passt nicht, wurde aber gespeichert")
    except daten.Fehler as e20:
        assert "passt nicht auf T03" in str(e20)
assert db20.auftrag(i20["A3"])["maschine"] == "LT7" and db20.auftrag(nummer="A9") is None
db20.maschine_wechseln(i20["A3"], "T11")                                              # T11 hat keine Grenze
db20.maschine_wechseln(i20["A3"], "LT7")
# Ausweichmaschine und Optimierung schlagen die unpassende Maschine nie vor
e20 = daten.Daten(t20 / "e.db")
e20.maschine_speichern("T03", 8, alt="T03", max_durchmesser=80, ausweich=True)
e20.maschine_speichern("LT7", 8, alt="LT7", ausweich=True)
e20.maschine_speichern("T11", 8, alt="T11", ausweich=False)
for n20 in range(4):
    e20.auftrag_speichern(dict(nummer=f"E{n20}", maschine="LT7", kalk_min=600, durchmesser=100 if n20 < 3 else 60,
                               liefertermin=datetime.date(2026, 11, 17)))
aus20e, ein20e = rechnung.einlasten(e20, h20)
weich20 = rechnung.ausweichen(aus20e, ein20e)
klein20 = e20.auftrag(nummer="E3")["id"]
assert weich20 and set(weich20) == {klein20} and weich20[klein20]["maschine"] == "T03"
opt20 = rechnung.optimieren(aus20e, ein20e, 2)
assert opt20 and all(x["id"] == klein20 for x in opt20["schritte"] if x["art"] == "maschine")
gleich20 = rechnung.optimieren(aus20e, ein20e, 2, ziel=rechnung.ZIEL_GLEICH)
assert gleich20 and {x["id"] for x in gleich20["schritte"]} == {klein20}
e20.schliessen()
ok("R21 Eignung: Rohr zu groß für die Maschine wird abgelehnt (Auftrag, Wechsel, Plantafel) und nie vorgeschlagen")

# ---------------------------------------------------------------- R22 Teillieferungen (2.0, Plan A5)
l20 = daten.Daten(t20 / "l.db")
ab20 = l20.auftrag_speichern(dict(nummer="AB-1", maschine="LT7", kalk_min=900, liefertermin=datetime.date(2026, 11, 18),
                                  lieferungen=[dict(termin="18.12.2026", menge="200"),
                                               dict(termin=datetime.date(2026, 11, 20), menge=100)]))
a22 = l20.auftrag(ab20)
assert [(x["termin"], x["menge"]) for x in a22["lieferungen"]] == [("2026-11-20", 100.0), ("2026-12-18", 200.0)]
assert a22["liefertermin"] == "2026-12-18"                                            # der letzte Termin
assert any("Teillieferungen: 20.11.2026 100 Stück; 18.12.2026 200 Stück" in v["was"] for v in l20.verlauf(ab20))
eil20 = l20.auftrag_speichern(dict(nummer="EIL", maschine="LT7", kalk_min=480, liefertermin=datetime.date(2026, 11, 24)))
aus22, ein22 = rechnung.einlasten(l20, h20)
teile22 = [a for a in ein22["auftraege"] if a["id"] == ab20]
assert [(a["teil"], a["teil_von"], round(a["h"], 2), a["termin"]) for a in teile22] == [
    (1, 2, 5.0, "2026-11-20"), (2, 2, 10.0, "2026-12-18")]
folge22 = [a["nummer"] for a in rechnung.arbeitsliste(ein22, "LT7")]
assert folge22 == ["AB-1 · Lieferung 1/2", "EIL", "AB-1 · Lieferung 2/2"]             # jede Lieferung nach ihrem Termin
p22 = ein22["plan"][ab20]
assert [t["teil"] for t in p22["teile"]] == [1, 2] and p22["teile"][0]["fertig"] == h20
assert p22["fertig"] == max(t["fertig"] for t in p22["teile"]) and p22["risiko"] == einlastung.OK
# was gelaufen ist, zählt für die früheste Lieferung; ist sie abgearbeitet, bleibt nur die nächste
l20.starten(ab20, datetime.datetime(2026, 11, 16, 6, 0))
l20.stoppen(ab20, datetime.datetime(2026, 11, 16, 8, 0))
assert [round(a["h"], 2) for a in rechnung.einlasten(l20, h20)[1]["auftraege"] if a["id"] == ab20] == [3.0, 10.0]
l20.starten(ab20, datetime.datetime(2026, 11, 16, 8, 0))
l20.stoppen(ab20, datetime.datetime(2026, 11, 16, 12, 0))
rest22 = [a for a in rechnung.einlasten(l20, h20)[1]["auftraege"] if a["id"] == ab20]
assert [(a["teil"], round(a["h"], 2)) for a in rest22] == [(2, 9.0)]
for falsch22 in ([dict(termin="19.11.2026", menge=5)], [dict(termin="", menge=5), dict(termin="1.12.2026", menge=5)],
                 [dict(termin="19.11.2026", menge=0), dict(termin="1.12.2026", menge=5)]):
    try:
        l20.auftrag_speichern(dict(id=eil20, nummer="EIL", maschine="LT7", kalk_min=480, lieferungen=falsch22))
        raise AssertionError(falsch22)
    except daten.Fehler:
        pass
try:
    l20.auftrag_speichern(dict(id=eil20, nummer="EIL", lieferungen=[dict(termin="19.11.2026", menge=5),
                                                                    dict(termin="1.12.2026", menge=5)],
                               gaenge=[dict(name="Lasern", platz="LT7", kalk_min=60),
                                       dict(name="Entgraten", platz="T03", kalk_min=30)]))
    raise AssertionError("Teillieferungen mit Arbeitsgängen")
except daten.Fehler:
    pass
l20.auftrag_speichern(dict(id=ab20, nummer="AB-1", maschine="LT7", kalk_min=900, lieferungen=[],
                           liefertermin=datetime.date(2026, 12, 18)))
assert not l20.auftrag(ab20)["lieferungen"] and all("teil" not in a for a in rechnung.einlasten(l20, h20)[1]["auftraege"])
l20.schliessen()
ok("R22 Teillieferungen: Laufzeit nach Mengen geteilt, jede Lieferung mit eigenem Termin eingelastet, Risiko je Lieferung")

# ---------------------------------------------------------------- R23 Optimierung mit Ziel (2.0, Plan A2)
o23 = daten.Daten(t20 / "o.db")
o23.maschine_speichern("LT7", 8, alt="LT7", ruest=60, ausweich=True)
o23.maschine_speichern("T03", 8, alt="T03", ruest=60, ausweich=True)
o23.maschine_speichern("T11", 8, alt="T11", ausweich=False)
for nr23, termin23, material23 in (("R1", 1, "Rohr A"), ("R2", 2, "Rohr B"), ("R3", 3, "Rohr A"), ("R4", 4, "Rohr B")):
    o23.auftrag_speichern(dict(nummer=nr23, maschine="LT7", kalk_min=120, material=material23,
                               liefertermin=datetime.date(2026, 12, termin23)))
aus23, ein23 = rechnung.einlasten(o23, h20)
assert rechnung.optimieren(aus23, ein23, 2) is None                                    # alle Termine sind zu halten
r23 = rechnung.optimieren(aus23, ein23, 2, ziel=rechnung.ZIEL_RUESTEN)
assert r23 and r23["ziel"] == rechnung.ZIEL_RUESTEN and r23["ruest"] == (4.0, 2.0) and r23["nachher"][:2] == (0, 0)
assert all(x["art"] == rechnung.OPT_FOLGE and x["vorrang"] for x in r23["schritte"])
vorher23 = {a["nummer"]: a["vorrang"] for a in o23.auftraege()}
davor23 = o23.optimierung_uebernehmen(r23["schritte"])
aus23b, ein23b = rechnung.einlasten(o23, h20)
assert ein23b["ruest_h"] == 2.0 and [a["material"] for a in rechnung.arbeitsliste(ein23b, "LT7")] in (
    ["Rohr A", "Rohr A", "Rohr B", "Rohr B"], ["Rohr B", "Rohr B", "Rohr A", "Rohr A"])
assert rechnung.optimieren(aus23b, ein23b, 2, ziel=rechnung.ZIEL_RUESTEN) is None      # nichts mehr zu sparen
o23.optimierung_zurueck(davor23)
assert {a["nummer"]: a["vorrang"] for a in o23.auftraege()} == vorher23
assert rechnung.einlasten(o23, h20)[1]["ruest_h"] == 4.0
# Rüsten sparen darf keinen Termin kosten
o23.auftrag_speichern(dict(id=o23.auftrag(nummer="R2")["id"], nummer="R2", maschine="LT7", kalk_min=120,
                           liefertermin=h20))
o23.auftrag_speichern(dict(id=o23.auftrag(nummer="R4")["id"], nummer="R4", maschine="LT7", kalk_min=120,
                           liefertermin=h20))
aus23c, ein23c = rechnung.einlasten(o23, h20)
r23c = rechnung.optimieren(aus23c, ein23c, 2, ziel=rechnung.ZIEL_RUESTEN)
assert r23c is None or r23c["nachher"][:2] <= rechnung._guete(ein23c)[:2]
# gleichmäßige Auslastung: Arbeit wandert auf die leere Ausweichmaschine, nie auf einen anderen Arbeitsplatz
g23 = rechnung.optimieren(aus23, ein23, 2, ziel=rechnung.ZIEL_GLEICH)
assert g23 and g23["ungleich"][1] < g23["ungleich"][0] and g23["nachher"][:2] == (0, 0)
assert all(x["art"] == rechnung.OPT_MASCHINE and x["nach"] == "T03" for x in g23["schritte"])
weite23 = rechnung.reichweite(aus23, g23["ein"], ["LT7", "T03"])
assert abs(weite23["LT7"] - weite23["T03"]) < abs(rechnung.reichweite(aus23, ein23, ["LT7", "T03"])["LT7"])
assert [z for z, _n in rechnung.ZIELE] == [rechnung.ZIEL_TERMIN, rechnung.ZIEL_RUESTEN, rechnung.ZIEL_GLEICH]
ok("R23 Optimierung mit Ziel: wenig Rüsten stellt gleiches Material zusammen, gleichmäßig verteilt, Termine bleiben")

# ---------------------------------------------------------------- R24 Fenster zu Paket A, Halle-Vollbild (2.0, A4)
f20 = Hauptfenster(db20, heute=h20, platz=t20)
f20.resize(1400, 900)
f20.show()
app.processEvents()
d20 = F.AuftragDialog(db20, db20.auftrag(i20["A3"]), f20)
assert d20.werkstoff.text() == "60x60x3 s235" and d20.durchmesser.text() == "100" and d20.laenge.text() == "6000"
assert d20.ruest.text() == "" and "30 min" in d20.ruest_text.text() and d20.passt_text.isHidden()
d20.maschine.setCurrentText("T03")
assert "passt nicht auf T03" in d20.passt_text.text() and "20 min" in d20.ruest_text.text()
assert not d20.speichern() and "passt nicht auf T03" in d20.fehler.text()
d20.maschine.setCurrentText("LT7")
d20.ruest.setText("15")
d20.mit_teilen.setChecked(True)
assert len(d20.teile.zeilen) == 2 and not d20.termin.isEnabled()
d20.teile.zeilen[0][1].setText("40")
d20.teile.zeilen[1][1].setText("60")
assert d20.speichern()
a24 = db20.auftrag(i20["A3"])
assert a24["ruest_min"] == 15 and [x["menge"] for x in a24["lieferungen"]] == [40.0, 60.0]
assert a24["liefertermin"] == a24["lieferungen"][-1]["termin"]
d20b = F.AuftragDialog(db20, a24, f20)
assert d20b.mit_teilen.isChecked() and len(d20b.teile.zeilen) == 2 and d20b.ruest.text() == "15"
d20b.teile.entfernen(d20b.teile.zeilen[0])
assert not d20b.speichern() and "mindestens zwei" in d20b.fehler.text()
d20b.mit_teilen.setChecked(False)
assert d20b.speichern() and not db20.auftrag(i20["A3"])["lieferungen"]
f20.laden()
kopf20 = [f20.liste.horizontalHeaderItem(c).text() for c in range(f20.liste.columnCount())]
assert "Material (Rüsten)" in kopf20 and not f20.liste.isColumnHidden(kopf20.index("Material (Rüsten)"))
f20.reiter.setCurrentIndex(F.EINSTELLUNGEN)
app.processEvents()
assert f20.e_maschinen.item(0, 6).text() == "30 min" and "Ø bis 150 mm" in f20.e_maschinen.item(0, 7).text()
f20.e_maschinen.selectRow(0)
assert f20.maschine_bearbeiten(werte=("LT7", 8, True, "", 0, True, None, None, None, 25, 200, 0))
assert {m["name"]: m for m in db20.maschinen()}["LT7"]["ruest_min"] == 25
f20.reiter.setCurrentIndex(1)
app.processEvents()
assert [a.text() for a in f20.k_optimieren.menu().actions()] == [n for _z, n in rechnung.ZIELE] + ["", "Bündeln …"]
db20.auftrag_speichern(dict(id=i20["A2"], nummer="A2", maschine="LT7", kalk_min=120, material="Rohr 40x2",
                            liefertermin=datetime.date(2026, 11, 23)))
f20.laden()
tipp20 = f20.tafel.tipp(next(a for a in f20.ein["auftraege"] if a.get("ruest_h")))
assert "Davon Rüsten" in tipp20 and "Material:" in tipp20
f20.grab()                                                                            # Rüsten als dunkler Anfang
# Vollbild für die Halle: große Schrift, Uhr, automatisches Blättern; der Platz merkt sich die Wahl
v20 = f20.tafel_vollbild(zeigen=False)
v20.resize(1600, 900)
v20.show()
app.processEvents()
assert v20.faktor == 1.5 and v20.sicht.transform().m11() == 1.5                       # Vorgabe: groß
breite20 = v20.rahmen.width()
v20.schrift_setzen(2.0)
app.processEvents()
assert v20.sicht.transform().m11() == 2.0 and v20.rahmen.width() < breite20           # gleiche Fensterbreite, größer
assert ort.ini_lesen(t20).get("halle_schrift") == "2"
v20.jetzt = datetime.datetime(2026, 11, 16, 9, 5)
v20.uhr_zeigen()
assert v20.uhr.text() == "Montag, 16.11.2026   09:05 Uhr"
v20.ansicht("Tag")
app.processEvents()
assert v20.rahmen.tag_zeigen() == h20
v20.resize(1600, 500)                                                                 # nicht alle Maschinen passen
app.processEvents()
runter20 = v20.sicht.verticalScrollBar()
assert runter20.maximum() > 0 and runter20.value() == 0
v20.weiter()
assert runter20.value() > 0 and v20.rahmen.tag_zeigen() == h20                        # erst die unteren Maschinen
while runter20.value() < runter20.maximum():
    v20.weiter()
v20.weiter()
assert runter20.value() == 0 and v20.rahmen.tag_zeigen() == h20 + datetime.timedelta(days=1)
v20.schrift_setzen(1.0, merken=False)
v20.resize(1600, 900)
app.processEvents()
v20.ansicht("Tag")
assert runter20.maximum() == 0
v20.weiter()
assert v20.rahmen.tag_zeigen() == h20 + datetime.timedelta(days=1)
for _n20 in range(3):
    v20.weiter()
assert v20.rahmen.tag_zeigen() == datetime.date(2026, 11, 20)                         # Freitag, die fünfte Seite
v20.weiter()
assert v20.rahmen.tag_zeigen() == h20 and v20.seite == 0                              # wieder von vorn
v20.ansicht("Tag")
for _n20 in range(4):
    v20.weiter()
v20.ansicht("1 Woche")
assert v20.seite == 0 and v20.rahmen.horizontalScrollBar().value() == 0
v20.weiter()
assert v20.rahmen.horizontalScrollBar().value() > 0
v20.takt_setzen(30)
assert v20.takt.isActive() and v20.takt.interval() == 30000 and ort.ini_lesen(t20).get("halle_takt") == "30"
v20.takt_setzen(0)
assert not v20.takt.isActive()
v20.grab()
v20.close()
f20.vollbild = None
v20b = f20.tafel_vollbild(zeigen=False)
assert v20b.faktor == 2.0 and v20b.blaettert.currentData() == 0                       # gemerkt
v20b.close()
# Klick auf einen Wochenbalken: die Plantafel springt zu dieser Woche (Patrick 11.11.2026)
f20.tafel_zoom("1 Woche", merken=False)
app.processEvents()
rollt20 = f20.tafel_rahmen.horizontalScrollBar()
assert rollt20.value() == 0 and f20.tafel.tagbreite_fest
mo20 = h20 + datetime.timedelta(weeks=2)
f20.balken.gewaehlt.emit("LT7", mo20)
assert rollt20.value() == int(f20.tafel.tage.index(mo20) * f20.tafel.tagbreite_fest) > 0 and f20.woche == ("LT7", mo20)
assert f20.tafel_zu_woche(h20 - datetime.timedelta(weeks=3)) == h20 and rollt20.value() == 0    # vergangene Woche: heute
f20.tafel_zoom("Tag", merken=False)
app.processEvents()
f20.balken.gewaehlt.emit("T03", mo20)
assert f20.tafel_rahmen.tag_zeigen() == mo20
f20.tafel_zoom("Alles", merken=False)
assert f20.tafel_zu_woche(mo20) is None                                               # alles ist schon zu sehen
f20.tafel_zoom("1 Woche", merken=False)
ok("R24 Auftrag und Maschine mit Rüstzeit, Rohrmaßen, Teillieferungen; Vollbild für die Halle mit Schrift, Uhr, Blättern")

# ---------------------------------------------------------------- R25 Fertig melden mit Suche und Uhrzeit (2.0)
from rl_auslastung.fenster import FertigDialog  # noqa: E402

s25 = daten.Daten(t20 / "s.db")
for nr25, kunde25 in (("A-2611", "Kramer"), ("A-2612", "Gerüstbau Nord"), ("B-26", "Voss"), ("A-2620", "Hesse")):
    s25.auftrag_speichern(dict(nummer=nr25, kunde=kunde25, maschine="LT7", kalk_min=90))
weg25 = s25.auftrag_speichern(dict(nummer="A-2699", kunde="fertig", maschine="LT7", kalk_min=60))
s25.fertig_melden(weg25, 60, datetime.date(2026, 11, 13))
assert s25.auftrag(weg25)["fertig_um"] is None                                        # ohne Uhrzeit: unbekannt
f25 = Hauptfenster(s25, heute=h20, platz=t20)
f25.show()
app.processEvents()
f25.liste.clearSelection()
f25.liste.setCurrentCell(-1, -1)
f25.knoepfe_setzen()
assert f25.gewaehlt() is None and f25.k_fertig.isEnabled() and f25.k_fertig.shortcut().toString() == "F8"
d25 = f25.fertig_melden(zeigen=False)                                                 # ohne Auswahl: Suche
assert d25.mit_suche and d25.auftrag is None and not d25.k_ok.isEnabled() and d25.treffer.count() == 4
d25.suche.setText("26")
assert [a["nummer"] for a in d25.treffer_liste] == ["A-2611", "A-2612", "A-2620", "B-26"]
d25.suche.setText("b-26")
assert [a["nummer"] for a in d25.treffer_liste] == ["B-26"]
d25.suche.setText("2699")
assert not d25.treffer_liste and not d25.uebernehmen() and "Kein offener Auftrag" in d25.fehler.text()
d25.suche.setText("gerüst")                                                           # der Kunde geht auch
assert [a["nummer"] for a in d25.treffer_liste] == ["A-2612"]
d25.suche.setText("a-2611")
assert d25.uebernehmen() and d25.auftrag["nummer"] == "A-2611" and d25.k_ok.isEnabled() and "Kramer" in d25.kopf.text()
assert not d25.speichern(weiter=True) and "über 0" in d25.fehler.text()               # noch keine Laufzeit
d25.ist.eingabe.setText("1:45")
d25.am.setDate(QDate(2026, 11, 16))
d25.um.setTime(QTime(14, 30))
assert d25.speichern(weiter=True) and d25.gemeldet == ["A-2611"] and d25.isHidden() is not None
a25 = s25.auftrag(nummer="A-2611")
assert (a25["status"], a25["ist_min"], a25["fertig_am"], a25["fertig_um"]) == (daten.FERTIG, 105, "2026-11-16", "14:30")
assert d25.auftrag is None and d25.suche.text() == "" and d25.treffer.count() == 3 and "A-2611" in d25.erfolg.text()
# laufende Uhr: die Fertigmeldung hält sie an und schlägt die gelaufene Zeit vor
lauf25 = s25.auftrag(nummer="A-2612")["id"]
s25.starten(lauf25, datetime.datetime.now() - datetime.timedelta(minutes=50))
d25.uebernehmen("A-2612")
assert d25.auftrag["id"] == lauf25 and laufzeit.lesen(d25.ist.eingabe.text()) in (50, 51)
assert abs(d25.um.time().secsTo(QTime.currentTime())) < 120                          # wieder mit jetzt vorbelegt
d25.um.setTime(QTime(14, 30))
assert d25.speichern() and d25.result() == QDialog.Accepted and d25.gemeldet == ["A-2611", "A-2612"]
a25b = s25.auftrag(lauf25)
assert a25b["status"] == daten.FERTIG and a25b["start_am"] is None and a25b["fertig_um"] == "14:30"
f25.laden()
f25.filter.setCurrentIndex(1)
app.processEvents()
spalte25 = [f25.liste.horizontalHeaderItem(c).text() for c in range(f25.liste.columnCount())].index("Fertig am")
assert {f25.liste.item(r, spalte25).text() for r in range(f25.liste.rowCount())} == {
    "16.11.2026 14:30", "13.11.2026"}
# Uhrzeit in der Tagesansicht „tatsächlich“; wieder öffnen löscht sie
ist25 = [x for x in rechnung.tag_ist(s25, h20) if x["nummer"] == "A-2611"]
assert ist25 and ist25[0]["ende"] == datetime.datetime(2026, 11, 16, 14, 30)
s25.wieder_oeffnen(lauf25)
assert s25.auftrag(lauf25)["fertig_um"] is None and s25.auftrag(lauf25)["status"] == daten.OFFEN
try:
    s25.fertig_melden(lauf25, 50, h20, fertig_um="25:00")
    raise AssertionError("25:00 ist keine Uhrzeit")
except daten.Fehler:
    pass
# mit Auswahl in der Liste: der Auftrag ist schon eingetragen, die Suche bleibt für einen anderen
f25.filter.setCurrentIndex(0)
app.processEvents()
f25.waehlen(s25.auftrag(nummer="B-26")["id"])
d25c = f25.fertig_melden(zeigen=False)
assert d25c.auftrag["nummer"] == "B-26" and d25c.mit_suche and d25c.suche.text() == "B-26" and d25c.k_ok.isEnabled()
d25c.uebernehmen("A-2620")
assert d25c.auftrag["nummer"] == "A-2620"
d25c.reject()
# mehrteilig: die Zeile, die an der Reihe ist; Uhrzeit je Arbeitsgang, der Auftrag bekommt die letzte
g25 = s25.auftrag_speichern(dict(nummer="G-1", kunde="Ohm", gaenge=[dict(name="Lasern", platz="LT7", kalk_min=60),
                                                                    dict(name="Entgraten", platz="T03", kalk_min=30)]))
d25g = FertigDialog(s25, None, f25)
d25g.uebernehmen("G-1")
assert d25g.gang["name"] == "Lasern" and "Lasern" in d25g.windowTitle() and d25g.platz.text() == "LT7"
d25g.ist.eingabe.setText("55 min")
d25g.um.setTime(QTime(9, 15))
assert d25g.speichern(weiter=True)
d25g.uebernehmen("G-1")
assert d25g.gang["name"] == "Entgraten"
d25g.ist.eingabe.setText("20 min")
d25g.um.setTime(QTime(11, 40))
assert d25g.speichern()
fertig25 = s25.auftrag(g25)
assert fertig25["status"] == daten.FERTIG and [g["fertig_um"] for g in fertig25["gaenge"]] == ["09:15", "11:40"]
assert fertig25["fertig_um"] == "11:40"
# Werkstatt-Ansicht: wie bisher ohne Suche, mit Uhrzeit
d25w = FertigDialog(s25, s25.auftrag(nummer="B-26"), f25)
assert not d25w.mit_suche and d25w.suche.isHidden() and d25w.k_weiter.isHidden() and d25w.um.time().isValid()
d25w.reject()
ok("R25 Fertig melden: Suche nach Auftragsnummer oder Kunde, Enter übernimmt, „und nächster“; Uhrzeit wird gespeichert")

# ---------------------------------------------------------------- R6 unabhängig von der Kalkulation
code = ("import sys; sys.path.insert(0, r'%s'); import rl_auslastung.fenster, rl_auslastung.__main__; "
        "print(','.join(sorted(m for m in sys.modules if m.startswith('rohrlaser'))))" % (HIER.parent / "programm"))
geladen = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.strip()
assert geladen == ("rohrlaser,rohrlaser.auslastung_grafik,rohrlaser.datenspeicher,rohrlaser.db_verbindung,"
                   "rohrlaser.design,rohrlaser.einlastung,rohrlaser.feiertage,rohrlaser.marke,rohrlaser.netzschutz,rohrlaser.stil,"
                   "rohrlaser.update,rohrlaser.wochen"), geladen
spec = (HIER.parent / "programm" / "auslastung.spec").read_text(encoding="utf-8")
assert "rohrlaser.netzschutz" in spec and "rohrlaser.update_verteilen" in spec and "update_netz" not in spec
ok("R6 das Programm lädt aus der Kalkulation nur Rechenkern, Feiertage, Design, Grafik, das Update (nur .rlupdate) "
   "und die Datenbankschicht; Netzschutz und Update-Datei im Paket")

# ---------------------------------------------------------------- R18 Mausrad ändert keine Werte (1.9)
from PySide6.QtCore import QPoint, QPointF  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtWidgets import QComboBox, QSpinBox  # noqa: E402
from rohrlaser import mausrad  # noqa: E402

assert "mausrad.einrichten(app)" in (HIER.parent / "programm" / "rl_auslastung" / "__main__.py").read_text("utf-8")
assert '"rohrlaser.mausrad"' in (HIER.parent / "programm" / "auslastung.spec").read_text("utf-8")
filter18 = mausrad.einrichten(app)


def rad18(feld):
    feld.show()
    feld.setFocus()
    app.processEvents()
    e = QWheelEvent(QPointF(5, 5), QPointF(feld.mapToGlobal(QPoint(5, 5))), QPoint(0, 0), QPoint(0, -120),
                    Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    app.sendEvent(feld, e)
    app.processEvents()


spin18, wahl18 = QSpinBox(), QComboBox()
spin18.setRange(0, 50)
spin18.setValue(20)
wahl18.addItems(["LT7", "T03", "T11"])
rad18(spin18)
rad18(wahl18)
assert spin18.value() == 20 and wahl18.currentIndex() == 0
f18 = Hauptfenster(daten.Daten(Path(tempfile.mkdtemp()) / "r.db"), heute=datetime.date(2026, 11, 11),
                   platz=Path(tempfile.mkdtemp()))
f18.show()
f18.reiter.setCurrentIndex(1)
app.processEvents()
wochen18 = f18.wochen.value()
rad18(f18.wochen)
rad18(f18.t_farbe)
assert f18.wochen.value() == wochen18 and f18.t_farbe.currentIndex() == 0
f18.close()
f18.db.schliessen()
app.removeEventFilter(filter18)
ok("R18 das Mausrad ändert keine Werte in Zahlenfeldern, Datumsfeldern und Auswahllisten")

# ---------------------------------------------------------------- R13 Online-Update (Version 1.7)
import base64  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from rl_auslastung import PROGRAMM_ID as RLA_NAME  # noqa: E402
from rl_auslastung import VERSION as RLA_VERSION  # noqa: E402
from rl_auslastung import aktualisierung as AK  # noqa: E402
from rl_auslastung import aktualisierung_fenster as AKF  # noqa: E402
from rohrlaser import update as kalk_update  # noqa: E402

u = Path(tempfile.mkdtemp())
privat = Ed25519PrivateKey.generate()
schl = {"T1": base64.b64encode(privat.public_key().public_bytes(
    serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()}
neu_prog, ziel13, inst = u / "neu", u / "online", u / "installiert"
(neu_prog / "_internal").mkdir(parents=True)
(neu_prog / "Rohrlaser-Auslastung.exe").write_bytes(b"exe neu" * 1000)
(neu_prog / "_internal" / "a.bin").write_bytes(b"a neu")
(neu_prog / "_internal" / "gleich.bin").write_bytes(b"gleich")
(neu_prog / "_internal" / "gross.bin").write_bytes(os.urandom((1 << 20) + 5))
liste13 = AK.erstellen(neu_prog, ziel13, 2, "Testtext", "")
assert (liste13["programm"], liste13["version"], liste13["stand"]) == (RLA_NAME, RLA_VERSION, 2)
roh13 = (ziel13 / "Update.json").read_bytes()
assert json.loads(roh13)["programm"] == RLA_NAME and json.loads(roh13)["aenderung"] == "Testtext"
(ziel13 / "Update.json.sig").write_text(json.dumps(AK.signieren(roh13, privat, "T1")), encoding="ascii")
on13 = AK.online_liste(ziel13 / "Update.json", schluessel=schl)
assert on13["stand"] == 2 and on13.roh == roh13 and on13.signatur
ok("R13 Dateiliste mit Namen und Version des Programms, signiert, wird angenommen")


def abgelehnt(**k):
    try:
        AK.online_liste(ziel13 / "Update.json", **k)
    except AK.UpdateFehler as e13:
        return str(e13)
    return ""


sig_gut = (ziel13 / "Update.json.sig").read_bytes()
# eine Signatur, wie sie die Kalkulation für ihre eigene Dateiliste macht (ohne den Zusatz dieses Programms), gilt nicht
(ziel13 / "Update.json.sig").write_text(json.dumps(kalk_update.signatur_erstellen(roh13, privat, "T1")))
assert "nicht gültig signiert" in abgelehnt(schluessel=schl)
(ziel13 / "Update.json.sig").write_bytes(sig_gut)
try:                                            # und umgekehrt nimmt die Kalkulation die Liste dieses Programms nicht
    kalk_update.signatur_pruefen(roh13, sig_gut, schl)
    raise AssertionError("Kalkulation nimmt die Signatur des Programms Auslastung an")
except kalk_update.UpdateFehler:
    pass
assert "nicht gültig signiert" in abgelehnt()                       # fremder Schlüssel (nicht U1)
assert "kein Update-Schlüssel" in abgelehnt(schluessel={})          # ohne Schlüssel nie unsigniert
(ziel13 / "Update.json").write_bytes(roh13.replace(b'"stand": 2', b'"stand": 9'))
assert "nicht gültig signiert" in abgelehnt(schluessel=schl)        # nachträglich geändert
fremd13 = json.dumps(dict(liste13, programm="Rohrlaser Angebotskalkulation")).encode()
(ziel13 / "Update.json").write_bytes(fremd13)
(ziel13 / "Update.json.sig").write_text(json.dumps(AK.signieren(fremd13, privat, "T1")))
assert "gehört nicht zu" in abgelehnt(schluessel=schl)              # Liste eines anderen Programms
(ziel13 / "Update.json").write_bytes(roh13)
(ziel13 / "Update.json.sig").unlink()
assert abgelehnt(schluessel=schl)                                   # Signatur fehlt
(ziel13 / "Update.json.sig").write_bytes(sig_gut)
ok("R13 abgelehnt: Signatur der Kalkulation, fremder Schlüssel, geänderte Liste, fremdes Programm, fehlende Signatur")
# nur aus der Update-Datei (.rlupdate), nie aus dem Internet; Komponente muss „auslastung“ sein (01.12.2026)
from rohrlaser import update_verteilen as UV13  # noqa: E402
assert liste13["komponente"] == "auslastung" and liste13["produkt"] == "rohrlaser" and liste13["update_id"]
datei13 = UV13.datei_erstellen(ziel13, u / AK.DATEINAME)
l13d, pfad13 = AK.datei_liste(datei13, u / "arbeit13", schluessel=schl)
assert l13d["stand"] == 2 and Path(pfad13).name == "Update.json" and not list((u / "arbeit13").glob("p-*.zip"))
for url13 in ("https://github.com/patrickbrundiers-dev/Rohrlaser-Updates/releases/download/auslastung-dateien/Update.json",
              "http://intern/Update.json"):
    try:
        AK.online_liste(url13, schluessel=schl)
        raise AssertionError("Adresse angenommen")
    except AK.UpdateFehler as e13:
        assert "Internetadressen" in str(e13), e13
os.environ["RLA_UPDATE_QUELLE"] = "https://example.invalid/Update.json"
assert AK.quelle() is None
del os.environ["RLA_UPDATE_QUELLE"]
assert not hasattr(AK, "ADRESSE") and not hasattr(AK, "TAG")
kalk13 = json.dumps(dict(liste13, komponente="kalkulation")).encode()
(ziel13 / "Update.json").write_bytes(kalk13)
(ziel13 / "Update.json.sig").write_text(json.dumps(AK.signieren(kalk13, privat, "T1")))
assert "nicht für" in abgelehnt(schluessel=schl)                     # Update der Kalkulation passt nicht
(ziel13 / "Update.json").write_bytes(roh13)
(ziel13 / "Update.json.sig").write_bytes(sig_gut)
ok("R13 nur Update-Datei: .rlupdate gelesen (Pakete erst beim Einspielen), Adressen und RLA_UPDATE_QUELLE mit "
   "Adresse abgelehnt, Komponente der Kalkulation abgelehnt")

# installierter alter Stand: eine Datei anders, eine veraltet, eigene Dateien (Daten, Auslastung.ini) daneben
shutil.copytree(neu_prog, inst)
(inst / "_internal" / "a.bin").write_bytes(b"a alt")
(inst / "Rohrlaser-Auslastung.exe").write_bytes(b"exe alt")
(inst / "_internal" / "veraltet.bin").write_bytes(b"weg")
alt13 = dict(liste13, stand=1, version="1.6.0")
alt13["dateien"] = dict(liste13["dateien"], **{"_internal/veraltet.bin": dict(sha256="0" * 64, groesse=3,
                                                                              paket="p-" + "0" * 40 + ".zip")})
(inst / "Update.json").write_text(json.dumps(alt13), encoding="utf-8")
(inst / "Auslastung.ini").write_text("werkstatt = 1\n", encoding="utf-8")
(inst / "Daten").mkdir()
(inst / "Daten" / "eigene.txt").write_text("bleibt", encoding="utf-8")
db13 = daten.Daten(inst / "Daten" / "Auslastung.db")
db13.auftrag_speichern(dict(nummer="U-1", maschine="LT7", kalk_min=60))
f13 = Hauptfenster(db13, heute=datetime.date(2026, 11, 11), platz=u, programmordner=inst)
gefragt = []
f13.updater.adresse = ziel13 / "Update.json"
f13.updater.fragen = lambda on, lok: gefragt.append((on["stand"], lok["stand"])) or False
assert f13.updater.moeglich() and "1.6.0 (Stand 1" in f13.update_stand.text()
assert f13.updater.gefunden(on13, None) is False and gefragt == [(2, 1)] and f13.updater.ausstehend is None
assert (inst / "_internal" / "a.bin").read_bytes() == b"a alt"                  # „Später“: nichts geändert
alt_gleich = AK.online_liste(ziel13 / "Update.json", schluessel=schl)
alt_gleich["stand"] = 1
assert f13.updater.gefunden(alt_gleich, None, still=True) is False and len(gefragt) == 1    # nicht neuer: keine Frage
ok("R13 neuer Stand wird gemeldet, „Später“ ändert nichts, gleicher Stand fragt nicht")

f13.updater.fragen = lambda on, lok: True
assert f13.updater.gefunden(on13, None) is True and f13.updater.ausstehend
aus13 = f13.updater.ausstehend
assert sorted(aus13["plan"]["neu"]) == ["Rohrlaser-Auslastung.exe", "_internal/a.bin"]      # nur Geändertes
assert aus13["plan"]["weg"] == ["_internal/veraltet.bin"]
assert (inst / "_internal" / "a.bin").read_bytes() == b"a alt"                  # vor dem Beenden noch nichts getauscht
assert list((inst / "Daten" / "Sicherung").glob("*vor_update*"))                # Datenbank vorher gesichert
db13.schliessen()
gestartet = []
assert AKF.nach_beenden(inst, aus13, starten=lambda exe, arg: gestartet.append(arg), fragen=lambda g: False) == "ok"
assert gestartet == [["--nach-update", "ok"]]
for rel13, d13 in liste13["dateien"].items():
    assert kalk_update.pruefsumme(inst / rel13) == d13["sha256"], rel13
assert not (inst / "_internal" / "veraltet.bin").exists()
assert (inst / "Update.json").read_bytes() == roh13 and (inst / "Update.json.sig").read_bytes() == sig_gut
assert (inst / "Auslastung.ini").read_text(encoding="utf-8") == "werkstatt = 1\n"
assert (inst / "Daten" / "eigene.txt").read_text(encoding="utf-8") == "bleibt"
db13 = daten.Daten(inst / "Daten" / "Auslastung.db")
assert [a["nummer"] for a in db13.auftraege()] == ["U-1"]
db13.schliessen()
AK.beim_start(inst)
assert not (inst / "_update").exists() and AK.lokale_liste(inst)["stand"] == 2
assert not AK.neuer(on13, AK.lokale_liste(inst))
ok("R13 Update lädt nur Geändertes, sichert die Datenbank, tauscht nach dem Beenden aus; Daten und Auslastung.ini bleiben")

# Fehler beim Austauschen: alles bleibt, wie es war, und die bisherige Version startet wieder
(inst / "_internal" / "a.bin").write_bytes(b"a alt")
(inst / "Update.json").write_text(json.dumps(dict(alt13, dateien=liste13["dateien"])), encoding="utf-8")
aus13b = AK.laden(inst, on13, AK.lokale_liste(inst), ziel13 / "Update.json")
assert aus13b["plan"]["neu"] == ["_internal/a.bin"]
shutil.rmtree(aus13b["neu_ordner"])
gestartet.clear()
assert AKF.nach_beenden(inst, aus13b, starten=lambda exe, arg: gestartet.append(arg), fragen=lambda g: False) == "fehler"
assert gestartet == [["--nach-update", "fehler"]] and (inst / "_internal" / "a.bin").read_bytes() == b"a alt"
assert AK.lokale_liste(inst)["stand"] == 1
f13b = Hauptfenster(daten.Daten(u / "ohne.db"), heute=datetime.date(2026, 11, 11), platz=u)
assert not f13b.updater.moeglich() and RLA_VERSION in f13b.update_stand.text()
f13b.updater.suchen()                                                           # aus dem Quelltext: nur ein Hinweis
assert "nur für das Programm aus dem ZIP" in f13b.statusBar().currentMessage()
f13b.db.schliessen()
ok("R13 Fehler beim Austauschen stellt alles zurück; ohne Programmordner gibt es kein Update")
# ---------------------------------------------------------------- R27 Layout 2.1 (Plan L1-L7, Patrick 11.11.2026)
from PySide6.QtWidgets import QAbstractButton, QLabel, QScrollArea  # noqa: E402

t27 = Path(tempfile.mkdtemp())
db27 = daten.Daten(t27 / "a.db")
assert [m["name"] for m in db27.maschinen()] == ["LT7", "T03", "T11"]
for i27 in range(9):
    db27.auftrag_speichern(dict(nummer=f"L-{i27}", kunde=f"Kunde {i27}", maschine=("LT7", "T03", "T11")[i27 % 3],
                                kalk_min=600 + 60 * i27, liefertermin=HEUTE + datetime.timedelta(days=3 + i27)))
fertig27 = db27.auftrag_speichern(dict(nummer="L-F", maschine="LT7", kalk_min=300, liefertermin=HEUTE))
db27.fertig_melden(fertig27, 320, HEUTE - datetime.timedelta(days=1))


def abgeschnitten27(f):
    """Knöpfe der sichtbaren Seite, die nicht ganz zu sehen oder zusammengedrückt sind."""
    schlecht = []
    for k in f.reiter.currentWidget().findChildren(QAbstractButton):
        if not k.isVisibleTo(f) or not k.text():
            continue
        rahmen, w = None, k.parentWidget()        # in einem rollbaren Bereich zählt nur die Breite
        while w is not None and rahmen is None:
            rahmen, w = (w if isinstance(w, QScrollArea) else None), w.parentWidget()
        if rahmen is not None:
            x = k.mapTo(rahmen.viewport(), k.rect().topLeft()).x()
            weg = x < 0 or x + k.width() > rahmen.viewport().width() + 1
        else:
            weg = k.visibleRegion().boundingRect().width() < k.width() - 1
        if weg or k.width() < k.minimumSizeHint().width() - 2:
            schlecht.append(k.text())
    return schlecht


f27 = Hauptfenster(db27, heute=HEUTE, platz=t27)
for groesse27 in ((1366, 728), (1920, 1000)):
    f27.resize(*groesse27)
    f27.show()
    for i in range(f27.reiter.count() - 1):                                        # Hilfe hat nur Text
        f27.reiter.setCurrentIndex(i)
        app.processEvents()
        assert not abgeschnitten27(f27), (groesse27, f27.reiter.tabText(i), abgeschnitten27(f27))
# L1: Wochenbalken kompakt, ausblendbar und gemerkt; L2: Liste rechts ausblendbar und gemerkt
f27.resize(1366, 728)
f27.reiter.setCurrentIndex(1)
app.processEvents()
assert f27.balken.ZEILE == F.BALKEN_ZEILE < 122 and f27.k_balken.isChecked() and f27.k_liste.isChecked()
assert f27.tafel_rahmen.mapTo(f27, f27.tafel_rahmen.rect().topLeft()).y() + f27.tafel.KOPF + 2 * f27.tafel.ZEILE \
    < f27.height() - 30                                                           # die dritte Maschine beginnt sichtbar
f27.k_balken.click()
f27.k_liste.click()
app.processEvents()
assert not f27.balken.isVisible() and not f27.rechts.isVisible()
assert ort.ini_lesen(t27).get("wochenbalken") == "0" and ort.ini_lesen(t27).get("liste_rechts") == "0"
f27b = Hauptfenster(db27, heute=HEUTE, platz=t27)
assert not f27b.k_balken.isChecked() and not f27b.k_liste.isChecked()
f27b.k_balken.click()
f27b.k_liste.click()
assert ort.ini_lesen(t27).get("wochenbalken") is None and ort.ini_lesen(t27).get("liste_rechts") is None
f27b.close()
# L4: Rechenweg im Tooltip, im Bild nur das Terminrisiko
assert "nacheinander" in f27.info.toolTip() and "nacheinander" not in f27.info.text()
# L5: ohne Stopps keine leere Tabelle der Unterbrechungen
f27.reiter.setCurrentIndex(2)
app.processEvents()
assert not f27.si_rechts.isVisible() and "kein Stopp" in f27.si_stopps_info.text()
# L6: klare Kacheln; L7: Einstellungen in Unterreitern, ungenutzte Spalten aus
assert "fertigen" in f27.kz_kacheln["treue"][0].parentWidget().findChildren(QLabel)[0].text()
f27.reiter.setCurrentIndex(F.EINSTELLUNGEN)
app.processEvents()
assert [f27.e_reiter.tabText(i) for i in range(f27.e_reiter.count())] == [t for t, _g in F.EINSTELLUNG_REITER]
assert f27.e_maschinen.isColumnHidden(6) and f27.e_maschinen.isColumnHidden(7)
db27.maschine_speichern("T03", 8, alt="T03", ruest=20)
f27.einstellungen_zeigen()
assert not f27.e_maschinen.isColumnHidden(6) and f27.e_maschinen.isColumnHidden(7)
# N4 (Plan 2.2): neuer Auftrag zeigt gleich, wann er frühestens fertig wäre; Ändern zeigt es nicht
d27 = F.AuftragDialog(db27)
assert "Laufzeit" in d27.frueh.text() and not d27.k_frueh.isVisibleTo(d27)
d27.maschine.setCurrentText("T03")
d27.kalk.eingabe.setText("10 h")
d27.frueh_zeigen()
auskunft27 = {x["maschine"]: x for x in rechnung.auskunft(db27, 600, HEUTE)}
assert d27.frueh.text().startswith("<b>T03: fertig") and d27.k_frueh.isVisibleTo(d27)
d27.maschine.setCurrentText("LT7")
assert d27.frueh.text().startswith("<b>LT7: fertig")
d27.k_frueh.click()
x27 = next(x for x in d27.frueh_liste if x["maschine"] == "LT7")
assert d27.mit_termin.isChecked() and d27.termin.date().toPython() == x27["lieferbar"]
d27.kalk.eingabe.setText("")
d27.frueh_zeigen()
assert "Laufzeit" in d27.frueh.text() and not d27.k_frueh.isVisibleTo(d27)
d27.reject()
d27b = F.AuftragDialog(db27, db27.auftrag(nummer="L-1"))
assert d27b.form.indexOf(d27b.frueh) < 0 and not d27b.frueh.text()
d27b.reject()
# N3 (Plan 2.2): Erfahrungswert je Maschine aus Soll und Ist, erst ab 5 fertigen Aufträgen, nur mit Schalter
assert daten.SCHEMA >= 12 and rechnung.erfahrung(db27, HEUTE) == {}
for i27 in range(4):
    j27 = db27.auftrag_speichern(dict(nummer=f"E-{i27}", maschine="T11", kalk_min=100))
    db27.fertig_melden(j27, 120, HEUTE - datetime.timedelta(days=10 + i27))
assert "T11" not in rechnung.erfahrung(db27, HEUTE, alle=True)                          # erst 4 Aufträge
j27 = db27.auftrag_speichern(dict(nummer="E-4", maschine="T11", kalk_min=100))
db27.fertig_melden(j27, 120, HEUTE - datetime.timedelta(days=400))                       # zu alt
assert "T11" not in rechnung.erfahrung(db27, HEUTE, alle=True)
db27.fertig_melden(db27.auftrag_speichern(dict(nummer="E-5", maschine="T11", kalk_min=100)), 120, HEUTE)
assert rechnung.erfahrung(db27, HEUTE, alle=True)["T11"] == (1.2, 5) and rechnung.erfahrung(db27, HEUTE) == {}
vorher27 = {a["nummer"]: a["h"] for a in rechnung.einlasten(db27, HEUTE)[1]["auftraege"]}
db27.maschine_speichern("T11", 8, alt="T11", erfahrung=True)
assert db27.maschinen()[2]["erfahrung"] == 1 and rechnung.erfahrung(db27, HEUTE) == {"T11": (1.2, 5)}
nachher27 = {a["nummer"]: a["h"] for a in rechnung.einlasten(db27, HEUTE)[1]["auftraege"]}
assert abs(nachher27["L-2"] - vorher27["L-2"] * 1.2) < 0.02 and nachher27["L-0"] == vorher27["L-0"]   # T11 / LT7
db27.maschine_speichern("T11", 8, alt="T11", erfahrung=False)
assert {a["nummer"]: a["h"] for a in rechnung.einlasten(db27, HEUTE)[1]["auftraege"]} == vorher27
f27.close()
ok("R27 Layout 2.1: bei 1366 und 1920 Pixel kein Knopf abgeschnitten; Wochenbalken kompakt, Balken und Liste "
   "ausblendbar und gemerkt; Rechenweg im Tooltip; Soll und Ist ohne leere Tabelle; Einstellungen in Unterreitern; "
   "neuer Auftrag zeigt den frühesten Termin; Erfahrungswert je Maschine")
# R28 (Plan 2.2 N1/N2): Excel-Datei (.xlsx) lesen, Strg+V aus Excel, Excel-Liste automatisch abgleichen
import time as _time28  # noqa: E402
import zipfile as _zip28  # noqa: E402

from PySide6.QtGui import QKeySequence  # noqa: E402


def _xlsx28(pfad, zeilen):
    """Kleine Excel-Datei wie aus Excel: Texte geteilt, Datum (Format 14) und Dauer [h]:mm (eigenes Format)."""
    geteilt, xml = [], []
    for r, zeile in enumerate(zeilen, 1):
        zellen = []
        for c, wert in enumerate(zeile):
            ref = f"{chr(65 + c)}{r}"
            if isinstance(wert, tuple):              # (Zahl, Stil)
                zellen.append(f'<c r="{ref}" s="{wert[1]}"><v>{wert[0]}</v></c>')
            else:
                geteilt.append(wert)
                zellen.append(f'<c r="{ref}" t="s"><v>{len(geteilt) - 1}</v></c>')
        xml.append(f'<row r="{r}">{"".join(zellen)}</row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    with _zip28.ZipFile(pfad, "w") as z:
        z.writestr("xl/sharedStrings.xml", f'<sst {ns}>' + "".join(f"<si><t>{t}</t></si>" for t in geteilt) + "</sst>")
        z.writestr("xl/styles.xml", f'<styleSheet {ns}><numFmts><numFmt numFmtId="170" formatCode="[h]:mm"/></numFmts>'
                   '<cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="170"/></cellXfs></styleSheet>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData>{"".join(xml)}</sheetData></worksheet>')


t28 = Path(tempfile.mkdtemp())
db28 = daten.Daten(t28 / "a.db")
assert "LT7" in [m["name"] for m in db28.maschinen()]
termin28 = (HEUTE + datetime.timedelta(days=20) - datetime.date(1899, 12, 30)).days
x28 = t28 / "Liste.xlsx"
_xlsx28(x28, [["Auftrag", "Kunde", "Maschine", "Laufzeit", "Liefertermin"],
              ["X-1", "Müller", "LT7", (2.5 / 24, 2), (termin28, 1)],
              ["X-2", "Meier", "LT7", "1:30", (termin28, 1)]])
z28 = austausch.xlsx_zeilen(x28)
assert z28[1] == ["X-1", "Müller", "LT7", "2:30", (HEUTE + datetime.timedelta(days=20)).strftime("%d.%m.%Y")], z28
e28 = austausch.lesen(db28, x28)
assert [a["nummer"] for a in e28["neu"]] == ["X-1", "X-2"] and not e28["fehler"], e28
assert e28["neu"][0]["kalk_min"] == 150
kaputt28 = t28 / "kaputt.xlsx"
kaputt28.write_text("keine Excel-Datei")
try:
    austausch.lesen(db28, kaputt28)
    raise AssertionError("kaputte Datei muss OSError geben")
except OSError:
    pass
f28 = Hauptfenster(db28, heute=HEUTE, platz=t28)
# Strg+V: Zeilen aus Excel kommen mit Tabulator
f28.einfuegen("Auftrag\tMaschine\tLaufzeit\nV-1\tLT7\t3:00\n", fragen=False)
assert any(a["nummer"] == "V-1" and a["kalk_min"] == 180 for a in db28.auftraege()), db28.auftraege()
assert f28.a_einfuegen.shortcut() == QKeySequence(QKeySequence.Paste)
# N2: ohne Datei kein Abgleich, mit Datei sofort, unverändert kein zweites Mal, geändert wieder
assert f28.abgleichen() is None and f28.abgleich_zeile.text() == ""
f28.abgleich_datei_waehlen(str(x28))
assert db28.einstellung("abgleich_datei") == str(x28) and f28.e_abgleich.text() == str(x28)
nummern28 = {a["nummer"] for a in db28.auftraege()}
assert {"X-1", "X-2", "V-1"} <= nummern28, nummern28
assert f28.abgleich_zeile.text().startswith("Excel-Abgleich") and "2 neu" in f28.abgleich_zeile.text()
assert f28.abgleichen() is None                                   # Datei nicht neu gespeichert
_xlsx28(x28, [["Auftrag", "Kunde", "Maschine", "Laufzeit"],
              ["X-1", "Müller", "LT7", "4:00"], ["X-3", "Schulz", "LT7", "0:45"]])
os.utime(x28, (_time28.time() + 5, _time28.time() + 5))
text28 = f28.abgleichen()
assert "1 neu" in text28 and "1 geändert" in text28, text28
a28 = {a["nummer"]: a for a in db28.auftraege()}
assert a28["X-1"]["kalk_min"] == 240 and "X-3" in a28 and "X-2" in a28    # was fehlt, bleibt
assert list((t28 / "Sicherung").glob("*vor-Abgleich*"))
x28.unlink()
assert "nicht gefunden" in f28.abgleichen()
f28.close()
db28.schliessen()
ok("R28 Excel 2.2: .xlsx mit Datum und Dauer lesen, Strg+V aus Excel, Excel-Liste automatisch abgleichen (nur bei "
   "neuer Speicherung, Fehlendes bleibt, Hinweis unten)")
# R29 (Plan 2.3 M1–M3, E5): Material und Rüsten, Material da ab, Teillieferungen, Werkstatt abschaltbar
t29 = Path(tempfile.mkdtemp())
db29 = daten.Daten(t29 / "a.db")
assert not db29.funktion("material") and not db29.funktion("material_ab")          # neu: Vorgabe aus
assert db29.funktion("teillieferungen") and db29.funktion("werkstatt")
f29 = Hauptfenster(db29, heute=HEUTE, platz=t29)
assert f29.k_werkstatt.isVisibleTo(f29) and not f29.a_ziele[rechnung.ZIEL_RUESTEN].isVisible()
d29 = f29.neu(zeigen=False)
assert not d29.form.isRowVisible(d29.werkstoff) and not d29.form.isRowVisible(d29.zeile_r)
assert d29.form.isRowVisible(d29.mit_teilen) and d29.form.isRowVisible(d29.kalk)
d29.close()
# Wer Rüstzeit einträgt, hat die Funktion an (ohne Einstellung)
db29.maschine_speichern("LT7", 8, alt="LT7", ruest=60)
assert db29.funktion("material")
r29 = db29.auftrag_speichern(dict(nummer="R-1", maschine="LT7", kalk_min=120, material="S235"))
t29_ab = HEUTE + datetime.timedelta(days=10)
m29 = db29.auftrag_speichern(dict(nummer="M-1", maschine="LT7", kalk_min=60, material_ab=t29_ab))
assert db29.funktion("material_ab") and db29.wartet_auf_material(db29.auftrag(m29), HEUTE) == t29_ab
w29 = db29.auftrag_speichern(dict(nummer="W-1", maschine="LT7", kalk_min=240,
                                  lieferungen=[dict(termin=(HEUTE + datetime.timedelta(days=20)).strftime("%d.%m.%Y"),
                                                    menge="10"),
                                               dict(termin=(HEUTE + datetime.timedelta(days=30)).strftime("%d.%m.%Y"),
                                                    menge="10")]))


def _h29():
    return {a["nummer"]: round(a["h"], 2) for a in rechnung.einlasten(db29, HEUTE)[1]["auftraege"]}


h29 = _h29()
assert h29["R-1"] == 3.0 and "W-1 · Lieferung 1/2" in h29, h29                      # 2 h + 1 h Rüsten
# M1 aus: ohne Rüstzeit gerechnet, Felder weg, Daten bleiben
f29.funktion_schalten("material", False)
assert db29.einstellung("funktion_material") == "0" and not db29.funktion("material")
assert _h29()["R-1"] == 2.0
assert db29.auftrag(r29)["material"] == "S235" and db29.maschinen()[0]["ruest_min"] == 60
assert not f29.a_ziele[rechnung.ZIEL_RUESTEN].isVisible()
assert f29.e_maschinen.isColumnHidden(6) and not f29.e_funktionen["material"].isChecked()
d29 = f29.neu(zeigen=False)
assert not d29.form.isRowVisible(d29.werkstoff)
d29.close()
f29.funktion_schalten("material", True)
assert _h29()["R-1"] == 3.0 and f29.a_ziele[rechnung.ZIEL_RUESTEN].isVisible()
# M2 aus: wartet nicht mehr auf Material, Legende ohne Schraffur; Einlesen übergeht die Spalte
f29.funktion_schalten("material_ab", False)
assert db29.wartet_auf_material(db29.auftrag(m29), HEUTE) is None
assert "schraffiert" not in f29.t_titel.toolTip() and db29.auftrag(m29)["material_ab"] == t29_ab.isoformat()
e29 = austausch.lesen(db29, zeilen=[["Auftrag", "Maschine", "Laufzeit", "Material da ab"],
                                    ["M-2", "LT7", "1:00", t29_ab.strftime("%d.%m.%Y")]])
assert "material_ab" not in e29["neu"][0], e29["neu"]
# Teillieferungen aus: eine Zeile mit dem ganzen Auftrag
f29.funktion_schalten("teillieferungen", False)
assert "W-1" in _h29() and not any("Lieferung" in n for n in _h29())
assert len(db29.auftrag(w29)["lieferungen"]) == 2
# Werkstatt-Ansicht aus, Arbeitsgänge über denselben Schalter
f29.funktion_schalten("werkstatt", False)
assert not f29.k_werkstatt.isVisibleTo(f29)
f29.einstellungen_zeigen()
f29.e_funktionen["arbeitsgaenge"].setChecked(True)
assert db29.mit_gaengen() and f29.e_gaenge.isChecked()
f29.close()
db29.schliessen()
ok("R29 Funktionen 2.3: Material und Rüsten, Material da ab, Teillieferungen, Werkstatt-Ansicht abschaltbar; "
   "Vorgabe aus nur ohne eingetragene Werte; Rechnung ohne Rüstzeit; Daten bleiben")
# R30 (Plan 2.3 E4): Schnelleingabe in einer Zeile
t30 = Path(tempfile.mkdtemp())
db30 = daten.Daten(t30 / "a.db")
s30 = austausch.schnell_lesen(db30, "A-2701 lt7 3:30 25.11. Schulz Metall", HEUTE)
assert s30 == dict(nummer="A-2701", kunde="Schulz Metall", maschine="LT7", kalk_min=210,
                   liefertermin=datetime.date(HEUTE.year if datetime.date(HEUTE.year, 11, 25) >= HEUTE
                                              else HEUTE.year + 1, 11, 25)), s30
s30 = austausch.schnell_lesen(db30, "T11 1 h 30 min B-7 3.2.2027", HEUTE)
assert (s30["nummer"], s30["maschine"], s30["kalk_min"], s30["liefertermin"], s30["kunde"]) == \
    ("B-7", "T11", 90, datetime.date(2027, 2, 3), "")
assert austausch.schnell_lesen(db30, "C-1 LT7 1,5h", HEUTE)["kalk_min"] == 90
for falsch30, fehlt30 in (("A-1 3:30", "Maschine"), ("LT7 3:30", "Auftragsnummer"), ("A-1 LT7", "Laufzeit")):
    try:
        austausch.schnell_lesen(db30, falsch30, HEUTE)
        raise AssertionError(falsch30)
    except daten.Fehler as e:
        assert fehlt30 in str(e), (falsch30, e)
f30 = Hauptfenster(db30, heute=HEUTE, platz=t30)
f30.schnell.setText("Q-1 LT7 2:00 Becker")
f30.schnell.returnPressed.emit()
q30 = db30.auftrag(nummer="Q-1")
assert q30 and q30["kalk_min"] == 120 and q30["kunde"] == "Becker" and f30.schnell.text() == ""
assert "Q-1 angelegt" in f30.statusBar().currentMessage()
assert f30.schnell_anlegen("Q-1 LT7 1:00") is None and "gibt es schon" in f30.statusBar().currentMessage()
assert f30.schnell_anlegen("Q-2 LT7") is None and "Laufzeit" in f30.statusBar().currentMessage()
f30.close()
db30.schliessen()
ok("R30 Schnelleingabe 2.3: Nummer, Maschine, Laufzeit, Termin, Kunde in beliebiger Reihenfolge; Enter legt an; "
   "fehlende Angaben und doppelte Nummer werden gemeldet")
# R31 (Plan 2.4): Lizenz – die der Kalkulation gilt mit, eigene Lizenz „nur Auslastung“, ohne Lizenz nur ansehen
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from rohrlaser import lizenz as L31  # noqa: E402

from rl_auslastung import lizenzen  # noqa: E402

p31 = Ed25519PrivateKey.generate()
S31 = {"KT": L31.oeffentlich_text(p31)}
R31 = "RL-AAAA-BBBB-CCCC-DDDD"


def _lizenz31(art="benutzer", bis=HEUTE + datetime.timedelta(days=120), rechner=(R31,), **mehr):
    inhalt = dict(lizenz_id=f"L-31-{art}", art=art, inhaber="Halle", firma="Muster", gueltig_ab=None,
                  gueltig_bis=bis.isoformat() if bis else None, rechner=list(rechner), schluessel_id="KT",
                  funktionen=["alle"], test=art == "test", **mehr)
    return dict(format=L31.FORMAT, inhalt=inhalt, signatur=L31.signieren(inhalt, p31))


eigene31 = _lizenz31(lizenzen.ART)
assert lizenzen.ermitteln(eigene31, HEUTE, R31, S31, durchsetzung=True).stufe == "gueltig"
assert L31.ermitteln(eigene31, HEUTE, R31, S31, durchsetzung=True).stufe == "lesemodus"     # Kalkulation: nein
assert lizenzen.ermitteln(_lizenz31(), HEUTE, R31, S31, durchsetzung=True).stufe == "gueltig"
falsch31 = json.loads(json.dumps(eigene31))
falsch31["inhalt"]["gueltig_bis"] = "2099-12-31"
assert "Signatur" in lizenzen.ermitteln(falsch31, HEUTE, R31, S31, durchsetzung=True).grund
assert "Rechner-ID" in lizenzen.ermitteln(eigene31, HEUTE, "RL-XXXX", S31, durchsetzung=True).grund
alt31 = lizenzen.ermitteln(_lizenz31(lizenzen.ART, bis=HEUTE - datetime.timedelta(days=30)), HEUTE, R31, S31,
                           durchsetzung=True)
assert alt31.stufe == "lesemodus" and "abgelaufen" in alt31.grund
assert lizenzen.ermitteln(_lizenz31(lizenzen.ART, bis=HEUTE + datetime.timedelta(days=5)), HEUTE, R31, S31,
                          durchsetzung=True).stufe == "bald"
# Fenster: ohne Lizenz nur ansehen, nach dem Laden voller Zugriff
t31 = Path(tempfile.mkdtemp())
db31 = daten.Daten(t31 / "a.db")
st31 = lizenzen.Stelle(t31 / "platz", schluessel=S31, rechner=R31, durchsetzung=True, kalkulation=None)
f31 = Hauptfenster(db31, heute=HEUTE, platz=t31, lizenz=st31)
assert db31.nur_ansehen and db31.rolle() == daten.LESEN and not f31.k_neu.isEnabled()
assert f31.lizenz_zeile.isVisibleTo(f31) and "Nur ansehen" in f31.lizenz_zeile.text()
assert f31.schnell_anlegen("A-1 LT7 1:00") is None and not db31.auftraege()
for kaputt31 in (falsch31, _lizenz31(lizenzen.ART, rechner=("RL-XXXX",))):
    try:
        st31.laden(json.dumps(kaputt31))
        raise AssertionError("ungültige Lizenz geladen")
    except L31.LizenzFehler:
        pass
st31.laden(json.dumps(eigene31), HEUTE)
f31.lizenz_anwenden()
assert not db31.nur_ansehen and f31.k_neu.isEnabled() and not f31.lizenz_zeile.isVisibleTo(f31)
assert "Lizenz nur Auslastung" in st31.text() and (t31 / "platz" / "Lizenz" / "aktiv.lizenz").is_file()
d31 = f31.lizenz_zeigen(zeigen=False)
d31.close()
f31.close()
# Lizenz einer installierten Kalkulation auf demselben Rechner gilt mit
k31 = t31 / "kalk"
k31.mkdir()
(k31 / "aktiv.lizenz").write_text(json.dumps(_lizenz31()), encoding="utf-8")
stk31 = lizenzen.Stelle(t31 / "platz2", schluessel=S31, rechner=R31, durchsetzung=True, kalkulation=k31)
assert stk31.pruefen(HEUTE).stufe == "gueltig" and stk31.quelle == "kalkulation"
assert "Lizenz der Kalkulation" in stk31.text()
db31.schliessen()
ok("R31 Lizenz 2.4: Lizenz der Kalkulation gilt mit, eigene Lizenz nur Auslastung (die Kalkulation lehnt sie ab), "
   "Signatur, Rechner, Ablauf; ohne Lizenz nur ansehen, nach dem Laden voller Zugriff")
# R32 (Plan 2.3 E2): Monatsplan wie in der Excel-Plantafel
t32 = Path(tempfile.mkdtemp())
db32 = daten.Daten(t32 / "a.db")
for n32, m32, min32 in (("M-1", "LT7", 300), ("M-2", "LT7", 600), ("M-3", "T11", 90)):
    db32.auftrag_speichern(dict(nummer=n32, maschine=m32, kalk_min=min32, kunde="Kunde " + n32,
                                liefertermin=(HEUTE + datetime.timedelta(days=20)).isoformat()))
aus32, ein32 = rechnung.einlasten(db32, HEUTE)
mo32 = rechnung.monat(ein32, 2026, 11)
assert len(mo32["tage"]) == 30 and mo32["tage"][0] == D(2026, 11, 1) and "LT7" in mo32["maschinen"]
for (m32, d32), liste32 in mo32["zellen"].items():               # nie mehr als die Kapazität des Tages
    assert mo32["last"][(m32, d32)] <= mo32["kap"][(m32, d32)] + 1e-6, (m32, d32)
    assert d32 >= HEUTE and sum(z["minuten"] for z in liste32) == round(mo32["last"][(m32, d32)] * 60)
lt7_32 = sum(z["minuten"] for (m32, _d), liste32 in mo32["zellen"].items() if m32 == "LT7" for z in liste32)
assert lt7_32 == 900, lt7_32                                      # 5 h + 10 h, über mehrere Tage verteilt
assert len({d32 for (m32, d32) in mo32["zellen"] if m32 == "LT7"}) >= 2 and mo32["summe"]["LT7"][0] == 15.0
assert not any(d32 < HEUTE for (_m, d32) in mo32["zellen"]) and mo32["kap"][("LT7", D(2026, 11, 14))] == 0.0
assert rechnung.monat(ein32, 2027, 2)["tage"][-1] == D(2027, 2, 28) and not rechnung.monat(ein32, 2027, 2)["zellen"]
f32 = Hauptfenster(db32, heute=HEUTE, platz=t32)
f32.resize(1366, 768)
f32.show()
f32.reiter.setCurrentIndex(1)
f32.laden()
f32.t_zoom["Monat"].click()
app.processEvents()
assert f32.monat_an and f32.monat_tafel.isVisible() and not f32.tafel_rahmen.isVisible()
assert "November 2026" in f32.monat_titel.text() and f32.monat_tafel.daten["zellen"]
assert f32.monat_zu_heute() > 0                                   # rollt bis zur Zeile von heute
assert any(i32 == db32.auftrag(nummer="M-1")["id"] for _r, i32, _t in f32.monat_tafel.flaechen)
f32.tafel_blaettern(1)
assert "Dezember 2026" in f32.monat_titel.text()
f32.tafel_blaettern(-1)
f32.tafel_blaettern(-1)
assert "Oktober 2026" in f32.monat_titel.text() and not f32.monat_tafel.daten["zellen"]
f32.tafel_blaettern(0)
assert "November 2026" in f32.monat_titel.text()
pdf32 = f32.monat_pdf(t32 / "monat.pdf", gross=True)
assert Path(pdf32).stat().st_size > 2000 and Path(pdf32).read_bytes()[:4] == b"%PDF"
f32.t_zoom["2 Wochen"].click()
assert not f32.monat_an and f32.tafel_rahmen.isVisible() and not f32.monat_tafel.isVisible()
assert f32.t_zoom["Monat"].width() < 120 and "Monatsplan wie in Excel" in f32.hilfe.toPlainText()
f32.close()
db32.schliessen()
ok("R32 Monatsplan 2.5: Tage x Maschinen mit Aufträgen und Zeit je Tag, Tagesauslastung nie über der Kapazität, "
   "Blättern nach Monat, Heute, PDF A3")
# R33 (Plan 2.6): Zusatzschritte mit Zeit aus der Anzahl, Fremdarbeit nur montags und mittwochs
from rl_auslastung import zusatz as Z  # noqa: E402
from PySide6.QtWidgets import QDialogButtonBox  # noqa: E402
from rl_auslastung.fenster import AuftragDialog  # noqa: E402

t33 = Path(tempfile.mkdtemp())
db33 = daten.Daten(t33 / "a.db")
R33 = db33.richtzeiten()
assert len(R33) == len(Z.STANDARD) and all(r["geschaetzt"] for r in R33) and db33.fremd_tage() == {0, 2}
assert not db33.funktion("zusatzschritte") and not austausch.zusatz_an(db33)   # neue Datenbank: aus
# Rechnung: Rüsten + Stückzahl × (Handling + Σ Anzahl × Zeit je Stück)
m33, tage33, weg33 = Z.zeit([dict(schritt="Gewinde schneiden", art="M8 bis M10", anzahl=4)], 50, R33)
assert (m33, tage33) == (94, 0) and "10 min Rüsten + 50 Teile" in weg33 and "Schätzwert" in weg33   # 600 + 50 × 100 s
m33, _t, _w = Z.zeit([dict(schritt="Schweißen", art="Heftpunkt", anzahl=3),
                      dict(schritt="Schweißen", art="Naht bis 20 cm", anzahl=2)], 50, R33)
assert m33 == 240, m33                                            # 15 min + 50 × (60 + 30 + 180 s)
assert Z.zeit([dict(schritt="Verzinken", art="", anzahl=1)], 50, R33)[:2] == (0, 5)
for falsch33 in ([], [dict(schritt="Gewinde schneiden", art="M99", anzahl=1)]):
    try:
        Z.zeit(falsch33, 10, R33)
        raise AssertionError(falsch33)
    except ValueError:
        pass
# Einschalten: Arbeitsgänge mit an, Arbeitsplätze Bearbeitung und Schweißen angelegt
assert db33.zusatz_einschalten(True) == ["Bearbeitung", "Schweißen"] and db33.mit_gaengen()
assert austausch.zusatz_an(db33) and db33.zusatz_einschalten(True) == []
# Schnelleingabe in einer Zeile
s33 = austausch.schnell_lesen(db33, "A-33 LT7 2:00 25.11. 50 Stk 4xM8 2xNiete verzinken Huber Metall", HEUTE)
assert (s33["nummer"], s33["kunde"], s33["kalk_min"], s33["stueckzahl"]) == ("A-33", "Huber Metall", 120, 50)
assert [(g["name"], g["platz"], g["kalk_min"], g["tage"]) for g in s33["gaenge"]] == [
    ("LT7", "LT7", 120, 0), ("Gewinde schneiden", "Bearbeitung", 94, 0), ("Nieten", "Bearbeitung", 31, 0),
    ("Verzinken", "", 0, 5)], s33["gaenge"]                       # Nieten: 5 min + 50 × (15 + 2 × 8 s)
a33 = db33.auftrag_speichern(s33)
a = db33.auftrag(a33)
assert a["stueckzahl"] == 50 and a["gaenge"][1]["zusatz"] == [dict(schritt="Gewinde schneiden", art="M8 bis M10",
                                                                     anzahl=4.0)]
_aus33, ein33 = rechnung.einlasten(db33, HEUTE)
je33 = {x["gang_name"]: x for x in ein33["auftraege"]}
vz33 = je33["Verzinken"]
assert vz33["start"].weekday() in (0, 2) and vz33["fertig"].weekday() in (0, 2) and vz33["stuecke"] == []
assert vz33["start"] > max(t for t, _v, _b in je33["Nieten"]["stuecke"])   # erst am Tag nach dem Nieten abholen
assert (vz33["start"], vz33["fertig"]) == (D(2026, 11, 16), D(2026, 11, 23)), (vz33["start"], vz33["fertig"])
mo33 = rechnung.monat(ein33, 2026, 11)
assert all(mo33["last"][k] <= mo33["kap"][k] + 1e-6 for k in mo33["zellen"])   # kein Platz über seiner Kapazität
db33.einstellung_setzen("fremd_tage", "")                          # jeder Tag: zurück 5 Arbeitstage später
_aus33, ein33 = rechnung.einlasten(db33, HEUTE)
vz33 = {x["gang_name"]: x for x in ein33["auftraege"]}["Verzinken"]
assert (vz33["start"], vz33["fertig"]) == (D(2026, 11, 11), D(2026, 11, 18)), (vz33["start"], vz33["fertig"])
db33.einstellung_setzen("fremd_tage", "0,2")
try:
    austausch.schnell_lesen(db33, "A-34 LT7 1:00 0xM8", HEUTE)
    raise AssertionError("0xM8")
except daten.Fehler:
    pass
# Excel: Spalten Stückzahl und Zusatzschritte für neue Aufträge
e33 = austausch.lesen(db33, zeilen=[["Auftragsnummer", "Maschine", "Laufzeit", "Stückzahl", "Zusatzschritte"],
                                    ["X-1", "LT7", "1:00", "20", "2xM12, pulvern"],
                                    ["X-2", "LT7", "1:00", "5", "3xFlansch"],
                                    ["X-3", "LT7", "0:30", "", ""]])
assert [(g["name"], g["kalk_min"], g["tage"]) for g in e33["neu"][0]["gaenge"]] == [
    ("LT7", 60, 0), ("Gewinde schneiden", 40, 0), ("Pulverbeschichten", 0, 5)], e33["neu"][0]["gaenge"]
assert e33["neu"][0]["stueckzahl"] == 20 and "gaenge" not in e33["neu"][1] and len(e33["neu"]) == 2
assert len(e33["fehler"]) == 1 and "Flansch" in e33["fehler"][0] and not e33["spalten_fremd"]
# Lernen: drei Fertigmeldungen mit nur Gewinde M8 -> Vorschlag, erst mit ✓ übernommen
for n33 in range(3):
    g33 = [dict(name="LT7", platz="LT7", kalk_min=30),
           dict(name="Gewinde schneiden", platz="Bearbeitung", kalk_min=17,
                zusatz=[dict(schritt="Gewinde schneiden", art="M8 bis M10", anzahl=2)])]
    i33 = db33.auftrag_speichern(dict(nummer=f"L-{n33}", maschine="LT7", stueckzahl=10, gaenge=g33))
    for g in db33.auftrag(i33)["gaenge"]:
        db33.fertig_melden(i33, 30 if g["platz"] == "LT7" else 23, HEUTE, gang_id=g["id"])
v33 = db33.zusatz_vorschlaege()
assert [(v["art"], v["je_s"], v["gemessen_s"], v["anzahl"]) for v in v33] == [("M8 bis M10", 20.0, 29, 3)], v33
assert next(r for r in db33.richtzeiten() if r["art"] == "M8 bis M10")["je_s"] == 20.0   # noch nicht übernommen
# Fenster: Funktion, Einstellungen, Auftrag mit „+ Zusatzschritt …“
f33 = Hauptfenster(db33, heute=HEUTE, platz=t33)
f33.resize(1366, 768)
f33.show()
f33.reiter.setCurrentIndex(F.EINSTELLUNGEN)
f33.laden()
assert f33.e_funktionen["zusatzschritte"].isChecked() and not f33.g_zusatz.isHidden()
assert f33.e_richt.rowCount() == len(Z.STANDARD) and [k.isChecked() for k in f33.e_fremd_tage][:3] == [
    True, False, True]
assert len(f33.e_vorschlag_knoepfe) == 1
f33.e_vorschlag_knoepfe[0].click()
r33 = next(r for r in db33.richtzeiten() if r["art"] == "M8 bis M10")
assert (r33["je_s"], r33["geschaetzt"]) == (29.0, 0) and not db33.zusatz_vorschlaege()
zeile33 = next(i for i, r in enumerate(f33.e_richt_liste) if r["art"] == "M3 bis M6")
f33.e_richt.item(zeile33, 2).setText("18")                        # Zeit je Stück in der Tabelle ändern
app.processEvents()
r33 = next(r for r in db33.richtzeiten() if r["art"] == "M3 bis M6")
assert (r33["je_s"], r33["geschaetzt"]) == (18.0, 0)
f33.e_richt.item(zeile33, 2).setText("abc")                        # unlesbar: alter Wert bleibt
app.processEvents()
assert next(r for r in db33.richtzeiten() if r["art"] == "M3 bis M6")["je_s"] == 18.0
f33.e_fremd_tage[2].setChecked(False)
assert db33.fremd_tage() == {0}
f33.e_fremd_tage[2].setChecked(True)
assert "50 Stk" in f33.schnell.placeholderText()
dlg33 = AuftragDialog(db33, parent=f33)
assert dlg33.k_zusatz.isVisibleTo(dlg33) and dlg33.stueck.isVisibleTo(dlg33)
dlg33.nummer.setText("D-33")
dlg33.kalk.eingabe.setText("1:30")
dlg33.stueck.setValue(50)
z33 = dlg33.zusatz_neu(oeffnen=False)                             # Auftrag wird mehrteilig, Dialog für den Schritt
assert dlg33.mehr.isChecked() and dlg33.gaenge.zeilen[0]["platz"] == "LT7"
assert not z33.knoepfe.button(QDialogButtonBox.Ok).isEnabled()         # ohne Anzahl kein Übernehmen
z33.schritt.setCurrentText("Gewinde schneiden")
dict((r["art"], f) for r, f in z33.felder)["M8 bis M10"].setValue(4)
assert z33.knoepfe.button(QDialogButtonBox.Ok).isEnabled() and "2 Stunden 4 Minuten" in z33.ergebnis.text()
assert z33.platz.currentData() == "Bearbeitung"
assert dlg33.gaenge.zusatz_uebernehmen(z33.werte())
z33.schritt.setCurrentText("Verzinken")
assert z33.platz.currentData() == daten.FREMD and "Mo, Mi" in z33.ergebnis.text()
dlg33.gaenge.zusatz_uebernehmen(z33.werte())
w33 = dlg33.werte()
assert [(g["name"], g["kalk_min"], g["tage"]) for g in w33["gaenge"]] == [
    ("LT7", 90, 0), ("Gewinde schneiden", 124, 0), ("Verzinken", 0, 5)] and w33["stueckzahl"] == 50
dlg33.stueck.setValue(100)                                        # Stückzahl ändern: Zeit rechnet sich neu
assert dlg33.werte()["gaenge"][1]["kalk_min"] == 237                # 600 + 100 × (20 + 4 × 29 s, gelernt)
assert "Rüsten" in dlg33.gaenge.tabelle.item(1, 2).toolTip()
assert not dlg33.gaenge.tabelle.item(1, 2).flags() & Qt.ItemIsEditable
z33b = dlg33.gaenge.zusatz_bearbeiten(1, oeffnen=False)           # Ändern zeigt die gespeicherte Anzahl
assert dict((r["art"], f.value()) for r, f in z33b.felder)["M8 bis M10"] == 4
assert dlg33.speichern()
a = db33.auftrag(dlg33.auftrag["id"])
assert a["stueckzahl"] == 100 and [g["name"] for g in a["gaenge"]] == ["LT7", "Gewinde schneiden", "Verzinken"]
assert a["gaenge"][1]["kalk_min"] == 237 and a["gaenge"][1]["zusatz"][0]["anzahl"] == 4.0
# Ausschalten: Knöpfe weg, Daten bleiben
f33.funktion_schalten("zusatzschritte", False)
assert f33.g_zusatz.isHidden() and not austausch.zusatz_an(db33)
dlg33b = AuftragDialog(db33, parent=f33)
assert not dlg33b.k_zusatz.isVisibleTo(dlg33b)
dlg33c = AuftragDialog(db33, db33.auftrag(dlg33.auftrag["id"]), parent=f33)   # Auftrag mit Zusatzschritten: bleibt
assert dlg33c.mit_zusatz and dlg33c.stueck.value() == 100
assert db33.auftrag(dlg33.auftrag["id"])["gaenge"][1]["zusatz"]
assert "Zusatzschritte" in f33.hilfe.toPlainText()
for w in (dlg33, dlg33b, dlg33c, z33):
    w.deleteLater()
f33.close()
db33.schliessen()
ok("R33 Zusatzschritte 2.6: Zeit aus Anzahl und Richtzeiten, Schnelleingabe und Excel, Fremdarbeit Mo/Mi, Lernen mit "
   "Häkchen, Auftrag mit „+ Zusatzschritt …“, schaltbar, Daten bleiben")
# R34: Programmstart und Rundgang durch alle Reiter schreiben nichts in die Auslastung.ini (Online-Update-Prüfung
# im Workflow: eigene Dateien des Platzes bleiben bytegleich)
t34 = Path(tempfile.mkdtemp())
(t34 / "Auslastung.ini").write_text("tafel_zoom = 2 Wochen\n", encoding="utf-8")
db34 = daten.Daten(t34 / "a.db")
db34.auftrag_speichern(dict(nummer="I-1", maschine="LT7", kalk_min=90))
f34 = Hauptfenster(db34, heute=HEUTE, platz=t34)
f34.show()
for i34 in range(f34.reiter.count()):
    f34.reiter.setCurrentIndex(i34)
    app.processEvents()
f34.close()
db34.schliessen()
assert (t34 / "Auslastung.ini").read_text(encoding="utf-8") == "tafel_zoom = 2 Wochen\n"
ort.merken("tafel_zoom", "2 Wochen", t34)                          # gleicher Wert: Datei bleibt
assert (t34 / "Auslastung.ini").read_text(encoding="utf-8") == "tafel_zoom = 2 Wochen\n"
ort.merken("liste_rechts", "0", t34)
assert ort.ini_lesen(t34) == {"tafel_zoom": "2 Wochen", "liste_rechts": "0"}
ok("R34 Start und Rundgang lassen die Auslastung.ini unberührt; gleicher Wert schreibt nicht")

# ---------------------------------------------------------------- R35 Plan 2.7: V4 spätester Start, V10 Priorität,
# V3 Warnungen
from rl_auslastung import warnungen  # noqa: E402
t35 = Path(tempfile.mkdtemp())
db35 = daten.Daten(t35 / "a.db")
p1 = db35.auftrag_speichern(dict(nummer="P-1", kunde="Müller", maschine="LT7", kalk_min=960, liefertermin=D(2026, 11, 21)))
p2 = db35.auftrag_speichern(dict(nummer="P-2", kunde="Wichtig GmbH", maschine="LT7", kalk_min=480,
                                 liefertermin=D(2026, 11, 23)))
aus35, ein35 = rechnung.einlasten(db35, HEUTE)
assert ein35["plan"][p1]["start"] == HEUTE and ein35["plan"][p2]["start"] == D(2026, 11, 13)   # nach Termin
# V10: A-Kunde rückt 3 Tage vor (23.11. zählt wie 20.11., vor P-1 mit 21.11.); der Termin selbst bleibt
db35.prioritaet_setzen("wichtig gmbh", "A")
assert db35.prioritaet("Wichtig GmbH") == "A" and db35.prioritaet("Müller") == "B" and db35.kunden() == [
    "Müller", "Wichtig GmbH"]
aus35, ein35 = rechnung.einlasten(db35, HEUTE)
pl2 = ein35["plan"][p2]
assert pl2["start"] == HEUTE and ein35["plan"][p1]["start"] == D(2026, 11, 12)
db35.einstellung_setzen("prio_tage", "1")                          # nur 1 Tag: 22.11. bleibt hinter 21.11.
assert rechnung.einlasten(db35, HEUTE)[1]["plan"][p2]["start"] == D(2026, 11, 13)
db35.einstellung_setzen("prio_tage", "3")
db35.prioritaet_setzen("Müller", "C")
db35.prioritaet_setzen("Wichtig GmbH", "B")
assert db35.prioritaeten() == {"müller": "C"}
assert rechnung.einlasten(db35, HEUTE)[1]["plan"][p2]["start"] == HEUTE   # C-Kunde: 21.11. zählt wie 24.11.
db35.prioritaet_setzen("Müller", "B")
db35.prioritaet_setzen("Wichtig GmbH", "A")
# V4: Puffer 6 Arbeitstage (lieferbar Fr 13.11., Termin Mo 23.11.) -> spätester Start Do 19.11.
assert (pl2["lieferbar"], pl2["puffer"], pl2["spaetester_start"]) == (D(2026, 11, 13), 6, D(2026, 11, 19))
assert rechnung.verschoben(aus35, "LT7", D(2026, 11, 19), -6) == HEUTE
# Probe: so spät anfangen hält den Termin, einen Tag später nicht mehr
for ab35, risiko35 in ((D(2026, 11, 19), einlastung.KNAPP), (D(2026, 11, 20), einlastung.UEBER)):
    db35.auftrag_speichern(dict(db35.auftrag(p2), material_ab=ab35))
    assert rechnung.einlasten(db35, HEUTE)[1]["plan"][p2]["risiko"] == risiko35, ab35
db35.auftrag_speichern(dict(db35.auftrag(p2), material_ab=None))
# V3: Warnungen
p3 = db35.auftrag_speichern(dict(nummer="P-3", kunde="Alt", maschine="T03", kalk_min=600, liefertermin=D(2026, 11, 10)))
p5 = db35.auftrag_speichern(dict(nummer="P-5", maschine="T03", kalk_min=60, material_ab=D(2026, 11, 12)))
p4 = db35.auftrag_speichern(dict(nummer="P-4", maschine="T11", kalk_min=300))
db35.starten(p4, jetzt=datetime.datetime(2026, 11, 11, 7, 0))
db35.stoppen(p4, jetzt=datetime.datetime(2026, 11, 11, 8, 15), grund="Störung")
db35.einstellung_setzen("arbeitsgaenge", "1")
p6 = db35.auftrag_speichern(dict(nummer="P-6", kunde="Voss", gaenge=[dict(name="Laser", platz="LT7", kalk_min=30),
                                                                     dict(name="Verzinken", platz="Fremdarbeit", tage=3)]))
db35.fertig_melden(p6, 30, D(2026, 11, 2))
db35.starten(p6, jetzt=datetime.datetime(2026, 11, 2, 14, 0))       # weggegeben Mo 02.11., 3 AT = Do 05.11., Anlieferung Mo
db35.funktion_setzen("engpass", False)        # Engpass-Hinweise prüft R40 (seit 3.1)
aus35, ein35 = rechnung.einlasten(db35, HEUTE)
w35 = warnungen.liste(db35, aus35, ein35, HEUTE, datetime.datetime(2026, 11, 11, 9, 0))
arten = [(w["art"], w["auftrag_id"], w["stufe"]) for w in w35]
assert arten == [("stopp", p4, "rot"), ("termin", p3, "rot"), ("material", p5, "orange"), ("fremd", p6, "orange")], arten
assert "T11 steht seit 45 min (P-4, Grund: Störung)" == w35[0]["text"]
assert "Liefertermin 10.11.2026 ist überschritten" in w35[1]["text"]
assert "kommt am 12.11.2026" in w35[2]["text"] and "sollte am 09.11.2026 zurück sein" in w35[3]["text"]
assert len(warnungen.liste(db35, aus35, ein35, HEUTE, datetime.datetime(2026, 11, 11, 8, 30))) == 3   # erst 15 min
db35.einstellung_setzen("warn_material_tage", "0")
assert "material" not in [w["art"] for w in warnungen.liste(db35, aus35, ein35, HEUTE)]
db35.einstellung_setzen("warn_material_tage", "2")
# Fenster: Glocke, Zeile im Reiter Aufträge, Klick zeigt den Auftrag; Spalten Puffer, Spätester Start, Priorität
f35 = Hauptfenster(db35, heute=HEUTE, platz=t35)
f35.show()
app.processEvents()
assert f35.k_glocke.isVisible() and f35.k_glocke.text().endswith(str(len(f35.warn))) and len(f35.warn) >= 3
assert f35.warn_zeile.isVisible() and "Warnungen:" in f35.warn_zeile.text()
texte35 = [x.text() for x in f35.glocke_menue.actions()]
assert any("P-3" in t for t in texte35) and any("Windows-Hinweis" in t for t in texte35)
assert f35.warnung_oeffnen(p3) and f35.gewaehlt()["id"] == p3
kopf35 = [f35.liste.horizontalHeaderItem(c).text() for c in range(f35.liste.columnCount())]
c_p, c_s, c_k = kopf35.index("Puffer [AT]"), kopf35.index("Spätester Start"), kopf35.index("Priorität")
kz35 = f35.liste.horizontalHeader()
assert kz35.visualIndex(c_p) == kz35.visualIndex(kopf35.index("Terminrisiko")) + 1 == kz35.visualIndex(c_s) - 1
assert kz35.visualIndex(c_k) == kz35.visualIndex(1) + 1 and not f35.liste.isColumnHidden(c_k)
assert f35.waehlen(p2)
r35 = f35.liste.currentRow()
assert (f35.liste.item(r35, c_p).text(), f35.liste.item(r35, c_s).text(), f35.liste.item(r35, c_k).text()) == (
    "6", "19.11.2026", "A")
assert f35.liste.item(r35, 8).text() == ""                          # Spalte 8 bleibt „Tatsächliche Laufzeit“
# Einstellungen: Kunde auf C stellen, Grenzen ändern; Windows-Hinweis nur auf Wunsch (Platz-Einstellung)
f35.reiter.setCurrentIndex(f35.reiter.count() - 2)
app.processEvents()
f35.e_kunden_wahl["Müller"].setCurrentIndex(2)
assert db35.prioritaet("Müller") == "C"
f35.e_warn_stopp.setValue(90)
assert db35.zahl("warn_stopp_min") == 90 and "stopp" not in [w["art"] for w in f35.warn]
assert ort.ini_lesen(t35).get("windows_hinweis") is None and not f35._windows_hinweis(f35.warn)
db35.funktion_setzen("warnungen", False)
f35.laden()
assert not f35.k_glocke.isVisible() and not f35.warn_zeile.isVisible() and f35.warn == []
f35.close()
db35.schliessen()
ok("R35 Plan 2.7: spätester Start = Start + Puffer (Probe hält den Termin), Kundenpriorität A/B/C verschiebt die "
   "Reihenfolge, Warnungen für Termin, Material, Stillstand und Fremdarbeit mit Glocke und Zeile, schaltbar")
# ---------------------------------------------------------------- R36 N1 Mindest-Restzeit, N3 nicht umplanen
daten.VORGABEN["einfrieren_tage"] = "2"                            # ab hier die echte Vorgabe
db36 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
assert db36.zahl("einfrieren_tage") == 2 and db36.zahl("rest_prozent") == 15 and db36.zahl("rest_min") == 30
q1 = db36.auftrag_speichern(dict(nummer="Q-1", maschine="LT7", kalk_min=960, liefertermin=D(2026, 11, 16)))
q2 = db36.auftrag_speichern(dict(nummer="Q-2", maschine="LT7", kalk_min=960, liefertermin=D(2026, 11, 17)))
aus36, ein36 = rechnung.einlasten(db36, HEUTE)
assert [ein36["plan"][i]["start"] for i in (q1, q2)] == [HEUTE, D(2026, 11, 13)]
assert rechnung.eingefroren(aus36, ein36) == {q1}                    # beginnt heute oder morgen: bleibt
assert q2 in rechnung.ausweichen(aus36, ein36, 2)                    # Q-2 erst Freitag: darf ausweichen
opt36 = rechnung.optimieren(aus36, ein36, 2)
assert opt36 and all(x["id"] != q1 for x in opt36["schritte"]) and opt36["ein"]["plan"][q1]["start"] == HEUTE
db36.einstellung_setzen("einfrieren_tage", "3")                     # bis Freitag fest: nichts mehr vorzuschlagen
aus36, ein36 = rechnung.einlasten(db36, HEUTE)
assert rechnung.eingefroren(aus36, ein36) == {q1, q2}
assert not rechnung.ausweichen(aus36, ein36, 2) and rechnung.optimieren(aus36, ein36, 2) is None
db36.einstellung_setzen("einfrieren_tage", "0")
assert rechnung.eingefroren(*rechnung.einlasten(db36, HEUTE)) == set()
# N1: Q-3 kalkuliert 2 h, läuft seit 7 Uhr (9 Uhr = 2 h gelaufen): Restzeit bleibt 30 min statt 0
q3 = db36.auftrag_speichern(dict(nummer="Q-3", maschine="T11", kalk_min=120))
db36.starten(q3, jetzt=datetime.datetime(2026, 11, 11, 7, 0))
h36 = {a["id"]: a["h"] for a in rechnung.einlasten(db36, HEUTE)[1]["auftraege"]}
assert abs(h36[q3] - 0.5) < 1e-9, h36[q3]
db36.stoppen(q3, jetzt=datetime.datetime(2026, 11, 11, 9, 30))       # 2 h 30 min gelaufen, länger als kalkuliert
aus36, ein36 = rechnung.einlasten(db36, HEUTE)
assert abs({a["id"]: a["h"] for a in ein36["auftraege"]}[q3] - 0.5) < 1e-9
w36 = warnungen.liste(db36, aus36, ein36, HEUTE)
assert [w["text"] for w in w36 if w["art"] == "laenger"] == ["Q-3: läuft länger als kalkuliert (2 h 30 min von 2 h)"]
db36.einstellung_setzen("rest_prozent", "50")                        # 50 % von 2 h = 1 h
assert abs({a["id"]: a["h"] for a in rechnung.einlasten(db36, HEUTE)[1]["auftraege"]}[q3] - 1.0) < 1e-9
assert rechnung._rest(600, 100, 15, 30) == 500 and rechnung._rest(600, 0, 15, 30) == 600
assert rechnung._rest(20, 20, 15, 30) == 20                         # nie mehr als die Kalkulation
db36.schliessen()
ok("R36 N1 läuft ein Auftrag länger als kalkuliert, bleibt eine Mindest-Restzeit (15 %, mind. 30 min) und eine "
   "Warnung; N3 Optimieren und Ausweichmaschine lassen die nächsten 2 Arbeitstage unverändert")
# ---------------------------------------------------------------- R37 Plan 2.8: Schnittstelle zur Kalkulation
# Die Beispieldateien in docs/schnittstelle-beispiel/ sind der gemeinsame Prüfstand beider Programme.
BSP37 = HIER.parent / "docs" / "schnittstelle-beispiel"
ordner37 = Path(tempfile.mkdtemp())
db37 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
db37.einstellung_setzen("uebergabe_ordner", str(ordner37))
assert db37.zusatz_einschalten(True)
db37.einstellung_setzen("funktion_material_ab", "1")
for n37 in ("Auftrag-A-2701-20261111-143000.csv", "Rueckmeldung.csv"):
    (ordner37 / n37).write_bytes((BSP37 / n37).read_bytes())
assert [p.name for p in austausch.neue_dateien(db37)] == ["Auftrag-A-2701-20261111-143000.csv"]  # Rückmeldung nicht
e37 = austausch.lesen(db37, ordner37 / "Auftrag-A-2701-20261111-143000.csv")
assert len(e37["neu"]) == 1 and not e37["fehler"] and not e37["spalten_fremd"], e37
austausch.uebernehmen(db37, e37)
a37 = db37.auftrag(nummer="A-2701")
assert (a37["kunde"], a37["liefertermin"], a37["material_ab"], a37["stueckzahl"], a37["bemerkung"]) == (
    "Becker GmbH", "2026-11-27", "2026-11-18", 125, "Kundenauftrag 4711-22")
# Laser = Laserzeit + Rüstzeit aller Positionen (95 + 60 + 0 + 20 + 10); Zusatzarbeiten in Tabellenfolge, Fremd zuletzt
assert [(g["name"], g["platz"], g["kalk_min"], g["tage"]) for g in a37["gaenge"]] == [
    ("LT7", "LT7", 185, 0), ("Gewinde M8", "Bearbeitung", 95, 0), ("Schweißen", "Schweißen", 250, 0),
    ("Verzinken", daten.FREMD, 0, 5)]
assert austausch.lesen(db37, ordner37 / "Auftrag-A-2701-20261111-143000.csv")["gleich"] == 1   # gleiche Freigabe


def datei37(name, zeilen):
    kopf = ";".join(schnittstelle.SPALTEN)
    text = "\n".join([kopf] + [";".join(z.get(s, "") for s in schnittstelle.SPALTEN) for z in zeilen])
    (ordner37 / name).write_text(text, encoding="utf-8-sig")
    return ordner37 / name


K37 = {"Format": "2", "Auftragsnummer": "A-2701", "Maschine": "LT7", "Liefertermin": "04.12.2026"}
P37 = dict(K37, Art="Position", Pos="1", **{"Stückzahl": "50", "Laserzeit [min]": "100"})
G37 = dict(K37, Art="Zusatzarbeit", Pos="1", Arbeit="Gewinde M8", **{"Zeit [min]": "120"})
# Werkstatt hat auf T11 umgeplant und das Gewinde begonnen: neue Freigabe ändert Zeiten und Termin, nicht das
lt, gw = a37["gaenge"][0], a37["gaenge"][1]
db37.con.execute("UPDATE gaenge SET platz = 'T11' WHERE id = ?", (lt["id"],))
db37.con.execute("UPDATE gaenge SET gelaufen_min = 30 WHERE id = ?", (gw["id"],))
e37 = austausch.lesen(db37, datei37("Auftrag-A-2701-20261112-080000.csv", [dict(P37, Freigabe="2"),
                                                                           dict(G37, Freigabe="2")]))
assert len(e37["geaendert"]) == 1 and not e37["fehler"], austausch.zusammenfassung(e37)
austausch.uebernehmen(db37, e37)
a37 = db37.auftrag(nummer="A-2701")
assert [(g["name"], g["platz"], g["kalk_min"]) for g in a37["gaenge"]] == [
    ("LT7", "T11", 100), ("Gewinde M8", "Bearbeitung", 120)], a37["gaenge"]
assert a37["gaenge"][1]["gelaufen_min"] == 30 and a37["liefertermin"] == "2026-12-04"
assert a37["bemerkung"] == "Kundenauftrag 4711-22"                  # Bemerkung aus der Werkstatt bleibt
e37 = austausch.lesen(db37, datei37("Auftrag-A-2701-20261113-080000.csv", [dict(P37, Freigabe="1")]))
assert not e37["geaendert"] and "älter" in e37["uebersprungen"][0]   # ältere Freigabe wird übergangen
# Schweißbaugruppe ohne Laser (Laserzeit 0), Storno, Fehler
S37 = {"Format": "2", "Auftragsnummer": "A-2702", "Maschine": "LT7", "Freigabe": "1"}
e37 = austausch.lesen(db37, datei37("Auftrag-A-2702-20261111-150000.csv", [
    dict(S37, Art="Position", Pos="1", **{"Stückzahl": "10", "Laserzeit [min]": "0"}),
    dict(S37, Art="Zusatzarbeit", Pos="1", Arbeit="Schweißen", **{"Zeit [min]": "90"})]))
austausch.uebernehmen(db37, e37)
assert [(g["name"], g["kalk_min"]) for g in db37.auftrag(nummer="A-2702")["gaenge"]] == [("Schweißen", 90)]
(ordner37 / "Auftrag-A-2702-20261111-160500.csv").write_bytes((BSP37 / "Auftrag-A-2702-20261111-160500.csv")
                                                                .read_bytes())
e37 = austausch.lesen(db37, ordner37 / "Auftrag-A-2702-20261111-160500.csv")
assert [s["nummer"] for s in e37["storno"]] == ["A-2702"] and "storniert" in austausch.zusammenfassung(e37)
austausch.uebernehmen(db37, e37)
assert db37.auftrag(nummer="A-2702") is None and db37.im_papierkorb("A-2702")
e37 = austausch.lesen(db37, datei37("Auftrag-A-2701-20261114-080000.csv", [dict(K37, Art="Storno", Freigabe="3")]))
assert not e37["storno"] and "gelaufen" in e37["uebersprungen"][0]   # schon begonnen: bleibt, nur Meldung
e37 = austausch.lesen(db37, datei37("x.csv", [dict(P37, Freigabe="1", Auftragsnummer="A-9", **{"Laserzeit [min]": ""}),
                                              dict(P37, Format="3", Auftragsnummer="A-8")]))
assert len(e37["fehler"]) == 2 and "Laserzeit fehlt" in e37["fehler"][1] and "Format" in e37["fehler"][0], e37
# Rückmeldung: Ist-Zeiten, Kapazität 8 Wochen, frühester Fertig-Tag für 1, 4, 8, 16 h; nur einmal je Tag und Meldung
a1 = db37.auftrag_speichern(dict(nummer="A-2650", maschine="LT7", kalk_min=180))
db37.fertig_melden(a1, 204, D(2026, 11, 10))
assert schnittstelle.faellig(db37, HEUTE)
p37 = schnittstelle.rueckmeldung_schreiben(db37, heute=HEUTE, jetzt=datetime.datetime(2026, 11, 11, 18, 0))
r37 = list(csv.DictReader(io.StringIO(p37.read_text(encoding="utf-8-sig")), delimiter=";"))
assert tuple(r37[0]) == schnittstelle.RUECK_SPALTEN and not (ordner37 / "Rueckmeldung.tmp").exists()
z37 = next(z for z in r37 if z["Auftragsnummer"] == "A-2650")
assert (z37["Kalkuliert [min]"], z37["Tatsächlich [min]"], z37["Fertig am"], z37["Status"]) == (
    "180", "204", "10.11.2026", "fertig")
assert [z["Arbeitsgang"] for z in r37 if z["Auftragsnummer"] == "A-2701"] == ["", "Gewinde M8"]
assert all(z["Format"] == "2" and z["Stand"] == "11.11.2026 18:00" for z in r37)
kap37 = [z for z in r37 if z["Art"] == "Kapazität" and z["Maschine"] == "LT7"]
assert len(kap37) == 8 and kap37[0]["Montag"] == "09.11.2026" and kap37[0]["KW"] == "46"
assert sorted(int(z["Stunden"]) for z in r37 if z["Art"] == "Frühester" and z["Maschine"] == "LT7") == [1, 4, 8, 16]
assert not schnittstelle.faellig(db37, HEUTE) and schnittstelle.faellig(db37, HEUTE + datetime.timedelta(days=1))
db37.einstellung_setzen("funktion_rueckmeldung", "0")
assert not schnittstelle.faellig(db37, HEUTE + datetime.timedelta(days=1))
db37.schliessen()
ok("R37 Plan 2.8 Schnittstelle: Auftragsdatei Format 2 (Positionen, Zusatzarbeiten, Material da ab, Laserzeit 0, "
   "Storno, neuere Freigabe, Werkstatt-Daten bleiben), Rückmeldung mit Ist-Zeiten, Kapazität und frühestem Termin")
# ---------------------------------------------------------------- R38 Plan 2.9: Wartung im Kalender, Bediener
db38 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
db38.auftrag_speichern(dict(nummer="W-1", maschine="LT7", kalk_min=40 * 60, liefertermin=D(2026, 11, 30)))
T38 = (D(2026, 11, 12), D(2026, 11, 13), D(2026, 11, 16))
assert [rechnung.einlasten(db38, HEUTE)[1]["kapazitaet"][("LT7", d)] for d in T38] == [8.0, 8.0, 8.0]
db38.wartung_speichern(dict(maschine="LT7", name="Linse", art="einmal", datum="13.11.2026", dauer_h=3))
w38 = db38.wartung_speichern(dict(maschine="LT7", name="Filter", art="wochen", datum=D(2026, 11, 16), wochen=2,
                                  dauer_h=1))
db38.person_speichern(dict(name="Meier", maschinen=["LT7"], einrichter=True, abwesend="12.11.2026"))
assert "gibt es schon" in fehler(db38.person_speichern, dict(name="Meier"))
assert "kein Datum" in fehler(db38.person_speichern, dict(name="Kurz", abwesend="Urlaub"))
assert "Dauer" in fehler(db38.wartung_speichern, dict(maschine="LT7", datum="13.11.2026", dauer_h=0))
aus38, ein38 = rechnung.einlasten(db38, HEUTE)
# Meier fehlt am 12.: LT7 steht; Linse 3 h am 13.; Filter 1 h alle 2 Wochen ab 16.
assert [ein38["kapazitaet"][("LT7", d)] for d in T38] == [0.0, 5.0, 7.0]
assert ("LT7", D(2026, 11, 30)) in aus38["wartung"] and ("LT7", D(2026, 11, 23)) not in aus38["wartung"]
assert list(ein38["besetzt"]) == [("LT7", D(2026, 11, 12))] and ein38["besetzt"][("LT7", T38[0])]["fehlt"] == ["Meier"]
assert ein38["kapazitaet"][("T03", T38[0])] == 8.0                  # niemand eingetragen: rechnet wie bisher
t38 = [w["text"] for w in warnungen.liste(db38, aus38, ein38, HEUTE)]
assert "LT7: Wartung „Linse“ am 13.11.2026 (3 h)" in t38 and "LT7 am 12.11.2026: kein Bediener da (fehlt: Meier)" in t38
db38.wartung_erledigt(w38, D(2026, 11, 16))                        # Filter gemacht: nächster am 30.11.
aus38 = rechnung.einlasten(db38, HEUTE)[0]
assert ("LT7", D(2026, 11, 16)) not in aus38["wartung"] and ("LT7", D(2026, 11, 30)) in aus38["wartung"]
# Laufstunden: alle 10 h; 6 h gemeldet, dann 4 h Arbeitszeit ab heute -> fällig heute
a38 = db38.auftrag_speichern(dict(nummer="W-0", maschine="T03", kalk_min=360))
db38.fertig_melden(a38, 360, D(2026, 11, 10))
db38.wartung_speichern(dict(maschine="T03", name="Öl", art="stunden", datum=D(2026, 11, 1), stunden=10, dauer_h=1))
assert db38.laufstunden("T03", D(2026, 11, 1)) == 6.0
assert ("T03", HEUTE) in rechnung.einlasten(db38, HEUTE)[0]["wartung"]
db38.einstellung_setzen("funktion_wartung", "0")
db38.einstellung_setzen("funktion_bediener", "0")
assert rechnung.einlasten(db38, HEUTE)[1]["kapazitaet"][("LT7", T38[0])] == 8.0
db38.einstellung_setzen("funktion_wartung", "1")
db38.einstellung_setzen("funktion_bediener", "1")
f38 = F.Hauptfenster(db38, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
f38.resize(1366, 700)
f38.show()
f38.reiter.setCurrentIndex(1)
f38.laden()
assert f38.tafel._tag_hinweis("LT7", D(2026, 11, 13))[1] == "Wartung"
assert f38.tafel._tag_hinweis("LT7", T38[0])[1] == "Bediener" and f38.tafel._tag_hinweis("T03", T38[0]) is None
f38.tafel.grab()
f38.warnung_oeffnen(None)                                          # Klick auf Wartungs-Warnung: Einstellungen
assert f38.reiter.currentIndex() == F.EINSTELLUNGEN
assert f38.e_reiter.tabText(f38.e_reiter.currentIndex()) == "Wartung und Bediener"
assert f38.e_wartungen.rowCount() == 3 and f38.e_personen.rowCount() == 1
assert f38.person_bearbeiten(werte=dict(name="Schulz", maschinen=["LT7", "T11"], abwesend="12.11.2026-13.11.2026"))
assert f38.e_personen.rowCount() == 2
assert f38.wartung_bearbeiten(werte=dict(maschine="T11", name="Düse", art="einmal", datum=D(2026, 11, 18),
                                         dauer_h=2)) and f38.e_wartungen.rowCount() == 4
f38.close()
db38.schliessen()
ok("R38 Plan 2.9: Wartung (einmalig, alle X Wochen, alle X Laufstunden) nimmt Stunden weg und zeigt sich in der "
   "Plantafel, fehlende Bediener (Urlaub, krank) senken die Kapazität, beides mit Warnung; Einstellungen-Reiter")
# ---------------------------------------------------------------- R39 Plan 3.0: Maschinenverwaltung, Auslastungszahlen
db39 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
a39 = db39.auftrag_speichern(dict(nummer="M-1", maschine="LT7", kalk_min=1600, liefertermin=D(2026, 11, 13)))
alt39 = db39.auftrag_speichern(dict(nummer="M-0", maschine="LT7", kalk_min=300))
db39.fertig_melden(alt39, 240, D(2026, 11, 10))
assert "Leistung" in fehler(db39.maschine_speichern, "LT7", 8, True, alt="LT7", leistung=5)
assert "Arbeitstage" in fehler(db39.maschine_speichern, "LT7", 8, True, alt="LT7", arbeitstage=[])
db39.maschine_speichern("LT7", 8, True, alt="LT7", bezeichnung="Rohrlaser 2", typ="LT7 Fiber", leistung=80,
                        arbeitstage=[0, 1, 2, 3])
m39 = {m["name"]: m for m in db39.maschinen()}["LT7"]
assert (m39["bezeichnung"], m39["typ"], m39["leistung"], m39["arbeitstage"]) == ("Rohrlaser 2", "LT7 Fiber", 80, "0,1,2,3")
aus39, ein39 = rechnung.einlasten(db39, HEUTE)
p39 = next(a for a in ein39["auftraege"] if a["id"] == a39)
assert abs(p39["h"] - 2000 / 60) < 1e-6                              # 80 % Leistung: 1600 min dauern 2000 min
assert ein39["kapazitaet"][("LT7", D(2026, 11, 13))] == 0.0          # Freitag kein Arbeitstag
assert ein39["kapazitaet"][("LT7", D(2026, 11, 12))] == 8.0
assert rechnung.zeitraum("Diese Woche", HEUTE) == (D(2026, 11, 9), D(2026, 11, 15))
assert rechnung.zeitraum("Nächste Woche", HEUTE) == (D(2026, 11, 16), D(2026, 11, 22))
assert rechnung.zeitraum("Dieser Monat", HEUTE) == (D(2026, 11, 1), D(2026, 11, 30))
assert rechnung.zeitraum("Zeitraum wählen …", HEUTE, D(2026, 11, 20), D(2026, 11, 18)) == (D(2026, 11, 18),
                                                                                          D(2026, 11, 20))
z39 = rechnung.zahlen(db39, aus39, ein39, D(2026, 11, 9), D(2026, 11, 15), HEUTE)
l39 = next(z for z in z39["maschinen"] if z["maschine"] == "LT7")
# Mo, Di vorbei (16 h), Mi + Do je 8 h, Fr frei: 32 h verfügbar; 4 h gemeldet, 16 h geplant, Rest des zu späten
# Auftrags 2000/60 - 16 h ist Überlast
assert abs(l39["verfuegbar"] - 32) < 1e-6 and abs(l39["ist"] - 4) < 1e-6 and abs(l39["geplant"] - 16) < 1e-6
assert abs(l39["ueber"] - (2000 / 60 - 16)) < 1e-6 and l39["frei"] < 1e-6 and l39["stufe"] == "ueber"
assert abs(l39["prozent"] - 100 * (4 + 2000 / 60) / 32) < 1e-6
assert abs(rechnung.produktivitaet(db39, HEUTE) - 125) < 1e-6         # 300 min kalkuliert, 240 min gebraucht
assert rechnung.leistung_vorschlag(db39, HEUTE) == {}                 # erst ab 5 fertigen Aufträgen
db39.maschine_speichern("LT7", 8, True, alt="LT7", erfahrung=True)  # Erfahrungswert an: Leistung gilt nicht
assert "LT7" not in rechnung.zeitfaktor(db39, HEUTE)
db39.maschine_speichern("LT7", 8, True, alt="LT7", erfahrung=False)
f39 = Hauptfenster(db39, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
f39.resize(1366, 728)
f39.show()
f39.reiter.setCurrentIndex(1)
app.processEvents()
assert f39.kzl["auslastung"].text().startswith("Auslastung ") and f39.kzl["kritisch"].text() == "Kritisch 1"
assert f39.kzl["produktiv"].text() == "Produktivität 125 %" and f39.kzl["arbeit"].text() == "In Arbeit 0"
assert [k.text() for k in f39.kzl_m_knoepfe][:1] == [f"LT7 {l39['prozent']:.0f} %"]
assert all(k.geometry().right() <= f39.width() for k in list(f39.kzl.values()) + f39.kzl_m_knoepfe)
f39.kzl_zeitraum.setCurrentText("Zeitraum wählen …")
assert f39.kzl_von.isVisible() and f39.kzl_bis.isVisible()
f39.kzl_von.setDate(QDate(2026, 11, 16))
f39.kzl_bis.setDate(QDate(2026, 11, 20))
assert f39.kzl_letzt["von"] == D(2026, 11, 16) and f39.kzl_letzt["bis"] == D(2026, 11, 20)
f39.kzl_zeitraum.setCurrentText("Heute")
assert not f39.kzl_von.isVisible() and ort.ini_lesen(f39.platz).get("kz_zeitraum") == "Heute"
f39.liste_rechts(False)
f39.kzl["kritisch"].click()
assert f39.rechts.isVisible()
f39.kzl["offen"].click()
assert f39.reiter.currentIndex() == 0 and f39.filter.currentIndex() == 0
f39.reiter.setCurrentIndex(4)
f39.e_maschinen.selectRow([m["name"] for m in db39.maschinen()].index("LT7"))
assert f39.maschine_bearbeiten(werte=("LT7", 8, True, "", 0, True, [], D(2026, 11, 9), [], 0, 0, 0, False,
                                      "Rohrlaser 2", "LT7", 90, [0, 1, 2, 3, 4]))
r39 = [m["name"] for m in db39.maschinen()].index("LT7")
assert f39.e_maschinen.item(r39, 8).text() == "LT7, Rohrlaser 2" and f39.e_maschinen.item(r39, 9).text() == "90 %"
assert f39.e_maschinen.item(r39, 10).text() == "Mo Di Mi Do Fr" and not f39.e_maschinen.isColumnHidden(9)
f39.close()
db39.schliessen()
ok("R39 Plan 3.0: Maschine mit Bezeichnung, Typ, Leistung und Arbeitstagen; Auslastung als Zahlen (verfügbar, "
   "tatsächlich, geplant, frei, Überlast) je Zeitraum; Kennzahlen-Zeile mit Klick auf Aufträge und Terminrisiko")
# ---------------------------------------------------------------- R40 Plan 3.1: Engpässe mit Empfehlung, Wirkung beim Ziehen
db40 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
db40.einstellung_setzen("einfrieren_tage", "0")
db40.einstellung_setzen("vorlauf_tage", "0")
a40 = db40.auftrag_speichern(dict(nummer="E-1", kunde="Becker", maschine="LT7", kalk_min=16 * 60,
                                  liefertermin=D(2026, 11, 13)))
b40 = db40.auftrag_speichern(dict(nummer="E-2", kunde="Voss", maschine="LT7", kalk_min=16 * 60,
                                  liefertermin=D(2026, 11, 13)))
for m40 in ("LT7", "T11", "T03"):
    db40.maschine_speichern(m40, 8, True, alt=m40 if m40 in [m["name"] for m in db40.maschinen()] else None,
                            ausweich=m40 != "T03")
aus40, ein40 = rechnung.einlasten(db40, HEUTE)
e40 = rechnung.engpaesse(db40, aus40, ein40, HEUTE)
assert [(e["art"], e["maschine"], e["montag"]) for e in e40] == [("ueber", "LT7", D(2026, 11, 9))]
assert abs(e40[0]["prozent"] - 100 * 32 / 24) < 1e-6                # Mi bis Fr 24 h, gebraucht 32 h
v40 = rechnung.empfehlung(db40, aus40, ein40, e40[0], HEUTE)
assert [(s["nach"], s["von"]) for s in v40["schritte"]] == [("T11", "LT7")]
assert abs(v40["prozent"][1] - 100 * 16 / 24) < 1e-6 and v40["nachher"][0] == 0 and v40["vorher"][0] == 1
assert v40["text"] == (f"LT7 ist in KW 46 zu 133 % ausgelastet. {v40['schritte'][0]['nummer']} passt auf T11. LT7 "
                       "sinkt dann auf 67 %, T11 steigt auf 67 %, kein Termin wird schlechter.")
w40 = [w for w in warnungen.liste(db40, aus40, ein40, HEUTE) if w["art"] == "engpass"]
assert len(w40) == 1 and w40[0]["text"] == v40["text"] and w40[0]["stufe"] == warnungen.ROT
# ohne Ausweichmaschine: Hinweis, wie viele Stunden fehlen
db40.maschine_speichern("T11", 8, True, alt="T11", ausweich=False)
aus40b, ein40b = rechnung.einlasten(db40, HEUTE)
e40b = rechnung.engpaesse(db40, aus40b, ein40b, HEUTE)
assert rechnung.empfehlung(db40, aus40b, ein40b, e40b[0], HEUTE) is None
assert "Es fehlen etwa 8,0 h" in rechnung.engpass_text(e40b[0])
db40.maschine_speichern("T11", 8, True, alt="T11", ausweich=True)
# Wirkung beim Ziehen: E-2 ab heute auf T11
f40 = Hauptfenster(db40, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
f40.resize(1366, 728)
f40.show()
app.processEvents()
t40 = f40.zieh_wirkung(v40["schritte"][0]["id"], None, "T11", HEUTE)
assert "LT7 KW 46: 133 % → 67 %" in t40 and "T11 KW 46: 0 % → 67 %" in t40, t40
assert "besser: " in t40
assert f40.tafel.wirkung == f40.zieh_wirkung
# Klick auf die Warnung: Empfehlung übernehmen, rückgängig
w40 = next(w for w in f40.warn if w["art"] == "engpass")
assert f40.engpass_oeffnen(w40, uebernehmen=True)
assert {a["nummer"]: a["maschine"] for a in db40.auftraege()}[v40["schritte"][0]["nummer"]] == "T11"
assert "Empfehlung übernommen" in f40.zug_zeile.text() and "133 % → 67 %" in f40.zug_zeile.text()
assert not [w for w in f40.warn if w["art"] == "engpass"]
assert f40.verschieben_rueckgaengig()
assert {a["maschine"] for a in db40.auftraege()} == {"LT7"}
# ungleich: LT7 96 %, T11 leer
db40.auftrag_speichern(dict(id=b40, nummer="E-2", kunde="Voss", maschine="LT7", kalk_min=7 * 60,
                            liefertermin=D(2026, 11, 13)))
aus40, ein40 = rechnung.einlasten(db40, HEUTE)
e40 = rechnung.engpaesse(db40, aus40, ein40, HEUTE)
assert [(e["art"], e["maschine"], e["frei"][0]) for e in e40] == [("ungleich", "LT7", "T11")]
assert rechnung.empfehlung(db40, aus40, ein40, e40[0], HEUTE)["prozent"][1] <= 90
db40.einstellung_setzen("funktion_engpass", "0")
assert not [w for w in warnungen.liste(db40, aus40, ein40, HEUTE) if w["art"] == "engpass"]
f40.close()
db40.schliessen()
ok("R40 Plan 3.1: Engpass (über 100 % oder ungleich verteilt) mit ausgerechneter Empfehlung in der Glocke, "
   "Übernehmen und Rückgängig; Wirkung beim Ziehen in der Plantafel")
# ---------------------------------------------------------------- R41 Plan 3.2: Bündeln
assert daten.material_text("Rechteckrohr", 60, 40, 3, "S235") == "Rechteckrohr 60×40×3 S235"
assert daten.material_text("Rundrohr", 42.4, 0, 2, " 1.4301 ") == "Rundrohr 42,4×2 1.4301"
assert daten.material_text() == ""
db41 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
assert db_verbindung.schema_version(db41.con) == daten.SCHEMA >= 16
db41.einstellung_setzen("einfrieren_tage", "0")
db41.einstellung_setzen("vorlauf_tage", "0")
db41.maschine_speichern("LT7", 8, True, alt="LT7", ruest=30)
R41 = dict(profil="Rechteckrohr", mass_a="60", mass_b="40", wand="3", werkstoff="S235")
U41 = dict(profil="Rundrohr", mass_a="42,4", mass_b="", wand="2", werkstoff="1.4301")
i41 = {}
for n41, (abm41, tag41) in enumerate([(R41, 20), (U41, 20), (R41, 25), (U41, 25), (R41, 30)], start=1):
    i41[n41] = db41.auftrag_speichern(dict(nummer=f"B-{n41}", kunde="Kunz", maschine="LT7", kalk_min=180,
                                           liefertermin=D(2026, 11, tag41), **abm41))
a41 = db41.auftrag(i41[1])
assert (a41["material"], a41["durchmesser"], a41["profil"], a41["mass_a"], a41["wand"], a41["werkstoff"]) == (
    "Rechteckrohr 60×40×3 S235", 60, "Rechteckrohr", 60, 3, "S235")
assert db41.auftrag(i41[2])["material"] == "Rundrohr 42,4×2 1.4301"
db41.auftrag_speichern(dict(id=i41[2], nummer="B-2", kunde="Kunz", maschine="LT7", kalk_min=180,
                            liefertermin=D(2026, 11, 20), **dict(U41, wand="2,5"), material=""))
assert db41.auftrag(i41[2])["material"] == "Rundrohr 42,4×2,5 1.4301"
assert any("Wandstärke: 2,5 mm" in v["was"] for v in db41.verlauf(i41[2]))
db41.auftrag_speichern(dict(id=i41[2], nummer="B-2", kunde="Kunz", maschine="LT7", kalk_min=180,
                            liefertermin=D(2026, 11, 20), **U41, material=""))
aus41, ein41 = rechnung.einlasten(db41, HEUTE)
assert abs(ein41["ruest_h"] - 2.5) < 1e-9                       # fünfmal 30 min, kein Material zweimal hintereinander
b41 = rechnung.buendel(aus41, ein41, HEUTE)
assert [(v["material"], v["nummern"], v["gespart_min"]) for v in b41] == [
    ("Rechteckrohr 60×40×3 S235", ["B-1", "B-3", "B-5"], 90), ("Rundrohr 42,4×2 1.4301", ["B-2", "B-4"], 60)], b41
assert b41[0]["text"] == ("Rechteckrohr 60×40×3 S235 auf LT7: B-1, B-3, B-5 direkt hintereinander, spart etwa 90 min "
                          "Rüsten, kein Termin wird schlechter.")
assert all(x["schlechter"] <= 0 for v in b41 for x in v["aenderungen"])
# nur Aufträge, die heute beginnen (1 Arbeitstag): B-4 und B-5 beginnen erst morgen
assert [v["nummern"] for v in rechnung.buendel(aus41, ein41, HEUTE, tage=1)] == [["B-1", "B-3"]]
# Termin würde knapp: kein Bündel mit B-5, wenn B-2 sonst zu spät käme
db41.auftrag_speichern(dict(id=i41[2], nummer="B-2", kunde="Kunz", maschine="LT7", kalk_min=180,
                            liefertermin=D(2026, 11, 12), **U41))
aus41b, ein41b = rechnung.einlasten(db41, HEUTE)
for v41 in rechnung.buendel(aus41b, ein41b, HEUTE):
    assert all(x["schlechter"] <= 0 for x in v41["aenderungen"]) and "B-2" not in v41["nummern"][1:]
db41.auftrag_speichern(dict(id=i41[2], nummer="B-2", kunde="Kunz", maschine="LT7", kalk_min=180,
                            liefertermin=D(2026, 11, 20), **U41))
# Fenster: Liste Bündeln, Übernehmen, rückgängig
f41 = Hauptfenster(db41, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
f41.resize(1366, 728)
f41.show()
app.processEvents()
assert f41.a_buendeln.isVisible()
d41 = f41.buendeln(zeigen=False)
assert d41.tabelle.rowCount() == 2 and d41.tabelle.item(0, 2).text() == "B-1, B-3, B-5"
assert d41.tabelle.item(0, 3).text() == "90 min" and "2 Bündel" in d41.kopf.text()
assert d41.uebernehmen()
assert "Bündel übernommen" in f41.zug_zeile.text() and "Rüsten 2 h 30 min → 1 h" in f41.zug_zeile.text(), \
    f41.zug_zeile.text()
assert [a["nummer"] for a in rechnung.arbeitsliste(f41.ein, "LT7")][:3] == ["B-1", "B-3", "B-5"]
assert d41.tabelle.rowCount() == 0 and "Kein Bündel" in d41.kopf.text()   # B-2 und B-4 liegen jetzt auch zusammen
d41.close()
assert f41.verschieben_rueckgaengig()
assert abs(f41.ein["ruest_h"] - 2.5) < 1e-9
# Auftrag von Hand: Abmessung ergibt das Material
d41b = F.AuftragDialog(db41, None, f41)
d41b.ab_profil.setCurrentText("Quadratrohr")
for k41, w41 in (("mass_a", "40"), ("mass_b", "40"), ("wand", "2"), ("werkstoff", "S355")):
    d41b.ab_felder[k41].setText(w41)
assert d41b.werkstoff.text() == "Quadratrohr 40×40×2 S355" and d41b.durchmesser.text() == "40"
d41b.werkstoff.setText("eigener Text")
d41b.ab_felder["wand"].setText("3")
assert d41b.werkstoff.text() == "eigener Text"                      # von Hand geschrieben: bleibt
d41b.close()
db41.einstellung_setzen("funktion_material", "0")
f41.funktionen_anwenden()
assert not f41.a_buendeln.isVisible()
f41.close()
db41.schliessen()
# Format 2: Abmessung wird einzeln gespeichert
db41c = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
db41c.funktion_setzen("material", True)
ordner41 = Path(tempfile.mkdtemp())
K41 = {"Format": "2", "Auftragsnummer": "A-4100", "Maschine": "LT7", "Freigabe": "1", "Art": "Position",
       "Profilform": "Rechteckrohr", "Maß a [mm]": "60", "Maß b [mm]": "40", "Wand [mm]": "3", "Werkstoff": "S235",
       "Stückzahl": "10", "Laserzeit [min]": "60"}
(ordner41 / "Auftrag-A-4100.csv").write_text(
    ";".join(schnittstelle.SPALTEN) + "\n" + ";".join(K41.get(s, "") for s in schnittstelle.SPALTEN) + "\n" +
    ";".join(dict(K41, Pos="2").get(s, "") for s in schnittstelle.SPALTEN), encoding="utf-8-sig")
e41 = austausch.lesen(db41c, ordner41 / "Auftrag-A-4100.csv")
assert not e41["fehler"], e41
austausch.uebernehmen(db41c, e41)
a41 = db41c.auftrag(nummer="A-4100")
assert (a41["profil"], a41["mass_a"], a41["mass_b"], a41["wand"], a41["werkstoff"], a41["material"]) == (
    "Rechteckrohr", 60, 40, 3, "S235", "Rechteckrohr 60×40×3 S235"), dict(a41)
db41c.schliessen()
ok("R41 Plan 3.2: Abmessung je Auftrag (Profilform, Maße, Wand, Werkstoff) aus Format 2 und von Hand; Liste Bündeln "
   "mit gesparter Rüstzeit, nur ohne schlechteren Termin, Übernehmen und Rückgängig")
# ---------------------------------------------------------------- R42 Plan 3.3: Soll/Ist und Auswertungen
db42 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
assert db_verbindung.schema_version(db42.con) == daten.SCHEMA >= 17
i42 = [db42.auftrag_speichern(dict(nummer=f"S-{n}", kunde="Kunz", maschine=m, kalk_min=k,
                                   liefertermin=D(2026, 11, t)))
       for n, m, k, t in ((1, "LT7", 120, 4), (2, "LT7", 240, 9), (3, "T11", 60, 12), (4, "T11", 300, 20))]
db42.fertig_melden(i42[0], 150, D(2026, 11, 3), ruest_ist=30)     # Di KW 45, pünktlich
db42.fertig_melden(i42[1], 200, D(2026, 11, 10), ruest_ist="20")  # Di KW 46, länger als Termin? nein, 10.11. > 9.11.
db42.fertig_melden(i42[2], 60, D(2026, 11, 10))                   # ohne Rüstzeit
try:
    db42.fertig_melden(i42[3], 30, D(2026, 11, 10), ruest_ist=45)
    raise AssertionError("Rüsten länger als die Laufzeit")
except daten.Fehler as e42:
    assert "Rüstzeit" in str(e42)
assert db42.auftrag(i42[0])["ruest_ist"] == 30 and db42.auftrag(i42[2])["ruest_ist"] is None
assert any("davon Rüsten 30 min" in v["was"] for v in db42.verlauf(i42[0]))
db42.wieder_oeffnen(i42[0])
assert db42.auftrag(i42[0])["ruest_ist"] is None
db42.fertig_melden(i42[0], 150, D(2026, 11, 3), ruest_ist=30)
# Stopp mit Weiterlaufen am selben Tag: 45 min Stillstand auf T11
db42.starten(i42[3], jetzt=datetime.datetime(2026, 11, 10, 7, 0))
db42.stoppen(i42[3], jetzt=datetime.datetime(2026, 11, 10, 9, 0), grund="Störung")
db42.starten(i42[3], jetzt=datetime.datetime(2026, 11, 10, 9, 45))
aus42, ein42 = rechnung.einlasten(db42, HEUTE)
w42 = rechnung.auswertung(db42, aus42, D(2026, 11, 2), D(2026, 11, 10), "woche")
z42 = {(z["periode"], z["maschine"]): z for z in w42["zeilen"]}
lt45, lt46, t46 = z42[("KW 45/2026", "LT7")], z42[("KW 46/2026", "LT7")], z42[("KW 46/2026", "T11")]
assert (lt45["produktion_h"], lt45["ruest_h"], lt45["fertig"], lt45["puenktlich"]) == (2.5, 0.5, 1, 1)
assert lt45["kap_h"] == 5 * 8 and abs(lt45["auslastung"] - 100 * 2.5 / 40) < 1e-9 and lt45["produktivitaet"] == 80
assert (lt46["produktion_h"], lt46["treue"], lt46["kap_h"], lt46["durchlauf"]) == (200 / 60, 0, 16, None)   # Mo + Di, 10.11. nach dem 9.11.
assert (t46["stillstand_h"], t46["stopps"], t46["ruest_n"], t46["produktion_h"]) == (0.75, 1, 0, 1)
v42 = {z["maschine"]: z for z in w42["maschinen"]}
assert v42["LT7"]["fertig"] == 2 and abs(v42["LT7"]["ruest_h"] - 50 / 60) < 1e-9 and v42["LT7"]["treue"] == 50
assert w42["gesamt"]["fertig"] == 3 and abs(w42["gesamt"]["produktion_h"] - 410 / 60) < 1e-9
assert [z["periode"] for z in rechnung.auswertung(db42, aus42, D(2026, 11, 2), D(2026, 11, 10), "monat")["zeilen"]][
    :1] == ["11/2026"]
tag42 = rechnung.auswertung(db42, aus42, D(2026, 11, 2), D(2026, 11, 10), "tag")
assert {z["periode"] for z in tag42["zeilen"] if z["fertig"]} == {"03.11.2026", "10.11.2026"}
# Fenster: Reiter Kennzahlen, Auswertung, Excel
f42 = Hauptfenster(db42, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
f42.resize(1366, 728)
f42.show()
f42.reiter.setCurrentIndex(3)
f42.kz_zeitraum.setCurrentIndex(1)                     # letzte 30 Tage
f42.kz_unten.setCurrentIndex(1)
app.processEvents()
zeile42 = {f42.kz_vergleich.item(r, 0).text(): r for r in range(f42.kz_vergleich.rowCount())}
assert list(zeile42)[-1] == "Gesamt" and {"LT7", "T11"} <= set(zeile42)
assert f42.kz_vergleich.item(zeile42["LT7"], 8).text() == "2" and f42.kz_vergleich.item(zeile42["LT7"], 9).text() == "50 %"
assert f42.kz_vergleich.item(zeile42["T11"], 5).text() == "0,8"           # 45 min Stillstand
f42.kz_raster.setCurrentIndex(0)
assert f42.kz_perioden.horizontalHeaderItem(0).text() == "Tag" and f42.kz_perioden.rowCount() == 3
x42 = f42.kennzahlen_excel(str(Path(tempfile.mkdtemp()) / "k.xlsx"))
with zipfile.ZipFile(x42) as zip42:
    namen42 = zip42.namelist()
    mappe42 = zip42.read("xl/workbook.xml").decode("utf-8")
    blatt42 = zip42.read("xl/worksheets/sheet1.xml").decode("utf-8")
assert "xl/worksheets/sheet5.xml" in namen42 and 'name="Maschinenvergleich"' in mappe42 and 'name="Je Tag"' in mappe42
assert "<t>Produktion [h]</t>" in blatt42 and ">Gesamt<" in blatt42
d42 = F.FertigDialog(db42, db42.auftrag(i42[3]), f42)
assert d42.form.isRowVisible(d42.zeile_ruest) == db42.funktion("material")
d42.close()
f42.close()
db42.schliessen()
ok("R42 Plan 3.3: Ist-Rüstzeit bei der Fertigmeldung, Auswertung je Tag/Woche/Monat mit Produktion, Auslastung, "
   "Rüsten, Stillstand, Produktivität, Termintreue, Durchlauf; Maschinenvergleich; Excel-Export (.xlsx)")
# ---------------------------------------------------------------- R43 Plan 3.4: Mehrbenutzer, Protokoll, Tempo
import time  # noqa: E402
pfad43 = Path(tempfile.mkdtemp()) / "a.db"
db43 = daten.Daten(pfad43, wer="anna")
zwei43 = daten.Daten(pfad43, wer="bernd")                    # zweiter Arbeitsplatz auf derselben Datei
assert db_verbindung.schema_version(db43.con) == daten.SCHEMA >= 18
id43 = db43.auftrag_speichern(dict(nummer="K-1", kunde="Kunz", maschine="LT7", kalk_min=60,
                                   liefertermin=D(2026, 11, 20)))
stand43 = db43.auftrag_stand(id43)                                   # Anna öffnet den Auftrag
zwei43.auftrag_speichern(dict(zwei43.auftrag(id43), kalk_min=90, stand=zwei43.auftrag_stand(id43)))   # Bernd speichert
assert db43.auftrag_stand(id43) != stand43
try:
    db43.auftrag_speichern(dict(db43.auftrag(id43), kalk_min=75, stand=stand43))
    raise AssertionError("Konflikt nicht erkannt")
except daten.Konflikt as k43:
    assert "inzwischen von bernd geändert" in str(k43) and k43.jetzt["kalk_min"] == 90
assert db43.auftrag(id43)["kalk_min"] == 90                  # nichts überschrieben
db43.auftrag_speichern(dict(db43.auftrag(id43), kalk_min=75, stand=stand43, ueberschreiben=True))
assert db43.auftrag(id43)["kalk_min"] == 75
# Doppelte Auftragsnummer: auch an der Prüfung vorbei lehnt die Datenbank sie ab (Groß-/Kleinschreibung egal)
for nr43 in ("K-1", " k-1 "):
    try:
        with zwei43.con:
            zwei43.con.execute("BEGIN")
            zwei43.con.execute("INSERT INTO auftraege (nummer, kunde, maschine, kalk_min) VALUES (?, 'X', 'LT7', 5)",
                               (nr43,))
        raise AssertionError("doppelte Nummer gespeichert")
    except sqlite3.IntegrityError as e43:
        assert "Auftragsnummer doppelt" in str(e43) or (PG_TEST and isinstance(e43, db_verbindung.Doppelt)), e43
try:
    zwei43.auftrag_speichern(dict(nummer="k-1", kunde="X", maschine="LT7", kalk_min=5))
    raise AssertionError("doppelte Nummer")
except daten.Fehler as e43:
    assert "gibt es schon" in str(e43)
# Protokoll: Maschinen, Einstellungen, Benutzer mit alt und neu, wer und wann
db43.maschine_speichern("M43", 8.0, True)
db43.maschine_speichern("M43", 12.0, True, alt="M43")
db43.einstellung_setzen("buendel_tage", "14")
db43.einstellung_setzen("buendel_tage", "14")               # gleicher Wert: kein neuer Eintrag
db43.einstellung_setzen("uebergabe_gelesen", "x")           # interner Merker: kein Eintrag
p43 = db43.protokoll()
assert {z["wer"] for z in p43} == {"anna"} and all(z["wann"] for z in p43)
m43 = [z for z in p43 if z["bereich"] == "Maschine"]
assert m43[0]["was"].startswith("M43 geändert") and "8.0" in m43[0]["alt"] and "12.0" in m43[0]["neu"], m43
assert any(z["was"].startswith("M43 angelegt") for z in m43)
e43 = [z for z in p43 if z["bereich"] == "Einstellung"]
assert len(e43) == 1 and e43[0]["was"] == "buendel_tage" and e43[0]["neu"] == "14", e43
assert db43.protokoll(suche="buendel") == e43 and db43.protokoll(bereich="Maschine") == m43
# Fenster: Knopf Protokoll nur für Verwaltung, Dialog zeigt die Einträge
f43 = Hauptfenster(db43, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
d43 = f43.protokoll_zeigen(zeigen=False)
assert d43 is not None and d43.tabelle.rowCount() == len(db43.protokoll())
d43.suche.setText("buendel")
assert d43.tabelle.rowCount() == 1 and d43.tabelle.item(0, 3).text() == "Bündeln (Tage)"
d43.close()
# Auftragsfenster: Konflikt-Rückfrage, „Abbrechen“ speichert nichts
a43 = F.AuftragDialog(db43, db43.auftrag(id43), f43)
zwei43.auftrag_speichern(dict(zwei43.auftrag(id43), kalk_min=95, stand=zwei43.auftrag_stand(id43)))
a43.kalk.setzen(80)
assert a43.speichern(ueberschreiben=False) is False and "inzwischen von bernd" in a43.fehler.text()
assert db43.auftrag(id43)["kalk_min"] == 95
assert a43.speichern(ueberschreiben=True) is True and db43.auftrag(id43)["kalk_min"] == 80
a43.close()
f43.close()
zwei43.schliessen()
db43.schliessen()
# Tempo: 2000 Aufträge auf 6 Maschinen einlasten in unter 1 Sekunde
db43 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
ms43 = ["LT7", "T11", "T03", "M4", "M5", "M6"]
for m43 in ms43:
    db43.maschine_speichern(m43, 16, True, alt=m43 if m43 in {x["name"] for x in db43.maschinen()} else None)
for n43 in range(2000):
    db43.auftrag_speichern(dict(nummer=f"T-{n43}", kunde="K", maschine=ms43[n43 % 6], kalk_min=30 + 30 * (n43 % 4),
                                liefertermin=HEUTE + datetime.timedelta(days=1 + n43 % 120)))
rechnung.einlasten(db43, HEUTE)                              # einmal warm
t43 = time.perf_counter()
aus43, ein43 = rechnung.einlasten(db43, HEUTE)
dauer43 = time.perf_counter() - t43
assert unter(dauer43, 1.0), dauer43
assert len(ein43["auftraege"]) == 2000, len(ein43["auftraege"])
db43.schliessen()
ok(f"R43 Plan 3.4: gleichzeitiges Bearbeiten erkannt (Rückfrage statt Überschreiben), doppelte Auftragsnummer von "
   f"der Datenbank abgelehnt, Protokoll für Maschinen/Einstellungen/Benutzer mit alt und neu, 2000 Aufträge "
   f"auf 6 Maschinen in {dauer43:.2f} s eingelastet")
# ---------------------------------------------------------------- R44 V6: Was-wäre-wenn-Varianten
db44 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db", wer="patrick")
for m44 in ("LT7", "T11"):
    db44.maschine_speichern(m44, 8, True, alt=m44 if m44 in {x["name"] for x in db44.maschinen()} else None)
i44 = [db44.auftrag_speichern(dict(nummer=f"W-{n}", kunde="Kunz", maschine="LT7", kalk_min=8 * 60,
                                   liefertermin=HEUTE + datetime.timedelta(days=2 + n))) for n in range(6)]
f44 = Hauptfenster(db44, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
w44 = f44.was_waere_wenn(zeigen=False)
assert w44.v_liste.count() == 0 and not w44.k_vergleich.isEnabled()
assert w44.variante_speichern("") is None and "Namen" in w44.fehler.text()
w44.samstag.setValue(8)
assert w44.variante_speichern("Samstag") is not None
w44.samstag.setValue(0)
w44.zusatz_setzen("LT7", f44.aus["spalten"][1][0], 6)
w44.wechsel_setzen(i44[5], "T11")
w44.v_name.setText("T11 hilft")
assert w44.variante_speichern()["wechsel"] == [[i44[5], "T11"]]
assert [v["name"] for v in db44.varianten()] == ["Samstag", "T11 hilft"] and w44.k_vergleich.isEnabled()
assert db44.zahl("samstag_stunden") == 0 and db44.auftrag(i44[5])["maschine"] == "LT7"   # nichts geplant
assert any(z["bereich"] == "Variante" and z["was"] == "T11 hilft gespeichert" for z in db44.protokoll())
v44 = w44.varianten_vergleich()
assert [z[0] for z in v44] == ["Plan jetzt", "Samstag", "T11 hilft"]
assert v44[1][1] == "Samstag 8 h" and "W-5 → T11" in v44[2][1] and v44[2][6] == "6 h"
assert v44[2][2] <= v44[0][2] and v44[2][4] > 0                       # T11 hilft: früher fertig, nicht schlechter
d44 = w44.varianten_zeigen(zeigen=False)
assert d44.tabelle.rowCount() == 3 and d44.tabelle.item(2, 0).text() == "T11 hilft"
d44.close()
assert w44.variante_laden("Samstag") and w44.samstag.value() == 8 and not w44.wechsel and not w44.zusatz
assert w44.variante_laden("T11 hilft") and w44.samstag.value() == 0 and w44.wechsel == {i44[5]: "T11"}
assert w44.annahmen.rowCount() == 2 and w44.diff
w44.variante_loeschen("Samstag")
assert [v["name"] for v in db44.varianten()] == ["T11 hilft"] and w44.v_liste.count() == 1
# ein zweites Fenster sieht dieselben Varianten; Übernehmen plant wie bisher
w44b = f44.was_waere_wenn(zeigen=False)
assert w44b.v_liste.currentText() == "T11 hilft" and w44b.variante_laden("T11 hilft") and w44b.uebernehmen()
assert db44.auftrag(i44[5])["maschine"] == "T11"
w44.close()
f44.close()
db44.schliessen()
ok("R44 V6: Was-wäre-wenn-Varianten speichern, laden, löschen und vergleichen (Terminrisiko, früher/später, "
   "Mehrstunden), ohne die Planung zu ändern; Übernehmen wie bisher")
# ---------------------------------------------------------------- R45 V7: Materialbedarf je Woche
ordner45 = Path(tempfile.mkdtemp())
db45 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db")
db45.einstellung_setzen("uebergabe_ordner", str(ordner45))
db45.funktion_setzen("material", True)
db45.einstellung_setzen("funktion_material_ab", "1")
n45 = "Auftrag-A-2701-20261111-143000.csv"
(ordner45 / n45).write_bytes((BSP37 / n45).read_bytes())
austausch.uebernehmen(db45, austausch.lesen(db45, ordner45 / n45))
a45 = db45.auftrag(nummer="A-2701")
sb45 = db45.stangenbedarf()[a45["id"]]
assert [(x["profil"], x["mass_a"], x["mass_b"], x["wand"], x["werkstoff"], x["stangen"], x["stangen_laenge"],
         x["nutz_laenge"], x["material_ab"]) for x in sb45] == [
    ("Rechteckrohr", 40, 20, 2, "S235", 11, 6000, 63000, "2026-11-18"),
    ("Rundrohr", 42.4, 0, 2, "S235", 7, 6000, 40400, None)], sb45
assert any(v["was"].startswith("Stangenbedarf: Rechteckrohr 40×20×2 S235 11 Stangen") for v in db45.verlauf(a45["id"]))
# dieselbe Datei noch einmal: nichts doppelt
db45.auftrag_speichern(dict(db45.auftrag(a45["id"]), stangen=[dict(x) for x in sb45]))
assert len(db45.stangenbedarf()[a45["id"]]) == 2
# ein Auftrag von Hand ohne Stangenangabe und einer mit späterem Beginn
h45 = db45.auftrag_speichern(dict(nummer="H-1", kunde="Kunz", maschine="LT7", kalk_min=60,
                                  liefertermin=HEUTE + datetime.timedelta(days=30)))
s45 = db45.auftrag_speichern(dict(nummer="H-2", kunde="Kunz", maschine="LT7", kalk_min=60,
                                  liefertermin=HEUTE + datetime.timedelta(days=60), stangen=[
                                      dict(profil="Rechteckrohr", mass_a=40, mass_b=20, wand=2, werkstoff="s235",
                                           stangen=3, stangen_laenge=6000, nutz_laenge=15000)]))
db45.festlegen(s45, HEUTE + datetime.timedelta(days=21), "LT7")
f45 = Hauptfenster(db45, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
assert not f45.k_material.isHidden()
m45 = rechnung.materialbedarf(db45, f45.ein, 6)
r45 = {z["material"]: z for z in m45["zeilen"]}
mo45 = HEUTE - datetime.timedelta(days=HEUTE.weekday())
assert set(r45) == {"Rechteckrohr 40×20×2 S235", "Rundrohr 42,4×2 S235"}, set(r45)
rr45 = r45["Rechteckrohr 40×20×2 S235"]
assert rr45["summe"] == 14 and rr45["nummern"] == ["A-2701", "H-2"] and rr45["nutz_m"] == 78
assert rr45["je"].get(mo45 + datetime.timedelta(weeks=3)) == 3 and rr45["material_ab"] == D(2026, 11, 18)
assert m45["ohne"]["nummern"] == ["H-1"]
d45 = f45.materialbedarf_zeigen(zeigen=False)
assert d45.tabelle.rowCount() == 3 and d45.tabelle.horizontalHeaderItem(2).text() == f"KW {mo45.isocalendar()[1]}"
assert d45.tabelle.item(0, 0).text() == "Rechteckrohr 40×20×2 S235" and d45.tabelle.item(2, 0).text().startswith(
    "Aufträge ohne")
d45.wochen.setValue(2)
assert d45.tabelle.horizontalHeaderItem(4).text() == "später" and db45.zahl("material_wochen") == 2
x45 = d45.excel(str(Path(tempfile.mkdtemp()) / "m.xlsx"))
with zipfile.ZipFile(x45) as zip45:
    blatt45 = zip45.read("xl/worksheets/sheet1.xml").decode("utf-8")
assert "Rechteckrohr 40×20×2 S235" in blatt45 and "<t>Hinweis</t>" in blatt45
d45.close()
db45.funktion_setzen("material", False)
f45.laden()
assert f45.k_material.isHidden()
f45.close()
db45.schliessen()
ok("R45 V7: Stangenbedarf aus der Kalkulation (Format 2, Art Stangen) gespeichert; Materialbedarf je Profil und "
   "Woche mit Summe, Nutzlänge, Material-Termin und Aufträgen ohne Angabe; Excel")
# ---------------------------------------------------------------- R46 V8: Abhängigkeiten zwischen Aufträgen
db46 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db", wer="patrick")
for m46 in ("LT7", "T11"):
    db46.maschine_speichern(m46, 8, True, alt=m46 if m46 in {x["name"] for x in db46.maschinen()} else None)
mo46 = HEUTE - datetime.timedelta(days=HEUTE.weekday()) + datetime.timedelta(weeks=1)   # Montag nächste Woche
a46 = db46.auftrag_speichern(dict(nummer="V-1", kunde="Kunz", maschine="LT7", kalk_min=12 * 60,
                                  liefertermin=mo46 + datetime.timedelta(days=30)))
b46 = db46.auftrag_speichern(dict(nummer="V-2", kunde="Kunz", maschine="T11", kalk_min=4 * 60,
                                  liefertermin=mo46 + datetime.timedelta(days=20), nach=" v-1 "))
assert db46.auftrag(b46)["nach"] == str(a46) and db46.nach_text(db46.auftrag(b46)) == "V-1"
assert db46.verlauf(b46)[0]["was"] == "erst nach: V-1"
for falsch46, text46 in (("V-9", "gibt es nicht"), ("V-2", "auf sich selbst")):
    try:
        db46.auftrag_speichern(dict(db46.auftrag(b46), nach=falsch46))
        raise AssertionError(falsch46)
    except daten.Fehler as e46:
        assert text46 in str(e46), e46
try:
    db46.auftrag_speichern(dict(db46.auftrag(a46), nach="V-2"))
    raise AssertionError("Kreis")
except daten.Fehler as e46:
    assert "Kreis" in str(e46)
db46.festlegen(a46, mo46, "LT7")
aus46, ein46 = rechnung.einlasten(db46, HEUTE)
p46 = ein46["plan"]
# V-1 läuft Mo 8 h und Di 4 h; V-2 auf der freien T11 beginnt erst danach (Di nach 4 h)
assert (p46[a46]["start"], p46[a46]["fertig"]) == (mo46, mo46 + datetime.timedelta(days=1))
b46e = next(x for x in ein46["auftraege"] if x["id"] == b46)
assert b46e["start"] == mo46 + datetime.timedelta(days=1) and b46e["stuecke"][0][1] == 4.0, b46e["stuecke"]
# ohne Abhängigkeit fängt V-2 sofort an
db46.auftrag_speichern(dict(db46.auftrag(b46), nach=""))
assert db46.auftrag(b46)["nach"] == "" and db46.verlauf(b46)[0]["was"] == "erst nach: keinem Auftrag"
assert rechnung.einlasten(db46, HEUTE)[1]["plan"][b46]["start"] < mo46
# Vorgänger fertig gemeldet: zählt nicht mehr
db46.auftrag_speichern(dict(db46.auftrag(b46), nach="V-1"))
db46.fertig_melden(a46, 700, HEUTE)
assert rechnung.einlasten(db46, HEUTE)[1]["plan"][b46]["start"] == HEUTE
# Auftragsfenster: Feld Erst nach
f46 = Hauptfenster(db46, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
d46 = F.AuftragDialog(db46, db46.auftrag(b46), f46)
assert d46.nach.text() == "V-1"
d46.nach.setText("V-7")
assert d46.speichern(ueberschreiben=True) is False and "gibt es nicht" in d46.fehler.text()
d46.nach.setText("")
assert d46.speichern(ueberschreiben=True) and db46.auftrag(b46)["nach"] == ""
f46.close()
db46.schliessen()
ok("R46 V8: Auftrag erst nach anderen Aufträgen (Auftragsnummern, Kreis und unbekannte Nummer abgelehnt); "
   "Einplanung wartet auf das Ende des Vorgängers, auch auf einer anderen Maschine; Feld Erst nach im Auftrag")
# ---------------------------------------------------------------- R47 N7: Wiederholauftrag mit Ist-Zeit
db47 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db", wer="patrick")
a47 = db47.auftrag_speichern(dict(nummer="W-1", kunde="Becker", maschine="LT7", kalk_min=360, bemerkung="Gestell",
                                  liefertermin=HEUTE + datetime.timedelta(days=9), profil="Rechteckrohr", mass_a=40,
                                  mass_b=20, wand=2, werkstoff="S235"))
v47 = db47.wiederholung(a47)
assert v47["kalk_min"] == 360 and "noch keine Ist-Zeit" in v47["wiederholung"] and "nummer" not in v47
db47.fertig_melden(a47, 300, HEUTE)
v47 = db47.wiederholung(a47)
assert v47["kalk_min"] == 300 and v47["kunde"] == "Becker" and v47["profil"] == "Rechteckrohr"
assert "W-1" in v47["wiederholung"] and "tatsächliche Laufzeit" in v47["wiederholung"]
# mehrteilig: fertige Gänge mit Ist-Zeit, Fremdarbeit bleibt in Tagen
g47 = db47.auftrag_speichern(dict(nummer="W-2", kunde="Lindner", gaenge=[
    dict(name="Laser", platz="LT7", kalk_min=120), dict(name="Biegen", platz="T11", kalk_min=60),
    dict(name="Verzinken", platz="", tage=3)]))
gg47 = db47.auftrag(g47)["gaenge"]
db47.fertig_melden(g47, 150, HEUTE, gang_id=gg47[0]["id"])
v47 = db47.wiederholung(g47)
assert [g["kalk_min"] for g in v47["gaenge"]] == [150, 60, 0] and v47["gaenge"][2]["tage"] == 3
assert all("id" not in g for g in v47["gaenge"]) and "1 Arbeitsgängen" in v47["wiederholung"]
# Fenster: Mehr → Wiederholauftrag, Vorschlag ändern und speichern
f47 = Hauptfenster(db47, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
f47.reiter.setCurrentIndex(0)
f47.filter.setCurrentIndex(1)
f47.laden()
assert f47.waehlen(a47)
assert f47.a_wiederholen.isEnabled()
d47 = f47.wiederholen(zeigen=False)
assert d47.windowTitle() == "Wiederholauftrag" and "W-1" in d47.wdh_text.text() and d47.nummer.text() == ""
assert d47.kunde.text() == "Becker" and d47.kalk.minuten() == 300
d47.nummer.setText("W-3")
assert d47.speichern(ueberschreiben=True)
w3 = db47.auftrag(nummer="W-3")
assert w3["kalk_min"] == 300 and w3["status"] == "offen" and w3["bemerkung"] == "Gestell" and w3["mass_a"] == 40
assert db47.auftrag(a47)["status"] == "fertig"
f47.close()
db47.schliessen()
ok("R47 N7: Wiederholauftrag aus einem Auftrag (Kunde, Abmessung, Arbeitsgänge) mit der tatsächlichen Laufzeit "
   "vom letzten Mal; Mehr - Wiederholauftrag im Fenster")
# ---------------------------------------------------------------- R48 N8: freie Kapazität für den Vertrieb
db48 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db", wer="patrick")
for m48 in ("LT7", "T11"):
    db48.maschine_speichern(m48, 8, True, alt=m48 if m48 in {x["name"] for x in db48.maschinen()} else None)
for x48 in [x["name"] for x in db48.maschinen() if x["name"] not in ("LT7", "T11")]:
    db48.maschine_speichern(x48, 8, False, alt=x48)
mo48 = HEUTE - datetime.timedelta(days=HEUTE.weekday())
db48.auftrag_speichern(dict(nummer="K-1", maschine="LT7", kalk_min=12 * 60, liefertermin=HEUTE + datetime.timedelta(days=20)))
aus48, ein48 = rechnung.einlasten(db48, HEUTE)
k48 = rechnung.freie_kapazitaet(db48, aus48, ein48, HEUTE, 3)
assert k48["wochen"] == [mo48 + datetime.timedelta(weeks=i) for i in range(3)]
z48 = {z["maschine"]: z for z in k48["zeilen"]}
assert abs(z48["T11"]["summe"] - sum(z48["T11"]["verfuegbar"].values())) < 1e-6
assert abs(z48["LT7"]["summe"] - (sum(z48["LT7"]["verfuegbar"].values()) - 12)) < 1e-6
assert abs(k48["summe"] - z48["T11"]["summe"] - z48["LT7"]["summe"]) < 1e-6
# Überlast wird abgezogen: ein Auftrag, der bis zum Termin nicht passt
db48.auftrag_speichern(dict(nummer="K-2", maschine="T11", kalk_min=200 * 60, liefertermin=HEUTE + datetime.timedelta(days=3)))
aus48, ein48 = rechnung.einlasten(db48, HEUTE)
k48b = rechnung.freie_kapazitaet(db48, aus48, ein48, HEUTE, 3)
assert {z["maschine"]: z for z in k48b["zeilen"]}["T11"]["summe"] < 1e-6
# Fenster
f48 = Hauptfenster(db48, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
assert not f48.k_kapazitaet.isHidden()
d48 = f48.kapazitaet_zeigen(zeigen=False)
d48.wochen.setValue(4)
assert db48.einstellung("kapazitaet_wochen") == "4" and d48.tabelle.rowCount() == 3
assert d48.tabelle.item(2, 0).text() == "Alle Maschinen" and d48.tabelle.columnCount() == 6
assert "Laufzeit eingeben" in d48.antwort.text()
d48.dauer.eingabe.setText("6 h")
l48 = d48.termin()
assert l48 and "Am frühesten" in d48.antwort.text() and l48[0]["maschine"] == "LT7"
x48 = d48.excel(str(Path(tempfile.mkdtemp()) / "k.xlsx"))
assert Path(x48).stat().st_size > 0
assert not any(p["bereich"] == "Einstellung" and "kapazitaet_wochen" in (p["was"] or "") for p in db48.protokoll())
f48.close()
db48.schliessen()
ok("R48 N8: freie Kapazität je Maschine und Woche (Überlast abgezogen), frühester Termin für eine Laufzeit, Excel")
# ---------------------------------------------------------------- R49 N2: Fortschritt nach Stückzahl
db49 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db", wer="patrick")
a49 = db49.auftrag_speichern(dict(nummer="S-1", maschine="LT7", kalk_min=600,
                                  liefertermin=HEUTE + datetime.timedelta(days=9)))
def rest49(aid=None, gang=None):
    aus, ein = rechnung.einlasten(db49, HEUTE)
    return round(sum(x["h"] for x in ein["auftraege"] if x["id"] == (aid or a49) and x.get("gang") == gang) * 60)
assert rest49() == 600
db49.stueck_melden(a49, 35, 50)
assert db49.auftrag(a49)["stueckzahl"] == 50 and db49.auftrag(a49)["stueck_fertig"] == 35
assert rest49() == 180                         # 15 von 50 Stück offen = 30 % von 600 min
assert abs(daten.Daten.fortschritt(db49.auftrag(a49)) - 0.7) < 1e-9
db49.stueck_melden(a49, 50, 50)
assert rest49() == 30                          # alle Stück gemeldet, noch nicht fertig: Mindest-Restzeit
for falsch in ((60, 50), (-1, 50), (1, 0)):
    try:
        db49.stueck_melden(a49, *falsch)
        raise AssertionError(falsch)
    except daten.Fehler:
        pass
assert any("35 von 50 Stück" in v["was"] for v in db49.verlauf(a49))
# Arbeitsgang
g49 = db49.auftrag_speichern(dict(nummer="S-2", gaenge=[dict(name="Laser", platz="LT7", kalk_min=200),
                                                        dict(name="Biegen", platz="T11", kalk_min=100)]))
gg49 = db49.auftrag(g49)["gaenge"]
db49.stueck_melden(g49, 5, 20, gang_id=gg49[0]["id"])
assert rest49(g49, gg49[0]["id"]) == 150 and rest49(g49, gg49[1]["id"]) == 100
# Fenster: Mehr → Stück fertig, Werkstatt-Knopf, Balken-Anteil
f49 = Hauptfenster(db49, heute=HEUTE, platz=Path(tempfile.mkdtemp()))
f49.laden()
assert f49.waehlen(a49) and f49.a_stueck.isEnabled()
assert f49.stueck_melden(fertig=10, gesamt=40) and db49.auftrag(a49)["stueck_fertig"] == 10
assert abs(f49.tafel_zustand()[(a49, None)]["anteil"] - 0.25) < 1e-9
gemeldet49 = []
f49.meldung = gemeldet49.append
assert f49.stueck_melden(fertig=50, gesamt=40) is False and gemeldet49
del f49.meldung
f49.werkstatt_an(True)
f49.werkstatt_maschine("LT7")
assert f49.werkstatt_waehlen(a49)
assert "10 von 40 Stück fertig" in f49.w_zustand.text()
assert f49.k_w_stueck.isEnabled() and f49.werkstatt_stueck(20, 40)
assert db49.auftrag(a49)["stueck_fertig"] == 20
f49.werkstatt_an(False)
f49.close()
db49.schliessen()
ok("R49 N2: Fortschritt nach Stückzahl (Restlaufzeit aus offenen Stück, Mindest-Restzeit, Arbeitsgänge), "
   "Mehr - Stück fertig melden, Werkstatt-Knopf, Anteil im Balken")
# ---------------------------------------------------------------- R50 N4: Text im Balken frei wählen
db50 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db", wer="patrick")
a50 = db50.auftrag_speichern(dict(nummer="T-1", kunde="Becker", maschine="LT7", kalk_min=300, bemerkung="eilt",
                                  liefertermin=HEUTE + datetime.timedelta(days=9)))
db50.stueck_melden(a50, 5, 20)
p50 = Path(tempfile.mkdtemp())
f50 = Hauptfenster(db50, heute=HEUTE, platz=p50)
assert f50.tafel.balken_felder == ["kunde", "rest"]
e50 = next(x for x in f50.ein["auftraege"] if x["id"] == a50)
z50 = f50.tafel_zustand()[(a50, None)]
assert f50.tafel.balken_text(e50, z50) == "Becker · " + laufzeit.text(int(e50["h"] * 60 + 0.5), "hm")
f50.tafel_text(["stueck", "bemerkung", "termin"])
assert f50.tafel.balken_felder == ["termin", "stueck", "bemerkung"]
assert f50.tafel.balken_text(e50, z50) == f"Termin {HEUTE + datetime.timedelta(days=9):%d.%m.} · 5/20 Stück · eilt"
f50.tafel.grab()
f50.close()
f50b = Hauptfenster(db50, heute=HEUTE, platz=p50)          # je Platz gemerkt
assert f50b.tafel.balken_felder == ["termin", "stueck", "bemerkung"]
assert f50b.a_t_text["stueck"].isChecked() and not f50b.a_t_text["kunde"].isChecked()
f50b.a_t_text["kunde"].setChecked(True)
assert f50b.tafel.balken_felder[0] == "kunde"
f50b.close()
db50.schliessen()
ok("R50 N4: Text im Balken frei wählen (Kunde, Restlaufzeit, Termin, Stückzahl, Material, Bemerkung), je Platz gemerkt")
# ---------------------------------------------------------------- R51 N5: Maschinengruppen in der Plantafel
db51 = daten.Daten(Path(tempfile.mkdtemp()) / "a.db", wer="patrick")
db51.maschine_speichern("Schweißen 1", 8, True)
assert db51.gruppen() == []
p51 = Path(tempfile.mkdtemp())
f51 = Hauptfenster(db51, heute=HEUTE, platz=p51)
f51.reiter.setCurrentIndex(1)
f51.laden()
assert f51.t_gruppe.isHidden() and f51.tafel.ein["maschinen"] == f51.ein["maschinen"]
f51.reiter.setCurrentIndex(4)
f51.laden()
for r51, m51 in enumerate(db51.maschinen()):
    if m51["name"] in ("LT7", "T11"):
        f51.e_maschinen.selectRow(r51)
        m_alt = db51.maschinen()[r51]
        assert f51.maschine_bearbeiten(werte=(m_alt["name"], m_alt["stunden_tag"], True) + (None,) * 14 + ("Laser",))
db51.maschine_speichern("Schweißen 1", 8, True, alt="Schweißen 1", gruppe="Schweißen")
assert db51.gruppen() == ["Laser", "Schweißen"]
f51.reiter.setCurrentIndex(1)
f51.laden()
assert not f51.t_gruppe.isHidden() and f51.t_gruppe.count() == 3
assert f51.tafel_gruppe("Laser") and f51.tafel.ein["maschinen"] == ["LT7", "T11"]
assert f51.tafel_gruppe("Schweißen") and f51.tafel.ein["maschinen"] == ["Schweißen 1"]
f51.laden()                                                   # bleibt nach Neuladen
assert f51.tafel.ein["maschinen"] == ["Schweißen 1"] and len(f51.ein["maschinen"]) >= 3
f51.close()
f51b = Hauptfenster(db51, heute=HEUTE, platz=p51)            # je Platz gemerkt
f51b.reiter.setCurrentIndex(1)
f51b.laden()
assert f51b.t_gruppe.currentData() == "Schweißen" and f51b.tafel.ein["maschinen"] == ["Schweißen 1"]
f51b.tafel_gruppe("")
assert f51b.tafel.ein["maschinen"] == f51b.ein["maschinen"]
# Reihenfolge der Maschinen frei
namen51 = [m["name"] for m in db51.maschinen()]
f51b.reiter.setCurrentIndex(4)
f51b.laden()
f51b.e_maschinen.selectRow(len(namen51) - 1)
assert f51b.maschine_schieben(-1)
assert [m["name"] for m in db51.maschinen()][-2] == namen51[-1]
assert db51.maschine_verschieben(namen51[0], -1) is False
f51b.close()
db51.schliessen()
ok("R51 N5: Maschinengruppen als Filter der Plantafel (je Platz gemerkt), Gruppe bei der Maschine, Reihenfolge der "
   "Maschinen mit Pfeilen")
# ---------------------------------------------------------------- R52 gemeinsamer Arbeitsbereich (A-2026-005 Paket 4)
from PySide6.QtWidgets import QMainWindow, QVBoxLayout, QWidget  # noqa: E402
from rl_auslastung.fenster import AuslastungArbeitsbereich  # noqa: E402

db52 = daten.Daten(tmp / "R52" / "Auslastung.db")
for i, (m52, min52, t52) in enumerate((("LT7", 600, D(2026, 11, 13)), ("LT7", 900, D(2026, 11, 20)),
                                       ("T03", 240, None), ("T11", 3000, D(2026, 11, 16)))):
    db52.auftrag_speichern(dict(nummer=f"G-{i}", kunde="Gleich", maschine=m52, kalk_min=min52, liefertermin=t52))
f52 = Hauptfenster(db52, heute=HEUTE)
assert isinstance(f52.bereich, AuslastungArbeitsbereich) and not isinstance(f52.bereich, QMainWindow)
assert f52.centralWidget() is f52.bereich and f52.statusBar() is f52.bereich.statusBar()
assert f52.reiter is f52.bereich.reiter and f52.windowTitle().endswith(__import__('rl_auslastung').VERSION)
# Einbetten ohne eigenes Fenster (so bindet die Kalkulation den Bereich später ein): gleiche Daten, gleiche Rechnung
huelle52 = QWidget()
b52 = AuslastungArbeitsbereich(db52, heute=HEUTE, parent=huelle52)
QVBoxLayout(huelle52).addWidget(b52)
assert b52.window() is huelle52 and b52.statusBar().parent() is b52
f52.laden()
b52.laden()
assert f52.ein == b52.ein and f52.ein["maschinen"]                       # bitgleiche Einlastung in beiden Hüllen
zeilen = [[f52.liste.item(r, c).text() if f52.liste.item(r, c) else "" for c in range(f52.liste.columnCount())]
          for r in range(f52.liste.rowCount())]
assert zeilen == [[b52.liste.item(r, c).text() if b52.liste.item(r, c) else "" for c in range(b52.liste.columnCount())]
                  for r in range(b52.liste.rowCount())] and len(zeilen) == 4
assert [f52.reiter.tabText(i) for i in range(f52.reiter.count())] == [b52.reiter.tabText(i) for i in range(b52.reiter.count())]
# Methoden am Fenster setzen wirkt im Bereich (Aufrufer und Tests ersetzen z. B. meldung)
gemeldet52 = []
f52.meldung = gemeldet52.append
f52.bereich.meldung("x")
assert gemeldet52 == ["x"]
del f52.meldung
# eine Rechteprüfung (D-3): Zugangssystem der Kalkulation über rechte_quelle, sonst Rollen der Auslastung
assert db52.darf("auftraege") and db52.darf("einstellungen")              # ohne Benutzer: alles wie bisher
gefragt52 = []
db52.rechte_quelle = lambda recht: (gefragt52.append(recht), recht != "auslastung_einstellungen")[1]
assert db52.darf("auftraege") and db52.darf("melden") and not db52.darf("einstellungen")
assert gefragt52 == ["auslastung_planen", "auslastung_melden", "auslastung_einstellungen"]
f52.rechte_setzen()
assert not f52.reiter.isTabEnabled(4) and b52.k_neu.isEnabled()          # beide Hüllen fragen dieselbe Stelle
db52.rechte_quelle = lambda recht: None                                     # Quelle ohne Antwort: Rollen gelten
assert db52.darf("einstellungen")
db52.rechte_quelle = None
db52.nur_ansehen = "Test"
assert not db52.darf("melden")
db52.nur_ansehen = ""
assert set(daten.EINZELRECHTE) == set().union(*daten.RECHTE.values())
assert all({daten.EINZELRECHTE[r] for r in daten.RECHTE[rolle]} | {"auslastung_ansehen"} == daten.ROLLE_EINZELRECHTE[rolle]
           for rolle, _t in daten.ROLLEN)
f52.close()
huelle52.close()
db52.schliessen()
ok("R52 Paket 4: ein Arbeitsbereich für eigenständige Auslastung und Einbettung (gleiche Einlastung, Liste, Reiter), "
   "Fenster nur Rahmen, eine Rechteprüfung mit Quelle Zugangssystem und Rollen-Abbildung")
# Geordnet aufräumen: alle Fenster löschen, solange die Anwendung noch lebt (sonst zerstört Python sie beim Beenden
# in beliebiger Reihenfolge, das kann abstürzen, nachdem alle Tests bestanden sind)
for w13 in QApplication.topLevelWidgets():
    w13.close()
    w13.deleteLater()
app.sendPostedEvents(None, QEvent.DeferredDelete)
app.processEvents()
print("Alle Tests für Rohrlaser Auslastung bestanden.")
