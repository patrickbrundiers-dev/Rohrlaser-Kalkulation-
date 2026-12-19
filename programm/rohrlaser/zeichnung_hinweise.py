"""Bearbeitungshinweise aus dem Text einer Zeichnung (Patrick 03.11.2026, Freigabe 1a 2a 3a 4a): Gewinde („4x M8“,
„M10 (2x)“), Flowdrill („Flowdrill M8“, „FDS M6“, „Fließloch“), Einnietmuttern („Einnietmutter M6“, „Nietmutter“),
Senkungen („Senkung DIN 74“, „4x gesenkt“) und Blindniete, je mit Anzahl, wenn sie dasteht.

Abgleich mit dem STEP (bohrbild_abgleich): Gewinde und Flowdrill hängen sich als Vorschlag an die passende Bohrung
(Gewinde: Kernloch nach der Gewindetabelle, Flowdrill: Fließloch-Kern nach bohrbild.FLIESSLOCH_KERN); bestätigt wird
wie bisher im Fenster „Bohrungen prüfen“. Fehlt die Anzahl, gilt die Anzahl der passenden Bohrungen (2a). Passt
nichts oder weicht die Anzahl ab, gibt es einen Hinweis. Ohne STEP (Aus PDF-Zeichnung, 3a) werden Flowdrill,
Senken und Einnietmuttern als Zusatzarbeit vorgeschlagen (zusatz_mengen) und Gewinde als Gewinde-Vorschlag.

Passungen (GEO-010, Plan Phase 3 und 4, 13.11.2026): „Ø10 H7“, „4x Ø8H7“ (Bohrungs-Toleranzfeld, Großbuchstabe) hängen
sich an die Bohrungen mit diesem Nennmaß (± 0,3 mm, im STEP oft etwas kleiner gelasert) und werden als Zusatzarbeit
„Reiben“ in € je Stück vorgeschlagen; Menge = Anzahl der Zeichnung, sonst die passenden Bohrungen des STEP.
"""
import re

GEWINDE, FLOWDRILL, NIETMUTTER, SENKUNG, NIET = "Gewinde", "Flowdrill", "Einnietmutter", "Senkung", "Blindniet"
ZOLLGEWINDE = "Zollgewinde"
PASSUNG = "Passung"
PASSUNG_TOL = 0.3                   # Bohrung im STEP bis 0,3 mm neben dem Nennmaß der Passung
# Nennmaß + Toleranzfeld der Bohrung (H7, G6, JS9 …; kein M: wäre mit Gewinde verwechselbar), z. B. „Ø10 H7“, „8H7“
_PASS = re.compile(r"(?<![A-Za-z\d.,])(?:[Øø⌀]\s*)?(\d{1,2}(?:[.,]\d{1,2})?)\s*(JS|[HGFJKNP])(\d{1,2})(?![\d/])")
_FLOW = re.compile(r"flow\s*drill|flowdrill|\bfds\b|flie(ß|ss)\s*(loch|bohr|form)|thermisch\s*gebohrt|"
                   r"flie(ß|ss)geform", re.I)
_NIETM = re.compile(r"(einniet|blindniet|niet)\s*-?\s*mutter|rivkle|nietm\b", re.I)
_NIET = re.compile(r"blindniet(?!\s*-?\s*mutter)|\bpopniet|\bgenietet\b", re.I)
_SENK = re.compile(r"senkung|\b(?:an)?gesenkt|\bsenken\b|kegelsenk|zylindersenk|flachsenk|senkbohrung|\bsenkloch|"
                   r"din\s*74\b|din\s*974|iso\s*15065|⌵|⌴|countersink|counterbore", re.I)
# „Gewinde“ ausdrücklich: dann ist ein M-Maß in einer Zeile mit Senkung trotzdem ein Gewinde (17.11.2026)
_GEW_WORT = re.compile(r"gewinde|\bthread|\btap\b|\bgeschnitten|\bgeformt|gewindebohrung", re.I)
# beidseitig: Anzahl gilt je Seite (Patrick 17.11.2026 „Gewinde Senkungen etc“ besser auslesen)
_BEIDE = re.compile(r"beidseit|beide\s+seiten|beiden\s+seiten|beiden\s+enden|beide\s+enden|both\s+(?:sides|ends)",
                    re.I)
