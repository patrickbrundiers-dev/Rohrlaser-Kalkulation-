"""Gewinde als eigene Zusatzarbeitszeilen mit Zeiten (Plan Patrick 16.12.2026, Freigabe „Alle Empfehlungen“):
- Zeitmodell: (Grundzeit + Länge × 2 × 60 ÷ (Steigung × Drehzahl)) × Werkstofffaktor, Länge = Wand (formen × Kragen)
- Gewindeliste: aus Gewinde geprüft + Bohrbild abgeleitet (Flowdrill = formen), gespeicherte Angaben bleiben
- Preis bleibt € je Stück: Gewindezeit an/aus ändert keinen Preis, nur die Zeiten
- Snapshots ohne Merker rechnen ohne Gewindezeit; ältere Gewinde-Zeilen ohne Drehzahl gelten nicht als geändert
- Schema 115: Drehzahlen vorbelegt, Arbeitsschritt Gewinde Personal + parallel

Aufruf: python tests/test_gewinde_zeit.py
"""
import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))

import beispiel_angebot  # noqa: E402
from rohrlaser import bohrbild, gewinde as gw, rechnen  # noqa: E402
from rohrlaser.datenbank import SCHEMA_VERSION, Datenbank  # noqa: E402


def ok(t):
    print("OK    ", t)


def nah(a, b, tol=1e-9):
    return abs(a - b) <= tol


# --- Zeitmodell --------------------------------------------------------------------------------------------------
TAB = [dict(gewinde="M6", kernloch=5.0, preis=0.9, drehzahl_schneiden=400, drehzahl_formen=1500),
       dict(gewinde="M8", kernloch=6.8, preis=1.1, drehzahl_schneiden=300, drehzahl_formen=1200),
       dict(gewinde="M10", kernloch=8.5, preis=1.3)]
z8 = dict(groesse="M8", anzahl=4, verfahren=gw.SCHNEIDEN)
assert nah(gw.zeit_je_gewinde(z8, 3.0, "Stahl", None, TAB, {}), 8 + 3 * 120 / (1.25 * 300))
assert nah(gw.zeit_je_gewinde(dict(z8, verfahren=gw.FORMEN, groesse="M6"), 3.0, "Stahl", None, TAB, {}),
           6 + 6 * 120 / (1.0 * 1500))
assert nah(gw.zeit_je_gewinde(z8, 3.0, "Edelstahl", None, TAB, {}), (8 + 3 * 120 / 375) * 1.6)
assert nah(gw.zeit_je_gewinde(z8, 3.0, "Aluminium", None, TAB, {}), (8 + 3 * 120 / 375) * 0.7)
assert nah(gw.zeit_je_gewinde(z8, 3.0, None, "1.4301", TAB, {}), (8 + 3 * 120 / 375) * 1.6)   # Blech: Name
assert nah(gw.zeit_je_gewinde(dict(z8, zeit=12.5), 3.0, "Stahl", None, TAB, {}), 12.5)           # von Hand
assert nah(gw.zeit_je_gewinde(dict(z8, laenge=10), 3.0, "Stahl", None, TAB, {}), 8 + 10 * 120 / 375)
# M10 ohne Drehzahl in der Tabelle: Richtwert 250 1/min
assert nah(gw.zeit_je_gewinde(dict(z8, groesse="M10"), 4.0, "Stahl", None, TAB, {}), 8 + 4 * 120 / (1.5 * 250))
einst = dict(gewinde_grund_schneiden=10.0, gewinde_faktor_edelstahl=2.0)
assert nah(gw.zeit_je_gewinde(z8, 3.0, "Edelstahl", None, TAB, einst), (10 + 3 * 120 / 375) * 2.0)
ok("Zeitmodell: Grundzeit + Länge ÷ Steigung ÷ Drehzahl × Werkstoff; formen mit Kragen; Hand und Richtwert gehen")

# --- Gewindeliste ------------------------------------------------------------------------------------------------
bild = [dict(art="Fließloch", d=5.4, anzahl=2, status=bohrbild.BESTAETIGT, gewinde="M6"),
        dict(art="Bohrung", d=6.8, anzahl=2, status=bohrbild.BESTAETIGT, gewinde="M8")]
