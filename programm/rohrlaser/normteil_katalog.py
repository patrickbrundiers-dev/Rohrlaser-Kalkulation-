"""Normteilkatalog (A-2026-007 Paket P2a, Konzept Kapitel 4, Schema 110): technische Referenz für Normteile.

Abgrenzung: Zukaufartikel vom Typ Normteil (zukauf.py, normteil.py) bleiben der Einkauf (Preis, Lieferant). Der
Katalog beschreibt die Teile technisch: Familie (Norm, Kategorie, Parameter mit Toleranzen, gleichwertige Familien),
Varianten (Größe mit Parameterwerten, Verweis auf den Zukaufartikel), Aliasse (andere Schreibweisen,
Kundenbezeichnungen), Referenz-STEP und Verlauf. Ein Eintrag ohne Zukaufartikel ist erlaubt.

Regeln:
- Kennungen sind unveränderlich: Familie „NF-000001“, Variante „NV-000001“.
- Jede Änderung erhöht die Version des Datensatzes und schreibt den Verlauf (alt, neu, Kürzel, Zeit, Grund). Der
  Katalogstand ist die Zahl der Verlaufseinträge; er steigt mit jeder Änderung und kommt später in den Schnappschuss
  der Angebotsposition (P2b), damit bestätigte Angebote ihre Maße behalten.
- Maße nur mit Quelle (Konzept Kapitel 7): eine Variante mit Parameterwerten braucht das Feld quelle. Das Programm und
  das Repository enthalten keine Normmaße; der Katalog kommt nur über Eingabe oder Dateiimport (kein Internet).
- Eine Variante ohne alle Pflichtparameter der Familie hat den Status „Maße fehlen“ und zählt beim Abgleich (P2b)
  nicht als Maßtreffer.
- Import (JSON, CSV der Varianten) erst als Vorschau mit Prüfung, dann Übernahme; nichts wird still überschrieben.
Ohne Qt.
"""
import csv
import datetime
import io
import json
import re

from .stammdaten import Feld, Tabelle

FORMAT = "rohrlaser-normteilkatalog"
FORMAT_VERSION = 1
FAMILIE, VARIANTE, ALIAS, REFERENZ, VERLAUF = ("normteil_familie", "normteil_variante", "normteil_alias",
                                               "normteil_referenz", "normteil_verlauf")
AKTIV, MASSE_FEHLEN, VERALTET, ERSETZT, GESPERRT = "aktiv", "Maße fehlen", "veraltet", "ersetzt", "gesperrt"
STATUS = (AKTIV, MASSE_FEHLEN, VERALTET, ERSETZT, GESPERRT)
NORMFAMILIEN = ("DIN", "EN", "ISO", "Werk")
ALIAS_ARTEN = ("Norm-Schreibweise", "Handelsname", "Kundenbezeichnung", "Lieferanten-Nr.")
KATEGORIEN = ("Schraube", "Mutter", "Scheibe", "Stift", "Sicherungsring", "Niet", "Einpressteil", "Lager", "Passfeder",
              "Gewindestange", "Kugel", "Sonstiges")
EINHEITEN = ("mm", "°", "")

FAMILIE_T = Tabelle(
    FAMILIE, "Normteilkatalog: Familien",
    (Feld("kennung", "ID", pflicht=True, breite=90),
     Feld("kategorie", "Kategorie", breite=110),
     Feld("unterkategorie", "Unterkategorie", breite=110),
     Feld("normfamilie", "Normfamilie", breite=60),          # DIN, EN, ISO, Werk
     Feld("normnummer", "Normnummer", breite=80),
     Feld("normteil_nr", "Teil/Blatt", breite=60),
     Feld("ausgabe", "Ausgabe", breite=70),
     Feld("bezeichnung", "Bezeichnung", breite=200),
     Feld("geometrieklasse", "Geometrieklasse", breite=110),
     Feld("parameter_def", "Parameter", breite=200),         # JSON [{name, einheit, toleranz_plus, toleranz_minus, pflicht}]
     Feld("gleichwertig", "Gleichwertig", breite=120),       # JSON [Familien-IDs]
     Feld("status", "Status", breite=70),
     Feld("ersetzt_durch", "Ersetzt durch", breite=90),
     Feld("quelle", "Quelle", breite=140),
     Feld("quelle_nachweis", "Nachweis", breite=140),
     Feld("bearbeiter", "Bearbeiter", breite=60),
     Feld("geaendert", "Geändert", breite=130),
     Feld("version", "Version", "ganz", breite=50)),
    ("kennung",),
    "Normteilkatalog: Familien (normteil_katalog.py, A-2026-007 P2a).")
