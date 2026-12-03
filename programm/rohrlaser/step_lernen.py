"""Lernen v2 beim STEP-Import (A-2026-007 P4, Befunde B07/B08; Patrick 03.12.2026, Freigabe E4).

Was im Prüfdialog von Hand entschieden wurde (Art eines Teils; Zukauf- oder Fertigungsteil), merkt sich das Programm
in der Tabelle `gelernt` (lernen.py) **je Kunde**, mit Kürzel, Datum, Häufigkeit und Zähler „angewendet“. Für alle
Kunden gilt es erst, wenn es in der Lernzentrale freigegeben ist (Zeile mit Kunde „*“). Schlüssel ist der
Fingerabdruck v2 der Messung (step.lern_kennung: lage- und drehunabhängig, unterscheidet Bohrungslage und
Spiegelteile); Teile aus Messungen vor 1.32 lernen mit dem alten Schlüssel.

Altbestand: die globalen Einstellungen step_art_gelernt / step_zukauf_gelernt (bis 0.9.632) werden weiter gelesen
(Hinweis „alt, alle Kunden“), aber nicht mehr beschrieben; eine neue Entscheidung zum selben Teil geht in die Tabelle
und gilt dann vor dem Altbestand. Nichts wird still gelöscht (Vergessen in der Lernzentrale).

Kein neues Schema: Spalten der Tabelle `gelernt` wie bei den Zusatzarbeiten; wert = Art bzw. „Zukaufteil|Kategorie“ /
„Fertigungsteil|“, ja = so oft so entschieden, angebote = die Angebote dazu.
"""
import json

from . import lernen, protokoll

KLASSE = "step_klasse"          # Art eines Teils (Gruppe: Rohr/Profil, Blech, Dreh-/Frästeil)
ZUKAUF = "step_zukauf"          # Zukauf- oder Fertigungsteil (Name + Fingerabdruck)
ALLE = "*"                      # Kunde „*“ = für alle Kunden freigegeben (Lernzentrale)
ARTEN = {KLASSE: "STEP: Teileart", ZUKAUF: "STEP: Zukaufteil/Fertigungsteil"}
QUELLE_KUNDE, QUELLE_ALLE, QUELLE_ALT = "Kunde {nr}", "alle Kunden, freigegeben", "alt, alle Kunden"


def _kunde(kundennr):
    return str(kundennr or "").strip()


def _zeilen(db, art, kundennr):
    """Zeilen der Tabelle für den Kunden und die freigegebenen (Kunde „*“), ohne gesperrte."""
    try:
        r = db.con.execute("SELECT * FROM gelernt WHERE art=? AND COALESCE(kundennr, '') IN (?, ?) "
                           "AND COALESCE(status, '')<>?", (art, _kunde(kundennr), ALLE, lernen.AUS)).fetchall()
    except Exception:       # noqa: BLE001 – ohne Tabelle (alte Datei): nichts gelernt
        return []
    return [dict(z) for z in r]


def _an(db):
    from . import funktionen
    try:
        return funktionen.an(funktionen.LERNEN, db)
    except Exception:       # noqa: BLE001
        return True


def _quelle(z):
    return QUELLE_ALLE if z.get("kundennr") == ALLE else QUELLE_KUNDE.format(nr=z.get("kundennr") or "ohne")


def _datum(z):
    return lernen._datum(z.get("geaendert"))


def arten_wirksam(db, kundennr, alt=None):
    """Gelernte Arten {Schlüssel: [Gruppe, Datum, Quelle, Häufigkeit]} für step.arten_gelernt_anwenden: zuerst die des
    Kunden, dann die freigegebenen, dann der Altbestand (alt = Einstellung step_art_gelernt; Schlüssel v1)."""
    out = {}
    if not _an(db):
        return out
    for k, v in (alt or {}).items():
        from .step import _gelernt_wert
        g, am = _gelernt_wert(v)
        if g:
            out[k] = [g, am, QUELLE_ALT, 0]
    for z in sorted(_zeilen(db, KLASSE, kundennr), key=lambda z: z.get("kundennr") != ALLE):  # Kunde zuletzt: gilt
        if z.get("wert"):
            out[z["schluessel"]] = [z["wert"], _datum(z), _quelle(z), z.get("ja") or 0]
    return out


def zukauf_wirksam(db, kundennr, alt=None):
    """Gelernte Zukauf-/Fertigungsteil-Entscheidungen {Schlüssel: [Entscheidung, Kategorie, Datum, Quelle]} für
    zukaufteile.gelernt_anwenden; Reihenfolge wie arten_wirksam."""
    out = {}
    if not _an(db):
        return out
    for k, v in (alt or {}).items():
        if isinstance(v, (list, tuple)) and v and v[0]:
            out[k] = [v[0], v[1] if len(v) > 1 else "", v[2] if len(v) > 2 else "", QUELLE_ALT]
    for z in sorted(_zeilen(db, ZUKAUF, kundennr), key=lambda z: z.get("kundennr") != ALLE):
        e, _, kat = str(z.get("wert") or "").partition("|")
        if e:
            out[z["schluessel"]] = [e, kat, _datum(z), _quelle(z)]
    return out


