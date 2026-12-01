"""Prozesskette der Schweißbaugruppe: Oberfläche, Mindestbetrag, Maskieren, Fläche, Mechanik, intern/extern
(Patrick 01.12.2026, Pakete 2 und 3; Rechnung baugruppe.arbeitsgang_rechnen/rechnen, bg_mengen, bg_prozess).

Alle Werte von Hand nachgerechnet, keine Live- oder Marktpreise. Mengen werden direkt übergeben (Menge aus
Oberfläche/Gewicht/Teile = mengen[''] wie bg_mengen.je_knoten), damit jede Zahl sichtbar bleibt:
  Testbaugruppe je Stück: 2,4 m² Oberfläche, 38 kg, 7 Teile; Stundensatz Fräsen 90 €/h, Personal 45 €/h.
P1 Preisbasen €/m², €/kg, €/Stück, Pauschale einzeln
P2 Mindestbetrag je Los als Untergrenze (Kleinstmenge), nie zusätzlich; mit Losen
P3 Transport je Los, Maskierstellen
P4 Rüstkosten bei 1, 5, 10, 50, 100 Baugruppen umgelegt
P5 Mechanik: Aufspannungen, Personal mit Bedienanteil, Werkzeug, Prüfzeit; vor dem Schweißen = Warnung
P6 intern gegen extern (CNC und Oberfläche), Tauschen, keine Entscheidung bei fehlendem Preis
P7 Fläche: von Hand, maskiert, fehlende Geometrie (flaeche_regeln)
P8 Preisstand: Richtwert/Angebot/abgelaufen, Sicherheit
P9 Doppelte Oberfläche Einzelteil + Baugruppe
P10 Nachkalkulation: davon Mechanik/Oberfläche, Ausschuss/Nacharbeit als Ist, alte Werte unverändert
P11 Angebotstext „Ausführung“ und Variantentabelle für die Angebotsakte
"""
import copy
import datetime
import os
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import baugruppe, bg_mengen, bg_prozess, bg_sicherheit, export, nachkalkulation  # noqa: E402

SAETZE = {"Fräsen": 90.0, "Personal": 45.0, "Schweißen": 60.0}
MENGEN = {"": dict(gewicht=38.0, oberflaeche=2.4, laenge=6.0, naht=3.2, teile=7, fehlt={})}


def nah(a, b, text="", eps=1e-9):
    assert abs(float(a) - float(b)) < eps, f"{text}: {a} != {b}"


def ok(text):
    print("OK    ", text)


def bg_mit(*ags, stamm=None):
    g = baugruppe.leer()
    g["id"] = "pk1"
    g["stamm"] = dict(stamm or {})
    g["arbeitsgaenge"] = [dict(a) for a in ags]
    return g


def rech(g, n=1, mengen=MENGEN):
    return baugruppe.rechnen(dict(stueck=n, baugruppe=baugruppe.speichern(g)), {}, SAETZE, n, mengen)


def zeile(r, aid):
    return next(z for z in r["zeilen"] if z["id"] == aid)


# ------------------------------------------------------------------ P1 Preisbasen
m2 = dict(id="m2", name="Pulverbeschichten (Fremd)", fremd=True, bezug="Oberfläche", kosten_einheit=18.0)
kg = dict(id="kg", name="Feuerverzinken (Fremd)", fremd=True, bezug="Gewicht", kosten_einheit=0.95)
st = dict(id="st", name="KTL (Fremd)", fremd=True, kosten_einheit=12.5)
pa = dict(id="pa", name="Eloxieren Pauschale", fremd=True, einmal_eur=150.0)
r = rech(bg_mit(m2, kg, st, pa), n=10)
nah(zeile(r, "m2")["kosten"], 2.4 * 18, "€/m²")
nah(zeile(r, "kg")["kosten"], 38 * 0.95, "€/kg")
nah(zeile(r, "st")["kosten"], 12.5, "€/Stück")
nah(zeile(r, "pa")["einmal"], 150, "Pauschale je Auftrag")
nah(r["fremd"], 43.2 + 36.1 + 12.5 + 15.0, "fremd je BG bei 10 Stk.")
assert "Oberfläche der Teile 2,4 m²" in zeile(r, "m2")["werte"]["rechenweg"]
ok("P1 Preisbasen: 2,4 m² × 18 = 43,20 €, 38 kg × 0,95 = 36,10 €, 12,50 €/Stk., Pauschale 150 € ÷ 10 = 15,00 €")

