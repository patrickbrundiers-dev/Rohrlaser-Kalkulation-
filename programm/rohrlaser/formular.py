"""Anfrageformular lesen (Plan W6b, Patrick 25.10.2026): Text aus einem PDF mit Text (aus ERP oder Word erzeugt) holen
und daraus Anfragenummer, Kunde und Stückzahlen je Artikelnummer lesen. Scans (PDF ohne Text, Bilder) liest ocr.py
mit Tesseract (W6c); deren Text geht durch dieselbe Auswertung. Es gibt keine Beispielformulare: die Erkennung sucht allgemein
nach Begriffen wie „Anfrage-Nr.“, „Menge“, „Stück“ und gleicht Artikelnummern mit den STEP-Dateien ab. Ergebnisse
sind Vorschläge, der Prüfdialog zeigt sie zum Bestätigen. Ohne Qt."""
import re
import unicodedata
from pathlib import Path

# „Anfrage-Nr.: A-4711“, „Anfragenummer 2026/123“, „Bestellnummer …“, „Projekt-Nr.“, „RFQ No.“
NUMMER_WOERTER = (r"anfrage[\s-]*(?:nr|nummer|no)?\.?|anfragenummer|unsere\s+anfrage|bestell[\s-]*(?:nr|nummer)\.?|"
                  r"projekt[\s-]*(?:nr|nummer)\.?|rfq(?:[\s-]*(?:no|nr))?\.?|request(?:\s+no)?\.?|inquiry(?:\s+no)?\.?|"
                  # 31.10.2026 (Patrick „PDF-Formular besser auswerten“): weitere Bezeichnungen aus ERP-Formularen
                  r"beleg[\s-]*(?:nr|nummer|no)\.?|belegnummer|vorgang(?:s)?[\s-]*(?:nr|nummer)?\.?|"
                  r"unser\s+zeichen|bestellanfrage[\s-]*(?:nr|nummer)?\.?")
NUMMER = re.compile(rf"(?:{NUMMER_WOERTER})\s*[:#.]?\s*([A-Z0-9][A-Z0-9/_.-]{{2,30}})", re.I)
# Menge: auch mit Tausenderpunkt („1.000 Stk“ = 1000) und Nachkommastellen aus dem ERP („20,000 ST“ = 20)
_MENGE = r"(\d{1,3}(?:\.\d{3})+|\d{1,6})(?:,0+)?"
# A-2026-006 P0-1 (Patrick 03.12.2026): „x“ allein ist keine sichere Einheit („4 x M8“ = 4 Gewinde, nicht 4 Stück);
# „50x“ gilt nur noch, wenn danach keine Bearbeitung/Abmessung folgt (STUECK_X)
STUECK = re.compile(rf"(?<![\d,.]){_MENGE}\s*(?:stk|stück|stuck|stck|st|sk|5tk|pcs|pc|ea)\b\.?", re.I)
STUECK_X = re.compile(rf"(?<![\d,.]){_MENGE}\s*x\b(?!\s*(?:m\s?\d|ø|d\s*=|\d|[a-zäöü]*(?:gewinde|bohrung|senkung|"
                      rf"loch|löcher|mutter|niet|flowdrill|fase|nut)))", re.I)
# Staffel in der Zeile („10/25/50 Stück“): nie eine sichere Einzelmenge
STAFFEL_ZEILE = re.compile(r"(?<![\d,.])\d{1,6}(?:\s*[/;|]\s*\d{1,6}){1,5}\s*(?:stk|stück|stuck|stck|st|pcs|pc|ea)?\b",
                           re.I)
# Menge mit Bezug Satz/Baugruppe („10 Stk je Satz, 4 Sätze“): nie sicher, Hinweis im Prüfdialog
BEZUG = re.compile(r"\b(?:je|pro|per)\s+(?:satz|set|baugruppe|bg|einheit)\b|\bs(?:ä|ae)tze\b|\bbaugruppen\b|"
                   r"\b\d+\s*(?:sätze|saetze|sets|bg)\b", re.I)
BEZUG_HINWEIS = "Menge mit Bezug Satz/Baugruppe – bitte Stückzahl je Teil prüfen"
# Abmessung direkt vor einer Zahl, auf die noch eine Zahl folgt: die erste ist die Länge („Ø48,3x2,6 600 10“)
_ABMESSUNG_ENDE = re.compile(r"\d+(?:[.,]\d+)?\s*[x×]\s*\d+(?:[.,]\d+)?(?:\s*[x×]\s*\d+(?:[.,]\d+)?)?\s*$", re.I)
ZAHL = re.compile(rf"(?<![\w,./-]){_MENGE}(?![\w,/-]|\.\d)")
LAENGE_DAVOR = re.compile(r"(?:l\s*=|länge|laenge|lg\.?|x)\s*$", re.I)
LAENGE_DANACH = re.compile(r"^\s*(?:mm|cm|m\b|°)", re.I)
DATUM = re.compile(r"^\d{1,2}\.\d{1,2}\.(?:\d{2}|\d{4})$")
KOPF_MENGE = re.compile(r"\b(menge|stück|stk|anzahl|qty|quantity)\b", re.I)
# 25.11.2026 (Master-Auftrag Outlook-Import): „Menge: 20“, „Stückzahl 20“, „Anzahl: 1.000“, „Qty 20“ = sicher
MENGE_VOR = re.compile(rf"\b(?:menge|st(?:ü|ue)ckzahl|anzahl|qty|quantity|bedarf|st(?:ü|ue)ck)\s*[:=]\s*{_MENGE}"
                       rf"(?![\d,.]|\s*(?:mm|cm|m\b|kg|°|x\s*\d))|\b(?:menge|st(?:ü|ue)ckzahl|anzahl|qty|quantity)\s+"
                       rf"{_MENGE}(?![\d,.]|\s*(?:mm|cm|m\b|kg|°|x\s*\d))", re.I)


def ohne_zeichen(text, ocr=False):
    """Vergleichsform: Kleinbuchstaben und Ziffern, alles andere weg ('MG-01 Stiel.stp' -> 'mg01stielstp'). ocr: dazu
    Zeichen, die Tesseract leicht verwechselt, gleichsetzen (O/Q/0, I/l/1, S/5, B/8, Z/2, A/4, G/6)."""
    s = re.sub(r"[^0-9a-zäöüß]+", "", unicodedata.normalize("NFC", str(text or "")).lower())
    return s.translate(OCR_GLEICH) if ocr else s


OCR_GLEICH = str.maketrans("oqilsbzag", "001158246")


def pdf_text(pfad):
    """Text aller Seiten eines PDFs ('' = kein Text, z. B. Scan, oder nicht lesbar)."""
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(str(pfad))
    except Exception:           # kaputte oder verschlüsselte Datei: wie ohne Text
        return ""
    try:
        seiten = []
        for i in range(len(pdf)):
            seite = pdf[i]
            tp = seite.get_textpage()
            seiten.append(tp.get_text_range())
            tp.close()
            seite.close()
        return "\n".join(seiten).replace("\r\n", "\n").replace("\r", "\n")
    finally:
        pdf.close()


