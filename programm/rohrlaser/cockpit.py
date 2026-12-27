"""Cockpit der Startseite (Layout-Plan L21, Plan A9): Wiedervorlagen, Pipeline je Vorgang und Kennzahlen (nur Admin).

Alles wird aus der Angebotsliste (Datenbank.angebote) gerechnet, damit die Summen hier genau denen der
Angebotsliste entsprechen: Verkaufspreis netto ist der beim letzten Öffnen gemerkte Wert (vk_netto).
"""
import datetime

from .datenbank import VORGAENGE

VORLAUF_TAGE = 7            # Wiedervorlage: verschickte Angebote, deren Gültigkeit in so vielen Tagen endet
ZEITRAUM_TAGE = 90          # Kennzahlen: Angebote mit Datum in den letzten so vielen Tagen


def _vorgang(z):
    if z.get("ersetzt_durch"):          # alte Fassung (W10): zählt in keinem Vorgang, keine Wiedervorlage
        return "Ersetzt"
    return z.get("vorgang") or VORGAENGE[0]


def _datum(text):
    try:
        return datetime.date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def _betrag(z):
    v = z.get("vk_netto")
    return v if isinstance(v, (int, float)) else 0.0


def pipeline(zeilen):
    """[(Vorgang, Anzahl, Summe Verkaufspreis netto)] in der Reihenfolge der Vorgänge (eigene Angebote)."""
    aus = []
    for v in VORGAENGE:
        auswahl = [z for z in zeilen if _vorgang(z) == v and not z.get("fremd")]
        aus.append((v, len(auswahl), round(sum(_betrag(z) for z in auswahl), 2)))
    return aus


class Wiedervorlage(tuple):
    """(Zeile, fällig am, Resttage) wie bisher, dazu gruende [Text] und bis (Gültig bis); Resttage < 0 = überfällig."""

    def __new__(cls, z, faellig, rest, gruende, bis):
        w = super().__new__(cls, (z, faellig, rest))
        w.gruende, w.bis = gruende, bis
        return w

    @property
    def z(self):
        return self[0]

    @property
    def faellig(self):
        return self[1]

    @property
    def rest(self):
        return self[2]


def verlauf(z):
    """Aus dem Versandverlauf (angebote.versand): (zuletzt verschickt, zuletzt nachgefasst, Wiedervorlage von Hand)
    als Datum oder None. Einträge: älteres Angebots-PDF bzw. „als verschickt markiert“ (ohne art), art 'nachgefasst',
    art 'wiedervorlage' mit am (None = entfernt)."""
    versandt = nachgefasst = wv = None
    for e in z.get("versand") or ():
        if not isinstance(e, dict):
            continue
        d = _datum(e.get("datum"))
        art = e.get("art")
        if art == "nachgefasst":
            nachgefasst = max(nachgefasst, d) if nachgefasst and d else d or nachgefasst
        elif art == "wiedervorlage":
            wv = _datum(e.get("am"))
        elif art == "mail" and e.get("status") != "bestaetigt":     # Versandstatus 02.12.2026: nur vorbereitet,
            continue            # nicht gesendet oder älterer Eintrag ohne Bestätigung zählt nicht als Versand
        elif art == "mail":     # bestätigt: Datum des tatsächlichen Versands (Outlook bzw. Bestätigung), nicht der
            d = _datum(e.get("gesendet_am") or e.get("bestaetigt_am")) or d     # Vorbereitung
            if d:
                versandt = max(versandt, d) if versandt else d
        elif art in ("csv", "absage", "ab", "nachtrag", "bestellung", "bestellung_material", "pdf"):     # CSV-Export, Absagegrund,
            # Auftragsbestätigung, Nachtrag und Bestellung des Kunden (Automationen 03.11.2026), Angebots-PDF nur
            # erstellt (seit 0.9.713, PDF und Versand getrennt): kein Versand
            continue
        elif d:
            versandt = max(versandt, d) if versandt else d
    return versandt, nachgefasst, wv


def wiedervorlagen(zeilen, tage, heute=None, vorlauf=VORLAUF_TAGE, nachfassen=0):
    """Eigene Angebote zum Nachfassen (Plan A9), nach Fälligkeit: [Wiedervorlage]. Gründe:
    - verschickt, Gültigkeit abgelaufen oder endet in vorlauf Tagen
    - verschickt und seit nachfassen Tagen (0 = aus) ohne Entscheidung, gerechnet ab dem letzten Versand bzw.
      Nachfassen
    - Wiedervorlage von Hand (Entwurf oder verschickt) erreicht; sie ersetzt bis dahin das automatische Nachfassen."""
    heute = heute or datetime.date.today()
    try:
        tage = int(tage or 0)
    except (TypeError, ValueError):
        tage = 0
    aus = []
    for z in zeilen:
        d = _datum(z.get("datum"))
        v = _vorgang(z)
        if z.get("fremd") or d is None or v not in ("Entwurf", "Verschickt"):
            continue
        versandt, nachgefasst, wv = verlauf(z)
        bis = d + datetime.timedelta(days=tage)
        faellig, gruende = [], []
        if v == "Verschickt" and (bis - heute).days <= vorlauf:
            faellig.append(bis)
            gruende.append(f"gültig bis {bis.strftime('%d.%m.%Y')}")
        if wv is not None:
            if wv <= heute:
                faellig.append(wv)
                gruende.append(f"Wiedervorlage {wv.strftime('%d.%m.%Y')}")
        elif v == "Verschickt" and nachfassen:
            basis = max(x for x in (versandt or d, nachgefasst) if x)
            seit = (heute - basis).days
            if seit >= nachfassen:
                faellig.append(basis + datetime.timedelta(days=nachfassen))
                gruende.append(f"seit {seit} Tagen ohne Antwort" + (
                    f" (nachgefasst am {nachgefasst.strftime('%d.%m.%Y')})" if nachgefasst else ""))
        if faellig:
            f = min(faellig)
            aus.append(Wiedervorlage(z, f, (f - heute).days, gruende, bis))
    return sorted(aus, key=lambda w: w.faellig)


