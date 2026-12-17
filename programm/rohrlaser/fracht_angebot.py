"""Fracht im Angebot und in den Staffelpreisen (ohne Oberfläche).

Angebotskopf:
- fracht_modus: manuell (leer, wie bisher: Betrag 'fracht' von Hand), berechnet (Betrag aus der Frachtberechnung,
  Eingaben und Tarif-Snapshot in fracht_sendung), keine Fracht (Abholung, ab Werk) oder im Artikelpreis enthalten
  (beide 0 € in der Kalkulation, Hinweis im Angebot; so wird Fracht nie doppelt berechnet).
- fracht_umlage: je Stück (leer, wie bisher) oder nach Gewicht (Anteil des Teilegewichts am Gesamtgewicht; fehlt
  einer Position das Gewicht, wird im ganzen Angebot je Stück verteilt, mit Hinweis). Neue Angebote: nach Gewicht.
- fracht_sendung: JSON {sendung, snapshot, gesamt, text, lht_standard, lht_langgut, paletten, alternative} aus der
  Frachtberechnung (alternative: Tarifkopie der anderen Versandart Paket/Palette für die Staffeln, ab 0.9.381).
- fracht_auto = ja ('Fracht automatisch berechnen', Vorgabe aus): Ziel-PLZ (zwei Stellen reichen) und Land
  (fracht_plz, fracht_land), Gewicht aus den Positionen, Ladungsträger per Packvorschlag, Tarif automatisch,
  Versandart aus den Einstellungen, nur Zuschläge mit Bedingung 'immer'. Zone und Tarif werden beim Setzen des
  Hakens bzw. beim Ändern der PLZ festgehalten (Tarifkopie); jede Änderung der Positionen rechnet damit neu.

Staffelpreise: Im Modus 'berechnet' rechnet jede Mengenstufe Nettogewicht, Ladungsträger (Packvorschlag) und
Fracht mit dem gespeicherten Tarif-Snapshot neu; in den übrigen Modi gilt der Betrag des Angebots für alle Mengen.
"""
import json

from . import design
from . import entfernung, paletten
from .angebot import ist_baugruppe

PALETTEN_EINST = ("palette_hoehe_gesamt", "palette_max_brutto", "palette_mischen", "palette_fuellgrad",
                  "palette_zwischenlage",
                  # Packkern 3.0 (25.11.2026): ältere gespeicherte Frachtberechnungen haben die Schlüssel nicht und
                  # packen bitgleich wie bisher (paletten._kern3)
                  "palette_packkern", "palette_ueberstand", "palette_max_teillaenge", "palette_rand", "palette_abstand", "palette_sortenrein",
                  "palette_max_artikel", "palette_verschachteln", "palette_drehen", "palette_modus",
                  # Patrick 29.11.2026: 20 Pakete statt Europalette; ältere Berechnungen ohne Schlüssel: keine Grenze
                  "fracht_paket_max")


def paket_max(paletten_werte):
    """Höchstzahl Pakete je Sendung (Einstellung fracht_paket_max, 0/leer = keine Grenze)."""
    try:
        n = int(float((paletten_werte or {}).get("fracht_paket_max") or 0))
    except (TypeError, ValueError):
        return 0
    return max(n, 0)


def zu_viele_pakete(lht, paletten_werte):
    """True, wenn die Kartons lht [dict(lht_id, anzahl)] über der Höchstzahl Pakete liegen."""
    n = paket_max(paletten_werte)
    return bool(n) and sum(int(t.get("anzahl") or 0) for t in lht or ()) > n

MANUELL, BERECHNET, KEINE, ENTHALTEN = "manuell", "berechnet", "keine Fracht", "im Artikelpreis enthalten"
MODI = (MANUELL, BERECHNET, KEINE, ENTHALTEN)
JE_STUECK, NACH_GEWICHT = "je Stück", "nach Gewicht"
# Fracht 2.0 (Patrick 25.11.2026): nach Packvolumen (paletten.packmass) bzw. als eigene Zeile im Angebot
NACH_VOLUMEN, EIGENE = "nach Volumen", "eigene Position"
UMLAGEN = (JE_STUECK, NACH_GEWICHT, NACH_VOLUMEN, EIGENE)
UMLAGE_NEU = NACH_GEWICHT          # Vorgabe für neue Angebote (Entscheidung 3B); ältere Angebote: leer = je Stück


def modus(kopf):
    return kopf.get("fracht_modus") or MANUELL


def umlage(kopf):
    return kopf.get("fracht_umlage") or JE_STUECK


def daten(kopf):
    """Gespeicherte Frachtberechnung des Angebots (dict) oder None."""
    d = kopf.get("fracht_sendung")
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            return None
    return d if isinstance(d, dict) else None


def wirksam(kopf):
    """Frachtbetrag, der in die Kalkulation eingeht (€): manuell und berechnet = Feld 'fracht', sonst 0."""
    if modus(kopf) in (KEINE, ENTHALTEN):
        return 0.0
    w = kopf.get("fracht")
    return float(w) if isinstance(w, (int, float)) and not isinstance(w, bool) else 0.0


def auto(kopf):
    return kopf.get("fracht_auto") == "ja"


def betrag_angebot(kopf, positionen, werte):
    """Fracht des Angebots für die Kalkulation: (Betrag, Text, Fehler). Automatisch: aus den aktuellen Positionen
    mit der Tarifkopie (wie eine Staffelstufe); sonst der Betrag aus dem Kopf (wirksam)."""
    if auto(kopf) and modus(kopf) == BERECHNET:
        return stufe(kopf, positionen, werte)
    return wirksam(kopf), "", ""