VARIANTE_T = Tabelle(
    VARIANTE, "Normteilkatalog: Varianten",
    (Feld("kennung", "ID", pflicht=True, breite=90),
     Feld("familie", "Familie", pflicht=True, breite=90),    # Kennung der Familie
     Feld("groesse", "Größe", breite=90),
     Feld("parameter", "Parameterwerte", breite=200),        # JSON {Parametername: Wert}
     Feld("toleranzen", "Toleranzen", breite=140),           # JSON {Parametername: [plus, minus]}, überschreibt Familie
     Feld("werkstoff", "Werkstoff", breite=90),
     Feld("festigkeit", "Festigkeit", breite=70),
     Feld("oberflaeche", "Oberfläche", breite=90),
     Feld("artikel", "Zukaufartikel", breite=90),            # Artikelnummer bzw. ID des Zukaufartikels
     Feld("status", "Status", breite=70),
     Feld("quelle", "Quelle der Maße", breite=140),
     Feld("bearbeiter", "Bearbeiter", breite=60),
     Feld("geaendert", "Geändert", breite=130),
     Feld("version", "Version", "ganz", breite=50)),
    ("kennung",),
    "Normteilkatalog: Varianten mit Maßen (normteil_katalog.py).")
ALIAS_T = Tabelle(
    ALIAS, "Normteilkatalog: Aliasse",
    (Feld("ziel", "Familie/Variante", pflicht=True, breite=90),
     Feld("text", "Schreibweise", pflicht=True, breite=200),
     Feld("art", "Art", breite=110)),
    ("ziel", "text"),
    "Andere Schreibweisen, Handelsnamen, Kundenbezeichnungen (normteil_katalog.py).")
REFERENZ_T = Tabelle(
    REFERENZ, "Normteilkatalog: Referenz-STEP",
    (Feld("variante", "Variante", pflicht=True, breite=90),
     Feld("fingerabdruck", "Fingerabdruck", breite=160),
     Feld("step_sha", "Prüfsumme", breite=110),
     Feld("step_datei", "Datei", breite=200),
     Feld("geprueft_von", "Geprüft von", breite=60),
     Feld("geprueft_am", "Geprüft am", breite=130)),
    (),
    "Referenzmodelle je Variante (normteil_katalog.py).")
VERLAUF_T = Tabelle(
    VERLAUF, "Normteilkatalog: Verlauf",
    (Feld("tabelle", "Tabelle", breite=110),
     Feld("datensatz", "Datensatz", breite=90),
     Feld("alt", "Alt", breite=200),
     Feld("neu", "Neu", breite=200),
     Feld("kuerzel", "Wer", breite=50),
     Feld("zeit", "Zeit", breite=130),
     Feld("grund", "Grund", breite=200)),
    (),
    "Jede Änderung am Normteilkatalog; nur angehängt (normteil_katalog.py).")
TABELLEN = (FAMILIE_T, VARIANTE_T, ALIAS_T, REFERENZ_T, VERLAUF_T)

FAMILIE_FELDER = tuple(f.name for f in FAMILIE_T.felder if f.name not in ("bearbeiter", "geaendert", "version"))
VARIANTE_FELDER = tuple(f.name for f in VARIANTE_T.felder if f.name not in ("bearbeiter", "geaendert", "version"))


class KatalogFehler(ValueError):
    """Eingabe verletzt eine Regel des Katalogs (Meldung für die Oberfläche)."""


# ------------------------------------------------------------------ Hilfen
def _jetzt():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _kuerzel(db):
    try:
        return str(db.einstellung("benutzer_kuerzel") or "")
    except Exception:
        return ""


def _json(text, leer):
    if isinstance(text, (list, dict)):
        return text
    try:
        w = json.loads(text) if text else leer
    except (TypeError, ValueError):
        return leer
    if leer is None:            # beliebiger Typ (Prüfungen melden den falschen Typ selbst)
        return w
    return w if isinstance(w, type(leer)) else leer


