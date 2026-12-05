"""PDF der Anfrage: Zeichnung oder Anfrageformular? (Patrick 28.10.2026, Freigabe F1 b, F2-F4 a)

Jede Seite (PDF mit Text, Scan oder Foto per Texterkennung) wird für sich eingeordnet: Punkte für eine Zeichnung
(Schriftfeld mit Maßstab, Blatt, Gezeichnet/Geprüft, Zeichnungs-Nr., Allgemeintoleranz, Projektion, viele Maßzahlen,
Ø/R, viele Linien, Querformat) und für ein Formular (Anrede und Gruß, „Anfrage“/„Angebot“, Tabelle mit Pos. und
Menge, Liefertermin, Stückzahlen, Fließtext). Ergebnis je Seite Zeichnung, Formular oder unklar, mit Grund.
- Formular-Seiten und unklare Seiten (F3 a, mit Hinweis) gehen in die Formular-Auswertung (formular.py).
- Zeichnungs-Seiten liefern nur das Schriftfeld: Artikel/Zeichnungs-Nr., Benennung, Werkstoff, Stückzahl (F2 a: für
  das passende STEP-Teil, gelb; Formular und Mail gehen vor). Positionen entstehen aus Zeichnungen nie (F1 b).
Die Einordnung lässt sich im Prüfdialog je Datei umschalten (zusammen()). Ohne Qt."""
import re
from pathlib import Path

ZEICHNUNG, FORMULAR, UNKLAR = "Zeichnung", "Formular", "unklar"
AUTO, NICHT = "auto", "nicht"       # Wahl im Prüfdialog: automatisch bzw. Datei nicht verwenden
ABSTAND = 3                         # so viele Punkte Vorsprung braucht eine Art, sonst unklar

# (Muster, Punkte, Grund) – Kleinschreibung, je Muster einmal gezählt
_Z = [(r"ma(?:ß|ss)stab\s*:?\s*\d+\s*:\s*\d+|\bscale\s*:?\s*\d+\s*:\s*\d+|\bm\s*1\s*:\s*\d+\b|ma(?:ß|ss)stab|"
       r"\bscale\b", 3, "Maßstab"),
      (r"halbzeug|rohmaterial|rohteil|format\s*a\d|\brev\.?\b|revision|änderungsindex|\bmasse\b|gewicht\s*\[?kg",
       1, "Schriftfeld-Begriffe"),
      (r"\b(?:gezeichnet|gez\.|geprüft|gepr\.|bearbeitet|bearb\.|drawn|checked|approved|freigabe)\b", 2,
       "Gezeichnet/Geprüft"),
      (r"allgemeintoleranz|iso\s*2768|din\s*iso|toleranz|tolerance", 2, "Toleranzangabe"),
      (r"zeichnungs[\s-]*(?:nr|nummer)|zeichn\.?[\s-]*nr|zchn|drawing\s*(?:no|number)|dwg", 2, "Zeichnungs-Nr."),
      (r"\bblatt\b|\bsheet\b", 1, "Blatt"),
      (r"projektion|projection|erstellt\s+mit|cad\b", 1, "Projektion/CAD"),
      (r"oberfläche|oberflaeche|surface|kanten\s+gebrochen|entgratet|\bra\s*\d", 1, "Oberflächenangabe"),
      (r"\bschnitt\s+[a-z]\s*[-–]\s*[a-z]\b|\bsection\s+[a-z]\s*[-–]\s*[a-z]\b|\bansicht\s+[a-z]\b|\bdetail\s+[a-z]\b",
       2, "Schnitt/Ansicht")]
_F = [(r"\banfrage\b|\banfragen\b|angebotsanfrage|preisanfrage|request\s+for\s+quot|\brfq\b|\binquiry\b", 2,
       "„Anfrage“"),
      (r"sehr\s+geehrte|guten\s+tag|\bhallo\b|mit\s+freundlichen|freundliche\s+grü|best\s+regards|\bdear\b", 2,
       "Anrede/Gruß"),
      (r"bitte\s+(?:um|senden|bieten)|bitten\s+(?:um|sie)|angebot\s+(?:bis|erbeten)|angebotsfrist|please\s+quote", 2,
       "Bitte um Angebot"),
      (r"liefertermin|lieferdatum|lieferzeit|wunschtermin|delivery\s+date", 1, "Liefertermin"),
      (r"\bpos\.?\b|\bposition\b|\bitem\b", 1, "Positionen"),
      (r"\bmenge\b|\banzahl\b|\bqty\b|\bquantity\b", 1, "Mengenspalte"),
      (r"zahlungsbedingung|lieferbedingung|incoterm|ust[\s.-]*id|\biban\b|bankverbindung|handelsregister", 1,
       "Geschäftsangaben")]