def _nummer_ok(nr):
    """Kann das eine Anfrage-Nr. sein? Mit Ziffer, ab 3 Zeichen, kein Datum."""
    nr = (nr or "").strip(".-/_:")
    return nr if len(nr) >= 3 and any(c.isdigit() for c in nr) and not DATUM.match(nr) else None


def anfragenummer(text):
    """Erste Anfrage-/Bestell-/Projektnummer im Text oder None. Treffer dürfen sich überlappen: in
    „Angebotsanfrage⏎Anfrage-Nr.: A-1“ zählt die zweite Stelle, wenn die erste keine Nummer hat. Steht die Beschriftung
    in einer Kopfzeile („Anfrage-Nr.   Datum   Kunden-Nr.“) und der Wert in der Zeile darunter, zählt die Spalte
    darunter (31.10.2026). Ein Datum ist nie die Anfrage-Nr."""
    text, pos = text or "", 0
    while (m := NUMMER.search(text, pos)):
        if (nr := _nummer_ok(m.group(1))) and not re.match(r"\s*(?:vom|from|v\.)\b", text[m.end(1):], re.I):
            return nr
        pos = m.start() + 1
    zeilen = text.split("\n")
    for i, z in enumerate(zeilen[:-1]):
        kopf = [c.strip() for c in re.split(r"\t|\s{2,}", z.strip())]
        if len(kopf) < 2:
            continue
        for j, c in enumerate(kopf):
            if re.fullmatch(rf"(?:{NUMMER_WOERTER})\s*:?", c, re.I):
                werte = [w.strip() for w in re.split(r"\t|\s{2,}", zeilen[i + 1].strip())]
                if len(werte) == len(kopf) and (nr := _nummer_ok(werte[j])):
                    return nr
    return None


def nummer_aus_segmenten(segmente):
    """Anfrage-Nr. aus der Lage der Textstücke (PDF-Formular, Scan): Beschriftung „Anfrage-Nr.“ allein in einem Feld,
    der Wert rechts daneben in derselben Zeile oder direkt darunter in derselben Spalte. Sonst None."""
    seg = [s for s in segmente or () if (s.get("text") or "").strip()]
    for b in seg:
        if not re.fullmatch(rf"(?:{NUMMER_WOERTER})\s*:?", b["text"].strip(), re.I):
            continue
        h = max(b["y1"] - b["y0"], 1)
        rechts = [s for s in seg if s is not b and abs((s["y0"] + s["y1"]) / 2 - (b["y0"] + b["y1"]) / 2) < h * 0.6
                  and s["x0"] >= b["x1"] - h * 0.5]
        unten = [s for s in seg if s is not b and 0 < s["y0"] - b["y0"] < h * 3.5
                 and min(s["x1"], b["x1"]) - max(s["x0"], b["x0"]) > 0]
        for kand in (sorted(rechts, key=lambda s: s["x0"])[:1], sorted(unten, key=lambda s: s["y0"])[:1]):
            for s in kand:
                if nr := _nummer_ok(s["text"].split()[0] if s["text"].split() else ""):
                    return nr
    return None


def nummer_aus(gelesen):
    """Anfrage-Nr. aus gelesenen Formularen: erst über die Lage der Textstücke der Formularseiten, dann aus dem Text."""
    for g in gelesen or ():
        for s in g.get("seiten") or ():
            if s.get("art") != "Zeichnung" and (nr := nummer_aus_segmenten(s.get("segmente"))):
                return nr
    return anfragenummer("\n".join(g.get("text") or "" for g in gelesen or ()))


def kunde(text, kunden, eigene=()):
    """Kundennummer, deren Name (ab 4 Zeichen) im Text steht, längster Name zuerst; eigene = Namen der eigenen Firma
    (Briefkopf), die nie als Kunde gelten. Sonst None."""
    t = ohne_zeichen(text)
    eigen = {ohne_zeichen(e) for e in eigene if e}
    treffer = [(len(n), k["kundennr"]) for k in kunden or ()
               if len(n := ohne_zeichen(k.get("name"))) >= 4 and n in t and n not in eigen]
    return max(treffer)[1] if treffer else None


def _schluessel(name, ocr=False):
    s = Path(str(name or "")).name
    s = re.sub(r"\.(step|stp|igs|iges)$", "", s, flags=re.I)
    return ohne_zeichen(s, ocr)


def stueckzahlen(text, namen, ocr=False, unsicher=(), info=None):
    """Stückzahl je Name (STEP-Dateiname oder Artikelnummer) aus dem Text: eine Zeile, die den Namen enthält (ohne
    Leer- und Sonderzeichen verglichen), mit „20 Stk“ (sicher) oder sonst einer einzelnen Zahl, die nicht zum Namen
    gehört (unsicher; Positionsnummern 10, 20 … am Zeilenanfang zählen nicht). ocr (Text aus einem Scan): Namen mit
    verwechselbaren Zeichen gleichsetzen und, wo kein genauer Treffer ist, je 10 Zeichen ein falsches Zeichen
    erlauben (nur in Zeilen ohne genauen Treffer eines anderen Namens); unsicher = Wörter, die Tesseract nur unsicher
    erkannt hat (Menge daraus gilt als unsicher). 25.11.2026: ohne Treffer des ganzen Namens zählt die Grundnummer
    (artikelnr: „123456_REV02.step“ ↔ „123456 – 20 Stück“), nur wenn genau eine Zeile sie frei enthält; weicht die
    Revision in der Zeile von der des Namens ab, ist die Menge unsicher. info (dict): je Name die Fundstelle
    dict(zeile, weg 'name'/'grundnummer', revision). Ergebnis {Name: (Menge, sicher)}."""
    zeilen = [z for z in (text or "").split("\n") if z.strip()]
    form = [ohne_zeichen(z, ocr) for z in zeilen]
    menge_spalte = any(KOPF_MENGE.search(z) for z in zeilen)
    schluessel = {n: _schluessel(n, ocr) for n in namen}
    schluessel = {n: k for n, k in schluessel.items() if len(k) >= 3}
    out, belegt = {}, set()
    for name, schl in schluessel.items():           # genaue Treffer
        for i, z in enumerate(zeilen):
            if schl in form[i]:
                belegt.add(i)
                rest = _ohne_name(z, name) if not ocr else _ohne_name_ocr(z, schl)
                w = _menge(rest, menge_spalte, unsicher, _pos_vorn(z, schl, ocr))
                if w is None and not ocr:   # Menge eine Zeile tiefer (mehrzeilige Zelle, 31.10.2026)
                    for z2 in zeilen[i + 1:i + 3]:
                        if any(k in ohne_zeichen(z2) for k in schluessel.values()):
                            break
                        if (m2 := STUECK.search(z2)) and (n2 := menge_zahl(m2.group(1))):
                            w = (n2, False)
                            break
                if w:
                    out[name] = _mit_bezug(w, z, name, info)
                    if info is not None:
                        info[name] = dict(info.get(name) or {}, zeile=z.strip(), weg="name", revision="")
                    break
    if ocr:                                         # Lesefehler im Namen (Scan)
        for name, schl in schluessel.items():
            fehler = len(schl) // 10
            if name in out or not fehler:
                continue
            for i, z in enumerate(zeilen):
                if i not in belegt and _abstand(schl, form[i]) <= fehler:
                    w = _menge(_ohne_name_ocr(z, schl, fehler), menge_spalte, unsicher)
                    if w:
                        out[name] = (w[0], False)
                        if info is not None:
                            info[name] = dict(zeile=z.strip(), weg="name", revision="")
                        break
    _grund_suchen(zeilen, belegt, schluessel, out, menge_spalte, unsicher, info)
    return out


