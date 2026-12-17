"""Packplan: die Packung einer Sendung als gespeichertes Ergebnis, das der Anwender besitzt (Auftrag A-2026-003,
Konzept K-2026-003, Freigabe Patrick 03.12.2026). Ohne Qt, reproduzierbar.

Bisher (Packkern 3.0) war jede Änderung von Hand ein Rezept aus Packstück- und Lagennummern („Lage 3 von Packstück 2
verschieben“), das bei jedem Öffnen neu abgespielt wurde; nach Mengen- oder Datenänderungen entfielen Schritte still.
Der Packplan speichert stattdessen **was in welchem Packstück liegt** (Mengen je Position), auf welchem Ladungsträger,
mit Bündeln, Sicherung und Werten von Hand. Wie die Teile im Packstück liegen, rechnet der Packkern für genau diesen
Inhalt und diesen Ladungsträger (Geometrie ist abgeleitet).

Datenmodell (JSON in angebote.fracht_sendung['packplan'], keine Schemaänderung):
  fassung, status (vorschlag | bearbeitet | bestaetigt), basis {ware, einst, lht} (Prüfsummen beim Speichern),
  packstuecke [{id 'P1' (stabil), lht_id, inhalt [{pos_id, stueck}], buendel [{id, pos_id, stueck, umreifung}],
                sicherung [{art, anzahl, preis_je, kg_je}], hand {aussen [l, b, h] | None, brutto | None},
                sonderladung, bemerkung}],
  naechste (Zähler für neue IDs), protokoll [{zeit, wer, aktion, text}]

Harte Regeln (P-04, prüfen()):
  1. je Position: Summe in allen Packstücken + offen = Angebotsstückzahl (offen = Rest, nie negativ)
  2. keine negative oder unbekannte Position, kein Packstück ohne Ladungsträger
  3. Bündel nur aus dem Inhalt des Packstücks
Grenzen (Höhe, Gewicht, Länge, Breite, ein Grundwerkstoff je Packstück) gelten je Packstück; eine Aktion, die sie neu
verletzt, wird abgelehnt – außer das Packstück ist ausdrücklich Sonderladung (mit Bemerkung).
Jede Aktion arbeitet auf einer Kopie und wird nur übernommen, wenn die Prüfung besteht (atomar).
"""
import copy
import datetime
import hashlib
import json
import threading

from . import paletten
from .stammdaten import zahl_als_text
from .zahlen import float_oder_0 as _n
from .zahlen import ist_zahl as _zahl

FASSUNG = 1
VORSCHLAG, BEARBEITET, BESTAETIGT = "vorschlag", "bearbeitet", "bestaetigt"
STATUS_TEXT = {VORSCHLAG: "Vorschlag (automatisch)", BEARBEITET: "von Hand bearbeitet",
               BESTAETIGT: "bestätigt (gesperrt)"}
PROTOKOLL_MAX = 200
EPS = 1e-6


class PlanFehler(ValueError):
    """Aktion abgelehnt; der Text nennt den Grund für den Anwender."""


def _mm(x):
    return zahl_als_text(round(_n(x)), 0)


