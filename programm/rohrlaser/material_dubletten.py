"""Dubletten im Materialstamm finden und zusammenführen (Materialdatenbank-Ausbauplan 5.1, Update-Plan 24.12.2026
Paket 5). Ohne Qt.

Eine Dublette ist eine zweite Abmessung (oder ein zweiter Werkstoff) mit genau denselben bestimmenden Daten unter
anderer Bezeichnung, z. B. „RR 42,4x2,0“ und „Rundrohr 42.4x2“ nach einem ERP-Import. Gefunden werden nur Formen, deren
Querschnitt durch A, B, Wand und Radius ganz bestimmt ist (Rohre, Flachstahl, Ovale, Vieleck); RP-, U-, L-, C- und
Sonderprofile tragen ihre Form in der Bezeichnung oder in Normdetails und kommen nie als Vorschlag.

Zusammenführen ändert keinen Preis eines bestehenden Angebots:
- Preise, Lieferlängen, Lieferantenpreise und Materialstamm-Zeilen der Dublette werden beim behaltenen Eintrag
  angelegt, wo er noch keine hat (Kopie); hat er schon eine, bleibt seine und die Vorschau nennt den Unterschied,
- die Zeilen der Dublette bleiben, ihr Materialstamm wird inaktiv und die Dublette archiviert (Angebote mit der alten
  Bezeichnung rechnen unverändert weiter, neue Auswahllisten zeigen sie nicht mehr),
- gemerkte ERP-Zuordnungen zeigen künftig auf den behaltenen Eintrag (nächster Import erkennt ihn).
Jeder Lauf steht in der Importhistorie und lässt sich dort zurücknehmen (rueckgaengig)."""
import datetime

from . import csv_import
from . import materialplattform as mp
from . import material_stamm as ms

ART = "Dubletten zusammengeführt"
FELD = {"profile": "profil_id", "werkstoffe": "werkstoff_id"}
TITEL = {"profile": "Abmessung", "werkstoffe": "Werkstoff"}


def _profilformen():
    from . import ovalprofile, vieleckprofile
    return {"Rundrohr", "Quadratrohr", "Rechteckrohr", "Flachstahl", *ovalprofile.FORMEN, vieleckprofile.FORM}


def _zahl(v):
    n = mp._n(v)
    return None if n is None else round(float(n), 3)


def _text(v):
    return " ".join(str(v or "").replace(" ", " ").split()).casefold()


def profil_schluessel(p):
    """Bestimmende Daten einer Abmessung oder None (Form nicht eindeutig über die Maße bestimmt)."""
    form = p.get("form")
    if form not in _profilformen():
        return None
    a, b = _zahl(p.get("a")), _zahl(p.get("b"))
    if form == "Quadratrohr" and b is None:
        b = a
    if form == "Rundrohr":
        b = None
    if a is None or (form != "Flachstahl" and _zahl(p.get("wand")) is None):
        return None
    return (form, a, b, _zahl(p.get("wand")), _zahl(p.get("r_aussen")), _zahl(p.get("wand_max")),
            _zahl(p.get("flaeche_manuell")))


def werkstoff_schluessel(w):
    """Bestimmende Daten eines Werkstoffs oder None (ohne Güte und Werkstoffnummer nie)."""
    if not (w.get("werkstoff") and w.get("werkstoff_nr")):
        return None
    return (_text(w.get("werkstoff")).replace(" ", ""), _text(w.get("werkstoff_nr")), _text(w.get("norm")),
            _text(w.get("rohrart")), _text(w.get("kategorie")), _zahl(w.get("dichte")))


# Felder, die gerechnet werden: weichen sie in einer Gruppe ab, nennt die Vorschau den Unterschied
RECHENFELDER = {"profile": ("endbeschnitt", "greiferrest", "laengenvergleich"),
                "werkstoffe": ("tonnenpreis", "vorschub_faktor", "gas_vorgabe", "laser", "teuerung_art",
                               "teuerung_wert", "co2_faktor")}


def _verweise(db, tabelle, wert):
    """Anzahl Zeilen in Preise, Lieferlängen, Lieferanten, Materialstamm mit diesem Eintrag (für den Vorschlag)."""
    f = FELD[tabelle]
    return sum(1 for t in TABELLEN for z in db.zeilen(t) if z.get(f) == wert)