def ziel_aus_kunde(kunde):
    """(PLZ, Land) aus der Lieferanschrift bzw. Anschrift des Kunden, sonst ('', 'DE'). Die volle PLZ trifft die Zone
    genau; von Hand reichen zwei Ziffern (dann gilt bei mehreren Zonen im Bereich die teurere)."""
    from . import fracht
    if not kunde:
        return "", "DE"
    if kunde.get("liefer_plz"):
        plz, land = kunde["liefer_plz"], kunde.get("liefer_land")
    else:
        plz, land = kunde.get("plz") or fracht.plz_aus_text(kunde.get("plz_ort")), kunde.get("land")
    plz = "".join(c for c in str(plz or "") if c.isdigit())
    return plz, (land or "DE").upper()


def auto_rechnen(fdaten, kopf, positionen, werte, kunde, einst):
    """Frachtberechnung für 'Fracht automatisch berechnen' mit den aktuellen Frachtdaten (fdaten) und Einstellungen
    (einst: absender_plz, absender_land, fracht_versandart, fracht_lht_standard, fracht_lht_langgut).
    Ergebnis: dict für fracht_sendung (mit snapshot, gesamt, text oder fehler)."""
    from . import fracht
    netto, laenge, fehlt = ware(positionen, werte)
    s = dict(datum=kopf.get("datum") or fracht.heute(), land=(kopf.get("fracht_land") or "DE").upper(),
             plz=(kopf.get("fracht_plz") or "").strip(), absender_plz=einst.get("absender_plz"),
             absender_land=einst.get("absender_land") or "DE", versandart=einst.get("fracht_versandart") or None,
             kundennr=kopf.get("kundennr"), lieferbedingung=(kunde or {}).get("lieferbedingung"),
             netto=netto, max_laenge=laenge or None, auto=True,
             # gewählte Zusatzleistungen (Avis, Hebebühne …) bleiben bei jeder Neuberechnung (C-2026-004 P1, Befund R3)
             leistungen=dict(((daten(kopf) or {}).get("sendung") or {}).get("leistungen") or {}),
             umwegfaktor=(einst or {}).get("fracht_umwegfaktor"))
    if isinstance(kopf.get("fracht_km"), (int, float)) and kopf["fracht_km"] > 0:
        s.update(km=kopf["fracht_km"], km_quelle=entfernung.QUELLE_HAND)
    entfernung.ergaenzen(s)
    d = dict(sendung=s, snapshot=None, gesamt=None, text="", lht_standard=einst.get("fracht_lht_standard"),
             lht_langgut=einst.get("fracht_lht_langgut"))
    if (einst or {}).get("fracht_packmittel_kosten") == "ja":     # Fracht 2.0: Packmittelkosten aus der Packliste
        d["packmittel_aktiv"] = True
    if not s["plz"]:
        d["fehler"] = "Ziel-PLZ fehlt"
        return d
    if fehlt:
        d["fehler"] = f"Gewicht fehlt bei Pos. {', '.join(fehlt)}"
        return d
    d["paletten"] = paletten_einst(einst)
    zurueck = None
    alt = daten(kopf) or {}
    plan = None
    if alt.get("packplan"):       # Packplan von Hand bleibt bei jeder Neuberechnung erhalten (A-2026-003)
        d["packplan"] = alt["packplan"]
        plan, erg_plan, grund_plan = packplan_der(d, positionen, werte, fdaten.get("lht", []))
        if plan is not None:
            from . import packplan as pp
            s["lht"] = pp.lht_liste(plan, erg_plan, fdaten.get("lht", []))
        elif grund_plan:
            d["hinweis_plan"] = grund_plan
    if plan is not None:
        pass
    elif ist_paket(s):              # Paketversand: günstigster Karton, nie Palette (ein Paket-Tarif kennt keine)
        k = paletten.guenstigster_karton(positionen, werte, fdaten.get("lht", []), d["paletten"],
                                         lambda lht: fracht.rechnen(fdaten, dict(s, lht=lht)).get("gesamt"))
        if k is not None and zu_viele_pakete(k["lht"], d["paletten"]):
            anzahl = sum(t["anzahl"] for t in k["lht"])
            zurueck = (s["versandart"], k["lht"])      # ohne Paletten-Tarif doch als Pakete
            s["versandart"] = None
            d["hinweis_paket"] = (f"{anzahl} Pakete, mehr als {paket_max(d['paletten'])} (Einstellung „Paketversand: "
                                  "höchstens … Pakete“): Fracht als Palette gerechnet")
        elif k is not None:
            s["lht"] = k["lht"]
        else:                     # passt in keinen Karton: als Palette (F1), Versandart ohne Paket
            s["versandart"] = None
            d["hinweis_paket"] = "Teile passen in keinen Karton: Fracht als Palette gerechnet"
    pack_hinweise = []
    if not s.get("lht"):
        s["lht"], pack_hinweise = paletten.ladung(positionen, werte, fdaten.get("lht", []), d["lht_standard"],
                                                  d["lht_langgut"], d["paletten"])
    e = fracht.rechnen(fdaten, s)
    if e.get("gesamt") is None and zurueck is not None:
        s["versandart"], s["lht"] = zurueck
        d["hinweis_paket"] = "Kein Tarif für Paletten: Fracht trotz vieler Pakete als Paketversand gerechnet"
        e = fracht.rechnen(fdaten, s)
    if e.get("snapshot"):
        d["alternative"] = alternative(fdaten, s, d["lht_standard"])
    d.update(snapshot=e.get("snapshot"), gesamt=e.get("gesamt"), text=fracht.zusammenfassung(e),
             zone=(e.get("zone_empfang") or {}).get("text"), km_text=s.get("km_text"), hinweise=e.get("hinweise", []) + e.get("warnungen", []))
    if d.get("hinweis_paket"):
        d["hinweise"].insert(0, d.pop("hinweis_paket"))
    # Patrick 03.12.2026 (A-2026-003, D-1): Überlänge auf der Palette gehört sichtbar zur Fracht
    d["hinweise"][:0] = [h for h in pack_hinweise if paletten.UEBERLAENGE in h]
    if d.get("hinweis_plan"):
        d["hinweise"].insert(0, d.pop("hinweis_plan"))
    if e.get("snapshot") and e.get("gesamt") is not None and plan is None:
        # wie jede Staffelmenge die günstigste Ladung (F1/F2), damit Feld Frachtkosten und Stufe gleich rechnen
        v = _varianten(d, s, positionen, werte)
        if v and round(v[0]["gesamt"], 2) < round(e["gesamt"], 2):
            e2 = fracht.nachrechnen(v[0]["snapshot"], v[0]["sendung"])
            if e2.get("gesamt") is not None:
                if v[0]["haupt"]:
                    s["lht"] = v[0]["lht"]
                d.update(gesamt=e2["gesamt"], text=fracht.zusammenfassung(e2))
        if v and v[0].get("guenstiger"):       # D-3: günstigere Ladung nur als Hinweis
            g = v[0]["guenstiger"]
            d["guenstiger"] = dict(gesamt=g["gesamt"], lht=g["lht"], paket=g["paket"])
            d["hinweise"].append(paletten.guenstiger_text(g, fracht.euro))
    if e.get("gesamt") is None:
        d["fehler"] = "; ".join(e.get("fehler") or ["nicht berechnet"])
        if not s["versandart"] and "Mehrere Tarife" in d["fehler"]:
            d["fehler"] += " (Einstellungen › Frachtkosten: 'Versandart für automatische Fracht' festlegen)"
    return d


