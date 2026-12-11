"""Angebot per E-Mail verschicken (Vorschlag V1, Patrick 31.10.2026).

Das Programm sendet nie selbst: „In Outlook öffnen“ zeigt die fertige E-Mail mit dem Angebots-PDF im Anhang, gesendet
wird in Outlook. Liegt die Anfrage-Mail des Kunden als .msg im Angebotsordner (Ordner „Anfrage“, aus dem Anfrage-Ordner
übernommen), wird die E-Mail als „Allen antworten“ auf diese Mail geöffnet (Verlauf bleibt beim Kunden zusammen).
Sonst eine neue E-Mail an den Absender der Anfrage bzw. an die E-Mail-Adresse des Kunden. Ohne klassisches Outlook
entsteht eine E-Mail-Datei (.eml) für das Standard-Mailprogramm.

Versandstatus (Entwicklungsplan Anfrageverwaltung Next Level, P0, 02.12.2026): Das Programm weiß nicht, ob in Outlook
wirklich auf „Senden“ gedrückt wurde. Darum steht im Versandverlauf (art 'mail') ein Status:
- UEBERGEBEN: „In Outlook öffnen“ hat die fertige E-Mail an Outlook übergeben (noch nicht gesendet),
- ENTWURF: als E-Mail-Datei gespeichert (Ersatz ohne Outlook oder von Hand), noch nicht gesendet,
- BESTAETIGT: Versand bestätigt, von Hand („Versand bestätigen“) oder aus den Gesendeten Elementen von Outlook
  (Betreff mit der Angebotsnummer, gesendet nach der Übergabe),
- NICHT_GESENDET: von Hand als „nicht gesendet“ markiert.
Nur BESTAETIGT zählt als Versand per E-Mail (Nachfassen, Reaktionszeit, Anfrage erledigt). Ältere Einträge ohne Status
(bis 0.9.614) gelten als „Versand nicht bestätigt“, nicht rückwirkend als sicher versendet.

PDF und Versand getrennt (Patrick 11.12.2026, „Trennen, mit Hinweisleiste“): das Angebots-PDF schreibt seit 0.9.695
einen Eintrag art 'pdf' (Dokument erstellt, KEIN Versand, Vorgang bleibt Entwurf). Verschickt wird ein Angebot durch
den bestätigten Mail-Versand, „Fertigstellen …“ oder „Als verschickt markieren“ (Post, ERP: Eintrag ohne art mit
markiert=True, Zeit und Kürzel). Ältere Einträge ohne art (Angebots-PDF bis 0.9.694) zählen unverändert als Versand."""
import datetime
import hashlib
import json
import re
import uuid
from pathlib import Path

from . import anfragen, mail
from .ausgabe import datum_text, gueltig_bis
from .materialanfrage import _vorlage, absender
from .stammdaten import EINSTELLUNG

ENDUNGEN = (".msg", ".eml")
ORDNER = (anfragen.ZIEL_FORMULAR, ".")       # Unterordner „Anfrage“ zuerst, dann der Angebotsordner selbst


def _einst(einst, name):
    w = (einst or {}).get(name)
    return w if isinstance(w, str) and w.strip() else EINSTELLUNG[name].vorgabe


def anfrage_mails(ordner):
    """Anfrage-Mails (.msg/.eml) im Angebotsordner, neueste zuerst (ältere Versionen „(alt)“ nicht)."""
    if not ordner:
        return []
    out = []
    for unter in ORDNER:
        o = Path(ordner) / unter
        try:
            out += [p for p in o.iterdir() if p.is_file() and p.suffix.lower() in ENDUNGEN and not anfragen.ist_alt(p)]
        except OSError:
            continue

    def zeit(p):
        m = mail.lesen(p)
        d = (m.datum or getattr(m, "datei_zeit", None)) if m else None
        try:
            return d.replace(tzinfo=None) if d else datetime.datetime.fromtimestamp(p.stat().st_mtime)
        except OSError:
            return datetime.datetime.min
    return sorted(dict.fromkeys(out), key=zeit, reverse=True)


