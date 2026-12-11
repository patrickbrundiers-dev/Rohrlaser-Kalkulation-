"""Schutzprüfung für Kunden-PDFs (PDF-Prüfung 11.12.2026, Paket 4): eine Prüfung für Angebot, Auftragsbestätigung,
Staffel-Einzelangebot und den Kundenteil der Angebotsakte.

Gelesen wird das fertige PDF (Text je Seite). Gesucht werden
- interne Begriffe deutsch und englisch (Selbstkosten, Stundensatz, Einkaufspreis, Marge, Lieferant, cost price,
  hourly rate, supplier …) als ganze Wörter. Ein Begriff, den der Benutzer selbst in einen Text des Angebots
  geschrieben hat (Bezeichnung, Positionstext, Konditionen), gilt als gewollt und wird nicht gemeldet: Freitext des
  Kunden wird nie wegen eines Stichworts blockiert.
- interne Beträge: Selbstkosten, Herstellkosten und Einkaufswerte (Material, Zukauf) der Kalkulation, auf den Cent
  gleich als Betrag im PDF (deutsch 1.234,56 oder englisch 1,234.56). Beträge, die zugleich ein Preis des Angebots sind
  (Stückpreis, Gesamt, Summe, Staffel, Alternative), zählen nicht.

pruefen(...) -> [Fund(seite, art, was, kontext)], leer = sauber. Die Oberfläche zeigt die Funde mit Seite und
Umfeld; gespeichert wird nur, wenn der Benutzer mit Begründung freigibt (angebot_ausgabe, akte_ausgabe). Ohne Qt.
"""
import re
from collections import namedtuple

Fund = namedtuple("Fund", "seite art was kontext")
BEGRIFF, BETRAG = "Begriff", "Betrag"

# interne Begriffe (Groß/klein wie geschrieben; deutsche Hauptwörter auch gebeugt: Gewinns, Lieferanten)
BEGRIFFE_DE = ("INTERN", "Selbstkosten", "Herstellkosten", "Stundensatz", "Maschinenstundensatz", "Einkaufspreis",
               "Einstandspreis", "Einstand", "Gewinn", "Marge", "Deckungsbeitrag", "€/h", "Verschnitt",
               "Schnittschema", "Schnittplan", "Lieferant", "Aufschlag", "Kalkulation", "Rüstzeit", "Schneidzeit",
               "Maschinenlaufzeit", "Maschinenzeit", "Preisuntergrenze", "Kalkulationsstand", "Kalkulationswarnung")
BEGRIFFE_EN = ("INTERNAL", "cost price", "unit cost", "manufacturing cost", "hourly rate", "machine rate",
               "purchase price", "margin", "profit", "contribution margin", "supplier", "mark-up", "markup", "scrap",
               "offcut", "cutting plan", "nesting plan", "setup time", "cutting time", "machine time", "price floor",
               "costing")
_ENDUNG_DE = r"(?:e|en|er|es|n|s)?"
_NUR_GROSS = ("INTERN", "INTERNAL")


def _muster(b):
    if b in _NUR_GROSS:
        return re.compile(r"(?<![\w-])" + re.escape(b) + r"(?![\w-])")
    if b in BEGRIFFE_EN:
        return re.compile(r"(?<![\w-])" + re.escape(b) + r"s?(?![\w-])", re.IGNORECASE)
    ende = "" if not b[-1:].isalpha() else _ENDUNG_DE
    return re.compile(r"(?<![\w-])" + re.escape(b) + ende + r"(?![\w-])")


_MUSTER = [(b, _muster(b)) for b in BEGRIFFE_DE + BEGRIFFE_EN]
# Betrag mit zwei Nachkommastellen, mit oder ohne Tausenderpunkt; kein Datum (11.12.2026) und keine Nummer
_ZAHL = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:[.,]\d{3})+|\d+)[.,]\d{2}(?!\d|[.,]\d)")


def begriffe_in(text):
    """Interne Begriffe, die in text vorkommen (Menge)."""
    t = str(text or "")
    return {b for b, m in _MUSTER if m.search(t)}


def betraege_in(text):
    """[(Betrag in Cent, Anfang, Ende)] aller Beträge mit zwei Nachkommastellen, deutsch oder englisch geschrieben."""
    out = []
    for m in _ZAHL.finditer(str(text or "")):
        s = m.group(0)
        ganz, nach = s[:-3], s[-2:]
        ganz = re.sub(r"[.,]", "", ganz)
        try:
            out.append((int(ganz) * 100 + int(nach), m.start(), m.end()))
        except ValueError:
            continue
    return out


def _cent(w):
    return int(round(float(w) * 100)) if isinstance(w, (int, float)) and not isinstance(w, bool) else None


# interne Werte der Kalkulation je Zeile bzw. in den Summen: (Feld, Bezeichnung)
ZEILE_INTERN = (("selbst_teil", "Selbstkosten je Stück"), ("selbst_position", "Selbstkosten der Position"),
                ("herstell_teil", "Herstellkosten je Stück"), ("herstell_position", "Herstellkosten der Position"),
                ("material_teil", "Materialeinkauf je Stück"), ("material_position", "Materialeinkauf der Position"),
                ("zukauf_einstand_teil", "Einkaufspreis Zukauf je Stück"))
SUMMEN_INTERN = (("selbst", "Selbstkosten gesamt"), ("herstell", "Herstellkosten gesamt"),
                 ("material", "Materialeinkauf gesamt"))
MINDEST_CENT = 100      # kleinere Beträge sind zu oft zufällig gleich (Mengen, Maße)