KEIN_KARTON = ("Paketversand: die Teile passen in keinen Karton (zu lang, zu schwer oder ohne Maße/Gewicht) – "
               "Palette wählen oder Fracht von Hand")


def ist_paket(s, snapshot=None):
    """Wird die Sendung als Paket verschickt? Versandart Paket, oder (ältere Berechnungen) alle Ladungsträger der
    Sendung sind Kartons."""
    from .fracht import PAKET
    if (s or {}).get("versandart") == PAKET:
        return True
    arten = {z.get("lht_id"): z.get("art") for z in (snapshot or {}).get("lht", [])}
    lht = [x.get("lht_id") for x in (s or {}).get("lht") or ()]
    return bool(lht) and all(arten.get(i) == paletten.KARTON for i in lht)


def paletten_einst(einst):
    """Rechenwerte der Paletten (Einstellungen palette_…) für die gespeicherte Frachtberechnung."""
    return {n: (einst or {}).get(n) for n in PALETTEN_EINST}


def packplan_der(d, positionen, werte, lht_zeilen=None):
    """Packplan der gespeicherten Frachtberechnung d für diese Positionen (A-2026-003, Patrick 03.12.2026):
    (Plan, Ergebnis, None), wenn er die Fracht tragen kann; (None, None, Grund), wenn er veraltet ist (Mengen
    geändert, Teile offen); sonst (None, None, None). lht_zeilen: Ladehilfsmittel (Vorgabe: die der Tarifkopie)."""
    from . import packplan
    if not d or not d.get("packplan") or positionen is None or werte is None:
        return None, None, None
    if lht_zeilen is None:
        lht_zeilen = (d.get("snapshot") or {}).get("lht") or []
    plan, x = packplan.wirksam(d["packplan"], positionen, werte, lht_zeilen, d.get("paletten"))
    return (plan, x, None) if plan else (None, None, x)


def _pack_einst(d):
    """Pack-Einstellungen der gespeicherten Berechnung; mit Packplan ohne das alte Rezept von Hand (palette_hand
    galt nur für die Packung des Angebots, nie für andere Mengen – Befund H5 A-2026-003)."""
    p = d.get("paletten")
    if d.get("packplan") and isinstance(p, dict) and "palette_hand" in p:
        p = {k: v for k, v in p.items() if k != "palette_hand"}
    return p


def plan_nicht_genutzt(d, positionen, werte, grund=None):
    """Kurzer Grund, warum ein gespeicherter Packplan für diese Positionen nicht gilt (C-2026-004 P1, Befunde R4/R9):
    '' ohne Plan oder wenn er gilt. Gleiche Positionen mit anderen Stückzahlen (Staffelmenge, geänderte Menge) ->
    'automatische Packung: Packplan gilt für andere Stückzahlen', beschädigt -> eigener Text, sonst der Grund aus
    packplan.wirksam."""
    from . import packplan
    if not d or not d.get("packplan") or positionen is None or werte is None:
        return ""
    plan = packplan.lesen(d["packplan"])
    if not plan:
        return "automatische Packung: Packplan beschädigt, bitte neu anlegen"
    if plan.get("status") == packplan.VORSCHLAG:
        return ""
    soll_ = {k: n for k, n in packplan.soll(positionen, werte).items() if n}
    g = packplan.gepackt(plan)
    if set(g) == set(soll_) and g != soll_:
        return "automatische Packung: Packplan gilt für andere Stückzahlen"
    return "automatische Packung: " + (grund or "Packplan veraltet") if grund or g != soll_ else ""