def _zahl(w):
    if w in (None, ""):
        return None
    try:
        return float(str(w).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _dump(w):
    return json.dumps(w, ensure_ascii=False, separators=(",", ":"), sort_keys=isinstance(w, dict))


def parameter_def(familie):
    """Parameterdefinition der Familie als Liste von dicts (name, einheit, toleranz_plus, toleranz_minus, pflicht)."""
    out = []
    for p in _json((familie or {}).get("parameter_def"), []):
        if isinstance(p, dict) and str(p.get("name") or "").strip():
            out.append(dict(name=str(p["name"]).strip(), einheit=str(p.get("einheit") or "mm"),
                            toleranz_plus=_zahl(p.get("toleranz_plus")), toleranz_minus=_zahl(p.get("toleranz_minus")),
                            pflicht=bool(p.get("pflicht", True))))
    return out


def parameter(variante):
    return {str(k): _zahl(v) for k, v in _json((variante or {}).get("parameter"), {}).items()}


def toleranzen(familie, variante=None):
    """Toleranz je Parameter: {name: (plus, minus)}; die der Variante überschreibt die der Familie."""
    out = {p["name"]: (p["toleranz_plus"], p["toleranz_minus"]) for p in parameter_def(familie)}
    for k, v in _json((variante or {}).get("toleranzen"), {}).items():
        if isinstance(v, (list, tuple)) and len(v) == 2:
            out[str(k)] = (_zahl(v[0]), _zahl(v[1]))
    return out


def familie_text(f):
    """„ISO 4017 Sechskantschraube“ für Listen."""
    norm = " ".join(x for x in (f.get("normfamilie"), f.get("normnummer")) if x)
    if f.get("normteil_nr"):
        norm += f"-{f['normteil_nr']}"
    return " ".join(x for x in (norm, f.get("bezeichnung")) if x) or str(f.get("kennung") or "")


# ------------------------------------------------------------------ Lesen
def _zeilen(db, tabelle, wo="", werte=()):
    return [dict(r) for r in db.con.execute(f'SELECT * FROM "{tabelle}" {wo}', tuple(werte)).fetchall()]


def familien(db):
    return _zeilen(db, FAMILIE, "ORDER BY kennung")


def familie(db, kennung):
    z = _zeilen(db, FAMILIE, "WHERE kennung=?", (kennung,))
    return z[0] if z else None


def varianten(db, familie_kennung=None):
    if familie_kennung is None:
        return _zeilen(db, VARIANTE, "ORDER BY kennung")
    return _zeilen(db, VARIANTE, "WHERE familie=? ORDER BY kennung", (familie_kennung,))


def variante(db, kennung):
    z = _zeilen(db, VARIANTE, "WHERE kennung=?", (kennung,))
    return z[0] if z else None


def aliasse(db, ziel=None):
    if ziel is None:
        return _zeilen(db, ALIAS, "ORDER BY ziel, text")
    return _zeilen(db, ALIAS, "WHERE ziel=? ORDER BY text", (ziel,))


def verlauf(db, datensatz=None):
    if datensatz is None:
        return _zeilen(db, VERLAUF, "ORDER BY id")
    return _zeilen(db, VERLAUF, "WHERE datensatz=? ORDER BY id", (datensatz,))


def katalogstand(db):
    """Stand des ganzen Katalogs: Zahl der Verlaufseinträge (steigt mit jeder Änderung, 0 = leer)."""
    return int(db.con.execute(f'SELECT COUNT(*) FROM "{VERLAUF}"').fetchone()[0] or 0)


def suchen(db, text="", kategorie=None, status=None, ohne_masse=False):
    """Varianten mit ihrer Familie, gefiltert: [dict(familie=…, variante=…)]; text sucht in Norm, Bezeichnung, Größe,
    Kennung und Aliassen (ohne Groß-/Kleinschreibung)."""
    fam = {f["kennung"]: f for f in familien(db)}
    al = {}
    for a in aliasse(db):
        al.setdefault(a["ziel"], []).append(a["text"])
    t = str(text or "").strip().lower()
    out = []
    for v in varianten(db):
        f = fam.get(v["familie"]) or {}
        if kategorie and f.get("kategorie") != kategorie:
            continue
        if status and v.get("status") != status:
            continue
        if ohne_masse and v.get("status") != MASSE_FEHLEN:
            continue
        if t:
            heu = " ".join(str(x or "") for x in (familie_text(f), v.get("groesse"), v.get("kennung"), f.get("kennung"),
                                                     *al.get(v["kennung"], ()), *al.get(f.get("kennung"), ())))
            if t not in heu.lower():
                continue
        out.append(dict(familie=f, variante=v))
    return out


# ------------------------------------------------------------------ Prüfen
def familie_pruefen(werte):
    """Liste der Fehler (Text) für eine Familie; leer = in Ordnung."""
    f = []
    if not str(werte.get("normnummer") or werte.get("bezeichnung") or "").strip():
        f.append("Normnummer oder Bezeichnung fehlt")
    if werte.get("normfamilie") and werte["normfamilie"] not in NORMFAMILIEN:
        f.append(f"Normfamilie „{werte['normfamilie']}“ unbekannt (erlaubt: {', '.join(NORMFAMILIEN)})")
    if werte.get("status") and werte["status"] not in STATUS:
        f.append(f"Status „{werte['status']}“ unbekannt")
    if werte.get("status") == ERSETZT and not werte.get("ersetzt_durch"):
        f.append("Status „ersetzt“ ohne „ersetzt durch“")
    roh = _json(werte.get("parameter_def"), None)
    if werte.get("parameter_def") not in (None, "", []) and not isinstance(roh, list):
        f.append("Parameter: keine gültige Liste")
    namen = []
    for p in roh or ():
        n = str((p or {}).get("name") or "").strip() if isinstance(p, dict) else ""
        if not n:
            f.append("Parameter ohne Namen")
            continue
        if n in namen:
            f.append(f"Parameter „{n}“ doppelt")
        namen.append(n)
        if str(p.get("einheit") if p.get("einheit") is not None else "mm") not in EINHEITEN:
            f.append(f"Parameter „{n}“: Einheit „{p.get('einheit')}“ unbekannt (erlaubt: mm, °, leer)")
        for k in ("toleranz_plus", "toleranz_minus"):
            w = p.get(k)
            if w not in (None, "") and (_zahl(w) is None or _zahl(w) < 0):
                f.append(f"Parameter „{n}“: {k.replace('_', ' ')} muss eine Zahl ≥ 0 sein")
    return f


def variante_pruefen(werte, fam):
    """Liste der Fehler für eine Variante der Familie fam; leer = in Ordnung."""
    f = []
    if not fam:
        return [f"Familie „{werte.get('familie')}“ fehlt im Katalog"]
    if not str(werte.get("groesse") or "").strip():
        f.append("Größe fehlt")
    if werte.get("status") and werte["status"] not in STATUS:
        f.append(f"Status „{werte['status']}“ unbekannt")
    defs = {p["name"] for p in parameter_def(fam)}
    roh = _json(werte.get("parameter"), None)
    if werte.get("parameter") not in (None, "", {}) and not isinstance(roh, dict):
        f.append("Parameterwerte: kein gültiges Objekt")
    for k, v in (roh or {}).items():
        if k not in defs:
            f.append(f"Parameter „{k}“ gehört nicht zur Familie (erlaubt: {', '.join(sorted(defs)) or 'keine'})")
        elif v not in (None, "") and (_zahl(v) is None or _zahl(v) <= 0):
            f.append(f"Parameter „{k}“: Wert muss eine Zahl > 0 sein")
    if any(v not in (None, "") for v in (roh or {}).values()) and not str(werte.get("quelle") or "").strip():
        f.append("Maße ohne Quelle: bitte Quelle der Maße angeben (Norm mit Ausgabe, Referenz-STEP, Hersteller)")
    for k, v in _json(werte.get("toleranzen"), {}).items():
        if k not in defs:
            f.append(f"Toleranz für „{k}“: Parameter gehört nicht zur Familie")
        elif not (isinstance(v, (list, tuple)) and len(v) == 2 and all(_zahl(x) is not None and _zahl(x) >= 0
                                                                        for x in v)):
            f.append(f"Toleranz für „{k}“: zwei Zahlen ≥ 0 (plus, minus)")
    return f


def masse_vollstaendig(fam, werte):
    """Alle Pflichtparameter der Familie haben einen Wert (und die Familie hat überhaupt Parameter)."""
    defs = parameter_def(fam)
    p = parameter(werte)
    return bool(defs) and all(p.get(d["name"]) is not None for d in defs if d["pflicht"])


# ------------------------------------------------------------------ Schreiben
def _darf(db):
    """Vor jedem Schreiben: Lesemodus und Einzelrecht der Katalogtabellen (zugang_rechte.TABELLEN: stamm.material),
    da der Katalog direkt über db.con schreibt und nicht über eine geschützte Datenbank-Methode."""
    if getattr(db, "nur_lesen", False):
        raise KatalogFehler("Lesemodus: der Normteilkatalog ist gerade nicht änderbar.")
    from . import zugang_rechte
    try:
        zugang_rechte.pruefen(db, "aendern", (VARIANTE,))
    except zugang_rechte.KeinRecht as e:
        raise KatalogFehler(f"Kein Recht, den Normteilkatalog zu ändern: {e}") from e


def _naechste(db, tabelle, praefix):
    zahlen = [int(m.group(1)) for (k,) in db.con.execute(f'SELECT kennung FROM "{tabelle}"').fetchall()
              for m in [re.fullmatch(praefix + r"-(\d+)", str(k or ""))] if m]
    return f"{praefix}-{max(zahlen, default=0) + 1:06d}"


def _verlauf(db, tabelle, kennung, alt, neu, grund):
    db.con.execute(f'INSERT INTO "{VERLAUF}" (tabelle, datensatz, alt, neu, kuerzel, zeit, grund) '
                   "VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (tabelle, kennung, _dump(alt) if alt is not None else "", _dump(neu) if neu is not None else "",
                    _kuerzel(db), _jetzt(), grund or ""))


