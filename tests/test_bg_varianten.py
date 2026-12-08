"""Fertigungsvarianten und Fertigungsfolge der Schweißbaugruppe (bg_prozess, Patrick 01.12.2026, Paket 1).

Testbaugruppe: Abnahme-Rahmen R1 (tests/beispiel_baugruppe.py, Handrechnung eigen 114,00 €, fremd 15,00 € Verzinken)
plus zwei Arbeitsgänge, damit jede Variante etwas anderes enthält:
  a7 „Bohren nach dem Schweißen“  60 €/h × 5 min = 5,00 €   (Mechanik)
  a8 „Nähte bündig schleifen“     60 €/h × 3 min = 3,00 €   (Nachbearbeitung, nur mit Oberfläche)
Handrechnung je Baugruppe (eigen / fremd):
  ohne Variante (wie bisher)  122 / 15    A roh 114 / 0    B mechanisch 119 / 0    C Oberfläche 117 / 15    D 122 / 15
V1 Prozessgruppen aus dem Namen, V2 Varianten A–D (Handrechnung, Original unverändert, D = ohne Variante bitgleich),
V3 Reihenfolge-Prüfung, V4 Fremdleistung ohne Preis meldet statt 0 €, V5 eigene Varianten, V6 Einzelteile ohne
Oberfläche, V7 Vergleich und Mengen 1–100 mit der vollen Angebotskalkulation (Datenbank), A = günstigste, offen nie.
"""
import copy
import json
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import beispiel_baugruppe as bsp  # noqa: E402
from rohrlaser import baugruppe, bg_prozess  # noqa: E402

SAETZE = {"Schweißen": 75.0}


def nah(a, b, text="", eps=1e-6):
    assert abs(float(a) - float(b)) < eps, f"{text}: {a} != {b}"


def ok(text):
    print("OK    ", text)


def testgruppe():
    g = bsp.rahmen()
    g["arbeitsgaenge"] += [dict(id="a7", knoten="", name="Bohren nach dem Schweißen", satz=60, zeit_min=5, menge=1),
                           dict(id="a8", knoten="", name="Nähte bündig schleifen", satz=60, zeit_min=3, menge=1,
                                nur_oberflaeche=True)]
    return g


def pos(g, stueck=2):
    return dict(stueck=stueck, baugruppe=baugruppe.speichern(g))


# ------------------------------------------------------------------ V1 Prozessgruppen
G = bg_prozess
erwartet = {"Vorrichten": G.SCHWEISSEN, "Heften": G.SCHWEISSEN, "Schleifen": G.NACHARBEIT, "Verputzen": G.NACHARBEIT,
            "Richten": G.NACHARBEIT, "Beizen": G.NACHARBEIT, "Bohren": G.MECHANIK, "Gewindeschneiden": G.MECHANIK,
            "CNC-Fräsen Anschraubfläche": G.MECHANIK, "Strahlen (Fremd)": G.OB_VOR, "Gleitschleifen": G.OB_VOR,
            "Verzinken (Fremd)": G.OBERFLAECHE, "Pulverbeschichten (Fremd)": G.OBERFLAECHE, "KTL": G.OBERFLAECHE,
            "Prüfen": G.PRUEFUNG, "Farbeindringprüfung": G.PRUEFUNG, "Montage": G.ABSCHLUSS, "Verpacken": G.ABSCHLUSS,
            "Vorrichtung": G.SCHWEISSEN, "Programmierung Roboter": G.SCHWEISSEN}
for name, g in erwartet.items():
    assert G.gruppe(dict(name=name)) == g, (name, G.gruppe(dict(name=name)), g)
assert G.gruppe(dict(name="Bohren", gruppe=G.OBERFLAECHE)) == G.OBERFLAECHE      # von Hand gewählt geht vor
assert G.gruppe(dict(name="Bohren", gruppe="quatsch")) == G.MECHANIK
ok(f"V1 Prozessgruppen: {len(erwartet)} Namen richtig zugeordnet, Gruppe von Hand geht vor")

