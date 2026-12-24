"""Gewinde je Stufe (Plan „Zusatzarbeiten je Staffel“, Paket H, 24.12.2026), Rechenkern und Oberfläche:

1. Ohne Eintrag bleibt alles gleich (Preise, Prüfsumme), auch mit leeren Werten der Stufe.
2. Preis je Stufe (€ je Gewinde) geht dem Preis der Einstellungen und dem der Position (Gewindeliste) vor, nur in
   dieser Stufe; Ausnahme je Position.
3. Prüfsumme: ein Gewindepreis in Stufe 1 macht nur Stufe 1 veraltet.
4. Einzelangebot der Stufe rechnet denselben Gewindepreis wie die Stufe.
5. Bereinigen: nur preis (kein Fixanteil, kein Mindestbetrag), negative/ungültige Werte entfallen.
6. Oberfläche: Zeilen „Gewinde M8“ im Fenster der Stufe und in der Matrix, getrennt gespeichert.

Aufruf: python tests/test_gewinde_staffel.py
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
from rohrlaser import gewinde as gw, rechnen, staffel_einzelangebot, staffeln, zusatz_global, zusatz_mehr  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

GP = staffeln.GEWINDE_PREISE


def ok(text):
    print("OK    ", text)


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
k, tab, e_db = db.kontext(), db.tabellen(), db.einstellungen()
aid = beispiel_angebot.anlegen(db)
kopf = db.angebot(aid)
NAMEN = [g.get("gewinde") for g in tab["gewinde"]]
M8 = "M8" if "M8" in NAMEN else NAMEN[0]
GEW = {"10": f"4x{M8}", "20": f"2x{M8}"}
pos = [dict(p, gewinde=GEW.get(str(p["pos"]), p.get("gewinde"))) for p in db.positionen(aid)]
E = rechnen.einstellungen_angebot(kopf, rechnen.einstellungen_fest(tab, e_db))
STAMM = rechnen.gewinde_preis(f"1x{M8}", tab["gewinde"])


def stufe(sid=1, **kw):
    return dict(id=sid, nr=sid, kopf=json.dumps(kw, ensure_ascii=False) if kw else None)


def mz_fuer(sid, menge, schl=("10", "20")):
    return [dict(id=100 * sid + i, stufe_id=sid, schluessel=s, menge=menge) for i, s in enumerate(schl)]


def preise(st, menge, positionen=None):
    z = staffeln.rechnen_alle(kopf, positionen or pos, mz_fuer(st["id"], menge), k, tab, E, stufen_daten=[st])
    return {x["schluessel"]: x.get("preis_einheit") for x in z}


def gewinde_teil(st, menge, positionen=None):
    """Gewindepreis je Teil je Position im Lauf der Stufe ({Pos.: €})."""
    positionen = positionen or pos
    k2 = staffeln.stufe_kopf(kopf, st)
    lauf = [dict(p, stueck=menge if str(p["pos"]) in GEW else None) for p in positionen]
    erg = rechnen.optimieren(k2, lauf, k, tab, E)
    kz, _ = rechnen.kalkulation(zusatz_global.ohne(k2), lauf, erg, k, tab, E)
    return {str(lauf[i]["pos"]): z.get("gewinde_preis") for i, z in enumerate(kz) if z is not None}


# ------------------------------------------------------------------ 1 bitgleich ohne Eintrag
basis = preise(stufe(), 50)
assert preise(stufe(**{GP: {}}), 50) == basis
assert preise(dict(stufe(), kopf=json.dumps({GP: {M8: {"preis": None, "pos": {}}}})), 50) == basis
assert staffeln.stufe_kopf(kopf, stufe(**{GP: {}})) == staffeln.stufe_kopf(kopf, stufe())
assert rechnen.gewinde_preise_position(pos[0], kopf) == rechnen.gewinde_preise_position(pos[0])
g0 = gewinde_teil(stufe(), 50)
assert abs(g0["10"] - 4 * STAMM) < 1e-12 and abs(g0["20"] - 2 * STAMM) < 1e-12, g0
ok("ohne Gewindepreis der Stufe bleiben Preise und Kopf gleich")

# ------------------------------------------------------------------ 2 Preis der Stufe geht vor
st = stufe(**{GP: {M8: {"preis": 0.9}}})
g = gewinde_teil(st, 50)
assert abs(g["10"] - 3.6) < 1e-12 and abs(g["20"] - 1.8) < 1e-12, g
assert preise(st, 50) != basis
# geht der Gewindeliste der Position (Preis von Hand) vor
hand = [dict(p, gewinde_liste=gw.schreiben([dict(groesse=M8, anzahl=4, verfahren=None, laenge=None, zeit=None,
                                                  preis=2.5, quelle="hand", nach_schweissen=False)]))
        if str(p["pos"]) == "10" else p for p in pos]
assert abs(gewinde_teil(stufe(), 50, hand)["10"] - 10.0) < 1e-12
assert abs(gewinde_teil(st, 50, hand)["10"] - 3.6) < 1e-12
# Ausnahme je Position
st_pos = stufe(**{GP: {M8: {"preis": 0.9, "pos": {"20": {"preis": 1.1}}}}})
g = gewinde_teil(st_pos, 50)
assert abs(g["10"] - 3.6) < 1e-12 and abs(g["20"] - 2.2) < 1e-12, g
# andere Stufe unberührt
assert gewinde_teil(stufe(2), 50) == g0
ok("Preis der Stufe geht Einstellungen und Gewindeliste vor; Ausnahme je Position; nur in dieser Stufe")

# ------------------------------------------------------------------ 3 Prüfsumme
gem = staffeln._gemeinsam(kopf, pos, k, tab, E)
a = staffeln.lauf_kennung(gem, stufe(), mz_fuer(1, 50))
assert staffeln.lauf_kennung(gem, stufe(**{GP: {}}), mz_fuer(1, 50)) == a
assert staffeln.lauf_kennung(gem, st, mz_fuer(1, 50)) != a
ok("Prüfsumme: Gewindepreis macht die Stufe veraltet, leer nicht")

# ------------------------------------------------------------------ 4 Einzelangebot = Stufe
for p in pos:
    if str(p["pos"]) in GEW:
        db.position_aendern(p["id"], "gewinde", p["gewinde"])
st_db = dict(st, id=1)
haupt = db.angebot(aid)
inh = staffel_einzelangebot.inhalt(haupt, db.positionen(aid, mit_alternativen=True), st_db, mz_fuer(1, 30), k, tab)
assert zusatz_mehr.gewinde_preise_im_kopf(inh["kopf"]) == {M8: {"preis": 0.9}}, inh["kopf"].get("zusatz")
ep = [w for _, w in inh["positionen"]]
k_e = dict(haupt, **inh["kopf"])
erg = rechnen.optimieren(k_e, ep, k, tab, E)
kz_e, _ = rechnen.kalkulation(k_e, ep, erg, k, tab, E)
i10 = [str(p["pos"]) for p in ep].index("10")
assert abs(kz_e[i10]["gewinde_preis"] - 3.6) < 1e-12, kz_e[i10]["gewinde_preis"]
ok("Einzelangebot der Stufe trägt die Gewindepreise im Kopf und rechnet denselben Preis")

# ------------------------------------------------------------------ 5 Bereinigen
roh = {M8: {"preis": 0.9, "fix": 50, "mindest": 10, "pos": {"10": {"preis": -1}, 20: {"preis": 1.0, "fix": 3}}},
       "M6": {"preis": "x"}, "": {"preis": 1}}
assert zusatz_mehr.gewinde_preise_lesen(roh) == {M8: {"preis": 0.9, "pos": {"20": {"preis": 1.0}}}}
assert staffeln.gewinde_preise(stufe(**{GP: roh})) == {M8: {"preis": 0.9, "pos": {"20": {"preis": 1.0}}}}
assert staffeln.gewinde_preise(dict(stufe(**{GP: roh}), schluessel="10")) == {}
ok("nur € je Gewinde, ungültige Werte entfallen")

# ------------------------------------------------------------------ 6 Oberfläche
from PySide6.QtWidgets import QApplication  # noqa: E402
from rohrlaser import staffel_zusatz as sz  # noqa: E402

app = QApplication.instance() or QApplication([])
liste = sz.arbeiten(kopf, pos, k, tab)
zeile = next(a for a in liste if a.get("gewinde") == M8)
assert zeile["name"] == zusatz_mehr.GEWINDE_TITEL + M8 and zeile["nur_stueck"] and zeile["art"] == "€/Stück"
assert abs(zeile["preis"] - STAMM) < 1e-12 and {x["pos"] for x in zeile["pos"]} == {"10", "20"}
assert sz.gesperrt(zeile, "fix") and sz.gesperrt(zeile, "mindest") and sz.gesperrt(zeile, "kosten")
# Hauptangebot: Preis der Stufe im Kopf zählt nicht
k_mit = dict(kopf, zusatz={GP: {M8: {"preis": 0.9}}})
assert abs(next(a for a in sz.arbeiten(k_mit, pos, k, tab) if a.get("gewinde") == M8)["preis"] - STAMM) < 1e-12
seite = sz.ZusatzPreiseSeite(liste, st)
top = seite.zeilen[(zeile["name"], None)]
assert top.text(sz.PREIS) == "0,9" and top.text(sz.FIX) == "–", top.text(sz.PREIS)
assert seite.werte_gewinde() == {M8: {"preis": 0.9}} and zeile["name"] not in seite.werte()
top.setText(sz.PREIS, "1,25")
assert seite.werte_gewinde() == {M8: {"preis": 1.25}}
seite.leeren()
assert seite.werte_gewinde() == {}
inhalt = sz.matrix_zeilen(liste, [st, stufe(2)])
assert next(p for a, p in inhalt if a.get("gewinde") == M8) == [0.9, None]
alt = {M8: {"preis": 0.9}}
assert sz.zusammenfuehren_gewinde(alt, M8, 1.0) == {M8: {"preis": 1.0}}
assert sz.zusammenfuehren_gewinde(alt, M8, None) == {}
ok("Oberfläche: Zeile Gewinde je Größe, nur Preis, getrennt gespeichert, Matrix")

print("Alles in Ordnung.")
