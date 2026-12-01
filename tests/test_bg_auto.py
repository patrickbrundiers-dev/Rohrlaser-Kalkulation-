"""Automatik je Arbeitsgang der Schweißbaugruppe, von Hand überschreibbar (Patrick 01.12.2026; bg_auto.py).

Ohne Datenbank, alle Werte von Hand nachgerechnet:
A1 Bohren/Gewinde: Anzahl × Preis je Stück der Zusatzarbeit; Wert von Hand (Angebot) geht vor, Automatik bleibt sichtbar
A2 Fräsen: Planfräsen aus Fläche und Abtrag mit den Schnittwerten der Dreh-/Frästeil-Schätzung
A3 Oberfläche: ohne Preis in den Regeln „Preis fehlt“ (nichts erfunden); mit Regel €/m² × Fläche, Mindestbetrag, Transport
A4 Montage je Teil, Verpacken je Baugruppe + je kg (Richtwerte)
A5 Auf automatisch zurücksetzen, Herkunftstexte
A6 Verputzen je Variante: ohne Oberfläche entfällt „Spritzer entfernen“, das nur wegen der Beschichtung vorgeschlagen war
A7 Rahmen R1 bitgleich (alle Arbeitsgänge mit Werten von Hand)
"""
import math
import os
import sys
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import beispiel_baugruppe as bsp  # noqa: E402
from rohrlaser import baugruppe, bg_auto, drehfraes_preis, vorkalk  # noqa: E402

SAETZE = {"Fräsen": 90.0, "Schweißen": 60.0}
MENGEN = {"": dict(gewicht=38.0, oberflaeche=2.4, laenge=6.0, naht=3.2, teile=7, fehlt={})}
ZUSATZ = [dict(name="Bohren Ø10", art="€/Stück", preis=1.2, aktiv="ja"),
          dict(name="Gewinde M10", art="€/Stück", preis=2.5, aktiv="ja"),
          dict(name="Gewinde M12", art="€/Stück", preis=3.0, aktiv="ja")]


def nah(a, b, text="", eps=1e-6):
    assert abs(float(a) - float(b)) < eps, f"{text}: {a} != {b}"


def ok(text):
    print("OK    ", text)


def bg_mit(*ags, stamm=None):
    g = baugruppe.leer()
    g["id"] = "au1"
    g["stamm"] = dict(stamm or {})
    g["arbeitsgaenge"] = [dict(a) for a in ags]
    return g


def rech(g, tab=None, n=1, mengen=MENGEN):
    return baugruppe.rechnen(dict(stueck=n, baugruppe=baugruppe.speichern(g)), tab or {}, SAETZE, n, mengen)


def zeile(r, aid):
    return next(z for z in r["zeilen"] if z["id"] == aid)


TAB = dict(zusatzarbeiten=ZUSATZ)

# ------------------------------------------------------------------ A1 Bohren/Gewinde
bo = dict(id="bo", name="Bohren Ø10 nach dem Schweißen", menge=4)
ge = dict(id="ge", name="Gewinde schneiden", menge=2, zusatz="Gewinde M12")
mehr = dict(id="mx", name="Gewinde", menge=1)
r = rech(bg_mit(bo, ge, mehr), TAB)
nah(zeile(r, "bo")["kosten"], 4 * 1.2, "4 Bohrungen × 1,20 €")
nah(zeile(r, "ge")["kosten"], 2 * 3.0, "Zusatzarbeit gewählt: 2 × 3,00 €")
assert "mehrere Zusatzarbeiten passen" in " ".join(r["warnungen"]), r["warnungen"]
assert zeile(r, "bo")["werte"]["auto"]["herkunft"] == "automatisch"
assert "automatisch: Zusatzarbeit „Bohren Ø10“" in zeile(r, "bo")["werte"]["rechenweg"]
hand = dict(bo, kosten_einheit=0.9, preis_quelle="Angebot", lieferant="Bohrerei B", angebot_nr="A-77")
r = rech(bg_mit(hand), TAB)
nah(zeile(r, "bo")["kosten"], 4 * 0.9, "Angebot von Hand geht vor")
a = zeile(r, "bo")["werte"]["auto"]
assert a["hand"] and a["herkunft"] == "Angebot Bohrerei B A-77" and "1,2" in a["text"], a
ok("A1 Bohren 4 × 1,20 € = 4,80 €, Gewinde M12 gewählt 2 × 3,00 €, mehrdeutig = Hinweis; Angebot 0,90 € geht vor, "
   "Automatik bleibt sichtbar")