def _jetzt():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _summe(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


# ------------------------------------------------------------------ Ware
def ware_stuecke(positionen, werte):
    """Packstück-Positionen der Ware (paletten.packstuecke): {pos_id: dict}. Einzelteile einer Schweißbaugruppe
    reisen in der Baugruppe und haben keinen eigenen Eintrag."""
    return {str(s.get("id")): s for s in paletten.packstuecke(positionen, werte)}


def soll(positionen, werte):
    """{pos_id: Angebotsstückzahl} der Packstück-Positionen."""
    return {k: s["stueck"] for k, s in ware_stuecke(positionen, werte).items()}


def basis(positionen, werte, einst=None, lht_zeilen=None, _ws=None):
    """Prüfsummen der Eingaben: ware (Stück, Maße, Gewicht, Werkstoff je Position), einst (palette_*), lht.
    _ws: schon berechnete ware_stuecke (C-2026-004 P5, spart die zweite Ermittlung je Aktion)."""
    ws = ware_stuecke(positionen, werte) if _ws is None else _ws
    w = [(k, s["stueck"], s.get("masse"), round(s["gewicht"], 6) if s.get("gewicht") is not None else None,
          s.get("werkstoff"), s.get("rund"), s.get("profil")) for k, s in sorted(ws.items())]
    e = {k: v for k, v in sorted((einst or {}).items()) if str(k).startswith("palette_") and k != "palette_hand"}
    return dict(ware=_summe(json.dumps(w, default=str)), einst=_summe(json.dumps(e, default=str)),
                lht=_summe(json.dumps(lht_zeilen or [], sort_keys=True, default=str)))


def ware_text(positionen, werte):
    """{pos_id: 'Pos. 10'} für Meldungen."""
    return {k: f"Pos. {s.get('pos') or '?'}" for k, s in ware_stuecke(positionen, werte).items()}


# ------------------------------------------------------------------ Grundform
def leer():
    return dict(fassung=FASSUNG, status=VORSCHLAG, basis={}, packstuecke=[], naechste=1, protokoll=[])


def lesen(x):
    """Packplan aus gespeicherten Daten (dict oder JSON) oder None."""
    if isinstance(x, str):
        try:
            x = json.loads(x)
        except ValueError:
            return None
    if not isinstance(x, dict) or not isinstance(x.get("packstuecke"), list):
        return None
    p = leer()
    p.update({k: copy.deepcopy(v) for k, v in x.items() if k in p})
    for ps in p["packstuecke"]:
        ps.setdefault("inhalt", [])
        ps.setdefault("buendel", [])
        ps.setdefault("sicherung", [])
        ps.setdefault("hand", {})
        ps.setdefault("sonderladung", False)
        ps.setdefault("bemerkung", "")
    if p["status"] not in STATUS_TEXT:
        p["status"] = BEARBEITET
    return p


def _neue_id(plan):
    n = int(plan.get("naechste") or 1)
    ids = {ps["id"] for ps in plan["packstuecke"]}
    while f"P{n}" in ids:
        n += 1
    plan["naechste"] = n + 1
    return f"P{n}"


def packstueck(plan, pid):
    for ps in plan["packstuecke"]:
        if ps["id"] == pid:
            return ps
    raise PlanFehler(f"Packstück {pid} gibt es nicht (mehr)")


def nummer(plan, pid):
    """Anzeige-Nummer (1 …) eines Packstücks."""
    for i, ps in enumerate(plan["packstuecke"], start=1):
        if ps["id"] == pid:
            return i
    return None


def menge(ps, pos_id):
    return sum(int(x["stueck"]) for x in ps["inhalt"] if str(x["pos_id"]) == str(pos_id))


def gepackt(plan):
    """{pos_id: Stück in allen Packstücken}."""
    out = {}
    for ps in plan["packstuecke"]:
        for x in ps["inhalt"]:
            out[str(x["pos_id"])] = out.get(str(x["pos_id"]), 0) + int(x["stueck"])
    return out


def bilanz(plan, soll_):
    """[(pos_id, soll, gepackt, offen)] je Position (offen < 0 = mehr gepackt als bestellt)."""
    g = gepackt(plan)
    ids = list(soll_) + [k for k in g if k not in soll_]
    return [(k, soll_.get(k, 0), g.get(k, 0), soll_.get(k, 0) - g.get(k, 0)) for k in ids]


def offen(plan, soll_):
    """{pos_id: offene Stück > 0}."""
    return {k: o for k, _, _, o in bilanz(plan, soll_) if o > 0}


def _inhalt_setzen(ps, pos_id, n):
    pos_id = str(pos_id)
    rest = [x for x in ps["inhalt"] if str(x["pos_id"]) != pos_id]
    if n > 0:
        # Reihenfolge stabil: an der alten Stelle bzw. hinten
        alt = [i for i, x in enumerate(ps["inhalt"]) if str(x["pos_id"]) == pos_id]
        rest.insert(alt[0] if alt else len(rest), dict(pos_id=pos_id, stueck=int(n)))
    ps["inhalt"] = rest
    # Bündel dieser Position höchstens so groß wie der Inhalt
    b_sum = 0
    for b in [b for b in ps["buendel"] if str(b["pos_id"]) == pos_id]:
        if b_sum + int(b["stueck"]) > n:
            ps["buendel"].remove(b)
        else:
            b_sum += int(b["stueck"])


# ------------------------------------------------------------------ Packstück rechnen (Packkern mit festem Inhalt)
_MERKER = {}
_MERKER_MAX = 512
_sperre = threading.Lock()


def _einst_fest(einst):
    """Einstellungen für ein Packstück mit festem Inhalt: ohne Rezept von Hand, Positionen dürfen sich mischen."""
    e = {k: v for k, v in (einst or {}).items() if k != "palette_hand"}
    e["palette_mischen"] = paletten.MISCHEN_IMMER
    return e


def _lht_zeile(lht_zeilen, lht_id):
    for z in lht_zeilen or ():
        if z.get("lht_id") == lht_id:
            return z
    return None


def packstueck_rechnen(ps, positionen, werte, lht_zeilen, einst=None, _b=None, _nur_lesen=False):
    """Ein Packstück mit festem Inhalt auf seinem Ladungsträger packen. Ergebnis dict(pal (Packlisten-Palette oder
    None), paletten (alle, die der Packkern braucht), konflikte [Text], netto, brutto, aussen (l, b, h), hoehe,
    werkstoffe, hinweise). Werte von Hand (hand.aussen, hand.brutto) gehen vor.
    _nur_lesen: das Ergebnis wird nur gelesen, nicht verändert (C-2026-004 P5: Merker ohne tiefe Kopie)."""
    z = _lht_zeile(lht_zeilen, ps.get("lht_id"))
    menge_ = {}
    for x in ps["inhalt"]:
        menge_[str(x["pos_id"])] = menge_.get(str(x["pos_id"]), 0) + int(x["stueck"])
    schl = None
    if _b is not None:
        schl = (_b["ware"], _b["einst"], _b["lht"], ps.get("lht_id"), tuple(sorted(menge_.items())))
        with _sperre:
            erg = _MERKER.get(schl)
        if erg is not None:
            return _mit_hand(ps, dict(erg) if _nur_lesen else copy.deepcopy(erg), z)
    erg = _rechnen(ps.get("lht_id"), menge_, positionen, werte, lht_zeilen, einst, z)
    if schl is not None:
        with _sperre:
            _MERKER[schl] = copy.deepcopy(erg)
            while len(_MERKER) > _MERKER_MAX:
                _MERKER.pop(next(iter(_MERKER)))
    return _mit_hand(ps, erg, z)


def _rechnen(lht_id, menge_, positionen, werte, lht_zeilen, einst, z):
    erg = dict(pal=None, paletten=[], konflikte=[], netto=0.0, brutto=0.0, aussen=None, hoehe=None, werkstoffe=[],
               hinweise=[], stuecke=None)
    if z is None:
        erg["konflikte"].append(f"Ladungsträger '{lht_id or ''}' fehlt")
        return erg
    alle = ware_stuecke(positionen, werte)
    teil = []
    for i, p in enumerate(positionen):
        pid = str(p.get("id"))
        if pid in alle:
            teil.append(dict(p, stueck=menge_.get(pid, 0)))
        else:
            teil.append(p)
    eigen = _n(z.get("eigengewicht"))
    if not any(menge_.values()):
        erg.update(brutto=eigen, aussen=paletten.aussenmass(z, _n(z.get("hoehe"))))
        return erg
    r = paletten.packen(teil, werte, lht_zeilen, lht_id, None, _einst_fest(einst))
    erg["stuecke"] = r["stuecke"]
    erg["paletten"] = r["paletten"]
    erg["hinweise"] = list(r["hinweise"])
    erg["werkstoffe"] = sorted({s.get("werkstoff") or "" for s in r["stuecke"]} - {""})
    if len(erg["werkstoffe"]) > 1:
        erg["konflikte"].append("verschiedene Grundwerkstoffe (" + ", ".join(erg["werkstoffe"]) + ") auf einem "
                                "Packstück")
    pals = r["paletten"]
    if len(pals) > 1:
        erg["konflikte"].append(f"passt nicht auf ein Packstück (der Packkern braucht {len(pals)})")
    for pal in pals:
        if pal.get("pruefung"):
            erg["konflikte"] += [f"Geometrie: {f}" for f in pal["pruefung"][:3]]
    for s in r["stuecke"]:
        if s.get("gewicht") is None:
            erg["konflikte"].append(f"Pos. {s.get('pos') or '?'}: Gewicht fehlt")
        if not s.get("masse"):
            erg["konflikte"].append(f"Pos. {s.get('pos') or '?'}: Maße fehlen")
    erg["netto"] = sum(p["netto"] for p in pals)
    if pals:
        erg["pal"] = pals[0]
        erg["brutto"] = sum(p["brutto"] for p in pals)
        a = [p.get("aussen") for p in pals if p.get("aussen")]
        erg["aussen"] = tuple(max(_n(m[i]) for m in a) for i in range(3)) if a else None
        erg["hoehe"] = max((_n(p.get("hoehe")) for p in pals), default=None)
        erg["ueberlaenge"] = max((_n(p.get("ueberlaenge")) for p in pals), default=0.0) or None
        erg["rahmen"] = sum(int(p.get("rahmen") or 0) for p in pals)
    else:
        erg["brutto"] = eigen
    nutz = paletten.nutzlast(z, paletten.vorgaben(_einst_fest(einst)))
    if nutz is not None and erg["netto"] > nutz + 1e-6:
        erg["konflikte"].append(f"Zuladung {zahl_als_text(erg['netto'], 0)} kg über {zahl_als_text(nutz, 0)} kg")
    return erg


def _mit_hand(ps, erg, z):
    """Sicherung (kg) und Werte von Hand einrechnen."""
    kg_sicherung = sum(_n(s.get("kg_je")) * int(_n(s.get("anzahl"))) for s in ps.get("sicherung") or ())
    erg["brutto_berechnet"] = erg["brutto"] + kg_sicherung
    erg["brutto"] = erg["brutto_berechnet"]
    erg["aussen_berechnet"] = erg.get("aussen")
    hand = ps.get("hand") or {}
    if _zahl(hand.get("brutto")) and hand["brutto"] > 0:
        erg["brutto"] = float(hand["brutto"])
    m = hand.get("aussen")
    if isinstance(m, (list, tuple)) and len(m) == 3 and all(_zahl(x) and x > 0 for x in m):
        erg["aussen"] = tuple(sorted((float(x) for x in m), reverse=True))
    erg["hand"] = bool(hand.get("brutto") or hand.get("aussen"))
    if ps.get("sonderladung"):
        erg["konflikte_sonderladung"], erg["konflikte"] = erg["konflikte"], []
    return erg


# ------------------------------------------------------------------ ganzer Plan
def rechnen(plan, positionen, werte, lht_zeilen, einst=None):
    """Alle Packstücke rechnen und prüfen. Ergebnis dict(je {pid: Ergebnis von packstueck_rechnen}, bilanz, offen,
    fehler (harte Regeln), konflikte {pid: [Text]}, veraltet (bool), aenderungen [Text], netto, brutto)."""
    b = basis(positionen, werte, einst, lht_zeilen)
    soll_ = soll(positionen, werte)
    je = {ps["id"]: packstueck_rechnen(ps, positionen, werte, lht_zeilen, einst, b) for ps in plan["packstuecke"]}
    fehler = pruefen(plan, soll_, lht_zeilen)
    aenderungen = []
    alt = plan.get("basis") or {}
    if alt.get("ware") and alt["ware"] != b["ware"]:
        aenderungen.append("Positionen des Angebots geändert (Stückzahl, Maße oder Gewicht)")
    if alt.get("lht") and alt["lht"] != b["lht"]:
        aenderungen.append("Ladehilfsmittel geändert")
    if alt.get("einst") and alt["einst"] != b["einst"]:
        aenderungen.append("Pack-Einstellungen geändert")
    return dict(je=je, bilanz=bilanz(plan, soll_), offen=offen(plan, soll_), fehler=fehler,
                konflikte={pid: e["konflikte"] for pid, e in je.items() if e["konflikte"]},
                veraltet=bool(aenderungen and (fehler or offen(plan, soll_))), aenderungen=aenderungen,
                netto=sum(e["netto"] for e in je.values()), brutto=sum(e["brutto"] for e in je.values()), basis=b)


def untergrenze(positionen, werte, lht_zeilen, std_id, einst=None):
    """Mindestens nötige Ladungsträger std_id für die Ware (C-2026-012 F4, paletten.untergrenze) oder None."""
    z = _lht_zeile(lht_zeilen, std_id) if std_id else None
    if not z:
        return None
    return paletten.untergrenze(paletten.packstuecke(positionen, werte), z, paletten.vorgaben(einst))


def pruefen(plan, soll_, lht_zeilen=None):
    """Harte Regeln 1–3 (nie speicherbar, wenn verletzt): [Text]."""
    fehler = []
    ids = {z.get("lht_id") for z in lht_zeilen or ()} if lht_zeilen is not None else None
    for i, ps in enumerate(plan["packstuecke"], start=1):
        if not ps.get("lht_id") or (ids is not None and ps["lht_id"] not in ids):
            fehler.append(f"Packstück {i}: Ladungsträger fehlt oder ist unbekannt ('{ps.get('lht_id') or ''}')")
        for x in ps["inhalt"]:
            if not _zahl(x.get("stueck")) or int(x["stueck"]) <= 0 or int(x["stueck"]) != x["stueck"]:
                fehler.append(f"Packstück {i}: Menge {x.get('stueck')} ungültig")
            if str(x.get("pos_id")) not in soll_:
                fehler.append(f"Packstück {i}: Position {x.get('pos_id')} gibt es im Angebot nicht (mehr)")
        b = {}
        for x in ps["buendel"]:
            b[str(x["pos_id"])] = b.get(str(x["pos_id"]), 0) + int(_n(x.get("stueck")))
        for k, n in b.items():
            if n > menge(ps, k):
                fehler.append(f"Packstück {i}: Bündel enthalten {n} Stück, im Packstück sind nur {menge(ps, k)}")
    for k, s, g, o in bilanz(plan, soll_):
        if o < 0:
            fehler.append(f"Position {k}: {g} Stück gepackt, bestellt sind {s} ({-o} zu viel)")
    return fehler


def fertig(plan, soll_):
    """Kann der Plan die Fracht tragen? Keine harte Regel verletzt und nichts offen."""
    return not pruefen(plan, soll_) and not offen(plan, soll_)


# ------------------------------------------------------------------ Vorschlag
def aus_packliste(packliste, positionen, werte, einst=None, lht_zeilen=None):
    """Packplan aus einer Packliste (paletten.packen bzw. guenstigste): je Palette ein Packstück mit ihrem Inhalt."""
    plan = leer()
    st = packliste.get("stuecke") or []
    for pal in packliste.get("paletten") or ():
        ps = dict(id=_neue_id(plan), lht_id=pal["lht_id"], inhalt=[], buendel=[], sicherung=[], hand={},
                  sonderladung=False, bemerkung="")
        for k, n in pal["inhalt"]:
            _inhalt_setzen(ps, st[k].get("id"), menge(ps, st[k].get("id")) + int(n))
        plan["packstuecke"].append(ps)
    plan["basis"] = basis(positionen, werte, einst, lht_zeilen)
    return plan


# ------------------------------------------------------------------ Aktionen (atomar)
def _log(plan, wer, aktion, text):
    plan["protokoll"].append(dict(zeit=_jetzt(), wer=wer or "", aktion=aktion, text=text))
    del plan["protokoll"][:-PROTOKOLL_MAX]


def ausfuehren(plan, aktion, ware, lht_zeilen, einst=None, wer="", **args):
    """Aktion auf einer Kopie ausführen und prüfen. Ergebnis: neuer Plan (Status 'bearbeitet', Protokoll ergänzt).
    PlanFehler mit Grund, wenn die Aktion unzulässig ist; der übergebene Plan bleibt dann unverändert.
    ware = (positionen, werte). Aktionen: verschieben, neues_packstueck, teilen, zusammenfuehren, loeschen,
    ladungstraeger, hand_werte, sonderladung, buendel, sicherung, offen_einsortieren, bestaetigen, entsperren."""
    if plan.get("status") == BESTAETIGT and aktion not in ("entsperren",):
        raise PlanFehler("Packung ist bestätigt (gesperrt): erst entsperren")
    positionen, werte = ware
    neu = copy.deepcopy(plan)
    ws = ware_stuecke(positionen, werte)      # C-2026-004 P5: einmal je Aktion statt je Prüfschritt
    soll_ = {k: s["stueck"] for k, s in ws.items()}
    namen = {k: f"Pos. {s.get('pos') or '?'}" for k, s in ws.items()}
    b = basis(positionen, werte, einst, lht_zeilen, ws)
    funk = _AKTIONEN.get(aktion)
    if funk is None:
        raise PlanFehler(f"Aktion '{aktion}' unbekannt")
    text, geaendert = funk(neu, soll_, namen, lht_zeilen, **args)
    harte = pruefen(neu, soll_, lht_zeilen)
    if harte:
        raise PlanFehler("; ".join(harte[:3]))
    for pid in geaendert:
        try:
            ps = packstueck(neu, pid)
        except PlanFehler:
            continue
        k = _konflikt_satz(ps, positionen, werte, lht_zeilen, einst, b)
        alt = next((x for x in plan["packstuecke"] if x["id"] == pid), None)
        neue = k - (_konflikt_satz(alt, positionen, werte, lht_zeilen, einst, b) if alt is not None else set())
        if neue and not ps.get("sonderladung"):
            raise PlanFehler(f"Packstück {nummer(neu, pid)}: " + "; ".join(sorted(neue)[:3]) +
                             " – nicht übernommen (als Sonderladung kennzeichnen, wenn es so verladen wird)")
    if aktion not in ("bestaetigen", "entsperren"):
        neu["status"] = BEARBEITET
    neu["basis"] = b
    _log(neu, wer, aktion, text)
    return neu


def _konflikt_satz(ps, positionen, werte, lht_zeilen, einst, b=None):
    e = packstueck_rechnen(ps, positionen, werte, lht_zeilen, einst,
                           b if b is not None else basis(positionen, werte, einst, lht_zeilen), _nur_lesen=True)
    # Geometrie-Meldungen ohne Teilnummern vergleichen (Nummern ändern sich mit dem Inhalt)
    return {k.split(":")[0] if k.startswith("Geometrie") else k for k in e["konflikte"]}


def _menge_pruefen(n):
    if not _zahl(n) or int(n) != n or n <= 0:
        raise PlanFehler(f"Menge {n} ungültig (ganze Zahl > 0)")
    return int(n)


def _a_verschieben(plan, soll_, namen, lht_zeilen, pos_id, stueck, von=None, nach=None, lht_id=None):
    """stueck Teile der Position von Packstück von (None = aus den offenen) nach Packstück nach (None = neues
    Packstück auf lht_id bzw. dem Ladungsträger der Quelle; 'offen' = zurück zu den offenen)."""
    pos_id, n = str(pos_id), _menge_pruefen(stueck)
    if pos_id not in soll_:
        raise PlanFehler(f"Position {pos_id} gibt es im Angebot nicht")
    geaendert = []
    if von is None:
        frei = offen(plan, soll_).get(pos_id, 0)
        if n > frei:
            raise PlanFehler(f"{namen.get(pos_id, pos_id)}: nur {frei} Stück offen")
        quelle_lht = None
    else:
        q = packstueck(plan, von)
        if n > menge(q, pos_id):
            raise PlanFehler(f"{namen.get(pos_id, pos_id)}: auf Packstück {nummer(plan, von)} liegen nur "
                             f"{menge(q, pos_id)} Stück")
        _inhalt_setzen(q, pos_id, menge(q, pos_id) - n)
        quelle_lht = q["lht_id"]
        geaendert.append(von)
    if nach == "offen":
        ziel_text = "zu den offenen Teilen"
    else:
        if nach is None:
            lid = lht_id or quelle_lht or (plan["packstuecke"][0]["lht_id"] if plan["packstuecke"] else None)
            if not lid:
                raise PlanFehler("Ladungsträger für das neue Packstück fehlt")
            ziel = dict(id=_neue_id(plan), lht_id=lid, inhalt=[], buendel=[], sicherung=[], hand={},
                        sonderladung=False, bemerkung="")
            plan["packstuecke"].append(ziel)
        else:
            ziel = packstueck(plan, nach)
            if von is not None and ziel["id"] == von:
                raise PlanFehler("Quelle und Ziel sind dasselbe Packstück")
        _inhalt_setzen(ziel, pos_id, menge(ziel, pos_id) + n)
        geaendert.append(ziel["id"])
        ziel_text = f"auf Packstück {nummer(plan, ziel['id'])}" + (" (neu)" if nach is None else "")
    nr_von = nummer(plan, von) if von is not None else None
    if von is not None:
        _leere_weg(plan, von)
    quelle = "aus den offenen Teilen" if von is None else f"von Packstück {nr_von}"
    return f"{namen.get(pos_id, pos_id)}: {n} Stück {quelle} {ziel_text}", geaendert


def _leere_weg(plan, pid=None):
    """Leer gewordene Packstücke (nur pid bzw. alle) ohne Werte von Hand und ohne Sonderladung entfallen."""
    plan["packstuecke"] = [ps for ps in plan["packstuecke"] if (pid is not None and ps["id"] != pid) or ps["inhalt"]
                           or (ps.get("hand") or {}).get("aussen") or ps.get("sonderladung")]


def _a_neues_packstueck(plan, soll_, namen, lht_zeilen, lht_id):
    if not _lht_zeile(lht_zeilen, lht_id):
        raise PlanFehler(f"Ladungsträger '{lht_id}' unbekannt")
    ps = dict(id=_neue_id(plan), lht_id=lht_id, inhalt=[], buendel=[], sicherung=[], hand={}, sonderladung=False,
              bemerkung="")
    plan["packstuecke"].append(ps)
    return f"Packstück {nummer(plan, ps['id'])} ({lht_id}) angelegt", [ps["id"]]


def _a_teilen(plan, soll_, namen, lht_zeilen, pid, anzahl=2):
    """Inhalt je Position gleichmäßig auf anzahl Packstücke verteilen (das alte bleibt das erste)."""
    anzahl = _menge_pruefen(anzahl)
    if anzahl < 2:
        raise PlanFehler("Teilen braucht mindestens 2 Packstücke")
    q = packstueck(plan, pid)
    neue = [q] + [dict(id=_neue_id(plan), lht_id=q["lht_id"], inhalt=[], buendel=[], sicherung=[], hand={},
                       sonderladung=False, bemerkung="") for _ in range(anzahl - 1)]
    inhalt = [(str(x["pos_id"]), int(x["stueck"])) for x in q["inhalt"]]
    q["inhalt"], q["buendel"], q["hand"] = [], [], {}
    for pos_id, n in inhalt:
        basis_, rest = divmod(n, anzahl)
        for j, ps in enumerate(neue):
            m = basis_ + (1 if j < rest else 0)
            if m:
                _inhalt_setzen(ps, pos_id, menge(ps, pos_id) + m)
    i = plan["packstuecke"].index(q)
    plan["packstuecke"][i + 1:i + 1] = neue[1:]
    _leere_weg(plan)
    return f"Packstück {nummer(plan, pid)} in {anzahl} geteilt", [ps["id"] for ps in neue]


def _a_zusammenfuehren(plan, soll_, namen, lht_zeilen, pid, mit):
    a, b = packstueck(plan, pid), packstueck(plan, mit)
    if a is b:
        raise PlanFehler("Ein Packstück lässt sich nicht mit sich selbst zusammenführen")
    if a["lht_id"] != b["lht_id"]:
        raise PlanFehler(f"Packstück {nummer(plan, pid)} ({a['lht_id']}) und {nummer(plan, mit)} ({b['lht_id']}) "
                         "haben verschiedene Ladungsträger: erst angleichen")
    na, nb = nummer(plan, pid), nummer(plan, mit)
    for x in b["inhalt"]:
        _inhalt_setzen(a, x["pos_id"], menge(a, x["pos_id"]) + int(x["stueck"]))
    a["buendel"] += b["buendel"]
    a["sicherung"] += b["sicherung"]
    a["hand"] = {}
    plan["packstuecke"].remove(b)
    return f"Packstück {nb} auf Packstück {na} zusammengeführt", [a["id"]]


def _a_loeschen(plan, soll_, namen, lht_zeilen, pid):
    """Packstück entfernen; sein Inhalt wird offen (nie still verloren)."""
    q = packstueck(plan, pid)
    n = nummer(plan, pid)
    teile = sum(int(x["stueck"]) for x in q["inhalt"])
    plan["packstuecke"].remove(q)
    return f"Packstück {n} entfernt, {teile} Stück sind jetzt offen", []


def _a_ladungstraeger(plan, soll_, namen, lht_zeilen, pid, lht_id):
    if not _lht_zeile(lht_zeilen, lht_id):
        raise PlanFehler(f"Ladungsträger '{lht_id}' unbekannt")
    q = packstueck(plan, pid)
    alt = q["lht_id"]
    q["lht_id"] = lht_id
    q["hand"] = {k: v for k, v in (q.get("hand") or {}).items() if k != "aussen"}
    return f"Packstück {nummer(plan, pid)}: Ladungsträger {alt} → {lht_id}", [pid]


WEG = "weg"      # hand_werte: Wert von Hand wieder entfernen (berechnen)


def _a_hand_werte(plan, soll_, namen, lht_zeilen, pid, aussen=None, brutto=None):
    """Außenmaß [l, b, h] und/oder Bruttogewicht von Hand; None = unverändert, WEG = wieder berechnen."""
    q = packstueck(plan, pid)
    h = dict(q.get("hand") or {})
    if aussen == WEG:
        h.pop("aussen", None)
    elif aussen is not None:
        if not (isinstance(aussen, (list, tuple)) and len(aussen) == 3 and all(_zahl(x) and x > 0 for x in aussen)):
            raise PlanFehler("Außenmaß braucht Länge, Breite und Höhe > 0")
        h["aussen"] = [float(x) for x in aussen]
    if brutto == WEG:
        h.pop("brutto", None)
    elif brutto is not None:
        if not _zahl(brutto) or brutto <= 0:
            raise PlanFehler("Bruttogewicht muss > 0 sein")
        h["brutto"] = float(brutto)
    q["hand"] = h
    teile = []
    if h.get("aussen"):
        teile.append("Außenmaß " + " × ".join(_mm(x) for x in h["aussen"]) + " mm")
    if h.get("brutto"):
        teile.append(f"Brutto {zahl_als_text(h['brutto'], 1)} kg")
    return (f"Packstück {nummer(plan, pid)}: von Hand " + ", ".join(teile) if teile else
            f"Packstück {nummer(plan, pid)}: Werte wieder berechnet"), [pid]


def _a_sonderladung(plan, soll_, namen, lht_zeilen, pid, an=True, bemerkung=""):
    q = packstueck(plan, pid)
    if an and not str(bemerkung or q.get("bemerkung") or "").strip():
        raise PlanFehler("Sonderladung nur mit Bemerkung (wie wird verladen?)")
    q["sonderladung"] = bool(an)
    if bemerkung:
        q["bemerkung"] = str(bemerkung).strip()
    return f"Packstück {nummer(plan, pid)}: {'Sonderladung' if an else 'keine Sonderladung mehr'}", [pid]


def _a_buendel(plan, soll_, namen, lht_zeilen, pid, pos_id, stueck_je, anzahl=None, umreifung=2):
    """Bündel einer Position im Packstück: anzahl Bündel à stueck_je (None = so viele, wie der Inhalt reicht).
    stueck_je 0 = Bündel dieser Position entfernen."""
    q = packstueck(plan, pid)
    pos_id = str(pos_id)
    q["buendel"] = [b for b in q["buendel"] if str(b["pos_id"]) != pos_id]
    if not stueck_je:
        return f"Packstück {nummer(plan, pid)}: Bündel {namen.get(pos_id, pos_id)} entfernt", [pid]
    je = _menge_pruefen(stueck_je)
    da = menge(q, pos_id)
    n = int(anzahl) if anzahl else da // je
    if n <= 0 or n * je > da:
        raise PlanFehler(f"{namen.get(pos_id, pos_id)}: {n} × {je} Stück, im Packstück sind {da}")
    for _ in range(n):
        q["buendel"].append(dict(id=f"B{len(q['buendel']) + 1}", pos_id=pos_id, stueck=je,
                                 umreifung=int(_n(umreifung))))
    rest = da - n * je
    return (f"Packstück {nummer(plan, pid)}: {namen.get(pos_id, pos_id)} {n} Bündel à {je} Stück"
            + (f", {rest} lose" if rest else "")), [pid]


def _a_sicherung(plan, soll_, namen, lht_zeilen, pid, liste):
    """Sicherungsmittel des Packstücks ersetzen: [{art, anzahl, preis_je (€), kg_je}]."""
    q = packstueck(plan, pid)
    neu = []
    for s in liste or ():
        art = str((s or {}).get("art") or "").strip()
        n = _n((s or {}).get("anzahl"))
        if not art or n <= 0:
            continue
        neu.append(dict(art=art, anzahl=int(n), preis_je=_n(s.get("preis_je")) or None,
                        kg_je=_n(s.get("kg_je")) or None))
    q["sicherung"] = neu
    return (f"Packstück {nummer(plan, pid)}: Sicherung " + (", ".join(f"{s['anzahl']} × {s['art']}" for s in neu)
                                                            or "keine")), [pid]


def _a_offen_einsortieren(plan, soll_, namen, lht_zeilen, vorschlag):
    """Offene Teile aus einem Vorschlag (Packplan der offenen Mengen) als neue Packstücke anhängen."""
    ids = []
    off = offen(plan, soll_)
    for ps in vorschlag["packstuecke"]:
        neu = dict(copy.deepcopy(ps), id=_neue_id(plan))
        neu["inhalt"] = [x for x in neu["inhalt"] if off.get(str(x["pos_id"]), 0) > 0]
        for x in neu["inhalt"]:
            x["stueck"] = min(int(x["stueck"]), off[str(x["pos_id"])])
            off[str(x["pos_id"])] -= x["stueck"]
        neu["inhalt"] = [x for x in neu["inhalt"] if x["stueck"] > 0]
        if neu["inhalt"]:
            plan["packstuecke"].append(neu)
            ids.append(neu["id"])
    return f"Offene Teile auf {len(ids)} neue Packstücke einsortiert", ids


def _a_bestaetigen(plan, soll_, namen, lht_zeilen):
    o = offen(plan, soll_)
    if o:
        raise PlanFehler("Noch offene Teile: " + ", ".join(f"{namen.get(k, k)} × {n}" for k, n in o.items()))
    plan["status"] = BESTAETIGT
    return "Packung bestätigt (gesperrt)", []


def _a_entsperren(plan, soll_, namen, lht_zeilen):
    plan["status"] = BEARBEITET
    return "Sperre aufgehoben", []


_AKTIONEN = dict(verschieben=_a_verschieben, neues_packstueck=_a_neues_packstueck, teilen=_a_teilen,
                 zusammenfuehren=_a_zusammenfuehren, loeschen=_a_loeschen, ladungstraeger=_a_ladungstraeger,
                 hand_werte=_a_hand_werte, sonderladung=_a_sonderladung, buendel=_a_buendel, sicherung=_a_sicherung,
                 offen_einsortieren=_a_offen_einsortieren, bestaetigen=_a_bestaetigen, entsperren=_a_entsperren)


def vorschlag_offen(plan, positionen, werte, lht_zeilen, std_id, lg_id, einst=None):
    """Packkern-Vorschlag nur für die offenen Teile (Packplan), z. B. nach einer Mengenerhöhung."""
    off = offen(plan, soll(positionen, werte))
    alle = ware_stuecke(positionen, werte)
    teil = [dict(p, stueck=off.get(str(p.get("id")), 0)) if str(p.get("id")) in alle else p for p in positionen]
    e = {k: v for k, v in (einst or {}).items() if k != "palette_hand"}
    return aus_packliste(paletten.packen(teil, werte, lht_zeilen, std_id, lg_id, e), teil, werte, e, lht_zeilen)


# ------------------------------------------------------------------ für Fracht, Palettenschein, Anzeige
def lht_liste(plan, erg, lht_zeilen):
    """Ladungsträger der Sendung aus dem Plan im Format paletten.lht_liste: [{lht_id, anzahl, gewicht (Brutto je
    Stück im Mittel, damit die Summe stimmt), brutto_je, masse, ldm, ladung, kg_max, rahmen, ueberlaenge}]."""
    gruppen = {}
    for ps in plan["packstuecke"]:
        gruppen.setdefault(ps["lht_id"], []).append(erg["je"][ps["id"]])
    out = []
    for lht_id, liste in gruppen.items():
        z = _lht_zeile(lht_zeilen, lht_id) or {}
        n = len(liste)
        brutto = [round(e["brutto"], 3) for e in liste]
        a = [e.get("aussen") for e in liste]
        x = dict(lht_id=lht_id, anzahl=n, gewicht=round(sum(brutto) / n, 6), kg_max=max(brutto))
        if z.get("art") == paletten.KARTON:
            x["brutto_je"] = brutto
        if all(m and len(m) == 3 and m[0] and m[1] for m in a):
            x["masse"] = [max(_n(m[i]) for m in a) for i in range(3)]
            x["ladung"] = list(x["masse"])
            x["ldm"] = round(sum(_n(m[0]) * _n(m[1]) for m in a) / 1e6 / 2.4, 4)
        r = sum(int(e.get("rahmen") or 0) for e in liste)
        if r:
            x["rahmen"] = r
        lang = max((_n(e.get("ueberlaenge")) for e in liste), default=0.0)
        if lang:
            x["ueberlaenge"] = lang
        out.append(x)
    return out


def als_packliste(plan, erg, positionen, werte, lht_zeilen, einst=None):
    """Packliste im Format paletten.packen (für Packliste/Skizze, Palettenschein und die 2D/3D-Ansicht): je
    Packstück eine Palette mit Inhalt, Aufbau, Brutto, Außenmaß, Lagen und Teilen des Packkerns."""
    stuecke = paletten.packstuecke(positionen, werte)
    idx = {str(s.get("id")): k for k, s in enumerate(stuecke)}
    pals, je_lht, hinweise = [], {}, []
    for nr, ps in enumerate(plan["packstuecke"], start=1):
        e = erg["je"][ps["id"]]
        z = _lht_zeile(lht_zeilen, ps["lht_id"]) or {}
        unter = e.get("stuecke") or []

        def k_global(k, unter=unter):
            return idx.get(str(unter[k].get("id")), k) if 0 <= k < len(unter) else k
        pal = copy.deepcopy(e["pal"]) if e.get("pal") else dict(
            lht_id=ps["lht_id"], bezeichnung=z.get("bezeichnung") or ps["lht_id"], inhalt=[], netto=0.0,
            brutto=e["brutto"], hoehe=None, aufbau=[], rahmen=0, aussen=e.get("aussen"), schichten=[],
            masse=(_n(z.get("laenge")), _n(z.get("breite")), _n(z.get("hoehe"))), art=z.get("art"))
        if len(e.get("paletten") or ()) > 1:                     # passt nicht auf eins: alles zusammen zeigen
            pal["aufbau"] = [t for p in e["paletten"] for t in p.get("aufbau") or ()]
        pal["inhalt"] = [(idx[str(x["pos_id"])], int(x["stueck"])) for x in ps["inhalt"] if str(x["pos_id"]) in idx]
        for s in pal.get("schichten") or ():
            s["k"] = k_global(s["k"])
        for t in pal.get("teile") or ():
            t["k"] = k_global(t["k"])
        for lg in pal.get("lagen") or ():
            lg["stueck"] = {k_global(k): n for k, n in lg["stueck"].items()}
        pal.update(nr=nr, id=ps["id"], netto=e["netto"], brutto=e["brutto"], aussen=e.get("aussen"),
                   hand=e.get("hand"), sonderladung=bool(ps.get("sonderladung")), bemerkung=ps.get("bemerkung") or "",
                   konflikte=list(e["konflikte"]) + list(e.get("konflikte_sonderladung") or ()))
        aufbau = list(pal.get("aufbau") or ())
        for b in _buendel_text(ps, stuecke, idx):
            aufbau.append(b)
        if ps.get("sicherung"):
            aufbau.append("Sicherung: " + ", ".join(f"{s['anzahl']} × {s['art']}" for s in ps["sicherung"]))
        if e.get("hand"):
            aufbau.append("Werte von Hand: " + ", ".join(
                ([f"Außenmaß {' × '.join(_mm(x) for x in e['aussen'])} mm"] if (ps.get("hand") or {}).get("aussen")
                 else []) + ([f"Brutto {zahl_als_text(e['brutto'], 1)} kg"] if (ps.get("hand") or {}).get("brutto")
                             else [])))
        if ps.get("sonderladung"):
            aufbau.append("Sonderladung" + (f": {ps['bemerkung']}" if ps.get("bemerkung") else ""))
        pal["aufbau"] = aufbau
        pals.append(pal)
        je_lht[ps["lht_id"]] = je_lht.get(ps["lht_id"], 0) + 1
        hinweise += [f"Packstück {nr}: {k}" for k in pal["konflikte"]]
    for k, n in erg["offen"].items():
        s = stuecke[idx[k]] if k in idx else {}
        hinweise.append(f"Pos. {s.get('pos') or k}: {n} Stück noch keinem Packstück zugeordnet")
    for f in erg["fehler"]:
        hinweise.append(f)
    netto = sum(s["gewicht"] * s["stueck"] for s in stuecke if s.get("gewicht") is not None)
    return dict(paletten=pals, anzahl=len(pals), je_lht=je_lht, stuecke=stuecke, hinweise=hinweise,
                gesamt_stueck=sum(s["stueck"] for s in stuecke), netto=netto, vorgaben=paletten.vorgaben(einst),
                kern=3, variante="P", packplan=True,
                varianten=[dict(code="P", name="Packplan", anzahl=len(pals), flaeche=0.0, volumen=0.0,
                                artikel_max=max((len(p["inhalt"]) for p in pals), default=0),
                                artikel_mittel=(sum(len(p["inhalt"]) for p in pals) / len(pals)) if pals else 0.0,
                                ueberstand=0.0, fehler=[h for h in hinweise], paletten=pals, je_lht=je_lht,
                                beste=True)])


def _buendel_text(ps, stuecke, idx):
    out, je = [], {}
    for b in ps.get("buendel") or ():
        je.setdefault((str(b["pos_id"]), int(b["stueck"]), int(_n(b.get("umreifung")))), []).append(b)
    for (pos_id, n, u), liste in je.items():
        s = stuecke[idx[pos_id]] if pos_id in idx else {}
        out.append(f"Pos. {s.get('pos') or pos_id}: {len(liste)} Bündel à {n} Stück"
                   + (f", je {u} Umreifungen" if u else ""))
    return out


def sicherung_kosten(plan):
    """Kosten der Sicherungsmittel von Hand: [(Text, €)] (für die Packmittelkosten)."""
    out = []
    for nr, ps in enumerate(plan["packstuecke"], start=1):
        for s in ps.get("sicherung") or ():
            if _n(s.get("preis_je")):
                out.append((f"Packstück {nr}: {s['anzahl']} × {s['art']} à {zahl_als_text(_n(s['preis_je']), 2)} €",
                            int(s["anzahl"]) * _n(s["preis_je"])))
    return out


def kurztext(plan, erg=None):
    """z. B. 'Packplan von Hand bearbeitet: 3 Packstücke (2 × EUR, 1 × LG)'."""
    je = {}
    for ps in plan["packstuecke"]:
        je[ps["lht_id"]] = je.get(ps["lht_id"], 0) + 1
    n = len(plan["packstuecke"])
    t = (f"Packplan {STATUS_TEXT.get(plan.get('status'), '')}: {n} Packstück{'e' if n != 1 else ''} ("
         + ", ".join(f"{x} × {k}" for k, x in je.items()) + ")")
    if erg and erg.get("offen"):
        t += f", {sum(erg['offen'].values())} Stück offen"
    return t


def umschluesseln(plan, ids):
    """Plan mit neuen Positions-IDs (Angebot kopiert, C-2026-004 P1): ids = {alte ID: neue ID}. Inhalt, Bündel und
    Protokoll werden umgestellt; die Prüfsumme der Ware enthält die IDs und wird deshalb verworfen (der nächste
    Speichervorgang setzt sie neu, Grenzen und Mengen prüft wirksam weiter). Ergebnis: neuer Plan oder None
    (beschädigt oder eine Position fehlt in ids)."""
    plan = lesen(plan)
    if not plan:
        return None
    neu_ = {str(k): str(v) for k, v in ids.items()}
    teile = [x for ps in plan["packstuecke"] for x in ps["inhalt"] + ps["buendel"]]
    if any(str(x.get("pos_id")) not in neu_ for x in teile):
        return None
    for x in teile:
        x["pos_id"] = neu_[str(x["pos_id"])]
    for z in plan["protokoll"]:
        if str(z.get("pos_id")) in neu_:
            z["pos_id"] = neu_[str(z["pos_id"])]
    plan["basis"] = {k: v for k, v in (plan.get("basis") or {}).items() if k != "ware"}
    return plan


def wirksam(plan, positionen, werte, lht_zeilen, einst=None):
    """(Plan, Ergebnis) wenn der gespeicherte Plan die Fracht tragen kann (bearbeitet/bestätigt, nichts offen, keine
    harte Regel verletzt, kein Konflikt außer auf Sonderladungen), sonst (None, Grund oder None)."""
    plan = lesen(plan) if plan is not None else None
    if not plan or plan.get("status") == VORSCHLAG or not plan["packstuecke"]:
        return None, None
    erg = rechnen(plan, positionen, werte, lht_zeilen, einst)
    if erg["fehler"] or erg["offen"] or erg["konflikte"]:
        # Konflikte ohne Sonderladung (z. B. nach geänderten Maßen oder Gewichten passt ein Packstück nicht mehr):
        # der Plan würde zu wenige Ladungsträger melden und die Fracht zu niedrig rechnen (Codex-Review #785)
        teile = erg["fehler"][:2] + [f"{n} Stück offen" for n in list(erg["offen"].values())[:2]] + [
            f"Packstück {nummer(plan, pid)}: {k[0]}" for pid, k in list(erg["konflikte"].items())[:2]]
        return None, ("Packplan veraltet (" + "; ".join(erg["aenderungen"] + teile) + "): bitte im Packplan prüfen, "
                      "bis dahin automatische Packung")
    return plan, erg


__all__ = ["PlanFehler", "lesen", "leer", "aus_packliste", "ausfuehren", "rechnen", "pruefen", "bilanz", "offen",
           "soll", "lht_liste", "als_packliste", "wirksam", "umschluesseln", "kurztext", "vorschlag_offen", "sicherung_kosten",
           "STATUS_TEXT", "VORSCHLAG", "BEARBEITET", "BESTAETIGT"]
