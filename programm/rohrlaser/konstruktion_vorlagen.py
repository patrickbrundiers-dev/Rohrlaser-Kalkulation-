"""Vorlagen des Rahmen- und Gestellgenerators 2.0 (Phase 1): Konstruktionen (konstruktion.py) aus wenigen Maßen.

Phase 1 bildet die vorhandenen Generatoren auf den neuen Kern ab, ohne sie zu ändern:
  aus_rahmen   Rechteckrahmen und Quader wie rahmen.bauen (Gehrung, Knickrahmen, stumpf, gesteckt); der Kern liefert
               dasselbe Ergebnis wie rahmen.bauen (Test test_konstruktion_kern.py vergleicht bitgleich).
  aus_rohrzug  Rohrzug aus Punkten wie rohrzug.bauen (Gehrungen an den Knicken).
Dazu die Demonstrationsfälle des Auftrags als Daten (demo), soweit der Kern ihre Verbindungen schon rechnet.
Die Vorlagenbibliothek mit Parametern (Trapez, n-Eck, Tisch, Portal …) baut Phase 2/5 hier aus."""
import copy
import json

from . import konstruktion as ko, rahmen, rohrzug
from . import konstruktion_geometrie as kg
from . import konstruktion_pruefung as kp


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


# ---------------------------------------------------------------- Phase 5: weitere Vorlagen (Auftrag Abschnitt 5/14)
def _el(k, eid, von, bis, name, gruppe=None, **mehr):
    k["elemente"].append(dict(id=eid, von=von, bis=bis, name=name, gruppe=gruppe or name, **mehr))


def _kn(k, kid, x, y, z=0):
    k["knoten"].append(dict(id=kid, x=x, y=y, z=z))


def demo_a_gestell(profil_id, b=1200.0, h=1500.0, q=700.0, d=40.0, mittelsteg=True):
    """Fall 3: A-Gestell aus zwei schrägen Seiten (Fußpunkte B auseinander, Spitze in Höhe H), Querträger in Höhe Q
    als schräger T-Stoß an beiden Seiten. Mit Mittelsteg: senkrechter Steg vom Querträger bis über die Spitze, die
    Seiten stoßen oben schräg an ihn (Überstand D, damit die Seiten ganz anliegen); ohne: Gehrung an der Spitze."""
    from . import konstruktion_verbindung as kvb
    k = ko.neu(profil_id)
    k["parameter"] = dict(B=b, H=h, Q=q, D=d)
    _kn(k, "FL", 0, 0)
    _kn(k, "FR", "B", 0)
    _kn(k, "S", "B/2", "H")
    _kn(k, "QL", "B/2*Q/H", "Q")
    _kn(k, "QR", "B-B/2*Q/H", "Q")
    _el(k, "SL", "FL", "S", "Seite", "Pfosten")
    _el(k, "SR", "FR", "S", "Seite", "Pfosten")
    _el(k, "QT", "QL", "QR", "Querträger", "Riegel")
    if mittelsteg:
        _kn(k, "M", "B/2", "Q")
        _el(k, "MS", "M", "S", "Mittelsteg", "Strebe", ueberstand_bis="D")
        k["verbindungen"].append(dict(knoten="S", art="stumpf", durchlauf="MS", anschluss=["SL", "SR"]))
    k["verbindungen"] = kvb.vorschlagen(k)
    return k


def demo_portal(profil_id, b=2000.0, h=1800.0, e=400.0, d=40.0):
    """Fall 4: Portalrahmen aus zwei Pfosten und oberem Querträger (Gehrung an den oberen Ecken), dazu zwei
    Diagonalstreben (Kopfbänder) je E vom Eck an Pfosten und Querträger als schräge T-Stöße."""
    from . import konstruktion_verbindung as kvb
    k = ko.neu(profil_id)
    k["parameter"] = dict(B=b, H=h, E=e, D=d)
    for kid, x, y in (("FL", "D/2", 0), ("OL", "D/2", "H-D/2"), ("OR", "B-D/2", "H-D/2"), ("FR", "B-D/2", 0),
                      ("DL1", "D/2", "H-D/2-E"), ("DL2", "D/2+E", "H-D/2"), ("DR1", "B-D/2", "H-D/2-E"),
                      ("DR2", "B-D/2-E", "H-D/2")):
        _kn(k, kid, x, y)
    _el(k, "PL", "FL", "OL", "Pfosten")
    _el(k, "QT", "OL", "OR", "Querträger", "Pfosten")
    _el(k, "PR", "OR", "FR", "Pfosten")
    _el(k, "DL", "DL1", "DL2", "Diagonale", "Strebe")
    _el(k, "DR", "DR1", "DR2", "Diagonale", "Strebe")
    k["verbindungen"] = kvb.vorschlagen(k)
    return k


