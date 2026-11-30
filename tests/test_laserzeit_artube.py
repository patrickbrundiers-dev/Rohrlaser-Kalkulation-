"""Laserzeit genauer (Plan ArTube-Unterlagen Paket 2 und 7, Patrick 12.11.2026 „Alles einbauen“; zeit_zusatz.py):
- Z1 Regeln: Seiten, Drehzeit je Seitenwechsel, Messzyklen, Active Tilt, Abfall zerteilen, Anfahrweg mit Überlappung,
  dicke Wand mit N₂, Schnittqualität (auch Kleines Rohr automatisch), Ausrichten, Lademinimum, Entladegrenze
- Z2 Angebot ohne neue Maschinenfelder: alle neuen Zeitanteile 0, Laserzeit bitgleich mit dem alten Rechenweg
- Z3 Angebot mit Feldern: jeder Anteil von Hand nachgerechnet, Laser brutto wächst genau um die Summe, Drehen/Messen/
  Entnahme ohne Schneidgas, Ausrichten des U-Profils je Stange im Stangenwechsel
- Z4 Schnittqualität Qualität: Schneidanteile × 1,25
- Z6 2D/3D (H2-H4): Ansatz mit Beschleunigungsgrenze ab 3 mm (Tab. 6-1), Kanten von Innenkonturen über mehrere
  Wände, Hinweis bei 3D-Faktor über 1
- Z7 Dynamik statt fester Zeiten: Trapezprofil, Leerwege längs + Drehen gleichzeitig, Eckzeit v/a, im Angebot
  Anfahren = Leerwege
- Z5 Kante oxidfrei (D1): O₂-Schnitt vor Pulverbeschichten = HINWEIS; oxidfrei = nur N₂ (dünne Wand N₂, dicke ohne
  N₂-Schneiddaten = WARNUNG mit Grund)

Aufruf: python tests/test_laserzeit_artube.py
"""
import json
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
import feste_zeiten  # noqa: E402
import db_roh  # noqa: E402
from rohrlaser import rechnen, zeit_zusatz as zz  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402


def ok(text):
    print("OK    ", text)


def nah(a, b, text="", eps=1e-6):
    assert abs(float(a) - float(b)) <= eps * max(1.0, abs(a), abs(b)), f"{text}: {a} != {b}"


def technik(*konturen):
    return json.dumps(dict(quelle="Schneidweg-Rechner", konturen=list(konturen)))


B_OBEN = dict(art="Bohrung", d=12, anzahl=4, abstand=30, x=300, seite="oben")
B_UNTEN = dict(art="Bohrung", d=12, anzahl=1, x=600, seite="unten")
GROSS = dict(art="Rechteck", b=150, h=30, anzahl=1, x=900, seite="vorne")