def anrede(kunde):
    """Anrede aus dem Ansprechpartner des Kunden („Herr Meier“ -> „Sehr geehrter Herr Meier,“), sonst allgemein."""
    a = " ".join(str((kunde or {}).get("ansprechpartner") or "").split())
    for vorne, text in (("herr ", "Sehr geehrter"), ("frau ", "Sehr geehrte")):
        if a.lower().startswith(vorne) and len(a) > len(vorne):
            return f"{text} {a[0].upper()}{a[1:]},"
    return "Sehr geehrte Damen und Herren,"


def werte(kopf, einst, kunde=None, netto=None):
    """Platzhalter der Vorlagen: {anrede} {angebot} {kunde} {referenz} {gueltig} {lieferzeit} {netto} {datum}
    {absender}."""
    from .angebot import lieferzeit_text
    g = gueltig_bis(kopf or {}, einst or {}) if (kopf or {}).get("datum") else None
    ref = str((kopf or {}).get("kundenreferenz") or "").strip()
    return dict(anrede=anrede(kunde), angebot=(kopf or {}).get("nummer") or "", kunde=(kopf or {}).get("kunde") or "",
                referenz=f" zu Ihrer Anfrage {ref}" if ref else "", gueltig=datum_text(g.isoformat()) if g else "",
                lieferzeit=lieferzeit_text(kopf or {}) or "",
                netto=(f"{netto:,.2f} €".replace(",", "#").replace(".", ",").replace("#", ".")
                       if isinstance(netto, (int, float)) else ""),
                datum=datetime.date.today().strftime("%d.%m.%Y"), absender=absender(einst))


def betreff(kopf, einst, anfrage=None):
    """Betreff: Antwort auf die Anfrage-Mail („AW: …“), sonst aus der Vorlage."""
    if anfrage is not None and anfrage.betreff:
        b = anfrage.betreff.strip()
        return b if anfragen.PRAEFIX.match(b) else f"AW: {b}"
    return _vorlage(_einst(einst, "angebot_mail_betreff"), werte(kopf, einst)).strip()


def text(kopf, einst, kunde=None, netto=None):
    return _vorlage(_einst(einst, "angebot_mail_text"), werte(kopf, einst, kunde, netto)).strip()


def empfaenger(kunde, anfrage=None):
    """An: Absender der Anfrage-Mail (bzw. der Kunde in einer intern weitergeleiteten Mail, kunde_an), sonst die
    E-Mail des Kunden."""
    if anfrage is not None and getattr(anfrage, "keine_antwort", ""):
        return getattr(anfrage, "kunde_an", "") or str((kunde or {}).get("email") or "").strip()
    if anfrage is not None and "@" in (anfrage.absender or ""):
        return anfrage.absender
    return str((kunde or {}).get("email") or "").strip()


def antwort_moeglich(pfad, anfrage=None):
    """Nur eine .msg lässt sich in Outlook öffnen und beantworten (OpenSharedItem); .eml wird neue E-Mail. Nie bei
    einer intern weitergeleiteten Mail bzw. internen Anfrage (anfrage.keine_antwort): ihr Verlauf enthält Notizen der
    Kollegen, die nicht zum Kunden dürfen (19.11.2026)."""
    if anfrage is not None and getattr(anfrage, "keine_antwort", ""):
        return False
    return bool(pfad) and Path(pfad).suffix.lower() == ".msg"


def anfrage_sicher(m, eigene=(), firma=""):
    """Anfrage-Mail für „Angebot per E-Mail“: Kopie mit keine_antwort (Grund) und kunde_an, wenn sie intern
    weitergeleitet bzw. eine interne Anfrage ist (mail_zuordnung.antwort_ziel)."""
    import copy
    from . import mail_zuordnung
    if m is None:
        return None
    an, erlaubt, grund = mail_zuordnung.antwort_ziel(m, eigene, firma)
    if erlaubt:
        return m
    k = copy.copy(m)
    k.keine_antwort, k.kunde_an = grund, an
    return k


