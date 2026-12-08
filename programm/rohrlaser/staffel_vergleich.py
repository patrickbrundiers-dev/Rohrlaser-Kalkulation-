"""Vergleich der Staffelstufen (C-2026-005 P6-E, Auftrag Teil 10): je Stufe eine Spalte, je Kennzahl eine Zeile,
Unterschiede zur gewählten Bezugsstufe in € und %.

Grundsätze:
- Nur gespeicherte Ergebnisse: die Werte kommen aus den bepreisten Staffelzeilen (staffeln.rechnen_alle mit
  ohne_lauf=True, d. h. der Preisschicht auf die gespeicherten Mengenläufe) und aus dem Kopf der Stufe. Hier wird
  nichts neu gerechnet, nur summiert und verglichen.
- Nie geschätzt: Hat eine Mengenzeile der Stufe keinen Preis (Fehler, veraltet, nicht gerechnet), zeigt die Stufe bei
  allen Beträgen „–“ mit dem Grund; es gibt keinen Ersatzwert.
- Beträge einer Stufe = Summe ihrer Mengenzeilen (jede Stufe ist ein eigener Auftrag). Marge = Gewinn ÷ Warenwert
  (Selbstkosten + Gewinn) über alle Zeilen, wie staffeln.preis je Zeile.

Ohne Qt und ohne Datenbank (testbar, darf im Hintergrund laufen).
"""
from . import angebot as angebot_kopf
from . import staffeln

EURO, PROZENT, TEXT, MENGE = "euro", "prozent", "text", "menge"
STRICH = "–"

# (Schlüssel, Titel, Art, Erklärung) der Betragszeilen je Stufe; Schlüssel aus staffeln.uebersicht bzw. abgeleitet
BETRAEGE = (
    ("netto", "Gesamt netto [€]", EURO, "Summe der Mengenzeilen der Stufe (Gesamtpreis netto)"),
    ("herstell", "Selbstkosten [€]", EURO, "Material, Fertigung, Zusatz und Gemeinkosten (ohne Gewinn, Fracht, Skonto)"),
    ("db", "Deckungsbeitrag [€]", EURO, "Warenwert − variable Kosten"),
    ("gewinn", "Gewinn [€]", EURO, "Gewinn inkl. Mindestpreis, Rabatt und Rundung"),
    ("marge", "Marge", PROZENT, "Gewinn ÷ Warenwert (Selbstkosten + Gewinn); Unterschied in Prozentpunkten"),
    ("material", "Material [€]", EURO, "Stangen inkl. Verschnitt nach dem Schnittplan der Stufe, Verlust, Zuschlag"),
    ("fertigung", "Fertigung [€]", EURO, "Maschine (Laserzeit, Rüsten, Stangenwechsel) und Personal (Arbeitsschritte)"),
    ("zusatz", "Zusatzarbeiten [€]", EURO, "Zusatzarbeiten, Fremdleistungen, Zukauf, Pauschalen, Programmierung …"),
    ("gemeinkosten", "Gemeinkosten [€]", EURO, "Zuschlag Fertigung und Fremdleistung"),
    ("fracht", "Fracht [€]", EURO, "Fracht der Stufe, wie sie im Preis steckt"),
)
SUMMEN = ("netto", "herstell", "db", "gewinn", "material", "fertigung", "zusatz", "gemeinkosten", "fracht")


def _zahl(w):
    return w if isinstance(w, (int, float)) and not isinstance(w, bool) else None


def zeile_name(z):
    """'Satz Rahmen' bzw. 'Pos. 10' einer Staffelzeile."""
    return f"{'Satz' if z.get('einheit') == 'Satz' else 'Pos.'} {z.get('schluessel')}"


def grund(z):
    """Warum eine Mengenzeile keinen Preis hat (kurzer Text)."""
    h = str(z.get("hinweis") or "").split("; ")[0].strip()
    return h or "noch nicht gerechnet"


