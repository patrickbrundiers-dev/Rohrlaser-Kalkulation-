"""Geometrieprüfung des Rahmen- und Gestellgenerators 2.0 (Phase 1), ohne Qt. Jeder Befund nennt Stufe, Text und das
betroffene Element bzw. den Knoten, damit der Editor dorthin springen kann:

  rot   Fehler, die Übernahme ins Angebot ist gesperrt
  gelb  Hinweis oder Annahme, die jemand prüfen soll

Geprüft wird vor jeder Rechnung die Struktur (Kennungen, Verweise, Länge 0, doppelte und überlappende Elemente,
verwaiste Knoten, Verbindungen) und nach der Rechnung das Ergebnis je Element (Länge, Gehrung zu kurz)."""
from . import konstruktion_geometrie as kg

ROT, GELB, GRUEN = "rot", "gelb", "gruen"
TOL_PUNKT = 0.01        # mm: Knoten gleich bzw. Punkt auf der Achse


def befund(stufe, text, element=None, knoten=None):
    return dict(stufe=stufe, text=text, element=element, knoten=knoten)


def status(befunde):
    """Gesamtstatus: rot, gelb oder gruen."""
    stufen = {b["stufe"] for b in befunde}
    return ROT if ROT in stufen else GELB if GELB in stufen else GRUEN


def _auf_strecke(p, a, b):
    """(Abstand von der Geraden a-b, Lage 0..1 längs a-b)."""
    ab = kg.sub(b, a)
    lg2 = kg.skalar(ab, ab)
    t = kg.skalar(kg.sub(p, a), ab) / lg2
    q = kg.add(a, kg.mal(ab, t))
    return kg.laenge(kg.sub(p, q)), t


def struktur(k, punkte, profile):
    """Befunde zur Struktur. punkte = {Knoten: (x, y, z)} (schon ausgewertet), profile = {profil_id: Profil}."""
    out = []
    if not k.get("elemente"):
        out.append(befund(ROT, "Noch keine Rohre: Vorlage laden oder Knoten und Rohre anlegen."))
    ids = [kn.get("id") for kn in k.get("knoten") or ()]
    for i in set(i for i in ids if ids.count(i) > 1):
        out.append(befund(ROT, f"Knoten {i} gibt es mehrmals.", knoten=i))
    eids = [e.get("id") for e in k.get("elemente") or ()]
    for i in set(i for i in eids if eids.count(i) > 1):
        out.append(befund(ROT, f"Element {i} gibt es mehrmals.", element=i))
    benutzt = set()
    paare = {}
    for e in k.get("elemente") or ():
        eid = e.get("id")
        for seite in ("von", "bis"):
            if e.get(seite) not in punkte:
                out.append(befund(ROT, f"Element {eid}: Knoten „{e.get(seite)}“ fehlt.", element=eid))
        if e.get("von") not in punkte or e.get("bis") not in punkte:
            continue
        benutzt.update((e["von"], e["bis"]))
        pid = e.get("profil_id") or k.get("profil_id")
        if pid not in profile:
            out.append(befund(ROT, f"Element {eid}: Profil „{pid or 'keins'}“ fehlt in den Stammdaten.", element=eid))
        elif (profile[pid] or {}).get("form") not in ("Quadratrohr", "Rechteckrohr", "Rundrohr"):
            out.append(befund(ROT, f"Element {eid}: {profile[pid].get('form')} geht noch nicht (Quadrat-, Rechteck- "
                                   "oder Rundrohr).", element=eid))
        a, b = punkte[e["von"]], punkte[e["bis"]]
        if kg.laenge(kg.sub(b, a)) <= TOL_PUNKT:
            out.append(befund(ROT, f"Element {eid} hat die Länge 0 (Anfang = Ende).", element=eid))
            continue
        paar = frozenset((e["von"], e["bis"]))
        if paar in paare:
            out.append(befund(ROT, f"Element {eid} liegt doppelt auf {paare[paar]} (gleiche Knoten).", element=eid))
        paare.setdefault(paar, eid)
    out += _ueberlappung(k, punkte)
    for kn in k.get("knoten") or ():
        if kn.get("id") not in benutzt:
            out.append(befund(GELB, f"Knoten {kn.get('id')} gehört zu keinem Element.", knoten=kn.get("id")))
    return out