# ------------------------------------------------------------------ V2 Varianten A–D
g = testgruppe()
ohne = baugruppe.rechnen(pos(g), bsp.KENNWERTE, SAETZE)
nah(ohne["eigen"], 122, "ohne Variante eigen")
nah(ohne["fremd"], 15, "ohne Variante fremd")
assert ohne["variante"] == "" and ohne["inaktiv"] == []
soll = {"A": (114, 0), "B": (119, 0), "C": (117, 15), "D": (122, 15)}
vorher = json.dumps(g, sort_keys=True)
for vid, (e, f) in soll.items():
    gv = dict(copy.deepcopy(g), variante=vid)
    r = baugruppe.rechnen(pos(gv), bsp.KENNWERTE, SAETZE)
    nah(r["eigen"], e, f"{vid} eigen")
    nah(r["fremd"], f, f"{vid} fremd")
    nah(r["einmal_gesamt"], bsp.EINMAL, f"{vid} Einmalkosten bleiben")
    assert r["variante"].startswith(vid)
assert json.dumps(g, sort_keys=True) == vorher, "Variante darf die Baugruppe nicht ändern"
d = baugruppe.rechnen(pos(dict(copy.deepcopy(g), variante="D")), bsp.KENNWERTE, SAETZE)
assert [z["kosten"] for z in d["zeilen"]] == [z["kosten"] for z in ohne["zeilen"]], "D = alle Arbeitsgänge, bitgleich"
a = baugruppe.rechnen(pos(dict(copy.deepcopy(g), variante="A")), bsp.KENNWERTE, SAETZE)
assert set(a["inaktiv"]) == {"a5", "a7", "a8"}, a["inaktiv"]
# Rahmen ohne neue Arbeitsgänge: ohne Variante genau die Handrechnung von bisher (keine Änderung bestehender Preise)
r0 = baugruppe.rechnen(pos(bsp.rahmen()), bsp.KENNWERTE, SAETZE)
nah(r0["eigen"], bsp.EIGEN, "Rahmen R1 eigen wie bisher")
nah(r0["fremd"], bsp.FREMD, "Rahmen R1 fremd wie bisher")
assert r0["warnungen"] == [] and r0["reihenfolge"] == []
ok("V2 Varianten A–D: 114/0, 119/0, 117/15, 122/15 € je BG (Handrechnung), Einmalkosten gleich, Original unverändert, "
   "D = ohne Variante bitgleich")

# ------------------------------------------------------------------ V3 Reihenfolge
g3 = testgruppe()
g3["arbeitsgaenge"].append(dict(id="a9", name="Bohren Nachtrag", satz=60, zeit_min=1))       # nach dem Verzinken
w = G.reihenfolge_pruefen(g3)
assert [x["ag"] for x in w] == ["a7", "a8", "a9"], w      # Bohren, Schleifen, Bohren nach dem Verzinken
assert "Nachbeschichtung" in w[0]["text"] and "beschädigt" in w[1]["text"]
g3["arbeitsgaenge"][-1]["reihenfolge_ok"] = True
assert [x["ag"] for x in G.reihenfolge_pruefen(g3)] == ["a7", "a8"]
neu = G.reihenfolge_vorschlag(g3)
assert [G.RANG[G.gruppe(x)] for x in neu] == sorted(G.RANG[G.gruppe(x)] for x in neu)
g3["arbeitsgaenge"] = neu
assert G.reihenfolge_pruefen(g3) == []
assert G.reihenfolge_pruefen(g3, G.variante(g3, "A")) == []
ok("V3 Reihenfolge: Schleifen/Bohren nach Verzinken gemeldet, 'bewusst so' schweigt, Vorschlag sortiert nach Gruppe")

# ------------------------------------------------------------------ V4 fehlender Preis
g4 = testgruppe()
g4["arbeitsgaenge"].append(dict(id="b1", name="Pulverbeschichten (Fremd)", fremd=True, menge=2.5))
r4 = baugruppe.rechnen(pos(g4), bsp.KENNWERTE, SAETZE)
assert any("Pulverbeschichten" in t and "Preis fehlt" in t for t in r4["warnungen"]), r4["warnungen"]
nah(r4["fremd"], 15, "ohne Preis kein Betrag, aber Warnung")
g4["arbeitsgaenge"].append(dict(id="b2", name="Bohren Ø12", satz=60))          # Mechanik ohne Zeit
r4 = baugruppe.rechnen(pos(g4), bsp.KENNWERTE, SAETZE)
assert any("Bohren Ø12" in t for t in r4["warnungen"])
a4 = baugruppe.rechnen(pos(dict(g4, variante="A")), bsp.KENNWERTE, SAETZE)
assert a4["warnungen"] == [], "in Variante A sind beide nicht enthalten"
assert G.status(r4)[0] == G.OFFEN and G.status(a4)[0] == G.GEPRUEFT
ok("V4 Fremdleistung/Mechanik ohne Preis: Warnung 'Preis fehlt' statt stiller 0 €, Status offen")

