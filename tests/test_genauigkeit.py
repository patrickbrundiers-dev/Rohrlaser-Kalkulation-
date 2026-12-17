"""Genauigkeitsklassen je Rechengröße (Algorithmus 3.0, Paket Q0, genauigkeit.py).

- G1 echte Prüf-STEPs: gerades Rundrohr Schneidweg A, steile Gehrung (Ellipse) B, Vieleckrohr Profil E, Kegelrohr E.
- G2 Regeln an Hand-Zeilen: netzbegrenzt, Konturen nicht ausgewertet, Biegerohr, Wand wahrscheinlich.
- G3 positionen.step_merkmale trägt die Klassen (step_pruefung.speicherwert), aus_position liest sie.
- G4 Darstellung ist immer D und zählt nie zur Gesamtklasse; eine E-Größe macht das Teil E.
- G5 nur Information: klassen() ändert die Messzeile nicht, Text nennt den Grund bei B und E.

Aufruf: python tests/test_genauigkeit.py
"""
import copy
import json
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path[:0] = [str(HIER.parent / "programm"), str(HIER.parent / "programm" / "step_messung")]
import step_messen  # noqa: E402
from rohrlaser import genauigkeit as g, step_pruefung  # noqa: E402

fehler = 0


def pruefe(bed, text):
    global fehler
    print("OK    " if bed else "FEHLER", text)
    fehler += 0 if bed else 1


def zeile(rel):
    z = step_messen.zeilen(HIER / rel)
    return dict(zip(step_messen.SPALTEN, z[0]))


def klasse(liste, groesse):
    return next((x["klasse"] for x in liste if x["groesse"] == groesse), None)


# G1 echte Prüf-STEPs
rr = g.klassen(zeile("step/T01_RR42-4x2_L1250.step"))
pruefe(klasse(rr, "profil") == g.A and klasse(rr, "schneidweg") == g.A and klasse(rr, "laenge") == g.C,
       f"G1 Rundrohr gerade: Profil A, Schneidweg A, Länge C ({g.text(rr)})")
pruefe(g.gesamt(rr) == g.C, "G1 Rundrohr gerade gesamt C")
e08 = g.klassen(zeile("step_enden_grenzfaelle/E08_RR60-3x3_Gehrung80.step"))
sw = next(x for x in e08 if x["groesse"] == "schneidweg")
pruefe(sw["klasse"] == g.B and "Ellipse" in sw["grund"], f"G1 Gehrung 80° am Rundrohr: Schneidweg B wegen Ellipse "
       f"({sw['grund']})")
v6 = g.klassen(zeile("step_algorithmus/V6_Vieleckrohr6_SW40x2_L1000.step"))
pruefe(klasse(v6, "profil") == g.B and g.gesamt(v6) == g.B,
       f"G1 Vieleckrohr (eigene Profilform seit Q2): Profil B numerisch, gesamt B ({g.text(v6)})")
k1 = g.klassen(zeile("step_algorithmus/K1_Kegelrohr_D60-40x2_L500.step"))
pruefe(g.gesamt(k1) == g.E, f"G1 Kegelrohr ohne Maße: gesamt E ({g.text(k1)})")

# G2 Regeln
basis = dict(profilform="Quadratrohr", sicherheit="profil=sicher;wandstaerke=sicher;laenge=sicher;konturen=sicher",
             pruefung=json.dumps(dict(kantenkatalog=dict(kurven={"Gerade": 12, "Kreis": 4}))))
pruefe(g.gesamt(g.klassen(basis)) == g.C, "G2 Kastenrohr gerade, nur Geraden/Kreise: gesamt C")
netz = dict(basis, pruefung=json.dumps(dict(einschraenkungen=[dict(code="netzbegrenzt")])))
pruefe(all(x["klasse"] in (g.E, g.D) for x in g.klassen(netz)), "G2 nur Facetten/Netz: alle Rechengrößen E")
ohne = dict(basis, sicherheit="profil=sicher;wandstaerke=sicher;laenge=sicher;konturen=nicht ausgewertet")
pruefe(klasse(g.klassen(ohne), "schneidweg") == g.E, "G2 Konturen nicht ausgewertet: Schneidweg E")
bieg = dict(basis, profilform="Rundrohr", biegerohr='{"mittellinie": 1}')
pruefe(klasse(g.klassen(bieg), "laenge") == g.B, "G2 Biegerohr: Länge B (Mittellinie und Faktor)")
wenig = dict(basis, sicherheit="profil=sicher;wandstaerke=wahrscheinlich;laenge=sicher;konturen=sicher")
pruefe(klasse(g.klassen(wenig), "wand") == g.B, "G2 Wand wahrscheinlich: B")
oval = dict(basis, profilform="Flachoval")
pruefe(klasse(g.klassen(oval), "profil") == g.B, "G2 Ovalrohr: Profil B")
eing = dict(basis, pruefung=json.dumps(dict(kantenkatalog=dict(kurven={"Gerade": 4}), pruefumfang="eingeschränkt",
                                            einschraenkungen=[dict(code="kurve_2d3d_stichprobe")])))