# ------------------------------------------------------------------ A2 Fräsen
fr = dict(id="fr", name="Fräsen Anschraubfläche", flaeche_cm2=400, abtrag_mm=1.5)
r = rech(bg_mit(fr, stamm=dict(werkstoff="S235JR")), TAB)
e = drehfraes_preis.EINSTELLUNGEN
sw = drehfraes_preis.gruppe("S235JR", drehfraes_preis.schnittwerte())
d = 3 * e["df_fraeser"]
n_ = sw["fraes_vc"] * 1000 / (math.pi * d)
q = 0.7 * d * 2.0 * sw["fraes_fz"] * 6 * n_ * e["df_nutzung"] / 1000          # ap = Abtrag + 0,5 = 2 mm
t = 400 * 1.5 / 10 / q                                                       # 60 cm³ ÷ Q
z = zeile(r, "fr")
nah(z["werte"]["laufend_min"], round(t, 4), "Planfräszeit")
nah(z["werte"]["einmal_min"], e["df_ruesten_fraesen"], "Rüsten Fräsen")
nah(z["kosten"], round(t, 4) / 60 * e["df_stundensatz_fraesen"], "Satz Fräsen aus den Einstellungen")
assert sw["gruppe"] == "Stahl" and z["werte"]["auto"]["richtwert"]
ok(f"A2 Fräsen 400 cm² × 1,5 mm = 60 cm³ ÷ {q:.2f} cm³/min = {t:.2f} min, Rüsten {e['df_ruesten_fraesen']:.0f} min, "
   f"{e['df_stundensatz_fraesen']:.0f} €/h")

# ------------------------------------------------------------------ A3 Oberfläche
pu = dict(id="pu", name="Pulverbeschichten")
r = rech(bg_mit(pu), TAB, n=1)
assert any("Preis Pulverbeschichten €/m² fehlt" in w for w in r["warnungen"]), r["warnungen"]
nah(r["fremd"], 0, "kein erfundener Preis")
regeln = [dict(art="Oberfläche", wert="Pulverbeschichten €/m²", zahl=18.0, status="geprüft"),
          dict(art="Oberfläche", wert="Mindestbetrag je Los", zahl=250.0, status="geprüft"),
          dict(art="Oberfläche", wert="Transport je Los", zahl=40.0, status="geprüft")]
tab = dict(TAB, schweiss_regeln=regeln)
r1 = rech(bg_mit(pu), tab, n=1)
nah(r1["fremd"], 250 + 40, "1 Stk.: 43,20 € auf Mindestbetrag 250 € + Transport 40 €")
r10 = rech(bg_mit(pu), tab, n=10)
nah(r10["fremd"], 2.4 * 18 + 40 / 10, "10 Stk.: 2,4 m² × 18 € + Transport anteilig")
assert zeile(r10, "pu")["fremd"] and not zeile(r10, "pu")["werte"]["auto"]["richtwert"]
vz = dict(id="vz", name="Feuerverzinken")
r = rech(bg_mit(vz), dict(TAB, schweiss_regeln=[dict(art="Oberfläche", wert="Feuerverzinken €/kg", zahl=0.95,
                                                         status="Richtwert")]), n=10)
nah(r["fremd"], 38 * 0.95, "38 kg × 0,95 €/kg")
assert zeile(r, "vz")["werte"]["auto"]["richtwert"]
ok("A3 Oberfläche ohne Preis: Warnung, 0 € nicht gerechnet; Pulvern 18 €/m² × 2,4 m², Mindestbetrag 250 € je Los, "
   "Transport 40 €; Verzinken 38 kg × 0,95 €/kg (Richtwert)")