# ------------------------------------------------------------------ Z1 Regeln
p = dict(laenge=1200, technik=technik(B_OBEN, B_UNTEN, GROSS))
assert zz.seiten(p) == 3 and zz.seiten(dict(laenge=1000)) == 0
assert zz.drehen_s(p, dict(zeit_drehen=2.5)) == 5.0 and zz.drehen_s(p, {}) == 0
assert zz.messen_s(dict(messungen=3), {}) == 12 and zz.messen_s(dict(messungen=3, messart="sorgfältig"), {}) == 24
assert zz.messen_s(dict(messungen=2), dict(zeit_messen_schnell=5)) == 10 and zz.messen_s({}, {}) == 0
m_t = dict(active_tilt="ja")
assert zz.tilt_s(p, m_t, 2.0, 1.0) == 3 * 0.5 and zz.tilt_s(p, m_t, 4.0, 1.0) == 0 and zz.tilt_s(p, {}, 2.0, 1.0) == 0
# Patrick 16.11.2026: großer Abfall mit Mikrostegen (Vorgabe, kein Zusatzschnitt) oder klein geschnitten mit so
# wenigen Querschnitten wie nötig (Rechteck 150 × 30 ab 100 mm: 1 Schnitt 30 mm statt 150 mm)
assert zz.abfall_zerteilen(p, dict(abfall_max=100)) == (0, 0.0)
zer = dict(abfall_art="Zerschneiden")
n, mm = zz.abfall_zerteilen(p, dict(abfall_max=100), zer)
assert n == 1 and abs(mm - 30) < 1e-6, (n, mm)
assert zz.abfall_zerteilen(p, {}, zer) == (1, 30.0) and zz.mikrostege(p, {}) == (3, 1.0)
assert zz.mikrostege(p, {}, zer) == (0, 1.0) and zz.mikrostege(p, {}, dict(mikrosteg_einstich=50)) == (3, 0.5) and zz.abfall_zerteilen(p, dict(abfall_max=500), zer) == (0, 0.0)
assert zz.anfahrweg_mm(p, dict(anfahrweg=3), 2, 6) == 18 and zz.anfahrweg_mm(p, dict(anfahrweg=3), 8, 6) == 24
assert zz.beschleunigung(dict(beschleunigung_dick="ja"), 8, "N₂") == 1.2
assert zz.beschleunigung(dict(beschleunigung_dick="ja"), 8, "O₂") == 1.0
assert zz.beschleunigung(dict(beschleunigung_dick="ja"), 5, "N₂") == 1.0 and zz.beschleunigung({}, 12, "N₂") == 1.0
rr = dict(form="Rundrohr", a=16, b=None, wand=1.5)
assert zz.qualitaet({}, dict(kleines_rohr_bis=20), rr) == "Kleines Rohr" and zz.qualitaet({}, {}, rr) == "Standard"
assert zz.qualitaet(dict(schnittqualitaet="Schnell"), dict(kleines_rohr_bis=20), rr) == "Schnell"
v, fe = zz.vorschuebe((3000, 2000, 1000, 5000, 0.5), dict(schnittqualitaet="Qualität"), {}, rr, 2, "N₂")
assert v == (2400, 1600, 800, 5000, 0.5) and fe == 1.0
v, fe = zz.vorschuebe((3000, 2000, 1000, 5000, 0.5), {}, dict(beschleunigung_dick="ja"), rr, 10, "N₂")
nah(v[1], 2000 / 1.3) and nah(v[2], 1000 / 1.3)
assert v[0] == 3000 and fe == 1.3


class K:
    profile = {"U": dict(form="U-Profil"), "Q": dict(form="Quadratrohr")}


s_u, s_q = dict(profil="U", stange=6000), dict(profil="Q", stange=2000, werkstuecke=[dict(laenge=1800), dict(laenge=3000)])
m_b = dict(zeit_ausrichten=20, lademinimum=2500)
assert zz.beladung_s(s_u, m_b, K) == 20 and zz.beladung_s(s_q, m_b, K) == 60 and zz.beladung_s(s_u, {}, K) == 0
assert zz.kurz_geladen([s_u, s_q], m_b) == 1
assert zz.entnahme_grund(dict(laenge=4000), dict(entlade_laenge=3000), None).startswith("Teil länger")
HAND = dict(entnahme_hand="ja")          # von Hand nur mit Einstellung (19.11.2026: sonst entlädt die Maschine)
assert zz.entnahme_s(dict(laenge=4000), dict(entlade_laenge=3000), None, dict(HAND, entnahme_max=0)) == 30
assert zz.entnahme_s(dict(laenge=4000), dict(entlade_laenge=3000), None, HAND) == 5      # höchstens 5 s
assert zz.entnahme_s(dict(laenge=4000), dict(entlade_laenge=3000), None) == 0
assert zz.entnahme_s(dict(laenge=2000), dict(entlade_laenge=3000), None) == 0
ok("Z1 Regeln: 3 Seiten -> 2 × Drehzeit, Messen 4/8 s, Tilt bis 3 mm, Abfall > Grenze, Anfahrweg + 1 mm ab 6 mm, "
   "N₂ ab 6 mm langsamer, Qualität/Kleines Rohr, Ausrichten, Lademinimum, Entladegrenze")


