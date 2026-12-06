"""Alternativpositionen im Angebot (C-2026-007, Entwicklungsauftrag Patrick 05.12.2026, Freigabe „Alle Empfehlungen“).

Zu einer Angebotsposition (Hauptposition) beliebig viele Alternativen „10A“, „10B“ … mit eigener, vollständiger
Kalkulation. Ohne Qt; Oberfläche in alternativen_dialog.py.

Datenmodell (E1): jede Alternative ist eine eigene Zeile in der Tabelle positionen, eine vollständige Kopie der
Hauptposition mit 3D-Netz, Technik, Zusatzarbeiten, Zukauf … (keine gemeinsam genutzten Daten). Hauptposition und
Alternativen tragen dieselbe Gruppe (alt_gruppe, Text, überlebt Kopie, Fassung und Abgleich); alt_kennung leer =
Hauptposition, sonst „A“, „B“ …. Alternativen sind nie aktiv (angebot.aktiv): sie liegen nicht auf den Stangen,
gehen nicht in die Kalkulation und nicht in die Angebotssumme. db.positionen liefert sie nur mit mit_alternativen=True;
die Hauptliste (ohne Alternativen) ist die einzige Liste für Schnittplan und Kalkulation, ihr Index passt zum
gespeicherten Schnittplan.

Rechenweg (E2, „Austauschlauf“): das Angebot genau so, als hätte der Kunde die Alternative statt der Hauptposition
gewählt – Hauptliste, an der Stelle der Hauptposition die Alternative, dann Fracht, rechnen.optimieren,
rechnen.kalkulation und der Preis wie im Angebots-PDF (ausgabe.angebot). Keine zweite Kalkulationslogik. Das Ergebnis
steht mit Prüfsumme (kennung) in alt_ergebnis: gleiche Eingaben = kein neuer Lauf; jede kalkulationsrelevante
Änderung (Angebot, Position, Stammdaten, Einstellungen) macht es veraltet. In einer Fassung bleibt es so, wie es
verschickt wurde.

Geometrie (E10, GRUNDREGEL Konturen 100 % wie STEP): Kopie übernimmt Netz und STEP-Werte unverändert; eine andere
Außenabmessung macht die Alternative „nur kalkuliert“ (Feld geometrie), Konturen werden nie skaliert oder verschoben.
"""
import json
import uuid

from . import ausgabe, rechnen, staffeln
from .zahlen import jetzt_text
from .angebot import ALT_FELDER, POSITIONEN, ist_alternative, ist_baugruppe

# Zustände der Alternative (E6); Hauptposition = alt_kennung leer
OFFEN, AUSGEWAEHLT, ABGELEHNT, INAKTIV, ERSETZT = "offen", "ausgewählt", "abgelehnt", "inaktiv", "ersetzt"
STATUS = (OFFEN, AUSGEWAEHLT, ABGELEHNT, INAKTIV)       # von Hand wählbar; ERSETZT setzt nur die Übernahme
STATUS_NAME = {OFFEN: "Alternative", AUSGEWAEHLT: "Ausgewählte Alternative", ABGELEHNT: "Abgelehnte Alternative",
               INAKTIV: "Inaktive Alternative", ERSETZT: "Ersetzte Hauptposition"}
IM_ANGEBOT = (OFFEN, AUSGEWAEHLT)       # nur diese erscheinen im Angebots-PDF (E4)
VERSION = 1                              # Rechenweg des Austauschlaufs; höher = alle Ergebnisse veraltet
# Vorgänge, in denen ein Angebot schon beim Kunden ist: Übernahme nur in einer neuen Fassung (E5)
VERSCHICKT = ("Verschickt", "Beauftragt", "Abgelehnt")
# Felder, deren Ausgangswert beim Erstellen festgehalten und deren Änderung protokolliert wird (Abschnitt 8)
VERGLEICH = (("profil_id", "Abmessung"), ("werkstoff_id", "Werkstoff"), ("oberflaeche", "Oberfläche"),
             ("laenge", "Länge [mm]"), ("stueck", "Stückzahl"), ("art", "Positionsart"),
             ("material_herkunft", "Material"), ("preis_m", "Materialpreis [€/m]"), ("maschine", "Maschine"),
             ("zusatz", "Zusatzarbeiten"), ("zukauf", "Zukaufteile"), ("schneidweg", "Schneidweg [mm]"),
             ("einstiche", "Einstiche"), ("qualitaet", "Qualitätsstufe"), ("schnittqualitaet", "Schnittqualität"),
             ("geometrie", "Geometrie"))
_TITEL = {f.name: f.titel for f in POSITIONEN.felder}
_OHNE = ("id", "angebot_id", "nr", "zeile", "uid")      # gehören nicht zum Inhalt einer Position


class AlternativeFehler(ValueError):
    """Aktion mit einer Alternative nicht möglich (Text für den Benutzer)."""


def _txt(w):
    return "" if w is None else str(w).strip()


# ------------------------------------------------------------------ Kennungen und Gruppen
def kennung_text(n):
    """0 -> 'A', 25 -> 'Z', 26 -> 'AA' … (beliebig viele Alternativen je Position)."""
    out = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def _kennung_index(k):
    n = 0
    for c in k:
        n = n * 26 + ord(c) - 64
    return n - 1


def naechste_kennung(vorhanden):
    """Erste freie Kennung hinter der höchsten vorhandenen ('A', 'B' -> 'C'; nie eine gelöschte wiederverwenden,
    solange eine spätere existiert)."""
    idx = [_kennung_index(k) for k in vorhanden if k and k.isalpha() and k.isupper()]
    return kennung_text(max(idx) + 1 if idx else 0)


