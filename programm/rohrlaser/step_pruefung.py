"""Prüfstatus je STEP-Merkmal (Wettbewerbsvergleich P0-3): erkannte und nicht eindeutig erkannte Geometrie sichtbar
trennen, Rohdaten und Annahmen der Messung festhalten, manuelle Korrekturen protokollieren.

Je Teil eine Liste Merkmale: Profilform, Querschnitt, Wandstärke, Länge, Ende A, Ende B, Innenkonturen,
Gewinde-Vorschlag, Anbauteile und Hinweise der Messung, je mit Status
  sicher        – die Messung meldet das Merkmal als sicher erkannt
  prüfen        – wahrscheinlich bzw. unsicher erkannt, Annahme (z. B. Gewinde aus dem Kernloch) oder Hinweis
  nicht erkannt – fehlt oder ist kein Standardprofil (Sonderprofil wird nie still als Standardprofil gerechnet)
Grundlage ist die Erkennungssicherheit, die STEP-Import.exe je Merkmal schreibt (Spalte 'sicherheit':
sicher / wahrscheinlich / unsicher / nicht ausgewertet); 'wahrscheinlich' gilt hier als 'prüfen'.

Gespeichert je Position als JSON (positionen.step_merkmale): {merkmale, roh (Messwerte), datei, am, korrekturen
[{am, feld, alt, neu}], geprueft (am, wer)}. Ändert jemand nach dem Import ein gemessenes Feld der Position, hängt
die Datenbank (position_aendern) eine Korrektur an; die Korrekturen bleiben mit der Position gespeichert.
"""
from . import design
import datetime
import json

SICHER, PRUEFEN, NICHT = "sicher", "prüfen", "nicht erkannt"
RANG = {SICHER: 0, PRUEFEN: 1, NICHT: 2}
# Felder der Position, die aus der Messung kommen (Änderung von Hand = Korrektur)
GEMESSEN = ("profil_id", "laenge", "schneidweg", "einstiche", "a_gerade", "a_schnitt", "b_gerade", "b_schnitt",
            "innen", "gravur", "bohrungen", "gewinde", "a_ende", "b_ende")
ROH = ("profilform", "abm_a", "abm_b", "wandstaerke", "flaeche", "laenge", "schneidweg", "ende_a", "ende_b",
       "ende_a_gerade", "ende_b_gerade", "innen", "innen_konturen", "gravur", "bohrungen", "sicherheit",
       "pruefstatus", "profil_id_vorschlag", "hinweise", "huelle")



def _vieleck(m):
    from .vieleckprofile import aus_messung
    return aus_messung(m)

def _sicherheit(m):
    out = {}
    for teil in (m.get("sicherheit") or "").split(";"):
        k, _, v = teil.partition("=")
        if k.strip():
            out[k.strip()] = v.strip()
    return out


def _z(m, name):
    try:
        return float(m.get(name) or 0)
    except (TypeError, ValueError):
        return 0.0


def _status(wert):
    return {"sicher": SICHER, "wahrscheinlich": PRUEFEN, "unsicher": PRUEFEN}.get(wert, PRUEFEN)


def _ende(m, seite):
    """(Wert, Status, Grund) eines Endes aus der Konturliste der Messung."""
    gerade = m.get(f"ende_{seite.lower()}_gerade") == "1"
    if gerade:
        return "gerade", SICHER, ""
    try:
        liste = json.loads(m.get("konturen_liste") or "[]")
    except (TypeError, ValueError):
        liste = []
    d = next((x for x in liste if isinstance(x, dict) and x.get("art") == f"Ende {seite}"), None) if isinstance(
        liste, list) else None
    form = (d or {}).get("form") or ""
    if form in ("Gehrung", "Schrägschnitt zweiachsig") and (d or {}).get("gehrung"):
        return f"{form} {float(d['gehrung']):g}°", SICHER if d.get("richtung") is not None else PRUEFEN, \
            "" if d.get("richtung") is not None else "Richtung der Gehrung nicht gemessen"
    if form:
        return form, PRUEFEN, "nicht gerades Ende mit Ausklinkung oder Kontur: im Schneidweg-Rechner prüfen"
    return "nicht gerade", PRUEFEN, "Form des Endes nicht erkannt"