def _mit_bezug(w, zeile, name, info):
    """Menge mit Bezug Satz/Baugruppe in der Zeile: unsicher und Hinweis (A-2026-006 P0-1)."""
    rest = _ohne_name(zeile, name)
    if not BEZUG.search(rest):
        return w
    if info is not None:
        hinweis = BEZUG_HINWEIS
        anz = re.search(r"(?<![\d,.])(\d{1,4})\s*(?:sätze|saetze|sets|baugruppen|bg)\b", rest, re.I)
        if anz and int(anz.group(1)) > 1:
            hinweis += f" ({w[0]} je Satz/BG × {anz.group(1)} = {w[0] * int(anz.group(1))} gesamt?)"
        info[name] = dict(info.get(name) or {}, hinweis=hinweis)
    return w[0], False


def _grund_suchen(zeilen, belegt, schluessel, out, menge_spalte, unsicher, info):
    """Grundnummer-Durchgang von stueckzahlen (Namen ohne Treffer)."""
    from . import artikelnr
    for name in schluessel:
        if name in out:
            continue
        t = artikelnr.zerlegen(name)
        g = artikelnr.ohne_zeichen(t.grund)
        if len(g) < 4 or g == schluessel[name] or not any(c.isdigit() for c in g):
            continue
        treffer = []
        for i, z in enumerate(zeilen):
            if i in belegt or not (lage := artikelnr.im_text(g, z)):
                continue
            w = _menge(z[:lage[0]] + " " + z[lage[1]:], menge_spalte, unsicher, _pos_vorn(z, g))
            if w:
                treffer.append((i, w, lage[2]))
        # Nennt der Text Revisionen, zählt nur die der Datei: nie die Menge einer anderen Revision vorschlagen
        if t.rev and any(r for _, _, r in treffer):
            treffer = [x for x in treffer if not x[2] or x[2].lstrip("0") == t.rev.lstrip("0")]
        if len({(w, r) for _, w, r in treffer}) != 1:
            continue                # keine oder mehrere verschiedene Zeilen: nichts raten
        i, w, rev = treffer[0]
        gleich = not rev or rev == t.rev or rev.lstrip("0") == t.rev.lstrip("0")
        out[name] = (w[0], w[1] and gleich and not BEZUG.search(zeilen[i]))
        if info is not None:
            hinweis = [] if gleich else [f"Revision im Text {rev}, Datei {t.revision or 'ohne'}"]
            if BEZUG.search(zeilen[i]):
                hinweis.append(BEZUG_HINWEIS)
            info[name] = dict(zeile=zeilen[i].strip(), weg="grundnummer", revision=rev, hinweis="; ".join(hinweis))


def menge_zahl(t):
    """Ganze Stückzahl aus „20“, „1.000“, „20,000“, „1.000,00“; sonst None (auch 0)."""
    t = str(t or "").strip()
    m = re.fullmatch(r"(\d{1,3}(?:\.\d{3})+|\d{1,6})(?:,(\d+))?", t)
    if not m or (m.group(2) and set(m.group(2)) != {"0"}):
        return None
    n = int(m.group(1).replace(".", ""))
    return n or None


def _menge(rest, menge_spalte, unsicher, pos=False):
    """(Menge, sicher) aus dem Rest einer Zeile oder None. pos: die Zeile beginnt mit einer Positionsnummer (vor dem
    Namen), die erste Zahl zählt dann nie. Abmessungen und Längen (40x40x3, L=1250, 1250 mm) sind nie die Menge."""
    st = STAFFEL_ZEILE.search(rest)
    if st and len(werte := [int(x) for x in re.findall(r"\d+", st.group(0))]) >= 2 and werte == sorted(set(werte)):
        return werte[0], False          # Staffel: erste Menge als Vorschlag, nie sicher (Staffel legt staffel_je_teil an)
    m = STUECK.search(rest)
    if m and (n := menge_zahl(m.group(1))):
        return n, m.group(1) not in unsicher
    m = STUECK_X.search(rest)          # „50x benötigt“ (Master-Auftrag 25.11.2026) bleibt sicher
    if m and (n := menge_zahl(m.group(1))):
        return n, m.group(1) not in unsicher
    m = MENGE_VOR.search(rest)
    if m and (n := menge_zahl(m.group(1) or m.group(2))):
        return n, (m.group(1) or m.group(2)) not in unsicher
    zahlen = [(n, z.start()) for z in ZAHL.finditer(rest) if (n := menge_zahl(z.group(1)))
              and not LAENGE_DAVOR.search(rest[:z.start()]) and not LAENGE_DANACH.match(rest[z.end():])
              and not _ist_abmessung(rest, z)]
    zahlen = [x for i, x in enumerate(zahlen)       # Zahl direkt nach der Abmessung + weitere Zahl = Länge
              if not (i + 1 < len(zahlen) and _ABMESSUNG_ENDE.search(rest[:x[1]]))]
    vorn = bool(zahlen) and not rest[:zahlen[0][1]].strip()
    if vorn and (pos or len(zahlen) > 1):
        zahlen = zahlen[1:]          # erste Zahl am Zeilenanfang = Positionsnummer
    if not zahlen:
        return None
    if menge_spalte:
        return zahlen[-1][0], False
    # ohne Mengenspalte: erste Zahl, außer sie ist vierstellig und es folgt eine kleinere (Länge vor Menge)
    return (zahlen[-1][0] if len(zahlen) > 1 and zahlen[0][0] >= 1000 > zahlen[-1][0] else zahlen[0][0]), False


def _ist_abmessung(rest, z):
    """Gehört die Zahl zu einer Abmessung („40x40x3“, „Ø48,3x2,6“)? ZAHL schließt das meist schon aus; hier auch mit
    Leerzeichen („40 x 40 x 3“)."""
    return bool(re.search(r"[x×]\s*$", rest[:z.start()]) or re.match(r"\s*[x×]\s*\d", rest[z.end():])
                or _ANZAHL_BEARBEITUNG.match(rest[z.end():]))


