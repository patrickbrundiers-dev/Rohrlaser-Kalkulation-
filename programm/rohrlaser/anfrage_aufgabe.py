"""Nächste Aktion oder Wartezustand je Anfrage (Auftrag C-2026-001, Paket 3, 03.12.2026).

Ziel: keine liegen gebliebenen Anfragen im Mehrplatzbetrieb. Jede aktive Anfrage (nicht erledigt, nicht aussortiert,
nicht gelöscht) hat genau eins von beiden:
  - eine nächste Aktion (Übernehmen, Zuweisen, Kalkulieren, Angebot senden, Nachfassen, Wiedervorlage prüfen) mit
    zuständigem Mitarbeiter, Frist und Eskalationsstufe, oder
  - einen ausdrücklichen Wartezustand (wartet auf Kunde / intern / auf Lieferant) mit Wiedervorlage.

Nichts davon ist eine eigene Tabelle (keine Schemaänderung): die Aufgabe wird aus dem Verlauf der Akte gerechnet
(Status, Bearbeiter, Zuweisung, Rückfrage, Ereignis ak.WARTEN, Angebote, Versand) und ist darum nach jedem Neustart, an
jedem Platz und im Notbetrieb gleich. Abwesenheit mit Vertretung steht je Mitarbeiter als Datei im Aktenordner
(ak.ABWESEND), ebenfalls für alle Plätze.

Fristen zählen in Arbeitstagen (Montag bis Freitag, ohne Feiertage des Bundeslands, feiertage.py); eine Wiedervorlage
auf einem Wochenende oder Feiertag gilt am nächsten Arbeitstag. Eskalation: 0 offen, 1 heute fällig, 2 überfällig,
3 seit mehr als ESKALATION_TAGE Arbeitstagen überfällig (Hinweis: Vertretung bzw. Admin informieren). Ohne Qt."""
import datetime

from . import anfragen_akten as ak
from . import feiertage

AKTION, WARTEN = "aktion", "warten"
ESKALATION_TAGE = 2
STUFE_TEXT = {0: "", 1: "heute fällig", 2: "überfällig", 3: "überfällig, bitte Vertretung/Admin informieren"}


def naechster_arbeitstag(d, land=None):
    """d selbst, wenn es ein Arbeitstag ist, sonst der nächste."""
    while d is not None and not feiertage.ist_arbeitstag(d, land):
        d += datetime.timedelta(days=1)
    return d


def arbeitstage_ueber(frist, heute, land=None):
    """Arbeitstage, die heute nach der Frist liegt (0 = heute fällig oder noch nicht)."""
    n, d = 0, frist
    while d < heute:
        d += datetime.timedelta(days=1)
        if feiertage.ist_arbeitstag(d, land):
            n += 1
    return n


def stufe(frist, heute, land=None):
    if frist is None or frist > heute:
        return 0
    if frist == heute:
        return 1
    return 3 if arbeitstage_ueber(frist, heute, land) > ESKALATION_TAGE else 2


def abwesend_heute(abwesenheiten, kuerzel, heute):
    """Eintrag der Abwesenheit, wenn kuerzel heute abwesend ist, sonst None."""
    d = (abwesenheiten or {}).get(kuerzel)
    return d if d and d["von"] <= heute <= d["bis"] else None


def vertretene(abwesenheiten, ich, heute):
    """Kürzel der Kollegen, die heute abwesend sind und von ich vertreten werden."""
    return {k for k, d in (abwesenheiten or {}).items()
            if ich and d.get("vertretung") == ich and d["von"] <= heute <= d["bis"]}


def zustaendig(akte, abwesenheiten=None, heute=None):
    """(wer, vertritt): wer handelt jetzt (Bearbeiter bzw. Zugewiesener, bei Abwesenheit die Vertretung), vertritt =
    Kürzel des abwesenden Kollegen oder ''. wer '' = noch niemand (Team)."""
    heute = heute or datetime.date.today()
    eigner = akte.bearbeiter if akte.status == ak.BEARBEITUNG else (akte.stand.get("zugewiesen") or "")
    ab = abwesend_heute(abwesenheiten, eigner, heute) if eigner else None
    if ab and ab.get("vertretung"):
        return ab["vertretung"], eigner
    return eigner, ""


