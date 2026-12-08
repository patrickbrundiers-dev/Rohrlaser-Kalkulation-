"""C-2026-008 Nachstellung B2/B3 (deterministisch, Beispielangebot aus tests/beispiel_angebot.py).
B2: Satz mit unterschiedlicher Satzanzahl je Position -> Angebotsdokument (ausgabe.angebot) und Kalkulation/Kopf
    (summen.verkauf + rundung_cent, wie Angebotsfenster._summen_mit_rundung) weichen ab.
B3: Alternativposition in der an rechnen.kalkulation übergebenen Liste senkt das Material der Hauptpositionen."""
import json, sys, tempfile
from pathlib import Path
REPO = Path(sys.argv[1]); sys.path.insert(0, str(REPO / "programm")); sys.path.insert(0, str(REPO / "tests"))
import beispiel_angebot
from rohrlaser import ausgabe, rechnen
from rohrlaser.datenbank import Datenbank
db = Datenbank(Path(tempfile.mkdtemp()) / "r.db")
aid = beispiel_angebot.anlegen(db)
kopf0, pos0 = db.angebot(aid), db.positionen(aid)
k, tab = db.kontext(), db.tabellen(); e = rechnen.einstellungen_angebot(kopf0, rechnen.einstellungen_fest(tab, db.einstellungen()))
def lauf(pos):
    kopf = dict(kopf0); erg = rechnen.optimieren(kopf, pos, k, tab, e); kopf["ergebnis"] = erg
    z, s = rechnen.kalkulation(kopf, pos, erg, k, tab, e); a = ausgabe.angebot(kopf, pos, z, k, e)
    return z, s, a
out = {}
# B2: Pos. 30 (je Satz 3) 12 Stück = 4 Sätze, Pos. 40 (je Satz 4) 48 Stück = 12 Sätze
pos = [dict(p, stueck=48) if p["pos"] == 40 else dict(p) for p in pos0]
z, s, a = lauf(pos)
satz = next(x for x in a["zeilen"] if x["art"] == "satz")
out["B2"] = dict(hinweis_pos40=next(x["hinweis"] for x in z if x and x["pos"] == 40),
                 kalkulation_verkauf=round(s["verkauf"], 2), kopf_mit_rundung=round(s["verkauf"] + a["rundung_cent"], 2),
                 pdf_netto=a["netto"], satz_menge=satz["menge"], satz_preis=satz["preis"], satz_gesamt=satz["gesamt"],
                 kalk_teile_pos30=next(x["stueck"] for x in z if x and x["pos"] == 30))
# B3
z1, s1, _ = lauf(pos0)
p10 = next(p for p in pos0 if p["pos"] == 10)
alt = dict(p10, id=999999, alt_gruppe=p10["id"], alt_kennung="A", alt_status="offen")
z2, s2, _ = lauf(pos0 + [alt])
out["B3"] = dict(material_vorher=round(s1["material"], 2), material_mit_alt=round(s2["material"], 2),
                 verkauf_vorher=round(s1["verkauf"], 2), verkauf_mit_alt=round(s2["verkauf"], 2),
                 stangen_vorher=s1["stangen"], stangen_mit_alt=s2["stangen"])
print(json.dumps(out, ensure_ascii=False, indent=1))
db.schliessen()