STUECK = re.compile(r"(?<![\d,.])\d{1,6}\s*(?:stk|stück|stck|pcs)\b", re.I)
MASSZAHL = re.compile(r"^(?:[Ø⌀R]\s*)?\d{1,4}(?:[.,]\d{1,2})?(?:\s*[±+-]\s*\d+(?:[.,]\d+)?)?°?$")
DURCHMESSER = re.compile(r"[Ø⌀]\s*\d|\bR\s?\d{1,3}(?:[.,]\d)?\b|\bM\d{1,2}\b")


def einordnen(seite):
    """Art einer Seite (dict text, segmente, linien, breite, hoehe, ocr): (Art, Grund, Punkte Zeichnung, Punkte
    Formular). Grund: die stärksten Merkmale, z. B. „Zeichnung: Maßstab, Gezeichnet/Geprüft, 34 Maßzahlen“."""
    text = (seite.get("text") or "").lower()
    if len(text.strip()) < 10 and not seite.get("linien"):
        return UNKLAR, "kein lesbarer Text", 0, 0
    z, f, gz, gf = 0, 0, [], []
    for muster, p, grund in _Z:
        if re.search(muster, text):
            z, gz = z + p, gz + [grund]
    for muster, p, grund in _F:
        if re.search(muster, text):
            f, gf = f + p, gf + [grund]
    stuecke = [s["text"].strip() for s in seite.get("segmente") or () if s.get("text", "").strip()]
    if not stuecke:
        stuecke = [w for w in re.split(r"\s+", seite.get("text") or "") if w]
    masse = sum(1 for s in stuecke if MASSZAHL.match(s))
    if len(stuecke) >= 8 and masse >= 8 and masse / len(stuecke) >= 0.25:
        z, gz = z + 3, gz + [f"{masse} Maßzahlen"]
    elif masse >= 5 and masse / max(len(stuecke), 1) >= 0.15:
        z, gz = z + 1, gz + [f"{masse} Maßzahlen"]
    if len(DURCHMESSER.findall(seite.get("text") or "")) >= 3:
        z, gz = z + 1, gz + ["Ø/R/Gewinde"]
    linien = seite.get("linien") or 0
    if linien >= 150:
        z, gz = z + (3 if linien >= 600 else 2), gz + [f"{linien} Linien"]
    if (seite.get("breite") or 0) > (seite.get("hoehe") or 0) * 1.15 and z:
        z, gz = z + 1, gz + ["Querformat"]
    n_stk = len(STUECK.findall(seite.get("text") or ""))
    if n_stk >= 2:
        f, gf = f + 2, gf + [f"{n_stk}× Stückzahl"]
    zeilen = [zl for zl in (seite.get("text") or "").split("\n") if zl.strip()]
    worte = [w for zl in zeilen for w in zl.split()]
    echt = sum(1 for w in worte if re.fullmatch(r"[a-zäöüß]{3,}[,.]?", w, re.I))    # Wörter, kein Lesemüll
    if zeilen and len(worte) >= 60 and len(worte) / len(zeilen) >= 4.5 and echt / len(worte) >= 0.6:
        f, gf = f + 2, gf + ["Fließtext"]
    if z >= 4 and z - f >= ABSTAND:
        return ZEICHNUNG, "Zeichnung: " + ", ".join(gz[:4]), z, f
    if f >= 3 and f - z >= ABSTAND:
        return FORMULAR, "Formular: " + ", ".join(gf[:4]), z, f
    teile = [t for t in (", ".join(gz[:3]) and "Zeichnung (" + ", ".join(gz[:3]) + ")",
                         ", ".join(gf[:3]) and "Formular (" + ", ".join(gf[:3]) + ")") if t]
    return UNKLAR, "unklar: " + (" gegen ".join(teile) if teile else "keine typischen Merkmale"), z, f


