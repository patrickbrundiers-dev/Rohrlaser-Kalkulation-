"""Varianten-Matrix Editor-3D (Plan „Jede Rohrgeometrie korrekt erkennen und darstellen“, Phase 3, Paket J1;
Patrick 16.12.2026, Plan https://claude.ai/artifact/6sb1AFAvkscknpPTdYTWPd).

Baut Teile wie der Rohr-Editor (schneidweg-Eingaben, ohne STEP) in allen Kombinationen aus Profil, Eckradius
(0, ½, 1, 2 und 3 × Wand), Kontur, Seite und Lage und prüft das 3D-Netz (rohr3d.netz, dasselbe Netz zeigen Editor,
Viewer und STEP-Export) gegen Regeln, die ohne zweites Rechenmodell gelten:

- I1 dicht: das Netz ist geschlossen. Gemessen über das Volumen bei verschobenem Ursprung: der Unterschied geteilt
  durch die Verschiebung ist die Fläche der Lücke (Grenze 0,01 mm², darunter unsichtbar).
- I2 Lochwand gerade: der Lochrand innen liegt genau unter dem Rand außen – auf der ebenen Wand senkrecht zur Wand,
  am Rundrohr auf dem Strahl zur Achse (Grenze 0,02 mm). Damit fiel die schräge Bohrung am Alurohr auf (PR 953).
- I3 Lochwand-Fläche: Fläche der Lochwand = Randlänge × Wand (Grenze 1 %, nur ebene Wand).
- I4 Lage: Lochmitte auf der gewählten Seite, Abstand zur Wandmitte = Querlage q, Längslage = x (0,02 mm).
- I5 Schnittlänge: Länge des Lochrands außen = Schnittlänge der Kontur (schneidweg.kontur), Grenze 0,3 %
  (Vieleck der Anzeige); am Rundrohr ist der Rand außen absichtlich breiter (Innenkante maßhaltig): dort innen.
- I6 Flächenbilanz: die Außenhaut verliert die Fläche des Lochs (Grenze 0,5 %), auf ebener Wand die Innenhaut gleich.
- I7 Ende in 3D (Gehrung mit 3D-Schnitt): die Stirnfläche ist der Querschnitt / cos(Winkel) (Grenze 0,2 %).
- O1 offene Profile (U, Winkel): das Loch ist in der Fläche ausgeschnitten (sonst nur als Linie gezeichnet).

Es wird nichts am Programm geändert. Aufruf:
  python werkzeuge/varianten_matrix.py [--bericht DATEI.md] [--json DATEI] [--nur QR,RR] [--prozesse 4]
Ergebnis 0 = alle Fälle ohne Befund, 1 = Befunde (Liste im Bericht).
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent
sys.path.insert(0, str(WURZEL / "programm"))

from rohrlaser import rohr3d, schneidweg as sw, skizze as sk  # noqa: E402

LAENGE = 300.0
GRENZE_DICHT = 0.01            # mm² Lücke
VERSCHIEBUNG = 100.0     # mm: Ursprung je Achse so weit verschoben (Lückenfläche als Vektor)
GRENZE_LAGE = 0.02
GRENZE_WANDFLAECHE = 0.01
GRENZE_SCHNITT = 0.003
GRENZE_BILANZ = 0.005
GRENZE_ENDE = 0.002
RADIUS_FAKTOREN = (0.0, 0.5, 1.0, 2.0, 3.0)
KASTEN = (("QR 40x2", dict(form="Quadratrohr", a=40, b=40, wand=2)),
          ("QR 30x1,5", dict(form="Quadratrohr", a=30, b=30, wand=1.5)),
          ("RE 60x40x3", dict(form="Rechteckrohr", a=60, b=40, wand=3)),
          ("RE 120x60x6", dict(form="Rechteckrohr", a=120, b=60, wand=6)))
RUND = (("RR 42,4x2", dict(form="Rundrohr", a=42.4, wand=2)),
        ("RR 88,9x3", dict(form="Rundrohr", a=88.9, wand=3)),
        ("RR 21,3x2", dict(form="Rundrohr", a=21.3, wand=2)))
OFFEN = (("U 60x30x4", dict(form="U-Profil", a=60, b=30, wand=4)),
         ("L 40x40x4", dict(form="Winkel", a=40, b=40, wand=4)))
SEITEN = {"oben": (0.0, 1.0), "vorne": (-1.0, 0.0), "unten": (0.0, -1.0), "hinten": (1.0, 0.0)}     # Normale (X, Y)
RUND_WINKEL = (0.0, 90.0, 225.0)


def konturen(breite):
    """Konturen für eine Wand der Breite [mm]: (Name, Eingabe ohne x/q/seite, halbe Ausdehnung quer)."""
    d = round(max(3.0, min(10.0, breite * 0.3)), 1)
    return (("Bohrung", dict(art=sw.BOHRUNG, d=d), d / 2),
            ("Langloch längs", dict(art=sw.LANGLOCH, l=3 * d, b=d * 0.8), d * 0.4),
            ("Langloch quer", dict(art=sw.LANGLOCH, l=1.5 * d, b=d * 0.6, quer=True), d * 0.75),
            ("Langloch 30°", dict(art=sw.LANGLOCH, l=1.5 * d, b=d * 0.6, drehung=30), d * 0.75),
            ("Rechteck R", dict(art=sw.RECHTECK, b=2 * d, h=d, r=d * 0.2), d / 2),
            ("Polygon", dict(art=sw.POLYGON, punkte=f"0,0; {2 * d:g},0; {d:g},{d:g}"), d / 2))


# ---------------------------------------------------------------------------------------------------- Netz-Größen
def _dreiecke(n, art):
    p, t = n["p"], n["t"].get(art, ())
    for i in range(0, len(t), 3):
        yield [(p[3 * t[i + j]], p[3 * t[i + j] + 1], p[3 * t[i + j] + 2]) for j in range(3)]


def flaeche(n, art):
    s = 0.0
    for a, b, c in _dreiecke(n, art):
        u = [b[k] - a[k] for k in range(3)]
        v = [c[k] - a[k] for k in range(3)]
        s += 0.5 * math.sqrt((u[1] * v[2] - u[2] * v[1]) ** 2 + (u[2] * v[0] - u[0] * v[2]) ** 2 +
                             (u[0] * v[1] - u[1] * v[0]) ** 2)
    return s


def volumen(n, o=(0.0, 0.0, 0.0)):
    v = 0.0
    for art in n["t"]:
        for a, b, c in _dreiecke(n, art):
            a, b, c = [[q[k] - o[k] for k in range(3)] for q in (a, b, c)]
            v += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) +
                  a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
    return v


def _auf_zug(u, v, zug, grenze=2e-3):
    for (u0, v0), (u1, v1) in zip(zug, zug[1:] + zug[:1]):
        du, dv = u1 - u0, v1 - v0
        lg = du * du + dv * dv
        f = 0.0 if lg < 1e-18 else max(0.0, min(1.0, ((u - u0) * du + (v - v0) * dv) / lg))
        if math.hypot(u0 + f * du - u, v0 + f * dv - v) < grenze:
            return True
    return False


def raender(n, prof):
    """Lochrand außen und innen als Strecken: Kanten der Lochwand, deren beide Ecken auf dem Außen- bzw.
    Innenumriss des Querschnitts liegen (unabhängig von der Anzeige-Linie, die etwas über der Oberfläche liegt)."""
    qs = sk.Querschnitt(rohr3d.mit_radius(prof, {}))
    um = qs.umriss_rund(12)
    art = {}

    def lage(q):
        if q not in art:
            u, v = -q[0], q[1]          # Netz: X = −u, Y = v (rohr3d._xyz)
            art[q] = "a" if _auf_zug(u, v, list(um[0])) else "i" if _auf_zug(u, v, list(um[1])) else ""
        return art[q]
    sa, si = set(), set()
    for d in _dreiecke(n, "K"):
        d = [tuple(round(c, 4) for c in q) for q in d]
        for p, q in ((d[0], d[1]), (d[1], d[2]), (d[2], d[0])):
            if p == q or lage(p) != lage(q) or not lage(p):
                continue
            (sa if lage(p) == "a" else si).add((min(p, q), max(p, q)))
    return sorted(sa), sorted(si)


def strecken_mitte(st):
    """Schwerpunkt der Strecken nach Länge (unabhängig davon, wie dicht die Punkte liegen)."""
    s, m = 0.0, [0.0, 0.0, 0.0]
    for a, b in st:
        lg = math.dist(a, b)
        s += lg
        for k in range(3):
            m[k] += lg * (a[k] + b[k]) / 2
    return tuple(c / s for c in m) if s else None


def _abstand(p, st):
    best = float("inf")
    for a, b in st:
        d = [b[k] - a[k] for k in range(3)]
        lg = sum(c * c for c in d)
        f = 0.0 if lg < 1e-18 else max(0.0, min(1.0, sum((p[k] - a[k]) * d[k] for k in range(3)) / lg))
        best = min(best, math.dist(p, [a[k] + f * d[k] for k in range(3)]))
    return best


def querschnitt(prof):
    """Fläche des Querschnitts [mm²] aus dem Umriss, wie ihn das Netz nutzt."""
    um = sk.Querschnitt(rohr3d.mit_radius(prof, {})).umriss_rund(12)

    def f(z):
        return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(z, z[1:] + z[:1]))) / 2
    return f(um[0]) - (f(um[1]) if len(um) > 1 else 0.0)


def luecke(n):
    """Fläche der Lücke im Netz [mm²] (0 = geschlossen): Der Volumen-Unterschied bei um s verschobenem Ursprung ist
    s · A (A = gerichtete Fläche des offenen Rands); je Achse einmal verschoben ergibt A ganz, |A| gilt (eine
    Verschiebung allein sah eine Lücke quer zu ihr nicht, Codex-Befund 16.12.2026)."""
    v0 = volumen(n)
    return math.sqrt(sum(((volumen(n, tuple(VERSCHIEBUNG if k == i else 0.0 for k in range(3))) - v0)
                          / VERSCHIEBUNG) ** 2 for i in range(3)))


def _netz(prof, zeilen, a=None, d3=False):
    e = sw.v_ergaenzen(dict(a=a or {}, b={}, laenge=LAENGE, konturen=zeilen, d3=d3), prof)
    return rohr3d.netz_rechnen(e, prof, LAENGE)


# ---------------------------------------------------------------------------------------------------- Fälle
def faelle(nur=None):
    """Alle Fälle: dict(id, gruppe, profil, kontur, seite, q, eben, ...)."""
    out = []
    for name, p in KASTEN:
        for f in RADIUS_FAKTOREN:
            prof = dict(p, r_aussen=round(f * p["wand"], 3))
            for seite in SEITEN:
                breite = p["b"] if seite in ("vorne", "hinten") else p["a"]
                # ebener Teil außen und innen (Innenradius = Außenradius − Wand): das Loch bleibt auf beiden eben
                flach = min(breite / 2 - prof["r_aussen"], breite / 2 - p["wand"] - max(prof["r_aussen"] - p["wand"], 0))
                for kname, k, halb in konturen(min(p["a"], p["b"])):
                    q_rand = round(max(0.0, flach - halb - 0.5), 2)
                    for q in sorted({0.0, q_rand}):
                        out.append(dict(id=f"{name} r{prof['r_aussen']:g} {kname} {seite} q{q:g}", gruppe="kasten",
                                        name=name, profil=prof, kontur=kname, eingabe=dict(k, anzahl=1, x=120.0, q=q,
                                                                                            seite=seite),
                                        seite=seite, q=q))
    for name, p in RUND:
        for w in RUND_WINKEL:
            for kname, k, _ in konturen(p["a"] * 0.6):
                out.append(dict(id=f"{name} {kname} {w:g}°", gruppe="rund", name=name, profil=dict(p), kontur=kname,
                                eingabe=dict(k, anzahl=1, x=120.0, q=0.0, seite=f"{w:g}"), seite=w, q=0.0))
    for name, p in KASTEN[:3] + RUND[:2]:
        for f in (RADIUS_FAKTOREN if p["form"] != "Rundrohr" else (0.0,)):
            prof = dict(p, r_aussen=round(f * p["wand"], 3)) if p["form"] != "Rundrohr" else dict(p)
            for w in (30.0, 45.0):
                for achse in sw.ACHSEN:
                    for d3 in (True, False):
                        out.append(dict(id=f"{name} r{prof.get('r_aussen', 0):g} Gehrung {w:g}° {achse}"
                                        f"{' 3D' if d3 else ''}", gruppe="ende", name=name, profil=prof,
                                        kontur="Gehrung", ende=dict(winkel=w, achse=achse, **({"d3": True} if d3 else {})),
                                        d3=d3, winkel=w, seite=None, q=0.0))
    for name, p in OFFEN:
        kname, k, _ = konturen(min(p["a"], p["b"]) - p["wand"])[0]
        out.append(dict(id=f"{name} {kname}", gruppe="offen", name=name, profil=dict(p), kontur=kname,
                        eingabe=dict(k, anzahl=1, x=120.0, q=0.0), seite=None, q=0.0))
    if nur:
        out = [f for f in out if any(f["id"].startswith(s) for s in nur)]
    return out


_LEER = {}


def _leer(prof):
    schl = json.dumps(prof, sort_keys=True)
    if schl not in _LEER:
        n = _netz(prof, [])
        _LEER[schl] = (flaeche(n, "A"), flaeche(n, "I"))
    return _LEER[schl]


def pruefen(fall):
    """Ein Fall: dict mit den Werten und der Liste der Befunde."""
    prof = fall["profil"]
    befunde, werte = [], {}
    if fall["gruppe"] == "ende":
        n = _netz(prof, [], fall["ende"], fall["d3"])
        lk = luecke(n)
        werte["luecke"] = round(lk, 5)
        if lk > GRENZE_DICHT:
            befunde.append(f"I1 Netz nicht geschlossen (Lücke ≈ {lk:.3f} mm²)")
        if fall["d3"]:
            soll = querschnitt(prof) / math.cos(math.radians(fall["winkel"]))
            ist = flaeche(n, "EA")
            werte["stirn"], werte["stirn_soll"] = round(ist, 3), round(soll, 3)
            if abs(ist - soll) > GRENZE_ENDE * soll:
                befunde.append(f"I7 Stirnfläche {ist:.2f} mm² statt {soll:.2f} mm²")
        return dict(id=fall["id"], befunde=befunde, werte=werte)
    ein = fall["eingabe"]
    n = _netz(prof, [ein])
    if not n:
        return dict(id=fall["id"], befunde=["kein Netz"], werte={})
    a0, i0 = _leer(prof)
    lg = sw.kontur(ein)[0]
    werte["schnitt"] = round(lg, 3)
    if fall["gruppe"] == "offen":
        werte["A_weg"] = round(a0 - flaeche(n, "A"), 2)
        if werte["A_weg"] < 1.0:
            befunde.append(f"O1 Loch nicht in der Fläche ausgeschnitten (Außenhaut {werte['A_weg']:g} mm² kleiner)")
        return dict(id=fall["id"], befunde=befunde, werte=werte)

    # I1 dicht
    lk = luecke(n)
    werte["luecke"] = round(lk, 5)
    if lk > GRENZE_DICHT:
        befunde.append(f"I1 Netz nicht geschlossen (Lücke ≈ {lk:.3f} mm²)")
    aussen, innen = raender(n, prof)
    co, ci = strecken_mitte(aussen), strecken_mitte(innen)
    if not co or not ci or not aussen:
        befunde.append("Lochwand fehlt")
        return dict(id=fall["id"], befunde=befunde, werte=werte)
    wand = prof["wand"]
    rund = fall["gruppe"] == "rund"
    if rund:
        lg_o = math.hypot(co[0], co[1]) or 1.0
        nx, ny = co[0] / lg_o, co[1] / lg_o
    else:
        nx, ny = SEITEN[fall["seite"]]
    # I2 Lochwand gerade. Ebene Wand: jeder Punkt des Rands innen, um die Wand nach außen gerückt, liegt auf dem
    # Rand außen. Rundrohr: die Mitte innen liegt auf dem Strahl von der Achse durch die Mitte außen
    if rund:
        dx, dy, dz = ci[0] - co[0], ci[1] - co[1], ci[2] - co[2]
        schief = math.hypot(dx * -ny + dy * nx, dz) if fall["kontur"] != "Polygon" else 0.0
    else:
        punkte = {p for st in innen for p in st}
        schief = max((_abstand((p[0] + wand * nx, p[1] + wand * ny, p[2]), aussen) for p in punkte), default=0.0)
    werte["schief"] = round(schief, 4)
    if schief > GRENZE_LAGE:
        befunde.append(f"I2 Lochwand schräg (Rand innen bis {schief:.3f} mm neben dem Rand außen)")
    # I4 Lage
    if rund:
        w = math.radians(fall["seite"])
        sx, sy = -math.sin(w), math.cos(w)
        ab = math.degrees(math.acos(max(-1.0, min(1.0, nx * sx + ny * sy))))
        werte["winkel_ab"] = round(ab, 3)
        if ab * math.pi / 180 * prof["a"] / 2 > GRENZE_LAGE and fall["kontur"] != "Polygon":
            befunde.append(f"I4 Lage: Loch {ab:.2f}° neben der gewählten Seite")
    else:
        flaechen_abst = co[0] * nx + co[1] * ny
        hoehe = (prof["b"] if nx == 0 else prof["a"]) / 2      # oben/unten: Höhe b, vorne/hinten: Breite a
        werte["auf_flaeche"] = round(flaechen_abst - hoehe, 4)
        q_ist = abs(co[0] * -ny + co[1] * nx)
        werte["q_ab"] = round(q_ist - abs(fall["q"]), 4)
        if abs(flaechen_abst - hoehe) > GRENZE_LAGE:
            befunde.append(f"I4 Lage: Loch nicht auf der Seite {fall['seite']} ({flaechen_abst - hoehe:+.3f} mm)")
        if abs(q_ist - abs(fall["q"])) > GRENZE_LAGE and fall["kontur"] != "Polygon":
            befunde.append(f"I4 Lage quer {q_ist:.3f} statt {abs(fall['q']):g} mm")
    if abs(co[2] - ein["x"]) > GRENZE_LAGE and fall["kontur"] != "Polygon":
        befunde.append(f"I4 Lage längs {co[2]:.3f} statt {ein['x']:g} mm")
    werte["x_ab"] = round(co[2] - ein["x"], 4)
    # I5 Schnittlänge (Rand außen, am Rundrohr innen maßhaltig)
    rand = sum(math.dist(a, b) for a, b in aussen)
    werte["rand"] = round(rand, 3)
    if not rund and abs(rand - lg) > GRENZE_SCHNITT * lg:
        befunde.append(f"I5 Rand außen {rand:.3f} mm statt Schnittlänge {lg:.3f} mm")
    # I3 / I6 Flächen (nur ebene Wand)
    k = flaeche(n, "K")
    a_weg, i_weg = a0 - flaeche(n, "A"), i0 - flaeche(n, "I")
    werte["K"], werte["A_weg"], werte["I_weg"] = round(k, 3), round(a_weg, 3), round(i_weg, 3)
    if not rund:
        if abs(k - rand * wand) > GRENZE_WANDFLAECHE * rand * wand:
            befunde.append(f"I3 Lochwand {k:.2f} mm² statt {rand * wand:.2f} (Rand × Wand)")
        if abs(a_weg - i_weg) > GRENZE_BILANZ * a_weg:
            befunde.append(f"I6 Loch innen {i_weg:.2f} mm² statt außen {a_weg:.2f} mm²")
    elif a_weg < i_weg - GRENZE_BILANZ * a_weg:
        befunde.append(f"I6 Rundrohr: Loch außen {a_weg:.2f} kleiner als innen {i_weg:.2f} mm²")
    return dict(id=fall["id"], befunde=befunde, werte=werte)


def lauf(faelle_, prozesse=1):
    if prozesse > 1:
        from multiprocessing import Pool
        with Pool(prozesse) as pool:
            return pool.map(pruefen, faelle_, chunksize=8)
    return [pruefen(f) for f in faelle_]


def bericht(ergebnisse, dauer):
    befund = [e for e in ergebnisse if e["befunde"]]
    zeilen = ["# Varianten-Matrix Editor-3D", "",
              f"{len(ergebnisse)} Fälle in {dauer:.0f} s, {len(ergebnisse) - len(befund)} ohne Befund, "
              f"{len(befund)} mit Befund.", "",
              "Regeln: I1 dicht, I2 Lochwand gerade, I3 Lochwand-Fläche, I4 Lage, I5 Schnittlänge, I6 Flächenbilanz, "
              "I7 Stirnfläche, O1 offene Profile ausgeschnitten.", ""]
    arten = {}
    for e in befund:
        for b in e["befunde"]:
            arten.setdefault(b.split(" ")[0], []).append(e["id"])
    if arten:
        zeilen += ["| Regel | Fälle | Beispiel |", "|---|---|---|"]
        for r, ids in sorted(arten.items()):
            zeilen.append(f"| {r} | {len(ids)} | {ids[0]} |")
        zeilen += ["", "## Befunde je Fall", ""]
        for e in befund:
            zeilen.append(f"- **{e['id']}**: " + "; ".join(e["befunde"]))
    return "\n".join(zeilen) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--bericht")
    ap.add_argument("--json")
    ap.add_argument("--nur", help="Fall-Anfänge mit Komma, z. B. 'QR 40x2,RR'")
    ap.add_argument("--prozesse", type=int, default=1)
    a = ap.parse_args(argv)
    t0 = time.time()
    fl = faelle(a.nur.split(",") if a.nur else None)
    erg = lauf(fl, a.prozesse)
    text = bericht(erg, time.time() - t0)
    if a.bericht:
        Path(a.bericht).write_text(text, encoding="utf-8")
    if a.json:
        Path(a.json).write_text(json.dumps(erg, ensure_ascii=False, indent=1), encoding="utf-8")
    print(text if len(text) < 6000 else text[:6000] + "\n…")
    return 1 if any(e["befunde"] for e in erg) else 0


if __name__ == "__main__":
    sys.exit(main())