def _ueberlappung(k, punkte):
    """Zwei Elemente auf derselben Geraden, die sich ein Stück teilen (mehr als ein Berührpunkt)."""
    out, els = [], []
    for e in k.get("elemente") or ():
        a, b = punkte.get(e.get("von")), punkte.get(e.get("bis"))
        if a and b and kg.laenge(kg.sub(b, a)) > TOL_PUNKT:
            els.append((e.get("id"), a, b))
    for i, (ia, a1, b1) in enumerate(els):
        for ib, a2, b2 in els[i + 1:]:
            d1, t1 = _auf_strecke(a2, a1, b1)
            d2, t2 = _auf_strecke(b2, a1, b1)
            if d1 > TOL_PUNKT or d2 > TOL_PUNKT:
                continue
            lo, hi = max(0.0, min(t1, t2)), min(1.0, max(t1, t2))
            if (hi - lo) * kg.laenge(kg.sub(b1, a1)) > TOL_PUNKT:
                out.append(befund(ROT, f"Element {ib} überlappt {ia} (gleiche Achse).", element=ib))
    return out


def verbindungen(k, punkte):
    """Befunde zu den Verbindungen (Verweise, Lage der Knoten) vor der Rechnung."""
    out = []
    els = {e.get("id"): e for e in k.get("elemente") or ()}
    for v in k.get("verbindungen") or ():
        kn, art = v.get("knoten"), v.get("art")
        if kn not in punkte:
            out.append(befund(ROT, f"Verbindung an Knoten „{kn}“: Knoten fehlt.", knoten=kn))
            continue
        namen = (v.get("elemente") or []) if art == "gehrung" else [v.get("durchlauf")] + list(v.get("anschluss") or [])
        for n in namen:
            if n not in els:
                out.append(befund(ROT, f"Verbindung an {kn}: Element „{n}“ fehlt.", knoten=kn))
        if any(n not in els for n in namen):
            continue
        if art == "gehrung":
            if len(namen) != 2:
                out.append(befund(ROT, f"Gehrung an {kn}: genau zwei Elemente nötig.", knoten=kn))
            for n in namen:
                if kn not in (els[n].get("von"), els[n].get("bis")):
                    out.append(befund(ROT, f"Gehrung an {kn}: Element {n} endet nicht dort.", knoten=kn, element=n))
        elif art == "stumpf":
            if not namen[1:]:
                out.append(befund(ROT, f"Stoß an {kn}: kein anschließendes Element.", knoten=kn))
            for n in namen[1:]:
                if kn not in (els[n].get("von"), els[n].get("bis")):
                    out.append(befund(ROT, f"Stoß an {kn}: Element {n} endet nicht dort.", knoten=kn, element=n))
            d = els[namen[0]]
            if kn not in (d.get("von"), d.get("bis")):
                a, b = punkte.get(d.get("von")), punkte.get(d.get("bis"))
                if a and b and kg.laenge(kg.sub(b, a)) > TOL_PUNKT:
                    ab, t = _auf_strecke(punkte[kn], a, b)
                    if ab > TOL_PUNKT or not 0 < t < 1:
                        out.append(befund(ROT, f"Stoß an {kn}: der Knoten liegt nicht auf dem durchlaufenden "
                                               f"Element {namen[0]}.", knoten=kn, element=namen[0]))
        else:
            out.append(befund(ROT, f"Verbindung an {kn}: Art „{art}“ unbekannt (gehrung, stumpf).", knoten=kn))
    return out


def knoten_ohne_verbindung(k):
    """Knoten, an denen mehrere Elemente enden, ohne dass eine Verbindung festgelegt ist (gelb)."""
    zahl = {}
    for e in k.get("elemente") or ():
        for s in ("von", "bis"):
            zahl.setdefault(e.get(s), []).append(e.get("id"))
    mit = {v.get("knoten") for v in k.get("verbindungen") or ()}
    return [befund(GELB, f"An Knoten {kn} treffen {', '.join(els)} ohne festgelegte Verbindung zusammen (Enden "
                         "gerade, nicht geprüft).", knoten=kn)
            for kn, els in zahl.items() if len(els) > 1 and kn not in mit]


STANGE = 6000.0         # mm: übliche Stangenlänge; längere Rohre gelb
TOL_KOLLISION = 0.05    # mm: so weit dürfen sich Rohre ohne Verbindung berühren