def betraege(zeilen):
    """Summen einer Stufe aus ihren bepreisten Zeilen: (dict, None) oder (None, Grund), wenn eine Zeile keinen
    Preis hat (dann nie ein Teilwert)."""
    if not zeilen:
        return None, "keine Mengen"
    for z in zeilen:
        if staffeln.uebersicht(z) is None:
            return None, f"{zeile_name(z)}: {grund(z)}"
    s = dict.fromkeys(SUMMEN, 0.0)
    db_ok = True
    for z in zeilen:
        u = staffeln.uebersicht(z)
        p = z.get("preis") or {}
        s["netto"] += u["netto"]
        s["herstell"] += u["herstell"]
        s["gewinn"] += u["gewinn"]
        s["material"] += u["material"]
        s["fertigung"] += u["maschine"] + u["personal"]
        s["zusatz"] += u["zusatz"]
        s["gemeinkosten"] += u["gemeinkosten"]
        s["fracht"] += _zahl(p.get("fracht")) or 0.0
        if _zahl(u.get("db")) is None:
            db_ok = False
        else:
            s["db"] += u["db"]
    if not db_ok:
        s["db"] = None
    ware = s["herstell"] + s["gewinn"]
    s["marge"] = s["gewinn"] / ware if ware else None
    return s, None


def je_einheit(zeilen):
    """{Name (Satz/Pos.): dict(menge, einheit, preis, selbst)} je Mengenzeile der Stufe; preis/selbst None ohne Preis."""
    out = {}
    for z in zeilen:
        u = staffeln.uebersicht(z)
        m = _zahl(z.get("menge"))
        out[zeile_name(z)] = dict(menge=m, einheit=z.get("einheit"),
                                  preis=u["netto_einheit"] if u else None,
                                  selbst=u["herstell"] / m if u and m else None, grund=None if u else grund(z))
    return out


def lieferzeit(kopf):
    """Lieferzeit ohne Freitext (der steht in der Zeile Lieferbedingungen)."""
    t = angebot_kopf.lieferzeit_text(dict(kopf or {}, lieferzeit_zusatz=""))
    return t.removeprefix("Lieferzeit: ").rstrip(".") if t else ""


def zahlung(kopf):
    """'14 Tage netto · 2 % Skonto bei 10 Tagen' aus dem Kopf der Stufe."""
    k = kopf or {}
    teile = []
    if _zahl(k.get("zahlungsziel")) is not None:
        teile.append(f"{int(k['zahlungsziel'])} Tage netto")
    if _zahl(k.get("skonto")):
        sk = f"{k['skonto']:g}".replace(".", ",")
        teile.append(f"{sk} % Skonto" + (f" bei {int(k['skonto_tage'])} Tagen" if _zahl(k.get("skonto_tage")) else ""))
    return " · ".join(teile)


def unterschied(wert, bezug, art):
    """(Unterschied absolut, Unterschied relativ) zur Bezugsstufe; Marge: (Prozentpunkte als Anteil, None).
    None, None, wenn einer der Werte fehlt oder es die Bezugsstufe selbst ist."""
    if _zahl(wert) is None or _zahl(bezug) is None:
        return None, None
    d = wert - bezug
    if abs(d) < (5e-7 if art == PROZENT else 5e-3):     # Rundungsrest: kein Unterschied (nie „−0,00 €“)
        d = 0.0
    if art == PROZENT:
        return d, None
    return d, (d / bezug if bezug else None)