def traeger_der_fracht(d, lht_zeilen, lg_id=None):
    """Standard-Ladungsträger, mit dem die gespeicherte Frachtberechnung d gerechnet hat (Palettenschein ohne Packplan
    packt damit wie die Fracht, C-2026-004 P1, Befund R2): der erste Ladungsträger der Sendung, der weder Langgut noch
    Karton ist und als Standard in Frage kommt. None ohne Berechnung oder bei Paketversand."""
    lht = ((d or {}).get("sendung") or {}).get("lht") or ()
    ids = {z["lht_id"] for z in paletten.kandidaten(lht_zeilen, lg_id)}
    return next((x.get("lht_id") for x in lht if x.get("lht_id") in ids and x.get("lht_id") != lg_id), None)


# Vertrauensstatus eines Frachtbetrags (C-2026-004 P2, Freigabe Patrick 05.12.2026): wie belastbar ist die Zahl?
VERTRAGSPREIS, BERECHNET_STATUS, RICHTWERT_STATUS = "Vertragspreis", "Berechnet", "Richtwert"
UNVOLLSTAENDIG, BESTAETIGT_STATUS = "Unvollständig", "Manuell bestätigt"
STATUS_FARBE = {VERTRAGSPREIS: design.GRUEN, BERECHNET_STATUS: design.AKZENT, RICHTWERT_STATUS: design.GELB_TEXT,
                UNVOLLSTAENDIG: design.ROT, BESTAETIGT_STATUS: "#5B3E99"}


def tarif_status(snap):
    """(Status, Grund) nach dem Tarif der Tarifkopie: Beispiel- oder Richtwerttarif -> Richtwert, Kundentarif oder
    Rahmenvertrag -> Vertragspreis, sonst Berechnet (Sondertarif, Standardtarif)."""
    t = (snap or {}).get("tarif") or {}
    kennung = f"{t.get('tarif_id') or ''} {t.get('bemerkung') or ''}"
    name = t.get("bezeichnung") or t.get("tarif_id") or "Tarif"
    # wie fracht_vergleich.preisart: Basis Richtwert/Schätzwert ist ein Richtwert, auch ohne Kennung im Namen
    if "BEISPIEL" in kennung or "RICHTWERT" in kennung or t.get("basis") in ("Richtwert", "Schätzwert"):
        return RICHTWERT_STATUS, f"{name}: Richtwert, kein Speditionsangebot"
    if t.get("kundennr") or t.get("tarifart") in ("Kundentarif", "Rahmenvertrag"):
        return VERTRAGSPREIS, f"{name} ({'Kundentarif' if t.get('kundennr') else t.get('tarifart')})"
    return BERECHNET_STATUS, f"{name} ({t.get('tarifart') or 'Standardtarif'})"


def vertrauen(kopf, positionen=None, werte=None, stufe=False, snap=None):
    """Vertrauensstatus der Fracht (C-2026-004 P2): dict(status, grund) oder None (keine Fracht, unfrei, im Preis).
    Vorrang: Unvollständig (Fehler, Gewicht oder Maße fehlen, Packplan veraltet/beschädigt) vor Manuell bestätigt
    (von Hand eingetragen oder Korrektur mit Begründung) vor dem Tarif (Richtwert, Vertragspreis, Berechnet).
    stufe=True: eine Staffelmenge, für die der Packplan des Angebots nicht gilt, ist normal (automatische Packung).
    snap: Tarifkopie, mit der gerechnet wurde (Staffel: ggf. die der anderen Versandart)."""
    m = modus(kopf)
    if m == MANUELL:
        return dict(status=BESTAETIGT_STATUS, grund="Betrag von Hand eingetragen") if wirksam(kopf) else None
    if m != BERECHNET:
        return None
    d = daten(kopf)
    if d and not d.get("snapshot") and d.get("gesamt") == 0:       # Lieferbedingung ohne Fracht
        return None
    if not d or d.get("fehler") or not d.get("snapshot"):
        return dict(status=UNVOLLSTAENDIG, grund=(d or {}).get("fehler") or "Fracht nicht berechnet")
    fehlt = []
    if positionen is not None and werte is not None:
        _, _, ohne_gewicht = ware(positionen, werte)
        if ohne_gewicht:
            fehlt.append(f"Gewicht fehlt bei Pos. {', '.join(ohne_gewicht)}")
        plan, _, grund_plan = packplan_der(d, positionen, werte)
        ohne_masse = [str(x.get("pos") or "?") for x in paletten.packstuecke(positionen, werte)
                      if not x.get("masse") and x.get("stueck")]
        if ohne_masse and plan is None:
            fehlt.append(f"Maße fehlen bei Pos. {', '.join(ohne_masse[:5])}"
                         f"{' …' if len(ohne_masse) > 5 else ''}: nur nach Gewicht gepackt")
        g = plan_nicht_genutzt(d, positionen, werte, grund_plan) if plan is None else ""
        if g and not (stufe and g.endswith("andere Stückzahlen")):
            fehlt.append(g)
    if fehlt:
        return dict(status=UNVOLLSTAENDIG, grund="; ".join(fehlt))
    k = korrektur(d)
    if k:
        return dict(status=BESTAETIGT_STATUS, grund=f"Korrektur von Hand: {k['begruendung']}")
    st, grund = tarif_status(snap or d["snapshot"])
    return dict(status=st, grund=grund)