# „4 x M8“, „2x Ø10“, „4 Bohrungen“: Anzahl einer Bearbeitung, nie die Stückzahl
_ANZAHL_BEARBEITUNG = re.compile(r"\s*(?:[x×]\s*(?:m\s?\d|ø|d\s*=)|[x×]?\s*[a-zäöü]*(?:gewinde|bohrung|senkung|loch|"
                                 r"löcher|mutter|niet|flowdrill|fase|nut))", re.I)


def _pos_vorn(zeile, schl, ocr=False):
    """Beginnt die Zeile mit einer Positionsnummer (1–4 Ziffern), die nicht zum Namen gehört?"""
    m = re.match(r"\s*(\d{1,4})[\s.)]+\S", zeile)
    return bool(m) and not schl.startswith(ohne_zeichen(m.group(1), ocr))


def _abstand(muster, text):
    """Kleinste Zahl falscher, fehlender oder zusätzlicher Zeichen, mit der muster irgendwo in text steht."""
    vorher = [0] * (len(text) + 1)
    for i, c in enumerate(muster, 1):
        jetzt = [i] + [0] * len(text)
        for j, t in enumerate(text, 1):
            jetzt[j] = min(vorher[j - 1] + (c != t), vorher[j] + 1, jetzt[j - 1] + 1)
        vorher = jetzt
    return min(vorher)


def _ohne_name(zeile, name):
    """Zeile ohne den Namen selbst (damit 'MG-01' keine 1 als Menge liefert); Vergleich ohne Sonderzeichen."""
    roh = Path(str(name)).stem
    teile = [t for t in re.split(r"[\s_.-]+", roh) if t]
    muster = r"[\s_.-]*".join(map(re.escape, teile))
    return re.sub(muster, " ", zeile, count=1, flags=re.I) if muster else zeile


def stueck_aus(formulare, namen, info=None):
    """Stückzahlen aus mehreren gelesenen Formularen (dict text, ocr, unsicher): sichere Werte gehen vor. info (dict,
    25.11.2026): je Name dict(quelle, zeile, weg, hinweis, anders [„Datei: Menge“ anderer Quellen mit anderer Zahl])
    – Fundstelle und Widerspruch für den Prüfdialog."""
    gesamt, alle = {}, {}
    for f in formulare or ():
        quelle = f.get("datei") or (f.get("quelle") or "")[4:] or ("E-Mail" if f.get("mail") else "Formular")
        tab_info = {}
        tab = stueck_tabelle(f.get("tabelle") or [], namen, tab_info)   # Tabelle über die Lage (31.10.2026) geht vor
        # Zeilenlogik nur für Teile ohne Tabellenzeile: in der Zeile stehen sonst auch „4x M8“ und Staffeln
        fund = {}
        zeilen = {n: w for n, w in stueckzahlen(f.get("text"), namen, f.get("ocr", False),
                                                f.get("unsicher", ()), info=fund).items() if n not in tab}
        for n, w in list(tab.items()) + list(zeilen.items()):
            stelle = dict(fund.get(n) or {}, quelle=quelle) if n in zeilen else dict(
                {k: v for k, v in (tab_info.get(n) or {}).items() if v}, quelle=quelle, zeile="Tabelle", weg="tabelle")
            alle.setdefault(n, []).append((w, stelle))
            if n not in gesamt or (w[1] and not gesamt[n][1]):
                gesamt[n] = w
                if info is not None:
                    info[n] = stelle
    if info is not None:            # Widerspruch: eine andere Quelle nennt eine andere Zahl
        for n, liste in alle.items():
            anders = [f"{st['quelle']}: {w[0]}" for w, st in liste if w[0] != gesamt[n][0]]
            if anders and n in info:
                info[n] = dict(info[n], anders=list(dict.fromkeys(anders)))
    return gesamt


def _ohne_name_ocr(zeile, schl, fehler=0):
    """Wie _ohne_name für Scan-Text: die Wörter weglassen, die zusammen den Namen (OCR-Vergleichsform) ergeben, mit
    höchstens fehler falschen Zeichen."""
    woerter = zeile.split()
    form = [ohne_zeichen(w, True) for w in woerter]
    for i in range(len(woerter)):
        zusammen = ""
        for j in range(i, len(woerter)):
            zusammen += form[j]
            if schl in zusammen or (fehler and _abstand(schl, zusammen) <= fehler):
                return " ".join(woerter[:i] + [" "] + woerter[j + 1:])
            if len(zusammen) > len(schl) + 20:
                break
    return zeile


def auswerten(text, kunden=(), namen=(), eigene=(), ocr=False, unsicher=()):
    """Alles aus einem Formular: dict(nummer, kunde, stueck {Name: (Menge, sicher)}, text_da). ocr/unsicher: Text aus
    einem Scan (siehe stueckzahlen)."""
    return dict(nummer=anfragenummer(text), kunde=kunde(text, kunden, eigene),
                stueck=stueckzahlen(text, namen, ocr, unsicher), text_da=bool((text or "").strip()))


def datei_lesen(pfad, programmordner=None):
    """Ein Formular lesen: PDF mit Text direkt, Scan-PDF und Bilder mit Tesseract (ocr.py, W6c). Ergebnis dict(text,
    ocr, unsicher) oder None (nicht lesbar, kein Tesseract). Jede Seite wird eingeordnet (pdf_art, 28.10.2026): text
    nur aus Formular- und unklaren Seiten, Zeichnungsseiten liefern nur ihr Schriftfeld (zeichnungen); dazu datei,
    seiten und wahl für den Prüfdialog."""
    from . import pdf_art
    return pdf_art.lesen(pfad, programmordner)


