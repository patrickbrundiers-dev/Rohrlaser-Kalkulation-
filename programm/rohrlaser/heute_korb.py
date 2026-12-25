"""„Heute zu erledigen“: ein Arbeitskorb über Anfragen, Angebote und Materialanfragen (Lückenplan 17.12.2026 Paket 4,
Plan „Anfrageverwaltung Next Level“ 02.12.2026 P2 B).

Eine Liste statt vieler Stellen (Cockpit, Nachfassen, Anfragenseite, Materialanfragen): was heute ansteht, nach
Dringlichkeit in Gruppen. Keine eigene Fristenlogik (Plan Abschnitt 8): die Quellen bleiben
- die nächste Aktion der Anfrage (anfrage_aufgabe.naechste: Frist, Eskalationsstufe, Zuständiger mit Vertretung),
- die Rückmeldung des Kunden (Akte antwort_offen), neue Anfragen ohne Bearbeiter, fehlende Angaben
  (anfrage_erkennung über AnfragenSeite.erkennung),
- der Versandstand in der Akte (anfrage_aufgabe.versand: vorbereitet, nicht bestätigt, nicht gesendet),
- die Wiedervorlage der Startseite (cockpit.wiedervorlagen, dieselben Einstellungen),
- beauftragte Angebote ohne Auftrag (auftrag_angebote), offene Materialanfragen (materialanfragen.alle),
- Lieferantenpreise mit „gültig ab“, die gerade wirksam geworden sind (Tabelle Lieferanten, Materialplan 2.1).

Jede Anfrage steht höchstens einmal (die dringendste Gruppe gewinnt); Angebote stehen je Angebot. Nur lesen, ohne Qt."""
import datetime

from . import anfrage_aufgabe as aufg
from . import anfragen_akten as ak
from . import cockpit

GRUPPEN = (("faellig", "Überfällig oder heute fällig"), ("antwort", "Kunde hat geantwortet"),
           ("neu", "Neu, ohne Bearbeiter"), ("wiedervorlage", "Angebote: Wiedervorlage fällig"),
           ("versand", "Angebote: Versand nicht bestätigt"), ("bestellung", "Bestellung ohne Auftrag"),
           ("technik", "Technische Angaben fehlen"), ("lieferant", "Lieferantenangebot fehlt"),
           ("preis", "Material: neuer Lieferantenpreis wirksam"))
GRUPPE_TEXT = dict(GRUPPEN)
_RANG = {k: i for i, (k, _t) in enumerate(GRUPPEN)}
BESTELLUNG_TAGE = 60        # beauftragte Angebote ohne Auftrag: nur die der letzten so vielen Tage (ältere stammen
#                             meist aus der Zeit vor dem Auftragsmodul)
PREIS_TAGE = 7              # Lieferantenpreis mit „gültig ab“: so viele Tage ab dem Stichtag im Korb (Materialplan 2.1)


def _datum(text):
    try:
        return datetime.date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def _eintrag(gruppe, was, vorgang, ziel, kunde="", faellig=None, wer="", stufe=0):
    return dict(gruppe=gruppe, was=was, vorgang=vorgang, ziel=ziel, kunde=kunde or "", faellig=faellig, wer=wer or "",
                stufe=stufe)


def _aktiv(a):
    return not (a.geloescht or a.aussortiert or a.stand.get("zusammengefuehrt_in"))


def aus_akten(akten, aufgabe, fehlt=None):
    """Einträge aus den Anfrage-Akten. aufgabe(a) -> anfrage_aufgabe.naechste (oder None), fehlt(a) -> Liste der
    fehlenden Angaben (oder None = nicht prüfen)."""
    out = []
    for a in akten:
        if not _aktiv(a):
            continue
        s = a.stand
        vorgang, kunde = f"Anfrage {a.nr}", a.kunde or s.get("kunde_name") or ""
        ziel = f"anfrage:{a.nr}"
        for nummer, v in aufg.versand(a).items():           # je Angebot, auch bei erledigter Anfrage
            if v["art"] in (aufg.AUSSTEHEND, aufg.NICHT_GESENDET):
                t = aufg.versand_text(nummer, v)
                out.append(_eintrag("versand", t[:1].upper() + t[1:], f"Angebot {nummer}", f"versand:{nummer}",
                                    kunde, _datum(v.get("zeit")), a.bearbeiter))
        auf = aufgabe(a)
        wer = (auf or {}).get("wer") or a.bearbeiter or s.get("zugewiesen") or ""
        if s.get("antwort_offen"):
            am = _datum(s["antwort_offen"])
            out.append(_eintrag("antwort", "Rückmeldung des Kunden" + (f" vom {am:%d.%m.}" if am else "")
                                + " bearbeiten", vorgang, ziel, kunde, am, wer, 1))
        elif a.status == ak.NEU and not a.bearbeiter and not s.get("zugewiesen"):
            out.append(_eintrag("neu", "Übernehmen oder zuweisen", vorgang, ziel, kunde, (auf or {}).get("frist"), "",
                                (auf or {}).get("stufe", 0)))
        elif auf and auf["art"] == aufg.AKTION and auf["stufe"] >= 1:
            out.append(_eintrag("faellig", auf["text"], vorgang, ziel, kunde, auf["frist"], wer, auf["stufe"]))
        elif (fehlt is not None and a.status == ak.BEARBEITUNG and not s.get("rueckfrage") and not s.get("angebote")
              and not s.get("warten")):
            f = fehlt(a) or []
            if f:
                out.append(_eintrag("technik", "Es fehlt: " + ", ".join(str(x) for x in f[:4])
                                    + (" …" if len(f) > 4 else ""), vorgang, ziel, kunde, None, wer))
    return out


