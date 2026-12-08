"""Satz mit ungleicher Anzahl Sätze im Angebot (C-2026-008 C8-03, Entscheidung E-03):
- U1 Positionen eines Satzes ergeben verschiedene Anzahlen Sätze (Pos. 30: 12 Stück à 3 = 4 Sätze, Pos. 40: 48 Stück
  à 4 = 12 Sätze): das Angebot zeigt die Teile einzeln mit eigenen Stückpreisen, keine Satzzeile; PDF-Netto =
  Verkaufspreis im Kopf (Kalkulation + Rundung der Zeilen); das Fenster meldet den Fall weiter
- U2 gleiche Anzahl Sätze: Satzzeile wie bisher (Menge = Anzahl Sätze)
- U3 CSV/ERP mit „Satz als eine Zeile“: der ungleiche Satz bleibt in einzelnen Zeilen, Summe = PDF-Netto
- U4 nur aktive Positionen zählen: eine inaktive Position mit anderer Anzahl ändert nichts

Aufruf: python tests/test_satz_ungleich.py
"""
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))

import beispiel_angebot  # noqa: E402

from rohrlaser import ausgabe, export, rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


def zahl(t):
    return float(str(t).replace(",", ".")) if str(t).strip() else 0.0


db = Datenbank(Path(tempfile.mkdtemp()) / "r.db")
aid = beispiel_angebot.anlegen(db)
kopf0, pos0 = db.angebot(aid), db.positionen(aid)
k, tab = db.kontext(), db.tabellen()
E = rechnen.einstellungen_angebot(kopf0, rechnen.einstellungen_fest(tab, db.einstellungen()))
assert {p["pos"]: p.get("satz") for p in pos0 if p.get("satz")} == {30: "Rahmen", 40: "Rahmen"}


def lauf(pos):
    kopf = dict(kopf0)
    erg = rechnen.optimieren(kopf, pos, k, tab, E)
    kopf["ergebnis"] = erg
    z, s = rechnen.kalkulation(kopf, pos, erg, k, tab, E)
    return kopf, erg, z, s, ausgabe.angebot(kopf, pos, z, k, E)


# U1
pos = [dict(p, stueck=48) if p["pos"] == 40 else dict(p) for p in pos0]
kopf, erg, z, s, a = lauf(pos)
assert not [x for x in a["zeilen"] if x["art"] in ("satz", "satzteil")], a["zeilen"]
teil = {x["pos"]: x for x in a["zeilen"] if x["art"] == "teil"}
assert teil[30]["menge"] == 12 and teil[40]["menge"] == 48, teil
assert a["netto"] == round(s["verkauf"] + a["rundung_cent"], 2), (a["netto"], s["verkauf"], a["rundung_cent"])
assert abs(a["netto"] - s["verkauf"]) < 0.05 * len(teil), (a["netto"], s["verkauf"])
assert "unterschiedliche Anzahl Sätze (4 / 12)" in next(x["hinweis"] for x in z if x and x["pos"] == 40)
ok(f"U1 ungleiche Anzahl Sätze (4 / 12): Teile einzeln, PDF {a['netto']:.2f} € = Kopf (vorher Satz 12 × Satzpreis)")

# U3
P = {c: i for i, c in enumerate(export.POSITION_SPALTEN)}
kz, pz = export.daten(kopf, pos, erg, z, s, k, tab, E, als_satz=True)
assert [r[P["Pos."]] for r in pz] == ["10", "20", "30", "40", "50"], [r[P["Pos."]] for r in pz]
assert round(sum(zahl(r[P["Preis"]]) for r in pz), 2) == a["netto"]
ok("U3 CSV mit Satz als eine Zeile: ungleicher Satz in einzelnen Zeilen, Summe = PDF-Netto")

# U2
_, _, _, _, a2 = lauf(pos0)
satz = [x for x in a2["zeilen"] if x["art"] == "satz"]
assert len(satz) == 1 and satz[0]["menge"] == 4, satz
ok("U2 gleiche Anzahl Sätze: Satzzeile wie bisher (4 Sätze)")

# U4
inaktiv = dict(next(p for p in pos0 if p["pos"] == 40), id=999999, pos=45, stueck=40, alt_gruppe=pos0[0]["id"],
               alt_kennung="A", alt_status="offen")
assert ausgabe.saetze_einzeln(pos0 + [inaktiv], lambda p: max(rechnen._n(p.get("je_satz")), 1)) == set()
assert ausgabe.saetze_einzeln(pos, lambda p: max(rechnen._n(p.get("je_satz")), 1)) == {"Rahmen"}
ok("U4 nur aktive Positionen zählen (Alternative mit anderer Anzahl ändert nichts)")
db.schliessen()
print("Alle Tests Satz mit ungleicher Anzahl bestanden.")
