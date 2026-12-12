"""Verbindungen des Rahmen- und Gestellgenerators 2.0 vorschlagen (ohne Qt). Grundstock aus Phase 2, damit im Editor
ein Gestell ohne Handarbeit an jedem Knoten eine Verbindung bekommt; Phase 3 baut die Regeln aus (schräge Stöße,
Kreuzstoß, Steckverbindung).

Regeln je Knoten, an dem noch keine Verbindung festgelegt ist:
  1. Läuft ein Element durch den Knoten (Knoten liegt innen auf seiner Achse), ist es das durchlaufende; alle hier
     endenden Elemente stoßen stumpf an (T-Stoß).
  2. Enden genau zwei Elemente mit gleichem Profil, gleicher Drehung und gleicher Gruppe, die einen Knick bilden:
     Gehrung.
  3. Sonst (drei und mehr Enden, verschiedene Profile): stumpf. Durch läuft das Element mit dem höchsten Rang:
     Gruppe Pfosten vor Riegel vor Strebe vor anderen, dann das längste, dann das erste.
Auf einer Geraden endende Elemente (kein Knick) bekommen keine Verbindung; das meldet die Prüfung gelb."""
from . import konstruktion as ko
from . import konstruktion_geometrie as kg
from . import konstruktion_pruefung as kp

RANG = ("pfosten", "riegel", "strebe")


def rang(e, laenge):
    """Sortierschlüssel: kleiner = läuft eher durch."""
    g = str(e.get("gruppe") or e.get("name") or "").lower()
    stufe = next((i for i, r in enumerate(RANG) if g.startswith(r)), len(RANG))
    return (stufe, -round(laenge, 3))


def vorschlagen(k, nur_knoten=None, art=None):
    """Neue Liste der Verbindungen: vorhandene bleiben, Knoten ohne Verbindung bekommen eine nach den Regeln.
    nur_knoten: nur diese Knoten betrachten (sonst alle); art = "stumpf" erzwingt einen Stoß statt der Gehrung."""
    pkt, _ = ko.punkte(k)
    els = [e for e in k.get("elemente") or () if e.get("von") in pkt and e.get("bis") in pkt]
    lg = {e["id"]: kg.laenge(kg.sub(pkt[e["bis"]], pkt[e["von"]])) for e in els}
    out = [dict(v) for v in k.get("verbindungen") or ()]
    belegt = {v.get("knoten") for v in out}
    for kn in k.get("knoten") or ():
        kid = kn.get("id")
        if kid in belegt or kid not in pkt or (nur_knoten is not None and kid not in nur_knoten):
            continue
        enden = [e for e in els if kid in (e["von"], e["bis"])]
        durch = [e for e in els if kid not in (e["von"], e["bis"]) and lg[e["id"]] > kp.TOL_PUNKT
                 and _innen(pkt[kid], pkt[e["von"]], pkt[e["bis"]])]
        v = _regel(k, kid, pkt, enden, durch, lg, art)
        if v:
            out.append(v)
    return out


def _innen(p, a, b):
    ab, t = kp._auf_strecke(p, a, b)
    return ab <= kp.TOL_PUNKT and 0 < t < 1


def _richtung_weg(e, kid, pkt):
    a, b = pkt[e["von"]], pkt[e["bis"]]
    return kg.norm(kg.sub(b, a) if e["von"] == kid else kg.sub(a, b))


def art_setzen(k, kid, art):
    """Verbindungen mit neuer Art am Knoten kid (gehrung, stumpf oder None = keine Verbindung)."""
    rest = dict(k, verbindungen=[v for v in k.get("verbindungen") or () if v.get("knoten") != kid])
    if not art:
        return rest["verbindungen"]
    return vorschlagen(rest, nur_knoten={kid}, art=art)


def _regel(k, kid, pkt, enden, durch, lg, art=None):
    if durch:
        if not enden:
            return None
        d = min(durch, key=lambda e: rang(e, lg[e["id"]]))
        return dict(knoten=kid, art="stumpf", durchlauf=d["id"], anschluss=[e["id"] for e in enden])
    if len(enden) < 2:
        return None
    if len(enden) == 2:
        e1, e2 = enden
        knick = 180.0 - kg.winkel(_richtung_weg(e1, kid, pkt), _richtung_weg(e2, kid, pkt))
        if knick < 0.05:
            return None
        gleich = ((e1.get("profil_id") or k.get("profil_id")) == (e2.get("profil_id") or k.get("profil_id"))
                  and float(e1.get("drehung") or 0) == float(e2.get("drehung") or 0)
                  and (e1.get("gruppe") or "") == (e2.get("gruppe") or ""))
        if art == "gehrung" or (gleich and knick <= ko.MAX_KNICK and art != "stumpf"):
            return dict(knoten=kid, art="gehrung", elemente=[e1["id"], e2["id"]])
    d = min(enden, key=lambda e: (not _steht_ueber(e, kid), rang(e, lg[e["id"]])))
    return dict(knoten=kid, art="stumpf", durchlauf=d["id"], anschluss=[e["id"] for e in enden if e is not d])


def _steht_ueber(e, kid):
    """Hat das Rohr an diesem Knoten einen Überstand? Dann läuft es durch (ein anstoßendes Ende kann nicht
    überstehen)."""
    feld = "ueberstand_von" if e.get("von") == kid else "ueberstand_bis"
    return e.get(feld) not in (None, "", 0, 0.0, "0")
