"""Technisch korrekte STEP-Neuberechnung für Alternativen und „Was wäre wenn“ (C-2026-007 P7, Freigabe Patrick
06.12.2026, E11a–E14a).

T1  Wand 3 -> 4 mm bei gleichem Außenmaß (Rechteckrohr): Konturklassen mit der neuen Wand (Faktor × Wand) neu
T2  Rundrohr-Bohrung: 2D-Länge mit der neuen Wand (dreid.bohrung_2d_rundrohr)
T3  Gehrungsende mit dem Querschnitt der neuen Wand gerechnet (ende_neu)
T4  Werkstoff Stahl -> Aluminium ohne Radius im Angebot: Radius 0 (scharfkantig), Enden/Schneidweg neu
T5  Werkstoff: Dichte, Gewicht, Materialpreis, Schneiddaten, Zeiten folgen dem Werkstoff
T6  Konturlage und Umriss bleiben wie in der STEP (GRUNDREGEL, nichts verschoben oder skaliert)
T7  Nicht übertragbare Kontur -> „Mit unveränderter Geometrie kalkuliert“, gemessene Länge mit Hinweis
T8  Anderes Außenmaß -> „Technisch nicht berechenbar“, Konturen der STEP nur kalkuliert, keine Skalierung
T9  Vorschaupreis = gespeicherter Preis (Wandwechsel), bitgleich
T10 dito Werkstoffwechsel mit anderem Radius
T11 Prüfsumme (kennung) Vorschau = gespeicherte Alternative
T12 Hauptposition und ihre STEP-Werte bleiben unverändert
T13 Profilwechsel im Angebotsfenster: derselbe Kern, Felder wie vor dem Umbau (Abwicklungskern direkt)
T14 Winkel/U mit Schenkeln: ohne Messung „Neuberechnung erforderlich“, mit Messung „neu aufgebaut“, Zwischenspeicher
T15 Radius im Angebot geändert -> gespeicherte Alternative „Neuberechnung erforderlich“, Knopf rechnet neu
T16 Leistung: 5 Ausführungen ohne Neumessung kosten zusammen < 1 s Technik-Rechnung

Aufruf: python tests/test_alternativen_technik.py (mit werkzeuge/mit_pg.py)
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HIER = Path(__file__).parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "programm" / "step_messung"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

import feste_zeiten  # noqa: E402
import step_messen  # noqa: E402
from rohrlaser import alternativen as alt, alternativen_dialog as ad, alternativen_technik as at  # noqa: E402
from rohrlaser import dreid, rechnen, schneidweg as sw, step  # noqa: E402
from rohrlaser.datenbank import Datenbank  # noqa: E402
from rohrlaser.fenster import Hauptfenster  # noqa: E402
from zeitgrenzen import unter  # noqa: E402  (unter coverage ohne Zeitgrenzen, SYS-011)


def ok(t):
    print("OK    ", t)


def nah(a, b, tol=0.06):
    return abs(float(a) - float(b)) <= tol


app = QApplication.instance() or QApplication([])
tmp = Path(tempfile.mkdtemp())
DATEIEN = [HIER / "step_konturen" / "K01_RE60x40x3_Konturen.step", HIER / "step" / "T02_RR42-4x2_L860_Bohrung.step",
           HIER / "step" / "T04_RE60x40x3_Gehrung.step"]
aus = tmp / "m.txt"
step_messen.main(["--ausgabe", str(aus)] + [str(f) for f in DATEIEN])
mw = {m["artikel"]: m for m in step.lies_messwerte(aus)}
db = Datenbank(tmp / "rohrlaser.db")
feste_zeiten.setzen(db)
for quelle, neu_id, a_, wand in (("RE 60x40x3", "RE 60x40x4", None, 4.0), ("RR 42,4x2,0", "RR 42,4x3,2", None, 3.2),
                                  ("RE 60x40x3", "RE 80x40x3", 80.0, 3.0)):
    vorlage = next(z for z in db.zeilen("profile") if z["profil_id"] == quelle)
    zeile = {n: v for n, v in vorlage.items() if n not in ("id", "uid", "flaeche", "kg_m", "gewicht")}
    db.neu("profile", dict(zeile, profil_id=neu_id, wand=wand, **({"a": a_} if a_ else {})))
    for z in db.zeilen("preise"):
        if z["profil_id"] == quelle:
            db.neu("preise", {**{n: v for n, v in z.items() if n not in ("id", "uid")}, "profil_id": neu_id})
k = db.kontext()
WERKSTOFF = "S235-10219"
alu = next(w for w, z in sorted(k.werkstoffe.items()) if rechnen.kategorie(w, k) == "Aluminium")
for pid in ("RE 60x40x3", "RE 60x40x4", "RR 42,4x2,0", "RR 42,4x3,2", "RE 80x40x3"):
    assert pid in k.profile, pid
PIDS = {"K01_RE60x40x3_Konturen": "RE 60x40x3", "T02_RR42-4x2_L860_Bohrung": "RR 42,4x2,0",
        "T04_RE60x40x3_Gehrung": "RE 60x40x3"}
liste = [dict(mw[n], _profil=pid, _uebernehmen=True) for n, pid in PIDS.items()]
erg = step.uebernehmen(liste, [], k, db.zeilen("gewinde"), k.maschinen["T03"], WERKSTOFF, 20)
aid = db.angebot_neu(dict(kunde="Test", kundennr="4711", maschine="T03", nummer="2026-P7"))
for i, p in enumerate(erg["positionen"]):
    p = {f: w for f, w in p.items() if not f.startswith("_")}
    db.position_neu(aid, dict(p, pos=10 * (i + 1), stueck=20, werkstoff_id=WERKSTOFF))
f = Hauptfenster(db, tmp, stumm=True)
s = f.angebot_oeffnen(aid)
assert s.optimieren()
s.neu_laden()
kopf = db.angebot(aid)
p_re, p_rr, p_g = (next(p for p in s.positionen if p["pos"] == n) for n in (10, 20, 30))
for p in (p_re, p_rr, p_g):
    assert at.ist_step(p), p["artikel"]
haupt_vorher = {p["id"]: dict(p) for p in s.positionen}


def technik(p, aend, messen=None):
    return alt.mit_technik(p, aend, kopf, s.k, s.tabellen, messen)


# --- T1 Konturklassen mit neuer Wand
aend, t = technik(p_re, {"profil_id": "RE 60x40x4"})
assert t["zustand"] in (at.NEU_AUFGEBAUT, at.UNVERAENDERT), t
regel3 = p_re["kontur_grenzen"]
neu_regel = aend.get("kontur_grenzen", regel3)
assert regel3 != neu_regel and neu_regel.endswith("Wand 4") and regel3.endswith("Wand 3"), (regel3, neu_regel)
ok(f"T1 Wand 3 -> 4 mm: Konturregel {regel3} -> {neu_regel}, Zustand {at.ZUSTAND_TEXT[t['zustand']]}")

# --- T2 Rundrohrbohrung 2D-Länge
aend_rr, t_rr = technik(p_rr, {"profil_id": "RR 42,4x3,2"})
assert t_rr["zustand"] in (at.NEU_AUFGEBAUT, at.UNVERAENDERT), t_rr
e_rr = sw.lesen(p_rr["technik"])
bohr = [z for z in e_rr.get("konturen") or () if z.get("art") == sw.BOHRUNG]
assert bohr, e_rr.get("konturen")
d = sw._z(bohr[0].get("d"))
l2, l3 = dreid.bohrung_2d_rundrohr(d, 42.4, 2.0), dreid.bohrung_2d_rundrohr(d, 42.4, 3.2)
r_neu = sw.rechnen(e_rr, at.profil_wirksam(dict(p_rr, profil_id="RR 42,4x3,2"), kopf, s.k),
                   rechnen.kontur_regel(rechnen.maschine(kopf, s.k), 3.2), at._gewinde(s.tabellen),
                   rechnen.maschine(kopf, s.k), laenge=p_rr["laenge"])
assert nah(aend_rr.get("schneidweg", p_rr["schneidweg"]), r_neu["schneidweg"], 1e-6)
ok(f"T2 Rundrohr Bohrung Ø{d:g}: 2D-Länge {l2:.2f} (Wand 2,0) / {l3:.2f} mm (Wand 3,2), Schneidweg "
   f"{p_rr['schneidweg']} -> {aend_rr.get('schneidweg', p_rr['schneidweg'])} mm")

# --- T3 Gehrungsende neu
aend_g, t_g = technik(p_g, {"profil_id": "RE 60x40x4"})
e_g = sw.lesen(p_g["technik"])
soll = []
for seite, feld in (("a", "a_schnitt"), ("b", "b_schnitt")):
    pr4 = sw.mit_radius(at.profil_wirksam(dict(p_g, profil_id="RE 60x40x4"), kopf, s.k), e_g)
    x = sw.ende_neu(pr4, e_g[seite]) if e_g[seite].get("gemessen") and e_g[seite].get("form") != "gerade" else None
    if x:
        soll.append((feld, x[0]))
assert soll, e_g
for feld, wert in soll:
    assert nah(aend_g.get(feld, p_g[feld]), wert, 0.06), (feld, aend_g.get(feld), wert)
ok("T3 Enden " + ", ".join(f"{fd} {p_g[fd]} -> {aend_g.get(fd, p_g[fd])} mm" for fd, _ in soll) + " (ende_neu)")

# --- T4 Werkstoff Aluminium: Radius 0 (gemessener Eckradius der STEP geht vor; ohne ihn Radius des Werkstoffs)
r_st, r_al = at._radius(p_re, kopf, s.k), at._radius(dict(p_re, werkstoff_id=alu), kopf, s.k)
assert r_st == r_al and not at.betroffen(p_re, dict(p_re, werkstoff_id=alu), kopf, s.k)     # r_step der STEP gilt
p4 = dict(p_re, technik=json.dumps({x: w for x, w in json.loads(p_re["technik"]).items() if x != "r_step"}))
r4_st, r4_al = at._radius(p4, kopf, s.k), at._radius(dict(p4, werkstoff_id=alu), kopf, s.k)
assert r4_st != r4_al and r4_al == 0.0, (r4_st, r4_al)
aend_al, t_al = technik(p4, {"werkstoff_id": alu})
assert t_al["zustand"] in (at.NEU_AUFGEBAUT, at.UNVERAENDERT) and aend_al.get("schneidweg") not in (None, p4["schneidweg"]), \
    (t_al, aend_al.get("schneidweg"), p4["schneidweg"])
pr_al = sw.mit_radius(at.profil_wirksam(dict(p4, werkstoff_id=alu), kopf, s.k), json.loads(p4["technik"]))
assert pr_al.get("r_aussen") == 0.0
e4 = json.loads(p4["technik"])
for seite, feld in (("a", "a_schnitt"), ("b", "b_schnitt")):     # gemessene Enden für den neuen Radius gerechnet
    x = e4.get(seite) or {}
    if sw._z(x.get("gemessen")):
        soll4 = sw.ende_neu(pr_al, x)
        assert soll4 and nah(aend_al.get(feld, p4[feld]), soll4[0], 0.06), (feld, aend_al.get(feld), soll4, p4[feld])
ws2 = next(w for w in sorted(s.k.werkstoffe) if w != WERKSTOFF and rechnen.kategorie(w, s.k) == rechnen.kategorie(
    WERKSTOFF, s.k) and at._radius(dict(p_re, werkstoff_id=w), kopf, s.k) == r_st)
assert not at.betroffen(p_re, dict(p_re, werkstoff_id=ws2), kopf, s.k)      # gleicher Radius: Geometrie bleibt
ok(f"T4 Werkstoff {alu}: gemessener STEP-Radius {r_st} gilt; ohne ihn Radius {r4_st} -> {r4_al} mm, Schneidweg "
   f"{p4['schneidweg']} -> {aend_al['schneidweg']} mm ({at.ZUSTAND_TEXT[t_al['zustand']]}); {ws2}: Geometrie bleibt")

# --- T5 Werkstoff: Dichte, Gewicht, Preis, Schneiddaten, Zeiten
e_st = alt.rechnen_alternative(kopf, s.positionen, p_re, s.k, s.tabellen, s.einst)
e_al = alt.rechnen_alternative(kopf, s.positionen, alt.szenario(p_re, {"werkstoff_id": alu}, s.k, kopf, s.tabellen),
                               s.k, s.tabellen, s.einst)
assert not e_al.get("fehler"), e_al
assert e_al["gewicht_teil"] < e_st["gewicht_teil"] * 0.5, (e_st["gewicht_teil"], e_al["gewicht_teil"])
assert e_al["material_teil"] != e_st["material_teil"] and e_al["laser_teil"] != e_st["laser_teil"]
ok(f"T5 Werkstoff: Gewicht {e_st['gewicht_teil']:.3f} -> {e_al['gewicht_teil']:.3f} kg, Material "
   f"{e_st['material_teil']:.2f} -> {e_al['material_teil']:.2f} €, Laser {e_st['laser_teil']:.2f} -> "
   f"{e_al['laser_teil']:.2f} €")

# --- T6 Konturlage bleibt (GRUNDREGEL)
t_neu = sw.lesen(aend.get("technik", p_re["technik"]))
t_alt = sw.lesen(p_re["technik"])
LAGE = ("x", "s", "seite", "q", "umriss", "d", "breite", "laenge", "winkel", "art")
for z0, z1 in zip(t_alt.get("konturen") or (), t_neu.get("konturen") or ()):
    assert {x: z0.get(x) for x in LAGE} == {x: z1.get(x) for x in LAGE}, (z0, z1)
assert aend.get("technik") is None or aend["technik"] == p_re["technik"], "STEP-Messung bleibt unverändert"
ok(f"T6 {len(t_alt.get('konturen') or ())} Konturen: Lage, Seite, Umriss und Maße wie STEP (nichts verschoben/skaliert)")

# --- T7 nicht übertragbare Kontur
e7 = json.loads(p_re["technik"])
e7.setdefault("konturen", []).append(dict(art=sw.SONSTIGE,
                                          gemessen=55.5, anzahl=1, huelle_gemessen=12,
                                          messprofil=sw.messprofil_text("Rechteckrohr", 60, 40, 3)))
p7 = dict(p_re, technik=json.dumps(e7))
t7 = at.technik_neu(p7, dict(p7, profil_id="RE 60x40x4"), kopf, s.k, s.tabellen)
assert t7["zustand"] == at.UNVERAENDERT and any("nicht umrechenbar" in h for h in t7["hinweise"]), t7
ok("T7 nicht übertragbare Kontur: " + at.ZUSTAND_TEXT[t7["zustand"]] + " – " +
   next(h for h in t7["hinweise"] if "nicht umrechenbar" in h))

# --- T8 anderes Außenmaß
aend8, t8 = technik(p_re, {"profil_id": "RE 80x40x3"})
assert t8["zustand"] == at.NICHT_BERECHENBAR and aend8["geometrie"] == "nur kalkuliert", (t8, aend8)
assert not {f for f in at.FELDER if f in aend8}, aend8          # Konturen der STEP bleiben, nichts skaliert
ok("T8 RE 80x40x3: " + at.ZUSTAND_TEXT[t8["zustand"]] + ", Geometrie nur kalkuliert, Felder der STEP unverändert")


# --- T9-T11 Vorschau = gespeichert
def vorschau_und_speichern(haupt, aend, titel):
    liste = alt.trennen(alt.alle(db, aid))[0]
    haupt = next(x for x in liste if x["id"] == haupt["id"])
    ww = alt.durchspielen(kopf, liste, haupt, [(titel, aend)], s.k, s.tabellen, s.einst)[1][2]
    a2, t = technik(haupt, aend)
    i = alt.erstellen(db, aid, haupt["id"], a2, titel=titel, k=s.k)
    alle = alt.alle(db, aid)
    a = next(x for x in alle if x["id"] == i)
    gesp = alt.rechnen_alternative(kopf, alt.trennen(alle)[0], a, s.k, s.tabellen, s.einst)
    for f_ in ("preis", "gesamt", "preis_teil", "netto", "selbst_teil", "laser_teil", "material_teil", "kennung",
               "bausteine", "gewicht_teil"):
        assert ww.get(f_) == gesp.get(f_), (titel, f_, ww.get(f_), gesp.get(f_))
    return ww, gesp, a


ww9, g9, a9 = vorschau_und_speichern(p_re, {"profil_id": "RE 60x40x4"}, "Wand 4")
assert ww9["technik"]["zustand"] in (at.NEU_AUFGEBAUT, at.UNVERAENDERT)
alt_preis = alt.rechnen_alternative(kopf, s.positionen, alt.szenario(p_re, {"profil_id": "RE 60x40x4"}, s.k), s.k,
                                    s.tabellen, s.einst)
ok(f"T9 Wand 4: Vorschau {ww9['preis']} = gespeichert {g9['preis']} (bitgleich; ohne P7 wäre die Vorschau "
   f"{alt_preis['preis']})")
ww10, g10, a10 = vorschau_und_speichern(p_re, {"werkstoff_id": alu}, "Alu")
ok(f"T10 {alu}: Vorschau {ww10['preis']} = gespeichert {g10['preis']} (bitgleich)")
assert ww9["kennung"] == g9["kennung"] and ww10["kennung"] == g10["kennung"]
ok(f"T11 Prüfsumme Vorschau = gespeichert ({g9['kennung'][:12]}…, {g10['kennung'][:12]}…)")

# --- T12 Hauptposition unverändert
s.neu_laden()
for p in s.positionen:
    v = haupt_vorher[p["id"]]
    for f_ in at.FELDER + ("technik", "profil_id", "werkstoff_id", "geometrie"):
        assert p.get(f_) == v.get(f_), (p["pos"], f_)
ok("T12 Hauptpositionen (Technik, Felder, Profil, Werkstoff) unverändert")

# --- T13 Profilwechsel im Angebotsfenster = derselbe Kern
p13 = dict(p_g, profil_id="RE 60x40x4")
t13 = s.technik_neu(p13, p13)
direkt = sw.rechnen(*sw.aus_position(sw.lesen(p_g["technik"]), p13, at.profil_wirksam(p13, s.kopf, s.k))[:1],
                    at.profil_wirksam(p13, s.kopf, s.k),
                    rechnen.kontur_regel(rechnen.maschine(s.kopf, s.k), rechnen.wand_schneiden(s.k.profile["RE 60x40x4"])),
                    at._gewinde(s.tabellen), rechnen.maschine(s.kopf, s.k), laenge=p13.get("laenge"))
for f_ in at.FELDER:
    if f_ in direkt["felder"]:
        assert t13["felder"][f_] == direkt["felder"][f_], (f_, t13["felder"][f_], direkt["felder"][f_])
db.position_aendern(p_g["id"], "profil_id", "RE 60x40x4")      # wie in der Tabelle: erst das Profil, dann nachrechnen
txt = s.profil_gewechselt(p13)
assert txt and txt.startswith("Schneidweg für RE 60x40x4 neu gerechnet"), txt
s.neu_laden()
p_g2 = next(p for p in s.positionen if p["id"] == p_g["id"])
assert all(p_g2.get(f_) == t13["felder"][f_] for f_ in t13["felder"] if f_ in at.FELDER), [(f_, p_g2.get(f_), t13["felder"][f_]) for f_ in t13["felder"] if p_g2.get(f_) != t13["felder"][f_]]
db.position_felder(p_g["id"], {f_: p_g.get(f_) for f_ in at.FELDER + ("profil_id",)})          # zurück für die folgenden Tests
s.neu_laden()
ok(f"T13 Profilwechsel im Angebotsfenster über den Kern = Abwicklungskern direkt ({txt})")

# --- T14 Winkel/U mit Schenkeln: Neumessung über Funktion, Zwischenspeicher
e14 = dict(sw.lesen(p_re["technik"]), schenkel_mess=sw.messprofil_text("Rechteckrohr", 60, 40, 3),
           step_datei=str(DATEIEN[0]))
p14 = dict(p_re, technik=json.dumps(e14))
t14a = at.technik_neu(p14, dict(p14, profil_id="RE 60x40x4"), kopf, s.k, s.tabellen)
assert t14a["zustand"] == at.NEU_NOETIG and not t14a["felder"], t14a
aufrufe = []


def messen(q, e, profil):
    aufrufe.append(profil["profil_id"])
    t = dict(e, schenkel_mess=sw.messprofil_text("Rechteckrohr", 60, 40, 4), neu_gemessen=True)
    return dict(felder={"schneidweg": 1234.5, "technik": json.dumps(t)}, netz=None, text="neu gemessen",
                schneidweg=1234.5, datei_summe=at.datei_summe(DATEIEN[0]))


t14b = at.technik_neu(p14, dict(p14, profil_id="RE 60x40x4"), kopf, s.k, s.tabellen, messen=messen)
assert t14b["zustand"] == at.NEU_AUFGEBAUT and t14b["felder"]["schneidweg"] == 1234.5 and aufrufe == ["RE 60x40x4"]
a14 = dict(p14, profil_id="RE 60x40x4", **t14b["felder"])
assert at.zustand(p14, a14, kopf, s.k, s.tabellen)[0] == at.NEU_AUFGEBAUT       # Eingabestand passt
assert at.zustand(p14, dict(a14, stueck=99), kopf, s.k, s.tabellen)[0] == at.NEU_NOETIG     # Eingabe geändert
assert at.zustand(p14, dict(a14, technik=json.dumps(dict(json.loads(a14["technik"]), p7_eingaben=None))), kopf, s.k,
                  s.tabellen)[0] == at.NEU_NOETIG
ww14 = alt.durchspielen(kopf, s.positionen, p14, [("Wand 4", {"profil_id": "RE 60x40x4"})], s.k, s.tabellen, s.einst)
assert ww14[1][2]["technik"]["zustand"] == at.NEU_NOETIG
merker_vorher = dict(getattr(s, "_neu_gemessen", {}))
assert s._neu_messen_werte(p14, dict(e14, schenkel_mess=None), dict(s.k.profile["RE 60x40x4"], profil_id="RE 60x40x4")) \
    is None                                          # ohne Schenkelmessung keine Neumessung
assert getattr(s, "_neu_gemessen", {}) == merker_vorher
ok("T14 Winkel/U: ohne Messung „Neuberechnung erforderlich“, mit Messung „neu aufgebaut“; Fenster misst "
   "nur mit Schenkelmessung")

# --- T15 Radius im Angebot geändert -> Neuberechnung erforderlich, Knopf
assert alt.zustand_technik(p_re, a9, kopf, s.k, s.tabellen)["zustand"] in (at.NEU_AUFGEBAUT, at.UNVERAENDERT)
radien = dict(kopf.get("radien") or {})
from rohrlaser import naht  # noqa: E402
radien[naht.gruppe_schluessel("RE 60x40x4", WERKSTOFF)] = 7.5
db.radien_speichern(aid, radien)
kopf = db.angebot(aid)
z15 = alt.zustand_technik(p_re, a9, kopf, s.k, s.tabellen)
assert z15["zustand"] == at.NEU_NOETIG, z15
s.neu_laden()
fenster = {}


def bedienen(d):
    if isinstance(d, ad.AlternativenFenster):
        fenster["f"] = d
        r = next(i for i in range(d.liste.rowCount()) if d.liste.item(i, 0).data(0x0100) == a9["id"])
        assert d.liste.item(r, 9).text() == "Neuberechnung erforderlich", d.liste.item(r, 9).text()
        d.liste.selectRow(r)
        assert d.technik_neu_berechnen()
        r = next(i for i in range(d.liste.rowCount()) if d.liste.item(i, 0).data(0x0100) == a9["id"])
        fenster["text"] = d.liste.item(r, 9).text()
    return QDialog.DialogCode.Accepted


ad.fenster_oeffnen(s, p_re["id"], dialog=bedienen)
assert fenster["text"] in (at.ZUSTAND_TEXT[at.NEU_AUFGEBAUT], at.ZUSTAND_TEXT[at.UNVERAENDERT]), fenster["text"]
ok(f"T15 Radius im Angebot 7,5 mm: „Neuberechnung erforderlich“ -> Knopf -> „{fenster['text']}“")

# --- T16 Leistung
at._MERKER.clear()
ausf = [(f"W{i}", {"profil_id": "RE 60x40x4", "stueck": 20 + i}) for i in range(5)]
t0 = time.perf_counter()
for _t, a_ in ausf:
    technik(p_re, a_)
dauer = time.perf_counter() - t0
assert unter(dauer, 1.0), dauer
ok(f"T16 Technik für 5 Ausführungen: {dauer * 1000:.0f} ms (Zwischenspeicher je Eingaben)")
print("ALLE TESTS OK")
