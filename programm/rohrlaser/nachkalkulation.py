"""Nachkalkulation: tatsächliche Werte nach dem Auftrag gegen die Kalkulation des Angebots (Soll).

Verglichen werden die Einzelkosten ohne Zuschläge und Gewinn, weil nur sie sich in der Fertigung messen lassen:
- Material: Ist-Stangen je Gruppe (Profil + Werkstoff + Stangenlänge) × Kosten je Stange; die Kosten je Stange
  kommen aus dem Ist-EK-Meterpreis × Stangenlänge, leer = kalkulierter Meterpreis laut Schnittplan
- Laserzeit [h] × Stundensatz der Maschine (Soll = Laserzeit netto aller Teile, Zusatzzeiten eingeschlossen)
- Rüsten + Stangenwechsel [min] × Stundensatz (Soll = Rüstzeit je Angebot + je Abmessung + Stangenwechsel)
- Gewinde und Zusatzarbeiten [€] (Soll = Gewinde + Zusatzarbeiten der Kalkulation, Ist z. B. laut Rechnung)
- Sonstige Kosten [€] (Soll 0, z. B. Nacharbeit)
- Reklamationen [€] (Soll 0, Summe der erfassten Reklamationen des Auftrags, reklamation.py; nur wenn es welche gibt)
Erlös: Ist laut Rechnung, leer = Verkaufspreis des Angebots. Deckungsbeitrag = Erlös − Einzelkosten.
Nicht erfasste Ist-Werte (leer) zählen wie das Soll und sind in der Spalte 'erfasst' als 'nein' markiert.

Schweißbaugruppen (nur, wenn das Angebot welche hat; sonst bleibt alles wie bisher): je Baugruppe
- Schweißen [h] (Soll = Schweißzeit der Nahtgruppen × Anzahl Baugruppen), Ist mit dem Satz des Solls bewertet
- Arbeitsgänge [h] (laufende Zeit + Rüstzeit, eigene Arbeitsgänge), Ist mit dem Satz des Solls bewertet
- Material und Einmalbeträge [€] (Kosten je Einheit, Vorrichtungen, Lehren der eigenen Arbeitsgänge)
- Fremdleistungen [€]
dazu der Abweichungsgrund (Text) und als Hinweis für die Kennwerte die Schweißzeit je Meter Naht Soll/Ist. Die Ist-
Werte ändern weder die Kalkulation noch die Stammdaten (Kennwerte nur von Hand nach Prüfung anpassen).

ist (gespeichert je Angebot): {stangen: {Gruppenschlüssel: Anzahl}, meterpreis: {Gruppenschlüssel: €/m}, laser_h, ruest_min, zusatz, zukauf, sonstiges, erloes,
bemerkung, am, baugruppen: {Baugruppen-ID: {schweiss_h, arbeit_h, material, fremd, grund, ruesten_h, positionieren_h,
verputzen_h}}} (die drei letzten optional: Teile der Arbeitsgänge zum Lernen der Vorkalkulation, BG_TEILE);
Gruppenschlüssel = 'Profil|Werkstoff|Stangenlänge'.
"""
from . import rechnen

FELDER = (  # (Name, Titel, Nachkommastellen)
    ("laser_h", "Laserzeit Ist [h]", 2),
    ("ruest_min", "Rüsten + Stangenwechsel Ist [min]", 0),
    ("zusatz", "Gewinde und Zusatzarbeiten Ist [€]", 2),
    ("zukauf", "Zukaufteile Ist (Einkauf + Bezugskosten) [€]", 2),
    ("sonstiges", "Sonstige Kosten Ist [€]", 2),
    # Wettbewerbsvergleich P0-2: Fracht und Ausschuss getrennt (leer = wie kalkuliert bzw. kein Ausschuss)
    ("fracht", "Fracht Ist [€]", 2),
    ("ausschuss", "Ausschuss Ist (verworfene Teile, Material + Arbeit) [€]", 2),
    ("ausschuss_stk", "Ausschuss Ist [Stück]", 0),
    ("erloes", "Erlös laut Rechnung [€]", 2),
)
# nur Mengen, keine eigene Kostenzeile (Ausschussquote in der Auswertung)
NUR_MENGE = ("ausschuss_stk",)