def stueck_setzen(messwerte, stueck, info=None):
    """Stückzahlen aus dem Formular in die Messwerte (vor dem Prüfdialog): Abgleich über Dateiname und Artikelnummer
    (Bauteilname). Ein Satz (_saetze) bleibt unberührt. Setzt _stueck und _stueck_formular (True = sicher, False =
    unsicher). 25.11.2026: auch über die Grundnummer (artikelnr: „123456_REV02“ ↔ „123456“); haben mehrere Teile
    dieselbe Grundnummer (Revisionen), ist eine darüber gefundene Menge unsicher (_stueck_hinweis: bitte Revision
    prüfen). info (aus stueck_aus): Fundstelle (_stueck_fundstelle), Widerspruch (_stueck_widerspruch), Revision im
    Text (_stueck_hinweis). Ergebnis: Anzahl gesetzter Teile."""
    from . import artikelnr
    je = {_schluessel(n): w for n, w in (stueck or {}).items()}
    je_info = {_schluessel(n): x for n, x in (info or {}).items()}
    grund = {}
    for m in messwerte:             # Teile je Grundnummer (Datei bzw. Artikel)
        if not m.get("_saetze"):
            k = artikelnr.schluessel(m.get("datei") or m.get("artikel") or "")
            if len(k) >= 4:
                grund.setdefault(k, []).append(m)
    n = 0
    for m in messwerte:
        if m.get("_saetze"):
            continue
        for kandidat in (m.get("artikel"), m.get("bauteil"), m.get("datei")):     # Bauteilname auch unbereinigt
            w = je.get(_schluessel(kandidat)) if kandidat else None
            if w:
                m["_stueck"], m["_stueck_formular"], m["_stueck_vorschlag"] = w[0], w[1], w[0]
                x = je_info.get(_schluessel(kandidat)) or {}
                if x.get("quelle"):
                    m["_stueck_fundstelle"] = x["quelle"] + (f": „{x['zeile']}“" if x.get("zeile") else "")
                if x.get("weg"):        # A-2026-006 P1: Weg für anfrage_befund (tabelle/name/grundnummer)
                    m["_stueck_weg"] = x["weg"]
                if x.get("bezug"):      # A-2026-006 P2 (F4): je Satz/BG, Anzahl, Gesamt für anfrage_befund
                    m["_stueck_bezug"] = x["bezug"]
                if x.get("revision"):   # A-2026-006 P2: Revisionsspalte der Tabelle
                    m["_stueck_revision"] = x["revision"]
                if x.get("anders"):
                    m["_stueck_widerspruch"] = "; ".join(x["anders"])
                    m["_stueck_formular"] = False
                hinweis = [x["hinweis"]] if x.get("hinweis") else []
                k = artikelnr.schluessel(m.get("datei") or m.get("artikel") or "")
                andere = [o for o in grund.get(k, ()) if o is not m and o.get("datei") != m.get("datei")]
                if andere and (x.get("weg") == "grundnummer" or kandidat != m.get("datei")):   # nur über Grundnr./
                    # Artikel gefunden, es gibt aber mehrere Dateien (Revisionen) dazu: nie still die falsche
                    m["_stueck_formular"] = False
                    hinweis.append("mehrere Dateien zu " + artikelnr.grund(m.get("datei") or m.get("artikel")) + ": "
                                   + ", ".join(sorted({Path(str(o.get("datei") or o.get("artikel"))).name
                                                       for o in [m] + andere})) + " – bitte Revision prüfen")
                if hinweis:
                    m["_stueck_hinweis"] = "; ".join(hinweis)
                n += 1
                break
    return n


# ---------------------------------------------------------------- Tabelle über die Lage lesen (31.10.2026)
# Patrick „PDF-Formular besser auswerten: Anfragenummer, Stückzahlen, Werkstoff“ (Freigabe „Alle Empfehlungen“):
# Textstücke mit Lage (PDF mit Text: pypdfium2, Scan: Tesseract) zu Zeilen bündeln, Spalten über die Kopfzeile
# zuordnen, mehrzeilige Zellen zusammenfügen. Ohne erkennbaren Tabellenkopf bleibt es bei der Zeilenlogik oben.

SPALTEN = (   # Reihenfolge = Vorrang (Material-Nr. ist eine Artikelnummer, Material allein der Werkstoff)
    ("pos", r"pos(?:ition)?\.?|lfd\.?\s*(?:nr\.?)?|item|nr\.?"),
    # A-2026-006 P0-4: „Mat.-Nr.“, „Ihre Artikel-Nr.“; Werkstoff-Nr./Material grade sind Werkstoff, nicht Artikel
    ("artikel", r"(?:(?:ihre|unsere|kunden)[\s-]*)?(?:art(?:ikel)?|teile?|sach|material|mat|zeichnungs?|zeichn|ident|"
                r"part|drawing|kunden[\s-]*art(?:ikel)?)[\s.-]*(?:nr|nummer|no|number)\.?|zeichnung|ident|artikel|teil"),
    ("werkstoff", r"werkstoff|material|güte|guete|qualität|qualitaet|grade|werkst\.?|"
                  r"werkst(?:off)?[\s.-]*(?:nr|nummer|no)\.?|(?:material|steel|stahl)[\s-]*(?:grade|güte|guete|qualität)|"
                  r"(?:werkstoff|material)\s*/\s*(?:güte|guete|werkstoff|material|qualität)"),
    # A-2026-006 P2 (F4): Menge je Satz/Baugruppe, Anzahl Sätze/Baugruppen und Gesamtmenge als eigene Spalten
    ("menge_gesamt", r"(?:menge|anzahl|stück|stueck|stk\.?|stückzahl|stueckzahl)\s*(?:gesamt|total|insgesamt|ges\.?)|"
                     r"gesamt[\s-]*(?:menge|anzahl|stück|stueck|stk\.?|stückzahl|stueckzahl)|total\s*qty\.?"),
    ("menge_je", r"(?:menge|anzahl|stück|stueck|stk\.?|stückzahl|stueckzahl|qty\.?)\s*(?:je|pro|per|/)\s*"
                 r"(?:satz|set|baugruppe|bg|einheit|ass(?:embly|y)\.?)|(?:stk|stück|stueck)\.?\s*/\s*(?:satz|bg)|"
                 r"je\s+(?:satz|baugruppe|bg)"),
    ("anzahl_saetze", r"(?:anzahl|anz\.?)\s*(?:sätze|saetze|sets|baugruppen|bg)|sätze|saetze|sets|baugruppen"),
    ("menge", r"menge|anzahl|stückzahl|stueckzahl|stück|stueck|stk\.?|qty\.?|quantity|anz\.?|bedarf"),
    ("me", r"me|einheit|unit|eh|mengeneinheit"),
    ("revision", r"rev(?:ision)?\.?|index|änderungsindex|aenderungsindex|ä[\s.-]*index"),
    ("laenge", r"länge|laenge|lg\.?|length|zuschnitt(?:s)?länge|schnittlänge|zuschnitt"),
    ("bezeichnung", r"bezeichnung|benennung|beschreibung|text|description|artikelbezeichnung|abmessung|kurztext|"
                    r"materialbezeichnung"),
    # 17.11.2026: Bearbeitung je Zeile (Gewinde, Senkungen, Oberfläche) -> Hinweise am Teil (hinweise_je_teil)
    ("bemerkung", r"bemerkung(?:en)?|hinweis(?:e)?|bearbeitung(?:en)?|anmerkung(?:en)?|zusatz(?:arbeiten?)?|"
                  r"remarks?|notes?|kommentar|oberfl(?:ä|ae)che|beschichtung|finish|info"),
)
TABELLE_ENDE = re.compile(r"^\s*(?:summe|gesamt|total|zwischensumme|mit\s+freundlichen|freundliche\s+grü|bitte|"
                          r"liefertermin|lieferdatum|wunschtermin|angebotsfrist|anlagen?\s*:|"
                          r"lieferbedingung|zahlungsbedingung|seite\s+\d)", re.I)


def _spalte(text):
    """Spalte zu einer Überschrift oder None. Einheiten in Klammern („Menge (Stk)“, „Länge [mm]“) zählen nicht."""
    t = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", (text or "").strip().lower())
    t = re.sub(r"\s+", " ", t).strip(" :")
    for name, muster in SPALTEN:
        if re.fullmatch(muster, t):
            return name
    return None


