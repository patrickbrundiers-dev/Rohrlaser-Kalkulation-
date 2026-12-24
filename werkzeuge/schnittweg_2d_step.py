"""Schnittweg in 2D gegen die STEP (Plan „Jede Kontur im Editor bearbeitbar machen“, Stufe 2 Paket S5, Patrick
16.12.2026; mit dem Geometrie-Thread abgestimmt: Katalogspalte 2D).

Die STEP wird wie im Programm gemessen (step_messen) und übernommen (step.uebernehmen). Je Rohr kommen dann zwei
Fassungen derselben Abwicklung (x längs ab Ende A, t auf der echten Außenhaut ab der Naht) nebeneinander:

- STEP: die Kanten des gemessenen Netzes (Konturen K, Enden EA/EB, genaue Fassung 'lg'), die auf der Außenhaut
  liegen, über abwicklung.zug_2d (radial auf den Umriss, wie die 3D-Linien der Schneidfolge) in die Abwicklung gelegt;
- Editor: abwicklung.linien, also genau die Linien, die der Editor in 2D zeigt und als DXF schreibt (Konturen und
  Schnittlinien der Enden), aus den übernommenen Eingaben; ebene Gehrungen wie konstruiert (step_gegenprobe.
  wie_konstruiert), weil die STEP sie so zeigt und die Fertigung in 2D sie absichtlich anders schneidet.

Gemessen wird in beide Richtungen (jede STEP-Kante muss auf einer Editor-Linie liegen und umgekehrt):
lage_max = größter Abstand [mm], laenge_abw_proz = Abweichung der Schnittlänge (Summe der Linien) Editor gegen STEP
[%]. Grenzen GRENZE_LAGE und GRENZE_LAENGE; jede Überschreitung steht als Befund im Ergebnis. Nur lesend: das
Werkzeug rechnet nichts im Programm neu und ändert keinen Preis.

Offene Profile (L, U, C, Flachstahl; S5 Teil 2): die STEP misst sie in eigener Lage, das Modell wird wie in
step_gegenprobe ausgerichtet (lage_offen) und die STEP-Kanten in seine Lage zurückgelegt; es zählt nur die
Außenfläche (AUSSEN_OFFEN), nicht Innenseite und Stirn der Schenkel; Flachstahl: Rand einer Bohrung nur auf einer
Seite (gegenseite). Die Skizze zeichnet offene Profile ohne Walz-/Biegeradien und ohne Lippen (Kantprofil C):
das bleibt als Befund stehen.

Nicht vergleichbar (wie step_gegenprobe.vergleichbar): T-/I-Träger, RP-Profile, Biegerohre, Knickrahmen, Bleche.

Braucht PostgreSQL (Datenbank des Programms):
  python werkzeuge/mit_pg.py -- python werkzeuge/schnittweg_2d_step.py DATEI.step [DATEI2.step …]
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parent

GRENZE_LAGE = 0.02       # mm: so weit darf eine Linie in 2D neben der STEP-Kante liegen
GRENZE_LAENGE = 0.1      # %: so weit darf die Schnittlänge in 2D von der STEP abweichen
SCHRITT = 0.25           # mm: Abtastung der Linien und Rundung der Editor-Konturen (Sehnenfehler weit unter 0,02)
GRENZE_ZUSATZ = 0.1      # mm: 2D-Linie ohne STEP-Kante (gegen die Sehnen der STEP-Fassung, wie step_gegenprobe)
WEITE = 3.0              # mm: weiter wird nicht gesucht (Abstand gilt dann als WEITE)
ARTEN = ("K", "EA", "EB")
AUSSEN_OFFEN = 0.25      # mm: offene Profile – Kantenpunkte so nah an der Außenfläche (Stirn der Schenkel zählt nicht;
                         # wie step_gegenprobe.GRENZE_OFFEN, die Ausrichtung trifft gewalzte Profile auf ~0,05)
NACHZIEHEN = 0.5         # mm: offene Profile – Punktpaare für das Nachziehen der Ausrichtung
AUSLASSEN = ("Senkung",)     # Konturarten, deren Schnitt bewusst nicht dem Rand außen in der STEP folgt


def _pfade():
    for p in (HIER, WURZEL / "programm", WURZEL / "programm" / "step_messung"):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


# ---------------------------------------------------------------------- Linien
def _laenge(pk):
    return sum(math.dist(a, b) for a, b in zip(pk, pk[1:]))


def _aussen(qs, p, wand, grenze=None):
    """Liegt der Netzpunkt p (rohr3d._xyz: (−u, v, x)) auf der Außenhaut (näher an ihr als grenze, sonst die halbe
    Wand)?"""
    from rohrlaser import skizze as sk
    u, v = -float(p[0]), float(p[1])
    s = sk.uv_zu_s(qs, u, v)
    (uo, vo), _ = qs.s_zu_uv(s if sk._offen(qs) else s % qs.umfang)    # offen: s = Umfang ist das freie Schenkelende
    uo, vo, _ = sk.rund_ort(qs, uo, vo)          # Eckradius (Flachoval: Halbkreis)
    return math.hypot(u - uo, v - vo) < (wand / 2 if grenze is None else grenze)


def _laeufe(pk, gut):
    """Teilzüge aus pk, deren Punkte alle gut sind (mindestens zwei Punkte)."""
    out, lauf = [], []
    for p, g in zip(pk, gut):
        if g:
            lauf.append(p)
            continue
        if len(lauf) >= 2:
            out.append(lauf)
        lauf = []
    if len(lauf) >= 2:
        out.append(lauf)
    return out


def zurueck_bewegen(p, lage):
    """Netzpunkt der STEP in die Lage des Modells: Umkehr von step_gegenprobe._bewegen (lage = (c, s, sp, sh))."""
    c, s, sp, sh = lage
    dx, dy = p[0] - sh[0], p[1] - sh[1]
    return (sp * (c * dx + s * dy), -s * dx + c * dy, p[2] - sh[2])


def lage_offen(netz, profil, eingaben, laenge):
    """Offenes Profil: Lage (c, s, sp, sh) des Editor-Modells auf der STEP wie step_gegenprobe (Ende A ausgerichtet,
    Ende B und Konturen entscheiden mit) oder None. Die STEP misst offene Profile in ihrer eigenen Lage (Schwerpunkt,
    Drehung um die Achse), das Modell liegt wie die Skizze."""
    from rohrlaser import rohr3d
    from rohrlaser import step_gegenprobe as gp
    mod = rohr3d.netz(gp.wie_konstruiert(eingaben), profil, laenge)
    if not mod:
        return None

    def lin(n, *arten):
        return gp._strecken([z for a in arten for z in (n.get("l") or {}).get(a, [])])
    a = gp._ausrichten(lin(mod, "EA"), lin(netz, "EA"), rohr3d.ABSTAND, lin(mod, "K", "EB"), lin(netz, "K", "EB"))
    if a is None:
        return None
    # nachziehen: _ausrichten verschiebt achtmal über den Mittelwert und bleibt an Ecken (Flächen quer zueinander
    # ziehen nur je eine Richtung) bis ~0,05 mm daneben; hier bis die Verschiebung unter 0,1 µm liegt, nur mit Paaren
    # bis NACHZIEHEN (gewalzte Radien und die Innenseite der STEP zählen nicht)
    _, c, s, sp, sh = a
    mod_l, raster = lin(mod, "EA", "EB"), gp._Raster(lin(netz, "EA", "EB"), NACHZIEHEN)
    punkte = [tuple(p[i] + (q[i] - p[i]) * k / max(1, int(math.dist(p, q) / 0.5)) for i in range(3))
              for p, q in mod_l for k in range(max(1, int(math.dist(p, q) / 0.5)) + 1)]
    sh = list(sh)
    for _ in range(200):
        paare = []
        for p in punkte:
            b = (c * p[0] * sp - s * p[1] + sh[0], s * p[0] * sp + c * p[1] + sh[1], p[2] + sh[2])
            n = raster._naechst(b)
            if n is not None and n[0] < NACHZIEHEN:
                paare.append((b, n[1]))
        if not paare:
            break
        d = [sum(q[i] - p[i] for p, q in paare) / len(paare) for i in range(3)]
        sh = [sh[i] + d[i] for i in range(3)]
        if math.hypot(*d) < 1e-7:
            break
    return c, s, sp, sh


def step_linien(qs, mantel, netz, wand, ausgelassen=(), lage=None):
    """{Art: [[(x, t)]]} der STEP-Kanten auf der Außenhaut in der Abwicklung (Arten K, EA, EB). Die Punkte sind die
    Stützpunkte der genauen Fassung 'lg' (auf der exakten Kante). Konturkanten ganz in einer der Hüllen ausgelassen
    (um ihre halbe Größe erweitert: Kegel der Senkung) zählen nicht."""
    from rohrlaser import abwicklung as ab
    from rohrlaser import netz_daten
    from rohrlaser import skizze as sk
    netz = netz_daten.genaue_linien(netz)
    offen = sk._offen(qs)
    out = {}
    for art in ARTEN:
        for z in (netz.get("l") or {}).get(art) or ():
            pk = [tuple(z[i:i + 3]) for i in range(0, len(z) - 2, 3)]
            if lage is not None:
                pk = [zurueck_bewegen(p, lage) for p in pk]
            if len(pk) < 2:
                continue
            if offen:
                # offenes Profil: Kanten liegen auf beiden Seiten der Wand und über die Stirn der Schenkel; in 2D
                # steht nur die Außenfläche – nur die Teile genau auf ihr zählen
                teile = _laeufe(pk, [_aussen(qs, p, wand, AUSSEN_OFFEN) for p in pk])
            elif sum(_aussen(qs, p, wand) for p in pk) * 2 < len(pk):      # Kante der Innenhaut
                continue
            else:
                teile = [pk]
            for teil in teile:
                for zug in ab.zug_2d(qs, teil):
                    zug = [(x, mantel.t(s)) for x, s in zug]
                    if art == "K" and any(_in_huelle(zug, h, mantel.umfang) for h in ausgelassen):
                        continue
                    out.setdefault(art, []).append(zug)
                    if art == "K":
                        out.setdefault("K_3d", []).append(teil)
    return out


def gegenseite(qs, st, ed, umfang):
    """Flachstahl: eine Kontur geht durch die ganze Dicke, die STEP hat ihren Rand auf Ober- und Unterseite (beide
    Außenfläche), 2D zeichnet ihn einmal. Je Paar (an der Mittelebene gespiegelt deckungsgleich) bleibt die Kante,
    die näher an einer 2D-Kontur liegt. Ergebnis: Anzahl weggelassener Kanten."""
    ks, k3 = st.get("K") or [], st.get("K_3d") or []
    if qs.form != "Flachstahl" or len(ks) < 2 or not ed.get("K"):
        return 0
    mitte = [tuple(sum(p[i] for p in z) / len(z) for i in range(3)) for z in k3]
    weg = set()
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            if i in weg or j in weg:
                continue
            a, b = mitte[i], mitte[j]
            if abs(a[1] + b[1]) < 0.5 and abs(a[1] - b[1]) > qs.H / 2 and math.hypot(a[0] - b[0], a[2] - b[2]) < 0.5:
                di = float(_abstaende(ks[i], ed["K"], umfang).max())
                dj = float(_abstaende(ks[j], ed["K"], umfang).max())
                weg.add(j if di <= dj else i)
    st["K"] = [z for n, z in enumerate(ks) if n not in weg]
    st["K_3d"] = [z for n, z in enumerate(k3) if n not in weg]
    return len(weg)


def _in_huelle(zug, h, umfang):
    x0, t0, x1, t1 = h
    r = max(x1 - x0, t1 - t0) / 2
    return any(all(x0 - r <= x <= x1 + r and t0 - r <= t + k * umfang <= t1 + r for x, t in zug) for k in (-1, 0, 1))


def editor_linien(qs, mantel, eingaben, laenge, ausgelassen=None):
    """{Art: [[(x, t)]]} der Editor-Linien (abwicklung.linien): K = Konturen (geschlossen), EA/EB = Enden.
    Außen vor bleiben Senkungen (auch Schweißfase: geschnitten wird der Ø innen, Patrick 28.10.2026, die STEP zeigt
    außen den Rand des Kegels) und in der STEP schräge Konturen ohne 3D (2D an der Innenkante 90°, 'umriss_step');
    ihre Hülle (x0, t0, x1, t1) kommt in die Liste ausgelassen."""
    from rohrlaser import abwicklung as ab
    out = {}
    for li in ab.linien(qs, eingaben, laenge, mantel, schritt=SCHRITT):
        k = li["kennung"]
        art = "EA" if k == "ende:a" else "EB" if k == "ende:b" else "K" if k.startswith("kontur:") else None
        if art is None or li["art"] in ab.GRAVUREN:
            continue
        zeilen = (eingaben or {}).get("konturen") or []
        ein = zeilen[li["zeile"]] if li.get("zeile") is not None and li["zeile"] < len(zeilen) else {}
        if li["art"] in AUSLASSEN or (ein.get("umriss_step") and not ein.get("d3")):
            if ausgelassen is not None and li["punkte"]:
                xs, ts = [p[0] for p in li["punkte"]], [p[1] for p in li["punkte"]]
                ausgelassen.append((min(xs), min(ts), max(xs), max(ts)))
            continue
        pk = list(li["punkte"])
        if li["geschlossen"] and len(pk) > 2:
            pk.append(pk[0])
        out.setdefault(art, []).append(pk)
        if art == "K":
            out.setdefault("K_zeile", []).append(li["zeile"])
    return out


def _dicht(pk, schritt=SCHRITT):
    out = [pk[0]]
    for a, b in zip(pk, pk[1:]):
        n = max(1, math.ceil(math.dist(a, b) / schritt))
        out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(1, n + 1)]
    return out


def _abstaende(punkte, zuege, umfang):
    """Abstand jedes Punkts (x, t) zur nächsten Strecke der Linienzüge; t läuft um (Naht der Abwicklung)."""
    import numpy as np
    seg = [(a, b) for z in zuege for a, b in zip(z, z[1:]) if a != b]
    if not punkte:
        return np.zeros(0)
    if not seg:
        return np.full(len(punkte), WEITE)
    a = np.array([s[0] for s in seg], float)
    b = np.array([s[1] for s in seg], float)
    a = np.concatenate([a + (0, k * umfang) for k in (-1, 0, 1)])
    b = np.concatenate([b + (0, k * umfang) for k in (-1, 0, 1)])
    ab_ = b - a
    lg = np.maximum((ab_ ** 2).sum(1), 1e-18)
    p = np.array(punkte, float)
    out = np.empty(len(p))
    for i in range(0, len(p), 256):
        q = p[i:i + 256, None, :]
        f = np.clip(((q - a) * ab_).sum(2) / lg, 0.0, 1.0)
        d = np.sqrt((((a + f[..., None] * ab_) - q) ** 2).sum(2))
        out[i:i + 256] = d.min(1)
    return np.minimum(out, WEITE)


def innen_bezug(qs, mantel, ring, zug, ein, e):
    """STEP-Kante außen zug [(x, t)] einer Kontur, die in 2D innen maßhaltig geschnitten wird (schnittflaeche.
    innen_2d: Rundrohr und Eckradius, Patrick 23.10./20.11.2026), auf den Schnitt umgerechnet, den das Programm
    dafür vorsieht: die Kante geht senkrecht zur Wand in der Konturmitte (wie die Bohrung in der STEP) auf die
    Innenhaut, von dort mit gleichem Anteil je Stück auf den Außenumriss (schnittflaeche.innen_massgebend, Laser
    senkrecht zur Oberfläche). Ohne Ring oder Treffer bleibt der Punkt."""
    from rohrlaser import schnittflaeche as sf
    from rohrlaser import skizze as sk
    from rohrlaser.abwicklung import _ring_punkt
    from rohrlaser.rohr3d import _t_von
    aussen, innen, cum, cum_i = ring
    U = qs.umfang
    s0 = sk.s_lage(qs, ein)
    if qs.r and 0 < qs.wand < qs.r:     # Rundrohr genau: Abstand q quer in der Draufsicht, innen Bogen asin(q / ri)
        R, ri = qs.r, qs.r - qs.wand
        tm = mantel.t(s0)
        out = []
        for x, t in zug:
            dt = (t - tm + U / 2) % U - U / 2
            q = R * math.sin(dt / R)
            out.append((x, t - dt + R * math.asin(max(-1.0, min(1.0, q / ri)))))
        return out
    _, n = qs.s_zu_uv(s0 % U)
    eben = qs.form in sk.KASTEN_RUND and not qs.r and qs.radius <= qs.wand
    um = sf._umrechnen_eben if eben else sf._umrechnen
    out = []
    for x, t in zug:
        (u, v), _ = qs.s_zu_uv(mantel.s(t) % U)
        u, v, _ = sk.rund_ort(qs, u, v)
        lam = sf.strahl_bis(innen, (u, v), (-n[0], -n[1]))
        if lam is None:
            out.append((x, t))
            continue
        ti = _t_von(innen, cum_i, u - lam * n[0], v - lam * n[1])
        uo, vo = _ring_punkt(aussen, cum, um(ti % cum_i[-1], cum_i, cum))
        t_ = mantel.t(sk.uv_zu_s(qs, uo, vo))
        out.append((x, t_ + mantel.umfang * round((t - t_) / mantel.umfang)))
    return out


def bezug_innen(qs, mantel, st, ed, eingaben):
    """STEP-Konturkanten st['K'], deren nächste Editor-Kontur in 2D innen maßhaltig ist (Partner über die Mitte),
    durch innen_bezug ersetzen. Ergebnis: Anzahl umgerechneter Kanten."""
    from rohrlaser import abwicklung as ab
    from rohrlaser import schnittflaeche as sf
    ring = ab.ringe(qs)
    zeilen = (eingaben or {}).get("konturen") or []
    if ring is None or not ed.get("K"):
        return 0
    n = 0
    for i, z in enumerate(st.get("K") or ()):
        p = _partner(z, ed["K"], mantel.umfang)
        zeile = ed["K_zeile"][ed["K"].index(p)]
        ein = zeilen[zeile] if zeile is not None and zeile < len(zeilen) else None
        if ein and sf.innen_2d(ein, eingaben):
            neu = innen_bezug(qs, mantel, ring, z, ein, eingaben)
            if neu != z:
                st["K"][i] = neu
                st.setdefault("K_innen", []).append(i)
                n += 1
    return n


def _mitte(zug):
    return (sum(p[0] for p in zug) / len(zug), sum(p[1] for p in zug) / len(zug))


def _partner(zug, kandidaten, umfang):
    """Linienzug aus kandidaten mit der nächsten Mitte (t umlaufend) oder None."""
    if not kandidaten:
        return None
    mx, mt = _mitte(zug)

    def ab_(k):
        kx, kt = _mitte(k)
        dt = abs(kt - mt) % umfang if umfang else abs(kt - mt)
        return math.hypot(kx - mx, min(dt, umfang - dt) if umfang else dt)
    return min(kandidaten, key=ab_)


def vergleich(st, ed, umfang):
    """Vergleich der Linien {Art: [[(x, t)]]} von STEP und Editor.

    Lage: jeder Stützpunkt der STEP-Kanten (auf der exakten Kante) gegen den Linienzug in 2D (fein abgetastet, kein
    Sehnenfehler); Konturen, die in 2D innen maßhaltig sind, mit der umgerechneten Kante (bezug_innen, 'bezug'
    innen). Zusatz: jeder Punkt der 2D-Linien gegen die
    STEP-Kanten (Sehnen der STEP-Fassung bis 0,02 mm eingeschlossen) – findet Linien, die es in der STEP nicht gibt.
    Länge: Summe der Linien je Art, bei Konturen die Kante des Bezugs.

    Ergebnis dict(lage_max, zusatz_max, laenge_step, laenge_2d, laenge_abw_proz, je_art {Art: dict(step, ed)},
    linien [dict(quelle, art, nr, lage, x, t, laenge, bezug)])."""
    alle_st = [z for a in ARTEN for z in st.get(a) or ()]
    alle_ed = [z for a in ARTEN for z in ed.get(a) or ()]
    linien = []

    def weitester(pk, andere):
        d = _abstaende(pk, andere, umfang)
        i = int(d.argmax()) if len(d) else 0
        return (float(d.max()) if len(d) else 0.0), pk[i] if pk else (0.0, 0.0)
    je_art = {a: dict(step=0.0, ed=round(sum(_laenge(z) for z in ed.get(a) or ()), 3)) for a in ARTEN}
    for art in ARTEN:
        for nr, z in enumerate(st.get(art) or ()):
            d, wo = weitester(z, alle_ed)
            lg = _laenge(z)
            bezug = "innen" if art == "K" and nr in (st.get("K_innen") or ()) else "außen"
            je_art[art]["step"] += lg
            linien.append(dict(quelle="STEP", art=art, nr=nr, lage=round(d, 4), x=round(wo[0], 1),
                               t=round(wo[1], 1), laenge=round(lg, 3), bezug=bezug))
    for art in ARTEN:
        for nr, z in enumerate(ed.get(art) or ()):
            d, wo = weitester(_dicht(z), alle_st)
            linien.append(dict(quelle="2D", art=art, nr=nr, lage=round(d, 4), x=round(wo[0], 1), t=round(wo[1], 1),
                               laenge=round(_laenge(z), 3), bezug=None))
    for w in je_art.values():
        w["step"] = round(w["step"], 3)
    ls, le = sum(v["step"] for v in je_art.values()), sum(v["ed"] for v in je_art.values())
    return dict(lage_max=round(max((li["lage"] for li in linien if li["quelle"] == "STEP"), default=0.0), 4),
                zusatz_max=round(max((li["lage"] for li in linien if li["quelle"] == "2D"), default=0.0), 4),
                laenge_step=round(ls, 3), laenge_2d=round(le, 3),
                laenge_abw_proz=round((le - ls) / ls * 100, 4) if ls > 1e-9 else 0.0, je_art=je_art, linien=linien)


def befunde(teil, v, grenze_lage=GRENZE_LAGE, grenze_laenge=GRENZE_LAENGE, grenze_zusatz=None):
    """Befunde [str] eines Vergleichs v über den Grenzen (Zusatz-Linien: GRENZE_ZUSATZ)."""
    grenze_zusatz = GRENZE_ZUSATZ if grenze_zusatz is None else grenze_zusatz
    out = []
    namen = dict(K="Kontur", EA="Ende A", EB="Ende B")
    for li in v["linien"]:
        if li["quelle"] == "STEP" and li["lage"] > grenze_lage:
            out.append(f"{teil}: {namen[li['art']]} {li['nr'] + 1}: 2D-Schnitt {li['lage']:.3f} mm neben der "
                       f"STEP-Kante (bei x {li['x']:.1f}, t {li['t']:.1f})")
        elif li["quelle"] == "2D" and li["lage"] > grenze_zusatz:
            out.append(f"{teil}: {namen[li['art']]} {li['nr'] + 1}: 2D-Linie ohne STEP-Kante, {li['lage']:.3f} mm "
                       f"(bei x {li['x']:.1f}, t {li['t']:.1f})")
    for art, w in v["je_art"].items():
        if w["step"] > 1e-9 and abs(w["ed"] - w["step"]) / w["step"] * 100 > grenze_laenge:
            out.append(f"{teil}: {namen[art]}: Länge 2D {w['ed']:.2f} mm statt STEP {w['step']:.2f} mm "
                       f"({(w['ed'] - w['step']) / w['step'] * 100:+.2f} %)")
    return out


# ---------------------------------------------------------------------- Abgleich einer Datei
def _uebernehmen(step_pfad):
    import step_messen
    from rohrlaser import step
    from rohrlaser.datenbank import Datenbank
    tmp = Path(tempfile.mkdtemp(prefix="sw2d_"))
    db = Datenbank(tmp / "rohrlaser.db")
    step_messen.main(["--ausgabe", str(tmp / "r.csv"), "--netze", str(tmp), str(step_pfad)])
    ms = step.lade_netze(step.lies_messwerte(tmp / "r.csv"), tmp)
    erg = step.uebernehmen(list(ms), [], db.kontext(), db.zeilen("gewinde"), None, "S235-10219", 1,
                           neue_profile=True)
    return ms, erg, db.kontext()


def abgleich(step_pfad, grenze_lage=GRENZE_LAGE, grenze_laenge=GRENZE_LAENGE, anpassen=None):
    """Schnittweg in 2D gegen die STEP für alle Rohre der Datei: dict(lage_max [mm], laenge_abw_proz [%, betragsmäßig
    größte], befunde [str], teile [dict(artikel, profil, lage_max, laenge_step, laenge_2d, laenge_abw_proz)],
    nicht_vergleichbar [str]). Ohne vergleichbares Rohr sind lage_max und laenge_abw_proz None.
    anpassen(artikel, eingaben) -> eingaben: Eingaben vor dem Vergleich ändern (z. B. ein gemessenes Ende als
    konstruiertes Gegenrohr eintragen)."""
    _pfade()
    from rohrlaser import abwicklung as ab
    from rohrlaser import netz_daten
    from rohrlaser import schneidweg as sw
    from rohrlaser import skizze as sk
    from rohrlaser import step_gegenprobe as gp
    ms, erg, kontext = _uebernehmen(step_pfad)
    nach_artikel = {}
    for m in ms:
        nach_artikel.setdefault(m.get("artikel"), []).append(m)
    profile = dict(kontext.profile)
    profile.update({q.get("profil_id"): q for q in erg.get("profile") or ()})      # beim Übernehmen neu angelegt
    teile, nicht, alle_befunde = [], [], []
    for p in erg["positionen"]:
        kand = nach_artikel.get(p.get("artikel")) or []
        m = kand[0] if len(kand) == 1 else None
        artikel = str(p.get("artikel") or "?")
        try:
            eingaben = json.loads(p.get("technik") or "{}")
        except ValueError:
            eingaben = {}
        if anpassen is not None:
            eingaben = anpassen(artikel, eingaben)
        profil = profile.get(p.get("profil_id"))
        if m is None or profil is None or profil.get("form") not in gp.FORMEN + gp.OFFEN \
                or not gp.vergleichbar(m, profil, eingaben):
            nicht.append(artikel)
            continue
        netz = netz_daten.entpacken(m["_netz"])
        qs = sk.Querschnitt(sw.mit_radius(profil, eingaben))
        mantel = ab.Mantel(qs)
        # Teillänge: die Position rechnet auf 0,1 mm gerundet; verglichen wird mit der gemessenen Länge, die Rundung
        # steht je Teil unter 'rundung_laenge' (versetzt nur Ende B, kein Befund der Abwicklung)
        laenge = float(p.get("laenge") or 0)
        laenge_mess = float(m.get("laenge") or laenge)
        aus = []
        ed = editor_linien(qs, mantel, gp.wie_konstruiert(eingaben), laenge_mess, aus)
        lage = None
        if profil.get("form") in gp.OFFEN:
            lage = lage_offen(netz, profil, eingaben, laenge_mess)
            if lage is None:
                nicht.append(artikel)
                continue
        st = step_linien(qs, mantel, netz, float(profil.get("wand") or 0), aus, lage)
        doppelt = gegenseite(qs, st, ed, mantel.umfang)
        innen = bezug_innen(qs, mantel, st, ed, eingaben)
        v = vergleich(st, ed, mantel.umfang)
        alle_befunde += befunde(artikel, v, grenze_lage, grenze_laenge)
        teile.append(dict(artikel=artikel, profil=profil.get("profil_id") or profil.get("form"), lage_max=v["lage_max"],
                          zusatz_max=v["zusatz_max"], rundung_laenge=round(laenge - laenge_mess, 4),
                          laenge_step=v["laenge_step"], laenge_2d=v["laenge_2d"],
                          laenge_abw_proz=v["laenge_abw_proz"], je_art=v["je_art"], ausgelassen=len(aus), innen_massgebend=innen,
                          gegenseite=doppelt))
    if not teile:
        return dict(lage_max=None, laenge_abw_proz=None, befunde=alle_befunde, teile=teile, nicht_vergleichbar=nicht)
    return dict(lage_max=max(t["lage_max"] for t in teile), zusatz_max=max(t["zusatz_max"] for t in teile),
                laenge_abw_proz=max((t["laenge_abw_proz"] for t in teile), key=abs),
                befunde=alle_befunde, teile=teile, nicht_vergleichbar=nicht)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__)
        return 2
    schlecht = 0
    for pfad in argv:
        e = abgleich(pfad)
        print(f"{Path(pfad).name}: Lage {e['lage_max']} mm, Länge {e['laenge_abw_proz']} %")
        for t in e["teile"]:
            print(f"  {t['artikel']} {t['profil']}: Lage {t['lage_max']:.3f} mm (Zusatz {t['zusatz_max']:.3f}), "
                  f"Länge 2D {t['laenge_2d']:.2f} / STEP {t['laenge_step']:.2f} mm ({t['laenge_abw_proz']:+.3f} %), "
                  f"Teillänge gerundet {t['rundung_laenge']:+.3f} mm")
        for b in e["befunde"]:
            print("  !", b)
        if e["nicht_vergleichbar"]:
            print("  nicht vergleichbar:", ", ".join(e["nicht_vergleichbar"]))
        schlecht += bool(e["befunde"])
    return 1 if schlecht else 0


if __name__ == "__main__":
    sys.exit(main())