# ------------------------------------------------------------------ Z2/Z3 Angebot
def angebot(db, maschine=None, pos_extra=None):
    for x in db.zeilen("maschinen"):
        for n_, w in (maschine or {}).items():
            db.aendern("maschinen", x["id"], n_, w)
    a = db.angebot_neu(dict(kunde="Test", kundennr="4711", maschine="T11"))
    db.position_neu(a, dict(pos=10, artikel="Q1", profil_id="QR 40x40x3", werkstoff_id="S235-10219", laenge=1200,
                            stueck=10, schneidweg=900, einstiche=8, technik=technik(B_OBEN, B_UNTEN, GROSS),
                            **(pos_extra or {})))
    db.position_neu(a, dict(pos=20, artikel="U1", profil_id="UPN 40", werkstoff_id="S235-10219", laenge=700,
                            stueck=5, schneidweg=300, einstiche=2))
    kopf, pos = db.angebot(a), db.positionen(a)
    k, tab = db.kontext(), db.tabellen()
    erg = rechnen.optimieren(kopf, pos, k, tab, db.einstellungen())
    e = rechnen.einstellungen_angebot(kopf, db.einstellungen())
    zeilen, summen = rechnen.kalkulation(kopf, pos, erg, k, tab, e)
    return zeilen, summen, erg


tmp = Path(tempfile.mkdtemp())
NEU = ("drehen", "messen", "anfahrweg", "abfall", "entnahme")
z0, s0, e0 = angebot(feste_zeiten.setzen(Datenbank(tmp / "alt.db")))
assert all(not z[f"zeit_{n_}"] for z in z0 for n_ in NEU if n_ != "abfall") and not s0["beladung_extra_s"]
# Rechteck 150 × 30 > 80 mm: 3 Mikrostege, jeder ein neuer Einstich (Patrick 16.11.2026)
# Patrick 30.11.2026: sie zählen bei den Einstichen mit (Anzahl und Einstichzeit), nicht mehr im Posten Abfall
assert not z0[0]["zeit_abfall"] and z0[0]["einstiche_abfall"] == 3, (z0[0]["zeit_abfall"], z0[0]["einstiche_abfall"])
nah(z0[0]["zeit_einstiche"], z0[0]["einstiche_teil"] * z0[0]["einstechzeit"], "Mikrostege = Einstiche")
ok(f"Z2 ohne neue Felder: neue Zeitanteile 0, Laser brutto Q1 {z0[0]['laser_brutto']:.2f} s")

MASCH = dict(zeit_drehen=2.0, zeit_ausrichten=15, active_tilt="ja", abfall_max=100, anfahrweg=3.0,
             entlade_laenge=1000, zeit_kontur=1.0)
db1 = feste_zeiten.setzen(Datenbank(tmp / "neu.db"))
db1.einstellung_setzen("abfall_art", "Zerschneiden")        # großer Abfall klein schneiden statt Mikrostege
db1.einstellung_setzen("entnahme_hand", "ja")               # Teile über der Entladegrenze von Hand (19.11.2026)
z1, s1, e1 = angebot(db1, MASCH, dict(messungen=2, messart="sorgfältig"))
a, b = z1[0], z0[0]
nah(a["zeit_drehen"], 2 * 2.0, "Drehen")
nah(a["zeit_messen"], 2 * 8.0, "Messen")
nah(a["zeit_entnahme"], 5.0, "Entnahme")      # höchstens 5 s (entnahme_max, 19.11.2026)
nah(a["zeit_anfahrweg"], 60 * 6 * 3.0 / a["vorschub_klein"], "Anfahrweg 6 Innenkonturen")    # 4 + 1 + 1
assert a["zeit_abfall"] > 0
mehr = sum(a[f"zeit_{n_}"] - (b[f"zeit_{n_}"] or 0) for n_ in NEU) + a["zeit_anfahren"] - (b["zeit_anfahren"] or 0)
mehr += a["zeit_einstiche"] - b["zeit_einstiche"]      # Einstiche der Abfallschnitte bzw. Mikrostege (30.11.2026)
nah(a["laser_brutto"], b["laser_brutto"] + mehr, "Laser brutto = vorher + neue Anteile")
nah(a["zeit_anfahren"], 8 * 1.0 - 3 * 0.5, "Anfahren mit Active Tilt (3 weitere Löcher)")
assert not z1[1]["zeit_entnahme"]
n_u = sum(1 for s in e1["stangen"] if s["profil"] == "UPN 40")
nah(s1["beladung_extra_s"], 15 * n_u, "Ausrichten U-Profil je Stange")
nah(s1["stangenwechsel_s"], s0["stangenwechsel_s"] + 15 * n_u, "Stangenwechsel + Ausrichten")
if a.get("zeit_gas") is not None and b.get("zeit_gas") is not None:
    nah(a["zeit_gas"] - b["zeit_gas"], a["zeit_anfahrweg"] - b["zeit_anfahrweg"] + a["zeit_abfall"] - b["zeit_abfall"]
        + a["zeit_einstiche"] - b["zeit_einstiche"],
        "Gas nur für Anfahrweg und Abfall")