def fertigung(k, elemente, profile):
    """Fertigungsprüfung je Rohr nach der Rechnung: jedes Ende muss der Schneidweg-Rechner rechnen können (sonst rot),
    Rohre über einer Stange (6 m) und sehr kurze Rohre (kürzer als zweimal das Profil, Spannen prüfen) gelb."""
    from . import rechnen, schneidweg as sw
    out = []
    els = {e.get("id"): e for e in k.get("elemente") or ()}
    for eid, d in elemente.items():
        prof = profile[els[eid].get("profil_id") or k.get("profil_id")]
        try:
            r = sw.rechnen(d["eingaben"], prof, rechnen.kontur_regel(None, prof.get("wand")), laenge=d["laenge"])
        except (ValueError, ZeroDivisionError, TypeError, KeyError) as f:
            out.append(befund(ROT, f"Rohr {eid}: Schneidweg nicht rechenbar ({f}).", element=eid))
            continue
        for t in r.get("fehler") or ():
            out.append(befund(ROT, f"Rohr {eid}: {t}", element=eid))
        if d["laenge"] > STANGE:
            out.append(befund(GELB, f"Rohr {eid} ist {d['laenge']:g} mm lang (länger als eine {STANGE:g}-mm-Stange).",
                              element=eid))
        gross = max(float(prof.get("a") or 0), float(prof.get("b") or 0))
        if d["laenge"] < 2 * gross:
            out.append(befund(GELB, f"Rohr {eid} ist nur {d['laenge']:g} mm lang: Spannen in der Maschine prüfen.",
                              element=eid))
    return out


def kollision(k, elemente, profile):
    """Rohre, die sich durchdringen, ohne an einem Knoten verbunden zu sein. Eckige Rohre als Quader, um TOL_KOLLISION
    verkleinert (Berühren ist erlaubt): Durchdringung rot. Mit Rundrohr: sicher (die Kapseln innen, an den Enden um
    den Radius gekürzt, schneiden sich) rot, möglich (die umschreibenden Quader schneiden sich) gelb. Rohre mit
    gemeinsamem Knoten oder gemeinsamer Verbindung prüft die Fugenprüfung."""
    from . import skizze as sk
    els = {e.get("id"): e for e in k.get("elemente") or ()}
    verbunden = set()
    for v in k.get("verbindungen") or ():
        namen = list(v.get("elemente") or []) + list(v.get("anschluss") or []) + [v.get("durchlauf")]
        for a in namen:
            for b in namen:
                verbunden.add((a, b))
    info = []
    for eid, d in elemente.items():
        qs = sk.Querschnitt(profile[els[eid].get("profil_id") or k.get("profil_id")])
        o, z, x = d["lage"][0:3], d["lage"][3:6], d["lage"][6:9]
        y = kg.kreuz(z, x)
        lg = float(d["laenge"])
        bx, hy = (2 * qs.r, 2 * qs.r) if qs.r else (qs.B, qs.H)
        r_in = qs.r if qs.r else min(qs.B, qs.H) / 2
        info.append(dict(id=eid, o=o, z=z, ax=(x, y, z), halb=(bx / 2, hy / 2, lg / 2), m=kg.add(o, kg.mal(z, lg / 2)),
                         lg=lg, rund=bool(qs.r), r_in=r_in, knoten={els[eid].get("von"), els[eid].get("bis")}))
    out = []
    for i, a in enumerate(info):
        for b in info[i + 1:]:
            if a["knoten"] & b["knoten"] or (a["id"], b["id"]) in verbunden:
                continue
            klein = [tuple(max(h - TOL_KOLLISION, 0.0) for h in q["halb"]) for q in (a, b)]
            if not kg.quader_ueberlappen(a["m"], a["ax"], klein[0], b["m"], b["ax"], klein[1]):
                continue
            if not (a["rund"] or b["rund"]):
                sicher = True
            else:
                seg = []
                for q in (a, b):
                    kurz = min(q["r_in"], q["lg"] / 2)
                    seg.append((kg.add(q["o"], kg.mal(q["z"], kurz)), kg.add(q["o"], kg.mal(q["z"], q["lg"] - kurz))))
                ab = kg.abstand_strecken(seg[0][0], seg[0][1], seg[1][0], seg[1][1])
                sicher = ab < a["r_in"] + b["r_in"] - TOL_KOLLISION
            if sicher:
                out.append(befund(ROT, f"Rohre {a['id']} und {b['id']} durchdringen sich ohne Verbindung.",
                                  element=b["id"]))
            else:
                out.append(befund(GELB, f"Rohre {a['id']} und {b['id']} kommen sich sehr nah: Kollision prüfen.",
                                  element=b["id"]))
    return out
