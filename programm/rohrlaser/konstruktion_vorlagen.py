"""Vorlagen des Rahmen- und Gestellgenerators 2.0 (Phase 1): Konstruktionen (konstruktion.py) aus wenigen Maßen.

Phase 1 bildet die vorhandenen Generatoren auf den neuen Kern ab, ohne sie zu ändern:
  aus_rahmen   Rechteckrahmen und Quader wie rahmen.bauen (Gehrung, Knickrahmen, stumpf, gesteckt); der Kern liefert
               dasselbe Ergebnis wie rahmen.bauen (Test test_konstruktion_kern.py vergleicht bitgleich).
  aus_rohrzug  Rohrzug aus Punkten wie rohrzug.bauen (Gehrungen an den Knicken).
Dazu die Demonstrationsfälle des Auftrags als Daten (demo), soweit der Kern ihre Verbindungen schon rechnet.
Die Vorlagenbibliothek mit Parametern (Trapez, n-Eck, Tisch, Portal …) baut Phase 2/5 hier aus."""
from . import konstruktion as ko, rahmen, rohrzug


def _knoten(k, i, p):
    k["knoten"].append(dict(id=i, x=round(p[0], 6), y=round(p[1], 6), z=round(p[2], 6)))


def _knoten_bei(k, i, p, tol=1e-6):
    """Vorhandener Knoten an derselben Stelle oder ein neuer; Ergebnis: Kennung."""
    for kn in k["knoten"]:
        if max(abs(kn[a] - p[j]) for j, a in enumerate("xyz")) <= tol:
            return kn["id"]
    _knoten(k, i, p)
    return i


def _oben(z, aussen, rund, hochkant, ecken):
    """Bezugsrichtung (Y des Profils), die dieselbe Lage ergibt wie rahmen.achsen_rohr."""
    x = rahmen.achsen_rohr(z, aussen, rund, hochkant, ecken)
    return [float(c) for c in rahmen._kreuz(z, x)]


def aus_rahmen(profil_id, profil, form, b, h, t=None, ecken=rahmen.GEHRUNG, hochkant=False, werkstoff_id=None):
    """Konstruktion eines Rechteckrahmens bzw. Quaders mit denselben Rohren, Lagen und Stößen wie rahmen.bauen.
    ValueError wie rahmen.bauen bei unmöglichen Eingaben (dieselben Prüfungen)."""
    rahmen.bauen(profil, form, b, h, t, ecken, hochkant)          # gleiche Fehlermeldungen wie bisher
    d, tief, rund = rahmen.masse(profil, hochkant)
    b, h, t = float(b), float(h), float(t or 0)
    k = ko.neu(profil_id, werkstoff_id, hoch="z")
    k["nachkomma"] = 1                  # rahmen.bauen rundet die Längen auf 0,1 mm
    k["stecken"], k["knick"] = ecken == rahmen.STECKEN, ecken == rahmen.KNICK
    k["vorlage"] = dict(name="rahmen", werte=dict(form=form, b=b, h=h, t=t, ecken=ecken, hochkant=bool(hochkant)))
    nr = [0]

    def element(name, von, bis, z, aussen, stecker=False):
        if stecker:
            aussen = tuple(abs(c) for c in aussen)
        nr[0] += 1
        eid = f"E{nr[0]}"
        k["elemente"].append(dict(id=eid, von=von, bis=bis, name=name, oben=_oben(z, aussen, rund, hochkant, ecken)))
        return eid

    def rahmen_ebene(yc, kennung):
        p = {n: f"{kennung}{n}" for n in ("UL", "UR", "OL", "OR")}
        x0, x1 = d / 2, b - d / 2
        _knoten(k, p["UL"], (x0, yc, d / 2))
        _knoten(k, p["UR"], (x1, yc, d / 2))
        _knoten(k, p["OL"], (x0, yc, h - d / 2))
        _knoten(k, p["OR"], (x1, yc, h - d / 2))
        # Quader mit schmalerer Tiefe (Rechteckrohr hochkant): die Querrohre sitzen weiter außen als die Senkrechten,
        # die Waagrechten reichen dann von Querrohr zu Querrohr (Knoten außen), die Senkrechten stoßen als T an
        r0 = min(d, tief) / 2 if form == rahmen.QUADER else d / 2
        for n, (x, zc) in (("UA", (r0, d / 2)), ("UB", (b - r0, d / 2)), ("OA", (r0, h - d / 2)),
                           ("OB", (b - r0, h - d / 2))):
            p[n] = _knoten_bei(k, f"{kennung}{n}", (x, yc, zc))
        e = {}
        e["unten"] = element("Rahmen waagrecht", p["UA"], p["UB"], (1, 0, 0), (0, 0, -1))
        e["oben"] = element("Rahmen waagrecht", p["OA"], p["OB"], (1, 0, 0), (0, 0, 1))
        st = ecken not in (rahmen.GEHRUNG, rahmen.KNICK)
        e["links"] = element("Rahmen senkrecht", p["UL"], p["OL"], (0, 0, 1), (-1, 0, 0), stecker=st)
        e["rechts"] = element("Rahmen senkrecht", p["UR"], p["OR"], (0, 0, 1), (1, 0, 0), stecker=st)
        if st:
            for ecke, w, s in (("UL", "unten", "links"), ("OL", "oben", "links"), ("UR", "unten", "rechts"),
                               ("OR", "oben", "rechts")):
                k["verbindungen"].append(dict(knoten=p[ecke], art="stumpf", durchlauf=e[w], anschluss=[e[s]]))
        else:
            for ecke, w, s in (("UL", "unten", "links"), ("UR", "unten", "rechts"), ("OL", "oben", "links"),
                               ("OR", "oben", "rechts")):
                k["verbindungen"].append(dict(knoten=p[ecke], art="gehrung", elemente=[e[w], e[s]]))
        return e, p
    if form == rahmen.RAHMEN:
        rahmen_ebene(0.0, "")
        return k
    v, pv = rahmen_ebene(tief / 2, "V")
    hi, ph = rahmen_ebene(t - tief / 2, "H")
    for unten in (True, False):
        for x in (tief / 2, b - tief / 2):
            zc = d / 2 if unten else h - d / 2
            a_ = _knoten_bei(k, f"Q{len(k['knoten'])}A", (x, tief / 2, zc))
            b_ = _knoten_bei(k, f"Q{len(k['knoten'])}B", (x, t - tief / 2, zc))
            q = element("Querrohr", a_, b_, (0, 1, 0), (0, 0, -1 if unten else 1), stecker=True)
            k["verbindungen"].append(dict(knoten=a_, art="stumpf", durchlauf=v["unten" if unten else "oben"],
                                          anschluss=[q]))
            k["verbindungen"].append(dict(knoten=b_, art="stumpf", durchlauf=hi["unten" if unten else "oben"],
                                          anschluss=[q]))
    _mehrfach_zusammenfassen(k)
    return k