def demo_untergestell_schraeg(profil_id, b=1200.0, t=800.0, h_vorne=900.0, h_hinten=1400.0, d=40.0, a=150.0):
    """Fall 5 vollständig: Untergestell (vorne niedriger als hinten) mit Diagonalstreben in der Rückwand und in
    beiden Seiten; die Seitenstreben liegen in den Tiefenebenen und steigen nach hinten. Alle Streben enden als
    schräge T-Stöße A über dem Riegelkranz bzw. A unter dem Kopfriegel an den Pfosten."""
    from . import konstruktion_verbindung as kvb
    k = demo_untergestell(profil_id, b, t, h_vorne, h_hinten, d)
    k["parameter"]["A"] = a
    for kid, x, y, z in (("DHL", "D/2", "D*2+A", "T-D/2"), ("DHR", "B-D/2", "HH-D/2-A", "T-D/2"),
                         ("DSL1", "D/2", "D*2+A", "D/2"), ("DSL2", "D/2", "HH-D/2-A", "T-D/2"),
                         ("DSR1", "B-D/2", "D*2+A", "D/2"), ("DSR2", "B-D/2", "HH-D/2-A", "T-D/2")):
        _kn(k, kid, x, y, z)
    # Knoten der Seitenstreben hinten liegen auf denselben Pfosten wie die Rückwand-Strebe: eigene Höhen
    for kn in k["knoten"]:
        if kn["id"] == "DSL2":
            kn["y"] = "HH-D/2-A*2"
        if kn["id"] == "DSR2":
            kn["y"] = "HH-D/2-A*2"
    _el(k, "DH", "DHL", "DHR", "Diagonale", "Strebe")
    _el(k, "DSL", "DSL1", "DSL2", "Diagonale", "Strebe")
    _el(k, "DSR", "DSR1", "DSR2", "Diagonale", "Strebe")
    k["verbindungen"] = kvb.vorschlagen(k)
    return k


def demo_raeumlich(profil_id, b=1400.0, t=900.0, h=1200.0, s=200.0, h1=300.0, d=40.0):
    """Fall 6: räumliches Gestell auf drei Ebenen: vorne und hinten je ein Bock mit schrägen Beinen (oben um S
    eingezogen), unten (Höhe H1) und oben Querriegel in X, Tiefenriegel in Z auf beiden Ebenen und eine Diagonale in
    der oberen Ebene (X-Z). Achsrichtungen: X, Z, die schrägen Beine (X-Y) und die Diagonale (X-Z)."""
    from . import konstruktion_verbindung as kvb
    k = ko.neu(profil_id)
    k["parameter"] = dict(B=b, T=t, H=h, S=s, H1=h1, D=d)
    for seite, z in (("V", "D/2"), ("H", "T-D/2")):
        _kn(k, f"{seite}FL", "D/2", 0, z)
        _kn(k, f"{seite}FR", "B-D/2", 0, z)
        _kn(k, f"{seite}OL", "D/2+S", "H-D/2", z)
        _kn(k, f"{seite}OR", "B-D/2-S", "H-D/2", z)
        _kn(k, f"{seite}UL", "D/2+S*H1/(H-D/2)", "H1", z)
        _kn(k, f"{seite}UR", "B-D/2-S*H1/(H-D/2)", "H1", z)
        _el(k, f"{seite}BL", f"{seite}FL", f"{seite}OL", "Bein", "Pfosten")
        _el(k, f"{seite}BR", f"{seite}FR", f"{seite}OR", "Bein", "Pfosten")
        _el(k, f"{seite}QO", f"{seite}OL", f"{seite}OR", "Querriegel oben", "Pfosten", ueberstand_von="D",
            ueberstand_bis="D")
        _el(k, f"{seite}QU", f"{seite}UL", f"{seite}UR", "Querriegel unten", "Riegel")
        for bein, kn in ((f"{seite}BL", f"{seite}OL"), (f"{seite}BR", f"{seite}OR")):
            k["verbindungen"].append(dict(knoten=kn, art="stumpf", durchlauf=f"{seite}QO", anschluss=[bein]))
    _kn(k, "TOL", "D/2+S+D*2", "H-D/2", "D/2")
    _kn(k, "TOL2", "D/2+S+D*2", "H-D/2", "T-D/2")
    _kn(k, "TOR", "B-D/2-S-D*2", "H-D/2", "D/2")
    _kn(k, "TOR2", "B-D/2-S-D*2", "H-D/2", "T-D/2")
    _kn(k, "TUL", "B/2", "H1", "D/2")
    _kn(k, "TUL2", "B/2", "H1", "T-D/2")
    _el(k, "ZOL", "TOL", "TOL2", "Tiefenriegel", "Riegel")
    _el(k, "ZOR", "TOR", "TOR2", "Tiefenriegel", "Riegel")
    _el(k, "ZU", "TUL", "TUL2", "Tiefenriegel unten", "Riegel")
    _kn(k, "DG1", "D/2+S+D*2", "H-D/2", "T/2")
    _kn(k, "DG2", "B-D/2-S-D*2", "H-D/2", "T-D/2-D*3")
    _el(k, "DG", "DG1", "DG2", "Diagonale", "Strebe")
    k["verbindungen"] = kvb.vorschlagen(k)
    return k