# ------------------------------------------------------------------ P2 Mindestbetrag
mb = dict(m2, mindestbetrag=250.0)
r1 = rech(bg_mit(mb), n=1)          # Mengenpreis 43,20 € < 250 €: Untergrenze
nah(r1["fremd"], 250.0, "1 Stk.: Mindestbetrag")
nah(zeile(r1, "m2")["werte"]["mindest_auf"], 250 - 43.2, "Aufstockung")
r10 = rech(bg_mit(mb), n=10)        # 432 € > 250 €: Mengenpreis, nichts dazu
nah(r10["fremd"], 43.2, "10 Stk.: Mengenpreis, kein Zuschlag")
assert "mindest_auf" not in zeile(r10, "m2")["werte"]
r5 = rech(bg_mit(mb), n=5)          # 216 € < 250 €: auf 250 € (je BG 50 €)
nah(r5["fremd"], 50.0, "5 Stk.: 250 € ÷ 5")
lose = bg_mit(mb, stamm=dict(los="5"))
r10l = rech(lose, n=10)             # 2 Lose à 5: je Los 216 € → 250 €, gesamt 500 € ÷ 10
nah(r10l["fremd"], 50.0, "2 Lose: Mindestbetrag je Los")
nah(r10l["einmal_fremd"], 6.8, "Aufstockung (2 × 34 €) ÷ 10 als Fremd-Einmalkosten")
ok("P2 Mindestbetrag 250 € je Los: 1 Stk. 250 €, 5 Stk. 50 €/BG, 10 Stk. 43,20 € (kein Zuschlag), 2 Lose je 250 €")

# ------------------------------------------------------------------ P3 Transport und Maskieren
tm = dict(m2, transport_eur=40.0, maskier_stk=4, maskier_eur=1.5)
r = rech(bg_mit(tm), n=8)
nah(zeile(r, "m2")["kosten"], 43.2 + 6.0, "Maskieren je BG")
nah(zeile(r, "m2")["einmal"], 40.0, "Transport je Los")
nah(r["fremd"], 43.2 + 6.0 + 5.0, "je BG mit Transport-Anteil")
ok("P3 Transport 40 € je Los ÷ 8 = 5,00 €/BG, Maskieren 4 × 1,50 € = 6,00 €/BG")

# ------------------------------------------------------------------ P4 Rüsten umlegen
cnc = dict(id="cnc", name="CNC-Fräsen Anschraubfläche", satz_id="Fräsen", zeit_min=6, ruest_min=60, einmal_eur=80.0)
for n in (1, 5, 10, 50, 100):
    r = rech(bg_mit(cnc), n=n)
    nah(r["eigen"], 9.0 + (90.0 + 80.0) / n, f"Rüsten bei {n}")
    nah(r["einmal_gesamt"], 170.0, f"Einmal je Auftrag bei {n}")
ok("P4 Rüsten 60 min × 90 €/h + 80 € Programm = 170 € je Auftrag: 1 Stk. 179 €, 100 Stk. 10,70 € je BG")

# ------------------------------------------------------------------ P5 Mechanik
mech = dict(cnc, aufspannungen=2, spann_min=4, pruef_min=3, werkzeug_eur=1.8, personal_satz_id="Personal",
            bedien_pct=50)
w = baugruppe.arbeitsgang_rechnen(mech, SAETZE)
nah(w["laufend_min"], 6 + 8 + 3, "Laufzeit")
nah(w["laufend"], 17 / 60 * (90 + 45 * 0.5) + 1.8, "Stück: Maschine + halbes Personal + Werkzeug")
nah(w["einmal"], 60 / 60 * (90 + 45) + 80, "Rüsten mit vollem Personal")
r = rech(bg_mit(mech), n=1)
assert "Aufspannungen" in zeile(r, "cnc")["werte"]["rechenweg"]
nah(r["eigen"], w["laufend"] + w["einmal"], "Baugruppe 1 Stk.")
alt = baugruppe.arbeitsgang_rechnen(cnc, SAETZE)
nah(alt["laufend"], 9.0, "ohne neue Felder wie bisher")
vor = dict(cnc, zeitpunkt=bg_prozess.ZEITPUNKTE[1])
assert "vor dem Schweißen" in bg_prozess.doppelt(bg_mit(vor), [], {})
assert bg_prozess.doppelt(bg_mit(cnc), [], {}) is None
ok(f"P5 Mechanik: 17 min × (90 + 45 × 50 %) €/h + 1,80 € = {w['laufend']:.2f} €, Rüsten 135 € + 80 €; vor dem "
   "Schweißen gemeldet")

