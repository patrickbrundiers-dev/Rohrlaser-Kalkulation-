"""3D-Schnittbearbeitung für alle Konturen und Zerschneiden an zusammengesetzten Enden (Patrick 30.11.2026, Teil
023800 Flachoval 40 × 20 × 1,5 aus dem Supportpaket: „3D Bearbeitung ist nicht möglich, prüfen und 3D Bearbeitung für
alle Konturen möglich machen“; „Zerschneiden der Konturen besser machen, hier passiert zum Beispiel gar nichts“).

Vorher: „in 3D“ ging an den Enden nur mit Gehrung (Häkchen sonst gesperrt; gesetzt: FEHLER „Gehrung in 3D ohne
Gehrungswinkel“) und in der Konturtabelle nur für Bohrungen. Das Ende B des Teils (Schlitz 12 breit in der Rundung,
Schnittfläche in der STEP bis 36,9° schräg) blieb 2D. Die Schneidvorschau und die Laserzeit sahen von einem Ende, das
im Netz in Stücken liegt (Nasen, Schlitz bis zum Ende), nur das erste Stück: kein Abfallschnitt im 66 mm tiefen
Schlitz, die vier Freistiche „Teil von Ende B“ als eigene Schritte mit Kopfheben.

Jetzt:
- E1 Ende ohne Gehrung mit gemessenem Schwenk: „Ende in 3D“ wählbar, Bearbeitung „Ende 3D A/B“ mit dem Schwenk
  (begrenzt auf die Maschine), Text im Schneidweg-Rechner
- E2 jede geschnittene Konturart mit Häkchen 3D und Neigung: „Kontur 3D“ (Gravur, Flowdrill, Senkung nie; 0° = 2D)
- E3 Sonderkontur mit schräger Schnittfläche: Häkchen 3D stellt zwischen Rand außen (3D) und innen (2D) um
- Z1 Ende in Stücken: ein Linienzug, Abfallschnitt quer durch den Schlitz und (langer Schlitz) direkt an seiner
  Mündung, jeder mit eigenem Einstich; Konturen „Teil von Ende“ im Schritt des Endes
- R1 Schneidfolge mit so wenig Drehungen wie nötig (Vorschau und Laserzeit), Regel „100 mm“ geht vor
- D2 Einstiche der Abfallschnitte zählen mit (Anzahl und Einstichzeit)
- D1 Dialog mit dem Flachoval wie aus dem Supportpaket (hier erzeugt): Häkchen frei, Bearbeitung gerechnet, 1 Abfallschnitt

Aufruf: python tests/test_3d_alle_konturen.py   (Oberfläche ohne Bildschirm: QT_QPA_PLATFORM=offscreen)
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung"), str(HIER)]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import dreid, schneidfolge as sf, schneidweg as sw  # noqa: E402

T11 = dict(maschinen_id="T11", d3="ja", schwenk_min=-45.0, schwenk_max=45.0)
PROFIL = dict(profil_id="RE 60x40x3", form="Rechteckrohr", a=60, b=40, wand=3)
GRENZEN = (10, 50)


def ok(text):
    print("OK    ", text)


def enden():
    e = dict(d3=True, a=dict(winkel=0.0), konturen=[],
             b=dict(winkel=0.0, form="komplex", schwenk=36.87, gemessen=231.34, d3=True, umriss=[[0, 0], [1, 1], [2, 0]]))
    assert dreid.ende_schwenk(e["b"]) == 36.87 and dreid.ende_schwenk(e["a"]) == 0
    assert dreid.ende_schwenk(dict(e["b"], winkel=30)) == 0, "Gehrung: der Gehrungswinkel zählt"
    assert dreid.ende_schwenk(dict(e["b"], schwenk=0.4)) == 0 and dreid.ende_schwenk(dict(e["b"], sattel=60)) == 0
    assert dreid.ende_schwenk(dict(e["b"], gegen=dict(d=40))) == 0 and dreid.ende_schwenk(None) == 0
    p = dict(laenge=111.5, technik=json.dumps(e), a_schnitt=102.83, b_schnitt=231.34)
    b = dreid.bearbeitungen(p, T11)
    assert [(x["art"], x["winkel"], x["laenge"], x["fehler"], x["hinweis"]) for x in b] == \
        [(dreid.SONDER_B, 36.87, 231.34, None, None)], b
    assert dreid.pruefen(p, T11) is None and dreid.rest_letztes(p, T11) == dreid.GREIFMASS
    eng = dict(T11, schwenk_min=-30.0, schwenk_max=30.0)
    b = dreid.bearbeitungen(p, eng)
    assert b[0]["winkel"] == 30 and "Ende in 3D wurde auf 30° begrenzt" in b[0]["hinweis"], b
    assert dreid.pruefen(p, eng).startswith("WARNUNG")
    # ohne Häkchen am Teil: nichts in 3D
    assert dreid.bearbeitungen(dict(p, technik=json.dumps(dict(e, d3=False))), T11) == []
    erg = sw.rechnen(e, PROFIL, GRENZEN, maschine=T11, laenge=111.5)
    text = next(s["text"] for s in erg["schritte"] if s["text"].startswith("Endschnitt"))
    assert "in 3D (Kopf bis 36,9°, Schnittfläche wie STEP)" in text, text
    erg = sw.rechnen(dict(e, b=dict(e["b"], d3=False)), PROFIL, GRENZEN, maschine=T11, laenge=111.5)
    assert not any("in 3D" in s["text"] for s in erg["schritte"]), erg["schritte"]
    ok("E1 Ende ohne Gehrung mit Schwenk 36,9°: Ende 3D B, begrenzt auf 30° mit WARNUNG, Text im Rechner")


def konturen():
    lang = dict(art="Langloch", anzahl=2, l=40, b=10, x=100, abstand=80, d3=True, neigung_l=20.0)
    e = dict(d3=True, a=dict(winkel=0.0), b=dict(winkel=0.0), konturen=[
        lang, dict(art="Rechteck", anzahl=1, b=30, h=20, x=300, d3=True),                 # ohne Neigung: 2D
        dict(art="Gravur", anzahl=1, laenge=20, x=350, d3=True, neigung_l=10.0),                # nie geschnitten
        dict(art="Polygon", anzahl=1, punkte="0,0; 30,0; 15,20", x=400, d3=True, neigung_q=-30.0),
        dict(art="Bohrung", anzahl=1, d=10, x=450, d3=True, neigung_l=15.0)])
    p = dict(laenge=600, technik=json.dumps(e))
    b = dreid.bearbeitungen(p, T11)
    arten = [(x["art"], round(x["winkel"], 1), x["anzahl"]) for x in b]
    assert arten == [(dreid.KONTUR_3D, 20.0, 2), (dreid.KONTUR_3D, 30.0, 1), (dreid.BOHRUNG, 15.0, 1)], arten
    lg, hk, _ = sw.kontur(lang)
    assert abs(b[0]["laenge"] - lg) < 1e-9 and b[0]["huelle"] == hk and b[0]["abstand_b"] == 500
    assert dreid.kontur_neigung(dict(lang, neigung_l=0)) is None and dreid.kontur_neigung(dict(lang, d3=False)) is None
    assert dreid.kontur_neigung(dict(lang, neigung_l=60.0), T11)[2] == 45        # begrenzt
    erg = sw.rechnen(e, PROFIL, GRENZEN, maschine=T11, laenge=600)
    texte = [s["text"] for s in erg["schritte"]]
    assert any("Langloch" in t and "3D längs 20° quer 0°" in t for t in texte), texte
    assert any("Polygon" in t and "3D längs 0° quer −30°" in t for t in texte), texte
    assert not any("Rechteck" in t and "3D" in t for t in texte), texte
    assert not erg["fehler"], erg["fehler"]
    # ohne 3D am Teil: wie vorher, keine 3D-Bearbeitung
    assert dreid.bearbeitungen(dict(p, technik=json.dumps(dict(e, d3=False))), T11) == []
    ok("E2 Langloch und Polygon schräg: Kontur 3D mit Gesamtneigung; Rechteck ohne Neigung 2D, Gravur nie")


def sonder():
    aussen, innen = [[0, 0], [10, 0], [10, 10], [0, 10]], [[1, 1], [9, 1], [9, 9], [1, 9]]
    z2 = dict(art="Sonderkontur", anzahl=1, laenge=32.0, gemessen=32.0, umriss=innen, umriss_step=aussen,
              gemessen_step=40.0, schwenk=25.0, text="schräg 25° in der STEP: ohne 3D an der Innenkante 90°")
    assert sw.sonder_3d(z2, True) is z2 and sw.sonder_3d(dict(z2, d3=True), False)["umriss"] == innen
    z3 = sw.sonder_3d(dict(z2, d3=True), True)
    assert (z3["umriss"], z3["umriss_innen"], z3["gemessen"], z3["laenge"], z3["schwenk"]) == \
        (aussen, innen, 40.0, 40.0, 25.0) and "umriss_step" not in z3 and "text" not in z3, z3
    alt = sw.sonder_3d(dict({k: v for k, v in z2.items() if k != "schwenk"}, d3=True), True)
    assert alt["schwenk"] == 25.0, "ältere Importe: Winkel aus dem Text"
    p = dict(laenge=200, technik=json.dumps(dict(d3=True, a={}, b={}, konturen=[dict(z3, x=50)])))
    b = dreid.bearbeitungen(p, T11)
    assert [(x["art"], x["winkel"], x["laenge"]) for x in b] == [(dreid.KONTUR_3D, 25.0, 40.0)], b
    zurueck = sw.sonder_3d({k: v for k, v in z3.items() if k != "d3"}, True)        # Häkchen der Zeile aus
    assert (zurueck["umriss"], zurueck["umriss_step"], zurueck["gemessen"], zurueck["gemessen_step"]) == \
        (innen, aussen, 32.0, 40.0) and "umriss_innen" not in zurueck and "ohne 3D" in zurueck["text"], zurueck
    assert sw.sonder_3d(dict(art="Bohrung", d=5, d3=True), True) == dict(art="Bohrung", d=5, d3=True)
    ok("E3 Sonderkontur schräg: Häkchen 3D stellt um (Rand außen 40 mm mit Schwenk 25° ↔ Rand innen 32 mm)")


def zerschneiden():
    # Ende B bei z = 100 mit Schlitz 12 breit bis z = 40, im Netz in drei Stücken (Lücken 1 mm: Freistiche)
    links = [(-20.0, 10.0, 100.0), (-6.0, 10.0, 100.0)]
    schlitz = [(-6.0, 10.0, 99.0), (-6.0, 10.0, 40.0), (6.0, 10.0, 40.0), (6.0, 10.0, 99.0)]
    rechts = [(6.0, 10.0, 100.0), (20.0, 10.0, 100.0), (20.0, -10.0, 100.0), (-20.0, -10.0, 100.0)]
    zug = sf.ende_zug([links, schlitz, rechts])
    assert zug[0] == links[0] and zug[-1] == rechts[-1] and len(zug) == 10, zug
    assert sf.ende_zug([rechts[::-1], links, schlitz])[0] == rechts[-1], "Reihenfolge und Richtung der Stücke egal"
    ring = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 0.0, 0.0)]
    assert sf.ende_zug([ring, links]) == ring and sf.ende_zug([links]) == links and sf.ende_zug([]) == []
    rg = sf.regel(dict(abfall_ab=80.0))
    assert sf.ende_abfall(links, sf.ENDE_B, rg) is None, "vorher: nur das erste Stück, Tiefe 0"
    ea = sf.ende_abfall(zug, sf.ENDE_B, rg)
    # einer in der Mitte, einer direkt an der Mündung des Schlitzes (Patrick 30.11.2026 20:54 UTC)
    assert ea and len(ea["schnitte"]) == 2 and abs(ea["tiefe"] - 60) < 1e-9, (len(ea["schnitte"]), ea["tiefe"])
    mitte, muendung = ea["schnitte"]
    assert all(abs(q[2] - 70.0) < 1e-9 for q in mitte) and all(abs(q[2] - 100.0) < 0.2 for q in muendung)
    assert all(abs(_x) <= 6 + 1e-9 for _x, _, _ in muendung) and abs(sf._laenge(muendung) - 12) < 0.01
    assert 23.9 < ea["mm"] < 24.1, ea["mm"]
    assert len(sf.ende_abfall(zug, sf.ENDE_B, sf.regel(dict(abfall_ab=25.0)))["schnitte"]) == 3
    # kein Schlitz (Sattel: keine Flanken längs): keine Mündung, wie vorher nur die Querschnitte
    sattel = [(20 * math.cos(w), 20 * math.sin(w), 100 - 15 * (1 + math.cos(2 * w)))
              for w in (2 * math.pi * k_ / 180 for k_ in range(181))]
    assert len(sf.ende_abfall(sattel, sf.ENDE_B, rg)["schnitte"]) == 2, "zwei Mulden, je ein Querschnitt"
    # Konturen „Teil von Ende B“ gehören zum Schritt des Endes
    netz = dict(l=dict(EA=[[c for q in [(20.0, 10.0, 0.0), (-20.0, 10.0, 0.0), (-20.0, -10.0, 0.0), (20.0, -10.0, 0.0),
                                        (20.0, 10.0, 0.0)] for c in q]],
                       EB=[[c for q in pk for c in q] for pk in (links, schlitz, rechts)],
                       K=[[-6.0, 10.3, 100.0, -6.0, 10.3, 99.0], [6.0, 10.3, 99.0, 6.0, 10.3, 100.0],
                          [c for q in [(-2.0, -10.3, 50.0), (2.0, -10.3, 50.0), (2.0, -10.3, 54.0), (-2.0, -10.3, 54.0),
                                       (-2.0, -10.3, 50.0)] for c in q]]),
                li=dict(EA=["ende:a"], EB=["ende:b"] * 3, K=["kontur:0", "kontur:1", "kontur:2"]))
    e = dict(laenge=100.0, a=dict(winkel=0.0), b=dict(winkel=0.0, form="komplex", umriss=[[0, 0], [1, 60], [2, 0]]),
             konturen=[dict(art="Sonderkontur", anzahl=1, laenge=1, x=99.5, ende_teil="B", umriss=[[0, 0], [0, 1]]),
                       dict(art="Sonderkontur", anzahl=1, laenge=1, x=99.5, ende_teil="B", umriss=[[0, 0], [0, 1]]),
                       dict(art="Rechteck", anzahl=1, b=4, h=4, x=52, seite="unten")])
    assert sf.ende_teile(e, sf.zuege(netz)) == {sf.ENDE_B: [0, 1]}
    liste = sf.schritte(e, netz, "rohr", {"ende:b": 2.0, "kontur:0": 0.25, "kontur:1": 0.25}, rg, 1.5)
    # Patrick 30.11.2026 21:49 UTC: jeder Abfallschnitt ist ein eigener Schritt der Schneidfolge, vor seinem Ende
    assert [(x["mid"], x["trenn"]) for x in liste] == [("ende:a", False), ("kontur:2", False), ("ende:b", True),
                                                       ("ende:b", True), ("ende:b", False)], liste
    letzter = liste[-1]
    assert letzter["ende_n"] == 2 and len(letzter["schnitte"]) == 2 and abs(letzter["s"] - 2.5) < 1e-9
    assert [x["punkte"][0] for x in liste[2:4]] == letzter["schnitte"] and liste[2]["start"] == liste[2]["punkte"][0][0]
    assert liste[3]["leer"] > 20 and "Abfallschnitt 2 von 2" in liste[3]["text"]
    assert "eigener Einstich" in sf.text_schritt(liste, 2) and "eigene Schritte davor" in sf.text_schritt(liste, 4)
    assert len(letzter["punkte"]) == 1 and len(letzter["punkte"][0]) == 14, "ein Zug mit beiden Freistichen"
    tab = sf.tabelle(e, "rohr", netz, rg, 1.5)
    assert [t["merkmal"] for t in tab][:3] == ["ende:a", "kontur:2", "ende:b"] and \
        "mit Ende B geschnitten" in tab[3]["text"] and tab[2]["abfall"] == "2 Abfallschnitte", [t["abfall"] for t in tab]
    ok("Z1 Ende in drei Stücken: ein Zug, Trennschnitt in der Mitte und an der Mündung, Freistiche im Schritt des Endes")


def dialog():
    from PySide6.QtWidgets import QApplication

    import step_messen
    import test_ovalrohr_editor as oval
    from rohrlaser import rechnen, step, zeit_zusatz
    from rohrlaser.datenbank import Datenbank
    from rohrlaser.schneidweg_dialog import SchneidwegDialog
    app = QApplication.instance() or QApplication([])  # noqa: F841
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        pfad = oval.teile(tmp)["FO40x20_Support"]
        step_messen.main(["--ausgabe", str(tmp / "m.csv"), "--netze", str(tmp), str(pfad)])
        ms = step.lade_netze(step.lies_messwerte(tmp / "m.csv"), tmp)
        db = Datenbank(tmp / "rohrlaser.db")
        db.aendern("maschinen", next(z["id"] for z in db.zeilen("maschinen") if z["maschinen_id"] == "T11"), "d3", "ja")
        k = db.kontext()
        erg = step.uebernehmen(ms, [], k, db.zeilen("gewinde"), None, "S235-10219", 1, neue_profile=True)
        db.profile_anlegen(erg["profile"])
        k = db.kontext()
        p = erg["positionen"][0]
        d = SchneidwegDialog(None, p, k.profile[p["profil_id"]], dict(maschine="T11", stange=6000), k, db.tabellen(), db)
        e = d.eingaben()
        s = next(x for x in ("a", "b") if e[x].get("form") == "komplex")
        gerade = "b" if s == "a" else "a"
        assert dreid.ende_schwenk(e[s]) > 30, e[s].get("schwenk")
        assert not d.ende_3d[s].isEnabled(), "ohne 3D am Teil gesperrt"
        d.d3.setChecked(True)
        assert d.ende_3d[s].isEnabled() and not d.ende_3d[gerade].isEnabled()
        assert d.ende_3d[s].text() == "Ende in 3D" and "schräg" in d.ende_3d[s].toolTip()
        d.ende_3d[s].setChecked(True)
        e = d.eingaben()
        assert e["d3"] is True and e[s].get("d3") is True
        m = rechnen.maschine(d.kopf or {}, d.k)
        pp = dict(d.p, **(d.ergebnis or {}).get("felder", {}), technik=sw.speichern(e))
        b = dreid.bearbeitungen(pp, m, profil=d.profil)
        assert [x["art"] for x in b] == [dreid.SONDER_A if s == "a" else dreid.SONDER_B] and not b[0]["fehler"] \
            and b[0]["winkel"] > 30 and b[0]["laenge"] > 100, b
        assert dreid.pruefen(pp, m, profil=d.profil) is None
        assert any("in 3D (Kopf bis" in x["text"] for x in d.ergebnis["schritte"]), d.ergebnis["schritte"]
        # Schneidvorschau: das Ende als ein Schritt mit Abfallschnitt im Schlitz
        r = d.editor
        r._folge_umschalten(True)
        ende = next(x for x in r.folge_liste if x["mid"] == f"ende:{s}" and not x["trenn"])
        assert sum(1 for x in r.folge_liste if x["trenn"]) == 2 and len(r.folge_liste) == pp["einstiche"] + 2, \
            "Schritte der Vorschau = Einstiche: Konturen und Enden + Abfallschnitte"
        assert ende["ende_n"] == 2 and ende["schnitte"], ende["ende_n"]
        n, mm, _ = zeit_zusatz.ende_abfall(pp, m, k, 1.5, db.einstellungen())
        assert n == ende["ende_n"] and mm > 5, (n, mm)
        # Patrick 30.11.2026 21:22 UTC: je Abfallschnitt ein eigener Einstich, gezählt und eingerechnet, zusätzlich zu
        # den Einstichen der Konturen und Enden
        t = rechnen._schneidzeit_teile(pp, d.kopf, rechnen.wand_schneiden(d.profil), d.tabellen, d.k)
        n_k, l_ = pp["einstiche"], t["vorschuebe"][4]
        assert t["einstiche_abfall"] == n and l_ > 0 and abs(t["anteile"]["einstiche"] - (n_k + n) * l_) < 1e-6, \
            (t["einstiche_abfall"], t["anteile"]["einstiche"], n_k, l_)
        assert abs(d.schneidzeit() - sum(t["anteile"].values())) < 1e-9
        assert d.einstiche_text(n_k) == (str(n_k + n), f"{n_k} Konturen und Enden + {n} Abfallschnitte/Mikrostege")
        from rohrlaser import bearbeitung
        zl = bearbeitung.liste(d.ergebnis["schritte"], t, rechnen.kontur_regel(m, 1.5))
        assert sum(x["einstiche"] for x in zl) == n_k + n, [(x["text"], x["einstiche"]) for x in zl]
        assert any("2 eigene Einstiche" in x["text"] for x in zl)
        print(f"OK     D2 Einstiche: {n_k} Konturen und Enden + {n} Abfallschnitte = {n_k + n}, Einstichzeit "
              f"{t['anteile']['einstiche']:.2f} s")
        print(f"OK     D1 Flachoval mit Schlitz bis Ende {s.upper()}: Ende in 3D wählbar (Kopf "
              f"{b[0]['winkel']:.1f}°), {n} Abfallschnitte {mm:.1f} mm in Vorschau und Laserzeit")


def drehungen():
    """Patrick 30.11.2026 21:26 UTC: „Die Schneidreihenfolge auch überarbeiten, so wenig Drehungen wie nötig bei den
    jetzigen Regeln“."""
    from rohrlaser import dynamik, rohr3d
    seiten = (("oben", 40), ("vorne", 60), ("oben", 80), ("vorne", 100), ("unten", 120), ("oben", 140), ("unten", 60))
    e = dict(laenge=300, a=dict(winkel=0.0), b=dict(winkel=0.0),
             konturen=[dict(art="Bohrung", anzahl=1, d=8, x=x_, seite=s_) for s_, x_ in seiten])
    netz = rohr3d.netz(e, PROFIL, 300)

    def zaehlen(liste):
        w = [sf.lage(x["start"], PROFIL)[1] for x in liste]
        return sum(1 for a_, b_ in zip(w, w[1:]) if sf.gedreht(a_, b_))
    for rg in (sf.regel({}), sf.regel({}, dict(eilgang_x=60, beschl_x=10, drehzahl=60, beschl_dreh=720))):
        liste = sf.schritte(e, netz, "rohr", rg=rg, wand=3, profil=PROFIL)
        assert [x["mid"] for x in liste][0] == sf.ENDE_A and liste[-1]["mid"] == sf.ENDE_B and len(liste) == 9
        # drei Seiten mit Konturen: zwei Drehungen sind nötig, mehr nicht; Anfangs- und Endschnitt stechen auf der
        # Seite der ersten bzw. letzten Kontur ein (keine Drehung davor und danach)
        assert zaehlen(liste) == 2, (zaehlen(liste), [(x["mid"], sf.lage(x["start"], PROFIL)) for x in liste])
        # die jetzige Regel bleibt: hinter dem Kopf höchstens 100 mm unbearbeitet
        z_ = [x["start"][2] for x in liste[1:-1]]
        assert all(min(z_[i:]) >= z_[i] - 100 - 1e-6 for i in range(len(z_))), z_
    # mit der Regel im Weg: 30 mm Fenster erzwingt mehr Drehungen, die Regel geht vor
    eng = sf.schritte(e, netz, "rohr", rg=dict(sf.regel({}), ueberfahren=30.0), wand=3, profil=PROFIL)
    z_ = [x["start"][2] for x in eng[1:-1]]
    assert all(min(z_[i:]) >= z_[i] - 30 - 1e-6 for i in range(len(z_))) and zaehlen(eng) > 2, (z_, zaehlen(eng))
    # Laserzeit rechnet mit derselben Folge: Seiten zusammen, zwei Drehungen
    m = dict(eilgang_x=60, beschl_x=10, drehzahl=60, beschl_dreh=720)
    pkt = sorted((float(x_), dynamik.winkel_der_seite(s_)) for s_, x_ in seiten)
    reihe = dynamik._folge_rechnen(pkt, m, 300, None, 100.0)
    assert sorted(reihe) == pkt and sum(1 for a_, b_ in zip(reihe, reihe[1:]) if sf.gedreht(a_[1], b_[1])) == 2, reihe
    assert sf.gedreht(0.0, 90.0) and sf.gedreht(350.0, 10.0) and not sf.gedreht(359.5, 0.2) and not sf.gedreht(None, 90)
    ok("R1 Schneidfolge: 7 Bohrungen auf drei Seiten mit 2 Drehungen (Vorschau und Laserzeit), Enden stechen auf "
       "der Seite der Nachbarkontur ein, Regel 100 mm geht vor")


if __name__ == "__main__":
    enden()
    konturen()
    sonder()
    zerschneiden()
    drehungen()
    dialog()
    print("Alle Tests 3D für alle Konturen bestanden.")