def demo_frei(profil_id, d=40.0):
    """Fall 7: frei gesetzte Punkte ohne Vorlage: ein unregelmäßiges Fünfeck mit Gehrungen und einer schrägen Strebe
    quer durch (T-Stöße an zwei Seiten)."""
    from . import konstruktion_verbindung as kvb
    k = ko.neu(profil_id)
    k["parameter"] = dict(D=d)
    for kid, x, y in (("P1", 0, 0), ("P2", 1100, 0), ("P3", 1300, 600), ("P4", 600, 1000), ("P5", -100, 700)):
        _kn(k, kid, x, y)
    for i in range(5):
        _el(k, f"E{i + 1}", f"P{i + 1}", f"P{(i + 1) % 5 + 1}", "Rahmen")
    _kn(k, "S1", 550, 0)
    _kn(k, "S2", 950, 800)
    _el(k, "ST", "S1", "S2", "Strebe")
    k["verbindungen"] = kvb.vorschlagen(k)
    return k


def demo_px5(profil_id, b=725.0, h=700.0, ue=60.0, d=40.0, bohrung=12.0, rand=20.0, st=41.0, a1=470.0, a2=520.0):
    """Beispiel Patrick 11.12.2026 (PX5 Ecke oben, Rundrohr 40 × 3): Rahmen B × H außen; das obere Rohr reicht
    rechts um UE über das rechte Rohr hinaus (785 gesamt), das linke Rohr unten um UE unter das untere (760 gesamt).
    Dort laufen die verlängerten Rohre durch und die anderen stoßen an (Sattel); die anderen beiden Ecken sind
    Gehrungen. In beiden Überständen je eine Bohrung Ø 12 einseitig RAND vom Rohrende, Bohrachse quer zur
    Rahmenebene (+Z). Dazu zwei kurze Rohrstutzen mit Bohrung (Patrick 11.12.: „das sind Rohre“): rechts quer am
    rechten Rohr A1 unter der oberen Bohrung, unten senkrecht am unteren Rohr A2 neben der linken Bohrung, beide ST
    über die Außenkante des Rahmens, Bohrung RAND vom freien Ende. Die gespiegelte Ausführung (links) entsteht mit
    „Spiegeln“ (konstruktion.spiegeln)."""
    k = ko.neu(profil_id)
    k["parameter"] = dict(B=b, H=h, UE=ue, D=d, R=rand, BO=bohrung, ST=st, A1=a1, A2=a2)
    k["parameter_text"] = dict(UE="Überstand oben rechts und links unten", A1="Stutzen rechts unter der oberen Bohrung",
                               A2="Stutzen unten neben der linken Bohrung")
    k["vorlage"] = dict(name="px5")
    for i, (x, y) in enumerate((("D/2", "D/2"), ("B-D/2", "D/2"), ("B-D/2", "H-D/2"), ("D/2", "H-D/2")), 1):
        _kn(k, f"K{i}", x, y)
    loch = dict(d=float(bohrung), x=float(rand), anzahl=1, richtung=[0.0, 0.0, 1.0])
    _el(k, "UN", "K1", "K2", "Rahmen unten", "Riegel")
    _el(k, "RE", "K2", "K3", "Rahmen rechts", "Pfosten")
    _el(k, "OB", "K3", "K4", "Rahmen oben", "Riegel", ueberstand_von="UE", bohrungen=[dict(loch, ab="von")])
    _el(k, "LI", "K4", "K1", "Rahmen links", "Pfosten", ueberstand_bis="UE", bohrungen=[dict(loch, ab="bis")])
    _kn(k, "S1", "B-D/2", "H-D/2-A1")
    _kn(k, "S1E", "B+ST", "H-D/2-A1")
    _kn(k, "S2", "D/2+A2", "D/2")
    _kn(k, "S2E", "D/2+A2", "-ST")
    _el(k, "SR", "S1", "S1E", "Stutzen rechts", "Stutzen", bohrungen=[dict(loch, ab="bis")])
    _el(k, "SU", "S2", "S2E", "Stutzen unten", "Stutzen", bohrungen=[dict(loch, ab="bis")])
    k["verbindungen"] = [dict(knoten="K1", art="stumpf", durchlauf="LI", anschluss=["UN"]),
                         dict(knoten="K2", art="gehrung", elemente=["UN", "RE"]),
                         dict(knoten="K3", art="stumpf", durchlauf="OB", anschluss=["RE"]),
                         dict(knoten="K4", art="gehrung", elemente=["OB", "LI"]),
                         dict(knoten="S1", art="stumpf", durchlauf="RE", anschluss=["SR"]),
                         dict(knoten="S2", art="stumpf", durchlauf="UN", anschluss=["SU"])]
    return k