ok(f"Z3 mit Feldern: Drehen {a['zeit_drehen']:.1f} s, Messen {a['zeit_messen']:.1f} s, Anfahrweg "
   f"{a['zeit_anfahrweg']:.2f} s, Abfall {a['zeit_abfall']:.2f} s, Entnahme 5 s, Tilt −1,5 s, Ausrichten {n_u} × 15 s")

zq, _, _ = angebot(feste_zeiten.setzen(Datenbank(tmp / "q.db")), None, dict(schnittqualitaet="Qualität"))
for n_ in ("gross", "mittel", "klein"):
    if z0[0][f"zeit_{n_}"]:
        nah(zq[0][f"zeit_{n_}"], z0[0][f"zeit_{n_}"] / 0.8, n_)
ok(f"Z4 Schnittqualität Qualität: Schneidzeit groß {z0[0]['zeit_gross']:.2f} -> {zq[0]['zeit_gross']:.2f} s")

# ------------------------------------------------------------------ Z5 Kante oxidfrei
db5 = Datenbank(tmp / "oxid.db")
feste_zeiten.setzen(db5)
a5 = db5.angebot_neu(dict(kunde="Test", kundennr="4711", maschine="T11"))
pulver = json.dumps([dict(name="Pulverbeschichten")])
for nr, pid in ((10, "UPN 40"), (20, "QR 40x40x3")):
    db5.position_neu(a5, dict(pos=nr, artikel=f"O{nr}", profil_id=pid, werkstoff_id="S235-10219", laenge=700,
                              stueck=5, schneidweg=300, einstiche=2, zusatz=pulver))


def status5():
    kopf, pos = db5.angebot(a5), db5.positionen(a5)
    k, tab = db5.kontext(), db5.tabellen()
    out = []
    for p_ in pos:
        w = rechnen.position_werte(p_, kopf, k, tab)
        out.append((w["gas"], rechnen.status(p_, w, kopf, k)))
    return out


(g_u, s_u), (g_q, s_q) = status5()
assert g_u == "O₂" and s_u.startswith("HINWEIS: O₂-Schnitt vor Pulverbeschichten"), (g_u, s_u)
assert g_q == "N₂" and "O₂-Schnitt" not in s_q
for p_ in db5.positionen(a5):
    db5.position_aendern(p_["id"], "oxidfrei", "ja")
(g_u, s_u), (g_q, s_q) = status5()
assert g_u is None and "keine N₂-Schneiddaten für" in s_u, (g_u, s_u)
assert g_q == "N₂" and "O₂-Schnitt" not in s_q
ok("Z5 Kante oxidfrei: UPN 40 (O₂) mit Pulverbeschichten = WARNUNG; oxidfrei = nur N₂, ohne N₂-Daten WARNUNG")