def _norm_werte(werte, felder):
    out = {}
    for k in felder:
        if k not in werte:
            continue
        v = werte[k]
        if k == "parameter" and v not in (None, ""):     # Zahlen einheitlich (20 = 20,0), leere Werte weg
            p = _json(v, None)
            if isinstance(p, dict):
                v = {str(n): _zahl(w) for n, w in p.items() if _zahl(w) is not None}
        if isinstance(v, (list, dict)):
            v = _dump(v)
        out[k] = "" if v is None else (str(v).strip() if not isinstance(v, (int, float)) else v)
    return out


def _speichern(db, tabelle, praefix, felder, werte, grund):
    werte = _norm_werte(werte, felder)
    kennung = werte.get("kennung") or ""
    alt = None
    if kennung:
        z = _zeilen(db, tabelle, "WHERE kennung=?", (kennung,))
        alt = z[0] if z else None
    if alt is not None:
        neu = {k: werte.get(k, alt.get(k)) for k in felder}
        if all(str(neu[k] or "") == str(alt.get(k) or "") for k in felder):
            return kennung, False        # nichts geändert
        version = int(alt.get("version") or 1) + 1
        setz = dict(neu, bearbeiter=_kuerzel(db), geaendert=_jetzt(), version=version)
        db.con.execute(f'UPDATE "{tabelle}" SET ' + ", ".join(f'"{k}"=?' for k in setz) + " WHERE kennung=?",
                       [*setz.values(), kennung])
        _verlauf(db, tabelle, kennung, {k: alt.get(k) for k in felder}, neu, grund)
        return kennung, True
    kennung = kennung or _naechste(db, tabelle, praefix)
    neu = {k: werte.get(k, "") for k in felder}
    neu["kennung"] = kennung
    setz = dict(neu, bearbeiter=_kuerzel(db), geaendert=_jetzt(), version=1)
    db.con.execute(f'INSERT INTO "{tabelle}" (' + ", ".join(f'"{k}"' for k in setz) + ") VALUES ("
                   + ", ".join("?" * len(setz)) + ")", list(setz.values()))
    _verlauf(db, tabelle, kennung, None, neu, grund or "angelegt")
    return kennung, True