UEBERGEBEN, ENTWURF, BESTAETIGT, NICHT_GESENDET = "uebergeben", "entwurf", "bestaetigt", "nicht_gesendet"
UNBESTAETIGT = "unbestaetigt"       # älterer Eintrag ohne Status
OFFEN = (UEBERGEBEN, ENTWURF)
STATUS_TEXT = {UEBERGEBEN: "an Outlook übergeben, Versand nicht bestätigt",
               ENTWURF: "als E-Mail-Datei gespeichert, Versand nicht bestätigt",
               BESTAETIGT: "gesendet", NICHT_GESENDET: "nicht gesendet",
               UNBESTAETIGT: "Versandstatus nicht bestätigt (älterer Eintrag)"}
VON_HAND, GESENDETE = "von Hand", "Gesendete Elemente"


def _pdf_summe(pdf):
    try:
        h = hashlib.sha256()
        with open(pdf, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        return h.hexdigest()
    except (OSError, TypeError):
        return ""


def eintrag(an, antwort=False, datei=None, status=UEBERGEBEN, betreff_="", pdf=None, angebot=""):
    """Eintrag im Versandverlauf (angebote.versand): art 'mail' mit Status (UEBERGEBEN oder ENTWURF), Kennung,
    Betreff, Angebotsnummer und PDF mit Prüfsumme (welche Fassung ging hinaus)."""
    e = dict(art="mail", datum=datetime.date.today().isoformat(), an=an or "",
             zeit=datetime.datetime.now().isoformat(timespec="minutes"), status=status,
             kennung=uuid.uuid4().hex[:10])
    if antwort:
        e["antwort"] = True
    if datei:
        e["datei"] = datei
    if betreff_:
        e["betreff"] = betreff_
    if angebot:
        e["angebot"] = angebot
    if pdf:
        e["pdf"], e["pdf_sha256"] = Path(pdf).name, _pdf_summe(pdf)
    return e


def status(v):
    """Versandstatus eines Mail-Eintrags (ältere Einträge ohne Status: UNBESTAETIGT)."""
    return (v or {}).get("status") or UNBESTAETIGT


def gesendet(v):
    """Mail-Eintrag mit bestätigtem Versand."""
    return isinstance(v, dict) and v.get("art") == "mail" and v.get("status") == BESTAETIGT


def versandzeit(v):
    """Zeitpunkt des bestätigten Versands (Sendezeit aus Outlook, sonst Zeit der Bestätigung) als Text oder ''."""
    return (v.get("gesendet_am") or v.get("bestaetigt_am") or "") if gesendet(v) else ""


PDF_ART = "pdf"        # Angebots-PDF erstellt (seit 0.9.695): Dokument, kein Versand


def angebots_pdf(v):
    """Eintrag eines Angebots-PDFs bzw. eines als verschickt markierten Angebots (mit Netto): art 'pdf' (seit
    0.9.695) oder ohne art (bis 0.9.694 und „Als verschickt markieren“). Für den angebotenen Betrag (AB-Abweichung,
    Erlös-Soll der Nachkalkulation)."""
    return isinstance(v, dict) and v.get("art") in (None, "", PDF_ART)


def zaehlt_als_versand(v):
    """Eintrag, der als Versand zählt: ohne art (älteres Angebots-PDF, „als verschickt markiert“) oder bestätigte
    Mail. Ein Angebots-PDF (art 'pdf') ist nur erstellt, nicht verschickt."""
    return isinstance(v, dict) and (not v.get("art") or gesendet(v))


def vorgang_verschickt(db, angebot_id):
    """Vorgang Entwurf -> Verschickt nach einem tatsächlichen Versand (bestätigte Mail, von Hand markiert). Andere
    Vorgänge (Verschickt, Beauftragt, Abgelehnt) bleiben. Ergebnis: True, wenn gesetzt."""
    if (db.angebot(angebot_id) or {}).get("vorgang") in (None, "", "Entwurf"):
        db.vorgang_setzen(angebot_id, "Verschickt")
        return True
    return False


def offene(versand):
    """Mail-Einträge, deren Versand noch nicht bestätigt ist (übergeben oder als Datei gespeichert)."""
    return [v for v in versand or () if isinstance(v, dict) and v.get("art") == "mail" and v.get("status") in OFFEN]


def bestaetigen(db, angebot_id, kennung, gesendet_=True, wer="", wie=VON_HAND, gesendet_am=None, jetzt=None):
    """Versand eines Mail-Eintrags bestätigen (gesendet_) oder als nicht gesendet markieren. Der Eintrag behält
    Übergabezeit und Empfänger; dazu kommen bestaetigt_am, bestaetigt_von, bestaetigt_wie und (aus Outlook)
    gesendet_am. Ergebnis: der geänderte Eintrag oder None (unbekannt bzw. nicht mehr offen)."""
    jetzt = (jetzt or datetime.datetime.now()).isoformat(timespec="minutes")
    versand = list((db.angebot(angebot_id) or {}).get("versand") or [])
    for i, v in enumerate(versand):
        if isinstance(v, dict) and v.get("art") == "mail" and v.get("kennung") == kennung:
            if v.get("status") not in OFFEN:
                return None
            v = dict(v, status=BESTAETIGT if gesendet_ else NICHT_GESENDET, bestaetigt_am=jetzt,
                     bestaetigt_von=wer or "", bestaetigt_wie=wie)
            if gesendet_ and gesendet_am:
                v["gesendet_am"] = str(gesendet_am)[:16]
            versand[i] = v
            db.versand_setzen(angebot_id, versand)
            from . import anfragen_akten
            nummer = v.get("angebot") or (db.angebot(angebot_id) or {}).get("nummer") or ""
            if gesendet_:       # erst jetzt: Anfrage(n) vermerken und nach Erledigt (wie bisher nach dem Versand)
                vorgang_verschickt(db, angebot_id)      # PDF und Versand getrennt (11.12.2026)
                akten = anfragen_akten.angebot_gemailt(db, angebot_id, nummer, v.get("an", ""), kennung=kennung,
                                                       wie=wie, gesendet_am=v.get("gesendet_am", ""))
            else:
                akten = anfragen_akten.mail_nicht_gesendet(db, angebot_id, kennung)
            return dict(v, anfragen=akten)
    return None


def verlauf_text(v):
    """Zeile im Versandverlauf des Angebots, mit Versandstatus."""
    t = f"{datum_text(v.get('datum'))}: per E-Mail {'(Antwort auf die Anfrage) ' if v.get('antwort') else ''}"
    t += (f"an {v['an']}" if v.get("an") else "ohne Empfänger") + (f" ({v['datei']})" if v.get("datei") else "")
    st = status(v)
    if st == BESTAETIGT:
        z = versandzeit(v)
        wann = datetime.datetime.fromisoformat(z).strftime("%d.%m.%Y %H:%M") if z else ""
        return t + f" – gesendet{' ' + wann if wann else ''} ({v.get('bestaetigt_wie') or VON_HAND}" + \
            (f", {v['bestaetigt_von']}" if v.get("bestaetigt_von") else "") + ")"
    return t + f" – {STATUS_TEXT[st]}"


# ------------------------------------------------------------------ Gesendete Elemente (nur lesen)
def _nummer_muster(nummer):
    """Angebotsnummer als ganzes Wort im Betreff (2026-00500 trifft nicht 2026-005001)."""
    return re.compile(rf"(?<![\w-]){re.escape(str(nummer))}(?![\w-])") if nummer else None


def gesendet_abgleichen(db, gesendet_liste, wer=""):
    """Offene Mail-Einträge mit den Gesendeten Elementen [(Betreff, Sendezeit ISO)] abgleichen: eine Mail mit der
    Angebotsnummer im Betreff (bei einer Antwort auf die Anfrage: genau dem Betreff), gesendet nach der Übergabe,
    bestätigt den Versand. Nur eigene Angebote. Ergebnis: [(Angebots-ID, Nummer, Eintrag)]."""
    out = []
    for aid, versand in offene_angebote(db):
        kopf = db.angebot(aid) or {}
        nummer = kopf.get("nummer") or ""
        for v in offene(versand):
            muster = _nummer_muster(v.get("angebot") or nummer)
            ab = str(v.get("zeit") or "")[:16]
            treffer = [z for b, z in gesendet_liste if z and str(z)[:16] >= ab
                       and ((muster is not None and muster.search(b or ""))
                            or (v.get("betreff") and (b or "").strip() == v["betreff"].strip()))]
            if treffer:
                neu = bestaetigen(db, aid, v["kennung"], True, wer, GESENDETE, min(treffer))
                if neu is not None:
                    out.append((aid, nummer, neu))
    return out


# PowerShell: klassisches Outlook per COM, Gesendete Elemente nur lesen (Betreff und Sendezeit der letzten Tage, nur
# Mails, deren Betreff einen der Suchbegriffe enthält). Gesendet, gelöscht oder verschoben wird nichts.
GESENDET_PS = r"""
$ErrorActionPreference = 'Stop'
$begriffe = Get-Content -Raw -Encoding UTF8 -LiteralPath $args[1] | ConvertFrom-Json
$tage = [int]$args[2]
$o = New-Object -ComObject Outlook.Application
$f = $o.Session.GetDefaultFolder(5)
$ab = (Get-Date).AddDays(-$tage).ToString('g')
$items = $f.Items.Restrict("[SentOn] >= '" + $ab + "'")
$out = @()
foreach ($i in $items) {
    $b = [string]$i.Subject
    foreach ($s in $begriffe) {
        if ($s -and $b.Contains([string]$s)) { $out += @{ betreff = $b; zeit = $i.SentOn.ToString('s') }; break }
    }
}
ConvertTo-Json -InputObject @($out) -Compress | Set-Content -Encoding UTF8 -LiteralPath $args[0]
"""
GESENDET_TAGE = 30


def suchbegriffe(offen):
    """Suchbegriffe für die Gesendeten Elemente aus [(Angebots-ID, Versandverlauf)]: Angebotsnummern und Betreffe der
    offenen Mails."""
    out = []
    for _aid, versand in offen or ():
        for v in offene(versand):
            for b in (v.get("angebot"), v.get("betreff")):
                if b and b not in out:
                    out.append(str(b))
    return out


def gesendete(begriffe, ausfuehren=None, tage=GESENDET_TAGE):
    """Gesendete Elemente mit einem der Begriffe im Betreff (nur lesen). Ergebnis: (True, [(Betreff, Zeit ISO)]) oder
    (False, Fehlertext). ausfuehren(befehl) ersetzt subprocess.run (Tests)."""
    import subprocess
    import sys
    import tempfile
    if not begriffe:
        return True, []
    if ausfuehren is None and sys.platform != "win32":
        return False, "Outlook gibt es nur unter Windows."
    with tempfile.TemporaryDirectory() as tmp:
        skript, aus, ein = Path(tmp) / "gesendet.ps1", Path(tmp) / "gesendet.json", Path(tmp) / "begriffe.json"
        skript.write_text(GESENDET_PS, encoding="utf-8-sig")
        ein.write_text(json.dumps(list(begriffe), ensure_ascii=False), encoding="utf-8")
        befehl = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(skript), str(aus), str(ein),
                  str(int(tage))]
        try:
            if ausfuehren:
                r = ausfuehren(befehl)
            else:
                r = subprocess.run(befehl, capture_output=True, text=True, timeout=60,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as e:
            return False, str(e)
        if r.returncode != 0:
            return False, (r.stderr or r.stdout or "").strip()[:400] or f"Rückgabewert {r.returncode}"
        try:
            roh = aus.read_text(encoding="utf-8-sig").strip() if aus.exists() else ""
            d = json.loads(roh) if roh else []
        except ValueError:
            return False, "Antwort von Outlook nicht lesbar."
    d = [d] if isinstance(d, dict) else d
    return True, [(x.get("betreff") or "", x.get("zeit") or "") for x in d if isinstance(x, dict)]


def offene_angebote(db):
    """[(Angebots-ID, Versandverlauf)] eigener Angebote mit offenem Mail-Eintrag (schnell über den Text)."""
    out = []
    try:
        zeilen = db.con.execute("SELECT id, versand, fremd FROM angebote WHERE versand LIKE ? OR versand LIKE ?",
                                (f'%"status": "{UEBERGEBEN}"%', f'%"status": "{ENTWURF}"%')).fetchall()
    except Exception:       # noqa: BLE001 – ältere Datei ohne Spalte
        return []
    for aid, versand, fremd in zeilen:
        if fremd:
            continue
        try:
            v = json.loads(versand) if versand else []
        except ValueError:
            continue
        if offene(v):
            out.append((aid, v))
    return out
