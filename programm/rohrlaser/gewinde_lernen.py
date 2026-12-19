"""Gewinde je Kunde lernen (Gewindeerkennung G5, Plan „Gewindeerkennung deutlich verbessern“, Patrick 18.12.2026,
Freigabe „Alle Empfehlungen“, F3a: nur für denselben Kunden).

Jede Bestätigung oder Ablehnung einer Gewindezeile in „Bohrungen prüfen“ merkt sich Kunde, Bohrungs-Ø, Gewinde und
Entscheidung in der Tabelle 'gelernt' der Lernzentrale (lernen.py, Art ART, Schlüssel „Ø|Gewinde“, je Angebot einmal
gezählt; über den gemeinsamen Ordner geteilt, einzeln vergessen). Kein neues Schema.

Beim nächsten Import desselben Kunden (angebot_automatik.nach_import) bekommt eine offene Zeile mit demselben Ø und
Gewinde den Grund („bei diesem Kunden zuletzt abgelehnt“); war das Gewinde zuletzt bestätigt und schlägt der Import für
den Ø nichts mehr vor (z. B. Ø 6,6 nach G1), kommt eine offene Zeile mit dem Gewinde dazu. Schon nach einer
Entscheidung, weil es nur ein Hinweis ist: NIE automatisch bestätigt oder abgelehnt; zuletzt abgelehnte Zeilen lässt
„Alle bestätigen“ aus (bohrbild.doppelt). Preise und Rechnung ändern sich erst beim Bestätigen von Hand. Ohne Qt."""
from . import bohrbild, lernen

ART = "gewinde_bohrung"
TITEL = "Gewinde je Bohrung (Hinweis)"


def schluessel(d, g):
    return f"{float(d):g}|{g}"


def _titel(d, g):
    return f"Ø{bohrbild.dez(d)} als {g}"


def _zeilen_mit_gewinde(liste):
    return [z for z in liste or () if z.get("art") == "Bohrung" and z.get("gewinde") and z.get("d")]


def merken(db, kundennr, angebot_id, alt, neu):
    """Entscheidungen aus „Bohrungen prüfen“ zählen: Zeilen (Bohrung mit Gewinde) der neuen Liste, deren Status sich
    gegenüber der alten Liste geändert hat (bestätigt = ja, abgelehnt = nein). Ergebnis: Anzahl gezählter Zeilen.
    Scheitert nie laut (lernen.entscheiden)."""
    if not kundennr:
        return 0
    vorher = {(round(float(z["d"]), 2), z["gewinde"]): z.get("status") for z in _zeilen_mit_gewinde(alt)}
    n = 0
    for z in _zeilen_mit_gewinde(neu):
        st = z.get("status")
        if st not in (bohrbild.BESTAETIGT, bohrbild.ABGELEHNT):
            continue
        if vorher.get((round(float(z["d"]), 2), z["gewinde"])) == st:
            continue            # schon so gespeichert (nur Fenster wieder geöffnet)
        lernen.entscheiden(db, ART, kundennr, schluessel(z["d"], z["gewinde"]), st == bohrbild.BESTAETIGT,
                           angebot_id, _titel(z["d"], z["gewinde"]))
        n += 1
    return n


def stand(db, kundennr):
    """Letzte Entscheidung je Schlüssel für den Kunden: {Schlüssel: (JA/NEIN, Anzahl gleicher Entscheidungen)};
    gesperrte Einträge und Funktion „Lernen“ aus: nichts."""
    from . import funktionen
    if not kundennr or not funktionen.an(funktionen.LERNEN, db):
        return {}
    try:
        zeilen = db.con.execute("SELECT * FROM gelernt WHERE art=? AND kundennr=?", (ART, str(kundennr))).fetchall()
    except Exception:
        return {}
    out = {}
    for r in zeilen:
        r = dict(r)
        if r.get("status") == lernen.AUS or r.get("wert") not in (lernen.JA, lernen.NEIN):
            continue
        out[r["schluessel"]] = (r["wert"], max(1, len(lernen._liste(r.get("angebote")))))
    return out


def text(wert, n, d, g):
    mal = f", {n}×" if n > 1 else ""
    if wert == lernen.NEIN:
        return (f"Bei diesem Kunden zuletzt abgelehnt (Ø{bohrbild.dez(d)} nicht als {g}{mal}): Gewinde nur "
                "bestätigen, wenn es sicher ist")
    return f"Bei diesem Kunden zuletzt als {g} bestätigt (Ø{bohrbild.dez(d)}{mal})"


def anwenden(liste, gelernt, bohrungen=()):
    """Bohrbild-Zeilen (Liste, wird geändert) mit dem Gelernten {Schlüssel: (Wert, n)} ergänzen: offene Zeilen mit
    Gewinde bekommen gelernt (Text) und gelernt_wert; für Bohrungen [(Ø, Anzahl)] ohne Gewindezeile, deren Gewinde
    zuletzt bestätigt war, kommt eine offene Zeile dazu. Ergebnis: Anzahl geänderter oder neuer Zeilen."""
    if not gelernt:
        return 0
    n = 0
    for z in _zeilen_mit_gewinde(liste):
        e = gelernt.get(schluessel(z["d"], z["gewinde"]))
        if e is None or z.get("status", bohrbild.OFFEN) != bohrbild.OFFEN or z.get("gelernt"):
            continue
        z["gelernt"], z["gelernt_wert"] = text(e[0], e[1], z["d"], z["gewinde"]), e[0]
        n += 1
    da = {round(float(z["d"]), 2) for z in liste if z.get("art") == "Bohrung" and z.get("d")}
    for d, anzahl in bohrungen or ():
        d = round(float(d), 2)
        if d in da:
            continue
        ja = sorted((k.split("|", 1)[1], e) for k, e in gelernt.items()
                    if e[0] == lernen.JA and k.split("|", 1)[0] == f"{d:g}")
        if not ja:
            continue
        g, e = ja[0]
        liste.append(dict(art="Bohrung", d=d, anzahl=int(anzahl), gewinde=g, status=bohrbild.OFFEN,
                          gelernt=text(e[0], e[1], d, g), gelernt_wert=e[0]))
        da.add(d)
        n += 1
    return n
