"""C-2026-010 Paket E: Preisschicht der Staffeln absichern (nur Tests, keine Änderung an der Rechnung).

Eine Stufe mit drei Mengenzeilen (Satz Rahmen, Pos. 10, Pos. 20) als ein gemeinsamer Auftrag, echte Mengenläufe aus
dem Beispielangebot. Geprüft wird die Aufteilung der Werte, die für die ganze Stufe gelten:
1. Nebenkosten pauschal: auf die Zeilen nach Anteil am Verkaufspreis, Summe = Betrag; eine Zeile allein bekommt alles.
2. Mindestpreis: gilt für die ganze Stufe; alle Zeilen um denselben Faktor auf die Ware angehoben, Summe = Mindestpreis.
3. Mindestmarge: jede Zeile erreicht sie (Anhebung je Zeile), ohne Mindestmarge bitgleich wie vorher.
4. Gestaffelter Gewinn: ein Satz nach dem Wert der ganzen Stufe für alle Zeilen.
5. Cent-Gegenprobe je Zeile: Gesamt = Preis je Einheit × Menge + Einmaliges (kaufmännisch gerundet), Netto =
   Herstellkosten + Gewinn + Fracht/Skonto, Marge = Gewinn ÷ (Selbstkosten + Gewinn); Summen der Stufe =
   staffel_vergleich.betraege.

Aufruf: python tests/test_staffel_2_0_preisschicht.py
"""
import copy
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import beispiel_angebot  # noqa: E402
from rohrlaser import rechnen, staffeln  # noqa: E402
from rohrlaser import staffel_vergleich as sv  # noqa: E402
from rohrlaser.ausgabe import kaufm_runden  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402

EPS = 1e-6


def ok(text):
    print("OK    ", text)


db = Datenbank(Path(tempfile.mkdtemp()) / "rohrlaser.db")
K, TAB, E = db.kontext(), db.tabellen(), db.einstellungen()
aid = beispiel_angebot.anlegen(db)
kopf, pos = db.angebot(aid), db.positionen(aid)
db.ergebnis_speichern(aid, rechnen.optimieren(kopf, pos, K, TAB, E))
kopf = db.angebot(aid)
EINST = rechnen.einstellungen_angebot(kopf, E)
STUFE = dict(id=1)
MZ = [dict(id=1, stufe_id=1, schluessel="Rahmen", menge=6), dict(id=2, stufe_id=1, schluessel="10", menge=72),
      dict(id=3, stufe_id=1, schluessel="20", menge=40)]
LZ = staffeln.stufe_lauf(kopf, pos, STUFE, MZ, K, TAB, EINST)
assert len(LZ) == 3 and all((x.get("bausteine") or {}).get("verkauf") for x in LZ), "Mengenlauf ohne Preis"


def bepreisen(stufe=None, einst=None, lz=LZ, mz=MZ, mit_anhebung=False):
    st = dict(STUFE, **(stufe or {}))
    out = staffeln._bepreisen(copy.deepcopy(lz), st, [dict(z, **(stufe or {})) for z in mz],
                              dict(EINST, **(einst or {})), mz, pos)
    return [(x, anh) for x, _, _, anh in out] if mit_anhebung else [x for x, _, _, _ in out]


def p(x):
    return x["preis"]


def kern(zeilen):
    """Preise und Gewinn je Zeile (ohne die wirksamen Werte selbst, die den neuen Wert ja nennen)."""
    return [(x["preis_einheit"], x["preis_gesamt"], p(x)["gewinn_gesamt"], p(x)["marge"]) for x in zeilen]


basis = bepreisen()
assert all(isinstance(x.get("preis_einheit"), (int, float)) for x in basis), [x.get("hinweis") for x in basis]

# ------------------------------------------------------------------ 1 Nebenkosten pauschal
mit = bepreisen(dict(neben_pauschal=300.0))
vk = [x["bausteine"]["verkauf"] for x in LZ]
anteile = [p(m)["neben"] - p(b)["neben"] for m, b in zip(mit, basis)]
assert abs(sum(anteile) - 300.0) < EPS, anteile
for a, v in zip(anteile, vk):
    assert abs(a - 300.0 * v / sum(vk)) < EPS, (a, v)
allein = bepreisen(dict(neben_pauschal=300.0), lz=LZ[1:2], mz=MZ[1:2])
assert abs(p(allein[0])["neben"] - p(bepreisen(lz=LZ[1:2], mz=MZ[1:2])[0])["neben"] - 300.0) < EPS
assert all(m["preis_gesamt"] > b["preis_gesamt"] for m, b in zip(mit, basis))
ok(f"Nebenkosten pauschal 300 € nach Verkaufspreis verteilt: {[round(a, 2) for a in anteile]}")