def _pdf_seiten(pfad):
    """Seiten eines PDFs mit Text: [dict(text, segmente (y nach unten), linien, breite, hoehe)] oder None."""
    try:
        import pypdfium2 as pdfium
        import pypdfium2.raw as roh
        pdf = pdfium.PdfDocument(str(pfad))
    except Exception:           # kaputte oder verschlüsselte Datei
        return None
    try:
        out = []
        for i in range(len(pdf)):
            seite = pdf[i]
            breite, hoehe = seite.get_size()
            tp = seite.get_textpage()
            segmente = []
            for j in range(tp.count_rects()):
                l_, b, r, t = tp.get_rect(j)
                text = tp.get_text_bounded(l_, b, r, t).strip()
                if text:
                    segmente.append(dict(text=text, x0=l_, y0=hoehe - t, x1=r, y1=hoehe - b))
            text = tp.get_text_range().replace("\r\n", "\n").replace("\r", "\n")
            tp.close()
            linien = 0
            for _ in seite.get_objects(filter=[roh.FPDF_PAGEOBJ_PATH], max_depth=4):
                linien += 1
                if linien >= 5000:
                    break
            out.append(dict(text=text, segmente=segmente, linien=linien, breite=breite, hoehe=hoehe, ocr=False,
                            unsicher=set()))
            seite.close()
        return out
    except Exception:
        return None
    finally:
        pdf.close()


def _scan_seiten(pfad, programmordner=None, schon=None):
    """Seiten ohne Text per Texterkennung (ocr.py): je Seite dict wie _pdf_seiten (ocr=True). schon: Seiten, die schon
    Text haben (werden übernommen). Ohne Tesseract: die Seiten bleiben leer."""
    from . import ocr
    exe = ocr.programm(programmordner)
    try:
        bilder = ocr.seiten(pfad)
    except Exception:
        return schon or []
    out = []
    for i, b in enumerate(bilder):
        if schon and i < len(schon) and (schon[i]["text"] or "").strip():
            out.append(schon[i])
            continue
        alt = schon[i] if schon and i < len(schon) else {}
        s = dict(text="", segmente=[], linien=alt.get("linien", 0), breite=alt.get("breite", b.width),
                 hoehe=alt.get("hoehe", b.height), ocr=True, unsicher=set())
        if exe:
            try:
                t, u, sg = ocr.bild_lesen(b, exe)
                s.update(text=t, unsicher=u, segmente=sg)
            except Exception:       # Tesseract abgestürzt oder zu langsam: Seite bleibt leer (unklar)
                pass
        out.append(s)
    return out


def seiten(pfad, programmordner=None):
    """Alle Seiten lesen und einordnen: [dict(nr (ab 1), text, segmente, ocr, unsicher, linien, art, grund)]."""
    pfad = Path(pfad)
    roh = _pdf_seiten(pfad) if pfad.suffix.lower() == ".pdf" else None
    if roh is None or any(not (s["text"] or "").strip() for s in roh):
        roh = _scan_seiten(pfad, programmordner, roh)
    out = []
    for i, s in enumerate(roh):
        art, grund, _, _ = einordnen(s)
        out.append(dict(s, nr=i + 1, art=art, grund=grund))
    return out


def schriftfeld(seite):
    """Werte aus dem Schriftfeld einer Zeichnungsseite: dict(artikel, name, werkstoff_text, stueck) (nur gefundene)."""
    from . import pdf_zeichnung as pz
    seg, ocr = seite.get("segmente") or [], bool(seite.get("ocr"))
    out = dict(artikel=pz.feld(seg, pz.FELDER["artikel"], lambda x: x.strip() if re.search(r"\d", x) else None, ocr),
               name=pz.feld(seg, pz.FELDER["name"], None, ocr),
               werkstoff_text=pz.feld(seg, pz.FELDER["werkstoff"], None, ocr),
               stueck=pz.feld(seg, pz.FELDER["stueck"], pz._stueck, ocr))
    return {k: v for k, v in out.items() if v}


def zusammen(gelesen, wahl=AUTO):
    """Formular-Ergebnis (dict text, ocr, unsicher, datei, seiten, zeichnungen) für eine Wahl: AUTO = je Seite wie
    erkannt (unklar zählt als Formular), FORMULAR/ZEICHNUNG = alle Seiten so, NICHT = Datei nicht verwenden (None).
    Die Seiten bleiben gelesen, umschalten liest nichts neu."""
    if wahl == NICHT or not gelesen:
        return None
    seiten_ = gelesen["seiten"]

    def art(s):
        return s["art"] if wahl == AUTO else wahl

    formular_s = [s for s in seiten_ if art(s) != ZEICHNUNG]
    zeichnung_s = [s for s in seiten_ if art(s) == ZEICHNUNG]
    return dict(gelesen, wahl=wahl, text="\n".join(s["text"] for s in formular_s),
                ocr=any(s["ocr"] for s in formular_s) if formular_s else gelesen.get("ocr", False),
                unsicher=set().union(*[s.get("unsicher") or set() for s in formular_s]) if formular_s else set(),
                zeichnungen=[z for s in zeichnung_s for z in _zeichnung_werte(s, gelesen)],
                tabelle=[z for s in formular_s for z in _tabelle(s)])