def demo_quader(profil_id, l=1200.0, b=800.0, h=600.0, d=40.0, t=None):
    """Quader (ersetzt den Quader des alten Rahmen-Assistenten): je ein Rahmen vorne und hinten (Länge L in X, Höhe H
    in Y), dazu vier Querrohre in Z (Breite B außen). Wie beim Rahmen-Assistenten laufen die waagrechten Rahmenrohre
    durch (Länge L), Senkrechte und Querrohre stoßen gerade an (an einer Ecke gibt es keine Gehrung mit drei Rohren).
    D = Profilmaß in der Rahmenebene; Rechteckrohr mit anderem Maß T quer zur Ebene: die Querrohre sitzen dann bündig
    außen um T/2 von der Seite (wie beim Rahmen-Assistenten); die Waagrechten reichen bis zum äußeren der beiden
    Knoten, das andere Rohr stößt als T an."""
    k = ko.neu(profil_id)
    rechteck = t is not None and abs(float(t) - float(d)) > 1e-9
    k["parameter"] = dict(L=l, B=b, H=h, D=d)
    k["parameter_text"] = dict(L="Länge außen", B="Breite (Tiefe) außen", H="Höhe außen")
    tief = "D"
    if rechteck:
        k["parameter"]["T"] = t
        k["parameter_text"]["T"] = "Profilmaß quer zum Rahmen (Rechteckrohr)"
        tief = "T"
    ecken = (("UL", "D/2", "D/2"), ("UR", "L-D/2", "D/2"), ("OR", "L-D/2", "H-D/2"), ("OL", "D/2", "H-D/2"))
    quer = {"UL": f"{tief}/2", "UR": f"L-{tief}/2", "OR": f"L-{tief}/2", "OL": f"{tief}/2"}
    for e, z in (("V", f"{tief}/2"), ("H", f"B-{tief}/2")):
        for n, x, y in ecken:
            _kn(k, e + n, x, y, z)
            if rechteck:
                _kn(k, e + "Q" + n, quer[n], y, z)
        aussen = e + ("Q" if rechteck and float(t) < float(d) else "")    # Waagrechte bis zum äußeren Knoten
        _el(k, e + "U", aussen + "UL", aussen + "UR", "Rahmen waagrecht", oben=[0, 1, 0])
        _el(k, e + "O", aussen + "OL", aussen + "OR", "Rahmen waagrecht", oben=[0, 1, 0])
        _el(k, e + "L", e + "UL", e + "OL", "Rahmen senkrecht", oben=[1, 0, 0])
        _el(k, e + "R", e + "UR", e + "OR", "Rahmen senkrecht", oben=[1, 0, 0])
    for n in ("UL", "UR", "OR", "OL"):
        q = "Q" if rechteck else ""
        _el(k, "Q" + n, "V" + q + n, "H" + q + n, "Querrohr", oben=[0, 1, 0])
    for e in ("V", "H"):
        for n in ("UL", "UR", "OR", "OL"):
            if rechteck:
                k["verbindungen"].append(dict(knoten=e + n, art="stumpf", durchlauf=e + n[0], anschluss=[e + n[1]]))
                k["verbindungen"].append(dict(knoten=e + "Q" + n, art="stumpf", durchlauf=e + n[0],
                                              anschluss=["Q" + n]))
            else:
                k["verbindungen"].append(dict(knoten=e + n, art="stumpf", durchlauf=e + n[0],
                                              anschluss=[e + n[1], "Q" + n]))
    return k


