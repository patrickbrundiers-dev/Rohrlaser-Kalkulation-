"""Wochenauslastung je Maschine mit Schichtkalender (Plan 29.10.2026 Schritt 2b).

Bedarf: je beauftragtes Angebot die Laserzeit aus der Kalkulation (Arbeitsschritte Laser schneiden, Rüsten Maschine,
Rüsten je Abmessung, Stangenwechsel; gerechnet wie im Angebotsfenster mit dem gespeicherten Schnittplan) auf der
Maschine des Angebots (Maschine je Position, MACH-006: je eingesetzter Maschine ihr Anteil, maschinenzeit_je).
Schon gemeldete Teile (Rückmeldung per Scan, erster Arbeitsschritt, etiketten.py) ziehen ihren
Anteil an der Schneidzeit ab; Aufträge mit dem letzten Fertigungsstatus (Fertig gemeldet) oder einem Auftrag im
Status „Ausgeliefert“/„Abgeschlossen“ (auftraege.py) zählen nicht mehr.
Die Zeit fällt in die Woche des Liefertermins minus Vorlauf (Einstellung 'auslastung_vorlauf', Arbeitstage für
Entgraten, Verpacken, Versand). Vor dieser Woche: Spalte „überfällig“; ohne Liefertermin: „ohne Termin“.
Auf Wunsch zählen verschickte Angebote gewichtet mit der Trefferquote (absage.py) mit; Termin dann aus der
Lieferzeit des Angebots ab heute (auftrag.termin_vorschlag).

Kapazität je Woche und Maschine = Arbeitstage × Stunden je Arbeitstag (Maschine 'schicht_stunden', sonst Einstellung
'schicht_stunden') + Samstag ('schicht_samstag') × nutzbarer Anteil ('schicht_verfuegbar'). Arbeitstage: Montag bis
Freitag ohne die Feiertage des Bundeslands ('versand_bundesland') und ohne Betriebsruhe ('betriebsruhe': Daten und
Zeiträume, z. B. '24.12.2026-31.12.2026; 02.10.2026') und ohne die Sperrtage der Maschine (Spalte 'sperrtage': Wartung,
Stillstand; Vorschlag F7).
Ist die Rohrlaser Auslastung verbunden (auslastung_modul, Fertigung → Auslastung), kommen Kapazität je Woche und
Stunden je Tag ('tag_kap') für die Maschinen, die sie kennt, aus ihrem Schichtplan ('kalender_quelle' nennt ihn);
Lückenplan Paket 5 Teil 3, Entscheidung D-6 a)."""
import datetime

from . import absage, auftrag, feiertage, preis_simulator, rechnen
from .wochen import GELB, OHNE, ROT, SPAETER, UEBERFAELLIG, _datum, betriebsruhe, montag  # noqa: F401

GEWICHT_OHNE_QUOTE = 0.5       # verschickte Angebote, solange es noch keine Trefferquote gibt
LASER_SCHRITTE = ("Laser schneiden", "Rüsten Maschine", "Rüsten je Abmessung", "Stangenwechsel")


def kapazitaet(montag_, stunden_tag, samstag, anteil, land, ruhe):
    """Nutzbare Stunden einer Woche ab Montag."""
    h = 0.0
    for i in range(6):
        d = montag_ + datetime.timedelta(days=i)
        if d in ruhe or feiertage.name(d, land):
            continue
        h += stunden_tag if i < 5 else samstag
    return h * anteil


def _f(v, vorgabe=0.0):
    try:
        return float(v) if v not in (None, "") else vorgabe
    except (TypeError, ValueError):
        return vorgabe


def maschinenzeit(db, a, aktuell=None, einst=None):
    """(Laserstunden, Anteil schon geschnitten 0..1) eines Angebots; (None, 0) ohne Schnittplan."""
    if not a.get("ergebnis"):
        return None, 0.0
    pos = db.positionen(a["id"])
    if not pos:
        return None, 0.0
    k, tab, e = preis_simulator.grundlage(db, a, aktuell, einst)
    zeilen, summen = rechnen.kalkulation(a, pos, a["ergebnis"], k, tab, e)
    h = sum(z["gesamt_min"] for z in summen.get("zeiten") or () if z.get("schritt") in LASER_SCHRITTE
            and z.get("gesamt_min")) / 60
    return h, _geschnitten(db, a["id"], pos, zeilen)