def neue_gruppe():
    return uuid.uuid4().hex[:12]


def nummer(p):
    """Anzeige der Positionsnummer: '10' bzw. '10A'."""
    pos = p.get("pos")
    pos = str(int(pos)) if isinstance(pos, (int, float)) and float(pos).is_integer() else _txt(pos)
    return pos + _txt(p.get("alt_kennung"))


def trennen(positionen):
    """(Hauptliste ohne Alternativen, Alternativen) aus einer Liste mit Alternativen (Reihenfolge bleibt)."""
    return [p for p in positionen if not ist_alternative(p)], [p for p in positionen if ist_alternative(p)]


def von(haupt, alle):
    """Alternativen der Hauptposition haupt aus alle (Liste mit Alternativen), nach Kennung sortiert."""
    g = _txt((haupt or {}).get("alt_gruppe"))
    if not g:
        return []
    out = [p for p in alle if ist_alternative(p) and _txt(p.get("alt_gruppe")) == g]
    return sorted(out, key=lambda p: (len(p["alt_kennung"]), p["alt_kennung"]))


def haupt_von(alt, alle):
    """Hauptposition einer Alternative (gleiche Gruppe, ohne Kennung) oder None."""
    g = _txt((alt or {}).get("alt_gruppe"))
    return next((p for p in alle if g and not ist_alternative(p) and _txt(p.get("alt_gruppe")) == g), None)


def erlaubt(p):
    """None, wenn zur Position Alternativen angelegt werden dürfen, sonst der Grund (E7: zuerst Einzelpositionen;
    ganze Sätze und Schweißbaugruppen folgen in einem eigenen Paket)."""
    if p is None:
        return "Position nicht gefunden."
    if ist_alternative(p):
        return None                     # Alternative duplizieren
    if ist_baugruppe(p) or _txt(p.get("bg_knoten")):
        return "Alternativen für Schweißbaugruppen und ihre Teile folgen in einem späteren Paket."
    if _txt(p.get("satz")):
        return "Alternativen für Positionen eines Satzes folgen in einem späteren Paket."
    if p.get("muster") == "ja":
        return "Ein Musterteil hat keinen eigenen Preis; bitte die Serienposition verwenden."
    return None


def status(p):
    """Zustand: None für eine Hauptposition, sonst einer aus STATUS bzw. ERSETZT (leer = offen)."""
    if not ist_alternative(p):
        return None
    s = _txt(p.get("alt_status"))
    return s if s in STATUS + (ERSETZT,) else OFFEN


def im_angebot(p):
    """Alternative erscheint im Angebot/PDF (offen oder ausgewählt)."""
    return ist_alternative(p) and status(p) in IM_ANGEBOT


def ausgewaehlt_offen(alle):
    """[(Alternative, Hauptposition)] mit Status „ausgewählt“, die noch nicht als Hauptposition übernommen sind
    (Kundenentscheidung steht, Summe, Schnittplan und Auftrag rechnen aber noch mit der Hauptposition; E5)."""
    return [(a, haupt_von(a, alle)) for a in alle if ist_alternative(a) and status(a) == AUSGEWAEHLT
            and haupt_von(a, alle) is not None]


def auswahl_hinweis(db, angebot_id):
    """Text für Beauftragen/Auftrag/Check, wenn eine ausgewählte Alternative nicht übernommen ist, sonst ""."""
    offen = ausgewaehlt_offen(alle(db, angebot_id))
    if not offen:
        return ""
    nrn = ", ".join(nummer(a) for a, _ in offen[:6]) + (" …" if len(offen) > 6 else "")
    return (f"Alternative {nrn} ist ausgewählt, aber nicht als Hauptposition übernommen – Summe, Schnittplan und "
            "Auftrag rechnen mit der bisherigen Ausführung")