p = dict(gewinde="4xM8; 2xM6", bohrbild=bohrbild.schreiben(bild))
li = gw.liste(p, TAB)
assert [(z["groesse"], z["anzahl"], z["verfahren"], z["quelle"]) for z in li] == [
    ("M8", 2, gw.SCHNEIDEN, gw.BOHRBILD), ("M8", 2, gw.SCHNEIDEN, gw.HAND), ("M6", 2, gw.FORMEN, gw.BOHRBILD)], li
assert gw.text(li) == "4xM8; 2xM6"
assert gw.liste(dict(gewinde="3xM8"), TAB, dict(gewinde_verfahren="formen"))[0]["verfahren"] == gw.FORMEN
assert gw.liste(dict(gewinde=None), TAB) == [] and gw.liste(dict(gewinde="2xM99"), TAB) == []
ok("Gewindeliste aus Gewinde geprüft + Bohrbild: Flowdrill = formen, Rest Bohrbild/Hand, Standardverfahren")

# gespeichert und passend: gilt so; Text geändert: neu abgeleitet, Angaben je (Größe, Verfahren) bleiben
gesp = [dict(groesse="M8", anzahl=4, verfahren=gw.FORMEN, laenge=6.0, preis=1.5, quelle=gw.HAND),
        dict(groesse="M6", anzahl=2, verfahren=gw.SCHNEIDEN, zeit=20.0, nach_schweissen=True)]
p2 = dict(gewinde="4xM8; 2xM6", gewinde_liste=gw.schreiben(gesp))
li2 = gw.liste(p2, TAB)
assert [(z["groesse"], z["verfahren"], z["laenge"], z["zeit"], z["nach_schweissen"]) for z in li2] == [
    ("M8", gw.FORMEN, 6.0, None, False), ("M6", gw.SCHNEIDEN, None, 20.0, True)]
li3 = gw.liste(dict(p2, gewinde="6xM8"), TAB)
assert [(z["groesse"], z["anzahl"], z["verfahren"], z["laenge"], z["preis"]) for z in li3] == [
    ("M8", 6, gw.FORMEN, 6.0, 1.5)], li3
assert gw.lesen(gw.schreiben(li2)) == li2 and gw.schreiben([]) is None and gw.lesen("kaputt") == []
assert rechnen.gewinde_preise_position(p2) == {"M8": 1.5}
assert rechnen.gewinde_preis(p2["gewinde"], TAB, rechnen.gewinde_preise_position(p2)) == 4 * 1.5 + 2 * 0.9
ok("Gespeicherte Liste: gilt bei gleicher Anzahl, sonst Angaben übernommen; Preis von Hand je Größe")

assert gw.preis_unter_zeit([dict(groesse="M8", zeit_s=36.0)], {"M8": 0.5}, 60.0) == [("M8", 0.5, 0.6)]
assert gw.preis_unter_zeit([dict(groesse="M8", zeit_s=36.0)], {"M8": 0.6}, 60.0) == []
ok("Hinweis: Preis je Gewinde unter Zeit × Stundensatz")

# --- Datenbank und Kalkulation -----------------------------------------------------------------------------------
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
assert SCHEMA_VERSION >= 115
g8 = next(z for z in db.zeilen("gewinde") if z["gewinde"] == "M8")
assert (g8["drehzahl_schneiden"], g8["drehzahl_formen"]) == (300, 1200), g8
schritt = next(z for z in db.zeilen("arbeitsschritte") if z["schritt"] == "Gewinde")
assert (schritt["art"], schritt["parallel"]) == ("Personal", "ja"), schritt
assert db.einstellung("gewinde_zeiten") == "ja"
# Hebung einer älteren Datei: leere Drehzahlen bekommen den Richtwert, eigene bleiben; Gewinde-Schritt vom Vorgabestand
with db.con:
    db.con.execute("UPDATE gewinde SET drehzahl_schneiden=NULL, drehzahl_formen=NULL")
    db.con.execute("UPDATE gewinde SET drehzahl_schneiden=222 WHERE gewinde='M6'")
    db.con.execute("UPDATE arbeitsschritte SET art='Maschine', parallel='nein' WHERE schritt='Gewinde'")
    db._gewinde_zeiten_ergaenzen()