# ------------------------------------------------------------------ A4 Montage, Verpacken
mo = dict(id="mo", name="Montage Anbauteile", satz_id="Schweißen")
vp = dict(id="vp", name="Verpacken", satz_id="Schweißen")
r = rech(bg_mit(mo, vp), TAB)
nah(zeile(r, "mo")["werte"]["laufend_min"], 7 * 2.0, "7 Teile × 2 min")
nah(zeile(r, "vp")["werte"]["laufend_min"], 5 + 38 * 0.05, "5 min + 38 kg × 0,05 min")
nah(zeile(r, "mo")["kosten"], 14 / 60 * 60, "14 min × 60 €/h")
assert r["richtwert"]
r = rech(bg_mit(mo), TAB, mengen=None)
assert any("Teile bzw. Gewicht der Baugruppe unbekannt" in w for w in r["warnungen"])
ok("A4 Montage 7 Teile × 2 min = 14 min, Verpacken 5 + 38 kg × 0,05 = 6,9 min (Richtwerte); ohne Mengen Hinweis")

# ------------------------------------------------------------------ A5 zurück auf automatisch
h = dict(mo, zeit_min=20, preis_quelle="Ist-Wert")
r = rech(bg_mit(h), TAB)
nah(zeile(r, "mo")["werte"]["laufend_min"], 20, "Zeit von Hand")
assert zeile(r, "mo")["werte"]["auto"]["herkunft"] == "Ist-Wert"
zur = bg_auto.auf_automatisch(h)
assert not bg_auto.von_hand(zur) and "preis_quelle" not in zur and zur["satz_id"] == "Schweißen"
nah(zeile(rech(bg_mit(zur), TAB), "mo")["werte"]["laufend_min"], 14, "wieder automatisch")
assert bg_auto.art(dict(name="Vorrichtung bauen")) is None and bg_auto.art(dict(name="Schweißen")) is None
ok("A5 Zeit von Hand 20 min (Ist-Wert) geht vor, „Auf automatisch“ rechnet wieder 14 min; Vorrichtung ohne Automatik")

# ------------------------------------------------------------------ A6 Verputzen je Variante
g = bsp.rahmen()
g["stamm"] = dict(g.get("stamm") or {}, oberflaeche="Pulverbeschichtet RAL 7016")
tab = dict(schweiss_regeln=vorkalk.richtwerte())
g = vorkalk.vorkalkulieren(dict(stueck=2, baugruppe=baugruppe.speichern(g)), [], tab)["bg"]
vp_ag = next(a for a in g["arbeitsgaenge"] if bg_auto.vorkalk_art(a) == vorkalk.VERPUTZEN)
ohne, text = bg_auto.ohne_oberflaeche(g, tab)
roh = sum(baugruppe.naht_meter(nt, baugruppe.faktor(g, nt.get("knoten") or "")) * 4.0 for nt in g["naehte"]
          if nt["nacharbeit"] == "Naht verschleifen")
nah(next(a for a in ohne["arbeitsgaenge"] if a["id"] == vp_ag["id"])["zeit_min"], round(roh, 4), "nur Verschleifen")
assert "Spritzer entfernen an 2 Nahtgruppe(n) entfällt" in text, text
g["variante"] = "A"
ra = baugruppe.rechnen(dict(stueck=2, baugruppe=baugruppe.speichern(g)), tab, SAETZE)
assert ra["variante_text"] == text
g["variante"] = "C"
rc = baugruppe.rechnen(dict(stueck=2, baugruppe=baugruppe.speichern(g)), tab, SAETZE)
nah(zeile(rc, vp_ag["id"])["zeit_min"] - zeile(ra, vp_ag["id"])["zeit_min"], vp_ag["zeit_min"] - round(roh, 4),
    "C mit Spritzer entfernen")
ok(f"A6 Verputzen roh {roh:.2f} min statt {vp_ag['zeit_min']:.2f} min mit Oberfläche (Spritzer nur wegen Beschichtung)")

# ------------------------------------------------------------------ A7 R1 bitgleich
r1 = bsp.rahmen()
assert all(bg_auto.von_hand(a) or bg_auto.art(a, r1) is None for a in r1["arbeitsgaenge"]), \
    [(a["name"], bg_auto.art(a, r1)) for a in r1["arbeitsgaenge"] if not bg_auto.von_hand(a)]
ok("A7 Rahmen R1: jeder Arbeitsgang mit Werten von Hand oder ohne Automatik (Abnahme bleibt bitgleich)")
print("Alle Automatik-Tests OK")