# Zollgewinde (G 1/4, 1/2" NPT, UNC/UNF): kein Kernloch in der Tabelle -> nur Hinweis
_ZOLL = re.compile(r"(?<![A-Za-z0-9])(?:G|R|Rp|NPT)\s?(\d(?:\s?\d)?/\d{1,2})\s?(?:\"|zoll)?|\b(\d/\d{1,2})\s?(?:\"|zoll)?\s?"
                   r"(?:-\s?\d+\s?)?(?:UNC|UNF|NPT|BSP)\b|\b(?:UNC|UNF)\s?(\d/\d{1,2}|\d{1,2})\b", re.I)
_M = re.compile(r"(?<![A-Za-z0-9])M\s?(\d{1,2})(?:\s*[x×]\s*(\d(?:[.,]\d{1,2})?)(?!\d))?(?![\d.,]*\s*:)", re.I)
_VOR = re.compile(r"(\d{1,3})\s*(?:[x×*]|stk\.?|stück|st\.|-?fach|mal)\s*$", re.I)
_NACH = re.compile(r"^\s*(?:\(\s*(\d{1,3})\s*[x×]?\s*\)|[x×]\s*(\d{1,3})\b|-\s*(\d{1,3})\s*[x×])", re.I)
_ANZ_ZEILE = re.compile(r"(?<![A-Za-z\d,.Ø])(\d{1,3})\s*(?:[x×](?!\s*\d)|stk\b\.?|stück)", re.I)


def _zeilen(text):
    return [z.strip() for z in str(text or "").replace("\r", "\n").split("\n") if z.strip()]


def _anzahl(zeile, a, e):
    """Anzahl vor („4x M8“, „4 Stk M8“) oder hinter („M8 (4x)“, „M8 x4“) dem Treffer [a:e], sonst die einzige
    Anzahl der Zeile, sonst None."""
    m = _VOR.search(zeile[:a])
    if m:
        return int(m.group(1))
    m = _NACH.match(zeile[e:])
    if m:
        return int(next(g for g in m.groups() if g))
    m = _ANZ_ZEILE.findall(zeile)      # „2 Stk Einnietmutter M5“, „Flowdrill M6 3x“: eine Anzahl in der Zeile
    return int(m[0]) if len(m) == 1 else None