g = {z["gewinde"]: z for z in db.zeilen("gewinde")}
assert (g["M8"]["drehzahl_schneiden"], g["M6"]["drehzahl_schneiden"], g["M6"]["drehzahl_formen"]) == (300, 222, 1500)
schritt = next(z for z in db.zeilen("arbeitsschritte") if z["schritt"] == "Gewinde")
assert (schritt["art"], schritt["parallel"]) == ("Personal", "ja"), schritt
ok("Schema 115: Drehzahlen vorbelegt, Arbeitsschritt Gewinde Personal + parallel, Gewindezeiten an")

a = db.angebot_neu(dict(beispiel_angebot.KOPF, nummer=None))
for p in beispiel_angebot.POSITIONEN:
    db.position_neu(a, dict(p, gewinde="2xM8" if p["pos"] in (30, 40) else None))
kopf, pos = db.angebot(a), db.positionen(a)
k, tab = db.kontext(), db.tabellen()
erg = rechnen.optimieren(kopf, pos, k, tab, db.einstellungen())


def kalk(**einst):
    e = dict(rechnen.einstellungen_angebot(kopf, db.einstellungen()), **einst)
    return rechnen.kalkulation(kopf, pos, erg, k, tab, e)


zl_an, su_an = kalk()
zl_aus, su_aus = kalk(gewinde_zeiten="nein")
PREIS = ("preis_teil", "preis_position", "herstell_teil", "selbst_teil", "gewinde_teil", "laser_teil",
         "zuschlag_fertigung_teil", "gewinn_teil")
for z1, z0 in zip(zl_an, zl_aus):
    if z1 is None:
        continue
    assert all(z1[n] == z0[n] for n in PREIS), [(n, z1[n], z0[n]) for n in PREIS if z1[n] != z0[n]]
for n in ("verkauf", "selbst", "gewinn", "gewinde"):
    assert su_an[n] == su_aus[n], n
mit = [z for z in zl_an if z and z["pos"] in (30, 40)]
ohne = [z for z in zl_an if z and z["pos"] not in (30, 40)]
assert all(nah(z["gewindezeit"], 2 * (8 + 3 * 120 / 375)) for z in mit), [z["gewindezeit"] for z in mit]
assert all(z["gewindezeit"] == 0 for z in ohne) and all(z and z["gewindezeit"] == 0 for z in zl_aus if z)
gz = next(z for z in su_an["zeiten"] if z["schritt"] == "Gewinde")
soll = sum(z["gewindezeit"] * z["stueck"] for z in mit) / 60
assert nah(gz["gesamt_min"], soll) and gz["kosten"] == 0 and gz["art"] == "Personal" and gz["parallel"], gz
assert "nur Zeit" in gz["formel"]
ok(f"Kalkulation: Gewindezeit {soll:.1f} min (Personal, parallel), Preise bitgleich mit und ohne Gewindezeit")

# Rüstzeit je Position: einmal je Position, auf die Stückzahl umgelegt
zl_r, _ = kalk(gewinde_ruest_min=5.0)
for z, z_ in zip(mit, [z for z in zl_r if z and z["pos"] in (30, 40)]):
    assert nah(z_["gewindezeit"], z["gewindezeit"] + 300 / z["stueck"]), (z_["gewindezeit"], z["gewindezeit"])
p30 = next(p for p in pos if p["pos"] == 30)
alle_bg = dict(p30, gewinde_liste=json.dumps([dict(groesse="M8", anzahl=2, verfahren="schneiden",
                                                    nach_schweissen=True)]))
t_r = dict(tab, einstellungen=dict(db.einstellungen(), gewinde_ruest_min=5.0))
t_0 = dict(tab, einstellungen=dict(db.einstellungen(), gewinde_ruest_min=0.0))
assert gw.zeit_teil(alle_bg, k, t_r) == 0
assert nah(gw.nach_schweissen_s(alle_bg, k, t_r), gw.nach_schweissen_s(alle_bg, k, t_0) + 300 / p30["stueck"])
ok("Rüstzeit Gewinde je Position auf die Stückzahl umgelegt; alle Gewinde nach dem Schweißen: Rüstzeit an der BG")