def familie_speichern(db, werte, grund=""):
    """Familie anlegen (ohne kennung bzw. unbekannte) oder ändern. Ergebnis: (Kennung, geändert?). KatalogFehler bei
    Regelverstoß."""
    _darf(db)
    alt = familie(db, werte.get("kennung")) if werte.get("kennung") else None
    pruef = dict(alt or {}, **werte)
    pruef.setdefault("status", AKTIV)
    fehler = familie_pruefen(pruef)
    if pruef.get("ersetzt_durch") and not familie(db, pruef["ersetzt_durch"]):
        fehler.append(f"„ersetzt durch“ {pruef['ersetzt_durch']} fehlt im Katalog")
    if fehler:
        raise KatalogFehler("; ".join(fehler))
    with db.con:
        return _speichern(db, FAMILIE, "NF", FAMILIE_FELDER, dict(werte, status=pruef["status"]), grund)


def variante_speichern(db, werte, grund=""):
    """Variante anlegen oder ändern; der Status „Maße fehlen“/„aktiv“ folgt aus den Pflichtparametern, solange er
    nicht von Hand auf veraltet/ersetzt/gesperrt steht. Ergebnis: (Kennung, geändert?)."""
    _darf(db)
    alt = variante(db, werte.get("kennung")) if werte.get("kennung") else None
    pruef = dict(alt or {}, **werte)
    fam = familie(db, pruef.get("familie"))
    fehler = variante_pruefen(pruef, fam)
    if alt and pruef.get("familie") != alt.get("familie"):
        fehler.append("Die Familie einer Variante lässt sich nicht ändern (neue Variante anlegen)")
    if fehler:
        raise KatalogFehler("; ".join(fehler))
    status = pruef.get("status") or ""
    if status in ("", AKTIV, MASSE_FEHLEN):
        status = AKTIV if masse_vollstaendig(fam, pruef) else MASSE_FEHLEN
    with db.con:
        return _speichern(db, VARIANTE, "NV", VARIANTE_FELDER, dict(werte, status=status), grund)