def lesen(text):
    """Hinweise der Zeichnung: [dict(art, gewinde, anzahl, wort)] (anzahl None = nicht angegeben). Je Zeile wird ein
    M-Gewinde nach den Wörtern der Zeile eingeordnet (Flowdrill, Einnietmutter, Senkung für die Schraube „Senkung
    DIN 74 M6“ ohne das Wort Gewinde, sonst Gewinde); Senkungen und Blindniete ohne Gewinde zählen je Zeile einmal.
    „beidseitig“ verdoppelt eine angegebene Anzahl (je Seite) bzw. setzt 2 (beide = True). Zollgewinde (G 1/4,
    UNC) werden nur gemeldet (nicht_abgedeckt)."""
    out = []
    for zeile in _zeilen(text):
        beide = bool(_BEIDE.search(zeile))

        def neu(art, gewinde, a, e, **mehr):
            n = _anzahl(zeile, a, e)
            if beide:
                n = 2 * n if n else 2
            out.append(dict(art=art, gewinde=gewinde, anzahl=n, wort=zeile[:80], **mehr, **({"beide": True}
                                                                                           if beide else {})))
        for m in _PASS.finditer(zeile):     # GEO-010: Passung je Nennmaß
            d = float(m.group(1).replace(",", "."))
            if 1 <= d <= 50 and 5 <= int(m.group(3)) <= 11:
                neu(PASSUNG, f"{m.group(1)} {m.group(2)}{m.group(3)}", m.start(), m.end(), d=d)
        senk = _SENK.search(zeile)
        if _FLOW.search(zeile):
            art = FLOWDRILL
        elif _NIETM.search(zeile):
            art = NIETMUTTER
        elif senk and not _GEW_WORT.search(zeile) and not senk.group(0).lower().startswith("an"):
            art = SENKUNG               # „2x Senkung DIN 74 für M6“: Größe der Schraube, kein Gewinde
        else:
            art = GEWINDE
        gefunden = False
        for m in _M.finditer(zeile):
            g = f"M{int(m.group(1))}"
            if not 2 <= int(m.group(1)) <= 30:
                continue
            gefunden = True
            neu(art, g, m.start(), m.end())
        if gefunden:
            if art == GEWINDE and senk and not _NIETM.search(zeile):    # „M8 beidseitig angesenkt“
                neu(SENKUNG, None, senk.start(), senk.end())
            continue
        z = _ZOLL.search(zeile)
        if z:
            neu(ZOLLGEWINDE, next(g for g in z.groups() if g).replace(" ", ""), z.start(), z.end())
            continue
        for muster, art_ in ((_FLOW, FLOWDRILL), (_NIETM, NIETMUTTER), (_SENK, SENKUNG), (_NIET, NIET)):
            m = muster.search(zeile)
            if m:
                neu(art_, None, m.start(), m.end())
                break
        else:
            m = re.search(r"\bgewinde", zeile, re.I)
            if m and not re.search(r"\b(?:ohne|kein|keine)\s+gewinde", zeile, re.I):
                neu(GEWINDE, None, m.start(), m.end())      # „4x Gewinde“ ohne Größe: nur Hinweis
    return _zusammen(out)


def _zusammen(liste):
    """Gleiche Hinweise (Art, Gewinde) zusammenfassen: Anzahlen addieren, ohne Anzahl bleibt None."""
    out = {}
    for h in liste:
        schl = (h["art"], h["gewinde"])
        if schl not in out:
            out[schl] = dict(h)
        elif h["anzahl"] is not None:
            alt = out[schl]["anzahl"]
            out[schl]["anzahl"] = (alt or 0) + h["anzahl"]
    return list(out.values())


def text(h):
    """„4× M8“, „Flowdrill M8“, „2× Senkung“ …"""
    n = f"{h['anzahl']}× " if h.get("anzahl") else ""
    if h["art"] == PASSUNG:
        return f"{n}Ø{h['gewinde']}"
    if h["art"] == GEWINDE:
        return f"{n}{h['gewinde'] or 'Gewinde ohne Größe'}"
    return f"{n}{h['art']}" + (f" {h['gewinde']}" if h.get("gewinde") else "")


def _bohrungen(m):
    from .bohrbild import _paare
    return [(d, n) for (d,), n in _paare((m or {}).get("bohrungen"))]


RANG_TEXT = {1: "nur Kern-Ø D1", 2: "kein Kernloch"}


def _rang(d, g, gewinde, sicher=False):
    """Wie gut passt die Bohrung Ø d zum Gewinde g (Gewindeerkennung G4, Patrick 18.12.2026): 0 = Kernloch der
    Stammdaten (± TOL_KERNLOCH) oder im STEP dargestellt, 1 = Kern-Ø D1 (± TOL_D1), 2 = nur in der Nähe."""
    from . import bohrbild
    kern = dict(gewinde or ()).get(g)
    if sicher or (isinstance(kern, (int, float)) and abs(d - kern) <= bohrbild.TOL_KERNLOCH + 1e-9):
        return 0
    d1 = bohrbild.KERN_D1.get(g)
    return 1 if d1 and abs(d - d1) <= min(bohrbild.TOL_D1, bohrbild.TOL_KERNLOCH) + 1e-9 else 2