# ------------------------------------------------------------------ Z6 2D/3D
mb = dict(beschleunigung_dick="ja")
assert zz.anschluss_beschleunigung(mb, 2, "N₂") is None and zz.anschluss_beschleunigung(mb, 3, "N₂") == 3.0
assert zz.anschluss_beschleunigung(mb, 12, "N₂") == 0.001 and zz.anschluss_beschleunigung(mb, 12, "O₂") is None
nah(zz.anfahrweg_s(3, 1, 1000, None), 0.18)
nah(zz.anfahrweg_s(3, 2, 1000, 0.001), 2 * 2 * (0.003 / 0.001) ** 0.5)
ueber = dict(laenge=1000, technik=technik(dict(B_OBEN, waende=["oben", "vorne"]), B_UNTEN))
assert zz.kanten_ueber(ueber, dict(kanten_innen="ja"), "Quadratrohr") == 4 * 2
assert zz.kanten_ueber(ueber, {}, "Quadratrohr") == 0 and zz.kanten_ueber(ueber, dict(kanten_innen="ja"), "Rundrohr") == 0
from rohrlaser import stammdaten as sd_  # noqa: E402
kx = feste_zeiten.setzen(Datenbank(tmp / "h4.db")).kontext()
m0 = dict(next(iter(kx.maschinen.values())))
assert not sd_.pruefen(sd_.MASCHINEN, dict(m0, faktor_3d=1.0), kx).startswith("HINWEIS: 3D")
assert sd_.pruefen(sd_.MASCHINEN, dict(m0, faktor_3d=1.3, stundensatz=m0.get("stundensatz") or 100), kx).startswith(
    "HINWEIS: 3D: Faktor"), sd_.pruefen(sd_.MASCHINEN, dict(m0, faktor_3d=1.3), kx)
ok("Z6 2D/3D: Ansatz mit Beschleunigungsgrenze ab 3 mm, 4 Konturen über 2 Wände = 8 Kantenübergänge, Hinweis 3D-Faktor über 1")

# ------------------------------------------------------------------ Z7 Dynamik
from rohrlaser import dynamik as dy  # noqa: E402
nah(dy.bewegung(0.5, 1.0, 10.0), 0.5 / 1.0 + 1.0 / 10.0)            # lang: s/v + v/a
nah(dy.bewegung(0.05, 1.0, 10.0), 2 * (0.05 / 10.0) ** 0.5)           # kurz: 2·√(s/a)
md = dict(eilgang_x=60, beschl_x=10, drehzahl=60, beschl_dreh=720)
lagen = [dict(x=100, eingabe=dict(seite="oben")), dict(x=600, eingabe=dict(seite="unten"))]
# 500 mm bei 1 m/s, 10 m/s²: 0,6 s; 180° bei 360 °/s, 720 °/s²: 0,5 + 0,5 = 1,0 s -> 1,0 s
nah(dy.verfahrzeit(md, lagen), 1.0)
assert dy.verfahrzeit({}, lagen) is None and dy.verfahrzeit(md, [dict(x=None, eingabe={})]) is None
nah(dy.verfahrzeit(md, lagen, 1000), dy.bewegung(0.1, 1, 10) + 1.0 + dy.bewegung(0.4, 1, 10))
nah(dy.ecke_s(6000, 2.0), 0.05)
assert dy.schneid_beschleunigung(dict(beschl_schnitt=5), 8, "N₂") == 1.0
assert dy.schneid_beschleunigung(dict(beschl_schnitt=5), 8, "O₂") == 5
zd, _, _ = angebot(feste_zeiten.setzen(Datenbank(tmp / "dyn.db")), dict(eilgang_x=100, beschl_x=10, drehzahl=120, beschl_dreh=800,
                                                    beschl_schnitt=3))
p_dyn = dict(laenge=1200, technik=technik(B_OBEN, B_UNTEN, GROSS))
# Folge mit höchstens 100 mm unbearbeitet hinter dem Kopf (Einstellung ueberfahren_max, Patrick 17.11.2026)
erwartet = dy.verfahrzeit(dict(eilgang_x=100, beschl_x=10, drehzahl=120, beschl_dreh=800), zz._lagen(p_dyn), 1200,
                          fenster=100)