def _zeichnung_werte(seite, gelesen):
    """Schriftfeld der Zeichnungsseite und die Zeilen einer Stückliste darauf. Mit Stückliste zählen ihre Textstücke
    nicht fürs Schriftfeld (sonst wäre „Menge“/„Zeichnungs-Nr.“ der Stückliste das Feld des Schriftfelds)."""
    sl, bereich = _stueckliste(seite, gelesen)
    s = seite
    if bereich:
        y0, y1 = bereich
        s = dict(seite, segmente=[g for g in seite.get("segmente") or ()
                                  if not y0 - 1 <= (g["y0"] + g["y1"]) / 2 <= y1 + 1])
    return [dict(schriftfeld(s), seite=seite["nr"], datei=gelesen.get("datei"), text=seite.get("text") or "")] + sl


def _stueckliste(seite, gelesen):
    """Stückliste auf einer Zeichnung (Baugruppe, 17.11.2026): Zeilen mit Pos. und Menge und Artikel bzw. Benennung
    werden wie Schriftfelder der einzelnen Teile behandelt (Werkstoff, Bearbeitung der Zeile), mindestens zwei
    Zeilen. Die Menge der Stückliste gilt je Baugruppe: sie wird nie als Stückzahl übernommen (stueck_je_bg)."""
    if seite.get("tabelle_direkt") is not None:
        return [], None
    try:
        from .formular import tabelle
        alle = tabelle(seite.get("segmente"))
    except Exception:       # noqa: BLE001
        return [], None
    rows = [r for r in alle if r.get("pos") and r.get("menge") and (r.get("artikel") or r.get("bezeichnung"))]
    if len(rows) < 2:
        return [], None
    from .formular import _menge_zelle
    bereich = (min(r.get("_y0", 1e9) for r in alle), max(r.get("_y1", -1e9) for r in alle))
    return [{k: v for k, v in dict(artikel=r.get("artikel"), name=r.get("bezeichnung"), werkstoff_text=r.get("werkstoff"),
                                   stueck_je_bg=_menge_zelle(r.get("menge")), seite=seite["nr"],
                                   datei=gelesen.get("datei"), stueckliste=r.get("pos"),
                                   text=" ".join(x for x in (r.get("bezeichnung"), r.get("bemerkung")) if x)).items()
             if v not in (None, "")} for r in rows], (bereich if bereich[0] <= bereich[1] else None)


def _tabelle(seite):
    """Positionen der Tabelle einer Formularseite (formular.tabelle, über die Lage der Textstücke)."""
    from .formular import tabelle
    if seite.get("tabelle_direkt") is not None:     # ERP-001: Stückliste (CSV/Excel), Zeilen schon gelesen
        return list(seite["tabelle_direkt"])
    try:
        return tabelle(seite.get("segmente"))
    except Exception:       # nie am Lesen der Tabelle scheitern: dann gilt die Zeilenlogik
        return []


def lesen(pfad, programmordner=None):
    """Datei lesen und einordnen: dict wie formular.datei_lesen (text nur der Formular- und unklaren Seiten, ocr,
    unsicher) dazu datei, seiten [dict(nr, art, grund, text, …)], zeichnungen (Schriftfelder) und wahl. None = nicht
    lesbar."""
    pfad = Path(pfad)
    from . import formular_office, stueckliste
    if pfad.suffix.lower() in stueckliste.ENDUNGEN:     # ERP-001: Kunden-Stückliste als Formular
        return stueckliste.lesen(pfad)
    if pfad.suffix.lower() in formular_office.ENDUNGEN:     # 17.11.2026 F1 a: Word/LibreOffice-Formular
        return formular_office.lesen(pfad)
    if pfad.suffix.lower() in formular_office.ALT:          # .doc/.xls: nicht lesbar, Hinweis im Prüfdialog
        return None
    s = seiten(pfad, programmordner)
    if not s or not any((x["text"] or "").strip() for x in s):
        return None
    return zusammen(dict(datei=pfad.name, seiten=s, ocr=any(x["ocr"] for x in s)))