def aus_rohrzug(profil_id, profil, punkte, hochkant=False, werkstoff_id=None):
    """Konstruktion eines Rohrzugs: je Punkt ein Knoten, je Strecke ein Element, an jedem Knick eine Gehrung. Lage der
    Profile wie rohrzug.bauen (Außenseite der Ecke). ValueError wie rohrzug.bauen."""
    erg = rohrzug.bauen(profil, punkte, hochkant)         # gleiche Prüfungen und Meldungen
    p, zu = erg["punkte"], erg["geschlossen"]
    k = ko.neu(profil_id, werkstoff_id, hoch="z")
    k["vorlage"] = dict(name="rohrzug", werte=dict(punkte=[list(q) for q in punkte], hochkant=bool(hochkant)))
    for i, q in enumerate(p):
        _knoten(k, f"P{i + 1}", q)
    lagen = {}
    for t in erg["teile"]:
        for nr, lage in zip(t["koerper"], t["lagen"]):
            lagen[nr] = lage
    n_seg = len(p) if zu else len(p) - 1
    for i in range(n_seg):
        von, bis = f"P{i + 1}", f"P{(i + 1) % len(p) + 1}"
        lage = lagen[i + 1]
        z = lage[3:6]
        richtung = rahmen._skalar(z, rohrzug._norm(rohrzug._sub(p[(i + 1) % len(p)], p[i])))
        x = lage[6:9] if richtung > 0 else [-c for c in lage[6:9]]   # gewendet eingebaute Teile
        y = rahmen._kreuz(rohrzug._norm(rohrzug._sub(p[(i + 1) % len(p)], p[i])), x)
        k["elemente"].append(dict(id=f"E{i + 1}", von=von, bis=bis, name=f"{rohrzug.NAME} Rohr", oben=list(y)))
    knicke = range(len(p)) if zu else range(1, len(p) - 1)
    for j in knicke:
        k["verbindungen"].append(dict(knoten=f"P{j + 1}", art="gehrung",
                                      elemente=[f"E{(j - 1) % n_seg + 1}", f"E{j % n_seg + 1}"]))
    return k