nah(zd[0]["zeit_anfahren"], erwartet, "Anfahren aus Dynamik")
assert zd[0]["zeit_ecken"] != z0[0]["zeit_ecken"] or not z0[0]["zeit_ecken"]
ok(f"Z7 Dynamik: Leerwege Q1 {erwartet:.2f} s statt {z0[0]['zeit_anfahren'] or 0:.2f} s fest, Ecken "
   f"{zd[0]['zeit_ecken']:.2f} s aus v/a")
# ------------------------------------------------------------------ Z8 Druckluft
from rohrlaser import rechnen as rr  # noqa: E402
zeilen_sd = [dict(maschinen_id="M", kategorie="Stahl", gas="N₂", wand_bis=4, vorschub_gross=3000),
             dict(maschinen_id="M", kategorie="Stahl", gas="O₂", wand_bis=10, vorschub_gross=2000),
             dict(maschinen_id="M", kategorie="Stahl", gas="Druckluft", wand_bis=3, vorschub_gross=4000)]
aus = dict(schneiddaten=zeilen_sd, einstellungen=dict(druckluft="nein"))
ein = dict(schneiddaten=zeilen_sd, einstellungen=dict(druckluft="ja"))
assert rr._schneiddaten("M", "S235", 2, aus, "Stahl")["gas"] == "N₂"            # Vorgabe aus: wie bisher
assert rr._schneiddaten("M", "S235", 2, ein, "Stahl")["gas"] == "Druckluft"
assert rr._schneiddaten("M", "S235", 4, ein, "Stahl")["gas"] == "N₂"            # über den Druckluft-Zeilen
assert rr._schneiddaten("M", "S235", 2, ein, "Stahl", dict(gas_vorgabe="nur N₂"))["gas"] == "N₂"
assert rr.gas_satz(dict(gas_luft=2.5), "Druckluft") == 2.5
assert rr.gas_verbrauch(2.0, 15, "Druckluft") > 0
assert rr.oxid_warnung(dict(zusatz=[]), "Druckluft") is None
ok("Z8 Druckluft: nur eingeschaltet, dann vor N₂ bis zur letzten Druckluft-Zeile; Gas €/h und Verbrauch")
# ------------------------------------------------------------------ Z9 Dynamik-Richtwerte beim Update
from rohrlaser.stammdaten import DYNAMIK_FELDER, DYNAMIK_RICHTWERTE  # noqa: E402
pfad = tmp / "update.db"
neu_db = Datenbank(pfad)
assert all(z.get("eilgang_x") == DYNAMIK_RICHTWERTE[z["maschinen_id"]][0] for z in neu_db.zeilen("maschinen"))  # seit 16.11.2026 vorbelegt
feste_zeiten.setzen(neu_db)                     # wie eine ältere Datei ohne Dynamik
neu_db.con.close()
con = db_roh.verbinden(pfad)                     # wie eine ältere Datei: ohne Merker, T11 mit eigenem Eilgang
con.execute("DELETE FROM einstellungen WHERE name = 'dynamik_stand'")
con.execute("UPDATE maschinen SET eilgang_x = 90 WHERE maschinen_id = 'T11'")
con.commit()
con.close()
alt_db = Datenbank(pfad)
m9 = {z["maschinen_id"]: z for z in alt_db.zeilen("maschinen")}
assert [m9["LT7"][f] for f in DYNAMIK_FELDER] == list(DYNAMIK_RICHTWERTE["LT7"])
assert m9["T11"]["eilgang_x"] == 90 and m9["T11"]["drehzahl"] == DYNAMIK_RICHTWERTE["T11"][2]
alt_db.aendern("maschinen", m9["T03"]["id"], "drehzahl", None)
alt_db.con.close()
assert next(z for z in Datenbank(pfad).zeilen("maschinen") if z["maschinen_id"] == "T03")["drehzahl"] is None
ok("Z9 Dynamik-Richtwerte: beim Update in leere Felder von T03/T11/LT7, eigener Eilgang bleibt, geleert bleibt leer; "
   "neue Datei mit Dynamik vorbelegt")
print("Alle Laserzeit-Tests (ArTube) bestanden.")