def _bereiche(nummern):
    """[1, 2, 3, 5] -> 'S. 1–3, 5'."""
    teile, start = [], None
    for i, n in enumerate(nummern):
        if start is None:
            start = n
        if i + 1 == len(nummern) or nummern[i + 1] != n + 1:
            teile.append(f"{start}–{n}" if n > start else str(n))
            start = None
    return "S. " + ", ".join(teile)


def beschreibung(gelesen):
    """Eine Zeile für den Prüfdialog: 'Bestellung.pdf: Formular (S. 1), Zeichnung (S. 2–3)'; unklare Seiten mit
    „bitte prüfen“. None ohne Seiten (z. B. E-Mail-Text)."""
    if not gelesen or not gelesen.get("seiten"):
        return None
    wahl = gelesen.get("wahl", AUTO)
    if wahl != AUTO:
        return f"{gelesen.get('datei')}: alles als {wahl} (von Hand)"
    je = {}
    for s in gelesen["seiten"]:
        je.setdefault(s["art"], []).append(s["nr"])
    teile = []
    for art in (FORMULAR, ZEICHNUNG, UNKLAR):
        if art in je:
            seiten_ = "" if len(gelesen["seiten"]) == 1 else f" ({_bereiche(je[art])})"
            teile.append(f"{art}{seiten_}" + (" – als Formular gelesen, bitte prüfen" if art == UNKLAR else ""))
    return f"{gelesen.get('datei')}: " + ", ".join(teile)


def gruende(gelesen):
    """Gründe je Seite für den Tooltip."""
    return "\n".join(f"S. {s['nr']}: {s['grund']}" for s in (gelesen or {}).get("seiten") or ())


def _schl(t):
    from .formular import ohne_zeichen
    return ohne_zeichen(Path(str(t or "")).stem if str(t or "").lower().endswith((".pdf", ".step", ".stp", ".igs", ".iges")) else t)


def zeichnung_zu_teilen(messwerte, zeichnungen, werkstoffe=None):
    """F2 a: Schriftfeld einer Zeichnung auf das passende STEP-Teil (Artikel/Zeichnungs-Nr., Benennung oder Name der
    PDF gleich Artikel bzw. Dateiname des Teils): Stückzahl (gelb, nur wenn kein Formular sie gesetzt hat) und
    Werkstoff (nur eindeutig, gelb). Setzt _stueck/_stueck_formular/_stueck_quelle bzw. _werkstoff/_werkstoff_quelle.
    Ergebnis: Anzahl der Teile mit Werten aus einer Zeichnung."""
    from . import mail, step
    n = 0
    for z in zeichnungen or ():
        if z.get("stueckliste"):    # Stücklistenzeile: Artikel, sonst Benennung (nie der Name der PDF)
            schl = {k for k in (_schl(z.get("artikel")) or _schl(z.get("name")),) if k and len(k) >= 3}
        else:
            schl = {k for k in (_schl(z.get("artikel")), _schl(z.get("name")), _schl(z.get("datei")))
                    if len(k) >= 3}
        if not schl:
            continue
        for m in messwerte:
            if m.get("_saetze"):
                continue
            teil = {k for k in (_schl(m.get("artikel")), _schl(m.get("datei")), _schl(m.get("bauteil"))) if k}
            if not (schl & teil or any(len(a) >= 5 and any(a in b or b in a for b in teil if len(b) >= 5)
                                       for a in schl)):
                continue
            gesetzt = False
            quelle_z = f"Zeichnung {z.get('datei')} S. {z.get('seite')}" + (
                f" Stückliste Pos. {z['stueckliste']}" if z.get("stueckliste") else "")
            if z.get("text"):       # ganzer Text: Gewinde, Flowdrill, Nieten, Zusatzarbeiten (Patrick 03.11.2026)
                if quelle_z not in str(m.get("_zeichnung_quelle") or "").split("; "):
                    m["_zeichnung_text"] = "\n".join(filter(None, [m.get("_zeichnung_text"), z["text"]]))
                    m["_zeichnung_quelle"] = "; ".join(filter(None, [m.get("_zeichnung_quelle"), quelle_z]))
            if z.get("stueck_je_bg"):
                m["_stueck_je_bg"] = f"{quelle_z}: {z['stueck_je_bg']} je Baugruppe"
            if z.get("stueck") and "_stueck_formular" in m and m.get("_stueck_quelle") != quelle_z \
                    and int(z["stueck"]) != m.get("_stueck"):
                m["_stueck_zeichnung"] = f"{quelle_z}: {int(z['stueck'])}"        # F4 a: Formular gilt, gelb
            if z.get("stueck") and "_stueck_formular" not in m:
                m["_stueck"], m["_stueck_formular"], m["_stueck_quelle"] = int(z["stueck"]), False, \
                    f"Zeichnung {z.get('datei')} S. {z.get('seite')}"
                m["_stueck_vorschlag"] = int(z["stueck"])    # gelesener Wert: Änderung im Prüfdialog = von Hand
                gesetzt = True
            if z.get("werkstoff_text") and werkstoffe and m.get("_werkstoff_quelle") and step.blech(m) is None \
                    and not m["_werkstoff_quelle"].startswith("Zeichnung"):
                ws, _, _ = mail.werkstoff(z["werkstoff_text"], werkstoffe)
                if ws and ws != m.get("_werkstoff"):    # F4 a: Formular gilt, Zeichnung nennt einen anderen
                    m["_werkstoff_zeichnung"] = f"{quelle_z}: {z['werkstoff_text']}"
            if z.get("werkstoff_text") and werkstoffe and ("_werkstoff" not in m or m.get("_werkstoff_auto")) \
                    and step.blech(m) is None:
                ws, _, _ = mail.werkstoff(z["werkstoff_text"], werkstoffe)
                if ws:
                    kundenangabe(m, ws, quelle_z)
                    gesetzt = True
            n += gesetzt
    return n


