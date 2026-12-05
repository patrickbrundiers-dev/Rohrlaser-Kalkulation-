"""Gemeinsames Anforderungsmodell der Anfrageerkennung (A-2026-006 Paket P1, Patrick 03.12.2026).

Die vorhandenen Leser (Formular-Tabelle, Zeilen, Mail, Zeichnung, STEP-Material, EK-Vorwahl, Importprofil) bleiben
unverändert und schreiben wie bisher ihre Felder in die Messwerte (``_stueck*``, ``_werkstoff*``, ``_revision``,
``_zeichnung_*``). Dieser Baustein sammelt daraus **alle** Funde je Feld als :class:`Wert` mit Quelle, Fundstelle, Weg
und Sicherheitsstufe – nichts wird verworfen – und entscheidet je Feld nach festen Quellenregeln (:data:`RANG`), welcher
Wert gilt. Abweichende Funde stehen als Widerspruch daneben.

Gespeichert wird der Befund im vorhandenen JSON ``positionen.step_merkmale`` unter ``anfrage_befund`` (F1: kein neues
Schema, :func:`speicherform`). Ohne Qt, ohne Datenbank; die Kalkulation liest weiter die Messwerte.

Stufen (Bericht 5.3): sicher, pruefen, mehrdeutig, widerspruch, fehlt, bestaetigt (von Hand).
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

SICHER, PRUEFEN, MEHRDEUTIG, WIDERSPRUCH, FEHLT, BESTAETIGT = (
    "sicher", "pruefen", "mehrdeutig", "widerspruch", "fehlt", "bestaetigt")
STUFEN = (SICHER, PRUEFEN, MEHRDEUTIG, WIDERSPRUCH, FEHLT, BESTAETIGT)
STUFE_TEXT = {SICHER: "sicher", PRUEFEN: "bitte prüfen", MEHRDEUTIG: "mehrdeutig", WIDERSPRUCH: "Widerspruch",
              FEHLT: "nicht erkannt", BESTAETIGT: "von Hand"}

# Quellenregeln je Feld (Bericht 5.2, F2): früher in der Liste = entscheidet, Wege in einer Gruppe sind gleichrangig
# (dann gilt der erste Fund: die Leser liefern den neuesten bzw. sicheren zuerst). „hand“ geht immer vor.
RANG = {
    "menge": (("hand",), ("tabelle",), ("zeile", "name", "grundnummer", "mail"), ("zeichnung",)),
    "werkstoff": (("hand",), ("formular",), ("zeichnung",), ("mail",), ("step",), ("ek",), ("vorgabe",)),
    "revision": (("hand",), ("importprofil",), ("dateiname",), ("tabelle",)),     # P2: Tabelle = Angabe zum Abgleich
}


def rang(feld, weg):
    """Rang eines Wegs für ein Feld (0 = entscheidet), unbekannte Wege zuletzt."""
    gruppen = RANG.get(feld, ())
    return next((i for i, g in enumerate(gruppen) if weg in g), len(gruppen))
WEG_TEXT = {"hand": "von Hand", "tabelle": "Tabelle", "zeile": "Zeile", "name": "Zeile", "grundnummer": "Grundnummer",
            "mail": "E-Mail", "zeichnung": "Zeichnung", "formular": "Anfrageformular", "step": "STEP-Material",
            "ek": "EK-Einkauf", "vorgabe": "Vorgabe", "importprofil": "Importprofil", "dateiname": "Dateiname",
            "stueckliste": "Stückliste", "bezeichnung": "Bezeichnung", "geometrie": "Geometrie"}
FELD_TEXT = {"menge": "Stückzahl", "werkstoff": "Werkstoff", "revision": "Revision", "staffel": "Staffel",
             "menge_je_bg": "Stück je Baugruppe", "zeichnungstext": "Zeichnungstext", "menge_je": "Stück je Satz/BG",
             "anzahl_saetze": "Anzahl Sätze/BG", "menge_gesamt": "Gesamtmenge", "zusatz": "Zusatzarbeit"}
_AUTO_WEG = {"STEP": "step", "EK-Einkauf": "ek", "E-Mail": "mail"}       # _werkstoff_auto → Weg


@dataclass
class Wert:
    """Ein gefundener Wert, egal aus welcher Quelle."""
    feld: str
    wert: object                    # normalisiert (int, Werkstoff-ID, Text) oder None bei „fehlt“
    weg: str                        # Schlüssel aus RANG/WEG_TEXT
    stufe: str = PRUEFEN
    quelle: str = ""                # Datei/Mail („Anfrage.pdf“, „Mail vom 03.12.“)
    fundstelle: str = ""            # Seite/Zeile/Zitat
    original: str = ""              # Text wie gefunden
    grund: str = ""                 # warum diese Stufe
    bezug: str = "position"         # position | baugruppe | satz | anfrage
    kandidaten: tuple = ()

    def kurz(self):
        q = self.quelle or WEG_TEXT.get(self.weg, self.weg)
        w = "–" if self.wert is None else self.wert
        return f"{w} ({q})"


@dataclass
class Positionsbefund:
    """Alle Funde je Feld einer Position; :meth:`gilt` entscheidet nach :data:`RANG`."""
    werte: dict = field(default_factory=dict)

    def neu(self, wert: Wert):
        self.werte.setdefault(wert.feld, []).append(wert)
        return wert

    def felder(self):
        return list(self.werte)

    def gilt(self, feld) -> Wert | None:
        """Der Wert, der gilt: von Hand vor allem, dann nach Rang der Quelle; bei gleichem Rang der erste Fund
        (die Leser liefern den neuesten bzw. sicheren zuerst)."""
        liste = [w for w in self.werte.get(feld, ()) if w.wert is not None]
        if not liste:
            return next(iter(self.werte.get(feld, ())), None)      # nur „fehlt“
        def schluessel(i_w):
            i, w = i_w
            return (0 if w.stufe == BESTAETIGT else 1, rang(feld, w.weg), i)
        return min(enumerate(liste), key=schluessel)[1]

    def widersprueche(self, feld):
        """Funde mit anderem Wert als der geltende (Widerspruch, F5: einmal bestätigen, nicht blockieren)."""
        g = self.gilt(feld)
        if g is None or g.wert is None:
            return []
        return [w for w in self.werte.get(feld, ()) if w is not g and w.wert is not None and w.wert != g.wert]

    def stufe(self, feld):
        """Gesamtstufe eines Felds: von Hand, Widerspruch (ein anderer Fund weicht ab, solange nichts von Hand
        bestätigt ist), sonst die Stufe des geltenden Werts."""
        g = self.gilt(feld)
        if g is None:
            return None
        if g.stufe == BESTAETIGT:
            return BESTAETIGT
        return WIDERSPRUCH if self.widersprueche(feld) else g.stufe

    def als_dict(self):
        return {f: [_kompakt(w) for w in ws] for f, ws in self.werte.items()}

    @classmethod
    def aus_dict(cls, d):
        b = cls()
        for f, ws in (d or {}).items():
            for w in ws or ():
                if isinstance(w, dict):
                    b.neu(Wert(feld=f, **{k: (tuple(v) if k == "kandidaten" else v) for k, v in w.items()
                                          if k in Wert.__dataclass_fields__ and k != "feld"}))
        return b


def _kompakt(w):
    d = {k: v for k, v in asdict(w).items() if k != "feld" and v not in ("", (), None, [])}
    d.setdefault("wert", None)
    d.setdefault("weg", w.weg)
    if d.get("stufe") == PRUEFEN:
        d.pop("stufe")          # Standard, spart Platz in step_merkmale
    if d.get("bezug") == "position":
        d.pop("bezug")
    return d


_QUELLE_ZAHL = re.compile(r"^(.*?):\s*(\d+)\s*$")


def _quelle_wert(text):
    """„Zeichnung A.pdf S. 1: 40“ → ("Zeichnung A.pdf S. 1", 40); sonst (text, None)."""
    m = _QUELLE_ZAHL.match(str(text or "").strip())
    return (m.group(1).strip(), int(m.group(2))) if m else (str(text or ""), None)


def _menge_weg(m):
    q = str(m.get("_stueck_quelle") or "")
    if q.startswith("Zeichnung"):
        return "zeichnung"
    if m.get("_stueck_weg"):
        return m["_stueck_weg"]
    if q.startswith(("der E-Mail", "E-Mail", "Mail")) or "Mail" in q[:12]:
        return "mail"
    return "zeile"


def aus_messwerte(m) -> Positionsbefund:
    """Befund einer Position aus ihren Messwerten (Adapter für alle heutigen Wege E7–E13). Ändert m nicht."""
    b = Positionsbefund()
    if m.get("_saetze"):
        return b
    _menge(b, m)
    _werkstoff(b, m)
    _revision(b, m)
    if m.get("_zeichnung_quelle"):
        b.neu(Wert("zeichnungstext", str(m["_zeichnung_quelle"])[:300], "zeichnung", PRUEFEN,
                   quelle=str(m["_zeichnung_quelle"])[:300], grund="Gewinde/Zusatzarbeiten als gelber Vorschlag"))
    return b


def _menge(b, m):
    if "_stueck_formular" in m:
        hand = m.get("_stueck_vorschlag") is not None and m.get("_stueck") != m.get("_stueck_vorschlag")
        fund = str(m.get("_stueck_fundstelle") or "")
        quelle, _, zitat = fund.partition(": ")
        zitat = "" if zitat.strip("„“ ") == "Tabelle" else zitat         # Platzhalter der Tabellenzeile
        if hand:
            b.neu(Wert("menge", m.get("_stueck"), "hand", BESTAETIGT, quelle="von Hand im Prüfdialog"))
        wert = m["_stueck_vorschlag"] if hand else m.get("_stueck")
        stufe = SICHER if m["_stueck_formular"] else PRUEFEN
        grund = str(m.get("_stueck_hinweis") or "")
        b.neu(Wert("menge", wert, _menge_weg(m), stufe, quelle=quelle or str(m.get("_stueck_quelle") or ""),
                   fundstelle=zitat.strip("„“ ") if zitat else "", original=zitat.strip("„“ ") if zitat else "",
                   grund=grund, bezug="satz" if (m.get("_stueck_bezug") or {}).get("berechnet") or re.search(r"je\s+(?:satz|bg|baugruppe)", grund,
                                                                                    re.I) else "position"))
        for teil in str(m.get("_stueck_widerspruch") or "").split("; "):
            q, w = _quelle_wert(teil)
            if w is not None:
                b.neu(Wert("menge", w, "zeile", PRUEFEN, quelle=q, grund="andere Quelle"))
        for teil in str(m.get("_stueck_anders") or "").split("; "):
            q, w = _quelle_wert(teil)
            if w is not None:
                b.neu(Wert("menge", w, "mail", PRUEFEN, quelle=q, grund="ältere Mail"))
        q, w = _quelle_wert(m.get("_stueck_zeichnung"))
        if w is not None:
            b.neu(Wert("menge", w, "zeichnung", PRUEFEN, quelle=q))
    elif m.get("_stueck_fehlt") or m.get("_stueck_hand"):    # nicht erkannt, ggf. danach von Hand eingetragen
        if m.get("_stueck_hand"):
            b.neu(Wert("menge", m.get("_stueck"), "hand", BESTAETIGT, quelle="von Hand im Prüfdialog"))
        b.neu(Wert("menge", None, "mail", FEHLT, grund=str(m.get("_stueck_hinweis") or
                                                          "in Mail/PDF keine Menge zu diesem Teil")))
    bezug = m.get("_stueck_bezug") or {}        # A-2026-006 P2 (F4): Tabellenspalten je Satz/BG, Anzahl, Gesamt
    for feld, k in (("menge_je", "je"), ("anzahl_saetze", "anzahl"), ("menge_gesamt", "gesamt")):
        if bezug.get(k):
            berechnet = k == "gesamt" and bezug.get("berechnet")
            b.neu(Wert(feld, bezug[k], "tabelle", PRUEFEN if berechnet else SICHER, quelle="Tabelle",
                       grund="berechnet: je Satz/BG × Anzahl" if berechnet else "", bezug="satz"))
    if m.get("_stueck_je_bg"):
        q, _, rest = str(m["_stueck_je_bg"]).partition(": ")
        n = re.match(r"\d+", rest)
        b.neu(Wert("menge_je_bg", int(n.group(0)) if n else rest, "stueckliste", PRUEFEN, quelle=q, original=rest,
                   bezug="baugruppe"))
    if m.get("_stueck_staffel"):
        b.neu(Wert("staffel", tuple(m["_stueck_staffel"]), "zeile", SICHER if m.get("_stueck_staffel_sicher")
                   else PRUEFEN, quelle=str(m.get("_stueck_quelle") or ""), bezug="anfrage"))


def _werkstoff(b, m):
    if m.get("_saetze"):
        return
    ws = m.get("_werkstoff")
    kunde = m.get("_werkstoff_quelle")
    auto = m.get("_werkstoff_auto")
    if kunde:
        weg = "zeichnung" if str(kunde).startswith("Zeichnung") else "formular"
        b.neu(Wert("werkstoff", m.get("_werkstoff_kunde", ws), weg, PRUEFEN, quelle=str(kunde)))
    elif auto:      # gelesener Wert (Mail bzw. Vorschlag STEP/EK), nicht der im Prüfdialog geänderte
        gelesen = m.get("_werkstoff_mail") if auto == "E-Mail" else m.get("_werkstoff_vorschlag")
        b.neu(Wert("werkstoff", gelesen or ws, _AUTO_WEG.get(auto, "vorgabe"), PRUEFEN, quelle=auto,
                   grund=str(m.get("_werkstoff_text") or "") if auto != "E-Mail" else ""))
    if m.get("_werkstoff_vor"):
        a = m.get("_werkstoff_auto_vor") or ""
        b.neu(Wert("werkstoff", m["_werkstoff_vor"], _AUTO_WEG.get(a, "vorgabe"), PRUEFEN, quelle=a,
                   grund="Vorbelegung, Angabe des Kunden geht vor"))
    elif m.get("_werkstoff_widerspruch"):
        a, _, w = str(m["_werkstoff_widerspruch"]).partition(": ")
        if w:
            b.neu(Wert("werkstoff", w, _AUTO_WEG.get(a, "vorgabe"), PRUEFEN, quelle=a,
                       grund="Vorbelegung, Angabe des Kunden geht vor"))
    if m.get("_werkstoff_zeichnung"):
        q, _, text = str(m["_werkstoff_zeichnung"]).partition(": ")
        b.neu(Wert("werkstoff", text, "zeichnung", PRUEFEN, quelle=q, original=text,
                   grund="Zeichnung nennt einen anderen Werkstoff"))
    if m.get("_werkstoff_step") and not any(w.weg == "step" for w in b.werte.get("werkstoff", ())):
        b.neu(Wert("werkstoff", m.get("_werkstoff_vorschlag"), "step", MEHRDEUTIG if not m.get("_werkstoff_vorschlag")
                   else PRUEFEN, quelle="STEP-Material", original=str(m["_werkstoff_step"]),
                   grund=str(m.get("_werkstoff_text") or "")))
    regel = b.gilt("werkstoff")
    if ws and regel is not None and regel.wert is not None and regel.wert != ws:     # im Prüfdialog anders gewählt
        b.werte["werkstoff"].insert(0, Wert("werkstoff", ws, "hand", BESTAETIGT, quelle="von Hand im Prüfdialog"))


def _revision(b, m):
    if m.get("_saetze"):
        return
    from . import artikelnr
    rev_datei = artikelnr.zerlegen(m.get("datei") or "").revision
    if m.get("_revision"):
        b.neu(Wert("revision", m["_revision"], "importprofil", SICHER, quelle="Importprofil"))
    if rev_datei:
        b.neu(Wert("revision", rev_datei, "dateiname", SICHER, quelle=str(m.get("datei") or "")))
    if m.get("_stueck_revision"):       # A-2026-006 P2: Revisionsspalte der Anfragetabelle
        r = str(m["_stueck_revision"])
        rev = artikelnr.zerlegen(m.get("datei") or "").rev
        gleich = rev and r.lstrip("0").lower() == rev.lstrip("0").lower()
        b.neu(Wert("revision", rev_datei if gleich else r, "tabelle", SICHER, quelle="Tabelle", original=r))
    if "mehrere Dateien" in str(m.get("_stueck_hinweis") or ""):
        for w in b.werte.get("revision", ()):
            w.stufe, w.grund = MEHRDEUTIG, str(m["_stueck_hinweis"])


def zusatz_befund(p, katalog, b=None):
    """A-2026-006 P3 (Wege E14–E16): Zusatzarbeiten einer Position als Funde im Feld „zusatz“ – je Vorschlag aus
    Bezeichnung/Artikel/STEP-Name, Mail, Zeichnung, Geometrie (immer „bitte prüfen“, Geometrie mit „nicht vom Kunden
    gefordert“) und je Anforderung ohne eindeutige Zusatzarbeit im Katalog (mehrdeutig). b: vorhandener Befund oder
    None (neuer)."""
    from . import zusatz_erkennung as ze
    b = b if b is not None else Positionsbefund()
    wege = {"Bezeichnung": "bezeichnung", "Artikelnummer": "bezeichnung", "STEP-Name": "bezeichnung",
            "Geometrie": "geometrie", "E-Mail": "mail"}
    for e in ze.erkannt(p, katalog):
        q = str(e.get("quelle") or "")
        weg = wege.get(q) or ("zeichnung" if q.lower().startswith("zeichnung") else "mail")
        grund = "; ".join(x for x in (e.get("umfang"), "optional" if e.get("optional") else None,
                                      "nicht vom Kunden gefordert" if weg == "geometrie" else None) if x)
        b.neu(Wert("zusatz", e["name"], weg, PRUEFEN, quelle=q, fundstelle=str(e.get("wort") or ""),
                   original=str(e.get("text") or ""), grund=grund))
    for u in ze.unbekannt(p):
        b.neu(Wert("zusatz", u.get("name"), "mail", MEHRDEUTIG, quelle=str(u.get("quelle") or ""),
                   fundstelle=str(u.get("wort") or ""), grund=str(u.get("text") or ""),
                   kandidaten=tuple(u.get("kandidaten") or ([u["kandidat"]] if u.get("kandidat") else []))))
    return b


# A-2026-006 P5: Prüfdialog als Anfrageprüfer – Filter, Zusammenfassung, Widersprüche vor dem Übernehmen
FILTER = ("Alle", "Prüfen", "Widerspruch", "Fehlt", "Bestätigt")
_PRUEF_FELDER = ("menge", "werkstoff", "revision")      # kalkulationsrelevant


def klassen(b, geprueft=False):
    """Filterklassen einer Position: Teilmenge von {"Prüfen", "Widerspruch", "Fehlt", "Bestätigt"}. geprueft = im
    Prüfdialog mit „Passt“ bestätigt (dann zählt ein Widerspruch als gesehen)."""
    out = set()
    for f in _PRUEF_FELDER:
        st = b.stufe(f) if b is not None else None
        if st == WIDERSPRUCH and not geprueft:
            out.add("Widerspruch")
        elif st == FEHLT:
            out.add("Fehlt")
        elif st in (PRUEFEN, MEHRDEUTIG) and not geprueft:
            out.add("Prüfen")
        elif st == BESTAETIGT:
            out.add("Bestätigt")
    if geprueft:
        out.add("Bestätigt")
    if "Widerspruch" in out or "Fehlt" in out:
        out.add("Prüfen")
    return out


def passt_filter(filt, kl):
    return filt in (None, "", "Alle") or filt in kl


def zusammenfassung(messwerte):
    """dict(positionen, menge_sicher, ohne_menge, werkstoff_konflikt, widerspruch, revision_offen) über die Teile mit
    Anfragedaten (ohne Sätze); {} ohne jeden Befund."""
    z = dict(positionen=0, menge_sicher=0, ohne_menge=0, werkstoff_konflikt=0, widerspruch=0, revision_offen=0)
    irgendwas = False
    for m in messwerte or ():
        if m.get("_saetze"):
            continue
        b = aus_messwerte(m)
        z["positionen"] += 1
        irgendwas = irgendwas or bool(b.werte)
        st = b.stufe("menge")
        if st in (SICHER, BESTAETIGT):
            z["menge_sicher"] += 1
        elif st in (None, FEHLT):
            z["ohne_menge"] += 1 if (st == FEHLT or b.werte) else 0
        if b.stufe("werkstoff") == WIDERSPRUCH and not m.get("_geprueft"):
            z["werkstoff_konflikt"] += 1
        if "Widerspruch" in klassen(b, m.get("_geprueft")):
            z["widerspruch"] += 1
        if b.stufe("revision") in (MEHRDEUTIG, WIDERSPRUCH) and not m.get("_geprueft"):
            z["revision_offen"] += 1
    return z if irgendwas else {}


def zusammenfassung_text(z):
    """„Anfrage: 12 Positionen · 9 mit sicherer Menge · 2 ohne Menge · 1 Werkstoffkonflikt · 1 Widerspruch“ oder ''."""
    if not z:
        return ""
    teile = [f"{z['positionen']} Positionen", f"{z['menge_sicher']} mit sicherer Menge"]
    for k, eins, viele in (("ohne_menge", "ohne Menge", "ohne Menge"),
                           ("werkstoff_konflikt", "Werkstoffkonflikt", "Werkstoffkonflikte"),
                           ("widerspruch", "Widerspruch offen", "Widersprüche offen"),
                           ("revision_offen", "Revision unklar", "Revisionen unklar")):
        if z.get(k):
            teile.append(f"{z[k]} {eins if z[k] == 1 else viele}")
    return "Anfrage: " + " · ".join(teile)


def offene_widersprueche(messwerte):
    """[(Teil, Feld-Text, „gilt 10, abweichend 12 (Zeichnung)“)] der Teile mit Widerspruch, die nicht mit „Passt“
    bestätigt sind – vor dem Übernehmen einmal zu bestätigen (F5: nicht blockieren)."""
    out = []
    for m in messwerte or ():
        if m.get("_saetze") or m.get("_geprueft") or m.get("_uebernehmen") is False:
            continue
        b = aus_messwerte(m)
        for f in _PRUEF_FELDER:
            if b.stufe(f) != WIDERSPRUCH:
                continue
            g = b.gilt(f)
            anders = ", ".join(f"{w.wert} ({w.quelle or WEG_TEXT.get(w.weg, w.weg)})" for w in b.widersprueche(f))
            out.append((str(m.get("artikel") or m.get("datei") or ""), FELD_TEXT.get(f, f),
                        f"gilt {g.wert}, abweichend {anders}"))
    return out


def speicherform(m):
    """dict für positionen.step_merkmale['anfrage_befund'] oder {} ohne Funde."""
    b = aus_messwerte(m)
    return b.als_dict() if b.werte else {}


def lesen(d):
    """Positionsbefund aus step_merkmale (dict oder JSON-Text) oder None."""
    if isinstance(d, str):
        from . import step_pruefung
        d = step_pruefung.lesen(d)
    roh = (d or {}).get("anfrage_befund") if isinstance(d, dict) else None
    return Positionsbefund.aus_dict(roh) if roh else None


def zeilen(b: Positionsbefund | None):
    """Lesbare Zeilen „Feld: Wert (Quelle) – Stufe“ plus eingerückte abweichende Funde (Prüfdialog, Tooltip)."""
    if not b:
        return []
    out = []
    for f in b.felder():
        g = b.gilt(f)
        if g is None:
            continue
        st = b.stufe(f)
        stelle = f", „{g.fundstelle}“" if g.fundstelle else ""
        out.append(f"{FELD_TEXT.get(f, f)}: {g.kurz()}{stelle} – {STUFE_TEXT.get(st, st)}"
                   + (f" ({g.grund})" if g.grund and st != SICHER else ""))
        for w in b.widersprueche(f):
            out.append(f"    abweichend: {w.kurz()}")
    return out


def details(b: Positionsbefund | None):
    """Alle Funde je Feld mit Weg, Quelle, Fundstelle und Stufe (aufklappbare Einzelheiten im Prüfdialog)."""
    if not b:
        return ""
    out = []
    for f in b.felder():
        g = b.gilt(f)
        out.append(f"{FELD_TEXT.get(f, f)}:")
        for w in b.werte[f]:
            teile = [f"{'gilt' if w is g else 'Fund'}: {'–' if w.wert is None else w.wert}",
                     WEG_TEXT.get(w.weg, w.weg), STUFE_TEXT.get(w.stufe, w.stufe)]
            if w.quelle:
                teile.append(f"Quelle {w.quelle}")
            if w.fundstelle:
                teile.append(f"„{w.fundstelle}“")
            if w.bezug != "position":
                teile.append(f"Bezug {w.bezug}")
            if w.grund:
                teile.append(w.grund)
            out.append("  " + " · ".join(teile))
    return "\n".join(out)