def status_html(v):
    """'<b style=…>Status: Berechnet</b> – Grund' für Anzeigen; '' ohne Status."""
    if not v:
        return ""
    import html
    return (f"<b style='color:{STATUS_FARBE.get(v['status'], '#333')}'>Status: {html.escape(v['status'])}</b>"
            + (f" – {html.escape(v['grund'])}" if v.get("grund") else ""))


def _baugruppen_traeger(positionen, werte):
    """Mit Schweißbaugruppe im Angebot: {Index: (Stück, Gewicht je Stück oder None, Packmaße (l, b, h) oder None)} der
    Positionen, die Fracht tragen
    (paletten.packstuecke: die Baugruppe reist als ein Stück, Gewicht von Hand, sonst Summe ihrer Einzelteile; die
    Einzelteile nicht noch einmal). Ohne Baugruppe None (jede Position trägt sich selbst, wie bisher)."""
    if not any(ist_baugruppe(p) for p, w in zip(positionen, werte) if w is not None):
        return None
    return {x["i"]: (x["stueck"], x["gewicht"], x.get("masse")) for x in paletten.packstuecke(positionen, werte)}


def ware(positionen, werte):
    """Nettogewicht und längstes Teil der Ware. werte[i] = rechnen.position_werte (None = Position ohne Profil).
    Eine Schweißbaugruppe zählt einmal (_baugruppen_traeger), ihre Einzelteile nicht doppelt.
    Ergebnis: (netto kg, max. Länge mm, [Pos. ohne Gewicht])."""
    netto, laenge, fehlt = 0.0, 0.0, []
    traeger = _baugruppen_traeger(positionen, werte)
    for i, (p, w) in enumerate(zip(positionen, werte)):
        if w is None or not p.get("stueck"):
            continue
        if traeger is not None:
            laenge = max(laenge, float(p.get("laenge") or 0))
            if i not in traeger:          # Einzelteil einer Baugruppe: reist in ihr
                continue
            stk, g, masse = traeger[i]
            if masse:                     # Packmaß der Baugruppe kann länger sein als jedes Einzelteil
                laenge = max(laenge, float(masse[0]))
            if g is None:
                fehlt.append(str(p.get("pos") or "?"))
            else:
                netto += g * stk
            continue
        if w.get("gewicht") is None:
            fehlt.append(str(p.get("pos") or "?"))
            continue
        netto += w["gewicht"] * p["stueck"]
        laenge = max(laenge, float(p.get("laenge") or 0))
    return netto, laenge, fehlt


def anteile(positionen, werte, betrag, art):
    """Fracht je Teil für jede Position (Liste, None = nicht aktiv) und Hinweis.
    je Stück: betrag / Teile; nach Gewicht: betrag × Teilegewicht / Gesamtgewicht der Teile."""
    aktiv = [i for i, w in enumerate(werte) if w is not None]
    out = [None] * len(positionen)
    hinweis = ""
    traeger = _baugruppen_traeger(positionen, werte)
    if traeger is not None:         # Schweißbaugruppe: trägt die Fracht ihrer Einzelteile (ein Packstück)
        for i in aktiv:
            out[i] = 0.0
        teile = sum(stk for stk, _, _ in traeger.values())
        if art == NACH_GEWICHT:
            fehlt = [str(positionen[i].get("pos") or "?") for i, (_, g, _) in traeger.items() if not g]
            if not fehlt:
                gesamt = sum(stk * g for stk, g, _ in traeger.values())
                for i, (_, g, _) in traeger.items():
                    out[i] = betrag * g / gesamt if gesamt else 0.0
                return out, hinweis, NACH_GEWICHT
            hinweis = (f"Gewicht fehlt bei Pos. {', '.join(fehlt)}: Fracht in diesem Angebot je Stück verteilt"
                       if betrag else "")
        for i in traeger:
            out[i] = betrag / teile if teile else 0.0
        return out, hinweis, JE_STUECK
    teile = sum(positionen[i].get("stueck") or 0 for i in aktiv)
    if art == EIGENE:               # Fracht als eigene Zeile im Angebot: nicht in den Stückpreisen (eigene_position)
        for i in aktiv:
            out[i] = 0.0
        return out, hinweis, EIGENE
    if art == NACH_VOLUMEN:         # Anteil des Packvolumens (Packmaß L × B × H) am Gesamtvolumen
        vol = {}
        for i in aktiv:
            m = paletten.packmass(positionen[i], werte[i])
            vol[i] = (m[0] * m[1] * m[2]) if m and all(m) else None
        fehlt = [str(positionen[i].get("pos") or "?") for i in aktiv
                 if (positionen[i].get("stueck") or 0) > 0 and not vol[i]]
        if not fehlt:
            gesamt = sum(vol[i] * (positionen[i].get("stueck") or 0) for i in aktiv)
            for i in aktiv:
                out[i] = betrag * vol[i] / gesamt if gesamt else 0.0
            return out, hinweis, NACH_VOLUMEN
        hinweis = (f"Packmaß fehlt bei Pos. {', '.join(fehlt)}: Fracht in diesem Angebot je Stück verteilt"
                   if betrag else "")
        for i in aktiv:
            out[i] = betrag / teile if teile else 0.0
        return out, hinweis, JE_STUECK
    if art == NACH_GEWICHT:
        fehlt = [str(positionen[i].get("pos") or "?") for i in aktiv
                 if (positionen[i].get("stueck") or 0) > 0 and not werte[i].get("gewicht")]
        if fehlt:
            hinweis = (f"Gewicht fehlt bei Pos. {', '.join(fehlt)}: Fracht in diesem Angebot je Stück verteilt"
                       if betrag else "")
        else:
            gesamt = sum((werte[i].get("gewicht") or 0) * (positionen[i].get("stueck") or 0) for i in aktiv)
            for i in aktiv:
                out[i] = betrag * (werte[i].get("gewicht") or 0) / gesamt if gesamt else 0.0
            return out, hinweis, NACH_GEWICHT
    for i in aktiv:
        out[i] = betrag / teile if teile else 0.0
    return out, hinweis, JE_STUECK