def aus_angeboten(zeilen, tage, nachfassen=0, heute=None, auftrag_nummern=None, bestellung_tage=BESTELLUNG_TAGE):
    """Einträge aus der Angebotsliste (Datenbank.angebote): fällige Wiedervorlagen wie auf der Startseite und,
    wenn auftrag_nummern (Menge der Angebotsnummern mit Auftrag) gegeben ist, beauftragte Angebote ohne Auftrag."""
    heute = heute or datetime.date.today()
    out = []
    for w in cockpit.wiedervorlagen(zeilen, tage, heute, nachfassen=nachfassen):
        if w.rest > 0:
            continue
        z = w.z
        out.append(_eintrag("wiedervorlage", "Nachfassen: " + ", ".join(w.gruende), f"Angebot {z.get('nummer')}",
                            f"angebot:{z.get('nummer')}", z.get("kunde"), w.faellig, z.get("bearbeiter"),
                            2 if w.rest < 0 else 1))
    if auftrag_nummern is not None:
        ab = heute - datetime.timedelta(days=bestellung_tage)
        for z in zeilen:
            if (z.get("fremd") or z.get("ersetzt_durch") or (z.get("vorgang") or "") != "Beauftragt"
                    or z.get("nummer") in auftrag_nummern):
                continue
            d = _datum(z.get("geaendert")) or _datum(z.get("datum"))
            if d is None or d < ab:
                continue
            out.append(_eintrag("bestellung", "Auftrag anlegen" + (f" (Bestell-Nr. {z['auftragsnr']})"
                                                                   if z.get("auftragsnr") else ""),
                                f"Angebot {z.get('nummer')}", f"angebot:{z.get('nummer')}", z.get("kunde"), d,
                                z.get("bearbeiter")))
    return out


def aus_materialanfragen(eintraege, vorgaenge, heute=None):
    """Offene Materialanfragen (versendet, noch keine Antwort) zu Angeboten im Entwurf: dem Angebot fehlt der Preis
    des Lieferanten. vorgaenge: {Angebotsnummer: Vorgang}."""
    from . import materialanfragen as ma
    heute = heute or datetime.date.today()
    out = []
    for e in eintraege:
        if e.get("fremd") or e.get("status") != ma.VERSENDET:
            continue
        if (vorgaenge.get(e.get("nummer")) or "Entwurf") != "Entwurf":
            continue
        seit = _datum(e.get("versendet") or e.get("erstellt"))
        tage = (heute - seit).days if seit else None
        out.append(_eintrag("lieferant", f"Antwort von {e.get('lieferant') or 'Lieferant'} fehlt"
                            + (f" (seit {tage} Tagen)" if tage and tage > 1 else ""), f"Angebot {e.get('nummer')}",
                            f"angebot:{e.get('nummer')}", e.get("kunde"), seit))
    return out


def material_ziel(profil_id, werkstoff_id):
    """Sprungziel „material:Profil;Werkstoff“ (Teile URL-kodiert, damit Leerzeichen und Sonderzeichen heil bleiben)."""
    from urllib.parse import quote
    return f"material:{quote(str(profil_id or ''), safe='')};{quote(str(werkstoff_id or ''), safe='')}"


def material_aus_ziel(wert):
    """(Profil, Werkstoff) aus dem Wert hinter „material:“."""
    from urllib.parse import unquote
    p, _, w = str(wert or "").partition(";")
    return unquote(p), unquote(w)