# ------------------------------------------------------------------ V5 eigene Varianten
g5 = testgruppe()
v = G.neue_variante(g5, "geschweißt + gebohrt, extern verzinkt", mech=True, ob=False, an={"a5": True})
assert v["id"] == "E1" and [x["id"] for x in G.varianten(g5)] == ["A", "B", "C", "D", "E1"]
r5 = baugruppe.rechnen(pos(dict(g5, variante="E1")), bsp.KENNWERTE, SAETZE)
nah(r5["eigen"], 119, "E1 eigen")
nah(r5["fremd"], 15, "E1 fremd (Verzinken einzeln an)")
g5["varianten"].append(dict(id="A", name="überschreibt A?", mech=True, ob=True))
assert G.variante(g5, "A")["name"].startswith("A – geschweißt roh"), "Standardvariante nie überschrieben"
g5["variante"] = "E1"
assert G.variante_entfernen(g5, "E1") and "variante" not in g5
assert not G.variante_entfernen(g5, "A")
ok("V5 eigene Variante E1 (Mechanik + Verzinken einzeln): 119/15 €; Standardvarianten bleiben, Entfernen setzt zurück")

# ------------------------------------------------------------------ V6/V7 mit Datenbank: Einzelteile und Vergleich
from PySide6.QtWidgets import QApplication  # noqa: E402

import feste_zeiten  # noqa: E402
from rohrlaser import rechnen, satz_varianten  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402

app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
feste_zeiten.setzen(db)
db.einstellung_setzen("aufschlag_blech", None)
db.einstellung_setzen("aufschlag_zukauf", None)
fenster = Hauptfenster(db, tmp, stumm=True)
ang = bsp.anlegen(db)
s = fenster.angebot_oeffnen(ang)
assert s.optimieren()
kopf, positionen, k, tab, einst = s.kopf, s.positionen, s.k, s.tabellen, s.einst
bi = next(i for i, p in enumerate(positionen) if baugruppe.lesen(p.get("baugruppe")))
positionen = list(positionen)
positionen[bi] = dict(positionen[bi], baugruppe=baugruppe.speichern(testgruppe()))
# Oberfläche als Zusatzarbeit am Rohr (Einzelteil): gehört in Varianten ohne Oberfläche nicht dazu
tab = dict(tab, zusatzarbeiten=list(tab.get("zusatzarbeiten") or ()) + [
    dict(name="Pulvern Teil", art="€/Stück", preis=4.0, kategorie=satz_varianten.OBERFLAECHE, aktiv="ja")])
ri = next(i for i, p in enumerate(positionen) if p.get("artikel") == "Rohr")
positionen[ri] = dict(positionen[ri], zusatz=json.dumps([dict(name="Pulvern Teil", art="€/Stück", preis=4.0, menge=1)]))
saetze = rechnen.stundensaetze(tab)
erg = rechnen.optimieren(kopf, positionen, k, tab, einst)
assert G.teile_angleichen(positionen, tab) is positionen, "ohne übernommene Variante unverändert"
pa = G.mit_variante(positionen, bi, "A", tab)
assert G.teile_oberflaeche(pa, tab) == [] and G.teile_oberflaeche(positionen, tab)[0][0] == ri
pc = G.mit_variante(positionen, bi, "C", tab)
assert G.teile_oberflaeche(pc, tab)[0][0] == ri, "C behält die Oberfläche der Teile"
z_ohne, _ = rechnen.kalkulation(kopf, positionen, erg, k, tab, einst)
z_a, _ = rechnen.kalkulation(kopf, pa, erg, k, tab, einst)
assert z_a[ri]["preis_teil"] < z_ohne[ri]["preis_teil"], "Variante A: Rohr ohne Pulvern"
ok(f"V6 Einzelteile: Variante A rechnet das Rohr ohne Oberflächen-Zusatzarbeit "
   f"({z_ohne[ri]['preis_teil']:.2f} → {z_a[ri]['preis_teil']:.2f} €), C mit; ohne Variante unverändert")

