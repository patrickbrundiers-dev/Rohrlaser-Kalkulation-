"""Einfache Bedienung des Rahmen- und Gestellgenerators (Patrick 11.12.2026: „für jemanden, der sich nicht auskennt
und sofort versteht, was er machen muss“). Ohne Qt.

- anhaengen: Rohr an einen Knoten anhängen mit Richtung und Länge statt Koordinaten („725 nach rechts“). Die Länge
  zählt wahlweise außen (Ecke bis Ecke, wie auf der Zeichnung), Mitte zu Mitte oder ab Rohrkante (Stutzen). Trifft das
  neue Ende einen vorhandenen Knoten, wird er verwendet (Rahmen schließt sich). Verbindungen an beiden Enden werden
  nach den üblichen Regeln vorgeschlagen.
- naechster_schritt: ein Satz, was als Nächstes zu tun ist, abhängig vom Stand (leer, offene Knoten, rot, grün).
- parameter_text: Klartext für Parameter (Breite außen statt B) aus der Konstruktion oder einer Grundliste.
- eigene Vorlagen (Patrick 11.12.2026 „Eigene Vorlagen erstellen?“): in der Einstellung konstruktion_vorlagen
  {Name: {konstruktion, geaendert, kuerzel} bzw. {geloescht, geaendert}}; sie geht wie die gelernten Einstellungen
  über den gemeinsamen Ordner (lernen.EINSTELLUNGEN_GETEILT, je Name gemischt, Löschen als Eintrag)."""
import copy
import datetime
import math

from . import konstruktion as ko
from . import konstruktion_geometrie as kg
from . import konstruktion_pruefung as kp
from . import konstruktion_verbindung as kvb

RICHTUNG = {"rechts": (1.0, 0.0, 0.0), "links": (-1.0, 0.0, 0.0), "hoch": (0.0, 1.0, 0.0), "runter": (0.0, -1.0, 0.0),
            "nach hinten": (0.0, 0.0, 1.0), "nach vorne": (0.0, 0.0, -1.0)}
MASS = ("außen (Ecke bis Ecke)", "Mitte zu Mitte", "ab Rohrkante (Stutzen)")
TOL = 0.05
GRUND_TEXT = {"B": "Breite außen", "H": "Höhe außen", "D": "Rohrmaß (vom Profil)", "L": "Länge außen",
              "T": "Tiefe außen", "A": "Abstand", "Q": "Höhe Querträger", "UE": "Überstand", "R": "Bohrung vom Rohrende",
              "BO": "Bohrung Ø", "ST": "Stutzen über Außenkante", "HV": "Höhe vorne", "HH": "Höhe hinten",
              "E": "Eckabstand Diagonale", "S": "Einzug oben", "H1": "Höhe untere Ebene"}


def parameter_text(k, name):
    return ((k.get("parameter_text") or {}).get(name) or GRUND_TEXT.get(name) or "")


def richtung_schraeg(winkel, ebene="xy"):
    """Richtung in einer Ebene unter einem Winkel (Grad) zur ersten Achse: xy = von rechts nach oben gedreht,
    xz = von rechts nach hinten."""
    a = math.radians(float(winkel))
    if ebene == "xz":
        return (math.cos(a), 0.0, math.sin(a))
    return (math.cos(a), math.sin(a), 0.0)


def _rund(v):
    w = round(v, 3)
    return 0.0 if w == 0 else w


def anhaengen(k, profile, von=None, richtung="rechts", laenge=1000.0, mass=MASS[0], name="Rohr"):
    """Neue Konstruktion mit einem angehängten Rohr; Ergebnis (k, neuer Endknoten) oder (None, Grund).
    von = Knoten-ID oder None (erstes Rohr: Anfang so, dass die Außenecke im Nullpunkt liegt)."""
    if laenge is None or float(laenge) <= 0:
        return None, "Bitte eine Länge größer 0 eingeben."
    k = copy.deepcopy(k)
    pid = k.get("profil_id")
    prof = profile.get(pid) or {}
    d = float(prof.get("a") or 40.0)
    pkt, _ = ko.punkte(k)
    r = RICHTUNG.get(richtung, richtung) if isinstance(richtung, str) else richtung
    if isinstance(r, str):
        return None, f"Unbekannte Richtung: {richtung}"
    r = kg.norm(tuple(float(c) for c in r))
    ids = [q["id"] for q in k.get("knoten") or ()]
    if von is None:
        if pkt:
            return None, "Erst eine Ecke (Knoten) wählen, an die das Rohr kommt."
        von = "K1"
        k.setdefault("knoten", []).append(dict(id=von, x="D/2", y="D/2", z=0))
        k.setdefault("parameter", {}).setdefault("D", d)
        ids.append(von)
        pkt, _ = ko.punkte(k)
    if von not in pkt:
        return None, f"Knoten {von} gibt es nicht."
    stufe = {MASS[0]: -d, MASS[1]: 0.0, MASS[2]: d / 2}.get(mass, 0.0)
    achse = float(laenge) + stufe
    if achse <= TOL:
        return None, f"Außenmaß {laenge:g} mm ist kleiner als das Rohrmaß {d:g} mm."
    p0 = pkt[von]
    p1 = tuple(p0[i] + r[i] * achse for i in range(3))
    bis = next((kid for kid, p in pkt.items() if kid != von and kg.laenge(kg.sub(p, p1)) < TOL), None)
    if bis is None:
        bis = _neue_id("K", ids)
        k["knoten"].append(dict(id=bis, x=_rund(p1[0]), y=_rund(p1[1]), z=_rund(p1[2])))
    eid = _neue_id("E", [e["id"] for e in k.get("elemente") or ()])
    k.setdefault("elemente", []).append(dict(id=eid, von=von, bis=bis, name=name, gruppe=name))
    k["verbindungen"] = kvb.vorschlagen(k, nur_knoten={von, bis})
    return k, bis


