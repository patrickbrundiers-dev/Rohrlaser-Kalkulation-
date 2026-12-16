"""Vieleckrohr als eigene Profilform (Algorithmus 3.0 Q2, E-4; vieleckprofile.py).

V1 Formeln: Seite, Umfang, Fläche, Eckmaß, Hüllrechteck, Umriss, Profil-ID 'PG6 40x2' hin und zurück.
V2 Stammdaten/Kalkulation: Fläche, Hüllkreis, Umfang/Trennschnitt, profil_aus_name, Profil-neu-Dialog (ID, Vorschlag),
   Skizze (Hüllrechteck, echter Umriss), ungültige Maße.
V3 STEP: V6/V8 als Vieleckrohr mit 'PG6 40x2'/'PG8 60x3', alle übrigen Messwerte wie beim Sonderprofil vorher
   (Hüllrechteck, Schneidweg, Enden); Sechskant mit runder Bohrung (Mutter-artig) bleibt Sonderprofil.
V4 Übernahme ins Angebot: Profil wird in den Stammdaten angelegt (A = SW, B = n), zweites Teil findet es, Gewicht aus
   der Formel, Schneidweg der Position = STEP, Kalkulation läuft ohne Fehler.

Aufruf: python tests/test_vieleckrohr.py   (braucht PostgreSQL: werkzeuge/mit_pg.py)
"""
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
sys.path.insert(0, str(HIER.parent / "programm"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import optimierung, skizze, stammdaten, step, vieleckprofile as vp  # noqa: E402

fehler = []


def pruef(bed, text):
    if not bed:
        fehler.append(text)
        print("FEHLER", text)


def nah(ist, soll, tol=1e-6):
    return ist is not None and abs(ist - soll) <= tol


# V1 Formeln
for n, sw, s in ((6, 40, 2), (8, 60, 3), (5, 30, 1.5), (12, 100, 4)):
    a = sw / 2
    seite = sw * math.tan(math.pi / n)
    pruef(nah(vp.seite(sw, n), seite) and nah(vp.umfang(sw, n), n * seite), f"V1 Umfang {n}/{sw}")
    pruef(nah(vp.flaeche(sw, n, s), n * math.tan(math.pi / n) * (a * a - (a - s) ** 2)), f"V1 Fläche {n}/{sw}")
    pruef(nah(vp.huellkreis(sw, n), sw / math.cos(math.pi / n)), f"V1 Eckmaß {n}/{sw}")
    aussen, innen = vp.umriss(sw, n, s)
    flaeche_poly = lambda p: abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]))) / 2  # noqa
    pruef(len(aussen) == n and nah(flaeche_poly(aussen) - flaeche_poly(innen), vp.flaeche(sw, n, s), 1e-6),
          f"V1 Umriss {n}/{sw}")
    br, h = vp.huelle(sw, n)
    us, vs = [x for x, _ in aussen], [y for _, y in aussen]
    pruef(nah(max(us) - min(us), br) and nah(max(vs) - min(vs), h) and nah(max(vs) + min(vs), 0.0),
          f"V1 Hülle {n}/{sw}: {br} x {h}")
    pid = vp.profil_id(sw, n, s)
    pruef(vp.aus_name(pid) == dict(form=vp.FORM, a=sw, b=n, wand=s), f"V1 Profil-ID {pid}")
pruef(nah(vp.huelle(40, 6)[0], 40 / math.cos(math.pi / 6)) and nah(vp.huelle(40, 6)[1], 40), "V1 Hülle 6-kant")
pruef(vp.profil_id(40, 6, 2) == "PG6 40x2" and vp.profil_id(60.3, 8, 2.5) == "PG8 60,3x2,5", "V1 Schreibweise")
for falsch in ("PG2 40x2", "PG13 40x2", "PG6 40x20", "PG6 40", "RE 40x20x2", "", None):
    pruef(vp.aus_name(falsch) is None, f"V1 ungültig erkannt: {falsch}")
pruef(vp.flaeche(40, 6.5, 2) is None and vp.umfang(40, 2) == 0.0 and vp.umriss(0, 6, 2) == [], "V1 ungültige Maße")
print("OK     V1 Formeln, Umriss, Hüllrechteck, Profil-ID")

