"""Schweißbaugruppen: Struktur, Mengen, Schweißzeiten, Arbeitsgänge und Einmalkosten (Patrick 23.10.2026, Plan
Schweißbaugruppen, Freigabe „Alles a“).

Eine Schweißbaugruppe ist eine Position der Art 'Schweißbaugruppe' (angebot.BAUGRUPPE). Sie trägt in der Spalte
'baugruppe' (JSON) ihre Stammdaten, die Unterbaugruppen (Knoten), Arbeitsgänge und Nahtgruppen; ihre Stückzahl ist
die Anzahl Baugruppen. Die Einzelteile sind gewöhnliche Positionen (Rohrlaserteil, Zukaufteil), die ihr über die
Spalte 'bg_knoten' ('<Baugruppen-ID>' bzw. '<Baugruppen-ID>/<Knoten-ID>') zugeordnet sind, mit 'je_knoten' Stück je
direkt übergeordneter (Unter-)Baugruppe. So rechnen Einzelteile unverändert über Optimierung und
rechnen.kalkulation (keine Doppelrechnung); die Baugruppe rechnet nur ihre eigenen Leistungen dazu. Satz und
'Stück je Satz' der Teile folgen aus der Struktur (abgleich), damit Angebot, Staffeln und PDF die Baugruppe wie
einen Satz behandeln.

Rechenweg je Baugruppe (alle Beträge je Baugruppe, ungerundet):
  Menge eines Knotens  m(k) = Menge des Knotens × Menge seiner übergeordneten Knoten (Baugruppe selbst: 1)
  Nahtgruppe           Naht [m] = Länge je Naht × Anzahl × (2 bei beidseitig) × geschweißt % / 1000 (Stichnaht:
                       je weiteren Stich ein Ansatz mit der Zeit je Heftpunkt)
                       Lichtbogenzeit = Naht × Kennwert [min/m] × Faktor Schweißlage × Zugänglichkeit × Qualität
                                        × Werkstoff
                       Schweißzeit = Lichtbogenzeit ÷ Lichtbogenzeitfaktor + Heftpunkte × Anzahl × Zeit je Heftpunkt
                       (oder die Zeit von Hand), × m(k); Kosten = Zeit × Stundensatz des Verfahrens
  Arbeitsgang          laufend = (Zeit je Einheit × Menge / 60 × Stundensatz + Kosten je Einheit × Menge) × m(k)
                       einmalig = Rüstzeit / 60 × Stundensatz + Einmalbetrag (Vorrichtung, Lehre, Programm …),
                       je Umlage: 'je Auftrag' ganz, 'anteilig' × Anteil %, 'wiederverwendbar' gar nicht; einmal je
                       Auftrag bzw. Staffelstufe, geteilt durch die Anzahl Baugruppen
  Fremdleistung        Arbeitsgänge mit fremd = ja zählen als Fremdleistung (Zuschlag Fremdleistung), alles andere als
                       Fertigung (Zuschlag Fertigung); danach Gewinn, Skonto, Mindestpreis wie jede Position
Kennwerte, Faktoren und Lichtbogenzeitfaktor kommen aus dem Stand der Nahtgruppe (beim Erfassen gemerkt), sonst
aus den Stammdaten; Stundensätze aus der Zeitbasis des Angebots. Nichts wird erfunden: fehlt ein Kennwert oder
Stundensatz, gibt es keine Zeit bzw. keine Kosten und eine Warnung.
"""
import copy
import json
import math
import re
import uuid

from .angebot import ist_baugruppe

KNOTEN_TRENNER = "/"
UMLAGE_AUFTRAG, UMLAGE_ANTEILIG, UMLAGE_WIEDER = "je Auftrag", "anteilig", "wiederverwendbar"
UMLAGEN = (UMLAGE_AUFTRAG, UMLAGE_ANTEILIG, UMLAGE_WIEDER)
LAGEN = {"PA": "Wannenlage", "PB": "Horizontal (Kehlnaht)", "PC": "Querposition", "PD": "Horizontal-Überkopf",
         "PE": "Überkopf", "PF": "Steigend", "PG": "Fallend"}
STAMM_FELDER = (("kundenartikel", "Kundenartikelnummer"), ("zeichnung", "Zeichnungsnummer"),
                ("revision", "Revisionsstand"), ("beschreibung", "Beschreibung"), ("werkstoff", "Werkstoff"),
                ("oberflaeche", "Oberfläche / Beschichtung"), ("gewicht", "Gewicht [kg]"),
                ("abmessungen", "Abmessungen"), ("verfahren", "Fertigungsverfahren"), ("bemerkung", "Bemerkungen"),
                ("intern", "Interne Kalkulationshinweise"),
                # Plan 28.10.2026, Schritt 3: Serieneffekt (leer = aus) und Rüsten je Los (leer = ein Los je Auftrag)
                ("serie", "Serieneffekt [% je Verdopplung]"), ("serie_min", "Serieneffekt höchstens bis [% der Zeit]"),
                ("los", "Losgröße zum Rüsten [Stück]"))
# Oberfläche strukturiert (Paket 2, 01.12.2026): Spezifikation (nur Angabe, rechnet nicht) und Beschichtungsfläche
# (rechnet über bg_mengen.flaeche_regeln für Arbeitsgänge mit Menge aus Oberfläche). Gespeichert in bg['stamm'].
OB_FELDER = (("ob_verfahren", "Verfahren", "z. B. Pulverbeschichtung, Feuerverzinken, KTL"),
             ("ob_spez", "Spezifikation / Norm", "z. B. DIN EN ISO 12944 C3, Zeichnungstext"),
             ("ob_ral", "Farbton / RAL", "z. B. RAL 7016"),
             ("ob_glanz", "Glanzgrad / Struktur", "z. B. matt, Feinstruktur"),
             ("ob_schicht", "Schichtdicke [µm]", "z. B. 80"),
             ("ob_vorbeh", "Vorbehandlung", "z. B. Strahlen SA 2½, Entfetten"),
             ("ob_nicht", "Nicht beschichten", "Gewinde, Passflächen, Dichtflächen, Kontaktflächen"),
             ("flaeche_hand", "Beschichtungsfläche von Hand [m² je BG]",
              "leer = Summe der Einzelteile; ersetzt die Summe für 'Menge aus Oberfläche'"),
             ("maskier_m2", "Maskierte Fläche [m² je BG]", "wird von der Beschichtungsfläche abgezogen"))
OB_WAHL = (("flaeche_innen", "Innenflächen der Rohre mitrechnen", "Rohrinnenseite zur Fläche (z. B. Verzinken, "
            "Strahlen innen): innen = außen − 2π × Wand (rund) bzw. − 8 × Wand (eckig)"),
           ("flaeche_stirn", "Stirnflächen mitrechnen", "beide Stirnflächen je Rohrlaserteil (2 × Querschnitt)"))
OB_RECHNEN = ("flaeche_hand", "maskier_m2", "flaeche_innen", "flaeche_stirn")
SERIE_MIN = 70.0        # Untergrenze des Serieneffekts [% der Zeit für 1 Stück], wenn nichts eingetragen ist