AUTO_FELDER = ("_stueck", "_stueck_formular", "_stueck_quelle", "_stueck_anders", "_stueck_staffel",
               "_stueck_staffel_sicher", "_stueck_fundstelle", "_stueck_widerspruch", "_stueck_hinweis", "_stueck_vorschlag",
               "_stueck_weg", "_stueck_bezug", "_stueck_revision")


def mails_vergleichen(messwerte, mails, namen, formulare=()):
    """Mehrere Mails zur selben Anfrage (Patrick 28.10.2026, F3 a; mails neueste zuerst): die Stückzahl kommt aus der
    neuesten Mail, die das Teil nennt, auch wenn sie dort unsicher erkannt ist und eine ältere sie sicher nennt (ein
    Anfrageformular in formulare geht weiter vor); nennt eine andere Mail eine andere Zahl, steht sie in
    _stueck_anders (Tooltip, gelb). Setzt _stueck_quelle auf die Mail."""
    from . import formular, mail
    if len(mails) < 2:
        return
    je = [(f, formular.stueckzahlen(f["text"], namen), formular.stueckzahlen(mail.neuester_teil(f["text"]), namen))
          for f in mails]
    for m in messwerte:
        if "_stueck_formular" not in m or m.get("_saetze"):
            continue
        schl = {formular._schluessel(k) for k in (m.get("artikel"), m.get("datei")) if k}

        def wert(st, ganz=False):
            return next(((w if ganz else w[0]) for n, w in st.items() if formular._schluessel(n) in schl), None)
        im_formular = any(wert(formular.stueckzahlen(f["text"], namen)) is not None for f in formulare)
        quelle = None if im_formular else next((f for f, st, _ in je if wert(st) is not None), None)
        if quelle is not None:          # neueste Mail, die das Teil nennt
            w = wert(next(st for f, st, _ in je if f is quelle), ganz=True)
            m["_stueck"], m["_stueck_formular"] = w
            m["_stueck_vorschlag"] = w[0]       # A-2026-006 P1: Vorschlag = Wert der Mail (sonst „von Hand“)
        else:
            quelle = next((f for f, st, _ in je if wert(st) == m["_stueck"]), None)
        if quelle is None:
            continue
        m["_stueck_quelle"] = quelle.get("quelle") or "der E-Mail"
        m["_stueck_weg"] = "mail"
        anders = [f"{f.get('quelle', 'der E-Mail')[4:]}: {w}" for f, _, st in je
                  if f is not quelle and (w := wert(st)) is not None and w != m["_stueck"]]
        if anders:
            m["_stueck_anders"] = "; ".join(dict.fromkeys(anders))