def punkt_auf_rohr(k, profile, eid, abstand, ab="von"):
    """Knoten auf ein Rohr setzen, Abstand von der Außenkante am gewählten Ende (wie auf der Zeichnung gemessen) bis
    zur Mitte des neuen Punkts. Ergebnis (k, Knoten) oder (None, Grund). Das Rohr bleibt ein Stück."""
    k = copy.deepcopy(k)
    e = next((x for x in k.get("elemente") or () if x["id"] == eid), None)
    if e is None:
        return None, f"Rohr {eid} gibt es nicht."
    pkt, _ = ko.punkte(k)
    pid = e.get("profil_id") or k.get("profil_id")
    d = float((profile.get(pid) or {}).get("a") or 40.0)
    a, b = (pkt[e["von"]], pkt[e["bis"]]) if ab == "von" else (pkt[e["bis"]], pkt[e["von"]])
    lg = kg.laenge(kg.sub(b, a))
    t = float(abstand) - d / 2
    if not TOL < t < lg - TOL:
        return None, f"Der Punkt liegt nicht auf dem Rohr (Abstand {d:g} bis {lg + d / 2:g} mm möglich)."
    r = kg.norm(kg.sub(b, a))
    p = tuple(_rund(a[i] + r[i] * t) for i in range(3))
    kid = _neue_id("K", [q["id"] for q in k.get("knoten") or ()])
    k["knoten"].append(dict(id=kid, x=p[0], y=p[1], z=p[2]))
    return k, kid


def _neue_id(praefix, vorhanden):
    vorhanden = set(vorhanden)
    i = 1
    while f"{praefix}{i}" in vorhanden:
        i += 1
    return f"{praefix}{i}"


def naechster_schritt(k, rechnung, auswahl=()):
    """Ein Satz für die Hinweiszeile."""
    kn = k.get("knoten") or []
    els = k.get("elemente") or []
    ks = [x for a, x in auswahl if a == "k"]
    es = [x for a, x in auswahl if a == "e"]
    if not kn:
        return ("Vorlage wählen (Bild mit Maßen) – oder mit „Rohr anhängen …“ das erste Rohr setzen, z. B. 1000 nach "
                "rechts.")
    benutzt = {e.get("von") for e in els} | {e.get("bis") for e in els}
    frei = [q["id"] for q in kn if q["id"] not in benutzt]
    if frei:
        return (f"Knoten {', '.join(frei[:4])} hat noch kein Rohr: zwei Knoten mit Strg wählen und „Rohr +“, oder "
                "einen wählen und „Rohr anhängen …“.")
    st = (rechnung or {}).get("status")
    befunde = (rechnung or {}).get("befunde") or []
    if st == kp.ROT:
        ohne = [b for b in befunde if "ohne Verbindung" in b.get("text", "")]
        if ohne:
            return "Rohre stecken ineinander: „Verbindungen vorschlagen“ drücken."
        return "Rot: den roten Befund unten anklicken – er zeigt das Rohr und sagt, was zu tun ist."
    if len(ks) == 1 and not es:
        return "Ecke gewählt: „Rohr anhängen …“ setzt das nächste Rohr mit Richtung und Länge."
    if len(es) == 1:
        return ("Rohr gewählt: Rechtsklick für Teilen, Knoten verteilen (für Streben) oder Bohrung; Überstand im "
                "Reiter Rohre.")
    if st == kp.GELB:
        return "Gelb: geht, bitte Hinweise unten lesen. Dann Name und Sätze eintragen und OK."
    return "Fertig gerechnet: Maße im Reiter Parameter ändern oder Name und Sätze eintragen und OK drücken."


EIGENE = "konstruktion_vorlagen"


def _eigene_roh(db):
    w = db.einstellung(EIGENE)
    return w if isinstance(w, dict) else {}


def eigene_lesen(db):
    """{Name: Konstruktion} der eigenen Vorlagen, nach Namen sortiert (gelöschte nicht)."""
    if db is None:
        return {}
    out = {}
    for name, e in sorted(_eigene_roh(db).items(), key=lambda x: x[0].lower()):
        if isinstance(e, dict) and not e.get("geloescht") and isinstance(e.get("konstruktion"), dict):
            out[name] = copy.deepcopy(e["konstruktion"])
    return out


def eigene_speichern(db, name, k, kuerzel=""):
    """Konstruktion als eigene Vorlage (ohne Werkstoff, Sätze bleiben außen vor); gleicher Name ersetzt."""
    name = (name or "").strip()
    if not name:
        raise ValueError("Bitte einen Namen eingeben.")
    alle = dict(_eigene_roh(db))
    v = copy.deepcopy(k)
    v.pop("werkstoff_id", None)
    alle[name] = dict(konstruktion=v, geaendert=datetime.datetime.now().isoformat(timespec="seconds"),
                      kuerzel=kuerzel or "")
    db.einstellung_setzen(EIGENE, alle)
    return name


def eigene_loeschen(db, name):
    alle = dict(_eigene_roh(db))
    if name in alle:
        alle[name] = dict(geloescht=True, geaendert=datetime.datetime.now().isoformat(timespec="seconds"))
        db.einstellung_setzen(EIGENE, alle)