vg = G.vergleich(positionen, bi, tab, saetze, k, kopf, erg, einst)
assert [x["id"] for x in vg] == ["A", "B", "C", "D"]
pr = {x["id"]: x["preis"] for x in vg}
assert all(p_ is not None for p_ in pr.values()), pr
assert pr["A"] < pr["B"] < pr["D"] and pr["A"] < pr["C"] < pr["D"], pr
z_d, _ = rechnen.kalkulation(kopf, G.mit_variante(positionen, bi, "D", tab), erg, k, tab, einst)
from rohrlaser import bg_kosten  # noqa: E402
nah(pr["D"], bg_kosten.uebersicht(positionen, z_ohne, bi)["verkauf"], "D = Angebot ohne Variante", 1e-6)
assert next(x for x in vg if x["guenstigste"])["id"] == "A"
assert next(x for x in vg if x["id"] == "A")["diff"] == 0
nah(next(x for x in vg if x["id"] == "B")["eigen"], 119, "B eigen im Vergleich")
gk = next(x for x in vg if x["id"] == "C")["gruppen"]
nah(gk[G.OBERFLAECHE]["fremd"], 15, "C Oberfläche fremd")
nah(gk[G.MECHANIK]["eigen"], 0, "C ohne Mechanik")
# Variante mit fehlendem Preis ist nie die günstigste
g7 = testgruppe()
g7["arbeitsgaenge"].append(dict(id="b1", name="Pulverbeschichten (Fremd)", fremd=True, menge=2.5))
p7 = list(positionen)
p7[bi] = dict(p7[bi], baugruppe=baugruppe.speichern(g7))
vg7 = G.vergleich(p7, bi, tab, saetze, k, kopf, erg, einst)
st = {x["id"]: x["status"] for x in vg7}
assert st["C"] == G.OFFEN and st["D"] == G.OFFEN and st["A"] != G.OFFEN, st
assert not next(x for x in vg7 if x["id"] == "C")["guenstigste"]
ok("V7 Vergleich mit Angebotskalkulation: " + ", ".join(f"{i} {p_:.2f} €" for i, p_ in pr.items())
   + "; D = Angebot ohne Variante, A günstigste, Variante mit fehlendem Preis offen und nie günstigste")

mz = G.staffel(kopf, positionen, k, tab, einst, bi, ["A", "D"], mengen=(1, 2, 10))
assert all(mz[v_][m] is not None for v_ in mz for m in (1, 2, 10)), mz
assert mz["A"][1] > mz["A"][10] and mz["D"][1] > mz["D"][10], mz
nah(mz["D"][2], pr["D"], "Menge 2 (= Angebot) gleich Vergleich", 0.01)
assert mz["A"][10] < mz["D"][10]
ok("V8 Mengen 1/2/10 je Variante als Mengenlauf: Preis fällt mit der Menge, Menge 2 = Angebotspreis")
# ------------------------------------------------------------------ V9 Editor: Reiter Fertigungsvarianten
from rohrlaser.baugruppe_dialog import BaugruppeDialog  # noqa: E402

s.positionen[bi] = dict(s.positionen[bi], baugruppe=baugruppe.speichern(testgruppe()))
d = BaugruppeDialog(s, s.positionen[bi], s.positionen, s.tabellen, rechnen.stundensaetze(s.tabellen))
d.reiter.setCurrentIndex(d._var_reiter)             # Wechsel auf den Reiter rechnet den Vergleich
assert d.var_tab.rowCount() == 4 and d._var_erg is not None
assert [x["id"] for x in d._var_erg] == ["A", "B", "C", "D"]
assert all(x["preis"] is not None for x in d._var_erg)
assert "alle Arbeitsgänge" in d.var_info.text()
eid = d.variante_neu(dict(name="geschweißt + gebohrt", mech=True, ob=False))
assert eid == "E1" and d.var_tab.rowCount() == 5
assert d.variante_uebernehmen("B")
assert "B – geschweißt + mechanisch" in d.var_info.text() and "✓ im Angebot" in d.var_tab.item(1, 0).text()
nah(d.erg["eigen"], 119, "Editor rechnet mit Variante B")
assert d._zeile_wert("Arbeitsgang", dict(id="a5"), "hinweis").startswith("nicht in B")
assert baugruppe.lesen(d._position()["baugruppe"])["variante"] == "B"
assert d.variante_aus() and "variante" not in baugruppe.lesen(d._position()["baugruppe"])
nah(d.erg["eigen"], 122, "ohne Variante wieder alle Arbeitsgänge")
mz = d.varianten_mengen(mengen=(1, 10))
assert set(mz) == {"A", "B", "C", "D", "E1"} and d.var_mengen.rowCount() == 5
assert d.variante_weg("E1") and d.var_tab.rowCount() == 4
# Fertigungsfolge: Bohren nach Verzinken gemeldet, Vorschlag ordnet
assert "Bohren nach dem Schweißen" in d.folge_info.text()
assert d.ag_reihenfolge() and "keine Widersprüche" in d.folge_info.text()
ids = [a["id"] for a in d.bg["arbeitsgaenge"]]
assert d.ag_schieben(1, 0) and [a["id"] for a in d.bg["arbeitsgaenge"]][:2] == [ids[1], ids[0]]
# V10 Paket 2/3 im Editor: Übernahme merkt den Vergleich für die Akte, Oberflächen-Stammdaten, Arbeitsgang im Detail
assert d.variante_uebernehmen("C")
stand = baugruppe.lesen(d._position()["baugruppe"])["varianten_stand"]
assert [x["id"] for x in stand["zeilen"]] == ["A", "B", "C", "D"] and stand["am"], stand
assert "Ausführung: geschweißt + Oberfläche" in baugruppe.zeile_angebot(d._position())
assert d.variante_aus() and "varianten_stand" not in baugruppe.lesen(d._position()["baugruppe"])
from rohrlaser import bg_mengen  # noqa: E402