# ------------------------------------------------------------------ Protokoll (Abschnitt 8)
def protokoll(p):
    """dict(ausgang {Feld: Wert der Hauptposition beim Erstellen}, quelle, erstellt, wer, aenderungen [...])."""
    try:
        d = json.loads((p or {}).get("alt_protokoll") or "{}")
    except (TypeError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    d.setdefault("ausgang", {})
    d.setdefault("aenderungen", [])
    return d


def protokoll_neu(quelle, wer=""):
    return json.dumps(dict(ausgang={f: quelle.get(f) for f, _ in VERGLEICH}, quelle=nummer(quelle),
                           erstellt=jetzt_text(), wer=wer or "", aenderungen=[]), ensure_ascii=False)


def protokoll_mit(p, aenderungen, wer=""):
    """alt_protokoll mit den Änderungen [(Feld, alt, neu)] angehängt (Zeitpunkt, Benutzer, Rechenweg-Version)."""
    d = protokoll(p)
    for feld, alt, neu in aenderungen:
        d["aenderungen"].append(dict(feld=feld, alt=alt, neu=neu, am=jetzt_text(), wer=wer or "", version=VERSION))
    return json.dumps(d, ensure_ascii=False)


def unterschiede(haupt, alt):
    """[(Feld, Titel, Wert Hauptposition, Wert Alternative)] aller Felder, in denen sich die Alternative unterscheidet
    (ohne Verwaltungsfelder)."""
    out = []
    for f in POSITIONEN.felder:
        if f.name in ALT_FELDER or f.name in _OHNE:
            continue
        a, b = (haupt or {}).get(f.name), (alt or {}).get(f.name)
        if (a in (None, "")) and (b in (None, "")):
            continue
        if a != b:
            out.append((f.name, _TITEL.get(f.name, f.name), a, b))
    return out


def titel_vorschlag(haupt, alt, k=None):
    """Kurztitel aus den Unterschieden, z. B. 'Wandstärke 4 mm, Werkstoff 1.4301'."""
    teile = []
    for feld, _titel, a, b in unterschiede(haupt, alt):
        if feld == "profil_id":
            pa, pb = (k.profile.get(a) if k else None) or {}, (k.profile.get(b) if k else None) or {}
            if pa and pb and pa.get("form") == pb.get("form") and pa.get("a") == pb.get("a") \
                    and pa.get("b") == pb.get("b") and pa.get("wand") != pb.get("wand"):
                teile.append(f"Wandstärke {rechnen.zahl(pb.get('wand'), 1)} mm")
            else:
                teile.append(f"Abmessung {_txt(b)}")
        elif feld == "werkstoff_id":
            teile.append(f"Werkstoff {_txt(b)}")
        elif feld == "oberflaeche":
            teile.append(f"Oberfläche {_txt(b) or 'ohne'}")
        elif feld == "stueck":
            teile.append(f"{_txt(b)} Stück")
        elif feld == "zusatz":
            teile.append("andere Zusatzarbeiten")
        elif feld == "zukauf":
            teile.append("andere Zukaufteile")
    return ", ".join(dict.fromkeys(teile))[:120]


# ------------------------------------------------------------------ Austauschlauf (E2)
def sauber(p):
    """Position für den Austauschlauf: ohne Verwaltungsfelder der Alternative (aktiv, eigene Werte)."""
    return {n: w for n, w in p.items() if n not in ALT_FELDER}


def austausch(hauptliste, alt):
    """(Positionsliste des Austauschlaufs, Index) = Hauptliste mit der Alternative an der Stelle ihrer Hauptposition.
    AlternativeFehler, wenn die Hauptposition fehlt."""
    haupt = next((p for p in hauptliste if not ist_alternative(alt) and p.get("id") == alt.get("id")), None) \
        or haupt_von(alt, hauptliste)      # die Hauptposition selbst (auch ohne Gruppe) rechnet als ihr eigener Lauf
    if haupt is None:
        raise AlternativeFehler(f"Alternative {nummer(alt)}: Hauptposition nicht im Angebot.")
    i = next(j for j, p in enumerate(hauptliste) if p is haupt)
    lauf = [sauber(p) for p in hauptliste]
    lauf[i] = sauber(alt)
    return lauf, i


def kennung(kopf, lauf, k, tabellen, einst):
    """Prüfsumme aller Eingaben des Austauschlaufs (wie bei den Staffeln: Kopf, Positionen, Stammdaten,
    rechenrelevante Einstellungen) und des Rechenwegs."""
    return staffeln._hash([staffeln._gemeinsam(kopf, lauf, k, tabellen, einst), "alternative", VERSION])


def ergebnis(p):
    """Gespeicherter Austauschlauf (alt_ergebnis) oder None."""
    try:
        d = json.loads((p or {}).get("alt_ergebnis") or "null")
    except (TypeError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def veraltet(alt, kopf, hauptliste, k, tabellen, einst):
    """True, wenn das gespeicherte Ergebnis fehlt oder nicht mehr zu den Eingaben passt."""
    e = ergebnis(alt)
    if not e:
        return True
    try:
        lauf, _ = austausch(hauptliste, alt)
    except AlternativeFehler:
        return True
    return e.get("kennung") != kennung(kopf, lauf, k, tabellen, einst)


def _gewicht(p, kopf, k, tabellen):
    try:
        w = rechnen.position_werte(p, kopf, k, tabellen) or {}
    except Exception:       # noqa: BLE001 – Gewicht ist nur Anzeige, die Rechnung meldet den Fehler selbst
        return None
    g = w.get("gewicht")
    return float(g) if isinstance(g, (int, float)) else None


def rechnen_alternative(kopf, hauptliste, alt, k, tabellen, einst):
    """Austauschlauf einer Alternative. Ergebnis (JSON-fähig): kennung, version, am, stueck, preis (je Stück wie im
    Angebots-PDF), gesamt, preis_teil (ungerundet), netto (Angebotssumme mit der Alternative), herstell/selbst je
    Stück, bausteine (Material, Fertigung, Rüsten …), gewicht_teil, laser_teil (Laserkosten je Teil [€]),
    nicht_eingeplant, hinweis, fehler."""
    lauf, i = austausch(hauptliste, alt)
    out = dict(kennung=kennung(kopf, lauf, k, tabellen, einst), version=VERSION, am=jetzt_text(),
               stueck=lauf[i].get("stueck"), fehler=None, hinweis=None)
    try:
        werte = [rechnen.position_werte(p, kopf, k, tabellen) if rechnen.position_aktiv(p) else None for p in lauf]
        from . import fracht_angebot
        fi = fracht_angebot.stufe_details(kopf, lauf, werte)
        if fi["fehler"]:            # nie still mit 0 € Fracht rechnen
            return dict(out, fehler=fi["fehler"])
        kopf2 = dict(kopf, fracht=fi["betrag"])
        erg = rechnen.optimieren(kopf2, lauf, k, tabellen, einst)
        if erg.get("neue_profile"):
            from .stammdaten import kontext_aus
            k = kontext_aus({"profile": list(k.profile.values()) + erg["neue_profile"],
                                      "werkstoffe": list(k.werkstoffe.values()),
                                      "maschinen": list(k.maschinen.values()),
                                      "oberflaechen": list(k.oberflaechen.values())}, k.profilformen, k.kategorien)
        kopf2["ergebnis"] = erg
        kz, summen = rechnen.kalkulation(kopf2, lauf, erg, k, tabellen, einst)
        inhalt = ausgabe.angebot(kopf2, lauf, kz, k, einst)
    except Exception as ex:     # noqa: BLE001 – Fehler gehört zur Alternative, das Angebot rechnet weiter
        return dict(out, fehler=f"Kalkulation nicht möglich: {ex}")
    z = kz[i] or {}
    zeile = next((x for x in inhalt["zeilen"] if x.get("art") == "teil" and x.get("pos") == lauf[i].get("pos")
                  and x.get("artikel") == lauf[i].get("artikel")), None)
    b = staffeln._bausteine_teil(kz, [i], summen)
    offen = rechnen._n(z.get("nicht_eingeplant"))
    hinweise = [f"WARNUNG: {offen:.0f} Teile nicht eingeplant"] if offen > 0 else []
    if z.get("hinweis"):
        hinweise.append(str(z["hinweis"]))
    if _txt(lauf[i].get("geometrie")) == "nur kalkuliert":
        hinweise.append("Geometrie nur kalkuliert (andere Abmessung als die STEP)")
    return dict(out, preis=zeile["preis"] if zeile else None, gesamt=zeile["gesamt"] if zeile else None,
                preiseinheit=(zeile or {}).get("preiseinheit") or 1, preis_teil=rechnen._n(z.get("preis_teil")),
                netto=inhalt["netto"], herstell_teil=rechnen._n(z.get("herstell_teil")),
                selbst_teil=rechnen._n(z.get("selbst_teil")), material_teil=rechnen._n(z.get("material_teil")),
                laser_teil=rechnen._n(z.get("laser_teil")), zusatz_teil=rechnen._n(z.get("zusatz_teil")),
                ruesten_teil=rechnen._n(z.get("ruesten_teil")), zukauf_teil=rechnen._n(z.get("zukauf_teil")),
                gewicht_teil=_gewicht(lauf[i], kopf2, k, tabellen), nicht_eingeplant=offen,
                stangen=summen.get("stangen"),
                bausteine=json.loads(json.dumps(b, default=str)), hinweis="; ".join(hinweise) or None,
                **({"fehler": "Position fehlt im Angebot (Preis)"} if zeile is None else {}))


# ------------------------------------------------------------------ Aktionen mit der Datenbank
def alle(db, angebot_id):
    return db.positionen(angebot_id, mit_alternativen=True)


def _position(db, angebot_id, position_id):
    p = next((x for x in alle(db, angebot_id) if x["id"] == position_id), None)
    if p is None:
        raise AlternativeFehler("Position nicht gefunden.")
    return p


def erstellen(db, angebot_id, quelle_id, aenderungen=None, titel=None, wer="", k=None):
    """Neue Alternative als vollständige Kopie der Position quelle_id (Hauptposition; bei einer Alternative =
    duplizieren) mit den Änderungen {Feld: Wert}. Die Quelle bleibt unverändert (bis auf die Gruppenkennung einer
    Hauptposition ohne Alternativen). Ergebnis: ID der neuen Alternative."""
    liste = alle(db, angebot_id)
    q = next((x for x in liste if x["id"] == quelle_id), None)
    grund = erlaubt(q)
    if grund:
        raise AlternativeFehler(grund)
    haupt = haupt_von(q, liste) if ist_alternative(q) else q
    if haupt is None:
        raise AlternativeFehler("Hauptposition der Alternative nicht gefunden.")
    gruppe = _txt(haupt.get("alt_gruppe")) or neue_gruppe()
    vorhanden = [p.get("alt_kennung") for p in liste if _txt(p.get("alt_gruppe")) == gruppe]
    aenderungen = {f: w for f, w in (aenderungen or {}).items() if f not in ALT_FELDER and f not in _OHNE}
    for f in aenderungen:
        POSITIONEN.feld(f)
    neu = dict({n: w for n, w in q.items() if n not in _OHNE}, **aenderungen)
    if "profil_id" in aenderungen and not _gleiches_aussenmass(q.get("profil_id"), aenderungen["profil_id"], k) \
            and _txt(q.get("technik")):
        neu["geometrie"] = "nur kalkuliert"         # E10: STEP passt nicht mehr, Konturen der Hauptposition
    werte = dict(alt_gruppe=gruppe, alt_kennung=naechste_kennung(vorhanden), alt_status=OFFEN, alt_ergebnis=None)
    for f, w in neu.items():
        if f not in ALT_FELDER and q.get(f) != w:
            werte[f] = w
    # Protokoll: Ausgangswerte der Hauptposition; ein Duplikat führt das Protokoll seiner Vorlage weiter
    basis = q if ist_alternative(q) else dict(alt_protokoll=protokoll_neu(haupt, wer))
    werte["alt_protokoll"] = protokoll_mit(basis, [(f, q.get(f), w) for f, w in neu.items()
                                                   if f not in ALT_FELDER and q.get(f) != w], wer)
    werte["alt_titel"] = titel if titel is not None else (titel_vorschlag(haupt, neu, k) or
                                                          (q.get("alt_titel") if ist_alternative(q) else "") or None)
    return db.alternative_anlegen(quelle_id, werte)


def _gleiches_aussenmass(a, b, k):
    """True, wenn Profil b dieselbe Form und dasselbe Außenmaß wie a hat (nur Wandstärke anders)."""
    if a == b:
        return True
    pa = (k.profile.get(a) if k else None) or {}
    pb = (k.profile.get(b) if k else None) or {}
    if not pa or not pb:
        from . import optimierung as opt
        pa = pa or opt.profil_aus_name(a) or {}
        pb = pb or opt.profil_aus_name(b) or {}
    return bool(pa and pb) and all(pa.get(x) == pb.get(x) for x in ("form", "a", "b"))


def aendern(db, angebot_id, alt_id, werte, wer="", k=None):
    """Felder einer Alternative ändern ({Feld: Wert}), mit Protokoll (alter/neuer Wert, Zeit, Benutzer) in derselben
    Transaktion; das gespeicherte Ergebnis wird damit veraltet (Prüfsumme). Nur Alternativen.
    Ein anderes Außenmaß als die Hauptposition macht eine Alternative aus der STEP "nur kalkuliert" (E10, wie
    erstellen); zurück auf das Außenmaß der Hauptposition gilt wieder deren Geometrie."""
    p = _position(db, angebot_id, alt_id)
    if not ist_alternative(p):
        raise AlternativeFehler("Nur Alternativen werden hier geändert.")
    werte = {f: w for f, w in werte.items() if f not in ALT_FELDER or f in ("alt_titel", "alt_status")}
    if "profil_id" in werte and _txt(p.get("technik")) and "geometrie" not in werte:
        haupt = haupt_von(p, alle(db, angebot_id)) or {}
        if not _gleiches_aussenmass(haupt.get("profil_id", p.get("profil_id")), werte["profil_id"], k):
            werte["geometrie"] = "nur kalkuliert"
        elif _txt(p.get("geometrie")) == "nur kalkuliert":
            werte["geometrie"] = haupt.get("geometrie")
    if "alt_status" in werte and werte["alt_status"] not in STATUS:
        raise AlternativeFehler(f"Unbekannter Status: {werte['alt_status']}")
    neu = {f: w for f, w in werte.items() if p.get(f) != w}
    if not neu:
        return
    rechenrelevant = [(f, p.get(f), w) for f, w in neu.items() if f not in ALT_FELDER]
    if rechenrelevant:
        neu["alt_protokoll"] = protokoll_mit(p, rechenrelevant, wer)
    db.position_felder(alt_id, neu)


def status_setzen(db, angebot_id, alt_id, neu, wer=""):
    aendern(db, angebot_id, alt_id, {"alt_status": neu}, wer)


def ergebnis_speichern(db, alt_id, erg):
    db.position_felder(alt_id, {"alt_ergebnis": json.dumps(erg, ensure_ascii=False, default=str)})


def nachrechnen(db, angebot_id, k, tabellen, einst, nur_veraltete=True, fortschritt=None):
    """Alle Alternativen des Angebots rechnen (nur veraltete) und speichern. einst = Einstellungen des Angebots
    (rechnen.einstellungen_angebot). Ergebnis: {ID: Ergebnis} der neu gerechneten."""
    kopf = db.angebot(angebot_id)
    liste = alle(db, angebot_id)
    haupt, alts = trennen(liste)
    out = {}
    for n, a in enumerate(alts):
        if status(a) == ERSETZT:
            continue                    # Archiv: bleibt, wie es war
        if nur_veraltete and not veraltet(a, kopf, haupt, k, tabellen, einst):
            continue
        if fortschritt:
            fortschritt(n, len(alts), nummer(a))
        try:
            erg = rechnen_alternative(kopf, haupt, a, k, tabellen, einst)
        except AlternativeFehler as ex:
            erg = dict(fehler=str(ex), version=VERSION, am=jetzt_text())
        ergebnis_speichern(db, a["id"], erg)
        out[a["id"]] = erg
    return out


def loeschen(db, angebot_id, alt_id):
    """Alternative löschen; bleibt die Hauptposition allein, verliert sie ihre Gruppe (wieder eine normale
    Position)."""
    liste = alle(db, angebot_id)
    p = next((x for x in liste if x["id"] == alt_id), None)
    if p is None or not ist_alternative(p):
        raise AlternativeFehler("Nur Alternativen werden hier gelöscht.")
    haupt = haupt_von(p, liste)
    db.positionen_loeschen([alt_id])
    if haupt is not None and not [x for x in von(haupt, liste) if x["id"] != alt_id]:
        db.position_felder(haupt["id"], {"alt_gruppe": None})


def eigenstaendig(db, angebot_id, alt_id, wer=""):
    """Alternative in eine eigenständige Position umwandeln: eigene Positionsnummer am Ende, eindeutige
    Artikelnummer, zählt ab jetzt in Schnittplan und Angebotssumme."""
    from .position_kopie import frei
    liste = alle(db, angebot_id)
    p = next((x for x in liste if x["id"] == alt_id), None)
    if p is None or not ist_alternative(p):
        raise AlternativeFehler("Nur Alternativen lassen sich umwandeln.")
    haupt, _ = trennen(liste)
    hoch = max([int(x["pos"]) for x in haupt if isinstance(x.get("pos"), (int, float))] or [0])
    artikel = {_txt(x.get("artikel")) for x in haupt} - {""}
    werte = dict(alt_gruppe=None, alt_kennung=None, alt_status=None, alt_ergebnis=None, pos=hoch + 10,
                 alt_protokoll=protokoll_mit(p, [("alt_kennung", p.get("alt_kennung"), None)], wer))
    if _txt(p.get("artikel")):
        werte["artikel"] = frei(_txt(p.get("artikel")), artikel, "{}-{}")
    db.position_felder(alt_id, werte)
    h = haupt_von(p, liste)
    if h is not None and not [x for x in von(h, liste) if x["id"] != alt_id]:
        db.position_felder(h["id"], {"alt_gruppe": None})


def uebernehmen(db, angebot_id, alt_id, wer=""):
    """Alternative nach Kundenentscheidung als Hauptposition übernehmen (E5). Entwurf: Tausch im Angebot, die
    bisherige Hauptposition bleibt als Alternative mit Status „ersetzt“ (nicht im PDF, nachvollziehbar). Schon
    verschickt/beauftragt: zuerst neue Fassung (-2 …), Tausch nur dort; die verschickte Fassung bleibt unverändert.
    Ergebnis: (Angebots-ID, ID der neuen Hauptposition)."""
    liste = alle(db, angebot_id)
    p = next((x for x in liste if x["id"] == alt_id), None)
    if p is None or not ist_alternative(p):
        raise AlternativeFehler("Nur Alternativen lassen sich übernehmen.")
    if status(p) == ERSETZT:
        raise AlternativeFehler("Eine ersetzte Hauptposition lässt sich nur über die aktuelle Hauptposition tauschen.")
    if (db.vorgang(angebot_id) or "Entwurf") in VERSCHICKT:
        neu_id = db.angebot_fassung(angebot_id)
        liste = alle(db, neu_id)
        p = next((x for x in liste if _txt(x.get("alt_gruppe")) == _txt(p.get("alt_gruppe"))
                  and x.get("alt_kennung") == p.get("alt_kennung")), None)
        if p is None:
            raise AlternativeFehler("Alternative in der neuen Fassung nicht gefunden.")
        angebot_id = neu_id
    haupt = haupt_von(p, liste)
    if haupt is None:
        raise AlternativeFehler("Hauptposition der Alternative nicht gefunden.")
    db.alternative_tauschen(p["id"], haupt["id"], p["alt_kennung"])
    db.position_felder(p["id"], {"alt_protokoll": protokoll_mit(
        p, [("alt_kennung", p["alt_kennung"], None)], wer), "alt_ergebnis": None})
    return angebot_id, p["id"]


# ------------------------------------------------------------------ Vergleich (P3)
# (Titel, Schlüssel im Ergebnis bzw. Feld der Position, Art) – Art: text, zahl (Stellen), eur
VERGLEICH_ZEILEN = (
    ("Werkstoff", "werkstoff_id", "text"), ("Abmessung", "profil_id", "text"), ("Wandstärke [mm]", "wand", "wand"),
    ("Oberfläche", "oberflaeche", "text"), ("Länge [mm]", "laenge", "text"), ("Stückzahl", "stueck", "text"),
    ("Gewicht je Teil [kg]", "gewicht_teil", 3), ("Laserkosten je Teil", "laser_teil", "eur"),
    ("Materialkosten je Teil", "material_teil", "eur"), ("Fertigungskosten je Teil", "fertigung", "eur"),
    ("Bearbeitung (Zusatzarbeiten) je Teil", "zusatz_teil", "eur"), ("Rüsten je Teil", "ruesten_teil", "eur"),
    ("Herstellkosten je Teil", "herstell_teil", "eur"), ("Selbstkosten je Teil", "selbst_teil", "eur"),
    ("Preis je Stück", "preis", "preis"), ("Verkaufspreis der Position", "gesamt", "eur"),
    ("Angebotssumme mit dieser Ausführung", "netto", "eur"))


def preis_text(e):
    """Preis wie im Angebot mit Preiseinheit (Kleinteile: „… € / 100 Stk.“, ausgabe.preiseinheit) oder „–“."""
    pr, pe = (e or {}).get("preis"), (e or {}).get("preiseinheit") or 1
    if not isinstance(pr, (int, float)):
        return "–"
    return ausgabe.euro_text(pr) + " €" + (f" / {pe:g} Stk." if pe != 1 else "")


def differenz(basis, e):
    """Preisunterschied einer Ausführung zur Hauptposition auf derselben Grundlage (Preis je Stück = Preis /
    Preiseinheit; Codex-Befund #840: Kleinteile je 100/1000 Stück), ausgedrückt in der Preiseinheit der
    Hauptposition. Ergebnis: (€, %, Preiseinheit) oder None."""
    pb, pe_b = (basis or {}).get("preis"), (basis or {}).get("preiseinheit") or 1
    pr, pe = (e or {}).get("preis"), (e or {}).get("preiseinheit") or 1
    if not isinstance(pr, (int, float)) or not isinstance(pb, (int, float)):
        return None
    sb, se = pb / pe_b, pr / pe
    return ((se - sb) * pe_b, (se - sb) / sb * 100 if sb else None, pe_b)


def differenz_text(d, mit_prozent=True):
    if d is None:
        return ""
    vz = "+" if d[0] >= 0 else "−"
    t = f"{vz}{ausgabe.euro_text(abs(d[0]))} €" + (f" / {d[2]:g} Stk." if d[2] != 1 else "")
    if mit_prozent and d[1] is not None:
        t += f" ({'+' if d[1] >= 0 else '−'}{rechnen.zahl(abs(d[1]), 1)} %)"
    return t


def _fertigung(e):
    b = (e or {}).get("bausteine") or {}
    menge = rechnen._n((e or {}).get("stueck")) or 1
    return sum(rechnen._n(w) for _, w, _ in b.get("fertigung") or ()) / menge if b else None


def vergleich(spalten, k=None):
    """Vergleichstabelle aus den echten Kalkulationsdaten (gespeicherte Austauschläufe). spalten = [(Position,
    Ergebnis)], erste = Hauptposition. Ergebnis: dict(titel [Nummern], zeilen [(Titel, [Text je Spalte])],
    differenz [(€ je Stück, %) je Spalte, Hauptposition None])."""
    def wert(p, e, schl):
        if schl == "wand":
            z = (k.profile.get(p.get("profil_id")) if k else None) or {}
            return z.get("wand")
        if schl == "fertigung":
            return _fertigung(e)
        if schl == "preis":
            return e or None
        if schl in ("werkstoff_id", "profil_id", "oberflaeche", "laenge", "stueck"):
            return p.get(schl)
        return (e or {}).get(schl)

    def text(w, art):
        if w in (None, ""):
            return "–"
        if art == "eur":
            return ausgabe.euro_text(w) + " €"
        if art == "preis":
            return preis_text(w)
        if art == "wand":
            return rechnen.zahl(w, 1)
        if isinstance(art, int):
            return rechnen.zahl(w, art)
        return ausgabe.zahl_kurz(w) if isinstance(w, (int, float)) else str(w)
    zeilen = [(t, [text(wert(p, e, s), a) for p, e in spalten]) for t, s, a in VERGLEICH_ZEILEN]
    basis = spalten[0][1] if spalten else None
    diff = [None] + [differenz(basis, e) for _, e in spalten[1:]]
    zeilen.append(("Differenz je Stück", [differenz_text(d, False) or "–" for d in diff]))
    zeilen.append(("Differenz in %", [("–" if d is None or d[1] is None else
                                       f"{'+' if d[1] >= 0 else '−'}{rechnen.zahl(abs(d[1]), 1)} %") for d in diff]))
    return dict(titel=[nummer(p) for p, _ in spalten], zeilen=zeilen, differenz=diff)


# ------------------------------------------------------------------ Angebots-PDF (P5, E4)
UNTER, EIGENE = "unter der Hauptposition", "eigene Zeilen"      # Einstellung pdf_alternativen (Darstellung A/B)
DARSTELLUNGEN = (UNTER, EIGENE)
PDF_HINWEIS = "Alternative – nicht in der Angebotssumme"


def darstellung(einst):
    w = (einst or {}).get("pdf_alternativen")
    return w if w in DARSTELLUNGEN else UNTER


def fuer_pdf(db, angebot_id, k, tabellen, einst, speichern=True):
    """[(Alternative, Ergebnis)] der Alternativen, die ins Angebot gehören (offen, ausgewählt), mit aktuellem Preis.
    speichern: veraltete neu rechnen und speichern (Entwurf); sonst nur im Speicher rechnen (verschickte Fassung
    bleibt bitgleich, fremdes Angebot, Lesemodus)."""
    liste = alle(db, angebot_id)
    haupt, alts = trennen(liste)
    alts = [a for a in alts if im_angebot(a) and haupt_von(a, haupt) is not None]
    if not alts:
        return []
    kopf = db.angebot(angebot_id)
    neu = {}
    if speichern:
        neu = nachrechnen(db, angebot_id, k, tabellen, einst)
    out = []
    for a in alts:
        e = neu.get(a["id"]) or ergebnis(a)
        if not speichern and veraltet(a, kopf, haupt, k, tabellen, einst):
            try:
                e = rechnen_alternative(kopf, haupt, a, k, tabellen, einst)
            except AlternativeFehler as ex:
                e = dict(fehler=str(ex))
        out.append((a, e))
    return out


def pdf_einfuegen(ang, eintraege, hauptliste, k, kopf, einst, dezimal=","):
    """Alternativen in die Angebotsdaten (ausgabe.angebot): je Teilzeile der Hauptposition eine Liste
    'alternativen' [dict(nummer, titel, kurz, text, menge, preis, preiseinheit, gesamt, fehler)]; ang['netto']
    bleibt unverändert (nie in der Angebotssumme), ang['alternativen_darstellung'] = UNTER/EIGENE. Alternativen
    ohne Preis (Fehler) bleiben weg und stehen in ang['alternativen_fehlen']. Ergebnis: Anzahl eingefügter."""
    from . import ausgabe
    n, fehlen = 0, []
    nach_pos = {}
    for z in ang.get("zeilen") or ():
        if z.get("art") == "teil" and z.get("pos") is not None:
            nach_pos.setdefault(z["pos"], z)
    for a, e in eintraege:
        h = haupt_von(a, hauptliste)
        z = nach_pos.get((h or {}).get("pos"))
        if z is None or not e or e.get("fehler") or not isinstance(e.get("preis"), (int, float)):
            fehlen.append(nummer(a))
            continue
        text = ausgabe.angebotstext(a, k, dezimal, (), kopf)
        kurz = titel_vorschlag(h, a, k) or text.partition("\n")[0]
        z.setdefault("alternativen", []).append(dict(
            nummer=nummer(a), titel=_txt(a.get("alt_titel")), kurz=kurz, text=text,
            artikel=a.get("artikel"), bezeichnung=a.get("bezeichnung"), menge=a.get("stueck"), preis=e["preis"],
            preiseinheit=e.get("preiseinheit") or 1, gesamt=e.get("gesamt"),
            ausgewaehlt=status(a) == AUSGEWAEHLT,
            # nur intern (Angebotsakte Seite 7): Selbstkosten, Angebotssumme mit der Alternative, Prüfsumme des Laufs
            selbst_teil=e.get("selbst_teil"), netto_mit=e.get("netto"), kennung=e.get("kennung")))
        n += 1
    ang["alternativen_darstellung"] = darstellung(einst)
    if fehlen:
        ang["alternativen_fehlen"] = fehlen
    return n


# ------------------------------------------------------------------ Was wäre wenn (P6, E9)
def szenario(haupt, aenderungen, k=None, kopf=None, tabellen=None, messen=None):
    """Ausführung nur im Speicher: Hauptposition mit den Änderungen {Feld: Wert}, rechnet im Austauschlauf an ihrer
    Stelle (gleiche ID, keine Kennung). Anderes Außenmaß an einem STEP-Teil: „nur kalkuliert“ wie beim Erstellen.
    Mit kopf (P7): Wandstärke/Werkstoff rechnen die Technik aus der STEP neu (mit_technik), wie beim Speichern."""
    if kopf is not None:
        return dict(sauber(haupt), **mit_technik(haupt, aenderungen, kopf, k, tabellen, messen)[0])
    aenderungen = {f: w for f, w in (aenderungen or {}).items() if f not in ALT_FELDER and f not in _OHNE}
    for f in aenderungen:
        POSITIONEN.feld(f)
    neu = dict(sauber(haupt), **aenderungen)
    if "profil_id" in aenderungen and not _gleiches_aussenmass(haupt.get("profil_id"), aenderungen["profil_id"], k) \
            and _txt(haupt.get("technik")):
        neu["geometrie"] = "nur kalkuliert"
    return neu


def mit_technik(haupt, aenderungen, kopf, k, tabellen, messen=None):
    """Änderungen {Feld: Wert} einer Ausführung der Hauptposition samt technisch neu gerechneter STEP-Werte (P7:
    Enden, Konturen, Klassen, Schneidweg für Wandstärke bzw. Radius des Werkstoffs; alternativen_technik). Derselbe
    Weg für Vorschau, Erstellen und Ändern: gleiche Eingaben, gleicher Preis, gleiche Prüfsumme.
    Ergebnis (Änderungen inkl. technischer Felder, Ergebnis von alternativen_technik.anwenden)."""
    from . import alternativen_technik as at
    neu = szenario(haupt, aenderungen, k)
    neu2, t = at.anwenden(haupt, neu, kopf, k, tabellen, messen)
    aend = dict(aenderungen)
    if _txt(neu.get("geometrie")) != _txt(haupt.get("geometrie")):
        aend["geometrie"] = neu.get("geometrie")
    aend.update(t["felder"])
    return aend, t


def mit_technik_aendern(haupt, a, werte, kopf, k, tabellen, messen=None):
    """Änderungen werte {Feld: Wert} an der Alternative a samt technisch neu gerechneter STEP-Werte (P7), gerechnet
    aus der Hauptposition wie mit_technik (ohne Änderung von Profil/Werkstoff/Länge: nur prüfen und angleichen =
    „Technik neu berechnen“). Ergebnis (Werte inkl. technischer Felder, Ergebnis von alternativen_technik.anwenden)."""
    from . import alternativen_technik as at
    if not haupt:
        return dict(werte), dict(felder={}, netz=None, zustand=at.VOLLSTAENDIG, hinweise=[], summe=None)
    ausf = {f: werte.get(f, a.get(f)) for f in ("profil_id", "werkstoff_id", "laenge")}
    neu = dict(a, **ausf)
    neu["geometrie"] = "nur kalkuliert" if _txt(haupt.get("technik")) and \
        not _gleiches_aussenmass(haupt.get("profil_id"), neu.get("profil_id"), k) else haupt.get("geometrie")
    neu2, t = at.anwenden(haupt, neu, kopf, k, tabellen, messen)
    out = dict(werte)
    if _txt(neu["geometrie"]) != _txt(a.get("geometrie")):
        out["geometrie"] = neu["geometrie"]
    out.update({f: w for f, w in t["felder"].items() if a.get(f) != w})
    return out, t


def zustand_technik(haupt, a, kopf, k, tabellen):
    """Zustand der Technik einer gespeicherten Alternative (technik_info-Form) ohne Neumessung."""
    from . import alternativen_technik as at
    if not haupt:
        return technik_info(dict(zustand=at.VOLLSTAENDIG, hinweise=[]))
    z, h = at.zustand(haupt, a, kopf, k, tabellen)
    return technik_info(dict(zustand=z, hinweise=h))


def technik_info(t):
    """Zustand der Technik für Anzeige und Ergebnis (JSON-fähig)."""
    from . import alternativen_technik as at
    return dict(zustand=t["zustand"], text=at.ZUSTAND_TEXT[t["zustand"]], hinweise=list(t.get("hinweise") or ()))


def durchspielen(kopf, hauptliste, haupt, ausfuehrungen, k, tabellen, einst, messen=None):
    """Was wäre wenn (E9): jede Ausführung [(Titel, {Feld: Wert})] über denselben Austauschlauf wie eine gespeicherte
    Alternative, nichts wird gespeichert; Wandstärke/Werkstoff rechnen die Technik aus der STEP neu (P7, messen: Neumessung
    Winkel/U, ohne = Zustand „Neuberechnung erforderlich“). Ergebnis: Liste (Titel, Änderungen, Ergebnis) in derselben
    Reihenfolge, vorneweg die Hauptposition selbst (Titel None); Ergebnis["technik"] = Zustand (technik_info)."""
    out = [(None, {}, rechnen_alternative(kopf, hauptliste, haupt, k, tabellen, einst))]
    for titel, aend in ausfuehrungen:
        try:
            aend2, t = mit_technik(haupt, aend, kopf, k, tabellen, messen)
            e = rechnen_alternative(kopf, hauptliste, szenario(haupt, aend2, k), k, tabellen, einst)
            e["technik"] = technik_info(t)
        except (AlternativeFehler, KeyError, ValueError) as ex:
            e = dict(fehler=str(ex))
        out.append((titel or titel_vorschlag(haupt, dict(haupt, **aend), k) or "wie Hauptposition", aend, e))
    return out