def anwenden(messwerte, formulare, werkstoffe=None, ws_formular=None):
    """Stückzahlen aus Formularen/Mail (formular.stueck_aus, gehen vor), Werkstoff je Teil aus dem Formular
    (ws_formular = Werkstoffzeilen, werkstoff_setzen) und danach Schriftfelder der Zeichnungen (zeichnung_zu_teilen) in
    die Messwerte; vorher gesetzte Werte aus einer früheren Wahl werden zurückgenommen
    (Umschalten im Prüfdialog). werkstoffe = Werkstoffzeilen (None: kein Werkstoff aus Zeichnungen, z. B. weil die
    Mail einen nennt). Ergebnis dict(formular, unsicher, zeichnung) = Anzahl Teile."""
    from . import formular
    for m in messwerte:
        if "_stueck_formular" in m:
            for k in AUTO_FELDER:
                m.pop(k, None)
        m.pop("_werkstoff_kunde", None)
        if m.pop("_werkstoff_quelle", None):
            m.pop("_werkstoff", None)
            m.pop("_werkstoff_widerspruch", None)
            if "_werkstoff_vor" in m:       # A-2026-006 P0-3: Vorbelegung (STEP/EK/Mail) zurückholen
                m["_werkstoff"], m["_werkstoff_auto"] = m.pop("_werkstoff_vor"), m.pop("_werkstoff_auto_vor", None)
        m.pop("_zeichnung_text", None)
        m.pop("_zeichnung_quelle", None)
        for k in ("_stueck_zeichnung", "_werkstoff_zeichnung", "_stueck_staffel", "_stueck_staffel_sicher",
                  "_bearbeitung_formular",
                  "_stueck_je_bg"):
            m.pop(k, None)
    formulare = [f for f in formulare or () if f]
    namen = {n for m in messwerte for n in (m.get("artikel"), m.get("datei")) if n}
    fund = {}
    n = formular.stueck_setzen(messwerte, formular.stueck_aus([f for f in formulare if f.get("text")], namen, fund),
                               fund)
    mails_vergleichen(messwerte, [f for f in formulare if f.get("mail") and f.get("text")], namen,
                      [f for f in formulare if not f.get("mail") and f.get("text")])
    unsicher = sum(1 for m in messwerte if m.get("_stueck_formular") is False)
    from . import artikelnr
    gruppen = artikelnr.gruppen({m.get("datei") for m in messwerte if m.get("datei") and not m.get("_saetze")})
    for m in messwerte:     # 25.11.2026: Formular/Mail da, aber keine Menge zum Teil = „nicht erkannt“ (nie erfinden)
        if m.pop("_stueck_fehlt", None):
            m.pop("_stueck_hinweis", None)
        if formulare and any(f.get("text") for f in formulare) and "_stueck_formular" not in m \
                and not m.get("_saetze"):
            m["_stueck_fehlt"] = True
            g = gruppen.get(artikelnr.schluessel(m.get("datei") or ""))
            if g:               # mehrere Revisionen derselben Grundnummer: keine Menge raten
                m["_stueck_hinweis"] = (f"mehrere Dateien zu {artikelnr.grund(m['datei'])}: "
                                        + ", ".join(sorted(Path(str(d)).name for d in g)) + " – bitte Revision prüfen")
    w = werkstoff_setzen(messwerte, formulare, namen, ws_formular) if ws_formular else 0
    b = bearbeitung_setzen(messwerte, formulare, namen)
    z = zeichnung_zu_teilen(messwerte, [z for f in formulare for z in f.get("zeichnungen") or ()], werkstoffe)
    erg = dict(formular=n, unsicher=unsicher, zeichnung=z)
    if b:
        erg["bearbeitung"] = b
    if ws_formular:
        erg["werkstoff"] = w
    return erg


def _je_schluessel(werte):
    from . import formular
    return {formular._schluessel(k): v for k, v in werte.items()}


def _teil_wert(m, je):
    from . import formular
    return next((je[k] for k in (formular._schluessel(m.get(x)) for x in ("artikel", "datei")) if k in je), None)


