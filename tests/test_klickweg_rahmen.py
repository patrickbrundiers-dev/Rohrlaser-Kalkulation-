"""Lückenplan 17.12.2026, Paket 2 (L02): Klickwege im Fenster Rahmenauftrag, die test_rahmenauftrag.py nicht bedient.

test_rahmenauftrag.py prüft Rechnung, Berechnen, Preise, Festschreiben, Auswirkung, Freigabe, Lieferung und Lose.
Ohne Klickweg waren (Messung 17.12., rahmen_seite.py 69 %): Vertragsdaten speichern, Status ändern, Position
ergänzen und ändern, Abruf anlegen, Abrufplan, Menge ändern, verschieben, Status, Stornieren, Preisvorschlag ablehnen,
Preisbindung speichern, Materialkauf und -verbrauch, Los gefertigt.

Jeder Klick wird an der gespeicherten Sicht (rahmenauftrag.sicht) und an der Tabelle im Fenster geprüft.

Aufruf: python tests/test_klickweg_rahmen.py   (ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import datetime
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402

from rohrlaser import rahmenauftrag as ra  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402


def ok(t):
    print("OK:", t)


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
f = Hauptfenster(db, tmp, stumm=True)
db.einstellung_setzen("rahmen_aktiv", "ja")
assert f.rahmen_an()

a = db.angebot_neu(dict(nummer="A-RK-1", kunde="Klickweg GmbH", datum="2026-11-20", maschine="T11", stange=6000))
db.position_neu(a, dict(pos=10, artikel="RK-10", bezeichnung="Strebe", profil_id="RE 60x40x3",
                        werkstoff_id="S235-10219", laenge=485.0, stueck=100, schneidweg=380, einstiche=4))
ur = ra.aus_angebot(db, a, mengen={"10": 1200})
d = f.rahmen.oeffnen(ur)


def sicht():
    return ra.sicht(db, ur)


# ------------------------------------------------------------------ Vertrag und Status
assert d.vertrag_speichern(werte=dict(jahresbedarf="1.200,5", projekt="Halle 3")) == 2
z = sicht()
assert z["jahresbedarf"] == 1200.5 and z["projekt"] == "Halle 3", (z.get("jahresbedarf"), z.get("projekt"))
assert d.vertrag_speichern(werte=dict(jahresbedarf="1.200,5", projekt="Halle 3")) == 0     # nichts geändert
assert d.vertrag_speichern(werte=dict(min_abruf="viel")) == 0                               # keine Zahl: nichts
assert sicht().get("min_abruf") in (None, "")
d.status_aendern(status=ra.AKTIV)
assert sicht()["status"] == ra.AKTIV
ok("Vertrag: Felder speichern (deutsche Zahl), unverändert = 0, keine Zahl = nichts; Status setzen")

# ------------------------------------------------------------------ Positionen
d.position_neu(werte=dict(pos="20", bezeichnung="Halter", menge=600))
assert [p["pos"] for p in sicht()["positionen"]] == ["10", "20"] and d.pos_t.rowCount() == 2
p20 = next(p for p in d.k["positionen"] if p["pos"] == "20")
d.position_feld("preis", 4.25, pos=p20)
d.position_feld("kg_teil", 0.8, pos=p20)
d.pos_t.setCurrentCell(1, 0)
d.position_feld("menge", 700)
p20 = next(p for p in sicht()["positionen"] if p["pos"] == "20")
assert (p20["preis"], p20["kg_teil"], p20["menge"]) == (None, 0.8, 700), p20      # aktiv: Preis nie still
d.status_aendern(status=ra.ENTWURF)
d.position_feld("preis", 4.25, pos=p20)
assert next(p for p in sicht()["positionen"] if p["pos"] == "20")["preis"] == 4.25
d.status_aendern(status=ra.AKTIV)
ok("Positionen: ergänzen, Gewicht und Menge (auch über die markierte Zeile) ändern; Vertragspreis im aktiven "
   "Rahmen nur über Vorschlag, im Entwurf direkt")

# ------------------------------------------------------------------ Abrufe
t1 = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
u1 = d.abruf_neu(datum=t1, mengen={"10": 100, "20": 50})
assert u1 and len(sicht()["abrufe"]) == 1 and d.abr_t.rowCount() == 1
plan = d.plan_erzeugen(anzahl=3, erster=(datetime.date.today() + datetime.timedelta(days=60)).isoformat(),
                       intervall=2)
assert len(plan) == 3 and len(sicht()["abrufe"]) == 4
ab = next(x for x in d.k["abrufe"] if x["uid"] == u1)
d.abruf_menge(abruf=ab, mengen={"10": 120, "20": 60})
ab = next(x for x in sicht()["abrufe"] if x["uid"] == u1)
assert ab["mengen"] == {"10": 120, "20": 60}, ab["mengen"]
t2 = (datetime.date.today() + datetime.timedelta(days=35)).isoformat()
d.abruf_verschieben(abruf=ab, datum=t2)
assert next(x for x in sicht()["abrufe"] if x["uid"] == u1)["datum"] == t2
d.abruf_status(ra.ABGERUFEN, abruf=next(x for x in d.k["abrufe"] if x["uid"] == u1))
assert next(x for x in sicht()["abrufe"] if x["uid"] == u1)["status"] == ra.ABGERUFEN
zweiter = next(x for x in d.k["abrufe"] if x["uid"] == plan[0])
d.abruf_stornieren(abruf=zweiter, grund="Kunde verschiebt Projekt")
st = next(x for x in sicht()["abrufe"] if x["uid"] == plan[0])
assert st["status"] == ra.STORNIERT and "verschiebt" in (st.get("storno_grund") or ""), st
d.abruf_liefern(abruf=next(x for x in d.k["abrufe"] if x["uid"] == u1), lieferschein="LS-RK-1")
gel = next(x for x in sicht()["abrufe"] if x["uid"] == u1)
assert gel["status"] == ra.GELIEFERT, gel
assert next(x for x in d.k["abrufe"] if x["uid"] == u1)["geliefert_menge"] == 180
d.abruf_status(ra.ABGESCHLOSSEN_A, abruf=gel)
assert next(x for x in sicht()["abrufe"] if x["uid"] == u1)["status"] == ra.ABGESCHLOSSEN_A
ok("Abrufe: anlegen, Plan mit 3 Abrufen, Menge ändern, verschieben, abgerufen, stornieren mit Grund, liefern, "
   "abschließen")

# ------------------------------------------------------------------ Preisbindung, Vorschlag ablehnen
d.b_anteil.setValue(40)
d.b_schwelle.setValue(5)
d.b_termine.setText("2027-06-30; 2027-12-31")
d.bindung_speichern()
pb = sicht().get("preisbindung") or {}
assert pb.get("anteil") == 40 and pb.get("schwelle") == 5 and pb.get("pruef_termine") == ["2027-06-30", "2027-12-31"], pb
assert d.berechnen() is None and "nicht im Angebot" in d.empf.text()      # Pos. 20 von Hand: klare Meldung
# Preisvorschlag ablehnen: zweiter Rahmen nur mit Positionen aus dem Angebot
ur2 = ra.aus_angebot(db, a, mengen={"10": 1200})
d2 = f.rahmen.oeffnen(ur2)
assert d2.plan_erzeugen(anzahl=4, erster=t1, intervall=1)
assert d2.berechnen() and d2.preise_uebernehmen() == 1 and d2.festschreiben()
d2.status_aendern(status=ra.AKTIV)
assert d2.auswirkung(faktor=1.2)
vid = d2.vorschlagen()
assert vid and any(v["uid"] == vid and v["status"] == "offen" for v in ra.sicht(db, ur2)["vorschlaege"])
preis_vorher = ra.sicht(db, ur2)["positionen"][0]["preis"]
d2.ablehnen()
assert next(v for v in ra.sicht(db, ur2)["vorschlaege"] if v["uid"] == vid)["status"] != "offen"
assert ra.sicht(db, ur2)["positionen"][0]["preis"] == preis_vorher                # Vertragspreis bleibt
ok("Preisbindung speichern (Anteil, Schwelle, Prüftermine); Berechnen mit Handposition meldet den Grund; "
   "Preisvorschlag ablehnen lässt den Vertragspreis stehen")

# ------------------------------------------------------------------ Material und Lose
d.material_kauf(kg=250.0, eur=410.0, lieferant="Stahl Muster")
d.material_verbrauch(kg=90.0)
m = d.k["material"]
assert d.mat_t.rowCount() == 2, d.mat_t.rowCount()
assert (m["gekauft_kg"], m["gekauft_eur"], m["verbraucht_kg"], m["bestand_kg"]) == (250.0, 410.0, 90.0, 160.0), m
assert abs(m["bestand_eur"] - 160.0 * 410.0 / 250.0) < 0.01                       # Bestand zum Einkaufspreis
n = d2.lose_anlegen()
lose = ra.sicht(db, ur2).get("lose") or []
assert n and lose, (n, lose)
d2.los_fertig(los=lose[0])
assert next(x for x in ra.sicht(db, ur2)["lose"] if x["uid"] == lose[0]["uid"])["status"] != "geplant"
ok("Material: Kauf und Verbrauch erfassen; Lose anlegen und ein Los als gefertigt melden")

print("test_klickweg_rahmen OK")
from qt_beenden import beenden  # noqa: E402

beenden()