def aus_lieferantenpreisen(zeilen, heute=None, tage=PREIS_TAGE):
    """Lieferantenpreise, deren „gültig ab“ in den letzten tage Tagen erreicht wurde (Stichtag heute: „heute
    fällig“). Abgelaufene Preise (gültig bis überschritten) bleiben draußen. zeilen: Tabelle Lieferanten."""
    from . import materialplattform as mp
    heute = heute or datetime.date.today()
    out = []
    for z in zeilen:
        ab = _datum(z.get("gueltig_ab"))
        if ab is None or not (0 <= (heute - ab).days < tage) or not mp.gueltig(z, heute):
            continue
        lief = (z.get("lieferant") or "").strip() or "Lieferant"
        preis = z.get("preis")
        basis = z.get("basis") or ""
        try:
            preis_text = (f" ({f'{float(preis):.2f}'.replace('.', ',')} {basis}".rstrip() + ")"
                          if preis not in (None, "") else "")
        except (TypeError, ValueError):
            preis_text = ""
        wann = "ab heute" if ab == heute else f"seit {ab:%d.%m.}"
        out.append(_eintrag("preis", f"Preis von {lief} gilt {wann}{preis_text}",
                            f"Material {z.get('profil_id') or ''} · {z.get('werkstoff_id') or ''}",
                            material_ziel(z.get("profil_id"), z.get("werkstoff_id")), faellig=ab,
                            stufe=1 if ab == heute else 0))
    return out


def filtern(eintraege, ich="", vertreten=(), nur_meine=False):
    """Nur meine: Einträge, für die ich (oder ein Kollege, den ich vertrete) zuständig bin, und unverteilte."""
    if not nur_meine or not ich:
        return list(eintraege)
    meine = {ich, *vertreten}
    return [e for e in eintraege if not e["wer"] or e["wer"] in meine]


def sortieren(eintraege):
    """Nach Gruppe, dann höchste Stufe, dann früheste Fälligkeit (ohne Datum zuletzt)."""
    return sorted(eintraege, key=lambda e: (_RANG.get(e["gruppe"], 99), -e["stufe"],
                                            e["faellig"] or datetime.date.max, e["vorgang"]))


def gruppiert(eintraege):
    """[(Gruppe, Titel, [Einträge])] in der Reihenfolge von GRUPPEN, nur Gruppen mit Einträgen."""
    s = sortieren(eintraege)
    return [(k, t, [e for e in s if e["gruppe"] == k]) for k, t in GRUPPEN if any(e["gruppe"] == k for e in s)]


def sammeln(seite, heute=None):
    """Alle Einträge für die Anfragenseite seite (AnfragenSeite: akten, aufgabe, erkennung, db). Fehler einer Quelle
    lassen die anderen stehen; die Quelle steht dann in der Rückgabe fehler."""
    from . import protokoll
    heute = heute or datetime.date.today()
    db = seite.db
    out, fehler = [], []
    try:
        out += aus_akten(seite.akten, seite.aufgabe, lambda a: seite.erkennung(a).get("fehlt"))
    except Exception as f:          # noqa: BLE001 – eine Quelle fällt aus, der Korb bleibt
        fehler.append("Anfragen")
        protokoll.warnung(f"Heute zu erledigen: Anfragen nicht gelesen ({type(f).__name__}: {f})")
    zeilen = []
    try:
        zeilen = db.angebote()
        nummern = None
        try:
            if db.con.execute("SELECT 1 FROM auftrag_kopf LIMIT 1").fetchone() is not None:
                nummern = {r[0] for r in db.con.execute("SELECT nummer FROM auftrag_angebote")}
        except Exception:           # noqa: BLE001 – ohne Auftragstabellen: keine Bestellungen prüfen
            nummern = None
        out += aus_angeboten(zeilen, db.einstellung("gueltigkeit"), db.einstellung("nachfassen_tage"), heute,
                             nummern)
    except Exception as f:          # noqa: BLE001
        fehler.append("Angebote")
        protokoll.warnung(f"Heute zu erledigen: Angebote nicht gelesen ({type(f).__name__}: {f})")
    try:
        from . import materialanfragen as ma
        out += aus_materialanfragen(ma.alle(db), {z.get("nummer"): z.get("vorgang") or "Entwurf" for z in zeilen},
                                    heute)
    except Exception as f:          # noqa: BLE001
        fehler.append("Materialanfragen")
        protokoll.warnung(f"Heute zu erledigen: Materialanfragen nicht gelesen ({type(f).__name__}: {f})")
    try:
        from . import materialplattform as mp
        out += aus_lieferantenpreisen(db.zeilen(mp.LIEFERANTEN_TABELLE), heute)
    except Exception as f:          # noqa: BLE001
        fehler.append("Lieferantenpreise")
        protokoll.warnung(f"Heute zu erledigen: Lieferantenpreise nicht gelesen ({type(f).__name__}: {f})")
    return out, fehler