def bearbeitung_setzen(messwerte, formulare, namen):
    """Gewinde, Senkungen und Zusatzarbeiten je Teil aus der Zeile des Anfrageformulars bzw. der Mail (17.11.2026,
    F2 a): der Text geht wie ein Zeichnungstext ans Teil (_zeichnung_text, Quelle „Anfrageformular … Pos. 2“) und
    wird dort als gelber Vorschlag gelesen; Staffelmengen der Zeile (F3 a) stehen in _stueck_staffel (nur Hinweis).
    Ergebnis: Anzahl Teile mit Bearbeitung aus dem Formular."""
    from . import formular, zeichnung_hinweise as zh
    je = _je_schluessel(formular.hinweise_je_teil(formulare, namen))
    staffeln = _je_schluessel(formular.staffel_je_teil(formulare, namen))
    n = 0
    for m in messwerte:
        if m.get("_saetze"):
            continue
        st = _teil_wert(m, staffeln)
        if st and "_stueck_formular" in m:
            m["_stueck_staffel"] = st[0]
            if st[1] and m.get("_stueck") == st[0][0]:
                m["_stueck_staffel_sicher"] = True      # Stufen beim Übernehmen anlegen (staffeln.aus_anfrage)
        w = _teil_wert(m, je)
        if not w:
            continue
        text, quelle = w
        m["_zeichnung_text"] = "\n".join(filter(None, [m.get("_zeichnung_text"), text]))
        m["_zeichnung_quelle"] = "; ".join(filter(None, [m.get("_zeichnung_quelle"), quelle]))
        m["_bearbeitung_formular"] = [zh.text(h) for h in zh.lesen(text)]
        n += bool(m["_bearbeitung_formular"])
    return n


def kundenangabe(m, ws, quelle):
    """Werkstoff aus Anfrageformular bzw. Zeichnung setzen (A-2026-006 P0-3, Patrick 03.12.2026 F2: die Angabe des
    Kunden geht vor einer Vorbelegung aus STEP, EK-Einkauf oder Mail). Die Vorbelegung bleibt in _werkstoff_vor (zum
    Zurückholen beim Umschalten im Prüfdialog); weicht sie ab, steht sie als Widerspruch in _werkstoff_widerspruch."""
    auto = m.get("_werkstoff_auto")
    if auto and "_werkstoff" in m:
        m["_werkstoff_vor"], m["_werkstoff_auto_vor"] = m["_werkstoff"], m.pop("_werkstoff_auto")
        if m["_werkstoff_vor"] and m["_werkstoff_vor"] != ws:
            m["_werkstoff_widerspruch"] = f"{auto}: {m['_werkstoff_vor']}"
    m["_werkstoff"], m["_werkstoff_quelle"] = ws, quelle
    m["_werkstoff_kunde"] = ws          # A-2026-006 P1: gelesener Wert bleibt, auch wenn im Prüfdialog geändert


def mail_werkstoff(messwerte, ws):
    """Eindeutiger Werkstoff aus der Mail (A-2026-006 P0-3, F2: Mail vor STEP und EK-Einkauf): Rohre und Profile mit
    einer abweichenden Vorbelegung bekommen den Werkstoff der Mail, die Vorbelegung steht als Widerspruch daneben;
    Formular und Zeichnung gehen weiter vor (die Mail gilt als Vorbelegung „E-Mail“). Ergebnis: Anzahl Teile."""
    from . import step
    n = 0
    for m in messwerte:
        auto = m.get("_werkstoff_auto")
        if not ws or not auto or auto == "E-Mail" or m.get("_saetze") or step.blech(m) is not None:
            continue
        alt = m.get("_werkstoff")
        m["_werkstoff"], m["_werkstoff_auto"] = ws, "E-Mail"
        m["_werkstoff_mail"] = ws       # A-2026-006 P1: gelesener Wert für anfrage_befund
        if alt and alt != ws:
            m["_werkstoff_widerspruch"] = f"{auto}: {alt}"
            n += 1
    return n


def werkstoff_setzen(messwerte, formulare, namen, werkstoffe):
    """Werkstoff je Teil aus dem Anfrageformular (31.10.2026, F1 a): gelb mit Quelle, geht vor der Zeichnung; nie bei
    Blechen. Ergebnis: Anzahl Teile."""
    from . import formular, step
    je = {formular._schluessel(k): v for k, v in formular.werkstoff_je_teil(formulare, namen, werkstoffe).items()}
    n = 0
    for m in messwerte:
        if m.get("_saetze") or ("_werkstoff" in m and not m.get("_werkstoff_auto")) or step.blech(m) is not None:
            continue
        w = next((je[k] for k in (formular._schluessel(m.get(x)) for x in ("artikel", "datei")) if k in je), None)
        if w:
            kundenangabe(m, *w)
            n += 1
    return n