# ------------------------------------------------------------------ P6 intern / extern
cnc_alt = dict(cnc, alternative=dict(fremd=True, kosten_einheit=14.0, mindestbetrag=120.0, transport_eur=25.0,
                                     lieferzeit_tage=10, preis_quelle="Angebot", lieferant="Lohnfertiger A"))
p = dict(stueck=5, baugruppe=baugruppe.speichern(bg_mit(cnc_alt)))
v = bg_prozess.make_or_buy(p, "cnc", {}, SAETZE, MENGEN)
intern, extern = v
nah(intern["je_bg"], 9.0 + 170 / 5, "intern je BG")
nah(extern["stueck"], 14.0, "extern Stück")
# 5 × 14 € = 70 € < 120 € Mindestbetrag: Aufstockung 50 € + Transport 25 € = 75 € einmal je Auftrag
nah(extern["einmal"], 75.0, "extern einmal: Aufstockung + Transport")
nah(extern["je_bg"], 14 + 75 / 5, "extern je BG")
nah(extern["mindest_auf"], 50.0, "Mindestbetrag extern")
assert extern["guenstiger"] and not intern["guenstiger"]
assert extern["lieferzeit"] == 10 and "Lohnfertiger A" in extern["stand"]
neu = bg_prozess.tauschen(cnc_alt)
assert neu["fremd"] and neu["kosten_einheit"] == 14.0 and not neu["alternative"].get("fremd")
assert neu["alternative"]["ruest_min"] == 60 and neu["id"] == "cnc"
assert bg_prozess.tauschen(neu)["ruest_min"] == 60, "zweimal tauschen = Ausgang"
ohne_preis = dict(cnc, alternative=dict(fremd=True))
v2 = bg_prozess.make_or_buy(dict(p, baugruppe=baugruppe.speichern(bg_mit(ohne_preis))), "cnc", {}, SAETZE, MENGEN)
assert v2[1]["fehlt"] and not any(x["guenstiger"] for x in v2), "fehlender Preis: keine Empfehlung"
ob_int = dict(id="ob", name="Pulverbeschichten intern", satz_id="Schweißen", zeit_min=4, bezug="Oberfläche",
              ruest_min=30, alternative=dict(fremd=True, kosten_einheit=18.0, mindestbetrag=250.0))
v3 = bg_prozess.make_or_buy(dict(stueck=2, baugruppe=baugruppe.speichern(bg_mit(ob_int))), "ob", {}, SAETZE, MENGEN)
nah(v3[0]["je_bg"], 2.4 * 4 / 60 * 60 + 30 / 2, "Oberfläche intern je BG")
nah(v3[1]["je_bg"], 250 / 2, "Oberfläche extern: Mindestbetrag bei 2 Stk.")
assert v3[0]["guenstiger"]
ok(f"P6 intern/extern: CNC intern {intern['je_bg']:.2f} € vs. extern {extern['je_bg']:.2f} € je BG (Mindestbetrag, "
   f"Transport); Oberfläche intern {v3[0]['je_bg']:.2f} € vs. extern {v3[1]['je_bg']:.2f} €; Tauschen hin und zurück")

# ------------------------------------------------------------------ P7 Fläche
g = bg_mit(m2, stamm=dict(flaeche_hand="3,1", maskier_m2="0,25"))
out = bg_mengen.flaeche_regeln(g, dict(oberflaeche=2.4, fehlt={"oberflaeche": ["30"]}))
nah(out["oberflaeche"], 3.1 - 0.25, "von Hand minus maskiert")
nah(out["geom_oberflaeche"], 2.4, "geometrisch bleibt sichtbar")
assert "oberflaeche" not in out["fehlt"] and "von Hand" in out["flaeche_text"] and "maskiert" in out["flaeche_text"]
out = bg_mengen.flaeche_regeln(bg_mit(m2, stamm=dict(maskier_m2="5")), dict(oberflaeche=2.4, fehlt={}))
nah(out["oberflaeche"], 0.0, "nie unter 0")
unter = bg_mengen.flaeche_regeln(g, dict(oberflaeche=1.0, fehlt={}), "k1")
nah(unter["oberflaeche"], 1.0, "Unterbaugruppe ohne Hand/Maske")
wert, grund = bg_mengen.menge(m2, dict(oberflaeche=0.0, fehlt={"oberflaeche": ["10", "20"]}))
assert wert is None and "Pos. 10, 20" in grund
r = rech(bg_mit(m2), mengen={"": dict(oberflaeche=0.0, fehlt={"oberflaeche": ["10"]})})
assert any("Oberfläche fehlt (Pos. 10)" in t for t in r["warnungen"]), r["warnungen"]
assert bg_prozess.status(r)[0] == bg_prozess.OFFEN
ok("P7 Fläche: von Hand 3,1 m² − 0,25 m² maskiert = 2,85 m² (geometrisch 2,4 m² sichtbar), fehlende Fläche mit "
   "Positionsnummer und Status offen")