def status_setzen(db, kennung, status, ersetzt_durch=None, grund=""):
    """Status einer Familie (NF-…) oder Variante (NV-…) setzen; ersetzt verlangt ersetzt_durch (nur Familie)."""
    if status not in STATUS:
        raise KatalogFehler(f"Status „{status}“ unbekannt")
    if str(kennung).startswith("NF-"):
        return familie_speichern(db, dict(kennung=kennung, status=status, ersetzt_durch=ersetzt_durch or ""),
                                 grund)
    if status == ERSETZT:
        raise KatalogFehler("„ersetzt“ gilt nur für Familien; eine Variante wird veraltet oder gesperrt")
    return variante_speichern(db, dict(kennung=kennung, status=status), grund)


def alias_setzen(db, ziel, text, art=ALIAS_ARTEN[0], grund=""):
    """Alias zu einer Familie oder Variante anlegen; True, wenn neu."""
    _darf(db)
    text = str(text or "").strip()
    if not text:
        raise KatalogFehler("Alias ohne Text")
    if art not in ALIAS_ARTEN:
        raise KatalogFehler(f"Alias-Art „{art}“ unbekannt")
    if not (familie(db, ziel) or variante(db, ziel)):
        raise KatalogFehler(f"{ziel} fehlt im Katalog")
    if db.con.execute(f'SELECT 1 FROM "{ALIAS}" WHERE ziel=? AND text=?', (ziel, text)).fetchone():
        return False
    with db.con:
        db.con.execute(f'INSERT INTO "{ALIAS}" (ziel, text, art) VALUES (?, ?, ?)', (ziel, text, art))
        _verlauf(db, ALIAS, ziel, None, dict(text=text, art=art), grund or "Alias angelegt")
    return True


def alias_loeschen(db, ziel, text, grund=""):
    _darf(db)
    with db.con:
        n = db.con.execute(f'DELETE FROM "{ALIAS}" WHERE ziel=? AND text=?', (ziel, text)).rowcount
        if n:
            _verlauf(db, ALIAS, ziel, dict(text=text), None, grund or "Alias gelöscht")
    return bool(n)


# ------------------------------------------------------------------ Dubletten, Übernahme aus Zukaufartikeln
def _norm_schluessel(f):
    from . import normteil
    return normteil.norm_kennung(f"{f.get('normfamilie') or ''} {f.get('normnummer') or ''}".strip()) or \
        str(f.get("normnummer") or "").strip()


def dubletten(db):
    """Gruppen gleicher Einträge: Familien mit gleicher (gleichwertiger) Norm und Teil, Varianten derselben bzw.
    gleichwertigen Familie mit gleicher Größe, Werkstoff, Festigkeit und Oberfläche. [dict(art, kennungen, grund)]."""
    fams = [f for f in familien(db) if f.get("status") != GESPERRT]
    out, je = [], {}
    for f in fams:
        je.setdefault((_norm_schluessel(f), str(f.get("normteil_nr") or "")), []).append(f["kennung"])
    for (norm, teil), ks in je.items():
        if norm and len(ks) > 1:
            out.append(dict(art="Familie", kennungen=ks, grund=f"gleiche Norm {norm}" + (f"-{teil}" if teil else "")))
    gruppe = {}
    for (norm, teil), ks in je.items():
        for k in ks:
            gruppe[k] = (norm, teil) if norm else (k, "")
    jev = {}
    for v in varianten(db):
        if v.get("status") == GESPERRT:
            continue
        schl = (gruppe.get(v["familie"], (v["familie"], "")), str(v.get("groesse") or "").replace(" ", "").upper(),
                str(v.get("werkstoff") or ""), str(v.get("festigkeit") or ""), str(v.get("oberflaeche") or ""))
        jev.setdefault(schl, []).append(v["kennung"])
    for schl, ks in jev.items():
        if len(ks) > 1:
            out.append(dict(art="Variante", kennungen=ks, grund=f"gleiche Größe {schl[1]} in gleicher Norm"))
    return out