def _maschine_sekunden(z):
    """Maschinenzeit [s] einer Kalkulationszeile: Laser netto, Rüsten Maschine, Stangenwechsel und Rüsten je Abmessung
    (je Teil) × Stückzahl, als Gewicht für die Aufteilung auf die Maschinen."""
    return sum(_f(z.get(n)) for n in ("laser_netto", "zeit_ruest_maschine", "zeit_stangenwechsel", "zeit_ruest_abm")) \
        * _f(z.get("stueck"))


def maschinenzeit_je(db, a, aktuell=None, einst=None):
    """Maschine je Position (MACH-006 Paket 2): {Maschine: (Laserstunden, Anteil geschnitten)} eines Angebots; {} ohne
    Schnittplan. Ohne abweichende Maschine genau {Kopf-Maschine: maschinenzeit(…)}. Mit abweichenden Maschinen wird
    die Laserzeit des Angebots nach der Maschinenzeit der Positionen (Laser, Rüsten Maschine, Stangenwechsel, Rüsten
    je Abmessung, je mit den Werten ihrer Maschine) aufgeteilt; die Summe bleibt die Laserzeit des Angebots."""
    m0 = a.get("maschine") or "?"
    if not a.get("ergebnis"):
        return {}
    pos = db.positionen(a["id"])
    if not pos:
        return {}
    masch = rechnen.maschinen_im_angebot(a, pos)
    if len(masch) <= 1:
        h, fertig = maschinenzeit(db, a, aktuell, einst)
        return {} if h is None else {m0: (h, fertig)}
    k, tab, e = preis_simulator.grundlage(db, a, aktuell, einst)
    zeilen, summen = rechnen.kalkulation(a, pos, a["ergebnis"], k, tab, e)
    h = sum(z["gesamt_min"] for z in summen.get("zeiten") or () if z.get("schritt") in LASER_SCHRITTE
            and z.get("gesamt_min")) / 60
    je = {}
    for p, z in zip(pos, zeilen):
        if z:
            m = rechnen.maschine_abweichend(p, a) or m0
            je.setdefault(m, []).append((p, z))
    gewicht = {m: sum(_maschine_sekunden(z) for _p, z in l) for m, l in je.items()}
    ges = sum(gewicht.values())
    out = {}
    for m, l in je.items():
        anteil = gewicht[m] / ges if ges else 1 / len(je)
        out[m] = (h * anteil, _geschnitten(db, a["id"], [p for p, _z in l], [z for _p, z in l]))
    return out


def _geschnitten(db, angebot_id, pos, zeilen):
    """Anteil der Schneidzeit, deren Teile im ersten Arbeitsschritt der Rückmeldung gemeldet sind."""
    from . import etiketten
    erster = etiketten.schritte(db)[0]
    gemeldet = {z["id"]: z["schritte"].get(erster, 0) for z in etiketten.stand_je_position(db, angebot_id)}
    gesamt = fertig = 0.0
    for p, z in zip(pos, zeilen):
        if not z:
            continue
        t = _f(z.get("laser_netto")) * _f(z.get("stueck"))
        gesamt += t
        stueck = _f(p.get("stueck"))
        if stueck > 0:
            fertig += t * min(1.0, gemeldet.get(p["id"], 0) / stueck)
    return fertig / gesamt if gesamt else 0.0


def _termin(a, vorlauf, land):
    try:
        d = datetime.date.fromisoformat(str(a.get("liefertermin")))
    except (TypeError, ValueError):
        return None
    n = vorlauf
    while n > 0:
        d -= datetime.timedelta(days=1)
        if feiertage.ist_arbeitstag(d, land):
            n -= 1
    return d