# ------------------------------------------------------------------ 2 Mindestpreis der Stufe
ware = sum(p(x)["ware"] for x in basis)
ziel = round(ware * 1.5, 2)
hoch_anh = bepreisen(einst=dict(mindestpreis=ziel), mit_anhebung=True)
hoch = [x for x, _ in hoch_anh]
# Anhebung auf die Ware nach Skonto (neue Preisregeln): Ware + Anhebung × (1 − Skonto) = Ware × Faktor
gehoben = [p(h)["ware"] + anh * (1 - p(h)["skonto_anteil"]) for h, anh in hoch_anh]
faktoren = [g / p(b)["ware"] for g, b in zip(gehoben, basis)]
assert max(faktoren) - min(faktoren) < 1e-9 and abs(faktoren[0] - ziel / ware) < 1e-9, faktoren
assert abs(sum(gehoben) - ziel) < 1e-6
assert all(h["preis_gesamt"] > b["preis_gesamt"] for h, b in zip(hoch, basis))
assert kern(bepreisen(einst=dict(mindestpreis=round(ware * 0.5, 2)))) == kern(basis), "unter dem Wert der Stufe: unverändert"
ok(f"Mindestpreis {ziel:.2f} € für die ganze Stufe: alle Zeilen × {faktoren[0]:.3f}, Summe Ware = Mindestpreis")

# ------------------------------------------------------------------ 3 Mindestmarge je Zeile
margen = [p(x)["marge"] for x in basis]
mm = round(max(margen) + 0.05, 3)
mit_mm = bepreisen(einst=dict(mindestmarge=mm, mindestmarge_staffel="ja"))
for x in mit_mm:
    assert p(x)["marge"] >= mm - 1e-6, (p(x)["marge"], mm)
    assert p(x)["mindestmarge_anhebung"] > 0 and "Mindestmarge" in (x.get("hinweis") or "")
assert kern(bepreisen(einst=dict(mindestmarge=mm, mindestmarge_staffel="nein"))) == kern(basis)
assert kern(bepreisen(einst=dict(mindestmarge=min(margen) / 2, mindestmarge_staffel="ja"))) == kern(basis)
ok(f"Mindestmarge {100 * mm:.1f} %: jede Zeile angehoben; ausgeschaltet oder erreicht bitgleich")

# ------------------------------------------------------------------ 4 gestaffelter Gewinn
gb = sum(p(x)["gewinn_basis"] for x in basis)
stufen = dict(gewinn_bis_1=gb / 2, gewinn_satz_1=0.30, gewinn_bis_2=gb * 2, gewinn_satz_2=0.20, gewinn_satz_3=0.10)
gest = bepreisen(einst=stufen)
satz = staffeln.gewinn_satz(gb, rechnen.gewinn_stufen(dict(EINST, **stufen)))
assert 0.10 < satz < 0.30
for x in gest:
    assert abs(x["wirksam"]["gewinn"] - satz) < 1e-12, (x["wirksam"]["gewinn"], satz)
ok(f"Gestaffelter Gewinn: ein Satz {100 * satz:.2f} % für alle Zeilen der Stufe (Basis {gb:.2f} €)")

# ------------------------------------------------------------------ 5 Cent-Gegenprobe
for fall, zeilen in (("Grund", basis), ("Nebenkosten", mit), ("Mindestpreis", hoch), ("Mindestmarge", mit_mm),
                     ("Gewinnstaffel", gest)):
    for x in zeilen:
        pr = p(x)
        assert pr.get("preis_hand") is None
        einmalig = pr.get("einmalig") or 0.0
        assert abs(x["preis_gesamt"] - kaufm_runden(x["preis_einheit"] * x["menge"] + einmalig, 2)) < 1e-9, fall
        u = staffeln.uebersicht(x)
        assert abs(u["herstell"] + u["gewinn"] + u["fracht_skonto"] - x["preis_gesamt"]) < 1e-9
        ware_ende = pr["selbst_gesamt"] + pr["gewinn_gesamt"]
        assert abs(pr["marge"] - pr["gewinn_gesamt"] / ware_ende) < 1e-12
    b, grund = sv.betraege(zeilen)
    assert grund is None and abs(b["netto"] - sum(x["preis_gesamt"] for x in zeilen)) < 1e-9
    assert abs(b["gewinn"] - sum(p(x)["gewinn_gesamt"] for x in zeilen)) < 1e-9
ok("Cent-Gegenprobe je Zeile und Summen der Stufe in allen Fällen")

print("OK: Preisschicht der Staffeln (C-2026-010 Paket E)")