def _n(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def neue_id():
    """Kurze feste Kennung für Baugruppen, Knoten, Arbeitsgänge und Nähte (bleibt beim Kopieren gleich)."""
    return uuid.uuid4().hex[:10]


# ------------------------------------------------------------------ Lesen und Schreiben
def leer():
    """Neue, leere Baugruppe."""
    return dict(id=neue_id(), stamm={}, knoten=[], arbeitsgaenge=[], naehte=[])


def lesen(text):
    """Baugruppe aus der Spalte 'baugruppe' (JSON) mit allen Listen, sonst None (leer oder beschädigt)."""
    if not text:
        return None
    try:
        d = json.loads(text) if isinstance(text, str) else dict(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(d, dict) or not d.get("id"):
        return None
    for n in ("knoten", "arbeitsgaenge", "naehte", "steckverbindungen"):
        d[n] = [x for x in d.get(n) or () if isinstance(x, dict)]
    d["stamm"] = d.get("stamm") if isinstance(d.get("stamm"), dict) else {}
    return d


_LISTEN = (("knoten", "Unterbaugruppe", "Unterbaugruppen"), ("arbeitsgaenge", "Arbeitsgang", "Arbeitsgänge"),
           ("naehte", "Nahtgruppe", "Nahtgruppen"), ("steckverbindungen", "Steckverbindung", "Steckverbindungen"))


def daten_fehler(text):
    """Erster Fehler der gespeicherten Baugruppendaten mit Ort (T5), sonst None: lesen() verwirft Beschädigtes still,
    der Status nennt so, was und wo (JSON-Stelle, Liste, Eintrag, doppelte Kennung)."""
    if not text:
        return "Baugruppendaten fehlen"
    try:
        d = json.loads(text) if isinstance(text, str) else dict(text)
    except ValueError as e:
        return f"Baugruppendaten beschädigt (JSON, Zeile {getattr(e, 'lineno', '?')}, Zeichen {getattr(e, 'colno', '?')})"
    except TypeError:
        return "Baugruppendaten beschädigt (kein JSON-Text)"
    if not isinstance(d, dict):
        return "Baugruppendaten beschädigt (kein Datensatz)"
    if not d.get("id") or not isinstance(d["id"], str):
        return "Baugruppendaten: Kennung der Baugruppe fehlt"
    if d.get("stamm") is not None and not isinstance(d["stamm"], dict):
        return "Baugruppendaten: Stammdaten sind kein Datensatz"
    for liste, titel, mehrzahl in _LISTEN:
        x = d.get(liste)
        if x is None:
            continue
        if not isinstance(x, list):
            return f"Baugruppendaten: {mehrzahl} sind keine Liste ('{liste}')"
        ids = set()
        for n, e in enumerate(x, 1):
            if not isinstance(e, dict):
                return f"Baugruppendaten: {titel} Nr. {n} ist kein Datensatz"
            kenn = e.get("id")
            if kenn is not None and not isinstance(kenn, (str, int)):
                return f"Baugruppendaten: {titel} {e.get('nr') or e.get('name') or f'Nr. {n}'} hat eine ungültige Kennung"
            if kenn and kenn in ids:
                ort = e.get("nr") or e.get("name") or f"Nr. {n}"
                return f"Baugruppendaten: {titel} {ort} hat eine doppelte Kennung ({kenn})"
            ids.add(kenn)
    return None


URSPRUNG = "ursprung"       # Stand aus dem STEP-Import (Editor: Zurücksetzen auf den Ursprung, 03.11.2026)


def import_stand(bg, teile=()):
    """Importstand einer Schweißbaugruppe zum Merken unter bg['ursprung']: die Baugruppe ohne sich selbst und die
    Zuordnung der Teile [[Pos., Artikel, bg_knoten, je_knoten]] (teile: Positionen der Baugruppe)."""
    stand = copy.deepcopy({k: v for k, v in bg.items() if k != URSPRUNG})
    stand["teile"] = [[p.get("pos"), p.get("artikel"), p.get("bg_knoten"), p.get("je_knoten")] for p in teile]
    return stand


def speichern(bg):
    return json.dumps(bg, ensure_ascii=False, sort_keys=True)


def zuordnung(p):
    """(Baugruppen-ID, Knoten-ID) eines Einzelteils; Knoten '' = direkt in der Baugruppe; (None, None) ohne."""
    t = str((p or {}).get("bg_knoten") or "").strip()
    if not t:
        return None, None
    bg, _, kn = t.partition(KNOTEN_TRENNER)
    return bg, kn


def zuordnung_text(bg_id, knoten_id=""):
    return bg_id + (KNOTEN_TRENNER + knoten_id if knoten_id else "")


def baugruppen(positionen):
    """{Baugruppen-ID: (Index, Baugruppe)} aller Positionen der Art Schweißbaugruppe mit lesbaren Daten."""
    out = {}
    for i, p in enumerate(positionen):
        if ist_baugruppe(p):
            bg = lesen(p.get("baugruppe"))
            if bg and bg["id"] not in out:
                out[bg["id"]] = (i, bg)
    return out


def name(p, bg=None):
    """Satzbezeichnung der Baugruppe: Bezeichnung, sonst Artikelnummer, sonst 'Baugruppe <Pos.>'."""
    for n in ("bezeichnung", "artikel"):
        t = str((p or {}).get(n) or "").strip()
        if t:
            return t
    return f"Baugruppe {(p or {}).get('pos') or ''}".strip()


# ------------------------------------------------------------------ Struktur
def knoten_map(bg):
    return {k["id"]: k for k in bg["knoten"] if k.get("id")}


def struktur_fehler(bg):
    """Erster Fehler der Knotenstruktur als Text (unbekannter übergeordneter Knoten, Zyklus, Menge < 1), sonst None."""
    km = knoten_map(bg)
    if len(km) != len(bg["knoten"]):
        return "Unterbaugruppe ohne oder mit doppelter Kennung"
    for k in bg["knoten"]:
        if not _zahl(k.get("menge")) or k["menge"] < 1:
            return f"Unterbaugruppe '{k.get('name') or k['id']}': Menge fehlt"
        weg, x = set(), k
        while x.get("parent"):
            if x["id"] in weg:
                return f"Unterbaugruppe '{k.get('name') or k['id']}' enthält sich selbst"
            weg.add(x["id"])
            x = km.get(x["parent"])
            if x is None:
                return f"Unterbaugruppe '{k.get('name') or k['id']}': übergeordnete Baugruppe fehlt"
    return None


def faktor(bg, knoten_id):
    """Menge eines Knotens je Baugruppe (Produkt der Mengen bis zur Baugruppe); '' = Baugruppe selbst = 1. None bei
    unbekanntem Knoten oder Fehler in der Struktur."""
    if not knoten_id:
        return 1
    if struktur_fehler(bg):
        return None
    km = knoten_map(bg)
    k, f = km.get(knoten_id), 1
    if k is None:
        return None
    while k is not None:
        f *= k["menge"]
        k = km.get(k.get("parent")) if k.get("parent") else None
    return f


def darf_unter(bg, knoten_id, neuer_parent):
    """True, wenn Knoten knoten_id unter neuer_parent ('' = Baugruppe) hängen darf, ohne dass ein Zyklus entsteht."""
    km = knoten_map(bg)
    x = neuer_parent
    while x:
        if x == knoten_id:
            return False
        x = (km.get(x) or {}).get("parent")
    return True


def teile(positionen, bg_id):
    """Indizes der Einzelteile einer Baugruppe."""
    return [i for i, p in enumerate(positionen) if not ist_baugruppe(p) and zuordnung(p)[0] == bg_id]


def gruppen_reihenfolge(positionen):
    """Anzeige der Positionsliste gruppiert (D3): Reihenfolge der Zeilen (Indizes; Einzelteile direkt unter ihrer
    Baugruppe, sonst wie im Angebot) und {Index: Baugruppen-ID} der Einzelteile. Ohne Baugruppe: unverändert."""
    alle = baugruppen(positionen)
    if not alle:
        return list(range(len(positionen))), {}
    zu = {i: bg_id for bg_id in alle for i in teile(positionen, bg_id)}
    folge = []
    for i, p in enumerate(positionen):
        if i in zu:
            continue
        folge.append(i)
        bg = lesen(p.get("baugruppe")) if ist_baugruppe(p) else None
        if bg and alle.get(bg["id"], (None,))[0] == i:
            folge += [j for j in sorted(zu) if zu[j] == bg["id"]]
    return folge, zu


_FINGER = ("art", "bg_knoten", "je_knoten", "stueck", "bezeichnung", "artikel", "pos", "baugruppe")
_KONTEXT = (None, None)          # (Fingerabdruck, (baugruppen, soll_werte, {id(Position): Index})); als Ganzes ersetzt,
                                 # damit der Hintergrundlauf der Staffeln nie ein halbes Paar liest


def _kontext(positionen):
    """Baugruppen, Sollwerte und Index je Position einmal je Stand der Positionsliste (T1): der Status prüft jede Zeile
    gegen dieselben Sollwerte; ein Fingerabdruck der Felder, die sie bestimmen, erkennt jede Änderung."""
    global _KONTEXT
    finger = (id(positionen), len(positionen),
              tuple((id(p),) + tuple(p.get(n) for n in _FINGER) for p in positionen))
    alt = _KONTEXT
    if alt[0] == finger:
        return alt[1]
    wert = (baugruppen(positionen), _soll_werte(positionen), {id(p): i for i, p in enumerate(positionen)})
    _KONTEXT = (finger, wert)
    return wert


def soll_werte(positionen):
    """Wie _soll_werte, aber je Stand der Positionen nur einmal gerechnet (Kopie, damit Aufrufer ändern dürfen)."""
    return {i: dict(v) for i, v in _kontext(positionen)[1].items()}


def _soll_werte(positionen):
    """{Index: {satz, je_satz, stueck}}: Werte, die Baugruppen-Position und Einzelteile nach der Struktur haben müssen
    (Satz = Name der Baugruppe, Stück je Satz = Stück je Knoten × Menge der Knoten, Stückzahl = Stück je Satz ×
    Anzahl Baugruppen). Teile mit unbekannter Baugruppe oder fehlerhafter Struktur fehlen."""
    out = {}
    for bg_id, (i, bg) in baugruppen(positionen).items():
        p = positionen[i]
        satz = name(p, bg)
        anzahl = p.get("stueck") if _zahl(p.get("stueck")) else None
        out[i] = dict(satz=satz, je_satz=1)
        faktoren = {}           # je Knoten nur einmal (Strukturprüfung inbegriffen)
        for j in teile(positionen, bg_id):
            q = positionen[j]
            kn = zuordnung(q)[1]
            if kn not in faktoren:
                faktoren[kn] = faktor(bg, kn)
            f = faktoren[kn]
            je = q.get("je_knoten") if _zahl(q.get("je_knoten")) and q["je_knoten"] >= 1 else 1
            if f is None:
                continue
            je_satz = int(round(je * f))
            out[j] = dict(satz=satz, je_satz=je_satz, stueck=je_satz * anzahl if anzahl is not None else q.get("stueck"))
    return out


def abgleich(positionen):
    """Änderungen [(Index, Feld, Wert)], damit Satz, Stück je Satz und Stückzahl der Struktur folgen."""
    out = []
    for i, soll in sorted(soll_werte(positionen).items()):
        for feld, wert in soll.items():
            if positionen[i].get(feld) != wert:
                out.append((i, feld, wert))
    return out


def teil_pruefen(p, positionen):
    """Text, wenn ein Einzelteil einer Baugruppe zugeordnet ist, die es nicht gibt oder deren Struktur nicht passt."""
    bg_id, kn = zuordnung(p)
    if bg_id is None or positionen is None:
        return None
    alle, soll_alle, index = _kontext(positionen)
    if bg_id not in alle:
        return "Baugruppe der Zuordnung fehlt"
    bg = alle[bg_id][1]
    if kn and kn not in knoten_map(bg):
        return "Unterbaugruppe der Zuordnung fehlt"
    soll = soll_alle.get(index.get(id(p), -1))
    if soll and (str(p.get("satz") or "").strip() != soll["satz"] or p.get("je_satz") != soll["je_satz"]
                 or p.get("stueck") != soll["stueck"]):
        return "Stückzahl passt nicht zur Baugruppe (neu abgleichen)"
    return None


# ------------------------------------------------------------------ STEP-Import
def aus_step(name_bg, struktur, teile_gruppen, nahtkandidaten=()):
    """Schweißbaugruppe aus einer STEP-Datei (Teil 5): Unterbaugruppen aus der Struktur der Messung (STEP-JSON ab
    1.13: knoten {id, name, eltern, menge}); die eine Wurzel ist die Baugruppe selbst. teile_gruppen = [(Position,
    [Knoten-ID je Körper])]: jede Position kommt in die Unterbaugruppe ihrer Körper mit Stück je Unterbaugruppe =
    Körper ÷ Menge der Unterbaugruppe. Liegen gleiche Körper in mehreren Unterbaugruppen oder geht die Teilung nicht
    auf, hängt die Position direkt an der Baugruppe (Stück je Satz bleibt richtig) und bekommt einen Hinweis.
    Nahtgruppen und Arbeitsgänge legt der Import nie an (nichts erfinden). Ändert die Positionen (bg_knoten,
    je_knoten). Nahtkandidaten der Messung (STEP-JSON 1.14) kommen nur als Vorschläge an die Baugruppe
    (vorschlaege_aus_step), nie als Nahtgruppen. Ergebnis: (Baugruppe, [Hinweis je Position bzw. None])."""
    bg = leer()
    bg["stamm"] = dict(bemerkung=f"aus STEP-Import ({name_bg})")
    st_knoten = [k for k in (struktur or {}).get("knoten") or () if isinstance(k, dict) and k.get("id")]
    wurzeln = [k for k in st_knoten if not k.get("eltern")]
    wurzel = wurzeln[0]["id"] if len(wurzeln) == 1 else None
    ids = {k["id"] for k in st_knoten}
    for k in st_knoten:
        if k["id"] == wurzel:
            continue
        eltern = k.get("eltern") if k.get("eltern") in ids and k.get("eltern") != wurzel else ""
        menge = k.get("menge") if _zahl(k.get("menge")) and k["menge"] >= 1 else 1
        bg["knoten"].append(dict(id=str(k["id"]), name=str(k.get("name") or k["id"]), menge=int(menge),
                                 parent=str(eltern) if eltern else ""))
    if struktur_fehler(bg):
        bg["knoten"] = []
    km = knoten_map(bg)
    hinweise = []
    for p, knoten in teile_gruppen:
        gesamt = p.get("je_satz") if _zahl(p.get("je_satz")) and p["je_satz"] >= 1 else len(knoten) or 1
        orte = {str(k or "") if str(k or "") in km else "" for k in knoten} or {""}
        kn, hinweis = "", None
        if len(orte) == 1 and len(knoten) == gesamt:
            kn = orte.pop()
            f = faktor(bg, kn) or 1
            if gesamt % f:
                kn, hinweis = "", "Stückzahl passt nicht zur Unterbaugruppe: direkt der Baugruppe zugeordnet, prüfen"
        elif len(orte) > 1:
            hinweis = "in mehreren Unterbaugruppen: direkt der Baugruppe zugeordnet, im Editor prüfen"
        elif orte != {""}:
            hinweis = "Stück je Satz von Hand geändert: direkt der Baugruppe zugeordnet, prüfen"
        p["bg_knoten"] = zuordnung_text(bg["id"], kn)
        p["je_knoten"] = int(gesamt // (faktor(bg, kn) or 1))
        hinweise.append(hinweis)
    bg["vorschlaege"] = vorschlaege_aus_step(bg, nahtkandidaten, wurzel)
    return bg, hinweise


def unter_einhaengen(struktur, teile_gruppen, kandidaten, unter):
    """Mehrere STEP-Dateien als eine Baugruppe (P8): jede Datei aus unter = [dict(name, menge, struktur, teile,
    kandidaten)] wird eine Unterbaugruppe (Name der Datei, menge Stück je Baugruppe) mit ihrer eigenen Struktur
    darunter. Kennungen bekommen das Präfix U1_, U2_ …; Körper ohne Unterbaugruppe kommen in die Unterbaugruppe der
    Datei. Stück je Satz der Teile wird mit menge multipliziert (ändert die Positionen). Ergebnis: (struktur,
    teile_gruppen, kandidaten) für aus_step."""
    knoten = [dict(k) for k in (struktur or {}).get("knoten") or () if isinstance(k, dict) and k.get("id")]
    wurzeln = [k["id"] for k in knoten if not k.get("eltern")]
    wurzel = wurzeln[0] if len(wurzeln) == 1 else None
    if wurzel is None:          # ohne eine Wurzel: künstliche, damit die Dateien Unterbaugruppen werden
        wurzel = "W0"
        for k in knoten:
            if not k.get("eltern"):
                k["eltern"] = wurzel
        knoten.append(dict(id=wurzel, name="", menge=1, eltern=None))
    teile_gruppen, kandidaten = list(teile_gruppen), list(kandidaten or ())
    for n, u in enumerate(unter, 1):
        menge = int(u.get("menge")) if _zahl(u.get("menge")) and u["menge"] >= 1 else 1
        kid = f"U{n}"
        knoten.append(dict(id=kid, name=str(u.get("name") or kid), menge=menge, eltern=wurzel))
        uk = [k for k in (u.get("struktur") or {}).get("knoten") or () if isinstance(k, dict) and k.get("id")]
        uw = [k["id"] for k in uk if not k.get("eltern")]
        u_wurzel = uw[0] if len(uw) == 1 else None
        ids = {k["id"] for k in uk}

        def neu(x, ids=ids, u_wurzel=u_wurzel, kid=kid):
            return kid if not x or x == u_wurzel or x not in ids else f"{kid}_{x}"
        for k in uk:
            if k["id"] != u_wurzel:
                knoten.append(dict(k, id=neu(k["id"]), eltern=neu(k.get("eltern"))))
        for p, kn in u.get("teile") or ():
            if _zahl(p.get("je_satz")):
                p["je_satz"] = p["je_satz"] * menge
            teile_gruppen.append((p, [neu(x) for x in kn] * menge))
        kandidaten += [dict(k, knoten=neu(k.get("knoten"))) for k in u.get("kandidaten") or ()
                       if isinstance(k, dict)] * menge
    return dict(knoten=knoten), teile_gruppen, kandidaten


NICHT_ERREICHBAR = "nicht erreichbar"
ZUGANG_STUFEN = ("gut", "eingeschränkt", "schlecht", NICHT_ERREICHBAR)     # Erreichbarkeit aus STEP (JSON 1.21)
SEITEN = ("+Z", "-Z", "+X", "-X", "+Y", "-Y")


def zugang_wert(stufe):
    """Wert der Spalte Zugänglichkeit für eine Stufe aus STEP (nicht erreichbar rechnet wie schlecht) oder None."""
    return "schlecht" if stufe == NICHT_ERREICHBAR else stufe if stufe in ZUGANG_STUFEN else None


def lagen_aus_step(bg):
    """(Lagen, Anzahl verschiedener Brennerlagen) aus der Erreichbarkeit der Nahtgruppen (STEP, Feld seiten = je
    Nahtpunkt die Lagen, in denen der Brenner von oben oder seitlich hinkommt): kleinste Auswahl von Lagen (+Z oben,
    -Z oben …), in der jeder Nahtpunkt einmal oben liegt. (None, 0) ohne Angaben aus STEP."""
    import itertools
    punkte = {frozenset(x for x in s if x in SEITEN) for nt in bg.get("naehte") or ()
              for s in nt.get("seiten") or () if isinstance(s, list)}
    punkte.discard(frozenset())
    if not punkte:
        return None, 0
    for n in range(1, len(SEITEN) + 1):
        for lagen in itertools.combinations(SEITEN, n):
            if all(p & set(lagen) for p in punkte):
                return lagen, len(punkte)
    return None, 0


def wenden_aus_step(bg):
    """(Wendevorgänge, Begründung) aus der Erreichbarkeit der Nahtgruppen (lagen_aus_step): Anzahl nötiger Lagen
    minus 1. (None, None) ohne Angaben aus STEP. Nicht erreichbare Nähte zählen nicht (eigene Warnung)."""
    lagen, punkte = lagen_aus_step(bg)
    if not lagen:
        return None, None
    n = len(lagen)
    text = (f"STEP: {punkte} verschiedene Brennerlagen der Nähte, {n} Lage{'' if n == 1 else 'n'} "
            f"nötig ({', '.join(lagen)} oben)")
    return n - 1, text


def nicht_erreichbar(bg):
    """Text, wenn eine Nahtgruppe oder ein Vorschlag laut STEP nicht erreichbar ist (kein Nahtpunkt mit freiem Weg für
    den Brenner), sonst None."""
    for liste, titel in ((bg.get("naehte") or (), "Nahtgruppe"), (bg.get("vorschlaege") or (), "Nahtvorschlag")):
        for x in liste:
            if (x.get("zugang_step") if titel == "Nahtgruppe" else x.get("zugang")) == NICHT_ERREICHBAR:
                nr = f" {x['nr']}" if x.get("nr") else ""
                return f"{titel}{nr}: laut STEP für den Brenner nicht erreichbar, Konstruktion oder Reihenfolge prüfen"
    return None


def vorschlaege_aus_step(bg, kandidaten, wurzel=None):
    """Nahtkandidaten der STEP-Messung als Vorschläge für Nahtgruppen: gleiche Stoßart, Länge (auf mm) und Dicke in
    derselben Unterbaugruppe werden ein Vorschlag mit Anzahl je Stück der Unterbaugruppe (Kandidaten ÷ Menge; geht
    das nicht auf, direkt an der Baugruppe). Das Maß (a-Maß bzw. Dicke) bleibt offen: die STEP-Datei kennt kein
    a-Maß; bei Stumpf- und Ecknaht ist die gemessene Dicke das Maß. Erst nach Prüfung im Editor (Übernehmen) werden
    sie Nahtgruppen. Kandidaten mit Spalt (STEP-JSON 1.20 spalt_mm) bilden eigene Vorschläge mit "spalt" (größter
    Spalt der Gruppe). Erreichbarkeit (STEP-JSON 1.21 zugang): verschiedene Stufen bilden eigene Vorschläge mit
    "zugang" und "seiten" (Lagen je Nahtpunkt aller Kandidaten, für die Wendevorgänge)."""
    km = knoten_map(bg)
    gruppen = {}
    for k in kandidaten or ():
        if not isinstance(k, dict) or not _zahl(k.get("laenge_mm")) or k["laenge_mm"] <= 0:
            continue
        kn = str(k.get("knoten") or "")
        kn = kn if kn in km and kn != wurzel else ""
        spalt = round(k["spalt_mm"], 1) if _zahl(k.get("spalt_mm")) and k["spalt_mm"] > 0 else None
        zugang = k.get("zugang") if k.get("zugang") in ZUGANG_STUFEN else None
        schl = (kn, k.get("stossart") or "Kehlnaht", round(k["laenge_mm"]), k.get("dicke_mm"), spalt,
                bool(k.get("beidseitig")), zugang)
        gruppen.setdefault(schl, []).append(k)
    out = []
    for (kn, art, laenge, dicke, spalt, beidseitig, zugang), liste in gruppen.items():
        f = faktor(bg, kn) or 1
        if len(liste) % f:
            kn, f = "", 1
        v = dict(id=neue_id(), knoten=kn, nahtart=art, laenge=laenge, anzahl=len(liste) // f,
                 dicke=dicke, teile=[x.get("teile") for x in liste], quelle="STEP")
        if spalt:
            v["spalt"] = max(x["spalt_mm"] for x in liste)
        if beidseitig:                                      # Rohr durch Blech gesteckt (STEP-JSON 1.20)
            v["beidseitig"] = True
        dmax = [x["dicke_max_mm"] for x in liste if _zahl(x.get("dicke_max_mm")) and x["dicke_max_mm"] > 0]
        if dmax:                                            # dickere Wand (STEP-JSON 1.22) für das Mindest-a
            v["dicke_max"] = max(dmax)
        if zugang:                                          # Erreichbarkeit (STEP-JSON 1.21)
            v["zugang"] = zugang
            v["seiten"] = [list(s) for x in liste for s in x.get("seiten") or () if isinstance(s, list) and s]
        linien = [z for x in liste for z in x.get("linien") or () if isinstance(z, list) and len(z) >= 6]
        if linien:                                          # Nahtverlauf (STEP-JSON 1.16) für die 3D-Ansicht
            v["linien"] = linien
        auf = next((x["aufteilung"] for x in liste if isinstance(x.get("aufteilung"), str) and x["aufteilung"]), None)
        if auf:                                             # Aufteilung der Länge (STEP-JSON 1.26)
            v["aufteilung"] = auf
        if any(x.get("stichnaht_moeglich") for x in liste):
            v["stichnaht_moeglich"] = True
        out.append(v)
    return out


A_REGEL_VORGABE = 0.7          # a-Maß-Regel (P6): a = Faktor × kleinere Wanddicke, abgerundet auf 0,5 mm
A_MIN = 3.0                    # mm: a-Maß mindestens (EN 1993-1-8; Einstellung schweiss_a_min, 0 = aus; Schritt 5)


def a_mass_regel(dicke, faktor=A_REGEL_VORGABE, dicke_max=None):
    """Vorschlag a-Maß [mm] nach der Regel a = Faktor × kleinere Wanddicke, auf 0,5 mm abgerundet, mindestens A_MIN
    und mindestens √(dickere Wand) − 0,5 (EN 1993-1-8, aufgerundet auf 0,5 mm; nur mit dicke_max), höchstens die
    kleinere Wanddicke (dünne Wand: a = Wand); None, wenn keine Dicke bekannt ist oder weniger als 0,5 mm
    herauskommt (Plan Schweißbaugruppen 28.10.2026, Schritt 5)."""
    if not _zahl(dicke) or not _zahl(faktor) or dicke <= 0 or faktor <= 0:
        return None
    a = math.floor(faktor * dicke * 2 + 1e-9) / 2
    unten = A_MIN if _zahl(A_MIN) and A_MIN > 0 else 0.0
    if _zahl(dicke_max) and dicke_max > 0:
        unten = max(unten, math.ceil((math.sqrt(dicke_max) - 0.5) * 2 - 1e-9) / 2)
    if unten > a:
        a = min(unten, math.floor(dicke * 2 + 1e-9) / 2)
    return a if a >= 0.5 else None


def a_mass_text(dicke, faktor=A_REGEL_VORGABE, dicke_max=None):
    """Rechenweg des a-Maß-Vorschlags für den Tooltip."""
    a = a_mass_regel(dicke, faktor, dicke_max)
    if a is None:
        return ""
    t = f"a = {_text(faktor)} × {_text(dicke)} mm"
    if _zahl(A_MIN) and A_MIN > 0:
        t += f", mindestens {_text(A_MIN)} mm"
    if _zahl(dicke_max) and dicke_max > 0:
        t += f", mindestens √{_text(dicke_max)} − 0,5"
    return t + f", höchstens die Wand → {_text(a)} mm"


def vorschlag_naht(v, regel=None):
    """Werte einer Nahtgruppe aus einem Vorschlag: Stumpf- und Ecknaht mit der gemessenen Dicke als Maß, Kehlnaht
    ohne a-Maß (trägt man im Editor ein; bis dahin rechnet die Zeile keine Zeit und zeigt den Grund). regel = Faktor
    der a-Maß-Regel (P6): Kehlnaht mit a = Faktor × Dicke, gekennzeichnet (mass_regel) bis zur Bestätigung."""
    n = dict(knoten=v.get("knoten") or "", nahtart=v.get("nahtart"), laenge=v.get("laenge"),
             anzahl=v.get("anzahl") or 1, quelle="STEP")
    koerper = sorted({str(k) for paar in v.get("teile") or () if isinstance(paar, (list, tuple)) for k in paar})
    if koerper:                                         # beteiligte Körper: 3D-Ansicht im Editor (D1)
        n["koerper"] = koerper
        n["paare"] = [sorted(map(str, p)) for p in v.get("teile") or () if isinstance(p, (list, tuple)) and len(p) == 2]
    if v.get("linien"):                                 # Nahtverlauf in Dateilage (3D-Ansicht)
        n["linien"] = v["linien"]
    if _zahl(v.get("dicke")) and v["dicke"] > 0:          # Wanddicke für das Heften der Vorkalkulation
        n["dicke"] = v["dicke"]
    if _zahl(v.get("spalt")) and v["spalt"] > 0:          # Spalt der Teile (STEP), Prüfregel SPALT_MAX
        n["spalt"] = v["spalt"]
    if v.get("beidseitig"):                             # Rohr durch Blech gesteckt: rundum auf beiden Seiten
        n["beidseitig"] = True
    if v.get("aufteilung"):                             # wie sich die Länge zusammensetzt (STEP-JSON 1.26)
        n["aufteilung"] = v["aufteilung"]
    if v.get("zugang") in ZUGANG_STUFEN:                # Erreichbarkeit aus STEP: Vorschlag Zugänglichkeit, Wenden
        n["zugang_step"] = v["zugang"]
        if v.get("seiten"):
            n["seiten"] = v["seiten"]
    if _zahl(v.get("dicke_max")) and v["dicke_max"] > 0:  # dickere Wand (STEP-JSON 1.22): Mindest-a √t − 0,5
        n["dicke_max"] = v["dicke_max"]
    if v.get("nahtart") != "Kehlnaht" and _zahl(v.get("dicke")):
        n["mass"] = v["dicke"]
    elif v.get("nahtart") == "Kehlnaht" and regel:
        a = a_mass_regel(v.get("dicke"), regel, v.get("dicke_max"))
        if a:
            n["mass"] = n["mass_regel"] = a
    return n


def vorschlaege_anlegen(bg, regel=None, verfahren=None):
    """Alle Nahtvorschläge aus dem STEP als Nahtgruppen anlegen (wie 'Markierte übernehmen' für alle; Vorkalkulation
    automatisch): Verfahren und Nahtart wie die letzte Nahtgruppe, sonst verfahren; Kehlnaht mit a-Maß nach der
    Regel (gelb bis zur Bestätigung). Ändert bg. Ergebnis: Anzahl."""
    n = 0
    for v in bg.get("vorschlaege") or ():
        nr = max([int(x["nr"]) for x in bg["naehte"] if str(x.get("nr") or "").isdigit()], default=0) + 1
        vorlage = bg["naehte"][-1] if bg["naehte"] else {}
        x = dict(id=neue_id(), nr=str(nr), anzahl=1, verfahren=vorlage.get("verfahren") or verfahren)
        x.update(vorschlag_naht(v, regel))
        bg["naehte"].append({k: w for k, w in x.items() if w is not None})
        n += 1
    bg["vorschlaege"] = []
    return n


def vk_auto(bg, vorgabe=False):
    """Vorkalkulation automatisch (Patrick 24.10.2026): Häkchen der Baugruppe (stamm.vk_auto), ohne Wahl die Vorgabe
    der Einstellung schweiss_vk_step."""
    w = (bg.get("stamm") or {}).get("vk_auto")
    return bool(vorgabe) if w is None else bool(w)


def spalt_faktor(naht):
    """Mehr Schweißgut durch einen Spalt der Teile (Patrick 26.10.2026, F2 a): Nahtquerschnitt mit Spalt ÷ ohne.
    Kehlnaht: a-Maß + Spalt; Stumpf- und Ecknaht: zusätzlich Spalt × Dicke. 1, wenn kein Spalt oder kein Maß."""
    s, m = naht.get("spalt"), naht.get("mass")
    if not _zahl(s) or s <= 0 or not _zahl(m) or m <= 0:
        return 1.0
    art = naht.get("nahtart")
    q0 = nahtquerschnitt(art, m)
    q1 = nahtquerschnitt(art, m + s) if art == "Kehlnaht" else q0 + s * m * 1.1
    return q1 / q0 if q0 > 0 else 1.0


def spalt_offen(n):
    """True, wenn eine Nahtgruppe einen eingerechneten Spalt hat, der noch nicht bestätigt ist (gelb)."""
    return spalt_faktor(n) > 1.0 and not n.get("spalt_ok")


def regel_offen(n):
    """True, wenn das a-Maß einer Nahtgruppe nach der Regel vorgeschlagen und noch nicht bestätigt ist."""
    return _zahl(n.get("mass_regel")) and n.get("mass") == n["mass_regel"]


# ------------------------------------------------------------------ Schweißkennwerte
def _faktor_zeile(tabellen, art, wert):
    if not wert:
        return None
    return next((z for z in tabellen.get("schweiss_faktoren") or ()
                 if z.get("art") == art and str(z.get("wert") or "").strip() == str(wert).strip()), None)


def kennwert(verfahren, nahtart, mass, tabellen):
    """Kennwertzeile (kleinstes 'bis' ≥ Nahtgröße) für Verfahren und Nahtart, sonst None."""
    if not _zahl(mass):
        return None
    kand = [z for z in tabellen.get("schweiss_kennwerte") or ()
            if z.get("verfahren") == verfahren and z.get("nahtart") == nahtart and _zahl(z.get("mass_bis"))
            and _zahl(z.get("min_m")) and z["mass_bis"] >= mass - 1e-9]
    return min(kand, key=lambda z: z["mass_bis"]) if kand else None


def lagen_zahl(naht, st):
    """Anzahl Lagen einer Nahtgruppe: aufrunden(a bzw. Dicke ÷ 'a je Lage' der Regel Mehrlagig), sonst 1."""
    a, je = naht.get("mass"), (st or {}).get("lage_a")
    if not _zahl(a) or not _zahl(je) or je <= 0 or a <= je + 1e-9:
        return 1
    return math.ceil(a / je - 1e-9)


def kennwert_min_m(verfahren, nahtart, mass, tabellen):
    """(min/m, Kennwertzeile) für eine Nahtgröße: zwischen zwei Zeilen nach dem Nahtquerschnitt geradlinig (a = 3,5
    liegt zwischen den Zeilen bis 3 und bis 4, gewichtet nach a²), sonst die Zeile selbst; (None, None) ohne Zeile
    (Plan Schweißbaugruppen 28.10.2026, Schritt 5)."""
    hi = kennwert(verfahren, nahtart, mass, tabellen)
    if hi is None:
        return None, None
    lo = [z for z in tabellen.get("schweiss_kennwerte") or ()
          if z.get("verfahren") == verfahren and z.get("nahtart") == nahtart and _zahl(z.get("mass_bis"))
          and _zahl(z.get("min_m")) and z["mass_bis"] < mass - 1e-9]
    if not lo or hi["mass_bis"] <= mass + 1e-9:
        return hi["min_m"], hi
    lo = max(lo, key=lambda z: z["mass_bis"])
    q0, q1, q = (nahtquerschnitt(nahtart, x) for x in (lo["mass_bis"], hi["mass_bis"], mass))
    if q1 <= q0:
        return hi["min_m"], hi
    return lo["min_m"] + (hi["min_m"] - lo["min_m"]) * (q - q0) / (q1 - q0), hi


def naht_stand(naht, tabellen, datum=None):
    """Kennwerte einer Nahtgruppe aus den Stammdaten, zum Merken in der Nahtgruppe ('stand'): Lichtbogenzeit je m,
    Faktoren, Lichtbogenzeitfaktor, Zeit je Heftpunkt, Stundensatz-ID und ob ein Wert nur Richtwert ist."""
    import datetime
    v = next((z for z in tabellen.get("schweissverfahren") or () if z.get("verfahren") == naht.get("verfahren")), None)
    min_m, kw = kennwert_min_m(naht.get("verfahren"), naht.get("nahtart"), naht.get("mass"), tabellen) \
        if _zahl(naht.get("mass")) else (None, None)
    fz = {art: _faktor_zeile(tabellen, art, naht.get(feld))
          for art, feld in (("Schweißlage", "lage"), ("Zugänglichkeit", "zugang"), ("Qualität", "qualitaet"),
                            ("Werkstoff", "werkstoff"))}
    richt = [z for z in [v, kw, *fz.values()] if z and z.get("status") == "Richtwert"]
    from .vorkalk import Regeln, dicke as wand
    regeln = Regeln(tabellen)
    lage_a, zusatz = regeln.wert("Mehrlagig", "a je Lage"), regeln.wert("Mehrlagig", "Zeit je Zusatzlage")
    f_heft = regeln.stufe("Heftzeit", wand(naht))[0] if wand(naht) is not None else None
    extra = dict(lage_a=lage_a, zusatzlage_min_m=zusatz) if lage_a and lage_a > 0 and zusatz is not None else {}
    stich = regeln.wert("Stichnaht", "Länge je Stich")
    if stich and stich > 0:
        extra["stich_mm"] = stich
    if f_heft:
        extra["f_heft"] = f_heft
    ansatz = regeln.wert("Ansatz", "Zeit je Naht")          # Brenner ansetzen, Endkrater füllen (Plan 10.11.2026, G2)
    if ansatz and ansatz > 0:
        extra["ansatz_s"] = ansatz
    return dict(verfahren=bool(v), min_m=round(min_m, 4) if min_m is not None else None,
                mass_bis=kw["mass_bis"] if kw else None, **extra,
                lichtbogen=(v or {}).get("lichtbogen"), heft_s=(v or {}).get("heft_s"), satz_id=(v or {}).get("satz_id"),
                f_lage=_n((fz["Schweißlage"] or {}).get("faktor")) or 1.0,
                f_zugang=_n((fz["Zugänglichkeit"] or {}).get("faktor")) or 1.0,
                f_qualitaet=_n((fz["Qualität"] or {}).get("faktor")) or 1.0,
                f_werkstoff=_n((fz["Werkstoff"] or {}).get("faktor")) or 1.0,
                richtwert=bool(richt), datum=datum or datetime.date.today().isoformat(),
                **{k: (v or {}).get(k) for k in VERBRAUCH if _zahl((v or {}).get(k))})


VERBRAUCH = ("dichte", "draht_eur_kg", "gas_l_min", "gas_eur_l")     # Schweißverfahren (P5), leer = nicht rechnen


def stand_veraltet(naht, tabellen):
    """True, wenn die Nahtgruppe einen gemerkten Stand hat und die Stammdaten heute andere Kennwerte liefern
    (Kennwert, Faktoren, Lichtbogenzeit, Heftzeit, Regeln, Verbrauch; Datum und Status zählen nicht). Plan
    Schweißbaugruppe 10.11.2026, A3."""
    st = naht.get("stand")
    if not isinstance(st, dict):
        return False
    neu = naht_stand(naht, tabellen, st.get("datum"))
    egal = ("datum", "richtwert")
    for k_ in set(st) | set(neu):
        if k_ in egal:
            continue
        a, b = st.get(k_), neu.get(k_)
        if _zahl(a) and _zahl(b):
            if abs(a - b) > 1e-6:
                return True
        elif (a or None) != (b or None):
            return True
    return False


def verbrauch(naht, st, naht_m, lichtbogen_min):
    """Schweißzusatz und Schutzgas einer Nahtgruppe (P5): Draht [kg] = Nahtquerschnitt × Naht × Dichte, Gas [l] =
    Lichtbogenzeit × Gasverbrauch; Kosten mit den Preisen des Verfahrens. Fehlt ein Preis oder Wert, zählt der Teil
    0 € und hinweis nennt, was fehlt (nur wenn das Verfahren überhaupt Verbrauchswerte hat).
    Ergebnis: dict(draht_kg, gas_l, material, hinweis)."""
    out = dict(draht_kg=0.0, gas_l=0.0, material=0.0, hinweis=None)
    if not any(_zahl(st.get(k)) for k in VERBRAUCH):
        return out
    fehlt = []
    if _zahl(naht.get("mass")) and _zahl(st.get("dichte")):
        out["draht_kg"] = nahtquerschnitt(naht.get("nahtart"), naht["mass"]) * naht_m * st["dichte"] / 1000
    elif not _zahl(st.get("dichte")):
        fehlt.append("Dichte Zusatz")
    if lichtbogen_min and _zahl(st.get("gas_l_min")):
        out["gas_l"] = lichtbogen_min * st["gas_l_min"]
    elif not _zahl(st.get("gas_l_min")):
        fehlt.append("Gasverbrauch")
    elif _zahl(naht.get("zeit_hand")):     # Zeit von Hand: Lichtbogenzeit unbekannt, Gas nicht schätzen
        fehlt.append("Lichtbogenzeit (Zeit von Hand) für Gas")
    if out["draht_kg"] and not _zahl(st.get("draht_eur_kg")):
        fehlt.append("Preis Draht")
    if out["gas_l"] and not _zahl(st.get("gas_eur_l")):
        fehlt.append("Preis Gas")
    out["material"] = out["draht_kg"] * _n(st.get("draht_eur_kg")) + out["gas_l"] * _n(st.get("gas_eur_l"))
    out["hinweis"] = ("Verbrauch: " + ", ".join(fehlt) + " fehlt (0 €)") if fehlt else None
    return out


STICH_MM = 50.0           # mm je Stich einer Stichnaht, wenn die Regel Stichnaht 'Länge je Stich' fehlt


def stich_anteil(naht):
    """Geschweißter Anteil einer Nahtgruppe (Spalte 'geschweißt %', Stichnaht; Patrick 03.11.2026): 0..1, leer = 1."""
    w = naht.get("geschweisst")
    return w / 100 if _zahl(w) and 0 < w < 100 else 1.0


def naht_meter(naht, faktor=1):
    """Geschweißte Naht [m] einer Nahtgruppe je Stück ihres Knotens × faktor: Länge × Anzahl × (2 bei beidseitig) ×
    geschweißter Anteil / 1000."""
    anzahl = _n(naht.get("anzahl")) if _zahl(naht.get("anzahl")) else 1
    return _n(naht.get("laenge")) * anzahl * (2 if naht.get("beidseitig") else 1) * stich_anteil(naht) / 1000 * faktor


def stiche(naht, st=None):
    """Stiche je Naht einer Stichnaht (aufrunden(geschweißte Länge ÷ Länge je Stich)), 1 ohne Stichnaht."""
    if stich_anteil(naht) >= 1 or not _zahl(naht.get("laenge")) or naht["laenge"] <= 0:
        return 1
    je = (st or {}).get("stich_mm")
    je = je if _zahl(je) and je > 0 else STICH_MM
    return max(1, math.ceil(naht["laenge"] * stich_anteil(naht) / je - 1e-9))


def naht_rechnen(naht, tabellen, saetze):
    """Zeit und Kosten einer Nahtgruppe je Stück ihres Knotens: dict(naht_m, lichtbogen_min, heft_min, zeit_min,
    satz, kosten, hand, richtwert, fehlt). Stand der Nahtgruppe, sonst Stammdaten. fehlt = Grund, warum keine Zeit
    berechnet werden kann (dann Zeit 0, außer von Hand)."""
    st = naht.get("stand") if isinstance(naht.get("stand"), dict) else naht_stand(naht, tabellen)
    anzahl = _n(naht.get("anzahl")) if _zahl(naht.get("anzahl")) else 1
    seiten = 2 if naht.get("beidseitig") else 1
    naht_m = naht_meter(naht)
    satz_id = st.get("satz_id")
    satz = saetze.get(satz_id) if satz_id else None
    f_spalt = spalt_faktor(naht)            # Spalt der Teile: mehr Schweißgut (Zeit und Zusatz)
    out = dict(naht_m=naht_m, lichtbogen_min=0.0, heft_min=0.0, zeit_min=0.0, satz_id=satz_id, satz=satz, kosten=0.0,
               hand=False, richtwert=bool(st.get("richtwert")), fehlt=None, spalt_faktor=f_spalt)
    if _zahl(naht.get("zeit_hand")):
        out.update(zeit_min=naht["zeit_hand"], hand=True, richtwert=False)
    else:
        if not st.get("verfahren"):
            out["fehlt"] = f"Verfahren '{naht.get('verfahren') or ''}' unbekannt"
        elif not _zahl(naht.get("mass")):
            out["fehlt"] = "a-Maß fehlt" if naht.get("nahtart") == "Kehlnaht" else "Dicke fehlt"
        elif not _zahl(st.get("min_m")):
            out["fehlt"] = (f"kein Kennwert für {naht.get('verfahren')} {naht.get('nahtart') or ''} "
                            f"{_text(naht.get('mass'))} mm")
        elif not _zahl(st.get("lichtbogen")) or st["lichtbogen"] <= 0:
            out["fehlt"] = f"Lichtbogenzeitfaktor fehlt ({naht.get('verfahren')})"
        else:
            lb = naht_m * st["min_m"] * _n(st.get("f_lage") or 1) * _n(st.get("f_zugang") or 1) \
                * _n(st.get("f_qualitaet") or 1) * _n(st.get("f_werkstoff") or 1) * f_spalt
            heft = _n(naht.get("heftpunkte")) * anzahl * _n(st.get("heft_s")) / 60 * _n(st.get("f_heft") or 1)
            # Stichnaht: je weiteren Stich ein Ansatz wie ein Heftpunkt (Patrick 03.11.2026)
            ansaetze = (stiche(naht, st) - 1) * anzahl * seiten
            stich_min = ansaetze * _n(st.get("heft_s")) / 60
            lagen = lagen_zahl(naht, st)            # mehrlagig: je Zusatzlage Zwischenzeit (Reinigen, Ansetzen)
            zwischen = naht_m * (lagen - 1) * _n(st.get("zusatzlage_min_m")) if lagen > 1 else 0.0
            # Ansatzzeit (Plan 10.11.2026, G2): je Naht und Seite einmal Brenner ansetzen und Endkrater füllen;
            # viele kurze Nähte kosten so mehr als eine lange. Ohne Regel 'Ansatz' im Stand 0 (wie bisher).
            ansatz_n = anzahl * seiten if naht_m > 0 else 0
            ansatz_min = ansatz_n * _n(st.get("ansatz_s")) / 60
            out.update(lichtbogen_min=lb, heft_min=heft, zeit_min=lb / (st["lichtbogen"] / 100) + heft + zwischen
                       + stich_min + ansatz_min, lagen=lagen, zwischen_min=zwischen, stich_min=stich_min,
                       ansatz_min=ansatz_min)
            # Rechenweg zum Nachvollziehen im Editor (Patrick 03.11.2026), je Stück des Knotens
            faktoren = _n(st.get("f_lage") or 1) * _n(st.get("f_zugang") or 1) * _n(st.get("f_qualitaet") or 1) \
                * _n(st.get("f_werkstoff") or 1) * f_spalt
            weg = f"{_zt(naht_m, 2)} m"
            if stich_anteil(naht) < 1:
                weg += f" (Stichnaht {_zt(stich_anteil(naht) * 100, 0)} %)"
            weg += f" × {_zt(st['min_m'], 2)} min/m"
            if abs(faktoren - 1) > 1e-9:
                weg += f" × {_zt(faktoren, 2)} (Faktoren)"
            weg += f" ÷ {_zt(st['lichtbogen'], 0)} % Lichtbogen = {_zt(lb / (st['lichtbogen'] / 100), 1)} min"
            if heft:
                weg += (f" + Heften {_zt(_n(naht.get('heftpunkte')) * anzahl, 0)} × {_zt(st.get('heft_s'), 0)} s"
                        + (f" × {_zt(st['f_heft'], 1)}" if _n(st.get("f_heft") or 1) != 1 else "")
                        + f" = {_zt(heft, 1)} min")
            elif not _zahl(naht.get("heftpunkte")):
                weg += " · ohne Heftpunkte"
            if zwischen:
                weg += f" + {lagen - 1} Zusatzlage(n) {_zt(zwischen, 1)} min"
            if stich_min:
                weg += f" + Stiche {_zt(ansaetze, 0)} Ansätze × {_zt(st.get('heft_s'), 0)} s = {_zt(stich_min, 1)} min"
            if ansatz_min:
                weg += (f" + Ansetzen {_zt(ansatz_n, 0)} × {_zt(st.get('ansatz_s'), 0)} s = "
                        f"{_zt(ansatz_min, 1)} min")
            if naht.get("lage") and abs(_n(st.get("f_lage") or 1) - 1) > 1e-9:
                weg += f" · Lage {naht['lage']} × {_zt(st['f_lage'], 2)}"
            out["rechenweg"] = weg
    if out["zeit_min"] and not _zahl(satz):
        out["fehlt"] = out["fehlt"] or f"Stundensatz '{satz_id or ''}' fehlt"
    vb = verbrauch(naht, st, naht_m * f_spalt, out["lichtbogen_min"])
    out.update(draht_kg=vb["draht_kg"], gas_l=vb["gas_l"], material=vb["material"], verbrauch_hinweis=vb["hinweis"])
    out["kosten"] = out["zeit_min"] / 60 * _n(satz) + vb["material"]
    return out


def _text(w):
    if not _zahl(w):
        return ""
    return f"{w:g}".replace(".", ",")


def _zt(w, stellen):
    """Zahl für den Rechenweg: höchstens stellen Nachkommastellen, deutsches Komma, ohne Nullen am Ende."""
    if not _zahl(w):
        return "?"
    t = f"{round(float(w), stellen):.{stellen}f}"
    if "." in t:
        t = t.rstrip("0").rstrip(".")
    return t.replace(".", ",")


# ------------------------------------------------------------------ Arbeitsgänge
def _satz(ag, saetze, feld="satz", feld_id="satz_id"):
    return ag.get(feld) if _zahl(ag.get(feld)) else saetze.get(ag.get(feld_id)) if ag.get(feld_id) else None


def arbeitsgang_rechnen(ag, saetze):
    """Kosten eines Arbeitsgangs je Stück seines Knotens (laufend) und einmal je Auftrag (vor Umlage):
    dict(satz, laufend_min, laufend, einmal_min, einmal, umlage_faktor, fremd, fehlt, ...).

    Ausbau 01.12.2026 (Pakete 2 und 3, alle Felder leer = wie bisher):
      laufend_min = Zeit je Einheit × Menge + Aufspannungen × Zeit je Aufspannung + Prüf-/Messzeit
      laufend     = laufend_min / 60 × (Stundensatz + Personalsatz × Bedienanteil %) + Kosten je Einheit × Menge
                    + Werkzeug/Verbrauch je Stück + Maskierstellen × € je Stelle
      einmal      = Rüstzeit / 60 × (Stundensatz + Personalsatz) + Einmalbetrag (Programm, Vorrichtung, Gestell …)
    Personalsatz nur, wenn der Maschinensatz den Bediener nicht enthält (sonst doppelt); Mindestbetrag und Transport je
    Los rechnet rechnen() (brauchen Anzahl und Lose)."""
    satz = _satz(ag, saetze)
    personal = _satz(ag, saetze, "personal_satz", "personal_satz_id")
    bedien = (_n(ag.get("bedien_pct")) if _zahl(ag.get("bedien_pct")) else 100.0) / 100
    menge = _n(ag.get("menge")) if _zahl(ag.get("menge")) else 1
    spann_min = _n(ag.get("aufspannungen")) * _n(ag.get("spann_min"))
    laufend_min = _n(ag.get("zeit_min")) * menge + spann_min + _n(ag.get("pruef_min"))
    einmal_min = _n(ag.get("ruest_min"))
    umlage = ag.get("umlage") or UMLAGE_AUFTRAG
    f = {UMLAGE_WIEDER: 0.0, UMLAGE_ANTEILIG: _n(ag.get("anteil")) / 100}.get(umlage, 1.0)
    fehlt = None
    if (laufend_min or einmal_min) and not _zahl(satz):
        fehlt = f"Stundensatz fehlt ({ag.get('name') or 'Arbeitsgang'})"
    satz_lauf = _n(satz) + _n(personal) * bedien
    satz_ruest = _n(satz) + _n(personal)
    stueck_eur = _n(ag.get("werkzeug_eur")) + _n(ag.get("maskier_stk")) * _n(ag.get("maskier_eur"))
    out = dict(satz=satz, laufend_min=laufend_min,
               laufend=laufend_min / 60 * satz_lauf + _n(ag.get("kosten_einheit")) * menge + stueck_eur,
               einmal_min=einmal_min, einmal=einmal_min / 60 * satz_ruest + _n(ag.get("einmal_eur")),
               umlage=umlage, umlage_faktor=f, fremd=bool(ag.get("fremd")), fehlt=fehlt)
    if personal is not None:
        out.update(personal=personal, satz_lauf=satz_lauf, satz_ruest=satz_ruest)
    return out


def rechenweg_ag(ag, r, menge_text=""):
    """Rechenweg eines Arbeitsgangs als Text (Transparenz je Arbeitsgang): Menge und Herkunft, Zeiten, Satz bzw.
    Preis je Einheit, Zuschläge je Los."""
    z = lambda w: _zt(w, 2)     # noqa: E731
    teile = []
    menge = _n(ag.get("menge")) if _zahl(ag.get("menge")) else 1
    if menge_text:
        teile.append(menge_text)
    if _n(ag.get("zeit_min")):
        teile.append(f"{z(ag['zeit_min'])} min × {z(menge)}")
    if _n(ag.get("aufspannungen")) and _n(ag.get("spann_min")):
        teile.append(f"{z(ag['aufspannungen'])} Aufspannungen × {z(ag['spann_min'])} min")
    if _n(ag.get("pruef_min")):
        teile.append(f"Prüfen/Messen {z(ag['pruef_min'])} min")
    if r.get("laufend_min"):
        satz = f"{z(r.get('satz'))} €/h" + (f" + Personal {z(r['personal'])} €/h × {z(_n(ag.get('bedien_pct')) or 100)} %"
                                            if r.get("personal") is not None else "")
        teile.append(f"= {z(r['laufend_min'])} min × {satz}")
    if _n(ag.get("kosten_einheit")):
        teile.append(f"{z(menge)} × {z(ag['kosten_einheit'])} € je Einheit")
    if _n(ag.get("werkzeug_eur")):
        teile.append(f"Werkzeug/Verbrauch {z(ag['werkzeug_eur'])} €")
    if _n(ag.get("maskier_stk")):
        teile.append(f"Maskieren {z(ag['maskier_stk'])} × {z(ag.get('maskier_eur'))} €")
    teile.append(f"= {z(r['laufend'])} € je Stück")
    if r.get("einmal"):
        teile.append(f"einmalig {z(r['einmal'])} € ({r['umlage']})")
    if r.get("mindest_auf"):
        teile.append(f"Mindestbetrag {z(ag.get('mindestbetrag'))} € je Los: + {z(r['mindest_auf'])} €")
    if r.get("transport"):
        teile.append(f"Transport/Handling {z(r['transport'])} €")
    return " · ".join(teile)


# ------------------------------------------------------------------ Baugruppe rechnen
def stamm_zahl(bg, feld):
    """Zahl aus einem Textfeld der Stammdaten der Baugruppe (Komma erlaubt, Einheit dahinter egal), sonst None."""
    t = str(((bg or {}).get("stamm") or {}).get(feld) or "").replace(",", ".").replace("%", " ").split()
    try:
        w = float(t[0]) if t else None
    except ValueError:
        return None
    return w if w is not None and math.isfinite(w) else None


def serie_faktor(bg, n):
    """(Faktor auf die laufenden Zeiten, Text) des Serieneffekts (Plan 28.10.2026, Schritt 3): je Verdopplung der
    Anzahl Baugruppen p % weniger Zeit (Lernkurve, mittlere Zeit je Stück = n ^ log2(1 − p)), höchstens bis zur
    Untergrenze (Vorgabe 70 % der Zeit für 1 Stück). Leer bzw. 0 % oder 1 Stück = 1."""
    p = stamm_zahl(bg, "serie")
    if p is None or p <= 0 or p >= 100 or not _zahl(n) or n <= 1:
        return 1.0, ""
    u = stamm_zahl(bg, "serie_min")
    u = (u if u is not None and 0 < u <= 100 else SERIE_MIN) / 100
    f = n ** math.log2(1 - p / 100)
    if f < u:
        return u, f"Serieneffekt {_text(p)} % je Verdopplung: Untergrenze {_text(round(u * 100, 1))} % bei {_text(n)} Stk."
    return f, f"Serieneffekt {_text(p)} % je Verdopplung: {_text(round(f * 100, 1))} % der Zeit bei {_text(n)} Stk."


def lose(bg, n):
    """Anzahl Lose zum Rüsten: aufrunden(Anzahl ÷ Losgröße der Stammdaten), ohne Losgröße 1 Los je Auftrag."""
    los = stamm_zahl(bg, "los")
    if los is None or los < 1 or not _zahl(n) or n <= 0:
        return 1
    return max(1, math.ceil(n / int(los) - 1e-9))


def rechnen(p, tabellen, saetze, anzahl=None, mengen=None, ohne_hand=False):
    """Eigene Leistungen einer Baugruppen-Position je Baugruppe. anzahl = Baugruppen im Auftrag (Stufe), leer = Stückzahl
    der Position. mengen = bg_mengen.je_knoten (Arbeitsgänge mit Bezug rechnen mit der Menge aus den Einzelteilen;
    ohne: die eingetragene Menge). Ergebnis: dict(eigen, fremd, einmal, einmal_fremd (Anteil Fremdleistung), einmal_gesamt, zeit_min, schweiss_min, naht_m {Verfahren: m},
    zeilen [{art, id, name, knoten, faktor, zeit_min, kosten, einmal, fremd, werte, vorschlag (Vorkalkulation offen)}], fehler, warnungen, richtwert).
    eigen/fremd enthalten den umgelegten Einmalanteil (einmal). Serieneffekt (serie_faktor) auf die laufenden
    eigenen Zeiten (Nahtgruppen, Arbeitsgänge ohne Fremdleistung), Rüstzeit × Anzahl Lose (lose); serie, lose und
    serie_text im Ergebnis. Danach Bereiche, Rüst-/Stückzeit, Komplexitätsfaktor und Zeitvorgabe von Hand
    (bg_vorgabe.anwenden, Ergebnis 'zeiten'); ohne_hand: nur die automatische Rechnung (Kennwerte lernen)."""
    from . import bg_vorgabe
    from .vorkalk import NAHT_FELDER, VORSCHLAG, ag_status, naht_status
    bg = lesen(p.get("baugruppe"))
    n = anzahl if anzahl is not None else p.get("stueck")
    n = n if _zahl(n) and n > 0 else 0
    out = dict(eigen=0.0, fremd=0.0, einmal=0.0, einmal_fremd=0.0, einmal_gesamt=0.0, zeit_min=0.0, schweiss_min=0.0, naht_m={},
               zeilen=[], fehler=None, warnungen=[], richtwert=False, wiederverwendbar=0, verbrauch=0.0, serie=1.0,
               lose=1, serie_text="", variante="", inaktiv=[], reihenfolge=[])
    if bg is None:
        out["fehler"] = "Baugruppendaten fehlen"
        return out
    sf = struktur_fehler(bg)
    if sf:
        out["fehler"] = sf
        return out
    # Fertigungsvariante (bg_prozess, 01.12.2026): nur die Arbeitsgänge der übernommenen Variante; ohne bitgleich
    from . import bg_prozess
    bg, var, out["inaktiv"] = bg_prozess.anwenden(bg)
    out["variante"] = var["name"] if var else ""
    if var and not var.get("ob", True):          # Verputzen je Variante (01.12.2026)
        from . import bg_auto
        bg, t = bg_auto.ohne_oberflaeche(bg, tabellen)
        if t:
            out["variante_text"] = t
    out["reihenfolge"] = [x["text"] for x in bg_prozess.reihenfolge_pruefen(bg)]
    km = knoten_map(bg)
    s, out["serie_text"] = serie_faktor(bg, n)
    n_lose = lose(bg, n)
    out.update(serie=s, lose=n_lose)

    def kname(kid):
        return (km.get(kid) or {}).get("name") or "" if kid else ""

    posten = []         # Lohnanteile je Zeile für Bereiche und Vorgabe (bg_vorgabe.anwenden)
    fein = bg_vorgabe.fein(bg) or ohne_hand     # Einteilung der Bereiche (alte nur mit alten Bereichen von Hand)

    for nt in bg["naehte"]:
        f = faktor(bg, nt.get("knoten") or "")
        if f is None:
            out["warnungen"].append(f"Nahtgruppe {nt.get('nr') or ''}: Unterbaugruppe fehlt".replace("  ", " "))
            continue
        r = naht_rechnen(nt, tabellen, saetze)
        if s != 1.0:
            r = dict(r, zeit_min=r["zeit_min"] * s, kosten=(r["kosten"] - r["material"]) * s + r["material"])
        if r["fehlt"]:
            out["warnungen"].append(f"Nahtgruppe {nt.get('nr') or ''}: {r['fehlt']}".replace("  ", " "))
        out["richtwert"] |= r["richtwert"]
        v = nt.get("verfahren") or "?"
        out["naht_m"][v] = out["naht_m"].get(v, 0.0) + r["naht_m"] * f
        out["zeit_min"] += r["zeit_min"] * f
        out["schweiss_min"] += r["zeit_min"] * f
        out["eigen"] += r["kosten"] * f
        out["verbrauch"] += r["material"] * f
        lohn = (r["kosten"] - r["material"]) * f
        heft_min = 0.0 if r.get("hand") else _n(r.get("heft_min")) * s * f
        heft_eur = heft_min / 60 * _n(r["satz"])
        for b, m_, e_ in ((bg_vorgabe.HEFTEN, heft_min, heft_eur),
                          (bg_vorgabe.SCHWEISSEN, r["zeit_min"] * f - heft_min, lohn - heft_eur)):
            if m_ or e_:
                posten.append(dict(zeile=len(out["zeilen"]), bereich=b, stueck_min=m_, stueck_eur=e_, ruest_min=0.0,
                                   ruest_eur=0.0, satz_id=r.get("satz_id"), satz=r["satz"]))
        out["zeilen"].append(dict(art="Naht", id=nt.get("id"), name=f"Nahtgruppe {nt.get('nr') or ''}".strip(),
                                  knoten=kname(nt.get("knoten")), faktor=f, zeit_min=r["zeit_min"] * f,
                                  kosten=r["kosten"] * f, einmal=0.0, fremd=False, werte=r,
                                  vorschlag=any(naht_status(nt, x) == VORSCHLAG for x in NAHT_FELDER)))
    for ag in bg["arbeitsgaenge"]:
        f = faktor(bg, ag.get("knoten") or "")
        if f is None:
            out["warnungen"].append(f"{ag.get('name') or 'Arbeitsgang'}: Unterbaugruppe fehlt")
            continue
        # Automatik je Arbeitsgang (01.12.2026): ohne eigene Werte rechnet er mit den automatischen Werten
        from . import bg_auto
        ag, auto = bg_auto.anwenden(ag, bg, tabellen, saetze, mengen)
        if auto and not auto["hand"]:
            out["richtwert"] |= bool(auto["richtwert"] and auto["werte"])
        bezug_text = ""
        if mengen is not None and ag.get("bezug"):
            from . import bg_mengen
            wert, grund = bg_mengen.menge(ag, mengen.get(ag.get("knoten") or ""))
            if wert is not None:
                ag = dict(ag, menge=wert)
                bezug_text = grund or ""
            elif grund:         # Menge unbekannt: nicht als 1 oder alten Wert rechnen (nichts erfinden)
                out["warnungen"].append(f"{ag.get('name') or 'Arbeitsgang'}: Menge aus {grund}")
                ag = dict(ag, menge=0)
        r = arbeitsgang_rechnen(ag, saetze)
        if not r["fehlt"] and not (r["laufend"] or r["einmal"]) and (r["fremd"] or bg_prozess.gruppe(ag) in PREIS_PFLICHT
                                                                    or (auto and auto["fehlt"] and not auto["hand"])) \
                and not (ag.get("bezug") and mengen is not None and not _n(ag.get("menge"))):
            r = dict(r, fehlt=f"{ag.get('name') or 'Arbeitsgang'}: Zeit bzw. Preis fehlt (nicht mit 0 € gerechnet)"
                     + (f", automatisch: {auto['fehlt']}" if auto and auto["fehlt"] else ""))
        if s != 1.0 and not r["fremd"]:
            r = dict(r, laufend_min=r["laufend_min"] * s,
                     laufend=r["laufend"] - r["laufend_min"] * (1 - s) / 60 * _n(r.get("satz_lauf", r["satz"])))
        if n_lose > 1 and r["einmal_min"]:
            r = dict(r, einmal=r["einmal"] + r["einmal_min"] * (n_lose - 1) / 60 * _n(r.get("satz_ruest", r["satz"])),
                     einmal_min=r["einmal_min"] * n_lose)
        if r["fehlt"]:
            out["warnungen"].append(r["fehlt"])
        if r["umlage"] == UMLAGE_WIEDER and r["einmal"]:
            out["wiederverwendbar"] += 1
        einmal = r["einmal"] * r["umlage_faktor"]
        # Mindestbetrag (Untergrenze je Los, nicht zusätzlich) und Transport/Handling je Los (01.12.2026, Paket 2)
        extra = 0.0
        if _n(ag.get("mindestbetrag")) and n:
            je_los = r["laufend"] * f * n / n_lose
            auf = max(0.0, _n(ag["mindestbetrag"]) - je_los) * n_lose
            if auf:
                r = dict(r, mindest_auf=auf)
                extra += auf
        if _n(ag.get("transport_eur")):
            r = dict(r, transport=_n(ag["transport_eur"]) * n_lose)
            extra += r["transport"]
        einmal += extra
        st_text = preis_stand_text(ag)
        if st_text and "abgelaufen" in st_text:
            out["warnungen"].append(f"{ag.get('name') or 'Arbeitsgang'}: {st_text}")
        r = dict(r, rechenweg=rechenweg_ag(ag, r, bezug_text), preis_stand=st_text)
        if auto:
            r["auto"] = dict(text=auto["text"], fehlt=auto["fehlt"], hand=auto["hand"], richtwert=auto["richtwert"],
                             herkunft=bg_auto.herkunft(ag, auto))
            if not auto["hand"] and auto["text"]:
                r["rechenweg"] = f"automatisch: {auto['text']}; " + r["rechenweg"]
                if auto["richtwert"]:
                    r["richtwert"] = True
        out["einmal_gesamt"] += einmal
        je = r["laufend"] * f + (einmal / n if n else 0.0)
        out["zeit_min"] += r["laufend_min"] * f + (r["einmal_min"] * r["umlage_faktor"] / n if n else 0.0)
        out["einmal"] += einmal / n if n else 0.0
        if r["fremd"]:
            out["einmal_fremd"] += einmal / n if n else 0.0
        out["fremd" if r["fremd"] else "eigen"] += je
        if not r["fremd"] and (r["laufend_min"] or r["einmal_min"]):
            posten.append(dict(zeile=len(out["zeilen"]), bereich=bg_vorgabe.bereich(ag, fein),
                               stueck_min=r["laufend_min"] * f,
                               stueck_eur=r["laufend_min"] * f / 60 * _n(r.get("satz_lauf", r["satz"])),
                               ruest_min=r["einmal_min"] * r["umlage_faktor"],
                               ruest_eur=r["einmal_min"] / 60 * _n(r.get("satz_ruest", r["satz"])) * r["umlage_faktor"],
                               satz_id=ag.get("satz_id"), satz=r.get("satz_lauf", r["satz"])))
        out["zeilen"].append(dict(art="Arbeitsgang", id=ag.get("id"), name=ag.get("name") or "Arbeitsgang",
                                  knoten=kname(ag.get("knoten")), faktor=f, zeit_min=r["laufend_min"] * f,
                                  kosten=r["laufend"] * f, einmal=einmal, fremd=r["fremd"], werte=r,
                                  vorschlag=ag_status(ag) == VORSCHLAG, bereich=bg_vorgabe.bereich(ag, fein),
                                  vk_status=ag_status(ag)))
    return bg_vorgabe.anwenden(out, posten, bg, saetze, n, ohne_hand)


PREIS_QUELLEN = ("Richtwert", "Angebot", "Ist-Wert", "von Hand")      # Herkunft eines Preises/einer Zeit (Paket 2)


def _datum(t):
    import datetime
    try:
        return datetime.datetime.strptime(str(t).strip(), "%d.%m.%Y").date()
    except (TypeError, ValueError):
        return None


def preis_stand_text(ag, heute=None):
    """Herkunft und Stand des Preises eines Arbeitsgangs als Text ('' ohne Angaben): 'Angebot Lieferant A vom
    01.12.2026, gültig bis 31.12.2026' bzw. '… abgelaufen am …'."""
    import datetime
    q, lf = ag.get("preis_quelle"), str(ag.get("lieferant") or "").strip()
    dat, bis = str(ag.get("preis_datum") or "").strip(), str(ag.get("preis_gueltig_bis") or "").strip()
    if not (q or lf or dat or bis):
        return ""
    t = " ".join(x for x in (q or "Preis", lf, str(ag.get("angebot_nr") or "").strip()) if x)
    if dat:
        t += f" vom {dat}"
    b = _datum(bis)
    if b is not None and b < (heute or datetime.date.today()):
        t += f", abgelaufen am {bis}"
    elif bis:
        t += f", gültig bis {bis}"
    if ag.get("lieferzeit_tage"):
        t += f", Lieferzeit {_text(ag['lieferzeit_tage'])} Tage"
    return t


# Arbeitsgänge dieser Prozessgruppen brauchen eine Zeit oder einen Preis; ohne beides Warnung statt stiller 0 €
PREIS_PFLICHT = ("mechanik", "ob_vor", "oberflaeche")
KOSTENTEILE = ("Schweißen", "Arbeitsgänge", "Einmalkosten (umgelegt)", "Fremdleistung", "Schweißzusatz und Gas")


def kostenaufteilung(r):
    """Kosten je Baugruppe aus rechnen() nach KOSTENTEILE (Kostenbalken, D2): [(Bezeichnung, €)]; Summe = eigen + fremd.
    Schweißzusatz und Gas (P5) nur, wenn sie etwas kosten."""
    vb = r.get("verbrauch") or 0.0
    schweissen = sum(z["kosten"] for z in r["zeilen"] if z["art"] == "Naht") - vb
    arbeit = sum(z["kosten"] for z in r["zeilen"] if z["art"] == "Arbeitsgang" and not z["fremd"])
    fremd = r["fremd"] - r["einmal_fremd"]
    teile = list(zip(KOSTENTEILE, (schweissen, arbeit, r["einmal"], fremd, vb)))
    return teile if vb else teile[:4]


def groesste_posten(r, n=3):
    """Die n teuersten Zeilen (Nahtgruppe, Arbeitsgang) je Baugruppe inkl. umgelegter Einmalkosten: [(Name, €)]."""
    anteil = r["einmal"] / r["einmal_gesamt"] if r["einmal_gesamt"] else 0.0
    posten = [(z["name"], z["kosten"] + z["einmal"] * anteil) for z in r["zeilen"]]
    return sorted((x for x in posten if x[1] > 0), key=lambda x: -x[1])[:n]


SPALT_MAX = 2.0     # mm: größerer Spalt einer Naht -> Warnung (Einstellung schweiss_spalt_max, Patrick 26.10.2026)


def spalt_zu_gross(bg):
    """Text, wenn eine Nahtgruppe oder ein Vorschlag einen Spalt über SPALT_MAX hat (Konstruktion prüfen), sonst None."""
    for liste, titel in ((bg.get("naehte") or (), "Nahtgruppe"), (bg.get("vorschlaege") or (), "Nahtvorschlag")):
        for x in liste:
            if _zahl(x.get("spalt")) and x["spalt"] > SPALT_MAX + 1e-9:
                nr = f" {x['nr']}" if x.get("nr") else ""
                return (f"{titel}{nr}: Spalt {_text(round(x['spalt'], 1))} mm zwischen den Teilen (über "
                        f"{_text(SPALT_MAX)} mm), Konstruktion prüfen")
    return None


def ohne_naht(bg):
    """Teile der Baugruppe ohne Naht zu einem anderen Teil (STEP-Import, bg['ohne_naht'] = [{koerper, name}]),
    solange keine Nahtgruppe oder kein Vorschlag sie enthält und keine Nahtgruppe von Hand (ohne Körper) da ist:
    [Name]."""
    lose = [x for x in bg.get("ohne_naht") or () if isinstance(x, dict) and x.get("koerper")]
    if not lose or any(not n.get("koerper") for n in bg.get("naehte") or ()):
        return []
    mit = {str(k) for n in bg.get("naehte") or () for k in n.get("koerper") or ()}
    mit |= {str(k) for v in bg.get("vorschlaege") or () for paar in v.get("teile") or ()
            if isinstance(paar, (list, tuple)) for k in paar}
    return [str(x.get("name") or x["koerper"]) for x in lose if str(x["koerper"]) not in mit]


def status(p, w, positionen=None):
    """Status einer Baugruppen-Position (wie rechnen.status): FEHLER, WARNUNG, HINWEIS oder OK."""
    if not _zahl(p.get("stueck")) or p["stueck"] < 1:
        return "FEHLER: Stückzahl fehlt (Anzahl Baugruppen)"
    df = daten_fehler(p.get("baugruppe"))
    if df:
        return "FEHLER: " + df
    bg = lesen(p.get("baugruppe"))
    sf = struktur_fehler(bg)
    if sf:
        return "FEHLER: " + sf
    for liste, titel in ((bg["naehte"], "Nahtgruppe"), (bg["arbeitsgaenge"], "Arbeitsgang")):
        for x in liste:
            for feld in ("laenge", "anzahl", "mass", "zeit_hand", "heftpunkte", "zeit_min", "ruest_min", "menge",
                         "kosten_einheit", "einmal_eur", "satz", "anteil"):
                if _zahl(x.get(feld)) and x[feld] < 0:
                    return f"FEHLER: {titel} {x.get('nr') or x.get('name') or ''}: negativer Wert".replace("  ", " ")
    r = rechnen(p, (w or {}).get("bg_tabellen") or {}, (w or {}).get("saetze") or {})
    if r["fehler"]:
        return "FEHLER: " + r["fehler"]
    if r["warnungen"]:
        return "WARNUNG: " + r["warnungen"][0]
    if positionen is not None:
        from . import steckverbindung
        sf = steckverbindung.fehler(bg, positionen, teile(positionen, bg["id"]))
        if sf:
            return "FEHLER: " + sf
        from . import bg_vorgabe
        pauschal = any(bg_vorgabe.schnell(bg).values())
        if not teile(positionen, bg["id"]):
            if not pauschal:        # Schnellkalkulation: Material/Zukauf pauschal statt Einzelteilen (12.11.2026)
                return "WARNUNG: Baugruppe ohne Einzelteile"
        elif pauschal:
            return "WARNUNG: Material/Zukauf pauschal und Einzelteile – doppelt gerechnet?"
        for i, q in enumerate(positionen):
            t = teil_pruefen(q, positionen) if not ist_baugruppe(q) and zuordnung(q)[0] == bg["id"] else None
            if t:
                return f"WARNUNG: Pos. {q.get('pos') or i + 1}: {t}"
        doppelt = doppelt_schweissen(p, positionen)
        if doppelt:
            return "WARNUNG: " + doppelt
        from . import bg_prozess
        doppelt = bg_prozess.doppelt(bg, positionen, (w or {}).get("bg_tabellen") or {})
        if doppelt:
            return "WARNUNG: " + doppelt
    spalt = spalt_zu_gross(bg) or nicht_erreichbar(bg)
    if spalt:
        return "WARNUNG: " + spalt
    lose = ohne_naht(bg)
    if lose:
        return f"WARNUNG: ohne Naht zu einem anderen Teil: {', '.join(lose[:3])}{' …' if len(lose) > 3 else ''} – lose?"
    from . import bg_vorgabe
    if not bg["naehte"] and not bg["arbeitsgaenge"] and not bg_vorgabe.hat_vorgabe(bg):
        return "HINWEIS: keine Nahtgruppen und Arbeitsgänge"
    from .vorkalk import offen
    n = offen(bg)
    if n:
        return f"HINWEIS: {n} Vorschl{'ag' if n == 1 else 'äge'} der Vorkalkulation offen (prüfen und bestätigen)"
    sp = next((n for n in bg["naehte"] if spalt_offen(n)), None)
    if sp:
        return (f"HINWEIS: Nahtgruppe {sp.get('nr') or ''}: Spalt {_text(sp['spalt'])} mm eingerechnet (a + Spalt), "
                "bitte bestätigen").replace("  ", " ")
    if r["richtwert"]:
        return "HINWEIS: Schweißzeit aus ungeprüften Richtwerten"
    regel = next((n for n in bg["naehte"] if regel_offen(n)), None)
    if regel:
        return f"HINWEIS: Nahtgruppe {regel.get('nr') or ''}: a-Maß nach Regel, bitte bestätigen".replace("  ", " ")
    if r["wiederverwendbar"]:
        return "HINWEIS: wiederverwendbare Vorrichtung nicht berechnet"
    return "OK"


def doppelt_schweissen(p, positionen):
    """Text, wenn die Baugruppe Nahtgruppen hat und eines ihrer Teile zusätzlich die Zusatzarbeit Schweißen trägt."""
    bg = lesen(p.get("baugruppe"))
    if not bg or not bg["naehte"]:
        return None
    from .stammdaten import ZUSATZ_SCHWEISSEN
    for j in teile(positionen, bg["id"]):
        q = positionen[j]
        try:
            liste = json.loads(q.get("zusatz") or "[]")
        except (TypeError, ValueError):
            continue
        if any(isinstance(e, dict) and e.get("name") == ZUSATZ_SCHWEISSEN for e in liste):
            return f"Pos. {q.get('pos') or j + 1} hat zusätzlich Zusatzarbeit Schweißen (doppelt?)"
    return None


STAMM_WAHL = (("stueckliste", "Stückliste im Angebot zeigen",
               "Unter der Angebotszeile der Baugruppe die Einzelteile auflisten (ohne Preise)"),
              ("einmal_getrennt", "Einmalkosten als eigene Zeile im Angebot",
               "Rüsten und Vorrichtungen der Baugruppe nicht in den Stückpreis umlegen, sondern einmalig ausweisen"))


def zeile_angebot(p):
    """Text der Angebotszeile einer Baugruppe (eine Zeile je Baugruppe, Plan-Freigabe 7a): Name, darunter Zeichnung
    mit Revision, Werkstoff, Oberfläche und Beschreibung aus den Stammdaten der Baugruppe."""
    bg = lesen(p.get("baugruppe")) or {}
    st = bg.get("stamm") or {}
    zeilen = [f"Schweißbaugruppe {name(p, bg)}"]
    if st.get("zeichnung"):
        zeilen.append(f"Zeichnung {st['zeichnung']}" + (f" Rev. {st['revision']}" if st.get("revision") else ""))
    for n in ("werkstoff", "oberflaeche", "beschreibung"):
        if str(st.get(n) or "").strip():
            zeilen.append(str(st[n]).strip())
    zeilen += ausfuehrung_zeilen(bg)
    return "\n".join(zeilen)


def ausfuehrung_zeilen(bg):
    """Kundentext der übernommenen Fertigungsvariante (Patrick 01.12.2026): 'Ausführung: geschweißt + Oberfläche' und,
    wenn die Variante eine Oberfläche hat, die Oberflächenangaben aus den Stammdaten in einer Zeile. Ohne Variante
    leer (Angebotstext wie bisher)."""
    from . import bg_prozess
    v = bg_prozess.gewaehlt(bg)
    if not v:
        return []
    out = ["Ausführung: " + re.sub(r"^[A-D] – ", "", v["name"])]
    st = (bg or {}).get("stamm") or {}
    if v.get("ob", True):
        ob = [str(st.get(n) or "").strip() for n in ("ob_verfahren", "ob_ral", "ob_glanz", "ob_spez")]
        if st.get("ob_schicht") not in (None, ""):
            ob.append(f"{st['ob_schicht']} µm")
        if any(ob):
            out.append("Oberfläche: " + ", ".join(x for x in ob if x))
    return out


def stamm_wahl(p, n):
    """Häkchen aus den Stammdaten der Baugruppe: 'stueckliste' (Einzelteile im Angebot zeigen), 'einmal_getrennt'
    (Einmalkosten als eigene Zeile)."""
    return bool(((lesen(p.get("baugruppe")) or {}).get("stamm") or {}).get(n))


def text_angebot(p):
    """Zeile der Baugruppen-Position im Angebot (Satzteil): 'Schweißen und Fertigung der Baugruppe'."""
    bg = lesen(p.get("baugruppe")) or {}
    st = bg.get("stamm") or {}
    zeilen = ["Schweißen und Fertigung der Baugruppe"]
    if st.get("zeichnung"):
        zeilen.append(f"Zeichnung {st['zeichnung']}" + (f" Rev. {st['revision']}" if st.get("revision") else ""))
    zeilen += ausfuehrung_zeilen(bg)
    return "\n".join(zeilen)


# ------------------------------------------------------------------ Richtwerte (Knopf 'Richtwerte laden')
# Herleitung statt Erfahrungszahlen: Lichtbogenzeit = Nahtvolumen × Dichte ÷ Abschmelzleistung. Nahtquerschnitt
# Kehlnaht = a² × 1,1 (Nahtüberhöhung), Stumpf-/Ecknaht (V-Naht 60°, Spalt 1,5 mm, ab 3 mm) = (t² × tan 30° +
# 1,5 × t) × 1,1, bis 3 mm I-Naht = 1,5 × t × 1,1. Abschmelzleistungen sind übliche Handwerte je Verfahren und
# müssen an die eigene Fertigung angepasst werden (Status 'Richtwert').
RICHT_VERFAHREN = (
    # Verfahren, Bezeichnung, Abschmelzleistung kg/h, Dichte kg/dm³, Lichtbogenzeitfaktor %, Heftpunkt s
    ("MAG", "Metall-Aktivgas (Stahl), Hand", 3.5, 7.85, 35, 8),
    ("MIG", "Metall-Inertgas (Aluminium), Hand", 2.0, 2.70, 30, 8),
    ("WIG", "Wolfram-Inertgas, Hand", 0.8, 7.85, 30, 10),
    ("E-Hand", "Lichtbogenhandschweißen mit Stabelektrode", 1.5, 7.85, 25, 12),
    ("Roboter MAG", "Roboterschweißen MAG", 5.0, 7.85, 70, 0),
)
RICHT_MASSE = {"Kehlnaht": (2, 3, 4, 5, 6, 8, 10), "Stumpfnaht": (2, 3, 4, 5, 6, 8, 10, 12, 15, 20),
               "Ecknaht": (2, 3, 4, 5, 6, 8, 10)}
RICHT_FAKTOREN = (("Schweißlage", "PA", 1.0), ("Schweißlage", "PB", 1.0), ("Schweißlage", "PC", 1.2),
                  ("Schweißlage", "PD", 1.4), ("Schweißlage", "PE", 1.6), ("Schweißlage", "PF", 1.3),
                  ("Schweißlage", "PG", 1.1), ("Zugänglichkeit", "gut", 1.0), ("Zugänglichkeit", "eingeschränkt", 1.25),
                  ("Zugänglichkeit", "schlecht", 1.6), ("Qualität", "normal", 1.0), ("Qualität", "erhöht", 1.2),
                  ("Qualität", "Sichtnaht", 1.4),
                  # Werkstoff (Plan 28.10.2026): Edelstahl langsamer (Wärmeeinbringung, Anlauffarben), Aluminium
                  # steckt schon in den MIG-Kennwerten
                  ("Werkstoff", "Stahl", 1.0), ("Werkstoff", "Edelstahl", 1.3), ("Werkstoff", "Aluminium", 1.0))


def nahtquerschnitt(nahtart, mass):
    """Nahtquerschnitt [mm²] für die Richtwerte (siehe oben)."""
    if nahtart == "Kehlnaht":
        return mass * mass * 1.1
    if mass <= 3:
        return 1.5 * mass * 1.1
    return (mass * mass * math.tan(math.radians(30)) + 1.5 * mass) * 1.1


# Abschmelzleistung nach Nahtgröße (Plan 10.11.2026, G3): kleine Nähte werden mit weniger Strom geschweißt und
# schmelzen langsamer ab, dicke schneller. Faktor auf die Abschmelzleistung des Verfahrens nach dem Nahtquerschnitt
# (Kehlnaht a3 ≈ 10 mm², a4 ≈ 18 mm², a6 ≈ 40 mm²): MAG 3,5 kg/h → a3 2,5 / a4 3,0 / a5–a6 3,5 / ab a8 4,0 kg/h.
ABSCHMELZ_STAFFEL = ((10.0, 2.5 / 3.5), (18.0, 3.0 / 3.5), (40.0, 1.0), (None, 4.0 / 3.5))


def abschmelz_faktor(querschnitt):
    """Faktor auf die Abschmelzleistung eines Verfahrens für einen Nahtquerschnitt [mm²] (ABSCHMELZ_STAFFEL)."""
    for bis, f in ABSCHMELZ_STAFFEL:
        if bis is None or querschnitt <= bis + 1e-9:
            return f
    return 1.0


def _kennwert_richt(v, kg_h, dichte, art, m, staffel):
    q = nahtquerschnitt(art, m)
    f = abschmelz_faktor(q) if staffel else 1.0
    kg_m = q * dichte / 1000                                   # mm² × kg/dm³ / 1000 = kg je m
    return dict(verfahren=v, nahtart=art, mass_bis=m, min_m=round(kg_m / (kg_h * f) * 60, 2), status="Richtwert",
                bemerkung=f"hergeleitet: {_text(round(q, 1))} mm² × {_text(dichte)} kg/dm³ ÷ "
                          f"{_text(round(kg_h * f, 2))} kg/h" + (" (nach Nahtgröße gestaffelt)" if staffel else ""))


def richtwerte(staffel=True):
    """Zeilen für Schweißverfahren, Schweiß-Kennwerte und Schweiß-Faktoren mit Status 'Richtwert'. staffel:
    Abschmelzleistung nach Nahtgröße (ABSCHMELZ_STAFFEL, Plan 10.11.2026); False = eine Leistung je Verfahren (Stand
    bis 0.9.277, für den Vergleich mit alten Richtwerten)."""
    verfahren, kennwerte, faktoren = [], [], []
    for v, bez, kg_h, dichte, lb, heft in RICHT_VERFAHREN:
        verfahren.append(dict(verfahren=v, bezeichnung=bez, satz_id="Schweißen", lichtbogen=lb, heft_s=heft or None,
                              aktiv="ja", status="Richtwert",
                              bemerkung=f"Richtwert: Abschmelzleistung {_text(kg_h)} kg/h, Lichtbogenzeit {lb} % "
                                        "der Arbeitszeit, bitte an die eigene Fertigung anpassen"))
        for art, masse in RICHT_MASSE.items():
            for m in masse:
                kennwerte.append(_kennwert_richt(v, kg_h, dichte, art, m, staffel))
    for art, wert, f in RICHT_FAKTOREN:
        faktoren.append(dict(art=art, wert=wert, faktor=f, status="Richtwert",
                             bemerkung=(LAGEN.get(wert, "") + ", " if wert in LAGEN else "") + "Richtwert"))
    from .vorkalk import richtwerte as regeln
    return dict(schweissverfahren=verfahren, schweiss_kennwerte=kennwerte, schweiss_faktoren=faktoren,
                schweiss_regeln=regeln())


def kennwerte_staffelbar(tabellen):
    """Kennwert-Zeilen der Stammdaten, die noch unverändert auf dem alten Richtwert (eine Abschmelzleistung je
    Verfahren) stehen und mit der Staffel nach Nahtgröße einen anderen Wert bekämen: [(Zeile, min/m neu, Bemerkung
    neu)]. Von Hand geänderte oder bestätigte Zeilen (Status nicht 'Richtwert' oder anderer Wert) sind nie dabei."""
    alt = {tuple(z[k] for k in SCHLUESSEL["schweiss_kennwerte"]): z for z in richtwerte(False)["schweiss_kennwerte"]}
    neu = {tuple(z[k] for k in SCHLUESSEL["schweiss_kennwerte"]): z for z in richtwerte(True)["schweiss_kennwerte"]}
    out = []
    for z in tabellen.get("schweiss_kennwerte") or ():
        schl = tuple(z.get(k) for k in SCHLUESSEL["schweiss_kennwerte"])
        a, n = alt.get(schl), neu.get(schl)
        if a and n and z.get("status") == "Richtwert" and _zahl(z.get("min_m")) \
                and abs(z["min_m"] - a["min_m"]) < 0.005 and abs(n["min_m"] - a["min_m"]) >= 0.005:
            out.append((z, n["min_m"], n["bemerkung"]))
    return out


SCHLUESSEL = {"schweissverfahren": ("verfahren",), "schweiss_kennwerte": ("verfahren", "nahtart", "mass_bis"),
              "schweiss_faktoren": ("art", "wert"), "schweiss_regeln": ("art", "wert")}


def richtwerte_fehlend(tabellen):
    """Richtwert-Zeilen, die in den Stammdaten noch fehlen (gleicher Schlüssel = vorhanden, wird nie geändert)."""
    out = {}
    for name, zeilen in richtwerte().items():
        da = {tuple(z.get(k) for k in SCHLUESSEL[name]) for z in tabellen.get(name) or ()}
        out[name] = [z for z in zeilen if tuple(z.get(k) for k in SCHLUESSEL[name]) not in da]
    return out


def arbeitsgang_vorlage(z):
    """Arbeitsgang aus einer Zusatzarbeit der Stammdaten (Katalog): Name, Stundensatz-ID oder eigener Satz, Zeit je
    Einheit in min, Kosten je Einheit (Festpreis bei €/Stück, €/kg, €/m², €/m, dazu Material; die Menge in kg, m² bzw.
    m trägt man im Arbeitsgang ein), Einmalbetrag bei €/Angebot, Fremdleistung. Werte, die die Zusatzarbeit nicht hat,
    bleiben leer; s/Stück (Laserzeit) gibt es an der Baugruppe nicht."""
    from .stammdaten import ZEITEINHEITEN
    ag = dict(id=neue_id(), name=z.get("name"), umlage=UMLAGE_AUFTRAG, fremd=z.get("fremd") == "ja" or None,
              vorlage=z.get("name"))
    if z.get("satz_id"):
        ag["satz_id"] = z["satz_id"]
    elif _zahl(z.get("satz")):
        ag["satz"] = z["satz"]
    if _zahl(z.get("zeit")) and z["zeit"] > 0:
        ag["zeit_min"] = round(z["zeit"] * ZEITEINHEITEN.get(z.get("zeit_einheit") or "s", 1) / 60, 4)
    preis = z.get("preis") if _zahl(z.get("preis")) else 0
    kosten = (preis if z.get("art") in ("€/Stück", "€/kg", "€/m²", "€/m") else 0) + _n(z.get("material"))
    if kosten:
        ag["kosten_einheit"] = kosten
    if z.get("art") == "€/Angebot" and preis:
        ag["einmal_eur"] = preis
    from .bg_mengen import BEZUG_ART
    if z.get("art") in BEZUG_ART:          # Menge aus den Einzelteilen (Plan 28.10.2026, Schritt 1)
        ag["bezug"] = BEZUG_ART[z["art"]]
    return {k: v for k, v in ag.items() if v is not None}


# ------------------------------------------------------------------ Vorlagen (P1) und Kopie in ein anderes Angebot (P7)
def vorlage_aus(bg):
    """Vorlage einer Baugruppe: Stammdaten, Unterbaugruppen, Nahtgruppen und Arbeitsgänge ohne Einzelteile, ohne
    gemerkte Kennwerte (beim Einsetzen gelten die aktuellen Stammdaten) und ohne Nahtkandidaten aus STEP."""
    out = json.loads(speichern(bg))
    out.pop("vorschlaege", None)
    out.pop("id", None)
    out.pop("vorlage", None)
    out.pop("preis_hand", None)         # Preis von Hand gilt fürs Angebot, nicht für die Vorlage
    if isinstance(out.get("vorgabe"), dict):
        for f in ("am", "auto_damals"):
            out["vorgabe"].pop(f, None)
    for n in out["naehte"]:
        n.pop("stand", None)
    return out


def vorlage_inhalt(v):
    """Kurztext einer Vorlage für die Auswahl: Anzahl Unterbaugruppen, Nahtgruppen, Arbeitsgänge."""
    teile = [(len(v.get("knoten") or ()), "Unterbaugruppe", "Unterbaugruppen"),
             (len(v.get("naehte") or ()), "Nahtgruppe", "Nahtgruppen"),
             (len(v.get("arbeitsgaenge") or ()), "Arbeitsgang", "Arbeitsgänge")]
    t = ", ".join(f"{n} {e if n == 1 else m}" for n, e, m in teile)
    from . import bg_vorgabe
    if bg_vorgabe.hat_vorgabe(v):
        t += ", Zeitvorgabe"
    kf = bg_vorgabe.komplex(v)[0]
    if abs(kf - 1) > 1e-9:
        t += f", Komplexität × {kf:g}".replace(".", ",")
    return t


ABLAUF = ("vorgabe", "komplex", "schnell")     # Ablauf-Vorlage (12.11.2026): Zeiten zusätzlich zu den Arbeitsgängen


def vorlage_einsetzen(bg, v, name=None, nur_ablauf=False):
    """Vorlage v in die Baugruppe bg übernehmen (Kennung von bg bleibt, damit zugeordnete Teile dabei bleiben; Nahtkandidaten
    aus STEP bleiben). Ergebnis: Kennungen der Unterbaugruppen der Vorlage (Teile und Kandidaten in anderen
    Unterbaugruppen kommen an die Baugruppe). name = Name der Vorlage (Verlauf in der Nachkalkulation, D5).
    Zeitvorgabe, Komplexitätsfaktor und Schnellkalkulation kommen mit (Ablauf-Vorlage); nur_ablauf = nur
    Arbeitsgänge und diese Zeiten, Struktur und Nahtgruppen bleiben."""
    v = json.loads(json.dumps(v))
    if name:
        bg["vorlage"] = name
    for f in ABLAUF:                    # Zeitvorgabe, Komplexität, Schnellkalkulation: aus der Vorlage oder weg
        if isinstance(v.get(f), dict) and v[f]:
            bg[f] = v[f]
        else:
            bg.pop(f, None)
    if nur_ablauf:                      # nur Arbeitsgänge und Zeiten; Struktur, Nahtgruppen und Stammdaten bleiben
        bg["arbeitsgaenge"][:] = [x for x in v.get("arbeitsgaenge") or () if isinstance(x, dict)]
        return {k["id"] for k in bg["knoten"] if k.get("id")}
    bg["stamm"] = v.get("stamm") if isinstance(v.get("stamm"), dict) else {}
    for liste in ("knoten", "arbeitsgaenge", "naehte"):
        bg[liste][:] = [x for x in v.get(liste) or () if isinstance(x, dict)]     # gleiche Liste (Tabellen im Editor)
    for n in bg["naehte"]:
        n.pop("stand", None)
    knoten = {k["id"] for k in bg["knoten"] if k.get("id")}
    for v in bg.get("vorschlaege") or ():           # Nahtkandidaten aus STEP bleiben, ohne alte Unterbaugruppe
        if v.get("knoten") and v["knoten"] not in knoten:
            v["knoten"] = ""
    return knoten


def kopie(positionen, bg_id, pos_start=10, schritt=10):
    """Baugruppe bg_id mit ihren Einzelteilen für ein anderes Angebot (P7): neue Kennung der Baugruppe, Zuordnung der
    Teile umgeschrieben, Pos.-Nummern ab pos_start in der Reihenfolge des Angebots. Ergebnis: [(alte Position,
    neue Werte)] (Baugruppe zuerst) oder [] ohne lesbare Baugruppe."""
    alle = baugruppen(positionen)
    if bg_id not in alle:
        return []
    i, bg = alle[bg_id]
    neu_id = neue_id()
    bg = json.loads(speichern(bg))
    bg["id"] = neu_id
    out = [(positionen[i], dict(positionen[i], baugruppe=speichern(bg)))]
    for j in teile(positionen, bg_id):
        q = positionen[j]
        out.append((q, dict(q, bg_knoten=zuordnung_text(neu_id, zuordnung(q)[1] or ""))))
    for n, (_, w) in enumerate(out):
        w["pos"] = pos_start + n * schritt
        for f in ("id", "angebot_id", "nr"):
            w.pop(f, None)
    return out
