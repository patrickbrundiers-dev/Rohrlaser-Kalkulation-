"""Vertriebskarte der Anfrage (Lückenplan 17.12.2026 Paket 4, Plan „Anfrageverwaltung Next Level“ 02.12.2026 P1).

Die Anfrage (technische Bearbeitung) und die Angebotsentscheidung beim Kunden sind zwei Abläufe: eine Anfrage ist nach
dem bestätigten Versand erledigt, das Angebot wartet aber noch auf den Kunden. Die Karte „Vertrieb /
Angebotsentscheidung“ in der Übersicht der Anfrage zeigt darum je verknüpftem Angebot und allen seinen Fassungen
(angebote.ersetzt_durch, W10): Nummer, Netto, Vorgang als Vertriebsstand, gültig bis, tatsächlichen Versand, letzten
Kundenkontakt und die nächste Aktion; dazu oben den Gesamtstand des Vorgangs.

Keine eigene Status- oder Fristenlogik (Plan Abschnitt 8): alles kommt aus dem Vorgang des Angebots (Entwurf,
Verschickt, Beauftragt, Abgelehnt), dem Versandverlauf (angebote.versand: bestätigter Versand, Nachfassen,
Wiedervorlage, Absage, Bestellung), dem Versandstand in der Akte (anfrage_aufgabe.versand) und der Wiedervorlage-Regel
der Startseite (cockpit.naechster_termin, Einstellungen „gueltigkeit“ und „nachfassen_tage“). Nur lesen, ohne Qt,
keine Schemaänderung."""
import datetime
import html
import json

from . import cockpit
from . import design

ENTWURF, OFFEN, VERHANDLUNG, GEWONNEN, VERLOREN, ABGELAUFEN, ERSETZT = (
    "entwurf", "offen", "verhandlung", "gewonnen", "verloren", "abgelaufen", "ersetzt")
STATUS_TEXT = {ENTWURF: "Entwurf, noch nicht beim Kunden", OFFEN: "wartet auf Kunde",
               VERHANDLUNG: "Kunde hat sich gemeldet", GEWONNEN: "gewonnen", VERLOREN: "verloren",
               ABGELAUFEN: "Gültigkeit abgelaufen", ERSETZT: "ersetzt"}
STATUS_ART = {ENTWURF: "neutral", OFFEN: "info", VERHANDLUNG: "warnung", GEWONNEN: "ok", VERLOREN: "fehler",
              ABGELAUFEN: "warnung", ERSETZT: "neutral"}
# Gesamtstand des Vorgangs: der weiteste der aktuellen Fassungen (gewonnen schlägt alles, dann offen …)
RANG = {GEWONNEN: 6, VERHANDLUNG: 5, OFFEN: 4, ENTWURF: 3, ABGELAUFEN: 2, VERLOREN: 1, ERSETZT: 0}
MAX_FASSUNGEN = 50          # Schutz gegen eine Ringkette in ersetzt_durch
SQL = ("SELECT id, nummer, kunde, datum, vorgang, ersetzt_durch, vk_netto, versand, auftragsnr, fremd, bearbeiter "
       "FROM angebote WHERE nummer=? ORDER BY id DESC LIMIT 1")


def _datum(text):
    try:
        return datetime.date.fromisoformat(str(text or "")[:10])
    except ValueError:
        return None


def _zeile(db, nummer):
    r = db.con.execute(SQL, (nummer,)).fetchone()
    if r is None:
        return None
    z = dict(zip(("id", "nummer", "kunde", "datum", "vorgang", "ersetzt_durch", "vk_netto", "versand", "auftragsnr",
                  "fremd", "bearbeiter"), tuple(r)))
    try:
        z["versand"] = json.loads(z["versand"]) if z["versand"] else []
    except (TypeError, ValueError):
        z["versand"] = []
    return z


def zeilen(db, nummern):
    """Angebote zu den verknüpften Nummern samt allen Fassungen (vorige und spätere über ersetzt_durch), je Nummer
    einmal, ältere Fassung zuerst. Nummern, die es nicht (mehr) gibt, stehen als {'nummer', 'fehlt': True} da."""
    out, gesehen, offen = {}, set(), list(nummern or ())
    while offen and len(gesehen) < MAX_FASSUNGEN:
        n = str(offen.pop(0) or "")
        if not n or n in gesehen:
            continue
        gesehen.add(n)
        z = _zeile(db, n)
        if z is None:
            out[n] = dict(nummer=n, fehlt=True)
            continue
        out[n] = z
        if z.get("ersetzt_durch"):
            offen.append(z["ersetzt_durch"])
        offen += [r[0] for r in db.con.execute("SELECT nummer FROM angebote WHERE ersetzt_durch=?", (n,))]
    return sorted(out.values(), key=lambda z: (z.get("fehlt", False), str(z.get("datum") or ""), z.get("id") or 0))


