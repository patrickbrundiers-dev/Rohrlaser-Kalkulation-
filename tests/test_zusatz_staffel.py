"""Zusatzarbeiten je Staffel (Patrick 16.12.2026, Plan „Zusatzarbeiten je Staffel“, alle Empfehlungen), Rechenkern:

1. Ohne neue Werte bleibt alles gleich (Preise, Prüfsumme), auch mit leeren Werten der Stufe.
2. Preis je Stufe geht allem vor (Preis von Hand, Stammdaten), Ausnahme je Position, nur in dieser Stufe.
3. Preis je Stufe ohne Lernkurve; Sperrgut und Mindestbeträge bleiben.
4. Preisstaffel am Eintrag nach der Menge der Zusatzarbeit über alle Positionen der Stufe; unter der ersten Zeile
   gilt der Preis ohne Staffel; sie schaltet die Stammdaten-Staffel ab.
5. Fixanteil je Auftrag einmal je Zusatzarbeit, auf die Teile umgelegt (sinkt je Teil mit der Menge); Mindestbetrag
   der Stufe.
6. Gewinde/Senken/Flowdrill/Bohren: nur ein anderer €/Stück, kein Fixanteil, kein Mindestbetrag.
7. Preis = Verkaufspreis: Verkaufspreis und interne Kosten je Stufe.
8. Prüfsumme: ein Preis in Stufe 1 macht nur Stufe 1 veraltet.
9. Einzelangebot der Stufe rechnet dieselben Zusatzarbeiten wie die Stufe (gleicher Kopf, gleiche Positionen).
10. Allgemeine Zusatzarbeiten: Menge/Preis je Stufe im Einzelangebot, Stückpreise der Staffel unverändert.

Aufruf: python tests/test_zusatz_staffel.py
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
from rohrlaser import rechnen, staffel_einzelangebot, staffeln, zusatz_global, zusatz_mehr  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

ZP = staffeln.ZUSATZ_PREISE


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
k, tab, e_db = db.kontext(), db.tabellen(), db.einstellungen()
aid = beispiel_angebot.anlegen(db)
kopf = db.angebot(aid)
ZUSATZ = {"10": [dict(name="Feuerverzinken"), dict(name="Entgraten", preis=0.8)],
          "20": [dict(name="Feuerverzinken"), dict(name="Entgraten"), dict(name="Senken", menge=4)],
          "50": [dict(name="Entgraten"), dict(name="Biegen", vk="ja", preis=3.0, kosten=1.2)]}
pos = [dict(p, zusatz=json.dumps(ZUSATZ.get(str(p["pos"]), []), ensure_ascii=False)) for p in db.positionen(aid)]
E = rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab, e_db))


def stufe(sid=1, **kw):
    return dict(id=sid, nr=sid, kopf=json.dumps(kw, ensure_ascii=False) if kw else None)


def mz_fuer(sid, menge, schl="10"):
    return [dict(id=100 * sid + i, stufe_id=sid, schluessel=s, menge=menge) for i, s in enumerate(
        [schl] if isinstance(schl, str) else schl)]


def preise(st, menge, positionen=None, schl="10"):
    z = staffeln.rechnen_alle(kopf, positionen or pos, mz_fuer(st["id"], menge, schl), k, tab, E, stufen_daten=[st])
    return {x["schluessel"]: x.get("preis_einheit") for x in z}


def zusatz(st, menge, positionen=None, schl=("10", "20", "50")):
    """Zusatzarbeiten je Position im Lauf der Stufe ({Pos.: {Name: Eintrag}})."""
    positionen = positionen or pos
    k2 = staffeln.stufe_kopf(kopf, st)
    m = {s: menge for s in schl}
    lauf = [dict(p, stueck=m.get(str(p["pos"]))) for p in positionen]
    erg = rechnen.optimieren(k2, lauf, k, tab, E)
    kz, _ = rechnen.kalkulation(zusatz_global.ohne(k2), lauf, erg, k, tab, E)
    return {str(lauf[i]["pos"]): {e["name"]: e for e in z["zusatzarbeiten"]} for i, z in enumerate(kz)
            if z is not None and z.get("zusatzarbeiten")}


# ------------------------------------------------------------------ 1 bitgleich ohne Werte
basis = preise(stufe(), 50)
assert preise(stufe(**{ZP: {}}), 50) == basis
assert preise(dict(stufe(), kopf=json.dumps({ZP: {"Feuerverzinken": {"preis": None, "pos": {}}}})), 50) == basis
g = staffeln._gemeinsam(kopf, pos, k, tab, E)
assert staffeln.lauf_kennung(g, stufe(), mz_fuer(1, 50)) == staffeln.lauf_kennung(g, stufe(**{ZP: {}}), mz_fuer(1, 50))
z0 = zusatz(stufe(), 50)
assert all("quelle_preis" not in e and "fix" not in e for p in z0.values() for e in p.values())
ok("Ohne Preise je Stufe: gleiche Preise, gleiche Prüfsumme, keine neuen Felder in den Zusatzarbeiten")

# ------------------------------------------------------------------ 2 Preis je Stufe, Rangfolge, Ausnahme je Position
st = stufe(**{ZP: {"Entgraten": {"preis": 0.3, "pos": {"20": {"preis": 0.45}}}}})
z = zusatz(st, 50)
assert z["10"]["Entgraten"]["preis"] == 0.3, "Preis der Stufe geht dem Preis von Hand (0,80) vor"
assert z["20"]["Entgraten"]["preis"] == 0.45, "Ausnahme je Position"
assert z["50"]["Entgraten"]["preis"] == 0.3
assert z["10"]["Entgraten"]["quelle_preis"] == zusatz_mehr.QUELLE_STUFE
assert z0["10"]["Entgraten"]["preis"] == 0.8 and z0["20"]["Entgraten"]["preis"] == 0.5
assert z["10"]["Feuerverzinken"]["preis"] == z0["10"]["Feuerverzinken"]["preis"], "andere Arbeiten unverändert"
p1 = preise(st, 50)
assert p1["10"] < basis["10"], (p1, basis)
ok(f"Preis je Stufe: Entgraten 0,30 statt 0,80 von Hand, Pos. 20 Ausnahme 0,45; Preis Pos. 10 "
   f"{basis['10']:.2f} -> {p1['10']:.2f} €")

# ------------------------------------------------------------------ 3 Lernkurve entfällt, Sperrgut bleibt
tab_l = dict(tab, zusatzarbeiten=[dict(z, lernkurve="10 = 0,5") if z.get("name") == "Entgraten" else z
                                  for z in tab["zusatzarbeiten"]])
pos_l = [dict(p, zusatz=json.dumps([dict(name="Entgraten")])) if p["pos"] == 10 else p for p in pos]


def entgraten(st_, tabellen):
    k2 = staffeln.stufe_kopf(kopf, st_)
    p = dict(pos_l[0], stueck=50)
    return rechnen.zusatz_werte(p, rechnen.position_werte(p, k2, k, tabellen), tabellen, k2)[0]


ohne = entgraten(stufe(), tab_l)
mit = entgraten(stufe(**{ZP: {"Entgraten": {"preis": 0.5}}}), tab_l)
assert abs(ohne["betrag"] - ohne["menge"] * 0.5 * 0.5) < 1e-9 and abs(mit["betrag"] - mit["menge"] * 0.5) < 1e-9, \
    (ohne, mit)
ok("Lernkurve gilt ohne Preis der Stufe (0,25 €), mit Preis der Stufe nicht (0,50 €)")

# ------------------------------------------------------------------ 4 Preisstaffel am Eintrag
pos_s = [dict(p, zusatz=json.dumps(ZUSATZ.get(str(p["pos"]), []) + (
    [dict(name="Galvanisch verzinken", preis_staffel="ab 40 = 1,00; ab 400 = 0,70")] if p["pos"] in (10, 20) else []),
    ensure_ascii=False)) for p in db.positionen(aid)]
kg_teil = zusatz(stufe(), 1, pos_s)["10"]["Galvanisch verzinken"]["menge"]
klein = zusatz(stufe(), 1, pos_s)           # 2 Teile: unter der ersten Zeile -> Preis ohne Staffel (1,20)
assert klein["10"]["Galvanisch verzinken"]["preis"] == 1.2 and "quelle_preis" not in klein["10"]["Galvanisch verzinken"]
mittel_n = int(60 / kg_teil) + 1
mittel = zusatz(stufe(), mittel_n, pos_s, schl=("10", "20"))
e = mittel["10"]["Galvanisch verzinken"]
assert e["preis"] == 1.0 and e["quelle_preis"] == zusatz_mehr.QUELLE_STAFFEL, e
assert abs(e["staffel_menge"] - (e["menge"] + mittel["20"]["Galvanisch verzinken"]["menge"]) * mittel_n) < 1e-6
gross = zusatz(stufe(), mittel_n * 10, pos_s, schl=("10", "20"))["10"]["Galvanisch verzinken"]
assert gross["preis"] == 0.7, gross
# Staffel am Eintrag schaltet die Stammdaten-Staffel ab; der Preis je Stufe geht der Staffel am Eintrag vor
tab_s = dict(tab, zusatzarbeiten=[dict(z, staffel="1 = 5") if z.get("name") == "Galvanisch verzinken" else z
                                  for z in tab["zusatzarbeiten"]])
k2 = staffeln.stufe_kopf(kopf, stufe())
lauf = [dict(p, stueck=mittel_n if p["pos"] in (10, 20) else None) for p in pos_s]
kz, _ = rechnen.kalkulation(k2, lauf, rechnen.optimieren(k2, lauf, k, tab_s, E), k, tab_s, E)
assert next(x for x in kz[0]["zusatzarbeiten"] if x["name"] == "Galvanisch verzinken")["preis"] == 1.0
sp = zusatz(stufe(**{ZP: {"Galvanisch verzinken": {"preis": 0.5}}}), mittel_n, pos_s, schl=("10", "20"))
assert sp["10"]["Galvanisch verzinken"]["preis"] == 0.5
ok(f"Preisstaffel am Eintrag nach kg aller Positionen: 2 Teile 1,20 (Stamm), {mittel_n} Sätze 1,00, "
   f"{mittel_n * 10} Sätze 0,70; geht der Stammdaten-Staffel vor, Preis der Stufe geht ihr vor")

# ------------------------------------------------------------------ 5 Fixanteil und Mindestbetrag
st_fix = stufe(**{ZP: {"Feuerverzinken": {"fix": 80.0, "mindest": 0.0}}})
for n in (10, 100):
    a, b = zusatz(stufe(), n, schl=("10", "20")), zusatz(st_fix, n, schl=("10", "20"))
    teile = 2 * n
    assert abs(b["10"]["Feuerverzinken"]["fix_teil"] - 80.0 / teile) < 1e-9
    assert b["10"]["Feuerverzinken"]["mindest"] == 0.0
    if n == 100:      # über dem Mindestbetrag: genau der Fixanteil kommt dazu
        assert abs(b["10"]["Feuerverzinken"]["teil"] - a["10"]["Feuerverzinken"]["teil"] - 0.4) < 1e-9
pos_f = [dict(p, zusatz=json.dumps([dict(name="Feuerverzinken", fix=50.0)])) if p["pos"] == 10 else p for p in pos]
assert abs(zusatz(stufe(), 25, pos_f, schl=("10",))["10"]["Feuerverzinken"]["fix_teil"] - 2.0) < 1e-9
assert abs(zusatz(st_fix, 25, pos_f, schl=("10",))["10"]["Feuerverzinken"]["fix_teil"] - 3.2) < 1e-9
ok("Fixanteil je Auftrag: 80 € auf 20 bzw. 200 Teile umgelegt; Fix am Eintrag 50 €, die Stufe überschreibt ihn; "
   "Mindestbetrag der Stufe 0 €")

# ------------------------------------------------------------------ 6 nur € je Stück
st_s = stufe(**{ZP: {"Senken": {"preis": 0.25, "fix": 99.0, "mindest": 500.0}}})
s = zusatz(st_s, 30)["20"]["Senken"]
assert s["preis"] == 0.25 and "fix" not in s and "fix_teil" not in s and s["mindest"] == 0.0, s
ok("Senken (nur € je Stück): anderer Preis je Stück ja, Fixanteil und Mindestbetrag nein")

# ------------------------------------------------------------------ 7 Preis = Verkaufspreis
v0 = zusatz(stufe(), 30)["50"]["Biegen"]
v = zusatz(stufe(**{ZP: {"Biegen": {"preis": 2.5, "kosten": 1.0}}}), 30)["50"]["Biegen"]
assert v0["vk"] and v["vk"] and v["preis"] == 2.5 and abs(v["kosten_teil"] - v["menge"] * 1.0) < 1e-9, v
ok("Preis = Verkaufspreis: Verkauf 2,50 und interne Kosten 1,00 je Stufe")

# ------------------------------------------------------------------ 8 Prüfsumme je Stufe
s1, s2 = stufe(1), stufe(2)
s1p = stufe(1, **{ZP: {"Entgraten": {"preis": 0.3}}})
alle = [s1, s2]
mz = mz_fuer(1, 20) + mz_fuer(2, 40)
z_alt = staffeln.rechnen_alle(kopf, pos, mz, k, tab, E, stufen_daten=alle)
alle_neu = [s1p, s2]
k1 = [staffeln.lauf_kennung(g, st_, [m for m in mz if m["stufe_id"] == st_["id"]]) for st_ in alle]
k2_ = [staffeln.lauf_kennung(g, st_, [m for m in mz if m["stufe_id"] == st_["id"]]) for st_ in alle_neu]
assert k1[0] != k2_[0] and k1[1] == k2_[1]
z_neu = staffeln.rechnen_alle(kopf, pos, mz, k, tab, E, stufen_daten=alle_neu)
assert z_neu[1]["preis_einheit"] == z_alt[1]["preis_einheit"] and z_neu[0]["preis_einheit"] != z_alt[0]["preis_einheit"]
ok("Preis in Stufe 1 macht nur Stufe 1 veraltet und ändert nur ihren Preis")

# ------------------------------------------------------------------ 9 Einzelangebot = Stufe
for p in pos:
    db.position_aendern(p["id"], "zusatz", p["zusatz"])
st_db = dict(stufe(**{ZP: {"Entgraten": {"preis": 0.3}, "Feuerverzinken": {"fix": 40.0}}}), id=1)
haupt = db.angebot(aid)
inh = staffel_einzelangebot.inhalt(haupt, db.positionen(aid, mit_alternativen=True), st_db, mz_fuer(1, 30), k, tab)
assert zusatz_mehr.preise_im_kopf(inh["kopf"]) == zusatz_mehr.preise_lesen(
    {"Entgraten": {"preis": 0.3}, "Feuerverzinken": {"fix": 40.0}}), inh["kopf"].get("zusatz")
ep = [w for _, w in inh["positionen"]]
k_e = dict(haupt, **inh["kopf"])
erg = rechnen.optimieren(k_e, ep, k, tab, E)
kz_e, _ = rechnen.kalkulation(k_e, ep, erg, k, tab, E)
z_st = zusatz(st_db, 30, schl=("10",))
e_e = {x["name"]: x for x in kz_e[[str(p["pos"]) for p in ep].index("10")]["zusatzarbeiten"]}
for n in ("Entgraten", "Feuerverzinken"):
    assert abs(e_e[n]["teil"] - z_st["10"][n]["teil"]) < 1e-9, (n, e_e[n], z_st["10"][n])
ok("Einzelangebot der Stufe trägt die Preise der Stufe im Kopf und rechnet dieselben Zusatzarbeiten je Teil")

# ------------------------------------------------------------------ 10 allgemeine Zusatzarbeiten je Stufe
e1 = zusatz_global.neu("Verpackung Sonder", 1, "pauschal", 45.0)
e2 = zusatz_global.neu("Prüfprotokoll", 2, "Stück", 30.0)
k_z = dict(kopf, zusatz={zusatz_global.SCHLUESSEL: [e1, e2]})
st_g = stufe(**{staffeln.ZUSATZ_GLOBAL: {e1["id"]: {"preis": 90.0}, e2["id"]: {"menge": 3}}})
z = {x["id"]: x for x in staffeln.stufe_zusatz(k_z, st_g)}
assert z[e1["id"]]["preis"] == 90.0 and z[e1["id"]]["menge"] == 1 and z[e2["id"]]["menge"] == 3.0
zeilen, summe = staffeln.stufe_zusatz_zeilen(k_z, st_g, 1000.0)
assert summe == 90.0 + 3 * 30.0, summe
assert staffeln.stufe_kontext(k_z, st_g)["zusatz"][zusatz_global.SCHLUESSEL][0]["preis"] == 90.0
pz = staffeln.rechnen_alle(k_z, pos, mz_fuer(1, 50), k, tab, E, stufen_daten=[stufe()])
pg = staffeln.rechnen_alle(k_z, pos, mz_fuer(1, 50), k, tab, E, stufen_daten=[st_g])
assert [x["preis_einheit"] for x in pz] == [x["preis_einheit"] for x in pg]
assert staffeln.lauf_kennung(g, stufe(), mz_fuer(1, 50)) == staffeln.lauf_kennung(g, st_g, mz_fuer(1, 50))
ok("Allgemeine Zusatzarbeiten: Preis 90 € bzw. Menge 3 in der Stufe, Stückpreise und Prüfsumme unverändert")

print("Alle Prüfungen Zusatzarbeiten je Staffel bestanden.")