def _merken(db, art, kundennr, schluessel, wert, titel, angebot_id):
    z = lernen._zeile(db, art, kundennr, schluessel)
    if z and z.get("status") == lernen.AUS:
        return False
    gleich = z is not None and z.get("wert") == wert
    angebote = lernen._liste(z.get("angebote")) if gleich else []
    if angebot_id is not None and angebot_id not in angebote:
        angebote = (angebote + [angebot_id])[-20:]
    werte = dict(art=art, kundennr=kundennr, schluessel=schluessel, titel=titel or (z or {}).get("titel") or schluessel,
                 wert=wert,
                 angebote=json.dumps(angebote), ja=((z or {}).get("ja") or 0) + 1 if gleich else 1,
                 nein=(z or {}).get("nein") or 0, kuerzel=lernen._kuerzel(db), geaendert=lernen._jetzt())
    if not gleich:
        werte.update(angewendet=0, zurueck=0)
    if z is None:
        db.con.execute(f"INSERT INTO gelernt ({', '.join(werte)}) VALUES ({', '.join('?' * len(werte))})",
                       list(werte.values()))
    else:
        db.con.execute("UPDATE gelernt SET " + ", ".join(f'"{k}"=?' for k in werte) + " WHERE id=?",
                       [*werte.values(), z["id"]])
    return True


def merken(db, kundennr, arten=None, zukauf=None, titel=None, angebot_id=None):
    """Entscheidungen von Hand für diesen Kunden merken. arten = {Schlüssel: Gruppe} (Prüfdialog art_merken),
    zukauf = {Schlüssel: (Entscheidung, Kategorie)} (zukaufteile.entscheidungen), titel = {Schlüssel: Bauteilname}.
    Ohne Kunde gilt es für Angebote ohne Kunde. Scheitert nie laut (Lernen darf keine Bedienung verhindern).
    Ergebnis: Anzahl gemerkter Einträge."""
    if getattr(db, "nur_lesen", None) or not _an(db):
        return 0
    k, n = _kunde(kundennr), 0
    try:
        with db.con:
            for s, g in (arten or {}).items():
                if s and g:
                    n += _merken(db, KLASSE, k, s, str(g), (titel or {}).get(s), angebot_id)
            for s, (e, kat) in (zukauf or {}).items():
                if s and e:
                    n += _merken(db, ZUKAUF, k, s, f"{e}|{kat or ''}", (titel or {}).get(s.split("#", 1)[0]),
                                 angebot_id)
    except Exception as ex:     # noqa: BLE001
        protokoll.warnung(f"Lernen STEP: nicht gespeichert ({type(ex).__name__}: {ex})")
    return n


def titel(messwerte):
    """{Lernschlüssel: Bauteilname} der Teile (Titel in der Lernzentrale)."""
    from .step import lern_kennung
    out = {}
    for m in messwerte:
        s = lern_kennung(m)
        if s and s not in out:
            out[s] = str(m.get("bauteil") or m.get("artikel") or m.get("datei") or "")
    return out


def angewendet(db, kundennr, messwerte):
    """Zähler „angewendet“ der Tabelle für die Teile, die der Import selbst umgestellt hat (Lernzentrale: wie oft
    gelernt Angewendetes wirkte)."""
    from .step import lern_kennung
    from .zukaufteile import lern_schluessel
    k = _kunde(kundennr)
    arten = [lern_kennung(m) for m in messwerte if m.get("_art_gelernt")]
    zk = [lern_schluessel(m) for m in messwerte if m.get("_zukauf_gelernt_am") is not None]
    for art, liste in ((KLASSE, arten), (ZUKAUF, zk)):
        if liste:
            lernen.angewendet(db, art, k, [s for s in liste if s])
            lernen.angewendet(db, art, ALLE, [s for s in liste if s])


def freigeben(db, eintrag):
    """Lernzentrale: einen gelernten STEP-Eintrag eines Kunden für alle Kunden freigeben (E4). Ergebnis: Text."""
    from .datenbank import Lesemodus
    if db.nur_lesen:
        raise Lesemodus(f"Lesemodus – {db.nur_lesen}.")
    if eintrag.get("quelle") != lernen.TABELLE or eintrag.get("art") not in ARTEN:
        raise ValueError("Für alle Kunden freigeben geht nur für gelernte STEP-Entscheidungen.")
    z = db.con.execute("SELECT * FROM gelernt WHERE id=?", (eintrag["schluessel"],)).fetchone()
    if z is None:
        raise ValueError("Eintrag nicht mehr vorhanden.")
    z = dict(z)
    if z.get("kundennr") == ALLE:
        return f"Gilt schon für alle Kunden: {eintrag['was']}"
    with db.con:
        _merken(db, z["art"], ALLE, z["schluessel"], z["wert"], z.get("titel"), None)
    protokoll.info(f"Lernen STEP: für alle Kunden freigegeben: {z.get('titel')} = {z.get('wert')}")
    return f"Für alle Kunden freigegeben: {eintrag['was']}"