def auftraege(db, nummern):
    """{Angebotsnummer: Auftragsnummer} aus auftrag_angebote; ohne Auftragstabellen leer."""
    nummern = [n for n in nummern if n]
    if not nummern:
        return {}
    try:
        return {n: a or "" for n, a in db.con.execute(
            "SELECT aa.nummer, k.nummer FROM auftrag_angebote aa LEFT JOIN auftrag_kopf k ON k.uid = aa.auftrag "
            f"WHERE aa.nummer IN ({','.join('?' * len(nummern))})", nummern)}
    except Exception:           # noqa: BLE001 – ohne Auftragstabellen (ältere Datenbank, Notbetrieb): keine Aufträge
        return {}


def _letzte(z, art):
    alle = [e for e in z.get("versand") or () if isinstance(e, dict) and e.get("art") == art]
    return alle[-1] if alle else None


def eintrag(z, tage, nachfassen=0, heute=None, versand_akte=None, antwort_offen=False, auftrag=None):
    """Eine Zeile der Karte: dict(nummer, id, fehlt, netto, status, status_text, vorgang, gueltig_bis, versandt,
    versand_hinweis, kontakt, naechste, faellig, fremd, ersetzt_durch, auftrag, bestellnr).
    versand_akte: Versandstand dieses Angebots aus der Akte (anfrage_aufgabe.versand), antwort_offen: der Kunde hat
    sich zur Anfrage gemeldet (Akte), auftrag: Auftragsnummer, wenn es einen Auftrag gibt (sonst None)."""
    heute = heute or datetime.date.today()
    if z.get("fehlt"):
        return dict(nummer=z["nummer"], id=None, fehlt=True, netto=None, status="", status_text="Angebot nicht da",
                    vorgang="", gueltig_bis=None, versandt=None, versand_hinweis="", kontakt=None, naechste="",
                    faellig=False, fremd="", ersetzt_durch="", auftrag=None, bestellnr="")
    vorgang = cockpit._vorgang(z)
    versandt, nachgefasst, _wv = cockpit.verlauf(z)
    try:
        bis = _datum(z.get("datum")) + datetime.timedelta(days=int(tage or 0))
    except (TypeError, ValueError):
        bis = None
    absage, bestellung = _letzte(z, "absage"), _letzte(z, "bestellung")
    kontakte = [(nachgefasst, "nachgefasst")]
    if absage:
        kontakte.append((_datum(absage.get("datum")), "Absage"))
    if bestellung:
        kontakte.append((_datum(bestellung.get("datum")), "Bestellung"))
    kontakte = [k for k in kontakte if k[0]]
    kontakt = max(kontakte, key=lambda k: k[0]) if kontakte else None
    va = versand_akte or {}
    hinweis = ""
    if va.get("art") == "ausstehend":
        hinweis = "Versand vorbereitet, nicht bestätigt"
    elif va.get("art") == "nicht_gesendet":
        hinweis = "als nicht gesendet markiert"
    elif any(isinstance(e, dict) and e.get("art") == "mail" and e.get("status") not in ("bestaetigt", None)
             for e in z.get("versand") or ()) and not versandt:
        hinweis = "Versand vorbereitet, nicht bestätigt"
    if va.get("art") == "gesendet" and not versandt:        # Versand in der Akte bestätigt (Outlook)
        versandt = _datum(va.get("zeit"))
    naechste, faellig = "", False
    if vorgang == "Ersetzt":
        status = ERSETZT
    elif vorgang == "Beauftragt":
        status = GEWONNEN
        if auftrag is None:
            naechste, faellig = "Auftrag anlegen", True
    elif vorgang == "Abgelehnt":
        status = VERLOREN
    elif vorgang == "Verschickt":
        status = VERHANDLUNG if antwort_offen else (ABGELAUFEN if bis and bis < heute else OFFEN)
    else:
        status = ENTWURF
        if hinweis.startswith("Versand vorbereitet"):
            naechste, faellig = "Versand bestätigen", True
        elif not z.get("fremd"):
            naechste = "Angebot senden"
    if status in (OFFEN, VERHANDLUNG, ABGELAUFEN, ENTWURF) and not naechste.startswith("Versand"):
        t = cockpit.naechster_termin(z, tage, nachfassen=nachfassen)
        if status == VERHANDLUNG:
            naechste, faellig = "Rückmeldung des Kunden bearbeiten", True
        elif t is not None:
            ab, grund = t
            faellig = ab <= heute
            naechste = ("Wiedervorlage fällig: " if faellig else f"Wiedervorlage ab {ab:%d.%m.%Y}: ") + grund
    text = STATUS_TEXT.get(status, status)
    if status == VERLOREN and absage:
        text += f" ({absage.get('grund') or 'ohne Angabe'})"
    elif status == ERSETZT:
        text += f" durch {z.get('ersetzt_durch')}"
    return dict(nummer=z.get("nummer") or "", id=z.get("id"), fehlt=False,
                netto=z.get("vk_netto") if isinstance(z.get("vk_netto"), (int, float)) else None,
                status=status, status_text=text, vorgang=vorgang, gueltig_bis=bis, versandt=versandt,
                versand_hinweis=hinweis, kontakt=kontakt, naechste=naechste, faellig=faellig,
                fremd=z.get("fremd") or "", ersetzt_durch=z.get("ersetzt_durch") or "", auftrag=auftrag,
                bestellnr=z.get("auftragsnr") or "")