def merkmale(m, gewinde_vorschlag=None):
    """Merkmale eines gemessenen Teils (Messwerte von STEP-Import.exe): [dict(merkmal, wert, status, grund)]."""
    if m.get("fehler"):
        return [dict(merkmal="Datei", wert="", status=NICHT, grund=str(m["fehler"]))]
    si = _sicherheit(m)
    form = m.get("profilform") or ""
    out = []

    def neu(merkmal, wert, status, grund=""):
        out.append(dict(merkmal=merkmal, wert=wert, status=status, grund=grund))
    if form in ("Drehteil", "Frästeil"):     # Zukaufteil: keine Laser-Merkmale (Wand, Enden, Konturen)
        from . import drehfraes
        d = drehfraes.daten(m) or {}
        st = _status(si.get("profil"))
        neu("Art", form, st, "" if st == SICHER else "nur nach den Maßen erkannt: prüfen, ob es gelasert wird")
        neu("Maße", drehfraes.masse_text(d), SICHER)
        neu("Merkmale", ", ".join((d.get("merkmale") or []) + (d.get("zusatz") or [])), SICHER)
        return out
    if not form:
        neu("Profilform", "", NICHT, "kein Profilquerschnitt gefunden")
    elif "Sonderprofil" in form:
        neu("Profilform", form, NICHT, "kein Standardprofil: Profil von Hand wählen oder anlegen")
    else:
        neu("Profilform", form, _status(si.get("profil")),
            "" if si.get("profil") == "sicher" else f"Erkennung {si.get('profil') or 'ohne Angabe'}")
    a, b = _z(m, "abm_a"), _z(m, "abm_b")
    if a <= 0:
        neu("Querschnitt", "", NICHT, "Abmessung fehlt")
    elif form == "Vieleckrohr" and _vieleck(m):    # Q2: Seitenzahl und Schlüsselweite statt Hüllrechteck
        sw, n = _vieleck(m)
        neu("Querschnitt", f"{n}-kant, Schlüsselweite {sw:g} mm (Hülle {a:g} × {b:g} mm)", _status(si.get("profil")))
    else:
        neu("Querschnitt", f"{a:g} × {b:g} mm" if b else f"{a:g} mm", _status(si.get("profil")),
            "" if si.get("profil") == "sicher" else "Abmessung aus unsicherer Profilerkennung")
    w = _z(m, "wandstaerke")
    if w <= 0 and form not in ("Flachstahl",):
        neu("Wandstärke", "", NICHT, "Wandstärke nicht gemessen")
    else:
        neu("Wandstärke", f"{w:g} mm", _status(si.get("wandstaerke")),
            "" if si.get("wandstaerke") == "sicher" else f"Erkennung {si.get('wandstaerke') or 'ohne Angabe'}")
    lg = _z(m, "laenge")
    if lg <= 0:
        neu("Länge", "", NICHT, "Länge nicht gemessen")
    else:
        s_l = si.get("laenge") or si.get("achse")
        neu("Länge", f"{lg:g} mm", _status(s_l), "" if s_l == "sicher" else f"Achse/Länge {s_l or 'ohne Angabe'}")
    for seite in ("A", "B"):
        wert, status, grund = _ende(m, seite)
        neu(f"Ende {seite}", wert, status, grund)
    n_innen = int(_z(m, "innen_konturen"))
    s_k = si.get("konturen")
    if s_k == "nicht ausgewertet":
        neu("Innenkonturen", "", PRUEFEN, "Konturen nicht ausgewertet: im Schneidweg-Rechner ergänzen")
    else:
        neu("Innenkonturen", f"{n_innen} Stück, {_z(m, 'innen'):g} mm", _status(s_k) if n_innen else SICHER,
            "" if not n_innen or s_k == "sicher" else "Ausschnitt oder komplexe Kontur: Form prüfen")
    if gewinde_vorschlag:
        neu("Gewinde-Vorschlag", gewinde_vorschlag, PRUEFEN,
            "Annahme aus dem Kernloch-Durchmesser; gerechnet wird erst nach Eintrag in „Gewinde geprüft“")
    if "anbauteile" in si:
        neu("Anbauteile", m.get("anbauteile") and "vorhanden" or "", _status(si["anbauteile"]),
            "" if si["anbauteile"] == "sicher" else "Anbauteile im Angebot bestätigen")
    if m.get("hinweise"):
        neu("Hinweise der Messung", str(m["hinweise"])[:200], PRUEFEN, "Hinweis der Messung lesen")
    return out


def gesamt(liste):
    """Schlechtester Status der Liste (sicher, wenn leer)."""
    return max((x["status"] for x in liste or ()), key=RANG.get, default=SICHER)


def zaehlen(liste):
    out = {SICHER: 0, PRUEFEN: 0, NICHT: 0}
    for x in liste or ():
        out[x["status"]] += 1
    return out


def kurztext(liste):
    """'3 prüfen, 1 nicht erkannt' bzw. 'alle sicher'."""
    n = zaehlen(liste)
    teile = [f"{n[s]} {s}" for s in (NICHT, PRUEFEN) if n[s]]
    return ", ".join(teile) if teile else "alle sicher"