def flaeche():
    return bg_mengen.mengen(d.daten(), d._positionen_neu(d._position()), d.k)["oberflaeche"]


geom = flaeche()
assert geom > 0
d.stamm_felder["flaeche_hand"].setText("3,5")
d.stamm_felder["maskier_m2"].setText("0,5")
d.stamm_felder["ob_verfahren"].setText("Pulverbeschichtung")
nah(flaeche(), 3.0, "Fläche von Hand 3,5 − 0,5 maskiert")
assert "von Hand" in d.flaeche_info.text() and "maskiert" in d.flaeche_info.text()
assert baugruppe.lesen(d._position()["baugruppe"])["stamm"]["ob_verfahren"] == "Pulverbeschichtung"
d.stamm_felder["flaeche_hand"].setText("")
d.stamm_felder["maskier_m2"].setText("")
nah(flaeche(), geom, "ohne Handwert wieder Summe der Teile")
from rohrlaser.bg_ag_detail import ArbeitsgangDetail  # noqa: E402
r = next(i for i, a in enumerate(d.bg["arbeitsgaenge"]) if a["id"] == "a7")
ad = ArbeitsgangDetail(d, d.bg["arbeitsgaenge"][r], d.saetze, "Test", d.make_or_buy)
ad.alt_an.setChecked(True)
ad.alt_fremd.setChecked(True)
ad.alt_felder["kosten_einheit"][0].setText("2")
v = ad.vergleichen()
assert [x["ausfuehrung"] for x in v] == ["intern", "extern"] and v[1]["guenstiger"] and "Entscheidung bleibt bei Ihnen" in ad.vergleich_text.text(), v
assert ad.tauschen() and ad.ergebnis()["fremd"] and ad.ergebnis()["alternative"].get("zeit_min") == 5
eig = d.erg["eigen"]
assert d.ag_details(r, ad.ergebnis())
assert d.erg["fremd"] > 0 and d.erg["eigen"] < eig, (d.erg["eigen"], eig)
ad.reject()
# Automatik im Fenster (01.12.2026): von Hand → „Auf automatisch zurücksetzen“
ad = ArbeitsgangDetail(d, d.bg["arbeitsgaenge"][r], d.saetze, "Test", d.make_or_buy, auto=d.ag_automatik,
                       zusatz=d._zusatz_namen())
assert "Es gilt:</b> von Hand" in ad.auto_text.text() and ad.auto_knopf.isEnabled(), ad.auto_text.text()
ad.auf_automatisch()
assert "Es gilt:</b> automatisch" in ad.auto_text.text() and "zeit_min" not in ad.ergebnis()
assert not ad.auto_knopf.isEnabled()
ad.reject()
d.reject()
ok("V10 Editor: Variantenstand für die Akte, Ausführung im Angebotstext, Fläche von Hand/maskiert, Arbeitsgang im "
   "Detail mit intern/extern-Vergleich und Tauschen")
ok("V9 Editor: Reiter Fertigungsvarianten A–D + eigene, Übernahme B rechnet 119 €, zurück auf alle 122 €, Mengen, "
   "Fertigungsfolge vorschlagen/schieben")
print("Alle Varianten-Tests OK")