def alternative(fdaten, sendung, lht_standard=None):
    """Tarifkopie der anderen Versandart für die Staffeln (Patrick 17.11.2026, F1): ist die Fracht als Paket
    berechnet, die der Palette (Versandart wie eingestellt, ohne Paket), sonst die des Paketversands. Ergebnis:
    dict(snapshot, paket, versandart) oder None (kein passender Tarif)."""
    from . import fracht
    s = dict(sendung or {})
    paket = not ist_paket(s, dict(lht=fdaten.get("lht", [])))
    if paket:
        kt = paletten.kartons(fdaten.get("lht", []))
        if not kt:
            return None
        lht, versandart = [dict(lht_id=kt[0]["lht_id"], anzahl=1)], fracht.PAKET
    else:
        kand = paletten.kandidaten(fdaten.get("lht", []), None)
        ids = [z["lht_id"] for z in kand]
        if not ids:
            return None
        lht = [dict(lht_id=lht_standard if lht_standard in ids else ids[0], anzahl=1)]
        versandart = None
    s.update(lht=lht, versandart=versandart, tarif_id=None, dienstleister=None, verpackung=None,
             frachtpflichtig=None)
    e = fracht.rechnen(fdaten, s)
    if e.get("gesamt") is None or not e.get("snapshot"):
        return None
    return dict(snapshot=e["snapshot"], paket=paket, versandart=versandart)


def _varianten(d, s, positionen, werte):
    """Alle Ladungen einer Mengenstufe mit Preis: je Tarifkopie (die des Angebots und ggf. die der anderen
    Versandart) jeder Standard-Ladungsträger (lange Teile auf Langgut) bzw. jede Kartongröße (F1, F2).
    Ergebnis: Liste dict(gesamt, snapshot, sendung, paket, haupt, std_id, lht), die gewählte zuerst (Betriebsstandard
    vor der günstigsten, D-3; dann mit 'guenstiger' = die günstigere Variante), sonst günstigste zuerst."""
    from . import fracht
    haupt = d["snapshot"]
    quellen = [(haupt, ist_paket(d.get("sendung"), haupt), (d.get("sendung") or {}).get("versandart"), True)]
    alt = d.get("alternative")
    if alt and alt.get("snapshot"):
        quellen.append((alt["snapshot"], bool(alt.get("paket")), alt.get("versandart"), False))
    out = []
    for snap, paket, versandart, ist_haupt in quellen:
        s2 = dict(s, versandart=versandart)

        def preis(lht, snap=snap, s2=s2):
            return fracht.nachrechnen(snap, dict(s2, lht=lht)).get("gesamt")
        lz = snap.get("lht", [])
        if paket:
            liste = paletten.karton_varianten(positionen, werte, lz, _pack_einst(d), preis)
        else:
            liste = paletten.guenstigste(positionen, werte, lz, d.get("lht_standard"), d.get("lht_langgut"),
                                         _pack_einst(d), preis)
        for x in liste:
            if x["gesamt"] is not None:
                out.append(dict(gesamt=x["gesamt"], snapshot=snap, sendung=dict(s2, lht=x["lht"]), paket=paket,
                                haupt=ist_haupt, std_id=x["std_id"], lht=x["lht"],
                                # mehr Pakete als erlaubt: hinten, die Palette geht vor, auch wenn rechnerisch billiger
                                zu_viele=paket and zu_viele_pakete(x["lht"], d.get("paletten"))))
    erlaubt = any(not x["zu_viele"] for x in out)
    out.sort(key=lambda x: (erlaubt and x["zu_viele"], round(x["gesamt"], 2), not x["haupt"], x["std_id"] != d.get("lht_standard"),
                            sum(t["anzahl"] for t in x["lht"]), x["std_id"]))
    # D-3 (Patrick 05.12.2026, C-2026-004 P1): Betriebsstandard vor der günstigsten Ladung, die günstigere als Hinweis
    out, billiger = paletten.standard_zuerst(out, d.get("lht_standard"))
    if out and billiger:
        out[0] = dict(out[0], guenstiger=billiger)
    return out