def html(liste):
    """Zeile für den Prüfdialog: offene Merkmale farbig."""
    farbe = {PRUEFEN: design.GELB_TEXT, NICHT: design.ROT}
    offen = [x for x in liste if x["status"] != SICHER]
    if not offen:
        return f"<span style='color:{design.GRUEN}'>Merkmale: alle sicher erkannt</span>"
    return "Merkmale: " + "; ".join(f"<b style='color:{farbe[x['status']]}'>{x['merkmal']} {x['status']}</b>"
                                    + (f" ({x['grund']})" if x["grund"] else "") for x in offen)


_SUMMEN = {}        # (Pfad, Größe, Änderungszeit) -> Prüfsumme: eine Baugruppe fragt je Körper dieselbe Datei


def dateisumme(pfad):
    """(SHA-256 der Datei als Hex, Größe in Byte) oder None (kein Pfad, Datei fehlt, nicht lesbar). Damit lässt sich
    später sagen, ob die Datei seit dem Einlesen geändert wurde (goCAD-Abgleich 30.11.2026, Paket 3)."""
    if not pfad:
        return None
    import hashlib
    import os
    try:
        st = os.stat(pfad)
        schluessel = (str(pfad), st.st_size, st.st_mtime_ns)
        if schluessel not in _SUMMEN:
            h = hashlib.sha256()
            with open(pfad, "rb") as f:
                for block in iter(lambda: f.read(1 << 20), b""):
                    h.update(block)
            if len(_SUMMEN) > 200:
                _SUMMEN.clear()
            _SUMMEN[schluessel] = h.hexdigest()
        return _SUMMEN[schluessel], st.st_size
    except OSError:
        return None


GLEICH, GEAENDERT, UNBEKANNT = "unverändert", "geändert", "unbekannt"


def datei_stand(p, pfad):
    """Ist die Datei pfad noch die, aus der die Position eingelesen wurde? (Stand, Text): GLEICH, GEAENDERT oder
    UNBEKANNT (Position vor 0.9.591 eingelesen, Datei fehlt). Der Text ist für die Anzeige, "" bei UNBEKANNT."""
    d = lesen((p or {}).get("step_merkmale")) or {}
    alt, neu = d.get("pruefsumme"), dateisumme(pfad)
    if not alt or neu is None:
        return UNBEKANNT, ""
    am = str(d.get("am") or "")[:16]
    if neu[0] == alt:
        return GLEICH, f"Die Datei ist seit dem Einlesen{' am ' + am if am else ''} unverändert."
    return GEAENDERT, (f"Achtung: Die Datei wurde seit dem Einlesen{' am ' + am if am else ''} geändert "
                       "(andere Prüfsumme). Die Position zeigt noch den alten Stand.")


def speicherwert(m, gewinde_vorschlag=None, jetzt=None):
    """JSON für positionen.step_merkmale."""
    from .step import ampel
    jetzt = jetzt or datetime.datetime.now().replace(microsecond=0)
    farbe, gruende = ampel(m)
    d = dict(merkmale=merkmale(m, gewinde_vorschlag), datei=m.get("datei") or "", koerper=m.get("koerper") or "",
             am=str(jetzt), roh={k: m.get(k) for k in ROH if m.get(k) not in (None, "")}, korrekturen=[],
             ampel=farbe, ampel_gruende=list(gruende)[:3])
    summe = dateisumme(m.get("_pfad"))
    if summe:       # Stand der Datei beim Einlesen (datei_stand)
        d["pruefsumme"], d["groesse"] = summe
    try:        # Importengine (20.11.2026): Kategorie, Konfidenz, Merkmale, Kennzahlen – einmal ermittelt, hier gespeichert
        from . import bauteil_analyse
        d["analyse"] = bauteil_analyse.speicherform(m)
    except Exception:       # noqa: BLE001 – Zusatz, darf das Übernehmen nie stören
        from . import protokoll
        protokoll.warnung("Importanalyse nicht gespeichert")
    try:        # Maschinenprogramm (TRUMPF-LST, 24.11.2026): Laser-an-Zeit und Programmwerte für die Kalkulation
        from . import trumpf_programm
        prog = trumpf_programm.programmdaten(m.get("datei"))
        if prog:
            d["programm"] = dict(prog)
    except Exception:       # noqa: BLE001 – Zusatz, darf das Übernehmen nie stören
        from . import protokoll
        protokoll.warnung("Programmdaten nicht gespeichert")
    try:        # Algorithmus 3.0 Q0: Genauigkeitsklasse je Rechengröße (genauigkeit.py), nur Information
        from . import genauigkeit
        if (g := genauigkeit.speicherform(m)):
            d["genauigkeit"] = g
    except Exception:       # noqa: BLE001 – Zusatz, darf das Übernehmen nie stören
        from . import protokoll
        protokoll.warnung("Genauigkeitsklassen nicht gespeichert")
    if m.get("_plausibel"):     # Plausibilität der Messwerte (step_plausibel.py): für Import-KI und Angebots-Check
        d["plausibel"] = list(m["_plausibel"])[:12]
    if m.get("_geprueft"):      # „Passt“ im Prüfdialog (M3): gilt als geprüft, der Angebots-Check zählt es nicht mehr
        d["geprueft"] = dict(am=str(jetzt), wer="Prüfdialog „Passt“")
    if (e := erkennung(m)):     # 25.11.2026: Artikel, Revision, Stückzahl-Quelle und Status der Anfrage-Erkennung
        d["erkennung"] = e
    try:        # A-2026-006 P1: alle Funde je Feld mit Quelle, Fundstelle und Stufe (anfrage_befund, F1: kein Schema)
        from . import anfrage_befund
        if (bf := anfrage_befund.speicherform(m)):
            d["anfrage_befund"] = bf
    except Exception:       # noqa: BLE001 – Zusatz, darf das Übernehmen nie stören
        from . import protokoll
        protokoll.warnung("Anfrage-Befund nicht gespeichert")
    return json.dumps(d, ensure_ascii=False)