def _zeilen(segmente):
    """Textstücke zu Zeilen (oben nach unten), jede Zeile links nach rechts."""
    seg = sorted((s for s in segmente or () if (s.get("text") or "").strip()), key=lambda s: (s["y0"] + s["y1"]) / 2)
    if not seg:
        return []
    hoehen = sorted(max(s["y1"] - s["y0"], 1) for s in seg)
    h = hoehen[len(hoehen) // 2]
    zeilen, mitte = [], None
    for s in seg:
        m = (s["y0"] + s["y1"]) / 2
        if zeilen and abs(m - mitte) <= h * 0.5:
            zeilen[-1].append(s)
        else:
            zeilen.append([s])
            mitte = m
    return [sorted(z, key=lambda s: s["x0"]) for z in zeilen]


def tabelle(segmente):
    """Positionen der Tabellen mit Kopfzeile: [dict(pos, artikel, bezeichnung, werkstoff, menge, me, revision, laenge,
    text)] (nur gefundene Spalten). Kopf = Zeile mit mindestens zwei erkannten Spalten, darunter Menge oder Artikel.
    Eine Zeile ohne Pos., Artikel und Menge gehört zur Position darüber (mehrzeilige Zelle). A-2026-006 P0-4: mehrere
    Tabellen je Seite (ein neuer Kopf beginnt die nächste), eine Zwischenüberschrift ohne Ziffern über mehrere Spalten
    („Baugruppe B“) ist keine Position. [] ohne Tabelle."""
    zeilen, out = _zeilen(segmente), []
    i = 0
    while i < len(zeilen):
        kopf, zeilen_kopf = _kopf(zeilen, i)
        if not kopf:
            i += 1
            continue
        if zeilen_kopf == 2:            # zweizeiliger Kopf: die Daten beginnen eine Zeile tiefer
            i += 1
        spalten = sorted(kopf.items(), key=lambda kv: kv[1]["x0"])
        grenzen = []        # Spaltengrenze = Mitte zwischen Kopfende und nächstem Kopfanfang
        for j, (n, s) in enumerate(spalten):
            links = -1e9 if j == 0 else (spalten[j - 1][1]["x1"] + s["x0"]) / 2
            rechts = 1e9 if j == len(spalten) - 1 else (s["x1"] + spalten[j + 1][1]["x0"]) / 2
            grenzen.append((n, links, rechts))
        aktuell, j = None, i + 1
        while j < len(zeilen):
            z = zeilen[j]
            text = " ".join(s["text"].strip() for s in z)
            if _kopf_gueltig(_kopf_aus(z)):
                break               # neuer Tabellenkopf: nächste Tabelle
            if TABELLE_ENDE.match(text):
                j += 1
                break
            j += 1
            if _zwischentitel(z, grenzen):
                aktuell = None
                continue
            werte = {}
            for s in z:
                for wort, mitte in _woerter(s, grenzen):
                    n = next((n for n, lo, hi in grenzen if lo <= mitte < hi), grenzen[-1][0])
                    werte[n] = (werte.get(n, "") + " " + wort).strip()
            mk = next((k for k in ("menge", "menge_gesamt", "menge_je") if k in kopf), "menge")
            neu = any(werte.get(k) for k in ("pos", "artikel")) or (
                _menge_zelle(werte.get(mk)) and (aktuell is None or _menge_zelle(aktuell.get(mk))))
            y1 = max(s["y1"] for s in z)
            if neu or aktuell is None:
                aktuell = dict(werte, text=text, _y0=min(s["y0"] for s in zeilen[i]), _y1=y1)   # Lage (Stückliste)
                out.append(aktuell)
            else:
                for k, v in werte.items():
                    aktuell[k] = (aktuell.get(k, "") + " " + v).strip()
                aktuell["text"] += " " + text
                aktuell["_y1"] = y1
        i = j
    return out


_NR_TEIL = re.compile(r"^[\s.-]*(?:nr|nummer|no|number)\.?$|^[(\[].*[)\]]$", re.I)
_MENGEN_SPALTEN = {"menge", "menge_gesamt", "menge_je"}


def _kopf_gueltig(kopf):
    return len(kopf) >= 2 and bool(({"artikel"} | _MENGEN_SPALTEN) & set(kopf))


def _stuecke_verbinden(z):
    """Kopf aus mehreren Textstücken in einer Zeile (A-2026-006 P2): „Material“ + „-Nr.“, „Artikel“ + „Nr.“, „Menge“ +
    „(Stk)“ werden ein Kopf, wenn das zweite Stück dicht folgt und nur eine Nummer- oder Einheitenangabe ist bzw. erst
    zusammen eine Spalte ergibt."""
    if not z:
        return []
    h = max(1.0, sorted(s["y1"] - s["y0"] for s in z)[len(z) // 2])
    out = [dict(z[0])]
    for s in z[1:]:
        a = out[-1]
        dicht = s["x0"] - a["x1"] <= 1.2 * h
        zusammen = f"{a['text'].strip()} {s['text'].strip()}"
        if dicht and (_NR_TEIL.match(s["text"].strip()) or (_spalte(zusammen) and not (_spalte(a["text"])
                                                                                    and _spalte(s["text"])))):
            out[-1] = dict(a, text=zusammen, x1=max(a["x1"], s["x1"]), y1=max(a["y1"], s["y1"]))
        else:
            out.append(dict(s))
    return out


def _kopf_aus(z):
    kopf = {}
    for s in _stuecke_verbinden(z):
        if (n := _spalte(s["text"])) and n not in kopf:
            kopf[n] = s
    return kopf


def _kopf(zeilen, i):
    """Tabellenkopf ab Zeile i: ({Spalte: Textstück}, Anzahl Kopfzeilen 1/2) oder ({}, 0). Zweizeiliger Kopf (A-2026-006
    P2): steht unter einer Kopfzeile eine Zeile ohne Ziffern aus kurzen Stücken („Menge“ über „je BG“, „Werkstoff“
    über „-Nr.“), werden die übereinander stehenden Stücke zu einem Kopf, wenn das mehr Spalten ergibt."""
    eins = _kopf_aus(zeilen[i])
    zwei = {}
    def kopfartig(z):       # Kopfzeile: keine Ziffern (Daten/Anschrift), nur kurze Stücke
        return all(not any(c.isdigit() for c in s["text"]) and len(s["text"].strip()) <= 25 for s in z)
    if i + 1 < len(zeilen) and (eins or any(_spalte(s["text"]) for s in zeilen[i + 1])) and kopfartig(zeilen[i]):
        unten = zeilen[i + 1]
        if kopfartig(unten):
            oben = [dict(s) for s in zeilen[i]]
            rest = []
            for u in unten:
                o = next((o for o in oben if u["x0"] < o["x1"] and u["x1"] > o["x0"]), None)
                if o is not None:
                    o["text"] = f"{o['text'].strip()} {u['text'].strip()}"
                    o["x0"], o["x1"], o["y1"] = min(o["x0"], u["x0"]), max(o["x1"], u["x1"]), max(o["y1"], u["y1"])
                else:
                    rest.append(dict(u))
            zwei = _kopf_aus(sorted(oben + rest, key=lambda s: s["x0"]))
    if _kopf_gueltig(zwei) and len(zwei) > len(eins) * (1 if _kopf_gueltig(eins) else 0):
        return zwei, 2
    if _kopf_gueltig(eins):
        return eins, 1
    return {}, 0


def _zwischentitel(z, grenzen):
    """Zwischenüberschrift in der Tabelle („Baugruppe B“, „Unterbau“): ein Textstück ohne Ziffern, das über mehr als
    eine Spalte reicht."""
    if len(z) != 1 or any(c.isdigit() for c in z[0]["text"]):
        return False
    s = z[0]
    erste = grenzen[0]
    return erste[1] <= s["x0"] < erste[2] and sum(1 for _, lo, hi in grenzen if s["x0"] < hi and s["x1"] > lo) >= 2


def _woerter(s, grenzen):
    """[(Text, Mitte)] eines Textstücks: liegt es über mehreren Spalten (Scan: Wörter mit kleiner Lücke zusammen),
    werden seine Wörter einzeln eingeordnet, ihre Lage geschätzt nach der Stelle im Text."""
    text = s["text"].strip()
    if not any(s["x0"] < lo < s["x1"] - 1 for _, lo, _ in grenzen if lo > -1e8):
        return [(text, (s["x0"] + s["x1"]) / 2)]
    out, breite = [], (s["x1"] - s["x0"]) / max(len(text), 1)
    for m in re.finditer(r"\S+", text):
        out.append((m.group(0), s["x0"] + breite * (m.start() + m.end()) / 2))
    return out


STAFFEL = re.compile(r"^\s*((?:\d{1,3}(?:\.\d{3})+|\d{1,6})(?:\s*(?:/|;|\||und|u\.)\s*(?:\d{1,3}(?:\.\d{3})+|"
                     r"\d{1,6})){1,5})(?!\s*(?:mm|x|×))", re.I)


def staffel(t):
    """Staffelmengen einer Mengenzelle („50/100/250“, „100; 500“): [50, 100, 250] (aufsteigend), sonst []."""
    m = STAFFEL.match(str(t or ""))
    if not m:
        return []
    n = [menge_zahl(x) for x in re.split(r"\s*(?:/|;|\||und|u\.)\s*", m.group(1), flags=re.I)]
    n = [x for x in n if x]
    return n if len(n) >= 2 and n == sorted(n) and len(set(n)) == len(n) else []


def _menge_zelle(t):
    """Menge aus einer Mengenzelle: '20', '1.000', '20,000 ST' -> Zahl, Staffel '50/100/250' -> erste Menge (F3 a),
    sonst None."""
    st = staffel(t)
    if st:
        return st[0]
    w = re.split(r"\s+", (t or "").strip())
    return menge_zahl(w[0]) if w and w[0] else None


def _zeilen_rev(z):
    """Revision aus der Revisionsspalte einer Tabellenzeile ohne „Rev.“/„Index“, sonst ''."""
    return re.sub(r"^(?:rev(?:ision)?|index|ind)[\s.:_-]*", "", str(z.get("revision") or "").strip(), flags=re.I)


def _rev_gleich(z, name):
    """Revisionsspalte der Zeile und Revision im Dateinamen stimmen überein (führende Nullen und Groß/klein egal)."""
    from . import artikelnr
    r, d = _zeilen_rev(z), artikelnr.zerlegen(name).rev
    return bool(r and d) and r.lstrip("0").lower() == d.lstrip("0").lower()


def _teil_zu_zeile(namen, zeilen):
    """{Name: Zeile} – genau gleicher Schlüssel in Artikel/Bezeichnung/Zeile, sonst (F2 a) die Artikel-Nr. der Zeile
    steckt im Namen (MG-01 ↔ MG-01 Stiel.stp), wenn genau ein Name und genau eine Zeile passen."""
    from . import artikelnr
    out = {}
    schl = {n: k for n in namen if len(k := _schluessel(n)) >= 3}
    for n, k in schl.items():
        treffer = [z for z in zeilen if k in ohne_zeichen(z.get("artikel")) or k in ohne_zeichen(z.get("text"))]
        gleich = [z for z in treffer if _rev_gleich(z, n)]      # A-2026-006 P2: Revisionsspalte entscheidet
        if gleich or treffer:
            out[n] = (gleich or treffer)[0]
    for z in zeilen:
        a = ohne_zeichen(z.get("artikel"))
        if len(a) < 3 or any(o is z for o in out.values()):
            continue
        passend = [n for n, k in schl.items() if n not in out and (k.startswith(a) or a in k)]
        if _zeilen_rev(z):          # A-2026-006 P2: gleiche Artikel-Nr. in mehreren Revisionen – Zeile und Datei
            rev = [n for n in passend if _rev_gleich(z, n)]     # über die Revision zuordnen (sicher)
            if len(rev) == 1 and artikelnr.schluessel(rev[0]) == a:
                out[rev[0]] = dict(z, _grundnummer=True)
                continue
        andere = [y for y in zeilen if y is not z and len(ohne_zeichen(y.get("artikel"))) >= 3
                  and any(_schluessel(n).startswith(ohne_zeichen(y.get("artikel"))) for n in passend)]
        if len({schl[n] for n in passend}) == 1 and not andere:     # ein Teil (Dateiname und Artikel zählen einmal)
            for n in passend:   # 25.11.2026: Rest ist nur Revision/Zusatz (123456_REV02 ↔ 123456) = sicher zugeordnet
                out[n] = dict(z, _teilweise=artikelnr.schluessel(n) != a, _grundnummer=True)
    return out


def stueck_tabelle(zeilen, namen, info=None):
    """Stückzahlen aus Tabellenzeilen: {Name: (Menge, sicher)}; sicher bei Mengenspalte und genau gleichem Namen.
    A-2026-006 P2 (F4): Spalte Gesamtmenge gilt (sicher; passt sie nicht zu je Satz × Anzahl, unsicher); nur je
    Satz/Baugruppe: diese Menge, unsicher mit Gesamtmenge als Hinweis. Revision der Zeile weicht von der Datei ab:
    unsicher. info (dict): je Name hinweis, revision, bezug dict(je, anzahl, gesamt)."""
    from . import artikelnr
    out = {}
    for n, z in _teil_zu_zeile(namen, zeilen).items():
        sicher = not z.get("_teilweise")
        hinweis = []
        je, anzahl, gesamt = (_menge_zelle(z.get(k)) for k in ("menge_je", "anzahl_saetze", "menge_gesamt"))
        menge = gesamt or _menge_zelle(z.get("menge"))
        bezug = {}
        if je:
            bezug = dict(je=je, anzahl=anzahl, gesamt=gesamt or (je * anzahl if anzahl else None),
                         berechnet=not gesamt)
            if gesamt and anzahl and je * anzahl != gesamt:
                sicher = False
                hinweis.append(f"Gesamtmenge {gesamt} passt nicht zu {je} je Satz/BG × {anzahl}")
            elif not menge:
                menge, sicher = je, False
                hinweis.append(BEZUG_HINWEIS + (f" ({je} je Satz/BG × {anzahl} = {je * anzahl} gesamt?)"
                                                if anzahl else ""))
        if not menge:       # Staffel: erste Menge (staffel_je_teil; Patrick 17.11.2026: sicher erkannt = Stufen anlegen)
            continue
        rev, datei_rev = _zeilen_rev(z), artikelnr.zerlegen(n).rev
        if rev and datei_rev and not _rev_gleich(z, n):
            sicher = False
            hinweis.append(f"Revision laut Tabelle {rev}, Datei {datei_rev}")
        out[n] = (menge, sicher)
        if info is not None:
            info[n] = dict(hinweis="; ".join(hinweis), revision=rev, **({"bezug": bezug} if bezug else {}))
    return out


def staffel_je_teil(formulare, namen):
    """Staffelmengen je Teil aus den Formular-Tabellen (17.11.2026): {Name: ([50, 100, 250], sicher)}. sicher = die
    Zeile gehört genau zu diesem Teil (gleiche Artikel-Nr.); dann legt der Import die Stufen an (Patrick 17.11.2026
    „Wenn Staffeln sicher erkannt werden, dann sollen diese auch direkt angelegt werden“), sonst nur Hinweis."""
    out = {}
    for f in formulare or ():
        for n, z in _teil_zu_zeile(namen, f.get("tabelle") or []).items():
            if (st := staffel(z.get("menge"))) and n not in out:
                out[n] = (st, not z.get("_teilweise"))
    return out


_HINWEIS_SPALTEN = ("bezeichnung", "bemerkung")


def _hat_hinweis(text):
    from . import zeichnung_hinweise
    return bool(zeichnung_hinweise.lesen(text))


def _ohne_menge(text):
    """Stückzahl („25 Stk“) aus einem Zeilentext nehmen, damit sie nicht als Anzahl Gewinde gilt."""
    return _STUECK_WORT.sub(" ", text)


_STUECK_WORT = re.compile(rf"(?<![\d,.]){_MENGE}\s*(?:stk|stück|stuck|stck|st|pcs|pc|ea)\b\.?", re.I)


def hinweise_je_teil(formulare, namen):
    """Bearbeitung je Teil aus dem Anfrageformular (17.11.2026, F2 a): Text der Zeile ohne Pos., Artikel, Menge und
    Werkstoff (Bezeichnung und Bemerkung, z. B. „4x M8, 2x Senkung M6“, „verzinkt“), ohne Tabelle die Textzeile mit
    dem Teil. {Name: (Text, Quelle)} – geht wie ein Zeichnungstext in Gewinde, Senkungen und Zusatzarbeiten (gelber
    Vorschlag)."""
    out = {}
    for f in formulare or ():
        if not f.get("text") and not f.get("tabelle"):
            continue
        quelle = (f.get("quelle") or "E-Mail") if f.get("mail") else f"Anfrageformular {f.get('datei') or ''}".strip()
        zeilen = f.get("tabelle") or []
        mit_spalten = any(k in y for y in zeilen for k in _HINWEIS_SPALTEN)
        for n, z in _teil_zu_zeile(namen, zeilen).items():
            if n in out:
                continue
            text = " ".join(z[k] for k in _HINWEIS_SPALTEN if z.get(k)) if mit_spalten else _ohne_menge(
                _ohne_name(z.get("text") or "", n))
            if text.strip() and (z.get("bemerkung") or _hat_hinweis(text)):
                out[n] = (text.strip(), quelle + (f" Pos. {z['pos']}" if z.get("pos") else ""))
        if not zeilen:              # ohne Tabelle: die Textzeile(n) mit dem Teil
            schl = {n: k for n in namen if len(k := _schluessel(n)) >= 3}
            for zeile in (f.get("text") or "").split("\n"):
                form = ohne_zeichen(zeile)
                for n, k in schl.items():
                    if n not in out and k in form:
                        rest = _ohne_menge(_ohne_name(zeile, n)).strip()
                        if rest and _hat_hinweis(rest):
                            out[n] = (rest, quelle)
        if f.get("mail") and not zeilen and len(namen or ()) == 1 and next(iter(namen)) not in out:
            text = _mail_bearbeitung(f.get("text"))
            if text:            # G4: Anfrage mit einem Teil, die Mail nennt es nicht beim Namen
                out[next(iter(namen))] = (text, quelle + " (ohne Teilnennung)")
    return out


def _mail_bearbeitung(text):
    """Zeilen der neuesten Nachricht einer Mail mit Gewinde, Flowdrill oder Einnietmutter mit Größe („6x M8“,
    „Flowdrill M6“), ohne Stückzahl; "" ohne. Gewindeerkennung G4 (Patrick 18.12.2026): der Mailtext lieferte vorher
    nur „es gibt Gewinde“ (Anfrageart), keine Größen und Anzahlen. Senkungen und Passungen bleiben außen vor (eine
    Mail nennt oft „Senkkopfschrauben“ o. ä. ohne Bezug zum Teil)."""
    from . import mail, zeichnung_hinweise as zh
    arten = (zh.GEWINDE, zh.FLOWDRILL, zh.NIETMUTTER)
    out = []
    for zeile in mail.neuester_teil(text or "").split("\n"):
        rest = _ohne_menge(zeile).strip()
        if rest and any(h["art"] in arten and h.get("gewinde") for h in zh.lesen(rest)):
            out.append(rest)
    return "\n".join(out)


def werkstoff_je_teil(formulare, namen, werkstoffe):
    """Werkstoff je Teil aus dem Formular (F1 a): Werkstoffspalte der Tabelle bzw. die Zeile mit dem Teil, nur wenn
    genau ein Werkstoff der Stammdaten passt. {Name: (Werkstoff-ID, Quelle)}."""
    from . import mail
    out = {}
    for f in formulare or ():
        if f.get("mail"):
            continue
        quelle = f"Anfrageformular {f.get('datei') or ''}".strip()
        zeilen = f.get("tabelle") or []
        for n, z in _teil_zu_zeile(namen, zeilen).items():
            text = z.get("werkstoff") or ("" if "werkstoff" in {k for y in zeilen for k in y} else z.get("text"))
            ws = mail.werkstoff(text, werkstoffe)[0] if text else None
            if ws and n not in out:
                out[n] = (ws, quelle + (f" Pos. {z['pos']}" if z.get("pos") else ""))
        if not zeilen:              # ohne Tabelle: die Textzeile mit dem Teil
            schl = {n: k for n in namen if len(k := _schluessel(n)) >= 3}
            for zeile in (f.get("text") or "").split("\n"):
                form = ohne_zeichen(zeile)
                for n, k in schl.items():
                    if n not in out and k in form and (ws := mail.werkstoff(zeile, werkstoffe)[0]):
                        out[n] = (ws, quelle)
    return out