# ------------------------------------------------------------------ P8 Preisstand
heute = datetime.date.today()
alt_datum = (heute - datetime.timedelta(days=3)).strftime("%d.%m.%Y")
neu_datum = (heute + datetime.timedelta(days=30)).strftime("%d.%m.%Y")
a_ok = dict(m2, preis_quelle="Angebot", lieferant="Pulver B", preis_datum="01.12.2026", preis_gueltig_bis=neu_datum)
a_alt = dict(m2, id="m3", preis_quelle="Angebot", preis_gueltig_bis=alt_datum)
a_rw = dict(m2, id="m4", preis_quelle="Richtwert")
assert "gültig bis" in baugruppe.preis_stand_text(a_ok) and "abgelaufen" in baugruppe.preis_stand_text(a_alt)
r = rech(bg_mit(a_ok, a_alt, a_rw), n=2)
assert any("abgelaufen" in t for t in r["warnungen"])
q = {z["id"]: bg_sicherheit.quelle(z) for z in r["zeilen"]}
assert q == {"m2": bg_sicherheit.GEPRUEFT, "m3": bg_sicherheit.RICHTWERT, "m4": bg_sicherheit.RICHTWERT}, q
r = rech(bg_mit(a_ok, a_rw), n=2)
assert bg_prozess.status(r)[0] == bg_prozess.RICHTWERT
ok("P8 Preisstand: Angebot gültig = geprüft, abgelaufen = Warnung und Richtwert, Richtwert bleibt Richtwert")

# ------------------------------------------------------------------ P9 doppelte Oberfläche
teil = dict(pos=10, bg_knoten="pk1", je_knoten=2, stueck=2, satz="pk1", zusatz='[{"name": "Pulvern Teil", "kategorie": "Oberfläche"}]')
tab = {"zusatzarbeiten": [dict(name="Pulvern Teil", kategorie="Oberfläche")]}
g = bg_mit(m2)
assert "Oberfläche doppelt: Pos. 10" in bg_prozess.doppelt(g, [teil], tab)
assert bg_prozess.doppelt(bg_mit(cnc), [teil], tab) is None
assert bg_prozess.doppelt(dict(copy.deepcopy(g), variante="A"), [teil], tab) is None, "A ohne Oberfläche: nicht doppelt"
pos = [dict(teil, art="Rohrlaserteil"), dict(pos=100, stueck=1, art="Schweißbaugruppe", baugruppe=baugruppe.speichern(g))]
for i, feld, wert in baugruppe.abgleich(pos):
    pos[i] = dict(pos[i], **{feld: wert})
st_ = baugruppe.status(pos[1], dict(bg_tabellen=tab, saetze=SAETZE), pos)
assert st_.startswith("WARNUNG: Oberfläche doppelt"), st_
ok("P9 Oberfläche am Einzelteil und Gesamtbeschichtung der Baugruppe: Warnung; Variante ohne Oberfläche nicht")

