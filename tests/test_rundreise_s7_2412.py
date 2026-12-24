"""S7 Rundreise der Bearbeitungen im Editor (Plan „Jede Kontur im Editor bearbeitbar machen“, Stufe 2, Patrick
16.12.2026): Teile werden mit denselben Kernen bearbeitet wie per Griff im Bild (griff_kern: Maß, Lage, Drehung;
punkt_kern: Eckpunkt ziehen; ende_kern: Gehrung, Gegenrohr), mit dem Programm als STEP geschrieben, wie eine
Kunden-STEP gemessen und übernommen (werkzeuge/rundreise.py). Was zurückkommt, muss liegen wie bearbeitet:

- R1–R5 wie die Rundreise (Profil, Länge, Schneidweg 0,1 %, Konturarten, Gegenprobe Editor gegen STEP ≤ 0,1 mm).
- R6 Lage jeder Kontur: Mitte im Raum wie bearbeitet (0,01 mm).
- R7 Maße der Grundformen (Ø, Länge, Breite) wie bearbeitet (0,01 mm).
- R8 Enden: Gehrungswinkel (0,01°) und Ø des Gegenrohrs (0,01 mm) wie bearbeitet.
- G04-Rest der Gegenprobe an den Prüfteilen (E08 Gehrung 80°, T09 Fase am Ende, K05 Senkung am Rundrohr, S10 Sattel
  über die ganze Breite, K06 Senkung am U-Profil).

Braucht PostgreSQL und OpenCascade wie die anderen STEP-Tests.
"""
import math
import os
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent / "programm"))
sys.path.insert(0, str(HIER.parent / "werkzeuge"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from rohrlaser import ende_kern, griff_kern, punkt_kern  # noqa: E402
from rohrlaser import schneidweg as sw  # noqa: E402
from rohrlaser import skizze as sk  # noqa: E402

FEHLER = []
LAGE_TOL = 0.01
WINKEL_TOL = 0.01
# Ø des Gegenrohrs ohne Zylinderfläche in der STEP (eigener Export: Netzfläche) aus dem gemessenen Umriss, dessen
# Punkte auf 0,01 mm gerundet sind: Tiefe ±0,005 mm ergibt am Sattel Ø ±0,03 mm (die Lage prüft R5 mit 0,1 mm)
GEGEN_D_TOL = 0.05


def ok(t):
    print("OK    ", t)


def pruefe(bed, text):
    if bed:
        ok(text)
    else:
        print("FEHLER", text)
        FEHLER.append(text)


def griff(e, feld):
    return next(g for g in griff_kern.griffe(e) if g["feld"] == feld)


def gezogen(e, feld, mm):
    """Kontur e nach mm Zug am Griff feld (wie im Bild, gefangen auf 0,5 mm)."""
    g = griff(e, feld)
    return dict(e, **griff_kern.aenderung(g, griff_kern.wert_neu(g, mm)))


# ------------------------------------------------------------------ Teile, bearbeitet wie im Bild
QR = dict(form="Quadratrohr", a=40, b=40, wand=2, r_aussen=4.0, profil_id="QR 40x40x2")
bohrung = gezogen(dict(art=sw.BOHRUNG, anzahl=1, d=8.0, x=80.0, q=0.0, seite="oben"), "d", 0.75)     # Ø 8 -> 9,5
bohrung.update(x=96.5, q=4.5)                   # Kontur gezogen: neue Lage (gefangen)
rechteck = gezogen(dict(art=sw.RECHTECK, anzahl=1, b=16.0, h=8.0, r=1.5, x=190.0, q=0.0, seite="vorne"), "b", 2.0)
rechteck = dict(rechteck, drehung=griff_kern.drehung_neu(rechteck, (math.cos(math.radians(31)),
                                                                     math.sin(math.radians(31)))))
langloch = gezogen(dict(art=sw.LANGLOCH, anzahl=1, l=24.0, b=8.0, x=240.0, q=0.0, seite="unten"), "l", 3.0)
qr_e = dict(a=ende_kern.gehrung_eingabe(sk.Querschnitt(QR), dict(achse=sw.ACHSEN[0], d3=True), 22.5), b={},
            d3=True, konturen=[bohrung, rechteck, langloch])

RR = dict(form="Rundrohr", a=48.3, b=0, wand=3, profil_id="RR 48,3x3")
rr_bohrung = dict(art=sw.BOHRUNG, anzahl=1, d=10.0, x=150.0, q=0.0, seite="37.5")
rr_bohrung = gezogen(rr_bohrung, "d", -0.5)                                                 # Ø 10 -> 9
rr_e = dict(a={}, b=ende_kern.mit_wert(dict(gegen=dict(d=60.0)), "gegen_d", 76.1), konturen=[rr_bohrung])

QR2 = dict(form="Quadratrohr", a=50, b=50, wand=3, r_aussen=0.0, profil_id="QR 50x50x3")
poly = dict(art=sw.POLYGON, anzahl=1, punkte="0,0; 20,0; 20,10; 0,10", x=120.0, q=0.0, seite="oben")
pk = punkt_kern.verschoben(poly, 2, (14.0, 11.0))      # Eckpunkt 3 gezogen
neu, dx, dq = punkt_kern.ergebnis(poly, pk)
poly = dict(poly, **neu)
poly["x"] = round(poly["x"] + dx, 3)
poly["q"] = round(poly["q"] + dq, 3)
qr2_e = dict(a={}, b={}, konturen=[poly])

U = dict(form="U-Profil", a=60, b=30, wand=4, profil_id="U 60x30x4")
u_bohrung = gezogen(dict(art=sw.BOHRUNG, anzahl=1, d=8.0, x=140.0, q=0.0, seite="Steg"), "d", 1.0)
u_bohrung.update(x=151.5, q=-6.0)
u_e = dict(a={}, b={}, konturen=[u_bohrung])

FAELLE = [dict(id="QR 40x2 r4 bearbeitet", profil=QR, eingaben=qr_e),
          dict(id="RR 48,3x3 Gegenrohr", profil=RR, eingaben=rr_e),
          dict(id="QR 50x3 r0 Polygon", profil=QR2, eingaben=qr2_e),
          dict(id="U 60x30x4 Bohrung", profil=U, eingaben=u_e)]


def mitte(qs, e):
    """Mitte der Kontur im Raum (x, u, v) – unabhängig davon, wie die Seite benannt ist."""
    pts, _ = sk.platzieren(qs, dict(eingabe=e, x=float(e.get("x") or 0)), [(0.0, 0.0)])
    return pts[0]


def masse(e):
    return {k: float(e[k]) for k in ("d", "l", "b", "h") if e.get(k) not in (None, "")}


import rundreise  # noqa: E402

GEFANGEN = []
_vergleichen = rundreise.vergleichen


def _merken(f, m, p, kx):
    GEFANGEN.append((f, m, p, kx))
    return _vergleichen(f, m, p, kx)


rundreise.vergleichen = _merken
for erg in rundreise.lauf(FAELLE, melden=lambda t: None):
    w = erg["werte"]
    # gedrehtes Rechteck und Polygon kommen als Sonderkontur mit dem Umriss der STEP zurück (Eckpunkte im Bild
    # bearbeitbar, P2) – das ist gewollt, die Lage prüft R6
    erg["befunde"] = [b for b in erg["befunde"] if not (b.startswith("R4 Arten") and "Sonderkontur" in b
                                                        and len(b.split(" statt ")[0].split(",")) ==
                                                        len(b.split(" statt ")[1].split(",")))]
    pruefe(not erg["befunde"], f"R1-R5 {erg['id']}: {'; '.join(erg['befunde']) or 'wie im Editor'} "
                               f"(Schneidweg {w.get('schnitt_alt')} / {w.get('schnitt_neu')}, "
                               f"Gegenprobe {w.get('gegenprobe')})")

for f, m, p, kx in GEFANGEN:
    alt, neu = f["_e"], sw.lesen(p.get("technik"))
    prof = kx.profile.get(p.get("profil_id")) or f["profil"]
    qs_alt = sk.Querschnitt(sw.mit_radius(f["profil"], alt))
    qs_neu = sk.Querschnitt(sw.mit_radius(prof, neu))
    k_neu = [k for k in neu.get("konturen") or () if k.get("art") not in sw.GRAVUREN]
    m_neu = [mitte(qs_neu, z) for z in k_neu]
    m_alt = [mitte(qs_alt, k) for k in alt.get("konturen") or ()]
    # die Messung legt „oben“ selbst fest (Kastenrohr: Drehung um die Achse in 90°-Schritten, gespiegelt); das Teil
    # ist dasselbe, wenn alle Konturen mit derselben Lage passen
    lagen = [(lambda p, c=c, s_=s_, sp=sp: (p[0], c * p[1] * sp - s_ * p[2], s_ * p[1] * sp + c * p[2]))
             for sp in (1, -1) for c, s_ in ((1, 0), (0, 1), (-1, 0), (0, -1))]
    lage = min(lagen, key=lambda t: sum(min((math.dist(t(q), c) for q in m_neu), default=1e9) for c in m_alt))
    for k, c in zip(alt.get("konturen") or (), m_alt):
        i = min(range(len(k_neu)), key=lambda j: math.dist(lage(m_neu[j]), c), default=None)
        if i is None:
            pruefe(False, f"R6 {f['id']} {k['art']}: nicht zurückgekommen")
            continue
        besser = k_neu[i]
        d = math.dist(lage(m_neu[i]), c)
        pruefe(d <= LAGE_TOL, f"R6 {f['id']} {k['art']}: Mitte {d:.3f} mm neben der Bearbeitung")
        if besser.get("art") == k.get("art"):
            ma, mn = masse(k), masse(besser)
            if k["art"] == sw.RECHTECK and abs(float(besser.get("drehung") or 0) - float(k.get("drehung") or 0)) \
                    % 180 > 45:
                mn["b"], mn["h"] = mn.get("h"), mn.get("b")         # um 90° anders herum beschrieben
            abw = max((abs(ma[x] - (mn.get(x) or 0)) for x in ma), default=0.0)
            pruefe(abw <= LAGE_TOL, f"R7 {f['id']} {k['art']}: Maße {ma} zurück {mn}")
    for s in ("a", "b"):
        ea, en = alt.get(s) or {}, neu.get(s) or {}
        if sw._z(ea.get("winkel")):
            dw = abs(sw._z(ea.get("winkel")) - sw._z(en.get("winkel")))
            pruefe(dw <= WINKEL_TOL, f"R8 {f['id']} Ende {s.upper()}: Gehrung {en.get('winkel')}° "
                                     f"(bearbeitet {ea.get('winkel')}°)")
        if (ea.get("gegen") or {}).get("d"):

            dn = sw._z((en.get("gegen") or {}).get("d") or en.get("sattel"))
            pruefe(abs(dn - ea["gegen"]["d"]) <= GEGEN_D_TOL,
                   f"R8 {f['id']} Ende {s.upper()}: Gegenrohr Ø {dn} (bearbeitet {ea['gegen']['d']})")

# ------------------------------------------------------------------ G04-Rest an den Prüfteilen
import geometrie_katalog_editor as ge  # noqa: E402

SOLL = {"step_enden_grenzfaelle/E08_RR60-3x3_Gehrung80": 0.1, "step_kurven/T09_QR50x3_Fase_Ende": 0.1,
        "step_konturen/K05_RR48-3x4_Senkung_Flowdrill": 0.1,
        "step_sonderkonturen/S10_QR60x3_Ausklinkung_Sattel": 0.1,
        # Flowdrill im Prüfteil als Kegel durch die Wand (Ø 8,5 außen): an offenen Profilen Grenze 0,25 + Rest
        "step_konturen/K06_U60x30x4_Senkung_Flowdrill": 0.3}
for name, teile in ge.pruefen(list(SOLL), melden=lambda *a: None).items():
    werte = [t["ed"] for t in teile if isinstance(t.get("ed"), (int, float))]
    pruefe(werte and max(werte) <= SOLL[name], f"G04 {name.split('/')[1]}: Gegenprobe {werte} mm "
                                               f"(Grenze {SOLL[name]})")

if FEHLER:
    print(f"\n{len(FEHLER)} Fehler")
    sys.exit(1)
print("\nAlle S7-Rundreise-Prüfungen bestanden.")