def sendung_der_menge(d, netto, max_laenge, positionen=None, werte=None):
    """Sendung einer Mengenstufe aus der gespeicherten Frachtberechnung d: neues Nettogewicht und längstes Teil,
    Verpackung und frachtpflichtiges Gewicht nach Tarif (von Hand eingetragene Werte gelten nur für die Menge des
    Angebots). Mit Positionen (Frachtberechnungen ab 0.9.87, 'paletten'): die günstigste Ladung (Patrick
    17.11.2026, F1/F2) aus jedem Standard-Ladungsträger bzw. jeder Kartongröße, mit der Tarifkopie des Angebots und
    der der anderen Versandart (Paket oder Palette, 'alternative'). Ältere wie bisher nur nach Gewicht.
    Ergebnis: (Sendung oder None, Hinweise, Tarifkopie, Vergleichstext)."""
    from . import fracht        # erst hier: fracht -> ausgabe -> rechnen -> fracht_angebot
    s = dict(d.get("sendung") or {})
    s.update(netto=netto, max_laenge=max_laenge or None, verpackung=None, frachtpflichtig=None)
    snap = d["snapshot"]
    plan, erg, grund = packplan_der(d, positionen, werte, snap.get("lht", []))
    if plan is not None:          # Packplan von Hand (A-2026-003): genau diese Packstücke, kein Vergleich
        from . import packplan as pp
        s["lht"] = pp.lht_liste(plan, erg, snap.get("lht", []))
        return s, [], snap, "Packplan"
    ohne_plan = plan_nicht_genutzt(d, positionen, werte, grund)
    if d.get("paletten") is not None and positionen is not None:
        v = _varianten(d, s, positionen, werte)
        if v:
            beste = v[0]
            vergleich = ""
            andere = next((x for x in v if x["paket"] != beste["paket"]), None)
            if andere and andere.get("zu_viele") and andere["gesamt"] < beste["gesamt"]:
                n = sum(t["anzahl"] for t in andere["lht"])
                vergleich = (f"Palette statt {n} Paketen (mehr als {paket_max(d.get('paletten'))}), Pakete wären "
                             f"{fracht.euro(andere['gesamt'])}")
            elif andere:
                vergleich = (f"{'Paket' if beste['paket'] else 'Palette'} günstiger als "
                             f"{'Paket' if andere['paket'] else 'Palette'} {fracht.euro(andere['gesamt'])}")
            vergleich = "; ".join(t for t in (ohne_plan, vergleich, paletten.guenstiger_text(beste.get("guenstiger"),
                                                                                             fracht.euro)) if t)
            return beste["sendung"], [], beste["snapshot"], vergleich
        if ist_paket(d.get("sendung"), snap) and not (d.get("alternative") or {}).get("snapshot"):
            return None, [KEIN_KARTON], snap, ""
        lht, hinweise = paletten.ladung(positionen, werte, snap.get("lht", []), d.get("lht_standard"),
                                        d.get("lht_langgut"), _pack_einst(d))
    else:
        lht, hinweise = fracht.packvorschlag([(netto, max_laenge)], snap.get("lht", []),
                                             d.get("lht_standard"), d.get("lht_langgut"))
    if lht:
        s["lht"] = lht
    else:
        hinweise = hinweise + ["Ladungsträger wie in der Frachtberechnung des Angebots"]
    return s, hinweise, snap, ""


def stufe_details(kopf, positionen, werte):
    """Fracht einer Mengenstufe (positionen mit den Stückzahlen der Stufe) mit Angaben für die Anzeige (F3):
    dict(betrag oder None, text, fehler, ladung z. B. '2 × EUR', versand 'Paket'/'Palette'/'', brutto kg, status
    (Vertrauensstatus dict(status, grund) oder None, C-2026-004 P2))."""
    from . import fracht
    out = dict(betrag=None, text="", fehler="", ladung="", versand="", brutto=None, status=None)
    if modus(kopf) != BERECHNET:
        return dict(out, betrag=wirksam(kopf))
    d = daten(kopf)
    if d and d.get("fehler"):
        return dict(out, fehler="Fracht nicht berechnet: " + d["fehler"])
    if d and not d.get("snapshot") and d.get("gesamt") == 0:      # Lieferbedingung ohne Fracht (unfrei, ab Werk …)
        return dict(out, betrag=0.0, text=d.get("text") or "")
    if not d or not d.get("snapshot"):
        return dict(out, fehler="Fracht nicht berechnet: im Angebot 'Fracht berechnen …' ausführen")
    netto, laenge, fehlt = ware(positionen, werte)
    if fehlt:
        return dict(out, fehler=f"Fracht nicht berechnet: Gewicht fehlt bei Pos. {', '.join(fehlt)}")
    s, hinweise, snap, vergleich = sendung_der_menge(d, netto, laenge, positionen, werte)
    if s is None:
        return dict(out, fehler="Fracht nicht berechnet: " + "; ".join(hinweise))
    e = fracht.nachrechnen(snap, s)
    if e.get("gesamt") is None:
        return dict(out, fehler="Fracht nicht berechnet: " + "; ".join(e.get("fehler") or ["–"]))
    lw = e.get("lht") or {}
    g = e.get("gewicht") or {}
    lht = ", ".join(f"{x['anzahl']} × {x['lht_id']}" for x in lw.get("je", []))
    versand = "Paket" if ist_paket(s, snap) else ("Palette" if lht else "")
    text = f"Fracht {fracht.euro(e['gesamt'])}: {fracht.z2(g.get('brutto') or 0, 1)} kg brutto" + \
        (f", {lht}" if lht else "") + (f" ({vergleich})" if vergleich else "")
    betrag, k = e["gesamt"], korrektur(d)
    if k:                         # Korrektur von Hand mit Begründung (26.11.2026), je Sendung
        betrag = round(max(0.0, betrag + k["betrag"]), 2)
        text += f", Korrektur {fracht.euro(k['betrag'])} ({k['begruendung']})"
    return dict(out, betrag=betrag, text=text, ladung=lht, versand=versand, brutto=g.get("brutto"),
                status=vertrauen(kopf, positionen, werte, stufe=True, snap=snap))


def korrektur(d):
    """Korrektur von Hand der gespeicherten Frachtberechnung: dict(betrag, begruendung) oder None."""
    k = (d or {}).get("korrektur") or {}
    b = k.get("betrag")
    return dict(betrag=float(b), begruendung=k.get("begruendung") or "") if isinstance(b, (int, float)) and b else None