# ------------------------------------------------------------------ P10 Nachkalkulation je Prozessgruppe
schl = dict(id="sl", name="Schleifen", satz_id="Personal", zeit_min=10)
g = bg_mit(cnc, m2, schl)
r = rech(g, n=10)
p = dict(stueck=10, baugruppe=baugruppe.speichern(g))
z = dict(baugruppe=True, stueck=10, bg_zeilen=r["zeilen"], bg_naht_m=r["naht_m"])
b = nachkalkulation.baugruppen_soll([p], [z])[0]
w, gr = b["werte"], b["gruppen"]
nah(gr["mechanik_h"], (6 * 10 + 60) / 60, "davon Mechanik h: 10 × 6 min + 60 min Rüsten")
nah(w["arbeit_h"][0], (6 * 10 + 60 + 10 * 10) / 60, "Arbeitsgänge h wie bisher (Mechanik steckt darin)")
nah(gr["oberflaeche"], 10 * 43.2, "davon Oberfläche €: 10 × 43,20 €")
nah(w["fremd"][1], 10 * 43.2, "Fremdleistungen wie bisher")
nah(w["nacharbeit"][1], 0.0, "Nacharbeit nur als Ist")
summe = sum(b_ for _, b_ in w.values())
nah(summe, (r["eigen"] + r["fremd"]) * 10, "Summe = Kalkulation", 1e-6)
zeilen, _ = nachkalkulation._baugruppen_zeilen([b], {}, lambda *a: dict(titel=a[0]))
assert not any("Nacharbeit" in x["titel"] for x in zeilen), "ohne Ist keine Leerzeile"
zeilen, _ = nachkalkulation._baugruppen_zeilen([b], dict(baugruppen={"pk1": dict(nacharbeit=75.0)}),
                                               lambda *a: dict(titel=a[0], ist=a[5]))
assert next(x for x in zeilen if "Nacharbeit" in x["titel"])["ist"] == 75.0
zeile_csv = dict(zip(export.BAUGRUPPE_SPALTEN, export.baugruppen_zeilen([dict(p, pos=100)], [z])[0]))
assert zeile_csv["Variante"] == "" and zeile_csv["Oberflaeche_EUR_je_BG"] == export.geld(43.2), zeile_csv
assert zeile_csv["Mechanik_EUR_je_BG"] == export.geld(zeile(r, "cnc")["kosten"] + zeile(r, "cnc")["einmal"] / 10)
g_c = dict(copy.deepcopy(g), variante="C")
zc = export.baugruppen_zeilen([dict(stueck=10, pos=100, baugruppe=baugruppe.speichern(g_c))], [z])[0][-3:]
assert zc[0] == bg_prozess.variante(g_c, "C")["name"], zc
ok("P10 CSV: Variante, Mechanik und Oberfläche je BG als neue Spalten hinten")
ok("P10 Nachkalkulation: davon Mechanik 2 h, davon Oberfläche 432 €, Summe und alte Felder unverändert, Ausschuss/"
   "Nacharbeit nur als Ist")

# ------------------------------------------------------------------ P11 Angebotstext und Akte
g = bg_mit(cnc, m2, stamm=dict(ob_verfahren="Pulverbeschichtung", ob_ral="RAL 7016", ob_schicht=80))
p = dict(stueck=2, baugruppe=baugruppe.speichern(g))
assert "Ausführung" not in baugruppe.zeile_angebot(p) + baugruppe.text_angebot(p), "ohne Variante wie bisher"
assert bg_prozess.akte_angaben(g) is None
g["variante"] = "C"
bg_prozess.stand_merken(g, [dict(id="A", name="A – geschweißt roh", preis=100.0, status="geprüft"),
                            dict(id="C", name="C – geschweißt + Oberfläche", preis=140.0, status="Richtwert")],
                        heute=datetime.date(2026, 12, 1))
p = dict(stueck=2, baugruppe=baugruppe.speichern(g))
t = baugruppe.zeile_angebot(p).splitlines()
assert "Ausführung: geschweißt + Oberfläche" in t, t
assert "Oberfläche: Pulverbeschichtung, RAL 7016, 80 µm" in t, t
assert "Ausführung: geschweißt + Oberfläche" in baugruppe.text_angebot(p)
g["variante"] = "A"
t = baugruppe.zeile_angebot(dict(stueck=2, baugruppe=baugruppe.speichern(g))).splitlines()
assert "Ausführung: geschweißt roh" in t and not any(x.startswith("Oberfläche:") for x in t), t
ang = bg_prozess.akte_angaben(dict(g, variante="C"))
assert ang["variante"].startswith("C") and ang["stand"] == "01.12.2026" and len(ang["zeilen"]) == 2, ang
ok("P11 Angebot: „Ausführung: geschweißt + Oberfläche“ mit Oberflächenangaben, roh ohne; Akte mit Vergleichsstand")
print("Alle Prozessketten-Tests OK")