def vergleich(stufen, zeilen, kontexte, einzel=None):
    """Vergleichstabelle.

    stufen: Stufen in Anzeigereihenfolge (dict mit id, nr, bezeichnung, kennung);
    zeilen: bepreiste Staffelzeilen (mit 'stufe' = Stufen-ID);
    kontexte: {Stufen-ID: Kopf der Stufe (staffeln.stufe_kontext)};
    einzel: {Stufen-ID: dict(nummer, vorgang)} gültiges Einzelangebot je Stufe (P6-B), sonst leer.
    Ergebnis: dict(spalten=[dict(id, titel)], zeilen=[dict(titel, art, tipp, werte=[…], gruende=[…])])."""
    einzel = einzel or {}
    spalten, summe, einheit = [], [], []
    for n, st in enumerate(stufen, 1):
        sid = st.get("id")
        zs = [z for z in zeilen if z.get("stufe") == sid]
        titel = f"Stufe {n}" + (f" · -{st['kennung']}" if st.get("kennung") else "")
        if st.get("bezeichnung"):
            titel += f"\n{st['bezeichnung']}"
        spalten.append(dict(id=sid, titel=titel))
        summe.append(betraege(zs))
        einheit.append(je_einheit(zs))
    tab = []
    tab.append(dict(titel="Menge", art=MENGE, tipp="Mengen der Stufe (Satz bzw. Position)",
                    werte=[" · ".join(f"{k}: {staffeln_menge(v)}" for k, v in e.items()) or STRICH for e in einheit],
                    gruende=[None] * len(spalten)))
    namen = []
    for e in einheit:
        for k in e:
            if k not in namen:
                namen.append(k)
    for k in namen:
        tab.append(dict(titel=f"Preis je {'Satz' if k.startswith('Satz') else 'Stück'} · {k} [€]", art=EURO,
                        tipp="Verkaufspreis netto je Einheit (Staffelpreis)",
                        werte=[e[k]["preis"] if k in e else None for e in einheit],
                        gruende=[(e[k]["grund"] if k in e else "nicht in dieser Stufe") for e in einheit]))
    for k in namen:
        tab.append(dict(titel=f"Selbstkosten je {'Satz' if k.startswith('Satz') else 'Stück'} · {k} [€]", art=EURO,
                        tipp="Selbstkosten der Mengenzeile ÷ Menge (Stückkosten)",
                        werte=[e[k]["selbst"] if k in e else None for e in einheit],
                        gruende=[(e[k]["grund"] if k in e else "nicht in dieser Stufe") for e in einheit]))
    for schl, titel, art, tipp in BETRAEGE:
        tab.append(dict(titel=titel, art=art, tipp=tipp,
                        werte=[(s or {}).get(schl) if s else None for s, _ in summe],
                        gruende=[g if s is None else (None if (s or {}).get(schl) is not None else "nicht vorhanden")
                                 for s, g in summe]))
    texte = (("Lieferzeit", lieferzeit), ("Lieferbedingungen", lambda k: (k or {}).get("lieferzeit_zusatz") or ""),
             ("Zahlung", zahlung))
    for titel, f in texte:
        tab.append(dict(titel=titel, art=TEXT, tipp="", werte=[f(kontexte.get(st.get("id"))) or STRICH for st in stufen],
                        gruende=[None] * len(spalten)))
    tab.append(dict(titel="Einzelangebot", art=TEXT, tipp="Nummer des Einzelangebots der Stufe (falls erstellt)",
                    werte=[(einzel.get(st.get("id")) or {}).get("nummer") or STRICH for st in stufen],
                    gruende=[None] * len(spalten)))
    tab.append(dict(titel="Status", art=TEXT, tipp="Vorgang des Einzelangebots; ohne Einzelangebot: Teil des Angebots",
                    werte=[((einzel.get(st.get("id")) or {}).get("vorgang") or "Entwurf") if st.get("id") in einzel
                           else "im Hauptangebot" for st in stufen],
                    gruende=[None] * len(spalten)))
    return dict(spalten=spalten, zeilen=tab)


def staffeln_menge(e):
    m = e.get("menge")
    if m is None:
        return STRICH
    t = f"{m:,.0f}".replace(",", ".") if float(m).is_integer() else f"{m:g}".replace(".", ",")
    return f"{t} {'Sätze' if e.get('einheit') == 'Satz' and m != 1 else 'Satz' if e.get('einheit') == 'Satz' else 'Stk.'}"