def demo_kasten(profil_id, l=1400.0, b=900.0, h=800.0, a=250.0, d=40.0):
    """Kastengestell (Beispiel Patrick 11.12.2026): vier Pfosten über die volle Höhe H, je ein Riegelkranz unten, in
    Höhe A über dem unteren (Achse zu Achse, gleich Unterkante zu Unterkante) und oben. Länge L in X, Breite B in Z.
    Die Pfosten laufen durch, alle Riegel stoßen gerade an (bei Rundrohr treffen sich zwei Riegel an einer Ecke:
    das meldet die Fugenprüfung rot, dann Riegel in der Höhe versetzen)."""
    from . import konstruktion_verbindung as kvb
    k = ko.neu(profil_id)
    k["parameter"] = dict(L=l, B=b, H=h, A=a, D=d)
    k["parameter_text"] = dict(A="Abstand mittlere Ebene über der unteren")
    for n, x, z in (("VL", "D/2", "D/2"), ("VR", "L-D/2", "D/2"), ("HL", "D/2", "B-D/2"), ("HR", "L-D/2", "B-D/2")):
        _kn(k, n + "0", x, "D/2", z)
        _kn(k, n + "1", x, "D/2+A", z)
        _kn(k, n + "2", x, "H-D/2", z)
        _el(k, "P" + n, n + "0", n + "2", "Pfosten")
    for e, ebene in (("0", "unten"), ("1", "Mitte"), ("2", "oben")):
        for a_, b_, art in (("VL", "VR", "Längsriegel"), ("HL", "HR", "Längsriegel"), ("VL", "HL", "Querriegel"),
                            ("VR", "HR", "Querriegel")):
            _el(k, f"{a_}{b_}{e}", a_ + e, b_ + e, f"{art} {ebene}", art)
    k["verbindungen"] = kvb.vorschlagen(k)
    return k


def demo_triangel(profil_id, l=2000.0, b=1200.0, h=1800.0, q=400.0, d=40.0):
    """Triangel-Rohrrahmen (Beispiel Patrick 11.12.2026, für Planen/Schilder): an beiden Enden ein A-Bock aus zwei
    Beinen (Fußbreite B in Z, Höhe H), dazwischen oben ein durchlaufendes Oberrohr (Länge L, bündig mit den äußeren
    Beinen) und in Achshöhe Q ein Unterrohr. Die beiden Beine eines Bocks liegen nebeneinander (um D versetzt in X), damit sie
    sich unter dem Oberrohr nicht durchdringen; jede Querstrebe verbindet die beiden Beine, das Unterrohr stößt auf
    ihre Mitte. Für Rundrohr gedacht; Fußplatten sind Blechteile und gehören nicht zum Generator."""
    from . import konstruktion_verbindung as kvb
    k = ko.neu(profil_id)
    k["parameter"] = dict(L=l, B=b, H=h, Q=q, D=d)
    k["parameter_text"] = dict(L="Länge Oberrohr", B="Fußbreite eines Bocks", H="Höhe bis Oberkante",
                               Q="Höhe Querstrebe und Unterrohr (Mitte)")
    for s, x1, x2, xm in (("L", "D/2", "D*3/2", "D"), ("R", "L-D/2", "L-D*3/2", "L-D")):
        _kn(k, s + "F1", x1, 0, 0)
        _kn(k, s + "F2", x2, 0, "B")
        _kn(k, s + "S1", x1, "H-D/2", "B/2")
        _kn(k, s + "S2", x2, "H-D/2", "B/2")
        _kn(k, s + "Q1", x1, "Q", "B/2*Q/(H-D/2)")
        _kn(k, s + "Q2", x2, "Q", "B-B/2*Q/(H-D/2)")
        _kn(k, s + "M", xm, "Q", "B/2")
        _el(k, s + "B1", s + "F1", s + "S1", "Bein")
        _el(k, s + "B2", s + "F2", s + "S2", "Bein")
        _el(k, s + "QT", s + "Q1", s + "Q2", "Querstrebe", "Strebe")
    _el(k, "OB", "LS1", "RS1", "Oberrohr", "Längsrohr")
    _el(k, "UN", "LM", "RM", "Unterrohr", "Längsrohr")
    k["verbindungen"] = kvb.vorschlagen(k)
    return k