def aus_zukaufartikeln(db):
    """Vorschläge aus den Zukaufartikeln vom Typ Normteil (Konzept 4.2, Migration): Familie aus der Norm, Variante aus
    Größe und Länge, ohne Maße (Status „Maße fehlen“), mit Verweis auf den Artikel. Schreibt nichts. Ergebnis:
    [dict(familie=Werte, variante=Werte, artikel=Bezeichnung, vorhanden=Kennung oder '')]."""
    from . import normteil
    try:
        artikel = [dict(r) for r in db.con.execute("SELECT * FROM zukauf_artikel").fetchall()]
    except Exception:
        return []
    fam_je = {(_norm_schluessel(f), str(f.get("normteil_nr") or "")): f for f in familien(db)}
    var_je = {(v["familie"], str(v.get("groesse") or "").replace(" ", "").upper()): v for v in varianten(db)}
    out = []
    for a in artikel:
        if a.get("artikeltyp") != "Normteil" and str(a.get("kategorie") or "") != "Normteile":
            continue
        if a.get("status") == "archiviert":
            continue
        m = normteil.von_artikel(a)
        if not m.get("norm") or not m.get("groesse"):
            continue
        nf, nr = (m["norm"].split(" ", 1) + [""])[:2]
        fw = dict(normfamilie=nf.upper() if nf.upper() in NORMFAMILIEN else "", normnummer=nr.strip(),
                  bezeichnung="", status=AKTIV, quelle="Zukaufartikel", quelle_nachweis=a.get("artikelnr") or "")
        groesse = str(m["groesse"]) + (f"x{m['laenge']:g}" if m.get("laenge") else "")
        f = fam_je.get((_norm_schluessel(fw), ""))
        vorhanden = ""
        if f is not None:
            v = var_je.get((f["kennung"], groesse.replace(" ", "").upper()))
            vorhanden = v["kennung"] if v else ""
        vw = dict(groesse=groesse, festigkeit=m.get("festigkeit") or "", oberflaeche=m.get("norm_oberflaeche") or "",
                  artikel=str(a.get("artikelnr") or a.get("id") or ""), status=MASSE_FEHLEN)
        out.append(dict(familie=fw, familie_vorhanden=f["kennung"] if f else "", variante=vw, artikel=a.get("bezeichnung") or "",
                        vorhanden=vorhanden))
    return out


def zukaufartikel_uebernehmen(db, vorschlaege, grund="aus Zukaufartikeln übernommen"):
    """Vorschläge aus aus_zukaufartikeln übernehmen (nur die noch nicht vorhandenen). Ergebnis: (Familien neu,
    Varianten neu)."""
    nf = nv = 0
    for s in vorschlaege:
        if s.get("vorhanden"):
            continue
        fk = s.get("familie_vorhanden")
        if not fk:
            schl = _norm_schluessel(s["familie"])
            fk = next((f["kennung"] for f in familien(db) if _norm_schluessel(f) == schl
                       and not f.get("normteil_nr")), "")
        if not fk:
            fk, _ = familie_speichern(db, s["familie"], grund)
            nf += 1
        groesse = str(s["variante"]["groesse"]).replace(" ", "").upper()
        if any(str(v.get("groesse") or "").replace(" ", "").upper() == groesse for v in varianten(db, fk)):
            continue
        variante_speichern(db, dict(s["variante"], familie=fk), grund)
        nv += 1
    return nf, nv


# ------------------------------------------------------------------ Import/Export
def export_daten(db):
    """Ganzer Katalog als dict (Format FORMAT, Version, Stand, Familien, Varianten, Aliasse)."""
    def ohne_id(z):
        return {k: v for k, v in z.items() if k != "id"}
    return dict(format=FORMAT, version=FORMAT_VERSION, stand=katalogstand(db), exportiert=_jetzt(),
                familien=[ohne_id(f) for f in familien(db)], varianten=[ohne_id(v) for v in varianten(db)],
                aliasse=[ohne_id(a) for a in aliasse(db)])


def export_json(db, pfad):
    from pathlib import Path
    Path(pfad).write_text(json.dumps(export_daten(db), ensure_ascii=False, indent=1), encoding="utf-8")
    return pfad


CSV_SPALTEN = ("familie", "kennung", "groesse", "werkstoff", "festigkeit", "oberflaeche", "artikel", "status", "quelle")


def export_csv(db):
    """Varianten als CSV-Text (Semikolon, UTF-8): feste Spalten, danach je Parameter der Familien eine Spalte."""
    vs = varianten(db)
    namen = sorted({p["name"] for f in familien(db) for p in parameter_def(f)})
    puffer = io.StringIO()
    w = csv.writer(puffer, delimiter=";", lineterminator="\n")
    w.writerow(list(CSV_SPALTEN) + [f"p:{n}" for n in namen])
    for v in vs:
        p = parameter(v)
        w.writerow([v.get(k) or "" for k in CSV_SPALTEN]
                   + ["" if p.get(n) is None else f"{p[n]:g}".replace(".", ",") for n in namen])
    return puffer.getvalue()