def erkennung(m):
    """Verknüpfung der Position mit der Anfrage (Master-Auftrag Outlook-Import 25.11.2026): dict(artikel, revision,
    datei, stueck, stueck_status 'sicher'/'unsicher'/'von Hand'/'nicht erkannt', stueck_quelle, widerspruch, hinweis,
    zeichnung). Leer ohne Erkennung aus Mail/PDF."""
    from . import artikelnr
    t = artikelnr.zerlegen(m.get("datei") or "")
    e = dict(artikel=str(m.get("artikel") or ""), revision=m.get("_revision") or t.revision,
             datei=str(m.get("datei") or ""))
    if "_stueck_formular" in m:
        hand = m.get("_stueck_vorschlag") is not None and m.get("_stueck") != m.get("_stueck_vorschlag")
        e.update(stueck=m.get("_stueck"), stueck_status="von Hand" if hand else
                 ("sicher" if m["_stueck_formular"] else "unsicher"),
                 stueck_quelle=m.get("_stueck_fundstelle") or m.get("_stueck_quelle") or "")
    elif m.get("_stueck_fehlt"):
        e.update(stueck_status="nicht erkannt")
    for k, n in (("_stueck_widerspruch", "widerspruch"), ("_stueck_hinweis", "hinweis"),
                 ("_zeichnung_quelle", "zeichnung")):
        if m.get(k):
            e[n] = str(m[k])[:300]
    if not e["revision"]:
        e.pop("revision")
    return e if len(e) > 2 or e.get("revision") else {}


def gelb_ungeprueft(p):
    """L4 (Patrick 08.11.2026): Position kam gelb aus dem STEP-Import und wurde nicht bestätigt; Ergebnis: Gründe."""
    d = lesen(p.get("step_merkmale"))
    if not d or d.get("geprueft") or d.get("ampel") != "gelb":
        return []
    return d.get("ampel_gruende") or ["gelb"]


def vereinfacht(p):
    """L4: Körper wurde wegen des Zeitlimits nur vereinfacht gemessen (Hüllmaß, Volumen) und nicht bestätigt."""
    d = lesen(p.get("step_merkmale"))
    if not d or d.get("geprueft"):
        return False
    return "vereinfacht gemessen" in str((d.get("roh") or {}).get("hinweise") or "")


def lesen(text):
    if not text:
        return None
    try:
        d = json.loads(text)
    except (TypeError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def korrektur(text, feld, alt, neu, jetzt=None):
    """Korrektur an den gespeicherten Wert anhängen; Ergebnis: neuer Text (unverändert ohne Merkmale)."""
    d = lesen(text)
    if d is None or feld not in GEMESSEN or alt == neu:
        return text
    d.setdefault("korrekturen", []).append(dict(am=str(jetzt or datetime.datetime.now().replace(microsecond=0)),
                                                feld=feld, alt=alt, neu=neu))
    return json.dumps(d, ensure_ascii=False)


def bestaetigen(text, wer="", jetzt=None):
    """Alle Merkmale von Hand geprüft (Angebots-Check zählt sie dann nicht mehr als offen)."""
    d = lesen(text)
    if d is None:
        return text
    d["geprueft"] = dict(am=str(jetzt or datetime.datetime.now().replace(microsecond=0)), wer=wer)
    return json.dumps(d, ensure_ascii=False)


def offen(p):
    """Offene Merkmale einer Position (nicht bestätigt, Status prüfen oder nicht erkannt)."""
    d = lesen(p.get("step_merkmale"))
    if not d or d.get("geprueft"):
        return []
    return [x for x in d.get("merkmale") or () if x.get("status") != SICHER]