def finden(db):
    """[dict(tabelle, titel, eintraege=[IDs, Vorschlag zum Behalten zuerst], unterschiede=[Text])]: Gruppen gleicher
    Abmessungen bzw. Werkstoffe (archivierte zählen nicht). Vorschlag: der Eintrag mit den meisten Verweisen, bei
    Gleichstand der kürzere bzw. ältere."""
    out = []
    for tabelle, schl in (("profile", profil_schluessel), ("werkstoffe", werkstoff_schluessel)):
        f = FELD[tabelle]
        gruppen = {}
        for z in db.zeilen(tabelle):
            if z.get(mp.ARCHIV) or not z.get(f):
                continue
            s = schl(z)
            if s is not None:
                gruppen.setdefault(s, []).append(z)
        for zeilen in gruppen.values():
            if len(zeilen) < 2:
                continue
            zeilen.sort(key=lambda z: (-_verweise(db, tabelle, z[f]), len(str(z[f])), z.get("id") or 0))
            unterschiede = []
            for feld in RECHENFELDER[tabelle]:
                werte = {str(z.get(feld)) for z in zeilen if z.get(feld) not in (None, "")}
                if len(werte) > 1 or (werte and any(z.get(feld) in (None, "") for z in zeilen)):
                    werte_text = ", ".join(f"{z[f]} = {z.get(feld) if z.get(feld) not in (None, '') else 'leer'}"
                                           for z in zeilen)
                    unterschiede.append(f"{feld}: {werte_text} (es gilt der Wert des behaltenen)")
            out.append(dict(tabelle=tabelle, titel=TITEL[tabelle], eintraege=[z[f] for z in zeilen],
                            unterschiede=unterschiede))
    return out


# Tabellen mit Verweis und der Schlüssel, unter dem eine Zeile beim behaltenen Eintrag schon „da“ ist
TABELLEN = ("materialstamm", "preise", "lieferlaengen", mp.LIEFERANTEN_TABELLE)
_KONFLIKT = {"materialstamm": ("profil_id", "werkstoff_id", "oberflaeche"),
             "preise": ("profil_id", "werkstoff_id"),
             "lieferlaengen": ("profil_id", "werkstoff_id", "laenge"),
             mp.LIEFERANTEN_TABELLE: ("profil_id", "werkstoff_id", "lieferant", "laenge")}
_OHNE = ("id", "uid", "import_id")


def _schl(t, z):
    return tuple(_text(z.get(f)) if f in ("oberflaeche", "lieferant") else
                 (_zahl(z.get(f)) if f == "laenge" else z.get(f)) for f in _KONFLIKT[t])


def _zahl_text(v):
    n = mp._n(v)
    return "–" if n is None else f"{n:g}".replace(".", ",")


def _kurz(t, z):
    if t == "preise":
        return f"{z.get('werkstoff_id')}: {_zahl_text(z.get('preis'))} {z.get('basis') or ''}".strip()
    if t == "lieferlaengen":
        return f"{z.get('werkstoff_id')}: {z.get('laenge')} mm"
    if t == mp.LIEFERANTEN_TABELLE:
        return f"{z.get('werkstoff_id')}: {z.get('lieferant') or 'Lieferant'} {_zahl_text(z.get('preis'))} " \
               f"{z.get('basis') or ''}".strip()
    return f"{z.get('profil_id')} · {z.get('werkstoff_id')}" + (f" · {z['oberflaeche']}" if z.get("oberflaeche") else "")


def planen(db, tabelle, behalten, weg):
    """Was das Zusammenführen von weg (Liste) in behalten täte, ohne etwas zu ändern: [dict(tabelle, zeile, aktion,
    text)], aktion = "kopieren" (fehlt beim behaltenen), "bleibt" (behaltener hat schon eine Zeile), "inaktiv"
    (Materialstamm der Dublette), "erp" (ERP-Zuordnung zeigt künftig auf behalten), "archivieren"."""
    f = FELD[tabelle]
    weg = [w for w in weg if w and w != behalten]
    alle = {z.get(f) for z in db.zeilen(tabelle)}
    if behalten not in alle or any(w not in alle for w in weg):
        raise ValueError("Unbekannter Eintrag: " + ", ".join(x for x in [behalten, *weg] if x not in alle))
    plan = []
    for t in TABELLEN:
        zeilen = db.zeilen(t)
        da = {_schl(t, z) for z in zeilen if z.get(f) == behalten}
        for z in zeilen:
            if z.get(f) not in weg:
                continue
            neu = dict(z, **{f: behalten})
            s = _schl(t, neu)
            if s in da:
                vorh = next(x for x in zeilen if x.get(f) == behalten and _schl(t, x) == s)
                plan.append(dict(tabelle=t, zeile=z, aktion="bleibt",
                                 text=f"{_kurz(t, z)} – beim behaltenen schon vorhanden ({_kurz(t, vorh)}), dieser "
                                      "bleibt"))
            else:
                da.add(s)
                plan.append(dict(tabelle=t, zeile=z, aktion="kopieren", text=f"{_kurz(t, neu)} übernehmen"))
            if t == ms.STAMM and z.get("aktiv") != "nein":
                plan.append(dict(tabelle=t, zeile=z, aktion="inaktiv", text=f"{_kurz(t, z)} inaktiv setzen"))
    try:
        erp = [dict(r) for r in db.con.execute(f"SELECT * FROM erp_zuordnung WHERE {f} IN "
                                               f"({', '.join('?' * len(weg))})", weg)] if weg else []
    except Exception:           # noqa: BLE001 – ohne ERP-Tabelle: nichts umzuhängen
        erp = []
    for z in erp:
        plan.append(dict(tabelle="erp_zuordnung", zeile=z, aktion="erp",
                         text=f"ERP-Artikel {z.get('artikelnr') or z.get('schluessel')}: künftig {behalten}"))
    for z in db.zeilen(tabelle):
        if z.get(f) in weg:
            plan.append(dict(tabelle=tabelle, zeile=z, aktion="archivieren",
                             text=f"{TITEL[tabelle]} {z[f]} archivieren (bestehende Angebote rechnen unverändert "
                                  "weiter)"))
    return plan