def _beste(kandidaten, soll):
    """Kandidaten [(Rang, Anzahl, x)] nach Rang: ohne Anzahl (soll None) nur die mit dem besten Rang, mit Anzahl so
    viele Ränge, bis die Anzahl erreicht ist. Ergebnis (gewählt, übrige) als Listen von x."""
    gewaehlt, summe, raenge = [], 0, sorted({r for r, _, _ in kandidaten})
    for r in raenge:
        if gewaehlt and (soll is None or summe >= soll):
            break
        for r_, n, x in kandidaten:
            if r_ == r:
                gewaehlt.append(x)
                summe += n
    return gewaehlt, [x for _, _, x in kandidaten if not any(x is y for y in gewaehlt)]


def _dez(d):
    return f"{d:g}".replace(".", ",")


def bohrbild_abgleich(bild, hinweise, m, gewinde, quelle="Zeichnung"):
    """Hinweise der Zeichnung ins Bohrbild (Liste von bohrbild-Zeilen, wird geändert): passende Zeilen bekommen
    zeichnung = Text; Gewinde ohne Zeile, aber mit einer Bohrung in Kernloch-Nähe (±0,3 mm), und Flowdrill auf
    einer gemessenen Bohrung mit Fließloch-Kern (±0,15 mm) werden neue offene Zeilen (Flowdrill mit aus_bohrung:
    erst bestätigt fällt die gelaserte Bohrung weg). Ergebnis: Hinweistexte für Abweichungen."""
    from . import bohrbild
    meldungen = []
    bohr = _bohrungen(m)
    for h in hinweise:
        art, g, soll = h["art"], h.get("gewinde"), h.get("anzahl")
        notiz = f"{quelle}: {h.get('wort') or text(h)}"
        if art == GEWINDE and g:
            # G4: nur an die am besten passenden Zeilen (Kernloch vor Kern-Ø D1 vor ± 0,3), ohne Anzahl nur an den
            # besten Rang; vorher hing „M8“ auch an Ø6,6 (Angebot 2026-00260)
            zeilen = [z for z in bild if z["art"] == "Bohrung" and z.get("gewinde") == g]
            if zeilen:
                zeilen, uebrig = _beste([(_rang(float(z.get("d") or 0), g, gewinde, bool(z.get("sicher"))),
                                          int(z.get("anzahl") or 0), z) for z in zeilen], soll)
            else:
                kerne = [k_ for k_ in (dict(gewinde or ()).get(g), bohrbild.KERN_D1.get(g)) if k_]
                passend = [dict(art="Bohrung", d=d, anzahl=n, gewinde=g, status=bohrbild.OFFEN) for d, n in bohr
                           if any(abs(d - k_) <= 0.3 for k_ in kerne)]
                zeilen, uebrig = _beste([(_rang(z["d"], g, gewinde), z["anzahl"], z) for z in passend], soll)
                bild.extend(zeilen)
            if uebrig:
                ds = sorted({float(z.get("d") or 0) for z in uebrig})
                rang = max(_rang(d, g, gewinde) for d in ds)
                an = sorted({float(z.get("d") or 0) for z in zeilen})
                durch = [f"Ø{_dez(d)} = Durchgangsloch {dg[0][0]}" for d in ds if (dg := bohrbild.durchgang_zu(d))]
                meldungen.append(f"{quelle} nennt {text(h)}: an Ø{', Ø'.join(map(_dez, an))} gehängt, nicht an "
                                 f"Ø{', Ø'.join(map(_dez, ds))} ({'; '.join([f'{RANG_TEXT.get(rang, '')} {g}'] + durch)})")
        elif art == FLOWDRILL and g:
            zeilen = [z for z in bild if z["art"] == "Fließloch" and z.get("gewinde") == g]
            if not zeilen:
                kern = dict(bohrbild.FLIESSLOCH_KERN).get(g)
                for d, n in [(d, n) for d, n in bohr if kern and abs(d - kern) <= 0.15]:
                    zeilen.append(dict(art="Fließloch", d=d, anzahl=n, gewinde=g, laser=bohrbild.GRAVUR,
                                       status=bohrbild.OFFEN, aus_bohrung=True))
                bild.extend(zeilen)
        elif art == SENKUNG:
            zeilen = [z for z in bild if z["art"] == "Senkung"]
        elif art == PASSUNG:            # GEO-010: an die Bohrungen mit dem Nennmaß, Anzahl aus der Messung
            for z in bild:
                if z["art"] == "Bohrung" and not z.get("gewinde") and abs(float(z.get("d") or 0) - h["d"]) <= PASSUNG_TOL:
                    z.update(passung=h["gewinde"].split()[-1], zeichnung=notiz)
            ist = sum(n for d, n in bohr if abs(d - h["d"]) <= PASSUNG_TOL)
            h["bohrungen"] = ist
            if not ist:
                meldungen.append(f"{quelle} nennt Passung {text(h)}, im STEP keine Bohrung mit diesem Maß")
            elif soll and soll != ist:
                meldungen.append(f"{quelle} nennt Passung {text(h)}, im STEP {ist} Bohrung{'en' if ist != 1 else ''} "
                                 "mit diesem Maß")
            else:
                meldungen.append(f"{quelle}: Passung {text(h)} an {ist} Bohrung{'en' if ist != 1 else ''} – Reiben "
                                 "als Vorschlag (€ je Stück)")
            continue
        else:
            continue
        for z in zeilen:
            z["zeichnung"] = notiz
        ist = sum(int(z.get("anzahl") or 0) for z in zeilen)
        if not zeilen:
            meldungen.append(f"{quelle} nennt {text(h)}, im STEP keine passende Bohrung")
        elif soll and soll != ist:
            meldungen.append(f"{quelle} nennt {text(h)}, im STEP {ist} passende Bohrung{'en' if ist != 1 else ''}")
    return meldungen