# ---------------------------------------------------------------- Phase 5: vorhandene Rohre als Konstruktion
def _linien_schnitt(p1, d1, p2, d2):
    """Nächste Punkte zweier Geraden (Punkt, Einheitsrichtung): (t1, t2, Abstand) oder None bei parallelen."""
    w = kg.sub(p1, p2)
    b = kg.skalar(d1, d2)
    nenner = 1.0 - b * b
    if nenner < 1e-9:
        return None
    dd, e = kg.skalar(d1, w), kg.skalar(d2, w)
    t1 = (b * e - dd) / nenner
    t2 = (e - b * dd) / nenner
    q1, q2 = kg.add(p1, kg.mal(d1, t1)), kg.add(p2, kg.mal(d2, t2))
    return t1, t2, kg.laenge(kg.sub(q1, q2))


def aus_koerpern(rohre, profile, profil_id=None, werkstoff_id=None, tol=0.01):
    """Vorhandene gerade Rohre eines Satzes (Rahmen-Assistent, Bauteil aus Text, Rohrzug) als Konstruktion zum
    Weiterbearbeiten. rohre = [dict(name, profil_id, werkstoff_id, laenge, eingaben, lagen)] (je Lage ein Körper).
    Knoten: wo die Achse eines Rohrs nahe seinem Ende eine andere Achse schneidet, sonst das Rohrende. Verbindungen:
    zwei Enden mit Gehrung = Gehrung, sonst Stoß (durch läuft das Rohr, das den Knoten innen hat oder am weitesten
    übersteht). Profillage über „oben“ wie im Original, Konturen bleiben. Danach wird nachgerechnet: jedes Rohr muss
    mit Länge, Lage und Enden genau herauskommen, sonst (None, Grund) – nichts wird stillschweigend verändert.
    Ergebnis (Konstruktion, None) oder (None, Grund)."""
    from . import konstruktion_verbindung as kvb
    from . import skizze as sk
    koerper = []
    for r in rohre:
        for lage in r.get("lagen") or ():
            o, z, x = tuple(lage[0:3]), kg.norm(tuple(lage[3:6])), tuple(lage[6:9])
            koerper.append(dict(r, o=o, z=z, x=x, y=kg.kreuz(z, x), b=kg.add(o, kg.mal(z, float(r["laenge"])))))
    if not koerper:
        return None, "keine Rohre mit Einbaulage"
    k = ko.neu(profil_id or koerper[0]["profil_id"], werkstoff_id or koerper[0].get("werkstoff_id"), hoch="z")
    knoten = []

    def knoten_bei(p):
        for kid, q in knoten:
            if kg.laenge(kg.sub(p, q)) <= tol:
                return kid
        kid = f"K{len(knoten) + 1}"
        knoten.append((kid, p))
        return kid
    enden = []      # (Element, Ende, Knoten-ID)
    for i, c in enumerate(koerper):
        prof = profile.get(c["profil_id"]) or {}
        qs = sk.Querschnitt(prof)
        reich = 2.0 * max(qs.B or 0.0, qs.H or 0.0, 2 * (qs.r or 0.0))
        for ende, p, d in (("a", c["o"], c["z"]), ("b", c["b"], kg.mal(c["z"], -1.0))):
            best = None
            for j, g in enumerate(koerper):
                if j == i:
                    continue
                s = _linien_schnitt(p, d, g["o"], g["z"])
                if s is None or s[2] > tol or not (-reich <= s[0] <= reich):
                    continue
                if not (-reich <= s[1] <= float(g["laenge"]) + reich):
                    continue
                if best is None or abs(s[0]) < abs(best[0]):
                    best = s
            q = kg.add(p, kg.mal(d, best[0])) if best else p
            enden.append((i, ende, knoten_bei(tuple(round(v, 6) for v in q))))
    for kid, q in knoten:
        k["knoten"].append(dict(id=kid, x=round(q[0], 6), y=round(q[1], 6), z=round(q[2], 6)))
    von_bis = {}
    for i, ende, kid in enden:
        von_bis.setdefault(i, {})[ende] = kid
    for i, c in enumerate(koerper):
        if von_bis[i]["a"] == von_bis[i]["b"]:
            return None, f"Rohr {c.get('name')} ist zu kurz für einen eigenen Knoten"
        e = dict(id=f"E{i + 1}", von=von_bis[i]["a"], bis=von_bis[i]["b"], name=c.get("name") or "Rohr",
                 oben=[round(v, 9) for v in c["y"]])
        if c["profil_id"] != k["profil_id"]:
            e["profil_id"] = c["profil_id"]
        if c.get("werkstoff_id") and c["werkstoff_id"] != k["werkstoff_id"]:
            e["werkstoff_id"] = c["werkstoff_id"]
        if (c["eingaben"] or {}).get("konturen"):
            e["konturen"] = copy.deepcopy(c["eingaben"]["konturen"])
        k["elemente"].append(e)
    pkt = {kid: q for kid, q in knoten}
    for kid, q in knoten:
        hier = [(i, ende) for i, ende, kk in enden if kk == kid]
        durch = [j for j, e in enumerate(k["elemente"]) if all(j != i for i, _ in hier)
                 and kvb._innen(q, pkt[e["von"]], pkt[e["bis"]])]
        if not hier:
            continue
        gehrung = [(i, s) for i, s in hier if (koerper[i]["eingaben"].get(s) or {}).get("winkel")]
        if not durch and len(hier) == 2 and len(gehrung) == 2:
            k["verbindungen"].append(dict(knoten=kid, art="gehrung", elemente=[f"E{i + 1}" for i, _ in hier]))
            continue
        if durch:
            d_el = durch[0]
            anschluss = [i for i, _ in hier]
        else:
            if len(hier) < 2:
                continue
            ueber = {i: kg.laenge(kg.sub(koerper[i]["o"] if s == "a" else koerper[i]["b"], q)) for i, s in hier}
            d_el = max(ueber, key=ueber.get)
            anschluss = [i for i, _ in hier if i != d_el]
        k["verbindungen"].append(dict(knoten=kid, art="stumpf", durchlauf=f"E{d_el + 1}",
                                      anschluss=[f"E{i + 1}" for i in anschluss]))
    _mehrfach_zusammenfassen(k)
    # nachrechnen: jedes Rohr genau wie vorher
    r = ko.berechnen(k, profile)
    if r["erg"] is None:
        return None, "; ".join(b["text"] for b in r["befunde"] if b["stufe"] == kp.ROT) or "nicht berechenbar"
    for i, c in enumerate(koerper):
        d = r["elemente"].get(f"E{i + 1}")
        lage_alt = kg.lage_zahlen(c["o"], c["z"], c["x"])
        if d is None or abs(d["laenge"] - float(c["laenge"])) > tol or any(
                abs(a - b) > 1e-3 for a, b in zip(d["lage"], lage_alt)) or \
                json.dumps(_eingaben_norm(d["eingaben"]), sort_keys=True) != \
                json.dumps(_eingaben_norm(c["eingaben"]), sort_keys=True):
            return None, (f"Rohr {c.get('name')} käme anders heraus ({d['laenge'] if d else '–'} statt "
                          f"{c['laenge']} mm bzw. andere Enden/Lage)")
    return k, None


def _eingaben_norm(e):
    """Eingaben zum Vergleich: Enden und Konturen; Richtung 360° = 0° (gleiche Lage, nur anders geschrieben)."""
    def ende(x):
        x = dict(x or {})
        if "richtung" in x:
            x["richtung"] = round(float(x["richtung"]) % 360.0, 6)
        return x
    return dict(a=ende((e or {}).get("a")), b=ende((e or {}).get("b")),
                konturen=copy.deepcopy((e or {}).get("konturen") or []))