# V2 Stammdaten, Kalkulation, Dialog, Skizze
p = dict(profil_id="PG6 40x2", form=vp.FORM, a=40, b=6, wand=2)
pruef(nah(stammdaten.flaeche_berechnet(p), vp.flaeche(40, 6, 2)), "V2 Fläche Stammdaten")
pruef(nah(stammdaten.huellkreis(p), vp.huellkreis(40, 6)), "V2 Hüllkreis")
pruef(vp.FORM in stammdaten.PROFILFORMEN and stammdaten.PROFILFORMEN.index(vp.FORM)
      < stammdaten.PROFILFORMEN.index("Sonderprofil"), "V2 Profilform in der Auswahl")
pruef(nah(optimierung.umfang(vp.FORM, 40, 6, 2), 6 * 40 * math.tan(math.pi / 6)), "V2 Umfang")
pruef(nah(optimierung.schnittlaenge(vp.FORM, 40, 6, 2), vp.umfang(40, 6)), "V2 Trennschnitt = Umfang")
pruef(optimierung.profil_aus_name("PG8 60x3") == dict(form=vp.FORM, a=60, b=8, wand=3), "V2 profil_aus_name")
from rohrlaser import profil_neu  # noqa: E402
pruef(profil_neu.profil_id(vp.FORM, 40, 6, 2) == "PG6 40x2", "V2 Profil-ID im Dialog")
v = profil_neu.vorschlag("pg6 40 x 2")
pruef(v and v["form"] == vp.FORM and v["profil_id"] == "PG6 40x2", f"V2 Vorschlag getippt: {v}")
qs = skizze.Querschnitt(p)
br, h = vp.huelle(40, 6)
pruef(nah(qs.B, br) and nah(qs.H, h) and len(qs.flaechen) == 4 and nah(qs.umfang, 2 * (br + h)), "V2 Skizze Hülle")
pruef(len(qs.umriss) == 2 and len(qs.umriss[0]) == 6, "V2 Skizze Umriss echt")
print("OK     V2 Stammdaten, Umfang/Trennschnitt, Profil-ID, Dialog, Skizze")

# V3 STEP-Messung
import step_messen  # noqa: E402
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut  # noqa: E402
import erzeuge_pruefteile_algorithmus as ep  # noqa: E402
import erzeuge_testteile as et  # noqa: E402

tmp = Path(tempfile.mkdtemp())
mutter = BRepAlgoAPI_Cut(ep.vieleck_prisma(6, 40, 300), et.zylinder((0, 0, -1), (0, 0, 1), 15, 302)).Shape()
et.schreibe(mutter, "N6_Sechskant_SW40_Bohrung30", tmp)


def messen(pfad):
    netze = Path(tempfile.mkdtemp(dir=tmp))
    mw = [dict(zip(step_messen.SPALTEN, z)) for z in step_messen.zeilen(Path(pfad), netze)]
    return step.lade_netze(mw, netze)


v6 = messen(HIER / "step_algorithmus" / "V6_Vieleckrohr6_SW40x2_L1000.step")[0]
v8 = messen(HIER / "step_algorithmus" / "V8_Vieleckrohr8_SW60x3_L1000.step")[0]
for m, n, sw, s in ((v6, 6, 40, 2), (v8, 8, 60, 3)):
    pruef(m["profilform"] == vp.FORM and m["profil_id_vorschlag"] == f"PG{n} {sw}x{s}",
          f"V3 {n}-kant: {m['profilform']} {m['profil_id_vorschlag']}")
    pruef("profil=sicher" in m["sicherheit"] and m["pruefstatus"] == "plausibel", f"V3 {n}-kant Status")
    br, h = vp.huelle(sw, n)
    pruef(sorted((float(m["abm_a"]), float(m["abm_b"]))) == sorted((round(br, 2), round(h, 2)))
          or abs(max(float(m["abm_a"]), float(m["abm_b"])) - max(br, h)) < 0.01,
          f"V3 {n}-kant Hülle wie gemessen: {m['abm_a']} x {m['abm_b']}")
    pruef(abs(float(m["ende_a"]) - vp.umfang(sw, n)) < 0.02, f"V3 {n}-kant Ende A {m['ende_a']}")
    pruef(step.profil_masse(m) == (sw, n), f"V3 {n}-kant Maße für die Stammdaten {step.profil_masse(m)}")
mu = messen(tmp / "N6_Sechskant_SW40_Bohrung30.step")[0]
pruef(mu["profilform"] != vp.FORM, f"V3 Sechskant mit runder Bohrung: {mu['profilform']}")
print("OK     V3 STEP: Vieleckrohr benannt, Messwerte wie vorher, Sechskant mit Bohrung bleibt Sonderprofil")

