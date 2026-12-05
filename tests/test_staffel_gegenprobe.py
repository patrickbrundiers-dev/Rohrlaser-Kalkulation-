"""Preisgegenprobe Staffel = normales Angebot für weitere Kopfwerte (A-2026-010, Abschnitt 3).

tests/test_staffel_wie_angebot.py prüft Rabatt, Verpackung, Finanzierung, Runden, Frachtfrei, Gewinn, Skonto,
Eilzuschlag, Zuschläge, Programmierung, Aufschlag, Mindestwert, feste Fracht, Preiseinheit, Neuteil und Baugruppe.
Hier dieselbe Gegenprobe (Menge des Angebots × f als normales Angebot gegen dieselbe Menge als Staffelstufe, Preis je
Einheit auf den Cent) für die Kopfwerte aus Befund A9-01: Werkszeugnis 3.1, Wiederholteil mit Programm, Radien und
Rohrart je Abmessung, ERP-Einkaufspreis, Gewinn auf Material und Rüsten als fester Betrag. Aufschläge auf Blech/Zukauf
sind nicht abgedeckt, weil das Beispielangebot nur Rohre enthält (offener Punkt im Befundregister).

Aufruf: python tests/test_staffel_gegenprobe.py
"""
import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
import beispiel_angebot  # noqa: E402
from rohrlaser import ausgabe, rechnen, staffeln  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

CENT = 0.005 + 1e-9


def angebotspreise(kopf, pos, k, tab, e):
    kopf = dict(kopf)
    erg = rechnen.optimieren(kopf, pos, k, tab, e)
    kopf["ergebnis"] = erg
    zeilen, _ = rechnen.kalkulation(kopf, pos, erg, k, tab, e)
    out = {}
    for z in ausgabe.angebot(kopf, pos, zeilen, k, e)["zeilen"]:
        if z["art"] == "teil":
            out[str(z["pos"])] = z["preis"]
        elif z["art"] == "satz":
            out[str(z["satz"])] = z["preis"]
    return out


def staffelpreise(kopf, pos, f, k, tab, e):
    mz = [dict(id=1000 + i, stufe_id=1, schluessel=schl, menge=int(menge * f))
          for i, (schl, _, menge) in enumerate(staffeln.auswahl(pos)) if menge]
    return {z["schluessel"]: z for z in staffeln.rechnen_alle(kopf, pos, mz, k, tab, e, stufen_daten=[dict(id=1, nr=1)])}


def skaliert(pos, f):
    return [dict(p, stueck=p["stueck"] * f) if isinstance(p.get("stueck"), (int, float)) else dict(p) for p in pos]


tmp = Path(tempfile.mkdtemp())
db = Datenbank(tmp / "rohrlaser.db")
aid = beispiel_angebot.anlegen(db)
kopf0, pos = db.angebot(aid), db.positionen(aid)
k, tab = db.kontext(), db.tabellen()
E0 = dict(rechnen.einstellungen_fest(tab, db.einstellungen()), zeugnis_preis=35.0)
p10 = next(p for p in pos if p["pos"] == 10)
RR, QR, RE = "RR 42,4x2,0|S235-10219", "QR 40x40x3|S235-10219", "RE 60x40x3|S355-10219"
FAELLE = {
    "Werkszeugnis 3.1": dict(zeugnis_31="ja"),
    "Wiederholteil mit Programm": dict(wiederholt=json.dumps([p10["id"]])),
    "Radien je Abmessung": dict(radien={QR: 12.0, RE: 12.0}),
    "Rohrart je Abmessung": dict(rohrarten={RR: "nahtlos", RE: "nahtlos"}),
    "ERP-Einkaufspreis": dict(erp_preise={RR + "|": dict(preis=9.5, datum="2026-12-01", direkt=True)}),
    "Gewinn auf Material": dict(gewinn_material=4.0),
    "Rüsten als fester Betrag": dict(ruesten_abmessung_eur=40.0, ruesten_angebot_eur=25.0),
}
n = 0
for name, werte in FAELLE.items():
    kopf = dict(kopf0, **werte)
    e = rechnen.einstellungen_angebot(kopf, E0)
    for f in (1, 3):
        ang = angebotspreise(kopf, skaliert(pos, f), k, tab, e)
        st = staffelpreise(kopf, pos, f, k, tab, e)
        for schl, preis in ang.items():
            z = st.get(schl)
            assert z is not None and z.get("preis_einheit") is not None, (name, f, schl, z and z.get("hinweis"))
            assert abs(z["preis_einheit"] - preis) < CENT, \
                f"{name} × {f}, {schl}: Angebot {preis} €, Staffel {z['preis_einheit']} € ({z.get('hinweis')})"
            n += 1
    print("OK    ", f"{name}: Staffel = Angebot bei Menge × 1 und × 3")
db.schliessen()
print(f"Alle Prüfungen der Preisgegenprobe bestanden ({n} Preise je Einheit auf den Cent gleich).")