def naechste(akte, heute=None, ampel=None, nachfassen=None, abwesenheiten=None, land=None):
    """Nächste Aktion bzw. Wartezustand der Akte: dict(art AKTION/WARTEN, text, frist (date oder None), wer, vertritt,
    abwesend (Eigner ohne Vertretung abwesend), stufe 0-3, hinweis) oder None, wenn die Anfrage nicht aktiv ist.
    ampel: (Stufe, fällig am, Text) aus ak.ampel; nachfassen: anfrage_nachfassen.stand(...)."""
    if akte.status == ak.ERLEDIGT or akte.aussortiert or akte.geloescht:
        return None
    heute = heute or datetime.date.today()
    s = akte.stand
    wer, vertritt = zustaendig(akte, abwesenheiten, heute)
    eigner = vertritt or wer
    ohne_vertretung = bool(eigner and not vertritt and abwesend_heute(abwesenheiten, eigner, heute))
    frist_ampel = (ampel or (None, None, ""))[1]
    if isinstance(frist_ampel, datetime.datetime):
        frist_ampel = frist_ampel.date()

    def raus(art, text, frist=None, hinweis=""):
        st = stufe(frist, heute, land) if art == AKTION else 0
        if ohne_vertretung:
            hinweis = (hinweis + "; " if hinweis else "") + f"{eigner} ist abwesend und hat keine Vertretung"
        return dict(art=art, text=text, frist=frist, wer=wer, vertritt=vertritt, abwesend=ohne_vertretung,
                    stufe=st, hinweis=hinweis)

    w = s.get("warten") or {}
    if w:                                               # ausdrücklicher Wartezustand von Hand
        bis = naechster_arbeitstag(_tag(w.get("bis")), land)
        was = ak.WARTEN_ARTEN.get(w.get("art"), "wartet")
        grund = f" ({w['grund']})" if w.get("grund") else ""
        if bis and bis <= heute:
            seit = _tag(w.get("seit"))
            return raus(AKTION, f"Wiedervorlage: {was}{grund}" + (f" seit {seit:%d.%m.}" if seit else "") + " prüfen",
                        bis)
        return raus(WARTEN, was + grund + (f", Wiedervorlage {bis:%d.%m.%Y}" if bis else ""), bis)
    if s.get("rueckfrage"):                             # Rückfrage an den Kunden offen
        nf = nachfassen or {}
        if nf.get("faellig_ist"):
            return raus(AKTION, "Beim Kunden nachfassen: " + nf.get("text", "Rückfrage ohne Antwort"),
                        nf.get("faellig"))
        return raus(WARTEN, "wartet auf Kunde (Rückfrage" + (f", nachfassen ab {nf['faellig']:%d.%m.}"
                                                             if nf.get("faellig") else "") + ")", nf.get("faellig"))
    if s.get("antwort_offen") and s.get("versendet"):    # C-2026-003 F-2: Kunde hat sich zum Angebot gemeldet
        am = _tag(s["antwort_offen"])
        return raus(AKTION, "Rückmeldung des Kunden" + (f" vom {am:%d.%m.}" if am else "") + " bearbeiten")
    if akte.status == ak.NEU:
        if not s.get("zugewiesen"):
            return raus(AKTION, "Übernehmen oder zuweisen", frist_ampel)
        return raus(AKTION, f"Übernehmen ({s['zugewiesen']} zugewiesen)", frist_ampel)
    # Angebote (C-2026-003 F-2, 03.12.2026): nur ein bestätigter Versand zählt (ak.VERSENDET); vorbereitet (an
    # Outlook übergeben bzw. als Mail-Datei gespeichert) ist „Versand ausstehend“, als nicht gesendet markiert ist
    # sichtbar „nicht gesendet“. Jedes Angebot für sich: der Versand des einen erledigt nicht das andere.
    vers = versand(akte)
    offen = [n for n in s.get("angebote") or () if vers.get(n, {}).get("art") != GESENDET]
    erledigt = [n for n in s.get("angebote") or () if n not in offen]
    hinweis = "; ".join(versand_text(n, vers[n]) for n in erledigt)
    if offen:
        fehl = [n for n in offen if vers.get(n, {}).get("art") == NICHT_GESENDET]
        aus = [n for n in offen if vers.get(n, {}).get("art") == AUSSTEHEND]
        if fehl:
            n = fehl[-1]
            return raus(AKTION, f"Angebot {n} senden ({versand_text(n, vers[n])})", frist_ampel, hinweis)
        if aus:
            n = aus[-1]
            return raus(AKTION, f"Versand von Angebot {n} bestätigen ({versand_text(n, vers[n])})", frist_ampel,
                        hinweis)
        return raus(AKTION, f"Angebot {offen[-1]} senden", frist_ampel, hinweis)
    if erledigt:                                        # alle Angebote beim Kunden: neutral, ohne Frist
        return raus(WARTEN, WARTEN_VERSENDET + " (" + ", ".join(
            n + (f" am {_tag(vers[n]['zeit']):%d.%m.}" if _tag(vers[n].get("zeit")) else "") for n in erledigt) + ")")
    return raus(AKTION, "Kalkulieren", frist_ampel)