pruefe(klasse(g.klassen(eing), "schneidweg") == g.B, "G2 Prüfung eingeschränkt: Schneidweg höchstens B")
pruefe(g.klassen(dict(fehler="defekt")) == [] and g.klassen({}) == [], "G2 Fehlerzeile/leer: keine Klassen")

# G3 Speicherform in der Position
sp = json.loads(step_pruefung.speicherwert(dict(zeile("step/T01_RR42-4x2_L1250.step"), artikel="T01")))
pruefe((sp.get("genauigkeit") or {}).get("gesamt") == g.C, "G3 step_merkmale enthält die Genauigkeit (gesamt C)")
pos = dict(step_merkmale=json.dumps(sp))
pruefe((g.aus_position(pos) or {}).get("gesamt") == g.C, "G3 aus_position liest sie wieder")
pruefe(g.aus_position(dict(step_merkmale="")) is None, "G3 Position ohne STEP: None")

# G4 Darstellung D, E zählt
alle = g.klassen(basis)
pruefe(klasse(alle, "anzeige") == g.D and g.gesamt([x for x in alle if x["groesse"] == "anzeige"]) == "",
       "G4 Darstellung D, zählt nicht zur Gesamtklasse")
pruefe(g.gesamt(alle + [dict(groesse="enden", klasse=g.E, grund="x")]) == g.E, "G4 eine E-Größe macht das Teil E")

# G5 nur Information
m = zeile("step_enden_grenzfaelle/E08_RR60-3x3_Gehrung80.step")
vorher = copy.deepcopy(m)
g.klassen(m)
pruefe(m == vorher, "G5 klassen() ändert die Messzeile nicht")
t = g.text(g.klassen(netz))
pruefe("netzbegrenzt" in t and t.startswith("Genauigkeit E"), f"G5 Text nennt Grund: {t[:70]} …")

# G6 Plan 4.0 R4: Positionsliste, Angebots-Check (nur Hinweis), internes Kalkulationsblatt
from rohrlaser import angebot_check, angebotsakte  # noqa: E402
pruefe(g.position_klasse(pos) == g.C and g.position_klasse({}) == "", "G6 Klasse je Position (C, ohne STEP leer)")
pruefe(g.position_text(pos).startswith("C aus STEP-Kanten"), f"G6 Text ohne Wort Genauigkeit: {g.position_text(pos)[:40]}")
unsicher = dict(step_merkmale=json.dumps(dict(genauigkeit=g.speicherform(dict(zeile(
    "step/T01_RR42-4x2_L1250.step"), pruefung=json.dumps(dict(einschraenkungen=[dict(code="netzbegrenzt")])))))))
pruefe(g.unsicher(unsicher) and not g.unsicher(pos), "G6 Klasse E erkannt, C nicht")
basis_pos = dict(pos=10, artikel="A", stueck=1, laenge=1000, profil_id="RR 42,4x2", werkstoff_id="S235")
pk = angebot_check.punkte({}, [dict(basis_pos, **unsicher), dict(basis_pos, pos=20, **pos)], ["OK", "OK"], "aktuell",
                          {})
treffer = [x for x in pk if "Genauigkeit E" in x.text]
pruefe(len(treffer) == 1 and treffer[0].art == angebot_check.HINWEIS and treffer[0].ziel == "pos:0"
       and "Pos. 10" in treffer[0].details, "G6 Check: eine Position mit E als HINWEIS, springt zur Zeile")
pk = angebot_check.punkte({}, [dict(basis_pos, **pos)], ["OK"], "aktuell", {})
pruefe(not [x for x in pk if "Genauigkeit" in x.text], "G6 Check: ohne E kein Hinweis")
pruefe(angebotsakte._genauigkeit(dict(basis_pos, **pos)).startswith("C ") and angebotsakte._genauigkeit({}) == "",
       "G6 Kalkulationsblatt: Zeile Genauigkeit (ohne STEP leer)")

print(f"\n{fehler} Fehler")
sys.exit(1 if fehler else 0)