def stufe(kopf, positionen, werte):
    """Fracht einer Mengenstufe (positionen mit den Stückzahlen der Stufe).
    Ergebnis: (Betrag oder None, Text für die Stufe, Fehlertext oder '')."""
    x = stufe_details(kopf, positionen, werte)
    return x["betrag"], x["text"], x["fehler"]


def eigene_position(kopf, summen, einst=None):
    """Umlage „eigene Position“: Fracht (und Packmittel aus der Packliste) als eigene Zeile, Verkaufspreis um den
    Betrag erhöht (ohne Gewinn, wie umgelegte Fracht). Frachtfrei ab Warenwert gilt auch hier. Ohne diese Umlage
    unverändert. Setzt summen fracht_position."""
    if umlage(kopf) != EIGENE or kopf.get("fracht_position_aus") == "ja":    # Staffelstufen: Preise ohne Fracht
        return summen
    betrag = float(summen.get("fracht") or 0)
    if betrag <= 0:
        return summen
    frei_ab = float((einst or {}).get("frachtfrei_ab") or 0)
    if frei_ab > 0 and float(summen.get("verkauf") or 0) >= frei_ab:
        summen.update(fracht_position=0.0, fracht_position_text=f"frachtfrei ab {frei_ab:g} € Warenwert")
        return summen
    summen.update(fracht_position=betrag, verkauf=float(summen.get("verkauf") or 0) + betrag)
    return summen


def position_text(kopf):
    """Text der eigenen Frachtzeile im Angebot."""
    s = (daten(kopf) or {}).get("sendung") or {}
    ziel = " ".join(x for x in ((s.get("land") or "DE"), s.get("plz") or "") if x)
    return "Fracht und Verpackung" + (f" frei Haus nach {ziel}" if s.get("plz") else "")


def packmittel_aktiv(kopf):
    """Packmittelkosten aus der Packliste der gespeicherten Frachtberechnung (Fracht 2.0)? Nur wenn die Berechnung
    es festgehalten hat (Einstellung fracht_packmittel_kosten beim Rechnen) – ältere Angebote rechnen wie bisher."""
    d = daten(kopf)
    return bool(d and d.get("packmittel_aktiv") and modus(kopf) == BERECHNET)


def packmittel(kopf, positionen, werte, satz_verpackung=0.0):
    """Packmittelkosten (paletten.packmittel_kosten) der Sendung mit den Packmitteln der Tarifkopie; automatisch
    berechnete Fracht packt mit den aktuellen Mengen neu (wie jede Staffelstufe). None, wenn nicht aktiv."""
    if not packmittel_aktiv(kopf):
        return None
    d = daten(kopf)
    lht = ((d.get("snapshot") or {}).get("lht")) or []
    s = d.get("sendung") or {}
    eintraege = s.get("lht") or []
    plan, erg, _ = packplan_der(d, positionen, werte, lht)
    if plan is not None:          # Packplan von Hand: seine Packstücke und Sicherungsmittel (A-2026-003)
        from . import packplan as pp
        eintraege = pp.lht_liste(plan, erg, lht)
    elif auto(kopf) and positionen is not None and werte is not None:
        eintraege, _ = paletten.ladung(positionen, werte, lht, d.get("lht_standard"), d.get("lht_langgut"),
                                       _pack_einst(d))
    snap = d.get("snapshot") or {}
    pm = paletten.packmittel_kosten(eintraege, lht, satz_verpackung, tausch=snap.get("tausch"),
                                    dienstleister=(snap.get("tarif") or {}).get("dienstleister"),
                                    kundennr=s.get("kundennr"), datum=s.get("datum") or snap.get("datum"))
    if plan is not None:
        from . import packplan as pp
        from .ausgabe import kaufm_runden
        extra = [(t, kaufm_runden(b, 2)) for t, b in pp.sicherung_kosten(plan)]
        if extra:
            pm["zeilen"] = list(pm["zeilen"]) + extra
            pm["gesamt"] = kaufm_runden(pm["gesamt"] + sum(b for _, b in extra), 2)
            pm["mit_preis"] = True
            if "kategorien" in pm:
                from . import packmittel_tausch as pt
                pm["kategorien"] = list(pm["kategorien"]) + [pt.VERPACKUNG] * len(extra)
                pm["posten"][pt.VERPACKUNG] = round(pm["posten"].get(pt.VERPACKUNG, 0.0) + sum(b for _, b in extra), 2)
    return pm


def angebotstext(kopf):
    """Hinweis zur Fracht im Angebots-PDF. Manuell: mit Betrag, der in die Stückpreise verteilt ist, derselbe Satz wie
    'im Artikelpreis enthalten' (PDF-Prüfung 11.12.2026 M1, wie die Angebotsakte); ohne Betrag kein Hinweis."""
    m = modus(kopf)
    if m == KEINE:
        return "Lieferung ab Werk; Frachtkosten sind nicht enthalten."
    if m == ENTHALTEN:
        return "Die Frachtkosten sind in den Preisen enthalten."
    if umlage(kopf) == EIGENE and m in (MANUELL, BERECHNET) and wirksam(kopf):
        return "Fracht und Verpackung stehen als eigene Position im Angebot."
    if m == BERECHNET and wirksam(kopf):
        s = (daten(kopf) or {}).get("sendung") or {}
        ziel = " ".join(x for x in ((s.get("land") or "DE"), s.get("plz") or "") if x)
        return f"Die Preise enthalten die Fracht frei Haus{(' nach ' + ziel) if s.get('plz') else ''}."
    if m == MANUELL and wirksam(kopf) > 0:
        return "Die Frachtkosten sind in den Preisen enthalten."
    return ""