def _n(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def gruppenschluessel(profil, werkstoff, stange, oberflaeche=""):
    """'Profil|Werkstoff|Stangenlänge', mit Oberfläche (nicht roh) '…|Oberfläche' dahinter."""
    return (f"{profil}|{werkstoff}|{int(stange) if float(stange).is_integer() else stange}"
            + (f"|{oberflaeche}" if oberflaeche else ""))


def gruppen(ergebnis, kopf, positionen, k, tabellen):
    """Stangengruppen des Schnittplans: [{schluessel, profil, werkstoff, stange, soll, kosten_stange}]."""
    if not ergebnis or not ergebnis.get("stangen"):
        return []
    sw = rechnen.stangen_werte(ergebnis, kopf, positionen, k, tabellen)
    out = {}
    for s, w in zip(ergebnis["stangen"], sw):
        ob = s.get("oberflaeche") or ""
        g = out.setdefault(rechnen.gruppe_der_stange(s),
                           dict(schluessel=gruppenschluessel(s["profil"], s["werkstoff"], s["stange"], ob)
                                + ("|Kunde" if s.get("beistellung") else "") + ("|Muster" if s.get("muster") else ""),
                                profil=s["profil"], werkstoff=rechnen.material_text(s["werkstoff"], ob)
                                + (" – Kundenmaterial" if s.get("beistellung") else "")
                                + (" – Muster" if s.get("muster") else ""),
                                stange=s["stange"], soll=0, kosten=0.0))
        g["soll"] += 1
        g["kosten"] += w["kosten"] or 0
    for g in out.values():
        g["kosten_stange"] = g["kosten"] / g["soll"]
        g["meterpreis"] = g["kosten_stange"] * 1000 / g["stange"] if g["stange"] else None
    return list(out.values())


def laser_je_maschine(kopf, positionen, kalk_zeilen):
    """Soll-Laserzeit [h] (laser_netto × Stück) je eingesetzter Maschine {Maschine: h}, Kopf-Maschine zuerst
    (Maschine je Position, MACH-006)."""
    m0 = kopf.get("maschine") or ""
    out = {m0: 0.0}
    for p, z in zip(positionen, kalk_zeilen or ()):
        if z:
            m = rechnen.maschine_abweichend(p, kopf) or m0
            out[m] = out.get(m, 0.0) + (z.get("laser_netto") or 0) * (z.get("stueck") or 0) / 3600
    return {m: h for m, h in out.items() if m == m0 or h}


def erloes_soll(kopf, verkauf):
    """Erlös-Soll der Nachkalkulation (Patrick 03.12.2026, Systemaudit SYS-022 Befund C-2): der angebotene Betrag,
    also die Summe netto des zuletzt verschickten Angebots (je Zeile gerundet wie PDF, CSV und Auftragsbestätigung).
    Nur Angebots-PDFs zählen (ohne „art“ bzw. seit 0.9.699 art „pdf“, wie die Abweichungsfrage der AB); Freigabe,
    AB, Mail usw. nicht. Ohne PDF der Verkaufspreis der Kalkulation (ungerundet)."""
    from .angebot_mail import angebots_pdf
    for v in reversed((kopf or {}).get("versand") or []):
        if not angebots_pdf(v):
            continue
        netto = _n(v.get("netto"))
        if netto is not None:
            return netto
    return verkauf


def vergleich(kopf, positionen, ergebnis, k, tabellen, einst, ist, kalk=None):
    """Soll/Ist je Kostenart. Ergebnis: dict(gruppen=[… mit ist, soll_kosten, ist_kosten], zeilen=[{text, einheit,
    soll_menge, ist_menge, soll, ist, abweichung, prozent, erfasst}], summe=…, erloes=…, db=…, satz=Stundensatz)."""
    ist = ist or {}
    zeilen_k, summen = kalk or rechnen.kalkulation(kopf, positionen, ergebnis, k, tabellen, einst)
    satz = summen["satz_laser"]       # Stundensatz des Laserschneidens (Vorgabe: Maschine; Snapshot des Angebots)
    gr = gruppen(ergebnis, kopf, positionen, k, tabellen)
    ist_st, ist_mp = ist.get("stangen") or {}, ist.get("meterpreis") or {}
    for g in gr:
        n = _n(ist_st.get(g["schluessel"]))
        mp = _n(ist_mp.get(g["schluessel"]))
        g["ist"], g["meterpreis_ist"] = n, mp
        g["kosten_stange_ist"] = mp * g["stange"] / 1000 if mp is not None else g["kosten_stange"]
        g["soll_kosten"] = g["kosten"]
        g["ist_kosten"] = (n if n is not None else g["soll"]) * g["kosten_stange_ist"]
    laser_h = sum((z["laser_netto"] or 0) * z["stueck"] for z in zeilen_k if z) / 3600
    # Maschine je Position (MACH-006 Paket 3): Soll-Laserzeit je Maschine; Ist-Stunden mit dem mittleren Satz des
    # Solls bewertet, weil die Maschinen verschiedene Sätze haben
    laser_je = laser_je_maschine(kopf, positionen, zeilen_k)
    if len(laser_je) > 1 and laser_h:
        satz = summen["laser_schneiden"] / laser_h
    laser_ist_teile = teile_ist_h(positionen, zeilen_k, ist)      # Laufzeit je Teil, alle Teile erfasst (V3b)
    ruest_min = summen["ruestzeit"] + summen["abmessungen"] * summen["ruestzeit_abmessung"] \
        + summen.get("stangenwechsel_s", summen.get("beladungen", summen["stangen"]) * summen["stangenwechsel"]) / 60

    def zeile(text, einheit, soll_menge, ist_menge, soll, ist_betrag, erfasst):
        abw = ist_betrag - soll
        return dict(text=text, einheit=einheit, soll_menge=soll_menge, ist_menge=ist_menge, soll=soll, ist=ist_betrag,
                    abweichung=abw, prozent=100 * abw / soll if soll else None, erfasst="ja" if erfasst else "nein")
    stangen_ist = sum(g["ist"] if g["ist"] is not None else g["soll"] for g in gr)
    zeilen = [zeile("Material", "Stangen", summen["stangen"], stangen_ist, summen["material"],
                    sum(g["ist_kosten"] for g in gr) if gr else summen["material"],
                    bool(gr) and all(g["ist"] is not None for g in gr))]
    for name, text, einheit, soll_menge, soll, faktor in (
            ("laser_h", "Laserzeit", "h", laser_h, summen["laser_schneiden"], satz),
            ("ruest_min", "Rüsten + Stangenwechsel", "min", ruest_min,
             summen["ruesten_maschine"] + summen["ruesten_abmessungen"] + summen["stangenwechsel_kosten"],
             # Ist-Minuten mit dem mittleren Satz des Solls bewerten (Rüsten und Stangenwechsel können
             # verschiedene Stundensätze haben)
             (summen["ruesten_maschine"] + summen["ruesten_abmessungen"] + summen["stangenwechsel_kosten"]) / ruest_min
             if ruest_min else satz / 60)):
        m = _n(ist.get(name))
        if name == "laser_h" and m is None:
            m = laser_ist_teile
        zeilen.append(zeile(text, einheit, soll_menge, m if m is not None else soll_menge, soll,
                            m * faktor if m is not None else soll, m is not None))
    for name, text, soll in (("zusatz", "Gewinde und Zusatzarbeiten", summen["gewinde"] + summen["zusatz"]),
                             ("zukauf", "Zukaufteile (Einstand)", summen.get("zukauf_einstand", 0.0)),
                             ("sonstiges", "Sonstige Kosten", 0.0),
                             ("fracht", "Fracht", summen.get("fracht") or 0.0),
                             ("ausschuss", "Ausschuss", 0.0)):
        b = _n(ist.get(name))
        zeilen.append(zeile(text, "€", None, None, soll, b if b is not None else soll, b is not None))
        zeilen[-1]["feld"] = name
    r = _n(ist.get("reklamation"))      # Reklamationskosten (reklamation.py), nur wenn es welche gibt
    if r is not None:
        zeilen.append(zeile("Reklamationen", "€", None, None, 0.0, r, True))
        zeilen[-1]["feld"] = "reklamation"
    bg_soll = baugruppen_soll(positionen, zeilen_k)
    bg_zeilen, bg_info = _baugruppen_zeilen(bg_soll, ist, zeile)
    zeilen += bg_zeilen
    summe = zeile("Einzelkosten", "€", None, None, sum(z["soll"] for z in zeilen), sum(z["ist"] for z in zeilen),
                  all(z["erfasst"] == "ja" for z in zeilen))
    e = _n(ist.get("erloes"))
    soll_erloes = erloes_soll(kopf, summen["verkauf"])
    erloes = zeile("Erlös", "€", None, None, soll_erloes, e if e is not None else soll_erloes, e is not None)
    db = zeile("Deckungsbeitrag (Erlös − Einzelkosten)", "€", None, None, erloes["soll"] - summe["soll"],
               erloes["ist"] - summe["ist"], summe["erfasst"] == "ja" and e is not None)
    return dict(gruppen=gr, zeilen=zeilen, summe=summe, erloes=erloes, db=db, satz=satz, verkauf=summen["verkauf"],
                laser_je_maschine=laser_je,
                herstell=summen["herstell"], baugruppen=bg_info)


BG_FELDER = (  # (Name, Titel, Einheit, Nachkommastellen)
    ("schweiss_h", "Schweißen", "h", 2),
    ("arbeit_h", "Arbeitsgänge", "h", 2),
    ("material", "Material und Einmalbeträge", "€", 2),
    ("fremd", "Fremdleistungen", "€", 2),
    # Schweißbaugruppen-Kalkulation (Patrick 01.12.2026): Kosten ohne Soll, nur als Ist (Soll 0)
    ("nacharbeit", "Ausschuss / Nacharbeit / Reklamation", "€", 2),
)
BG_NUR_IST = ("nacharbeit",)
# Prozessgruppen als "davon" (wie BG_TEILE): stecken weiter in Arbeitsgänge/Material/Fremdleistungen, damit alte
# Nachkalkulationen gleich bleiben und nichts doppelt zählt. (Feld in ist['baugruppen'][ID], Titel, Einheit, Stellen)
BG_GRUPPEN = (
    ("mechanik_h", "davon Mechanische Bearbeitung", "h", 2),
    ("oberflaeche", "davon Oberfläche (eigen und fremd)", "€", 2),
)
# Teile der Arbeitsgänge aus der Vorkalkulation (Plan 28.10.2026, Schritt 3, V4): nur zum Lernen der Regeln, kein
# eigener Kostenvergleich (stecken in 'Arbeitsgänge'). (Feld in ist['baugruppen'][ID], Titel, Art der Vorkalkulation,
# Art der Regeln)
BG_TEILE = (
    ("ruesten_h", "davon Rüsten", "ruesten", "Rüsten"),
    ("positionieren_h", "davon Positionieren", "positionieren", "Positionieren"),
    ("verputzen_h", "davon Verputzen", "verputzen", "Nacharbeit"),
)


def baugruppen_soll(positionen, kalk_zeilen):
    """Soll je Schweißbaugruppe aus der Kalkulation: [{id, name, anzahl, naht_m, werte {Feld: (Menge, €)}, teile
    {Feld aus BG_TEILE: h}, gruppen {Feld aus BG_GRUPPEN: h bzw. €}}]; Menge in h bzw. None bei €-Feldern."""
    from . import baugruppe, bg_prozess
    out = []
    for p, z in zip(positionen, kalk_zeilen):
        if not z or not z.get("baugruppe"):
            continue
        bg = baugruppe.lesen(p.get("baugruppe")) or {}
        gr = {a.get("id"): bg_prozess.gruppe(a) for a in bg.get("arbeitsgaenge") or ()}
        c = z.get("stueck") or 0
        w = {n: [0.0, 0.0] for n, *_ in BG_FELDER}
        vk_art = {a.get("id"): (a.get("vk") or {}).get("art") for a in bg.get("arbeitsgaenge") or ()}
        teile = {n: 0.0 for n, *_ in BG_TEILE}
        gruppen = {n: 0.0 for n, *_ in BG_GRUPPEN}
        art_feld = {art: n for n, _, art, _ in BG_TEILE}
        for x in z.get("bg_zeilen") or ():
            r = x.get("werte") or {}
            if x["art"] == "Naht":
                w["schweiss_h"][0] += x["zeit_min"] * c / 60
                w["schweiss_h"][1] += x["kosten"] * c
                continue
            satz = r.get("satz") if isinstance(r.get("satz"), (int, float)) else 0
            u = r.get("umlage_faktor") or 0
            zeit_eur = (r.get("laufend_min") or 0) / 60 * satz * x["faktor"] * c + (r.get("einmal_min") or 0) / 60 * satz * u
            gesamt = x["kosten"] * c + x["einmal"]
            g = gr.get(x.get("id"))
            if g in (bg_prozess.OB_VOR, bg_prozess.OBERFLAECHE):
                gruppen["oberflaeche"] += gesamt
            if x["fremd"]:
                w["fremd"][1] += gesamt
            else:
                h = (r.get("laufend_min") or 0) * x["faktor"] * c / 60 + (r.get("einmal_min") or 0) * u / 60
                w["arbeit_h"][0] += h
                if art_feld.get(vk_art.get(x.get("id"))):
                    teile[art_feld[vk_art[x["id"]]]] += h
                if g == bg_prozess.MECHANIK:
                    gruppen["mechanik_h"] += h
                w["arbeit_h"][1] += zeit_eur
                w["material"][1] += gesamt - zeit_eur
        out.append(dict(id=bg.get("id"), name=baugruppe.name(p, bg), anzahl=c,
                        naht_m=sum((z.get("bg_naht_m") or {}).values()) * c,
                        werte={n: (w[n][0] if e == "h" else None, w[n][1]) for n, _, e, _ in BG_FELDER},
                        teile=teile, gruppen=gruppen))
    return out


def _baugruppen_zeilen(soll, ist, zeile):
    """Vergleichszeilen und Kennwert-Hinweise der Schweißbaugruppen."""
    zeilen, info = [], []
    ist_bg = (ist or {}).get("baugruppen") or {}
    for b in soll:
        e = ist_bg.get(b["id"]) or {}
        for n, titel, einheit, _ in BG_FELDER:
            menge, betrag = b["werte"][n]
            m = _n(e.get(n))
            if n in BG_NUR_IST and not betrag and m is None:
                continue        # nur Ist (z. B. Ausschuss/Nacharbeit) und nichts erfasst: keine Leerzeile
            if einheit == "h":
                satz = betrag / menge if menge else None
                ist_betrag = betrag if m is None else (m * satz if satz is not None else betrag)
                zeilen.append(zeile(f"{b['name']}: {titel}", "h", menge, m if m is not None else menge, betrag,
                                    ist_betrag, m is not None and (satz is not None or not m)))
            else:
                zeilen.append(zeile(f"{b['name']}: {titel}", "€", None, None, betrag, m if m is not None else betrag,
                                    m is not None))
            zeilen[-1].update(bg_id=b["id"], bg_feld=n)       # eindeutig, auch bei gleichen Namen (rest_wie_geplant)
        sm, ih = b["werte"]["schweiss_h"][0], _n(e.get("schweiss_h"))
        info.append(dict(id=b["id"], name=b["name"], naht_m=b["naht_m"],
                         soll_min_m=sm * 60 / b["naht_m"] if b["naht_m"] else None,
                         ist_min_m=ih * 60 / b["naht_m"] if b["naht_m"] and ih is not None else None,
                         grund=e.get("grund") or ""))
    return zeilen, info


ABWEICHUNG_GRENZE = 0.10   # ab 10 % Abweichung Ist gegen Soll farbig (Reiter Nachkalkulation, Baugruppen)


def bewertung(soll, ist, grenze=ABWEICHUNG_GRENZE):
    """'hoch' (Ist mindestens grenze über Soll), 'niedrig' (darunter) oder None (im Rahmen bzw. kein Vergleich)."""
    if _n(soll) is None or _n(ist) is None or soll <= 0:
        return None
    a = (ist - soll) / soll
    return "hoch" if a >= grenze - 1e-9 else "niedrig" if a <= -grenze + 1e-9 else None


def rest_wie_geplant(v, ist):
    """Plan Arbeitsabläufe W9: alle noch leeren Ist-Werte auf das Soll setzen (Stangen je Gruppe, Laserzeit, Rüsten,
    Zusatzarbeiten, Zukauf, Sonstiges 0, Erlös = Verkaufspreis, Baugruppen); eingetragene Werte bleiben, die
    Meterpreise bleiben leer (= kalkuliert). v = vergleich(...) mit diesem ist. Ergebnis: (neues ist, Anzahl)."""
    ist = dict(ist or {})
    n = 0

    def setzen(d, name, wert):
        nonlocal n
        if _n(d.get(name)) is None and wert is not None:
            d[name] = wert
            n += 1
    stangen = dict(ist.get("stangen") or {})
    for g in v["gruppen"]:
        setzen(stangen, g["schluessel"], g["soll"])
    if stangen:
        ist["stangen"] = stangen
    z = {x["text"]: x for x in v["zeilen"]}
    setzen(ist, "laser_h", z["Laserzeit"].get("ist_menge", z["Laserzeit"]["soll_menge"]))   # V3b: aus den Teilen
    setzen(ist, "ruest_min", z["Rüsten + Stangenwechsel"]["soll_menge"])
    setzen(ist, "zusatz", z["Gewinde und Zusatzarbeiten"]["soll"])
    setzen(ist, "zukauf", z["Zukaufteile (Einstand)"]["soll"])
    setzen(ist, "sonstiges", 0.0)
    if "Fracht" in z:
        setzen(ist, "fracht", z["Fracht"]["soll"])
    if "Ausschuss" in z:
        setzen(ist, "ausschuss", 0.0)
        setzen(ist, "ausschuss_stk", 0)
    setzen(ist, "erloes", v["erloes"]["soll"])
    einheiten = {name: einheit for name, _, einheit, _ in BG_FELDER}
    bg_zeilen = [x for x in v["zeilen"] if x.get("bg_id") is not None]
    if bg_zeilen:
        bg = {k: dict(e) for k, e in (ist.get("baugruppen") or {}).items()}
        for x in bg_zeilen:
            setzen(bg.setdefault(x["bg_id"], {}), x["bg_feld"],
                   x["soll_menge"] if einheiten[x["bg_feld"]] == "h" else x["soll"])
        ist["baugruppen"] = bg
    return ist, n


def erfasst(ist):
    """True, wenn mindestens ein Ist-Wert eingetragen ist."""
    ist = ist or {}
    return any(_n(v) is not None for v in (ist.get("laufzeit") or {}).values()) or \
        any(_n(ist.get(n)) is not None for n, _, _ in FELDER) or \
        any(_n(v) is not None for n in ("stangen", "meterpreis") for v in (ist.get(n) or {}).values()) or \
        any(_n(e.get(n)) is not None or e.get("grund") for e in (ist.get("baugruppen") or {}).values()
            for n in [x[0] for x in BG_FELDER] + ["grund"])


# ------------------------------------------------------------------ Auswertung über alle Aufträge (P0-2)
MENGEN_KLASSEN = ((10, "1–10 Teile"), (100, "11–100 Teile"), (1000, "101–1.000 Teile"), (None, "über 1.000 Teile"))
MERKMALE = {"kostenart": "Kostenart", "maschine": "Maschine", "werkstoff": "Werkstoff", "profil": "Profil",
            "menge": "Stückzahl"}


def mengen_klasse(teile):
    for grenze, text in MENGEN_KLASSEN:
        if grenze is None or (teile or 0) <= grenze:
            return text


# ------------------------------------------------------------------ Laufzeit je Teil (Vorschlag V3b, 31.10.2026)
def sd_schluessel(maschine, sd):
    """Schlüssel einer Schneiddaten-Zeile für die Kennwerte: (Maschine, Werkstoff-ID oder 'Kategorie …', Wandstärke
    bis, Gas)."""
    wer = sd.get("werkstoff_id") or f"Kategorie {sd.get('kategorie') or '?'}"
    return [maschine or "", wer, sd.get("wand_bis"), sd.get("gas") or ""]


def teile_soll(kopf, positionen, kalk_zeilen, k, tabellen):
    """Laserteile mit Soll-Laufzeit je Teil [s] (laser_netto der Kalkulation) und der Schneiddaten-Zeile, aus der die
    Zeit stammt: [dict(id, pos, artikel, profil, werkstoff, soll_s, schluessel)]."""
    out = []
    for p, z in zip(positionen, kalk_zeilen or ()):
        if not z or not p.get("profil_id") or not p.get("id") or not _n(z.get("laser_netto")):
            continue
        m = rechnen.maschine_abweichend(p, kopf) or kopf.get("maschine")    # Maschine je Position (MACH-006)
        w = rechnen.position_werte(p, rechnen.kopf_von(p, kopf), k, tabellen)
        if w.get("wand_schneiden") is None:
            continue
        sd = rechnen.schneiddaten(m, p.get("werkstoff_id"), w["wand_schneiden"], tabellen,
                                  rechnen.kategorie(p.get("werkstoff_id"), k), rechnen.werkstoff_schneiden(p, k))
        if not sd:
            continue
        out.append(dict(id=p["id"], pos=p.get("pos"), artikel=p.get("artikel") or "", profil=p["profil_id"],
                        werkstoff=p.get("werkstoff_id") or "", soll_s=z["laser_netto"], stueck=z.get("stueck"),
                        schluessel=sd_schluessel(m, sd),
                        # Phase 4 E7: Zeit je Baustein, Faktoren der Maschine und Faktor Laserzeit beim Speichern
                        bausteine=None if z.get("zeit_manuell") == "ja" else rechnen.bausteine(z),
                        faktoren=rechnen.baustein_faktoren(k.maschinen.get(m),
                                                           rechnen.kategorie(p.get("werkstoff_id"), k)),
                        f_laser=_n(z.get("faktor_laserzeit")) or 1.0))
    return out


def teile_ist_h(positionen, kalk_zeilen, ist):
    """Ist-Laserzeit [h] aus der Laufzeit je Teil, nur wenn sie für alle Laserteile eingetragen ist, sonst None."""
    je = (ist or {}).get("laufzeit") or {}
    if not je:
        return None
    h, alle = 0.0, True
    for p, z in zip(positionen, kalk_zeilen or ()):
        if not z or not _n(z.get("laser_netto")):
            continue
        s = _n(je.get(str(p.get("id"))))
        if s is None:
            alle = False
            break
        h += s * (z.get("stueck") or 0) / 3600
    return h if alle else None


def soll_stand(v, kopf, positionen, ergebnis, k=None, teile=None):
    """Soll und Ist der Nachkalkulation, wie sie beim Speichern gerechnet waren (Grundlage der Auswertung und der
    Kennwert-Vorschläge, ohne die Angebote neu zu rechnen): Maschine, Werkstoffe, Kategorien, Profile, Teile, je
    Kostenart [Text, Feld, Einheit, Menge Soll, Menge Ist, Soll €, Ist €, erfasst], Erlös und Deckungsbeitrag."""
    laser = [p for p in positionen if p.get("profil_id") and isinstance(p.get("stueck"), (int, float))]
    kat = sorted({str((k.werkstoffe.get(p.get("werkstoff_id")) or {}).get("kategorie") or "") for p in laser}
                 - {""}) if k is not None else []
    masch = [m or "" for m in rechnen.maschinen_im_angebot(kopf, positionen)]
    return dict(maschine=kopf.get("maschine") or "", maschinen=masch if len(masch) > 1 else None, werkstoffe=sorted({str(p.get("werkstoff_id") or "") for p in laser} - {""}),
                kategorien=kat, profile=sorted({str(p["profil_id"]) for p in laser}),
                teile=int(sum(p["stueck"] for p in laser)), kennung=(ergebnis or {}).get("kennung"),
                zeilen=[[z["text"], z.get("feld") or z.get("bg_feld") or "", z["einheit"], z["soll_menge"],
                         z["ist_menge"], z["soll"], z["ist"], z["erfasst"] == "ja"] for z in v["zeilen"]],
                erloes=[v["erloes"]["soll"], v["erloes"]["ist"], v["erloes"]["erfasst"] == "ja"],
                db=[v["db"]["soll"], v["db"]["ist"]],
                laufzeit=[[t["id"], t["soll_s"], t["schluessel"], t.get("bausteine"), t.get("faktoren"),
                           t.get("f_laser")] for t in teile or ()])


def faelle(db):
    """Nachkalkulierte Angebote mit Soll-Stand: [dict(nummer, datum, ist, soll=soll_stand)]; ohne: in 'ohne' gezählt.
    Ergebnis (Fälle, Anzahl ohne Soll-Stand)."""
    out, ohne = [], 0
    for a in db.angebote():
        if not a.get("nachkalkuliert"):
            continue
        ist = db.angebot(a["id"]).get("nachkalkulation") or {}
        if not isinstance(ist.get("soll"), dict):
            ohne += 1
            continue
        out.append(dict(nummer=a.get("nummer"), datum=ist.get("am") or "", ist=ist, soll=ist["soll"]))
    return out, ohne


def auswertung(db, merkmal="kostenart"):
    """Abweichungen über alle nachkalkulierten Aufträge, gruppiert nach merkmal (MERKMALE) und Kostenart. Nur
    erfasste Ist-Werte zählen (leere Ist-Werte sind keine Nullkosten und auch nicht 'wie geplant'). Ein Auftrag mit
    mehreren Werkstoffen bzw. Profilen zählt in jeder seiner Gruppen. Ergebnis dict(zeilen=[dict(gruppe, kostenart,
    n, soll, ist, abweichung, prozent, median, streuung)], auftraege, ohne_soll, ausschuss=dict(teile, stueck,
    quote))."""
    import statistics
    fl, ohne = faelle(db)
    gruppen = {}
    teile = stk = 0
    for f in fl:
        s = f["soll"]
        werte = {"kostenart": ["alle"], "maschine": s.get("maschinen") or [s.get("maschine") or "?"], "werkstoff": s.get("werkstoffe") or ["?"],
                 "profil": s.get("profile") or ["?"], "menge": [mengen_klasse(s.get("teile"))]}[merkmal]
        a_stk = _n(f["ist"].get("ausschuss_stk"))
        if a_stk is not None:
            teile += s.get("teile") or 0
            stk += a_stk
        for text, _feld, _e, _sm, _im, soll, ist, erfasst in s.get("zeilen") or ():
            if not erfasst:
                continue
            for w in werte:
                gruppen.setdefault((w, text), []).append((soll, ist))
    zeilen = []
    for (g, text), paare in sorted(gruppen.items(), key=lambda x: (str(x[0][0]), str(x[0][1]))):
        soll, ist = sum(p[0] for p in paare), sum(p[1] for p in paare)
        q = [p[1] / p[0] for p in paare if p[0] > 0]
        med = statistics.median(q) if q else None
        zeilen.append(dict(gruppe=g, kostenart=text, n=len(paare), soll=soll, ist=ist, abweichung=ist - soll,
                           prozent=100 * (ist - soll) / soll if soll else None, median=med,
                           streuung=statistics.median(abs(x - med) for x in q) if q else None))
    return dict(zeilen=zeilen, auftraege=len(fl), ohne_soll=ohne,
                ausschuss=dict(teile=teile, stueck=stk, quote=stk / teile if teile else None))


# ------------------------------------------------------------------ Rückblick für Wiederholteile (Vorschlag K4)
RUECKBLICK_GRENZE = 0.10        # ab so viel Abweichung der Laserzeit meldet der Angebots-Check einen Hinweis


def rueckblick(nk, position_id):
    """Wie es beim letzten Auftrag lief (Vorschlag K4, Patrick 02.11.2026 „K4a“): aus der gespeicherten
    Nachkalkulation eines Angebots (angebote.nachkalkulation) für eine Position dict(laser_soll_s, laser_ist_s,
    laser_abw (Anteil, Ist ÷ Soll − 1; je Teil, sonst der ganze Auftrag), laser_quelle ('Teil'/'Auftrag'),
    ruesten_abw_min, ausschuss_quote, db_h_soll, db_h_ist) oder None ohne Ist-Werte. Ändert keinen Preis."""
    if not isinstance(nk, dict) or not isinstance(nk.get("soll"), dict):
        return None
    soll = nk["soll"]
    out = dict(laser_soll_s=None, laser_ist_s=None, laser_abw=None, laser_quelle=None, ruesten_abw_min=None,
               ausschuss_quote=None, db_h_soll=None, db_h_ist=None)
    je = nk.get("laufzeit") or {}
    for pid, soll_s, *_ in soll.get("laufzeit") or ():
        if str(pid) == str(position_id) and _n(soll_s) and _n(je.get(str(pid))) is not None:
            out.update(laser_soll_s=soll_s, laser_ist_s=_n(je[str(pid)]), laser_abw=_n(je[str(pid)]) / soll_s - 1,
                       laser_quelle="Teil")
    laser = _zeile(soll, "Laserzeit")
    if out["laser_abw"] is None and laser and laser[7] and _n(laser[3]) and _n(laser[4]) is not None:
        out.update(laser_abw=laser[4] / laser[3] - 1, laser_quelle="Auftrag")
    r = _zeile(soll, "Rüsten + Stangenwechsel")
    if r and r[7] and _n(r[3]) is not None and _n(r[4]) is not None:
        out["ruesten_abw_min"] = r[4] - r[3]
    a_stk, teile = _n(nk.get("ausschuss_stk")), _n(soll.get("teile"))
    if a_stk is not None and teile:
        out["ausschuss_quote"] = a_stk / teile
    dbw = soll.get("db") or [None, None]
    if laser and _n(laser[3]):
        out["db_h_soll"] = _n(dbw[0]) / laser[3] if _n(dbw[0]) is not None else None
        h_ist = _n(laser[4]) if laser[7] else None
        if h_ist and _n(dbw[1]) is not None:
            out["db_h_ist"] = dbw[1] / h_ist
    if all(out[n] is None for n in ("laser_abw", "ruesten_abw_min", "ausschuss_quote", "db_h_ist")):
        return None
    return out


def rueckblick_text(r):
    """Kurztext, z. B. 'letztes Mal: Laser +18 % je Teil, Rüsten +25 min, Ausschuss 3 %, DB 96 €/h Laser (Soll 140)'."""
    from .stammdaten import zahl_als_text as zahl
    if not r:
        return ""
    teile = []
    if r["laser_abw"] is not None:
        teile.append(f"Laser {'+' if r['laser_abw'] >= 0 else '−'}{zahl(abs(100 * r['laser_abw']), 0)} %"
                     + (" je Teil" if r["laser_quelle"] == "Teil" else ""))
    if r["ruesten_abw_min"] is not None and abs(r["ruesten_abw_min"]) >= 0.5:
        teile.append(f"Rüsten {'+' if r['ruesten_abw_min'] >= 0 else '−'}{zahl(abs(r['ruesten_abw_min']), 0)} min")
    if r["ausschuss_quote"]:
        teile.append(f"Ausschuss {zahl(100 * r['ausschuss_quote'], 1)} %")
    if r["db_h_ist"] is not None:
        teile.append(f"DB {zahl(r['db_h_ist'], 0)} €/h Laser"
                     + (f" (Soll {zahl(r['db_h_soll'], 0)})" if r["db_h_soll"] is not None else ""))
    return "letztes Mal: " + ", ".join(teile) if teile else ""


# ------------------------------------------------------------------ Kennwert-Quellen (kennwerte.py)
def _zeile(s, text):
    return next((z for z in s.get("zeilen") or () if z[0] == text), None)


def faelle_laserzeit(db):
    """Laserzeit Soll/Ist [h] je Maschine und Werkstoff-Kategorie; nur Aufträge mit einer Kategorie und erfasster
    Laserzeit."""
    out = []
    for f in faelle(db)[0]:
        s, z = f["soll"], _zeile(f["soll"], "Laserzeit")
        if z and z[7] and len(s.get("kategorien") or ()) == 1 and s.get("maschine") and not s.get("maschinen") \
                and _n(z[3]) and _n(z[4]) is not None:
            out.append(dict(schluessel=(s["maschine"], s["kategorien"][0]), soll=z[3], ist=z[4], angebot=f["nummer"],
                            datum=f["datum"]))
    return out


LASERZEIT_MINDESTENS = 3       # Startseite: Soll/Ist der Laserzeit erst ab so vielen Aufträgen je Maschine


def laserzeit_je_maschine(db, mindestens=LASERZEIT_MINDESTENS, fl=None):
    """Laserzeit Soll/Ist je Maschine über alle nachkalkulierten Aufträge mit erfasster Laserzeit (Startseite,
    Optimierungsplan D2). Nur Maschinen mit mindestens so vielen Aufträgen. Ergebnis [dict(maschine, n, soll, ist,
    prozent)] nach Maschine; prozent > 0 = Ist länger als geplant. fl = faelle(db)[0] (None = lesen)."""
    je = {}
    for f in faelle(db)[0] if fl is None else fl:
        s, z = f["soll"], _zeile(f["soll"], "Laserzeit")
        if z and z[7] and s.get("maschine") and not s.get("maschinen") and _n(z[3]) and _n(z[4]) is not None:
            je.setdefault(s["maschine"], []).append((z[3], z[4]))
    out = []
    for m in sorted(je):
        paare = je[m]
        soll, ist = sum(p[0] for p in paare), sum(p[1] for p in paare)
        if len(paare) >= mindestens and soll > 0:
            out.append(dict(maschine=m, n=len(paare), soll=soll, ist=ist, prozent=100 * (ist - soll) / soll))
    return out


def anwenden_laserzeit(db, schluessel, faktor):
    """Vorschübe der Schneiddaten dieser Maschine und Kategorie ÷ Faktor (Ist länger als Soll = langsamer)."""
    maschine, kat = schluessel
    werkstoff_kat = {z.get("werkstoff_id"): z.get("kategorie") for z in db.zeilen("werkstoffe")}
    aend = []
    for z in db.zeilen("schneiddaten"):
        k_z = z.get("kategorie") or werkstoff_kat.get(z.get("werkstoff_id"))
        if z.get("maschinen_id") != maschine or k_z != kat:
            continue
        for feld in ("vorschub_gross", "vorschub_mittel", "vorschub_klein", "vorschub_gravur"):
            if isinstance(z.get(feld), (int, float)):
                neu = max(1.0, round(z[feld] / faktor))
                db.aendern("schneiddaten", z["id"], feld, neu)
                aend.append(["schneiddaten", z["id"], feld, z[feld], neu])
    return aend


def faelle_ruesten(db):
    """Rüsten + Stangenwechsel Soll/Ist [min] je Maschine (nur Vorschlag: Rüstzeiten stehen im Angebot und in den
    Einstellungen, ein Faktor lässt sich nicht eindeutig zuordnen)."""
    out = []
    for f in faelle(db)[0]:
        s, z = f["soll"], _zeile(f["soll"], "Rüsten + Stangenwechsel")
        if z and z[7] and s.get("maschine") and not s.get("maschinen") and _n(z[3]) and _n(z[4]) is not None:
            out.append(dict(schluessel=(s["maschine"],), soll=z[3], ist=z[4], angebot=f["nummer"], datum=f["datum"]))
    return out


def faelle_laserzeit_teil(db):
    """Laufzeit je Teil Soll/Ist [s] je Schneiddaten-Zeile (Maschine, Werkstoff/Kategorie, Wandstärke, Gas); jedes
    Laserteil mit eingetragener Ist-Laufzeit ist ein Fall (V3b: genauer als die Laserzeit des ganzen Auftrags)."""
    out = []
    for f in faelle(db)[0]:
        je = f["ist"].get("laufzeit") or {}
        for pid, soll_s, schl, *_ in f["soll"].get("laufzeit") or ():
            ist_s = _n(je.get(str(pid)))
            if ist_s is not None and _n(soll_s):
                out.append(dict(schluessel=tuple(schl), soll=soll_s, ist=ist_s, angebot=f["nummer"], datum=f["datum"]))
    return out


def anwenden_laserzeit_teil(db, schluessel, faktor):
    """Vorschübe genau dieser Schneiddaten-Zeile(n) ÷ Faktor (Ist länger als Soll = langsamer)."""
    maschine, wer, wand_bis, gas = schluessel
    kat = wer[len("Kategorie "):] if str(wer).startswith("Kategorie ") else None
    aend = []
    for z in db.zeilen("schneiddaten"):
        passt = (z.get("maschinen_id") == maschine and z.get("wand_bis") == wand_bis and (z.get("gas") or "") == gas
                 and (z.get("werkstoff_id") == wer if kat is None else not z.get("werkstoff_id") and z.get("kategorie") == kat))
        if not passt:
            continue
        for feld in rechnen.VORSCHUB_FELDER:
            if isinstance(z.get(feld), (int, float)):
                neu = max(1.0, round(z[feld] / faktor))
                db.aendern("schneiddaten", z["id"], feld, neu)
                aend.append(["schneiddaten", z["id"], feld, z[feld], neu])
    return aend


def _quellen():
    from . import kennwerte
    kennwerte.register_quelle("laserzeit_teil", "Laufzeit je Teil (Maschine, Werkstoff, Wandstärke bis, Gas) → "
                              "Vorschübe dieser Schneiddaten", faelle_laserzeit_teil, anwenden_laserzeit_teil)
    kennwerte.register_quelle("laserzeit", "Laserzeit (Maschine, Kategorie) → Vorschübe", faelle_laserzeit,
                              anwenden_laserzeit)
    kennwerte.register_quelle("ruesten", "Rüsten + Stangenwechsel (Maschine), nur Vorschlag", faelle_ruesten)


_quellen()