# ---------------------------------------------------------------- Demonstrationsfälle (Auftrag Abschnitt 14)
def demo_rechteck(profil_id, b=1200.0, h=800.0):
    """Fall 1: Rechteckrahmen 1200 × 800 außen mit Gehrung (Knoten auf der Mittellinie, Profil 40 mm angenommen
    nur für die Lage der Knoten; die Rohrlänge rechnet der Kern)."""
    k = ko.neu(profil_id)
    k["parameter"] = dict(B=b, H=h, D=40.0)
    for i, (x, z) in enumerate((("D/2", "D/2"), ("B-D/2", "D/2"), ("B-D/2", "H-D/2"), ("D/2", "H-D/2")), 1):
        k["knoten"].append(dict(id=f"K{i}", x=x, y=z, z=0))
    for i in range(4):
        k["elemente"].append(dict(id=f"E{i + 1}", von=f"K{i + 1}", bis=f"K{(i + 1) % 4 + 1}", name="Rahmen",
                                  gruppe="Rahmen"))
    for i in range(4):
        k["verbindungen"].append(dict(knoten=f"K{i + 1}", art="gehrung", elemente=[f"E{(i - 1) % 4 + 1}",
                                                                                   f"E{i + 1}"]))
    return k


def demo_trapez(profil_id, unten=1200.0, oben=800.0, hoehe=900.0):
    """Fall 2: Trapezrahmen (Mittellinie unten 1200, oben 800, Höhe 900) mit Gehrungen an allen Ecken."""
    k = ko.neu(profil_id)
    k["parameter"] = dict(U=unten, O=oben, H=hoehe)
    for i, (x, z) in enumerate(((0, 0), ("U", 0), ("U/2+O/2", "H"), ("U/2-O/2", "H")), 1):
        k["knoten"].append(dict(id=f"K{i}", x=x, y=z, z=0))
    for i in range(4):
        k["elemente"].append(dict(id=f"E{i + 1}", von=f"K{i + 1}", bis=f"K{(i + 1) % 4 + 1}", name="Trapez"))
    for i in range(4):
        k["verbindungen"].append(dict(knoten=f"K{i + 1}", art="gehrung", elemente=[f"E{(i - 1) % 4 + 1}",
                                                                                   f"E{i + 1}"]))
    return k


def demo_untergestell(profil_id, b=1200.0, t=800.0, h_vorne=900.0, h_hinten=1400.0, d=40.0):
    """Fall 5 (Teil, Phase 1): Untergestell mit vier Pfosten, unterem Riegelkranz und je einem Kopfriegel vorne und
    hinten; vorne niedriger als hinten. Die Pfosten laufen durch und reichen bündig über die Kopfriegel, die Riegel
    stoßen rechtwinklig an. Schräge Kopf- und Diagonalstreben brauchen schräge Stöße (Phase 3)."""
    k = ko.neu(profil_id)
    k["parameter"] = dict(B=b, T=t, HV=h_vorne, HH=h_hinten, D=d)
    ecken = (("VL", "D/2", "D/2"), ("VR", "B-D/2", "D/2"), ("HL", "D/2", "T-D/2"), ("HR", "B-D/2", "T-D/2"))
    for n, x, y in ecken:
        hoch = "HV" if n[0] == "V" else "HH"
        k["knoten"].append(dict(id=f"{n}0", x=x, y=0, z=y))
        k["knoten"].append(dict(id=f"{n}1", x=x, y="D*2", z=y))
        k["knoten"].append(dict(id=f"{n}2", x=x, y=f"{hoch}-D/2", z=y))
        k["elemente"].append(dict(id=f"P{n}", von=f"{n}0", bis=f"{n}2", name="Pfosten", gruppe="Pfosten"))
    riegel = (("RV", "VL1", "VR1"), ("RH", "HL1", "HR1"), ("RL", "VL1", "HL1"), ("RR", "VR1", "HR1"),
              ("KV", "VL2", "VR2"), ("KH", "HL2", "HR2"))
    for rid, a, b_ in riegel:
        k["elemente"].append(dict(id=rid, von=a, bis=b_, name="Riegel", gruppe="Riegel"))
    for rid, a, b_ in riegel:
        for kn in (a, b_):
            k["verbindungen"].append(dict(knoten=kn, art="stumpf", durchlauf=f"P{kn[:2]}", anschluss=[rid]))
    _mehrfach_zusammenfassen(k)
    return k


def _mehrfach_zusammenfassen(k):
    """Mehrere Stöße an einem Knoten mit demselben durchlaufenden Element zu einer Verbindung zusammenfassen."""
    neu, idx = [], {}
    for v in k["verbindungen"]:
        if v["art"] == "stumpf":
            key = (v["knoten"], v["durchlauf"])
            if key in idx:
                neu[idx[key]]["anschluss"] += v["anschluss"]
                continue
            idx[key] = len(neu)
        neu.append(dict(v, anschluss=list(v.get("anschluss") or ())) if v["art"] == "stumpf" else v)
    k["verbindungen"] = neu