def gesamt(eintraege):
    """Gesamtstand des Vorgangs aus den aktuellen Fassungen: (Status, Text) oder ('', '') ohne Angebot."""
    aktuell = [x for x in eintraege if not x["fehlt"] and x["status"] != ERSETZT]
    if not aktuell:
        return "", ""
    best = max(aktuell, key=lambda x: RANG.get(x["status"], 0))["status"]
    return best, STATUS_TEXT[best]


def karte(db, akte, tage, nachfassen=0, heute=None):
    """Alles für die Karte einer Akte: dict(eintraege, gesamt (Status, Text), antwort_am) oder None ohne Angebot."""
    from . import anfrage_aufgabe as aufg
    nummern = list(akte.stand.get("angebote") or ())
    if not nummern:
        return None
    zs = zeilen(db, nummern)
    vers = aufg.versand(akte)
    auf = auftraege(db, [z["nummer"] for z in zs if not z.get("fehlt")])
    s = akte.stand
    eintraege = [eintrag(z, tage, nachfassen, heute, vers.get(z["nummer"]), bool(s.get("antwort_offen")),
                         auf.get(z["nummer"])) for z in zs]
    return dict(eintraege=eintraege, gesamt=gesamt(eintraege), antwort_am=_datum(s.get("antwort_am")))


def _euro(w):
    return f"{w:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def _zeichen(status):
    """Zeichen vor dem Stand (Status nie nur über die Farbe, design.CHIPS)."""
    art = STATUS_ART.get(status)
    z = design.CHIPS.get(art, ("", "", ""))[2] if art in ("ok", "warnung", "fehler") else ""
    return f"{z} " if z else ""


def html_text(k, farben=None):
    """HTML der Karte (für anfragen_detail.karte). farben: {Art: Farbe} für Status und Fälligkeit."""
    if not k:
        return ""
    e = html.escape
    farben = farben or {}
    st, text = k["gesamt"]
    kopf = (f"<p><b>Stand:</b> <span style='color:{farben.get(STATUS_ART.get(st), '')}'>{e(_zeichen(st) + text)}</span>"
            + (f" · letzter Kundenkontakt {k['antwort_am']:%d.%m.%Y}" if k.get("antwort_am") else "") + "</p>")
    zeilen_ = []
    for x in k["eintraege"]:
        if x["fehlt"]:
            zeilen_.append(f"<tr><td>{e(x['nummer'])}</td><td colspan='5' style='color:{farben.get('neutral', '')}'>"
                           "Angebot nicht (mehr) in der Datenbank</td></tr>")
            continue
        alt = x["status"] == ERSETZT
        nr = f"<a href='angebot:{e(x['nummer'])}'>{e(x['nummer'])}</a>"
        versand = (f"versendet {x['versandt']:%d.%m.%Y}" if x["versandt"] else
                   "noch nicht versendet" if x["status"] == ENTWURF else "")
        if x["versand_hinweis"]:
            versand += (" · " if versand else "") + x["versand_hinweis"]
        kontakt = f"{x['kontakt'][1]} {x['kontakt'][0]:%d.%m.%Y}" if x["kontakt"] else ""
        mehr = []
        if x["auftrag"]:
            mehr.append(f"Auftrag {x['auftrag']}")
        if x["bestellnr"]:
            mehr.append(f"Bestell-Nr. {x['bestellnr']}")
        if x["fremd"]:
            mehr.append(f"bearbeitet {x['fremd']}")
        farbe = farben.get("fehler" if x["faellig"] else "neutral", "")
        grau = f" style='color:{farben.get('neutral', '')}'" if alt else ""
        status = (f"<span style='color:{farben.get(STATUS_ART.get(x['status']), '')}'>"
                  f"{e(_zeichen(x['status']) + x['status_text'])}</span>"
                  if not alt else e(x["status_text"]))
        zeilen_.append(
            f"<tr{grau}><td>{nr}</td>"
            f"<td align='right'>{_euro(x['netto']) if x['netto'] is not None else ''}</td>"
            f"<td>{status}" + (f"<br>{e(', '.join(mehr))}" if mehr else "") + "</td>"
            + (f"<td>{x['gueltig_bis']:%d.%m.%Y}</td>" if x["gueltig_bis"] and x["status"] in (ENTWURF, OFFEN, VERHANDLUNG, ABGELAUFEN)
               else "<td></td>")
            + f"<td>{e(versand)}" + (f"<br>{e(kontakt)}" if kontakt else "") + "</td>"
            f"<td style='color:{farbe}'>{e(x['naechste'])}</td></tr>")
    tabelle = ("<table cellspacing='0' cellpadding='3' width='100%'><tr>"
               "<th align='left'>Angebot</th><th align='right'>Netto</th><th align='left'>Vertrieb</th>"
               "<th align='left'>Gültig bis</th><th align='left'>Versand / Kontakt</th>"
               "<th align='left'>Nächste Aktion</th></tr>" + "".join(zeilen_) + "</table>")
    return kopf + tabelle