def lesen_csv(text):
    """CSV-Text (wie export_csv) -> dict wie export_daten mit Varianten (Familien müssen im Katalog stehen)."""
    zeilen = list(csv.DictReader(io.StringIO(str(text or "").lstrip("﻿")), delimiter=";"))
    vs = []
    for z in zeilen:
        v = {k: (z.get(k) or "").strip() for k in CSV_SPALTEN if k in z}
        p = {k[2:]: _zahl(w) for k, w in z.items() if k and k.startswith("p:") and str(w or "").strip()}
        if p:
            v["parameter"] = p
        vs.append(v)
    return dict(format=FORMAT, version=FORMAT_VERSION, familien=[], varianten=vs, aliasse=[])


def import_vorschau(db, daten):
    """Prüfung ohne Schreiben: [dict(art (Familie/Variante/Alias), kennung, aktion (neu/ändern/gleich/Fehler),
    werte, fehler, unterschiede)]. Doppelte Kennungen in der Datei sind Fehler."""
    if not isinstance(daten, dict) or daten.get("format") != FORMAT:
        raise KatalogFehler("Keine Datei des Normteilkatalogs (Format fehlt)")
    if int(daten.get("version") or 0) > FORMAT_VERSION:
        raise KatalogFehler("Datei aus einer neueren Programmversion")
    out = []
    gesehen = set()
    neue_familien = {}
    for f in daten.get("familien") or ():
        k = str(f.get("kennung") or "")
        fehler = familie_pruefen(dict(f, status=f.get("status") or AKTIV))
        if k and k in gesehen:
            fehler.append(f"Kennung {k} doppelt in der Datei")
        gesehen.add(k)
        alt = familie(db, k) if k else None
        neue_familien[k] = dict(alt or {}, **f)
        out.append(_vorschau_zeile("Familie", k, f, alt, FAMILIE_FELDER, fehler))
    for v in daten.get("varianten") or ():
        k = str(v.get("kennung") or "")
        alt = variante(db, k) if k else None
        fam = neue_familien.get(str(v.get("familie") or "")) or familie(db, v.get("familie"))
        fehler = variante_pruefen(dict(alt or {}, **v), fam)
        if k and k in gesehen:
            fehler.append(f"Kennung {k} doppelt in der Datei")
        if alt and v.get("familie") and v["familie"] != alt.get("familie"):
            fehler.append("Familie der Variante weicht vom Katalog ab")
        gesehen.add(k)
        out.append(_vorschau_zeile("Variante", k, v, alt, VARIANTE_FELDER, fehler))
    for a in daten.get("aliasse") or ():
        ziel, text = str(a.get("ziel") or ""), str(a.get("text") or "").strip()
        fehler = [] if text else ["Alias ohne Text"]
        if ziel not in neue_familien and not (familie(db, ziel) or variante(db, ziel)) and \
                ziel not in {str(v.get("kennung")) for v in daten.get("varianten") or ()}:
            fehler.append(f"Ziel {ziel} fehlt")
        da = bool(db.con.execute(f'SELECT 1 FROM "{ALIAS}" WHERE ziel=? AND text=?', (ziel, text)).fetchone())
        out.append(dict(art="Alias", kennung=ziel, aktion="Fehler" if fehler else "gleich" if da else "neu", werte=a,
                        fehler=fehler, unterschiede=[]))
    return out


def _vorschau_zeile(art, k, werte, alt, felder, fehler):
    if fehler:
        return dict(art=art, kennung=k, aktion="Fehler", werte=werte, fehler=fehler, unterschiede=[])
    if alt is None:
        return dict(art=art, kennung=k, aktion="neu", werte=werte, fehler=[], unterschiede=[])
    norm = _norm_werte(werte, felder)
    unt = [(f, alt.get(f), norm[f]) for f in felder if f in norm and str(norm[f] or "") != str(alt.get(f) or "")]
    return dict(art=art, kennung=k, aktion="ändern" if unt else "gleich", werte=werte, fehler=[], unterschiede=unt)


def import_anwenden(db, vorschau, grund="Import"):
    """Zeilen der Vorschau ohne Fehler übernehmen (neu/ändern). Ergebnis: dict(neu, geaendert, fehler)."""
    n = dict(neu=0, geaendert=0, fehler=0)
    for art in ("Familie", "Variante", "Alias"):     # Familien zuerst (Varianten verweisen darauf)
        for z in vorschau:
            if z["art"] != art:
                continue
            if z["aktion"] == "Fehler":
                n["fehler"] += 1
                continue
            if z["aktion"] == "gleich":
                continue
            if art == "Familie":
                familie_speichern(db, z["werte"], grund)
            elif art == "Variante":
                variante_speichern(db, z["werte"], grund)
            else:
                alias_setzen(db, z["kennung"], z["werte"].get("text"), z["werte"].get("art") or ALIAS_ARTEN[0], grund)
            n["neu" if z["aktion"] == "neu" else "geaendert"] += 1
    return n