def berechnen(db, heute=None, wochen=8, offene=False, fortschritt=None, merker=None):
    """Auslastung: dict(spalten=[(Schlüssel, Titel, Montag oder None)], maschinen=[ID], kapazitaet={(m, s): h},
    bedarf={(m, s): h}, auftraege={(m, s): [dict(id, nummer, kunde, h, termin, art, gewicht)]}, fehlt=[(Nummer,
    Grund)], gewicht=Gewicht der verschickten Angebote oder None). Spalten: überfällig, die Wochen ab dieser,
    später, ohne Termin. merker = dict, das die Laserzeit je Angebot über mehrere Aufrufe behält (Startseite, Seite
    Auslastung): neu gerechnet wird nur, was sich geändert hat (Angebot, Stammdaten, Rückmeldungen)."""
    heute = heute or datetime.date.today()
    k, tab, einst = db.kontext(), db.tabellen(), db.einstellungen()
    land = db.einstellung("versand_bundesland") or feiertage.VORGABE
    ruhe = betriebsruhe(db.einstellung("betriebsruhe"))
    vorlauf = int(_f(db.einstellung("auslastung_vorlauf"), 2))
    std, sa = _f(db.einstellung("schicht_stunden"), 8), _f(db.einstellung("schicht_samstag"), 0)
    anteil = _f(db.einstellung("schicht_verfuegbar"), 0.85)
    m0 = montag(heute)
    montage = [m0 + datetime.timedelta(weeks=i) for i in range(max(1, int(wochen)))]
    spalten = ([(UEBERFAELLIG, UEBERFAELLIG, None)]
               + [(m, f"KW {m.isocalendar()[1]}", m) for m in montage] + [(SPAETER, SPAETER, None), (OHNE, OHNE, None)])
    maschinen = sorted(k.maschinen)
    kap = {}
    sperre = {}
    tag = {}
    for m in maschinen:
        st = tag[m] = _f(k.maschinen[m].get("schicht_stunden"), std)
        sperre[m] = betriebsruhe(k.maschinen[m].get("sperrtage"))
        for mo in montage:
            kap[(m, mo)] = kapazitaet(mo, st, sa, anteil, land, ruhe | sperre[m])
    # Ein Schichtplan (Lückenplan Paket 5 Teil 3): verbunden kommen die Stunden aus der Rohrlaser Auslastung
    from . import auslastung_modul
    from .einlastung import HORIZONT
    plan = auslastung_modul.tageskapazitaet(db, m0, max(HORIZONT + 7, 7 * len(montage)))
    tag_kap, quelle, tag_anteil = {}, None, anteil
    if plan is not None and plan["maschinen"] & set(maschinen):
        quelle, tag_anteil = plan["quelle"], plan["anteil"]
        for (m, d), h in plan["stunden"].items():
            if m in maschinen:
                tag_kap[(m, d)] = h
        for m in maschinen:
            if m in plan["maschinen"]:
                for mo in montage:
                    kap[(m, mo)] = sum(tag_kap.get((m, mo + datetime.timedelta(days=i)), 0.0) for i in range(7))
    from . import fertigung
    from . import auftraege as _auftraege
    letzter = fertigung.status_liste(db)[-1]
    erledigt = _auftraege.erledigte_angebote(db)        # Auftrag ausgeliefert/abgeschlossen: keine Last mehr
    liste = [(a, "Auftrag", 1.0) for a in db.angebote() if a.get("vorgang") == "Beauftragt" and not a.get("fremd")
             and a.get("id") not in erledigt and (fertigung.aktuell(db, a["id"]) or {}).get("status") != letzter]
    gewicht = None
    if offene:
        kat = {w: z.get("kategorie") for w, z in k.werkstoffe.items()}
        q = absage.auswertung(db.angebote(), db.angebot_werkstoffe(), kat, heute, 365)["gesamt"]["trefferquote"]
        gewicht = q if q is not None else GEWICHT_OHNE_QUOTE
        liste += [(a, "Angebot", gewicht) for a in db.angebote() if a.get("vorgang") == "Verschickt"
                  and not a.get("fremd") and not a.get("ersetzt_durch")]
    bedarf, auftraege, fehlt = {}, {}, []
    einst_stand = None if merker is None else (db.einstellung("stammdaten_stand"), hash(repr(sorted(
        (str(n), repr(w)) for n, w in dict(einst).items()))))
    for i, (z, art, g) in enumerate(liste):
        if fortschritt:
            fortschritt(i, len(liste))
        a = db.angebot(z["id"]) or {}
        try:
            if merker is None:
                je = maschinenzeit_je(db, a, (k, tab), einst)
            else:
                schluessel = (a.get("id"), a.get("geaendert"), a.get("maschine"), einst_stand,
                              db.con.execute("SELECT COUNT(*), COALESCE(SUM(menge), 0) FROM rueckmeldungen WHERE "
                                             "angebot_id=?", (a.get("id"),)).fetchone()[:2])
                if schluessel not in merker:
                    for alt in [x for x in merker if x[0] == a.get("id")]:
                        del merker[alt]
                    merker[schluessel] = maschinenzeit_je(db, a, (k, tab), einst)
                je = merker[schluessel]
        except Exception as fehler:        # ein beschädigtes Angebot hält die Übersicht nicht an
            fehlt.append((a.get("nummer"), f"Fehler: {fehler}"))
            continue
        if not je:
            fehlt.append((a.get("nummer"), "nicht optimiert"))
            continue
        if art == "Angebot" and not a.get("liefertermin"):
            a = dict(a, liefertermin=auftrag.termin_vorschlag(a, heute, land).isoformat())
        t = _termin(a, vorlauf, land)
        s = OHNE if t is None else UEBERFAELLIG if t < m0 else montag(t) if montag(t) in montage else SPAETER
        kopf_m = a.get("maschine") or "?"
        for m, (h, fertig) in je.items():       # Maschine je Position: ein Teil je eingesetzter Maschine
            h = h * (1 - fertig) * g
            if h <= 0:
                continue
            if m not in maschinen:
                maschinen.append(m)
            bedarf[(m, s)] = bedarf.get((m, s), 0.0) + h
            eintrag = dict(id=a["id"], nummer=a.get("nummer"), kunde=a.get("kunde"), h=h,
                           termin=a.get("liefertermin"), art=art, gewicht=g, geschnitten=fertig, maschine=m, bis=t)
            if len(je) > 1:
                eintrag.update(teil=True, kopf_maschine=kopf_m)
                if m != kopf_m:
                    eintrag["nummer"] = f"{a.get('nummer')} ({m})"
            auftraege.setdefault((m, s), []).append(eintrag)
    # tag/samstag/anteil/land/heute/vorlauf: Schichtkalender für die Einlastung Tag für Tag (einlastung.py)
    return dict(spalten=spalten, maschinen=maschinen, kapazitaet=kap, bedarf=bedarf, auftraege=auftraege,
                fehlt=fehlt, gewicht=gewicht, ruhe=ruhe, sperre=sperre, tag=tag, stunden=std, samstag=sa,
                anteil=anteil, land=land, heute=heute, vorlauf=vorlauf, tag_kap=tag_kap, tag_kap_anteil=tag_anteil,
                kalender_quelle=quelle)


def gesperrt_text(ruhe, sperre, montag_):
    """Kurztext der gesperrten Tage einer Woche (Betriebsruhe und Sperrtage der Maschine), '' ohne."""
    tage = [montag_ + datetime.timedelta(days=i) for i in range(6)]
    teile = []
    b = [d for d in tage if d in (ruhe or ())]
    s = [d for d in tage if d in (sperre or ()) and d not in b]
    if b:
        teile.append("Betriebsruhe " + ", ".join(d.strftime("%d.%m.") for d in b))
    if s:
        teile.append("Sperrtag " + ", ".join(d.strftime("%d.%m.") for d in s))
    return "; ".join(teile)


def quote(bedarf, kapazitaet):
    return bedarf / kapazitaet if kapazitaet else None
