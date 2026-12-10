"""C-2026-008 Paket 8 (C8-07): die Kalkulation ignoriert Alternativzeilen auch, wenn ein Aufrufer sie mitgibt.

Vorher zählte die Länge einer übergebenen Alternativposition in den Verteilschlüssel der Stangenkosten (rechnen.py,
laenge_gr): Material der Hauptpositionen sank von 759,51 € auf 692,85 €, Verkauf von 1.224,11 € auf 1.145,06 €
(Probe B3). Heute gibt kein Aufrufer eine gemischte Liste (alle nutzen db.positionen ohne Alternativen); dieser
Test ist der Wächter für künftige Aufrufer.
Geprüft wird mit dem Beispielangebot: Summen und Zeilen der Hauptpositionen mit und ohne Alternative bitgleich.

Aufruf: python tests/test_kalk_alternative_wache.py
"""
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
import beispiel_angebot  # noqa: E402
from rohrlaser import rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

db = Datenbank(Path(tempfile.mkdtemp()) / "r.db")
aid = beispiel_angebot.anlegen(db)
kopf0, pos0 = db.angebot(aid), db.positionen(aid)
k, tab = db.kontext(), db.tabellen()
e = rechnen.einstellungen_angebot(kopf0, rechnen.einstellungen_fest(tab, db.einstellungen()))


def lauf(pos):
    kopf = dict(kopf0)
    erg = rechnen.optimieren(kopf, pos, k, tab, e)
    kopf["ergebnis"] = erg
    return rechnen.kalkulation(kopf, pos, erg, k, tab, e)


z1, s1 = lauf(pos0)
p10 = next(p for p in pos0 if p["pos"] == 10)
alt = dict(p10, id=999999, alt_gruppe=p10["id"], alt_kennung="A", alt_status="offen", stueck=500)
z2, s2 = lauf(pos0 + [alt])
assert s1["stangen"] == s2["stangen"]
for name in ("material", "verkauf"):
    assert s1[name] == s2[name], (name, s1[name], s2[name])
assert s1 == s2, {n: (s1[n], s2.get(n)) for n in s1 if s1[n] != s2.get(n)}
assert z2[:len(z1)] == z1 and z2[len(z1):] == [None], z2[len(z1):]
print(f"OK     Alternative in der Liste: Material {s1['material']:.2f} €, Verkauf {s1['verkauf']:.2f} € – bitgleich, "
      "Alternativzeile ohne Kalkulation")
db.schliessen()
print("\nAlle Prüfungen bestanden.")