# V4 Übernahme ins Angebot und Kalkulation
from PySide6.QtWidgets import QApplication  # noqa: E402
import feste_zeiten  # noqa: E402
from rohrlaser import rechnen  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
app = QApplication.instance() or QApplication([])
db = Datenbank(tmp / "rohrlaser.db")
feste_zeiten.setzen(db)
k = db.kontext()
pruef(vp.FORM in (db.einstellung("profilformen") or vp.FORM), "V4 Profilform in der Auswahlliste der Datenbank")
erg = step.uebernehmen([v6], [], k, db.zeilen("gewinde"), None, "S235-10219", 10, neue_profile=True)
(pos,) = erg["positionen"]
neu = {pr["profil_id"]: pr for pr in erg.get("profile") or ()}
pruef(pos["profil_id"] == "PG6 40x2", f"V4 Profil der Position {pos['profil_id']}")
pr = neu.get("PG6 40x2") or {}
pruef(pr.get("form") == vp.FORM and pr.get("a") == 40 and pr.get("b") == 6 and pr.get("wand") == 2,
      f"V4 neues Profil {pr}")
pruef(abs(pos["schneidweg"] - float(v6["schneidweg"])) < 0.05, f"V4 Schneidweg {pos['schneidweg']} / {v6['schneidweg']}")
profile = {"PG6 40x2": dict(pr)}
pruef(step.finde_profil(v6, profile) == "PG6 40x2" and step.gleiches_profil(v6, pr), "V4 zweites Teil findet Profil")
pruef(step.finde_profil(v8, profile) is None, "V4 8-kant nimmt nicht das 6-kant-Profil")
pruef(step.profil_abweichung(v6, pr) is None, f"V4 keine Abweichung: {step.profil_abweichung(v6, pr)}")
db.profile_anlegen(erg.get("profile") or ())
a = db.angebot_neu(dict(kunde="Test", maschine="T11"))
db.position_neu(a, {n: x for n, x in pos.items() if not n.startswith("_") and n not in ("bohrbild", "gewinde_vorschlag")})
kopf, poss = db.angebot(a), db.positionen(a)
k, tab = db.kontext(), db.tabellen()
w = rechnen.position_werte(poss[0], kopf, k, tab)
st = rechnen.status(poss[0], w, kopf, k)
pruef("Doppelte Kontur" not in st, f"V4 Bohrungen gegenüber liegen auf verschiedenen Seiten: {st}")
pruef(w.get("querschnitt") is not None and nah(w["querschnitt"], float(v6["flaeche"]), 0.5),
      f"V4 Querschnitt {w.get('querschnitt')} / STEP {v6['flaeche']}")
pruef(nah(w.get("kg_m") or 0, vp.flaeche(40, 6, 2) * 7.85 / 1000, 0.01), f"V4 Gewicht {w.get('kg_m')} kg/m")
erg_opt = rechnen.optimieren(kopf, poss, k, tab)
einst = rechnen.einstellungen_angebot(kopf, db.einstellungen())
zeilen, summen = rechnen.kalkulation(kopf, poss, erg_opt, k, tab, einst)
pruef(len(zeilen) == 1, "V4 Kalkulation")
print("OK     V4 Übernahme: Profil angelegt (A = SW, B = n), wiedergefunden, Schneidweg wie STEP, Kalkulation")

# V5 DFM: B (Seitenzahl) ist kein Außenmaß – 4 mm Wand bei SW 40 ist plausibel (Codex-Befund #943)
from rohrlaser import dfm  # noqa: E402
r5 = {dfm.MASS_UNPLAUSIBEL: (0.5, "Warnung")}
pg = dict(form="Vieleckrohr", a=40, b=6, wand=4, profil_id="PG6 40x4")
pruef(not dfm._masse(dict(laenge=500), pg, 4, r5), f"V5 PG6 40x4 ohne Maßbefund: {dfm._masse(dict(laenge=500), pg, 4, r5)}")
pruef(dfm._masse(dict(laenge=500), dict(pg, wand=20), 20, r5), "V5 PG6 40x20 (fast voll) bleibt Befund")
print("OK     V5 DFM-Maßprüfung nutzt die Schlüsselweite, nicht die Seitenzahl")

if fehler:
    print(f"{len(fehler)} Fehler")
    sys.exit(1)
print("Alles in Ordnung.")