ZUSATZ_JE_ART = {FLOWDRILL: "Flowdrill", SENKUNG: "Senken", NIETMUTTER: "Einnietmuttern setzen", PASSUNG: "Reiben"}


def zusatz_mengen(hinweise, mit_bohrbild=True, reiben=None):
    """{Zusatzarbeit: Anzahl oder None} für Vorschläge aus der Zeichnung. Mit Bohrbild (STEP) nur Einnietmuttern und
    Reiben (Flowdrill und Senken entstehen dort beim Bestätigen in „Bohrungen prüfen“), ohne (Aus PDF-Zeichnung, 3a)
    auch Flowdrill und Senken. reiben = Bohrungen des STEP mit Passung (reiben_anzahl) für Passungen ohne Anzahl."""
    out = {}
    for h in hinweise:
        name = ZUSATZ_JE_ART.get(h["art"])
        if not name or (mit_bohrbild and h["art"] not in (NIETMUTTER, PASSUNG)):
            continue
        n = h.get("anzahl")
        out[name] = (out.get(name) or 0) + n if n else out.get(name)
    if "Reiben" in out and not out["Reiben"] and reiben:
        out["Reiben"] = reiben
    return out


def reiben_anzahl(hinweise):
    """Bohrungen des STEP mit Passung (nach bohrbild_abgleich), 0 ohne."""
    return sum(int(h.get("bohrungen") or 0) for h in hinweise if h["art"] == PASSUNG)


def gewinde_vorschlag(hinweise):
    """Gewinde der Zeichnung als Text der Spalte Gewinde-Vorschlag („4xM8; 2xM10“), ohne Anzahl 1x."""
    return "; ".join(f"{h.get('anzahl') or 1}x{h['gewinde']}" for h in hinweise
                     if h["art"] == GEWINDE and h.get("gewinde")) or None


def nicht_abgedeckt(hinweise):
    """Hinweise ohne passende Zusatzarbeit (Blindniete): Text für den Bericht, sonst None."""
    t = [text(h) for h in hinweise if h["art"] in (NIET, ZOLLGEWINDE)
         or (h["art"] == GEWINDE and not h.get("gewinde"))]
    return ("Zeichnung nennt " + ", ".join(t) + " – keine Zusatzarbeit dafür, bitte von Hand ergänzen") if t else None
