"""C-2026-005 P4: Jede Stufe rechnet als Einzelangebot mit allen eigenen Kopf- und Kalkulationswerten genau wie ein
Angebot mit diesen Werten (Testgruppe A „Gleichheit“ und C „Umfang“ des Konzepts), dazu die allgemeinen
Zusatzarbeiten im Einzelangebot (Entscheidung E6).

Geprüft wird:
1. Je rechenwirksames Feld (Spalten der Stufe und JSON): Preis der Stufe mit dem Wert = Preis des Hauptangebots mit
   demselben Wert, auf den Cent; die zentralen Felder ändern den Preis tatsächlich.
2. Maschine der Stufe mit gespeicherter Zeitbasis: wie ein Angebot, dessen Maschine gewechselt wurde.
3. Allgemeine Zusatzarbeiten: im Einzelangebot die des Hauptangebots ohne abgewählte; Stückpreise der Staffel und
   Prüfsumme bleiben gleich; Zurücksetzen holt alle zurück.
4. Fenster der Stufe: Zusatzarbeit abwählen, speichern, Summenzeile nennt das Einzelangebot mit Zusatzarbeiten.

Fracht je Stufe folgt mit P5 (gemeinsamer Frachtweg).

Aufruf: python tests/test_staffel_einzelangebot_rechnung.py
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
from rohrlaser import rechnen, staffeln, zusatz_global  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
k, tab, e_db = db.kontext(), db.tabellen(), db.einstellungen()
aid = beispiel_angebot.anlegen(db)
kopf, pos = db.angebot(aid), db.positionen(aid)
mz = [dict(id=1000 + i, stufe_id=1, schluessel=s, menge=int(m * 3))
      for i, (s, _, m) in enumerate(staffeln.auswahl(pos)) if m]


def lauf(kopf_, st):
    e = rechnen.einstellungen_angebot(kopf_, rechnen.einstellungen_fest(tab, e_db))
    return {z["schluessel"]: z.get("preis_einheit")
            for z in staffeln.rechnen_alle(kopf_, pos, mz, k, tab, e, stufen_daten=[st])}


def stufe(**w):
    return dict(id=1, nr=1, **w)


basis = lauf(kopf, stufe())
assert basis and all(isinstance(v, (int, float)) for v in basis.values()), basis

# ------------------------------------------------------------------ 1 Gleichheit je Feld
andere_maschine = next(m for m in k.auswahl("maschine") if m != kopf.get("maschine"))
SPALTEN = dict(gewinn=35, zuschlag_fremdleistung=20, ruesten_abmessung=30, pauschale_abmessung=15,
               programmierung_zeit=12, programmierung_kontur=1.5, programmierung_teil=3, faktor_laserzeit=1.3,
               angebotsaufschlag=120, handling_beistellung=0.5, eilzuschlag=15, skonto=3)
JSON = dict(maschine=andere_maschine, stange=12000, gewinn_material=40, aufschlag_blech=30, aufschlag_zukauf=30,
            ruesten_abmessung_eur=80, ruesten_angebot_eur=200, rabatt=10, mindestwert=50000,
            mindestpreis_anwenden="ja", zeugnis_31="ja", verpackung="ja", einmal_zeile="ja", bg_lose="ja",
            muster_darstellung=None, frachtfrei_ab=100, zahlungsziel=14, datum="2026-12-01")
assert set(SPALTEN) == set(staffeln.SPALTEN_EIGEN) - {"fracht"}, set(staffeln.SPALTEN_EIGEN) - set(SPALTEN)
geprueft, wirkt = [], []
for feld, wert in list(SPALTEN.items()) + list(JSON.items()):
    if wert is None:
        continue
    st = stufe(**{feld: wert}) if feld in SPALTEN else stufe(kopf=json.dumps({feld: wert}))
    p_stufe = lauf(kopf, st)
    p_angebot = lauf(dict(kopf, **{feld: wert}), stufe())
    assert p_stufe == p_angebot, (feld, p_stufe, p_angebot)
    geprueft.append(feld)
    if p_stufe != basis:
        wirkt.append(feld)
muss_wirken = {"gewinn", "faktor_laserzeit", "ruesten_abmessung", "angebotsaufschlag", "eilzuschlag", "maschine",
               "stange", "rabatt", "ruesten_abmessung_eur", "ruesten_angebot_eur", "mindestwert"}
assert muss_wirken <= set(wirkt), muss_wirken - set(wirkt)
ok(f"{len(geprueft)} Felder: Stufe = Angebot mit demselben Wert auf den Cent; {len(wirkt)} ändern den Preis "
   f"({', '.join(sorted(wirkt))})")

# ------------------------------------------------------------------ 2 Maschine mit Zeitbasis
zb = db.zeitbasis_vorgabe(kopf.get("maschine"))
k_zb = dict(kopf, zeitbasis=zb)
p_stufe = lauf(k_zb, stufe(kopf=json.dumps({"maschine": andere_maschine})))
zb2 = dict(zb, maschine=db.zeitbasis_vorgabe(andere_maschine)["maschine"])      # wie angebot_aendern
p_angebot = lauf(dict(k_zb, maschine=andere_maschine, zeitbasis=zb2), stufe())
assert p_stufe == p_angebot, (p_stufe, p_angebot)
ok("Maschine der Stufe mit gespeicherter Zeitbasis = Angebot nach Maschinenwechsel")

# ------------------------------------------------------------------ 3 Allgemeine Zusatzarbeiten (E6)
e1 = zusatz_global.neu("Verpackung Sonder", 1, "pauschal", 45.0)
e2 = zusatz_global.neu("Prüfprotokoll", 2, "Stück", 30.0)
k_z = dict(kopf, zusatz={zusatz_global.SCHLUESSEL: [e1, e2]})
st_alle, st_ohne = stufe(), stufe(kopf=json.dumps({staffeln.ZUSATZ_AUS: [e2["id"]]}))
assert [e["id"] for e in staffeln.stufe_zusatz(k_z, st_alle)] == [e1["id"], e2["id"]]
assert [e["id"] for e in staffeln.stufe_zusatz(k_z, st_ohne)] == [e1["id"]]
assert zusatz_global.liste(staffeln.stufe_kontext(k_z, st_ohne)) == [e1]
assert zusatz_global.liste(staffeln.stufe_kontext(k_z, st_alle)) == [e1, e2]
assert staffeln.stufe_zusatz_zeilen(k_z, st_ohne, 1000)[1] == 45.0
assert staffeln.stufe_zusatz_zeilen(k_z, st_alle, 1000)[1] == 105.0
assert staffeln.ZUSATZ_AUS not in staffeln.stufe_kopf(k_z, st_ohne)
assert lauf(k_z, st_ohne) == lauf(k_z, st_alle) == lauf(kopf, stufe())        # Stückpreise ohne Zusatzarbeiten
e = rechnen.einstellungen_angebot(k_z, rechnen.einstellungen_fest(tab, e_db))
assert staffeln.kennung(k_z, pos, mz, k, tab, e, stufen_daten=[st_ohne]) == \
    staffeln.kennung(k_z, pos, mz, k, tab, e, stufen_daten=[st_alle])
spalten, js = staffeln.zuruecksetzen_werte(st_ohne)
assert js == {staffeln.ZUSATZ_AUS: None} and not spalten
ok("allgemeine Zusatzarbeiten: im Einzelangebot ohne abgewählte, Stückpreise und Prüfsumme unverändert, "
   "Zurücksetzen holt sie zurück")

# ------------------------------------------------------------------ 4 Fenster der Stufe
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from rohrlaser.staffel_seite import StufeDialog, eigene_werte  # noqa: E402

app = QApplication.instance() or QApplication([])
db.zusatz_setzen(aid, zusatz_global.SCHLUESSEL, [e1, e2])
fenster = Hauptfenster(db, tmp, stumm=True)
s = fenster.angebot_oeffnen(aid)
assert s.optimieren()
seite = s.st_seite
sid = seite.aus_angebot()
s.staffelpreise_rechnen()
st_d = next(x for x in seite.modell.daten if x["id"] == sid)
d = StufeDialog(seite, st_d)
assert set(d.daten_seite.zusatz) == {e1["id"], e2["id"]} and all(cb.isChecked() for cb in d.daten_seite.zusatz.values())
assert "zzgl. 2 allgemeine Zusatzarbeiten 105,00 €" in d.summenzeile.text(), d.summenzeile.text()
d.daten_seite.zusatz[e2["id"]].setChecked(False)
assert d.uebernehmen()
st_d = next(x for x in seite.modell.daten if x["id"] == sid)
assert staffeln.kopf_werte(st_d) == {staffeln.ZUSATZ_AUS: [e2["id"]]}
assert "ohne 1 allgemeine Zusatzarbeit" in eigene_werte(st_d)
assert "zzgl. 1 allgemeine Zusatzarbeit 45,00 €" in d.summenzeile.text(), d.summenzeile.text()
assert not d.daten_seite.zusatz[e2["id"]].isChecked()
ok("Fenster der Stufe: Zusatzarbeit abwählen, gespeichert, Summenzeile nennt das Einzelangebot mit Zusatzarbeiten")

print("\nAlle Prüfungen bestanden.")