def zusammenfuehren(db, tabelle, behalten, weg, heute=None):
    """weg (Liste) in behalten zusammenführen (planen, dann ausführen) in einem Lauf der Importhistorie. Ergebnis:
    dict(lauf_id, plan, kopiert, bleibt)."""
    f = FELD[tabelle]
    plan = planen(db, tabelle, behalten, weg)
    heute = (heute or datetime.date.today()).isoformat()
    lauf = csv_import.lauf_beginnen(db, ART, datei=f"{behalten} ← {', '.join(w for w in weg if w != behalten)}",
                                    zeilen=len(plan))
    kopiert = 0
    for p in plan:
        t, z = p["tabelle"], p["zeile"]
        if p["aktion"] == "kopieren":
            werte = {k: v for k, v in z.items() if k not in _OHNE}
            werte[f] = behalten
            if t == ms.STAMM:
                werte.update(geaendert=heute, quelle=f"Dublette {z.get(f)} zusammengeführt")
            lauf.neu(t, werte)
            kopiert += 1
        elif p["aktion"] == "inaktiv":
            lauf.aendern(t, z, dict(aktiv="nein", geaendert=heute))
        elif p["aktion"] == "erp":
            with db.con:
                db.con.execute(f"UPDATE erp_zuordnung SET {f}=? WHERE schluessel=?", (behalten, z["schluessel"]))
            lauf.merken("erp_zuordnung", None, "erp", alt={"schluessel": z["schluessel"], f: z.get(f)},
                        neu={f: behalten})
        elif p["aktion"] == "archivieren":
            bem = (str(z.get("bemerkung") or "").strip() + f" (Dublette von {behalten}, zusammengeführt {heute})").strip()
            lauf.aendern(t, z, {mp.ARCHIV: mp.JA, "bemerkung": bem})
    bleibt = sum(1 for p in plan if p["aktion"] == "bleibt")
    csv_import.lauf_abschliessen(db, lauf, neu=kopiert, aktualisiert=len(plan) - kopiert - bleibt,
                                 protokoll=dict(behalten=behalten, weg=list(weg), tabelle=tabelle),
                                 status="zusammengeführt")
    return dict(lauf_id=lauf.id, plan=plan, kopiert=kopiert, bleibt=bleibt)


def rueckgaengig(db, import_id, status="rückgängig gemacht"):
    """Lauf zurücknehmen: ERP-Zuordnungen zurück (nur, wenn sie noch auf den behaltenen zeigen), dann Kopien löschen
    und Archiv/Inaktiv/Bemerkung zurücksetzen (csv_import.rueckgaengig)."""
    n, meldungen = 0, []
    for p in reversed(csv_import.posten_des_laufs(db, import_id)):
        if p["aktion"] != "erp":
            continue
        alt, neu = p["alt"] or {}, p["neu"] or {}
        f = next(k for k in alt if k != "schluessel")
        r = db.con.execute(f"SELECT {f} FROM erp_zuordnung WHERE schluessel=?", (alt["schluessel"],)).fetchone()
        if r is None or r[0] != neu.get(f):
            meldungen.append(f"ERP-Zuordnung {alt['schluessel']} inzwischen geändert, bleibt")
            continue
        with db.con:
            db.con.execute(f"UPDATE erp_zuordnung SET {f}=? WHERE schluessel=?", (alt[f], alt["schluessel"]))
        n += 1
    n2, m2 = csv_import.rueckgaengig(db, import_id, status)
    return n + n2, meldungen + m2


def text(ergebnis):
    """Kurzer Ergebnistext für die Meldung."""
    return (f"{ergebnis['kopiert']} Zeile(n) übernommen, {ergebnis['bleibt']} beim behaltenen schon vorhanden; "
            "rückgängig unter Material › Importhistorie.")