# --- Snapshots ---------------------------------------------------------------------------------------------------
pb = rechnen.preisbasis_aus(kopf, pos, k, tab)
assert pb["einstellungen"]["gewinde_zeiten"] == "ja" and pb["einstellungen"]["gewinde_grund_schneiden"] == 8.0
assert any("drehzahl_schneiden" in z for z in pb["gewinde"])
alt = json.loads(json.dumps(pb))
alt["einstellungen"] = {n: w for n, w in alt["einstellungen"].items() if not n.startswith("gewinde_")}
alt["gewinde"] = [{n: w for n, w in z.items() if n not in rechnen.GEWINDE_ZEIT_FELDER} for z in alt["gewinde"]]
k2, tab2 = rechnen.preisbasis_anwenden(dict(kopf, preisbasis=alt), k, tab)
assert tab2["einstellungen"]["gewinde_zeiten"] == "nein"
assert tab2["gewinde"] is tab["gewinde"], "Snapshot vor den Drehzahlen mit gleichen Preisen: Zeilen der Stammdaten"
assert not [t for t in rechnen.preisbasis_abweichung(dict(kopf, preisbasis=alt), k, tab) if "Gewinde" in t]
k3, tab3 = rechnen.preisbasis_anwenden(dict(kopf, preisbasis=pb), k, tab)
assert tab3["einstellungen"]["gewinde_zeiten"] == "ja"
neu = json.loads(json.dumps(pb))
for z in neu["gewinde"]:
    if z["gewinde"] == "M8":
        z["drehzahl_schneiden"] = 250
assert "Gewinde (Drehzahl für die Zeit) geändert" in rechnen.preisbasis_abweichung(dict(kopf, preisbasis=neu), k, tab)
ok("Snapshot: alte ohne Gewindezeit und ohne Meldung, neue mit Merker; geänderte Drehzahl wird gemeldet")

# --- P6: Bohren, Senken, Flowdrill, Einnietmuttern, Reiben: Zeit je Stück, Preis unverändert ---------------------
pr = next(p for p in pos if p.get("profil_id") and k.profile.get(p["profil_id"], {}).get("wand"))
wand = k.profile[pr["profil_id"]]["wand"]
fak = gw.werkstofffaktor(k.werkstoffe.get(pr["werkstoff_id"], {}).get("kategorie"))
assert nah(gw.zusatz_zeit("Bohren", pr, k, {}), (6 + wand * 60 / 150) * fak)
assert nah(gw.zusatz_zeit("Reiben", pr, k, {}), (6 + wand * 2 * 60 / 150) * fak)
assert nah(gw.zusatz_zeit("Senken", pr, k, dict(zeit_senken_grund=12)), 12 * fak)
assert gw.zusatz_zeit("Entgraten", pr, k, {}) is None and gw.zusatz_zeit("Senken", pr, k, dict(gewinde_zeiten="nein")) is None
mit = dict(pr, zusatz=json.dumps([dict(name="Senken", menge=4), dict(name="Flowdrill", menge=2)]))
e_an = dict(tab, einstellungen=dict(db.einstellungen(), zusatz_stundensatz=0))
w_an = {z["name"]: z for z in rechnen.zusatz_werte(mit, k, e_an)}
w_aus = {z["name"]: z for z in rechnen.zusatz_werte(mit, k, dict(e_an, einstellungen=dict(
    e_an["einstellungen"], gewinde_zeiten="nein")))}
assert nah(w_an["Senken"]["arbeit_s"], 4 * 8 * fak) and nah(w_an["Flowdrill"]["arbeit_s"], 2 * (5 + wand * 60 / 200) * fak)
assert w_aus["Senken"]["arbeit_s"] == 0 and all(w_an[n]["betrag"] == w_aus[n]["betrag"] for n in w_an)
ok("P6: Zeit je Stück für Bohren/Senken/Flowdrill/Einniet/Reiben (Grundzeit + Wand ÷ Vorschub), Preis gleich")
print("Alle Gewindezeit-Tests bestanden.")