def interne_betraege(zeilen=(), summen=None):
    """{Cent: Bezeichnung} der internen Beträge aus Kalkulationszeilen und Summen (ab 1,00 €)."""
    out = {}
    for i, z in enumerate(zeilen or ()):
        for feld, name in ZEILE_INTERN:
            c = _cent((z or {}).get(feld))
            if c is not None and c >= MINDEST_CENT:
                out.setdefault(c, f"{name} (Zeile {i + 1})")
    for feld, name in SUMMEN_INTERN:
        c = _cent((summen or {}).get(feld))
        if c is not None and c >= MINDEST_CENT:
            out.setdefault(c, name)
    return out


def kunden_betraege(ang):
    """Cent-Beträge, die im Angebot als Preis stehen dürfen (Stückpreis, Gesamt, Summen, Staffeln, Alternativen)."""
    out = set()

    def dazu(*werte):
        for w in werte:
            c = _cent(w)
            if c is not None:
                out.add(c)
    ang = ang or {}
    dazu(ang.get("netto"), ang.get("mwst"), ang.get("brutto"))
    for z in ang.get("zeilen") or ():
        dazu(z.get("preis"), z.get("gesamt"), z.get("preis_lose"))
        for st in z.get("staffeln") or ():
            dazu(st.get("preis"), st.get("gesamt"), st.get("einmal"))
        for a in z.get("alternativen") or ():
            dazu(a.get("preis"), a.get("gesamt"))
    for st in ang.get("staffeln") or ():
        dazu(st.get("preis"), st.get("gesamt"), st.get("einmal"))
    return out


def eigene_texte(ang, einst=None):
    """Alle Texte, die der Benutzer bzw. die Einstellungen ins Angebot schreiben (Bezeichnungen, Positionstexte,
    Konditionen, Briefkopf): Begriffe darin sind gewollt."""
    ang = ang or {}
    teile = [str(ang.get(n) or "") for n in ("lieferzeit", "zahlung", "fracht", "mindestpreis", "muster",
                                            "beistellung", "rahmen", "bedingungen", "kundenreferenz", "ab_text")]
    for z in ang.get("zeilen") or ():
        teile += [str(z.get(n) or "") for n in ("text", "bezeichnung", "artikel")]
        for a in z.get("alternativen") or ():
            teile += [str(a.get(n) or "") for n in ("kurz", "titel", "text", "bezeichnung", "artikel")]
    teile += [str(st.get("text") or "") for st in ang.get("staffeln") or ()]
    teile += [str(x) for x in ang.get("anschrift") or ()] + [str(x) for x in ang.get("lieferadresse") or ()]
    teile += [str((einst or {}).get(n) or "") for n in ("briefkopf_1", "briefkopf_2", "briefkopf_3", "briefkopf_4",
                                                         "bedingungen", "bedingungen_en", "ab_text", "ab_text_en")]
    return "\n".join(teile)


def _kontext(text, von, bis, rand=40):
    a, e = max(0, von - rand), min(len(text), bis + rand)
    s = " ".join(text[a:e].split())
    return ("…" if a else "") + s + ("…" if e < len(text) else "")


def seiten_pruefen(seiten, erlaubt=(), intern=None, kunde=()):
    """seiten: Text je Seite. erlaubt: Begriffe, die gemeldet werden dürfen (eigene Texte). intern: {Cent: Name}
    interner Beträge, kunde: Cent-Beträge der Angebotspreise. -> [Fund]."""
    funde = []
    erlaubt = set(erlaubt or ())
    intern = {c: n for c, n in (intern or {}).items() if c not in set(kunde or ())}
    for nr, text in enumerate(seiten, start=1):
        for b, m in _MUSTER:
            if b in erlaubt:
                continue
            treffer = m.search(text)
            if treffer:
                funde.append(Fund(nr, BEGRIFF, b, _kontext(text, treffer.start(), treffer.end())))
        if intern:
            for c, von, bis in betraege_in(text):
                if c in intern:
                    funde.append(Fund(nr, BETRAG, f"{intern[c]}: {text[von:bis]}", _kontext(text, von, bis)))
    return funde


def pdf_text(pfad):
    """Text je Seite des PDFs (pypdfium2)."""
    import pypdfium2 as pdfium
    d = pdfium.PdfDocument(str(pfad))
    try:
        return [d[i].get_textpage().get_text_range() for i in range(len(d))]
    finally:
        d.close()


def pruefen(pfad, ang=None, einst=None, zeilen=(), summen=None, erlaubt=None):
    """Kunden-PDF pfad prüfen. ang: Angebotsdaten (ausgabe.angebot, ggf. englisch) für eigene Texte und erlaubte
    Preise; zeilen/summen: Kalkulation für interne Beträge; erlaubt: zusätzliche erlaubte Begriffe. -> [Fund]."""
    eigene = begriffe_in(eigene_texte(ang, einst)) | set(erlaubt or ())
    return seiten_pruefen(pdf_text(pfad), eigene, interne_betraege(zeilen, summen), kunden_betraege(ang))


def text_kurz(funde, n=8):
    """Funde als Liste für die Rückfrage: 'Seite 2: Begriff „Marge“ – …Marge 18 %…'."""
    zeilen = [f"Seite {f.seite}: {f.art} „{f.was}“ – {f.kontext}" for f in funde[:n]]
    if len(funde) > n:
        zeilen.append(f"… und {len(funde) - n} weitere")
    return "\n".join(zeilen)


def eintrag(funde, begruendung):
    """Vermerk im Versandverlauf, wenn der Benutzer trotz Funden freigibt."""
    return dict(funde=[dict(seite=f.seite, art=f.art, was=f.was) for f in funde[:20]],
                begruendung=str(begruendung or "").strip())