def naechster_termin(z, tage, vorlauf=VORLAUF_TAGE, nachfassen=0):
    """Ab wann das Angebot auf der Wiedervorlage steht, auch wenn das noch in der Zukunft liegt (Vertriebskarte der
    Anfrage, Lückenplan Paket 4): (ab, Grund) oder None. Dieselben Regeln wie wiedervorlagen: ein Angebot steht dort
    genau dann, wenn ab <= heute. Gründe: Gültigkeit endet (ab = gültig bis − vorlauf), Wiedervorlage von Hand, sonst
    Nachfassen nach nachfassen Tagen ab dem letzten Versand bzw. Nachfassen."""
    d = _datum(z.get("datum"))
    v = _vorgang(z)
    if z.get("fremd") or d is None or v not in ("Entwurf", "Verschickt"):
        return None
    try:
        tage = int(tage or 0)
    except (TypeError, ValueError):
        tage = 0
    try:
        nachfassen = int(nachfassen or 0)
    except (TypeError, ValueError):
        nachfassen = 0
    versandt, nachgefasst, wv = verlauf(z)
    bis = d + datetime.timedelta(days=tage)
    kandidaten = []
    if v == "Verschickt":
        kandidaten.append((bis - datetime.timedelta(days=vorlauf), f"gültig bis {bis.strftime('%d.%m.%Y')}"))
    if wv is not None:
        kandidaten.append((wv, f"Wiedervorlage {wv.strftime('%d.%m.%Y')}"))
    elif v == "Verschickt" and nachfassen:
        basis = max(x for x in (versandt or d, nachgefasst) if x)
        kandidaten.append((basis + datetime.timedelta(days=nachfassen), "nachfassen" + (
            f" (zuletzt nachgefasst am {nachgefasst.strftime('%d.%m.%Y')})" if nachgefasst else "")))
    return min(kandidaten, key=lambda k: k[0]) if kandidaten else None


def kennzahlen(zeilen, heute=None, zeitraum=ZEITRAUM_TAGE):
    """Kennzahlen der eigenen Angebote mit Datum in den letzten zeitraum Tagen (vordatierte zählen nicht mit)."""
    heute = heute or datetime.date.today()
    ab = heute - datetime.timedelta(days=zeitraum)
    auswahl = [z for z in zeilen if not z.get("fremd") and ab <= (_datum(z.get("datum")) or heute) <= heute]
    beauftragt = [z for z in auswahl if _vorgang(z) == "Beauftragt"]
    abgelehnt = [z for z in auswahl if _vorgang(z) == "Abgelehnt"]
    entschieden = len(beauftragt) + len(abgelehnt)
    werte = [_betrag(z) for z in auswahl if _betrag(z)]
    quote = round(len(beauftragt) / entschieden, 3) if entschieden else None
    # Master-Prompt 21.11.2026 (Punkt 9): verloren, offen mit Umsatzpotenzial (× Trefferquote), Ø Gewinn
    from .absage import gewinn_wert
    offen = [z for z in auswahl if _vorgang(z) not in ("Beauftragt", "Abgelehnt", "Storniert", "Ersetzt")]
    offen_wert = round(sum(_betrag(z) for z in offen), 2)
    gewinne = [g for g in (gewinn_wert(z) for z in auswahl) if g is not None]
    return dict(zeitraum=zeitraum, angebote=len(auswahl), summe=round(sum(werte), 2),
                durchschnitt=round(sum(werte) / len(werte), 2) if werte else None,
                beauftragt=len(beauftragt), auftragswert=round(sum(_betrag(z) for z in beauftragt), 2),
                trefferquote=quote, abgelehnt=len(abgelehnt),
                abgelehnt_wert=round(sum(_betrag(z) for z in abgelehnt), 2), offen=len(offen), offen_wert=offen_wert,
                potenzial=round(offen_wert * len(beauftragt) / entschieden, 2) if entschieden else None,
                gewinn_mittel=round(sum(gewinne) / len(gewinne), 2) if gewinne else None)


def volumen(zeilen, heute=None, monate=6):
    """Angebotsvolumen der letzten monate Kalendermonate (Entwurf 4, Dashboard): je Monat (erster Tag des Monats,
    Summe angeboten, Summe beauftragt) aus Datum und Verkaufspreis netto der eigenen Angebote. Alte Fassungen
    (ersetzt) und Stornierte zählen nicht. Gleiche Werte wie die Angebotsliste (vk_netto)."""
    heute = heute or datetime.date.today()
    reihe = []
    j, m = heute.year, heute.month
    for _ in range(monate):
        reihe.append(datetime.date(j, m, 1))
        j, m = (j, m - 1) if m > 1 else (j - 1, 12)
    reihe.reverse()
    summen = {d: [0.0, 0.0] for d in reihe}
    for z in zeilen:
        if z.get("fremd") or _vorgang(z) in ("Ersetzt", "Storniert"):
            continue
        d = _datum(z.get("datum"))
        if d is None or d > heute:
            continue
        schluessel = datetime.date(d.year, d.month, 1)
        if schluessel in summen:
            summen[schluessel][0] += _betrag(z)
            if _vorgang(z) == "Beauftragt":
                summen[schluessel][1] += _betrag(z)
    return [(d, round(a, 2), round(b, 2)) for d, (a, b) in summen.items()]
