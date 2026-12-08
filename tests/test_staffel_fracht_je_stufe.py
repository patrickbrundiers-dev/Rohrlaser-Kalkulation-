"""C-2026-005 P5: Fracht je Stufe (Konzept 4.3).

Geprüft wird:
1. Ohne eigene Frachtangaben rechnet die Stufe die Fracht wie bisher (Tarifkopie des Hauptangebots, Menge der Stufe).
2. Eigenes Ziel ohne eigene Berechnung: klarer Fehler statt still mit dem Ziel des Hauptangebots.
3. „Fracht der Stufe berechnen“: eigene Tarifkopie für Ziel und Menge der Stufe über denselben Frachtweg; Betrag =
   Angebot mit demselben Ziel und derselben Menge; Prüfsumme der Stufe ändert sich, andere Stufen nicht.
4. Ziel danach geändert: Berechnung gilt nicht mehr (Fehler); Ziel wieder wie Hauptangebot: dessen Tarifkopie.
5. Frachtart „keine Fracht“ je Stufe; fester Betrag (Reiter Einstellungen) geht vor.
6. Fenster der Stufe: Ziel eintragen, Knopf, gespeichert, Text nennt die eigene Berechnung.

Aufruf: python tests/test_staffel_fracht_je_stufe.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import beispiel_angebot  # noqa: E402
from rohrlaser import fracht_angebot, rechnen, staffeln  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
db.einstellung_setzen("absender_plz", "33129")
db.fracht_richtwerte_laden("33129")
aid = beispiel_angebot.anlegen(db)
for p in db.positionen(aid):              # nur Pos. 50 (mit Gewicht und Maßen)
    if p["pos"] != 50:
        db.positionen_loeschen([p["id"]])
    else:
        db.position_aendern(p["id"], "stueck", 10)
db.angebot_aendern(aid, "fracht_plz", "20095")
db.angebot_aendern(aid, "fracht_auto", "ja")
d_haupt = db.fracht_auto_aktualisieren(aid)
assert not d_haupt.get("fehler") and d_haupt.get("gesamt"), d_haupt
k, tab, e_db = db.kontext(), db.tabellen(), db.einstellungen()
kopf, pos = db.angebot(aid), db.positionen(aid)
assert fracht_angebot.modus(kopf) == fracht_angebot.BERECHNET
mz = [dict(id=1001, stufe_id=1, schluessel="50", menge=200)]


def stufe(**w):
    return dict(id=1, nr=1, **w)


def mit_kopf(**w):
    return stufe(kopf=json.dumps(w, default=str))


def lauf(kopf_, st):
    e = rechnen.einstellungen_angebot(kopf_, rechnen.einstellungen_fest(tab, e_db))
    z = staffeln.rechnen_alle(kopf_, pos, mz, k, tab, e, stufen_daten=[st])[0]
    return z


# ------------------------------------------------------------------ 1 ohne eigene Angaben wie bisher
basis = lauf(kopf, stufe())
assert basis.get("preis") and basis["preis"]["fracht"] > 0, basis.get("hinweis")
assert staffeln.stufe_kopf(kopf, stufe())["fracht_sendung"] == kopf["fracht_sendung"]
assert not staffeln.fracht_ziel_eigen(kopf, stufe())
assert not staffeln.fracht_ziel_eigen(kopf, mit_kopf(fracht_plz="20095", fracht_land="de"))
ok(f"ohne eigene Frachtangaben: Tarifkopie des Hauptangebots mit der Menge der Stufe "
   f"({basis['preis']['fracht']:.2f} € für {mz[0]['menge']} St)")

# ------------------------------------------------------------------ 2 eigenes Ziel ohne eigene Berechnung
st_ziel = mit_kopf(fracht_plz="80331")
assert staffeln.fracht_ziel_eigen(kopf, st_ziel)
z = lauf(kopf, st_ziel)
assert not z.get("preis") and staffeln.FRACHT_ZIEL_FEHLT in (z.get("hinweis") or ""), z.get("hinweis")
ok("eigenes Ziel ohne eigene Berechnung: Fehler mit Anleitung, kein Preis mit dem Ziel des Hauptangebots")

# ------------------------------------------------------------------ 3 eigene Berechnung
kunde, einst = db.kunde(kopf.get("kundennr")), db.fracht_einst()
d = staffeln.stufe_fracht_berechnen(db.fracht_daten(), kopf, pos, st_ziel, mz, k, tab, kunde, einst)
assert not d.get("fehler") and d["sendung"]["plz"] == "80331", d.get("fehler")
st_eigen = mit_kopf(fracht_plz="80331", fracht_sendung=d, fracht_modus=fracht_angebot.BERECHNET)
z = lauf(kopf, st_eigen)
assert z.get("preis"), z.get("hinweis")
# gleicher Frachtweg: Angebot mit demselben Ziel und der Menge der Stufe
lauf_pos, werte = staffeln.stufe_positionen(kopf, pos, stufe(), mz, k, tab)
k_ang = dict(kopf, fracht_plz="80331")
d_ang = fracht_angebot.auto_rechnen(db.fracht_daten(), dict(k_ang, fracht_sendung=None), lauf_pos, werte, kunde,
                                    einst)
soll = fracht_angebot.stufe_details(dict(k_ang, fracht_sendung=d_ang), lauf_pos, werte)["betrag"]
assert abs(z["preis"]["fracht"] - soll) < 0.005, (z["preis"]["fracht"], soll)
assert abs(z["preis"]["fracht"] - basis["preis"]["fracht"]) > 0.005, "anderes Ziel, andere Fracht erwartet"
e = rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab, e_db))
assert staffeln.kennung(kopf, pos, mz, k, tab, e, stufen_daten=[st_eigen]) != \
    staffeln.kennung(kopf, pos, mz, k, tab, e, stufen_daten=[stufe()])
ok(f"„Fracht der Stufe berechnen“: Ziel 80331 {z['preis']['fracht']:.2f} € = Angebot mit demselben Ziel und "
   f"derselben Menge (Hauptangebot-Ziel {basis['preis']['fracht']:.2f} €); Prüfsumme der Stufe ändert sich")

# ------------------------------------------------------------------ 4 Ziel geändert / zurück
z = lauf(kopf, mit_kopf(fracht_plz="10115", fracht_sendung=d, fracht_modus=fracht_angebot.BERECHNET))
assert not z.get("preis") and staffeln.FRACHT_ZIEL_FEHLT in (z.get("hinweis") or "")
st_zurueck = mit_kopf(fracht_sendung=d, fracht_modus=fracht_angebot.BERECHNET)
assert staffeln.stufe_kopf(kopf, st_zurueck)["fracht_sendung"] == kopf["fracht_sendung"]
z = lauf(kopf, st_zurueck)
assert abs(z["preis"]["fracht"] - basis["preis"]["fracht"]) < 0.005
ok("Ziel nach der Berechnung geändert: Fehler; Ziel wieder wie Hauptangebot: dessen Tarifkopie")

# ------------------------------------------------------------------ 5 Frachtart je Stufe, fester Betrag geht vor
z = lauf(kopf, mit_kopf(fracht_modus=fracht_angebot.KEINE))
assert z.get("preis") and z["preis"]["fracht"] == 0, z.get("preis")
z = lauf(kopf, dict(mit_kopf(fracht_plz="80331"), fracht=123.0))
assert z.get("preis") and abs(z["preis"]["fracht"] - 123.0) < 0.005, z.get("hinweis")
ok("Frachtart „keine Fracht“ je Stufe; fester Betrag der Stufe geht Frachtart und Ziel vor")

# ------------------------------------------------------------------ 6 Fenster der Stufe
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.staffel_seite import StufeDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(aid)
assert s.optimieren()
seite = s.st_seite
sid = seite.aus_angebot()
s.staffelpreise_rechnen()
st_d = next(x for x in seite.modell.daten if x["id"] == sid)
dlg = StufeDialog(seite, st_d)
ds = dlg.daten_seite
assert "Tarifkopie des Hauptangebots" in ds.fracht_info.text(), ds.fracht_info.text()
ds.felder["fracht_plz"].setText("80331")
assert dlg.fracht_berechnen()
st_d = next(x for x in seite.modell.daten if x["id"] == sid)
eigen = staffeln.kopf_werte(st_d)
assert eigen["fracht_plz"] == "80331" and "fracht_modus" not in eigen       # Hauptangebot rechnet schon
assert fracht_angebot.modus(staffeln.stufe_kopf(db.angebot(aid), st_d)) == fracht_angebot.BERECHNET
assert eigen["fracht_sendung"]["sendung"]["plz"] == "80331"
assert "Eigene Frachtberechnung der Stufe (Ziel 80331)" in ds.fracht_info.text(), ds.fracht_info.text()
# Hauptangebot mit Fracht von Hand: die Berechnung der Stufe setzt die Frachtart der Stufe auf „berechnet“
db.angebot_aendern(aid, "fracht_modus", fracht_angebot.MANUELL)
s.neu_laden()
st_d = next(x for x in seite.modell.daten if x["id"] == sid)
dlg = StufeDialog(seite, st_d)
assert dlg.fracht_berechnen()
st_d = next(x for x in seite.modell.daten if x["id"] == sid)
assert staffeln.kopf_werte(st_d)["fracht_modus"] == fracht_angebot.BERECHNET
ok("Fenster der Stufe: Ziel eintragen, „Fracht der Stufe berechnen“, gespeichert; Text nennt die eigene Berechnung")
print("\nAlle Prüfungen bestanden.")