GESENDET, AUSSTEHEND, NICHT_GESENDET = "gesendet", "ausstehend", "nicht_gesendet"
WARTEN_VERSENDET = "Angebot versendet – Rückmeldung offen"


def versand(akte):
    """Versandstand je verknüpftem Angebot aus dem Verlauf: {Nummer: dict(art GESENDET/AUSSTEHEND/NICHT_GESENDET,
    zeit, wie, an, status)}. GESENDET nur bei bestätigtem Versand (ak.VERSENDET mit Kennung bzw. wie; ältere Einträge
    ohne beides zählen wie bisher als gesendet, sind aber als unbestätigt gekennzeichnet). Später vorbereitete Mails
    eines schon gesendeten Angebots ändern daran nichts. Ohne Eintrag: kein Schlüssel (Angebot noch nicht
    übergeben)."""
    s, out = akte.stand, {}
    for m in s.get("nicht_gesendet") or ():
        out[m.get("angebot", "")] = dict(art=NICHT_GESENDET, zeit=m.get("zeit_nicht") or m.get("zeit", ""),
                                         an=m.get("an", ""), status=m.get("status", ""))
    for m in s.get("mail_offen") or ():
        out[m.get("angebot", "")] = dict(art=AUSSTEHEND, zeit=m.get("zeit", ""), an=m.get("an", ""),
                                         status=m.get("status", ""))
    for v in s.get("versendet") or ():
        out[v.get("angebot", "")] = dict(art=GESENDET, zeit=v.get("gesendet_am") or v.get("zeit", ""),
                                         an=v.get("an", ""), wie=v.get("wie", ""),
                                         bestaetigt=bool(v.get("wie") or v.get("kennung")))
    return out


def versand_text(nummer, v):
    """Kurzer Versandstand eines Angebots, z. B. „versendet 03.12.“, „an Outlook übergeben 03.12., Versand nicht
    bestätigt“, „nicht gesendet 03.12.“."""
    tag = _tag(v.get("zeit"))
    am = f" {tag:%d.%m.}" if tag else ""
    if v["art"] == GESENDET:
        return f"{nummer} versendet{am}" + ("" if v.get("bestaetigt") else " (älterer Eintrag, nicht bestätigt)")
    if v["art"] == NICHT_GESENDET:
        return f"als nicht gesendet markiert{am}"
    wie = "als Mail-Datei gespeichert" if v.get("status") == "entwurf" else "an Outlook übergeben"
    return f"{wie}{am}, Versand nicht bestätigt"


def text(aufgabe):
    """Eine Zeile für Liste und Kopf, z. B. „Kalkulieren · PB (Vertretung für MK) · fällig 04.12. · überfällig“."""
    if not aufgabe:
        return ""
    teile = [aufgabe["text"]]
    if aufgabe["wer"]:
        teile.append(aufgabe["wer"] + (f" (Vertretung für {aufgabe['vertritt']})" if aufgabe["vertritt"] else ""))
    if aufgabe["art"] == AKTION and aufgabe["frist"]:
        teile.append(f"fällig {aufgabe['frist']:%d.%m.}")
    if STUFE_TEXT.get(aufgabe["stufe"]):
        teile.append(STUFE_TEXT[aufgabe["stufe"]])
    if aufgabe["hinweis"]:
        teile.append(aufgabe["hinweis"])
    return " · ".join(teile)


def _tag(iso):
    if isinstance(iso, datetime.date) and not isinstance(iso, datetime.datetime):
        return iso
    d = ak._datum(iso) if iso else None
    if d is None:
        try:
            return datetime.date.fromisoformat(str(iso or "")[:10])
        except ValueError:
            return None
    return d.date()
